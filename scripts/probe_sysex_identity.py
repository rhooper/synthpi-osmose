#!/usr/bin/env python3
"""ONE QUESTION: does this firmware answer MIDI's own Identity Request?

    python3 scripts/probe_sysex_identity.py            # 15s window
    python3 scripts/probe_sysex_identity.py --window 30

Created 2026-08-04, as a SIMPLE re-verification of a negative several documents
rest on. `probe_standard_midi.py sysex` asks four standard questions with a
dump-capable rig behind it; this asks one, with nothing behind it, so that the
method fits on a screen and a reader can check it rather than trust it.

SENDS EXACTLY ONE MESSAGE: `F0 7E 7F 06 01 F7`, Universal Non-Real Time,
all-call device id. It is a question and states nothing.

─── WHY A NAIVE VERSION OF THIS SCRIPT WOULD REPORT THE RIGHT ANSWER FOR THE
    WRONG REASON ───────────────────────────────────────────────────────────

**rtmidi IGNORES SYSEX BY DEFAULT.** A script that opens a port, sends the
request and prints "nothing came back" is describing its own library, not the
instrument — the reply would have been discarded before `get_message` ever saw
it. Every port here is opened with `ignore_types(sysex=False, timing=False,
active_sense=False)` and the run PRINTS that it did, because the reader's
confidence in a negative rests on it and on nothing else visible in the output.
`osmose/wire/backend_usb.py` does the same for the app's own ports.

**AND A REPLY ON A PORT NOBODY OPENED READS EXACTLY LIKE SILENCE.** This is a
recorded method flaw in this repository — `probe_favourite.py watch` listened
on one port — so this opens EVERY input whose name identifies it as an Osmose
and listens on all of them at once. The full enumeration is printed: what was
found, what was opened, what was not. Ports are matched by NAME and never by
index (`osmose/wire/ports.py`); the index is used only to open the port the
name was found at.

**THE LIVENESS CONTROL IS WHAT MAKES A SILENCE A RESULT.** The Haken port
volunteers `ch16 cc 111` (`ccEdState`) about every 10.05 s, unprompted. If none
of it arrives, this run cannot tell a refusal from a port that was never
delivering, and it REFUSES TO CONCLUDE rather than reporting the silence it
came for. The default window is longer than the heartbeat's period for that
reason: a window shorter than 10 s can fail the control by construction and
would make an honest run look like a broken instrument.

**WHAT A NEGATIVE HERE IS BOUNDED TO.** *This firmware did not answer within N
seconds* — never *the Osmose does not implement Identity Request*. Ignored and
not-implemented are the same bytes on the wire and nothing here separates them.
It is also NOT a statement about whether the instrument ever VOLUNTEERS a
sysex: no amount of asking can settle that, and the app's MIDI ring
(`osmose/wire/ring.py`) is the unbounded version of that question.

The prior written finding, which this exists to re-verify: no reply on either
port at any of the 128 device ids (2026-08-02), no reply to any of four
standard requests (2026-08-04), and no `0xF0` in 45,029 committed corpus
messages across eight captures.
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from osmose.wire.ports import OSMOSE_HAKEN, OSMOSE_KEYS  # noqa: E402

#: MIDI 1.0's universal Identity Request, all-call. THE ONLY MESSAGE THIS
#: SCRIPT MAY TRANSMIT, enforced below as an allow list of one.
IDENTITY_REQUEST = [0xF0, 0x7E, 0x7F, 0x06, 0x01, 0xF7]

#: The unprompted traffic that proves the listener live: `ccEdState` on channel
#: 16 of the Haken port, about every 10.05 s. Named here so the readout can say
#: which message satisfied the control rather than printing a bare count.
HEARTBEAT_CC = 111

#: The same lock `probe_standard_midi.py` and the scanner take. A dump landing
#: inside the window is not an answer, and a run judging on silence is exactly
#: the run that must not have somebody else's traffic in it.
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

#: Never transmit while a preset change is underway — the one rule this
#: instrument does not forgive. A busy wire is what a preset change looks like
#: from here, so the request waits for silence and the run is WASTED rather
#: than sent into one.
QUIET_NEEDED, QUIET_PATIENCE = 0.6, 20.0


def refuse_unless_identity_request(message: list[int]) -> None:
    """An ALLOW LIST OF ONE. Anything else raises, and that is the point.

    Not caution for its own sake, and not a deny list for a measured reason:
    the dangerous forms are not visibly dangerous. `HakenMidi.h`:110 annotates
    `SysEx = 0xf0` as the old preset-file sysex, superseded by sData, so this
    instrument's family has a legacy sysex whose payload is A PRESET — a
    malformed message here is a write, not a no-op. And under the universal
    header `F0 7E 7F 08 01 …` is a *bulk tuning dump*, one byte from the
    request for one, which OVERWRITES a tuning table.

    So this states the six bytes it will send and refuses every other sequence,
    which is the only form of the guard that still holds when somebody edits
    this file next year. `probe_standard_midi.py`'s allow list is four
    questions long and shaped the same way; this script asks one, so its list
    is one.
    """
    if message != IDENTITY_REQUEST:
        raise SystemExit(
            "REFUSED: this script sends exactly one message, "
            f"{' '.join(f'{b:02X}' for b in IDENTITY_REQUEST)}.\n"
            "  See `refuse_unless_identity_request` — the allow list is one "
            "question long,\n  because a deny list cannot work here: the "
            "instrument's own legacy sysex\n  carries a PRESET, and a bulk "
            "tuning dump is one byte from the request for one.")


def refuse_if_the_app_is_running() -> None:
    """The panel holds both ports open and polls the device every ten seconds.

    REFUSE RATHER THAN FIGHT IT FOR THE PORT. Two clients interleaving requests
    corrupts both captures, and the idle poll's ~605-message answer landing in
    this window is the one thing that could turn a real negative into a wrong
    positive.

    **ON THE PI, KILLING THE PROCESS IS NOT ENOUGH** — the app is the whole X
    session and `deploy/pi/session.sh` runs it under `while true`, so it comes
    straight back. `sudo systemctl stop lightdm` is the way, and
    `sudo systemctl start lightdm` puts the panel back afterwards.
    """
    try:
        # `check=False` is the whole point: pgrep exits 1 when it finds
        # nothing, which here is the GOOD case — the app is down and the run
        # may proceed.
        found = subprocess.run(["pgrep", "-f", "osmose.qt.app"], check=False,
                               capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        print("  (could not run pgrep — the app was NOT checked for)")
        return
    pids = found.stdout.split()
    if pids:
        raise SystemExit(
            f"the surface is running (pid {', '.join(pids)}) — it holds both "
            "ports open and\n  polls the device every ten seconds. Stop it "
            "first:\n\n"
            "    sudo systemctl stop lightdm     # on the Pi: the app IS the X "
            "session,\n"
            "                                    # and session.sh's `while "
            "true` restarts a\n"
            "                                    # killed process\n\n"
            "  ...and put it back afterwards with `sudo systemctl start "
            "lightdm`.")
    if SCAN_LOCK.exists():
        raise SystemExit(f"{SCAN_LOCK} exists — something else is driving the "
                         "Osmose.\n  Remove it if that is stale.")


def describe(raw: list[int]) -> str:
    """Name a message, one-based channel. Says what it IS, never what it MEANS.

    The channel is part of the name and not a detail: on this instrument `0xAF`
    is the configuration bulk carrier and `0xA1` is a finger, same nibble,
    opposite subject. `probe_standard_midi.py listen` printed the ch16
    heartbeat as channel 1 for its whole existence by masking it away.
    """
    if not raw:
        return "(empty)"
    if raw[0] >= 0xF0:
        return {0xF0: "SYSEX", 0xF8: "clock", 0xFA: "start", 0xFC: "stop",
                0xFE: "active sense"}.get(raw[0], f"system {raw[0]:#04x}")
    status, channel = raw[0] & 0xF0, (raw[0] & 0x0F) + 1
    name = {0x80: "note off", 0x90: "note on", 0xA0: "poly pressure",
            0xB0: "cc", 0xC0: "program change", 0xD0: "chan pressure",
            0xE0: "bend"}.get(status, f"status {status:#04x}")
    return f"ch{channel} {name} {' '.join(str(b) for b in raw[1:])}"


class Listeners:
    """Every Osmose input, open at once, with nothing ignored."""

    def __init__(self) -> None:
        import rtmidi

        probe = rtmidi.MidiIn()
        self.all_inputs = probe.get_ports()
        probe.delete()

        # EVERY port that names the instrument, not the two this project has
        # names for. A reply on a port nobody opened reads as silence, and the
        # spec objects answer "which of these is the Haken one" — a different
        # question from "which of these is the Osmose at all".
        labels = {}
        for spec in (OSMOSE_HAKEN, OSMOSE_KEYS):
            found = spec.match(self.all_inputs)
            if found is not None:
                labels[found] = spec.label
        self.opened: list[tuple[str, str, object]] = []
        self.skipped: list[str] = []
        for index, name in enumerate(self.all_inputs):
            if "osmose" not in name.lower():
                self.skipped.append(name)
                continue
            port = rtmidi.MidiIn()
            port.open_port(index, name="sysex-identity")
            # THE LINE THE WHOLE RESULT RESTS ON. rtmidi discards sysex by
            # default, so without this the reply — if there were one — would
            # never reach `get_message` and the run would report the library's
            # behaviour as the instrument's.
            port.ignore_types(sysex=False, timing=False, active_sense=False)
            self.opened.append((labels.get(name, "osmose"), name, port))
        if not self.opened:
            raise SystemExit(
                "NO OSMOSE INPUT PORT AT ALL — this run is UNOBSERVED, not a "
                "negative.\n"
                f"  inputs: {self.all_inputs}\n\n"
                "  Nothing was sent and nothing can be concluded. Confirm the "
                "instrument is\n  attached to THIS machine and powered on.")

        out = rtmidi.MidiOut()
        self.all_outputs = out.get_ports()
        # SEND ON THE HAKEN PORT: the engine listens there and nowhere else.
        target = OSMOSE_HAKEN.match(self.all_outputs)
        if target is None:
            raise SystemExit("no Osmose Haken OUTPUT port — the engine listens "
                             f"there and nowhere else.\n  outputs: "
                             f"{self.all_outputs}")
        out.open_port(self.all_outputs.index(target), name="sysex-identity")
        self.out, self.out_name = out, target
        self.heard: list[tuple[float, str, list[int]]] = []
        self.started = time.monotonic()

    def poll(self) -> None:
        for label, _name, port in self.opened:
            while True:
                item = port.get_message()
                if item is None:
                    break
                self.heard.append((time.monotonic() - self.started, label,
                                   list(item[0])))

    def listen_for(self, seconds: float) -> None:
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            self.poll()
            time.sleep(0.001)

    def wait_until_quiet(self) -> bool:
        """True once the wire has been silent for `QUIET_NEEDED`."""
        started = last = time.monotonic()
        while time.monotonic() - started < QUIET_PATIENCE:
            before = len(self.heard)
            self.poll()
            if len(self.heard) != before:
                last = time.monotonic()
            elif time.monotonic() - last >= QUIET_NEEDED:
                self.heard.clear()
                return True
            time.sleep(0.005)
        return False

    def send(self, message: list[int]) -> None:
        refuse_unless_identity_request(message)
        print(f"    -> {' '.join(f'{b:02X}' for b in message)}   "
              "Identity Request, all-call (0x7F)")
        self.out.send_message(message)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--window", type=float, default=15.0,
        help="seconds to listen after the request (default 15 — LONGER THAN "
             "THE 10.05s HEARTBEAT ON PURPOSE, so the liveness control cannot "
             "fail by construction)")
    args = parser.parse_args()

    # FLUSHED, because the next call may raise: stdout is block-buffered when
    # this is piped or run over ssh, and a refusal printed to stderr would
    # otherwise arrive AHEAD of the banner that says what was being attempted.
    print("\n── does this firmware answer MIDI's Identity Request? "
          + "─" * 19 + "\n", flush=True)
    refuse_if_the_app_is_running()

    link = Listeners()
    # EVERY announcement here LEADS with the word `port`, which is a rule of
    # this directory and not a style: `tests/test_probe_ports.py` reads these
    # prints, and a transcript without a named port cannot be read back later.
    # The Osmose has two wires carrying different things — that is how the
    # velocity contradiction survived the life of this project.
    opened_names = {name: label for label, name, _p in link.opened}
    print(f"  every MIDI input on this machine ({len(link.all_inputs)}):")
    for name in link.all_inputs:
        label = opened_names.get(name)
        if label:
            print(f"    port {label:<12} in  : {name}   OPEN — listening")
        else:
            print(f"    not an Osmose, left shut : {name}")
    print(f"    port haken        out : {link.out_name}   <- the one message "
          "goes here")
    print(f"\n  listening on all {len(link.opened)} of them at once. A reply "
          "on a port nobody\n  opened reads exactly like silence.")
    print("  ignore_types(sysex=False, timing=False, active_sense=False) IS "
          "SET on every\n  one of them — rtmidi discards sysex by default, and "
          "without this line a\n  reply would be thrown away inside the "
          "library and reported as silence.")

    print("\n  waiting for the wire to go quiet before transmitting...")
    if not link.wait_until_quiet():
        raise SystemExit(
            "  the wire never went quiet — NOTHING WAS SENT.\n"
            "  Something is dumping, a preset change is underway, or somebody "
            "is playing.\n  That is the gate doing its job: never transmit "
            "while a preset change is\n  underway. Nothing can be concluded "
            "from this run.")
    print("  quiet.\n")

    link.send(IDENTITY_REQUEST)
    link.listen_for(args.window)
    link.poll()

    sysex = [(at, label, raw) for at, label, raw in link.heard if raw
             and raw[0] == 0xF0]
    others = [(at, label, raw) for at, label, raw in link.heard if raw
              and raw[0] != 0xF0]

    print(f"\n  what arrived in {args.window:.0f}s: {len(sysex)} sysex, "
          f"{len(others)} other\n")
    for at, label, raw in link.heard:
        mark = "<-" if raw and raw[0] == 0xF0 else " ·"
        note = "" if raw and raw[0] == 0xF0 else "   (liveness — not an answer)"
        print(f"    {mark} +{at:6.3f}s  {label:12} {describe(raw)}{note}")
    if not link.heard:
        print("    NOTHING AT ALL, on any port.")

    heartbeats = [1 for _at, _label, raw in others
                  if len(raw) > 1 and (raw[0] & 0xF0) == 0xB0
                  and (raw[0] & 0x0F) == 15 and raw[1] == HEARTBEAT_CC]

    print("\n" + "─" * 72)
    print("  THE LIVENESS CONTROL")
    if heartbeats:
        print(f"    SATISFIED — {len(heartbeats)} x `ch16 cc {HEARTBEAT_CC}` "
              "(ccEdState), the Haken port's\n    unprompted ~10.05s "
              "heartbeat. The listener was demonstrably delivering.")
    elif others:
        print(f"    PARTLY — {len(others)} non-sysex message(s) arrived, so "
              "something was being\n    delivered, but none of it was the "
              f"`ch16 cc {HEARTBEAT_CC}` heartbeat this\n    control is "
              "denominated in. Weaker than a clean run and not nothing.")
    else:
        print("    FAILED — nothing at all arrived, not even the Haken port's "
              f"~10.05s\n    `ch16 cc {HEARTBEAT_CC}`.")

    print("\n  THE VERDICT")
    if sysex:
        print(f"    A SYSEX CAME BACK — {len(sysex)} message(s). THIS OVERTURNS "
              "A WRITTEN RESULT:\n    the identity and discovery entries in "
              "CLAUDE.md, `docs/TRAPS_INSTRUMENT.md`\n    and "
              "`docs/OSMOSE_MIDI_PROTOCOL.md` all rest on this negative. "
              "Capture the\n    bytes above and re-read them before anything "
              "is built on them.")
        return 0
    if not others:
        # REFUSE TO CONCLUDE. Confirming the stimulus occurred before
        # concluding from silence is one of this project's three named habits,
        # and two wrong conclusions here came from watch windows in which
        # nothing actually happened.
        print("    UNOBSERVED, NOT A NEGATIVE. Nothing whatsoever arrived, so "
              "this run cannot\n    tell a firmware that declined to answer "
              "from a port that was never\n    delivering. It says nothing "
              "either way.\n\n    Check the instrument is powered on, the "
              "MIDI/Thru switch is on MIDI, and\n    `usb haken mode` is "
              "`2/3 note & matrix` — then re-run with a longer\n    --window.")
        return 1
    print(f"    NO SYSEX REPLY within {args.window:.0f}s, with "
          f"{len(link.opened)} Osmose port(s) open and\n    nothing ignored. "
          "Consistent with the written finding.\n\n"
          "    Bounded: THIS FIRMWARE DID NOT ANSWER IN THAT WINDOW. Not `the "
          "Osmose does\n    not implement Identity Request` — ignored and "
          "unimplemented are the same\n    bytes on the wire and nothing here "
          "separates them.\n\n"
          "    And it says NOTHING about whether the instrument ever "
          "VOLUNTEERS a sysex.\n    That is a separate question, no request "
          "can settle it, and the app's MIDI\n    ring is the unbounded "
          "version of it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
