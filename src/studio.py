"""Desktop controls for direct streaming to a local Icecast server."""
import queue
import re
import shutil
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from src.library.metadata import MetadataReader
from src.studio_db import StudioDB
from src.streaming.direct import broadcast
from src.mobile import Mobile, group_stations, station_title
from src.dashboard import Dashboard, Monitor, theme, dark_caption, PANEL
from src.studio_access import (forget_password, load_password, qr_matrix,
                               save_password, secret_file)
from src.studio_settings import FIELDS, player_token, read_settings, save_settings, profile, write_atomic


class Studio:
    def __init__(self, window):
        self.window = window
        window.title("ArtistRadio Studio 2.0")
        self.monitor = Monitor()
        theme(window)
        self.settings_window = tk.Toplevel(window)
        self.settings_window.withdraw()
        self.settings_window.title("ArtistRadio  •  Настройки")
        self.settings_window.protocol("WM_DELETE_WINDOW", self.settings_window.withdraw)
        self.settings_window.columnconfigure(0, weight=1)
        window.columnconfigure(0, weight=1)
        panel = ttk.Frame(self.settings_window, padding=18)
        panel.grid(sticky="ew")
        panel.columnconfigure(1, weight=1)
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.skip = threading.Event()
        self.artists = {}
        self.tag_groups = {}
        self.busy = self.closing = False
        self.settings = read_settings()
        self.fields = []
        self.status = tk.StringVar(value="Выбери папку и нажми «Сканировать».")
        ttk.Label(panel, text="ArtistRadio", font=("Segoe UI", 19, "bold")).grid(
            row=0, columnspan=3, sticky="w", pady=(0, 12))
        for i, (name, value, options) in enumerate([
            ("Папка музыки", r"D:\TestLibrary", None),
            ("Станция", "", ()),
            ("Порт Icecast", "8000", None),
            ("Точка вещания", "/artist-radio.mp3", None),
            ("Пароль source", "", None),
            ("MP3, кбит/с", "320", (128, 192, 256, 320)),
            ("Переход, с", "5", None),
        ], 1):
            ttk.Label(panel, text=name).grid(row=i, column=0, sticky="w")
            key = FIELDS[i-1]
            if key and key != "artist":
                value = self.settings.get(key, value)
            if options is None:
                field = ttk.Entry(panel, width=36, show="*" if i == 5 else "")
                field.insert(0, value)
            else:
                field = ttk.Combobox(panel, values=options, state="readonly")
                field.set(value)
            field.grid(row=i, column=1, sticky="ew", padx=10, pady=4)
            self.fields.append(field)
        self.password_menu = ttk.Menubutton(panel, text="Пароль ▾")
        menu = tk.Menu(self.password_menu, tearoff=False)
        menu.add_command(label="Запомнить в Windows", command=self.store_password)
        menu.add_command(label="Забыть пароль", command=self.remove_password)
        self.password_menu.configure(menu=menu)
        self.password_menu.grid(row=5, column=2)
        self.browse = ttk.Button(panel, text="Обзор…", command=self.choose)
        self.browse.grid(row=1, column=2)
        self.scan = ttk.Button(panel, text="Сканировать", command=self.index)
        self.scan.grid(row=2, column=2)
        actions = ttk.Frame(panel)
        actions.grid(row=8, columnspan=3, sticky="w", pady=12)
        self.play = ttk.Button(actions, text="Начать эфир", command=self.start)
        self.next = ttk.Button(actions, text="Следующий", command=self.skip.set)
        self.end = ttk.Button(actions, text="Стоп", command=self.stop.set)
        for button in (self.play, self.next, self.end):
            button.pack(side="left", padx=(0, 8))
        ttk.Label(panel, textvariable=self.status, wraplength=480).grid(
            row=9, columnspan=3, sticky="w")
        self.url = tk.StringVar()
        ttk.Entry(panel, textvariable=self.url, state="readonly").grid(
            row=10, columnspan=3, sticky="ew", pady=(10, 0))
        self.mobile = None
        ttk.Label(panel, text="IP для веб-плеера").grid(row=11, column=0, sticky="w")
        self.host = ttk.Entry(panel)
        self.host.insert(0, self.settings.get("host", "127.0.0.1"))
        self.host.grid(row=11, column=1, sticky="ew", padx=10, pady=8)
        self.roles = {"Гость": "guest", "Друг": "friend", "Администратор": "admin"}
        self.count = tk.StringVar(value="Слушают: 0")
        ttk.Label(panel, textvariable=self.count).grid(row=0, column=2)
        self.access = ttk.Combobox(panel, state="readonly", values=list(self.roles), width=20)
        self.access.current(0)
        self.access.grid(row=14, column=1, sticky="ew", padx=10, pady=5)
        ttk.Label(panel, text="Права ссылки").grid(row=14, column=0, sticky="w")
        self.access.bind("<<ComboboxSelected>>", self.update_link)
        self.public = tk.BooleanVar(value=False)
        ttk.Checkbutton(panel, text="HTTPS", variable=self.public,
                        command=self.update_link).grid(row=14, column=2)
        ttk.Label(panel, text="Домен HTTPS").grid(row=15, column=0, sticky="w")
        self.domain = tk.StringVar()
        try:
            self.domain.set((profile() / "domain.txt").read_text(encoding="utf-8").strip())
        except (OSError, UnicodeError):
            pass
        ttk.Entry(panel, textvariable=self.domain).grid(row=15, column=1, columnspan=2,
                                                       sticky="ew", padx=10, pady=5)
        self.domain.trace_add("write", self.update_link)
        self.station_modes = {"Авто (Music → категории)": "auto",
                              "Папки первого уровня": "1",
                              "Папки второго уровня": "2"}
        ttk.Label(panel,text="Папки станций").grid(row=16,column=0,sticky="w")
        self.station_mode = ttk.Combobox(panel,state="readonly",values=list(self.station_modes),width=30)
        current_mode = self.settings.get("station_mode","auto")
        self.station_mode.set(next((label for label,mode in self.station_modes.items() if mode==current_mode),
                                   next(iter(self.station_modes))))
        self.station_mode.grid(row=16,column=1,columnspan=2,sticky="ew",padx=10,pady=5)
        self.station_mode.bind("<<ComboboxSelected>>",self.change_station_mode)
        self.link = tk.StringVar()
        ttk.Entry(panel, textvariable=self.link, state="readonly").grid(
            row=12, columnspan=2, sticky="ew")
        self.qr_window = None
        self.qr_button = ttk.Button(panel, text="QR-код", command=self.show_qr)
        self.qr_button.grid(row=12, column=2)
        ttk.Button(panel, text="Копировать", command=self.copy_link).grid(row=11, column=2)
        self.rotate = ttk.Button(panel, text="Сменить ссылку", command=self.rotate_link)
        self.rotate.grid(row=13, column=2, pady=(8, 0))
        self.saved = tk.StringVar(value="Пароль можно запомнить через меню «Пароль»")
        ttk.Label(panel, textvariable=self.saved, wraplength=355).grid(
            row=13, columnspan=2, sticky="w", pady=(8, 0))
        try:
            password = load_password()
            if password:
                self.fields[4].insert(0, password)
                self.saved.set("Пароль загружен из профиля Windows")
        except Exception:
            self.saved.set("Не удалось прочитать пароль. Введи его заново.")
        self.controls(False)
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.after(100, self.poll)
        self.database = None
        self.summary = ""
        self.dashboard = Dashboard(self)
        if self.settings.get("folder"):
            self.index(cached=True)

    def store_password(self):
        value = self.fields[4].get()
        if not value:
            self.saved.set("Сначала введи пароль source")
            return
        try:
            save_password(value)
            self.saved.set("Пароль сохранён для этого пользователя Windows")
        except Exception:
            self.saved.set("Не удалось сохранить пароль в Windows")

    def remove_password(self):
        try:
            forget_password()
        except OSError:
            self.saved.set("Не удалось удалить сохранённый пароль")
            return
        self.fields[4].delete(0, "end")
        self.saved.set("Пароль удалён")

    def close_qr(self):
        if self.qr_window is not None:
            self.qr_window.destroy()
            self.qr_window = None

    def selected_url(self):
        if not self.mobile:
            return ""
        role = self.roles[self.access.get()]
        base = self.mobile.url.partition("#")[0]
        if self.public.get():
            host = self.domain.get().strip().lower()
            if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}",host):
                return ""
            base = "https://" + host + "/"
        return base + "#" + self.mobile.roles[role]

    def update_link(self, *_):
        self.close_qr()
        if self.mobile:
            url = self.selected_url()
            self.link.set(url.partition("#")[0]+"#••••••••" if url else "Введи домен без https://")

    def remember_domain(self):
        if self.public.get():
            try:
                write_atomic(profile() / "domain.txt", self.domain.get().strip().lower())
            except OSError:
                self.saved.set("Не удалось сохранить домен")

    def show_qr(self):
        if not self.mobile:
            return
        url = self.selected_url()
        if not url:
            return
        self.remember_domain()
        if url.startswith("http://127."):
            messagebox.showinfo("QR-код", "Укажи IP сервера в домашней сети вместо 127.0.0.1.",
                                parent=self.window)
            return
        try:
            rows = qr_matrix(url)
        except Exception:
            self.saved.set("QR-код недоступен. Используй «Копировать».")
            return
        self.close_qr()
        dialog = self.qr_window = tk.Toplevel(self.window)
        dialog.title("ArtistRadio • " + self.access.get())
        dialog.configure(bg=PANEL)
        dialog.after_idle(lambda:dark_caption(dialog))
        dialog.transient(self.window)
        dialog.protocol("WM_DELETE_WINDOW", self.close_qr)
        scale = max(4, min(9, (dialog.winfo_screenheight()-180)//(len(rows)+8)))
        side = (len(rows)+8)*scale
        canvas = tk.Canvas(dialog, width=side, height=side, bg="white", highlightthickness=0)
        canvas.pack(padx=16, pady=16)
        for y, row in enumerate(rows, 4):
            for x, dark in enumerate(row, 4):
                if dark:
                    canvas.create_rectangle(x*scale, y*scale, (x+1)*scale, (y+1)*scale,
                                            fill="black", outline="")
        ttk.Label(dialog, text="Сканируй камерой iPhone в домашнем Wi-Fi.\nНе публикуй код доступа.",
                  justify="center").pack(pady=(0, 12))
        ttk.Button(dialog, text="Закрыть", command=self.close_qr).pack(pady=(0, 12))
        dialog.after(60000, self.close_qr)

    def remember(self):
        try:
            self.settings = save_settings([field.get() for field in self.fields],
                                          self.host.get(), self.settings.get("artist", ""),
                                          station_mode=self.station_modes[self.station_mode.get()])
            self.saved.set("Настройки сохранены" + (" • Пароль в Windows" if secret_file().exists() else ""))
        except OSError as exc:
            self.saved.set(f"Не удалось сохранить настройки: {exc}")

    def rotate_link(self):
        if self.busy or not messagebox.askyesno(
                "Сменить ссылку", f"Заменить ссылку для роли «{self.access.get()}»?",
                parent=self.window):
            return
        try:
            player_token(rotate=True, role=self.roles[self.access.get()])
            self.link.set("")
            self.saved.set("Ключ заменён. Скопируй новую ссылку после запуска эфира.")
        except OSError as exc:
            self.saved.set(f"Не удалось заменить ключ: {exc}")

    def copy_link(self):
        url = self.selected_url()
        if url:
            self.remember_domain()
            self.window.clipboard_clear()
            self.window.clipboard_append(url)
            self.saved.set("Ссылка скопирована • " + self.access.get())

    def choose(self):
        path = filedialog.askdirectory()
        if path:
            self.fields[0].delete(0, "end")
            self.fields[0].insert(0, path)
            self.index()

    def controls(self, busy, live=False):
        self.busy = busy
        self.qr_button.state(["!disabled" if live and self.mobile else "disabled"])
        self.password_menu.state(["disabled" if busy else "!disabled"])
        for widget in [self.rotate, self.host, self.browse, self.scan, self.station_mode, *self.fields]:
            widget.state(["disabled" if busy else "!disabled"])
        self.play.state(["disabled" if busy or not self.artists else "!disabled"])
        self.next.state(["!disabled" if live else "disabled"])
        self.end.state(["!disabled" if busy else "disabled"])

    def launch(self, job, live=False):
        self.monitor.reset()
        self.stop.clear()
        self.skip.clear()
        self.controls(True, live)

        def worker():
            try:
                result = job()
                if result:
                    self.events.put(result)
                else:
                    self.events.put("Остановлено")
            except Exception as exc:
                self.events.put(f"Ошибка: {exc}")
            finally:
                self.events.put(None)

        threading.Thread(target=worker, daemon=True).start()

    def index(self, cached=False):
        if not cached:
            self.remember()
        self.root = Path(self.fields[0].get()).resolve()
        self.artists = {}
        self.tag_groups = {}
        self.fields[1].set("")
        self.fields[1].configure(values=())
        self.status.set("Поиск музыки…")
        def job():
            self.database = StudioDB(self.root)
            if cached:
                self.summary = "Каталог из базы • Для поиска изменений нажми «Сканировать»"
                result = self.database.load(self.stop)
                return result or "Нажми «Сканировать» для создания каталога"
            result = self.database.scan(MetadataReader(), self.stop, self.events.put)
            self.summary = getattr(self.database, "summary", "")
            return result
        self.launch(job)

    def regroup_stations(self, preferred):
        self.artists = group_stations(self.root,
                                     (track for group in self.tag_groups.values() for track in group),
                                     self.station_modes[self.station_mode.get()])
        names = sorted(self.artists, key=str.casefold)
        self.fields[1].configure(values=names)
        matches = [name for name in names if station_title(self.artists,name)==preferred]
        fallback = next((name for name in names if station_title(self.artists,name)=="Jennifer Lopez"),
                        names[0] if names else "")
        self.fields[1].set(preferred if preferred in self.artists else matches[0] if matches else fallback)
        self.status.set(f"Станций: {len(names)} • Треков: {sum(map(len,self.artists.values()))}")

    def change_station_mode(self, _event=None):
        if self.busy:
            return
        if self.tag_groups and Path(self.fields[0].get()).resolve() == self.root:
            self.regroup_stations(self.fields[1].get())
            self.play.state(["!disabled" if self.artists else "disabled"])
        self.remember()

    def start(self):
        folder, artist, port, mount, password, rate, fade = [f.get() for f in self.fields]
        if not self.root.is_dir():
            self.status.set("Папка музыки недоступна. Проверь подключение диска.")
            return
        if Path(folder).resolve() != self.root:
            self.status.set("Папка изменилась. Нажми «Сканировать».")
            return
        if not (shutil.which("ffmpeg") or Path("ffmpeg.exe").is_file()):
            self.status.set("Не найден ffmpeg.exe в PATH или в папке программы.")
            return
        self.remember()
        host = self.host.get().strip()
        self.link.set("")
        if host:
            try:
                keys = {role: player_token(role=role) for role in self.roles.values()}
                self.mobile = Mobile(host, self.root, self.artists, artist, port, mount, self.skip,
                                     token=keys["admin"], roles=keys, database=self.database,
                                     seek_control=self.monitor.seek_control)
                self.update_link()
            except (OSError, ValueError) as exc:
                self.mobile = None
                self.link.set(f"Веб-плеер недоступен: {exc}")
        self.url.set(f"http://127.0.0.1:{port}{mount}")
        self.status.set("Подключение к Icecast…")
        self.launch(lambda: broadcast(self.artists[artist], int(port), mount, password,
                                      int(rate), float(fade), self.events.put,
                                      self.stop, self.skip, self.mobile, self.monitor), True)

    def poll(self):
        if self.mobile:
            with self.mobile.lock:
                artist = self.mobile.stations.get(self.mobile.active)
                count = self.mobile.listeners
            count_text=f"Слушают: {count}"
            if self.count.get()!=count_text:
                self.count.set(count_text)
            if artist and self.fields[1].get() != artist:
                self.fields[1].set(artist)
                self.remember()
        while not self.events.empty():
            item = self.events.get_nowait()
            if isinstance(item, dict):
                self.tag_groups = item
                self.saved.set(self.summary)
                self.regroup_stations(self.settings.get("artist",""))
            elif item is None:
                self.monitor.reset()
                self.close_qr()
                if self.mobile:
                    self.mobile.close()
                    self.count.set("Слушают: 0")
                    self.mobile = None
                self.link.set("")
                self.controls(False)
                self.url.set("")
            else:
                self.status.set(item)
        if self.closing and not self.busy:
            self.window.destroy()
        else:
            self.window.after(100, self.poll)

    def close(self):
        self.remember()
        self.closing = True
        self.stop.set()


def main():
    window = tk.Tk()
    Studio(window)
    window.mainloop()


if __name__ == "__main__":
    main()
