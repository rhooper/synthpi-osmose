################################################################################
# test_probe_config_params.py — the config-parameter probe, with NO HARDWARE.
#
# NOTHING HERE PROVES THE DEVICE ACCEPTS A STREAM-20 POKE to any of the 24
# ids under test — `scripts/probe_config_params.py` run against the
# real instrument is what would, and as of 2026-08-09 IT NEVER HAS BEEN. What
# this file pins is everything the probe decides before a byte leaves:
#
#   the ID SET      the 24 ids are read out of `matrix_view.GROUPS`' own two
#                   captions, so the probe and the CONFIG page cannot
#                   disagree about the editor's coverage.
#   the PLAN        an alternate value only ever comes from the header's own
#                   vocabulary — a flag flips, a choice takes the next named
#                   value, and `idOscFilOpt` reads its paired Typ id and
#                   REFUSES where the header names no option vocabulary
#                   (OSCn/OSCi/SNois/MUL/TANH/CRSH/GDEL). An undefined value
#                   is never planned, on the instrument-needs-a-reboot rule.
#   the ALLOW-LIST  only configToMidi, a recall, ccStream 20 and an sData
#                   pair naming one of the 24 can ever leave — task 8 (the
#                   FLASH commit), stream 19 (a FORMULA write) and every
#                   other message type are refused by `SystemExit`.
#   the CYCLE       poke/verify/restore/verify restores in a `finally`, so a
#                   readback that never arrives still puts the original
#                   value back on the wire.
#   the WIRE FORM   the poke round-trips through this project's own decoder,
#                   which was written from a real capture — the nearest thing
#                   to evidence available without the instrument.
################################################################################

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from osmose.core import matrix_view
from osmose.wire import haken
from osmose.wire.dump import decode

PROBE = (Path(__file__).resolve().parents[1]
         / "scripts" / "probe_config_params.py")

spec = importlib.util.spec_from_file_location("probe_config_params", PROBE)
probe = importlib.util.module_from_spec(spec)
sys.modules["probe_config_params"] = probe
spec.loader.exec_module(probe)


#: A matrix holding every id under test, shaped like the committed capture:
#: oscillators 1..3 are OSCn (whose Opt has NO vocabulary), 4 is LP (whose
#: Opt is the 0..3 filter cascade), 5 is OSCpwm (a two-value variant).
MATRIX = {72: 0, 73: 0, 74: 0, 75: 5, 76: 18,
          77: 0, 78: 0, 79: 0, 80: 3, 81: 1,
          82: 0, 83: 1, 84: 0, 85: 0, 86: 0,
          100: 1, 101: 0, 102: 0, 103: 0, 104: 0,
          105: 0, 106: 0, 107: 2, 108: 0}


class FakeLink:
    """`run_cycle`'s duck type: `.poke` lands on a dict, `.read_config`
    answers a Dump-shaped object. `deaf=True` models the firmware ignoring
    the poke; `fail_reads=N` models N dumps never arriving."""

    def __init__(self, matrix, *, deaf=False, fail_reads=0):
        self.matrix = dict(matrix)
        self.pokes = []
        self.deaf = deaf
        self.fail_reads = fail_reads

    def poke(self, poke_id, value):
        self.pokes.append((poke_id, value))
        if not self.deaf:
            self.matrix[poke_id] = value

    def read_config(self):
        if self.fail_reads:
            self.fail_reads -= 1
            raise RuntimeError("no dump arrived in the window")
        return SimpleNamespace(matrix=dict(self.matrix))


# ── The id set ────────────────────────────────────────────────────────────────

def test_the_24_ids_are_exactly_the_two_CONFIG_groups():
    """72..86 and 100..108 — and MEMBERSHIP is read off `matrix_view.GROUPS`
    itself, so this asserts against the header-derived table, not a copy."""
    assert sorted(probe.probe_ids()) == list(range(72, 87)) + list(range(100, 109))
    grouped = [ids for caption, ids in matrix_view.GROUPS
               if caption in probe.GROUPS_UNDER_TEST]
    assert probe.probe_ids() == [i for ids in grouped for i in ids]


def test_the_order_is_the_CONFIG_views_own_reading_order():
    """Per-oscillator triples (Typ, Opt, Ex), the 2026-08-09 reorder — the
    probe prints in the order a person reading the CONFIG page expects."""
    assert probe.probe_ids()[:6] == [72, 77, 82, 73, 78, 83]


# ── The plan ─────────────────────────────────────────────────────────────────

def test_a_flag_flips_and_a_non_flag_reading_refuses():
    assert probe.plan_for(82, MATRIX).alternate == 1
    assert probe.plan_for(83, MATRIX).alternate == 0
    refused = probe.plan_for(82, {**MATRIX, 82: 5})
    assert not refused.testable and "flag" in refused.refusal


def test_a_choice_takes_the_next_value_the_header_names():
    plan = probe.plan_for(72, MATRIX)          # OSCn -> OSCi
    assert (plan.was, plan.alternate) == (0, 1)
    plan = probe.plan_for(107, MATRIX)         # rt2SubTap -> rt2Sub
    assert (plan.was, plan.alternate) == (2, 0)


def test_a_choice_value_outside_the_vocabulary_refuses():
    refused = probe.plan_for(100, {**MATRIX, 100: 9})
    assert not refused.testable


def test_idTimeSel_steps_one_and_never_off_the_wire():
    assert probe.plan_for(105, MATRIX).alternate == 1
    assert probe.plan_for(105, {**MATRIX, 105: 127}).alternate == 126


def test_an_Opt_under_a_filter_cycles_the_cascade_0_to_3():
    plan = probe.plan_for(80, MATRIX)          # Typ4 = LP, Opt4 = 3
    assert (plan.was, plan.alternate) == (3, 0)


def test_an_Opt_under_a_two_value_variant_stays_inside_it():
    plan = probe.plan_for(81, MATRIX)          # Typ5 = OSCpwm, Opt5 = 1
    assert (plan.was, plan.alternate) == (1, 0)


def test_an_Opt_whose_type_names_no_vocabulary_is_REFUSED():
    """OSCn's Opt — the header says nothing, so nothing is sent. The refusal
    is the honest answer, not a gap: an undefined value poked 'to see' is
    exactly what this instrument answers with a reboot."""
    refused = probe.plan_for(77, MATRIX)
    assert not refused.testable
    assert "vocabulary" in refused.refusal


def test_an_Opt_whose_paired_type_is_unreported_is_refused():
    missing = {k: v for k, v in MATRIX.items() if k != 75}
    assert not probe.plan_for(80, missing).testable


def test_an_Opt_value_outside_the_paired_span_is_refused():
    assert not probe.plan_for(80, {**MATRIX, 80: 4}).testable


def test_an_id_outside_the_24_and_an_unreported_id_both_refuse():
    assert not probe.plan_for(40, MATRIX).testable
    assert not probe.plan_for(82, {}).testable


# ── The allow-list ───────────────────────────────────────────────────────────

def test_configToMidi_and_a_recall_pass_and_task_8_is_refused():
    probe.refuse_unless_config_safe(haken.task(haken.Task.CONFIG_TO_MIDI),
                                    writing=False)
    probe.refuse_unless_config_safe(
        __import__("mido").Message("program_change", channel=haken.CH_CONTROL,
                                   program=7), writing=False)
    with pytest.raises(SystemExit, match="FLASH"):
        probe.refuse_unless_config_safe(
            haken.control(haken.CC.TASK, 8, channel=haken.CH_CONFIG),
            writing=True)


def test_stream_20_needs_writing_and_stream_19_is_refused_even_then():
    opener = haken.control(haken.CC.STREAM, int(haken.Stream.MAT_POKE),
                           channel=haken.CH_CONFIG)
    with pytest.raises(SystemExit, match="READ-ONLY"):
        probe.refuse_unless_config_safe(opener, writing=False)
    probe.refuse_unless_config_safe(opener, writing=True)
    formula = haken.control(haken.CC.STREAM, int(haken.Stream.FORM_POKE),
                            channel=haken.CH_CONFIG)
    with pytest.raises(SystemExit, match="FORMULA"):
        probe.refuse_unless_config_safe(formula, writing=True)


def test_an_sData_pair_must_name_one_of_the_24():
    pair = haken.s_data(82, 1)
    with pytest.raises(SystemExit):
        probe.refuse_unless_config_safe(pair, writing=False)
    probe.refuse_unless_config_safe(pair, writing=True)
    with pytest.raises(SystemExit, match="24"):
        probe.refuse_unless_config_safe(haken.s_data(40, 1), writing=True)


def test_anything_else_is_refused():
    import mido
    with pytest.raises(SystemExit):
        probe.refuse_unless_config_safe(
            mido.Message("note_on", note=60, velocity=1), writing=True)
    with pytest.raises(SystemExit):
        probe.refuse_unless_config_safe(
            haken.control(haken.CC.ROW, 3, channel=haken.CH_CONFIG),
            writing=True)


# ── The cycle ────────────────────────────────────────────────────────────────

def test_a_clean_cycle_lands_restores_and_reports_no_strays():
    link = FakeLink(MATRIX)
    cycle = probe.run_cycle(link, probe.plan_for(82, MATRIX), MATRIX)
    assert cycle.poke_landed and cycle.restore_landed
    assert link.pokes == [(82, 1), (82, 0)]
    assert cycle.stray_on_poke == {} and cycle.stray_on_restore == {}


def test_a_deaf_device_reads_as_POKE_DID_NOT_LAND_never_as_success():
    link = FakeLink(MATRIX, deaf=True)
    cycle = probe.run_cycle(link, probe.plan_for(82, MATRIX), MATRIX)
    assert not cycle.poke_landed
    assert cycle.restored == 0          # it never moved, so it reads restored


def test_the_restore_is_sent_even_when_the_readback_never_arrives():
    """The `finally` — a Ctrl-C or a dump that never lands must not leave
    the alternate value standing on a live instrument."""
    link = FakeLink(MATRIX, fail_reads=1)
    with pytest.raises(RuntimeError):
        probe.run_cycle(link, probe.plan_for(82, MATRIX), MATRIX)
    assert link.pokes == [(82, 1), (82, 0)]


def test_a_stray_move_on_another_id_is_reported_not_swallowed():
    class Drifting(FakeLink):
        def poke(self, poke_id, value):
            super().poke(poke_id, value)
            self.matrix[105] = self.matrix.get(105, 0) + 1   # the floor moves

    link = Drifting(MATRIX)
    cycle = probe.run_cycle(link, probe.plan_for(82, MATRIX), MATRIX)
    assert 105 in cycle.stray_on_poke
    assert 105 in cycle.stray_on_restore


# ── The wire form ────────────────────────────────────────────────────────────

def test_the_poke_round_trips_through_this_projects_own_decoder():
    """`ccStream 20; sData(id, value)`, and the decoder — written from a real
    capture — reads back exactly the id and value. Agreeing with it is
    agreeing with the instrument's own transmission, which is the nearest
    thing to evidence a hardware-free test can have."""
    messages = haken.poke(haken.Stream.MAT_POKE, 82, 1)
    assert [m.type for m in messages] == ["control_change", "polytouch"]
    assert all(m.channel == haken.CH_CONFIG for m in messages)
    assert decode(messages).matrix == {82: 1}


def test_parse_slot_reads_bank_colon_program():
    assert probe.parse_slot("33:58") == (33, 58)
