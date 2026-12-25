import sqlite3

import pytest

from src.studio_db import StudioDB
from src.track_usage import TrackUsage
from src.deletion_manager import DeletionManager


@pytest.fixture
def library(tmp_path):
    base = tmp_path.resolve()
    root = base / "Music"
    root.mkdir()

    path = root / "song.mp3"
    path.write_bytes(b"temporary audio")

    db = StudioDB(root, base)
    usage = TrackUsage()
    manager = DeletionManager(root, db, usage)

    db.put("favorites", ["keep", "remove"])
    db.put("queue", ["remove", "keep", "remove"])

    with db.open() as conn, conn:
        conn.execute(
            "INSERT INTO songs VALUES (?, ?, ?, ?)",
            (str(path), 15, 0, "{}")
        )

    manager.request(path, "remove")

    return root, path, db, usage


def song_count(db):
    with db.open() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM songs"
        ).fetchone()[0]


def test_finalize_existing_file(library):
    root, path, db, usage = library

    with pytest.raises(ValueError):
        db.finalize_deletion(path, "remove")

    assert path.exists()
    assert song_count(db) == 1
    assert len(db.pending_deletions()) == 1


def test_finalize_missing_file(library):
    root, path, db, usage = library

    path.unlink()

    assert db.finalize_deletion(path, "remove")
    assert db.get("favorites") == ["keep"]
    assert db.get("queue") == ["keep"]
    assert song_count(db) == 0
    assert db.pending_deletions() == []
    assert not usage.available(path)


def test_wrong_track_id(library):
    root, path, db, usage = library

    path.unlink()

    assert not db.finalize_deletion(path, "wrong-id")
    assert song_count(db) == 1
    assert len(db.pending_deletions()) == 1


def test_finalize_twice(library):
    root, path, db, usage = library

    path.unlink()

    assert db.finalize_deletion(path, "remove")
    assert not db.finalize_deletion(path, "remove")


def test_transaction_rollback(library):
    root, path, db, usage = library

    path.unlink()

    with db.open() as conn, conn:
        conn.execute("""
            CREATE TRIGGER fail_queue_update
            BEFORE UPDATE ON state
            WHEN OLD.name = 'queue'
            BEGIN
                SELECT RAISE(ABORT, 'Simulated failure');
            END
        """)

    with pytest.raises(sqlite3.Error):
        db.finalize_deletion(path, "remove")

    assert song_count(db) == 1
    assert db.get("favorites") == ["keep", "remove"]
    assert db.get("queue") == ["remove", "keep", "remove"]
    assert len(db.pending_deletions()) == 1

    with db.open() as conn, conn:
        conn.execute("DROP TRIGGER fail_queue_update")

    assert db.finalize_deletion(path, "remove")
    assert song_count(db) == 0
    assert db.pending_deletions() == []


def test_unavailable_directory(library):
    root, path, db, usage = library

    moved = root.with_name("MusicUnavailable")
    root.rename(moved)

    try:
        with pytest.raises(ValueError):
            db.finalize_deletion(path, "remove")

        assert song_count(db) == 1
        assert len(db.pending_deletions()) == 1

    finally:
        moved.rename(root)

    assert path.exists()