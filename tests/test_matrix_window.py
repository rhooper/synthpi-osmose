################################################################################
# test_matrix_window.py — the matrix editor as a real top-level window.
#
# 2026-08-07: the owner's own words — "matrix should open a new window, not
# go to a tab, so we can have more space, and the new window should always
# be closeable via X from any subview of the matrix editor/viewer." This
# file is the SEAM's own proof: which window is mapped when, that the close
# is reachable from every subview MatrixEditor can be in, that closing
# preserves rather than discards state, and that the header's own priority
# badge (FAULT/SCAN/REMOTE/READING) reads the SAME state a second time
# rather than a second notion of it.
#
# `tests/test_matrix_editor.py`/`test_formula_editor.py`/`test_formula_read.
# py` already cover the GRID/FORMULAS content itself, now reached through
# `surface.matrix_window` — this file is about the CONTAINER those tests
# take for granted: the window swap, and the chrome that floats above
# whatever content is showing.
################################################################################

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from osmose.qt import probe

from .surface import Surface, run_for


def _tap(window, item) -> None:
    at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier,
                     QPoint(int(at.x()), int(at.y())))
    run_for(0.05)


def _fault(surface, now: float, n: int = 1) -> None:
    from osmose import log as applog
    for i in range(n):
        applog.logger("ui").error("deliberate matrix-window-test fault %d", i)
    surface.models.log.poll(now)
    surface.settle()


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


################################################################################
# Which window is mapped
################################################################################

def test_the_main_window_is_up_and_the_matrix_one_is_not_at_rest(surface):
    assert surface.window.isVisible()
    assert not surface.matrix_window.isVisible()


def test_going_to_points_swaps_which_window_is_mapped(surface):
    assert surface.models.view.go("points")
    run_for(0.05)
    assert surface.matrix_window.isVisible()
    assert not surface.window.isVisible()
    surface.assert_quiet()


def test_leaving_points_swaps_back(surface):
    surface.models.view.go("points")
    run_for(0.05)
    surface.models.view.go("fx")
    run_for(0.05)
    assert surface.window.isVisible()
    assert not surface.matrix_window.isVisible()
    surface.assert_quiet()


def test_the_tab_strip_opens_the_matrix_window_with_no_special_casing(surface):
    """`TabStrip.onSelected` still just calls `ViewState.go(pageId)` — no
    new code path for `points` specifically. Reaching it through the SAME
    tab a finger would tap is the proof that held."""
    tabs = surface.named("tabStrip")
    tabs.setProperty("current", "fx")
    # `onSelected` is a signal the delegate emits; drive it directly, the
    # same way the strip's own tests do, rather than hunting one tab's
    # pixel position out of nine.
    tabs.selected.emit("points")
    run_for(0.05)
    assert surface.models.view.page == "points"
    assert surface.matrix_window.isVisible()
    surface.assert_quiet()


################################################################################
# The close — reachable from every subview
################################################################################

def _open_points(surface):
    surface.models.view.go("points")
    run_for(0.08)


def test_the_close_button_closes_the_window_and_returns_to_the_landing_page(
        surface):
    _open_points(surface)
    close = probe.named(surface.matrix_window, "matrixWindowClose")
    assert close.isVisible()
    _tap(surface.matrix_window, close)
    assert surface.models.view.page == "fx", (
        "the x must return to the landing page, the same predictable "
        "choice dismissBrowser() already makes")
    assert surface.window.isVisible()
    assert not surface.matrix_window.isVisible()
    surface.assert_quiet()


def test_the_close_slot_is_reachable_directly_too(surface):
    """`ViewState.closeMatrixWindow()` — the same call the x's own
    TapHandler makes, callable without a finger for anything that reaches
    the model directly."""
    _open_points(surface)
    surface.models.view.closeMatrixWindow()
    run_for(0.05)
    assert surface.models.view.page == "fx"
    assert surface.window.isVisible()


@pytest.mark.parametrize("enter", [
    "grid",
    "picking",
    "help",
    "arm",
    "stash",
    "config",
    "formulas",
])
def test_the_close_button_is_present_and_enabled_in_every_subview(
        surface, enter):
    """"Always closeable via X from any subview of the matrix editor" — the
    owner's own requirement, audited one substate at a time. The close
    floats ABOVE `MatrixPage`/`MatrixEditor` (`MatrixWindowChrome.qml`), so
    it does not have to be individually wired into each of these — this
    test is what proves that claim rather than assuming it.

    PRESENCE ONLY — what tapping it actually DOES now varies by state (an
    overlay steps back one level first; see
    `test_the_close_button_steps_back_one_overlay_before_closing_the_window`
    below), so that behaviour has its own dedicated tests rather than being
    folded into this sweep.
    """
    _open_points(surface)
    matrix = surface.models.matrix

    if enter == "picking":
        matrix.select(13, 13)
        run_for(0.05)
        matrix.beginPick()
    elif enter == "help":
        matrix.beginHelp()
    elif enter == "arm":
        matrix.beginArming()
    elif enter == "stash":
        matrix.beginStash()
    elif enter == "config":
        matrix.setInfoMode("config")
    elif enter == "formulas":
        matrix.setInfoMode("formulas")
    run_for(0.05)

    close = probe.named(surface.matrix_window, "matrixWindowClose")
    assert close.isVisible(), f"the close is missing while {enter!r}"
    assert close.isEnabled(), f"the close is disabled while {enter!r}"
    surface.assert_quiet()


@pytest.mark.parametrize("enter,flag,cancel", [
    ("picking", "picking", "cancelPick"),
    ("help", "helping", "cancelHelp"),
    ("arm", "arming", "cancelArming"),
    ("stash", "stashing", "cancelStash"),
])
def test_the_close_button_steps_back_one_overlay_before_closing_the_window(
        surface, enter, flag, cancel):
    """"Remove cancel and make the X return to the matrix" — the owner's own
    words, 2026-08-09, after finding that closing the window while a picker
    was open and reopening it later resumed on that same stale picker. The
    picker's own CANCEL button (`matrixCancel`) is gone; × now steps back
    ONE overlay at a time instead of always closing outright, so a SECOND
    tap is what actually leaves the window — and a reopen after that always
    lands on plain GRID, never on a stale overlay.
    """
    _open_points(surface)
    matrix = surface.models.matrix

    if enter == "picking":
        matrix.select(13, 13)
        run_for(0.05)
        matrix.beginPick()
    elif enter == "help":
        matrix.beginHelp()
    elif enter == "arm":
        matrix.beginArming()
    elif enter == "stash":
        matrix.beginStash()
    run_for(0.05)
    assert getattr(matrix, flag), f"{enter!r} never actually engaged"

    close = probe.named(surface.matrix_window, "matrixWindowClose")
    _tap(surface.matrix_window, close)
    assert not getattr(matrix, flag), (
        f"the first tap did not cancel {enter!r}")
    assert surface.models.view.page == "points", (
        "the first tap closed the whole window instead of stepping back "
        "one level — the window must stay open")

    _tap(surface.matrix_window, close)
    assert surface.models.view.page == "fx", (
        "the second tap, from plain GRID, must close the window")
    surface.assert_quiet()


def test_reopening_after_a_stepped_back_close_never_resumes_on_the_overlay(
        surface):
    """The bug itself, reproduced end to end: open the picker, tap × TWICE
    (step back, then close), reopen the window — GRID, never the picker."""
    _open_points(surface)
    matrix = surface.models.matrix
    matrix.select(13, 13)
    run_for(0.05)
    matrix.beginPick()
    run_for(0.05)

    close = probe.named(surface.matrix_window, "matrixWindowClose")
    _tap(surface.matrix_window, close)
    _tap(surface.matrix_window, close)
    assert surface.models.view.page == "fx"

    _open_points(surface)
    assert not matrix.picking, (
        "reopening the matrix window resumed on the stale picker")
    surface.assert_quiet()


################################################################################
# The close restores chrome WITHOUT discarding what was on screen
################################################################################

def test_closing_and_reopening_keeps_the_browsed_formula(surface):
    """The x is a WINDOW close, not a reset — `Matrix`'s own state (which
    formula is browsed, which mode the corner toggle is on) belongs to the
    model, not to whether the window happens to be mapped, and closing the
    window must not quietly clear it."""
    _open_points(surface)
    matrix = surface.models.matrix
    matrix.setInfoMode("formulas")
    matrix.browseFormula(5)
    run_for(0.05)
    assert matrix.formulaBrowse["selector"] == 5

    surface.models.view.closeMatrixWindow()
    run_for(0.05)
    assert matrix.infoMode == "formulas"
    assert matrix.formulaBrowse["selector"] == 5, (
        "closing the window must not reset the browsed formula")

    surface.models.view.go("points")
    run_for(0.05)
    assert surface.matrix_window.isVisible()
    assert matrix.infoMode == "formulas"
    assert matrix.formulaBrowse["selector"] == 5
    band = probe.named(surface.matrix_window, "matrixFormulasBand")
    assert band.isVisible()
    surface.assert_quiet()


def test_closing_and_reopening_keeps_the_selected_cell(surface):
    _open_points(surface)
    matrix = surface.models.matrix
    matrix.select(13, 13)
    run_for(0.05)
    assert matrix.selected["has"] is True

    surface.models.view.closeMatrixWindow()
    run_for(0.05)
    assert matrix.selected["has"] is True, (
        "closing the window must not clear the selection")

    surface.models.view.go("points")
    run_for(0.05)
    assert matrix.selected["row"] == 13 and matrix.selected["col"] == 13
    surface.assert_quiet()


################################################################################
# The priority badge — the SAME state Header.qml reads, a second home
################################################################################

def test_no_badge_at_rest(surface):
    _open_points(surface)
    badge = probe.named(surface.matrix_window, "matrixWindowBadge")
    assert not badge.isVisible()
    surface.assert_quiet()


def test_a_fault_shows_on_the_matrix_window_chrome(surface):
    _open_points(surface)
    _fault(surface, now=50.0, n=3)
    badge = probe.named(surface.matrix_window, "matrixWindowBadge")
    text = probe.named(surface.matrix_window, "matrixWindowBadgeText")
    assert badge.isVisible()
    assert text.property("text") == "3 FAULTS"
    surface.assert_quiet()


def test_the_fault_badge_is_reachable_and_reads_the_same_flash_as_the_header(
        surface):
    """Not a second notion of "is there a fault" — `Log.flashText` is the
    ONE source, and this asserts the header's own account would have said
    the identical thing at the identical moment."""
    _fault(surface, now=60.0, n=1)
    header_flash = probe.named(surface.window, "faultFlashText")
    assert header_flash.property("text") == "FAULT"

    _open_points(surface)
    matrix_text = probe.named(surface.matrix_window, "matrixWindowBadgeText")
    assert matrix_text.property("text") == "FAULT", (
        "the matrix window's badge disagrees with the header's own — two "
        "views of what must be one fact")
    surface.assert_quiet()


def test_tapping_the_fault_badge_closes_the_window_and_opens_the_log(surface):
    _open_points(surface)
    _fault(surface, now=70.0, n=1)
    badge = probe.named(surface.matrix_window, "matrixWindowBadge")
    _tap(surface.matrix_window, badge)
    assert surface.models.view.page == "fx", (
        "the badge must close the matrix window on its way to InfoView, "
        "which lives in the main window")
    assert surface.models.view.infoOpen is True
    assert surface.models.view.infoView == "diagnostics"
    surface.models.view.dismissModals()
    surface.models.log.poll(9999.0)


def test_a_scan_shows_on_the_matrix_window_chrome_and_outranks_nothing_else(
        surface):
    _open_points(surface)
    surface.models.device.set_scan(running=True, mode="unscanned", done=1,
                                   total=640, found=0, eta=900, name="")
    run_for(0.05)
    text = probe.named(surface.matrix_window, "matrixWindowBadgeText")
    assert text.property("text") == "SCAN 1/640"
    surface.assert_quiet()
    surface.models.device.set_scan(running=False, mode="idle", done=0,
                                   total=0, found=0, eta=0, name="")


def test_remote_shows_on_the_matrix_window_chrome(surface):
    _open_points(surface)
    surface.models.remote.set_state(
        mode="yield", clients=[{"client": "osmosectl", "peer": "unix",
                                "instrument": "yield", "since": 0}],
        socket="/run/osmose/osmose.ctl", tcp="")
    run_for(0.05)
    text = probe.named(surface.matrix_window, "matrixWindowBadgeText")
    assert text.property("text") == "REMOTE"
    surface.assert_quiet()
    surface.models.remote.set_state(mode="share", clients=[],
                                    socket="/run/osmose/osmose.ctl", tcp="")


def test_fault_outranks_everything_else_on_the_matrix_chrome_too(surface):
    """The identical CLAUDE.md priority — FAULT > SCAN > REMOTE > READING —
    restated on this second surface rather than assumed to follow."""
    _open_points(surface)
    surface.models.device.set_scan(running=True, mode="unscanned", done=1,
                                   total=640, found=0, eta=900, name="")
    surface.models.remote.set_state(
        mode="yield", clients=[{"client": "osmosectl", "peer": "unix",
                                "instrument": "yield", "since": 0}],
        socket="/run/osmose/osmose.ctl", tcp="")
    _fault(surface, now=80.0, n=1)
    text = probe.named(surface.matrix_window, "matrixWindowBadgeText")
    assert text.property("text") == "FAULT"
    surface.models.device.set_scan(running=False, mode="idle", done=0,
                                   total=0, found=0, eta=0, name="")
    surface.models.remote.set_state(mode="share", clients=[],
                                    socket="/run/osmose/osmose.ctl", tcp="")
    surface.models.log.poll(9999.0)
