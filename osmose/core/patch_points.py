################################################################################
# patch_points.py — the EaganMatrix's own wiring, arranged to be read.
#
# `core/matrix_view.py` beside this reads the matrix's CONFIGURATION — the ~72
# stream-20 pokes that say how many voices, which bank types, what the pedals
# do. This reads the PATCH: what is actually plugged into what. They are two
# different things with almost the same name, and the header is the reason —
# `s_Mat_Poke` is "global/preset matrix configuration" and the grid is
# `ccRow`/`ccCol`/`ccMatVal`, which is not in a stream at all.
#
# Pure and Qt-free, like `ribbon.py` and `matrix_view.py`. It turns
# `Dump.cells` into something a delegate can render and knows nothing about how
# it is drawn.
#
# ─── WHY A WINDOW AND NOT A GRID ─────────────────────────────────────────────
#
# 17 rows x 61 columns is 1,037 cells. At panel width that is 20px a column,
# under the 28px finger minimum and unreadable besides, so the page shows a
# WINDOW on the matrix and the badge above it is what moves the window.
#
# ...and the rows shown are the rows the PRESET USES, not all seventeen. That is
# the opposite decision from `ribbon.py`, which is always sixty-one stripes
# whatever the patch does, and the two are right for different reasons: the
# badge is a SILHOUETTE and only means anything if it is comparable between
# presets, where the grid is a thing you read one preset at a time and eleven
# empty rows are eleven rows of nothing pushing the twelfth off the panel.
# A typical preset uses five to eight of the seventeen.
#
# ─── WHAT "USED" MEANS, AND WHY IT IS NOT "IN THE WINDOW" ────────────────────
#
# A row is used if it carries a connection ANYWHERE in the matrix, not just in
# the visible columns. Otherwise the set of rows changes as the window slides,
# and a grid whose axes move while you scroll is one you cannot read — the cell
# under your finger would be a different row after the drag than before it.
################################################################################

import re
from dataclasses import dataclass
from itertools import pairwise

from ..wire import haken, haken_header, matrix_names
from ..wire.dump import FORMULA_CONFIG_IDS, FORMULA_MACRO_AXES, Cell
from . import config_fields
from .ribbon import COLUMNS, SECTION_OF

#: `ccRow` runs 0..16.
ROWS = len(haken.MATRIX_ROWS)

#: How many columns the window shows at once. Twelve at 1272px leaves ~96px a
#: cell beside a 118px row-name column, which clears the finger minimum on the
#: axis that matters — a cell is wide and short, and a fingertip landing in a
#: 96x28 target is unambiguous about which COLUMN it meant.
#:
#: STILL TWELVE AT THE WIDER MODAL, and that is a decision. The 2026-08-03
#: geometry would pay for thirteen at ~85px each; the extra column buys one
#: more destination in view and costs every cell 11px of the dimension a
#: fingertip is least sure about. A matrix is read by SHAPE, and the shape does
#: not change much between twelve columns and thirteen.
WINDOW = 12

#: How many source rows the grid can draw at once. NINE since 2026-08-07
#: (docs/superpowers/specs/archive/2026-08-07-matrix-window-declutter-design.md),
#: bought by decluttering the matrix window's own chrome rather than by any
#: change to the panel or the window: `MatrixPage.qml`'s header shrank
#: 52 -> 36 (the bank/preset text, the category word and the ★ all left it,
#: and RESET/HELP/VERIFY/PARK/ADD moved to `MatrixPointBand`'s own cluster
#: and the grid's own SOURCE header), which frees 16px, and the SOURCE
#: header itself grew 20 -> 28 to hold the new ADD chip, which spends 8 —
#: net +8, exactly a ninth 28px row with zero slack. See
#: `MatrixEditor.qml`'s own header for the full arithmetic (360, not 324).
#:
#: EIGHT UNTIL THIS DATE, and SIX until 2026-08-03, SEVEN later the same
#: day: the seventh row came from the provenance footer leaving for the
#: INFO view, the modal's insets tightening and a taller panel; the eighth
#: was the interaction redesign paying out — STEP and SET VALUE left the
#: selected-point band (the cell itself opens the picker now). A typical
#: preset uses five to eight of the seventeen sources, so the ninth row is
#: the difference between "most presets fit" and "almost every preset fits
#: without scrolling".
#:
#: A preset using more scrolls to the rest — `_rows_to_draw` returns every
#: used row, and this number is only how many are on screen at once.
VISIBLE_ROWS = 9


@dataclass(frozen=True)
class CellIntent:
    """What ONE EDIT CLAIMED about a patch point, and what it left alone.

    ─── AN EDIT DOES NOT ASSERT A WHOLE CELL, AND A TEST PROVED IT ──────────

    The engine held a bare `bool` per address while the mute was the only thing
    writable, and widening that to a whole `Cell` looked like the obvious
    generalisation. It is not: `test_a_dump_that_agrees_CONFIRMS` failed at
    once, because muting a cell whose VALUE has never been read means guessing
    zero for the value — and then the dump comes back saying `formula X, muted`
    and the verify calls it a DISAGREEMENT. The device did exactly what it was
    asked; the expectation had invented a second claim nobody made.

    So an intent carries the cell it predicts AND the fields it is entitled to
    be judged on:

      mute / unmute   claims `muted`. `matSetMute` explicitly does not touch
                      what the cell holds, so the value is carried along to be
                      DRAWN and never to be checked.
      set a value     claims `value` AND `muted`. `haken.set_cell` states both
                      in the same batch, on purpose — whether a bare `ccMatVal`
                      clears the flag is unmeasured, so the write is made total.
      step            claims NOTHING unless the cell is a fractional constant.
                      `ccTask` 88/89 is the DEVICE'S arithmetic: the one
                      measurement is 0.2000 -> 0.2100, one hundredth on one
                      value class, which says nothing about what a step does to
                      a formula letter or a whole constant. Predicting the
                      measured case and staying silent on the rest is the
                      difference between a readback that means something and
                      one that reports `confirmed` against a value nobody
                      checked.

    `value` and the two decimal digits are ONE claim, not three — they are one
    reading (`0.2000` is `matDec` with `dec_hi` 20), and a comparison that
    could pass on the value while the digits differed would confirm the wrong
    number.
    """

    cell: Cell
    #: Subset of {"value", "muted"}. Empty means *something was asked for and
    #: nothing about the result can be predicted* — which is a real state and
    #: the honest one for a step.
    claims: frozenset = frozenset()

    def agrees_with(self, actual: Cell | None) -> bool:
        """Does what came back satisfy every field this edit claimed?

        A cell the dump never mentioned is an EMPTY cell and not a missing
        answer — the device transmits only the points that are wired, so
        absence is `matNC` and is a perfectly good reading of a deleted
        connection.

        AN INTENT CLAIMING NOTHING ALWAYS AGREES, and that is deliberate rather
        than a loophole: it made no assertion, so there is nothing for a dump
        to contradict. What it is NOT is a confirmation — see `checked`, which
        is how the panel says how many points were actually judged.
        """
        actual = actual or Cell(value=0)
        if "value" in self.claims and (
                actual.value != self.cell.value
                or actual.dec_hi != self.cell.dec_hi
                or actual.dec_lo != self.cell.dec_lo):
            return False
        # SIM103 wants the LAST of these guards written as `return not
        # (...)`. Refused: they are a list of claims, each judged the same
        # way, and one of them written inside-out is how a reader stops
        # seeing that adding a third claim means adding a third guard.
        if "muted" in self.claims and actual.muted != self.cell.muted:  # noqa: SIM103
            return False
        return True

    @property
    def checked(self) -> bool:
        """Whether a readback can judge this at all."""
        return bool(self.claims)


def cells_from_pending(pending) -> dict[tuple[int, int], Cell]:
    """`PatchWrite.pending` back into cells the rest of this module understands.

    `((row, col, value, muted, dec_hi, dec_lo), ...)` — flat tuples, because
    the event crosses from the core to the surface and an event carrying
    `Cell`s would put a `wire` type in the surface's hands.

    IT LIVES HERE AND NOT IN THE MODEL BECAUSE OF THE LAYERING, and the layer
    test is what said so: `osmose.qt` may reach `osmose.core` and may not reach
    `osmose.wire`, so a model importing `Cell` to rebuild these is a violation
    the moment it is written. That is the rule doing its job — the tuple shape
    is a fact about `PatchWrite`, which is core's, so the reader of it is core's
    too.
    """
    return {(int(row), int(col)): Cell(value=int(value), muted=bool(muted),
                                       dec_hi=int(dec_hi), dec_lo=int(dec_lo))
            for row, col, value, muted, dec_hi, dec_lo in pending}


def stepped(cell: Cell, step: int) -> CellIntent:
    """What a `ccTask` 88/89 step is expected to make of `cell`.

    MEASURED FOR ONE VALUE CLASS AND ONE ONLY. `probe_matrix_write.py nudge`
    moved `BankA -> B1` from 0.2000 to 0.2100 on 2026-08-02 and the inverse put
    it back — a fractional constant, one hundredth, which is `dec_hi` by one.
    Everything else the firmware might do to a step is unobserved, so this
    predicts the decimal and claims nothing anywhere else.

    The prediction is CLAMPED rather than wrapped, because a clamp that turns
    out wrong shows up as a disagreement at the ends and a wrap that turns out
    wrong shows up as a value on the far side of the range — and the first is
    the one somebody reads as "the step stopped", which is what it looks like
    if the firmware clamps too.
    """
    if cell.value != int(haken.CellValue.DECIMAL):
        return CellIntent(cell=cell, claims=frozenset())
    dec_hi = max(0, min(99, cell.dec_hi + (1 if step > 0 else -1)))
    return CellIntent(cell=Cell(value=cell.value, muted=cell.muted,
                                dec_hi=dec_hi, dec_lo=cell.dec_lo),
                      claims=frozenset({"value"}))


@dataclass(frozen=True)
class Point:
    """One patch point, named.

    `value` is `ccMatVal` with the mute bit already off, exactly as `Cell`
    carries it — the mute is a separate field here for the same reason it is
    there, and see `haken.CELL_MUTE_BIT` for why the two directions of that one
    fact are not the same message.
    """

    row: int
    col: int
    value: int
    muted: bool = False
    dec_hi: int = 0
    dec_lo: int = 0

    @property
    def source(self) -> str:
        return haken.row_name(self.row)

    @property
    def target(self) -> str:
        return haken.col_name(self.col)

    # ── WHAT THE ROW AND THE COLUMN ARE, IN HAKEN'S OWN WORDS ────────────
    #
    # `OscFilF1` is a name that fits in a 96px cell and says nothing to
    # anybody who has not read the header. There is no hover on this panel and
    # no manual, so a name nobody can expand is a name nobody can look up —
    # and the vendor annotates every one of the seventeen rows and sixty-one
    # columns, which makes the answer a transcription rather than a guess.
    #
    # ALWAYS SHOWN AND NEVER A GESTURE. A tooltip is a thing you have to know
    # to ask for, and this panel has already recorded what that costs: the
    # empty state promised READING and was believed. The selected point is one
    # cell and there is room under it for what its two axes are, so the
    # explanation is simply on screen for whatever is selected.

    @property
    def source_note(self) -> str:
        return haken.row_note(self.row)

    @property
    def target_note(self) -> str:
        return haken.col_note(self.col)

    @property
    def section(self) -> str:
        """Which of the matrix's five sections the TARGET is in.

        Off the same table the badge is coloured from (`ribbon.SECTION_OF`), so
        a column is the same colour in the badge and in the grid. A column
        outside 0..60 cannot happen from a decode — `ccCol` is 7-bit and the
        table covers 0..60 — but a `Point` can be built by hand, so it answers
        `separator` rather than raising.
        """
        if 0 <= self.col < COLUMNS:
            return SECTION_OF[self.col]
        return "separator"

    @property
    def decimal(self) -> float:
        return self.dec_hi / 100 + self.dec_lo / 10000

    @property
    def reading(self) -> str:
        """What the cell holds, in the header's own vocabulary. See `value_name`."""
        return value_name(self.value, self.dec_hi, self.dec_lo)

    @property
    def brief(self) -> str:
        """The same thing at cell size: `A`, `X`, `.40`, `2`.

        A 92px cell cannot hold "formula A" and does not need to — the long form
        is on the selected-point band underneath, one tap away, and the grid's
        job is the SHAPE of the patch rather than its detail.
        """
        return short_value_name(self.value, self.dec_hi, self.dec_lo)

    @property
    def kind(self) -> str:
        """`none`, `formula`, `formula_prime`, `axis`, `decimal`, `constant`
        or `power`.

        What the value IS rather than what it says, for anything colouring or
        grouping by it. Named rather than derived at each call site because the
        ranges are the sort of thing that gets written down slightly differently
        the second time — 45..48 is four values and it is easy to type three.

        THE TWO FORMULA BANKS ARE TWO KINDS as of 2026-08-03 ("give slightly
        different colors to every letter and prime"): A'..V' is a SEPARATE
        bank and not a decoration — it arrived at firmware 10.30, which is
        exactly why the 529 vendor archives encode every value above 22
        twenty-two low — so anything grouping by kind can now tell the banks
        apart the way `value_name` always has with the prime glyph.
        """
        return value_kind(self.value)


def value_kind(value: int) -> str:
    """Which family of `CellValue` this is. See `Point.kind`."""
    if value == int(haken.CellValue.NONE):
        return "none"
    if 1 <= value <= int(haken.CellValue.FORMULA_V):
        return "formula"
    if value <= int(haken.CellValue.FORMULA_V_PRIME):
        return "formula_prime"
    if int(haken.CellValue.W) <= value <= int(haken.CellValue.Z_SQUARED):
        return "axis"
    if value == int(haken.CellValue.DECIMAL):
        return "decimal"
    if int(haken.CellValue.ONE) <= value <= int(haken.CellValue.NINE):
        return "constant"
    if value in (int(haken.CellValue.SQUARE), int(haken.CellValue.CUBE)):
        return "power"
    return "unknown"


def value_name(value: int, dec_hi: int = 0, dec_lo: int = 0) -> str:
    """What one `ccMatVal` holds, spelt out.

    The formula range is two banks of twenty-two — A..V then A'..V' — and the
    prime is not decoration: `docs/HAKEN_ARCHIVE_CORPUS.md` records that the
    vendor's own archive format predates the second bank, so every archived
    value above 22 is 22 low. Anything printing a formula letter without the
    prime is throwing away the half of the number that says which bank.

    An out-of-range value answers `value 61` rather than raising, because 61..63
    are reachable on a 7-bit wire and are in no `matXxx` the header defines —
    seeing one is a finding.
    """
    if value == int(haken.CellValue.NONE):
        return "—"
    if value == int(haken.CellValue.DECIMAL):
        return f"{dec_hi / 100 + dec_lo / 10000:.4f}"
    if 1 <= value <= 22:
        return f"formula {chr(ord('A') + value - 1)}"
    if 23 <= value <= 44:
        return f"formula {chr(ord('A') + value - 23)}'"
    if 45 <= value <= 48:
        return ("W (gated)", "X (pitch)", "Y", "Z squared")[value - 45]
    if 50 <= value <= 58:
        return str(value - 49)
    if value == int(haken.CellValue.SQUARE):
        return "row squared"
    if value == int(haken.CellValue.CUBE):
        return "row cubed"
    return f"value {value}"


def short_value_name(value: int, dec_hi: int = 0, dec_lo: int = 0) -> str:
    """The same value at cell width. See `Point.brief`."""
    if value == int(haken.CellValue.NONE):
        return ""
    if value == int(haken.CellValue.DECIMAL):
        # Two digits, no leading zero: `.40` reads as a fraction at 11px where
        # `0.4000` reads as a column of noise twelve cells wide.
        return f".{round((dec_hi / 100 + dec_lo / 10000) * 100):02d}"
    if 1 <= value <= 22:
        return chr(ord("A") + value - 1)
    if 23 <= value <= 44:
        return chr(ord("A") + value - 23) + "'"
    if 45 <= value <= 48:
        return ("W", "X", "Y", "Z²")[value - 45]
    if 50 <= value <= 58:
        return str(value - 49)
    if value == int(haken.CellValue.SQUARE):
        return "r²"
    if value == int(haken.CellValue.CUBE):
        return "r³"
    return f"?{value}"


# ── What a formula IS, once the instrument has been asked ────────────────────
#
# A cell says `formula E` and stops there. Stream 19 says what E computes, and
# this instrument sends it only for the ONE formula `ccFormSel` selected — so
# everything below is about keeping "the block that arrived" and "the block for
# the cell you are reading" from being confused, which is the single way this
# readout can be wrong while looking right.


def formula_selector(value: int) -> int:
    """The formula a `ccMatVal` NAMES, or 0 for a cell that names none.

    THE CELL'S VALUE **IS** THE SELECTOR — 1..22 are `matA`..`matV` and 23..44
    are the primed bank, which is the numbering `ccFormSel` takes and the one
    `ccFormCopy` anchors (`cpyA = 1 /*matA*/`). `probe_formula.py` refuses to
    write into a formula the loaded patch uses on exactly this identity, and it
    is stated as a function rather than a `1 <= v <= 44` at each call site
    because the two banks are the sort of range that gets typed slightly
    differently the second time.

    0 IS "NAMES NO FORMULA" AND IS NEVER A FORMULA NUMBER. Selector 0 read back
    as 1 in the sweep that would have settled it, with the cursor already at 1
    — so *"0 means 1"* and *"0 was ignored"* are the same observation and
    nothing anywhere may depend on either.
    """
    return value if 1 <= value <= int(haken.CellValue.FORMULA_V_PRIME) else 0


#: `idFormOp`'s five values with the expression each computes — the
#: header's own trailing comment on each enumerator (HakenMidi.h 10.52:
#: 1016-1020), READ from the reader's derived copy at import rather than
#: transcribed here; `matrix_names.FORMULA_VALUES` carries the NAMES the
#: same way. Keyed by the name rather than the number so a header that
#: renumbers `idFormOp`'s values cannot silently point an expression at the
#: wrong one; the second assert is what would catch it drifting the other
#: way, a name this table does not have. The first is what makes the
#: expression safe to draw: five bare formulas over W, X, Y and Z, never a
#: sentence.
FORMULA_OPERATOR_EXPRESSIONS: dict[str, str] = {
    e.name: e.note for e in haken_header.children("idFormOp")}
assert all(re.fullmatch(r"[WXYZ()+*]+", expr)
           for expr in FORMULA_OPERATOR_EXPRESSIONS.values()), \
    "an idFormOp gloss is not a bare expression over W, X, Y and Z"
assert (set(FORMULA_OPERATOR_EXPRESSIONS)
        == set(matrix_names.FORMULA_VALUES[FORMULA_CONFIG_IDS["operator"]].values())), \
    "idFormOp's names and its expressions have drifted apart"


def _pretty_expression(expression: str) -> str:
    """`W*(X+Y+Z)` -> `W × (X + Y + Z)` — the header's own expression, spaced
    for a chip a finger reads at arm's length. A derivation, not a second
    table: the operator's englishified labels below reuse
    `FORMULA_OPERATOR_EXPRESSIONS` rather than restating it, exactly as the
    identity line already does (design §3a — "this is not a new translation,
    it is reusing one this file already computed")."""
    return expression.replace("*", " × ").replace("+", " + ")


#: The four multiplier ids share ONE vocabulary in the header (its
#: `FormMults` define, HakenMidi.h:1071) so they share one English table
#: here, checked against that define below. `mavail` is NOT an eighth
#: magnitude: the header marks it as the spare last slot of a 3-bit field
#: and the define gives it the SAME multiplier as `m1p0` — "× 1 (spare)"
#: states that plainly rather than implying a distinct value that does not
#: exist (design §3b).
_MULTIPLIER_ENGLISH: dict[int, str] = {
    0: "× 0.001", 1: "× 0.01", 2: "× 0.1", 3: "× 1",
    4: "× 10", 5: "× 100", 6: "× 1000", 7: "× 1 (spare)",
}
_FORM_MULTS = [float(x) for x in haken_header.define("FormMults").split(",")]
assert _FORM_MULTS == [0.001, 0.01, 0.1, 1, 10, 100, 1000, 1], \
    "the header's FormMults and the English multiplier table disagree"

#: THE ENGLISHIFIED VALUE LABELS — §3 of docs/superpowers/specs/
#: 2026-08-09-formula-value-editor-redesign-design.md, keyed exactly like
#: `matrix_names.FORMULA_VALUES` (id -> value -> label) and holding ONLY the
#: rows the header itself glosses. THE RULE, stated once there and applied
#: here: an englishified name ships only where `HakenMidi.h` (or a project
#: document quoting it) actually glosses the value — a wrong word is worse
#: than an honest code (`FORMULA_VALUES`'s own comment, and the standing
#: "A UNIT THIS PROJECT CANNOT SOURCE IS WORSE THAN NO UNIT" trap).
#:
#: IT LIVES HERE AND NOT IN `matrix_names.py`, the design's own suggested
#: home, for the reason `FORMULA_OPERATOR_EXPRESSIONS` above already lives
#: here: `matrix_names.py` is the header's NAMES read through the loader,
#: and these labels are this project's English for what the header glosses
#: — a different kind of thing. Same drift guards as the expressions table,
#: asserted below.
#:
#: `idBlend` (39) carries ONLY `psForm`/`psMacro` — the two whose meaning is
#: sourced from this file's own GATING logic (`psMacro` gates `blend_macro`
#: in, `psForm` is the untested formula reference) — and NEVER the other
#: seven (`ps0`, `ps1`, `psCh1Note`, `psDuplex`, `psSus`, `psSos`, `psSos2`),
#: which the header names and does not gloss. A deliberate, stated gap
#: (design §3g), not an oversight: inventing "Sostenuto" for `psSos` would
#: be a guess wearing a vendor term's authority. `idNegW` (§3f,
#: `_W_SIGN_NAMES`'s positive/negative) is already good and absent here.
#: `idShapeW`'s sg-shape half is `_SG_SHAPE_ENGLISH` below — its raw
#: vocabulary lives in this file too (`_SG_SHAPE_NAMES`), not in
#: `FORMULA_VALUES`, so it cannot key into this table's shape.
FORMULA_VALUE_ENGLISH: dict[int, dict[int, str]] = {
    # §3a idFormOp — derived from the expressions table, never restated.
    FORMULA_CONFIG_IDS["operator"]: {
        value: _pretty_expression(FORMULA_OPERATOR_EXPRESSIONS[name])
        for value, name
        in matrix_names.FORMULA_VALUES[FORMULA_CONFIG_IDS["operator"]].items()},
    # §3b the four multipliers — idMultX/Y/Z (1/2/3) and idMultW (41).
    FORMULA_CONFIG_IDS["x_multiplier"]: _MULTIPLIER_ENGLISH,
    FORMULA_CONFIG_IDS["y_multiplier"]: _MULTIPLIER_ENGLISH,
    FORMULA_CONFIG_IDS["z_multiplier"]: _MULTIPLIER_ENGLISH,
    FORMULA_CONFIG_IDS["w_multiplier"]: _MULTIPLIER_ENGLISH,
    # §3c idSgW — including "what even is SgConstant", answered: W is not
    # generated by anything, it is pinned at 1 (the header's own gloss on
    # wSgConstant) and only does something once idMultW/idHeightW scale and
    # sign it.
    FORMULA_CONFIG_IDS["w_shape"]: {
        0: "Constant (fixed at 1)", 1: "Gate (on while pressed)",
        2: "Shape Generator 1", 3: "Shape Generator 2",
        4: "Shape Generator 3", 5: "Shape Generator 4",
        6: "Shape Generator 5", 7: "Shape Generator 1b",
        8: "Shape Generator 2b", 9: "Shape Generator 3b",
        10: "Shape Generator 4b", 11: "Shape Generator 5b",
        12: "Delay tap", 13: "Row level (RMS, 8ms)"},
    # §3d idScaleW.
    FORMULA_CONFIG_IDS["w_scale"]: {
        0: "None (× 1)", 1: "Macro (0 to 1)", 2: "Macro (0 to 127)",
        3: "1 ÷ fingers held", 4: "Voice number", 5: "First voice only",
        6: "1 ÷ polyphony"},
    # §3g idBlend — the two sourced values ONLY. See the header comment.
    FORMULA_CONFIG_IDS["blend"]: {2: "Formula-driven", 3: "Macro-driven"},
}

assert set(FORMULA_VALUE_ENGLISH) <= set(matrix_names.FORMULA_VALUES), \
    "an englishified id the header gives no vocabulary for"
assert all(set(block) <= set(matrix_names.FORMULA_VALUES[poke_id])
           for poke_id, block in FORMULA_VALUE_ENGLISH.items()), \
    "an englishified value the header's own block does not enumerate"


def _formula_config_value(config: dict[str, int], key: str) -> str:
    """One id of `config`, named through its own `FORMULA_VALUES` block — or
    `""` if the block did not carry it. `key` is `FORMULA_CONFIG_IDS`'s own
    key, so the id used to look up the NAME can never drift from the id used
    to look up the number."""
    if key not in config:
        return ""
    return matrix_names.formula_value_name(FORMULA_CONFIG_IDS[key], config[key])


#: `idShapeW` (50)'s own "sg shape" vocabulary — the header's block minus
#: `wLastTap`, the delay-tap bound that collides with `wPulseEnd` at value 3
#: and belongs to the OTHER context (HakenMidi.h:1039-1057), read from the
#: reader's derived copy at import. Dense 0..12, then four far-apart anchors
#: (13, 34, 35 and 56: sample-and-hold of formulas A, V, A′ and V′); the 21
#: values between each pair are never individually named in the header and
#: stay digits — `idAncVal`'s own "header, partial" discipline
#: (`docs/EAGANMATRIX_FORMULAS.md` §3), not a computed letter.
_SG_SHAPE_NAMES: dict[int, str] = {
    e.value: e.name for e in haken_header.children("idShapeW") if e.name != "wLastTap"}
assert sorted(_SG_SHAPE_NAMES) == [*range(14), 34, 35, 56], \
    "idShapeW's block is not the shape this file reads it as"

#: ...and the same values, englishified off the header's own per-value
#: glosses (`haken_header.note("wHann")` prints one) — design §3e. Beside `_SG_SHAPE_NAMES` rather than in `FORMULA_VALUE_ENGLISH`
#: below because id 50's sg-shape vocabulary is not in
#: `matrix_names.FORMULA_VALUES` either — this file is where both halves of
#: the id's context-dependent reading already live. Key-set equality is
#: asserted, so the two cannot drift.
_SG_SHAPE_ENGLISH: dict[int, str] = {
    0: "Ramp up", 1: "Ramp down", 2: "Pulse", 3: "Pulse (at end)",
    4: "Triangle", 5: "Smooth curve (Hann)", 6: "Gentle rise",
    7: "Steep rise", 8: "Gentle fall", 9: "Steep fall", 10: "Square",
    11: "Sine", 12: "Sample & hold (row)",
    13: "Sample & hold (formula A)", 34: "Sample & hold (formula V)",
    35: "Sample & hold (formula A′)", 56: "Sample & hold (formula V′)",
}
assert set(_SG_SHAPE_ENGLISH) == set(_SG_SHAPE_NAMES), \
    "the sg-shape English labels and the raw names have drifted apart"

#: `idSgW` (40)'s own value that puts `idShapeW` (50) in "delay tap#"
#: territory — HakenMidi.h:1035, "wDelay = 12 // FDelay tap (idShapeW
#: specifies tap#)".
_SGW_DELAY = 12

#: `idSgW` (40)'s values that put `idShapeW` (50) in "sg shape" territory —
#: HakenMidi.h:1024-1034, `wSg1`..`wSg5b`, the five shape generators and
#: their dualSG doubles. `wSgConstant`/`wSgGated` (0/1) and `wRMS` (13) are
#: excluded on purpose: the header brackets the first two "(idShapeW not
#: used)" and states no use for the third.
_SGW_SHAPE_GENERATORS = frozenset(range(2, 12))

#: `idScaleW` (66)'s own values that make `idSWMacr` (67) meaningful —
#: `wMacro`/`wMacro127`, HakenMidi.h's own `idScaleW` block.
_SCALE_W_MACRO_VALUES = frozenset({1, 2})

#: `idBlend` (39)'s own value that makes `idBlMacForm` (68) a MACRO rather
#: than a formula reference — `psMacro`. The other half of `idBlMacForm`'s
#: overload, `psForm`, is deliberately not read here — see
#: `dump.FORMULA_CONFIG_IDS`'s own comment for why.
_BLEND_MACRO_VALUE = 3


def _formula_w_shape_accessory(config: dict[str, int]) -> str:
    """`idShapeW` (50), read the RIGHT way for whichever context `idSgW`
    (40, already in `config` as `w_shape`'s own raw number) put it in — see
    `dump.FORMULA_CONFIG_IDS`'s own comment for the full account and the
    header citations this transcribes.

    `""` when the block did not carry `idShapeW` or `idSgW`, or when
    `idSgW`'s own value says the id is not used at all.
    """
    if "w_shape_accessory" not in config or "w_shape" not in config:
        return ""
    sgw, value = config["w_shape"], config["w_shape_accessory"]
    if sgw == _SGW_DELAY:
        return f"tap {value}"
    if sgw in _SGW_SHAPE_GENERATORS:
        return _SG_SHAPE_NAMES.get(value, str(value))
    return ""


def _formula_w_height(config: dict[str, int]) -> str:
    """`idHeightW` (42), signed by `idNegW` (13) — `-1.00..1.27` in 0.01
    steps, the header's own words. `""` when the block did not carry
    `idHeightW`; a missing `idNegW` reads as positive, the header's own
    default reading (`docs/EAGANMATRIX_FORMULAS.md`'s own table: id 13
    absent/0 reads "off").
    """
    if "w_height" not in config:
        return ""
    magnitude = config["w_height"] / 100
    if config.get("w_negative", 0):
        magnitude = -magnitude
    return f"{magnitude:.2f}"


def _formula_macro(config: dict[str, int], key: str) -> str:
    """`idSWMacr`/`idBlMacForm`'s own raw number, named as a macro —
    ZERO-BASED, one lower than `idXMacr`/`Y`/`Z` at every value, MEASURED
    2026-08-06 against real hardware (`dump.FORMULA_CONFIG_IDS`'s own
    comment carries the live evidence; `docs/EAGANMATRIX_FORMULAS.md` §9 has
    the full account). `key` is `FORMULA_CONFIG_IDS`'s own key, so this can
    never look up the wrong id. `""` when the block did not carry it —
    callers gate this on the id that says the macro reading applies at all
    (`idScaleW`/`idBlend`), so a raw number present but not IN USE this way
    never reaches here.
    """
    if key not in config:
        return ""
    return matrix_names.macro_label(config[key] + 1)


#: The letters, in the order the structure bar draws its dots — W first,
#: then the three axes, matching `FORMULA_MACRO_AXES` (`X, Y, Z`).
_STRUCTURE_LETTERS = "WXYZ"


def _structure_joiners(expression: str) -> list[str]:
    """The three glyphs the structure bar draws BETWEEN its four dots —
    W-X, X-Y, Y-Z — read off `FORMULA_OPERATOR_EXPRESSIONS`'s own string
    rather than a second, hand-kept table, so a new operator can never say
    one thing in the expression and another on the bar.

    Every expression here uses only `+`/`*`, so the first such character
    between one letter and the next IS the join; parentheses are stripped
    by simply not being in the search set, never interpreted as grouping —
    the bar draws four dots and an arrow, not a parse tree, which is a
    scope cut the design states outright (§6 of the formula-editor design
    doc). `["+", "+", "+"]` — the reading that draws every dot joined — is
    the answer for an expression this table does not carry: a formula read
    has not arrived, or the operator name is one this table does not name.
    """
    if not expression:
        return ["+"] * (len(_STRUCTURE_LETTERS) - 1)
    joiners = []
    for a, b in pairwise(_STRUCTURE_LETTERS):
        i, j = expression.find(a), expression.find(b)
        if i < 0 or j < 0 or j <= i:
            joiners.append("+")
            continue
        between = expression[i + 1:j]
        joiners.append(next((c for c in between if c in "+*"), "+"))
    return joiners


def formula_readout(state: str = "none", selector: int = 0,
                    macros: dict[str, int] | None = None, ids: int = 0,
                    note: str = "", config: dict[str, int] | None = None) -> dict:
    """`events.FormulaRead`, spelt out for the panel. Every key always present.

    The `CurrentPreset.NO_ADDRESS` rule: a binding must never read `undefined`
    — one warning a frame and an empty panel — so the empty state is the same
    shape as the full one.

    IT NAMES THE FORMULA IT DESCRIBES AND NOTHING ELSE. `name` comes off
    `selector`, which came off the device's own `ccFormSel` echo, so the words
    on screen are sourced from the block they are describing rather than from
    whatever the cell beside them happens to hold. Whether the two AGREE is the
    reader's comparison, deliberately not folded in here: this function knows
    nothing about a selection, and the one place the join is made is the
    binding that draws it.

    `axes` is in X, Y, Z order whatever order the block reported, and an axis
    the block did not carry is ABSENT rather than shown as "none" — 0 already
    means no macro, so inventing one would turn a silence into a value. Since
    2026-08-06 each axis entry also carries its own `multiplier`
    (`idMultX`/`Y`/`Z`, named), empty the same way when the block did not
    carry it.

    `summary` LEADS WITH THE LETTER, in the cell's own short form, and that
    repetition is the point: the macros and the formula they belong to travel
    as one string, so there is no arrangement of this panel in which the second
    can be read without the first.

    `config` is `dump.formula_config(block)` — the operator, the blend state
    and W's own drive chain, the raw numbers, absent where the block did not
    carry them (same "absent, not zero" discipline `macros` already keeps).
    Named here, not in `dump.py`: naming is a reading, and this file is where
    every other formula word is already read. `operator`/`operator_expression`
    are `idFormOp` (named, and matched against `FORMULA_OPERATOR_EXPRESSIONS`)
    — `""` for both when the block did not carry it. `blend` is `idBlend`,
    named, `""` when absent. `w_*` is W's drive chain: `w_contributes` is
    `idHeightW != 0` (absent reads as `False`, the same "nothing to show"
    reading `driven` already gives an unheld block), `w_height` is that same
    id SIGNED by `idNegW` (`_formula_w_height`, `""` when absent — added
    2026-08-06, `docs/EAGANMATRIX_FORMULAS.md` §9), `w_shape` is `idSgW`
    named, `w_shape_accessory` is `idShapeW` named the RIGHT way for
    whichever context `idSgW` put it in (`_formula_w_shape_accessory`, `""`
    when absent or not applicable — added 2026-08-06), `w_multiplier` is
    `idMultW` named — the range/transfer-function detail `idVBegX`/
    `idTransX`/etc. that would answer this for X, Y and Z the same way is
    deliberately NOT decoded yet (see `dump.FORMULA_CONFIG_IDS`'s own note;
    TODO.md).

    `w_scale`/`w_scale_macro`/`blend_macro` — added 2026-08-06, the SAME
    session as `w_height`/`w_shape_accessory`. `w_scale` is `idScaleW`
    named, `""` when absent. `w_scale_macro` is `idSWMacr` named as a
    macro — ZERO-BASED, MEASURED against real hardware
    (`_formula_macro`/`dump.FORMULA_CONFIG_IDS`'s own comment,
    `docs/EAGANMATRIX_FORMULAS.md` §9) — and only when `w_scale` is one of
    the values that makes it meaningful (`wMacro`/`wMacro127`); `""`
    otherwise, so a raw number the block happens to carry but is not
    actually IN USE this way never reaches the panel as a name.
    `blend_macro` is the SAME decode for `idBlMacForm`, gated on `blend`
    being `psMacro` — `idBlMacForm`'s OTHER meaning, a formula reference
    when `blend` is `psForm`, is NOT resolved here (its own base is a
    separate, untested question — see `dump.FORMULA_CONFIG_IDS`'s own
    note).

    `structure_joiners` — added for the FORMULAS editor's structure bar,
    2026-08-07 — is the three glyphs (`+`/`*`) the bar draws between its
    W/X/Y/Z dots, read off `operator_expression` by `_structure_joiners`
    rather than a second table.
    """
    macros = dict(macros or {})
    config = dict(config or {})
    axes = [(axis, int(macros[axis]))
            for axis in FORMULA_MACRO_AXES if axis in macros]
    if not formula_selector(selector) or state != "read":
        summary = ""
    elif not axes:
        # THE BLOCK ARRIVED AND DID NOT CARRY ids 27/28/29. Said out loud
        # rather than drawn as three dashes, because "not reported" and "no
        # macro" are different facts and only one of them is about the sound.
        summary = f"{short_value_name(selector)}  ·  no macros reported"
    elif not any(number for _, number in axes):
        summary = f"{short_value_name(selector)}  ·  no macro drives it"
    else:
        # An em dash for 0, which is the grid's own glyph for "nothing here".
        spelt = "   ".join(
            f"{axis} {matrix_names.macro_label(number) if number else '—'}"
            for axis, number in axes)
        summary = f"{short_value_name(selector)}  ·  {spelt}"
    return {
        "summary": summary,
        "state": state,
        "selector": int(selector),
        "name": value_name(selector) if formula_selector(selector) else "",
        "ids": int(ids),
        "note": note,
        "reading": state == "reading",
        # WHETHER ANYTHING IS HELD AT ALL. Not the same question as "does it
        # describe this cell", which no function here can answer.
        "held": state == "read" and formula_selector(selector) != 0,
        "axes": [{"axis": axis, "macro": int(macros[axis]),
                  "label": matrix_names.macro_label(int(macros[axis])),
                  "multiplier": _formula_config_value(
                      config, f"{axis.lower()}_multiplier")}
                 for axis in FORMULA_MACRO_AXES if axis in macros],
        "driven": sum(1 for axis in FORMULA_MACRO_AXES if macros.get(axis)),
        "operator": (operator := _formula_config_value(config, "operator")),
        "operator_expression":
            (expression := FORMULA_OPERATOR_EXPRESSIONS.get(operator, "")),
        "structure_joiners": _structure_joiners(expression),
        "blend": _formula_config_value(config, "blend"),
        "blend_macro": (_formula_macro(config, "blend_macro")
                         if config.get("blend") == _BLEND_MACRO_VALUE else ""),
        "w_contributes": bool(config.get("w_height", 0)),
        "w_height": _formula_w_height(config),
        "w_shape": _formula_config_value(config, "w_shape"),
        "w_shape_accessory": _formula_w_shape_accessory(config),
        "w_multiplier": _formula_config_value(config, "w_multiplier"),
        "w_scale": _formula_config_value(config, "w_scale"),
        "w_scale_macro": (_formula_macro(config, "w_scale_macro")
                           if config.get("w_scale") in _SCALE_W_MACRO_VALUES
                           else ""),
    }


# ── The standalone FORMULAS editor's own surface ─────────────────────────────
#
# Part B of docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md: a
# browsable list of all 44 formulas, independent of any cell selection, and a
# field-by-field account of the one currently read — the shape the editor's
# controls are built from. Everything here DERIVES from tables that already
# exist (`value_palette`'s own FORMULA rows, `FORMULA_CONFIG_IDS`,
# `matrix_names.FORMULA_VALUES`) so none of it can drift from the read path.


def formula_list() -> list[dict]:
    """All 44 formulas, in bank order — THE PALETTE'S OWN ROWS, filtered.

    Derived from `value_palette()` rather than restated, which is the whole
    point: the picker's swatches and the FORMULAS view's browsable list are
    one enumeration by construction, so the letter-naming and the bank split
    can never disagree the way the row/column tables once did before being
    unified. `bank` is 0 for A..V and 1 for A'..V' — the prime bank is a
    SEPARATE bank, not decoration, and anything drawing this list two rows
    deep needs to know which is which.
    """
    entries = []
    for row in value_palette():
        for cell in row["cells"]:
            kind = value_kind(cell["value"])
            if kind in ("formula", "formula_prime"):
                entries.append({"selector": cell["value"],
                                "brief": cell["brief"],
                                "name": cell["name"],
                                "bank": 0 if kind == "formula" else 1})
    return entries


#: The editable fields, in the face's own reading order: the operator, W's
#: drive chain, the three axes, the blend. EVERY DECODED FIELD IS HERE AND
#: NOTHING UNDECODED IS — §1.3/§5.3 of the design: what Part A resolved
#: becomes editable, and `idBlMacForm`'s formula-reference meaning (untested)
#: gets no row at all, which `formula_fields`' own gating below enforces.
#:
#: `poke_id` is the stream-19 id the write names. The axis macros (27/28/29)
#: are `matrix_names.FORMULA_XYZ_MACRO_IDS` and everything else is
#: `FORMULA_CONFIG_IDS` — asserted below, so a key here can never point a
#: write at an id the read path does not decode.
@dataclass(frozen=True)
class FormulaField:
    key: str
    label: str
    poke_id: int
    kind: str          # "choice" — a named vocabulary; "count" — a number;
                       # "macro" — an ADDRESS into the 90 macros (§6 of the
                       # 2026-08-09 value-editor redesign, a picker and never
                       # a stepper); "knob" — the one genuinely continuous
                       # magnitude, w_height (§7, a KnobDial)
    lo: int = 0
    hi: int = 0


#: The two macro fields whose RAW value is one lower than the macro it names —
#: `idSWMacr`/`idBlMacForm`, ZERO-BASED, MEASURED 2026-08-06
#: (`_formula_macro`'s own comment; `docs/EAGANMATRIX_FORMULAS.md` §9). Every
#: reader and the ONE writer translate at their own boundary off this set,
#: so the +1/-1 can never live in two places that disagree.
ZERO_BASED_MACRO_KEYS = frozenset({"w_scale_macro", "blend_macro"})

#: The two macros whose CC pair MSB is literally CC 117 — the DSP ping the
#: Osmose answers by silently disabling haken local control.
#: `haken.macro_address`: `102 + (46-31) = 117` for the lower bank,
#: `102 + (88-73) = 117` for the upper. Assigning a formula axis to either is
#: itself a harmless stream-19 poke — the DANGER is downstream, the moment
#: anything writes that macro's live value the ordinary way — so the picker
#: REMOVES them from the grid entirely (§6a: never merely disabled), and the
#: same exclusion falls out of `writeFormulaField`'s own choice validation
#: because `_macro_choices` below never offers them.
CC117_MACROS = frozenset({46, 88})


_FORMULA_FIELD_ROWS: tuple[FormulaField, ...] = (
    FormulaField("operator", "operator", FORMULA_CONFIG_IDS["operator"],
                 "choice"),
    FormulaField("w_shape", "W shape", FORMULA_CONFIG_IDS["w_shape"],
                 "choice"),
    # `idShapeW` is context-dependent — a delay tap# or an sg shape by
    # `idSgW`'s own value — so `formula_fields` rewrites this row's kind,
    # label, bounds and choices per block, and OMITS it where the header
    # says the id is not used at all.
    FormulaField("w_shape_accessory", "W shape accessory",
                 FORMULA_CONFIG_IDS["w_shape_accessory"], "choice"),
    # The ONE genuinely continuous magnitude on either page — 0..127 raw,
    # read `value / 100`, `idNegW`-signed to the header's own -1.00..1.27
    # (HakenMidi.h:1061). "knob" since the 2026-08-09 redesign: a KnobDial's
    # relative drag, not a ±1/±10 stepper 127 taps from end to end.
    FormulaField("w_height", "W height", FORMULA_CONFIG_IDS["w_height"],
                 "knob", 0, 127),
    # `idNegW` has no header vocabulary (`FORMULA_VALUES` carries no id 13),
    # so its two values are named by hand where the choices are built.
    FormulaField("w_negative", "W sign", FORMULA_CONFIG_IDS["w_negative"],
                 "choice"),
    FormulaField("w_multiplier", "W multiplier",
                 FORMULA_CONFIG_IDS["w_multiplier"], "choice"),
    FormulaField("w_scale", "W scale", FORMULA_CONFIG_IDS["w_scale"],
                 "choice"),
    # Zero-based — raw N names the macro `idXMacr`'s raw N+1 does, MEASURED
    # (see `dump.FORMULA_CONFIG_IDS`'s own comment). 0..95 is the header's
    # own "macro 0..95" bound for this shared space. "macro" kind since the
    # 2026-08-09 redesign: an ADDRESS into the 90 macros gets a picker
    # (NONE / KNOB 1-6 / INTERNAL 7-90), never a stepper — a macro number
    # is not a magnitude, and stepping through 90 of them one tap at a time
    # was the design's own worst "before" case (§1d).
    FormulaField("w_scale_macro", "W scale macro",
                 FORMULA_CONFIG_IDS["w_scale_macro"], "macro", 0, 95),
    FormulaField("x_macro", "X macro", matrix_names.FORMULA_XYZ_MACRO_IDS[0],
                 "macro", 0, 90),
    FormulaField("x_multiplier", "X multiplier",
                 FORMULA_CONFIG_IDS["x_multiplier"], "choice"),
    FormulaField("y_macro", "Y macro", matrix_names.FORMULA_XYZ_MACRO_IDS[1],
                 "macro", 0, 90),
    FormulaField("y_multiplier", "Y multiplier",
                 FORMULA_CONFIG_IDS["y_multiplier"], "choice"),
    FormulaField("z_macro", "Z macro", matrix_names.FORMULA_XYZ_MACRO_IDS[2],
                 "macro", 0, 90),
    FormulaField("z_multiplier", "Z multiplier",
                 FORMULA_CONFIG_IDS["z_multiplier"], "choice"),
    FormulaField("blend", "blend", FORMULA_CONFIG_IDS["blend"], "choice"),
    FormulaField("blend_macro", "blend macro",
                 FORMULA_CONFIG_IDS["blend_macro"], "macro", 0, 95),
)

assert ({f.poke_id for f in _FORMULA_FIELD_ROWS}
        == set(FORMULA_CONFIG_IDS.values())
        | set(matrix_names.FORMULA_XYZ_MACRO_IDS)), \
    "the editor's field table and the decode's id tables have drifted apart"

#: Every id a formula write may name — the whole editable surface, for the
#: engine's own refusal. An id outside this set is an id the read path does
#: not decode, so a write to it could never be drawn back.
EDITABLE_FORMULA_POKE_IDS = frozenset(f.poke_id for f in _FORMULA_FIELD_ROWS)

#: `poke_id -> label`, for the engine's write note — the sentence is built
#: where the fact is known, and the engine knows the id.
FORMULA_FIELD_LABELS: dict[int, str] = {
    f.poke_id: f.label for f in _FORMULA_FIELD_ROWS}

#: `idNegW`'s two values, named by hand — the header gives it no vocabulary
#: (it is a bool: "true for -idHeightW").
_W_SIGN_NAMES: dict[int, str] = {0: "positive", 1: "negative"}


def _formula_field_choices(field: FormulaField,
                           config: dict[str, int]) -> list[dict]:
    """The named vocabulary one choice field offers, `[{value, label}, ...]`.

    `w_negative` is hand-named (no header vocabulary, and §3f's "already
    good" — no English preferred over it); `w_shape_accessory` reads
    `_SG_SHAPE_NAMES` — the sg context only; the delay-tap context is
    a count, resolved by `formula_fields` before this is asked. Everything
    else is `matrix_names.FORMULA_VALUES`' own block for the id — WITH
    `FORMULA_VALUE_ENGLISH`'s label PREFERRED wherever the id/value pair
    exists there (design §3h), falling back to the raw code otherwise, so
    `idBlend`'s seven untranslatable values keep reading exactly as they
    always have with no per-id special case.
    """
    if field.key == "w_negative":
        return [{"value": v, "label": name}
                for v, name in sorted(_W_SIGN_NAMES.items())]
    if field.key == "w_shape_accessory":
        return [{"value": v, "label": _SG_SHAPE_ENGLISH.get(v, name)}
                for v, name in sorted(_SG_SHAPE_NAMES.items())]
    english = FORMULA_VALUE_ENGLISH.get(field.poke_id, {})
    block = matrix_names.FORMULA_VALUES.get(field.poke_id, {})
    return [{"value": v, "label": english.get(v, name)}
            for v, name in sorted(block.items())]


def _macro_shown(field: FormulaField, raw: int) -> int:
    """A macro field's raw value in the PICKER'S OWN 1-based numbering —
    the one `macro_label` and the KNOB/INTERNAL split already use (0 none,
    1..6 knobs, 7..90 internal). The zero-based ids translate HERE and at
    the write boundary (`Matrix.writeFormulaField`) and nowhere else."""
    return raw + 1 if field.key in ZERO_BASED_MACRO_KEYS else raw


def _macro_choices(field: FormulaField) -> list[dict]:
    """The macro picker's own three tiers, in DISPLAY (1-based) numbering —
    `[{value, label, tier}, ...]`, §6 of the 2026-08-09 redesign.

      NONE      value 0, the field's own rest state — ABSENT for the
                zero-based ids, whose raw 0 already names macro i (a REAL
                assignment; there is no rest state to offer).
      KNOB      1..6, the six physical front-panel macros, roman numerals.
      INTERNAL  7..90, the extended macros — WITH 46 AND 88 REMOVED FROM
                THE LIST ENTIRELY (`CC117_MACROS`, §6a), not merely
                disabled: a picker that offers them invites a player into
                the CC 117 trap this codebase keeps its own code out of.

    Values are DISPLAY values, which is what makes `writeFormulaField`'s
    ordinary membership validation the enforcement of the exclusion too —
    a value not offered is a value refused, with no second list to drift.
    """
    entries = []
    if field.key not in ZERO_BASED_MACRO_KEYS:
        entries.append({"value": 0, "label": matrix_names.macro_label(0),
                        "tier": "none"})
    entries += [{"value": n, "label": matrix_names.macro_label(n),
                 "tier": "knob"} for n in range(1, 7)]
    entries += [{"value": n, "label": matrix_names.macro_label(n),
                 "tier": "internal"} for n in range(7, 91)
                if n not in CC117_MACROS]
    return entries


def _formula_field_reading(field: FormulaField, value: int,
                           choices: list[dict]) -> str:
    """What one field's current raw value SAYS — the row's own reading."""
    if field.kind == "macro":
        return matrix_names.macro_label(_macro_shown(field, value))
    if field.kind == "knob":
        # w_height — the raw MAGNITUDE, `value / 100`; the sign is the
        # separate W SIGN field's own fact (§7: the -1.00..1.27 range is
        # `idNegW`-signed, and this row never reads two ids at once).
        return f"{value / 100:.2f}"
    if field.kind == "count":
        return str(value)
    for choice in choices:
        if choice["value"] == value:
            return choice["label"]
    return str(value)


def formula_fields(macros: dict[str, int] | None = None,
                   config: dict[str, int] | None = None) -> list[dict]:
    """The read block, field by field, as the FORMULAS editor's controls
    need it — every entry the same shape, every key always present
    (`CurrentPreset.NO_ADDRESS`'s rule, exactly as `formula_readout` keeps
    it one function up).

    TAKES THE RAW NUMBERS, not the readout's words — `macros` as
    `dump.formula_macros` returns them, `config` as `dump.formula_config`
    does — because an editor needs the value it would be writing, and the
    words are derived per row here through the same tables the face reads.

    WHAT IS LISTED IS WHAT MAY BE WRITTEN, and the gating is the design's
    own §1.3/§5.3 boundary:

      w_shape_accessory   only in a context `idSgW` gives it — a COUNT
                          ("W delay tap", 0..3) under `wDelay`, a CHOICE
                          (the sg shapes) under a shape generator, ABSENT
                          under `wSgConstant`/`wSgGated`/`wRMS` where the
                          header says the id is not used.
      w_scale_macro       only while `idScaleW` is `wMacro`/`wMacro127`.
      blend_macro         only while `idBlend` is `psMacro`. Under `psForm`
                          the SAME id is a formula reference whose base is
                          UNTESTED — Part A left it undecoded, so it gets
                          no control, exactly as it gets no name on the
                          face.

    A field the block did not carry is listed with `known` False and no
    reading — real hardware sends all 79 ids together, so absence is a
    partial capture, and an editor that invented a current value for one
    would turn a silence into a choice.
    """
    macros = dict(macros or {})
    config = dict(config or {})
    entries = []
    for field in _FORMULA_FIELD_ROWS:
        if field.key == "w_scale_macro" \
                and config.get("w_scale") not in _SCALE_W_MACRO_VALUES:
            continue
        if field.key == "blend_macro" \
                and config.get("blend") != _BLEND_MACRO_VALUE:
            continue
        if field.key == "w_shape_accessory":
            sgw = config.get("w_shape")
            if sgw == _SGW_DELAY:
                field = FormulaField(field.key, "W delay tap", field.poke_id,
                                     "count", 0, 3)
            elif sgw not in _SGW_SHAPE_GENERATORS:
                continue
        if field.key in ("x_macro", "y_macro", "z_macro"):
            current = macros.get(field.key[0].upper())
        else:
            current = config.get(field.key)
        if field.kind == "choice":
            choices = _formula_field_choices(field, config)
        elif field.kind == "macro":
            # The picker's own tiers, in DISPLAY numbering — see
            # `_macro_choices`. `shown` below is the current value in the
            # SAME numbering, so the picker marks "current" by comparing
            # like with like and the +1 never leaks into QML.
            choices = _macro_choices(field)
        else:
            choices = []
        lo, hi = field.lo, field.hi
        if field.kind == "choice" and choices:
            lo, hi = choices[0]["value"], choices[-1]["value"]
        entries.append({
            "key": field.key, "label": field.label, "pokeId": field.poke_id,
            "kind": field.kind, "known": current is not None,
            "value": -1 if current is None else int(current),
            # The DISPLAY-space current value — differs from `value` only
            # for the zero-based macro ids; same -1 "not reported" sentinel.
            "shown": (-1 if current is None
                      else _macro_shown(field, int(current))
                      if field.kind == "macro" else int(current)),
            "reading": ("" if current is None
                        else _formula_field_reading(field, int(current),
                                                    choices)),
            "choices": choices, "lo": lo, "hi": hi,
        })
    return entries


def _connected(cell: Cell) -> bool:
    """Whether this cell is a connection at all.

    THE DEVICE TRANSMITS ONLY THE POINTS THAT ARE WIRED, which is the opposite
    of what it does with the stream-20 configuration — that states all ~72 ids
    every time. Measured: both committed captures carry exactly 25 cells and
    NOT ONE of them holds `matNC`. So a `Dump.cells` of 25 is a patch of 25 and
    never a matrix of 1,037 mostly empty, and the "how full is this preset"
    denominator is the whole matrix rather than anything the dump said.

    The guard stays anyway, in both this and `ribbon.stripes`. A `matNC` is a
    legal `ccMatVal` and the device may well send one to CLEAR a point — that
    is what clearing one looks like on the wire — so an editor that saw one and
    counted it would draw a connection where the device had just removed it.
    Shared rather than restated: the badge and the grid are meant to be
    pictures of the same thing, and they cannot be if they disagree about what
    a connection is.
    """
    return cell.value != int(haken.CellValue.NONE)


def points(cells: dict[tuple[int, int], Cell]) -> list[Point]:
    """Every real connection, in reading order: down the rows, along the columns.

    Muted points ARE included. A mute is silent and not absent — the editor
    shows it, clearing the mute brings it back, and a patch editor that hid them
    would offer no way to find the one you muted. `ribbon.Stripe.lit` makes the
    opposite choice for the badge, deliberately: the badge is a picture of what
    the patch DOES.
    """
    return [Point(row=row, col=col, value=cell.value, muted=cell.muted,
                  dec_hi=cell.dec_hi, dec_lo=cell.dec_lo)
            for (row, col), cell in sorted(cells.items())
            if _connected(cell)]


# ─── THE INSTRUMENT'S OWN WIRING, WHICH IS NOT A PATCH POINT ────────────────
#
# The matrix as drawn is BIPARTITE — every connection runs from one of the 17
# source rows to one of the 61 destination columns, and nothing joins a column
# to anything. That is true of the matrix and false of the INSTRUMENT: what
# lands on a block's input columns comes back out as that block's output row,
# and Haken's own two tables say so in as many words.
#
#     ccCol 13  `OscFilF1`   the 1st oscillator/filter's frequency input
#     ccRow  1  `OscFil1`    the 1st oscillator/filter's output
#
# So `Direct1 -> OscFilF1` and `OscFil1 -> SL` are two halves of one signal
# chain, and until this existed nothing anywhere drew the join. Deriving it
# made the molecule screensaver (removed 2026-09-25) a connected object rather than two clouds facing each
# other, which is what it is.
#
# DERIVED FROM THE NAMES, NOT FROM INDEX ARITHMETIC. `12 + (n-1)*3` is the same
# claim in a form that cannot be checked and that silently means something else
# the day a table gains an entry — the old `gen_matrix_names.py` fault, which
# harvested past the end of its block and gave twenty-four ids confident wrong
# names. Matching the vendor's spelling FAILS SAFE: a column whose name does
# not resolve to a row simply has no chain, which is the honest answer for the
# master section, where the signal leaves the matrix and never comes back.
#
# IT IS A FACT ABOUT THE INSTRUMENT AND NOT ABOUT THE PRESET, which is why it
# is not a `Point` and must not be drawn like one. A patch point is something
# the sound's author chose; this is the same in every preset ever made. The
# molecule drew them faint and uncoloured for that reason (git has the piece).


def _chain_source(col: int) -> int | None:
    """The row that carries the OUTPUT of the block column `col` feeds.

    `None` where there is no such row: the master and effects columns are where
    signal leaves the matrix, so a chain from them would be an invention.
    """
    if not 0 <= col < COLUMNS:
        return None
    name = haken.col_name(col)
    # `OscFilIn3`, `OscFilF3`, `OscFilB3` -> `OscFil3`; `SgF3`, `SgT3` -> the
    # same block, because a shape generator shapes one oscillator/filter.
    block = None
    # Two arms, one body, and SIM114 wants them joined. Refused: an `OscFil*`
    # column IS that oscillator/filter, where an `Sg*` column is a SHAPE
    # GENERATOR that shapes one — they arrive at the same row for different
    # reasons, and the next reader who has to treat a shape generator
    # differently should find the two already apart.
    if name.startswith("OscFil"):  # noqa: SIM114
        block = "OscFil" + name[-1]
    elif name.startswith("Sg"):
        block = "OscFil" + name[-1]
    # `A1`..`A8` -> `BankA`. Two characters, a bank letter and a slot.
    elif len(name) == 2 and name[0] in "ABC" and name[1].isdigit():
        block = "Bank" + name[0]
    if block is None or block not in haken.MATRIX_ROWS:
        return None
    return haken.MATRIX_ROWS.index(block)


def chains(cells: dict[tuple[int, int], Cell]) -> list[tuple[int, int]]:
    """`(col, row)` for every block this preset drives AND takes back.

    BOTH ENDS HAVE TO BE IN THE PATCH, and that is the whole discipline of it.
    Every oscillator/filter has an output row whether or not the preset uses
    it, so drawing the chain for a block whose output goes nowhere would add a
    line for something that is not part of this sound — the same mistake as
    drawing all 61 columns in the grid rather than the ones the preset uses.
    A chain appears exactly when the preset both FEEDS a block and LISTENS to
    it, which is what makes it a chain rather than a fact from a manual.
    """
    live = points(cells)
    fed = {point.col for point in live}
    heard = {point.row for point in live}
    return sorted({(col, row)
                   for col in fed
                   if (row := _chain_source(col)) is not None and row in heard})


def used_rows(cells: dict[tuple[int, int], Cell]) -> list[int]:
    """Which source rows this preset uses, lowest first.

    THE WHOLE MATRIX, not the visible window — see the file header. A grid whose
    rows change as the window slides is one whose cells move under your finger.
    """
    return sorted({point.row for point in points(cells)})


def _rows_to_draw(cells: dict[tuple[int, int], Cell]) -> list[int]:
    """EVERY row the preset uses, in MATRIX order. Nothing is dropped.

    ─── IT USED TO DROP, AND SCROLLING IS WHY IT NO LONGER DOES ────────────

    This returned the `VISIBLE_ROWS` busiest rows, sorted back into matrix
    order, and `grid()` reported the rest as `overflow` so the panel could say
    `2 MORE ROWS` in the alert colour. That was the right answer while the grid
    was a READOUT: nothing scrolled, the QML clips, and a row nobody drew is a
    row nothing on screen mentions — so saying how many were missing was the
    honest form of a compromise.

    It stopped being the right answer when the grid became an EDITOR. A row you
    cannot reach is a row you cannot mute, cannot set and cannot step, and
    "these are the seven busiest" is not a rule anybody can navigate around.
    The grid scrolls vertically as of 2026-08-03, so the compromise is retired
    rather than tuned.

    THE ORDERING SURVIVES IT AND THE SELECTION DOES NOT. Row order is the
    matrix's own axis: a grid that sorted by weight could not be compared with
    the next preset — the same argument that keeps the badge at a fixed
    sixty-one stripes — and would move a row up the screen the moment somebody
    muted something in the row above it. That reasoning was never about which
    rows to KEEP; it was about what order to put them in, and it still holds.

    `VISIBLE_ROWS` still means something: it is how many are on screen at once,
    which is what `MatrixEditor` sizes its viewport from and what decides
    whether the scroll hint is drawn at all.
    """
    return used_rows(cells)


def summary(cells: dict[tuple[int, int], Cell]) -> dict:
    """One line's worth of arithmetic about the patch.

    `stated` is how many cells the dump mentioned at all. It is normally equal
    to `connections` — the device only transmits wired points, measured on both
    committed captures — so the two differing at all means a `matNC` arrived,
    which is the wire form of a point being CLEARED. Reported rather than
    folded away for that reason: they are the same number until something
    interesting has happened.
    """
    connections = points(cells)
    return {
        "connections": len(connections),
        "muted": sum(1 for p in connections if p.muted),
        "rows": len(used_rows(cells)),
        "columns": len({p.col for p in connections}),
        "stated": len(cells),
    }


def busiest_column(cells: dict[tuple[int, int], Cell]) -> int:
    """Where a window of `WINDOW` columns should OPEN.

    Not column 0. The matrix is enormously lopsided — the master section at the
    left holds a handful of connections and the oscillator/filter block at 12..26
    holds most of a subtractive patch — so a window that opened at the origin
    would show an empty grid for the great majority of presets, and "this preset
    has no patch" is exactly the wrong first impression.

    Returns the left edge of the window whose `WINDOW` columns hold the most
    connections, clamped so the window never runs off either end. An empty patch
    answers 0, because with nothing to centre on there is nothing better than
    the beginning.
    """
    connections = points(cells)
    if not connections:
        return 0
    per_column = [0] * COLUMNS
    for point in connections:
        if 0 <= point.col < COLUMNS:
            per_column[point.col] += 1
    last_start = max(0, COLUMNS - WINDOW)
    best_start, best_count = 0, -1
    for start in range(last_start + 1):
        count = sum(per_column[start:start + WINDOW])
        if count > best_count:
            best_start, best_count = start, count
    return best_start


def clamp_window(start: int) -> int:
    """A window start that is on the matrix. The one statement of the bound."""
    return max(0, min(COLUMNS - WINDOW, int(start)))


def navigator(cells: dict[tuple[int, int], Cell]) -> list[dict]:
    """Sixty-one entries — the whole matrix as a strip, for moving the window.

    The same shape as `ribbon.stripes` and deliberately NOT the same function.
    The badge answers "does this column do anything", one bit; this answers "how
    much", because a navigator whose only job is to be aimed at wants the eye
    pulled toward the dense part. Sharing the section table is what keeps the
    two the same picture.
    """
    sources = [0] * COLUMNS
    muted = [0] * COLUMNS
    for point in points(cells):
        if 0 <= point.col < COLUMNS:
            if point.muted:
                muted[point.col] += 1
            else:
                sources[point.col] += 1
    return [{"column": c, "section": SECTION_OF[c], "name": haken.col_name(c),
             "sources": sources[c], "muted": muted[c]}
            for c in range(COLUMNS)]


# ── What differs from the stored preset ──────────────────────────────────────
# The grid's orange changed-mark: a cell whose current state is not what RESET
# (a recall of the preset's own slot) would put back. The BASELINE is the
# cached recall-answer snapshot — "as it LOADS", never "as it was last seen" —
# because a recall of the same preset discards every matrix edit (measured),
# so that snapshot IS the state RESET returns you to. Diffing against the
# latest idle-poll dump would be wrong in a way that reads as correct: the
# poll reports the device's CURRENT state, edits included, so it always
# matches. And `Matrix._pending` alone would be too narrow: a confirmed edit
# leaves the pending set and enters the cells, and the mark must not vanish
# because the instrument acknowledged — the user has still not saved anything.


def _effective(cell: Cell | None) -> tuple:
    """One cell's state for comparison. Absent and `matNC` are THE SAME STATE
    — the device only transmits wired points, so a cleared cell in one dict
    and no entry in the other must not read as a difference."""
    if cell is None or cell.value == 0:
        return (0, False, 0, 0)
    return (cell.value, bool(cell.muted), cell.dec_hi, cell.dec_lo)


def edited_points(shown: dict[tuple[int, int], Cell],
                  baseline: dict[tuple[int, int], Cell] | None,
                  ) -> frozenset[tuple[int, int]]:
    """Every address whose state differs from the stored preset's.

    `None` baseline means NO BASELINE — an unscanned slot, a preset we only
    learned by name, the gap between a preset change and its configuration —
    and the answer is then the empty set: marking nothing is honest where
    marking everything is noise, and the RESET button's own caption is what
    says "stored state unknown" so the silence is stated rather than
    ambiguous.
    """
    if baseline is None:
        return frozenset()
    return frozenset(
        rc for rc in set(shown) | set(baseline)
        if _effective(shown.get(rc)) != _effective(baseline.get(rc)))


def grid(cells: dict[tuple[int, int], Cell], start: int,
         edited: frozenset[tuple[int, int]] = frozenset(),
         armed: int | None = None) -> dict:
    """The window: the rows this preset uses, against `WINDOW` columns from `start`.

    Every cell in the window is present, connected or not — an editor has to be
    able to aim at an EMPTY cell, which is the whole point of one. `value` is 0
    and `brief` is "" for those, so a delegate needs no null check and an empty
    cell and a `matNC` cell draw identically, which is correct: they are the
    same state.

    EVERY used row is present, because the grid SCROLLS as of 2026-08-03.
    `overflow` is how many of them are off the bottom of the viewport at rest —
    kept, because the panel still has to say that there is more than fits, but
    it is now a scroll hint rather than the alert it was when those rows were
    genuinely unreachable. Zero means everything is on screen at once.

    `edited` is `edited_points`' answer, passed in rather than recomputed here
    because only the model holds the baseline. A CLEARED cell can be edited
    while unconnected, which is why the rows drawn are the union of the used
    rows and the edited ones — a cleared connection whose row emptied must
    stay on screen wearing its mark, or the clear is invisible exactly where
    it happened.
    """
    start = clamp_window(start)
    connected = {(p.row, p.col): p for p in points(cells)}
    drawn = _rows_to_draw(cells)
    for row in sorted({rc[0] for rc in edited}):
        if row not in drawn:
            drawn.append(row)

    # ─── AN UNUSED ROW HAS TO BE ARMED TO BE REACHABLE AT ALL ───────────────
    #
    # `_rows_to_draw` returns the rows the preset USES, so for the life of this
    # editor the touchable set was (rows already carrying a connection) x 61
    # columns. That let a patch be rewired and never EXTENDED: a preset that
    # does not already use `Noise` had no way to introduce it as a source.
    #
    # NOBODY NOTICED BECAUSE THE PROBE HAD THE SAME BLIND SPOT — its helper is
    # named `_empty_cell_in_a_used_row`, so what was measured and what was
    # reachable coincided exactly.
    #
    # `armed` is one row the caller has deliberately asked for, unioned in the
    # same way `edited` already is. It is a VIEW concern and not a device one:
    # the write is the measured CREATE either way, and an armed row that is
    # never written simply draws empty.
    if armed is not None and armed not in drawn:
        drawn.append(armed)
    drawn.sort()
    overflow = max(0, len(drawn) - VISIBLE_ROWS)

    out = []
    for row in drawn:
        entries = []
        for col in range(start, start + WINDOW):
            point = connected.get((row, col))
            entries.append({
                "row": row, "col": col,
                "value": point.value if point else 0,
                "muted": bool(point and point.muted),
                "brief": point.brief if point else "",
                "section": SECTION_OF[col],
                "connected": point is not None,
                "edited": (row, col) in edited,
            })
        out.append({"row": row, "name": haken.row_name(row), "cells": entries})

    return {
        "start": start,
        "span": WINDOW,
        "rows": out,
        "overflow": overflow,
        "columns": [{"column": c, "name": haken.col_name(c),
                     "section": SECTION_OF[c]}
                    for c in range(start, start + WINDOW)],
    }


# ── The help view ─────────────────────────────────────────────────────────────
# WHAT EACH ROW AND EACH COLUMN IS, IN HAKEN'S OWN WORDS — the content behind
# the editor's HELP button. Like the value palette it is a STATE of the grid's
# rectangle rather than a fourth modal; see the spec
# (docs/superpowers/specs/archive/2026-08-03-matrix-editor-interaction-design.md).
#
# TRANSCRIPTION AND NEVER INVENTION. `haken.MATRIX_ROW_NOTES` and
# `MATRIX_COLUMN_NOTES` are typed off the header, and where the header stops
# speaking — it annotates `cA1` and leaves `cA2`..`cA8` empty — the tables
# already say the POSITION ("Bank A, column 2") rather than guessing what the
# column does in the vendor's voice. So this function has no fallback text of
# its own: the tables are total over 0..16 and 0..60 by assertion in `haken`.


# ─── THE TOPIC KEYS — the help wiki's own anchor ids, load-bearing ──────────
#
# Every help row answers to a STABLE id since 2026-08-09 — `#row-direct1`,
# `#col-oscfilf1`, `#macro-46-88`, `#formula-field-w_shape` — the anchor-id
# contract the context-help access mockups state ("one contract, two
# renderers": on the panel the ids are keys into this table; in a browser the
# same id is a wiki anchor). `Matrix.beginHelp(topic)` opens the help view
# scrolled to and highlighting the row(s) a topic names; the "?" chips on the
# point band and the formula field editor are the emitters. Row/column ids
# are DERIVED from the vendor's own names (`help_anchor`), so they cannot
# drift from what the grid shows; formula-field ids carry the field KEY
# verbatim (underscores kept — `#formula-field-w_shape`), so they cannot
# drift from `_FORMULA_FIELD_ROWS`.


def help_anchor(kind: str, name: str) -> str:
    """The stable topic id one axis row answers to — `#row-direct1`."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return f"#{kind}-{slug}"


#: `#col-<slug> -> column`, for aiming: a column topic names a column that may
#: not be in the current window, and the window has to move to show it. Total
#: over 0..60 and collision-free by assertion, so a topic built from any
#: column's own name always resolves.
_COLUMN_OF_TOPIC: dict[str, int] = {
    help_anchor("col", haken.col_name(col)): col for col in range(COLUMNS)}
assert len(_COLUMN_OF_TOPIC) == COLUMNS, \
    "two column names slug to one help anchor — the topic contract is ambiguous"


def column_for_help_topic(topic: str) -> int | None:
    """Which column a `#col-…` topic names, or None for any other topic."""
    return _COLUMN_OF_TOPIC.get(topic)


def cell_help_topic(row: int, col: int) -> str:
    """The selected cell's own PAIR of topics, space-separated — the point
    band's "?" chip asks about both of its axes at once, and this is the one
    place the pair is derived so QML never re-slugs a name."""
    return (f"{help_anchor('row', haken.row_name(row))} "
            f"{help_anchor('col', haken.col_name(col))}")


def window_showing(col: int, start: int) -> int:
    """The nearest window start that puts `col` in view — unchanged when it
    already is."""
    if col < start:
        return clamp_window(col)
    if col >= start + WINDOW:
        return clamp_window(col - WINDOW + 1)
    return start


def _topic(group: str, name: str, note: str, category: str = "",
           topic: str = "") -> dict:
    """One prose row of the help — a VALUE class or a PAGE's route. `topic`
    is its own kind because these wrap to two lines where an axis note is
    one, and the delegate sizes on the kind."""
    return {"kind": "topic", "group": group, "name": name, "note": note,
            "category": category, "used": False, "section": "",
            "topic": topic}


#: THE VALUES — what a cell may hold, one row per class. Transcription
#: discipline as everywhere in this file: the axis names are the header's own
#: (`matW` "gated W", `matX` "concert pitch"), the macro-assignment ids are
#: `SSL_Mat_Poke`'s (`idXMacr` 27, `idYMacr` 28, `idZMacr` 29 — "macro
#: assignment for X component of formula"), and 10.30 for the prime bank is
#: `docs/HAKEN_ARCHIVE_CORPUS.md`'s dating — the vendor's archives predate it,
#: which is how real the distinction is. The formula row carries the one fact
#: that makes the grid and the macro row read as one instrument: a macro
#: reaches the patch THROUGH a formula's inputs.
VALUE_HELP: tuple[dict, ...] = (
    _topic("value", "CLEAR",
           "matNC — removes the connection outright. The picker's first "
           "swatch, and what a double tap on a populated cell sends.",
           topic="#value-clear"),
    _topic("value", "1 .. 9",
           "a constant — a fixed amount of the source row, scaled into the "
           "column.", "level", topic="#value-constant"),
    _topic("value", ".05 .. .90",
           "a fractional constant (matDec), in twelve stops; STEP walks them "
           "by 1/100. Finer (1/10000 exists) is deliberately not offered.",
           "mix", topic="#value-decimal"),
    _topic("value", "W X Y Z²",
           "the key's own expression, per note — W is gated, X is concert "
           "pitch. These move while you play; no knob moves them.", "time",
           topic="#value-axis"),
    _topic("value", "r² r³",
           "the source row's own value, squared or cubed.", "filter",
           topic="#value-power"),
    _topic("value", "A .. V",
           "a formula — an expression with X, Y and Z inputs, and each input "
           "can carry a macro (idXMacr/idYMacr/idZMacr). So ONE macro knob "
           "may move every cell naming that formula at once.", "tone",
           topic="#value-formula"),
    _topic("value", "A′ .. V′",
           "the second formula bank — its own twenty-two, added at firmware "
           "10.30. The prime is the half of the number saying which bank.",
           "tone_prime", topic="#value-formula-prime"),
)

#: THE PAGES — three routes into the instrument, then where each page's
#: controls actually go. The load-bearing sentence is the first one: NONE of
#: the pages writes a patch point, and two of the three routes are called
#: "matrix", which is exactly the confusion this section exists to prevent —
#: this module's own header states the first two apart. Ids are the shipped
#: parameter map's (`osmose.yaml`), transcribed rather than remembered.
PAGE_HELP: tuple[dict, ...] = (
    _topic("pages", "config",
           "s_Mat_Poke, stream 20 — the matrix's CONFIGURATION: voices, "
           "pedals, recirculator, bend range. The CONFIG view lists all 72.",
           topic="#page-config"),
    _topic("pages", "the patch",
           "bare ch16 ccRow/ccCol/ccMatVal — THIS grid, and only this grid. "
           "Not in any stream; no page below writes a cell.",
           topic="#page-patch"),
    _topic("pages", "controls",
           "plain ch1 CCs — the macros, FX dials, EQ, gains and levels.",
           topic="#page-controls"),
    _topic("pages", "MACROS",
           "ch1 CC 12-17 — and through a formula's X/Y/Z inputs a macro "
           "reaches the patch itself; see A .. V, opposite.",
           topic="#page-macros"),
    _topic("pages", "FX",
           "algorithm is poke 62; mix and the six dials are ch1 CCs "
           "(24, 20-23, 95, 96).", topic="#page-fx"),
    _topic("pages", "EQ",
           "tilt, frequency and mix are ch1 CCs 83, 84 and 85.",
           topic="#page-eq"),
    _topic("pages", "OUTPUT",
           "output stage is poke 16; the gains and the compressor are "
           "ch1 CCs.", topic="#page-output"),
    _topic("pages", "VOICE",
           "bend range is poke 40; its On Preset Load switch is poke 58.",
           topic="#page-voice"),
    _topic("pages", "ASSIGN",
           "the pedals are pokes 52 and 53; On Preset Load is poke 57.",
           topic="#page-assign"),
    _topic("pages", "PLAYING",
           "interval 48, Middle C 44, priority 6 — pokes; the mono switch "
           "is ch1 CC 9, the levels CCs 67 and 68.", topic="#page-playing"),
)


#: THE MACROS — who moves a formula's axis. The one section of the help whose
#: subject spans two other sections (a VALUE names a formula, a formula's
#: inputs name macros), written because the formula editor's macro picker is
#: where a player meets "knob vs internal" and "why are 46 and 88 missing" —
#: the context-help mockups' own second context. Transcription discipline as
#: everywhere in this file, each fact from a measured or vendor-stated
#: source: the KNOB/INTERNAL split is `_macro_choices`' own (the header's "0 =
#: no macro, 1..90 = i..vi,m7..m90"), CC 12-17 and the refusal of n < 7 are
#: `haken.macro_address`'s, the 14-bit fraction-first form is measured
#: (`probe_macro_lsb.py test`), the 11-of-596 figure is
#: `docs/LIBRARY_SURVEY.md`'s, and the 46/88 arithmetic is `CC117_MACROS`'
#: own comment — `102 + (46-31)` and `102 + (88-73)` both land on CC 117.
MACRO_HELP: tuple[dict, ...] = (
    _topic("macro", "none (0)",
           "zero is \"no macro\", never a macro's address — the axis sits "
           "unmoved by any knob. Every macro picker's own NONE tier.",
           "macro", topic="#macro-none"),
    _topic("macro", "i .. vi",
           "the six front-panel knobs — plain ch1 CC 12-17. The picker's "
           "KNOB tier; macro_address refuses n < 7 for the same reason.",
           "macro", topic="#macro-knob"),
    _topic("macro", "m7 .. m90",
           "eighty-four more, addressable over MIDI — 14-bit, the fraction "
           "CC first. Rarely used: 11 of 596 library presets touch one.",
           "macro", topic="#macro-internal"),
    _topic("macro", "46 · 88",
           "the CC 117 collision — both macros' own MSB is CC 117, the DSP "
           "ping that silently disables local control. Naming one in a "
           "formula is harmless; writing its value live is not. The pickers "
           "offer neither.", "macro", topic="#macro-46-88"),
)


#: THE FORMULA FIELDS — one row per editable stream-19 id: the header's own
#: line on the id, READ from the reader's derived copy at import, then this
#: project's sentence. Keyed by `_FORMULA_FIELD_ROWS`' own keys so
#: `#formula-field-<key>` — the formula editor's "?" chip — can never name a
#: field this table forgot: the assert below is the drift guard, and it
#: fails at import, not in a delegate. `measured` marks are §10's.
_FORMULA_FIELD_SOURCES: dict[str, tuple[str, str]] = {
    "operator": ("idFormOp",
                 "Which expression joins W, X, Y and Z (fAdd is W+X+Y+Z)."),
    "w_shape": ("idSgW", "Constant, gate, sg 1-5, delay tap or row RMS."),
    "w_shape_accessory": ("idShapeW",
                          "Which half applies depends on W SHAPE beside it."),
    "w_height": ("idHeightW", "The one continuous magnitude on these pages."),
    "w_negative": ("idNegW", "The sign W HEIGHT's magnitude wears."),
    "w_multiplier": ("idMultW", ""),
    "w_scale": ("idScaleW",
                ("The header names its values (wNone, wMacro, wDivFings...) "
                 "and gives the id itself no note.")),
    "w_scale_macro": ("idSWMacr", "Zero-based: raw N names idXMacr's N+1. Measured."),
    "x_macro": ("idXMacr", "See THE MACROS, opposite."),
    "x_multiplier": ("idMultX", "The same order-of-magnitude vocabulary as W's."),
    "y_macro": ("idYMacr", ""),
    "y_multiplier": ("idMultY", "The same vocabulary."),
    "z_macro": ("idZMacr", ""),
    "z_multiplier": ("idMultZ", "The same vocabulary."),
    "blend": ("idBlend",
              "Seven of its nine values have no header gloss and stay coded."),
    "blend_macro": ("idBlMacForm", "Zero-based, like idSWMacr. Measured."),
}


def _formula_field_note(identifier: str, sentence: str) -> str:
    head = f"{identifier} · poke {haken_header.value(identifier)}"
    gloss = haken_header.note(identifier)
    text = f"{head} — {gloss}" if gloss else head
    return f"{text}. {sentence}" if sentence else text


_FORMULA_FIELD_HELP_NOTES: dict[str, str] = {
    key: _formula_field_note(*source)
    for key, source in _FORMULA_FIELD_SOURCES.items()}
assert set(_FORMULA_FIELD_HELP_NOTES) == {f.key for f in _FORMULA_FIELD_ROWS}, \
    "the formula-field help and the editor's field table have drifted apart"

FORMULA_FIELD_HELP: tuple[dict, ...] = tuple(
    _topic("formula", field.label, _FORMULA_FIELD_HELP_NOTES[field.key],
           topic=f"#formula-field-{field.key}")
    for field in _FORMULA_FIELD_ROWS)


def row_choices(cells: dict[tuple[int, int], Cell]) -> list[dict]:
    """All seventeen source rows, saying which the loaded preset already uses.

    THE LIST IS THE WHOLE POINT: `grid` draws only the rows a preset uses, so
    the seventeen are the only place a player can see that `Noise` exists and
    this sound does not use it. `used` is what separates "rewire" from "extend"
    — and it is a fact about the loaded patch, so it moves with the preset.

    `count` is how many connections the row already carries, because "used" is
    a yes/no and a row with one point is a different proposition from one with
    nine when you are deciding where to add.
    """
    counts: dict[int, int] = {}
    for point in points(cells):
        counts[point.row] = counts.get(point.row, 0) + 1
    return [{"row": row,
             "name": haken.MATRIX_ROWS[row],
             "note": haken.MATRIX_ROW_NOTES[row],
             "count": counts.get(row, 0),
             "used": counts.get(row, 0) > 0}
            for row in range(ROWS)]


def help_entries(cells: dict[tuple[int, int], Cell], start: int,
                 values_first: bool = False,
                 topics: tuple[str, ...] = ()) -> list[dict]:
    """Every axis the grid can currently show, named and explained — and,
    since 2026-08-03, WHAT A CELL MAY HOLD and HOW THE PAGES REACH THE
    INSTRUMENT, because the axes were the only third of a cell the help
    explained and the owner asked for the other two.

    ALL seventeen rows and the WINDOW's twelve columns. The rows are few enough
    to state completely — a reader asking "what is the Multiply Row?" should
    not have to first wire something into it — where the columns come on
    screen through the navigator, so the help follows the window exactly as
    the grid does. `used` marks the preset's own rows so the list reads
    against the grid above it.

    `{"kind": "caption"|"row"|"col"|"topic", "group": ...}` — one flat list
    still, because it is one table of facts; `group` is what lets the QML lay
    it out as TWO columns (sources + pages left, destinations + values right)
    with a `filter` per side instead of layout arithmetic in a delegate. Each
    caption carries the group it heads, so the split needs no positional
    knowledge.

    `values_first` puts the VALUES section ahead of the destinations in the
    flat list — and therefore at the top of the right lane, since the QML
    filter preserves order. The model passes it when help was entered FROM
    THE PICKER, where the question being asked is what a letter means and the
    destination columns are a page the reader just left.

    ...AND TWO MORE SECTIONS SINCE 2026-08-09, both from the context-help
    access design: THE MACROS (who moves an axis — the macro picker's own
    questions) join the left lane, THE FORMULA FIELDS (the editable
    stream-19 ids, in the header's words) join the right, so the formula
    editor's "?" chips have entries to aim at.

    `topics` marks rows: every entry carries its stable anchor id in
    `topic` ("" on captions), and `hit` is whether that id was asked for —
    the QML scrolls to the first hit and highlights every one. An unknown
    topic simply matches nothing here; the MODEL is where an unknown topic
    is refused loudly (`Matrix._aim_help` warns), because this function
    cannot know whether a missing `#col-…` is a typo or merely out of the
    window it was told to describe.
    """
    start = clamp_window(start)
    in_use = set(used_rows(cells))
    out: list[dict] = [{"kind": "caption", "group": "row",
                        "text": "THE SOURCE ROWS — all seventeen"}]
    for row in range(ROWS):
        out.append({"kind": "row", "group": "row",
                    "name": haken.row_name(row),
                    "note": haken.row_note(row), "used": row in in_use,
                    "section": "",
                    "topic": help_anchor("row", haken.row_name(row))})
    out.append({"kind": "caption", "group": "pages",
                "text": "THE PAGES — three routes into the instrument"})
    out.extend(PAGE_HELP)
    out.append({"kind": "caption", "group": "macro",
                "text": "THE MACROS — who moves an axis"})
    out.extend(MACRO_HELP)

    values: list[dict] = [{"kind": "caption", "group": "value",
                           "text": "THE VALUES — what a cell may hold"}]
    values.extend(VALUE_HELP)
    columns: list[dict] = [{"kind": "caption", "group": "col",
                            "text": "THE DESTINATION COLUMNS — the twelve "
                                    "in view"}]
    for col in range(start, start + WINDOW):
        columns.append({"kind": "col", "group": "col",
                        "name": haken.col_name(col),
                        "note": haken.col_note(col), "used": False,
                        "section": SECTION_OF[col],
                        "topic": help_anchor("col", haken.col_name(col))})
    fields: list[dict] = [{"kind": "caption", "group": "formula",
                           "text": "THE FORMULA FIELDS — what the editor "
                                   "writes"}]
    fields.extend(FORMULA_FIELD_HELP)
    fields.append({"kind": "caption", "group": "config",
                   "text": "THE CONFIG EDITOR — oscillators, filters, "
                           "rows & shapes"})
    fields.extend(config_fields.CONFIG_FIELD_HELP)
    out += (values + columns if values_first else columns + values) + fields
    # COPIED before marking: the topic tuples above are module-level
    # constants shared by every call, and writing `hit` into them directly
    # would leave one open's aim smeared over the next.
    wanted = set(topics)
    marked = []
    for entry in out:
        entry = dict(entry)
        entry.setdefault("topic", "")
        entry["hit"] = bool(entry["topic"]) and entry["topic"] in wanted
        marked.append(entry)
    return marked


def help_topics(cells: dict[tuple[int, int], Cell], start: int) -> frozenset:
    """Every topic id the help can currently answer — the model's own
    validity check before it aims, and the drift test's subject."""
    return frozenset(e["topic"] for e in help_entries(cells, start)
                     if e["topic"])


# ── The value palette ─────────────────────────────────────────────────────────
# WHAT A CELL MAY BE SET TO, LAID OUT LIKE THE GRID ITSELF.
#
# Sixty-one values is too many for a row of buttons and too few to be worth a
# search. What it IS, though, is exactly the shape of the thing already on
# screen — `WINDOW` columns of `VISIBLE_ROWS` rows, at a cell size measured
# against a fingertip — so the palette takes the grid's own geometry and its own
# place on the page. Tapping VALUE swaps one for the other and the selected-point
# band stays underneath saying which cell is being edited.
#
# THAT IS WHY IT IS NOT A MODAL. `MatrixPointBand` already records the argument
# against a drill-down: this page is reached from another modal, so a third
# level has no way back that is visible from the top. Swapping the grid for a
# palette in the same rectangle has no navigation at all — the band under it is
# unchanged, and cancelling puts the grid back.
#
# ─── THE ROWS ARE THE VALUE CLASSES, WHICH IS THE WHOLE LEGEND ──────────────
#
# The grid's left-hand column names the source row; here it names the class, so
# the two read the same way and the palette needs no caption of its own. The
# classes are `haken.CellValue`'s own and not a grouping invented here.
#
# ─── WHAT IT CANNOT REACH, STATED RATHER THAN HIDDEN ────────────────────────
#
# `ccMatDecLo` — the .00xx digits. A fractional constant is `dec_hi / 100 +
# dec_lo / 10000`, and this offers twelve values of `dec_hi` and no way to say
# anything about `dec_lo` at all. That is deliberate: a touch panel across a
# synthesizer is not where anybody dials one part in ten thousand, and the two
# digits would need a keypad this band has no room for.
#
# THESE TWELVE STOPS ARE NOW THE ONLY FRACTIONS A FINGER CAN REACH. STEP
# left the band on 2026-08-03 ("+/- don't seem to be used much"), so the
# palette now picks the neighbourhood alone and nothing walks it.
#
# That is a reason to restore STEP or to widen the palette, and it is the
# OWNER'S call rather than a defect: the road back is one QML control
# (`Matrix.step` and `haken.nudge_cell_at` both still stand).
#
# A cell the device sent with a nonzero `dec_lo` still READS correctly
# everywhere; it simply cannot be reproduced from the palette. `set_cell_value`
# takes both, so nothing below this is the limit.

#: Twelve fractional constants, as `ccMatDecHi`. Twentieths to 0.25 and then
#: tenths: the low end is where a modulation depth is chosen and the high end
#: is where a constant is being used as a gain, which wants coarser steps.
DECIMAL_STOPS: tuple[int, ...] = (5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90)

#: A value class to one of `Theme`'s categories. The pairing is arbitrary in
#: the sense that no meaning links `formula` to `tone` — what matters is that
#: the classes are TOLD APART at a glance and that each keeps its colour
#: between sessions, which is the same job the section colours do in the grid.
#:
#: `tone_prime` is DERIVED in `gen_hues.py` — the tone hue a lightness step
#: up — so the prime bank reads as the same family at a glance and a
#: different bank on inspection. On top of the family colour, each formula
#: LETTER carries its own slight hue (`Theme.formulaColour`, a 26-degree arc
#: centred on tone's own hue); the family category is what the SAVER colours
#: bonds by, deliberately — forty-four near-identical hues on a 2px line say
#: nothing, so the divergence is stated where it is made
#: (`MoleculeSaver.kindCategory`, until that piece's removal on 2026-09-25).
PALETTE_CATEGORY: dict[str, str] = {
    "formula": "tone",
    "formula_prime": "tone_prime",
    "axis": "time",
    "constant": "level",
    "decimal": "mix",
    "power": "filter",
}


def value_palette() -> list[dict]:
    """Every value a patch point may be set to, in rows of at most `WINDOW`.

    `{"name": …, "cells": [{"value", "dec_hi", "brief", "kind"} …]}` per row —
    deliberately the same shape `grid()` returns, so the QML draws both with
    one delegate and a cell is the same size and the same target in each.

    A SHORT ROW IS LEFT SHORT rather than padded or rebalanced. The classes are
    what the rows mean; splitting the twenty-two formulas evenly across three
    rows of eight would read as an arbitrary wrap, where twelve-then-ten reads
    as one class continuing.
    """
    def cell(value: int, dec_hi: int = 0) -> dict:
        kind = value_kind(value)
        return {"value": value, "dec_hi": dec_hi, "dec_lo": 0,
                "brief": short_value_name(value, dec_hi, 0) or "—",
                "name": value_name(value, dec_hi, 0),
                "kind": kind,
                # THE SWATCH STATES ITS OWN COLOUR CATEGORY, where a patch
                # point's cell derives one from the SECTION of the column it
                # lands in. Both end up in `Theme.categoryColour`, and the
                # difference is what they are colouring: a patch point is
                # coloured by WHERE IT GOES, which is the thing the grid is
                # read against, and a swatch has no destination — it is coloured
                # by WHAT IT IS. Inventing a fake `section` for it would have
                # the cell infer a destination that does not exist.
                "category": PALETTE_CATEGORY.get(kind, ""),
                # An entry is "connected" in the sense the cell means it —
                # something is there to draw — for everything but `matNC`,
                # which is the REMOVE swatch and is drawn as the empty cell it
                # produces.
                "connected": value != int(haken.CellValue.NONE),
                "muted": False}

    V = haken.CellValue
    rows = [
        # `matNC` first, and it is the DELETE. It is the same message as any
        # other value — `ccMatVal` 0 — so it belongs among them rather than
        # behind a separate button that would imply a separate mechanism.
        # CALLED `CLEAR` because the picker is where clearing LIVES now — the
        # owner's word for it, and the double tap on a populated cell is the
        # shortcut to this same message, not a different capability.
        ("CLEAR", [cell(int(V.NONE))]),
        ("AXIS", [cell(v) for v in range(int(V.W), int(V.Z_SQUARED) + 1)]
                 + [cell(int(V.SQUARE)), cell(int(V.CUBE))]),
        ("CONSTANT", [cell(v) for v in range(int(V.ONE), int(V.NINE) + 1)]),
        ("FRACTION", [cell(int(V.DECIMAL), stop) for stop in DECIMAL_STOPS]),
    ]
    # The two formula banks, twelve to a row. A'..V' is a SEPARATE bank and not
    # decoration — the vendor's archive format predates it, so anything that
    # drops the prime is throwing away the half of the number that says which.
    for label, first in (("FORMULA", int(V.FORMULA_A)),
                         ("FORMULA ′", int(V.FORMULA_A_PRIME))):
        letters = [cell(first + n) for n in range(22)]
        rows.append((label, letters[:WINDOW]))
        rows.append(("", letters[WINDOW:]))

    return [{"name": name, "cells": cells} for name, cells in rows]


# ── What the screensavers read ────────────────────────────────────────────────
# docs/superpowers/specs/2026-12-01-patch-savers-design.md §5.3. A point's
# `value` is a CODE, never an amount, so a drawing that wants a size gets one
# here — the point's own number where it carries one, a fixed size by kind
# otherwise — and never decodes cell values in QML.

#: The fixed sizes, by what the value is. An axis is the whole of playing; a
#: formula is built from the axes; a power reshapes its row.
_SIZE_BY_KIND = {"axis": 1.0, "formula": 0.8, "formula_prime": 0.8}


def magnitude(point: Point) -> float:
    """0..1 — how BIG a drawing should make this point."""
    value = haken.CellValue
    if point.value == value.DECIMAL:
        return point.decimal
    if value.ONE <= point.value <= value.NINE:
        return (point.value - value.ONE + 1) / 9
    if point.value == value.SQUARE:
        return 0.7
    if point.value == value.CUBE:
        return 0.85
    return _SIZE_BY_KIND.get(point.kind, 0.5)


def touched(point: Point) -> bool:
    """Whether PLAYING reaches this point: its value is an axis (W/X/Y/Z) or
    a formula, which is built from the axes. Rows are signal sources, not the
    performance — this is where the hands enter the matrix."""
    return point.kind in ("axis", "formula", "formula_prime")


#: The source rows' families, for colouring a row that has no section.
ROW_FAMILIES = ("oscfil", "bank", "audio", "sub", "direct", "other")


def row_family(row: int) -> str:
    name = haken.row_name(row)
    for prefix, family in (("OscFil", "oscfil"), ("Bank", "bank"),
                           ("Audio", "audio"), ("Sub", "sub"),
                           ("Direct", "direct"), ("NegDirect", "direct")):
        if name.startswith(prefix):
            return family
    return "other"
