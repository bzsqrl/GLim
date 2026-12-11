"""Two-finger trackpad swipes on sliders and number readouts (macOS, Tk 9),
as in Whorld for Mac: with the pointer over a slider, a sideways swipe moves
it; over a parameter's value readout, a swipe up or down does. ⌘ makes it
finest (a tenth), ⌥ fine (a third), ⇧ coarse (three times).

A swipe belongs to the control under the pointer when it begins, and only if
it goes along that control's axis; any other swipe scrolls the parameter
list as before (ctk_fixes), even when scrolling brings a control under the
pointer. The value doesn't coast after the fingers lift. One step is 1% of
the slider's range, every POINTS_PER_STEP / SENSE points of scrolling: a plain
swipe of 320 points covers the whole range, as in Whorld (its swipeBase 0.125,
halved for sliders and number boxes).

Tk 9 passes a swipe on as <TouchpadScroll> with whole-point deltas only: not
where a swipe begins, the coasting after it (momentum), natural scrolling or
the exact travel. An AppKit monitor sees each scroll event first and keeps
those in a queue, which the Tk handler matches by the deltas Tk reports.
Without AppKit (or on another system), a pause starts a new swipe and Tk's
own deltas and modifier keys are used. The mouse wheel keeps scrolling the
list: nearly every row is a slider, so a wheel that moved them would leave
the list hard to scroll.
"""
import collections
import sys
import time

POINTS_PER_STEP = 0.2       # scaled travel per step (1% of the range)
SENSE = 0.125 * 0.5         # Whorld's trackpad sensitivity on sliders and number boxes
GAP = 0.3                   # without AppKit: a pause this long starts a new swipe
FINEST, FINE, COARSE = 0.1, 1 / 3, 3.0

_root = None
_monitor = None             # the AppKit monitor, kept alive
_events = collections.deque(maxlen=64)   # (tk dx, tk dy, gesture, momentum, inverted, dx, dy, factor)
_gesture = 0                # counts swipes the monitor saw begin
_natural = True             # scrolling direction, without AppKit

# the swipe being handled
_current = None             # gesture id
_candidate = None           # widget under the pointer as it began
_owner = None               # widget it adjusts, once its direction is known
_decided = False            # its direction is known (owner or scroll)
_travel = 0.0
_last = 0.0                 # time of the last event, without AppKit


def available(widget):
    return sys.platform == "darwin" and int(float(widget.tk.call("info", "tclversion"))) >= 9


def install(root):
    """Start watching scroll events (once, after the main window exists)."""
    global _root, _monitor, _natural
    if _root is not None or not available(root):
        return
    _root = root
    try:
        import AppKit
    except ImportError:
        return
    defaults = AppKit.NSUserDefaults.standardUserDefaults()
    natural = defaults.objectForKey_("com.apple.swipescrolldirection")
    _natural = True if natural is None else bool(natural)
    began = AppKit.NSEventPhaseBegan | AppKit.NSEventPhaseMayBegin
    cmd, opt, shift = (AppKit.NSEventModifierFlagCommand, AppKit.NSEventModifierFlagOption,
                       AppKit.NSEventModifierFlagShift)

    def watch(e):
        global _gesture
        try:
            window = e.window()
            if window is None or window.className() != "TKWindow" or not e.hasPreciseScrollingDeltas():
                return e
            if e.phase() & began:
                _gesture += 1
            dx, dy = e.scrollingDeltaX(), e.scrollingDeltaY()
            tdx, tdy = int(dx), int(dy)                  # what Tk passes on (truncated)
            if tdx or tdy:
                flags = e.modifierFlags()
                factor = (FINEST if flags & cmd else FINE if flags & opt else
                          COARSE if flags & shift else 1.0)
                _events.append((tdx, tdy, _gesture, e.momentumPhase() != 0,
                                bool(e.isDirectionInvertedFromDevice()), dx, dy, factor))
        except Exception:
            pass
        return e
    _monitor = AppKit.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(
        AppKit.NSEventMaskScrollWheel, watch)


def _match(tdx, tdy):
    """The monitor's record of this Tk event, or None."""
    while _events:
        rec = _events.popleft()
        if rec[0] == tdx and rec[1] == tdy:
            return rec
    return None


def _tk_factor(state):
    if state & 0x8:             # Command (Mod1 in Tk on macOS)
        return FINEST
    if state & 0x10:            # Option (Mod2)
        return FINE
    if state & 0x1:             # Shift
        return COARSE
    return 1.0


def attach(widget, axis, step):
    """Swipes over `widget` along `axis` ("horizontal" or "vertical") call
    step(steps, factor): move by `steps` steps of 1% of the range, times the
    modifiers' factor. Returns at once where swipes aren't handled."""
    if not available(widget):
        return
    widget.bind("<TouchpadScroll>", lambda e: _on_scroll(widget, axis, step, e), add="+")


def _on_scroll(widget, axis, step, event):
    global _current, _candidate, _owner, _decided, _travel, _last
    tdx, tdy = (int(v) for v in widget.tk.splitlist(widget.tk.call("tk::PreciseScrollDeltas", event.delta)))
    rec = _match(tdx, tdy) if _monitor is not None else None
    if rec is not None:
        _, _, gesture, momentum, inverted, dx, dy, factor = rec
    else:                        # no monitor: a pause starts a swipe
        now = time.monotonic()
        if now - _last > GAP:
            _current = None
        _last = now
        gesture = _current if _current is not None else object()
        momentum, inverted, dx, dy, factor = False, _natural, float(tdx), float(tdy), _tk_factor(event.state)
    if momentum:                 # coasting after the fingers lift: the owner keeps it still
        return "break" if _owner is widget else None
    if gesture != _current:      # a new swipe, begun over this widget
        _current, _candidate, _owner, _decided, _travel = gesture, widget, None, False, 0.0
    if _owner is not widget:
        if _decided or _candidate is not widget:
            return None          # scrolling, or begun elsewhere
        along = abs(dx) > abs(dy) if axis == "horizontal" else abs(dy) > abs(dx)
        _decided = True
        if not along:
            return None          # across the control: scroll the list
        _owner = widget
    # with natural scrolling the deltas follow the fingers; otherwise they're reversed
    points = (dx if inverted else -dx) if axis == "horizontal" else (-dy if inverted else dy)
    _travel += points * SENSE
    n = int(_travel / POINTS_PER_STEP)
    if n:
        _travel -= n * POINTS_PER_STEP
        try:
            step(n, factor)
        except Exception:        # a control rebuilt mid-swipe: just stop
            pass
    return "break"
