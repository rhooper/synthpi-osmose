################################################################################
# test_screensaver.py — the screensaver's pieces, and the whole-patch property
# the matrix model exposes for anything drawing the patch as a structure.
#
# Two subjects, in one file because they were one contract:
#
#   `Matrix.points`   — the ONE whole-patch view QML can reach. `grid` is
#                       windowed to twelve columns and `navigator` is a
#                       per-column marginal, so before this existed nothing
#                       drawing the patch AS A STRUCTURE had an honest source.
#                       The committed capture spans 52 columns, which is what
#                       makes "whole-matrix, not the window" assertable at all.
#                       Its first reader was the molecule piece; it stays
#                       because the next such reader will need it.
#
#   the pieces        — every one of them put on screen, because for the
#                       whole early life of this file the molecule was the
#                       ONLY piece any test ever entered: `index` was set to
#                       5 and to nothing else, and the others existed in the
#                       suite only as strings in a `names` list. THE SIXTH
#                       FIXTURE TRAP: a piece is a STATE of one `Loader`,
#                       exactly as the value palette is a state of the matrix
#                       grid, and a state no test enters is a state nothing
#                       checks.
#
# THE MOLECULE AND THE CHAIN WERE REMOVED 2026-09-25, on the owner's call —
# the two Qt Quick 3D pieces, with `tests/rhi.py` and
# `tests/test_screensaver_3d.py`, the out-of-process route that photographed
# them on a real platform. `git log --diff-filter=D --name-only` finds all of
# it. What they left behind is the shape: a piece silenced BY NAME on its own
# fact, a pool that adapts, and pixels compared with the same surface later.
#
# Design: docs/superpowers/specs/archive/2026-08-03-more-screensavers-design.md.
################################################################################

import itertools
import math

import pytest
from PySide6.QtCore import Q_ARG, Q_RETURN_ARG, QMetaObject, Qt
from PySide6.QtGui import QColor

from osmose.core import patch_points
from osmose.qt.models.matrix import Matrix

from .surface import Surface, descend, run_for, sample_cells


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def _call(item, name, arg):
    """Invoke a QML function taking one argument and returning a value."""
    return QMetaObject.invokeMethod(
        item, name, Qt.ConnectionType.DirectConnection,
        Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", arg))


def _call0(item, name):
    """Invoke a QML function taking no arguments and returning a value."""
    return QMetaObject.invokeMethod(
        item, name, Qt.ConnectionType.DirectConnection,
        Q_RETURN_ARG("QVariant"))


def _as_list(value):
    """A QML `var` list crosses as a plain list OR as a QJSValue, depending on
    whether it came back as the Python list we assigned or as one JavaScript
    built — `cycle` is both, by design, since an empty `order` falls back to a
    JS-built default. Normalising here rather than at each call site, because
    which one you get is not a property of the assertion."""
    return list(value.toVariant() if hasattr(value, "toVariant") else value)


def _variant(value):
    """A QML `var` object crosses as a QJSValue or as plain Python — same
    asymmetry `_as_list` normalises, for dicts and nested frames."""
    return value.toVariant() if hasattr(value, "toVariant") else value


#: Every third pixel each way — 134 x 427 = 57,218 sample points of the
#: 1280x400 panel. A ninth of the work for a question whose answers are all in
#: the thousands; nothing here is looking for a one-pixel difference.
STRIDE = 3


def _chassis(saver):
    """The colour the saver paints under every piece.

    Read off the QML rather than named here, so "is anything drawn" cannot be
    quietly answered by a background that changed colour.
    """
    for child in saver.childItems():
        if "Rectangle" in child.metaObject().className():
            return child.property("color").rgb()
    raise AssertionError("the screensaver has no background rectangle")


def _lit(image, chassis):
    """Sample points that are NOT the background."""
    return sum(1
               for y in range(0, image.height(), STRIDE)
               for x in range(0, image.width(), STRIDE)
               if image.pixel(x, y) != chassis)


def _differ(before, after):
    """Sample points that changed between two frames of the SAME surface."""
    return sum(1
               for y in range(0, before.height(), STRIDE)
               for x in range(0, before.width(), STRIDE)
               if before.pixel(x, y) != after.pixel(x, y))


def _running_under(item):
    """Every Timer and every Animation still going, anywhere at or under `item`.

    `childItems()` for the walk because that is what "on screen" means, and
    `children()` for the leaves because a Timer is a QObject child and never a
    visual one — the same asymmetry `test_header`'s frozen-surface sweep uses.
    """
    found = []
    for owner in [item] + descend(item, lambda c: True):
        for child in owner.children():
            name = child.metaObject().className()
            if ("Timer" in name or "Animation" in name) \
                    and child.property("running"):
                found.append((name, owner.objectName()
                              or owner.metaObject().className()))
    return found


# ── Matrix.points ─────────────────────────────────────────────────────────────

def test_points_is_the_whole_patch_and_not_the_window():
    matrix = Matrix()
    # Nothing read yet is an empty LIST — a binding never sees undefined, the
    # same rule every other Property on this model follows.
    assert matrix.points == []

    cells = sample_cells()
    matrix.set_cells(cells)
    expected = patch_points.points(cells)
    got = matrix.points

    assert {(p["row"], p["col"]) for p in got} \
        == {(p.row, p.col) for p in expected}
    # The capture's columns span 52 — more than four windows — so agreeing
    # with `patch_points.points` here is agreeing about the WHOLE matrix,
    # which is exactly what `grid` cannot say.
    cols = sorted(p["col"] for p in got)
    assert cols[-1] - cols[0] > patch_points.WINDOW

    # The fields the molecule read, present on every entry — plus, since
    # 2026-08-05, `brief` and `edited`, added originally for the MODULES
    # prototype (removed 2026-08-11, see CLAUDE.md); `edited` is still read
    # for this same reason by the molecule/chain screensavers themselves,
    # since 2026-08-09.
    for p in got:
        assert set(p) == {"row", "col", "value", "muted", "kind", "section",
                          "brief", "edited"}


def test_points_carry_the_pending_overlay():
    """An unconfirmed edit is drawn here exactly as the grid draws it.

    `points` reads `_shown` — the dump with `_pending` laid over it — because
    the saver and the editor must not disagree about the loaded patch during
    the ~10 s between a write and its readback.
    """
    matrix = Matrix()
    cells = sample_cells()
    matrix.set_cells(cells)
    first = patch_points.points(cells)[0]
    assert not first.muted, "the capture holds no muted points — that is why "\
                            "this test can use one to prove the overlay"

    matrix.set_pending(((first.row, first.col, first.value, True,
                         first.dec_hi, first.dec_lo),))
    shown = {(p["row"], p["col"]): p for p in matrix.points}
    assert shown[(first.row, first.col)]["muted"] is True


# ── All six pieces ────────────────────────────────────────────────────────────

def test_EVERY_piece_DRAWS_and_KEEPS_MOVING(surface):
    """All six, in the currency the panel is actually denominated in: PIXELS.

    THE FIFTH FIXTURE TRAP, AGAIN, AND IN ITS SIXTH PLACE. Every other test in
    this file sets `index` to 5 or reads `advance()` as a function, so five of
    the six pieces had never been on screen in the suite at all — `names` and
    `count` agreed with `SAVER_PIECES`, `advance` walked the order correctly,
    and any one of `lissajous`, `partials`, `chladni`, `aurora`, `arpeggio`
    could have been throwing in a binding and drawing nothing. A piece is a
    STATE of one `Loader`, exactly as the matrix editor's value palette is a
    state of the grid, and a state no test enters is a state nothing checks.

    WHY PIXELS AND NOT ITEMS. Counting `Rectangle`s was what the molecule's own
    test did and it is the wrong currency for this question: aurora is five
    rectangles, and five rectangles whose gradients had all gone transparent
    would satisfy every count and light nothing. It is also the wrong currency
    for MOVEMENT — arpeggio's keys never move, they change COLOUR, so a sweep
    over x/y/opacity reports the one piece whose whole picture is a travelling
    light as almost stationary. Measured: 1 of 49 items "moved" in 0.3 s, where
    990 sample points changed.

    THIS IS NOT A PIXEL GATE AND CANNOT BECOME ONE. A gate compares against a
    stored image, and two surfaces built moments apart hold different phases of
    the dwell cycle — which is exactly why `test_header`'s frozen-surface
    sweep exempts this subtree and why CLAUDE.md records that there is no gate
    on the savers and there cannot be one. Every comparison here is a frame of
    ONE surface against a LATER frame of the same surface, so it is phase-
    independent by construction: it asks "is anything lit" and "is what is lit
    in a different place a third of a second later", never "does this look like
    the picture we kept".

    WHAT IT DOES NOT PROVE. Burn-in is an hours-long process and this window is
    0.35 s, so this is a proxy: it catches a piece that is STILL, which is the
    failure that matters, and says nothing about whether a piece's bright
    pixels are well distributed over a whole dwell. The floors are two orders
    below the measured values (2026-08-03, offscreen):

        lissajous  lit   605   moved   984        chladni  lit  1694  moved 1601
        partials   lit  9064   moved  9390        aurora   lit 57009  moved 2862
        arpeggio   lit 17728   moved   990

    CHLADNI'S ROW IS RE-MEASURED TOO (2026-08-04), for the same reason and by
    the same rule: it was 1676 / 1311 while the piece opened at a fixed m = 4,
    n = 2 and crept through the modes, and the request to make it "change more
    rapidly ... from a random setup" invalidated the second number by
    construction. Six runs, worst of each kept: lit 1694-1787, moved
    1601-1745. `lit` barely moves — the same 690 dots, the same range of mode
    numbers — and `moved` is up ~30%, which IS the change that was asked for.
    The other four are untouched by any of it.

    Aurora is the one to watch: it lights the whole panel and changes 5% of it
    in a third of a second, because it is deliberately the slow one. Any floor
    tight enough to be interesting for partials would fail it, and widening the
    window until it did not would put seconds on the suite for no new fault.

    THE TWO Qt QUICK 3D PIECES (2026-08-05 to 2026-09-25) took a different
    branch here — `View3D` draws nothing on the software scene graph, so
    their pixels were asked for out of process. That branch went with them;
    every piece is in pixels again.
    """
    surface.models.device.set_idle_state("saver")
    saver = surface.find("screensaver")
    chassis = _chassis(saver)
    names = _as_list(saver.property("names"))
    stage = [c for c in saver.childItems()
             if "Loader" in c.metaObject().className()]
    assert len(stage) == 1, (
        "the saver holds %d Loaders. ONE, with a fade, is the design: two "
        "cross-faded loaders means two pieces' timers running at once, "
        "briefly double the cost, on the machine least able to afford it"
        % len(stage))
    stage = stage[0]

    for i, name in enumerate(names):
        saver.setProperty("index", i)
        run_for(0.25)
        assert stage.property("item") is not None, \
            f"the Loader holds nothing on piece {i} ({name})"

        before = surface.window.grabWindow()
        lit_points = _lit(before, chassis)
        assert lit_points > 100, (
            f"{name} lit {lit_points} of {STRIDE}-sampled points — it is a "
            "blank panel, and a blank panel for a whole dwell reads as a hang")

        run_for(0.35)
        moved = _differ(before, surface.window.grabWindow())
        assert moved > 100, (
            f"{name} changed {moved} sample points in 0.35 s. This panel has "
            "no backlight control and no DPMS, so KEEPING MOVING is the whole "
            "of the burn-in mitigation and a still piece defeats the reason "
            "the screensaver exists at all")

    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_NOTHING_IN_THE_SAVER_RUNS_WHILE_IT_IS_NOT_SHOWING(surface):
    """The blind spot the frozen-surface exemption leaves, and it is a real one.

    `test_a_frozen_surface_has_NOTHING_still_moving_in_it` walks every Timer
    and every Animation on the surface and requires them stopped — and exempts
    this subtree, correctly and by subtree, because a saver that stops moving
    is a burnt-in panel. But the exemption is UNCONDITIONAL: it applies while
    the saver is off just as much as while it is up, so the one file that
    inventories running timers is structurally incapable of noticing one
    running in here at any time.

    And `Screensaver.qml`'s own header states the opposite invariant in
    capitals — EVERYTHING STOPS WHEN IT IS NOT SHOWING, "this is a 1 GB Pi 4
    and an animation that runs while nobody is looking costs frames for as long
    as the instrument is on". Nothing asserted it. Every piece gates its Timer
    on `root.active` and the `Loader` unloads with it, so it holds today; what
    it lacked was anything that would notice it stopping to.

    Asserted in BOTH directions in one test on purpose. "Nothing is running" is
    an assertion of the form *X is not in the output*, which dies quietly the
    day the saver has no timers left to run — so the same walk has to find them
    running while it IS showing, or a piece that had gone permanently still
    would pass the half that matters.
    """
    saver = surface.find("screensaver")

    for state in ("awake", "dim"):
        surface.models.device.set_idle_state(state)
        surface.settle(0.05)
        still = _running_under(saver)
        assert not still, (
            "%d thing(s) running inside the screensaver while the panel is %s: "
            "%s" % (len(still), state, still))
        stage = next(c for c in saver.childItems()
                     if "Loader" in c.metaObject().className())
        assert stage.property("item") is None, \
            f"the saver still holds a loaded piece while the panel is {state}"
        assert not saver.isVisible(), \
            f"the saver is on screen while the panel is {state}"

    # ...and the other direction, without which the above is satisfied by a
    # screensaver that has stopped moving altogether.
    surface.models.device.set_idle_state("saver")
    surface.settle(0.05)
    assert _running_under(saver), \
        "nothing is running inside the screensaver while it IS showing"
    assert saver.isVisible()

    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


# ── The names ─────────────────────────────────────────────────────────────────

def test_the_names_still_say_what_the_pieces_are(surface):
    saver = surface.find("screensaver")
    # A QML `var` list crosses as a QJSValue, which is not iterable.
    assert saver.property("names").toVariant() == [
        "lissajous", "partials", "chladni", "aurora", "arpeggio",
        "spectrogram"]
    assert saver.property("count") == 6


# ── --saver-order and --saver-now ─────────────────────────────────────────────

def test_the_python_and_qml_piece_lists_are_THE_SAME_LIST():
    """`SAVER_PIECES` is a second copy, and this is what makes that safe.

    The QML must keep its own `names` — `silent()` asks whether a piece is the
    spectrogram BY NAME, and the `Loader` switches on the INDEX, so the QML is the
    authority on which index is which piece and cannot delegate it. Python
    needs the list too, so `--saver-order chladni` can fail at STARTUP rather
    than silently drop a piece from the cycle an hour later.

    Two copies with no join is the `--saver -1` fault exactly — a list restated
    in a second file going stale in the change that adds to it. This is the
    join, and it is the same answer `Modal.inset` got.
    """
    from osmose.qt.idle import SAVER_PIECES
    assert SAVER_PIECES == ("lissajous", "partials", "chladni",
                            "aurora", "arpeggio", "spectrogram")


def test_the_qml_agrees_with_SAVER_PIECES(surface):
    """The other half of the join — read off the live QML, not off a constant."""
    from osmose.qt.idle import SAVER_PIECES
    saver = surface.find("screensaver")
    assert tuple(_as_list(saver.property("names"))) == SAVER_PIECES
    assert saver.property("count") == len(SAVER_PIECES)


def test_an_order_is_resolved_from_names_AND_indices():
    from osmose.qt.idle import resolve_saver_order
    assert resolve_saver_order("chladni,aurora") == [2, 3]
    assert resolve_saver_order("2,3") == [2, 3]
    # Mixed, because a piece identified off a render_ui PNG is an index and a
    # piece a person means is a name.
    assert resolve_saver_order("chladni,3") == [2, 3]
    assert resolve_saver_order(" chladni , aurora ") == [2, 3]
    # DUPLICATES ARE MEANINGFUL: there is no other way to weight a piece.
    assert resolve_saver_order("chladni,aurora,chladni") == [2, 3, 2]


def test_a_bad_order_NAMES_THE_CHOICES(monkeypatch):
    """An error that says only "bad piece" sends the reader to find the list."""
    from osmose.qt.idle import resolve_saver_order
    with pytest.raises(ValueError, match="chladn"):
        resolve_saver_order("chladn")
    with pytest.raises(ValueError, match="lissajous"):   # ...and lists them
        resolve_saver_order("chladn")
    with pytest.raises(ValueError, match="does not exist"):
        resolve_saver_order("99")
    with pytest.raises(ValueError, match="empty"):
        resolve_saver_order(" , ")


def test_advance_WALKS_THE_ORDER_and_not_the_raw_index(surface):
    """Stepping the index by one ignores the order while looking correct.

    That is the trap here: the default order IS 0..5, so an `advance` that
    added one would pass every test written against the default and every
    check made by eye, and only ever be wrong for somebody who used the flag.
    """
    surface.models.matrix.set_cells(sample_cells())
    saver = surface.find("screensaver")
    saver.setProperty("order", [5, 1, 3])
    assert _call(saver, "advance", 5) == 1
    assert _call(saver, "advance", 1) == 3
    assert _call(saver, "advance", 3) == 5      # wraps within the order
    # A piece OUTSIDE the order still lands back inside it rather than
    # stranding the cycle — indexOf gives -1 and the walk starts from the top.
    assert _call(saver, "advance", 2) in (5, 1, 3)


def test_an_order_of_ONE_never_advances_and_never_fades(surface):
    surface.models.matrix.set_cells(sample_cells())
    saver = surface.find("screensaver")
    saver.setProperty("order", [3])
    assert _call(saver, "advance", 3) == 3
    assert tuple(_as_list(saver.property("cycle"))) == (3,)

    # ...AND "NEVER FADES" IS A SECOND CLAIM, WHICH THE TWO LINES ABOVE DO NOT
    # MAKE. They say `advance` would return the piece already up; the reason
    # that matters is the DWELL TIMER, whose `running` carries the whole of it
    # (`root.active && root.cycle.length > 1`). With the timer left running the
    # fade still plays every dwell — darkening the panel to black and bringing
    # the SAME drawing back, which reads as a glitch rather than as a cycle —
    # and every assertion above still holds. The test named it and did not
    # reach it.
    timers = [child for child in saver.children()
              if "Timer" in child.metaObject().className()]
    assert len(timers) == 1, "the saver's dwell is no longer its only Timer"
    dwell = timers[0]

    surface.models.device.set_idle_state("saver")
    surface.settle(0.05)
    assert not dwell.property("running"), \
        "a one-piece order still runs the dwell, so it fades to the same piece"

    # The other direction, or the assertion above is satisfied by a dwell that
    # never runs at all and a saver that never cycles.
    saver.setProperty("order", [])
    surface.settle(0.05)
    assert dwell.property("running"), "the default order does not cycle at all"
    surface.models.device.set_idle_state("awake")


def test_the_dwell_ACTUALLY_ADVANCES_THE_PIECE_when_it_fires(surface):
    """The join nothing else in this file crosses: Timer -> fade -> index.

    Every other test here calls `advance()` as a FUNCTION. That proves the
    arithmetic and says nothing about whether anything ever calls it — the
    dwell's `onTriggered` starts a `SequentialAnimation` whose middle
    `ScriptAction` is the only caller in the running panel, and a fade that
    never reached its script, or a `ScriptAction` that had lost its statement,
    would leave one piece on screen for the life of the session with every
    assertion in this file still green. That is the same shape as `staleValues`
    plumbed correctly the whole way down and never bound at the top.

    IT SPENDS REAL SECONDS AND IS BOUNDED TO ONE. The ScriptAction sits behind
    a whole leg of the fade, so at the shipped 1200 ms nothing shorter than
    ~2.4 s can observe an advance — which is why `fadeMs` is a named property
    rather than two literals: shortened to 60 ms the entire cycle fits in a
    second, and the number the panel ships with is still one thing in one place.

    ...AND `dwell` MUST STAY ABOVE IT, which this learned the hard way. The
    Timer RESTARTS the fade rather than queueing it, so a dwell shorter than
    one leg restarts the animation before it ever reaches the ScriptAction in
    the middle: MEASURED at dwell 1 against the shipped 1200 ms leg, the index
    never advanced, the stage decayed exponentially toward zero opacity and sat
    at black indefinitely with `running` true and NOT ONE QML WARNING. Nothing
    on the panel can reach that — the dwell ships at 120 s — but it is why the
    constraint is now written above `dwell` in the QML, and it is the reason
    this test sets the fade rather than only the dwell.
    """
    surface.models.matrix.set_cells(sample_cells())
    saver = surface.find("screensaver")
    saver.setProperty("order", [1, 3])
    surface.models.device.set_idle_state("saver")
    surface.settle(0.05)

    was = saver.property("index")
    assert was in (1, 3)
    saver.setProperty("fadeMs", 60)
    saver.setProperty("dwell", 1)          # comfortably above one 60 ms leg
    run_for(1.4)
    assert saver.property("index") != was, (
        "the dwell fired and the piece did not change: the fade ran and its "
        "ScriptAction did not, or the timer never fired at all")

    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_the_ORDER_REACHES_THE_QML_THROUGH_THE_MODEL(surface):
    """`--saver-order` is a chain, and every other test here starts halfway up.

    They all write `Screensaver.order` directly, which is the one link the flag
    itself never uses. The real path is `--saver-order` -> `resolve_saver_order`
    -> `build_shell` -> `Device.set_saver_order` -> `AppShell`'s
    `order: Device.saverOrder` -> `cycle`. Delete that one binding line and
    `resolve_saver_order` still parses, `Device.saverOrder` still holds the
    list, `advance` still walks whatever it is given, and the flag silently
    does nothing on the panel — every test in this file passing.

    Driven through the MODEL for that reason, and asserted on `cycle` rather
    than on `order`, because `cycle` is what the timer and the fade actually
    read.
    """
    saver = surface.find("screensaver")
    assert tuple(_as_list(saver.property("cycle"))) == (0, 1, 2, 3, 4, 5), \
        "the surface did not open on the default cycle"

    surface.models.device.set_saver_order([5, 3])
    surface.settle(0.02)
    assert tuple(_as_list(saver.property("cycle"))) == (5, 3), \
        "Device.saverOrder does not reach the screensaver"

    # ...and back, because an empty order MEANS ALL OF THEM: `--saver-order`
    # unset must not leave the panel cycling nothing.
    surface.models.device.set_saver_order([])
    surface.settle(0.02)
    assert tuple(_as_list(saver.property("cycle"))) == (0, 1, 2, 3, 4, 5)
    surface.assert_quiet()


def test_an_all_silent_order_GIVES_UP_after_one_lap(surface):
    """The old `advance` skipped ONE silent piece, which was enough while only
    one piece could be silent and the cycle was every piece. An order of
    `spectrogram` alone with no ring is EVERY entry silent — and a loop that
    kept looking would hang the UI thread rather than draw nothing.
    """
    surface.models.spectrogram.attach(None)      # spectrogram is now silent
    saver = surface.find("screensaver")
    saver.setProperty("order", [5])
    assert _call(saver, "advance", 5) == 5       # returns, rather than hanging


def test_an_empty_order_MEANS_ALL_OF_THEM_not_none(surface):
    saver = surface.find("screensaver")
    saver.setProperty("order", [])
    assert tuple(_as_list(saver.property("cycle"))) == (0, 1, 2, 3, 4, 5)


# ── The random draw and its memory (2026-08-03) ──────────────────────────────
#
# "randomize the screensaver order, keeping track of the last 3 screensavers
# shown to avoid repeating twice in a row" — the owner's request, verbatim, and
# the owner's ruling on the flag: "the flag should supercede the order, unless
# it is set to 'random'". So: no flag and `--saver-order random` are ONE
# randomised state (the resolver returns the empty order for both), and an
# explicit list is honoured literally, in sequence, as its help text promises.
#
# NOTHING IN HERE SAMPLES Math.random. The wake-skip test above records why:
# twelve rounds of `assert index != 5` passed one run in nine against a broken
# skip. Every assertion below is deterministic — the history and the candidate
# pool are read directly, and where a draw is exercised it is PINNED through
# `randomOverride`, the seam that exists for exactly this.

def test_random_is_reserved_and_can_never_name_a_piece():
    """A piece named `random` would be silently unreachable from the flag —
    the resolver would take the word as the reserved one and hand back the
    randomised default, with nothing anywhere saying the piece exists."""
    from osmose.qt.idle import SAVER_PIECES, SAVER_RANDOM
    assert SAVER_RANDOM == "random"
    assert SAVER_RANDOM not in SAVER_PIECES


def test_random_RESOLVES_to_the_empty_order_which_IS_the_default():
    """One state, not two that could drift: `--saver-order random` hands the
    QML exactly what no flag at all hands it, so there is no second code path
    for "randomised" and nothing to keep in sync."""
    from osmose.qt.idle import resolve_saver_order
    assert resolve_saver_order("random") == []
    assert resolve_saver_order(" random ") == []


def test_random_mixed_with_pieces_is_REFUSED_not_guessed_at():
    from osmose.qt.idle import resolve_saver_order
    with pytest.raises(ValueError, match="whole request"):
        resolve_saver_order("random,chladni")
    with pytest.raises(ValueError, match="whole request"):
        resolve_saver_order("chladni,random")
    # ...and the unknown-piece error OFFERS the word, so somebody who typed
    # `randmo` is told what was available rather than sent to find the list.
    with pytest.raises(ValueError, match="random"):
        resolve_saver_order("randmo")


def test_the_DEFAULT_cycle_is_randomised_and_an_EXPLICIT_order_is_not(surface):
    """The mode is derived from the order — empty means random — so the two
    representations of "randomised" cannot disagree. And an explicit order
    stays LITERAL: its walk ignores the history entirely, because "these, in
    this order" leaves no room for a draw that skips an entry it just saw."""
    saver = surface.find("screensaver")
    assert saver.property("randomised") is True
    saver.setProperty("order", [5, 1, 3])
    assert saver.property("randomised") is False
    # A history holding the very next piece does not deflect a literal walk.
    saver.setProperty("index", 1)
    assert _call(saver, "advance", 5) == 1
    saver.setProperty("order", [])
    assert saver.property("randomised") is True


def test_the_history_is_what_it_should_be_after_a_known_sequence(surface):
    """The seam itself: newest first, capped at `memory` = 3, recorded on the
    index — the one funnel every path that shows a piece goes through."""
    saver = surface.find("screensaver")
    assert _as_list(saver.property("history")) == []
    assert saver.property("memory") == 3
    for i in (1, 4, 2, 3):
        saver.setProperty("index", i)
    assert _as_list(saver.property("history")) == [3, 2, 4]


def test_the_draw_can_NEVER_land_on_the_last_three_shown(surface):
    """The invariant, asserted structurally rather than observed over runs:
    the pool the draw picks from EXCLUDES the history, and a draw pinned to
    each end of that pool lands exactly where the pool says. A broken
    exclusion fails here every time, where fifty unpinned draws would pass
    against it some fraction of runs — a different fraction each run."""
    saver = surface.find("screensaver")
    for i in (1, 4, 2):
        saver.setProperty("index", i)

    pool = _as_list(_call0(saver, "candidates"))
    assert pool == [0, 3, 5], \
        "the pool is not the six pieces minus the last three shown"

    # Pinned to the middle of each of the pool's own thirds, so every
    # position is exercised.
    for k, expected in enumerate(pool):
        saver.setProperty("randomOverride", (k + 0.5) / len(pool))
        assert _call(saver, "advance", 2) == expected
    saver.setProperty("randomOverride", -1)


def test_the_memory_ADAPTS_to_a_small_pool_rather_than_emptying_it(surface):
    """`min(memory, pool - 1)`: avoiding three recent pieces out of a pool of
    two excludes everything, and the draw must never fail — so the memory
    shrinks to what the pool can afford and always leaves a candidate.

    Pinned at the FUNCTION, because the state is unreachable from the panel
    today: the random draw only ever runs over the default pool of six, which
    only `silent()` can shrink, and only the spectrogram can be silent. The
    rule exists for the day a second piece can be — a hang must not be what
    discovers it — and `candidates()` computes from whatever cycle it is
    given, so an explicit two-piece order is how the small pool is reached."""
    surface.models.matrix.set_cells(sample_cells())
    saver = surface.find("screensaver")
    saver.setProperty("order", [1, 3])
    for i in (1, 3, 1):
        saver.setProperty("index", i)
    # History [1, 3, 1] against a pool of {1, 3}: a full 3-deep avoidance
    # excludes both. Adapted to min(3, 2 - 1) = 1, only the newest is out.
    assert _as_list(_call0(saver, "candidates")) == [3]
    saver.setProperty("order", [])


def test_an_all_silent_pool_is_EMPTY_and_the_draw_stays_put(surface):
    """The empty answer means exactly "everything is silent" — the adaptive
    memory can never empty the pool on its own, so this is the one state in
    which `advance` has nothing to offer and stays where it is, the same
    give-up the sequential lap has always had."""
    surface.models.spectrogram.attach(None)
    saver = surface.find("screensaver")
    saver.setProperty("order", [5, 5])
    assert _as_list(_call0(saver, "candidates")) == []


def test_the_WAKE_honours_the_memory_too(surface):
    """`onActiveChanged` is a separate branch from the dwell's ScriptAction —
    the wake-skip test above is the record of what a wake path with its own
    private rules costs. Randomised, the wake asks `advance`, so a wake
    cannot greet you with the piece the saver went dark on."""
    surface.models.matrix.set_cells(sample_cells())
    saver = surface.find("screensaver")
    for i in (1, 2, 0):
        saver.setProperty("index", i)
    # History [0, 2, 1] → candidates [3, 4, 5]; pinned to the first.
    saver.setProperty("randomOverride", 0.0)
    surface.models.device.set_idle_state("saver")
    assert saver.property("index") == 3
    assert _as_list(saver.property("history"))[0] == 3
    saver.setProperty("randomOverride", -1)
    surface.models.device.set_idle_state("awake")


def test_a_wake_that_redraws_the_held_piece_still_ENTERS_the_memory(surface):
    """The startup edge: index 0 was never a CHANGE, so nothing recorded it —
    and a first wake that draws 0 again would then leave 0 out of the history,
    free to come round twice in a row on the very next dwell. The wake path
    records the piece it shows even when showing it moved nothing."""
    surface.models.matrix.set_cells(sample_cells())
    saver = surface.find("screensaver")
    assert saver.property("index") == 0
    assert _as_list(saver.property("history")) == []
    saver.setProperty("randomOverride", 0.0)   # candidates[0] is piece 0
    surface.models.device.set_idle_state("saver")
    assert saver.property("index") == 0
    assert _as_list(saver.property("history")) == [0]
    saver.setProperty("randomOverride", -1)
    surface.models.device.set_idle_state("awake")


# ── The device menu's manual pick (2026-08-03) ────────────────────────────────
#
# "add the screensavers to the info menu so they can be manually triggered" —
# the owner's request. The STATE half lives in `IdlePolicy.sleep_now` and is
# covered by test_idle_policy.py; what is here is the PIECE half: `nextPiece`,
# staged by `AppShell` a moment before the state flips, consumed by the
# activation it aims.

def test_a_manual_pick_opens_on_that_piece_and_is_CONSUMED(surface):
    """The pick outranks the random draw for ONE activation and no other —
    a pick is a moment, not a configuration."""
    surface.models.matrix.set_cells(sample_cells())
    saver = surface.find("screensaver")
    assert saver.property("index") != 2, "pick a different piece for this test"

    saver.setProperty("nextPiece", 2)
    surface.models.device.set_idle_state("saver")
    assert saver.property("index") == 2, "the pick was not honoured"
    assert saver.property("nextPiece") == -1, "the pick was not consumed"
    # A shown piece is a shown piece: the pick enters the memory like any
    # draw, so the next natural wake cannot bring it straight back.
    assert _as_list(saver.property("history"))[0] == 2

    # NOT PINNED, in both of the ways `--saver-order` pins. The order is
    # untouched, and the dwell timer still runs — a single-entry order is
    # what stops it, and a tap must not have that flag's effect.
    assert _as_list(saver.property("order")) == []
    timers = [child for child in saver.children()
              if "Timer" in child.metaObject().className()]
    assert len(timers) == 1, "the saver's dwell is no longer its only Timer"
    assert timers[0].property("running"), \
        "a manual pick stopped the dwell — it pinned the piece"

    # ...and the NEXT wake, with nothing staged, is the ordinary draw again.
    surface.models.device.set_idle_state("awake")
    assert saver.property("nextPiece") == -1
    pool = _as_list(_call0(saver, "candidates"))
    assert 2 not in pool, "the shown pick is not in the draw's memory"


def test_a_manual_pick_of_a_SILENT_piece_falls_through_to_advance(surface):
    """Defensive: the menu disables a silent piece's button, but a guard that
    lives in the caller is a guard the next caller has not got — a stale
    `nextPiece` of 5 with no ring must not buy a whole dwell of
    nothing, which on a saver is indistinguishable from a hang."""
    surface.models.spectrogram.attach(None)
    saver = surface.find("screensaver")
    saver.setProperty("nextPiece", 5)
    surface.models.device.set_idle_state("saver")
    assert saver.property("index") != 5, \
        "a silent pick was honoured and the panel is drawing nothing"
    assert saver.property("nextPiece") == -1
    surface.models.device.set_idle_state("awake")


# ── The aurora (piece 3), 2026-08-04 ─────────────────────────────────────────
#
# "aurora vary in intensity and can cycle between green and pinks, depending on
# the intensity. vary intensity each time the saver starts so it's never the
# same. vary the angle too." ...and "add some stars, taken from a starmap of
# the northern sky, as it would be seen from Detroit MI."
#
# Four claims, and the FIRST of them is the one with a recorded failure behind
# it: the band widths were a hand-computed table that cleared the end-cap bound
# at five fixed angles and at no others, so varying the angle without deriving
# the width walks the stripe's end caps back into frame — "five overlapping
# BLOCKS with hard diagonal seams, the one thing an aurora must not have".


def _aurora(surface):
    """Put the aurora up and hand back (saver, the piece's root Item).

    `order` is pinned to the one piece because the wake path draws at RANDOM:
    setting `index` alone is enough while nothing re-activates, and every test
    below that toggles the idle state needs the draw to land somewhere known.
    """
    surface.models.device.set_idle_state("saver")
    saver = surface.find("screensaver")
    saver.setProperty("order", [3])
    saver.setProperty("index", 3)
    run_for(0.25)
    stage = next(c for c in saver.childItems()
                 if "Loader" in c.metaObject().className())
    field = stage.property("item")
    assert field is not None, "the aurora piece did not load"
    return saver, field


def _bands(field):
    """The five band rectangles, in `index` order — the Repeater is a child
    of the field too and is not a Rectangle, which is the `children.length`
    trap one file over."""
    rects = [c for c in field.childItems()
             if "Rectangle" in c.metaObject().className()]
    rects.sort(key=lambda r: r.property("index"))
    assert len(rects) == 5, f"the aurora drew {len(rects)} bands, not five"
    return rects


def _call2(item, name, a, b):
    """A QML function of TWO arguments. `_call` above takes one."""
    return QMetaObject.invokeMethod(
        item, name, Qt.ConnectionType.DirectConnection,
        Q_RETURN_ARG("QVariant"),
        Q_ARG("QVariant", a), Q_ARG("QVariant", b))


def test_the_band_width_IS_DERIVED_FROM_THE_ANGLE_across_the_whole_roll(
        surface):
    """The trap the varied angle walks into, and the reason the table went.

    `[2280, 1480, 1120, 900, 760]` were hand-computed to clear
    `(W/2)sin(t) - 132cos(t) > 200` at 18/27/36/45/54 degrees. Nothing about
    them survives a rolled tilt: at 16 degrees the shallowest band needs 2372
    px and the table offers 2280, so the first thing on screen would be the
    stripe's end cap — a hard diagonal edge across a picture whose entire
    subject is that it has no edges.

    THE ASSERTION IS THE GEOMETRY, NOT THE FORMULA. It reads each band's
    ACTUAL width, height and rotation off the live item and puts the two
    corners of the near end cap through the rotation itself, which is a
    different statement from `widthAt(i) > minWidthAt(i)` — that one would
    pass against a `minWidthAt` and a `widthAt` that were wrong together.
    Swept across the whole range the roll can produce, at every band, plus
    the two ends exactly.
    """
    _, field = _aurora(surface)
    floor = field.property("tiltFloor")
    span = field.property("tiltSpan")
    half_panel = field.property("halfPanel")
    assert half_panel == 200, "the 1280x400 letterbox this arithmetic is for"

    tilts = [floor + span * k / 24.0 for k in range(25)]
    widest = 0.0
    for tilt in tilts:
        field.setProperty("tilt", tilt)
        surface.settle(0.02)
        for band in _bands(field):
            theta = math.radians(band.property("rotation"))
            w = band.property("width")
            h = band.property("height")
            widest = max(widest, w)
            assert theta > 0, "a band at zero rotation has no finite width"
            # The near corner of the end cap, in the panel's own y: the far
            # one is `+ (h/2)cos` and is off-panel whenever this one is.
            reach = (w / 2) * math.sin(theta) - (h / 2) * math.cos(theta)
            assert reach > half_panel, (
                "at tilt %.2f band %d is %.0f px wide and its end cap reaches "
                "y = %.1f from the centre against the panel's %.0f — the cap "
                "is ON SCREEN, which is the diagonal seam this derivation "
                "exists to prevent"
                % (tilt, band.property("index"), w, reach, half_panel))

    # ...and the OTHER half of "derived": a bound with no ceiling is satisfied
    # by making every band a mile wide. 16 degrees is the floor precisely
    # because the width runs away below it (2712 px at 14), so the widest
    # rectangle the roll can ever ask for has to stay in sight of that.
    assert widest < 3000, (
        "the widest band the tilt range produces is %.0f px — the floor is "
        "not holding the geometry down" % widest)
    assert floor >= 15, (
        "a tilt floor of %.1f puts the shallowest band past 2800 px" % floor)

    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_the_energy_and_the_tilt_are_ROLLED_ON_EVERY_ACTIVATION(surface):
    """"vary intensity each time the saver starts so it's never the same."

    Two claims. The roll HAPPENS — two activations of the same piece produce
    different energies, which for a continuous draw is certain rather than
    likely — and it is SEAMED, so a test and `render_ui.py --saver-chance` can
    pin it. `randomOverride` is the saver's own existing seam; both rolls read
    it, which is why a pinned run makes them equal and why neither is derived
    from the other.
    """
    saver, field = _aurora(surface)
    seen = []
    for _ in range(4):
        surface.models.device.set_idle_state("awake")
        surface.models.device.set_idle_state("saver")
        run_for(0.15)
        stage = next(c for c in saver.childItems()
                     if "Loader" in c.metaObject().className())
        piece = stage.property("item")
        assert piece is not None
        seen.append((piece.property("energy"), piece.property("tilt")))
    assert len(set(seen)) == len(seen), (
        "four activations drew %d distinct (energy, tilt) pairs — the roll is "
        "not happening on activation" % len(set(seen)))

    # Every roll is inside the declared range, both of them.
    for energy, tilt in seen:
        assert field.property("energyFloor") <= energy <= \
            field.property("energyFloor") + field.property("energySpan")
        assert field.property("tiltFloor") <= tilt <= \
            field.property("tiltFloor") + field.property("tiltSpan")

    # ...and PINNED, which is what makes every other assertion here reachable.
    for chance in (0.0, 0.5, 1.0):
        saver.setProperty("randomOverride", chance)
        surface.models.device.set_idle_state("awake")
        surface.models.device.set_idle_state("saver")
        run_for(0.15)
        stage = next(c for c in saver.childItems()
                     if "Loader" in c.metaObject().className())
        piece = stage.property("item")
        assert piece.property("energy") == pytest.approx(
            piece.property("energyFloor")
            + piece.property("energySpan") * chance)
        assert piece.property("tilt") == pytest.approx(
            piece.property("tiltFloor")
            + piece.property("tiltSpan") * chance)
    saver.setProperty("randomOverride", -1)

    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def _hue_degrees(colour):
    """A QColor's hue in degrees, with grey's -1 left as -1."""
    h = colour.hslHue()
    return h if h >= 0 else -1.0


def _park_opacity(band, value):
    """Stop the band's opacity swing and hold it at `value`.

    The same device the old molecule's travel tests used: an animation that is
    still running puts the property back on the next frame, so "set it and
    read what depends on it" is only meaningful once the driver is stopped.
    """
    for child in band.children():
        if "Animation" in child.metaObject().className():
            child.setProperty("running", False)
    band.setProperty("opacity", value)


def test_the_colour_ENDPOINTS_are_green_and_pink_and_the_ramp_avoids_brown(
        surface):
    """"cycle between green and pinks, depending on the intensity" — and the
    render that said the first attempt was wrong.

    THE MAPPING IS MORE ENERGY, PINKER, and it is the physics: green is
    oxygen's 557.7 nm line at ~100 km and is the low-energy, common aurora;
    the reds and pinks are the 630.0 nm line from oxygen at 200-400 km, which
    takes more energetic particles to excite.

    THE ENDPOINTS ARE ASSERTED AS HUES rather than as literals, because the
    hues come out of `Theme.palette` and a test that restated them would pin
    the palette instead of the piece. Cool end: green through violet. Hot end:
    magenta-pink, which on the hue wheel is 290-350 degrees.

    AND THE MIDDLE IS ASSERTED SEPARATELY, which is the part a hue-endpoint
    test would miss entirely. `Theme.blend` interpolates in RGB and a straight
    line from a saturated green to a saturated pink passes through the
    desaturated middle — the first render of this came out KHAKI BROWN at half
    heat, on a piece whose previous commit exists to keep the warm end of the
    palette off this panel. `curtain()` walks the HUE instead, upward through
    teal, blue and violet, so the midpoint stays saturated: this compares the
    two and requires the ramp to beat the straight line by a wide margin.
    """
    _, field = _aurora(surface)

    walks = {}
    for band in _bands(field):
        cool = band.property("coolEnd")
        hot = band.property("hotEnd")
        cool_h, hot_h = _hue_degrees(cool), _hue_degrees(hot)
        assert 90 <= cool_h <= 285, (
            "band %d's cool end is at hue %.0f — outside the green-to-violet "
            "half the piece is built on" % (band.property("index"), cool_h))
        assert 270 <= hot_h <= 350, (
            "band %d's hot end is at hue %.0f — that is not a pink"
            % (band.property("index"), hot_h))
        # The walk is UPWARD round the wheel, and what it must not do is pass
        # through yellow, orange and red — the half of the wheel the vibrant
        # commit exists to keep off this panel. Stated as the HALFWAY HUE
        # rather than as a cap on the distance, because that is the actual
        # claim: the ramp's middle is teal-through-magenta, and the widest
        # walk here (sage to pink, 202 degrees) is nowhere near a lap.
        walk = (hot_h - cool_h) % 360
        walks[band.property("index")] = walk
        assert 0 < walk < 215, (
            "band %d walks %.0f degrees from cool to hot — the ramp is "
            "lapping the wheel" % (band.property("index"), walk))
        halfway = (cool_h + walk / 2) % 360
        assert 165 <= halfway <= 325, (
            "band %d's ramp passes through hue %.0f — that is the warm half, "
            "and this piece goes green to pink the COOL way, through teal and "
            "blue and violet" % (band.property("index"), halfway))

    # ── The ramp itself, driven through the live `heat` ──────────────────
    # `heat` is `energy * (0.35 + 0.65 * flare)`, and `flare` is where the
    # band's own animated opacity sits in its swing — so both ends are
    # reachable by parking the opacity and setting the energy, which is the
    # coupling the request asked for, exercised rather than described.
    field.setProperty("energy", 0.0)
    surface.settle(0.05)
    for band in _bands(field):
        assert band.property("heat") == 0.0
        assert band.property("band").name() == band.property("coolEnd").name(), (
            "band %d is not GREEN at zero energy — a quiet aurora is the "
            "oxygen 557.7 nm line and nothing else" % band.property("index"))

    field.setProperty("energy", 1.0)
    surface.settle(0.05)
    lo, hi = field.property("loOpacity"), field.property("hiOpacity")
    for band in _bands(field):
        _park_opacity(band, hi)          # the top of the swing: flare = 1
        surface.settle(0.05)
        assert band.property("heat") == pytest.approx(1.0)
        assert band.property("band").name() == band.property("hotEnd").name(), (
            "band %d is not PINK at full energy and full flare"
            % band.property("index"))

    # THE MIDDLE, AND THE BROWN. `Theme.blend` interpolates in RGB; the
    # straight line from a saturated green to a saturated pink runs through
    # the desaturated middle, which is what the first render of this showed.
    # heat 0.5 needs flare ((0.5 ** (1/greenBias)) - 0.35) / 0.65.
    #
    # THE GAMMA IS READ, NOT ASSUMED. `greenBias` bends the ramp toward green
    # (2026-08-05, by request) and it fixes both ENDS while moving everything
    # between them — so the flare that used to give heat 0.5 now gives 0.28.
    # This test's subject is the BROWN, not the curve: it needs a band parked
    # at the ramp's middle, wherever that now is. Computing the flare from the
    # gamma keeps the claim and survives the next adjustment; hard-coding it
    # was what failed here.
    bias = field.property("greenBias")
    flare = (0.5 ** (1.0 / bias) - 0.35) / 0.65
    for band in _bands(field):
        _park_opacity(band, lo + flare * (hi - lo))
        surface.settle(0.05)
        assert band.property("heat") == pytest.approx(0.5, abs=1e-9)
        cool = band.property("coolEnd")
        hot = band.property("hotEnd")
        mid = band.property("band")
        straight = QColor.fromRgbF(
            (cool.redF() + hot.redF()) / 2,
            (cool.greenF() + hot.greenF()) / 2,
            (cool.blueF() + hot.blueF()) / 2)
        # AN HSL WALK NEVER LEAVES THE BAND ITS ENDPOINTS DEFINE, and an RGB
        # line always dips below it — by however much the two hues are apart.
        # This is the property, stated so it holds for the short walks as
        # well as the long ones.
        floor = min(cool.hslSaturationF(), hot.hslSaturationF())
        assert mid.hslSaturationF() >= floor - 1e-3, (
            "band %d's midpoint is at saturation %.3f, under its own "
            "endpoints' %.3f — the ramp is cutting through the middle of the "
            "colour solid, which is where the khaki brown came from"
            % (band.property("index"), mid.hslSaturationF(), floor))
        # ...and the LONG walks are where the difference is visible: the
        # green-to-pink bands beat the straight line outright.
        if walks[band.property("index")] > 150:
            assert mid.hslSaturationF() > straight.hslSaturationF() + 0.15, (
                "band %d walks %.0f degrees of hue and its midpoint is no "
                "more saturated than the RGB straight line's %.3f"
                % (band.property("index"), walks[band.property("index")],
                   straight.hslSaturationF()))
        assert mid.hslSaturationF() > 0.4, \
            "the midpoint of the ramp is washed out whatever it beats"

    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_polaris_sits_at_the_OBSERVERS_LATITUDE(surface):
    """The cheapest correctness check a star map has, and the reason the
    catalogue can be trusted at all.

    The celestial pole's altitude EQUALS the observer's latitude — that is
    what latitude means — so a projection that got the spherical triangle
    wrong, or the hour angle, or the east/west branch `acos` folds away,
    cannot put the pole at 42.35 degrees by accident. Asserted twice:
    exactly, for the pole itself, and to within 0.74 degrees for POLARIS,
    which is not at the pole but 0.736 degrees off it and therefore circles
    it once a day.

    ...and the pole is due NORTH, which is the other half: an hour-angle sign
    error puts the whole sky at the right altitudes and mirrored left to
    right, and every constellation in a mirrored sky is the right shape.
    """
    _, field = _aurora(surface)
    sky = surface.find("starField")
    assert sky is not None, "the aurora drew no sky"

    latitude = sky.property("latitude")
    assert latitude == pytest.approx(42.35, abs=0.01), \
        "the midpoint of Detroit, MI — the request named the city, not a spot"

    # The pole itself: declination 90, at any hour angle whatsoever.
    for ra in (0.0, 6.0, 13.7, 23.9):
        pole = _variant(_call2(sky, "altAz", ra, 90.0))
        assert pole["alt"] == pytest.approx(latitude, abs=1e-6), (
            "the pole sits at altitude %.3f for an observer at %.3f — the "
            "projection's spherical triangle is wrong" % (pole["alt"], latitude))

    # Polaris, off the pole by 0.736 degrees and therefore never more than
    # that far from the latitude.
    stars = {s["name"]: s for s in _variant(sky.property("stars"))}
    assert "Polaris" in stars, "Polaris is below the horizon — from Detroit?"
    polaris = stars["Polaris"]
    assert abs(polaris["alt"] - latitude) <= 0.74, (
        "Polaris is at altitude %.3f against a latitude of %.3f — further off "
        "than its own 0.736 degrees from the pole allows" % (polaris["alt"],
                                                             latitude))
    # ...and NORTH. The bound is the polar distance divided by cos(altitude)
    # and not the polar distance itself: azimuth is measured round a SMALL
    # circle, so an offset of 0.736 degrees on the sky subtends 0.736/cos(42.8)
    # = 1.00 degrees of azimuth up there. A tenth of a degree of slack on top.
    off_north = min(polaris["az"], 360 - polaris["az"])
    allowed = 0.736 / math.cos(math.radians(latitude)) + 0.1
    assert off_north <= allowed, (
        "Polaris is %.2f degrees off north against the %.2f its polar distance "
        "allows at this altitude — the sky is turned, or mirrored"
        % (off_north, allowed))
    # Which puts it within a few pixels of the panel's vertical centreline.
    assert abs(polaris["x"] - field.property("width") / 2) < 8

    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_the_sky_is_SHAPE_TRUE_so_the_figures_are_recognisable(surface):
    """"Getting the constellations recognisable is the whole point of 'from
    Detroit'." A star map that is in the right place and the wrong shape is
    not a star map, and this is the assertion that caught the first one.

    THE OBVIOUS PROJECTION IS THE WRONG ONE. Azimuth straight across and
    altitude straight up fills a letterbox beautifully and stretches
    east-west by 1/cos(altitude) — 1.35 at the altitude the Big Dipper stands
    at here, so Dubhe to Merak drew 7.23 degrees wide against a true 5.37
    while every star sat at exactly the right altitude and azimuth. A Polaris
    check passes on that sky. This does not.

    WHAT IS ASSERTED IS A CONSTANT RATIO, not a particular scale. For each
    adjacent pair along the Big Dipper and along Cassiopeia's W: the pixel
    distance divided by the TRUE angular separation, computed from the
    catalogue's own RA and Dec through the spherical law of cosines. Local
    shape-truth is exactly the statement that one number serves for every
    pair in a figure, whatever that number is — which is what a conformal
    projection gives and what the stretched one cannot, and it stays true
    without this test having to know which projection is in use or what its
    scale is anywhere.

    The 5% allowance is the conformal scale's own variation: it grows away
    from the centre by 2/(1 + cos c), which over the Dipper's 26 degrees is
    about 3%.
    """
    _aurora(surface)
    sky = surface.find("starField")
    stars = {s["name"]: s for s in _variant(sky.property("stars"))}
    rows = {r[3]: r for r in _variant(sky.property("catalogue"))}

    dipper = ["Dubhe", "Merak", "Phecda", "Megrez", "Alioth", "Mizar",
              "Alkaid"]
    cassiopeia = ["Segin", "Ruchbah", "Navi", "Schedar", "Caph"]
    for figure, name in ((dipper, "the Big Dipper"),
                         (cassiopeia, "Cassiopeia's W")):
        missing = [s for s in figure if s not in stars]
        assert not missing, (
            "%s is short of %s at the moment this sky is fixed at — both are "
            "circumpolar from 42 N and both must be up" % (name, missing))

        ratios = []
        for a, b in itertools.pairwise(figure):
            ra1, dec1 = math.radians(rows[a][0] * 15), math.radians(rows[a][1])
            ra2, dec2 = math.radians(rows[b][0] * 15), math.radians(rows[b][1])
            true_deg = math.degrees(math.acos(
                min(1.0, math.sin(dec1) * math.sin(dec2)
                    + math.cos(dec1) * math.cos(dec2) * math.cos(ra1 - ra2))))
            assert true_deg > 1.0, f"{a} and {b} are not distinct on the sky"
            drawn_px = math.hypot(stars[a]["x"] - stars[b]["x"],
                                  stars[a]["y"] - stars[b]["y"])
            ratios.append(drawn_px / true_deg)
        spread = max(ratios) / min(ratios)
        assert spread < 1.05, (
            "%s draws %.2f to %.2f px per degree along its own segments — a "
            "spread of %.3f. The projection is stretched on one axis and the "
            "figure is the wrong SHAPE, whatever altitude each star is at"
            % (name, min(ratios), max(ratios), spread))
        # ...and the scale is in the same country as the stated centre scale,
        # so "constant" cannot be satisfied by a collapsed drawing.
        centre = sky.property("pxPerDegree")
        assert 0.7 * centre < min(ratios) and max(ratios) < 1.6 * centre, (
            "%s draws at %.2f-%.2f px/degree against a centre scale of %.2f"
            % (name, min(ratios), max(ratios), centre))

    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_the_sky_draws_ONLY_WHAT_IS_UP_and_magnitude_drives_the_drawing(
        surface):
    """A star below the horizon is not a star you can see, and one off the
    panel is a `Rectangle` the scene graph builds, clips and throws away.

    ...and the drawing has to SAY which star is which: magnitude is a reversed
    scale, so a smaller number must come out both bigger and more opaque, or
    the field is 74 identical dots and no figure in it reads.
    """
    _, field = _aurora(surface)
    sky = surface.find("starField")
    catalogue = _variant(sky.property("catalogue"))
    stars = _variant(sky.property("stars"))

    assert len(catalogue) > 100, "the catalogue is too thin to be a sky"
    assert 40 < len(stars) < len(catalogue), (
        "%d of %d catalogue entries are on screen — either nothing was "
        "filtered or everything was" % (len(stars), len(catalogue)))
    for s in stars:
        assert s["alt"] > 0, f"{s['name']} is below the horizon and drawn"
        assert -4 <= s["x"] <= field.property("width") + 4
        assert -4 <= s["y"] <= field.property("height") + 4

    # Brighter is bigger and more opaque, monotonically, over the whole range
    # the catalogue holds.
    by_mag = sorted(stars, key=lambda s: s["mag"])
    for a, b in itertools.pairwise(by_mag):
        assert a["size"] >= b["size"]
        assert a["alpha"] >= b["alpha"]
    assert by_mag[0]["size"] > by_mag[-1]["size"], \
        "every star is the same size — magnitude reaches nothing"
    assert by_mag[0]["alpha"] > by_mag[-1]["alpha"]

    # ...and each one really is a Rectangle on the panel, at the position the
    # model gave: a computed sky nothing renders is this project's own
    # `staleValues` fault in a new place.
    dots = [c for c in sky.childItems()
            if "Rectangle" in c.metaObject().className()]
    assert len(dots) == len(stars), (
        "%d dots for %d stars above the horizon" % (len(dots), len(stars)))
    drawn = sorted((round(d.property("x") + d.property("width") / 2, 3),
                    round(d.property("y") + d.property("height") / 2, 3))
                   for d in dots)
    wanted = sorted((round(s["x"], 3), round(s["y"], 3)) for s in stars)
    assert drawn == wanted

    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_saver_now_DERIVES_the_state_rather_than_forcing_it():
    """`--saver-now` declines to claim startup as activity; it does not pin
    the state. So the panel is genuinely idle — wakeable, with the dim
    threshold still behind it — rather than stuck in a saver no touch clears,
    which would have read as a touch fault rather than as a flag.
    """
    import time

    from PySide6.QtGui import QGuiApplication

    from osmose.qt.idle import IdlePolicy
    from osmose.qt.models.device import Device

    device = Device()
    app = QGuiApplication.instance()
    policy = IdlePolicy(app, device, start_idle=True)
    try:
        assert policy.state == "saver"
        assert device.idleState == "saver"
        # ...and it is not pinned: activity wakes it, which a forced state
        # would not have done.
        policy.wake()
        assert policy.state == "awake"
        assert device.idleState == "awake"
    finally:
        policy.close()

    ordinary = IdlePolicy(app, Device())
    try:
        assert ordinary.state == "awake"         # the default is unchanged
    finally:
        ordinary.close()
    assert time.monotonic() > 0                  # (clock sanity, not the point)


def test_the_zoom_is_EXACTLY_a_re_projection_and_not_an_approximation(surface):
    """The whole implementation rests on one algebraic claim, so assert it.

    `project` puts every point at `centre + k * (…)` with `k = 2 * radius /
    (1 + cosc)`, and the bracket does not mention `radius` — so `radius`
    multiplies every offset from the panel centre and nothing else. That makes
    widening the field identical to SCALING about that centre, which is why the
    zoom is one GPU transform instead of a per-frame rebuild of all 66 stars
    and a Repeater model reassignment.

    If that ever stops being true — a projection with a radius term inside the
    bracket, an origin that is not the panel centre — the zoom silently starts
    drawing a sky that is not the sky at that field of view, and nothing else
    here would notice.
    """
    import math

    _aurora(surface)
    sky = surface.find("starField")
    reach = sky.property("verticalReach")
    gain = sky.property("fovGain")

    # The scale the QML computes...
    claimed = sky.property("zoomScale")
    # ...against the ratio of the two radii, computed from the stereographic
    # radial law the file's own comment quotes: R = (h/2) / (2 tan(reach/2)).
    height = sky.property("height")
    r_now = (height / 2) / (2 * math.tan(math.radians(reach) / 2))
    r_wide = (height / 2) / (2 * math.tan(math.radians(reach + gain / 2) / 2))
    assert claimed == pytest.approx(r_wide / r_now, rel=1e-9), (
        "the zoom's scale is not the ratio of the two projection radii, so it "
        "is not the same picture a wider field would draw")

    assert gain == pytest.approx(15), "the ask was 15 degrees of extra FOV"
    # A ZOOM OUT, not in: a wider field puts the same sky in less room.
    assert 0 < claimed < 1, (
        "a wider field of view must SHRINK the drawn sky; %.3f does not"
        % claimed)


def test_the_zoom_runs_over_the_DWELL_and_the_freeze_can_reach_it(surface):
    """Two things, and the second is the standing trap.

    The zoom must take the whole time the piece is on screen — a piece is
    replaced at the end of the dwell, so a zoom outlasting it is a zoom nobody
    sees the end of. And `freeze_animations` zeroes `Theme.easeExternal` and
    cannot reach a transform's animation, so the animation has to be gated on
    it or a comparison render catches the sky at whatever scale the clock had
    reached.
    """
    saver, _ = _aurora(surface)
    sky = surface.find("starField")
    assert sky.property("dwell") == saver.property("dwell"), (
        "the star field's dwell is not the saver's, so the zoom and the piece "
        "disagree about how long this is on screen")

    # `findChild`, NOT `sky.property("transform")`: that crosses as a
    # `QQmlListProperty<QQuickTransform>` and shiboken raises "Can't find
    # converter" — the same shape as the `border` group's unreadable
    # `QQuickPen`. And not `probe.find` either, which walks the VISUAL tree
    # that a transform is not on.
    from PySide6.QtCore import QObject

    scale = sky.findChild(QObject, "starZoom")
    assert scale is not None, "no Scale transform on the star field"
    animations = [c for c in scale.children()
                  if "Animation" in c.metaObject().className()]
    assert animations, "the Scale carries no animation"
    for animation in animations:
        assert animation.property("duration") == saver.property("dwell") * 1000


# ── The spectrogram (piece 5; piece 7 until 2026-09-25), 2026-08-09 ────────────────────────────────────
#
# "create a screensaver that is a horizontally moving band of colored 3x3
# squares based how a spectrogram scrolls, but based on the midi ring buffer
# as the raw data. use the standard adafruit-style rainbow() to map bytes to
# colors." Design: docs/superpowers/specs/
# 2026-08-09-spectrogram-screensaver-design.md.

def _spectrogram(surface):
    """Put the spectrogram up and hand back (saver, the piece's root Item).

    `order` pinned to the one piece for `_aurora`'s own reason: the wake path
    draws at random, and every test below needs the draw to land somewhere
    known.
    """
    surface.models.device.set_idle_state("saver")
    saver = surface.find("screensaver")
    saver.setProperty("order", [7])
    saver.setProperty("index", 7)
    run_for(0.25)
    stage = next(c for c in saver.childItems()
                 if "Loader" in c.metaObject().className())
    piece = stage.property("item")
    assert piece is not None, "the spectrogram piece did not load"
    return saver, piece


def _rgb(colour):
    """A QColor's channels as 0..255 ints, from whatever `_call` handed back."""
    colour = colour.toVariant() if hasattr(colour, "toVariant") else colour
    return colour.red(), colour.green(), colour.blue()


def test_a_ZERO_data_byte_is_PURE_BLACK(surface):
    """By request: "maybe have the 0's be black." Falls out of the ramp by
    construction (0/127 lightness) rather than a special-cased branch —
    `dataColour(0)` and `midiColour(0)` must agree, and both must be exact
    black, not merely dark."""
    _, piece = _spectrogram(surface)
    assert _rgb(_call(piece, "dataColour", 0)) == (0, 0, 0)
    assert _rgb(_call(piece, "midiColour", 0)) == (0, 0, 0)
    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_DATA_bytes_are_a_GRAYSCALE_ramp_LINEAR_in_value(surface):
    """A data byte (bit 7 clear) is a MAGNITUDE, drawn with no hue at all —
    R, G and B must always agree — brightness proportional to the byte's
    own value, replacing the old Adafruit rainbow wheel that gave a
    numerically meaningless hue to what is actually a plain number."""
    _, piece = _spectrogram(surface)
    for value in (0, 1, 32, 64, 96, 127):
        r, g, b = _rgb(_call(piece, "dataColour", value))
        assert r == g == b, f"dataColour({value}) must be a true grey: {(r, g, b)}"
    dark = _rgb(_call(piece, "dataColour", 1))[0]
    mid = _rgb(_call(piece, "dataColour", 64))[0]
    bright = _rgb(_call(piece, "dataColour", 127))[0]
    assert dark < mid < bright, (
        "brightness must increase MONOTONICALLY with value — that is the "
        "whole point of a sequential ramp over a hue wheel")
    assert bright >= 250, "127 (the 7-bit maximum) must read as (near-)full brightness"
    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_STATUS_bytes_are_HUED_CATEGORICALLY_by_message_type(surface):
    """A status byte (bit 7 set) is an IDENTITY (which of eight message
    types the upper nibble names), drawn as one of eight FIXED hues — never
    a function of the byte's numeric position the way the old rainbow
    wheel drew it. Two status bytes of the SAME type (same upper nibble,
    different channel/lower nibble) must draw the SAME colour; two of
    DIFFERENT types must draw DIFFERENT colours."""
    _, piece = _spectrogram(surface)
    note_off_ch0 = _rgb(_call(piece, "statusColour", 0x80))
    note_off_ch15 = _rgb(_call(piece, "statusColour", 0x8F))
    assert note_off_ch0 == note_off_ch15, (
        "the CHANNEL (lower nibble) must not change a status byte's colour "
        "— only the message TYPE (upper nibble) may")
    note_on = _rgb(_call(piece, "statusColour", 0x90))
    cc = _rgb(_call(piece, "statusColour", 0xB0))
    system = _rgb(_call(piece, "statusColour", 0xF8))   # a clock tick
    assert len({note_off_ch0, note_on, cc, system}) == 4, (
        "four distinct message types must draw four distinct colours")
    # None of the eight is grayscale — a status byte must never be
    # confusable with a data byte's own achromatic ramp.
    for byte in (0x80, 0x90, 0xA0, 0xB0, 0xC0, 0xD0, 0xE0, 0xF0):
        r, g, b = _rgb(_call(piece, "statusColour", byte))
        assert not (r == g == b), f"statusColour(0x{byte:02X}) must carry a hue"
    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_midiColour_ROUTES_ON_BIT_7_exactly_at_the_boundary(surface):
    """127 (the top of the 7-bit data range) and 128 (the bottom of the
    status range) must draw through DIFFERENT functions — the single-bit
    boundary MIDI itself draws between a data byte and a status byte."""
    _, piece = _spectrogram(surface)
    assert _rgb(_call(piece, "midiColour", 127)) == _rgb(_call(piece, "dataColour", 127))
    assert _rgb(_call(piece, "midiColour", 128)) == _rgb(_call(piece, "statusColour", 128))
    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_the_band_fills_the_full_1280x400_panel(surface):
    """2026-08-09, by request: "make the midi-matrix be the full width and
    height of the screen - if that means bigger cells do it." `columns`
    (64) is unchanged from the original 640x80 band; `rows` is now 9
    (`messageRows` x `columnMessages`, the message-aligned layout — see
    the tests below) rather than the original flat-byte-stream 8. Either
    way the item count `(columns + 1) * rows` stays comfortably under
    chladni's proven-safe 690 (585, up from 520) — only the per-cell PITCH
    grew, in both dimensions independently, to cover the whole panel
    exactly rather than a corner of it."""
    _, piece = _spectrogram(surface)
    assert piece.property("bandWidth") == 1280
    assert piece.property("bandHeight") == 400
    assert piece.property("rows") == 9
    assert piece.property("messageRows") == 3
    assert piece.property("columnMessages") == 3
    assert piece.property("columns") == 64
    assert (piece.property("columns") + 1) * piece.property("rows") <= 690, (
        "the item count must stay under chladni's own proven-safe ceiling")
    assert piece.property("squareWidth") > 8, (
        "the cell must have grown to fill the width, not stayed at 8px")
    assert piece.property("squareHeight") > 8, (
        "the cell must have grown to fill the height, not stayed at 8px")
    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_a_quiet_slice_draws_the_MUTED_TONE_not_an_invented_colour(surface):
    """`-1` is not a byte the wire can produce — conflating it with a real
    zero DATA byte (now legitimately pure black) would make "no message
    here yet" indistinguishable from "a message arrived and its value was
    0". The muted tone must differ from black, and from a real near-zero
    value too (a genuine 1 or 2 is a very dark GREY, not the muted BLUE-
    grey `quietSquare` is)."""
    _, piece = _spectrogram(surface)
    quiet = _rgb(piece.property("quietSquare"))
    zero = _rgb(_call(piece, "midiColour", 0))
    near_zero = _rgb(_call(piece, "midiColour", 2))
    assert zero == (0, 0, 0), "a real zero DATA byte must be exact black"
    assert quiet != zero, "the -1 sentinel must not draw the same colour a real 0 does"
    assert quiet != near_zero, (
        "the -1 sentinel must not be confusable with a genuinely small real value")
    assert _rgb(_call(piece, "colourFor", -1)) == quiet
    assert _rgb(_call(piece, "colourFor", 0)) == zero
    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_recycle_PULLS_FROM_THE_LIVE_RING_and_columnData_reflects_it(surface):
    """End to end: a real message on the ring reaches `columnData` through
    `Spectrogram.takeMessages()`, in order, undecoded — status byte
    included — filling its own 3-row message-slot; the column's other two
    message-slots, with no message behind them, come back fully padded.
    """
    _, piece = _spectrogram(surface)
    ring = surface.shell.engine.ring
    assert ring is not None, "the fixture built no ring — see tests/surface.py"

    # DRAINED FIRST. The piece has already been on screen for `run_for(0.25)`
    # — long enough for its own 130ms Timer to have recycled once or twice
    # off the fixture's OWN seeded history — so whatever the model is still
    # holding has to be cleared before a controlled message can be asserted
    # as THE newest column. `takeMessages` is a public Slot; called directly
    # from Python it is an ordinary method.
    surface.models.spectrogram.takeMessages(1_000_000)

    # ONE clean 3-byte CC message — a whole message-slot with nothing left
    # over, and the ONLY message on the ring, so the column's other two
    # message-slots must come back fully padded.
    ring.port("Osmose Haken").outbound(bytes([0xB0 | 15, 109, 21]))
    surface.models.spectrogram.poll(1.0)

    _call0(piece, "recycle")
    columns = _as_list(piece.property("columnData"))
    newest = _as_list(columns[-1])
    rows = piece.property("rows")
    message_rows = piece.property("messageRows")
    assert len(newest) == rows
    assert newest[:3] == [0xB0 | 15, 109, 21], (
        "the first message-slot must hold the bytes just fed to the ring, "
        "in order, status byte included")
    assert newest[message_rows:] == [-1] * (rows - message_rows), (
        "the OTHER message-slots, with no message behind them, must be "
        "fully padded with -1, never invented or repeated data")
    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_a_SHORT_message_is_PADDED_to_fill_its_own_message_slot(surface):
    """By request: "pad 2 and 1 char messages." A Program Change (2 bytes)
    and a bare clock tick (1 byte) each get their own 3-row message-slot,
    the shortfall filled with -1 — never left shorter, and never bleeding
    into the NEXT message's own slot."""
    _, piece = _spectrogram(surface)
    ring = surface.shell.engine.ring
    surface.models.spectrogram.takeMessages(1_000_000)

    haken = ring.port("Osmose Haken")
    haken.outbound(bytes([0xC0 | 3, 12]))     # Program Change: 2 bytes
    haken.outbound(bytes([0xF8]))             # a bare clock tick: 1 byte
    surface.models.spectrogram.poll(1.0)

    _call0(piece, "recycle")
    newest = _as_list(_as_list(piece.property("columnData"))[-1])
    message_rows = piece.property("messageRows")
    assert newest[0:message_rows] == [0xC0 | 3, 12, -1], (
        "a 2-byte message must keep both its own real bytes and pad ONE -1")
    assert newest[message_rows:2 * message_rows] == [0xF8, -1, -1], (
        "a 1-byte message must keep its own real byte and pad TWO -1s")
    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_a_LONG_message_is_TRUNCATED_to_its_own_message_slot(surface):
    """A framed sysex is the only message on this wire longer than 3 bytes
    — `Spectrogram.takeMessages()` hands it back FULL LENGTH (see the model
    test of the same shape), and this PIECE crops it to its own slot rather
    than growing the grid or spilling into the next one."""
    _, piece = _spectrogram(surface)
    ring = surface.shell.engine.ring
    surface.models.spectrogram.takeMessages(1_000_000)

    ring.port("Osmose Haken").inbound(bytes([0xF0, 0x00, 0x00, 0x37, 0xF7]))
    surface.models.spectrogram.poll(1.0)

    _call0(piece, "recycle")
    newest = _as_list(_as_list(piece.property("columnData"))[-1])
    message_rows = piece.property("messageRows")
    assert newest[0:message_rows] == [0xF0, 0x00, 0x00], (
        "a message longer than one slot must be cropped to its first "
        "messageRows bytes, never overflow into the next slot")
    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_a_TEARDOWN_MID_FLIGHT_never_evaluates_a_script_on_a_dead_item(surface):
    """Regression test for the bug the design doc's §4 records by name:
    a `SequentialAnimation` whose middle step was a `ScriptAction` calling
    back into this item's own `recycle()` evaluated that script against a
    half-destroyed context whenever the screensaver's `Loader` swapped
    pieces mid-flight — invisible running this piece alone, reproducible
    only by tearing it down WHILE its own conveyor is mid-cycle.

    So this drives exactly that: load the piece, wait less than one
    `columnIntervalMs` (so the belt is mid-slide), then swap to a DIFFERENT
    piece — the Loader destroys this one immediately — and require no QML
    warning to follow.
    """
    saver, piece = _spectrogram(surface)
    interval_s = piece.property("columnIntervalMs") / 1000.0
    run_for(interval_s * 0.4)               # mid-slide, well before a recycle
    saver.setProperty("index", 0)           # tears the spectrogram item down
    run_for(interval_s * 1.5)               # past where the old recycle would fire
    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_watching_FOLLOWS_THE_PIECES_OWN_LIFETIME(surface):
    """No pane, no `visible` — the piece's own existence is the gate. The
    screensaver's `Loader` destroys the previous item and creates this one
    on every fade and every sleep/wake, so `Component.onCompleted`/
    `onDestruction` already mean exactly "on screen right now".
    """
    assert surface.models.spectrogram.watching is False, \
        "nothing has loaded the piece yet"
    _spectrogram(surface)
    assert surface.models.spectrogram.watching is True

    saver = surface.find("screensaver")
    saver.setProperty("index", 0)           # tears the spectrogram item down
    run_for(0.05)
    assert surface.models.spectrogram.watching is False
    surface.assert_quiet()
    surface.models.device.set_idle_state("awake")


def test_the_piece_is_SILENT_when_the_ring_is_UNAVAILABLE_not_merely_quiet(surface):
    """The permanent nothing (`--ring-mb 0`) silences it, exactly as an
    empty patch silenced the 3D pieces until 2026-09-25; a merely QUIET wire —
    the ordinary case here, since the fixture's ring is real — does not.
    """
    saver = surface.find("screensaver")
    index = _as_list(saver.property("names")).index("spectrogram")
    assert _call(saver, "silent", index) is False, (
        "the fixture's ring is real and available — the piece must not be "
        "silenced by a merely quiet one")

    surface.models.spectrogram.attach(None)   # simulates --ring-mb 0
    assert _call(saver, "silent", index) is True
    surface.assert_quiet()


def test_the_pool_drops_the_spectrogram_when_the_ring_goes_off(surface):
    """The same fact, read through `candidates()` — what the random draw
    may actually land on."""
    saver = surface.find("screensaver")
    index = _as_list(saver.property("names")).index("spectrogram")
    saver.setProperty("order", [])
    assert index in _as_list(_call0(saver, "candidates"))

    surface.models.spectrogram.attach(None)
    assert index not in _as_list(_call0(saver, "candidates"))
