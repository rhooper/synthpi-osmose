"""`scripts/load_matrix_patch.py` — what a patch load SENDS, with no hardware.

The instrument acknowledges nothing, so the two things that keep a load safe
are properties of the message list and of the read-back comparison, and both
are checked here: formulas go before the cells that name them, and a cell the
instrument did not take is REPORTED.
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import load_matrix_patch as L  # noqa: E402
from preset_capture import load_dump  # noqa: E402

from osmose.store.presets import PRESET_ARCHIVE  # noqa: E402
from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import Cell  # noqa: E402

#: The shipped patch, which must always resolve and be writable over its base...
SHIPPED = json.loads((ROOT / "scripts" / "patches" / "rhodes.json").read_text())
#: ...and one with every kind of edit in it, so the loader's paths are all
#: exercised whatever the shipped patch happens to need this week.
PATCH = {
    "name": "every kind of edit", "base": {"bank": 33, "program": 97, "name": "tine"},
    "rename": {"name": "edited", "control_text": "i=a_drive\nC=KY\n"},
    "config": {"72": {"value": 15}},
    "formulas": {"23": {"from": "34-078", "selector": 14, "set": {"SWMacr": 0}}},
    "cells": [{"row": 6, "col": 12, "value": 50},
              {"row": 13, "col": 12, "value": 49, "dec_hi": 20},
              {"row": 16, "col": 12, "value": 23},
              {"row": 3, "col": 0, "value": 0}],
}

pytestmark = pytest.mark.skipif(
    not PRESET_ARCHIVE.is_dir(),
    reason="no preset archive: the private osmose-data checkout is not beside "
           "this tree, and a patch's formulas are copied from it")


@pytest.fixture
def want():
    return L.resolve(PATCH)


@pytest.fixture
def base():
    slot = PATCH["base"]
    dump, _ = load_dump(PRESET_ARCHIVE / f"{slot['bank']}-{slot['program']:03d}.json")
    return dump


def test_the_shipped_patch_may_be_written_over_its_base():
    slot = SHIPPED["base"]
    dump, _ = load_dump(PRESET_ARCHIVE / f"{slot['bank']}-{slot['program']:03d}.json")
    assert dump.preset_name.strip() == slot["name"]
    assert L.refusals(L.resolve(SHIPPED), dump) == []
    assert L.messages(L.resolve(SHIPPED))


def test_the_patch_may_be_written_over_its_base(want, base):
    assert base.preset_name.strip() == PATCH["base"]["name"]
    assert L.refusals(want, base) == []


def test_a_formula_the_base_uses_is_refused(want, base):
    used = next(c.value for c in base.cells.values() if 1 <= c.value <= 44)
    want["formulas"][used] = dict(next(iter(want["formulas"].values())))
    assert any("used by the base" in why for why in L.refusals(want, base))


def test_formulas_are_whole_and_carry_their_overrides(want):
    for sel, spec in PATCH["formulas"].items():
        block = want["formulas"][int(sel)]
        assert len(block) == 79
        for name, value in spec["set"].items():
            assert block[L.FORMULA_ID[name]] == value


def test_formulas_then_config_then_cells_then_the_name(want):
    named = L.messages(want)
    for m in named:
        L._permitted(m)
    msgs = L.messages({**want, "name": None, "control_text": None})
    # The name is a suffix: the instrument answers it with a dump, and a dump
    # moves the cursor every cell write depends on.
    assert named[:len(msgs)] == msgs
    assert len(named) > len(msgs)

    def first(cc):
        return next(i for i, m in enumerate(msgs)
                    if m.type == "control_change" and m.control == cc)

    def last(cc):
        return max(i for i, m in enumerate(msgs)
                   if m.type == "control_change" and m.control == cc)

    assert last(haken.CC.FORM_SEL) < last(haken.CC.STREAM) < first(haken.CC.ROW)
    assert sum(m.type == "control_change" and m.control == haken.CC.MAT_VAL
               for m in msgs) == len(want["cells"])


def test_the_move_operation_is_never_permitted():
    move = haken.control(haken.CC.MAT_OP, 116, channel=haken.CH_CONFIG)
    with pytest.raises(SystemExit):
        L._permitted(move)


def test_a_read_back_that_matches_is_silent_and_one_that_does_not_is_named(want, base):
    for rc, cell in want["cells"].items():
        if cell.value:
            base.cells[rc] = cell
        else:
            base.cells.pop(rc, None)
    base.matrix.update(want["config"])
    assert [w.split(":")[0] for w in L.differences(want, base)] == ["name", "control text"]
    base.preset_name, base.control_text = want["name"], want["control_text"]
    assert L.differences(want, base) == []

    created = next(rc for rc, c in want["cells"].items() if c.value)
    cleared = next(rc for rc, c in want["cells"].items() if not c.value)
    del base.cells[created]
    base.cells[cleared] = Cell(value=13)
    wrong = L.differences(want, base)
    assert len(wrong) == 2
    assert any(f"cell {created[0]},{created[1]}" in w for w in wrong)


def test_a_formula_the_instrument_did_not_describe_is_a_difference(want, base):
    sel, block = next(iter(want["formulas"].items()))
    assert L.formula_differences(sel, block, base)
    base.formulas[sel] = dict(block)
    assert L.formula_differences(sel, block, base) == []
    base.formulas[sel][L.FORMULA_ID["Form Op"]] ^= 1
    assert len(L.formula_differences(sel, block, base)) == 1
