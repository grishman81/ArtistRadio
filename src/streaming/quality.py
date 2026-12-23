"""On-demand MP3 variants of the same post-crossfade PCM broadcast.

One encoder per active quality and channel, shared by its listeners.
No extra Icecast sources and no blocking the primary encoder on a slow client.
"""
import subprocess as sp
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from time import monotonic

from src.streaming.direct import RATE, process


QUALITIES = (128, 192, 320)


class QualityUnavailable(Exception):
    pass


class Listener:
    def __init__(self, encoder):
        self.encoder = encoder
        self.queue = Queue(maxsize=32)
        self.closed = Event()

    def read(self, timeout=10):
        end = monotonic() + timeout
        while not self.closed.is_set():
            remaining = end - monotonic()
            if remaining <= 0:
                return None
            try:
                return self.queue.get(timeout=min(.25, remaining))
            except Empty:
                pass
        return None

    def close(self):
        self.closed.set()
        self.encoder.remove(self)


class Variant:
    def __init__(self, bitrate):
        self.bitrate = bitrate
        self.pcm = Queue(maxsize=40)
        self.clients = set()
        self.lock = Lock()
        self.stopped = Event()
        self.child = None
        self.thread = Thread(target=self.run, name=f"ArtistRadio MP3 {bitrate}", daemon=True)

    def add(self):
        with self.lock:
            if self.stopped.is_set():
                return None
            listener = Listener(self)
            self.clients.add(listener)
            return listener

    def remove(self, listener):
        with self.lock:
            self.clients.discard(listener)
            if not self.clients:
                self._stop_locked()

    def _stop_locked(self):
        self.stopped.set()
        for listener in self.clients:
            listener.closed.set()
        self.clients.clear()
        if self.child is not None:
            try:
                self.child.kill()
            except OSError:
                pass

    def stop(self):
        with self.lock:
            self._stop_locked()

    def offer(self, block):
        if self.stopped.is_set():
            return
        try:
            self.pcm.put_nowait(block)
        except Full:
            # Never stall the live programme or silently drop PCM in its middle.
            self.stop()

    def distribute(self, data):
        with self.lock:
            for listener in tuple(self.clients):
                try:
                    listener.queue.put_nowait(data)
                except Full:
                    # A blocked HTTP socket cannot slow down any other listener.
                    listener.closed.set()
                    self.clients.discard(listener)
            if not self.clients:
                self._stop_locked()

    def read_mp3(self, child):
        try:
            while not self.stopped.is_set():
                data = child.stdout.read1(4096)
                if not data:
                    break
                self.distribute(data)
        except (OSError, ValueError):
            pass
        finally:
            self.stop()

    def run(self):
        args = ["-probesize", "32", "-analyzeduration", "1",
                "-f", "s16le", "-ar", str(RATE), "-ac", "2", "-i", "pipe:0",
                "-c:a", "libmp3lame", "-b:a", f"{self.bitrate}k",
                "-reservoir", "0", "-write_xing", "0", "-id3v2_version", "0",
                "-flush_packets", "1", "-f", "mp3", "pipe:1"]
        try:
            if self.stopped.is_set():
                return
            with process(args, stdin=sp.PIPE, stdout=sp.PIPE) as child:
                with self.lock:
                    self.child = child
                    if self.stopped.is_set():
                        self._stop_locked()
                reader = Thread(target=self.read_mp3, args=(child,), daemon=True)
                reader.start()
                try:
                    while not self.stopped.is_set():
                        try:
                            block = self.pcm.get(timeout=.25)
                        except Empty:
                            if child.poll() is not None:
                                break
                            continue
                        child.stdin.write(block)
                finally:
                    self.stop()
                    reader.join(timeout=2)
        except (OSError, ValueError):
            pass
        finally:
            with self.lock:
                self.child = None
                self._stop_locked()


class QualityStreams:
    def __init__(self):
        self.lock = Lock()
        self.primary = None
        self.variants = {}

    def begin(self, bitrate):
        with self.lock:
            old = tuple(self.variants.values())
            self.variants.clear()
            self.primary = bitrate
        for variant in old:
            variant.stop()

    def end(self):
        with self.lock:
            old = tuple(self.variants.values())
            self.variants.clear()
            self.primary = None
        for variant in old:
            variant.stop()

    def subscribe(self, bitrate):
        """None means use the existing Icecast stream at its native bitrate."""
        if bitrate not in QUALITIES:
            raise ValueError("Unsupported quality")
        with self.lock:
            if self.primary is None:
                raise QualityUnavailable()
            if bitrate == self.primary:
                return None
            variant = self.variants.get(bitrate)
            listener = variant.add() if variant else None
            if listener is None:
                variant = Variant(bitrate)
                listener = variant.add()
                self.variants[bitrate] = variant
                variant.thread.start()
            return listener

    def publish(self, block):
        with self.lock:
            variants = tuple(self.variants.values())
        for variant in variants:
            variant.offer(block)
