from itertools import islice
from pathlib import Path
import shutil
import subprocess
from threading import Event

import numpy as np
import pytest

from src.library.models import Track
from src.streaming.direct import blend, program, rotation, source
from src.library.scanner import LibraryScanner


def test_mix_preserves_pcm_and_channels():
    a = np.array([[3000, -3000]] * 3, dtype="<i2")
    b = -a
    mixed = blend(a, b)
    assert mixed.dtype == a.dtype
    assert mixed.tolist() == [[3000, -3000], [0, 0], [-3000, 3000]]
    assert np.array_equal(blend(a[:0], b), b)


def test_no_repeat_on_cycle_boundary():
    tracks = [Track(path=Path(str(i))) for i in range(3)]
    order = list(islice(rotation(tracks), 60))
    assert all(a.path != b.path for a, b in zip(order, order[1:]))
    for i in range(0, len(order), 3):
        assert len({t.path for t in order[i:i+3]}) == 3


@pytest.mark.parametrize("mount", ["no-slash", "/a\r\nX: y", "/../file", "/"])
def test_invalid_mount(mount):
    with pytest.raises(ValueError):
        with source(8000, mount, "test"):
            pytest.fail()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requires FFmpeg")
def test_flac_without_album_and_continuous_pcm(tmp_path):
    for tone in (440, 880):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                        f"sine=frequency={tone}:duration=2", "-metadata", "artist=Test",
                        str(tmp_path / f"{tone}.flac")], check=True)
    tracks = list(LibraryScanner(tmp_path).scan())
    assert len(tracks) == 2 and all(t.artist == "Test" for t in tracks)
    stop = Event()
    seen = []
    audio = program(tracks, 0.5, seen.append, stop, Event())
    try:
        chunks = []
        while len(seen) < 2:
            chunks.append(next(audio))
        assert sum(len(c) for c in chunks) == 88200
        assert all(c.dtype == np.int16 for c in chunks)
        spectrum = abs(np.fft.rfft(chunks[-1][:, 0]))
        assert min(spectrum[220], spectrum[440]) > 1e6
    finally:
        audio.close()
