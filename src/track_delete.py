"""Delete a verified Windows file through its open handle."""

import ctypes
import os
import stat
from pathlib import Path
from ctypes import wintypes

from src.track_identity import (
    inspect_track,
    same_identity,
    UnsafeTrack,
)


def delete_verified_track(root, path, expected):
    if os.name != "nt":
        raise NotImplementedError("Windows required")

    import msvcrt
    import win32file

    root = Path(root).resolve(strict=True)
    path = Path(path)

    if not same_identity(expected, inspect_track(root, path)):
        raise UnsafeTrack("Original file identity changed")

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    create = kernel32.CreateFileW
    create.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    create.restype = wintypes.HANDLE

    close = kernel32.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL

    set_info = kernel32.SetFileInformationByHandle
    set_info.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    set_info.restype = wintypes.BOOL

    handle = create(
        str(path),
        0x00010000 | 0x80000000,
        0,
        None,
        3,
        0x00200000,
        None,
    )

    invalid = ctypes.c_void_p(-1).value

    if handle == invalid:
        raise ctypes.WinError(ctypes.get_last_error())

    fd = None

    try:
        final = win32file.GetFinalPathNameByHandle(handle, 0)

        if final.startswith("\\\\?\\UNC\\"):
            final = "\\\\" + final[8:]
        elif final.startswith("\\\\?\\"):
            final = final[4:]

        if os.path.normcase(final) != os.path.normcase(str(path)):
            raise UnsafeTrack("Opened path does not match")

        fd = msvcrt.open_osfhandle(
            handle, os.O_RDONLY | os.O_BINARY
        )

        st = os.fstat(fd)

        actual = {
            "size": st.st_size,
            "mtime_ns": st.st_mtime_ns,
            "device": st.st_dev,
            "inode": st.st_ino,
        }

        handle_info = win32file.GetFileInformationByHandle(handle)
        attributes = handle_info[0]

        if handle_info[7] != 1:
            raise UnsafeTrack("Multiple hard links forbidden")

        if not stat.S_ISREG(st.st_mode):
            raise UnsafeTrack("Not a regular file")

        if attributes & 0x400:
            raise UnsafeTrack("Reparse point forbidden")

        if not same_identity(expected, actual):
            raise UnsafeTrack("Opened file identity changed")

        class Disposition(ctypes.Structure):
            _fields_ = [
                ("DeleteFile", ctypes.c_ubyte),
            ]

        disposition = Disposition(True)

        if not set_info(
            handle,
            4,
            ctypes.byref(disposition),
            ctypes.sizeof(disposition),
        ):
            raise ctypes.WinError(ctypes.get_last_error())

    finally:
        if fd is not None:
            os.close(fd)
        else:
            close(handle)

    try:
        os.lstat(path)
    except FileNotFoundError:
        pass
    else:
        raise UnsafeTrack("File removal not confirmed")

    return True