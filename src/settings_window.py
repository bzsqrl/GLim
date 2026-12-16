"""GLim's Settings window: GLim > Settings… (⌘,) on macOS, File > Settings… on
Windows, and the gear in Studio's tools row. Tabs follow Whorld's Settings, so the two apps keep
the same things in the same places: General (the shader folder loaded at
launch, update checks), Appearance (the sqrl theme, shared with Whorld) and
Input (OSC remote control, MIDI and the audio input). Changes apply at once;
there's no OK button."""
import os
import time
import tkinter as tk
from tkinter import colorchooser

import customtkinter as ctk

import app_audio
import audio_control
import fast_widgets as W
import midi_remote
import osc_remote
import theme as T
from glim import folders as fffolders
from glim import prefs as ffprefs
from glim import themes
from glim import updates as ffupdates

TABS = ("General", "Appearance", "Input")
WIDTH = 520
STATUS_MS = 1000            # how often the OSC and MIDI status lines are refreshed
APPLY_DELAY_MS = 120        # a theme change reaches GLim's windows this long after the last
ALL_INPUTS = "All inputs"
NO_AUDIO = "None"
APPS_HEADING = "Sound from apps"           # a heading in the Input menu (choosing it does nothing)
METER_MS = 60


class SettingsWindow(ctk.CTkToplevel):
    _open = None             # the one window, while it's open
    _last_tab = TABS[0]

    @classmethod
    def show(cls, app, tab=None):
        """Open it (or bring it forward), on `tab` if given."""
        win = cls._open
        if win is None or not win.winfo_exists():
            win = cls._open = cls(app)
        if tab:
            win.select(tab)
        win.deiconify()
        win.lift()
        win.focus_force()
        return win

    def __init__(self, app):
        super().__init__(app)
        self.withdraw()
        self.app = app
        self.title("Settings")
        self.transient(app)
        self.resizable(False, False)
        self.configure(fg_color=T.WINDOW)

        self.tabs = ctk.CTkSegmentedButton(self, values=list(TABS), command=self.select,
                                           font=T.ui(13, "bold"))
        self.tabs.pack(pady=(14, 6))
        # The pages scroll when one is taller than the screen leaves room for
        # (Input, on a 1080p screen at 125%); the scrollbar shows only then
        self.body = ctk.CTkScrollableFrame(self, fg_color=T.WINDOW, corner_radius=0, border_width=0)
        self.body.pack(fill="both", expand=True)
        self.pages = {}
        for name in TABS:
            page = ctk.CTkFrame(self.body, width=WIDTH, border_width=1)
            self.pages[name] = page
        self._build_general(self.pages["General"])
        self._build_appearance(self.pages["Appearance"])
        self._build_input(self.pages["Input"])
        self.select(SettingsWindow._last_tab)

        self.bind("<Escape>", lambda e: self.close())
        self.bind("<Command-w>" if app.tk.call("tk", "windowingsystem") == "aqua" else "<Control-w>",
                  lambda e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)

        self.update_idletasks()             # near the top of GLim's window, centred
        x = app.winfo_rootx() + (app.winfo_width() - self.winfo_reqwidth()) // 2
        y = min(app.winfo_rooty() + 80, self.winfo_screenheight() - self.winfo_reqheight() - 80)
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.after(10, lambda: T.colour_title_bar(self))
        self._status_job = None
        self._refresh_status()

    def select(self, name):
        SettingsWindow._last_tab = name
        self.tabs.set(name)
        for n, page in self.pages.items():
            page.pack_forget()
        self.pages[name].pack(fill="both", expand=True, padx=16, pady=(4, 16))
        for n, button in self.tabs._buttons_dict.items():         # as the Queue / Studio tabs
            button.configure(text_color=T.FG if n == name else T.DIM)
        self._fit()

    def _fit(self):
        """Size the scrolling area to the page, up to what the screen has room
        for, and keep the window on the screen."""
        self.update_idletasks()
        s = ctk.ScalingTracker.get_widget_scaling(self)
        page = self.pages[SettingsWindow._last_tab]
        need_w = page.winfo_reqwidth() + round(32 * s)
        need_h = page.winfo_reqheight() + round(20 * s)
        screen_h = self.winfo_screenheight()
        room = screen_h - self.tabs.winfo_reqheight() - round(150 * s)   # title bar, taskbar, margins
        bar = self.body._scrollbar
        if need_h > room:
            bar.grid()
        else:
            bar.grid_remove()
        self.body.configure(width=need_w / s, height=min(need_h, room) / s)
        self.update_idletasks()
        self.body._parent_canvas.yview_moveto(0)
        if self.winfo_viewable():           # moved up if its bottom would be off the screen
            bottom = screen_h - round(60 * s)
            y = self.winfo_rooty()
            if y + self.winfo_reqheight() > bottom:
                self.geometry(f"+{self.winfo_x()}+{max(0, bottom - self.winfo_reqheight())}")

    def close(self):
        SettingsWindow._open = None
        if self._status_job:
            self.after_cancel(self._status_job)
            self._status_job = None
        if getattr(self, "_meter_job", None):
            self.after_cancel(self._meter_job)
            self._meter_job = None
        self.destroy()

    # ── Pieces ───────────────────────────────────────────────────────────────

    def _section(self, page, text, first=False):
        T.section(page, text, anchor="w").pack(fill="x", padx=16, pady=(14 if first else 20, 4))

    def _caption(self, page, text, **kw):
        label = ctk.CTkLabel(page, text=text, font=T.ui(12), text_color=T.DIM, anchor="w",
                             justify="left", wraplength=WIDTH - 40, **kw)
        label.pack(fill="x", padx=16, pady=(2, 0))
        return label

    def _end(self, page):
        """Close a page: room under its last line, and the same width for
        every tab, so the window doesn't change width as tabs switch."""
        tk.Frame(page, width=WIDTH - 40, height=14, bg=T.PANEL, highlightthickness=0).pack(padx=20, pady=(0, 3))   # clear of the border

    # ── General ──────────────────────────────────────────────────────────────

    def _build_general(self, page):
        self._section(page, "Shaders", first=True)
        row = ctk.CTkFrame(page, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(4, 0))
        self.lbl_folder = ctk.CTkLabel(row, text="", font=T.mono(12), anchor="w",
                                       fg_color=T.INSET, corner_radius=6)
        self.lbl_folder.pack(side="left", fill="x", expand=True, ipadx=8)
        self.btn_folder_default = ctk.CTkButton(row, text="Default", width=70,
                                                command=lambda: self._set_folder(None))
        self.btn_folder_default.pack(side="right", padx=(6, 0))
        ctk.CTkButton(row, text="Choose…", width=80, command=self._choose_folder).pack(side="right", padx=(6, 0))
        self._caption(page, "GLim loads every shader in this folder into the Queue when it "
                            "starts, and plays the first. Adding a folder to the Queue (Add "
                            "Folder…, or dropping one) makes it this folder too. Default is "
                            "Documents › GLim › Shaders.")
        self._show_folder()

        self._section(page, "Playlist")
        from editor_panel import CROSSFADES, crossfade_seconds
        row = ctk.CTkFrame(page, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(4, 0))
        ctk.CTkLabel(row, text="Crossfade").pack(side="left")
        labels = {s: ("Off" if s == 0 else f"{s:g} s") for s in CROSSFADES}
        now = crossfade_seconds()
        self.menu_crossfade = ctk.CTkOptionMenu(
            row, values=list(labels.values()), width=90,
            command=lambda label: self._set_crossfade(next(s for s, l in labels.items() if l == label)))
        self.menu_crossfade.set(labels.get(now, f"{now:g} s"))
        self.menu_crossfade.pack(side="left", padx=(10, 0))
        self._caption(page, "Playlist changes (Auto Advance, Next and Previous, Go, Random, a click in "
                            "the Playlist, OSC) mix from the shader playing into the next over this "
                            "time, both moving. Opening a file or Analyze changes at once.")

        self._section(page, "Updates")
        self.var_updates = tk.BooleanVar(value=ffupdates.auto_enabled())
        ctk.CTkCheckBox(page, text="Check for updates automatically", variable=self.var_updates,
                        command=lambda: ffupdates.set_auto(self.var_updates.get())
                        ).pack(anchor="w", padx=16, pady=(4, 0))
        self._caption(page, "Once a day, GLim asks GitHub whether a newer version has been "
                            "released. Only GLim's version number is sent.")
        self._end(page)

    def _set_crossfade(self, seconds):
        data = ffprefs.load()
        data["crossfade"] = seconds
        ffprefs.save(data)

    def _show_folder(self):
        chosen = fffolders.chosen_startup_folder()
        d = fffolders.startup_folder()
        text = fffolders.display(d)
        if chosen and os.path.normcase(chosen) != os.path.normcase(d):
            text = f"{fffolders.display(chosen)} (missing: using the default)"
        if len(text) > 44:                  # long paths: the middle goes, so the window keeps its width
            text = text[:16] + "…" + text[-27:]
        self.lbl_folder.configure(text=text, text_color=T.FG if os.path.isdir(d) else T.RED_TEXT)
        self.btn_folder_default.configure(state="normal" if chosen else "disabled")

    def _choose_folder(self):
        d = ctk.filedialog.askdirectory(parent=self, title="Folder of shaders to load at launch",
                                        initialdir=fffolders.startup_folder())
        if d:
            self._set_folder(d)
        self.lift()

    def _set_folder(self, d):
        fffolders.set_startup_folder(d)
        self.app.log(f"GLim will load {fffolders.display(fffolders.startup_folder())} when it starts.")
        self._show_folder()

    # ── Appearance ───────────────────────────────────────────────────────────

    def _build_appearance(self, page):
        self.choice = themes.load_choice()
        self._section(page, "Theme", first=True)
        row = ctk.CTkFrame(page, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(4, 0))
        self.menu_theme = ctk.CTkOptionMenu(row, values=themes.names(), width=200,
                                            command=self._theme_chosen)
        self.menu_theme.pack(side="left")
        self.btn_delete = ctk.CTkButton(row, text="Delete", width=70, command=self._delete_theme)
        self.btn_delete.pack(side="right")
        ctk.CTkButton(row, text="Save As…", width=84, command=self._save_as).pack(side="right", padx=(6, 6))

        self.preview = tk.Canvas(page, width=WIDTH - 40, height=140, highlightthickness=0, bd=0,
                                 bg=T.PANEL)
        self.preview.pack(padx=16, pady=(10, 0))
        self.lbl_theme_note = self._caption(page, "")      # Import's problems
        self._apply_job = None

        self._section(page, "Accent")
        row = ctk.CTkFrame(page, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(4, 0))
        self.swatches = tk.Canvas(row, height=26, width=(len(themes.ACCENTS) + 2) * 30,
                                  highlightthickness=0, bd=0, bg=T.PANEL)
        self.swatches.pack(side="left")
        self.swatches.bind("<Button-1>", self._swatch_clicked)
        ctk.CTkButton(row, text="Theme's", width=70,
                      command=lambda: self._set("accent", None)).pack(side="right")

        self._section(page, "Background")
        row = tk.Frame(page, bg=T.PANEL)            # a Tk frame: the slider takes its background
        row.pack(fill="x", padx=16, pady=(4, 0))
        ctk.CTkLabel(row, text="Neutral", text_color=T.DIM, font=T.ui(12)).pack(side="left")
        self.scale_tint = W.Scale(row, 0, 1, command=lambda v: self._set("tint", round(float(v), 2)))
        self.scale_tint.pack(side="left", fill="x", expand=True, padx=8)
        ctk.CTkLabel(row, text="Tinted", text_color=T.DIM, font=T.ui(12)).pack(side="left")
        ctk.CTkButton(row, text="Theme's", width=70,
                      command=lambda: self._set("tint", None)).pack(side="right", padx=(12, 0))
        self._caption(page, "How much of the accent's colour the greys carry. Theme's keeps "
                            "the theme's own greys.")

        row = ctk.CTkFrame(page, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(16, 0))
        ctk.CTkButton(row, text="Import…", width=84, command=self._import).pack(side="left")
        ctk.CTkButton(row, text="Export…", width=84, command=self._export).pack(side="left", padx=6)
        ctk.CTkButton(row, text="Show Themes Folder", command=self._show_themes
                      ).pack(side="left")
        self._caption(page, "The theme is shared by the sqrl apps (GLim, Whorld): choosing one "
                            "here chooses it there too. System follows the light or dark mode "
                            "and accent colour of your computer.")
        self._end(page)
        self._show_choice()

    def _resolved(self):
        c = self.choice
        mode, sys_accent = themes.system_appearance() if c["theme"] == themes.SYSTEM else ("dark", None)
        return themes.resolve(c["theme"], c["accent"], c["tint"], mode, sys_accent)

    def _set(self, key, value):
        self.choice[key] = value
        self._saved()

    def _theme_chosen(self, name):
        if name != self.choice["theme"]:
            self._choose_theme(name)

    def _choose_theme(self, name):
        """A theme with its own accent and greys: a custom accent or tint from
        before would cover the theme's colours (SQRL_THEMES.md)."""
        self.choice.update(theme=name, accent=None, tint=None)
        self._saved()

    def _show_choice(self):
        c = self.choice
        names = themes.names()
        self.menu_theme.configure(values=names)
        self.menu_theme.set(c["theme"])
        self.btn_delete.configure(state="disabled" if c["theme"] in themes.BUILT_IN
                                  or c["theme"] == themes.SYSTEM else "normal")
        mode, col = self._resolved()
        self.scale_tint.set(c["tint"] if c["tint"] is not None else 0)
        self._draw_swatches(col["accent"])
        self._draw_preview(mode, col)
        self.lbl_theme_note.configure(text="")

    def _saved(self):
        """The choice, saved for the suite: the preview at once, GLim (every
        window) a moment after the last change, so dragging Background
        recolours GLim once it settles rather than at every step."""
        themes.save_choice(self.choice)
        self._show_choice()
        if self._apply_job:
            self.after_cancel(self._apply_job)
        self._apply_job = self.after(APPLY_DELAY_MS, self._apply)

    def _apply(self):
        self._apply_job = None
        self.app.apply_theme()
        self._show_choice()     # the preview and swatches: drawn in colours of their own

    def theme_changed_elsewhere(self):
        """The suite's choice changed in another app (Whorld) or by the system: show it."""
        self.choice = themes.load_choice()
        self._show_choice()

    def _draw_swatches(self, accent):
        cv = self.swatches
        cv.delete("all")
        for i, (name, colour) in enumerate(themes.ACCENTS + (("Custom…", None),)):
            x = 13 + i * 30
            if colour is None:
                cv.create_oval(x - 9, 4, x + 9, 22, outline=T.DIM, width=1)
                cv.create_text(x, 13, text="+", fill=T.DIM, font=T.ui(13))
            else:
                if colour.lower() == accent.lower():
                    cv.create_oval(x - 12, 1, x + 12, 25, outline=T.FG, width=2)
                cv.create_oval(x - 9, 4, x + 9, 22, fill=colour, outline="")

    def _swatch_clicked(self, event):
        i = event.x // 30
        accents = themes.ACCENTS
        if 0 <= i < len(accents):
            self._set("accent", accents[i][1])
        elif i == len(accents):
            _, chosen = colorchooser.askcolor(color=self._resolved()[1]["accent"], parent=self,
                                              title="Accent colour")
            self.lift()
            if chosen:
                self._set("accent", chosen.lower())

    def _draw_preview(self, mode, c):
        """A small GLim in the chosen colours: the window, a panel with
        parameter rows and their sliders, a button and the Perform Bar."""
        cv = self.preview
        cv.delete("all")

        def ui(size, weight="normal"):          # canvas fonts: negative sizes are pixels
            return (T.UI_FAMILY, -size, weight)

        w, h = int(cv.cget("width")), int(cv.cget("height"))
        cv.create_rectangle(0, 0, w, h, fill=c["window"], outline=c["line"])
        cv.create_rectangle(8, 8, 190, h - 8, fill="#000000", outline=c["line"])      # the picture
        for i, hue in enumerate(("#5b2bd6", "#d62b8f", "#2bd6c3")):
            cv.create_oval(30 + i * 40, 30 + i * 8, 100 + i * 40, 100 + i * 8, outline=hue, width=3)
        cv.create_rectangle(198, 8, w - 8, h - 8, fill=c["panel"], outline=c["line"])
        cv.create_text(208, 20, text="Parameters", anchor="w", fill=c["text"], font=ui(12, "bold"))
        for i, (name, v, focus) in enumerate((("speed", 0.6, False), ("zoom", 0.3, True),
                                              ("hue", 0.8, False))):
            y = 40 + i * 24
            cv.create_rectangle(204, y - 10, w - 14, y + 10, fill=c["row"], outline="")
            cv.create_text(212, y, text=name, anchor="w", fill=c["text"], font=ui(12))
            x0, x1 = 270, w - 70
            cv.create_line(x0, y, x1, y, fill=c["border"], width=4, capstyle="round")
            xv = x0 + (x1 - x0) * v
            cv.create_line(x0, y, xv, y, fill=c["accent"], width=4, capstyle="round")
            cv.create_oval(xv - 6, y - 6, xv + 6, y + 6, fill=c["focus"] if focus else c["text"], outline="")
            cv.create_rectangle(w - 62, y - 8, w - 20, y + 8, fill=c["inset"], outline=c["border"])
            cv.create_text(w - 24, y, text=f"{v:.2f}", anchor="e", fill=c["text"], font=(T.MONO_FAMILY, -11))
        y = h - 20
        cv.create_rectangle(208, y - 10, 268, y + 10, fill=c["accent"], outline="")
        cv.create_text(238, y, text="Go", fill=c["on_accent"], font=ui(12, "bold"))
        cv.create_rectangle(276, y - 10, 346, y + 10, fill=c["control"], outline="")
        cv.create_text(311, y, text="Analyze", fill=c["text"], font=ui(12))
        cv.create_text(356, y, text="✓ built", anchor="w", fill=c["good_text"], font=ui(12))
        cv.create_text(w - 16, y, text="▲ 22 ms", anchor="e", fill=c["warning_text"], font=ui(12))

    def _save_as(self):
        dialog = ctk.CTkInputDialog(text="Name of the new theme:", title="Save Theme")
        name = (dialog.get_input() or "").strip()
        self.lift()
        if not name:
            return
        if name in themes.BUILT_IN or name == themes.SYSTEM:
            name += " (mine)"
        mode, col = self._resolved()
        themes.save_theme(name, mode, col)
        self.choice.update(theme=name, accent=None, tint=None)
        self._saved()

    def _delete_theme(self):
        name = self.choice["theme"]
        if themes.delete_theme(name):
            self._choose_theme(themes.DEFAULT)

    def _import(self):
        path = ctk.filedialog.askopenfilename(parent=self, title="Import a theme",
                                              filetypes=[("sqrl theme", "*.json")])
        self.lift()
        if not path:
            return
        name, problems = themes.import_theme(path)
        if problems:
            self.lbl_theme_note.configure(text="Not imported: " + "; ".join(problems[:3]) + ".",
                                          text_color=T.RED_TEXT)
            return
        self._choose_theme(name)

    def _export(self):
        name = self.choice["theme"]
        path = ctk.filedialog.asksaveasfilename(parent=self, title="Export the theme",
                                                initialfile=f"{name}.json", defaultextension=".json",
                                                filetypes=[("sqrl theme", "*.json")])
        self.lift()
        if path:
            mode, col = self._resolved()        # with the accent and background chosen
            themes.write_theme(path, name, mode, col)
            self.app.log(f"Theme exported: {path}")

    def _show_themes(self):
        self.app._show_folder(themes.themes_dir())

    # ── Input ────────────────────────────────────────────────────────────────

    def _build_input(self, page):
        s = osc_remote.settings()
        self._section(page, "OSC", first=True)
        self.var_osc = tk.BooleanVar(value=s["enabled"])
        ctk.CTkCheckBox(page, text="OSC remote control", variable=self.var_osc,
                        command=self._osc_switched).pack(anchor="w", padx=16, pady=(4, 0))
        self.lbl_status = self._caption(page, "")

        row = ctk.CTkFrame(page, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(12, 0))
        ctk.CTkLabel(row, text="Ports").pack(side="left")
        self.entries = {}
        for key, label in (("port", "receive"), ("feedback_port", "send")):
            ctk.CTkLabel(row, text=label, text_color=T.DIM).pack(side="left", padx=(16, 6))
            e = ctk.CTkEntry(row, width=72, justify="right", font=T.mono(13))
            e.insert(0, str(s[key]))
            e.pack(side="left")
            for event in ("<Return>", "<KP_Enter>", "<FocusOut>"):
                e.bind(event, lambda ev: self._ports_entered(), add="+")
            e.bind("<Escape>", lambda ev, k=key: self._revert_port(k))
            self.entries[key] = e
        self.lbl_port_error = ctk.CTkLabel(page, text="", font=T.ui(12), text_color=T.RED_TEXT,
                                           anchor="w")
        self.lbl_port_error.pack(fill="x", padx=16)

        self._caption(page, "Remote control over the network, from TouchOSC or another OSC app: "
                            "the Studio tab's playback, outputs and the shader's parameters. "
                            f"Whorld uses 8000 and 8001 at first, so GLim starts on "
                            f"{osc_remote.PORT} and {osc_remote.FEEDBACK_PORT}: both can run "
                            "at once.")
        self.lbl_touchosc = self._caption(page, "")
        self._build_midi(page)
        self._build_audio(page)
        self._end(page)
        self._update_osc_widgets()

    def _osc_switched(self):
        osc_remote.save_settings(enabled=bool(self.var_osc.get()))
        self.app.osc.restart()
        self._update_osc_widgets()

    def _revert_port(self, key):
        e = self.entries[key]
        e.delete(0, "end")
        e.insert(0, str(osc_remote.settings()[key]))
        self.lbl_port_error.configure(text="")

    def _ports_entered(self):
        """Check both boxes; save and restart OSC if they changed and make sense."""
        current = osc_remote.settings()
        lo, hi = osc_remote.PORT_RANGE
        values = {}
        for key, e in self.entries.items():
            try:
                values[key] = int(e.get().strip())
            except ValueError:
                values[key] = None
        error = ""
        if any(v is None or not lo <= v <= hi for v in values.values()):
            error = f"A port is a whole number from {lo} to {hi}."
        elif values["port"] == values["feedback_port"]:
            error = "The receive and send ports must be different."
        self.lbl_port_error.configure(text=error)
        if error:
            return
        if values != {k: current[k] for k in values}:
            osc_remote.save_settings(**values)
            self.app.osc.restart()
        self._update_osc_widgets()

    def _update_osc_widgets(self):
        s = osc_remote.settings()
        state = "normal" if s["enabled"] else "disabled"
        for e in self.entries.values():
            e.configure(state=state, text_color=T.FG if s["enabled"] else T.MUTED)
        self.lbl_touchosc.configure(
            text=f"TouchOSC: set a connection to this computer's address, send port {s['port']}, "
                 f"receive port {s['feedback_port']}.")
        self._show_status()

    def _show_status(self):
        osc = self.app.osc
        if osc.error == "":
            text, colour = "Off", T.DIM
        elif osc.error:
            text, colour = f"Not running: {osc.error}.", T.RED_TEXT
        else:
            clients = osc.clients()
            text = (f"Listening on {osc_remote.local_ip()}, port {osc.port}"
                    + (" · sending to " + ", ".join(clients) if clients else " · no devices yet"))
            colour = T.DIM
        self.lbl_status.configure(text=text, text_color=colour)

    # ── MIDI ─────────────────────────────────────────────────────────────────

    def _build_midi(self, page):
        midi = self.app.midi
        self._section(page, "MIDI")
        row = ctk.CTkFrame(page, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(4, 0))
        ctk.CTkLabel(row, text="Input").pack(side="left")
        self.midi_input = ctk.CTkOptionMenu(row, values=[ALL_INPUTS], width=260, command=self._midi_input_chosen)
        self.midi_input.pack(side="left", padx=(12, 0))
        self.btn_learn = ctk.CTkButton(row, text="MIDI Learn", width=100,
                                       command=lambda: self.app.toggle_midi_learn())
        self.btn_learn.pack(side="right")
        W.tip(self.btn_learn, f"Click a control in GLim, then move a knob or press a pad "
                              f"(View › MIDI Learn, {W.keys('⌥⌘L')}; Esc ends it).")
        self.lbl_midi_status = self._caption(page, "")
        self.midi_list = ctk.CTkScrollableFrame(page, height=130, fg_color=T.INSET)
        self.midi_list.pack(fill="x", padx=16, pady=(8, 0))
        foot = ctk.CTkFrame(page, fg_color="transparent")
        foot.pack(fill="x", padx=16, pady=(6, 0))
        self.btn_midi_clear = ctk.CTkButton(foot, text="Remove All", width=100, command=midi.remove_all)
        self.btn_midi_clear.pack(side="right")
        self._caption(page, "Knobs and pads for the Perform Bar's controls, the queue's places, and "
                            "the playing shader's parameters by position: a knob learned on the third "
                            "parameter moves the third parameter of whatever shader plays. Toggle: each "
                            "press switches it, else it's on while held.")
        self._midi_names = None
        self.show_midi()

    def _midi_input_chosen(self, choice):
        self.app.midi.set_input("" if choice == ALL_INPUTS else choice)
        self._show_midi_status()

    def show_midi(self):
        """The mapping list and learn button, as they are now."""
        midi = self.app.midi
        for w in self.midi_list.winfo_children():
            w.destroy()
        if not midi.mappings:
            ctk.CTkLabel(self.midi_list, text="No mappings yet: click MIDI Learn.", text_color=T.DIM,
                         font=T.ui(12)).pack(anchor="w", padx=6, pady=4)
        for m in midi.mappings:
            r = ctk.CTkFrame(self.midi_list, fg_color="transparent")
            r.pack(fill="x", pady=1)
            ctk.CTkLabel(r, text=midi_remote.input_text(m), font=T.mono(12), width=90,
                         anchor="w").pack(side="left", padx=(6, 0))
            ctk.CTkLabel(r, text=midi.target_name(m["target"]), anchor="w").pack(side="left", padx=(6, 0))
            ctk.CTkButton(r, text="✕", width=26, height=22, fg_color="transparent", text_color=T.DIM,
                          hover_color=T.BUTTON_HOVER, command=lambda m=m: midi.remove(m)).pack(side="right")
            if midi.is_switch(m["target"]):
                var = tk.BooleanVar(value=m["toggle"])
                ctk.CTkCheckBox(r, text="Toggle", variable=var, width=70, font=T.ui(12),
                                command=lambda m=m, v=var: midi.set_toggle(m, v.get())).pack(side="right")
        self.btn_midi_clear.configure(state="normal" if midi.mappings else "disabled")
        fg, hover = (T.ACCENT, T.ACCENT_HOVER) if midi.learning else (T.BUTTON, T.BUTTON_HOVER)
        self.btn_learn.configure(fg_color=fg, hover_color=hover)
        self._show_midi_status()

    def _show_midi_status(self):
        midi = self.app.midi
        names = midi.names()
        if names != self._midi_names:
            self._midi_names = names
            choices = [ALL_INPUTS] + names + ([midi.input] if midi.input and midi.input not in names else [])
            self.midi_input.configure(values=choices)
        self.midi_input.set(midi.input or ALL_INPUTS)
        if midi.inputs.error:
            text, colour = f"Not available: {midi.inputs.error}.", T.RED_TEXT
        elif not names:
            text, colour = "No MIDI inputs: connect a controller (it's found within a few seconds).", T.DIM
        else:
            errors = midi.inputs.open_errors
            busy = [f"{n} ({why})" for n, why in errors.items() if not midi.input or n == midi.input]
            if midi.input and midi.input not in names:
                text, colour = f"{midi.input} isn't connected.", T.AMBER_TEXT
            elif busy:
                text, colour = "Can't open " + ", ".join(busy) + ".", T.AMBER_TEXT
            else:
                text, colour = (f"{len(names)} input{'s' if len(names) != 1 else ''}"
                                if not midi.input else "Listening"), T.DIM
            if midi.heard and time.monotonic() - midi.heard[1] < 10:
                text += f" · heard {midi.heard[0]}"
        self.lbl_midi_status.configure(text=text, text_color=colour)

    # ── Audio ────────────────────────────────────────────────────────────────

    def _build_audio(self, page):
        audio = self.app.audio
        self._section(page, "Audio")
        row = ctk.CTkFrame(page, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(4, 0))
        ctk.CTkLabel(row, text="Input").pack(side="left")
        self.audio_input = ctk.CTkOptionMenu(row, values=[NO_AUDIO], width=260, command=self._audio_chosen)
        self.audio_input.pack(side="left", padx=(12, 0))
        b = ctk.CTkButton(row, text="↻", width=30, command=lambda: self._fill_audio_devices(True))
        b.pack(side="left", padx=(6, 0))
        W.tip(b, "Look again for audio inputs (one plugged in since) and for apps using sound.")
        b = ctk.CTkButton(row, text="Modulation…", width=110, command=lambda: self.app.show_modulation())
        b.pack(side="right")
        W.tip(b, f"Rows that move the shader's parameters with the sound (View › Modulation, {W.keys('⌥⌘7')}).")
        row = tk.Frame(page, bg=T.PANEL)            # a Tk frame: the slider takes its background
        row.pack(fill="x", padx=16, pady=(10, 0))
        ctk.CTkLabel(row, text="Gain").pack(side="left")
        lo, hi = audio_control.GAIN_RANGE
        self.audio_gain = W.Scale(row, lo, hi, command=lambda v: self._gain_moved(float(v)))
        self.audio_gain.configure(length=W.px(180))
        self.audio_gain.set(audio.gain)
        self.audio_gain.pack(side="left", padx=(12, 0))
        self.lbl_gain = ctk.CTkLabel(row, text="", width=60, font=T.mono(12))
        self.lbl_gain.pack(side="left", padx=(6, 0))
        self.var_auto = tk.BooleanVar(value=audio.auto)
        cb = ctk.CTkCheckBox(row, text="Auto level", variable=self.var_auto,
                             command=lambda: audio.set_gain(auto=self.var_auto.get()))
        cb.pack(side="left", padx=(12, 0))
        W.tip(cb, "Follow the loudness: quiet rooms still move the picture (up to 30 dB more).")
        self.audio_meter = tk.Canvas(page, height=W.px(10), highlightthickness=0, bd=0, bg=T.LINE)
        self.audio_meter.pack(fill="x", padx=16, pady=(10, 0))
        self.lbl_audio_status = self._caption(page, "")
        self._caption(page, "Sound for the shaders that listen (Shadertoy's audio channel, ISF's audio "
                            "and FFT inputs; they show a test spectrum until an input is chosen), and for "
                            "audio modulation. macOS asks once for permission to use the input." +
                            (" Sound from apps (macOS 14.2 and later) hears what an app plays, or everything "
                             "the Mac plays, with no loopback driver; macOS asks once for permission to "
                             "record system audio." if app_audio.available() else ""))
        self._show_gain()
        self._fill_audio_devices(False)
        self._meter_job = self.after(METER_MS, self._audio_tick)

    def _fill_audio_devices(self, rescan):
        """None, the inputs, then Sound from apps (as Whorld's): Everything the
        Mac plays and each app using sound ("(quiet)" while it isn't playing)."""
        audio = self.app.audio
        names = audio.devices(rescan=rescan)
        keys = {NO_AUDIO: None}
        keys.update((n, n) for n in names)
        dev = audio.device
        if app_audio.available():
            keys[APPS_HEADING] = APPS_HEADING
            keys["   " + app_audio.ALL_NAME] = app_audio.ALL_KEY
            apps = audio.app_sources()
            for key, name, playing in apps:
                keys[f"   {name}" + ("" if playing else " (quiet)")] = key
            if app_audio.is_app(dev) and dev not in keys.values():
                keys[f"   {audio.label()} (not using sound)"] = dev
        if dev and dev not in keys.values():
            keys[audio.label() + (" (not connected)" if not app_audio.is_app(dev) else "")] = dev
        self._audio_keys = keys
        self.audio_input.configure(values=list(keys))
        self._show_audio_choice()
        self._show_audio_status()

    def _show_audio_choice(self):
        dev = self.app.audio.device
        self.audio_input.set(next((label for label, key in self._audio_keys.items() if key == dev), NO_AUDIO))

    def _audio_chosen(self, choice):
        key = self._audio_keys.get(choice, choice)
        if key == APPS_HEADING:
            self._show_audio_choice()           # a heading, not a choice
            return
        self.app.audio.set_device(key)
        self._show_audio_status()

    def _gain_moved(self, v):
        self.app.audio.set_gain(gain_db=round(v))
        self._show_gain()

    def _show_gain(self):
        self.lbl_gain.configure(text=f"{self.app.audio.gain:+.0f} dB")

    def _show_audio_status(self):
        audio = self.app.audio
        if not audio.device:
            text, colour = "Off: choose an input to hear sound.", T.DIM
        elif not audio.running:
            text, colour = f"{audio.label()}: {audio.error or 'stopped'}.", T.AMBER_TEXT
        else:
            latest = audio.latest()
            level = latest["sources"]["level"] if latest else 0.0
            extra = f" · auto +{audio.engine.analyzer.auto_db:.0f} dB" if audio.auto else ""
            text = f"Listening to {audio.label()} ({audio.engine.input.rate} Hz){extra}"
            colour = T.DIM
            if audio.note:
                text, colour = f"{audio.label()}: {audio.note}.", T.AMBER_TEXT
            elif app_audio.is_app(audio.device):
                pass                            # an app's silence: it isn't playing
            elif audio.engine.input.frames and level == 0.0 and not audio.auto:
                text += " · silent (no sound, or no permission: System Settings › Privacy › Microphone)"
        self.lbl_audio_status.configure(text=text, text_color=colour)

    def _audio_tick(self):
        self._meter_job = None
        if not self.winfo_exists():
            return
        latest = self.app.audio.latest()
        c = self.audio_meter
        c.delete("all")
        if latest:
            w, h = c.winfo_width(), c.winfo_height()
            v = latest["sources"]["level"]
            c.create_rectangle(0, 0, int(w * v), h, fill=T.AMBER if latest["sources"]["hit"] > 0.5 else T.ACCENT,
                               width=0)
        self._meter_job = self.after(METER_MS, self._audio_tick)

    def _refresh_status(self):
        self._show_status()
        self._show_midi_status()
        self._show_audio_status()
        self._status_job = self.after(STATUS_MS, self._refresh_status)
