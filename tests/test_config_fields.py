################################################################################
# test_config_fields.py — the CONFIG editor's field table, and THE GATE.
#
# `test_formula_editor.py`'s traceability discipline, applied to the 24
# stream-20 ids of OSCILLATORS & FILTERS and ROWS, SHAPES & TIME:
#
#   the COVERAGE   the 24 are read off `matrix_view.GROUPS`' own captions —
#                  the editor, the CONFIG band and `probe_config_params.py`
#                  all derive the same set, cross-checked here so none of
#                  the three can drift.
#   the VOCABULARY every choice label traces to a source: the GENERATED
#                  header table for Typ/SgTyp/RowTyp, the band's own no/yes
#                  for the flags, and a hand transcription of
#                  HakenMidi.h:1374-1385 for the paired Opt variants —
#                  pinned verbatim, so an invented name cannot arrive
#                  quietly.
#   the OPT rows   `idOscFilOpt`'s vocabulary depends on the paired Typ
#                  beside it. A filter pairs it as the 0..3 cascade COUNT,
#                  a named variant type as a CHOICE, and the seven types
#                  the header gives no option vocabulary OMIT the row —
#                  never a guessed field.
#   THE GATE       `CONFIG_WRITES_VERIFIED` flipped True 2026-08-09 on a
#                  cited real-hardware run (design doc §2.1), and this file
#                  pins its PROVENANCE. See
#                  `test_THE_GATE_OPENED_ON_A_CITED_REAL_RUN`'s own
#                  docstring for what a further change must cite.
################################################################################

import importlib.util
import json
import sys
from pathlib import Path

import mido
import pytest

from osmose.core import config_fields, matrix_view
from osmose.wire import matrix_names
from osmose.wire.dump import decode

FIXTURE = (Path(__file__).parent / "fixtures"
           / "config-dump-alpha.json")


@pytest.fixture(scope="module")
def real_matrix():
    raw = json.loads(FIXTURE.read_text())
    return decode([mido.Message.from_bytes(b) for b in raw]).matrix


#: A synthetic block exercising every Opt context at once: oscillator 1 is
#: OSCn (Opt row omitted), 2 is OSCj (a four-variant choice), 3 is LPladder
#: (two variants), 4 is LP (the 0..3 cascade count), 5 is OSCpwm (two).
MATRIX = {72: 0, 73: 2, 74: 19, 75: 5, 76: 18,
          77: 0, 78: 1, 79: 0, 80: 3, 81: 1,
          82: 0, 83: 1, 84: 0, 85: 0, 86: 0,
          100: 1, 101: 0, 102: 3, 103: 0, 104: 0,
          105: 2, 106: 0, 107: 2, 108: 1}


def by_id(entries):
    return {entry["pokeId"]: entry for entry in entries}


# ── THE GATE ─────────────────────────────────────────────────────────────────

def test_THE_GATE_OPENED_ON_A_CITED_REAL_RUN():
    """`CONFIG_WRITES_VERIFIED` flipped True 2026-08-09, on the strength of
    `scripts/probe_config_params.py`'s full ladder (`undo`, `test`,
    `sweep`) run clean against the real Osmose — the transcript is
    docs/superpowers/specs/archive/2026-08-09-config-param-editor-design.md §2.1.
    This test is the suite's own pin on that provenance, renamed from
    `test_THE_GATE_IS_SHUT` rather than deleted: the ONLY legitimate commit
    that touches this assertion EITHER direction is one that also cites a
    fresh, real run. A commit that flips it — back to False or to a
    different value — for any other reason is the exact failure this gate
    exists to prevent."""
    assert config_fields.CONFIG_WRITES_VERIFIED is True


# ── The coverage ─────────────────────────────────────────────────────────────

def test_the_24_ids_are_exactly_the_two_CONFIG_groups():
    assert sorted(config_fields.EDITABLE_CONFIG_IDS) == (
        list(range(72, 87)) + list(range(100, 109)))
    grouped = [ids for caption, ids in matrix_view.GROUPS
               if caption in config_fields.EDITOR_GROUPS]
    assert config_fields.EDITOR_IDS == tuple(
        i for ids in grouped for i in ids)


def test_the_probe_and_the_editor_agree_about_everything_shared():
    """`probe_config_params.py` derives its own 24 and its own Opt spans —
    the probe shipped first and stands alone, so the two tables exist twice,
    and THIS is the check that keeps them one fact. A drift here means one
    of the two is no longer describing the header."""
    probe_path = (Path(__file__).resolve().parents[1]
                  / "scripts" / "probe_config_params.py")
    spec = importlib.util.spec_from_file_location("probe_config_params_x",
                                                  probe_path)
    probe = importlib.util.module_from_spec(spec)
    sys.modules["probe_config_params_x"] = probe
    spec.loader.exec_module(probe)

    assert probe.PROBE_IDS == config_fields.EDITABLE_CONFIG_IDS
    assert probe.FLAG_IDS == config_fields.FLAG_IDS
    assert probe.OPT_TO_TYP == config_fields.OPT_TO_TYP
    spans = {typ: 4 for typ in config_fields.OPT_CASCADE_TYPES}
    spans.update({typ: len(vocab) for typ, vocab
                  in config_fields.OSC_FIL_OPT_CHOICES.items()})
    assert probe.OPT_SPAN_BY_TYP == spans


def test_the_order_is_the_bands_own_reading_order():
    """Per-oscillator triples (Typ, Opt, Ex) — the editor lists fields in
    the order the read-only band draws them."""
    assert config_fields.EDITOR_IDS[:6] == (72, 77, 82, 73, 78, 83)


# ── The vocabulary, traced to its sources ────────────────────────────────────

def test_choice_vocabularies_cover_the_GENERATED_headers_VALUES_in_ENGLISH():
    """Typ/SgTyp/RowTyp offer exactly `matrix_names.MATRIX_VALUES`' own
    VALUES — no invented ones, no dropped ones — with `matrix_view.
    reading()`'s englishified LABEL for each, 2026-08-10, so this editor
    and the read-only CONFIG band show the identical word."""
    entries = by_id(config_fields.config_fields(MATRIX))
    for poke_id in (72, 73, 74, 75, 76, 100, 101, 102, 103, 104, 106, 107):
        block = matrix_names.MATRIX_VALUES[poke_id]
        assert entries[poke_id]["choices"] == [
            {"value": v, "label": matrix_view.reading(poke_id, v)}
            for v in sorted(block)]
        # And the label is genuinely ENGLISH, not the raw code still —
        # every value here has a real word in `matrix_view._ENGLISH_BY_ID`.
        for choice in entries[poke_id]["choices"]:
            assert choice["label"] != matrix_names.MATRIX_VALUES[poke_id][
                choice["value"]], (
                f"id {poke_id} value {choice['value']} still reads as the "
                f"raw generated code, not an englishified word")


def test_the_flags_offer_no_yes_in_the_bands_own_words():
    entries = by_id(config_fields.config_fields(MATRIX))
    for poke_id in sorted(config_fields.FLAG_IDS):
        assert entries[poke_id]["choices"] == [
            {"value": 0, "label": "no"}, {"value": 1, "label": "yes"}]
    assert entries[108]["reading"] == "yes"
    assert entries[108]["reading"] == matrix_view.reading(108, 1)


def test_the_opt_variant_table_is_the_editors_own_menu_words_verbatim():
    """`ref/Haken Editor 1052/HE/Data/components/HE Matrix TypPolesEx.
    maxpat`, transcribed 2026-08-10 — this test IS the transcription, so an
    edit to the table has to disagree with the source on purpose and in
    two places."""
    assert config_fields.OSC_FIL_OPT_CHOICES == {
        18: {0: "Linear", 1: "Exponential (dsp intensive)"},
        3:  {0: "Sum of 7", 1: "Ramp Up (0..1)",
             2: "Ramp Down (1..0)", 3: "Triangle (0..1..0)"},
        2:  {0: "Sharp (not bandlimited)", 1: "Smooth",
             2: "Hann", 3: "None"},
        19: {0: "Transistor", 1: "Diode"},
    }
    assert config_fields.OPT_CASCADE_TYPES == frozenset(range(5, 14))


def test_idTimeSel_is_a_count_bounded_by_the_wire_and_reads_the_digit():
    """The header gives "50 ms * 2^n" and no ceiling — 0..127 is the sData
    bound, not a musical range, and the reading stays the honest digit."""
    entry = by_id(config_fields.config_fields(MATRIX))[config_fields.TIME_SEL]
    assert entry["kind"] == "count"
    assert (entry["lo"], entry["hi"]) == (0, 127)
    assert entry["reading"] == "2"


# ── The Opt rows, per context ────────────────────────────────────────────────

def test_an_opt_under_a_filter_is_the_cascade_count_0_to_3():
    entry = by_id(config_fields.config_fields(MATRIX))[80]   # Typ4 = LP
    assert entry["kind"] == "count"
    assert (entry["lo"], entry["hi"]) == (0, 3)
    assert entry["reading"] == "3"


def test_an_opt_under_a_named_variant_type_is_a_choice_with_its_own_words():
    entries = by_id(config_fields.config_fields(MATRIX))
    assert [c["label"] for c in entries[81]["choices"]] == \
        ["Linear", "Exponential (dsp intensive)"]
    assert entries[81]["reading"] == "Exponential (dsp intensive)"  # Typ5 = OSCpwm
    assert entries[78]["reading"] == "Smooth"                # Typ2 = OSCj
    assert entries[79]["reading"] == "Transistor"            # Typ3 = LPladder


def test_an_opt_whose_type_names_no_vocabulary_is_OMITTED():
    """OSCn's Opt — the header says nothing, so the editor offers nothing:
    an editable field with undefined values would invite writing them."""
    assert 77 not in by_id(config_fields.config_fields(MATRIX))


def test_an_opt_whose_paired_type_is_unreported_is_omitted_too():
    partial = {k: v for k, v in MATRIX.items() if k != 75}
    assert 80 not in by_id(config_fields.config_fields(partial))


# ── The block's own honesty ──────────────────────────────────────────────────

def test_an_unreported_id_is_listed_known_False_with_no_reading():
    partial = {k: v for k, v in MATRIX.items() if k != 82}
    entry = by_id(config_fields.config_fields(partial))[82]
    assert entry["known"] is False
    assert entry["value"] == -1
    assert entry["reading"] == ""


def test_readings_agree_with_the_CONFIG_bands_own_wording():
    """Everywhere both can speak — every row but the Opt variants, whose
    paired vocabulary the band's flat tables cannot reach — the editor's
    reading is character-identical to `matrix_view.reading`'s, so the two
    views of one block cannot disagree on screen."""
    entries = by_id(config_fields.config_fields(MATRIX))
    for poke_id, entry in entries.items():
        if poke_id in config_fields.OPT_TO_TYP:
            continue
        assert entry["reading"] == matrix_view.reading(poke_id,
                                                       MATRIX[poke_id])


def test_a_value_the_header_does_not_name_still_reads_as_its_digit():
    odd = {**MATRIX, 100: 9}                 # SgTyp vocabulary is 0..3
    entry = by_id(config_fields.config_fields(odd))[100]
    assert entry["known"] is True
    assert entry["reading"] == "9"


# ── Against the real capture ─────────────────────────────────────────────────

def test_the_committed_capture_yields_21_rows_all_known(real_matrix):
    """fixture alpha: oscillators 1..3 are OSCn, so three Opt rows are
    omitted; everything else is present and readable. 21 = 24 - 3."""
    entries = config_fields.config_fields(real_matrix)
    assert len(entries) == 21
    assert all(entry["known"] for entry in entries)
    ids = {entry["pokeId"] for entry in entries}
    assert {77, 78, 79}.isdisjoint(ids)
    opt4 = by_id(entries)[80]                # Typ4 = LP -> cascade count
    assert opt4["kind"] == "count" and opt4["reading"] == "3"
