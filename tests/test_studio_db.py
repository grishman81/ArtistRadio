import json
import tempfile
import unittest
from http.client import HTTPConnection
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.library.models import Track
from src.mobile import Mobile, info, key
from src.studio_db import StudioDB


class DatabaseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "Музыка"
        self.root.mkdir()
        self.db = StudioDB(self.root, self.base)
        self.stop = Event()
        self.reader = Mock()
        self.reader.read.side_effect = lambda p: Track(path=p, title=p.stem, artist="Тест",
                                                       duration=40, year=1990)
        for name in ("a.mp3","b.mp3","c.mp3"):
            (self.root/name).write_bytes(b"fixture")

    def scan(self):
        return self.db.scan(self.reader, self.stop, lambda text: None)

    def test_incremental(self):
        self.scan()
        self.assertEqual(self.reader.read.call_count,3)
        self.reader.reset_mock()
        self.scan()
        self.reader.read.assert_not_called()
        (self.root/"b.mp3").write_bytes(b"new")
        (self.root/"a.mp3").unlink()
        (self.root/"d.mp3").write_bytes(b"fixture")
        self.scan()
        self.assertEqual(self.reader.read.call_count,2)
        restored = StudioDB(self.root,self.base).load()
        self.assertEqual([t.title for t in restored["Тест"]],["b","c","d"])
        self.assertEqual(StudioDB(self.base,self.base).load(),{})

    def test_album_tag_catalog_roundtrip(self):
        def read(p):
            return Track(path=p, title=p.stem, artist="Тест", album="Folder",
                         album_tag="Tagged" if p.stem == "a" else "")
        self.reader.read.side_effect = read
        self.scan()
        restored = self.db.load()["Тест"]
        self.assertEqual([t.album_tag for t in restored], ["Tagged", "", ""])
        self.assertEqual(info(restored[0], playing=True)["album_tag"], "Tagged")
        self.assertEqual(info(restored[1], playing=True)["album_tag"], "")

    def test_legacy_album_tag_lazy(self):
        try:
            from src.library.metadata import MetadataReader
        except ImportError:
            self.skipTest("Mutagen is not installed")
        self.scan()
        # Simulate the old on-disk schema (no separate tag field).
        with self.db.open() as db, db:
            rows = db.execute("SELECT path, meta FROM songs").fetchall()
            for path, meta in rows:
                data = json.loads(meta)
                data.pop("album_tag", None)
                data["album"] = "Folder"
                db.execute("UPDATE songs SET meta=? WHERE path=?",
                           (json.dumps(data), path))
        a,b,c = self.db.load()["Тест"]
        self.assertIsNone(a.album_tag)
        with patch("src.library.metadata.File", return_value=SimpleNamespace(tags={"ALBUM": ["Tagged"]})) as reader:
            self.assertEqual(info(a, playing=True)["album_tag"], "Tagged")
            self.assertEqual(info(a, playing=True)["album_tag"], "Tagged")
            reader.assert_called_once_with(a.path)
        with patch("src.library.metadata.File", return_value=SimpleNamespace(tags={})) as reader:
            self.assertEqual(info(b, playing=True)["album_tag"], "")
            self.assertEqual(b.album, "Folder")
            new = MetadataReader().read(c.path)
            self.assertEqual(new.album_tag, "")
            self.assertEqual(new.album, c.path.parent.name)

    def test_interrupted_or_unavailable(self):
        self.scan()
        (self.root/"a.mp3").unlink()
        self.stop.set()
        self.assertEqual(self.scan(),{})
        self.stop.clear()
        self.root.rename(self.base/"offline")
        with self.assertRaises(ValueError):
            self.scan()
        self.assertEqual(len(self.db.load()["Тест"]),3)

    def test_cache(self):
        producer = Mock(return_value=b"image")
        self.db.picture("album","1",producer)
        self.assertEqual(StudioDB(self.root,self.base).picture("album","1",producer),b"image")
        producer.assert_called_once()
        self.db.picture("album","2",producer)
        self.assertEqual(producer.call_count,2)

    def open_player(self):
        db = StudioDB(self.root,self.base)
        return Mobile("127.0.0.1",self.root,db.load(),"Тест",8000,"/radio",Event(),
                      web_port=0,database=db)

    def request(self,p,path,auth=True):
        client = HTTPConnection(*p.server.server_address,timeout=3)
        try:
            headers = {"Authorization":"Bearer "+p.token} if auth else {}
            client.request("POST" if "?" in path else "GET",path,headers=headers)
            response = client.getresponse()
            data = response.read()
            self.assertEqual(response.status,200 if auth else 403)
            return json.loads(data) if data else None
        finally:
            client.close()

    def test_restart(self):
        a,b,c = self.scan()["Тест"]
        player = self.open_player()
        try:
            player.begin(a,b,0,1,44100)
            self.request(player,"/favorite?id="+key(b),False)
            self.assertFalse(self.db.get("favorites"))
            self.request(player,"/favorite?id="+key(c))
            self.assertEqual(self.request(player,"/favorites")["songs"][0]["id"],key(c))
            player.request_track(key(b),False)
            player.request_track(key(c),False)
            played = player.take_track()
            player.begin(played,a,0,1,44100)
        finally:
            player.close()
        player = self.open_player()
        try:
            self.assertEqual(list(player.requests),[key(c)])
            self.assertEqual(list(player.favorites),[key(c)])
            self.request(player,"/favorite?id="+key(c)+"&remove=1")
            self.assertEqual(self.db.get("favorites"),[])
        finally:
            player.close()
