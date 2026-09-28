#!/usr/bin/env python3
"""One sweep, one script: capture every preset's raw MIDI + formulas from
the real instrument (capture_raw.py's own `run()`, unmodified) AND keep
docs/schemas-conformant presets/ JSON in step with it (gen_preset_archive.py's
own `export_to()`, unmodified) — as ONE continuous run rather than a capture
pass followed by a separate, easy-to-forget export pass.

    python3 scripts/update_database.py run                 # capture what's needed, archive as it goes
    python3 scripts/update_database.py run --banks 30,31 --limit 5
    python3 scripts/update_database.py run --no-preflight
    python3 scripts/update_database.py report              # NO HARDWARE — both halves' status together

WHY THIS EXISTS. Running capture_raw.py and gen_preset_archive.py as two
separate commands works, but leaves a window — between "captured" and
"exported" — where the archive on disk is stale, and a second command
someone forgets to re-run is how that window becomes permanent. This script
closes it: an unfiltered export runs once up front (catching up anything the
archive doesn't yet reflect — a redecode, a slot captured by a bare
capture_raw.py run, ...) before a single MIDI byte moves, and a filtered,
one-preset export runs again after every slot capture_raw.py's own `walk()`
completes, via the `on_slot` hook that function accepts for exactly this.
Neither underlying script changed its own behaviour; this only composes them.

Needs the real Osmose for `run`; `report` needs neither hardware nor
network. capture_raw.py and gen_preset_archive.py remain themselves for the
narrower jobs this script does not cover — `redecode`, a lone
--bank/--program export, `--check`, `plan`, `dump`.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import capture_raw  # noqa: E402
import gen_preset_archive as archive  # noqa: E402

from osmose.store.presets import PresetDatabase  # noqa: E402


def cmd_run(args) -> int:
    db = PresetDatabase.load()
    if not db.trustworthy:
        raise SystemExit(f"the preset database could not be opened: {db.url}")
    out_dir = Path(args.out) if args.out else archive.PRESETS_DIR

    written = archive.export_to(db, out_dir)
    print(f"archive: wrote {len(written)} file(s) to {out_dir} (catch-up)\n")

    def after_slot(bank: int, program: int, verdict: str, detail: str) -> None:
        del verdict, detail  # unused: the write itself is unconditional
        archive.export_to(db, out_dir, bank=bank, program=program)

    return capture_raw.run(args, on_slot=after_slot)


def cmd_report(args) -> int:
    db = PresetDatabase.load()
    if not db.trustworthy:
        print(f"could not open {db.url}", file=sys.stderr)
        return 2
    print(f"database: {db.url}")
    capture_raw.report_health(db)
    print()
    print(archive.report(db))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    runner = sub.add_parser(
        "run", help="capture what's needed AND keep presets/ current, together")
    runner.add_argument("--banks", help="comma-separated wire bank numbers")
    runner.add_argument("--stream", type=int,
                        help="only slots whose capture lacks this stream (19 is the formulas)")
    runner.add_argument("--all", action="store_true",
                        help="every placed preset, captured or not")
    runner.add_argument("--limit", type=int, help="stop after this many slots")
    runner.add_argument("--port", help="substring of the Haken port's name")
    runner.add_argument("--refresh", action="store_true",
                        help="ask with matRefresh rather than configToMidi")
    runner.add_argument("--no-preflight", dest="preflight", action="store_false",
                        help="skip the twelve-second listen (do not, normally)")
    runner.add_argument("--out", help=f"defaults to {archive.PRESETS_DIR}")
    runner.set_defaults(func=cmd_run, preflight=True)

    reporter = sub.add_parser(
        "report", help="NO HARDWARE — capture + archive status together")
    reporter.set_defaults(func=cmd_report)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
