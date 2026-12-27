"""NoTap: a hub on the network, a clock and audio analyser for live visuals.
GLim takes two things from it, each by itself (one connection serves both):
- the beat (Beat From > NoTap), in place of Ableton Link: tempo, beat and bar,
  also while the beat is stopped, and early by the display delay set for GLim on
  the hub's page. The hub has it from Link, MIDI clock, taps or the music;
- the sound (Audio > NoTap Sound): modulation sources, its level, its bands and
  a pulse for each hit in a band; and what it makes of the music, all levels:
  Drop (jumps to the drop's size, then fades in about 2 s: a row's threshold
  picks the big ones), Build (tension while the bass is away), Intensity (now)
  and Song Intensity (over about the last minute).

Through NoTap's own client library (notap.py, copied as it is from
clients/python in the notap repository: change it there). It finds the hub by
itself, moves to the backup hub, and fades the levels to 0 in about 2 s when
the hub is gone; the beat goes on at the last tempo.

The hub's bar lines are kept, but which bar is the first is GLim's own (Reset to
1.1), as with Link. When the hub's count jumps (another tempo source, "this is
the one", a hub that started again), GLim's goes on from the bar it was in; if
its bar line moved, that counts again, over a Reset to 1.1 inside the bar.

read() and read_beat() run on the analysis thread, the rest on the main thread;
nothing here waits for the network."""

import math
import threading
import time

MAX_BANDS = 8
RESET_LATE_S = 0.1      # Reset to 1.1 up to this late makes the beat just gone the one (as the tracker's)
STILL_AT = 0.99         # where in the beat a stopped beat waits, at most
JUMP_BEATS = 0.25       # the hub's count moved, rather than ran, by this much
BEAT_SOURCES = {"link": "Ableton Link", "midi": "MIDI clock", "tap": "tapped", "detect": "the music",
                "timecode": "timecode"}
LEVELS = ("notap_level",) + tuple(f"notap_band{n}" for n in range(1, MAX_BANDS + 1))
PULSES = tuple(f"notap_hit{n}" for n in range(1, MAX_BANDS + 1))
MUSIC = ("notap_drop", "notap_build", "notap_intensity", "notap_song")
SOURCES = LEVELS + PULSES + MUSIC
SOURCE_NAMES = {"notap_level": "NoTap Level",
                **{f"notap_band{n}": f"NoTap Band {n}" for n in range(1, MAX_BANDS + 1)},
                **{f"notap_hit{n}": f"NoTap Hit {n}" for n in range(1, MAX_BANDS + 1)},
                "notap_drop": "NoTap Drop", "notap_build": "NoTap Build",
                "notap_intensity": "NoTap Intensity", "notap_song": "NoTap Song Intensity"}


def _connect():
    import notap
    return notap.connect(name="GLim", fields=("bands", "level", "onset", "section", "intensity"))


class NoTapInput:
    def __init__(self, connect=_connect):
        self._connect = connect
        self._hub = None
        self._hits = {k: 0 for k in PULSES}     # counted, as the analyser's
        self._bands = 0                         # how many the hub sends (0: not known yet)
        self.enabled = False                    # the sound, as sources
        self.beat_on = False                    # the beat
        self._lock = threading.Lock()
        self._forget_beat()
        self.moves = 0                          # count moves (rows don't fire on them)

    def _forget_beat(self):
        self._one = 0.0                         # the hub's beat that is "the one"
        self._last = None                       # (time, the hub's beat, running) at the last read
        self._tempo, self._per_bar = 0.0, 4     # the last tempo, kept while the beat is stopped

    def set_enabled(self, on):
        """The sound on or off."""
        self._use(bool(on), self.beat_on)

    def set_beat(self, on):
        """The beat on or off."""
        if on and not self.beat_on:
            with self._lock:
                self._forget_beat()
        self._use(self.enabled, bool(on))

    def _use(self, sound, beat):
        if (sound or beat) and self._hub is None:
            self._hub = self._connect()
        self.enabled, self.beat_on = sound, beat
        if not (sound or beat) and self._hub is not None:
            hub, self._hub = self._hub, None
            threading.Thread(target=hub.close, daemon=True).start()    # it may take a moment

    def close(self):
        hub, self._hub = self._hub, None
        if hub:
            hub.close()

    @property
    def connected(self):
        """A hub answers now."""
        hub = self._hub
        return hub is not None and hub.status() == "locked"

    @property
    def bands(self):
        """How many bands to offer: the hub's, or all until it's known."""
        return self._bands or MAX_BANDS

    def offered(self):
        """The sources for the Modulation window's menu: none while off."""
        if not self.enabled:
            return ()
        n = self.bands
        return LEVELS[:n + 1] + PULSES[:n] + MUSIC

    def read(self):
        """(levels, hit counts) by source name, or None while off."""
        hub = self._hub
        if hub is None or not self.enabled:
            return None
        bands = hub.bands[:MAX_BANDS]
        if bands:
            self._bands = len(bands)
        levels = dict.fromkeys(LEVELS, 0.0)
        for name, v in zip(LEVELS + MUSIC, [hub.level] + (bands + [0.0] * MAX_BANDS)[:MAX_BANDS]
                           + [hub.drop_size, hub.build, hub.intensity, hub.intensity_song]):
            levels[name] = min(max(float(v), 0.0), 1.0)
        for i, name in enumerate(PULSES):
            if hub.onset(i):
                self._hits[name] += 1
        return levels, dict(self._hits)

    # ── The beat ─────────────────────────────────────────────────────────────

    def read_beat(self):
        """The beat as the engine's beat dict; None until a hub has had one (the
        music's counts meanwhile). Stopped at the hub, it stands still."""
        hub = self._hub
        if hub is None or not self.beat_on:
            return None
        now, raw, running, bpm, per = (time.monotonic(), hub.beat(), hub.playing, hub.bpm,
                                       max(int(hub.beats_per_bar), 1))
        with self._lock:
            if running and bpm > 0:
                self._tempo = bpm
            if not self._tempo:
                return None
            if per != self._per_bar:            # other bars: counted afresh
                self._per_bar, self._one, self._last = per, 0.0, None
                self.moves += 1
            if self._last:
                t, was, ran = self._last
                due = was + ((now - t) * self._tempo / 60.0 if ran and running else 0.0)
                if abs(raw - due) > JUMP_BEATS and (running or not ran):
                    bars = round((raw - due) / per) * per
                    self._one += bars                       # the same bar as before
                    if abs(raw - due - bars) > JUMP_BEATS:  # the hub's bar line moved: it's the one to follow
                        self._one = float(round(self._one / per) * per)
                    self.moves += 1
            self._last = (now, raw, running)
            pos, moves = raw - self._one, self.moves
            if not running:                     # it waits at the end of the beat: clearly before the next,
                pos = min(pos, math.floor(pos) + STILL_AT)      # which a shader's floats would round it to
            tempo = self._tempo
        b = math.floor(pos + 1e-6)
        return {"tempo": tempo, "position": pos, "locked": running, "moves": moves, "per_bar": per,
                "still": not running,
                "bar_beat": (int(b // per) % 32 + 1, int(b % per) + 1), "source": "notap"}

    def reset_to_one(self):
        """The next beat is 1.1, or the last if it was under 100 ms ago. True if NoTap's beat took it."""
        hub = self._hub
        with self._lock:
            if hub is None or not self.beat_on or not self._tempo:
                return False
            beat = hub.beat()
            late = (beat - math.floor(beat)) * 60.0 / self._tempo < RESET_LATE_S
            self._one = float(math.floor(beat) if late else math.ceil(beat))
            self.moves += 1
        return True

    def nudge(self, beats):
        """By bars, as with Link: the hub sets the beat within the bar."""
        with self._lock:
            if self._hub is None or not self.beat_on or not self._tempo:
                return False
            if abs(beats) >= 1:
                bars = max(int(beats / 4), 1) if beats > 0 else min(int(beats / 4), -1)
                self._one -= bars * self._per_bar
                self.moves += 1
        return True

    def beat_status(self):
        """For the Modulation window's Beat from row."""
        hub = self._hub
        if hub is None or not self.beat_on:
            return ""
        s = hub.status()
        if s == "no hub":
            return "Looking for a NoTap hub… the beat comes from the music meanwhile"
        if s != "locked":
            return f"The NoTap hub is gone; keeping the last tempo ({self._tempo:.1f} BPM) and looking for it"
        name = hub.hub_name or "NoTap hub"
        if not hub.playing:
            return f"{name} · no beat now"
        source = BEAT_SOURCES.get(hub.source, "")
        return (f"{name} · {hub.bpm:.1f} BPM" + (f" · from {source}" if source and source != "tapped" else
                                                 " · tapped" if source else "")
                + (" · holding" if hub.holding else ""))

    # ── Showing it ───────────────────────────────────────────────────────────

    @property
    def hub_name(self):
        hub = self._hub
        return (hub.hub_name if hub else "") or "NoTap hub"

    def status(self):
        """For the Modulation window's NoTap Sound row."""
        hub = self._hub
        if hub is None or not self.enabled:
            return ""
        s = hub.status()
        if s == "no hub":
            return "Looking for a NoTap hub…"
        if s != "locked":
            return "The NoTap hub is gone; looking for it again…"
        n = f" · {self._bands} bands" if self._bands else ""
        return f"{hub.hub_name or 'NoTap hub'}{n}"
