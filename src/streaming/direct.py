"""One continuous stereo MP3 encoder, independent of the desktop sound card."""
import base64
import random
import re
import socket
import subprocess as sp
from contextlib import contextmanager, closing
from threading import Thread

import numpy as np

RATE = 44100
BLOCK = RATE // 10
FLAGS = getattr(sp, "CREATE_NO_WINDOW", 0)


@contextmanager
def process(args, **pipes):
    with sp.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", *args],
                  creationflags=FLAGS, **pipes) as child:
        try:
            yield child
        finally:
            if child.poll() is None:
                child.kill()


def rotation(tracks):
    order = list(tracks)
    previous = None
    while order:
        random.shuffle(order)
        if len(order) > 1 and order[0].path == previous:
            order[0], order[-1] = order[-1], order[0]
        for track in order:
            previous = track.path
            yield track


def blend(left, right):
    n = min(len(left), len(right))
    if not n:
        return np.concatenate([left, right])
    gain = np.linspace(0, 1, n, dtype=np.float32)[:, None]
    mix = left[-n:] * (1 - gain) + right[:n] * gain
    return np.concatenate([left[:-n], mix.astype("<i2"), right[n:]])


def read_pcm(stream, frames):
    return np.frombuffer(stream.read(frames * 4), dtype="<i2").reshape(-1, 2)


def program(tracks, seconds, notice, stop, skip, mobile=None, monitor=None):
    """Hold only a tail and a head, not an entire song or library."""
    tail = np.empty((0, 2), dtype="<i2")
    failed = 0
    order = rotation(tracks)
    upcoming = next(order, None)
    switched = None
    original = tracks
    while upcoming is not None:
        # Select a new rotation without closing the encoder or Icecast connection.
        request = mobile.requested_station() if mobile and switched is None else None
        if request:
            switched, tracks = request
            fallback = (order, upcoming)
            order = rotation(tracks)
            upcoming = next(order)
            failed = 0
        # A listener request temporarily overrides rotation, never the station.
        selected = mobile.take_track() if mobile and switched is None else None
        if selected is not None:
            track = selected
        else:
            track = upcoming
            upcoming = next(order)
        if stop.is_set():
            return
        fade = min(seconds, track.duration / 2) if track.duration else seconds
        size = int(RATE * fade)
        args = ["-i", str(track.path), "-vn", "-ar", str(RATE),
                "-ac", "2", "-f", "s16le", "pipe:1"]
        with process(args, stdout=sp.PIPE) as decoder:
            head = read_pcm(decoder.stdout, size or BLOCK)
            if not len(head):
                notice(f"Пропуск файла: {track.path}")
                if selected is not None:
                    mobile.track_failed()
                    continue
                failed += 1
                if failed >= len(tracks):
                    if switched is not None:
                        order, upcoming = fallback
                        tracks = original
                        switched = None
                        failed = 0
                        mobile.switch_failed()
                        continue
                    raise ValueError("Нет читаемых аудиофайлов")
                continue
            if selected is not None and len(tracks) > 1 and upcoming.path == track.path:
                upcoming = next(order)
            failed = 0
            notice(f"{track.artist} — {track.title}")
            if monitor:
                monitor.begin(track, upcoming)
            if mobile:
                mobile.begin(track, upcoming, len(tail), len(head), RATE, switched)
                if switched is not None:
                    original = tracks
                    switched = None
                    fallback = None
            # Emit completed mixes intact. For ordinary playback keep the next
            # fade window in order, starting at the first unsent PCM frame.
            if len(tail):
                yield blend(tail, head)
                pending = head[:0]
            else:
                pending = head
            while not stop.is_set():
                if skip.is_set():
                    skip.clear()
                    if len(pending) < size:
                        extra = read_pcm(decoder.stdout, size - len(pending))
                        pending = np.concatenate([pending, extra])
                    tail = pending[:size]
                    break
                if len(pending) <= size:
                    data = read_pcm(decoder.stdout, size or BLOCK)
                    if not len(data):
                        tail = pending
                        break
                    pending = np.concatenate([pending, data])
                    continue
                count = min(BLOCK, len(pending) - size)
                yield pending[:count]
                pending = pending[count:]
            if stop.is_set():
                return


@contextmanager
def source(port, mount, password):
    if not re.fullmatch(r"/[A-Za-z0-9_-][A-Za-z0-9._-]*", mount):
        raise ValueError("Пример точки вещания: /artist-radio.mp3")
    if not password or not 1 <= port <= 65535:
        raise ValueError("Проверь порт и пароль source")
    token = base64.b64encode(("source:" + password).encode()).decode()
    with socket.create_connection(("127.0.0.1", port), timeout=5) as conn:
        conn.sendall((
            f"PUT {mount} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
            f"Authorization: Basic {token}\r\nContent-Type: audio/mpeg\r\n"
            "Ice-Name: ArtistRadio\r\nIce-Public: 0\r\n"
            "Expect: 100-continue\r\nConnection: close\r\n\r\n"
        ).encode("ascii"))
        with conn.makefile("rb") as response:
            status = response.readline(1024).split()
            if len(status) < 2 or status[1] not in (b"100", b"200"):
                code = status[1].decode(errors="replace") if len(status) > 1 else "?"
                raise ValueError(f"Icecast HTTP {code}. Проверь пароль и свободна ли точка вещания.")
            yield conn


def broadcast(tracks, port, mount, password, bitrate, seconds, notice, stop, skip, mobile=None, monitor=None):
    if not tracks or not 0 <= seconds <= 12 or bitrate not in (128, 192, 256, 320):
        raise ValueError("Проверь исполнителя, битрейт и длительность перехода (0–12 с)")
    args = ["-re", "-probesize", "32", "-analyzeduration", "1", "-f", "s16le", "-ar", str(RATE), "-ac", "2",
            "-i", "pipe:0", "-c:a", "libmp3lame", "-b:a", f"{bitrate}k",
            "-flush_packets", "1", "-f", "mp3", "pipe:1"]
    with source(port, mount, password) as conn, process(
        args, stdin=sp.PIPE, stdout=sp.PIPE
    ) as encoder:
        errors = []

        def send():
            try:
                while data := encoder.stdout.read(4096):
                    conn.sendall(data)
            except OSError as exc:
                errors.append(exc)
                encoder.kill()

        pump = Thread(target=send)
        pump.start()
        try:
            with closing(program(tracks, seconds, notice, stop, skip, mobile, monitor)) as audio:
                for chunk in audio:
                    for offset in range(0, len(chunk), BLOCK):
                        if stop.is_set():
                            break
                        block = chunk[offset:offset+BLOCK]
                        encoder.stdin.write(block.tobytes())
                        if monitor:
                            monitor.accept(block)
                        if mobile:
                            mobile.advance(len(block))
        finally:
            encoder.kill()
            pump.join()
            if errors:
                raise errors[0]
