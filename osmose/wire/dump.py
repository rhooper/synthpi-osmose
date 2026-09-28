################################################################################
# dump.py — decode what the Osmose sends back.
#
# Asking for a configuration dump (ch16 CC109 = 16) produces a few hundred
# messages. They are not self-describing: a run of `sData` bytes means nothing
# until you know which stream is open, and the stream is selected by a separate
# `ccStream` message that came earlier. So decoding is a state machine, not a
# lookup.
#
#     ch16 CC 56 <stream>        open a stream
#     ch16 0xAF  <a> <b>         two bytes belonging to whichever stream is open
#     ch16 CC 56 127             s_StreamEnd — close it
#
# For `*_Poke` streams each pair is (id, value). For text streams the pair is
# two ASCII characters, zero-padded to an even length.
#
# Everything here is pure parsing over a list of messages, so it can be tested
# against a captured dump with no hardware present.
################################################################################

from dataclasses import dataclass, field

import mido

from . import matrix_names
from .haken import (
    CC,
    CELL_MUTE_BIT,
    CH_CONFIG,
    CH_CONTROL,
    HARDWARE,
    Mat,
    Stream,
    macro_address,
)

# ── The macro fraction prefix ─────────────────────────────────────────────────
# Every macro the Osmose reports arrives as a PAIR: a prefix CC carrying the low
# seven bits, immediately followed by the macro's own CC carrying the high seven
# — `value14 = (msb << 7) | lsb`, 16384 steps rather than 128. HakenMidi.h:
# "cc86 and cc97 values not applied until subsequent macro cc arrives", and
# "if there is no preceding cc86 ccFracIM48 (low 7') then low 7' are zero".
#
# It is not optional in practice: in the committed capture CC 86 appears exactly
# 48 times and CC 97 exactly 42, each immediately before one of the CC numbers
# below, with no strays. 48 is macros i..vi + m7..m48; 42 is m49..m90.
MACRO_PREFIX_CCS = frozenset({int(CC.FRAC_I_M48), int(CC.FRAC_M49_M90)})

# ── ...and which macro the pair names ─────────────────────────────────────────
# (prefix CC, MSB CC) -> macro number 1..90. THE PAIR IS THE ADDRESS: the two
# banks share MSB numbers — CC 40 is m7 behind prefix 86 and m49 behind prefix
# 97 — so neither half says which macro on its own, and `ch1_cc`, keyed by CC
# number alone, cannot hold both. It holds whichever came last, and in the
# committed "the analog" capture that loses a real value: m46 sits at MSB 90
# where every other extended macro is at rest, m88 shares its CC 117, and
# `ch1_cc[117]` reads 64.
#
# BUILT FROM `haken.macro_address` rather than restated. The four bank
# boundaries (m7 -> 40, m31 -> 102, m49 -> 40, m73 -> 102) are the easiest thing
# in this protocol to get wrong, and one wrong entry here mislabels a macro
# rather than failing, so there is exactly one statement of them and this is not
# it. `macro_address` refuses n < 7 — it resolves the EXTENDED macros only — so
# macros i..vi are added separately: they are plain CC 12..17, prefixed by
# ccFracIM48 like the rest of the lower bank.
MACRO_NUMBER: dict[tuple[int, int], int] = {
    **{(int(CC.FRAC_I_M48), int(CC.I) + n - 1): n for n in range(1, 7)},
    **{(macro_address(n).lsb_cc, macro_address(n).msb_cc): n for n in range(7, 91)},
}

# Every channel-1 CC that can carry a macro MSB — the MSB half of the table
# above, so the two cannot drift. 48 numbers: 12..17, 40..63 and 102..119, each
# of the last two reachable from either prefix.
MACRO_MSB_CCS = frozenset(msb for _, msb in MACRO_NUMBER)


@dataclass(frozen=True)
class Cell:
    """One patch point of the EaganMatrix: what sits where a row meets a column.

    `value` is `ccMatVal` with the mute bit already taken off — 0 for no
    connection, 1..44 for formulas A..V', 45..48 for W/X/Y/Z squared, 49 for a
    fractional constant whose digits are in `dec_hi`/`dec_lo`, 50..58 for the
    constants 1..9, 59 and 60 for the row squared and cubed.

    The two decimal fields hold what the wire said rather than the number they
    mean, so a cell survives a round trip through JSON exactly.
    """

    value: int
    muted: bool = False
    dec_hi: int = 0      # ccMatDecHi — tenths and hundredths
    dec_lo: int = 0      # ccMatDecLo — the .00xx digits

    @property
    def decimal(self) -> float:
        """The fractional constant, when `value` is `CellValue.DECIMAL`."""
        return self.dec_hi / 100 + self.dec_lo / 10000


@dataclass
class Dump:
    """What a decode run understood."""

    preset_name: str = ""
    control_text: str = ""
    matrix: dict[int, int] = field(default_factory=dict)     # s_Mat_Poke id -> value
    # The formula the dump LAST described — one refresh carries one — kept for
    # the common case, where there is exactly one and every existing reader
    # wants it without having to know a selector. It is `formulas[selector]`
    # whenever the device said which; see `formulas` and `decode`.
    formula: dict[int, int] = field(default_factory=dict)    # s_Form_Poke id -> value
    # ccFormSel -> that formula's s_Form_Poke ids. THE CURSOR IS THE ADDRESS,
    # the same shape `cells` has: `ccFormSel` (CC 34) arrives on channel 16 in
    # the message immediately before `ccStream 19` opens, so a dump SAYS which
    # of the forty-four formulas it is describing and a reader does not have to
    # remember what was asked for. Empty when the device never said — which is
    # every capture taken before 2026-07-31, since asking without ccFormSel
    # returns no stream 19 at all. See docs/EAGANMATRIX_FORMULAS.md.
    formulas: dict[int, dict[int, int]] = field(default_factory=dict)
    cells: dict[tuple[int, int], Cell] = field(default_factory=dict)  # (row, col) -> Cell
    ch1_cc: dict[int, int] = field(default_factory=dict)     # global controls
    ch16_cc: dict[int, int] = field(default_factory=dict)
    # Macro number 1..90 -> the 14-bit value, `(msb << 7) | lsb`.
    #
    # THE ONLY PLACE ALL NINETY SURVIVE. `ch1_cc` is keyed by CC number and the
    # two extended banks share theirs, so forty-two of the ninety are overwritten
    # there before anything reads them — for the whole life of this project, and
    # silently, because the survivor is a real macro holding a real value.
    # `macro_lsb` keys the pair but carries only the low seven bits. This is the
    # pairing done once, at the one place that has both halves and the prefix
    # that says which bank they belong to.
    #
    # A macro arriving with NO prefix in front of it is not here: without one,
    # CC 41 is m8 or m50 depending on a message sent minutes ago, and a guess
    # would be indistinguishable from a reading. `ch1_cc` is that macro's only
    # account, at seven bits — which is what it is worth.
    macros: dict[int, int] = field(default_factory=dict)
    # (prefix_cc, msb_cc) -> the low seven bits of that macro. Keyed by the PAIR
    # because the two banks share MSB CC numbers: (86, 40) is m7 and (97, 40) is
    # m49, and `ch1_cc[40]` holds whichever of them came last. See `decode`.
    #
    # CARRIED THROUGH A SNAPSHOT as "86,12" -> value, with the same treatment
    # `cells` gets, since JSON has neither integer keys nor tuple ones — see
    # `core/state.py`. The ~592 snapshots cached before this field existed come
    # back empty and cannot grow fractions retrospectively, because a snapshot
    # holds the DECODED dump and the prefixes were dropped at decode time; they
    # refill as presets are recalled.
    macro_lsb: dict[tuple[int, int], int] = field(default_factory=dict)
    # DSP processing usage, dsp# -> load in the vendor's 4% units (0..25).
    # `cc_txUsg_rxDis` (ch16 cc114) arrives as a TRIO — one message per DSP,
    # `32*dsp# + units` — in the preamble of every recall answer, and `ch16_cc`
    # is keyed by CC number, so without this field dsp1 and dsp2 are simply
    # gone and the survivor reads as a plausible single value: the patch-point
    # collapse for the third time. A FIELD and not a property, because a
    # property over `ch16_cc` could only ever answer for the last DSP — which
    # also means no cached snapshot can answer retrospectively, unlike the
    # identity CCs.
    #
    # NOT CARRIED THROUGH A SNAPSHOT, deliberately: a snapshot means "this
    # preset as it LOADS" and the load is a measurement of a moment, so seeding
    # it back would put a stale reading on the panel dressed as a fresh one.
    # Empty means THIS BURST DID NOT SAY — true of every front-panel change
    # and every idle-poll answer, measured — and never "the load is zero".
    dsp_usage: dict[int, int] = field(default_factory=dict)
    streams_seen: set[int] = field(default_factory=set)
    complete: bool = False       # the terminating ch16 Program Change arrived
    message_count: int = 0
    # How many terminators this decode saw. `complete` says whether there was
    # ONE; this says whether there were TWO, which is a different fault and the
    # only thing that can tell them apart. A configuration dump ends with a
    # single channel-16 program change, so a capture with two is an announcement
    # and a config that landed in the same collection — the bank-34 fault, whose
    # rows are otherwise indistinguishable from healthy ones (right name, sound
    # values, ~1,478 messages). It travels into `RawCapture.bursts`, which is
    # what stops a doubled capture displacing a clean one.
    terminators: int = 0
    # ── ...AND THE BYTES THE REST OF THIS WAS MADE FROM ──────────────────
    # Everything above is a READING. The decoder has been wrong three times so
    # far and each time the data already gathered was out of reach: the ~592
    # dumps cached before the patch points were understood hold no cells and
    # cannot grow them, `ch1_cc` destroyed forty-two of every preset's ninety
    # macro MSBs, and stream 19 is in no snapshot at all. This is the reading
    # MATTER, so the next correction is a re-decode rather than a twenty-minute
    # audible walk of the instrument.
    #
    # BYTES, NOT MESSAGES, AND THAT IS THE WHOLE OF THE MEMORY ARGUMENT.
    # Measured on the committed 943-message capture: the decoded Dump is 34,244
    # bytes deep, the wire bytes add 2,784 (+8%), and the same dump's
    # `mido.Message` objects would add 234,171 (+684%) — nearly eight times the
    # Dump itself, in an object the engine holds as `_last_dump` and hands to a
    # deferred patch build. A blob is also what the store wants: it may not
    # import mido (`tests/test_layering.py`), so a capture is opaque there
    # and `mido.parse_all` is the one line that turns it back, in the layer
    # allowed to say it.
    #
    # SET BY THE COLLECTOR, WHICH IS THE ONLY THING THAT HAS THEM. `decode()`
    # leaves it empty: it is a pure parse over a list of messages, its input is
    # frequently a re-parse of these very bytes (`capture_raw.py redecode`), and
    # joining them there would spend ~0.35 ms on the Pi's frame budget in the
    # one frame a dump lands — where the collector's `feed` pays 0.40 us per
    # message, spread across the burst, for the same total work.
    #
    # NOT CARRIED THROUGH A SNAPSHOT. `snapshot_from_dump` names its fields and
    # deliberately omits this one: the snapshot is JSON in a column beside the
    # capture, and a base64 copy of the same bytes would double what the archive
    # costs to say nothing new. A Dump rebuilt by `dump_from_snapshot` therefore
    # has none, which is correct — it was made from a reading, not from bytes.
    raw: bytes = b""

    # ── Convenience ──────────────────────────────────────────────────────

    @property
    def macro_names(self) -> list[str]:
        """The six macro labels, if the preset supplied them.

        They ride in `s_ConText`, which the header calls "Ascii Preset Control
        Text". Separator conventions vary between presets, so this is
        best-effort: callers must cope with fewer than six, or none.
        """
        return split_control_text(self.control_text)

    # ── WHO SAID IT ──────────────────────────────────────────────────────
    # THESE ARE PROPERTIES AND NOT FIELDS, ON PURPOSE. The three CCs already
    # land in `ch16_cc` — they are ordinary channel-16 control changes and
    # `decode` files every one it does not have a cursor for — and `ch16_cc` is
    # already carried through a snapshot. So reading them here rather than
    # storing a fourth copy means every dump this project has EVER cached can
    # answer the question, retrospectively, with no re-decode and no migration.
    # That is the opposite of the patch points and the macro fractions, both of
    # which were decoded too late to grow into the ~592 snapshots taken before
    # they were understood.
    #
    # THE DEVICE ANSWERS NO DISCOVERY REQUEST — see `haken.CC.VERS_HI` — so a
    # dump is the ONLY place this exists. A dump that carries no identity is
    # therefore normal rather than broken: the ~20-message announcement burst
    # has none, and `None` says so instead of a plausible zero.

    @property
    def firmware(self) -> int | None:
        """The DSP firmware as the device states it: `hi << 7 | lo`.

        Raw hundredths — 1052 is version 10.52. Both halves are required; one
        alone is not half an answer, it is a wrong one.
        """
        hi = self.ch16_cc.get(int(CC.VERS_HI))
        lo = self.ch16_cc.get(int(CC.VERS_LO))
        if hi is None or lo is None:
            return None
        return (hi << 7) | lo

    @property
    def firmware_text(self) -> str:
        """`"10.52"`, or `""` when this dump did not say."""
        raw = self.firmware
        if raw is None:
            return ""
        return f"{raw // 100}.{raw % 100:02d}"

    @property
    def hardware(self) -> int | None:
        """The `hardw` field of ccCVCHigh — 6 is an Osmose. See `haken.HARDWARE`.

        The low two bits are the top of the CVC serial and are not part of it,
        which is the whole reason this is decoded rather than read off cc104
        directly: 24 is hardware 6, not hardware 24.
        """
        raw = self.ch16_cc.get(int(CC.CVC_HIGH))
        return None if raw is None else raw >> 2

    @property
    def hardware_name(self) -> str:
        """`"Osmose"`, `"hardw 12"` for one the header does not enumerate, or
        `""` when this dump did not say."""
        code = self.hardware
        if code is None:
            return ""
        return HARDWARE.get(code, f"hardw {code}")

    @property
    def identity(self) -> str:
        """One phrase for a log line: `"firmware 10.52, Osmose"`.

        Empty when the dump said nothing, so a caller can test it as a string
        and never has to build the phrase itself — which is what stops the
        wording drifting between the banner, the sync line and the canary.
        """
        parts = []
        if self.firmware_text:
            parts.append(f"firmware {self.firmware_text}")
        if self.hardware_name:
            parts.append(self.hardware_name)
        return ", ".join(parts)

    @property
    def processing_load(self) -> float | None:
        """The busiest DSP's load as a fraction of full, or None when unstated.

        MAX AND NOT MEAN, because headroom is what a load figure is for: the
        engine runs out when its busiest DSP does, whatever the other two are
        holding. The per-DSP readings stay in `dsp_usage` — this was a
        convenience for the header's single-bar display, removed 2026-08-06;
        the property stays as documented protocol surface even with no
        current UI reader. Clamped at 1.0 because the encoding's load field
        is documented 0..25 and a stray 26..31 would otherwise read as more
        than everything.
        """
        if not self.dsp_usage:
            return None
        return min(1.0, max(self.dsp_usage.values()) / 25)

    def cc(self, number: int, default: int | None = None) -> int | None:
        return self.ch1_cc.get(int(number), default)

    def mat(self, poke_id: int, default: int | None = None) -> int | None:
        return self.matrix.get(int(poke_id), default)


def split_control_text(text: str) -> list[str]:
    """Best-effort split of the preset control text into macro labels."""
    if not text:
        return []
    cleaned = text.replace("\x00", "\n")
    for separator in ("\n", "\r", "\t", "|", ","):
        if separator in cleaned:
            parts = [p.strip() for p in cleaned.split(separator)]
            parts = [p for p in parts if p]
            if len(parts) > 1:
                return parts
    stripped = cleaned.strip()
    return [stripped] if stripped else []


# Which component of a formula each of the three macro ids drives. The names are
# the header's own — idXMacr, idYMacr, idZMacr.
FORMULA_MACRO_AXES = ("X", "Y", "Z")


def formula_macros(block: dict[int, int]) -> dict[str, int]:
    """Which macro drives each of ONE formula's X, Y and Z components.

    Takes a single formula — `dump.formula`, or one entry of `dump.formulas` —
    and returns e.g. `{"X": 0, "Y": 1, "Z": 1}`: 0 is no macro, 1..6 are i..vi,
    7..90 are m7..m90. `matrix_names.macro_label` turns one into its name; the
    numbers are returned rather than the words because naming is a reading and
    this file is a codec.

    NOTHING ELSE IN THE PROTOCOL STATES WHICH MACROS A PRESET USES. The control
    text labels i..vi and stops, and every one of m7..m90 sits at `zero14` in
    most captures, so a value cannot tell "wired and at rest" from "never used".

    `idSWMacr` (67) and `idBlMacForm` (68) name a macro too and are deliberately
    not here: the header gives their range as "0..95" where these three are
    "0 none, or 1..96", so their base is a different one and which way is
    unproven. See §5 of docs/EAGANMATRIX_FORMULAS.md.
    """
    return {axis: block[poke_id]
            for axis, poke_id in zip(FORMULA_MACRO_AXES,
                                     matrix_names.FORMULA_XYZ_MACRO_IDS)
            if poke_id in block}


#: The ids `formula_config` decodes beyond the macro assignments, keyed by the
#: descriptive name `patch_points.formula_readout` builds its own field names
#: from — so the id lookup and the name lookup can never drift apart. Every id
#: is the header's own (HakenMidi.h:1014-1198): `idFormOp` (38, "formula's
#: operator"), `idBlend` (39, "blend control for primary/secondary formula
#: values"), `idSgW` (40, "W shape generator selection, must precede
#: idHeightW"), `idHeightW` (42, "height for W"), `idNegW` (13, "true for
#: -idHeightW; no effect until idHeightW received" — the sign, decoded
#: 2026-08-06, see below), `idMultW`/`idMultX`/`idMultY`/`idMultZ`
#: (41/1/2/3, "multiplier for W/X/Y/Z (order-of-magnitude:
#: m0p001..m1000p0)"), `idShapeW` (50, "accessory for idSgW: select delay
#: tap# or sg shape" — decoded 2026-08-06, context-dependent, see below),
#: `idScaleW` (66, no header note beyond its own value names) and `idSWMacr`
#: (67, "accessory for idScaleW: macro select (0..95)" — decoded 2026-08-06,
#: see below), `idBlMacForm` (68, "accessory for idBlend: macro 0..95 or
#: formula 0..44" — the MACRO half decoded 2026-08-06, the FORMULA half
#: (idBlend == psForm) still not, see below).
#:
#: THREE IDS RESOLVED 2026-08-06 —
#: docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md Part A —
#: cross-referenced against the 529-preset archive corpus (weak: the
#: archive's OWN formula-id mapping proved unreliable, see the amendment
#: below) and against live reads off the real instrument (strong):
#:
#:   idNegW (13)         a plain flag, exactly as the header states. Decoded
#:                       as `w_negative`, the raw 0/1 — `patch_points.
#:                       formula_readout` is where it joins `idHeightW`'s own
#:                       magnitude into one signed reading.
#:   idShapeW (50)       overloaded by idSgW (40), and the header's own
#:                       enumerators DO collide past value 3 (`wLastTap` and
#:                       `wPulseEnd` both 3) — which is why
#:                       `matrix_names.py`'s generator still refuses this
#:                       id's vocabulary outright, and why the naming lives
#:                       here rather than there. Decoded as
#:                       `w_shape_accessory`, the RAW value, context-resolved
#:                       by `patch_points.formula_readout` reading `idSgW`
#:                       (already decoded as `w_shape`) from the SAME block:
#:                       idSgW == wDelay (12) means a delay tap# (0..3,
#:                       `wLastTap` is the header's own BOUND on it, not a
#:                       name — the same "hMax"/"interpDef" discipline
#:                       `idHBegX`/`idInterp` already get); idSgW in
#:                       wSg1..wSg5b (2..11) means an sg shape, named 0..12
#:                       from the header's own dense, uncollided block
#:                       (HakenMidi.h:1039-1052) plus four more anchors the
#:                       header states explicitly (13/34/35/56 —
#:                       "sample&hold formula A"/"...V"/"...A'"/"...V'",
#:                       HakenMidi.h:1054-1057); every value in between two
#:                       anchors is never individually named in the header
#:                       and stays a digit — `idAncVal`'s own "header,
#:                       partial" discipline, not a computed letter.
#:                       Anything else (wSgConstant/wSgGated/wRMS) reads
#:                       empty: the header brackets the first two
#:                       "(idShapeW not used)" and states no use for the
#:                       third.
#:   idSWMacr (67)       MEASURED LIVE 2026-08-06 against firmware 10.52,
#:                       real hardware, preset "etalophone": `ccMacrUses`
#:                       (CC 36, `s_MacrUses` on stream 18, previously
#:                       untried — docs/EAGANMATRIX_FORMULAS.md §7's own
#:                       "the one to run first") answered, and for every
#:                       macro number queried (0..8, 90) the formula(s) it
#:                       named were EXACTLY the formulas whose OWN
#:                       `idSWMacr`/`idBlMacForm` held that same raw number
#:                       — zero offset, eight independent matches, zero
#:                       exceptions. Querying macro **0** returned REAL
#:                       formulas that were genuinely macro-scaled
#:                       (`idScaleW == wMacro`), which `idXMacr`'s own
#:                       convention (0 = no macro) cannot be — so this
#:                       shared space is ZERO-BASED, not `idXMacr`'s: raw N
#:                       here names the SAME macro `idXMacr`'s raw (N+1)
#:                       does. `matrix_names.macro_label(n + 1)` is the
#:                       whole of the decode; docs/EAGANMATRIX_FORMULAS.md §9
#:                       has the full account, including why this settles
#:                       what was flagged as needing a human at the Haken
#:                       Editor's own GUI (§7 experiment 4) — a different,
#:                       autonomous experiment settled it instead.
#:   idBlMacForm (68)    the SAME measurement, the SAME session, ONE of its
#:                       two meanings: when `idBlend == psMacro`, formula 15
#:                       (raw `idBlMacForm` 3) was independently among
#:                       `ccMacrUses(3)`'s answer, alongside two formulas
#:                       whose `idSWMacr` was also 3 — so the macro half
#:                       shares `idSWMacr`'s own zero-based space, decoded
#:                       identically. The OTHER meaning — a formula 0..44
#:                       reference, when `idBlend == psForm` — was NEVER
#:                       exercised in this session (no formula in the swept
#:                       range used it) and stays UNDECODED: it is a
#:                       genuinely separate question (which zero-point a
#:                       FORMULA address counts from) that this measurement
#:                       says nothing about.
#:
#: AN ARCHIVE-CORPUS CROSS-REFERENCE WAS TRIED FIRST AND DISCARDED AS
#: UNRELIABLE, RECORDED HERE SO IT IS NOT RE-ATTEMPTED ON THE SAME
#: ASSUMPTION. `scripts/archive.py` treats every ch15 CC after a
#: formula selector as the WIRE's own `s_Form_Poke` id, 1:1, unpacked no
#: further — but decoding all 529 archives that way put `idBlend` (which the
#: wire and `FORMULA_VALUES[39]` both bound to 0..8) at values up to 30,
#: hundreds of times. Wherever `idShapeW`/`idSgW` landed looked plausible by
#: eye, which is exactly the trap: a wrong id table looks confidently right
#: until it is checked against something independent, and here the
#: independent check (`idBlend`'s own known range) failed it. The archive
#: module's own docstring already called this mapping "unverifiable against
#: this project's captures" — this is the first attempt to verify it, and it
#: did not hold up. Fixing the archive translator is a separate piece of
#: work, out of scope here; the corpus was not used as evidence for any of
#: the three ids above, only the live reads were.
#:
#: WHAT IS STILL DELIBERATELY NOT HERE, and why each is left out:
#:   idBlMacForm's FORMULA half     see above — `idBlend == psForm` untested.
#:   idVBeg*/idVEnd*/
#:   idHBeg*/idHEnd*/
#:   idTrans*/idInit*/
#:   idZeroX/idQuantX     the X/Y/Z range-mapping and transfer-function detail
#:                       ("Continuous x 1 x 1" in the Haken Editor's own
#:                       formula face) — each axis has its own
#:                       transfer-function vocabulary, its own vertical and
#:                       horizontal span, and `idInitX`/`Y`/`Z` share values
#:                       that mean different things on different axes
#:                       (matrix_names.py's own VOCAB_SUPPRESS note). A
#:                       materially bigger decode than this pass, deliberately
#:                       deferred — see TODO.md.
FORMULA_CONFIG_IDS: dict[str, int] = {
    "operator": 38,            # idFormOp
    "blend": 39,                # idBlend
    "w_shape": 40,              # idSgW
    "w_shape_accessory": 50,    # idShapeW — context-dependent, see above
    "w_height": 42,             # idHeightW
    "w_negative": 13,           # idNegW — idHeightW's own sign
    "w_multiplier": 41,         # idMultW
    "x_multiplier": 1,          # idMultX
    "y_multiplier": 2,          # idMultY
    "z_multiplier": 3,          # idMultZ
    "w_scale": 66,              # idScaleW — gates idSWMacr's meaning
    "w_scale_macro": 67,        # idSWMacr — zero-based, see above
    "blend_macro": 68,          # idBlMacForm — zero-based, macro half only
}


def formula_config(block: dict[int, int]) -> dict[str, int]:
    """The operator, the blend state, W's own drive chain (now with its
    sign and its own tap#/sg-shape accessory) and each axis's multiplier,
    plus W's macro scale and the blend's own macro — the raw numbers, keyed
    by `FORMULA_CONFIG_IDS`'s own names.

    Takes a single formula, exactly as `formula_macros` does. Same
    discipline, too: an id the block did not carry is ABSENT rather than
    defaulted to 0, because 0 is itself a meaningful value for several of
    these (`fAdd`, `wSgConstant`, `m0p001` are all 0) and a silence must not
    read as a choice. Naming the numbers — including `idShapeW`'s
    context-dependent vocabulary and `idSWMacr`/`idBlMacForm`'s zero-based
    macro numbering, both `FORMULA_CONFIG_IDS`'s own comment covers in
    full — is `patch_points.formula_readout`'s job, not this one; this file
    is a codec.
    """
    return {key: block[poke_id] for key, poke_id in FORMULA_CONFIG_IDS.items()
            if poke_id in block}


def decode(messages: list[mido.Message]) -> Dump:
    """Interpret a captured burst of Osmose traffic.

    WHAT IT ACCEPTS: every branch below tests `message.type` before it reads a
    field, so a system message — a sysex, a clock, an active sense — matches
    nothing and changes no state. That was unreachable until 2026-08-03, when
    the ports stopped filtering; it is reachable now, because a capture
    written out of a ring dump (`scripts/ring.py json`) carries
    whatever was on the wire rather than whatever a `Collector` was willing to
    keep. `Collector` itself refuses system messages before they ever reach a
    `Dump`, so a burst captured live cannot contain one.

    IT DOES COUNT THEM. `message_count` is *how many messages this reading was
    made from*, and a decoder that quietly disagreed with the length of the
    list it was handed would make the provenance line a different claim from
    the capture. What a stream carries is guarded per facet, as always.
    """
    dump = Dump()
    stream: int | None = None
    text: list[int] = []
    # The patch-point cursor. A cell is committed by ccMatVal, addressed by
    # whichever ccRow and ccCol came before it — so these persist across
    # messages exactly as `stream` does, and a run of cells down one column
    # sends ccCol once.
    row: int | None = None
    col: int | None = None
    dec_hi = dec_lo = 0
    # The macro fraction register: (prefix_cc, low seven bits) waiting for the
    # macro CC it belongs to. A cursor of the same shape as row/col, and
    # CONSUMED by the next channel-1 CC rather than left standing.
    prefix: tuple[int, int] | None = None
    # The formula cursor. ccFormSel names the formula that the NEXT stream 19
    # describes, and it persists between messages exactly as row/col do — the
    # header calls it an editor selection the device holds. `form_owner` is
    # which selector the accumulating `dump.formula` currently belongs to, so a
    # second formula in one collection starts a fresh one instead of merging
    # into the first with nothing anywhere saying so.
    form_sel: int | None = None
    form_owner: int | None = None
    form_seen = False

    def close_text() -> None:
        nonlocal text
        if stream is None or not text:
            text = []
            return
        # Trailing zeros are padding to an even byte count, not content.
        value = bytes(text).rstrip(b"\x00").decode("ascii", errors="replace")
        if stream == int(Stream.NAME):
            dump.preset_name = value
        elif stream == int(Stream.CON_TEXT):
            dump.control_text = value
        text = []

    for message in messages:
        dump.message_count += 1

        if message.type == "control_change":
            if message.channel == CH_CONFIG:
                control, value = message.control, message.value
                if control == int(CC.STREAM):
                    close_text()
                    stream = value
                    if stream != int(Stream.STREAM_END):
                        dump.streams_seen.add(stream)
                    else:
                        stream = None
                elif control == int(CC.ROW):
                    row = value
                elif control == int(CC.COL):
                    col = value
                elif control == int(CC.MAT_DEC_HI):
                    dec_hi = value
                elif control == int(CC.MAT_DEC_LO):
                    dec_lo = value
                elif control == int(CC.MAT_VAL):
                    # This is the message that means a patch point. Everything
                    # before it was only addressing.
                    if row is not None and col is not None:
                        dump.cells[(row, col)] = Cell(
                            value=value & ~CELL_MUTE_BIT,
                            muted=bool(value & CELL_MUTE_BIT),
                            dec_hi=dec_hi, dec_lo=dec_lo)
                    # The digits belong to the cell that just closed. Left
                    # standing, they would attach to the next constant that
                    # happened not to send its own.
                    dec_hi = dec_lo = 0
                elif control == int(CC.TX_USAGE):
                    # `cc_txUsg_rxDis`: `32*dsp# + 4%units`. A TRIO — one
                    # message per DSP — so `ch16_cc[114]` alone would keep the
                    # last DSP and lose the other two, the ccMatVal collapse
                    # again. It still lands in `ch16_cc` below like every other
                    # channel-16 CC (the v1 parity fixture reads that view);
                    # this is the account that keeps all three.
                    dump.dsp_usage[value >> 5] = value & 0x1F
                    dump.ch16_cc[control] = value
                elif control == int(CC.FORM_SEL):
                    # A CURSOR, and the third of them in this decoder. It also
                    # goes on landing in `ch16_cc` — unlike ccRow and ccCol,
                    # which repeat once per patch point and would be pure noise
                    # there. It appears once, `ch16_cc["34"]` is how every
                    # snapshot cached since the discovery attributes its
                    # formula, and v1's decoder keeps it (the collector parity
                    # test compares the two). `formulas` is the authority;
                    # this is a last-wins view of the same fact.
                    form_sel = value
                    dump.ch16_cc[control] = value
                else:
                    dump.ch16_cc[control] = value
            elif message.channel == CH_CONTROL:
                control, value = message.control, message.value
                if control in MACRO_PREFIX_CCS:
                    # THE PREFIX NEVER LANDS IN `ch1_cc`. All 48 of a dump's
                    # cc86 messages would collapse onto one key and the last
                    # macro's fraction would win — the identical fault to the
                    # patch points on `ccMatVal`, sitting in the other half of
                    # this decoder. It would also read as a phantom parameter:
                    # cc86 is nothing anybody can set.
                    prefix = (control, value)
                    continue
                if prefix is not None:
                    if control in MACRO_MSB_CCS:
                        # KEYED BY THE PAIR, not by the CC. `ch1_cc[40]` is m7
                        # overwritten by m49; this distinguishes them, and gets
                        # that for free from the thing that already had to be
                        # remembered. `ch1_cc` itself is left exactly as it was
                        # — other code reads it, and this is not the place.
                        dump.macro_lsb[(prefix[0], control)] = prefix[1]
                        # ...and the pair is also the macro's ADDRESS, so both
                        # halves and the number are settled here, once. The
                        # lookup misses only for (97, 12..17): ccFracM49M90 is
                        # the upper bank's prefix and macros i..vi have no
                        # representation in it, so a number would be invented.
                        number = MACRO_NUMBER.get((prefix[0], control))
                        if number is not None:
                            dump.macros[number] = (value << 7) | prefix[1]
                    # CONSUME-ONCE, NOT STICKY. Whether the DEVICE latches its
                    # prefix is unproven — probe_macro_lsb.py's T3 is the
                    # question — and consuming it means a stray prefix cannot
                    # bleed into a later macro whichever way that falls. Any
                    # channel-1 CC consumes it, not only a macro one, which is
                    # what makes "immediately followed by" mean what it says.
                    prefix = None
                dump.ch1_cc[control] = value

        elif message.type == "polytouch" and message.channel == CH_CONFIG:
            # sData: two 7-bit bytes, meaning determined by the open stream.
            if stream == int(Stream.MAT_POKE):
                dump.matrix[message.note] = message.value
            elif stream == int(Stream.FORM_POKE):
                # STREAM 19 DESCRIBES ONE FORMULA, not the preset — the one
                # `ccFormSel` selected, out of forty-four. Every formula pokes
                # the same seventy-nine ids, so two of them accumulating into
                # one dict keep the last value of each and read as one coherent
                # formula, with nothing anywhere saying a first existed.
                if not form_seen or form_owner != form_sel:
                    dump.formula = {}
                    form_owner, form_seen = form_sel, True
                dump.formula[message.note] = message.value
                if form_sel is not None:
                    dump.formulas.setdefault(form_sel, {})[message.note] = message.value
            elif stream in (int(Stream.NAME), int(Stream.CON_TEXT)):
                text.extend((message.note, message.value))
            # Other streams (graphs, kinetics) are not needed here.

        elif message.type == "program_change" and message.channel == CH_CONFIG:
            # The header terminates a dump with a ch16 program change.
            close_text()
            dump.complete = True
            # COUNTED, NOT JUST NOTED. A second one means two bursts landed in
            # one capture, and nothing else about such a capture looks wrong.
            # See `Dump.terminators`.
            dump.terminators += 1

    close_text()
    return dump


# Which matrix ids we actually care about, for readable diagnostics.
INTERESTING_MAT = {
    int(Mat.RECIRC_DISAB): "RecircDisab",
    int(Mat.COMP_OPT): "CompOpt",
    int(Mat.POLY): "Poly",
    int(Mat.BEND_RANGE): "BendRange",
    int(Mat.PEDAL_1): "Pedal1",
    int(Mat.PEDAL_2): "Pedal2",
    int(Mat.PRES_SURF): "PresSurf",
    int(Mat.PRES_PED): "PresPed",
    int(Mat.PRES_ENC): "PresEnc",
    int(Mat.CONFIG_TO_MIDI): "ConfigToMidi",
    int(Mat.RECI_TYPE): "ReciType",
}


def summarise(dump: Dump) -> str:
    lines = [
        f"messages       : {dump.message_count}",
        f"complete       : {dump.complete}",
        f"device         : {dump.identity or 'not stated in this burst'}",
        f"streams seen   : {sorted(dump.streams_seen)}",
        f"preset name    : {dump.preset_name!r}",
        f"control text   : {dump.control_text!r}",
        f"macro names    : {dump.macro_names}",
        f"ch1 CCs        : {len(dump.ch1_cc)}",
        f"matrix entries : {len(dump.matrix)}",
        f"macros         : {len(dump.macros)} of 90",
        (f"formulas       : {sorted(dump.formulas) or 'none attributed'}"
         f" ({len(dump.formula)} ids)"),
    ]
    if dump.ch1_cc:
        known = {12: "macro1", 13: "macro2", 14: "macro3", 15: "macro4",
                 16: "macro5", 17: "macro6", 18: "postgain", 20: "fx1", 21: "fx2",
                 22: "fx3", 23: "fx4", 24: "fxmix", 26: "pregain", 83: "eqtilt",
                 84: "eqfreq", 85: "eqmix", 90: "thr/drv", 91: "attack",
                 92: "rat/mkp", 93: "compmix", 95: "fx5", 96: "fx6"}
        lines.append("  ch1 of interest:")
        for number in sorted(dump.ch1_cc):
            if number in known:
                lines.append(f"    CC {number:<3} {known[number]:<9} = {dump.ch1_cc[number]}")
    if dump.matrix:
        lines.append("  matrix of interest:")
        for poke_id in sorted(dump.matrix):
            if poke_id in INTERESTING_MAT:
                lines.append(f"    id {poke_id:<3} {INTERESTING_MAT[poke_id]:<13}"
                             f" = {dump.matrix[poke_id]}")
    return "\n".join(lines)
