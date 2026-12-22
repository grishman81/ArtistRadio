import os
import shutil
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

from src.dashboard import Monitor, artwork, clock, key, spectrum
from src.library.models import Track
from src.streaming.direct import RATE, program


class DashboardTests(unittest.TestCase):
    def test_spectrum(self):
        silent=np.zeros((4410,2),dtype="<i2")
        self.assertFalse(spectrum(silent).any())
        silent[:,1]=30000*np.sin(2*np.pi*440*np.arange(4410)/RATE)
        levels=spectrum(silent)
        self.assertGreater(max(levels),.9)
        self.assertEqual(levels.argmax(),int(54*np.log(440/35)/np.log(18000/35)))
        self.assertEqual(clock(3612),"1:00:12")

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
                self.assertTrue(spectrum(m.block).any())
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
                for name in ("Станции","Медиатека","Избранное","История","Очередь","Эфир"):
                    d.view(name)
                d.settings()
                root.update_idletasks()
                self.assertTrue(s.settings_window.winfo_viewable())
            finally:
                root.destroy()
