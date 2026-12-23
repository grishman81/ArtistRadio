"""Install metadata and signed, expiring browser sessions for the web player."""
import hashlib
import hmac
import json
import re
import secrets
import time
from functools import lru_cache
from io import BytesIO

SESSION_AGE = 90 * 24 * 60 * 60
SESSION_COOKIES = {"main": "arMainSession", "mix": "arMixSession"}
MANIFEST = json.dumps({
    "id": "/", "name": "ArtistRadio", "short_name": "ArtistRadio",
    "start_url": "/", "scope": "/", "display": "standalone",
    "background_color": "#100b12", "theme_color": "#211723",
    "icons": [{"src": f"/icon-{size}.png", "sizes": f"{size}x{size}",
               "type": "image/png", "purpose": "any"} for size in (192, 512)],
}, ensure_ascii=False).encode()


def issue_session(token, scope, now=None):
    expires = int(time.time() if now is None else now) + SESSION_AGE
    payload = f"v1.{expires}.{secrets.token_hex(16)}"
    signature = hmac.new(token.encode(), f"ArtistRadio:{scope}:{payload}".encode(),
                         hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def session_valid(value, token, scope, now=None):
    if not re.fullmatch(r"v1\.[0-9]{1,12}\.[a-f0-9]{32}\.[a-f0-9]{64}", value):
        return False
    version, expires, nonce, signature = value.split(".")
    current = int(time.time() if now is None else now)
    if not current < int(expires) <= current + SESSION_AGE:
        return False
    expected = hmac.new(token.encode(), f"ArtistRadio:{scope}:{version}.{expires}.{nonce}".encode(),
                        hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature, expected)


@lru_cache(maxsize=3)
def icon_png(size):
    """Opaque square icon; iOS applies its own corner mask."""
    from PIL import Image, ImageDraw

    dim = size * 2
    im = Image.new("RGB", (dim, dim))
    pixels = im.load()
    for y in range(dim):
        for x in range(dim):
            glow = max(0, 1 - ((x / dim - .25)**2 + (y / dim - .18)**2)**.5)
            pixels[x, y] = (int(25 + 61*glow), int(16 + 17*glow), int(29 + 37*glow))
    draw = ImageDraw.Draw(im)
    for i, height in enumerate((.20, .37, .57, .33, .45, .22)):
        center = (.275 + i * .09) * dim
        radius = dim * .027
        draw.rounded_rectangle((center-radius, dim*(.5-height/2), center+radius,
                                dim*(.5+height/2)), radius=radius, fill=(255, 143, 125))
    out = BytesIO()
    im.resize((size, size), Image.Resampling.LANCZOS).save(out, "PNG")
    return out.getvalue()
