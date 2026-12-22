"""Optional LAN controls for the active Studio broadcast."""
import hashlib
import ipaddress
import json
import secrets
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from src.mobile_page import PAGE


def key(track):
    return hashlib.sha256(str(track.path).encode()).hexdigest()[:24]


def info(track):
    return dict(id=key(track), artist=track.artist, album=track.album,
                title=track.title or track.path.stem, duration=track.duration)


class Mobile:
    def __init__(self, host, root, artists, artist, port, mount, skip, web_port=8788, *, token=None):
        address = ipaddress.IPv4Address(host)
        if not address.is_private or address.is_unspecified or address.is_multicast:
            raise ValueError("Укажи локальный IPv4 компьютера")
        self.root, self.skip = root, skip
        self.lock = threading.Lock()
        self.token = token or secrets.token_urlsafe(18)
        self.tracks = {key(t): t for group in artists.values() for t in group}
        self.history = deque(maxlen=40)
        self.updated = None
        self.closed = False
        self.state = dict(station=artist+" Radio", stream=f":{int(port)}{mount}",
                          current=None, queue=[], position=0, fade=False)
        self.server = ThreadingHTTPServer((host, web_port), Handler)
        self.server.player = self
        self.url = f"http://{host}:{self.server.server_port}/#{self.token}"
        threading.Thread(target=self.server.serve_forever, args=(.1,), daemon=True).start()

    def begin(self, track, upcoming, tail, head, rate):
        with self.lock:
            self.rate = rate
            self.frames = -max(0, tail-head)
            self.fade_end = min(tail, head)
            self.state.update(current=info(track), queue=[info(upcoming)], position=0,
                              fade=bool(self.fade_end))
            self.history.appendleft(self.state["current"])
            self.updated = time.monotonic()

    def advance(self, frames):
        with self.lock:
            self.frames += frames
            self.state.update(position=max(0, self.frames)/self.rate,
                              fade=self.frames < self.fade_end)
            self.updated = time.monotonic()

    def live(self):
        return not self.closed and self.updated is not None and time.monotonic()-self.updated < 10

    def close(self):
        with self.lock:
            self.closed = True
        self.server.shutdown()
        self.server.server_close()


def cover(player, number):
    entry = player.tracks.get(number)
    if entry is None:
        return
    root = player.root.resolve()
    track = entry.path.resolve()
    if not track.is_relative_to(root):
        return
    for name in ("cover.jpg", "folder.jpg", "front.jpg", "cover.png", "folder.png"):
        image = (track.parent / name).resolve()
        if image.is_relative_to(root) and image.is_file() and image.stat().st_size <= 12000000:
            return image.read_bytes()
    try:
        import mutagen
        audio = mutagen.File(track)
        pictures = getattr(audio, "pictures", [])
        if pictures:
            return pictures[0].data
        tags = audio.tags
        if hasattr(tags, "getall") and tags.getall("APIC"):
            return tags.getall("APIC")[0].data
        if tags and tags.get("covr"):
            return bytes(tags["covr"][0])
    except (ImportError, OSError, AttributeError, ValueError):
        return
    except mutagen.MutagenError:
        return


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, data=b"", mime="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def authorized(self):
        return secrets.compare_digest(self.headers.get("Authorization", "").encode(),
                                      ("Bearer " + self.server.player.token).encode())

    def do_POST(self):
        if not self.authorized() or self.path != "/next":
            return self.send(403)
        p = self.server.player
        with p.lock:
            allowed = p.live() and not p.state["fade"] and not p.skip.is_set()
            if allowed:
                p.skip.set()
        self.send(202 if allowed else 409)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            return self.send(200, PAGE.encode(), "text/html; charset=utf-8")
        if not self.authorized():
            return self.send(403)
        p = self.server.player
        query = parse_qs(url.query)
        if url.path == "/status":
            with p.lock:
                result = dict(p.state, live=p.live())
        elif url.path == "/history":
            with p.lock:
                result = list(p.history)
        elif url.path == "/library":
            term = query.get("q", [""])[0][:100].casefold()
            result = []
            for t in p.tracks.values():
                if term in f"{t.artist} {t.album} {t.title}".casefold():
                    result.append(info(t))
                    if len(result) == 100:
                        break
        elif url.path == "/cover":
            try:
                data = cover(p, query.get("id", [""])[0]) or b""
            except OSError:
                data = b""
            if data.startswith(b"\xff\xd8"):
                return self.send(200, data, "image/jpeg")
            if data.startswith(b"\x89PNG"):
                return self.send(200, data, "image/png")
            return self.send(404)
        else:
            return self.send(404)
        self.send(200, json.dumps(result).encode())
