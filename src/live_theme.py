"""A new theme on screen while GLim runs, as Whorld changes theme at once.

Tk and CustomTkinter widgets are given colours when they're made, with
nothing tying them to the theme. theme.reload() gives {old colour: new colour}
for every role that changed, each role's colour its own (theme._distinct), so
restyle() can swap colours wherever they are: Tk options, canvas items, text
and list tags, ttk styles, CustomTkinter's colour attributes (then a redraw),
and colours kept in Python, in the modules that use the theme and on the
widgets (CustomTkinter's among them, for its next draw). Each place is swapped once, so a new colour that happens to equal
another role's old one is never swapped again.

What's made from colours rather than holding them (the Blackout eye, MIDI
Learn's blends) redraws itself through a widget's _retheme(), called last."""
import sys
import time
import tkinter as tk
from tkinter import ttk

import theme as T

# Tk options that hold a colour
TK_OPTIONS = ("background", "foreground", "activebackground", "activeforeground",
              "disabledforeground", "highlightbackground", "highlightcolor",
              "insertbackground", "selectbackground", "selectforeground",
              "inactiveselectbackground", "troughcolor", "selectcolor",
              "readonlybackground", "disabledbackground")
ITEM_OPTIONS = ("fill", "outline", "activefill", "activeoutline", "disabledfill",
                "disabledoutline")
TAG_OPTIONS = ("foreground", "background", "selectbackground", "selectforeground")
LIST_ITEM_OPTIONS = ("background", "foreground", "selectbackground", "selectforeground")
MAX_SEQUENCE = 16               # longer lists and tuples aren't colours (audio rows, paths)


def swap(value, mapping, depth=0):
    """value with its colours swapped: a colour, or a short tuple, list or dict of them."""
    if isinstance(value, str):
        return mapping.get(value.lower(), value) if value.startswith("#") else value
    if depth > 2:
        return value
    if isinstance(value, (tuple, list)) and len(value) <= MAX_SEQUENCE:
        new = [swap(v, mapping, depth + 1) for v in value]
        if any(a is not b for a, b in zip(new, value)):
            return type(value)(new) if isinstance(value, list) else tuple(new)
        return value
    if isinstance(value, dict) and len(value) <= MAX_SEQUENCE:
        for k, v in list(value.items()):
            n = swap(v, mapping, depth + 1)
            if n is not v:
                value[k] = n
    return value


def _swap_attributes(obj, mapping):
    """The colours an object keeps in its attributes (CustomTkinter's _fg_color, a
    button's colours to go back to, ...)."""
    d = getattr(obj, "__dict__", None)
    if not d:
        return
    for k, v in list(d.items()):
        if isinstance(v, (str, tuple, list, dict)):
            n = swap(v, mapping)
            if n is not v:
                d[k] = n


def _swap_tk_options(w, mapping):
    try:
        keys = tk.Misc.keys(w)
    except (tk.TclError, AttributeError, TypeError):
        return
    changes = {}
    for opt in TK_OPTIONS:
        if opt in keys:
            try:
                v = str(tk.Misc.cget(w, opt))
            except tk.TclError:
                continue
            n = mapping.get(v.lower())
            if n:
                changes[opt] = n
    if changes:
        try:
            tk.Misc.configure(w, **changes)
        except tk.TclError:
            pass


def _swap_canvas(cv, mapping):
    for item in cv.find_all():
        try:
            opts = cv.itemconfigure(item)
        except tk.TclError:
            continue
        changes = {}
        for opt in ITEM_OPTIONS:
            if opt in opts:
                n = mapping.get(str(opts[opt][-1]).lower())
                if n:
                    changes[opt] = n
        if changes:
            cv.itemconfigure(item, **changes)


def _swap_text_tags(text, mapping):
    for tag in text.tag_names():
        for opt in TAG_OPTIONS:
            try:
                n = mapping.get(str(text.tag_cget(tag, opt)).lower())
            except tk.TclError:
                continue
            if n:
                text.tag_configure(tag, **{opt: n})


def _swap_tree_tags(tree, mapping):
    try:
        tags = tree.tk.splitlist(tree.tk.call(tree._w, "tag", "names"))
    except tk.TclError:
        return
    for tag in tags:
        for opt in ("foreground", "background"):
            try:
                n = mapping.get(str(tree.tag_configure(tag, opt)).lower())
            except tk.TclError:
                continue
            if n:
                tree.tag_configure(tag, **{opt: n})


def _swap_list_items(lb, mapping):
    for i in range(lb.size()):
        for opt in LIST_ITEM_OPTIONS:
            try:
                n = mapping.get(str(lb.itemcget(i, opt)).lower())
            except tk.TclError:
                continue
            if n:
                lb.itemconfigure(i, **{opt: n})


def _swap_styles(root, names, mapping):
    style = ttk.Style(root)
    for name in names:
        try:
            conf = style.configure(name) or {}
        except tk.TclError:
            continue
        changes = {k: mapping[str(v).lower()] for k, v in conf.items()
                   if str(v).lower() in mapping}
        if changes:
            style.configure(name, **changes)
        try:
            maps = style.map(name) or {}
        except tk.TclError:
            continue
        for opt, specs in maps.items():
            new = []
            moved = False
            for spec in specs:
                *states, value = spec
                n = mapping.get(str(value).lower())
                moved |= bool(n)
                new.append((*states, n or value))
            if moved:
                style.map(name, **{opt: new})


def widgets(root):
    """Every widget under root, root first, parents before children."""
    out, stack = [], [root]
    while stack:
        w = stack.pop()
        out.append(w)
        try:
            # Tk's own list: CustomTkinter's frames leave their drawing canvas
            # out of winfo_children()
            stack.extend(reversed(tk.Misc.winfo_children(w)))
        except tk.TclError:
            pass
    return out


def restyle(root, mapping, styles=()):
    """Put a new theme on screen: mapping is theme.reload()'s {old: new}.
    styles: ttk style names to recolour, besides those the widgets use.
    Returns (widgets seen, seconds taken)."""
    t0 = time.perf_counter()
    if not mapping:
        return 0, 0.0
    # the modules that use the theme: their colour constants (fast_widgets'
    # copies, the status marks' colours, ...)
    for name, mod in list(sys.modules.items()):
        if mod is T or getattr(mod, "T", None) is not T:
            continue
        _swap_attributes(mod, mapping)
    every = widgets(root)
    style_names = set(styles)
    retheme = []
    for w in every:
        _swap_attributes(w, mapping)
        _swap_tk_options(w, mapping)
        if isinstance(w, tk.Canvas):
            _swap_canvas(w, mapping)
        elif isinstance(w, tk.Text):
            _swap_text_tags(w, mapping)
        elif isinstance(w, tk.Listbox):
            _swap_list_items(w, mapping)
        elif isinstance(w, ttk.Treeview):
            _swap_tree_tags(w, mapping)
        if isinstance(w, ttk.Widget):
            try:
                s = str(w.cget("style")) or w.winfo_class()
                style_names.add(s)
                if isinstance(w, ttk.Treeview):
                    style_names.add(s + ".Heading")
            except tk.TclError:
                pass
        if callable(getattr(w, "_retheme", None)):
            retheme.append(w)
    _swap_styles(root, style_names, mapping)
    # No CustomTkinter redraw: its canvases and labels were swapped like any
    # other, and its attributes for its next draw. (A CTkOptionMenu's _draw
    # runs update_idletasks: a quarter of a second, the picture stalled.)
    for w in retheme:
        try:
            w._retheme()
        except (tk.TclError, ValueError):
            pass
    return len(every), time.perf_counter() - t0
