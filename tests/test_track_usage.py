import pytest
from threading import Event, Thread

from src.track_usage import TrackUsage, TrackUnavailable


def test_single_decoder(tmp_path):
    usage = TrackUsage()
    path = tmp_path / "song.mp3"

    assert usage.count(path) == 0

    with usage.acquire(path):
        assert usage.count(path) == 1

    assert usage.count(path) == 0


def test_two_decoders(tmp_path):
    usage = TrackUsage()
    path = tmp_path / "song.mp3"

    with usage.acquire(path):
        with usage.acquire(path):
            assert usage.count(path) == 2

        assert usage.count(path) == 1

    assert usage.count(path) == 0


def test_pending_waits_for_release(tmp_path):
    usage = TrackUsage()
    path = tmp_path / "song.mp3"

    with usage.acquire(path):
        with usage.acquire(path):
            assert usage.mark_pending(path) == 2
            assert not usage.ready(path)

        assert not usage.ready(path)

    assert usage.ready(path)


def test_pending_blocks_new_decoder(tmp_path):
    usage = TrackUsage()
    path = tmp_path / "song.mp3"

    usage.mark_pending(path)

    assert not usage.available(path)

    with pytest.raises(TrackUnavailable):
        with usage.acquire(path):
            pytest.fail("Pending track was acquired")


def test_cancel_pending(tmp_path):
    usage = TrackUsage()
    path = tmp_path / "song.mp3"

    usage.mark_pending(path)

    assert usage.cancel_pending(path)
    assert usage.available(path)
    assert not usage.ready(path)

    with usage.acquire(path):
        assert usage.count(path) == 1


def test_exception_releases_decoder(tmp_path):
    usage = TrackUsage()
    path = tmp_path / "song.mp3"

    with pytest.raises(RuntimeError):
        with usage.acquire(path):
            raise RuntimeError("Decoder failed")

    assert usage.count(path) == 0


def test_independent_tracks(tmp_path):
    usage = TrackUsage()
    first = tmp_path / "first.mp3"
    second = tmp_path / "second.mp3"

    usage.mark_pending(first)

    assert not usage.available(first)
    assert usage.available(second)

    with usage.acquire(second):
        assert usage.count(second) == 1
        assert usage.ready(first)


def test_parallel_channels(tmp_path):
    usage = TrackUsage()
    path = tmp_path / "song.mp3"

    entered = [Event(), Event()]
    release = [Event(), Event()]
    errors = []

    def channel(index):
        try:
            with usage.acquire(path):
                entered[index].set()
                if not release[index].wait(10):
                    raise RuntimeError("Release timeout")
        except Exception as exc:
            errors.append(exc)

    threads = [
        Thread(target=channel, args=(i,), daemon=True)
        for i in range(2)
    ]

    for thread in threads:
        thread.start()

    try:
        assert entered[0].wait(5)
        assert entered[1].wait(5)

        assert usage.count(path) == 2
        assert usage.mark_pending(path) == 2

        release[0].set()
        threads[0].join(5)

        assert not threads[0].is_alive()
        assert usage.count(path) == 1
        assert not usage.ready(path)

        release[1].set()
        threads[1].join(5)

        assert not threads[1].is_alive()
        assert usage.count(path) == 0
        assert usage.ready(path)

    finally:
        for event in release:
            event.set()

        for thread in threads:
            thread.join(5)

    assert not errors