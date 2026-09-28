################################################################################
# test_preset_archive_schema.py — the archive schemas and the exporter agree.
#
# NO `jsonschema` DEPENDENCY, DELIBERATELY — see tests/test_api_schema.py's
# own header comment for the reasoning this file follows: a correspondence
# check (does the exporter's real output match what the schema declares?) is
# the stronger proof, and a generic validator would only prove the schema is
# well-formed, which an empty `{}` also manages.
################################################################################

import json
from pathlib import Path

import pytest

from osmose.core.archive import to_archive_dict, to_wire_dict
from osmose.store.presets import Preset
from osmose.wire import dump

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "docs" / "schemas"


@pytest.fixture(scope="module")
def base_schema():
    return json.loads((SCHEMAS / "osmose-preset.schema.json").read_text())


def test_base_schema_is_valid_json_and_declares_its_dialect(base_schema):
    assert base_schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert base_schema["$id"] == "https://synthpi-osmose.invalid/osmose-preset.schema.json"


def test_base_schema_declares_every_wire_truth_field():
    schema = json.loads((SCHEMAS / "osmose-preset.schema.json").read_text())
    expected = {"preset_name", "control_text", "author", "tags", "macro_names",
                "config", "cells", "macros", "macro_lsb", "ch1_cc", "ch16_cc",
                "formulas", "firmware", "hardware", "streams_seen", "complete",
                "message_count", "raw"}
    assert set(schema["properties"]) == expected


def test_base_schema_marks_only_the_absence_prone_fields_optional():
    schema = json.loads((SCHEMAS / "osmose-preset.schema.json").read_text())
    # formulas/raw/firmware/hardware are the fields §5 of the design says can
    # be legitimately ABSENT (never scanned, predates raw capture, dump never
    # stated identity). Everything else is always present, even if empty.
    optional = {"formulas", "raw", "firmware", "hardware"}
    required = set(schema["properties"]) - optional
    assert set(schema["required"]) == required


def test_base_schema_cell_def_has_row_col_value_muted_dec_hi_dec_lo():
    schema = json.loads((SCHEMAS / "osmose-preset.schema.json").read_text())
    cell = schema["$defs"]["cell"]
    assert set(cell["properties"]) == {"row", "col", "value", "muted", "dec_hi", "dec_lo"}
    assert cell["required"] == ["row", "col", "value", "muted", "dec_hi", "dec_lo"]


def test_formula_config_properties_match_FORMULA_CONFIG_IDS(base_schema):
    # Finding 6: nothing else pins these together — if FORMULA_CONFIG_IDS
    # ever gains (or loses) an id, every archived preset would otherwise
    # silently become invalid against its own schema with no test failing.
    config_props = set(base_schema["$defs"]["formula"]["properties"]["config"]["properties"])
    assert config_props == set(dump.FORMULA_CONFIG_IDS)


def test_formula_macros_properties_match_FORMULA_MACRO_AXES(base_schema):
    macro_props = set(base_schema["$defs"]["formula"]["properties"]["macros"]["properties"])
    assert macro_props == set(dump.FORMULA_MACRO_AXES)


@pytest.fixture(scope="module")
def archive_schema():
    return json.loads((SCHEMAS / "osmose-preset-archive.schema.json").read_text())


@pytest.fixture(scope="module")
def library_schema():
    return json.loads((SCHEMAS / "osmose-library.schema.json").read_text())


def test_archive_schema_composes_the_base_via_allOf_ref(archive_schema):
    refs = [entry.get("$ref") for entry in archive_schema.get("allOf", [])]
    assert "osmose-preset.schema.json" in refs


def test_archive_schema_adds_exactly_the_local_fields(archive_schema):
    local = archive_schema["properties"]
    assert set(local) == {"bank", "program", "favourite", "captured_at", "capture"}
    assert "id" not in local, "the internal SQLite row id is a database detail, not a fact about the preset"


def test_library_schema_presets_are_references_not_embedded_data(library_schema):
    ref_item = library_schema["properties"]["presets"]["items"]
    assert set(ref_item["properties"]) == {"bank", "program", "name", "file"}
    assert "config" not in ref_item["properties"], "the index must stay light — full data lives in the per-preset files"


def test_library_schema_declares_its_own_metadata_fields(library_schema):
    top = set(library_schema["properties"])
    assert top == {"schema_version", "exported_at", "firmware", "app_version", "presets"}


def test_archive_schema_composition_is_satisfiable(base_schema, archive_schema):
    """Pins the fix for the schema composition bug: allOf with additionalProperties: false makes composition unsatisfiable.

    The base schema must have no top-level additionalProperties restriction, and
    the archive schema must use unevaluatedProperties with a flat properties
    structure, not nested allOf branches.
    """
    assert "additionalProperties" not in base_schema, \
        "base_schema must not declare top-level additionalProperties: false, or allOf composition will reject all properties"
    assert archive_schema.get("unevaluatedProperties") is False, \
        "archive_schema must use unevaluatedProperties: false (not nested allOf) to allow both base and local properties"
    assert archive_schema["allOf"] == [{"$ref": "osmose-preset.schema.json"}], \
        "archive_schema allOf must contain exactly one entry: the reference to the base schema"


_FIXTURE_SNAPSHOT = {
    "preset_name": "corr check", "control_text": "", "matrix": {"1": 5},
    "formula": {}, "formulas": {}, "cells": {"0,0": [1, 0, 0, 0]},
    "ch1_cc": {"18": 1}, "ch16_cc": {"104": 24}, "macro_lsb": {},
    "macros": {"1": 100}, "streams": [0], "complete": True, "messages": 10,
}


def _fixture_row():
    return Preset(bank=30, program=0, name="corr check", snapshot=_FIXTURE_SNAPSHOT,
                  snapshot_at="2026-08-11T12:00:00Z", formulas=None, raw=None,
                  raw_meta=None, favourite=False)


def test_every_key_to_wire_dict_can_emit_is_declared_in_the_base_schema(base_schema):
    out = to_wire_dict(_fixture_row())
    assert set(out) <= set(base_schema["properties"])


def test_every_required_base_schema_field_is_always_present(base_schema):
    out = to_wire_dict(_fixture_row())
    assert set(base_schema["required"]) <= set(out)


def test_every_required_archive_schema_field_is_always_present(archive_schema):
    # Finding 7: mirrors the base-schema check above, for the archive
    # (local-extension) schema's own required fields — bank, program,
    # favourite (captured_at moved to optional, see Finding 8).
    out = to_archive_dict(_fixture_row())
    assert set(archive_schema["required"]) <= set(out)


def test_every_key_to_archive_dict_adds_is_declared_in_the_local_extension(archive_schema):
    wire_keys = set(to_wire_dict(_fixture_row()))
    archive_keys = set(to_archive_dict(_fixture_row()))
    local_only = archive_keys - wire_keys
    declared_local = set(archive_schema["properties"])
    assert local_only <= declared_local


def test_formula_letters_in_output_match_the_formula_def_shape(base_schema):
    row = _fixture_row()
    row.formulas = {"1": {"macros": {"X": 1}, "config": {"operator": 2}}}
    out = to_wire_dict(row)
    formula_def = base_schema["$defs"]["formula"]
    assert set(out["formulas"]["1"]) == set(formula_def["properties"])
