import json
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from contextlib import nullcontext
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch, Mock

from src.library.models import Track
from src.mobile import Mobile
from src.streaming.direct import broadcast


class TestMobile(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.tracks = [Track(path=root/f"{i}.wav", artist="Test", title=str(i), duration=3)
                       for i in (440, 880)]
        self.skip = threading.Event()
        self.player = Mobile("127.0.0.1", root, {"Test": self.tracks}, "Test",
                             8000, "/radio", self.skip, web_port=0)
        self.addCleanup(self.player.close)

    def call(self, url="/status", auth=True):
        client = HTTPConnection(*self.player.server.server_address, timeout=3)
        headers = {"Authorization": "Bearer "+self.player.token} if auth else {}
        client.request("POST" if url == "/next" else "GET", url, headers=headers)
        response = client.getresponse()
        data = response.read()
        client.close()
        return response.status, data

    def state(self):
        return json.loads(self.call()[1])

    def test_api(self):
        self.assertIn(b"ArtistRadio", self.call("/", False)[1])
        self.assertEqual(self.call("/status", False)[0], 403)
        self.assertEqual(self.call("/next", False)[0], 403)
        self.assertEqual(self.call("/next")[0], 409)
        self.player.begin(*self.tracks, 44100, 44100, 44100)
        self.assertEqual(self.call("/next")[0], 409)
        self.player.advance(66150)
        self.assertEqual(self.state()["position"], 1.5)
        self.assertEqual(self.state()["queue"][0]["title"], "880")
        self.assertEqual(len(json.loads(self.call("/library?q=44")[1])), 1)
        self.assertEqual(self.call("/next")[0], 202)
        self.assertTrue(self.skip.is_set())
        self.player.updated -= 15
        self.assertFalse(self.state()["live"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
    def test_stream(self):
        for track in self.tracks:
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            f"sine=frequency={track.title}:duration=3", str(track.path)], check=True)
        stop = threading.Event()
        sink = Mock()
        errors = []

        def run():
            try:
                broadcast(self.tracks, 8000, "/radio", "test", 128, .5,
                          lambda msg: None, stop, self.skip, self.player)
            except Exception as exc:
                errors.append(exc)

        with patch("src.streaming.direct.source", return_value=nullcontext(sink)):
            worker = threading.Thread(target=run, daemon=True)
            worker.start()
            seen = []
            progress = set()
            sent = False
            alternate = []
            alternate_listener = None
            try:
                deadline = time.monotonic()+12
                while time.monotonic() < deadline and worker.is_alive():
                    state = self.state()
                    if state["live"]:
                        if alternate_listener is None:
                            alternate_listener=self.player.quality_streams.subscribe(192)
                            block=alternate_listener.read(timeout=5)
                            if block:
                                alternate.append(block)
                            alternate_listener.close()
                        title = state["current"]["title"]
                        if len(seen) == 1:
                            progress.add(state["position"])
                        if not seen or seen[-1] != title:
                            seen.append(title)
                        if len(seen) == 2 and not state["fade"] and not sent:
                            self.assertEqual(self.call("/next")[0], 202)
                            sent = True
                        if len(seen) == 3:
                            break
                    time.sleep(.05)
            finally:
                stop.set()
                worker.join(5)
            self.assertFalse(worker.is_alive())
            self.assertFalse(errors, errors)
            self.assertTrue(alternate,"the real broadcast feeds the additional quality")
            self.assertTrue(alternate_listener.closed.is_set())
            self.assertTrue(sent)
            self.assertGreater(len(progress), 2)
            self.assertEqual(len(seen), 3)
            self.assertTrue(sink.sendall.called)
            self.assertEqual(len(json.loads(self.call("/history")[1])), 3)
