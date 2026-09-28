################################################################################
# cursor.py — hide the pointer while the panel is being touched.
#
# Scoped to our own window rather than the whole X session. `unclutter -root`
# would blank the cursor everywhere, including over anything else on the
# display; `QWindow.setCursor` only applies while the pointer is over this
# window, which is what "hide it when the app is in the foreground and the
# cursor is over it" actually asks for.
#
# The pointer is hidden by DEFAULT — this is a touch panel — and the reveal is
# opt-in, which is the opposite of where this started. See `_reveal_on_mouse`.
################################################################################

import time

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QCursor

TOUCH_EVENTS = {QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd}
BLANK = Qt.BlankCursor
ARROW = Qt.ArrowCursor

#: How long a real mouse may sit still before the pointer is hidden again, so
#: plugging one in to debug does not leave an arrow parked on the panel.
#:
#: A DEADLINE ON THE TICK, not a `QTimer`. v1 spends a single-shot timer here;
#: this application allows two timers in one file (`timers.py`) so that their
#: order within a frame is stated rather than being whatever Qt's timer queue
#: happened to do. A debounce is a comparison, and `poll()` is where it happens.
IDLE_S = 4.0


class CursorPolicy(QObject):
    """Blank the pointer over `window` unless a real mouse is being used."""

    def __init__(self, window, app, idle_s: float = IDLE_S, parent=None,
                 reveal_on_mouse: bool = False):
        super().__init__(parent)
        self._window = window
        self._visible: bool | None = None
        self._idle_s = idle_s
        #: When to re-hide, or None. See `IDLE_S`.
        self._hide_at: float | None = None
        # OFF BY DEFAULT, AND MEASURED RATHER THAN CHOSEN. This used to bring
        # the arrow back for four seconds whenever a MouseMove looked like it
        # came from a real pointer, so that plugging a mouse in to debug still
        # worked. On the panel that fired WHEN TOUCHING, repeatedly.
        #
        # `/proc/bus/input/devices` on the Pi lists exactly one input device,
        # "WaveShare WaveShare" — there is no mouse, and X reports no pointer
        # device at all. So every reveal was a touch-synthesised MouseMove that
        # `_is_real_mouse` failed to recognise as synthetic, which is precisely
        # the risk its own docstring names: X11 emulates pointer events from
        # touch, and Qt's tagging of them cannot be relied on here.
        #
        # Trying to classify those events better would be guessing at something
        # this appliance has no use for. The requirement is that the pointer is
        # never visible while the surface is running, and `--cursor` already
        # exists for anyone who wants the pointer left alone entirely — so the
        # reveal is opt-in and the default is simply "hidden, always".
        self._reveal_on_mouse = reveal_on_mouse

        self._app = app
        app.installEventFilter(self)
        self.hide()

    def close(self) -> None:
        """Stop filtering. Idempotent. See `IdlePolicy.close` for why this is
        explicit rather than left to destruction — an application-wide filter
        is a global cost consulted on every event, and Qt only drops it when
        the object dies."""
        if self._app is not None:
            self._app.removeEventFilter(self)
            self._app = None

    # ── Policy ───────────────────────────────────────────────────────────

    def hide(self) -> None:
        self._hide_at = None
        self._apply(False)

    def show(self) -> None:
        self._apply(True)
        self._hide_at = time.monotonic() + self._idle_s

    def poll(self, now: float) -> None:
        """Called every frame; one comparison, and almost always against None.

        The pointer is hidden by default and the reveal is opt-in, so on the
        appliance `_hide_at` is None for the life of the session and this is a
        single `is not None` per frame.
        """
        if self._hide_at is not None and now >= self._hide_at:
            self.hide()

    def _apply(self, visible: bool) -> None:
        """Put the window's cursor where it should be.

        ASKS THE WINDOW, RATHER THAN REMEMBERING. This used to compare against
        `self._visible` — what it had last SET — and return early when they
        matched. That is not the same question as what the window is actually
        SHOWING, and the difference is a bug that never heals: anything else
        that changes the cursor wins permanently, because the policy goes on
        believing its own last instruction was obeyed.

        Something else does change it. A `QQuickWindow` sets its cursor from an
        item under the pointer that declares one and UNSETS it when the pointer
        leaves — and `Modal.qml`'s hover-enabled MouseArea is such an item, as
        any future one will be. An unset top-level window cursor falls back to
        the ROOT window's, which on the Pi's bare X session is the default
        black X, because nothing there ever sets a root cursor. That is exactly
        what was reported, and it is why it never reproduces on a desktop,
        where the session manager sets one.

        `_visible` is kept, but only as INTENT — it is what `show()`'s idle
        timer is about to undo. It is no longer allowed to answer for the
        window.
        """
        self._visible = visible
        wanted = ARROW if visible else BLANK
        if self._window.cursor().shape() != wanted:
            self._window.setCursor(QCursor(wanted))

    # ── Input classification ─────────────────────────────────────────────

    def eventFilter(self, obj, event) -> bool:
        kind = event.type()

        if kind in TOUCH_EVENTS:
            # A finger. `hide()` clears the pending deadline, so a stray mouse
            # event cannot bring the arrow back mid-performance.
            self.hide()
        elif kind == QEvent.MouseMove:
            # A MouseMove on this machine is a FINGER — there is no mouse
            # attached and X lists no pointer device — so unless the reveal was
            # explicitly asked for, this is one more reason to hide rather than
            # a reason to show.
            if self._reveal_on_mouse and self._is_real_mouse(event):
                self.show()
            else:
                self.hide()

        return False  # never consume; this only observes

    @staticmethod
    def _is_real_mouse(event) -> bool:
        """True only for a physical pointer, not a touch-synthesised one.

        X11 also emulates pointer events from touch for clients that have not
        selected for touch. Qt does select, so fingers arrive as touch events —
        but the idle timer re-hides regardless if that ever stops holding.
        """
        source = getattr(event, "source", None)
        if source is None:
            return True
        try:
            return source() == Qt.MouseEventNotSynthesized
        except (TypeError, AttributeError):
            return True
