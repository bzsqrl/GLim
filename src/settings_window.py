"""GLim's Settings window: GLim > Settings… (⌘,) on macOS, and Settings at the
right of the Log heading. Tabs follow Whorld's Settings, so the two apps keep
the same things in the same places: General (the shader folder loaded at
launch, update checks) and Input (OSC
remote control; Whorld keeps its OSC there too). Changes apply at once; there's
no OK button."""
import os
import tkinter as tk

import customtkinter as ctk

import osc_remote
import theme as T
from glim import folders as fffolders
from glim import updates as ffupdates

TABS = ("General", "Input")
WIDTH = 520
STATUS_MS = 1000            # how often the OSC status line is refreshed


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
        self.pages = {}
        for name in TABS:
            page = ctk.CTkFrame(self, width=WIDTH, border_width=1)
            self.pages[name] = page
        self._build_general(self.pages["General"])
        self._build_input(self.pages["Input"])
        self.select(SettingsWindow._last_tab)

        self.bind("<Escape>", lambda e: self.close())
        self.bind("<Command-w>" if app.tk.call("tk", "windowingsystem") == "aqua" else "<Control-w>",
                  lambda e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)

        self.update_idletasks()             # near the top of GLim's window, centred
        x = app.winfo_rootx() + (app.winfo_width() - self.winfo_reqwidth()) // 2
        y = app.winfo_rooty() + 80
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

    def close(self):
        SettingsWindow._open = None
        if self._status_job:
            self.after_cancel(self._status_job)
            self._status_job = None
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
        tk.Frame(page, width=WIDTH - 40, height=14, bg=T.PANEL, highlightthickness=0).pack(padx=20)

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

        self._section(page, "Updates")
        self.var_updates = tk.BooleanVar(value=ffupdates.auto_enabled())
        ctk.CTkCheckBox(page, text="Check for updates automatically", variable=self.var_updates,
                        command=lambda: ffupdates.set_auto(self.var_updates.get())
                        ).pack(anchor="w", padx=16, pady=(4, 0))
        self._caption(page, "Once a day, GLim asks GitHub whether a newer version has been "
                            "released. Only GLim's version number is sent.")
        self._end(page)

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

    def _refresh_status(self):
        self._show_status()
        self._status_job = self.after(STATUS_MS, self._refresh_status)
