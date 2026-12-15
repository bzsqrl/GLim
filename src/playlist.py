"""Playlist files (File > Playlist, as Whorld's): the Queue's shaders in order,
and the Auto Advance time, in a small JSON file (EXT). A shader's slider
settings are saved with the shader (Save Settings), so a playlist only points
to the files.

Each entry keeps the shader's path relative to the playlist (so a folder of
shaders and its playlist can move together, or go to another computer) and
absolute; read back, the first that exists wins, then a file of that name
beside the playlist, then in Documents > GLim > Shaders."""

import json
import os

EXT = ".glimlist"
KIND = "glim_playlist"
FOLDER = "Playlists"            # in Documents > GLim, made when first saved to
UNTITLED = "Untitled Playlist"


class PlaylistError(Exception):
    pass


def write(path, shaders, auto_seconds):
    base = os.path.dirname(os.path.abspath(path))
    entries = []
    for p in shaders:
        a = os.path.abspath(p)
        try:
            rel = os.path.relpath(a, base).replace(os.sep, "/")
        except ValueError:              # another drive (Windows)
            rel = None
        entries.append({"path": rel, "abs": a} if rel else {"abs": a})
    data = {KIND: 1, "shaders": entries, "auto_seconds": auto_seconds}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)               # never a half-written playlist


def read(path, shaders_dir=None):
    """(found paths, missing names, auto_seconds or None)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise PlaylistError(f"Couldn't read it: {e}") from e
    if not isinstance(data, dict) or data.get(KIND) != 1 or not isinstance(data.get("shaders"), list):
        raise PlaylistError("That isn't a GLim playlist.")
    base = os.path.dirname(os.path.abspath(path))
    found, missing = [], []
    for e in data["shaders"]:
        if not isinstance(e, dict):
            continue
        p = resolve(e, base, shaders_dir)
        if p:
            found.append(p)
        else:
            missing.append(_name(e))
    auto = data.get("auto_seconds")
    auto = float(auto) if isinstance(auto, (int, float)) and auto > 0 else None
    return found, missing, auto


def resolve(entry, base, shaders_dir=None):
    tries = []
    if isinstance(entry.get("abs"), str):
        tries.append(entry["abs"])
    if isinstance(entry.get("path"), str):
        tries.append(os.path.normpath(os.path.join(base, entry["path"].replace("/", os.sep))))
    name = _name(entry)
    if name:
        tries.append(os.path.join(base, name))
        if shaders_dir:
            tries.append(os.path.join(shaders_dir, name))
    return next((os.path.abspath(t) for t in tries if os.path.isfile(t)), None)


def _name(entry):
    for k in ("path", "abs"):
        v = entry.get(k)
        if isinstance(v, str) and v:
            return v.replace("\\", "/").rsplit("/", 1)[-1]
    return ""


def title(path):
    return os.path.splitext(os.path.basename(path))[0] if path else UNTITLED
