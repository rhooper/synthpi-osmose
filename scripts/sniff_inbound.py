#!/usr/bin/env python3
"""Count every inbound message from the Osmose, by PORT, channel and type.

    python3 scripts/sniff_inbound.py          # 18s, both ports
    python3 scripts/sniff_inbound.py 90       # ...for longer

WHICH PORT, AND WHY BOTH. Every Osmose input port this machine can see. That is
not thoroughness for its own sake — **the two ports are two different things**,
not two views of one instrument (`osmose/wire/ports.py`), and this script's
whole subject is *what does this instrument volunteer*. Opening one of them and
reporting the result as a fact about "the Osmose" is how the velocity
contradiction survived for the life of this project: Expressive E's claim and
ours each described a different wire, and neither said which.

    HAKEN (subport 1)   the configuration protocol, ch16 cc111 every 10.05s,
                        the keybed at fixed velocity 127, ccFracXYZ
    PLAY  (subport 0)   the keybed with REAL velocity, and — when nobody is
                        playing — absolutely nothing at all

So a count against a port LABEL is the only form of this measurement that means
anything, and every line below carries one.

IT FILTERS NOTHING, deliberately — no sysex, no clock, no active sensing. Those
are exactly what a normal transport hides, so they never appear in the app's own
view of the stream, and for most of this project's life this script was the ONLY
place in the repository that could have seen a clock. (It has since been aimed
at that: the instrument sends no real-time message of any kind, on either port.
`probe_standard_midi.py listen`.)

Read the output knowing that most of it is a CONFIG DUMP being decoded as
ordinary CCs — the app's idle poll asks for one every ten seconds, if the app is
running. What is interesting is anything that arrives when no dump is in flight,
and anything at all on the play port.

Created 2026-07-30. Given port labels 2026-08-02, when the two ports stopped
being interchangeable.
"""

import argparse
import collections
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import rtmidi  # noqa: E402

from osmose.wire.ports import OSMOSE_HAKEN, OSMOSE_KEYS  # noqa: E402


def label_for(name: str, names: list[str]) -> str:
    """`haken`, `play`, or the raw name — never a guess dressed as a fact.

    `name[-4:]` used to stand in for this, which on macOS reads "aken"/"Play"
    and on Linux reads "28:1"/"28:0". Both are the port, spelled unreadably —
    and a third Osmose-shaped port would have been given a label
    indistinguishable from a real one. `PortSpec.match` is what the app uses.
    """
    if OSMOSE_HAKEN.match(names) == name:
        return "haken"
    if OSMOSE_KEYS.match(names) == name:
        return "play"
    return name


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("seconds", nargs="?", type=float, default=18.0)
    seconds = parser.parse_args().seconds

    probe = rtmidi.MidiIn()
    names = probe.get_ports()
    probe.delete()

    wanted = [(i, n) for i, n in enumerate(names) if "osmose" in n.lower()]
    if not wanted:
        print(f"no Osmose input ports at all. Visible: {names}", file=sys.stderr)
        return 1

    opened = []
    print("OPENED, in full, before anything is counted:")
    for index, name in wanted:
        port = rtmidi.MidiIn()
        port.open_port(index, name="whatarrives")
        # NOTHING IGNORED. See the docstring — this is the point of the script.
        port.ignore_types(sysex=False, timing=False, active_sense=False)
        tag = label_for(name, names)
        print(f"  port {tag:<6} {name}")
        opened.append((tag, port))

    if len(opened) < 2:
        print("\n  ONLY ONE PORT IS OPEN. Whatever this reports is a fact about")
        print("  that wire and not about the instrument — the two ports carry")
        print("  different things, and absence here is not absence there.")

    print(f"\nlistening {seconds:.0f}s, filtering nothing...\n", flush=True)

    cc: collections.Counter = collections.Counter()
    other: collections.Counter = collections.Counter()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        for tag, port in opened:
            while True:
                item = port.get_message()
                if item is None:
                    break
                data = item[0]
                status = data[0] & 0xF0 if data[0] < 0xF0 else data[0]
                channel = (data[0] & 0x0F) + 1 if data[0] < 0xF0 else 0
                if status == 0xB0 and len(data) > 1:
                    cc[(tag, channel, data[1])] += 1
                else:
                    other[(tag, channel, hex(status))] += 1
        time.sleep(0.001)

    print("CONTROL CHANGES  (port, channel, cc) x count")
    for key, count in sorted(cc.items(), key=lambda x: -x[1])[:18]:
        print(f"   {key}  x{count}")
    print("\nOTHER  (port, channel, status) x count")
    for key, count in sorted(other.items(), key=lambda x: -x[1])[:10]:
        print(f"   {key}  x{count}")

    heard = {k[0] for k in cc} | {k[0] for k in other}
    silent = [tag for tag, _ in opened if tag not in heard]
    if silent:
        print(f"\n  NOTHING AT ALL on: {', '.join(silent)}")
        print("  For the PLAY port with nobody playing that is the expected")
        print("  answer and has been measured. For the HAKEN port it is not —")
        print("  it heartbeats ch16 cc111 every 10.05s, so silence there means")
        print("  `usb haken mode` is `3/3 disabled`, or something else holds")
        print("  the port, or this is not the port it is labelled as.")

    for _tag, port in opened:
        port.close_port()
        port.delete()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
