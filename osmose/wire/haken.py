################################################################################
# haken.py
#
# Codec for the Haken Audio EaganMatrix MIDI protocol, as used by the
# Expressive E Osmose.
#
# EVERY NUMBER HERE IS READ FROM HakenMidi.h AT IMPORT — the reader's own
# copy of Haken Audio's protocol header (Lippold Haken, copyright 1999-2025,
# no licence grant), derived once by `scripts/gen_haken_header.py` and read
# by `haken_header.py` (INSTALL.md § The header). What this file commits is
# the MAPPING: which of the header's identifiers each enum member stands for
# (`STREAM = _H.value("ccStream")`), which is a protocol fact and this
# project's own reading. The header itself, its numbers and its wording are
# never in the tree; without the derived tables the import below refuses
# with the obtaining instructions and exit status 3. Constants were read out
# of the header rather than inferred, and docs/OSMOSE_MIDI_PROTOCOL.md's
# licensing section is the account of what that does and does not settle.
#
# Two things about this protocol routinely surprise people:
#
#   1. There is no SysEx. The header annotates SysEx as "for old Preset files:
#      now use sData". Bulk data instead rides on channel-16 polyphonic key
#      pressure (0xAF), repurposed to carry two 7-bit bytes per message.
#
#   2. Configuration lives on channel 16, addressed as (stream, id, value)
#      "pokes", while ordinary controls are plain CCs on channel 1.
################################################################################

from dataclasses import dataclass
from enum import IntEnum

import mido

from . import haken_header as _hdr

#: The derived header — or the instructions and exit 3. `require()` is what
#: every importer of this module reaches first, which is the point.
_H = _hdr.require()

# ── Channels ──────────────────────────────────────────────────────────────────
# Human-facing channel numbers are 1-16; mido and the wire use 0-15.
CH_CONTROL = 0    # "channel 1"  — absolute controls, and Osmose preset select
CH_RELATIVE = 1   # "channel 2"  — RELATIVE controls, and the only read this
                  #                protocol has. See `read_request` below.
CH_CONFIG = 15    # "channel 16" — EaganMatrix configuration


# ── Channel-1 continuous controllers ──────────────────────────────────────────

class CC(IntEnum):
    """Control-change NUMBERS from HakenMidi.h — **on more than one channel.**

    THIS DOCSTRING SAID "channel-1 control changes" AND THAT IS A NUMBER
    WITHOUT ITS NAMESPACE. Most members are channel 1, but `ROW`, `COL`,
    `MAT_DEC_LO/HI`, `MAT_VAL`, `MAT_OP`, `STREAM`, `TASK` and `ED_STATE` are
    channel-16 editor messages, and `control()` below defaults to
    `CH_CONTROL` — channel 1. So `control(CC.ROW, 5)` is well-formed, raises
    nothing, and sends **macro m7** to the sound engine.

    A CC number means nothing without its channel on this instrument: CC 114
    is DSP load outbound and a mode switch inbound, CC 117 is a macro on ch1
    and the DSP ping on ch16. Anything constructing a message from a member
    here must pass the channel that member belongs to, and the ch16 ones have
    `haken.py` helpers that do it — use those rather than `control()`.

    Found by the 2026-08-02 documentation audit and left as filed; the
    docstring is corrected here rather than the enum split, because the enum
    tracks the header and the header is one namespace of numbers.
    """

    # ccBankH. The header calls it CATEGORY select, which is [CONTINUUM] — on
    # the Osmose it is Expressive E's preset BANK, and the two schemes collide
    # in the same CC. Measured: Haken's cat33 is `EM`, and none of bank 33's 128
    # presets carries that tag. docs/VENDOR_DOCUMENTATION.md §1.5.
    BANK_H = _H.value("ccBankH")        # bank select, precedes ProgramChange

    # The header's mono footswitch, which enables the mono interval. NOT
    # pressure glide, which is
    # what osmose.yaml called it until 2026-08-02 — see the parameter map's own
    # note, and docs/HAKEN_ARCHIVE_CORPUS.md §3 for the 529 presets that settle
    # it. The interval it enables is stream-20 poke 48, `idMonoInt`.
    MONO_SWITCH = _H.value("ccMonoSwitch")   # ccMonoSwitch

    # Macros i-vi, the six on the Osmose's front panel.
    # `I` reads as ambiguous to E741 and is Haken's own name for the
    # first front-panel macro (`ccI`). Renaming it would put this file
    # out of step with the header everything here is checked against.
    I = _H.value("ccI")            # ccI  # noqa: E741
    II = _H.value("ccII")
    III = _H.value("ccIII")
    IV = _H.value("ccIV")
    V = _H.value("ccV")
    VI = _H.value("ccVI")

    POST = _H.value("ccPost")         # ccPost    — output level after the master section

    # Recirculator == the Osmose's "global fx".
    RECI_1 = _H.value("ccReci1")       # ccReci1
    RECI_2 = _H.value("ccReci2")
    RECI_3 = _H.value("ccReci3")
    RECI_4 = _H.value("ccReci4")
    RECI_MIX = _H.value("ccReciMix")     # ccReciMix

    PRE = _H.value("ccPre")          # ccPre     — level before the master section

    # ccBankL. The header has it as the optional high bits of a preset number,
    # omitted when zero — WITHIN A CATEGORY — so it is [CONTINUUM]
    # for the same reason BANK_H's comment is. `Osmose Preset Cookbook` p.596:
    # *"Categories are no longer supported ... CC32 is no longer used"*, and
    # every bank on this device is 128 programs with nothing above 127
    # (`tests/test_address_space.py`). `select_preset` does not send it, which
    # is correct rather than an omission. Kept because `store_preset` addresses
    # Haken's own catUser/catEdBuf/catSSlot, where the byte is live.
    BANK_L = _H.value("ccBankL")
    FORM_SEL = _H.value("ccFormSel")     # ccFormSel

    SUSTAIN = _H.value("ccSus")
    SOSTENUTO_1 = _H.value("ccSos")
    SOSTENUTO_2 = _H.value("ccSos2")

    LOOP_DETECT = _H.value("ccLoopDetect")  # ccLoopDetect
    EQ_TILT = _H.value("ccEqTilt")      # ccEqTilt  — 64 = flat
    EQ_FREQ = _H.value("ccEqFreq")      # ccEqFreq  — 0..127 maps to 120 Hz .. 15 kHz
    EQ_MIX = _H.value("ccEqMix")       # ccEqMix   — 0 = dry

    FRAC_I_M48 = _H.value("ccFracIM48")   # ccFracIM48    — 7-bit LSB for a following macro i..m48
    FRAC_XYZ = _H.value("ccFracXYZ")     # ccFracXYZ     — MPE+ LSB for the next bend/y/z

    # The compressor and the tanh drive are the same block, switched by the
    # CompOpt poke. Hence the doubled meanings.
    THR_DRV = _H.value("ccThrDrv")      # ccThrDrv  — threshold, or the tanh drive
    ATK_CUT = _H.value("ccAtkCut")      # ccAtkCut  — attack; unused by the tanh
    RAT_MKP = _H.value("ccRatMkp")      # ccRatMkp  — ratio, or the tanh makeup gain
    CO_TH_MIX = _H.value("ccCoThMix")    # ccCoThMix — mix, for either

    RECI_5 = _H.value("ccReci5")       # ccReci5   — not in Expressive E's published list
    RECI_6 = _H.value("ccReci6")       # ccReci6
    FRAC_M49_M90 = _H.value("ccFracM49M90") # ccFracM49M90  — 7-bit LSB for a following macro m49..m90

    # ── Channel 16 ────────────────────────────────────────────────────────────
    # The matrix's PATCH POINTS. Not a stream — a patch point is addressed by
    # sending a row, then a column, then a value, as three ordinary CCs. That is
    # why they hid in plain sight for so long: `Dump.ch16_cc` is keyed by CC
    # number, so twenty-five connections all landed on cc 44 and the last won.
    ROW = _H.value("ccRow")          # ccRow         — select row 0..16 (the sources)
    COL = _H.value("ccCol")          # ccCol         — select column 0..60 (the destinations)
    MAT_DEC_LO = _H.value("ccMatDecLo")   # ccMatDecLo    — .00xx digits; omitted when zero
    MAT_DEC_HI = _H.value("ccMatDecHi")   # ccMatDecHi    — tenths and hundredths
    MAT_VAL = _H.value("ccMatVal")      # ccMatVal      — what sits at (row, col); commits the cell
    MAT_OP = _H.value("ccMatOp")       # ccMatOp       — mute, refresh, clear; see MatOp

    STREAM = _H.value("ccStream")       # ccStream      — select the stream that following sData belongs to

    # ── WHAT THE DEVICE SAYS ABOUT ITSELF, UNASKED ────────────────────────────
    # THE OSMOSE ANSWERS NO DISCOVERY REQUEST — not Haken's editor handshake and
    # not MIDI 1.0's own universal Identity Request, which was tried on
    # 2026-08-02 against both ports and all 128 device ids and drew silence
    # everywhere (`probe_identity.py`, archived 2026-08-06 — the finding
    # stands, `probe_sysex_identity.py` is its smaller live successor).
    # It VOLUNTEERS the same
    # information in every configuration dump regardless, which is a different
    # thing: "it will not answer a question" is not "it will not say".
    #
    # `ccVersHi` was already here, alone and unread, for the whole life of this
    # project. Its partner and the hardware byte are what make it mean
    # something.
    VERS_HI = _H.value("ccVersHi")     # ccVersHi      — firmware version, top 7 bits (tx only)
    VERS_LO = _H.value("ccVersLo")     # ccVersLo      — firmware version, low 7 bits
    CVC_HIGH = _H.value("ccCVCHigh")    # ccCVCHigh     — 5 bits hardware type, 2 bits cvc serial msb
    CVC_MED = _H.value("ccCVCMed")     # ccCVCMed      — cvc serial, middle 7 bits
    CVC_LOW = _H.value("ccCVCLow")     # ccCVCLow      — cvc serial, low 7 bits

    TASK = _H.value("ccTask")        # ccTask        — task request / report
    STORE = _H.value("ccStore")       # ccStore       — store to flash

    #: `cc_txUsg_rxDis` — the vendor's own name states the hazard: ONE NUMBER,
    #: TWO MEANINGS BY DIRECTION. Transmitted BY the DSP it is processing
    #: usage — thirty-two times the DSP number plus the load in 4% units
    #: (HakenMidi.h:901-902, since 9.08);
    #: received BY the DSP it selects a utility sensor-display mode
    #: (`drawAttacks`..`drawDualHist14`), so a message that would be a reading
    #: coming out is a MODE SWITCH going in. `router.py` therefore refuses
    #: CC 114 outbound on every channel, the CC 117 precedent.
    #:
    #: AND A THIRD MEANING ON CHANNEL 1: 114 is the macro `m43`/`m85`
    #: (102 + 12 in either extended bank), always 64 in every committed dump.
    #: The channel and the direction are the whole identification — this
    #: project has twice attached a name to the wrong number (`pressure_glide`
    #: for CC 9, `LOOPBACK_PING` for CC 117).
    #:
    #: MEASURED, NOT ASSUMED TO ARRIVE: the trio (one message per DSP, three
    #: DSPs) is in the preamble of every recall answer in the committed corpus
    #: — `cc118, cc111=1, cc114 ×3, cc111=6, cc109` before the announcement's
    #: first `ccStream` — and in NO front-panel change and NO idle-poll
    #: answer. See `dump.Dump.dsp_usage`.
    TX_USAGE = _H.value("cc_txUsg_rxDis")    # cc_txUsg_rxDis

    EDITOR = _H.value("ccEditor")      # ccEditor      — an editor announces itself
    EDITOR_REPLY = _H.value("ccEditorReply") # ccEditorReply

    #: `ccEdState` — the instrument's state, sent to the editor
    #: (HakenMidi.h:876), a bitfield of `sLedBits` (LED colour) and `sAesBits` (AES rate), which is
    #: why the ch16 display table at :204 calls cc111 `LedAes`.
    #:
    #: THIS IS THE ONLY UNPROMPTED TRAFFIC THE OSMOSE PRODUCES — every ~10.05 s
    #: on the Haken port, and the thing this project called "the DSP ping" for
    #: its whole life while pointing at a different number. Measured across all
    #: ten committed captures: **ch16 cc111 × 32, ch16 cc117 × 0.**
    ED_STATE = _H.value("ccEdState")

    # NEVER SEND CC 117 TO THE OSMOSE: it is reported to silently disable
    # `haken local control` when it arrives on Port 2, and `router.py` refuses
    # it outbound on every channel.
    #
    # IT IS NOT A PING AND THE NAME WAS OURS. On channel 1 CC 117 is
    # `m46`/`m88` — the header defines it so twice (:459, :466) and the ch1/ch2
    # display table at :174 lists cc117 as `m46/m88` — and on channel 16 the
    # vendor's own table writes it `(117)`, unnamed, which is how it says *this
    # has no name*. So every CC 117 in this repository is a MACRO MSB inside a
    # configuration dump, twice per dump, and there has never been one on
    # channel 16 at all.
    #
    # THE RULE IS A SEPARATE CLAIM FROM THE NAME and it survives: it is
    # behavioural, about the instrument. It is also the half with NO PROVENANCE
    # — every occurrence in this repository states it and none cites a source,
    # a date or an observation, and it is not in `HakenMidi.h` (whose
    # local-control CC is `ccLocal` = 122). The honest form is *reported to
    # disable it; unverified here, and the router refuses it regardless*.
    # STILL UNSOURCED as of 2026-08-04: Expressive E's own
    # "MIDI CC messages recognized by the EaganMatrix" KB article does not
    # mention CC 117 or local control at all. See TODO.md.
    MACRO_46_88 = _H.value("ccM46")   # ...and ccM88 is the same number, asserted below


assert CC.MACRO_46_88 == _H.value("ccM88"), "m46 and m88 must share the CC the header gives both"
assert len(list(CC)) == len(CC.__members__), "a CC member silently aliased another"


# The 5-bit `hardw` field of `ccCVCHigh` — its `hw_*` block, HakenMidi.h
# 10.52:722-727, keyed by the header's own identifiers and read at import; the
# English is this project's. This is the one place in Haken's protocol where the Osmose is enumerated as a
# hardware type at all — everything else in the header speaks of the EaganMatrix
# DSP, which several instruments share.
#
# WHY THIS IS WORTH DECODING RATHER THAN JUST THE VERSION. The EaganMatrix User
# Guide (p.149) warns that an Osmose runs 10.09 DSP firmware where the header
# shipped with the editor is 10.52, so "which header does this project's id
# vocabulary come from" was a chosen answer rather than a measured one. The
# device settles both halves in one message pair, and it does so
# retrospectively: every capture ever taken here carries it.
HARDWARE = {
    _H.value("hw_fL"): "Continuum, light action, full size",
    _H.value("hw_hL"): "Continuum, light action, half size",
    _H.value("hw_fC"): "Continuum, classic action, full size",
    _H.value("hw_hC"): "Continuum, classic action, half size",
    _H.value("hw_Mini"): "ContinuuMini",
    _H.value("hw_o49"): "Osmose",
    _H.value("hw_s22"): "Slim Continuum 22L6x",
    _H.value("hw_s46"): "Slim Continuum 46L6x",
    _H.value("hw_s70"): "Slim Continuum 70L6x",
    _H.value("hw_EMM"): "EaganMatrix Module",
    _H.value("hw_Micro"): "EaganMatrix Micro",
}
assert len(HARDWARE) == 11, "two hw_* identifiers resolved to one number"


# `matDisBit` — set in a ccMatVal to say the patch point is muted. It rides
# above the value rather than beside it, so a reader that does not mask it off
# sees formula A (1) as constant 2 (65) and never notices.
#
# IT IS A RECEIVE ENCODING, AND ONLY A RECEIVE ENCODING. The device transmits
# mute this way, the 529 vendor preset archives store it this way, and
# `dump.py` reads it this way — all three confirmed. The Haken Editor never
# WRITES it: a mute goes out as `ccMatOp` `matTogMute`/`matSetMute`/
# `matClrMute` against the cell `ccRow`/`ccCol` already point at
# (`HE Matrix.maxpat` obj-8 for the space bar, HakenMidi.h:679-681 for all
# three). So the two directions use different representations of one fact, on
# purpose, and this constant belongs to exactly one of them. `set_cell` builds
# the op; `decode` reads the bit; `tests/test_cell_write.py` fails if anybody
# collapses them into one.
#
# The editor's own inbound path says the same thing about the receive side and
# is worth quoting, because it is the closest thing to a second implementation
# of our decoder: `HE MatrixPlotter.maxpat` obj-4 takes the ccMatVal it was
# sent, splits it `& 63` into the value and `>> 6` into `s Mute`, and the
# comment beside it (obj-5) reads *"Mute bit before CVN"*.
CELL_MUTE_BIT = _H.value("matDisBit")


class CellValue(IntEnum):
    """Values for ccMatVal — what one patch point holds.

    Names follow the header's `matXxx`. The formula range is two banks of
    twenty-two: A..V are the preset's own formulas, A'..V' a second set, and a
    cell names one rather than carrying it — what the formula computes lives in
    stream 19, which the device sends only when `ccFormSel` (CC 34) was set
    first, and then only for the ONE formula that selected. See
    docs/EAGANMATRIX_FORMULAS.md.
    """

    NONE = _H.value("matNC")              # matNC  — no connection
    FORMULA_A = _H.value("matA")         # matA   — the first formula
    FORMULA_V = _H.value("matV")        # matV
    FORMULA_A_PRIME = _H.value("matA_")  # matA_
    FORMULA_V_PRIME = _H.value("matV_")  # matV_  — the last user-definable formula
    W = _H.value("matW")                # matW   — gated W
    X = _H.value("matX")                # matX   — concert pitch
    Y = _H.value("matY")                # matY
    Z_SQUARED = _H.value("matZZ")        # matZZ
    DECIMAL = _H.value("matDec")          # matDec — 0.0001..0.9999, digits in ccMatDecHi/Lo
    ONE = _H.value("mat1")              # mat1   — the constant 1
    NINE = _H.value("mat9")             # mat9   — ...through to 9
    SQUARE = _H.value("matSq")           # matSq  — the row value squared
    CUBE = _H.value("matCu")             # matCu  — cubed


# ── What a row and a column ARE ───────────────────────────────────────────────
# Transcribed from HakenMidi.h 10.52's `ccRow` block (:545-563) and `ccCol`
# block (:564-626), which is what makes this file rather than `matrix_names.py`
# their home: that file is GENERATED from the header's `id*` enums and names the
# s_Mat_Poke and s_Form_Poke POKES. A row and a column are neither — they are
# the two axes of `ccRow`/`ccCol`, ordinary control changes, and they belong
# beside `CellValue` and `MatOp` which are the other two thirds of a patch point.
#
# STATED ONCE, AND THEY WERE NOT. Until 2026-08-02 these tables lived in
# `scripts/probe_matrix_write.py` AND in `scripts/survey_archives.py`,
# neither importing the other, and the two had already drifted: the probe writes
# `CnvIdx1`/`CnvMix1` where the survey writes `CnvI1`/`CnvM1`, and column 11 is
# `—` in one and `Sep` in the other. Nothing failed, because nothing compared
# them — two readings of one header, each correct-looking, disagreeing about
# what a printed patch point is called. Both scripts import these now, and
# the asserts below are what fail if the names and the header ever disagree.
#
# The regular tails are BUILT rather than typed: sixty-one names by hand invites
# exactly the error nothing would flag. The head is written out because it is
# NOT regular —
#
#     0  cSL      1  cSR        Master Section in
#     2  cCnvI1   3  cCnvM1     1st convolution: index, then mix
#     4  cReciR1  5  cReciR2    the recirculator's two assignable columns
#     6  cCnvI2   7  cCnvM2     2nd convolution — note it comes AFTER them
#     8  cSM      9  cL   10 cR  Master/Dry mix, then the dry pair
#    11  cSep                   "no column selected"
#
# — and a first draft of it guessed "Conv1, Conv2, Reci1..Reci4" from the prose
# in docs/OSMOSE_MIDI_PROTOCOL.md, which is four names wrong in the middle of
# the master section and reads perfectly well.

#: `ccRow` 0..16 — where a patch point comes FROM.
MATRIX_ROWS: tuple[str, ...] = (
    "Noise", "OscFil1", "OscFil2", "OscFil3", "OscFil4", "OscFil5",
    "BankA", "BankB", "BankC", "AudioL", "AudioR", "SubL", "SubR",
    "Direct1", "Direct2", "NegDirect", "Multiply")

#: `ccCol` 0..60 — where it goes TO.
MATRIX_COLUMNS: tuple[str, ...] = tuple(
    ["SL", "SR", "CnvI1", "CnvM1", "ReciR1", "ReciR2", "CnvI2", "CnvM2",
     "SM", "L", "R", "Sep"]
    + [f"OscFil{part}{n}" for n in range(1, 6) for part in ("In", "F", "B")]
    + [f"{bank}{n}" for bank in "ABC" for n in range(1, 9)]
    + [f"Sg{part}{n}" for n in range(1, 6) for part in ("F", "T")])

#: `ccRow`'s and `ccCol`'s own identifiers, in the header's order — what the
#: display names above are checked against, just below.
_ROW_IDS: tuple[str, ...] = tuple(
    e.name for e in _H.children("ccRow") if e.name.startswith("r"))
_COL_IDS: tuple[str, ...] = tuple(
    e.name for e in _H.children("ccCol") if e.name.startswith("c"))

#: What each row IS, in the header's own words — the comment beside every
#: `rXxx` line of the `ccRow` block (HakenMidi.h 10.52:546-562), READ from the
#: reader's derived copy at import and never transcribed here. Until
#: 2026-09-29 it was, and that transcription was the reason this table could
#: not be published. The vendor's wording and not an improvement on it: a
#: description this project invented would be this project's guess with the
#: authority of a caption.
MATRIX_ROW_NOTES: tuple[str, ...] = tuple(_H.note(name) for name in _ROW_IDS)


def _col_note(name: str) -> str:
    """The header's comment on a column, or its POSITION where there is none.

    The header annotates `cA1` and leaves `cA2`..`cA8` blank — the same
    convention `SSL_Mat_Poke` uses for an unnamed id — so a blank is filled
    with "Bank A, column 2" and never with a guess at what the column does.
    """
    note = _H.note(name)
    if note:
        return note
    return f"Bank {name[1]}, column {name[2:]}"


#: ...and the same for the columns (HakenMidi.h 10.52:565-625).
MATRIX_COLUMN_NOTES: tuple[str, ...] = tuple(_col_note(name) for name in _COL_IDS)

assert tuple(n[1:] for n in _COL_IDS) == MATRIX_COLUMNS, \
    "the column display names and the header's cXxx identifiers disagree"
assert all(row == ident[1:] or row == "Bank" + ident[1:]
           for row, ident in zip(MATRIX_ROWS, _ROW_IDS, strict=True)), \
    "the row display names and the header's rXxx identifiers disagree"
assert len(MATRIX_ROWS) == 17, "the row table must cover ccRow's whole range"
assert len(MATRIX_COLUMNS) == 61, "the column table must cover ccCol's whole range"
assert len(MATRIX_ROW_NOTES) == len(MATRIX_ROWS), "a row is named and unexplained"
assert len(MATRIX_COLUMN_NOTES) == len(MATRIX_COLUMNS), \
    "a column is named and unexplained"


def row_name(number: int) -> str:
    """What `ccRow` `number` is called, or the digits.

    Out of range answers `row 17` rather than raising, for the reason
    `matrix_names.matrix_name` does: a decode reports what arrived, and a device
    that ever sends an eighteenth row is a finding rather than a crash.
    """
    if 0 <= number < len(MATRIX_ROWS):
        return MATRIX_ROWS[number]
    return f"row {number}"


def row_note(number: int) -> str:
    """Haken's own description of `ccRow` `number`, or "". See `MATRIX_ROW_NOTES`."""
    if 0 <= number < len(MATRIX_ROW_NOTES):
        return MATRIX_ROW_NOTES[number]
    return ""


def col_note(number: int) -> str:
    """Haken's own description of `ccCol` `number`, or "". A number outside the
    table answers EMPTY rather than raising: `ccCol` is 7-bit and 61..127 are
    reachable on the wire, and seeing one is a finding rather than a crash."""
    if 0 <= number < len(MATRIX_COLUMN_NOTES):
        return MATRIX_COLUMN_NOTES[number]
    return ""


def col_name(number: int) -> str:
    """What `ccCol` `number` is called, or the digits. See `row_name`."""
    if 0 <= number < len(MATRIX_COLUMNS):
        return MATRIX_COLUMNS[number]
    return f"col {number}"


class MatOp(IntEnum):
    """Values for ccMatOp (CC 45 on channel 16).

    THE HEADER MARKS EACH ONE `rx:` OR `tx:` AND THE DISTINCTION IS THE WHOLE
    POINT OF THIS ENUM. `rx:` is what the DEVICE receives — something a client
    may send. `tx:` is what the device transmits — something a client may only
    listen for, and `cursor_echo` below is what listens. Sending a `tx:` value
    is asking the device a question in its own answering voice.

    Read from HakenMidi.h 10.52 lines 673-686; `_H.note(...)` prints any
    member's own line from the reader's copy.
    """

    # ── rx: things this project may send ─────────────────────────────────────
    SELECT_ALT = _H.value("matSelPosAlt")      # matSelPosAlt — a select with the Alt key
                          #                held: the editor's Alt-click, which COPIES
    BEGIN_POS = _H.value("matBegPos")       # matBegPos    — the mouse went DOWN at ccRow,ccCol
                          #
                          # NEVER SEND THIS UNLESS A DRAG IS WHAT YOU MEAN.
                          # It arms the other half of `matSelPos` (127), whose
                          # header line says that a valid matBegPos elsewhere
                          # makes the select a DRAG of the value to here. A
                          # stray `matBegPos` earlier in
                          # the session silently turns the next selection into
                          # a MOVE: the value leaves the cell it was in. It is
                          # named here so that it can be recognised, and there
                          # is deliberately no builder for it.
    TOGGLE_MUTE = _H.value("matTogMute")     # matTogMute — toggle the mute at ccRow,ccCol
    SET_MUTE = _H.value("matSetMute")        # matSetMute — mute it
    CLEAR_MUTE = _H.value("matClrMute")      # matClrMute — unmute it
    REFRESH = _H.value("matRefresh")         # matRefresh — resend the matrix, the current formula, the text
    SELECT_POS = _H.value("matSelPos")      # matSelPos  — the mouse came UP: select this cell.
                          #              See BEGIN_POS. Safe on its own.

    # ── tx: what the device says back ────────────────────────────────────────
    HILITE_WIDE = _H.value("matHiliteWide")     # matHiliteWide — the cursor, drawn wide
    HILITE = _H.value("matHilite")          # matHilite     — the cursor, drawn normally
    NO_HILITE = _H.value("matNoHilite")       # matNoHilite   — no cursor anywhere
    AT_HILITE = _H.value("matAtHilite")       # matAtHilite   — the data that follows is the cursor's cell

    # ── rx,tx: both directions ───────────────────────────────────────────────
    CLEAR = _H.value("matClear")           # matClear   — sent TO the editor at every preset load
    START = _H.value("matStart")           # matStart   — the matrix data follows


class Stream(IntEnum):
    """Values for ccStream. `*_POKE` streams carry (id, value) pairs.

    COMPLETE AGAINST `SSL_streams` — HakenMidi.h:213-217 lists all twenty-eight
    by name and :942-1007 defines them one by one. It held NINE until
    2026-08-02, and the gap was not free: `s_Kinet_Poke` (24) was missing, so
    nothing here said the kinetic property ids are a stream of their OWN — and
    `matrix_names.MATRIX` had been carrying twenty-four of them as though they
    were `s_Mat_Poke` ids. See that file's header.

    **THE ID SPACES ARE NOT INTERCHANGEABLE.** Five of these carry (id, value)
    pairs and each has its own vocabulary: id 6 is `idPrio` in `MAT_POKE`,
    `idInitZ` in `FORM_POKE` and `id_k_V` in `KINET_POKE`. The header reuses
    small integers across every enum it defines — 117 is `matHiliteWide` under
    `ccMatOp` (:675) and an unnamed slot under `s_Mat_Poke` (:259) — so a bare
    number is never enough; what it is an id OF has to travel with it.
    """

    NAME = _H.value("s_Name")            # s_Name       — ASCII preset name
    CON_TEXT = _H.value("s_ConText")        # s_ConText    — ASCII preset control text
    GRAPH = _H.value("s_Graph")           # s_Graph      — main graph, 48 values of 0..96
    GRAPH_O1 = _H.value("s_GraphO1")        # s_GraphO1    — 1st offset graph
    GRAPH_O2 = _H.value("s_GraphO2")        # s_GraphO2    — 2nd offset graph
    GRAPH_T0 = _H.value("s_GraphT0")        # s_GraphT0    — pitch trim points at Y=0
    GRAPH_T1 = _H.value("s_GraphT1")        # s_GraphT1    — pitch trim points at Y=1
    LOG = _H.value("s_Log")             # s_Log        — hardware log line, to the Editor
    UPD_F2 = _H.value("s_UpdF2")          # s_UpdF2      — precedes Update File 2
    DEMO_ASSORT = _H.value("s_DemoAssort")     # s_DemoAssort — demo assortment, ends Update File 2
    FLOAT = _H.value("s_Float")          # s_Float      — floating debug value
    KINET = _H.value("s_Kinet")          # s_Kinet      — kinetic properties, bulk
    BIQ_SIN = _H.value("s_BiqSin")        # s_BiqSin     — BiqBank/SineBank properties, bulk
    SYS = _H.value("s_Sys")            # s_Sys        — system info, tx
    CONV = _H.value("s_Conv")           # s_Conv       — convolution parameters, bulk
    THUMBNAIL = _H.value("s_Thumb")      # s_Thumbnail
    MACRO_HI = _H.value("s_MacroHi")       # s_MacroHi    — high 7' of ALL ninety macros
    MACRO_LO = _H.value("s_MacroLo")       # s_MacroLo    — low 7' of the same
    MACR_USES = _H.value("s_MacrUses")      # s_MacrUses   — answers ccMacrUses (ch16 CC 36)
    FORM_POKE = _H.value("s_Form_Poke")      # s_Form_Poke  — 128 per-formula parameters
    MAT_POKE = _H.value("s_Mat_Poke")       # s_Mat_Poke   — global/preset matrix configuration
    GRAPH_POKE = _H.value("s_Graph_Poke")     # s_Graph_Poke    — id 0..47, value 0..96
    GRAPH_O1_POKE = _H.value("s_GraphO1_Poke")  # s_GraphO1_Poke
    GRAPH_O2_POKE = _H.value("s_GraphO2_Poke")  # s_GraphO2_Poke
    KINET_POKE = _H.value("s_Kinet_Poke")     # s_Kinet_Poke    — id 0..47, its OWN id space (:1499)
    BIQ_SIN_POKE = _H.value("s_BiqSin_Poke")   # s_BiqSin_Poke   — its own id space (:1554)
    CONV_POKE = _H.value("s_Conv_Poke")      # s_Conv_Poke     — its own id space (:1613)
    # The name of an additive analysis, 32 sData at most, dated 10.41 in the
    # header (HakenMidi.h:1005). CONFIRMED ON THE WIRE 2026-08-02: `ccTask` 50
    # `anlysToMidi` answers with 162 messages carrying this stream and no
    # other. It is what `sysToMidi` was already known to bracket — the analysis
    # slots, which are empty on this instrument — reached directly.
    ANLYS_NAME = _H.value("s_AnlysName")     # s_AnlysName
    STREAM_END = _H.value("s_StreamEnd")    # s_StreamEnd


class Mat(IntEnum):
    """Ids within Stream.MAT_POKE. Names follow the header's SSL_Mat_Poke list.

    SOURCE: `SSL_Mat_Poke`, HakenMidi.h:242-260, cross-checked against the
    `s_Mat_Poke` enum at :1215-1497. The two agree on every id, which is what
    makes the space-separated list safe to read — expand it from the
    `/* stream 20 id N */` comment that precedes each fragment and every name
    lands on the number its `= N` says.

    **AN UNNAMED ID IS WRITTEN AS ITS OWN NUMBER IN PARENTHESES**, so the
    header distinguishes *Haken does not name this* from *Haken does not
    mention it*. Fifty-four of the 128 are `(n)`:

        0  8  17..34  37  38  43  47  49  50  51  55  61  66..69
        87..90  109..125

    That is a POSITIVE finding about any of them, not a gap. Five of those
    numbers carry values in Haken's own shipped Osmose presets — 39 (which is
    named, and demonstrably not `idPoly` in an archive), 43, 47, 49 and 61 —
    and the vendor names none of the four. `docs/HAKEN_ARCHIVE_CORPUS.md` §4.1.

    Not exhaustive: this enum names the ids something in this repository
    addresses BY NAME. `matrix_names.MATRIX` is the full table and is
    generated from the header.
    """

    RECIRC_DISAB = _H.value("idNoRecirc")   # disable the global FX
    COMP_OPT = _H.value("idCompOpt")       # 0 = compressor, 1 = masterTanh (drive)
    PROGRAM = _H.value("idProgram")
    ROUTING = _H.value("idRouting")
    POLY = _H.value("idPoly")
    BEND_RANGE = _H.value("idBendRange")     # the Voice tab's pitch-slider bend range
    PEDAL_1 = _H.value("idPedal1")        # the Assign tab, pedal 1
    PEDAL_2 = _H.value("idPedal2")        # the Assign tab, pedal 2
    JACK_SHIFT = _H.value("idJackShift")     # octave shift amount, when a pedal is assigned to it

    # The preserve flags decide what a preset load is ALLOWED to overwrite.
    # They are the reason a poke can be accepted, verified, stable — and gone
    # a moment later. `_H.note(...)` has the header's own line on each.
    PRES_SURF = _H.value("idPresSurf")      # keep the surface processing: rounding, split, mono
    PRES_PED = _H.value("idPresPed")       # keep the pedal assignments, jack shift, min and max
    PRES_ENC = _H.value("idPresEnc")       # keep the encoding: bend, the Y and Z ccs, routing

    CONFIG_TO_MIDI = _H.value("idCfgOut") # true = emit the configuration whenever it changes
    RECI_TYPE = _H.value("idReciType")      # global FX algorithm

    # ── The sound engine's own structure ─────────────────────────────────────
    # Named here because `scripts/archive.py` now has to address them:
    # the vendor's 529 shipped presets state every one of these, and each is a
    # 10.52 id number rather than the archive's own byte. HakenMidi.h:1364-1487.
    SSET_A = _H.value("idSSetA")         # idSSetA      — spectral set, bank A  (0..37, nSSet=38)
    SSET_B = _H.value("idSSetB")         # idSSetB      — spectral set, bank B/C
    BQ_EXT_A = _H.value("idBqExtA")       # idBqExtA     — biquad bank A size; 0..5 = 8..48 modes, 6 = variable
    BQ_EXT_B = _H.value("idBqExtB")       # idBqExtB     — biquad bank B size
    OSC_FIL_TYP_1 = _H.value("idOscFilTyp1")  # idOscFilTyp1 — oscillator/filter slot 1's type, 0..19
    OSC_FIL_TYP_5 = _H.value("idOscFilTyp5")  # idOscFilTyp5 — ...slot 5's; 73/74/75 are 2/3/4
    OSC_FIL_OPT_1 = _H.value("idOscFilOpt1")  # idOscFilOpt1 — slot 1's variant; MEANING DEPENDS ON THE TYPE
    OSC_FIL_OPT_5 = _H.value("idOscFilOpt5")  # idOscFilOpt5
    FIL_EXTRM_1 = _H.value("idFilEx1")    # idFilEx1     — audio-rate coefficient update ("extreme")
    FIL_EXTRM_5 = _H.value("idFilEx5")    # idFilEx5
    BANK_A = _H.value("idBankA")         # idBankA      — BiqBank / WaveBank / HarMan / Kinetic / ...
    BANK_B = _H.value("idBankB")         # idBankB
    BANK_C = _H.value("idBankC")         # idBankC      — 0..3 mean DELAYS here, not bank types
    COL_MODE_B1 = _H.value("idColModeB1")    # idColModeB1
    COL_MODE_A1 = _H.value("idColModeA1")    # idColModeA1
    COL_MODE_B2 = _H.value("idColModeB2")    # idColModeB2
    COL_MODE_A2 = _H.value("idColModeA2")    # idColModeA2
    BANK_PARAM_B = _H.value("idBankParamB")   # idBankParamB — deflate (biq) or wave (WaveBank), bank B/C
    BANK_PARAM_A = _H.value("idBankParamA")   # idBankParamA — ...bank A.  NOTE THE ORDER: B is 98, A is 99
    SG_TYP_1 = _H.value("idSgTyp1")      # idSgTyp1     — shape generator 1's cycle mode, 0..3
    SG_TYP_5 = _H.value("idSgTyp5")      # idSgTyp5
    TIME_SEL = _H.value("idTimeSel")      # idTimeSel    — delay time, 50 ms * 2^n
    ROW_TYP_1 = _H.value("idRowTyp1")     # idRowTyp1    — what the AudioL/R matrix rows carry
    ROW_TYP_2 = _H.value("idRowTyp2")     # idRowTyp2    — what the SubL/R rows carry
    ALIAS_DELAY = _H.value("idAliasDelay")   # idAliasDelay — the delay's nyquist filter, off when true


class Task(IntEnum):
    """Values for CC.TASK on channel 16.

    THIS ENUM HELD FOUR VALUES AND WAS READ AS THOUGH IT HELD ALL OF THEM.
    "There is no partial dump" was written into `CLAUDE.md`, into
    `docs/OSMOSE_MIDI_PROTOCOL.md` and into the rationale for caching every
    preset's whole dump — and it was a true statement about the four `ccTask`
    values somebody had looked up, generalised into a false one about the
    header. The vendor's own copy (`ref/Haken Editor 1052/HE/User Guides/
    HakenMidi.h`) enumerates sixty-odd. The ones this project can use are
    below; the rest are firmware download, calibration and the device's own
    `tx:` message-bar chatter.
    """

    CUR_GLO_TO_FLASH = _H.value("curGloToFlash")  # commit the current preset and globals to flash
    CONFIG_TO_MIDI = _H.value("configToMidi")   # dump the entire current configuration
    USER_TO_MIDI = _H.value("userToMidi")     # dump hardware/version info and user preset names
    SYS_TO_MIDI = _H.value("sysToMidi")      # dump system preset names
    LOADS_TO_MIDI = _H.value("loadsToMidi")    # auto-dump on every subsequent preset load

    # ── The narrow read — CONFIRMED ON HARDWARE 2026-08-02 ───────────────────
    # The header (10.52:760, dated 10.36) has it sending the preset's control
    # text to MIDI: it asks for `s_ConText` ALONE — the six macro labels, the `C=` tag list and
    # the `A=` author.
    #
    # IT WORKS. Measured on the Pi against firmware 10.52, twice: **73 messages
    # against 661**, and the text came back IDENTICAL to the full dump's, byte
    # for byte, compared facet by facet. Two configuration dumps either side
    # showed nothing written. `scripts/probe_partial_dump.py text`.
    #
    # TWO LIMITS THAT DECIDE WHAT IT CAN BE USED FOR, both measured:
    #
    #   IT CARRIES STREAM 1 AND NOTHING ELSE — so it does NOT carry the preset
    #   NAME, which is `s_Name`, stream 0. `Dump.preset_name` comes back EMPTY.
    #   Anything asking "which preset is loaded?" still costs a whole
    #   configuration; this answers "what does the loaded preset CALL its six
    #   macros, and who wrote it".
    #
    #   IT IS NOT TERMINATED BY A CHANNEL-16 PROGRAM CHANGE. A configuration
    #   dump is bracketed by one and `Collector` closes on it; this reply has
    #   none, so a collection around it closes on QUIET alone. Anything wiring
    #   this up inherits that, and `Dump.complete` is False for a perfectly
    #   good reply.
    CONT_TXT_TO_MIDI = _H.value("contTxtToMidi")

    # The header (10.52:783, dated 10.43) has it requesting the analysis
    # names, a subset of what `userToMidi` returns.
    #
    # IT ANSWERS — 162 messages, carrying `Stream.ANLYS_NAME` (27) and no
    # other: 40 slots, every one of them a single space. That is the same
    # emptiness `sysToMidi` was already known to bracket, reached directly and
    # agreeing, and the fact worth having is the narrower one — the task number
    # is LIVE. "Answered with an empty list" and "ignored" are different facts
    # about the firmware and they look identical if nobody asks.
    ANLYS_TO_MIDI = _H.value("anlysToMidi")

    # ── The two that CHANGE THE LOADED PRESET ───────────────────────────────
    # Previous and next system preset, both dated 8.59 (HakenMidi.h:785-786).
    # NAMED SO THEY CAN BE RECOGNISED, exactly as `MatOp.BEGIN_POS` is, and
    # given NO BUILDER for the same reason: everything else in this enum is a
    # question, and these two are a preset load. That puts them on the wrong
    # side of the one rule this instrument does not forgive — NEVER TRANSMIT
    # WHILE A PRESET CHANGE IS UNDERWAY — because sending one CREATES the
    # window, and anything that fires a second while the first is loading is
    # the failure mode that needs a reboot.
    #
    # They also carry no address, so nothing about the message says where the
    # instrument will end up; only its own idea of "next" does. Restoring means
    # sending the inverse and CHECKING THE NAME CAME BACK, which is what
    # `probe_partial_dump.py preset` does under an explicit opt-in flag.
    DEC_PRESET = _H.value("decPreset")
    INC_PRESET = _H.value("incPreset")

    # ── The one-message matrix edit ──────────────────────────────────────────
    # Step a numeric matrix point down or up, both dated 9.70
    # (HakenMidi.h:824-825). NO ADDRESS AND NO VALUE: they act on whatever the
    # device's own cursor is selecting, which is what makes them the smallest
    # mutation this protocol has and the gentlest first thing to try on an
    # instrument that has never been written to. The editor binds them to the
    # left and right arrow keys with auto-repeat — `del 200` then `metro 50`,
    # `_Haken_Editor_.maxpat` obj-37 — so it expects the device to take one
    # every 50 ms.
    #
    # "Numeric" is load-bearing: they step a cell holding a CONSTANT. What they
    # do to a cell naming a formula is not stated anywhere and has not been
    # tried. See `nudge_cell`.
    NUM_DEC_MAT = _H.value("numDecMat")      # numDecMat — left arrow
    NUM_INC_MAT = _H.value("numIncMat")      # numIncMat — right arrow


class Category(IntEnum):
    """Values for ccBankH when STORING, rather than selecting.

    A store may only target one of these three — not an arbitrary bank number.
    """

    USER = _H.value("catUser")            # catUser  — the 128 user preset slots
    EDIT_BUFFER = _H.value("catEdBuf")   # catEdBuf — what is loaded right now
    SYSTEM_SLOT = _H.value("catSSlot")   # catSSlot


class CompOpt(IntEnum):
    COMPRESSOR = _H.value("masComp")
    DRIVE = _H.value("masTanh")             # the header's master tanh


class ReciType(IntEnum):
    """Values for Mat.RECI_TYPE — the global FX algorithm."""

    SHORT_REVERB = _H.value("R_shortRev")
    MOD_DELAY = _H.value("R_modDel")
    SWEPT_ECHO = _H.value("R_swepEcho")
    ANALOG_ECHO = _H.value("R_anaEcho")
    LPF_ECHO = _H.value("R_digEchoLPF")
    HPF_ECHO = _H.value("R_digEchoHPF")
    LONG_REVERB = _H.value("R_longRev")


HW_OSMOSE = _H.value("hw_o49")  # the Osmose's hardware-type field value


# ── Message construction ──────────────────────────────────────────────────────

def control(cc: int, value: int, channel: int = CH_CONTROL) -> mido.Message:
    """A plain control change. Defaults to channel 1, where Osmose listens."""
    return mido.Message("control_change", channel=channel,
                        control=int(cc), value=_check7(value))


def s_data(first: int, second: int) -> mido.Message:
    """One `sData` message: channel-16 poly key pressure carrying two 7-bit bytes.

    This is the protocol's bulk-data primitive, standing in for the SysEx that
    the EaganMatrix does not use.
    """
    return mido.Message("polytouch", channel=CH_CONFIG,
                        note=_check7(first), value=_check7(second))


def poke(stream: Stream, poke_id: int, value: int) -> list[mido.Message]:
    """Write one configuration value.

    Wire order per the header: `ccStream stream_Poke; sData(id, value)`.
    Pokes need no StreamEnd — only the non-poke streams are terminated.
    """
    return [
        control(CC.STREAM, int(stream), channel=CH_CONFIG),
        s_data(poke_id, value),
    ]


def mat_poke(poke_id: Mat, value: int) -> list[mido.Message]:
    """Write one value into the matrix configuration (stream 20)."""
    return poke(Stream.MAT_POKE, int(poke_id), value)


def stream_bytes(stream: Stream, payload: bytes) -> list[mido.Message]:
    """Send a non-poke stream, e.g. an ASCII name.

    Streams must contain an *even* number of sData bytes, so an odd payload is
    zero-padded, and they are terminated with StreamEnd.
    """
    data = bytes(payload)
    if len(data) % 2:
        data += b"\x00"
    msgs = [control(CC.STREAM, int(stream), channel=CH_CONFIG)]
    msgs += [s_data(data[i], data[i + 1]) for i in range(0, len(data), 2)]
    msgs.append(control(CC.STREAM, int(Stream.STREAM_END), channel=CH_CONFIG))
    return msgs


def task(which: Task) -> mido.Message:
    """Ask the device to perform a task, or report."""
    return control(CC.TASK, int(which), channel=CH_CONFIG)


def request_config_dump() -> mido.Message:
    """Ask for a full configuration dump.

    Only useful when the Osmose's `usb haken mode` is set to `2/3 note & matrix`;
    it defaults to `3/3 disabled`. Whether the Osmose honours this at all is a
    Phase 0 question — it is known not to answer the editor handshake.
    """
    return task(Task.CONFIG_TO_MIDI)


def request_control_text() -> mido.Message:
    """Ask for the preset's CONTROL TEXT alone — `ccTask` 22, `contTxtToMidi`.

    ONE MESSAGE, AND IT WRITES NOTHING. It is the same class of thing as
    `request_config_dump`, which this app already sends every ten seconds: a
    request, not a poke, not a program change, and not CC 117. What comes back
    should be `s_ConText` — the six macro labels, the `C=` tag list and the
    `A=` author — rather than the whole ~605-message configuration.

    CONFIRMED ON HARDWARE 2026-08-02, firmware 10.52: **73 messages against
    661**, text IDENTICAL to the configuration's, nothing written. See
    `Task.CONT_TXT_TO_MIDI` for the two limits that decide what it is good
    for — no preset NAME, and no terminating program change.

    THE MESSAGE SAVING IS 9x AND THE TIME SAVING IS NOT. Measured: 0.39 s and
    0.64 s for the partial against 0.59-0.99 s for a full dump. Most of a
    partial's wall time is the device's fixed response latency rather than
    transmission, so this buys a ~9x cut in messages — which is what costs the
    Pi its frame budget, through the collector and the decoder — and roughly a
    third off the latency. Anybody quoting this as "nine times faster" is
    quoting the wrong number.

    AND A PARTIAL THAT RETURNED *DIFFERENT* TEXT WOULD BE WORSE THAN ONE THAT
    RETURNED NOTHING. There is already one thing on this wire that carries a
    TRUNCATED `s_ConText` and passes every guard written as "did it tell us the
    text?" — the ~20-message announcement, which holds the tag list and neither
    the macro labels nor the author. This one is not that; it was CHECKED
    facet by facet rather than assumed, and anything wiring it into the surface
    has to keep checking, not merely test that a stream 1 arrived.
    """
    return task(Task.CONT_TXT_TO_MIDI)


def select_preset(bank: int, program: int) -> list[mido.Message]:
    """Recall a preset.

    The Osmose diverges from other EaganMatrix devices here: bank select and
    program change go on channel 1 with no bank LSB, where a Continuum would
    use channel 16 and send both bank bytes. pachde-CHEM branches on the same
    distinction via its `osmose_target` flag.

    Banks 0-29 are playlists (128 slots each), 30-34 factory and expansion.

    Careful: the Osmose's own display numbers banks and programs 1-128,
    following Ableton's convention. These arguments are wire values, 0-127.
    """
    return [
        control(CC.BANK_H, _check7(bank)),
        mido.Message("program_change", channel=CH_CONTROL, program=_check7(program)),
    ]


# ── Writing a patch point ─────────────────────────────────────────────────────
# MEASURED, 2026-08-02/03: `commit`, then `create`/`delete`, both ran against
# real hardware. The surface calls this on every tap of a matrix cell
# (`wiring.py` connects `Matrix.valueRequested` to `Engine.set_cell_value`).
#
# WHAT WAS MEASURED: into `'smooth operator'` at `Noise -> SL`, an address the
# dump did not mention — CREATE took the patch 38 -> 39 cells with exactly one
# differing, `ccMatVal` 0 took it back to 38 with ZERO differing from the
# baseline, and a recall confirmed it. So the bare form below is the one that
# was sent and it works.
#
# THE EDITOR-SOURCE READING BELOW IS KEPT, because it is still the reason to
# believe the form generalises beyond the one address it was tried at. Three of
# its four points were read out of the vendor's own source
# (docs/HAKEN_EDITOR_EVIDENCE.md §1); the fourth is what the probe settled:
#
#   ATTESTED   the value table, `ccMatDecHi` -> `ccMatDecLo`-if-nonzero ->
#              `ccMatVal`, and that none of it branches on the device — the
#              editor's matrix patchers mention no `isContinuum` and no
#              `Osmose`, so this is the EaganMatrix and not Continuum hardware.
#   ATTESTED   mute is an OPERATION, `ccMatOp` 121/122/123 against the cell
#              ccRow/ccCol point at. See CELL_MUTE_BIT.
#   ATTESTED   the cursor is CONFIRMABLE before anything is committed — the
#              editor gates its own keyboard on the device echoing `matHilite`
#              back. `select_cell` and `cursor_echo` are that handshake.
#   NOT        that a bare `ccRow`/`ccCol` positions the cursor for a
#              `ccMatVal` with no `ccMatOp` between them, which is exactly the
#              form `set_cell` builds. The editor always selects with
#              `matSelPos` first, so it says nothing either way. Three things
#              still say the bare form is right: the header calls ccRow and
#              ccCol "select row/column in matrix" unqualified; the device's own
#              transmission is bare row/col/value triples; and the 529 Osmose
#              factory preset ARCHIVES write them as bare triples and are played
#              to the device verbatim by its own loader. **AND IT IS A
#              MEASUREMENT NOW** — the bare form is what `create` sent, so the
#              editor's silence about it no longer matters.
#
# The cell's ADDRESS is a cursor the device holds between messages, which is why
# this returns a list rather than one message and why `cell_writes` exists
# beside it: a run of cells down one column costs one ccCol.

MAT_VALUE_MAX = int(CellValue.CUBE)     # 60; 61..63 are not in the header's matXxx

#: Where `deselect_cell` parks the cursor. The editor's own Escape key, verbatim
#: from `HE MatrixPlotter.maxpat` obj-47 (`t 127 63 15 b`, comment "impossible
#: row,col"): row 15, column 63. Column 63 is past `nCols` (61), so a commit
#: that arrived with the cursor here lands nowhere at all.
NOWHERE = (15, 63)


def _check_address(row: int, col: int) -> None:
    if not 0 <= row <= 16:
        raise ValueError(f"matrix row out of range: {row} (expected 0..16)")
    if not 0 <= col <= 60:
        raise ValueError(f"matrix column out of range: {col} (expected 0..60)")


def set_cell(row: int, col: int, value: int, *, muted: bool = False,
             dec_hi: int = 0, dec_lo: int = 0) -> list[mido.Message]:
    """One patch point: address it, commit it, then state its mute.

    THE ADDRESS IS ALWAYS RESTATED, and that is deliberate rather than lazy.
    `ccRow` and `ccCol` persist in the device between messages, so eliding an
    unchanged one is legal — but the cursor is also moved by the device's OWN
    traffic: a configuration dump sends ccRow and ccCol once per patch point,
    ~25 times, and a dump can arrive at any moment. Anything that remembered
    where the cursor was would be right until the idle poll answered, and then
    would commit a value into whichever cell the dump happened to leave it on.
    `cell_writes` elides within ONE batch, where nothing of ours has yielded.

    MUTE IS AN OPERATION HERE AND A BIT ON THE WAY BACK, and that asymmetry is
    the sharpest thing in this file. `value` is always the bare one — 0 for no
    connection, 1..44 for formulas A..V', 45..48 for W/X/Y/Z squared, 49 for a
    fractional constant, 50..58 for the constants 1..9, 59/60 for the row
    squared and cubed — and the mute travels as a following `ccMatOp`
    `matSetMute` (122) or `matClrMute` (123), both of which the header defines
    as acting "on ccRow,ccCol matrix point", which this has just stated. A
    caller passing 65 meaning "constant 2, muted" is refused; pass 1 with
    `muted=True`. `+64` in a `ccMatVal` is how the DEVICE reports a mute and it
    is not how anything writes one — see CELL_MUTE_BIT, and note that
    `decode(set_cell(..., muted=True))` therefore reports the cell UNMUTED. The
    round trip is not meant to close on this one field.

    THE MUTE IS ALWAYS STATED, in both directions, for the same reason the
    address is: it makes the write total. `matSetMute`/`matClrMute` are the
    only two messages here that say anything about the mute, and whether a
    `ccMatVal` commit clears the flag by itself is unmeasured — so a write that
    only ever set it would silently inherit whatever the cell held, and a cell
    that came back muted when the caller asked for a plain one is the kind of
    wrong that reads as "the write did not land".

    THE DECIMAL DIGITS ARE SENT ONLY FOR A FRACTIONAL CONSTANT, and then BOTH
    of them even when the low pair is zero. The header says ccMatDecLo is
    "omitted when zero", and the editor does omit it — but that is a statement
    about a value the sender KNOWS it just set. Whether the device clears its
    own register after a commit is unmeasured; our decoder does, because it has
    to guess and clearing is safe either way. An omitted zero would inherit the
    previous cell's digits if the device latches, so this diverges from the
    editor deliberately: one extra message is cheaper than that question.
    """
    _check_address(row, col)
    if not 0 <= value <= MAT_VALUE_MAX:
        raise ValueError(
            f"ccMatVal out of range: {value} (expected 0..{MAT_VALUE_MAX}). "
            f"61..63 are not in the header's matXxx list, and the mute bit is "
            f"`muted=True` rather than +{CELL_MUTE_BIT}")

    messages = [control(CC.ROW, row, channel=CH_CONFIG),
                control(CC.COL, col, channel=CH_CONFIG)]
    if value == int(CellValue.DECIMAL):
        # ccMatDecHi precedes ccMatDecLo precedes the commit — the header's
        # order, and the order the device itself transmits in.
        messages.append(control(CC.MAT_DEC_HI, dec_hi, channel=CH_CONFIG))
        messages.append(control(CC.MAT_DEC_LO, dec_lo, channel=CH_CONFIG))
    messages.append(control(CC.MAT_VAL, value, channel=CH_CONFIG))
    messages.append(control(CC.MAT_OP,
                            int(MatOp.SET_MUTE if muted else MatOp.CLEAR_MUTE),
                            channel=CH_CONFIG))
    return messages


def set_cell_mute(row: int, col: int, muted: bool) -> list[mido.Message]:
    """Mute or unmute one patch point WITHOUT touching what it holds.

    The smallest observable change this protocol has for a patch point: the
    connection, its formula and its constants are all left alone and only
    `matDisBit` moves. It is what `probe_matrix_write.py` uses, for that reason.

    `matSetMute` and `matClrMute` both act "on ccRow,ccCol matrix point"
    (HakenMidi.h:680-681), so the address goes first and is restated in full —
    the cursor is not ours alone, see `set_cell`.

    `MatOp.TOGGLE_MUTE` (121) is the editor's space bar and is deliberately not
    offered: a toggle asks the device to decide, so its result depends on a
    state the caller has not read, and a toggle that arrives twice is a toggle
    that did nothing.
    """
    _check_address(row, col)
    return [
        control(CC.ROW, row, channel=CH_CONFIG),
        control(CC.COL, col, channel=CH_CONFIG),
        control(CC.MAT_OP, int(MatOp.SET_MUTE if muted else MatOp.CLEAR_MUTE),
                channel=CH_CONFIG),
    ]


def cell_writes(cells) -> list[mido.Message]:
    """Several patch points, with the cursor moved as little as possible.

    `cells` is an iterable of `((row, col), value, muted, dec_hi, dec_lo)`.
    Sorted by (row, col) and de-duplicated of consecutive addressing, so a
    column of cells sends its `ccCol` once — which is exactly what the device
    does when it reports them.

    THE FIRST CELL ALWAYS STATES BOTH. See `set_cell`: the cursor is not ours
    alone, so a batch may assume nothing about where it starts.
    """
    out: list[mido.Message] = []
    row_at = col_at = None
    for (row, col), value, muted, dec_hi, dec_lo in sorted(cells):
        one = set_cell(row, col, value, muted=muted, dec_hi=dec_hi, dec_lo=dec_lo)
        if row == row_at:
            one = [m for m in one if m.control != int(CC.ROW)]
        if col == col_at:
            one = [m for m in one if m.control != int(CC.COL)]
        row_at, col_at = row, col
        out += one
    return out


# ── Selecting a cell, and hearing the device agree ────────────────────────────
# THE ONLY HANDSHAKE IN THIS PROTOCOL, and this project did not know it existed
# until the editor's source was read on 2026-08-02. Everything else here is
# fire-and-forget: a poke, a macro, a recall — nothing acknowledges anything.
# A matrix SELECTION does. The device answers `ccRow`, `ccCol`, the cell's own
# `ccMatVal` and a `ccMatOp` highlight, and the Haken Editor gates its whole
# keyboard on that reply — `HE Matrix.maxpat` obj-8's gate is opened by
# `r Hilite.Norm`/`r Hilite.Wide` and closed by `r Hilite.Hide`, so it will not
# commit a value until the device has said where it is pointing.
#
# ─── ...AND THIS OSMOSE DOES NOT IMPLEMENT IT. MEASURED, 2026-08-02 ──────────
#
# `ccRow`/`ccCol`/`ccMatOp` 127 drew NO REPLY OF ANY KIND: six seconds of
# listening, BOTH ports open, rtmidi ignoring nothing, the panel stopped, and
# `usb haken mode` at `2/3 note & matrix` — the setting under which the same
# instrument answers eleven dumps of 651 messages each. Nothing came back.
#
# So `cursor_echo` and `confirmed_at` have nothing to decode on THIS
# instrument, and everything the surface writes has to be TOTAL: `set_cell_mute`
# states the row and the column in the same three messages that carry the
# operation, and `osmose/qt/models/matrix.py`'s `select()` is a local view state
# that puts nothing on the wire. What is left is commit-then-verify at ~605
# messages, which is why the panel's VERIFY is a button.
#
# THE CODE IS KEPT, and not as a monument. It is the header's documented
# behaviour and the editor's own inbound route, so it is what a Continuum or an
# EaganMatrix Module would do — this is a fact about one instrument's firmware
# and not about the protocol. `HakenMidi.h` gives `matHilite` no version stamp
# to check the way `ccTask` lines carry one, and "ignored" and "not implemented"
# are the same bytes; the honest form of this negative is *"firmware 10.52 on
# this unit does not answer it"*.
#
# What it was FOR is worth keeping in view, because it is what the Osmose costs
# us. The editor draws the matrix and the user clicked on it; this project
# writes into an instrument it cannot see, on a cursor the device's own dumps
# move ~25 times each. A confirmation before a commit is the difference between
# "the write went where it was aimed" and "the write went somewhere" — and
# without it, restating the address in every message is the only defence there
# is.


def select_cell(row: int, col: int) -> list[mido.Message]:
    """Point the device's cursor at one patch point and ask it to say so.

    `ccRow`, `ccCol`, then `ccMatOp` `matSelPos` — the editor's mouse-up,
    `HE MatrixPlotter.maxpat` obj-4 (`buddy 3` fires right to left, so row
    first). Listen to what comes back with `cursor_echo`.

    SEND NO `matBegPos` BEFORE THIS, EVER. `matSelPos`'s header line makes the
    select a DRAG of the value to here whenever a valid `matBegPos` stands
    elsewhere — so a `matBegPos` (116) left over from earlier in the session
    turns this selection into a MOVE, and the value leaves the cell it was in.
    Nothing in this module builds one, and `MatOp.BEGIN_POS` carries the same
    warning; the risk is anything ELSE on the wire, which is why a probe should
    open a port of its own rather than share the app's.
    """
    _check_address(row, col)
    return [
        control(CC.ROW, row, channel=CH_CONFIG),
        control(CC.COL, col, channel=CH_CONFIG),
        control(CC.MAT_OP, int(MatOp.SELECT_POS), channel=CH_CONFIG),
    ]


def deselect_cell() -> list[mido.Message]:
    """Park the cursor where a commit can do no harm.

    The editor's own Escape key, verbatim: row 15, column **63**, `matSelPos`
    (`HE MatrixPlotter.maxpat` obj-47, whose comment reads *"impossible
    row,col"*). Column 63 is past `nCols`, so this is the one address in the
    protocol that is safe to leave the cursor on — worth doing after any
    experiment, since the next `ccMatVal` from anywhere lands wherever the
    cursor was left.

    It goes through `control` rather than `select_cell` precisely because
    `select_cell` refuses column 63, which is the whole point of it.
    """
    row, col = NOWHERE
    return [
        control(CC.ROW, row, channel=CH_CONFIG),
        control(CC.COL, col, channel=CH_CONFIG),
        control(CC.MAT_OP, int(MatOp.SELECT_POS), channel=CH_CONFIG),
    ]


def nudge_cell(step: int) -> mido.Message:
    """Step the SELECTED numeric patch point by one, in ONE message.

    `ccTask` 88 `numDecMat` for a negative step, 89 `numIncMat` for a positive
    one — the editor's left and right arrow keys (`_Haken_Editor_.maxpat`
    obj-37, `p RepeatArrowLR`, which auto-repeats at `metro 50`).

    THE SMALLEST THING THIS PROTOCOL CAN BE ASKED TO DO TO THE MATRIX, and
    therefore the right first experiment on an instrument that has never been
    written to: no address, no value, nothing to get wrong, and the inverse
    message puts it back. It acts on whatever the device's cursor is selecting,
    so `select_cell` and a confirmed `cursor_echo` come first — sent blind it
    moves whichever cell the last dump happened to leave the cursor on.

    `step` is a DIRECTION, not an amount: the protocol has no multi-step form,
    so anything but +1 or -1 would be this function inventing one. Send it
    repeatedly for a bigger move, as the editor's auto-repeat does.
    """
    if step not in (1, -1):
        raise ValueError(
            f"nudge_cell takes +1 or -1, not {step}: numDecMat/numIncMat carry "
            f"no amount, and repeating the message is the only bigger step "
            f"there is")
    return task(Task.NUM_INC_MAT if step > 0 else Task.NUM_DEC_MAT)


def nudge_cell_at(row: int, col: int, step: int) -> list[mido.Message]:
    """Aim at one patch point and step it. `ccRow`, `ccCol`, then `ccTask`.

    `nudge_cell` alone carries NO ADDRESS — it acts on whichever cell the
    device's cursor is resting on, and this instrument will not say where that
    is (`matSelPos` draws no reply, measured 2026-08-02). Sent blind it steps
    whichever cell the last configuration dump happened to leave the cursor on,
    which is ~25 addresses per dump and one every ten seconds from the idle
    poll alone.

    So the address is restated in full, exactly as `set_cell` and
    `set_cell_mute` restate theirs, and for exactly their reason: THE CURSOR IS
    NOT OURS. This is the only support the aim has — there is no confirmation —
    and it is the same support `probe_matrix_write.py nudge` ran on when it
    stepped `BankA -> B1` from 0.2000 to 0.2100 on 2026-08-02 and put it back:
    `confirm()` sends `ccRow` and `ccCol` before it listens, so THE CELL THAT
    MOVED IS THE CELL THAT WAS ADDRESSED.

    WHAT IT DOES TO A CELL IS THE DEVICE'S ARITHMETIC AND NOT OURS. `numDecMat`
    and `numIncMat` step the value the firmware holds; nothing here predicts
    the result, which is why a caller has to read the patch back rather than
    assume. The one measured step moved a fractional constant by 1/100 — that
    is one point on one value class and says nothing about what a step does to
    a formula letter or a whole constant.
    """
    _check_address(row, col)
    return [control(CC.ROW, row, channel=CH_CONFIG),
            control(CC.COL, col, channel=CH_CONFIG),
            nudge_cell(step)]


@dataclass(frozen=True)
class CursorEcho:
    """Where the device says its matrix cursor is, and what is under it.

    Built by `cursor_echo` from what came back after a `select_cell`. Every
    field is what the DEVICE said; nothing here is what we asked for, which is
    the entire point — `confirmed_at` is how a caller finds out the two agree.
    """

    row: int | None = None
    col: int | None = None
    value: int | None = None  # ccMatVal, with the mute bit taken off
    muted: bool = False     # ...and here it is, because this is the READ side
    dec_hi: int = 0
    dec_lo: int = 0
    #: A `matHiliteWide` (117) or `matHilite` (118) arrived and was not
    #: withdrawn by a `matNoHilite` (119). This is the editor's own gate.
    hilited: bool = False
    #: It was the WIDE highlight — the header's "wide highlight current
    #: position", which the editor pairs with `ccNeighborInd`.
    wide: bool = False
    #: A `matAtHilite` (120) arrived: "at matrix data for highlit point", the
    #: device volunteering what the selected cell holds.
    contents_reported: bool = False

    @property
    def decimal(self) -> float:
        """The fractional constant, when `value` is `CellValue.DECIMAL`."""
        return self.dec_hi / 100 + self.dec_lo / 10000

    def confirmed_at(self, row: int, col: int) -> bool:
        """True only if the device highlighted the cell that was asked for.

        THE ONLY QUESTION WORTH ASKING BEFORE A WRITE. A highlight somewhere
        else is worse than no highlight at all: it means the cursor moved
        between the select and now — a dump arriving, a stray `matBegPos`
        turning the selection into a drag — and a commit would land there.
        """
        return self.hilited and (self.row, self.col) == (row, col)


def cursor_echo(messages) -> CursorEcho:
    """What the device said about its matrix cursor, out of a window of traffic.

    Feed it everything received after a `select_cell` and it returns the state
    the device left the cursor in. The decode follows the editor's own inbound
    route exactly — `HE MatrixPlotter.maxpat` obj-4, `route 45 34 40 41 44 43
    42` — including how it takes the mute apart: the editor splits the incoming
    `ccMatVal` with `& 63` for the value and `>> 6` into `s Mute`, which is the
    same arithmetic `dump.decode` does and an independent confirmation of it.

    DO NOT FEED IT A DUMP. A configuration dump is a few hundred messages of
    `ccRow`/`ccCol`/`ccMatVal` reporting the whole matrix, and this returns the
    LAST of anything it sees — so over a dump it answers with the final patch
    point transmitted, `hilited` False, and looks perfectly well-formed. It
    answers a narrow question about a short window and has no way to tell it
    was handed the wrong one. `Dump.cells` is what reads a dump.

    Only channel-16 control changes are considered; everything else — the
    keyboard, the ping, another client's channel-1 traffic — is skipped, so a
    window that happens to contain a note is not a problem.
    """
    row = col = value = None
    muted = False
    dec_hi = dec_lo = 0
    hilited = wide = contents = False

    for message in messages:
        if (message.type != "control_change"
                or getattr(message, "channel", None) != CH_CONFIG):
            continue
        if message.control == int(CC.ROW):
            row = message.value
        elif message.control == int(CC.COL):
            col = message.value
        elif message.control == int(CC.MAT_DEC_HI):
            dec_hi = message.value
        elif message.control == int(CC.MAT_DEC_LO):
            dec_lo = message.value
        elif message.control == int(CC.MAT_VAL):
            value = message.value & ~CELL_MUTE_BIT
            muted = bool(message.value & CELL_MUTE_BIT)
        elif message.control == int(CC.MAT_OP):
            if message.value == int(MatOp.HILITE_WIDE):
                hilited, wide = True, True
            elif message.value == int(MatOp.HILITE):
                hilited, wide = True, False
            elif message.value == int(MatOp.NO_HILITE):
                # The editor's `s Hilite.Hide`, which SHUTS its keyboard gate.
                # A withdrawal is not silence: the device is saying it has no
                # selection, so anything committed now goes to the last cursor
                # rather than nowhere.
                hilited, wide = False, False
            elif message.value == int(MatOp.AT_HILITE):
                contents = True

    return CursorEcho(row=row, col=col, value=value, muted=muted,
                      dec_hi=dec_hi, dec_lo=dec_lo,
                      hilited=hilited, wide=wide, contents_reported=contents)


# ── Reading ONE parameter ─────────────────────────────────────────────────────
# THE ONLY PER-PARAMETER READ THIS PROTOCOL HAS. `ccTask` offers configToMidi,
# userToMidi, sysToMidi and loadsToMidi and nothing narrower, and ccStream+sData
# is write-only — so learning one value cost ~605 messages and ~1.4 s. Channel 2
# carries RELATIVE versions of the channel-1 controls and the device echoes the
# resulting ABSOLUTE value back on channel 1, so a delta meaning "no change" is
# a two-message read.
#
# Measured 2026-07-31 (docs/OSMOSE_MIDI_PROTOCOL.md § Reading ONE parameter):
# all 25 CC-addressable parameters echoed, every echo matched a full dump taken
# immediately before, and a dump taken after differed in exactly one CC — 82,
# ccLoopDetect, a diagnostic that moves between any two dumps. Nothing was
# written.

#: The delta that means "move this parameter by nothing".
#:
#: ITS NEIGHBOUR IS DESTRUCTIVE, WHICH IS WHY IT IS NAMED HERE AND NOWHERE ELSE.
#: Nothing in the protocol says which value means "no change" and the two
#: conventions in the wild disagree — binary-offset encodings centre on 0,
#: two's-complement and sign-magnitude on 64. This device is the second kind:
#: a delta of **0 is a WRITE**, measured moving EQ tilt from 64 to 0. A literal
#: at a call site is one typo away from a silent parameter change, on a surface
#: whose whole job is to report what the instrument holds.
RELATIVE_NO_CHANGE = 64


def read_request(cc: int) -> mido.Message:
    """Ask the device what channel-1 CC `cc` currently holds.

    One message out, one message back:

        ch2 (0xB1) cc N = 64        # "move parameter N by nothing"
        ch1 (0xB0) cc N = <value>   # ...and the device says where N is

    THE ECHO IS 7-BIT AND CARRIES NO FRACTION PREFIX, even on a macro — there is
    no ccFracIM48 in front of it — so a read confirms the top seven bits and
    nothing more. It also reaches no stream-20 poke (FX algorithm, bend range,
    the pedals, the preserve flags), no patch point, no name, label or tag: those
    have no channel-1 form, so they have no channel-2 form either. A read is an
    economy on VALUES and never a replacement for the dump.

    `ccLoopDetect` (CC 82) rides along with some echoes, on both channels.
    Anything correlating an answer must match on the CC NUMBER and never take
    the next message that arrives.
    """
    return control(cc, RELATIVE_NO_CHANGE, channel=CH_RELATIVE)


# ── Extended macros m7..m90 ───────────────────────────────────────────────────

@dataclass(frozen=True)
class MacroAddress:
    """Where an extended macro lives: an LSB CC, an MSB CC, and a 14-bit value."""

    lsb_cc: int
    msb_cc: int


def macro_address(n: int) -> MacroAddress:
    """Resolve extended macro `n` (7..90) to its CC pair.

    The encoding is the easiest part of this protocol to get wrong. Macros
    m7-m48 and m49-m90 reuse *the same* CC numbers; which bank a CC refers to
    is decided by the fractional-LSB CC that immediately precedes it —
    ccFracIM48 (86) for the lower bank, ccFracM49M90 (97) for the upper.

        m7 ..m30 -> CC  40..63     m31..m48 -> CC 102..119   (LSB via CC 86)
        m49..m72 -> CC  40..63     m73..m90 -> CC 102..119   (LSB via CC 97)

    pachde-CHEM has two known bugs here (`macro_msb_cc` computes 40 + n - 1
    rather than 40 + n - 7, and `handle_macro_cc` offsets by 48 where the
    header defines idMex = 42), so do not cross-check against it.
    """
    if not 7 <= n <= 90:
        raise ValueError(f"extended macro number out of range: {n} (expected 7..90)")

    if n <= 48:
        lsb = int(CC.FRAC_I_M48)
        msb = 40 + (n - 7) if n <= 30 else 102 + (n - 31)
    else:
        lsb = int(CC.FRAC_M49_M90)
        msb = 40 + (n - 49) if n <= 72 else 102 + (n - 73)

    return MacroAddress(lsb_cc=lsb, msb_cc=msb)


#: Full scale for a 14-bit control change on this protocol: `127 << 7`.
#:
#: NOT 16383. The fraction REFINES a 7-bit value rather than extending its
#: range — `value14 = (msb << 7) | lsb` with msb at its maximum of 127 and lsb
#: at 0 is 16256, and a stream carrying no fractions at all therefore reads
#: exactly `value / 127`. A control declared 0..16383 would be unreachable in
#: its top 127 counts and would read 1% low against the instrument's own idea
#: of full.
FINE_MAX = 127 << 7


def fine_control(cc: int, value14: int,
                 lsb_cc: int = int(CC.FRAC_I_M48)) -> list[mido.Message]:
    """One 14-bit control change: the fractional LSB, then the value's MSB.

    THE PREFIX COMES FIRST AND THAT IS THE WHOLE FORMAT. `ccFracIM48` (86)
    carries the low seven bits of the control change that FOLLOWS it — it is a
    prefix, not a suffix, and read the other way round it is wrong by one
    message and looks perfect in every screenshot. Measured 340 times over in
    `config-dump-fat-model-d.json` (off the tree since 2026-09-28: the private osmose-data repository's fixtures/, and git history), and the device transmits it this way
    always: 48 prefixes per dump, each immediately before a macro CC, no strays
    in either direction.

    ONLY SOME CONTROLS HAVE A 14-BIT FORM. Macros i..vi and m7..m90, and
    `ccJack1`/`ccJack2` — the header annotates those *"0..1 14' (with
    ccFracIM48)"* and nothing else on channel 1 carries the annotation. The FX
    dials, the EQ and the gains take no prefix; sending one to them is
    untested and this function is not how they are addressed.

    `macro_address` is the SEPARATE resolver for the extended macros m7..m90,
    where the same CC number means two different macros depending on which of
    the two prefixes preceded it. It refuses `n < 7` deliberately — macros
    i..vi are plain CC 12..17 and are addressed here instead.

THE OSMOSE ACCEPTS ONE. MEASURED 2026-07-31, and this docstring said it
    was an assumption for one day — wrongly, because the measurement was
    already in this repository when it was written. `probe_macro_lsb.py test`,
    against the instrument:

        macro 1   documented order (lsb, msb) : 14-bit
                  reversed order   (msb, lsb) : 7-bit
                  still there 8 s later       : held
        m7        the same, both rows
        latch:    the fraction was CONSUMED

    Four things follow and each is load-bearing. **It works in BOTH banks** —
    macro 1 is one the surface draws, which the header calls only *optionally*
    14-bit, and m7 is one the header calls always. **Order is not negotiable**:
    reversed, the macro landed 7-bit and the fraction was left pending inside
    the device, exactly as the header predicts, which is why this returns the
    pair as ONE list and why nothing may be interleaved between a prefix and
    its MSB. **A fraction is durable** — still reported 8 s later, so there is
    no internal 7-bit path quantising it away. And **it is CONSUMED by the CC
    it precedes rather than latched**, so a stale prefix cannot bleed sideways
    into another client's macro write.

    ...AND A FRONT-PANEL ENCODER CLEARS IT. Measured 2026-08-01 (T5) with the
    stimulus confirmed rather than assumed: armed at msb=49 lsb=100, the
    encoder moved 49 to 52, and the fraction came back ZERO. Two controls on
    one parameter with last-writer-wins is what any player expects; what it
    costs is the panel's ability to KNOW, because a macro's channel-2 echo is
    seven bits and carries no prefix. So fine adjustment is a gesture for the
    moment and not a setting the panel can defend, and anything drawing an
    "answered" mark on a macro can only ever mean *the top seven bits are
    confirmed*.

    docs/M0_RESULTS.md §2 and §7.
    """
    if not 0 <= value14 <= FINE_MAX:
        raise ValueError(
            f"14-bit value out of range: {value14} (expected 0..{FINE_MAX}). "
            f"Full scale is 127 << 7, not 16383 — the fraction refines a 7-bit "
            f"value rather than extending its range")
    return [
        control(lsb_cc, value14 & 0x7F),
        control(cc, (value14 >> 7) & 0x7F),
    ]


def set_macro(n: int, value14: int) -> list[mido.Message]:
    """Set extended macro `n` (7..90) to a 14-bit value.

    The LSB must be sent first — it is what selects which macro bank the
    following MSB CC refers to.
    """
    if not 0 <= value14 <= 0x3FFF:
        raise ValueError(f"14-bit value out of range: {value14}")
    addr = macro_address(n)
    return [
        control(addr.lsb_cc, value14 & 0x7F),
        control(addr.msb_cc, (value14 >> 7) & 0x7F),
    ]


# ── System Real-Time ──────────────────────────────────────────────────────────

def realtime(kind: str) -> mido.Message:
    """A System Real-Time message: `start`, `stop`, `continue` or `clock`.

    A one-line wrapper with a reason. `core/` may not import mido — the layering
    test enforces it, because a policy layer that can build wire bytes is one
    that will eventually build them slightly differently from this file. The
    clock master lives up there and is the only thing in the system that needs a
    message with no data in it, so this is where it asks for one.

    A CLOCK MASTER SENDS START, NOT JUST PULSES. A device following an external
    clock begins on `start` (0xFA) and ADVANCES on each `clock` (0xF8); a
    perfect 24-PPQN train with no Start in front of it runs nothing. v1 learned
    that the hard way, and it had been sending `stop` on halt all along — so
    after one stop the instrument was parked where no number of clocks could
    reach it.
    """
    return mido.Message(kind)


# ── Inbound filtering ─────────────────────────────────────────────────────────

def is_heartbeat(msg: mido.Message) -> bool:
    """True for `ccEdState` on channel 16 — the ~10.05 s state report.

    THE ONLY UNPROMPTED TRAFFIC THIS INSTRUMENT PRODUCES, and therefore the
    only liveness signal there is: the Osmose answers no discovery message at
    all, not Haken's editor handshake and not MIDI 1.0's own Identity Request.

    IT WAS `is_dsp_ping` AND IT TESTED CC 117 WITH NO CHANNEL AT ALL, which is
    two faults compounding. CC 117 on channel 1 is `m46`/`m88`, a macro MSB, so
    every True it returned for this instrument was macro data inside a
    configuration dump — twice per dump — and it returned True for the one
    thing the docstring said it was detecting exactly never: measured across
    all ten committed captures, **ch16 cc117 appears zero times.** The
    once-per-second cadence it claimed does not exist either; the real one is
    ~10.05 s.

    THE CHANNEL IS HALF THE PREDICATE, and that is the general shape rather
    than this bug: `HakenMidi.h` reuses small integers across five namespaces
    and the sharpest of them is the SAME CC NUMBER meaning different things on
    channel 1 and channel 16 — CC 40 is a macro and `ccRow`, CC 44 is a macro
    and `ccMatVal`. A predicate on a CC number with no channel test is a
    predicate on half a message.
    """
    return (msg.type == "control_change"
            and msg.channel == CH_CONFIG
            and msg.control == int(CC.ED_STATE))


def is_editor_traffic(msg: mido.Message) -> bool:
    """True for channel 15/16 messages, which Expressive E say to filter out.

    Any thru or router path must drop these rather than forward or record them.
    """
    return getattr(msg, "channel", None) in (14, CH_CONFIG)


def _check7(value: int) -> int:
    if not 0 <= value <= 127:
        raise ValueError(f"7-bit value out of range: {value}")
    return value


# ── Naming and storing ────────────────────────────────────────────────────────
# The header documents the order plainly (HakenMidi.h:370): on ch16, the
# category on ccBankH, the preset's high bits on ccBankL, then ccStore with
# the low bits.
#
# Three things are easy to get wrong here:
#
#   ccStore REPLACES the ProgramChange. The header notes at line 113 that a
#   ProgramChange READS a preset and ccStore WRITES one, so a store sends no
#   ProgramChange at all — send one and you recall instead of save.
#
#   ccBankL is sticky. It holds the high bits of the preset number and keeps
#   whatever it was last set to, so it is always sent explicitly even when 0.
#
#   The name is a SEPARATE message that must PRECEDE the store. It is the
#   s_Name stream, not a field of the store command.
#
# NOTHING HERE IS SENT WITHOUT A DELIBERATE CALL, AND NO UI CALLS IT. A store
# overwrites a user slot and flash_commit() writes flash; there is no undo on
# the device. The panel deliberately has no Save or Rename button, for a reason
# worth spelling out:
#
#   ON AN OSMOSE THIS PROBABLY DOES NOT DO WHAT IT LOOKS LIKE IT DOES. Since
#   firmware 2.0 presets live on the Osmose MAINBOARD, and Expressive E state
#   the EaganMatrix "permanently and exclusively accesses User Preset Slot 1"
#   on its DSP board, continuously resynced to whatever the mainboard loaded.
#   So a store to catUser lands in that one perpetually-overwritten scratch
#   slot: it will NOT create a preset you can find in the Osmose browser, and
#   it may leave the mainboard's idea of the current sound out of step with the
#   DSP's. A rename likewise changes only the DSP's copy, while the screen goes
#   on showing the mainboard's name — so it will look like it did nothing.
#   pachde-CHEM addresses Osmose presets on CHANNEL 1 with no ccBankL at all
#   (haken-midi.cpp:91-98), quite unlike the channel-16 form below, and has no
#   store path for Osmose whatsoever.
#
# The encoding is kept, tested and correct because it is the documented
# protocol and the reference implementation agrees with it byte for byte. It is
# not wired up because "correct on the wire" and "does something useful on this
# instrument" are different claims, and only the first one is established.
# Favourites are not here at all: they are not in the protocol in any form,
# only in the Osmose's own browser.

NAME_MAX = 32     # sData bytes in s_Name (HakenMidi.h:1064)


def encode_name(text: str) -> bytes:
    """ASCII for the s_Name stream.

    Non-ASCII is dropped rather than transliterated: the device's font has no
    glyph for it, and a mangled name is harder to notice than a missing letter.
    """
    ascii_only = "".join(c for c in text if 32 <= ord(c) < 127)
    return ascii_only[:NAME_MAX].encode("ascii")


def set_name(text: str) -> list[mido.Message]:
    """Name the edit buffer. Takes effect on the next store."""
    return stream_bytes(Stream.NAME, encode_name(text))


def set_control_text(text: str) -> list[mido.Message]:
    """Write the macro labels, category tags and author (s_ConText).

    Format, as parsed back out by dump.py: `i=Name ii=Name … vi=Name`, then
    `C=XX_YY` category codes and `A=Author_Name`.

    INFERRED, NOT DEMONSTRATED: pachde-CHEM only ever *reads* this stream, so
    while the encoding is certain the device's willingness to accept it is not.
    Verify against a dump before trusting it.

    UNCALLED ON PURPOSE, and not to be tidied away. Naming a preset is deferred
    rather than rejected — see docs/DEFERRED.md — and this is the encoding half
    of it, read out of the header alongside `set_name` and `store_preset` which
    ARE tested. Deleting it would throw away the research and not the risk.
    """
    return stream_bytes(Stream.CON_TEXT, text.encode("ascii", "ignore")[:256])


def store_preset(category: Category, number: int) -> list[mido.Message]:
    """Write the edit buffer into a slot. DESTRUCTIVE — overwrites it.

    Send set_name() first if the preset is to be named.
    """
    if category not in tuple(Category):
        raise ValueError(f"a store may only target {[c.name for c in Category]}, "
                         f"not {category!r}")
    number = _check7(number & 0x7F) if number < 128 else number
    return [
        control(CC.BANK_H, int(category), channel=CH_CONFIG),
        control(CC.BANK_L, (number >> 7) & 0x7F, channel=CH_CONFIG),
        control(CC.STORE, number & 0x7F, channel=CH_CONFIG),
    ]


def flash_commit() -> mido.Message:
    """Persist the current preset and globals. Survives a power cycle."""
    return task(Task.CUR_GLO_TO_FLASH)


def rename_current(text: str, persist: bool = True) -> list[mido.Message]:
    """Rename what is loaded, in place, without consuming a user slot.

    Stores back into the edit buffer (catEdBuf), which is what pachde-CHEM's
    Overlay.cpp does. The preset keeps its slot; only its name changes.
    """
    messages = set_name(text) + store_preset(Category.EDIT_BUFFER, 0)
    return messages + [flash_commit()] if persist else messages
