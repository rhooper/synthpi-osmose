################################################################################
# test_formulas.py — stream 19, the EaganMatrix's formulas.
#
# The fixture is a real capture, taken 2026-07-31, and it is the first one this
# project has ever had: for the whole life of the code before it, `matRefresh`
# alone returned eight streams and no formulas. Sending `ccFormSel` (CC 34)
# first is what makes the device add stream 19, and `config-dump-alpha`
# — a capture taken without it — is kept alongside as the control.
#
# What these tests are FOR is the attribution. Stream 19 does not describe the
# preset; it describes ONE formula, the one ccFormSel selected, and a preset
# holds forty-four. `Dump.formula` is a single dict keyed by id, so two
# formulas in one collection would merge with nothing to say it happened —
# the same cursor trap as ccRow/ccCol and the macro prefix, for the third time.
# The reasoning is in docs/EAGANMATRIX_FORMULAS.md.
################################################################################

import json
from pathlib import Path

import mido
import pytest

from osmose.wire import matrix_names
from osmose.wire.dump import (
    FORMULA_CONFIG_IDS,
    decode,
    formula_config,
    formula_macros,
)
from osmose.wire.haken import CC, CH_CONFIG, Stream

FIXTURE = Path(__file__).parent / "fixtures" / "config-dump-beta-formulas.json"
NO_FORMULAS = Path(__file__).parent / "fixtures" / "config-dump-alpha.json"


def _messages(path: Path) -> list[mido.Message]:
    return [mido.Message.from_bytes(b) for b in json.loads(path.read_text())]


@pytest.fixture(scope="module")
def raw():
    return _messages(FIXTURE)


@pytest.fixture(scope="module")
def analog(raw):
    return decode(raw)


# ── That the stream is there at all ───────────────────────────────────────────

def test_asking_for_a_formula_is_what_makes_the_device_send_one():
    """The two captures differ in the question, not in the preset.

    `matRefresh` on its own gives the eight streams the project has always
    seen. `ccFormSel` first and the device adds stream 19. Nothing else in the
    protocol had to change — which is why this went unfound for so long.
    """
    with_form = decode(_messages(FIXTURE))
    without = decode(_messages(NO_FORMULAS))

    assert int(Stream.FORM_POKE) in with_form.streams_seen
    assert int(Stream.FORM_POKE) not in without.streams_seen
    assert with_form.formula and not without.formula


def test_the_capture_carries_every_id_the_header_defines_exactly_once(analog):
    """Seventy-nine ids, and the header defines seventy-nine — the same
    seventy-nine, with none missing and none spare.

    This is the whole of the one-or-all argument stated as an assertion. One
    refresh is one formula's complete parameter set; forty-four of them would
    be 3,476 sData pairs and the capture is 686 MESSAGES end to end.
    """
    assert set(analog.formula) == set(matrix_names.FORMULA)
    assert len(analog.formula) == 79


def test_the_dump_names_the_formula_it_is_describing(raw, analog):
    """ccFormSel arrives on channel 16 in the message IMMEDIATELY before the
    stream opens. The device volunteers the cursor; it is not something the
    host has to remember it sent.

    Positionally, not just present: `ch16_cc[34]` alone would be satisfied by
    a ccFormSel anywhere in the burst, and where it sits is the evidence that
    it labels the stream rather than merely accompanying it.
    """
    opened = next(i for i, m in enumerate(raw)
                  if m.type == "control_change" and m.channel == CH_CONFIG
                  and m.control == int(CC.STREAM) and m.value == int(Stream.FORM_POKE))
    before = raw[opened - 1]

    assert before.type == "control_change"
    assert before.channel == CH_CONFIG
    assert before.control == int(CC.FORM_SEL)
    assert before.value == 1                      # formula A — matA is 1
    assert analog.ch16_cc[int(CC.FORM_SEL)] == 1


# ── What it says about "fixture beta" ─────────────────────────────────────────

def test_the_selected_formula_is_one_the_patch_actually_uses(analog):
    """ccFormSel 1 is formula A, and a cell holding 1 means formula A —
    `CellValue.FORMULA_A`, and the header's own `cpyA = 1 /*matA*/`. Direct1
    into the second filter's frequency is where "fixture beta" puts it."""
    assert analog.cells[(13, 16)].value == 1


def test_the_patch_names_eleven_of_the_forty_four_formulas(analog):
    """Which is what a full picture would cost: eleven refreshes, not
    forty-four and not one. The cells are already cached, so the list of
    formulas worth asking for is known before the first request goes out."""
    used = sorted({c.value for c in analog.cells.values() if 1 <= c.value <= 44})
    assert used == list(range(1, 12))             # A..K


def test_stream_nineteen_names_the_macros_a_formula_uses(analog):
    """THE PRIZE. Nothing else in the protocol states this.

    Formula A of "fixture beta" drives its Y and Z components from macro i, and
    its X from no macro at all. Macro i is the one the preset's control text
    calls `cutoff`, and formula A is wired to a filter FREQUENCY — the two
    independent statements agree, which is the cross-check.
    """
    assert analog.formula[27] == 0                # idXMacr — none
    assert analog.formula[28] == 1                # idYMacr — macro i
    assert analog.formula[29] == 1                # idZMacr — macro i

    assert matrix_names.macro_label(analog.formula[27]) == "none"
    assert matrix_names.macro_label(analog.formula[28]) == "i"
    assert analog.macro_names[0].startswith("i=cutoff")


def test_the_three_macro_ids_read_as_one_answer(analog):
    """`formula_macros` is those three ids by the name of the component each
    drives, so a caller does not have to remember that 27 is X.

    It takes ONE formula — `dump.formula`, or an entry of `dump.formulas` —
    because that is what stream 19 describes. The numbers come back rather than
    the words: naming is a reading, and `matrix_names.macro_label` is where the
    header's "0 none, 1..90 = i..vi, m7..m90" lives.
    """
    assert formula_macros(analog.formula) == {"X": 0, "Y": 1, "Z": 1}
    assert formula_macros(analog.formulas[1]) == formula_macros(analog.formula)
    assert ({axis: matrix_names.macro_label(n)
             for axis, n in formula_macros(analog.formula).items()}
            == {"X": "none", "Y": "i", "Z": "i"})

    # An id the block does not carry is absent rather than zero: "no macro" and
    # "the device did not say" are different answers, and 0 already means the
    # first of them.
    assert formula_macros({}) == {}
    assert formula_macros({28: 7}) == {"Y": 7}
    assert matrix_names.macro_label(7) == "m7", "the extended macros keep their own"


def test_the_config_ids_read_as_one_answer(analog):
    """`formula_config` beside `formula_macros` — the operator, the blend
    state, W's own drive chain and each axis's own multiplier, off the
    generated `beta` capture — composed to the shape §3/§4 of
    docs/EAGANMATRIX_FORMULAS.md read by hand off a real one.

    Every number here is what that document's own id table reads for the
    same shape, and what scripts/gen_test_fixtures.py's FORMULA_A puts in: id 38 (idFormOp) is 0, id 39 (idBlend) is 3, id 40 (idSgW) is 0,
    id 41 (idMultW) is 4, id 42 (idHeightW) is 0, id 1/2/3 (idMultX/Y/Z) are
    3/4/4 — so a decode that disagrees with this table disagrees with a
    reading already checked against the preset's own control text.

    ...and, since 2026-08-06, id 13 (idNegW) is 0, id 50 (idShapeW) is 0,
    id 66 (idScaleW) is 0, id 67 (idSWMacr) is 0, id 68 (idBlMacForm) is 4 —
    the same document's table, extended by Part A of
    docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md.
    """
    assert formula_config(analog.formula) == {
        "operator": 0, "blend": 3, "blend_macro": 4,
        "w_shape": 0, "w_shape_accessory": 0, "w_height": 0, "w_negative": 0,
        "w_multiplier": 4, "x_multiplier": 3, "y_multiplier": 4,
        "z_multiplier": 4, "w_scale": 0, "w_scale_macro": 0,
    }
    assert formula_config(analog.formulas[1]) == formula_config(analog.formula)

    # This is the GENERIC per-id lookup (`formula_value_name`), which knows
    # nothing about `idShapeW`'s context-dependence or `idSWMacr`/
    # `idBlMacForm`'s zero-based shift — those live one layer up, in
    # `patch_points._formula_w_shape_accessory`/`_formula_macro`, and
    # `test_formula_read.py` is where THEIR readings are checked. Every id
    # this generic lookup has no vocabulary for falls back to its own digit,
    # which is why `w_negative`/`w_shape_accessory`/`w_scale_macro`/
    # `blend_macro` read as plain numbers here.
    named = {key: matrix_names.formula_value_name(FORMULA_CONFIG_IDS[key], value)
             for key, value in formula_config(analog.formula).items()}
    assert named == {
        "operator": "fAdd", "blend": "psMacro", "blend_macro": "4",
        "w_shape": "wSgConstant", "w_shape_accessory": "0",
        "w_height": "0", "w_negative": "0",
        "w_multiplier": "m10p0", "x_multiplier": "m1p0",
        "y_multiplier": "m10p0", "z_multiplier": "m10p0",
        "w_scale": "wNone", "w_scale_macro": "0",
    }

    # Absent, not zero — the same discipline `formula_macros` already keeps,
    # and load-bearing here because 0 is itself `fAdd`/`wSgConstant`/`m0p001`.
    assert formula_config({}) == {}
    assert formula_config({39: 3}) == {"blend": 3}


def test_this_capture_cannot_settle_the_extended_macros(analog):
    """And saying so is the point. Formula A uses macro i, which the control
    text already named; m7..m90 would have to come from one of the other ten
    formulas, and one refresh carries one formula. The capture is evidence
    that the QUESTION is answerable, not an answer.

    Meanwhile every extended macro sits at its rest value — MSB 64, LSB 0,
    the header's `zero14` — so the values cannot distinguish a macro that is
    wired from one that has never been used. That is why stream 19 matters.
    """
    assert {analog.formula[i] for i in matrix_names.FORMULA_XYZ_MACRO_IDS} <= {0, 1}

    extended = [k for k in analog.ch1_cc if k in set(range(40, 64)) | set(range(102, 120))]
    assert extended and {analog.ch1_cc[k] for k in extended} == {64}
    assert set(analog.macro_lsb.values()) == {0}


def test_the_formula_reads_as_something_coherent(analog):
    """Named rather than numbered, formula A is W+X+Y+Z with W and X flat and
    Y and Z both on macro i — a filter sweep, under the knob the preset
    labels `cutoff`. If the id table were off by one this would read as
    nonsense, which is the only real check available on a table this size."""
    named = {matrix_names.FORMULA[i]: matrix_names.formula_value_name(i, v)
             for i, v in analog.formula.items()}

    assert named["idFormOp"] == "fAdd"            # W+X+Y+Z
    assert named["idSgW"] == "wSgConstant"        # W is the constant 1...
    assert analog.formula[42] == 0                # ...at height 0.00, so W is nothing
    assert analog.formula[45] == analog.formula[46] == 0   # X spans 0 to 0 as well
    assert analog.formula[52] == 96               # Y ends at 0.96
    assert named["idMultY"] == "m10p0"            # ...times ten
    assert named["idTransZ"] == "yzSquared"
    assert named["idAncOp"] == "aMul" and analog.formula[57] == 3   # a1p0 — a no-op
    assert named["idBlend"] == "psMacro"


# ── The cursor, and what the decoder does not keep ────────────────────────────

def test_the_device_sends_the_ids_in_an_order_that_would_be_legal_to_write_back(raw):
    """The header states precedence rules — idNegW has "no effect until
    idHeightW received", idSgW "must precede idHeightW" — and the device's own
    transmission order satisfies every one of them.

    So the wire order IS a valid write order, and it is the only one known to
    be. `Dump.formula` preserves it incidentally, because a dict keeps
    insertion order; nothing else does, and this is what says so.
    """
    stream, order = None, []
    for message in raw:
        if (message.type == "control_change" and message.channel == CH_CONFIG
                and message.control == int(CC.STREAM)):
            stream = None if message.value == int(Stream.STREAM_END) else message.value
        elif message.type == "polytouch" and message.channel == CH_CONFIG and stream == 19:
            order.append(message.note)

    at = {poke_id: i for i, poke_id in enumerate(order)}
    precedes = [(40, 42), (13, 42), (14, 73),     # idSgW/idNegW before the heights
                (15, 45), (17, 46), (19, 51), (21, 52), (23, 58), (25, 59),
                (66, 67), (39, 68)]               # a scaler before its accessory
    for first, second in precedes:
        assert at[first] < at[second], f"id {first} came after id {second}"

    assert list(decode(raw).formula) == order


def block(selector: int | None, form_op: int, y_macro: int | None):
    """One formula, announced the way the device announces it: `ccFormSel`, then
    `ccStream 19`, then the pairs, then `s_StreamEnd`.

    `y_macro=None` OMITS id 28 rather than sending zero, which is what lets a
    caller build two blocks whose id sets differ. Two blocks stating the same
    ids cannot tell a decoder that resets `dump.formula` from one that merges
    every formula into it — see `test_the_SINGLE_VIEW_is_reset_when_the
    _selector_moves`, which is the test that needs the asymmetry.
    """
    messages = []
    if selector is not None:
        messages.append(mido.Message("control_change", channel=CH_CONFIG,
                                     control=int(CC.FORM_SEL), value=selector))
    pokes = [mido.Message("polytouch", channel=CH_CONFIG, note=38,
                          value=form_op)]
    if y_macro is not None:
        pokes.append(mido.Message("polytouch", channel=CH_CONFIG, note=28,
                                  value=y_macro))
    return messages + [
        mido.Message("control_change", channel=CH_CONFIG,
                     control=int(CC.STREAM), value=int(Stream.FORM_POKE)),
        *pokes,
        mido.Message("control_change", channel=CH_CONFIG,
                     control=int(CC.STREAM), value=int(Stream.STREAM_END))]


def test_two_formulas_in_one_collection_are_kept_apart():
    """WHAT THE CURSOR IS FOR, and this test used to assert the opposite.

    `Dump.formula` is one dict keyed by id and every formula pokes the same
    seventy-nine ids, so two of them accumulating into it kept the last value
    of each and read as one coherent formula — with `ch16_cc[34]` keeping only
    the last selector, so nothing anywhere said a first had existed. It was the
    ccRow/ccCol trap and the macro-prefix trap a third time, and it did not
    bite only because nothing swept ccFormSel yet.

    `formulas` is keyed by the selector the device itself announces, exactly as
    `cells` is keyed by (row, col).
    """
    kept = decode(block(1, 0, 1) + block(2, 4, 37))

    assert kept.formulas == {1: {38: 0, 28: 1}, 2: {38: 4, 28: 37}}
    assert kept.formulas[1][28] == 1, "formula A said macro i, and it survives"
    assert kept.formula == {38: 4, 28: 37}, "the single view is the LAST block"
    assert kept.ch16_cc[int(CC.FORM_SEL)] == 2


def test_the_SINGLE_VIEW_is_reset_when_the_selector_moves():
    """The half above cannot see, because both its blocks state the same ids.

    MEASURED 2026-08-03: `decode`'s reset of `dump.formula` on a selector
    change removed — every formula merging into one dict, exactly the fault the
    test above describes — and NOTHING in the repository failed. The reason is
    fixture symmetry: `block(1, 0, 1)` and `block(2, 4, 37)` state the SAME two
    ids, so a merged dict is byte-identical to a reset one. The `formulas` half
    of that test is defended by a different line (`setdefault`), which is why
    it looked covered.

    So the second block here states a STRICT SUBSET — id 38 and not id 28. A
    decoder that carries the dict over answers `{38: 4, 28: 1}` for formula B,
    with formula A's macro showing through and nothing saying so; one that
    resets answers `{38: 4}`.

    THE ASYMMETRY IS THE WHOLE FIXTURE. Two blocks stating identical id sets
    cannot distinguish these, whatever they assert about the values.
    """
    kept = decode(block(1, 0, 1) + block(2, 4, y_macro=None))

    assert kept.formula == {38: 4}, (
        "formula B's single view carried an id only formula A stated — the "
        "selector change did not reset it")
    assert kept.formulas == {1: {38: 0, 28: 1}, 2: {38: 4}}, (
        "and the keyed view must still hold A's id 28 under A")


def test_the_capture_files_its_formula_under_the_selector_it_announced(analog):
    """One refresh carries one formula, and the device says which. All 79 ids
    land under 1 — formula A, which is the one "fixture beta" was asked for."""
    assert sorted(analog.formulas) == [1]
    assert analog.formulas[1] == analog.formula
    assert len(analog.formulas[1]) == 79


def test_the_selector_is_a_cursor_and_persists_between_messages(analog):
    """Like ccRow and ccCol, and unlike a field of the stream. It arrives once,
    before the stream opens, and everything after it belongs to that formula
    until something says otherwise — including across the other streams a dump
    interleaves between them. The capture cannot show this, since it holds one
    formula and one selector; only a second block with no selector of its own
    can."""
    later = decode(block(3, 7, 2)
                   + [mido.Message("control_change", channel=CH_CONFIG,
                                   control=int(CC.STREAM), value=int(Stream.MAT_POKE)),
                      mido.Message("polytouch", channel=CH_CONFIG, note=62, value=3)]
                   + block(None, 9, 4))         # no new ccFormSel — still formula 3

    assert sorted(later.formulas) == [3]
    assert later.formulas[3] == {38: 9, 28: 4}, "the second block is formula 3 too"
    assert later.matrix == {62: 3}


def test_a_formula_nobody_attributed_is_still_kept():
    """No ccFormSel — which is every capture taken before 2026-07-31, since
    asking without one returns no stream 19 at all. The pairs are not thrown
    away for want of a label; they simply cannot be filed under one, and
    `formulas` says as much by being empty."""
    orphan = decode(block(None, 4, 37))

    assert orphan.formula == {38: 4, 28: 37}
    assert orphan.formulas == {}


def test_the_formulas_survive_the_snapshot_keyed_by_the_selector(analog):
    """`snapshot_from_dump` has carried a `formula` key since before the stream
    existed, so caching started the moment the device began sending one — no
    migration. `formulas` is the addition, and the integer-key coercion applies
    on BOTH of its levels: JSON returns `{"1": {"38": 0}}`, and a reader that
    coerced only the outer one would hold a dict that looks right in a debugger
    and answers nothing to `block[38]`.
    """
    from osmose.core.state import dump_from_snapshot, snapshot_from_dump

    back = dump_from_snapshot(json.loads(json.dumps(snapshot_from_dump(analog))))

    assert back.formula == analog.formula
    assert back.formulas == analog.formulas
    assert all(isinstance(k, int) for k in back.formula)
    assert all(isinstance(sel, int) for sel in back.formulas)
    assert all(isinstance(k, int) for block in back.formulas.values() for k in block)
    assert back.formulas[1][38] == 0
    assert back.ch16_cc[int(CC.FORM_SEL)] == 1


def test_a_snapshot_written_before_the_selector_was_kept_still_loads():
    """The presets cached between the discovery and this change carry a
    `formula` and no `formulas`. They read as an unattributed formula, which is
    exactly what they are — `ch16_cc["34"]` is the only clue those rows have,
    and it is still there."""
    from osmose.core.state import dump_from_snapshot

    old = dump_from_snapshot({"formula": {"38": 0}, "ch16_cc": {"34": 1}})
    assert old.formula == {38: 0}
    assert old.formulas == {}
    assert old.ch16_cc[int(CC.FORM_SEL)] == 1


def test_what_one_cached_formula_costs():
    """~570 bytes of JSON on a snapshot the notes put at ~4.3 KB, so 13% for
    one formula and rather more than double for the eleven "fixture beta"
    references. Asserted loosely — this is a budget, not a checksum."""
    analog = decode(_messages(FIXTURE))
    encoded = json.dumps({str(k): v for k, v in analog.formula.items()},
                         separators=(",", ":"))
    assert 500 < len(encoded) < 700


# ── The generated tables ──────────────────────────────────────────────────────

def test_the_value_words_are_only_claimed_where_the_header_is_complete():
    """The suppressed ids are the interesting half of the table.

    idInitZ has cRelative and cReleaseF both at 3; idShapeW has wLastTap and
    wPulseEnd both at 3; idAncVal is dense only to 9 and then sparse. A
    lookup on any of them falls back to the digits, because a digit is honest
    and a wrong word is not.
    """
    assert matrix_names.formula_value_name(6, 3) == "3"       # idInitZ
    assert matrix_names.formula_value_name(50, 3) == "3"      # idShapeW
    assert matrix_names.formula_value_name(101, 15) == "15"   # idAncVal2
    assert matrix_names.formula_value_name(117, 25) == "25"   # idSgM

    assert matrix_names.formula_value_name(38, 3) == "fPairMul"
    assert matrix_names.formula_value_name(62, 2) == "yzSquared"   # aliased to 55
    assert matrix_names.formula_value_name(56, 12) == "aCross"     # aliased to 100
    assert matrix_names.formula_value_name(1, 3) == "m1p0"         # aliased to 41
    assert matrix_names.formula_value_name(42, 99) == "99"         # a plain height


def test_the_macro_ids_are_the_three_with_a_settled_base():
    """1 is macro i and 7 is macro m7 — the extended macros keep their own
    numbers, which is the check that the numbering is the intended one.

    idSWMacr and idBlMacForm name macros too and are deliberately absent:
    the header gives their range as "0..95" against these three's "0 none, or
    1..96", so their base differs and which way is unproven. A table that
    guessed would be wrong by one for every macro it named.
    """
    assert matrix_names.FORMULA_XYZ_MACRO_IDS == (27, 28, 29)
    assert 67 not in matrix_names.FORMULA_XYZ_MACRO_IDS
    assert 68 not in matrix_names.FORMULA_XYZ_MACRO_IDS

    assert matrix_names.macro_label(0) == "none"
    assert matrix_names.macro_label(1) == "i"
    assert matrix_names.macro_label(6) == "vi"
    assert matrix_names.macro_label(7) == "m7"
    assert matrix_names.macro_label(90) == "m90"


def test_the_two_id_tables_still_disagree_where_they_should():
    """Six is idInitZ in a formula and idPrio in the matrix. Reading stream 19
    with the matrix table produces confident nonsense, which is the reason
    the generator locates the two blocks by their section banners."""
    assert matrix_names.FORMULA[6] == "idInitZ"
    assert matrix_names.MATRIX[6] == "idPrio"
