"""Fixes for CustomTkinter (6.0.0) behaviour. Call apply() once at startup.

CTkButton runs its command on mouse release only if its _mouse_inside flag is
set, but that flag is unreliable, so clicks were silently ignored:
- each click clears it (_on_leave, for the click animation) until 100 ms later,
  so the second of two quick clicks did nothing;
- it's only set by an <Enter> event, so when the pointer is already over the
  button without having entered it (a window over it just closed or opened,
  e.g. fullscreen / the output window, or focus came back to GLim), clicks did
  nothing until the mouse left the button and came back.
The fix asks where the pointer is at release instead: inside the button runs the
command (dragging off a button before letting go still cancels, as before).
The CTkSegmentedButton tabs are CTkButtons too.

CTkScrollableFrame (the Studio tab's parameter list) was written for Tk 8.6.
On macOS, Tk 9 sends a mouse-wheel delta of ±120 per notch, which it scrolled
as 120 lines (straight to the end), and sends trackpad scrolling as
<TouchpadScroll>, which it doesn't bind, so two-finger scrolling did nothing.
The fix scrolls a few lines per notch, and the trackpad by the pixels it moved.

CTkScrollbar redraws itself at every set() (the scrolled list telling it its
size) and then forces a whole layout pass (update_idletasks), during which the
list tells it again: while a new shader's sliders were laid out, that froze the
picture for 120-290 ms at every shader switch. The fix redraws once when Tk is
next idle, whatever the number of set() calls, without the forced layout pass."""
import sys
import tkinter

import customtkinter as ctk


def _pointer_over(widget, event):
    try:
        x, y = event.x_root, event.y_root
        wx, wy = widget.winfo_rootx(), widget.winfo_rooty()
        return wx <= x < wx + widget.winfo_width() and wy <= y < wy + widget.winfo_height()
    except (AttributeError, tkinter.TclError):
        return True


def _on_release(self, event=None):
    if self._state == tkinter.DISABLED:
        return
    if event is not None and not _pointer_over(self, event):
        return
    # Click animation as in CTk: normal colour now, hover colour again 100 ms later.
    self._on_leave()
    self._click_animation_running = True
    self.after(100, self._click_animation)
    self._mouse_inside = True           # the pointer is over it, whatever <Enter> said
    if self._command is not None:
        self._command()


def _tk9_mac(widget):
    return sys.platform == "darwin" and int(float(widget.tk.call("info", "tclversion"))) >= 9


_ScrollableFrame = ctk.CTkScrollableFrame
_frame_init = _ScrollableFrame.__init__
_frame_wheel = _ScrollableFrame._mouse_wheel_all


def _scrollable_init(self, *args, **kwargs):
    _frame_init(self, *args, **kwargs)
    if _tk9_mac(self):
        self.bind_all("<TouchpadScroll>", self._touchpad_scroll_all, add=True)


def _mouse_wheel_all(self, event):
    if _tk9_mac(self):
        # 3 scroll units (about 20 px) per notch of 120; a fast spin sends more
        event.delta = int(event.delta / 40) or (1 if event.delta > 0 else -1)
    _frame_wheel(self, event)


def _touchpad_scroll_all(self, event):
    try:
        if not self.winfo_exists() or not self._check_if_valid_scroll(event.widget):
            return
    except (AttributeError, tkinter.TclError):
        return
    canvas = self._parent_canvas
    top, bottom = canvas.yview()
    if (top, bottom) == (0.0, 1.0):
        return
    _, delta_y = (int(v) for v in self.tk.splitlist(self.tk.call("tk::PreciseScrollDeltas", event.delta)))
    region = canvas.cget("scrollregion").split()
    height = float(region[3]) - float(region[1]) if len(region) == 4 else 0
    if delta_y and height > 0:
        # yview fractions are of the whole scroll region: convert pixels by its height
        canvas.yview_moveto(top - delta_y / height)


_Scrollbar = ctk.CTkScrollbar
_scrollbar_init = _Scrollbar.__init__
_scrollbar_draw = _Scrollbar._draw


def _scrollbar_init_fixed(self, *args, **kwargs):
    self._draw_job = None
    _scrollbar_init(self, *args, **kwargs)
    # _draw ends with the canvas's update_idletasks: a layout pass for the whole app
    self._canvas.update_idletasks = lambda: None


def _scrollbar_set(self, start_value, end_value):
    start, end = float(start_value), float(end_value)
    if (start, end) == (self._start_value, self._end_value):
        return
    self._start_value, self._end_value = start, end
    if getattr(self, "_draw_job", None) is None:
        self._draw_job = self.after_idle(_scrollbar_draw_later, self)


def _scrollbar_draw_later(self):
    self._draw_job = None
    try:
        if self.winfo_exists():
            _scrollbar_draw(self, no_color_updates=True)
    except tkinter.TclError:
        pass


def apply():
    ctk.CTkButton._on_release = _on_release
    _ScrollableFrame.__init__ = _scrollable_init
    _ScrollableFrame._mouse_wheel_all = _mouse_wheel_all
    _ScrollableFrame._touchpad_scroll_all = _touchpad_scroll_all
    _Scrollbar.__init__ = _scrollbar_init_fixed
    _Scrollbar.set = _scrollbar_set
