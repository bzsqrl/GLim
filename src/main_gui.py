"""
GLim – Shader to FFGL Converter
main_gui.py – Queue-first layout with drag-and-drop batch processing.
"""
import customtkinter as ctk
import gc
import os
import platform
import subprocess
import sys
import threading
import tkinter as tk
import urllib.parse
import webbrowser
from tkinter import ttk
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from glim import pipeline, emit_isf, build_ffgl, paths as ffpaths   # noqa: E402
from glim import __version__                                       # noqa: E402
from glim import convert as ffconvert                               # noqa: E402
from glim import settings as ffsettings                             # noqa: E402
from glim import prefs as ffprefs                                   # noqa: E402
from glim import folders as fffolders                               # noqa: E402
from glim import updates as ffupdates                               # noqa: E402
from editor_panel import EditorPanel, gpu_cache_key, toggle_command    # noqa: E402
import ctk_fixes                                                       # noqa: E402
import error_log                                                       # noqa: E402
import fast_widgets as W                                               # noqa: E402
import swipe                                                           # noqa: E402
import theme as T                                                      # noqa: E402
from osc_remote import OscRemote                                       # noqa: E402
from midi_remote import MidiRemote                                     # noqa: E402
from audio_control import AudioControl                                 # noqa: E402
import playlist as PL                                                  # noqa: E402
import live_theme                                                      # noqa: E402
from settings_window import SettingsWindow                             # noqa: E402

ctk_fixes.apply()       # before any widget exists: buttons that ignored some clicks


# --- Drag-and-drop support (optional, graceful fallback) ---
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    _DND_AVAILABLE = True
except ImportError:
    _DND_AVAILABLE = False

ctk.set_appearance_mode("Light" if T.MODE == "light" else "Dark")
ctk.set_default_color_theme("blue")

STUDIO_TAB = "Studio"          # the single-shader tab (editor, preview, output)
PERFORM = "Perform"            # the view for playing: Studio's tab, laid out for it
# The view selector, as Whorld's layouts (Edit, Perform): Perform and Studio show
# the same tab (one preview, one set of controls), laid out differently.
VIEWS = (PERFORM, STUDIO_TAB, "Queue")


class _Tabs(ctk.CTkTabview):
    _button_height = 34         # room for the larger Queue / Studio labels (CTk: 26)

    def set(self, name):
        """Switch tabs at once, as a click on the tab buttons does. CTk's set()
        shows the new tab under the current one and hides the others 100 ms later:
        on macOS, where Tk draws every widget into one view, the uncovered Queue tab
        was never repainted (a frozen Studio tab), and switching back within those
        100 ms (Shift+Tab twice) hid the tab just shown, leaving it blank."""
        if name not in self._tab_dict:
            raise ValueError(f"CTkTabview has no tab named '{name}'")
        if name != self._current_name and self._current_name in self._tab_dict:
            self._tab_dict[self._current_name].grid_forget()
        self._current_name = name
        self._segmented_button.set(name)
        self._set_grid_current_tab()
# Constants and #defines always become sliders (there used to be a checkbox to turn
# that off); unwanted ones can be unticked one by one in the Studio tab. Queue
# builds keep their "-p" name suffix, so plugin names / IDs don't change.
EXTRACT_PARAMS = True

# Status icons / colours
STATUS_PENDING  = ("—",  T.DIM)
STATUS_BUILDING = ("⟳",  T.AMBER_TEXT)
STATUS_DONE     = ("✓",  T.GREEN_TEXT)
STATUS_ERROR    = ("✗",  T.RED_TEXT)

VALID_EXTENSIONS = fffolders.SHADER_EXTENSIONS
PLAYLIST_TICK_MS = 500  # the Queue's heading and the remembered Queue follow it this often
THEME_WATCH_MS = 1000   # a theme chosen in Whorld, or System following the computer, shows this soon
RECENT_PLAYLISTS = 10   # File > Playlist > Open Recent
LOG_MAX_LINES = 5000    # older build-log lines are dropped so long batches stay fast


# ---------------------------------------------------------------------------
# Auto-detect shader format from path or content
# ---------------------------------------------------------------------------
def detect_format(path: str = None, code: str = None) -> str:
    """Short label for the queue badge, e.g. 'ISF FX', 'Shadertoy', 'GLSL'."""
    try:
        if code is None:
            code = open(path, encoding="utf-8", errors="replace").read()
        ir = ffconvert.convert(code, extract_params=False)
    except Exception:
        return "?"
    base = {"isf": "ISF", "shadertoy": "Shadertoy", "glsl": "GLSL"}[ir.dialect]
    if ir.kind == "effect":
        return base + " FX" if base != "Shadertoy" else "ST FX"
    if ir.kind == "mixer":
        return base + " Mix"
    return base


def _size_text(n):
    """File size for the queue's Size column: 812 B, 4.2 KB, 1.3 MB."""
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


def _disk_icon(size=16):
    """A floppy-disk icon for the Save button, drawn at 4x and scaled down
    so its edges are smooth (there's no icon font to take one from). Plain
    rectangles: ImageDraw would bundle Pillow's FreeType (2 MB) for nothing."""
    from PIL import Image
    clear = (0, 0, 0, 0)
    img = Image.new("RGBA", (64, 64), clear)
    img.paste(T.FG, (4, 4, 61, 61))                                      # body
    for y in range(4, 16):                                               # clipped corner
        img.paste(clear, (48 + (y - 4), y, 61, y + 1))
    img.paste(clear, (16, 4, 45, 23))                                    # shutter opening
    img.paste(T.FG, (34, 8, 41, 19))                                     # shutter slot
    img.paste(clear, (14, 34, 51, 56))                                   # label
    img.paste(T.FG, (20, 42, 45, 46))                                    # label lines
    img.paste(T.FG, (20, 50, 45, 54))
    img = img.resize((size * 2, size * 2), Image.LANCZOS)
    return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))


def _gear_icon(size=16):
    """A gear for the Settings button, drawn at 4x and scaled down."""
    import math
    from PIL import Image, ImageDraw
    s = 64
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c, r_out, r_body, r_hole = s / 2, 30, 22, 9
    for i in range(8):                                                   # teeth
        a = i * math.pi / 4
        pts = []
        for da, r in ((-0.22, r_body - 2), (-0.15, r_out), (0.15, r_out), (0.22, r_body - 2)):
            pts.append((c + r * math.cos(a + da), c + r * math.sin(a + da)))
        d.polygon(pts, fill=T.FG)
    d.ellipse((c - r_body, c - r_body, c + r_body, c + r_body), fill=T.FG)
    d.ellipse((c - r_hole, c - r_hole, c + r_hole, c + r_hole), fill=(0, 0, 0, 0))
    img = img.resize((size * 2, size * 2), Image.LANCZOS)
    return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))


class _IconButton(ctk.CTkButton):
    """A button showing an icon drawn in the theme's text colour, drawn again
    when the theme changes (live_theme calls _retheme)."""

    def __init__(self, master, draw, **kw):
        self._icon = draw          # (not _draw: CustomTkinter's own drawing method)
        super().__init__(master, text="", image=draw(), **kw)

    def _retheme(self):
        self.configure(image=self._icon())


# ---------------------------------------------------------------------------
# Small data class for queue items
# ---------------------------------------------------------------------------
class QueueItem:
    def __init__(self, path: str):
        self.path   = path
        self.name   = Path(path).stem
        self.fname  = Path(path).name
        self.fmt    = "…"           # filled in by a background thread (detect_format)
        self.status = "pending"     # pending / building / done / error
        self.error  = ""
        self.iid    = None          # row id in the queue Treeview
        self.gpu_ms = None          # GPU time per frame at 1080p, once measured (Analyze)
        try:
            self.size = os.path.getsize(path)   # bytes (the Size column)
        except OSError:
            self.size = 0


# ---------------------------------------------------------------------------
# Main application window
# ---------------------------------------------------------------------------
class GLimApp(ctk.CTk if not _DND_AVAILABLE else TkinterDnD.Tk):
    def __init__(self):
        super().__init__()
        if _DND_AVAILABLE:
            ctk.set_appearance_mode("Light" if T.MODE == "light" else "Dark")
        T.apply(self)                       # colours and fonts, before any widget

        self.title("GLim")                  # then the shader playing, as Whorld shows the patch (show_title)
        # Fit the screen (minus taskbar), up to 1440x900.
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(1440, sw - 60), min(900, sh - 110)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2 - 20)}")
        self.minsize(860, 540)

        self._queue: list[QueueItem] = []
        self.playlist_path = None           # the Queue's playlist file (File > Playlist), or None
        self._playlist_saved = ((), None)   # the Queue as last opened or saved (edited when it differs)
        self._playlist_seen = None
        self._playlist_restored = False     # the launch's restore done: remember changes from now
        self._building = False
        self._cancel_event = threading.Event()
        self._gpu_cache = {}                      # GPU measurements, shared with the editor
        self._measuring = None                    # threading.Event to stop Analyze, while running
        self._sort = (None, False)                # queue sorted by (column, descending)
        self._playlist_only = None                # Studio's playlist keys: None = the whole queue, else these paths
        self._studio_entry = None                 # (queue, selection) when the Studio tab was last entered
        self._source_stem = "GLimPlugin"   # for single-file tab
        self._source_path = None
        self.settings = {}                    # single-file tab: the shader's .glim.json
        self._processed_code = None           # the code box text last loaded into the editor

        # The window colour, whether this is a CTk or a TkinterDnD window
        self.configure(bg=T.WINDOW)
        self.after(10, lambda: T.colour_title_bar(self))

        self._build_layout()
        # OSC remote control of the Studio tab (e.g. TouchOSC): on and its ports
        # in Settings > Input.
        self.osc = OscRemote(self, self.editor, self.log)
        # MIDI remote control and MIDI Learn (View > MIDI Learn, ⌥⌘L), as Whorld's
        self.midi = MidiRemote(self, self.editor, self.log)
        self.editor.midi = self.midi
        self.editor.learn.remote = self.midi
        self.midi.on_change = self._midi_changed
        # Live audio and audio modulation (Settings > Input > Audio, View > Modulation)
        self.audio = AudioControl(self, self.editor, self.log)
        self.editor.audio = self.audio
        self.audio.on_change = self._audio_changed
        import atexit
        atexit.register(self.audio.close)       # stop the input before Python goes
        self.editor.learn.register_tree(self.tree, self._queue_slot)
        self.editor.learn.register_tree(self.perform_list, lambda iid: self._slot_of(iid))
        threading.excepthook = self._thread_exception
        swipe.install(self)                  # two-finger swipes on sliders (macOS)
        # Update checks (glim/updates.py): once a day, a few seconds after the
        # window is up; Check for Updates (GLim menu on macOS, Help on Windows) any time.
        self._update_checking = False
        self._update_pending = None          # found while performing fullscreen
        self._gpu_name = ""                  # the GPU line, for Report a Bug
        self._add_app_menu()
        if ffupdates.due():
            self.after(5000, self.check_for_updates)
        self._set_icon()
        if isinstance(self, ctk.CTk):        # CTk puts its own icon back shortly after start
            self.after(300, self._set_icon)
        # Create the GPU validation context now, on the main thread (required on
        # macOS; also makes the first Analyze faster).
        self.after(50, self._init_gpu)
        # Documents > GLim (Shaders, Exports), made and stocked at the first
        # launch; then every shader in the startup folder goes into the Queue
        # and the first plays in Studio (glim/folders.py).
        self.after(60, self._load_startup_folder)
        self.after(PLAYLIST_TICK_MS, self._playlist_tick)
        self.after(THEME_WATCH_MS, self._theme_watch)
        # Garbage collection runs on this thread only. Left automatic, it runs on
        # whichever thread is allocating, e.g. the output render thread while it holds
        # the GPU lock. Collected Tk objects (fonts and variables from replaced
        # parameter widgets) then wait for this thread, which may itself be waiting
        # for the GPU lock: a deadlock (seen in the queue slideshow).
        gc.disable()
        self.after(50, self._collect_garbage)

    def _collect_garbage(self):
        """Python's automatic collection schedule, run from the Tk loop."""
        (c0, c1, c2), (t0, t1, t2) = gc.get_count(), gc.get_threshold()
        if c0 >= t0:
            gc.collect(2 if c1 >= t1 and c2 >= t2 else 1 if c1 >= t1 else 0)
        self.after(50, self._collect_garbage)

    def _set_icon(self):
        """GLim's icon for its windows (title bar, taskbar, Alt+Tab; the Dock
        when run from source on macOS)."""
        d = ffpaths.icon_dir()
        try:
            if sys.platform == "darwin":
                # Tk makes this the Dock and Cmd-Tab icon, drawn from one
                # picture: the built app's GLim.icns is sharper, so leave it.
                if getattr(sys, "frozen", False):
                    return
                self._icon_photos = [tk.PhotoImage(file=os.path.join(d, "GLim.png"))]
            else:
                if sys.platform == "win32":
                    self.iconbitmap(default=os.path.join(d, "GLim.ico"))
                self._icon_photos = [tk.PhotoImage(file=os.path.join(d, "png", f"glim_{s}.png"))
                                     for s in (16, 32, 48, 64, 128, 256)]
            self.iconphoto(True, *self._icon_photos)
        except Exception as e:          # icons are cosmetic; never block startup
            print(f"GLim: window icon not set ({e})")

    def _init_gpu(self):
        try:
            from glim import validate as V
            with V.gpu() as ctx:
                self._gpu_name = ctx.renderer           # for Report a Bug
                self.log(f"GPU: {ctx.renderer}")
        except Exception as e:
            self.log(f"GPU validation unavailable ({e}). Shaders will be built without compile checks.")

    # CustomTkinter's DPI tracker calls these on CTk windows; TkinterDnD.Tk lacks them.
    def block_update_dimensions_event(self):
        pass

    def unblock_update_dimensions_event(self):
        pass

    # -----------------------------------------------------------------------
    # Layout
    # -----------------------------------------------------------------------
    def _build_layout(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=0)

        # ── Tab view ── (no title row: the window title names the app)
        self.tabs = _Tabs(self, fg_color=T.WINDOW, segmented_button_font=T.ui(15, "bold"),
                          segmented_button_selected_color=T.TAB_SELECTED,
                          segmented_button_selected_hover_color=T.TAB_SELECTED,
                          command=self._on_tab_changed)
        self.tabs.grid(row=1, column=0, padx=20, pady=(6, 8), sticky="nsew")
        # Perform first, and showing at launch: GLim is a live tool first (the
        # user's request, 2026-12-13/14); Studio is for code, builds and exports, the
        # Queue for gathering shaders. Perform and Studio share the Studio tab.
        self.tabs.add(STUDIO_TAB)
        self.tabs.add("Queue")
        self.view = STUDIO_TAB
        self._stage_view = PERFORM          # the view Shift+Tab goes back to from the Queue
        self._sashes = {}                   # each view's split, as left
        self.tabs._segmented_button.configure(values=list(VIEWS), command=self._on_view_clicked)
        self._style_tabs()
        self.tabs.tab("Queue").grid_columnconfigure(0, weight=1)
        self.tabs.tab("Queue").grid_rowconfigure(0, weight=0)  # toolbar
        self.tabs.tab("Queue").grid_rowconfigure(1, weight=0)  # column headers
        self.tabs.tab("Queue").grid_rowconfigure(2, weight=1)  # queue list
        self.tabs.tab(STUDIO_TAB).grid_columnconfigure(0, weight=1)
        self.tabs.tab(STUDIO_TAB).grid_rowconfigure(1, weight=1)

        self._build_queue_tab()
        self._build_singlefile_tab()

        # ── Shared log ──
        self.frame_log = frame_log = ctk.CTkFrame(self, border_width=1)
        frame_log.grid(row=2, column=0, padx=20, pady=(0, 14), sticky="ew")
        frame_log.grid_columnconfigure(0, weight=1)
        # Just the messages: Report a Bug, Request a Feature, Check for Updates and
        # Settings are in the menus (Settings also in Studio's tools row).
        T.section(frame_log, "Log", anchor="w").grid(row=0, column=0, padx=14, pady=(6, 0), sticky="w")
        self.textbox_log = ctk.CTkTextbox(frame_log, font=T.mono(12), fg_color=T.PANEL,
                                          text_color=T.LOG, height=110)
        self.textbox_log.grid(row=1, column=0, padx=8, pady=(0, 8), sticky="ew")
        for tag, colour in (("ok", T.GREEN_TEXT), ("warn", T.AMBER_TEXT), ("error", T.RED_TEXT)):
            self.textbox_log.tag_config(tag, foreground=colour)
        self.log(f"GLim {__version__}. System ready.")
        self._show_view(PERFORM)            # GLim opens in Perform

    # -----------------------------------------------------------------------
    # Queue tab
    # -----------------------------------------------------------------------
    def _build_queue_tab(self):
        tab = self.tabs.tab("Queue")

        # Toolbar
        toolbar = ctk.CTkFrame(tab, fg_color="transparent")
        toolbar.grid(row=0, column=0, padx=6, pady=(6, 12), sticky="ew")

        # Add files (+) / a folder (📁).
        folder_font = ("Segoe UI Emoji", 15) if sys.platform == "win32" else ctk.CTkFont(size=19)
        ctk.CTkButton(toolbar, text="+", width=36, height=28, font=ctk.CTkFont(size=20, weight="bold"),
                      command=self._add_files_dialog).pack(side="left", padx=(0, 6))
        ctk.CTkButton(toolbar, text="📁", width=36, height=28, font=folder_font,
                      command=self._add_folder_dialog).pack(side="left", padx=(0, 6))
        self.btn_reset_queue = ctk.CTkButton(
            toolbar, text="⟲ Reset", width=80,
            command=self._reset_status)
        self.btn_reset_queue.pack(side="left", padx=(0, 6))
        ctk.CTkButton(toolbar, text="Clear Completed", width=120,
                      command=self._clear_completed).pack(side="left", padx=(0, 6))
        ctk.CTkButton(toolbar, text="Clear All", width=90,
                      command=self._clear_queue).pack(side="left", padx=(0, 6))
        # Analyze measures; Build FFGL and Export ISF, on the right, make files.
        self.btn_measure_gpu = ctk.CTkButton(
            toolbar, text="Analyze", width=80,
            command=toggle_command(self._start_measure_gpu))     # Measure / Stop
        self.btn_measure_gpu.pack(side="left", padx=(0, 20))
        self.lbl_playlist = ctk.CTkLabel(toolbar, text="", text_color=T.DIM, anchor="w")
        self.lbl_playlist.pack(side="left")
        W.tip(self.lbl_playlist, lambda: (
            f"The playlist: {self.playlist_path}" if self.playlist_path else
            "The Queue isn't saved as a playlist yet") +
            f". File › Playlist saves it ({W.keys(chr(0x2325) + chr(0x2318) + 'S')}) and opens others "
            f"({W.keys(chr(0x21e7) + chr(0x2318) + 'O')}); GLim reopens it at launch.")

        self.btn_export_isf_queue = ctk.CTkButton(
            toolbar, text="Export ISF", width=110,
            command=self._start_export_isf_queue)
        self.btn_export_isf_queue.pack(side="right", padx=(6, 0))

        self.btn_build_queue = ctk.CTkButton(
            toolbar, text="▶  Build FFGL", width=110,
            command=toggle_command(self._start_build_queue))     # Build / Cancel
        self.btn_build_queue.pack(side="right")

        # Queue list: a native Treeview only draws the visible rows, so it stays
        # fast with thousands of files (one widget per row did not).
        box = ctk.CTkFrame(tab, fg_color=T.INSET, border_width=1)
        box.grid(row=2, column=0, padx=6, pady=(0, 6), sticky="nsew")
        box.grid_columnconfigure(0, weight=1)
        box.grid_rowconfigure(0, weight=1)

        scale = ctk.ScalingTracker.get_widget_scaling(box)
        # Tk's font sizes are points: pixels here (negative), scaled as CustomTkinter's,
        # or on Windows (1 pt = 1.67 px at 125%) the lists' text outgrows the rest
        style = ttk.Style(self)
        style.theme_use("clam")      # the native Windows/macOS themes ignore these colours
        style.configure("Queue.Treeview", background=T.INSET, fieldbackground=T.INSET,
                        foreground=T.FG, bordercolor=T.INSET, borderwidth=0,
                        rowheight=int(28 * scale), font=(T.UI_FAMILY, -round(12 * scale)))
        style.map("Queue.Treeview", background=[("selected", T.SELECTED)],
                  foreground=[("selected", T.FG)])
        style.configure("Queue.Treeview.Heading", background=T.PANEL, foreground=T.DIM,
                        bordercolor=T.INSET, relief="flat", font=(T.UI_FAMILY, -round(11 * scale), "bold"))
        style.map("Queue.Treeview.Heading", background=[("active", T.ROW)])
        style.layout("Queue.Treeview", [("Treeview.treearea", {"sticky": "nsew"})])

        self.tree = ttk.Treeview(box, style="Queue.Treeview", show="headings",
                                 columns=("num", "file", "type", "size", "gpu", "status"))
        for col, text, width, anchor, stretch in (
                ("num", "#", 64, "e", False), ("file", "Filename", 360, "w", True),
                ("type", "Type", 110, "center", False), ("size", "Size", 90, "e", False),
                ("gpu", "GPU @1080p", 150, "center", False),
                ("status", "Status", 260, "w", True)):
            self.tree.heading(col, text=text, anchor=anchor)
            self.tree.column(col, width=int(width * scale), minwidth=int(40 * scale),
                             anchor=anchor, stretch=stretch)
        # Click a heading to sort the queue by it (again to reverse).
        for col in ("file", "type", "size", "gpu"):
            self.tree.heading(col, command=lambda c=col: self._sort_queue(c))
        for status, (_, color) in (("pending", STATUS_PENDING), ("building", STATUS_BUILDING),
                                   ("done", STATUS_DONE), ("error", STATUS_ERROR)):
            self.tree.tag_configure(status, foreground=color)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(5, 0), pady=5)
        sb = ctk.CTkScrollbar(box, command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns", padx=(0, 1), pady=5)
        self.tree.configure(yscrollcommand=sb.set)
        self._items_by_iid: dict[str, QueueItem] = {}
        self._next_iid = 0

        # Remove with Delete/Backspace; right-click for a menu; double-click opens the file.
        # With rows selected, Build / Export act on just those (the buttons say so).
        self.tree.bind("<Delete>", lambda e: self._remove_selected())
        self.tree.bind("<BackSpace>", lambda e: self._remove_selected())
        self.tree.bind("<Escape>", lambda e: self.tree.selection_set(()))
        self.tree.bind("<Button-1>", self._on_queue_click, add="+")
        self.tree.bind("<Double-1>", self._on_queue_double_click)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._update_queue_buttons())
        self._queue_menu = tk.Menu(self, tearoff=0)
        self._queue_menu.add_command(label="Build Selected", command=self._start_build_queue)
        self._queue_menu.add_command(label="Export Selected to ISF", command=self._start_export_isf_queue)
        self._queue_menu.add_command(label="Analyze GPU Load", command=self._start_measure_gpu)
        self._queue_menu.add_separator()
        self._queue_menu.add_command(label="Reset Status", command=self._reset_status)
        self._queue_menu.add_command(label="Open in Studio", command=self._open_selected)
        self._queue_menu.add_command(label="Remove", command=self._remove_selected)
        self.tree.bind("<Button-3>", self._on_queue_right_click)
        if sys.platform == "darwin":    # older Tk on macOS reports right-click as button 2 (elsewhere it's the middle button)
            self.tree.bind("<Button-2>", self._on_queue_right_click)
            self.tree.bind("<Control-Button-1>", self._on_queue_right_click)   # Mac Control-click
        # Ctrl+A (⌘A on macOS) selects every queue row anywhere in the window,
        # except in text fields, which keep their own Ctrl+A.
        mod = "Command" if sys.platform == "darwin" else "Control"
        for key in ("a", "A"):
            self.bind_all(f"<{mod}-{key}>", self._select_all_queue, add="+")
        # Shift+Tab switches between the Queue and Studio tabs, anywhere in the
        # window (it replaces Tk's reverse focus traversal). Text widgets (the code
        # box, the log) stop Shift+Tab in their class binding, so it goes there too.
        self.bind_all("<Shift-Tab>", self._toggle_tab)
        # ⌃⌘1 / 2 / 3 (Ctrl+1 / 2 / 3 on Windows): Perform, Studio, Queue, as Whorld's layouts
        for n, view in enumerate(VIEWS, 1):
            seq = f"<Control-Command-Key-{n}>" if sys.platform == "darwin" else f"<Control-Key-{n}>"
            self.bind_all(seq, lambda e, v=view: self._select_view(v))
        self.bind_class("Text", "<Shift-Tab>", self._toggle_tab)

        # Drop-zone label (shown when empty)
        self.lbl_drop = ctk.CTkLabel(
            box,
            text="Drop .fs or .txt shader files here, or use + (files) / 📁 (a folder)",
            text_color=T.DIM, fg_color=T.INSET, font=T.ui(13))
        self._show_drop_hint(True)

        # Wire up drag-and-drop
        if _DND_AVAILABLE:
            self.tree.drop_target_register(DND_FILES)
            self.tree.dnd_bind("<<Drop>>", self._on_drop)
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._on_drop)

    # -----------------------------------------------------------------------
    # Single-file tab (existing workflow, preserved)
    # -----------------------------------------------------------------------
    def _build_singlefile_tab(self):
        tab = self.tabs.tab(STUDIO_TAB)

        # Tools row
        self._tools = tools = ctk.CTkFrame(tab, fg_color="transparent")
        tools.grid(row=0, column=0, padx=10, pady=10, sticky="ew")

        K = W.keys
        W.tip(ctk.CTkButton(tools, text="+", width=36, height=28, font=ctk.CTkFont(size=20, weight="bold"),
                            command=self.open_file),
              f"Open a shader (File › Open Shader…, {K('⌘O')}). Or drop one on the window."
              ).pack(side="left", padx=(0, 6))
        W.tip(_IconButton(tools, _disk_icon, width=36, height=28, command=self.save_file),
              f"Save the code box's shader code as a file (File › Save Code As…, {K('⇧⌘S')})."
              ).pack(side="left", padx=(0, 6))
        W.tip(_IconButton(tools, _gear_icon, width=36, height=28, command=self.show_settings),
              f"Settings ({'GLim › Settings…' if sys.platform == 'darwin' else 'File › Settings…'}, "
              f"{K('⌘,')}).").pack(side="left", padx=(0, 6))

        # On the right, what makes files: Output name, Build FFGL, Export ISF.
        plugin_ext = ".bundle" if sys.platform == "darwin" else ".dll"
        self.btn_export_isf_single = ctk.CTkButton(
            tools, text="Export ISF (.fs)", command=self._export_isf_single)
        self.btn_export_isf_single.pack(side="right", padx=(6, 0))

        self.btn_build_single = ctk.CTkButton(
            tools, text=f"▶  Build FFGL ({plugin_ext})", command=self._build_single)
        self.btn_build_single.pack(side="right")
        self.entry_plugin_name = ctk.CTkEntry(tools, width=200, placeholder_text="PluginName")
        self.entry_plugin_name.pack(side="right", padx=(0, 6))
        self.entry_plugin_name.insert(0, self._source_stem)
        W.tip(self.entry_plugin_name, "The name Build FFGL and Export ISF give the files they make.")
        ctk.CTkLabel(tools, text="Output name", font=T.ui(12), text_color=T.DIM).pack(side="right", padx=(0, 8))
        W.tip(self.btn_build_single, "Build the shader as an FFGL plugin for Resolume (File › Build FFGL Plugin).")
        W.tip(self.btn_export_isf_single, "Save the shader as an ISF file for MadMapper and other ISF hosts "
                                          "(File › Export ISF…).")

        # Paned Window (Row 1) - horizontal resizable split
        self.panes = tk.PanedWindow(tab, orient=tk.HORIZONTAL, bg=T.WINDOW,
                                    bd=0, sashwidth=12, sashpad=0,
                                    showhandle=False, opaqueresize=True)
        self.panes.grid(row=1, column=0, padx=10, pady=(0, 6), sticky="nsew")

        # Left Pane: Code editor
        self.textbox_code = ctk.CTkTextbox(self.panes, font=T.mono(13), wrap="none", border_width=1)
        self.textbox_code.insert("1.0", "// Paste your shader code here...")
        self.textbox_code.bind("<FocusIn>", self._on_code_focus)
        self.panes.add(self.textbox_code, stretch="always")

        # Right Pane: Parameters
        self.editor = EditorPanel(self.panes, on_recompile=lambda: self.analyze_code(keep_time=True),
                                  log=self.log)
        self.panes.add(self.editor, stretch="always", minsize=760)
        # The playlist keys and ↑ / ↓ buttons step through the queue,
        # loading each shader here; the output follows.
        self.editor.get_playlist = self._playlist
        self.editor.convert_path = self._convert_for_preview
        self.editor.on_select = lambda path, res: self._load_file_path(path, res=res)
        self.editor.on_marks = lambda playing, cued: self._number_queue_rows()
        self.editor.gpu_cache = self._gpu_cache
        # Analyze in the GPU row under the picture, beside Live: process the code
        # (when it changed) and measure its GPU load once.
        self.btn_analyze_single = ctk.CTkButton(self.editor.gpu_row, text="Analyze", width=70,
                                                command=self._analyze_single)
        self.btn_analyze_single.pack(side="right", padx=(0, 6))
        W.tip(self.btn_analyze_single, f"Read the code box again and measure the shader's GPU load "
                                       f"(Shader › Analyze, {K('⌘Return')}).")
        self.textbox_code.bind("<Control-Return>", lambda e: (self._analyze_single(), "break")[1])
        if sys.platform == "darwin":
            self.textbox_code.bind("<Command-Return>", lambda e: (self._analyze_single(), "break")[1])

        # Perform's playlist: the shaders the playlist keys step through, marked as
        # in the Queue (▶ playing, ▷ cued). Click one to cue it, double-click to play.
        self.perform_list = ttk.Treeview(self.panes, style="Queue.Treeview", show="headings",
                                         columns=("num", "name"), selectmode="none", takefocus=False)
        self.perform_list.heading("num", text="#", anchor="e")
        self.perform_list.heading("name", text="Playlist", anchor="w")
        self.perform_list.column("num", width=44, minwidth=40, anchor="e", stretch=False)
        self.perform_list.column("name", width=170, minwidth=80, anchor="w", stretch=True)
        self.perform_list.tag_configure("playing", foreground=T.FG, background=T.SELECTED)
        self.perform_list.tag_configure("cued", foreground=T.FG, background=T.ROW)
        self.perform_list.tag_configure("other", foreground=T.DIM)
        self.perform_list.bind("<Button-1>", self._perform_list_click)
        self.perform_list.bind("<Double-Button-1>", self._perform_list_double_click)
        self._perform_rows = []

        self.after(200, self._set_initial_sash)

    def _set_initial_sash(self):
        """Initial split for the Studio tab: code (Studio) or the playlist (Perform)
        on the left, the editor panel on the right. Retries until the tab has been
        shown and laid out."""
        try:
            w = self.panes.winfo_width()
            if w > 200:
                self._sashes = {STUDIO_TAB: max(300, w - 860), PERFORM: 210}
                self.panes.sash_place(0, self._sashes[self._stage_view], 0)
                return
        except Exception:
            pass
        self.after(300, self._set_initial_sash)

    # ── Views: Perform, Studio, Queue ───────────────────────────────────────

    def _on_view_clicked(self, view):
        """A click on the view selector."""
        self._show_view(view)
        self._on_tab_changed()

    def _show_view(self, view):
        """Show a view (from code, or a click). Perform and Studio are the Studio
        tab, laid out for playing or for code."""
        if view == self.view and self.tabs.get() == (STUDIO_TAB if view == PERFORM else view):
            self.tabs._segmented_button.set(view)
            self._style_tabs()
            return
        if self.view in (PERFORM, STUDIO_TAB) and self._sashes and self.panes.winfo_ismapped():
            try:
                self._sashes[self.view] = self.panes.sash_coord(0)[0]
            except Exception:
                pass
        self.tabs.set(STUDIO_TAB if view == PERFORM else view)
        self.tabs._segmented_button.set(view)
        self.view = view
        if view != "Queue":
            self._stage_view = view
            self._lay_out(view)
        if view == PERFORM:
            self.frame_log.grid_remove()        # the Perform Bar shows warnings meanwhile
        else:
            self.frame_log.grid()
        self._style_tabs()

    def _lay_out(self, view):
        """The Studio tab as Perform (playlist, large picture, Perform Bar, narrow
        parameters) or Studio (tools, code, small picture, full parameters)."""
        perform = view == PERFORM
        panes = set(str(p) for p in self.panes.panes())
        if perform:
            self.focus_set()                # not in the code box, now hidden: the keys keep working
            self._tools.grid_remove()
            if str(self.textbox_code) in panes:
                self.panes.forget(self.textbox_code)
            if str(self.perform_list) not in panes:
                self.panes.add(self.perform_list, before=self.editor, stretch="never", minsize=160)
            self._refresh_perform_list()
        else:
            self._tools.grid()
            if str(self.perform_list) in panes:
                self.panes.forget(self.perform_list)
            if str(self.textbox_code) not in panes:
                self.panes.add(self.textbox_code, before=self.editor, stretch="always")
        self.editor.set_perform(perform)
        if view in self._sashes:
            self.after(30, lambda: self.panes.sash_place(0, self._sashes[view], 0))

    def _select_view(self, view):
        """⌃⌘1 / 2 / 3 (Ctrl+1 / 2 / 3 on Windows), and the Window menu, as Whorld's layouts."""
        self._show_view(view)
        self._on_tab_changed()
        return "break"

    def _refresh_perform_list(self):
        """Perform's playlist: refilled when the queue, its order or the marks change."""
        if not hasattr(self, "perform_list"):
            return
        paths = self._playlist()
        playing, cued = self.editor._marks or (None, None)
        rows = [(n, p, "playing" if p == playing else "cued" if p == cued else "other")
                for n, p in enumerate(paths, 1)]
        if rows == self._perform_rows:
            return
        self._perform_rows = rows
        lst = self.perform_list
        lst.delete(*lst.get_children())
        for n, p, tag in rows:
            mark = "▶ " if tag == "playing" else "▷ " if tag == "cued" else ""
            lst.insert("", "end", iid=p, values=(f"{mark}{n}", Path(p).stem), tags=(tag,))
        if playing in paths:
            lst.see(playing)

    def _perform_list_click(self, event):
        row = self.perform_list.identify_row(event.y)
        if row:
            self.editor.set_cue(row)
        self.focus_set()                    # the playlist keys keep working
        return "break"

    def _perform_list_double_click(self, event):
        row = self.perform_list.identify_row(event.y)
        if row:
            self.editor._play_path(row, self._playlist())
        self.focus_set()
        return "break"

    def _on_code_focus(self, event):
        if self.textbox_code.get("1.0", "end-1c").strip() == "// Paste your shader code here...":
            self.textbox_code.delete("1.0", "end")

    # -----------------------------------------------------------------------
    # Updates (glim/updates.py)
    # -----------------------------------------------------------------------
    # -----------------------------------------------------------------------
    # Menus, as Whorld's: File, Edit, Shader (Whorld's Image), View, Window, Help
    # -----------------------------------------------------------------------
    @staticmethod
    def _accel(key, shift=False, opt=False, cmd=True, ctrl=False):
        """A menu item's shortcut text: ⌘ on macOS, Ctrl on Windows. Only shown:
        Tk doesn't act on it, so each key is bound in _bind_menu_keys (or EditorPanel.key)."""
        if sys.platform == "darwin":
            mods = (["Control"] if ctrl else []) + (["Option"] if opt else []) + \
                   (["Shift"] if shift else []) + (["Command"] if cmd else [])
            return "-".join(mods + [key])
        mods = (["Ctrl"] if cmd or ctrl else []) + (["Shift"] if shift else []) + (["Alt"] if opt else [])
        return "+".join(mods + [key.upper() if len(key) == 1 else key])

    def _add_app_menu(self):
        """The menu bar, on macOS and Windows. Its items' keys follow Whorld's,
        with Ctrl for ⌘ on Windows. On macOS the GLim menu (Tk's "apple" menu)
        gets Check for Updates… above Settings, Services, Hide and Quit; macOS
        adds its own items to Window and Help (GLim Help opens the online manual)."""
        mac = sys.platform == "darwin"
        A = self._accel
        ed = self.editor
        if mac:
            self.after(0, self._one_full_screen)
        bar = tk.Menu(self)
        if mac:
            app_menu = tk.Menu(bar, name="apple", tearoff=0)
            app_menu.add_command(label="Check for Updates…", command=lambda: self.check_for_updates(manual=True))
            bar.add_cascade(menu=app_menu)
        state = {}                          # check marks, brought up to date as a menu opens

        def check(menu, label, var, command, accelerator=None):
            v = tk.BooleanVar(self, value=False)
            state[var] = v
            # the variable flips before command runs: put it back, and let the
            # refresh (as the menu next opens) show the real state
            menu.add_checkbutton(label=label, variable=v, accelerator=accelerator,
                                 command=lambda: (v.set(not v.get()), command()))

        # File
        file = tk.Menu(bar, tearoff=0)
        file.add_command(label="Open Shader…", accelerator=A("O"), command=self.open_file)
        file.add_command(label="Save Settings", accelerator=A("S"), command=ed.save)
        file.add_command(label="Save Code As…", accelerator=A("S", shift=True), command=self.save_file)
        file.add_separator()
        file.add_command(label="Add Shaders to Queue…", command=self._add_files_dialog)
        file.add_command(label="Add Folder to Queue…", command=self._add_folder_dialog)
        # the Queue's files, as Whorld's File > Playlist (same keys)
        pl = tk.Menu(file, tearoff=0)
        pl.add_command(label="New Playlist", accelerator=A("N", shift=True), command=self.new_playlist)
        pl.add_command(label="Open Playlist…", accelerator=A("O", shift=True), command=self.open_playlist)
        self._recent_menu = tk.Menu(pl, tearoff=0, postcommand=self._fill_recent_playlists)
        pl.add_cascade(label="Open Recent", menu=self._recent_menu)
        pl.add_separator()
        pl.add_command(label="Save Playlist", accelerator=A("S", opt=True), command=self.save_playlist)
        pl.add_command(label="Save Playlist As…", accelerator=A("S", opt=True, shift=True),
                       command=self.save_playlist_as)
        file.add_cascade(label="Playlist", menu=pl)
        file.add_separator()
        plugin_ext = ".bundle" if mac else ".dll"
        file.add_command(label=f"Build FFGL Plugin ({plugin_ext})", command=self._build_single)
        file.add_command(label="Export ISF…", command=self._export_isf_single)
        file.add_separator()
        file.add_command(label="Show Shaders Folder",
                         command=lambda: self._show_folder(fffolders.startup_folder()))
        file.add_command(label="Show Exports Folder",
                         command=lambda: self._show_folder(fffolders.folder(fffolders.EXPORTS)))
        if not mac:
            file.add_separator()
            file.add_command(label="Settings…", accelerator=A(","), command=self.show_settings)
            file.add_separator()
            file.add_command(label="Exit", accelerator="Alt+F4", command=self.destroy)   # as the close button
        bar.add_cascade(label="File", menu=file)

        # Edit: the standard items, sent to the widget with the keyboard focus
        def send(event):
            w = self.focus_get()
            if w is not None:
                w.event_generate(event)
        edit = tk.Menu(bar, tearoff=0)
        for item in (("Undo", "<<Undo>>", A("Z")), ("Redo", "<<Redo>>", A("Z", shift=True) if mac else A("Y")),
                     None,
                     ("Cut", "<<Cut>>", A("X")), ("Copy", "<<Copy>>", A("C")),
                     ("Paste", "<<Paste>>", A("V")), ("Delete", "<<Clear>>", None),
                     ("Select All", "<<SelectAll>>", A("A"))):
            if item is None:
                edit.add_separator()
                continue
            label, event, key = item
            edit.add_command(label=label, accelerator=key, command=lambda e=event: send(e))
        bar.add_cascade(label="Edit", menu=edit)

        # Shader: Whorld's Image menu (the live controls, then the playlist)
        shader = tk.Menu(bar, tearoff=0)
        act = lambda *a: (lambda: ed.do_action(a))      # MIDI Learn picks these instead
        check(shader, "Pause", "pause", act("pause"), A("Space", shift=True, cmd=False))
        shader.add_command(label="Step", command=ed.step_frame,
                           accelerator=A("Space", opt=True, cmd=False) if mac else A("Space"))
        shader.add_command(label="Restart", accelerator=A("Delete", shift=True, cmd=False), command=act("restart"))
        shader.add_separator()
        shader.add_command(label="Next Shader", accelerator=A("Down"), command=act("play", 1))
        shader.add_command(label="Previous Shader", accelerator=A("Up"), command=act("play", -1))
        shader.add_command(label="Random Shader", accelerator=A("/"), command=act("random"))
        check(shader, "Auto Advance", "auto", act("auto"), A("P", shift=True))
        check(shader, "Blackout", "blackout", act("blackout"), A("B"))
        cue = tk.Menu(shader, tearoff=0)
        opt = "⌥" if mac else "Alt+"
        cmd = "⌘" if mac else "Ctrl+"
        for entry in (("Go (Return)", ("go",)), None,
                              (f"Cue Next ({opt}↓)", ("cue", 1)), (f"Cue Previous ({opt}↑)", ("cue", -1)),
                              (f"Cue 10 Down ({opt}⇧↓)" if mac else "Cue 10 Down (Shift+Alt+↓)", ("cue", 10)),
                              (f"Cue 10 Up ({opt}⇧↑)" if mac else "Cue 10 Up (Shift+Alt+↑)", ("cue", -10)),
                              (f"Cue First (⇧{opt}{cmd}↑)" if mac else "Cue First (Ctrl+Shift+Alt+↑)", ("cue_end", -1)),
                              (f"Cue Last (⇧{opt}{cmd}↓)" if mac else "Cue Last (Ctrl+Shift+Alt+↓)", ("cue_end", 1)),
                              (f"Cue Random ({opt}/)", ("cue_random",))):
            if entry is None:
                cue.add_separator()
            else:
                cue.add_command(label=entry[0], command=lambda a=entry[1]: ed.do_action(a))
        shader.add_cascade(label="Cue", menu=cue)
        shader.add_separator()
        shader.add_command(label="Analyze", accelerator=A("Return"), command=self._analyze_single)
        bar.add_cascade(label="Shader", menu=shader)

        # Audio, as Whorld's: the modulation rows on or off (the rows: View >
        # Modulation), and keeping the count with the music. Through do_action,
        # so MIDI Learn picks them.
        audio_menu = tk.Menu(bar, tearoff=0)
        act = lambda *a: (lambda: ed.do_action(a))                     # noqa: E731
        check(audio_menu, "Audio Modulation", "modulation", act("mod_on"), A("'"))
        check(audio_menu, "Reset to 1.1 When Turned On", "reset_on",
              lambda: self.audio.set_reset_on(not self.audio.reset_on))
        audio_menu.add_separator()
        audio_menu.add_command(label="Reset to 1.1", accelerator=A("\\"), command=act("reset_one"))
        for label, beats, keyname, shift, opt in (
                ("Beat Back", -1, "[", False, False), ("Beat Forward", 1, "]", False, False),
                ("Bar Back", -4, "[", True, False), ("Bar Forward", 4, "]", True, False),
                ("Half Beat Back", -0.5, "[", False, True), ("Half Beat Forward", 0.5, "]", False, True)):
            audio_menu.add_command(label=label, accelerator=A(keyname, shift=shift, opt=opt),
                                   command=act("nudge", beats))
        audio_menu.add_separator()
        beat_menu = tk.Menu(audio_menu, tearoff=0)
        for key, name in self.audio.beat_choices():
            check(beat_menu, name, "beat_" + key, lambda k=key: self.audio.set_beat_from(k))
        audio_menu.add_cascade(label="Beat From", menu=beat_menu)
        check(audio_menu, "NoTap Sound", "notap", lambda: self.audio.set_notap(not self.audio.notap_on))
        audio_menu.add_separator()
        audio_menu.add_command(label="Audio Settings…", command=lambda: self.show_settings("Input"))
        bar.add_cascade(label="Audio", menu=audio_menu)

        # View
        view = tk.Menu(bar, tearoff=0)
        view.add_command(label="Enter Full Screen", accelerator=A("F"), command=ed._toggle_fullscreen)
        view.add_command(label="Enter Full Screen on Other Display", accelerator=A("F", shift=True),
                         command=ed.fullscreen_other)
        check(view, "Detach", "detach", ed.open_output_window, A("D"))
        view.add_separator()
        check(view, "Show Perform Bar", "bar", lambda: ed.set_bar_shown(not ed.bar_shown), A("B", opt=True))
        check(view, "Show Tips on Hover", "tips", self.toggle_tips, A("I", opt=True))
        # ` (the key left of 1, EditorPanel.key, as Whorld's): Tk only shows it
        check(view, "Show Info Overlay", "info", ed.toggle_info, "`")
        check(view, "MIDI Learn", "learn", self.toggle_midi_learn, A("L", opt=True))
        view.add_command(label="Modulation", accelerator=A("7", opt=True), command=self.show_modulation)
        view.add_separator()
        sender = "Syphon" if mac else "Spout"
        # no key: ⇧⌘Y (Whorld's) is macOS's Make New Sticky Note, which Tk can't keep from running
        check(view, f"{sender} Output", "spout", lambda: ed.toggle_sending("spout"))
        bar.add_cascade(label="View", menu=view)

        # Window: the views, as Whorld's layouts
        window = tk.Menu(bar, name="window", tearoff=0) if mac else tk.Menu(bar, tearoff=0)
        for n, v in enumerate(VIEWS, 1):
            window.add_command(label=v, accelerator=A(str(n), ctrl=True) if mac else A(str(n)),
                               command=lambda v=v: self._select_view(v))
        if mac:
            window.add_separator()
        bar.add_cascade(label="Window", menu=window)

        # Help: macOS puts "GLim Help" in it itself, which runs ::tk::mac::ShowHelp
        help_menu = tk.Menu(bar, name="help", tearoff=0) if mac else tk.Menu(bar, tearoff=0)
        manual = lambda *args: webbrowser.open("https://glim.sqrl.biz/USER_MANUAL")
        if not mac:
            help_menu.add_command(label="GLim Help", accelerator="F1", command=manual)
            help_menu.add_separator()
        help_menu.add_command(label="Report a Bug…", command=lambda: self.report("bug_report.yml"))
        help_menu.add_command(label="Request a Feature…", command=lambda: self.report("feature_request.yml"))
        if not mac:
            help_menu.add_separator()
            help_menu.add_command(label="Check for Updates…", command=lambda: self.check_for_updates(manual=True))
        bar.add_cascade(label="Help", menu=help_menu)
        if mac:
            self.createcommand("::tk::mac::ShowHelp", manual)
            # Defining it makes macOS's Settings… (⌘,) item in the GLim menu work
            self.createcommand("::tk::mac::ShowPreferences", lambda *args: self.show_settings())

        def refresh():
            """Check marks, labels and what can't be used now, as a menu opens."""
            out = ed._fs["view"] if ed._fs else None
            out_open = bool(out and out.win and not out.closed)
            full = bool(out_open and out.fullscreen)
            on = {"pause": not ed.playing, "auto": ed.auto, "blackout": ed.blacked_out,
                  "detach": out_open and out.windowed, "bar": ed.bar_shown, "tips": W.Tip.shown,
                  "info": ed.info_on, "learn": self.midi.learning, "modulation": self.audio.on,
                  "reset_on": self.audio.reset_on, "notap": self.audio.notap_on,
                  **{"beat_" + k: k == self.audio.beat_from for k, _name in self.audio.beat_choices()},
                  "spout": ed.send_on.get("spout", False)}
            for key, var in state.items():
                var.set(bool(on.get(key)))
            some = bool(ed.get_playlist())
            for label in ("Next Shader", "Previous Shader", "Random Shader"):
                shader.entryconfigure(label, state="normal" if some else "disabled")
            view.entryconfigure(0, label="Exit Full Screen" if full else "Enter Full Screen")
            others = len(ed.displays()) > 1 and not (out_open and out.windowed)
            view.entryconfigure(1, state="normal" if others else "disabled",
                                label="Move Full Screen to Next Display" if full else "Enter Full Screen on Other Display")
            view.entryconfigure(2, state="disabled" if full else "normal")
            from glim import validate as V
            if not V.SENDER_KIND:
                view.entryconfigure(f"{sender} Output", state="disabled")
        for m in (shader, view, audio_menu):
            m.configure(postcommand=refresh)
        tk.Tk.configure(self, menu=bar)
        W.Tip.shown = ffprefs.load().get("tips", True)     # View > Show Tips on Hover (⌥⌘I)
        self._bind_menu_keys()

    def apply_theme(self):
        """Show the theme as chosen now, at once, as Whorld does: from Settings,
        from Whorld (the choice is shared), or System following the computer."""
        learn = self.editor.learn
        if learn.active:
            learn.clear()                   # its tints are blends of the old accent
        mapping = T.reload()
        if mapping:
            T.apply(self)                   # CustomTkinter's defaults, the menus' light or dark
            count, took = live_theme.restyle(self, mapping)
            for w in live_theme.widgets(self):
                if isinstance(w, (tk.Tk, tk.Toplevel)):
                    T.colour_title_bar(w)
            print(f"GLim: theme applied to {count} widgets in {took * 1000:.0f} ms")
        if learn.active:
            learn.refresh()
        return mapping

    def _theme_watch(self):
        try:
            if T.changed_on_disk():
                self.apply_theme()
                from settings_window import SettingsWindow
                win = SettingsWindow._open
                if win is not None and win.winfo_exists():
                    win.theme_changed_elsewhere()
        except Exception as e:              # a theme is cosmetic: never stop the watch
            print(f"GLim: theme not applied ({e})")
        self.after(THEME_WATCH_MS, self._theme_watch)

    def _one_full_screen(self):
        """macOS: GLim's own full screen only, as Whorld's (the green button zooms),
        and no window tabs, so macOS doesn't add its Enter Full Screen, Show Tab
        Bar and tab items to the View and Window menus."""
        try:
            import AppKit
            AppKit.NSWindow.setAllowsAutomaticWindowTabbing_(False)
            for w in AppKit.NSApp.windows():
                w.setTabbingMode_(AppKit.NSWindowTabbingModeDisallowed)
                w.setCollectionBehavior_(w.collectionBehavior() | AppKit.NSWindowCollectionBehaviorFullScreenNone)
        except Exception:
            pass

    def _bind_menu_keys(self):
        """The menus' keys that EditorPanel.key doesn't take (it has the playlist
        keys, Space, ⌘B, ⌘D, ⇧⌘P and Restart's). Tk only shows a menu's keys."""
        ed = self.editor
        mac = sys.platform == "darwin"
        mod = "Command" if mac else "Control"

        def run(fn):
            return lambda e: (fn(), "break")[1]
        keys = [(f"<{mod}-o>", self.open_file), (f"<{mod}-s>", ed.save), (f"<{mod}-S>", self.save_file),
                (f"<{mod}-N>", self.new_playlist), (f"<{mod}-O>", self.open_playlist),   # File > Playlist
                (f"<{mod}-apostrophe>", lambda: ed.do_action(("mod_on",))),   # Audio Modulation
                (f"<{mod}-F>", ed.fullscreen_other), (f"<{mod}-Return>", self._analyze_single),
                # ⌥⌘B: Tk on macOS names the key by what Option makes of it (∫)
                ("<Command-Option-integral>" if mac else "<Control-Alt-b>",
                 lambda: ed.set_bar_shown(not ed.bar_shown))]
        if not mac:
            keys += [("<Control-comma>", self.show_settings),
                     ("<F1>", lambda: webbrowser.open("https://glim.sqrl.biz/USER_MANUAL"))]
        if mac:
            # ⌥⌘I: Tk names the key by what Option makes of it (a dead key, unnamed),
            # so match the I key itself (macOS key code 34, in the top byte)
            # ⌥⌘L (MIDI Learn) and ⌥⌘7 (Modulation) the same way: keys 37, and 26
            # (89 on the keypad)
            def tips_key(e):
                if e.state & 0x18 == 0x18 and not e.state & 0x1:
                    fn = {34: self.toggle_tips, 37: self.toggle_midi_learn,
                          26: self.show_modulation, 89: self.show_modulation}.get(e.keycode >> 24)
                    if fn:
                        fn()
                        return "break"
            self.bind_all("<KeyPress>", tips_key, add="+")

            # ⌥⌘S / ⌥⇧⌘S: Save Playlist (As…), by key code (S is 1): ⌥ makes ß
            def playlist_key(e):
                if e.keycode >> 24 == 1 and e.state & 0x18 == 0x18 and not e.state & 0x4:
                    (self.save_playlist_as if e.state & 0x1 else self.save_playlist)()
                    return "break"
            self.bind_all("<KeyPress>", playlist_key, add="+")

            # The beat keys (Audio menu, as Whorld's): ⌘\ Reset to 1.1, ⌘[ / ⌘]
            # a beat, with ⇧ a bar, with ⌥ half a beat. By key code ([ 33, ] 30,
            # \ 42), since ⇧ and ⌥ change the characters
            def beat_key(e):
                code, st = e.keycode >> 24, e.state
                if not st & 0x8 or st & 0x4 or code not in (30, 33, 42):
                    return None
                if code == 42:
                    if st & 0x11:
                        return None
                    ed.do_action(("reset_one",))
                    return "break"
                d = 1 if code == 30 else -1
                beats = d * 0.5 if st & 0x10 else d * 4 if st & 0x1 else d
                if st & 0x10 and st & 0x1:
                    return None
                ed.do_action(("nudge", beats))
                return "break"
            self.bind_all("<KeyPress>", beat_key, add="+")
        else:
            keys.append(("<Control-Alt-i>", self.toggle_tips))
            keys.append(("<Control-Alt-s>", self.save_playlist))
            keys.append(("<Control-Alt-S>", self.save_playlist_as))
            keys.append(("<Control-Alt-l>", self.toggle_midi_learn))
            keys.append(("<Control-Alt-Key-7>", self.show_modulation))
            keys.append(("<Control-backslash>", lambda: ed.do_action(("reset_one",))))
            for seq, beats in (("<Control-bracketleft>", -1), ("<Control-bracketright>", 1),
                               ("<Control-braceleft>", -4), ("<Control-braceright>", 4),
                               ("<Control-Alt-bracketleft>", -0.5), ("<Control-Alt-bracketright>", 0.5)):
                keys.append((seq, lambda b=beats: ed.do_action(("nudge", b))))
        for seq, fn in keys:
            self.bind_all(seq, run(fn))
        if not mac:
            # Tk's text boxes use Ctrl+O (new line) and Ctrl+D (delete) before the
            # window sees them: the menu's keys come first, as Windows users expect
            for cls in ("Text", "Entry"):
                self.bind_class(cls, "<Control-o>", run(self.open_file))
                self.bind_class(cls, "<Control-d>", run(lambda: ed.do_action(("detach",))))

    def _show_folder(self, path):
        """Show a folder in Finder / Explorer (made first, if need be)."""
        try:
            os.makedirs(path, exist_ok=True)
            if sys.platform == "darwin":
                subprocess.Popen(["open", path])
            elif sys.platform == "win32":
                os.startfile(path)
        except OSError as e:
            self.log(f"Couldn't show {path}: {e}")

    def toggle_midi_learn(self):
        """View > MIDI Learn (⌥⌘L), as Whorld's: click a control, then move a knob."""
        self.midi.set_learning(not self.midi.learning)

    def _midi_changed(self):
        self.editor.learn.refresh()
        from settings_window import SettingsWindow
        win = SettingsWindow._open
        if win is not None and win.winfo_exists():
            win.show_midi()

    def _slot_of(self, path):
        """MIDI Learn: a queue path's target (its place in the playlist)."""
        paths = self._playlist()
        return f"slot:{paths.index(path) + 1}" if path in paths else None

    def _queue_slot(self, iid):
        item = self._items_by_iid.get(iid)
        return self._slot_of(item.path) if item else None

    def toggle_tips(self):
        """View > Show Tips on Hover (⌥⌘I), as Whorld's: kept for the next launch."""
        W.Tip.shown = not W.Tip.shown
        data = ffprefs.load()
        data["tips"] = W.Tip.shown
        ffprefs.save(data)

    def show_modulation(self):
        """View > Modulation (⌥⌘7), as Whorld's Modulation panel."""
        from modulation_window import ModulationWindow
        return ModulationWindow.show(self)

    def _audio_changed(self):
        from modulation_window import ModulationWindow
        for win in (ModulationWindow._open, SettingsWindow._open):
            if win is not None and win.winfo_exists():
                if isinstance(win, ModulationWindow):
                    win.refresh()
                else:
                    win._show_audio_status()

    def show_settings(self, tab=None):
        """The Settings window (src/settings_window.py)."""
        return SettingsWindow.show(self, tab)

    # -----------------------------------------------------------------------
    # Report a Bug / Request a Feature (.github/ISSUE_TEMPLATE)
    # -----------------------------------------------------------------------
    ISSUES_URL = "https://github.com/bzsqrl/GLim/issues/new"

    @staticmethod
    def system_name():
        """The system for bug reports: macOS 15.2 (arm64), Windows 11 (10.0.22631, AMD64)."""
        if sys.platform == "darwin":
            return f"macOS {platform.mac_ver()[0]} ({platform.machine()})"
        if sys.platform == "win32":
            version = platform.win32_ver()[1]                   # e.g. 10.0.22631
            try:
                name = "11" if int(version.split(".")[2]) >= 22000 else platform.release()
            except (IndexError, ValueError):
                name = platform.release()
            return f"Windows {name} ({version}, {platform.machine()})"
        return platform.platform()

    def report(self, template):
        """Open a GitHub issue form in the browser with GLim's version, the
        system and the GPU filled in (a form takes field values from URL
        parameters named by the fields' ids). For a bug, also show GLim.log
        in Finder / Explorer, ready to drag into the form."""
        fields = {"template": template, "version": __version__}
        if template == "bug_report.yml":
            fields.update(system=self.system_name(), gpu=self._gpu_name)
        webbrowser.open(f"{self.ISSUES_URL}?{urllib.parse.urlencode(fields)}")
        log = error_log.path()
        if template == "bug_report.yml" and os.path.isfile(log):
            try:
                if sys.platform == "darwin":
                    subprocess.Popen(["open", "-R", log])
                elif sys.platform == "win32":
                    subprocess.Popen(["explorer", "/select,", log])
            except OSError:
                pass

    def check_for_updates(self, manual=False):
        """Ask GitHub in the background. By hand (manual=True) every outcome is
        shown, and a skipped version is offered again; automatically, only a
        new version, and not while the output is fullscreen."""
        if self._update_checking:
            return
        self._update_checking = True
        box = {}
        threading.Thread(target=lambda: box.update(result=ffupdates.check(manual)), daemon=True).start()
        self._poll_update_check(box, manual)

    def _poll_update_check(self, box, manual):
        if "result" not in box:                 # Tk is only touched from this thread
            self.after(200, self._poll_update_check, box, manual)
            return
        self._update_checking = False
        release, error = box["result"]
        me = ffupdates.current()
        if release:
            self.log(f"{release.title} is available (you have {me.display}): {release.page}")
            if manual:
                self._offer_update(release)
            else:
                self._update_pending = release
                self._offer_when_not_performing()
        elif manual and error:
            self._update_dialog("GLim couldn't check for updates.",
                                f"{error}\n\nNew versions are also listed at {ffupdates.RELEASES_PAGE}")
        elif manual:
            newest = "the newest" + ("" if me.prerelease else " release")
            self._update_dialog("GLim is up to date.", f"Version {me.display} is {newest}.")

    def _performing(self):
        """The output is fullscreen (here or on another monitor): don't interrupt."""
        fs = getattr(self.editor, "_fs", None)
        view = fs["view"] if fs else None
        return bool(view and view.fullscreen and not view.closed)

    def _offer_when_not_performing(self):
        if self._update_pending is None:
            return
        if self._performing():
            self.after(2000, self._offer_when_not_performing)
            return
        release, self._update_pending = self._update_pending, None
        self._offer_update(release)

    def _offer_update(self, release):
        me = ffupdates.current()
        app = "drag GLim.app to Applications, replacing this one" if sys.platform == "darwin" \
            else "replace GLim.exe with the new one"
        self._update_dialog(f"{release.title} is available.",
                            f"You have version {me.display}. Download it from GitHub, then install "
                            f"it as before: unzip it and {app}.",
                            notes=ffupdates.summary(release.notes),
                            buttons=[("Download…", lambda: webbrowser.open(release.page)),
                                     ("Later", None),
                                     ("Skip This Version", lambda: ffupdates.skip(release.version))])

    def _update_dialog(self, message, info, notes="", buttons=(("OK", None),)):
        """A small modal window: message, info, the release notes if any, the
        automatic-checks switch and the buttons (the first is the default)."""
        win = ctk.CTkToplevel(self)
        win.withdraw()
        win.title("GLim Updates")
        win.transient(self)
        win.resizable(False, False)
        ctk.CTkLabel(win, text=message, font=T.ui(15, "bold"), anchor="w", justify="left",
                     wraplength=460).pack(fill="x", padx=20, pady=(18, 4))
        ctk.CTkLabel(win, text=info, font=T.ui(13), text_color=T.DIM, anchor="w", justify="left",
                     wraplength=460).pack(fill="x", padx=20)
        if notes:
            rows = sum(1 + len(line) // 70 for line in notes.split("\n"))    # roughly, once wrapped
            box = ctk.CTkTextbox(win, width=460, height=min(200, 24 + 17 * rows), font=T.ui(12),
                                 wrap="word", border_width=1)
            box.insert("1.0", notes)
            box.configure(state="disabled")
            box.pack(padx=20, pady=(12, 0))
        auto = tk.BooleanVar(value=ffupdates.auto_enabled())
        ctk.CTkCheckBox(win, text="Check for updates automatically (once a day)", variable=auto,
                        font=T.ui(12), command=lambda: ffupdates.set_auto(auto.get())
                        ).pack(anchor="w", padx=20, pady=(12, 0))

        def close(action=None):
            try:
                win.grab_release()
            except tk.TclError:
                pass
            win.destroy()
            if action:
                action()
        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(16, 18))
        for i, (label, action) in enumerate(buttons):     # packed right to left: the default rightmost
            first = i == 0
            ctk.CTkButton(row, text=label, width=90,
                          fg_color=T.ACCENT if first else T.BUTTON,
                          hover_color=T.ACCENT_HOVER if first else T.BUTTON_HOVER,
                          command=lambda a=action: close(a)).pack(side="right", padx=(8, 0))
        default = buttons[0][1]
        win.bind("<Return>", lambda e: close(default))
        win.bind("<Escape>", lambda e: close())
        win.protocol("WM_DELETE_WINDOW", close)

        win.update_idletasks()                  # centre over GLim's window
        x = self.winfo_rootx() + (self.winfo_width() - win.winfo_reqwidth()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - win.winfo_reqheight()) // 3
        win.geometry(f"+{max(0, x)}+{max(0, y)}")
        win.deiconify()
        win.after(10, lambda: T.colour_title_bar(win))
        win.lift()
        win.focus_force()
        try:
            win.wait_visibility()
            win.grab_set()
        except tk.TclError:
            pass

    # -----------------------------------------------------------------------
    # Shared log helper
    # -----------------------------------------------------------------------
    def report_callback_exception(self, exc_type, exc, tb):
        """An error in a button, key or timer callback: into GLim.log and the Log."""
        self.log(error_log.error("the window", exc_type, exc, tb))

    def _thread_exception(self, args):
        """An error in a background thread (threading.excepthook)."""
        if args.exc_type is SystemExit:
            return
        name = args.thread.name if args.thread else "a thread"
        self._gui_log(error_log.error(name, args.exc_type, args.exc_value, args.exc_traceback))

    def log(self, text: str):
        error_log.write(text)
        tag = T.log_tag(text)
        if tag in ("warn", "error") and getattr(self, "view", None) == PERFORM:
            self.editor.flash(text, T.RED_TEXT if tag == "error" else T.AMBER_TEXT)
        self.textbox_log.insert("end", f"> {text}\n", tag)
        lines = int(self.textbox_log.index("end-1c").split(".")[0])
        if lines > LOG_MAX_LINES + 500:
            self.textbox_log.delete("1.0", f"{lines - LOG_MAX_LINES}.0")
        self.textbox_log.see("end")

    def _gui_log(self, msg: str):
        self.after(0, lambda m=msg: self.log(m))

    # -----------------------------------------------------------------------
    # Queue management
    # -----------------------------------------------------------------------
    def _add_paths(self, paths: list[str]):
        """Add a list of file paths to the queue (dedup by path)."""
        existing = {item.path for item in self._queue}
        new_items = []
        for p in paths:
            if not os.path.isfile(p):
                continue
            if Path(p).suffix.lower() not in VALID_EXTENSIONS:
                continue
            if p in existing:
                continue
            item = QueueItem(p)
            self._queue.append(item)
            existing.add(p)
            self._add_queue_row(item)
            new_items.append(item)
        if new_items:
            self._show_drop_hint(False)
            self.log(f"Added {len(new_items)} file(s) to queue. Total: {len(self._queue)}")
            self._refresh_perform_list()
            # Detecting the type runs the converter (~15 ms a file), so do it off the UI thread.
            threading.Thread(target=self._detect_formats, args=(new_items,), daemon=True).start()

    def _detect_formats(self, items: list[QueueItem]):
        for item in items:
            fmt = detect_format(item.path)
            self.after(0, lambda it=item, f=fmt: self._set_item_format(it, f))

    def _set_item_format(self, item: QueueItem, fmt: str):
        item.fmt = fmt
        if item.iid and self.tree.exists(item.iid):
            self.tree.set(item.iid, "type", fmt)

    def _show_drop_hint(self, show: bool):
        if show:
            self.lbl_drop.place(relx=0.5, rely=0.25, anchor="center")
        else:
            self.lbl_drop.place_forget()

    def _add_files_dialog(self):
        paths = ctk.filedialog.askopenfilenames(
            title="Add shader files",
            filetypes=[("Shader Source", "*.fs *.txt *.glsl"), ("All Files", "*.*")])
        if paths:
            self._add_paths(list(paths))

    def _add_folder_dialog(self):
        folder = ctk.filedialog.askdirectory(title="Add folder of shader files",
                                             initialdir=fffolders.startup_folder())
        if not folder:
            return
        self._add_paths(fffolders.shader_files(folder))
        self._remember_startup_folder(folder)

    def _remember_startup_folder(self, folder):
        """A folder added to the Queue (Add Folder..., or one dropped alone) is
        the one loaded at the next launch (Settings > General shows it)."""
        if os.path.normcase(os.path.abspath(folder)) != os.path.normcase(fffolders.startup_folder()):
            fffolders.set_startup_folder(folder)
            self.log(f"GLim will load {fffolders.display(os.path.abspath(folder))} when it starts "
                     "(Settings > General).")

    def _load_startup_folder(self):
        """At launch: every shader in the startup folder into the Queue, and the
        first playing in Studio (the output stays closed until opened)."""
        fffolders.setup(self.log)
        if self._restore_playlist():        # the playlist (or unsaved Queue) of the last session
            self._show_view(PERFORM)
            self._enter_studio(force=True)
            return
        folder = fffolders.startup_folder()
        chosen = fffolders.chosen_startup_folder()
        if chosen and os.path.normcase(chosen) != os.path.normcase(folder):
            self.log(f"{fffolders.display(chosen)} isn't there any more: loading "
                     f"{fffolders.display(folder)} instead.")
        files = fffolders.shader_files(folder) if os.path.isdir(folder) else []
        if not files:
            self.log(f"No shaders in {fffolders.display(folder)}: put some there, or add them "
                     "to the Queue (Add Folder... makes a folder the one loaded at launch).")
            self._playlist_saved = self._playlist_state()
            return
        self._add_paths(files)
        self._playlist_saved = self._playlist_state()       # untitled, as loaded: not edited
        self._show_view(PERFORM)
        self._enter_studio(force=True)

    # -----------------------------------------------------------------------
    # Playlists (File > Playlist, as Whorld's; src/playlist.py): the Queue as a
    # file. The Queue, the playlist's path and whether it's edited are kept in
    # prefs.json "playlist" as they change, so the next launch (or one after a
    # crash) has them back: quitting doesn't ask to save.
    # -----------------------------------------------------------------------
    def _playlist_state(self):
        return (tuple(i.path for i in self._queue), self.editor.auto_seconds)

    @property
    def playlist_modified(self):
        return self._playlist_state() != self._playlist_saved

    def playlist_title(self):
        return PL.title(self.playlist_path)

    def _playlist_tick(self):
        """Twice a second: the Queue's heading and the remembered session follow
        the Queue (any change: added, removed, sorted, cleared, Auto Advance)."""
        try:
            state = (self._playlist_state(), self.playlist_path, self._playlist_saved)
            if state != self._playlist_seen:
                self._playlist_seen = state
                self._show_playlist_title()
                if self._playlist_restored:     # not before the launch's own restore
                    self._remember_playlist()
        finally:
            self.after(PLAYLIST_TICK_MS, self._playlist_tick)

    def _show_playlist_title(self):
        t = self.playlist_title() + (" (edited)" if self.playlist_modified and
                                     (self.playlist_path or self._queue) else "")
        if hasattr(self, "lbl_playlist"):
            self.lbl_playlist.configure(text=t)
        if hasattr(self, "perform_list"):
            self.perform_list.heading("name", text=t)

    def _remember_playlist(self):
        data = ffprefs.load()
        shaders, auto = self._playlist_state()
        data["playlist"] = {"path": self.playlist_path, "shaders": list(shaders), "auto_seconds": auto,
                            "modified": self.playlist_modified}
        try:
            ffprefs.save(data)
        except OSError as e:
            self.log(f"Couldn't remember the Queue: {e}")

    def _restore_playlist(self):
        """At launch: the last session's playlist from its file (if unchanged
        since saved), else the Queue as it was. False if there's none."""
        self._playlist_restored = True
        s = ffprefs.load().get("playlist")
        if not isinstance(s, dict):
            return False
        path = s.get("path") if isinstance(s.get("path"), str) else None
        if path and not s.get("modified") and os.path.isfile(path):
            return self._open_playlist_file(path, quiet=True)
        shaders = [p for p in s.get("shaders") or [] if isinstance(p, str) and os.path.isfile(p)]
        if not shaders:
            return False
        self._add_paths(shaders)
        auto = s.get("auto_seconds")
        if isinstance(auto, (int, float)) and auto > 0:
            self.editor.set_auto_seconds(auto)
        self.playlist_path = path if path and os.path.isfile(path) else None
        self._playlist_saved = None         # edited (since saved, or never saved)
        if self.playlist_path:
            try:
                found, _missing, a = PL.read(self.playlist_path, fffolders.folder(fffolders.SHADERS))
                self._playlist_saved = (tuple(found), a or self.editor.auto_seconds)
            except PL.PlaylistError:
                pass
        self.log(f"Queue from the last session: {self.playlist_title()}"
                 + (" (edited)" if self.playlist_modified else ""))
        return True

    def _confirm_discard_playlist(self):
        """Before New or Open: save an edited playlist? False to stop."""
        if not self.playlist_modified or not (self._queue or self.playlist_path):
            return True
        from tkinter import messagebox
        answer = messagebox.askyesnocancel(
            "Save Playlist",
            f"Do you want to save the changes you made to the playlist \"{self.playlist_title()}\"?",
            detail="Yes saves it, No lets the changes go.", parent=self)
        if answer is None:
            return False
        return self.save_playlist() if answer else True

    def new_playlist(self):
        """File > Playlist > New Playlist (⇧⌘N): an empty Queue, untitled."""
        if not self._confirm_discard_playlist():
            return
        self._remove_items(list(self._queue))
        self.playlist_path = None
        self._playlist_saved = self._playlist_state()
        self.log("New playlist: add shaders to the Queue.")

    def open_playlist(self, path=None):
        """File > Playlist > Open Playlist… (⇧⌘O), Open Recent, or a playlist dropped."""
        if not self._confirm_discard_playlist():
            return
        if not path:
            path = ctk.filedialog.askopenfilename(
                parent=self, title="Open Playlist", initialdir=self._playlist_dir(),
                filetypes=[("GLim Playlist", f"*{PL.EXT}"), ("All Files", "*.*")])
            if not path:
                return
        self._open_playlist_file(path)

    def _open_playlist_file(self, path, quiet=False):
        try:
            found, missing, auto = PL.read(path, fffolders.folder(fffolders.SHADERS))
        except PL.PlaylistError as e:
            if quiet:
                self.log(f"Couldn't open the playlist {os.path.basename(path)}: {e}")
            else:
                from tkinter import messagebox
                messagebox.showerror("Open Playlist", f"{os.path.basename(path)}: {e}", parent=self)
            return False
        self._remove_items(list(self._queue))
        self._add_paths(found)
        if auto:
            self.editor.set_auto_seconds(auto)
        self.playlist_path = os.path.abspath(path)
        self._playlist_saved = self._playlist_state()
        self._add_recent_playlist(self.playlist_path)
        self.log(f"Playlist {self.playlist_title()}: {len(found)} shader(s)."
                 + (f" Not found: {', '.join(missing)}." if missing else ""))
        if missing and not quiet:
            from tkinter import messagebox
            messagebox.showwarning(
                "Open Playlist", f"{len(missing)} of the playlist's shaders weren't found:",
                detail="\n".join(missing[:12]) + ("\n…" if len(missing) > 12 else "")
                + "\n\nGLim looked where they were, beside the playlist, and in Documents › GLim › Shaders.",
                parent=self)
        return True

    def save_playlist(self):
        """File > Playlist > Save Playlist (⌥⌘S): to its file, or Save As for a new one."""
        if not self.playlist_path:
            return self.save_playlist_as()
        return self._write_playlist(self.playlist_path)

    def save_playlist_as(self):
        """File > Playlist > Save Playlist As… (⌥⇧⌘S)."""
        path = ctk.filedialog.asksaveasfilename(
            parent=self, title="Save Playlist", initialdir=self._playlist_dir(make=True),
            initialfile=self.playlist_title() + PL.EXT, defaultextension=PL.EXT,
            filetypes=[("GLim Playlist", f"*{PL.EXT}")])
        if not path:
            return False
        return self._write_playlist(path)

    def _write_playlist(self, path):
        shaders, auto = self._playlist_state()
        try:
            PL.write(path, shaders, auto)
        except OSError as e:
            from tkinter import messagebox
            messagebox.showerror("Save Playlist", f"Couldn't save {os.path.basename(path)}: {e}", parent=self)
            return False
        self.playlist_path = os.path.abspath(path)
        self._playlist_saved = (shaders, auto)
        self._add_recent_playlist(self.playlist_path)
        self.log(f"Playlist saved: {os.path.basename(path)} ({len(shaders)} shader(s)).")
        return True

    def _playlist_dir(self, make=False):
        """Where the dialogs start: the open playlist's folder, else Documents › GLim › Playlists."""
        if self.playlist_path:
            return os.path.dirname(self.playlist_path)
        d = os.path.join(fffolders.root(), PL.FOLDER)
        if make:
            try:
                os.makedirs(d, exist_ok=True)
            except OSError:
                return fffolders.root()
        return d if os.path.isdir(d) else fffolders.root()

    def _add_recent_playlist(self, path):
        data = ffprefs.load()
        recent = [p for p in data.get("recent_playlists") or [] if isinstance(p, str) and p != path]
        data["recent_playlists"] = [path] + recent[:RECENT_PLAYLISTS - 1]
        try:
            ffprefs.save(data)
        except OSError:
            pass

    def _fill_recent_playlists(self):
        m = self._recent_menu
        m.delete(0, "end")
        recent = [p for p in ffprefs.load().get("recent_playlists") or [] if isinstance(p, str)]
        for p in recent:
            m.add_command(label=PL.title(p), command=lambda p=p: self.open_playlist(p),
                          state="normal" if os.path.isfile(p) else "disabled")
        if recent:
            m.add_separator()
        m.add_command(label="Clear Menu", state="normal" if recent else "disabled",
                      command=self._clear_recent_playlists)

    def _clear_recent_playlists(self):
        data = ffprefs.load()
        data["recent_playlists"] = []
        try:
            ffprefs.save(data)
        except OSError:
            pass

    def _on_drop(self, event):
        """Handle drag-and-drop onto the queue area."""
        raw = event.data
        # tkinterdnd2 wraps paths in {} if they contain spaces
        import re
        paths = re.findall(r'\{([^}]+)\}|(\S+)', raw)
        flat = [p[0] or p[1] for p in paths]
        lists = [p for p in flat if p.lower().endswith(PL.EXT)]
        if lists:                           # a playlist dropped: open it (the first)
            self.after(0, lambda: self.open_playlist(lists[0]))
            return
        all_files = []
        for p in flat:
            if os.path.isdir(p):
                all_files += fffolders.shader_files(p)
            elif os.path.isfile(p):
                all_files.append(p)
        self._add_paths(all_files)
        if len(flat) == 1 and os.path.isdir(flat[0]):       # one folder: as Add Folder...
            self._remember_startup_folder(flat[0])

        # If dropping while the Studio tab is active, load the first file into the editor.
        if all_files and self.tabs.get() == STUDIO_TAB:
            if self._playlist_only is not None:     # a playlist of selected rows takes the new files too
                self._playlist_only.update(all_files)
            self._load_file_path(all_files[0])

    def _remove_items(self, items: list[QueueItem]):
        """Remove items from the queue (never the one being built) and renumber."""
        items = [i for i in items if i.status != "building"]
        if not items:
            return 0
        gone = set(map(id, items))
        self.tree.delete(*[i.iid for i in items])
        for i in items:
            self._items_by_iid.pop(i.iid, None)
        self._queue = [i for i in self._queue if id(i) not in gone]
        self._number_queue_rows()
        if not self._queue:
            self._show_drop_hint(True)
        return len(items)

    def _clear_completed(self):
        """Remove only successfully built items from the queue."""
        n = self._remove_items([item for item in self._queue if item.status == "done"])
        self.log(f"Cleared {n} completed item(s). Remaining: {len(self._queue)}")

    def _reset_status(self):
        """Set done / failed rows back to Pending (the selection, or the whole queue),
        so Build FFGL converts them again without reloading the files."""
        items = self._selected_items() or self._queue
        items = [i for i in items if i.status in ("done", "error")]
        for item in items:
            item.status, item.error = "pending", ""
            self._set_item_status(item, "pending", "Pending")
        self.log(f"Reset {len(items)} item(s) to Pending.")

    def _clear_queue(self):
        n = self._remove_items(list(self._queue))
        self.log("Queue cleared." if not self._queue else
                 f"Cleared {n} item(s); the one being built stays. Remaining: {len(self._queue)}")

    def _selected_items(self) -> list[QueueItem]:
        return [self._items_by_iid[i] for i in self.tree.selection() if i in self._items_by_iid]

    def _remove_selected(self):
        self._remove_items(self._selected_items())

    def _open_selected(self):
        """Double-click, or the menu's Open in Studio: always (re)load the first selected row."""
        if self._selected_items():
            self._show_tab(STUDIO_TAB)
            self._enter_studio(force=True)

    def _on_queue_double_click(self, event):
        if self.tree.identify_row(event.y):
            self._open_selected()

    def _on_tab_changed(self):
        """After the view changed by a click or a shortcut (tabs.set() doesn't call this)."""
        self._style_tabs()
        if self.tabs.get() == STUDIO_TAB:
            self._enter_studio()
        else:
            self.tree.focus_set()       # so arrow keys, Delete and Ctrl+A act on the queue

    def _toggle_tab(self, event=None):
        """Shift+Tab: the Queue, and back to Perform or Studio, whichever was last."""
        self._show_view("Queue" if self.view != "Queue" else self._stage_view)
        self._on_tab_changed()
        return "break"

    def _show_tab(self, name):
        """Switch tabs from code: STUDIO_TAB is the playing view last used
        (Perform or Studio); see _show_view."""
        self._show_view(self._stage_view if name == STUDIO_TAB else name)

    def _style_tabs(self):
        """The label of the view showing in full white, the others dimmed."""
        current = self.view
        for name, button in self.tabs._segmented_button._buttons_dict.items():
            button.configure(text_color=T.FG if name == current else T.DIM)

    def _playlist(self) -> list[str]:
        """What Studio's playlist keys and the slideshow step through, in queue order."""
        return [i.path for i in self._queue
                if self._playlist_only is None or i.path in self._playlist_only]

    def _enter_studio(self, force=False):
        """Going to the Studio tab loads a shader from the queue:
        - one row selected: that row, with the whole queue as the playlist;
        - several selected: the first of them, with only those as the playlist;
        - none selected: the first row, with the whole queue as the playlist;
        - an empty queue: nothing (Studio keeps what it has).
        If the queue and its selection haven't changed since Studio was last
        entered, it keeps the shader it's on (so Shift+Tab can peek at the queue
        mid-playlist); force (double-click) always loads."""
        # The queue list, now hidden, kept the keyboard focus: give it to the
        # window, so the playlist keys work (EditorPanel.key).
        self.focus_set()
        selected = self._selected_items()
        entry = (tuple(i.path for i in self._queue), tuple(i.path for i in selected))
        unchanged, self._studio_entry = entry == self._studio_entry, entry
        if unchanged and not force:
            return
        self._playlist_only = {i.path for i in selected} if len(selected) > 1 else None
        if not self._queue:
            self.editor._update_queue_label()
            return
        path = (selected or self._queue)[0].path
        if force or path != self.editor.shader_path:
            self._load_file_path(path)
        self.editor._update_queue_label()

    def _select_all_queue(self, event):
        if self.tabs.get() != "Queue" or isinstance(event.widget, (tk.Text, tk.Entry, ttk.Entry)):
            return None
        self.tree.selection_set(self.tree.get_children())
        self.tree.focus_set()       # so Delete / Esc act on the selection next
        return "break"

    def _on_queue_click(self, event):
        # Clicking empty space below the rows clears the selection (back to whole-queue mode).
        if self.tree.identify_region(event.x, event.y) == "nothing":
            self.tree.selection_set(())

    def _on_queue_right_click(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        if iid not in self.tree.selection():
            self.tree.selection_set(iid)
        busy = "disabled" if self._building else "normal"
        self._queue_menu.entryconfigure("Build Selected", state=busy)
        self._queue_menu.entryconfigure("Export Selected to ISF",
                                        state=self.btn_export_isf_queue.cget("state"))
        self._queue_menu.tk_popup(event.x_root, event.y_root)

    def _update_queue_buttons(self):
        """Label Build / Export for what they will act on: the selection, or the whole queue."""
        n = len(self.tree.selection())
        if not self._building:
            self.btn_build_queue.configure(
                state="normal", fg_color=T.BUTTON, hover_color=T.BUTTON_HOVER,
                text=f"▶  Build FFGL ({n})" if n else "▶  Build FFGL")
        self.btn_export_isf_queue.configure(
            text=f"Export ISF ({n})" if n else "Export ISF")
        self.btn_reset_queue.configure(
            text=f"⟲ Reset ({n})" if n else "⟲ Reset")
        if not self._measuring:
            self.btn_measure_gpu.configure(
                text=f"Analyze ({n})" if n else "Analyze")

    def _add_queue_row(self, item: QueueItem):
        """Add one row to the queue list."""
        self._next_iid += 1
        item.iid = f"q{self._next_iid}"
        self._items_by_iid[item.iid] = item
        self.tree.insert("", "end", iid=item.iid, tags=("pending",),
                         values=(len(self._queue), item.fname, item.fmt, _size_text(item.size), "",
                                 f"{STATUS_PENDING[0]}  Pending"))

    def _number_queue_rows(self):
        """The # column: each row's place, with ▶ on the shader playing in the
        Studio tab and ▷ on the cued one (as Whorld's playlist marks them)."""
        playing, cued = self.editor._marks or (None, None)
        for n, item in enumerate(self._queue, 1):
            mark = "▶ " if item.path == playing else "▷ " if item.path == cued else ""
            text = f"{mark}{n}"
            if self.tree.set(item.iid, "num") != text:
                self.tree.set(item.iid, "num", text)
        self._refresh_perform_list()

    def _set_item_status(self, item: QueueItem, status: str, text: str = ""):
        icon_char = {"building": STATUS_BUILDING, "done": STATUS_DONE,
                     "error": STATUS_ERROR}.get(status, STATUS_PENDING)[0]
        label = text or status.capitalize()

        def _update():
            if item.iid and self.tree.exists(item.iid):
                self.tree.item(item.iid, tags=(status,))
                self.tree.set(item.iid, "status", f"{icon_char}  {label}")
        self.after(0, _update)

    # -----------------------------------------------------------------------
    # GPU load (Analyze): each shader's GPU time per frame at 1920x1080 with
    # its saved settings, as in the Studio tab (validate.benchmark).
    # -----------------------------------------------------------------------
    def _start_measure_gpu(self):
        if self._measuring:
            self._measuring.set()
            self.btn_measure_gpu.configure(text="Stopping…")
            return
        items = self._selected_items() or list(self._queue)
        if not items:
            self.log("Nothing to measure: the queue is empty.")
            return
        self._measuring = stop = threading.Event()
        self.btn_measure_gpu.configure(text="Stop Analysis", fg_color=T.RED, hover_color=T.RED_HOVER)
        self.log(f"Measuring the GPU load of {len(items)} shader(s) at 1920×1080…")
        for item in items:
            if item.iid and self.tree.exists(item.iid):
                self.tree.set(item.iid, "gpu", "…")
        threading.Thread(target=self._measure_gpu_thread,
                         args=(items, EXTRACT_PARAMS, stop), daemon=True).start()

    def _measure_gpu_thread(self, items, extract_params, stop):
        from glim import validate as V
        done = []
        for item in items:
            if stop.is_set():
                break
            if item.iid not in self._items_by_iid:      # removed meanwhile
                continue
            self.after(0, lambda it=item: self._set_item_gpu(it, "measuring…"))
            try:
                code = open(item.path, encoding="utf-8", errors="replace").read()
                name = ffsettings.load(item.path).get("plugin_name") or item.name
                res = pipeline.convert_ffgl(code, name=name, path=item.path,
                                            extract_params=extract_params)
                if not (res.ok and res.validated):
                    self.after(0, lambda it=item: self._set_item_gpu(it, "doesn't compile"))
                    continue
                key = gpu_cache_key(res)
                r = self._gpu_cache.get(key) or V.benchmark(res.ir, res.ffgl_glsl, seconds=0.6,
                                                           cancel=stop.is_set)
                if r is None:                           # stopped
                    break
                self._gpu_cache[key] = r
                item.gpu_ms = r["ms"]
                done.append(item)
                self.after(0, lambda it=item: self._set_item_gpu(it))
            except Exception as e:
                self.after(0, lambda it=item, e=e: self._set_item_gpu(it, "error"))
                self._gui_log(f"[{item.fname}] GPU measurement failed: {e}")
        self.after(0, lambda: self._measure_gpu_done(items, done, stop))

    def _set_item_gpu(self, item, text=None):
        if not (item.iid and self.tree.exists(item.iid)):
            return
        if text is None:
            from glim import validate as V
            load = V.load_text(item.gpu_ms)[0].replace(" of 60 fps", "")
            ms = f"{item.gpu_ms:.1f}" if item.gpu_ms >= 1 else f"{item.gpu_ms:.2f}"
            text = f"{load}  ·  {ms} ms" +("  ⚠" if item.gpu_ms > V.FRAME_60_MS else "")
        self.tree.set(item.iid, "gpu", text)

    def _measure_gpu_done(self, items, done, stop):
        self._measuring = None
        self.btn_measure_gpu.configure(fg_color=T.BUTTON, hover_color=T.BUTTON_HOVER)
        self._update_queue_buttons()
        for item in items:                              # not reached (stopped): as before
            if item.iid and self.tree.exists(item.iid) \
                    and self.tree.set(item.iid, "gpu") in ("…", "measuring…"):
                if item.gpu_ms is None:
                    self.tree.set(item.iid, "gpu", "")
                else:
                    self._set_item_gpu(item)
        msg = f"Measured {len(done)} shader(s)" + (" (stopped)" if stop.is_set() else "")
        if done:
            from glim import validate as V
            heavy = max(done, key=lambda i: i.gpu_ms)
            over = sum(i.gpu_ms > V.FRAME_60_MS for i in done)
            msg += (f". Heaviest: {heavy.fname} ({V.load_text(heavy.gpu_ms)[0]}, "
                    f"{heavy.gpu_ms:.1f} ms/frame). {over} can't hold 60 fps at 1080p on this GPU.")
            if self._sort[0] == "gpu":
                self._sort_queue("gpu", keep=True)
        self.log(msg)

    def _sort_queue(self, col, keep=False):
        """Sort the queue by a column (Filename, Type, Size, GPU); again reverses.
        Unmeasured shaders sort last by GPU. The new order is the queue's order
        (builds, the playlist keys)."""
        last, desc = self._sort
        if not keep:
            desc = (not desc) if last == col else (col in ("size", "gpu"))   # largest / heaviest first
        self._sort = (col, desc)
        if col == "gpu":
            measured = sorted((i for i in self._queue if i.gpu_ms is not None),
                              key=lambda i: i.gpu_ms, reverse=desc)
            self._queue = measured + [i for i in self._queue if i.gpu_ms is None]
        else:
            key = {"file": lambda i: i.fname.lower(),
                   "type": lambda i: (i.fmt, i.fname.lower()),
                   "size": lambda i: (i.size, i.fname.lower())}[col]
            self._queue.sort(key=key, reverse=desc)
        for n, item in enumerate(self._queue, 1):
            self.tree.move(item.iid, "", n - 1)
        self._number_queue_rows()
        arrow = " ▼" if desc else " ▲"
        for c, text in (("file", "Filename"), ("type", "Type"), ("size", "Size"), ("gpu", "GPU @1080p")):
            self.tree.heading(c, text=text + (arrow if c == col else ""))

    # -----------------------------------------------------------------------
    # Batch build
    # -----------------------------------------------------------------------
    def _start_build_queue(self):
        if self._building:
            self._cancel_event.set()
            self.btn_build_queue.configure(state="disabled", text="Cancelling…")
            self._gui_log("── Cancel requested... ──")
            return
            
        selected = set(self.tree.selection())
        if selected:        # selected rows are (re)built whatever their status
            pending = [i for i in self._queue if i.iid in selected and i.status != "building"]
        else:
            pending = [i for i in self._queue if i.status in ("pending", "error")]
        if not pending:
            self.log("Nothing to build (all items are done or queue is empty).")
            return
        output_dir = self._ask_folder("build", "Choose a folder for the plugins")
        if not output_dir:
            return
        if selected:
            self.log(f"Building {len(pending)} selected item(s)…")
        self.log(f"Plugins go to {output_dir}")

        self._building = True
        self._cancel_event.clear()
        self.btn_build_queue.configure(text="Cancel Build", fg_color=T.RED, hover_color=T.RED_HOVER)
        t = threading.Thread(target=self._build_queue_thread,
                             args=(pending, output_dir, EXTRACT_PARAMS), daemon=True)
        t.start()

    def _build_queue_thread(self, items: list[QueueItem], output_dir: str, extract_params: bool):
        suffix = "-p" if extract_params else ""

        ok = err = 0
        was_cancelled = False
        visible_names = set()

        for item in items:
            if self._cancel_event.is_set():
                was_cancelled = True
                break
            if item.iid not in self._items_by_iid:     # removed from the queue after the build started
                continue

            item.status = "building"
            self._set_item_status(item, "building", "Building…")
            self._gui_log(f"[{item.fname}] Starting…")

            try:
                code = open(item.path, encoding="utf-8", errors="replace").read()
                wanted = ffsettings.load(item.path).get("plugin_name") or item.name + suffix
                name = build_ffgl.unique_plugin_name(wanted, visible_names)
                status, text = self._convert_and_build(code, name, item.path, output_dir,
                                                       extract_params=extract_params)
                if status == "cancelled":
                    item.status = "pending"
                    self._set_item_status(item, "pending", "Pending")
                    self._gui_log(f"[{item.fname}] Cancelled.")
                    was_cancelled = True
                    break
                item.status = status
                self._set_item_status(item, status, text)
                if status == "done":
                    ok += 1
                else:
                    err += 1
            except Exception as exc:
                self._gui_log(f"  EXCEPTION: {exc}")
                item.status = "error"
                self._set_item_status(item, "error", "Exception")
                err += 1

        if was_cancelled:
            self._gui_log(f"── Batch cancelled: {ok} succeeded, {err} failed ──")
        else:
            self._gui_log(f"── Batch complete: {ok} succeeded, {err} failed ──")
            
        self._building = False
        self.after(0, self._update_queue_buttons)

    # -----------------------------------------------------------------------
    # Single-file tab methods (unchanged from original)
    # -----------------------------------------------------------------------
    def _convert_and_build(self, code, name, path, output_dir, settings=None, extract_params=False):
        """Shared by queue and single-file builds. Returns (status, label).
        settings=None uses the shader's saved .glim.json. Runs on worker
        threads, so callers pass extract_params (EXTRACT_PARAMS)."""
        log = self._gui_log
        try:
            res = pipeline.convert_ffgl(code, name=name, path=path, settings=settings,
                                        extract_params=extract_params)
        except ffconvert.ConvertError as e:
            log(f"  ERROR: {e}")
            return "error", "Not a shader"
        for w in res.ir.warnings:
            log(f"  WARN: {w}")
        if res.demoted:
            log(f"  Kept as constants (would not compile as sliders): {', '.join(res.demoted)}")
        if not res.ok:
            log("  Shader does not compile:")
            for ln, msg in res.errors[:8]:
                log(f"    line {ln}: {msg}")
            return "error", "Shader error"
        if not res.validated:
            log(f"  Note: shader not GPU-validated {res.log}")
        try:
            dst = build_ffgl.build(res.ir, res.ffgl_glsl, name, out_dir=output_dir,
                                   log=lambda m: log("  " + m), cancel_event=self._cancel_event)
        except build_ffgl.BuildError as e:
            if str(e) == "cancelled":
                return "cancelled", ""
            log(f"  Build failed: {e}")
            return "error", "Build failed"
        log(f"[{name}] ✓ {res.ir.kind}, {len(res.ir.params)} params → {dst}")
        return "done", os.path.basename(dst)

    def _analyze_single(self):
        """Analyze (or Ctrl+Enter): process the code if it changed since it was last
        processed, or nothing is loaded yet, then measure its GPU load."""
        code = self.textbox_code.get("1.0", "end-1c")
        if code != self._processed_code or self.editor.res is None:
            if not self.analyze_code():
                return
        self.editor.measure_gpu()

    def analyze_code(self, keep_time=False, res=None):
        """Convert the code box and load it into the editor. True if it loaded."""
        code = self.textbox_code.get("1.0", "end-1c")
        if not keep_time:
            self.log("Processing shader code...")
        if not self.entry_plugin_name.get().strip():
            self.entry_plugin_name.delete(0, "end")
            self.entry_plugin_name.insert(0, "GLimPlugin")

        try:
            if res is None:
                res = pipeline.convert_ffgl(code, name=self.entry_plugin_name.get().strip(),
                                            path=self._source_path, settings=self.settings,
                                            extract_params=EXTRACT_PARAMS)
        except ffconvert.ConvertError as e:
            self.log(f"ERROR: {e}")
            return
        ir = res.ir
        if not keep_time:
            self.log(f"Detected: {ir.dialect} {ir.kind}"
                     + (f", {len(ir.programs)} passes" if len(ir.programs) > 1 else ""))
            for w in ir.warnings:
                self.log(f"WARNING: {w}")
        if res.demoted:
            self.log(f"Kept as constants (would not compile as sliders): {', '.join(res.demoted)}")
        if not res.ok:
            self.log("Shader does not compile:")
            for ln, msg in res.errors[:8]:
                self.log(f"  line {ln}: {msg}")
        elif res.validated and not keep_time:
            promoted = [p for p in ir.params if p.origin in ("const", "define")]
            self.log(f"✓ Compiles on this GPU. {len(ir.params)} parameter(s)"
                     + (f", {len(promoted)} from constants." if promoted else "."))
        self.editor.load(res, self.settings, self._source_path, keep_time=keep_time)
        self._processed_code = code
        return True

    def _build_single(self):
        output_dir = self._ask_folder("build", "Choose a folder for the plugin")
        if not output_dir:
            return
        self.log(f"Starting build… (to {output_dir})")
        self.btn_build_single.configure(state="disabled")
        code = self.textbox_code.get("1.0", "end-1c")
        name = self.entry_plugin_name.get().strip() or "GLimPlugin"
        path = self._source_path
        self._remember_plugin_name(name)
        if path:
            ffsettings.save(path, self.settings)     # queue builds of this file use the same settings
        settings = dict(self.settings)
        extract = EXTRACT_PARAMS

        def run():
            try:
                self._cancel_event.clear()
                self._convert_and_build(code, name, path, output_dir, settings, extract)
            except Exception as exc:
                self._gui_log(f"EXCEPTION: {exc}")
            finally:
                self.after(0, lambda: self.btn_build_single.configure(state="normal"))

        threading.Thread(target=run, daemon=True).start()

    def open_file(self):
        path = ctk.filedialog.askopenfilename(
            filetypes=[("Shader Source", "*.fs *.txt *.glsl"), ("All Files", "*.*")])
        if path:
            self._load_file_path(path)

    def save_file(self):
        """Save the code in the Studio editor as a .txt or .fs file."""
        code = self.textbox_code.get("1.0", "end-1c")
        types = [("Text", "*.txt"), ("ISF Shader", "*.fs")]
        ext = ".txt"
        if self._source_path:
            ext = os.path.splitext(self._source_path)[1].lower()
            if ext == ".fs":
                types.reverse()
            elif ext != ".txt":
                ext = ".txt"
        path = ctk.filedialog.asksaveasfilename(
            title="Save Shader Code",
            initialdir=self._start_dir("save"),
            initialfile=(Path(self._source_path).stem if self._source_path else self._source_stem) + ext,
            defaultextension=ext,
            filetypes=types + [("All Files", "*.*")])
        if not path:
            return
        ffprefs.set_folder("save", os.path.dirname(path))
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(code)
            self.log(f"✓ Saved {path}")
        except OSError as exc:
            self.log(f"ERROR: Save failed: {exc}")

    def _start_dir(self, kind):
        """Where a dialog choosing where to write `kind` ("build", "isf" or
        "save") opens: the folder chosen for it last time (kept in prefs.json),
        else Resolume's Extra Effects folder for plugins, the loaded shader's
        folder for saved code, else Documents > GLim > Exports (glim/folders.py),
        or Documents."""
        d = ffprefs.folder(kind)
        if d:
            return d
        docs = ffpaths.documents_dir()
        if kind == "build":
            resolume = os.path.join(docs, "Resolume Arena", "Extra Effects")
            if os.path.isdir(resolume):
                return resolume
        if kind == "save" and self._source_path:
            return os.path.dirname(self._source_path)
        exports = fffolders.folder(fffolders.EXPORTS)
        return exports if os.path.isdir(exports) else docs

    def _ask_folder(self, kind, title):
        """Ask for the folder to write `kind` into and remember it for next
        time. None if cancelled."""
        d = ctk.filedialog.askdirectory(title=title, initialdir=self._start_dir(kind))
        if not d:
            return None
        ffprefs.set_folder(kind, d)
        return d

    def _remember_plugin_name(self, name):
        if self._source_path and name != Path(self._source_path).stem:
            self.settings["plugin_name"] = name
        else:
            self.settings.pop("plugin_name", None)

    def _convert_for_preview(self, path):
        """Convert a queue file (with its saved settings) for the playlist keys in Studio."""
        code = open(path, encoding="utf-8", errors="replace").read()
        name = ffsettings.load(path).get("plugin_name") or Path(path).stem
        return pipeline.convert_ffgl(code, name=name, path=path,
                                     extract_params=EXTRACT_PARAMS)

    def _load_file_path(self, path: str, res=None):
        """Helper to load a file into the Studio editor and analyze it.
        res: an existing conversion of the file (with its saved settings) to reuse."""
        try:
            code = open(path, encoding="utf-8").read()
            self.textbox_code.delete("1.0", "end")
            self.textbox_code.insert("1.0", code)
            
            self.settings = ffsettings.load(path)
            self.entry_plugin_name.delete(0, "end")
            self.entry_plugin_name.insert(0, self.settings.get("plugin_name") or Path(path).stem)

            self._source_stem = Path(path).stem
            self._source_path = path
            if self.settings:
                self.log(f"Loaded saved settings: {ffsettings.existing_path(path)}")
            plugin_ext = ".bundle" if sys.platform == "darwin" else ".dll"
            self.log(f"Loaded: {Path(path).name} (will export as {self.entry_plugin_name.get()}{plugin_ext})")
            self.analyze_code(res=res)
        except Exception as e:
            self.log(f"Error reading file: {e}")


    # -----------------------------------------------------------------------
    # ISF Export
    # -----------------------------------------------------------------------
    def _isf_export(self, code, name, path, out_dir, settings=None, extract_params=None):
        """Write <name>.fs (plus texture files) into out_dir. Returns (fs_path, note).
        Worker threads pass extract_params; None means EXTRACT_PARAMS."""
        if extract_params is None:
            extract_params = EXTRACT_PARAMS
        res = pipeline.convert_ffgl(code, name=name, path=path, settings=settings,
                                    extract_params=extract_params)
        if res.ir.dialect == "isf":
            dst = os.path.join(out_dir, name + ".fs")
            with open(dst, "w", encoding="utf-8") as f:
                f.write(emit_isf.apply_settings_to_isf(code, res.ir))
            vs = os.path.splitext(path)[0] + ".vs" if path else ""
            if vs and os.path.isfile(vs):
                import shutil
                shutil.copy2(vs, os.path.join(out_dir, name + ".vs"))
            return dst, "ISF source: header updated with your settings"
        if not res.ok:
            raise RuntimeError("shader does not compile: " +
                               "; ".join(f"line {l}: {m}" for l, m in res.errors[:3]))
        res.ir.name = name
        return emit_isf.write(res.ir, out_dir), f"{len(res.ir.params)} inputs"

    def _export_isf_single(self):
        code = self.textbox_code.get("1.0", "end-1c").strip()
        if not code or code == "// Paste your shader code here...":
            self.log("ERROR: No code to export.")
            return

        name = self.entry_plugin_name.get().strip() or "ExportedISF"
        suffix = "-p" if EXTRACT_PARAMS else ""
        save_path = ctk.filedialog.asksaveasfilename(
            title="Export ISF Shader",
            initialdir=self._start_dir("isf"),
            initialfile=f"{name}{suffix}.fs",
            defaultextension=".fs",
            filetypes=[("ISF Shader", "*.fs"), ("All Files", "*.*")])
        if not save_path:
            return
        ffprefs.set_folder("isf", os.path.dirname(save_path))
        try:
            dst, note = self._isf_export(code, Path(save_path).stem, self._source_path,
                                         os.path.dirname(save_path), settings=self.settings)
            self.log(f"✓ Exported ISF to {dst} ({note})")
        except Exception as exc:
            self.log(f"ERROR: Export failed: {exc}")

    def _start_export_isf_queue(self):
        selected = set(self.tree.selection())
        items = [i for i in self._queue if i.status in ("pending", "done", "error")
                 and (not selected or i.iid in selected)]
        if not items:
            self.log("Nothing to export.")
            return
        out_dir = self._ask_folder("isf", "Choose a folder for the ISF files")
        if not out_dir:
            return

        self.log(f"Exporting {len(items)} items to ISF in {out_dir}…")
        extract = EXTRACT_PARAMS
        suffix = "-p" if extract else ""
        self.btn_export_isf_queue.configure(state="disabled")

        def run():          # off the UI thread, so long exports don't freeze the window
            ok = 0
            for item in items:
                try:
                    code = open(item.path, encoding="utf-8", errors="replace").read()
                    _, note = self._isf_export(code, item.name + suffix, item.path, out_dir,
                                               extract_params=extract)
                    self._gui_log(f"  [{item.fname}] ✓ {note}")
                    ok += 1
                except Exception as exc:
                    self._gui_log(f"  [{item.fname}] Export failed: {exc}")
            self._gui_log(f"✓ ISF Export complete: {ok}/{len(items)} successful.")
            self.after(0, lambda: self.btn_export_isf_queue.configure(state="normal"))

        threading.Thread(target=run, daemon=True).start()

def _selftest(shader, out_dir):
    """Headless check of a (packaged) build: convert, GPU-validate and build one
    shader, then start and stop each way of sending to other apps (the packaged
    libraries load) and fetch the releases list as the update check does. Writes selftest.log into out_dir.
    Usage: GLim.exe --selftest <shader> <out_dir>"""
    import traceback
    from glim import validate as V
    os.makedirs(out_dir, exist_ok=True)
    lines = [f"GLim {__version__}"]
    try:
        code = open(shader, encoding="utf-8", errors="replace").read()
        res = pipeline.convert_ffgl(code, name=Path(shader).stem, path=shader)
        lines.append(f"ok={res.ok} validated={res.validated} kind={res.ir.kind} params={len(res.ir.params)} {res.log}")
        dst = build_ffgl.build(res.ir, res.ffgl_glsl, Path(shader).stem, out_dir=out_dir, log=lines.append)
        lines.append(f"built {dst}")
    except Exception:
        lines.append(traceback.format_exc())
    for kind, make in ((V.SENDER_KIND, V.FrameSender),):
        if not kind:
            continue
        try:
            with V.gpu():
                make().close()
            lines.append(f"sender {kind}: ok")
        except Exception as e:
            lines.append(f"sender {kind}: {e}")
    try:                                # OSC remote control: the library loads, a port opens
        from pythonosc import dispatcher, osc_server
        osc_server.BlockingOSCUDPServer(("127.0.0.1", 0), dispatcher.Dispatcher()).server_close()
        lines.append("osc: ok")
    except Exception as e:
        lines.append(f"osc: {e}")
    try:                                # MIDI: the system's MIDI answers (midi_io, through ctypes)
        import midi_io
        ins = midi_io.Inputs(lambda *msg: None)
        if ins.error:
            raise RuntimeError(ins.error)
        lines.append(f"midi: ok ({len(ins.names())} inputs)")
        ins.close()
    except Exception as e:
        lines.append(f"midi: {e}")
    try:                                # audio: PortAudio loads (bundled), the analysis works on a tone;
        import numpy as np              # no stream is opened, so macOS doesn't ask for the microphone
        import sounddevice as sd
        from audio_input import Analyzer, AudioInput
        a = Analyzer(48000)
        tone = (0.3 * np.sin(2 * np.pi * 100 * np.arange(48000) / 48000)).astype(np.float32)
        a.feed(tone)                    # a second of it: ~90 hops, and the beat tracker's steps
        if not a.sources["bass"] > 0.5:
            raise RuntimeError(f"analysis: bass {a.sources['bass']:.2f}")
        import app_audio                # sound from apps: the calls load (no tap made: no permission asked)
        taps = f", sound from apps: {len(app_audio.apps())} apps" if app_audio.available() else ""
        lines.append(f"audio: ok ({sd.get_portaudio_version()[1].split(',')[0]}, "
                     f"{len(AudioInput.devices())} inputs{taps})")
    except Exception as e:
        lines.append(f"audio: {e}")
    try:                                # Ableton Link: the library loads and keeps a session (not on the network)
        import link
        session = link.Link(123.0)
        tempo = session.captureSessionState().tempo()
        if abs(tempo - 123.0) > 1e-6:
            raise RuntimeError(f"tempo {tempo}")
        lines.append("link: ok")
    except Exception as e:
        lines.append(f"link: {e}")
    try:                                # NoTap: the client library is there and reads its own messages (not on the network)
        import notap
        address, args = notap.decode(notap.encode("/notap/bands", 0.25, 0.5))[0][:2]
        if address != "/notap/bands" or list(args) != [0.25, 0.5]:
            raise RuntimeError(f"{address} {args}")
        lines.append("notap: ok")
    except Exception as e:
        lines.append(f"notap: {e}")
    try:                                # update check: GitHub answers over HTTPS (bundled certificates)
        releases = ffupdates.fetch()
        lines.append(f"updates: ok ({len(releases)} releases, newest {max(r.version for r in releases)})"
                     if releases else "updates: ok (no releases)")
    except Exception as e:
        lines.append(f"updates: {e}")
    with open(os.path.join(out_dir, "selftest.log"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "--selftest":
        _selftest(sys.argv[2], sys.argv[3])
        sys.exit(0)
    if sys.platform == "win32":
        # Own taskbar entry and icon, also when run from source (not Python's).
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("GLim.GLim")
        except Exception:
            pass
        # Per-monitor DPI aware before Tk starts, as CustomTkinter does for a CTk
        # window (ours is TkinterDnD's, so it doesn't). Otherwise GLFW makes the
        # process aware at its first context, after Tk has measured the menu bar
        # and fonts unscaled: on a 125% screen the menu bar came out short, its
        # names cut off, and the text small.
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass
    error_log.start()
    sys.excepthook = lambda t, e, tb: error_log.error("startup", t, e, tb)
    app = GLimApp()
    app.mainloop()
