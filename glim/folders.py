"""GLim's folder in Documents, as Whorld's: Documents > GLim, with Shaders and
Exports in it (the user's request, 2026-12-13).

- Shaders: made at the first launch and stocked once with the shaders that
  ship with GLim (original-shaders), so GLim opens playing something. GLim
  loads every shader in the startup folder when it starts: this one, until
  the Queue's Add Folder... (or a folder dropped on the Queue) or Settings >
  General chooses another (prefs.json "folders" > "shaders").
- Exports: where Export ISF first offers to write, and Build FFGL when
  there's no Resolume Extra Effects folder; after that each dialog starts
  where it last wrote, as before.

Each folder is made once ("made_folders" in prefs.json), so one the user
deletes isn't made again, and the shaders are copied once only.
"""
import os
import shutil

from . import paths, prefs

SHADERS, EXPORTS = "Shaders", "Exports"
ALL = (SHADERS, EXPORTS)
SHADER_EXTENSIONS = {".fs", ".txt", ".glsl", ".frag", ".shader"}
_MADE = "made_folders"
_STARTUP = "shaders"          # prefs.json "folders" key of the startup folder


def root():
    return os.path.join(paths.documents_dir(), "GLim")


def folder(kind):
    return os.path.join(root(), kind)


def bundled_shaders_dir():
    return os.path.join(paths.bundle_dir(), "original-shaders")


def setup(log=print):
    """At launch: make the folders not made before, and stock a new Shaders
    folder with GLim's own shaders. Never raises (Documents may be read-only)."""
    data = prefs.load()
    made = data.get(_MADE)
    made = list(made) if isinstance(made, list) else []
    new = [k for k in ALL if k not in made]
    if not new:
        return
    for kind in new:
        d = folder(kind)
        try:
            os.makedirs(d, exist_ok=True)
            if kind == SHADERS:
                n = _stock(d)
                if n:
                    log(f"Copied {n} of GLim's shaders into {_display(d)}")
        except OSError as e:
            log(f"Couldn't make {_display(d)}: {e}")
            continue
        made.append(kind)
    data = prefs.load()
    data[_MADE] = made
    try:
        prefs.save(data)
    except OSError as e:
        log(f"Couldn't save {prefs.FILE}: {e}")


def _stock(d):
    """Copy the bundled shaders into d, leaving any file already there alone."""
    src = bundled_shaders_dir()
    n = 0
    for name in sorted(os.listdir(src)) if os.path.isdir(src) else []:
        dst = os.path.join(d, name)
        if os.path.splitext(name)[1].lower() in SHADER_EXTENSIONS and not os.path.exists(dst):
            shutil.copy2(os.path.join(src, name), dst)
            n += 1
    return n


def startup_folder():
    """The folder whose shaders load at launch: the one chosen last, if it
    still exists, else Documents > GLim > Shaders."""
    return prefs.folder(_STARTUP) or folder(SHADERS)


def chosen_startup_folder():
    """The folder chosen (whether or not it exists now), or None for the default."""
    d = prefs.load().get("folders", {}).get(_STARTUP)
    return d if isinstance(d, str) else None


def set_startup_folder(path):
    """Load `path` at launch from now on; None (or the default folder) goes
    back to Documents > GLim > Shaders."""
    if path and os.path.normcase(os.path.abspath(path)) != os.path.normcase(folder(SHADERS)):
        prefs.set_folder(_STARTUP, path)
    else:
        prefs.forget_folder(_STARTUP)


def shader_files(d):
    """Every shader file in d and its subfolders, in a stable order."""
    found = []
    for top, dirs, files in os.walk(d):
        dirs[:] = sorted(x for x in dirs if not x.startswith("."))
        found += [os.path.join(top, f) for f in files
                  if not f.startswith(".") and os.path.splitext(f)[1].lower() in SHADER_EXTENSIONS]
    return sorted(found, key=lambda p: os.path.relpath(p, d).lower())


def _display(d):
    """d with the home folder written as ~ (for the Log and Settings)."""
    home = os.path.expanduser("~")
    return "~" + d[len(home):] if d == home or d.startswith(home + os.sep) else d


display = _display
