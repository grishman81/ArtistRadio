import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import artist_web as web
from src.library.database import LibraryDatabase


class PlayerTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for obj, key, value in [(web, "ROOT", root), (web, "STATE", root / "state.json"),
                                (web, "DB", root / "library.db"), (web.config, "MUSIC_ROOT", root)]:
            p = patch.object(obj, key, value)
            p.start()
            self.addCleanup(p.stop)
        db = LibraryDatabase(root)
        db.create()
        db.connection.executescript("""
            INSERT INTO artists(id,name) VALUES(1,'Артист');
            INSERT INTO albums(id,artist_id,title) VALUES(1,1,'Album');
        """)
        paths = [str(root / name) for name in ("a.mp3", "b.mp3")]
        for i, path in enumerate(paths, 1):
            db.connection.execute("INSERT INTO tracks(id,album_id,title,duration,path) VALUES(?,1,?,265,?)",
                                  (i, f"Song {i}", path))
        db.commit()
        db.close()
        (root / "cover.jpg").write_bytes(b"\xff\xd8test")
        self.state = dict(station="Test", running=True, track=paths[0], position=108, queue=paths[1:])
        web.STATE.write_text(json.dumps(self.state))
        self.server = web.ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        threading.Thread(target=self.server.serve_forever, args=(.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, url, method="GET", auth=True):
        client = HTTPConnection(*self.server.server_address, timeout=3)
        headers = {"Authorization": "Bearer " + web.TOKEN} if auth else {}
        client.request(method, url, headers=headers)
        response = client.getresponse()
        result = response.status, response.read()
        client.close()
        return result

    def test_metadata(self):
        status, body = self.call("/status")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["current"]["title"], "Song 1")
        self.assertEqual(data["queue"][0]["title"], "Song 2")
        self.assertNotIn("path", data["current"])
        self.assertEqual(data["position"], 108)
        self.assertTrue(data["live"])

    def test_library(self):
        self.assertEqual(len(json.loads(self.call("/library?q=%D0%90%D0%A0")[1])), 2)
        self.assertEqual(len(json.loads(self.call("/library?q=song%202")[1])), 1)
        self.assertEqual(self.call("/cover?id=1")[1], b"\xff\xd8test")
        self.assertEqual(self.call("/cover?id=999")[0], 404)

    def test_access(self):
        self.assertEqual(self.call("/status", auth=False)[0], 403)
        self.assertEqual(self.call("/next", "POST", False)[0], 403)
        self.assertEqual(self.call("/next")[0], 404)
        self.assertEqual(web.read_json(web.STATE), self.state)

    def test_next(self):
        self.assertEqual(self.call("/next", "POST")[0], 202)
        self.assertEqual(web.read_json(web.STATE), dict(self.state, command="next"))
        self.assertEqual(self.call("/next", "POST")[0], 409)

    def test_crossfade(self):
        web.STATE.write_text(json.dumps(dict(self.state, crossfade_running=True)))
        self.assertEqual(self.call("/next", "POST")[0], 409)
