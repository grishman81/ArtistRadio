"""Optional LAN controls for the active Studio broadcast."""
import hashlib
import http.client
from http.cookies import SimpleCookie, CookieError
import re
from io import BytesIO
from functools import lru_cache
import ipaddress
import json
import secrets
import sqlite3
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from src.mobile_page import PAGE
from src.track_usage import TrackUsage
from src.deletion_manager import DeletionManager
from src.deletion_worker import DeletionWorker
from src.mobile_pwa import MANIFEST, SESSION_AGE, SESSION_COOKIES, icon_png, issue_session, session_valid
from src.streaming.direct import SeekControl, broadcast
from src.streaming.quality import QUALITIES, QualityStreams, QualityUnavailable


def key(track):
    return hashlib.sha256(str(track.path).encode()).hexdigest()[:24]


def info(track, playing=False):
    result = dict(id=key(track), artist=track.artist, album=track.album,
                title=track.title or track.path.stem, duration=track.duration,
                year=track.year, number=track.track, disc=track.disc)
    if playing:
        if track.album_tag is None:
            # Old catalogs used a folder name as the fallback album. Read the
            # real tag only when this track goes on air, not on a full rescan.
            try:
                from src.library.metadata import read_album_tag
                track.album_tag = read_album_tag(track.path)
            except Exception:
                track.album_tag = ""
        result["album_tag"] = track.album_tag
    return result


def natural_name(name):
    return tuple(int(part) if i % 2 else part.casefold()
                 for i, part in enumerate(re.split(r"([0-9]+)", name)))


class FolderCatalog:
    """An index of the actual relative paths of the playable, indexed files."""
    def __init__(self, root, tracks, *, available=None):
        self.available = available if available is not None else lambda uid: True
        self.folders = {"root": {"name": "Папки", "folders": {}, "tracks": []}}
        self.search = []
        if root is None:
            return
        seen = set()
        for track in tracks:
            try:
                rel = track.path.relative_to(root)
            except (ValueError, AttributeError):
                continue
            if not rel.parts or ".." in rel.parts or key(track) in seen:
                continue
            seen.add(key(track))
            parent = self.folders["root"]
            for depth, name in enumerate(rel.parts[:-1], 1):
                uid = hashlib.sha256("/".join(rel.parts[:depth]).encode()).hexdigest()
                parent["folders"][uid] = name
                parent = self.folders.setdefault(uid, {"name": name, "folders": {}, "tracks": []})
            row = dict(info(track), kind="song", filename=rel.name, display_name=rel.stem,
                       location="/".join(rel.parts[:-1]))
            parent["tracks"].append((track, row))
            self.search.append((f"{rel.as_posix()} {track.title} {track.artist} {track.album} {track.year or ''}".casefold(), row))
        for folder in self.folders.values():
            folder["tracks"].sort(key=lambda pair: natural_name(pair[1]["filename"]))
        self.search.sort(key=lambda pair: natural_name(pair[1]["location"]+"/"+pair[1]["filename"]))

    def children(self, uid="root", term=""):
        if term.strip():
            words = term.casefold().split()
            return [
                row for value, row in self.search
                if all(w in value for w in words)
                and self.available(row["id"])
            ]
        folder = self.folders[uid]
        return ([{"kind": "folder", "id": child, "name": name}
                 for child, name in sorted(folder["folders"].items(), key=lambda pair: natural_name(pair[1]))]
                + [row for _, row in folder["tracks"] if self.available(row["id"])])

    def page(self, query):
        uid = query.get("folder", ["root"])[0]
        if uid not in self.folders:
            raise KeyError(uid)
        term = query.get("q", [""])[0][:120].strip()
        page = max(0, min(1000000, int(query.get("page", ["0"])[0])))
        rows = self.children(uid, term)
        return dict(total=len(rows), rows=rows[page*60:(page+1)*60],
                    page_size=60, songs=len(self.direct_tracks(uid)) if not term else 0)

    def direct_tracks(self, uid):
        return [
            track for track, row in self.folders[uid]["tracks"]
            if self.available(row["id"])
        ]


def station_depth(root, mode="auto"):
    # The user's Music directory contains broad categories; a selected
    # category (or a small test library) contains the station folders directly.
    if mode in ("1", "2"):
        return int(mode)
    return 2 if root.name.casefold() == "music" else 1


class FolderStations(dict):
    def __init__(self):
        super().__init__()
        self.folders = {}


def group_stations(root, tracks, mode="auto"):
    """Keep each station bound to a real folder and every descendant track."""
    groups = FolderStations()
    depth = station_depth(root, mode)
    seen = set()
    for track in tracks:
        try:
            rel = track.path.relative_to(root)
        except (ValueError, AttributeError):
            continue
        if not rel.parts or ".." in rel.parts or key(track) in seen:
            continue
        seen.add(key(track))
        parts = rel.parts[:-1][:depth]
        name = " / ".join(parts) if parts else "Музыка в корне /"
        groups.folders[name] = root.joinpath(*parts)
        groups.setdefault(name, []).append(track)
    for group in groups.values():
        group.sort(key=lambda t: natural_name(t.path.as_posix()))
    return groups


def station_title(groups, name):
    folder = getattr(groups, "folders", {}).get(name)
    if folder is None:
        return name
    return "Музыка в корне" if name == "Музыка в корне /" else folder.name



class MixChannel:
    """A read-only rotation with its own encoder, stop event and timeline."""
    def __init__(self, tracks, port, mount, bitrate, fade, *, track_usage=None):
        self.track_usage = track_usage if track_usage is not None else TrackUsage()
        self.tracks = list({key(t): t for t in tracks}.values())
        self.port, self.mount, self.bitrate, self.fade = port, mount, bitrate, fade
        self.stop = threading.Event()
        self.quality_streams = QualityStreams()
        self.skip = threading.Event()  # Never exposed to control endpoints.
        self.lock = threading.Lock()
        self.thread = None
        self.listeners = 0
        self.updated = None
        self.revision = 0
        self.error = ""
        self.state = dict(station="ArtistRadio MIX", current=None, queue=[], position=0, fade=False)

    @property
    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def requested_station(self):
        return None

    def take_track(self):
        return None

    def begin(self, track, upcoming, tail, head, rate, switched=None):
        current = info(track, playing=True)
        with self.lock:
            self.rate = rate
            self.frames = -max(0, tail-head)
            self.fade_end = min(tail, head)
            self.revision += 1
            self.updated = time.monotonic()
            self.error = ""
            self.state.update(current=current, position=0, fade=bool(self.fade_end))

    def advance(self, frames):
        with self.lock:
            self.frames += frames
            self.updated = time.monotonic()
            self.state.update(position=max(0,self.frames)/self.rate, fade=self.frames < self.fade_end)

    def snapshot(self):
        with self.lock:
            live = (not self.stop.is_set() and self.updated is not None
                    and time.monotonic()-self.updated < 10)
            return dict(self.state, live=live, seekable=False, seek_revision=self.revision,
                        error_message=self.error, listeners=self.listeners,
                        running=self.running, count=sum(
                            self.track_usage.available(t.path)
                            for t in self.tracks
                        ))

    def start(self, password):
        if self.running or not self.tracks:
            return False
        self.stop.clear()

        def run():
            # No listener needs to be connected. Retry an unavailable Icecast
            # independently; never restart or stop the managed station.
            while not self.stop.is_set():
                try:
                    broadcast(self.tracks,self.port,self.mount,password,self.bitrate,self.fade,
                              lambda _:None,self.stop,self.skip,self)
                    if not self.stop.is_set():
                        raise OSError("Поток остановлен")
                except Exception as exc:
                    with self.lock:
                        self.updated = None
                        self.error = str(exc)[:180]
                    if self.stop.wait(5):
                        break
                finally:
                    with self.lock:
                        self.updated = None
            with self.lock:
                self.updated = None

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        return True

    def close(self):
        self.stop.set()
        self.quality_streams.end()



class Mobile:
    def __init__(self, host, root, artists, artist, port, mount, skip, web_port=8788, *, token=None, database=None, roles=None, seek_control=None, mix_token=None, deletion_interval=None, deletion_api_testing=False):
        if deletion_interval is not None:
            if not 0 < deletion_interval < float("inf"):
                raise ValueError("Invalid deletion interval")

        address = ipaddress.IPv4Address(host)
        if not address.is_private or address.is_unspecified or address.is_multicast:
            raise ValueError("Укажи локальный IPv4 компьютера")
        self.root, self.skip = root, skip
        self.track_usage = TrackUsage()
        self.quality_streams = QualityStreams()
        self.seek_control=seek_control or SeekControl()
        self.lock = threading.RLock()
        self.token = token or secrets.token_urlsafe(18)
        self.roles = roles or {"admin": self.token}
        if len(set(self.roles.values())) != len(self.roles) or not all(self.roles.values()):
            raise ValueError("Повторяющиеся ключи доступа")
        self.mix = None
        self.mix_token = mix_token or secrets.token_urlsafe(24)
        if self.mix_token in self.roles.values():
            raise ValueError("Повторяющийся ключ MIX")
        self.mix_listen_key = secrets.token_urlsafe(32)
        self.listeners = 0
        self.listen_key = secrets.token_urlsafe(32)
        self.port = int(port)
        self.mount = mount
        self.tracks = {key(t): t for group in artists.values() for t in group}
        self.folder_catalog = FolderCatalog(
            root, self.tracks.values(),
            available=self.track_available,
        )
        self.artists = artists
        self.station_folders = getattr(artists, "folders", {})
        self.stations = {
            (hashlib.sha256(("station:"+str(self.station_folders[name])).encode()).hexdigest()[:24]
             if name in self.station_folders else key(group[0])): name
            for name, group in sorted(artists.items(), key=lambda pair: natural_name(pair[0])) if group
        }
        self.active = next((uid for uid, name in self.stations.items() if name == artist), None)
        self.database = database
        self.finalized_paths = set()
        self.deletion_worker = None
        self.deletion_api_testing = deletion_api_testing
        self.deletion_manager = (
            DeletionManager(self.root, database, self.track_usage)
            if database is not None
            and self.root is not None
            and hasattr(database, "pending_deletions")
            else None
        )
        self.save_error = False
        self.favorites = dict.fromkeys(database.get("favorites") if database else [])
        self.fav_version = secrets.token_hex(8)
        self.requests = deque(k for k in (database.get("queue") if database else []) if k in self.tracks)
        self.immediate = None
        self.inflight = None
        self.failed_requests = 0
        self.albums = {}
        self.album_ids = {}
        self.discography = {}
        self.search_index = []
        for artist_id, name in self.stations.items():
            groups = {}
            for track in artists[name]:
                album = track.album or "Без альбома"
                groups.setdefault((album, track.year, track.path.parent if self.station_folders else None), []).append(track)
                self.search_index.append((f"{name} {track.artist} {album} {track.title} {track.year or ''}".casefold(), track))
            releases = []
            for (album, year, _), songs in groups.items():
                songs.sort(key=lambda t: (t.disc or 1, t.track or 99999, t.path.name.casefold()))
                album_id = key(songs[0])
                self.albums[album_id] = songs
                for song in songs:
                    self.album_ids[id(song)] = album_id
                releases.append(dict(id=album_id, name=album, year=year, count=len(songs)))
            self.discography[artist_id] = sorted(releases, key=lambda a: (-(a["year"] or 0), a["name"].casefold()))
        for _, row in self.folder_catalog.search:
            row["album_id"] = self.album_ids[id(self.tracks[row["id"]])]
        self.pending = None
        self.repeat_mode = "station"
        self.rotation_boundary=False
        self.switch_error = None
        self.thumbnail = lru_cache(maxsize=100)(self._thumbnail)
        self.history = deque(maxlen=40)
        self.updated = None
        self.closed = False
        self.state = dict(station=station_title(artists, artist)+" Radio", stream=f":{int(port)}{mount}",
                          current=None, queue=[], position=0, fade=False)
        self.server = ThreadingHTTPServer((host, web_port), Handler)
        self.server.player = self
        if self.deletion_manager is not None and deletion_interval is not None:
            self.deletion_worker = DeletionWorker(
                self.process_deletions,
                interval=deletion_interval,
            )
        self.url = f"http://{host}:{self.server.server_port}/#{self.token}"
        threading.Thread(target=self.server.serve_forever, args=(.1,), daemon=True).start()
        if self.deletion_worker is not None:
            self.deletion_worker.start()

    def prepare_main(self, artist):
        with self.lock:
            self.active = next((uid for uid,name in self.stations.items() if name==artist),None)
            self.pending = self.switch_error = None
            self.repeat_mode = "station"
            self.rotation_boundary=False
            self.updated = None
            self.state.update(station=station_title(self.artists,artist)+" Radio",
                              current=None,queue=[],position=0,fade=False)
            self.seek_control.reset()

    def stop_main(self):
        self.quality_streams.end()
        with self.lock:
            self.updated = None
            self.pending = self.switch_error = None
            self.repeat_mode = "station"
            self.rotation_boundary=False
            for uid in reversed([k for k in (self.inflight,self.immediate) if k]):
                if uid not in self.requests:
                    self.requests.appendleft(uid)
            self.immediate = self.inflight = None
            self.state.update(current=None,queue=[],position=0,fade=False)
            self.seek_control.reset()
            self.persist_queue()

    def station_list(self):
        rows = []
        for uid, name in self.stations.items():
            row = dict(id=uid, name=station_title(self.artists, name), count=sum(
                self.track_available(key(t))
                for t in self.artists[name]
            ))
            if name in self.station_folders:
                rel = self.station_folders[name].relative_to(self.root)
                row["category"] = " / ".join(rel.parts[:-1]) if len(rel.parts)>1 else ""
            rows.append(row)
        return rows

    def station_directory(self):
        # A virtual station for local playback only. Never include it in
        # self.stations, the catalog, or the managed station command targets.
        return [dict(id="mix", name="ArtistRadio MIX", category="Прямой эфир",
                     count=sum(
                         self.track_available(uid)
                         for uid in self.tracks
                     ), channel="mix")] + self.station_list()

    def station_status(self):
        with self.lock:
            result = dict(main_active=self.active, main_live=self.live(),
                          main_pending=self.pending, main_fade=self.state["fade"])
        mix = self.mix
        state = mix.snapshot() if mix else {}
        return dict(result, mix_live=bool(state.get("live")),
                    mix_running=bool(state.get("running")))

    def catalog(self, query):
        def arg(k):
            return query.get(k, [""])[0]
        term = arg("q").strip().casefold()[:120]
        page = min(1000000, max(0, int(arg("page") or 0)))
        kind = "artists"
        if term:
            words = term.split()
            rows = [
                t for text, t in self.search_index
                if all(w in text for w in words)
                and self.track_available(key(t))
            ]
            kind = "songs"
        elif arg("album"):
            rows = [
                t for t in self.albums[arg("album")]
                if self.track_available(key(t))
            ]
            kind = "songs"
        elif arg("artist"):
            rows = []
            for album in self.discography[arg("artist")]:
                count = sum(
                    self.track_available(key(t))
                    for t in self.albums[album["id"]]
                )
                if count:
                    rows.append(dict(album, count=count))
            kind = "albums"
        else:
            rows = self.station_list()
        start = page * 12
        chunk = rows[start:start+12]
        if kind == "songs":
            chunk = [dict(info(t), album_id=self.album_ids[id(t)]) for t in chunk]
        return dict(kind=kind, total=len(rows), rows=chunk)



    def track_available(self, track_id):
        track = self.tracks.get(track_id)
        return (
            track is not None
            and self.track_usage.available(track.path)
        )

    def deletion_api_available(self):
        """Require a running worker outside isolated API tests."""
        if self.closed or self.deletion_manager is None:
            return False

        if self.deletion_api_testing:
            return True

        return (
            self.deletion_worker is not None
            and self.deletion_worker.running
            and not self.deletion_worker.stop_event.is_set()
        )

    def request_deletion(self, track_id):
        """Schedule deletion using a server-side track identifier."""
        with self.lock:
            if self.closed or self.deletion_manager is None:
                return 503, {"error": "unavailable"}

            track = self.tracks.get(track_id)

            if track is None:
                return 404, {"error": "unknown_track"}

            uid = self.track_usage.normalize(track.path)

            if uid in self.finalized_paths:
                return 410, {"error": "already_deleted"}

            try:
                result = self.deletion_manager.request(
                    track.path, track_id
                )
            except FileNotFoundError:
                return 409, {"error": "file_missing"}
            except ValueError:
                return 409, {"error": "unsafe_track"}
            except (OSError, sqlite3.Error):
                return 503, {"error": "storage_unavailable"}

            return 202 if result["added"] else 200, {
                "id": track_id,
                "status": "pending",
                "added": result["added"],
                "active": result["active"],
            }

    def cancel_deletion(self, track_id):
        """Cancel a pending deletion without exposing file paths."""
        with self.lock:
            if self.closed or self.deletion_manager is None:
                return 503, {"error": "unavailable"}

            track = self.tracks.get(track_id)

            if track is None:
                return 404, {"error": "unknown_track"}

            uid = self.track_usage.normalize(track.path)

            if uid in self.finalized_paths:
                return 410, {"error": "already_deleted"}

            try:
                if not self.deletion_manager.cancel(track.path):
                    return 409, {"error": "cannot_cancel"}
            except (OSError, sqlite3.Error):
                return 503, {"error": "storage_unavailable"}

            return 200, {
                "id": track_id,
                "status": "cancelled",
            }

    def pending_deletion_list(self):
        """Return sanitized pending deletion records."""
        with self.lock:
            if self.closed or self.deletion_manager is None:
                return 503, {"error": "unavailable"}

            try:
                rows = self.deletion_manager.snapshot()
            except (OSError, sqlite3.Error):
                return 503, {"error": "storage_unavailable"}

            items = []

            for row in rows:
                track = self.tracks.get(row["track_id"])

                items.append({
                    "id": row["track_id"],
                    "title": track.title if track else "",
                    "artist": track.artist if track else "",
                    "status": (
                        "attention"
                        if row.get("last_error")
                        else "waiting"
                        if row["active"]
                        else "pending"
                    ),
                    "active": row["active"],
                    "requested_at": row["requested_at"],
                    "attempts": row.get("attempts", 0),
                })

            return 200, {
                "total": len(items),
                "rows": items,
            }

    def deletion_status(self, track_id):
        """Report deletion state for a known track."""
        with self.lock:
            if self.closed or self.deletion_manager is None:
                return 503, {"error": "unavailable"}

            track = self.tracks.get(track_id)

            if track is None:
                return 404, {"error": "unknown_track"}

            uid = self.track_usage.normalize(track.path)

            if uid in self.finalized_paths:
                return 200, {
                    "id": track_id,
                    "status": "deleted",
                }

            code, result = self.pending_deletion_list()

            if code != 200:
                return code, result

            for row in result["rows"]:
                if row["id"] == track_id:
                    return 200, row

            return 200, {
                "id": track_id,
                "status": "available",
            }

    def process_deletions(self):
        """Finalize ready deletions and synchronize live state."""
        with self.lock:
            if self.deletion_manager is None or self.closed:
                return []

            results = self.deletion_manager.process_and_finalize()

            for result in results:
                if result["status"] in (
                    "finalized",
                    "missing_reconciled",
                ):
                    self.finalized_paths.add(
                        self.track_usage.normalize(result["path"])
                    )
                    self.purge_deleted_requests(result["track_id"])

            return results

    def purge_deleted_requests(self, track_id):
        """Remove a finalized track from live request state."""
        with self.lock:
            self.favorites.pop(track_id, None)

            self.requests = deque(
                uid for uid in self.requests
                if uid != track_id
            )

            if self.immediate == track_id:
                self.immediate = None

            if self.inflight == track_id:
                self.inflight = None

            self.state["queue"] = [
                row for row in self.state["queue"]
                if row.get("id") != track_id
            ]

            current = self.state.get("current") or {}

            if current.get("id") == track_id:
                if self.repeat_mode == "one":
                    self.repeat_mode = "station"

            self.fav_version = secrets.token_hex(8)

    def persist_queue(self):
        if self.database:
            ids = [k for k in (self.inflight, self.immediate) if k] + list(self.requests)
            try:
                self.database.put("queue", ids)
                self.save_error = False
            except sqlite3.Error:
                self.save_error = True

    def favorite(self, ids, remove):
        with self.lock:
            if self.closed:
                return 409
            updated = self.favorites.copy()
            for uid in ids:
                if uid not in self.tracks:
                    continue
                if remove:
                    updated.pop(uid, None)
                elif self.track_available(uid):
                    updated[uid] = None
            if self.database:
                try:
                    self.database.put("favorites", updated)
                except sqlite3.Error:
                    return 503
            self.favorites = updated
            self.fav_version = secrets.token_hex(8)
            return 200

    def request_track(self, track_id, now):
        with self.lock:
            if track_id not in self.tracks:
                return 404
            if not self.track_available(track_id):
                return 409
            if not self.live() or self.pending is not None:
                return 409
            if now:
                if self.state["fade"] or self.skip.is_set() or self.immediate or self.inflight:
                    return 409
                if track_id in self.requests:
                    self.requests.remove(track_id)
                self.immediate = track_id
                self.skip.set()
            else:
                if track_id in self.requests or track_id in (self.immediate, self.inflight):
                    return 204
                if len(self.requests) >= 100:
                    return 429
                self.requests.append(track_id)
            self.persist_queue()
            return 202

    def request_seek(self,token,position):
        with self.lock:
            if (not self.live() or self.state["fade"] or self.skip.is_set()
                    or self.pending is not None or self.immediate or self.inflight):
                return 409
            return self.seek_control.request(token,position)

    def seek_to(self,frames):
        with self.lock:
            self.frames=frames
            self.fade_end=0
            self.state.update(position=frames/self.rate,fade=False)
            self.updated=time.monotonic()

    def queue_version(self):
        return hashlib.sha256("".join(self.requests).encode()).hexdigest()[:20]

    def edit_queue(self, action, query):
        def arg(name):
            return query.get(name, [""])[0]
        with self.lock:
            if not self.live():
                return 409, {}
            item = arg("id")
            if action in ("/album", "/enqueue-folder"):
                try:
                    songs = self.albums[item] if action == "/album" else self.folder_catalog.direct_tracks(item)
                except KeyError:
                    return 404, {}
                existing = set(self.requests) | {self.immediate, self.inflight}
                additions = [
                    key(t) for t in songs
                    if key(t) not in existing
                    and self.track_available(key(t))
                ]
                if len(self.requests) + len(additions) > 100:
                    return 429, {}
                self.requests.extend(additions)
                self.persist_queue()
                return 200, {"added": len(additions)}
            if arg("version") != self.queue_version():
                return 412, {}
            if action == "/clear":
                self.requests.clear()
            elif item not in self.requests:
                return 404, {}
            elif action == "/remove":
                self.requests.remove(item)
            elif action == "/move":
                target = arg("target")
                if target not in self.requests:
                    return 404, {}
                pos = self.requests.index(target)
                self.requests.remove(item)
                self.requests.insert(pos, item)
            else:
                return 400, {}
            self.persist_queue()
            return 200, {}

    def set_repeat(self, mode):
        if mode not in ("one", "station", "off"):
            return 400
        with self.lock:
            if not self.live() or not self.state["current"] or self.pending is not None:
                return 409
            self.repeat_mode = mode
            return 200

    def repeat_track(self):
        with self.lock:
            if (self.repeat_mode == "one" and self.pending is None and self.immediate is None
                    and self.inflight is None and not self.skip.is_set()):
                uid = (self.state["current"] or {}).get("id")
                if self.track_available(uid):
                    return self.tracks[uid]
        return None

    def next_station_id(self):
        ids=list(self.stations)
        if len(ids)<2 or self.active not in ids:
            return None
        return ids[(ids.index(self.active)+1)%len(ids)]

    def set_rotation_boundary(self, boundary):
        with self.lock:
            self.rotation_boundary=boundary

    def advance_station(self):
        """Advance in the same natural folder order as the station directory."""
        with self.lock:
            if self.repeat_mode!="off" or self.pending is not None or self.immediate or self.inflight:
                return None
            target=self.next_station_id()
            if target is None:
                return None
            self.pending=target
            self.switch_error=None
            return target,self.artists[self.stations[target]]

    def repeat_failed(self):
        with self.lock:
            self.repeat_mode = "station"

    def take_track(self):
        with self.lock:
            if self.pending is not None:
                return None
            if self.immediate:
                self.inflight, self.immediate = self.immediate, None
                self.skip.clear()
            elif self.requests:
                self.inflight = self.requests.popleft()
            else:
                return None
            while not self.track_available(self.inflight):
                self.inflight = None

                if not self.requests:
                    self.persist_queue()
                    return None

                self.inflight = self.requests.popleft()

            return self.tracks[self.inflight]

    def track_failed(self):
        with self.lock:
            self.inflight = None
            self.failed_requests += 1
            self.persist_queue()

    def snapshot(self):
        with self.lock:
            ids = [k for k in (self.inflight, self.immediate) if k] + list(self.requests)
            queue = [
                dict(info(self.tracks[k]), requested=True,
                     editable=k in self.requests)
                for k in ids
                if self.track_available(k)
            ]
            auto = [
                row for row in self.state["queue"]
                if self.track_available(row.get("id"))
            ]
            if queue and auto and queue[-1]["id"] == auto[0]["id"]:
                auto = []
            next_id=self.next_station_id() if (self.repeat_mode=="off" and self.rotation_boundary and not queue and self.pending is None) else None
            return dict(self.state, queue=queue + auto, live=self.live(),
                        next_station=station_title(self.artists,self.stations[next_id]) if next_id else None,
                        repeat=self.repeat_mode,
                        repeat_next=bool(self.repeat_mode == "one" and self.state["current"]
                                         and self.track_available(self.state["current"].get("id"))
                                         and self.pending is None and self.immediate is None
                                         and self.inflight is None and not self.skip.is_set()),
                        active=self.active, pending=self.pending, switch_error=self.switch_error,
                        favorites_version=self.fav_version, save_error=self.save_error,
                        failed_requests=self.failed_requests, version=self.queue_version(),
                        **self.seek_control.snapshot())

    def _thumbnail(self, station, album=False):
        if not self.database:
            return self._render_thumb(station, album)
        group = self.albums[station] if album else self.artists[self.stations[station]]
        def produce():
            return self._render_thumb(station, album)
        try:
            stamp = []
            for t in group:
                stamp.append((t.size, t.modified))
            folders = list(dict.fromkeys(t.path.parent for t in group))[:3]
            station_folder = None if album else self.station_folders.get(self.stations[station])
            for folder in folders + [station_folder or folders[0].parent]:
                for name in ("artist.jpg","artist.png","cover.jpg","folder.jpg","front.jpg","cover.png","folder.png"):
                    path = folder / name
                    if path.is_file():
                        stamp.append((name,path.stat().st_mtime_ns))
            signature = hashlib.sha256(repr(stamp).encode()).hexdigest()
            return self.database.picture(("album:" if album else "artist:")+station, signature, produce)
        except (sqlite3.Error, OSError):
            return produce()

    def _render_thumb(self, station, album=False):
        from PIL import Image, ImageOps
        group = self.albums[station] if album else self.artists[self.stations[station]]
        root = self.root.resolve()
        folder = group[0].path.resolve().parent
        def sources():
            station_folder = None if album else self.station_folders.get(self.stations[station])
            parents = (() if album else (station_folder.resolve(),) if station_folder else (folder.parent, folder))
            for parent in parents:
                if not parent.is_relative_to(root) or (parent == root and not station_folder):
                    continue
                names = ("artist.jpg", "artist.png", "folder.jpg", "cover.jpg", "folder.png", "cover.png", "front.jpg") if station_folder else ("artist.jpg", "artist.png")
                for name in names:
                    photo = (parent / name).resolve()
                    if photo.is_relative_to(root) and photo.is_file() and photo.stat().st_size <= 12000000:
                        yield photo.read_bytes()
            if album:
                for t in group[:3]:
                    yield cover(self, key(t))
                return
            albums = set()
            for track in group:
                if track.path.parent not in albums:
                    albums.add(track.path.parent)
                    yield cover(self, key(track))
                    if len(albums) >= 3:
                        break
        for data in sources():
            if not data:
                continue
            try:
                with Image.open(BytesIO(data)) as img:
                    if img.width * img.height > 24000000:
                        continue
                    img.thumbnail((480, 480))
                    thumb = ImageOps.fit(ImageOps.exif_transpose(img).convert("RGB"), (320, 320))
                    out = BytesIO()
                    thumb.save(out, "JPEG", quality=83)
                    return out.getvalue()
            except (OSError, ValueError, Image.DecompressionBombError):
                continue

    def requested_station(self):
        with self.lock:
            if self.pending is not None:
                self.skip.clear()
                return self.pending, self.artists[self.stations[self.pending]]
        return None

    def switch_failed(self):
        with self.lock:
            self.switch_error = self.pending
            self.pending = None

    def begin(self, track, upcoming, tail, head, rate, switched=None):
        current = info(track, playing=True)
        with self.lock:
            if switched is not None:
                if self.repeat_mode == "one":
                    self.repeat_mode = "station"
                self.active = switched
                self.state["station"] = station_title(self.artists, self.stations[switched]) + " Radio"
                self.pending = None
            if self.inflight is not None:
                self.inflight = None
                self.persist_queue()
            self.rate = rate
            self.frames = -max(0, tail-head)
            self.fade_end = min(tail, head)
            upcoming_rows = (
                [info(upcoming)]
                if upcoming is not None
                and self.track_available(key(upcoming))
                else []
            )

            self.state.update(current=current, queue=upcoming_rows, position=0,
                              fade=bool(self.fade_end))
            self.history.appendleft(self.state["current"])
            self.seek_control.begin(track.duration,ready=not bool(tail))
            self.updated = time.monotonic()

    def advance(self, frames):
        with self.lock:
            self.frames += frames
            self.state.update(position=max(0, self.frames)/self.rate,
                              fade=self.frames < self.fade_end)
            self.updated = time.monotonic()

    def live(self):
        return not self.closed and self.updated is not None and time.monotonic()-self.updated < 10

    def close(self):
        if self.deletion_worker is not None:
            self.deletion_worker.close(timeout=None)

        self.quality_streams.end()
        with self.lock:
            self.closed = True
            self.seek_control.reset()
            self.persist_queue()
        if self.mix:
            self.mix.close()
        self.server.shutdown()
        self.server.server_close()


def cover(player, number):
    entry = player.tracks.get(number)
    if entry is None:
        return
    root = player.root.resolve()
    track = entry.path.resolve()
    if not track.is_relative_to(root):
        return
    for name in ("cover.jpg", "folder.jpg", "front.jpg", "cover.png", "folder.png"):
        image = (track.parent / name).resolve()
        if image.is_relative_to(root) and image.is_file() and image.stat().st_size <= 12000000:
            return image.read_bytes()
    try:
        import mutagen
        audio = mutagen.File(track)
        pictures = getattr(audio, "pictures", [])
        if pictures:
            return pictures[0].data
        tags = audio.tags
        if hasattr(tags, "getall") and tags.getall("APIC"):
            return tags.getall("APIC")[0].data
        if tags and tags.get("covr"):
            return bytes(tags["covr"][0])
    except (ImportError, OSError, AttributeError, ValueError):
        return
    except mutagen.MutagenError:
        return


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def handle_one_request(self):
        if not ipaddress.ip_address(self.client_address[0]).is_private:
            self.close_connection = True
            return
        super().handle_one_request()

    def log_message(self, *args):
        pass

    def secure_cookie(self):
        host = self.headers.get("Host", "").split(":")[0]
        return ("; Secure" if self.headers.get("X-Forwarded-Proto") == "https"
                or not re.fullmatch(r"[0-9.]+|localhost", host) else "")

    def send(self, code, data=b"", mime="application/json", cookies=()):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        for cookie in cookies:
            self.send_header("Set-Cookie", cookie + "; HttpOnly; SameSite=Strict" + self.secure_cookie())
        if getattr(self,"grant_audio",False):
            secure = self.secure_cookie()
            channels = ("main", "mix") if self.grant_audio == "both" else (self.grant_audio,)
            for channel in channels:
                cookie = ("arMixAudio="+self.server.player.mix_listen_key+"; Path=/listen/mix"
                          if channel == "mix" else "arAudio="+self.server.player.listen_key+"; Path=/listen")
                self.send_header("Set-Cookie", cookie+"; HttpOnly; SameSite=Strict"+secure)
        self.end_headers()
        self.wfile.write(data)

    def header_role(self):
        supplied = self.headers.get("Authorization", "").encode()
        if self.headers.get("X-ArtistRadio"):
            supplied = ("Bearer " + self.headers["X-ArtistRadio"]).encode()
        if secrets.compare_digest(supplied, ("Bearer "+self.server.player.mix_token).encode()):
            return "mix"
        for role, token in self.server.player.roles.items():
            if secrets.compare_digest(supplied, ("Bearer " + token).encode()):
                return role
        return None

    def session_scope(self):
        return self.headers.get("X-ArtistRadio-Scope", "")

    def role(self):
        if self.headers.get("Authorization") or self.headers.get("X-ArtistRadio"):
            return self.header_role()
        # A custom header is mandatory for cookie authentication, including
        # mutations: a third-party form or navigation cannot supply it.
        scope = self.session_scope()
        if scope not in SESSION_COOKIES:
            return None
        try:
            value = SimpleCookie(self.headers.get("Cookie", ""))[SESSION_COOKIES[scope]].value
        except (CookieError, KeyError):
            return None
        roles = ({"mix": self.server.player.mix_token} if scope == "mix"
                 else self.server.player.roles)
        for role, token in roles.items():
            if session_valid(value, token, scope):
                return role
        return None

    def manage_session(self, path):
        scope = self.session_scope()
        if scope not in SESSION_COOKIES:
            return self.send(403)
        if path == "/auth/logout":
            cookies = [name+"=; Path=/; Max-Age=0" for name in SESSION_COOKIES.values()]
            cookies += ["arAudio=; Path=/listen; Max-Age=0",
                        "arMixAudio=; Path=/listen/mix; Max-Age=0"]
            return self.send(204, cookies=cookies)
        role = self.header_role()
        if not role or (role == "mix") != (scope == "mix"):
            return self.send(403)
        token = (self.server.player.mix_token if role == "mix"
                 else self.server.player.roles[role])
        value = issue_session(token, scope)
        cookie = f"{SESSION_COOKIES[scope]}={value}; Path=/; Max-Age={SESSION_AGE}"
        return self.send(204, cookies=[cookie])

    def listen(self, mix=False, query=None):
        p = self.server.player
        cookie_name = "arMixAudio" if mix else "arAudio"
        listen_key = p.mix_listen_key if mix else p.listen_key
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))[cookie_name].value
        except (CookieError, KeyError):
            return self.send(403)
        if not secrets.compare_digest(cookie.encode(), listen_key.encode()):
            return self.send(403)
        channel = p.mix if mix else p
        if channel is None or (mix and channel.stop.is_set()):
            return self.send(503)
        mount = channel.mount
        def closed():
            return p.closed or (mix and channel.stop.is_set())
        requested = (query or {}).get("quality")
        if requested is not None:
            if len(requested) != 1 or requested[0] not in tuple(map(str, QUALITIES)):
                return self.send(400)
            bitrate = int(requested[0])
            try:
                listener = channel.quality_streams.subscribe(bitrate)
            except QualityUnavailable:
                return self.send(503)
            if listener is not None:
                return self.listen_variant(channel, listener, closed, bitrate)
        if not re.fullmatch(r"/[A-Za-z0-9_-][A-Za-z0-9._-]*",mount):
            return self.send(503)
        upstream = http.client.HTTPConnection("127.0.0.1",channel.port,timeout=10)
        started = False
        try:
            upstream.request("GET",mount)
            response = upstream.getresponse()
            if response.status != 200:
                return self.send(503)
            self.send_response(200)
            self.send_header("Content-Type","audio/mpeg")
            self.send_header("Cache-Control","private, no-store")
            self.send_header("Connection","close")
            self.end_headers()
            with channel.lock:
                channel.listeners += 1
            started = True
            while not closed():
                block = response.read1(8192)
                if not block or closed():
                    break
                self.wfile.write(block)
        except (OSError, http.client.HTTPException):
            if not started:
                self.send(502)
        finally:
            if started:
                with channel.lock:
                    channel.listeners -= 1
            upstream.close()

    def listen_variant(self, channel, listener, closed, bitrate):
        started = False
        try:
            block = listener.read()
            if not block or closed():
                return self.send(503)
            self.send_response(200)
            self.send_header("Content-Type","audio/mpeg")
            self.send_header("Cache-Control","private, no-store")
            self.send_header("Connection","close")
            self.send_header("icy-br",str(bitrate))
            self.end_headers()
            with channel.lock:
                channel.listeners += 1
            started = True
            while block and not closed() and not listener.closed.is_set():
                self.wfile.write(block)
                block = listener.read()
        except OSError:
            pass
        finally:
            listener.close()
            if started:
                with channel.lock:
                    channel.listeners -= 1

    def do_POST(self):
        url = urlsplit(self.path)
        if url.path in ("/auth/session", "/auth/logout"):
            return self.manage_session(url.path)
        role = self.role()
        if role == "mix" or parse_qs(url.query).get("channel")==["mix"]:
            return self.send(403)
        if role != "admin" and not (role == "friend" and url.path == "/enqueue"):
            return self.send(403)
        if url.path in (
            "/api/delete-track",
            "/api/cancel-deletion",
        ):
            if role != "admin":
                return self.send(403)

            query = parse_qs(
                url.query, keep_blank_values=True
            )

            if set(query) != {"id"}:
                return self.send(400)

            ids = query["id"]

            if len(ids) != 1 or not ids[0] or len(ids[0]) > 128:
                return self.send(400)

            player = self.server.player

            if not player.deletion_api_available():
                return self.send(
                    503,
                    json.dumps({"error": "deletion_disabled"}).encode(),
                )

            if url.path == "/api/delete-track":
                code, result = player.request_deletion(ids[0])
            else:
                code, result = player.cancel_deletion(ids[0])

            return self.send(
                code, json.dumps(result).encode()
            )

        if url.path == "/repeat":
            mode = parse_qs(url.query).get("mode", [""])[0]
            code = self.server.player.set_repeat(mode)
            return self.send(code, json.dumps({"repeat": mode}).encode() if code == 200 else b"")
        if url.path == "/favorite":
            query = parse_qs(url.query)
            ids = query.get("id", [])[:50]
            player = self.server.player
            matched = [uid for uid in ids if uid in player.tracks]
            code = player.favorite(matched, query.get("remove")==["1"])
            return self.send(code, json.dumps(matched).encode())
        if url.path in ("/album", "/enqueue-folder", "/remove", "/move", "/clear"):
            code, result = self.server.player.edit_queue(url.path, parse_qs(url.query))
            return self.send(code, json.dumps(result).encode())
        if url.path=="/seek":
            query=parse_qs(url.query)
            return self.send(self.server.player.request_seek(
                query.get("id",[""])[0],query.get("position",[""])[0]))
        if url.path not in ("/next", "/station", "/play", "/enqueue"):
            return self.send(403)
        p = self.server.player
        if url.path in ("/play", "/enqueue"):
            track_id = parse_qs(url.query).get("id", [""])[0]
            return self.send(p.request_track(track_id, url.path == "/play"))
        target = parse_qs(url.query).get("id", [""])[0] if url.path == "/station" else None
        if target is not None and target not in p.stations:
            return self.send(404)
        with p.lock:
            if (not p.live() or p.state["fade"] or p.skip.is_set() or p.pending is not None
                    or p.immediate or p.inflight):
                code = 409
            elif target is not None and target == p.active:
                code = 204
            else:
                if target is not None:
                    p.pending = target
                    p.switch_error = None
                p.skip.set()
                code = 202
        self.send(code)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            return self.send(200, PAGE.encode(), "text/html; charset=utf-8")
        if url.path == "/manifest.webmanifest":
            return self.send(200, MANIFEST, "application/manifest+json")
        if url.path in ("/icon-180.png", "/icon-192.png", "/icon-512.png"):
            return self.send(200, icon_png(int(url.path[6:-4])), "image/png")
        if url.path in ("/listen","/listen/mix"):
            return self.listen(url.path=="/listen/mix",parse_qs(url.query,keep_blank_values=True))
        role = self.role()
        if role is None:
            return self.send(403)
        p = self.server.player
        query = parse_qs(url.query)
        mix = query.get("channel")==["mix"]

        if url.path in (
            "/api/pending-deletions",
            "/api/deletion-status",
        ):
            if role != "admin" or mix:
                return self.send(403)

            if not p.deletion_api_available():
                return self.send(
                    503,
                    json.dumps({"error": "deletion_disabled"}).encode(),
                )

            query = parse_qs(
                url.query, keep_blank_values=True
            )

            if url.path == "/api/pending-deletions":
                if query:
                    return self.send(400)

                code, result = p.pending_deletion_list()

            else:
                if set(query) != {"id"}:
                    return self.send(400)

                ids = query["id"]

                if len(ids) != 1 or not ids[0] or len(ids[0]) > 128:
                    return self.send(400)

                code, result = p.deletion_status(ids[0])

            return self.send(
                code, json.dumps(result).encode()
            )

        if role == "mix" and not mix:
            return self.send(403)
        if mix:
            if url.path == "/status":
                result = p.mix.snapshot() if p.mix else dict(station="ArtistRadio MIX",
                    current=None,queue=[],position=0,fade=False,live=False,seekable=False)
                for field in ("error_message","listeners","count"):
                    result.pop(field,None)
                result.update(role="guest",channel="mix",stream="/listen/mix")
                if role == "admin":
                    result.update(p.station_status(), station_picker=True)
                self.grant_audio = "both" if role == "admin" else "mix"
                return self.send(200,json.dumps(result).encode())
            if role == "admin" and url.path == "/stations":
                return self.send(200,json.dumps(p.station_directory()).encode())
            if role == "admin" and url.path == "/portrait":
                pass  # Only the ordinary station thumbnails, not the library.
            elif url.path != "/cover":
                return self.send(403)
            else:
                current = (p.mix.snapshot()["current"] or {}) if p.mix else {}
                if query.get("id",[""])[0] != current.get("id"):
                    return self.send(403)
        if role == "guest" and url.path not in ("/status","/cover"):
            return self.send(403)
        if role == "friend" and url.path not in ("/status","/cover","/catalog","/album-art","/portrait","/library","/folders"):
            return self.send(403)
        p = self.server.player
        query = parse_qs(url.query)
        if url.path == "/status":
            result = p.snapshot()
            self.grant_audio = "both" if role == "admin" else True
            result["role"] = role
            result["stream"] = "/listen"
            if role == "admin":
                result.update(p.station_status(), station_picker=True)
            if role != "admin":
                for field in ("version","favorites_version","pending","switch_error","save_error","failed_requests","seek_id"):
                    result.pop(field, None)
                result["seekable"]=False
                result["queue"] = []
        elif url.path == "/favorites":
            with p.lock:
                keys = list(p.favorites)
                version = p.fav_version
            result = dict(version=version, songs=[info(p.tracks[k]) for k in keys if p.track_available(k)])
        elif url.path == "/folders":
            try:
                result = p.folder_catalog.page(query)
            except KeyError:
                return self.send(404)
            except ValueError:
                return self.send(400)
        elif url.path == "/catalog":
            try:
                result = p.catalog(query)
            except KeyError:
                return self.send(404)
            except ValueError:
                return self.send(400)
        elif url.path == "/stations":
            result = p.station_directory()
        elif url.path in ("/portrait", "/album-art"):
            station = query.get("id", [""])[0]
            album = url.path == "/album-art"
            if station not in (p.albums if album else p.stations):
                return self.send(404)
            try:
                data = p.thumbnail(station, album)
            except (ImportError, OSError, ValueError):
                data = None
            return self.send(200, data, "image/jpeg") if data else self.send(404)
        elif url.path == "/history":
            with p.lock:
                result = list(p.history)
        elif url.path == "/library":
            term = query.get("q", [""])[0][:100].casefold()
            result = []
            for t in p.tracks.values():
                if not p.track_available(key(t)):
                    continue
                if term in f"{t.artist} {t.album} {t.title}".casefold():
                    result.append(info(t))
                    if len(result) == 100:
                        break
        elif url.path == "/cover":
            try:
                uid = query.get("id", [""])[0]
                if role == "guest" and not mix and uid != (p.state["current"] or {}).get("id"):
                    return self.send(403)
                data = cover(p, uid) or b""
            except OSError:
                data = b""
            if data.startswith(b"\xff\xd8"):
                return self.send(200, data, "image/jpeg")
            if data.startswith(b"\x89PNG"):
                return self.send(200, data, "image/png")
            return self.send(404)
        else:
            return self.send(404)
        self.send(200, json.dumps(result).encode())


