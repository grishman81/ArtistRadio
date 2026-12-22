"""Desktop controls for direct streaming to a local Icecast server."""
import queue
import shutil
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from src.library.scanner import LibraryScanner
from src.streaming.direct import broadcast
from src.mobile import Mobile


def catalog(root, stop, notify):
    if not root.is_dir():
        raise ValueError("Выбери папку с музыкой")
    artists = {}
    count = 0
    for track in LibraryScanner(root).scan():
        if stop.is_set():
            return {}
        parts = track.path.relative_to(root).parts
        name = track.artist.strip() or (parts[0] if len(parts) > 1 else "Без исполнителя")
        track.artist = name
        artists.setdefault(name, []).append(track)
        count += 1
        if count % 100 == 0:
            notify(f"Найдено треков: {count}")
    if not artists:
        raise ValueError("Нет читаемых треков в выбранной папке")
    return artists


class Studio:
    def __init__(self, window):
        self.window = window
        window.title("ArtistRadio • Icecast")
        window.columnconfigure(0, weight=1)
        panel = ttk.Frame(window, padding=20)
        panel.grid(sticky="ew")
        panel.columnconfigure(1, weight=1)
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.skip = threading.Event()
        self.artists = {}
        self.busy = self.closing = False
        self.fields = []
        self.status = tk.StringVar(value="Выбери папку и нажми «Сканировать».")
        ttk.Label(panel, text="ArtistRadio", font=("Segoe UI", 19, "bold")).grid(
            row=0, columnspan=3, sticky="w", pady=(0, 12))
        for i, (name, value, options) in enumerate([
            ("Папка музыки", r"D:\TestLibrary", None),
            ("Исполнитель", "", ()),
            ("Порт Icecast", "8000", None),
            ("Точка вещания", "/artist-radio.mp3", None),
            ("Пароль source", "", None),
            ("MP3, кбит/с", "320", (128, 192, 256, 320)),
            ("Переход, с", "5", None),
        ], 1):
            ttk.Label(panel, text=name).grid(row=i, column=0, sticky="w")
            if options is None:
                field = ttk.Entry(panel, width=36, show="*" if i == 5 else "")
                field.insert(0, value)
            else:
                field = ttk.Combobox(panel, values=options, state="readonly")
                field.set(value)
            field.grid(row=i, column=1, sticky="ew", padx=10, pady=4)
            self.fields.append(field)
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
        self.host.insert(0, "127.0.0.1")
        self.host.grid(row=11, column=1, sticky="ew", padx=10, pady=8)
        self.link = tk.StringVar()
        ttk.Entry(panel, textvariable=self.link, state="readonly").grid(
            row=12, columnspan=3, sticky="ew")
        ttk.Button(panel, text="Копировать", command=self.copy_link).grid(row=11, column=2)
        self.controls(False)
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.after(100, self.poll)

    def copy_link(self):
        if self.link.get().startswith("http://"):
            self.window.clipboard_clear()
            self.window.clipboard_append(self.link.get())

    def choose(self):
        path = filedialog.askdirectory()
        if path:
            self.fields[0].delete(0, "end")
            self.fields[0].insert(0, path)
            self.index()

    def controls(self, busy, live=False):
        self.busy = busy
        for widget in [self.host, self.browse, self.scan, *self.fields]:
            widget.state(["disabled" if busy else "!disabled"])
        self.play.state(["disabled" if busy or not self.artists else "!disabled"])
        self.next.state(["!disabled" if live else "disabled"])
        self.end.state(["!disabled" if busy else "disabled"])

    def launch(self, job, live=False):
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

    def index(self):
        self.root = Path(self.fields[0].get()).resolve()
        self.artists = {}
        self.fields[1].set("")
        self.fields[1].configure(values=())
        self.status.set("Поиск музыки…")
        self.launch(lambda: catalog(self.root, self.stop, self.events.put))

    def start(self):
        folder, artist, port, mount, password, rate, fade = [f.get() for f in self.fields]
        if Path(folder).resolve() != self.root:
            self.status.set("Папка изменилась. Нажми «Сканировать».")
            return
        if not (shutil.which("ffmpeg") or Path("ffmpeg.exe").is_file()):
            self.status.set("Не найден ffmpeg.exe в PATH или в папке программы.")
            return
        host = self.host.get().strip()
        if host:
            try:
                self.mobile = Mobile(host, self.root, self.artists, artist, port, mount, self.skip)
                self.link.set(self.mobile.url)
            except (OSError, ValueError) as exc:
                self.mobile = None
                self.link.set(f"Веб-плеер недоступен: {exc}")
        self.url.set(f"http://127.0.0.1:{port}{mount}")
        self.status.set("Подключение к Icecast…")
        self.launch(lambda: broadcast(self.artists[artist], int(port), mount, password,
                                      int(rate), float(fade), self.events.put,
                                      self.stop, self.skip, self.mobile), True)

    def poll(self):
        while not self.events.empty():
            item = self.events.get_nowait()
            if isinstance(item, dict):
                self.artists = item
                names = sorted(item, key=str.casefold)
                self.fields[1].configure(values=names)
                self.fields[1].set("Jennifer Lopez" if "Jennifer Lopez" in item else names[0])
                self.status.set(f"Исполнителей: {len(item)} • Треков: {sum(map(len, item.values()))}")
            elif item is None:
                if self.mobile:
                    self.mobile.close()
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
        self.closing = True
        self.stop.set()


def main():
    window = tk.Tk()
    Studio(window)
    window.mainloop()


if __name__ == "__main__":
    main()
