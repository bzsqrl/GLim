"""The beat in the music, for audio modulation (Beats, Bars, the Beat LFO).

GLim's own code, made to behave as Whorld's beat tracker (Whorld's
AUDIO_PLAN.md, "Beat tracker"), so the sqrl apps keep time alike:

- Tempo: autocorrelation of the last 8 s of onsets (overall plus bass flux),
  every 1/3 s, over 70-180 BPM, with the echo at twice the period and a gentle
  preference for 120 BPM against half and double tempo. A new tempo must be
  seen 3 times running.
- Phase: a comb over the last 8 beats of the same onsets steers a running beat
  clock, by at most 0.15 beat a correction. A bigger error must persist for 16
  beats, with the sub-bass onsets (the kick) backing the new phase 3 to 1,
  before the clock jumps: so it rides through breakdowns.
- Beats: when the clock (shifted by the onsets' own delay) crosses a whole
  beat. They go on for 8 beats after the beat is lost or the music goes quiet,
  then stop until it locks again; the position keeps moving at the last tempo
  (for the Beat LFO).
- The count: beats are numbered from the first after locking, which is 1.1
  (bar 1, beat 1) until Reset to 1.1 moves it; nudges move it a beat, a bar or
  half a beat. Moves are counted (`moves`), so rows don't fire on one.

Pure numpy, fed once per analysis hop (BeatTracker.step), so it can be tested
with made-up music."""

import math

import numpy as np

MIN_BPM, MAX_BPM = 70.0, 180.0
HISTORY_S = 8.0
ESTIMATE_S = 1 / 3
AGREE = 3                   # a new tempo must be seen this many times running
COMB_BEATS = 8
MAX_STEER = 0.15            # beats, per correction
JUMP_AFTER = 16             # beats a bigger error must last before the clock jumps
JUMP_ERROR = 0.2            # beats: beyond this an error isn't steered, it may jump
SUB_BACKING = 3.0           # sub-bass onsets must back a jump this much
KICK_REACH_S = 0.07         # the kick's sub-bass, this long after its attack
KICK_PRESENT = 0.25         # of the recent loudest: a kick is there
OFFBEAT_BACKING = 1.5       # ... and half a beat on, to be taken over the comb's phase
CARRY_BEATS = 8             # beats go on this long after the beat is lost
QUIET_DB = -50.0
ONSET_DELAY_HOPS = 3.0      # how late the onsets are, after the sound
RESET_LATE_S = 0.1          # Reset to 1.1 this soon after a beat makes it the one
BEATS_PER_BAR = 4


class BeatTracker:
    def __init__(self, hop_s):
        self.hop_s = hop_s
        n = int(round(HISTORY_S / hop_s))
        self._env = np.zeros(n, np.float32)         # onsets, newest last
        self._sub = np.zeros(n, np.float32)         # sub-bass onsets
        self._t = 0.0
        self._next_estimate = ESTIMATE_S
        self._candidate, self._agreed = None, 0
        self.tempo = 0.0                            # BPM; 0 until found
        self._clock = None                          # the tracker's own beat count (continuous)
        self._steer = 0.0                           # a correction being applied, in beats
        self._jump = None                           # (error, beats it has lasted)
        self._lost_at = None                        # clock position when the beat was lost
        self.locked = False                         # beats are firing
        self._user = 0.0                            # the count's offset: Reset to 1.1, nudges
        self._pending_reset = False                 # Reset to 1.1 pressed before locking
        self.moves = 0                              # Reset to 1.1 and nudges, counted
        self.beats = 0                              # beats fired, counted
        self._kick = False                          # a kick in the comb's beats
        self._kickless = 0.0                        # beats without one

    # ── What it gives ────────────────────────────────────────────────────────

    @property
    def position(self):
        """Beats since the one (continuous; the one is 0), or None before a tempo
        is known."""
        if self._clock is None:
            return None
        return self._clock + self._user + ONSET_DELAY_HOPS * self.hop_s * self.tempo / 60.0

    def bar_beat(self):
        """(bar 1-32, beat 1-4) at the position, or None."""
        p = self.position
        if p is None:
            return None
        b = math.floor(p + 1e-6)
        return (b // BEATS_PER_BAR) % 32 + 1, b % BEATS_PER_BAR + 1

    # ── The count ────────────────────────────────────────────────────────────

    def reset_to_one(self):
        """Reset to 1.1: the next beat becomes bar 1, beat 1; a press just after
        a beat (RESET_LATE_S) makes that beat the one. Before locking, the count
        starts from the first beat."""
        p = self.position
        if p is None or not self.locked:
            self._pending_reset = True
            return
        since = (p - math.floor(p)) * 60.0 / self.tempo
        one = math.floor(p) if since <= RESET_LATE_S else math.floor(p) + 1
        self._move(-one)

    def nudge(self, beats):
        """The count a beat (or a bar: 4) back or on; half a beat for a beat found
        on the off-beats."""
        self._move(beats)

    def _move(self, beats):
        self._user += beats
        self.moves += 1

    # ── Each hop ─────────────────────────────────────────────────────────────

    def step(self, onset, sub_onset, level_db):
        """One analysis hop: onset strength (overall plus bass flux), the
        sub-bass's, and the level in dB."""
        self._env = np.roll(self._env, -1)
        self._env[-1] = onset
        self._sub = np.roll(self._sub, -1)
        self._sub[-1] = sub_onset
        self._t += self.hop_s
        before = self.position
        if self._clock is not None and self.tempo:
            step = self.hop_s * self.tempo / 60.0
            if self._steer:                         # apply a correction smoothly
                d = max(-step * 0.5, min(step * 0.5, self._steer))
                self._clock += d
                self._steer -= d
            self._clock += step
        if self._t >= self._next_estimate:
            self._next_estimate += ESTIMATE_S
            self._estimate(level_db)
        after = self.position
        if self.locked and before is not None and after is not None \
                and math.floor(after) > math.floor(before):
            self.beats += 1
            if self._lost_at is not None and self._clock - self._lost_at >= CARRY_BEATS:
                self.locked = False
        return self

    def _estimate(self, level_db):
        env = self._env
        filled = int(np.count_nonzero(env))
        quiet = level_db < QUIET_DB
        if filled < len(env) // 3 or quiet:
            self._lose()
            return
        bpm, strength = self._tempo(env)
        if bpm is None:
            self._lose()
            return
        if self._candidate and abs(bpm / self._candidate - 1) < 0.02:
            self._agreed += 1
            self._candidate = 0.7 * self._candidate + 0.3 * bpm
        else:
            self._candidate, self._agreed = bpm, 1
        changed = False
        if self._agreed >= AGREE and (not self.tempo or abs(self._candidate / self.tempo - 1) >= 0.02):
            self.tempo, changed = self._candidate, bool(self.tempo)
        elif self.tempo and abs(bpm / self.tempo - 1) < 0.02:
            self.tempo = 0.9 * self.tempo + 0.1 * bpm   # fine tuning toward the estimate
        if not self.tempo:
            return
        phase, sub_ratio, sure = self._phase(env)
        if phase is None:
            return
        self._kickless = 0.0 if self._kick else self._kickless + ESTIMATE_S * self.tempo / 60.0
        if not self.locked:
            if sure:                                # lock only once beat and off-beat are told apart
                self._lock(phase)
            return
        self._lost_at = None
        err = _wrap(phase - (self._clock % 1.0))
        if changed and sure:
            # a new tempo: the beat's place afresh, keeping the count
            self._clock += err
            self._steer, self._jump = 0.0, None
            self.moves += 1
        elif abs(err) <= JUMP_ERROR:
            self._jump = None
            # steered by the kick; without one (a breakdown) it coasts, unless
            # there's been none for a while (music without a kick)
            if self._kick or self._kickless >= JUMP_AFTER:
                self._steer = max(-MAX_STEER, min(MAX_STEER, err))
        else:
            if self._jump and abs(_wrap(self._jump[0] - err)) < 0.1:
                self._jump = (err, self._jump[1] + ESTIMATE_S * self.tempo / 60.0)
            else:
                self._jump = (err, 0.0)
            if self._jump[1] >= JUMP_AFTER and sub_ratio >= SUB_BACKING:
                self._clock += err
                self._jump = None
                self.moves += 1

    def _lock(self, phase):
        """The beat found (again): the clock at the comb's phase; the next beat is
        the one (1.1), unless a Reset to 1.1 was pressed meanwhile."""
        clock = (self._clock if self._clock is not None else 0.0)
        whole = math.floor(clock)
        self._clock = whole + phase
        if self._clock < clock - 0.5:
            self._clock += 1
        self._steer, self._jump, self._lost_at = 0.0, None, None
        nxt = math.floor(self._clock + ONSET_DELAY_HOPS * self.hop_s * self.tempo / 60.0) + 1
        self._user = -nxt                           # the next beat is beat 0: the one
        self._pending_reset = False
        self.locked = True
        self.moves += 1

    def _lose(self):
        if self.locked and self._lost_at is None and self._clock is not None:
            self._lost_at = self._clock

    def _tempo(self, env):
        """(BPM, strength) from the autocorrelation, or (None, 0)."""
        x = env - env.mean()
        n = len(x)
        f = np.fft.rfft(x, 2 * n)
        ac = np.fft.irfft(f * np.conj(f))[:n]
        if ac[0] <= 1e-12:
            return None, 0.0
        ac = ac / ac[0]
        rate = 1.0 / self.hop_s
        lo = int(math.floor(60.0 / MAX_BPM * rate))
        hi = int(math.ceil(60.0 / MIN_BPM * rate))
        best, best_lag = -1e9, None
        scores = {}
        for lag in range(max(lo, 2), min(hi, n // 2 - 1) + 1):
            s = ac[lag] + 0.5 * _at(ac, 2 * lag)
            bpm = 60.0 * rate / lag
            s *= math.exp(-0.5 * (math.log2(bpm / 120.0) / 1.4) ** 2)
            scores[lag] = s
            if s > best:
                best, best_lag = s, lag
        if best_lag is None or best <= 0.05:
            return None, 0.0
        # Between lags: a parabola through the peak and its neighbours
        a, b, c = scores.get(best_lag - 1, best), best, scores.get(best_lag + 1, best)
        d = a - 2 * b + c
        lag = best_lag + (0.5 * (a - c) / d if d < 0 else 0.0)
        return 60.0 * rate / lag, best

    def _phase(self, env):
        """(where the beat is now, 0-1 of a beat; the sub-bass's backing of that
        phase over the clock's; sure: beat and off-beat told apart) from a comb
        over the last COMB_BEATS beats."""
        period = 60.0 / self.tempo / self.hop_s     # hops a beat
        n = len(env)
        if period * COMB_BEATS >= n:
            return None, 0.0, False
        # onsets are a hop or two wide: the comb reads the most nearby
        wide = np.maximum(env, np.maximum(np.roll(env, 1), np.roll(env, -1)))
        steps = 64
        best, best_k = -1.0, 0
        for k in range(steps):
            frac = k / steps                        # the beat this far behind now
            s = 0.0
            for j in range(COMB_BEATS):
                x = int(round(n - 1 - (frac + j) * period))
                if 0 <= x < n:
                    s += float(wide[x])
            if s > best:
                best, best_k = s, k
        phase = best_k / steps
        reach = max(int(round(KICK_REACH_S / self.hop_s)), 1)

        def sub_at(ph):
            # the kick's sub-bass comes a little after its attack: look that far on
            total = 0.0
            for j in range(COMB_BEATS):
                x = int(round(n - 1 - (ph + j) * period))
                lo = max(x - 1, 0)
                if lo < n:
                    total += float(self._sub[lo:min(x + reach + 1, n)].max())
            return total
        # The kick over louder off-beats (hats, an off-beat bassline): of the
        # comb's phase and half a beat on, the one the sub-bass backs
        alt = (phase + 0.5) % 1.0
        on, off = sub_at(phase), sub_at(alt)
        if off > on:
            phase, on, off = alt, off, on
        # a kick in the last beats: compared with the loudest sub-bass onsets heard lately
        ref = float(np.percentile(self._sub, 99)) * COMB_BEATS
        loud = ref > 1e-6 and on > KICK_PRESENT * ref
        self._kick = loud
        sure = (not loud) or on >= OFFBEAT_BACKING * off
        if loud and not sure and phase != best_k / steps:
            phase = best_k / steps                  # not backed clearly: the comb's own
        old = (self._clock % 1.0) if self._clock is not None else phase
        sub_old = sub_at(old)
        ratio = on / sub_old if sub_old > 1e-9 else (99.0 if on > 0 else 0.0)
        return phase, ratio, sure


def _wrap(x):
    return (x + 0.5) % 1.0 - 0.5


def _at(a, i):
    return float(a[i]) if 0 <= i < len(a) else 0.0


def _interp(a, x):
    i = int(math.floor(x))
    if i < 0 or i + 1 >= len(a):
        return float(a[i]) if 0 <= i < len(a) else 0.0
    f = x - i
    # the peak nearby: onsets are a few hops wide
    return float(max(a[i], a[i + 1]) if f > 0 else a[i])
