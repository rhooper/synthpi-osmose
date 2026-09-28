################################################################################
# test_dsp_usage.py — ch16 CC 114, the DSP processing-usage report.
#
# `cc_txUsg_rxDis` (HakenMidi.h:901-902): transmitted by the DSP it is
# processing usage, `32*dsp# + 4%units (0-25)`; received by it, a utility
# sensor-display mode. This file proves three things off the COMMITTED corpus,
# with no hardware anywhere:
#
#   1. The instrument really sends it — as a TRIO, one message per DSP, in the
#      preamble of every recall answer — so the header bar is drawn from a
#      measurement and not from a header entry nobody checked.
#   2. It does NOT arrive with a front-panel change or an idle-poll answer, so
#      "no data" is a state the surface has to draw and never invents a zero.
#   3. Channel 1's CC 114 (the macro m43/m85) never contaminates the reading:
#      the channel is the whole identification.
################################################################################

import json
from pathlib import Path

import corpus
import mido

from osmose.core.state import dump_from_snapshot, snapshot_from_dump
from osmose.wire.dump import Dump, decode

FIXTURES = Path(__file__).parent / "fixtures"


def _decode(name: str) -> Dump:
    data = json.loads((FIXTURES / "corpus" / f"{name}.json").read_text())
    return decode([mido.Message.from_bytes(bytes(raw))
                   for _at, raw in data["messages"]])


# ── The instrument sends it, and the decode keeps all three ──────────────────

def test_a_recall_answer_states_all_three_dsps():
    """The trio off `recall-double-burst`: three DSPs, one value each.

    52/53, 82, 115 decode as dsp 1..3 — the values themselves drift a unit or
    two between captures (it is a live measurement), so the assertion is the
    SHAPE: exactly the three DSP numbers, every load inside the documented
    0..25, and none of them zero on an instrument that is running a preset.
    """
    dump = _decode("recall-double-burst")
    assert set(dump.dsp_usage) == {1, 2, 3}
    assert all(0 < units <= 25 for units in dump.dsp_usage.values())


def test_every_recall_scenario_carries_the_trio_and_the_volunteered_one_does_not():
    """The trigger is OUR recall. `front-panel-change` is 665 messages of a
    preset changing on the instrument's own panel and carries none — so absence
    from a capture is a fact about what was ASKED, not about the firmware."""
    for name in ("recall-double-burst", "poll-recall-collision",
                 "scan-segment-4-slots"):
        assert set(_decode(name).dsp_usage) == {1, 2, 3}, name
    assert _decode("front-panel-change").dsp_usage == {}


def test_ch16_cc114_would_collapse_to_one_dsp_without_the_field():
    """The reason `dsp_usage` is a field: `ch16_cc` is keyed by CC number, so
    it can only ever hold the LAST DSP's message. Pinned so the collapse stays
    a documented view rather than quietly becoming the only account."""
    dump = _decode("recall-double-burst")
    survivor = dump.ch16_cc[114]
    assert survivor >> 5 == 3          # the last of the trio
    assert dump.dsp_usage[3] == survivor & 0x1F


def test_channel_1_cc114_is_a_macro_and_never_a_load():
    """Ch1 cc114 is m43/m85 — present twice in every config dump, always 64.
    A decoder keying on the NUMBER alone would report a phantom fourth DSP."""
    dump = _decode("front-panel-change")
    assert dump.ch1_cc.get(114) == 64      # the macro arrived...
    assert dump.dsp_usage == {}            # ...and was not read as a load


def test_the_scan_capture_reports_fresh_readings_per_recall():
    """`scan-segment` holds several recalls; a per-capture decode keeps the
    last trio, and every value seen along the way was in range. Driven through
    `corpus.bursts` so the split is the instrument's own timing."""
    for burst in corpus.bursts("scan-segment-4-slots"):
        for dsp, units in burst.dump.dsp_usage.items():
            assert dsp in (1, 2, 3)
            assert 0 <= units <= 25


# ── The convenience the bar draws ────────────────────────────────────────────

def test_processing_load_is_the_busiest_dsp_clamped():
    dump = Dump(dsp_usage={1: 10, 2: 25, 3: 5})
    assert dump.processing_load == 1.0
    dump = Dump(dsp_usage={1: 10})
    assert dump.processing_load == 0.4
    # An out-of-spec load field (26..31) cannot read as more than everything.
    assert Dump(dsp_usage={1: 31}).processing_load == 1.0


def test_processing_load_is_None_when_the_burst_did_not_say():
    """None, not 0.0 — 'this burst did not say' and 'the DSPs are idle' are
    different answers, and the bar draws them differently."""
    assert Dump().processing_load is None
    assert _decode("front-panel-change").processing_load is None


# ── A snapshot does not carry it, on purpose ─────────────────────────────────

def test_a_snapshot_round_trip_drops_the_measurement():
    """A snapshot means 'this preset as it LOADS'; the load is a measurement
    of a moment. A cached dump therefore answers None — the seed must not put
    a stale reading on the panel dressed as a fresh one."""
    dump = _decode("recall-double-burst")
    assert dump.dsp_usage
    back = dump_from_snapshot(snapshot_from_dump(dump))
    assert back.dsp_usage == {}
    assert back.processing_load is None
