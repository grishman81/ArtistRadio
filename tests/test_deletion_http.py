import http.client
import json
import threading
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest

from src.mobile import Mobile, key
from src.studio_db import StudioDB


@pytest.fixture
def deletion_http(tmp_path):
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
        token="test-admin-token",
        roles={
            "admin": "test-admin-token",
            "friend": "test-friend-token",
            "guest": "test-guest-token",
        },
        mix_token="test-mix-token",
        database=db,
        deletion_api_testing=True,
    )

    def request(method, endpoint, role="admin", query=None,
                extra_headers=None):

        headers = {}

        if role is not None:
            headers["Authorization"] = (
                "Bearer test-" + role + "-token"
            )

        if extra_headers:
            headers.update(extra_headers)

        if query is not None:
            endpoint += "?" + urlencode(query, doseq=True)

        conn = http.client.HTTPConnection(
            "127.0.0.1",
            player.server.server_port,
            timeout=5,
        )

        try:
            conn.request(method, endpoint, headers=headers)

            response = conn.getresponse()
            body = response.read()

            return (
                response.status,
                json.loads(body) if body else None,
            )
        finally:
            conn.close()

    try:
        yield player, tracks, db, request
    finally:
        player.close()


def test_admin_deletion_lifecycle(deletion_http):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    assert request(
        "GET", "/api/deletion-status",
        query={"id": uid},
    )[1]["status"] == "available"

    code, body = request(
        "POST", "/api/delete-track",
        query={"id": uid},
    )

    assert code == 202
    assert body["added"]
    assert tracks[0].path.exists()

    code, body = request(
        "GET", "/api/pending-deletions"
    )

    assert code == 200
    assert body["total"] == 1
    assert body["rows"][0]["id"] == uid

    assert request(
        "POST", "/api/cancel-deletion",
        query={"id": uid},
    )[0] == 200

    assert request(
        "GET", "/api/pending-deletions"
    )[1]["total"] == 0

    assert tracks[0].path.exists()


@pytest.mark.parametrize(
    "role", ["friend", "guest", "mix", "fake", None]
)
def test_non_admin_access_denied(deletion_http, role):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    assert request(
        "POST", "/api/delete-track",
        role=role, query={"id": uid},
    )[0] == 403

    assert request(
        "POST", "/api/cancel-deletion",
        role=role, query={"id": uid},
    )[0] == 403

    assert request(
        "GET", "/api/pending-deletions",
        role=role,
    )[0] == 403

    assert request(
        "GET", "/api/deletion-status",
        role=role, query={"id": uid},
    )[0] == 403

    assert db.pending_deletions() == []
    assert tracks[0].path.exists()


def test_admin_mix_channel_rejected(deletion_http):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    query = {"id": uid, "channel": "mix"}

    assert request(
        "POST", "/api/delete-track",
        query=query,
    )[0] == 403

    assert request(
        "POST", "/api/cancel-deletion",
        query=query,
    )[0] == 403

    assert request(
        "GET", "/api/deletion-status",
        query=query,
    )[0] == 403

    assert request(
        "GET", "/api/pending-deletions",
        query={"channel": "mix"},
    )[0] == 403

    assert db.pending_deletions() == []


@pytest.mark.parametrize("query", [
    {},
    {"id": ""},
    {"id": ["first", "second"]},
    {"id": "x" * 129},
    {"path": "outside.mp3"},
    {"id": "unknown", "path": "outside.mp3"},
])
def test_invalid_parameters(deletion_http, query):
    player, tracks, db, request = deletion_http

    for endpoint in (
        "/api/delete-track",
        "/api/cancel-deletion",
    ):
        assert request(
            "POST", endpoint, query=query,
        )[0] == 400

    assert request(
        "GET", "/api/deletion-status",
        query=query,
    )[0] == 400

    assert db.pending_deletions() == []


def test_raw_path_cannot_delete(deletion_http):
    player, tracks, db, request = deletion_http

    for uid in (
        str(tracks[0].path),
        "../../outside.mp3",
    ):
        assert request(
            "POST", "/api/delete-track",
            query={"id": uid},
        )[0] in (400, 404)

    assert db.pending_deletions() == []
    assert tracks[0].path.exists()


def test_get_cannot_mutate(deletion_http):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    assert request(
        "GET", "/api/delete-track",
        query={"id": uid},
    )[0] == 404

    assert db.pending_deletions() == []

    assert request(
        "POST", "/api/delete-track",
        query={"id": uid},
    )[0] == 202

    assert request(
        "GET", "/api/cancel-deletion",
        query={"id": uid},
    )[0] == 404

    assert len(db.pending_deletions()) == 1


def test_pending_data_is_sanitized(deletion_http):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    assert request(
        "POST", "/api/delete-track",
        query={"id": uid},
    )[0] == 202

    db.record_deletion_error(
        player.track_usage.normalize(tracks[0].path),
        "Internal error: " + str(tracks[0].path),
    )

    code, body = request(
        "GET", "/api/pending-deletions"
    )

    assert code == 200
    assert body["rows"][0]["status"] == "attention"

    for field in (
        "path", "inode", "device",
        "mtime_ns", "last_error",
    ):
        assert field not in body["rows"][0]

    assert str(tracks[0].path) not in json.dumps(body)


def test_finalized_status_over_http(deletion_http):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    assert request(
        "POST", "/api/delete-track",
        query={"id": uid},
    )[0] == 202

    assert player.process_deletions()[0]["status"] == "finalized"

    code, body = request(
        "GET", "/api/deletion-status",
        query={"id": uid},
    )

    assert code == 200
    assert body["status"] == "deleted"

    assert request(
        "POST", "/api/delete-track",
        query={"id": uid},
    )[0] == 410

    assert request(
        "POST", "/api/cancel-deletion",
        query={"id": uid},
    )[0] == 410

    assert not tracks[0].path.exists()
    assert tracks[1].path.exists()



def create_session(player, role="admin", scope="main"):
    from src.mobile import SESSION_COOKIES, issue_session

    token = (
        player.mix_token
        if role == "mix"
        else player.roles[role]
    )

    value = issue_session(token, scope)

    return {
        "Cookie": SESSION_COOKIES[scope] + "=" + value,
        "X-ArtistRadio-Scope": scope,
    }


def test_deletion_cookie_admin_session(deletion_http):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    headers = create_session(player)

    assert request(
        "POST", "/api/delete-track",
        role=None,
        query={"id": uid},
        extra_headers=headers,
    )[0] == 202

    code, body = request(
        "GET", "/api/pending-deletions",
        role=None,
        extra_headers=headers,
    )

    assert code == 200
    assert body["total"] == 1

    assert request(
        "GET", "/api/deletion-status",
        role=None,
        query={"id": uid},
        extra_headers=headers,
    )[1]["status"] == "pending"

    assert request(
        "POST", "/api/cancel-deletion",
        role=None,
        query={"id": uid},
        extra_headers=headers,
    )[0] == 200

    assert db.pending_deletions() == []
    assert tracks[0].path.exists()


def test_deletion_cookie_without_scope(deletion_http):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    headers = create_session(player)
    headers.pop("X-ArtistRadio-Scope")

    assert request(
        "POST", "/api/delete-track",
        role=None,
        query={"id": uid},
        extra_headers=headers,
    )[0] == 403

    assert request(
        "GET", "/api/pending-deletions",
        role=None,
        extra_headers=headers,
    )[0] == 403

    assert db.pending_deletions() == []
    assert tracks[0].path.exists()


def test_deletion_csrf_cannot_cancel(deletion_http):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    assert player.request_deletion(uid)[0] == 202

    headers = create_session(player)
    headers.pop("X-ArtistRadio-Scope")

    headers["Origin"] = "https://untrusted.example"
    headers["Content-Type"] = (
        "application/x-www-form-urlencoded"
    )

    assert request(
        "POST", "/api/cancel-deletion",
        role=None,
        query={"id": uid},
        extra_headers=headers,
    )[0] == 403

    assert len(db.pending_deletions()) == 1
    assert not player.track_available(uid)


@pytest.mark.parametrize("role", ["friend", "guest", "mix"])
def test_deletion_cookie_non_admin(deletion_http, role):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    scope = "mix" if role == "mix" else "main"

    headers = create_session(
        player, role=role, scope=scope
    )

    for endpoint in (
        "/api/delete-track",
        "/api/cancel-deletion",
    ):
        assert request(
            "POST", endpoint,
            role=None,
            query={"id": uid},
            extra_headers=headers,
        )[0] == 403

    assert request(
        "GET", "/api/pending-deletions",
        role=None,
        extra_headers=headers,
    )[0] == 403

    assert request(
        "GET", "/api/deletion-status",
        role=None,
        query={"id": uid},
        extra_headers=headers,
    )[0] == 403

    assert db.pending_deletions() == []


def test_deletion_forged_cookie(deletion_http):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    headers = create_session(player)

    name, value = headers["Cookie"].split("=", 1)

    headers["Cookie"] = name + "=forged-session"

    assert request(
        "POST", "/api/delete-track",
        role=None,
        query={"id": uid},
        extra_headers=headers,
    )[0] == 403

    assert db.pending_deletions() == []


def test_deletion_wrong_session_scope(deletion_http):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    headers = create_session(player)
    headers["X-ArtistRadio-Scope"] = "mix"

    assert request(
        "POST", "/api/delete-track",
        role=None,
        query={"id": uid},
        extra_headers=headers,
    )[0] == 403

    assert db.pending_deletions() == []


def test_deletion_invalid_bearer_with_admin_cookie(deletion_http):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    headers = create_session(player)
    headers["Authorization"] = "Bearer invalid-token"

    assert request(
        "POST", "/api/delete-track",
        role=None,
        query={"id": uid},
        extra_headers=headers,
    )[0] == 403

    assert db.pending_deletions() == []


def test_deletion_scope_without_cookie(deletion_http):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    assert request(
        "POST", "/api/delete-track",
        role=None,
        query={"id": uid},
        extra_headers={
            "X-ArtistRadio-Scope": "main",
        },
    )[0] == 403

    assert db.pending_deletions() == []



def test_deletion_api_disabled_without_worker(deletion_http):
    player, tracks, db, request = deletion_http
    uid = key(tracks[0])

    player.deletion_api_testing = False

    assert player.deletion_worker is None
    assert not player.deletion_api_available()

    for endpoint in (
        "/api/delete-track",
        "/api/cancel-deletion",
    ):
        code, body = request(
            "POST", endpoint, query={"id": uid}
        )

        assert code == 503
        assert body["error"] == "deletion_disabled"

    assert request(
        "GET", "/api/pending-deletions"
    )[0] == 503

    assert request(
        "GET", "/api/deletion-status",
        query={"id": uid},
    )[0] == 503

    assert db.pending_deletions() == []
    assert tracks[0].path.exists()
    assert tracks[1].path.exists()


def test_disabled_api_still_checks_roles(deletion_http):
    player, tracks, db, request = deletion_http

    player.deletion_api_testing = False

    for role in ("friend", "guest", "mix", "fake", None):
        assert request(
            "POST", "/api/delete-track",
            role=role,
            query={"id": key(tracks[0])},
        )[0] == 403

        assert request(
            "GET", "/api/pending-deletions",
            role=role,
        )[0] == 403

    assert db.pending_deletions() == []


def test_running_worker_enables_api(deletion_http):
    from src.deletion_worker import DeletionWorker

    player, tracks, db, request = deletion_http

    player.deletion_api_testing = False

    worker = DeletionWorker(
        player.process_deletions,
        interval=60,
    )

    player.deletion_worker = worker

    try:
        assert not player.deletion_api_available()

        worker.start()

        assert player.deletion_api_available()

        uid = key(tracks[0])

        assert request(
            "POST", "/api/delete-track",
            query={"id": uid},
        )[0] == 202

        assert request(
            "GET", "/api/pending-deletions"
        )[1]["total"] == 1

        assert request(
            "POST", "/api/cancel-deletion",
            query={"id": uid},
        )[0] == 200

        assert tracks[0].path.exists()

        assert worker.close()

        assert not player.deletion_api_available()

        assert request(
            "GET", "/api/pending-deletions"
        )[0] == 503

    finally:
        worker.close()
