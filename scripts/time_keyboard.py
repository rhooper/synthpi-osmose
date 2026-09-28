#!/usr/bin/env python3
"""What the MPE decoder costs per message, and per tick.

Usage:
    python3 scripts/time_keyboard.py              # the default 200 rounds
    python3 scripts/time_keyboard.py --rounds 50
    ssh synthpi.local 'cd ~/osmose && .venv/bin/python3 -u scripts/time_keyboard.py'

MEASURE ON THE PI, NOT ON THE MAC. `patch_from_dump` is 0.15 ms here and
**9.42 ms there** — a 60x gap that turned an invisible cost into most of the
seed, and every one of the four mistakes behind it was invisible at 0.6 ms.
`core/keyboard.py` sits on the hottest path in the application: every inbound
message from every port goes through `Keyboard.feed` before anything else looks
at it. So it is timed here before it is called cheap.

WHAT EACH FIGURE ANSWERS, and they are different questions:

  gesture     the real thing. `config-dump-alpha.json`'s 340 channel-2
              messages are one captured MPE gesture (the owner's finger,
              `gesture-key-release-haken.json`, through a generated dump) — bend, pressure, Y and a
              `ccFracXYZ` in front of each — replayed straight through `feed`.
              Reported per MESSAGE, because that is the unit the wire delivers.
              The load to compare it against is ~100 messages a second while
              somebody plays.
  dump        the same call, rejecting protocol traffic. A configuration dump
              is ~950 messages that are none of the decoder's business, and it
              falls through the whole branch chain to be refused at the end —
              the deliberately pessimal ordering, because playing is continuous
              and a dump is once every two minutes.
  voices      building the frozen picture the event carries, with a full
              twelve-voice chord down. Once per tick and only when something
              moved, so this is the figure that has to fit inside 16 ms
              alongside everything else the tick does.

No instrument, no Qt, no store. `Keyboard` is pure, which is what makes this
runnable anywhere including over ssh on a panel that is otherwise busy.

Created 2026-08-02.
"""

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.core.keyboard import Keyboard  # noqa: E402

#: `tests/`, NOT `tests/v2/` — the suite moved at B7 and this did not, so the
#: documented invocation has raised FileNotFoundError ever since.
GESTURE = ROOT / "tests" / "fixtures" / "config-dump-alpha.json"


def timed(work, rounds: int) -> tuple[float, float]:
    """(median, worst) milliseconds over `rounds` calls.

    The MEDIAN because a mean is dragged around by the first call, which is
    paying for whatever the allocator had not done yet; the WORST because on a
    panel the frame you notice is the slow one. Same shape as time_seed.py, on
    purpose — two timing scripts that disagree about what they report are two
    numbers nobody can compare.
    """
    samples = []
    for _ in range(rounds):
        started = time.perf_counter()
        work()
        samples.append((time.perf_counter() - started) * 1000.0)
    return statistics.median(samples), max(samples)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=200)
    args = parser.parse_args()

    raw = json.loads(GESTURE.read_text())
    everything = [mido.Message.from_bytes(bytes(b)) for b in raw]
    # The gesture is exactly the channel-2 traffic; everything else in the file
    # is the configuration dump it was captured alongside, which is the other
    # half of the measurement.
    gesture = [m for m in everything if getattr(m, "channel", None) == 1]
    protocol = [m for m in everything if getattr(m, "channel", None) != 1]

    print(f"\n{len(gesture)} real MPE messages, {len(protocol)} of protocol, "
          f"over {args.rounds} rounds\n")

    keys = Keyboard()

    def play():
        for message in gesture:
            keys.feed(message, 0.0)

    median, worst = timed(play, args.rounds)
    print(f"  gesture   {median * 1000 / len(gesture):7.3f} us per message  "
          f"({median:6.3f} ms for all {len(gesture)})")

    def dump():
        for message in protocol:
            keys.feed(message, 0.0)

    median, worst = timed(dump, args.rounds)
    print(f"  dump      {median * 1000 / len(protocol):7.3f} us per message  "
          f"({median:6.3f} ms for a whole dump, worst {worst:6.3f})")

    # A full chord, one note per member channel, with expression on each — the
    # most voices this instrument can put on the wire at once.
    chord = Keyboard()
    for channel in range(1, 13):
        chord.feed(mido.Message("note_on", channel=channel, note=48 + channel,
                                velocity=100), 0.0)
        chord.feed(mido.Message("pitchwheel", channel=channel, pitch=1000), 0.0)
        chord.feed(mido.Message("aftertouch", channel=channel, value=90), 0.0)

    median, worst = timed(chord.voices, args.rounds)
    print(f"  voices    {median:7.3f} ms median, {worst:6.3f} ms worst  "
          f"— {len(chord.voices())} voices, once per tick")

    print("\n  ~100 messages a second is the load while somebody plays.")
    print("  16.7 ms is one frame at 60 Hz; the shell's tick is 16 ms.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
