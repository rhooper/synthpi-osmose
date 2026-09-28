################################################################################
# test_partial_dump.py — the comparator `probe_partial_dump.py` judges with.
#
# THE PROBE IS HARDWARE AND THE COMPARISON IS NOT, and only the comparison can
# be wrong in a way nobody notices. If `ccTask 22` answers, what it says has to
# be checked against a full configuration facet by facet — and the failure mode
# that matters is not "it said nothing", which is obvious at the instrument, but
# "it said something PLAUSIBLE AND WRONG", which is not.
#
# That failure mode is not hypothetical here. This wire already carries one
# reply that looks like a control text and holds almost none of it: the
# ~20-message announcement preceding every preset's real config carries the
# `C=` tag list and neither the six macro labels nor the author. It cost this
# project sixty-two seconds of a panel showing the wrong preset, precisely
# because it passed a guard shaped as "did it tell us the text?".
#
# So the corpus is what these tests run on. `tests/fixtures/corpus/` holds four
# presets that appear as BOTH an announcement and a configuration, which is a
# measured example of a partial statement about a control text — the exact
# shape a bad `contTxtToMidi` would have. A constructed fixture could only ever
# be as true as the belief that built it; these are recordings of the wire.
################################################################################

import importlib.util
import sys
from pathlib import Path

import pytest

from osmose.wire import haken

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "probe_partial_dump.py"
CORPUS = ROOT / "tests" / "fixtures" / "corpus"


@pytest.fixture(scope="module")
def probe():
    """The script, imported by path — the idiom `test_capture_corpus.py` uses."""
    spec = importlib.util.spec_from_file_location("probe_partial_dump", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def pairs(probe):
    return probe.announcement_config_pairs(sorted(CORPUS.glob("*.json")))


# ── The corpus must actually contain what these tests are about ───────────────

def test_the_corpus_really_holds_announcement_config_pairs(pairs):
    """Guard against a vacuous suite.

    EVERY ASSERTION BELOW HOLDS PERFECTLY AGAINST AN EMPTY LIST. If the burst
    splitter, the pairing rule or the corpus path ever breaks, the
    parametrised tests simply stop existing and the file goes green — which is
    the tag-chip trap and the empty-library trap in a third place. This is the
    one test that fails when there is nothing to test.
    """
    assert len(pairs) >= 4, (
        f"expected the corpus to hold announcement/config pairs, found "
        f"{len(pairs)}. The splitter or the pairing is broken, not the "
        f"captures.")
    assert {name for name, _, _ in pairs} >= {"recall-double-burst.json"}


# ── What the device really sends ──────────────────────────────────────────────

def test_every_announcement_in_the_corpus_reads_as_a_TRUNCATION(probe, pairs):
    """The measured shape of a partial statement, from four real presets.

    Not `IDENTICAL` and not `AGREES`: an announcement holds the tags and
    neither the labels nor the author, so anything treating it as a complete
    answer is repeating the bug this comparator exists to prevent.
    """
    for name, stub, config in pairs:
        result = probe.compare(config.control_text, stub.control_text)
        assert result.verdict == probe.TRUNCATED, (
            f"{config.preset_name} in {name}: announcement judged "
            f"{result.verdict}")
        assert result.usable, "a truncation may be believed for what it states"
        assert not result.complete, (
            f"{config.preset_name}: an announcement must never be judged "
            f"complete — that is the sixty-two-second bug")


def test_an_announcement_is_missing_the_labels_and_the_author(probe, pairs):
    """...and it is missing exactly those, which is why it is so convincing.

    Pinned rather than left implicit, because "it is a subset" is not the
    interesting part — WHICH facets are absent is what decides whether a
    partial could seed the preset panel at all.
    """
    for name, stub, config in pairs:
        result = probe.compare(config.control_text, stub.control_text)
        assert "author" in result.missing, f"{name}: {result.missing}"
        assert any(m.startswith("label") for m in result.missing), result.missing
        # The tags survive intact, in all four. That is what makes the stub
        # pass a naive guard.
        assert "tags" not in result.missing
        assert "tags" not in result.disagrees
        assert result.candidate.tags, "the stub does carry the tag list"
        assert not result.candidate.labels
        assert not result.candidate.author


def test_a_configuration_is_identical_to_itself(probe):
    """A comparator that cannot recognise a perfect match is no use either."""
    seen = 0
    for path in sorted(CORPUS.glob("*.json")):
        for dump in probe.bursts(path):
            if int(haken.Stream.MAT_POKE) not in dump.streams_seen:
                continue
            if not dump.control_text:
                continue
            seen += 1
            result = probe.compare(dump.control_text, dump.control_text)
            assert result.verdict == probe.IDENTICAL
            assert result.complete and result.usable
    assert seen >= 6, f"expected several configurations in the corpus, saw {seen}"


# ── The answer that would be worse than silence ───────────────────────────────

BASELINE = ("i=cutoff_cutoff ii=resonance_filterReso iii=detune_detune\n"
            "C=CL_BA_AN\nA=S.Gulluni")


@pytest.mark.parametrize("what, candidate", [
    ("a label that differs",
     "i=cutoff_cutoff ii=WRONG_wrong iii=detune_detune\nC=CL_BA_AN\nA=S.Gulluni"),
    ("an author that differs",
     ("i=cutoff_cutoff ii=resonance_filterReso iii=detune_detune\n"
      "C=CL_BA_AN\nA=Somebody.Else")),
])
def test_a_reply_that_states_something_DIFFERENT_contradicts(probe, what,
                                                             candidate):
    """The hazard case, and the only verdict that is not merely a limitation.

    A reply carrying five of six labels and the sixth WRONG is not "mostly
    right". It is unusable, and every guard written as "did it tell us the
    text?" would accept it and put wrong words on the panel.
    """
    result = probe.compare(BASELINE, candidate)
    assert result.verdict == probe.CONTRADICTS, what
    assert not result.usable
    assert not result.complete


#: A configuration whose author is EMPTY. Not an invented edge — Haken's own
#: `opeal.mid` ships `C=CL_FG.Bonneau\nG.Bonneau` with the `A=` gone, and the
#: Osmose transmits it unaltered, so a baseline with no author is a shape this
#: library really produces. See `core/state.parse_author`.
AUTHORLESS = "i=cutoff_cutoff\nC=CL_BA"


@pytest.mark.parametrize("what, candidate", [
    ("an author the configuration does not state",
     "i=cutoff_cutoff\nC=CL_BA\nA=G.Bonneau"),
    ("a tag the configuration does not state", "i=cutoff_cutoff\nC=CL_BA_XX"),
    ("a macro label the configuration does not state",
     "i=cutoff_cutoff ii=invented_invented\nC=CL_BA"),
])
def test_a_reply_that_INVENTS_a_facet_contradicts_too(probe, what, candidate):
    """The half of the rule that felt natural to get wrong, and was.

    Fewer facets than the configuration is a truncation and is usable for what
    it states. MORE facets is not a superset — both texts purport to be the
    same preset's complete `s_ConText` and the configuration is the authority,
    so a facet only the candidate states is a claim nothing supports. Judged
    `TRUNCATED` and `usable` until 2026-08-02, which would have let a reply
    put an author on the panel for a preset that has none.
    """
    result = probe.compare(AUTHORLESS, candidate)
    assert result.verdict == probe.CONTRADICTS, what
    assert not result.usable
    assert result.extra, "the invented facet must be named in the report"


def test_saying_LESS_is_still_merely_a_truncation(probe):
    """...and the fix must not have collapsed the two directions into one."""
    result = probe.compare(AUTHORLESS, "C=CL_BA")
    assert result.verdict == probe.TRUNCATED
    assert result.usable
    assert not result.extra


def test_a_SHORTENED_tag_list_contradicts_rather_than_omits(probe):
    """The `C=` line is a COMPLETE list, so a shorter one is a different claim.

    This is the distinction most likely to be collapsed by somebody tidying the
    comparator, and it is load-bearing: `CLAUDE.md` records four presets in the
    tracked export that LOSE tag codes on every restore, because an
    announcement's truncated `C=` line was allowed to write over a
    configuration's full one. Saying NOTHING about the tags is an omission;
    saying a SHORTER list is a disagreement.
    """
    result = probe.compare(BASELINE, "i=cutoff_cutoff\nC=CL_BA\nA=S.Gulluni")
    assert result.verdict == probe.CONTRADICTS
    assert "tags" in result.disagrees

    silent = probe.compare(BASELINE, "i=cutoff_cutoff")
    assert silent.verdict == probe.TRUNCATED
    assert "tags" in silent.missing


def test_the_announcements_own_shape_and_saying_nothing_are_told_apart(probe):
    result = probe.compare(BASELINE, "C=CL_BA_AN")
    assert result.verdict == probe.TRUNCATED

    assert probe.compare(BASELINE, "").verdict == probe.EMPTY
    assert not probe.compare(BASELINE, "").usable


def test_tags_are_compared_as_a_SET_and_not_in_order(probe):
    """The vendor's own shipped archives are not in CatsColl order — 289 of 529
    sorted — so requiring an order would invent a disagreement out of nothing."""
    result = probe.compare(BASELINE,
                           "i=cutoff_cutoff ii=resonance_filterReso "
                           "iii=detune_detune\nC=AN_CL_BA\nA=S.Gulluni")
    assert result.verdict in (probe.AGREES, probe.IDENTICAL)
    assert result.complete


# ── The guard that stops a message reaching the wire ──────────────────────────

def test_CC_117_is_refused_before_it_can_be_sent(probe):
    """The DSP ping. The Osmose silently disables `haken local control`.

    Tested here because a guard inside a method that needs an open port is a
    guard nobody ever runs.
    """
    with pytest.raises(probe.Refused):
        probe.refuse_if_dangerous(haken.control(117, 0))
    with pytest.raises(probe.Refused):
        probe.refuse_if_dangerous(
            haken.control(117, 64, channel=haken.CH_CONFIG))


def test_everything_this_probe_actually_sends_is_allowed(probe):
    """...and the guard does not refuse the questions the probe is made of."""
    for message in (haken.request_config_dump(),
                    haken.request_control_text(),
                    haken.task(haken.Task.ANLYS_TO_MIDI),
                    haken.task(haken.Task.INC_PRESET),
                    haken.task(haken.Task.DEC_PRESET)):
        probe.refuse_if_dangerous(message)


# ── The task numbers themselves ───────────────────────────────────────────────

def test_the_task_numbers_match_the_vendors_header():
    """Transcribed from `ref/Haken Editor 1052/HE/User Guides/HakenMidi.h`.

    PINNED AS LITERALS RATHER THAN READ FROM `ref/`, which is gitignored and
    absent on a fresh checkout — a test that skips when the evidence is missing
    is a test that is usually skipped. These four are the whole of what the
    "there is no partial dump" claim got wrong.
    """
    assert int(haken.Task.CONT_TXT_TO_MIDI) == 22   # contTxtToMidi   10.36
    assert int(haken.Task.ANLYS_TO_MIDI) == 50      # anlysToMidi     10.43
    assert int(haken.Task.DEC_PRESET) == 52         # decPreset        8.59
    assert int(haken.Task.INC_PRESET) == 53         # incPreset        8.59


def test_request_control_text_is_one_message_on_channel_16():
    message = haken.request_control_text()
    assert message.type == "control_change"
    assert message.channel == haken.CH_CONFIG
    assert message.control == int(haken.CC.TASK)
    assert message.value == 22


def test_stream_27_is_the_analysis_name_stream():
    """`s_AnlysName`, HakenMidi.h:1004, dated 10.41 — and CONFIRMED on the wire
    2026-08-02: `ccTask` 50 answers with 162 messages carrying this and no
    other stream."""
    assert int(haken.Stream.ANLYS_NAME) == 27


# ── Reading a stream `wire/dump.decode` does not accumulate ───────────────────

def _stream_open(number):
    return haken.control(haken.CC.STREAM, number, channel=haken.CH_CONFIG)


def _stream_end():
    return haken.control(haken.CC.STREAM, int(haken.Stream.STREAM_END),
                         channel=haken.CH_CONFIG)


def test_ascii_streams_reads_each_slot_separately(probe):
    """The boundaries carry the information, so the runs must not be joined.

    The device brackets every analysis slot with its own `ccStream`/
    `s_StreamEnd` pair. Concatenating them would report forty empty slots as
    one empty string — which is a different claim about the instrument, and the
    less useful one.
    """
    messages = []
    for text in (b"one", b"", b"three"):
        messages.append(_stream_open(int(haken.Stream.ANLYS_NAME)))
        padded = text + (b"\x00" if len(text) % 2 else b"")
        messages += [haken.s_data(padded[i], padded[i + 1])
                     for i in range(0, len(padded), 2)]
        messages.append(_stream_end())

    assert probe.ascii_streams(
        messages, int(haken.Stream.ANLYS_NAME)) == ["one", "", "three"]


def test_ascii_streams_ignores_every_other_stream(probe):
    """A reply may carry more than one stream; only the asked-for one counts."""
    messages = [
        _stream_open(int(haken.Stream.NAME)),
        haken.s_data(ord("n"), ord("o")),
        _stream_end(),
        _stream_open(int(haken.Stream.ANLYS_NAME)),
        haken.s_data(ord("y"), ord("e")),
        _stream_end(),
    ]
    assert probe.ascii_streams(
        messages, int(haken.Stream.ANLYS_NAME)) == ["ye"]


def test_a_blank_slot_is_a_SPACE_and_survives_the_decode(probe):
    """Measured: all forty slots came back as `' '`, not as `''`.

    Only the zero PADDING is stripped. A decoder that also stripped whitespace
    would erase the distinction between "the device sent a blank" and "the
    device sent nothing at all", and the caller is the one that decides a space
    is not a name.
    """
    messages = [_stream_open(int(haken.Stream.ANLYS_NAME)),
                haken.s_data(ord(" "), 0),
                _stream_end()]
    assert probe.ascii_streams(messages, int(haken.Stream.ANLYS_NAME)) == [" "]


def test_there_is_NO_builder_for_the_two_that_change_the_preset():
    """`decPreset`/`incPreset` are named so they can be recognised, and given no
    convenience function, exactly as `MatOp.BEGIN_POS` is.

    Everything else in `Task` is a question; these two are a preset load, which
    opens the ~1.4 s window this instrument does not forgive traffic in. A
    caller has to write `task(Task.INC_PRESET)` and mean it.
    """
    forbidden = {"next_preset", "prev_preset", "inc_preset", "dec_preset",
                 "step_preset"}
    assert not forbidden & set(dir(haken)), (
        "a convenience builder for a preset load appeared in wire/haken.py; "
        "the deliberate absence is documented on Task.DEC_PRESET")
