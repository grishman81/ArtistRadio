from http.client import HTTPConnection
import shutil
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
from src.library.models import Track
from src.mobile import Mobile
from src.streaming.direct import RATE, program


class LivePlaybackTest(unittest.TestCase):
    def test_meter_is_absent_and_not_served(self):
        track=Track(path=Path("A"),title="A",artist="A",duration=180)
        p=Mobile("127.0.0.1",Path("."),{"A":[track]},"A",8000,"/radio",threading.Event(),
                 web_port=0,roles={"admin":"one"},token="one",mix_token="mix")
        self.addCleanup(p.close)
        self.assertFalse(hasattr(p,"spectrum"))
        for path in ("/spectrum","/spectrum/live"):
            conn=HTTPConnection(*p.server.server_address,timeout=2)
            try:
                conn.request("GET",path,headers={"X-ArtistRadio":"one"})
                self.assertEqual(conn.getresponse().status,404)
            finally:
                conn.close()

    @unittest.skipUnless(shutil.which("ffmpeg"),"requires FFmpeg")
    def test_natural_advance_and_wrap_without_restarting_pcm(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            groups={}
            for name,hzs in (("A",(220,440)),("B",(880,)),("C",(1320,))):
                groups[name]=[]
                for hz in hzs:
                    path=root/f"{hz}.wav"
                    mono=(np.sin(2*np.pi*hz*np.arange(RATE//2)/RATE)*10000).astype("<i2")
                    with wave.open(str(path),"wb") as w:
                        w.setnchannels(2);w.setsampwidth(2);w.setframerate(RATE)
                        w.writeframes(np.stack([mono,mono],axis=1).tobytes())
                    groups[name].append(Track(path=path,artist=name,title=str(hz),duration=.5))
            p=Mobile("127.0.0.1",root,groups,"A",8000,"/radio",threading.Event(),web_port=0)
            try:
                seen=[]
                with patch("src.streaming.direct.random.shuffle",side_effect=lambda a: a.reverse()):
                    audio=program(groups["A"],.1,seen.append,threading.Event(),p.skip,p)
                    try:
                        next(audio)
                        self.assertEqual(p.set_repeat("off"),200)
                        while len(seen)<2:
                            next(audio)
                        self.assertEqual(p.snapshot()["next_station"],"B")
                        while len(seen)<5:
                            next(audio)
                        self.assertEqual([x.split(" — ")[0] for x in seen],["A","A","B","C","A"])
                        self.assertEqual(p.snapshot()["repeat"],"off")
                        self.assertEqual(p.snapshot()["station"],"A Radio")
                    finally:
                        audio.close()
            finally:
                p.close()
