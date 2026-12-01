################################################################################
# state.py — turn a config dump into UI state.
#
# The surface used to open showing its own defaults, which were almost never
# what the Osmose actually held. Every control was a lie until you touched it,
# and touching it sent a value the device did not have. Asking the device on
# connect fixes that.
#
# It also supplies the macro labels. Those are per-preset, defined by whoever
# designed the sound, and are not derivable from anything local — they arrive
# in the `s_ConText` stream looking like:
#
#     i=cutoff_cutoff ii=resonance_filterReso iii=detune_detune
#     iv=filterEnv_envAmt g1=filterTime_envTime g2=drive_drive
#     C=CL_BA_AN_NO_BG_WA_PO_DV_OS_WB
#     A=S.Gulluni
#
# i/ii/iii/iv/g1/g2 are macros 1-6 — the same naming HakenMidi.h uses for
# ccI..ccVI, where 5 and 6 are "Gen1"/"Gen2". C= is category tags and A= the
# author, neither of which the surface needs.
################################################################################

import re
from dataclasses import dataclass

from ..params.loader import ParamMap
from ..wire import haken_header
from ..wire.dump import Cell, Dump
from ..wire.haken import Mat
from . import matrix_view

# "i=cutoff_cutoff" — the key, then a display name, then an internal name.
#
# The keys are Roman numerals, so the alternation must list longer ones first:
# a pattern like `i{1,4}` only matches runs of `i` and silently drops `iv`, and
# `v` before `vi` would leave a stray `i=`.
_ASSIGNMENT = re.compile(r"\b(vi|iv|iii|ii|i|v|g1|g2)=([^\s=]+)")

# Macros 1-6, in the order the CCs run (12..17). Five and six have TWO
# spellings in the wild and presets use either — HakenMidi.h names them both
# ccV/ccVI and "Gen1"/"Gen2":
#     fat model d:  ... g1=filterTime_envTime g2=drive_drive
#     flip tube:    ... v=delayFB vi=body_body
# Knowing only the `g` form is why exactly macros 5 and 6 came up unnamed.
_MACRO_KEYS = [("i",), ("ii",), ("iii",), ("iv",), ("v", "g1"), ("vi", "g2")]


def parse_macro_labels(control_text: str) -> dict[int, str]:
    """Map macro number (1-6) to its per-preset label.

    Values look like `cutoff_cutoff` or `resonance_filterReso` — a display name
    and an internal parameter name. The first is what the Osmose's own screen
    shows, so it is the one worth putting on a control.
    """
    if not control_text:
        return {}

    found: dict[str, str] = {}
    # Only the assignment line; later lines carry category tags and the author,
    # and C=/A= would otherwise be mistaken for assignments.
    for line in control_text.splitlines():
        if "=" not in line:
            continue
        for key, value in _ASSIGNMENT.findall(line):
            found.setdefault(key, value)

    labels: dict[int, str] = {}
    for index, keys in enumerate(_MACRO_KEYS, start=1):
        raw = next((found[k] for k in keys if k in found), None)
        if not raw:
            continue
        # Values are `display_internal`, but not always — "v=delayFB" has no
        # internal name at all. The first part is what the Osmose shows.
        display = raw.split("_")[0].strip()
        if display:
            labels[index] = display
    return labels


def unescape_credit(raw: str) -> str:
    """`C.Duquesne_E.Eagan` -> `C.Duquesne E.Eagan`. The wire encoding, undone.

    Multi-author credits arrive with underscores standing for spaces because
    the control text is space-separated and a space would end the field. That
    is wire encoding, not the name.

    A FUNCTION RATHER THAN TWO LINES INSIDE `parse_author`, because it is not
    only the parser that needs it. Fifteen rows in the tracked export hold the
    UNDERSCORED spelling — they were written before `parse_author` undid it —
    and `scripts/repair_from_archives.py` has to decide whether a stored
    credit differs from the vendor's by the encoding alone. Doing that with
    `parse_author("A=" + stored)` works and reads as a trick; the rule is one
    rule and belongs in one place.

    The split-and-rejoin rather than a plain `replace`: the library holds one
    credit with a stray space AND underscores ("C.Duquesne _E.Eagan_G.Bonneau"),
    and a replace would leave a doubled gap.
    """
    return " ".join(raw.replace("_", " ").split())


def parse_author(control_text: str) -> str:
    """The `A=` line of the preset control text, e.g. "S.Gulluni".

    "" when there is no `A=` line at all, which is a thing that really happens
    and is not always our fault: Haken's own `opeal.mid` carries
    `C=CL_FG.Bonneau\\nG.Bonneau` — the author's name run into the tag list and
    the `A=` gone — and the Osmose transmits it exactly that way, so the
    library's empty author for that preset is the vendor's text and not a
    decode fault. See `docs/HAKEN_ARCHIVE_CORPUS.md` §2.

    The raw form survives in patch["text"], which quotes the control text
    verbatim by design; nothing else reads the underscored spelling.
    """
    for line in control_text.splitlines():
        if line.startswith("A="):
            return unescape_credit(line[2:])
    return ""


def parse_tags(control_text: str) -> list[str]:
    """The `C=` line, e.g. "CL_BA_AN_NO_BG" -> ["CL", "BA", "AN", "BG", "NO"].

    These are Expressive E's category codes for the preset. What each pair
    means is not documented anywhere I can find, so they are shown verbatim
    rather than expanded into guesses.
    """
    for line in control_text.splitlines():
        if line.startswith("C="):
            return [t for t in line[2:].strip().split("_") if t]
    return []


# The pedal assignment value IS the CC number that pedal sends, so 12..17 mean
# macros i..vi. Read off the hardware: Pedal1 = 64 (sustain), Pedal2 = 14 on
# `flip tube`, which is macro 3 — "speed" in that preset.
_MACRO_CC_LOW, _MACRO_CC_HIGH = 12, 17


def macro_driven_by_pedal2(dump: Dump) -> int | None:
    """Which macro (1-6) the mod slider moves, or None.

    The Osmose's mod slider is not separately assignable: it is permanently
    linked to pedal input 2, which Expressive E document and the protocol
    reflects — there is one matrix id for both.
    """
    value = dump.mat(53)          # Mat.PEDAL_2
    if value is None or not _MACRO_CC_LOW <= value <= _MACRO_CC_HIGH:
        return None
    return value - _MACRO_CC_LOW + 1


@dataclass(frozen=True)
class Reading:
    """A value, AND the resolution the device stated it at.

    The two are ONE FACT and travelling separately is what breaks. Only the six
    macros can ever be 14-bit — CC 86 (`ccFracIM48`) carries the low seven bits
    immediately before the macro's own CC supplies the high seven — and a dump
    may or may not have carried that prefix. A snapshot cached before the
    fractions were decoded knows the top seven bits and nothing else; a
    truncated dump is the same case; the device's own front panel reports at
    seven bits whatever the parameter is declared as.

    Return the number alone and every caller has to guess which of those it
    got. Guess low and a finely-set macro ratchets to the nearest 1/128 every
    time the idle poll answers — while nobody is touching anything, with no
    gesture to correlate it with. Guess high and the panel invents precision
    the instrument never claimed. Neither raises; both present as "the macros
    drift", which is not a bug report anybody can act on.

    See docs/superpowers/specs/archive/2026-07-31-v2-value-resolution-design.md §3.
    """

    value: int
    bits: int = 7


def reconcile(param, incoming: Reading, held: Reading | None) -> Reading:
    """What a control should now hold, given a reading and what it held before.

    ─── THE CASE THIS EXISTS FOR IS A SEVEN-BIT READING OF A 14-BIT CONTROL ──

    It is the COMMON case, not an edge one. The device's front panel reports at
    seven bits whatever the parameter is declared as; a truncated dump carries
    no fractions; and every snapshot cached before the fractions were decoded
    knows the top seven bits and nothing else. The idle poll delivers one of
    these every ten seconds.

    Widen it by shifting and a finely-set macro **ratchets to the nearest
    1/128 every ten seconds while nobody is touching anything** — no gesture to
    correlate it with, presenting as "the macros drift", which is not a bug
    report anybody can act on. That is the exact failure `Reading` was built to
    make impossible, and this is the function that has to act on it.

    So: **if the top seven bits agree, the fraction we already hold is kept.**
    The device has confirmed everything it is able to say, and the low seven
    are OURS — we sent them and nothing has contradicted them. If the top seven
    DISAGREE the value has genuinely moved, and `<< 7` is the honest widening:
    the device told us seven bits and the low seven are unknown, with zero the
    only defensible filler. Every fraction in the reference capture is zero, so
    it is also the likeliest.

    A 14-bit reading always wins outright — it is the whole fact.
    """
    if param.bits != 14 or incoming.bits == 14:
        return incoming
    if held is not None and (held.value >> 7) == incoming.value:
        # The device confirms the top seven; the fraction stays ours.
        return held
    return Reading(incoming.value << 7, bits=7)


def values_from_dump(dump: Dump, param_map: ParamMap) -> dict[str, Reading]:
    """Every parameter the dump can tell us the current value of.

    Control changes come back echoed on channel 1; configuration values come
    back as matrix pokes. Anything the dump does not mention is left alone
    rather than reset to a default we invented.

    A `Reading` rather than a bare int, which is a deliberate amendment to §9
    of the architecture document's "core/state.py carried verbatim" — see the
    class above for why the resolution cannot be left for the caller to supply.

    ─── THE DECLARATION EXISTS NOW, AND SO DOES THE WIDENING ───────────────

    14-bit parameters (`bits: 14`, `midi.lsb_cc`) landed 2026-08-03; before
    then everything here read at seven bits, honestly so.

    A 14-bit parameter reads at 14 bits **only when the dump actually carried
    the fraction**, and that is the whole of the care needed here. `macro_lsb`
    is keyed by `(prefix_cc, cc)` — by the PAIR, because the same CC number
    means two different macros depending on which prefix preceded it — so the
    lookup is exact rather than a guess.

    **A DUMP THAT CARRIED NO FRACTION STILL READS, AT SEVEN BITS**, and says so
    in the `Reading`. That is not a fallback, it is the common case: a snapshot
    cached before the fractions were decoded knows the top seven bits and
    nothing else, a truncated dump is the same, and the device's own front
    panel reports at seven bits whatever the parameter is declared as. Widening
    such a value to 14 bits by shifting it would invent the low seven — and
    reporting it as 7-bit is what lets `seed` decide, once, instead of every
    caller guessing.

    THE CLAMP IS AGAINST THE PARAMETER'S OWN RANGE and is now applied AFTER the
    widening, which is where the old docstring said it belonged: clamping a
    7-bit 100 against [0, 16256] is a no-op that reads as though it did
    something.
    """
    values: dict[str, Reading] = {}
    for param in param_map.params:
        spec = param.midi
        bits = 7
        if spec.kind == "cc":
            current = dump.ch1_cc.get(spec.cc)
            if current is not None and param.bits == 14:
                fraction = dump.macro_lsb.get((spec.lsb_cc, spec.cc))
                if fraction is not None:
                    current = (current << 7) | fraction
                    bits = 14
        elif spec.kind == "poke" and spec.stream == 20:
            current = dump.matrix.get(spec.poke_id)
        else:
            current = None

        if current is None:
            continue
        values[param.id] = Reading(max(param.lo, min(param.hi, current)),
                                   bits=bits)
    return values


def matrix_facets(matrix: dict[int, int]) -> dict:
    """The patch dict's matrix-derived keys, off the raw id->value block.

    Factored out of `patch_from_dump` 2026-08-09 for the CONFIG editor:
    `Engine.write_config_field` has to republish the patch with an
    unconfirmed poke folded in (AN UNCONFIRMED EDIT MUST BE DRAWN), and a
    second hand-built copy of these keys there would drift the first time
    either side changed. One builder, both callers.

    `matrixConfig` is the RAW block, STRING-keyed — the whole dict crosses
    to QML as a QVariantMap, which has no integer keys (the same trap JSON
    has, one boundary earlier); `Matrix.set_config` coerces back to int.
    It is what the CONFIG editor's field table reads its current values
    from, where `matrixColumns` is the same block packed for display.
    """
    view = matrix_view.columns_from(matrix)
    facets = {
        "matrix": len(matrix),
        "matrixColumns": view["columns"],
        "matrixNamed": view["named"],
        "matrixDropped": view["dropped"],
        "matrixConfig": {str(number): value
                         for number, value in matrix.items()},
    }
    # The preset's TRANSPOSITION, in semitones — what the Haken port adds to
    # every key (`Keyboard.transpose`). ABSENT, never 0, when the block does
    # not carry the id: a dump without stream 20 says nothing about it, and
    # 0 would be a claim.
    middle_c = matrix.get(haken_header.value("idMiddleC"))
    if middle_c is not None:
        facets["transpose"] = middle_c - haken_header.value("nnMiddleC")
    return facets


def patch_from_dump(dump: Dump) -> dict:
    """What a dump says about the loaded patch beyond the controls themselves.

    Three kinds of thing. The `facts` are the two matrix ids the patch view
    calls out by name because no entry in the parameter map addresses them.
    `matrixColumns` is the WHOLE configuration, named and grouped for the
    second view — see device/matrix_view.py. The rest is PROVENANCE — how much
    came back, which streams it used and whether the terminating program change
    arrived. Provenance earns its place because everything else on the detail
    view is only as trustworthy as the capture it came from, and a truncated
    dump is otherwise indistinguishable from a preset that genuinely holds
    those values.
    """
    facts = []
    disabled = dump.mat(int(Mat.RECIRC_DISAB))
    if disabled is not None:
        facts.append({"label": "Global FX", "value": "off" if disabled else "on"})
    poly = dump.mat(int(Mat.POLY))
    if poly is not None:
        # Shown raw. HakenMidi.h names this id and says nothing about how it is
        # encoded, so whether it is a voice count or an index into a table of
        # them is unknown — and "8 voices" would be an invention, where "8" is
        # simply what the device sent.
        facts.append({"label": "Poly", "value": str(poly)})
    return {
        # WHICH INSTRUMENT, RUNNING WHAT — the first fact about a capture,
        # because everything else here is only as good as the firmware that
        # sent it. Empty when this dump did not say, which is NORMAL rather
        # than broken: the identity CCs arrive before the first `ccStream`,
        # and a collection the device volunteers opens ON that stream, so a
        # front-panel preset change decodes perfectly with no identity in it.
        # The empty string is what lets the INFO view word that silence
        # differently from "no dump collected yet".
        "identity": dump.identity,
        "messages": dump.message_count,
        "streams": sorted(dump.streams_seen),
        "formula": len(dump.formula),
        **matrix_facets(dump.matrix),
        "complete": bool(dump.complete),
        # Collapsed to one line: the raw text carries the newlines that separate
        # the assignments from `C=` and `A=`, and it is shown as a single elided
        # strip rather than as a paragraph.
        "text": " ".join((dump.control_text or "").split()),
        "facts": facts,
    }


# ── Keeping a dump ────────────────────────────────────────────────────────────
# A dump is the only thing that knows what a preset's controls are set to, and
# it takes the device ~1.4 seconds to send one. Until it lands the surface shows
# the PREVIOUS preset's knobs and FX — the names come from the database
# immediately, the values could not, and that gap is the whole reason these two
# functions exist.
#
# The RAW dump is stored, not the rendered patch view. `patch_from_dump` runs it
# through `matrix_view.columns_from`, which decides grouping, ordering and how
# many rows fit a column; baking today's layout into the database would go stale
# the moment any of that is touched, and a re-scan is 20 minutes of audible
# work. Rebuild a Dump and re-run the readers instead — they are the same
# functions the live path uses, so a cached preset and a just-arrived one cannot
# drift apart.

def snapshot_from_dump(dump: Dump) -> dict:
    """Everything a dump understood, as something JSON can hold."""
    return {
        "preset_name": dump.preset_name,
        "control_text": dump.control_text,
        "matrix": {str(k): v for k, v in dump.matrix.items()},
        "formula": {str(k): v for k, v in dump.formula.items()},
        # Keyed by ccFormSel, and nested — the selector says WHICH of the
        # forty-four formulas the ids belong to, which `formula` alone cannot.
        # It duplicates `formula` whenever the device named the selector (~590
        # bytes, and only for a dump that carried stream 19 at all): the two are
        # kept apart rather than reconstructed from each other because "the last
        # block wins" would make the reconstruction depend on JSON preserving
        # dict order, and a snapshot is the archive of what the device said.
        "formulas": {str(sel): {str(k): v for k, v in block.items()}
                     for sel, block in dump.formulas.items()},
        # "13,13" rather than (13, 13). See dump_from_snapshot — json.dumps
        # would otherwise stringify the tuple to "[13, 13]" without complaint
        # and nothing on the way back would know to undo it.
        "cells": {f"{row},{col}": [c.value, int(c.muted), c.dec_hi, c.dec_lo]
                  for (row, col), c in dump.cells.items()},
        "ch1_cc": {str(k): v for k, v in dump.ch1_cc.items()},
        "ch16_cc": {str(k): v for k, v in dump.ch16_cc.items()},
        # "86,12" rather than (86, 12) — THE TUPLE-KEY TRAP FOR THE THIRD TIME
        # in this project, and it is the same silence every time. `json.dumps`
        # turns the pair into the string "[86, 12]" without complaint, nothing
        # on the way back knows to undo it, and every reader then finds no
        # fractions and reports the dump as having said nothing about them. The
        # cache does nothing at all while looking like it works.
        "macro_lsb": {f"{prefix},{msb}": v
                      for (prefix, msb), v in dump.macro_lsb.items()},
        # ALL NINETY MACROS, AND THE ONLY PLACE THEY SURVIVE. This is not
        # derivable from what is above it: `ch1_cc` is keyed by CC number and
        # the two extended banks share theirs, so forty-two of the ninety MSBs
        # are already overwritten by the time a snapshot is written, and
        # `macro_lsb` carries the low seven bits only. Leave it out and a
        # cached dump answers for 48 macros where the live one answered for 90
        # — the cache silently knowing less than the wire, which is the whole
        # class of bug `cells` and the fractions were each fixed for.
        "macros": {str(number): v for number, v in dump.macros.items()},
        "streams": sorted(dump.streams_seen),
        "complete": bool(dump.complete),
        "messages": dump.message_count,
    }


def dump_from_snapshot(snapshot: dict) -> Dump:
    """Rebuild a Dump from what `snapshot_from_dump` kept.

    JSON HAS NO INTEGER KEYS, and that is the trap this function exists to
    close. `dump.matrix`, `formula`, `ch1_cc` and `ch16_cc` are all keyed by
    int — a matrix id, a CC number — and a round trip through JSON returns
    `{"40": 107}`. Every reader indexes by int: `values_from_dump` does
    `dump.ch1_cc.get(spec.cc)`, `matrix_view.columns_from` walks numeric ids.
    With string keys not one of them raises; they simply find nothing, every
    value reads as "the dump did not mention this", and the cache silently does
    nothing at all while looking like it works. Hence the coercion here, and a
    test that asserts it rather than trusting it.
    """
    def numbered(entries) -> dict[int, int]:
        return {int(key): int(value) for key, value in (entries or {}).items()}

    def per_formula(entries) -> dict[int, dict[int, int]]:
        """The formulas, keyed by ccFormSel — integers on BOTH levels.

        The same trap as `numbered`, one level down, where it is easier to miss:
        coercing the outer key and leaving the ids as strings would give a dict
        that looks right in a debugger and answers nothing to `block[38]`.
        Snapshots written before the device was ever asked for a formula have no
        such key and come back empty, which is correct — they carry none.
        """
        return {int(sel): numbered(block) for sel, block in (entries or {}).items()}

    def celled(entries) -> dict[tuple[int, int], Cell]:
        """The same trap one level worse — a cell's key is a PAIR of ints.

        Snapshots written before the patch was decoded have no `cells` at all;
        every one of the Pi's cached dumps is one of those, because a snapshot
        holds the decoded Dump rather than the raw messages and so cannot grow
        them retrospectively. They read as a preset with no connections, and
        refill the next time it is recalled.
        """
        out: dict[tuple[int, int], Cell] = {}
        for key, packed in (entries or {}).items():
            row, _, col = str(key).partition(",")
            value, muted, dec_hi, dec_lo = packed
            out[(int(row), int(col))] = Cell(value=int(value), muted=bool(muted),
                                             dec_hi=int(dec_hi), dec_lo=int(dec_lo))
        return out

    def fractioned(entries) -> dict[tuple[int, int], int]:
        """The macro fractions, keyed by (prefix_cc, msb_cc) again.

        Same shape as `celled` and for the same reason. A snapshot written
        before `macro_lsb` existed has no such key at all and comes back empty,
        which is not degradation: seven bits is genuinely everything such a
        snapshot knows, and the seed rule compares at the coarser of the two
        resolutions rather than assuming the fraction was zero. They refill as
        presets are recalled, exactly as `cells` did.
        """
        out: dict[tuple[int, int], int] = {}
        for key, value in (entries or {}).items():
            prefix, _, msb = str(key).partition(",")
            out[(int(prefix), int(msb))] = int(value)
        return out

    return Dump(
        preset_name=snapshot.get("preset_name", "") or "",
        control_text=snapshot.get("control_text", "") or "",
        matrix=numbered(snapshot.get("matrix")),
        formula=numbered(snapshot.get("formula")),
        formulas=per_formula(snapshot.get("formulas")),
        cells=celled(snapshot.get("cells")),
        ch1_cc=numbered(snapshot.get("ch1_cc")),
        ch16_cc=numbered(snapshot.get("ch16_cc")),
        macro_lsb=fractioned(snapshot.get("macro_lsb")),
        # Keyed by macro number 1..90, and an int on the way back for the same
        # reason everything else here is. A snapshot written before this existed
        # has none and refills on the next recall, exactly as `cells` did — but
        # unlike `cells` it degrades to 48 macros rather than to zero, which is
        # the harder kind to notice.
        macros=numbered(snapshot.get("macros")),
        streams_seen={int(s) for s in snapshot.get("streams") or ()},
        complete=bool(snapshot.get("complete")),
        message_count=int(snapshot.get("messages") or 0),
    )


def labels_from_dump(dump: Dump, param_map: ParamMap) -> dict[str, str]:
    """Per-preset labels for the macro controls, keyed by parameter id."""
    macro_labels = parse_macro_labels(dump.control_text)
    labels: dict[str, str] = {}
    for number, label in macro_labels.items():
        param_id = f"macro_{number}"
        try:
            param_map.by_id(param_id)
        except KeyError:
            continue
        labels[param_id] = label
    return labels
