"""The Modulation window (View > Modulation, ⌥⌘7, as Whorld's Modulation
panel): audio modulation's rows (modulation.py) as a table, with the switch
(Audio > Audio Modulation, ⌘'), Depth, what the input hears and the beat.

At the top: the meters (Level, the bands and Brightness as bars; Hit, Kick and
Hats as lights), then the beat: a light on each beat, the tempo and the count
(bar and beat), the phrase (a box a bar, 8 bars), and the buttons that keep the
count with the music: Reset to 1.1 and − / + (a beat; with ⇧ a bar, with ⌥
half a beat), as the Audio menu's.

Columns: On, Source, the beat source's length, shape and phase (Beats and the
Beat LFO), a live meter of the row, Target (a parameter by position, named
after the playing shader's, or an action), Amount (% of the parameter's range),
Curve, Polarity, Threshold (Gate and actions on levels), Attack, Release and
Offset (ms). Changes apply at once. Export… and Import… write and read the rows
as a file. It's an ordinary window: it can sit beside GLim or on another screen
while you tune."""

import json
import os
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

import fast_widgets as W
import modulation as MOD
import notap_input
import theme as T
from audio_input import PULSES, SOURCE_NAMES, SOURCES

METER_MS = 40
FLASH_S = 0.12              # a hit's or beat's light stays on this long
PARAM_TARGETS_MIN = 12      # Parameter 1..12 offered even for a shader with fewer
POLARITY_NAMES = {"up": "Up", "centered": "Centered"}
SOURCE_LABELS = dict(SOURCE_NAMES, beats="Beats", lfo="Beat LFO", **notap_input.SOURCE_NAMES)
UNIT_NAMES = {"beats": "Beats", "bars": "Bars"}
BARS = ("level", "bass", "low_mid", "high_mid", "treble", "brightness")
EXPORT_NAME = "GLim Modulation.json"


class ModulationWindow(ctk.CTkToplevel):
    _open = None

    @classmethod
    def show(cls, app):
        win = cls._open
        if win is None or not win.winfo_exists():
            win = cls._open = cls(app)
        win.deiconify()
        win.lift()
        win.focus_force()
        return win

    def __init__(self, app):
        super().__init__(app)
        self.app, self.audio = app, app.audio
        self.title("Modulation")
        self.configure(fg_color=T.WINDOW)
        self.geometry(f"{W.px(1320)}x{W.px(470)}")
        self.minsize(W.px(900), W.px(320))
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Command-w>" if app.tk.call("tk", "windowingsystem") == "aqua" else "<Control-w>",
                  lambda e: self.close())
        self._flash = {}                    # light name -> when it was lit
        self._counts = {}                   # pulse name -> its last count
        self._last_beat = None
        self._link_text = self._notap_text = None

        top = tk.Frame(self, bg=T.WINDOW)          # a Tk frame: the slider takes its background
        top.pack(fill="x", padx=14, pady=(12, 4))
        self.var_on = tk.BooleanVar(value=self.audio.on)
        # the switch and Depth in frames of their own: MIDI Learn tints those
        sw_box = tk.Frame(top, bg=T.WINDOW)
        sw_box.pack(side="left")
        sw = ctk.CTkSwitch(sw_box, text="Audio Modulation", variable=self.var_on,
                           command=lambda: self.audio.set_on(self.var_on.get()))
        sw.pack(padx=3, pady=3)
        W.tip(sw, f"All the rows on or off; off, the shaders play as they are "
                  f"(Audio › Audio Modulation, {W.keys(chr(0x2318) + chr(39))}).")
        depth_box = tk.Frame(top, bg=T.WINDOW)
        depth_box.pack(side="left", padx=(20, 0))
        ctk.CTkLabel(depth_box, text="Depth", text_color=T.DIM).pack(side="left", padx=(4, 6))
        self.depth = W.Scale(depth_box, 0, 100, command=lambda v: self._depth_moved(float(v)))
        self.depth.configure(length=W.px(160))
        self.depth.set(self.audio.modulator.depth * 100)
        self.depth.pack(side="left")
        W.tip(self.depth, "Scales every row: 0 is none, 100% as set.")
        self.lbl_depth = ctk.CTkLabel(depth_box, text="", width=44, font=T.mono(12))
        self.lbl_depth.pack(side="left", padx=(6, 0))
        self.btn_input = ctk.CTkButton(top, text="", width=10, fg_color="transparent", text_color=T.DIM,
                                       hover_color=T.BUTTON_HOVER, command=lambda: app.show_settings("Input"))
        self.btn_input.pack(side="right")
        W.tip(self.btn_input, "The audio input: choose it in Settings › Input › Audio.")

        # What the input hears: bars and lights, then the beat
        self.meters = tk.Canvas(self, height=W.px(34), highlightthickness=0, bd=0, bg=T.WINDOW)
        self.meters.pack(fill="x", padx=14, pady=(2, 4))
        W.tip(self.meters, "What GLim hears, live: the level, the bands and the brightness; lights for "
                           "the hits (any, the kick, the hats).")
        beat = tk.Frame(self, bg=T.WINDOW)
        beat.pack(fill="x", padx=14, pady=(0, 6))
        self.beat_canvas = tk.Canvas(beat, height=W.px(24), width=W.px(560), highlightthickness=0, bd=0,
                                     bg=T.WINDOW)
        self.beat_canvas.pack(side="left")
        W.tip(self.beat_canvas, "The beat, from NoTap, Ableton Link or the music: a light on each "
                                "beat, the tempo, the count (bar · beat) and the phrase (a box a bar, "
                                "8 bars). It learns the tempo from the hits and keeps a steady beat "
                                "through kicks it can't hear (a busy mix, a breakdown).")
        b = ctk.CTkButton(beat, text="Reset to 1.1", width=96, command=self.audio.reset_to_one)
        b.pack(side="left", padx=(12, 4))
        learn = [(sw_box, "mod_on"), (depth_box, "mod_depth"), (b, "reset_one")]
        W.tip(b, f"Press just before the \"one\" (a drop, the start of a phrase): the next beat becomes "
                 f"bar 1, beat 1; a press up to 100 ms late makes the beat just gone 1.1 "
                 f"(Audio › Reset to 1.1, {W.keys(chr(0x2318) + chr(92))}).")
        for text, d, tip in (("−", -1, f"The count a beat back, so the music's \"one\" comes a beat later "
                                         f"in it; with ⇧ a bar, with ⌥ half a beat (a beat found on the "
                                         f"off-beats). Nothing fires, and waves ease to their new place. "
                                         f"While NoTap or Ableton Link drives the beat, by bars (they set "
                                         f"the beat within the bar) "
                                         f"(Audio › Beat Back, {W.keys('⌘[')})."),
                             ("+", 1, f"The count a beat on; with ⇧ a bar, with ⌥ half a beat "
                                      f"(Audio › Beat Forward, {W.keys('⌘]')}).")):
            btn = ctk.CTkButton(beat, text=text, width=30)
            btn.pack(side="left", padx=2)
            btn.bind("<Button-1>", lambda e, d=d: self._nudge_click(e, d), add="+")
            W.tip(btn, tip)
            learn.append((btn, "beat_back" if d < 0 else "beat_forward"))

        bf = tk.Frame(self, bg=T.WINDOW)
        bf.pack(fill="x", padx=14, pady=(0, 6))
        lbl = ctk.CTkLabel(bf, text="Beat from", text_color=T.DIM)
        lbl.pack(side="left", padx=(4, 8))
        names = dict(self.audio.beat_choices())
        self.seg_beat = ctk.CTkSegmentedButton(bf, values=list(names.values()),
                                               command=lambda v: self.audio.set_beat_from(_key(names, v)))
        self.seg_beat.pack(side="left")
        tip = ("What drives Beats, the Beat LFO and the shaders' tempo (Audio › Beat From). NoTap: a NoTap hub on "
               "the network, which itself follows Ableton Link, MIDI clock or the music. Ableton Link: Ableton Live "
               "and other Link apps, straight from them. Music: the beat GLim hears in its audio input; it also "
               "stands in until the others have a beat.")
        for w in (lbl, *self.seg_beat.winfo_children()):    # a segmented button takes no bindings itself
            if isinstance(w, (ctk.CTkLabel, ctk.CTkButton)):
                W.tip(w, tip)
        self.cb_sync = None
        if self.audio.link:
            self.var_sync = tk.BooleanVar(value=self.audio.link.sync)
            self.cb_sync = ctk.CTkCheckBox(bf, text="Start/Stop sync", variable=self.var_sync,
                                           command=lambda: self.audio.set_link_sync(self.var_sync.get()))
            W.tip(self.cb_sync, "Beats only while the Link session plays (Ableton Live's transport, for one); "
                                "the count starts at the bar where it started.")
        self.lbl_link = ctk.CTkLabel(bf, text="", text_color=T.DIM, font=T.ui(12), anchor="w")
        self.lbl_link.pack(side="left", padx=(16, 0))
        nt = tk.Frame(self, bg=T.WINDOW)
        nt.pack(fill="x", padx=14, pady=(0, 6))
        self.var_notap = tk.BooleanVar(value=self.audio.notap_on)
        sw = ctk.CTkSwitch(nt, text="NoTap Sound", variable=self.var_notap,
                           command=lambda: self.audio.set_notap(self.var_notap.get()))
        sw.pack(side="left")
        W.tip(sw, "Takes the sound from a NoTap hub on the network, found by itself: its level, its bands, "
                  "the hits in each, and its drops, build and intensity join the rows' sources (Audio › NoTap Sound). Works without an audio "
                  "input, and with any beat.")
        self.lbl_notap = ctk.CTkLabel(nt, text="", text_color=T.DIM, font=T.ui(12), anchor="w")
        self.lbl_notap.pack(side="left", padx=(16, 0))
        self.table = ctk.CTkScrollableFrame(self, fg_color=T.INSET)
        self.table.pack(fill="both", expand=True, padx=14)
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=14, pady=(6, 12))
        b = ctk.CTkButton(foot, text="+", width=36, command=self.audio.add_row)
        b.pack(side="left")
        W.tip(b, "Add a row (a copy of the last one).")
        for text, fn, tip in (("Import…", self._import, "Rows from a file exported here (they replace these)."),
                              ("Export…", self._export, "These rows as a file, to keep or to use on "
                                                        "another computer.")):
            btn = ctk.CTkButton(foot, text=text, width=84, command=fn)
            btn.pack(side="right", padx=(6, 0))
            W.tip(btn, tip)
        ctk.CTkLabel(foot, text="Amount is a share of the parameter's range; parameters are by position, "
                                "as with MIDI, so a row works for every shader. Beats and the Beat LFO count "
                                "from the one (Reset to 1.1).", text_color=T.DIM, font=T.ui(12),
                     anchor="w", justify="left", wraplength=700).pack(side="left", padx=12)
        self._sig = None
        self._row_widgets = []
        self.refresh()
        lv = getattr(app.editor, "learn", None)     # MIDI Learn picks these too
        if lv:
            for w, target in learn:
                lv.register(w, target)
            if lv.active:
                lv.refresh()
        self._job = self.after(METER_MS, self._tick)
        self.after(10, lambda: T.colour_title_bar(self))

    def close(self):
        ModulationWindow._open = None
        if self._job:
            self.after_cancel(self._job)
        self.destroy()

    # ── The table ────────────────────────────────────────────────────────────

    def _targets(self):
        """[(key, label)]: Parameter 1.., named for the playing shader, then the actions."""
        controls = self.app.editor.remote_controls()
        used = max([MOD.param_number(r["target"]) for r in self.audio.rows] + [0])
        out = []
        for n in range(1, max(len(controls), used, PARAM_TARGETS_MIN) + 1):
            name = controls[n - 1].name() if n <= len(controls) else ""
            out.append((f"param:{n}", f"Parameter {n}" + (f" ({name})" if name else "")))
        return out + list(MOD.ACTIONS.items())

    def refresh(self):
        """Rebuild the rows if they, their sources or the targets changed; else
        update the switch and Depth."""
        self.var_on.set(self.audio.on)
        self.seg_beat.set(dict(self.audio.beat_choices())[self.audio.beat_from])
        if self.cb_sync:                    # Link's own
            self.var_sync.set(self.audio.link.sync)
            if self.audio.link_on:
                self.cb_sync.pack(side="left", padx=(16, 0), before=self.lbl_link)
            else:
                self.cb_sync.pack_forget()
        self.var_notap.set(self.audio.notap_on)
        depth = self.audio.modulator.depth
        self.lbl_depth.configure(text=f"{round(depth * 100)}%")
        if abs(self.depth.get() - depth * 100) > 0.5:
            self.depth.set(depth * 100)
        targets = self._targets()
        rows = self.audio.rows
        sig = (len(rows), tuple(r["source"] for r in rows), tuple(targets), self.audio.notap.offered())
        if sig == self._sig:
            return
        self._sig = sig
        for w in self.table.winfo_children():
            w.destroy()
        self._row_widgets = []
        grid = self._grid = tk.Frame(self.table, bg=T.INSET)    # one grid: the headings line up
        grid.pack(fill="x", anchor="w")
        beats = any(r["source"] in MOD.BEAT_SOURCES for r in rows)
        heads = ("On", "Source", "Length · Shape · Phase" if beats else "", "Live", "Target", "Amount", "",
                 "Curve", "Polarity", "Thresh.", "Attack", "Release", "Offset")
        for col, text in enumerate(heads):
            ctk.CTkLabel(grid, text=text, anchor="w", text_color=T.DIM, font=T.ui(12)).grid(
                row=0, column=col, sticky="w", padx=3)
        if not rows:
            ctk.CTkLabel(grid, text="No rows yet: click + to add one.", text_color=T.DIM).grid(
                row=1, column=0, columnspan=13, sticky="w", padx=6, pady=8)
        labels = dict(targets)
        for i, row in enumerate(rows):
            self._row_widgets.append(self._row(i, row, targets, labels))

    def _entry(self, parent, i, key, width, scale=1.0, fmt="{:g}", parse=None):
        """A number box for the row's key, applied on Return or leaving it."""
        a = self.audio
        e = ctk.CTkEntry(parent, width=width, justify="right", font=T.mono(12))
        e.insert(0, fmt.format(round(a.rows[i][key] * scale, 2)))

        def commit(_e=None):
            text = e.get().strip().rstrip("%msº° ")
            try:
                v = parse(text) if parse else float(text) / scale
                a.update_row(i, **{key: v})
            except (ValueError, ZeroDivisionError):
                pass
            e.delete(0, "end")
            e.insert(0, fmt.format(round(a.rows[i][key] * scale, 2)))
        for ev in ("<Return>", "<KP_Enter>", "<FocusOut>"):
            e.bind(ev, commit, add="+")
        return e

    def _row(self, i, row, targets, labels):
        a, r, n = self.audio, self._grid, i + 1
        cell = dict(row=n, padx=3, pady=2, sticky="w")
        on = tk.BooleanVar(value=row["on"])
        ctk.CTkCheckBox(r, text="", variable=on, width=24,
                        command=lambda: a.update_row(i, on=on.get())).grid(column=0, **cell)
        offered = SOURCES + MOD.BEAT_SOURCES + a.notap.offered()     # and the row's own, if NoTap is off
        offered += (row["source"],) if row["source"] not in offered else ()
        src = ctk.CTkOptionMenu(r, values=[SOURCE_LABELS[s] for s in offered], width=124,
                                command=lambda v: a.update_row(i, source=_key(SOURCE_LABELS, v)))
        src.set(SOURCE_LABELS[row["source"]])
        src.grid(column=1, **cell)
        if row["source"] in MOD.BEAT_SOURCES:
            box = tk.Frame(r, bg=T.INSET)
            box.grid(column=2, **cell)
            length = self._entry(box, i, "length", 44, parse=_length)
            length.pack(side="left")
            W.tip(length, "How many beats or bars: any length, 1/16 beat to 128 bars (fractions such as 1/3 too).")
            unit = ctk.CTkOptionMenu(box, values=list(UNIT_NAMES.values()), width=70,
                                     command=lambda v: a.update_row(i, unit=_key(UNIT_NAMES, v)))
            unit.set(UNIT_NAMES[row["unit"]])
            unit.pack(side="left", padx=(3, 0))
            if row["source"] == "lfo":
                shape = ctk.CTkOptionMenu(box, values=list(MOD.SHAPE_NAMES.values()), width=100,
                                          command=lambda v: a.update_row(i, shape=_key(MOD.SHAPE_NAMES, v)))
                shape.set(MOD.SHAPE_NAMES[row["shape"]])
                shape.pack(side="left", padx=(3, 0))
            phase = self._entry(box, i, "phase", 44, fmt="{:g}°")
            phase.pack(side="left", padx=(3, 0))
            W.tip(phase, "Where the one falls in each cycle, in degrees (180: half way).")
        meter = tk.Canvas(r, width=W.px(56), height=W.px(10), bg=T.LINE, highlightthickness=0, bd=0)
        meter.grid(column=3, **cell)
        bar = meter.create_rectangle(0, 0, 0, W.px(10), fill=T.ACCENT, width=0)
        tgt = ctk.CTkOptionMenu(r, values=[label for _k, label in targets], width=168,
                                command=lambda v: a.update_row(i, target=_key(dict(targets), v)))
        tgt.set(labels.get(row["target"], row["target"]))
        tgt.grid(column=4, **cell)
        lbl = ctk.CTkLabel(r, text=f"{round(row['amount'] * 100):+d}%", width=44, anchor="e", font=T.mono(12))

        def moved(v):
            v = round(float(v))
            lbl.configure(text=f"{v:+d}%")
            a.update_row(i, amount=v / 100)
        amount = W.Scale(r, -100, 100, command=moved)
        amount.configure(length=W.px(100))
        amount.set(row["amount"] * 100)
        amount.grid(column=5, **cell)
        lbl.grid(column=6, **cell)
        curve = ctk.CTkOptionMenu(r, values=[MOD.CURVE_NAMES[c] for c in MOD.CURVES], width=76,
                                  command=lambda v: a.update_row(i, curve=_key(MOD.CURVE_NAMES, v)))
        curve.set(MOD.CURVE_NAMES[row["curve"]])
        curve.grid(column=7, **cell)
        pol = ctk.CTkOptionMenu(r, values=list(POLARITY_NAMES.values()), width=92,
                                command=lambda v: a.update_row(i, polarity=_key(POLARITY_NAMES, v)))
        pol.set(POLARITY_NAMES[row["polarity"]])
        pol.grid(column=8, **cell)
        self._entry(r, i, "threshold", 52, scale=100, fmt="{:g}%").grid(column=9, **cell)
        self._entry(r, i, "attack", 52).grid(column=10, **cell)
        self._entry(r, i, "release", 52).grid(column=11, **cell)
        for col, tip in ((10, "Attack, ms: how fast the row follows the source up (a pulse rises at once)."),
                         (11, "Release, ms: how fast it falls back (a pulse falls over about this)."),
                         (9, "The level a Gate opens at, and an action on a level fires at (going up).")):
            W.tip(r.grid_slaves(row=n, column=col)[0], tip)
        off = self._entry(r, i, "offset", 52)
        off.grid(column=12, **cell)
        W.tip(off, "Offset, ms: later (or, for the beat, earlier when negative), -300 to 300: to line the row up "
                   "with what you hear. Hits can only be delayed.")
        x = ctk.CTkButton(r, text="✕", width=26, height=24, fg_color="transparent", text_color=T.DIM,
                          hover_color=T.BUTTON_HOVER, command=lambda: a.remove_row(i))
        x.grid(column=13, **cell)
        W.tip(x, "Remove this row.")
        return meter, bar

    def _depth_moved(self, v):
        self.audio.set_depth(v / 100)
        self.lbl_depth.configure(text=f"{round(v)}%")

    def _nudge_click(self, e, d):
        """− / +: a beat; with ⇧ a bar; with ⌥ (Alt) half a beat."""
        alt = 0x10 if self.app.tk.call("tk", "windowingsystem") == "aqua" else 0x20000
        if e.state & alt:
            self.audio.nudge(d * 0.5)
        elif e.state & 0x1:
            self.audio.nudge(d * 4)
        else:
            self.audio.nudge(d)

    # ── Export / Import ──────────────────────────────────────────────────────

    def _export(self):
        path = filedialog.asksaveasfilename(parent=self, title="Export Modulation", initialfile=EXPORT_NAME,
                                            defaultextension=".json", filetypes=[("Modulation", "*.json")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.audio.export_data(), f, indent=1)
            self.app.log(f"Modulation exported to {os.path.basename(path)}.")
        except OSError as e:
            messagebox.showerror("Export Modulation", str(e), parent=self)

    def _import(self):
        path = filedialog.askopenfilename(parent=self, title="Import Modulation",
                                          filetypes=[("Modulation", "*.json"), ("All Files", "*.*")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            messagebox.showerror("Import Modulation", f"Couldn't read it: {e}", parent=self)
            return
        if not self.audio.import_data(data):
            messagebox.showerror("Import Modulation", "That isn't a modulation file exported from GLim.",
                                 parent=self)
            return
        self.app.log(f"Modulation imported from {os.path.basename(path)}.")

    # ── Live ─────────────────────────────────────────────────────────────────

    def _tick(self):
        self._job = None
        if not self.winfo_exists():
            return
        import time
        now = time.perf_counter()
        a = self.audio
        self.btn_input.configure(text=(f"Input: {a.label()}" + ("" if a.running else f" ({a.error or 'off'})"))
                                 if a.device else "No audio input: choose one in Settings › Input")
        latest = a.latest()
        if latest:
            for k in PULSES:
                if latest["hits"][k] != self._counts.get(k, latest["hits"][k]):
                    self._flash[k] = now
                self._counts[k] = latest["hits"][k]
        self._draw_meters(latest["sources"] if latest else {}, now)
        self._draw_beat(latest["beat"] if latest else None, now, bool(latest and latest.get("input", True)))
        if self._link_text != (t := a.beat_status()):
            self._link_text = t
            self.lbl_link.configure(text=t)
        if self._notap_text != (t := a.notap.status()):
            self._notap_text = t
            self.lbl_notap.configure(text=t)
        for i, (meter, bar) in enumerate(self._row_widgets):
            v = a.live(i) if latest else 0.0
            meter.coords(bar, 0, 0, int(meter.winfo_width() * min(max(v, 0.0), 1.0)), meter.winfo_height())
        if self._sig and self._sig[2:] != (tuple(self._targets()), a.notap.offered()):
            self.refresh()                  # another shader: the targets' names; or the hub's bands
        self._job = self.after(METER_MS, self._tick)

    def _draw_meters(self, sources, now):
        c = self.meters
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        n = len(BARS) + 1
        cell = max(w // n, 1)
        y = h - W.px(8)
        for k, s in enumerate(BARS):
            x = k * cell
            c.create_text(x + 2, 2, text=SOURCE_NAMES[s], anchor="nw", fill=T.DIM, font=T.ui(11))
            v = min(max(sources.get(s, 0.0), 0.0), 1.0)
            c.create_rectangle(x + 2, y, x + cell - 8, h - 2, fill=T.LINE, width=0)
            if v > 0:
                c.create_rectangle(x + 2, y, x + 2 + (cell - 10) * v, h - 2, fill=T.ACCENT, width=0)
        x = len(BARS) * cell
        r = W.px(5)
        for k, s in enumerate(PULSES):
            lx = x + 4 + k * (cell // 3)
            lit = now - self._flash.get(s, -1) < FLASH_S
            c.create_oval(lx, y - 2 - r, lx + 2 * r, y - 2 + r, fill=T.AMBER if lit else T.LINE, width=0)
            c.create_text(lx + 2 * r + 3, y - 2, text=SOURCE_NAMES[s], anchor="w", fill=T.DIM, font=T.ui(11))

    def _draw_beat(self, beat, now, hearing=True):
        c = self.beat_canvas
        c.delete("all")
        h = c.winfo_height()
        r = W.px(6)
        bb = beat and beat.get("bar_beat")
        if beat and beat.get("locked") and bb and bb != self._last_beat:
            self._flash["beat"] = now
        self._last_beat = bb if beat and beat.get("locked") else None
        lit = now - self._flash.get("beat", -1) < FLASH_S
        c.create_oval(2, h / 2 - r, 2 + 2 * r, h / 2 + r, fill=T.ACCENT if lit else T.LINE, width=0)
        src = {"link": " · Ableton Link", "notap": " · NoTap"}.get(beat.get("source") if beat else None, "")
        if not beat or (not hearing and not src):
            text = "Beat: no input"             # (the Beat from row says when another's comes)
        elif not beat.get("tempo"):
            text = "Listening for the beat…"
        else:
            if beat.get("locked") and bb:
                text = f"{beat['tempo']:.1f} BPM · bar {bb[0]} · beat {bb[1]}{src}"
            else:
                text = (f"{beat['tempo']:.1f} BPM · " + ("stopped" if src else "looking for the beat again") + src)
        c.create_text(2 * r + 10, h / 2, text=text, anchor="w", fill=T.FG, font=T.ui(12))
        # The phrase: a box a bar, 8 bars; the current one filled
        size = W.px(12)
        x0 = W.px(330)
        cur = ((bb[0] - 1) % 8) if (beat and beat.get("locked") and bb) else None
        for k in range(8):
            x = x0 + k * (size + 4)
            c.create_rectangle(x, h / 2 - size / 2, x + size, h / 2 + size / 2,
                               fill=T.ACCENT if k == cur else "", outline=T.DIM if k != cur else T.ACCENT)
        c.create_text(x0 + 8 * (size + 4) + 4, h / 2, text="phrase", anchor="w", fill=T.DIM, font=T.ui(11))


def _key(names, label):
    return next((k for k, v in names.items() if v == label), label)


def _length(text):
    """"4", "0.5", "1/3" -> beats or bars."""
    if "/" in text:
        a, b = text.split("/", 1)
        return float(a) / float(b)
    return float(text)
