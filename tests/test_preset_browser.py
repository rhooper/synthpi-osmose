################################################################################
# test_preset_browser.py — the browser's own GridView, pressed for real.
#
# `test_press.py`'s generic sweep explicitly EXCLUDES `points` for a virtualised-
# view reason that applies here too: `results` is a `GridView`, so only the
# delegates actually on screen exist to press. This file is the targeted
# replacement the sweep's own comment says is needed for a case like this one —
# a star stacked on top of a cell that recalls a preset on tap, where the whole
# point is that pressing the SMALLER target on top must never also fire the
# LARGER one underneath.
################################################################################

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from osmose.qt.models import ui as ui_model

from .surface import SAMPLE_SETTINGS, Surface, descend, run_for

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def open_browser(surface):
    surface.models.view.go("presets")
    run_for(0.06)
    return surface.named("presetBrowser")


def cell_for(browser, bank: int, program: int):
    """One GridView delegate, by the address its own required properties
    carry — `results`' children are the delegate roots directly, a
    virtualised view having no wrapper worth walking through."""
    results = next(c for c in browser.childItems()
                   if "GridView" in c.metaObject().className())
    for item in results.property("contentItem").childItems():
        # A SAVED SETTING carries its preset's bank and program too, so the
        # preset's own cell is the one that is not a setting.
        if (item.property("bank") == bank and item.property("program") == program
                and not item.property("isSetting")):
            return item
    raise AssertionError(f"no delegate for {bank}:{program} — off screen?")


def star_center(cell) -> QPointF:
    """The star's own 40x34 target, right-anchored 6/4 off the cell — see
    `PresetBrowser.qml`'s delegate. Found by size rather than an
    `objectName`, which the target does not carry (a `Text` inside a plain
    `Item`, same as the delegate root itself) — and one level DEEPER than
    the delegate root, since it is a child of the visual `Rectangle` (`id:
    cell`), not a direct sibling of it under `cellRoot`."""
    for child in cell.childItems():
        for grandchild in child.childItems():
            if 39 <= grandchild.width() <= 41 and 33 <= grandchild.height() <= 35:
                return grandchild.mapToScene(
                    QPointF(grandchild.width() / 2, grandchild.height() / 2))
    raise AssertionError("star target not found under the delegate")


def press(window, point: QPointF) -> None:
    p = point.toPoint()
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, p)
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, p)


def hover(window, point: QPointF) -> None:
    """A bare `mouseMove`, no button — what a real pointer resting over the
    cell looks like to `HoverHandler`. Never happens on the deployed touch
    panel; this is exactly what the fixture-driven sweep exists to exercise
    on the Mac dev build instead."""
    QTest.mouseMove(window, point.toPoint())


def sparkline_image(cell):
    """The delegate's own hover-preview `AnimatedImage` — a DIRECT child of
    the visible `Rectangle` (`id: cell`), one level under the delegate root
    `cell_for()` returns, found by `objectName` since a `GridView`
    delegate's contents carry no other stable handle (`star_center`'s own
    comment, same reasoning)."""
    for child in cell.childItems():
        for grandchild in child.childItems():
            if grandchild.objectName() == "sparklinePreview":
                return grandchild
    raise AssertionError("sparklinePreview not found under the delegate")


def test_tapping_the_star_does_not_recall_the_preset(surface):
    """The bug, reproduced and pinned: tapping the star on an UNLOADED
    preset ("vintage wide bass", 30:1 — `alenvers`, 30:0, is the one already
    loaded per `SAMPLE_LIBRARY`) must star it and load nothing."""
    browser = open_browser(surface)
    cell = cell_for(browser, 30, 1)
    assert cell.property("current") is False, "must be pressing the UNLOADED one"

    recalled = []
    surface.models.library.recallRequested.connect(
        lambda bank, program: recalled.append((bank, program)))

    press(surface.window, star_center(cell))
    run_for(0.02)

    assert recalled == [], "the star recalled the preset it sits on"


def test_tapping_the_star_DOES_star_it(surface):
    """The other half — the tap must not be swallowed altogether either."""
    browser = open_browser(surface)
    cell = cell_for(browser, 30, 1)

    starred = []
    surface.models.library.favouriteRequested.connect(
        lambda bank, program, on: starred.append((bank, program, on)))

    press(surface.window, star_center(cell))
    run_for(0.02)

    assert starred == [(30, 1, True)]


def test_tapping_the_cell_body_still_recalls(surface):
    """The star's own protection must not have swallowed the CELL's tap —
    pressing anywhere else on "vintage wide bass" still loads it."""
    browser = open_browser(surface)
    cell = cell_for(browser, 30, 1)

    recalled = []
    surface.models.library.recallRequested.connect(
        lambda bank, program: recalled.append((bank, program)))

    # Left edge of the cell, well clear of the star's own right-anchored box.
    body = cell.mapToScene(QPointF(10, cell.height() / 2))
    press(surface.window, body)
    run_for(0.02)

    assert recalled == [(30, 1)]


def test_tapping_the_star_on_the_LOADED_preset_still_does_not_recall(surface):
    """The other row shape: the CURRENTLY LOADED preset's own star ("alenvers",
    30:0) draws a CURRENT-row treatment `cellRoot.current` may add on top —
    confirm that does not change the star's own hit-testing."""
    browser = open_browser(surface)
    cell = cell_for(browser, 30, 0)
    assert cell.property("current") is True, "must be pressing the LOADED one"

    recalled = []
    surface.models.library.recallRequested.connect(
        lambda bank, program: recalled.append((bank, program)))

    press(surface.window, star_center(cell))
    run_for(0.02)
    assert recalled == []


def test_hovering_a_cell_shows_its_sparkline_playing(surface, monkeypatch, tmp_path):
    """The feature itself: point at a cell with a real GIF on disk, and the
    delegate's `AnimatedImage` picks it up, decodes it, and PLAYS it —
    `frameCount` only reports the fixture's real value once the whole file
    has been parsed, which is what tells this apart from "merely loaded".

    Mac-dev-only by construction: `HoverHandler` has no touch analogue, so
    this never fires on the deployed panel — see `PresetBrowser.qml`'s own
    comment on the handler.
    """
    sparkline_dir = tmp_path / "sparklines"
    sparkline_dir.mkdir()
    shutil.copy(FIXTURES / "sample-sparkline.gif", sparkline_dir / "30-001.gif")
    monkeypatch.setattr(ui_model, "SPARKLINE_DIR", sparkline_dir)

    browser = open_browser(surface)
    cell = cell_for(browser, 30, 1)
    image = sparkline_image(cell)
    assert image.property("source").toString() == "", "must start unhovered"
    assert image.property("opacity") == 0

    center = cell.mapToScene(QPointF(cell.width() / 2, cell.height() / 2))
    hover(surface.window, center)
    run_for(0.15)  # the async decode is real disk + thread work, not a tick

    source = image.property("source").toString()
    assert source.endswith("30-001.gif"), source
    assert image.property("playing") is True
    assert image.property("frameCount") == 3, "the fixture's own frame count"
    assert image.property("opacity") == pytest.approx(0.88)

    # Moving off the cell must clear the preview, not leave a frozen frame.
    hover(surface.window, cell.mapToScene(QPointF(-40, -40)))
    run_for(0.05)
    assert image.property("source").toString() == ""
    assert image.property("opacity") == 0

    surface.assert_quiet()


def test_hovering_a_preset_with_no_capture_shows_nothing(surface, monkeypatch, tmp_path):
    """The graceful-degradation half: four presets in the real corpus have no
    audio capture at all and so will never have a sparkline file (see
    TODO.md); this fixture's own "tape melody" (33:84) stands in for one.

    The load-bearing assertion is `assert_quiet()`. `Ui.sparklineUrl()`
    returning "" for a missing file is what keeps `AnimatedImage.source`
    from ever being pointed at one — the alternative, binding straight to a
    maybe-missing path and reading `status === Error`, is a Qt WARNING that
    `qtlog.install()` would route into the fault system, flashing FAULT for
    a preset that simply has no preview yet.
    """
    monkeypatch.setattr(ui_model, "SPARKLINE_DIR", tmp_path / "sparklines")

    browser = open_browser(surface)
    cell = cell_for(browser, 33, 84)
    image = sparkline_image(cell)

    hover(surface.window, cell.mapToScene(QPointF(cell.width() / 2, cell.height() / 2)))
    run_for(0.1)

    assert image.property("source").toString() == ""
    assert image.property("opacity") == 0
    surface.assert_quiet()


################################################################################
# Saved settings — a cell of their own, after their preset
################################################################################
#
# The fixture seeds one, "verse" on 30:1 (`tests/surface.py`'s
# `SAMPLE_SETTINGS`). A setting is the 76px cell with no star, its own name
# in the name face and "↳ <preset>" in the faint ink beneath. A tap recalls
# it; a long-press opens RENAME/DELETE, which takes the surface the way every
# other modal does.

def setting_cell(browser, setting_id: int = 1):
    results = next(c for c in browser.childItems()
                   if "GridView" in c.metaObject().className())
    for item in results.property("contentItem").childItems():
        if item.property("settingId") == setting_id:
            return item
    raise AssertionError(f"no delegate for setting {setting_id} — off screen?")


def texts_under(item) -> list[str]:
    return [t.property("text") for t in
            descend(item, lambda c: "Text" in c.metaObject().className())
            if t.isVisible()]


def hold(window, point: QPointF, seconds: float = 0.7) -> None:
    """A long press: down, held past the threshold, up — real wall clock,
    since the hold is a `Timer` and `freeze_animations` cannot reach one."""
    p = point.toPoint()
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, p)
    run_for(seconds)
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, p)
    run_for(0.05)


def _tap(item):
    tap = next(child for child in item.children()
               if "TapHandler" in child.metaObject().className())
    assert tap.property("enabled"), f"{item.objectName()} answers no finger"
    tap.tapped.emit(None, None)
    run_for(0.05)


def test_a_setting_cell_is_drawn_after_its_preset(surface):
    browser = open_browser(surface)
    preset = cell_for(browser, 30, 1)
    setting = setting_cell(browser)
    def named(item):
        return descend(item, lambda c: c.objectName() == "settingCell")
    assert len(named(setting)) == 1, "the setting's cell does not wear its name"
    assert named(preset) == [], "a PRESET'S cell is wearing `settingCell`"
    assert setting.property("isSetting") is True
    assert preset.property("isSetting") is False

    # NEXT IN READING ORDER: the grid flows left to right, so "after" is
    # the next slot along, or the start of the next row.
    def slot(item):
        return (round(item.y()), round(item.x()))
    later = sorted((slot(c), c.property("settingId"), c.property("bank"),
                    c.property("program"))
                   for c in setting.parentItem().childItems()
                   if c.property("bank") is not None)
    order = [(sid, bank, program) for _s, sid, bank, program in later]
    at = order.index((-1, 30, 1))
    assert order[at + 1] == (1, 30, 1), (
        f"the setting is not the cell after its preset: {order}")

    shown = texts_under(setting)
    assert "verse" in shown, f"the setting's own name is not drawn: {shown}"
    assert "↳ vintage wide bass" in shown, (
        f"the preset it belongs to is not named beneath it: {shown}")
    assert not any(t in ("★", "☆") for t in shown), \
        "a setting cell carries a star — the flag is the preset's"
    surface.assert_quiet()


def test_tapping_a_setting_cell_recalls_it(surface):
    browser = open_browser(surface)
    setting = setting_cell(browser)
    recalled, presets = [], []
    surface.models.library.settingRecallRequested.connect(recalled.append)
    surface.models.library.recallRequested.connect(
        lambda bank, program: presets.append((bank, program)))

    press(surface.window, setting.mapToScene(
        QPointF(setting.width() / 2, setting.height() / 2)))
    run_for(0.02)

    assert recalled == [1]
    assert presets == [], "a setting tap also asked for the bare preset"
    assert not surface.models.view.browsing, \
        "a setting tap leaves the browser up, which a preset tap never does"
    surface.assert_quiet()


def test_long_press_opens_rename_and_delete(surface):
    browser = open_browser(surface)
    setting = setting_cell(browser)
    recalled = []
    surface.models.library.settingRecallRequested.connect(recalled.append)

    hold(surface.window, setting.mapToScene(
        QPointF(setting.width() / 2, setting.height() / 2)))

    assert surface.models.view.settingActions == 1, \
        "a long-press did not open the actions for THIS setting"
    assert surface.models.view.modal, "the actions do not take the surface"
    assert recalled == [], "the long-press ALSO recalled the setting"
    assert not browser.isEnabled(), \
        "the browser is still live behind the actions — covering is not disabling"
    modal = surface.find("settingActionsModal")
    assert modal.isVisible()

    # RENAME: an editor prefilled with the name, and its OK asks the library.
    renamed = []
    surface.models.library.settingRenameRequested.connect(
        lambda sid, name: renamed.append((sid, name)))
    _tap(surface.find("settingRename"))
    editor = descend(modal, lambda c: c.objectName() == "settingNameEditor")[0]
    assert editor.isVisible() and editor.property("text") == "verse"
    editor.setProperty("text", "chorus")
    run_for(0.02)
    _tap(descend(editor, lambda c: c.objectName() == "settingNameOk")[0])
    assert renamed == [(1, "chorus")]
    assert surface.models.view.settingActions == -1, "RENAME left it open"

    # DELETE: twice, because the first tap only arms it.
    surface.models.library.setSettings(SAMPLE_SETTINGS)
    surface.models.view.settingActions = 1
    run_for(0.05)
    deleted = []
    surface.models.library.settingDeleteRequested.connect(deleted.append)
    _tap(surface.find("settingDelete"))
    assert deleted == [], "one tap deleted it — DELETE must be confirmed"
    _tap(surface.find("settingDelete"))
    assert deleted == [1]
    assert surface.models.view.settingActions == -1
    surface.assert_quiet()
