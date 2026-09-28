################################################################################
# test_matrix_editor.py — the patch grid, model and pixels.
#
# TWO HALVES, AND THE SECOND IS THE ONE THIS PROJECT KEEPS LEARNING ABOUT.
# A test that asserts about a model can never tell you the model is connected to
# anything: `staleValues` was built correctly the whole way down — property,
# plumbing and renderer — and never bound at the top, so every control on the
# surface drew it `false` unconditionally while every unit test passed. So the
# window, the selection and the mute state are each asserted at BOTH ends: what
# the model holds, and what an item in the live tree draws.
#
# The currency for "is this cell selected" is `edgeColour`, which `MatrixCell`
# publishes as a named property precisely because a QML `border` group crosses
# to Python as a `QQuickPen` and cannot be read at all.
################################################################################

import pytest

from osmose.core import patch_points
from osmose.qt import probe
from osmose.wire.dump import Cell

from .surface import Surface, descend, run_for, sample_cells, tap_targets


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def open_the_grid(surface):
    """MATRIX, its own page since 2026-08-06 (global-nav design §3.1/§3.2).
    Returns the band."""
    surface.models.view.page = "points"
    run_for(0.08)
    return probe.named(surface.matrix_window, "detailPointsBand")


def cells_in(band):
    return descend(band, lambda item: item.objectName() == "matrixCell")


def rings_in(band):
    """The orange marks on screen — a cell that differs from the stored preset."""
    return [item for item in descend(band, lambda i: True)
            if item.objectName() == "matrixEditedRing" and item.isVisible()]


################################################################################
# The model: what a dump may move and what only a finger may
################################################################################

def test_a_dump_of_the_SAME_preset_never_moves_the_window(surface):
    """The idle poll delivers these cells every ten seconds.

    A model that re-opened its window on each set of cells would yank the grid
    out from under a finger twice a minute while somebody was reading it —
    which is not a crash and not a test failure, it is a panel that will not
    hold still.
    """
    matrix = surface.models.matrix
    matrix.showColumn(3)
    where, chosen = matrix.windowStart, (13, 13)
    matrix.select(*chosen)

    # A different dict, same contents plus one — as an idle poll's would be if
    # somebody had touched the instrument.
    again = dict(sample_cells())
    again[(2, 40)] = Cell(value=50)
    matrix.set_cells(again)

    assert matrix.windowStart == where
    assert (matrix.selected["row"], matrix.selected["col"]) == chosen


def test_a_PRESET_change_reopens_the_window_and_drops_the_selection(surface):
    """`reopen()` is the separate call, and the wiring makes it on a NAME
    change — the only thing that means "a different patch"."""
    matrix = surface.models.matrix
    matrix.showColumn(0)
    matrix.select(13, 13)

    matrix.reopen()

    assert matrix.hasSelection is False
    assert matrix.windowStart == patch_points.busiest_column(sample_cells())


def test_the_selection_is_RE_RESOLVED_against_whatever_arrived(surface):
    """Keeping the address and re-reading the cell is what makes a write
    legible: the point you muted is still selected and its reading has changed
    under it. Dropping the selection would look like the panel forgetting."""
    matrix = surface.models.matrix
    matrix.select(13, 13)
    assert matrix.selected["muted"] is False

    muted = dict(sample_cells())
    muted[(13, 13)] = Cell(value=46, muted=True)
    matrix.set_cells(muted)

    assert (matrix.selected["row"], matrix.selected["col"]) == (13, 13)
    assert matrix.selected["muted"] is True
    assert matrix.selected["reading"] == "X (pitch)"


def test_an_address_the_dump_never_mentioned_is_a_cell_holding_NOTHING(surface):
    """Selecting an empty cell is the whole point of an editor, and the device
    only transmits the points that are wired — so most addresses are absent
    from `Dump.cells` entirely rather than present and zero."""
    matrix = surface.models.matrix
    matrix.select(0, 59)
    chosen = matrix.selected
    assert chosen["has"] is True
    assert chosen["connected"] is False
    assert chosen["source"] == "Noise" and chosen["target"] == "SgF5"


def test_the_window_centres_on_what_was_aimed_at_and_cannot_leave_the_matrix(surface):
    """Left-aligning would put half the window behind the finger, which reads
    as the window having jumped PAST the thing you pointed at."""
    matrix = surface.models.matrix
    matrix.showColumn(30)
    assert matrix.windowStart == 30 - patch_points.WINDOW // 2

    matrix.showColumn(0)
    assert matrix.windowStart == 0
    matrix.showColumn(60)
    assert matrix.windowStart == 61 - patch_points.WINDOW


def test_scrollWindow_nudges_by_whole_columns_and_clamps_at_both_ends(surface):
    """`Matrix.scrollWindow` is the call the grid's own horizontal gesture
    drives (`matrixHorizontalGesture`, `MatrixEditor.qml`) — the SAME move
    the navigator's own drag makes (`showColumn` -> `_set_start`), reached a
    second way. It existed, unwired, before this test — TODO.md's MATRIX
    SURFACE NOTES #1 and docs/superpowers/specs/archive/2026-08-09-matrix-
    horizontal-scroll-design.md have the account.
    """
    matrix = surface.models.matrix
    matrix.showColumn(30)
    where = matrix.windowStart

    matrix.scrollWindow(patch_points.WINDOW)
    assert matrix.windowStart == where + patch_points.WINDOW

    matrix.scrollWindow(-patch_points.WINDOW)
    assert matrix.windowStart == where, "a nudge and its opposite return home"

    matrix.scrollWindow(-1000)
    assert matrix.windowStart == 0, "clamps at the left edge"

    matrix.scrollWindow(1000)
    assert matrix.windowStart == patch_points.COLUMNS - patch_points.WINDOW, (
        "clamps at the right edge")


def test_scrollWindow_cancels_a_pending_tap_the_same_way_showColumn_does(surface):
    """A finger that moved on to a sideways gesture is navigating, not still
    aiming at the cell its own tap landed on — the identical argument
    `showColumn`'s own docstring already makes for the navigator.

    `flushTap()` is the test seam for the deferred picker-open (`Matrix.
    flushTap`'s own docstring: "give the nondeterministic part a handle,
    then assert the machine and not a sample of it") — a wall-clock wait
    would assert a SAMPLE of `DOUBLE_TAP_S`, this asserts the cancellation.
    """
    matrix = surface.models.matrix
    view = matrix.grid
    first = view["rows"][0]["cells"][0]
    matrix.cellTapped(first["row"], first["col"])
    assert matrix.tap_pending, "the fixture's own tap did not arm a deferred pick"

    matrix.scrollWindow(patch_points.WINDOW)
    matrix.flushTap()

    assert not matrix.picking, (
        "the deferred picker opened anyway — the pending tap was not cancelled")


################################################################################
# The pixels: is any of it attached?
################################################################################

def test_the_grid_draws_a_cell_for_every_address_in_the_window(surface):
    """Dense, including the empty ones. An editor has to be able to aim at an
    empty cell — that is what one is FOR.

    THE OVERFLOW IS SEEDED, because the committed capture's eight rows fit
    inside `VISIBLE_ROWS` (nine, since 2026-08-07) with room to spare, and
    the assertion below would have died the quiet death this file keeps
    writing about — a condition that stops being reachable takes its test
    with it. TWO extra rows, not one: a single addition only reaches the
    new boundary exactly (nine of nine, still no scroll), so a tenth row
    keeps the scrolling case a case.
    """
    band = open_the_grid(surface)
    crowded = {**sample_cells(), (9, 20): Cell(value=46), (10, 21): Cell(value=46)}
    surface.models.matrix.set_cells(crowded)
    run_for(0.05)
    drawn = cells_in(band)
    view = surface.models.matrix.grid
    assert len(drawn) == len(view["rows"]) * patch_points.WINDOW
    # EVERY USED ROW, not `VISIBLE_ROWS` of them. The grid scrolls as of
    # 2026-08-03, so the model holds all nine the seeded patch uses and eight
    # of them are in the viewport at rest.
    assert len(view["rows"]) == len(patch_points.used_rows(crowded))
    assert len(view["rows"]) > patch_points.VISIBLE_ROWS, (
        "this fixture no longer overflows, so it stops exercising the case "
        "the scrolling was built for")
    surface.assert_quiet()


def test_selecting_a_cell_MOVES_THE_ACCENT_and_moves_nothing_else(surface):
    """The chain from `Matrix.select` to a pixel, asserted at the far end.

    The currency is `edgeColour`, and it is the right one for the reason
    `test_offscale.py` counts accent pixels rather than diffing an image:
    coral is the surface's one accent and the selection outline is the only
    thing on this band drawn in it, so "is exactly one cell selected" is one
    comparison that no label or fill can satisfy by accident.
    """
    band = open_the_grid(surface)
    matrix = surface.models.matrix

    def accented():
        return [item for item in cells_in(band)
                if item.property("edgeWidth") == 2]

    assert accented() == [], "nothing is selected when the page opens"

    # A cell that is definitely in the window: the first one the grid drew.
    view = matrix.grid
    first = view["rows"][0]["cells"][0]
    matrix.select(first["row"], first["col"])
    run_for(0.05)

    marked = accented()
    assert len(marked) == 1, (
        f"{len(marked)} cells wear the accent; exactly one must — a highlight "
        f"in two places is worse than none, because a write is aimed by it")

    matrix.clearSelection()
    run_for(0.05)
    assert accented() == []
    surface.assert_quiet()


def test_a_selection_OUTSIDE_the_window_marks_no_cell_and_still_reads(surface):
    """The band under the grid is the authority on what is selected.

    A cell that is not on screen cannot wear the outline, and the failure to
    avoid is the band going blank — the address is still perfectly well known
    and is what a person is reading.
    """
    band = open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.showColumn(0)
    matrix.select(13, 52)          # Direct1 -> SgT1, far right of the matrix
    run_for(0.05)

    assert [c for c in cells_in(band) if c.property("edgeWidth") == 2] == []
    assert matrix.selected["target"] == "SgT1"
    surface.assert_quiet()


def test_moving_the_window_moves_the_LIFTED_WELL_on_the_navigator(surface):
    """The other chain: `Matrix.windowStart` to the lifted band's own `x`.

    `matrixWindowMark`, the coral frame this replaced 2026-08-07 (docs/
    superpowers/specs/2026-08-07-matrix-window-declutter-design.md), is
    gone; `matrixWindowWell` is the same chain re-pointed at the new mark.
    """
    open_the_grid(surface)
    mark = probe.named(surface.matrix_window, "matrixWindowWell")

    surface.models.matrix.showColumn(0)
    run_for(0.05)
    left = mark.x()

    surface.models.matrix.showColumn(60)
    run_for(0.15)                  # it eases; `Theme.easeTouch` is frozen but
    right = mark.x()               # the binding still has to re-evaluate

    assert right > left, "the window mark did not follow the window"
    surface.assert_quiet()


################################################################################
# THE GRID'S OWN HORIZONTAL GESTURE — TODO.md's MATRIX SURFACE NOTES #1.
# (The original design doc proposed a whole-window-per-flick gesture,
# reverted to smooth continuous drag the next day, 2026-08-10; the doc
# itself was removed 2026-08-11 — git history has it.)
#
# `matrixHorizontalGesture` is a PASSIVE `PointHandler`, never a
# `DragHandler` — `test_only_relative_drag_does_the_rotated_arithmetic`
# (test_controls.py) refuses a second one anywhere but `RelativeDrag.qml`,
# and a passive grab is what lets it sit over the SAME rectangle as the
# vertical `Flickable` and every cell's own `TapHandler` without being able
# to fight either of them for the exclusive one. So this section proves
# both directions this file's own header states — the pixels (does a real
# drag move `Matrix.windowStart`?) and the two regressions (does the
# vertical flick still work, does a tap still work?) — rather than just the
# model-level `scrollWindow` already covered above.
################################################################################

def drag_on_grid(surface, dx: int, dy: int, steps: int = 4) -> None:
    """A press over the grid's own centre, a multi-step move, then a release.

    SEVERAL STEPS, not one jump — `test_controls.py`'s own `drag_on` explains
    why: Qt takes the grab on the SECOND move event, so a lone jump can be
    swallowed entirely. This file's `surface` fixture never parametrizes
    rotation (it is 0), so scene coordinates are visual ones here and no
    rotation correction is needed — unlike `test_controls.py`'s own helper,
    which drives every rotation `RelativeDrag` supports.
    """
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest

    grid = probe.named(surface.matrix_window, "matrixGrid")
    middle = grid.mapToScene(QPointF(grid.width() / 2, grid.height() / 2))
    start = QPoint(int(middle.x()), int(middle.y()))
    QTest.mousePress(surface.matrix_window, Qt.LeftButton, Qt.NoModifier, start)
    for step in range(1, steps + 1):
        QTest.mouseMove(surface.matrix_window,
                         QPoint(start.x() + dx * step // steps,
                                start.y() + dy * step // steps))
        run_for(0.006)
    QTest.mouseRelease(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                       QPoint(start.x() + dx, start.y() + dy))
    run_for(0.05)


def test_a_horizontal_drag_on_the_grid_moves_the_window_PROPORTIONALLY_FORWARD(surface):
    """SMOOTH, CONTINUOUS DRAG, 2026-08-10 — the owner's own words: "switch
    back to smooth drag-scrolling on the matrix, not gesture based." A drag
    of N whole `cellWidth`s now moves the window by N columns, tracking the
    finger rather than jumping a fixed window-width on release.

    LEFT PAGES FORWARD — dragging content left brings later content into
    view on every list this surface has, and the window is content here.
    `matrixHorizontalGesture`'s own header carries the full argument."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.showColumn(30)
    where = matrix.windowStart

    gesture = probe.named(surface.matrix_window, "matrixHorizontalGesture")
    cell_width = gesture.property("cellWidth")
    columns = 3
    # A clean multiple of cellWidth plus a margin comfortably under one MORE
    # column, so the drag commits EXACTLY `columns` and nothing lands on a
    # boundary — and comfortably over the 10px axis-lock threshold on the
    # very first of `drag_on_grid`'s four steps, so no travel is lost to
    # deciding the gesture is horizontal in the first place.
    dx = int(columns * cell_width + cell_width * 0.3)
    drag_on_grid(surface, dx=-dx, dy=0)

    assert matrix.windowStart == where + columns, (
        f"a {dx}px leftward drag ({columns} cell-widths) did not move the "
        f"window forward by {columns} columns")
    surface.assert_quiet()


def test_a_horizontal_drag_the_OTHER_WAY_moves_the_window_PROPORTIONALLY_BACKWARD(surface):
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.showColumn(30)
    where = matrix.windowStart

    gesture = probe.named(surface.matrix_window, "matrixHorizontalGesture")
    cell_width = gesture.property("cellWidth")
    columns = 3
    dx = int(columns * cell_width + cell_width * 0.3)
    drag_on_grid(surface, dx=dx, dy=0)

    assert matrix.windowStart == where - columns
    surface.assert_quiet()


def test_a_SHORT_horizontal_drag_does_not_move_the_window(surface):
    """Under the 10px axis-lock threshold, the gesture never even decides it
    is horizontal — the distinction `matrixHorizontalGesture`'s own header
    draws against an incidental sideways drift inside an otherwise-vertical
    scroll."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.showColumn(30)
    where = matrix.windowStart

    gesture = probe.named(surface.matrix_window, "matrixHorizontalGesture")
    threshold = gesture.property("threshold")
    drag_on_grid(surface, dx=-int(threshold * 0.4), dy=0)

    assert matrix.windowStart == where, (
        "a drag under the axis-lock threshold moved the window anyway")
    surface.assert_quiet()


def test_a_LONG_horizontal_drag_tracks_the_finger_CONTINUOUSLY_not_in_one_page(surface):
    """The regression this whole revert exists to fix: a page-sized jump on
    release read as a cut, not a scroll. A drag many times a window-width
    long must still move the window by the PROPORTIONAL column count, never
    clamping to one fixed `Matrix.windowSpan` the way the superseded
    gesture did — this is the one assertion that tells the two behaviours
    apart on a drag long enough for both to produce a plausible number."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.showColumn(30)
    where = matrix.windowStart

    gesture = probe.named(surface.matrix_window, "matrixHorizontalGesture")
    cell_width = gesture.property("cellWidth")
    columns = patch_points.WINDOW + 4      # deliberately past one whole page
    dx = int(columns * cell_width + cell_width * 0.3)
    drag_on_grid(surface, dx=-dx, dy=0, steps=8)

    moved = matrix.windowStart - where
    assert moved != patch_points.WINDOW, (
        "the window moved by exactly one window-width — this is the "
        "superseded page-per-flick behaviour, not a continuous drag")
    assert matrix.windowStart == patch_points.clamp_window(where + columns), (
        "a long drag must track the finger proportionally (clamped at the "
        "matrix's own far edge), not something else")
    surface.assert_quiet()


def test_a_VERTICAL_drag_on_the_grid_still_scrolls_and_never_pages(surface):
    """The regression this whole feature must not cause: a vertical drag on
    the grid keeps doing exactly what it did before `matrixHorizontalGesture`
    existed — scroll the rows — because the new handler is PASSIVE and never
    takes the grab away from the Flickable in the first place.

    THE OVERFLOW IS SEEDED, the same reason `test_the_grid_draws_a_cell_for_
    every_address_in_the_window` seeds it: the committed capture's rows fit
    inside `VISIBLE_ROWS` with room to spare, so a drag with nothing below the
    fold to reveal would pass on a grid that cannot actually scroll.
    """
    crowded = {**sample_cells(), (9, 20): Cell(value=46), (10, 21): Cell(value=46)}
    surface.models.matrix.set_cells(crowded)
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.showColumn(30)
    where = matrix.windowStart

    grid = probe.named(surface.matrix_window, "matrixGrid")
    before = grid.property("contentY")
    drag_on_grid(surface, dx=0, dy=-40)

    assert grid.property("contentY") != before, (
        "the grid did not scroll — the new gesture handler is stealing the "
        "vertical drag rather than merely watching it")
    assert matrix.windowStart == where, "a purely vertical drag paged the window"
    surface.assert_quiet()


def test_a_TAP_on_a_cell_still_works_beside_the_new_gesture_handler(surface):
    """The other regression: a plain tap still selects a cell, unaffected by
    the new, passive sibling covering the same rectangle."""
    band = open_the_grid(surface)
    matrix = surface.models.matrix
    assert not matrix.hasSelection

    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest

    cell = cells_in(band)[0]
    at = cell.mapToScene(QPointF(cell.width() / 2, cell.height() / 2))
    QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                     QPoint(int(at.x()), int(at.y())))
    run_for(0.05)

    assert matrix.hasSelection, (
        "a plain tap on a cell stopped selecting it once the horizontal "
        "gesture handler was added over the same rectangle")
    surface.assert_quiet()


def navigator_bars(surface):
    """The navigator's sixty-one column bars, in column order.

    `find_all` walks the visual tree, so it returns every delegate whether or
    not it is on screen — which is exactly the distinction under test, and the
    reason nothing here filters by visibility.
    """
    nav = probe.named(surface.matrix_window, "matrixNavigator")
    bars = probe.find_all(nav, "matrixNavigatorColumn")
    return sorted(bars, key=lambda item: item.property("index"))


def test_the_navigator_leaves_a_GAP_where_a_column_is_empty(surface):
    """A gap is a fact about the matrix's shape, and a floor hides it.

    The bar had a `Math.max(2, …)` height, so an EMPTY column drew a 2px dash
    in the same place, at the same baseline, as a loaded one drew a bar. That
    is not a gap: it is a very short bar, and sixty-one of them read as an
    unbroken ruler with some taller ticks. What the strip is asked first is
    *where in the matrix is this preset*, and a ruler answers "everywhere".

    Asserted against the MODEL rather than against a literal set of columns:
    `patch_points.navigator` is the authority on which columns carry anything,
    and a test naming columns would pass on a fixture whose patch changed.
    """
    open_the_grid(surface)
    bars = navigator_bars(surface)
    columns = surface.models.matrix.navigator

    assert len(bars) == len(columns) == 61, (
        "the strip stopped drawing one item per column, which is the "
        "invariant every position on it rests on")

    loaded = {c["column"] for c in columns if c["sources"] + c["muted"] > 0}
    empty = {c["column"] for c in columns} - loaded
    assert loaded and empty, (
        "this fixture's patch fills every column or none of them, so the "
        "distinction under test has no subject — seed a real capture")

    drawn = {i for i, bar in enumerate(bars) if bar.isVisible()}
    assert drawn == loaded, (
        f"the navigator draws {sorted(drawn - loaded)} where the patch has "
        f"nothing and skips {sorted(loaded - drawn)} where it has something")
    surface.assert_quiet()


def test_two_ADJACENT_loaded_columns_do_not_draw_as_one_block(surface):
    """`PatchRibbon`'s recorded failure at `px: 5`, by another route.

    A bar was `pitch - 2` wide out of a ~20.7px pitch, so two neighbouring
    loaded columns met with a 2px seam and read as a single 40px block —
    and the number of columns a patch touches is the first thing anybody
    counts off this strip.

    The floor is stated as a SHARE of the pitch, because the pitch is
    `width / 61` and the modal decides the width: a pixel count asserted here
    would be a different fraction of a column on a different panel.
    """
    open_the_grid(surface)
    nav = probe.named(surface.matrix_window, "matrixNavigator")
    bars = navigator_bars(surface)
    pitch = nav.width() / 61

    gaps = [bars[i + 1].x() - (bars[i].x() + bars[i].width())
            for i in range(60)
            if bars[i].isVisible() and bars[i + 1].isVisible()]
    assert gaps, "no two adjacent columns are loaded in this fixture's patch"
    assert min(gaps) >= pitch * 0.25, (
        f"adjacent bars are {min(gaps):.1f}px apart on a {pitch:.1f}px pitch — "
        f"at that seam a run of three columns draws as one block")
    surface.assert_quiet()


################################################################################
# THE REACH WHISKERS — REMOVED 2026-08-07
#
# "The orange box should show it is showing PART of the patch" — the panel,
# 2026-08-04 — built a coral frame (`matrixWindowMark`) plus two dimension-
# line whiskers (`matrixReachLeft`/`matrixReachRight`) answering "how far
# does the patch extend beyond the window". The matrix window's own
# declutter (docs/superpowers/specs/archive/2026-08-07-matrix-window-declutter-
# design.md) removed all three: the coral had become one signal too many
# (FAULT, REMOTE, EDITED and MUTED all already own that colour family), and
# the design document states plainly that the whiskers' own information is
# GONE, not relocated — nothing replaces the specific "how far" answer these
# three tests (`test_the_window_mark_says_HOW_FAR_the_patch_runs_OUTSIDE_it`,
# `test_a_patch_the_window_COVERS_draws_no_whisker_at_all`,
# `test_the_whiskers_REACH_THE_PIXELS_and_stay_inside_the_strip`) used to
# pin. `test_moving_the_window_moves_the_LIFTED_WELL_on_the_navigator`
# above covers what replaced the mark; there is no replacement for the
# whiskers to cover.
################################################################################


def test_every_cell_in_the_grid_answers_a_finger(surface):
    """A sweep, never a list — and the fixture is what decides whether it means
    anything. `Surface` seeds the committed capture's 25 patch points for the
    same reason it seeds a library and a device: an empty patch draws no rows,
    no cells and no targets, and this would pass over an editor that is not
    there in complete silence.
    """
    band = open_the_grid(surface)
    targets = [(item, handler) for item, handler in tap_targets(surface.matrix_window)
               if item.objectName() == "matrixCell"]

    assert len(targets) == len(cells_in(band)) > 0, (
        "some cells take no tap at all — which on this band is every empty "
        "cell, and an empty cell is the one an editor most needs to aim at")

    surface.assert_quiet()


def test_the_grid_RENDERS_the_rows_the_budget_pays_for(surface):
    """The pixels end of `test_design.py`'s arithmetic, and the half that was
    missing when the arithmetic went wrong.

    A literal test can never say the literals are connected to anything; this
    asks the live tree. The grid's height is the one number every other band
    on the page pushes against, so it is the whole chain in one reading.

    THE CHAIN CHANGED SHAPE AGAIN 2026-08-07, and this time it divides
    EVENLY: the matrix window's own declutter (docs/superpowers/specs/
    2026-08-07-matrix-window-declutter-design.md) shrank `matrixPageHeader`
    52 -> 36 and grew `MatrixEditor.qml`'s own SOURCE column header 20 -> 28
    to hold the new ADD chip — a net +8px that lands on the grid exactly,
    with zero slack: 9 rows of 28px, `VISIBLE_ROWS` moved 8 -> 9 the same
    day. MEASURED, not merely computed: 252px, matching `9 * 28` on the
    nose.
    """
    page_header = probe.named(surface.matrix_window, "matrixPageHeader")
    band = open_the_grid(surface)
    grid = probe.named(surface.matrix_window, "matrixGrid")
    point_band = probe.named(surface.matrix_window, "matrixPointBand")
    navigator = probe.named(surface.matrix_window, "matrixNavigator")

    # `matrixPage.height()` is the 400px window's own surface; `page_header`
    # and `band` (`detailPointsBand`) are its only two children, stacked top
    # to bottom with one 4px gap between them.
    matrix_page = probe.named(surface.matrix_window, "matrixPage")
    assert band.height() == matrix_page.height() - page_header.height() - 4, (
        f"the grid band renders {band.height():.0f}px, not "
        f"{matrix_page.height():.0f} (the page) less "
        f"{page_header.height():.0f} (its own header) and the 4px gap — "
        f"something between them is spending pixels the chain does not "
        f"account for")
    # navigator(28) + gap(5) + header(28) + grid + gap(5) + point band, all
    # inside `band` — MatrixEditor's own header comment states the same five
    # fixed figures.
    assert grid.height() == band.height() - 28 - 5 - 28 - 5 - point_band.height(), (
        f"the grid renders {grid.height():.0f}px where the band's other five "
        f"fixed components ({navigator.height():.0f} navigator + 28 header + "
        f"{point_band.height():.0f} point band + two 5px gaps) do not add up "
        f"to what is left of {band.height():.0f} — a component is sized off "
        f"a number this chain no longer agrees with")
    assert grid.height() == patch_points.VISIBLE_ROWS * 28, (
        f"the grid renders {grid.height():.0f}px, not "
        f"{patch_points.VISIBLE_ROWS * 28}px — the declutter's own budget "
        f"no longer divides evenly into whole rows")
    surface.assert_quiet()


################################################################################
# The mode band — GRID, CONFIG, FORMULAS
################################################################################

def mode_items(surface):
    """The three `matrixModeItem` delegates, keyed by their own `mode`
    property."""
    band = probe.named(surface.matrix_window, "matrixModeBand")
    items = probe.find_all(band, "matrixModeItem")
    return {item.property("mode"): item for item in items}


def test_the_mode_band_lands_directly_on_every_mode(surface):
    """GRID / CONFIG / FORMULAS, each ONE TAP AWAY — replacing the
    single cycling `matrixModeToggle` 2026-08-07 (docs/superpowers/specs/
    2026-08-07-matrix-window-declutter-design.md): the declutter of
    `MatrixPage.qml`'s old 52px header bought the room for flat items
    instead of one that stepped through them. A fourth item, MODULES
    (`Ui.modulesEnabled`-gated), lived here too — removed 2026-08-11 along
    with the whole MODULES prototype; see CLAUDE.md's own note.
    """
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest

    band = open_the_grid(surface)
    matrix = surface.models.matrix
    items = mode_items(surface)
    assert set(items) == {"grid", "config", "formulas"}, (
        "the mode band does not show exactly GRID/CONFIG/FORMULAS")
    assert items["grid"].property("current") is True
    assert matrix.infoMode == "grid"

    def tap(mode):
        item = items[mode]
        at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                         QPoint(int(at.x()), int(at.y())))
        run_for(0.05)

    tap("formulas")
    assert matrix.infoMode == "formulas"
    assert items["formulas"].property("current") is True
    assert items["grid"].property("current") is False
    assert probe.named(surface.matrix_window, "matrixFormulasBand").isVisible()

    # DIRECT-LANDING: FORMULAS -> CONFIG in ONE tap, never via GRID —
    # exactly what a cycling button could not do.
    tap("config")
    assert matrix.infoMode == "config"
    assert items["config"].property("current") is True
    assert probe.named(surface.matrix_window, "matrixConfigBand").isVisible()

    tap("grid")
    assert matrix.infoMode == "grid"
    assert items["grid"].property("current") is True
    surface.assert_quiet()
    _ = band


def test_the_CONFIG_band_gets_the_room_matrix_view_budgets_against(surface):
    """`matrix_view.COLUMN_HEIGHT`'s own comment states the arithmetic;
    this is the live half — the SAME chain `test_the_grid_RENDERS_the_rows_
    the_budget_pays_for` above checks for the grid, because a modal's
    content is not its panel height and only the rendered tree can prove
    the two still agree.

    MOVED OFF `test_design.py`'s own `test_InfoViews_content_area_is_still_
    the_one_matrix_view_budgets_against` 2026-08-06, when CONFIG left
    `InfoView` for this page — a source-text arithmetic check of a screen
    CONFIG no longer lives on proved nothing about the screen it moved to.
    """
    from osmose.core import matrix_view

    surface.models.view.page = "points"
    surface.models.matrix.setInfoMode("config")
    run_for(0.1)

    band = probe.named(surface.matrix_window, "matrixConfigBand")
    assert band.isVisible()
    # `matrixStack`'s own 6px top margin, inside this rectangle — the SAME
    # `- 6` `matrix_view.COLUMN_HEIGHT`'s own comment subtracts from the
    # real available height to arrive at the constant.
    assert band.height() - 6 >= matrix_view.COLUMN_HEIGHT, (
        f"MatrixConfigBand renders {band.height():.0f}px, which leaves "
        f"only {band.height() - 6:.0f} for the packer's own COLUMN_HEIGHT "
        f"({matrix_view.COLUMN_HEIGHT}) after its 6px top margin — a "
        f"column this tall would clip silently.")
    surface.assert_quiet()


def test_a_dump_that_leaves_a_TRAILING_column_empty_still_fills_the_band(surface):
    """`columnWidth()` used to divide by the packer's full, always-seven
    `columns` count, so a real capture that only fills six of them (the
    SAME committed fixture `test_matrix_view.py`'s own `real_dump` uses —
    the plain `surface` fixture seeds NO dump at all, so the band has to be
    fed one directly, the same `set_patch(patch_from_dump(dump))` idiom
    `test_modals.py` already uses — leaves exactly one trailing column
    empty; `_pack`'s own left-to-right, no-gap invariant means it can only
    ever be trailing) left the seventh's reserved slot as dead space on the
    right while the six real columns sat needlessly narrow ("Sg Typ1"
    truncating to "Sg…", measured). `usedColumns` now counts what will
    ACTUALLY draw and `columnWidth()` divides by THAT — proven here by the
    used columns reaching all the way across the band rather than stopping
    at 6/7 of it."""
    import json as jsonlib
    from pathlib import Path

    import mido

    from osmose.core.state import patch_from_dump
    from osmose.wire.dump import decode

    capture = (Path(__file__).parent / "fixtures"
               / "config-dump-alpha.json")
    dump = decode([mido.Message.from_bytes(b)
                   for b in jsonlib.loads(capture.read_text())])
    surface.models.current.set_patch(patch_from_dump(dump))

    surface.models.view.page = "points"
    surface.models.matrix.setInfoMode("config")
    run_for(0.1)

    band = probe.named(surface.matrix_window, "matrixConfigBand")
    columns = [c for c in band.childItems() if c.property("index") is not None]
    visible = [c for c in columns if c.isVisible()]

    used = band.property("usedColumns")
    assert used == len(visible)
    assert used < len(columns), (
        "this fixture is meant to leave at least one column empty, or the "
        "test proves nothing about the bug it guards")

    rightmost = max(c.x() + c.width() for c in visible)
    assert rightmost > band.width() * 0.9, (
        f"the {used} used columns only reach {rightmost:.0f}px of the "
        f"{band.width():.0f}px band — they are still being divided by the "
        f"full column count ({len(columns)}) instead of the used one")
    surface.assert_quiet()


def test_NOTHING_on_the_matrix_editor_is_under_the_finger_minimum(surface):
    """A SWEEP OF THE WHOLE BAND, and not of the cells alone.

    The patch detail's own sweep (`test_modals.py`) walks whatever view is up,
    and this one is hidden while the curated page is — so without this the
    editor has no finger-minimum gate at all. It is a fresh page with no
    inherited exemptions, so the minimum is asserted outright: the two the
    patch detail tolerates are v1's, and nothing here is.

    28px in the SMALLER dimension, measured both ways rather than assuming
    which. A cell is 93 x 28, so the height is the one that could fail — and it
    did, at 26, because a 1px inset that looked tidier put the two spare pixels
    in a gutter belonging to no item at all.
    """
    band = open_the_grid(surface)

    def sweep(what, floor):
        inside = [item for item, _h in tap_targets(surface.matrix_window)
                  if _under(band, item)]
        # A FLOOR AND NOT MERELY `assert inside`. The band beneath carries six
        # targets of its own in both states, so a palette that rendered NO
        # swatches at all would still hand this a non-empty list and the whole
        # measurement would hold against a page that is not there. That is the
        # tag-chip trap, the empty-library trap and the empty-patch trap, in
        # the fourth place; the cheap defence is a number.
        assert len(inside) >= floor, (
            f"only {len(inside)} targets on {what}, expected at least {floor} "
            f"— the sweep is measuring something that did not render")
        small = [(item.objectName() or item.metaObject().className().split("_")[0],
                  item.width(), item.height())
                 for item in inside if min(item.width(), item.height()) < 28]
        assert not small, (
            f"{len(small)} target(s) on {what} are under the 28px finger "
            f"minimum: {small}")

    sweep("the matrix editor", floor=60)

    # ...AND AGAIN WITH THE VALUE PALETTE UP, which is the SAME TRAP one level
    # on. A sweep only covers what the fixture populates, and the palette is a
    # STATE of this page rather than a page of its own — so every count, every
    # measurement and every press check above holds against a rectangle the
    # palette is about to replace with seventy-two different targets.
    #
    # It shares the grid's delegate deliberately, so it inherits the 93x28 that
    # was already measured. That makes this cheap and it does not make it
    # redundant: what is being asserted is that it STILL DOES, and the band
    # beneath changes with it (the right side becomes CANCEL).
    surface.models.matrix.select(13, 13)
    surface.models.matrix.beginPick()
    run_for(0.05)
    assert surface.models.matrix.picking, "the palette did not open"
    sweep("the value palette", floor=60)

    # ...AND THE HELP VIEW, the third state of this page. Help carries few
    # targets of its own — the CLOSE, the navigator, whatever the band shows —
    # so its floor is small; what the sweep is for there is the minimum on
    # the controls it DOES offer. (The dock state is gone: VERIFY and HELP
    # live on the HERO ROW now, which is outside this band — the named test
    # below measures them, because a sweep scoped to the band cannot.)
    surface.models.matrix.cancelPick()
    surface.models.matrix.beginHelp()
    run_for(0.05)
    assert surface.models.matrix.helping, "the help view did not open"
    sweep("the help view", floor=2)
    surface.models.matrix.cancelHelp()
    run_for(0.05)
    surface.assert_quiet()


def test_every_target_on_the_matrix_editor_REACTS_to_being_pressed(surface):
    """There is no cursor and no hover, and the surface hides the pointer — so
    a press highlight is the only confirmation a tap landed on what it was
    aimed at.

    `test_header.py`'s sweep covers the SURFACE, with no modal open, so nothing
    reached this page. The navigator is the one that needed saying out loud:
    its obvious feedback is the window jumping to your finger, which is no
    feedback at all for a tap that lands where the window already is.

    ─── `id()` IS NOT AN IDENTITY UNLESS THE WRAPPER IS HELD ────────────────

    This sweep spent its whole life pressing THREE of the page's ~95 targets,
    two hundred times. `tap_targets()` builds a fresh PySide wrapper per walk,
    the previous list was dropped at the end of the round, and CPython recycled
    the addresses — so `seen` referred to objects that no longer existed and
    `todo[0]` handed back the same control until the round cap fired. The
    `pressed >= 2 + WINDOW` floor was satisfied by the repeats: a floor that
    counts presses rather than DISTINCT TARGETS cannot tell a sweep from a
    loop, which is exactly how three sweeps hid this. `kept` is the repair —
    holding the reference is what makes shiboken return the same wrapper, and
    it is the only reason `id()` means anything here. Same fault, same fix,
    same MEASURED numbers as `test_press.py`.

    ─── AND A CELL BELOW THE FOLD IS PRESSED WHERE A FINGER WOULD PRESS IT ──

    The grid is a Flickable: a preset using more than `VISIBLE_ROWS` source
    rows puts the rest below the fold, present in the scene graph, clipped,
    and unhittable at their unscrolled `mapToScene` position — pressing there
    lands on whatever is under the band. The first run of the repaired sweep
    reported a whole row of cells as inert on exactly this, and they were not
    inert, they were OFF SCREEN: `handler.pressed` never went true, which is
    a press that missed and not a control that failed to answer. (It also
    found the fold itself 10px too high — the Modal clamp bug, fixed where it
    was found; `probe_grid_geometry.py` has the measurement.) `_into_view`
    scrolls the grid before the press, which is what a finger does on glass,
    and what makes "every cell" mean every cell rather than the top seven
    rows.
    """
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest

    from .surface import appearance, describe

    open_the_grid(surface)
    matrix = surface.models.matrix
    # SEEDED TO exactly `VISIBLE_ROWS` (nine, since 2026-08-07): the default
    # fixture's `sample_cells()` uses only eight of the seventeen source
    # rows, one short of the floor this sweep asserts below, so the
    # coverage assertion would overshoot what is actually on screen without
    # this — the same "seed another row" instruction every other test in
    # this file that provokes the fold already follows.
    matrix.set_cells({**sample_cells(), (9, 20): Cell(value=46)})
    # THE PALETTE IS SWEPT TOO — see the finger-minimum test above for why the
    # grid state alone is not the page. `beginPick` before the walk rather than
    # a second walk after it, because the two states share a rectangle and the
    # re-walk below would rediscover the grid's cells the moment anything
    # cancelled the pick. (The first swatch pressed COMMITS and shuts the
    # palette — `setValue` closes on the way out, deliberately — so the
    # palette contributes one press and the grid state the rest; the palette's
    # geometry has its own sweep above, and its delegate IS the grid's.)
    matrix.select(13, 13)
    matrix.beginPick()
    run_for(0.05)
    inert, pressed, seen, kept = [], 0, set(), []
    # A connected address to fall back on. The sweep's own presses disconnect
    # the selection — see below — and any connected cell that is not the one
    # the palette poisons will do.
    spare = next(rc for rc, cell in sample_cells().items()
                 if cell.value != 0 and rc != (13, 13))

    # RE-WALKED EVERY ROUND, and that is not caution. A TEST THAT PRESSES REAL
    # THINGS CHANGES REAL STATE: pressing the navigator moves the window, which
    # hands the grid's Repeater a brand-new model, which DESTROYS every cell
    # delegate — and the next `parentItem()` on one raises `Internal C++ object
    # already deleted` from a walk that has nothing to do with the press.
    # `test_press.py`'s sweep has the same loop for the same reason.
    for _round in range(250):
        # RESTORED FIRST, every round, like `test_press.py` restores the page:
        # the first swatch the walk meets is the palette's `matNC` — REMOVE —
        # so pressing it DISCONNECTS the selected point, and MUTE and STEP sit
        # under `enabled: band.point.connected`. Left alone, the sweep then
        # presses two segments and two step keys it disabled itself and files
        # all four as inert — which its first full run did. Pressing an EMPTY
        # grid cell does the same thing legitimately. Disabled targets are NOT
        # skipped, on purpose: a control wrongly disabled must fail this sweep
        # loudly, not be stepped over the way the fixture's unset address once
        # hid RESTORE. The sweep's job is to keep ITS OWN presses from being
        # the thing that disabled them.
        if not matrix.picking and not matrix.selected["connected"]:
            matrix.select(*spare)
            run_for(0.006)
        # ...AND A PRESSED CELL ARMS A DEFERRED PICKER-OPEN as of 2026-08-03
        # (`cellTapped`, `DOUBLE_TAP_S`), which would fire at an arbitrary
        # later round and swap the grid for the palette under the walk — the
        # sweep's own presses changing the sweep's own state, the exact shape
        # the restore above exists for. A programmatic select cancels the
        # pending open even when the address is unchanged, so this drains it.
        if matrix.tap_pending:
            matrix.select(*spare)
        # THE MODE BAND NO LONGER LIVES IN THIS SCOPE, 2026-08-07: it moved
        # off `MatrixEditor.qml`'s own corner (`matrixModeToggle`, one
        # button, INSIDE `band`) to `MatrixPage.qml`'s nav band
        # (`matrixModeBand`'s three items, a SIBLING of `detailPointsBand`,
        # never a descendant) — so a walk scoped to `band` cannot reach it
        # at all any more, and the restore-guards this file used to need for
        # it are gone with it.
        #
        # ...BUT `MatrixPointBand`'s OWN PAGE CLUSTER TOOK ITS PLACE AS THE
        # SAME FAULT, since RESET/HELP/PARK arrived INSIDE `band` the same
        # day (they used to sit on `matrixPageHeader`, also a sibling). HELP
        # and PARK are the disruptive two: each swaps the grid's whole
        # rectangle for the help view or the stash list, exactly what
        # CONFIG/FORMULAS used to do from the corner. Restored
        # FIRST, same discipline: the press still counts (it fired and
        # changed the page), only the WALK stays on the grid.
        if matrix.helping:
            matrix.cancelHelp()
            run_for(0.006)
        if matrix.stashing:
            matrix.cancelStash()
            run_for(0.006)
        band = probe.named(surface.matrix_window, "detailPointsBand")
        # THE WALK IS SCOPED TO THE BAND. `tap_targets(window)` walks the whole
        # surface — thousands of items — once per press, and everything this
        # sweep may press is under the band by definition. At ~200 presses the
        # difference is most of the test's wall time.
        #
        # `detailRestore` (RESET) IS EXCLUDED, DELIBERATELY, unlike HELP and
        # PARK above: it has no `beginX`/`cancelX` pair to restore FROM —
        # tapping it calls `Library.selectPreset` straight away, a full
        # preset reload that would invalidate this fixture's own cells out
        # from under the rest of the walk, with nothing this loop could do
        # to put them back. `current.canRestore` is `True` on this fixture
        # (RESET must be genuinely reachable, not accidentally disabled —
        # see `test_NOTHING_on_the_matrix_editor_is_under_the_finger_
        # minimum` and the RESET-specific tests below for its own coverage),
        # so it is a live target and the one this sweep must never fire.
        todo = [(i, h) for i, h in _targets_under(band) if id(i) not in seen
                and i.objectName() != "detailRestore"]
        if not todo:
            break
        item, _handler = todo[0]
        # HELD, not merely noted — see the docstring.
        seen.add(id(item))
        kept.append(item)

        # DESCRIBED AND READ WHILE IT IS STILL ALIVE. A press can destroy its
        # own target — a swatch shuts the palette it is part of — and both
        # `describe` and `appearance` walk the item, so building the failure
        # message afterwards raises `Internal C++ object already deleted` from
        # the reporting rather than from the thing reported on. Worse than the
        # raise: a destroyed item's `before` compares equal to its `during`,
        # so the sweep would file a perfectly responsive control as INERT.
        try:
            grid = probe.named(surface.matrix_window, "matrixGrid")
            if (grid is not None and _under(grid, item)
                    and _into_view(grid, item)):
                run_for(0.006)
            at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
            point = QPoint(int(at.x()), int(at.y()))
            if not (0 <= point.x() < surface.matrix_window.width()
                    and 0 <= point.y() < surface.matrix_window.height()):
                continue
            label = describe(item)
            before = appearance(item)
            QTest.mousePress(surface.matrix_window, Qt.LeftButton, Qt.NoModifier, point)
            # ONE FRAME, NOT TWENTY MILLISECONDS — `freeze_animations()` zeroes
            # every Theme duration, so a press highlight is a binding
            # re-evaluation. `test_press.py` measured the difference at scale.
            run_for(0.006)
            during = appearance(item)
            QTest.mouseRelease(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                               point)
            run_for(0.006)
        except RuntimeError:
            # Destroyed by its own press. The reaction it was pressed for is
            # covered by the named model tests; what this sweep must not do is
            # accuse it of being inert.
            continue
        pressed += 1
        if before == during:
            inert.append(label)

    # COVERAGE IS ASSERTED, NOT ASSUMED — AND IT COUNTS DISTINCT TARGETS,
    # because `seen` holds now and each item is pressed exactly once. The page
    # is one navigator, one swatch (the press that shuts the palette), a cell
    # per address in the window — `WINDOW` columns of at least `VISIBLE_ROWS`
    # rows for any patch this fixture seeds — and the band's own controls.
    assert pressed >= 2 + patch_points.WINDOW * patch_points.VISIBLE_ROWS, (
        f"only {pressed} DISTINCT targets were pressed — the sweep is not "
        f"sweeping. The grid alone is {patch_points.WINDOW} columns of "
        f"{patch_points.VISIBLE_ROWS}+ rows; if this dropped, either the page "
        f"stopped rendering or `seen` stopped identifying items.")
    assert not inert, (
        f"{len(inert)} target(s) look identical while held: {sorted(inert)}")
    surface.assert_quiet()


def _targets_under(band):
    """`tap_targets`, scoped to one subtree — same rules, fraction of the walk."""
    found = []
    for item in descend(band, lambda c: True):
        if not (item.isVisible() and item.width() > 1 and item.height() > 1):
            continue
        for child in item.children():
            if "TapHandler" in child.metaObject().className():
                found.append((item, child))
                break
    return found


def _into_view(flick, item) -> bool:
    """Scroll a Flickable so `item` sits inside its viewport — the finger's
    flick, done by arithmetic. Returns whether anything moved.

    `mapToItem` goes through the `contentItem`, so the answer already includes
    `contentY`; the correction is whatever of the item still hangs outside.
    """
    from PySide6.QtCore import QPointF

    origin = item.mapToItem(flick, QPointF(0, 0))
    shown = flick.property("contentY")
    if origin.y() < 0:
        flick.setProperty("contentY", shown + origin.y())
        return True
    if origin.y() + item.height() > flick.height():
        flick.setProperty(
            "contentY", shown + origin.y() + item.height() - flick.height())
        return True
    return False


def _under(item, target) -> bool:
    """Is `target` inside `item`'s subtree?"""
    walk = target
    while walk is not None:
        if walk is item:
            return True
        walk = walk.parentItem()
    return False


def test_a_tap_on_a_cell_reaches_the_model(surface):
    """The last link, and it is the one a geometry test cannot see."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    band = open_the_grid(surface)
    matrix = surface.models.matrix
    assert matrix.hasSelection is False

    cell = cells_in(band)[0]
    centre = cell.mapToScene(
        cell.boundingRect().center()).toPoint()
    QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                     QPoint(int(centre.x()), int(centre.y())))
    run_for(0.05)

    assert matrix.hasSelection is True, (
        "tapping a cell selected nothing — the handler is on the item and the "
        "signal is on the model, and this is the join between them")
    surface.assert_quiet()


################################################################################
# The tap, arbitrated: single opens the picker, double clears
################################################################################
#
# `Matrix.cellTapped` owns the single/double window (`DOUBLE_TAP_S`), and the
# tests drive the MACHINE rather than the wall clock: `flushTap()` is the seam
# that fires a pending open synchronously, for the reason `randomOverride`
# exists in the saver — assert the pool, never a sample.

def test_a_single_tap_SELECTS_NOW_and_opens_the_picker_on_the_timer(surface):
    """The selection answers on the tap's own frame — the accent and the band
    are the immediate feedback — and only the picker's opening waits out the
    double-tap window."""
    open_the_grid(surface)
    matrix = surface.models.matrix

    matrix.cellTapped(13, 13)
    assert matrix.selected["row"] == 13 and matrix.selected["col"] == 13, (
        "the first tap did not select on its own frame")
    assert not matrix.picking, (
        "the picker opened on the first tap — a double tap's second half "
        "would land on a swatch and commit a value nobody chose")
    assert matrix.tap_pending, "no picker-open is pending after a single tap"

    matrix.flushTap()
    assert matrix.picking, "the deferred open never happened"
    assert not matrix.tap_pending
    surface.assert_quiet()


def test_a_double_tap_on_a_POPULATED_cell_clears_it_and_opens_nothing(surface):
    """The clear is the same `ccMatVal` 0 the picker's CLEAR swatch sends —
    a shortcut, not a second mechanism — and it ships without a confirm
    guard, argued in the spec: a recall of the same preset undoes any matrix
    edit (measured), and the edit is drawn and read back within 10 s."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    wired = next(rc for rc, cell in sample_cells().items() if cell.value != 0)

    valued = []
    matrix.valueRequested.connect(
        lambda r, c, v, hi, lo: valued.append((r, c, v, hi, lo)))

    matrix.cellTapped(*wired)
    matrix.cellTapped(*wired)

    assert valued == [(wired[0], wired[1], 0, 0, 0)], (
        "the second tap did not clear the cell with matNC")
    assert not matrix.picking, (
        "the picker opened anyway — the double tap must consume the pending "
        "single, or the palette lands under the finger that just cleared")
    assert not matrix.tap_pending
    surface.assert_quiet()


def test_a_double_tap_on_a_BLANK_cell_just_opens_the_picker_sooner(surface):
    """Clearing nothing is a no-op, so the only thing a fast second tap on an
    empty cell can mean is impatience — it opens at once instead of waiting
    out the window."""
    open_the_grid(surface)
    matrix = surface.models.matrix

    valued = []
    matrix.valueRequested.connect(
        lambda r, c, v, hi, lo: valued.append((r, c, v, hi, lo)))

    matrix.cellTapped(0, 59)
    matrix.cellTapped(0, 59)

    assert valued == [], "a double tap on a blank cell sent a write"
    assert matrix.picking, (
        "a second tap on a blank cell did not open the picker")
    surface.assert_quiet()


def test_a_second_tap_on_a_DIFFERENT_cell_is_a_new_single_and_never_clears(surface):
    """The failure mode of a shaky double tap must be a moved selection, not a
    lost connection — a second tap that wanders to a neighbour re-selects and
    restarts the window."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    wired = iter(rc for rc, cell in sample_cells().items() if cell.value != 0)
    first, second = next(wired), next(wired)

    valued = []
    matrix.valueRequested.connect(
        lambda r, c, v, hi, lo: valued.append((r, c, v, hi, lo)))

    matrix.cellTapped(*first)
    matrix.cellTapped(*second)

    assert valued == [], (
        "a tap on a different cell cleared something — two taps are a double "
        "only at ONE address")
    assert (matrix.selected["row"], matrix.selected["col"]) == second
    assert matrix.tap_pending, (
        "the second cell's own picker-open is not pending — a moved finger is "
        "a new single tap")
    surface.assert_quiet()


def test_aiming_the_navigator_cancels_a_pending_picker_open(surface):
    """A finger that has moved on to the navigator is navigating, and a
    palette that opened under its next tap would be the modal-under-the-finger
    fault. A programmatic `select` cancels for the same reason — `wiring`
    selects on adoption and the sweeps select to restore, and both want the
    state they asked for and not the state a 300 ms timer was about to make."""
    open_the_grid(surface)
    matrix = surface.models.matrix

    matrix.cellTapped(13, 13)
    assert matrix.tap_pending
    matrix.showColumn(30)
    assert not matrix.tap_pending, (
        "the navigator moved the window with a picker-open still armed")
    assert not matrix.picking

    matrix.cellTapped(13, 28)
    assert matrix.tap_pending
    matrix.select(0, 59)
    assert not matrix.tap_pending, (
        "a programmatic select left a tap's picker-open armed over it")
    surface.assert_quiet()


def test_a_REAL_double_tap_through_the_glass_reaches_the_clear(surface):
    """The QML join, once, with real events — everything above drives the
    model directly, and a model test can never tell you the model is connected
    to anything. Two clicks inside `DOUBLE_TAP_S` on a populated cell must
    come out as one matNC."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    band = open_the_grid(surface)
    matrix = surface.models.matrix

    valued = []
    matrix.valueRequested.connect(
        lambda r, c, v, hi, lo: valued.append((r, c, v, hi, lo)))

    # A populated cell that is actually drawn in the resting window.
    target = next(c for c in cells_in(band)
                  if c.property("connected") is True)
    at = target.mapToScene(target.boundingRect().center()).toPoint()
    point = QPoint(int(at.x()), int(at.y()))
    QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier, point)
    QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier, point)
    run_for(0.05)

    assert len(valued) == 1 and valued[0][2] == 0, (
        f"two clicks inside the window produced {valued!r}, not one clear — "
        f"the TapHandler is not reaching cellTapped, or the window is shorter "
        f"than two synthetic clicks")
    surface.assert_quiet()


################################################################################
# The help view and the dock
################################################################################

def test_HELP_takes_the_grid_rectangle_and_says_what_the_axes_are(surface):
    """The rectangle's third occupant, beside the palette, for the palette's
    own reason. The content is transcription: the vendor's tables already say
    POSITION where the header stops speaking, so `Bank A, column 2` is the
    honest note for `cA2` and nothing invents in Haken's voice."""
    open_the_grid(surface)
    matrix = surface.models.matrix

    grid = probe.named(surface.matrix_window, "matrixGrid")
    help_view = probe.named(surface.matrix_window, "matrixHelp")
    assert grid.isVisible() and not help_view.isVisible()

    matrix.beginHelp()
    run_for(0.05)
    assert help_view.isVisible() and not grid.isVisible(), (
        "HELP did not take the grid's rectangle")

    texts = [str(item.property("text") or "")
             for item in descend(help_view, lambda i: True)]
    assert any("1st Direct Row" in t for t in texts), (
        "the rows are not explained in the vendor's words")
    # The window opens on the capture's busiest columns, which include the
    # bank section — where the header is silent and the note is a position.
    matrix.showColumn(30)          # the A bank, mid-matrix
    run_for(0.05)
    texts = [str(item.property("text") or "")
             for item in descend(help_view, lambda i: True)]
    assert any("Bank A, column" in t for t in texts), (
        "a column the header declines to annotate does not fall back to its "
        "position — either the help invents, or the bank is out of view")

    matrix.cancelHelp()
    run_for(0.05)
    assert grid.isVisible() and not help_view.isVisible()
    surface.assert_quiet()


def test_the_help_is_TWO_columns_and_the_scroll_is_still_reachable(surface):
    """"Make the help two column" — sources left, destinations right, split
    on the `group` each entry carries, scrolling as ONE Flickable because
    they are one table of facts.

    THE SECOND ASSERTION IS THE ONE THAT DIES QUIETLY. Two columns roughly
    halves the travel (748px of single column → 434), and if it had REMOVED
    the overflow, `matrixHelpHint`'s `needed` guard would never again be true
    — an assertion about the hint appearing would then hold against a
    condition that stopped being reachable, which is the exact shape this
    project has been bitten by (`test_nothing_is_dropped_silently`). So the
    overflow is pinned as still real: seventeen source rows do not fit an
    eight-row rectangle, in any number of columns that keeps the type.
    """
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.beginHelp()
    run_for(0.05)

    help_view = probe.named(surface.matrix_window, "matrixHelp")
    lanes = [c for c in help_view.property("contentItem").childItems()
             if c.metaObject().className().startswith("QQuickColumn")]
    assert len(lanes) == 2, (
        f"the help lays out {len(lanes)} columns, not two")
    left, right = sorted(lanes, key=lambda c: c.x())
    assert right.x() >= left.x() + left.width(), (
        "the two help columns overlap")
    # Sources left, destinations right — identified by CONTENT rather than
    # by the old height comparison, which stopped being an identity proxy
    # when the FORMULA FIELDS section (16 topics) joined the right lane
    # 2026-08-09 and made it the taller one.
    def texts_in(lane):
        return [str(i.property("text") or "")
                for i in descend(lane, lambda x: True)]

    assert any("THE SOURCE ROWS" in t for t in texts_in(left)), (
        "the left lane does not hold the sources — the lanes have swapped "
        "sides or lost entries")
    assert any("THE DESTINATION COLUMNS" in t for t in texts_in(right)), (
        "the right lane does not hold the destinations — the lanes have "
        "swapped sides or lost entries")

    # The overflow, still real, and the hint drawn for it.
    assert help_view.property("contentHeight") > help_view.height(), (
        "the help now fits its rectangle — the scroll hint below can never "
        "appear again; if this is deliberate, retire the hint AND this test "
        "together")
    hint = probe.named(surface.matrix_window, "matrixHelpHint")
    assert hint.isVisible(), (
        "the help overflows and its scroll hint is not drawn")

    matrix.cancelHelp()
    surface.assert_quiet()


def test_the_help_documents_the_VALUES_and_the_PAGES(surface):
    """"Document the values in the help ... also add in the help info on how
    the various fx, eq, output, voice, assign, and playing map to the
    matrix." Two new sections, both rendered, and the content honours the
    same discipline as the axes: the header's names, the poke ids the
    shipped map states, and the one fact that joins the grid to the macro
    row — a macro reaches the patch THROUGH a formula's X/Y/Z inputs.

    THE PAGES SECTION'S LOAD-BEARING SENTENCE IS A DISTINCTION: none of the
    pages writes a patch point, and two of the three routes are called
    "matrix". The assertion pins the words that carry it.
    """
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.beginHelp()
    run_for(0.05)

    help_view = probe.named(surface.matrix_window, "matrixHelp")
    texts = [str(item.property("text") or "")
             for item in descend(help_view, lambda i: True)]
    assert any("THE VALUES" in t for t in texts), (
        "the help does not document the values")
    assert any("THE PAGES" in t for t in texts), (
        "the help does not say how the pages reach the instrument")
    assert any("ONE macro knob" in t for t in texts), (
        "the fact that joins the macros to the patch — a macro moves every "
        "cell naming its formula — is not in the help")
    assert any("no page below writes a cell" in t for t in texts), (
        "the distinction the pages section exists for — nothing on a page is "
        "a patch point — is not stated")
    assert any("poke 62" in t for t in texts), (
        "the FX algorithm's stream-20 id is not stated — the per-page ids "
        "are the concrete instance the three-routes explanation rests on")

    # ...and the value topics wear the palette's own colours: A .. V in the
    # tone family, A′ .. V′ in tone_prime — the same two-bank statement the
    # picker's swatches make, in the place that explains it.
    def name_colour(name):
        item = next(i for i in descend(help_view, lambda x: True)
                    if str(i.property("text") or "") == name)
        return item.property("color").name().lower()

    assert name_colour("A .. V") != name_colour("A′ .. V′"), (
        "the two formula banks read identically in the help — tone_prime is "
        "not reaching the topic rows")

    matrix.cancelHelp()
    surface.assert_quiet()


def test_help_from_the_PICKER_leads_with_the_values(surface):
    """The reorder is the origin's: a reader who left the palette is asking
    what a letter means, so the VALUES section tops the right lane there —
    and from the grid the destinations keep the top, because that reader is
    asking about the columns in view. `help_entries`' `values_first`, fed
    from the same flag that makes CLOSE return to the picker."""
    open_the_grid(surface)
    matrix = surface.models.matrix

    def order():
        entries = matrix.helpEntries
        groups = [e["group"] for e in entries]
        return groups.index("value"), groups.index("col")

    matrix.beginHelp()
    value_at, col_at = order()
    assert col_at < value_at, (
        "help from the GRID leads with the values — the columns in view are "
        "that reader's question")
    matrix.cancelHelp()

    matrix.select(13, 13)
    matrix.beginPick()
    matrix.beginHelp()
    value_at, col_at = order()
    assert value_at < col_at, (
        "help from the PICKER buries the values under twelve destination "
        "columns — the reader left a palette of letters to ask about one")
    matrix.cancelHelp()
    assert matrix.picking, "the detour stopped returning to the picker"
    surface.assert_quiet()


def test_the_PICKER_takes_the_whole_panel_and_the_swatches_grow(surface):
    """"On the value picker, remove the hero and navigator, making the tap
    targets bigger." The page's own header (`matrixPageHeader`, the grid's
    hero-row equivalent since 2026-08-06) and the navigator COLLAPSE — height
    and all, because the bands below anchor to them and `visible: false`
    alone would leave their pixels as holes — and the freed height goes into
    the swatches: 38px tall against the grid cell's 28.

    THE WAY OUT IS ASSERTED HERE because the picker deletes every other one:
    `matrixPageHeader`'s own tools (VERIFY, HELP, PARK, ADD, RESET) go with
    it, so the window's own × (`matrixWindowClose`, `MatrixWindowChrome.qml`)
    is the only exit — the band's own CANCEL button is gone as of 2026-08-09
    — and a picker you cannot leave is worse than one with small swatches.
    UNLIKE the old modal, this page's own header — the tab strip, the
    wordmark — stays up and enabled: MATRIX is a page now, not a modal, so
    nothing needs `ViewState.modal` to cover the rest of the surface while a
    value is mid-choice.
    """
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(13, 13)
    matrix.beginPick()
    run_for(0.05)

    editor = probe.named(surface.matrix_window, "detailPointsBand")
    navigator = probe.named(surface.matrix_window, "matrixNavigator")
    page_header = probe.named(surface.matrix_window, "matrixPageHeader")
    assert not navigator.isVisible() and navigator.height() == 0, (
        "the navigator is still spending its 28px over the palette")
    assert not page_header.isVisible() and page_header.height() == 0, (
        "the page's own header is still up over the palette — its tools "
        "(VERIFY, HELP, PARK, ADD, RESET) have no business over a half-made "
        "choice")

    # The swatches, measured rather than believed. Every one ≥ 38px tall.
    cells = [c for c in descend(editor, lambda i: True)
             if c.objectName() == "matrixCell" and c.isVisible()]
    assert len(cells) >= 60, (
        f"only {len(cells)} swatches on the palette — it did not render")
    small = [c for c in cells if c.height() < 38]
    assert not small, (
        f"{len(small)} swatch(es) are under the 38px the freed bands pay "
        f"for — first at {small[0].height():.0f}px")

    # The only exit, present and finger-sized.
    close = probe.named(surface.matrix_window, "matrixWindowClose")
    assert close.isVisible() and close.height() >= 28, (
        "the window's × is missing or too small — and it is the ONLY way "
        "out with the page's own header collapsed")

    # ...and leaving through it puts the whole page back.
    matrix.cancelPick()
    run_for(0.05)
    assert navigator.isVisible() and navigator.height() == 28
    assert page_header.isVisible() and page_header.height() > 0, (
        "cancelling the pick did not bring the page's own header back")
    surface.assert_quiet()
    """One rectangle, one occupant — both up would draw whichever is later in
    the file over the other with nothing saying so."""
    open_the_grid(surface)
    matrix = surface.models.matrix

    matrix.select(13, 13)
    matrix.beginPick()
    assert matrix.picking
    matrix.beginHelp()
    assert matrix.helping and not matrix.picking, (
        "HELP opened over the palette instead of replacing it")

    matrix.beginPick()
    assert matrix.picking and not matrix.helping, (
        "the palette opened over the help view instead of replacing it")
    surface.assert_quiet()


def test_VERIFY_and_HELP_live_on_the_hero_row_and_only_on_the_matrix_view(surface):
    """The dock lasted one afternoon. The owner: "because that row isn't
    hidden ever, expand the ... items into the menubar" — so VERIFY and HELP
    sit beside the view segments, visible whenever the MATRIX view is up and
    on no other view, where each would be a button about something not on
    screen. MUTE stays on the band: it is a per-point edit like the value,
    not a page tool.

    "THE HERO ROW" IS `matrixPageHeader` NOW, and "the matrix view" is
    `ViewState.page === "points"` — MATRIX left `PatchDetail`'s own
    PRESET/CONFIG strip entirely 2026-08-06 for a page of its own, and VERIFY/
    HELP/PARK/ADD/RESET moved with it. "On no other view" is therefore tested
    by leaving the PAGE, not by switching `infoView` (a wholly separate
    property, on the unrelated `InfoView` screen, that has no bearing on
    whether these five are drawn).

    HELP IS A TOGGLE — it opens the help view and, while help is up, closes
    it — because a labelled button that stops answering while its subject is
    on screen reads as broken. The band's CLOSE stays as the second way out,
    for symmetry with the palette's CANCEL.

    Both are measured against the finger minimum HERE because the band sweep
    cannot see them: they are outside `detailPointsBand`, which is the whole
    reason this is a named test rather than a floor.
    """
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(13, 13)
    run_for(0.05)

    verify = probe.named(surface.matrix_window, "matrixVerify")
    help_button = probe.named(surface.matrix_window, "matrixHelpButton")
    mute = probe.named(surface.matrix_window, "matrixMute")
    assert verify.isVisible() and help_button.isVisible(), (
        "the matrix view is up and its two hero-row tools are not")
    assert mute.isVisible(), "MUTE left the band; it is a per-point edit"
    for item in (verify, help_button):
        assert min(item.width(), item.height()) >= 28, (
            f"{item.objectName()} is {item.width():.0f}x{item.height():.0f}, "
            f"under the 28px finger minimum")

    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    at = help_button.mapToScene(help_button.boundingRect().center()).toPoint()
    QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                     QPoint(int(at.x()), int(at.y())))
    run_for(0.05)
    assert matrix.helping, "the HELP button did not open the help view"

    QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                     QPoint(int(at.x()), int(at.y())))
    run_for(0.05)
    assert not matrix.helping, (
        "HELP does not toggle — while help is up the button answered nothing")

    # ...and off the MATRIX page all three (VERIFY, HELP, RESET) are gone —
    # WITH THE WHOLE WINDOW THEY LIVE ON, since 2026-08-07. `reset`'s own
    # QML `visible` property never changes (nothing in `MatrixPage.qml`
    # reads which window is mapped), so the fact that answers "off the
    # matrix page" now is the WINDOW's own visibility, not the item's —
    # `MatrixWindowRouter` is what the owner's "always closeable... more
    # space" redesign put in charge of that.
    reset = probe.named(surface.matrix_window, "detailRestore")
    assert reset.isVisible(), "RESET is missing from the matrix page"
    assert surface.matrix_window.isVisible(), "the matrix window is not up"
    surface.models.view.go("fx")
    run_for(0.05)
    assert not surface.matrix_window.isVisible(), (
        "the matrix tools are reachable off the matrix page — the window "
        "carrying VERIFY/HELP/RESET is still mapped")
    assert surface.window.isVisible(), (
        "the main window did not come back when the matrix window closed")

    # RE-READ, on InfoView's own strip, is unconditional across all three
    # tabs — VERIFY subsumed it on the matrix page (same ~605-message read,
    # plus the judgement) and nowhere else this button could ever have
    # shown it.
    surface.models.view.infoOpen = True
    run_for(0.05)
    reread = probe.named(surface.window, "detailReread")
    assert reread.isVisible(), "RE-READ is missing from the curated view"
    surface.assert_quiet()


def test_a_preset_change_shuts_the_picker_and_the_help(surface):
    """`reopen` is the preset boundary, and every piece of view state that
    described the OLD preset's editing session goes with it — the same rule
    that already drops the selection and the write verdict."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.cellTapped(13, 13)
    matrix.beginHelp()

    matrix.reopen()
    assert not matrix.helping and not matrix.picking, (
        "a preset change left the previous preset's rectangle state up")
    assert not matrix.tap_pending
    surface.assert_quiet()


def test_HELP_from_the_picker_is_a_DETOUR_that_returns_to_it(surface):
    """"Add help to the value picker" — the hero row's HELP collapses with the
    hero, so the band grows its own while picking, and the picker is exactly
    where somebody meets a letter they cannot name.

    CLOSING THE HELP RETURNS TO THE PICKER, which is the half that makes it a
    detour rather than an exit: a reader who left a half-made choice to ask
    what `E` means comes back to it, selection intact. Entered from the GRID,
    the same CLOSE goes back to the grid — the origin decides, once, and a
    later help session must not inherit it.
    """
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(13, 13)
    matrix.beginPick()
    run_for(0.05)

    # The band's own HELP, pressed through the glass.
    help_button = probe.named(surface.matrix_window, "matrixPickHelp")
    assert help_button.isVisible(), "the picker's band offers no HELP"
    assert min(help_button.width(), help_button.height()) >= 28
    at = help_button.mapToScene(help_button.boundingRect().center()).toPoint()
    QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                     QPoint(int(at.x()), int(at.y())))
    run_for(0.05)
    assert matrix.helping and not matrix.picking, (
        "HELP on the picker's band did not swap the rectangle for the help")

    # ...and CLOSE puts the picker back, with the selection it was aimed at.
    matrix.cancelHelp()
    run_for(0.05)
    assert matrix.picking, (
        "closing a help entered from the picker went to the grid — the "
        "half-made choice is gone and so is the reason the reader left it")
    assert (matrix.selected["row"], matrix.selected["col"]) == (13, 13)

    # The origin is consumed: help from the GRID closes to the grid.
    matrix.cancelPick()
    matrix.beginHelp()
    matrix.cancelHelp()
    assert not matrix.picking, (
        "a help session entered from the grid reopened the picker — the "
        "origin flag is sticky and it must be consumed per session")
    surface.assert_quiet()


def test_a_preset_change_does_NOT_resurrect_the_picker_behind_the_help(surface):
    """The return flag is view state about the OLD preset's editing session,
    so `reopen` drops it BEFORE the cancels run — the order matters, because
    `cancelHelp` is the thing that restores a picker and `reopen` calls it."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(13, 13)
    matrix.beginPick()
    matrix.beginHelp()
    assert matrix.helping

    matrix.reopen()
    assert not matrix.helping and not matrix.picking, (
        "a preset change resurrected the previous preset's picker from "
        "behind the help view")
    surface.assert_quiet()


################################################################################
# The write path, from the panel's end
################################################################################

def test_EVERY_edit_on_the_band_reaches_the_model(surface):
    """Rewritten twice now, and the name has held both times.

    First: the step keys carried no `TapHandler` until `probe_matrix_write.py
    nudge` ran on the instrument, and the test pinned the absence so the
    measurement would force the rewrite. Second, 2026-08-03: THE CELL IS THE
    CONTROL — a tap opens the picker, a double tap clears — so STEP and SET
    VALUE left the band by the owner's choice, and what the band still offers
    is MUTE, the dock, and the ways out of the palette and the help view.

    STEP LEFT THE SURFACE AND NOT THE CODE, and the second half of this test
    is what keeps that from rotting silently: `Matrix.step` must still reach
    `stepRequested`, because `ccTask` 88/89 is measured on this instrument and
    a capability the protocol work established is parked, not deleted.
    An assertion of the form "the step keys are gone" would die quietly the
    day nobody remembers what a step key was; asserting the road still runs
    is the half that stays meaningful.
    """
    band = open_the_grid(surface)
    matrix = surface.models.matrix
    view = matrix.grid
    wired = next(c for row in view["rows"] for c in row["cells"] if c["connected"])
    matrix.select(wired["row"], wired["col"])
    run_for(0.05)

    muted, stepped = [], []
    matrix.muteRequested.connect(lambda r, c, m: muted.append((r, c, m)))
    matrix.stepRequested.connect(lambda r, c, s: stepped.append((r, c, s)))

    # The one per-point control on the band: a single MUTE toggle now.
    mute = probe.named(surface.matrix_window, "matrixMute")
    assert mute is not None and mute.isVisible() and mute.isEnabled()
    assert [c for c in mute.children()
            if "TapHandler" in c.metaObject().className()], (
        "the mute toggle answers no finger")

    # The step keys are off the band — and the ROAD is still there.
    assert descend(band, lambda i: i.objectName() == "matrixStepKey") == [], (
        "the step keys are back on the band; the owner took them off on "
        "2026-08-03 — if that decision has been reversed, rewrite this test "
        "again and say so in its docstring")
    matrix.step(1)
    assert stepped == [(wired["row"], wired["col"], 1)], (
        "Matrix.step no longer reaches stepRequested — STEP was taken off the "
        "SURFACE, not out of the model; ccTask 88/89 is measured and the "
        "machinery is deliberately kept")
    surface.assert_quiet()


def test_pressing_MUTE_asks_the_engine_and_nothing_else_does(surface):
    """The last link between a finger and three messages. The toggle FLIPS the
    shown state — the cell is open, so the tap asks for a mute."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    open_the_grid(surface)
    matrix = surface.models.matrix
    view = matrix.grid
    wired = next(c for row in view["rows"] for c in row["cells"]
                 if c["connected"] and not c["muted"])
    matrix.select(wired["row"], wired["col"])
    run_for(0.05)

    asked = []
    matrix.muteRequested.connect(lambda r, c, m: asked.append((r, c, m)))

    toggle = probe.named(surface.matrix_window, "matrixMute")
    centre = toggle.mapToScene(toggle.boundingRect().center()).toPoint()
    QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                     QPoint(int(centre.x()), int(centre.y())))
    run_for(0.05)

    assert asked == [(wired["row"], wired["col"], True)], (
        "pressing MUTE did not ask for a mute of the selected cell")
    surface.assert_quiet()


def test_an_UNCONFIRMED_edit_is_DRAWN_and_the_toggle_moves(surface):
    """The bug the editor shipped with, and no test could see it.

    Pressing MUTE sent three correct messages, a verify confirmed them, and
    the control did not move — because `Matrix.selected.muted` read the cells
    a DUMP reported and this instrument acknowledges nothing, so there was no
    dump for ~10 s. Every object in the chain was right; nothing joined the
    write to the drawing.

    IT IS ASSERTED AT THE PIXELS AND NOT AT THE MODEL, deliberately. A model
    test cannot tell you the model is connected to anything — that is what
    `staleValues` taught, built correctly the whole way down and never bound at
    the top — and `engaged` is the property the fill, the border and the label
    all read, so it is the one thing the drawing is denominated in.
    """
    open_the_grid(surface)
    matrix = surface.models.matrix
    view = matrix.grid
    wired = next(c for row in view["rows"] for c in row["cells"]
                 if c["connected"] and not c["muted"])
    matrix.select(wired["row"], wired["col"])
    run_for(0.05)

    toggle = probe.named(surface.matrix_window, "matrixMute")
    assert toggle.property("engaged") is False, (
        "the cell is open, so the toggle rests disengaged before anything is "
        "written")

    # What `wiring._on_patch_write` does with `PatchWrite.pending` — the whole
    # outstanding set, restated, exactly as the event carries it.
    matrix.report_write("sent", "mute sent", (
        (wired["row"], wired["col"], wired["value"], True, 0, 0),))
    run_for(0.05)

    assert toggle.property("engaged") is True, (
        "an edit was sent and the panel still draws the cell as the device "
        "last described it — which is the whole fault: nothing else on this "
        "surface has to wait ten seconds to show what a finger just did")

    # ...AND THE DEVICE STILL WINS. An expectation is not a reading, so when
    # the readback lands and the engine drops the outstanding set, the panel
    # goes back to what was actually measured.
    matrix.report_write("disagreed", "the device disagrees about Direct1->OscFilF1")
    run_for(0.05)

    assert toggle.property("engaged") is False, (
        "the device denied the edit and the panel is still drawing it")
    surface.assert_quiet()


def test_an_outstanding_edit_reaches_the_GRID_and_the_BADGE_ignores_it(surface):
    """One fact, two pictures, and only one of them may move.

    The grid is *what is loaded right now*, so an unconfirmed edit belongs on
    it. The badge above the preset name is a claim about the STORED preset —
    it is how a sound is recognised before its name has been read — so an edit
    nobody has confirmed must not change the silhouette. `_publish_ribbon` is
    never fed from `_patch_expect` for exactly this reason.
    """
    open_the_grid(surface)
    matrix = surface.models.matrix
    view = matrix.grid
    empty = next(c for row in view["rows"] for c in row["cells"]
                 if not c["connected"])

    before = surface.models.current.ribbon
    matrix.report_write("sent", "formula A sent",
                        ((empty["row"], empty["col"], 1, False, 0, 0),))
    run_for(0.05)

    after = next(c for row in matrix.grid["rows"] for c in row["cells"]
                 if (c["row"], c["col"]) == (empty["row"], empty["col"]))
    assert after["connected"] and after["value"] == 1, (
        "a value written into an empty cell is not drawn in the grid")
    assert surface.models.current.ribbon == before, (
        "an UNCONFIRMED edit moved the patch badge — the badge is a claim "
        "about the stored preset and this edit has not been read back")
    surface.assert_quiet()


def test_an_EMPTY_cell_offers_no_mute(surface):
    """`matSetMute` on a point with no connection is a message whose effect
    nobody has measured, and an empty cell has nothing to silence.

    THE RULE MATTERS MOST ON THE PICKER, because the picker is how a
    connection is CREATED: tapping a blank cell opens it, so it is routinely
    up on a cell that is empty right now and about to stop being. MUTE is
    disabled there for the picker's WHOLE life — choosing a value is what
    closes the picker (`setValue` cancels on the way out) — and the moment a
    value commits, the grid's band offers the same toggle enabled against the
    pending connection. All three legs are one test because they are one
    rule seen at three moments.
    """
    open_the_grid(surface)          # for its effect: the grid has to be up
    matrix = surface.models.matrix
    view = matrix.grid
    empty = next(c for row in view["rows"] for c in row["cells"]
                 if not c["connected"])
    matrix.select(empty["row"], empty["col"])
    run_for(0.05)

    mute = probe.named(surface.matrix_window, "matrixMute")
    assert not mute.isEnabled(), (
        "an empty patch point offers a mute; there is nothing to mute")

    # ...and on the picker over the same empty cell, still nothing to mute.
    matrix.beginPick()
    run_for(0.05)
    assert mute.isVisible(), (
        "MUTE left the band while picking — it rides the picker since "
        "2026-08-03, disabled over an empty cell rather than hidden")
    assert not mute.isEnabled(), (
        "the picker offers a mute on a cell that holds nothing — matSetMute "
        "there is a message whose effect nobody has measured")

    # A value commits: the picker closes, and NOW the pending connection is
    # something the band can offer to mute.
    matrix.setValue(5, 0, 0)
    matrix.report_write("sent", "sent", (
        (empty["row"], empty["col"], 5, False, 0, 0),))
    run_for(0.05)
    assert not matrix.picking, "setValue left the palette up"
    assert mute.isEnabled(), (
        "a value was chosen and the pending connection still offers no mute — "
        "the enablement is reading the dump instead of the shown overlay")
    surface.assert_quiet()


def test_MUTE_rides_the_picker(surface):
    """"Put mute/unmute onto the value picker." Asserted at the pixels, and
    the EFFECT is asserted too: a reachability sweep only ever asks whether a
    control answers a finger, which is how a broken RESTORE survived from B5.

    CANCEL used to sit to MUTE's left on this same band — gone 2026-08-09,
    the owner's own words: "remove cancel and make the X return to the
    matrix." The window's own × is the one way out of the picker now (see
    `MatrixWindowChrome.qml`), so there is no second control's position to
    assert here any more.

    MUTING FROM THE PICKER DOES NOT CLOSE IT, deliberately: a mute chooses no
    value, so the half-made choice the palette holds is still being made —
    where `setValue` closes on the way out because watching the cell change
    is the whole point of committing one.
    """
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    open_the_grid(surface)
    matrix = surface.models.matrix
    wired = next(rc for rc, cell in sample_cells().items()
                 if cell.value != 0 and not cell.muted)
    matrix.select(*wired)
    matrix.beginPick()
    run_for(0.05)

    mute = probe.named(surface.matrix_window, "matrixMute")
    assert mute.isVisible() and mute.isEnabled(), (
        "MUTE is not on the picker's band over a connected cell")
    assert min(mute.width(), mute.height()) >= 28, (
        f"matrixMute is {mute.width():.0f}x{mute.height():.0f}, under the "
        f"28px finger minimum")

    # The effect: a real press sends the mute, aimed at the selected cell,
    # and the palette STAYS UP.
    asked = []
    matrix.muteRequested.connect(lambda r, c, m: asked.append((r, c, m)))
    at = mute.mapToScene(mute.boundingRect().center()).toPoint()
    QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                     QPoint(int(at.x()), int(at.y())))
    run_for(0.05)
    assert asked == [(wired[0], wired[1], True)], (
        "pressing MUTE on the picker did not ask for a mute of the selected "
        "cell")
    assert matrix.picking, (
        "muting from the picker closed it — a mute chooses no value, so the "
        "half-made choice must survive the tap")
    surface.assert_quiet()


def test_a_palette_swatch_letter_wears_its_own_hue_and_CLEAR_does_not(surface):
    """"Colorize the values editor cells/text to match the previously
    established colors" — the palette's letters take their swatch's category
    hue, HELD band (measured: worst pair 4.57:1, FRACTION on its own wash,
    against 3.1:1 for the resting band). CLEAR keeps ink — it has no
    category and a hue on the swatch that means "nothing" would be an
    invented meaning.

    THE GRID'S LETTERS: the stay-ink rule is OVERTURNED for exactly the 44
    formula values and no others, by the owner's later request the same day
    ("give slightly different colors to every letter and prime") — a formula
    letter wears its ramp colour in the grid too, while a constant or axis
    letter stays ink there and the FILLS keep colouring by destination
    column, which is the badge's own rule and did not change.
    """
    band = open_the_grid(surface)
    matrix = surface.models.matrix

    def letter(cell):
        return next(c for c in cell.childItems()
                    if c.metaObject().className().startswith("QQuickText"))

    # The grid first: destination-coloured fills; a NON-formula letter is
    # ink, a FORMULA letter wears its own ramp entry.
    non_formula = next(c for c in cells_in(band)
                       if c.property("connected")
                       and (c.property("entry") or {}).get("value", 0) > 44)
    assert letter(non_formula).property("color").name().lower() == "#eee6e0", (
        "a grid cell's NON-formula letter is tinted — only the 44 formula "
        "values took the ramp; constants and axes stay ink in the grid")
    formula_cell = next(c for c in cells_in(band)
                        if 1 <= (c.property("entry") or {}).get("value", 0) <= 44)
    grid_letter = letter(formula_cell).property("color").name().lower()
    grid_value = formula_cell.property("entry")["value"]
    assert grid_letter != "#eee6e0", (
        "a grid FORMULA letter is still ink — the per-letter ramp is not "
        "reaching the grid")

    matrix.select(13, 13)
    matrix.beginPick()
    run_for(0.05)

    swatches = {}
    by_value = {}
    for cell in cells_in(band):
        entry = cell.property("entry") or {}
        if entry.get("kind"):
            swatches.setdefault(entry["kind"], cell)
        if entry.get("value") is not None:
            by_value.setdefault(entry["value"], cell)
    # An AXIS swatch is `time`, whose held sample is #00BDFF — the generated
    # table's own value, stable because gen_hues owns it and --check runs.
    axis = letter(swatches["axis"]).property("color").name().lower()
    assert axis == "#00bdff", (
        f"an AXIS swatch's letter is {axis}, not the held time hue — either "
        f"the tint is gone or it is reading the resting band, which measures "
        f"3.1:1 on its own wash")
    clear = letter(swatches["none"]).property("color").name().lower()
    assert clear == "#eee6e0", (
        "CLEAR's letter is tinted — it has no category on purpose")

    # EVERY LETTER AND PRIME ITS OWN COLOUR: A, V, A' and V' four different
    # values off one generated ramp — and A-to-A' is the bank's lightness
    # lift while A-to-V is the letter's hue walk, so all four differing is
    # the two axes both working.
    a, v = 1, 22
    a_prime, v_prime = 23, 44
    letters = {n: letter(by_value[n]).property("color").name().lower()
               for n in (a, v, a_prime, v_prime)}
    assert len(set(letters.values())) == 4, (
        f"A, V, A' and V' drew {letters} — the per-letter ramp has "
        f"collapsed somewhere")
    assert "#eee6e0" not in letters.values(), (
        "a formula letter is ink on the palette")
    # ...and the grid letter above came off the SAME table — one ramp, every
    # place a formula letter is drawn — so the swatch holding the grid cell's
    # own value draws its letter in the identical colour.
    same_value = letter(by_value[grid_value]).property("color").name().lower()
    assert grid_letter == same_value, (
        f"the grid draws value {grid_value}'s letter {grid_letter} and the "
        f"palette draws it {same_value} — two tables for one ramp")
    matrix.cancelPick()
    surface.assert_quiet()


def test_the_ORANGE_MARK_follows_the_stored_preset_through_all_four_transitions(surface):
    """"When a value isn't the value that would be (Reset/restored) highlight
    it with an orange border on the grid." The grid saying: you have changed
    this and not saved it.

    THE BASELINE IS THE PRESET AS IT LOADED — never `_pending`, never the
    idle poll — and the third transition below is the one the `_pending`
    mistake would break: a readback that CONFIRMS an edit empties the pending
    set, and the mark must survive that, because the user has still not saved
    anything. All four transitions in one test because the mark's meaning IS
    the sequence; a screenshot of a marked cell proves only the first.
    """
    band = open_the_grid(surface)
    matrix = surface.models.matrix
    assert matrix.baselineKnown and matrix.editedCount == 0

    def rings():
        return [item for item in descend(band, lambda i: True)
                if item.objectName() == "matrixEditedRing" and item.isVisible()]

    assert rings() == [], "nothing is edited and something wears the mark"

    # 1. EDIT → marked. The write path's own overlay, exactly as a sent
    #    ccMatVal lays it over the grid.
    wired = next(rc for rc, cell in sample_cells().items() if cell.value != 0)
    matrix.set_pending(((wired[0], wired[1], 5, False, 0, 0),))
    run_for(0.05)
    assert matrix.editedCount == 1
    assert len(rings()) == 1, "an edited cell wears no orange ring"

    # ...and the mark composes with the selection rather than losing to it.
    matrix.select(*wired)
    run_for(0.05)
    cell = next(c for c in cells_in(band)
                if (c.property("entry") or {}).get("row") == wired[0]
                and (c.property("entry") or {}).get("col") == wired[1])
    assert cell.property("edgeWidth") == 2, "selecting the cell lost the accent"
    assert len(rings()) == 1, "selecting the cell lost the orange ring"
    assert matrix.selected["edited"] is True, (
        "the band cannot say EDITED about the selected cell")

    # 2. THE READBACK CONFIRMS: pending empties, the cells now hold the edit
    #    — and the mark STAYS, because nothing was saved.
    confirmed = dict(sample_cells())
    confirmed[wired] = Cell(value=5)
    matrix.report_write("confirmed", "confirmed against a full dump")
    matrix.set_cells(confirmed)
    run_for(0.05)
    assert matrix.editedCount == 1, (
        "the readback confirmed the edit and the mark vanished — the "
        "baseline is following the device rather than the stored preset")
    assert len(rings()) == 1

    # 3. RESET — a recall of the same preset, which discards a matrix edit
    #    (measured). The answering dump restates the stored cells; the name
    #    does not change, so the baseline stands and the diff closes.
    matrix.set_cells(sample_cells())
    run_for(0.05)
    assert matrix.editedCount == 0
    assert rings() == [], "the stored state is back and the mark is not gone"

    # 4. A PRESET CHANGE: the baseline goes with the preset it described, and
    #    with NO baseline nothing is marked — visibly, via RESET's caption,
    #    not silently.
    matrix.clear_baseline()
    matrix.set_pending(((wired[0], wired[1], 5, False, 0, 0),))
    run_for(0.05)
    assert matrix.baselineKnown is False
    assert matrix.editedCount == 0 and rings() == [], (
        "with no baseline the grid is guessing about the stored state")
    # NO SECOND LINE ANY MORE — 2026-08-07's declutter dropped RESET's own
    # subtext along with the whole cluster's (docs/superpowers/specs/
    # 2026-08-07-matrix-window-declutter-design.md). "stored state unknown"
    # collapses into the label's OWN colour instead, on the one 34px
    # single-line button — so a reading that used to be a sentence is now a
    # shade. Compared RELATIVELY against the clean-and-known state below,
    # rather than against a hardcoded hex: nothing else in this suite reads
    # a `Theme` constant from Python, and the fact worth pinning is that
    # the two states are VISIBLY DIFFERENT, not which two colours they are.
    reset = probe.named(surface.matrix_window, "detailRestore")

    def reset_label_colour():
        label = next(t for t in descend(reset, lambda i: True)
                    if str(t.property("text") or "") == "RESET")
        return label.property("color").name()

    unknown_colour = reset_label_colour()
    matrix.set_pending(())
    matrix.set_baseline(sample_cells())
    run_for(0.05)
    assert matrix.baselineKnown is True and matrix.editedCount == 0
    assert reset_label_colour() != unknown_colour, (
        "RESET's label reads identically with no baseline known and with a "
        "clean, known one — marking nothing is ambiguous with nothing "
        "having changed")
    surface.assert_quiet()


def test_the_verdict_reaches_the_panel_and_says_which(surface):
    """`writeState` down to a border colour, and the border is named because a
    QML `border` group crosses to Python as a `QQuickPen` and cannot be read.

    ONE CARRIER NOW: VERIFY's own edge, on the hero row. The dock handle wore
    the verdict for the afternoon the dock existed, precisely so folding the
    button away did not fold away the answer — moving the button onto the row
    that is never hidden dissolves the problem the second carrier solved.
    The button is VISIBLE while it says so, asserted first, because a verdict
    on a hidden control is the fault the handle existed to prevent.
    """
    open_the_grid(surface)
    matrix = surface.models.matrix

    verify = probe.named(surface.matrix_window, "matrixVerify")
    assert verify.isVisible(), (
        "VERIFY is not on screen with the grid up — the verdict has no "
        "visible carrier at all")

    idle = verify.property("edgeColour")
    assert verify.property("edgeWidth") == 1

    matrix.report_write("disagreed", "the device disagrees about Direct1->A2")
    run_for(0.05)
    wrong = verify.property("edgeColour")
    assert wrong != idle and verify.property("edgeWidth") == 2, (
        "a disagreement arrived and nothing visible changed")

    matrix.report_write("confirmed", "confirmed against a full dump")
    run_for(0.05)
    assert verify.property("edgeColour") not in (idle, wrong), (
        "confirmed and disagreed draw the same, so the button says only that "
        "something happened")
    surface.assert_quiet()


def test_the_footer_carries_the_write_note_where_the_provenance_goes(surface):
    """One line, that says what became of the write. Without it `writeNote`
    is computed, stored, notified on and rendered by nothing — which is what
    `stale.labels` has been for its whole existence.

    "THE PAGE" IS `InfoView`'s DIAGNOSTICS TAB since 2026-08-06 — THE LAST
    WRITE moved there with the rest of the old INFO band (`Diagnostics.
    qml`), out of `PatchDetail`'s own modal entirely.
    """
    open_the_grid(surface)
    band = probe.named(surface.matrix_window, "detailPointsBand")
    surface.models.matrix.report_write("sent", "sent — the Osmose acknowledges nothing")
    run_for(0.05)

    view = surface.models.view
    view.infoOpen = True
    view.infoView = "diagnostics"
    run_for(0.05)
    diagnostics = probe.named(surface.window, "detailInfoBand")
    texts = [str(item.property("text") or "")
             for item in descend(diagnostics, lambda i: True)]
    assert any("acknowledges nothing" in t for t in texts), (
        "nothing on the page repeats what the engine said about the write")
    assert band is not None
    surface.assert_quiet()


def test_a_preset_with_NO_patch_says_so_where_it_can_be_read(surface):
    """An empty grid is a real state and not an error — a preset whose matrix
    is genuinely empty, or a panel that has not heard from the instrument yet —
    so it says WHICH, in the middle of the band it would have filled.

    The grid is anchored to the band below rather than sized from its own rows,
    and this is the only case that can tell: `rowHeight * rows.length` is ZERO
    here, so a notice centred in it would sit on the top edge of a collapsed
    item and read as a stray line of grey.

    THE BASELINE GOES TOO, because the state being staged is "nothing has
    been heard", not "the loaded preset differs from a stored one that had 25
    points" — with the fixture's baseline left standing, an empty `set_cells`
    is the second state: every stored point reads as CLEARED, the grid
    rightly keeps their rows on screen wearing the orange mark, and the
    empty-state notice never renders. That is designed behaviour and this
    test is not about it.
    """
    band = open_the_grid(surface)
    surface.models.matrix.clear_baseline()
    surface.models.matrix.set_cells({})
    run_for(0.05)

    grid = probe.named(surface.matrix_window, "matrixGrid")
    assert grid.height() > 100, (
        "the grid collapsed with its rows, so anything centred in it is "
        "centred on nothing")

    # A SIBLING of the grid now, not a child: the grid is a Flickable and its
    # default property is `contentItem`, so a notice declared inside it would
    # scroll away — invisibly, because in exactly this state there is nothing
    # to scroll.
    notices = [item for item in descend(band, lambda i: True)
               if item.isVisible() and "no dump" in str(item.property("text") or "")]
    assert notices, "an empty grid says nothing at all about why it is empty"
    middle = notices[0].mapToItem(grid, notices[0].boundingRect().center()).y()
    assert abs(middle - grid.height() / 2) < 2, (
        f"the notice sits at y={middle:.0f} in a {grid.height():.0f}px band")
    surface.assert_quiet()


def test_a_preset_with_MORE_ROWS_THAN_FIT_can_reach_all_of_them(surface):
    """It used to say `2 MORE ROWS` in the alert colour and mean it.

    That was the honest form of a compromise while the grid was a READOUT:
    nothing scrolled, so those rows were genuinely gone and the count was the
    only account of them. Now they are two flicks away — so the grid must
    actually scroll to them, and the header must say so WITHOUT the alert
    colour, which on this surface means "something is wrong" and is not for
    "there is more below".
    """
    band = open_the_grid(surface)
    matrix = surface.models.matrix
    # SEEDED, since 2026-08-03: the capture's eight rows fit inside
    # `VISIBLE_ROWS` (nine, since 2026-08-07) with room to spare, so the
    # overflow this test exists for has to be provoked — the docstring's
    # own instruction, followed the day it came due. TWO extra rows: one
    # only reaches the new boundary exactly.
    crowded = {**sample_cells(), (9, 20): Cell(value=46), (10, 21): Cell(value=46)}
    matrix.set_cells(crowded)
    run_for(0.05)
    assert matrix.grid["overflow"] > 0, (
        "the seeded rows did not overflow the viewport — it grew, so seed "
        "another row to keep this case a case")
    assert len(matrix.grid["rows"]) == len(patch_points.used_rows(crowded)), (
        "a used row is missing from the grid, so nothing can select it")

    grid = probe.named(surface.matrix_window, "matrixGrid")
    assert grid.property("contentHeight") > grid.height(), (
        "the grid's content fits its viewport, so this proves nothing about "
        "scrolling — the overflow above says there is more than fits")

    # The row off the bottom is REACHABLE, which is the whole claim.
    grid.setProperty("contentY", grid.property("contentHeight") - grid.height())
    run_for(0.05)
    bottom = max(c.mapToItem(grid, c.boundingRect().center()).y()
                 for c in cells_in(band))
    assert bottom <= grid.height(), (
        "the last row is still below the viewport after scrolling to the end")

    said = [item for item in descend(band, lambda i: True)
            if "SOURCE" in str(item.property("text") or "")]
    assert said, "the header does not say the axis it is heading"
    assert str(matrix.grid["overflow"]) in said[0].property("text"), (
        "the header does not say how many rows are below the fold")
    assert "MORE ROW" not in said[0].property("text"), (
        "the header still calls rows below the fold missing")
    crowded_colour = said[0].property("color").name()

    # ...AND THE COLOUR MUST NOT DEPEND ON IT. Compared against the same label
    # with everything on screen rather than against a named theme colour: what
    # is being asserted is that overflow is no longer an ALARM, and the way to
    # say that is that the header looks the same either way. The surface has
    # ONE colour for "something is wrong" and "there is more below" is not it.
    matrix.set_cells({(13, 13): Cell(value=46)})
    run_for(0.05)
    assert matrix.grid["overflow"] == 0, "the fixture still overflows"
    assert said[0].property("color").name() == crowded_colour, (
        "the header changes colour when rows go below the fold — they are two "
        "flicks away, not lost")
    surface.assert_quiet()


def test_the_scroll_hint_is_a_SIBLING_of_the_grid_and_not_inside_it(surface):
    """A `Flickable`'s DEFAULT PROPERTY puts declared children in its
    `contentItem`, so anything drawn ABOUT a list scrolls away with the rows it
    is reporting on. The empty case hides it: with no rows `contentHeight` is 0
    and a notice inside the view looks correct for ever.
    """
    band = open_the_grid(surface)
    grid = probe.named(surface.matrix_window, "matrixGrid")

    for name in ("matrixScrollHint",):
        item = probe.named(surface.matrix_window, name)
        assert item is not None, f"{name} is not on the surface at all"
        # B023 sees a lambda closing over a loop variable, which is the
        # bug where the lambda OUTLIVES the iteration. `descend` calls
        # `matches(child)` inline as it walks and keeps no reference, so
        # the closure is consumed before `item` is rebound.
        inside = descend(grid, lambda i: i is item)  # noqa: B023
        assert not inside, (
            f"{name} is inside the Flickable, so it scrolls away with the rows "
            f"it describes")

    # BY EITHER OF ITS TWO WORDINGS: the fixture has cells, so the binding
    # reads "this preset has no patch points" — the notice is present and
    # simply not visible, which is exactly the state that has to be checked.
    # It is `visible: rows.length === 0`, so with rows there is nothing to
    # scroll and a notice inside the Flickable would look correct for ever.
    notice = [i for i in descend(band, lambda i: True)
              if "no patch points" in str(i.property("text") or "")
              or "no dump" in str(i.property("text") or "")]
    assert notice, "the empty-state notice is gone"
    assert not descend(grid, lambda i: i is notice[0]), (
        "the empty-state notice is inside the Flickable")
    surface.assert_quiet()


# ═══ ADD SOURCE — the fourth state of the grid's rectangle ═══════════════════


def test_the_arm_list_takes_the_grid_and_the_grid_LEAVES_the_input_path(surface):
    """`visible` and not `opacity`, the same rule the help view follows: a
    covered grid whose cells still take taps is a grid you can edit blind."""
    open_the_grid(surface)
    grid = probe.named(surface.matrix_window, "matrixGrid")
    arm_view = probe.named(surface.matrix_window, "matrixArm")
    assert grid.isVisible() and not arm_view.isVisible()

    surface.models.matrix.beginArming()
    run_for(0.05)
    assert arm_view.isVisible() and not grid.isVisible()

    surface.models.matrix.cancelArming()
    run_for(0.05)
    assert not arm_view.isVisible() and grid.isVisible()


def test_arming_a_row_DRAWS_it_and_a_preset_change_takes_it_away(surface):
    """The armed row is a statement about the preset that is loaded — a
    selection left describing the previous preset is what `reopen` exists to
    prevent everywhere else on this surface."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    unused = next(c["row"] for c in matrix.rowChoices if not c["used"])

    matrix.chooseRow(unused)
    run_for(0.05)
    assert matrix.armedRow == unused
    assert unused in [row["row"] for row in matrix.grid["rows"]]
    assert not matrix.arming, "choosing closes the list"

    matrix.reopen()
    run_for(0.05)
    assert matrix.armedRow == -1
    assert unused not in [row["row"] for row in matrix.grid["rows"]]


def test_armedRow_is_MINUS_ONE_when_nothing_is_armed(surface):
    """QML reads a missing int as 0, and 0 is `Direct1` — a real row."""
    assert surface.models.matrix.armedRow == -1


def test_the_arm_list_and_the_picker_cannot_both_be_up(surface):
    """Four states on one rectangle, and only one at a time."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.beginArming()
    run_for(0.05)
    assert matrix.arming and not matrix.helping and not matrix.picking

    matrix.beginHelp()
    run_for(0.05)
    assert matrix.helping and not matrix.arming


# ═══ THE GRID'S SCROLL, ACROSS THE PICKER'S LOAN ════════════════════════════


def a_scrollable_grid(surface):
    """The fixture's patch plus four rows, so the grid genuinely overflows
    by more than a 60px scroll offset can reach.

    `sample_cells()` uses exactly the eight rows `VISIBLE_ROWS` (nine, since
    2026-08-07) has room for with one to spare, so a test of scrolling
    against it alone is a test of nothing — the same reason
    `test_a_preset_with_MORE_ROWS_THAN_FIT` seeds extra rows of its own.
    FOUR, not three: three rows over a nine-row viewport is only 2 rows of
    real overflow (56px), under the 60px offset the tests below set —
    `test_the_grids_SCROLL_SURVIVES_the_value_picker`'s own restore latch
    refuses to put back a position past what the viewport can actually
    reach, so a scroll offset the grid could never legitimately hold is not
    a case that latch has to answer for.
    """
    crowded = {**sample_cells(), (9, 20): Cell(value=46),
               (10, 21): Cell(value=46), (11, 22): Cell(value=46),
               (12, 23): Cell(value=46)}
    surface.models.matrix.set_cells(crowded)
    surface.models.matrix.set_baseline(crowded)
    return crowded


def test_the_grids_SCROLL_SURVIVES_the_value_picker(surface):
    """"Do not reset the vertical scroll after an edit" — 2026-08-04.

    IT IS NOT A MODEL RESET, which is what it looks like and what was written
    down. There is no `QAbstractItemModel` on this path at all: `Matrix.grid`
    is a plain `QVariant` and the rows are a `Repeater` over a JS array, and
    swapping that array does not move `contentY` — measured, with the row set
    changing under it.

    WHAT MOVES IT IS THE RECTANGLE. The palette borrows the grid's own
    Flickable, and while it has it the navigator collapses (28 + 5) and
    `PatchDetail` collapses the hero (52): the viewport goes 224 -> 309 while
    the content shrinks to the palette's eight rows at 38. Everything fits,
    `StopAtBounds` clamps `contentY` to 0, and closing the picker puts the
    geometry back and cannot put the position back.

    Every value edit goes through the picker — the cell IS the control — so
    this is one jump to the top per edit, on the one view where a player is
    working through a list of rows.
    """
    band = open_the_grid(surface)
    crowded = a_scrollable_grid(surface)
    run_for(0.05)
    matrix = surface.models.matrix
    grid = probe.named(surface.matrix_window, "matrixGrid")
    assert grid.property("contentHeight") > grid.height(), (
        "the seeded rows fit the viewport, so there is nothing to scroll and "
        "this test cannot fail — seed another row")

    grid.setProperty("contentY", 60)
    run_for(0.05)
    assert grid.property("contentY") == 60

    # THE REAL GESTURE, and not `beginPick()`: a tap on a cell selects now and
    # opens the palette on the double-tap deadline, which `flushTap` is the
    # seam for. Then a swatch, which is what `MatrixCell.onPicked` calls.
    wired = next(rc for rc, cell in crowded.items() if cell.value != 0)
    matrix.cellTapped(*wired)
    matrix.flushTap()
    run_for(0.05)
    assert matrix.picking, "the tap did not open the palette"
    assert grid.height() > 224, (
        "the picker did not take the navigator's and the hero's height, so "
        "the clamp this test is about cannot happen — the layout moved")

    matrix.setValue(5)
    run_for(0.08)
    assert not matrix.picking, "committing a value left the palette up"
    assert grid.property("contentY") == 60, (
        "the grid jumped back to the top after an edit — the picker's larger "
        "rectangle clamped `contentY` and nothing put it back")
    assert cells_in(band), "the grid drew no cells at all"
    surface.assert_quiet()


def test_the_OTHER_THREE_OCCUPANTS_never_touch_the_grids_scroll(surface):
    """The help, the arm list and the stash each have a Flickable of their
    own, anchored over the grid's — so they cannot move it, and this is what
    says the picker is the odd one out rather than the rectangle being unsafe
    in general. It is also the guard on the fix: a memory that restored on
    every state change would be reaching into three transitions that were
    always correct."""
    open_the_grid(surface)
    a_scrollable_grid(surface)
    run_for(0.05)
    matrix = surface.models.matrix
    grid = probe.named(surface.matrix_window, "matrixGrid")

    for begin, cancel in ((matrix.beginHelp, matrix.cancelHelp),
                          (matrix.beginArming, matrix.cancelArming),
                          (matrix.beginStash, matrix.cancelStash)):
        grid.setProperty("contentY", 60)
        run_for(0.05)
        begin()
        run_for(0.05)
        assert grid.property("contentY") == 60, (
            f"{begin.__name__} moved the grid's scroll while it was up")
        cancel()
        run_for(0.05)
        assert grid.property("contentY") == 60, (
            f"{begin.__name__} lost the grid's scroll on the way out")
    surface.assert_quiet()


# ═══ RESET, ACROSS EVERY MOVE THE PANEL OFFERS ══════════════════════════════


def test_NO_NAVIGATION_ANYWHERE_clears_RESET_with_an_edit_outstanding(surface):
    """The 2026-08-04 report: *"it is possible to get the reset button cleared
    by moving around tabs with changed items still present, and thus no way to
    reset the patch back to defaults."*

    A SWEEP AND NOT A LIST, and it is what says the report's own words are not
    the mechanism. Every move the panel has — nine pages, into the browser and
    out, all four views of the patch detail, the detail closed and reopened —
    with an edit outstanding, and none of the three fields RESET is drawn from
    may move:

      `Matrix.editedCount`    how many cells wear the orange ring, and the
                              button's own caption
      `Matrix.baselineKnown`  whether there is a stored state to diff against;
                              False makes the caption read "stored state
                              unknown" and the rings vanish
      `CurrentPreset.canRestore`  whether there is a SLOT to recall, which is
                              what the handler is enabled on

    NOTHING HERE CAN REACH THEM, and that is worth pinning rather than
    assuming: `clear_baseline` has one caller — the preset-NAME change in
    `wiring.py` — the baseline only moves on a `Ribbon` that a name change
    armed, and the address is only recomputed by `_locate`, which runs on a
    name change and on `LibraryChanged`. None of the three is a page. So a
    reproduction has to involve the instrument SPEAKING, and this test is the
    floor that says so: if it ever fails, the mechanism is on the surface
    after all and this is where it will be caught.
    """
    band = open_the_grid(surface)
    matrix = surface.models.matrix
    current = surface.models.current
    view = surface.models.view

    wired = next(rc for rc, cell in sample_cells().items() if cell.value != 0)
    matrix.set_pending(((wired[0], wired[1], 5, False, 0, 0),))
    run_for(0.05)
    assert (matrix.editedCount, matrix.baselineKnown, current.canRestore) \
        == (1, True, True), "the fixture cannot show this bug in the first place"

    def unchanged(where, *, drawn=False):
        assert matrix.editedCount == 1, f"{where} lost the changed count"
        assert matrix.baselineKnown, f"{where} lost the stored state"
        assert current.canRestore, f"{where} disabled RESET"
        # ...AND ON THE GRID ITSELF WHERE THE GRID IS UP. The ring is only
        # drawn on the MATRIX page — nothing else shows the matrix at all —
        # so asserting it everywhere would be asserting that a hidden view
        # renders, which is a different and false claim.
        if drawn:
            assert len(rings_in(band)) == 1, f"{where} lost the orange ring"

    # `points` left `INFO_VIEWS` for its own page 2026-08-06 (global-nav
    # design §3.2) — PRESET, CONFIG and DIAGNOSTICS are the three left on
    # `InfoView`'s own strip, and none of them shows the grid.
    for which in ("diagnostics", "patch", "matrix"):
        view.infoOpen = True
        view.infoView = which
        run_for(0.03)
        unchanged(f"InfoView's {which} tab")

    view.infoOpen = False
    run_for(0.03)
    for page in view.pages:
        assert view.go(page), f"the surface has no page {page!r}"
        run_for(0.03)
        # `points` IS the page the grid draws on now.
        unchanged(f"the {page} page", drawn=page == "points")
    assert view.browsing, "the sweep never reached the browser"
    view.dismissBrowser()
    run_for(0.03)
    unchanged("leaving the browser")

    band = open_the_grid(surface)
    unchanged("reopening the patch detail", drawn=True)
    surface.assert_quiet()
