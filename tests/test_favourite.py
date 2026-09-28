################################################################################
# test_favourite.py — the differ `probe_favourite.py` judges with.
#
# THE PROBE IS ONE BUTTON PRESS AND THE JUDGEMENT IS NOT. Whether the Osmose
# transmits anything when a preset is favourited is answered by asking it; what
# CANNOT be answered at the instrument is whether the comparison doing the
# asking would recognise the answer, or would invent one.
#
# Both failures are live here and neither announces itself:
#
#   INVENTING ONE. A before/after comparison is only as good as the list of
#   things excluded from it, and this project has got that list wrong twice.
#   `ccLoopDetect` is recorded in CLAUDE.md as the CC that differs between any
#   two dumps — recorded on CHANNEL 1, and a dump carries the same number on
#   channel 16, so a probe reading the second as a write reported exactly that.
#   Driving this differ over the committed captures turns up two more that
#   nobody has written down: `ch1 cc120` and `ch16 cc111` move between two
#   untouched configurations of ONE preset. A probe carrying
#   `probe_partial_dump.py`'s exclusion list would have called both of them the
#   favourite.
#
#   MISSING ONE. `watch_changes.py` compares five of the eleven state-bearing
#   fields a `Dump` carries. That is the right five for the question it asks and
#   it is not "diff every field" — a favourite landing in a stream nobody has
#   thought about would be invisible, with a clean, confident, empty diff.
#
# Everything here runs off the committed captures. No port is opened; `Link` is
# never constructed.
################################################################################

import importlib.util
import sys
from pathlib import Path

import mido
import pytest

from osmose.wire import haken
from osmose.wire.dump import Cell, Dump
from tests import corpus

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "probe_favourite.py"
CORPUS = ROOT / "tests" / "fixtures" / "corpus"


@pytest.fixture(scope="module")
def probe():
    """The script, imported by path — the idiom `test_partial_dump.py` uses."""
    spec = importlib.util.spec_from_file_location("probe_favourite", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def pairs(probe):
    """Back-to-back configurations of ONE preset — the offline `control`."""
    return probe.same_preset_config_pairs(sorted(CORPUS.glob("*.json")))


# ── The corpus must actually contain what these tests are about ───────────────

def test_the_corpus_really_holds_untouched_configuration_pairs(pairs):
    """Guard against a vacuous suite.

    EVERY FLOOR ASSERTION BELOW HOLDS PERFECTLY AGAINST AN EMPTY LIST. If the
    splitter, the pairing rule or the corpus path ever breaks, the tests stop
    having anything to say and the file goes green — the tag-chip trap and the
    empty-library trap in a third place. This is the one test that fails when
    there is nothing to test.
    """
    assert len(pairs) >= 2, (
        f"expected the corpus to hold back-to-back configurations of one "
        f"preset, found {len(pairs)}. The splitter or the pairing is broken, "
        f"not the captures.")
    assert {name for name, _, _ in pairs} == {"scan-segment-4-slots.json"}


def test_the_TERMINATOR_splitter_gives_one_statement_per_burst(probe):
    """...and the time-gap splitter does not, which is why this one exists.

    `tests/corpus.py` splits on a 0.4 s gap, which is right for asking what the
    instrument TRANSMITTED. It is wrong for asking what the instrument SAID: an
    announcement and the configuration behind it fall inside one gap four times
    in this corpus, and the merged burst decodes as a healthy configuration
    with two terminators. Paired as a control it produced a 146-key "floor" —
    one whole preset against another — which looks exactly like the thing a
    floor is for.
    """
    for path in sorted(CORPUS.glob("*.json")):
        for dump in probe.bursts(path):
            assert dump.terminators <= 1, f"{path.name} burst has two statements"

    merged = [burst for name in corpus.scenarios()
              for burst in corpus.substantial(name)
              if burst.dump.terminators > 1]
    assert merged, ("the gap splitter no longer merges anything — this test's "
                    "premise has changed, not its conclusion")


# ── Diff EVERY field ──────────────────────────────────────────────────────────

def test_flatten_accounts_for_EVERY_field_of_a_dump(probe):
    """A field added to `Dump` must not become invisible to this differ.

    The failure it prevents is silent by construction: an un-flattened field
    simply never differs, so the probe reports a clean null result for a
    favourite that landed squarely in it. `NOT_STATE` is the list of fields
    deliberately not compared, each for a stated reason, and this asserts that
    it plus what `flatten` actually emits is the whole dataclass.

    DRIVEN OFF A DUMP WITH EVERY FIELD POPULATED, and not off a capture. The
    corpus carries no stream 19, so a real configuration produces no formula key
    and the accounting would have to take `formula` and `formulas` on trust —
    which is the one part of it worth checking, since those are the two fields
    most recently added to `Dump`.
    """
    everything = Dump(
        preset_name="x", control_text="i=a A=b", streams_seen={0, 1, 20},
        matrix={57: 1}, formula={3: 4}, formulas={9: {3: 4}},
        cells={(13, 13): Cell(value=2)}, ch1_cc={12: 64}, ch16_cc={111: 1},
        macros={7: 8192}, macro_lsb={(86, 12): 3})
    flat = probe.flatten(everything)

    # Which dataclass field each flat key came from, by the prefix `flatten`
    # writes. Stated here rather than derived, so renaming a field breaks this
    # test rather than quietly dropping it out of the accounting.
    represented = {
        "preset_name": "name" in flat,
        "control_text": "control text" in flat,
        "streams_seen": "streams" in flat,
        "ch1_cc": any(k.startswith("ch1 cc") for k in flat),
        "ch16_cc": any(k.startswith("ch16 cc") for k in flat),
        "matrix": any(k.startswith("stream20 id") for k in flat),
        "formula": any(k.startswith("formula id") for k in flat),
        "formulas": any(k.startswith("formula[") for k in flat),
        "cells": any(k.startswith("cell ") for k in flat),
        "macros": any(k.startswith("macro ") and "frac" not in k for k in flat),
        "macro_lsb": any(k.startswith("macro frac ") for k in flat),
    }
    missing = [name for name, present in represented.items() if not present]
    assert not missing, f"{missing} produced no key from a populated dump"

    assert set(Dump.__dataclass_fields__) == set(represented) | probe.NOT_STATE


def test_flatten_finds_all_of_that_in_a_REAL_configuration_too(probe, pairs):
    """...except the formulas, which the corpus does not carry.

    The test above proves `flatten` CAN emit every field; this proves the ones
    a dump actually states are really there, so the accounting is not holding
    against a shape only a test ever builds.
    """
    _, first, _ = pairs[0]
    flat = probe.flatten(first)
    for prefix in ("ch1 cc", "ch16 cc", "stream20 id", "cell ", "macro ",
                   "macro frac "):
        assert any(key.startswith(prefix) for key in flat), prefix
    assert flat["name"] and flat["control text"] and flat["streams"]


def test_a_dump_does_not_differ_from_itself(probe, pairs):
    for _name, first, _second in pairs:
        assert probe.differences(first, first) == {}


# ── The floor, and why it must be measured here rather than inherited ─────────

def test_two_untouched_configurations_leave_NOTHING_above_their_own_floor(
        probe, pairs):
    """The offline form of `control`: nothing moved, so nothing is attributable."""
    for name, first, second in pairs:
        floor = probe.measure_floor([first, second])
        assert probe.attributable(first, second, floor) == {}, name


def test_the_MEASURED_floor_holds_two_keys_no_carried_list_would_have(
        probe, pairs):
    """THE FINDING, and the reason `watch` measures its floor in-session.

    `ch1 cc120` is all-sound-off, which this project already knows follows OUR
    recall rather than a preset load — so it is in the burst the scan provoked
    and absent from the solicited dump behind it, and `differences` sees
    `0 -> None`. `ch16 cc111` is `ccEdState`, the ~10 s heartbeat.

    Neither is in `probe_partial_dump.py`'s exclusion list, which is the list
    anybody writing this probe would have copied. Both would have been reported
    as something the favourite did.
    """
    floor: set = set()
    for _name, first, second in pairs:
        floor |= probe.measure_floor([first, second])

    assert "ch1 cc120" in floor
    assert "ch16 cc111" in floor
    assert not {"ch1 cc120", "ch16 cc111"} & probe.KNOWN_VOLATILE


def test_a_key_ABSENT_from_one_side_counts_as_a_difference(probe, pairs):
    """Absence is a change, and reading it as "unchanged" hides `ch1 cc120`.

    A dict comparison that iterated one side's keys would find nothing to
    compare and report agreement — which is how a CC that is present in one
    burst and gone from the next becomes invisible.
    """
    _name, first, second = pairs[0]
    assert probe.differences(first, second)["ch1 cc120"] == (0, None)


def test_measure_floor_needs_two_dumps_to_be_a_floor(probe, pairs):
    _name, first, _second = pairs[0]
    assert probe.measure_floor([]) == set()
    assert probe.measure_floor([first]) == set()


# ── ...and it must still see a real change ────────────────────────────────────

def test_the_differ_sees_a_whole_preset_change(probe, pairs):
    """Or every null result above is a null result about a broken differ."""
    _, one, _ = pairs[0]
    _, other, _ = pairs[1]
    assert one.preset_name != other.preset_name
    changed = probe.attributable(one, other, set())
    assert len(changed) > 10
    assert "name" in changed
    assert "control text" in changed


def test_an_ANNOUNCEMENT_is_refused_rather_than_diffed(probe):
    """A ~20-message announcement carries no `s_Mat_Poke`.

    Diffed against a configuration it reports seventy stream-20 ids and every
    patch point as having vanished — large, confident, entirely spurious, and
    exactly what somebody would read as "the favourite touched everything".
    """
    stubs = [dump for path in sorted(CORPUS.glob("*.json"))
             for dump in probe.bursts(path)
             if dump.preset_name and not dump.matrix]
    assert stubs, "the corpus holds no announcement to check against"
    for stub in stubs:
        assert not probe.substantive(stub)


# ── The reversal, which is the strongest thing the probe can observe ──────────

def test_reverses_requires_the_same_keys_going_the_other_way(probe):
    forward = {"stream20 id99": (0, 1), "ch16 cc77": (3, 4)}
    assert probe.reverses(forward, {"stream20 id99": (1, 0), "ch16 cc77": (4, 3)})
    # ...a different value back
    assert not probe.reverses(forward, {"stream20 id99": (1, 0),
                                        "ch16 cc77": (4, 9)})
    # ...a key that did not come back at all
    assert not probe.reverses(forward, {"stream20 id99": (1, 0)})
    # ...an extra key that was never pressed
    assert not probe.reverses(forward, {"stream20 id99": (1, 0),
                                        "ch16 cc77": (4, 3),
                                        "ch1 cc5": (1, 2)})


def test_NOTHING_reversing_NOTHING_is_not_a_confirmation(probe):
    """Empty in, False out — the null result wearing the right shape.

    `set() == set()` is True, so the obvious implementation calls two empty
    diffs a clean reversal, which is the most confident possible reading of a
    run in which the instrument did nothing at all.
    """
    assert not probe.reverses({}, {})


def test_reverses_holds_against_two_REAL_configurations(probe, pairs):
    """Driven off the wire rather than off tuples this test invented.

    A -> B and B -> A is a reversal; A -> B against A -> C is not, however
    similar the two look.
    """
    _, one, _ = pairs[0]
    _, other, _ = pairs[1]
    forward = probe.attributable(one, other, set())
    assert probe.reverses(forward, probe.attributable(other, one, set()))
    assert not probe.reverses(forward, probe.attributable(one, one, set()))


# ── The verdict ───────────────────────────────────────────────────────────────

def _judge(probe, **overrides):
    fields = dict(changes={}, reversed_cleanly=None, control_ran=False,  # noqa: C408 — a kwargs bundle, spread below
                  control_changes={}, operator_confirmed=None, volunteered=0)
    fields.update(overrides)
    return probe.verdict(**fields)


def test_a_change_that_REVERSES_is_the_positive_result(probe):
    outcome = _judge(probe, changes={"ch16 cc7": (0, 1)}, reversed_cleanly=True)
    assert outcome.state == "REACHES"


def test_a_change_that_does_NOT_reverse_is_inconclusive(probe):
    """A toggle is its own inverse, so a one-way move is more likely a floor.

    Reporting it as a finding would put a field on the panel that wanders.
    """
    outcome = _judge(probe, changes={"ch16 cc7": (0, 1)}, reversed_cleanly=False)
    assert outcome.state == "INCONCLUSIVE"
    assert any("did NOT undo" in note for note in outcome.notes)


def test_silence_with_NO_positive_control_names_BOTH_explanations(probe):
    """The exact sentence this probe exists to be able to say honestly."""
    outcome = _judge(probe)
    assert outcome.state == "INCONCLUSIVE"
    assert "does not reach the engine" in outcome.detail
    assert "button was not pressed" in outcome.detail


def test_silence_on_BOTH_the_press_and_the_control_says_nothing(probe):
    """The comparison did not see a front-panel action it was told to expect.

    Reading that as "favourites do not reach the wire" would be a conclusion
    about a run in which nothing was demonstrated to work.
    """
    outcome = _judge(probe, control_ran=True, control_changes={})
    assert outcome.state == "INCONCLUSIVE"


def test_silence_against_a_WORKING_positive_control_is_the_negative_result(probe):
    outcome = _judge(probe, control_ran=True,
                     control_changes={"ch1 cc12": (10, 40)})
    assert outcome.state == "DOES_NOT_REACH"


def test_the_negative_result_ALWAYS_says_it_is_only_about_the_configuration(
        probe):
    """The likeliest shape of a true negative, and it must not be overstated.

    If the favourite lives on the Osmose mainboard rather than in the
    EaganMatrix DSP — where the browser and every other Tier C feature live —
    no dump would ever mention it. "It is not in the configuration" and "it is
    not on the wire" are different claims and only the first is earned.
    """
    outcome = _judge(probe, control_ran=True,
                     control_changes={"ch1 cc12": (10, 40)})
    text = " ".join(outcome.notes)
    assert "not in the configuration" in text
    assert "mainboard" in text


def test_the_positive_control_exonerates_the_DIFF_and_not_the_FINGER(probe):
    outcome = _judge(probe, control_ran=True,
                     control_changes={"ch1 cc12": (10, 40)})
    assert any("not the FINGER" in note for note in outcome.notes)


def test_an_unconfirmed_stimulus_beats_every_other_reading(probe):
    """Checked FIRST, and the order is the assertion.

    If the operator says the instrument does not show the preset as favourited,
    the button was not pressed — and every diff below is a reading of a
    different experiment. Even a clean reversal must not be reported as a
    favourite finding under those conditions.
    """
    outcome = _judge(probe, changes={"ch16 cc7": (0, 1)}, reversed_cleanly=True,
                     operator_confirmed=False)
    assert outcome.state == "INCONCLUSIVE"
    assert "did not occur" in outcome.detail


def test_volunteered_traffic_is_reported_whatever_the_diff_said(probe):
    """A burst arriving the instant the button is pressed needs no floor.

    It is the one observation in this probe that does not depend on a baseline,
    so it is carried into every outcome — including the ones where the decoded
    state did not move, which would point at the decoder rather than at the
    protocol.
    """
    for extra in ({}, {"changes": {"ch16 cc7": (0, 1)}, "reversed_cleanly": True}):
        outcome = _judge(probe, volunteered=41, **extra)
        assert any("VOLUNTEERED 41" in note for note in outcome.notes)


# ── The state broadcast, watched by value because the floor swallows it ───────

def test_ccEdState_IS_A_LIVE_STATE_CHANNEL_AND_NOT_A_CONSTANT_PING(probe):
    """ch16 CC 111, which this project's notes call the unidentified heartbeat.

    The vendor header calls it `ccEdState` — "Continuum state info (to Editor)"
    — and its low four bits an LED colour. Measured off the corpus, it is not a
    ping: it carries 1 (`ledBlue`) throughout and exactly one 6 (`ledYellow`,
    "download, etc") inside every burst that contains a PRESET LOAD, and none
    anywhere else.

    THAT IS WHY THE PROBE WATCHES IT BY VALUE RATHER THAN DIFFING IT. It moves
    on its own, so any measured floor swallows it and the diff can never
    attribute it to the favourite — while being demonstrably a channel on which
    the instrument already reports something it is doing, which makes it the
    most plausible carrier this protocol has for a front-panel state.

    A `Dump` keeps only the last reading, so this walks the raw messages.
    """
    per_burst = {}
    for name in corpus.scenarios():
        for burst in corpus.substantial(name):
            got = probe.state_values(burst.messages)
            if got:
                per_burst[(name, burst.index)] = got

    assert per_burst, "no ccEdState in any capture — the reader is broken"
    assert {value for got in per_burst.values() for value in got} == {1, 6}

    # Every 6 is in a burst that loaded a preset, and every such burst has one.
    with_six = {key for key, got in per_burst.items() if 6 in got}
    assert with_six == set(per_burst), (
        "ccEdState 6 no longer accompanies every preset load in the corpus — "
        "the reading above is what changed, not the code")
    assert all(got.count(6) == 1 for got in per_burst.values())


def test_state_values_ignores_the_same_CC_on_another_channel(probe):
    """CC 111 on channel 1 is a macro MSB, not a state broadcast.

    `ch1_cc` is keyed by CC number and 102..119 are extended macro MSBs, so a
    reader that did not check the channel would report a state change every
    time a macro moved.
    """
    assert probe.state_values([
        mido.Message("control_change", channel=0, control=111, value=64),
        mido.Message("control_change", channel=haken.CH_CONFIG,
                     control=111, value=1),
    ]) == [1]


# ── The guard, which a script bypassing the router has to enforce itself ──────

def test_CC_117_is_refused_on_every_channel(probe):
    """The DSP ping. `router.py` blocks it and a probe does not go through it."""
    for channel in range(16):
        with pytest.raises(probe.Refused):
            probe.refuse_if_dangerous(mido.Message(
                "control_change", channel=channel, control=117, value=0))


def test_the_ONLY_message_this_probe_sends_is_a_dump_request(probe):
    """It asks and never writes, and that claim is worth pinning.

    `request_config_dump` is the identical class of message the surface app
    sends every ten seconds of its life.
    """
    request = haken.request_config_dump()
    probe.refuse_if_dangerous(request)
    assert request.type == "control_change"
    assert request.channel == haken.CH_CONFIG
    assert request.control == int(haken.CC.TASK)
    assert request.value == int(haken.Task.CONFIG_TO_MIDI)

    source = SCRIPT.read_text()
    assert "mat_poke" not in source
    assert "select_preset" not in source
    assert "set_cell" not in source
