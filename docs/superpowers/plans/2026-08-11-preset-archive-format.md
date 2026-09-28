# Preset Archive Format Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the preset archive format described in `docs/superpowers/specs/2026-08-11-preset-archive-schema-design.md` — three hand-authored JSON Schema files, an exporter that transforms a `Preset` row into the archive shape, and a generator script that writes `presets/<bank>-<program>.json` for the whole library.

**Architecture:** `osmose/core/archive.py` holds two pure, free functions (`to_wire_dict`, `to_archive_dict`) that transform an already-loaded `Preset` row into plain JSON-native dicts — never methods on the SQLAlchemy-mapped `Preset` class, matching this project's existing `Row`/`_detach()`/`snapshot_from_dump()` pattern. `PresetDatabase` gains one new query method, `archive_candidates()`, that loads eligible rows (including the deferred `raw` column) inside one session and returns them still-attached-enough-to-read. `scripts/gen_preset_archive.py` orchestrates: query → transform → write files.

**Tech Stack:** Python 3.14, SQLAlchemy 2.x (already a dependency), stdlib `json`. No new dependencies — `jsonschema` is deliberately not added, matching `tests/test_api_schema.py`'s own stated reasoning (a correspondence check is stronger than a validator, and the schema is a document for other people's tools).

## Global Constraints

- No `jsonschema` (or any new) dependency — every test here is hand-rolled Python, matching `tests/test_api_schema.py`.
- Exporter functions are free functions in `osmose/core/archive.py`, never methods on `Preset`.
- Exporter functions return plain dicts of JSON-native types (str/int/float/bool/None/list/dict) — never JSON strings, never Python-specific types (sets, tuples-as-keys, dataclasses).
- Schema files use `"$schema": "https://json-schema.org/draft/2020-12/schema"` and an `"$id"` under `https://synthpi-osmose.invalid/`, matching `docs/api/osmose-control.schema.json`.
- `ruff check osmose/ scripts/ tests/` must stay clean after every task (`tests/test_lint.py` runs it).
- This plan does **not** touch `preset_database.json` or any of its 8 consumers — that is a separate, later plan (spec §7's "out of scope" note). Nothing here breaks or changes existing behaviour.

---

### Task 1: Base wire-truth schema

**Files:**
- Create: `docs/schemas/osmose-preset.schema.json`
- Test: `tests/test_preset_archive_schema.py` (new file — this task starts it)

**Interfaces:**
- Produces: the JSON Schema document at `docs/schemas/osmose-preset.schema.json`, `$id`
  `https://synthpi-osmose.invalid/osmose-preset.schema.json`, `$defs.cell` (used again in Task 2).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_preset_archive_schema.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_preset_archive_schema.py -v`
Expected: FAIL — `FileNotFoundError` (the schema file doesn't exist yet).

- [ ] **Step 3: Write the schema**

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://synthpi-osmose.invalid/osmose-preset.schema.json",
  "title": "Osmose preset — wire truth",
  "description": "Everything one Osmose config dump answers for, decoded. No app-local bookkeeping (bank/program address, favourite, capture timestamp) — see osmose-preset-archive.schema.json for that layer. A dump never states its own slot address, which is why bank/program are NOT here.",
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "preset_name": {"type": "string", "description": "s_Name stream, as the device sent it."},
    "control_text": {"type": "string", "description": "s_ConText — the raw preset control text before splitting into macro labels."},
    "author": {"type": "string", "description": "Parsed out of control_text. Empty string, not absent, when the preset states none."},
    "tags": {"type": "array", "items": {"type": "string"}, "description": "2-letter vendor tag codes, parsed out of control_text."},
    "macro_names": {"type": "array", "items": {"type": "string"}, "description": "Best-effort split of control_text into per-macro labels. May hold fewer than six, or none."},
    "config": {
      "type": "object",
      "description": "The 72 stream-20 CONFIG ids, raw id -> raw value. Renamed from the wire's own internal 'matrix' field name to avoid confusion with the patch matrix (see 'cells').",
      "propertyNames": {"pattern": "^[0-9]+$"},
      "additionalProperties": {"type": "integer", "minimum": 0, "maximum": 127}
    },
    "cells": {
      "type": "array",
      "description": "The patch matrix — one entry per (row, col) the device reported.",
      "items": {"$ref": "#/$defs/cell"}
    },
    "macros": {
      "type": "object",
      "description": "Macro number 1..90 -> the full 14-bit value.",
      "propertyNames": {"pattern": "^[0-9]+$"},
      "additionalProperties": {"type": "integer", "minimum": 0, "maximum": 16383}
    },
    "macro_lsb": {
      "type": "object",
      "description": "'prefix_cc,msb_cc' -> the low seven bits of that macro fraction.",
      "propertyNames": {"pattern": "^[0-9]+,[0-9]+$"},
      "additionalProperties": {"type": "integer", "minimum": 0, "maximum": 127}
    },
    "ch1_cc": {
      "type": "object",
      "description": "Channel-1 global controls, raw CC number -> raw value.",
      "propertyNames": {"pattern": "^[0-9]+$"},
      "additionalProperties": {"type": "integer", "minimum": 0, "maximum": 127}
    },
    "ch16_cc": {
      "type": "object",
      "description": "Channel-16 configuration-channel controls, raw CC number -> raw value.",
      "propertyNames": {"pattern": "^[0-9]+$"},
      "additionalProperties": {"type": "integer", "minimum": 0, "maximum": 127}
    },
    "formulas": {
      "type": "object",
      "description": "Every distinct formula this preset's cells reference that has actually been read. Selector (1..44) -> its decoded macro assignment and config. ABSENT (not an empty object) when this preset has never had its formulas scanned.",
      "propertyNames": {"pattern": "^[0-9]+$"},
      "additionalProperties": {"$ref": "#/$defs/formula"}
    },
    "firmware": {"type": "string", "description": "e.g. \"10.52\". Absent when this dump never carried identity."},
    "hardware": {"type": "string", "description": "e.g. \"Osmose\". Absent when this dump never carried identity."},
    "streams_seen": {"type": "array", "items": {"type": "integer"}, "description": "Which stream-20 sub-streams this dump opened."},
    "complete": {"type": "boolean", "description": "Whether the terminating channel-16 program change arrived."},
    "message_count": {"type": "integer", "minimum": 0, "description": "How many messages this reading was decoded from."},
    "raw": {"type": "string", "contentEncoding": "base64", "description": "The literal MIDI capture this was decoded from. Absent for presets captured before raw-capture existed."}
  },
  "required": ["preset_name", "control_text", "author", "tags", "macro_names",
               "config", "cells", "macros", "macro_lsb", "ch1_cc", "ch16_cc",
               "streams_seen", "complete", "message_count"],
  "$defs": {
    "cell": {
      "type": "object",
      "description": "One patch point — where a row meets a column in the EaganMatrix.",
      "additionalProperties": false,
      "properties": {
        "row": {"type": "integer", "minimum": 0},
        "col": {"type": "integer", "minimum": 0},
        "value": {"type": "integer", "minimum": 0, "description": "0 for no connection, 1..44 formulas A..V', 45..48 W/X/Y/Z squared, 49 fractional constant, 50..58 constants 1..9, 59/60 row squared/cubed."},
        "muted": {"type": "boolean"},
        "dec_hi": {"type": "integer", "minimum": 0, "maximum": 99, "description": "Fractional-constant tenths/hundredths, when value is the DECIMAL kind."},
        "dec_lo": {"type": "integer", "minimum": 0, "maximum": 99, "description": "Fractional-constant .00xx digits."}
      },
      "required": ["row", "col", "value", "muted", "dec_hi", "dec_lo"]
    },
    "formula": {
      "type": "object",
      "description": "One formula's decoded reading, keyed by selector in the parent object.",
      "additionalProperties": false,
      "properties": {
        "letter": {"type": "string", "description": "e.g. \"A\", \"V'\" — the palette's own naming, from patch_points.formula_list()."},
        "macros": {
          "type": "object",
          "additionalProperties": false,
          "properties": {
            "X": {"type": "integer"}, "Y": {"type": "integer"}, "Z": {"type": "integer"}
          },
          "description": "Which macro drives each axis. 0 is none, 1..6 are i..vi, 7..90 are m7..m90. Absent axis = the device didn't say."
        },
        "config": {
          "type": "object",
          "additionalProperties": false,
          "properties": {
            "operator": {"type": "integer"}, "blend": {"type": "integer"},
            "w_shape": {"type": "integer"}, "w_shape_accessory": {"type": "integer"},
            "w_height": {"type": "integer"}, "w_negative": {"type": "integer"},
            "w_multiplier": {"type": "integer"}, "x_multiplier": {"type": "integer"},
            "y_multiplier": {"type": "integer"}, "z_multiplier": {"type": "integer"},
            "w_scale": {"type": "integer"}, "w_scale_macro": {"type": "integer"},
            "blend_macro": {"type": "integer"}
          },
          "description": "Raw values, keyed by dump.FORMULA_CONFIG_IDS' own names. A key the device didn't report is absent, never defaulted to 0 — several of these ARE meaningfully 0."
        }
      },
      "required": ["letter", "macros", "config"]
    }
  }
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_preset_archive_schema.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add docs/schemas/osmose-preset.schema.json tests/test_preset_archive_schema.py
git commit -m "Add the base wire-truth preset archive schema"
```

---

### Task 2: Local-extension and library-index schemas

**Files:**
- Create: `docs/schemas/osmose-preset-archive.schema.json`
- Create: `docs/schemas/osmose-library.schema.json`
- Modify: `tests/test_preset_archive_schema.py`

**Interfaces:**
- Consumes: `docs/schemas/osmose-preset.schema.json` (Task 1), referenced via `$ref`.
- Produces: `osmose-preset-archive.schema.json`'s `$id` `https://synthpi-osmose.invalid/osmose-preset-archive.schema.json`; `osmose-library.schema.json`'s `$id` `https://synthpi-osmose.invalid/osmose-library.schema.json`.

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_preset_archive_schema.py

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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_preset_archive_schema.py -v`
Expected: FAIL — `FileNotFoundError` for both new schema files.

- [ ] **Step 3: Write the schemas**

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://synthpi-osmose.invalid/osmose-preset-archive.schema.json",
  "title": "Osmose preset — archived",
  "description": "The wire truth (osmose-preset.schema.json) plus this app's own tracked bookkeeping. This is the shape written to presets/<bank>-<program>.json.",
  "allOf": [
    {"$ref": "osmose-preset.schema.json"},
    {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "bank": {"type": "integer", "minimum": 30, "maximum": 34, "description": "A dump never states its own slot — this is what WE asked for at recall time."},
        "program": {"type": "integer", "minimum": 0, "maximum": 127},
        "favourite": {"type": "boolean", "description": "Ours, not the device's — the Osmose's own favourites live in its browser and nothing can read them."},
        "captured_at": {"type": "string", "format": "date-time", "description": "ISO-8601 UTC, when this snapshot was recorded."},
        "capture": {
          "type": "object",
          "description": "Provenance of the raw capture, when 'raw' is present.",
          "additionalProperties": false,
          "properties": {
            "format": {"type": "string"},
            "bursts": {"type": "integer", "minimum": 1}
          }
        }
      },
      "required": ["bank", "program", "favourite", "captured_at"]
    }
  ]
}
```

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://synthpi-osmose.invalid/osmose-library.schema.json",
  "title": "Osmose preset archive — index",
  "description": "A light index over presets/*.json — never embeds full preset content, only enough to find and identify each file. Written as presets/index.json alongside the per-preset files.",
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "schema_version": {"type": "string", "pattern": "^[0-9]+\\.[0-9]+\\.[0-9]+$", "description": "Semver for this archive format itself."},
    "exported_at": {"type": "string", "format": "date-time"},
    "firmware": {"type": "string", "description": "e.g. \"10.52\" — the instrument firmware this export was captured under."},
    "app_version": {"type": "string", "description": "This project's own git-describe version, e.g. \"2.18.1\"."},
    "presets": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "properties": {
          "bank": {"type": "integer"},
          "program": {"type": "integer"},
          "name": {"type": "string"},
          "file": {"type": "string", "description": "Relative filename under presets/, e.g. \"30-000.json\"."}
        },
        "required": ["bank", "program", "name", "file"]
      }
    }
  },
  "required": ["schema_version", "exported_at", "firmware", "app_version", "presets"]
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_preset_archive_schema.py -v`
Expected: PASS (8 tests)

- [ ] **Step 5: Commit**

```bash
git add docs/schemas/osmose-preset-archive.schema.json docs/schemas/osmose-library.schema.json tests/test_preset_archive_schema.py
git commit -m "Add the local-extension and library-index preset archive schemas"
```

---

### Task 3: `to_wire_dict()` — the base exporter

**Files:**
- Create: `osmose/core/archive.py`
- Test: `tests/test_archive_export.py` (new file)

**Interfaces:**
- Consumes: `osmose.store.presets.Preset` (the mapped class — for the type hint only), `osmose.core.state.dump_from_snapshot`/`parse_author`/`parse_tags`, `osmose.core.patch_points.formula_list()`.
- Produces: `to_wire_dict(row: Preset) -> dict`, matching every property in `osmose-preset.schema.json` (Task 1).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_archive_export.py
################################################################################
# test_archive_export.py — to_wire_dict/to_archive_dict against a hand-built
# fixture row. No database, no hardware — the same discipline dump.py's own
# tests use: pure functions over data.
################################################################################

import base64

import pytest

from osmose.core.archive import to_archive_dict, to_wire_dict
from osmose.store.presets import Preset

FIXTURE_SNAPSHOT = {
    "preset_name": "alenvers",
    # The REAL control-text format, not an invented one: parse_author() wants
    # a line starting "A=", parse_tags() wants a line starting "C=" with
    # underscore-separated codes, and parse_macro_labels() wants i=/ii=/.../vi=
    # tokens — see osmose/core/state.py's _ASSIGNMENT/_MACRO_KEYS.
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_archive_export.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'osmose.core.archive'`

- [ ] **Step 3: Write the minimal implementation**

```python
################################################################################
# archive.py — Preset row -> the archive schema's dicts.
#
# FREE FUNCTIONS, NEVER METHODS ON `Preset`. `Preset` is SQLAlchemy-mapped and
# only stays safely readable while its Session is open — the entire reason
# `Row`/`_detach()` exist in presets.py is that touching an expired ORM
# instance raises. A method hung on `Preset` invites exactly that failure the
# first time it's called after the row's session closed; a free function
# taking an already-loaded row as a plain argument makes the caller's
# responsibility (load everything first) visible at the call site instead of
# hidden inside a method. `Preset.raw` is additionally `deferred=True`, so
# whatever calls this must have asked for it explicitly — see
# `PresetDatabase.archive_candidates()`.
#
# BOTH FUNCTIONS RETURN PLAIN DICTS OF JSON-NATIVE TYPES, never a JSON
# string. `json.dumps(to_archive_dict(row))` needs no custom encoder because
# every value here already is str/int/float/bool/None/list/dict — that is
# the actual meaning of "standard json.dumps()-compatible", not a
# `to_json()`-style method that returns text.
################################################################################

import base64

from ..store.presets import Preset
from .patch_points import formula_list
from .state import dump_from_snapshot, parse_author, parse_macro_labels, parse_tags

# selector -> letter (e.g. 1 -> "A", 23 -> "V'"), built once from the SAME
# enumeration the picker's own swatches and the FORMULAS view use — see
# formula_list()'s own docstring for why this can never disagree with the UI.
_FORMULA_LETTERS = {entry["selector"]: entry["brief"] for entry in formula_list()}


def to_wire_dict(row: Preset) -> dict:
    """Everything one config dump answers for, in the archive schema's shape.

    Takes an already-loaded `Preset` — every column this reads (`snapshot`,
    `formulas`, `raw`) must already be populated on `row`, which
    `PresetDatabase.archive_candidates()` guarantees.
    """
    dump = dump_from_snapshot(row.snapshot or {})

    out = {
        "preset_name": dump.preset_name,
        "control_text": dump.control_text,
        "author": parse_author(dump.control_text),
        "tags": parse_tags(dump.control_text),
        "macro_names": [label for _, label in sorted(
            parse_macro_labels(dump.control_text).items())],
        "config": {str(k): v for k, v in dump.matrix.items()},
        "cells": [
            {"row": r, "col": c, "value": cell.value, "muted": cell.muted,
             "dec_hi": cell.dec_hi, "dec_lo": cell.dec_lo}
            for (r, c), cell in sorted(dump.cells.items())
        ],
        "macros": {str(k): v for k, v in dump.macros.items()},
        "macro_lsb": {f"{prefix},{msb}": v for (prefix, msb), v in dump.macro_lsb.items()},
        "ch1_cc": {str(k): v for k, v in dump.ch1_cc.items()},
        "ch16_cc": {str(k): v for k, v in dump.ch16_cc.items()},
        "streams_seen": sorted(dump.streams_seen),
        "complete": bool(dump.complete),
        "message_count": dump.message_count,
    }

    if row.formulas:
        out["formulas"] = {
            selector: {
                "letter": _FORMULA_LETTERS.get(int(selector), ""),
                "macros": block.get("macros", {}),
                "config": block.get("config", {}),
            }
            for selector, block in row.formulas.items()
        }

    if dump.firmware_text:
        out["firmware"] = dump.firmware_text
    if dump.hardware_name:
        out["hardware"] = dump.hardware_name
    if row.raw:
        out["raw"] = base64.b64encode(row.raw).decode("ascii")

    return out


def to_archive_dict(row: Preset) -> dict:
    """`to_wire_dict(row)` plus this app's own tracked bookkeeping."""
    out = to_wire_dict(row)
    out["bank"] = row.bank
    out["program"] = row.program
    out["favourite"] = bool(row.favourite)
    out["captured_at"] = row.snapshot_at or ""
    if row.raw_meta:
        out["capture"] = {"format": row.raw_meta.get("format", ""),
                          "bursts": row.raw_meta.get("bursts", 1)}
    return out
```

- [ ] **Step 4: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_archive_export.py -v`
Expected: PASS (8 tests)

- [ ] **Step 5: Commit**

```bash
git add osmose/core/archive.py tests/test_archive_export.py
git commit -m "Add to_wire_dict/to_archive_dict — the preset archive exporter"
```

---

### Task 4: `to_archive_dict()` field tests

**Files:**
- Modify: `tests/test_archive_export.py`

**Interfaces:**
- Consumes: `to_archive_dict` (Task 3 — already implemented; this task only adds the tests Task 3's implementation should already satisfy, closing the loop).

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_archive_export.py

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
```

- [ ] **Step 2: Run the new tests**

This task is unusual: Task 3's `to_archive_dict` was already written to satisfy exactly
this coverage, so — unlike every other task in this plan — the expected outcome
here is a straight PASS, not a fail-then-implement cycle. Run it and read the
result rather than assuming either outcome:

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_archive_export.py -v`
Expected: PASS (13 tests total). If `test_to_archive_dict_never_exposes_the_internal_row_id`
or any other new test fails, that is a real gap in Task 3's implementation — proceed to Step 3.

- [ ] **Step 3: (only if Step 2 found a failure) fix the implementation**

Adjust `to_archive_dict` in `osmose/core/archive.py` so it builds its return dict explicitly (`{"bank": ..., "program": ..., ...} | to_wire_dict(row)` reordered so explicit local keys always win) rather than ever copying from `row.__dict__`, which is what would leak `id`. Skip this step entirely if Step 2 already passed.

- [ ] **Step 4: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_archive_export.py -v`
Expected: PASS (13 tests total)

- [ ] **Step 5: Commit**

```bash
git add tests/test_archive_export.py osmose/core/archive.py
git commit -m "Close out to_archive_dict field coverage"
```

---

### Task 5: `PresetDatabase.archive_candidates()`

**Files:**
- Modify: `osmose/store/presets.py`
- Test: `tests/test_archive_export.py`

**Interfaces:**
- Consumes: `osmose.store.presets.PresetDatabase`, `Preset`, existing `self._session()`.
- Produces: `PresetDatabase.archive_candidates(self) -> list[Preset]` — every row with `bank`/`program`/`snapshot` all not-null, `raw` loaded, ordered by `(bank, program)`.

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_archive_export.py

from osmose.store.presets import Observation, PresetDatabase, RawCapture, Source

# Observation's real fields (osmose/store/presets.py): source, name, slot,
# author="", tags=(), macros=(), slider_macro=None, favourite=None,
# snapshot=None, raw: RawCapture | None = None, formulas=None. There is no
# Source.DUMP — SCAN is the "device's fresh, complete account" case that
# fits a hand-built full snapshot. `raw` takes a RawCapture (data/messages/
# streams/bursts), never plain bytes — Preset.raw_meta is derived from it
# internally by record(), not passed directly.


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_archive_export.py -v`
Expected: FAIL — `AttributeError: 'PresetDatabase' object has no attribute 'archive_candidates'`

- [ ] **Step 3: Write the minimal implementation**

**`Preset.raw` is stored COMPRESSED — a gap in this plan caught during
implementation, not something to trust the snippet below blindly.**
`record()`'s `_store_raw` writes `row.raw = pack_raw(capture.data)` — a
version byte plus zlib — and every existing reader of this column
(`raw_for()`, elsewhere in this same file) unpacks it with `unpack_raw()`
before handing it back. `undefer(Preset.raw)` alone returns the compressed
blob, not the device bytes `to_wire_dict()` (Task 3) expects to base64
straight into the archive. Unpack before returning, using this file's own
existing `unpack_raw()` — no new import, matches `raw_for()`'s established
convention:

Add to `osmose/store/presets.py`, near `ordered()`:

```python
    def archive_candidates(self) -> list[Preset]:
        """Every placed preset with a substantive snapshot — bank, program and
        snapshot all not-null — with `raw` loaded and UNPACKED, ready for
        `osmose.core.archive.to_archive_dict()`.

        Returns live `Preset` instances with every column that function reads
        already populated (via `undefer(Preset.raw)` below plus the plain
        eager columns), so they stay safely readable after this method's own
        session closes — nothing `to_archive_dict` touches is a relationship
        needing a fresh query, only already-loaded scalar/JSON columns.

        `raw` is unpacked here rather than left for the caller: `record()`
        stores it through `pack_raw()` (a version byte plus zlib), and
        `to_wire_dict()` base64-encodes whatever it's handed expecting the
        real device bytes — the same unpacking `raw_for()` already does for
        every other external read of this column.
        """
        with self._session() as session:
            rows = session.execute(
                select(Preset)
                .options(undefer(Preset.raw))
                .where(Preset.bank.is_not(None), Preset.program.is_not(None),
                       Preset.snapshot.is_not(None))
                .order_by(Preset.bank, Preset.program)
            ).scalars().all()
            for row in rows:
                row.raw = unpack_raw(row.raw)
            return list(rows)
```

And add `undefer` to the existing `from sqlalchemy.orm import (...)` import near the top of the file (alongside `DeclarativeBase, Mapped, Session, mapped_column`). `unpack_raw` is already defined in this same module — no new import needed for it.

- [ ] **Step 4: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_archive_export.py -v`
Expected: PASS (16 tests total)

- [ ] **Step 5: Commit**

```bash
git add osmose/store/presets.py tests/test_archive_export.py
git commit -m "Add PresetDatabase.archive_candidates()"
```

---

### Task 6: Correspondence test — schema and exporter agree

**Files:**
- Modify: `tests/test_preset_archive_schema.py`

**Interfaces:**
- Consumes: `osmose.core.archive.to_wire_dict`/`to_archive_dict` (Task 3/4), the three schema files (Task 1/2).

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_preset_archive_schema.py

from osmose.core.archive import to_archive_dict, to_wire_dict
from osmose.store.presets import Preset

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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_preset_archive_schema.py -v`
Expected: PASS or FAIL depending on whether Tasks 1-5 already left these in agreement — run it and read the output. If it fails, the mismatch is real: either the schema is missing a field the exporter emits, or the exporter emits something undeclared. Fix whichever one is actually wrong (usually the schema, since the exporter was TDD'd against real fixture assertions first) — do not loosen the test to make it pass.

- [ ] **Step 3: Fix whichever side is wrong**

(No generic code here — the fix is specific to whatever the test run in Step 2 actually reports. Common cases from this plan's own construction: none expected, since Task 1's schema and Task 3's exporter were both written from the same field list in the design spec — but this step exists because a correspondence test's entire job is to catch exactly this kind of drift, and it must actually run to prove it, not be assumed clean.)

- [ ] **Step 4: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_preset_archive_schema.py -v`
Expected: PASS (12 tests total)

- [ ] **Step 5: Commit**

```bash
git add tests/test_preset_archive_schema.py
git commit -m "Add the schema/exporter correspondence test"
```

---

### Task 7: `gen_preset_archive.py report` mode

**Files:**
- Create: `scripts/gen_preset_archive.py`
- Test: `tests/test_gen_preset_archive.py` (new file)

**Interfaces:**
- Consumes: `osmose.store.presets.PresetDatabase.archive_candidates()` (Task 5), `osmose.core.archive.to_archive_dict` (Task 3).
- Produces: a `report(db: PresetDatabase) -> str` function the CLI's `report` subcommand prints, plus the script's `main()`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_gen_preset_archive.py
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "claude"))

from gen_preset_archive import report  # noqa: E402
from osmose.store.presets import Observation, PresetDatabase, Source  # noqa: E402

def _snapshot(name: str) -> dict:
    """A fresh snapshot dict per preset, `preset_name` matching `name`.

    NOT a single shared constant: `to_archive_dict`'s `preset_name` field is
    wire truth read off `Preset.snapshot` (see osmose/core/archive.py), never
    the `Preset.name` DB column an `Observation`'s own `name` argument sets —
    those are two different fields. A single shared snapshot object with a
    hardcoded `preset_name` would give every row in this fixture the SAME
    archived `preset_name` regardless of which slot it's in, which is exactly
    the bug this factory exists to avoid.
    """
    return {
        "preset_name": name, "control_text": "", "matrix": {}, "formula": {},
        "formulas": {}, "cells": {}, "ch1_cc": {}, "ch16_cc": {}, "macro_lsb": {},
        "macros": {}, "streams": [], "complete": True, "messages": 500,
    }


@pytest.fixture
def tmp_db(tmp_path):
    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'report.db'}")
    db.record(Observation(Source.SCAN, "one", (30, 0), snapshot=_snapshot("one")))
    db.record(Observation(Source.SCAN, "two", (30, 1), snapshot=_snapshot("two")))
    db.record(Observation(Source.SCAN, None, (30, 2)))  # empty slot
    return db


def test_report_counts_eligible_presets(tmp_db):
    text = report(tmp_db)
    assert "2 preset" in text


def test_report_does_not_write_anything(tmp_db, tmp_path):
    report(tmp_db)
    assert not (tmp_path / "presets").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_gen_preset_archive.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'gen_preset_archive'`

- [ ] **Step 3: Write the minimal implementation**

```python
#!/usr/bin/env python3
"""Write docs/schemas-conformant per-preset archive files from the real
preset library.

    python3 scripts/gen_preset_archive.py report              # NO WRITE
    python3 scripts/gen_preset_archive.py export               # writes presets/
    python3 scripts/gen_preset_archive.py export --bank 34 --program 60
    python3 scripts/gen_preset_archive.py export --check       # is presets/ current?

See docs/superpowers/specs/2026-08-11-preset-archive-schema-design.md for
the design this implements.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from osmose.store.presets import PresetDatabase  # noqa: E402

PRESETS_DIR = ROOT / "presets"


def report(db: PresetDatabase) -> str:
    """A read-only summary — how many presets would be exported, and what's
    missing. Writes nothing."""
    candidates = db.archive_candidates()
    with_formulas = sum(1 for row in candidates if row.formulas)
    with_raw = sum(1 for row in candidates if row.raw)
    lines = [
        f"database: {db.url}",
        f"{len(candidates)} preset(s) archive-eligible (placed, substantive snapshot)",
        f"  {with_formulas} carry decoded formula data",
        f"  {with_raw} carry the raw MIDI capture",
    ]
    return "\n".join(lines)


def cmd_report(args) -> int:
    db = PresetDatabase.load()
    if not db.trustworthy:
        print(f"could not open {db.url}", file=sys.stderr)
        return 2
    print(report(db))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    reporter = sub.add_parser("report", help="NO WRITE — counts and coverage")
    reporter.set_defaults(func=cmd_report)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_gen_preset_archive.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add scripts/gen_preset_archive.py tests/test_gen_preset_archive.py
git commit -m "Add gen_preset_archive.py report mode"
```

---

### Task 8: `gen_preset_archive.py export` mode

**Files:**
- Modify: `scripts/gen_preset_archive.py`
- Modify: `tests/test_gen_preset_archive.py`

**Interfaces:**
- Produces: `export_to(db: PresetDatabase, out_dir: Path, *, bank: int | None = None, program: int | None = None) -> list[Path]` — writes `<out_dir>/<bank>-<program>.json` per eligible preset (or just the one named by `bank`/`program` if both given) plus `<out_dir>/index.json`, returns the paths written.

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_gen_preset_archive.py
import json

from gen_preset_archive import export_to


def test_export_writes_one_file_per_eligible_preset(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    written = export_to(tmp_db, out_dir)

    assert (out_dir / "30-000.json").exists()
    assert (out_dir / "30-001.json").exists()
    assert not (out_dir / "30-002.json").exists()  # the empty slot
    assert len(written) == 3  # 2 preset files + index.json


def test_export_file_contents_validate_against_the_exporter(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)

    data = json.loads((out_dir / "30-000.json").read_text())
    assert data["preset_name"] == "one"
    assert data["bank"] == 30
    assert data["program"] == 0


def test_export_writes_index_with_light_references(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)

    index = json.loads((out_dir / "index.json").read_text())
    files = {entry["file"] for entry in index["presets"]}
    assert files == {"30-000.json", "30-001.json"}
    assert "config" not in index["presets"][0]


def test_export_bank_program_filters_to_one_preset(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    written = export_to(tmp_db, out_dir, bank=30, program=1)

    assert (out_dir / "30-001.json").exists()
    assert not (out_dir / "30-000.json").exists()
    assert len(written) == 2  # the one preset + index.json
```

- [ ] **Step 2: Run test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_gen_preset_archive.py -v`
Expected: FAIL — `ImportError: cannot import name 'export_to'`

- [ ] **Step 3: Write the minimal implementation**

Add to `scripts/gen_preset_archive.py`:

```python
import json
from datetime import UTC, datetime

from osmose.core.archive import to_archive_dict  # noqa: E402
from osmose.version import version as app_version  # noqa: E402  — osmose/version.py's
                                                     # own public function; NOT
                                                     # `describe` (checked directly,
                                                     # osmose/version.py has no such name)


def export_to(db: PresetDatabase, out_dir: Path, *,
              bank: int | None = None, program: int | None = None) -> list[Path]:
    """Write one archive file per eligible preset, plus index.json. Returns
    every path written."""
    out_dir.mkdir(parents=True, exist_ok=True)
    candidates = db.archive_candidates()
    if bank is not None:
        candidates = [row for row in candidates if row.bank == bank]
    if program is not None:
        candidates = [row for row in candidates if row.program == program]

    written: list[Path] = []
    index_entries = []
    firmware = ""
    for row in candidates:
        filename = f"{row.bank:02d}-{row.program:03d}.json"
        path = out_dir / filename
        archived = to_archive_dict(row)
        path.write_text(json.dumps(archived, indent=1))
        written.append(path)
        index_entries.append({"bank": row.bank, "program": row.program,
                              "name": row.name or "", "file": filename})
        # `firmware` is a DERIVED field (Dump.firmware_text, off ch16_cc's
        # VERS_HI/VERS_LO pair) — never a literal key in Preset.snapshot, so
        # reading `row.snapshot.get("firmware", "")` directly would silently
        # return "" forever. Reuse to_archive_dict's already-correct value —
        # one decode path, not a second wrong one.
        if not firmware and archived.get("firmware"):
            firmware = archived["firmware"]

    index = {
        "schema_version": "1.0.0",
        "exported_at": datetime.now(UTC).isoformat(),
        "firmware": firmware,
        "app_version": app_version(),
        "presets": index_entries,
    }
    index_path = out_dir / "index.json"
    index_path.write_text(json.dumps(index, indent=1))
    written.append(index_path)
    return written


def cmd_export(args) -> int:
    db = PresetDatabase.load()
    if not db.trustworthy:
        print(f"could not open {db.url}", file=sys.stderr)
        return 2
    out_dir = Path(args.out) if args.out else PRESETS_DIR
    written = export_to(db, out_dir, bank=args.bank, program=args.program)
    print(f"wrote {len(written)} file(s) to {out_dir}")
    return 0
```

Wire `cmd_export` into `main()`'s subparsers — `--bank`/`--program` (both `type=int`, both optional) and `--out` (defaults to `PRESETS_DIR` when unset, per the spec's §9 CLI usage):

```python
    exporter = sub.add_parser("export", help="write presets/<bank>-<program>.json")
    exporter.add_argument("--bank", type=int)
    exporter.add_argument("--program", type=int)
    exporter.add_argument("--out", help=f"defaults to {PRESETS_DIR}")
    exporter.set_defaults(func=cmd_export)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_gen_preset_archive.py -v`
Expected: PASS (6 tests total)

- [ ] **Step 5: Commit**

```bash
git add scripts/gen_preset_archive.py tests/test_gen_preset_archive.py
git commit -m "Add gen_preset_archive.py export mode"
```

---

### Task 9: `gen_preset_archive.py export --check`

**Files:**
- Modify: `scripts/gen_preset_archive.py`
- Modify: `tests/test_gen_preset_archive.py`

**Interfaces:**
- Produces: `is_current(db: PresetDatabase, out_dir: Path) -> bool` — regenerates the archive in memory and diffs it against what's on disk, without writing.

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_gen_preset_archive.py
from gen_preset_archive import is_current


def test_is_current_true_right_after_export(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)

    assert is_current(tmp_db, out_dir) is True


def test_is_current_false_when_a_file_is_stale(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)
    (out_dir / "30-000.json").write_text('{"preset_name": "stale"}')

    assert is_current(tmp_db, out_dir) is False


def test_is_current_false_when_a_file_is_missing(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)
    (out_dir / "30-001.json").unlink()

    assert is_current(tmp_db, out_dir) is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_gen_preset_archive.py -v`
Expected: FAIL — `ImportError: cannot import name 'is_current'`

- [ ] **Step 3: Write the minimal implementation**

```python
def is_current(db: PresetDatabase, out_dir: Path) -> bool:
    """Does presets/ already match what export_to() would write right now?
    Compares preset content only — index.json's exported_at timestamp is
    expected to differ on every run, so it is not part of this check."""
    for row in db.archive_candidates():
        path = out_dir / f"{row.bank:02d}-{row.program:03d}.json"
        if not path.exists():
            return False
        try:
            on_disk = json.loads(path.read_text())
        except json.JSONDecodeError:
            return False
        if on_disk != to_archive_dict(row):
            return False
    return True
```

Wire `--check` into the `export` subparser:

```python
    exporter.add_argument("--check", action="store_true",
                          help="NO WRITE — is presets/ current against the database?")
```

And in `cmd_export`, check `args.check` first:

```python
def cmd_export(args) -> int:
    db = PresetDatabase.load()
    if not db.trustworthy:
        print(f"could not open {db.url}", file=sys.stderr)
        return 2
    out_dir = Path(args.out) if args.out else PRESETS_DIR
    if args.check:
        current = is_current(db, out_dir)
        print("current" if current else "STALE — run without --check to regenerate")
        return 0 if current else 1
    written = export_to(db, out_dir, bank=args.bank, program=args.program)
    print(f"wrote {len(written)} file(s) to {out_dir}")
    return 0
```

- [ ] **Step 4: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_gen_preset_archive.py -v`
Expected: PASS (9 tests total)

- [ ] **Step 5: Run the full new-file test suite, and lint**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_preset_archive_schema.py tests/test_archive_export.py tests/test_gen_preset_archive.py -v`
Expected: PASS, all tests (29 total across the three new files)

Run: `ruff check osmose/ scripts/ tests/`
Expected: clean. Fix anything it flags before committing.

- [ ] **Step 6: Commit**

```bash
git add scripts/gen_preset_archive.py tests/test_gen_preset_archive.py
git commit -m "Add gen_preset_archive.py export --check"
```

---

## What this plan does not do

Retiring `preset_database.json` — rewriting `PresetDatabase.import_json`/`export_json`
for the per-file directory, migrating the 8 consumers in the design spec's §7 table,
and moving `test_library.py`'s dedup/addressless tests to a synthetic fixture — is a
separate, later plan. This plan's own `PRESETS_DIR = ROOT / "presets"` writes
alongside `preset_database.json`, not instead of it; nothing existing changes
behaviour until that follow-on plan runs.

Also not automated here: actually running `gen_preset_archive.py export` against
the real ~610-preset library and `git add presets/`. Every test above uses a tiny
hand-built `tmp_db`, never the real database — generating and committing several
hundred real preset files (with full snapshots and raw MIDI) is a deliberate,
separate action for whoever runs this plan to take afterward, not a step folded
into a task's own commit.
