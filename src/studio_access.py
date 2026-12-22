"""Local QR generation and opt-in per-user Windows password storage."""
from base64 import b64encode, b64decode
from src.studio_settings import profile, write_atomic


def qr_matrix(url):
    from reportlab.graphics.barcode import qrencoder
    code = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.M)
    code.addData(url)
    code.make()
    return code.modules


def secret_file():
    return profile() / "source.dpapi"


def save_password(value):
    import win32crypt
    if not value:
        raise ValueError("Empty password")
    blob = win32crypt.CryptProtectData(value.encode("utf-8"), "ArtistRadio Icecast",
                                      None, None, None, 1)
    write_atomic(secret_file(), b64encode(blob).decode("ascii"))


def load_password():
    if not secret_file().exists():
        return ""
    import win32crypt
    blob = b64decode(secret_file().read_bytes(), validate=True)
    _, value = win32crypt.CryptUnprotectData(blob, None, None, None, 1)
    return value.decode("utf-8")


def forget_password():
    secret_file().unlink(missing_ok=True)
