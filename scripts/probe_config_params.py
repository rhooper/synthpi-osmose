#!/usr/bin/env python3
"""Can the EaganMatrix's stream-20 CONFIG ids be WRITTEN — and do they undo?

    probe_config_params.py read                    # safe: one message, the 24 ids named
    probe_config_params.py undo --home 33:58       # THE CONTROL: read -> recall -> read. Writes NOTHING.
    probe_config_params.py test --unconfirmed              # one id (idFilEx1): poke, verify, restore, verify
    probe_config_params.py test --unconfirmed --id 100     # ...a chosen id
    probe_config_params.py test --unconfirmed --home 33:58 --elsewhere 33:59
                                                   # ...plus T3: does a RECALL discard the poke?
    probe_config_params.py sweep --unconfirmed     # every testable id of the 24, one at a time

**RUN AGAINST REAL HARDWARE, 2026-08-10 — `undo`/`test`/`sweep` all passed.**
`sweep --unconfirmed` landed and restored 20 of the 24 testable ids with zero
residue; the other 4 (`idOscFilOpt1..4`) correctly skipped, since their
paired type has no option vocabulary. `CONFIG_WRITES_VERIFIED` in
`osmose/core/config_fields.py` is now `True`; `RELEASES.md` has the full
transcript. This script stays as the reproducible proof and the ladder to
re-run if the gate is ever in question again.

THE QUESTION. The CONFIG view names ~72 stream-20 (`s_Mat_Poke`) ids; the
owner asked for an EDITOR over two of its groups — OSCILLATORS & FILTERS
(`idOscFilTyp1..5`, `idOscFilOpt1..5`, `idFilEx1..5` — ids 72..86) and ROWS,
SHAPES & TIME (`idRowTyp1/2`, `idSgTyp1..5`, `idTimeSel`, `idAliasDelay` —
ids 100..108). This project has DECODED every one of them since the config
view existed, and POKES ten other stream-20 ids through `osmose.yaml`'s
`kind: poke` entries — but **none of these 24 has ever been written by this
project**, and a value being readable in a dump does not mean it is pokeable.
"Ignored" and "not implemented" are the same bytes; only a readback can tell.

WHAT IT TRIES, in order, because each answer only matters if the one before
it came back yes — the same ladder `probe_formula.py` climbed for stream 19:

    read    does the dump carry the 24 at all, on this firmware, today?
    undo    THE CONTROL, and it writes NOTHING: read, recall the SAME slot,
            read again, compare id for id. If a recall restores these ids, a
            recall is a real undo for a config poke and `test` has an escape
            that is not the message under test. If it does NOT, stop: the
            only remaining undo would be stream 20 itself.
    test    T1  does a poke LAND?     poke one id to a DIFFERENT in-range
                                      value; dump; did exactly that id move?
            T2  does the restore?     poke the original back; dump; is the
                                      whole block byte-identical to baseline?
            T3  is the poke EPHEMERAL?  poke the alternate again, recall a
                                      DIFFERENT preset, recall home, dump.
                                      The expected answer is "the poke is
                                      gone" — the good result, because it
                                      means every editor mistake is undoable
                                      by the thing the panel already does.
                                      Needs --home and --elsewhere; skipped
                                      with a printed reason otherwise.
    sweep   T1+T2 for EVERY testable id of the 24 — the per-id answer the
            editor's field table wants. ~2 pokes and 2 dumps per id, a dump
            is ~1.4 s, so a full sweep is a few minutes of wall clock.

THE RISK, PLAINLY. Every poke here changes the LOADED SOUND's own synthesis
configuration — an oscillator type, a filter flag, a row routing — and any of
them may be audible until the restore lands a second or two later. The
default `test` id is `idFilEx1` (82), a coefficient-update quality flag,
chosen as the least dramatic of the 24; `--id` overrides it. Everything
poked is put back in a `finally`, including on Ctrl-C. Nothing here ever
touches a preserve flag, a pedal assignment, a patch point or a formula, and
`ccTask` 8 (the FLASH commit) is refused at the allow-list.

WHICH VALUES ARE SENT, AND WHICH ARE REFUSED. An alternate value is chosen
from the header's OWN vocabulary for the id — the generated
`matrix_names.MATRIX_VALUES` block, the flag ids' 0/1, or `idOscFilOpt`'s
paired-type vocabulary transcribed from HakenMidi.h:1369-1390. An id whose
current value is outside its own vocabulary, or an `idOscFilOpt` whose
paired `idOscFilTyp` names NO option vocabulary at all (OSCn/OSCi/SNois/
MUL/TANH/CRSH/GDEL — the header says nothing, so a write would be an
undefined value sent to find out what it does), is SKIPPED with the reason
printed. This instrument can need a reboot when it dislikes what it
receives; undefined values are not sent to it.

WHICH PORTS, AND WHY BOTH. Everything is sent to the HAKEN port — the only
wire the EaganMatrix listens on. The PLAY port is opened LISTENING ONLY,
because several verdicts here are negatives drawn from what did not come
back, and a reply arriving on a port nobody opened reads exactly like
silence.

PRECONDITIONS. `usb haken mode` must be `2/3 note & matrix`, and the surface
app must be stopped (`sudo systemctl stop lightdm` on the Pi) — two clients
interleaving configToMidi requests corrupts both captures.

Created 2026-08-09. Records its answer in
docs/superpowers/specs/archive/2026-08-09-config-param-editor-design.md §2 once run.
"""
# EVERYTHING BEFORE `test`/`sweep` IS READ-ONLY. `read` sends one configToMidi
# task; `undo` adds preset recalls — all message forms this project already
# sends a thousand times a day. Only `test` and `sweep` open stream 20, both
# demand `--unconfirmed` (the same flag `probe_matrix_write.py` uses for the
# same reason: the name is the warning), and the allow-list below refuses any
# stream that is not 20 and any sData id that is not one of the 24.

import argparse
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.core import matrix_view  # noqa: E402
from osmose.wire import haken, matrix_names  # noqa: E402
from osmose.wire.dump import decode  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN, OSMOSE_KEYS  # noqa: E402

#: The heartbeat that proves the wire is live — every verdict here is a
#: comparison or a silence, and a silence off a dead port is worth nothing.
HEARTBEAT_CC = 111

#: The two CONFIG groups under test, by the view's own captions — the ids are
#: read out of `matrix_view.GROUPS` rather than copied, so this probe and the
#: CONFIG page can never disagree about which ids the editor covers.
GROUPS_UNDER_TEST = ("OSCILLATORS & FILTERS", "ROWS, SHAPES & TIME")

#: The flag ids among the 24 — `matrix_view._FLAGS`' own members, restated
#: here because that set is module-private and covers ids outside this probe.
#: idFilEx1..5 ("true to enable audio-rate coef update", HakenMidi.h:1386)
#: and idAliasDelay ("true to disable nyquist filtering on delay", :1433).
FLAG_IDS = frozenset({82, 83, 84, 85, 86, 108})

#: `idTimeSel` — "select time delay  50 ms * 2^n" (HakenMidi.h:1466). The
#: header names the FORMULA and never the range, so the only honest bound is
#: the wire's own 7 bits; the alternate stays within one step of the current
#: value so the restore is never far away.
TIME_SEL = 105

#: `idOscFilOpt1..5` -> the paired `idOscFilTyp` id, five columns apart.
OPT_TO_TYP = {opt: opt - 5 for opt in range(77, 82)}

#: How many option values each `idOscFilTyp` value gives its paired Opt id —
#: transcribed from HakenMidi.h:1369-1390 ("filterCascade/oscillatorOption/
#: ladderVariant"). Filters LP..HP1 (5..13): "oscFilOpt=0, or 1..3 to cascade
#: filters" — four values. OSCj (2) and OSCp (3): four named variants each.
#: OSCpwm (18) and LPladder (19): two each. EVERY OTHER TYPE IS ABSENT
#: DELIBERATELY — OSCn/OSCi/SNois/MUL/TANH/CRSH/GDEL get no option vocabulary
#: in the header, so an Opt poke under one of them would be an undefined
#: value, which this probe refuses to send.
OPT_SPAN_BY_TYP = {2: 4, 3: 4, 18: 2, 19: 2,
                   **{typ: 4 for typ in range(5, 14)}}


def probe_ids() -> list[int]:
    """The 24 ids under test, in the CONFIG view's own reading order."""
    out: list[int] = []
    for caption, ids in matrix_view.GROUPS:
        if caption in GROUPS_UNDER_TEST:
            out.extend(ids)
    return out


PROBE_IDS = frozenset(probe_ids())
assert len(PROBE_IDS) == 24, "the two groups under test no longer hold 24 ids"


# ── The alternate-value plan — pure, and tested with no hardware ─────────────

@dataclass(frozen=True)
class Plan:
    """One id's experiment: poke `alternate`, expect it back, restore `was` —
    or `refusal`, the printed reason this id is not testable right now."""

    poke_id: int
    was: int = 0
    alternate: int = 0
    refusal: str = ""

    @property
    def testable(self) -> bool:
        return not self.refusal


def plan_for(poke_id: int, matrix: dict[int, int]) -> Plan:
    """What to poke id `poke_id` to, given the dump's current values.

    The alternate always comes from the header's own vocabulary for the id,
    never from guessing at the value space — an instrument that can need a
    reboot when it dislikes what it receives does not get sent undefined
    values to find out what they do.
    """
    def refuse(reason: str) -> Plan:
        return Plan(poke_id, refusal=reason)

    if poke_id not in PROBE_IDS:
        return refuse(f"id {poke_id} is not one of the 24 under test")
    current = matrix.get(poke_id)
    if current is None:
        return refuse("the dump did not report this id")

    if poke_id in FLAG_IDS:
        if current not in (0, 1):
            return refuse(f"holds {current}, which is not a flag reading")
        return Plan(poke_id, current, 1 - current)

    if poke_id == TIME_SEL:
        alternate = current + 1 if current < 127 else current - 1
        return Plan(poke_id, current, alternate)

    if poke_id in OPT_TO_TYP:
        typ = matrix.get(OPT_TO_TYP[poke_id])
        if typ is None:
            return refuse("the paired OscFilTyp id was not reported, so no "
                          "vocabulary can be sourced for this option")
        span = OPT_SPAN_BY_TYP.get(typ)
        if span is None:
            name = matrix_names.matrix_value_name(OPT_TO_TYP[poke_id], typ)
            return refuse(f"paired type {name} names no option vocabulary in "
                          "the header — an undefined value is not sent to "
                          "find out what it does")
        if current >= span:
            return refuse(f"holds {current}, outside the paired type's own "
                          f"0..{span - 1} vocabulary")
        return Plan(poke_id, current, (current + 1) % span)

    vocabulary = matrix_names.MATRIX_VALUES.get(poke_id)
    if not vocabulary:
        return refuse("the header names no vocabulary for this id")
    if current not in vocabulary:
        return refuse(f"holds {current}, which the header's vocabulary for "
                      "this id does not name")
    alternate = next(v for v in sorted(vocabulary) if v != current)
    return Plan(poke_id, current, alternate)


# ── The poke/verify/restore cycle — pure over a Link-shaped object ───────────

@dataclass
class Cycle:
    """What one id's T1/T2 run measured. `landed`/`restored` are what the
    dumps actually said; `stray_*` is every OTHER id of the 24 that moved,
    because a poke claims ONE id and anything else moving is a finding."""

    plan: Plan
    landed: int | None = None
    restored: int | None = None
    stray_on_poke: dict = field(default_factory=dict)
    stray_on_restore: dict = field(default_factory=dict)

    @property
    def poke_landed(self) -> bool:
        return self.landed == self.plan.alternate

    @property
    def restore_landed(self) -> bool:
        return self.restored == self.plan.was


def stray(before: dict, after: dict, except_id: int) -> dict:
    """Which of the 24 moved other than the one named — `{id: (was, now)}`."""
    return {i: (before.get(i), after.get(i))
            for i in sorted(PROBE_IDS)
            if i != except_id and before.get(i) != after.get(i)}


def run_cycle(link, plan: Plan, baseline: dict) -> Cycle:
    """T1 then T2 for one id, restoring in a `finally` so a failed readback
    or a Ctrl-C still puts the original value back on the wire.

    `link` needs only `.poke(id, value)` and `.read_config() -> dump`, which
    is what lets the sequence be exercised by a test with no hardware.
    """
    cycle = Cycle(plan)
    try:
        link.poke(plan.poke_id, plan.alternate)
        after = link.read_config()
        cycle.landed = after.matrix.get(plan.poke_id)
        cycle.stray_on_poke = stray(baseline, after.matrix, plan.poke_id)
    finally:
        link.poke(plan.poke_id, plan.was)
        back = link.read_config()
        cycle.restored = back.matrix.get(plan.poke_id)
        cycle.stray_on_restore = stray(baseline, back.matrix, plan.poke_id)
    return cycle


# ── The allow-list — nothing reaches the wire that is not on it ──────────────

def refuse_unless_config_safe(message: mido.Message, *, writing: bool) -> None:
    """A DENY LIST CANNOT WORK HERE, for `probe_formula.py`'s own reason: the
    safe and the destructive forms differ by one byte. `ccStream` 20 followed
    by an sData pair is a config poke; the same `ccStream` with 19 writes a
    formula, with anything undecoded writes into a stream nobody here has
    read, and `ccTask` 8 is a FLASH commit that takes the calibration and the
    tuning map with it."""
    if message.type == "control_change":
        allowed = {int(haken.CC.TASK), int(haken.CC.BANK_H),
                   int(haken.CC.STREAM)}
        if message.control not in allowed:
            raise SystemExit(f"REFUSED: ch{message.channel + 1} cc "
                             f"{message.control} is not on this probe's list.")
        if (message.control == int(haken.CC.TASK)
                and message.value != int(haken.Task.CONFIG_TO_MIDI)):
            raise SystemExit(
                f"REFUSED: ccTask {message.value}. Only configToMidi "
                f"({int(haken.Task.CONFIG_TO_MIDI)}) is asked for here — "
                "task 8 writes FLASH and takes the calibration and the "
                "tuning map with it.")
        if message.control == int(haken.CC.STREAM):
            if not writing:
                raise SystemExit("REFUSED: a ccStream in a READ-ONLY action. "
                                 "Only `test`/`sweep` may open a stream.")
            if message.value != int(haken.Stream.MAT_POKE):
                raise SystemExit(
                    f"REFUSED: ccStream {message.value}. Only stream 20 "
                    "(s_Mat_Poke) is under test here — 19 writes a FORMULA.")
    elif message.type == "polytouch":
        if not writing:
            raise SystemExit("REFUSED: an sData pair in a READ-ONLY action.")
        if message.note not in PROBE_IDS:
            raise SystemExit(f"REFUSED: sData id {message.note} is not one of "
                             "the 24 config ids under test.")
    elif message.type != "program_change":
        raise SystemExit(f"REFUSED: {message.type} is not on the list.")


# ── The wire ─────────────────────────────────────────────────────────────────

class Link:
    """The Haken port, in and out — plus the play port, listening.

    The second listener is opened because several verdicts here are
    negatives, and a reply on a port nobody opened reads exactly like
    silence."""

    def __init__(self) -> None:
        import rtmidi

        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        outs, ins = self.out.get_ports(), self.inp.get_ports()
        target_out, target_in = OSMOSE_HAKEN.match(outs), OSMOSE_HAKEN.match(ins)
        if target_out is None or target_in is None:
            raise SystemExit(f"no Osmose Haken port.\n  out: {outs}\n  in : {ins}")
        self.out.open_port(outs.index(target_out), name="configprobe")
        self.inp.open_port(ins.index(target_in), name="configprobe")
        self.inp.ignore_types(sysex=False, timing=False, active_sense=False)

        self.other = None
        self.other_name = OSMOSE_KEYS.match(ins)
        if self.other_name == target_in:
            self.other_name = None
        if self.other_name:
            self.other = rtmidi.MidiIn()
            self.other.open_port(ins.index(self.other_name),
                                 name="configprobe-play")
            self.other.ignore_types(sysex=False, timing=False,
                                    active_sense=False)
        self.other_total = 0
        self.heartbeats = 0
        self.writing = False

        print(f"port haken  in  : {target_in}")
        print(f"port haken  out : {target_out}   <- everything is sent here")
        if self.other_name:
            print(f"port play   in  : {self.other_name}   (listening only)")
        else:
            print("port play   in  : NOT FOUND — a reply arriving there would")
            print("                  read as silence, and several verdicts")
            print("                  here are silences.")
        print(flush=True)

    def send(self, message: mido.Message) -> None:
        refuse_unless_config_safe(message, writing=self.writing)
        self.out.send_message(message.bytes())
        time.sleep(0.004)

    def poll_other(self) -> None:
        if self.other is None:
            return
        while self.other.get_message() is not None:
            self.other_total += 1

    def drain(self) -> None:
        while self.inp.get_message() is not None:
            pass
        self.poll_other()

    def collect(self, timeout: float, quiet: float) -> list[mido.Message]:
        messages: list[mido.Message] = []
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
                msg = mido.Message.from_bytes(item[0])
            except (ValueError, IndexError):
                continue
            if (msg.type == "control_change" and msg.channel == 15
                    and msg.control == HEARTBEAT_CC):
                self.heartbeats += 1
            messages.append(msg)
        return messages

    def read_config(self, *, timeout: float = 14.0):
        """One configToMidi, decoded — the read every rung leans on."""
        self.drain()
        self.send(haken.task(haken.Task.CONFIG_TO_MIDI))
        return decode(self.collect(timeout, quiet=1.0))

    def poke(self, poke_id: int, value: int) -> None:
        """One stream-20 poke — the message under test, and the ONLY writing
        form this probe ever sends."""
        self.writing = True
        try:
            for message in haken.poke(haken.Stream.MAT_POKE, poke_id, value):
                self.send(message)
        finally:
            self.writing = False
        time.sleep(0.15)

    def recall(self, bank: int, program: int) -> None:
        """A preset recall — the one thing that must never overlap a send."""
        self.drain()
        self.send(haken.control(haken.CC.BANK_H, bank,
                                channel=haken.CH_CONTROL))
        self.send(mido.Message("program_change", channel=haken.CH_CONTROL,
                               program=program))
        # THE DEVICE GOES INSANE IF ANYTHING IS SENT DURING A PRESET CHANGE.
        # Collect until it stops talking rather than sleeping a guess.
        self.collect(14.0, quiet=1.5)

    def liveness(self, label: str) -> bool:
        if self.heartbeats:
            return True
        print(f"  !! NOTHING PROVED THE WIRE LIVE during {label} — no ch16 "
              f"cc{HEARTBEAT_CC} heartbeat.\n     Every silence in this run "
              "is therefore uninterpretable. Re-run.")
        return False


# ── Reporting ────────────────────────────────────────────────────────────────

def named(poke_id: int, value) -> str:
    if value is None:
        return "—"
    return matrix_view.reading(poke_id, value)


def parse_slot(text: str) -> tuple[int, int]:
    bank, _, program = text.partition(":")
    return int(bank), int(program)


# ── read ─────────────────────────────────────────────────────────────────────

def cmd_read(link: Link, args) -> int:
    """Do the 24 arrive at all, and what do they hold right now?"""
    print("READ — one configToMidi. Sends nothing else.\n")
    dump = link.read_config()
    print(f"  firmware: {dump.identity or 'not stated'}")
    print(f"  matrix ids reported: {len(dump.matrix)}\n")
    reported = 0
    for poke_id in probe_ids():
        value = dump.matrix.get(poke_id)
        reported += value is not None
        plan = plan_for(poke_id, dump.matrix)
        note = "" if plan.testable else f"   [not testable: {plan.refusal}]"
        print(f"  id {poke_id:>3}  {matrix_names.matrix_name(poke_id):<14} "
              f"{named(poke_id, value):<12}{note}")
    print()
    print("─" * 68)
    print(f"  {reported} of 24 reported.")
    link.liveness("read")
    return 0


# ── undo — THE CONTROL ───────────────────────────────────────────────────────

def cmd_undo(link: Link, args) -> int:
    """Is a RECALL an undo for a config id? Sends no pokes at all.

    This is the rung the writes are gated on: a probe whose undo IS the
    message under test cannot tell a failure from a clean run, so before any
    poke is sent the recall has to be measured as restoring these ids."""
    if args.home is None:
        raise SystemExit("undo needs --home BANK:PROGRAM — the slot the "
                         "LOADED preset lives at, which a dump cannot say "
                         "and this probe refuses to guess.")
    bank, program = parse_slot(args.home)
    print("UNDO CONTROL — read -> recall the same slot -> read. "
          "Writes NOTHING.\n")
    before = link.read_config()
    held = {i: before.matrix.get(i) for i in probe_ids()}
    print(f"  before: {sum(v is not None for v in held.values())} of 24 "
          "reported")
    link.recall(bank, program)
    print(f"  recalled bank {bank} program {program}")
    after = link.read_config()
    now = {i: after.matrix.get(i) for i in probe_ids()}
    differing = {i: (held[i], now[i]) for i in probe_ids()
                 if held[i] != now[i]}
    print(f"  after : {sum(v is not None for v in now.values())} of 24 "
          "reported\n")
    print("─" * 68)
    if not differing:
        print("  IDENTICAL, id for id, across a recall with nothing sent.")
        print("  A RECALL IS A REAL UNDO for these ids: `test` and `sweep`")
        print("  have an escape that is not the message under test.")
        link.liveness("undo")
        return 0
    print(f"  {len(differing)} ids DIFFER across a recall with nothing sent:")
    for poke_id, (a, b) in sorted(differing.items()):
        print(f"    id {poke_id:>3}: {a} -> {b}")
    print()
    print("  SO A RECALL IS NOT A CLEAN UNDO for these ids — either they")
    print("  move on their own (measure the floor: run this twice) or a")
    print("  recall does not restore them. DO NOT RUN `test` OR `sweep`.")
    link.liveness("undo")
    return 1


# ── test — one id ────────────────────────────────────────────────────────────

def cmd_test(link: Link, args) -> int:
    """T1/T2 on one id; T3 when --home and --elsewhere name the slots."""
    if not args.unconfirmed:
        raise SystemExit("test writes stream 20, which nothing here has ever "
                         "sent. Run `undo` first, read it, then re-run with "
                         "--unconfirmed.")
    print(f"TEST — id {args.id}. WRITES, then restores.\n")
    baseline = link.read_config()
    if args.value is not None:
        current = baseline.matrix.get(args.id)
        if current is None:
            raise SystemExit(f"id {args.id} was not reported; nothing to "
                             "compare a write against.")
        plan = Plan(args.id, current, args.value)
    else:
        plan = plan_for(args.id, baseline.matrix)
    if not plan.testable:
        raise SystemExit(f"id {args.id} is not testable: {plan.refusal}")

    print(f"  {matrix_names.matrix_name(plan.poke_id)}: "
          f"{named(plan.poke_id, plan.was)} -> "
          f"{named(plan.poke_id, plan.alternate)}, then back\n")
    cycle = run_cycle(link, plan, baseline.matrix)
    report_cycle(cycle)

    if args.home is None or args.elsewhere is None:
        print("\n  T3 SKIPPED — needs --home and --elsewhere naming the")
        print("  loaded preset's slot and a different one. T1/T2 above are")
        print("  still real answers.")
        link.liveness("test")
        return 0

    home, elsewhere = parse_slot(args.home), parse_slot(args.elsewhere)
    print("\n  T3 — poke the alternate again, recall elsewhere, recall home:")
    landed_t3 = restored_t3 = None
    try:
        link.poke(plan.poke_id, plan.alternate)
        landed_t3 = link.read_config().matrix.get(plan.poke_id)
        link.recall(*elsewhere)
        link.recall(*home)
        restored_t3 = link.read_config().matrix.get(plan.poke_id)
    finally:
        if restored_t3 is not None and restored_t3 != plan.was:
            # The recall did NOT discard the poke — put it back by hand.
            link.poke(plan.poke_id, plan.was)
    print(f"    after the poke  : {named(plan.poke_id, landed_t3)}")
    print(f"    after the recall: {named(plan.poke_id, restored_t3)}")
    if restored_t3 == plan.was:
        print("    THE POKE IS GONE ACROSS A RECALL — the good result: a")
        print("    preset load is a real undo for this id.")
    else:
        print("    THE POKE SURVIVED A RECALL — the loud result. An edit")
        print("    lives somewhere a preset load does not reach, and the")
        print("    editor's undo story has to be rebuilt before shipping.")
        print("    (Restored by hand above.)")
    link.liveness("test")
    return 0


def report_cycle(cycle: Cycle) -> None:
    plan = cycle.plan
    print("─" * 68)
    print(f"  T1  poked {named(plan.poke_id, plan.alternate)}, read back "
          f"{named(plan.poke_id, cycle.landed)}"
          f"  -> {'LANDED' if cycle.poke_landed else 'DID NOT LAND'}")
    if cycle.stray_on_poke:
        print(f"      ...and {len(cycle.stray_on_poke)} OTHER id(s) moved: "
              f"{cycle.stray_on_poke}")
    print(f"  T2  restored {named(plan.poke_id, plan.was)}, read back "
          f"{named(plan.poke_id, cycle.restored)}"
          f"  -> {'RESTORED' if cycle.restore_landed else 'NOT RESTORED'}")
    if cycle.stray_on_restore:
        print(f"      ...and {len(cycle.stray_on_restore)} id(s) still "
              f"differ from baseline: {cycle.stray_on_restore}")
    if not cycle.poke_landed:
        print("  A poke that does not land is 'this firmware did not answer")
        print("  it in this window' — ignored and unimplemented are the same")
        print("  bytes, and only the firmware version printed above scopes")
        print("  the negative.")


# ── sweep — every testable id ────────────────────────────────────────────────

def cmd_sweep(link: Link, args) -> int:
    """T1/T2 for every testable id of the 24, one at a time."""
    if not args.unconfirmed:
        raise SystemExit("sweep writes stream 20 for every testable id. Run "
                         "`undo` first, read it, then re-run with "
                         "--unconfirmed.")
    print("SWEEP — every testable id, poke/verify/restore/verify.\n")
    baseline = link.read_config()
    results: list[Cycle] = []
    skipped: list[Plan] = []
    for poke_id in probe_ids():
        plan = plan_for(poke_id, baseline.matrix)
        if not plan.testable:
            skipped.append(plan)
            print(f"  id {poke_id:>3}  {matrix_names.matrix_name(poke_id):<14}"
                  f" skipped: {plan.refusal}")
            continue
        cycle = run_cycle(link, plan, baseline.matrix)
        results.append(cycle)
        verdict = ("ok" if cycle.poke_landed and cycle.restore_landed
                   else "POKE DID NOT LAND" if not cycle.poke_landed
                   else "RESTORE DID NOT LAND")
        print(f"  id {poke_id:>3}  {matrix_names.matrix_name(poke_id):<14} "
              f"{named(poke_id, plan.was)} -> "
              f"{named(poke_id, plan.alternate)} -> back   {verdict}")
    print()
    print("─" * 68)
    final = link.read_config()
    residue = {i: (baseline.matrix.get(i), final.matrix.get(i))
               for i in probe_ids()
               if baseline.matrix.get(i) != final.matrix.get(i)}
    landed = sum(c.poke_landed for c in results)
    restored = sum(c.restore_landed for c in results)
    print(f"  {len(results)} ids tested: {landed} pokes landed, "
          f"{restored} restores landed, {len(skipped)} skipped.")
    if residue:
        print(f"  RESIDUE — ids still differing from baseline: {residue}")
        print("  Recall the preset before trusting the loaded sound.")
    else:
        print("  No residue: the block reads byte-identical to baseline.")
    link.liveness("sweep")
    return 0 if landed == len(results) and not residue else 1


COMMANDS = {"read": cmd_read, "undo": cmd_undo, "test": cmd_test,
            "sweep": cmd_sweep}


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=sorted(COMMANDS))
    parser.add_argument("--id", type=int, default=82,
                        help="which id `test` pokes (default 82, idFilEx1 — "
                             "the least dramatic of the 24)")
    parser.add_argument("--value", type=int, default=None,
                        help="override the planned alternate value")
    parser.add_argument("--home", default=None,
                        help="BANK:PROGRAM the loaded preset lives at — "
                             "needed by `undo` and `test`'s T3")
    parser.add_argument("--elsewhere", default=None,
                        help="BANK:PROGRAM of a different preset, for T3")
    parser.add_argument("--unconfirmed", action="store_true",
                        help="acknowledge that a stream-20 poke to these ids "
                             "has never been sent by this project")
    args = parser.parse_args()

    if os.environ.get("OSMOSE_ALLOW_APP") != "1":
        import subprocess
        # `[o]smose` AND NOT `osmose`: `pgrep -f` matches the FULL command
        # line, so a plain pattern matches any shell whose own arguments
        # contain it — including the ssh invocation that ran this probe.
        running = subprocess.run(["pgrep", "-f", "[o]smose.qt.app"],
                                 capture_output=True, text=True, check=False)
        if running.stdout.strip():
            raise SystemExit(
                "the surface app is running and holds the ports.\n"
                "  On the Pi: sudo systemctl stop lightdm   (and start it "
                "again afterwards)\n"
                "  session.sh's `while true` restarts the app, so killing "
                "the process is not enough.")

    link = Link()
    return COMMANDS[args.action](link, args)


if __name__ == "__main__":
    sys.exit(main())
