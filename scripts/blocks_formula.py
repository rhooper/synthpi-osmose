################################################################################
# blocks_formula.py — one formula's face: where each term comes from, and
# what happens to it on the way.
#
# WHAT WAS WRONG, and why this file exists
#   The old face rendered an axis as
#       X: 0.00→1.00 · kHz · ×1
#   and never said where X CAME FROM. Measured across the 967 formulas in
#   the raw captures available when this was written: X's source was absent
#   from 967 of 967 — and worse, the X ROW ITSELF was drawn for only 83 of
#   them, because the face skipped any axis whose vertical span was flat and
#   whose macro was unset. `idXMacr` is ZERO in all 967, so the one branch
#   that could have kept an X row alive could never fire.
#
#   Two more absences the same measurement turned up:
#     - `idScaleW` is `wMacro` in 411 of 967 formulas, and the old face read
#       only ids 27/28/29 and 68 when deciding which macro drives what. So
#       411 real macro→formula connections were missing from the picture.
#     - the shelves, the pivot note, the sign flags and the secondary
#       (blend) set were never drawn at all — 714 formulas have a Y shelf
#       that is not the default, 760 have a secondary W height, 356 a
#       secondary Z.
#
# THE ROW GRAMMAR — six fixed slots, so W/X/Y/Z read as one table:
#
#     AXIS ← SOURCE · GEOMETRY · CURVE · AMOUNT · MACRO
#
#   A FLAT AXIS IS DRAWN, NOT SKIPPED. §9 of docs/EAGANMATRIX_FORMULAS.md
#   states the discipline for W and it applies identically to X: "the shape
#   and the multiplier are both real facts about the block, and the term
#   still contributes nothing, and the face says all three things rather
#   than only the 'so what' of them". A silence and a real flat axis are
#   otherwise indistinguishable.
#
# `?` MEANS ABSENT, `0` MEANS ZERO. `Dump.formulas` carries only the ids a
#   block actually sent, and the old face read every one through
#   `ids.get(id, 0)` — turning "this capture does not say" into "the device
#   says zero". Every read here is an explicit `in ids` test.
#
# THE UNIT ON THE HORIZONTAL SPAN, and why only X gets one
#   `idHBegX`/`idHEndX` are documented as "0..12", with no unit. For X the
#   reading is direct: `idZeroX` is a NOTE NUMBER ("note number for zero X
#   component"), so the horizontal axis is keyboard distance and 0..12 is
#   semitones from that pivot. For Y and Z the header states the range and
#   nothing states a unit, so this says a bare `0–12`.
#   CLAUDE.md: "A UNIT THIS PROJECT CANNOT SOURCE IS WORSE THAN NO UNIT."
#
# NO HARDWARE, NO NETWORK.
################################################################################

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# No E402 suppression is owed: the only statement above is a CALL, and E402
# permits a call while refusing an assignment (CLAUDE.md's own trap).
from osmose.core import patch_points as PP
from osmose.wire import matrix_names as MN

#: How complete a formula block is, and therefore how much the face may say.
#: Extends the old boolean `partial` set rather than inventing a second
#: mechanism beside it.
FULL, PARTIAL, SUBSET, ABSENT = "full", "partial", "subset", "absent"

#: The 79 ids a real stream-19 read carries.
FULL_ID_COUNT = 79


@dataclass(frozen=True)
class Axis:
    """One term's ids. Named after the vendor's own, so the table can be
    checked against docs/EAGANMATRIX_FORMULAS.md §3 line by line."""
    name: str
    source: str                 # where the term comes from, in plain words
    v_beg: int                  # idVBeg*
    v_end: int                  # idVEnd*
    h_beg: int                  # idHBeg*
    h_end: int                  # idHEnd*
    trans: int                  # idTrans*
    mult: int                   # idMult*
    macro: int                  # id*Macr
    neg_beg: int                # idNegBeg*
    neg_end: int                # idNegEnd*
    v2_beg: int                 # idVBeg*2  — the secondary set the blend
    v2_end: int                 # idVEnd*2    crossfades to
    unit: str = ""              # only X can source one; see the header


#: Sources are quoted from docs/EAGANMATRIX_AS_MODULAR.md §12's input table
#: and docs/TERMINOLOGY.md, both marked measured/vendor. Nothing new is
#: claimed here.
AXES = (
    Axis("X", "key pitch", 45, 46, 43, 49, 85, 1, 27, 15, 17, 75, 76, " st"),
    Axis("Y", "aftertouch lean", 51, 52, 53, 54, 55, 2, 28, 19, 21, 77, 78),
    Axis("Z", "press", 58, 59, 60, 61, 62, 3, 29, 23, 25, 79, 80),
)

#: X only: the note number the horizontal axis pivots on.
ID_ZERO_X = 44
ID_QUANT_X = 112

#: W's own drive chain (§9/§10 of docs/EAGANMATRIX_FORMULAS.md).
ID_OPERATOR, ID_BLEND, ID_SG_W, ID_MULT_W = 38, 39, 40, 41
ID_HEIGHT_W, ID_NEG_W, ID_SHAPE_W = 42, 13, 50
ID_SCALE_W, ID_SCALE_MACRO_W, ID_BLEND_MACRO = 66, 67, 68
ID_HEIGHT_W2, ID_ALL_W = 73, 124
ID_PERSIST, ID_INTERP, ID_RELUCT = 63, 48, 96
#: ...and their secondaries, which the blend crossfades toward. `idPersist2`
#: is the id §4's own worked example turns on: "what differs between the two
#: sets is idVEndY 98 against 100 and idPersist 0 against 90 — so the blend is
#: essentially a persistence control."
ID_PERSIST2, ID_INTERP2, ID_RELUCT2 = 81, 82, 97

#: `idScaleW` values that mean "a macro drives W's scale". MEASURED: 411 of
#: 967 formulas in the corpus, every one of them naming macros i..vi through
#: `idSWMacr` — and `idSWMacr` is ZERO-BASED, which is why `+ 1` appears
#: wherever it is read (`PP.ZERO_BASED_MACRO_KEYS`, measured 2026-08-06).
W_SCALE_IS_MACRO = (1, 2)

#: `idBlend` value for "crossfade under a macro". The old face drew a macro
#: edge for ANY non-zero blend, which is wrong for the other blend modes.
BLEND_IS_MACRO = 3

_MISSING = "?"


def value_word(poke: int, value: int) -> str:
    """One id's value in the best words this project can SOURCE.

    `PP.FORMULA_VALUE_ENGLISH` where the panel already englishifies an id
    (the operator, the blend, W's shape and scale, the multipliers), and the
    vendor's own token from `MN.formula_value_name` where it does not — the
    transfer functions have no English anywhere in this tree, so `xKHz` is
    what the header calls it and inventing "kHz curve" here would be a unit
    this project cannot source.
    """
    english = PP.FORMULA_VALUE_ENGLISH.get(poke)
    if english and value in english:
        return english[value]
    return MN.formula_value_name(poke, value) or f"value {value}"


def _raw(ids: dict[int, int], poke: int) -> int | None:
    """ABSENT IS NOT ZERO. Returns None when the block never carried the id."""
    return ids.get(poke) if poke in ids else None


def _signed(ids: dict[int, int], value_id: int, sign_id: int) -> str:
    """A vertical endpoint, signed by its own Neg flag — the same shape
    `PP._formula_w_height` already uses for `idHeightW`/`idNegW`. The old
    face dropped every one of these flags; 48 formulas in the corpus set an
    X sign, and the reading was silently wrong for all of them."""
    value = _raw(ids, value_id)
    if value is None:
        return _MISSING
    sign = -1 if _raw(ids, sign_id) else 1
    return f"{sign * value / 100:+.2f}" if sign < 0 else f"{value / 100:.2f}"


def state_of(ids: dict[int, int], *, reconstructed: bool) -> str:
    if reconstructed:
        return SUBSET
    return FULL if len(ids) >= FULL_ID_COUNT else PARTIAL


def w_source(ids: dict[int, int]) -> str:
    """`idSgW` through the vendor's own vocabulary.

    The old face computed `f"SG{(w_src_v - 2) % 5 + 1}"`, which maps the
    b-twins (values 7..11, `wSg1b`..`wSg5b`) onto SG1..SG5 and loses the
    distinction. `FORMULA_VALUE_ENGLISH[40]` already names all fourteen.
    """
    value = _raw(ids, ID_SG_W)
    if value is None:
        return _MISSING
    return value_word(ID_SG_W, value)


def w_shape_note(ids: dict[int, int]) -> str:
    """`idShapeW` is context-dependent — a delay tap number or a shape,
    decided by `idSgW`. `PP` already resolves that; do not re-derive it."""
    config = {"w_shape": ids.get(ID_SG_W, 0),
              "w_shape_accessory": ids.get(ID_SHAPE_W, 0)}
    if ID_SG_W not in ids or ID_SHAPE_W not in ids:
        return ""
    return PP._formula_w_shape_accessory(config) or ""


def multiplier(ids: dict[int, int], poke: int) -> str:
    value = _raw(ids, poke)
    if value is None:
        return _MISSING
    return PP._MULTIPLIER_ENGLISH.get(value, f"× ?{value}")


def macro_for(ids: dict[int, int], poke: int, *, zero_based: bool = False):
    """The macro NUMBER driving something, or None. Zero-based ids
    (`idSWMacr`, `idBlMacForm`) are translated at this one boundary."""
    value = _raw(ids, poke)
    if value is None:
        return None
    n = value + 1 if zero_based else value
    return n if n >= 1 else None


def w_macro(ids: dict[int, int]):
    """W's macro comes through `idScaleW`+`idSWMacr`, not through an
    `id*Macr`. Missing this is what left 411 connections undrawn."""
    if _raw(ids, ID_SCALE_W) not in W_SCALE_IS_MACRO:
        return None
    return macro_for(ids, ID_SCALE_MACRO_W, zero_based=True)


def blend_macro(ids: dict[int, int]):
    if _raw(ids, ID_BLEND) != BLEND_IS_MACRO:
        return None
    return macro_for(ids, ID_BLEND_MACRO, zero_based=True)


def axis_macro(ids: dict[int, int], axis: Axis):
    return macro_for(ids, axis.macro)


# ------------------------------------------------------------------ the rows

def w_row(ids: dict[int, int]) -> tuple[str, bool]:
    """`(text, idle)` for the W term. `idle` means the term is real and
    contributes nothing — stated, never hidden."""
    height = _raw(ids, ID_HEIGHT_W)
    if height is None:
        geometry = _MISSING
        idle = False
    else:
        sign = -1 if _raw(ids, ID_NEG_W) else 1
        geometry = f"height {sign * height / 100:+.2f}"
        idle = height == 0
    shape = w_shape_note(ids)
    source = w_source(ids) + (f" · {shape}" if shape else "")
    scale = _raw(ids, ID_SCALE_W)
    if scale:
        source += f" · scaled by {value_word(ID_SCALE_W, scale)}"
    return (f"W ← {source} · {geometry}{' idle' if idle else ''} · "
            f"{multiplier(ids, ID_MULT_W)}"), idle


def axis_row(ids: dict[int, int], axis: Axis) -> tuple[str, bool]:
    """`(text, idle)` for one of X/Y/Z, in the six-slot grammar."""
    source = axis.source
    if axis.name == "X":
        zero = _raw(ids, ID_ZERO_X)
        source += f", zero {note_of(zero)}" if zero is not None else ""

    beg, end = (_signed(ids, axis.v_beg, axis.neg_beg),
                _signed(ids, axis.v_end, axis.neg_end))
    h_beg, h_end = _raw(ids, axis.h_beg), _raw(ids, axis.h_end)
    span = f"{beg}→{end}"
    if h_beg is not None and h_end is not None:
        span += f" across {h_beg}–{h_end}{axis.unit}"
    idle = (_raw(ids, axis.v_beg) == 0 and _raw(ids, axis.v_end) == 0)

    curve = _raw(ids, axis.trans)
    curve_txt = value_word(axis.trans, curve) if curve is not None \
        else _MISSING
    if axis.name == "X" and _raw(ids, ID_QUANT_X):
        curve_txt += " · quantised"

    return (f"{axis.name} ← {source} · {span}{' idle' if idle else ''} · "
            f"{curve_txt} · {multiplier(ids, axis.mult)}"), idle


def note_of(nn: int) -> str:
    names = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
    return f"{names[nn % 12]}{nn // 12 - 1}"


def blend_row(ids: dict[int, int], macro_word) -> str:
    """ONE line for the secondary set, naming only what actually DIFFERS.

    This reproduces §4's own prose finding about "the analog" mechanically —
    "what differs between the two sets is idVEndY 98 against 100 and
    idPersist 0 against 90 — so the blend is essentially a persistence
    control" — rather than printing twelve secondary ids and leaving the
    reader to diff them.
    """
    mode = _raw(ids, ID_BLEND)
    if not mode:
        return ""
    name = value_word(ID_BLEND, mode)
    who = blend_macro(ids)
    head = f"blend ⇄ {name}"
    if who:
        head += f" · {macro_word(who)}"

    differs = []
    for axis in AXES:
        for primary, secondary, what in ((axis.v_beg, axis.v2_beg, "starts"),
                                         (axis.v_end, axis.v2_end, "ends")):
            a, b = _raw(ids, primary), _raw(ids, secondary)
            if a is not None and b is not None and a != b:
                differs.append(f"{axis.name} {what} {b / 100:.2f} "
                               f"(was {a / 100:.2f})")
    a, b = _raw(ids, ID_HEIGHT_W), _raw(ids, ID_HEIGHT_W2)
    if a is not None and b is not None and a != b:
        differs.append(f"W height {b / 100:+.2f} (was {a / 100:+.2f})")
    for primary, secondary, word in ((ID_PERSIST, ID_PERSIST2, "persist"),
                                     (ID_INTERP, ID_INTERP2, "interp"),
                                     (ID_RELUCT, ID_RELUCT2, "reluct")):
        a, b = _raw(ids, primary), _raw(ids, secondary)
        if a is not None and b is not None and a != b:
            differs.append(f"{word} {b} (was {a})")
    if differs:
        head += " — secondary: " + " · ".join(differs)
    return head


def tail_row(ids: dict[int, int]) -> str:
    bits = []
    for poke, word in ((ID_PERSIST, "persist"), (ID_INTERP, "interp"),
                       (ID_RELUCT, "reluct")):
        value = _raw(ids, poke)
        bits.append(f"{word} {value if value is not None else _MISSING}")
    if _raw(ids, ID_ALL_W):
        bits.append("W zone repeats every octave")
    return " · ".join(bits)


def operator_line(ids: dict[int, int]) -> str:
    value = _raw(ids, ID_OPERATOR)
    if value is None:
        return _MISSING
    token = MN.formula_value_name(ID_OPERATOR, value) or f"operator {value}"
    return f"{token}   {PP.FORMULA_OPERATOR_EXPRESSIONS.get(token, '')}".strip()


def state_tag(state: str, ids: dict[int, int]) -> str:
    """What this face is missing — and NOTHING when it is missing nothing.

    It used to say "captured ✓ · 79 of 79 ids" on every complete face, which
    is the overwhelming majority of them: a line repeated on twenty-two boxes
    saying everything is fine, costing a row each and teaching the eye to
    skip exactly where a real gap would appear. Silence is the right report
    for the ordinary case; `state_colour` makes the exceptions red.
    """
    if state == FULL:
        return ""
    if state == PARTIAL:
        return f"INCOMPLETE — {len(ids)} of {FULL_ID_COUNT} ids captured"
    return f"INCOMPLETE — scan subset, {len(ids)} ids; geometry needs a capture"


#: `Theme.alert`'s own hex — the panel's word for "this is not right".
ALERT = "#F54842"
QUIET = "#8b98a9"


def state_colour(state: str) -> str:
    return QUIET if state == FULL else ALERT


# ------------------------------------------------------------ the glyphs
#
# A value -> the name of a glyph in `blocks_draw._SHAPE_BODIES`, or "" for
# no glyph at all. "" IS A REAL ANSWER HERE and the common one at the edges:
# the header names only some values, and `blocks_draw.glyph()` already draws
# nothing for a kind it does not know, so an unnamed value falls through to
# no picture rather than to a guessed one — the same discipline `slot` keeps
# for the seven bank columns the vendor declines to explain.

#: `idShapeW` value -> glyph, for the thirteen the header names densely.
#: The four sparse `wSampHold*` anchors (13, 34, 35, 56) are S&H too, and
#: get the same glyph: the header names them individually and they differ
#: only in WHICH row or formula is sampled, which is not a shape.
_SHAPE_GLYPH: dict[int, str] = {
    0: "shape_ramp_up", 1: "shape_ramp_dn", 2: "shape_pulse",
    3: "shape_pulse_end", 4: "shape_triangle", 5: "shape_hann",
    6: "shape_gentle_up", 7: "shape_steep_up", 8: "shape_gentle_dn",
    9: "shape_steep_dn", 10: "shape_square", 11: "shape_sine",
    12: "shape_samphold", 13: "shape_samphold", 34: "shape_samphold",
    35: "shape_samphold", 56: "shape_samphold",
}

#: `idTransX` (85) -> glyph. Twelve named values.
_TRANS_X_GLYPH: dict[int, str] = {
    0: "shape_octaves", 1: "shape_khz", 2: "shape_linear",
    3: "shape_gentle_s", 4: "shape_squared", 5: "shape_sqroot",
    6: "shape_two_step", 7: "shape_three_step", 8: "shape_graph",
    9: "shape_off", 10: "shape_off", 11: "shape_steep_s",
}

#: `idTransY`/`idTransZ` (55, 62) -> glyph. Ten named values — the same
#: family as X minus its two pitch-specific mappings, which is why the
#: numbering differs and why this is a second table rather than an offset.
_TRANS_YZ_GLYPH: dict[int, str] = {
    0: "shape_linear", 1: "shape_gentle_s", 2: "shape_squared",
    3: "shape_sqroot", 4: "shape_two_step", 5: "shape_three_step",
    6: "shape_graph", 7: "shape_off", 8: "shape_off", 9: "shape_steep_s",
}


def w_shape_glyph(ids: dict[int, int]) -> str:
    """The glyph for the shape this formula reads, or "" when `idShapeW` is
    not a shape at all.

    THE CONTEXT RULE IS NOT RE-DERIVED HERE. `idShapeW` means a delay TAP
    NUMBER when `idSgW` is `wDelay`, and nothing at all when `idSgW` is
    `wSgConstant`, `wSgGated` or `wRMS` — and the two readings collide at
    value 3 (`wLastTap` against `wPulseEnd`), so reading the number without
    its context is how a tap gets drawn as a pulse.
    `patch_points._formula_w_shape_accessory` already resolves it and is
    asked first; a glyph is only looked up when it returns a real shape
    NAME, which by construction it does only in the generator contexts.
    """
    if w_shape_note(ids) == "":
        return ""
    if ID_SG_W not in ids or ids[ID_SG_W] not in PP._SGW_SHAPE_GENERATORS:
        return ""
    return _SHAPE_GLYPH.get(ids.get(ID_SHAPE_W, -1), "")


def axis_curve_glyph(ids: dict[int, int], axis: Axis) -> str:
    """The glyph for one axis's transfer function, or "" if unnamed."""
    value = _raw(ids, axis.trans)
    if value is None:
        return ""
    table = _TRANS_X_GLYPH if axis.name == "X" else _TRANS_YZ_GLYPH
    return table.get(value, "")
