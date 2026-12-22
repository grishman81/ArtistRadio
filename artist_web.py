"""Private LAN player for ArtistRadio. Run beside the CLI from the project root."""
import argparse
import json
import secrets
import sqlite3
import tempfile
import threading
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from src import config

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "radio_state.json"
DB = config.DATABASE_FOLDER / "library.db"
TOKEN = secrets.token_urlsafe(16)
LOCK = threading.Lock()
COLUMNS = """SELECT t.id, t.title, a.name artist, b.title album, t.duration
             FROM tracks t JOIN albums b ON b.id=t.album_id
             JOIN artists a ON a.id=b.artist_id """


def read_json(path):
    for attempt in range(4):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            if attempt == 3:
                raise
            time.sleep(.025)


def lookup(db, path):
    if path:
        row = db.execute(COLUMNS + "WHERE t.path=?", (path,)).fetchone()
        return dict(row) if row else dict(title=Path(path).stem, artist="", album="")


def status(db):
    state = read_json(STATE)
    queue = list(state.get("queue") or [])
    upcoming = state.get("next_track")
    if upcoming and upcoming != state.get("track") and upcoming not in queue[:1]:
        queue.insert(0, upcoming)
    return dict(station=state.get("station"), current=lookup(db, state.get("track")),
                live=bool(state.get("running") and time.time()-STATE.stat().st_mtime < 10),
                position=state.get("position", 0), fade=state.get("crossfade_running"),
                queue=[lookup(db, p) for p in queue[:50] if p],
                stream=f":{config.ICECAST_PORT}/{config.ICECAST_MOUNT.lstrip('/')}")


def cover(db, number):
    row = db.execute("SELECT path FROM tracks WHERE id=?", (number,)).fetchone()
    if not row:
        return
    root = Path(config.MUSIC_ROOT).resolve()
    track = Path(row[0]).resolve()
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


def skip():
    # Keep the CLI's command format. Do not truncate a file the engine may be reading.
    with LOCK:
        stamp = STATE.stat().st_mtime_ns
        state = read_json(STATE)
        if (state.get("command") or not state.get("running") or state.get("crossfade_running")
                or time.time()-stamp/1e9 > 10):
            return False
        state["command"] = "next"
        with tempfile.NamedTemporaryFile(dir=STATE.parent, delete=False) as tmp:
            path = Path(tmp.name)
            tmp.write(json.dumps(state, ensure_ascii=False).encode())
        try:
            if stamp != STATE.stat().st_mtime_ns:
                return False
            path.replace(STATE)
            return True
        finally:
            path.unlink(missing_ok=True)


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
                                      ("Bearer " + TOKEN).encode())

    def do_POST(self):
        if not self.authorized() or self.path != "/next":
            return self.send(403)
        try:
            self.send(202 if skip() else 409)
        except (OSError, ValueError):
            self.send(503)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            return self.send(200, (ROOT / "artist_web.html").read_bytes(), "text/html; charset=utf-8")
        if not self.authorized():
            return self.send(403)
        query = parse_qs(url.query)
        try:
            db_file = DB.resolve()
            with closing(sqlite3.connect(db_file.as_uri()+"?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                db.create_function("lower", 1, lambda s: (s or "").casefold())
                if url.path == "/status":
                    result = status(db)
                elif url.path == "/history":
                    file = ROOT / "radio_history.json"
                    items = read_json(file) if file.exists() else []
                    result = [lookup(db, item["path"]) for item in reversed(items[-40:])]
                elif url.path == "/library":
                    term = query.get("q", [""])[0][:100]
                    rows = db.execute(COLUMNS + """
                        WHERE instr(lower(a.name || ' ' || b.title || ' ' || t.title),lower(?))
                        ORDER BY a.name,b.title,t.track LIMIT 100""", (term,))
                    result = list(map(dict, rows))
                elif url.path == "/cover":
                    data = cover(db, int(query.get("id", ["0"])[0])) or b""
                    if data.startswith(b"\xff\xd8"):
                        return self.send(200, data, "image/jpeg")
                    if data.startswith(b"\x89PNG"):
                        return self.send(200, data, "image/png")
                    return self.send(404)
                else:
                    return self.send(404)
                self.send(200, json.dumps(result).encode())
        except (OSError, ValueError, sqlite3.Error):
            self.send(503)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    with ThreadingHTTPServer((args.host, args.port), Handler) as server:
        print(f"ArtistRadio   http://{args.host}:{args.port}/#{TOKEN}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
