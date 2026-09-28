"""`scripts/matrix_modules.py` — the 17 modules and their 60 ports.

This table was removed from `osmose/core/` with the MODULES editor on
2026-08-11 and restored under `scripts/` on 2026-08-12 for
`gen_preset_blocks.py`. It now lives OUTSIDE the package that owns the rest
of the wire vocabulary, which is a real cost: nothing in `osmose/` imports
it, so if `haken.MATRIX_COLUMNS` or `ribbon.SECTION_OF` ever moves, the only
thing that will say so is this file — and its own asserts, which run only
when something imports it. This test is what makes "something imports it"
true on every suite run.
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import matrix_modules as MM  # noqa: E402

from osmose.core.ribbon import COLUMNS  # noqa: E402
from osmose.wire import haken  # noqa: E402


def test_the_restored_table_still_agrees_with_the_wire():
    """Importing it runs its own assertions — that every real column is
    claimed exactly once, that the module count is 17, and that each module
    sits inside a single ribbon section. This states the shape out loud so a
    failure names what broke rather than surfacing as an ImportError."""
    assert len(MM.DESTINATION_MODULES) == 17
    assert sum(len(ports) for _, ports in MM.DESTINATION_MODULES) == COLUMNS - 1
    assert len(MM.ROW_ICONS) == len(haken.MATRIX_ROWS)


def test_every_column_but_the_separator_belongs_to_exactly_one_module():
    claimed = [MM.module_for_column(c) for c in range(COLUMNS)]
    assert claimed[11] is None, "column 11 is `Sep` and is not a destination"
    assert all(c is not None for i, c in enumerate(claimed) if i != 11)


@pytest.mark.parametrize(("column", "module", "port", "icon"), [
    (0, "Master", "SL", "pan_left"),
    (1, "Master", "SR", "pan_right"),
    (12, "Osc/Filter 1", "In", "in"),
    (13, "Osc/Filter 1", "F", "freq"),
    (14, "Osc/Filter 1", "B", "band"),
    (27, "Bank A", "1", "bank_a"),
    (34, "Bank A", "8", "slot"),
    (51, "Shape Gen 1", "F", "freq"),
    (52, "Shape Gen 1", "T", "trigger"),
])
def test_named_columns(column: int, module: str, port: str, icon: str):
    assert MM.module_for_column(column) == (module, port, icon)


def test_the_generator_reaches_nine_modules_the_old_table_never_had():
    """`gen_preset_blocks.py` used to hand-roll SLOT_COLS/BANK_COLS, covering
    Osc/Filter 1-5 and Bank A/B/C and nothing else — 8 of the 17. Master,
    both Convolutions, the Recirculator and all five Shape Generators had no
    port model at all, and the master chain was nine invented boxes wired in
    a straight line. This is what restoring the table bought."""
    names = {name for name, _ in MM.DESTINATION_MODULES}
    hand_rolled = {f"Osc/Filter {i}" for i in range(1, 6)} | {
        f"Bank {c}" for c in "ABC"}
    assert names - hand_rolled == {
        "Master", "Convolution 1", "Convolution 2", "Recirculator",
        *[f"Shape Gen {i}" for i in range(1, 6)]}


def test_a_bank_slot_the_vendor_declines_to_explain_says_so():
    """Bank columns 2..8 carry no vendor note beyond "Bank X, column N", so
    the icon says nothing either: `slot` is deliberately meaning-free. This
    is the same discipline `haken.MATRIX_COLUMN_NOTES` keeps — inventing a
    meaning in the vendor's voice is the failure mode."""
    for bank, first in (("A", "bank_a"), ("B", "bank_b"), ("C", "bank_c")):
        ports = dict(MM.DESTINATION_MODULES)[f"Bank {bank}"]
        assert ports[0].icon == first
        assert {p.icon for p in ports[1:]} == {"slot"}


def test_as_records_is_the_shape_the_generator_builds_boxes_from():
    records = MM.as_records()
    assert len(records) == 17
    master = records[0]
    assert master["name"] == "Master"
    assert master["section"] == "master"
    assert master["category"] == "level", "the Theme category, pre-joined"
    assert [p["label"] for p in master["ports"]] == ["SL", "SR", "SM", "L", "R"]
    assert all({"label", "column", "icon"} == set(p)
               for r in records for p in r["ports"])
