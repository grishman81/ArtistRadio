import pytest

from src.studio_db import StudioDB


@pytest.fixture
def storage(tmp_path):
    root = tmp_path / "Music"
    root.mkdir()

    path = root / "song.mp3"
    path.write_bytes(b"test audio")

    st = path.stat()
    identity = {
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
        "device": st.st_dev,
        "inode": st.st_ino,
    }

    db = StudioDB(root, tmp_path)
    return db, root, path, identity


def test_save_pending(storage):
    db, root, path, identity = storage

    assert db.add_pending_deletion(path, "track1", identity)

    rows = db.pending_deletions()

    assert len(rows) == 1
    assert rows[0]["path"] == str(path)
    assert rows[0]["track_id"] == "track1"
    assert rows[0]["attempts"] == 0
    assert rows[0]["last_error"] == ""

    for name, value in identity.items():
        assert rows[0][name] == value

    assert path.exists()


def test_restore_after_restart(storage):
    db, root, path, identity = storage

    db.add_pending_deletion(path, "track1", identity)

    restored = StudioDB(root, db.path.parent)

    assert restored.pending_deletions() == db.pending_deletions()


def test_duplicate_preserves_identity(storage):
    db, root, path, identity = storage

    assert db.add_pending_deletion(path, "track1", identity)

    original = db.pending_deletions()

    changed = dict(identity, size=999999)

    assert not db.add_pending_deletion(path, "track2", changed)
    assert db.pending_deletions() == original


def test_cancel_pending(storage):
    db, root, path, identity = storage

    db.add_pending_deletion(path, "track1", identity)

    assert db.cancel_pending_deletion(path)
    assert not db.cancel_pending_deletion(path)
    assert db.pending_deletions() == []
    assert path.exists()

    restored = StudioDB(root, db.path.parent)
    assert restored.pending_deletions() == []


def test_error_tracking(storage):
    db, root, path, identity = storage

    db.add_pending_deletion(path, "track1", identity)

    db.record_deletion_error(path, "Sharing violation")
    db.record_deletion_error(path, "File is still busy")

    restored = StudioDB(root, db.path.parent)
    row = restored.pending_deletions()[0]

    assert row["attempts"] == 2
    assert row["last_error"] == "File is still busy"
    assert path.exists()


def test_existing_state_preserved(storage):
    db, root, path, identity = storage

    db.put("favorites", ["track1", "track2"])
    db.put("queue", ["track2", "track3"])

    db.add_pending_deletion(path, "track1", identity)

    restored = StudioDB(root, db.path.parent)

    assert restored.get("favorites") == ["track1", "track2"]
    assert restored.get("queue") == ["track2", "track3"]
    assert len(restored.pending_deletions()) == 1


def test_library_isolation(storage):
    db, root, path, identity = storage

    db.add_pending_deletion(path, "track1", identity)

    other = root.parent / "OtherMusic"
    other.mkdir()

    second = StudioDB(other, db.path.parent)

    assert second.pending_deletions() == []
    assert len(db.pending_deletions()) == 1