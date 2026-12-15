"""GLim > Restart GLim: quit, then open GLim again.

A small helper process waits for this one to end, then starts GLim the way it
was started: the app bundle through `open` on macOS (so macOS treats it as the
same app, permissions included), the .exe on Windows, and the same Python and
script when run from source."""
import os
import subprocess
import sys

RESTART_LABEL = "Restart GLim"


def _app_bundle():
    """The GLim.app the running program is in, or None (run from source)."""
    if not getattr(sys, "frozen", False):
        return None
    p = os.path.abspath(sys.executable)
    while p and p != os.path.dirname(p):
        if p.endswith(".app"):
            return p
        p = os.path.dirname(p)
    return None


def relaunch_command():
    """The command that starts GLim again, as this one was started."""
    if sys.platform == "darwin":
        app = _app_bundle()
        if app:
            return ["open", "-n", app]
    if getattr(sys, "frozen", False):
        return [sys.executable] + sys.argv[1:]
    return [sys.executable] + sys.argv


def spawn_relauncher(pid=None):
    """Start the helper that waits for pid (this process) to end, then runs
    relaunch_command(). Returns the helper's Popen."""
    pid = pid or os.getpid()
    cmd = relaunch_command()
    devnull = subprocess.DEVNULL
    if sys.platform == "win32":
        def ps_quote(s):
            return "'" + s.replace("'", "''") + "'"
        args = ",".join(ps_quote(a) for a in cmd[1:])
        script = (f"Wait-Process -Id {pid} -ErrorAction SilentlyContinue; "
                  f"Start-Process -FilePath {ps_quote(cmd[0])}"
                  + (f" -ArgumentList {args}" if args else "")
                  + f" -WorkingDirectory {ps_quote(os.getcwd())}")
        flags = 0x00000008 | 0x00000200 | 0x08000000   # DETACHED, NEW_PROCESS_GROUP, NO_WINDOW
        return subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden",
                                 "-Command", script], creationflags=flags,
                                stdin=devnull, stdout=devnull, stderr=devnull, close_fds=True)
    # sh: $0 is the pid to wait for, "$@" the command
    script = 'while kill -0 "$0" 2>/dev/null; do sleep 0.1; done; exec "$@"'
    return subprocess.Popen(["/bin/sh", "-c", script, str(pid)] + cmd,
                            stdin=devnull, stdout=devnull, stderr=devnull,
                            start_new_session=True, close_fds=True, cwd=os.getcwd())


# ── macOS: the item in the GLim menu, just above Quit GLim ───────────────────
# Tk puts its "apple" menu's items at the top of the GLim menu; macOS's own
# items (Settings…, Services, Hide, Quit) come after. Restart belongs beside
# Quit, so it's added to the menu directly.

_target = None          # the item's target; kept alive here


def add_mac_menu_item(callback):
    """Put Restart GLim above Quit GLim in the GLim menu. True if it's there."""
    global _target
    try:
        import AppKit
        import objc
    except ImportError:
        return False
    app = AppKit.NSApp()
    main = app.mainMenu() if app is not None else None
    if main is None or main.numberOfItems() == 0:
        return False
    menu = main.itemAtIndex_(0).submenu()
    if menu is None:
        return False
    if menu.indexOfItemWithTitle_(RESTART_LABEL) >= 0:
        return True
    quit_at = -1
    for i in range(menu.numberOfItems()):
        item = menu.itemAtIndex_(i)
        if item.action() == "terminate:" or str(item.title()).startswith("Quit"):
            quit_at = i
    if quit_at < 0:
        return False
    if _target is None:
        try:
            cls = objc.lookUpClass("GLimRestartTarget")
        except objc.error:
            class GLimRestartTarget(AppKit.NSObject):
                def restartGLim_(self, sender):
                    if self.callback is not None:
                        self.callback()
            cls = GLimRestartTarget
        _target = cls.alloc().init()
    _target.callback = callback
    item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
        RESTART_LABEL, "restartGLim:", "")
    item.setTarget_(_target)
    menu.insertItem_atIndex_(item, quit_at)
    return True
