#!/usr/bin/env python3
"""Listen to every Osmose port at once and report what actually arrives.

    python3 scripts/sniff_keys.py                 # 15s, as the APP hears it
    python3 scripts/sniff_keys.py 40
    python3 scripts/sniff_keys.py --everything    # ...with NOTHING filtered

Written to settle one question: the surface opens the keyboard port to know
that somebody is PLAYING — so it does not dim and screensaver over the controls
for the sound under their hands — and that stopped working. The port opens,
ALSA reports the connection, and the panel still went to sleep.

WHICH PORT. **Every Osmose input port there is**, and each result is reported
against its name, because the answer differs per wire and the difference is the
finding rather than a detail:

    HAKEN (subport 1)   notes on ch 2-13, velocity 127 FIXED, plus ccFracXYZ
    PLAY  (subport 0)   notes on ch 2-16 (MPE) or ch 1 (classic), REAL velocity

There is no `--port` flag and there should not be: this script's question is
*which* port delivers, so choosing one in advance would answer it by assumption.

Note it opens a SECOND connection to ports the app already holds. ALSA is happy
to fan out to several readers, and this only ever reads.

─── THE FILTER IS THE MEASUREMENT, AND IT IS A BLIND SPOT BY CONSTRUCTION ────

By default this sets `ignore_types(sysex=True, timing=True, active_sense=True)`
— EXACTLY what `osmose/wire/transport.py` does — so what it counts is what the
app would have seen. That is deliberate and it is the whole point when the
question is *"the app says nothing arrived; is the app wrong?"*: a more
permissive listener would answer a different question and could report traffic
the app could never have acted on.

**The cost is that in this mode the script cannot see sysex, clock, MTC or
active sensing AT ALL, and their absence from its output says nothing about
the instrument.** That is not hypothetical reasoning: every capture and probe
in this repository set those flags, so the absence of a clock from the whole
corpus was a property of the recorders and not of the Osmose, and it took a
listener with nothing ignored to find out. `--everything` is that listener
here, and `probe_standard_midi.py listen` is the dedicated one — which has
since measured it, on both ports, 90 s across three runs: **no real-time
message of any kind**. So the default is now a stated trade rather than an
unexamined habit.

Created 2026-07-29. `--everything` and the port labels added 2026-08-02.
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
    """`haken`, `play` or the raw name. Never a guess presented as a fact."""
    if OSMOSE_HAKEN.match(names) == name:
        return "haken"
    if OSMOSE_KEYS.match(names) == name:
        return "play"
    return "?"


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("seconds", nargs="?", type=float, default=15.0)
    parser.add_argument("--everything", action="store_true",
                        help="filter NOTHING — sysex, clock and active sensing "
                             "too. The default mirrors the app's own transport, "
                             "which cannot see any of them.")
    args = parser.parse_args()
    seconds = args.seconds

    probe = rtmidi.MidiIn()
    names = probe.get_ports()
    probe.delete()
    print("input ports visible:")
    for i, name in enumerate(names):
        print(f"  [{i}] {name}")

    wanted = [(i, n) for i, n in enumerate(names) if "osmose" in n.lower()]
    if not wanted:
        print("no Osmose ports at all", file=sys.stderr)
        return 1

    opened = []
    print("\nOPENED, by full name, before anything is counted:")
    for index, name in wanted:
        port = rtmidi.MidiIn()
        port.open_port(index, name="osmose-sniff")
        if args.everything:
            port.ignore_types(sysex=False, timing=False, active_sense=False)
        else:
            # EXACTLY what the app's transport does, so this measures the same
            # thing it would see rather than a more permissive stream. See the
            # docstring: this is a blind spot, and --everything removes it.
            port.ignore_types(sysex=True, timing=True, active_sense=True)
        print(f"  port {label_for(name, names):<6} {name}")
        opened.append((name, port))

    if args.everything:
        print("\n  --everything: NOTHING is filtered. Anything real-time or")
        print("  sysex below is something no other capture in this repository")
        print("  could have recorded.")
    else:
        print("\n  filtering sysex, clock and active sensing, as the app does.")
        print("  THEIR ABSENCE BELOW IS A PROPERTY OF THIS RECORDER, not of the")
        print("  instrument. Use --everything to ask about them.")

    if len(opened) < 2:
        print("\n  ONLY ONE OSMOSE PORT IS OPEN, so 'no notes arrived' cannot be")
        print("  told apart from 'they arrived on the other one'.")

    print(f"\nlistening {seconds:.0f}s — PLAY SOME NOTES\n", flush=True)
    counts = {name: 0 for name, _ in opened}
    kinds = {name: collections.Counter() for name, _ in opened}

    end = time.monotonic() + seconds
    while time.monotonic() < end:
        for name, port in opened:
            while True:
                item = port.get_message()
                if item is None:
                    break
                data, _delta = item
                counts[name] += 1
                status = data[0] & 0xF0 if data[0] < 0xF0 else data[0]
                kinds[name][status] += 1
        time.sleep(0.002)

    # NOTE-LIKE traffic is what actually answers the question. A config dump is
    # ch16 CC and poly-pressure and says nothing about whether anyone is
    # playing, so the two are counted apart — otherwise "1254 messages arrived"
    # reads as proof of something it is not.
    print("what arrived:")
    played = False
    for name, _ in opened:
        top = ", ".join(f"0x{status:02X}x{n}"
                        for status, n in kinds[name].most_common(4)) or "nothing"
        # ch16 poly pressure IS the Haken sData carrier, so 0xA0 is left out of
        # the note-like count entirely rather than guessed at by channel.
        notes = sum(n for status, n in kinds[name].items()
                    if status in (0x80, 0x90, 0xD0, 0xE0))
        played = played or notes > 0
        tag = label_for(name, names)
        print(f"  {tag:<6} {name:<28} {counts[name]:6} total  "
              f"{notes:5} note-like   {top}")
    print()

    realtime = {(name, status) for name, _ in opened
                for status in kinds[name] if status >= 0xF8}
    if realtime:
        print("REAL-TIME MESSAGES PRESENT:", sorted(realtime))
        print("  Nothing else in this repository could have recorded these.")
        print("  Write down what this found — it contradicts the 2026-08-02")
        print("  measurement that the Osmose sends none, on either port.")
        print()

    if played:
        print("VERDICT: notes arrived — SEE WHICH PORT ABOVE. That is the whole")
        print("         answer: the haken port sends velocity 127 for every note")
        print("         and the play port sends real velocity, so 'the keyboard")
        print("         arrived' is not a statement about the instrument until")
        print("         it names the wire.")
    else:
        print("VERDICT: NO note-like traffic on any port. Either nothing was")
        print("         played during the window, or the keyboard is not")
        print("         reaching this machine at all. Do not conclude from")
        print("         this without confirming a key was actually pressed.")

    for _name, port in opened:
        port.close_port()
        port.delete()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
