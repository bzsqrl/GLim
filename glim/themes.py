"""sqrl themes: one look for the suite's apps (GLim, Whorld for Mac).

A theme names a colour for each *role* (ROLES): the surfaces from the window
to a button, lines, text, the accent, and the colours with a meaning. The
format is the suite's (SQRL_THEMES.md): both apps read the same files and the
same choice, kept in the suite's folder (paths.suite_dir()):

    sqrl/appearance.json    {"theme": "Night", "accent": null, "tint": null}
    sqrl/Themes/*.json      the user's own themes

so choosing a theme in one app chooses it in the other. "System" follows the
system's light or dark mode and its accent colour.

On top of the theme, the user may set
  accent  a colour of their own (its hover and pressed shades follow), and
  tint    how much colour the greys carry, 0 (neutral) to 1 (strong), in the
          accent's hue; None keeps the theme's own greys.

No Tk here: src/theme.py turns the result into GLim's widget colours."""
import colorsys
import json
import os
import re
import sys

from glim import paths

FORMAT = "sqrl-theme"
VERSION = 1
SYSTEM = "System"
DEFAULT = "Night"
# Built-in themes earlier names, as a choice saved before may still say
RENAMED = {"GLim Night": "Night", "GLim Day": "Day"}

# The roles, in the order a theme file lists them. Optional roles are
# derived from the others when a theme leaves them out (derive()).
ROLES = (
    # surfaces, from the back to the front
    "window", "inset", "panel", "row", "control", "control_hover",
    # lines
    "line", "border", "border_strong",
    # text
    "text", "text_dim", "text_muted", "text_tag", "text_log",
    # the accent: main actions, switches that are on, selection
    "accent", "accent_hover", "accent_active", "on_accent", "selection",
    # colours with a meaning
    "good", "warning", "error", "error_hover",
    "good_text", "warning_text", "error_text",
    "focus",            # the control the keys go to (a slider's knob)
    "modulation",       # Whorld's oscillators and modulation
)
REQUIRED = ("window", "inset", "panel", "row", "control", "line", "border",
            "text", "text_dim", "text_muted", "accent", "good", "warning", "error")
SURFACES = ("window", "inset", "panel", "row", "control", "control_hover",
            "line", "border", "border_strong")
GREY_TEXT = ("text", "text_dim", "text_muted", "text_tag", "text_log")

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

# ── Built-in themes ──────────────────────────────────────────────────────────

BUILT_IN = {
    "Night": {"mode": "dark", "colors": {
        "window": "#0f1217", "inset": "#12161c", "panel": "#171b22", "row": "#1c2129",
        "control": "#262d38", "control_hover": "#313a47",
        "line": "#232a35", "border": "#2c3440", "border_strong": "#3a4453",
        "text": "#e6e9ef", "text_dim": "#8b95a5", "text_muted": "#6b7585",
        "text_tag": "#7f8a9b", "text_log": "#b6c0cc",
        "accent": "#5b5bd6", "accent_hover": "#4b4bc0", "accent_active": "#7070e0",
        "on_accent": "#ffffff", "selection": "#24274a",
        "good": "#22c55e", "warning": "#f59e0b", "error": "#ef4444", "error_hover": "#dc2626",
        "good_text": "#34d399", "warning_text": "#fbbf24", "error_text": "#f87171",
        "focus": "#f59e0b", "modulation": "#2dd4bf"}},
    "Day": {"mode": "light", "colors": {
        "window": "#e4e7ee", "inset": "#f8f9fb", "panel": "#eef0f5", "row": "#ffffff",
        "control": "#dde1e9", "control_hover": "#d0d5df",
        "line": "#d3d8e1", "border": "#c3c9d4", "border_strong": "#aab2c0",
        "text": "#1a1e26", "text_dim": "#586172", "text_muted": "#8b93a1",
        "text_tag": "#6c7584", "text_log": "#363d4a",
        "accent": "#5b5bd6", "accent_hover": "#4b4bc0", "accent_active": "#4040b0",
        "on_accent": "#ffffff", "selection": "#d9daf6",
        "good": "#16a34a", "warning": "#d97706", "error": "#dc2626", "error_hover": "#b91c1c",
        "good_text": "#15803d", "warning_text": "#b45309", "error_text": "#b91c1c",
        "focus": "#d97706", "modulation": "#0d9488"}},
    "Graphite": {"mode": "dark", "colors": {
        "window": "#161618", "inset": "#1b1b1d", "panel": "#212123", "row": "#29292b",
        "control": "#343437", "control_hover": "#3f3f43",
        "line": "#2d2d30", "border": "#3a3a3d", "border_strong": "#4a4a4e",
        "text": "#ececee", "text_dim": "#9b9ba1", "text_muted": "#6e6e74",
        "text_tag": "#85858b", "text_log": "#c2c2c7",
        "accent": "#0a84ff", "accent_hover": "#0071e3", "accent_active": "#409cff",
        "on_accent": "#ffffff", "selection": "#1d3550",
        "good": "#30d158", "warning": "#ff9f0a", "error": "#ff453a", "error_hover": "#e0352b",
        "good_text": "#30d158", "warning_text": "#ffb340", "error_text": "#ff6961",
        "focus": "#ff9f0a", "modulation": "#40c8e0"}},
    "Graphite Light": {"mode": "light", "colors": {
        "window": "#e3e3e6", "inset": "#f8f8f9", "panel": "#ededef", "row": "#ffffff",
        "control": "#dcdce0", "control_hover": "#cfcfd4",
        "line": "#d1d1d6", "border": "#c2c2c8", "border_strong": "#aaaab0",
        "text": "#1d1d1f", "text_dim": "#5e5e64", "text_muted": "#8e8e93",
        "text_tag": "#727278", "text_log": "#3a3a3e",
        "accent": "#007aff", "accent_hover": "#0062cc", "accent_active": "#0056b3",
        "on_accent": "#ffffff", "selection": "#cfe3fb",
        "good": "#28a745", "warning": "#e68600", "error": "#ff3b30", "error_hover": "#d70015",
        "good_text": "#248a3d", "warning_text": "#c93400", "error_text": "#d70015",
        "focus": "#e68600", "modulation": "#30b0c7"}},
    "Midnight Blue": {"mode": "dark", "colors": {
        "window": "#0a1020", "inset": "#0c1326", "panel": "#111a30", "row": "#16213a",
        "control": "#1e2b48", "control_hover": "#283858",
        "line": "#1a2540", "border": "#24324f", "border_strong": "#33446a",
        "text": "#e4ecf8", "text_dim": "#8a9bb8", "text_muted": "#637490",
        "text_tag": "#7686a3", "text_log": "#b3c2d9",
        "accent": "#22b8e6", "accent_hover": "#1aa3cf", "accent_active": "#5ccdf0",
        "on_accent": "#04121c", "selection": "#123352",
        "good": "#2fd07a", "warning": "#f5b031", "error": "#f25c66", "error_hover": "#d9434e",
        "good_text": "#5ee39a", "warning_text": "#fcc85a", "error_text": "#ff8a92",
        "focus": "#f5b031", "modulation": "#8b7cf6"}},
    "Ember": {"mode": "dark", "colors": {
        "window": "#141110", "inset": "#181413", "panel": "#1e1917", "row": "#251f1c",
        "control": "#322a26", "control_hover": "#3d3430",
        "line": "#2a2320", "border": "#382f2b", "border_strong": "#4a3f3a",
        "text": "#f0e8e2", "text_dim": "#a8988e", "text_muted": "#7a6c63",
        "text_tag": "#918177", "text_log": "#cbbdb3",
        "accent": "#e35420", "accent_hover": "#c94517", "accent_active": "#f27a4a",
        "on_accent": "#ffffff", "selection": "#3a2219",
        "good": "#4cc46a", "warning": "#f5c542", "error": "#ef4a4a", "error_hover": "#d63636",
        "good_text": "#6fd88a", "warning_text": "#f8d36e", "error_text": "#ff7a72",
        "focus": "#f5c542", "modulation": "#3cc8b4"}},
    "Neon": {"mode": "dark", "colors": {
        "window": "#0d0814", "inset": "#110a1a", "panel": "#160e22", "row": "#1d1430",
        "control": "#291c42", "control_hover": "#352552",
        "line": "#221833", "border": "#2f2147", "border_strong": "#44306a",
        "text": "#f3eaff", "text_dim": "#a592c4", "text_muted": "#74639a",
        "text_tag": "#8d7bb0", "text_log": "#cbbde6",
        "accent": "#e81c8a", "accent_hover": "#c81676", "accent_active": "#ff4fae",
        "on_accent": "#ffffff", "selection": "#3a1440",
        "good": "#39f0a0", "warning": "#ffd23f", "error": "#ff4d6d", "error_hover": "#e03556",
        "good_text": "#6ff7bd", "warning_text": "#ffe07a", "error_text": "#ff8099",
        "focus": "#ffd23f", "modulation": "#22e5ff"}},
    "High Contrast": {"mode": "dark", "colors": {
        "window": "#000000", "inset": "#000000", "panel": "#0a0a0a", "row": "#121212",
        "control": "#1f1f1f", "control_hover": "#2e2e2e",
        "line": "#5a5a5a", "border": "#8a8a8a", "border_strong": "#5e5e5e",
        "text": "#ffffff", "text_dim": "#d6d6d6", "text_muted": "#a0a0a0",
        "text_tag": "#c4c4c4", "text_log": "#ebebeb",
        "accent": "#ffd60a", "accent_hover": "#e6c000", "accent_active": "#ffe55c",
        "on_accent": "#000000", "selection": "#3d3300",
        "good": "#3dff7a", "warning": "#ffa500", "error": "#ff4040", "error_hover": "#e62e2e",
        "good_text": "#5cff8f", "warning_text": "#ffb733", "error_text": "#ff6b6b",
        "focus": "#00e5ff", "modulation": "#b388ff"}},
}
# System: Graphite or Graphite Light by the system's mode, with its accent
SYSTEM_BASES = {"dark": "Graphite", "light": "Graphite Light"}

# A few accents to pick from (Settings > Appearance), as macOS offers
ACCENTS = (("Indigo", "#5b5bd6"), ("Blue", "#0a84ff"), ("Purple", "#a35bd6"),
           ("Pink", "#e0559a"), ("Red", "#e5484d"), ("Orange", "#f07a1a"),
           ("Yellow", "#d9a514"), ("Green", "#2fb35a"), ("Teal", "#14a8a8"),
           ("Graphite", "#8e8e93"))


# ── Colour arithmetic ────────────────────────────────────────────────────────

def _rgb(c):
    return tuple(int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v * 255))) for v in rgb)


def mix(a, b, t):
    """a moved toward b by t (0..1)."""
    return _hex(tuple(x + (y - x) * t for x, y in zip(_rgb(a), _rgb(b))))


def luminance(c):
    """Relative luminance (WCAG), 0 black to 1 white."""
    def lin(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in _rgb(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _with_hue(c, hue, saturation):
    """c's lightness, in hue at saturation (HLS)."""
    _, light, _ = colorsys.rgb_to_hls(*_rgb(c))
    return _hex(colorsys.hls_to_rgb(hue, light, saturation))


def valid_colour(c):
    return isinstance(c, str) and bool(_HEX.match(c))


# ── Themes ───────────────────────────────────────────────────────────────────

def derive(colors, mode):
    """Fill in the optional roles a theme left out, from the others."""
    c = dict(colors)
    dark = mode != "light"
    toward = "#000000"                      # hover: a little darker, as GLim's buttons
    lift = "#ffffff" if dark else "#000000" # pressed: away from the background
    c.setdefault("control_hover", mix(c["control"], c["text"], 0.08))
    c.setdefault("border_strong", mix(c["border"], c["text"], 0.12))
    c.setdefault("text_tag", mix(c["text_dim"], c["text_muted"], 0.5))
    c.setdefault("text_log", mix(c["text"], c["text_dim"], 0.45))
    c.setdefault("accent_hover", mix(c["accent"], toward, 0.15))
    c.setdefault("accent_active", mix(c["accent"], lift, 0.15))
    c.setdefault("on_accent", "#ffffff" if contrast(c["accent"], "#ffffff") >= 3.0 else "#000000")
    c.setdefault("selection", mix(c["inset"], c["accent"], 0.22 if dark else 0.18))
    c.setdefault("error_hover", mix(c["error"], toward, 0.1))
    for state in ("good", "warning", "error"):
        c.setdefault(f"{state}_text", mix(c[state], lift, 0.2) if dark else mix(c[state], "#000000", 0.2))
    c.setdefault("focus", c["warning"])
    c.setdefault("modulation", "#2dd4bf" if dark else "#0d9488")
    return c


def check(data):
    """A theme file's problems, as text (empty when it's fine)."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        return ["not a sqrl theme"]
    problems = []
    if data.get("mode") not in ("dark", "light"):
        problems.append('mode must be "dark" or "light"')
    colors = data.get("colors")
    if not isinstance(colors, dict):
        return problems + ["no colors"]
    for role in REQUIRED:
        if role not in colors:
            problems.append(f"missing {role}")
    for role, value in colors.items():
        if role in ROLES and not valid_colour(value):
            problems.append(f"{role}: {value!r} isn't a #rrggbb colour")
    return problems


def themes_dir():
    return os.path.join(paths.suite_dir(), "Themes")


def _file_name(name):
    safe = re.sub(r'[\\/:*?"<>|]', "-", name).strip() or "Theme"
    return os.path.join(themes_dir(), safe + ".json")


def user_themes():
    """{name: theme} for the valid files in the Themes folder."""
    found = {}
    d = themes_dir()
    try:
        files = sorted(f for f in os.listdir(d) if f.lower().endswith(".json"))
    except OSError:
        return found
    for f in files:
        try:
            with open(os.path.join(d, f), encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        if not check(data):
            name = str(data.get("name") or os.path.splitext(f)[0])
            if name not in BUILT_IN and name != SYSTEM:
                found[name] = data
    return found


def names():
    """Every theme to choose from: System, the built-in ones, then the user's."""
    return [SYSTEM] + list(BUILT_IN) + sorted(user_themes())


def theme(name, system_mode="dark"):
    """(mode, colours) of a theme by name; the default if there's none by that name."""
    if name == SYSTEM:
        name = SYSTEM_BASES["light" if system_mode == "light" else "dark"]
    data = BUILT_IN.get(name) or user_themes().get(name) or BUILT_IN[DEFAULT]
    return data["mode"], derive(data["colors"], data["mode"])


def resolve(name, accent=None, tint=None, system_mode="dark", system_accent=None):
    """The colour of every role: the theme, then the user's accent and tint."""
    mode, c = theme(name, system_mode)
    if name == SYSTEM and accent is None and valid_colour(system_accent):
        accent = system_accent
    if valid_colour(accent):
        base = BUILT_IN.get(name) or user_themes().get(name) or {"colors": {}}
        own = base.get("colors", {}) if name != SYSTEM else {}
        c["accent"] = accent
        for role in ("accent_hover", "accent_active", "on_accent", "selection"):
            c.pop(role, None)
        if own.get("focus") == own.get("accent"):   # a theme whose focus is its accent
            c.pop("focus", None)
        c = derive(c, mode)
    if tint is not None:
        t = min(max(float(tint), 0.0), 1.0)
        hue = colorsys.rgb_to_hls(*_rgb(c["accent"]))[0]
        for role in SURFACES:
            c[role] = _with_hue(c[role], hue, 0.45 * t)
        for role in GREY_TEXT:
            c[role] = _with_hue(c[role], hue, (0.12 if role == "text" else 0.25) * t)
        c["selection"] = mix(c["inset"], c["accent"], 0.22 if mode == "dark" else 0.18)
    return mode, c


# ── The user's choice, shared by the suite's apps ────────────────────────────

def _appearance_path():
    return os.path.join(paths.suite_dir(), "appearance.json")


def load_choice():
    """{"theme", "accent", "tint"}: the suite's choice (defaults if none yet)."""
    choice = {"theme": DEFAULT, "accent": None, "tint": None}
    try:
        with open(_appearance_path(), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            if isinstance(data.get("theme"), str):
                choice["theme"] = RENAMED.get(data["theme"], data["theme"])
            if valid_colour(data.get("accent")):
                choice["accent"] = data["accent"]
            if isinstance(data.get("tint"), (int, float)):
                choice["tint"] = min(max(float(data["tint"]), 0.0), 1.0)
    except (OSError, ValueError):
        pass
    if choice["theme"] not in names():
        choice["theme"] = DEFAULT
    return choice


def save_choice(choice):
    """Write the choice for every app of the suite (a crash mid-write keeps the old one)."""
    p = _appearance_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    data = {"theme": choice.get("theme", DEFAULT), "accent": choice.get("accent"),
            "tint": choice.get("tint")}
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, p)


def write_theme(path, name, mode, colors):
    """A theme file at path, with the roles colors has."""
    data = {"format": FORMAT, "version": VERSION, "name": name, "mode": mode,
            "colors": {role: colors[role] for role in ROLES if role in colors}}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def save_theme(name, mode, colors):
    """Keep a theme of the user's in the Themes folder; returns its path."""
    os.makedirs(themes_dir(), exist_ok=True)
    p = _file_name(name)
    write_theme(p, name, mode, colors)
    return p


def import_theme(path):
    """Copy a theme file into the Themes folder. (name, problems)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        return None, [str(e)]
    problems = check(data)
    if problems:
        return None, problems
    name = str(data.get("name") or os.path.splitext(os.path.basename(path))[0])
    while name in BUILT_IN or name == SYSTEM:
        name += " (copy)"
    save_theme(name, data["mode"], data["colors"])
    return name, []


def export_theme(name, path, system_mode="dark"):
    """Write a theme (with every role filled in) to a file of the user's choosing."""
    mode, colors = theme(name, system_mode)
    write_theme(path, SYSTEM_BASES[mode] if name == SYSTEM else name, mode, colors)


def delete_theme(name):
    if name in BUILT_IN or name == SYSTEM:
        return False
    try:
        os.remove(_file_name(name))
        return True
    except OSError:
        return False


# ── The system's mode and accent ─────────────────────────────────────────────

def system_appearance():
    """("dark" or "light", accent "#rrggbb" or None), from the operating system."""
    if sys.platform == "darwin":
        try:
            import AppKit
            # Never NSApplication.sharedApplication() here: GLim reads its theme
            # before Tk starts, and an NSApplication made first isn't Tk's own
            # subclass, so Tk 9 then aborts at launch ("-[NSApplication
            # macOSVersion]: unrecognized selector"). Once Tk's app is running
            # (NSApp), ask it; before, the user's setting (AppleInterfaceStyle is
            # "Dark" while dark, also under Auto).
            app = AppKit.NSApp()
            # once GLim gives the app the theme's look (theme._mac_appearance),
            # the app's appearance is that, not the system's: read the setting
            if app is not None and app.appearance() is None:
                name = app.effectiveAppearance().bestMatchFromAppearancesWithNames_(
                    [AppKit.NSAppearanceNameAqua, AppKit.NSAppearanceNameDarkAqua])
                mode = "dark" if name == AppKit.NSAppearanceNameDarkAqua else "light"
            else:
                style = AppKit.NSUserDefaults.standardUserDefaults().stringForKey_("AppleInterfaceStyle")
                mode = "dark" if style and str(style).lower() == "dark" else "light"
            col = AppKit.NSColor.controlAccentColor().colorUsingColorSpace_(AppKit.NSColorSpace.sRGBColorSpace())
            accent = _hex((col.redComponent(), col.greenComponent(), col.blueComponent()))
            return mode, accent
        except Exception:
            return "dark", None
    if sys.platform == "win32":
        mode, accent = "dark", None
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
                mode = "light" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "dark"
        except OSError:
            pass
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM") as k:
                v = winreg.QueryValueEx(k, "AccentColor")[0]          # 0xAABBGGRR
                accent = "#%02x%02x%02x" % (v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF)
        except OSError:
            pass
        return mode, accent
    return "dark", None


def current():
    """(mode, colours) of the suite's choice now."""
    choice = load_choice()
    sys_mode, sys_accent = system_appearance() if choice["theme"] == SYSTEM else ("dark", None)
    return resolve(choice["theme"], choice["accent"], choice["tint"], sys_mode, sys_accent)
