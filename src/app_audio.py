"""Sound from apps (macOS 14.2 and later): Core Audio process taps.

A tap hears what apps play, before it reaches the speakers: every app (All
Apps) or one app's processes (a browser plays from helper processes, so an app
is its own process and those it's responsible for; as Whorld's "Sound from
apps"). The tap goes in a private
aggregate device, which only GLim sees; PortAudio, rescanned, lists it as an
input like any other, so the rest of live audio is the same.

The first tap makes macOS ask for permission (NSAudioCaptureUsageDescription;
System Settings › Privacy & Security › Screen & System Audio Recording). Without
it the tap is silent rather than failing: `Tap.blocked` tells by digital silence
while a tapped app is playing.

Through ctypes (CoreAudio's C calls) and PyObjC (CATapDescription), which GLim
has for Syphon: no package of its own."""

import ctypes as C
import os
import platform
import struct
import sys
import uuid

ALL_KEY = "tap:all"             # device keys, as Whorld's input uids: everything the Mac plays,
APP_PREFIX = "tap:app:"         # or one app ("tap:app:<bundle id>")
ALL_NAME = "Everything the Mac plays"
DEVICE_NAME = "GLim App Audio"  # the aggregate device PortAudio lists (hidden from the menu)

_ca = _objc = None


def available():
    """Taps work here: macOS 14.2 or later (the CoreAudio calls and CATapDescription)."""
    if sys.platform != "darwin":
        return False
    try:
        v = tuple(int(x) for x in platform.mac_ver()[0].split(".")[:2])
        return v >= (14, 2) and _load()
    except Exception:
        return False


def is_app(device):
    return bool(device) and (device == ALL_KEY or device.startswith(APP_PREFIX))


def target(device):
    """None for everything, else the app's bundle ID."""
    return None if device == ALL_KEY else device[len(APP_PREFIX):]


def _fourcc(s):
    return struct.unpack(">I", s.encode())[0]


class _Addr(C.Structure):
    _fields_ = [("selector", C.c_uint32), ("scope", C.c_uint32), ("element", C.c_uint32)]


def _load():
    global _ca, _objc
    if _ca is not None:
        return True
    import objc
    ca = C.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
    if not hasattr(ca, "AudioHardwareCreateProcessTap"):
        return False
    objc.loadBundle("CoreAudio", {}, bundle_path="/System/Library/Frameworks/CoreAudio.framework")
    objc.lookUpClass("CATapDescription")
    u32p = C.POINTER(C.c_uint32)
    ca.AudioObjectGetPropertyDataSize.argtypes = [C.c_uint32, C.POINTER(_Addr), C.c_uint32, C.c_void_p, u32p]
    ca.AudioObjectGetPropertyData.argtypes = [C.c_uint32, C.POINTER(_Addr), C.c_uint32, C.c_void_p, u32p,
                                              C.c_void_p]
    ca.AudioHardwareCreateProcessTap.argtypes = [C.c_void_p, u32p]
    ca.AudioHardwareDestroyProcessTap.argtypes = [C.c_uint32]
    ca.AudioHardwareCreateAggregateDevice.argtypes = [C.c_void_p, u32p]
    ca.AudioHardwareDestroyAggregateDevice.argtypes = [C.c_uint32]
    cf = C.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    cf.CFRelease.argtypes = [C.c_void_p]
    ca._release = cf.CFRelease
    _ca, _objc = ca, objc
    return True


def _get(obj, selector, ctype=C.c_uint32):
    a, n = _Addr(_fourcc(selector), _fourcc("glob"), 0), C.c_uint32(C.sizeof(ctype))
    v = ctype()
    if _ca.AudioObjectGetPropertyData(obj, C.byref(a), 0, None, C.byref(n), C.byref(v)):
        return None
    return v.value


def _get_list(obj, selector):
    a, n = _Addr(_fourcc(selector), _fourcc("glob"), 0), C.c_uint32(0)
    if _ca.AudioObjectGetPropertyDataSize(obj, C.byref(a), 0, None, C.byref(n)) or not n.value:
        return []
    buf = (C.c_uint32 * (n.value // 4))()
    if _ca.AudioObjectGetPropertyData(obj, C.byref(a), 0, None, C.byref(n), C.byref(buf)):
        return []
    return list(buf)[: n.value // 4]


def _get_str(obj, selector):
    p = _get(obj, selector, C.c_void_p)
    if not p:
        return ""
    s = str(_objc.objc_object(c_void_p=p))
    _ca._release(p)                     # Core Audio hands it over retained
    return s


def _responsible(pid):
    """The app responsible for a process (a browser for its helpers), or pid."""
    try:
        f = C.CDLL("/usr/lib/libSystem.B.dylib").responsibility_get_pid_responsible_for_pid
        f.argtypes, f.restype = [C.c_int32], C.c_int32
        r = f(pid)
        return r if r > 0 else pid
    except (OSError, AttributeError):
        return pid


def _processes():
    """[(process object, pid, responsible app's bundle id, its name, playing)]
    for the processes Core Audio knows (those that opened audio)."""
    from AppKit import NSRunningApplication
    out, apps = [], {}
    for p in _get_list(1, "prs#"):                  # kAudioHardwarePropertyProcessObjectList
        pid = _get(p, "ppid", C.c_int32)
        if pid is None:
            continue
        owner = _responsible(pid)
        if owner not in apps:
            app = NSRunningApplication.runningApplicationWithProcessIdentifier_(owner)
            # only apps with a window or menu (not daemons and agents)
            apps[owner] = (str(app.bundleIdentifier() or ""), str(app.localizedName() or "")) \
                if app is not None and app.activationPolicy() == 0 else None
        if apps[owner] and apps[owner][0]:
            out.append((p, pid, apps[owner][0], apps[owner][1], bool(_get(p, "piro"))))
    return out


def apps():
    """[(device key, name, playing)]: each app that has opened audio, by name."""
    if not available():
        return []
    own = os.getpid()
    found = {}
    for _p, pid, bid, name, playing in _processes():
        if pid != own:
            n, was = found.get(bid, (name, False))
            found[bid] = (n, was or playing)
    return sorted(((APP_PREFIX + b, n, pl) for b, (n, pl) in found.items()), key=lambda x: x[1].lower())


def app_name(bundle_id):
    """An app's name from its bundle ID, running or not."""
    try:
        from AppKit import NSWorkspace
        from Foundation import NSFileManager
        url = NSWorkspace.sharedWorkspace().URLForApplicationWithBundleIdentifier_(bundle_id)
        if url is not None:
            return str(NSFileManager.defaultManager().displayNameAtPath_(url.path())).removesuffix(".app")
    except Exception:
        pass
    return bundle_id.rsplit(".", 1)[-1]


def label(device):
    """A device key as shown: Everything the Mac plays, or the app's name."""
    return ALL_NAME if device == ALL_KEY else app_name(target(device))


class Tap:
    """A process tap on target (None: everything, or a bundle ID) in a private
    aggregate device called DEVICE_NAME. destroy() when done."""

    def __init__(self, target):
        if not available():
            raise OSError("needs macOS 14.2 or later")
        self.target = target
        self.tap = self.device = 0
        self.processes = self._targets()
        CATap = _objc.lookUpClass("CATapDescription")
        from Foundation import NSNumber
        if target is None:
            own = [p for p, pid, *_ in _processes() if pid == os.getpid()]
            desc = CATap.alloc().initStereoGlobalTapButExcludeProcesses_(
                [NSNumber.numberWithUnsignedInt_(p) for p in own])
        else:
            desc = CATap.alloc().initStereoMixdownOfProcesses_(
                [NSNumber.numberWithUnsignedInt_(p) for p in self.processes])
        desc.setPrivate_(True)
        desc.setMuteBehavior_(0)                    # the app still plays out loud
        desc.setName_(DEVICE_NAME)
        tap = C.c_uint32(0)
        st = _ca.AudioHardwareCreateProcessTap(_objc.pyobjc_id(desc), C.byref(tap))
        if st:
            raise OSError(f"macOS refused the tap ({_status(st)})")
        self.tap = tap.value
        from Foundation import NSDictionary
        spec = NSDictionary.dictionaryWithDictionary_({
            "uid": "biz.sqrl.glim.tap." + uuid.uuid4().hex, "name": DEVICE_NAME,
            "private": 1, "stacked": 0, "tapautostart": 1,
            "taps": [{"uid": _get_str(self.tap, "tuid"), "drift": 1}]})
        dev = C.c_uint32(0)
        st = _ca.AudioHardwareCreateAggregateDevice(_objc.pyobjc_id(spec), C.byref(dev))
        if st:
            self.destroy()
            raise OSError(f"macOS refused the tap's device ({_status(st)})")
        self.device = dev.value

    def _targets(self):
        if self.target is None:
            return []
        own = os.getpid()
        return sorted(p for p, pid, bid, *_ in _processes() if bid == self.target and pid != own)

    @property
    def running_app(self):
        """The app is running (has audio processes); always True for everything."""
        return self.target is None or bool(self.processes)

    def stale(self):
        """One app's audio processes changed (a new helper, it quit or started):
        the tap needs making again."""
        return self.target is not None and self._targets() != self.processes

    def playing(self):
        """A tapped app is playing now (macOS's own flag, set even when the tap is blocked)."""
        own = os.getpid()
        return any(playing for p, pid, bid, _n, playing in _processes()
                   if pid != own and (self.target is None or bid == self.target))

    def destroy(self):
        if self.device:
            _ca.AudioHardwareDestroyAggregateDevice(self.device)
            self.device = 0
        if self.tap:
            _ca.AudioHardwareDestroyProcessTap(self.tap)
            self.tap = 0


def _status(st):
    try:
        s = struct.pack(">i", st).decode("ascii")
        return f"'{s}'" if s.isprintable() else str(st)
    except (struct.error, UnicodeDecodeError):
        return str(st)
