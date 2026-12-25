
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.library.library import Library


@pytest.mark.parametrize(
    "stored, requested",
    [
        ("music/artist/song.mp3", r"music\artist\song.mp3"),
        (r"music\artist\song.mp3", "music/artist/song.mp3"),
        ("music/artist/song.mp3", "music/artist/song.mp3"),
        (r"music\artist\song.mp3", r"music\artist\song.mp3"),
    ],
)
def test_lookup_accepts_both_path_separators(stored, requested):
    track = object()
    repository = Mock()
    repository.get_by_path.side_effect = (
        lambda path: track if path == stored else None
    )
    library = SimpleNamespace(tracks=repository)

    result = Library.get_track_by_path(library, requested)

    assert result is track


def test_lookup_prefers_exact_path():
    track = object()
    repository = Mock()
    repository.get_by_path.return_value = track
    library = SimpleNamespace(tracks=repository)

    requested = r"music\song.mp3"

    assert Library.get_track_by_path(library, requested) is track
    repository.get_by_path.assert_called_once_with(requested)


def test_lookup_returns_none_for_unknown_path():
    repository = Mock()
    repository.get_by_path.return_value = None
    library = SimpleNamespace(tracks=repository)

    assert Library.get_track_by_path(
        library, r"missing\song.mp3"
    ) is None
