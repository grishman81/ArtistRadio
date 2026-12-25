import shutil
import wave
from contextlib import closing
from threading import Event
from unittest.mock import patch

import numpy as np
import pytest

from src.library.models import Track
from src.mobile import Mobile, MixChannel
from src.streaming.direct import RATE, program


pytestmark = pytest.mark.skipif(
    not shutil.which("ffmpeg"),
    reason="requires FFmpeg"
)


@pytest.fixture
def channels(tmp_path):
    tracks = []

    for name in ("A", "B"):
        path = tmp_path / (name + ".wav")
        pcm = np.full((RATE * 18, 2), 10000, dtype="<i2")

        with wave.open(str(path), "wb") as file:
            file.setparams((2, 2, RATE, 0, "NONE", ""))
            file.writeframes(pcm.tobytes())

        tracks.append(
            Track(path=path, title=name, artist="Demo", duration=18)
        )

    main = Mobile(
        "127.0.0.1", tmp_path, {"Demo": tracks},
        "Demo", 8000, "/radio", Event(), web_port=0
    )

    mix = MixChannel(
        tracks, 8000, "/radio-mix", 320, 5,
        track_usage=main.track_usage
    )

    try:
        with patch(
            "src.streaming.direct.random.shuffle",
            lambda xs: xs.reverse()
        ):
            yield main, mix, tracks
    finally:
        main.close()


def test_shared_real_decoders(channels):
    main, mix, tracks = channels
    usage = main.track_usage
    path = tracks[0].path

    assert mix.track_usage is usage

    with closing(program(
        tracks, 5, lambda _: None,
        Event(), Event(), main
    )) as a, closing(program(
        tracks, 5, lambda _: None,
        Event(), Event(), mix
    )) as b:

        next(a)
        assert usage.count(path) == 1

        next(b)
        assert usage.count(path) == 2

        assert usage.mark_pending(path) == 2
        assert not usage.ready(path)

        a.close()

        assert usage.count(path) == 1
        assert not usage.ready(path)

        b.close()

        assert usage.count(path) == 0
        assert usage.ready(path)

    assert path.exists()


def test_seek_preserves_lease(channels):
    main, mix, tracks = channels
    usage = main.track_usage
    path = tracks[0].path

    with closing(program(
        tracks, 5, lambda _: None,
        Event(), Event(), main
    )) as audio:

        main.advance(len(next(audio)))

        assert usage.count(path) == 1

        token = main.snapshot()["seek_id"]

        for target in (8, 2, 10):
            assert main.request_seek(token, target) == 202

            main.advance(len(next(audio)))

            assert usage.count(path) == 1

    assert usage.count(path) == 0


def test_pending_track_is_skipped(channels):
    main, mix, tracks = channels
    usage = main.track_usage

    usage.mark_pending(tracks[0].path)

    with closing(program(
        tracks, 5, lambda _: None,
        Event(), Event(), main
    )) as audio:

        next(audio)

        assert usage.count(tracks[0].path) == 0
        assert usage.count(tracks[1].path) == 1
        assert main.snapshot()["current"]["title"] == "B"

    assert usage.count(tracks[1].path) == 0


def test_all_tracks_pending(channels):
    main, mix, tracks = channels
    usage = main.track_usage

    for track in tracks:
        usage.mark_pending(track.path)

    with closing(program(
        tracks, 5, lambda _: None,
        Event(), Event(), mix
    )) as audio:

        with pytest.raises(
            ValueError, match="No available audio files"
        ):
            next(audio)

    for track in tracks:
        assert usage.count(track.path) == 0
        assert track.path.exists()