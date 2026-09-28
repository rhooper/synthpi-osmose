################################################################################
# test_archive_export.py — to_wire_dict/to_archive_dict against a hand-built
# fixture row. No database, no hardware — the same discipline dump.py's own
# tests use: pure functions over data.
################################################################################

import base64

import pytest

from osmose.core.archive import to_archive_dict, to_wire_dict
from osmose.store.presets import (
    Observation,
    Preset,
    PresetDatabase,
    RawCapture,
    Source,
)

# Observation's real fields (osmose/store/presets.py): source, name, slot,
# author="", tags=(), macros=(), slider_macro=None, favourite=None,
# snapshot=None, raw: RawCapture | None = None, formulas=None. There is no
# Source.DUMP — SCAN is the "device's fresh, complete account" case that
# fits a hand-built full snapshot. `raw` takes a RawCapture (data/messages/
# streams/bursts), never plain bytes — Preset.raw_meta is derived from it
# internally by record(), not passed directly.

FIXTURE_SNAPSHOT = {
    "preset_name": "alenvers",
    "control_text": "i=lead1 ii=lead2 iii=lead3 iv=lead4 v=lead5 vi=lead6\nA=rose\nC=KY_LF",
    "matrix": {"1": 5, "2": 3},
    "formula": {},
    "formulas": {
        "1": {"38": 2, "39": 0, "27": 7, "28": 0, "29": 0},
    },
    "cells": {
        "13,28": [1, 0, 0, 0],
        "13,29": [0, 1, 5, 25],
    },
    "ch1_cc": {"18": 100, "20": 64},
    "ch16_cc": {"104": 24, "115": 10, "116": 52},
    "macro_lsb": {"86,12": 5},
    "macros": {"1": 8192, "7": 100},
    "streams": [0, 1, 5, 6, 12, 14, 15, 20],
    "complete": True,
    "messages": 620,
}


@pytest.fixture
def fixture_row():
    return Preset(bank=30, program=7, name="alenvers", author="",
                  tags=[], macros=[], slider_macro=None, favourite=False,
                  snapshot=FIXTURE_SNAPSHOT, snapshot_at="2026-08-11T12:00:00Z",
                  raw=b"\xf0\x00\xf7", raw_meta={"format": "mido", "bursts": 1},
                  formulas={"1": {"macros": {"X": 7, "Y": 0, "Z": 0},
                                  "config": {"operator": 2, "blend": 0}}})


def test_to_wire_dict_carries_identity_and_text(fixture_row):
    out = to_wire_dict(fixture_row)
    assert out["preset_name"] == "alenvers"
    assert out["author"] == "rose"
    assert out["tags"] == ["KY", "LF"]
    assert out["macro_names"] == ["lead1", "lead2", "lead3", "lead4", "lead5", "lead6"]


def test_to_wire_dict_reshapes_cells_to_an_array(fixture_row):
    out = to_wire_dict(fixture_row)
    assert {"row": 13, "col": 28, "value": 1, "muted": False, "dec_hi": 0, "dec_lo": 0} in out["cells"]
    assert {"row": 13, "col": 29, "value": 0, "muted": True, "dec_hi": 5, "dec_lo": 25} in out["cells"]


def test_to_wire_dict_renames_matrix_to_config(fixture_row):
    out = to_wire_dict(fixture_row)
    assert out["config"] == {"1": 5, "2": 3}
    assert "matrix" not in out


def test_to_wire_dict_carries_macros_ch1_ch16_macro_lsb(fixture_row):
    out = to_wire_dict(fixture_row)
    assert out["macros"] == {"1": 8192, "7": 100}
    assert out["ch1_cc"] == {"18": 100, "20": 64}
    assert out["ch16_cc"] == {"104": 24, "115": 10, "116": 52}
    assert out["macro_lsb"] == {"86,12": 5}


def test_to_wire_dict_adds_the_formula_letter(fixture_row):
    out = to_wire_dict(fixture_row)
    assert out["formulas"]["1"]["letter"]  # non-empty — exact letter depends on the palette
    assert out["formulas"]["1"]["macros"] == {"X": 7, "Y": 0, "Z": 0}
    assert out["formulas"]["1"]["config"] == {"operator": 2, "blend": 0}


def test_to_wire_dict_omits_formulas_when_never_scanned():
    row = Preset(bank=30, program=8, name="no formulas yet", snapshot=FIXTURE_SNAPSHOT,
                 formulas=None)
    out = to_wire_dict(row)
    assert "formulas" not in out


def test_to_wire_dict_includes_raw_as_base64(fixture_row):
    out = to_wire_dict(fixture_row)
    assert base64.b64decode(out["raw"]) == b"\xf0\x00\xf7"


def test_to_wire_dict_omits_raw_when_never_captured():
    row = Preset(bank=30, program=9, name="predates raw capture",
                 snapshot=FIXTURE_SNAPSHOT, raw=None, formulas=None)
    out = to_wire_dict(row)
    assert "raw" not in out


def test_to_archive_dict_adds_bank_program_favourite_captured_at(fixture_row):
    out = to_archive_dict(fixture_row)
    assert out["bank"] == 30
    assert out["program"] == 7
    assert out["favourite"] is False
    assert out["captured_at"] == "2026-08-11T12:00:00Z"


def test_to_archive_dict_includes_wire_fields_too(fixture_row):
    out = to_archive_dict(fixture_row)
    assert out["preset_name"] == "alenvers"
    assert "cells" in out


def test_to_archive_dict_omits_captured_at_when_snapshot_at_is_none():
    # Finding 8: "" is not a valid `format: date-time` — omit the key
    # entirely rather than write a value that silently violates the schema.
    row = Preset(bank=30, program=11, name="no captured_at",
                 snapshot=FIXTURE_SNAPSHOT, snapshot_at=None, formulas=None)
    out = to_archive_dict(row)
    assert "captured_at" not in out


def test_to_archive_dict_never_exposes_the_internal_row_id(fixture_row):
    fixture_row.id = 12345  # what a real committed row would have
    out = to_archive_dict(fixture_row)
    assert "id" not in out


def test_to_archive_dict_carries_capture_provenance_when_present(fixture_row):
    out = to_archive_dict(fixture_row)
    assert out["capture"] == {"format": "mido", "bursts": 1}


def test_to_archive_dict_omits_capture_when_raw_meta_absent():
    row = Preset(bank=30, program=10, name="no raw_meta",
                 snapshot=FIXTURE_SNAPSHOT, raw_meta=None, formulas=None,
                 snapshot_at="2026-08-11T12:00:00Z")
    out = to_archive_dict(row)
    assert "capture" not in out


@pytest.fixture
def tmp_db(tmp_path):
    return PresetDatabase(url=f"sqlite:///{tmp_path / 'archive_candidates.db'}")


def test_archive_candidates_returns_only_placed_substantive_rows(tmp_db):
    # placed, with a snapshot — eligible
    tmp_db.record(Observation(Source.SCAN, "eligible", (30, 0),
                              snapshot=FIXTURE_SNAPSHOT))
    # placed, no snapshot at all (a known-empty slot) — NOT eligible
    tmp_db.record(Observation(Source.SCAN, None, (30, 1)))
    # unplaced (no bank/program) — NOT eligible, even with a snapshot
    tmp_db.record(Observation(Source.SCAN, "unplaced", None,
                              snapshot=FIXTURE_SNAPSHOT))

    candidates = tmp_db.archive_candidates()

    assert [(row.bank, row.program) for row in candidates] == [(30, 0)]


def test_archive_candidates_loads_raw_even_though_it_is_deferred(tmp_db):
    tmp_db.record(Observation(Source.SCAN, "with raw", (31, 5),
                              snapshot=FIXTURE_SNAPSHOT,
                              raw=RawCapture(data=b"\xf0\x00\xf7", messages=3,
                                            streams=(0, 1, 20), bursts=1)))

    [row] = tmp_db.archive_candidates()

    assert row.raw == b"\xf0\x00\xf7"  # would raise DetachedInstanceError if not undeferred


def test_archive_candidates_orders_by_bank_then_program(tmp_db):
    tmp_db.record(Observation(Source.SCAN, "b", (30, 5), snapshot=FIXTURE_SNAPSHOT))
    tmp_db.record(Observation(Source.SCAN, "a", (30, 1), snapshot=FIXTURE_SNAPSHOT))
    tmp_db.record(Observation(Source.SCAN, "c", (31, 0), snapshot=FIXTURE_SNAPSHOT))

    candidates = tmp_db.archive_candidates()

    assert [(row.bank, row.program) for row in candidates] == [(30, 1), (30, 5), (31, 0)]
