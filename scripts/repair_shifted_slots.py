#!/usr/bin/env python3
"""Put back slots a scan recorded with the PREVIOUS preset's name.

    python3 scripts/repair_shifted_slots.py --from <good.db|good.json>
    python3 scripts/repair_shifted_slots.py --from good.db --apply

WHAT GOES WRONG. Reading a slot means selecting it and asking the device what
it now holds. Below about 0.35s the Osmose answers with the preset that was
loaded BEFORE — `scanner.SETTLE` is the wait that exists to avoid that — and
when the wait is not long enough the scan records slot N with slot N-1's
preset. It does not fail cleanly: every row still looks like a preset, and the
run continues shifted until the device happens to keep up again.

Measured on 2026-07-31: a full rescan of bank 30 shifted 7 of its first 33
slots. The tell is a name appearing on two CONSECUTIVE slots when the reference
copy has two different names there.

HOW IT IS SAFE. It only ever writes values taken from the reference copy given
on the command line, only for slots where the two disagree, and it reports
every change before making any of them. `--apply` is required; without it this
prints and exits. The snapshot on a repaired slot is CLEARED rather than
rewritten: a shifted slot's cached dump belongs to the wrong preset, and an
absent snapshot simply means the surface waits for the device the next time
that preset is recalled, which is the behaviour it had before caching existed.

The reference may be either a database or a `preset_database.json` export —
whichever is known good. `backup_pi.sh` keeps both.

Created 2026-07-31.
"""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

# Two levels up when this sits in scripts/, and the working directory
# when it does not — this gets copied to /tmp on the Pi to repair a database in
# place, where `parents[1]` is an IndexError rather than a repo.
_here = Path(__file__).resolve()
ROOT = _here.parents[1] if len(_here.parents) > 1 else Path.cwd()


def reference_names(path: Path) -> dict[tuple[int, int], str]:
    """{(bank, program): name} from a database or a JSON export."""
    if path.suffix == ".json":
        data = json.loads(path.read_text())
        return {(p["bank"], p["program"]): p["name"]
                for p in data.get("presets", [])
                if p.get("bank") is not None and p.get("program") is not None}
    connection = sqlite3.connect(path)
    try:
        return {(b, p): n for b, p, n in connection.execute(
            "SELECT bank, program, name FROM presets "
            "WHERE bank IS NOT NULL AND program IS NOT NULL AND name IS NOT NULL")}
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path,
                        default=ROOT / "preset_database.db",
                        help="the database to repair")
    parser.add_argument("--from", dest="reference", type=Path, required=True,
                        help="a known-good .db or .json to take names from")
    parser.add_argument("--bank", type=int, action="append",
                        help="limit to these banks (repeatable)")
    parser.add_argument("--apply", action="store_true",
                        help="actually write; without it this only reports")
    args = parser.parse_args()

    good = reference_names(args.reference)
    if not good:
        raise SystemExit(f"no placed presets in {args.reference}")

    connection = sqlite3.connect(args.db)
    current = {(b, p): n for b, p, n in connection.execute(
        "SELECT bank, program, name FROM presets "
        "WHERE bank IS NOT NULL AND program IS NOT NULL")}

    wanted = [slot for slot in sorted(current)
              if (args.bank is None or slot[0] in args.bank)
              and slot in good and current[slot] != good[slot]]

    if not wanted:
        print("nothing to repair — every slot matches the reference")
        return 0

    print(f"{len(wanted)} slot(s) disagree with {args.reference.name}:\n")
    for bank, program in wanted:
        print("   bank %-3d prog %-4d %-24r -> %r"
              % (bank, program, current[(bank, program)], good[(bank, program)]))

    if not args.apply:
        print("\nreport only — pass --apply to write these back")
        return 0

    # The snapshot goes with the name. A shifted slot's cached dump describes
    # the preset that was loaded before it, so keeping it would leave the
    # surface confidently painting the wrong controls on every recall.
    with connection:
        for bank, program in wanted:
            connection.execute(
                "UPDATE presets SET name = ?, snapshot = NULL, snapshot_at = NULL "
                "WHERE bank = ? AND program = ?",
                (good[(bank, program)], bank, program))
    print(f"\nrepaired {len(wanted)} slot(s); their cached dumps were cleared "
          "and will be relearned on the next recall")
    return 0


if __name__ == "__main__":
    sys.exit(main())
