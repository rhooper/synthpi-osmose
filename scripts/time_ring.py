#!/usr/bin/env python3
"""What the MIDI ring costs — to append to, and to read back for a live view.

Usage:
    python3 scripts/time_ring.py
    python3 scripts/time_ring.py --megabytes 4 --messages 200000
    ssh synthpi 'cd ~/osmose && python3 -u scripts/time_ring.py'

NO HARDWARE. The ring is fed synthetic messages of the shape the instrument
really sends — a three-byte channel message every couple of milliseconds — so
this measures the structure and nothing else.

MEASURE ON THE PI, NOT ON THE MAC. `osmose/wire/ring.py`'s header quotes the
Mac's numbers and says in capitals that they are an ESTIMATE: this project has
been wrong by 60x about one (`patch_from_dump`, 0.15 ms here and 9.42 ms
there). The append is on the hot path — `core/keyboard.py`'s `feed` is
described as the first thing every inbound message touches, and the ring sits
one layer below even that, at the transport — so it is the figure that has to
survive being three times worse.

...AND CHECK `vcgencmd get_throttled` FIRST. A Pi at the under-voltage floor
runs at 600 MHz where a healthy one runs at 1500, and every Pi timing figure
this repository took before 2026-08-03 was taken on a board at a third clock.
`0x0` is the answer to want.

FOUR QUESTIONS, because they are paid by different things:

  append      per message, on every byte in and out of both ports. Compare it
              against `time_keyboard.py`'s per-message figure, which is what
              the app already pays on the same path.
  tail        the FIRST FILL of a live view — a few dozen rows out of millions.
  since       one frame's worth of new records. What a live view pays ~60
              times a second, and the one that must be nearly free.
  filtered    a filter changing. Bounded by `DEFAULT_SCAN` rather than by the
              buffer, so this is the ceiling and not a sample.

Created 2026-08-03, with the ring.
"""

import argparse
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from osmose.wire.ring import DEFAULT_MEGABYTES, Ring

HAKEN = "Osmose Haken"
PLAY = "Osmose Play"


def fill(ring, port, count: int) -> float:
    """Append `count` messages. Returns microseconds per message."""
    raw = [0xAF, 12, 34]
    start = time.perf_counter()
    for _ in range(count):
        port.inbound(raw)
    return (time.perf_counter() - start) / count * 1e6


def timed(call, rounds: int) -> tuple[float, float, int]:
    """(median ms, worst ms, rows) over `rounds` calls."""
    taken = []
    rows = 0
    for _ in range(rounds):
        start = time.perf_counter()
        out = call()
        taken.append((time.perf_counter() - start) * 1e3)
        rows = len(out)
    return statistics.median(taken), max(taken), rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--megabytes", type=float, default=DEFAULT_MEGABYTES)
    parser.add_argument("--messages", type=int, default=300_000,
                        help="how many to append before the read tests")
    parser.add_argument("--rounds", type=int, default=200)
    args = parser.parse_args()

    ring = Ring(megabytes=args.megabytes)
    haken, play = ring.port(HAKEN), ring.port(PLAY)

    per_message = fill(ring, haken, args.messages)
    # A little of the other port and the other direction, so the filtered read
    # below has something to find and is not measuring an empty answer.
    for index in range(300):
        haken.inbound([0xB0, 7, index % 128])
        play.outbound(b"\x92\x3c\x64")

    stats = ring.stats()
    print(f"ring        {stats.describe()}")
    print(f"            {stats.used / ring.messages:.2f} bytes a message, so "
          f"{int(ring.capacity / (stats.used / ring.messages)):,} messages fit")
    index_bytes = sum(len(marks) for marks in ring._index) * 4
    print(f"            {index_bytes:,} bytes of checkpoint index, "
          f"{100 * index_bytes / ring.capacity:.2f}% on top of the budget")
    print()
    print(f"append      {per_message:.3f} us per message")
    print(f"            = {per_message * 165 / 1e4:.3f}% of one core at the "
          f"165/s of an idle poll and somebody playing")
    print()

    cursor = ring.cursor - 100
    for name, call in (
        ("tail(50)", lambda: ring.tail(50)),
        ("tail(200)", lambda: ring.tail(200)),
        ("since(-100)", lambda: ring.since(cursor)),
        ("tail filtered", lambda: ring.tail(50, port=PLAY, outbound=True)),
    ):
        median, worst, rows = timed(call, args.rounds)
        print(f"{name:<12} {median:6.3f} ms median  {worst:6.3f} ms worst  "
              f"{rows} rows")

    # ── ...AND WHAT THE PANE ACTUALLY PAYS ───────────────────────────────
    #
    # The four above price the RING. `Wire.poll` is what the tick calls, and it
    # is `since()` plus one formatted string per admitted row plus the model
    # signals — so it is the figure the INFO view's WIRE pane is really
    # budgeted against, and the only one that can be compared to the 16 ms
    # tick. Measured at a DUMP's rate, which is the worst frame this instrument
    # produces: ~600 messages in ~1.4 s is ten a frame.
    #
    # In a `try`, because this file's first four answers are about
    # `osmose/wire/` and must still print on a machine with no PySide6.
    print()
    try:
        from osmose.qt.models.wire import Wire
    except ImportError as exc:
        print(f"Wire.poll    (skipped: {exc})")
    else:
        model = Wire()
        model.attach(ring)
        model.watching = True
        frames, now = [], 0.0
        for _ in range(args.rounds):
            for index in range(10):
                haken.inbound([0xB0, 7, index])
            now += 0.016
            start = time.perf_counter()
            model.poll(now)
            frames.append((time.perf_counter() - start) * 1e3)
        print(f"{'Wire.poll':<12} {statistics.median(frames):6.3f} ms median  "
              f"{max(frames):6.3f} ms worst  10 new rows a frame")
        print(f"             = {100 * max(frames) / 16:.2f}% of the 16 ms tick, "
              f"WORST case, and only while the pane is on screen")

    print()
    print("A live view pays `since` per frame and `tail` when it opens or a "
          "filter changes.")
    print("The 16 ms tick is the budget, and the surface has other things to "
          "do inside it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
