"""Desktop console. Tk owns the UI, the encoder publishes frame counts."""
from io import BytesIO
from types import SimpleNamespace
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageTk

from src.mobile import FolderCatalog, cover, info, key, station_title
from src.streaming.direct import RATE

BG, PANEL, WELL = "#15111a", "#211b26", "#302733"
FG, MUTED, RED, GREEN = "#fff8fa", "#bfb3c1", "#ff786e", "#69e5ae"
FONT = "Segoe UI"


def clock(seconds):
    m,s = divmod(int(max(0,seconds)),60)
    return f"{m}:{s:02}" if m < 60 else f"{m//60}:{m%60:02}:{s:02}"


class Monitor:
    def __init__(self):
        self.reset()

    def reset(self):
        self.started = self.track = self.upcoming = None
        self.frames = 0

    def begin(self,track,upcoming):
        self.track,self.upcoming,self.frames = track,upcoming,0

    def accept(self,block):
        if self.started is None:
            self.started = time.monotonic()
        self.frames += len(block)


def theme(root):
    root.configure(bg=BG)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".",background=PANEL,foreground=FG,font=(FONT,-14),
                    fieldbackground=WELL,bordercolor=WELL,lightcolor=WELL,darkcolor=WELL,
                    arrowcolor=FG,insertcolor=FG,selectbackground="#873f4a",selectforeground=FG)
    style.configure("TButton",background=WELL,padding=(11,8))
    style.map("TButton",background=[("active","#503946")],foreground=[("disabled","#908592")])
    style.map("TCombobox",fieldbackground=[("readonly",WELL)],foreground=[("readonly",FG)])
    style.map("TCheckbutton",background=[("active",PANEL)])
    root.option_add("*TCombobox*Listbox.background",WELL)
    root.option_add("*TCombobox*Listbox.foreground",FG)
    root.option_add("*TCombobox*Listbox.selectBackground","#873f4a")


def label(parent,text="",size=15,color=FG,bold=False,**kw):
    return tk.Label(parent,text=text,font=(FONT,-size,"bold" if bold else "normal"),
                    fg=color,bg=parent["bg"],anchor="w",bd=0,**kw)


def button(parent,text,command,primary=False):
    return tk.Button(parent,text=text,command=command,bg=RED if primary else WELL,
                     fg="#230f15" if primary else FG,activebackground="#934849",
                     activeforeground=FG,disabledforeground="#947f90",relief="flat",
                     bd=0,highlightthickness=0,cursor="hand2",font=(FONT,-15,"bold"),
                     padx=10,pady=9)


def bind_field(field):
    value=tk.StringVar(value=field.get())
    field.configure(textvariable=value)
    return value


def artwork(player,track,side,width,height):
    raw=cover(player,key(track))
    if not raw:
        return None
    with Image.open(BytesIO(raw)) as im:
        if im.width*im.height > 30000000:
            return None
        im.thumbnail((1200,1200))
        square=ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"),(side,side))
    glow=ImageOps.fit(square,(64,48)).filter(ImageFilter.GaussianBlur(10))
    glow=Image.blend(Image.new("RGB",(64,48),BG),glow,.38).resize((width,height))
    edge=Image.new("L",(width,height))
    draw=ImageDraw.Draw(edge)
    for i in range(32):
        draw.rectangle((i,i,width-i-1,height-i-1),outline=round(i*255/31))
    edge.paste(255,(32,32,width-32,height-32))
    out=Image.composite(glow,Image.new("RGB",(width,height),BG),edge)
    mask=Image.new("L",square.size)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,side-1,side-1),radius=18,fill=255)
    out.paste(square,((width-side)//2,(height-side)//2),mask)
    return out


class Dashboard:
    def __init__(self,studio):
        self.s=studio
        root=self.root=studio.window
        root.geometry(f"{min(1380,root.winfo_screenwidth()-40)}x{min(870,root.winfo_screenheight()-90)}")
        root.minsize(1000,620)
        self.last_image=self.ready=self.loading=self.photo=None
        self.values=[bind_field(f) for f in studio.fields]
        self.role=bind_field(studio.access)
        self.role.trace_add("write",studio.update_link)
        self.main=tk.Frame(root,bg=BG)
        root.rowconfigure(0,weight=1)
        self.main.grid(sticky="nsew")
        footer=tk.Frame(self.main,bg=PANEL,padx=18,pady=10)
        footer.pack(side="bottom",fill="x")
        self.elapsed=label(footer,"00:00",14)
        self.elapsed.pack(side="right")
        self.stats=label(footer,"MP3    •    44,1 кГц    •    Стерео",14,MUTED)
        self.stats.pack(side="left")
        self.message=label(footer,"",13,MUTED)
        self.message.pack(side="left",padx=20,fill="x",expand=True)
        sidebar=tk.Frame(self.main,bg="#1b151f",padx=12,pady=20)
        sidebar.pack(side="left",fill="y")
        label(sidebar,"▥  ArtistRadio",22,RED,True).pack(anchor="w",padx=8)
        label(sidebar,"STUDIO   /   2.0",12,MUTED,True).pack(anchor="w",padx=10,pady=(4,34))
        for title in ("Эфир","Станции","Медиатека","Очередь","Избранное","История"):
            b=button(sidebar,title,lambda t=title:self.view(t))
            b.configure(anchor="w",width=15,bg="#773941" if title=="Эфир" else sidebar["bg"])
            b.pack(fill="x",pady=3)
        button(sidebar,"Настройки",self.settings).pack(side="bottom",fill="x")
        self.scan=button(sidebar,"Сканировать",lambda: None if studio.busy else studio.index())
        self.scan.pack(side="bottom",fill="x",pady=8)
        area=tk.Frame(self.main,bg=BG,padx=22,pady=16)
        area.pack(fill="both",expand=True)
        top=tk.Frame(area,bg=BG)
        top.pack(fill="x",pady=(0,12))
        label(top,textvariable=studio.count,size=15).pack(side="right")
        self.station=label(top,"ArtistRadio",26,FG,True)
        self.station.pack(fill="x")
        self.live=label(top,"●  ОЖИДАНИЕ",13,RED,True)
        self.live.pack(fill="x",pady=(4,0))
        right=tk.Frame(area,bg=BG,width=352)
        right.pack(side="right",fill="y",padx=(20,0))
        right.pack_propagate(False)
        controls=tk.Frame(right,bg=PANEL,padx=14,pady=12)
        controls.pack(fill="x")
        controls.columnconfigure(1,weight=1)
        label(controls,"Вещание",21,FG,True).grid(row=0,column=0,sticky="w")
        self.connected=label(controls,"Icecast",13,MUTED)
        self.connected.grid(row=0,column=1,sticky="e")
        self.inputs=[]
        for row,(name,index) in enumerate([("Станция",1),("Кбит/с",5),("Переход, с",6),("Порт",2),("Поток",3)],1):
            label(controls,name,14,MUTED).grid(row=row,column=0,pady=10,sticky="w",padx=(0,10))
            if index in (1,5):
                w=ttk.Combobox(controls,textvariable=self.values[index],state="readonly",width=17,
                               values=() if index==1 else ("128","192","256","320"))
            elif index==6:
                w=tk.Scale(controls,variable=self.values[6],from_=0,to=12,resolution=.5,
                           orient="horizontal",bg=PANEL,fg=FG,troughcolor=WELL,activebackground=RED,
                           highlightthickness=0,bd=0,sliderlength=16,font=(FONT,-12))
            else:
                w=ttk.Entry(controls,textvariable=self.values[index],width=17)
            w.grid(row=row,column=1,sticky="ew")
            self.inputs.append(w)
        access=tk.Frame(right,bg=PANEL,padx=14,pady=12)
        access.pack(fill="both",expand=True,pady=(12,0))
        ah=tk.Frame(access,bg=PANEL)
        ah.pack(fill="x")
        ttk.Checkbutton(ah,text="HTTPS",variable=studio.public,command=studio.update_link).pack(side="right")
        label(ah,"Доступ к эфиру",19,FG,True).pack(side="left")
        self.roles=ttk.Combobox(access,textvariable=self.role,state="readonly",values=list(studio.roles))
        self.roles.pack(fill="x",pady=9)

        label(access,textvariable=studio.link,size=13,color=MUTED).pack(fill="x")
        links=tk.Frame(access,bg=PANEL)
        links.pack(fill="x",pady=(10,0))
        self.qr=button(links,"QR-код",studio.show_qr)
        self.qr.pack(side="left",padx=(0,8))
        self.copy=button(links,"Копировать ссылку",studio.copy_link)
        self.copy.pack(fill="x")
        label(access,textvariable=studio.saved,size=13,color=MUTED,wraplength=310,justify="left").pack(fill="x",pady=10)
        center=tk.Frame(area,bg=BG)
        center.pack(fill="both",expand=True)
        self.canvas=tk.Canvas(center,bg=BG,highlightthickness=0,width=50,height=60)
        self.canvas.pack(fill="both",expand=True)
        title=tk.Frame(center,bg=BG)
        title.pack(fill="x",pady=(8,0))
        self.heart=button(title,"♡",self.like)
        self.heart.pack(side="right")
        self.song=label(title,"Эфир остановлен",22,FG,True)
        self.song.pack(fill="x")
        self.artist=label(center,"Выбери станцию",16,RED)
        self.artist.pack(fill="x")
        self.graph=tk.Canvas(center,bg=BG,height=32,highlightthickness=0,width=20)
        self.graph.pack(fill="x",pady=6)
        act=tk.Frame(center,bg=BG)
        act.pack(fill="x")
        self.next=button(act,"▶▶   Следующий",self.skip)
        self.next.pack(side="right",padx=(10,0))
        self.play=button(act,"Начать эфир",self.toggle,True)
        self.play.pack(fill="x")
        self.future=label(center,"Далее в эфире",14,MUTED)
        self.future.pack(fill="x",pady=(16,2))
        self.names=None
        self.popup=None
        root.after(100,self.tick)

    def settings(self):
        w=self.s.settings_window
        w.deiconify()
        w.lift()

    def toggle(self):
        s=self.s
        if s.busy:
            s.stop.set()
        elif not s.artists:
            self.settings()
        elif not self.values[4].get():
            self.settings()
            s.fields[4].focus_set()
        elif self.values[1].get() in s.artists:
            s.start()

    def skip(self):
        if self.s.busy and self.s.monitor.started:
            self.s.skip.set()

    def like(self):
        p,t=self.s.mobile,self.s.monitor.track
        if p and t and p.favorite([key(t)],key(t) in p.favorites)!=200:
            self.s.status.set("Не удалось сохранить избранное")

    def view(self,title):
        if self.popup and self.popup.winfo_exists():
            self.popup.destroy()
        if title=="Эфир":
            return
        s=self.s
        station=title=="Станции"
        library=title=="Медиатека"
        w=self.popup=tk.Toplevel(self.root,bg=PANEL,padx=20,pady=18)
        w.title("ArtistRadio   /   "+title)
        w.geometry("740x520")
        w.transient(self.root)
        w.bind("<Escape>",lambda e:w.destroy())
        label(w,title,23,FG,True).pack(fill="x")
        query=tk.StringVar()
        search=ttk.Entry(w,textvariable=query)
        search.pack(fill="x",pady=12)
        search.focus_set()
        folder_stack=[("root","Папки")]
        folder_index=None
        folder_source=None
        offset=0
        if library:
            folder_bar=tk.Frame(w,bg=PANEL)
            folder_bar.pack(fill="x",pady=(0,8))
            trail=label(folder_bar,"Папки",14,MUTED,wraplength=550,justify="left")
            trail.pack(side="left",fill="x",expand=True)
            up=button(folder_bar,"↑ Вверх",lambda:back())
            up.pack(side="right")
        note=label(w,"",14,RED)
        note.pack(side="bottom",fill="x",pady=6)
        actions=tk.Frame(w,bg=PANEL)
        actions.pack(side="bottom",fill="x",pady=8)
        bar=ttk.Scrollbar(w)
        bar.pack(side="right",fill="y")
        box=tk.Listbox(w,bg=BG,fg=FG,selectbackground="#853944",font=(FONT,-16),
                       highlightthickness=0,bd=0,exportselection=False,yscrollcommand=bar.set)
        box.pack(fill="both",expand=True)
        bar.configure(command=box.yview)
        rows=[]
        player=version=None

        def refresh(*_,msg=""):
            nonlocal player,version,folder_index,folder_source,offset
            player=p=s.mobile
            rows.clear()
            box.delete(0,"end")
            if station:
                data=({"title":a,"artist":str(len(s.artists[a]))+" тр.","id":a}
                      for a in sorted(s.artists,key=str.casefold))
            elif library:
                if folder_source is not s.artists:
                    folder_source=s.artists
                    folder_index=FolderCatalog(getattr(s,"root",None),
                                               (t for group in s.artists.values() for t in group))
                    folder_stack[:]=[("root","Папки")]
                    offset=0
                term=query.get().strip()
                data=folder_index.children(folder_stack[-1][0],term)
                trail.configure(text="Результаты поиска" if term else " / ".join(name for _,name in folder_stack))
                up.configure(state="normal" if term or len(folder_stack)>1 else "disabled")
                total=len(data)
                offset=min(offset,max(0,(total-1)//500*500))
                prev.configure(state="normal" if offset else "disabled")
                following.configure(state="normal" if offset+500<total else "disabled")
                data=data[offset:offset+500]
                for row in data:
                    rows.append(row)
                    name="  📁  "+row["name"] if row["kind"]=="folder" else "  ♫  "+row["filename"]
                    if term and row.get("location"):
                        name+="   ·   "+row["location"]
                    box.insert("end",name)
                note.configure(text=msg or (f"Элементов: {total}  ·  {offset+1}–{offset+len(rows)}" if total else "Нет музыкальных файлов"))
                return
            elif not p:
                data=[]
                msg="Раздел доступен при вещании с веб-плеером"
            elif title=="Очередь":
                snap=p.snapshot()
                data,version=snap["queue"],snap["version"]
            elif title=="История":
                with p.lock:
                    data=list(p.history)
            else:
                data=(info(p.tracks[i]) for i in list(p.favorites) if i in p.tracks)
            term=query.get().casefold().strip()
            names=[]
            for row in data:
                name="   ·   ".join(str(x) for x in (row["title"],row["artist"],row.get("album"),row.get("year")) if x)
                if term in name.casefold():
                    rows.append(row)
                    names.append("  "+name)
                    if len(rows)>=500:
                        break
            if names:
                box.insert("end",*names)
            note.configure(text=msg or ("Первые 500 результатов. Уточни поиск." if len(rows)==500
                                        else f"Найдено   {len(rows)}"))

        def perform(action):
            p=s.mobile
            if player is not p:
                refresh(msg="Состояние эфира изменилось. Выбери заново.")
                return
            if not box.curselection():
                note.configure(text="Выбери строку в списке")
                return
            row=rows[box.curselection()[0]]
            uid=row["id"]
            if library and row["kind"]=="folder":
                if action=="now":
                    folder_stack.append((uid,row["name"]))
                    offset_page(0,reset=True)
                else:
                    note.configure(text="Открой папку, чтобы добавить трек")
                return
            code=409
            if station and not s.busy and uid in s.artists:
                self.values[1].set(uid)
                w.destroy()
                return
            if not p:
                note.configure(text="Для управления запусти эфир с веб-плеером")
                return
            if station:
                with p.lock:
                    target=next((k for k,v in p.stations.items() if v==uid),None)
                    if target==p.active:
                        code=204
                    elif (target and p.live() and not p.state["fade"] and not p.skip.is_set()
                          and p.pending is None and not p.immediate and not p.inflight):
                        p.pending=target
                        p.switch_error=None
                        p.skip.set()
                        code=202
            elif action=="remove":
                if not row.get("editable"):
                    note.configure(text="Этот трек уже готовится к эфиру или выбран автоматически")
                    return
                code,_=p.edit_queue("/remove",{"version":[version],"id":[uid]})
            elif action=="unlike":
                code=p.favorite([uid],True)
            else:
                code=p.request_track(uid,action=="now")
            if code==202 and action=="now":
                w.destroy()
                return
            refresh(msg={200:"Готово",202:"Добавлено в очередь",204:"Уже в эфире" if station else "Уже в очереди",
                         409:"Эфир занят. Повтори после перехода.",429:"Очередь заполнена",
                         412:"Очередь изменилась. Выбери заново."}.get(code,"Не удалось выполнить действие"))

        def offset_page(delta,reset=False):
            nonlocal offset
            offset=0 if reset else max(0,offset+delta)
            refresh()

        def back():
            if query.get():
                query.set("")
            elif len(folder_stack)>1:
                folder_stack.pop()
                offset_page(0,reset=True)

        def search_changed(*_):
            offset_page(0,reset=True)

        button(actions,"Выбрать" if station else "Открыть / в эфир" if library else "В эфир сейчас",lambda:perform("now"),True).pack(side="left")
        if not station:
            for caption,action in ([("Убрать","remove")] if title=="Очередь" else [("+ В очередь","add")]):
                button(actions,caption,lambda a=action:perform(a)).pack(side="left",padx=8)
            if title=="Избранное":
                button(actions,"Убрать",lambda:perform("unlike")).pack(side="left")
        button(actions,"Обновить",refresh).pack(side="right")
        if library:
            def open_selected(_event):
                if box.curselection() and rows[box.curselection()[0]]["kind"]=="folder":
                    perform("now")
            box.bind("<Double-Button-1>",open_selected)
            box.bind("<Return>",open_selected)
            following=button(actions,"›",lambda:offset_page(500))
            following.pack(side="right",padx=4)
            prev=button(actions,"‹",lambda:offset_page(-500))
            prev.pack(side="right")
        query.trace_add("write",search_changed if library else refresh)
        refresh()

    def paint(self,t):
        c=self.canvas
        width,height=c.winfo_width(),c.winfo_height()
        if min(width,height)<70:
            return
        wanted=(t.path if t else None,width,height)
        if self.ready:
            tag,img=self.ready
            self.ready=self.loading=None
            if tag==wanted and img is not None:
                self.photo=ImageTk.PhotoImage(img)
                c.delete("all")
                c.create_image(0,0,image=self.photo,anchor="nw")
        if wanted==self.last_image or self.loading:
            return
        self.last_image=wanted
        c.delete("all")
        c.create_text(width//2,height//2,text="▥  ArtistRadio",font=(FONT,-26,"bold"),fill=RED)
        if t:
            self.loading=wanted
            player=SimpleNamespace(root=self.s.root,tracks={key(t):t})
            def render():
                try:
                    img=artwork(player,t,min(width,height)-24,width,height)
                except Exception:
                    img=None
                self.ready=(wanted,img)
            threading.Thread(target=render,daemon=True).start()

    def draw(self,pos,duration):
        g=self.graph
        w=g.winfo_width()
        g.delete("all")
        g.create_line(0,6,w,6,width=4,fill=WELL)
        if duration:
            g.create_line(0,6,w*min(1,pos/duration),6,width=4,fill=RED)
        for x,anchor,value in [(0,"w",clock(pos)),(w,"e","−"+clock(duration-pos))]:
            g.create_text(x,21,anchor=anchor,text=value,font=(FONT,-13),fill=MUTED)

    def tick(self):
        s=self.s
        m,p=s.monitor,s.mobile
        if self.names is not s.artists:
            self.names=s.artists
            self.inputs[0].configure(values=sorted(s.artists,key=str.casefold))
        name=self.values[1].get()
        tracks=s.artists.get(name,[])
        t=m.track
        snap=p.snapshot() if p else {}
        live=m.started is not None
        for i,widget in enumerate(self.inputs):
            widget.configure(state="disabled" if s.busy else "readonly" if i<2 else "normal")
        self.play.configure(text=("Стоп" if s.next.instate(["!disabled"]) else "Отменить") if s.busy
                            else "Начать эфир" if tracks else "Настроить")
        for b,enabled in [(self.scan,not s.busy),(self.next,live and not snap.get("fade")),
                          (self.heart,p and t),(self.copy,s.selected_url()),(self.qr,s.selected_url())]:
            b.configure(state="normal" if enabled else "disabled")
        liked=p and t and key(t) in p.favorites
        self.heart.configure(text="♥" if liked else "♡",fg=RED if liked else FG)
        self.station.configure(text=station_title(s.artists,name)+" Radio" if name else "ArtistRadio")
        self.live.configure(text="●  В ЭФИРЕ" if live else "●  ОЖИДАНИЕ",fg=RED if live else MUTED)
        self.connected.configure(text="●  Icecast" if live else "○  Icecast",fg=GREEN if live else MUTED)
        self.message.configure(text=s.status.get()[:85])
        self.elapsed.configure(text=clock(time.monotonic()-m.started if live else 0))
        self.song.configure(text=(t.title or t.path.stem) if t else "Эфир остановлен")
        self.artist.configure(text=t.artist if t else station_title(s.artists,name) or "Выбери станцию")
        queue=snap.get("queue") or ([info(m.upcoming)] if m.upcoming else [])
        self.future.configure(text="Далее   •   "+(" — ".join([queue[0]["artist"],queue[0]["title"]]) if queue else "—"))
        self.paint(t or (tracks[0] if tracks else None))
        self.draw(snap.get("position",m.frames/RATE),(t.duration or 0) if t else 0)
        self.root.after(100,self.tick)
