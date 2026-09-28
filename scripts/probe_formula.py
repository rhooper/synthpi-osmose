#!/usr/bin/env python3
"""Can this Osmose's FORMULAS be read, and can they be WRITTEN?

WHICH PORTS, AND WHY BOTH. Everything is sent to the HAKEN port, because that
is the only wire the EaganMatrix listens on — the play port takes no MIDI in at
all, measured, four notes and silence. The PLAY port is opened LISTENING ONLY
even so: several verdicts here are negatives drawn from what did not come back,
and a reply arriving on a port nobody opened reads exactly like silence.

Usage — the order IS the safety argument and not a suggestion:

    probe_formula.py read     # F1  — does stream 19 come back at all?
    probe_formula.py sweep    # F1b — which selectors answer, does the echo track?
    probe_formula.py survive  # F1c — does the cursor outlive a recall?
    probe_formula.py uses     # F2  — ccMacrUses, one message, read-only
    probe_formula.py undo     # F3  — THE CONTROL. Read, recall, read. Writes NOTHING.
    probe_formula.py write --yes   # F4 — the first formula bytes ever sent here
"""
# probe_formula.py — the formula ladder. The usage is in the docstring above;
# it is NOT repeated here, because two copies of an argument list are two copies
# that drift.
#
# EVERYTHING BEFORE `write` IS READ-ONLY. `read`, `sweep`, `survive`, `uses`
# and `undo` send only a formula SELECTOR, a dump REQUEST and preset RECALLS —
# all measured, all already sent by this project a thousand times. The selector
# is a cursor and not an edit: it was measured on 2026-07-31 to leave macros and
# EQ tilt identical either side.
#
# ─── WHY `undo` MUST PASS BEFORE `write` RUNS ───────────────────────────────
#
# This project's rule: *when a probe's undo IS the message under test, a failure
# and a clean run look identical.* Removal of a matrix cell had that problem —
# `ccMatVal` 0 is both the operation and its own undo — and it was broken by
# leaning on an ALREADY-MEASURED fact, that a recall discards a matrix edit.
#
# A formula write needs the same escape, and nobody has ever established it.
# `undo` is that measurement and it sends no pokes at all: read formula A, recall
# the same slot, read formula A again, compare id for id. If they are identical,
# a recall restores a formula and `write` has a real undo. **If they are NOT,
# the only remaining undo is stream 19 itself — the message under test — and the
# honest action is to stop and say so.**
#
# ─── WHY `write` AIMS AT A FORMULA NOTHING REFERENCES ───────────────────────
#
# Stronger than the matrix `create` probe managed. There are 44 formula slots
# and a preset typically names ~11, so a letter NO cell in the loaded patch
# refers to can be chosen from the patch points — and a write into it is
# INAUDIBLE by construction, whether or not it lands. `create` had to write into
# a live sound and rely on the recall.
#
# ─── THE BOUND ON EVERY NEGATIVE HERE ───────────────────────────────────────
#
# "Ignored" and "not implemented" are the same bytes. Every silence below is
# reported as *this firmware did not answer in this window*, never as *the
# Osmose cannot do this* — and the firmware is printed with the verdict so a
# later reader knows what it was measured against.

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.core import patch_points  # noqa: E402
from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import decode  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN, OSMOSE_KEYS  # noqa: E402

#: The heartbeat that proves the wire is live. Every verdict here is a
#: comparison or a silence, and a silence off a dead port is worth nothing.
HEARTBEAT_CC = 111

#: `ccMacrUses` — which macros a preset actually uses, answered in
#: stream 18. NOT in `haken.CC`, which is why it is a literal here
#: rather than an enum member: adding it to that enum would be a
#: claim about a message this project has never sent, and the enum
#: tracks the header rather than this probe's ambitions.
MACR_USES_CC = 36


def refuse_unless_formula_safe(message: mido.Message, *, writing: bool) -> None:
    """The allow list. Nothing reaches the wire that is not on it.

    A DENY LIST CANNOT WORK HERE for the reason `probe_standard_midi.py`
    records about sysex: the safe and the destructive forms differ by one byte.
    `ccStream` 19 followed by a poly-pressure pair is a formula write; the same
    `ccStream` with a different number is a write into a stream nobody here has
    decoded, and `ccTask` 8 is a FLASH commit that takes the calibration and the
    tuning map with it.
    """
    if message.type == "control_change":
        allowed = {int(haken.CC.FORM_SEL), int(haken.CC.TASK),
                   int(haken.CC.BANK_H), MACR_USES_CC,
                   int(haken.CC.STREAM), int(haken.CC.MAT_OP)}
        if message.control not in allowed:
            raise SystemExit(f"REFUSED: ch{message.channel + 1} cc "
                             f"{message.control} is not on this probe's list.")
        if message.control == int(haken.CC.TASK):
            safe = {int(haken.Task.CONFIG_TO_MIDI)}
            if message.value not in safe:
                raise SystemExit(
                    f"REFUSED: ccTask {message.value}. Only configToMidi "
                    f"({int(haken.Task.CONFIG_TO_MIDI)}) is asked for here — "
                    "task 8 writes FLASH and takes the calibration and the "
                    "tuning map with it.")
        if message.control == int(haken.CC.STREAM) and not writing:
            raise SystemExit("REFUSED: a ccStream in a READ-ONLY action. "
                             "Only `write` may open a stream.")
    elif message.type == "polytouch":
        if not writing:
            raise SystemExit("REFUSED: an sData pair in a READ-ONLY action.")
    elif message.type != "program_change":
        raise SystemExit(f"REFUSED: {message.type} is not on the list.")


class Link:
    """The Haken port, in and out — plus the play port, listening.

    The second listener is opened because several verdicts here are negatives,
    and a reply on a port nobody opened reads exactly like silence.
    """

    def __init__(self) -> None:
        import rtmidi

        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        outs, ins = self.out.get_ports(), self.inp.get_ports()
        target_out, target_in = OSMOSE_HAKEN.match(outs), OSMOSE_HAKEN.match(ins)
        if target_out is None or target_in is None:
            raise SystemExit(f"no Osmose Haken port.\n  out: {outs}\n  in : {ins}")
        self.out.open_port(outs.index(target_out), name="formula")
        self.inp.open_port(ins.index(target_in), name="formula")
        self.inp.ignore_types(sysex=False, timing=False, active_sense=False)

        self.other = None
        self.other_name = OSMOSE_KEYS.match(ins)
        if self.other_name == target_in:
            self.other_name = None
        if self.other_name:
            self.other = rtmidi.MidiIn()
            self.other.open_port(ins.index(self.other_name), name="formula-play")
            self.other.ignore_types(sysex=False, timing=False, active_sense=False)
        self.other_total = 0
        self.heartbeats = 0
        self.writing = False

        print(f"port haken  in  : {target_in}")
        print(f"port haken  out : {target_out}   <- everything is sent here")
        if self.other_name:
            print(f"port play   in  : {self.other_name}   (listening only)")
        else:
            print("port play   in  : NOT FOUND — a reply arriving there would")
            print("                  read as silence, and several verdicts here")
            print("                  are silences.")
        print(flush=True)

    def send(self, message: mido.Message) -> None:
        refuse_unless_formula_safe(message, writing=self.writing)
        self.out.send_message(message.bytes())
        time.sleep(0.004)

    def poll_other(self) -> None:
        if self.other is None:
            return
        while True:
            item = self.other.get_message()
            if item is None:
                return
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

    def read_formula(self, selector: int, *, timeout: float = 14.0):
        """Select one formula and ask for the configuration that describes it.

        THE SELECTOR IS A CURSOR AND NOT AN EDIT — measured 2026-07-31: macros
        and EQ tilt were identical either side of one.
        """
        self.drain()
        self.send(haken.control(haken.CC.FORM_SEL, selector,
                                channel=haken.CH_CONFIG))
        self.send(haken.task(haken.Task.CONFIG_TO_MIDI))
        messages = self.collect(timeout, quiet=1.0)
        return decode(messages), messages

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
              f"cc{HEARTBEAT_CC} heartbeat.\n     Every silence in this run is "
              "therefore uninterpretable. Re-run.")
        return False


def formulas_of(dump) -> dict:
    return dict(getattr(dump, "formulas", {}) or {})


def describe(dump) -> str:
    forms = formulas_of(dump)
    return (f"{len(dump.messages) if hasattr(dump, 'messages') else '?'} msgs, "
            f"streams {sorted(dump.streams_seen)}, "
            f"formulas {sorted(forms)} "
            f"({sum(len(v) for v in forms.values())} ids)")


# ── F1 ───────────────────────────────────────────────────────────────────────

def cmd_read(link: Link, args) -> int:
    """Does this firmware answer a formula request at all?"""
    print("F1 — ccFormSel then configToMidi. Reads only.\n")
    baseline, raw0 = link.read_formula(0 if args.selector is None
                                       else args.selector)
    print(f"  selector {args.selector if args.selector is not None else 0}: "
          f"{describe(baseline)}")
    print(f"  firmware: {baseline.firmware or 'not stated'}")
    print(f"  messages: {len(raw0)}")
    got = 19 in baseline.streams_seen
    print()
    print("─" * 68)
    if got:
        forms = formulas_of(baseline)
        print(f"  STREAM 19 ARRIVED. {len(forms)} formula(s), ids: "
              f"{sorted(next(iter(forms.values())))[:12]}…"
              if forms else "  STREAM 19 ARRIVED but decoded no ids.")
    else:
        print("  NO STREAM 19 in the answer. On THIS firmware, in this window.")
        print("  That is not 'formulas are unreadable' — it is this request,")
        print("  this firmware, this moment.")
    link.liveness("F1")
    return 0


# ── F1b ──────────────────────────────────────────────────────────────────────

def cmd_sweep(link: Link, args) -> int:
    """Which selectors answer, and does the echo track the selection?"""
    print(f"F1b — selectors {args.low}..{args.high}. Reads only.\n")
    seen = {}
    for selector in range(args.low, args.high + 1):
        dump, _ = link.read_formula(selector, timeout=12.0)
        forms = formulas_of(dump)
        echo = dump.ch16_cc.get(int(haken.CC.FORM_SEL))
        ids = sorted(next(iter(forms.values()))) if forms else []
        seen[selector] = (echo, len(ids))
        print(f"  sel {selector:>3}  echo {echo!s:>5}  "
              f"{'stream19' if 19 in dump.streams_seen else '   —    '}  "
              f"{len(ids):>3} ids")
    print()
    print("─" * 68)
    tracking = [s for s, (echo, _) in seen.items() if echo == s]
    answered = [s for s, (_, n) in seen.items() if n]
    print(f"  answered with ids : {answered}")
    print(f"  echo TRACKED the selection at: {tracking}")
    if answered and not tracking:
        print("  The echo did NOT track — so the reply cannot be attributed to")
        print("  the selector that asked for it, and every formula read in this")
        print("  project needs a different way to know what it is looking at.")
    link.liveness("F1b")
    return 0


# ── F1c ──────────────────────────────────────────────────────────────────────

def cmd_survive(link: Link, args) -> int:
    """Does the formula cursor outlive a preset recall?"""
    print("F1c — set a selector, recall a preset, read the echo. Reads only.\n")
    link.read_formula(args.selector)
    print(f"  cursor set to {args.selector}")
    link.recall(args.bank, args.program)
    print(f"  recalled bank {args.bank} program {args.program}")
    link.drain()
    link.send(haken.task(haken.Task.CONFIG_TO_MIDI))
    after = decode(link.collect(14.0, quiet=1.0))
    echo = after.ch16_cc.get(int(haken.CC.FORM_SEL))
    print(f"  echo after the recall: {echo}")
    print(f"  stream 19 present    : {19 in after.streams_seen}")
    print()
    print("─" * 68)
    if echo == args.selector and 19 in after.streams_seen:
        print("  THE CURSOR SURVIVED. Every later dump carries stream 19 —")
        print("  +19% per snapshot — so anything setting it must park it.")
    else:
        print("  The cursor did NOT survive, so a formula read costs a fresh")
        print("  selector each time and the idle poll cannot inherit one.")
    link.liveness("F1c")
    return 0


# ── F2 ───────────────────────────────────────────────────────────────────────

def cmd_uses(link: Link, args) -> int:
    """`ccMacrUses` — which macros a preset actually uses. One message."""
    print("F2 — ccMacrUses. One message, reads only.\n")
    link.drain()
    link.send(haken.control(MACR_USES_CC, args.macro,
                            channel=haken.CH_CONFIG))
    answer = decode(link.collect(12.0, quiet=1.0))
    print(f"  macro {args.macro}: streams {sorted(answer.streams_seen)}")
    print(f"  stream 18 present: {18 in answer.streams_seen}")
    print()
    print("─" * 68)
    if 18 not in answer.streams_seen:
        print("  No stream 18 on this firmware in this window.")
    link.liveness("F2")
    return 0


# ── F3 — THE CONTROL ─────────────────────────────────────────────────────────

def cmd_undo(link: Link, args) -> int:
    """Is a RECALL an undo for a formula? Sends no pokes at all.

    This is the rung the writes are gated on, and it exists because this
    project's own rule says a probe whose undo IS the message under test cannot
    tell a failure from a clean run.
    """
    print("F3 — THE UNDO CONTROL. read -> recall -> read. Writes NOTHING.\n")
    before, _ = link.read_formula(args.selector)
    first = formulas_of(before).get(args.selector, {})
    print(f"  before: {len(first)} ids on formula {args.selector}")
    if not first:
        print("\n  NO IDS CAME BACK, so this rung cannot answer its question.")
        print("  Run `read` and `sweep` first and pick a selector that speaks.")
        link.liveness("F3")
        return 1

    link.recall(args.bank, args.program)
    print(f"  recalled bank {args.bank} program {args.program}")

    after, _ = link.read_formula(args.selector)
    second = formulas_of(after).get(args.selector, {})
    print(f"  after : {len(second)} ids")

    differing = {k: (first.get(k), second.get(k))
                 for k in set(first) | set(second)
                 if first.get(k) != second.get(k)}
    print()
    print("─" * 68)
    if not differing:
        print(f"  IDENTICAL, id for id, across a recall ({len(first)} ids).")
        print("  A RECALL IS A REAL UNDO FOR A FORMULA, so a write into one")
        print("  can be reversed by a message that is not the message under")
        print("  test. `write` is safe to run.")
        return 0
    print(f"  {len(differing)} ids DIFFER across a recall with nothing sent:")
    for key, (a, b) in sorted(differing.items())[:12]:
        print(f"    id {key:>3}: {a} -> {b}")
    print()
    print("  SO A RECALL IS NOT A CLEAN UNDO. Either the formula genuinely")
    print("  moves on its own — as ccLoopDetect does — or a recall does not")
    print("  restore it. Until that is separated, the only undo for a formula")
    print("  write is stream 19 itself, which is the message under test.")
    print("  DO NOT RUN `write`.")
    return 1


# ── F4 ───────────────────────────────────────────────────────────────────────

def cmd_write(link: Link, args) -> int:
    """The first formula bytes this project has ever sent.

    Into a formula NO cell of the loaded patch names, so it is inaudible
    whether or not it lands.
    """
    if not args.yes:
        raise SystemExit("write needs --yes. Run `undo` first and read it.")
    print("F4 — the first stream-19 poke. WRITES.\n")

    before, _ = link.read_formula(args.selector)
    held = formulas_of(before).get(args.selector, {})
    if not held:
        raise SystemExit(f"formula {args.selector} reports no ids; nothing to "
                         "compare a write against.")
    used = {p.value for p in patch_points.points(before.cells)}
    print(f"  formula {args.selector}: {len(held)} ids")
    print(f"  the patch's cells hold values: {sorted(used)}")

    # ENFORCED, NOT MERELY INTENDED. This file's header says the write aims at
    # a formula NOTHING references, which is the whole reason it is inaudible
    # whether or not it lands. That was a sentence in a comment and nothing in
    # the code until 2026-08-04 — a claim about safety that the program did not
    # keep. A cell holding `ccMatVal` N names formula N (1..22 are matA..matV,
    # 23..44 the primed set), so a selector present in `used` is a formula the
    # loaded sound is actually running.
    if args.selector in used:
        raise SystemExit(
            f"REFUSED: the loaded patch has a cell holding {args.selector}, so "
            f"formula {args.selector} is IN USE and a write to it is audible.\n"
            f"  Unused among 1..44 right now: "
            f"{sorted(set(range(1, 45)) - used)[:12]}…\n"
            "  Pick one of those with --selector. `--force-audible` is "
            "deliberately not offered.")

    poke_id = args.id
    was = held.get(poke_id)
    if was is None:
        raise SystemExit(f"id {poke_id} is not among the ids this formula "
                         f"reported ({sorted(held)[:16]}…) — pick one it does.")
    target = args.value if args.value is not None else (0 if was else 1)
    print(f"  id {poke_id}: {was} -> {target}")

    link.writing = True
    link.drain()
    for message in haken.poke(haken.Stream.FORM_POKE, poke_id, target):
        link.send(message)
    link.writing = False
    link.collect(6.0, quiet=1.0)

    after, _ = link.read_formula(args.selector)
    now = formulas_of(after).get(args.selector, {})
    landed = now.get(poke_id)
    differing = {k: (held.get(k), now.get(k))
                 for k in set(held) | set(now) if held.get(k) != now.get(k)}

    print()
    print("─" * 68)
    print(f"  id {poke_id} reads back: {landed}   (asked for {target})")
    print(f"  ids differing in the whole formula: {len(differing)}")
    for key, (a, b) in sorted(differing.items())[:12]:
        print(f"    id {key:>3}: {a} -> {b}")

    print("\n  restoring by RECALL — the undo F3 proved, which uses neither")
    print("  ccStream 19 nor sData.")
    link.recall(args.bank, args.program)
    restored, _ = link.read_formula(args.selector)
    back = formulas_of(restored).get(args.selector, {})
    residue = {k: (held.get(k), back.get(k))
               for k in set(held) | set(back) if held.get(k) != back.get(k)}
    print(f"  after the recall, ids differing from the baseline: {len(residue)}")
    for key, (a, b) in sorted(residue.items())[:12]:
        print(f"    id {key:>3}: {a} -> {b}")

    print()
    if landed == target and len(differing) == 1:
        print("  THE WRITE LANDED, and it changed exactly the id it named.")
    elif landed == target:
        print(f"  The write landed AND {len(differing) - 1} other id(s) moved.")
        print("  A poke claims ONE id; anything else that moved is either the")
        print("  device's own arithmetic or a floor that moves on its own.")
    else:
        print("  THE WRITE DID NOT LAND on this firmware in this window.")
        print("  Ignored and unimplemented are the same bytes.")
    if not residue:
        print("  And the recall put it back exactly.")
    link.liveness("F4")
    return 0


COMMANDS = {"read": cmd_read, "sweep": cmd_sweep, "survive": cmd_survive,
            "uses": cmd_uses, "undo": cmd_undo, "write": cmd_write}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=sorted(COMMANDS))
    parser.add_argument("--selector", type=int, default=1)
    parser.add_argument("--low", type=int, default=0)
    parser.add_argument("--high", type=int, default=8)
    parser.add_argument("--bank", type=int, default=31)
    parser.add_argument("--program", type=int, default=29)
    parser.add_argument("--macro", type=int, default=1)
    parser.add_argument("--id", type=int, default=38)
    parser.add_argument("--value", type=int, default=None)
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()

    if os.environ.get("OSMOSE_ALLOW_APP") != "1":
        import subprocess
        # `[o]smose` AND NOT `osmose`: `pgrep -f` matches the FULL command
        # line, so a plain pattern matches any shell whose own arguments
        # contain it — including the ssh invocation that ran this probe. That
        # reports the app as running on a Pi where it is stopped, which is a
        # refusal nobody can clear. The bracket cannot match itself.
        running = subprocess.run(["pgrep", "-f", "[o]smose.qt.app"],
                                 capture_output=True, text=True,
                                 check=False)
        if running.stdout.strip():
            raise SystemExit(
                "the surface app is running and holds the ports.\n"
                "  On the Pi: sudo systemctl stop lightdm   (and start it "
                "again afterwards)\n"
                "  session.sh's `while true` restarts the app, so killing the "
                "process is not enough.")

    link = Link()
    return COMMANDS[args.action](link, args)


if __name__ == "__main__":
    sys.exit(main())
