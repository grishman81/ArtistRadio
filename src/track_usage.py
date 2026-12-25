"""Shared track leases for independent broadcast channels."""

import os
from threading import RLock
from contextlib import contextmanager


class TrackUnavailable(Exception):
    pass


class TrackUsage:
    def __init__(self):
        self._lock = RLock()
        self._active = {}
        self._pending = set()

    @staticmethod
    def normalize(path):
        return os.path.normcase(os.path.abspath(os.fspath(path)))

    def count(self, path):
        uid = self.normalize(path)
        with self._lock:
            return self._active.get(uid, 0)

    def available(self, path):
        uid = self.normalize(path)
        with self._lock:
            return uid not in self._pending

    def mark_pending(self, path):
        uid = self.normalize(path)
        with self._lock:
            self._pending.add(uid)
            return self._active.get(uid, 0)

    def cancel_pending(self, path):
        uid = self.normalize(path)
        with self._lock:
            existed = uid in self._pending
            self._pending.discard(uid)
            return existed

    def ready(self, path):
        uid = self.normalize(path)
        with self._lock:
            return (
                uid in self._pending
                and self._active.get(uid, 0) == 0
            )

    @contextmanager
    def acquire(self, path):
        uid = self.normalize(path)

        with self._lock:
            if uid in self._pending:
                raise TrackUnavailable(uid)

            self._active[uid] = self._active.get(uid, 0) + 1

        try:
            yield
        finally:
            with self._lock:
                count = self._active[uid] - 1
                if count:
                    self._active[uid] = count
                else:
                    del self._active[uid]