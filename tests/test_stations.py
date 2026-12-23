import json
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path

from PIL import Image

from src.library.models import Track
from src.mobile import Mobile
from src.streaming.direct import broadcast


class StationsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.groups = {}
        for artist, tone in [("A", 440), ("Б", 880), ("Missing", 0)]:
            folder = root / artist
            folder.mkdir()
            self.groups[artist] = [Track(path=folder / "test.wav", artist=artist,
                                         title=str(tone), duration=10)]
        self.skip = threading.Event()
        self.player = Mobile("127.0.0.1", root, self.groups, "A", 8000, "/radio",
                             self.skip, web_port=0)
        self.addCleanup(self.player.close)
        self.ids = {r["name"]: r["id"] for r in self.player.station_list()}

    def call(self, url, auth=True):
        client = HTTPConnection(*self.player.server.server_address, timeout=3)
        headers = {"Authorization": "Bearer "+self.player.token} if auth else {}
        try:
            client.request("POST" if url.startswith("/station?") else "GET", url, headers=headers)
            response = client.getresponse()
            return response.status, response.read()
        finally:
            client.close()

    def test_station_api(self):
        self.assertEqual(self.call("/stations", False)[0], 403)
        directory = json.loads(self.call("/stations")[1])
        self.assertEqual(directory[0]["id"], "mix")
        self.assertEqual(directory[0]["channel"], "mix")
        self.assertEqual(directory[0]["count"], len(self.player.tracks))
        self.assertEqual({s["name"] for s in directory[1:]}, set(self.groups))
        self.assertNotIn("path", directory[0])
        target = "/station?id="+self.ids["Б"]
        self.assertEqual(self.call(target, False)[0], 403)
        self.assertEqual(self.call("/station?id=unknown")[0], 404)
        self.assertEqual(self.call("/station?id=mix")[0], 404)
        self.assertEqual(self.call(target)[0], 409)
        t = self.groups["A"][0]
        self.player.begin(t, t, 0, 100, 44100)
        self.assertEqual(self.call("/station?id="+self.ids["A"])[0], 204)
        self.assertFalse(self.skip.is_set())
        self.assertEqual(self.call(target)[0], 202)
        self.assertEqual(self.call(target)[0], 409)
        self.assertTrue(self.skip.is_set())

    def test_portrait(self):
        url = "/portrait?id="+self.ids["A"]
        Image.new("RGB", (640, 450), "blue").save(self.groups["A"][0].path.parent/"artist.jpg")
        self.assertEqual(self.call(url, False)[0], 403)
        status, data = self.call(url)
        self.assertEqual(status, 200)
        self.assertTrue(data.startswith(b"\xff\xd8"))

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
    def test_single_stream(self):
        for artist in ("A", "Б"):
            track = self.groups[artist][0]
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            f"sine=frequency={track.title}:duration=10", str(track.path)], check=True)
        stop = threading.Event()
        errors = []
        output = bytearray()

        def run():
            try:
                broadcast(self.groups["A"], port, "/radio", "test", 128, .5,
                          lambda msg: None, stop, self.skip, self.player)
            except Exception as exc:
                errors.append(exc)

        def wait(predicate):
            deadline = time.monotonic()+8
            while time.monotonic() < deadline and worker.is_alive():
                state = json.loads(self.call("/status")[1])
                if predicate(state):
                    return state
                time.sleep(.05)
            self.fail(str(errors or "timeout waiting for station"))

        def drain():
            while block := conn.recv(65536):
                output.extend(block)

        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            port = server.getsockname()[1]
            server.listen()
            server.settimeout(4)
            worker = threading.Thread(target=run, daemon=True)
            worker.start()
            with server.accept()[0] as conn:
                conn.settimeout(10)
                header = b""
                while not header.endswith(b"\r\n\r\n"):
                    piece = conn.recv(2048)
                    self.assertTrue(piece)
                    header += piece
                self.assertTrue(header.startswith(b"PUT /radio HTTP/1.1"))
                conn.sendall(b"HTTP/1.1 100 Continue\r\n\r\n")
                reader = threading.Thread(target=drain, daemon=True)
                reader.start()
                try:
                    wait(lambda s: s["position"] > 1.5)
                    before = len(output)
                    self.assertGreater(before, 0)
                    self.assertEqual(self.call("/station?id="+self.ids["Б"])[0], 202)
                    state = wait(lambda s: s["active"] == self.ids["Б"] and s["position"] > 1.5)
                    self.assertEqual(state["station"], "Б Radio")
                    self.assertEqual(state["queue"][0]["artist"], "Б")
                    self.assertGreater(len(output), before)
                    self.assertEqual(self.call("/station?id="+self.ids["Missing"])[0], 202)
                    state = wait(lambda s: s["switch_error"] and s["position"] > .5 and
                                 len(self.player.history) >= 3)
                    self.assertEqual(state["current"]["artist"], "Б")
                    self.assertTrue(state["live"])
                finally:
                    stop.set()
                    worker.join(5)
                    reader.join(5)
        self.assertFalse(errors, errors)
        self.assertFalse(worker.is_alive())


class FolderStationsTests(unittest.TestCase):
    def test_grouping_by_disk_layout(self):
        from pathlib import PureWindowsPath
        from src.mobile import group_stations, station_title
        root = PureWindowsPath(r"D:\Share\Music")
        paths = ["Зарубежные/Michael Jackson/Dangerous/01 Jam.mp3",
                 "Зарубежные/Michael Jackson/Bad/Disc 1/01 Bad.flac",
                 "Зарубежные/90er - 100 Hits (2023)/01 Song.mp3",
                 "Зарубежные/90er - 100 Hits (2023)/02 Song.mp3",
                 "Русские/90er - 100 Hits (2023)/01 Song.mp3",
                 "Зарубежные/Loose.mp3",
                 "Root.mp3"]
        tracks = [Track(path=root/file, artist="Tag Artist "+str(i), album="Album "+str(i),
                        title="Song "+str(i)) for i,file in enumerate(paths)]
        grouped = group_stations(root,tracks+[tracks[0]])
        self.assertEqual(len(grouped),5)
        self.assertEqual(sum(map(len,grouped.values())),7)
        self.assertEqual(len(grouped["Зарубежные / Michael Jackson"]),2)
        mix = grouped["Зарубежные / 90er - 100 Hits (2023)"]
        self.assertEqual([t.artist for t in mix],["Tag Artist 2","Tag Artist 3"])
        self.assertEqual(station_title(grouped,"Русские / 90er - 100 Hits (2023)"),"90er - 100 Hits (2023)")
        selected = group_stations(root/"Зарубежные",tracks)
        self.assertEqual(len(selected),3)
        self.assertEqual(len(selected["Michael Jackson"]),2)
        self.assertEqual(len(selected["90er - 100 Hits (2023)"]),2)
        self.assertEqual(len(group_stations(root,tracks,"1")["Зарубежные"]),5)
        self.assertEqual(len(group_stations(root/"Зарубежные",tracks,"2")["Michael Jackson / Bad"]),1)

    def test_station_api_with_folder_groups(self):
        from src.mobile import group_stations
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"Music"
            one=root/"Foreign"/"Hits"
            two=root/"Russian"/"Hits"
            for folder in (one,two):
                (folder/"Disc 1").mkdir(parents=True)
            a=Track(path=one/"Disc 1"/"01.wav",artist="A",album="Mix",title="First",duration=8)
            b=Track(path=one/"Disc 1"/"02.wav",artist="B",album="Mix",title="Second",duration=8)
            c=Track(path=two/"Disc 1"/"01.wav",artist="C",album="Mix",title="Third",duration=8)
            Image.new("RGB",(150,150),"blue").save(one/"folder.jpg")
            groups=group_stations(root,[b,c,a])
            skip=threading.Event()
            player=Mobile("127.0.0.1",root,groups,"Foreign / Hits",8000,"/radio",skip,web_port=0)
            try:
                rows=player.station_list()
                self.assertEqual([(r["name"],r["category"],r["count"]) for r in rows],
                                 [("Hits","Foreign",2),("Hits","Russian",1)])
                self.assertNotEqual(rows[0]["id"],rows[1]["id"])
                self.assertEqual(player.active,rows[0]["id"])
                self.assertEqual(player.snapshot()["station"],"Hits Radio")
                self.assertEqual(len(player.folder_catalog.children(term="Second")),1)
                thumb=player.thumbnail(rows[0]["id"])
                self.assertIsNotNone(thumb)
                player.begin(a,b,0,1,44100)
                self.assertEqual(player.snapshot()["current"]["artist"],"A")
                with player.lock:
                    player.pending=rows[1]["id"]
                    skip.set()
                target,tracks=player.requested_station()
                self.assertEqual((target,tracks),(rows[1]["id"],[c]))
                player.begin(c,c,0,1,44100,target)
                self.assertEqual(player.active,rows[1]["id"])
                self.assertEqual(player.snapshot()["current"]["artist"],"C")
            finally:
                player.close()
