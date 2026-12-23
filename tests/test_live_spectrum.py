import json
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
from src.streaming.direct import RATE, BLOCK, METER_HOP, SpectrumMeter, program


class LiveSpectrumTest(unittest.TestCase):
    def test_exact_seven_frequency_centres(self):
        self.assertEqual(SpectrumMeter.CENTERS,(40,60,125,1000,4000,8000,16000))
        for i,hz in enumerate(SpectrumMeter.CENTERS):
            meter=SpectrumMeter()
            tone=(np.sin(2*np.pi*hz*np.arange(BLOCK)/RATE)*18000).astype("<i2")
            meter.accept(np.stack([tone,-tone],axis=1))
            levels=meter.snapshot()
            self.assertEqual(len(levels),7)
            self.assertEqual(np.argmax(levels),i, (hz,levels))
            self.assertGreater(levels[i],.8)
        meter.reset()
        self.assertEqual(meter.snapshot(),[0]*7)

    def test_ten_ms_hop_and_fast_treble_release(self):
        meter=SpectrumMeter()
        self.assertEqual(METER_HOP/RATE,.01)
        tone=(np.sin(2*np.pi*4000*np.arange(METER_HOP)/RATE)*18000).astype("<i2")
        meter.accept(np.stack([tone,tone],axis=1))
        rev,levels=meter.wait_update(-1)
        self.assertGreater(levels[4],.5)
        self.assertEqual(np.argmax(levels),4)
        for _ in range(3):
            meter.accept(np.zeros((METER_HOP,2),dtype="<i2"))
        newer,levels=meter.wait_update(rev)
        self.assertGreater(newer,rev)
        self.assertLess(levels[4],.1)

    def test_live_meter_stream_is_authenticated_and_fresh(self):
        track=Track(path=Path("A"),title="A",artist="A",duration=180)
        p=Mobile("127.0.0.1",Path("."),{"A":[track]},"A",8000,"/radio",threading.Event(),
                 web_port=0,roles={"admin":"one"},token="one",mix_token="mix")
        self.addCleanup(p.close)
        def connect(path,token):
            conn=HTTPConnection(*p.server.server_address,timeout=2)
            self.addCleanup(conn.close)
            conn.request("GET",path,headers={"X-ArtistRadio":token})
            return conn.getresponse()
        self.assertEqual(connect("/spectrum/live","").status,403)
        self.assertEqual(connect("/spectrum/live","mix").status,403)
        response=connect("/spectrum/live","one")
        self.assertEqual(response.status,200)
        self.assertIn("text/event-stream",response.getheader("Content-Type"))
        def read_frame():
            line=response.readline()
            self.assertTrue(line.startswith(b"data: "))
            response.readline()
            return json.loads(line[6:])["levels"]
        self.assertEqual(read_frame(),[0]*7)
        tone=(np.sin(2*np.pi*1000*np.arange(METER_HOP)/RATE)*18000).astype("<i2")
        p.spectrum.accept(np.stack([tone,tone],axis=1))
        self.assertGreater(read_frame()[3],.5)
        response.close()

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
