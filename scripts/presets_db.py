#!/usr/bin/env python3
"""Move the preset database between SQL and the readable JSON export.

    python3 scripts/presets_db.py import    # JSON -> database
    python3 scripts/presets_db.py export    # database -> JSON
    python3 scripts/presets_db.py show      # what the database holds

The database is the store; the JSON is what git tracks. SQLite is a good store
and a poor diff, and this data has already had to be read by eye — a scan
writing one preset into 371 slots was obvious at a glance in JSON and would
have been invisible in a binary file.

Set OSMOSE_DB_URL to point at something other than the bundled SQLite file.

Created 2026-07-28 for the move off a single JSON document.
"""

import argparse
import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from osmose.store.presets import EXPORT_PATH, PresetDatabase  # noqa: E402


def summarise(db: PresetDatabase) -> None:
    rows = db.ordered()
    banks = collections.Counter(r.bank for r in rows if r.bank is not None)
    print(f"  {db.url}")
    print(f"  {len(rows)} presets, {len(db.empty)} slots known empty, "
          f"{sum(1 for r in rows if not r.placed)} unplaced")
    print(f"  by bank: {dict(sorted(banks.items()))}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["import", "export", "show"])
    parser.add_argument("--json", type=Path, default=EXPORT_PATH)
    args = parser.parse_args()

    db = PresetDatabase.load()
    if not db.trustworthy:
        print(f"could not open {db.url}", file=sys.stderr)
        return 2

    if args.action == "import":
        if not args.json.exists():
            print(f"no export at {args.json}", file=sys.stderr)
            return 2
        added = db.import_json(args.json)
        print(f"imported {added} presets from {args.json}")
    elif args.action == "export":
        db.export_json(args.json)
        print(f"exported to {args.json}")

    summarise(db)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
