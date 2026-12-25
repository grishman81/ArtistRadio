import pytest

from src.track_identity import (
    inspect_track,
    same_identity,
    UnsafeTrack,
)


@pytest.fixture
def library(tmp_path):
    root = tmp_path.resolve() / "Music"
    root.mkdir()

    path = root / "song.mp3"
    path.write_bytes(b"original audio")

    return root, path


def test_valid_track(library):
    root, path = library
    identity = inspect_track(root, path)

    assert identity["size"] == 14
    assert identity["inode"] != 0
    assert same_identity(identity, inspect_track(root, path))


def test_modified_file(library):
    root, path = library
    original = inspect_track(root, path)

    path.write_bytes(b"changed audio content")

    assert not same_identity(
        original, inspect_track(root, path)
    )


def test_replaced_file(library):
    root, path = library
    original = inspect_track(root, path)

    replacement = root / "replacement.mp3"
    replacement.write_bytes(b"original audio")

    replacement.replace(path)

    assert not same_identity(
        original, inspect_track(root, path)
    )


def test_outside_library(library):
    root, path = library

    outside = root.parent / "outside.mp3"
    outside.write_bytes(b"outside audio")

    with pytest.raises(UnsafeTrack):
        inspect_track(root, outside)

    assert outside.exists()


def test_relative_path(library):
    root, path = library

    with pytest.raises(UnsafeTrack):
        inspect_track(root, path.name)


def test_parent_traversal(library):
    root, path = library

    with pytest.raises(UnsafeTrack):
        inspect_track(root, root / ".." / "outside.mp3")


def test_unsupported_format(library):
    root, path = library

    other = root / "document.txt"
    other.write_text("test", encoding="utf-8")

    with pytest.raises(UnsafeTrack):
        inspect_track(root, other)


def test_directory_is_not_track(library):
    root, path = library

    directory = root / "folder.mp3"
    directory.mkdir()

    with pytest.raises(UnsafeTrack):
        inspect_track(root, directory)


def test_missing_file(library):
    root, path = library

    with pytest.raises(FileNotFoundError):
        inspect_track(root, root / "missing.mp3")


def test_nested_track(library):
    root, path = library

    folder = root / "Artist" / "Album"
    folder.mkdir(parents=True)

    nested = folder / "song.flac"
    nested.write_bytes(b"test audio")

    assert inspect_track(root, nested)["size"] == 10


def test_symbolic_link(library):
    root, path = library

    link = root / "link.mp3"

    try:
        link.symlink_to(path)
    except OSError:
        pytest.skip("Windows symlink permission unavailable")

    with pytest.raises(UnsafeTrack):
        inspect_track(root, link)

    assert path.exists()