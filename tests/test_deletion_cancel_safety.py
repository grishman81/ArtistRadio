import pytest

from src.deletion_manager import DeletionManager
from src.studio_db import StudioDB
from src.track_usage import TrackUsage


@pytest.fixture
def deletion(tmp_path):
    root = tmp_path / "Music"
    root.mkdir()

    track = root / "test.mp3"
    track.write_bytes(b"original audio")

    db = StudioDB(root, tmp_path)
    usage = TrackUsage()
    manager = DeletionManager(root, db, usage)

    return track, db, usage, manager


def test_cancel_original_file(deletion):
    track, db, usage, manager = deletion

    manager.request(track, "track-1")

    assert not usage.available(track)
    assert manager.cancel(track)

    assert usage.available(track)
    assert db.pending_deletions() == []
    assert track.read_bytes() == b"original audio"


def test_cancel_while_playing(deletion):
    track, db, usage, manager = deletion

    with usage.acquire(track):
        result = manager.request(track, "track-1")

        assert result["active"] == 1
        assert manager.cancel(track)
        assert usage.count(track) == 1
        assert usage.available(track)

    assert usage.count(track) == 0
    assert track.exists()
    assert db.pending_deletions() == []


def test_cancel_missing_file_rejected(deletion):
    track, db, usage, manager = deletion

    manager.request(track, "track-1")
    track.unlink()

    assert not manager.cancel(track)
    assert not usage.available(track)
    assert len(db.pending_deletions()) == 1


def test_cancel_replaced_file_rejected(deletion):
    track, db, usage, manager = deletion

    manager.request(track, "track-1")

    track.unlink()
    track.write_bytes(b"replacement audio with different size")

    assert not manager.cancel(track)
    assert not usage.available(track)
    assert len(db.pending_deletions()) == 1

    assert track.read_bytes() == (
        b"replacement audio with different size"
    )


def test_cancel_modified_file_rejected(deletion):
    track, db, usage, manager = deletion

    manager.request(track, "track-1")

    track.write_bytes(b"modified original audio")

    assert not manager.cancel(track)
    assert not usage.available(track)
    assert len(db.pending_deletions()) == 1


def test_cancel_unknown_request(deletion):
    track, db, usage, manager = deletion

    assert not manager.cancel(track)
    assert usage.available(track)
    assert track.exists()


def test_cancel_twice(deletion):
    track, db, usage, manager = deletion

    manager.request(track, "track-1")

    assert manager.cancel(track)
    assert not manager.cancel(track)
    assert usage.available(track)
    assert track.exists()


def test_missing_file_recovery_after_rejected_cancel(deletion):
    track, db, usage, manager = deletion

    manager.request(track, "track-1")
    track.unlink()

    assert not manager.cancel(track)

    results = manager.process_and_finalize()

    assert len(results) == 1
    assert results[0]["status"] == "missing_reconciled"
    assert db.pending_deletions() == []
    assert not usage.available(track)
    assert not manager.cancel(track)
