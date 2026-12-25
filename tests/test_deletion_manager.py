import os
import pytest

from src.studio_db import StudioDB
from src.track_usage import TrackUsage, TrackUnavailable
from src.deletion_manager import DeletionManager


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Windows required"
)


@pytest.fixture
def library(tmp_path):
    base = tmp_path.resolve()
    root = base / "Music"
    root.mkdir()

    path = root / "song.mp3"
    path.write_bytes(b"original audio")

    db = StudioDB(root, base)
    usage = TrackUsage()
    manager = DeletionManager(root, db, usage)

    return root, path, db, usage, manager


def test_wait_for_both_channels(library):
    root, path, db, usage, manager = library

    with usage.acquire(path):
        with usage.acquire(path):
            result = manager.request(path, "track1")

            assert result["active"] == 2
            assert manager.process_ready() == []
            assert path.exists()

        assert manager.process_ready() == []
        assert path.exists()

    result = manager.process_ready()

    assert result[0]["status"] == "deleted"
    assert not path.exists()
    assert not usage.available(path)


def test_cancel_before_release(library):
    root, path, db, usage, manager = library

    with usage.acquire(path):
        manager.request(path, "track1")

        assert manager.cancel(path)
        assert usage.available(path)

    assert manager.process_ready() == []
    assert db.pending_deletions() == []
    assert path.exists()


def test_restore_pending(library):
    root, path, db, usage, manager = library

    manager.request(path, "track1")

    restored_db = StudioDB(root, db.path.parent)
    restored_usage = TrackUsage()

    restored = DeletionManager(
        root, restored_db, restored_usage
    )

    assert not restored_usage.available(path)

    with pytest.raises(TrackUnavailable):
        with restored_usage.acquire(path):
            pytest.fail("Pending track was acquired")

    assert restored.process_ready()[0]["status"] == "deleted"
    assert not path.exists()


def test_busy_file_retry(library):
    root, path, db, usage, manager = library

    manager.request(path, "track1")

    with path.open("rb") as reader:
        result = manager.process_ready()

        assert result[0]["status"] == "retry"
        assert path.exists()
        assert reader.read() == b"original audio"

        assert db.pending_deletions()[0]["attempts"] == 1

    assert manager.process_ready()[0]["status"] == "deleted"
    assert not path.exists()


def test_replacement_is_preserved(library):
    root, path, db, usage, manager = library

    manager.request(path, "track1")

    replacement = root / "replacement.mp3"
    replacement.write_bytes(b"replacement audio")
    replacement.replace(path)

    result = manager.process_ready()

    assert result[0]["status"] == "blocked"
    assert path.read_bytes() == b"replacement audio"
    assert not usage.available(path)


def test_missing_file(library):
    root, path, db, usage, manager = library

    manager.request(path, "track1")
    path.unlink()

    result = manager.process_ready()

    assert result[0]["status"] == "missing"
    assert len(db.pending_deletions()) == 1


def test_duplicate_request(library):
    root, path, db, usage, manager = library

    assert manager.request(path, "track1")["added"]

    original = db.pending_deletions()

    assert not manager.request(path, "track1")["added"]
    assert db.pending_deletions() == original


def test_snapshot_active_count(library):
    root, path, db, usage, manager = library

    with usage.acquire(path):
        manager.request(path, "track1")

        assert manager.snapshot()[0]["active"] == 1

    assert manager.snapshot()[0]["active"] == 0


def test_other_track_unaffected(library):
    root, path, db, usage, manager = library

    other = root / "other.mp3"
    other.write_bytes(b"preserve audio")

    manager.request(path, "track1")

    with usage.acquire(other):
        assert manager.process_ready()[0]["status"] == "deleted"
        assert usage.count(other) == 1
        assert other.read_bytes() == b"preserve audio"

    assert not path.exists()
    assert other.exists()
    assert usage.available(other)