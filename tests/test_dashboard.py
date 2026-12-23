import os
import shutil
import tempfile
import threading
import unittest
import wave
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from src.dashboard import (ALL_CATEGORIES, Dashboard, Monitor, artwork, clock,
                           configure_changed, filter_stations, key, station_rows)
from src.mobile import group_stations
from src.library.models import Track
from src.streaming.direct import RATE, program


class DashboardTests(unittest.TestCase):
    def test_clock(self):
        self.assertEqual(clock(3612),"1:00:12")

    def test_unchanged_widgets_are_not_reconfigured(self):
        widget=Mock()
        widget.cget.side_effect={"text":"Эфир","state":"normal"}.get
        configure_changed(widget,text="Эфир",state="normal")
        widget.configure.assert_not_called()
        configure_changed(widget,text="Стоп",state="normal")
        widget.configure.assert_called_once_with(text="Стоп")

    def test_progress_reuses_canvas_items(self):
        dashboard=Dashboard.__new__(Dashboard)
        graph=dashboard.graph=Mock()
        graph.winfo_width.return_value=300
        graph.create_line.side_effect=[1,2]
        graph.create_oval.return_value=3
        graph.create_text.side_effect=[4,5]
        dashboard.graph_state=dashboard.graph_items=None
        dashboard.draw(5,100)
        graph.reset_mock()
        dashboard.draw(5,100)
        graph.coords.assert_not_called()
        graph.itemconfigure.assert_not_called()
        dashboard.draw(10,100)
        graph.coords.assert_called()
        graph.create_line.assert_not_called()
        graph.delete.assert_not_called()
        dashboard.draw(0,0)
        graph.itemconfigure.assert_any_call(2,state="hidden")
        dashboard.draw(1,100)
        graph.itemconfigure.assert_any_call(2,state="normal")

    def test_window_geometry_suspends_only_dashboard_refresh(self):
        dashboard=Dashboard.__new__(Dashboard)
        dashboard.root=Mock()
        dashboard.last_geometry_change=float("-inf")
        with patch("src.dashboard.time.monotonic",return_value=10):
            dashboard.geometry_changed(SimpleNamespace(widget=object()))
            self.assertEqual(dashboard.last_geometry_change,float("-inf"))
            dashboard.geometry_changed(SimpleNamespace(widget=dashboard.root))
            self.assertEqual(dashboard.last_geometry_change,10)
            # No Studio instance is necessary: moving the window skips the
            # entire visual update but leaves the refresh timer running.
            dashboard.tick()
        dashboard.root.after.assert_called_once()
        with patch("src.dashboard.time.monotonic",return_value=11):
            dashboard.root.state.return_value="iconic"
            dashboard.tick()
        self.assertEqual(dashboard.root.after.call_count,2)

    def test_station_categories_follow_disk_folders(self):
        root=PureWindowsPath(r"D:\Share\Music")
        tracks=[Track(path=root/file,artist="Unrelated tag") for file in (
            "Зарубежные/Hits/01.mp3","Зарубежные/Hits/02.mp3",
            "Русские/Hits/01.mp3","DJ/2005 Ibiza/01.mp3","DJ/Loose.mp3","Root.mp3")]
        groups=group_stations(root,tracks)
        rows=station_rows(groups,root)
        self.assertEqual(len(rows),5)
        self.assertEqual({row["category"] for row in rows},{"","Зарубежные","Русские","DJ"})
        hits=filter_stations(rows,query="  HITS ")
        self.assertEqual({row["id"] for row in hits},{"Зарубежные / Hits","Русские / Hits"})
        self.assertEqual(filter_stations(rows,"Зарубежные","hits"),
                         [dict(id="Зарубежные / Hits",name="Hits",category="Зарубежные",count=2)])
        self.assertEqual(filter_stations(rows,"Зарубежные","ibiza"),[])
        self.assertEqual(len(filter_stations(rows,query="русские")),1)
        self.assertEqual(filter_stations(rows,"DJ","")[0]["name"],"2005 Ibiza")
        self.assertEqual({row["category"] for row in station_rows(group_stations(root,tracks,"1"),root)},{""})

    @unittest.skipUnless(os.name=="nt" or os.environ.get("DISPLAY"),"requires desktop display")
    def test_station_category_dropdown(self):
        import tkinter as tk
        from tkinter import ttk
        from src.studio import Studio
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,LOCALAPPDATA=tmp):
            root=tk.Tk()
            try:
                s=Studio(root)
                music=(Path(tmp)/"Music").resolve()
                music.mkdir()
                s.root=music
                a=Track(path=music/"Foreign"/"Hits"/"a.mp3",artist="A")
                b=Track(path=music/"Russian"/"Hits"/"b.mp3",artist="B")
                s.tag_groups={"A":[a],"B":[b]}
                s.regroup_stations("")
                d=s.dashboard
                root.update_idletasks()
                d.view("Станции")

                def widgets():
                    children=d.popup.winfo_children()
                    combo=next(child for frame in children for child in frame.winfo_children()
                               if isinstance(child,ttk.Combobox))
                    tree=next(child for child in children if isinstance(child,ttk.Treeview))
                    search=next(child for child in children if isinstance(child,ttk.Entry))
                    choose=next(child for frame in children for child in frame.winfo_children()
                                if isinstance(child,ttk.Button) and child.cget("text")=="Выбрать")
                    return combo,tree,search,choose

                combo,tree,search,choose=widgets()
                self.assertEqual(tuple(combo.cget("values")),(ALL_CATEGORIES,"Foreign","Russian"))
                self.assertEqual(len(tree.get_children()),2)
                combo.current(2)
                combo.event_generate("<<ComboboxSelected>>")
                self.assertEqual(len(tree.get_children()),1)
                self.assertEqual(tree.item("0")["values"],["Hits","Russian",1])
                search.insert(0,"missing")
                self.assertEqual(len(tree.get_children()),0)
                search.delete(0,"end")
                search.insert(0,"HITS")
                self.assertEqual(len(tree.get_children()),1)
                tree.selection_set("0")
                choose.invoke()
                self.assertEqual(s.fields[1].get(),"Russian / Hits")
                self.assertEqual(d.section,"Эфир")
                d.view("Станции")
                combo,tree,search,choose=widgets()
                self.assertEqual(combo.get(),"Russian")
                self.assertEqual(len(tree.get_children()),1)
                combo.current(0)
                combo.event_generate("<<ComboboxSelected>>")
                self.assertEqual(len(tree.get_children()),2)

                # Switching while live must preserve the complete station ID,
                # not select the other folder with the same displayed name.
                s.busy=True
                s.mobile=SimpleNamespace(stations={"one":"Foreign / Hits","two":"Russian / Hits"},
                    active="one",lock=threading.Lock(),live=lambda:True,state={"fade":False},
                    skip=threading.Event(),pending=None,immediate=None,inflight=None,switch_error=None)
                d.view("Станции")
                combo,tree,search,choose=widgets()
                combo.current(2)
                combo.event_generate("<<ComboboxSelected>>")
                tree.selection_set("0")
                choose.invoke()
                self.assertEqual(s.mobile.pending,"two")
                self.assertTrue(s.mobile.skip.is_set())
                self.assertEqual(d.section,"Эфир")
                s.mobile=None
            finally:
                root.destroy()

    @unittest.skipUnless(os.name=="nt" or os.environ.get("DISPLAY"),"requires desktop display")
    def test_rounded_controls_and_seek_gesture(self):
        import tkinter as tk
        from tkinter import ttk
        from src.studio import Studio
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,LOCALAPPDATA=tmp):
            root=tk.Tk()
            try:
                s=Studio(root)
                d=s.dashboard
                root.update_idletasks()
                style=ttk.Style(root)
                for b in (d.play,d.copy,d.scan,*d.nav.values()):
                    st=b.cget("style")
                    self.assertTrue(style.layout(st)[0][0].startswith("Studio."))
                    self.assertEqual(style.lookup(st,"background",("active",)),
                                     style.lookup(st,"background",("pressed",)))
                track=Track(path=Path(tmp)/"Test.mp3",artist="A",duration=120)
                s.monitor.begin(track,track)
                s.monitor.accept(np.zeros((4410,2),dtype=np.int16))
                s.monitor.seek_control.begin(120)
                # A non-interactive Windows CI desktop may have an unmapped
                # canvas even after update_idletasks. Test both layout states.
                with patch.object(d.graph,"winfo_width",return_value=1):
                    d.seek_press(SimpleNamespace(x=0,y=8))
                    self.assertIsNone(d.seek_preview)
                with patch.object(d.graph,"winfo_width",return_value=610):
                    left=SimpleNamespace(x=5,y=8)
                    middle=SimpleNamespace(x=305,y=8)
                    d.seek_press(left)
                    d.seek_move(middle)
                    d.seek_release(middle)
                self.assertAlmostEqual(s.monitor.seek_control.take(),60)
                s.monitor.seek_control.finish(True)
                d.pulse(True)
                self.assertEqual(d.live_dot.itemcget(d.pulse_ring,"state"),"normal")
                d.pulse(False)
                self.assertEqual(d.live_dot.itemcget(d.pulse_ring,"state"),"hidden")
            finally:
                root.destroy()

    @unittest.skipUnless(os.name=="nt" or os.environ.get("DISPLAY"),"requires desktop display")
    def test_mix_and_main_independent_studio_lifecycle(self):
        import time
        import tkinter as tk
        from src.studio import Studio
        from src.mobile import Mobile
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,LOCALAPPDATA=tmp):
            root=tk.Tk()
            s=Studio(root)
            try:
                music=(Path(tmp)/"Music").resolve()
                music.mkdir()
                s.root=music
                s.fields[0].delete(0,"end")
                s.fields[0].insert(0,str(music))
                s.fields[4].insert(0,"source-password")
                t=Track(path=music/"Hits"/"Demo.wav",artist="Demo",duration=120)
                s.tag_groups={"Demo":[t]}
                s.regroup_stations("")
                main_entered=threading.Event()
                mix_entered=threading.Event()
                def main_job(*args):
                    main_entered.set()
                    args[7].wait(4)
                def mix_job(*args):
                    mix_entered.set()
                    args[7].wait(4)
                def local_player(*args,**kwargs):
                    kwargs["web_port"]=0
                    return Mobile(*args,**kwargs)
                def wait_for(check):
                    end=time.monotonic()+3
                    while not check() and time.monotonic()<end:
                        root.update()
                        time.sleep(.025)
                    self.assertTrue(check())
                with patch("src.studio.Mobile",side_effect=local_player), \
                     patch.object(s,"check_library",return_value=""), \
                     patch("src.mobile.broadcast",side_effect=mix_job), \
                     patch("src.studio.broadcast",side_effect=main_job):
                    d=s.dashboard
                    d.view("MIX")
                    root.update_idletasks()
                    d.mix_toggle.invoke()
                    self.assertTrue(mix_entered.wait(2))
                    player=s.mobile
                    self.assertTrue(s.mix_running())
                    self.assertFalse(s.busy)
                    self.assertIn("?channel=mix#",s.mix_url())
                    self.assertNotEqual(s.mix_url().split("#")[1],s.selected_url().split("#")[1])
                    s.start()
                    self.assertTrue(main_entered.wait(2))
                    self.assertIs(s.mobile,player)
                    self.assertTrue(s.main_active)
                    s.stop.set()
                    wait_for(lambda:not s.busy)
                    self.assertIs(s.mobile,player)
                    self.assertTrue(s.mix_running())
                    self.assertFalse(s.mix.stop.is_set())
                    s.start()
                    self.assertTrue(s.main_active)
                    s.toggle_mix()
                    wait_for(lambda:s.mix is None)
                    self.assertIs(s.mobile,player)
                    self.assertTrue(s.main_active)
                    self.assertFalse(s.stop.is_set())
                    s.stop.set()
                    wait_for(lambda:not s.busy and s.mobile is None)
            finally:
                s.stop.set()
                if s.mix:
                    s.mix.close()
                if s.mobile:
                    s.mobile.close()
                root.destroy()

    def test_cover(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            t=Track(path=root/"a.wav",artist="A",title="B",duration=3)
            Image.new("RGB",(80,120),"red").save(root/"cover.png")
            player=SimpleNamespace(root=root,tracks={key(t):t})
            output=artwork(player,t,120,320,160)
            self.assertEqual(output.size,(320,160))
            self.assertEqual(output.getpixel((160,80)),(255,0,0))

    @unittest.skipUnless(shutil.which("ffmpeg"),"requires FFmpeg")
    def test_audio(self):
        m=Monitor()
        with tempfile.TemporaryDirectory() as tmp:
            t=Track(path=Path(tmp)/"test.wav",artist="A",title="B",duration=2)
            with wave.open(str(t.path),"wb") as out:
                out.setparams((2,2,RATE,0,"NONE",""))
                signal=20000*np.sin(2*np.pi*440*np.arange(2*RATE)/RATE)
                out.writeframes(np.repeat(signal.astype("<i2"),2).tobytes())
            audio=program([t],.5,lambda _:None,threading.Event(),threading.Event(),monitor=m)
            try:
                m.accept(next(audio)[:4410])
                self.assertIs(m.track,t)
                self.assertIsNotNone(m.started)
                self.assertGreater(m.frames,0)
            finally:
                audio.close()
            m.reset()
            self.assertIsNone(m.started)

    @unittest.skipUnless(os.name=="nt","Windows Studio")
    def test_window(self):
        import tkinter as tk
        from src.studio import Studio
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,LOCALAPPDATA=tmp):
            root=tk.Tk()
            try:
                s=Studio(root)
                root.update_idletasks()
                d=s.dashboard
                d.tick()
                self.assertEqual(d.values[2].get(),"8000")
                self.assertEqual(d.role.get(),"Гость")
                music=Path(tmp)/"Music"
                music.mkdir()
                music=music.resolve()
                s.root=music
                d.values[0].set(str(music))
                a=Track(path=music/"Foreign"/"Hits"/"a.mp3",artist="A")
                b=Track(path=music/"Foreign"/"Hits"/"b.mp3",artist="B")
                s.tag_groups={"A":[a],"B":[b]}
                s.regroup_stations("")
                self.assertEqual(list(s.artists),["Foreign / Hits"])
                self.assertEqual(s.fields[1].get(),"Foreign / Hits")
                s.station_mode.set("Папки первого уровня")
                s.change_station_mode()
                self.assertEqual(s.fields[1].get(),"Foreign")
                self.assertEqual(len(s.artists["Foreign"]),2)

                from tkinter import ttk
                for name in ("Станции","Медиатека","Избранное","История","Очередь","Эфир"):
                    d.view(name)
                    root.update_idletasks()
                    self.assertEqual(d.section,name)
                    self.assertEqual(bool(d.home.winfo_ismapped()),name=="Эфир")
                    if name!="Эфир":
                        self.assertEqual(d.popup.winfo_toplevel(),root)
                        tree=next(w for w in d.popup.winfo_children() if isinstance(w,ttk.Treeview))
                        if name=="Медиатека":
                            self.assertEqual(len(tree.get_children()),1)
                            self.assertIn("Foreign",tree.item("0")["values"][0])
                        elif name=="Станции":
                            self.assertEqual(tree.item("0")["values"][0],"Foreign")
                d.settings()
                root.update_idletasks()
                self.assertTrue(s.settings_window.winfo_viewable())
            finally:
                root.destroy()
