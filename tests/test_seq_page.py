################################################################################
# test_seq_page.py — the SEQ page's take chips are MULTI-SELECT, as of §4's
# stacking (docs/superpowers/specs/archive/2026-08-05-looper-sequencer-design.md).
#
# `tests/test_press.py` already proves every chip ANSWERS a finger — one
# sweep, no special-casing, because the chip is an ordinary `TapHandler` like
# any other control on this surface. What that sweep cannot say is what
# tapping DOES: this file presses real chips through `QTest` and asserts the
# EFFECT, the same doctrine `test_browser.py`'s own header states for the
# browser's ✕ — a control that always "reacts" is not the same claim as a
# control that reacts CORRECTLY, and multi-select is exactly the kind of
# behaviour a reachability sweep cannot see (a single-select chip and a
# multi-select one both light up under a tap).
#
# TAKES ARE RECORDED THROUGH THE REAL `Engine`, NOT INJECTED INTO THE MODEL
# DIRECTLY. `Surface` builds a real `Engine` behind a transport-less `Router`
# (see `Surface`'s own header), so `engine._on_message(msg, HAKEN)` is the
# most direct way to feed it a performance without a live MIDI backend — the
# identical call `Router.poll()` makes for a real message, just without a
# transport underneath it. This exercises the SAME `looper_record_toggle`/
# `looper_toggle_take` path the wiring itself calls, rather than a shortcut
# that could drift from what a real tap actually does.
################################################################################

import mido
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from osmose.core.driver import HAKEN
from osmose.qt import probe

from .surface import Surface, run_for

# SKIPPED WHOLESALE, 2026-08-09 — the owner's own words: "remove the
# sequencer tab (comment out)." `osmose.yaml`'s `seq` page entry is
# commented out, so `view.go("seq")` in this file's own fixture now refuses
# ("no page 'seq'") and every test below finds an empty screen rather than
# the chips it presses. The LOOPER BACKEND ITSELF (`core/looper.py`,
# `Engine._players`, `looper_record_toggle`/`looper_toggle_take`, the
# control socket's own `seq` verbs) is completely untouched — only the QML
# page these tests drive through is unreachable. Restore both the YAML entry
# and this mark together to bring it all back.
pytestmark = pytest.mark.skip(
    reason="the SEQ tab is commented out of osmose.yaml — see its own note")


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    built.models.view.go("seq")
    run_for(0.05)
    yield built
    built.close()


def tap(surface, item) -> None:
    at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    point = QPoint(int(at.x()), int(at.y()))
    QTest.mouseClick(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()


def record_a_take(surface, note: int) -> None:
    """Record one short take directly through the real `Engine` — see this
    file's own header for why `_on_message` rather than a fake transport."""
    engine = surface.shell.engine
    engine.looper_record_toggle()
    engine._on_message(
        mido.Message("note_on", channel=1, note=note, velocity=100), HAKEN)
    engine._on_message(
        mido.Message("note_off", channel=1, note=note), HAKEN)
    engine.looper_record_toggle()


def chips(surface):
    """The take chips, in Repeater (model) order — model order matches
    Python's dict-insertion order the same way `voiceBar`s do."""
    return probe.find_all(surface.window, "takeChip")


def test_two_takes_produce_two_chips(surface):
    record_a_take(surface, 60)
    record_a_take(surface, 64)
    run_for(0.05)
    assert len(chips(surface)) == 2
    surface.assert_quiet()


def test_tapping_a_chip_adds_it_to_the_playing_set(surface):
    record_a_take(surface, 60)
    run_for(0.05)

    tap(surface, chips(surface)[0])

    assert surface.models.looper.playingTakes == [0]
    assert surface.models.looper.playing
    surface.assert_quiet()


def test_a_second_tap_on_a_DIFFERENT_chip_STACKS_RATHER_THAN_REPLACES(surface):
    """The multi-select claim itself: tapping chip 1 must not turn chip 0's
    OWN playing state off — a single-select chip (the first rung's own
    behaviour) would fail exactly this assertion."""
    record_a_take(surface, 60)
    record_a_take(surface, 64)
    run_for(0.05)
    targets = chips(surface)

    tap(surface, targets[0])
    assert surface.models.looper.playingTakes == [0]

    tap(surface, targets[1])
    assert sorted(surface.models.looper.playingTakes) == [0, 1], \
        "chip 1 must ADD to the playing set, not replace chip 0 in it"
    assert targets[0].property("playingNow") is True, \
        "chip 0 must still read as playing after a DIFFERENT chip is tapped"
    assert targets[1].property("playingNow") is True
    surface.assert_quiet()


def test_tapping_a_playing_chip_again_toggles_it_back_off(surface):
    record_a_take(surface, 60)
    record_a_take(surface, 64)
    run_for(0.05)
    targets = chips(surface)

    tap(surface, targets[0])
    tap(surface, targets[1])
    assert sorted(surface.models.looper.playingTakes) == [0, 1]

    tap(surface, targets[0])                            # off again

    assert surface.models.looper.playingTakes == [1]
    assert targets[0].property("playingNow") is False
    assert targets[1].property("playingNow") is True, \
        "toggling chip 0 off must leave chip 1 untouched"
    surface.assert_quiet()


def test_the_selected_border_follows_the_most_recently_touched_chip(surface):
    """`selected` (the border) is a SEPARATE fact from `playingNow` (the
    fill) — see `SeqPage.qml`'s own header. Touching chip 1 last must move
    the selected ring there even though chip 0 is still playing."""
    record_a_take(surface, 60)
    record_a_take(surface, 64)
    run_for(0.05)
    targets = chips(surface)

    tap(surface, targets[0])
    assert targets[0].property("selected") is True

    tap(surface, targets[1])
    assert targets[1].property("selected") is True
    assert targets[0].property("selected") is False, \
        "only the most recently touched chip carries the selected border"
    assert targets[0].property("playingNow") is True, \
        "selection moving on must not stop what is already playing"
    surface.assert_quiet()
