"""Right-hand panel of the Studio tab: live preview, channel sources and
the parameter editor. Edits are written into a settings dict (the shader's
.glim.json); changes that alter the GLSL ask the app to recompile."""
import collections
import copy
import math
import os
import random
import sys
import threading
import time
import tkinter as tk
from tkinter import colorchooser, ttk

import customtkinter as ctk
from PIL import Image, ImageTk

from glim import prefs as ffprefs
from glim import settings as S

import fast_widgets as W
import info_overlay as IO
import midi_learn
import swipe
import theme as T

PREVIEW_W, PREVIEW_H = 384, 216
PERFORM_MAX_W = 768             # Perform's picture fills its space up to 768x432 (the user's choice:
                                # a Tk image costs ~10 ms a frame of the main thread at that size)
# right-click (a two-finger tap; Control-click on macOS)
_RIGHT_CLICK = ["<Button-3>"] + (["<Button-2>", "<Control-Button-1>"] if sys.platform == "darwin" else [])
PARAMS_MIN_W = 300              # Perform: what the parameters keep beside the picture
SMALL_FPS_WITH_OUTPUT = 10      # small preview rate while the output window draws the full one
PERFORM_FPS_WITH_OUTPUT = 24    # ... and Perform's larger one
NOTE_SECONDS = 5.0              # the Perform Bar shows a changed control (or a warning) this long
AUTO_LENGTHS = (5, 10, 15, 30, 60, 120)     # right-click Auto: usual lengths, in seconds
SMALL_FPS_SENDING = 30          # ... and while only Spout / Syphon is (no window), as without output
AUTO_SECONDS = 10.0             # slideshow: default time each queue shader shows
BLACKOUT_FADE_S = 1.0           # Blackout fades to black and back over this, as Whorld's
STEP_S = 1 / 60                 # Step (⌥Space while paused): one frame
AUTO_MIN_SECONDS = 1.0
GPU_REFRESH_S = 0.25            # live GPU readout update interval (output open)
GPU_SAMPLE_S = 1.0              # Analyze with the output open (Live off): time the output this long
LIVE_RUN_S = 0.5                # Live, output closed: length of each measuring run (a reading each)
LOAD_COLOURS = (T.GREEN, T.AMBER, T.RED)   # GPU load: light / heavy / over a 60 fps frame
CHANNEL_CHOICES = ["input", "noise", "audio", "none", "file…"]
FILTER_CHOICES = ["filter", "nearest", "linear", "mipmap"]   # first entry = Shadertoy default
WRAP_CHOICES = ["wrap", "clamp", "repeat"]


def _largest(sizes):
    """The (w, h) with the most pixels."""
    return max(sizes, key=lambda s: s[0] * s[1])


def gpu_cache_key(res, values=None):
    """Key for a GPU measurement: the converted GLSL plus the param values it ran
    with (the defaults when values is None), so the queue's measurements and the
    Studio tab's share results."""
    if values is None:
        values = {i: p.default for i, p in enumerate(res.ir.params)}
    return (tuple(res.ffgl_glsl), repr(sorted(values.items())))


TOGGLE_GUARD_S = 0.3            # a toggle button ignores a second click this soon after one


def toggle_command(command):
    """For on/off buttons: ignore a second click within TOGGLE_GUARD_S, so a quick
    double click (or a bounce) doesn't switch something on and straight off again.
    (↑ / ↓ and other one-shot buttons count every click.)"""
    last = [0.0]

    def run():
        now = time.perf_counter()
        if now - last[0] >= TOGGLE_GUARD_S:
            last[0] = now
            command()
    return run


CROSSFADES = (0.0, 0.5, 1.0, 2.0, 4.0)   # Settings > General > Crossfade (seconds; 0: a cut)
CROSSFADE_SECONDS = 1.0


def crossfade_seconds():
    """The crossfade between playlist shaders, from prefs.json (Settings > General)."""
    try:
        return max(0.0, float(ffprefs.load().get("crossfade", CROSSFADE_SECONDS)))
    except (TypeError, ValueError):
        return CROSSFADE_SECONDS


class _Crossfade:
    """The shader going out, still playing on its own clock, mixed over the new
    one for `seconds` (wall time, so it ends also while paused). Its previewer is
    used only inside gpu(), and closed there when the fade ends."""

    def __init__(self, pv, res, sim_time, seconds):
        self.pv, self.res, self.time = pv, res, sim_time
        self.start, self.seconds = time.perf_counter(), seconds

    def amount(self, now):
        """How much of the old shader shows: 1 to 0, eased at both ends."""
        x = min(1.0, max(0.0, (now - self.start) / self.seconds))
        return 1.0 - x * x * (3 - 2 * x)

    def speed(self):
        for i, p in enumerate(self.res.ir.params):
            if p.kind == "speed":
                return float(self.pv.values.get(i, p.default))
        return 1.0

    def draw_over(self, pv, step, now):
        """Inside gpu(), after pv rendered its frame: the old shader's next frame
        mixed over it. False once the fade has ended (then close it)."""
        a = self.amount(now)
        if a <= 0:
            return False
        speed = self.speed()
        self.time += step * speed
        self.pv.render_frame(self.time, step * speed)
        pv.mix(self.pv, a)
        return True

    def close(self):
        try:
            self.pv.close()
        except Exception:
            pass


class RemoteControl:
    """One value of the loaded shader's parameters, for remote control
    (osc_remote.py): a slider, a switch, a trigger, a choice, or one channel of
    a colour or a point. get() / set() use the parameter's own units (an index
    for a choice); set() moves the widget too, as if it had been used."""

    def __init__(self, name, kind, get, set, bounds=lambda: (0.0, 1.0), options=(), ix=None):
        self.name = name            # function: the label shown for it
        self.ix = ix                # (parameter index, component or None): what it moves
        self.kind = kind            # range | int | toggle | trigger | choice
        self.get, self.set = get, set
        self.bounds = bounds        # function: (min, max), which the user can change
        self.options = options      # choice: the option labels


def _eye_image(kind, size=16):
    """The Blackout button's icon, as Whorld's eye: "open" (showing) or "shut"
    (faded out: the eye with a slash). Drawn at 4x and scaled down, for smooth edges."""
    from PIL import ImageDraw
    s = size * 4
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    fg = T.FG
    w = max(2, s // 12)
    # Almond outline: two arcs, and the pupil
    box = (s * 0.06, s * 0.22, s * 0.94, s * 1.18)
    d.arc(box, 200, 340, fill=fg, width=w)
    box = (s * 0.06, s * -0.18, s * 0.94, s * 0.78)
    d.arc(box, 20, 160, fill=fg, width=w)
    r = s * 0.15
    d.ellipse((s / 2 - r, s / 2 - r, s / 2 + r, s / 2 + r), fill=fg)
    if kind == "shut":
        d.line((s * 0.18, s * 0.86, s * 0.82, s * 0.14), fill=fg, width=w)
    im = im.resize((size * 2, size * 2), Image.LANCZOS)        # 2x for Retina; CTkImage scales
    return ctk.CTkImage(light_image=im, dark_image=im, size=(size, size))


def _send_image(on, size=16):
    """The Syphon / Spout button's icon. On macOS, Syphon's logo simplified for
    the Perform Bar, as Whorld's (SyphonGlyph): a rim, a ring broken into four
    arcs at the diagonals, and the lens (keep the proportions the same in both
    apps). On Windows, Spout: a dot with waves each side. In the accent's text
    colour while sending, on the lit button."""
    from PIL import ImageDraw
    s = size * 4
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    fg = T.ON_ACCENT if on else T.FG
    c = s / 2

    def ring(r, w, a0=0, a1=360):
        d.arc((c - r - w / 2, c - r - w / 2, c + r + w / 2, c + r + w / 2), a0, a1,
              fill=fg, width=int(round(w)))
    if sys.platform == "darwin":
        ring(s * 0.445, s * 0.08)                       # the rim
        for mid in (45, 135, 225, 315):                 # four arcs, gaps at top, bottom and sides
            ring(s * 0.29, s * 0.12, mid - 30, mid + 30)
        r = s * 0.13
        d.ellipse((c - r, c - r, c + r, c + r), fill=fg)    # the lens
    else:                                               # Spout, not Syphon: a dot sending both ways
        r = s * 0.1
        d.ellipse((c - r, c - r, c + r, c + r), fill=fg)
        for rad in (s * 0.28, s * 0.46):
            ring(rad, max(2, s // 14), -40, 40)
            ring(rad, max(2, s // 14), 140, 220)
    im = im.resize((size * 2, size * 2), Image.LANCZOS)
    return ctk.CTkImage(light_image=im, dark_image=im, size=(size, size))


def _tk_bg(widget):
    """The colour a CustomTkinter frame actually shows (for plain Tk children)."""
    return tk.Frame.cget(widget, "bg")


class EditorPanel(ctk.CTkFrame):
    def __init__(self, master, on_recompile, log):
        super().__init__(master, border_width=1)
        W.setup(self)
        self.on_recompile = on_recompile      # callback: settings changed in a way that needs a rebuild
        self.log = log
        self.settings = {}
        self.shader_path = None
        self.res = None
        self.previewer = None
        # Crossfades (Settings > General): the shader going out, in the small
        # picture and in the output. Set and ended inside gpu() only.
        self._fade_next = False             # set by _play_path: the next load fades
        self._xf_small = None
        self._pending_fade = None           # (res, sim_time, seconds) for _sync_output
        self.playing = True
        self._steps = 0                       # Step presses not yet drawn (while paused)
        # Blackout (⌘B, the eye): (on, level when last switched, when). Read by the
        # output thread too, so it's one tuple, replaced whole (blackout_level).
        self._blackout = (False, 0.0, 0.0)
        self.sim_time = 0.0
        self.last_tick = None
        self._photo = None
        self._input_image = None              # (w, h, rgba) for effect previews
        self._fs = None                       # fullscreen state, see "Fullscreen" below
        # Sending to other apps, by kind: "spout" (Spout / Syphon). See
        # "Spout / Syphon" below.
        self.send_on = {"spout": False}
        # Set by the app: the queue's file paths, a function converting one for
        # preview, and on_select(path, res), which loads a converted queue file
        # into the Studio tab (the output then follows, see load()).
        self.get_playlist = lambda: []
        self.convert_path = None
        self.on_select = None
        # The cue: the queue shader Go (Return) plays next, as Whorld's (None: the
        # one after the shader playing). on_marks(playing, cued) lets the Queue tab
        # mark both rows; called when either changes.
        self.cue_path = None
        self.on_marks = None
        self._marks = None
        self._queue_label_tick = 0
        self._small_visible = False         # main thread → output thread: draw the small preview
        self.gpu_cache = {}                 # gpu_cache_key → benchmark result (shared with the queue)
        self._bench_gen = 0                 # bumped to cancel a running measurement
        self._gpu_shown = 0.0
        self.gpu_live = False               # Live: time the preview (at 1080p) or the output, continuously
        self._remote = []                   # RemoteControl per parameter value (remote_controls)
        self._live_visible = False          # main thread → Live's measuring thread: the preview is showing
        # Perform (the view): a large picture, the Perform Bar under it, narrow
        # parameters. Studio: the small picture, the bar along the bottom.
        self.perform = False
        self.param_edit = False             # Studio's Edit switch: the parameters' two-line rows
        self.bar_shown = ffprefs.load().get("perform_bar", True)   # View > Show Perform Bar (⌥⌘B)
        self._loaded = {}                   # each parameter's value as loaded or last saved (right-click)
        self.pw, self.ph = PREVIEW_W, PREVIEW_H     # the picture's size now
        self._fit_job = None
        self._bar_under = True              # Perform: the bar under the picture (else along the bottom)
        self._changed = None                # (control, value, when): the bar shows it a while
        self._note = None                   # (text, colour, when): a warning the bar shows a while
        self._queue_text = ""               # the place in the playlist, in full (OSC /glim/queue)
        self._bar_shown = None
        self._fps_shown = None
        self._fps_t = 0.0
        # Live audio and modulation (audio_control.py, set by the app; Previewer.feed)
        self.audio = None
        self._mod_maps = {}                 # id(ir) -> the modulation targets of its parameters
        # MIDI (midi_remote.py, set by the app) and MIDI Learn on screen (midi_learn.py)
        self.midi = None
        self.learn = midi_learn.LearnView(self)
        # The Info Overlay (View > Show Info Overlay, `; info_overlay.py): off at launch
        self.info_on = False
        self._info_t = 0.0
        self._info_small = None             # (lines, w, h, plate) for the window's picture
        self._small_frames = collections.deque(maxlen=240)   # when it showed, without the output
        self._load_t = 0.0                  # when the shader loaded: the readout is its controls'
        self._place_text = ""               # "3 / 12": the place in the queue
        self._gpu_ms = None                 # the last GPU reading shown

        # Two columns: preview + channels on the left, parameters on the right.
        left = ctk.CTkFrame(self, fg_color="transparent")
        left.pack(side="left", fill="y", padx=(6, 4), pady=4)
        right = ctk.CTkFrame(self, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True, padx=(0, 6), pady=4)

        # ── Preview ──
        preview_hdr = ctk.CTkFrame(left, fg_color="transparent")
        preview_hdr.pack(fill="x", padx=8, pady=(8, 2))
        T.section(preview_hdr, "Preview").pack(side="left")
        self._preview_hdr = preview_hdr
        self.preview = tk.Label(left, bg="#000000", width=PREVIEW_W, height=PREVIEW_H,
                                highlightthickness=1, highlightbackground=T.BORDER)
        self.preview.pack(padx=8, pady=(0, 6))
        self._left, self._right = left, right
        # Double-click: full screen, as Whorld's (it detached until 2026-12-21)
        self.preview.bind("<Double-Button-1>", self._double_click_picture)
        # The time, and the input of an effect, in the header (Studio only)
        self.lbl_time = ctk.CTkLabel(preview_hdr, text="", width=70, anchor="e", font=T.mono(12),
                                     text_color=T.DIM)
        self.lbl_time.pack(side="right")
        self.input_menu = ctk.CTkOptionMenu(preview_hdr, values=["Test pattern", "Load image…"],
                                            width=130, command=self._input_choice)
        self._build_bar()
        # Esc in GLim also leaves fullscreen (e.g. with the output on another monitor).
        top = self.winfo_toplevel()
        top.bind("<Escape>", lambda e: self._escape_output(), add="+")
        # Ctrl+F (⌘F on macOS) toggles fullscreen while the Studio tab is showing.
        mod = "Command" if sys.platform == "darwin" else "Control"
        top.bind(f"<{mod}-f>", self._toggle_fullscreen, add="+")     # ⇧⌘F: on another display (menu)
        # The playlist keys, as Whorld's (see "Playlist keys" below), and a click
        # outside the focused slider, code box or text field takes the focus off it
        # (see _release_focus).
        self._held_keys = set()
        top.bind("<KeyPress>", self.key, add="+")
        top.bind("<KeyRelease>", lambda e: self._held_keys.discard(e.keysym), add="+")
        top.bind("<FocusOut>", lambda e: self._held_keys.clear(), add="+")
        top.bind_all("<Button-1>", self._release_focus, add="+")
        self.auto = False
        self._auto_elapsed = 0.0                # seconds the current shader has shown (while playing)
        # Studio's extras under the picture (hidden in Perform)
        self._studio_extras = extras = ctk.CTkFrame(left, fg_color="transparent")
        extras.pack(fill="x")
        # GPU load of the loaded shader (see "GPU load" below).
        W.frame(extras, bg=T.LINE, height=1).pack(fill="x", padx=8, pady=(12, 0))
        self.gpu_row = gpu_row = ctk.CTkFrame(extras, fg_color="transparent")   # the app adds Analyze
        gpu_row.pack(fill="x", padx=8, pady=(8, 0))
        bg = _tk_bg(gpu_row)
        T.section(gpu_row, "GPU").pack(side="left")
        self.gpu_bar = tk.Canvas(gpu_row, width=W.px(100), height=W.px(8), bg=T.LINE,
                                 highlightthickness=0, bd=0)
        self.gpu_bar.pack(side="left", padx=6)
        self.lbl_gpu = W.label(gpu_row, "", bg=bg, anchor="w")
        self.lbl_gpu.pack(side="left")
        self._gpu_btn_colors = (T.BUTTON, T.BUTTON_HOVER)
        self.btn_gpu_live = ctk.CTkButton(gpu_row, text="Live", width=50, fg_color=self._gpu_btn_colors[0],
                                          hover_color=self._gpu_btn_colors[1], command=toggle_command(self.toggle_gpu_live))
        self.btn_gpu_live.pack(side="right")
        W.tip(self.btn_gpu_live, "Measure the GPU's load all the time, while the shader plays (Analyze measures it once).")
        self.lbl_gpu_detail = W.label(extras, "", fg=W.DIM, bg=bg, anchor="w")
        self.lbl_gpu_detail.pack(fill="x", padx=8)

        # ── Channels (Shadertoy) ──
        self.channel_frame = ctk.CTkFrame(extras, fg_color="transparent")
        self.channel_frame.pack(fill="x", padx=8, pady=(6, 0))

        # ── Parameters ──
        hdr = ctk.CTkFrame(right, fg_color="transparent")
        hdr.pack(fill="x", padx=8, pady=(8, 0))
        T.section(hdr, "Parameters").pack(side="left")
        self._params_buttons = [
            ctk.CTkButton(hdr, text="Save Settings", width=110, command=self.save),
            ctk.CTkButton(hdr, text="Reset", width=60, command=self.reset_settings),
            ctk.CTkButton(hdr, text="Edit", width=50, command=self.toggle_param_edit)]
        for b, text in zip(self._params_buttons, (
                f"Save the parameters' values beside the shader, as it opens next time "
                f"(File › Save Settings, {W.keys('⌘S')}). A right-click on a slider goes back to them.",
                "Every parameter back to the shader's own default.",
                "Edit the parameters: rename them, keep one as a constant, change a slider's range.")):
            W.tip(b, text)
        self._pack_params_buttons()
        self.params_frame = ctk.CTkScrollableFrame(right, fg_color=T.INSET)
        self.params_frame.pack(fill="both", expand=True, padx=8, pady=(4, 8))
        self._params_bg = _tk_bg(self.params_frame)
        self.lbl_empty = ctk.CTkLabel(self.params_frame, text="Open a shader with +, or paste one and click Analyze.",
                                      text_color=T.DIM)
        self.lbl_empty.pack(pady=10)

        self._place_bar()
        self.bind("<Configure>", lambda e: self._fit_soon(), add="+")
        self.after(100, self._tick)

    # ── The Perform Bar ──────────────────────────────────────────────────────
    # As Whorld's: one thin row of the live controls, from the left: the eye
    # (Blackout), pause and restart, the output's frame rate, the shader playing
    # (or for a few seconds the control just changed, or a warning), the place in
    # the playlist (click the left number for the previous shader, the right for
    # the next), Auto (the slideshow; its line fills toward the next shader;
    # right-click for a length) and its seconds, then the outputs: Spout / Syphon,
    # the output window and fullscreen. Under the picture in Perform; along
    # the bottom in Studio, whose picture is too narrow for it.

    def _build_bar(self):
        from glim import validate as V
        bar = self.bar = ctk.CTkFrame(self, fg_color=T.ROW, border_width=1, border_color=T.BORDER,
                                      corner_radius=8)
        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.pack(fill="x", padx=4, pady=4)
        small = dict(width=32, height=28)
        # The eye: Blackout (⌘B), red while the picture is faded out (as Whorld's Perform Bar).
        self._eye_images = {kind: _eye_image(kind) for kind in ("open", "shut")}
        self.btn_blackout = ctk.CTkButton(inner, text="", image=self._eye_images["open"], **small,
                                          command=toggle_command(self.toggle_blackout))
        self.btn_blackout.pack(side="left")
        K = W.keys
        W.tip(self.btn_blackout, lambda: (
            f"Blackout: the picture is faded out. Click to fade it back (Shader › Blackout, {K('⌘B')})."
            if self.blacked_out else
            f"Blackout: fade the picture to black over a second, also in the outputs (Shader › Blackout, {K('⌘B')})."))
        self.btn_play = ctk.CTkButton(inner, text="⏸", **small, command=toggle_command(self._toggle_play))
        self.btn_play.pack(side="left", padx=(6, 0))
        W.tip(self.btn_play, lambda: (
            f"Pause (Shader › Pause, {K('⇧Space')}; Space with the pointer over the picture)."
            if self.playing else f"Paused: click to play (Shader › Pause, {K('⇧Space')}; "
            f"{K('⌥Space') if sys.platform == 'darwin' else 'Ctrl+Space'} steps a frame)."))
        self.btn_restart = ctk.CTkButton(inner, text="⟲", **small, command=self.restart)
        W.tip(self.btn_restart,
              f"Restart: the shader's time and feedback from the beginning (Shader › Restart, "
              f"{K('⇧Delete')}; Delete with the pointer over the picture)."
              ).pack(side="left", padx=(4, 0))
        self.lbl_fps = ctk.CTkLabel(inner, text="– fps", width=58, anchor="e", font=T.mono(12),
                                    text_color=T.MUTED)
        self.lbl_fps.pack(side="left", padx=(6, 0))
        W.tip(self.lbl_fps, "Frames a second the picture is drawn at.")
        # The outputs, at the right end
        right = ctk.CTkFrame(inner, fg_color="transparent")
        right.pack(side="right")
        self.send_buttons = {}
        if V.SENDER_KIND:
            # Syphon's logo, simplified, as Whorld's; named in the tip
            self._send_images = {on: _send_image(on) for on in (False, True)}
            self.send_buttons["spout"] = ctk.CTkButton(
                right, text="", image=self._send_images[False], **small,
                command=toggle_command(lambda: self.toggle_sending("spout")))
            self.send_buttons["spout"].pack(side="left", padx=(0, 6))
            out = "Syphon" if sys.platform == "darwin" else "Spout"
            W.tip(self.send_buttons["spout"],
                  f"{out}: output on or off, the picture for other apps on this computer, at 1920 × 1080 "
                  f"(View › {out} Output).")
        # ⧉ (a window over a window): the output window; ⛶: fullscreen.
        self.btn_output = ctk.CTkButton(right, text="⧉", **small, command=toggle_command(self.open_output_window))
        self.btn_output.pack(side="left", padx=(6, 0))
        self.btn_fullscreen = ctk.CTkButton(right, text="⛶", **small,
                                            command=toggle_command(self._toggle_fullscreen))
        self.btn_fullscreen.pack(side="left", padx=(4, 0))
        W.tip(self.btn_output, lambda: (
            f"The picture is detached, in its own window. Click to put it back (View › Detach, {K('⌘D')})."
            if self._output_btn_open else
            f"Detach: the picture in a window of its own, to move to a projector (View › Detach, {K('⌘D')})."))
        W.tip(self.btn_fullscreen, f"Full screen (View › Enter Full Screen, {K('⌘F')}; "
                                   "or double-click the picture; Esc returns). "
                                   f"{K('⇧⌘F')}: on another display.")
        self._output_btn_colors = (self.btn_output.cget("fg_color"), self.btn_output.cget("hover_color"))
        self._output_btn_open = False
        self._fullscreen_btn_on = False
        # Slideshow: Auto steps to the next shader every N seconds, looping the queue.
        auto = ctk.CTkFrame(inner, fg_color="transparent")
        auto.pack(side="right", padx=(0, 10))
        auto_col = ctk.CTkFrame(auto, fg_color="transparent")
        auto_col.pack(side="left")
        # ▶ / ■: Auto Advance, as Whorld's Perform Bar (where "Auto" is Automatic Quality)
        self.btn_auto = ctk.CTkButton(auto_col, text="▶", width=40, height=25,
                                      command=toggle_command(self._toggle_auto))
        self.btn_auto.pack()
        W.tip(self.btn_auto, lambda: (
            f"Auto Advance is on: the next shader every {self._fmt_seconds(self.auto_seconds)} seconds, "
            f"the line showing the time left. Click to stop (Shader › Auto Advance, {K('⇧⌘P')})."
            if self.auto else
            f"Auto Advance: the next shader every so many seconds, set beside it (Shader › Auto Advance, "
            f"{K('⇧⌘P')}). Right-click for a usual time."))
        self.auto_line = tk.Canvas(auto_col, width=W.px(40), height=3, bg=_tk_bg(auto_col),
                                   highlightthickness=0, bd=0)
        self.auto_line.pack(fill="x")
        self._auto_line = self.auto_line.create_rectangle(0, 0, 0, 3, fill=T.ACCENT, width=0)
        self._auto_btn_colors = (self.btn_auto.cget("fg_color"), self.btn_auto.cget("hover_color"))
        self._auto_menu = tk.Menu(self, tearoff=0)
        for s in AUTO_LENGTHS:
            self._auto_menu.add_command(label=f"{s} seconds", command=lambda s=s: self.set_auto_seconds(s))
        for widget in (self.btn_auto, self.btn_auto._canvas, self.btn_auto._text_label):
            for event in ("<Button-2>", "<Button-3>") if sys.platform == "darwin" else ("<Button-3>",):
                widget.bind(event, lambda e: self._auto_menu.tk_popup(e.x_root, e.y_root), add="+")
        self.auto_seconds = AUTO_SECONDS
        self.entry_auto = ctk.CTkEntry(auto, width=42, height=26, justify="right")
        self.entry_auto.insert(0, self._fmt_seconds(self.auto_seconds))
        self.entry_auto.pack(side="left", padx=(4, 0))
        W.tip(self.entry_auto, "Seconds each shader plays for with Auto Advance (at least 1; Return applies it).")
        self.entry_auto.bind("<Return>", self._apply_auto_seconds)
        self.entry_auto.bind("<KP_Enter>", self._apply_auto_seconds)
        self.entry_auto.bind("<FocusOut>", self._apply_auto_seconds)
        ctk.CTkLabel(auto, text="s", text_color=T.DIM).pack(side="left", padx=(2, 0))
        # The place in the playlist: 12 / 18 (click 12: previous, 18: next), and the cue
        place = ctk.CTkFrame(inner, fg_color="transparent")
        place.pack(side="right", padx=(0, 10))
        # The cue (▷ 7): a button that plays it, as Go (Return); shown only with a cue
        self.btn_cue = ctk.CTkButton(place, text="", width=44, height=24, font=T.ui(12), command=self.go)
        W.tip(self.btn_cue, lambda: f"Cued next: {self._cue_text() or 'none'}. Click to play it "
                                    "(Shader › Cue › Go, Return).")
        self.lbl_place_all = ctk.CTkLabel(place, text="0", font=T.mono(13), cursor="hand2")
        self.lbl_place_all.pack(side="right")
        ctk.CTkLabel(place, text=" / ", font=T.mono(13), text_color=T.DIM).pack(side="right")
        self.lbl_place_cur = ctk.CTkLabel(place, text="–", font=T.mono(13), cursor="hand2")
        self.lbl_place_cur.pack(side="right")
        self.lbl_place_cur.bind("<Button-1>", lambda e: self.step_queue(-1))
        self.lbl_place_all.bind("<Button-1>", lambda e: self.step_queue(1))
        W.tip(self.lbl_place_cur, f"The shader's place in the playlist. Click for the previous one "
                                  f"(Shader › Previous Shader, {K('⌘↑')}).")
        W.tip(self.lbl_place_all, f"How many shaders the playlist has. Click for the next one "
                                  f"(Shader › Next Shader, {K('⌘↓')}).")
        # The shader playing, or the control just changed (fills what's left)
        # width=1 (character): it fills what's left and clips a long text, so the
        # bar's width never depends on what it says.
        self.lbl_bar = W.label(inner, "", fg=T.DIM, bg=_tk_bg(inner), anchor="w", width=1)
        self.lbl_bar.pack(side="left", fill="x", expand=True, padx=(10, 6))
        # What MIDI Learn can pick here (the rest through the Shader menu and its keys)
        for w, target in ((self.btn_blackout, "blackout"), (self.btn_play, "pause"),
                          (self.btn_restart, "restart"), (self.btn_auto, "auto"),
                          (self.lbl_place_cur, "previous"), (self.lbl_place_all, "next"),
                          (self.btn_cue, "go")):
            self.learn.register(w, target)

    def _place_bar(self):
        self.bar.pack_forget()
        if not self.bar_shown:
            return
        if self.perform and self._bar_under:
            self.bar.pack(in_=self._left, after=self.preview, fill="x", padx=8, pady=(0, 6))
        else:
            self.bar.pack(side="bottom", fill="x", padx=10, pady=(0, 6), before=self._left)

    def set_bar_shown(self, on):
        """View > Show Perform Bar (⌥⌘B), as Whorld's: kept for the next launch."""
        self.bar_shown = bool(on)
        data = ffprefs.load()
        data["perform_bar"] = self.bar_shown
        ffprefs.save(data)
        self._place_bar()
        if self.perform:
            self._fit_soon()

    def set_perform(self, on):
        """Perform's layout (on) or Studio's."""
        on = bool(on)
        if on == self.perform:
            return
        self.perform = on
        if on:
            self._preview_hdr.pack_forget()
            self._studio_extras.pack_forget()
            for b in self._params_buttons:
                b.pack_forget()
        else:
            self._preview_hdr.pack(fill="x", padx=8, pady=(8, 2), before=self.preview)
            self._studio_extras.pack(fill="x")
            self._pack_params_buttons()
        self.preview.pack_configure(pady=(8 if on else 0, 6))
        # No outline round Perform's picture: on macOS, Tk draws a Label's highlight
        # wrongly round a large, often-changing image (thin dark lines across it).
        self.preview.configure(highlightthickness=0 if on else 1)
        self._place_bar()
        if self.res:
            self._build_params()            # narrow rows in Perform
        if on:
            self._fit_soon()
        else:
            self._set_preview_size(PREVIEW_W, PREVIEW_H)

    def _fit_soon(self):
        if self.perform and not self._fit_job:
            self._fit_job = self.after(120, self._fit_picture)

    def _fit_picture(self):
        """Perform: the largest 16:9 picture that fits beside the parameters and
        above the bar, up to PERFORM_MAX_W."""
        self._fit_job = None
        if not self.perform:
            return
        w_avail = self.winfo_width() - W.px(PARAMS_MIN_W) - 40
        h_avail = self.winfo_height() - (self.bar.winfo_reqheight() if self.bar_shown else 0) - 40
        w = min(PERFORM_MAX_W, w_avail, int(h_avail * 16 / 9))
        w = max(PREVIEW_W, w - w % 16)
        self._set_preview_size(w, w * 9 // 16)
        # Under the picture if it fits there beside the parameters (as Whorld's);
        # in a small window, along the bottom, so the parameters keep their room.
        under = self.bar.winfo_reqwidth() + 16 <= w_avail
        if under != self._bar_under:
            self._bar_under = under
            self._place_bar()

    def _set_preview_size(self, w, h):
        if (w, h) == (self.pw, self.ph):
            return
        self.pw, self.ph = w, h
        # A black image of the new size at once: with no image, a Label reads width
        # and height as characters, and would ask for a huge area meanwhile.
        self._photo = ImageTk.PhotoImage(Image.new("RGB", (w, h), (0, 0, 0)))
        self.preview.configure(image=self._photo, width=w, height=h)
        if self.previewer:
            from glim import validate as V
            with V.gpu():
                self.previewer.resize(w, h)

    def _small_fps(self):
        return PERFORM_FPS_WITH_OUTPUT if self.perform else SMALL_FPS_WITH_OUTPUT

    def flash(self, text, colour):
        """Show a warning in the bar for NOTE_SECONDS (the Log is hidden in Perform)."""
        self._note = (text, colour, time.perf_counter())

    @staticmethod
    def _fmt_value(p, v):
        if isinstance(v, bool) or p.kind in ("bool", "mouseclick"):
            return "on" if v else "off"
        if p.kind == "long" and v in p.values:
            return p.labels[p.values.index(v)]
        if isinstance(v, (list, tuple)):
            return ", ".join(f"{x:.2f}" for x in v)
        if p.kind == "int":
            return str(int(round(v)))
        if isinstance(v, (int, float)):
            return f"{v:.3f}"
        return str(v)

    def _update_bar(self, now):
        """The bar's live parts: its text, the frame rate and Auto's line."""
        if self.midi and self.midi.learning:
            text, colour = self.midi.status, T.ACCENT
        elif self._note and now - self._note[2] < NOTE_SECONDS:
            text, colour = self._note[0], self._note[1]
        elif self._changed and now - self._changed[2] < NOTE_SECONDS:
            text, colour = f"{self._changed[0]}   {self._changed[1]}", T.FG
        else:
            name = os.path.splitext(os.path.basename(self.shader_path))[0] if self.shader_path else (
                "(pasted code)" if self.res else "no shader")
            text, colour = name, T.DIM
            if self._blackout[0]:           # the preview still shows it: say the audience doesn't
                text, colour = f"Blackout · {name}", T.RED_TEXT
        if (text, colour) != self._bar_shown:
            self._bar_shown = (text, colour)
            self.lbl_bar.configure(text=text, fg=colour)
        frac = min(self._auto_elapsed / self.auto_seconds, 1.0) if self.auto and self.auto_seconds else 0.0
        self.auto_line.coords(self._auto_line, 0, 0, self.auto_line.winfo_width() * frac, 3)
        if now - self._fps_t >= 0.25:
            self._fps_t = now
            self._update_fps(now)

    def _update_fps(self, now):
        """The output's frames in the last second; amber when frames were late in
        it (a gap over 1.5 times the usual one), as Whorld's turns orange when
        refreshes were missed. Not the display's rate: on a 120 Hz display the
        output may run steadily at 60."""
        fs = self._fs
        if not fs:
            shown = ("– fps", T.MUTED)
        else:
            count, late = self._frame_rate(fs.get("frames"), now)
            shown = (f"{count} fps", T.AMBER_TEXT if late else T.FG)
        if shown != self._fps_shown:
            self._fps_shown = shown
            self.lbl_fps.configure(text=shown[0], text_color=shown[1])

    @staticmethod
    def _frame_rate(frames, now):
        """(frames shown in the last second, how many of them were late: a gap over
        1.5 times the usual one in the last 3 seconds)."""
        frames = [t for t in list(frames or []) if now - t <= 3.0]
        recent = [t for t in frames if now - t <= 1.0]
        gaps = sorted(b - a for a, b in zip(frames, frames[1:]))
        usual = gaps[len(gaps) // 2] if gaps else 0.0
        late = sum(1 for a, b in zip(recent, recent[1:]) if usual and b - a > 1.5 * usual)
        return len(recent), late

    # ── Info Overlay ─────────────────────────────────────────────────────────
    # As Whorld's (` or View > Show Info Overlay): what the Perform Bar says, over
    # the picture's bottom-left corner, on the window's picture and the output
    # window, never in Syphon or Spout (info_overlay.py). Lines: the last
    # control changed and its value (kept until another change; the shader's
    # name before any), the place in the queue, the shader and when Auto Advance
    # moves on, the cue, the frame rate (amber while frames are late), and the
    # states that are on. Updated four times a second while it's on.

    def toggle_info(self):
        self.set_info(not self.info_on)

    def set_info(self, on):
        on = bool(on)
        if on == self.info_on:
            return
        self.info_on = on
        self._info_small = None
        if self._fs:
            self._fs.pop("info_key", None)
        if on:
            self._info_t = time.perf_counter()
            self._update_info(self._info_t)

    def _info_lines(self, now):
        name = os.path.splitext(os.path.basename(self.shader_path))[0] if self.shader_path else (
            "(pasted code)" if self.res else "no shader")
        lines = []
        c = self._changed
        lines.append((f"{c[0]}  {c[1]}" if c and c[2] >= self._load_t else name, False))
        shader = f"{self._place_text} · {name}" if self._place_text else name
        if self.auto and self.get_playlist():
            left = max(0, math.ceil(self.auto_seconds - self._auto_elapsed))
            shader += f" · next in {left // 60}:{left % 60:02d}"
        lines.append((shader, False))
        cue = self._cue_text()
        if cue:
            lines.append((f"Cue {cue}", False))
        fs = self._fs
        count, late = self._frame_rate(fs["frames"] if fs else self._small_frames, now)
        perf = f"{count} fps" + (f" · {late} late" if late else "")
        pv = fs["pv"] if fs else self.previewer
        if pv:
            perf += f" · {pv.width}×{pv.height}"
        if self._gpu_ms is not None:
            perf += f" · GPU {self._gpu_ms:.1f} ms"
        lines.append((perf, late > 0))
        from glim import validate as V
        tags = []
        if self._blackout[0]:
            tags.append("BLACKOUT")
        if not self.playing:
            tags.append("PAUSED")
        if self.send_on.get("spout"):
            tags.append((V.SENDER_KIND or "Spout").upper())
        if self.audio and self.audio.device:      # live audio, and modulation while it moves things
            tags.append("AUDIO" if self.audio.running else "AUDIO OFF")
        if self.audio and (self.audio.notap_on or self.audio.beat_from == "notap"):
            tags.append("NOTAP" if self.audio.notap.connected else "NOTAP OFF")
        if (self.audio and (self.audio.running or self.audio.shared)
                and self.audio.on and self.audio.rows):
            tags.append("MOD")
        if self.audio and (self.audio.device or self.audio.shared):
            beat = self.audio.beat()
            if beat and beat.get("locked") and beat.get("bar_beat"):
                bar, b = beat["bar_beat"]
                tags.append(f"{beat['tempo']:.0f} BPM {bar}.{b}" + (" LINK" if beat.get("source") == "link" else ""))
        if tags:
            lines.append((" · ".join(tags), False))
        return tuple(lines)

    def _update_info(self, now):
        """Main thread: the plates for the window's picture and the output window,
        made again when what they say or the picture's size changes."""
        lines = self._info_lines(now)
        w, h = self.pw, self.ph
        if not self._info_small or self._info_small[:3] != (lines, w, h):
            self._info_small = (lines, w, h, IO.plate(lines, IO.text_size(h), w))
        fs = self._fs
        view = fs["view"] if fs else None
        if not (view and view.win):
            return
        pv = fs["pv"]
        points = (view.points[1] if view.points and view.points[1] > 0 else 0) or pv.height
        key = (lines, pv.width, pv.height, points)
        if fs.get("info_key") != key:
            fs["info_key"] = key
            made = IO.plate(lines, IO.text_size(points), pv.width, pv.height / points)
            fs["info_plate"] = (made[0].width, made[0].height, IO.rgba_bottom_up(made), made[2])

    def _info_frame(self, fs, view, pv):
        """Output thread, inside gpu(): what the window shows: pv's frame, or with
        the Info Overlay on, a copy with the plate over it (the senders still send
        pv itself)."""
        plate = fs.pop("info_plate", None)
        if plate:
            from glim import validate as V
            if not fs.get("overlay"):
                fs["overlay"] = V.PictureOverlay()
            fs["overlay"].set_plate(*plate[:3])
            fs["info_pad"] = plate[3]
        overlay = fs.get("overlay")
        if not (self.info_on and overlay and overlay.plate_size[0] and view.win):
            return pv
        pad = fs.get("info_pad", 0)
        frame, new = overlay.over(pv, pad, pad)
        if new:
            view.reattach()
        return frame

    # ── Loading ──────────────────────────────────────────────────────────────
    def load(self, res, settings, shader_path, keep_time=False):
        """Show a pipeline result. `settings` is edited in place. A playlist change
        (_play_path) crossfades from the shader playing, if Settings has a crossfade."""
        fade = self._fade_next and not keep_time and self.res is not None
        self._fade_next = False
        seconds = crossfade_seconds() if fade else 0.0
        # The GPU held until the output has the new shader: the output thread draws
        # with self.sim_time, so once that's reset the old shader mustn't be drawn
        # again (it flickered to its first state, time 0, at each change)
        from glim import validate as V
        with V.gpu():
            old_res, old_time = self.res, self.sim_time
            self.res = res
            self.settings = settings
            self.shader_path = shader_path
            self._load_t = time.perf_counter()
            # The title bar names the shader playing, as Whorld's names the patch
            name = os.path.splitext(os.path.basename(shader_path))[0] if shader_path else ""
            self.winfo_toplevel().title(f"{name} — GLim" if name else "GLim")
            if not keep_time:                   # a shader loaded, not recompiled after a settings change
                self._loaded = {}
            if shader_path and shader_path == self.cue_path:
                self.cue_path = self._playlist_neighbour(shader_path, 1)   # played: the cue moves on
            if seconds > 0 and self.previewer:
                self._fade_small(_Crossfade(self.previewer, old_res, old_time, seconds))
                self.previewer = None
            else:
                self._close_previewer()
            self._pending_fade = (old_res, old_time, seconds) if seconds > 0 else None
            if not keep_time:
                self.sim_time = 0.0
            # Previewer first: it switches the output, which then keeps playing (on its
            # own thread) while the slower parameter widgets are rebuilt.
            if res.ok and res.validated:
                self._open_previewer()
            self._pending_fade = None
        self._build_channels()
        self._build_params()
        if res.ir.kind in ("effect", "mixer"):
            self.input_menu.pack(side="right", padx=(0, 6), before=self.lbl_time)
        else:
            self.input_menu.pack_forget()
        self._auto_elapsed = 0.0            # the slideshow times each shader from its load
        self._gpu_after_load()
        self._update_queue_label()

    def _open_previewer(self):
        try:
            from glim import validate as V
            with V.gpu():
                self.previewer = V.Previewer(self.res.ir, self.res.ffgl_glsl, self.pw, self.ph)
                self.previewer.feed = self._feed_for(self.previewer)
                if self._input_image:
                    w, h, px = self._input_image
                    self.previewer.set_input_image(w, h, px, 0)
                    self.previewer.set_input_image(w, h, px, 1)
            for i, p in enumerate(self.res.ir.params):
                self.previewer.values[i] = p.default
        except Exception as e:
            self.previewer = None
            self.log(f"Preview unavailable: {e}")
            return
        self._sync_output()
        if any(self.send_on.values()) and not self._fs:   # turned on before a shader was loaded
            from glim import validate as V
            self._start_output(V.HeadlessView())

    def _sync_output(self):
        """The output (fullscreen or output window) always shows the shader loaded
        here: switch it to the new previewer's shader, sharing its slider values."""
        if not self._fs or not self.previewer:
            return
        from glim import validate as V
        view, old = self._fs["view"], self._fs["pv"]
        try:
            with V.gpu():                   # the output thread renders only while holding this
                pv = self._fs_previewer(view, self.res)
                pv.values = self.previewer.values
                self._fs.update(pv=pv, res=self.res, path=self.shader_path)
                self._fs["timer"].reset()    # a new shader: start the average over
                self._fs.pop("gpu", None)
                fade = self._pending_fade
                if fade and old.progs:
                    self._end_output_fade()
                    self._fs["xf"] = _Crossfade(old, fade[0], fade[1], fade[2])
                else:
                    old.close()
                view.reattach()
        except Exception as e:
            self.log(f"Output stopped: {e}")
            self._stop_output(failed=True)

    def _feed_for(self, pv):
        return lambda: self._audio_feed(pv)

    def _audio_feed(self, pv):
        """Any thread: the latest audio for pv (Previewer.feed), with the
        modulation offsets turned into its parameters' units; None without audio."""
        latest = self.audio.engine.latest if self.audio else None
        if not latest:
            return None
        targets = self._mod_maps.get(id(pv.ir)) or []
        mod = {}
        for n, share in latest["offsets"].items():
            t = targets[n - 1] if 1 <= n <= len(targets) else None
            if not t:
                continue
            (i, comp), bounds, is_int = t
            lo, hi = bounds()
            mod.setdefault(i, {})[comp] = (share * (hi - lo), min(lo, hi), max(lo, hi), is_int)
        live = latest.get("input", True)       # Link alone: no sound, so the test spectrum stays
        return {"serial": latest["serial"], "spectrum": latest["spectrum"] if live else None,
                "wave": latest["wave"], "mod": mod, "beat": latest["beat"]}

    def _close_previewer(self):
        if self.previewer:
            try:
                from glim import validate as V
                with V.gpu():
                    self.previewer.close()
            except Exception:
                pass
        self.previewer = None
        self._fade_small(None)

    def _fade_small(self, xf):
        """Start (or with None, end) the small picture's crossfade."""
        from glim import validate as V
        with V.gpu():
            if self._xf_small:
                self._xf_small.close()
            self._xf_small = xf

    def _end_output_fade(self):
        """Inside gpu(): end the output's crossfade now."""
        xf = self._fs.pop("xf", None) if self._fs else None
        if xf:
            xf.close()

    def _small_fade_over(self, pv, step, now):
        """Inside gpu(): the small picture's crossfade, if any, over pv's frame."""
        xf = self._xf_small
        if xf and not xf.draw_over(pv, step, now):
            xf.close()
            self._xf_small = None

    def restart(self):
        self.sim_time = 0.0
        if self.res:
            self._close_previewer()
            if self.res.ok and self.res.validated:
                self._open_previewer()

    def _toggle_play(self):
        self.playing = not self.playing
        self._steps = 0
        self.btn_play.configure(text="⏸" if self.playing else "▶")

    def step_frame(self):
        """Step (⌥Space): while paused, move the shader on one frame (as Whorld's);
        playing, it pauses first, so the next press steps."""
        if self.playing:
            self._toggle_play()
            return
        self._steps = min(self._steps + 1, 4)      # held down: no more than a few behind

    def _clock(self, dt):
        """How far the clock moves this frame: dt while playing; while paused, one
        frame for a pending Step, else nothing."""
        if self.playing:
            return dt
        if self._steps:
            self._steps -= 1
            return STEP_S
        return 0.0

    # ── Blackout ─────────────────────────────────────────────────────────────
    # ⌘B (Ctrl+B), the eye and OSC /glim/blackout fade what the audience sees to
    # black over BLACKOUT_FADE_S, and again back: the output window, fullscreen,
    # Spout / Syphon, as Whorld's blackout does. The preview in GLim's
    # window keeps showing the shader (the user's choice, 2026-12-14), so the
    # next look can be set up in the dark; the red eye and the Perform Bar say
    # it's blacked out. The shader runs on underneath. GLim always starts with
    # the picture showing.

    def blackout_level(self):
        """0 (showing) to 1 (black), now."""
        on, level, t = self._blackout
        step = (time.perf_counter() - t) / BLACKOUT_FADE_S
        return min(level + step, 1.0) if on else max(level - step, 0.0)

    @property
    def blacked_out(self):
        return self._blackout[0]

    def set_blackout(self, on):
        on = bool(on)
        if on != self._blackout[0]:
            self._blackout = (on, self.blackout_level(), time.perf_counter())
            fg, hover = (T.RED, T.RED_HOVER) if on else self._output_btn_colors
            self.btn_blackout.configure(fg_color=fg, hover_color=hover,
                                        image=self._eye_images["shut" if on else "open"])

    def _retheme(self):
        """A new theme (live_theme): the Blackout eye and the Syphon / Spout icon are
        drawn in the theme's colours."""
        self._eye_images = {kind: _eye_image(kind) for kind in ("open", "shut")}
        self.btn_blackout.configure(image=self._eye_images["shut" if self._blackout[0] else "open"])
        if "spout" in self.send_buttons:        # the Syphon / Spout icon too
            self._send_images = {on: _send_image(on) for on in (False, True)}
            self._show_send_state("spout")

    def toggle_blackout(self):
        self.set_blackout(not self._blackout[0])

    def _input_choice(self, choice):
        if choice == "Load image…":
            path = ctk.filedialog.askopenfilename(
                title="Preview input image",
                filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.tga *.gif *.webp"), ("All", "*.*")])
            if not path:
                self.input_menu.set("Test pattern")
                return
            im = Image.open(path).convert("RGBA")
            im.thumbnail((1024, 1024))
            im = im.transpose(Image.FLIP_TOP_BOTTOM)
            self._input_image = (im.size[0], im.size[1], im.tobytes())
            self.input_menu.set(os.path.basename(path)[:16])
        else:
            self._input_image = None
        self.restart()

    # ── Fullscreen ───────────────────────────────────────────────────────────
    # self._fs = {"view", "pv", "res", "path", "senders"} while fullscreen or the
    # output window is open, or Spout / Syphon is sending (then "view" may be
    # a windowless validate.HeadlessView). It always shows the shader loaded in this
    # tab (see _sync_output); the playlist keys work in it as over the preview (key_action).

    def _fs_previewer(self, view, res):
        from glim import validate as V
        sizes = [self._send_size(k) for k, on in self.send_on.items() if on]
        size = _largest(sizes) if sizes else (view.render_size() or (960, 540))
        pv = V.Previewer(res.ir, res.ffgl_glsl, *size)
        pv.feed = self._feed_for(pv)
        if self._input_image:
            w, h, px = self._input_image
            pv.set_input_image(w, h, px, 0)
            pv.set_input_image(w, h, px, 1)
        return pv

    def enter_fullscreen(self, windowed=False, near=None):
        """Show the preview fullscreen on GLim's monitor, or the one with the
        point near (Esc returns), or with windowed=True in an output window that
        can go fullscreen on another monitor."""
        if (self._fs and self._fs["view"].win) or not self.previewer:
            return
        from glim import validate as V
        if near is None:
            near = self._window_centre()
        self._fs_near = near
        if not windowed:
            self.set_info(False)            # never full screen by accident (turned on there, it stays)
            if self.midi:
                self.midi.set_learning(False)       # as Whorld's
        try:
            with V.gpu():
                view = V.OutputView(near, windowed=windowed)
                if self._fs:                # sending without a window: show its frames here too
                    self._fs["view"] = view
                    return
        except Exception as e:
            self.log(f"{'Output window' if windowed else 'Fullscreen'} unavailable: {e}")
            return
        self._start_output(view)

    def _window_centre(self):
        top = self.winfo_toplevel()
        return (top.winfo_rootx() + top.winfo_width() // 2, top.winfo_rooty() + top.winfo_height() // 2)

    def displays(self):
        """Each display's (x, y, width, height), in screen points."""
        from glim import validate as V
        try:
            with V.gpu():
                return V.monitor_rects()
        except Exception:
            return []

    def fullscreen_other(self):
        """View > Enter Full Screen on Other Display (⇧⌘F), as Whorld's: full
        screen on the next display after GLim's; while full screen, on to the
        next, through them all. Not with the output window open."""
        rects = self.displays()
        if len(rects) < 2 or not self.previewer:
            return
        view = self._fs["view"] if self._fs else None
        if view and view.win and view.windowed:
            return
        showing = bool(view and view.win and not view.closed)
        x, y = getattr(self, "_fs_near", None) if showing else self._window_centre()
        here = next((i for i, (rx, ry, rw, rh) in enumerate(rects)
                     if rx <= x < rx + rw and ry <= y < ry + rh), 0)
        rx, ry, rw, rh = rects[(here + 1) % len(rects)]
        target = (rx + rw // 2, ry + rh // 2)
        if not showing:
            self.enter_fullscreen(near=target)
            return
        from glim import validate as V
        with V.window_lock():
            view.toggle()                   # plain fullscreen: closes
        self._reopen_at(target, 40)

    def _reopen_at(self, target, tries):
        """Full screen at target once the last full screen has closed."""
        if self._fs and self._fs["view"].win:
            if tries:
                self.after(50, self._reopen_at, target, tries - 1)
            return
        self.enter_fullscreen(near=target)

    def _start_output(self, view):
        """Start the output thread, drawing into view: a window, or a HeadlessView
        when only Spout / Syphon is sending. False if it couldn't start."""
        from glim import validate as V
        pv = None
        try:
            with V.gpu():
                pv = self._fs_previewer(view, self.res)
                timer = V.GpuTimer(V.context().gl)
            pv.values = self.previewer.values     # same dict: slider moves show up live
            stop = threading.Event()
            self._fs = {"view": view, "pv": pv, "res": self.res, "path": self.shader_path,
                        "stop": stop, "error": None, "timer": timer, "senders": {},
                        "frames": collections.deque(maxlen=480)}
            for kind in [k for k, on in self.send_on.items() if on]:
                self._open_sender(kind)
                if not self._fs:                  # it failed, with no window to keep open
                    return False
            self._gpu_after_load()                # Live: the output's own timing from now on
            self._fs["thread"] = threading.Thread(target=self._output_loop, args=(self._fs, stop),
                                                  daemon=True)
            self._fs["thread"].start()
            return True
        except Exception as e:
            self.log(f"Output unavailable: {e}")
            self._fs = None
            with V.gpu():
                if pv:
                    pv.close()
                view.close()
            return False

    def open_output_window(self):
        """The Output button toggles the output window: the live render in its own
        window, which can be moved to another monitor and made fullscreen there
        (Ctrl+F, or a double-click). A second press closes it, unless it's fullscreen
        (Esc first) or plain fullscreen is showing."""
        if not (self._fs and self._fs["view"].win):
            self.enter_fullscreen(windowed=True)
        elif self._fs["view"].windowed and not self._fs["view"].fullscreen:
            self.exit_fullscreen()
        self._update_output_button()

    def _update_output_button(self):
        """Highlight ⧉ while the output window is open, and ⛶ while something is
        fullscreen (plain fullscreen, or the output window made fullscreen)."""
        view = self._fs["view"] if self._fs else None
        is_open = bool(view and view.windowed)
        if is_open != self._output_btn_open:
            self._output_btn_open = is_open
            fg, hover = (T.ACCENT, T.ACCENT_HOVER) if is_open else self._output_btn_colors
            self.btn_output.configure(fg_color=fg, hover_color=hover)
        full = bool(view and view.fullscreen and not view.closed)
        if full != self._fullscreen_btn_on:
            self._fullscreen_btn_on = full
            fg, hover = (T.ACCENT, T.ACCENT_HOVER) if full else self._output_btn_colors
            self.btn_fullscreen.configure(fg_color=fg, hover_color=hover)

    def _escape_output(self):
        """Esc in GLim: MIDI Learn ends; else the output window leaves fullscreen,
        plain fullscreen closes."""
        if self.midi and self.midi.learning:
            self.midi.set_learning(False)
            return
        if self._fs:
            from glim import validate as V
            with V.window_lock():
                self._fs["view"].escape()

    # ── Spout / Syphon ───────────────────────────────────────────────────────
    # Off at start, with its own button. On, the output thread also sends its
    # frames to other apps: "spout" (validate.FrameSender: Spout on Windows,
    # Syphon on macOS, at validate.SEND_SIZE, every frame); senders are kept by
    # kind, so another kind could join. It renders at the
    # largest size they need, with or without the output window (which then shows
    # those frames, scaled); without one it renders into a validate.HeadlessView,
    # at the fastest sender's rate. Turned on before a shader is loaded, sending
    # starts with the next one.

    def _send_label(self, kind):
        from glim import validate as V
        return V.SENDER_KIND

    def _send_size(self, kind):
        from glim import validate as V
        return V.SEND_SIZE

    def toggle_sending(self, kind="spout"):
        from glim import validate as V
        self._set_sending(kind, not self.send_on[kind])
        if not self.send_on[kind]:
            return
        if self._fs:
            self._open_sender(kind)
        elif self.previewer:
            self._start_output(V.HeadlessView())
        else:
            self.log(f"{self._send_label(kind)} is on: it starts sending when a shader is loaded.")

    def _set_sending(self, kind, on):
        """Set the flag and the button. Off also stops that sender, and the output
        thread when nothing else uses it (no window, no other sender)."""
        self.send_on[kind] = on
        self._show_send_state(kind)
        if on or not self._fs:
            return
        if self._close_sender(kind):
            self.log(f"{self._send_label(kind)} off.")
        if not self._fs["view"].win and not self._fs["senders"]:
            self._stop_output()

    def _show_send_state(self, kind):
        btn = self.send_buttons.get(kind)
        if btn:
            fg, hover = (T.ACCENT, T.ACCENT_HOVER) if self.send_on[kind] else self._output_btn_colors
            btn.configure(fg_color=fg, hover_color=hover, image=self._send_images[bool(self.send_on[kind])])

    def _close_sender(self, kind):
        """Stop one sender on the running output. True if there was one."""
        from glim import validate as V
        sender = self._fs["senders"].get(kind)
        if not sender:
            return False
        try:
            with V.gpu():
                self._fs["senders"].pop(kind, None)
                sender.close()
        except Exception:
            pass
        return True

    def _open_sender(self, kind):
        """Start sending from the running output (main thread)."""
        from glim import validate as V
        try:
            with V.gpu():
                sender = V.FrameSender()
                self._fs["senders"][kind] = sender
        except Exception as e:
            self.log(f"{self._send_label(kind)} unavailable: {e}")
            self._set_sending(kind, False)
            return
        w, h = sender.size
        self.log(f'{self._send_label(kind)}: sending "{V.SENDER_NAME}" at {w}x{h}, {sender.fps} fps.')

    # ── Queue playlist ───────────────────────────────────────────────────────
    # The shaders ← / → used to step through, now Whorld's playlist keys (the
    # user's suite: the same keys in both apps). Over the preview, in the output
    # window or fullscreen ("over the picture"), once a press:
    #   ↓ / ↑      play the next / previous shader
    #   → / ←      move the cue to the next / previous one (⇧: ten)
    #   Return     Go: play the cued shader (none cued: the next); the cue moves on
    #   Tab        play a random shader
    # Anywhere in the window (⌘ is Ctrl on Windows, ⌥ Alt), but not while typing in
    # a text box or with a list focused:
    #   ⌘↓ / ⌘↑    play the next / previous      ⌥↓ / ⌥↑   cue the next / previous (⇧: ten)
    #   ⇧⌥⌘↓ / ↑   cue the last / first          Return    Go
    #   ⌘/         play a random shader          ⌥/        cue a random shader
    # A focused slider keeps ← / → for its value, except over the picture.

    # Widgets that type, or use the arrow keys themselves (lists): no playlist keys.
    _TYPING_WIDGETS = (tk.Text, tk.Entry, tk.Spinbox, ttk.Entry)
    _LIST_WIDGETS = (tk.Listbox, ttk.Treeview)
    _KEY_NAMES = {"Down": "down", "Up": "up", "Right": "right", "Left": "left", "Return": "return",
                  "KP_Enter": "return", "Tab": "tab", "b": "b", "B": "b",
                  # Space: macOS names it "nobreakspace" with Option held
                  "space": "space", "nobreakspace": "space",
                  # / : Tk 9 on macOS names it "/" (and "÷" with Option), elsewhere "slash"
                  "slash": "slash", "/": "slash", "division": "slash", "÷": "slash",
                  # ` (the key left of 1): the Info Overlay, as Whorld's (~ until Whorld
                  # 2026-12-19, ? until 2026-12-17)
                  "grave": "grave", "`": "grave",
                  # Whorld's Clear keys (Restart here): macOS calls its Delete key BackSpace
                  "BackSpace": "delete", "Delete": "delete",
                  "d": "d", "D": "d", "p": "p", "P": "p"}
    # Menu keys with ⌘ that also work while typing and in lists, as Whorld's menus
    _ANYWHERE = ("blackout", "detach", "auto")
    if sys.platform == "darwin":
        _CMD, _OPT = 0x8, 0x10                  # Tk's Command (Mod1) and Option (Mod2)
    elif sys.platform == "win32":
        _CMD, _OPT = 0x4, 0x20000               # Control, Alt
    else:
        _CMD, _OPT = 0x4, 0x8                   # Control, Mod1 (Alt)

    def _focus(self):
        try:
            return self.focus_get()
        except KeyError:            # Tk: the focus is in a popup menu
            return None

    def _over_picture(self):
        """The pointer is over the preview (the Studio tab showing)."""
        try:
            w = self.winfo_containing(*self.winfo_pointerxy())
        except (tk.TclError, KeyError):
            return False
        return w is self.preview and self.preview.winfo_viewable()

    @staticmethod
    def key_action(name, shift=False, cmd=False, opt=False, over=False):
        """What a playlist key does: ("play", ±1), ("cue", ±1 / ±10), ("cue_end", ±1),
        ("go",), ("random",), ("cue_random",), or None. name: down, up, right, left,
        return, tab or slash; over: over the picture (plain keys work only there)."""
        d = {"down": 1, "up": -1, "right": 1, "left": -1}.get(name, 0)
        if name in ("down", "up"):
            if cmd and opt:
                return ("cue_end", d) if shift else None
            if opt:
                return ("cue", d * (10 if shift else 1))
            if cmd or (over and not shift):
                return ("play", d)
        elif name in ("right", "left"):
            if over and not (cmd or opt):
                return ("cue", d * (10 if shift else 1))
        elif name == "return":
            if not (cmd or opt or shift):
                return ("go",)
        elif name == "tab":
            if over and not (cmd or opt or shift):
                return ("random",)
        elif name == "slash":
            if cmd and not opt:
                return ("random",)
            if opt and not cmd:
                return ("cue_random",)
        elif name == "grave":
            if not (cmd or opt or shift):
                return ("info",)            # `: View > Show Info Overlay, as Whorld's
        elif name == "space":
            # Whorld's: ⇧Space pauses anywhere, Space over the picture, ⌥Space steps
            # (Windows: Ctrl+Space, since Alt+Space opens the window menu there).
            if (opt and not cmd) or (sys.platform == "win32" and cmd and not opt):
                return ("step",)
            if not (cmd or opt) and (shift or over):
                return ("pause",)
        elif name == "b":
            if cmd and not (opt or shift):
                return ("blackout",)
        elif name == "delete":
            # Whorld's Clear: ⇧Delete anywhere (not while typing), Delete over the picture
            if not (cmd or opt) and (shift or over):
                return ("restart",)
        elif name == "d":
            if cmd and not (opt or shift):
                return ("detach",)          # View > Detach (⌘D)
        elif name == "p":
            if cmd and shift and not opt:
                return ("auto",)            # Shader > Auto Advance (⇧⌘P)
        return None

    def key(self, e):
        """A key pressed in GLim's window (or a focused slider): a playlist key acts
        once a press, and goes no further ("break")."""
        name = self._KEY_NAMES.get(e.keysym)
        if name is None:
            return None
        if name == "delete" and self.midi and self.midi.learning and not (
                isinstance(self._focus(), self._TYPING_WIDGETS)):
            self.midi.forget()              # MIDI Learn: the picked control's mapping goes
            return "break"
        action = self.key_action(name, bool(e.state & 0x1), bool(e.state & self._CMD),
                                 bool(e.state & self._OPT), self._over_picture())
        if action is None:
            return None
        # A text box types (Space, arrows, Return); a list keeps its arrows and
        # Return. Blackout works everywhere, Pause and Step in lists too (as Whorld's).
        focus = self._focus()
        visible = focus is not None and focus.winfo_viewable()
        if visible and isinstance(focus, self._TYPING_WIDGETS) and action[0] not in self._ANYWHERE:
            return None
        if visible and isinstance(focus, self._LIST_WIDGETS) and action[0] not in self._ANYWHERE + ("pause", "step", "info"):
            return None
        if e.keysym in self._held_keys and action[0] != "step":    # held down: no repeats
            return "break"
        self._held_keys.add(e.keysym)
        self.do_action(action)
        return "break"

    def do_action(self, action):
        if self.midi and self.midi.learning:
            from midi_remote import ACTIONS
            if tuple(action) in ACTIONS:    # MIDI Learn: a menu item or key picks its control
                self.midi.pick(ACTIONS[tuple(action)])
                return
        kind, arg = action[0], (action[1] if len(action) > 1 else 0)
        if kind == "play":
            self.step_queue(arg)
        elif kind == "cue":
            self.cue_step(arg)
        elif kind == "cue_end":
            paths = self.get_playlist()
            if paths:
                self.set_cue(paths[-1] if arg > 0 else paths[0])
        elif kind == "go":
            self.go()
        elif kind == "random":
            self.play_random()
        elif kind == "cue_random":
            self.cue_random()
        elif kind == "pause":
            self._toggle_play()
        elif kind == "step":
            self.step_frame()
        elif kind == "blackout":
            self.toggle_blackout()
        elif kind == "restart":
            self.restart()
        elif kind == "mod_on" and self.audio:
            self.audio.set_on(not self.audio.on)
        elif kind == "reset_one" and self.audio:
            self.audio.reset_to_one()
        elif kind == "nudge" and self.audio:
            self.audio.nudge(arg)
        elif kind == "detach":
            self.open_output_window()
        elif kind == "auto":
            self._toggle_auto()
        elif kind == "info":
            self.toggle_info()

    # Widgets a click elsewhere takes the focus from: sliders, the code box, the
    # log and text fields (whose edits commit as they lose it).
    _RELEASED_ON_CLICK_AWAY = (W.Scale, ttk.Scale, tk.Text, tk.Entry, ttk.Entry)

    def _release_focus(self, e):
        """A click outside the focused slider, code box or text field gives the
        focus back to the window, so the playlist keys work again (and a slider's
        handle is no longer amber). A click on the frame or scrollbars of the
        code box / a CustomTkinter field counts as inside it."""
        focus = self._focus()
        if not isinstance(focus, self._RELEASED_ON_CLICK_AWAY):
            return
        inside = focus.master if isinstance(focus.master, (ctk.CTkTextbox, ctk.CTkEntry)) else focus
        w = e.widget
        while isinstance(w, tk.Misc):
            if w is inside:
                return
            w = w.master
        self.winfo_toplevel().focus_set()

    def _play_path(self, path, paths):
        """Load one queue shader into this tab, if it compiles (the output follows).
        False (logged) if it doesn't."""
        name = os.path.basename(path)
        try:
            res = self.convert_path(path)
        except Exception as e:
            self.log(f"Queue: skipped {name} ({e})")
            return False
        if not (res.ok and res.validated):
            self.log(f"Queue: skipped {name} (doesn't compile)")
            return False
        self.log(f"▶ {name} ({paths.index(path) + 1}/{len(paths)})")
        self._fade_next = True          # a playlist change: crossfade (Settings > General)
        try:
            self.on_select(path, res)   # loads it here, from the start; the output follows
        finally:
            self._fade_next = False
        return True

    def play_slot(self, n):
        """Play the queue's nth shader (MIDI: a pad on a queue place)."""
        paths = self.get_playlist()
        if 1 <= n <= len(paths):
            self._play_path(paths[n - 1], paths)

    def step_queue(self, direction):
        """Load the previous / next shader in the queue that compiles into this tab
        (the output follows). Wraps around; starts at either end if the current
        shader isn't in the queue. ↓ / ↑ (over the picture), ⌘↓ / ⌘↑, the ↑ / ↓
        buttons, the slideshow and OSC."""
        paths = self.get_playlist()
        self._update_queue_label()
        if not paths:
            self.log("The queue is empty: add shaders on the Queue tab to step through them.")
            return
        cur = self.shader_path
        i = paths.index(cur) if cur in paths else (-1 if direction > 0 else len(paths))
        for _ in range(len(paths)):
            i = (i + direction) % len(paths)
            if paths[i] == cur:
                break                       # went all the way round
            if self._play_path(paths[i], paths):
                return
        self.log("No other shader in the queue compiles.")

    def play_random(self):
        """A random queue shader that compiles, never the one playing (⌘/, Tab)."""
        paths = self.get_playlist()
        others = [p for p in paths if p != self.shader_path]
        if not others:
            self.log("The queue has no other shader to play." if paths else
                     "The queue is empty: add shaders on the Queue tab to step through them.")
            return
        random.shuffle(others)
        for p in others:
            if self._play_path(p, paths):
                return
        self.log("No other shader in the queue compiles.")

    # ── The cue ──
    def _playlist_neighbour(self, path, step):
        """The queue shader `step` after `path` (wrapping), or None."""
        paths = self.get_playlist()
        if path not in paths:
            return None
        return paths[(paths.index(path) + step) % len(paths)]

    def _cue_index(self, paths):
        return paths.index(self.cue_path) if self.cue_path in paths else -1

    def set_cue(self, path):
        self.cue_path = path
        self._update_queue_label()

    def cue_step(self, step):
        """Move the cue (none: from the shader playing) by `step`: single steps wrap
        round the ends, tens stop at them (as Whorld's cueStep)."""
        paths = self.get_playlist()
        n = len(paths)
        if not n:
            return
        cur = self.shader_path
        i = self._cue_index(paths)
        if i < 0:
            i = paths.index(cur) if cur in paths else (-1 if step > 0 else n)
        i = (i + step) % n if abs(step) == 1 else min(max(i + step, 0), n - 1)
        self.set_cue(paths[i])

    def cue_random(self):
        """Cue a random queue shader, never the one playing or the one cued (⌥/)."""
        others = [p for p in self.get_playlist() if p not in (self.shader_path, self.cue_path)]
        if others:
            self.set_cue(random.choice(others))

    def go(self):
        """Go (Return): play the cued shader, or with none cued the one after the
        shader playing. Once it plays, the cue moves on to the one after it (load)."""
        paths = self.get_playlist()
        if not paths:
            self.log("The queue is empty: add shaders on the Queue tab to step through them.")
            return
        if self._cue_index(paths) < 0:
            cur = self.shader_path
            self.cue_path = paths[(paths.index(cur) + 1) % len(paths)] if cur in paths else paths[0]
        if not self._play_path(self.cue_path, paths):
            self._update_queue_label()      # it stays cued: move the cue, or fix the shader

    def _update_queue_label(self):
        paths = self.get_playlist()
        if self.cue_path is not None and self.cue_path not in paths:
            self.cue_path = None            # removed from the queue (or the playlist changed)
        cur = self.shader_path if self.shader_path in paths else None
        cued = self.cue_path if self.cue_path != cur else None
        if not paths:
            text = "queue empty"
        elif cur:
            text = f"{paths.index(cur) + 1} / {len(paths)}"
        else:
            text = f"not in queue ({len(paths)})"
        place = (str(paths.index(cur) + 1) if cur else "–", str(len(paths)))
        cue = ""
        if cued:
            name = os.path.splitext(os.path.basename(cued))[0]
            text += f" · cued {paths.index(cued) + 1} · {name if len(name) <= 24 else name[:23] + '…'}"
            cue = f"▷ {paths.index(cued) + 1}"
        if self.auto and paths:
            left = max(0, math.ceil(self.auto_seconds - self._auto_elapsed))
            text += f" · next in {left}s" if self.playing else " · paused"
        self._queue_text = text
        self._place_text = f"{place[0]} / {place[1]}" if cur else ""
        if place != (self.lbl_place_cur.cget("text"), self.lbl_place_all.cget("text")):
            self.lbl_place_cur.configure(text=place[0])
            self.lbl_place_all.configure(text=place[1])
        if cue != self.btn_cue.cget("text"):
            self.btn_cue.configure(text=cue)
            if not cue:
                self.btn_cue.pack_forget()
            elif not self.btn_cue.winfo_manager():
                self.btn_cue.pack(side="right", padx=(8, 0), before=self.lbl_place_all)
        if (cur, cued) != self._marks:
            self._marks = (cur, cued)
            if self.on_marks:
                self.on_marks(cur, cued)

    # ── Remote control ───────────────────────────────────────────────────────
    # What osc_remote.py reads and sets: the controls under the preview, as on /
    # off states, and the loaded shader's parameters (remote_controls). Each
    # set_* does what the button does, when the state differs.

    def remote_controls(self):
        """The loaded shader's parameter values (RemoteControl), in list order."""
        return self._remote

    def remote_state(self):
        from glim import validate as V
        if self.shader_path:
            shader = os.path.splitext(os.path.basename(self.shader_path))[0]
        else:
            shader = "(pasted code)" if self.res else ""
        return {"playing": self.playing, "auto": self.auto, "auto_seconds": self.auto_seconds,
                "output": self._output_btn_open, "fullscreen": self._fullscreen_btn_on,
                "spout": self.send_on["spout"],
                "blackout": self.blacked_out,
                "sender": V.SENDER_KIND or "", "shader": shader,
                "queue": self._queue_text, "time": self.sim_time, "cue": self._cue_text()}

    def _cue_text(self):
        """The cue for OSC: "7 · lavaOrbs", or "" with none (or the shader playing cued)."""
        paths = self.get_playlist()
        if self.cue_path not in paths or self.cue_path == self.shader_path:
            return ""
        return f"{paths.index(self.cue_path) + 1} · {os.path.splitext(os.path.basename(self.cue_path))[0]}"

    def set_playing(self, on):
        if bool(on) != self.playing:
            self._toggle_play()

    def set_auto(self, on):
        if bool(on) != self.auto:
            self._toggle_auto()             # stays off with an empty queue

    def set_auto_seconds(self, seconds):
        self.entry_auto.delete(0, "end")
        self.entry_auto.insert(0, self._fmt_seconds(max(AUTO_MIN_SECONDS, float(seconds))))
        self._apply_auto_seconds()

    def set_output_window(self, on):
        """Open / close the output window (closing it also when it's fullscreen:
        a remote can't press Esc). Does nothing while plain fullscreen shows."""
        view = self._fs["view"] if self._fs else None
        is_open = bool(view and view.win and view.windowed)
        if on and not is_open:
            self.open_output_window()
        elif not on and is_open:
            self.exit_fullscreen()
            self._update_output_button()

    def set_fullscreen(self, on):
        """Fullscreen on / off as ⛶ does (the output window's, when it's open), from
        either tab."""
        if bool(on) == self._fullscreen_btn_on:
            return
        if self._fs and self._fs["view"].win:
            from glim import validate as V
            with V.window_lock():
                self._fs["view"].toggle()
        elif on:
            self.enter_fullscreen()
        self._update_output_button()

    def set_sending(self, kind, on):
        """Spout / Syphon ("spout") on / off."""
        if kind in self.send_buttons and bool(on) != self.send_on[kind]:
            self.toggle_sending(kind)

    # ── Slideshow ────────────────────────────────────────────────────────────
    # Auto: every auto_seconds of playing time, step to the next shader in the
    # queue (step_queue wraps from the last back to the first). Pausing the
    # preview holds the countdown; playing a shader by hand restarts it.

    def _toggle_auto(self):
        self._apply_auto_seconds()
        if not self.auto and not self.get_playlist():
            self.log("The queue is empty: add shaders on the Queue tab for the slideshow.")
            return
        self.auto = not self.auto
        self._auto_elapsed = 0.0
        fg, hover = (T.ACCENT, T.ACCENT_HOVER) if self.auto else self._auto_btn_colors
        self.btn_auto.configure(fg_color=fg, hover_color=hover, text="■" if self.auto else "▶")
        if self.auto:
            self.log(f"Slideshow on: next shader every {self._fmt_seconds(self.auto_seconds)} s.")
        self._update_queue_label()

    @staticmethod
    def _fmt_seconds(s):
        return f"{s:g}"

    def _apply_auto_seconds(self, _e=None):
        """Read the seconds entry; an invalid value reverts to the current one."""
        try:
            s = float(self.entry_auto.get().strip().rstrip("s"))
            if not math.isfinite(s):
                raise ValueError
            self.auto_seconds = max(AUTO_MIN_SECONDS, s)
        except ValueError:
            pass
        self.entry_auto.delete(0, "end")
        self.entry_auto.insert(0, self._fmt_seconds(self.auto_seconds))
        self._update_queue_label()
        if _e is not None and _e.keysym in ("Return", "KP_Enter"):
            self.winfo_toplevel().focus_set()     # done editing: keys go back to the app
            return "break"

    def _tick_auto(self, dt):
        if not self.auto:
            return
        if not self.get_playlist():
            self._toggle_auto()                 # queue cleared: stop
            return
        if self.playing and self.res:
            self._auto_elapsed += dt
        if self._auto_elapsed >= self.auto_seconds:
            self._auto_elapsed = 0.0           # also if nothing else compiles: try again later
            if self.get_playlist() != [self.shader_path]:   # a one-shader queue just stays
                self.step_queue(1)
        self._update_queue_label()

    def _toggle_fullscreen(self, _e=None):
        """⛶, Ctrl+F: with the output window open, toggle its
        fullscreen; otherwise open / close fullscreen on GLim's monitor."""
        if self._fs and self._fs["view"].win:
            from glim import validate as V
            with V.window_lock():
                self._fs["view"].toggle()      # plain fullscreen: marks it closed
        elif self.winfo_viewable():         # only from the Studio tab
            self.enter_fullscreen()
        else:
            return None
        return "break"

    def _double_click_picture(self, _e=None):
        """The preview double-clicked: full screen, as Whorld's (the output window's
        if it's open). Never out of it: Esc or Ctrl+F returns."""
        view = self._fs["view"] if self._fs else None
        if not (view and view.win and (view.fullscreen or view.closed)):
            self._toggle_fullscreen()
        return "break"

    def exit_fullscreen(self):
        """Close fullscreen / the output window. (It always shows the shader loaded
        here, so nothing needs reloading.) While Spout / Syphon is sending,
        the output carries on without a window."""
        if not (self._fs and self._fs["view"].win):
            return
        if not self._fs["senders"]:
            self._stop_output()
            return
        from glim import validate as V
        try:
            with V.gpu():
                view, self._fs["view"] = self._fs["view"], V.HeadlessView()
                view.close()
        except Exception as e:
            self.log(f"Output stopped: {e}")
            self._stop_output(failed=True)
        self._focus_app()

    def _stop_output(self, failed=False):
        """Stop the output thread: close the window, and stop sending. failed: it
        can't go on, so Spout / Syphon turn off too (else they stay on, and
        send again when the next shader loads)."""
        if failed:
            for kind in self.send_on:
                self.send_on[kind] = False
                self._show_send_state(kind)
        if not self._fs:
            return
        fs, self._fs = self._fs, None
        fs["stop"].set()
        if fs.get("thread"):
            fs["thread"].join(timeout=2)
        from glim import validate as V
        try:
            with V.gpu():
                for sender in fs["senders"].values():
                    sender.close()
                fs["timer"].close()
                fs["pv"].close()
                if fs.get("xf"):
                    fs.pop("xf").close()
                if fs.get("overlay"):
                    fs.pop("overlay").close()
                fs["view"].close()
        except Exception:
            pass
        if not isinstance(fs["view"], V.HeadlessView):
            self._focus_app()               # back from the output window
        if self.res:
            self._gpu_after_load()             # back to the 1080p measurement

    def _focus_app(self):
        try:
            self.winfo_toplevel().focus_force()
        except tk.TclError:
            pass

    # ── Render loop ──────────────────────────────────────────────────────────
    def _tick(self):
        now = time.perf_counter()
        dt = 0.0 if self.last_tick is None else min(now - self.last_tick, 0.25)
        self.last_tick = now
        self._queue_label_tick += 1
        if self._queue_label_tick % 30 == 0:       # the queue can change on the other tab
            self._update_queue_label()
        self._update_output_button()               # the output can also close from its own window
        self._tick_auto(dt)
        if self._xf_small and self._xf_small.amount(now) <= 0:
            self._fade_small(None)          # ended unseen (the picture hidden)
        self._update_bar(now)
        if self.info_on and now - self._info_t >= 0.25:
            self._info_t = now
            self._update_info(now)
        if self._fs:
            # The output draws itself on its own thread (and advances the clock), along
            # with the small preview at a lower rate (SMALL_FPS_WITH_OUTPUT); here: its
            # events and keys, and showing the small preview's pixels.
            self._small_visible = bool(self.previewer) and self.winfo_ismapped()
            self._tick_output()
            px = self._fs.pop("small_px", None) if self._fs else None
            if px:
                self._show_small(px)
            self.after(15, self._tick)
            return
        self._live_visible = self.winfo_viewable()      # Live measures only while it's seen
        self._draw_small(dt)
        self.after(33, self._tick)

    def _draw_small(self, dt):
        """Render the small preview (while the output is closed)."""
        if not (self.previewer and self.winfo_ismapped()):
            return
        try:
            from glim import validate as V
            speed = self._speed()
            step = self._clock(min(dt, 0.25))
            self.sim_time += step * speed
            with V.gpu():
                self.previewer.render_frame(self.sim_time, step * speed)
                self._small_fade_over(self.previewer, step, time.perf_counter())
                px = (self.previewer.width, self.previewer.height, self.previewer.read())
        except Exception as e:
            self.log(f"Preview stopped: {e}")
            self._close_previewer()
            return
        self._show_small(px)

    def _show_small(self, frame):
        w, h, px = frame
        if (w, h) != (self.pw, self.ph):
            return                          # drawn before a resize
        try:
            img = Image.frombytes("RGBA", (w, h), px).transpose(Image.FLIP_TOP_BOTTOM)
            bg = Image.new("RGBA", img.size, (24, 24, 24, 255))   # show transparency as dark grey
            img = Image.alpha_composite(bg, img).convert("RGB")
            if self.info_on and self._info_small and self._info_small[1:3] == (w, h):
                made = self._info_small[3]
                IO.over(img, made, made[2], h - made[2] - made[0].height)
            if not self._fs:
                self._small_frames.append(time.perf_counter())
            if self._photo is None:
                self._photo = ImageTk.PhotoImage(img)
                self.preview.configure(image=self._photo, width=w, height=h)
            else:
                self._photo.paste(img)
            self.lbl_time.configure(text=f"{self.sim_time:6.1f}s")
        except Exception as e:
            self.log(f"Preview stopped: {e}")
            self._close_previewer()

    def _render_small_for_output(self, fs, dt):
        """Output thread, inside gpu(): render the small preview too, and leave its
        pixels for the main thread to show (which then needn't wait for the GPU)."""
        pv = self.previewer
        if not (self._small_visible and pv and pv.progs):     # closed: being replaced
            return
        try:
            speed = next((float(pv.values.get(i, p.default)) for i, p in enumerate(pv.ir.params)
                          if p.kind == "speed"), 1.0)      # pv's own params (self.res may be newer)
            pv.render_frame(self.sim_time, dt * speed if self.playing else 0.0)
            self._small_fade_over(pv, dt if self.playing else 0.0, time.perf_counter())
            fs["small_px"] = (pv.width, pv.height, pv.read())
        except Exception:
            self._small_visible = False

    def _speed(self, res=None, pv=None):
        res, pv = res or self.res, pv or self.previewer
        for i, p in enumerate(res.ir.params):
            if p.kind == "speed":
                return float(pv.values.get(i, p.default))
        return 1.0

    def _tick_output(self):
        """Main thread, while the output is open: its window events (GLFW requires
        the main thread for them), the playlist keys, and the time readout. The small
        preview pauses meanwhile."""
        from glim import validate as V
        fs = self._fs
        if fs["error"]:
            self.log(f"Output stopped: {fs['error']}")
            self._stop_output(failed=True)
            return
        while fs.get("send_errors"):              # the loop already dropped the sender
            kind, e = fs["send_errors"].pop()
            self.log(f"{self._send_label(kind)} stopped: {e}")
            self._set_sending(kind, False)
            if not self._fs:
                return
        try:
            # Window events can resize the window or switch it to fullscreen, which on
            # macOS mustn't overlap a frame being drawn on the output thread.
            with V.window_lock():
                alive = fs["view"].poll()
        except Exception as e:
            self.log(f"Output stopped: {e}")
            self._stop_output(failed=True)
            return
        if not alive:
            self.exit_fullscreen()
            return
        view = fs["view"]
        full = bool(view.fullscreen)
        if full and not fs.get("was_full"):
            self.set_info(False)            # Ctrl+F in the output window, as plain full screen
            if self.midi:
                self.midi.set_learning(False)
        fs["was_full"] = full
        keys, view.keys = view.keys, []      # playlist keys pressed in the output window
        for name, shift, cmd, opt in keys:
            action = self.key_action(name, shift, cmd, opt, over=True)
            if action:
                self.do_action(action)
        self.lbl_time.configure(text=f"{self.sim_time:6.1f}s")
        now = time.perf_counter()
        until = self._fs.get("sample_until", 0.0) if self._fs else 0.0
        if self._fs and (self.gpu_live or until) and now - self._gpu_shown >= GPU_REFRESH_S:
            self._gpu_shown = now
            ms, size = self._fs.get("gpu") or (None, None)
            if self.gpu_live:
                if ms is not None:
                    self._show_gpu({"ms": ms, "size": size}, "live in the output")
            elif now >= until:                  # Analyze's sample is done
                self._fs["sample_until"] = 0.0
                if ms is not None:
                    self._show_gpu({"ms": ms, "size": size}, "measured in the output")
                else:
                    self._show_gpu(None, "couldn't measure (no frames drawn)")

    def _output_loop(self, fs, stop):
        """Output thread: render and show frames until stopped. It runs alongside
        the UI, so rebuilding the parameter widgets after a shader switch (up to a
        second for big shaders) doesn't stall the output. Holds gpu() per frame;
        the shader it draws is whatever fs holds (switched under the same lock)."""
        from glim import validate as V
        last = time.perf_counter()
        due = None                          # when the next frame is due, if not paced by vsync
        small_t = 0.0                       # when the small preview was last drawn
        while not stop.is_set():
            start = time.perf_counter()
            dt, last = min(start - last, 0.25), start
            try:
                with V.gpu():
                    if stop.is_set():
                        break
                    view, pv, res, senders = fs["view"], fs["pv"], fs["res"], fs["senders"]
                    # Sending: the largest size a sender needs (the window shows it
                    # scaled); else the window's, following it as it's resized / goes
                    # fullscreen.
                    size = _largest([s.size for s in senders.values()]) if senders else view.render_size()
                    if size:
                        if size != (pv.width, pv.height):
                            pv.resize(*size)
                            view.reattach()
                        speed = self._speed(res, pv)
                        step = self._clock(dt)
                        self.sim_time += step * speed
                        timing = self.gpu_live or start < fs.get("sample_until", 0.0)
                        if timing:
                            fs["timer"].begin()
                        pv.render_frame(self.sim_time, step * speed)
                        if timing:
                            fs["timer"].end()
                            fs["gpu"] = (fs["timer"].ms, (pv.width, pv.height))
                        xf = fs.get("xf")
                        if xf and not xf.draw_over(pv, step, start):
                            fs.pop("xf", None)
                            xf.close()
                        pv.fade(self.blackout_level())
                        view.show(self._info_frame(fs, view, pv))   # vsync in the swap paces this loop
                        fs["frames"].append(start)     # the Perform Bar's frame rate
                        for kind, sender in list(senders.items()):
                            try:
                                sender.send(pv)
                            except Exception as e:
                                # The main thread turns it off (see _tick_output).
                                fs.setdefault("send_errors", []).append((kind, e))
                                del senders[kind]
                                try:
                                    sender.close()
                                except Exception:
                                    pass
                        small_fps = self._small_fps() if view.win else SMALL_FPS_SENDING
                        if start - small_t >= 1 / small_fps:
                            self._render_small_for_output(fs, min(start - small_t, 0.25))
                            small_t = start
            except Exception as e:
                fs["error"] = e
                return
            V.let_waiters_in()              # the UI may be waiting to switch shaders etc.
            # No vsync wait (minimised / hidden window, no window while only sending, or
            # a macOS display where the swap doesn't block): pace to the monitor's
            # refresh rate instead (no window: the fastest sender's
            # rate), and leave
            # the UI thread time (Python runs one thread at a time). A frame that took
            # over half a refresh already waited for vsync, so it doesn't sleep (sleep
            # overshoots, and would miss the next refresh). Sleeping toward a running
            # deadline keeps those overshoots from adding up.
            view = fs["view"]
            rates = [s.fps for s in list(fs["senders"].values())]   # a copy: the UI may change it
            frame = 1 / (view.refresh if view.win or not rates else max(rates))
            now = time.perf_counter()
            if not size:
                time.sleep(0.05)
            elif now - start > frame / 2:
                due = now
            else:
                due = max(due + frame, now - frame) if due else now + frame
                if due > now:
                    time.sleep(due - now)

    # ── GPU load ─────────────────────────────────────────────────────────────
    # How heavy the loaded shader is, as GPU time per frame.
    # Live on: measured continuously, following slider moves and shader switches.
    # With the output closed, by back-to-back 1920x1080 runs on a worker thread
    # (validate.benchmark, ~0.5 s each, a new reading after each). Timing the 30 fps
    # preview itself would read up to 2x high: with so little to do, the GPU lowers
    # its clocks. While the output is open, its own frames are timed
    # (validate.GpuTimer) at its own size.
    # Live off: nothing is measured unless asked, so shader switches (e.g. a
    # slideshow) cost the least. Analyze: a 1920x1080 run (validate.benchmark) with
    # the current slider values, or a 1 s sample of the output while it's open.
    # Results (gpu_cache) are shared with the queue's GPU column and shown again.

    def toggle_gpu_live(self):
        self.gpu_live = not self.gpu_live
        fg, hover = (T.ACCENT, T.ACCENT_HOVER) if self.gpu_live else self._gpu_btn_colors
        self.btn_gpu_live.configure(fg_color=fg, hover_color=hover)
        if self._fs:
            self._fs["timer"].reset()         # start the live average afresh
            self._fs.pop("gpu", None)
        self._gpu_after_load()

    def _measure_live(self):
        """Live on, output closed: measure the loaded shader again and again on a
        worker thread, with the slider values at the start of each run, until the
        shader, Live or the output changes (_bench_gen). Pauses while the preview
        isn't showing (e.g. the Queue tab), so the GPU isn't kept busy for nothing."""
        from glim import validate as V
        gen, res = self._bench_gen, self.res
        live = lambda: gen == self._bench_gen

        def work():
            warm = True
            while live():
                if not self._live_visible:
                    time.sleep(0.2)
                    warm = True                     # the GPU may have clocked down meanwhile
                    continue
                values = self._values()
                try:
                    r = V.benchmark(res.ir, res.ffgl_glsl, values, seconds=LIVE_RUN_S,
                                    warmup_s=0.2 if warm else 0.0, cancel=lambda: not live())
                except Exception as e:
                    self.after(0, lambda e=e: live() and self._show_gpu(None, f"couldn't measure: {e}"))
                    return
                if r is None:
                    return
                warm = False
                self.gpu_cache[gpu_cache_key(res, values)] = r     # still shown after Live is off
                self.after(0, lambda r=r: live() and self._show_gpu(r, "live"))
        threading.Thread(target=work, daemon=True).start()

    def _gpu_after_load(self):
        self._bench_gen += 1                    # stops a measurement still running
        if not (self.res and self.res.ok and self.res.validated):
            self._show_gpu(None, "—  (the shader doesn't compile)")
            return
        if self.gpu_live:
            if self._fs:
                self._show_gpu(None, "measuring live in the output…")
            else:
                self._show_gpu(None, "measuring live…")
                self._measure_live()
            return
        hit = self.gpu_cache.get(gpu_cache_key(self.res, self._values()))
        if hit:
            self._show_gpu(hit, "measured")
        else:
            self._show_gpu(None, "not measured")

    def _values(self):
        return dict(self.previewer.values) if self.previewer else None

    def measure_gpu(self):
        """Measure the loaded shader's GPU time per frame at 1920x1080 with the
        current slider values, on a worker thread (the app's Analyze button).
        Live on: nothing to add, its readings are continuous."""
        if self.gpu_live or not (self.res and self.res.ok and self.res.validated):
            return
        if self._fs:
            # A separate 1080p run would compete with the output: time the output
            # itself for a moment instead (at its own resolution).
            self._fs["timer"].reset()
            self._fs.pop("gpu", None)
            self._fs["sample_until"] = time.perf_counter() + GPU_SAMPLE_S
            self._show_gpu(None, "measuring in the output…")
            return
        from glim import validate as V
        self._bench_gen += 1
        gen, res, values = self._bench_gen, self.res, self._values()
        key = gpu_cache_key(res, values)
        self._show_gpu(None, "measuring…")

        def work():
            try:
                r = V.benchmark(res.ir, res.ffgl_glsl, values, cancel=lambda: gen != self._bench_gen)
            except Exception as e:
                r = e
            self.after(0, lambda: self._gpu_measured(gen, key, r))
        threading.Thread(target=work, daemon=True).start()

    def _gpu_measured(self, gen, key, r):
        if isinstance(r, Exception):
            if gen == self._bench_gen:
                self._show_gpu(None, f"couldn't measure: {r}")
            return
        if r is None:                       # cancelled
            return
        self.gpu_cache[key] = r
        if gen == self._bench_gen and not self._fs:
            self._show_gpu(r, "measured")

    def _show_gpu(self, r, note):
        """r: a benchmark result ({"ms", "size"}) or None (note says why)."""
        from glim import validate as V
        bar = self.gpu_bar
        bar.delete("all")
        self._gpu_ms = r["ms"] if r else None
        if not r:
            self.lbl_gpu.configure(text="", fg=W.FG)
            self.lbl_gpu_detail.configure(text=note)
            return
        load, detail, level = V.load_text(r["ms"], r["size"])
        w, h = int(bar.cget("width")), int(bar.cget("height"))
        frac = min(1.0, r["ms"] / V.FRAME_60_MS)
        bar.create_rectangle(0, 0, max(1, int(w * frac)), h, fill=LOAD_COLOURS[level], width=0)
        self.lbl_gpu.configure(text=load, fg=LOAD_COLOURS[level])
        self.lbl_gpu_detail.configure(text=f"{detail} · {note}")

    # ── Settings helpers ─────────────────────────────────────────────────────
    def _pset(self, key):
        return self.settings.setdefault("params", {}).setdefault(key, {})

    def save(self):
        if not self.shader_path:
            self.log("Settings are kept for this session only (code wasn't loaded from a file).")
            return
        path = S.save(self.shader_path, self.settings)
        if self.res is not None:            # right-click now puts controls back to these
            for i, p in enumerate(self.res.ir.params):
                self._loaded[S.param_key(p)] = copy.deepcopy(self._live_value(i, p))
        self.log(f"✓ Settings saved to {path}" if path else "Settings cleared.")

    def reset_settings(self):
        name = self.settings.get("plugin_name")
        self.settings.clear()
        if name:
            self.settings["plugin_name"] = name
        self.on_recompile()

    # ── Channels ─────────────────────────────────────────────────────────────
    def _build_channels(self):
        for w in self.channel_frame.winfo_children():
            w.destroy()
        ir = self.res.ir
        chans = [i for i in ir.images if i.name.startswith("iChannel")] if ir.dialect == "shadertoy" else []
        if not chans or any(p.label for p in ir.programs):    # multi-buffer projects: wiring is in the file
            return
        bg = _tk_bg(self.channel_frame)
        T.section(self.channel_frame, "Channels").pack(anchor="w")
        for im in sorted(chans, key=lambda i: i.name):
            row = W.frame(self.channel_frame, bg=bg)
            row.pack(fill="x", pady=1)
            W.label(row, im.name, bg=bg, width=9, anchor="w").pack(side="left")
            val, opts = self._channel_value(im)
            shown = val if val in CHANNEL_CHOICES else os.path.basename(val)
            menu = W.Menu(row, CHANNEL_CHOICES, width=12,
                          command=lambda c, n=im.name: self._channel_choice(n, c))
            menu.set(shown)
            menu.pack(side="left", padx=4)
            if im.source == "audio":
                continue
            # Per-channel sampler settings, as on Shadertoy.
            for key, choices in (("filter", FILTER_CHOICES), ("wrap", WRAP_CHOICES)):
                m = W.Menu(row, choices, width=6,
                           command=lambda c, n=im.name, k=key: self._sampler_choice(n, k, c))
                m.set(opts.get(key, choices[0]))
                m.pack(side="left", padx=2)

    def _channel_value(self, im):
        """(source, sampler options) for a channel: the saved setting, else what
        the shader's own directives produced."""
        from glim.convert import split_channel_options
        saved = self.settings.get("channels", {}).get(im.name)
        if saved is not None:
            return split_channel_options(saved)
        val = {"host": "input", "audio": "audio", "none": "none"}.get(im.source, "noise")
        opts = {}
        if im.source == "imported":
            if im.path:
                val = im.path
                if self.shader_path:
                    try:
                        val = os.path.relpath(im.path, os.path.dirname(self.shader_path))
                    except ValueError:
                        pass
            if not im.repeat:
                opts["wrap"] = "clamp"
            if not im.flip:
                opts["vflip"] = False
        elif im.wrap:
            opts["wrap"] = im.wrap
        if im.filter:
            opts["filter"] = im.filter
        return val, opts

    def _store_channel(self, name, val, opts):
        parts = [val] + [f"{k}={str(v).lower()}" for k, v in opts.items()]
        self.settings.setdefault("channels", {})[name] = " ".join(parts)
        self.on_recompile()

    def _sampler_choice(self, name, key, choice):
        im = next(i for i in self.res.ir.images if i.name == name)
        val, opts = self._channel_value(im)
        if choice in (FILTER_CHOICES[0], WRAP_CHOICES[0]):
            opts.pop(key, None)
        else:
            opts[key] = choice
        self._store_channel(name, val, opts)

    def _channel_choice(self, name, choice):
        if choice == "file…":
            path = ctk.filedialog.askopenfilename(
                title=f"Image for {name}",
                filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.tga *.gif *.webp"), ("All", "*.*")])
            if not path:
                return
            if self.shader_path:
                try:
                    path = os.path.relpath(path, os.path.dirname(self.shader_path))
                except ValueError:
                    pass
            choice = path
        im = next((i for i in self.res.ir.images if i.name == name), None)
        opts = self._channel_value(im)[1] if im else {}
        self._store_channel(name, choice, opts)

    # ── Parameters ───────────────────────────────────────────────────────────
    # One line a parameter, as Whorld's (name, slider, value box), in Perform and
    # in Studio. Studio's Edit switch shows the two-line rows instead: the name to
    # rename, the switch that keeps it as a constant, the type, min and max.

    def _pack_params_buttons(self):
        save, reset, edit = self._params_buttons
        save.pack(side="right")
        reset.pack(side="right", padx=6)
        edit.pack(side="right")
        self._style_edit_button()

    def _style_edit_button(self):
        on = self.param_edit
        self._params_buttons[2].configure(fg_color=T.ACCENT if on else T.BUTTON,
                                          hover_color=T.ACCENT_HOVER if on else T.BUTTON_HOVER)

    def toggle_param_edit(self):
        self.param_edit = not self.param_edit
        self._style_edit_button()
        if self.res is not None:
            self._build_params()

    def _compact(self):
        return self.perform or not self.param_edit

    # Built from fast_widgets (plain Tk/ttk): the list is rebuilt on every shader
    # switch, and CustomTkinter widgets made that take up to half a second.
    def _build_params(self):
        """Rebuild the parameter rows: built in a frame that isn't shown yet, which
        then replaces the old one in one step (so the list lays out once)."""
        old = self.params_frame.winfo_children()
        self._params_box = box = W.frame(self.params_frame, bg=self._params_bg)
        self._remote = []
        self._fill_params(box)
        # Audio modulation's targets, by position: (index, component), bounds, int
        mod_map = [(c.ix, c.bounds, c.kind == "int") if c.ix and c.kind in ("range", "int") else None
                   for c in self._remote]
        self._mod_maps = {k: v for k, v in list(self._mod_maps.items())[-3:]}
        self._mod_maps[id(self.res.ir)] = mod_map
        box.pack(fill="x")
        for w in old:
            w.destroy()

    def _fill_params(self, box):
        ir = self.res.ir
        if not ir.params and not S.excluded_constants(self.settings):
            W.label(box, "No parameters.", fg=W.DIM, bg=self._params_bg).pack(pady=10)
            return
        self.learn.clear_rows()
        for i, p in enumerate(ir.params):
            first = len(self._remote)
            self._param_row(i, p)
            if len(self._remote) > first:       # MIDI Learn: the row's values, by position
                self.learn.register_row(box.winfo_children()[-1],
                                        [f"param:{n}" for n in range(first + 1, len(self._remote) + 1)])
        if self._compact():         # one-line rows: names and controls only
            return
        # Constants the user chose to hide: listed so they can be re-exposed.
        present = {S.param_key(p) for p in ir.params}
        for nm in sorted(S.excluded_constants(self.settings) - present):
            row = W.frame(box)
            row.pack(fill="x", pady=2)
            var = tk.BooleanVar(row, value=False)
            W.check(row, var, command=lambda n=nm: self._set_expose(n, True)).pack(side="left", padx=4, pady=4)
            W.label(row, f"{nm}  (kept as constant)", fg=W.MUTED).pack(side="left")
        for nm in self.res.demoted:
            W.label(box, f"{nm}: can't be a slider (would not compile)", fg=W.MUTED,
                    bg=self._params_bg, anchor="w").pack(fill="x")

    def _set_expose(self, key, on):
        self._pset(key)["expose"] = bool(on)
        if on:
            self.settings["params"][key].pop("expose")
        self.on_recompile()

    def _set_value(self, i, p, v, save=True):
        if self.previewer:
            if self.previewer.values.get(i) != v:       # the Perform Bar names it a while
                self._changed = (p.display(), self._fmt_value(p, v), time.perf_counter())
            self.previewer.values[i] = v
        if save:
            self._pset(S.param_key(p))["default"] = v

    def _name_label(self, parent, text):
        """A one-line row's name: a fixed width, so the sliders line up (as
        Whorld's 96-point column); a longer name ends in … (Edit shows it whole)."""
        wide = W.px(84 if self.perform else 104)   # Perform's column is narrower: the slider keeps room
        box = W.frame(parent, width=wide, height=W.px(20))
        box.pack_propagate(False)
        f, room = W.font(), wide - W.px(4)
        shown = text
        if f.measure(text) > room:
            while shown and f.measure(shown + "…") > room:
                shown = shown[:-1]
            shown += "…"
        W.label(box, shown, anchor="w").pack(fill="both", expand=True)
        return box

    def _param_row(self, i, p):
        key = S.param_key(p)
        self._loaded.setdefault(key, copy.deepcopy(p.default))
        compact = self._compact()
        if compact and p.hidden:
            return                  # kept as a constant: nothing to play with
        row = W.frame(self._params_box)
        row.pack(fill="x", pady=1 if compact else 2)
        if compact:
            self._name_label(row, p.display()).pack(side="left", anchor="n", padx=(8, 4), pady=4)
            body = W.frame(row)
            body.pack(side="left", fill="x", expand=True, padx=(0, 8), pady=4)
            self._param_control(row, body, i, p, key)
            return
        top = W.frame(row)
        top.pack(fill="x", padx=6, pady=(4, 2))
        if p.kind != "fft":
            var = tk.BooleanVar(row, value=not p.hidden)
            W.check(top, var, command=lambda: self._set_expose(key, var.get())).pack(side="left", padx=(0, 4))
        entry = W.entry(top, 18)
        entry.insert(0, p.display())
        entry.pack(side="left", padx=(0, 6))

        def commit_label(_e=None):
            txt = entry.get().strip()
            if txt and txt != p.display():
                self._pset(key)["label"] = txt
                p.label = txt
        entry.bind("<Return>", commit_label)
        entry.bind("<FocusOut>", commit_label)
        kind_txt = p.kind + (" (from const)" if p.origin in ("const", "define") else "")
        W.label(top, kind_txt, fg=W.KIND).pack(side="left")

        body = W.frame(row)
        body.pack(fill="x", padx=6, pady=(0, 5))
        self._param_control(row, body, i, p, key)

    def _param_control(self, row, body, i, p, key):
        """A parameter's control (slider, switch, menu, colour…), in body."""
        enabled = not p.hidden
        if p.kind in ("float", "int", "speed"):
            self._range_control(body, i, p, key, enabled)
        elif p.kind in ("bool", "mouseclick"):
            on = tk.BooleanVar(row, value=bool(p.default))
            sw = W.check(body, on, command=lambda: self._set_value(i, p, bool(on.get())))
            if not enabled:
                sw.state(["disabled"])
            sw.pack(side="left")

            def set_on(v):
                on.set(bool(v))
                self._set_value(i, p, bool(v))
            self._add_remote(enabled, p, "toggle", lambda: bool(self._live_value(i, p)), set_on)
        elif p.kind == "event":
            W.Button(body, "Trigger", lambda: self._set_value(i, p, True, save=False),
                     enabled=enabled).pack(side="left")
            self._add_remote(enabled, p, "trigger", lambda: False,
                             lambda v: v and self._set_value(i, p, True, save=False))
        elif p.kind == "long":
            def pick(lbl):
                self._set_value(i, p, p.values[p.labels.index(lbl)])
            om = W.Menu(body, list(p.labels), command=pick, enabled=enabled)
            om.set(p.labels[p.values.index(p.default)] if p.default in p.values else "")
            om.pack(side="left")

            def choice():
                v = self._live_value(i, p)
                return p.values.index(v) if v in p.values else 0

            def set_choice(index):
                index = min(max(int(index), 0), len(p.values) - 1)
                om.set(p.labels[index])
                self._set_value(i, p, p.values[index])
            self._add_remote(enabled, p, "choice", choice, set_choice, options=list(p.labels))
        elif p.kind == "color":
            self._color_control(body, i, p, enabled)
        elif p.kind in ("point2D", "mouse"):
            mn, mx = (p.min or [0.0, 0.0]), (p.max or [1.0, 1.0])
            if p.pixel_space:
                mn, mx = [0.0, 0.0], [1920.0, 1080.0]
            vals = list(p.default)
            for axis in (0, 1):
                line = W.frame(body)
                line.pack(fill="x")
                W.label(line, "XY"[axis], width=2).pack(side="left")
                lbl = W.label(line, f"{vals[axis]:.3f}", width=7, font=W.mono(), anchor="e")
                lbl.pack(side="right")          # first, so a narrow row keeps the number

                def move(v, a=axis, l=lbl):
                    vals[a] = float(v)
                    l.configure(text=f"{vals[a]:.3f}")
                    self._set_value(i, p, list(vals))
                sl = W.scale(line, mn[axis], mx[axis], command=move)
                sl.set(vals[axis])
                sl.pack(side="left", fill="x", expand=True, padx=4)
                swipe.attach(lbl, "vertical", sl.swipe_step)       # swipe up or down on the number

                def set_axis(v, a=axis, s=sl, m=move):
                    s.set(v)
                    m(v, a)
                self._add_remote(enabled, p, "range", lambda a=axis: vals[a], set_axis,
                                 bounds=lambda a=axis: (mn[a], mx[a]), part="XY"[axis], ix=(i, axis))
                if enabled:
                    self._arrow_keys(sl, move)

                    def reset_axis(_e=None, a=axis, s=set_axis):
                        loaded = self._loaded.get(key, p.default)
                        s(float(loaded[a]))
                        return "break"
                    for seq in _RIGHT_CLICK:
                        sl.bind(seq, reset_axis)
                        lbl.bind(seq, reset_axis)
                else:
                    sl.state(["disabled"])
        elif p.kind == "fft":
            W.label(body, "Live audio spectrum from the host (preview uses a test spectrum)",
                    fg=W.DIM).pack(side="left")

    def _range_control(self, body, i, p, key, enabled):
        is_int = p.kind == "int"
        fmt = lambda v: str(int(round(v))) if is_int else f"{v:.3f}"
        line = W.frame(body)
        line.pack(fill="x")
        # Value readout; click it to type a value (Enter applies, Esc cancels).
        # a box, as Whorld's number box: three decimals in fixed-width digits
        readout = W.frame(line, width=W.px(58 if self.perform else 64), height=W.px(22), bg=W.ENTRY_BG,
                          highlightthickness=1, highlightbackground=W.BORDER)
        readout.pack(side="right", padx=(6, 0))
        readout.pack_propagate(False)
        val_lbl = W.label(readout, fmt(p.default), bg=W.ENTRY_BG, font=W.mono(), anchor="e", padx=W.px(4))
        val_lbl.pack(fill="both", expand=True)
        val_entry = W.entry(readout, 7)
        val_entry.configure(font=W.mono(), justify="right", highlightthickness=0)
        e_max = W.entry(line, 6)
        e_max.insert(0, f"{p.max:g}")
        e_min = W.entry(line, 6)
        e_min.insert(0, f"{p.min:g}")
        if not self._compact():     # one line: the slider and its value only
            e_max.pack(side="right")
            e_min.pack(side="left")

        def move(v):
            v = int(round(float(v))) if is_int else float(v)
            val_lbl.configure(text=fmt(v))
            self._set_value(i, p, v)
        sl = W.scale(line, p.min, p.max, command=move)
        sl.set(p.default)
        sl.pack(side="left", fill="x", expand=True, padx=6)
        swipe.attach(val_lbl, "vertical", sl.swipe_step)            # swipe up or down on the number

        def swipe_editing(n, factor):
            """A swipe while the value is being typed: step it, and show it there."""
            sl.swipe_step(n, factor)
            val_entry.delete(0, "end")
            val_entry.insert(0, fmt(sl.get()))
        swipe.attach(val_entry, "vertical", swipe_editing)

        def set_range(lo, hi):
            p.min, p.max = lo, hi
            ov = self._pset(key)
            ov["min"], ov["max"] = lo, hi
            for e, x in ((e_min, lo), (e_max, hi)):
                e.delete(0, "end")
                e.insert(0, f"{x:g}")
            sl.configure(from_=lo, to=hi)

        def set_value(v):
            """Move the slider to v, widening the range first if v is outside it."""
            v = int(round(v)) if is_int else float(v)
            if v < p.min or v > p.max:
                set_range(min(p.min, v), max(p.max, v))
            sl.set(v)
            move(v)

        def commit_range(_e=None):
            try:
                lo, hi = float(e_min.get()), float(e_max.get())
            except ValueError:
                return
            if lo == hi or (lo, hi) == (p.min, p.max):
                return
            lo, hi = min(lo, hi), max(lo, hi)
            cur = min(max(sl.get(), lo), hi)
            set_range(lo, hi)
            sl.set(cur)
            move(cur)
        for e in (e_min, e_max):
            e.bind("<Return>", commit_range)
            e.bind("<FocusOut>", commit_range)

        def swipe_limit(entry, is_min):
            """Swipe up or down on the min or max box: move that limit by 1% of
            the range per step; the value stays inside, and the limits can't cross."""
            exact = [None]          # whole-number parameters: the limit before rounding

            def step(n, factor):
                try:
                    lo, hi = float(e_min.get()), float(e_max.get())
                except ValueError:
                    return
                span = abs(hi - lo) or 1.0
                shown = lo if is_min else hi
                start = exact[0] if is_int and exact[0] is not None and round(exact[0]) == shown else shown
                limit = start + n * factor * span / 100.0
                gap = 1.0 if is_int else span / 100.0
                limit = min(limit, hi - gap) if is_min else max(limit, lo + gap)
                exact[0] = limit
                entry.delete(0, "end")
                entry.insert(0, str(int(round(limit))) if is_int else f"{round(limit, 3):g}")
                commit_range()
            swipe.attach(entry, "vertical", step)
        swipe_limit(e_min, True)
        swipe_limit(e_max, False)

        self._add_remote(enabled, p, "int" if is_int else "range", lambda: self._live_value(i, p),
                         lambda v: set_value(min(max(v, p.min), p.max)), bounds=lambda: (p.min, p.max),
                         ix=(i, None))
        if not enabled:
            sl.state(["disabled"])
            return
        self._arrow_keys(sl, move, is_int)

        def reset(_e=None):
            # Back to its value when the shader was loaded or last saved, as Whorld's
            # (Reset above the list goes back to the shader's own defaults)
            set_value(self._loaded.get(key, p.default))
            return "break"
        for seq in _RIGHT_CLICK:
            sl.bind(seq, reset)
            val_lbl.bind(seq, reset)

        def edit(_e=None):
            val_entry.delete(0, "end")
            val_entry.insert(0, val_lbl.cget("text"))
            val_lbl.pack_forget()
            val_entry.pack(fill="both", expand=True)
            val_entry.focus_set()
            val_entry.select_range(0, "end")

        def finish(apply):
            if not val_entry.winfo_ismapped():
                return
            txt = val_entry.get().strip()
            val_entry.pack_forget()
            val_lbl.pack(fill="both", expand=True)
            if apply:
                try:
                    set_value(float(txt))
                except ValueError:
                    pass
        val_lbl.bind("<Button-1>", edit)
        val_lbl.configure(cursor="xterm")
        val_entry.bind("<Return>", lambda e: finish(True))
        val_entry.bind("<KP_Enter>", lambda e: finish(True))
        val_entry.bind("<FocusOut>", lambda e: finish(True))
        val_entry.bind("<Escape>", lambda e: finish(False))

    def _color_control(self, body, i, p, enabled):
        rgba = (list(p.default) + [1.0] * 4)[:4]

        def hexcol(c):
            return "#%02x%02x%02x" % tuple(int(max(0, min(1, x)) * 255) for x in c[:3])

        def pick():
            res = colorchooser.askcolor(color=hexcol(rgba), title=p.display())
            if res and res[0]:
                rgba[:3] = [c / 255.0 for c in res[0]]
                btn.set_colour(hexcol(rgba))
                self._set_value(i, p, list(rgba))
        btn = W.Button(body, "", pick, width=6, enabled=enabled, bg=hexcol(rgba), hover=hexcol(rgba))
        btn.configure(highlightthickness=1, highlightbackground=W.BORDER)
        btn.pack(side="left")
        alpha_slider = []

        def set_channel(v, c):
            rgba[c] = min(max(float(v), 0.0), 1.0)
            btn.set_colour(hexcol(rgba))
            if c == 3 and alpha_slider:
                alpha_slider[0].set(rgba[3])
            self._set_value(i, p, list(rgba))
        for c in range(4 if p.glsl_type == "vec4" else 3):
            self._add_remote(enabled, p, "range", lambda c=c: rgba[c], lambda v, c=c: set_channel(v, c),
                             part="RGBA"[c], ix=(i, c))
        if p.glsl_type == "vec4":
            W.label(body, "alpha").pack(side="left", padx=(8, 2))

            def alpha(v):
                rgba[3] = float(v)
                self._set_value(i, p, list(rgba))
            sl = W.scale(body, 0, 1, command=alpha)
            alpha_slider.append(sl)
            sl.set(rgba[3])
            sl.pack(side="left", fill="x", expand=True)
            if enabled:
                self._arrow_keys(sl, alpha)
            else:
                sl.state(["disabled"])

    def _live_value(self, i, p):
        return self.previewer.values.get(i, p.default) if self.previewer else p.default

    def _add_remote(self, enabled, p, kind, get, set, bounds=lambda: (0.0, 1.0), options=(), part="", ix=None):
        """Offer one value of a parameter for remote control (not one kept as a
        constant, whose widgets are disabled). part: the channel of a colour or point."""
        if enabled:
            name = (lambda: f"{p.display()} {part}") if part else p.display
            self._remote.append(RemoteControl(name, kind, get, set, bounds, options, ix))

    def _arrow_keys(self, sl, command, is_int=False):
        """Click a slider to focus it (its handle turns amber); Left/Right then
        step it by 1/100 of its range (1 for integers), within min/max."""
        sl.bind("<Button-1>", lambda e: sl.focus_set(), add=True)

        def step(e, direction):
            if self.key(e) == "break":      # a playlist key: over the picture, or with ⌘ / ⌥
                return "break"
            if e.state & (self._CMD | self._OPT):
                return None
            lo, hi = sorted((float(sl.cget("from")), float(sl.cget("to"))))
            d = 1.0 if is_int else (hi - lo) / 100.0
            sl.set(min(max(sl.get() + direction * d, lo), hi))
            command(sl.get())
            return "break"
        sl.bind("<Left>", lambda e: step(e, -1))
        sl.bind("<Right>", lambda e: step(e, 1))
        # ↑ / ↓ aren't a slider's: the playlist keys, else nothing (ttk's own
        # binding would move the slider without telling the shader).
        for k in ("<Up>", "<Down>"):
            sl.bind(k, lambda e: self.key(e) or "break")
