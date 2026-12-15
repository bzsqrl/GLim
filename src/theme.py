"""GLim's colours and fonts, in one place.

One family of dark surfaces, from the window to a button; one accent, for the
main actions and for toggles that are on; and green / amber / red only where
they mean done / busy or warning / error. apply() patches CustomTkinter's theme,
so its widgets take these colours without being told; call it once the app
window exists (fonts need it) and before any other widget is made, and again
after reload()."""
import os
import re
import sys
from tkinter import font as tkfont

import customtkinter as ctk

from glim import themes

# The colours come from the sqrl theme the user chose (glim/themes.py; the same
# for every app of the suite). reload() takes a new choice while GLim runs;
# live_theme.py then recolours what's on screen, by swapping each old colour
# for the new one of the same role. For that, every role's colour is kept
# distinct (_distinct), from the others and from the colours GLim uses on its
# own (FIXED), so a colour on screen always says which role it plays.
FIXED = {"#000000"}                  # the picture's black


def _nudge(c, used):
    """c moved by the least step that isn't in used (invisible: one level of one channel)."""
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    for step in range(1, 64):
        for dr, dg, db in ((0, 0, step), (0, 0, -step), (step, 0, 0), (-step, 0, 0),
                           (0, step, 0), (0, -step, 0)):
            v = "#%02x%02x%02x" % (min(255, max(0, r + dr)), min(255, max(0, g + dg)),
                                   min(255, max(0, b + db)))
            if v not in used:
                return v
    return c


def _distinct(colours):
    """The same colours, each role's its own (FIXED and the others' nudged away)."""
    used, out = set(FIXED), {}
    for role in themes.ROLES:
        v = colours[role].lower()
        if v in used:
            v = _nudge(v, used)
        used.add(v)
        out[role] = v
    return out


def _take(mode, colours):
    """Set the module's colour names from a theme's roles."""
    global MODE, _C, WINDOW, INSET, PANEL, ROW, BUTTON, BUTTON_HOVER, LINE, BORDER, \
        BORDER_STRONG, SELECTED, TAB_SELECTED, FG, DIM, TAG, MUTED, LOG, ACCENT, \
        ACCENT_HOVER, ACCENT_ACTIVE, ON_ACCENT, GREEN, AMBER, RED, RED_HOVER, GREEN_TEXT, \
        AMBER_TEXT, RED_TEXT, FOCUS, MODULATION
    MODE, _C = mode, _distinct(colours)
    c = _C
    # Surfaces, from the back to the front.
    WINDOW = c["window"]
    INSET = c["inset"]          # code box, parameter list, queue list, text fields
    PANEL = c["panel"]          # the editor panel and the build log
    ROW = c["row"]              # one parameter's row
    BUTTON = c["control"]       # a secondary button
    BUTTON_HOVER = c["control_hover"]
    LINE = c["line"]            # panel outlines, dividers, the GPU bar's track
    BORDER = c["border"]        # text fields, the slider track
    BORDER_STRONG = c["border_strong"]
    SELECTED = c["selection"]   # a selected queue row: the accent over INSET
    TAB_SELECTED = c["border_strong"]   # the Queue / Studio button of the tab showing

    # Text.
    FG = c["text"]
    DIM = c["text_dim"]         # secondary text, section labels
    TAG = c["text_tag"]         # a parameter's type
    MUTED = c["text_muted"]     # disabled
    LOG = c["text_log"]         # build log lines that are neither good nor bad news

    # Colour with a meaning.
    ACCENT = c["accent"]
    ACCENT_HOVER = c["accent_hover"]
    ACCENT_ACTIVE = c["accent_active"]   # a slider handle under the pointer
    ON_ACCENT = c["on_accent"]  # text and marks on the accent
    GREEN = c["good"]
    AMBER = c["warning"]
    RED = c["error"]
    RED_HOVER = c["error_hover"]
    GREEN_TEXT = c["good_text"]
    AMBER_TEXT = c["warning_text"]
    RED_TEXT = c["error_text"]
    FOCUS = c["focus"]          # the slider the keys go to
    MODULATION = c["modulation"]


_take(*themes.current())             # "dark" or "light", {role: "#rrggbb"}
_seen = None                         # what the theme was read from (source_key())


def source_key():
    """What decides the theme: the choice file and the Themes folder as they
    are on disk, and the system's look if the theme follows it. Cheap enough
    to check every second."""
    def mtime(p):
        try:
            return os.stat(p).st_mtime_ns
        except OSError:
            return None
    key = (mtime(themes._appearance_path()), mtime(themes.themes_dir()))
    if themes.load_choice()["theme"] == themes.SYSTEM:
        key += themes.system_appearance()
    return key


def reload():
    """Take the theme as chosen now. {old colour: new colour} for each role that
    changed (empty if none did); live_theme.restyle puts it on screen."""
    global _seen
    _seen = source_key()
    old = dict(_C)
    _take(*themes.current())
    return {old[role]: _C[role] for role in themes.ROLES if old[role] != _C[role]}


def changed_on_disk():
    """True when the choice, the theme files or the system's look moved since
    the last reload (another app of the suite, or System following macOS)."""
    global _seen
    key = source_key()
    if _seen is None:
        _seen = key
        return False
    return key != _seen


# Fonts: the first family installed, per platform (set by apply()).
_UI_FAMILIES = {"win32": ("Segoe UI Variable Text", "Segoe UI"),
                "darwin": (".AppleSystemUIFont", "SF Pro Text", "Helvetica Neue")}
_MONO_FAMILIES = {"win32": ("Cascadia Mono", "Consolas"),
                  "darwin": ("SF Mono", "Menlo", "Monaco")}
UI_FAMILY = "TkDefaultFont"
MONO_FAMILY = "TkFixedFont"


def ui(size=13, weight="normal"):
    """A UI font (size in pixels, as CustomTkinter takes it)."""
    return (UI_FAMILY, size, weight)


def mono(size=13):
    return (MONO_FAMILY, size)


def section(parent, text, **kw):
    """A section's heading (Preview, Parameters, Log), as Whorld's panel titles:
    as written, semibold, in the text colour."""
    return ctk.CTkLabel(parent, text=text, font=ui(13, "bold"), text_color=FG, **kw)


_LOG_ERROR = re.compile(r"\b(ERROR|EXCEPTION)\b|failed|does not compile|unavailable|✗")
_LOG_WARN = re.compile(r"\bWARN(ING)?\b|\bNote:")


def log_tag(text):
    """The build log's colour for a line: "ok", "warn", "error" or None."""
    if _LOG_ERROR.search(text):
        return "error"
    if _LOG_WARN.search(text):
        return "warn"
    return "ok" if "✓" in text else None


def _pick(root, candidates, fallback):
    families = set(tkfont.families(root))
    for f in candidates.get(sys.platform, ()):
        if f in families or f.startswith("."):      # macOS's system font isn't listed
            return f
    return tkfont.nametofont(fallback, root=root).cget("family")


def _both(c):
    return [c, c]                   # CustomTkinter's (light, dark) pair: the theme's, either mode


def apply(root):
    global UI_FAMILY, MONO_FAMILY
    ctk.set_appearance_mode("Light" if MODE == "light" else "Dark")
    _mac_appearance()
    UI_FAMILY = _pick(root, _UI_FAMILIES, "TkDefaultFont")
    MONO_FAMILY = _pick(root, _MONO_FAMILIES, "TkFixedFont")
    t = ctk.ThemeManager.theme
    t["CTkFont"].update(family=UI_FAMILY, size=13)
    for key in ("CTk", "CTkToplevel"):
        t[key]["fg_color"] = _both(WINDOW)
    t["CTkFrame"].update(fg_color=_both(PANEL), top_fg_color=_both(ROW), border_color=_both(LINE))
    t["CTkButton"].update(fg_color=_both(BUTTON), hover_color=_both(BUTTON_HOVER),
                          border_color=_both(BORDER_STRONG), text_color=_both(FG),
                          text_color_disabled=_both(MUTED))
    t["CTkLabel"]["text_color"] = _both(FG)
    t["CTkEntry"].update(fg_color=_both(INSET), border_color=_both(BORDER), border_width=1,
                         text_color=_both(FG), placeholder_text_color=_both(MUTED))
    t["CTkOptionMenu"].update(fg_color=_both(BUTTON), button_color=_both(BUTTON),
                              button_hover_color=_both(BUTTON_HOVER), text_color=_both(FG),
                              text_color_disabled=_both(MUTED))
    t["CTkCheckBox"].update(fg_color=_both(ACCENT), hover_color=_both(ACCENT_HOVER),
                            border_color=_both(BORDER_STRONG), text_color=_both(FG))
    t["CTkScrollbar"].update(button_color=_both(BUTTON), button_hover_color=_both(BUTTON_HOVER))
    t["CTkSegmentedButton"].update(fg_color=_both(PANEL), selected_color=_both(BUTTON),
                                   selected_hover_color=_both(BUTTON_HOVER),
                                   unselected_color=_both(PANEL), unselected_hover_color=_both(ROW),
                                   text_color=_both(FG), text_color_disabled=_both(MUTED))
    t["CTkTextbox"].update(fg_color=_both(INSET), border_color=_both(LINE), text_color=_both(FG),
                           scrollbar_button_color=_both(BUTTON),
                           scrollbar_button_hover_color=_both(BUTTON_HOVER))
    t["DropdownMenu"].update(fg_color=_both(BUTTON), hover_color=_both(ACCENT), text_color=_both(FG))


def _mac_appearance():
    """macOS: title bars, menus and dialogs light or dark with the theme, not the system."""
    if sys.platform != "darwin":
        return
    try:
        import AppKit
        name = AppKit.NSAppearanceNameAqua if MODE == "light" else AppKit.NSAppearanceNameDarkAqua
        AppKit.NSApp.setAppearance_(AppKit.NSAppearance.appearanceNamed_(name))
    except Exception:
        pass                        # cosmetic: never block startup


def colour_title_bar(window):
    """Windows: a dark title bar in the window's colour (Windows 11; Windows 10
    gets the plain dark one). CustomTkinter only darkens its own CTk windows,
    and GLim's window is TkinterDnD's when drag and drop is available."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute

        def put(attr, value):
            v = ctypes.c_int(value)
            dwm(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))

        put(20, 0 if MODE == "light" else 1)           # DWMWA_USE_IMMERSIVE_DARK_MODE
        r, g, b = (int(WINDOW[i:i + 2], 16) for i in (1, 3, 5))
        put(35, r | g << 8 | b << 16)                    # DWMWA_CAPTION_COLOR (COLORREF)
        r, g, b = (int(FG[i:i + 2], 16) for i in (1, 3, 5))
        put(36, r | g << 8 | b << 16)                    # DWMWA_TEXT_COLOR
    except Exception:
        pass                        # cosmetic: never block startup
