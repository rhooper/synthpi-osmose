################################################################################
# test_press.py — every tap target on every page must react to being pressed.
#
# There is no cursor and no hover on this panel, and the surface deliberately
# hides the pointer, so a press highlight is the ONLY confirmation that a tap
# landed on the thing it was aimed at. An inert control is indistinguishable
# from a broken one.
#
# ─── IT WAS DELETED AT B7 AND FIVE FILES WENT ON CALLING IT THE GATE ────────
#
# Added 2026-07-29 (`06b76ca`), deleted with v1's suite at B7 (`0d0abc4`), and
# named as the gate by `CLAUDE.md`, `AppShell.qml`, `ScrollHint.qml`,
# `docs/UI_DESIGN.md` and `docs/THEORY_OF_OPERATION.md` for the whole time it
# did not exist. The 2026-08-02 documentation audit found it and asked
# whether it had ever existed; `git log --all --diff-filter=D` is what
# answered. (That audit was removed 2026-08-04; `git log --diff-filter=D
# --name-only -- docs/` retrieves it.)
#
# THAT IS THE THIRD INSTANCE OF ONE PATTERN. `tests/test_design.py` went the
# same way and took `gen_hues.py --check` with it — every colour table in
# `Theme.qml` unpoliced for as long as nobody thought to type the command. The
# rule CLAUDE.md drew from it is written down: *when a suite is deleted, the
# things OTHER files claim it does are deleted with it silently; `grep -rn` for
# the deleted path is what finds them.* The rule was written and the grep was
# not run.
#
# ─── WHAT THIS COVERS THAT THE PER-PANEL SWEEPS DO NOT ──────────────────────
#
# `test_modals.py` sweeps the patch detail, `test_matrix_editor.py` sweeps the
# grid AND the value palette, `test_header.py` sweeps the resting surface.
# Every one of them walks ONE arrangement. Nothing walked all nine pages, which
# is where a control added to the Arp or the Assign page would sit inert with
# nothing to notice it — exactly the case the sweep-over-a-list argument is
# about.
#
# THE MODAL INVARIANT IS NOT HERE. `AppShell.qml:233` says "with a modal up the
# sweep must reach NOTHING", and that IS asserted —
# `test_modals.py::test_a_modal_leaves_NOTHING_beneath_it_reachable`, per modal,
# by name. The comment points at the wrong file and the claim itself is sound;
# it is corrected there rather than duplicated here.
################################################################################

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from .surface import Surface, appearance, describe, run_for, tap_targets

#: Targets with no business changing appearance, and the reason each is exempt.
#: Anything not named here must react.
#:
#: ONE ENTRY, AND IT IS MEASURED. v1's list held two — a dimming scrim whose
#: whole job is to swallow taps, and a dropdown body whose ROWS react where it
#: does not. Neither carries a handler on this surface.
#:
#: A sentence per entry, because an exemption that outlives its reason is a
#: rule nobody is enforcing — the same argument `test_modals.INHERITED_SMALL`
#: makes about its two.
EXEMPT: dict[str, str] = {
    "filterClear": (
        "the ✕ inside a filter button. It OVERLAPS the button's own handler, "
        "so pressing it leaves `clearTap.pressed` false and lights the BUTTON "
        "instead — measured directly: `self: False  parent(button): True`. "
        "The control does answer a finger; the reaction belongs to the item "
        "underneath it, and `appearance()` reads only the target's own "
        "subtree. A press colour was written here and removed again because "
        "it would never have become true."),
}

#: A fingertip. Anything smaller is a target you cannot hit reliably on glass,
#: whatever it looks like.
MIN_TARGET = 28


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def pages(surface) -> list[str]:
    """Every page the parameter map declares, in its order.

    FROM THE MAP AND NOT A LIST HERE, which is the whole point of a sweep: a
    tenth page added to the YAML is swept without anybody remembering to add
    it, and that is the case a hand-written list gets wrong.
    """
    return list(surface.models.view.pages)


def swept(surface) -> list:
    """Every visible, reachable target on the page that is up."""
    return [(item, handler) for item, handler in tap_targets(surface.window)
            if item.objectName() not in EXEMPT]


def test_the_sweep_finds_something_to_press_on_every_page(surface):
    """NON-VACUITY, per page, and it is the assertion that matters most.

    A walk that finds nothing passes every assertion below it — which is how
    the tag chips escaped v1's sweep for their whole existence (the fixture's
    preset carried no tags, so the chips rendered with their handlers off), how
    the activity lane escaped it (invisible on an idle device), and how the
    value palette escaped this project's newest sweep until 2026-08-03. A floor
    per page is the cheap defence.
    """
    thin = {}
    for page in pages(surface):
        surface.models.view.go(page)
        run_for(0.06)
        found = swept(surface)
        if len(found) < 4:
            thin[page] = len(found)
    assert not thin, (
        f"these pages offer almost nothing to press, so every assertion in "
        f"this file holds vacuously for them: {thin}")


def test_every_tap_target_on_every_page_is_big_enough_for_a_finger(surface):
    """28px in the SMALLER dimension, measured both ways rather than assuming.

    A control is wide and short or tall and narrow; which axis could fail is a
    property of the control and not of the rule.
    """
    small = []
    for page in pages(surface):
        surface.models.view.go(page)
        run_for(0.06)
        for item, _handler in swept(surface):
            if min(item.width(), item.height()) < MIN_TARGET:
                small.append(f"{page}: {describe(item)}")
    assert not small, (
        "%d target(s) are under the %dpx finger minimum:\n  %s"
        % (len(small), MIN_TARGET, "\n  ".join(sorted(set(small)))))


def test_every_tap_target_on_every_page_REACTS_to_being_pressed(surface):
    """The press highlight is the only confirmation a tap landed.

    ─── PRESSING REAL THINGS CHANGES REAL STATE ────────────────────────────

    Three ways, and all three have bitten this project:

      · a TAB changes the page, which rebuilds the control row and DESTROYS
        every item collected before it — after which `parentItem()` on one
        raises `Internal C++ object already deleted` from a walk that has
        nothing to do with the press.
      · the PRESET PANEL opens the patch detail, after which `ViewState.modal`
        disables the whole surface. v1's sweep hit PRESETS first and reported
        seven false failures from one real tap.
      · a MODAL has to be shut again or every target after it sits on an
        item that receives no input.

    So the page is restored and the tree RE-WALKED every round rather than
    collected once.

    ─── AND `id()` IS NOT AN IDENTITY UNLESS THE WRAPPER IS HELD ────────────

    This test spent its whole life pressing four of the seventeen controls on
    the FX page. `tap_targets()` builds a FRESH PySide wrapper per walk, the
    previous list is dropped at the end of the round, and CPython recycles the
    addresses — so `seen`, keyed by `id()`, referred to objects that no longer
    existed. MEASURED 2026-08-03, two walks of one page:

        ids kept when the wrappers are DROPPED   0 of 17
        ids kept when the wrappers are HELD     17 of 17

    Nothing was ever removed from `todo`, so `todo[0]` handed back the same
    control until the 200-round cap fired and the page was abandoned. Across
    nine pages: **1,406 presses, 84 distinct labels, 41 real items.** The arp
    page's START/STOP — the control that starts the clock, and one of the nine
    this file was restored in order to find — was never reached at all, and
    MEASURED: made inert, the sweep PASSED.

    `assert pressed >= 40` did not save it. 1,406 repeats satisfy it, so the
    non-vacuity guard was itself vacuous — a floor counting the wrong thing.
    It counts DISTINCT items now.

    `kept` is the fix and it is doing real work rather than silencing a linter:
    holding a reference is what makes shiboken hand back the same wrapper, and
    it is the only reason `id()` means anything here. `seen` is per PAGE
    because the test is "every target on every page" and the header is on all
    of them.
    """
    inert, pressed, kept = [], 0, []
    dirty = True

    for page in pages(surface):
        # MATRIX (`points`) IS SWEPT ELSEWHERE, ON PURPOSE — since its
        # 2026-08-06 promotion to a page of its own it is reachable here for
        # the first time, and it needs restoration this generic loop does not
        # attempt: a pressed cell opens the value picker (swapping the grid's
        # whole Repeater for the palette's), a pressed cell can disconnect
        # the selection MUTE is `enabled` on, a pending tap arms a deferred
        # picker-open, and the GRID/MODULES toggle swaps the whole band. Four
        # restorations, each papering over the sweep's OWN presses changing
        # its OWN state — exactly the shape `test_matrix_editor.py::
        # test_every_target_on_the_matrix_editor_REACTS_to_being_pressed`
        # already builds, scoped to the band, plus `_into_view` scrolling for
        # cells the Flickable renders below the fold (unlike `PresetBrowser`'s
        # virtualised GridView, every row here is INSTANTIATED and merely
        # CLIPPED, so `isVisible()` reports true for a row this walk cannot
        # actually reach — the fold trap, `CLAUDE.md`'s own words). Duplicating
        # all four here would be duplicating that file; the finger-minimum and
        # non-vacuity sweeps above still cover this page, since neither needs
        # any of that restoration.
        if page == "points":
            continue
        seen: set[int] = set()
        dirty = True
        for _round in range(200):
            # Restore FIRST, every round: the previous press may have opened a
            # modal or changed the page under the iteration.
            # ONLY WHAT MOVED. Restoring is required — a press can open a
            # modal or change the page under the iteration — but writing a flag
            # that is already false and re-entering the page that is already up
            # costs a full page rebuild per target, and there are ~350 of them.
            # `dismissModals` and not a list of flags: SAVE and a setting's
            # RENAME/DELETE joined the two this used to name, and a modal the
            # list missed would leave every later target disabled under it.
            if surface.models.view.modal:
                surface.models.view.dismissModals()
                dirty = True
            if surface.models.view.page != page:
                surface.models.view.go(page)
                dirty = True
            if dirty:
                run_for(0.03)
                dirty = False

            todo = [(i, h) for i, h in swept(surface) if id(i) not in seen]
            if not todo:
                break
            item, _handler = todo[0]
            # HELD, not merely noted. See the docstring: without the reference
            # the wrapper is collected, its address is reused, and `seen` stops
            # meaning anything at all.
            seen.add(id(item))
            kept.append(item)

            at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
            point = QPoint(int(at.x()), int(at.y()))
            if not (0 <= point.x() < surface.window.width()
                    and 0 <= point.y() < surface.window.height()):
                continue

            # DESCRIBED WHILE IT IS STILL ALIVE. A press can destroy its own
            # target — a tab rebuilds the page under itself — and `describe`
            # calls `mapToScene`, so building the failure message afterwards
            # raises `Internal C++ object already deleted` from the reporting
            # rather than from the thing being reported on.
            try:
                label = f"{page}: {describe(item)}"
                before = appearance(item)
                QTest.mousePress(surface.window, Qt.LeftButton,
                                 Qt.NoModifier, point)
                # ONE FRAME, NOT FORTY MILLISECONDS. `freeze_animations()`
                # zeroes every Theme duration, so a press highlight is a
                # binding re-evaluation and needs the event loop pumped rather
                # than wall clock spent. At ~350 targets the difference was
                # 184 s of suite time.
                run_for(0.006)
                during = appearance(item)
                QTest.mouseRelease(surface.window, Qt.LeftButton,
                                   Qt.NoModifier, point)
                run_for(0.006)
            except RuntimeError:
                # Destroyed by its own press — a tab rebuilding the page under
                # itself. `test_header.py` covers the tabs directly.
                continue

            pressed += 1
            if before == during:
                inert.append(label)

    # COVERAGE IS ASSERTED, NOT ASSUMED — AND IT COUNTS DISTINCT ITEMS.
    # `pressed` alone was satisfied by 1,406 presses of 84 things, which is
    # what the identity bug produced: a floor that counts the right number of
    # the wrong noun cannot tell a sweep from a loop.
    assert pressed >= 100, (
        f"only {pressed} DISTINCT targets were pressed across "
        f"{len(pages(surface))} pages — the sweep is not sweeping. There are "
        f"~137 target slots over the nine pages; if this has dropped, either a "
        f"page stopped rendering or `seen` has stopped identifying items.")
    assert not inert, (
        "%d tap target(s) look identical while held, so a player cannot tell a "
        "tap that landed from one that missed:\n  %s"
        % (len(inert), "\n  ".join(sorted(set(inert)))))


def test_a_filter_menu_row_reacts_while_held(surface):
    """The named, DETERMINISTIC case for the one target the sweep meets only
    by luck.

    The sweep above reaches a filter menu's rows only if it arrives while the
    menu is still open — the menu shuts itself 6 s after opening, so whether
    the rows are swept at all depends on how fast the walk gets there, and on
    2026-08-03 a change in suite timing made the sweep reach one consistently
    and find it INERT: the delegate's colour was `on ? fade : "transparent"`
    with no pressed term anywhere, from the menu's first day. A gate that
    passes when you check it and fails when the machine is busy is the trap
    list's worst kind, so the row gets a test that opens the menu on purpose
    and holds a finger on it.
    """
    from osmose.qt import probe

    surface.models.view.go("presets")
    run_for(0.06)
    browser = surface.named("presetBrowser")
    groups = surface.models.library.filterGroups
    assert groups, "the fixture's library offers no filter menus"
    browser.setProperty("openGroup", groups[0]["group"])
    run_for(0.06)

    panel = next(p for p in probe.find_all(surface.window, "filterMenuPanel")
                 if p.property("visible"))

    def inside(item) -> bool:
        walk = item
        while walk is not None:
            if walk is panel:
                return True
            walk = walk.parentItem()
        return False

    rows = [item for item, _handler in tap_targets(surface.window)
            if inside(item) and item.height() == 38]
    assert rows, "the open menu offered no rows — the fixture changed shape"

    row = rows[0]
    at = row.mapToScene(QPointF(row.width() / 2, row.height() / 2))
    point = QPoint(int(at.x()), int(at.y()))
    before = appearance(row)
    QTest.mousePress(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    run_for(0.006)
    during = appearance(row)
    QTest.mouseRelease(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    run_for(0.006)

    assert before != during, (
        "a filter menu row looks identical while a finger is on it")
