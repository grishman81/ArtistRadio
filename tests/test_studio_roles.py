import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from src.library.models import Track
from src.mobile import Mobile, MixChannel, key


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
