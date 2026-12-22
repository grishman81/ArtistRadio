from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from src.mobile import Mobile
from src.studio_settings import player_token, read_settings, save_settings


class StudioSettingsTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        mock = patch("src.studio_settings.profile", return_value=self.root)
        mock.start()
        self.addCleanup(mock.stop)

    def test_round_trip(self):
        values = ["D:/Музыка", "Артист", "8050", "/custom.mp3", "never-write",
                  "192", "3.5"]
        save_settings(values, " 192.168.1.138 ")
        self.assertEqual(read_settings(), dict(folder="D:/Музыка", artist="Артист",
                         port="8050", mount="/custom.mp3", bitrate="192", fade="3.5",
                         host="192.168.1.138"))
        self.assertNotIn("never-write", (self.root / "settings.json").read_text("utf-8"))
        values[1] = ""
        save_settings(values, "", "Артист")
        self.assertEqual(read_settings()["artist"], "Артист")

    def test_station_mode_saved(self):
        values=["D:/Share/Music","Foreign / Hits","8000","/radio","secret","320","5"]
        save_settings(values,"127.0.0.1",station_mode="2")
        self.assertEqual(read_settings()["station_mode"],"2")
        self.assertEqual(read_settings()["artist"],"Foreign / Hits")
        self.assertNotIn("secret",(self.root/"settings.json").read_text("utf-8"))

    def test_recovery(self):
        self.assertEqual(read_settings(), {})
        (self.root / "settings.json").write_text("{")
        self.assertEqual(read_settings(), {})
        (self.root / "player.key").write_text("bad")
        with self.assertRaises(ValueError):
            player_token()
        key = player_token(rotate=True)
        self.assertEqual(player_token(), key)

    def test_link_after_restart_and_rotation(self):
        def start(port):
            return Mobile("127.0.0.1", self.root, {}, "Demo", 8000, "/radio",
                          Event(), web_port=port, token=player_token())

        def status(token):
            client = HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                client.request("GET", "/status", headers={"Authorization": "Bearer "+token})
                response = client.getresponse()
                response.read()
                return response.status
            finally:
                client.close()

        first = start(0)
        port = first.server.server_port
        first.close()
        second = start(port)
        try:
            self.assertEqual(first.url, second.url)
            self.assertEqual(status(first.token), 200)
        finally:
            second.close()
        player_token(rotate=True)
        third = start(port)
        try:
            self.assertNotEqual(first.url, third.url)
            self.assertEqual(status(first.token), 403)
            self.assertEqual(status(third.token), 200)
        finally:
            third.close()
