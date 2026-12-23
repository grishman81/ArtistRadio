import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from src.library.models import Track
from src.mobile import Mobile, key


class Stream(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/radio" else 404)
        self.end_headers()
        self.wfile.write(b"MP3 test data")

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
        self.roles = {"admin":"one","friend":"two","guest":"three"}
        self.player = Mobile("127.0.0.1",Path("."),{"Demo":[a,b]},"Demo",source.server_port,
                             "/radio",threading.Event(),web_port=0,token="one",roles=self.roles)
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
        for role in self.roles:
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
