#!/usr/bin/env python3
"""Can one parameter be READ, instead of asking for the whole 620-message dump?

    python3 scripts/probe_relative.py            # the experiment
    python3 scripts/probe_relative.py --cc 83    # ...on another control

THE QUESTION. There is no per-parameter read in the protocol. ccTask offers
configToMidi, userToMidi, sysToMidi and loadsToMidi and nothing narrower, and
the ccStream/sData poke primitive is write-only — so learning one value today
costs a whole configuration dump, ~620 messages and ~1.4 seconds.

One unexplored path might change that. `CH_RELATIVE = 1` has been defined in
haken.py since the beginning and is used nowhere. docs/OSMOSE_MIDI_PROTOCOL.md
records that channel 2 carries RELATIVE versions of the channel-1 controls, and
that the device echoes the resulting ABSOLUTE value back on channel 1. If a
delta meaning "no change" is accepted, that echo is a read: two messages instead
of six hundred, for 25 of the surface's 35 parameters — all six macros, the six
FX dials, FX mix, EQ, both gains and the compressor block. It would not reach
the ten stream-20 pokes (FX algorithm, bend range, pedals, preserve flags),
which have no channel-1 form at all.

WHAT IT TRIES. Nobody has written down which value means "no change" here, and
the two conventions in the wild disagree: binary-offset encodings use 0, while
two's-complement and sign-magnitude both centre on 64. So both are tried, one
at a time, each fully checked and undone before the next.

THE RISK, PLAINLY. If neither is a no-op on this device then this WRITES a
parameter rather than reading one. That is why the target is EQ tilt by
default — a tone change, documented as 64=flat, and restorable — rather than a
gain, and why step 4 puts the original value back whatever happened, including
on Ctrl-C. It is also why the before/after comparison is against a real dump
rather than against what we think we sent.

The Osmose diverges from the header in exactly this area — Expressive E put its
controls on channel 1 where the header specifies channel 2 and 16 — so a flat
"no, channel 2 does nothing here" is a perfectly good result and worth writing
down. Per CLAUDE.md: always confirm the stimulus occurred before concluding
from silence, so a missing dump is a hard error here and never a "no echo".

WHICH PORT, AND WHY THERE IS NO CHOICE OF ONE. **Everything is sent to the
HAKEN port.** Channel 2's relative controls, the channel-1 echo and
`configToMidi` are all the Haken protocol, and the play port carries none of
it — it is the keybed's OUTPUT and does not accept MIDI in at all (four notes
at velocity 127, in two modes, with somebody listening: silence). A `--port`
flag here would be an option to send the experiment somewhere it cannot happen.

**THE ECHO IS LISTENED FOR ON BOTH PORTS**, and that is the half that matters.
This probe's entire result is a judgement about silence — *"NOT READABLE.
Nothing moved and nothing came back"* is one of its four verdicts — and a reply
arriving on a port nobody opened is indistinguishable from no reply at all. The
echo has only ever been seen on the Haken port; if it ever shows up on the
other one, this run says which, rather than reporting a negative.

PRECONDITIONS. `usb haken mode` must be `2/3 note & matrix` or nothing answers
at all, and the surface app must not be running — two clients interleaving
configToMidi requests corrupts both captures, which is what SCAN_LOCK is for.

Created 2026-07-30. Records its answer in docs/OSMOSE_MIDI_PROTOCOL.md.
Given the second listener 2026-08-02.
"""

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import decode  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN, OSMOSE_KEYS  # noqa: E402

# The same lock the scanner and the app take. Two clients asking for
# configToMidi at once corrupts both captures.
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

# EQ tilt. Documented by Expressive E, 64 = flat, and a tone change rather than
# a level jump if a candidate turns out to write instead of read.
DEFAULT_CC = int(haken.CC.EQ_TILT)

# The values a relative encoding might use for "no change".
#   0   binary-offset / "relative 2" styles
#   64  two's-complement and sign-magnitude both centre here
CANDIDATES = (0, 64)

# How long to listen for an echo after sending. A dump takes ~1.4s; an echo, if
# there is one, is a single CC and should be immediate.
ECHO_WINDOW = 0.5


class Link:
    """The Haken port, in and out — plus the play port, listening only.

    The second listener exists for one reason: this probe reports a NEGATIVE
    when nothing comes back, and a reply on a port nobody opened reads exactly
    like silence. It is not fatal for the play port to be missing — the
    experiment still runs — but the run says so, because the negative is then
    weaker than it looks.
    """

    def __init__(self) -> None:
        import rtmidi

        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        outs, ins = self.out.get_ports(), self.inp.get_ports()
        target_out, target_in = OSMOSE_HAKEN.match(outs), OSMOSE_HAKEN.match(ins)
        if target_out is None or target_in is None:
            raise SystemExit(f"no Osmose Haken port.\n  out: {outs}\n  in : {ins}")
        self.out.open_port(outs.index(target_out), name="relative")
        self.inp.open_port(ins.index(target_in), name="relative")
        self.inp.ignore_types(sysex=False, timing=False, active_sense=False)

        self.other = None
        self.other_name = OSMOSE_KEYS.match(ins)
        if self.other_name == target_in:
            # ONE NAME MATCHING BOTH SPECS is what a host with a single
            # undifferentiated "Osmose" port does — `PortSpec.match` falls
            # through to the only candidate. Opening it twice and calling one
            # of them "the play port" would manufacture exactly the false
            # comfort this second listener exists to remove.
            self.other_name = None
        if self.other_name:
            self.other = rtmidi.MidiIn()
            self.other.open_port(ins.index(self.other_name), name="relative-play")
            self.other.ignore_types(sysex=False, timing=False, active_sense=False)
        # PER-WINDOW BUFFER, PER-RUN TOTAL. `drain()` empties the buffer so
        # each echo window answers for itself; the total is what the report
        # can speak from without describing half a second and calling it a run.
        self.other_heard: list[mido.Message] = []
        self.other_total = 0

        # SAY WHICH PORTS BEFORE ANYTHING IS SENT. A probe that names no port
        # is not a measurement about this instrument.
        print(f"port haken  in  : {target_in}")
        print(f"port haken  out : {target_out}   <- everything is sent here")
        if self.other_name:
            print(f"port play   in  : {self.other_name}   (listening only)")
        else:
            print("port play   in  : NOT FOUND. A reply arriving there would read")
            print("                  as silence, and silence is one of this")
            print("                  probe's four verdicts.")
        print(flush=True)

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

    def dump(self, timeout: float = 10.0, quiet: float = 1.0):
        self.drain()
        self.out.send_message(haken.request_config_dump().bytes())
        return decode(self._collect(timeout, quiet))

    def send(self, message: mido.Message) -> None:
        self.out.send_message(message.bytes())

    def listen(self, seconds: float) -> list[mido.Message]:
        """Everything that arrives in a window, undecoded."""
        return self._collect(seconds, quiet=seconds)

    def _collect(self, timeout: float, quiet: float) -> list[mido.Message]:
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
                messages.append(mido.Message.from_bytes(item[0]))
            except (ValueError, IndexError):
                pass
        return messages

    def close(self) -> None:
        self.out.close_port()
        self.inp.close_port()
        if self.other is not None:
            self.other.close_port()


def value_of(dump, cc: int):
    return dump.ch1_cc.get(cc)


def require(dump, what: str) -> None:
    """Refuse to read anything into a window where nothing happened.

    Two of this project's wrong conclusions came from watch windows in which the
    stimulus never occurred. A dump that did not arrive is a broken run, not a
    negative result.
    """
    if not dump.ch1_cc:
        raise SystemExit(
            f"\nno channel-1 values came back {what}.\n"
            "  The device is not answering configToMidi. Check that `usb haken\n"
            "  mode` is `2/3 note & matrix` — it defaults to `3/3 disabled` —\n"
            "  and that the surface app is not holding the port.\n"
            "  NOTHING can be concluded from this run.")


def echo_for(messages: list[mido.Message], cc: int):
    """The absolute value the device reported back on channel 1, if any."""
    for message in messages:
        if (message.type == "control_change"
                and message.channel == haken.CH_CONTROL
                and message.control == cc):
            return message.value
    return None


def probe(link: Link, cc: int, candidate: int) -> dict:
    """Send one candidate no-op on channel 2 and report everything observed."""
    before = link.dump()
    require(before, f"before trying {candidate}")
    original = value_of(before, cc)

    link.drain()
    link.send(haken.control(cc, candidate, channel=haken.CH_RELATIVE))
    heard = link.listen(ECHO_WINDOW)
    # READ THE OTHER WIRE BEFORE THE NEXT DUMP, because `dump()` drains it.
    # This is what tells "the device did not echo" apart from "it echoed
    # somewhere nobody was looking" — the two are the same bytes on one port.
    heard_play = list(link.other_heard)

    after = link.dump()
    require(after, f"after trying {candidate}")

    return {"candidate": candidate,
            "before": original,
            "after": value_of(after, cc),
            "echo": echo_for(heard, cc),
            "echo_play": echo_for(heard_play, cc),
            "messages": len(heard),
            "messages_play": len(heard_play)}


def restore(link: Link, cc: int, value) -> None:
    """Put the control back where it was, on channel 1 where we know it lands."""
    if value is None:
        return
    link.send(haken.control(cc, value))
    time.sleep(0.2)


def report(results: list[dict], cc: int, both_ports: bool = True) -> None:
    print(f"\n  CC {cc} on channel 2 — is a no-op delta a READ?\n")
    print("    delta   value before   value after   moved   echo on ch1   msgs"
          "   play")
    print("    " + "-" * 70)
    for r in results:
        moved = "NO" if r["before"] == r["after"] else "YES"
        echo = "-" if r["echo"] is None else str(r["echo"])
        print("    %5d   %12s   %11s   %5s   %11s   %4d   %4d"
              % (r["candidate"], r["before"], r["after"], moved, echo,
                 r["messages"], r["messages_play"]))

    # THE ECHO ON THE OTHER WIRE, if there ever is one. Nothing has been seen
    # there and this line is expected to stay quiet; it is here so that a
    # negative below is a measurement and not an artefact of where we listened.
    stray = [r for r in results if r["echo_play"] is not None]
    if stray:
        print("\n  ** THE ECHO CAME BACK ON THE PLAY PORT **, for delta(s) "
              f"{[r['candidate'] for r in stray]}.")
        print("  Nothing in this project has ever seen the protocol on that")
        print("  wire. Write it down before reading anything else here.")

    usable = [r for r in results
              if r["before"] == r["after"] and r["echo"] is not None]
    print()
    if usable:
        best = usable[0]
        print(f"  READABLE. delta {best['candidate']} left the value alone and the "
              f"device echoed {best['echo']} back on channel 1 of the HAKEN port.")
        print("  That is a two-message read of one parameter, against ~620 for a "
              "full dump.")
    elif any(r["echo"] is not None for r in results):
        print("  An echo came back, but the value MOVED — channel 2 is live and "
              "these deltas are not no-ops.")
        print("  Worth trying other candidates before concluding; the value was "
              "restored either way.")
    elif any(r["before"] != r["after"] for r in results):
        print("  The value moved with no echo. Channel 2 writes here and does "
              "not report back.")
    else:
        where = ("ON EITHER PORT" if both_ports
                 else "on the haken port — AND THE PLAY PORT WAS NEVER OPEN")
        print(f"  NOT READABLE. Nothing moved and nothing came back {where},")
        print("  so channel 2 is inert on this device")
        print("  for these deltas — which is consistent with Expressive E having "
              "moved control to channel 1.")
    print("\n  Record this in docs/OSMOSE_MIDI_PROTOCOL.md either way. "
          "A proven no is worth as much as a yes.\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cc", type=int, default=DEFAULT_CC,
                        help=f"channel-1 CC to probe (default {DEFAULT_CC}, EQ tilt)")
    args = parser.parse_args()

    if SCAN_LOCK.exists():
        raise SystemExit(
            f"{SCAN_LOCK} exists — something else is driving the Osmose.\n"
            "  Stop the surface app first: two clients interleaving "
            "configToMidi corrupts both captures.")

    link = Link()
    SCAN_LOCK.write_text(f"{os.getpid()}\n")
    original = None
    try:
        opening = link.dump()
        require(opening, "on the opening read")
        original = value_of(opening, args.cc)
        print(f"  preset {opening.preset_name!r}, CC {args.cc} = {original}")
        if original is None:
            raise SystemExit(
                f"\nCC {args.cc} is not in this device's dump, so there is "
                "nothing to watch.\n  Pick another with --cc.")

        results = []
        for candidate in CANDIDATES:
            results.append(probe(link, args.cc, candidate))
            restore(link, args.cc, original)   # between candidates, not just at the end
        report(results, args.cc, both_ports=link.other is not None)
        if link.other is not None:
            print(f"  the play port carried {link.other_total} message(s) across "
                  f"the whole run;\n  none of them a channel-1 echo unless the "
                  f"line above says otherwise.\n")
    finally:
        # Whatever happened, and including Ctrl-C: put it back and let go.
        restore(link, args.cc, original)
        link.close()
        SCAN_LOCK.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
