"""Live audio for GLim (Settings > Input > Audio): an input device read with
sounddevice (PortAudio), and what shaders and modulation take from it.

Analyzer: pure numpy, fed samples, analyses every HOP samples (about 94 times a
second at 48 kHz) over the last SIZE, as Whorld's analyzer (Whorld's
AUDIO_PLAN.md; GLim's own code). It gives
- the shaders' audio rows, as Shadertoy's (a Web Audio analyser with 2048
  samples): a 512-bin spectrum (0 to a quarter of the sample rate, magnitudes
  smoothed over time, then -100 to -30 dB as 0 to 1) and a 512-sample waveform
  (0.5 is silence);
- the modulation sources, 0 to 1:
  - Level: RMS (Hann-weighted) in dB relative to a full-scale sine, -60 to 0 dB;
  - Bass 20-150 Hz, Low Mid 150-600, High Mid 600-4k, Treble 4k-16k: their
    energy, read like Level (a full-scale sine in a band reads 0 dB there);
  - Brightness: the spectral centroid, on a log scale (100 Hz to 10 kHz);
  - Hit, Kick, Hats: onsets (spectral flux, overall, bass and treble, above the
    recent median plus 4 median absolute deviations); counted (`hits`), so a
    hit between two modulation steps isn't missed;
- the beat (beat.BeatTracker): tempo, position, locked.
Gain is in dB; Auto level makes the recent peak (falling 3 dB a second) read
full scale, boosting at most AUTO_MAX_DB.

AudioInput: the device stream (a PortAudio thread puts the samples, mixed to
mono, in a ring), started and stopped from the main thread. No device chosen:
nothing runs, and shaders keep their test spectrum."""

import math
import threading
import time
from collections import deque

import numpy as np

from beat import BeatTracker

SIZE = 2048                 # samples analysed (Shadertoy's analyser)
HOP = 512                   # samples between analyses
BINS = 512                  # spectrum and waveform lengths in the texture
SMOOTH = 0.8                # Web Audio's smoothingTimeConstant
MIN_DB, MAX_DB = -100.0, -30.0
RANGE_DB = (-60.0, 0.0)     # Level and the bands: this range is 0 to 1
AUTO_MAX_DB = 40.0          # Auto level boosts at most this much
AUTO_FALL_DB_S = 3.0        # ... and lets its reference peak fall this fast
BANDS = {"bass": (20, 150), "low_mid": (150, 600), "high_mid": (600, 4000), "treble": (4000, 16000)}
SUB_BASS = (20, 60)         # the kick's own range, for the beat tracker
SOURCES = ("level", "bass", "low_mid", "high_mid", "treble", "brightness", "hit", "kick", "hats")
SOURCE_NAMES = {"level": "Level", "bass": "Bass", "low_mid": "Low Mid", "high_mid": "High Mid",
                "treble": "Treble", "brightness": "Brightness", "hit": "Hit", "kick": "Kick",
                "hats": "Hats"}
PULSES = ("hit", "kick", "hats")
# Onsets: flux above median + K * MAD over the last 0.5 s; then at least
# FOLLOW of the last hit's flux (decaying over FOLLOW_S), and apart by GAP_S
ONSET_WINDOW_S = 0.5
ONSET_K = {"hit": 4.0, "kick": 6.0, "hats": 4.0}
FOLLOW, FOLLOW_S = 0.4, 0.3
GAP_S = {"hit": 0.08, "kick": 0.18, "hats": 0.08}
ONSET_FLOOR = 1e-3          # flux below this is never a hit (silence, hiss)


def _db(x):
    return 20 * math.log10(max(x, 1e-12))


def _range01(db):
    lo, hi = RANGE_DB
    return min(max((db - lo) / (hi - lo), 0.0), 1.0)


class Analyzer:
    def __init__(self, rate=48000):
        self.rate = rate
        self.gain_db = 0.0
        self.auto = False
        self.hop_s = HOP / rate
        self._window = np.hanning(SIZE).astype(np.float32)
        self._wsum = float(self._window.sum())
        self._buf = np.zeros(SIZE, np.float32)
        self._fresh = 0                     # samples since the last hop
        self._mag = np.zeros(SIZE // 2, np.float32)
        self._log_prev = np.zeros(SIZE // 2 + 1, np.float32)
        freqs = np.fft.rfftfreq(SIZE, 1.0 / rate)
        self._freqs = freqs
        self._bands = {k: (freqs >= lo) & (freqs < hi) for k, (lo, hi) in BANDS.items()}
        self._flux_bins = {"hit": (freqs >= 20) & (freqs < 16000), "kick": self._bands["bass"],
                           "hats": self._bands["treble"]}
        self._sub_bins = (freqs >= SUB_BASS[0]) & (freqs < SUB_BASS[1])
        n = max(int(round(ONSET_WINDOW_S / self.hop_s)), 8)
        self._flux_hist = {k: deque([0.0] * n, maxlen=n) for k in PULSES}
        self._flux_last = {k: 0.0 for k in PULSES}         # the previous hop's raw flux
        self._sub_last = 0.0
        self._hit_flux = {k: 0.0 for k in PULSES}          # the last hit's flux
        self._hit_t = {k: -1e9 for k in PULSES}
        self._t = 0.0
        self._peak_db = -60.0
        self.auto_db = 0.0
        self.beat = BeatTracker(self.hop_s)
        self.spectrum = np.zeros(BINS, np.float32)
        self.wave = np.full(BINS, 0.5, np.float32)
        self.sources = {k: 0.0 for k in SOURCES}
        self.hits = {k: 0 for k in PULSES}                 # counters
        self.level_db = -120.0

    def feed(self, samples):
        """New mono samples, in order; analyses every HOP. True if any hop ran."""
        s = np.asarray(samples, np.float32)
        ran = False
        while len(s):
            take = min(HOP - self._fresh, len(s))
            self._buf = np.roll(self._buf, -take)
            self._buf[-take:] = s[:take]
            s = s[take:]
            self._fresh += take
            if self._fresh >= HOP:
                self._fresh = 0
                self._hop()
                ran = True
        return ran

    def _hop(self):
        self._t += self.hop_s
        x = self._buf
        # Level: Hann-weighted RMS, a full-scale sine reads 0 dB
        raw_db = _db(math.sqrt(float(np.dot(self._window, x * x)) / self._wsum) * math.sqrt(2))
        if self.auto:
            self._peak_db = max(raw_db, self._peak_db - AUTO_FALL_DB_S * self.hop_s, -60.0)
            self.auto_db = min(max(-self._peak_db, 0.0), AUTO_MAX_DB)
        else:
            self.auto_db = 0.0
        gain_db = self.gain_db + self.auto_db
        g = 10 ** (gain_db / 20)
        xg = x * g
        self.level_db = raw_db + gain_db
        spec = np.fft.rfft(xg * self._window)
        mag = np.abs(spec)
        # Shaders: as Web Audio's analyser (magnitudes scaled by 1/N, smoothed, then dB)
        lin = mag[:SIZE // 2] / SIZE
        self._mag = SMOOTH * self._mag + (1 - SMOOTH) * lin
        db = 20 * np.log10(np.maximum(self._mag[:BINS], 1e-12))
        self.spectrum = np.clip((db - MIN_DB) / (MAX_DB - MIN_DB), 0.0, 1.0).astype(np.float32)
        self.wave = np.clip(0.5 + 0.5 * xg[-BINS:], 0.0, 1.0).astype(np.float32)
        src = self.sources
        src["level"] = _range01(self.level_db)
        # Bands: a full-scale sine reads 0 dB (Hann: its energy is 1.5 x (N/4)^2 in the lobe)
        power = mag * mag
        for k, mask in self._bands.items():
            amp = math.sqrt(float(power[mask].sum()) / 1.5) * 4.0 / SIZE
            src[k] = _range01(_db(amp))
        total = float(power[1:].sum())
        if total > 1e-12:
            centroid = float((self._freqs[1:] * power[1:]).sum()) / total
            src["brightness"] = min(max(math.log10(max(centroid, 1.0) / 100.0) / 2.0, 0.0), 1.0)
        else:
            src["brightness"] = 0.0
        # Onsets: the rise in log-compressed magnitude, averaged over the bins and two hops
        logm = np.log1p(1000.0 * mag / SIZE).astype(np.float32)
        rise = np.maximum(logm - self._log_prev, 0.0)
        self._log_prev = logm
        fluxes = {}
        for k in PULSES:
            raw = float(rise[self._flux_bins[k]].mean())
            fluxes[k] = 0.5 * (raw + self._flux_last[k])
            self._flux_last[k] = raw
        raw_sub = float(rise[self._sub_bins].mean()) if self._sub_bins.any() else 0.0
        sub = 0.5 * (raw_sub + self._sub_last)
        self._sub_last = raw_sub
        for k in PULSES:
            f = fluxes[k]
            hist = np.fromiter(self._flux_hist[k], np.float32)
            med = float(np.median(hist))
            mad = float(np.median(np.abs(hist - med)))
            follow = self._hit_flux[k] * FOLLOW * math.exp(-(self._t - self._hit_t[k]) / FOLLOW_S)
            hit = (f > med + ONSET_K[k] * mad and f > ONSET_FLOOR and f >= follow
                   and self._t - self._hit_t[k] >= GAP_S[k] and self.level_db > RANGE_DB[0])
            self._flux_hist[k].append(f)
            if hit:
                self.hits[k] += 1
                self._hit_flux[k], self._hit_t[k] = f, self._t
            src[k] = 1.0 if hit else 0.0
        self.beat.step(fluxes["hit"] + fluxes["kick"], sub, self.level_db)


class AudioInput:
    """The chosen device's samples, mixed to mono, in a ring the analyser reads
    in order (read_new)."""

    RING_S = 1.0

    def __init__(self):
        self.device = None              # the device's name, or None
        self.error = ""                 # why it isn't running, for Settings
        self.rate = 48000
        self._stream = None
        self._ring = np.zeros(48000, np.float32)
        self._lock = threading.Lock()
        self.frames = 0                 # samples received (Settings: is it arriving?)
        self.sound_at = 0               # frames when a sample last wasn't exactly 0
        self.tap = None                 # app_audio.Tap, for sound from apps
        self._read = 0                  # samples handed to the analyser
        self.overflowed = False

    @staticmethod
    def devices():
        """The input devices' names, as sounddevice lists them (not a tap's device)."""
        try:
            import sounddevice as sd
            import app_audio
            return [d["name"] for d in sd.query_devices()
                    if d["max_input_channels"] > 0 and d["name"] != app_audio.DEVICE_NAME]
        except Exception:
            return []

    @staticmethod
    def rescan():
        """Find devices plugged in since (PortAudio's list is fixed until it's
        started again). Only while nothing is streaming."""
        try:
            import sounddevice as sd
            sd._terminate()
            sd._initialize()
        except Exception:
            pass

    def start(self, name):
        """Stream from the device called name, or an app's sound ("app:*",
        "app:<bundle id>"; app_audio.py); None stops. False, with error set,
        if it can't."""
        self.stop()
        self.device, self.error = name, ""
        if not name:
            return True
        try:
            import sounddevice as sd
            import app_audio
            if app_audio.is_app(name):
                if not app_audio.available():
                    self.error = "needs macOS 14.2 or later"
                    return False
                self.tap = app_audio.Tap(app_audio.target(name))
                self.rescan()                       # PortAudio sees the tap's device
                name = app_audio.DEVICE_NAME
            index = next((i for i, d in enumerate(sd.query_devices())
                          if d["name"] == name and d["max_input_channels"] > 0), None)
            if index is None:
                self.rescan()
                index = next((i for i, d in enumerate(sd.query_devices())
                              if d["name"] == name and d["max_input_channels"] > 0), None)
            if index is None:
                self.error = "not connected"
                return False
            info = sd.query_devices(index)
            self.rate = int(info["default_samplerate"]) or 48000
            channels = min(2, int(info["max_input_channels"]))
            with self._lock:
                self._ring = np.zeros(int(self.rate * self.RING_S), np.float32)
                self.frames = self._read = self.sound_at = 0
            self._stream = sd.InputStream(device=index, channels=channels, samplerate=self.rate,
                                          blocksize=256, dtype="float32", callback=self._callback)
            self._stream.start()
            return True
        except Exception as e:
            self._stream = None
            self.error = str(e) or type(e).__name__
            self._drop_tap()
            return False

    def stop(self):
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self._drop_tap()
        with self._lock:
            self._ring[:] = 0.0
            self._read = self.frames

    def _drop_tap(self):
        if self.tap is not None:
            self.tap.destroy()
            self.tap = None

    @property
    def silent_s(self):
        """Seconds of exact digital silence: a blocked tap (or nothing playing)."""
        return (self.frames - self.sound_at) / self.rate

    @property
    def running(self):
        return self._stream is not None and self._stream.active

    def _callback(self, data, frames, _time, status):     # PortAudio's thread
        if status.input_overflow:
            self.overflowed = True
        mono = data.mean(axis=1) if data.shape[1] > 1 else data[:, 0]
        if mono.any():
            self.sound_at = self.frames + len(mono)
        self.put(mono)

    def put(self, mono):
        """Samples in (the stream's callback; tests)."""
        with self._lock:
            n = min(len(mono), len(self._ring))
            self._ring = np.roll(self._ring, -n)
            self._ring[-n:] = mono[-n:]
            self.frames += len(mono)

    def read_new(self):
        """The samples since the last call, oldest first (at most the ring's)."""
        with self._lock:
            n = min(self.frames - self._read, len(self._ring))
            self._read = self.frames
            return self._ring[len(self._ring) - n:].copy() if n > 0 else self._ring[:0].copy()


class AudioEngine:
    """Runs on its own thread while a device is chosen: every TICK_S it feeds
    the new samples to the analyser and steps the modulation (modulation.py);
    the latest result is published whole (self.latest), for the render threads
    and the main thread to read without locks.
    latest: {"serial", "spectrum", "wave", "sources", "offsets", "beat"}, beat
    being {"tempo", "position", "at", "locked", "moves", "bar_beat", "source"}
    ("at": time.perf_counter() when position was read; NoTap's has
    "per_bar", 4 if missing, and "still": stopped, not to be carried on)."""

    TICK_S = 0.008

    def __init__(self, modulator):
        self.input = AudioInput()
        self.analyzer = Analyzer()
        self.modulator = modulator
        self.latest = None
        self.actions = []               # modulation's actions, for the main thread
        self.beat_source = None         # a function giving Link's or NoTap's beat dict, or None while it doesn't drive
        self.notap_source = None        # a function giving a NoTap hub's (levels, hit counts), or None while off
        self.keep_running = False       # run without an input too (Ableton Link or NoTap on)
        self._serial = 0
        self._thread = None
        self._stop = threading.Event()
        self._todo = []                 # beat moves from the main thread (functions of the tracker)

    gain_db = 0.0
    auto = False

    def start(self, name):
        self.stop()
        ok = self.input.start(name)
        if not (self.keep_running or (ok and name)):
            return ok                   # (an input that fails doesn't stop Link or NoTap)
        self.analyzer = Analyzer(self.input.rate)
        self.analyzer.gain_db, self.analyzer.auto = self.gain_db, self.auto
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._stop,), daemon=True)
        self._thread.start()
        return ok

    def reopen(self):
        """Open the same input again (an app's tap made anew), keeping the
        analysis and the beat unless the rate changed."""
        rate = self.input.rate
        if not self._thread:
            return self.start(self.input.device)
        ok = self.input.start(self.input.device)
        if ok and self.input.rate != rate:
            return self.start(self.input.device)
        return ok

    def set_gain(self, gain_db, auto):
        self.gain_db, self.auto = float(gain_db), bool(auto)
        self.analyzer.gain_db, self.analyzer.auto = self.gain_db, self.auto

    def beat_do(self, fn):
        """Run fn(tracker) on the analysis thread (Reset to 1.1, nudges)."""
        self._todo.append(fn)

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1)
            self._thread = None
        self.input.stop()
        self.latest = None

    def _run(self, stop):
        last = time.perf_counter()
        while not stop.is_set():
            now = time.perf_counter()
            dt, last = min(now - last, 0.25), now
            try:
                self.step(self.input.read_new(), dt)
            except Exception:
                pass
            stop.wait(self.TICK_S)

    def step(self, samples, dt):
        """Analyse the new samples and step the modulation (the thread; tests)."""
        a = self.analyzer
        while self._todo:
            self._todo.pop(0)(a.beat)
        a.feed(samples)
        bt = a.beat
        beat = {"tempo": bt.tempo, "position": bt.position, "locked": bt.locked,
                "moves": bt.moves, "bar_beat": bt.bar_beat(), "source": "music"}
        shared = self.beat_source() if self.beat_source else None
        if shared:                      # Ableton Link (while it has peers) or NoTap drives the beat
            beat.update(shared)
        beat["at"] = time.perf_counter()
        sources, hits = dict(a.sources), dict(a.hits)
        notap = self.notap_source() if self.notap_source else None
        if notap:
            sources.update(notap[0])
            hits.update(notap[1])
        offsets, actions = self.modulator.step(sources, hits, beat, dt)
        if actions:
            self.actions.extend(actions)
        self._serial += 1
        self.latest = {"serial": self._serial, "spectrum": a.spectrum, "wave": a.wave,
                       "sources": sources, "hits": hits, "offsets": offsets,
                       "beat": beat, "auto_db": a.auto_db, 
                       "input": bool(self.input.device and not self.input.error)}
