#!/usr/bin/env python3
"""How long the surface takes to adopt a whole dump's worth of values.

Usage:
    python3 scripts/time_seed.py              # the default 200 rounds
    python3 scripts/time_seed.py --rounds 50
    ssh synthpi 'cd ~/osmose && python3 -u scripts/time_seed.py'

MEASURE ON THE PI, NOT ON THE MAC. `patch_from_dump` is 0.15 ms here and
**9.42 ms there** — a 60x gap that turned an invisible cost into most of the
seed. Anything on a tap path gets timed over ssh before it is called cheap, and
this is the B2 gate for `Params.apply()`.

WHY THIS PATH AND NOT ANOTHER. Every dump the instrument sends — one per recall,
one per idle poll, ~640 during a scan — arrives at `Params.apply()` with the
whole parameter map in it. It is also the path a SEED takes: the surface fills
itself from the database at the moment of a tap, so this cost is inside the
1.4 s window the recall is trying to hide, not beside it.

Three figures, because they answer different questions:

  cold      the first apply, everything moving. What a recall costs.
  warm      the same values again, nothing moving. What the IDLE POLL costs,
            ten seconds apart, forever — the one that has to be free.
  influencer  an apply that changes `fx_algorithm`, which renames and recolours
            every dial beneath it and can take some out of the row. The
            expensive shape, and the rarest.

No instrument, no store and no display: `Params` is a model, and that is the
point of it being one.

Created 2026-08-01 for Stage B2.
"""

import argparse
import os
import statistics
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QGuiApplication  # noqa: E402

from osmose.params import loader  # noqa: E402
from osmose.qt.models import Params  # noqa: E402


def timed(work, rounds: int) -> tuple[float, float]:
    """(median, worst) milliseconds over `rounds` calls.

    The MEDIAN because a mean is dragged around by the first call, which is
    paying for whatever the allocator and the import system had not done yet;
    the WORST because on a panel the frame you notice is the slow one.
    """
    samples = []
    for _ in range(rounds):
        started = time.perf_counter()
        work()
        samples.append((time.perf_counter() - started) * 1000.0)
    return statistics.median(samples), max(samples)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rounds", type=int, default=200)
    args = parser.parse_args()

    app = QGuiApplication(sys.argv[:1])          # noqa: F841 — Qt wants one
    param_map = loader.load()
    params = Params(param_map)

    # A whole dump: every value the map knows about. Deliberately not a subset —
    # a real dump speaks for all of them, and the cost that matters is the one
    # the instrument actually imposes.
    whole = {p.id: p.default for p in param_map.params}
    seeded = {p.id: (p.default + 7) % (p.hi + 1) for p in param_map.params}

    print(f"python {sys.version.split()[0]} on {os.uname().machine}, "
          f"{len(whole)} parameters, {len(param_map.pages)} pages, "
          f"{args.rounds} rounds")

    flip = [False]

    def cold():
        # Alternate between two value sets so every call really moves something.
        params.apply(seeded if flip[0] else whole)
        flip[0] = not flip[0]

    median, worst = timed(cold, args.rounds)
    print(f"  cold       {median:6.3f} ms median, {worst:6.3f} ms worst  "
          f"— what a recall costs")

    params.apply(whole)
    median, worst = timed(lambda: params.apply(whole), args.rounds)
    print(f"  warm       {median:6.3f} ms median, {worst:6.3f} ms worst  "
          f"— the idle poll, every ten seconds forever")

    algorithms = [a.reci_type for a in param_map.fx_algorithms] or [0]
    index = [0]

    def influencer():
        index[0] = (index[0] + 1) % len(algorithms)
        params.apply({**whole, "fx_algorithm": algorithms[index[0]]})

    median, worst = timed(influencer, args.rounds)
    print(f"  influencer {median:6.3f} ms median, {worst:6.3f} ms worst  "
          f"— an FX algorithm change, which relabels and refilters")

    # The frame budget, so the numbers above mean something without arithmetic.
    print("\n  16.7 ms is one frame at 60 Hz; the shell's tick is 16 ms.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
