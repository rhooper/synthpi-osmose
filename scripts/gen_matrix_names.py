#!/usr/bin/env python3
"""Transcribe the s_Mat_Poke and s_Form_Poke id vocabularies from HakenMidi.h.

    python3 scripts/gen_matrix_names.py path/to/HakenMidi-10.52.h

Writes osmose/wire/matrix_names.py.

WHY A GENERATOR RATHER THAN TYPING IT OUT: there are 177 ids across the two
streams, and they are the difference between a config dump being 214 anonymous
numbers and being readable. Transcribing that many by hand invites exactly one
kind of error — an off-by-one in a table nothing would ever flag.

THE TRAP THIS EXISTS TO AVOID: the header contains SEVERAL enums of `id*`
constants with OVERLAPPING numbers. `idInitZ = 6` is a formula id and
`idPrio = 6` is a matrix id, and they mean completely different things. A naive
grep for `id... = N` across the whole file mixes them and produces a table that
labels matrix values with formula names — confident nonsense, which is worse
than leaving them as numbers. So the two blocks are located by their section
banners and parsed separately.

Use the header that matches the device: 10.52 for this Osmose, which lives in
pachde-CHEM's `boneyard/`, NOT the 10.7x one at src/em/HakenMidi.h.

Created 2026-07-28.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# ONE tree since B7. It was two, byte-identical, and both were written for the
# same reason nothing else in this repo was duplicated: nothing imports across
# the packages, so regenerating one and not the other would have failed nowhere.
TARGETS = (ROOT / "osmose" / "wire" / "matrix_names.py",)

FORM_BANNER = "s_Form_Poke id Assignments"
MAT_BANNER = "s_Mat_Poke id Assignments"
# WHERE s_Mat_Poke STOPS, AND IT DID NOT USED TO BE HERE. The harvest ran from
# the s_Mat_Poke banner to the END OF THE FILE, so `s_Kinet_Poke` — which
# follows it and is a stream of its OWN, stream 24 — filled every gap in the
# stream-20 table with a name from a different id space. Twenty-four ids came
# out `id_k_*`/`id_k2_*`: 0, 8, 17..34, 37, 38, 43 and 47. The vendor's own
# SSL_Mat_Poke writes all twenty-four as "(n)", meaning HAKEN DOES NOT NAME
# THEM, so every one was a confident wrong answer where the honest one is a
# number. Two of them are live in Haken's own shipped Osmose presets — an
# archive states id 43 in ten of the 529 and id 47 in ninety-one — where
# `matrix_name` called them "K2 Nn" and "K2 Not5", which is a BankB physical
# model property and has nothing to do with either.
#
# `s_BiqSin_Poke` and `s_Conv_Poke` follow the kinetic block and would have
# done the same to whatever the kinetic names left over. Bounding it here
# stops all three at once. See the CHECK in `generate()`.
KINET_BANNER = "s_Kinet_Poke id Assignments"
ENTRY = re.compile(r'^\s*(id[A-Za-z0-9_]+)\s*=\s*(\d+),\s*(?://\s*(.*))?$')

# ── Value vocabularies ────────────────────────────────────────────────────────
# An id name alone leaves `idFormOp = 0` on screen as a digit; the header also
# gives the words, nested under the id they belong to. Harvesting them is worth
# doing mechanically for the same reason the ids are, and it is riskier: the
# nested blocks are ordinary C enumerator lists, so a bare name means "one more
# than the last", and several of them are NOT vocabularies at all.
#
# THE RULE, ENFORCED RATHER THAN REMEMBERED: a nested block is emitted only if
# it enumerates 0, 1, 2 … with no gap and no repeated number. That one test
# throws out every block that would render a confident lie, and the four it
# throws out are worth naming:
#
#   idInitZ (6)     cRelative and cReleaseF are BOTH 3, cContinuousNT and
#                   cReleaseP are both 4 — which name is right depends on
#                   whether the id is X, Y or Z, and the block cannot say.
#   idShapeW (50)   wLastTap (a clip bound for delay taps) is 3, and so is
#                   wPulseEnd. The id is overloaded by idSgW.
#   idAncVal2 (101) dense to 9, then sparse anchors — aA is 10, aV is 31,
#                   aI is 54. Value 15 has a meaning the block does not carry.
#   idSgM (117)     starts at 1 and is sparse.
#   idHBegX (43)    holds hMax = 12, a BOUND shared by six ids, not a value
#                   name. idInterp (48) holds interpDef = 40, a DEFAULT.
#                   Rendering "HBeg X = hMax" is worse than "HBeg X = 12".
#
# idXMacr's block (xyzNoM = 0, xyzI = 1) passes the test and is dropped anyway:
# it describes two points of a 0..90 range, so it would name value 1 and leave
# 7 — which is macro m7 — as a digit. `macro_label` covers the whole range.
VOCAB_SUPPRESS = {27, 28, 29}

# Ids whose vocabulary the header declares under a DIFFERENT id, with the
# header's own words for why. Each is checked against the harvest below, so a
# re-generation against a header that moved one of them fails rather than
# quietly emitting nothing.
VOCAB_ALIAS = {
    1:  (41, "multiplier for X (order-of-magnitude: m0p001..m1000p0)"),
    2:  (41, "multiplier for Y (order-of-magnitude: m0p001..m1000p0)"),
    3:  (41, "multiplier for Z (order-of-magnitude: m0p001..m1000p0)"),
    12: (55, "blend transfer function (see values defined at idTransY)"),
    62: (55, "transfer function (see values defined at idTransY)"),
    56: (100, "first ancillary operation, values listed below"),
}

VALUE_ENTRY = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*)\s*(?:=\s*(\d+))?$')

# ── ...and the same thing for the MATRIX block ────────────────────────────────
# The harvester above was pointed at the formula block only, for the whole life
# of this generator. The matrix block has vocabularies too, and they are the
# ones a patch editor needs: 62 of the 72 ids a dump reports are drawn by no
# control, and `idBankA = 5` is not something anybody can operate where
# `Bank A: WaveBank` is. See docs/WHAT_IS_ADJUSTABLE.md §4.3.
#
# THE HEADER NESTS A FAMILY'S VOCABULARY UNDER THE LAST ID OF THE FAMILY, and
# that is the structural fact this section exists for. `OSCn … LPladder` sits
# after `idOscFilTyp5 = 76`, not after `idOscFilTyp1 = 72`; `contCycle … dualSG`
# after `idSgTyp5 = 104`. So the harvest attributes each block to one id and the
# other four in the family get nothing — which reads as "this id carries a plain
# number" and is wrong. The alias table below is what says otherwise, in the
# same shape VOCAB_ALIAS already has, and every entry quotes the header line
# that licenses it.
MAT_VOCAB_ALIAS = {
    72: (76, "oscillator/filter type, see values below"),
    73: (76, "oscillator/filter type, see values below"),
    74: (76, "oscillator/filter type, see values below"),
    75: (76, "oscillator/filter type, see values below"),
    100: (104, "two bits shape generator type, see below"),
    101: (104, "two bits shape generator type, see below"),
    102: (104, "two bits shape generator type, see below"),
    103: (104, "two bits shape generator type, see below"),
    3: (4, "recirc columns function select (see below)"),
}

# Ids whose block is dense, and whose words would still be a lie. Each of the
# three is a vocabulary that depends on a value held by a DIFFERENT id, which
# no flat table can express — and which an editor CAN, because it has the other
# id in hand. That is a reason for the editor to exist, not a gap in this file.
#
#   idOscFilOpt1..5 (77-81)  the header spells the overload out line by line:
#                            0..3 is a filter cascade depth when the type is a
#                            filter, m_lin/m_exp when it is OSCpwm,
#                            p_sum7/p_rampup/… when OSCp, j_SharpDecay/… when
#                            OSCj, l_Trans/l_Diode when LPladder. Five meanings,
#                            all starting at 0.
#   idBankA/B/C (91,92,93)   one block serves all three and then OVERRIDES
#                            0..3 for bank C alone — VDelay/SDelay/MDelay/FDelay
#                            against BiqBank/BiqGraph/BiqMouth/SineBank. The
#                            per-line "// for idBankA and idBankB" comments say
#                            which is which and partitioning on them is
#                            mechanical, but it is a bespoke parser for one
#                            block and the values are left as digits until
#                            somebody needs them enough to write it.
#   idSSetA/B (64,65)        37 spectral set names for HarMan and ModMan, a
#                            different five for Additive, chosen by the bank
#                            type beside it.
MAT_VOCAB_SUPPRESS = {64, 65, 77, 78, 79, 80, 81, 91, 92, 93}

# Names inside an otherwise-good block that are NOT values: a count, a bound, a
# default. The same trap `hMax` and `interpDef` are in the formula block, and it
# is checked rather than trusted — a header that renames one fails the
# generation instead of quietly emitting a sentinel as though it were a choice.
MAT_VOCAB_DROP = {
    4: ("rDials",),      # the COUNT of recirculator dials; rDial1..rMix are 0..6
}


def harvest(lines: list[str], start: int, end: int) -> dict[int, tuple[str, str]]:
    """Ids in one block. First definition wins — later ones are aliases."""
    out: dict[int, tuple[str, str]] = {}
    for line in lines[start:end]:
        match = ENTRY.match(line)
        if not match:
            continue
        number = int(match.group(2))
        if number in out:
            continue
        # Strip the version/date column the header keeps at the far right.
        note = re.sub(r"\s{2,}.*$", "", (match.group(3) or "")).strip()
        out[number] = (match.group(1), note)
    return out


def harvest_values(lines: list[str], start: int, end: int) -> dict[int, dict[int, str]]:
    """The value words nested under each id, C enumerator rules and all.

    A line may hold several — `ps0=0,ps1,psForm,psMacro,…` — and a bare name
    takes one more than the last, exactly as C does. Preprocessor lines are
    skipped: `#define FormMults .001,.01,…` sits inside the block and parses
    as a comma list of nothing.
    """
    out: dict[int, dict[int, str]] = {}
    current: int | None = None
    for line in lines[start:end]:
        match = ENTRY.match(line)
        if match:
            current = int(match.group(2))
            out.setdefault(current, {})
            continue
        if current is None:
            continue
        body = line.split("//")[0].strip()
        if not body or body.startswith(("#", "id")):
            continue
        following = 0
        for token in body.split(","):
            token = token.strip()
            if not token:
                continue
            entry = VALUE_ENTRY.match(token)
            if not entry:
                # Not an enumerator list. Abandon the whole line rather than
                # keep the half of it that happened to parse.
                break
            value = int(entry.group(2)) if entry.group(2) is not None else following
            following = value + 1
            out[current][value] = entry.group(1)
    return out


def dense_vocabularies(raw: dict[int, dict[int, str]],
                       lines: list[str], start: int, end: int,
                       suppress: set[int] = VOCAB_SUPPRESS,
                       drop: dict[int, tuple[str, ...]] | None = None,
                       ) -> dict[int, dict[int, str]]:
    """Only the blocks that enumerate 0,1,2… complete. See VOCAB_SUPPRESS.

    `suppress` and `drop` are arguments rather than globals because there are
    now TWO blocks with two different sets of exceptions, and a shared global
    would apply the formula block's refusals to the matrix block's ids — which
    collide (id 6 is `idInitZ` in one and `idPrio` in the other), so it would
    silently drop a good vocabulary and keep a bad one.

    A dropped name is removed AFTER the density test, not before: the test
    compares the number of enumerators on the source lines against the number
    of distinct values, and removing one first would make an intact block look
    like one with a collision in it.
    """
    # `harvest_values` keys by number, so a collision has already silently
    # resolved by last-wins — count the enumerators on the source lines to
    # catch it. Two names at one number is exactly the idShapeW fault.
    counted: dict[int, int] = {}
    current: int | None = None
    for line in lines[start:end]:
        match = ENTRY.match(line)
        if match:
            current = int(match.group(2))
            counted.setdefault(current, 0)
            continue
        if current is None:
            continue
        body = line.split("//")[0].strip()
        if not body or body.startswith(("#", "id")):
            continue
        for token in body.split(","):
            token = token.strip()
            if token and VALUE_ENTRY.match(token):
                counted[current] = counted.get(current, 0) + 1
            elif token:
                break

    out = {}
    for number, values in raw.items():
        if not values or number in suppress:
            continue
        if counted.get(number, 0) != len(values):
            continue                      # a number was defined twice
        if sorted(values) != list(range(len(values))):
            continue                      # sparse, or does not start at zero
        out[number] = values

    for number, sentinels in (drop or {}).items():
        block = out.get(number, {})
        for name in sentinels:
            hit = [v for v, word in block.items() if word == name]
            if not hit:
                raise SystemExit(
                    f"id {number} was to have {name!r} dropped as a sentinel and "
                    f"the header no longer defines it there — check whether it "
                    f"moved or became a real value before removing this entry")
            for value in hit:
                del block[value]
    return out


def generate(header: Path) -> str:
    lines = header.read_text(errors="replace").split("\n")

    def find(marker: str) -> int:
        for i, line in enumerate(lines):
            if marker in line and line.lstrip().startswith("//"):
                return i
        raise SystemExit(f"{header}: no section banner for {marker!r}")

    form_at, mat_at = find(FORM_BANNER), find(MAT_BANNER)
    kinet_at = find(KINET_BANNER)
    form = harvest(lines, form_at, mat_at)
    mat = harvest(lines, mat_at, kinet_at)

    # NO NAME FROM ANOTHER STREAM'S ID SPACE MAY REACH THE MATRIX TABLE. The
    # kinetic, biquad and convolution blocks all use `id_x_*` naming and all
    # sit below s_Mat_Poke in the file, so the one thing that keeps them out is
    # where the harvest stops — and when it did not stop, nothing failed and
    # twenty-four ids acquired names from stream 24. This is cheaper than the
    # boundary check below and catches the same thing from the other side.
    strays = sorted(n for n, (name, _) in mat.items() if name.startswith("id_"))
    if strays:
        raise SystemExit(
            f"s_Mat_Poke harvest picked up ids from another stream: {strays} "
            f"— the block boundary is wrong")

    # The ids proved on real hardware. If the table ever stops agreeing with
    # them it is wrong, and silently wrong, so it fails here instead.
    known = {6: "idPrio", 16: "idCompOpt", 39: "idPoly", 40: "idBendRange",
             44: "idMiddleC", 46: "idMonoFunc", 48: "idMonoInt",
             52: "idPedal1", 53: "idPedal2", 59: "idCfgOut", 62: "idReciType"}
    for number, name in known.items():
        got = mat.get(number, ("", ""))[0]
        if got != name:
            raise SystemExit(f"mat id {number} parsed as {got!r}, expected {name!r} "
                             f"— the block boundaries are wrong")

    vocab = dense_vocabularies(harvest_values(lines, form_at, mat_at),
                               lines, form_at, mat_at)

    # Anchors read straight off the header, one per emitted block, so a block
    # that shifts by one fails here instead of mislabelling a dump.
    anchors = {38: (3, "fPairMul"), 39: (3, "psMacro"), 40: (0, "wSgConstant"),
               41: (3, "m1p0"), 55: (0, "yzLinear"), 66: (1, "wMacro"),
               85: (1, "xKHz"), 100: (0, "aMul"), 7: (0, "aWXYZ"),
               8: (0, "aLookNo")}
    for number, (value, name) in anchors.items():
        if vocab.get(number, {}).get(value) != name:
            raise SystemExit(f"form id {number} value {value} parsed as "
                             f"{vocab.get(number, {}).get(value)!r}, expected {name!r}")
    for number, (source, why) in VOCAB_ALIAS.items():
        if source not in vocab:
            raise SystemExit(f"form id {number} aliases {source} ({why!r}), "
                             f"which has no vocabulary")
        vocab[number] = vocab[source]

    # ── The matrix block's own vocabularies ──────────────────────────────
    mat_vocab = dense_vocabularies(harvest_values(lines, mat_at, len(lines)),
                                   lines, mat_at, len(lines),
                                   suppress=MAT_VOCAB_SUPPRESS,
                                   drop=MAT_VOCAB_DROP)

    # One anchor per emitted block, read off the header by eye and checked
    # here, exactly as the formula block's are. Two of them are also checked
    # against the committed captures in docs/WHAT_IS_ADJUSTABLE.md §4.2, which
    # is the only cross-check available that does not come from the header
    # itself: `fat model d` reports idOscFilTyp4 = 5 and `the analog` 17, and
    # those decode to LP and GDEL — a low-pass filter and a granulate delay in
    # a preset named after an analogue synth and one that pitch-shifts.
    mat_anchors = {1: (0, "SplitOff"), 2: (0, "MStatic"), 4: (6, "rMix"),
                   6: (0, "LRU"), 10: (0, "rNormal"), 12: (0, "ActnMiniClassic"),
                   13: (0, "AES96k"), 16: (0, "masComp"), 46: (0, "MonoPortZ"),
                   62: (0, "R_shortRev"), 76: (19, "LPladder"),
                   104: (3, "dualSG"), 106: (0, "rt1Aud"), 107: (4, "rt2AudTap")}
    for number, (value, name) in mat_anchors.items():
        if mat_vocab.get(number, {}).get(value) != name:
            raise SystemExit(f"mat id {number} value {value} parsed as "
                             f"{mat_vocab.get(number, {}).get(value)!r}, "
                             f"expected {name!r}")
    for number, (source, why) in MAT_VOCAB_ALIAS.items():
        if source not in mat_vocab:
            raise SystemExit(f"mat id {number} aliases {source} ({why!r}), "
                             f"which has no vocabulary")
        if number in mat_vocab:
            raise SystemExit(f"mat id {number} has a vocabulary of its own and "
                             f"is also aliased to {source} — the header moved "
                             f"the block, so the alias is now wrong")
        mat_vocab[number] = mat_vocab[source]

    def table(entries: dict[int, tuple[str, str]]) -> str:
        rows = []
        for number in sorted(entries):
            name, _note = entries[number]
            # THE NOTE IS HARVESTED AND NOT EMITTED, since 2026-09-28. The
            # header's one-line description of each id is Haken's own prose;
            # it sat beside every name for two months, read by nothing at
            # runtime (`matrix_note()` had no caller), and went before
            # publication. The id NAMES and the value vocabularies are
            # protocol facts and stay.
            rows.append(f'    {number}: "{name}",')
        return "\n".join(rows)

    def vocab_table(entries: dict[int, dict[int, str]]) -> str:
        rows = []
        for number in sorted(entries):
            words = entries[number]
            inner = ", ".join(f'{v}: "{words[v]}"' for v in sorted(words))
            rows.append(f"    {number}: {{{inner}}},")
        return "\n".join(rows)

    return f'''################################################################################
# matrix_names.py — what the numbers in a config dump mean.
#
# GENERATED by scripts/gen_matrix_names.py from Haken Audio's
# HakenMidi.h — Haken's OWN copyrighted file, no license grant in it (bundled,
# not relicensed, inside the MIT-licensed pachde-CHEM at src/em/HakenMidi.h;
# see docs/OSMOSE_MIDI_PROTOCOL.md's own Licensing section before any public
# release of this project). Do not edit by hand; re-run the generator against
# the header instead.
#
# ONLY THE NAMES ARE TRANSCRIBED. Until 2026-09-28 each id also carried the
# header's one-line description beside it — Haken's own prose, read by nothing
# at runtime — and that went before publication. An id's name and the value
# vocabulary under it are protocol facts; what the header SAYS about them is
# the header's, and this project's own words for the ids that matter live in
# core/matrix_view.py and core/config_fields.py.
#
# Source header: {header.name}
# Use the version that matches the device — 10.52 for this Osmose.
#
# A config dump is ~214 matrix values and ~128 formula values, all of them bare
# (id, value) pairs. Without these tables the patch detail can only show the
# dozen ids some control happens to address; with them it can name what the
# EaganMatrix actually holds.
#
# THE TWO TABLES ARE NOT INTERCHANGEABLE. The header has several `id*` enums
# with overlapping numbers: id 6 is `idInitZ` in a formula and `idPrio` in the
# matrix. dump.py already keeps `matrix` (stream 20) and `formula` (stream 19)
# in separate dicts, and each must be read with its own table or the labels are
# confident nonsense.
#
# ...AND THERE ARE MORE THAN TWO SUCH SPACES, which is how MATRIX came to hold
# twenty-four names from the wrong one. `s_Kinet_Poke` (stream 24),
# `s_BiqSin_Poke` (25) and `s_Conv_Poke` (26) all follow s_Mat_Poke in the
# header and all number from zero, and the harvest used to run to the end of
# the file — so ids 0, 8, 17..34, 37, 38, 43 and 47, which the vendor's own
# SSL_Mat_Poke writes as "(n)" because HAKEN DOES NOT NAME THEM, came out as
# `id_k_P`, `id_k2_nn` and the rest. Two of the twenty-four are live in
# Haken's own shipped Osmose presets. Fixed 2026-08-02; the generator now
# refuses any `id_*` name in the matrix table.
#
# WHAT THAT MEANS FOR A READER OF THIS FILE: an id ABSENT from MATRIX is an id
# the vendor leaves unnamed, and `matrix_name` answers `id 43`. That is the
# honest answer and it is a finding — the header distinguishes "unnamed" from
# "absent" and so does this table.
################################################################################

#: s_Mat_Poke (stream 20) — id -> name
MATRIX: dict[int, str] = {{
{table(mat)}
}}

#: s_Mat_Poke — id -> value -> the header's word for that value.
#:
#: THE 62 IDS NO CONTROL DRAWS ARE WHY THIS EXISTS. A dump reports 72 matrix
#: ids and the parameter map addresses ten of them, so most of what the
#: EaganMatrix holds reaches the panel as a bare number — and `Bank A = 5` is
#: not something anybody can read, let alone operate. See
#: docs/WHAT_IS_ADJUSTABLE.md.
#:
#: Same rule as FORMULA_VALUES: only blocks that enumerate 0, 1, 2 … complete.
#: The generator's MAT_VOCAB_SUPPRESS names the three families it refuses and
#: why, and every one of them is refused for the same reason — the vocabulary
#: depends on a value held by a DIFFERENT id (`idOscFilOpt` on the type beside
#: it, `idSSet` on the bank type, `idBankC` on being C rather than A or B), so a
#: flat table would render several meanings as one.
#:
#: MAT_VOCAB_ALIAS is the other half, and it is not an optimisation: the header
#: nests a family's block under the LAST id of the family, so the five
#: oscillator/filter types and the five shape generators would otherwise be
#: named for slot 5 alone.
MATRIX_VALUES: dict[int, dict[int, str]] = {{
{vocab_table(mat_vocab)}
}}

#: s_Form_Poke (stream 19) — id -> name
#:
#: ONE STREAM-19 BLOCK IS ONE FORMULA, not the preset's. The header's section
#: banner says "these affect the formula selected by ccFormSel", `matRefresh`
#: is documented as retransmitting "matrix, CURRENT formula, text", and the
#: capture agrees: 79 ids, one each, exactly the 79 the header defines — and a
#: ccFormSel echo on channel 16 immediately before the stream opens, naming
#: which formula they belong to. A preset holds 44. See
#: docs/EAGANMATRIX_FORMULAS.md.
FORMULA: dict[int, str] = {{
{table(form)}
}}

#: s_Form_Poke — id -> value -> the header's word for that value.
#:
#: Only for ids whose block enumerates 0, 1, 2 … complete: see the generator's
#: VOCAB_SUPPRESS for the five it deliberately refuses and why, which is the
#: interesting half. A missing id or a missing value is not an error — it means
#: the id carries a plain number (a height, a note number, 0..12 of shelf), or
#: that the header names only some of its range. `formula_value_name` falls
#: back to the digits, because a digit is honest and a wrong word is not.
FORMULA_VALUES: dict[int, dict[int, str]] = {{
{vocab_table(vocab)}
}}

#: The three ids that name a macro, and the ONLY place a preset says which of
#: the 90 it uses. Nothing else does: `s_ConText` labels i..vi and stops, and
#: all 84 of m7..m90 sit at `zero14` in every capture on this desk, so their
#: VALUE cannot tell "wired and at rest" from "never used".
#:
#: `idSWMacr` (67) and `idBlMacForm` (68) name a macro too and are NOT here,
#: on purpose rather than because their base is unknown — it IS known, since
#: 2026-08-06 (`docs/EAGANMATRIX_FORMULAS.md` §9,
#: `docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md` Part A):
#: ZERO-BASED, one lower than this tuple's own three ids at every value —
#: `idSWMacr`/`idBlMacForm` raw N names the SAME macro `idXMacr`'s raw (N+1)
#: does. `macro_label` below takes a raw `idXMacr`-style number and has no
#: `+1` in it, so folding 67/68 into this tuple would call it with the wrong
#: number; `osmose/core/patch_points.py` reads the two with their own
#: `macro_label(value + 1)` call instead, one layer up from this table.
FORMULA_XYZ_MACRO_IDS: tuple[int, ...] = (27, 28, 29)


def macro_label(number: int) -> str:
    """`idXMacr`'s value as a macro name. 0 is none; 1..6 are i..vi.

    From the header: "0 = no macro, 1..90 = i..vi,m7..m90". The extended
    macros keep their own numbers, so 7 really is m7 — which is the check that
    the numbering is the one intended.
    """
    roman = ("i", "ii", "iii", "iv", "v", "vi")
    if number == 0:
        return "none"
    if 1 <= number <= 6:
        return roman[number - 1]
    if 7 <= number <= 90:
        return f"m{{number}}"
    return str(number)


def formula_value_name(poke_id: int, value: int) -> str:
    """What the header calls this value of this formula id, or the digits."""
    if poke_id in FORMULA_XYZ_MACRO_IDS:
        return macro_label(value)
    return FORMULA_VALUES.get(poke_id, {{}}).get(value, str(value))


def matrix_value_name(poke_id: int, value: int) -> str:
    """What the header calls this value of this MATRIX id, or the digits.

    The digits are the honest answer for most ids and always the fallback: an
    id the header gives no vocabulary for carries a plain number, and an id it
    gives a partial one for must not have the rest invented. A caller that
    needs to know which it got should ask `MATRIX_VALUES` directly rather than
    string-matching this.
    """
    return MATRIX_VALUES.get(poke_id, {{}}).get(value, str(value))


def _pretty(name: str) -> str:
    """`idMonoFunc` -> `Mono Func`. The `id` prefix is noise on screen."""
    bare = name.removeprefix("id")
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", bare)


def matrix_name(number: int) -> str:
    entry = MATRIX.get(number)
    return _pretty(entry) if entry else f"id {{number}}"


def formula_name(number: int) -> str:
    entry = FORMULA.get(number)
    return _pretty(entry) if entry else f"id {{number}}"


import re  # noqa: E402  — used by _pretty, imported late to keep the tables first
'''


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    text = generate(Path(sys.argv[1]))
    for target in TARGETS:
        target.write_text(text)
        print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
