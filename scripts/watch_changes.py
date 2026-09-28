#!/usr/bin/env python3
"""Say what changed on the Osmose, and whether it told us unprompted.

    python3 scripts/watch_changes.py                  # watch 60s
    python3 scripts/watch_changes.py --seconds 300    # ...for longer
    python3 scripts/watch_changes.py --poll           # also re-dump every 8s
    python3 scripts/watch_changes.py --all            # include the noise

Take a baseline, then move ONE control on the Osmose's own screen. This reports
which CC or matrix id moved, which is the only reliable way to learn what the
device's front panel is actually wired to — the FX dials are positional, so
"dial 1" means a different parameter per algorithm and the manual never states
which CC is which.

`--poll` exists for the case where the device does not announce a change: it
re-reads on a timer so a diff still appears, at the cost of ~1.4s of traffic
each time.

WHICH PORT, AND WHY. **HAKEN, for everything sent and everything decoded, with
no flag to choose otherwise** — this script speaks the configuration protocol
(`configToMidi`, `ccStream`, the stream-20 pokes) and that protocol does not
exist on the other wire. A `--port` here would offer a question the instrument
does not have.

**The play port is opened for LISTENING regardless**, and that is not
decoration. The headline of this script is the words *"and whether it told us
unprompted"* — a verdict about SILENCE — and a reply on a port nobody opened
reads exactly like silence. Every announcement this project has ever recorded
came in on the Haken port; if one ever arrives on the other, this run says so
instead of reporting that the device said nothing. What lands there is counted
and never decoded: the play port carries the keybed, and a performance run
through a configuration diff would appear as a front-panel edit.

Created 2026-07-27. Given the second listener 2026-08-02.
"""

import argparse
import sys
import time
from pathlib import Path

# Two levels up when this sits in scripts/, the working directory when
# it does not — this gets copied onto the Pi to probe a live instrument, where
# `parents[1]` is an IndexError rather than a repo.
_here = Path(__file__).resolve()
ROOT = _here.parents[1] if len(_here.parents) > 1 else Path.cwd()
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import decode  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN, OSMOSE_KEYS  # noqa: E402

CC_NAMES = {12: "macro i", 13: "macro ii", 14: "macro iii", 15: "macro iv",
            16: "macro g1", 17: "macro g2", 18: "postgain", 20: "FX dial 1",
            21: "FX dial 2", 22: "FX dial 3", 23: "FX dial 4", 24: "FX mix",
            26: "pregain", 83: "eq tilt", 84: "eq freq", 85: "eq mix",
            90: "comp thresh/drive", 91: "comp attack", 92: "comp ratio/makeup",
            93: "comp mix", 95: "FX dial 5", 96: "FX dial 6",
            # Named so `--all` reads as an explanation rather than a mystery:
            # this is the device's MIDI-loop probe and it carries a fresh value
            # in EVERY dump, touched or not.
            82: "ccLoopDetect (noise)", 127: "(absent/present, noise)"}
MAT_NAMES = {15: "RecircDisab", 16: "CompOpt", 39: "Poly", 40: "BendRange",
             52: "Pedal1", 53: "Pedal2", 54: "JackShift", 56: "PresSurf",
             57: "PresPed", 58: "PresEnc", 59: "ConfigToMidi", 62: "ReciType"}


class Link:
    """The Haken port, in and out — and the play port, listening only."""

    def __init__(self):
        import rtmidi
        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        o, i = self.out.get_ports(), self.inp.get_ports()
        # `index(match(...))` used to be written inline, so a missing port was
        # a TypeError from `list.index(None)` rather than a sentence.
        target_out, target_in = OSMOSE_HAKEN.match(o), OSMOSE_HAKEN.match(i)
        if target_out is None or target_in is None:
            raise SystemExit(f"no Osmose Haken port.\n  out: {o}\n  in : {i}")
        self.out.open_port(o.index(target_out), name="watch")
        self.inp.open_port(i.index(target_in), name="watch")
        self.inp.ignore_types(sysex=False, timing=False, active_sense=False)

        self.other = None
        self.other_name = OSMOSE_KEYS.match(i)
        if self.other_name == target_in:
            # One name matching BOTH specs is a host with a single
            # undifferentiated "Osmose" port; a second handle on the same wire
            # is not a second wire.
            self.other_name = None
        if self.other_name:
            self.other = rtmidi.MidiIn()
            self.other.open_port(i.index(self.other_name), name="watch-play")
            self.other.ignore_types(sysex=False, timing=False, active_sense=False)
        self.other_heard: list[list[int]] = []

        # WHICH PORTS, IN FULL, BEFORE ANYTHING ELSE. A measurement that does
        # not name its wire is not a measurement about this instrument.
        print(f"port haken  in  : {target_in}")
        print(f"port haken  out : {target_out}")
        if self.other_name:
            print(f"port play   in  : {self.other_name}   (listening only)")
        else:
            print("port play   in  : NOT FOUND — only one wire is open, so an")
            print("                  announcement arriving there would read as")
            print("                  the device having said nothing.")
        print(flush=True)

    def poll_other(self):
        """Drain the play port. Counted, never decoded — see the docstring."""
        if self.other is None:
            return
        while True:
            item = self.other.get_message()
            if item is None:
                return
            self.other_heard.append(list(item[0]))

    def report_other(self):
        self.poll_other()
        if self.other is None:
            print("\n  the play port was never open — nothing can be said about it.")
        elif not self.other_heard:
            print("\n  play port: silent throughout, which is what it does when")
            print("  nobody is playing. It announces nothing of its own.")
        else:
            kinds: dict[int, int] = {}
            for raw in self.other_heard:
                status = raw[0] & 0xF0 if raw[0] < 0xF0 else raw[0]
                kinds[status] = kinds.get(status, 0) + 1
            print(f"\n  PLAY PORT: {len(self.other_heard)} message(s) — "
                  + ", ".join(f"0x{s:02X}x{n}" for s, n in sorted(kinds.items())))
            print("  Notes and pressure there are somebody's hands on the keybed,")
            print("  not a front-panel edit. Anything configuration-shaped would")
            print("  be new and worth writing down.")

    def drain(self):
        while self.inp.get_message():
            pass
        self.poll_other()

    def dump(self, timeout=8.0, quiet=1.0):
        self.drain()
        self.out.send_message(haken.request_config_dump().bytes())
        return self._collect(timeout, quiet)

    def _collect(self, timeout, quiet):
        msgs, t0, last = [], time.time(), time.time()
        while time.time() - t0 < timeout:
            self.poll_other()
            item = self.inp.get_message()
            if item is None:
                if msgs and time.time() - last > quiet:
                    break
                time.sleep(0.002)
                continue
            last = time.time()
            try:
                msgs.append(mido.Message.from_bytes(item[0]))
            except (ValueError, IndexError):
                pass
        return decode(msgs)

    def enable_reports(self):
        for m in haken.mat_poke(haken.Mat.CONFIG_TO_MIDI, 1):
            self.out.send_message(m.bytes())
        time.sleep(0.8)

    def close(self):
        self.out.close_port()
        self.inp.close_port()
        if self.other is not None:
            self.other.close_port()


# CCs that differ between two dumps of an UNTOUCHED instrument, and therefore
# say nothing about what you just moved.
#
#   82  ccLoopDetect — the device's own MIDI-loop probe. It carries a fresh
#       value in every dump: 83 -> 125 -> 60 -> 87 -> 32 -> 108 -> 18 was one
#       minute of an idle instrument. Reported as a change it drowns the signal,
#       which is the whole purpose of this script.
#  127  present in one dump and absent in the next, for the same reason.
NOISE_CC = {82, 127}


def diff(before, after, quiet: bool = True) -> list[str]:
    lines = []
    for number in sorted(set(before.ch1_cc) | set(after.ch1_cc)):
        if quiet and number in NOISE_CC:
            continue
        a, b = before.ch1_cc.get(number), after.ch1_cc.get(number)
        if a != b:
            lines.append(f"  CC {number:<4} {CC_NAMES.get(number, '?'):<20} {a} -> {b}")
    for poke_id in sorted(set(before.matrix) | set(after.matrix)):
        a, b = before.matrix.get(poke_id), after.matrix.get(poke_id)
        if a != b:
            lines.append(f"  mat {poke_id:<3} {MAT_NAMES.get(poke_id, '?'):<20} {a} -> {b}")
    # The formula stream too. It was never compared, so a front-panel edit
    # landing in s_Form_Poke rather than in the matrix would have read as
    # "(nothing we track)" — which is indistinguishable from the device having
    # said nothing, and that is the exact question this script is asked.
    for poke_id in sorted(set(before.formula) | set(after.formula)):
        a, b = before.formula.get(poke_id), after.formula.get(poke_id)
        if a != b:
            lines.append(f"  form {poke_id:<3} {'':<20} {a} -> {b}")
    if before.control_text != after.control_text:
        lines.append("  control text changed")
    if before.preset_name != after.preset_name:
        lines.append(f"  preset     {before.preset_name!r} -> {after.preset_name!r}")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seconds", type=float, default=60.0)
    parser.add_argument("--all", action="store_true",
                        help="report ccLoopDetect too; it changes in every dump")
    parser.add_argument("--poll", action="store_true",
                        help="re-dump on a timer as well as watching")
    args = parser.parse_args()

    link = Link()
    link.enable_reports()
    baseline = link.dump()
    print(f"baseline: preset {baseline.preset_name!r}, "
          f"{len(baseline.ch1_cc)} CCs, {len(baseline.matrix)} matrix entries")
    print("\n>>> CHANGE ONE CONTROL ON THE OSMOSE <<<   "
          f"(watching {args.seconds:.0f}s)\n", flush=True)

    started, last_poll = time.time(), time.time()
    try:
        while time.time() - started < args.seconds:
            link.poll_other()
            item = link.inp.get_message()
            if item is not None:
                try:
                    first = mido.Message.from_bytes(item[0])
                except (ValueError, IndexError):
                    continue
                # ccStream only ever opens a dump — the device announcing itself.
                if (first.type == "control_change" and first.channel == haken.CH_CONFIG
                        and first.control == int(haken.CC.STREAM)):
                    after = link._collect(6.0, 0.8)
                    changes = diff(baseline, after, quiet=not args.all)
                    print(f"[{time.time()-started:5.1f}s] device announced a change "
                          f"({after.message_count} msgs):")
                    print("\n".join(changes) if changes else "  (nothing we track)")
                    print(flush=True)
                    baseline = after
                continue

            if args.poll and time.time() - last_poll > 8.0:
                last_poll = time.time()
                after = link.dump()
                changes = diff(baseline, after, quiet=not args.all)
                if changes:
                    print(f"[{time.time()-started:5.1f}s] poll found:")
                    print("\n".join(changes), "\n", flush=True)
                    baseline = after
            time.sleep(0.002)
    except KeyboardInterrupt:
        pass
    # THE OTHER WIRE GETS ITS OWN LINE, ALWAYS. A window in which the haken
    # port said nothing is only "the device did not announce it" if we can
    # also say what the play port did.
    link.report_other()
    link.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
