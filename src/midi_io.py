"""MIDI input from the system, with no package: CoreMIDI on macOS and WinMM on
Windows, through ctypes (the user's choice: python-rtmidi has had no release
since 2023 and no wheels for the Pythons GLim is built with).

Inputs(on_message): on_message(name, status, data1, data2) is called on a
system thread for each channel message (note off / on, poly pressure, control
change, program change, channel pressure, pitch bend; data2 is 0 for the
one-byte ones), from the inputs connected with sync(). System messages (clock,
sysex…) are dropped. Main thread: names(), sync(wanted), close().

macOS uses MIDIInputPortCreate, which Apple marks deprecated since macOS 11 in
favour of a block-based call that ctypes can't make; it still works on every
macOS GLim supports (13 on). On Windows a MIDI input can be open in one app at a
time: one another app holds can't be opened (sync() reports it)."""

import ctypes
import platform
import sys
import threading

# Data bytes after a channel message's status, by its upper nibble
_DATA_LEN = {0x80: 2, 0x90: 2, 0xA0: 2, 0xB0: 2, 0xC0: 1, 0xD0: 1, 0xE0: 2}


class Parser:
    """Bytes in, channel messages out: keeps the running status (a status byte
    left out when it repeats) and skips system messages, real-time bytes in the
    middle of a message, and system exclusive."""

    def __init__(self, emit):
        self.emit = emit
        self.status = 0
        self.data = []
        self.sysex = False

    def feed(self, data):
        for b in data:
            if b >= 0xF8:                   # real-time (clock, start, stop…): anywhere, ignored
                continue
            if b >= 0x80:
                self.sysex = b == 0xF0
                self.status = b if b < 0xF0 else 0      # system common cancels running status
                self.data = []
                continue
            if self.sysex or not self.status:
                continue
            self.data.append(b)
            if len(self.data) == _DATA_LEN[self.status & 0xF0]:
                d = self.data + [0]
                self.data = []
                self.emit(self.status, d[0], d[1])


class _Base:
    available = True
    error = ""                              # why MIDI can't be used at all ("" = it can)

    def __init__(self, on_message):
        self.on_message = on_message
        self.open_errors = {}               # name -> why it couldn't be opened

    def _parser(self, name):
        return Parser(lambda s, a, b: self.on_message(name, s, a, b))


# ── macOS: CoreMIDI ──────────────────────────────────────────────────────────

class _CoreMidi(_Base):
    _UTF8 = 0x08000100

    def __init__(self, on_message):
        super().__init__(on_message)
        cf = self.cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        mm = self.mm = ctypes.CDLL("/System/Library/Frameworks/CoreMIDI.framework/CoreMIDI")
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32)
        cf.CFStringGetCString.restype = ctypes.c_bool
        cf.CFStringGetCString.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32)
        cf.CFRelease.argtypes = (ctypes.c_void_p,)
        u32, vp = ctypes.c_uint32, ctypes.c_void_p
        self._READ = ctypes.CFUNCTYPE(None, vp, vp, vp)          # packet list, port's, connection's
        mm.MIDIClientCreate.argtypes = (vp, vp, vp, ctypes.POINTER(u32))
        mm.MIDIInputPortCreate.argtypes = (u32, vp, self._READ, vp, ctypes.POINTER(u32))
        mm.MIDIGetNumberOfSources.restype = ctypes.c_ulong
        mm.MIDIGetSource.restype = u32
        mm.MIDIGetSource.argtypes = (ctypes.c_ulong,)
        mm.MIDIPortConnectSource.argtypes = (u32, u32, vp)
        mm.MIDIPortDisconnectSource.argtypes = (u32, u32)
        mm.MIDIObjectGetStringProperty.argtypes = (u32, vp, ctypes.POINTER(vp))
        mm.MIDIObjectGetIntegerProperty.argtypes = (u32, vp, ctypes.POINTER(ctypes.c_int32))
        mm.MIDIPortDispose.argtypes = (u32,)
        mm.MIDIClientDispose.argtypes = (u32,)
        # kMIDIPropertyDisplayName and kMIDIPropertyUniqueID: their exported
        # globals read as NULL through ctypes, so the keys are made from their text
        self._name_key = self._cfstr("displayName")
        self._id_key = self._cfstr("uniqueID")
        self._arm = platform.machine() == "arm64"     # MIDIPacketNext: 4-byte aligned on ARM
        self._sources = {}                  # connection number -> (unique id, name, Parser)
        self._connected = {}                # unique id -> (endpoint, connection number)
        self._next = 1
        self._lock = threading.Lock()
        self._read = self._READ(self._received)   # kept: CoreMIDI calls it
        self.client, self.port = u32(), u32()
        status = mm.MIDIClientCreate(self._cfstr("GLim"), None, None, ctypes.byref(self.client))
        if not status:
            status = mm.MIDIInputPortCreate(self.client, self._cfstr("GLim input"), self._read, None,
                                            ctypes.byref(self.port))
        if status:
            self.available = False
            self.error = f"CoreMIDI error {status}"

    def _cfstr(self, text):
        return self.cf.CFStringCreateWithCString(None, text.encode(), self._UTF8)

    def _string(self, obj, key):
        out = ctypes.c_void_p()
        if self.mm.MIDIObjectGetStringProperty(obj, key, ctypes.byref(out)) or not out.value:
            return ""
        buf = ctypes.create_string_buffer(256)
        ok = self.cf.CFStringGetCString(out, buf, 256, self._UTF8)
        self.cf.CFRelease(out)
        return buf.value.decode(errors="replace") if ok else ""

    def _endpoints(self):
        """[(endpoint, unique id, name)] of every source now."""
        out = []
        for i in range(self.mm.MIDIGetNumberOfSources()):
            ep = self.mm.MIDIGetSource(i)
            uid = ctypes.c_int32()
            self.mm.MIDIObjectGetIntegerProperty(ep, self._id_key, ctypes.byref(uid))
            out.append((ep, uid.value, self._string(ep, self._name_key) or f"MIDI input {i + 1}"))
        return out

    def names(self):
        return [name for _ep, _uid, name in self._endpoints()] if self.available else []

    def sync(self, wanted):
        if not self.available:
            return
        now = {uid: (ep, name) for ep, uid, name in self._endpoints()}
        for uid in [u for u in self._connected if u not in now or not wanted(now[u][1])]:
            ep, n = self._connected.pop(uid)
            self.mm.MIDIPortDisconnectSource(self.port, ep)
            with self._lock:
                self._sources.pop(n, None)
        for uid, (ep, name) in now.items():
            if uid in self._connected or not wanted(name):
                continue
            n, self._next = self._next, self._next + 1
            with self._lock:
                self._sources[n] = (uid, name, self._parser(name))
            status = self.mm.MIDIPortConnectSource(self.port, ep, ctypes.c_void_p(n))
            if status:
                self.open_errors[name] = f"CoreMIDI error {status}"
                with self._lock:
                    self._sources.pop(n, None)
            else:
                self.open_errors.pop(name, None)
                self._connected[uid] = (ep, n)

    def _received(self, packets, _port_ref, conn_ref):     # CoreMIDI's thread
        try:
            with self._lock:
                source = self._sources.get(conn_ref or 0)
            if not source or not packets:
                return
            parser = source[2]
            count = ctypes.c_uint32.from_address(packets).value
            p = packets + 4
            for _ in range(min(count, 4096)):
                length = ctypes.c_uint16.from_address(p + 8).value
                parser.feed(ctypes.string_at(p + 10, length))
                p += 10 + length
                if self._arm:
                    p = (p + 3) & ~3
        except Exception:
            pass                            # never raise into CoreMIDI's thread

    def close(self):
        if not self.available:
            return
        for ep, _n in self._connected.values():
            self.mm.MIDIPortDisconnectSource(self.port, ep)
        self._connected.clear()
        self.mm.MIDIPortDispose(self.port)
        self.mm.MIDIClientDispose(self.client)
        self.available = False


# ── Windows: WinMM ───────────────────────────────────────────────────────────

class _WinMM(_Base):
    _MIM_DATA = 0x3C3
    _CALLBACK_FUNCTION = 0x30000

    class _CAPS(ctypes.Structure):
        _fields_ = [("wMid", ctypes.c_ushort), ("wPid", ctypes.c_ushort), ("vDriverVersion", ctypes.c_uint),
                    ("szPname", ctypes.c_wchar * 32), ("dwSupport", ctypes.c_ulong)]

    def __init__(self, on_message):
        super().__init__(on_message)
        w = self.w = ctypes.WinDLL("winmm")
        vp, sz = ctypes.c_void_p, ctypes.c_size_t
        self._PROC = ctypes.WINFUNCTYPE(None, vp, ctypes.c_uint, sz, sz, sz)
        w.midiInGetNumDevs.restype = ctypes.c_uint
        w.midiInGetDevCapsW.argtypes = (sz, ctypes.POINTER(self._CAPS), ctypes.c_uint)
        w.midiInOpen.argtypes = (ctypes.POINTER(vp), ctypes.c_uint, self._PROC, sz, ctypes.c_ulong)
        for fn in ("midiInStart", "midiInStop", "midiInReset", "midiInClose"):
            getattr(w, fn).argtypes = (vp,)
        self._proc = self._PROC(self._received)   # kept: WinMM calls it
        self._open = {}                     # name -> (handle, connection number)
        self._parsers = {}                  # connection number -> Parser
        self._next = 1
        self._lock = threading.Lock()

    def names(self):
        out = []
        for i in range(self.w.midiInGetNumDevs()):
            caps = self._CAPS()
            if self.w.midiInGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
                out.append(caps.szPname or f"MIDI input {i + 1}")
        return out

    def sync(self, wanted):
        names = self.names()
        for name in [n for n in self._open if n not in names or not wanted(n)]:
            self._close_one(name)
        for i, name in enumerate(names):
            if name in self._open or not wanted(name) or names.index(name) != i:
                continue                    # the first of two with one name
            n, self._next = self._next, self._next + 1
            with self._lock:
                self._parsers[n] = self._parser(name)
            h = ctypes.c_void_p()
            status = self.w.midiInOpen(ctypes.byref(h), i, self._proc, n, self._CALLBACK_FUNCTION)
            if status:
                self.open_errors[name] = ("in use by another app" if status == 4    # MMSYSERR_ALLOCATED
                                          else f"WinMM error {status}")
                with self._lock:
                    self._parsers.pop(n, None)
                continue
            self.open_errors.pop(name, None)
            self.w.midiInStart(h)
            self._open[name] = (h, n)

    def _close_one(self, name):
        h, n = self._open.pop(name)
        self.w.midiInStop(h)
        self.w.midiInReset(h)
        self.w.midiInClose(h)
        with self._lock:
            self._parsers.pop(n, None)

    def _received(self, _h, msg, instance, p1, _p2):    # WinMM's thread
        try:
            if msg != self._MIM_DATA:
                return
            with self._lock:
                parser = self._parsers.get(instance)
            status = p1 & 0xFF
            if parser and 0x80 <= status < 0xF0:    # whole messages: the unused bytes are left out
                data = bytes((status, (p1 >> 8) & 0x7F, (p1 >> 16) & 0x7F))
                parser.feed(data[:1 + _DATA_LEN[status & 0xF0]])
        except Exception:
            pass                            # never raise into WinMM's thread

    def close(self):
        for name in list(self._open):
            self._close_one(name)


class _None(_Base):
    available = False

    def __init__(self, on_message, error):
        super().__init__(on_message)
        self.error = error

    def names(self):
        return []

    def sync(self, wanted):
        pass

    def close(self):
        pass


def Inputs(on_message):
    """The system's MIDI inputs, or a stand-in saying why there are none."""
    try:
        if sys.platform == "darwin":
            return _CoreMidi(on_message)
        if sys.platform == "win32":
            return _WinMM(on_message)
        return _None(on_message, "MIDI isn't supported on this system yet")
    except Exception as e:                  # no framework / DLL: GLim runs on without MIDI
        return _None(on_message, f"MIDI unavailable ({e})")
