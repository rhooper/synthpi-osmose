################################################################################
# archive.py — read a Haken Editor preset ARCHIVE (.mid) as if it were a dump.
#
# PURPOSE
#   `ref/Haken Editor 1052/HE/Firmware/SysPresets/Osmose/` holds 529 `.mid`
#   files, one per Osmose factory preset. They are NOT captures of the wire
#   traffic a configuration dump produces — they are the Haken Editor's own
#   *archive* format, which HakenMidi.h 10.52 calls "a preset in a .mid file".
#   `osmose.wire.dump.decode` cannot read one: it finds no `sData`, no
#   `s_Mat_Poke` stream, no patch points and no terminator, and returns an empty
#   Dump without complaining. This module translates an archive into the
#   on-the-wire form so that OUR decoder — not a second one — does the reading.
#
# USAGE
#   python3 scripts/archive.py "<file>.mid"          # summarise one
#   python3 scripts/archive.py --raw "<file>.mid"    # every message
#
#   from archive import read
#   dump, notes = read(path)      # dump is an osmose.wire.dump.Dump
#
# WHAT AN ARCHIVE IS, AND WHY IT IS NOT A DUMP
#   HakenMidi.h:391 — "only parameters that differ from default are included;
#   this is also true for archives (presets in .mid file)" and ":393 — unused
#   formulas/graphs/properties are omitted". So an archive is a SPARSE preset:
#   an id that is absent is an id at its default, and the file cannot tell you
#   what that default is. A configuration dump is the opposite — it states 72
#   matrix ids every time whether they matter or not.
#
#   The wire form and the archive form differ in three ways:
#
#     wire                                   archive
#     ----                                   -------
#     0xAF sData: TWO 7-bit bytes            0xDF chanPres: ONE byte per message
#     s_Mat_Poke stream, (id,value) pairs    the id is the CC NUMBER
#     ccRow/ccCol/ccMatVal on ch16 40/41/44  ch15 CC 102/103/104
#     matA_..matV_ occupy 23..44             absent; 23.. are matW onward
#
#   Channel 15 (mido channel index 14) carries no traffic at all in the
#   protocol the header documents. In an archive it carries the patch points
#   and every formula. Nothing in HakenMidi.h describes it; everything below
#   about it was established by ALIGNMENT against `fat model d`, the one preset
#   this project holds in both forms (`tests/fixtures/config-dump-fat-model-d.json` (off the tree since 2026-09-28: the private osmose-data repository's fixtures/, and git history)).
#
# WHAT IS PROVEN, AND HOW
#   PROVEN by alignment on `fat model d` — all 25 patch points reproduced
#   exactly, rows, columns, values, mute bits and both decimal digits:
#       ch15 CC 102 = ccRow      (observed range 0..16 = nRows)
#       ch15 CC 103 = ccCol      (observed range 0..60 = nCols)
#       ch15 CC 104 = ccMatVal
#       ch15 CC 116 = ccMatDecHi (0..100, and it PRECEDES the value)
#       ch15 CC 115 = ccMatDecLo (occurs 67 times in the corpus and is preceded
#                                 by CC 116 all 67 times, which is the header's
#                                 stated order)
#       the value remap: archive 23,24,27,28,36 decode as wire 45,46,49,50,58
#       — matW, matX, matDec, mat1, mat9. Every archive value above 22 is 22
#       low, because the archive predates the A'..V' bank (matA_ = 23, "10.30").
#   PROVEN by the same alignment: ch16 CC 40/44/48/53/54 before the text stream
#       are s_Mat_Poke ids 40/44/48/53/54 (BendRange 107, MiddleC 72,
#       MonoInterv 12, Pedal2 12, JackShift 72 — five for five).
#   PROVEN by the header: macros i..vi ride on ch16 CC 12..17 in a preset file
#       (HakenMidi.h:444, "Preset files have macros i..vi on ch16 as aliases"),
#       and the bracketed cc in SSL_ch16 "are reserved on ch16 for preset files,
#       but will be translated to ch1/ch2" (HakenMidi.h:183).
#
#   INFERRED, with the reason:
#       ch16 CC 39..63 that are not ch16-native are s_Mat_Poke ids. Five are
#       proven above; the rest fit their vocabularies exactly — CC 45 is 25..106
#       (SplitPoint is a note number), CC 46 is 2..7 (MonoFunc has nine named
#       values), CC 53 is 12..24 (Pedal2 IS a CC number, and 12..17 are the six
#       macros).
#       ch15 CC 34 is ccFormSel and the ch15 CC that follow are s_Form_Poke ids.
#       Unverifiable against this project's captures, because a dump carries at
#       most ONE formula and only when asked; the id numbers land in the
#       documented s_Form_Poke range and nowhere else.
#
#   UNRESOLVED, and reported rather than guessed at (see `ArchiveNotes`):
#       ch16 CC 34 — value 19 in all 529 files, never anything else.
#       ch16 CC 39 — present in 527 of 529, and 66/67/68 in 508 of them. It is
#           in the ch16 poke range, so it lands in `Dump.matrix[39]` where
#           `matrix_names` calls it `Poly` — and the capture says otherwise:
#           `fat model d` is 66 in the archive and 4 in the device's own dump.
#           Do not read it as Poly.
#       ch15 CC 110 — exactly 125 then 126, once each, in every file.
#
#   THE ch15 CONFIGURATION BYTES ARE PACKED, NOT RENUMBERED — CORRECTED
#   2026-08-02, and the correction matters more than the fix.
#
#   This header used to say that ch15 CC 64..109 "ARE configuration pokes and
#   their id numbering is NOT the 10.52 s_Mat_Poke table", and blamed the
#   corpus being written by firmware 7.59..7.113 while HakenMidi.h here is
#   10.52. `docs/HAKEN_ARCHIVE_CORPUS.md` §4.2 built a whole section on it and
#   asked the next reader to go and find "the firmware-7.x s_Mat_Poke id
#   table". **There is no such table to find.** The three symptoms that argued
#   for one all have the same, simpler cause: an archive is the DSP's
#   compressed preset storage, and it puts SEVERAL s_Mat_Poke parameters in one
#   byte. A renumbering moves an id; it does not merge two parameters.
#
#   Each of the old three, answered:
#     * "ids 71..82, 85..89, 100..101 never occur in 529 presets" — because the
#       five oscillator/filter slots live in archive ids 83/84/90/98/99 and the
#       five shape generators in 108 and 105. Nothing is missing.
#     * "id 83 would be FilExtrm2, a switch, and runs 1..57" — id 83 is osc/fil
#       slot 1, `typ + 16*opt`, and 1..57 is exactly the range that produces.
#     * "`fat model d` reports 98 = 53, 99 = 53, 108 = 1 where the device says
#       0, 0, 0" — 53 is `idOscFilTyp4` 5 (LP) with `idOscFilOpt4` 3, and the
#       device's dump of that preset reports id 75 = 5 and id 80 = 3; 108 = 1 is
#       `idSgTyp1` 1 and the device reports id 100 = 1. **The device agrees
#       exactly.** The reading was wrong, not the file.
#
#   MEASURED, against SIX presets held both as a vendor archive and as a wire
#   dump off this instrument — `fat model d` (tests/fixtures/) plus `alenvers`,
#   `algo call`, `altersaw`, `ambiant analog 1` and `anatolianpad`, which are
#   bank 30 programs 7..10 and 30:15 in tests/fixtures/corpus/. Every field
#   below agrees on all six, and every unpacking holds across all 529 archives
#   without a single out-of-range field. See ARCHIVE_CH15.
#
#   ONE THING THE 7.x STORY GOT RIGHT AND IS UNCHANGED: the `ccMatVal` shift of
#   22. That IS a firmware-version effect — the header dates the matA_ bank to
#   10.30 — and the archives really were written by a 7.x DSP. Both can be
#   true: the VALUE encoding moved with the firmware, the configuration LAYOUT
#   is a property of the archive format. What is untested, and cannot be tested
#   from files alone, is whether the packing itself is the same in a 10.52-era
#   archive; there are none here to look at.
#
# WHAT THE ARCHIVE CANNOT SAY
#   * There is no `s_Name` stream in any of the 529 files. The FILENAME is the
#     preset name. `s_ConText` is present in all 529.
#   * s_Mat_Poke ids 0..38 have no representation: on ch16 those CC numbers are
#     the ch1 aliases (macros are 12..17), and ch15 carries nothing below 64.
#     So an archive cannot state SplitMode, NoteMode, ReciCol1/2, Prio,
#     RoundMode, RecircDisab, CompOpt, Program or Routing. Whether that is
#     because they are not preset-scoped or because the format ran out of CC
#     numbers is NOT settled by the corpus.
#   * ...and the PACKING is why ids above 63 fit at all. Twenty-eight
#     s_Mat_Poke parameters — five osc/fil types with their five options, five
#     shape generators, two biquad sizes, two bank params — travel in ELEVEN
#     ch15 bytes, and ch15 has only 64..109 to spend. Read that way the format
#     is not short of numbers; it is short of numbers BECAUSE it declined to
#     use ch15 below 64, and the packing is what pays for that.
#   * There is no ccFracIM48 (86) or ccFracM49M90 (97) anywhere in the corpus,
#     and no s_MacroH/s_MacroL stream, so no macro carries a fraction and no
#     extended macro m7..m90 is set away from its default.
################################################################################

import sys
from dataclasses import dataclass, field
from pathlib import Path

import mido

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from osmose.wire import matrix_names
from osmose.wire.dump import Dump, decode
from osmose.wire.haken import CC, CH_CONFIG, CH_CONTROL, Mat, Stream

ARCHIVE_CH = 14      # mido index; MIDI channel 15. Undocumented, and where the
                     # patch points and the formulas live.
CONFIG_CH = CH_CONFIG  # mido index 15; MIDI channel 16.

# ── ch16 in an archive ────────────────────────────────────────────────────────
# Bracketed in SSL_ch16: "reserved on ch16 for preset files, but will be
# translated to ch1/ch2". Written out rather than parsed so the file is
# readable on its own; HakenMidi.h:185-208 is the source.
CH1_ALIASED = (frozenset(range(33))             # BankH..BankL, incl. i..vi
               | {38}                            # DataL
               | frozenset(range(64, 71))        # Sus..Actuatn
               | {83, 84, 85, 86}                # EqTilt EqFrq EqMix FracPed
               | {88, 89}                        # MSpL MSpH
               | {90, 91, 92, 93}                # ThrDrv AtkCut RatMkp CoThMix
               | {95, 96, 97})                   # Reci5 Reci6 FracPedEx

# ch16 CC that mean themselves — genuine ch16 configuration, not a poke id.
CH16_NATIVE = {
    51: "ccGrid", 56: "ccStream", 57: "ccAnlysSlot", 59: "ccMini_LB",
    75: "ccTest", 76: "ccMin1", 77: "ccMax1", 78: "ccMin2", 79: "ccMax2",
    80: "ccQBias", 82: "ccLoopDetect",
    98: "ccNrpnL", 99: "ccNrpnH", 100: "ccRpnL", 101: "ccRpnH",
    102: "ccVersHi", 103: "ccVersLo",
    109: "ccTask", 110: "ccDInfo", 112: "ccStore", 116: "ccEditor",
    118: "ccEditorReply", 119: "ccArchCnt",
}

# ch16 CC that frame the file rather than describing the preset.
FRAMING = {110, 119, 102, 103}

# ch16 CC whose meaning in an archive is not settled. Counted, never translated.
#
# 39 IS HERE AND USED NOT TO BE. This file's own header has said since it was
# written that archive ch16 CC 39 "is demonstrably not idPoly" — `fat model d`
# holds 66 where the device's dump of the same preset says 4 — and it poked it
# as stream-20 id 39 all the same, so every decoded archive carried a
# `Dump.matrix[39]` that `matrix_names` labels `Poly`. A caveat in a comment
# does not reach a reader of the data. Six archive/wire pairs now say the same
# thing: all six archives hold 66 while the device reports 4, 4, 4, 3, 4, 4.
UNRESOLVED_CH16 = {34, 35, 36, 37, 39}

# `idReciType`'s value in an archive carries an extra flag above it, and the
# low three bits are the type. HakenMidi.h:1338 gives `R_mask = 0x7` with the
# comment that it sits above the last type, for the firmware's switch — the firmware
# masks it too. MEASURED on two of the six pairs: `alenvers` 65 -> the device's
# idReciType 1, `ambiant analog 1` 67 -> 3. The other four omit the id and the
# device reports 0 in three of them; `fat model d` reports 2, and that capture
# is of an instrument this project had already written a ReciType to.
#
# WHAT BIT 6 IS remains unknown: 261 of the 325 archives that state id 62 set
# it and 64 do not, and no arrangement of `idNoRecirc` fits both halves. It is
# reported rather than read. This is also the whole of
# `docs/HAKEN_ARCHIVE_CORPUS.md` §4.2's "the archives carry reci types 64..69,
# which must be 7.x numbering" — they carry the documented 0..6 with a flag on
# top, and the FX page's scale was never in danger from it.
RECI_TYPE_MASK = 0x07
RECI_TYPE_FLAG = 0x40

# ── ch15 in an archive ────────────────────────────────────────────────────────
MAT_CURSOR = {102: CC.ROW, 103: CC.COL, 104: CC.MAT_VAL,
              116: CC.MAT_DEC_HI, 115: CC.MAT_DEC_LO}
FORM_SEL = 34
SECTION_MARK = 110          # 125 then 126, once each, in every file

# The archive's ccMatVal numbering has no A'..V' bank, so everything from matW
# up sits 22 low. PROVEN on `fat model d`: 23->45, 24->46, 27->49, 28->50,
# 36->58.
ARCHIVE_MAT_V = 22          # matV, the last formula the archive can name
PRIMED_BANK = 22            # matA_ .. matV_, absent from the archive
MUTE_BIT = 0x40

# ── THE ch15 CONFIGURATION BYTES, UNPACKED ────────────────────────────────────
# archive id -> ((s_Mat_Poke id, shift, width), ...), least significant first.
#
# HOW THIS WAS ESTABLISHED, because it is the only reason to believe it. Six
# presets are held BOTH as one of Haken's shipped archives and as a
# configuration dump this project captured off the instrument:
#
#     fat model d        tests/fixtures/config-dump-fat-model-d.json (off the tree since 2026-09-28: the private osmose-data repository's fixtures/, and git history)
#     alenvers           tests/fixtures/corpus/  (30:07, three captures)
#     algo call          tests/fixtures/corpus/scan-segment-b30p07-p10.json (off the tree since 2026-09-28: the private osmose-data repository's fixtures/, and git history)
#     altersaw                    "
#     ambiant analog 1            "
#     anatolianpad       tests/fixtures/corpus/front-panel-change.json
#
# A wire dump states all 72 stream-20 ids every time, so for each archive byte
# there is a full, unambiguous statement of what the same preset holds. Every
# row below reproduces all six. Two further checks, over all 529 archives:
# no field is ever out of the range the header gives it, and the widths add up
# to the observed maxima exactly (id 70's 54 is 6 + 8*6 with `bqVar` = 6).
#
# WHERE THE SIX ARE THIN, IT SAYS SO. `altersaw` is the only one that
# configures osc/fil slots 1..3, and it holds 1 in all five slots — so the
# ASSIGNMENT of archive 83/84/90 to slots 1/2/3 rests on one preset, where
# 98/99 -> slots 4/5 is carried by five. And no wire dump on this desk has a
# non-zero `idFilEx*`, `idRowTyp2`, `idSSet*` or `idBqExt*`, so those rows are
# argued from range and co-occurrence rather than measured. Marked below.
ARCHIVE_CH15: dict[int, tuple[tuple[int, int, int], ...]] = {
    # Spectral set per bank. Same id NUMBER as 10.52, and the values run
    # 1..37 against the header's `nSSet` = 38 — but no capture here sets one.
    # INFERRED, corroborated: of the 128 archives that state 64, 120 also give
    # bank A a spectral type (HarMan/ModMan/Additive), which is the only
    # condition under which the header says idSSetA applies. 65 with bank B/C:
    # 83 of 94.
    64: ((int(Mat.SSET_A), 0, 7),),
    65: ((int(Mat.SSET_B), 0, 7),),
    # Biquad bank sizes, two 3-bit fields. INFERRED from the range: the
    # observed maximum across 529 archives is 54, and 6 + 8*6 = 54 with the
    # header's `bqVar` = 6 as each field's top value. Never non-zero in a
    # capture. 84 of the 98 archives that state it give bank A or B a biquad
    # type, which is when the header says the size applies.
    70: ((int(Mat.BQ_EXT_A), 0, 3), (int(Mat.BQ_EXT_B), 3, 3)),
    # The five oscillator/filter slots: type in the low nibble, option above.
    # MEASURED. `anatolianpad` 98 = 7 -> typ 7 with the device reporting id
    # 75 = 7; `algo call` 98 = 37 -> typ 5 opt 2 against id 75 = 5, id 80 = 2;
    # `fat model d` 98 = 53 -> typ 5 opt 3 against 75 = 5, 80 = 3.
    # THE TOP BIT IS NOT DECODED. Two archives set it — `souvenirs` 84 = 87 and
    # `under the weather` 99 = 69 — and both unpack to a FILTER type, which is
    # the one thing `idFilEx*` applies to. Suggestive, two samples, and a wrong
    # name is worse than a missing one: it is reported, not read.
    83: ((int(Mat.OSC_FIL_TYP_1), 0, 4), (int(Mat.OSC_FIL_OPT_1), 4, 2)),
    84: ((int(Mat.OSC_FIL_TYP_1) + 1, 0, 4), (int(Mat.OSC_FIL_OPT_1) + 1, 4, 2)),
    90: ((int(Mat.OSC_FIL_TYP_1) + 2, 0, 4), (int(Mat.OSC_FIL_OPT_1) + 2, 4, 2)),
    98: ((int(Mat.OSC_FIL_TYP_1) + 3, 0, 4), (int(Mat.OSC_FIL_OPT_1) + 3, 4, 2)),
    99: ((int(Mat.OSC_FIL_TYP_5), 0, 4), (int(Mat.OSC_FIL_OPT_5), 4, 2)),
    # The three bank types. MEASURED, and the id number is 10.52's unchanged:
    # `algo call` 91 = 5 / 93 = 1 and `ambiant analog 1` 91 = 5 / 92 = 9 match
    # the device's own idBankA/B/C exactly, and `altersaw` 91 = 9 does too.
    91: ((int(Mat.BANK_A), 0, 7),),
    92: ((int(Mat.BANK_B), 0, 7),),
    93: ((int(Mat.BANK_C), 0, 7),),
    # Shape generators 1..3 and 4..5, two bits each, with the delay time on
    # top of the second. MEASURED on all six: `alenvers` 108 = 4 against the
    # device's idSgTyp2 = 1, and 105 = 48 against idTimeSel = 3; `algo call`
    # 105 = 16 against idTimeSel = 1; `anatolianpad` 105 = 32 against 2.
    105: ((int(Mat.SG_TYP_1) + 3, 0, 2), (int(Mat.SG_TYP_5), 2, 2),
          (int(Mat.TIME_SEL), 4, 3)),
    108: ((int(Mat.SG_TYP_1), 0, 2), (int(Mat.SG_TYP_1) + 1, 2, 2),
          (int(Mat.SG_TYP_1) + 2, 4, 2)),
    # What the AudioL/R rows carry. MEASURED on the low bits only — three of
    # the six state 107 = 1 and the device reports idRowTyp1 = 1 for each,
    # three omit it and the device reports 0. THE REST OF THE BYTE IS NOT
    # DECODED: 133 archives hold 9, one holds 11 and one 73, and no capture on
    # this desk has a non-zero idRowTyp2 to align them against. `idRowTyp2` at
    # bits 3-5 fits 9 and 73 and does NOT fit 11.
    107: ((int(Mat.ROW_TYP_1), 0, 2),),
    # Deflate/wave per bank, two 3-bit fields — and note the header's own
    # ordering, B at 98 and A at 99. MEASURED on all six: 9 where the device
    # says A = 1 and B = 1, 1 where it says A = 1 and B = 0, absent where both
    # are 0.
    109: ((int(Mat.BANK_PARAM_A), 0, 3), (int(Mat.BANK_PARAM_B), 3, 3)),
}

# ch15 configuration bytes that are LIVE in the vendor's own shipped presets
# and that nothing here can name. Counted and reported, never translated —
# `Dump.matrix` must not acquire an id whose meaning is a guess.
#
#   66, 67, 68, 69   4, 2, 1 and 1 archives. The vendor's own SSL_Mat_Poke
#                    writes stream-20 ids 66..69 as "(66) (67) (68) (69)" —
#                    HakenMidi.h:251 — so Haken does not name them either.
#   94, 95, 96, 97   6, 3, 2 and 1 archives. 10.52 names 94..97 ColModeB1/A1/
#                    B2/A2, and the numbers line up the way 64/65 and 91/92/93
#                    do — but the values reach 7 and 8 where the header's
#                    vocabulary stops at 3, so the coincidence is not evidence.
#   106              59 archives, and it has a SHAPE: every value unpacks as
#                    three 2-bit fields, none ever above 3. `idFilEx1..5` as a
#                    bit field was the obvious reading and the corpus refuses
#                    it — with bits assigned to slots either way round, only
#                    24 and 22 of 64 set bits point at a slot holding a filter,
#                    which is chance.
UNNAMED_CH15 = {66, 67, 68, 69, 94, 95, 96, 97, 106}


def wire_mat_value(archive_value: int) -> int:
    """One `ccMatVal` as the WIRE would have carried it, mute bit preserved."""
    muted = archive_value & MUTE_BIT
    value = archive_value & ~MUTE_BIT
    if value > ARCHIVE_MAT_V:
        value += PRIMED_BANK
    return value | muted


@dataclass
class ArchiveNotes:
    """Everything the translation did NOT turn into a Dump.

    Kept beside the Dump rather than folded into it: a reading nobody has
    verified must not be indistinguishable from one that is.
    """

    path: str = ""
    events: int = 0
    version: tuple[int, int] | None = None      # ccVersHi, ccVersLo
    arch_count: int | None = None               # ccArchCnt
    unresolved_ch16: dict[int, list[int]] = field(default_factory=dict)
    unresolved_ch15: dict[int, list[int]] = field(default_factory=dict)
    other_channels: list[str] = field(default_factory=list)
    stray_ch1: list[tuple[int, int]] = field(default_factory=list)
    # Which channel each configuration poke came off, AS THE FILE WROTE IT.
    # `mat_from_ch16` is already a stream-20 id; `mat_from_ch15` is the
    # archive's own packed byte and its keys are NOT s_Mat_Poke ids. What the
    # byte unpacked to is in `mat_unpacked`, keyed by real id, and that is the
    # only one of the three that may be compared with a wire dump.
    mat_from_ch16: dict[int, int] = field(default_factory=dict)
    mat_from_ch15: dict[int, int] = field(default_factory=dict)
    mat_unpacked: dict[int, int] = field(default_factory=dict)
    # Live in the vendor's shipped presets and named by nobody: see UNNAMED_CH15.
    unnamed_ch15: dict[int, int] = field(default_factory=dict)
    # Bit 6 of the archive's idReciType byte. Set in 261 of the 325 archives
    # that state one; nothing knows what it is. See RECI_TYPE_FLAG.
    reci_type_flag: bool = False
    formula_ids: list[int] = field(default_factory=list)   # ccFormSel, in order
    streams: list[int] = field(default_factory=list)
    odd_stream_bytes: int = 0


def wire_messages(path: str | Path) -> tuple[list[mido.Message], ArchiveNotes]:
    """Translate one archive into the messages a dump would have carried."""
    path = Path(path)
    notes = ArchiveNotes(path=str(path))
    track = mido.MidiFile(path).tracks[0]
    out: list[mido.Message] = []

    def ch16(cc: int, value: int) -> None:
        out.append(mido.Message("control_change", channel=CONFIG_CH,
                                control=int(cc), value=value))

    def ch1(cc: int, value: int) -> None:
        out.append(mido.Message("control_change", channel=CH_CONTROL,
                                control=int(cc), value=value))

    def poke(stream: int, poke_id: int, value: int) -> None:
        ch16(CC.STREAM, stream)
        out.append(mido.Message("polytouch", channel=CONFIG_CH,
                                note=poke_id, value=value))

    stream_bytes: list[int] = []
    open_stream: int | None = None
    in_formula = False

    def flush_stream() -> None:
        nonlocal stream_bytes
        if not stream_bytes:
            return
        if len(stream_bytes) % 2:
            notes.odd_stream_bytes += 1
            stream_bytes.append(0)
        for i in range(0, len(stream_bytes), 2):
            out.append(mido.Message("polytouch", channel=CONFIG_CH,
                                    note=stream_bytes[i],
                                    value=stream_bytes[i + 1]))
        stream_bytes = []

    for msg in track:
        if msg.is_meta:
            continue
        notes.events += 1

        if msg.type == "aftertouch" and msg.channel == CONFIG_CH:
            # chanPres, one byte. On the wire this would be half of an sData.
            stream_bytes.append(msg.value)
            continue

        if msg.type != "control_change":
            notes.other_channels.append(str(msg))
            continue

        cc, value = msg.control, msg.value

        if msg.channel == CH_CONTROL:
            # Four of the 529 carry a bare channel-1 CC 83 (ccEqTilt). The
            # header says nothing about ch1 in a preset file; it is passed
            # through as itself rather than dropped.
            flush_stream()
            ch1(cc, value)
            notes.stray_ch1.append((cc, value))
            continue

        if msg.channel == CONFIG_CH:
            if cc == int(CC.STREAM):
                flush_stream()
                ch16(CC.STREAM, value)
                open_stream = None if value == int(Stream.STREAM_END) else value
                if open_stream is not None:
                    notes.streams.append(open_stream)
                continue
            flush_stream()
            if cc == 102:
                notes.version = (value, notes.version[1] if notes.version else 0)
                continue
            if cc == 103:
                notes.version = ((notes.version or (0, 0))[0], value)
                continue
            if cc == 119:
                notes.arch_count = value
                continue
            if cc in FRAMING:
                continue
            if cc in UNRESOLVED_CH16:
                notes.unresolved_ch16.setdefault(cc, []).append(value)
                continue
            if cc in CH1_ALIASED:
                ch1(cc, value)
                continue
            if cc in CH16_NATIVE:
                ch16(cc, value)
                continue
            # Everything left on ch16 is an s_Mat_Poke id written as a CC.
            notes.mat_from_ch16[cc] = value
            if cc == int(Mat.RECI_TYPE):
                notes.reci_type_flag = bool(value & RECI_TYPE_FLAG)
                value &= RECI_TYPE_MASK
            poke(int(Stream.MAT_POKE), cc, value)
            continue

        if msg.channel == ARCHIVE_CH:
            flush_stream()
            if cc == SECTION_MARK:
                continue
            if cc == FORM_SEL:
                in_formula = True
                notes.formula_ids.append(value)
                ch16(CC.FORM_SEL, value)
                continue
            if cc in MAT_CURSOR:
                target = MAT_CURSOR[cc]
                ch16(target, wire_mat_value(value)
                     if target == CC.MAT_VAL else value)
                continue
            if in_formula:
                poke(int(Stream.FORM_POKE), cc, value)
                continue
            if cc in ARCHIVE_CH15:
                # Configuration, PACKED. One byte becomes one to three
                # stream-20 pokes at their real 10.52 ids, so a decoded archive
                # and a decoded wire dump can be compared id for id. See
                # ARCHIVE_CH15 for what proves each field.
                notes.mat_from_ch15[cc] = value
                for poke_id, shift, width in ARCHIVE_CH15[cc]:
                    field_value = (value >> shift) & ((1 << width) - 1)
                    notes.mat_unpacked[poke_id] = field_value
                    poke(int(Stream.MAT_POKE), poke_id, field_value)
                continue
            if cc in UNNAMED_CH15:
                # LIVE in the vendor's own presets and named by nobody — by us
                # or by Haken. Recorded so the count is honest, and NOT poked:
                # an id in `Dump.matrix` is a claim about what it means.
                notes.unnamed_ch15[cc] = value
                continue
            notes.unresolved_ch15.setdefault(cc, []).append(value)
            continue

        notes.other_channels.append(str(msg))

    flush_stream()
    # A dump ends with a ch16 program change; an archive has no terminator, so
    # one is supplied. Without it `Dump.complete` is False for every preset and
    # anything downstream that gates on completeness silently drops the lot.
    out.append(mido.Message("program_change", channel=CONFIG_CH, program=0))
    return out, notes


def read(path: str | Path) -> tuple[Dump, ArchiveNotes]:
    """One archive, decoded by THIS PROJECT'S decoder."""
    messages, notes = wire_messages(path)
    return decode(messages), notes


def main(argv: list[str]) -> int:
    raw = "--raw" in argv
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__ or "usage: archive.py [--raw] <file.mid>")
        return 2
    for name in args:
        dump, notes = read(name)
        print(f"── {Path(name).name}")
        print(f"   archive events   : {notes.events}")
        print(f"   version          : {notes.version}  archCnt {notes.arch_count}")
        print(f"   streams          : {sorted(set(notes.streams))}")
        print(f"   control text     : {dump.control_text!r}")
        print(f"   macro labels     : {dump.macro_names}")
        print(f"   matrix ids       : {len(dump.matrix)}  {sorted(dump.matrix)}")
        print(f"   patch points     : {len(dump.cells)}")
        print(f"   formulas         : {len(dump.formulas)} "
              f"{sorted(dump.formulas)}")
        print(f"   ch1 CCs          : {sorted(dump.ch1_cc)}")
        print(f"   ch15 packed      : {notes.mat_from_ch15}")
        print(f"   ...unpacked to   : "
              f"{ {i: (matrix_names.matrix_name(i), v) for i, v in sorted(notes.mat_unpacked.items())} }")
        print(f"   ch15 UNNAMED     : {notes.unnamed_ch15}  "
              f"(live in the vendor's presets, named by nobody)")
        print(f"   unresolved ch16  : {notes.unresolved_ch16}")
        print(f"   unresolved ch15  : {notes.unresolved_ch15}")
        if raw:
            for (row, col), cell in sorted(dump.cells.items()):
                print(f"      ({row:2d},{col:2d}) {cell}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
