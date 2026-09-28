#!/usr/bin/env python3
"""Re-read the presets whose tag codes Haken does not define.

    python3 scripts/recheck_tags.py            # report only, writes nothing
    python3 scripts/recheck_tags.py --write    # ...and update the database
    python3 scripts/recheck_tags.py --list     # no hardware: just name them

THE QUESTION. 33 of the library's 670 presets carry tag codes that appear in
neither of the vendor's own tables (`CatsColl.txt` and the `SSL_Cat1_Cat91`
list, both shipped in the Haken Editor). They fall into two shapes, and the
shapes suggest two different causes:

    OG x17, TO x10, SC x2      spread over all five banks, several authors,
                               consistent spelling — looks like a real
                               Expressive E extension Haken never defined
    FG.Bonneau, BF, N, A       one occurrence each — and `FG.Bonneau` is
                               plainly the `A=` AUTHOR field bleeding into the
                               `C=` tag list. That preset (`opeal`, 32:80) has
                               an EMPTY author, which is the other half of the
                               same fault.

Those need different answers. A real extension should be added to
`osmose/core/tags.py`; a decode fault should be fixed in the parser and the
affected rows re-read. Guessing which is which from the database alone is
exactly the mistake this project keeps writing down, so this asks the
instrument.

WHAT IT DOES. Recalls each of the 33 slots, waits for the configuration dump,
and reports the tag codes the device sends NOW against the ones the database
holds. Three outcomes per preset:

    same odd code again    the device really does send it — it is real, and
                           `tags.py` is what is wrong
    clean codes now        the stored row was a decode fault, and `--write`
                           repairs it
    a DIFFERENT name       the row was written from the wrong slot — see the
                           shifted-slot trap in CLAUDE.md — and that is a
                           bigger finding than the tags

IT DRIVES THE INSTRUMENT, so it uses `osmose.core.scanner.Scanner` rather than
its own timing. That state machine already knows the two things that make a
scan correct and are easy to get wrong: `SETTLE` after the recall, and
`quiet_for` on top of it, because "a burst is arriving" is not "the device has
finished" — with ConfigToMidi on, a preset load is TWO bursts with a gap, and
asking inside the gap lands the second burst in the collection you just opened,
answering for the preset BEFORE. That is how a previous rescan wrote seven of
bank 30's slots with the previous slot's preset.

DO NOT RUN IT WHILE THE MACHINE IS BUSY. The timing above is wall-clock, and a
CPU-starved run mis-attributes rather than failing — every shifted row is a real
preset with a real name, so the run carries on one behind and looks fine.

Created 2026-08-02, after the vendor's own tag tables showed 33 rows using
codes that are not in them.
"""

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from osmose.core import tags as preset_tags  # noqa: E402
from osmose.core.scanner import Scanner  # noqa: E402
from osmose.store.presets import EXPORT_PATH, PresetDatabase  # noqa: E402

EXPORT = EXPORT_PATH


def odd_rows(rows):
    """Every row carrying a code the vendor's tables do not define."""
    known = set(preset_tags.GROUP_OF)
    out = []
    for row in rows:
        codes = row.get("tags") or []
        if isinstance(codes, str):
            codes = [c for c in codes.split(",") if c]
        odd = [c for c in codes if c not in known]
        bank, program = row.get("bank"), row.get("program")
        if odd and bank is not None and program is not None:
            out.append({"bank": bank, "program": program,
                        "name": row.get("name") or "",
                        "author": row.get("author") or "",
                        "codes": list(codes), "odd": odd})
    return sorted(out, key=lambda r: (r["bank"], r["program"]))


def load_export():
    data = json.loads(EXPORT.read_text())
    return data["presets"] if isinstance(data, dict) else data


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", action="store_true",
                        help="name the affected presets and exit — no hardware")
    parser.add_argument("--write", action="store_true",
                        help="update the database with what the device says")
    parser.add_argument("--db", help="database URL (default: the app's own)")
    args = parser.parse_args()

    suspects = odd_rows(load_export())
    print(f"{len(suspects)} presets carry codes the vendor's tables do not define\n")
    for row in suspects:
        print(f"  {row['bank']}:{row['program']:<4} {row['name']:<26} "
              f"{','.join(row['odd']):<12} author={row['author']!r}")
    if args.list:
        return 0

    # ── The instrument ───────────────────────────────────────────────────
    from scan_presets import Link

    db = (PresetDatabase(args.db) if args.db else PresetDatabase.load())
    if not db.trustworthy:
        print("\nthe database could not be read — refusing to scan", file=sys.stderr)
        return 2

    link = Link()
    print(f"\nport: {link.port_name}")
    slots = [(r["bank"], r["program"]) for r in suspects]
    before = {(r["bank"], r["program"]): r for r in suspects}

    # A SCRATCH DATABASE UNLESS ASKED. `Scanner` records what it reads, and the
    # default here is to report rather than to write — a run taken while
    # something else is using the instrument should not be able to damage the
    # library it is investigating.
    target = db if args.write else PresetDatabase("sqlite:///:memory:")
    scanner = Scanner(target)
    scanner.begin(slots, now=time.monotonic())
    while scanner.pump(link, time.monotonic()):
        link.poll()
        time.sleep(0.002)

    print(f"\nread {scanner.index} of {len(slots)}; "
          f"{scanner.found} answered, {scanner.empty} empty\n")

    known = set(preset_tags.GROUP_OF)
    verdicts = {"real": [], "repaired": [], "MOVED": [], "silent": []}
    for (bank, program), was in before.items():
        row = target.get_slot(bank, program) if hasattr(target, "get_slot") else None
        if row is None or not getattr(row, "name", ""):
            verdicts["silent"].append((bank, program, was["name"]))
            continue
        now_codes = list(getattr(row, "tags", ()) or ())
        still_odd = [c for c in now_codes if c not in known]
        if row.name != was["name"]:
            verdicts["MOVED"].append((bank, program, was["name"], row.name))
        elif still_odd:
            verdicts["real"].append((bank, program, row.name, still_odd))
        else:
            verdicts["repaired"].append((bank, program, row.name,
                                         was["odd"], now_codes))

    if verdicts["MOVED"]:
        print("THE SLOT DISAGREES WITH THE NAME — this is the shifted-row fault,")
        print("not a tag problem. Stop and read the scanner trap in CLAUDE.md.")
        for bank, program, was_name, now_name in verdicts["MOVED"]:
            print(f"  {bank}:{program}  stored {was_name!r}  device says {now_name!r}")
        print()

    if verdicts["real"]:
        print("THE DEVICE REALLY SENDS THESE — they belong in osmose/core/tags.py:")
        for bank, program, name, odd in verdicts["real"]:
            print(f"  {bank}:{program:<4} {name:<26} {','.join(odd)}")
        print()

    if verdicts["repaired"]:
        print("DECODE FAULTS — the device sends clean codes:")
        for bank, program, name, odd, now_codes in verdicts["repaired"]:
            print(f"  {bank}:{program:<4} {name:<26} "
                  f"was {','.join(odd)}  now {','.join(now_codes)}")
        print()

    if verdicts["silent"]:
        print("NO ANSWER (empty slot, or the device did not report):")
        for bank, program, name in verdicts["silent"]:
            print(f"  {bank}:{program:<4} {name}")
        print()

    if not args.write:
        print("nothing was written — rerun with --write to repair the database.")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
