"""Live audio and modulation, for the app: what's chosen in Settings > Input >
Audio and the Modulation window, kept in prefs.json:

  "audio":      {"device": "<name>" or null, "gain": dB, "auto": bool}
  "modulation": {"on": bool, "depth": 0-1, "rows": [modulation rows],
                 "reset_on": bool}     Audio > Reset to 1.1 When Turned On
  "beat_from":  "notap", "link" or "music"   Audio > Beat From
  "notap":      {"enabled": bool}      Audio > NoTap Sound
  "link":       {"enabled", "sync"}    enabled as Beat From is Link; Start/Stop sync

The engine (audio_input.AudioEngine) runs only while a device is chosen, or
Ableton Link or NoTap is on; nothing changes until one is. Actions from
modulation run on the main thread here (TICK_MS)."""

from glim import prefs

import app_audio
import link_beat
from link_beat import LinkBeat
import modulation as MOD
from audio_input import AudioEngine, AudioInput
from notap_input import NoTapInput

TICK_MS = 20
TAP_CHECK_TICKS = 100                   # sound from apps: checked every 2 s
LINK_POLL_TICKS = 25                    # Ableton Link's other apps: every half second
GAIN_RANGE = (-12.0, 24.0)
BEAT_FROM = {"notap": "NoTap", "link": "Ableton Link", "music": "Music"}


def _load():
    data = prefs.load()
    a = data.get("audio") if isinstance(data.get("audio"), dict) else {}
    m = data.get("modulation") if isinstance(data.get("modulation"), dict) else {}
    try:
        gain = min(max(float(a.get("gain", 0.0)), GAIN_RANGE[0]), GAIN_RANGE[1])
    except (TypeError, ValueError):
        gain = 0.0
    try:
        depth = min(max(float(m.get("depth", 1.0)), 0.0), 1.0)
    except (TypeError, ValueError):
        depth = 1.0
    device = a.get("device") if isinstance(a.get("device"), str) and a.get("device") else None
    rows = [MOD.clean_row(r) for r in m.get("rows") or [] if isinstance(r, dict)]
    return (device, gain, bool(a.get("auto", True)), m.get("on", True) is not False, depth, rows,
            bool(m.get("reset_on", False)))


class AudioControl:
    def __init__(self, root, editor, log):
        self.root, self.editor, self.log = root, editor, log
        self.modulator = MOD.Modulator()
        self.engine = AudioEngine(self.modulator)
        device, gain, auto, on, depth, rows, self.reset_on = _load()
        self.device = device
        self.engine.set_gain(gain, auto)
        self.modulator.on, self.modulator.depth, self.modulator.rows = on, depth, rows
        self.on_change = None               # the Modulation window and Settings follow
        self._tap_note, self._ticks, self._label = "", 0, ""
        # Where the beat comes from: NoTap (notap_input.py), Ableton Link (link_beat.py,
        # while the session has other apps) or the music; and the music while they have none
        saved = prefs.load()
        lk = saved.get("link")
        lk = lk if isinstance(lk, dict) else {}
        self.link = None
        if link_beat.available():
            try:
                self.link = LinkBeat()
                self.link.set_sync(bool(lk.get("sync", False)))
            except Exception as e:
                self.link = None
                log(f"Ableton Link unavailable: {e}")
        self.notap = NoTapInput()           # a NoTap hub's levels and hits, as sources
        self.engine.notap_source = self.notap.read
        self._hub_there = False
        nt = saved.get("notap")
        source = saved.get("beat_from")
        if source not in BEAT_FROM:             # before Beat From: Link's own switch
            source = "link" if lk.get("enabled") else "music"
        self.beat_from = "music"
        self._use_beat(source)
        if isinstance(nt, dict) and nt.get("enabled"):
            try:
                self.notap.set_enabled(True)
            except Exception as e:
                log(f"NoTap unavailable: {e}")
        self.engine.keep_running = self.shared
        if device:
            self.set_device(device, save=False)
        elif self.engine.keep_running:
            self.engine.start(None)
        root.after(TICK_MS, self._tick)

    # ── Input ────────────────────────────────────────────────────────────────

    @property
    def error(self):
        return self.engine.input.error

    @property
    def running(self):
        return self.engine.input.running

    def devices(self, rescan=False):
        if rescan and not self.running:
            AudioInput.rescan()
        return AudioInput.devices()

    def app_sources(self):
        """[(device key, name, playing)] for sound from apps (macOS 14.2+; else [])."""
        try:
            return app_audio.apps()
        except Exception as e:
            self.log(f"Sound from apps: {e}")
            return []

    def label(self, device=None):
        """The device as shown: an input's name, Everything the Mac plays or
        an app's name (the chosen one's kept, so it's cheap to ask often)."""
        if device is None:
            return self._label
        if not app_audio.is_app(device):
            return device or ""
        try:
            return app_audio.label(device)
        except Exception:
            return device

    @property
    def note(self):
        """For sound from apps: why it's silent, if it is (else "")."""
        tap = self.engine.input.tap
        if tap is None or not self.running:
            return ""
        if not tap.running_app:
            return "not using sound: GLim hears it once it plays"
        return self._tap_note

    def set_device(self, name, save=True):
        """Listen to the input called name; None stops (the shaders' test
        spectrum comes back)."""
        self.device = name or None
        ok = self.engine.start(self.device)
        self._tap_note = ""
        self._label = self.label(self.device or "")
        if self.device:
            self.log(f"Audio input: {self.label()}" if ok else
                     f"Audio input {self.label()} unavailable: {self.engine.input.error}")
        if save:
            self._save()
        self._changed()
        return ok

    @property
    def gain(self):
        return self.engine.gain_db

    @property
    def auto(self):
        return self.engine.auto

    def set_gain(self, gain_db=None, auto=None):
        self.engine.set_gain(self.gain if gain_db is None else gain_db, self.auto if auto is None else auto)
        self._save()

    def latest(self):
        return self.engine.latest

    def close(self):
        self.engine.stop()
        if self.link:
            self.link.close()
        self.notap.close()

    # ── Ableton Link ─────────────────────────────────────────────────────────

    @property
    def link_on(self):
        return bool(self.link and self.link.enabled)

    def beat_choices(self):
        """[(key, name)] for Beat From."""
        return [(k, v) for k, v in BEAT_FROM.items() if k != "link" or self.link]

    def _use_beat(self, source):
        """Switch the beat to source; the music if it can't be had. Only the one
        in use is on: with GLim's Link on beside NoTap, a hub that follows Link
        would take GLim for another app and keep its idle tempo."""
        if source == "link" and not self.link:
            source = "music"
        if self.link and self.link.enabled != (source == "link"):
            self.link.set_enabled(source == "link")
        try:
            self.notap.set_beat(source == "notap")
        except Exception as e:
            self.log(f"NoTap unavailable: {e}")
            source = "music"
        self.beat_from = source
        self.engine.beat_source = {"link": self.link.read if self.link else None,
                                   "notap": self.notap.read_beat}.get(source)

    def set_beat_from(self, source):
        """Audio > Beat From. With NoTap or Link the beat engine runs even
        without an input, so Beats and the Beat LFO follow them."""
        if source == self.beat_from:
            return
        self._use_beat(source)
        self._keep_running()
        self.log(f"Beat from: {BEAT_FROM[self.beat_from]}")
        self._save()
        self._changed()

    def beat_status(self):
        """For the Modulation window: how the beat's source is doing."""
        if self.beat_from == "notap":
            return self.notap.beat_status()
        if self.beat_from == "link":
            return self.link.status()
        return "" if self.device else "No audio input to hear it with"

    @property
    def shared(self):
        """Something from the network is in use: the engine runs without an input."""
        return self.link_on or self.notap_on or self.beat_from == "notap"

    def _keep_running(self):
        """After Link or NoTap is switched: without an input that works, the
        engine starts or stops with them."""
        was, self.engine.keep_running = self.engine.keep_running, self.shared
        if was == self.engine.keep_running:
            return
        if not self.device:
            self.engine.start(None)
        elif self.error:
            self.engine.start(self.device)  # tries the input again, too

    def set_link_sync(self, on):
        if self.link:
            self.link.set_sync(on)
            self._save()
            self._changed()

    # ── NoTap ────────────────────────────────────────────────────────────────

    @property
    def notap_on(self):
        return self.notap.enabled

    def set_notap(self, on):
        """Audio > NoTap Sound: a hub's level, bands, hits, drops, build and intensity as modulation sources."""
        try:
            self.notap.set_enabled(on)
        except Exception as e:
            self.log(f"NoTap unavailable: {e}")
        else:
            self.log("NoTap Sound on" if on else "NoTap Sound off")
        self._keep_running()
        self._save()
        self._changed()

    # ── Modulation ───────────────────────────────────────────────────────────

    @property
    def rows(self):
        return self.modulator.rows

    def set_rows(self, rows):
        self.modulator.rows = [MOD.clean_row(r) for r in rows]
        self._save()
        self._changed()

    def update_row(self, index, **values):
        rows = [dict(r) for r in self.modulator.rows]
        if 0 <= index < len(rows):
            rows[index].update(values)
            self.set_rows(rows)

    def add_row(self):
        rows = [dict(r) for r in self.modulator.rows]
        rows.append(dict(rows[-1]) if rows else dict(MOD.DEFAULT_ROW))
        self.set_rows(rows)

    def remove_row(self, index):
        rows = [dict(r) for r in self.modulator.rows]
        if 0 <= index < len(rows):
            del rows[index]
            self.set_rows(rows)

    @property
    def on(self):
        return self.modulator.on

    def set_on(self, on):
        """Audio > Audio Modulation (⌘', as Whorld's): all rows on or off. With
        Reset to 1.1 When Turned On, turning it on makes the next beat 1.1."""
        was = self.modulator.on
        self.modulator.on = bool(on)
        if on and not was and self.reset_on:
            self.reset_to_one()
        self._save()
        self._changed()

    def set_reset_on(self, on):
        self.reset_on = bool(on)
        self._save()

    # ── The beat ─────────────────────────────────────────────────────────────

    def beat(self):
        """{"tempo", "position", "locked", "bar_beat", "source"} or None."""
        latest = self.engine.latest
        return latest["beat"] if latest else None

    def reset_to_one(self):
        """Audio > Reset to 1.1 (⌘\\): the next beat is bar 1, beat 1."""
        shared = {"link": self.link, "notap": self.notap}.get(self.beat_from)
        if shared and shared.reset_to_one():
            return
        self.engine.beat_do(lambda bt: bt.reset_to_one())

    def nudge(self, beats):
        """Audio > Beat Back / Forward (⌘[ / ⌘]), Bar (⇧), Half Beat (⌥)."""
        shared = {"link": self.link, "notap": self.notap}.get(self.beat_from)
        if shared and shared.nudge(beats):
            return
        self.engine.beat_do(lambda bt: bt.nudge(beats))

    def set_depth(self, depth):
        self.modulator.depth = min(max(float(depth), 0.0), 1.0)
        self._save()
        self._changed()

    # ── Export / Import (the Modulation window, as Whorld's) ────────────────

    def export_data(self):
        return {"glim_modulation": 1, "on": self.modulator.on, "depth": self.modulator.depth,
                "rows": [dict(r) for r in self.modulator.rows]}

    def import_data(self, data):
        """Rows from an exported file; False if it isn't one."""
        if not isinstance(data, dict) or not isinstance(data.get("rows"), list):
            return False
        try:
            self.modulator.depth = min(max(float(data.get("depth", 1.0)), 0.0), 1.0)
        except (TypeError, ValueError):
            pass
        self.set_rows([r for r in data["rows"] if isinstance(r, dict)])
        return True

    def live(self, index):
        """A row's shaped, smoothed value now (0..1), for its meter."""
        return self.modulator.live.get(index, 0.0)

    # ── Internals ────────────────────────────────────────────────────────────

    def _check_tap(self):
        """Every 2 s with sound from apps: make one app's tap again when its
        processes change (it started, quit or opened a helper), and notice a
        tap macOS keeps silent (no permission) while the app plays."""
        tap = self.engine.input.tap
        if tap is None:
            return
        try:
            if tap.stale():
                self.engine.reopen()
                self._changed()
                return
            blocked = self.engine.input.silent_s > 2.0 and tap.playing()
        except Exception as e:
            self.log(f"Sound from apps: {e}")
            return
        note = ("hearing silence. If sound is playing, allow GLim in System Settings › Privacy & "
                "Security › Screen & System Audio Recording (System Audio Recording Only)" if blocked else "")
        if note != self._tap_note:
            self._tap_note = note
            if note:
                self.log(f"Sound from {self.label()}: {note}.")
            self._changed()

    def _tick(self):
        self._ticks += 1
        if self._ticks % TAP_CHECK_TICKS == 0:
            self._check_tap()
        if self.link and self._ticks % LINK_POLL_TICKS == 0:
            was = self.link.lost
            if self.link.poll():
                self._changed()
            if self.link.lost != was:
                self.log("Ableton Link: the other apps are gone; looking for them again" if self.link.lost else
                         "Ableton Link: found the other apps again" if self.link.peers else
                         "Ableton Link: no other apps found; no longer looking")
        if self._ticks % LINK_POLL_TICKS == 0 and self.notap.connected != self._hub_there:
            self._hub_there = not self._hub_there
            if self.notap.enabled or self.notap.beat_on:
                self.log(f"NoTap: connected to {self.notap.hub_name}" if self._hub_there else
                         "NoTap: the hub is gone; looking for it again")
        actions, self.engine.actions = self.engine.actions, []
        ed = self.editor
        for a in actions:
            try:
                {"next": lambda: ed.step_queue(1), "random": ed.play_random, "restart": ed.restart}[a]()
            except Exception as e:
                self.log(f"Modulation: {e}")
        self.root.after(TICK_MS, self._tick)

    def _save(self):
        data = prefs.load()
        data["audio"] = {"device": self.device, "gain": self.gain, "auto": self.auto}
        if self.link:
            data["link"] = {"enabled": self.link.enabled, "sync": self.link.sync}
        data["beat_from"] = self.beat_from
        data["notap"] = {"enabled": self.notap_on}
        data["modulation"] = {"on": self.modulator.on, "depth": self.modulator.depth,
                              "rows": [dict(r) for r in self.modulator.rows], "reset_on": self.reset_on}
        try:
            prefs.save(data)
        except OSError as e:
            self.log(f"Audio: couldn't save the settings ({e})")

    def _changed(self):
        if self.on_change:
            self.on_change()
