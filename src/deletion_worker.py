"""Background processing of pending track deletions."""

import threading
import logging

logger = logging.getLogger(__name__)


class DeletionWorker:
    def __init__(self, process, interval=2.0):
        if interval <= 0:
            raise ValueError("Interval must be positive")

        self.process = process
        self.interval = interval
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.thread = None

    @property
    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self):
        with self.lock:
            if self.running:
                return False

            self.stop_event.clear()

            self.thread = threading.Thread(
                target=self._run,
                name="ArtistRadio-DeletionWorker",
                daemon=True,
            )

            self.thread.start()
            return True

    def _run(self):
        while not self.stop_event.wait(self.interval):
            try:
                self.process()
            except Exception:
                logger.exception("Deletion worker failed")

    def close(self, timeout=10.0):
        with self.lock:
            self.stop_event.set()
            thread = self.thread

        if thread is None:
            return True

        if thread is threading.current_thread():
            return False

        thread.join(timeout)
        return not thread.is_alive()
