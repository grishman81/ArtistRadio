"""Desktop console. Tk owns the UI, the encoder publishes frame counts."""
from io import BytesIO
from types import SimpleNamespace
import threading
import math
import time
import tkinter as tk
from tkinter import ttk, messagebox

from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageTk

from src.mobile import FolderCatalog, cover, info, key, natural_name, station_title
from src.streaming.direct import RATE, SeekControl

BG, PANEL, WELL = "#17131d", "#211c28", "#302937"
SIDEBAR, BORDER = "#1c1722", "#403747"
FG, MUTED, RED, GREEN = "#f8f4f8", "#b8aebd", "#ff8277", "#72e0af"
FONT = "Segoe UI"
REFRESH_MS = 250
GEOMETRY_SETTLE_SECONDS = .20
ALL_CATEGORIES = "Все категории"


def rounded_image(root, fill, border=None, radius=10, size=(44,28), background=BG):
    # Render at 3x for crisp antialiased corners on standard and high DPI desktops.
    w,h=size
    im=Image.new("RGB",(w*3,h*3),background)
    ImageDraw.Draw(im).rounded_rectangle((0,0,w*3-1,h*3-1),radius=radius*3,
                                        fill=fill,outline=border,width=3 if border else 0)
    return ImageTk.PhotoImage(im.resize(size,Image.Resampling.LANCZOS),master=root)


def dark_caption(window):
    """Use the Windows native dark title bar where available."""
    try:
        import ctypes
        if not hasattr(ctypes,"windll"):
            return
        window.update_idletasks()
        get_ancestor=ctypes.windll.user32.GetAncestor
        get_ancestor.argtypes=[ctypes.c_void_p,ctypes.c_uint]
        get_ancestor.restype=ctypes.c_void_p
        hwnd=get_ancestor(window.winfo_id(),2)
        enabled=ctypes.c_int(1)
        set_attr=ctypes.windll.dwmapi.DwmSetWindowAttribute
        set_attr.argtypes=[ctypes.c_void_p,ctypes.c_uint,ctypes.c_void_p,ctypes.c_uint]
        if hwnd:
            set_attr(hwnd,20,ctypes.byref(enabled),ctypes.sizeof(enabled))
            rounded=ctypes.c_int(2)
            set_attr(hwnd,33,ctypes.byref(rounded),ctypes.sizeof(rounded))
    except (AttributeError,OSError,tk.TclError):
        pass


def clock(seconds):
    m,s = divmod(int(max(0,seconds)),60)
    return f"{m}:{s:02}" if m < 60 else f"{m//60}:{m%60:02}:{s:02}"


class Monitor:
    def __init__(self):
        self.seek_control=SeekControl()
        self.reset()

    def reset(self):
        self.seek_control.reset()
        self.started = self.track = self.upcoming = None
        self.frames = 0

    def begin(self,track,upcoming):
        self.track,self.upcoming,self.frames = track,upcoming,0

    def seek_to(self,frames):
        self.frames=frames

    def accept(self,block):
        if self.started is None:
            self.started = time.monotonic()
        self.frames += len(block)


def theme(root):
    root.configure(bg=BG)
    style=ttk.Style(root)
    style.theme_use("clam")
    style.configure(".",background=PANEL,foreground=FG,font=(FONT,-14),
                    fieldbackground=WELL,bordercolor=BORDER,lightcolor=WELL,darkcolor=WELL,
                    arrowcolor=FG,insertcolor=FG,selectbackground="#75434c",selectforeground=FG)
    style.configure("TEntry",padding=(10,8))
    style.configure("TCombobox",padding=(8,7))
    style.map("TCombobox",fieldbackground=[("disabled","#282330"),("readonly",WELL)],
              foreground=[("disabled",MUTED),("readonly",FG)])
    style.map("TEntry",fieldbackground=[("disabled","#282330")],foreground=[("disabled",MUTED)])
    style.map("TCheckbutton",background=[("active",PANEL)])
    root.option_add("*TCombobox*Listbox.background",WELL)
    root.option_add("*TCombobox*Listbox.foreground",FG)
    root.option_add("*TCombobox*Listbox.selectBackground","#75434c")
    # Keep Tk's native focus, keyboard and disabled behavior; draw only the button surface.
    root._studio_images=[]
    for name,palette,ink,anchor,back in [
        ("Action",(WELL,"#3d3346","#514050","#282330"),FG,"center",BG),
        ("PanelAction",(WELL,"#3d3346","#514050","#282330"),FG,"center",PANEL),
        ("SideAction",(WELL,"#3d3346","#514050","#282330"),FG,"center",SIDEBAR),
        ("Primary",(RED,"#ff9b91","#e5685e","#44313a"),"#261419","center",BG),
        ("PanelPrimary",(RED,"#ff9b91","#e5685e","#44313a"),"#261419","center",PANEL),
        ("Navigation",(SIDEBAR,"#342b3b","#413442",SIDEBAR),FG,"w",SIDEBAR),
        ("Selected",("#55323f","#663d49","#71414d","#55323f"),RED,"w",SIDEBAR),
        ("Favorite",("#492a38","#663b49","#753e4a","#282330"),RED,"center",BG),
    ]:
        normal,hover,pressed,disabled=[rounded_image(root,color,
            BORDER if name.endswith("Action") else None,background=back) for color in palette]
        focus=rounded_image(root,palette[0],RED,background=back)
        root._studio_images.extend([normal,hover,pressed,disabled,focus])
        element="Studio."+name+".border"
        # A solid corner matching the parent prevents the native ttk hover
        # background from leaking through transparent pixels in the button skin.
        style.element_create(element,"image",normal,("disabled",disabled),
                             ("pressed",pressed),("active",hover),("focus",focus),
                             border=12,sticky="nsew")
        st=name+".TButton"
        layout=[(element,{"sticky":"nsew","children":[
            ("Button.padding",{"sticky":"nsew","children":[("Button.label",{"sticky":"nsew"})]})]})]
        for style_name in ([st,"TButton"] if name=="PanelAction" else [st]):
            style.layout(style_name,layout)
            style.configure(style_name,background=back,foreground=ink,anchor=anchor,padding=(13,9),
                            font=(FONT,-14,"bold"))
            style.map(style_name,background=[("active",back),("pressed",back),("disabled",back),("focus",back)],
                      foreground=[("disabled","#9b909e")])
    style.configure("Horizontal.TScale",background=RED,troughcolor=WELL,
                    bordercolor=WELL,lightcolor=RED,darkcolor=RED)
    style.configure("TButton",padding=(12,8))
    # Menubuttons have a separate native layout; keep the indicator and
    # keyboard/menu semantics, replacing the same square hover surface.
    style.layout("TMenubutton",[("Studio.PanelAction.border",{"sticky":"nsew","children":[
        ("Menubutton.indicator",{"side":"right"}),
        ("Menubutton.padding",{"sticky":"ew","children":[("Menubutton.label",{"sticky":"ew"})]})
    ]})])
    style.configure("TMenubutton",background=PANEL,padding=(12,8),font=(FONT,-14,"bold"))
    style.map("TMenubutton",background=[("active",PANEL),("pressed",PANEL),("disabled",PANEL)])
    style.configure("Vertical.TScrollbar",background=WELL,troughcolor=PANEL,
                    arrowcolor=MUTED,bordercolor=PANEL,lightcolor=WELL,darkcolor=WELL)
    style.configure("Studio.Treeview",background=PANEL,fieldbackground=PANEL,foreground=FG,
                    borderwidth=0,rowheight=34,font=(FONT,-15))
    style.map("Studio.Treeview",background=[("selected","#533442")],foreground=[("selected",FG)])
    style.configure("Studio.Treeview.Heading",background=WELL,foreground=MUTED,
                    padding=(9,8),font=(FONT,-13,"bold"),relief="flat")
    style.map("Studio.Treeview.Heading",background=[("active",WELL)])


def label(parent,text="",size=15,color=FG,bold=False,**kw):
    return tk.Label(parent,text=text,font=(FONT,-size,"bold" if bold else "normal"),
                    fg=color,bg=parent["bg"],anchor="w",bd=0,**kw)


class RoundedPanel(tk.Frame):
    """The rounded surface is a retained canvas behind ordinary Tk children."""
    def __init__(self,parent,*,bg=PANEL,radius=14,border=BORDER,**kw):
        super().__init__(parent,bg=bg,bd=0,highlightthickness=0,**kw)
        self.radius=radius
        self.surface=tk.Canvas(self,bg=parent["bg"],bd=0,highlightthickness=0)
        self.surface.place(x=0,y=0,relwidth=1,relheight=1,bordermode="outside")
        self.shape=self.surface.create_polygon(0,0,0,0,fill=bg,outline=border or bg,
                                               width=1,smooth=True,splinesteps=16)
        self.surface.bind("<Configure>",self.resize_surface)
        self.tk.call("lower",self.surface._w)

    def resize_surface(self,event):
        x,y=1,1
        w,h=event.width-1,event.height-1
        if w<3 or h<3:
            return
        r=min(self.radius,(w-x)/2,(h-y)/2)
        self.surface.coords(self.shape,
            x+r,y,x+r,y,w-r,y,w-r,y,w,y,w,y+r,w,y+r,
            w,h-r,w,h-r,w,h,w-r,h,w-r,h,
            x+r,h,x+r,h,x,h,x,h-r,x,h-r,
            x,y+r,x,y+r,x,y,x+r,y)


def button(parent,text,command,primary=False):
    prefix="Panel" if parent["bg"]==PANEL else "Side" if parent["bg"]==SIDEBAR and not primary else ""
    return ttk.Button(parent,text=text,command=command,
                      style=prefix+("Primary.TButton" if primary else "Action.TButton"),takefocus=True)


def configure_changed(widget, **options):
    """Avoid invalidating Tk widget layouts/paint when the displayed value is unchanged."""
    changed = {name: value for name, value in options.items()
               if str(widget.cget(name)) != str(value)}
    if changed:
        widget.configure(**changed)


def station_rows(groups, root):
    """Use the web player's folder categories, but without requiring a live stream."""
    folders=getattr(groups,"folders",{})
    rows=[]
    for name in sorted(groups,key=natural_name):
        if not groups[name]:
            continue
        category=""
        if root is not None and name in folders:
            try:
                rel=folders[name].relative_to(root)
                category=" / ".join(rel.parts[:-1]) if len(rel.parts)>1 else ""
            except ValueError:
                pass
        rows.append(dict(id=name,name=station_title(groups,name),category=category,
                         count=len(groups[name])))
    return rows


def filter_stations(rows, category="", query=""):
    term=query.strip().casefold()
    return [row for row in rows
            if (not category or row["category"]==category)
            and term in " ".join((row["name"],row["category"])).casefold()]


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
    # Draw a softly colored backdrop using the real album art and a vignette.
    glow=ImageOps.fit(square,(width,height)).filter(ImageFilter.GaussianBlur(max(28,side//8)))
    glow=Image.blend(Image.new("RGB",(width,height),BG),glow,.48)
    mask=Image.new("L",(width,height))
    feather=max(12,min(48,min(width,height)//6))
    ImageDraw.Draw(mask).rounded_rectangle((feather,feather,width-feather-1,height-feather-1),
                                           radius=24,fill=255)
    mask=mask.filter(ImageFilter.GaussianBlur(feather//2))
    out=Image.composite(glow,Image.new("RGB",(width,height),BG),mask)
    shadow=Image.new("L",(width,height))
    x,y=(width-side)//2,(height-side)//2
    ImageDraw.Draw(shadow).rounded_rectangle((x+1,y+7,x+side-1,y+side+6),radius=20,fill=160)
    out=Image.composite(Image.new("RGB",(width,height),"#0d0911"),out,shadow.filter(ImageFilter.GaussianBlur(12)))
    mask=Image.new("L",square.size)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,side-1,side-1),radius=min(20,side//8),fill=255)
    out.paste(square,(x,y),mask)
    return out


class Dashboard:
    def __init__(self,studio):
        self.s=studio
        root=self.root=studio.window
        root.geometry(f"{min(1440,root.winfo_screenwidth()-40)}x{min(900,root.winfo_screenheight()-90)}")
        root.minsize(1120,720)
        root.after_idle(lambda:dark_caption(root))
        self.last_image=self.ready=self.loading=self.photo=None
        self.graph_items=self.graph_state=None
        self.seek_preview=None
        self.last_geometry_change=float("-inf")
        root.bind("<Configure>",self.geometry_changed,add="+")
        self.values=[bind_field(f) for f in studio.fields]
        self.role=bind_field(studio.access)
        self.role.trace_add("write",studio.update_link)
        self.main=tk.Frame(root,bg=BG)
        root.rowconfigure(0,weight=1)
        self.main.grid(sticky="nsew")
        footer=RoundedPanel(self.main,bg=SIDEBAR,padx=20,pady=9,radius=12)
        footer.pack(side="bottom",fill="x")
        self.elapsed=label(footer,"0:00",13)
        self.elapsed.pack(side="right")
        self.footer_live=label(footer,"○  Эфир остановлен",13,MUTED)
        self.footer_live.pack(side="left")
        self.stats=label(footer,"MP3  ·  44,1 кГц  ·  Стерео",13,MUTED)
        self.stats.pack(side="left",padx=18)
        self.message=label(footer,"",13,MUTED)
        self.message.pack(side="left",fill="x",expand=True)
        sidebar=tk.Frame(self.main,bg=SIDEBAR,padx=12,pady=20,width=208)
        sidebar.pack(side="left",fill="y")
        sidebar.pack_propagate(False)
        brand=tk.Frame(sidebar,bg=SIDEBAR)
        brand.pack(fill="x",padx=8,pady=(0,30))
        label(brand,"▥",25,RED,True).pack(side="left",padx=(0,8))
        logo=tk.Frame(brand,bg=SIDEBAR)
        logo.pack(side="left")
        label(logo,"ArtistRadio",21,FG,True).pack(anchor="w")
        label(logo,"STUDIO  2.0",11,MUTED,True).pack(anchor="w",pady=(1,0))
        self.nav={}
        for title,icon in [("Эфир","◉"),("MIX","♫"),("Станции","▦"),("Медиатека","♫"),("Очередь","☷"),("Избранное","♡"),("История","◷")]:
            b=button(sidebar,icon+"   "+title,lambda t=title:self.view(t))
            b.configure(style="Selected.TButton" if title=="Эфир" else "Navigation.TButton")
            b.pack(fill="x",pady=3)
            self.nav[title]=b
        button(sidebar,"Настройки",self.settings).pack(side="bottom",fill="x")
        self.scan=button(sidebar,"↻   Сканировать",lambda: None if studio.busy else studio.index())
        self.scan.pack(side="bottom",fill="x",pady=8)
        area=tk.Frame(self.main,bg=BG,padx=24,pady=16)
        area.pack(fill="both",expand=True)
        top=tk.Frame(area,bg=BG)
        top.pack(fill="x",pady=(0,14))
        indicator=RoundedPanel(top,padx=12,pady=9)
        indicator.pack(side="right",anchor="n",padx=(10,0))
        label(indicator,"◉",15,RED).pack(side="left",padx=(0,7))
        label(indicator,textvariable=studio.count,size=14).pack(side="left")
        self.station=label(top,"ArtistRadio",27,FG,True)
        self.station.pack(fill="x")
        live_row=tk.Frame(top,bg=BG)
        live_row.pack(fill="x",pady=(4,0))
        self.live_dot=tk.Canvas(live_row,bg=BG,width=20,height=20,bd=0,highlightthickness=0)
        self.live_dot.pack(side="left")
        self.pulse_ring=self.live_dot.create_oval(5,5,15,15,outline="",fill=BG)
        self.pulse_core=self.live_dot.create_oval(6,6,14,14,outline="",fill=MUTED)
        self.live=label(live_row,"ОЖИДАНИЕ",13,MUTED,True)
        self.live.pack(side="left")
        self.content=tk.Frame(area,bg=BG)
        self.content.pack(fill="both",expand=True)
        self.home=tk.Frame(self.content,bg=BG)
        self.home.pack(fill="both",expand=True)
        right=tk.Frame(self.home,bg=BG,width=342)
        right.pack(side="right",fill="y",padx=(22,0))
        right.pack_propagate(False)
        controls=RoundedPanel(right,padx=16,pady=10)
        controls.pack(fill="x")
        controls.columnconfigure(1,weight=1)
        label(controls,"Вещание",20,FG,True).grid(row=0,column=0,sticky="w",pady=(0,6))
        self.connected=label(controls,"○ Icecast",12,MUTED)
        self.connected.grid(row=0,column=1,sticky="e",pady=(0,6))
        self.inputs=[]
        for row,(name,index) in enumerate([("Станция",1),("Кбит/с",5),("Crossfade",6),("Порт",2),("Поток",3)],1):
            label(controls,name,13,MUTED).grid(row=row,column=0,pady=4,sticky="w",padx=(0,10))
            if index in (1,5):
                w=ttk.Combobox(controls,textvariable=self.values[index],state="readonly",width=15,
                               values=() if index==1 else ("128","192","256","320"))
                w.grid(row=row,column=1,sticky="ew")
            elif index==6:
                fade=tk.Frame(controls,bg=PANEL)
                fade.grid(row=row,column=1,sticky="ew")
                label(fade,textvariable=self.values[6],size=13,color=RED).pack(side="right",padx=(6,0))
                w=ttk.Scale(fade,variable=self.values[6],from_=0,to=12,orient="horizontal",
                            command=lambda value:self.values[6].set(str(round(float(value)*2)/2)))
                w.pack(side="left",fill="x",expand=True)
            else:
                w=ttk.Entry(controls,textvariable=self.values[index],width=15)
                w.grid(row=row,column=1,sticky="ew")
            self.inputs.append(w)
        access=RoundedPanel(right,padx=16,pady=10)
        access.pack(fill="x",pady=(14,0))
        ah=tk.Frame(access,bg=PANEL)
        ah.pack(fill="x")
        ttk.Checkbutton(ah,text="HTTPS",variable=studio.public,command=studio.update_link).pack(side="right")
        label(ah,"Доступ к эфиру",19,FG,True).pack(side="left")
        label(access,"Роль слушателя",13,MUTED).pack(fill="x",pady=(8,4))
        self.roles=ttk.Combobox(access,textvariable=self.role,state="readonly",values=list(studio.roles))
        self.roles.pack(fill="x")
        linkbox=RoundedPanel(access,bg=WELL,padx=10,pady=9,radius=10,border=None)
        linkbox.pack(fill="x",pady=(8,0))
        label(linkbox,textvariable=studio.link,size=12,color=MUTED,wraplength=275,justify="left").pack(fill="x")
        links=tk.Frame(access,bg=PANEL)
        links.pack(fill="x",pady=(10,0))
        self.qr=button(links,"QR-код",studio.show_qr)
        self.qr.pack(side="left",padx=(0,7))
        self.copy=button(links,"Копировать",studio.copy_link)
        self.copy.pack(fill="x",expand=True)
        label(access,textvariable=studio.saved,size=12,color=MUTED,wraplength=290,justify="left").pack(fill="x",pady=(11,0))
        center=tk.Frame(self.home,bg=BG)
        center.pack(fill="both",expand=True)
        self.canvas=tk.Canvas(center,bg=BG,highlightthickness=0,width=50,height=60)
        self.canvas.pack(fill="both",expand=True,pady=(0,8))
        title=tk.Frame(center,bg=BG)
        title.pack(fill="x")
        self.heart=button(title,"♡",self.like)
        self.heart.configure(width=3)
        self.heart.pack(side="right",padx=(8,0))
        self.song=label(title,"Эфир остановлен",25,FG,True)
        self.song.pack(fill="x")
        self.artist=label(center,"Выбери станцию",16,MUTED)
        self.artist.pack(fill="x",pady=(3,0))
        self.graph=tk.Canvas(center,bg=BG,height=35,highlightthickness=0,width=20)
        self.graph.pack(fill="x",pady=(13,9))
        self.graph.bind("<ButtonPress-1>",self.seek_press)
        self.graph.bind("<B1-Motion>",self.seek_move)
        self.graph.bind("<ButtonRelease-1>",self.seek_release)
        act=tk.Frame(center,bg=BG)
        act.pack(fill="x")
        self.next=button(act,"Следующий  ›",self.skip)
        self.next.pack(side="right",padx=(10,0))
        self.play=button(act,"▶   Начать эфир",self.toggle,True)
        self.play.pack(fill="x")
        upcoming=RoundedPanel(center,padx=14,pady=12)
        upcoming.pack(fill="x",pady=(18,2))
        label(upcoming,"♫",21,RED,True).pack(side="left",padx=(0,12))
        meta=tk.Frame(upcoming,bg=PANEL)
        meta.pack(side="left",fill="x",expand=True)
        label(meta,"ДАЛЕЕ В ЭФИРЕ",11,MUTED,True).pack(fill="x")
        self.future=label(meta,"—",15,FG,True)
        self.future.pack(fill="x",pady=(3,0))
        self.names=None
        self.popup=None
        self.section="Эфир"
        self.station_category=""
        self.root.bind("<Escape>",lambda event:self.view("Эфир")
                       if self.section!="Эфир" and event.widget.winfo_toplevel()==root else None)
        root.after(REFRESH_MS,self.tick)

    def settings(self):
        w=self.s.settings_window
        w.deiconify()
        dark_caption(w)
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
        self.popup=None
        self.section=title
        for name,nav in self.nav.items():
            nav.configure(style="Selected.TButton" if name==title else "Navigation.TButton")
        if title=="Эфир":
            self.home.pack(fill="both",expand=True)
            return
        self.home.pack_forget()
        s=self.s
        if title=="MIX":
            self.mix_view()
            return
        station=title=="Станции"
        library=title=="Медиатека"
        w=self.popup=RoundedPanel(self.content,padx=20,pady=18)
        w.pack(fill="both",expand=True)
        heading=tk.Frame(w,bg=PANEL)
        heading.pack(fill="x")
        label(heading,title,26,FG,True).pack(side="left")
        button(heading,"Вернуться в эфир",lambda:self.view("Эфир")).pack(side="right")
        query=tk.StringVar()
        search=ttk.Entry(w,textvariable=query)
        search.pack(fill="x",pady=12)
        search.focus_set()
        folder_stack=[("root","Папки")]
        folder_index=None
        folder_source=None
        offset=0
        category_choices=[]
        if station:
            category_bar=tk.Frame(w,bg=PANEL)
            category_bar.pack(fill="x",pady=(0,12))
            label(category_bar,"Категория",14,MUTED).pack(side="left",padx=(0,12))
            category_select=ttk.Combobox(category_bar,state="readonly")
            category_select.pack(side="left",fill="x",expand=True)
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
        columns=("name","category","count") if station else ("name","details")
        box=ttk.Treeview(w,columns=columns,show="headings",style="Studio.Treeview",
                         selectmode="browse",yscrollcommand=bar.set)
        box.heading("name",text="Название",anchor="w")
        box.column("name",width=340,minwidth=150,stretch=True)
        if station:
            box.heading("category",text="Категория",anchor="w")
            box.heading("count",text="Треков",anchor="e")
            box.column("category",width=200,minwidth=100,stretch=True)
            box.column("count",width=90,minwidth=65,stretch=False,anchor="e")
        else:
            box.heading("details",text="Папка / сведения" if library else "Сведения",anchor="w")
            box.column("details",width=250,minwidth=100,stretch=True)
        box.pack(fill="both",expand=True)
        bar.configure(command=box.yview)
        def selected():
            chosen=box.selection()
            return int(chosen[0]) if chosen else None
        def add_row(row,name,*details):
            row_id=len(rows)
            rows.append(row)
            box.insert("","end",iid=str(row_id),values=(name,*details))
        rows=[]
        player=version=None

        def refresh(*_,msg=""):
            nonlocal player,version,folder_index,folder_source,offset
            player=p=s.mobile
            rows.clear()
            box.delete(*box.get_children())
            if station:
                catalog=station_rows(s.artists,getattr(s,"root",None))
                category_choices[:]=[""]+sorted({row["category"] for row in catalog if row["category"]},
                                               key=str.casefold)
                if self.station_category not in category_choices:
                    self.station_category=""
                choices=(ALL_CATEGORIES,)+tuple(name if name!=ALL_CATEGORIES else name+" (папка)"
                                                 for name in category_choices[1:])
                category_select.configure(values=choices,
                                          state="readonly" if len(choices)>1 else "disabled")
                category_select.current(category_choices.index(self.station_category))
                data=filter_stations(catalog,self.station_category,query.get())
                for row in data[:500]:
                    add_row(row,row["name"],row["category"] or "—",row["count"])
                box.yview_moveto(0)
                count=f"Станций: {len(data)}"
                if len(data)>500:
                    count+=" · Показаны первые 500, уточни поиск"
                note.configure(text=msg or count)
                return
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
                    name="▸  "+row["name"] if row["kind"]=="folder" else "♫  "+row["display_name"]
                    details="Папка" if row["kind"]=="folder" else (row.get("location","") if term else row.get("artist",""))
                    add_row(row,name,details)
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
            for row in data:
                details=" · ".join(str(x) for x in (row["artist"],row.get("album"),row.get("year")) if x)
                if term in (row["title"]+" "+details).casefold():
                    add_row(row,row["title"],details)
                    if len(rows)>=500:
                        break
            note.configure(text=msg or ("Первые 500 результатов. Уточни поиск." if len(rows)==500
                                        else f"Найдено   {len(rows)}"))

        def perform(action):
            p=s.mobile
            if player is not p:
                refresh(msg="Состояние эфира изменилось. Выбери заново.")
                return
            index=selected()
            if index is None:
                note.configure(text="Выбери строку в списке")
                return
            row=rows[index]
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
                self.view("Эфир")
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
                self.view("Эфир")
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
        if station:
            def category_changed(_event):
                index=category_select.current()
                self.station_category=category_choices[index] if 0<=index<len(category_choices) else ""
                refresh()

            def choose_station(event):
                row_id=box.identify_row(event.y)
                if row_id and box.identify_region(event.x,event.y)=="cell":
                    box.selection_set(row_id)
                    perform("now")
                    return "break"

            category_select.bind("<<ComboboxSelected>>",category_changed)
            box.bind("<Double-Button-1>",choose_station)
            box.bind("<Return>",lambda _event:perform("now"))
        if library:
            def open_selected(_event):
                index=selected()
                if index is not None and rows[index]["kind"]=="folder":
                    perform("now")
            box.bind("<Double-Button-1>",open_selected)
            box.bind("<Return>",open_selected)
            following=button(actions,"›",lambda:offset_page(500))
            following.pack(side="right",padx=4)
            prev=button(actions,"‹",lambda:offset_page(-500))
            prev.pack(side="right")
        query.trace_add("write",search_changed if library else refresh)
        refresh()

    def mix_view(self):
        s=self.s
        w=self.popup=RoundedPanel(self.content,padx=22,pady=20)
        w.pack(fill="both",expand=True)
        heading=tk.Frame(w,bg=PANEL)
        heading.pack(fill="x")
        label(heading,"ArtistRadio MIX",26,FG,True).pack(side="left")
        self.mix_live=label(heading,"○  ОСТАНОВЛЕН",14,MUTED,True)
        self.mix_live.pack(side="right")
        label(w,"Вся медиатека · случайный порядок · без перемотки и заявок",15,MUTED).pack(fill="x",pady=(8,18))
        card=RoundedPanel(w,bg=WELL,padx=18,pady=16,radius=14,border=None)
        card.pack(fill="x")
        label(card,"Сейчас в эфире",13,MUTED).pack(fill="x")
        self.mix_song=label(card,"—",24,FG,True,wraplength=620,justify="left")
        self.mix_song.pack(fill="x",pady=(8,4))
        self.mix_artist=label(card,"",16,MUTED,wraplength=620,justify="left")
        self.mix_artist.pack(fill="x")
        self.mix_details=label(card,"",14,MUTED)
        self.mix_details.pack(fill="x",pady=(12,0))
        self.mix_toggle=button(w,"Запустить MIX",s.toggle_mix,True)
        self.mix_toggle.configure(width=25)
        self.mix_toggle.pack(anchor="w",pady=(18,12))
        label(w,"Ссылка на MIX",16,FG,True).pack(fill="x",pady=(7,4))
        self.mix_link=label(w,"Ссылка появится после запуска",14,MUTED,wraplength=650,justify="left")
        self.mix_link.pack(fill="x",pady=(0,8))
        self.mix_copy=button(w,"Копировать ссылку MIX",s.copy_mix_link)
        self.mix_copy.pack(anchor="w")
        self.mix_message=label(w,"",14,RED,wraplength=650,justify="left")
        self.mix_message.pack(fill="x",pady=(14,0))
        self.refresh_mix()

    def refresh_mix(self):
        s=self.s
        m=s.mix
        snap=m.snapshot() if m else {}
        running=s.mix_running()
        live=snap.get("live",False)
        stopping=bool(m and m.stop.is_set())
        t=snap.get("current") or {}
        configure_changed(self.mix_live,text="●  В ЭФИРЕ" if live else
                         "○  ПОДКЛЮЧЕНИЕ" if running and not stopping else
                         "○  ОСТАНОВЛЕН",fg=RED if live else MUTED)
        configure_changed(self.mix_song,text=t.get("title","MIX ещё не запущен"))
        configure_changed(self.mix_artist,text=t.get("artist",""))
        count=snap.get("count",sum(map(len,s.artists.values())))
        position=clock(snap.get("position",0))
        duration=clock(t.get("duration") or 0)
        configure_changed(self.mix_details,text=f"Треков: {count}  ·  Слушают: {snap.get('listeners',0)}  ·  {position} / {duration}")
        configure_changed(self.mix_toggle,text="Остановить MIX" if running else "Запустить MIX",
                         state="disabled" if stopping or (s.busy and not s.main_active) else "normal")
        url=s.mix_url()
        configure_changed(self.mix_link,text=url.partition("#")[0]+"#••••••••" if url else "Ссылка появится после запуска")
        configure_changed(self.mix_copy,state="normal" if url else "disabled")
        error=snap.get("error_message")
        msg=("Icecast: "+error+" · Повтор через 5 с") if running and error else s.mix_notice
        if live and msg=="MIX подключается к Icecast…":
            msg=""
        configure_changed(self.mix_message,text=msg)

    def seek_fraction(self,x,duration):
        return max(0,min(1,(x-5)/max(1,self.graph.winfo_width()-10)))*duration

    def seek_press(self,event):
        m=self.s.monitor
        snap=m.seek_control.snapshot()
        if (event.y>20 or self.graph.winfo_width()<=10 or not m.started or not m.track
                or not snap["seekable"] or self.s.skip.is_set()):
            return
        duration=m.track.duration
        self.seek_preview=(snap["seek_id"],duration,self.seek_fraction(event.x,duration))
        self.draw(self.seek_preview[2],duration)

    def seek_move(self,event):
        if self.seek_preview:
            token,duration,_=self.seek_preview
            self.seek_preview=(token,duration,self.seek_fraction(event.x,duration))
            self.draw(self.seek_preview[2],duration)

    def seek_release(self,event):
        if not self.seek_preview:
            return
        token,duration,_=self.seek_preview
        self.seek_preview=None
        position=self.seek_fraction(event.x,duration)
        s=self.s
        code=(s.mobile.request_seek(token,position) if s.mobile else
              409 if s.skip.is_set() or not s.monitor.started else
              s.monitor.seek_control.request(token,position))
        s.status.set("Перемотка: "+clock(position) if code==202 else "Перемотка сейчас недоступна")

    def pulse(self,live):
        # Only a tiny retained canvas animates; the layout is not refreshed.
        if not live and getattr(self,"pulse_live",None) is False:
            return
        self.pulse_live=live
        if live:
            phase=(1+math.sin(time.monotonic()*math.tau/1.6))/2
            r=5+4*phase
            self.live_dot.coords(self.pulse_ring,10-r,10-r,10+r,10+r)
            color="#%02x%02x%02x"%(round(56+75*(1-phase)),round(33+20*(1-phase)),round(41+18*(1-phase)))
            self.live_dot.itemconfigure(self.pulse_ring,fill=color,state="normal")
            self.live_dot.itemconfigure(self.pulse_core,fill=RED)
        else:
            self.live_dot.itemconfigure(self.pulse_ring,state="hidden")
            self.live_dot.itemconfigure(self.pulse_core,fill=MUTED)

    def geometry_changed(self, event):
        # A toplevel bind also receives Configure events from its children.
        # Only the main window moving/resizing should suspend the visual refresh.
        if event.widget is self.root:
            self.last_geometry_change=time.monotonic()

    def paint(self,t):
        c=self.canvas
        width,height=c.winfo_width(),c.winfo_height()
        if min(width,height)<70:
            return
        wanted=(t.path if t else None,width,height)
        if self.ready:
            tag,img=self.ready
            self.ready=self.loading=None
            if tag==wanted:
                c.delete("all")
                self.photo=ImageTk.PhotoImage(img,master=self.root) if img is not None else None
                if self.photo:
                    c.create_image(0,0,image=self.photo,anchor="nw")
                else:
                    c.create_text(width//2,height//2,text="♫",font=(FONT,-60),fill=BORDER)
        if wanted==self.last_image or self.loading:
            return
        previous=self.last_image
        self.last_image=wanted
        # Keep the existing artwork during a size-only change. The new image
        # replaces it once the worker finishes, without flashing the placeholder.
        if previous is None or previous[0]!=wanted[0] or self.photo is None:
            c.delete("all")
            self.photo=None
            c.create_text(width//2,height//2,text="♫",font=(FONT,-60),fill=BORDER)
        if t:
            self.loading=wanted
            player=SimpleNamespace(root=self.s.root,tracks={key(t):t})
            def render():
                try:
                    img=artwork(player,t,min(width,height)-28,width,height)
                except Exception:
                    img=None
                self.ready=(wanted,img)
            threading.Thread(target=render,daemon=True).start()

    def draw(self,pos,duration):
        g=self.graph
        w=g.winfo_width()
        if w<10:
            return
        left,right=5,w-5
        end=round(left+(right-left)*max(0,min(1,pos/duration))) if duration else left
        state=(w,end,bool(duration),clock(pos),"−"+clock(duration-pos))
        if self.graph_state==state:
            return
        self.graph_state=state
        _,_,visible,elapsed,remaining=state
        visibility="normal" if visible else "hidden"
        if self.graph_items is None:
            self.graph_items=(
                g.create_line(left,8,right,8,width=5,fill=WELL,capstyle="round"),
                g.create_line(left,8,end,8,width=5,fill=RED,capstyle="round",state=visibility),
                g.create_oval(end-4,4,end+4,12,fill=RED,outline="",state=visibility),
                g.create_text(0,26,anchor="w",text=elapsed,font=(FONT,-13),fill=MUTED),
                g.create_text(w,26,anchor="e",text=remaining,font=(FONT,-13),fill=MUTED))
            return
        base,progress,dot,passed,remain=self.graph_items
        g.coords(base,left,8,right,8)
        g.coords(progress,left,8,end,8)
        g.coords(dot,end-4,4,end+4,12)
        g.coords(remain,w,26)
        g.itemconfigure(progress,state=visibility)
        g.itemconfigure(dot,state=visibility)
        g.itemconfigure(passed,text=elapsed)
        g.itemconfigure(remain,text=remaining)

    def tick(self):
        self.root.after(REFRESH_MS,self.tick)
        # Windows/RDP should be free to repaint the window while the user
        # drags it; the encoder and Studio's event polling are independent.
        if time.monotonic()-self.last_geometry_change < GEOMETRY_SETTLE_SECONDS:
            return
        if self.root.state()=="iconic":
            return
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
        busy_state=(s.busy,s.mix_running())
        if getattr(self,"busy_state",None)!=busy_state:
            self.busy_state=busy_state
            for i,widget in enumerate(self.inputs):
                disabled=s.busy or (i!=0 and s.mix_running())
                widget.state(["disabled"] if disabled else ["!disabled"])
                if i<2 and not disabled:
                    widget.state(["readonly"])
        configure_changed(self.play,text=("■   Остановить эфир" if s.next.instate(["!disabled"]) else "Отменить") if s.busy
                            else "▶   Начать эфир" if tracks else "Настроить")
        url=s.selected_url()
        for b,enabled in [(self.scan,not s.busy and not s.mix_running()),(self.next,live and not snap.get("fade")),
                          (self.heart,p and t),(self.copy,url),(self.qr,url)]:
            configure_changed(b,state="normal" if enabled else "disabled")
        liked=p and t and key(t) in p.favorites
        configure_changed(self.heart,text="♥" if liked else "♡",style="Favorite.TButton" if liked else "Action.TButton")
        configure_changed(self.station,text=station_title(s.artists,name)+" Radio" if name else "ArtistRadio")
        configure_changed(self.live,text="В ЭФИРЕ" if live else "ОЖИДАНИЕ",fg=RED if live else MUTED)
        self.pulse(live)
        configure_changed(self.connected,text="●  Icecast" if live else "○  Icecast",fg=GREEN if live else MUTED)
        configure_changed(self.message,text=s.status.get()[:85])
        configure_changed(self.elapsed,text="В эфире  "+clock(time.monotonic()-m.started) if live else "0:00")
        configure_changed(self.footer_live,text="●  В эфире" if live else "○  Эфир остановлен",fg=GREEN if live else MUTED)
        configure_changed(self.song,text=(t.title or t.path.stem) if t else "Эфир остановлен")
        configure_changed(self.artist,text=t.artist if t else station_title(s.artists,name) or "Выбери станцию")
        queue=snap.get("queue") or ([info(m.upcoming)] if m.upcoming else [])
        configure_changed(self.future,text=" — ".join([queue[0]["artist"],queue[0]["title"]]) if queue else "—")
        if self.section=="MIX":
            self.refresh_mix()
        if self.section=="Эфир":
            self.paint(t or (tracks[0] if tracks else None))
            seek=m.seek_control.snapshot()
            enabled=live and seek["seekable"] and not s.skip.is_set()
            configure_changed(self.graph,cursor="hand2" if enabled else "")
            if self.seek_preview and (self.seek_preview[0]!=seek["seek_id"] or not enabled):
                self.seek_preview=None
            position=self.seek_preview[2] if self.seek_preview else snap.get("position",m.frames/RATE)
            self.draw(position,(t.duration or 0) if t else 0)
