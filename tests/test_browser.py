################################################################################
# test_browser.py — the browser's ✕: one control, two jobs, and the EFFECT of
# each (2026-08-03).
#
# The bug: with text in the search box, tapping the ✕ dismissed the whole
# panel — a typed search cost the browser. The fix makes the ✕ state-dependent:
# it CLEARS a non-empty search and leaves the browser up, and only an empty
# search lets it close the panel. Closing while searching therefore takes TWO
# taps, which is the conventional pattern and is deliberate; picking a result
# still dismisses regardless of the search, so the panel is never trapped.
#
# ─── WHY THESE ARE SURFACE TESTS AND WHY THE FINGER IS REAL ──────────────────
#
# A reachability sweep (`test_press.py`) asks whether a control ANSWERS a
# finger, never what the answer WAS — RESTORE answered every finger for months
# by raising a TypeError. So each test here presses the real item through
# QTest and asserts the EFFECT: what `Library.search` holds afterwards, and
# whether `ViewState.browsing` still says the browser is up.
#
# ─── THE FIXTURE TYPES, BECAUSE THE BUG IS ABOUT A NON-EMPTY FIELD ───────────
#
# Every sweep in this project covers only what the fixture populates, and a
# fixture that never puts text in the search box tests exactly half of a
# control whose whole behaviour forks on that text. Each test states which
# half it is driving.
################################################################################

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from .surface import Surface, run_for


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def open_browser(surface):
    surface.models.view.go("presets")
    run_for(0.06)
    assert surface.models.view.browsing
    return surface.named("browserClose")


def tap(surface, item) -> None:
    at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    point = QPoint(int(at.x()), int(at.y()))
    QTest.mouseClick(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()


def glyph_colour(back) -> str:
    """The ✕ glyph's colour, read off the live Text under the button."""
    texts = [c for c in back.childItems()
             if "Text" in c.metaObject().className()]
    assert len(texts) == 1
    return str(texts[0].property("color"))


# ── The two jobs ─────────────────────────────────────────────────────────────

def test_with_text_in_the_search_the_X_CLEARS_it_and_the_browser_STAYS(surface):
    back = open_browser(surface)
    surface.models.library.setSearch("alen")
    surface.settle()

    tap(surface, back)

    assert surface.models.library.search == ""
    assert surface.models.view.browsing, \
        "the ✕ dismissed the panel instead of clearing the search"
    surface.assert_quiet()


def test_with_an_EMPTY_search_the_X_dismisses_the_panel(surface):
    back = open_browser(surface)
    assert surface.models.library.search == ""

    tap(surface, back)

    assert not surface.models.view.browsing
    surface.assert_quiet()


def test_closing_while_searching_is_TWO_taps_and_the_second_lands(surface):
    """The stated cost of the conventional pattern, driven end to end.

    The first tap spends itself on the search; the second finds it empty and
    closes. If the first tap ever both cleared AND closed, the browser would
    be gone by the assertion in the middle.
    """
    back = open_browser(surface)
    surface.models.library.setSearch("alen")
    surface.settle()

    tap(surface, back)
    assert surface.models.view.browsing and surface.models.library.search == ""

    tap(surface, back)
    assert not surface.models.view.browsing
    surface.assert_quiet()


def test_the_X_clears_the_SEARCH_ALONE_and_never_the_filters(surface):
    """`clearBrowse()` drops search AND filters; the ✕ must not reach it.

    The filters have their own menus with their own CLEAR, and a control
    beside the search field acting on three menus it does not sit next to
    would be the kind of double duty this fix exists to remove. A filter is
    taken from the fixture's own groups rather than invented, so this fails
    if the sample library stops offering any.
    """
    back = open_browser(surface)
    groups = surface.models.library.filterGroups
    assert groups, "the fixture's library offers no filter groups at all"
    code = groups[0]["codes"][0]["code"]
    surface.models.library.toggleFilter(code)
    surface.models.library.setSearch("alen")
    surface.settle()

    tap(surface, back)

    assert surface.models.library.search == ""
    assert surface.models.library.activeFilters == [code]
    assert surface.models.view.browsing

    # ...and with filters still active but no search, the ✕ CLOSES: filters
    # do not hold the panel hostage.
    tap(surface, back)
    assert not surface.models.view.browsing
    surface.assert_quiet()


# ── The two jobs LOOK different ──────────────────────────────────────────────

def test_the_X_wears_a_DIFFERENT_face_while_it_would_clear(surface):
    """A control that does two things must say which — the value palette's
    first swatch draws as the empty cell it produces for the same reason.

    Asserted as a DIFFERENCE plus a direction rather than a hex: the closing
    face is the Theme's inkDim like every other modal's ✕, the clearing face
    is not, and the two must never render alike. The exact coral is the
    Theme's to change.
    """
    back = open_browser(surface)
    closing_face = glyph_colour(back)

    surface.models.library.setSearch("alen")
    surface.settle()
    clearing_face = glyph_colour(back)

    assert clearing_face != closing_face, \
        "the ✕ looks identical whether it will clear or close"

    # And the state is the property the handler forks on, so the drawing and
    # the behaviour cannot disagree.
    assert back.property("clearing") is True
    surface.models.library.setSearch("")
    surface.settle()
    assert back.property("clearing") is False
    assert glyph_colour(back) == closing_face
    surface.assert_quiet()
