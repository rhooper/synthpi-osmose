################################################################################
# test_preserve_flash.py — the part of `probe_preserve.py flash` that CROSSES A
# POWER CYCLE, and therefore cannot be checked at the instrument.
#
# THE HARDWARE IS NOT THE PART THAT CAN BE SILENTLY WRONG. Whether the Osmose
# takes a `ccTask 8` is answered by running it; whether the run's own reading of
# "did it survive" is right is answered by nobody, because a wrong verdict looks
# exactly like a right one — a number, a word, and a person who has just spent
# five minutes power cycling an instrument and would like to be told yes.
#
# This project has made that mistake in its neighbouring form already. `Pedal2`
# read back correct and was gone at the next preset change, and the lesson
# written into CLAUDE.md is that *a write that reads back correct is not a write
# that LASTS*. The flash question adds a third kind of lasting and one more way
# to misread it: the value the probe writes could be the power-on default, in
# which case SURVIVED means nothing at all. `flash_verdict` has an AMBIGUOUS
# state for exactly that, and the assertion below is what stops somebody
# collapsing the five states into a boolean.
#
# Everything here runs off the committed captures and the pure functions. No
# port is opened; `Link` is never constructed.
################################################################################

import importlib.util
import json
import sys
from pathlib import Path

import mido
import pytest

from osmose.wire import haken
from osmose.wire.dump import decode
from tests import corpus

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "probe_preserve.py"
FIXTURES = ROOT / "tests" / "fixtures"


@pytest.fixture(scope="module")
def probe():
    """The script, imported by path — the idiom `test_partial_dump.py` uses."""
    spec = importlib.util.spec_from_file_location("probe_preserve", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _fixture_dump(name: str):
    raw = json.loads((FIXTURES / name).read_text())
    rows = raw["messages"] if isinstance(raw, dict) else [[0.0, m] for m in raw]
    messages = []
    for _at, data in rows:
        try:
            messages.append(mido.Message.from_bytes(bytes(data)))
        except (ValueError, IndexError):
            pass
    return decode(messages)


def _receipt(probe, **overrides):
    fields = dict(  # noqa: C408 — a kwargs bundle, spread below
        flag="pres-ped", poke_id=57, original=1, written=0,
        originals={"pres-surf": 0, "pres-ped": 1, "pres-enc": 1},
        preset_name="altersaw", firmware="firmware 10.52, hardw 6 = Osmose",
        committed=True, acknowledged=False, when="2026-08-02T10:00:00")
    fields.update(overrides)
    return probe.Receipt(**fields)


# ── Reading the flags off a real dump ─────────────────────────────────────────

def test_preserve_flags_read_the_two_committed_configurations(probe):
    """The three ids, off the captures this project already has.

    Both are configurations off this instrument and they DISAGREE, which is the
    fact the flash docstring rests on — see the next test.
    """
    analog = probe.preserve_flags(
        _fixture_dump("config-dump-beta-formulas.json"))
    moog = probe.preserve_flags(_fixture_dump("config-dump-alpha.json"))

    assert analog == {"pres-surf": 0, "pres-ped": 1, "pres-enc": 1}
    assert moog == {"pres-surf": 0, "pres-ped": 0, "pres-enc": 0}


def test_the_corpus_cannot_say_whether_the_flags_are_GLOBAL_or_PER_PRESET(probe):
    """The evidence `flash-check`'s caveat quotes, pinned so it cannot rot.

    WITHIN one capture session, four different presets report IDENTICAL flags —
    which is what global looks like. ACROSS sessions a different capture reports
    different ones — which is what per-preset looks like, and also what global
    plus somebody changing it between sessions looks like.

    Neither reading is available off disk, and that is precisely why
    `flash-check` refuses to answer when a different preset is loaded rather
    than quietly comparing anyway. If a future capture ever settles it, this
    test is what fails and says where the claim was written down.
    """
    within = {burst.dump.preset_name: probe.preserve_flags(burst.dump)
              for burst in corpus.substantial("scan-segment-4-slots")
              if burst.dump.matrix}
    assert len(within) >= 4, "the scan segment should hold several presets"
    assert len({tuple(sorted(flags.items())) for flags in within.values()}) == 1

    across = probe.preserve_flags(_fixture_dump("config-dump-alpha.json"))
    assert across != next(iter(within.values()))


def test_an_ANNOUNCEMENT_states_no_flag_at_all_which_is_not_zero(probe):
    """`None` and `0` are different answers and must not collapse.

    A ~20-message announcement carries no `s_Mat_Poke`, so it states none of the
    three. Read as zero it would say `PresPed` is OFF — a confident, wrong,
    plausible answer about a preset the burst barely described, and the same
    shape of fault as the truncated control text.
    """
    stub = next(burst for burst in corpus.substantial("recall-double-burst")
                if not burst.dump.matrix)
    assert probe.preserve_flags(stub.dump) == {
        "pres-surf": None, "pres-ped": None, "pres-enc": None}


# ── What to write ─────────────────────────────────────────────────────────────

def test_opposite_never_returns_what_it_was_given(probe):
    """The whole reason the probe does not write back what it found.

    A run that wrote the value already there would come back SURVIVED after any
    power cycle, commit or no commit, and would be a measurement of nothing.
    """
    for value in (0, 1, 7, 127, None):
        assert probe.opposite(value) != value


# ── The receipt, which is the only thing that crosses the power cycle ─────────

def test_a_receipt_survives_a_round_trip_through_json(probe):
    receipt = _receipt(probe)
    assert probe.Receipt.from_json(receipt.to_json()) == receipt


def test_a_receipt_records_ALL_THREE_flags_not_only_the_one_written(probe):
    """A commit takes whatever is in RAM, so the record has to be as wide.

    `flash` writes one flag and `ccTask 8` makes ALL of them permanent. A
    receipt naming only the field under test would leave the operator unable to
    put back something the run made permanent without ever touching it.
    """
    receipt = _receipt(probe)
    assert set(receipt.originals) == set(probe.FLAGS)


def test_a_truncated_receipt_is_REFUSED_rather_than_defaulted(probe):
    """`getattr(x, "field", default)` on a dataclass is a silent wrong answer.

    The same shape as this project's `macro_lsb` hour: a missing field that
    reads as an empty one turns "this receipt does not say" into "this receipt
    says nothing was there", and `flash-restore` would then poke a zero into a
    flag it was supposed to leave alone.
    """
    raw = json.loads(_receipt(probe).to_json())
    del raw["original"]
    with pytest.raises(ValueError):
        probe.Receipt.from_json(json.dumps(raw))


# ── The verdict ───────────────────────────────────────────────────────────────

def test_the_verdict_names_all_five_outcomes(probe):
    receipt = _receipt(probe, original=1, written=0)
    assert probe.flash_verdict(receipt, 0, "altersaw").state == "SURVIVED"
    assert probe.flash_verdict(receipt, 1, "altersaw").state == "REVERTED"
    assert probe.flash_verdict(receipt, 5, "altersaw").state == "NEITHER"
    assert probe.flash_verdict(receipt, None, "altersaw").state == "UNREADABLE"

    # written == original: the probe measured nothing, whatever came back.
    nothing = _receipt(probe, original=1, written=1)
    assert probe.flash_verdict(nothing, 1, "altersaw").state == "AMBIGUOUS"


def test_AMBIGUOUS_beats_a_matching_value(probe):
    """The ordering inside `flash_verdict`, and it is load-bearing.

    If `observed == written` were tested first, a receipt whose write was a
    no-op would report SURVIVED — the most confident possible answer, from the
    one run that measured nothing. The ambiguity check has to come before every
    comparison, not after.
    """
    nothing = _receipt(probe, original=0, written=0)
    verdict = probe.flash_verdict(nothing, 0, "altersaw")
    assert verdict.state == "AMBIGUOUS"
    assert not verdict.conclusive


def test_a_DIFFERENT_PRESET_makes_even_a_matching_value_inconclusive(probe):
    """A flag read off another preset is not the same measurement.

    The value can be right and the reading still be about something else. So
    `conclusive` is False and the description says which of the two it is,
    rather than reporting a clean SURVIVED for a preset nobody committed under.
    """
    receipt = _receipt(probe, preset_name="altersaw")
    verdict = probe.flash_verdict(receipt, 0, "ambiant analog 1")
    assert verdict.state == "SURVIVED"
    assert verdict.preset_changed
    assert not verdict.conclusive
    assert any("DIFFERENT PRESET" in row
               for row in probe.describe(verdict, receipt))


def test_a_SURVIVED_always_prints_the_control_run(probe):
    """A yes that does not say what it cannot prove is worse than no answer.

    Two other stories explain a surviving value — the committed value being the
    power-on default, and a plain poke already being persistent — and only the
    `--no-commit` control separates them from the commit. So the words have to
    be in the output of every SURVIVED, not in a docstring somebody may read.
    """
    receipt = _receipt(probe)
    text = "\n".join(probe.describe(
        probe.flash_verdict(receipt, 0, "altersaw"), receipt))
    assert "--no-commit" in text
    assert "power-on default" in text
    assert "flash-restore" in text


def test_a_REVERTED_does_not_ask_for_a_control_run(probe):
    """A clean no needs no control and leaves nothing to restore.

    The instrument put the value back itself, so telling the operator to run a
    restore would send a poke for no reason — and telling them to power cycle
    again would spend the one resource this probe is expensive in.
    """
    receipt = _receipt(probe)
    text = "\n".join(probe.describe(
        probe.flash_verdict(receipt, 1, "altersaw"), receipt))
    assert "--no-commit" not in text
    assert "Nothing needs restoring" in text


# ── The guard, which a script bypassing the router has to enforce itself ──────

def test_CC_117_is_refused_on_every_channel(probe):
    """The DSP ping. `router.py` blocks it and a probe does not go through it."""
    for channel in range(16):
        with pytest.raises(probe.Refused):
            probe.refuse_if_dangerous(mido.Message(
                "control_change", channel=channel, control=117, value=0))


def test_the_probes_OWN_messages_all_pass_its_own_guard(probe):
    """Including the flash commit, which is the one message this file is about.

    The guard is worthless if the thing it protects is not run through it. Every
    message `flash` can emit is checked here, so a helper that silently started
    resolving to CC 117 would fail this rather than the instrument.
    """
    outbound = [haken.request_config_dump(), haken.flash_commit()]
    outbound += haken.mat_poke(haken.Mat.PRES_PED, 1)
    outbound += haken.select_preset(30, 7)
    for message in outbound:
        probe.refuse_if_dangerous(message)


def test_the_flash_commit_really_is_ccTask_8_on_channel_16(probe):
    """`curGloToFlash` = 8. Pinned, because the whole probe is about this byte."""
    commit = haken.flash_commit()
    assert commit.type == "control_change"
    assert commit.channel == haken.CH_CONFIG
    assert commit.control == int(haken.CC.TASK)
    assert commit.value == int(haken.Task.CUR_GLO_TO_FLASH) == 8


# ── The acknowledgement that may or may not exist ─────────────────────────────

def test_task_reports_finds_the_finalizing_echo_and_ignores_other_channels(probe):
    """`ccTask` is a tx: report channel too, and 125 is "finalizing flash".

    An echo on channel 16 is the device speaking. The identical CC number on
    channel 1 is a macro MSB — `ch1_cc` is keyed by CC number and 109 is in the
    extended macro range — so a reader that did not check the channel would
    report a flash acknowledgement every time a macro moved.
    """
    heard = probe.task_reports([
        mido.Message("control_change", channel=0, control=109, value=125),
        haken.flash_commit(),
        mido.Message("control_change", channel=haken.CH_CONFIG,
                     control=109, value=probe.TASK_FINALIZING),
    ])
    assert heard == [8, probe.TASK_FINALIZING]


def test_no_committed_capture_contains_a_finalizing_report(probe):
    """Nothing here has ever sent a commit, so nothing should have answered one.

    Not an assertion about the firmware — it is a statement about the corpus,
    and it is what makes a `finalizing` in a future capture MEAN something. If
    the device turned out to send 125 unprompted, the commit's acknowledgement
    would be worthless and this is where that would surface.

    THE SECOND ASSERTION IS THE ONE THAT KEEPS THE FIRST HONEST. "125 is in
    none of them" holds perfectly against a reader that finds nothing anywhere,
    which is what a channel typo or a renamed CC would produce — and it would
    read as a clean result. So the corpus must be shown to contain `ccTask`
    reports at all before their contents mean anything.
    """
    seen: list[int] = []
    for name in corpus.scenarios():
        for burst in corpus.substantial(name):
            reports = probe.task_reports(burst.messages)
            assert probe.TASK_FINALIZING not in reports
            seen += reports
    assert seen, ("no ccTask report was found in any capture — the reader is "
                  "broken, not the corpus")
