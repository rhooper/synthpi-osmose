"""`scripts/preset_capture.py` — the shared capture loader.

WHY THIS FILE EXISTS: the loader it tests used to open with
`json.loads(path.read_text()).get("raw")`, which raises `AttributeError` on
every bare-list capture — so `tests/fixtures/config-dump-*.json` could not be
fed to either generator, and the two pages under `docs/presets/` that name
`config-dump-full-beta.json` as their source could not be regenerated
from it. Nothing ran, so nothing said so. These are the shapes, asserted.
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from preset_capture import load_dump  # noqa: E402

from osmose.store.presets import PRESET_ARCHIVE  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
#: The private osmose-data checkout's archive, when there is one beside this
#: tree. A public clone has none, and the one test that reads it says so.
PRESETS = PRESET_ARCHIVE

#: The two deep captures scripts/capture_formula_geometry.py writes —
#: all 79 stream-19 ids per formula, for the two worked examples of
#: docs/EAGANMATRIX_FORMULAS.md. These are the files that used to raise.
FULL_GEOMETRY = [
    ("config-dump-full-beta.json", "fixture beta", 11),
    ("config-dump-full-alpha.json", "fixture alpha", 10),
]


@pytest.mark.parametrize(("name", "preset", "formulas"), FULL_GEOMETRY)
def test_a_bare_list_capture_loads(name: str, preset: str, formulas: int):
    """Shape 3 — a JSON ARRAY of raw byte-arrays, not an archive object.

    The regression this pins: `.get("raw")` on a `list`.
    """
    dump, partial = load_dump(FIXTURES / name)
    assert dump.preset_name == preset
    assert len(dump.formulas) == formulas
    assert partial == set(), "a raw capture is complete; nothing is reconstructed"


@pytest.mark.parametrize(("name", "_preset", "_formulas"), FULL_GEOMETRY)
def test_a_deep_capture_carries_every_stream_19_id(name, _preset, _formulas):
    """79 of 79 — the whole point of capture_formula_geometry.py, and what
    the formula face needs before it can say where X comes from. The ids the
    13-field scan subset does NOT carry are named individually, because those
    are the ones a partial capture silently answers `0` for."""
    dump, _ = load_dump(FIXTURES / name)
    for sel, ids in dump.formulas.items():
        assert len(ids) == 79, f"formula {sel} carried {len(ids)} ids, not 79"
        for poke, what in [(43, "idHBegX"), (44, "idZeroX"), (49, "idHEndX"),
                           (85, "idTransX"), (75, "idVBegX2"), (76, "idVEndX2"),
                           (15, "idNegBegX"), (17, "idNegEndX")]:
            assert poke in ids, f"formula {sel} is missing {poke} ({what})"


@pytest.mark.skipif(not PRESETS.is_dir(),
                    reason="no preset archive: the private osmose-data checkout "
                           "is not beside this tree (OSMOSE_DATA)")
def test_an_archive_entry_with_a_raw_capture_loads():
    """Shape 1 — the ordinary `presets/<bank>-<program>.json`, base64 `raw`."""
    dump, partial = load_dump(PRESETS / "30-000.json")
    assert dump.preset_name
    assert dump.cells, "a capture with no patch points would prove nothing"
    assert partial == set()


def test_an_archive_entry_without_a_raw_capture_loads(tmp_path: Path):
    """Shape 2 — no `raw`, so the formula block is rebuilt from the archive's
    own englishified fields and every selector it names is `partial`.

    Built by hand rather than taken from `presets/`: as of the sweep that
    landed 2026-08-12 every one of the 609 entries carries a raw capture, so
    this path has no live example. It is still the shape the picture takes
    the day `scan_formulas.py` runs against the library, and a path with no
    test is a path that breaks unobserved.
    """
    entry = {
        "preset_name": "hand built",
        "cells": [{"row": 13, "col": 16, "value": 1,
                   "muted": False, "dec_hi": 0, "dec_lo": 0}],
        "config": {"40": 96},
        "formulas": {"1": {"config": {"operator": 0, "w_height": 42},
                           "macros": {"Y": 1, "Z": 1}}},
    }
    path = tmp_path / "hand-built.json"
    path.write_text(json.dumps(entry))

    dump, partial = load_dump(path)
    assert dump.preset_name == "hand built"
    assert dump.matrix == {40: 96}, "config keys must come back as INTEGERS"
    assert (13, 16) in dump.cells
    assert partial == {1}, "a reconstructed formula must be marked partial"
    # englishified names -> wire poke ids: operator=38, w_height=42, Y=28, Z=29
    assert dump.formulas[1] == {38: 0, 42: 42, 28: 1, 29: 1}


def test_the_shape_is_decided_by_the_parsed_type_not_the_filename(tmp_path: Path):
    """A `list` is shape 3 wherever it lives. Nothing here reads a path."""
    path = tmp_path / "not-a-fixture-name.json"
    path.write_text(json.dumps([[176, 120, 0], [177, 87, 50]]))
    dump, partial = load_dump(path)
    assert partial == set()
    assert dump is not None


def test_an_unparseable_row_costs_one_message_not_the_capture(tmp_path: Path):
    """'the analog' is 8,079 rows. One row mido refuses must not take the
    other 8,078 with it."""
    good = json.loads((FIXTURES / "config-dump-full-beta.json").read_text())
    whole, _ = load_dump(FIXTURES / "config-dump-full-beta.json")

    damaged = tmp_path / "damaged.json"
    damaged.write_text(json.dumps([[999, 999, 999], *good]))
    partial_read, _ = load_dump(damaged)

    assert partial_read.preset_name == whole.preset_name
    assert len(partial_read.formulas) == len(whole.formulas)
