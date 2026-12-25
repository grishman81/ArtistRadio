"""One local SQLite catalog per music root. Never store credentials here."""
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from src.config import SUPPORTED_FORMATS
from src.library.models import Track
from src.studio_settings import profile


def fail(exc):
    raise exc


class StudioDB:
    def __init__(self, root, directory=None):
        self.root = Path(root).resolve()
        name = hashlib.sha256(os.path.normcase(str(self.root)).encode()).hexdigest()[:24]
        base = directory or profile() / "catalogs"
        base.mkdir(parents=True, exist_ok=True)
        self.path = base / (name + ".sqlite3")
        with self.open() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS songs(
                    path TEXT PRIMARY KEY, size INTEGER, stamp INTEGER, meta TEXT);
                CREATE TABLE IF NOT EXISTS state(name TEXT PRIMARY KEY, data TEXT);
                CREATE TABLE IF NOT EXISTS pictures(
                    id TEXT PRIMARY KEY, stamp TEXT, data BLOB);
                CREATE TABLE IF NOT EXISTS pending_deletions(
                    path TEXT PRIMARY KEY,
                    track_id TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    mtime_ns INTEGER NOT NULL,
                    device INTEGER NOT NULL,
                    inode INTEGER NOT NULL,
                    requested_at REAL NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT NOT NULL DEFAULT '');
            """)

    def open(self):
        return closing(sqlite3.connect(self.path, timeout=3))

    def get(self, name):
        with self.open() as db:
            row = db.execute("SELECT data FROM state WHERE name=?", (name,)).fetchone()
        return json.loads(row[0]) if row else []

    def put(self, name, ids):
        with self.open() as db, db:
            db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", (name,json.dumps(list(ids))))

    def add_pending_deletion(self, path, track_id, identity):
        import time

        with self.open() as db, db:
            cursor = db.execute("""
                INSERT INTO pending_deletions(
                    path, track_id, size, mtime_ns,
                    device, inode, requested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(path) DO NOTHING
            """, (
                str(path), track_id,
                identity["size"], identity["mtime_ns"],
                identity["device"], identity["inode"],
                time.time()
            ))
            return cursor.rowcount == 1

    def pending_deletions(self):
        with self.open() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("""
                SELECT * FROM pending_deletions
                ORDER BY requested_at
            """).fetchall()
            return [dict(row) for row in rows]

    def cancel_pending_deletion(self, path):
        with self.open() as db, db:
            cursor = db.execute(
                "DELETE FROM pending_deletions WHERE path=?",
                (str(path),)
            )
            return cursor.rowcount == 1

    def record_deletion_error(self, path, error):
        with self.open() as db, db:
            db.execute("""
                UPDATE pending_deletions
                SET attempts=attempts+1, last_error=?
                WHERE path=?
            """, (str(error)[:500], str(path)))


    def finalize_deletion(self, path, track_id):
        normalized = os.path.normcase(
            os.path.abspath(os.fspath(path))
        )

        with self.open() as db, db:
            db.execute("BEGIN IMMEDIATE")

            pending = db.execute(
                "SELECT track_id FROM pending_deletions WHERE path=?",
                (normalized,)
            ).fetchone()

            if pending is None or pending[0] != track_id:
                return False

            try:
                os.lstat(normalized)
            except FileNotFoundError:
                if not Path(normalized).parent.is_dir():
                    raise ValueError("Parent directory unavailable")
            else:
                raise ValueError("File still exists")

            paths = [
                row[0]
                for row in db.execute("SELECT path FROM songs")
                if os.path.normcase(
                    os.path.abspath(row[0])
                ) == normalized
            ]

            db.executemany(
                "DELETE FROM songs WHERE path=?",
                ((item,) for item in paths)
            )

            for name in ("favorites", "queue"):
                row = db.execute(
                    "SELECT data FROM state WHERE name=?",
                    (name,)
                ).fetchone()

                if row is not None:
                    ids = json.loads(row[0])

                    updated = [
                        uid for uid in ids
                        if uid != track_id
                    ]

                    db.execute(
                        "UPDATE state SET data=? WHERE name=?",
                        (json.dumps(updated), name)
                    )

            db.execute(
                "DELETE FROM pending_deletions WHERE path=?",
                (normalized,)
            )

            return True

    def picture(self, uid, stamp, producer):
        with self.open() as db:
            hit = db.execute("SELECT data FROM pictures WHERE id=? AND stamp=?", (uid,stamp)).fetchone()
        if hit:
            return hit[0]
        data = producer()
        if data and len(data) <= 3000000:
            with self.open() as db, db:
                db.execute("INSERT OR REPLACE INTO pictures VALUES(?,?,?)",(uid,stamp,data))
                db.execute("""DELETE FROM pictures WHERE rowid IN
                           (SELECT rowid FROM pictures ORDER BY rowid DESC LIMIT -1 OFFSET 512)""")
        return data

    def load(self, stop=None):
        artists = {}
        with self.open() as db:
            for path, size, stamp, meta in db.execute("SELECT * FROM songs ORDER BY path"):
                if stop and stop.is_set():
                    return {}
                t = Track(path=Path(path), size=size, modified=stamp/1e9, **json.loads(meta))
                artists.setdefault(t.artist, []).append(t)
        return artists

    def scan(self, reader, stop, notify):
        if not self.root.is_dir():
            raise ValueError("Папка музыки недоступна")
        with self.open() as db:
            previous = {p:(size,stamp) for p,size,stamp in
                        db.execute("SELECT path,size,stamp FROM songs")}
            changes = []
            count = errors = 0
            for folder, dirs, names in os.walk(self.root, onerror=fail):
                for name in names:
                    if stop.is_set():
                        return {}
                    path = Path(folder) / name
                    if path.suffix.lower() not in SUPPORTED_FORMATS:
                        continue
                    st = path.stat()
                    sig = (st.st_size, st.st_mtime_ns)
                    old = previous.pop(str(path), None)
                    if old != sig:
                        try:
                            t = reader.read(path)
                            parts = path.relative_to(self.root).parts
                            t.artist = t.artist.strip() or (parts[0] if len(parts)>1 else "Без исполнителя")
                            fields = ("artist","album","album_tag","title","track","disc","duration","year","genre",
                                      "format","bitrate","sample_rate")
                            meta = json.dumps({k:getattr(t,k) for k in fields},ensure_ascii=False)
                        except Exception:
                            errors += 1
                            if old is None:
                                continue
                        else:
                            changes.append((str(path), *sig, meta))
                    count += 1
                    if count % 500 == 0:
                        notify(f"Проверено: {count} • Новых и изменённых: {len(changes)}")
            if stop.is_set():
                return {}
            if not count or not self.root.is_dir():
                raise ValueError("Нет доступных треков. Предыдущий каталог сохранён.")
            with db:
                db.executemany("DELETE FROM songs WHERE path=?", ((p,) for p in previous))
                db.executemany("INSERT OR REPLACE INTO songs VALUES(?,?,?,?)",changes)
                if stop.is_set():
                    db.rollback()
                    return {}
        self.summary = f"Обновлено: {len(changes)} • Удалено: {len(previous)} • Ошибок: {errors}"
        return self.load(stop)
