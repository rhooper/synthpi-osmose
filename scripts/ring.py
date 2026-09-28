#!/usr/bin/env python3
"""Read a MIDI ring dump. NO HARDWARE, NO NETWORK — it opens a file.

Usage:
    python3 scripts/ring.py read  ring-20260803-170412-gate.mid
    python3 scripts/ring.py read  FILE --tail 60 --port haken --out
    python3 scripts/ring.py read  FILE --around 172.4 --window 2
    python3 scripts/ring.py json  FILE --port 'Osmose Haken' -o out.json
    python3 scripts/ring.py list                 # what is on this machine

WHAT A DUMP IS. `osmose/wire/ring.py` keeps the last 16 MB of every byte in and
out of both of the Osmose's ports — about 3.3 million messages, five or more
hours at the rates this instrument produces — and writes it out as a Standard
MIDI File when a backstop fires or on `kill -USR1`. The question it exists to
answer is whether the instrument says ANYTHING as it dies, which nobody knows.

WHY THE `.mid` AND NOT A LOG. It is MIDI's own encoding, so any tool can open
it; the direction survives as separate NAMED TRACKS, which is SMF's vocabulary
for "one timeline, several sources", so a player merges them by time and the
INTERLEAVING — what we sent while the instrument was busy — is exactly what
happened. That interleaving is the whole point: the one crash mode this project
has documented is caused by what WE send.

`--around` IS THE COMMAND TO REACH FOR after a crash. The last thing in a dump
is rarely the interesting thing; the interesting thing is what surrounded a
moment named in `~/.xsession-errors`, which is stamped in local time. The
conductor track carries the absolute time of every chunk, so a wall-clock
stamp can be turned into an offset — `--at 15:42:37` does it for you.

`json` WRITES THE CAPTURE SHAPE `tests/corpus.py` AND `capture_corpus.py`
ALREADY READ, so a crash can become a regression test rather than a story:
`messages` is what arrived and `sent` is what we transmitted, on one clock,
which is exactly what those two files mean by them. It is ONE PORT, and it
refuses to merge two rather than producing a file that passes every reader in
this repository and describes an instrument that does not exist.

Created 2026-08-03, with the ring.
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

import mido

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from osmose.wire.ring import (
    Event,
    corpus_json,
    describe,
    dump_dir,
)


def _tracks(midi: mido.MidiFile) -> list[tuple[str, bool, mido.MidiTrack]]:
    """(port, outbound, track) for the traffic tracks. The conductor is not one."""
    found = []
    for track in midi.tracks:
        name = track.name or ""
        if name.startswith(("IN ", "OUT")):
            found.append((name[3:].strip(), name.startswith("OUT"), track))
    return found


def events_of(midi: mido.MidiFile) -> list[Event]:
    """Every message in the file, merged back into one timeline.

    THE TRACKS ARE PARALLEL, NOT SEQUENTIAL. Reading them one after another
    would put every outbound message after every inbound one and destroy the
    only thing the file is for. Merged by tick, and ties keep the track order,
    which is the closest an SMF can come to the ring's own ordering.
    """
    origin = _origin(midi)
    rows = []
    for port, outbound, track in _tracks(midi):
        tick = 0
        for message in track:
            tick += message.time
            if message.is_meta:
                continue
            rows.append((tick, port, outbound, bytes(message.bytes())))
    rows.sort(key=lambda row: row[0])
    return [Event(seq=index, offset=tick / 1000.0,
                  wall=origin + tick / 1000.0 if origin else 0.0,
                  outbound=outbound, port=port, data=data)
            for index, (tick, port, outbound, data) in enumerate(rows)]


def _origin(midi: mido.MidiFile) -> float:
    """The absolute time of tick 0, off the conductor's first chunk marker.

    THE ANCHOR IS WHY THE MARKERS ARE THERE. Deltas say what the shape of a
    session was and nothing about when it happened, and the reason to keep any
    of this is to line it up against a log stamped in local time.
    """
    for message in midi.tracks[0]:
        if message.type == "marker" and message.text.startswith("chunk "):
            try:
                return datetime.fromisoformat(message.text[6:]).timestamp()
            except ValueError:
                return 0.0
    return 0.0


def provenance(midi: mido.MidiFile) -> list[str]:
    return [m.text for m in midi.tracks[0] if m.type == "text"]


def _matches(event: Event, args) -> bool:
    if args.port and args.port.lower() not in event.port.lower():
        return False
    if args.out and not event.outbound:
        return False
    if args.inbound and event.outbound:
        return False
    if args.channel is not None:
        status = event.data[0] if event.data else 0
        if status >= 0xF0 or (status & 0x0F) + 1 != args.channel:
            return False
    return True


def cmd_read(args) -> int:
    midi = mido.MidiFile(args.file)
    rows = events_of(midi)

    print(f"{args.file}")
    for line in provenance(midi):
        print(f"  {line}")
    ports = sorted({(event.port, event.outbound) for event in rows})
    print(f"  {len(rows):,} messages over {midi.length:.1f} s on "
          f"{len({p for p, _ in ports})} port(s)")
    for port, outbound in ports:
        count = sum(1 for e in rows if e.port == port and e.outbound is outbound)
        print(f"    {'OUT' if outbound else 'IN ':<4} {port:<16} {count:>9,}")
    print()

    chosen = [event for event in rows if _matches(event, args)]
    if args.at:
        origin = _origin(midi)
        if not origin:
            print("this dump carries no absolute time, so --at cannot be "
                  "resolved; use --around with an offset in seconds")
            return 2
        wanted = _wall_from(args.at, origin)
        args.around = wanted - origin
    if args.around is not None:
        low, high = args.around - args.window, args.around + args.window
        chosen = [e for e in chosen if low <= e.offset <= high]
        print(f"— around {args.around:.3f}s, +/-{args.window}s —")
    else:
        chosen = chosen[-args.tail:]
        print(f"— the last {min(args.tail, len(chosen))} matching —")

    for event in chosen:
        stamp = event.stamp if event.wall else f"{event.offset:10.3f}"
        print(f"{stamp}  {event.offset:9.3f}  {event.arrow}  "
              f"{event.port:<14} {describe(event.data)}")
    if not chosen:
        print("(nothing matched)")
    return 0


def _wall_from(text: str, origin: float) -> float:
    """`15:42:37.358` on the dump's own DAY. The log carries time of day only —
    the date is in the startup banner — so a stamp copied out of
    `~/.xsession-errors` has no date on it, and this is what supplies one."""
    # LOCAL AND NAIVE ON BOTH LINES, which is the answer rather than an
    # oversight: the log is local, the panel is local, and an aware UTC stamp
    # would name a different day from the clock on the wall in front of the Pi.
    # `osmose/wire/ring.py:_local` makes the same argument at length.
    day = datetime.fromtimestamp(origin).date()  # noqa: DTZ006
    shape = "%H:%M:%S.%f" if "." in text else "%H:%M:%S"
    clock = datetime.strptime(text, shape).time()  # noqa: DTZ007
    return datetime.combine(day, clock).timestamp()


def cmd_json(args) -> int:
    midi = mido.MidiFile(args.file)
    rows = events_of(midi)
    ports = tuple(sorted({event.port for event in rows}))
    try:
        text = corpus_json(rows, ports=ports, port=args.port,
                           reason=f"converted from {Path(args.file).name}")
    except ValueError as exc:
        print(f"{exc}")
        print(f"ports in this dump: {', '.join(ports)}")
        return 2
    out = Path(args.out) if args.out else Path(args.file).with_suffix(".json")
    out.write_text(text)
    print(f"wrote {out} — `tests/corpus.py` and `capture_corpus.py` read this "
          f"shape, so it replays")
    return 0


def cmd_list(args) -> int:
    where = Path(args.dir) if args.dir else dump_dir()
    found = sorted(where.glob("ring-*.mid"))
    if not found:
        print(f"no ring dumps in {where}")
        print("the app writes one when a backstop fires, or on "
              "`kill -USR1 $(pgrep -f osmose.qt.app)`")
        return 0
    for path in found:
        size = path.stat().st_size
        print(f"{path}  {size / 1e6:.2f} MB")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    subs = parser.add_subparsers(dest="command", required=True)

    read = subs.add_parser("read", help="summarise and print a dump")
    read.add_argument("file")
    read.add_argument("--tail", type=int, default=40,
                      help="how many messages to print (default 40)")
    read.add_argument("--around", type=float, default=None, metavar="SECONDS",
                      help="print what surrounds this offset instead")
    read.add_argument("--at", default=None, metavar="HH:MM:SS[.mmm]",
                      help="...or this wall-clock time, as ~/.xsession-errors "
                           "prints it")
    read.add_argument("--window", type=float, default=1.0,
                      help="seconds either side of --around/--at (default 1)")
    read.add_argument("--port", default=None, help="substring of a port name")
    read.add_argument("--out", action="store_true", help="only what we sent")
    read.add_argument("--inbound", action="store_true",
                      help="only what arrived")
    read.add_argument("--channel", type=int, default=None,
                      help="1-based, so 16 is the configuration channel")
    read.set_defaults(func=cmd_read)

    convert = subs.add_parser("json", help="one port, in the corpus shape")
    convert.add_argument("file")
    convert.add_argument("--port", default=None)
    convert.add_argument("-o", "--out", default=None)
    convert.set_defaults(func=cmd_json)

    listing = subs.add_parser("list", help="the dumps on this machine")
    listing.add_argument("--dir", default=None)
    listing.set_defaults(func=cmd_list)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
