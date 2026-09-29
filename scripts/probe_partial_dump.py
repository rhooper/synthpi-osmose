#!/usr/bin/env python3
"""There IS a partial dump: `ccTask` 22 returns the control text in 73 messages.

    python3 scripts/probe_partial_dump.py verify    # NO HARDWARE, NO PORT
    python3 scripts/probe_partial_dump.py control   # the floor: two dumps, nothing asked
    python3 scripts/probe_partial_dump.py text      # the experiment
    python3 scripts/probe_partial_dump.py analysis  # ccTask 50, anlysToMidi
    python3 scripts/probe_partial_dump.py preset --yes-change-the-preset

ANSWERED 2026-08-02, on the Pi, firmware 10.52. Run twice:

    full configuration    661 messages   0.78 s
    ccTask 22              73 messages   0.64 s    streams [1]
    control text          IDENTICAL, byte for byte, facet by facet
    two dumps either side nothing written

`anlysToMidi` (50) answers too — 162 messages of stream 27 `s_AnlysName`, 40
slots, every one a single space. `decPreset`/`incPreset` (52/53) are still
unsent.

EVERY REQUEST GOES TO THE HAKEN PORT AND BOTH PORTS ARE LISTENED TO. The
configuration protocol exists on the Haken wire and nowhere else, so there is
no question about where to ASK — but *"NO REPLY"* is one of this probe's
results, and *"IGNORED" AND "NOT IMPLEMENTED" ARE THE SAME BYTES*: both are
silence. A reply arriving on a port nobody opened is a third thing that reads
the same, and the two wires are measured to carry different traffic with
neither a superset of the other. So the play port is opened for listening,
never sent to, and a run that reports a silence says which wires it was
listening on. This was added 2026-08-03; the 2026-08-02 results above were
taken on the Haken port alone, and both of them are POSITIVES, which is the
one shape a single listener cannot get wrong.

The rest of this docstring is what the run was designed against and is kept
because it is why the result can be believed.

THE QUESTION. This project has recorded, in `CLAUDE.md` and in
`docs/OSMOSE_MIDI_PROTOCOL.md` and in the reasoning behind its preset database,
that **there is no partial dump**: that `ccTask` offers `configToMidi`,
`userToMidi`, `sysToMidi` and `loadsToMidi` and nothing narrower, so learning a
preset's name, or one macro label, or its author, costs the entire
configuration — ~605 messages and ~1.4 seconds.

That was a true statement about the four values somebody had looked up, stated
as a fact about the enum. The copy of `HakenMidi.h` that ships inside the Haken
Editor — `ref/Haken Editor 1052/HE/User Guides/HakenMidi.h`, line 760, READ
ONLY — has:

    contTxtToMidi = 22 — the preset's control text to MIDI (HakenMidi.h:760,
    dated 10.36)

`rx:` is the header's own mark for something the DEVICE RECEIVES, so it is a
request rather than a report. It is dated 10.36 and this instrument states 10.52
in every dump it sends, so the firmware should have it.

WHAT IT WOULD BUY, and this is worth being precise about because it is smaller
than it first looks and still large.

  * `s_ConText` carries the six macro labels, the `C=` tag list and the `A=`
    author. That is the preset panel's name lane, its credit and its twelve tag
    chips — most of what a person actually reads off the surface.
  * Today the ONLY way to obtain any of it is a whole configuration. The
    channel-2 no-op echo (`haken.read_request`) made 25 VALUES cheap in 2026-07
    and reached none of this: the labels, the tags, the author, the name and the
    matrix all still cost ~605 messages.
  * If 22 answers, the idle poll, the recall seed and the scanner's cost per
    slot are all reconsiderable. **This script does not rewire any of them.**
    That is a separate decision and wants its own evidence about what the
    partial does NOT carry.

WHAT IT WOULD NOT BUY, whatever the answer. `ccStream`+`sData` is still
write-only, there is still no "dump stream N", and the matrix, the patch points
and the values still cost a whole configuration. The database-of-dumps design
stands either way — it exists for the matrix and the values, not for the text.

THE RISK, PLAINLY.

  * **`text` and `analysis` write nothing.** They send one channel-16 CC 109
    each. That is the identical class of message to `configToMidi`, which the
    surface app on the Pi sends every ten seconds of its life. No `ccStream`
    poke, no program change, no `ccMatVal`, and — checked at the point of
    transmission, not merely intended — never CC 117, the DSP ping that
    silently disables `haken local control`.
  * The evidence for "wrote nothing" is not that assertion. It is a full dump
    taken BEFORE and a full dump taken AFTER, compared field by field, the same
    method that proved the channel-2 read was a read. `ccLoopDetect` (82) moves
    between any two dumps and is excluded by name; so are the DSP-load meter
    (ch16 114) and the heartbeat (ch16 111).
  * **`preset` is different and is gated behind `--yes-change-the-preset`.**
    `decPreset`/`incPreset` LOAD A PRESET. That is the one thing this
    instrument is documented to be dangerous about — *"NEVER TRANSMIT WHILE A
    PRESET CHANGE IS UNDERWAY; the Osmose goes insane and requires a reboot"* —
    and the hazard is not the message, it is the ~1.4 s window the message
    OPENS. So `preset` sends one, then goes silent until the wire has been
    quiet, then reads the name back, then sends the inverse, then checks the
    name returned. If it did not return, it says so loudly and tells the
    operator what to recall by hand.

  * The one rule applies to every subcommand: **nothing is sent until the wire
    has gone quiet**, and if it never does, NOTHING IS SENT AT ALL. A run
    refused for noise is a wasted run; a run that fired into a preset load is a
    reboot.

WHAT IS STILL UNKNOWN AFTER THIS RUNS, whatever it says.

  * Whether the partial's text is complete for EVERY preset. It is checked
    against one loaded preset. The corpus shows presets whose control text runs
    to 190 characters and presets whose announcement stub is 16, and a length
    limit in the firmware would show up on the long ones only.
  * Whether it is safe to ask for one DURING a preset load. Not tried, and not
    worth trying — see the rule.
  * What it costs at the surface's cadence. One request is measured here; a
    rate at which the device starts dropping them is not established, exactly
    as it is not for the channel-2 read.

  * And the one that would actually matter for wiring it up: whether the
    partial is subject to the same TRUNCATION the announcement is. See below.

WHY THE COMPARISON IS THE POINT, AND WHY IT RUNS OFFLINE FIRST. There is
already one thing on this wire that answers with a control text and answers
WRONG: the ~20-message announcement that precedes every preset's real config
carries `C=CL_PA_FM_LP_SE` and NOTHING ELSE — the tag list, and neither the six
macro labels nor the author. It cost this project sixty-two seconds of a panel
showing the wrong preset, because it passed every guard written as *"did it
tell us the text?"*. A `contTxtToMidi` that answered like that would be worse
than one that answered nothing, and it would look like a success.

So the comparison here is FACET BY FACET — labels, tags, author — through
`osmose.core.state`'s own parsers, which are the ones the panel draws from. And
it is developed against the committed captures rather than against the wire:
`verify` pulls the announcement/config pairs out of `tests/fixtures/corpus/`,
where four presets appear as both, and requires the comparator to call every
announcement a TRUNCATION and every config identical to itself. That way, when
the instrument is finally asked, the only new thing in the run is the wire.

PRECONDITIONS.

  * `usb haken mode` must be `2/3 note & matrix`. It defaults to `3/3 disabled`
    and then nothing answers at all — no error, an empty capture, and a
    "the device ignores ccTask 22" conclusion that is about the menu.
  * The MIDI/Thru switch must be on MIDI.
  * SCAN_LOCK is taken for the whole run. The surface app honours it — both its
    idle poll and its CC sweep refuse while it exists (`engine._may_poll`) — so
    the app may keep running, and this is the only thing keeping its
    ten-second dump out of the middle of the measurement.

Created 2026-08-02, after `docs/HAKEN_EDITOR_EVIDENCE.md` §3.1 found four
`ccTask` values this project had never heard of.
"""

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.core.state import (  # noqa: E402
    parse_author,
    parse_macro_labels,
    parse_tags,
)
from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import Dump, decode  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN, OSMOSE_KEYS  # noqa: E402

#: The lock the app and the scanner take. Holding it is what stops the panel's
#: ten-second idle poll landing in the middle of a measurement — it is checked
#: by `engine._may_poll`, which the CC sweep shares, so both tiers stop.
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

#: Where the committed captures live. `verify` needs no hardware and no network.
CORPUS = ROOT / "tests" / "fixtures" / "corpus"
FIXTURES = ROOT / "tests" / "fixtures"

# ── Windows ───────────────────────────────────────────────────────────────────

#: How quiet the wire must be before anything is transmitted, and how long to
#: wait for that. THE WIRE GOING QUIET IS THE PRECONDITION FOR SENDING AT ALL:
#: a preset change is ~1.4 s of traffic and transmitting into one is the fault
#: that needs a reboot.
QUIET_NEEDED = 0.6
QUIET_PATIENCE = 25.0

#: A full configuration is ~605 messages over ~1.4 s. Generous, so that a slow
#: answer is not recorded as no answer.
DUMP_TIMEOUT = 12.0
DUMP_QUIET = 1.0

#: A `contTxtToMidi` reply should be a handful of messages and immediate. The
#: window is long enough that SILENCE MEANS SILENCE rather than impatience —
#: which is the whole result if the answer turns out to be no.
PARTIAL_TIMEOUT = 6.0
PARTIAL_QUIET = 0.8

#: A preset load. Longer than a dump because the device does the load and then
#: volunteers the announcement AND the config behind it.
LOAD_TIMEOUT = 20.0
LOAD_QUIET = 1.5

# ── What a dump says that moves on its own ────────────────────────────────────
# Excluded from the before/after comparison because they differ between ANY two
# dumps, so including them would report every run as having written something.
#
#   ch1  82   ccLoopDetect — a diagnostic. `probe_relative.py` found it to be
#             the ONLY difference between two dumps either side of 25 reads,
#             which is what made that result clean.
#   ch16 82   ccLoopDetect AGAIN, and this one was MISSING until it was
#             measured. `probe_relative.py`'s finding is about channel 1, this
#             project's notes record it as "CC 82" without a channel, and a
#             dump carries the number on BOTH — so the first `text` run
#             reported `ch16 cc82: 16 -> 80` and read as a write. `control`
#             then took two dumps with nothing sent between them and it moved
#             94 -> 81 on its own (Pi, 2026-08-02, preset 'st-rum dx').
#             THE FLOOR HAS TO BE MEASURED, not inherited from a note about a
#             neighbouring channel.
#   ch16 111  the unidentified ~10 s heartbeat (docs/OSMOSE_MIDI_PROTOCOL.md
#             § Observed on hardware, 2026-07-31).
#   ch16 114  the DSP load meter — seen taking three values inside one burst.
#   ch16 109  ccTask itself: the device reports tasks back, so our own request
#             can appear in the dump that follows it.
VOLATILE_CH1 = frozenset({int(haken.CC.LOOP_DETECT)})
VOLATILE_CH16 = frozenset({int(haken.CC.LOOP_DETECT), 111, 114,
                           int(haken.CC.TASK)})


# ══ The comparison — pure, and exercised offline before any port is opened ════

@dataclass(frozen=True)
class Facets:
    """What a control text SAYS, in the terms the panel draws it in.

    Built through `osmose.core.state`'s own parsers rather than a second
    implementation of them, so that "the partial agrees with the config" means
    "the panel would draw the same thing" and not "the strings match under some
    rule this script invented".
    """

    labels: dict = field(default_factory=dict)   # macro number 1..6 -> label
    tags: list = field(default_factory=list)     # the C= codes
    author: str = ""
    raw: str = ""

    @property
    def empty(self) -> bool:
        return not (self.labels or self.tags or self.author)

    def summary(self) -> str:
        return (f"{len(self.labels)} labels, {len(self.tags)} tags, "
                f"author {self.author!r}")


def facets(control_text: str) -> Facets:
    return Facets(labels=parse_macro_labels(control_text),
                  tags=parse_tags(control_text),
                  author=parse_author(control_text),
                  raw=control_text)


#: The four verdicts, worst last. A caller should branch on this and never on
#: the prose beside it.
IDENTICAL = "IDENTICAL"     # byte for byte the same text
AGREES = "AGREES"           # every facet stated matches; the raw differs
TRUNCATED = "TRUNCATED"     # states a strict subset — the announcement's shape
EMPTY = "EMPTY"             # states nothing at all
CONTRADICTS = "CONTRADICTS"  # states something the baseline states DIFFERENTLY


@dataclass(frozen=True)
class Comparison:
    """How a candidate control text stands against a known-good one.

    `verdict` is one of the five constants above. `CONTRADICTS` is the only one
    that is a hazard rather than a limitation: a candidate that states fewer
    facets can be used for the facets it states, but one that states a
    DIFFERENT author or a DIFFERENT label for macro iii cannot be used at all,
    and would be undetectable in any guard shaped as "did it tell us the text?".

    `extra` IS A CONTRADICTION TOO, and reading it as harmless was this
    comparator's own first bug. Both texts purport to be the SAME preset's
    complete `s_ConText`, and the configuration is the authority — so a
    candidate asserting a tag, a label or an author the configuration does not
    have is not a superset of it, it is disagreeing with it about one string.
    A baseline with an empty author is a real shipped case, not an invented
    edge: Haken's own `opeal.mid` has no `A=` at all, so "the candidate
    supplied an author and the baseline had none" is a shape this library can
    actually produce. It is kept as its OWN field rather than folded into
    `disagrees` because the two read differently in a report — *stated
    something else* against *stated something extra* — and a person at the
    instrument needs to be told which.
    """

    verdict: str
    missing: tuple = ()      # facet names the baseline has and this does not
    disagrees: tuple = ()    # facet names both state, differently
    extra: tuple = ()        # facet names this has and the baseline does not —
                             # ALSO a contradiction, see above
    baseline: Facets = Facets()
    candidate: Facets = Facets()

    @property
    def usable(self) -> bool:
        """Whether the candidate may be believed for what it does state."""
        return self.verdict in (IDENTICAL, AGREES, TRUNCATED)

    @property
    def complete(self) -> bool:
        """Whether it may be believed for EVERYTHING the baseline knows."""
        return self.verdict in (IDENTICAL, AGREES)


def compare(baseline_text: str, candidate_text: str) -> Comparison:
    """Judge a candidate control text against a full configuration's.

    THE ORDER OF THE TESTS IS THE POINT. A disagreement outranks everything: a
    candidate that carries five of six labels and gets the sixth WRONG is not
    "mostly right", it is unusable, and reporting it as a truncation would be
    the announcement bug again in a new place.

    ...AND SO DOES AN INVENTION. `extra` escalates exactly as `disagrees` does
    — see `Comparison`. The asymmetry that felt natural while writing this
    (fewer facets is fine, more facets is fine) is wrong on the second half:
    the configuration is the authority on this preset's text, so a facet only
    the candidate states is a claim nothing supports.
    """
    base, cand = facets(baseline_text), facets(candidate_text)

    disagrees, missing, extra = [], [], []

    for number in sorted(set(base.labels) | set(cand.labels)):
        in_base, in_cand = base.labels.get(number), cand.labels.get(number)
        name = f"label {number}"
        if in_base is not None and in_cand is not None:
            if in_base != in_cand:
                disagrees.append(name)
        elif in_base is not None:
            missing.append(name)
        else:
            extra.append(name)

    # TAGS ARE COMPARED AS SETS, because the `C=` list is not in the vendor's
    # own CatsColl order in the shipped archives either — 289 of 529 sorted —
    # so order carries no meaning and requiring it would invent a disagreement.
    #
    # AND A SHORTENED TAG LIST IS A DISAGREEMENT, NOT AN OMISSION. The `C=`
    # line is transmitted as a COMPLETE list, so a shorter one is a different
    # statement about the preset rather than a partial one — there is no "and
    # possibly more" in the encoding. This is not a hypothetical: `CLAUDE.md`
    # records four presets in the tracked export that LOSE tag codes on every
    # restore, because an announcement's truncated `C=` line is allowed to
    # write over a configuration's full one. Saying nothing about the tags is
    # `missing`; saying a shorter list is `disagrees`.
    if base.tags or cand.tags:
        base_tags, cand_tags = set(base.tags), set(cand.tags)
        if cand_tags and cand_tags - base_tags:
            extra.append("tags")
        if base_tags and base_tags - cand_tags:
            (disagrees if cand_tags else missing).append("tags")

    if base.author and cand.author:
        if base.author != cand.author:
            disagrees.append("author")
    elif base.author:
        missing.append("author")
    elif cand.author:
        extra.append("author")

    if disagrees or extra:
        verdict = CONTRADICTS
    elif cand.empty:
        verdict = EMPTY
    elif baseline_text == candidate_text:
        verdict = IDENTICAL
    elif missing or extra:
        verdict = TRUNCATED
    else:
        verdict = AGREES

    return Comparison(verdict=verdict, missing=tuple(missing),
                      disagrees=tuple(disagrees), extra=tuple(extra),
                      baseline=base, candidate=cand)


def describe(comparison: Comparison) -> list[str]:
    """The comparison as lines a person reads at the instrument."""
    lines = [f"  verdict     : {comparison.verdict}",
             f"  baseline    : {comparison.baseline.summary()}",
             f"  candidate   : {comparison.candidate.summary()}"]
    if comparison.disagrees:
        lines.append(f"  DISAGREES ON: {', '.join(comparison.disagrees)}")
    if comparison.extra:
        lines.append(f"  INVENTS     : {', '.join(comparison.extra)}"
                     "   (the configuration does not state these)")
    if comparison.missing:
        lines.append(f"  missing     : {', '.join(comparison.missing)}")
    if comparison.verdict == CONTRADICTS:
        lines += [
            "",
            "  THIS IS THE BAD ANSWER, and it is worse than silence. A reply",
            "  that states a DIFFERENT label or author — or one the full",
            "  configuration does not state at all — would pass any guard",
            "  written as \"did it tell us the text?\" and put wrong words on",
            "  the panel. Do not wire this up. Record it and stop."]
    return lines


# ══ Reading the committed captures — still no hardware ════════════════════════

def bursts(path: Path) -> list[Dump]:
    """Split a committed capture into its bursts and decode each.

    A burst ends at the channel-16 program change the header terminates a dump
    with, which is exactly what `Collector` closes on. A recall capture holds
    TWO — the ~20-message announcement and the ~650-message configuration —
    and that pair is what makes this file able to test a truncation detector
    with no instrument attached.
    """
    raw = json.loads(path.read_text())
    rows = raw["messages"] if isinstance(raw, dict) else [[0.0, b] for b in raw]

    out, batch = [], []
    for _, data in rows:
        try:
            message = mido.Message.from_bytes(list(data))
        except (ValueError, IndexError):
            continue
        batch.append(message)
        if message.type == "program_change" and message.channel == haken.CH_CONFIG:
            out.append(decode(batch))
            batch = []
    if batch:
        tail = decode(batch)
        # A handful of trailing messages after the last terminator is normal —
        # the heartbeat, an all-notes-off. Only keep a tail that said something.
        if tail.control_text or tail.preset_name:
            out.append(tail)
    return out


def announcement_config_pairs(paths) -> list[tuple]:
    """Every (announcement, configuration) pair the corpus holds, by name.

    An announcement is a burst that named a preset and carried no `s_Mat_Poke`;
    the configuration answering it is the next burst naming the SAME preset
    that did. Paired by name rather than by adjacency because a scan segment
    interleaves several presets and a collision capture has a leftover dump in
    front of the pair.
    """
    pairs = []
    for path in paths:
        found = bursts(path)
        for index, dump in enumerate(found):
            if int(haken.Stream.MAT_POKE) in dump.streams_seen:
                continue
            if not dump.preset_name or not dump.control_text:
                continue
            for later in found[index + 1:]:
                if (later.preset_name == dump.preset_name
                        and int(haken.Stream.MAT_POKE) in later.streams_seen):
                    pairs.append((path.name, dump, later))
                    break
    return pairs


def cmd_verify(args) -> int:
    """Exercise the comparator against the committed captures. NO PORT.

    Two assertions, and the first is the one that matters:

      * every ANNOUNCEMENT in the corpus must come out `TRUNCATED` against the
        configuration that answers it. That is the real, measured shape of a
        partial statement on this wire, and a comparator that called it
        IDENTICAL or AGREES would pass the very thing this probe exists to
        catch.
      * every CONFIGURATION must come out `IDENTICAL` against itself. A
        comparator that cannot recognise a perfect match is no use either.

    And one constructed case, because the corpus contains no example of it:
    a text that DISAGREES must come out `CONTRADICTS`. The device has never
    sent us one and the whole point is to notice if it ever does.
    """
    paths = sorted(CORPUS.glob("*.json"))
    if args.captures:
        paths = [Path(p) for p in args.captures]
    if not paths:
        print(f"nothing to verify — {CORPUS} is empty.", file=sys.stderr)
        return 2

    print(f"  comparing against {len(paths)} committed captures, no hardware\n")

    pairs = announcement_config_pairs(paths)
    if not pairs:
        print("  NO ANNOUNCEMENT/CONFIG PAIRS FOUND. That is a broken run, not",
              file=sys.stderr)
        print("  a passing one: the corpus is what this comparator is tested",
              file=sys.stderr)
        print("  against, and finding none means the split or the pairing is",
              file=sys.stderr)
        print("  wrong, not that the captures agree.", file=sys.stderr)
        return 2

    bad = 0

    print("  ANNOUNCEMENT vs CONFIGURATION — the truncation the device really "
          "sends\n")
    for name, stub, config in pairs:
        result = compare(config.control_text, stub.control_text)
        ok = result.verdict == TRUNCATED
        bad += not ok
        print(f"    {'ok  ' if ok else 'FAIL'} {config.preset_name:<20} "
              f"{result.verdict:<12} "
              f"stub {stub.message_count:>4} msgs / config "
              f"{config.message_count:>4}   ({name})")
        if not ok:
            print(f"         baseline {result.baseline.summary()}")
            print(f"         candidate {result.candidate.summary()}")

    print("\n  A CONFIGURATION AGAINST ITSELF\n")
    seen = set()
    for path in paths:
        for dump in bursts(path):
            if int(haken.Stream.MAT_POKE) not in dump.streams_seen:
                continue
            if not dump.control_text or dump.preset_name in seen:
                continue
            seen.add(dump.preset_name)
            result = compare(dump.control_text, dump.control_text)
            ok = result.verdict == IDENTICAL
            bad += not ok
            print(f"    {'ok  ' if ok else 'FAIL'} {dump.preset_name:<20} "
                  f"{result.verdict}")

    print("\n  A CONTRADICTION — constructed, because the device has never sent "
          "one\n")
    baseline = ("i=cutoff_cutoff ii=resonance_filterReso\n"
                "C=CL_BA_AN\nA=S.Gulluni")
    for label, candidate, want in [
            ("a different label",
             "i=cutoff_cutoff ii=WRONG_wrong\nC=CL_BA_AN\nA=S.Gulluni",
             CONTRADICTS),
            ("a different author",
             "i=cutoff_cutoff ii=resonance_filterReso\nC=CL_BA_AN\nA=Somebody",
             CONTRADICTS),
            ("a shortened tag list",
             "i=cutoff_cutoff ii=resonance_filterReso\nC=CL_BA\nA=S.Gulluni",
             CONTRADICTS),
            ("an INVENTED tag",
             ("i=cutoff_cutoff ii=resonance_filterReso\nC=CL_BA_AN_XX\n"
              "A=S.Gulluni"), CONTRADICTS),
            ("an INVENTED macro label",
             ("i=cutoff_cutoff ii=resonance_filterReso iii=made_up\n"
              "C=CL_BA_AN\nA=S.Gulluni"), CONTRADICTS),
            ("the tags alone — the announcement's shape", "C=CL_BA_AN",
             TRUNCATED),
            ("nothing at all", "", EMPTY)]:
        result = compare(baseline, candidate)
        ok = result.verdict == want
        bad += not ok
        print(f"    {'ok  ' if ok else 'FAIL'} {label:<38} "
              f"{result.verdict} (wanted {want})")

    print()
    if bad:
        print(f"  {bad} CHECKS FAILED. The comparator is not ready to be "
              "pointed at the instrument.")
        return 1
    print("  All checks passed. The comparator recognises the truncation this")
    print("  device really sends, so a run at the instrument is measuring the")
    print("  WIRE and not the analysis.")
    return 0


# ══ The instrument ════════════════════════════════════════════════════════════

class Refused(Exception):
    """Something was about to be sent that must not be."""


def refuse_if_dangerous(message: mido.Message) -> None:
    """The last check before a message reaches the wire. Raises `Refused`.

    A FUNCTION RATHER THAN THREE LINES INSIDE `Link.send`, so that it can be
    tested with no port open — which is the only way a guard like this ever
    gets tested at all.

    CC 117 is the DSP ping, and the Osmose silently disables `haken local
    control` when one arrives on Port 2. Nothing in this script builds one; the
    check is here because the class of fault is "a helper produced a message
    nobody looked at", and this project already has two of those —
    `haken.set_macro(46)` and `set_macro(88)` both resolve to CC 117 with no
    guard of their own, blocked only by `router.py`, which a script talking to
    rtmidi directly does not go through.

    The channel is not consulted on purpose: the app's router blocks CC 117
    OUTBOUND ON EVERY CHANNEL, and a probe should be at least as careful as
    the thing it is probing for.
    """
    if (message.type == "control_change"
            and message.control == int(haken.CC.MACRO_46_88)):
        raise Refused(
            "CC 117 is the DSP ping. The Osmose silently disables "
            "`haken local control` when it arrives on Port 2. NOT SENT.")


class Link:
    """The Haken port, in and out — plus the play port, listening only.

    IT OPENS ITS OWN PORT rather than sharing the app's, which is the same
    choice `probe_matrix_write.py` makes and for a related reason: what matters
    here is what OUR question provokes, and a second client's traffic in the
    same window is indistinguishable from an answer.

    AND IT OPENS THE OTHER WIRE, because "NO REPLY" is one of this probe's
    results and it is the whole point of two of its subcommands. `ccTask` 22
    answered; the next task somebody tries may not, and *"this firmware does
    not answer it"* is a claim about the instrument that a single listener
    cannot make — a reply on a port nobody opened reads exactly like silence.
    Nothing is ever sent to the play port: the configuration protocol exists on
    the Haken wire, and the play port does not accept MIDI in at all.

    A missing play port is not fatal. The run says so, and the report says
    which of the two silences it found.
    """

    def __init__(self) -> None:
        import rtmidi

        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        outs, ins = self.out.get_ports(), self.inp.get_ports()
        target_out, target_in = OSMOSE_HAKEN.match(outs), OSMOSE_HAKEN.match(ins)
        if target_out is None or target_in is None:
            raise SystemExit(f"no Osmose Haken port.\n  out: {outs}\n  in : {ins}")
        self.out.open_port(outs.index(target_out), name="partial")
        self.inp.open_port(ins.index(target_in), name="partial")
        self.inp.ignore_types(sysex=False, timing=True, active_sense=True)
        self.name = target_out
        self.sent = 0

        self.other = None
        self.other_name = OSMOSE_KEYS.match(ins)
        if self.other_name == target_in:
            # ONE NAME MATCHING BOTH SPECS is a host with a single
            # undifferentiated "Osmose" port. Opening it twice and calling one
            # copy "play" would manufacture the second wire rather than find it.
            self.other_name = None
        if self.other_name:
            self.other = rtmidi.MidiIn()
            self.other.open_port(ins.index(self.other_name), name="partial-play")
            self.other.ignore_types(sysex=False, timing=False, active_sense=False)
        # PER-WINDOW BUFFER, PER-RUN TOTAL — `drain()` clears the first so each
        # request answers for itself.
        self.other_heard: list = []
        self.other_total = 0

        print(f"port haken  in  : {target_in}")
        print(f"port haken  out : {target_out}   <- every request goes here")
        if self.other_name:
            print(f"port play   in  : {self.other_name}   (listening only)")
        else:
            print("port play   in  : NOT FOUND — an answer arriving there would")
            print("                  read as silence, and 'NO REPLY' is one of")
            print("                  this probe's results.")
        print(flush=True)

    # ── Sending, and what is refused ─────────────────────────────────────

    def send(self, message: mido.Message) -> None:
        """Transmit one message, having checked it is one we may transmit.

        THE REFUSAL IS AT THE POINT OF TRANSMISSION AND NOT AT THE CALL SITE,
        so that every message this script emits passes it — see
        `refuse_if_dangerous`.
        """
        refuse_if_dangerous(message)
        self.out.send_message(message.bytes())
        self.sent += 1

    # ── Listening ────────────────────────────────────────────────────────

    def poll_other(self) -> None:
        """Drain the play port into a list of its own."""
        if self.other is None:
            return
        while True:
            item = self.other.get_message()
            if item is None:
                return
            try:
                self.other_heard.append(mido.Message.from_bytes(item[0]))
            except (ValueError, IndexError):
                continue
            self.other_total += 1

    def drain(self) -> None:
        while self.inp.get_message():
            pass
        self.poll_other()
        self.other_heard.clear()

    def collect(self, timeout: float, quiet: float) -> list:
        """Everything that arrives, until `quiet` seconds of nothing."""
        return self.collect_timed(timeout, quiet)[0]

    def collect_timed(self, timeout: float, quiet: float) -> tuple:
        """...and how long the ANSWER took, which is not how long this took.

        Returns `(messages, seconds)` where the seconds run from entry to the
        arrival of the LAST message. THE QUIET WINDOW IS NOT PART OF THE COST:
        it is how the collection is closed, and subtracting a constant from the
        wall time would be wrong the moment a collection ended on `timeout`
        instead — which is precisely the case (a silent device) where the
        number would be quoted.
        """
        messages = []
        started = last = time.monotonic()
        answered_at = None
        while time.monotonic() - started < timeout:
            self.poll_other()
            item = self.inp.get_message()
            if item is None:
                if messages and time.monotonic() - last > quiet:
                    break
                time.sleep(0.002)
                continue
            last = answered_at = time.monotonic()
            try:
                messages.append(mido.Message.from_bytes(item[0]))
            except (ValueError, IndexError):
                pass
        # ONE LAST LOOK AT THE OTHER WIRE. The loop leaves on the Haken port
        # going quiet, and a reply that came back on the play port in the same
        # instant would otherwise be counted against the NEXT window.
        self.poll_other()
        return messages, (0.0 if answered_at is None else answered_at - started)

    def wait_until_quiet(self, needed: float = QUIET_NEEDED,
                         patience: float = QUIET_PATIENCE) -> bool:
        """THE ONE RULE. Returns False if the wire never settles.

        A caller that gets False must send NOTHING. "Never transmit while a
        preset change is underway" is not advice about politeness — the
        Osmose "goes insane and requires a reboot" — and a busy wire is
        exactly what a preset change looks like from here. A wasted run is the
        correct outcome; there is no version of this worth forcing.

        BOTH WIRES. The play port is silent unless somebody is playing, which
        is one of the three things named above — so including it costs nothing
        and closes the one case the Haken port cannot see.
        """
        started = last = time.monotonic()
        while time.monotonic() - started < patience:
            before = len(self.other_heard)
            self.poll_other()
            if (self.inp.get_message() is not None
                    or len(self.other_heard) != before):
                last = time.monotonic()
            elif time.monotonic() - last >= needed:
                return True
            time.sleep(0.005)
        return False

    def require_quiet(self, what: str) -> None:
        if not self.wait_until_quiet():
            raise SystemExit(
                f"\nthe wire never went quiet before {what} — NOTHING WAS SENT.\n"
                "  Something is dumping, a preset change is underway, or "
                "somebody is playing.\n"
                "  That is the gate doing its job. Try again when the "
                "instrument is idle.")

    # ── The two questions ────────────────────────────────────────────────

    def ask(self, message: mido.Message, what: str,
            timeout: float, quiet: float) -> tuple:
        """Send one request and time what comes back.

        Returns `(messages, elapsed)`. The clock starts at the send and stops
        at the LAST message received — see `collect_timed`.
        """
        self.require_quiet(what)
        self.drain()
        self.send(message)
        return self.collect_timed(timeout, quiet)

    def full_dump(self, what: str) -> tuple:
        messages, elapsed = self.ask(haken.request_config_dump(), what,
                                     DUMP_TIMEOUT, DUMP_QUIET)
        return decode(messages), messages, elapsed

    def close(self) -> None:
        self.out.close_port()
        self.inp.close_port()
        if self.other is not None:
            self.other.close_port()


def report_silence_scope(link: Link) -> None:
    """WHICH SILENCE THIS WAS. Printed wherever a NO REPLY is reported.

    "The device did not answer" and "the device did not answer on the one wire
    we were listening to" print identically unless something says which — and
    they are different findings. The play port is never sent to and answers
    nothing in normal operation, so a message there would itself be news.
    """
    if link.other_name is None:
        print("\n  AND THIS SILENCE IS ABOUT ONE WIRE. The play port could not")
        print("  be found, so an answer arriving there would have read exactly")
        print("  like this. Plug it in and re-run before recording the result.")
        return
    print(f"\n  Both wires were open. The play port carried "
          f"{link.other_total} message(s) across the whole run"
          f"{', which is what it does when nobody is playing' if not link.other_total else ' — READ THEM, because that wire answers nothing in normal operation'}.")


def require_substantive(dump: Dump, what: str) -> None:
    """Refuse to read anything into a dump that did not happen.

    ALWAYS CONFIRM THE STIMULUS OCCURRED BEFORE CONCLUDING FROM SILENCE. Two of
    this project's wrong conclusions came from watch windows in which nothing
    took place, and this one is especially easy to get wrong: if `usb haken
    mode` is `3/3 disabled` the device answers NOTHING, and a run would then
    report "ccTask 22 drew no reply" while the truth is that ccTask 16 drew no
    reply either.
    """
    if int(haken.Stream.MAT_POKE) not in dump.streams_seen or not dump.control_text:
        raise SystemExit(
            f"\nthe full dump {what} was not a configuration "
            f"({dump.message_count} messages, streams "
            f"{sorted(dump.streams_seen)}).\n"
            "  The BASELINE is what everything here is measured against, so "
            "this run proves nothing.\n"
            "  Check that `usb haken mode` is `2/3 note & matrix` — it "
            "defaults to `3/3 disabled` —\n"
            "  that the MIDI/Thru switch is on MIDI, and that nobody is "
            "playing.")


def wrote_nothing(before: Dump, after: Dump) -> list[str]:
    """What changed between two dumps, excluding what always changes.

    The stronger half of the evidence, and the same method that established the
    channel-2 read: an answer only proves the device SPOKE. Two dumps either
    side prove it did not ACT.
    """
    differences = []
    for cc in sorted(set(before.ch1_cc) | set(after.ch1_cc)):
        if cc in VOLATILE_CH1:
            continue
        if before.ch1_cc.get(cc) != after.ch1_cc.get(cc):
            differences.append(f"ch1 cc{cc}: {before.ch1_cc.get(cc)} -> "
                               f"{after.ch1_cc.get(cc)}")
    for cc in sorted(set(before.ch16_cc) | set(after.ch16_cc)):
        if cc in VOLATILE_CH16:
            continue
        if before.ch16_cc.get(cc) != after.ch16_cc.get(cc):
            differences.append(f"ch16 cc{cc}: {before.ch16_cc.get(cc)} -> "
                               f"{after.ch16_cc.get(cc)}")
    for poke in sorted(set(before.matrix) | set(after.matrix)):
        if before.matrix.get(poke) != after.matrix.get(poke):
            differences.append(f"stream20 id{poke}: {before.matrix.get(poke)} "
                               f"-> {after.matrix.get(poke)}")
    if before.preset_name != after.preset_name:
        differences.append(f"preset: {before.preset_name!r} -> "
                           f"{after.preset_name!r}")
    return differences


def shape(messages: list) -> str:
    """One line of what a reply was made of, by status."""
    counts: dict = {}
    for message in messages:
        channel = getattr(message, "channel", None)
        key = (message.type, None if channel is None else channel + 1)
        counts[key] = counts.get(key, 0) + 1
    return ", ".join(
        f"{kind}{'' if ch is None else f' ch{ch}'} x{n}"
        for (kind, ch), n in sorted(counts.items(), key=lambda kv: -kv[1]))


# ── control: what moves between two dumps when NOTHING is asked ───────────────

def cmd_control(link: Link, args) -> int:
    """Two full dumps back to back, with no question between them.

    THE EXPERIMENT THAT MAKES `text`'s "it wrote nothing" MEAN ANYTHING. The
    before/after comparison there is only as good as the list of things
    excluded from it, and that list was assembled from this project's notes
    rather than measured — `ccLoopDetect` is documented as moving between any
    two dumps, but it is documented on CHANNEL 1, and a dump carries a channel
    16 CC 82 as well, which nothing here had ever looked at.

    So this establishes the floor: whatever differs here differs for reasons
    that have nothing to do with any request, and a difference `text` reports
    ON TOP of this one is the only thing that could be a write. Run it in the
    same session as `text` — a floor measured on another day, on another
    preset, is not this session's floor.
    """
    print("  Two full configuration dumps, nothing sent between them.\n")
    first, _, first_s = link.full_dump("the first control dump")
    require_substantive(first, "taken as the first control")
    print(f"     {first.message_count} messages in {first_s:.2f}s — "
          f"{first.preset_name!r}")

    second, _, second_s = link.full_dump("the second control dump")
    require_substantive(second, "taken as the second control")
    print(f"     {second.message_count} messages in {second_s:.2f}s\n")

    # DELIBERATELY COMPARED WITH NOTHING EXCLUDED. `wrote_nothing` exists to
    # hide the volatile CCs; here they are the entire measurement.
    everything = []
    for cc in sorted(set(first.ch1_cc) | set(second.ch1_cc)):
        if first.ch1_cc.get(cc) != second.ch1_cc.get(cc):
            everything.append(f"ch1 cc{cc}: {first.ch1_cc.get(cc)} -> "
                              f"{second.ch1_cc.get(cc)}")
    for cc in sorted(set(first.ch16_cc) | set(second.ch16_cc)):
        if first.ch16_cc.get(cc) != second.ch16_cc.get(cc):
            everything.append(f"ch16 cc{cc}: {first.ch16_cc.get(cc)} -> "
                              f"{second.ch16_cc.get(cc)}")
    for poke in sorted(set(first.matrix) | set(second.matrix)):
        if first.matrix.get(poke) != second.matrix.get(poke):
            everything.append(f"stream20 id{poke}: {first.matrix.get(poke)} "
                              f"-> {second.matrix.get(poke)}")

    if not everything:
        print("  NOTHING MOVED between two untouched dumps. Any difference")
        print("  `text` reports is therefore attributable to the request.")
        return 0

    print("  What moves on its own, with no question asked:")
    for line in everything:
        print(f"    {line}")
    print("\n  These are the FLOOR. A difference `text` reports that is not in")
    print("  this list is the only thing that could be a write; one that IS in")
    print("  this list says nothing about the request at all.")
    print("\n  Anything here that `wrote_nothing` does not already exclude")
    print("  should be added to VOLATILE_CH1 / VOLATILE_CH16, with this run")
    print("  quoted as the reason.")
    return 0


# ── text: the experiment ──────────────────────────────────────────────────────

def cmd_text(link: Link, args) -> int:
    """`ccTask` 22 — the control text alone. Sends 3 requests, writes nothing."""
    print("  1. BASELINE — a full configuration, so there is something to "
          "compare against")
    before, _before_raw, before_s = link.full_dump("the baseline dump")
    require_substantive(before, "taken as the baseline")
    print(f"     {before.message_count} messages in {before_s:.2f}s — "
          f"{before.preset_name!r}, {before.identity or 'no identity stated'}")
    print(f"     control text: {before.control_text!r}\n")

    print("  2. THE QUESTION — one message, ch16 cc109 = 22 (contTxtToMidi)")
    reply, reply_s = link.ask(haken.request_control_text(),
                              "the contTxtToMidi request",
                              PARTIAL_TIMEOUT, PARTIAL_QUIET)
    partial = decode(reply)
    print(f"     {len(reply)} messages in {reply_s:.2f}s")
    if reply:
        print(f"     shape       : {shape(reply)}")
        print(f"     streams     : {sorted(partial.streams_seen) or 'none'}")
        print(f"     preset name : {partial.preset_name!r}")
        print(f"     control text: {partial.control_text!r}")
    print()

    print("  3. AFTER — a second full configuration, to prove the question "
          "wrote nothing")
    after, _, after_s = link.full_dump("the confirming dump")
    require_substantive(after, "taken after the request")
    print(f"     {after.message_count} messages in {after_s:.2f}s")
    changed = wrote_nothing(before, after)
    if changed:
        print("     THE INSTRUMENT CHANGED across the request:")
        for line in changed:
            print(f"       {line}")
    else:
        print("     nothing changed — the request is a read, as the header's "
              "`rx:` implies")
    print()

    # ── The verdict ──────────────────────────────────────────────────────
    print("  " + "=" * 68)
    if not reply:
        print("\n  NO REPLY. ccTask 22 drew SILENCE from this instrument.\n")
        print("  That is a RESULT and it is worth writing down: the header")
        print("  documents `contTxtToMidi` at 10.36, this unit reports")
        print(f"  {before.firmware_text or 'an unstated firmware'}, and the "
              "device ignores it. \"The header")
        print("  documents it\" and \"the device does it\" are different claims")
        print("  and this is the second time that gap has cost this project a")
        print("  run — the first was the editor handshake.")
        print("\n  The full dump answered twice in the same session, so this is")
        print("  not a menu setting and not a dead port.")
        report_silence_scope(link)
        print("\n  Record it in docs/OSMOSE_MIDI_PROTOCOL.md and in CLAUDE.md.")
        return 3

    if not partial.control_text:
        print("\n  IT ANSWERED, AND SAID NO CONTROL TEXT.")
        print(f"  {len(reply)} messages came back carrying streams "
              f"{sorted(partial.streams_seen) or 'none'}.")
        print("  Something is listening on task 22; what it sends is not "
              "s_ConText.")
        print("  Record the shape line above — it is the whole of what is "
              "known.")
        return 3

    result = compare(before.control_text, partial.control_text)
    print()
    for line in describe(result):
        print(line)
    print()

    if result.verdict == CONTRADICTS:
        return 4

    saving = before.message_count / max(len(reply), 1)
    if result.complete:
        print(f"  THERE IS A PARTIAL DUMP. {len(reply)} messages against "
              f"{before.message_count} — {saving:.0f}x fewer —")
        print(f"  and {reply_s:.2f}s against {before_s:.2f}s.")
        print("\n  What this makes reconsiderable, and NONE OF IT IS DONE HERE:")
        print("    * the idle poll, which asks for ~605 messages every ten "
              "seconds")
        print("    * the recall seed, for the name, labels, tags and author")
        print("    * the scanner's cost per slot")
        print("  What it does NOT reach, and this is unchanged: the matrix, the")
        print("  patch points, the values and the ten stream-20 pokes. The")
        print("  database of whole dumps exists for those and still does.")
    else:
        print(f"  IT ANSWERS, PARTIALLY. {len(reply)} messages, and the text is")
        print("  a strict SUBSET of the configuration's.")
        print("\n  That is the announcement's shape, and the announcement is")
        print("  this project's most expensive bug — it passed every guard")
        print("  written as \"did it tell us the text?\" while holding almost")
        print("  nothing. Anything built on task 22 must guard on the FACETS")
        print("  above and never on \"a stream 1 arrived\".")
    print("\n  Record this in docs/OSMOSE_MIDI_PROTOCOL.md and CLAUDE.md, and")
    print("  strike through the \"there is no partial dump\" wording rather "
          "than\n  deleting it.")
    return 0


# ── analysis: ccTask 50 ───────────────────────────────────────────────────────

def cmd_analysis(link: Link, args) -> int:
    """`ccTask` 50, `anlysToMidi`. One message, writes nothing.

    EXPECTED TO BE DULL, AND WORTH RUNNING ANYWAY. `sysToMidi` is already known
    to answer on this instrument with analysis slots that are all empty, so an
    empty list here would agree with that. The fact being established is
    narrower and is not about the contents: does task 50 produce a reply at
    ALL? "Answered with nothing" and "ignored" are different facts about the
    firmware, and only the first says the task number is live.
    """
    print("  ccTask 50 — anlysToMidi, \"request analysis names (subset of "
          "userToMidi)\"\n")
    reply, elapsed = link.ask(haken.task(haken.Task.ANLYS_TO_MIDI),
                              "the anlysToMidi request",
                              PARTIAL_TIMEOUT, PARTIAL_QUIET)
    dump = decode(reply)
    print(f"  {len(reply)} messages in {elapsed:.2f}s")
    if not reply:
        print("\n  NO REPLY. Task 50 is not implemented on this firmware, or "
              "not on this")
        print("  hardware. Record it — a proven no costs the same to write "
              "down as a yes.")
        report_silence_scope(link)
        return 3
    print(f"  shape   : {shape(reply)}")
    print(f"  streams : {sorted(dump.streams_seen) or 'none'}")

    # `wire/dump.decode` accumulates ASCII for s_Name and s_ConText only, so a
    # reply made entirely of stream 27 decodes to an empty Dump and reads as
    # "it said nothing". It said plenty; nothing was listening.
    names = ascii_streams(reply, int(haken.Stream.ANLYS_NAME))
    # A BLANK SLOT IS A SPACE, NOT AN EMPTY STRING — measured, 2026-08-02: all
    # forty came back as `' '`. Testing truthiness alone would report forty
    # named analyses, which is the opposite of the finding.
    filled = [n for n in names if n.strip()]
    print(f"  s_AnlysName (27): {len(names)} slots, {len(filled)} named")
    for name in filled:
        print(f"      {name!r}")
    if not filled:
        print("      ...all blank — each slot is a single space.")
    print("\n  It ANSWERED, which is the fact being established — an ignored")
    print("  task and one that replies with an empty list look nothing alike.")
    print("  What it brackets is the analysis slots, and `CLAUDE.md` already")
    print("  records those as empty on this instrument via `sysToMidi`. This")
    print("  reaches them directly and agrees.")
    return 0


def ascii_streams(messages: list, stream: int) -> list:
    """Every run of ASCII carried by one stream, in order.

    A LIST AND NOT ONE STRING, because the device brackets each name with its
    own `ccStream`/`s_StreamEnd` pair — so the boundaries are the whole of the
    information about how many slots there are, and joining them would report
    sixty empty slots as one empty string.
    """
    out, current, open_ = [], [], False
    for message in messages:
        if (message.type == "control_change"
                and getattr(message, "channel", None) == haken.CH_CONFIG
                and message.control == int(haken.CC.STREAM)):
            if open_:
                out.append(bytes(current).rstrip(b"\x00")
                           .decode("ascii", errors="replace"))
                current = []
            open_ = message.value == stream
        elif (open_ and message.type == "polytouch"
                and message.channel == haken.CH_CONFIG):
            current.extend((message.note, message.value))
    if open_:
        out.append(bytes(current).rstrip(b"\x00").decode("ascii", errors="replace"))
    return out


# ── preset: ccTask 52/53 — THE ONE THAT MUTATES ───────────────────────────────

def cmd_preset(link: Link, args) -> int:
    """`incPreset` then `decPreset`. CHANGES THE LOADED PRESET, then puts it back.

    THE HAZARD HERE IS NOT THE MESSAGE, IT IS THE WINDOW IT OPENS. One CC is
    one CC; what follows it is a ~1.4 s preset load, and transmitting into one
    of those is the documented way to make this instrument need a reboot. So
    every step waits for the wire to be quiet again before the next thing goes
    out, and a step that never sees quiet aborts the run rather than pressing
    on — which may leave the instrument on the WRONG PRESET, and the script
    says so in as many words rather than exiting 0.
    """
    print("  0. WHERE WE ARE — the preset to come back to")
    home, _, _ = link.full_dump("the opening dump")
    require_substantive(home, "taken before anything moved")
    print(f"     {home.preset_name!r}\n")

    moved = False
    try:
        print("  1. incPreset (ccTask 53) — one message, then SILENCE until "
              "the load ends")
        link.require_quiet("incPreset")
        link.drain()
        link.send(haken.task(haken.Task.INC_PRESET))
        moved = True
        volunteered = link.collect(LOAD_TIMEOUT, LOAD_QUIET)
        # The device volunteers an announcement and then a configuration if
        # ConfigToMidi is on. Decode the lot: what is wanted is the NAME, and
        # the last burst is the one that carries a whole one.
        landed = decode(volunteered)
        print(f"     {len(volunteered)} messages volunteered")

        # SILENCE IS NOT AN ANSWER ABOUT WHERE THE INSTRUMENT IS. Reading "no
        # dump arrived" as "the preset did not change" would rest on
        # ConfigToMidi being set — which is a stream-20 flag somebody can turn
        # off, not a firmware constant — and on incPreset provoking the same
        # auto-announce a recall does, which is precisely what this run is
        # trying to find out. This project's own rule: ALWAYS CONFIRM THE
        # STIMULUS OCCURRED BEFORE CONCLUDING FROM SILENCE. So if the burst did
        # not name a preset, ASK.
        name_now = landed.preset_name
        if not name_now:
            print("     ...which named no preset. Asking, rather than assuming.")
            confirm, _, _ = link.full_dump("confirming where incPreset landed")
            require_substantive(confirm, "taken to locate the instrument")
            name_now = confirm.preset_name
        print(f"     now on {name_now!r}")

        if name_now == home.preset_name:
            # CONFIRMED BY A DUMP, not inferred from quiet — and therefore the
            # one case where it is safe to stop. AND WE MUST NOT SEND decPreset
            # HERE: if incPreset did nothing but decPreset works, the inverse
            # would move the instrument BACKWARDS off a preset it never left.
            moved = False
            print("\n     THE PRESET DID NOT CHANGE, and a dump says so rather")
            print("     than the wire having been quiet. Either ccTask 53 is")
            print("     not implemented on this firmware, or the neighbouring")
            print("     sysPreset shares a name with this one.")
            print("\n     decPreset is NOT sent — if 53 did nothing and 52")
            print("     works, the 'inverse' would move the instrument off a")
            print("     preset it never left. Recorded as inconclusive.")
            return 3

        print("\n  2. decPreset (ccTask 52) — the inverse, to put it back")
        link.require_quiet("decPreset")
        link.drain()
        link.send(haken.task(haken.Task.DEC_PRESET))
        back = decode(link.collect(LOAD_TIMEOUT, LOAD_QUIET))
        back_name = back.preset_name
        if not back_name:
            confirm, _, _ = link.full_dump("confirming where decPreset landed")
            back_name = confirm.preset_name
        print(f"     now on {back_name!r}")
        if back_name == home.preset_name:
            moved = False
            print("\n     RESTORED. The pair is symmetric on this instrument.")
        else:
            print(f"\n     NOT RESTORED — expected {home.preset_name!r}.")
    finally:
        if moved:
            print("\n  " + "!" * 66)
            print("  THE INSTRUMENT IS NOT WHERE IT STARTED.")
            print(f"  It was on {home.preset_name!r}. Recall that by hand from "
                  "the Osmose's")
            print("  own browser, or from the panel. Nothing here can address "
                  "it — a")
            print("  dump does not say which slot it came from, which is why "
                  "the")
            print("  preset database exists.")
            print("  " + "!" * 66)
    return 0


# ══ Entry ═════════════════════════════════════════════════════════════════════

def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command",
                        choices=["verify", "control", "text", "analysis",
                                 "preset"])
    parser.add_argument("captures", nargs="*",
                        help="verify: captures to read (default: the corpus)")
    parser.add_argument("--yes-change-the-preset", action="store_true",
                        help="preset: required. It loads a different preset.")
    args = parser.parse_args()

    if args.command == "verify":
        return cmd_verify(args)

    # THE OPT-IN IS CHECKED BEFORE ANYTHING IS OPENED OR LOCKED. It lived
    # inside `cmd_preset` and therefore ran after the port was open and
    # SCAN_LOCK was written — harmless, since nothing had been sent, and still
    # wrong in the direction that matters: a refusal should cost the instrument
    # nothing at all, and taking the lock suppresses the panel's idle poll for
    # a run that was never going to happen.
    if args.command == "preset" and not args.yes_change_the_preset:
        print("this CHANGES WHICH PRESET IS LOADED on a working instrument.",
              file=sys.stderr)
        print("Re-run with --yes-change-the-preset if that is what you want.\n",
              file=sys.stderr)
        print("It sends incPreset, waits for the load to finish, asks the "
              "device where it", file=sys.stderr)
        print("landed, sends decPreset, and checks the original name came "
              "back. If it did", file=sys.stderr)
        print("not, it says so loudly — nothing here can recall a slot, "
              "because a dump does", file=sys.stderr)
        print("not say which slot it came from.", file=sys.stderr)
        return 2

    if SCAN_LOCK.exists():
        print(f"{SCAN_LOCK} exists — something else is driving the Osmose.",
              file=sys.stderr)
        print("  Two clients interleaving requests corrupts both captures. "
              "Remove it if stale.", file=sys.stderr)
        return 2

    link = Link()          # ...which announces both wires as it opens them
    SCAN_LOCK.write_text(f"{os.getpid()}\n")
    print(f"  lock: {SCAN_LOCK} held — the panel's idle poll will hold off\n")
    try:
        if args.command == "control":
            return cmd_control(link, args)
        if args.command == "text":
            return cmd_text(link, args)
        if args.command == "analysis":
            return cmd_analysis(link, args)
        return cmd_preset(link, args)
    except Refused as refusal:
        print(f"\nREFUSED: {refusal}", file=sys.stderr)
        return 5
    finally:
        print(f"\n  {link.sent} messages sent in total.")
        link.close()
        SCAN_LOCK.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
