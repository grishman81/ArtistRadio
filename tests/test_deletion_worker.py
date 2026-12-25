import threading

import pytest

from src.deletion_worker import DeletionWorker


def test_worker_runs_and_stops():
    called = threading.Event()

    worker = DeletionWorker(called.set, interval=0.02)

    try:
        assert worker.start()
        assert called.wait(3)
        assert worker.running
    finally:
        assert worker.close()

    assert not worker.running


def test_duplicate_start_rejected():
    worker = DeletionWorker(lambda: None, interval=0.02)

    try:
        assert worker.start()
        assert not worker.start()
    finally:
        assert worker.close()


def test_worker_recovers_after_exception():
    recovered = threading.Event()
    calls = []

    def process():
        calls.append(1)

        if len(calls) == 1:
            raise RuntimeError("Temporary failure")

        recovered.set()

    worker = DeletionWorker(process, interval=0.02)

    try:
        assert worker.start()
        assert recovered.wait(3)
        assert len(calls) >= 2
    finally:
        assert worker.close()


def test_close_waits_for_active_operation():
    entered = threading.Event()
    release = threading.Event()

    def process():
        entered.set()
        release.wait(5)

    worker = DeletionWorker(process, interval=0.02)

    try:
        assert worker.start()
        assert entered.wait(3)

        assert not worker.close(timeout=0.05)
        assert worker.running

        release.set()

        assert worker.close()
        assert not worker.running

    finally:
        release.set()
        worker.close()


def test_close_before_start():
    worker = DeletionWorker(lambda: None)
    assert worker.close()


def test_worker_can_restart():
    called = threading.Event()
    worker = DeletionWorker(called.set, interval=0.02)

    try:
        assert worker.start()
        assert called.wait(3)
        assert worker.close()

        called.clear()

        assert worker.start()
        assert called.wait(3)
    finally:
        assert worker.close()


@pytest.mark.parametrize("interval", [0, -1])
def test_invalid_interval(interval):
    with pytest.raises(ValueError):
        DeletionWorker(lambda: None, interval=interval)
