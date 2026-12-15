"""MIDI Learn mode on screen, as Whorld's (midi_remote.py has the logic): every
control MIDI can map is tinted in the accent colour, the picked one more
strongly, and each shows its MIDI inputs in a small accent box. A click on one
picks it without working it (a parameter row with several values, a colour or a
point, picks the next of them at each click); the next MIDI input maps it.

The editor registers what can be learned: buttons and labels (register), the
parameter rows (register_row, rebuilt with each shader) and the queue lists
(register_tree). Clicks are caught by a bind tag put first on each widget and
its children while learning, so the control's own bindings never see them."""

import tkinter as tk

import theme as T

TAG = "GLimLearn"
LIGHT, STRONG = 0.16, 0.42      # how much accent tints a learnable control, the picked one


def blend(colour, under, amount, widget):
    """colour over under, amount 0..1 of it (Tk colours of any form)."""
    try:
        a = widget.winfo_rgb(colour)
        b = widget.winfo_rgb(under)
    except tk.TclError:
        return colour
    return "#%02x%02x%02x" % tuple(int((x * amount + y * (1 - amount)) / 257) for x, y in zip(a, b))


def _ctk_colour(widget, key):
    """A CustomTkinter colour option as one Tk colour (light / dark pairs resolved)."""
    c = widget.cget(key)
    if isinstance(c, (tuple, list)):
        import customtkinter as ctk
        c = c[1] if ctk.get_appearance_mode() == "Dark" else c[0]
    return T.PANEL if c in (None, "transparent") else c


class LearnView:
    def __init__(self, root):
        self.root = root
        self.remote = None                  # midi_remote.MidiRemote, set by the app
        self._widgets = {}                  # widget -> target
        self._rows = {}                     # row frame -> [targets]
        self._trees = {}                    # Treeview -> item -> target or None
        self._saved = {}                    # widget -> its colours before learning
        self._row_parts = {}                # row -> what in it took the row's colour
        self._badges = {}                   # widget -> badge label
        self._tagged = set()
        self._job = None
        root.bind_class(TAG, "<Button-1>", self._click)
        for seq in ("<ButtonRelease-1>", "<B1-Motion>", "<Double-Button-1>", "<Button-2>", "<Button-3>"):
            root.bind_class(TAG, seq, lambda e: "break")

    @property
    def active(self):
        return bool(self.remote and self.remote.learning)

    # ── What can be learned ──────────────────────────────────────────────────

    def register(self, widget, target):
        self._widgets[widget] = target

    def register_row(self, row, targets):
        if targets:
            self._rows[row] = list(targets)
            if self.active:
                self.refresh()

    def clear_rows(self):
        for row in list(self._rows):
            self._forget(row)
        self._rows.clear()

    def register_tree(self, tree, target_of):
        self._trees[tree] = target_of

    # ── Showing it ───────────────────────────────────────────────────────────

    def refresh(self):
        """Tint, badges and click catching as learn mode and the mappings are now."""
        if not self.active:
            self.clear()
            return
        picked = self.remote.picked
        for w, target in list(self._widgets.items()):
            self._show(w, [target], picked)
        for row, targets in list(self._rows.items()):
            self._show(row, targets, picked)
        for tree in self._trees:
            self._tint_tree(tree, picked)
        if not self._job:                   # the queue lists change under us: keep them tinted
            self._job = self.root.after(500, self._again)

    def clear(self):
        """No tints, badges or click catching (learn mode off, or a new theme
        coming: the tints are blends of the accent, put back after it)."""
        for w in list(self._saved) + list(self._badges) + list(self._tagged):
            self._forget(w)
        for tree in self._trees:
            self._untint_tree(tree)
        if self._job:
            self.root.after_cancel(self._job)
            self._job = None

    def _again(self):
        self._job = None
        if self.active:
            self.refresh()

    def _show(self, w, targets, picked):
        try:
            if not w.winfo_exists():
                raise tk.TclError
        except tk.TclError:
            self._widgets.pop(w, None)
            self._rows.pop(w, None)
            return
        self._catch(w)
        self._tint(w, STRONG if picked in targets else LIGHT, picked in targets)
        maps = [m for t in targets for m in self.remote.mappings_for(t)]
        from midi_remote import input_text
        text = " ".join(dict.fromkeys(input_text(m) for m in maps))
        badge = self._badges.get(w)
        if not text:
            if badge:
                badge.destroy()
                del self._badges[w]
            return
        in_row = w in self._rows
        if badge is None:
            # A row's: inside it (it scrolls with the list), left of the value. A
            # button's: on the window, just above the button (the bar is too
            # tight to hold it), so nothing is clipped or covered.
            badge = tk.Label(w if in_row else w.winfo_toplevel(), bg=T.ACCENT, fg=T.ON_ACCENT,
                             font=T.ui(10, "bold"), padx=3, pady=0, bd=0)
            self._badges[w] = badge
        if badge.cget("text") != text:
            badge.configure(text=text)
        if in_row:
            badge.place(x=self._badge_x(w), rely=0.5, anchor="e")
        else:
            badge.place(in_=w, relx=0.5, y=-2, anchor="s")
        badge.lift()

    @staticmethod
    def _badge_x(row):
        """Where a row's badge ends: left of its value (the rightmost control in
        the row's right half), else at the row's end."""
        width, left = row.winfo_width(), row.winfo_rootx()
        right = width - 4
        stack = list(row.winfo_children())
        while stack:
            kid = stack.pop()
            if isinstance(kid, tk.Label) and kid.cget("bg") == T.ACCENT:
                continue                    # the badge itself
            x = kid.winfo_rootx() - left
            if width / 2 < x < right + 4:
                right = x - 4
            stack.extend(kid.winfo_children())
        return right

    def _catch(self, w):
        """Our bind tag first on w and everything in it, so clicks pick."""
        stack = [w]
        while stack:
            x = stack.pop()
            tags = x.bindtags()
            if TAG not in tags:
                x.bindtags((TAG,) + tags)
            self._tagged.add(x)
            stack.extend(x.winfo_children())

    def _tint(self, w, amount, picked):
        import customtkinter as ctk
        if isinstance(w, ctk.CTkButton):
            if w not in self._saved:
                self._saved[w] = {"border_width": w.cget("border_width"), "border_color": w.cget("border_color")}
            under = _ctk_colour(w, "fg_color")
            w.configure(border_width=2, border_color=T.ACCENT if picked else blend(T.ACCENT, under, 0.55, w))
        elif isinstance(w, ctk.CTkLabel):
            if w not in self._saved:
                self._saved[w] = {"fg_color": w.cget("fg_color"), "corner_radius": w.cget("corner_radius")}
            under = _ctk_colour(w.master, "fg_color") if hasattr(w.master, "_fg_color") else T.PANEL
            w.configure(fg_color=blend(T.ACCENT, under, amount, w), corner_radius=4)
        else:
            # A row: it and what's in it on the row's colour (name, frames, slider)
            if w not in self._saved:
                base = w.cget("bg")
                self._saved[w] = {"bg": base}
                self._row_parts[w] = parts = []
                stack = list(w.winfo_children())
                while stack:
                    x = stack.pop()
                    try:
                        if x.cget("bg") == base:
                            parts.append(x)
                    except (tk.TclError, ValueError):   # CustomTkinter widgets have no bg
                        continue
                    stack.extend(x.winfo_children())
            colour = blend(T.ACCENT, self._saved[w]["bg"], amount, w)
            for x in [w] + self._row_parts.get(w, []):
                try:
                    x.configure(bg=colour)
                except (tk.TclError, ValueError):
                    pass

    def _forget(self, w):
        badge = self._badges.pop(w, None)
        if badge:
            try:
                badge.destroy()
            except tk.TclError:
                pass
        saved = self._saved.pop(w, None)
        for x in [w] + self._row_parts.pop(w, []):
            try:
                if saved and x.winfo_exists():
                    x.configure(**saved)
            except (tk.TclError, ValueError):
                pass
        stack = [w]
        while stack:
            x = stack.pop()
            self._tagged.discard(x)
            try:
                x.bindtags(tuple(t for t in x.bindtags() if t != TAG))
                stack.extend(x.winfo_children())
            except tk.TclError:
                pass

    def _tint_tree(self, tree, picked):
        if tree not in self._tagged:
            self._tagged.add(tree)
            tree.bindtags((TAG,) + tuple(t for t in tree.bindtags() if t != TAG))
        bg = tree.tag_configure("glim_learn", "background") or None
        if not bg:
            base = T.INSET
            tree.tag_configure("glim_learn", background=blend(T.ACCENT, base, LIGHT, tree))
            tree.tag_configure("glim_learn_picked", background=blend(T.ACCENT, base, STRONG, tree))
        target_of = self._trees[tree]
        for item in tree.get_children():
            t = target_of(item)
            tags = [x for x in tree.item(item, "tags") if not x.startswith("glim_learn")]
            if t:
                tags.append("glim_learn_picked" if t == picked else "glim_learn")
            tree.item(item, tags=tags)

    def _untint_tree(self, tree):
        try:
            for item in tree.get_children():
                tags = [x for x in tree.item(item, "tags") if not x.startswith("glim_learn")]
                tree.item(item, tags=tags)
            tree.bindtags(tuple(t for t in tree.bindtags() if t != TAG))
        except tk.TclError:
            pass
        self._tagged.discard(tree)

    # ── Clicks ───────────────────────────────────────────────────────────────

    def _click(self, e):
        if not self.active:
            return None
        w = e.widget
        if w in self._trees:
            item = w.identify_row(e.y)
            target = self._trees[w](item) if item else None
            if target:
                self.remote.pick(target)
            return "break"
        while isinstance(w, tk.Misc):
            if w in self._widgets:
                self.remote.pick(self._widgets[w])
                return "break"
            if w in self._rows:
                targets = self._rows[w]
                picked = self.remote.picked
                i = (targets.index(picked) + 1) % len(targets) if picked in targets else 0
                self.remote.pick(targets[i])
                return "break"
            w = w.master
        return "break"
