################################################################################
# preset_capture.py — read one preset capture off disk as a `Dump`.
#
# PURPOSE
#   Three different files on this machine all describe one preset, and the two
#   generators that draw a preset (gen_preset_blocks.py, gen_preset_report.py)
#   each carried a byte-identical copy of the loader for two of them. This is
#   that loader, once, plus the third shape they both silently refused.
#
# THE THREE SHAPES, and how to tell them apart
#   1. An ARCHIVE ENTRY WITH A RAW CAPTURE — `presets/<bank>-<program>.json`
#      as scripts/gen_preset_archive.py writes it once
#      scripts/update_database.py's sweep has reached that slot. A JSON
#      OBJECT carrying `"raw"`: base64 of every byte the device sent. Decoding
#      it is wire-native and complete — all 79 stream-19 ids per formula.
#      55 of the 609 entries in `presets/` are this, measured 2026-08-12.
#   2. AN ARCHIVE ENTRY WITHOUT ONE — the same JSON object, no `"raw"`. What
#      is left is the archive's own already-decoded fields, and formulas in it
#      are stored ENGLISHIFIED (`operator`/`blend`/…, macros `X`/`Y`/`Z`)
#      rather than by wire poke id, so `SEM2ID`/`MACRO2ID` below remap them
#      back. That subset is 13 fields of 79 — hence `partial`.
#      **No entry in `presets/` currently takes this path**: every one of the
#      554 without a raw capture has no `formulas` key at all, because
#      scan_formulas.py has never been run against the library (CLAUDE.md,
#      *Open and blocked*). The path is not dead code — it is the shape the
#      picture takes the day that scan runs.
#   3. A BARE LIST OF RAW MESSAGES — a JSON ARRAY of byte-arrays, which is
#      what scripts/capture_formula_geometry.py writes and what every
#      `tests/fixtures/config-dump-*.json` already is. `tests/surface.py`
#      reads these with `mido.Message.from_bytes` and has done all along.
#
#   The discriminator is the PARSED TYPE, not the filename: a `list` is shape
#   3, an object with `"raw"` is shape 1, anything else is shape 2. Nothing
#   here guesses from a path.
#
# WHY THIS FILE EXISTS AT ALL
#   `load_dump` used to open with `json.loads(path.read_text()).get("raw")`,
#   which raises `AttributeError: 'list' object has no attribute 'get'` on
#   every shape-3 file. So the two pages under `docs/presets/`, both stamped
#   "every fact from config-dump-full-the-analog.json", could not be
#   regenerated from the file they name, and capture_formula_geometry.py's own
#   docstring — "Feed that file to gen_preset_report.py / gen_preset_blocks.py
#   and every formula face renders complete" — was a promise nothing kept.
#
# NO HARDWARE, NO NETWORK. Reads one file and returns a `Dump`.
################################################################################

import base64
import json
import sys
from pathlib import Path

import mido

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from osmose.wire.dump import Cell, Dump, decode  # noqa: E402

#: The archive's englishified formula keys -> the stream-19 poke id each one
#: came from. Thirteen of the seventy-nine, which is what scan_formulas.py
#: keeps per formula; see this module's header for why that matters.
SEM2ID: dict[str, int] = {
    "operator": 38, "blend": 39, "blend_macro": 68, "w_shape": 40,
    "w_shape_accessory": 50, "w_height": 42, "w_negative": 13,
    "w_multiplier": 41, "w_scale": 66, "w_scale_macro": 67,
    "x_multiplier": 1, "y_multiplier": 2, "z_multiplier": 3}

#: The archive names the three axis macros by AXIS; the wire names them by id.
MACRO2ID: dict[str, int] = {"X": 27, "Y": 28, "Z": 29}


def load_dump(path: Path) -> tuple[Dump, set[int]]:
    """One capture file -> `(Dump, partial)`.

    `partial` names the formula selectors that were RECONSTRUCTED from the
    archive's own englishified fields rather than decoded off raw bytes — a
    13-field subset of the 79 ids a real capture carries. It is empty for
    both raw shapes, which are complete.
    """
    data = json.loads(path.read_text())
    if isinstance(data, list):                       # shape 3: bare messages
        return decode(_messages_from_byte_lists(data)), set()
    if data.get("raw"):                              # shape 1: archive + raw
        return decode(list(mido.parse_all(base64.b64decode(data["raw"])))), set()
    return _dump_from_archive_fields(data)           # shape 2: archive alone


def _messages_from_byte_lists(rows: list) -> list[mido.Message]:
    """A JSON array of byte-arrays -> messages, the way `tests/surface.py`
    has always read these files. Skips a row mido refuses rather than
    abandoning the whole capture: these files are long (8,079 rows for
    'the analog') and one unparseable row should cost one message, not the
    preset."""
    out: list[mido.Message] = []
    for row in rows:
        try:
            out.append(mido.Message.from_bytes(bytes(row)))
        except (ValueError, TypeError):
            continue
    return out


def _numbered(entries) -> dict[int, int]:
    return {int(k): int(v) for k, v in (entries or {}).items()}


def _dump_from_archive_fields(data: dict) -> tuple[Dump, set[int]]:
    """Shape 2 — no raw capture on this entry. Rebuild what a `Dump` needs
    from the archive's already-decoded fields, remapping the formula block
    through `SEM2ID`/`MACRO2ID` because the archive stores it by name and
    the rest of this project reads it by poke id."""
    cells: dict[tuple[int, int], Cell] = {}
    for c in data.get("cells", []):
        cells[(c["row"], c["col"])] = Cell(value=c["value"], muted=c["muted"],
                                           dec_hi=c["dec_hi"],
                                           dec_lo=c["dec_lo"])
    formulas: dict[int, dict[int, int]] = {}
    partial: set[int] = set()
    for sel_s, entry in (data.get("formulas") or {}).items():
        sel = int(sel_s)
        ids = {SEM2ID[k]: v for k, v in entry.get("config", {}).items()
               if k in SEM2ID}
        for axis, v in entry.get("macros", {}).items():
            if axis in MACRO2ID:
                ids[MACRO2ID[axis]] = v
        formulas[sel] = ids
        partial.add(sel)
    return Dump(preset_name=data.get("preset_name", "") or "",
                control_text=data.get("control_text", "") or "",
                matrix=_numbered(data.get("config")),
                formulas=formulas,
                cells=cells,
                ch1_cc=_numbered(data.get("ch1_cc")),
                ch16_cc=_numbered(data.get("ch16_cc")),
                macros=_numbered(data.get("macros")),
                streams_seen=set(data.get("streams_seen") or []),
                complete=bool(data.get("complete")),
                message_count=int(data.get("message_count") or 0)), partial
