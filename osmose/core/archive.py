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
from .state import (
    dump_from_snapshot,
    parse_author,
    parse_macro_labels,
    parse_tags,
)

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

    # Extract macro labels in order (1-6: i, ii, iii, iv, v, vi)
    macro_names = [label for _, label in sorted(
        parse_macro_labels(dump.control_text).items())]

    out = {
        "preset_name": dump.preset_name,
        "control_text": dump.control_text,
        "author": parse_author(dump.control_text),
        "tags": parse_tags(dump.control_text),
        "macro_names": macro_names,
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
    # Omitted, never "", when snapshot_at is falsy — an empty string is not
    # a valid `format: date-time` and would silently violate the schema.
    # Unreachable through the normal record() flow today (snapshot and
    # snapshot_at are always set together), but a landmine for anyone
    # hand-building a row, so absence is what this codebase's own
    # "a silence must not read as a choice" discipline requires here too.
    if row.snapshot_at:
        out["captured_at"] = row.snapshot_at
    if row.raw_meta:
        out["capture"] = {"format": row.raw_meta.get("format", ""),
                          "bursts": row.raw_meta.get("bursts", 1)}
    return out
