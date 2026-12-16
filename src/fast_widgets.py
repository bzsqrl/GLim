"""Lightweight Tk/ttk widgets in GLim's colours (theme.py).

Every CustomTkinter widget is a canvas that draws its own rounded shapes, so
building many is slow: a 13-slider parameter list took about half a second,
and the parameter editor is rebuilt on every shader switch (the queue
slideshow, ↓ / ↑). These native widgets take a fraction of that. They look
flatter (square corners) but behave the same."""
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import customtkinter as ctk

import swipe
import theme as T

BG = T.INSET            # the scrollable parameter list
ROW = T.ROW             # one parameter's row
FG = T.FG
DIM = T.DIM
MUTED = T.MUTED
KIND = T.TAG
ENTRY_BG = T.INSET
BORDER = T.BORDER
ACCENT = T.ACCENT
ACCENT_HOVER = T.ACCENT_HOVER
BUTTON = T.BUTTON
BUTTON_HOVER = T.BUTTON_HOVER
FOCUS = T.FOCUS         # a slider with keyboard focus (← / → step it)
TROUGH = T.BORDER
DISABLED = T.LINE

_font = None
_mono = None            # the value boxes: digits that don't shift as a value changes
_scaling = 1.0


def setup(widget):
    """Fonts and ttk styles, once (after the app window exists)."""
    global _font, _mono, _scaling
    if _font is not None:
        return
    try:
        _scaling = ctk.ScalingTracker.get_widget_scaling(widget)
    except Exception:
        _scaling = 1.0
    family = ctk.ThemeManager.theme["CTkFont"]["family"]
    if family not in tkfont.families(widget):
        family = tkfont.nametofont("TkDefaultFont", root=widget).cget("family")
    _font = tkfont.Font(root=widget, family=family, size=-round(13 * _scaling))   # px, like CTk
    _mono = tkfont.Font(root=widget, family=T.MONO_FAMILY, size=-round(12 * _scaling))
    st = ttk.Style(widget)
    if st.theme_use() != "clam":        # the native themes ignore colours
        st.theme_use("clam")
    st.configure("GLim.Horizontal.TScale", troughcolor=TROUGH, background=ACCENT, bordercolor=ROW,
                 lightcolor=ACCENT, darkcolor=ACCENT, gripcount=0, sliderlength=px(14),
                 sliderthickness=px(14), troughrelief="flat")
    st.map("GLim.Horizontal.TScale",
           background=[("disabled", DISABLED), ("focus", FOCUS), ("active", T.ACCENT_ACTIVE)],
           lightcolor=[("disabled", DISABLED), ("focus", FOCUS), ("active", T.ACCENT_ACTIVE)],
           darkcolor=[("disabled", DISABLED), ("focus", FOCUS), ("active", T.ACCENT_ACTIVE)])
    st.configure("GLim.TCheckbutton", background=ROW, foreground=FG, font=_font, focuscolor=ROW,
                 indicatorbackground=ENTRY_BG, indicatorforeground=T.ON_ACCENT, indicatormargin=px(2),
                 upperbordercolor=BORDER, lowerbordercolor=BORDER)
    st.map("GLim.TCheckbutton", background=[("active", ROW)],
           indicatorbackground=[("selected", ACCENT), ("pressed", ACCENT_HOVER)])


def px(n):
    return max(1, round(n * _scaling))


def font():
    return _font


def mono():
    return _mono


# Colours default to None and are read when the widget is made, never as
# default arguments: those are fixed at import, so a widget made after a theme
# change (the parameter rows, rebuilt on every shader or view switch) would
# take the old theme's colours. live_theme updates the names above.
def frame(parent, bg=None, **kw):
    return tk.Frame(parent, **{"bg": ROW if bg is None else bg, "highlightthickness": 0, "bd": 0, **kw})


def label(parent, text="", fg=None, bg=None, **kw):
    return tk.Label(parent, **{"text": text, "fg": FG if fg is None else fg, "bg": ROW if bg is None else bg,
                               "font": _font, "bd": 0, **kw})


def entry(parent, chars):
    return tk.Entry(parent, width=chars, bg=ENTRY_BG, fg=FG, insertbackground=FG, font=_font,
                    relief="flat", bd=px(2), highlightthickness=1, highlightbackground=BORDER,
                    highlightcolor=ACCENT, selectbackground=ACCENT, selectforeground=T.ON_ACCENT,
                    disabledbackground=ROW, disabledforeground=MUTED)



def keys(mac):
    """A shortcut as this platform writes it: "⇧⌘P" on macOS, "Ctrl+Shift+P"
    elsewhere (tips name the menu item's key, as Whorld's do)."""
    if sys.platform == "darwin":
        return mac
    mods, i = [], 0
    names = {"⌃": "Ctrl", "⌘": "Ctrl", "⇧": "Shift", "⌥": "Alt"}
    while i < len(mac) and mac[i] in names:
        if names[mac[i]] not in mods:
            mods.append(names[mac[i]])
        i += 1
    order = [m for m in ("Ctrl", "Shift", "Alt") if m in mods]
    return "+".join(order + [mac[i:]])


class Tip:
    """A hover tip, as Whorld's: shown after a moment with the pointer still
    over the widget, gone when it leaves or clicks. `text` may be a function,
    for a tip that follows the widget's state. Tip.shown turns them all off
    (View > Show Tips on Hover)."""
    DELAY_MS = 700
    shown = True
    _open = None                    # the tip showing now, if any

    def __init__(self, widget, text):
        self.widget, self.text = widget, text
        self._job = None
        for w in self._parts(widget):
            w.bind("<Enter>", self._enter, add="+")
            w.bind("<Leave>", self._leave, add="+")
            w.bind("<ButtonPress>", self._hide, add="+")

    @staticmethod
    def _parts(widget):
        """A CustomTkinter widget is a frame round a canvas and a label: the
        pointer is over one of those, not the frame."""
        parts = [widget]
        for name in ("_canvas", "_text_label", "_image_label", "_entry"):
            p = getattr(widget, name, None)
            if p is not None:
                parts.append(p)
        return parts

    def _enter(self, event):
        if self._job is None and Tip.shown:
            self._job = self.widget.after(self.DELAY_MS, self._show)

    def _leave(self, event):
        # Leaving one part for another of the same widget isn't leaving it
        x, y = self.widget.winfo_pointerxy()
        over = self.widget.winfo_containing(x, y)
        if over is not None and any(over is p for p in self._parts(self.widget)):
            return
        self._hide()

    def _hide(self, event=None):
        if self._job is not None:
            self.widget.after_cancel(self._job)
            self._job = None
        if Tip._open is not None and Tip._open[0] is self:
            Tip._open[1].destroy()
            Tip._open = None

    def _show(self):
        self._job = None
        text = self.text() if callable(self.text) else self.text
        if not text or not Tip.shown or not self.widget.winfo_viewable():
            return
        if Tip._open is not None:
            Tip._open[1].destroy()
        win = tk.Toplevel(self.widget)
        win.withdraw()
        win.overrideredirect(True)
        if sys.platform == "darwin":
            try:                            # a help tag: no focus, no window shadow of its own
                win.tk.call("::tk::unsupported::MacWindowStyle", "style", win._w, "help", "none")
            except tk.TclError:
                pass
        tk.Label(win, text=text, justify="left", wraplength=px(320), font=_font,
                 bg=T.PANEL, fg=T.FG, bd=0, padx=px(8), pady=px(5),
                 highlightthickness=1, highlightbackground=T.BORDER_STRONG).pack()
        win.update_idletasks()
        x, y = self.widget.winfo_pointerxy()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        x = min(max(0, x + px(10)), sw - w - 4)
        y = y + px(20) if y + px(20) + h < sh else y - h - px(10)
        win.geometry(f"+{x}+{y}")
        win.deiconify()
        win.lift()
        Tip._open = (self, win)
        self.widget.after(500, self._watch)

    def _watch(self):
        """Gone once the pointer has left the widget, even with no <Leave>
        (the view changed, or the widget was hidden under the pointer)."""
        if Tip._open is None or Tip._open[0] is not self:
            return
        try:
            x, y = self.widget.winfo_pointerxy()
            over = self.widget.winfo_containing(x, y)
        except tk.TclError:
            over = None
        if over is None or not self.widget.winfo_viewable() or \
                not any(over is p for p in self._parts(self.widget)):
            self._hide()
        else:
            self.widget.after(500, self._watch)


def tip(widget, text):
    """Give widget a hover tip; returns the widget."""
    Tip(widget, text)
    return widget

class Scale(tk.Canvas):
    """A slider drawn as Whorld's (a round knob, and the track filled up to it in
    the accent colour; from 0 when the range spans 0), with ttk.Scale's calls
    (get, set, configure(from_, to, length), cget, state, instate) so the rows
    use it as one. set() doesn't call the command; a click on the track jumps
    there and can be dragged on; a drag on the knob keeps it under the pointer.
    On macOS a sideways two-finger swipe moves it (swipe.py). With the keyboard
    focus (a click; then ← / → step it) the knob turns amber. A canvas, not a
    CustomTkinter widget: a parameter list builds quickly."""

    def __init__(self, parent, lo, hi, command=None):
        self._command = command
        self._lo, self._hi, self._value = float(lo), float(hi), float(lo)
        self._disabled = self._hover = self._focus = False
        self._grab = None           # a drag: the pointer's distance from the knob's centre
        self._r = px(7)             # the knob's radius
        super().__init__(parent, height=2 * self._r + px(4), width=px(120), bg=parent.cget("bg"),
                         highlightthickness=0, bd=0, takefocus=1)
        self._track = self.create_line(0, 0, 0, 0, width=px(4), capstyle="round", fill=TROUGH)
        self._fill = self.create_line(0, 0, 0, 0, width=px(4), capstyle="round", fill=ACCENT)
        self._knob = self.create_oval(0, 0, 0, 0, width=0, fill=FG)
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Enter>", lambda e: self._set_flag("_hover", True))
        self.bind("<Leave>", lambda e: self._set_flag("_hover", False))
        self.bind("<FocusIn>", lambda e: self._set_flag("_focus", True))
        self.bind("<FocusOut>", lambda e: self._set_flag("_focus", False))
        swipe.attach(self, "horizontal", self.swipe_step)

    # ── ttk.Scale's calls ──
    def get(self, x=None, y=None):
        """The value; with x (and y, ignored), the value at that point."""
        return self._value if x is None else self._at(x)

    def set(self, value):
        self._value = self._clamp(float(value))
        self._draw()

    def configure(self, cnf=None, **kw):
        if "from_" in kw:
            self._lo = float(kw.pop("from_"))
        if "to" in kw:
            self._hi = float(kw.pop("to"))
        if "length" in kw:
            kw["width"] = kw.pop("length")
        if kw or cnf:
            super().configure(cnf, **kw)
        self._value = self._clamp(self._value)
        self._draw()
    config = configure

    def cget(self, key):
        return {"from": self._lo, "to": self._hi}.get(key) if key in ("from", "to") else super().cget(key)

    def state(self, spec):
        for s in spec:
            if s.lstrip("!") == "disabled":
                self._disabled = not s.startswith("!")
                self.configure(takefocus=0 if self._disabled else 1)

    def instate(self, spec):
        return all((s.startswith("!")) != self._disabled for s in spec if s.lstrip("!") == "disabled")

    def swipe_step(self, steps, factor=1.0):
        """Move by `steps` steps of 1% of the range (times factor), within it,
        calling the command as a drag does. Also for the value readout's swipes."""
        if self._disabled:
            return
        lo, hi = sorted((self._lo, self._hi))
        self._move_to(min(max(self._value + steps * factor * (hi - lo) / 100.0, lo), hi))

    # ── inside ──
    def _clamp(self, v):
        lo, hi = sorted((self._lo, self._hi))
        return min(max(v, lo), hi)

    def _ends(self):
        r = self._r + 1
        return r, max(r, self.winfo_width() - r)

    def _x(self, v):
        x0, x1 = self._ends()
        span = self._hi - self._lo
        return x0 if not span else x0 + (v - self._lo) / span * (x1 - x0)

    def _at(self, x):
        x0, x1 = self._ends()
        f = 0.0 if x1 <= x0 else min(max((x - x0) / (x1 - x0), 0.0), 1.0)
        return self._lo + f * (self._hi - self._lo)

    def _move_to(self, v):
        v = self._clamp(v)
        if v != self._value:
            self._value = v
            self._draw()
            if self._command:
                self._command(v)

    def _set_flag(self, name, on):
        setattr(self, name, on)
        self._draw()

    def _draw(self):
        x0, x1 = self._ends()
        cy, r = self.winfo_height() / 2, self._r
        lo, hi = sorted((self._lo, self._hi))
        start = 0.0 if lo < 0.0 < hi else self._lo       # a range around 0 fills from 0
        x, xs = self._x(self._value), self._x(start)
        self.coords(self._track, x0, cy, x1, cy)
        self.coords(self._fill, min(x, xs), cy, max(x, xs), cy)
        self.coords(self._knob, x - r, cy - r, x + r, cy + r)
        if self._disabled:
            fill, knob = DISABLED, MUTED
        else:
            fill = ACCENT
            knob = FOCUS if self._focus else (T.ACCENT_ACTIVE if self._hover or self._grab is not None else FG)
        # a zero-length round line still draws a dot: hide the fill at its start
        self.itemconfigure(self._fill, fill=fill, state="hidden" if abs(x - xs) < 1 else "normal")
        self.itemconfigure(self._knob, fill=knob)

    def _press(self, e):
        if self._disabled:
            return
        x = self._x(self._value)
        if abs(e.x - x) <= self._r + px(2):
            self._grab = e.x - x            # on the knob: drag it from where it was taken
        else:
            self._grab = 0.0                # on the track: jump there, then drag on
            self._move_to(self._at(e.x))
        self._draw()

    def _drag(self, e):
        if self._grab is not None and not self._disabled:
            self._move_to(self._at(e.x - self._grab))

    def _release(self, _e):
        self._grab = None
        self._draw()


def scale(parent, lo, hi, command=None):
    return Scale(parent, lo, hi, command)


def check(parent, variable, command=None, text=""):
    return ttk.Checkbutton(parent, text=text, variable=variable, command=command,
                           style="GLim.TCheckbutton", takefocus=False)


class Button(tk.Label):
    """A flat button (tk.Button ignores colours on macOS)."""

    def __init__(self, parent, text, command, width=None, enabled=True, bg=None, hover=None):
        bg = BUTTON if bg is None else bg           # read now (see frame)
        hover = BUTTON_HOVER if hover is None else hover
        super().__init__(parent, text=text, fg=FG, bg=bg, font=_font, padx=px(10), pady=px(2),
                         cursor="hand2", width=width or 0)
        self._bg, self._hover, self._command, self._enabled = bg, hover, command, True
        self.bind("<Enter>", lambda e: self._enabled and tk.Label.configure(self, bg=self._hover))
        self.bind("<Leave>", lambda e: tk.Label.configure(self, bg=self._bg if self._enabled else DISABLED))
        self.bind("<Button-1>", lambda e: self._enabled and self._command and self._command())
        if not enabled:
            self.set_enabled(False)

    def set_colour(self, bg, hover=None):
        self._bg, self._hover = bg, hover or bg
        tk.Label.configure(self, bg=bg)

    def set_enabled(self, on):
        self._enabled = on
        tk.Label.configure(self, bg=self._bg if on else DISABLED, fg=FG if on else MUTED,
                           cursor="hand2" if on else "")


class Menu(Button):
    """A drop-down choice (in place of CTkOptionMenu): click for a menu of values."""

    def __init__(self, parent, values, command=None, width=None, enabled=True):
        super().__init__(parent, "", self._popup, width=width, enabled=enabled)
        self.configure(anchor="w")
        self._values, self._on_pick, self._value = list(values), command, ""

    def set(self, value):
        self._value = value
        self.configure(text=f"{value}  ▾")

    def get(self):
        return self._value

    def _popup(self):
        m = tk.Menu(self, tearoff=False, bg=BUTTON, fg=FG, activebackground=ACCENT,
                    activeforeground=T.ON_ACCENT, font=_font, bd=0)
        for v in self._values:
            m.add_command(label=v, command=lambda v=v: self._pick(v))
        try:
            m.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height())
        finally:
            m.grab_release()

    def _pick(self, v):
        self.set(v)
        if self._on_pick:
            self._on_pick(v)
