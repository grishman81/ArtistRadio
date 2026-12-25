import os
import subprocess

import pytest

from src.track_identity import inspect_track, UnsafeTrack
from src.track_delete import delete_verified_track


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Windows API required"
)


@pytest.fixture
def library(tmp_path):
    root = tmp_path.resolve() / "Music"
    root.mkdir()

    path = root / "song.mp3"
    path.write_bytes(b"original audio")

    return root, path


def test_delete_original(library):
    root, path = library
    identity = inspect_track(root, path)

    neighbor = root / "neighbor.mp3"
    neighbor.write_bytes(b"preserve me")

    assert delete_verified_track(root, path, identity)
    assert not path.exists()
    assert neighbor.read_bytes() == b"preserve me"


def test_busy_file_preserved(library):
    root, path = library
    identity = inspect_track(root, path)

    with path.open("rb") as reader:
        with pytest.raises(OSError) as error:
            delete_verified_track(root, path, identity)

        assert error.value.winerror in (32, 33)
        assert reader.read() == b"original audio"
        assert path.exists()

    assert delete_verified_track(root, path, identity)
    assert not path.exists()


def test_modified_file_preserved(library):
    root, path = library
    identity = inspect_track(root, path)

    path.write_bytes(b"modified audio content")

    with pytest.raises(UnsafeTrack):
        delete_verified_track(root, path, identity)

    assert path.read_bytes() == b"modified audio content"


def test_replacement_preserved(library):
    root, path = library
    identity = inspect_track(root, path)

    replacement = root / "replacement.mp3"
    replacement.write_bytes(b"original audio")

    replacement.replace(path)

    with pytest.raises(UnsafeTrack):
        delete_verified_track(root, path, identity)

    assert path.read_bytes() == b"original audio"


def test_outside_file_preserved(library):
    root, path = library

    outside = root.parent / "outside.mp3"
    outside.write_bytes(b"outside library")

    identity = inspect_track(root.parent, outside)

    with pytest.raises(UnsafeTrack):
        delete_verified_track(root, outside, identity)

    assert outside.read_bytes() == b"outside library"


def test_missing_file_not_reported_as_deleted(library):
    root, path = library
    identity = inspect_track(root, path)

    path.unlink()

    with pytest.raises(FileNotFoundError):
        delete_verified_track(root, path, identity)


def test_wrong_identity_preserved(library):
    root, path = library
    identity = inspect_track(root, path)

    identity["inode"] += 1

    with pytest.raises(UnsafeTrack):
        delete_verified_track(root, path, identity)

    assert path.exists()


def test_junction_target_preserved(library):
    root, path = library

    outside = root.parent / "Outside"
    outside.mkdir()

    target = outside / "protected.mp3"
    target.write_bytes(b"protected audio")

    identity = inspect_track(outside, target)

    junction = root / "Redirect"

    result = subprocess.run(
        ["cmd.exe", "/d", "/c", "mklink", "/J",
         str(junction), str(outside)],
        capture_output=True
    )

    if result.returncode != 0:
        pytest.skip("Cannot create test junction")

    try:
        redirected = junction / target.name

        with pytest.raises(UnsafeTrack):
            delete_verified_track(
                root, redirected, identity
            )

        assert target.read_bytes() == b"protected audio"

    finally:
        os.rmdir(junction)

    assert target.exists()


def test_hardlink_preserved(library):
    root, path = library

    linked = root / "linked.mp3"

    os.link(path, linked)

    identity = inspect_track(root, path)

    with pytest.raises(UnsafeTrack):
        delete_verified_track(root, path, identity)

    assert path.read_bytes() == b"original audio"
    assert linked.read_bytes() == b"original audio"

    linked.unlink()

    assert delete_verified_track(root, path, identity)
    assert not path.exists()
