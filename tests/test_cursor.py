################################################################################
# test_cursor.py — the pointer stays hidden. (v2's copy; v1's goes at B7.)
#
# This is an instrument with a touch panel and no mouse. An arrow parked on the
# surface is not a cosmetic problem: it sits over controls, it is the only thing
# on the panel that is not part of the instrument, and it cannot be dismissed
# from the front because there is nothing to move it with.
#
# CursorPolicy went untested for its whole existence in v1, and the fault these
# were written for is the one that costs: it cached what it had last SET and refused
# to set it again, so anything else that changed the window's cursor won
# permanently. Qt does exactly that — a QQuickWindow unsets its cursor when the
# pointer leaves an item that had one, which on a bare X session falls back to
# the root window's cursor, the classic black X.
################################################################################

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QCursor

pytest.importorskip("PySide6.QtGui")

from PySide6.QtGui import QGuiApplication, QWindow

from osmose.qt.cursor import CursorPolicy


@pytest.fixture
def window():
    win = QWindow()
    yield win
    win.destroy()


@pytest.fixture
def app():
    return QGuiApplication.instance()


def shape(win):
    return win.cursor().shape()


# ── The resting state ─────────────────────────────────────────────────────────

def test_the_pointer_is_hidden_as_soon_as_the_policy_exists(window, app):
    """Not on the first touch — from the moment the surface is up. The panel
    boots with nobody in front of it and the pointer parked wherever X left it."""
    CursorPolicy(window, app)
    assert shape(window) == Qt.BlankCursor


# ── Re-asserting ──────────────────────────────────────────────────────────────
# THE FAULT THIS FILE EXISTS FOR. The policy used to skip the call when the
# state it wanted matched the state it had last set — which is not the same
# question as what the window is actually showing.

def test_the_blank_cursor_is_re_asserted_after_something_else_changes_it(window, app):
    """Qt clears a window's cursor when the pointer leaves an item that set one
    — Modal.qml's hover-enabled MouseArea is such an item. The policy still
    believed it had blanked the cursor, so it never set it again and the arrow
    stayed for the rest of the session."""
    policy = CursorPolicy(window, app)
    window.setCursor(QCursor(Qt.ArrowCursor))      # what Qt does on un-hover
    assert shape(window) == Qt.ArrowCursor

    policy.hide()
    assert shape(window) == Qt.BlankCursor, \
        "hide() must set the cursor, not merely remember having set it"


def test_a_touch_puts_a_stray_arrow_back_out(window, app):
    """The recovery path that matters in the room: whatever left an arrow on the
    panel, the next finger must clear it."""
    policy = CursorPolicy(window, app)
    window.setCursor(QCursor(Qt.ArrowCursor))

    policy.eventFilter(window, QEvent(QEvent.TouchBegin))
    assert shape(window) == Qt.BlankCursor


# ── A mouse move is a finger ──────────────────────────────────────────────────
# `/proc/bus/input/devices` on the Pi lists ONE device, "WaveShare WaveShare",
# and X reports no pointer at all. Every MouseMove the surface sees is therefore
# synthesised from touch — and the arrow appearing WHEN TOUCHING was the report
# that proved `_is_real_mouse` cannot tell the difference here.

def test_a_mouse_move_does_not_reveal_the_pointer(window, app):
    """The panel has no mouse. A MouseMove is a finger, and a finger must never
    put an arrow on the surface."""
    policy = CursorPolicy(window, app)
    policy.eventFilter(window, QEvent(QEvent.MouseMove))
    assert shape(window) == Qt.BlankCursor


def test_a_mouse_move_actively_re_hides(window, app):
    """Not merely 'does not show'. Whatever left an arrow there, a finger
    dragging across the panel is one more chance to take it away."""
    policy = CursorPolicy(window, app)
    window.setCursor(QCursor(Qt.ArrowCursor))
    policy.eventFilter(window, QEvent(QEvent.MouseMove))
    assert shape(window) == Qt.BlankCursor


def test_the_reveal_can_still_be_asked_for(window, app):
    """Kept, because a developer at a desk with a real mouse is a real case —
    but opt-in, so it cannot fire on an instrument that has no mouse."""
    policy = CursorPolicy(window, app, reveal_on_mouse=True)
    policy.eventFilter(window, QEvent(QEvent.MouseMove))
    assert shape(window) == Qt.ArrowCursor


def test_a_finger_beats_a_mouse(window, app):
    """Touch cancels the re-hide deadline as well as hiding, so a stray mouse
    event cannot bring the arrow back mid-performance.

    THE DEADLINE IS NOT A `QTimer` HERE, which is the one change from v1. This
    application allows two timers, both in `timers.py`, so that their order
    within a frame is stated rather than being whatever Qt's timer queue
    happened to do — so the re-hide is a comparison made in `poll()`, called
    off the 16 ms tick.
    """
    policy = CursorPolicy(window, app, reveal_on_mouse=True)
    policy.show()
    policy.eventFilter(window, QEvent(QEvent.TouchBegin))
    assert shape(window) == Qt.BlankCursor
    assert policy._hide_at is None


def test_a_revealed_pointer_hides_itself_again(window, app):
    """Plugging a mouse in to debug must not leave an arrow parked on the
    panel. `poll` takes the time, so the four seconds are not waited out."""
    policy = CursorPolicy(window, app, idle_s=4.0, reveal_on_mouse=True)
    policy.show()
    assert shape(window) == Qt.ArrowCursor

    policy.poll(policy._hide_at - 0.1)
    assert shape(window) == Qt.ArrowCursor, "hidden early"
    policy.poll(policy._hide_at)
    assert shape(window) == Qt.BlankCursor


def test_polling_costs_nothing_while_the_pointer_is_hidden(window, app):
    """Which is every frame of every session on the appliance: the reveal is
    opt-in and there is no mouse attached to ask for it."""
    policy = CursorPolicy(window, app)
    assert policy._hide_at is None
    policy.poll(1e9)
    assert shape(window) == Qt.BlankCursor
