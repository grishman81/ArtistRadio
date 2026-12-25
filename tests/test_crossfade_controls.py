"""Measure the overlap and continuity of automatic and requested transitions."""
from contextlib import closing
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import patch
import wave
import shutil

import numpy as np

from src.library.models import Track
from src.mobile import Mobile
from src.streaming.direct import RATE, program


@unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
class CrossfadeControls(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.skip = Event()
        self.a, self.b = self.make_track("A", 0), self.make_track("B", 1)
        fixed = patch("src.streaming.direct.random.shuffle", lambda xs: xs.reverse())
        fixed.start()
        self.addCleanup(fixed.stop)

    def make_track(self, artist, channel):
        path = self.root / (artist+".wav")
        pcm = np.zeros((RATE*18, 2), dtype="<i2")
        # Independent channels, changing once per 100 ms to detect dropped frames.
        pcm[:, channel] = 10000 + np.arange(len(pcm)) // (RATE//10)*50
        with wave.open(str(path), "wb") as file:
            file.setparams((2, 2, RATE, 0, "NONE", ""))
            file.writeframes(pcm.tobytes())
        return Track(path=path, title=artist, artist=artist, duration=18)

    def transition(self, trigger, seconds=5, station=False):
        mobile = None
        tracks = [self.a, self.b]
        if station:
            mobile = Mobile("127.0.0.1", self.root, {"A":[self.a], "B":[self.b]},
                            "A", 8000, "/radio", self.skip, web_port=0)
            self.addCleanup(mobile.close)
            tracks = [self.a]
        seen = []
        frames = 0
        with closing(program(tracks, seconds, seen.append, Event(), self.skip, mobile)) as audio:
            while len(seen) < 2:
                chunk = next(audio)
                if len(seen) == 2:
                    break
                frames += len(chunk)
                if trigger and frames >= round(trigger * RATE):
                    if mobile:
                        mobile.pending = next(k for k,v in mobile.stations.items() if v=="B")
                    self.skip.set()
        if mobile:
            self.assertEqual(mobile.state["station"], "B Radio")
        self.assertEqual(frames, round((trigger or 13)*RATE))
        return chunk

    def verify_mix(self, trigger, station=False):
        chunk = self.transition(trigger, station=station)
        self.assertEqual(len(chunk), 5*RATE)
        self.assertEqual(chunk[0,0], 10000 + round((trigger or 13)*10)*50)
        self.assertEqual(chunk[-1,1], 12450)
        self.assertTrue(np.all(chunk[30:-30] > 0))
        mid = chunk[len(chunk)//2]
        self.assertAlmostEqual(int(mid[1]), 5625, delta=2)

    def test_auto(self):
        self.verify_mix(None)

    def test_next(self):
        self.verify_mix(6.7)

    def test_station(self):
        self.verify_mix(1.3, station=True)

    def test_disabled(self):
        chunk = self.transition(1.3, 0)
        self.assertTrue(np.all(chunk[:,0] == 0))
        self.assertTrue(np.all(chunk[:,1] > 0))

    def test_seek_forward_backward_and_automatic_mix(self):
        mobile = Mobile("127.0.0.1", self.root, {"A":[self.a,self.b]},
                        "A", 8000, "/radio", self.skip, web_port=0)
        self.addCleanup(mobile.close)
        with closing(program([self.a,self.b],5,lambda _:None,Event(),self.skip,mobile)) as audio:
            def emit():
                chunk=next(audio)
                mobile.advance(len(chunk))
                return chunk
            emit()
            token=mobile.snapshot()["seek_id"]
            for target in (9,2,12.8):
                self.assertEqual(mobile.request_seek(token,target),202)
                self.assertFalse(mobile.snapshot()["seekable"])
                emit()  # 100 ms anti-click blend
                self.assertAlmostEqual(mobile.snapshot()["position"],target+.1)
                check=emit()
                self.assertEqual(check[0,0],10000+round((target+.1)*10)*50)
                self.assertEqual(len(mobile.history),1)
                self.assertEqual(mobile.snapshot()["seek_id"],token)
            mix=emit()
            self.assertEqual(len(mix),5*RATE)
            self.assertEqual(mix[0,0],16500)
            self.assertEqual(mix[-1,1],12450)
            self.assertEqual(len(mobile.history),2)
            self.assertNotEqual(mobile.snapshot()["seek_id"],token)
            self.assertEqual(mobile.request_seek(token,1),409)

    def test_seek_control_validates_and_resets(self):
        from src.streaming.direct import SeekControl
        c=SeekControl()
        c.begin(20)
        token=c.snapshot()["seek_id"]
        for invalid in ("nan","inf",-1,21,""):
            self.assertEqual(c.request(token,invalid),400)
        self.assertEqual(c.request("old",1),409)
        self.assertEqual(c.request(token,5),202)
        self.assertEqual(c.request(token,6),409)
        self.assertEqual(c.take(),5)
        revision=c.snapshot()["seek_revision"]
        c.finish(True)
        self.assertEqual(c.snapshot()["seek_revision"],revision+1)
        c.set_ready(False)
        self.assertEqual(c.request(token,1),409)
        c.reset()
        self.assertFalse(c.snapshot()["seekable"])

    def test_mix_audio_keeps_its_own_rotation_when_main_seeks_and_stops(self):
        from src.mobile import MixChannel
        mix=MixChannel([self.a,self.b],8000,"/radio-mix",320,5)
        main=Mobile("127.0.0.1",self.root,{"Demo":[self.a,self.b]},"Demo",
                    8000,"/radio",self.skip,web_port=0)
        self.addCleanup(main.close)
        main_stop=Event()
        with closing(program([self.a,self.b],5,lambda _:None,main_stop,self.skip,main)) as a, \
             closing(program(mix.tracks,5,lambda _:None,mix.stop,mix.skip,mix)) as b:
            main.advance(len(next(a)))
            mix.advance(len(next(b)))
            first=mix.snapshot()
            token=main.snapshot()["seek_id"]
            self.assertEqual(main.request_seek(token,8),202)
            main.advance(len(next(a)))
            self.assertAlmostEqual(main.snapshot()["position"],8.1)
            mix.advance(len(next(b)))
            self.assertAlmostEqual(mix.snapshot()["position"],first["position"]+.1)
            main_stop.set()
            with self.assertRaises(StopIteration):
                next(a)
            for _ in range(129):
                mix.advance(len(next(b)))
            self.assertEqual(mix.snapshot()["current"]["title"],"B")
            self.assertTrue(mix.snapshot()["fade"] is False)
            self.assertFalse(mix.snapshot()["seekable"])
            self.assertTrue(mix.snapshot()["live"])
