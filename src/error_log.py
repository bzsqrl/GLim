"""GLim.log: what the Log panel shows, plus the details of errors, kept in
GLim's settings folder (paths.config_dir()) for bug reports.

The packaged app has no console, so without this an error in a button's
command, a background thread or a crash would leave no trace. Errors go here
with their traceback and appear in the Log panel; a hard crash (in OpenGL, say)
leaves Python's fault report here. Over 512 KB at startup, the file becomes
GLim.old.log and a new one starts.
"""
import faulthandler
import os
import platform
import sys
import time
import traceback

from glim import __version__, paths

MAX_BYTES = 512 * 1024
_file = None


def path():
    return os.path.join(paths.config_dir(), "GLim.log")


def start():
    """Open the log for this session; call once, before the window."""
    global _file
    p = path()
    try:
        if os.path.getsize(p) > MAX_BYTES:
            os.replace(p, os.path.join(os.path.dirname(p), "GLim.old.log"))
    except OSError:
        pass
    try:
        _file = open(p, "a", encoding="utf-8", buffering=1)      # line-buffered: survives a crash
    except OSError:
        return
    system = f"macOS {platform.mac_ver()[0]}" if sys.platform == "darwin" else platform.platform()
    _file.write(f"\n=== GLim {__version__} started {time.strftime('%Y-%m-%d %H:%M:%S')} "
                f"on {system} ({platform.machine()})\n")
    faulthandler.enable(_file)


def write(text):
    if _file is None:
        return
    try:
        _file.write(f"{time.strftime('%H:%M:%S')} {text.rstrip()}\n")
    except (OSError, ValueError):
        pass


def error(where, exc_type, exc, tb):
    """Record an error with its traceback; return a one-line summary for the Log panel."""
    details = "".join(traceback.format_exception(exc_type, exc, tb))
    write(f"ERROR in {where}:\n{details}")
    print(details, file=sys.stderr)
    return f"ERROR: {exc_type.__name__}: {exc} (details in {path()})"
