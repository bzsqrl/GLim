"""NoTap client: the show's tempo, beat and audio analysis from a NoTap hub, for any Python program.

    import notap
    hub = notap.connect(name="My visuals", output_delay_ms=45)

    # every frame
    flash = 1 - hub.beat_phase()        # 0..1 within the beat
    size = hub.band(0)                  # 0..1, bass
    if hub.onset(0): kick()             # once for each hit

One file, standard library only, Python 3.9 or later; numpy is used for fft_texture() if it is there. It finds the hub, keeps in time with
it, moves to the backup hub if there is one, and goes on at the last tempo when all hubs are gone. The network has its own thread, so
nothing here makes a render loop wait, and connect() returns at once even if there is no hub yet. Times are in microseconds.

Copyright (C) 2026 Jeff Matson. License: GPL-3.0-or-later."""
import atexit, collections, math, select, socket, struct, threading, time
from array import array
from collections import namedtuple

__version__ = "0.1.0"
__all__ = ["connect", "discover", "Hub"]
SERVICE = ("_notap", "_udp", "local")
SILENCE, SWITCH, SLEW, FADE = 1000000, 400000, 250000, 2000000      # a hub is gone; another one that sends may take its place; small corrections; analysis after the last frame


def now(): return time.perf_counter_ns() // 1000


# ---- OSC ----
def _pad(b): return b + b"\0" * (4 - len(b) % 4)


class Double(float):
    """A number to be sent with 64 bits."""


def encode(address, *args):
    tags, data = ",", b""
    for a in args:
        if isinstance(a, Double): tags += "d"; data += struct.pack(">d", a)
        elif isinstance(a, float): tags += "f"; data += struct.pack(">f", a)
        elif isinstance(a, int):
            big = not -2**31 <= a < 2**31; tags += "h" if big else "i"; data += struct.pack(">q" if big else ">i", a)
        elif isinstance(a, bytes): tags += "b"; data += struct.pack(">i", len(a)) + a + b"\0" * (-len(a) % 4)
        else: tags += "s"; data += _pad(a.encode())
    return _pad(address.encode()) + _pad(tags.encode()) + data


def decode(p, when=None):
    """[(address, args, hub time in us or None)] for a message or a bundle."""
    if p[:8] == b"#bundle\0":
        s, f = struct.unpack(">II", p[8:16]); when = s * 1000000 + round(f * 1e6 / 2**32); out, i = [], 16
        while i < len(p):
            n, = struct.unpack(">i", p[i:i+4])
            if n <= 0: raise ValueError("bad bundle")
            out += decode(p[i+4:i+4+n], when); i += 4 + n
        return out
    def text(i): e = p.index(b"\0", i); return p[i:e].decode(), (e // 4 + 1) * 4
    address, i = text(0); tags, i = text(i); args = []
    for t in tags[1:]:
        if t in "ifhd": n = 4 if t in "if" else 8; args.append(struct.unpack({"i": ">i", "f": ">f", "h": ">q", "d": ">d"}[t], p[i:i+n])[0]); i += n
        elif t == "s": s, i = text(i); args.append(s)
        elif t == "b": n, = struct.unpack(">i", p[i:i+4]); args.append(p[i+4:i+4+n]); i += 4 + (n + 3) // 4 * 4
        elif t in "TF": args.append(t == "T")
        elif t != "N": raise ValueError("unknown type " + t)
    return [(address, args, when)]


# ---- finding hubs ----
def _name(p, i):
    out, end = [], None
    for _ in range(128):
        n = p[i]
        if n >= 192: end = end or i + 2; i = (n & 63) << 8 | p[i + 1]
        elif n: out.append(p[i+1:i+1+n].decode(errors="replace")); i += n + 1
        else: return tuple(out), end or i + 1
    raise ValueError("bad name")


def _records(p):
    _, flags, nq, *n = struct.unpack(">6H", p[:12]); i = 12
    if not flags & 0x8000: return
    for _ in range(nq): _, i = _name(p, i); i += 4
    for _ in range(sum(n)):
        name, i = _name(p, i); kind, _, ttl, size = struct.unpack(">HHIH", p[i:i+10]); i += 10; yield name, kind, ttl, i, size; i += size


def discover(seconds=1.5):
    """[{name, address, port, info}], sorted by name. name is unique on the network; info holds the hub's own name, role and priority."""
    q = struct.pack(">6H", 0, 0, 1, 0, 0, 0) + b"".join(bytes([len(s)]) + s.encode() for s in SERVICE) + b"\0" + struct.pack(">HH", 12, 0x8001); socks, hubs = [], {}
    try: mine = socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError: mine = []
    try:
        for a in [None] + [a for a in mine if not a.startswith("127.")]:    # the default network, and others where the system names them
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); socks.append(s); s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255); s.bind(("", 0))
            if a: s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(a))
        start = time.monotonic(); ask = [0, .25, .75]
        while time.monotonic() - start < seconds:
            if ask and time.monotonic() - start >= ask[0]:
                ask.pop(0)
                for s in socks:
                    try: s.sendto(q, ("224.0.0.251", 5353))
                    except OSError: pass
            for s in select.select(socks, [], [], .05)[0]:
                try:
                    p, src = s.recvfrom(9000)
                    for name, kind, ttl, i, size in _records(p):
                        if name[1:] != SERVICE or not ttl: continue
                        h = hubs.setdefault(name[0], {"name": name[0], "address": src[0], "port": None, "info": {}})     # whoever answers is the hub, at an address that works from here
                        if kind == 33: h["port"], = struct.unpack(">H", p[i+4:i+6])
                        elif kind == 16:
                            j = i
                            while j < i + size: k, _, v = p[j+1:j+1+p[j]].decode(errors="replace").partition("="); h["info"][k] = v; j += p[j] + 1
                except (OSError, ValueError, IndexError, struct.error): pass
    finally:
        for s in socks: s.close()
    return sorted((h for h in hubs.values() if h["port"]), key=lambda h: h["name"])


# ---- clocks ----
class Sync:
    """The hub's time against ours, as in the core's ClientSync: the quickest of the last 16 exchanges, and the drift between the clocks."""
    def __init__(self): self.s = collections.deque(maxlen=16); self.drift = 0.; self.rtt = None; self.off = self.at = 0

    def pong(self, t0, t1, t2, t3):
        rtt = (t3 - t0) - (t2 - t1); off = ((t1 - t0) + (t2 - t3)) / 2
        if rtt < 0 or t3 < t0: return
        if self.s and abs(off - self.to_hub(t3) + t3) > 1000000 + rtt: self.s.clear(); self.drift = 0.       # the hub has started again
        self.s.append((t3, off, rtt)); s = list(self.s); self.at, self.off, self.rtt = min(s, key=lambda x: x[2]); w = [1 / (x[2] - self.rtt + 100) ** 2 for x in s]; n = sum(w)
        x = sum(q * (e[0] - self.at) for q, e in zip(w, s)) / n; y = sum(q * (e[1] - self.off) for q, e in zip(w, s)) / n; xx = sum(q * (e[0] - self.at - x) ** 2 for q, e in zip(w, s))
        if len(s) >= 8 and s[-1][0] - s[0][0] > 8000000 and xx > 0: self.drift += .2 * (max(-2e-4, min(2e-4, sum(q * (e[0] - self.at - x) * (e[1] - self.off - y) for q, e in zip(w, s)) / xx)) - self.drift)

    def to_hub(self, t): return t + self.off + self.drift * (t - self.at)
    def to_client(self, h): c = h - self.off; return h - (self.to_hub(c) - c)


class _Peer:
    """One hub that we listen to."""
    def __init__(self, to, name=""):
        self.to, self.name = to, name; self.sync = Sync(); self.begun = self.told = now(); self.sub = self.ping = 0; self.clock = self.epoch = None; self.heard = self.sent = 0
        self.tag = -1; self.asked = collections.deque(maxlen=20)       # pings of the last while: [time, answered]


_Model = namedtuple("_Model", "at beat bpm per_bar error since slew stop source confidence run")     # beat: at our time `at`; error: beats still to be slewed away
_NONE = _Model(0, 0., 0., 4, 0., 0, 1, 4 - 1e-6, "none", 0., "none")


def _at(m, t):
    if m.stop is not None: return m.stop if not m.bpm else min(m.stop, m.beat + (t - m.at) * m.bpm / 60e6)
    return m.beat + (t - m.at) * m.bpm / 60e6 + m.error * max(0., 1 - max(0, t - m.since) / m.slew)


class Hub:
    """What connect() returns. Everything may be called from any thread."""
    def __init__(self, host=None, port=None, name="", fields=("clock", "bands", "level", "onset", "info"), rate=60., output_delay_ms=0.):
        self._delay = self._own = float(output_delay_ms)      # how long after drawing the light reaches the audience; see output_delay_ms
        self.client_name = name or socket.gethostname(); self.rate = float(rate); self.error = None
        self._fields = {"clock", "info"} | set([fields] if isinstance(fields, str) else fields); self._want = (host, port); self._peers = {}; self._active = None; self._found = collections.deque(); self._looking = False; self._look = 0
        self._model = _NONE; self._values = {}; self._framed = 0; self._ever = False; self._hits = collections.defaultdict(lambda: collections.deque(maxlen=32)); self._texture = None
        self.state = {}                                 # the hub's settings by name, with the field "state"
        self._handlers = {}; self._beats = []; self._due = []; self._stop = False; self._wake = threading.Condition(); self._timer = None; self._rung = 0; self._report = now() + 1000000
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); self._sock.bind(("", 0)); self._sock.setblocking(False); self._port = self._sock.getsockname()[1]
        self._thread = threading.Thread(target=self._run, name="notap", daemon=True); self._thread.start(); atexit.register(self.close)

    @property
    def output_delay_ms(self):
        """Milliseconds from drawing to light. Set it at any time. Somebody at the hub can set it too, and the last change counts; the hub remembers its own by client name."""
        return self._delay
    @output_delay_ms.setter
    def output_delay_ms(self, ms):
        ms = float(ms)
        if ms != self._own: self._own = self._delay = ms; self._report = 0      # a program that sets the same value every frame changes nothing

    # -- read every frame --
    def beat(self):
        """Beats since the hub started counting, as the audience will see it: a whole number is on the beat, a multiple of beats_per_bar is beat 1.
        When the beat stops, this runs on to the end of the beat and waits there, so 1 - beat_phase() goes dark."""
        return _at(self._model, now() + self.output_delay_ms * 1000)
    def beat_phase(self): return self.beat() % 1
    def bar_phase(self): m = self._model; return _at(m, now() + self.output_delay_ms * 1000) / m.per_bar % 1
    def beat_in_bar(self): m = self._model; return int(_at(m, now() + self.output_delay_ms * 1000) // 1 % m.per_bar)
    @property
    def bpm(self): return self._model.bpm if self._model.stop is None else 0.
    @property
    def beats_per_bar(self): return self._model.per_bar
    @property
    def playing(self): return self._model.stop is None         # is there a beat?
    @property
    def holding(self): return self._model.run == "holding"     # the music has no beat now, and the hub goes on at the last tempo
    @property
    def source(self): return self._model.source                # detect, tap, link, midi, timecode or none
    @property
    def confidence(self): return self._model.confidence

    def _fade(self):
        late = now() - self._framed - max(SILENCE // 2, 3e6 / max(1., self.rate)); return 1. if late <= 0 else max(0., 1 - late / FADE)
    def _get(self, k, i): v = self._values.get(k); return v[i] * self._fade() if v and 0 <= i < len(v) else 0.
    def band(self, i): return self._get("bands", i)
    @property
    def bands(self): f = self._fade(); return [x * f for x in self._values.get("bands", ())]
    @property
    def level(self): return self._get("level", 0)
    @property
    def peak(self): return self._get("level", 1)
    @property
    def energy(self): return self._get("level", 2)
    @property
    def spectral(self):
        """(centroid, flux, flatness), with the field "spectral"."""
        return tuple(self._get("spectral", i) for i in range(3))
    @property
    def section(self):
        """("rising", "steady" or "falling", 1 at a drop and fading over 2 s), with the field "section"."""
        v = self._values.get("section"); return (v[0], v[1] * self._fade()) if v else ("steady", 0.)

    @property
    def drop_size(self):
        """1 at a big drop and less at a small one, fading over 2 s, with the field "section"."""
        v = self._values.get("section"); return v[2] * self._fade() if v and len(v) > 2 else 0.
    @property
    def intensity(self):
        """How intense the music is now, 0 to 1 against the last several minutes, with the field "intensity". A breakdown is low, a drop high."""
        return self._get("intensity", 0)
    @property
    def intensity_song(self):
        """The same over about the last minute, for slow changes through a set, with the field "intensity"."""
        return self._get("intensity", 1)

    @property
    def build(self):
        """Tension while the bass is away, 0 to 1, with the field "intensity". It tends to climb towards a drop, but promises none; 0 while the bass plays."""
        return self._get("build", 0)
    @property
    def build_phrase(self):
        """How far through each 8 bars since the bass left, 0 to 1, with the field "intensity". Drops are likeliest at its end."""
        return self._get("build", 1)

    def onset(self, band=None, grid=None):
        """The strength of a hit in this band (or any) since the last call, else 0. Each hit is told once, so ask in one place.
        grid: hold each hit until the next 1/grid of a beat, for example 4 for sixteenths."""
        best = 0.; t = now(); keep = []
        for q in [self._hits[band]] if band is not None else list(self._hits.values()):
            while q:
                try: hit = q.popleft()
                except IndexError: break
                if t - hit[0] > 1000000: continue                    # nobody asked for a while
                if grid and self.playing and self.beat() < math.ceil(hit[2] * grid) / grid: keep.append((q, hit)); continue
                best = max(best, hit[1], 1e-6)
        for q, hit in keep: q.append(hit)
        return best

    def fft_bytes(self):
        """1024 bytes: the spectrum (512) and the waveform (512), as Shadertoy's audio texture has them. Needs the fields "spectrum" and "wave"."""
        s, w, f = self._values.get("spectrum"), self._values.get("wave"), self._fade(); key = (s, w, round(f, 2)); old = self._texture
        if old and old[0] == key: return old[1]
        def row(v, rest):                                        # 128 values to 512, in straight lines between their middles
            if not v or len(v) != 128: return bytes([rest]) * 512
            if f < 1: v = v.translate(bytes(int(rest + (x - rest) * f + .5) for x in range(256)))
            out = bytearray(v[:1] * 512); out[510:] = v[-1:] * 2; pairs = list(zip(v, v[1:]))
            for k in range(4): out[2+k:510:4] = bytes([((7 - 2 * k) * a + (1 + 2 * k) * b + 4) >> 3 for a, b in pairs])
            return bytes(out)
        b = row(s, 0) + row(w, 128); self._texture = (key, b); return b
    def fft_texture(self):
        """The same as numbers from 0 to 1: a numpy array of 2 rows by 512, or without numpy an array of 1024 floats."""
        b = self.fft_bytes()
        try: import numpy
        except ImportError: return array("f", (x / 255 for x in b))
        return (numpy.frombuffer(b, numpy.uint8).astype(numpy.float32) / 255).reshape(2, 512)

    # -- how it is going --
    def status(self):
        """"locked"; "coasting" if every hub is gone and we go on at the last tempo; "no hub" if there was none yet."""
        p = self._active; return "locked" if p and now() - p.sent < SILENCE else "coasting" if self._ever else "no hub"
    @property
    def hub_name(self): p = self._active; return p.name if p else ""
    @property
    def address(self): p = self._active; return p.to if p else None
    @property
    def rtt_ms(self): p = self._active; return p.sync.rtt / 1000 if p and p.sync.rtt is not None else None
    @property
    def offset_ms(self): p = self._active; return p.sync.off / 1000 if p else 0.
    def hub_time(self, t=None):
        """The hub's clock at our time t (now, if left out), in microseconds. None without a hub."""
        p = self._active; return int(p.sync.to_hub(now() if t is None else t)) if p else None

    # -- things that happen by themselves; functions are called on a thread of the library, one after another --
    def on_beat(self, fn, at="beat"):
        """Call fn(beat number) on every beat, on every "bar", or every so many beats, early by the output delay."""
        with self._wake: self._beats.append((fn, at)); self._start()
    def on_event(self, address, fn):
        """Call fn(*arguments) for what is scheduled under this OSC address ("*": all, as fn(address, *arguments)), early by the output delay."""
        self._handlers.setdefault(address, []).append(fn)
        with self._wake: self._start()
        self.subscribe("schedule")
    def schedule(self, address, *args, beat=None, time=None):
        """Have every client that listens for this address do something at the same moment: at a beat number or a hub time."""
        if (beat is None) == (time is None): raise ValueError("give either a beat or a time")
        if beat is None: at = struct.pack(">q", int(time)); p = encode("/notap/schedule", address, *args); i = p.index(b","); return self._send(p[:i] + self._first(p[i:], b"h", at))
        return self.send("/notap/schedule", Double(beat), address, *args)
    @staticmethod
    def _first(p, tag, data): e = p.index(b"\0"); return _pad(p[:1] + tag + p[1:e]) + data + p[(e // 4 + 1) * 4:]      # another argument in front
    def next_bar(self, lead_ms=200):
        """The beat number of the first bar line at least this far away, for schedule()."""
        m = self._model; return math.ceil(_at(m, now() + lead_ms * 1000) / m.per_bar) * m.per_bar

    # -- control --
    def send(self, address, *args): return self._send(encode(address, *args))
    def _send(self, p): q = self._active; return bool(q) and self._out(p, q.to)      # the hub that sends; its backup copies the settings
    def control(self, what, *args):
        """control("hold", 30.) sends /notap/ctl/hold. False if there is no hub."""
        p = encode("/notap/ctl/" + what, *args)
        if what in ("takeover", "backup"): return any([self._out(p, q.to) for q in list(self._peers.values())])       # for the hub that is named, which may be the silent one
        return self._send(p)
    def tap(self): return self.control("tap")
    def downbeat(self): return self.control("downbeat")
    def subscribe(self, *fields, rate=None):
        """Ask for more fields: clock, beat, bands, level, onset, spectral, section, intensity, spectrum, wave, input, state, schedule."""
        self._fields = self._fields | set(fields); self.rate = self.rate if rate is None else float(rate)
        for p in list(self._peers.values()): p.sub = 0
    def close(self):
        if self._stop: return
        self._stop = True; atexit.unregister(self.close)
        with self._wake: self._ring()
        me = threading.current_thread()
        for t in (self._thread, self._timer):
            if t and t is not me: t.join(1)
        for p in list(self._peers.values()): self._out(encode("/notap/unsubscribe", self._port), p.to)
        self._sock.close()
    def __enter__(self): return self
    def __exit__(self, *_): self.close()

    # -- the network's thread --
    def _out(self, p, to):
        try: self._sock.sendto(p, to); return True
        except OSError as e: self.error = e; return False        # no network now; it is tried again

    def _find(self):
        host, port = self._want; out = []
        try:
            if host and host.replace(".", "").isdigit(): out = [((host, port or 7700), "")]
            else:
                hubs = discover(); hit = [h for h in hubs if not host or host.lower() in (h["name"].lower(), h["info"].get("name", "").lower())]
                hit.sort(key=lambda h: (h["info"].get("role") == "backup", h["name"])); out = [((h["address"], port or h["port"]), h["info"].get("name") or h["name"]) for h in hit[:1]]
                if host and not out: out = [((socket.gethostbyname(host), port or 7700), "")]
        except OSError as e: self.error = e
        self._found.extend(out); self._looking = False

    def _add(self, to, name=""):
        p = self._peers.get(to)
        if not p: p = self._peers[to] = _Peer(to, name)
        p.told = now(); return p

    def _run(self):
        while not self._stop:
            try: self._step()
            except Exception as e: self.error = e; time.sleep(.01)          # never let the show's clock die

    def _step(self):
        t = now(); a = self._active; alive = a and t - a.sent < SILENCE
        while self._found: self._add(*self._found.popleft())
        if not alive and not self._looking and t >= self._look and (not self._peers or all(t - p.heard > 3 * SILENCE and t - p.begun > 3 * SILENCE for p in self._peers.values())):       # also when a hub has a new address
            self._look = t + 5000000; self._looking = True; threading.Thread(target=self._find, name="notap find", daemon=True).start()
        nap = .1
        for p in list(self._peers.values()):
            if p is not a and t - p.told > 5000000 and (alive or t - p.heard > 60000000): del self._peers[p.to]; self._out(encode("/notap/unsubscribe", self._port), p.to); continue      # no longer the backup
            if t >= p.sub: p.sub = t + 3000000; self._out(encode("/notap/subscribe", self._port, self.rate, *sorted(self._fields)), p.to)
            if t >= p.ping:
                p.ping = t + (100000 if len(p.sync.s) < 4 and t - p.begun < 5000000 else 250000 if t - p.begun < 5000000 else 1000000); p.asked.append([t, False]); self._out(encode("/notap/ping", t), p.to)
            nap = min(nap, max(0, min(p.ping, p.sub) - t) / 1e6)
        if a and t >= self._report:
            self._report = t + 3000000; old = [x[1] for x in list(a.asked) if t - x[0] > 500000]
            self._out(encode("/notap/client/report", self.client_name, a.sync.off / 1000, float((a.sync.rtt or 0) / 1000), old.count(False) / max(1, len(old)), self._delay, self._own), a.to)
        if not select.select([self._sock], [], [], nap)[0]: return
        for _ in range(200):
            try: d, src = self._sock.recvfrom(65536)
            except (BlockingIOError, InterruptedError): return
            except OSError: continue                             # Windows tells here that a hub's port is closed
            t = now(); p = self._peers.get(src)
            if not p: continue
            try: messages = decode(d)
            except (ValueError, IndexError, struct.error): continue
            p.heard = t
            for m in messages: self._message(p, t, *m)

    def _message(self, p, t, address, a, when):
        if not address.startswith("/notap/"):
            if p is self._active and when is not None and self._handlers:
                with self._wake: self._due.append((p.sync.to_client(when), address, a)); self._due.sort(key=lambda x: x[0]); self._ring()
            return
        k = address[7:]
        if k == "pong":
            p.sync.pong(a[0], a[1], a[2], t)
            for x in p.asked:
                if x[0] == a[0]: x[1] = True
        elif k == "clock": self._clock(p, t, a)
        elif k in ("info", "heartbeat"): p.name = a[0]
        elif k == "partner":
            if a[4]: self._add((a[1], a[2]), a[0])
        elif p is not self._active: return
        elif k == "onset":
            hit = (t, a[1], _at(self._model, t + self.output_delay_ms * 1000)); self._hits[a[0]].append(hit)
        elif k == "client/delay":                                # from somebody at the hub; without a number: what the program chose
            v = a[0] if a else self._own
            if isinstance(v, (int, float)) and abs(v) <= 1000: self._delay = float(v); self._report = 0
        elif k == "beat": pass                                   # we work it out ourselves
        elif k.startswith("state/"): self.state[k[6:]] = a[0] if len(a) == 1 else list(a)
        else:
            if when is not None:
                if when < p.tag and p.tag - when < 1000000: return      # overtaken on the way
                p.tag = when; self._framed = t
            self._values[k] = a[0] if k in ("spectrum", "wave") else a

    def _clock(self, p, t, a):
        at, beat, bpm, per_bar, source, confidence, epoch, run = a[:8]; p.sent = t; q = self._active
        if q is not p:
            if q and t - q.sent < SWITCH: return                 # one hub at a time
            if not p.sync.s: p.ping = 0; return
        elif not p.sync.s: return
        ours = p.sync.to_client(at)
        if abs(t - ours) > 1000000: p.ping = 0; return           # it has started again: its time is not known yet
        old, jump = self._model, q is p and epoch != p.epoch; p.epoch = epoch
        if q is not p: self._active = p; self._ever = True; p.sub = 0       # its settings, too
        if run == "none" or bpm <= 0:
            if old.stop is None: b = _at(old, t); self._model = old._replace(at=t, beat=b, error=0., stop=math.floor(b) + 1 - 1e-6, source="none", confidence=0., run="none", per_bar=max(1, per_bar))
            return
        new = _Model(ours, beat, bpm, max(1, per_bar), 0., t, SLEW, None, source, confidence, run)
        if old.stop is None and not jump:
            e = _at(old, t) - _at(new, t)
            if abs(e) < .25: new = new._replace(error=e, slew=max(SLEW, 1.5 * abs(e) * 60e6 / bpm))      # never backwards
        self._model = new
        if self._timer and (jump or old.stop is not None or abs(old.bpm - bpm) > .01):
            with self._wake: self._ring()

    # -- the thread that calls functions --
    def _ring(self): self._rung += 1; self._wake.notify_all()

    def _start(self):
        if not self._timer: self._timer = threading.Thread(target=self._calls, name="notap calls", daemon=True); self._timer.start()
        self._ring()

    def _call(self, fn, *args):
        try: fn(*args)
        except Exception: import traceback; traceback.print_exc()        # theirs is broken, ours goes on

    def _calls(self):
        last, fired = None, 0
        while not self._stop:
            rung = self._rung; t = now() + self.output_delay_ms * 1000; m = self._model; nap = .1; n = None; due = []
            if m.stop is None and self._beats:
                b = _at(m, t); f = math.floor(b); beat = 60e6 / m.bpm
                if last is not None and f != last and b - f < .5 and t - fired > .4 * beat: n = f
                if n is not None: fired = t
                last = f; nap = min(nap, (f + 1 - b) * beat / 1e6)
            else: last = None
            with self._wake:
                while self._due and self._due[0][0] <= t: due.append(self._due.pop(0))
                if self._due: nap = min(nap, (self._due[0][0] - t) / 1e6)
                beats = list(self._beats)
            for _, address, a in due:
                for fn in self._handlers.get(address, ()): self._call(fn, *a)
                for fn in self._handlers.get("*", ()): self._call(fn, address, *a)
            if n is not None:
                for fn, at in beats:
                    if n % (1 if at == "beat" else m.per_bar if at == "bar" else at) == 0: self._call(fn, n)
            if due or n is not None: continue
            with self._wake:
                if not self._stop and rung == self._rung: self._wake.wait(max(.0005, nap))


def connect(host=None, port=None, **more):
    """Connect to the hub on the network, or to one by name or address. Returns at once; see Hub for the other arguments."""
    return Hub(host, port, **more)
