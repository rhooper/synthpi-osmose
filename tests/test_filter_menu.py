################################################################################
# test_filter_menu.py — the filter menus' multi-column layout (2026-08-03).
#
# The menus scrolled vertically until 2026-08-03: Character's 37 codes behind
# four flicks of a single column, on a panel that is 1280x400 — wide and short.
# The redesign lays entries out in COLUMNS (top to bottom, then rightward), the
# panel grows rightward from its own button, slides leftward when the surface's
# right edge runs out, and only when the whole width is spent does it scroll —
# SIDEWAYS, never down.
#
# ─── WHY MOST OF THESE TESTS FABRICATE THEIR CODES ───────────────────────────
#
# `Library.filterGroups` carries only codes some preset in THIS library has,
# and the fixture's SAMPLE_LIBRARY is a deliberate spread of five — so through
# the Library every menu here is one short column and the overflow states are
# unreachable. That is the documented shape of a vacuous test: the OLD layout
# had an overflow threshold of ~8 rows, the columns raise it to the whole
# surface width, and any test seeded against the old threshold would have gone
# on passing while asserting nothing. So the states are PROVOKED at the
# component: `FilterMenu.codes` is a plain var property, and `setProperty`
# replaces the Library binding for the life of the test.
#
# Two tiers, and the difference is the finding:
#
#   * the FULL Character table (39 codes, the superset of any library's
#     Character menu, real names measured by the menu's own TextMetrics) —
#     what the biggest real group can ever ask for. It FITS: five columns of
#     ~1262px available, no scrolling in either axis. So sideways scrolling
#     is NOT reachable through the tag tables as shipped, and the tests that
#     need it say so by fabricating past them.
#   * an invented 120-code group — what it takes to spend the surface. This is
#     the only place the sideways scroll and its hint can be watched working,
#     which is exactly why it is here: a backstop nobody has ever seen failing
#     is an assertion about nothing.
################################################################################

import pytest
from PySide6.QtCore import QPointF

from osmose.core import tags as preset_tags
from osmose.qt import probe

from .surface import Surface, run_for


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


# ── Reaching the pieces ───────────────────────────────────────────────────────

def menus_of(surface) -> list:
    """Every FilterMenu root under the browser, in bar order.

    They carry no objectName — the PANEL does, but it is reparented to the
    overlay, so the visual walk from a panel cannot reach the button that owns
    it. The root is identified by the property spread nothing else has.

    Goes to the presets page first: the browser is `visible: browsing`, and
    positions read off an arrangement Qt is not laying out are not positions.
    """
    surface.models.view.go("presets")
    run_for(0.06)
    browser = surface.named("presetBrowser")
    found = []

    def walk(item):
        for child in item.childItems():
            if (isinstance(child.property("group"), str)
                    and child.property("openGroup") is not None
                    and child.property("codes") is not None):
                found.append(child)
            walk(child)

    walk(browser)
    found.sort(key=lambda m: m.mapToScene(QPointF(0, 0)).x())
    return found


def open_menu(surface, menu, codes=None):
    """Open one menu, optionally replacing its codes with a provoked list."""
    surface.models.view.go("presets")
    run_for(0.06)
    if codes is not None:
        menu.setProperty("codes", codes)
        run_for(0.02)
    browser = surface.named("presetBrowser")
    browser.setProperty("openGroup", menu.property("group"))
    run_for(0.06)
    panel = next(p for p in probe.find_all(surface.window, "filterMenuPanel")
                 if p.property("visible"))
    return panel


def lane_of(panel):
    """The Flickable inside the panel, and the Grid inside that."""
    flick = next(c for c in panel.childItems()
                 if "Flickable" in c.metaObject().className())
    grid = next(c for c in flick.property("contentItem").childItems()
                if "Grid" in c.metaObject().className())
    return flick, grid


def rows_of(grid) -> list:
    """The row rectangles, in MODEL order (Grid keeps child order)."""
    return [c for c in grid.childItems()
            if c.property("entry") is not None]


def hint_of(panel):
    return next(c for c in panel.childItems()
                if "ScrollHint" in c.metaObject().className())


FULL_CHARACTER = [{"code": code, "name": name}
                  for code, name in preset_tags.GROUPS["Character"]]

#: More than the surface can hold: column count is what absorbs a group, so
#: only entry COUNT can overflow the width. 120 at Character-like name widths
#: is ~15 columns against a cap of ~1262px — comfortably past it.
TOO_MANY = [{"code": f"Z{i:02d}", "name": f"Invented Group {i:02d}"}
            for i in range(120)]


# ── The columns ───────────────────────────────────────────────────────────────

def test_the_whole_character_table_is_on_screen_at_once(surface):
    """39 codes, no scrolling in either axis — the redesign's whole point.

    Driven with the FULL Character table rather than the fixture's two codes,
    because 39 is the most any library can put in a menu: every code
    `filterGroups` can offer is drawn from this table. So this is also the
    measured reachability claim: **sideways scrolling cannot be reached
    through the tag tables as shipped**, and the day this assertion fails —
    the tables grew, or a font widened past the budget — the degradation is
    the sideways travel the next test proves, not entries clipped in silence.
    """
    menu = menus_of(surface)[0]
    panel = open_menu(surface, menu, FULL_CHARACTER)
    flick, grid = lane_of(panel)

    drawn = rows_of(grid)
    assert len(drawn) == len(FULL_CHARACTER)

    # Every entry inside the viewport: nothing to scroll to, sideways or down.
    assert flick.property("contentWidth") <= flick.width() + 0.5, (
        "the full Character table overflows the surface — either the tag "
        "tables grew or a font got wider; the sideways scroll is now LIVE "
        "and this test's reachability claim is stale")
    assert flick.property("contentHeight") <= flick.height() + 0.5, (
        "a filter menu is scrolling VERTICALLY, which the column count "
        "exists to make impossible")
    assert not hint_of(panel).property("visible"), (
        "the sideways hint is up over a menu that fits")

    # More than one column actually formed — 39 entries in the room under the
    # bar is five columns, and a single 39-row column would mean rowsPerColumn
    # collapsed and everything below the fold left the panel.
    assert panel.property("columnCount") >= 4
    xs = {round(r.x()) for r in drawn}
    assert len(xs) == panel.property("columnCount")

    # A row is still a finger target.
    assert all(r.height() >= 28 for r in drawn)
    surface.assert_quiet()


def test_columns_fill_downward_then_rightward(surface):
    """Model order runs down a column before it starts the next one.

    `Grid { rows: N; flow: Grid.TopToBottom }` — one dimension pinned, per the
    trap about a Grid with both pinned never re-laying-out. The assertion is
    about POSITIONS, not the Grid's settings, because the settings are exactly
    what a correct-looking wrong layout would still have.
    """
    menu = menus_of(surface)[0]
    panel = open_menu(surface, menu, FULL_CHARACTER)
    _flick, grid = lane_of(panel)
    drawn = rows_of(grid)
    # The BALANCED count, not the capacity: once the column count is settled
    # the rows are spread across it, so ten codes at a capacity of eight draw
    # 5+5 rather than 8+2 with dead panel under the short column.
    per = panel.property("balancedRows")
    assert per >= 2, "the room under the bar holds fewer than two rows"
    assert per <= panel.property("rowsPerColumn"), (
        "balancing added rows past the room the capacity was derived from")

    first_column = drawn[:per]
    assert len({round(r.x()) for r in first_column}) == 1
    assert [round(r.y()) for r in first_column] == sorted(
        round(r.y()) for r in first_column)

    second_first = drawn[per]
    assert round(second_first.y()) == round(first_column[0].y()), (
        "the first entry of column two did not return to the top")
    assert second_first.x() > first_column[0].x(), (
        "column two is not to the RIGHT of column one — the fill order is "
        "the asked-for behaviour, not a layout accident")
    surface.assert_quiet()


def test_a_menu_near_the_right_edge_grows_leftward(surface):
    """The rightmost button's wide menu slides LEFT rather than hanging off.

    The fill order's second clause: rightward first, then leftward when the
    right edge runs out. It lives in `place()`'s clamp, so the assertion is
    where the panel ENDED UP — left of its own button, right edge inside the
    surface — against the button the bar puts furthest right.
    """
    menu = menus_of(surface)[-1]
    panel = open_menu(surface, menu, FULL_CHARACTER)
    overlay = surface.named("presetBrowser")

    button_x = menu.mapToItem(overlay, QPointF(0, 0)).x()
    assert panel.width() > overlay.width() - button_x, (
        "the provoked menu fits to the right of its button, so this test "
        "cannot see the leftward slide at all — it needs a wider list")
    assert panel.x() < button_x, "the panel did not grow leftward"
    assert panel.x() + panel.width() <= overlay.width() - 8, (
        "the panel hangs off the surface's right edge")
    assert panel.x() >= 8, "the panel hangs off the surface's LEFT edge"
    surface.assert_quiet()


# ── The overflow ──────────────────────────────────────────────────────────────

def test_more_than_the_surface_scrolls_sideways_and_the_hint_says_so(surface):
    """120 codes: the panel caps at the surface, the lane travels, never down.

    This state is unreachable through the Library — the full Character table
    fits, measured above — so it is provoked at the component, which is the
    only honest way to watch the backstop work. Both halves are asserted in
    one test on purpose: the hint UP over the overflow and GONE over a menu
    that fits, because "the hint appears" alone would pass forever against a
    hint stuck visible, and the other way round.
    """
    menu = menus_of(surface)[0]
    panel = open_menu(surface, menu, TOO_MANY)
    flick, _grid = lane_of(panel)
    overlay = surface.named("presetBrowser")

    # Capped at the surface, columns at natural width, content wider than
    # the viewport: the definition of "scroll sideways".
    assert panel.width() == pytest.approx(overlay.width() - 18, abs=1)
    assert flick.property("contentWidth") > flick.width() + 50
    # ...and NEVER down, in exactly the state with the most to hide.
    assert flick.property("contentHeight") <= flick.height() + 0.5

    hint = hint_of(panel)
    assert hint.property("horizontal") is True
    assert hint.property("visible"), (
        "the lane overflows sideways and nothing on screen says so — the "
        "silent-clipping failure the hint exists to prevent")

    # The far end is reachable: park the view at the end of the content and
    # the last entry is inside the viewport.
    flick.setProperty("contentX",
                      flick.property("contentWidth") - flick.width())
    run_for(0.02)
    assert hint.property("at") > 0.5, (
        "the hint's thumb did not travel with the content")

    # And the inverse: back on a list that fits, the hint puts itself away.
    browser = surface.named("presetBrowser")
    browser.setProperty("openGroup", "")
    run_for(0.02)
    panel2 = open_menu(surface, menu, FULL_CHARACTER)
    assert not hint_of(panel2).property("visible")
    surface.assert_quiet()


def test_a_provoked_row_in_a_far_column_is_the_same_row(surface):
    """The 120th entry renders with the same anatomy as the first.

    A Repeater over a provoked list is exactly where a delegate that reads
    something only the first screenful has would die quietly — every visible
    row correct, every off-screen one broken, and no sweep reaches them
    without flicking (the trap about a sweep over a Flickable).
    """
    menu = menus_of(surface)[0]
    panel = open_menu(surface, menu, TOO_MANY)
    flick, grid = lane_of(panel)
    drawn = rows_of(grid)
    assert len(drawn) == len(TOO_MANY)

    last = drawn[-1]
    flick.setProperty("contentX",
                      flick.property("contentWidth") - flick.width())
    run_for(0.02)
    texts = [c.property("text") for c in last.childItems()
             if c.property("text") is not None]
    assert "Invented Group 119" in texts, (
        "the last provoked entry did not render its own name")
    assert last.height() >= 28
    surface.assert_quiet()
