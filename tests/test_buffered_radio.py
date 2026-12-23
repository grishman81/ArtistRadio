import json
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from http.client import HTTPConnection

import numpy as np
from src.library.models import Track
from src.mobile import Mobile, MixChannel
from src.streaming.direct import RATE, BLOCK, SpectrumMeter, program
from src.streaming.buffered import (BufferedStreams, MP3Segments, DURATION,
                                    FRAMES_PER_SEGMENT, PCM_LIMIT)


class BufferedRadioTest(unittest.TestCase):
    def test_exact_seven_frequency_centres(self):
        for i,hz in enumerate((20,60,125,1000,4000,8000,16000)):
            meter=SpectrumMeter()
            tone=(np.sin(2*np.pi*hz*np.arange(BLOCK)/RATE)*18000).astype("<i2")
            meter.accept(np.stack([tone,-tone],axis=1))
            levels=meter.snapshot()
            self.assertEqual(len(levels),7)
            self.assertEqual(np.argmax(levels),i, (hz,levels))
            self.assertGreater(levels[i],.8)
        meter.reset()
        self.assertEqual(meter.snapshot(),[0]*7)

    @unittest.skipUnless(shutil.which("ffmpeg"),"requires FFmpeg")
    def test_segments_can_be_decoded_and_playlist_has_15_second_reserve(self):
        pcm=np.tile(np.zeros((BLOCK,2),dtype="<i2"),(300,1)).tobytes()
        data=subprocess.check_output(["ffmpeg","-loglevel","error","-f","s16le","-ar",str(RATE),
           "-ac","2","-i","pipe:0","-c:a","libmp3lame","-b:a","192k","-reservoir","0",
           "-id3v2_version","0","-write_xing","0","-f","mp3","pipe:1"],input=pcm)
        parser=MP3Segments(time.time()-30)
        segments=[]
        for i in range(0,len(data),997):
            segments.extend(parser.feed(data[i:i+997]))
        self.assertGreaterEqual(len(segments)*DURATION,15)
        self.assertTrue(segments[1].packed().startswith(b"ID3"))
        self.assertIn(b"com.apple.streaming.transportStreamTimestamp",segments[1].packed())
        # Each segment independently decodes, including when a client joins
        # a running stream in the middle.
        for segment in segments[:3]:
            decoded=subprocess.check_output(["ffmpeg","-loglevel","error","-f","mp3",
                "-i","pipe:0","-f","s16le","pipe:1"],input=segment.packed())
            self.assertEqual(len(decoded),FRAMES_PER_SEGMENT*1152*4)

    @unittest.skipUnless(shutil.which("ffmpeg"),"requires FFmpeg")
    def test_shared_buffer_seed_and_scoped_http(self):
        track=Track(path=Path("A"),title="A",artist="A",duration=180)
        p=Mobile("127.0.0.1",Path("."),{"A":[track]},"A",8000,"/radio",threading.Event(),web_port=0,
                 roles={"admin":"one"},token="one",mix_token="mix")
        p.mix=MixChannel([track],8000,"/mix",320,5)
        self.addCleanup(p.close)
        p.buffered_streams.begin()
        pcm=np.zeros((BLOCK,2),dtype="<i2").tobytes()
        for _ in range(350):
            p.buffered_streams.publish(pcm)
        self.assertLessEqual(p.buffered_streams.bytes,PCM_LIMIT)
        def get(path,cookie=""):
            c=HTTPConnection(*p.server.server_address,timeout=25)
            try:
                c.request("GET",path,headers={"Cookie":cookie})
                r=c.getresponse()
                return r.status,r.read()
            finally:
                c.close()
        main="arAudio="+p.listen_key
        mix="arMixAudio="+p.mix_listen_key
        url="/listen/buffer.m3u8?buffer=hls&quality=192&client="+"f"*24
        self.assertEqual(get(url)[0],403)
        self.assertEqual(get(url,mix)[0],403)
        code,playlist=get(url,main)
        self.assertEqual(code,200)
        lines=playlist.decode().splitlines()
        self.assertIn("#EXT-X-START:TIME-OFFSET=-18,PRECISE=NO",lines)
        segments=[l for l in lines if l.startswith("/listen/")]
        self.assertGreaterEqual(len(segments)*DURATION,15)
        self.assertEqual(get(segments[-1],main)[0],200)
        self.assertEqual(get(segments[-1],mix)[0],403)
        first=p.buffered_streams.get(192)
        self.assertIs(first,p.buffered_streams.get(192))
        self.assertEqual(p.buffered_streams.listener_count(),1)
        self.assertIsNone(p.mix.buffered_streams.get(192))
        code,index=get("/listen?buffer=index&quality=192",main)
        self.assertEqual(code,200)
        self.assertEqual(json.loads(index)["gen"],first.generation)
        p.buffered_streams.end()
        self.assertEqual(get(segments[-1],main)[0],404)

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
