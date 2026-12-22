import os
import shutil
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from src.dashboard import Dashboard, Monitor, artwork, clock, configure_changed, key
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
