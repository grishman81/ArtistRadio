import json
import shutil
import subprocess
import threading
import time
import unittest
from http.client import HTTPConnection
from http.cookies import SimpleCookie
from io import BytesIO
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from src.library.models import Track
from src.mobile import Mobile, MixChannel, key
from src.mobile_pwa import SESSION_AGE, issue_session, session_valid


class Stream(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path in ("/radio","/radio-mix") else 404)
        self.end_headers()
        self.wfile.write(b"MIX test data" if self.path=="/radio-mix" else b"MP3 test data")

    def log_message(self, *args):
        pass


class RolesTest(unittest.TestCase):
    def setUp(self):
        source = ThreadingHTTPServer(("127.0.0.1",0),Stream)
        threading.Thread(target=source.serve_forever,args=(.01,),daemon=True).start()
        self.addCleanup(source.server_close)
        self.addCleanup(source.shutdown)
        a,b = [Track(path=Path(n),artist="Demo",title=n,duration=20) for n in ("A","B")]
        self.b = key(b)
        self.roles = {"admin":"one","friend":"two","guest":"three","mix":"mix-only"}
        self.player = Mobile("127.0.0.1",Path("."),{"Demo":[a,b]},"Demo",source.server_port,
                             "/radio",threading.Event(),web_port=0,token="one",
                             roles={k:v for k,v in self.roles.items() if k!="mix"},mix_token=self.roles["mix"])
        self.addCleanup(self.player.close)
        self.player.begin(a,b,0,1,44100)

    def call(self,path,role="",method="GET",cookie=""):
        c = HTTPConnection(*self.player.server.server_address,timeout=3)
        try:
            c.request(method,path,headers={"X-ArtistRadio":self.roles.get(role,""),
                      "Cookie":cookie,"X-Forwarded-Proto":"https"})
            r = c.getresponse()
            return r.status,r.read(),r.getheader("Set-Cookie")
        finally:
            c.close()

    def test_access(self):
        self.assertEqual(self.call("/status")[0],403)
        for role in ("guest","friend"):
            for action in ("play","clear","remove","move","station","next","album","enqueue-folder","favorite","seek"):
                self.assertEqual(self.call("/"+action+"?id="+self.b,role,"POST")[0],403)
            for path in ("/favorites","/history"):
                self.assertEqual(self.call(path,role)[0],403)
            status = json.loads(self.call("/status",role)[1])
            self.assertEqual(status["role"],role)
            self.assertEqual(status["queue"],[])
        self.assertEqual(self.call("/cover?id="+self.b,"guest")[0],403)
        self.assertEqual(self.call("/catalog","guest")[0],403)
        self.assertEqual(self.call("/catalog","friend")[0],200)
        self.assertEqual(self.call("/folders","guest")[0],403)
        self.assertEqual(self.call("/folders","friend")[0],200)
        self.assertEqual(self.call("/enqueue?id="+self.b,"guest","POST")[0],403)
        self.assertEqual(self.call("/enqueue?id="+self.b,"friend","POST")[0],202)
        self.assertEqual(self.call("/next","admin","POST")[0],202)

    def test_listener(self):
        self.assertEqual(self.call("/listen")[0],403)
        for role in ("admin","friend","guest"):
            _,data,cookie = self.call("/status",role)
            self.assertIn("HttpOnly",cookie)
            self.assertIn("Secure",cookie)
            self.assertEqual(json.loads(data)["stream"],"/listen")
            header = cookie.split(";")[0]
            self.assertEqual(self.call("/listen",cookie=header)[:2],(200,b"MP3 test data"))
            self.assertEqual(self.call("/next",method="POST",cookie=header)[0],403)

    def session_call(self, path, scope="", token="", cookie="", method="GET"):
        c = HTTPConnection(*self.player.server.server_address, timeout=5)
        try:
            c.request(method,path,headers={"X-ArtistRadio":token,
                      "X-ArtistRadio-Scope":scope,"Cookie":cookie,
                      "X-Forwarded-Proto":"https"})
            r = c.getresponse()
            return r.status,r.read(),[v for k,v in r.getheaders() if k.lower()=="set-cookie"]
        finally:
            c.close()

    def test_pwa_manifest_icons_and_signed_sessions(self):
        from PIL import Image
        code,raw,_=self.session_call("/manifest.webmanifest")
        manifest=json.loads(raw)
        self.assertEqual(code,200)
        self.assertEqual(manifest["display"],"standalone")
        self.assertEqual(manifest["start_url"],"/")
        self.assertEqual(manifest["scope"],"/")
        for size in (180,192,512):
            code,raw,_=self.session_call(f"/icon-{size}.png")
            self.assertEqual(code,200)
            with Image.open(BytesIO(raw)) as im:
                self.assertEqual(im.size,(size,size))
                self.assertEqual(im.format,"PNG")
        self.assertEqual(self.session_call("/auth/session","main","invalid",method="POST")[0],403)
        self.assertEqual(self.session_call("/auth/session","mix","one",method="POST")[0],403)
        self.assertEqual(self.session_call("/auth/session","main","mix-only",method="POST")[0],403)
        self.assertEqual(self.session_call("/auth/session",token="one",method="POST")[0],403)
        for role,scope in (("admin","main"),("friend","main"),("guest","main"),("mix","mix")):
            code,_,headers=self.session_call("/auth/session",scope,self.roles[role],method="POST")
            self.assertEqual(code,204)
            cookie=headers[0]
            self.assertIn("HttpOnly",cookie)
            self.assertIn("Secure",cookie)
            self.assertIn("SameSite=Strict",cookie)
            self.assertIn(f"Max-Age={SESSION_AGE}",cookie)
            jar=SimpleCookie(cookie)
            name="arMixSession" if scope=="mix" else "arMainSession"
            value=jar[name].value
            self.assertNotEqual(value,self.roles[role])
            pair=f"{name}={value}"
            path="/status?channel=mix" if scope=="mix" else "/status"
            code,raw,grants=self.session_call(path,scope,cookie=pair)
            self.assertEqual(code,200)
            self.assertEqual(json.loads(raw)["role"],"guest" if role=="mix" else role)
            self.assertTrue(grants)
            self.assertEqual(self.session_call(path,cookie=pair)[0],403)
            self.assertEqual(self.session_call(path,scope,"invalid",pair)[0],403)
            self.assertEqual(self.session_call(path,scope,cookie=pair+"0")[0],403)
            if role!="admin":
                self.assertEqual(self.session_call("/next",scope,cookie=pair,method="POST")[0],403)
            if scope=="mix":
                self.assertEqual(self.session_call("/status","main",cookie=pair)[0],403)
                self.assertEqual(self.session_call("/status","mix",cookie=pair)[0],403)
            if role=="admin":
                self.assertEqual(self.session_call("/next",cookie=pair,method="POST")[0],403)
                self.assertEqual(self.session_call("/favorites",scope,cookie=pair)[0],200)
                # Key rotation invalidates every session signed using the old key.
                self.player.roles["admin"]="new-admin"
                self.assertEqual(self.session_call(path,scope,cookie=pair)[0],403)
                self.player.roles["admin"]="one"
        self.assertEqual(self.session_call("/auth/logout",method="POST")[0],403)
        code,_,cookies=self.session_call("/auth/logout","main",method="POST")
        self.assertEqual(code,204)
        self.assertEqual({c.split("=")[0] for c in cookies},
                         {"arMainSession","arMixSession","arAudio","arMixAudio"})
        self.assertTrue(all("Max-Age=0" in c for c in cookies))

    def test_session_expiration_and_scope(self):
        value=issue_session("one","main",now=1000)
        self.assertTrue(session_valid(value,"one","main",now=1001))
        self.assertFalse(session_valid(value,"one","main",now=1000+SESSION_AGE))
        self.assertFalse(session_valid(value,"one","mix",now=1001))
        self.assertFalse(session_valid(value,"two","main",now=1001))
        self.assertFalse(session_valid(value,"one","main",now=999))

    def test_repeat_roles_queue_and_mix_independence(self):
        p=self.player
        self.assertEqual(p.snapshot()["repeat"],"station")
        for role in ("guest","friend","mix"):
            self.assertEqual(self.call("/repeat?mode=one",role,"POST")[0],403)
        self.assertEqual(self.call("/repeat?mode=one&channel=mix","admin","POST")[0],403)
        self.assertEqual(self.call("/repeat?mode=invalid","admin","POST")[0],400)
        self.assertEqual(self.call("/repeat?mode=one","admin","POST")[0],200)
        current=p.repeat_track()
        self.assertIsNotNone(current)
        self.assertTrue(p.snapshot()["repeat_next"])
        self.assertEqual(self.call("/enqueue?id="+self.b,"friend","POST")[0],202)
        self.assertEqual(p.repeat_track(),current)
        self.assertIn(self.b,p.requests)
        mix=p.mix=MixChannel(list(p.tracks.values()),p.port,"/radio-mix",320,5)
        self.assertNotIn("repeat",mix.snapshot())
        self.assertEqual(self.call("/repeat?mode=station","admin","POST")[0],200)
        self.assertIsNone(p.repeat_track())
        self.assertFalse(p.snapshot()["repeat_next"])
        self.assertIn(self.b,p.requests)
        self.assertEqual(self.call("/repeat?mode=one","admin","POST")[0],200)
        p.skip.set()
        self.assertIsNone(p.repeat_track())
        p.skip.clear()
        self.assertEqual(self.call("/play?id="+self.b,"admin","POST")[0],202)
        self.assertIsNone(p.repeat_track())  # Explicit Play wins.
        p.stop_main()
        self.assertEqual(p.snapshot()["repeat"],"station")
        self.assertEqual(self.call("/repeat?mode=one","admin","POST")[0],409)

    def test_spectrum_is_real_and_scoped(self):
        import numpy as np
        from src.streaming.direct import RATE, BLOCK
        p=self.player
        p.mix=MixChannel(list(p.tracks.values()),p.port,"/radio-mix",320,5)
        t=np.arange(BLOCK)/RATE
        bass=(np.sin(2*np.pi*20*t)*18000).astype("<i2")
        treble=(np.sin(2*np.pi*16000*t)*18000).astype("<i2")
        # Inverted stereo channels must not cancel the analysis.
        p.spectrum.accept(np.column_stack((bass,-bass)))
        p.mix.spectrum.accept(np.column_stack((treble,treble)))
        self.assertEqual(self.call("/spectrum")[0],403)
        for role in ("admin","friend","guest"):
            code,raw,_=self.call("/spectrum",role)
            self.assertEqual(code,200)
            vals=json.loads(raw)["levels"]
            self.assertEqual(len(vals),7)
            self.assertGreater(vals[0],.6)
            self.assertGreater(vals[0],max(vals[1:]))
        self.assertEqual(self.call("/spectrum","mix")[0],403)
        code,raw,_=self.call("/spectrum?channel=mix","mix")
        self.assertEqual(code,200)
        vals=json.loads(raw)["levels"]
        self.assertGreater(vals[-1],.6)
        self.assertGreater(vals[-1],max(vals[:-1]))
        p.spectrum.reset()
        self.assertEqual(json.loads(self.call("/spectrum","guest")[1])["levels"],[0]*7)

    @unittest.skipUnless(shutil.which("ffmpeg"),"requires FFmpeg")
    def test_repeat_real_audio_preserves_rotation_and_manual_skip(self):
        import tempfile
        import wave
        import numpy as np
        from src.streaming.direct import RATE, program
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            tracks=[]
            for hz in (440,880,1320):
                path=Path(tmp)/f"{hz}.wav"
                t=np.arange(RATE)/RATE
                pcm=(np.sin(2*np.pi*hz*t)*16000).astype("<i2")
                with wave.open(str(path),"wb") as w:
                    w.setnchannels(2);w.setsampwidth(2);w.setframerate(RATE)
                    w.writeframes(np.column_stack((pcm,pcm)).tobytes())
                tracks.append(Track(path=path,artist="Demo",title=str(hz),duration=1))
            p=Mobile("127.0.0.1",Path(tmp),{"Demo":tracks},"Demo",8000,"/radio",threading.Event(),web_port=0)
            stop=threading.Event();seen=[]
            try:
                # Deterministic station rotation for the real PCM decoder test.
                def ordered(items):
                    while True:
                        yield from items
                with patch("src.streaming.direct.rotation",ordered):
                    audio=program(tracks,.2,seen.append,stop,p.skip,p)
                    try:
                        next(audio)
                        self.assertEqual(p.set_repeat("one"),200)
                        self.assertEqual(p.request_track(key(tracks[2]),False),202)
                        while len(seen)<3:
                            next(audio)
                        self.assertEqual(seen,["Demo — 440"]*3)
                        self.assertIn(key(tracks[2]),p.requests)
                        # Manual Next advances to the requested track and then
                        # repeats it. Turning repeat off resumes held rotation.
                        p.skip.set()
                        while len(seen)<4:
                            next(audio)
                        self.assertEqual(seen[-1],"Demo — 1320")
                        while len(seen)<5:
                            next(audio)
                        self.assertEqual(seen[-1],"Demo — 1320")
                        self.assertEqual(p.set_repeat("station"),200)
                        while len(seen)<6:
                            next(audio)
                        self.assertEqual(seen[-1],"Demo — 880")
                    finally:
                        audio.close()
            finally:
                p.close()

    def test_seek_authorization(self):
        status=json.loads(self.call("/status","admin")[1])
        self.assertTrue(status["seekable"])
        token=status["seek_id"]
        for role in ("guest","friend"):
            status=json.loads(self.call("/status",role)[1])
            self.assertFalse(status["seekable"])
            self.assertNotIn("seek_id",status)
            self.assertEqual(self.call("/seek?id="+token+"&position=10",role,"POST")[0],403)
        self.assertEqual(self.call("/seek?id=old&position=5","admin","POST")[0],409)
        self.assertEqual(self.call("/seek?id="+token+"&position=nan","admin","POST")[0],400)
        self.assertEqual(self.call("/seek?id="+token+"&position=5","admin","POST")[0],202)
        self.assertEqual(self.call("/seek?id="+token+"&position=6","admin","POST")[0],409)

    def test_mix_is_read_only_and_authentication_is_separate(self):
        p=self.player
        a,b=p.tracks.values()
        mix=p.mix=MixChannel([a,b,a],p.port,"/radio-mix",320,5)
        self.assertEqual(len(mix.tracks),2)
        mix.begin(b,a,0,1,44100)
        mix.advance(44100*4)
        code,raw,cookie=self.call("/status?channel=mix","mix")
        self.assertEqual(code,200)
        result=json.loads(raw)
        self.assertEqual(result["stream"],"/listen/mix")
        self.assertEqual(result["station"],"ArtistRadio MIX")
        self.assertEqual(result["current"]["id"],self.b)
        self.assertEqual(result["position"],4)
        self.assertFalse(result["seekable"])
        self.assertNotIn("seek_id",result)
        self.assertIn("arMixAudio=",cookie)
        self.assertIn("Path=/listen/mix",cookie)
        self.assertIn("HttpOnly",cookie)
        mix_cookie=cookie.split(";")[0]
        self.assertEqual(self.call("/listen/mix",cookie=mix_cookie)[:2],(200,b"MIX test data"))
        self.assertEqual(self.call("/listen",cookie=mix_cookie)[0],403)
        main_cookie=self.call("/status","admin")[2].split(";")[0]
        self.assertEqual(self.call("/listen/mix",cookie=main_cookie)[0],403)
        for action in ("seek","next","station","enqueue","play","favorite","clear"):
            self.assertEqual(self.call("/"+action+"?channel=mix","admin","POST")[0],403)
            self.assertEqual(self.call("/"+action,"mix","POST")[0],403)
        self.assertEqual(self.call("/status","mix")[0],403)
        self.assertEqual(self.call("/status?channel=mix")[0],403)
        self.assertEqual(self.call("/folders?channel=mix","mix")[0],403)
        p.stop_main()
        self.assertFalse(p.snapshot()["live"])
        self.assertTrue(mix.snapshot()["live"])
        self.assertEqual(mix.snapshot()["position"],4)
        p.prepare_main("Demo")
        p.begin(a,b,0,1,44100)
        mix.close()
        self.assertTrue(p.snapshot()["live"])
        self.assertFalse(mix.snapshot()["live"])
        self.assertFalse(p.skip.is_set())

    def test_mix_worker_runs_without_listeners_and_uses_own_stop(self):
        from unittest.mock import patch
        p=self.player
        mix=p.mix=MixChannel(p.tracks.values(),p.port,"/radio-mix",320,5)
        entered=threading.Event()
        args=[]
        def run(*values):
            args.extend(values)
            entered.set()
            mix.stop.wait(2)
        with patch("src.mobile.broadcast",side_effect=run):
            self.assertTrue(mix.start("secret"))
            self.assertTrue(entered.wait(2))
            self.assertTrue(mix.running)
            self.assertEqual(mix.listeners,0)
            self.assertEqual(args[2],"/radio-mix")
            self.assertIs(args[7],mix.stop)
            self.assertIs(args[8],mix.skip)
            self.assertIsNot(args[8],p.skip)
            p.stop_main()
            self.assertTrue(mix.running)
            mix.close()
            mix.thread.join(2)
            self.assertFalse(mix.running)

    def test_admin_can_tune_mix_without_changing_station(self):
        p = self.player
        a,b = p.tracks.values()
        mix = p.mix = MixChannel([a,b],p.port,"/radio-mix",320,5)
        mix.begin(b,a,0,1,44100)
        mix.advance(44100*3)
        active = p.active
        result = json.loads(self.call("/status","admin")[1])
        self.assertTrue(result["station_picker"])
        self.assertTrue(result["mix_live"])
        self.assertEqual(result["main_active"],active)
        self.assertIn("arMixAudio=",self.call("/status","admin")[2])
        result = json.loads(self.call("/status?channel=mix","admin")[1])
        self.assertTrue(result["station_picker"])
        self.assertEqual(result["role"],"guest")
        self.assertEqual(result["main_active"],active)
        self.assertTrue(result["main_live"])
        self.assertFalse(result["seekable"])
        self.assertIn("arAudio=",self.call("/status?channel=mix","admin")[2])
        for path in ("/stations","/stations?channel=mix"):
            directory = json.loads(self.call(path,"admin")[1])
            self.assertEqual(directory[0]["id"],"mix")
            self.assertEqual(directory[1]["id"],active)
        self.assertEqual(self.call("/stations?channel=mix","mix")[0],403)
        self.assertEqual(self.call("/stations?channel=mix","friend")[0],403)
        self.assertEqual(self.call("/stations?channel=mix","guest")[0],403)
        self.assertEqual(self.call("/station?id=mix","admin","POST")[0],404)
        self.assertEqual(self.call("/station?id="+active+"&channel=mix","admin","POST")[0],403)
        self.assertEqual(p.active,active)
        self.assertFalse(p.skip.is_set())
        self.assertEqual(mix.snapshot()["position"],3)
        mix.close()
        self.assertFalse(json.loads(self.call("/status","admin")[1])["mix_live"])

    def test_quality_api_native_and_permissions(self):
        p=self.player
        mix=p.mix=MixChannel(p.tracks.values(),p.port,"/radio-mix",192,5)
        p.quality_streams.begin(320)
        mix.quality_streams.begin(192)
        main_cookie=self.call("/status","guest")[2].split(";")[0]
        mix_cookie=self.call("/status?channel=mix","mix")[2].split(";")[0]
        self.assertEqual(self.call("/listen?quality=320",cookie=main_cookie)[:2],
                         (200,b"MP3 test data"))
        self.assertEqual(self.call("/listen/mix?quality=192",cookie=mix_cookie)[:2],
                         (200,b"MIX test data"))
        self.assertEqual(self.call("/listen/mix?quality=128",cookie=main_cookie)[0],403)
        self.assertEqual(self.call("/listen?quality=128",cookie=mix_cookie)[0],403)
        for invalid in ("256","foo","","128&quality=192"):
            self.assertEqual(self.call("/listen?quality="+invalid,cookie=main_cookie)[0],400)
        p.quality_streams.end()
        self.assertEqual(self.call("/listen?quality=128",cookie=main_cookie)[0],503)
        mix.close()
        self.assertEqual(self.call("/listen/mix?quality=320",cookie=mix_cookie)[0],503)

    @unittest.skipUnless(shutil.which("ffmpeg"),"requires FFmpeg")
    def test_real_quality_variants_shared_and_channel_isolated(self):
        import numpy as np
        p=self.player
        mix=p.mix=MixChannel(p.tracks.values(),p.port,"/radio-mix",192,5)
        p.quality_streams.begin(320)
        mix.quality_streams.begin(192)
        main_cookie=self.call("/status","guest")[2].split(";")[0]
        mix_cookie=self.call("/status?channel=mix","mix")[2].split(";")[0]
        def pcm(hz):
            mono=(9000*np.sin(2*np.pi*hz*np.arange(4410)/44100)).astype("<i2")
            return np.repeat(mono[:,None],2,axis=1).tobytes()
        main_pcm,mix_pcm=pcm(440),pcm(880)
        done=threading.Event()
        def feed():
            while not done.is_set():
                p.quality_streams.publish(main_pcm)
                mix.quality_streams.publish(mix_pcm)
                done.wait(.08)
        feeder=threading.Thread(target=feed,daemon=True)
        feeder.start()
        captured={}
        errors=[]
        def listen(name,path,cookie):
            conn=HTTPConnection(*p.server.server_address,timeout=12)
            try:
                conn.request("GET",path,headers={"Cookie":cookie})
                response=conn.getresponse()
                if response.status!=200:
                    raise AssertionError((name,response.status))
                captured[name]=(response.getheader("icy-br"),response.read(20000))
            except Exception as exc:
                errors.append(exc)
            finally:
                conn.close()
        workers=[threading.Thread(target=listen,args=x,daemon=True) for x in (
            ("128a","/listen?quality=128",main_cookie),
            ("128b","/listen?quality=128",main_cookie),
            ("192","/listen?quality=192",main_cookie),
            ("320","/listen/mix?quality=320",mix_cookie))]
        try:
            for worker in workers:
                worker.start()
            deadline=time.monotonic()+5
            shared=False
            while time.monotonic()<deadline:
                with p.quality_streams.lock:
                    variant=p.quality_streams.variants.get(128)
                if variant:
                    with variant.lock:
                        shared=len(variant.clients)==2
                    if shared:
                        break
                time.sleep(.02)
            self.assertTrue(shared,"two listeners should share one 128 kb/s encoder")
            for worker in workers:
                worker.join(13)
            self.assertFalse(any(worker.is_alive() for worker in workers))
            self.assertFalse(errors,errors)
            self.assertEqual(set(captured),{"128a","128b","192","320"})
            rates=(0,32,40,48,56,64,80,96,112,128,160,192,224,256,320,0)
            for name,(header,data) in captured.items():
                expected=int(name[:3])
                self.assertEqual(header,str(expected))
                self.assertEqual(len(data),20000)
                # Check successive MPEG1 Layer III frames, not just HTTP metadata.
                frame_rates=[]
                for i in range(len(data)-4):
                    if data[i]==255 and data[i+1]&0xfe==0xfa and data[i+2]&12==0:
                        bitrate=rates[data[i+2]>>4]
                        step=(144000*bitrate)//44100+((data[i+2]>>1)&1)
                        if step and i+step+3<len(data) and data[i+step]==255 and data[i+step+1]&0xfe==0xfa:
                            frame_rates.append(bitrate)
                self.assertGreaterEqual(frame_rates.count(expected),10)
                decoded=subprocess.run(["ffmpeg","-v","error","-f","mp3","-i","pipe:0",
                                        "-ac","1","-f","s16le","pipe:1"],input=data,
                                       stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True).stdout
                signal=np.frombuffer(decoded,dtype="<i2").astype(float)
                spectrum=np.abs(np.fft.rfft(signal*np.hanning(len(signal))))
                tone=np.argmax(spectrum)*44100/len(signal)
                self.assertAlmostEqual(tone,880 if name=="320" else 440,delta=8)
            self.assertFalse(p.skip.is_set())
            self.assertFalse(mix.stop.is_set())
        finally:
            done.set()
            feeder.join(2)
            p.quality_streams.end()
            mix.close()


