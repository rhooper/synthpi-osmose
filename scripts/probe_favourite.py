#!/usr/bin/env python3
"""Does the Osmose's OWN favourite reach the wire? Nobody has ever asked it.

    python3 scripts/probe_favourite.py verify   # NO HARDWARE, NO PORT
    python3 scripts/probe_favourite.py control  # the session floor, alone
    python3 scripts/probe_favourite.py watch    # THE EXPERIMENT. Needs a person.

`watch` sends nothing but configuration-dump requests. No poke, no program
change, no `ccMatVal`, and — checked at the point of transmission rather than
merely intended — never CC 117, the DSP ping that silently disables `haken
local control`.


THE QUESTION. The panel keeps its own favourites, in our database; the
instrument keeps its own, on its front panel; the two do not sync, and nobody
has established whether they *could*. If the Osmose transmits anything at all
when a preset is favourited, the surface could follow it — and if it does not,
the two lists are permanently separate and the interface has to stop implying
otherwise.

THE OFFLINE HALF IS DONE AND IT CAME OUT INCONCLUSIVE ON PURPOSE. Two searches,
both negative, neither of them evidence:

  * `HakenMidi.h` has no favourites concept at all. Not a task, not a stream,
    not an id.
  * All 529 vendor Osmose factory presets carry exactly three control-text
    fields — `C=` tags, `i=`..`vi=` macro names, `A=` author. No fourth field of
    any kind.

**NEITHER IS EVIDENCE ABOUT THIS INSTRUMENT, and that is the trap that has
caught this project twice.** Favourites are Expressive E's feature, and
Expressive E's extensions do not appear in Haken's material: the `OG`, `TO`,
`SC` and `BF` tag codes are in Haken's own shipped presets and in neither of
Haken's own tables. The Continuum handshake was the same shape — silence from a
document about a DIFFERENT INSTRUMENT, read as silence about this one. So the
honest form of the offline result is *"the vendor's material does not mention
it"*, never *"the protocol has no such concept"*.

Only the wire can settle it, and settling it costs one button press.


HOW IT IS SETTLED, AND WHY EACH PHASE IS THERE.

  0. THE SESSION FLOOR. Three full configurations back to back, with nothing
     sent between them and nobody touching anything. Whatever moves across
     those moved for reasons that have nothing to do with any stimulus, and it
     is subtracted from everything below.

     THE FLOOR HAS TO BE MEASURED IN THIS SESSION AND NOT CARRIED OVER. That is
     not a precaution, it is a finding: `ccLoopDetect` is documented in this
     project's notes as the one CC that differs between any two dumps, and it is
     documented on CHANNEL 1 — a dump carries the same number on channel 16 as
     well, which nothing had looked at, and a probe reading it as a write
     reported exactly that. Driving this file's differ over the committed
     captures turns up a THIRD one nobody has written down anywhere: `ch1 cc120`
     — all-sound-off, which follows a recall — is present in one burst and
     absent in the next, so a differ carrying `probe_partial_dump.py`'s
     exclusion list would report it as something the favourite did.
     `tests/test_favourite.py` pins that.

  1. THE PRESS. The operator favourites the loaded preset on the instrument's
     own front panel. The probe listens through the wait — if the device
     VOLUNTEERS anything, that is the answer arriving unprompted — and then
     takes another configuration and diffs it against the last control dump.

  2a. IF SOMETHING MOVED: UN-FAVOURITE IT. A favourite is a toggle, so it is
      its own inverse, and the same keys returning to the same values is a far
      stronger result than one diff — a key that merely moves occasionally
      cannot produce a clean reversal on demand. `reverses()` is that check.

  2b. IF NOTHING MOVED: PROVE THE PIPELINE CAN SEE ANYTHING AT ALL. The
      operator moves one macro encoder on the instrument, and the probe diffs
      again. **This exonerates the DIFF, not the FINGER** — it shows that a
      front-panel action reaches this comparison, which is a different claim
      from "you pressed the right button". The probe also asks the operator
      whether the instrument's own display shows the preset as favourited, and
      records the answer, because that is the only confirmation of the stimulus
      that exists.

      This step MOVES A PARAMETER of the loaded sound. It is undone by recalling
      the preset on the front panel, and this probe recalls nothing.


WHAT IT PROVES, AND WHAT IT CANNOT.

  A CHANGE THAT REVERSES is close to proof: a field of the configuration
  follows the favourite state in both directions, on demand, above a floor
  measured minutes earlier.

  SILENCE IS NEVER PROOF ON ITS OWN. `ALWAYS CONFIRM THE STIMULUS OCCURRED
  BEFORE CONCLUDING FROM SILENCE` — two of this project's wrong conclusions came
  from watch windows in which nothing happened. Two dumps that are identical
  mean EITHER the favourite does not reach the engine OR the button was not
  pressed, and nothing in a MIDI stream distinguishes those. The positive
  control narrows it to the second, the operator's confirmation narrows it
  further, and neither closes it.

  AND SILENCE IS ONLY EVER ABOUT WHAT A DUMP CARRIES. A configuration is the
  widest statement this instrument makes and it is not everything: if the
  favourite lives on the Osmose mainboard rather than in the EaganMatrix DSP —
  which is where the preset browser, the arpeggiator and every other Tier C
  feature live — then no configuration would ever mention it and this probe
  would be right and useless. That is the likeliest shape of a negative result
  and it should be reported as *"it is not in the configuration"* rather than
  *"it is not on the wire"*.

  AND IT IS ONLY ABOUT THE WIRES THAT WERE OPEN. **THIS PROBE LISTENED ON THE
  HAKEN PORT ALONE UNTIL 2026-08-03, WHICH MADE ITS OWN NEGATIVE WEAKER THAN IT
  READ.** Every configuration request goes to the Haken port and every reply to
  one comes back there — that part was never in doubt. The part that was is
  step 1, where the window is opened by a FINGER ON THE FRONT PANEL and the
  device chooses the wire: a burst volunteered on the play port would have
  arrived on a wire nobody had opened, and there is nothing in a MIDI stream
  that distinguishes that from the instrument saying nothing at all.

  It is not a hypothetical distinction on this instrument. The two ports are
  not two views of one device — measured, four captures on 2026-08-02, the
  Haken wire sends the keybed at a fixed velocity of 127 and carries
  `ccFracXYZ` where the play wire sends real velocity and no fraction at all,
  and NEITHER IS A SUPERSET OF THE OTHER. So the play port is opened for
  LISTENING now, never sent to, and the verdict says which of the two silences
  it found: *nothing on either wire*, or *nothing on the one wire that was
  open* when the play port could not be found.


PRECONDITIONS.

  * `usb haken mode` must be `2/3 note & matrix`. At `3/3 disabled` the device
    answers nothing at all — no error, an empty capture, and a "the favourite
    does not reach the wire" conclusion that is about a menu.
  * SCAN_LOCK is taken for the whole run, so the panel app may keep running:
    both its idle poll and its CC sweep refuse while it exists
    (`engine._may_poll`). That is the only thing keeping its ten-second dump out
    of the middle of a measurement.
  * `watch` needs a terminal — it stops and waits for a person.

Created 2026-08-02 for `docs/WHAT_IS_ADJUSTABLE.md` §10 question 8.
"""

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import Dump, decode  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN, OSMOSE_KEYS  # noqa: E402

#: The lock the app and the scanner honour (`engine._may_poll`).
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

#: Where the committed captures live. `verify` needs no hardware and no network.
CORPUS = ROOT / "tests" / "fixtures" / "corpus"

# ── Windows ───────────────────────────────────────────────────────────────────

#: How quiet the wire must be before anything is transmitted, and how long to
#: wait for that. THE WIRE GOING QUIET IS THE PRECONDITION FOR SENDING AT ALL.
#: A caller that never sees quiet sends NOTHING; a wasted run is the correct
#: outcome and there is no version of this worth forcing.
QUIET_NEEDED = 0.6
QUIET_PATIENCE = 25.0

#: A full configuration is ~660 messages over ~1.4 s. Generous, so a slow answer
#: is not recorded as no answer.
DUMP_TIMEOUT = 12.0
DUMP_QUIET = 1.0

#: How long to keep listening after the operator says they have done something,
#: for a burst the device volunteered while we were waiting on the keyboard.
VOLUNTEERED_TIMEOUT = 4.0
VOLUNTEERED_QUIET = 0.8

#: How many configurations the floor is measured from. Three gives two pairs,
#: which is what catches a key that moves only sometimes — `ch1 cc120` is
#: exactly that shape.
FLOOR_DUMPS = 3


# ══ What a dump says that moves on its own ════════════════════════════════════
#
# A STARTING POINT AND EXPLICITLY NOT THE FLOOR. Everything here is excluded
# unconditionally because it is KNOWN to move; the floor is measured on top, in
# the same session, because this list has been wrong twice.
#
#   ch1 82 / ch16 82   ccLoopDetect, the device's own MIDI-loop probe. Both
#                      channels: this project's notes record "CC 82" without a
#                      channel and a probe reading the channel-16 one as a write
#                      is how that was found. It carries a fresh value in
#                      essentially every dump — but only ESSENTIALLY, since it
#                      is one of 128 values and two dumps can coincide, which is
#                      the reason it is named here as well as measured.
#   ch16 114           the DSP load meter — three values inside one burst.
#   ch16 109           ccTask itself: the device reports tasks back, so our own
#                      request can appear in the dump that follows it.
#
# ch16 111 IS DELIBERATELY NOT HERE, and it is the one exclusion that could hide
# the answer. This project's notes call it "the unidentified ~10 s heartbeat";
# the vendor header calls it `ccEdState` — "Continuum state info (to Editor)",
# whose low four bits are an LED colour. It moves on its own, so a measured
# floor swallows it and the diff can never attribute it to anything.
#
# AND IT IS NOT A CONSTANT PING. Measured off the committed captures: it carries
# 1 (`ledBlue`) throughout, and exactly one 6 (`ledYellow`) inside every burst
# that contains a PRESET LOAD — six bursts, six sixes, none anywhere else. So it
# is a live state broadcast that already reflects something the instrument is
# doing, which is what makes it the most plausible carrier in this protocol for
# a front-panel state, and what makes dropping it the exclusion most likely to
# hide the answer. It is therefore reported separately, by VALUE, rather than
# diffed: see `state_values`. `tests/test_favourite.py` pins the two values.
KNOWN_VOLATILE = frozenset({
    f"ch1 cc{int(haken.CC.LOOP_DETECT)}",
    f"ch16 cc{int(haken.CC.LOOP_DETECT)}",
    "ch16 cc114",
    f"ch16 cc{int(haken.CC.TASK)}",
})

#: `ccEdState`, the state broadcast — watched by value rather than diffed.
CC_ED_STATE = 111


# ══ The comparison — pure, and exercised offline before any port is opened ════

#: Fields of `Dump` that `flatten` deliberately does not compare, and why.
#: `test_favourite.py` asserts that this list plus what `flatten` produces
#: accounts for EVERY field, so a field added to `Dump` cannot become invisible
#: to this differ in silence.
NOT_STATE = {
    "complete",       # whether the terminator arrived — about the capture
    "message_count",  # ...and so is this; a keyboard interleaves into a dump
    "terminators",    # how many terminators — a fault detector, not a value
    "raw",            # the bytes the rest was made from
    "dsp_usage",      # the DSP load — a measurement of the moment, and it
                      # drifts a unit or two between any two recalls the way
                      # ccLoopDetect does. The ch16 cc114 survivor still
                      # appears via ch16_cc when a burst carries the trio, so
                      # a favourite hiding THERE would not be invisible.
}


def flatten(dump: Dump) -> dict:
    """EVERY state-bearing field of a dump, as one flat dict of comparables.

    ONE FLAT NAMESPACE ON PURPOSE. `watch_changes.py` compares `ch1_cc`, the
    matrix, the formula, the control text and the name — five of the eleven
    fields a `Dump` carries — which is the right five for the question it asks
    and is not "diff every field". A favourite could plausibly land in a stream
    nobody here has thought about, so the only safe shape is to compare
    everything and then subtract what is known to move.

    The values are plain tuples and strings rather than the objects themselves,
    so that a difference PRINTS as something a person can read.
    """
    flat: dict = {
        "name": dump.preset_name,
        "control text": dump.control_text,
        # A favourite that opened a stream nobody has seen would show up here
        # and nowhere else.
        "streams": tuple(sorted(int(s) for s in dump.streams_seen)),
    }
    for cc, value in dump.ch1_cc.items():
        flat[f"ch1 cc{cc}"] = value
    for cc, value in dump.ch16_cc.items():
        flat[f"ch16 cc{cc}"] = value
    for poke, value in dump.matrix.items():
        flat[f"stream20 id{poke}"] = value
    for poke, value in dump.formula.items():
        flat[f"formula id{poke}"] = value
    for selector, entries in dump.formulas.items():
        for poke, value in entries.items():
            flat[f"formula[{selector}] id{poke}"] = value
    for (row, col), cell in dump.cells.items():
        flat[f"cell {row},{col}"] = (cell.value, cell.muted,
                                     cell.dec_hi, cell.dec_lo)
    for number, value in dump.macros.items():
        flat[f"macro {number}"] = value
    for (prefix, cc), value in dump.macro_lsb.items():
        flat[f"macro frac {prefix},{cc}"] = value
    return flat


def differences(before: Dump, after: Dump) -> dict:
    """Every key that differs, `key -> (before, after)`. NOTHING EXCLUDED.

    A key present in one dump and absent from the other counts, with `None` on
    the missing side — `ch1 cc120` behaves exactly that way between a
    recall-driven burst and the solicited dump after it, and reading absence as
    "unchanged" would have hidden it.
    """
    first, second = flatten(before), flatten(after)
    return {key: (first.get(key), second.get(key))
            for key in sorted(set(first) | set(second))
            if first.get(key) != second.get(key)}


def measure_floor(dumps: list) -> set:
    """The keys that move with NOTHING asked. The union over consecutive pairs.

    A UNION AND NOT AN INTERSECTION. A key that moved in one pair and not the
    next still moved for reasons unconnected to any stimulus, and attributing it
    to the stimulus later is exactly the fault this exists to prevent. The cost
    is that a floor can swallow a real answer, which is why it is measured from
    as few dumps as will do the job and printed in full.
    """
    floor: set = set()
    for first, second in pairwise(dumps):
        floor |= set(differences(first, second))
    return floor


def attributable(before: Dump, after: Dump, floor) -> dict:
    """What changed that the floor and the known-volatile list do not explain.

    This is the only thing in the script that may be read as a result.
    """
    return {key: pair for key, pair in differences(before, after).items()
            if key not in floor and key not in KNOWN_VOLATILE}


def reverses(forward: dict, backward: dict) -> bool:
    """Did the second run undo exactly what the first one did?

    THE STRONGEST THING THIS PROBE CAN OBSERVE. A favourite is a toggle, so it
    is its own inverse, and a field that follows it must go back when it is
    pressed again — same keys, same values, the other way round. A key that
    merely moves from time to time cannot produce that on demand, which is what
    separates a real finding from a floor this session happened to under-sample.

    Empty in, False out: nothing reversing nothing is not a confirmation, it is
    the null result wearing the right shape.
    """
    if not forward or set(forward) != set(backward):
        return False
    # `(now, was)` and not `(was, now)`. The backward run STARTS where the
    # forward one ended, so the pair is inverted; comparing them the other way
    # round is True only for a key that did not move at all, which `differences`
    # never emits — so the mistake reads as "nothing ever reverses" rather than
    # as a crash. It shipped that way for one test run.
    return all(backward[key] == (now, was) for key, (was, now) in forward.items())


def state_values(messages: list) -> list:
    """Every `ccEdState` (ch16 CC 111) value in a capture, in order.

    NOT last-wins, which is what a `Dump` gives — the state broadcast is a
    stream of readings and a dump keeps only the final one, so a value that
    appeared once in the middle is invisible there. Watched separately from the
    diff because the heartbeat rides on the same number: any measured floor
    swallows it, and it is the single most plausible carrier for a front-panel
    state this protocol has.
    """
    return [message.value for message in messages
            if message.type == "control_change"
            and getattr(message, "channel", None) == haken.CH_CONFIG
            and message.control == CC_ED_STATE]


def substantive(dump: Dump) -> bool:
    """Did this burst describe a configuration, or merely announce a preset?

    A ~20-message announcement carries `s_Name` and a truncated `s_ConText` and
    no `s_Mat_Poke` at all. Diffing one against a configuration reports seventy
    stream-20 ids and every patch point as having vanished — a large, confident,
    entirely spurious result, and precisely the shape somebody would read as
    "the favourite touched everything".
    """
    return int(haken.Stream.MAT_POKE) in dump.streams_seen


# ══ The verdict ═══════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class Outcome:
    """What the run established, and what it explicitly did not."""

    state: str          # REACHES / DOES_NOT_REACH / INCONCLUSIVE
    detail: str
    notes: list = field(default_factory=list)


def verdict(*, changes: dict, reversed_cleanly: bool | None,
            control_ran: bool, control_changes: dict,
            operator_confirmed: bool | None,
            volunteered: int,
            volunteered_play: int = 0,
            play_wire_open: bool | None = None) -> Outcome:
    """Judge one `watch` run. PURE, and the part that can be silently wrong.

    THE ORDER MATTERS. The operator's own confirmation is consulted FIRST,
    because a run in which the button was not pressed says nothing whatsoever
    about the instrument and every reading below it would be a reading of the
    wrong experiment.

    `play_wire_open` IS THE SCOPE OF EVERY SILENCE BELOW, and it has three
    values on purpose. True is "nothing arrived on EITHER wire"; False is
    "nothing arrived on the ONE wire that was open", which is a smaller claim;
    and None is a caller that did not say, which is smaller still and must not
    read like either of the other two. The state is the same in all three cases
    — what the run measured did not change — but the sentence it earns is not,
    and this probe's entire product is that sentence.
    """
    notes = []
    if volunteered:
        notes.append(
            f"the device VOLUNTEERED {volunteered} messages during the press — "
            f"it transmitted something, whatever the diff below says.")
    if volunteered_play:
        notes.append(
            f"...and {volunteered_play} of them arrived ON THE PLAY PORT, "
            f"which this probe did not open before 2026-08-03. A run made "
            f"then would have reported that wire's traffic as silence.")

    if operator_confirmed is False:
        return Outcome(
            "INCONCLUSIVE",
            "the operator says the instrument does NOT show the preset as "
            "favourited, so the stimulus did not occur. Nothing here is about "
            "favourites.", notes)

    if changes:
        if reversed_cleanly is True:
            return Outcome(
                "REACHES",
                f"{len(changes)} field(s) moved on the press and moved BACK on "
                f"the un-press. A configuration field follows the favourite "
                f"state in both directions.", notes)
        if reversed_cleanly is False:
            notes.append(
                "...but the un-press did NOT undo it. A toggle is its own "
                "inverse, so this is more likely a floor this session "
                "under-sampled than a favourite flag. Re-run `control`.")
            return Outcome(
                "INCONCLUSIVE",
                f"{len(changes)} field(s) moved on the press and did not "
                f"return.", notes)
        return Outcome(
            "INCONCLUSIVE",
            f"{len(changes)} field(s) moved on the press and the reversal was "
            f"not run, so nothing separates them from a floor this session "
            f"under-sampled.", notes)

    # ── Everything below here is a claim about a SILENCE, so it says which ──
    if play_wire_open is True:
        notes.append(
            "NOTHING ARRIVED ON EITHER WIRE. The play port was open and "
            "listening for the whole run, so this silence is the instrument's "
            "rather than the listener's.")
    elif play_wire_open is False:
        notes.append(
            "THIS SILENCE IS ABOUT ONE WIRE. The play port could not be "
            "found, so anything the instrument volunteered there arrived where "
            "nobody was listening — which is indistinguishable from its saying "
            "nothing. Plug it in and re-run before quoting the negative.")
    else:
        notes.append(
            "THE SCOPE OF THIS SILENCE IS UNSTATED — the run did not say "
            "whether the play port was open, so read it as one wire until "
            "something says otherwise.")

    if not control_ran:
        return Outcome(
            "INCONCLUSIVE",
            "nothing moved — but EITHER the favourite does not reach the "
            "engine OR the button was not pressed, and no positive control was "
            "run to tell those apart.", notes)
    if not control_changes:
        return Outcome(
            "INCONCLUSIVE",
            "nothing moved on the press AND nothing moved on the positive "
            "control either. This comparison did not see a front-panel action "
            "it was told to expect, so it says nothing about favourites.",
            notes)

    notes.append(
        "The positive control exonerates the DIFF, not the FINGER: it shows a "
        "front-panel action reaches this comparison, which is a different "
        "claim from 'the right button was pressed'.")
    if operator_confirmed:
        notes.append(
            "The operator confirms the instrument's own display shows the "
            "preset as favourited, which is the only confirmation of the "
            "stimulus that exists.")
    notes.append(
        "AND IT IS ONLY ABOUT WHAT A CONFIGURATION CARRIES. If the favourite "
        "lives on the Osmose mainboard rather than in the EaganMatrix DSP — "
        "where the browser and every other Tier C feature live — no dump would "
        "ever mention it. Report this as 'it is not in the configuration', "
        "never as 'it is not on the wire'.")
    return Outcome(
        "DOES_NOT_REACH",
        f"nothing moved on the press, while {len(control_changes)} field(s) "
        f"moved on the positive control in the same session with the same "
        f"floor subtracted.", notes)


# ══ Reading the committed captures — still no hardware ════════════════════════

def bursts(path: Path) -> list:
    """Split a committed capture into its bursts and decode each.

    SPLIT ON THE TERMINATOR, NOT ON THE TIME GAP, and the choice is
    load-bearing rather than a style. `tests/corpus.py` splits on a 0.4 s gap,
    which is right for asking what the instrument TRANSMITTED and wrong here:
    an announcement and the configuration behind it sometimes fall inside one
    gap, and the merged burst decodes as a perfectly healthy configuration with
    `terminators == 2`. Diffing one of those against a clean config reports a
    hundred and forty-six differences — the whole of one preset against another
    — and it looks exactly like a floor.

    Measured: with the gap splitter, four of the corpus's eight configuration
    bursts have two terminators, and `same_preset_config_pairs` picked one as a
    control. A channel-16 program change is what `Collector` closes on, so
    splitting there gives one statement per burst by construction.
    """
    raw = json.loads(path.read_text())
    rows = raw["messages"] if isinstance(raw, dict) else [[0.0, m] for m in raw]

    found, batch = [], []
    for _at, data in rows:
        try:
            message = mido.Message.from_bytes(bytes(data))
        except (ValueError, IndexError):
            continue
        batch.append(message)
        if message.type == "program_change" and message.channel == haken.CH_CONFIG:
            found.append(decode(batch))
            batch = []
    if batch:
        tail = decode(batch)
        # A handful of trailing messages after the last terminator is normal —
        # the heartbeat, an all-notes-off. Only keep a tail that said something.
        if tail.control_text or tail.preset_name:
            found.append(tail)
    return found


def same_preset_config_pairs(paths) -> list:
    """Every adjacent pair of CONFIGURATIONS of one preset the corpus holds.

    THE OFFLINE STAND-IN FOR `control`. Two configurations of the same preset,
    one after the other, with a scan doing nothing in between, is a recording of
    exactly what phase 0 measures — so the floor logic is exercised against the
    wire rather than against a belief about it.

    `terminators == 1` is required on both sides even though the splitter
    guarantees it, because that guarantee is the thing that would quietly stop
    being true if anybody changed the splitter. See `bursts`.
    """
    pairs = []
    for path in sorted(paths):
        found = bursts(path)
        for first, second in pairwise(found):
            if not (substantive(first) and substantive(second)):
                continue
            if first.terminators != 1 or second.terminators != 1:
                continue
            if first.preset_name and first.preset_name == second.preset_name:
                pairs.append((path.name, first, second))
    return pairs


def cmd_verify(args) -> int:
    """Exercise the differ against the committed captures. NO PORT."""
    paths = [Path(p) for p in args.captures] or sorted(CORPUS.glob("*.json"))
    print(f"  reading {len(paths)} capture(s) — no port, no network\n")

    pairs = same_preset_config_pairs(paths)
    if not pairs:
        print("  NO same-preset configuration pairs found. Every check below")
        print("  would pass vacuously, so this is a failure and not a result.",
              file=sys.stderr)
        return 1
    print(f"  {len(pairs)} pair(s) of back-to-back configurations of ONE preset:")
    for name, first, _ in pairs:
        print(f"    {name}  {first.preset_name!r}")

    print("\n  1. A dump against ITSELF must show nothing.")
    _, sample, _ = pairs[0]
    assert not differences(sample, sample), "a dump differs from itself"
    print("     ok")

    print("\n  2. Two untouched configurations of one preset — the FLOOR they")
    print("     measure, and what is left once it is subtracted.")
    everything: set = set()
    for name, first, second in pairs:
        floor = measure_floor([first, second])
        everything |= floor
        left = attributable(first, second, floor)
        print(f"     {first.preset_name!r:22} floor {sorted(floor)}")
        if left:
            print(f"       LEFT OVER: {left}", file=sys.stderr)
            return 1
    print("     nothing survives its own floor. ok")

    print("\n  3. What a CARRIED-OVER exclusion list would have missed.")
    carried = KNOWN_VOLATILE
    missed = sorted(everything - carried)
    print(f"     measured here : {sorted(everything)}")
    print(f"     known in advance: {sorted(carried)}")
    print(f"     WOULD HAVE BEEN REPORTED AS A RESULT: {missed or 'nothing'}")
    if missed:
        print("     ...which is why the floor is measured in the session that")
        print("     needs it, and never inherited.")

    print("\n  4. The differ must SEE a real change, or none of the above means")
    print("     anything.")
    presets = {}
    for _name, first, _second in pairs:
        presets.setdefault(first.preset_name, first)
    if len(presets) < 2:
        print("     only one preset in the pairs — cannot check.", file=sys.stderr)
        return 1
    (_, one), (_, other) = list(presets.items())[:2]
    # NO FLOOR SUBTRACTED. Here the volatile keys are a rounding error against
    # a whole preset, and passing an empty set says what is meant.
    across = attributable(one, other, set())
    print(f"     {one.preset_name!r} against {other.preset_name!r}: "
          f"{len(across)} field(s) differ")
    if len(across) < 10 or "name" not in across or "control text" not in across:
        print("     the differ is not seeing a real change.", file=sys.stderr)
        return 1
    print("     ...the name and the control text among them. ok")

    print("\n  5. An ANNOUNCEMENT must be refused rather than diffed.")
    stubs = [dump for path in paths for dump in bursts(path)
             if dump.preset_name and not substantive(dump)]
    if not stubs:
        print("     no announcement in these captures to check against.")
    else:
        assert not any(substantive(stub) for stub in stubs)
        print(f"     {len(stubs)} announcement burst(s), all refused. ok")

    print("\n  All checks passed. The differ subtracts a measured floor, sees a")
    print("  real change, and refuses a partial statement — so a run at the")
    print("  instrument contains exactly one new thing, the wire.")
    return 0


# ══ The instrument ════════════════════════════════════════════════════════════

class Refused(Exception):
    """Something was about to be sent that must not be."""


def refuse_if_dangerous(message: mido.Message) -> None:
    """The last check before a message reaches the wire. Raises `Refused`.

    A FUNCTION RATHER THAN THREE LINES INSIDE `Link.send`, so that it can be
    tested with no port open — which is the only way a guard like this ever gets
    tested at all.

    CC 117 is the DSP ping, and the Osmose silently disables `haken local
    control` when one arrives on Port 2. Nothing in this script builds one; the
    check is here because the class of fault is "a helper produced a message
    nobody looked at", and `haken.set_macro(46)` and `set_macro(88)` are two
    that do, blocked only by `router.py` — which a script talking to rtmidi
    directly does not go through.

    The channel is not consulted on purpose: the app's router blocks CC 117
    outbound on EVERY channel.
    """
    if (message.type == "control_change"
            and message.control == int(haken.CC.MACRO_46_88)):
        raise Refused(
            "CC 117 is the DSP ping. The Osmose silently disables "
            "`haken local control` when it arrives on Port 2. NOT SENT.")


class Link:
    """The Haken port, in and out — plus the play port, listening only.

    THE SECOND LISTENER IS NOT A COURTESY. This probe's whole result is a
    NEGATIVE: the favourite was pressed and the instrument said nothing. A
    reply arriving on a port nobody opened reads exactly like silence, so on
    one wire that sentence can only ever mean "nothing arrived HERE" — and the
    two wires are measured to carry different things, with neither a superset
    of the other.

    It is not fatal for the play port to be missing. The experiment still runs,
    the run says so, and the verdict reports the weaker of the two silences
    rather than reading them the same way.

    Nothing is ever SENT to the play port. Every configuration request goes to
    the Haken wire, which is where the configuration protocol exists; the play
    port is the keybed's output and does not accept MIDI in at all (measured
    2026-08-02, four notes, silence).
    """

    def __init__(self) -> None:
        import rtmidi

        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        outs, ins = self.out.get_ports(), self.inp.get_ports()
        target_out, target_in = OSMOSE_HAKEN.match(outs), OSMOSE_HAKEN.match(ins)
        if target_out is None or target_in is None:
            raise SystemExit(f"no Osmose Haken port.\n  out: {outs}\n  in : {ins}")
        self.out.open_port(outs.index(target_out), name="favourite")
        self.inp.open_port(ins.index(target_in), name="favourite")
        self.inp.ignore_types(sysex=False, timing=True, active_sense=True)
        self.name = target_out

        self.other = None
        self.other_name = OSMOSE_KEYS.match(ins)
        if self.other_name == target_in:
            # ONE NAME MATCHING BOTH SPECS is what a host with a single
            # undifferentiated "Osmose" port does — `PortSpec.match` falls
            # through to the only candidate. Opening it twice and calling one
            # copy "the play port" would manufacture exactly the false comfort
            # this listener exists to remove.
            self.other_name = None
        if self.other_name:
            self.other = rtmidi.MidiIn()
            self.other.open_port(ins.index(self.other_name), name="favourite-play")
            # ONE STEP MORE INCLUSIVE THAN THE HAKEN PORT, which ignores timing
            # and active sensing because a configuration dump is 660 messages
            # and a clock in the middle of it is noise. Here the question is
            # "did ANYTHING arrive", so nothing is ignored: this project's own
            # notes record that the absence of a clock from every capture was a
            # property of the recorder rather than of the instrument.
            self.other.ignore_types(sysex=False, timing=False, active_sense=False)
        # PER-WINDOW BUFFER, PER-RUN TOTAL. `drain()` empties the buffer so each
        # window answers for itself; the total is what the verdict speaks from.
        self.other_heard: list = []
        self.other_total = 0
        self.sent = 0

        # SAY WHICH WIRES BEFORE ANYTHING IS SENT, from the constructor, so the
        # transcript names them ahead of the first byte. A probe that names no
        # port is not a measurement about this instrument.
        print(f"port haken  in  : {target_in}")
        print(f"port haken  out : {target_out}   <- every request goes here")
        if self.other_name:
            print(f"port play   in  : {self.other_name}   (listening only)")
        else:
            print("port play   in  : NOT FOUND. Anything the instrument")
            print("                  volunteered there would read as silence,")
            print("                  and silence is this probe's main result.")
        print(flush=True)

    def send(self, message: mido.Message) -> None:
        """Transmit one message, having checked it is one we may transmit.

        THE HAKEN PORT AND ONLY THE HAKEN PORT. There is no path in this class
        that reaches `self.other`, which is opened as a `MidiIn` and has no
        `send_message` to reach.
        """
        refuse_if_dangerous(message)
        self.out.send_message(message.bytes())
        self.sent += 1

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
        """The Haken port's traffic for this window. The play port's is on
        `other_heard`, which is emptied by `drain` and not by this."""
        messages: list = []
        started = last = time.monotonic()
        while time.monotonic() - started < timeout:
            self.poll_other()
            item = self.inp.get_message()
            if item is None:
                if messages and time.monotonic() - last > quiet:
                    break
                time.sleep(0.002)
                continue
            last = time.monotonic()
            try:
                messages.append(mido.Message.from_bytes(item[0]))
            except (ValueError, IndexError):
                pass
        # THE LAST POLL MATTERS. The loop above leaves on the Haken port going
        # quiet, and a message that arrived on the play wire in the same
        # instant would otherwise sit in its queue until the next window and be
        # attributed there.
        self.poll_other()
        return messages

    def wait_until_quiet(self, needed: float = QUIET_NEEDED,
                         patience: float = QUIET_PATIENCE) -> bool:
        """THE ONE RULE. Returns False if the wire never settles.

        A caller that gets False must send NOTHING. "Never transmit while a
        preset change is underway" is not advice about politeness — the Osmose
        goes insane and requires a reboot — and a busy wire is exactly what a
        preset change looks like from here.

        BOTH WIRES HAVE TO BE QUIET, and the play one is nearly free: a resting
        keybed transmits nothing at all, so it can only delay this when
        somebody is actually playing — which is one of the three things this
        gate exists to refuse to send through.
        """
        started = last = time.monotonic()
        while time.monotonic() - started < patience:
            before = len(self.other_heard)
            self.poll_other()
            if self.inp.get_message() is not None or len(self.other_heard) != before:
                last = time.monotonic()
            elif time.monotonic() - last >= needed:
                return True
            time.sleep(0.005)
        return False

    def require_quiet(self, what: str) -> None:
        if not self.wait_until_quiet():
            raise SystemExit(
                f"\nthe wire never went quiet before {what} — NOTHING WAS "
                f"SENT.\n"
                "  Something is dumping, a preset change is underway, or "
                "somebody is playing.\n"
                "  That is the gate doing its job. Try again when the "
                "instrument is idle.")

    def full_dump(self, what: str) -> tuple:
        """One configuration. Returns `(dump, messages)`."""
        self.require_quiet(what)
        self.drain()
        self.send(haken.request_config_dump())
        messages = self.collect(DUMP_TIMEOUT, DUMP_QUIET)
        return decode(messages), messages

    def close(self) -> None:
        self.out.close_port()
        self.inp.close_port()
        if self.other is not None:
            self.other.close_port()


def require_substantive(dump: Dump, what: str) -> Dump:
    """Refuse to read anything into a dump that did not happen.

    ALWAYS CONFIRM THE STIMULUS OCCURRED BEFORE CONCLUDING FROM SILENCE. Easy to
    get wrong here in particular: at `usb haken mode` `3/3 disabled` the device
    answers NOTHING, and the run would then report "the favourite changed
    nothing" when the truth is that the configuration request changed nothing
    either.
    """
    if not substantive(dump):
        raise SystemExit(
            f"\nthe dump {what} was not a configuration "
            f"({dump.message_count} messages, streams "
            f"{sorted(dump.streams_seen)}).\n"
            "  Everything here is measured against it, so this run proves "
            "nothing.\n"
            "  Check that `usb haken mode` is `2/3 note & matrix` — it "
            "defaults to `3/3 disabled` —\n"
            "  that the MIDI/Thru switch is on MIDI, and that nobody is "
            "playing.")
    return dump


def show(changes: dict, indent: str = "       ") -> None:
    for key, (was, now) in changes.items():
        print(f"{indent}{key:<24} {was!r} -> {now!r}")


# ── control: the session floor, on its own ────────────────────────────────────

def cmd_control(link: Link, args) -> int:
    """`--floor-dumps` configurations back to back, nothing asked in between.

    THE EXPERIMENT THAT MAKES `watch`'s SILENCE MEAN ANYTHING. Whatever moves
    here moved for reasons unconnected to any stimulus, and a difference `watch`
    reports ON TOP of this is the only thing that could be the favourite.
    """
    dumps = []
    for index in range(args.floor_dumps):
        dump, _ = link.full_dump(f"control dump {index + 1}")
        require_substantive(dump, f"taken as control {index + 1}")
        dumps.append(dump)
        print(f"     {index + 1}. {dump.message_count} messages — "
              f"{dump.preset_name!r}")

    floor = measure_floor(dumps)
    print(f"\n  What moves on its own, across {len(dumps)} untouched dumps:")
    if not floor:
        print("     NOTHING. Any difference `watch` reports is attributable.")
        return 0
    for index, (first, second) in enumerate(pairwise(dumps)):
        print(f"     pair {index + 1}:")
        show(differences(first, second))
    print(f"\n  FLOOR: {sorted(floor)}")
    unexpected = sorted(floor - KNOWN_VOLATILE)
    print(f"  Not in the known-volatile list: {unexpected or 'nothing'}")
    if unexpected:
        print("  These are the ones a probe carrying somebody else's exclusion")
        print("  list would have reported as a result.")
    return 0


# ── watch: the experiment ─────────────────────────────────────────────────────

def ask(prompt: str) -> str:
    """One line from the person at the instrument."""
    try:
        return input(prompt).strip().lower()
    except EOFError:
        raise SystemExit(
            "\nno terminal — `watch` stops and waits for a person at the "
            "instrument.\n  Run it from a shell, not from a pipe.")


def stimulus(link: Link, instruction: list) -> tuple:
    """Print an instruction, wait for the person, and report what arrived.

    Returns `(haken, play)` — what each wire carried during the window.

    THE LISTENING IS THE POINT. Both ports keep queueing while this blocks on
    the keyboard, so anything the device VOLUNTEERS in the meantime is captured
    — and a burst arriving the instant a button is pressed is a stronger answer
    than any diff, because it needs no floor and no baseline.

    THIS IS THE WINDOW A FINGER OPENS, WHICH IS WHY IT NEEDS BOTH WIRES. Every
    other window in this script is a reply to a request we sent on the Haken
    port, and a reply comes back where the question went. Here the instrument
    is acted on at its own front panel and IT chooses what to say and where —
    so on one wire, "the device volunteered nothing" would have been a
    statement about our listening rather than about the Osmose.

    (The queues are finite. Holding SCAN_LOCK means the only unsolicited
    traffic should be the ~10 s heartbeat, one message at a time; a run left
    waiting for an hour would overflow them and lose the front of whatever
    arrived.)
    """
    link.drain()
    print()
    for row in instruction:
        print(f"  >>> {row}")
    ask("      ...press Enter here when you have done it > ")
    heard = link.collect(VOLUNTEERED_TIMEOUT, VOLUNTEERED_QUIET)
    return heard, list(link.other_heard)


def report_window(haken_heard: list, play_heard: list, link: Link) -> None:
    """What each wire carried while the operator was at the instrument.

    BOTH COUNTS, EVERY TIME, INCLUDING THE ZEROES. A line that appears only
    when something arrived cannot say which of the two silences this was.
    """
    print(f"\n     haken port: {len(haken_heard)} message(s) arrived while "
          f"waiting"
          f"{' — the device volunteered something' if haken_heard else ''}")
    if link.other_name is None:
        print("     play  port: NEVER OPENED — nothing can be said about it, "
              "and a burst")
        print("                 volunteered there is indistinguishable from "
              "silence.")
    else:
        print(f"     play  port: {len(play_heard)} message(s) in the same "
              f"window")
    if haken_heard:
        print(f"     ccEdState values on the haken port: "
              f"{state_values(haken_heard) or 'none'}")


def cmd_watch(link: Link, args) -> int:
    """Dump, favourite, dump, diff — with the floor measured in this session."""
    print("  0. THE SESSION FLOOR — "
          f"{args.floor_dumps} configurations, nothing touched\n")
    print("     DO NOT TOUCH THE INSTRUMENT until asked.")
    dumps = []
    for index in range(args.floor_dumps):
        dump, _ = link.full_dump(f"floor dump {index + 1}")
        require_substantive(dump, f"taken as floor dump {index + 1}")
        dumps.append(dump)
        print(f"     {index + 1}. {dump.message_count} messages — "
              f"{dump.preset_name!r}")
    floor = measure_floor(dumps)
    baseline = dumps[-1]
    print(f"\n     FLOOR: {sorted(floor) or 'nothing moves on its own'}")
    print(f"     baseline: {baseline.preset_name!r}, "
          f"{baseline.identity or 'no identity stated'}")

    volunteered, volunteered_play = stimulus(link, [
        f"FAVOURITE the loaded preset — {baseline.preset_name!r} — on the",
        "    OSMOSE'S OWN FRONT PANEL. Not on our surface: this is a question",
        "    about the instrument's list, not ours.",
        "",
        "    Change nothing else. Do not move an encoder, do not change the",
        "    preset."])
    report_window(volunteered, volunteered_play, link)

    after, after_raw = link.full_dump("the dump after the favourite")
    require_substantive(after, "taken after the favourite")
    changes = attributable(baseline, after, floor)
    print(f"\n  1. AFTER THE PRESS — {after.message_count} messages, "
          f"{len(changes)} attributable difference(s)")
    show(changes)
    print(f"     ccEdState across that dump: "
          f"{sorted(set(state_values(after_raw))) or 'none'}")

    confirmed = None
    reversed_cleanly = None
    control_ran = False
    control_changes: dict = {}

    if changes:
        # 2a. THE TOGGLE IS ITS OWN INVERSE. A key that merely wanders cannot
        # come back on demand, so this is what separates a finding from a floor
        # this session under-sampled.
        undone_haken, undone_play = stimulus(link, [
            "Now UN-FAVOURITE the same preset on the Osmose's front panel.",
            "    Nothing else."])
        report_window(undone_haken, undone_play, link)
        back, _ = link.full_dump("the dump after un-favouriting")
        require_substantive(back, "taken after un-favouriting")
        undone = attributable(after, back, floor)
        print(f"\n  2. AFTER THE UN-PRESS — {len(undone)} attributable "
              f"difference(s)")
        show(undone)
        reversed_cleanly = reverses(changes, undone)
        print(f"     reverses cleanly: {reversed_cleanly}")
    else:
        # 2b. NOTHING MOVED. Before that can be read as a fact about the
        # instrument, this comparison has to be shown capable of seeing a
        # front-panel action at all.
        answer = ask("\n      Does the Osmose's OWN display show this preset as "
                     "favourited? [y/n] > ")
        confirmed = answer.startswith("y")
        print(f"      recorded: {'yes' if confirmed else 'no'}")

        if args.no_positive_control:
            print("\n  2. POSITIVE CONTROL SKIPPED (--no-positive-control).")
            print("     Nothing separates 'the favourite does not reach the")
            print("     engine' from 'the diff cannot see a front-panel action'.")
        else:
            control_ran = True
            control_haken, control_play = stimulus(link, [
                "Turn ONE MACRO ENCODER on the Osmose — any of the six.",
                "",
                "    THIS CHANGES THE LOADED SOUND. It is undone by recalling",
                "    the preset on the front panel; this probe recalls nothing.",
                "    It is here because 'nothing moved' means nothing until",
                "    something has been shown to."])
            report_window(control_haken, control_play, link)
            moved, _ = link.full_dump("the dump after the positive control")
            require_substantive(moved, "taken after the positive control")
            control_changes = attributable(after, moved, floor)
            print(f"\n  2. POSITIVE CONTROL — {len(control_changes)} "
                  f"attributable difference(s)")
            show(control_changes)

    outcome = verdict(changes=changes, reversed_cleanly=reversed_cleanly,
                      control_ran=control_ran, control_changes=control_changes,
                      operator_confirmed=confirmed,
                      volunteered=len(volunteered),
                      volunteered_play=len(volunteered_play),
                      play_wire_open=link.other_name is not None)

    print(f"\n{'=' * 74}\nVERDICT\n{'-' * 74}")
    print(f"  {outcome.state}: {outcome.detail}")
    for note in outcome.notes:
        print(f"\n  - {note}")
    print(f"{'-' * 74}")
    print("  THE FLOOR THIS WAS JUDGED AGAINST, measured in this session:")
    print(f"    {sorted(floor) or 'nothing'}")
    print("  A key in that list cannot be attributed to anything, including")
    print("  the favourite. That is the cost of subtracting it, and it is")
    print("  cheaper than the alternative.")
    print("  THE WIRES IT WAS HEARD ON:")
    if link.other_name:
        print(f"    haken and play, {link.other_total} message(s) on the play "
              f"port across the whole run.")
    else:
        print("    HAKEN ONLY — the play port was not found, so every silence")
        print("    above is a statement about one wire and not about the")
        print("    instrument.")
    print(f"{'=' * 74}")
    return 0 if outcome.state != "INCONCLUSIVE" else 3


# ══ Entry ═════════════════════════════════════════════════════════════════════

def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["verify", "control", "watch"])
    parser.add_argument("captures", nargs="*",
                        help="verify: captures to read (default: the corpus)")
    parser.add_argument("--floor-dumps", type=int, default=FLOOR_DUMPS,
                        help=f"configurations the floor is measured from "
                             f"(default {FLOOR_DUMPS})")
    parser.add_argument("--no-positive-control", action="store_true",
                        help="watch: skip the 'move an encoder' step. The null "
                             "result is then inconclusive by construction.")
    args = parser.parse_args()

    if args.command == "verify":
        return cmd_verify(args)

    if args.floor_dumps < 2:
        print("the floor needs at least two dumps to be a floor.",
              file=sys.stderr)
        return 2

    if SCAN_LOCK.exists():
        print(f"{SCAN_LOCK} exists — something else is driving the Osmose.",
              file=sys.stderr)
        print("  Two clients interleaving requests corrupts both captures, and",
              file=sys.stderr)
        print("  the other one's traffic is indistinguishable from an answer.",
              file=sys.stderr)
        return 2

    link = Link()
    SCAN_LOCK.write_text(f"{os.getpid()}\n")
    print(f"  port: {link.name}")
    print(f"  lock: {SCAN_LOCK} held — the panel's idle poll will hold off\n")
    try:
        if args.command == "control":
            return cmd_control(link, args)
        return cmd_watch(link, args)
    except Refused as refusal:
        print(f"\nREFUSED: {refusal}", file=sys.stderr)
        return 5
    except KeyboardInterrupt:
        print("\ninterrupted — nothing was written to the instrument; this "
              "probe only ever asks.")
        return 130
    finally:
        print(f"\n  {link.sent} messages sent in total "
              "(configuration requests, nothing else).")
        link.close()
        SCAN_LOCK.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
