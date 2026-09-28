#!/usr/bin/env python3
"""The suite's captures, GENERATED rather than recorded.

    python3 scripts/gen_test_fixtures.py            # write every synthetic fixture
    python3 scripts/gen_test_fixtures.py --check    # regenerate in memory; differ -> exit 1

WHY THESE ARE GENERATED. Until 2026-09-28 the suite ran on captures of the
instrument answering with its FACTORY presets — Expressive E's and Haken
Audio's sound design, byte-exact, with the designers credited in the control
text. That is the vendors' content, and sharing it beyond the owner's own
machines is pending their permission; the publication branch removes it. What
the tests need from a capture is its SHAPE — which streams, in which order,
how many ids, a patch that spans the matrix, macro names, tags, an author, a
name — and every one of those is a protocol fact this project already knows.
So the fixtures are composed here, from this project's own encoders in
`osmose/wire/haken.py`, in the order the device itself sends things (read off
real bursts, 2026-09-28: the control text first, the plain and macro CCs, the
patch points, stream 20, the bulk streams, the name last, a program change to
close). `osmose/wire/dump.py`'s `decode()` reads them back exactly as it reads
the instrument, and `tests/test_gen_test_fixtures.py` proves the round trip.

WHAT IS INVENTED AND WHAT IS NOT. The VALUES are invented — names, authors,
tags, macro settings, every patch point, every configuration id — from a
seeded generator, so they are stable across runs and cite-able in a test. The
STRUCTURE is not: `MATRIX_IDS` and `FORMULA_IDS` are the ids a 10.52 dump
carries, the channel-1 CC set is the one the device sends, the identity CCs
say firmware 10.52 and hardware Osmose, the bulk streams are the sizes the
device uses, a recall's answer opens with the all-sound-off sweep a solicited
one does not carry, and each corpus scenario keeps the burst count and timing
the real capture had, because the conversation tests assert on exactly those.

THE PATCHES ARE COMPOSED TO A SHAPE, NOT COPIED. `alpha` is a subtractive
patch — Direct1 tracking filter 1's frequency with X, a fraction into its
bandwidth, filter 4 and the Multiply row into both master columns, four of
bank A's slots, one shape generator — because that is the shape the patch
tests reason about (thirteen columns, eight rows, eleven chains, a busiest
window). `beta` names formulas A..K across its cells and its formula A is
W+X+Y+Z with W constant at nothing, X flat, and Y and Z on macro i: the
simplest formula the vocabulary can spell, and the one `docs/
EAGANMATRIX_FORMULAS.md` §3/§4 teach the reader to read. The numbers in
both are this project's own.

ONE INPUT IS RECORDED, NOT INVENTED. `tests/fixtures/gesture-key-release-haken.json`
is 324 channel-2 MPE messages — the owner's own finger on one key, releasing —
lifted out of the capture that carried them, and `config-dump-alpha.json` has
them interleaved through its dump the way the real capture did, because "a
capture is not purely a configuration" is a trap the keyboard tests replay
(the ccFracXYZ prefix, a release with no strike in front of it, `sData` on
channel 16 beside a finger on channel 2). Nothing in it names a preset.

THE SPEC IS THE CONTRACT. `tests/fixtures/synthetic-spec.json` is written
beside the captures and holds every invented value by name, so a test that
needs "the fixture's author" reads it there rather than retyping it — the
one place a change to a fixture has to be made. `tests/synthetic.py` is the
reader.

`--check` is what `tests/test_gen_test_fixtures.py` runs: a committed fixture
that no longer equals its regeneration is a fixture somebody edited by hand,
and the suite says so rather than trusting it.

Created 2026-09-28.
"""

import argparse
import dataclasses
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.core import tags as tag_table  # noqa: E402
from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import decode  # noqa: E402
from osmose.wire.haken import (  # noqa: E402
    CH_CONFIG,
    CH_CONTROL,
    Stream,
    control,
    encode_name,
    s_data,
    set_macro,
    stream_bytes,
)
from osmose.wire.matrix_names import (  # noqa: E402
    FORMULA_VALUES,
    MATRIX_VALUES,
)

FIXTURES = ROOT / "tests" / "fixtures"
CORPUS = FIXTURES / "corpus"
GESTURE = FIXTURES / "gesture-key-release-haken.json"
SEED = 20260928

# ── Structure, read off the instrument (10.52, Osmose) ────────────────────────

#: The s_Mat_Poke ids a configuration dump carries, in the order they arrive.
MATRIX_IDS = [
    1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16, 35, 36, 39, 40, 41, 42,
    44, 45, 46, 48, 52, 53, 54, 56, 57, 58, 59, 60, 62, 63, 64, 65, 70, 71, 72,
    73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 91, 92, 93, 94, 95,
    96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108,
]

#: The s_Form_Poke ids one formula's block carries.
FORMULA_IDS = [
    1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21,
    22, 23, 24, 25, 26, 27, 28, 29, 38, 39, 40, 41, 42, 43, 44, 45, 46, 48, 49,
    50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 66, 67, 68, 73, 75,
    76, 77, 78, 79, 80, 81, 82, 85, 96, 97, 100, 101, 112, 117, 118, 119, 121,
    123, 124, 125,
]

#: The plain channel-1 CCs, in the order the device sends them after the
#: control text. The macro CCs (12..17, 40..63, 102..119) follow, each behind
#: its fraction prefix, and are built by `_macro_messages`.
CH1_PLAIN_CCS = [
    26, 18, 19, 64, 66, 69, 8, 9, 25, 28, 10, 65, 31, 76, 77, 78, 79, 83, 84,
    85, 24, 20, 21, 22, 23, 95, 96, 90, 91, 92, 93, 27, 67, 68,
]

#: Two of those are GLOBAL — the headphone and line levels are a reading of
#: the output hardware, not preset data, and the loader pins their defaults
#: to the values every configuration on this desk reports. Constant across
#: every synthetic preset for the same reason they are constant on the wire.
GLOBAL_CH1 = {67: 39, 68: 76}

#: Channel-16 CCs the device states before the streams: `ccVersHi/Lo` 8/28 is
#: firmware 10.52, `ccCVCHigh` 24 is hardware 6, an Osmose. The rest are the
#: device's own bookkeeping, kept because a real dump carries them.
IDENTITY_CCS = [
    (45, 125), (45, 119), (109, 12), (82, 93), (109, 12), (109, 26),
    (104, 24), (105, 0), (106, 0), (70, 0), (80, 84), (59, 100), (71, 13),
    (72, 12), (73, 0), (102, 8), (103, 28),
]

#: Sixteen CCs on channel 2 the device sends with every configuration: the
#: bend-range RPN, then four NRPN quartets. The numbers are the device's own,
#: in its order — read off a real answer, and not a finger.
MEMBER_CHANNEL_SETUP = [
    (101, 0), (100, 0), (6, 96), (101, 127), (100, 127),
    (99, 0), (98, 100), (6, 60), (99, 0), (98, 101), (6, 30),
    (99, 0), (98, 102), (6, 125), (99, 127), (98, 127),
]

#: The bulk streams a dump carries and how many sData each holds, in order.
BULK_STREAMS = [(Stream.CONV, 15), (Stream.GRAPH_T0, 3), (Stream.GRAPH_T1, 3),
                (Stream.BIQ_SIN, 24)]
THUMBNAIL_SDATA = 88

#: `zero14` — the rest value of every extended macro, MSB 64 and no fraction.
ZERO14 = 64 << 7

#: Where the six macro labels go in the control text, in the two spellings
#: the library uses: `v`/`vi` and `g1`/`g2` are both seen on real presets.
ROMAN = ("i", "ii", "iii", "iv", "v", "vi")
ROMAN_G = ("i", "ii", "iii", "iv", "g1", "g2")

#: Bank 34 programs 97..127 are empty on the instrument this suite models; the
#: library tests pin 640 slots, 609 placed, 31 empty. The vendor's factory set
#: is 529 presets, alphabetised, and an expansion of 80 alphabetised again
#: behind it — two sorted runs, the join at 34:17.
FACTORY_BANKS = (30, 31, 32, 33, 34)
EMPTY_SLOTS = [(34, program) for program in range(97, 128)]
ADDRESSLESS_ROWS = 61
FACTORY_COUNT = 529


# ── The spec: what is invented ────────────────────────────────────────────────

@dataclasses.dataclass
class Cell:
    row: int
    col: int
    value: int
    dec_hi: int = 0
    dec_lo: int = 0
    muted: bool = False


@dataclasses.dataclass
class Preset:
    key: str
    name: str
    author: str
    tags: list[str]
    macro_names: list[str]        # six "label_internal" strings
    roman: tuple[str, ...]        # which spelling the control text uses
    macros: dict[int, int]        # 1..90 -> 14-bit
    ch1: dict[int, int]           # plain CC -> value
    matrix: dict[int, int]        # s_Mat_Poke id -> value
    cells: list[Cell]
    formulas: dict[int, dict[int, int]]   # selector -> {id: value}
    dsp: tuple[int, int, int]     # per-DSP usage, 0..25
    formula_overrides: dict[int, dict[int, int]] = dataclasses.field(default_factory=dict)

    @property
    def control_text(self) -> str:
        labels = " ".join(f"{r}={m}" for r, m in zip(self.roman, self.macro_names, strict=True))
        return f"{labels}\nC={'_'.join(self.tags)}\nA={self.author}"

    @property
    def tags_text(self) -> str:
        return f"C={'_'.join(self.tags)}"

    @property
    def labels(self) -> list[str]:
        """The six labels as the panel shows them — the half before the `_`."""
        return [m.split("_")[0] for m in self.macro_names]


def _codes(group: str) -> list[str]:
    return [code for code, _name in tag_table.GROUPS[group]]


def _matrix_values(rng: random.Random, fixed: dict[int, int] | None = None) -> dict[int, int]:
    """Every id a dump carries; an id with a vocabulary takes a word from it.

    The ids the panel reads by name are held to values that read as a real
    preset: no recirculation, `masTanh`, eight voices, the two pedals at the
    documented defaults (sustain, and macro i's own CC), every preserve flag
    off. `fixed` overrides any of them per preset.
    """
    out = {}
    for poke_id in MATRIX_IDS:
        vocab = MATRIX_VALUES.get(poke_id)
        out[poke_id] = rng.choice(sorted(vocab)) if vocab else rng.randint(0, 127)
    out.update({15: 0, 16: 1, 39: 4, 40: 103, 52: 64, 53: 12, 56: 0, 57: 0, 58: 0})
    out.update(fixed or {})
    return out


def _formula_values(rng: random.Random, fixed: dict[int, int] | None = None) -> dict[int, int]:
    out = {}
    for poke_id in FORMULA_IDS:
        vocab = FORMULA_VALUES.get(poke_id)
        out[poke_id] = rng.choice(sorted(vocab)) if vocab else rng.randint(0, 127)
    out.update(fixed or {})
    return out


def _macros(front: tuple[int, ...], held: dict[int, int] | None = None) -> dict[int, int]:
    """The six knobs at whole 7-bit positions, every extended macro at rest.

    NO FRACTIONS ANYWHERE. Every pair in every capture on this desk carries a
    zero fraction, and `test_dump.py` pins that because it is what makes the
    hardware probe sharp: a nonzero fraction coming back after the probe
    writes one can only have come from us. `held` sets an extended macro
    somewhere other than `zero14`, by macro number.
    """
    out = {n: ZERO14 for n in range(7, 91)}
    for n, value in enumerate(front, start=1):
        out[n] = value << 7
    for n, value in (held or {}).items():
        out[n] = value
    return out


def _ch1(rng: random.Random) -> dict[int, int]:
    out = {cc: rng.randint(0, 127) for cc in CH1_PLAIN_CCS}
    out[83] = out[84] = 64           # eq tilt and freq: flat
    out[85] = 0                      # eq mix: dry
    out[26] = 64                     # pre gain: unity; post gain is preset data and varies
    out.update(GLOBAL_CH1)
    return out


#: Formula A of `beta`, by id — the shape `docs/EAGANMATRIX_FORMULAS.md`
#: §3/§4 read off a real formula, spelled with this project's own numbers:
#: W+X+Y+Z (`fAdd`), W the constant at height 0 so it contributes nothing,
#: X flat across a 0..12 semitone shelf pivoting on C4, Y from 0 to 0.96 and
#: Z from 0 to 1.00 (squared), Y and Z both on macro i, blended under a
#: macro (`psMacro`) toward a secondary set that differs in exactly two ids:
#: Y's end (1.00 against 0.96) and the persistence (80 against 0). Every
#: sign flag off; the anchor a no-op multiply by 1.0.
FORMULA_A = {
    38: 0, 39: 3, 68: 4,                      # fAdd, psMacro, blend macro
    40: 0, 50: 0, 42: 0, 13: 0, 41: 4,        # W: wSgConstant, height 0, m10p0
    1: 3, 2: 4, 3: 4,                         # X m1p0, Y m10p0, Z m10p0
    66: 0, 67: 0,                             # W scale: none
    27: 0, 28: 1, 29: 1,                      # X no macro, Y and Z macro i
    43: 0, 49: 12, 44: 60, 45: 0, 46: 0, 85: 6, 112: 1,   # X: flat, C4, xTwoStep, quantised
    51: 0, 52: 96, 53: 0, 54: 12, 55: 0,      # Y: 0..0.96, yzLinear
    58: 0, 59: 100, 60: 0, 61: 12, 62: 2,     # Z: 0..1.00, yzSquared
    56: 0, 57: 3,                             # anchor: aMul by a1p0
    63: 0, 48: 0, 96: 0,                      # persist, interp, reluct
    75: 0, 76: 0, 77: 0, 78: 100, 79: 0, 80: 100, 73: 0,   # the secondary set
    81: 80, 82: 0, 97: 0,
    14: 0, 15: 0, 16: 0, 17: 0, 18: 0, 19: 0, 20: 0, 21: 0, 22: 0, 23: 0,
    24: 0, 25: 0, 26: 0,                      # every Neg flag off
}

#: The patch `alpha` — see the header. Row 13 (Direct1) first, because the
#: first cell on the wire is the one the editor tests reach for and it must
#: sit inside the grid's opening window.
ALPHA_CELLS = [
    Cell(13, 13, 46), Cell(13, 14, 49, dec_hi=35), Cell(13, 21, 49, dec_hi=15),
    Cell(13, 22, 1), Cell(13, 23, 49, dec_hi=50), Cell(13, 27, 2), Cell(13, 29, 3),
    Cell(13, 51, 50), Cell(13, 52, 45),
    Cell(0, 21, 4), Cell(0, 28, 6), Cell(0, 14, 50),
    Cell(6, 21, 50), Cell(6, 22, 49, dec_hi=25),
    Cell(14, 28, 5), Cell(14, 34, 8), Cell(14, 14, 50),
    Cell(1, 21, 50), Cell(1, 22, 9),
    Cell(4, 0, 50), Cell(4, 1, 50),
    Cell(16, 0, 49, dec_hi=70), Cell(16, 1, 49, dec_hi=70),
    Cell(15, 13, 7), Cell(15, 23, 10),
]

#: The patch `beta` — formulas A..K, one each, and the seven addresses the
#: probe's naming tests read (`tests/test_cell_write.py`).
BETA_CELLS = [
    Cell(13, 16, 1), Cell(13, 14, 3), Cell(13, 52, 45), Cell(13, 55, 49, dec_hi=62, dec_lo=50),
    Cell(2, 43, 50), Cell(16, 22, 49, dec_hi=33), Cell(1, 15, 50),
    Cell(13, 19, 2), Cell(13, 25, 4), Cell(0, 12, 5), Cell(0, 18, 6),
    Cell(5, 16, 7), Cell(5, 24, 8), Cell(9, 35, 9), Cell(9, 40, 10), Cell(14, 45, 11),
    Cell(14, 0, 50), Cell(14, 1, 50), Cell(2, 0, 49, dec_hi=40), Cell(2, 1, 49, dec_hi=40),
    Cell(16, 51, 50), Cell(1, 26, 46), Cell(9, 8, 47), Cell(0, 4, 50), Cell(5, 32, 49, dec_hi=10),
]

#: The corpus presets' patch — the same 25-point breadth, so a configuration
#: is a configuration by any count, with a per-preset twist on the values.
SMALL_CELLS = [
    (13, 13, 46), (13, 14, 49), (13, 16, 1), (13, 22, 2), (13, 27, 3), (13, 51, 50),
    (0, 12, 50), (0, 21, 4), (1, 21, 50), (1, 22, 49), (2, 43, 50), (4, 0, 50),
    (4, 1, 50), (6, 21, 50), (6, 22, 49), (9, 8, 47), (14, 28, 5), (14, 34, 6),
    (15, 13, 7), (15, 23, 49), (16, 0, 49), (16, 1, 49), (16, 51, 50), (5, 16, 8),
    (0, 4, 50),
]


def preset_alpha(rng: random.Random) -> Preset:
    """The one most tests run on: a 25-point subtractive patch across 13
    columns, the `v`/`vi` control-text spelling, no formula block.

    Its configuration reads as a real one: oscillators 1..3 are `OSCn` (no
    option vocabulary, so the CONFIG editor omits their three Opt rows —
    21 of 24), oscillator 4 an `LP` cascaded three deep, oscillator 5 an
    `OSCj`; the time delay at its first step; every preserve flag off.
    """
    return Preset(
        key="alpha", name="fixture alpha", author="T.Fixture",
        tags=_codes("Category")[:2] + _codes("Type")[:2] + _codes("Character")[:3],
        macro_names=["level_level", "tone_tone", "drive_drive", "space_space",
                     "motion_motion", "air_air"],
        roman=ROMAN, macros=_macros((68, 58, 127, 96, 116, 127)),
        ch1=_ch1(rng),
        matrix=_matrix_values(rng, {72: 0, 73: 0, 74: 0, 75: 5, 76: 2,
                                    77: 0, 78: 0, 79: 0, 80: 3, 81: 1, 105: 0}),
        cells=list(ALPHA_CELLS), formulas={}, dsp=(21, 18, 19),
        formula_overrides={1: {66: 1, 67: 2}})     # formula A: W scaled by macro iii


def preset_beta(rng: random.Random) -> Preset:
    """The one with a formula block: selector 1, all 79 ids, the `g1`/`g2`
    spelling, m46 held off its rest (the CC-117 collision `test_dump.py`
    pins), and the pedal and encoder preserve flags on."""
    return Preset(
        key="beta", name="fixture beta", author="U.Fixture",
        tags=_codes("Category")[2:4] + _codes("Type")[2:3] + _codes("Character")[3:5],
        macro_names=["cutoff_cutoff", "reso_filterReso", "bend_bendAmt",
                     "env_envAmt", "time_envTime", "mix_fxMix"],
        roman=ROMAN_G, macros=_macros((48, 67, 80, 54, 74, 54), {46: 90 << 7}),
        ch1=_ch1(rng),
        matrix=_matrix_values(rng, {57: 1, 58: 1, 72: 19, 73: 5, 74: 3, 75: 18, 76: 0,
                                    77: 1, 78: 2, 79: 3, 80: 0, 81: 0}),
        cells=list(BETA_CELLS),
        formulas={1: _formula_values(rng, FORMULA_A)}, dsp=(9, 22, 12))


def preset_small(rng: random.Random, key: str, name: str, author: str,
                 tag_slice: slice, dsp: tuple[int, int, int]) -> Preset:
    """The corpus scenarios' presets: the same breadth, the pedal preserve
    flag on (so a scan's four report IDENTICAL flags that DIFFER from
    alpha's — `test_preserve_flash.py`'s global-or-per-preset question)."""
    cells = []
    for index, (r, c, v) in enumerate(SMALL_CELLS):
        digits = {"dec_hi": 5 + (index * 7 + len(key)) % 90} if v == 49 else {}
        cells.append(Cell(r, c, v, **digits))
    return Preset(
        key=key, name=name, author=author,
        tags=_codes("Category")[tag_slice] + _codes("Character")[tag_slice],
        macro_names=["timbre_timbreShape", "amount_fmAmount", "ratio_fmRatio",
                     "attack_envAttack", "decay_envDecay", "mix_effectMix"],
        roman=ROMAN, macros=_macros((40, 50, 60, 70, 80, 90)),
        ch1=_ch1(rng), matrix=_matrix_values(rng, {57: 1}), cells=cells,
        formulas={}, dsp=dsp)


def presets() -> dict[str, Preset]:
    rng = random.Random(SEED)
    return {
        "alpha": preset_alpha(rng),
        "beta": preset_beta(rng),
        "gamma": preset_small(rng, "gamma", "fixture gamma", "V.Fixture", slice(0, 3), (21, 18, 19)),
        "delta": preset_small(rng, "delta", "fixture delta", "V.Fixture", slice(1, 4), (17, 16, 16)),
        "epsilon": preset_small(rng, "epsilon", "fixture epsilon", "W.Fixture", slice(2, 5), (19, 17, 18)),
        "zeta": preset_small(rng, "zeta", "fixture zeta", "W.Fixture", slice(3, 6), (17, 19, 19)),
        "eta": preset_small(rng, "eta", "fixture eta", "X.Fixture", slice(0, 4), (15, 15, 15)),
    }


# ── The wire, in the device's own order ───────────────────────────────────────

def _cc16(cc: int, value: int) -> mido.Message:
    return control(cc, value, channel=CH_CONFIG)


def _program_change() -> mido.Message:
    return mido.Message("program_change", channel=CH_CONFIG, program=0)


def _bulk(rng: random.Random, stream: Stream, sdata: int) -> list[mido.Message]:
    return stream_bytes(stream, bytes(rng.randint(0, 127) for _ in range(2 * sdata)))


def _macro_messages(p: Preset) -> list[mido.Message]:
    """Every macro behind its fraction prefix — the six knobs as CC 12..17 behind
    `ccFracIM48`, then 7..90 exactly as `set_macro` spells them."""
    msgs = []
    for n in range(1, 7):
        value = p.macros[n]
        msgs.append(control(haken.CC.FRAC_I_M48, value & 0x7F))
        msgs.append(control(haken.CC.I + n - 1, (value >> 7) & 0x7F))
    for n in range(7, 91):
        msgs.extend(set_macro(n, p.macros[n]))
    return msgs


def _cell_messages(p: Preset, *, park: bool) -> list[mido.Message]:
    """Every patch point as `ccRow`/`ccCol`/(digits)/`ccMatVal`. A recall's
    answer PARKS the cursor afterwards (row 0, column 11 — the device's
    own resting place, read off a real answer); a solicited dump leaves it
    on the last point transmitted, which `haken.cursor_echo` then reports."""
    msgs = []
    for cell in p.cells:
        msgs.append(_cc16(haken.CC.ROW, cell.row))
        msgs.append(_cc16(haken.CC.COL, cell.col))
        if cell.dec_hi or cell.dec_lo:
            msgs.append(_cc16(haken.CC.MAT_DEC_HI, cell.dec_hi))
            if cell.dec_lo:
                msgs.append(_cc16(haken.CC.MAT_DEC_LO, cell.dec_lo))
        value = cell.value | (haken.CELL_MUTE_BIT if cell.muted else 0)
        msgs.append(_cc16(haken.CC.MAT_VAL, value))
    if park:
        msgs += [_cc16(haken.CC.ROW, 0), _cc16(haken.CC.COL, 11)]
    return msgs


def formula_block(selector: int, block: dict[int, int]) -> list[mido.Message]:
    """`ccFormSel` then the stream-19 pokes — no StreamEnd, pokes need none."""
    msgs = [_cc16(haken.CC.FORM_SEL, selector), _cc16(haken.CC.STREAM, int(Stream.FORM_POKE))]
    msgs += [s_data(poke_id, value) for poke_id, value in sorted(block.items())]
    return msgs


def announcement(p: Preset) -> list[mido.Message]:
    """What the instrument volunteers ~0.2 s after a recall: the DSP trio, the
    name, the TAGS ONLY as control text, and a program change. ~30 messages."""
    msgs = [_cc16(118, 24), _cc16(111, 1)]
    msgs += [_cc16(114, (dsp << 5) | usage) for dsp, usage in enumerate(p.dsp, start=1)]
    msgs += [_cc16(111, 6), _cc16(109, 5)]
    msgs += stream_bytes(Stream.NAME, encode_name(p.name))
    msgs += stream_bytes(Stream.CON_TEXT, p.tags_text.encode("ascii"))
    msgs += [_cc16(0, 0), _cc16(32, 0), _program_change(), _cc16(109, 12), _cc16(111, 1)]
    return msgs


def configuration(p: Preset, rng: random.Random, *, recalled: bool,
                  with_formulas: bool = True) -> list[mido.Message]:
    """The full statement — the device's own order, read off a real burst.

    `recalled` is the difference between the answer to OUR recall and the
    answer to a `configToMidi` request or a front-panel change: the first
    opens with all-sound-off on channels 1..12, the others carry no such
    thing — "ALL-SOUND-OFF FOLLOWS OUR RECALL, NOT A PRESET LOAD".
    """
    msgs = []
    if recalled:
        msgs += [control(120, 0, channel=ch) for ch in range(CH_CONTROL, CH_CONTROL + 12)]
    msgs += [_cc16(45, 125), _cc16(45, 119), _cc16(109, 12), control(82, 91)]
    msgs += [_cc16(cc, value) for cc, value in IDENTITY_CCS[3:]]
    msgs.append(control(127, 0))
    msgs += [control(cc, value, channel=1) for cc, value in MEMBER_CHANNEL_SETUP]
    msgs += stream_bytes(Stream.CON_TEXT, p.control_text.encode("ascii"))
    msgs += [control(cc, p.ch1[cc]) for cc in CH1_PLAIN_CCS]
    msgs += _macro_messages(p)
    msgs += [control(8, p.ch1[8]), _cc16(37, 0), _cc16(45, 126)]
    msgs += _cell_messages(p, park=recalled)
    msgs.append(_cc16(haken.CC.STREAM, int(Stream.MAT_POKE)))
    msgs += [s_data(poke_id, p.matrix[poke_id]) for poke_id in MATRIX_IDS]
    if with_formulas:
        for selector in sorted(p.formulas):
            msgs += formula_block(selector, p.formulas[selector])
    for stream, sdata in BULK_STREAMS:
        msgs += _bulk(rng, stream, sdata)
    if recalled:
        msgs += [_cc16(haken.CC.ROW, 0), _cc16(haken.CC.COL, 11)]
    msgs += [_cc16(45, 119), _cc16(45, 107)]
    msgs += _bulk(rng, Stream.THUMBNAIL, THUMBNAIL_SDATA)
    msgs.append(_cc16(45, 111))
    msgs += stream_bytes(Stream.NAME, encode_name(p.name))
    msgs += [_cc16(0, 126), _cc16(32, 0), _program_change(), control(82, 91), _cc16(82, 33)]
    return msgs


def deep_capture(p: Preset, rng: random.Random, selectors: list[int]) -> list[mido.Message]:
    """`capture_formula_geometry.py run`'s shape: the configuration, then for
    each formula the block was asked for, the block and the device's answering
    re-dump — one terminator per statement. Solicited, so no sweep.

    The blocks a deep capture reads beyond the preset's own are composed
    here and stay here: the spec records what the PRESET holds, and a deep
    capture's extra formulas are tested for their shape, not their values."""
    blocks = dict(p.formulas)
    msgs = configuration(p, rng, recalled=False, with_formulas=False)
    for selector in selectors:
        blocks.setdefault(
            selector, _formula_values(rng, p.formula_overrides.get(selector)))
        msgs += formula_block(selector, blocks[selector])
        msgs += configuration(p, rng, recalled=False, with_formulas=False)
    return msgs


HEARTBEAT = [_cc16(111, 1)]
TRAILING = [control(82, 91), _cc16(82, 33)]


# ── The files ─────────────────────────────────────────────────────────────────

def bare(messages: list[mido.Message]) -> list[list[int]]:
    return [list(m.bytes()) for m in messages]


def gesture() -> list[mido.Message]:
    """The recorded input — see the header. Read, never written."""
    return [mido.Message.from_bytes(bytes(b)) for b in json.loads(GESTURE.read_text())]


def with_gesture(dump: list[mido.Message], finger: list[mido.Message],
                 *, after: float = 0.24) -> list[mido.Message]:
    """The finger's messages spread evenly through the dump's, the first
    before the dump's first and the last `after` share of them once the
    dump has closed — the shape the real capture had, where a held key was
    still reporting while the configuration went by and kept reporting
    after the terminator, until the session's own trailing CCs."""
    body, trailing = dump[:-2], dump[-2:]
    split = len(finger) - round(len(finger) * after)
    during, tail = finger[:split], finger[split:]
    slots = [k * len(body) // len(during) for k in range(len(during))]
    out, k = [], 0
    for i, message in enumerate(body):
        while k < len(during) and slots[k] == i:
            out.append(during[k])
            k += 1
        out.append(message)
    assert k == len(during)
    return out + tail + trailing


def session(scenario: str, notes: str, bursts: list[tuple[float, float, list[mido.Message]]],
            sent: list, captured: str) -> dict:
    """The corpus shape `tests/corpus.py` reads: timestamped messages, spread
    evenly across each burst's `(opened, finished)` window."""
    stamped = []
    for opened, finished, messages in bursts:
        step = (finished - opened) / max(len(messages) - 1, 1)
        stamped += [[round(opened + i * step, 4), list(m.bytes())] for i, m in enumerate(messages)]
    return {
        "scenario": scenario,
        "captured": captured,
        "port": "Osmose:Osmose  28:1",
        "version": "generated",
        "notes": notes,
        "message_count": len(stamped),
        "duration_s": stamped[-1][0],
        "clock_skew_s": 0.0,
        "sent": sent,
        "messages": stamped,
    }


#: The addressless twins that DISAGREE with their placed row, by kind — see
#: `library`. The rest of the 61 restate their row exactly.
FILL_TAGS = ["KY", "LF", "NO"]


def library(rng: random.Random) -> tuple[dict, dict]:
    """A 640-slot library, and the spec of what its twins do.

    609 placed rows in TWO alphabetised runs (the vendor's factory set of
    529, then an expansion of 80 restarting the alphabet at 34:17), 31 empty
    slots at the tail of bank 34, and the 61 addressless duplicates the v1
    export carried — a second row for a placed name, learned from a
    ~20-message announcement, so tags and nothing else. Five of the 61
    disagree with their placed row, the way five of the real export's did:
    one FILLS a row that had no tags, three carry the placed list with its
    tail cut off, one drops a code out of the middle. Those are what the
    store's cannot-shorten / may-fill rule is tested against.
    """
    categories = _codes("Category")
    types = _codes("Type")
    characters = _codes("Character")
    labels = ["level", "tone", "drive", "space", "motion", "air", "cutoff",
              "reso", "attack", "decay", "delay", "mix"]
    rows, empty = [], {f"{b}:{p}" for b, p in EMPTY_SLOTS}
    index = 0
    for bank in FACTORY_BANKS:
        for program in range(128):
            if f"{bank}:{program}" in empty:
                continue
            name = (f"preset {index:03d}" if index < FACTORY_COUNT
                    else f"expansion {index - FACTORY_COUNT:03d}")
            rows.append({
                "bank": bank, "program": program, "name": name,
                "author": f"{'TUVWXYZ'[index % 7]}.Fixture",
                "tags": [rng.choice(categories)] + rng.sample(types, 1)
                        + rng.sample(characters, rng.randint(2, 4)),
                "macros": rng.sample(labels, 6),
                "slider_macro": rng.randint(0, 5),
                "favourite": False,
            })
            index += 1
    assert len(rows) == 640 - len(EMPTY_SLOTS)

    rows[0]["tags"] = []                        # the row a fragment may fill
    twins = []
    for n, row in enumerate(rows[:ADDRESSLESS_ROWS]):
        tags = list(row["tags"])
        if n == 0:
            tags = list(FILL_TAGS)
        elif n in (1, 2, 3):
            tags = tags[:-1]                    # the tail cut off
        elif n == 4:
            del tags[len(tags) // 2]            # a code out of the middle
        twins.append({"bank": None, "program": None, "name": row["name"],
                      "author": "", "tags": tags, "macros": [],
                      "slider_macro": 0, "favourite": False})
    spec = {
        "fill": rows[0]["name"], "fill_tags": list(FILL_TAGS),
        "shortened": [rows[n]["name"] for n in (1, 2, 3)],
        "middle": rows[4]["name"],
        "disagreeing": sorted(rows[n]["name"] for n in range(5)),
        "join": [rows[FACTORY_COUNT]["bank"], rows[FACTORY_COUNT]["program"]],
    }
    return {"presets": rows + twins,
            "empty": sorted(empty, key=lambda s: tuple(map(int, s.split(":"))))}, spec


def decoded(messages: list[mido.Message]) -> dict:
    """`tests/test_collector.py`'s `comparable()`, made plain for JSON — the
    decoder's answer over the COLLECTOR'S window (the first `ccStream` to the
    terminator, inclusive) the day the fixture was generated, so a decoder
    change that moves it is a change somebody has to look at.

    `ch1_cc` is what a decoder keyed by CC NUMBER ALONE would hold: the
    prefix CCs 86 and 97 are in it, each collapsed to the last macro of its
    bank, which is what v1 kept there and what `test_collector` asserts the
    live decoder deliberately does not."""
    opens = next(i for i, m in enumerate(messages)
                 if m.type == "control_change" and m.channel == CH_CONFIG
                 and m.control == int(haken.CC.STREAM))
    closes = next(i for i, m in enumerate(messages)
                  if m.type == "program_change" and m.channel == CH_CONFIG)
    dump = decode(messages[opens:closes + 1])
    ch1 = dict(dump.ch1_cc)
    ch1[86] = dump.macro_lsb[(86, 119)]
    ch1[97] = dump.macro_lsb[(97, 119)]
    comparable = {
        "preset_name": dump.preset_name,
        "control_text": dump.control_text,
        "matrix": {str(k): v for k, v in dump.matrix.items()},
        "formula": {str(k): v for k, v in dump.formula.items()},
        "cells": {f"{r},{c}": list(dataclasses.astuple(cell)) for (r, c), cell in dump.cells.items()},
        "ch16_cc": {str(k): v for k, v in dump.ch16_cc.items()},
        "streams_seen": sorted(dump.streams_seen),
        "complete": dump.complete,
        "message_count": dump.message_count,
    }
    return {"ch1_cc": {str(k): v for k, v in sorted(ch1.items())}, "comparable": comparable}


def build() -> dict[Path, object]:
    """Every file, as the object that will be written. One RNG, so the bulk
    stream contents are reproducible in this order and no other."""
    ps = presets()
    rng = random.Random(SEED + 1)
    out: dict[Path, object] = {}

    alpha, beta = ps["alpha"], ps["beta"]
    alpha_capture = with_gesture(configuration(alpha, rng, recalled=False), gesture())
    out[FIXTURES / "config-dump-alpha.json"] = bare(alpha_capture)
    out[FIXTURES / "config-dump-beta-formulas.json"] = bare(configuration(beta, rng, recalled=False))
    out[FIXTURES / "config-dump-alpha-announcement.json"] = bare(announcement(alpha))
    out[FIXTURES / "config-dump-full-alpha.json"] = bare(
        deep_capture(alpha, rng, sorted({c.value for c in alpha.cells if 1 <= c.value <= 44})))
    out[FIXTURES / "config-dump-full-beta.json"] = bare(
        deep_capture(beta, rng, sorted({c.value for c in beta.cells if 1 <= c.value <= 44})))
    out[FIXTURES / "decoded-alpha.json"] = decoded(alpha_capture)

    gamma, delta, epsilon, zeta, eta = (ps[k] for k in ("gamma", "delta", "epsilon", "zeta", "eta"))
    recall_sent = [[0.0007, [176, 0, 30], "recall bank 30 program 1"],
                   [0.0008, [192, 1], "recall bank 30 program 1"]]
    out[CORPUS / "recall-double-burst.json"] = session(
        "recall",
        "recall of one slot with ConfigToMidi on: the announcement, the gap and "
        "the configuration, and nothing sent after the program change.",
        [(0.184, 0.543, announcement(gamma)),
         (1.002, 2.001, configuration(gamma, rng, recalled=True))],
        recall_sent, "generated")
    out[CORPUS / "poll-recall-collision.json"] = session(
        "collision",
        "a configToMidi request, then a recall 0.40s later while the answer was "
        "still on the wire. The dump that arrives first describes the preset "
        "that was loaded BEFORE.",
        [(0.111, 0.998, configuration(delta, rng, recalled=False) + announcement(gamma)),
         (1.498, 2.131, configuration(gamma, rng, recalled=True)),
         (2.999, 2.999, TRAILING)],
        [[0.0006, [191, 109, 16], "configToMidi request"],
         [0.4011, [176, 0, 30], "recall bank 30 program 1"],
         [0.4012, [192, 1], "recall bank 30 program 1"]], "generated")
    out[CORPUS / "scan-segment-4-slots.json"] = session(
        "scan",
        "4 consecutive slots at Scanner's cadence — SETTLE=0.45s, "
        "QUIET_BEFORE_ASK=0.35s. The gaps between the recalls are the point. "
        "The third and fourth slots' announcements land inside the answer to "
        "the recall, the way the instrument's own timing put them.",
        [(0.181, 0.548, announcement(gamma)),
         (0.999, 2.001, configuration(gamma, rng, recalled=True)),
         (3.180, 3.591, announcement(delta)),
         (4.001, 4.678, configuration(delta, rng, recalled=True)),
         (5.915, 7.131, announcement(epsilon) + configuration(epsilon, rng, recalled=True)),
         (7.590, 8.022, configuration(epsilon, rng, recalled=False)),
         (9.255, 11.001, announcement(zeta) + configuration(zeta, rng, recalled=True)),
         (11.460, 11.999, configuration(zeta, rng, recalled=False))],
        [[0.0007, [176, 0, 30], "recall bank 30 program 1"], [0.0008, [192, 1], "recall bank 30 program 1"],
         [0.8984, [191, 109, 16], "configToMidi request"],
         [3.0012, [176, 0, 30], "recall bank 30 program 2"], [3.0013, [192, 2], "recall bank 30 program 2"],
         [3.9410, [191, 109, 16], "configToMidi request"],
         [5.6786, [176, 0, 30], "recall bank 30 program 3"], [5.6788, [192, 3], "recall bank 30 program 3"],
         [7.4809, [191, 109, 16], "configToMidi request"],
         [9.0225, [176, 0, 30], "recall bank 30 program 4"], [9.0225, [192, 4], "recall bank 30 program 4"],
         [11.351, [191, 109, 16], "configToMidi request"]], "generated")
    out[CORPUS / "front-panel-change.json"] = session(
        "frontpanel",
        "a preset changed on the instrument's own front panel. Nothing was "
        "transmitted during the capture; the single messages are heartbeats.",
        [(0.391, 0.391, HEARTBEAT), (10.443, 10.443, HEARTBEAT), (20.492, 20.492, HEARTBEAT),
         (30.544, 30.544, HEARTBEAT), (40.593, 40.593, HEARTBEAT),
         (42.306, 42.732, configuration(eta, rng, recalled=False)), (43.143, 43.146, TRAILING)],
        [], "generated")

    rows, library_spec = library(random.Random(SEED + 2))
    out[FIXTURES / "library-synthetic.json"] = rows

    spec = {
        "seed": SEED,
        "presets": {k: {
            "name": p.name, "author": p.author, "tags": p.tags, "tags_text": p.tags_text,
            "macro_names": p.macro_names, "labels": p.labels, "roman": list(p.roman),
            "control_text": p.control_text, "macros": p.macros, "ch1": p.ch1,
            "matrix": p.matrix,
            "cells": [dataclasses.asdict(c) for c in p.cells],
            "formulas": {str(s): v for s, v in p.formulas.items()},
            "dsp": list(p.dsp),
        } for k, p in ps.items()},
        "library": library_spec,
        "files": {
            "config-dump-alpha.json": "alpha, one solicited configuration, with the gesture through it",
            "config-dump-beta-formulas.json": "beta, with its formula block",
            "config-dump-alpha-announcement.json": "alpha's ~30-message announcement",
            "config-dump-full-alpha.json": "alpha, deep: every formula it uses",
            "config-dump-full-beta.json": "beta, deep",
            "decoded-alpha.json": "decode() of config-dump-alpha.json's collector window, the day it was generated",
            "corpus/recall-double-burst.json": "gamma: announcement, gap, configuration",
            "corpus/poll-recall-collision.json": "delta's answer with gamma's announcement inside, then gamma",
            "corpus/scan-segment-4-slots.json": "gamma, delta, epsilon, zeta: a scan's eight bursts",
            "corpus/front-panel-change.json": "eta, after five heartbeats",
            "library-synthetic.json": "640 slots: 609 placed, 31 empty, 61 addressless twins",
        },
    }
    out[FIXTURES / "synthetic-spec.json"] = spec
    return out


def render(obj: object) -> str:
    return json.dumps(obj, indent=None, separators=(",", ":"), sort_keys=isinstance(obj, dict)) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true",
                    help="regenerate in memory and compare with what is on disk")
    args = ap.parse_args()
    files = build()
    if args.check:
        stale = [p for p, obj in files.items()
                 if not p.is_file() or p.read_text() != render(obj)]
        if stale:
            for p in stale:
                print(f"  {p.relative_to(ROOT)}", file=sys.stderr)
            print(f"\nFAIL — {len(stale)} of {len(files)} fixtures differ from their "
                  "regeneration. Run: python3 scripts/gen_test_fixtures.py", file=sys.stderr)
            return 1
        print(f"OK — all {len(files)} generated fixtures match their regeneration.")
        return 0
    CORPUS.mkdir(parents=True, exist_ok=True)
    for p, obj in files.items():
        p.write_text(render(obj))
        print(f"wrote {p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
