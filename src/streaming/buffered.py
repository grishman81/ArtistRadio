"""Bounded in-memory, post-crossfade MP3 segments for resilient listening.

Native HLS uses packed MPEG audio (RFC 8216 §3.4); desktop MSE uses the
same independently decodable MP3 frames without ID3 timestamps. A worker
is shared per quality, only while somebody requests buffered audio.
"""
from collections import deque
from dataclasses import dataclass
from queue import Queue, Empty, Full
from threading import Condition, Event, Lock, Thread
from time import monotonic, time
from datetime import datetime, timezone
import secrets
import subprocess as sp

from src.streaming.direct import RATE, process

TARGET=15
FRAME_SAMPLES=1152
FRAMES_PER_SEGMENT=115  # 3.004 s at 44.1 kHz
DURATION=FRAME_SAMPLES*FRAMES_PER_SEGMENT/RATE
HISTORY_SECONDS=36
PCM_LIMIT=HISTORY_SECONDS*RATE*4
BITRATES=(0,32,40,48,56,64,80,96,112,128,160,192,224,256,320,0)


def synchsafe(n):
    return bytes((n>>21&127,n>>14&127,n>>7&127,n&127))


@dataclass(frozen=True)
class Segment:
    sequence:int
    stamp:float
    data:bytes

    def packed(self):
        pts=round(self.sequence*FRAMES_PER_SEGMENT*FRAME_SAMPLES*90000/RATE)%(1<<33)
        payload=b"com.apple.streaming.transportStreamTimestamp\x00"+pts.to_bytes(8,"big")
        frame=b"PRIV"+synchsafe(len(payload))+b"\x00\x00"+payload
        return b"ID3\x04\x00\x00"+synchsafe(len(frame))+frame+self.data


class MP3Segments:
    def __init__(self, stamp):
        self.stamp=stamp
        self.pending=bytearray()
        self.frames=[]
        self.sequence=0

    def feed(self,data):
        self.pending.extend(data)
        while len(self.pending)>=4:
            h=int.from_bytes(self.pending[:4],"big")
            rate=BITRATES[(h>>12)&15]
            # MPEG-1, layer III, 44.1 kHz; encoder disables ID3/Xing and reservoir.
            if h&0xfffe0c00!=0xfffa0000 or not rate:
                del self.pending[0]
                continue
            size=144000*rate//RATE+((h>>9)&1)
            if len(self.pending)<size:
                break
            self.frames.append(bytes(self.pending[:size]))
            del self.pending[:size]
            if len(self.frames)==FRAMES_PER_SEGMENT:
                yield Segment(self.sequence,self.stamp+self.sequence*DURATION,b"".join(self.frames))
                self.sequence+=1
                self.frames.clear()


class BufferedVariant:
    def __init__(self,rate,seed,stamp):
        self.rate=rate
        self.generation=secrets.token_hex(8)
        self.last_access=monotonic()
        self.pcm=Queue(maxsize=600)  # 60 s absolute bound for 100 ms blocks
        for data in seed:
            self.pcm.put_nowait(data)
        self.condition=Condition()
        self.segments=deque(maxlen=32)  # ~96 s for reconnect / slow listeners
        self.stop_event=Event()
        self.child=None
        self.parser=MP3Segments(stamp)
        self.thread=Thread(target=self.run,daemon=True,name=f"ArtistRadio buffered {rate}")

    def touch(self):
        self.last_access=monotonic()

    def stop(self):
        self.stop_event.set()
        with self.condition:
            if self.child is not None:
                try:
                    self.child.kill()
                except OSError:
                    pass
            self.condition.notify_all()

    def offer(self,data):
        if self.stop_event.is_set():
            return
        try:
            self.pcm.put_nowait(data)
        except Full:
            self.stop()

    def ready(self,minimum=1,timeout=7):
        # Warm the playlist from the shared PCM history. Never wait on an
        # HTTP client in the broadcasting thread.
        deadline=monotonic()+timeout
        with self.condition:
            while len(self.segments)<minimum and not self.stop_event.is_set():
                remaining=deadline-monotonic()
                if remaining<=0:
                    break
                self.condition.wait(remaining)
            if self.stop_event.is_set() or len(self.segments)<minimum:
                return []
            return list(self.segments)[-12:]

    def segment(self,seq):
        with self.condition:
            if self.stop_event.is_set():
                return None
            return next((s for s in self.segments if s.sequence==seq),None)

    def index(self,segments):
        return dict(gen=self.generation,now=time(),duration=DURATION,
                    segments=[dict(seq=s.sequence,stamp=s.stamp) for s in segments])

    def playlist(self,segments,path,client=""):
        lines=["#EXTM3U","#EXT-X-VERSION:6","#EXT-X-TARGETDURATION:4",
               "#EXT-X-INDEPENDENT-SEGMENTS",
               f"#EXT-X-MEDIA-SEQUENCE:{segments[0].sequence}",
               "#EXT-X-START:TIME-OFFSET=-18,PRECISE=NO"]
        for s in segments:
            stamp=datetime.fromtimestamp(s.stamp,timezone.utc).isoformat(timespec="milliseconds")
            lines.extend([f"#EXT-X-PROGRAM-DATE-TIME:{stamp}",
                          f"#EXTINF:{DURATION:.6f},",
                          f"{path}?quality={self.rate}&buffer=packed&gen={self.generation}&seq={s.sequence}&client={client}"])
        return "\n".join(lines)+"\n"

    def read(self,child):
        try:
            while not self.stop_event.is_set():
                data=child.stdout.read1(8192)
                if not data:
                    break
                with self.condition:
                    for seg in self.parser.feed(data):
                        self.segments.append(seg)
                    self.condition.notify_all()
        except (OSError,ValueError):
            pass
        finally:
            self.stop()

    def run(self):
        args=["-probesize","32","-analyzeduration","1","-f","s16le","-ar",str(RATE),
              "-ac","2","-i","pipe:0","-c:a","libmp3lame","-b:a",f"{self.rate}k",
              "-reservoir","0","-write_xing","0","-id3v2_version","0",
              "-flush_packets","1","-f","mp3","pipe:1"]
        try:
            if self.stop_event.is_set():
                return
            with process(args,stdin=sp.PIPE,stdout=sp.PIPE) as child:
                with self.condition:
                    self.child=child
                    if self.stop_event.is_set():
                        child.kill()
                reader=Thread(target=self.read,args=(child,),daemon=True)
                reader.start()
                try:
                    while not self.stop_event.is_set():
                        try:
                            data=self.pcm.get(timeout=.25)
                        except Empty:
                            if child.poll() is not None:
                                break
                            continue
                        child.stdin.write(data)
                finally:
                    self.stop()
                    reader.join(timeout=2)
        except (OSError,ValueError):
            pass
        finally:
            self.stop()
            with self.condition:
                self.child=None


class BufferedStreams:
    def __init__(self):
        self.lock=Lock()
        self.active=False
        self.history=deque()
        self.bytes=0
        self.variants={}
        self.clients={}

    def begin(self):
        self.end()
        with self.lock:
            self.active=True

    def end(self):
        with self.lock:
            self.active=False
            self.history.clear()
            self.clients.clear()
            self.bytes=0
            variants=list(self.variants.values())
            self.variants.clear()
        for v in variants:
            v.stop()

    def publish(self,pcm):
        with self.lock:
            if not self.active:
                return
            self.history.append((time()-len(pcm)/(RATE*4),pcm))
            self.bytes+=len(pcm)
            while self.bytes>PCM_LIMIT:
                self.bytes-=len(self.history.popleft()[1])
            expired=[k for k,v in self.variants.items()
                     if v.stop_event.is_set() or monotonic()-v.last_access>45]
            old=[self.variants.pop(k) for k in expired]
            variants=list(self.variants.values())
            # Ordering is protected across subscription seeding and new PCM.
            for v in variants:
                v.offer(pcm)
        for v in old:
            v.stop()

    def _prune_clients(self):
        now=monotonic()
        self.clients={k:v for k,v in self.clients.items() if now-v<25}

    def touch_client(self,client):
        if client:
            with self.lock:
                self._prune_clients()
                if len(self.clients)<1024 or client in self.clients:
                    self.clients[client]=monotonic()

    def listener_count(self):
        with self.lock:
            self._prune_clients()
            return len(self.clients)

    def get(self,rate):
        with self.lock:
            if not self.active:
                return None
            variant=self.variants.get(rate)
            if variant is None or variant.stop_event.is_set():
                stamp=self.history[0][0] if self.history else time()
                variant=BufferedVariant(rate,[pcm for _,pcm in self.history],stamp)
                self.variants[rate]=variant
                variant.thread.start()
            variant.touch()
            return variant

    def existing(self,rate,generation):
        with self.lock:
            variant=self.variants.get(rate)
            if variant is None or variant.generation!=generation:
                return None
            variant.touch()
            return variant
