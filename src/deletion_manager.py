"""Persistent deferred track deletion coordinator."""

from pathlib import Path
from threading import RLock

from src.track_identity import inspect_track, same_identity, UnsafeTrack
from src.track_delete import delete_verified_track


class DeletionManager:
    def __init__(self, root, database, usage):
        self.root = Path(root).resolve(strict=True)
        self.database = database
        self.usage = usage
        self._lock = RLock()

        self.restore()

    def restore(self):
        with self._lock:
            rows = self.database.pending_deletions()

            for row in rows:
                self.usage.mark_pending(row["path"])

            return len(rows)

    def request(self, path, track_id):
        path = Path(path)

        with self._lock:
            identity = inspect_track(self.root, path)

            uid = self.usage.normalize(path)

            added = self.database.add_pending_deletion(
                uid, track_id, identity
            )

            active = self.usage.mark_pending(uid)

            return {
                "added": added,
                "active": active,
                "status": "pending",
            }

    def cancel(self, path):
        """Cancel only while the original file is still present."""
        uid = self.usage.normalize(path)

        with self._lock:
            row = next(
                (
                    item
                    for item in self.database.pending_deletions()
                    if item["path"] == uid
                ),
                None,
            )

            if row is None:
                return False

            try:
                actual = inspect_track(self.root, Path(uid))
            except (OSError, UnsafeTrack):
                return False

            if not same_identity(row, actual):
                return False

            removed = self.database.cancel_pending_deletion(uid)

            if removed:
                self.usage.cancel_pending(uid)

            return removed

    def snapshot(self):
        with self._lock:
            rows = self.database.pending_deletions()

            for row in rows:
                row["active"] = self.usage.count(row["path"])

            return rows

    def process_ready(self):
        results = []

        with self._lock:
            for row in self.database.pending_deletions():
                path = row["path"]

                if not self.usage.ready(path):
                    continue

                try:
                    delete_verified_track(
                        self.root, path, row
                    )

                except UnsafeTrack as exc:
                    self.database.record_deletion_error(
                        path, "Unsafe: " + str(exc)
                    )

                    results.append({
                        "path": path,
                        "status": "blocked",
                    })

                except FileNotFoundError:
                    self.database.record_deletion_error(
                        path, "Original file missing"
                    )

                    results.append({
                        "path": path,
                        "status": "missing",
                    })

                except OSError as exc:
                    self.database.record_deletion_error(
                        path, str(exc)
                    )

                    results.append({
                        "path": path,
                        "status": "retry",
                    })

                else:
                    # Keep the persistent record until
                    # catalog cleanup is implemented.
                    results.append({
                        "path": path,
                        "track_id": row["track_id"],
                        "status": "deleted",
                    })

        return results

    def process_and_finalize(self):
        completed = []

        with self._lock:
            rows = {
                row["path"]: row
                for row in self.database.pending_deletions()
            }

            for result in self.process_ready():
                status = result["status"]
                path = result["path"]

                if status not in ("deleted", "missing"):
                    completed.append(result)
                    continue

                row = rows[path]
                track_id = row["track_id"]

                try:
                    finalized = self.database.finalize_deletion(
                        path, track_id
                    )

                except Exception as exc:
                    self.database.record_deletion_error(
                        path, "Finalization: " + str(exc)
                    )

                    completed.append({
                        "path": path,
                        "track_id": track_id,
                        "status": "finalization_retry",
                    })
                    continue

                completed.append({
                    "path": path,
                    "track_id": track_id,
                    "status": (
                        "finalized"
                        if finalized and status == "deleted"
                        else "missing_reconciled"
                        if finalized
                        else "finalization_conflict"
                    ),
                })

        return completed
