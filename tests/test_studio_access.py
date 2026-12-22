import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from src.studio_access import qr_matrix, save_password, load_password, forget_password, secret_file


class AccessTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        directory = patch("src.studio_access.profile", return_value=Path(tmp.name))
        directory.start()
        self.addCleanup(directory.stop)

    def test_qr(self):
        link = "http://192.168.1.138:8788/#" + "Sample_9" * 4
        matrix = qr_matrix(link)
        self.assertTrue(all(len(row) == len(matrix) for row in matrix))
        self.assertNotEqual(matrix, qr_matrix(link[:-1]+"0"))

    def test_opt_in_and_delete(self):
        api = Mock()
        api.CryptProtectData.return_value = b"protected"
        api.CryptUnprotectData.return_value = ("ArtistRadio", b"sample")
        with patch.dict(sys.modules, win32crypt=api):
            self.assertEqual(load_password(), "")
            self.assertFalse(secret_file().exists())
            save_password("sample")
            api.CryptProtectData.assert_called_once_with(b"sample", "ArtistRadio Icecast",
                                                        None, None, None, 1)
            self.assertNotIn(b"sample", secret_file().read_bytes())
            self.assertEqual(load_password(), "sample")
            forget_password()
            self.assertEqual(load_password(), "")

    @unittest.skipUnless(sys.platform == "win32", "Windows DPAPI")
    def test_windows(self):
        save_password("Test password 123")
        self.assertEqual(load_password(), "Test password 123")
        forget_password()
        self.assertFalse(secret_file().exists())
