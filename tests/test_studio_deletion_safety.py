import ast
from pathlib import Path
from types import SimpleNamespace

from src.studio import Studio


def test_existing_mobile_reused_during_main():
    mobile = object()

    studio = SimpleNamespace(
        mobile=mobile,
        main_active=True,
    )

    result = Studio.ensure_mobile(
        studio, "Test", 8000, "/radio"
    )

    assert result is mobile


def test_mobile_creation_blocked_during_unprotected_main():
    studio = SimpleNamespace(
        mobile=None,
        main_active=True,
    )

    result = Studio.ensure_mobile(
        studio, "Test", 8000, "/radio"
    )

    assert result is None


def test_idle_studio_can_check_mobile_configuration():
    studio = SimpleNamespace(
        mobile=None,
        main_active=False,
        host=SimpleNamespace(get=lambda: ""),
    )

    result = Studio.ensure_mobile(
        studio, "Test", 8000, "/radio"
    )

    assert result is None


def test_main_captures_mobile_before_launch():
    source = Path("src/studio.py").read_text(
        encoding="utf-8"
    )

    tree = ast.parse(source)

    start = next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
        and node.name == "start"
    )

    captures = [
        node for node in ast.walk(start)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(t, ast.Name) and t.id == "mobile"
            for t in node.targets
        )
        and ast.unparse(node.value) == "self.mobile"
    ]

    broadcasts = [
        node for node in ast.walk(start)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "broadcast"
    ]

    assert len(captures) == 1
    assert len(broadcasts) == 1

    call = broadcasts[0]

    assert captures[0].lineno < call.lineno

    args = [ast.unparse(arg) for arg in call.args]

    assert "mobile" in args
    assert "self.mobile" not in args



def test_studio_enables_deletion_worker():
    source = Path("src/studio.py").read_text(
        encoding="utf-8"
    )

    tree = ast.parse(source)

    method = next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
        and node.name == "ensure_mobile"
    )

    calls = [
        node for node in ast.walk(method)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "Mobile"
    ]

    assert len(calls) == 1

    options = {
        item.arg: item.value
        for item in calls[0].keywords
    }

    assert ast.literal_eval(
        options["deletion_interval"]
    ) == 2.0

    assert "deletion_api_testing" not in options


def test_studio_worker_starts_with_real_mobile(tmp_path):
    from threading import Event
    from unittest.mock import patch
    from types import SimpleNamespace

    from src.mobile import Mobile
    from src.library.models import Track
    from tests.test_deletion_http import StudioDB

    root = tmp_path / "Music"
    root.mkdir()

    audio = root / "test.mp3"
    audio.write_bytes(b"temporary integration test")

    track = Track(
        path=audio,
        artist="Test",
        title="Test",
        duration=180,
    )

    db = StudioDB(root, tmp_path)

    studio = SimpleNamespace(
        mobile=None,
        main_active=False,
        host=SimpleNamespace(
            get=lambda: "127.0.0.1"
        ),
        roles={"admin": "admin"},
        root=root,
        artists={"Test": [track]},
        skip=Event(),
        database=db,
        monitor=SimpleNamespace(
            seek_control=None
        ),
        update_link=lambda: None,
    )

    def create_mobile(*args, **kwargs):
        kwargs["web_port"] = 0
        return Mobile(*args, **kwargs)

    try:
        with patch(
            "src.studio.Mobile",
            side_effect=create_mobile,
        ), patch(
            "src.studio.player_token",
            side_effect=lambda role: "test-" + role,
        ):
            player = Studio.ensure_mobile(
                studio, "Test", 8000, "/radio"
            )

        assert player is studio.mobile
        assert player.deletion_worker.running
        assert player.deletion_worker.interval == 2.0
        assert player.deletion_api_available()
        assert not player.deletion_api_testing
        assert db.pending_deletions() == []
        assert audio.exists()

    finally:
        if studio.mobile is not None:
            studio.mobile.close()

    assert not player.deletion_worker.running
    assert audio.exists()


def test_invalid_worker_interval_rejected_before_http(tmp_path):
    import pytest
    from threading import Event
    from unittest.mock import patch
    from src.mobile import Mobile

    for interval in (0, -1, float("nan"), float("inf")):
        with patch(
            "src.mobile.ThreadingHTTPServer"
        ) as server:
            with pytest.raises(ValueError):
                Mobile(
                    "127.0.0.1",
                    tmp_path,
                    {},
                    "Test",
                    8000,
                    "/radio",
                    Event(),
                    web_port=0,
                    deletion_interval=interval,
                )

            server.assert_not_called()
