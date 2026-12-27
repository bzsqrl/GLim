"""Audio modulation, as Whorld's (View > Modulation): rows that move the playing
shader's parameters with the sound, or run an action on a hit or a beat.

A row: {"on", "source", "target", "amount", "curve", "polarity", "threshold",
"attack", "release", "length", "unit", "shape", "phase", "offset"}.
- source: one of audio_input.SOURCES (levels 0 to 1; Hit, Kick and Hats are
  pulses: 1 at each hit, then falling with the row's release), one of a NoTap
  hub's (notap_input.SOURCES: the same, its hits being pulses), or
  - "beats": a pulse every `length` beats or bars (`unit`), `phase` of the way
    into each (degrees), from the one (Reset to 1.1);
  - "lfo", the Beat LFO: a wave (`shape`: sine, triangle, ramp_up, ramp_down,
    square) once every `length` beats or bars, at `phase`; not smoothed.
- target: "param:n", the nth parameter value of whatever shader plays (numbered
  as MIDI and OSC: a colour takes four), or an action: "next", "random",
  "restart" (on a hit, a beat, or a level crossing the threshold upwards);
- amount: -1 to 1, the share of the parameter's range added at full source;
- curve: linear, soft (square root), hard (square) or gate (on above the
  threshold); polarity: up (0 to amount) or centered (-1/2 to +1/2 of it);
- attack, release: ms, how fast the row follows the source up and down (a
  pulse rises at once);
- offset: ms, -300 to 300: beat rows fire that much later (or earlier, when
  negative), hit rows later only.

Pure: Modulator.step(sources, hits, beat, dt) gives ({n: offset}, [actions]);
the offsets are added to the parameters' values when the frame is drawn
(Previewer.mod), never to the sliders or the saved settings. Depth (0 to 1)
scales them all; Off stops them. Moves of the count (Reset to 1.1, nudges)
don't fire beat rows, except one landing just after a span starts; the Beat
LFO eases to its new place over a beat, the shorter way round. Kept in
prefs.json under "modulation"."""

import math

import notap_input
from audio_input import PULSES, SOURCES

CURVES = ("linear", "soft", "hard", "gate")
CURVE_NAMES = {"linear": "Linear", "soft": "Soft", "hard": "Hard", "gate": "Gate"}
POLARITIES = ("up", "centered")
ACTIONS = {"next": "Next Shader", "random": "Random Shader", "restart": "Restart"}
BEAT_SOURCES = ("beats", "lfo")
ALL_SOURCES = SOURCES + BEAT_SOURCES + notap_input.SOURCES
ALL_PULSES = PULSES + notap_input.PULSES
UNITS = ("beats", "bars")
SHAPES = ("sine", "triangle", "ramp_up", "ramp_down", "square")
SHAPE_NAMES = {"sine": "Sine", "triangle": "Triangle", "ramp_up": "Ramp Up", "ramp_down": "Ramp Down",
               "square": "Square"}
ACTION_GAP_S = 0.25         # a level's action doesn't fire again sooner than this
LANDING_BEATS = 0.1         # a move landing this soon after a span starts fires it
MIN_LENGTH, MAX_LENGTH = 1 / 16, 128 * 4

DEFAULT_ROW = {"on": True, "source": "bass", "target": "param:1", "amount": 0.3, "curve": "linear",
               "polarity": "up", "threshold": 0.5, "attack": 10.0, "release": 200.0,
               "length": 1.0, "unit": "beats", "shape": "sine", "phase": 0.0, "offset": 0.0}


def clean_row(r):
    """A row from prefs, with every field usable."""
    out = dict(DEFAULT_ROW)
    if isinstance(r, dict):
        out.update({k: v for k, v in r.items() if k in DEFAULT_ROW})
    out["on"] = bool(out["on"])
    if out["source"] not in ALL_SOURCES:
        out["source"] = DEFAULT_ROW["source"]
    if not (isinstance(out["target"], str) and (out["target"] in ACTIONS or out["target"].startswith("param:"))):
        out["target"] = DEFAULT_ROW["target"]
    for k, lo, hi in (("amount", -1.0, 1.0), ("threshold", 0.0, 1.0), ("attack", 0.0, 5000.0),
                      ("release", 0.0, 10000.0), ("length", MIN_LENGTH, MAX_LENGTH),
                      ("phase", 0.0, 359.999), ("offset", -300.0, 300.0)):
        try:
            v = float(out[k])
            out[k] = min(max(v, lo), hi) if math.isfinite(v) else DEFAULT_ROW[k]
        except (TypeError, ValueError):
            out[k] = DEFAULT_ROW[k]
    for k, allowed in (("curve", CURVES), ("polarity", POLARITIES), ("unit", UNITS), ("shape", SHAPES)):
        if out[k] not in allowed:
            out[k] = DEFAULT_ROW[k]
    return out


def param_number(target):
    try:
        return int(target.split(":", 1)[1]) if target.startswith("param:") else 0
    except ValueError:
        return 0


def wave(shape, c):
    """The Beat LFO's shapes, 0 to 1, at c (0 to 1 of the cycle)."""
    c %= 1.0
    if shape == "sine":
        return 0.5 - 0.5 * math.cos(2 * math.pi * c)
    if shape == "triangle":
        return 1.0 - abs(2.0 * c - 1.0)
    if shape == "ramp_up":
        return c
    if shape == "ramp_down":
        return 1.0 - c
    return 1.0 if c < 0.5 else 0.0                  # square


def span_beats(row, per_bar=4):
    return row["length"] * (per_bar if row["unit"] == "bars" else 1)


class Modulator:
    def __init__(self):
        self.on = True
        self.depth = 1.0
        self.rows = []                  # replaced whole by the main thread
        self._state = {}                # row index -> its state (dict); by index, so editing keeps it
        self._t = 0.0
        self._per_bar = 4               # beats to a bar
        self._moves = None              # the beat's move count at the last step
        self.live = {}                  # row index -> what it sends now, 0..1 (the window's meters)

    def step(self, sources, hits, beat, dt):
        """sources: name -> 0..1; hits: pulse name -> count; beat: {"tempo",
        "position" (or None), "locked", "moves", "per_bar" (4 if missing)}. Gives ({param n: offset}, [actions])."""
        self._t += dt
        self._per_bar = beat.get("per_bar") or 4
        moved = self._moves is not None and beat.get("moves") != self._moves
        self._moves = beat.get("moves")
        offsets, actions = {}, []
        state, live = {}, {}
        for i, row in enumerate(list(self.rows)):
            st = self._state.get(i)
            if st is None or st["source"] != row["source"] or st.get("span") != (
                    span_beats(row, self._per_bar), row["phase"], row["offset"]):
                st = self._fresh(row, sources, hits, beat)
            fire, y = self._row(row, st, sources, hits, beat, dt, moved)
            st["y"] = y
            live[i] = y
            if row["on"] and self.on:
                if row["target"] in ACTIONS:
                    if fire:
                        actions.append(row["target"])
                else:
                    n = param_number(row["target"])
                    if n:
                        v = (y - 0.5) if row["polarity"] == "centered" else y
                        offsets[n] = offsets.get(n, 0.0) + v * row["amount"] * self.depth
            state[i] = st
        self._state, self.live = state, live
        return offsets, actions

    # ── Each row ─────────────────────────────────────────────────────────────

    def _fresh(self, row, sources, hits, beat):
        """A new row's state: from the sound as it is (already loud isn't a hit,
        the beat already past a span's start isn't a beat)."""
        src = row["source"]
        st = {"source": src, "span": (span_beats(row, self._per_bar), row["phase"], row["offset"]), "y": 0.0,
              "last": float(sources.get(src, 0.0)), "fired": -1e9, "count": hits.get(src, 0),
              "due": [], "index": None, "glide": 0.0, "cycle": None}
        st["index"] = self._index(row, beat)
        return st

    def _row(self, row, st, sources, hits, beat, dt, moved):
        """(fire an action, the value 0..1 the row sends)."""
        src = row["source"]
        y = st["y"]
        if src == "lfo":
            return False, self._lfo(row, st, beat, dt, moved)
        fire = False
        if src == "beats":
            idx = self._index(row, beat)
            if idx is not None and beat.get("locked"):
                if moved or st["index"] is None:
                    # a move: only one landing just after a span starts fires it
                    frac = self._frac(row, beat)
                    fire = moved and frac is not None and frac * span_beats(row, self._per_bar) < LANDING_BEATS \
                        and idx != st["index"]
                elif idx > st["index"]:
                    fire = True
            st["index"] = idx
            return fire, (1.0 if fire else self._decay(y, row, dt))
        if src in ALL_PULSES:
            count = hits.get(src, 0)
            if count != st["count"]:
                delay = max(row["offset"], 0.0) / 1000.0
                st["due"].extend([self._t + delay] * max(count - st["count"], 0))
                st["count"] = count
            if st["due"] and st["due"][0] <= self._t + 1e-9:
                while st["due"] and st["due"][0] <= self._t + 1e-9:
                    st["due"].pop(0)
                return True, 1.0
            return False, self._decay(y, row, dt)
        # A level: shaped, then following it up and down
        x = float(sources.get(src, 0.0))
        shaped = self._shape(row, x)
        tau = row["attack"] if shaped > y else row["release"]
        y = shaped if tau <= 0 else y + (shaped - y) * (1 - math.exp(-dt / (tau / 1000.0)))
        if x >= row["threshold"] > st["last"] and self._t - st["fired"] >= ACTION_GAP_S:
            fire = True
            st["fired"] = self._t
        st["last"] = x
        return fire, y

    @staticmethod
    def _decay(y, row, dt):
        tau = row["release"] / 1000.0
        return 0.0 if tau <= 0 else y * math.exp(-dt / tau)

    @staticmethod
    def _shift(row, beat):
        """The row's place in beats: the position, later by its offset."""
        p = beat.get("position")
        if p is None:
            return None
        return p - row["offset"] / 1000.0 * (beat.get("tempo") or 0.0) / 60.0

    def _index(self, row, beat):
        p = self._shift(row, beat)
        if p is None:
            return None
        span = span_beats(row, self._per_bar)
        return math.floor((p - row["phase"] / 360.0 * span) / span + 1e-9)

    def _frac(self, row, beat):
        p = self._shift(row, beat)
        if p is None:
            return None
        span = span_beats(row, self._per_bar)
        q = (p - row["phase"] / 360.0 * span) / span
        return q - math.floor(q + 1e-9)

    def _lfo(self, row, st, beat, dt, moved):
        p = self._shift(row, beat)
        if p is None:
            return 0.0                              # no beat yet
        span = span_beats(row, self._per_bar)
        c = p / span - row["phase"] / 360.0
        if moved and st["cycle"] is not None:
            # ease from where it was over a beat, the shorter way round
            jump = (c - st["cycle"] + 0.5) % 1.0 - 0.5
            if abs(jump) > 1e-9:
                st["glide"] -= jump
                st["rate"] = abs(st["glide"])       # all of it over a beat
        if st["glide"]:
            tempo = beat.get("tempo") or 120.0
            fall = dt * tempo / 60.0 * st.get("rate", 1.0)
            g = st["glide"]
            st["glide"] = 0.0 if abs(g) <= fall else g - math.copysign(fall, g)
        st["cycle"] = c
        return self._shape(row, wave(row["shape"], c + st["glide"]))

    @staticmethod
    def _shape(row, x):
        c = row["curve"]
        if c == "soft":
            return math.sqrt(max(x, 0.0))
        if c == "hard":
            return x * x
        if c == "gate":
            return 1.0 if x >= row["threshold"] else 0.0
        return x
