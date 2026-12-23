import json
import shutil
import tempfile
import unittest
import wave
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from threading import Event
from urllib.parse import quote

import numpy as np
from PIL import Image

from src.library.models import Track
from src.mobile import Mobile, key
from src.streaming.direct import RATE, program


class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.skip = Event()
        self.a = Track(path=self.root/"station.wav", artist="Station", title="Auto",
                       album="Live", duration=12)
        self.songs = [Track(path=self.root/f"{n}.wav", artist="Тест", album="Demo",
                            year=2020, track=n, title=f"Песня {n}", duration=12)
                      for n in range(1, 16)]
        self.p = Mobile("127.0.0.1", self.root,
                        {"Station":[self.a], "Тест":self.songs[::-1]},
                        "Station", 8000, "/radio", self.skip, web_port=0)
        self.addCleanup(self.p.close)

    def call(self, path, auth=True):
        client = HTTPConnection(*self.p.server.server_address, timeout=3)
        method = "POST" if path.startswith(("/enqueue", "/play", "/album?", "/enqueue-folder?", "/remove", "/clear", "/move")) else "GET"
        try:
            headers = {"Authorization":"Bearer "+self.p.token} if auth else {}
            client.request(method, path, headers=headers)
            response = client.getresponse()
            return response.status, response.read()
        finally:
            client.close()

    def get(self, path):
        code, body = self.call(path)
        self.assertEqual(code, 200)
        return json.loads(body)

    def test_browse_and_search(self):
        artists = self.get("/catalog")
        self.assertEqual(artists["total"], 2)
        artist = next(r for r in artists["rows"] if r["name"]=="Тест")
        album = self.get("/catalog?artist="+artist["id"])["rows"][0]
        self.assertEqual((album["year"],album["count"]), (2020,15))
        tracks = self.get("/catalog?album="+album["id"])
        self.assertEqual([r["number"] for r in tracks["rows"]],list(range(1,13)))
        self.assertEqual(tracks["rows"][1]["album_id"], album["id"])
        query = quote("тЕст 2020 demo")
        result = self.get("/catalog?q="+query+"&page=1")
        self.assertEqual(len(result["rows"]),3)
        self.assertNotIn("path",result["rows"][0])
        Image.new("RGB",(300,300),"yellow").save(self.root/"cover.jpg")
        self.assertEqual(self.call("/album-art?id="+album["id"])[0],200)

    def test_access_and_duplicates(self):
        path = "/enqueue?id="+key(self.songs[0])
        for url in (path, "/play?id="+key(self.a), "/catalog", "/album-art"):
            self.assertEqual(self.call(url,False)[0],403)
        self.assertEqual(self.call(path)[0],409)
        self.p.begin(self.a,self.a,0,1,RATE)
        self.assertEqual(self.call("/play?id=invalid")[0],404)
        self.assertEqual(self.call(path)[0],202)
        self.assertEqual(self.call(path)[0],204)
        self.assertEqual(self.call("/play?id="+key(self.songs[0]))[0],202)
        self.assertEqual(len(self.get("/status")["queue"]),2)
        self.assertTrue(self.skip.is_set())

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
    def test_now_then_fifo_then_station(self):
        songs = self.songs[:3]
        for n,t in enumerate([self.a]+songs,1):
            with wave.open(str(t.path),"wb") as w:
                w.setparams((2,2,RATE,0,"NONE",""))
                w.writeframes(np.full((12*RATE,2),n*1000,dtype="<i2").tobytes())
        seen=[]
        with closing(program([self.a],5,seen.append,Event(),self.skip,self.p)) as audio:
            next(audio)
            for track in songs[:2]:
                self.assertEqual(self.call("/enqueue?id="+key(track))[0],202)
            self.assertFalse(self.skip.is_set())
            self.assertEqual(self.call("/play?id="+key(songs[2]))[0],202)
            state=self.get("/status")
            self.assertEqual([t["title"] for t in state["queue"]],
                             ["Песня 3","Песня 1","Песня 2","Auto"])
            for index,(left,right) in enumerate([(1,4),(4,2),(2,3),(3,1)],2):
                while len(seen)<index:
                    block=next(audio)
                    self.p.advance(len(block))
                self.assertEqual(len(block),5*RATE)
                self.assertEqual(block[0,0],left*1000)
                self.assertEqual(block[-1,0],right*1000)
                self.assertAlmostEqual(int(block[len(block)//2,0]),500*(left+right),delta=1)
            self.assertEqual(self.get("/status")["station"],"Station Radio")

    def test_queue_controls(self):
        self.p.begin(self.a,self.a,0,1,RATE)
        album = "/album?id=" + key(self.songs[0])
        self.assertEqual(self.call(album, False)[0],403)
        self.assertEqual(json.loads(self.call(album)[1])["added"],15)
        self.assertEqual(json.loads(self.call(album)[1])["added"],0)
        state = self.get("/status")
        ids = [row["id"] for row in state["queue"] if row.get("editable")]
        self.assertEqual(ids, list(map(key,self.songs)))
        version = state["version"]
        self.assertEqual(self.call(f"/move?id={ids[0]}&target={ids[2]}&version={version}")[0],200)
        self.assertEqual(self.call("/clear?version="+version)[0],412)
        state = self.get("/status")
        self.assertEqual(state["queue"][2]["id"],ids[0])
        self.assertEqual(self.call("/remove?id="+ids[1]+"&version="+state["version"])[0],200)
        self.assertEqual(self.p.take_track(),self.songs[2])
        self.assertEqual(self.call("/clear?version="+self.get("/status")["version"])[0],200)
        self.assertEqual([r["id"] for r in self.get("/status")["queue"]],[ids[2],key(self.a)])

    def test_real_folder_hierarchy(self):
        from src.mobile import FolderCatalog
        from pathlib import PureWindowsPath
        root = PureWindowsPath(r"D:\Share\Music")
        paths = ["Зарубежные/Мой сборник/10.mp3",
                 "Зарубежные/Мой сборник/2.mp3",
                 "Зарубежные/Мой сборник/CD 2/2.mp3",
                 "Зарубежные/Michael Jackson/Dangerous/01 Jam.mp3",
                 "Русские/Мой сборник/2.mp3",
                 "single.mp3"]
        tracks = [Track(path=root/path,artist="Unique "+str(i),album="Same",
                        title="Song "+str(i),duration=20) for i,path in enumerate(paths)]
        outsider = Track(path=PureWindowsPath(r"C:\other.mp3"),artist="Outside")
        f = FolderCatalog(root, tracks+[outsider,tracks[0]])
        top = f.children()
        self.assertEqual([r.get("name", r.get("filename")) for r in top],
                         ["Зарубежные","Русские","single.mp3"])
        foreign = f.children(top[0]["id"])
        mix = next(r for r in foreign if r["name"]=="Мой сборник")
        rows = f.children(mix["id"])
        self.assertEqual([r.get("name",r.get("filename")) for r in rows],
                         ["CD 2","2.mp3","10.mp3"])
        self.assertEqual([t.title for t in f.direct_tracks(mix["id"])],["Song 1","Song 0"])
        self.assertEqual(f.children(rows[0]["id"])[0]["title"],"Song 2")
        self.assertEqual(len(f.children(term="мой сборник 2.mp3")),3)
        self.assertNotIn("D:",json.dumps(rows,ensure_ascii=False))
        self.assertNotIn("Share",json.dumps(rows,ensure_ascii=False))
        with self.assertRaises(KeyError):
            f.page({"folder":["../../.."]})

    def test_folder_http_and_queue(self):
        self.assertEqual(self.call("/folders", False)[0],403)
        folders=self.get("/folders")
        self.assertEqual(folders["total"],16)
        self.assertEqual(folders["rows"][0]["filename"],"1.wav")
        self.assertEqual(folders["rows"][0]["display_name"],"1")
        self.assertEqual(folders["rows"][1]["filename"],"2.wav")
        self.assertEqual(self.call("/folders?folder=unknown")[0],404)
        self.assertEqual(self.call("/folders?page=abc")[0],400)
        self.assertEqual(self.get("/folders?q="+quote("песня 11"))["total"],1)
        self.p.begin(self.a,self.a,0,1,RATE)
        self.assertEqual(self.call("/enqueue-folder?id=root", False)[0],403)
        self.assertEqual(json.loads(self.call("/enqueue-folder?id=root")[1])["added"],16)
        self.assertEqual(json.loads(self.call("/enqueue-folder?id=root")[1])["added"],0)
        self.assertEqual(self.get("/status")["queue"][0]["title"],"Песня 1")

    def test_folder_pagination(self):
        from src.mobile import FolderCatalog
        tracks=[Track(path=self.root/("Song "+str(n)+".wav")) for n in range(1,132)]
        f=FolderCatalog(self.root,tracks)
        pages=[f.page({"page":[str(n)]}) for n in range(3)]
        self.assertEqual([len(p["rows"]) for p in pages],[60,60,11])
        self.assertEqual(len({t["id"] for page in pages for t in page["rows"]}),131)
