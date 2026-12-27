"""Ableton Link (Audio > Ableton Link, and the Modulation window; as Whorld's):
keeps time with Ableton Live and other Link apps on this computer or the
network. While the session has other apps, its tempo, beats and bars drive
Beats and the Beat LFO in place of the beat GLim hears in the music; with none,
the music's beat takes over again.

Through LinkPython-extern (Ableton's Link library, GPLv2 or later, which is why
GLim is GPL). Link aligns apps within a bar (quantum 4) but each counts bars on
its own timeline, so the count starts at Reset to 1.1, or with Start/Stop sync
at the beat where the session started playing.

When the last other app goes (a network drop), Link's own timeline carries on
at the last tempo and phase: the beat stays with it for HOLD_S while Link's
networking is restarted every RETRY_S (a peer that dropped off Wi-Fi was seen
not to come back by itself), until GIVE_UP_S. It must stay off for a moment: Link
ignores a switch off and on again at once.

read() runs on the analysis thread (Link allows capturing the session state
from any application thread); the rest on the main thread."""

import math
import threading
import time

QUANTUM = 4.0           # beats to a bar: bar lines line up with the session's
PHRASE = 128.0          # the count wraps at 32 bars (the one is kept within it)
HOLD_S = 30.0
RETRY_S = 10.0
GIVE_UP_S = 300.0
RESET_LATE_S = 0.1      # Reset to 1.1 up to this late makes the beat just gone the one (as the tracker's)


def available():
    try:
        import link  # noqa: F401
        return True
    except Exception:
        return False


class LinkBeat:
    def __init__(self):
        import link
        self._link = link.Link(120.0)       # not on the network until enabled
        self._lock = threading.Lock()
        self._one = 0.0                     # the session beat that is "the one", mod PHRASE
        self._start = None                  # when the session last started playing, as seen (Start/Stop sync)
        self.moves = 0                      # count moves (rows don't fire on them)
        self.enabled = False
        self.sync = False
        self._lost_at = 0.0                 # when the last other app went (0: not lost)
        self._retry_at = 0.0
        self._peers = 0
        self._restarting = False            # off since the last poll, to go on again at the next

    # ── Switches (main thread) ───────────────────────────────────────────────

    def set_enabled(self, on):
        self.enabled = bool(on)
        self._lost_at = 0.0
        self._restarting = False
        self._link.enabled = self.enabled

    def set_sync(self, on):
        self.sync = bool(on)
        self._link.startStopSyncEnabled = self.sync

    def close(self):
        self._link.enabled = False

    # ── State ────────────────────────────────────────────────────────────────

    @property
    def peers(self):
        return self._link.numPeers() if self.enabled else 0

    @property
    def lost(self):
        """The other apps went, and GLim is looking for them (as poll last saw it)."""
        return self._lost_at > 0

    @property
    def reconnecting(self):
        return self.enabled and self.peers == 0 and self._lost_at > 0

    @property
    def drives(self):
        """Link drives the beat: other apps in the session, or lost a moment ago."""
        if not self.enabled:
            return False
        if self.peers > 0:
            return True
        return self._lost_at > 0 and time.monotonic() - self._lost_at < HOLD_S

    @property
    def tempo(self):
        return self._link.captureSessionState().tempo()

    @property
    def playing(self):
        return self._link.captureSessionState().isPlaying()

    def poll(self):
        """Every half second (main thread): notice other apps going and coming,
        and restart Link's discovery while they're lost. True if what the
        window shows changed."""
        if not self.enabled:
            return False
        if self._restarting:                # half a second off is enough for Link to notice
            self._restarting = False
            self._link.enabled = True
            return False
        n, now = self._link.numPeers(), time.monotonic()
        changed = n != self._peers
        if n == 0 and self._peers > 0:
            self._lost_at, self._retry_at = now, now + RETRY_S
        elif n > 0:
            self._lost_at = 0.0
        self._peers = n
        if self._lost_at:
            if now - self._lost_at > GIVE_UP_S:
                self._lost_at = 0.0         # given up: "no other Link apps", plainly
                changed = True
            elif now >= self._retry_at:
                self._retry_at = now + RETRY_S
                self._link.enabled = False  # discovery again, as switching it off and on does
                self._restarting = True
        return changed

    def status(self):
        """For the Modulation window, as Whorld's."""
        if not self.enabled:
            return ""
        if self.reconnecting:
            return (f"Reconnecting… keeping the last tempo ({self.tempo:.1f} BPM)" if self.drives
                    else "Reconnecting… the beat comes from the music meanwhile")
        n = self.peers
        if n == 0:
            return "No other Link apps yet: the beat comes from the music"
        apps = "1 Link app" if n == 1 else f"{n} Link apps"
        transport = (" · playing" if self.playing else " · stopped") if self.sync else ""
        return f"{apps} · {self.tempo:.1f} BPM{transport} · the beat comes from Ableton Link"

    # ── The beat (the analysis thread) ───────────────────────────────────────

    def read(self):
        """The beat as the engine's beat dict, or None while Link doesn't drive it."""
        if not self.drives:
            return None
        s = self._link.captureSessionState()
        tempo = s.tempo()
        if self.sync and not s.isPlaying():
            return {"tempo": tempo, "locked": False, "moves": self.moves, "source": "link"}
        with self._lock:
            if self.sync:
                start = s.timeForIsPlaying()
                if start != self._start:    # Live's Play: its first bar is the one
                    self._start = start
                    self._one = math.fmod(round(s.beatAtTime(start, QUANTUM) / QUANTUM) * QUANTUM, PHRASE)
            one = self._one
        pos = s.beatAtTime(self._link.clock().micros(), QUANTUM) - one
        b = math.floor(pos + 1e-6)
        return {"tempo": tempo, "position": pos, "locked": True, "moves": self.moves,
                "bar_beat": (int(b // QUANTUM) % 32 + 1, int(b % QUANTUM) + 1), "source": "link"}

    # ── Keeping the count (main thread; True when Link took it) ─────────────

    def reset_to_one(self):
        """The next session beat is 1.1, or the last if it was under 100 ms ago."""
        if not self.drives:
            return False
        s = self._link.captureSessionState()
        beat = s.beatAtTime(self._link.clock().micros(), QUANTUM)
        since = (beat - math.floor(beat)) * 60.0 / s.tempo()
        with self._lock:
            self._one = math.fmod(math.floor(beat) if since < RESET_LATE_S else math.ceil(beat), PHRASE)
            self.moves += 1
        return True

    def nudge(self, beats):
        """By bars: the session sets the beat within the bar, so a beat's move
        is a bar that way, and half a beat is nothing."""
        if not self.drives:
            return False
        if abs(beats) >= 1:
            bars = max(int(beats / QUANTUM), 1) if beats > 0 else min(int(beats / QUANTUM), -1)
            with self._lock:
                self._one = math.fmod(math.fmod(self._one - bars * QUANTUM, PHRASE) + PHRASE, PHRASE)
                self.moves += 1
        return True
