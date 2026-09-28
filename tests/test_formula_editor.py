################################################################################
# test_formula_editor.py — the standalone FORMULAS view, and the ONE formula
# write this panel has.
#
# Part B of docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md, built
# against a `PatchDetail.qml` strip that had already retired by the time this
# work was re-homed onto `InfoView` — see that door's own fourth tab.
# `test_formula_read.py` beside this pins the READ path — the request, its
# refusals, the cursor-attribution guard, and (narrowed 2026-08-06) that the
# grid's FORMULA button and the MODULES drill-in still put no `ccStream` on
# the wire in any state. This file is the reversal's own proofs:
#
#   the WRITE      `Engine.write_formula` puts exactly one `ccStream 19` +
#                  one sData pair on the wire — the poke `probe_formula.py`
#                  measured — and ONLY when a write is explicitly committed,
#                  never from opening the view, browsing a formula or
#                  displaying a value.
#   the ADDRESS    a poke lands on whichever formula the device's own
#                  `ccFormSel` cursor holds, and the cursor cannot be read
#                  back — so a write is refused unless a held read's own echo
#                  says the cursor is on that formula. Read first is the
#                  required order, not a convention.
#   the WARNING    an in-use formula is editable — the owner's explicit §1.2
#                  decision — and the face says so persistently, naming the
#                  cells, mirroring `probe_formula.py`'s own `used` identity
#                  (a cell's value IS the selector) at the panel level. The
#                  probe still refuses; the panel warns.
#   the WORDING    "sent", never "done"/"confirmed" — `Matrix.writeNote`'s
#                  discipline, for a write with no readback behind it at all.
#   the UNDO       a recall is the only one, the face says so once anything
#                  has been written, and a recall AFTER a write drops the
#                  held block — RESET recalls the same preset, changes no
#                  name, and must not leave our pokes on screen.
#   the LIST       all 44, and its enumeration IS `value_palette()`'s own
#                  FORMULA rows — the drift test, so the picker's swatches
#                  and the browsable list can never disagree.
################################################################################

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from osmose.core import events as ev
from osmose.core import patch_points
from osmose.qt import probe
from osmose.store.presets import PresetDatabase
from osmose.wire import haken, matrix_names

from .surface import Surface, run_for
from .test_engine import Panel, config_messages
from .test_formula_read import (
    ANALOG_A_MACROS,
    FORMULA_SELECTOR,
    LOADED,
    formula_burst,
    stream_messages,
)

#: The raw block the model-level tests seed — every 2026-08-06 field in a
#: non-default state, so the gated rows (`w_shape_accessory`, `w_scale_macro`,
#: `blend_macro`) are all LISTED. The same "what is real here is the SHAPE"
#: caveat `ANALOG_A_CONFIG_IDS` carries next door.
DEMO_RAW_CONFIG = {
    "operator": 0, "blend": 3, "blend_macro": 4,
    "w_shape": 2, "w_shape_accessory": 4, "w_height": 42, "w_negative": 1,
    "w_multiplier": 4, "x_multiplier": 3, "y_multiplier": 4,
    "z_multiplier": 4, "w_scale": 1, "w_scale_macro": 0,
}

DEMO_RAW_MACROS = {"X": 0, "Y": 1, "Z": 1}


@pytest.fixture
def panel(param_map, tmp_path):
    built = Panel(param_map,
                  store=PresetDatabase(f"sqlite:///{tmp_path / 'f.db'}"))
    built.deliver(config_messages(LOADED))
    built.advance(1.0)
    built.seen.clear()
    built.wire.sent.clear()
    yield built
    built.engine.close()


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def writes(panel) -> list:
    return panel.events(ev.FormulaWrite)


def read_the_block(panel, selector: int = FORMULA_SELECTOR) -> None:
    """The required order's first half: ask, and be answered."""
    panel.engine.request_formula(selector)
    panel.deliver(formula_burst(selector, ANALOG_A_MACROS))
    panel.advance(1.0)
    panel.wire.sent.clear()


def browse_and_hold(surface, selector: int = FORMULA_SELECTOR) -> None:
    """The surface-side equivalent: browse, and hold the block."""
    surface.models.matrix.browseFormula(selector)
    surface.models.matrix.set_formula("read", selector, DEMO_RAW_MACROS, 79,
                                      "", DEMO_RAW_CONFIG)


def open_the_view(surface) -> None:
    """`MatrixEditor.qml`'s own corner-toggle occupant — re-homed here
    2026-08-06, having passed through `InfoView`'s fourth tab (itself a
    re-homing off a `PatchDetail.qml` that had already retired by the time
    this view was first built) earlier the same day. `points` is a page of
    its own now, so this both navigates there AND selects FORMULAS."""
    surface.models.view.page = "points"
    surface.models.matrix.setInfoMode("formulas")
    run_for(0.05)


def _walk(item):
    stack = [item]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(current.childItems())


def _named_all(root, name: str) -> list:
    return [item for item in _walk(root) if item.objectName() == name]


def _texts(item) -> list[str]:
    return [text for current in _walk(item)
            if isinstance(text := current.property("text"), str)
            and text and current.isVisible()]


def tap(surface, item) -> None:
    at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                     QPoint(int(at.x()), int(at.y())))
    run_for(0.05)


################################################################################
# The write, at the wire — a `ccStream 19` exactly when committed
################################################################################

def test_reading_and_holding_a_block_writes_NOTHING(panel):
    """Opening the view, browsing and being answered is the read path — the
    write must not ride along with any of it."""
    read_the_block(panel)
    assert stream_messages(panel) == []


def test_a_committed_write_is_ONE_ccStream_19_and_its_pair(panel):
    read_the_block(panel)

    # id 38 is `idFormOp` — the operator, a decoded, editable id.
    assert panel.engine.write_formula(FORMULA_SELECTOR, 38, 1) is True

    streams = stream_messages(panel)
    assert len(streams) == 1, "a poke opens exactly one stream"
    assert streams[0].value == int(haken.Stream.FORM_POKE)
    assert streams[0].channel == haken.CH_CONFIG
    pairs = [m for m in panel.wire.sent if m.type == "polytouch"]
    assert [(m.note, m.value) for m in pairs] == [(38, 1)], (
        "the sData pair must carry exactly the id and value committed")
    assert writes(panel)[-1].state == "sent"


def test_a_write_without_the_block_in_hand_is_refused(panel):
    """The address check. The cursor cannot be read back, so a poke without
    a matching read in hand would write into whichever formula the cursor
    happened to hold — refused, which makes read-first the required order."""
    assert panel.engine.write_formula(FORMULA_SELECTOR, 38, 1) is False
    assert stream_messages(panel) == []
    said = writes(panel)[-1]
    assert said.state == "refused"
    assert "read it first" in said.note


def test_a_write_for_a_formula_OTHER_than_the_held_one_is_refused(panel):
    read_the_block(panel, FORMULA_SELECTOR)
    assert panel.engine.write_formula(FORMULA_SELECTOR + 1, 38, 1) is False
    assert stream_messages(panel) == []
    assert writes(panel)[-1].state == "refused"


def test_a_write_is_refused_while_a_preset_is_loading(panel):
    """NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY — the same gate every
    outbound path asks, at the same place."""
    read_the_block(panel)
    panel.engine._driver.recall_gate.close()

    assert panel.engine.write_formula(FORMULA_SELECTOR, 38, 1) is False
    assert stream_messages(panel) == []
    assert "preset" in writes(panel)[-1].note


def test_an_id_outside_the_decoded_set_is_refused(panel):
    """An id the read path does not decode is one whose write could never be
    drawn back — `idBlMacForm`'s untested formula half is gated one level up
    (the field never lists under `psForm`), and everything undecoded is
    refused here."""
    read_the_block(panel)
    assert panel.engine.write_formula(FORMULA_SELECTOR, 99, 1) is False
    assert stream_messages(panel) == []
    assert "editable" in writes(panel)[-1].note


def test_the_write_folds_into_the_held_block_and_is_worded_SENT(panel):
    """AN UNCONFIRMED EDIT MUST BE DRAWN — the instrument acknowledges
    nothing, so the held block republishes with the poked id folded in; and
    the note says SENT, never done or confirmed, because nobody has either
    of those facts."""
    read_the_block(panel)
    panel.engine.write_formula(FORMULA_SELECTOR, 38, 2)

    assert panel.snapshot.formula.config["operator"] == 2
    assert panel.snapshot.formula.selector == FORMULA_SELECTOR
    said = writes(panel)[-1]
    assert said.state == "sent"
    assert "sent" in said.note
    assert "done" not in said.note and "confirmed" not in said.note
    assert "recall" in said.note, "the undo must be named where the write is"


def test_a_recall_AFTER_a_write_drops_the_held_block(panel):
    """RESET recalls the SAME preset — no name change, so `_publish_identity`
    never fires — and the recall restores the formula and clears the cursor.
    A block still carrying our pokes would describe a state the instrument
    no longer holds."""
    read_the_block(panel)
    panel.engine.write_formula(FORMULA_SELECTOR, 38, 2)

    panel.engine.recall(30, 7)

    assert panel.snapshot.formula.state == "none"


def test_a_recall_with_NO_write_keeps_the_block(panel):
    """...and only after a write: an unwritten block is still a true
    description of the stored formula, and dropping it on every recall would
    blank a read nobody's edit invalidated."""
    read_the_block(panel)

    panel.engine.recall(30, 7)

    assert panel.snapshot.formula.state == "read"


################################################################################
# The list — the palette's own enumeration, never a second table
################################################################################

def test_the_44_list_IS_value_palette_s_own_FORMULA_rows(surface):
    """The drift test the design asked for by name (§5.2): 22 per bank, same
    letters, same names, same order — derived, but pinned here so a future
    reimplementation cannot quietly part them."""
    shown = surface.models.matrix.formulaList
    palette_cells = [cell for row in patch_points.value_palette()
                     for cell in row["cells"]
                     if patch_points.value_kind(cell["value"])
                     in ("formula", "formula_prime")]

    assert len(shown) == 44
    assert [e["selector"] for e in shown] == [c["value"] for c in palette_cells]
    assert [e["brief"] for e in shown] == [c["brief"] for c in palette_cells]
    assert [e["name"] for e in shown] == [c["name"] for c in palette_cells]
    assert [e["bank"] for e in shown] == [0] * 22 + [1] * 22


def test_the_list_marks_the_formulas_the_loaded_patch_uses(surface):
    """`used` is the probe's own identity — a cell's value IS the selector —
    computed over the same cells the grid draws."""
    used = {e["selector"] for e in surface.models.matrix.formulaList
            if e["used"]}
    expected = {patch_points.formula_selector(p["value"])
                for p in surface.models.matrix.points}
    assert used == expected - {0}
    assert FORMULA_SELECTOR in used, (
        "the fixture's own formula cell (14,28) stopped marking its formula")


################################################################################
# Browsing — the same cursor mechanism, a new door
################################################################################

def test_browsing_asks_through_formulaRequested_and_never_re_asks_a_held_block(
        surface):
    matrix = surface.models.matrix
    asked: list[int] = []
    matrix.formulaRequested.connect(asked.append)

    matrix.browseFormula(7)
    assert asked == [7], "browsing an unheld formula must ask"

    matrix.set_formula("read", 7, DEMO_RAW_MACROS, 79, "", DEMO_RAW_CONFIG)
    matrix.browseFormula(7)
    assert asked == [7], "re-tapping a held formula must not re-ask"

    matrix.browseFormula(9)
    assert asked == [7, 9], "a different formula is a new question"


def test_the_in_use_card_names_the_cells_and_clears_for_an_unused_formula(
        surface):
    matrix = surface.models.matrix
    matrix.browseFormula(FORMULA_SELECTOR)
    card = matrix.formulaBrowse
    assert card["inUse"] is True
    assert card["usedBy"], "an in-use formula must say which cells use it"
    assert all("→" in cell for cell in card["usedBy"])

    unused = next(e["selector"] for e in matrix.formulaList if not e["used"])
    matrix.browseFormula(unused)
    card = matrix.formulaBrowse
    assert card["inUse"] is False and card["usedBy"] == []


################################################################################
# The field editor — commits reach the write signal, and only valid ones
################################################################################

def test_field_commits_carry_the_selector_and_the_poke_id(surface):
    matrix = surface.models.matrix
    written: list = []
    matrix.formulaWriteRequested.connect(
        lambda *args: written.append(tuple(args)))
    browse_and_hold(surface)

    matrix.writeFormulaField("operator", 2)
    assert written == [(FORMULA_SELECTOR, 38, 2)]

    matrix.stepFormulaField("w_height", 10)
    assert written[-1] == (FORMULA_SELECTOR, 42, 52), (
        "a step is current + delta off the RAW value")


def test_choice_values_are_validated_and_counts_clamped(surface):
    matrix = surface.models.matrix
    written: list = []
    matrix.formulaWriteRequested.connect(
        lambda *args: written.append(tuple(args)))
    browse_and_hold(surface)

    matrix.writeFormulaField("operator", 99)
    assert written == [], "operator has five values and 99 is none of them"

    matrix.stepFormulaField("w_height", 1000)
    assert written == [(FORMULA_SELECTOR, 42, 127)], (
        "a count steps to its ceiling, never past it")

    matrix.set_formula("read", FORMULA_SELECTOR, DEMO_RAW_MACROS, 79, "",
                       {**DEMO_RAW_CONFIG, "w_height": 127})
    matrix.stepFormulaField("w_height", 10)
    assert len(written) == 1, (
        "a step that lands where the field already is sends nothing")


def test_a_macro_field_is_picked_not_stepped_and_translates_at_the_boundary(
        surface):
    """§6 of the 2026-08-09 redesign, at the model: `"macro"` kind fields
    validate a pick against their OWN offered list (which is what enforces
    the 46/88 exclusion — `_macro_choices` never offers them), translate
    the zero-based ids' raw value at this ONE boundary, and refuse the
    stepper outright — a macro number is an ADDRESS, not a magnitude."""
    matrix = surface.models.matrix
    written: list = []
    matrix.formulaWriteRequested.connect(
        lambda *args: written.append(tuple(args)))
    browse_and_hold(surface)

    fields = {f["key"]: f for f in matrix.formulaFields}
    assert fields["x_macro"]["kind"] == "macro"
    assert fields["w_scale_macro"]["kind"] == "macro"
    assert fields["w_height"]["kind"] == "knob"

    # 1-based: display IS raw.
    matrix.writeFormulaField("x_macro", 9)
    assert written == [(FORMULA_SELECTOR, 27, 9)]

    # Zero-based: display 4 (macro iv) writes RAW 3.
    matrix.writeFormulaField("w_scale_macro", 4)
    assert written[-1] == (FORMULA_SELECTOR, 67, 3)

    # The CC117 macros are not offered, so membership refuses them — on
    # BOTH numbering conventions, since the display value is the macro
    # number either way.
    matrix.writeFormulaField("x_macro", 46)
    matrix.writeFormulaField("w_scale_macro", 88)
    assert len(written) == 2, "46/88 must be refused, never translated"

    # ...and no stepper: the picker is the only door.
    matrix.stepFormulaField("x_macro", 1)
    assert len(written) == 2, "a macro field must refuse stepFormulaField"


def test_the_macro_choices_carry_three_tiers_and_a_display_space_current():
    """The picker's model is built in Python, display numbering throughout
    (`shown` beside the raw `value`), so the +1 lives at exactly two
    boundaries — `_macro_shown` reading, `writeFormulaField` writing."""
    fields = {f["key"]: f
              for f in patch_points.formula_fields(DEMO_RAW_MACROS,
                                                   DEMO_RAW_CONFIG)}
    x = fields["x_macro"]
    tiers = {c["tier"] for c in x["choices"]}
    assert tiers == {"none", "knob", "internal"}
    offered = {c["value"] for c in x["choices"]}
    assert 46 not in offered and 88 not in offered
    assert offered == ({0} | set(range(1, 7))
                       | (set(range(7, 91)) - {46, 88}))
    knobs = [c["label"] for c in x["choices"] if c["tier"] == "knob"]
    assert knobs == ["i", "ii", "iii", "iv", "v", "vi"], (
        "the KNOB tier wears macro_label's own roman numerals")
    # DEMO_RAW_MACROS' Y = 1: raw 1 IS display 1 on a 1-based field.
    assert fields["y_macro"]["shown"] == 1
    assert fields["y_macro"]["reading"] == "i"

    scale = fields["w_scale_macro"]
    assert {c["tier"] for c in scale["choices"]} == {"knob", "internal"}, (
        "a zero-based field has no NONE tier — raw 0 already names macro i")
    # DEMO_RAW_CONFIG's w_scale_macro = 0: raw 0 is display 1, macro i.
    assert scale["shown"] == 1
    assert scale["reading"] == "i"


def test_nothing_can_be_written_without_the_matching_block(surface):
    """The model-side half of the address check: browse without a read, or a
    held block for some OTHER formula, and the write slots refuse before any
    signal is emitted."""
    matrix = surface.models.matrix
    written: list = []
    matrix.formulaWriteRequested.connect(
        lambda *args: written.append(tuple(args)))

    matrix.browseFormula(9)
    matrix.writeFormulaField("operator", 1)
    matrix.stepFormulaField("w_height", 1)
    assert written == [], "no block in hand — nothing may leave"

    matrix.set_formula("read", 7, DEMO_RAW_MACROS, 79, "", DEMO_RAW_CONFIG)
    matrix.writeFormulaField("operator", 1)
    assert written == [], "the held block describes formula 7, not 9"
    assert matrix.formulaFields == [], (
        "the field list must be empty for a mismatched block")


def test_idBlMacForm_s_formula_half_gets_NO_control(surface):
    """Part A left `psForm`'s meaning undecoded, so under it the blend macro
    field is ABSENT — not disabled, not raw — exactly as it has no name on
    the face (design §1.3/§5.3)."""
    matrix = surface.models.matrix
    written: list = []
    matrix.formulaWriteRequested.connect(
        lambda *args: written.append(tuple(args)))
    matrix.browseFormula(FORMULA_SELECTOR)
    matrix.set_formula("read", FORMULA_SELECTOR, DEMO_RAW_MACROS, 79, "",
                       {**DEMO_RAW_CONFIG, "blend": 2})

    keys = [f["key"] for f in matrix.formulaFields]
    assert "blend_macro" not in keys
    matrix.writeFormulaField("blend_macro", 3)
    assert written == [], "an unlisted field must refuse a write outright"

    matrix.set_formula("read", FORMULA_SELECTOR, DEMO_RAW_MACROS, 79, "",
                       DEMO_RAW_CONFIG)
    assert "blend_macro" in [f["key"] for f in matrix.formulaFields], (
        "under psMacro the same id is decoded, and editable")


################################################################################
# The englishified value labels — §3 of the 2026-08-09 value-editor redesign
################################################################################

def test_every_englishified_pair_traces_to_the_header_s_own_vocabulary():
    """`FORMULA_VALUE_ENGLISH` may only relabel what the header enumerates —
    every id it carries is a `FORMULA_VALUES` id, every value a value that
    id's own block names. The module-level asserts state the same thing at
    import; this restates them as a test so a broken invariant fails a suite
    run and not only the first import after the edit."""
    english = patch_points.FORMULA_VALUE_ENGLISH
    assert set(english) <= set(matrix_names.FORMULA_VALUES)
    for poke_id, block in english.items():
        assert set(block) <= set(matrix_names.FORMULA_VALUES[poke_id]), (
            f"id {poke_id} englishifies a value the header does not name")


def test_idBlend_carries_ONLY_the_two_sourced_values():
    """§3g's deliberate gap: `psMacro`/`psForm` get their meaning from this
    project's own GATING logic; the other seven get NO gloss anywhere in the
    header, so inventing labels for them would be exactly the `eq_freq`
    failure ("a unit this project cannot source is worse than no unit")."""
    blend = patch_points.FORMULA_VALUE_ENGLISH[
        patch_points.FORMULA_CONFIG_IDS["blend"]]
    assert set(blend) == {2, 3}, (
        "idBlend may carry psForm (2) and psMacro (3) and NOTHING else")
    assert blend[2] == "Formula-driven"
    assert blend[3] == "Macro-driven"


def test_every_englishified_id_is_covered_completely_except_idBlend():
    """A partially-relabelled vocabulary would read as two vocabularies on
    one chip grid. idBlend is the ONE stated exception (above); every other
    id in the table covers its block whole."""
    english = patch_points.FORMULA_VALUE_ENGLISH
    blend_id = patch_points.FORMULA_CONFIG_IDS["blend"]
    for poke_id, block in english.items():
        if poke_id == blend_id:
            continue
        assert set(block) == set(matrix_names.FORMULA_VALUES[poke_id]), (
            f"id {poke_id} is englishified for only part of its block")


def test_the_operator_labels_ARE_the_expressions_spaced():
    """§3a — the picker's labels reuse `FORMULA_OPERATOR_EXPRESSIONS`, the
    rendering the identity line already shows, never a second table."""
    operator_id = patch_points.FORMULA_CONFIG_IDS["operator"]
    english = patch_points.FORMULA_VALUE_ENGLISH[operator_id]
    for value, name in matrix_names.FORMULA_VALUES[operator_id].items():
        expression = patch_points.FORMULA_OPERATOR_EXPRESSIONS[name]
        assert english[value] == patch_points._pretty_expression(expression)
    assert english[0] == "W + X + Y + Z"
    assert english[1] == "W × (X + Y + Z)"


def test_choice_fields_prefer_english_and_fall_back_to_the_raw_code():
    """`_formula_field_choices` through `formula_fields`: an englishified
    pair wears its label, an unglossed one keeps the raw code verbatim —
    both on ONE chip grid (idBlend), with no per-id special case."""
    fields = patch_points.formula_fields(DEMO_RAW_MACROS, DEMO_RAW_CONFIG)
    by_key = {f["key"]: f for f in fields}

    operator = [c["label"] for c in by_key["operator"]["choices"]]
    assert operator == ["W + X + Y + Z", "W × (X + Y + Z)",
                        "(W + X + Y) × Z", "(W + X) × (Y + Z)",
                        "(W × X) + (Y × Z)"]

    blend = {c["value"]: c["label"] for c in by_key["blend"]["choices"]}
    assert blend[2] == "Formula-driven" and blend[3] == "Macro-driven"
    assert blend[0] == "ps0" and blend[7] == "psSos", (
        "the seven unglossed idBlend values keep their raw codes verbatim")

    multiplier = {c["value"]: c["label"]
                  for c in by_key["x_multiplier"]["choices"]}
    assert multiplier[3] == "× 1"
    assert multiplier[7] == "× 1 (spare)", (
        "mavail is the SAME multiplier as m1p0, said plainly — never an "
        "implied eighth magnitude")

    shape = {c["value"]: c["label"] for c in by_key["w_shape"]["choices"]}
    assert shape[0] == "Constant (fixed at 1)"
    accessory = {c["value"]: c["label"]
                 for c in by_key["w_shape_accessory"]["choices"]}
    assert accessory[5] == "Smooth curve (Hann)"
    assert accessory[35] == "Sample & hold (formula A′)"

    sign = {c["value"]: c["label"] for c in by_key["w_negative"]["choices"]}
    assert sign == {0: "positive", 1: "negative"}, (
        "§3f: already good, deliberately untouched")


def test_a_field_row_s_own_reading_is_the_english_label_too():
    """The row's reading comes off the SAME choices the picker offers, so
    committing `Macro-driven` can never read back as `psMacro`."""
    fields = patch_points.formula_fields(DEMO_RAW_MACROS, DEMO_RAW_CONFIG)
    by_key = {f["key"]: f for f in fields}
    assert by_key["operator"]["reading"] == "W + X + Y + Z"
    assert by_key["blend"]["reading"] == "Macro-driven"
    assert by_key["w_shape"]["reading"] == "Shape Generator 1"


################################################################################
# ...and at the pixels — the segment, the chips, the three sentences
################################################################################

def test_the_FORMULAS_occupant_is_on_the_mode_band_and_opens_the_view(
        surface):
    """`MatrixPage.qml`'s own nav band, beside GRID/CONFIG/(gated) MODULES
    — not a tab on `InfoView`, and not `MatrixEditor.qml`'s old single
    cycling corner toggle either since 2026-08-07 (see `open_the_view`'s own
    docstring for the earlier moves that got it here first)."""
    surface.models.view.page = "points"
    run_for(0.05)
    header = probe.named(surface.matrix_window, "matrixPageHeader")
    items = {item.property("mode"): item
            for item in probe.find_all(header, "matrixModeItem")}
    assert "formulas" in items, (
        "FORMULAS must be reachable with no build flag at all — CONFIG/"
        "FORMULAS are shipped features, unlike MODULES")
    assert items["grid"].property("current") is True

    surface.models.matrix.setInfoMode("formulas")
    run_for(0.05)
    assert items["formulas"].property("current") is True
    assert probe.named(surface.matrix_window, "matrixFormulasBand").isVisible()
    surface.assert_quiet()


def test_all_44_chips_are_on_screen(surface):
    open_the_view(surface)
    band = probe.named(surface.matrix_window, "matrixFormulasBand")
    chips = _named_all(band, "formulaChip")
    assert len(chips) == 44
    assert all(chip.isVisible() for chip in chips)
    surface.assert_quiet()


def test_the_warning_is_on_screen_for_an_in_use_formula_and_not_otherwise(
        surface):
    """The "this formula is in use..." sentence, and the write status/
    recall note that used to follow it, are gone 2026-08-09 — one
    bright-red "used by" line naming the cells is what is left."""
    open_the_view(surface)
    browse_and_hold(surface, FORMULA_SELECTOR)
    run_for(0.05)

    warning = probe.named(surface.matrix_window, "formulaInUseWarning")
    assert warning.isVisible()
    assert "used by" in warning.property("text"), (
        "the warning must name the cells")
    # Full opacity now — bright, not the old dimmed 0.75 secondary line.
    assert warning.property("opacity") == 1

    unused = next(e["selector"]
                  for e in surface.models.matrix.formulaList if not e["used"])
    surface.models.matrix.browseFormula(unused)
    run_for(0.05)
    assert not warning.isVisible(), (
        "an unused formula must not wear the warning")
    surface.assert_quiet()


def test_a_field_row_opens_the_takeover_and_a_choice_chip_commits_and_returns(
        surface):
    """The whole QML chain, driven by taps: row -> takeover -> commit. The
    commit's emission is the proof the chip reaches the model — the wire
    half is the engine tests above — and the RETURN is the 2026-08-09
    redesign's own "commit closes on the way out" rule."""
    open_the_view(surface)
    browse_and_hold(surface)
    run_for(0.05)

    matrix = surface.models.matrix
    written: list = []
    matrix.formulaWriteRequested.connect(
        lambda *args: written.append(tuple(args)))

    band = probe.named(surface.matrix_window, "matrixFormulasBand")
    rows = _named_all(band, "formulaFieldRow")
    assert rows, "the field editor lists nothing for a held block"
    # UPPERCASE, since the 2026-08-07 redesign — `fieldBlock.entry.label.
    # toUpperCase()`, the mockup's own `text-transform: uppercase` — so
    # the label text this row wears is "OPERATOR", not "operator".
    operator_row = next(r for r in rows
                        if "operator" in " ".join(_texts(r)).lower())
    tap(surface, operator_row)

    # THE TAKEOVER, not an inline unfold: the list is gone whole, the
    # editor panel holds its rectangle, and the head names the field with
    # its current reading and ONE way back.
    panel = probe.named(surface.matrix_window, "formulaEditorPanel")
    assert panel.isVisible()
    assert not probe.named(surface.matrix_window,
                           "formulaRowsArea").isVisible(), (
        "the field LIST must be replaced, never merely covered")
    head_said = " ".join(_texts(
        probe.named(surface.matrix_window, "formulaEditorHead")))
    assert "OPERATOR" in head_said
    assert "W + X + Y + Z" in head_said, (
        "the head must carry the CURRENT reading, englishified")
    assert probe.named(surface.matrix_window, "formulaEditorBack").isVisible()

    chips = [c for c in _named_all(band, "formulaChoiceChip") if c.isVisible()]
    assert len(chips) == 5, "idFormOp has five named values"
    # The chip wears the ENGLISHIFIED label (design §3a) — `fWMul`'s own
    # expression, spaced — never the raw code.
    other = next(c for c in chips if "W × (X + Y + Z)" in _texts(c))
    tap(surface, other)

    assert written == [(FORMULA_SELECTOR, 38, 1)], (
        "tapping fWMul must commit operator=1 for the browsed formula")
    assert band.property("editingKey") == "", (
        "a committed value RETURNS — the same 'commit closes on the way "
        "out' rule the grid's own picker keeps")
    assert probe.named(surface.matrix_window, "formulaRowsArea").isVisible()
    surface.assert_quiet()


def test_BACK_returns_with_nothing_committed(surface):
    open_the_view(surface)
    browse_and_hold(surface)
    run_for(0.05)

    matrix = surface.models.matrix
    written: list = []
    matrix.formulaWriteRequested.connect(
        lambda *args: written.append(tuple(args)))

    band = probe.named(surface.matrix_window, "matrixFormulasBand")
    rows = _named_all(band, "formulaFieldRow")
    operator_row = next(r for r in rows
                        if "operator" in " ".join(_texts(r)).lower())
    tap(surface, operator_row)
    assert probe.named(surface.matrix_window,
                       "formulaEditorPanel").isVisible()

    tap(surface, probe.named(surface.matrix_window, "formulaEditorBack"))
    assert written == [], "BACK must commit nothing"
    assert not probe.named(surface.matrix_window,
                           "formulaEditorPanel").isVisible()
    assert probe.named(surface.matrix_window, "formulaRowsArea").isVisible()
    surface.assert_quiet()


################################################################################
# The rail, redesigned 2026-08-07 — two vertical banks, not one 22-column
# row — and pagination, which must never lose the browsed formula's identity
################################################################################

def _chip_showing(chips, brief: str):
    """Find a rail chip by its OWN displayed letter — `_walk`'s stack-based
    DFS visits a `Repeater`'s children in REVERSE model order (`children.
    extend()` then `.pop()`), so a chip's INDEX in `_named_all`'s own list
    says nothing about which bank or letter it is. The text on screen is
    the one thing that does."""
    return next(c for c in chips if _texts(c) == [brief])


def test_the_rail_splits_into_two_banks_of_twenty_two(surface):
    """`Matrix.formulaList.slice(0, 22)`/`.slice(22, 44)` — the rail's own
    two `Repeater`s. A chip from EACH bank must reach the model, not just
    the first: the old single 22-column `Grid` could not lose the second
    row, and the split must not quietly reintroduce that."""
    open_the_view(surface)
    rail = probe.named(surface.matrix_window, "formulaRail")
    chips = _named_all(rail, "formulaChip")
    assert len(chips) == 44

    # `formulaList[22]` is the second bank's first entry, A′.
    entry = surface.models.matrix.formulaList[22]
    assert entry["bank"] == 1
    second_bank_first = _chip_showing(chips, entry["brief"])
    tap(surface, second_bank_first)
    assert surface.models.matrix.formulaBrowse["selector"] == entry["selector"], (
        "tapping a chip in the SECOND bank did not browse it")
    surface.assert_quiet()


def test_tapping_a_chip_resets_to_the_SHAPE_page(surface):
    """A new selection starts the reader at the top — the same "a new
    selection auto-closes an open editor" discipline the grid's own picker
    already keeps, restated for pagination."""
    open_the_view(surface)
    matrix = surface.models.matrix
    matrix.browseFormula(FORMULA_SELECTOR)
    matrix.set_formula("read", FORMULA_SELECTOR, DEMO_RAW_MACROS, 79, "",
                       DEMO_RAW_CONFIG)
    run_for(0.05)

    view = probe.named(surface.matrix_window, "matrixFormulasBand")
    view.setProperty("page", 2)
    run_for(0.05)
    assert view.property("page") == 2

    rail = probe.named(surface.matrix_window, "formulaRail")
    chips = _named_all(rail, "formulaChip")
    tap(surface, chips[0])
    assert view.property("page") == 0, (
        "browsing a NEW formula must land back on SHAPE")
    surface.assert_quiet()


def test_tapping_a_page_tab_steps_through_all_three_without_losing_the_formula(
        surface):
    """The ‹/› step buttons are GONE — SHAPE/AXES/MACROS are reached by
    tapping the tab itself, direct-landing exactly as the matrix window's
    own GRID/CONFIG/FORMULAS/MODULES nav band already does."""
    open_the_view(surface)
    browse_and_hold(surface)
    run_for(0.05)

    view = probe.named(surface.matrix_window, "matrixFormulasBand")
    tabs = probe.named(surface.matrix_window, "formulaPageTabs")
    assert tabs.isVisible()

    names = _named_all(view, "formulaPageTab")
    assert len(names) == 3
    # BY LABEL, not by position — `_walk`'s stack-based DFS visits a
    # `Repeater`'s own children in REVERSE model order, so `names[i]` says
    # nothing about which of SHAPE/AXES/MACROS it is.
    by_label = {_texts(n)[0]: n for n in names}
    assert set(by_label) == {"SHAPE", "AXES", "MACROS"}

    assert view.property("page") == 0, "browsing a formula lands on SHAPE"

    # Tapping each tab directly reaches its own page — the browsed
    # formula must never move, whichever order the tabs are tapped in.
    tap(surface, by_label["MACROS"])
    assert view.property("page") == 2
    assert surface.models.matrix.formulaBrowse["selector"] == FORMULA_SELECTOR

    tap(surface, by_label["AXES"])
    assert view.property("page") == 1
    assert surface.models.matrix.formulaBrowse["selector"] == FORMULA_SELECTOR

    tap(surface, by_label["SHAPE"])
    assert view.property("page") == 0
    assert surface.models.matrix.formulaBrowse["selector"] == FORMULA_SELECTOR
    surface.assert_quiet()


def test_the_MACROS_page_regroups_the_axis_and_scale_macros(surface):
    """The same `x_macro`/`y_macro`/`z_macro`/`w_scale_macro`/`blend_macro`
    keys `AXES`/`SHAPE` already carry — not a second data source, only a
    third reading of it. `DEMO_RAW_CONFIG`/`DEMO_RAW_MACROS` put every
    gated row (`w_scale_macro`, `blend_macro`) into its listed state, so
    all five appear."""
    open_the_view(surface)
    browse_and_hold(surface)
    run_for(0.05)

    view = probe.named(surface.matrix_window, "matrixFormulasBand")
    view.setProperty("page", 2)
    run_for(0.05)

    rows = _named_all(view, "formulaMacroRow")
    assert len(rows) == 5, (
        "x_macro/y_macro/z_macro/w_scale_macro/blend_macro — all five, "
        "with DEMO_RAW_CONFIG putting both gated rows into their listed "
        "state")
    said = " ".join(t for r in rows for t in _texts(r))
    assert "Axis X" in said and "Axis Y" in said and "Axis Z" in said
    surface.assert_quiet()


def test_a_MACROS_row_gated_out_leaves_its_paired_row_quiet(surface):
    """`w_scale_macro`/`blend_macro` are ENTIRELY ABSENT from
    `Matrix.formulaFields` for a formula that does not drive them
    (`patch_points.formula_fields`'s own `continue`) — `macroBlock.entry`
    is null, not a field with `known` False. The `Repeater` still
    instantiates all FIVE `macroBlock` delegates regardless (its own model
    is the fixed five-key list, not the filtered field list) — gating
    hides one with `visible: false`, and `visible: false` does NOT stop
    QML from evaluating ITS OWN bindings, only from painting them. A real
    regression caught live: `w_scale`/`blend` set OUTSIDE the macro-
    driving values reproduces the exact TypeError seen on real hardware."""
    open_the_view(surface)
    surface.models.matrix.browseFormula(FORMULA_SELECTOR)
    surface.models.matrix.set_formula(
        "read", FORMULA_SELECTOR, DEMO_RAW_MACROS, 79, "",
        {**DEMO_RAW_CONFIG, "w_scale": 0, "blend": 0})
    run_for(0.05)

    view = probe.named(surface.matrix_window, "matrixFormulasBand")
    view.setProperty("page", 2)
    run_for(0.05)

    rows = [r for r in _named_all(view, "formulaMacroRow") if r.isVisible()]
    assert len(rows) == 3, (
        "only x_macro/y_macro/z_macro are VISIBLE — w_scale_macro/"
        "blend_macro gated out, but still instantiated behind the scenes")
    surface.assert_quiet()


def test_picking_a_macro_from_a_MACROS_row_writes_through_the_same_gated_path(
        surface):
    """`x_macro`'s own row opens the MACRO PICKER now (§6 — a macro number
    is an ADDRESS, and the ±1/±10 walk is gone), and a KNOB swatch commits
    through the identical gated `Matrix.writeFormulaField` every choice
    field already uses."""
    open_the_view(surface)
    browse_and_hold(surface)
    run_for(0.05)

    matrix = surface.models.matrix
    written: list = []
    matrix.formulaWriteRequested.connect(
        lambda *args: written.append(tuple(args)))

    view = probe.named(surface.matrix_window, "matrixFormulasBand")
    view.setProperty("page", 2)
    run_for(0.05)

    rows = _named_all(view, "formulaMacroRow")
    x_row = next(
        r for r in rows if "axis x" in " ".join(_texts(r)).lower())
    tap(surface, x_row)

    swatches = [s for s in _named_all(view, "formulaMacroSwatch")
                if s.isVisible()]
    assert swatches, "the row did not open the macro picker"
    knob_two = next(s for s in swatches if _texts(s) == ["ii"])
    tap(surface, knob_two)

    assert written == [(FORMULA_SELECTOR, 27, 2)], (
        "tapping knob ii must commit x_macro=2 through the same gated "
        "write path every field uses")
    assert view.property("editingKey") == "", "a pick commits AND returns"
    surface.assert_quiet()


def test_the_macro_picker_never_offers_46_or_88(surface):
    """§6a — REMOVED from the grid entirely, not disabled: both macros'
    own CC pair MSB is literally CC 117, the DSP ping. Their neighbours
    are all present, so the absence is the exclusion and not a truncated
    range."""
    open_the_view(surface)
    browse_and_hold(surface)
    run_for(0.05)

    view = probe.named(surface.matrix_window, "matrixFormulasBand")
    view.setProperty("editingKey", "x_macro")
    run_for(0.05)

    labels = [" ".join(_texts(s))
              for s in _named_all(view, "formulaMacroSwatch")]
    assert "m46" not in labels and "m88" not in labels, (
        "macros 46 and 88 must not APPEAR as options at all")
    for neighbour in ("m45", "m47", "m87", "m89", "m7", "m90"):
        assert neighbour in labels, f"{neighbour} should still be offered"
    assert "none" in labels and "i" in labels and "vi" in labels, (
        "the NONE and KNOB tiers belong on a 1-based field")
    surface.assert_quiet()


def test_a_zero_based_macro_field_offers_no_NONE_and_translates_on_write(
        surface):
    """`w_scale_macro` raw 0 already names macro i — there is no rest
    state to offer — and the picker's own 1-based numbering translates to
    the raw value at the write boundary and nowhere else."""
    open_the_view(surface)
    browse_and_hold(surface)
    run_for(0.05)

    matrix = surface.models.matrix
    written: list = []
    matrix.formulaWriteRequested.connect(
        lambda *args: written.append(tuple(args)))

    view = probe.named(surface.matrix_window, "matrixFormulasBand")
    view.setProperty("editingKey", "w_scale_macro")
    run_for(0.05)

    swatches = _named_all(view, "formulaMacroSwatch")
    labels = [" ".join(_texts(s)) for s in swatches]
    assert "none" not in labels, (
        "a zero-based macro field has no NONE tier")

    knob_one = next(s for s in swatches if _texts(s) == ["i"])
    tap(surface, knob_one)
    assert written == [(FORMULA_SELECTOR, 67, 0)], (
        "display i (1) must write RAW 0 for the zero-based idSWMacr")
    surface.assert_quiet()


def test_w_height_opens_a_knob_and_its_gesture_writes_deltas(surface):
    """§7 — the one continuous field gets the stock `KnobDial`, and its
    drag reaches the wire through the SAME `stepFormulaField` the ±1/±10
    buttons used: a stream of deltas, each poke landing on the dial's own
    new value. Driven by a real vertical drag, `drag_on`'s own shape."""
    open_the_view(surface)
    browse_and_hold(surface)
    run_for(0.05)

    matrix = surface.models.matrix
    written: list = []
    matrix.formulaWriteRequested.connect(
        lambda *args: written.append(tuple(args)))

    view = probe.named(surface.matrix_window, "matrixFormulasBand")
    view.setProperty("editingKey", "w_height")
    run_for(0.05)

    knob = probe.named(surface.matrix_window, "formulaHeightKnob")
    assert knob.isVisible()
    assert knob.property("value") == DEMO_RAW_CONFIG["w_height"], (
        "the dial must open ON the field's current raw value")

    cap = next(item for item in _walk(knob)
               if item.objectName() == "knobValue")
    middle = cap.mapToScene(QPointF(cap.width() / 2, cap.height() / 2))
    start = QPoint(int(middle.x()), int(middle.y()))
    QTest.mousePress(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                     start)
    # Several steps past the threshold — one jump is a single event and Qt
    # takes the grab on the second, so a lone move can be swallowed
    # (test_controls.drag_on's own reasoning). UPWARD, which raises a
    # vertical-drag control.
    for step in range(1, 5):
        QTest.mouseMove(surface.matrix_window,
                        QPoint(start.x(), start.y() - 10 * step))
        run_for(0.02)
    QTest.mouseRelease(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                       QPoint(start.x(), start.y() - 40))
    run_for(0.05)

    assert written, "the drag never reached stepFormulaField"
    assert all(w[0] == FORMULA_SELECTOR and w[1] == 42 for w in written), (
        "every poke must name the browsed formula and idHeightW")
    assert written[-1][2] > DEMO_RAW_CONFIG["w_height"], (
        "an upward drag must raise W height")
    assert written[-1][2] == knob.property("value"), (
        "each delta lands the model exactly on the dial's own value")
    surface.assert_quiet()


def test_the_structure_bar_reads_W_X_Y_and_Z_and_always_lights_BLEND(surface):
    open_the_view(surface)
    browse_and_hold(surface)
    run_for(0.05)

    bar = probe.named(surface.matrix_window, "formulaStructureBar")
    assert bar.isVisible()
    dots = _named_all(bar, "formulaStructureDot")
    # W, X, Y and Z — the four NODE dots (`objectName` is cleared on the
    # "op"/"blend" delegates' own unused copy of this Rectangle, so this
    # counts only the ones that are actually node dots). BLEND's own dot
    # carries no name — it is always lit and never a "does this
    # contribute" question the way the other four are.
    assert len(dots) == 4
    surface.assert_quiet()


def test_the_structure_bar_is_absent_before_anything_is_browsed(surface):
    open_the_view(surface)
    bar = probe.named(surface.matrix_window, "formulaStructureBar")
    assert not bar.isVisible()
    dots = _named_all(bar, "formulaStructureDot")
    assert dots == [], "nothing held yet — the bar must draw no dots at all"
    surface.assert_quiet()
