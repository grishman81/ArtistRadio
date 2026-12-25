import threading
from types import SimpleNamespace

import pytest

from src.mobile import Mobile, key
from src.studio_db import StudioDB


@pytest.fixture
def deletion_player(tmp_path):
    root = tmp_path / "Music"
    root.mkdir()

    tracks = []

    for name in ("first.mp3", "second.mp3"):
        path = root / name
        path.write_bytes(b"temporary audio")

        tracks.append(SimpleNamespace(
            path=path,
            artist="Test",
            title=path.stem,
            album="Album",
            year=2026,
            duration=180,
            track=1,
            disc=1,
            size=path.stat().st_size,
            modified=path.stat().st_mtime,
        ))

    db = StudioDB(root, tmp_path)

    player = Mobile(
        "127.0.0.1",
        root,
        {"Test": tracks},
        "Test",
        8000,
        "/radio",
        threading.Event(),
        web_port=0,
        database=db,
    )

    try:
        yield player, tracks, db
    finally:
        player.close()


def test_request_deletion(deletion_player):
    player, tracks, db = deletion_player
    uid = key(tracks[0])

    code, result = player.request_deletion(uid)

    assert code == 202
    assert result["added"]
    assert result["status"] == "pending"
    assert not player.track_available(uid)
    assert tracks[0].path.exists()
    assert len(db.pending_deletions()) == 1


def test_duplicate_deletion(deletion_player):
    player, tracks, db = deletion_player
    uid = key(tracks[0])

    assert player.request_deletion(uid)[0] == 202

    code, result = player.request_deletion(uid)

    assert code == 200
    assert not result["added"]
    assert len(db.pending_deletions()) == 1


def test_unknown_track(deletion_player):
    player, tracks, db = deletion_player

    assert player.request_deletion("unknown")[0] == 404
    assert player.cancel_deletion("unknown")[0] == 404
    assert player.deletion_status("unknown")[0] == 404
    assert db.pending_deletions() == []


def test_raw_path_rejected(deletion_player):
    player, tracks, db = deletion_player

    assert player.request_deletion(
        str(tracks[0].path)
    )[0] == 404

    assert player.request_deletion(
        "../../outside.mp3"
    )[0] == 404

    assert db.pending_deletions() == []
    assert tracks[0].path.exists()


def test_pending_list_sanitized(deletion_player):
    player, tracks, db = deletion_player
    uid = key(tracks[0])

    with player.track_usage.acquire(tracks[0].path):
        assert player.request_deletion(uid)[0] == 202

        code, result = player.pending_deletion_list()

        assert code == 200
        assert result["total"] == 1

        row = result["rows"][0]

        assert row["id"] == uid
        assert row["active"] == 1
        assert row["status"] == "waiting"

        for field in (
            "path", "inode", "device",
            "mtime_ns", "last_error",
        ):
            assert field not in row


def test_cancel_deletion(deletion_player):
    player, tracks, db = deletion_player
    uid = key(tracks[0])

    assert player.request_deletion(uid)[0] == 202
    assert player.cancel_deletion(uid)[0] == 200

    assert player.track_available(uid)
    assert db.pending_deletions() == []
    assert tracks[0].path.exists()

    assert player.cancel_deletion(uid)[0] == 409


def test_deletion_status_lifecycle(deletion_player):
    player, tracks, db = deletion_player
    uid = key(tracks[0])

    assert player.deletion_status(uid)[1]["status"] == "available"

    assert player.request_deletion(uid)[0] == 202

    assert player.deletion_status(uid)[1]["status"] == "pending"

    results = player.process_deletions()

    assert results[0]["status"] == "finalized"

    assert player.deletion_status(uid)[1]["status"] == "deleted"
    assert player.request_deletion(uid)[0] == 410
    assert player.cancel_deletion(uid)[0] == 410

    assert not tracks[0].path.exists()
    assert tracks[1].path.exists()


def test_missing_file_request(deletion_player):
    player, tracks, db = deletion_player
    uid = key(tracks[0])

    tracks[0].path.unlink()

    code, result = player.request_deletion(uid)

    assert code == 409
    assert result["error"] == "file_missing"
    assert db.pending_deletions() == []


def test_cancel_missing_file(deletion_player):
    player, tracks, db = deletion_player
    uid = key(tracks[0])

    assert player.request_deletion(uid)[0] == 202

    tracks[0].path.unlink()

    assert player.cancel_deletion(uid)[0] == 409
    assert len(db.pending_deletions()) == 1
    assert not player.track_available(uid)


def test_api_unavailable_without_manager(deletion_player):
    player, tracks, db = deletion_player
    uid = key(tracks[0])

    player.deletion_manager = None

    assert player.request_deletion(uid)[0] == 503
    assert player.cancel_deletion(uid)[0] == 503
    assert player.pending_deletion_list()[0] == 503
    assert player.deletion_status(uid)[0] == 503

    assert tracks[0].path.exists()
    assert db.pending_deletions() == []
