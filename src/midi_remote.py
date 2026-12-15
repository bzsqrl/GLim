"""MIDI remote control and MIDI Learn, as Whorld's (View > MIDI Learn, ⌥⌘L).

A mapping ties one MIDI input (a control change, or a note, on a channel) to a
target, and is kept in prefs.json under "midi" with the input chosen:

  {"input": "",                         "" = all inputs, else one by name
   "mappings": [{"input": "cc" | "note", "channel": 0-15, "number": 0-127,
                 "target": "param:3", "toggle": false}, ...]}

Targets (the user's choices, 2026-12-14): the playing shader's parameters by
position ("param:n": the nth value, numbered as OSC's /glim/param/<n>, so a
colour takes four), whatever shader plays; the Perform Bar's controls; and the
queue's places ("slot:n" plays the nth shader). Switches (Blackout, Pause, Auto
Advance, a parameter's switch) follow the input, on while a pad is held or a
controller is past half way, or with Toggle each press flips them; buttons act
on a press; a value moves with a controller (0-127 over its range) or a note's
velocity.

Learn mode: a control clicked in GLim (or a Shader menu item, or its key) is
picked; the next MIDI input maps it, replacing its mapping if it had one.
Delete removes the picked control's mappings, Esc ends the mode, as does going
full screen. In learn mode MIDI input only learns. midi_learn.py shows it."""

import queue
import time

import midi_io
from glim import prefs
from osc_remote import _set_norm

TICK_MS = 5                 # main thread: act on what came in (MIDI wants little delay)
SYNC_S = 2.0                # look for inputs plugged in or out this often

# The Perform Bar's targets: key -> (name, "switch" | "button")
CONTROLS = {
    "blackout": ("Blackout", "switch"), "pause": ("Pause", "switch"), "auto": ("Auto Advance", "switch"),
    "restart": ("Restart", "button"), "next": ("Next Shader", "button"),
    "previous": ("Previous Shader", "button"), "random": ("Random Shader", "button"),
    "go": ("Go", "button"), "cue_next": ("Cue Next", "button"), "cue_previous": ("Cue Previous", "button"),
    # Audio (the Audio menu's items, and Depth in the Modulation window; as Whorld's)
    "mod_on": ("Audio Modulation", "switch"), "mod_depth": ("Modulation Depth", "value"),
    "reset_one": ("Reset to 1.1", "button"),
    "beat_back": ("Beat Back", "button"), "beat_forward": ("Beat Forward", "button"),
    "bar_back": ("Bar Back", "button"), "bar_forward": ("Bar Forward", "button"),
    "half_back": ("Half Beat Back", "button"), "half_forward": ("Half Beat Forward", "button"),
}
NUDGES = {"beat_back": -1, "beat_forward": 1, "bar_back": -4, "bar_forward": 4,
          "half_back": -0.5, "half_forward": 0.5}
# EditorPanel.do_action's actions that learn mode picks instead of doing
ACTIONS = {("blackout",): "blackout", ("pause",): "pause", ("auto",): "auto", ("restart",): "restart",
           ("play", 1): "next", ("play", -1): "previous", ("random",): "random", ("go",): "go",
           ("cue", 1): "cue_next", ("cue", -1): "cue_previous",
           ("mod_on",): "mod_on", ("reset_one",): "reset_one",
           **{("nudge", b): k for k, b in NUDGES.items()}}


def input_text(m):
    """"CC 21", "Note 36", with " ch 2" off channel 1."""
    text = f"{'CC' if m['input'] == 'cc' else 'Note'} {m['number']}"
    return text + (f" ch {m['channel'] + 1}" if m["channel"] else "")


def _valid(m):
    return (isinstance(m, dict) and m.get("input") in ("cc", "note")
            and all(isinstance(m.get(k), int) for k in ("channel", "number"))
            and 0 <= m["channel"] <= 15 and 0 <= m["number"] <= 127 and isinstance(m.get("target"), str))


def settings():
    s = prefs.load().get("midi")
    s = s if isinstance(s, dict) else {}
    maps = [dict(m, toggle=bool(m.get("toggle"))) for m in s.get("mappings") or [] if _valid(m)]
    return {"input": s.get("input") if isinstance(s.get("input"), str) else "", "mappings": maps}


class MidiRemote:
    def __init__(self, root, editor, log):
        self.root, self.editor, self.log = root, editor, log
        s = settings()
        self.input, self.mappings = s["input"], s["mappings"]
        self.learning = False
        self.picked = None                  # the target learn mode maps next
        self.status = ""                    # what learn mode says (the Perform Bar shows it)
        self.heard = None                   # (text, when): the last input, for Settings
        self.on_change = None               # called when the mappings or learn mode change
        self._inbox = queue.SimpleQueue()
        self._down = {}                     # (input, channel, number) -> pressed (for edges)
        self._synced = 0.0
        self.inputs = midi_io.Inputs(lambda *msg: self._inbox.put(msg))
        if self.inputs.error:
            log(f"MIDI: {self.inputs.error}.")
        self._sync()
        root.after(TICK_MS, self._tick)

    # ── Inputs ───────────────────────────────────────────────────────────────

    def names(self):
        return self.inputs.names()

    def set_input(self, name):
        """"" for all inputs, else one by name (Settings > Input)."""
        self.input = name
        self._save()
        self._sync()

    def _sync(self):
        self._synced = time.monotonic()
        try:
            self.inputs.sync(lambda name: not self.input or name == self.input)
        except Exception as e:
            self.log(f"MIDI: {e}")

    def close(self):
        self.inputs.close()

    def _tick(self):
        try:
            while True:
                self._handle(*self._inbox.get_nowait())
        except queue.Empty:
            pass
        except Exception as e:
            self.log(f"MIDI: {e}")
        if time.monotonic() - self._synced >= SYNC_S:
            self._sync()
        self.root.after(TICK_MS, self._tick)

    # ── Incoming ─────────────────────────────────────────────────────────────

    def _handle(self, name, status, d1, d2):
        kind = {0xB0: "cc", 0x90: "note", 0x80: "note"}.get(status & 0xF0)
        if kind is None:
            return
        value = d2 if status & 0xF0 != 0x80 else 0
        key = (kind, status & 0x0F, d1)
        was = self._down.get(key, False)
        down = value >= 64 if kind == "cc" else value > 0
        self._down[key] = down
        m = {"input": kind, "channel": status & 0x0F, "number": d1}
        self.heard = (f"{input_text(m)} = {value}" + (f" from {name}" if name else ""), time.monotonic())
        if self.learning:
            if kind == "note" and not value:
                return                      # a pad's release: wait for the next press
            self._learn(m)
            return
        for mp in self.mappings:
            if (mp["input"], mp["channel"], mp["number"]) == key:
                self._apply(mp, kind, value, down, was)

    def _apply(self, mp, kind, value, down, was):
        ed, target = self.editor, mp["target"]
        pressed = down and not was
        if target.startswith("param:"):
            controls = ed.remote_controls()
            n = _number(target)
            if not 1 <= n <= len(controls):
                return
            ctl = controls[n - 1]
            if ctl.kind == "toggle":
                self._switch(mp, kind, down, pressed, ctl.get, ctl.set)
            elif ctl.kind == "trigger":
                if pressed:
                    ctl.set(True)
            elif kind == "cc" or value:     # a note's velocity, not its release
                _set_norm(ctl, value / 127)
        elif target.startswith("slot:"):
            if pressed:
                ed.play_slot(_number(target))
        elif target in CONTROLS:
            audio = ed.audio
            if CONTROLS[target][1] == "switch":
                get, set_ = {"blackout": (lambda: ed.blacked_out, ed.set_blackout),
                             "pause": (lambda: not ed.playing, lambda on: ed.set_playing(not on)),
                             "auto": (lambda: ed.auto, ed.set_auto),
                             "mod_on": (lambda: audio.on, audio.set_on)}[target]
                self._switch(mp, kind, down, pressed, get, set_)
            elif CONTROLS[target][1] == "value":
                if (kind == "cc" or value) and target == "mod_depth":
                    audio.set_depth(value / 127)
            elif target == "reset_one" or target in NUDGES:
                if pressed:
                    audio.reset_to_one() if target == "reset_one" else audio.nudge(NUDGES[target])
            elif pressed:
                {"restart": ed.restart, "next": lambda: ed.step_queue(1),
                 "previous": lambda: ed.step_queue(-1), "random": ed.play_random, "go": ed.go,
                 "cue_next": lambda: ed.cue_step(1), "cue_previous": lambda: ed.cue_step(-1)}[target]()

    @staticmethod
    def _switch(mp, kind, down, pressed, get, set_):
        if mp["toggle"]:
            if pressed:
                set_(not get())
        elif bool(get()) != down:
            set_(down)

    # ── Learn mode ───────────────────────────────────────────────────────────

    def set_learning(self, on):
        on = bool(on)
        if on == self.learning:
            return
        self.learning = on
        self.picked = None
        self.status = "MIDI Learn: click a control, then move a knob or press a pad (Esc ends)" if on else ""
        self._changed()

    def pick(self, target):
        """Learn mode: the target the next input maps (a click on its control)."""
        self.picked = target
        maps = self.mappings_for(target)
        self.status = (f"{self.target_name(target)}: "
                       + (f"{', '.join(map(input_text, maps))} (another input replaces it; Delete removes it)"
                          if maps else "move a knob or press a pad"))
        self._changed()

    def forget(self):
        """Delete in learn mode: the picked target's mappings go."""
        if not self.picked:
            return
        n = len(self.mappings)
        self.mappings = [m for m in self.mappings if m["target"] != self.picked]
        if len(self.mappings) != n:
            self._save()
            self.status = f"{self.target_name(self.picked)}: mapping removed"
            self._changed()

    def _learn(self, m):
        if not self.picked:
            return
        same = [x for x in self.mappings if x["target"] == self.picked]
        if same:
            same[0].update(m)               # learned again: the input changes, Toggle stays
            for x in same[1:]:
                self.mappings.remove(x)
        else:
            self.mappings.append(dict(m, target=self.picked, toggle=False))
        others = [self.target_name(x["target"]) for x in self.mappings
                  if x["target"] != self.picked
                  and (x["input"], x["channel"], x["number"]) == (m["input"], m["channel"], m["number"])]
        self.status = (f"{input_text(m)} → {self.target_name(self.picked)}"
                       + (f" (also moves {', '.join(others)})" if others else ""))
        self._save()
        self._changed()

    # ── The list (Settings > Input) ──────────────────────────────────────────

    def mappings_for(self, target):
        return [m for m in self.mappings if m["target"] == target]

    def set_toggle(self, m, on):
        m["toggle"] = bool(on)
        self._save()
        self._changed()

    def remove(self, m):
        if m in self.mappings:
            self.mappings.remove(m)
            self._save()
            self._changed()

    def remove_all(self):
        self.mappings = []
        self._save()
        self._changed()

    def target_name(self, target):
        if target in CONTROLS:
            return CONTROLS[target][0]
        n = _number(target)
        if target.startswith("slot:"):
            return f"Queue {n}"
        controls = self.editor.remote_controls()
        name = controls[n - 1].name() if 1 <= n <= len(controls) else ""
        return f"Parameter {n}" + (f" ({name})" if name else "")

    def is_switch(self, target):
        if target in CONTROLS:
            return CONTROLS[target][1] == "switch"
        if target.startswith("param:"):
            controls = self.editor.remote_controls()
            n = _number(target)
            return 1 <= n <= len(controls) and controls[n - 1].kind == "toggle"
        return False

    def _save(self):
        data = prefs.load()
        data["midi"] = {"input": self.input, "mappings": self.mappings}
        try:
            prefs.save(data)
        except OSError as e:
            self.log(f"MIDI: couldn't save the mappings ({e})")

    def _changed(self):
        if self.on_change:
            self.on_change()


def _number(target):
    try:
        return int(target.split(":", 1)[1])
    except (IndexError, ValueError):
        return 0
