"""Per-user Studio preferences. Never persist the Icecast source password."""
import json
import os
from pathlib import Path
import re
import secrets
import tempfile


FIELDS = ("folder", "artist", "port", "mount", None, "bitrate", "fade")
KEYS = {name for name in FIELDS if name} | {"host", "station_mode"}


def profile():
    return Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local" / "share") / "ArtistRadio"


def read_settings():
    try:
        data = json.loads((profile() / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items()
            if k in KEYS and isinstance(v, str) and "\x00" not in v}


def write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
    try:
        name.write_text(text, encoding="utf-8")
        name.replace(path)
    finally:
        name.unlink(missing_ok=True)


def save_settings(values, host, previous_artist="", *, station_mode=None):
    data = {k: v for k, v in zip(FIELDS, values, strict=True) if k}
    data["host"] = host.strip()
    data["artist"] = data["artist"] or previous_artist
    if station_mode in ("auto", "1", "2"):
        data["station_mode"] = station_mode
    write_atomic(profile() / "settings.json", json.dumps(data, ensure_ascii=False, indent=2))
    return data


def player_token(rotate=False, role=None):
    if role not in (None, "admin", "friend", "guest", "mix"):
        raise ValueError("Invalid role")
    path = profile() / (f"{role}.key" if role else "player.key")
    if not rotate:
        try:
            token = path.read_text(encoding="ascii").strip()
        except FileNotFoundError:
            pass
        else:
            if not re.fullmatch(r"[a-zA-Z0-9_-]{32}", token):
                raise ValueError("Повреждён ключ. Нажми «Сменить ссылку».")
            return token
    token = secrets.token_urlsafe(24)
    write_atomic(path, token)
    return token
