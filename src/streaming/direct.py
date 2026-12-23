"""One continuous stereo MP3 encoder, independent of the desktop sound card."""
import base64
import math
import secrets
import random
import re
import socket
import time
import subprocess as sp
from contextlib import contextmanager, closing, ExitStack
from collections import deque
from threading import Thread, Lock

import numpy as np

RATE = 44100
BLOCK = RATE // 10
FLAGS = getattr(sp, "CREATE_NO_WINDOW", 0)


class SpectrumMeter:
    """Seven logarithmic bands centred on the requested frequencies."""
    CENTERS = (20, 60, 125, 1000, 4000, 8000, 16000)
    EDGES = (10, 35, 87, 354, 2000, 5657, 11314, RATE/2)

    def __init__(self):
        self.lock = Lock()
        self.levels = (0.,) * 7
        self.updated = 0.
        self.history = deque(maxlen=900)
        self.window = None
        self.band_slices = None

    def reset(self):
        with self.lock:
            self.levels = (0.,) * 7
            self.updated = 0.
            self.history.clear()

    def accept(self, pcm):
        n = len(pcm)
        if n < 128:
            return
        if self.window is None or len(self.window) != n:
            self.window = np.hanning(n).astype(np.float32)
            bins = np.fft.rfftfreq(n, 1/RATE)
            self.band_slices = [slice(np.searchsorted(bins, lo), np.searchsorted(bins, hi))
                                for lo, hi in zip(self.EDGES, self.EDGES[1:])]
            self.normalizer = 2.0 / (n * float(np.sum(self.window**2)))
        stereo = pcm.astype(np.float32) / 32768.
        power = np.mean(np.abs(np.fft.rfft(stereo*self.window[:, None], axis=0))**2, axis=1)
        db = [10*math.log10(max(1e-12, float(power[b].sum())*self.normalizer))
              for b in self.band_slices]
        levels = [max(0., min(1., (value+66)/52)) for value in db]
        with self.lock:
            self.levels = tuple(round(v if v>=old else old*.45+v*.55, 3)
                                for old,v in zip(self.levels, levels))
            self.updated = time.monotonic()
            self.history.append((self.updated,self.levels))

    def snapshot(self, delay=0):
        with self.lock:
            now=time.monotonic()
            if delay:
                target=now-delay
                for stamp,levels in reversed(self.history):
                    if stamp<=target:
                        return list(levels if target-stamp<1 else (0.,)*7)
                return [0.]*7
            return list(self.levels if now-self.updated < 1.0 else (0.,)*7)


class SeekControl:
    """One pending seek for the current playback instance, not a file/path."""
    def __init__(self):
        self.lock=Lock()
        self.reset()

    def reset(self):
        with self.lock:
            self.token=secrets.token_hex(12)
            self.duration=0
            self.ready=False
            self.pending=None
            self.working=False
            self.revision=0

    def begin(self,duration,ready=True):
        with self.lock:
            self.token=secrets.token_hex(12)
            self.duration=duration if duration and math.isfinite(duration) and duration>0 else 0
            self.ready=ready
            self.pending=None
            self.working=False
            self.revision+=1

    def set_ready(self,ready):
        with self.lock:
            self.ready=ready
            if not ready:
                self.pending=None

    def snapshot(self):
        with self.lock:
            return dict(seek_id=self.token,seek_revision=self.revision,
                        seekable=bool(self.duration and self.ready and not self.working
                                      and self.pending is None))

    def request(self,token,position):
        try:
            position=float(position)
        except (ValueError,TypeError):
            return 400
        if not math.isfinite(position):
            return 400
        with self.lock:
            if (token!=self.token or not self.duration or not self.ready
                    or self.working or self.pending is not None):
                return 409
            if not 0<=position<=self.duration:
                return 400
            self.pending=min(position,max(0,self.duration-.10))
            return 202

    def take(self):
        with self.lock:
            position=self.pending
            self.pending=None
            if position is not None:
                self.working=True
            return position

    def finish(self,success):
        with self.lock:
            self.working=False
            if success:
                self.revision+=1


@contextmanager
def process(args, **pipes):
    with sp.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", *args],
                  creationflags=FLAGS, **pipes) as child:
        try:
            yield child
        finally:
            if child.poll() is None:
                child.kill()


class Rotation:
    """Shuffled cycles; expose the boundary without losing the next song."""
    def __init__(self, tracks):
        self.items=list(tracks)
        self.order=[]
        self.previous=None
        self.first=False

    def __iter__(self):
        return self

    def __next__(self):
        if not self.items:
            raise StopIteration
        self.first=not self.order
        if self.first:
            self.order=list(self.items)
            random.shuffle(self.order)
            if len(self.order)>1 and self.order[-1].path==self.previous:
                self.order[0],self.order[-1]=self.order[-1],self.order[0]
        track=self.order.pop()
        self.previous=track.path
        return track


def rotation(tracks):
    return Rotation(tracks)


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
    control=(getattr(mobile,"seek_control",None) or getattr(monitor,"seek_control",None))
    try:
        yield from _program(tracks,seconds,notice,stop,skip,mobile,monitor,control)
    finally:
        if control:
            control.reset()


def _program(tracks, seconds, notice, stop, skip, mobile, monitor, control):
    tail = np.empty((0, 2), dtype="<i2")
    failed = 0
    order = rotation(tracks)
    upcoming = next(order, None)
    switched = None
    original = tracks
    manual_skip = False
    played_rotation = False
    while upcoming is not None:
        # Select a new rotation without closing the encoder or Icecast connection.
        request = mobile.requested_station() if mobile and switched is None else None
        if request:
            switched, tracks = request
            fallback = (order, upcoming, played_rotation)
            order = rotation(tracks)
            upcoming = next(order)
            played_rotation = False
            failed = 0
        # Natural endings can repeat the current track. Explicit Next, Play
        # and station changes take priority; queued requests are not consumed.
        repeat = (mobile.repeat_track() if mobile and switched is None
                  and not manual_skip and hasattr(mobile, "repeat_track") else None)
        selected = mobile.take_track() if mobile and switched is None and repeat is None else None
        # Only advance on the boundary of a complete station cycle. Explicit
        # requests and repeat-one take priority; MIX has no advance_station.
        if (repeat is None and selected is None and switched is None
                and played_rotation and getattr(order,"first",False)
                and mobile and hasattr(mobile,"advance_station")):
            request=mobile.advance_station()
            if request:
                switched, tracks=request
                fallback=(order,upcoming,played_rotation)
                order=rotation(tracks)
                upcoming=next(order)
                played_rotation=False
                failed=0
        if repeat is not None:
            track = repeat
        elif selected is not None:
            track = selected
        else:
            track = upcoming
            played_rotation = True
            upcoming = next(order)
        if stop.is_set():
            return
        fade = min(seconds, track.duration / 2) if track.duration else seconds
        size = int(RATE * fade)
        args = ["-i", str(track.path), "-vn", "-ar", str(RATE),
                "-ac", "2", "-f", "s16le", "pipe:1"]
        with ExitStack() as decoders:
            decoder=decoders.enter_context(process(args,stdout=sp.PIPE))
            head = read_pcm(decoder.stdout, size or BLOCK)
            if not len(head):
                notice(f"Пропуск файла: {track.path}")
                if repeat is not None:
                    mobile.repeat_failed()
                    continue
                if selected is not None:
                    mobile.track_failed()
                    continue
                failed += 1
                if failed >= len(tracks):
                    if switched is not None:
                        order, upcoming, played_rotation = fallback
                        played_rotation = False
                        tracks = original
                        switched = None
                        failed = 0
                        mobile.switch_failed()
                        continue
                    raise ValueError("Нет читаемых аудиофайлов")
                continue
            if (selected is not None and len(tracks)>1 and upcoming.path==track.path
                    and not getattr(order,"first",False)):
                upcoming=next(order)
            failed = 0
            manual_skip = False
            notice(f"{track.artist} — {track.title}")
            if monitor:
                monitor.begin(track, upcoming)
            if mobile:
                mobile.begin(track, upcoming, len(tail), len(head), RATE, switched)
                if hasattr(mobile,"set_rotation_boundary"):
                    mobile.set_rotation_boundary(played_rotation and getattr(order,"first",False))
                if switched is not None:
                    original = tracks
                    switched = None
                    fallback = None
            elif control:
                control.begin(track.duration,ready=not len(tail))
            # Emit completed mixes intact. For ordinary playback keep the next
            # fade window in order, starting at the first unsent PCM frame.
            if len(tail):
                yield blend(tail, head)
                pending = head[:0]
            else:
                pending = head
            if control:
                control.set_ready(True)
            while not stop.is_set():
                if skip.is_set():
                    if control:
                        control.set_ready(False)
                    skip.clear()
                    manual_skip = True
                    if len(pending) < size:
                        extra = read_pcm(decoder.stdout, size - len(pending))
                        pending = np.concatenate([pending, extra])
                    tail = pending[:size]
                    break
                position=control.take() if control else None
                if position is not None:
                    # Only replace the decoder; keep the encoder, Icecast
                    # connection, rotation, metadata and queued songs intact.
                    with ExitStack() as replacement:
                        try:
                            candidate=replacement.enter_context(process(
                                ["-ss",f"{position:.6f}",*args],stdout=sp.PIPE))
                            new_head=read_pcm(candidate.stdout,size or BLOCK)
                        except (OSError,ValueError):
                            new_head=head[:0]
                        if len(new_head) and not stop.is_set() and not skip.is_set():
                            decoders.close()
                            decoders.enter_context(replacement.pop_all())
                            decoder=candidate
                            overlap=min(BLOCK,len(pending),len(new_head))
                            if overlap:
                                new_head=blend(pending[:overlap],new_head)
                            pending=new_head
                            frames=round(position*RATE)
                            if monitor:
                                monitor.seek_to(frames)
                            if mobile:
                                mobile.seek_to(frames)
                            control.finish(True)
                            notice(f"{track.artist} — {track.title}")
                        else:
                            control.finish(False)
                            if not stop.is_set() and not skip.is_set():
                                notice("Не удалось перемотать трек")
                if len(pending) <= size:
                    data = read_pcm(decoder.stdout, size or BLOCK)
                    if not len(data):
                        if control:
                            control.set_ready(False)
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
        qualities = getattr(mobile, "quality_streams", None)
        meter = getattr(mobile, "spectrum", None)
        buffer = getattr(mobile, "buffered_streams", None)
        if buffer is not None:
            buffer.begin()
        if meter is not None:
            meter.reset()
        if qualities is not None:
            qualities.begin(bitrate)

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
                        pcm = block.tobytes()
                        encoder.stdin.write(pcm)
                        if qualities is not None:
                            qualities.publish(pcm)
                        if meter is not None:
                            meter.accept(block)
                        if buffer is not None:
                            buffer.publish(pcm)
                        if monitor:
                            monitor.accept(block)
                        if mobile:
                            mobile.advance(len(block))
        finally:
            if meter is not None:
                meter.reset()
            if qualities is not None:
                qualities.end()
            if buffer is not None:
                buffer.end()
            encoder.kill()
            pump.join()
            if errors:
                raise errors[0]

