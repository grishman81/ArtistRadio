"""Validate track paths and capture original file identity."""

import os
import stat
from pathlib import Path

from src.config import SUPPORTED_FORMATS


class UnsafeTrack(ValueError):
    pass


def inspect_track(root, path):
    root = Path(root).resolve(strict=True)
    path = Path(path)

    if not path.is_absolute():
        raise UnsafeTrack("Absolute path required")

    if ".." in path.parts:
        raise UnsafeTrack("Parent traversal forbidden")

    try:
        relative = path.relative_to(root)
    except ValueError as exc:
        raise UnsafeTrack("Outside music library") from exc

    if not relative.parts:
        raise UnsafeTrack("Music root is not a track")

    if path.suffix.lower() not in SUPPORTED_FORMATS:
        raise UnsafeTrack("Unsupported audio format")

    current = root

    for part in relative.parts:
        current = current / part
        st = current.lstat()

        attributes = getattr(st, "st_file_attributes", 0)

        if stat.S_ISLNK(st.st_mode) or attributes & 0x400:
            raise UnsafeTrack("Reparse point forbidden")

    if not stat.S_ISREG(st.st_mode):
        raise UnsafeTrack("Not a regular file")

    if not st.st_ino:
        raise UnsafeTrack("File identity unavailable")

    return {
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
        "device": st.st_dev,
        "inode": st.st_ino,
    }


def same_identity(expected, actual):
    fields = ("size", "mtime_ns", "device", "inode")

    return all(
        expected[field] == actual[field]
        for field in fields
    )