#!/usr/bin/env python3
"""What the Osmose's preset ADDRESS SPACE looks like, off disk, no instrument.

    python3 scripts/address_space.py            # the tracked export alone
    python3 scripts/address_space.py --archives  # ...joined to ref/

WHAT IT ANSWERS. `ccBankH` + Program Change is how every recall this project
has ever sent is addressed, and the one byte nobody has sent is `ccBankL`
(CC 32). Whether that byte matters is a question about whether anything on this
instrument lives at a program number above 127 — and that is answerable from
the tracked `preset_database.json` and Haken's shipped archives, with nothing
plugged in.

  bank 30..33   128 presets each, alphabetical, contiguous
  bank 34       17 factory (0..16), then 80 Expansion 01 (17..96), then 31 empty
  the whole placed set is TWO alphabetised runs and the bank boundaries are
  CROSSINGS rather than restarts: 30:127 'edgy fm' -> 31:0 'efferie'

...and with `--archives`, the join that makes the first run more than a shape:
30:0 .. 34:16 is EXACTLY Haken's 529 shipped Osmose factory presets, 529 of 529
by name, and none of the 80 in the second run is among them.

WHY THE SHAPE IS THE EVIDENCE. "No bank holds more than 128 programs" is not
something a scan can report — `PROGRAMS_PER_BANK` is 128 and `all_slots`
generates `range(128)`, so the scan could not have found a program above 127
whatever the device does. That is the recorder speaking, not the instrument.
What the scan CAN report is where the vendor put the breaks, and the vendor put
them at exactly 128: the alphabet runs straight through 30:127 into 31:0 with
no gap and no repeat, so a preset numbered 128 within a bank would be a second
name for one that already has an address.

The vendor says the same thing outright — `Osmose Preset Cookbook` p.596:
*"CC0..CC29 - 30 Playlists / CC30..CC89 - 60 Factory Preset Banks (5 used now) /
CC90..CC127 - 38 User Preset Banks"*, and *"Categories are no longer supported
... CC32 is no longer used"*. See `docs/VENDOR_DOCUMENTATION.md` §1.5.

READ ONLY. This never opens a MIDI port and never touches the network.
`tests/test_address_space.py` runs the half that needs no `ref/`.
"""

import argparse
import itertools
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from osmose.store.presets import EXPORT_PATH  # noqa: E402

EXPORT = EXPORT_PATH

_TAIL = Path("ref") / "Haken Editor 1052" / "HE" / "Firmware" / "SysPresets" / "Osmose"

BANKS = (30, 31, 32, 33, 34)
PROGRAMS = 128


def archives_dir() -> Path | None:
    """Locate Haken's shipped factory presets, or None.

    `ref/` is gitignored, so it exists only in the MAIN checkout — a script run
    from a worktree will not find it beside itself. The walk-up and the
    `HAKEN_EDITOR_REF` override are `verify_archive_ids.py`'s, restated here
    rather than imported because that module does a great deal more on the way
    in. **None is a legitimate answer**, not an error: the archive join is the
    half of this script that cannot be in git, and the half that can must still
    run without it.
    """
    override = os.environ.get("HAKEN_EDITOR_REF")
    if override:
        return Path(override) / "HE" / "Firmware" / "SysPresets" / "Osmose"
    for base in (REPO, *REPO.parents):
        if (base / _TAIL).is_dir():
            return base / _TAIL
    return None


def placed(export: dict) -> list[dict]:
    """The export's rows that carry an address, in address order.

    ADDRESSLESS ROWS ARE EXCLUDED AND THAT IS THE WHOLE POINT of separating
    them: 61 of the export's 670 rows have no bank or program and every one
    shares its name with a row that does, so counting all 670 would report a
    library of 670 where the instrument holds 609.
    """
    rows = [r for r in export["presets"]
            if r.get("bank") is not None and r.get("program") is not None]
    rows.sort(key=lambda r: (r["bank"], r["program"]))
    return rows


def runs(rows: list[dict]) -> list[list[dict]]:
    """Split the placed rows wherever the alphabet restarts.

    A RESTART IS A JOIN, not a fault. The factory set and Expansion 01 were
    each sorted before being laid down, so the only inversion in 609 slots is
    where the second begins — and finding the breaks this way rather than
    hard-coding 34:17 is what lets the script notice if a future scan lays
    down a third.
    """
    out: list[list[dict]] = [[]]
    for row in rows:
        if out[-1] and row["name"].strip().lower() < out[-1][-1]["name"].strip().lower():
            out.append([])
        out[-1].append(row)
    return out


def report(export: dict, with_archives: bool) -> int:
    rows = placed(export)
    empty = sorted(tuple(int(x) for x in slot.split(":")) for slot in export["empty"])
    faults = 0

    print(f"── the tracked export: {len(export['presets'])} rows, "
          f"{len(rows)} placed, {len(export['presets']) - len(rows)} addressless")
    print(f"   {len(empty)} slots recorded EMPTY\n")

    print("── per bank ────────────────────────────────────────────────────────")
    for bank in BANKS:
        here = [r for r in rows if r["bank"] == bank]
        gaps = [p for p in range(PROGRAMS)
                if p not in {r["program"] for r in here}
                and (bank, p) not in empty]
        top = max((r["program"] for r in here), default=-1)
        print(f"   bank {bank}: {len(here):>3} placed, highest program {top:>3}, "
              f"{len([e for e in empty if e[0] == bank]):>2} empty, "
              f"{len(gaps)} unaccounted")
        if top >= PROGRAMS:
            print("      ^^ A PROGRAM AT OR ABOVE 128. Everything this script "
                  "concludes is void.")
            faults += 1

    unplaced_banks = sorted({r["bank"] for r in rows} - set(BANKS))
    if unplaced_banks:
        print(f"   ...and rows in banks {unplaced_banks}, which this script "
              "does not know about")
        faults += 1

    print("\n── the alphabet ────────────────────────────────────────────────────")
    for index, run in enumerate(runs(rows), start=1):
        first, last = run[0], run[-1]
        print(f"   run {index}: {len(run):>3} presets, "
              f"{first['bank']}:{first['program']} {first['name']!r} .. "
              f"{last['bank']}:{last['program']} {last['name']!r}")

    crossings = [(a, b) for a, b in itertools.pairwise(rows)
                 if a["bank"] != b["bank"]]
    print("\n   bank boundaries — a CROSSING keeps the alphabet, a restart breaks it:")
    for a, b in crossings:
        kept = a["name"].strip().lower() < b["name"].strip().lower()
        print(f"     {a['bank']}:{a['program']} {a['name']!r} -> "
              f"{b['bank']}:{b['program']} {b['name']!r}   "
              f"{'crossing' if kept else 'RESTART'}")

    if with_archives:
        print("\n── the vendor's own 529 ────────────────────────────────────────────")
        root = archives_dir()
        if root is None:
            print("   no SysPresets/Osmose corpus anywhere above this tree.")
            print("   ref/ is gitignored and lives in the MAIN checkout; set "
                  "HAKEN_EDITOR_REF to point at it.")
            print("   NOT A FAILURE — it is the half of this that cannot be in git.")
        else:
            names = {p.stem.strip().lower() for p in root.glob("*.mid")}
            first_run = runs(rows)[0]
            in_run = {r["name"].strip().lower() for r in first_run}
            print(f"   {len(names)} archives on disk, run 1 is {len(in_run)} presets")
            print(f"   run 1 names found among the archives: {len(in_run & names)}")
            missing = sorted(in_run - names)
            extra = sorted(names - in_run)
            if missing or extra:
                print(f"   run 1 NOT in the archives: {missing}")
                print(f"   archives NOT in run 1:     {extra}")
                faults += 1
            else:
                print("   **529 of 529.** The first run IS the vendor's factory set, "
                      "in order.")
            for index, run in enumerate(runs(rows)[1:], start=2):
                shared = {r["name"].strip().lower() for r in run} & names
                print(f"   run {index} names also in the archives: {len(shared)}")

    print("\n── what this settles ───────────────────────────────────────────────")
    print("   Nothing on this instrument is addressed above program 127, so")
    print("   `ccBankL` (CC 32) has no destination to reach — and the Osmose")
    print("   Preset Cookbook p.596 says the byte is retired on this device")
    print("   outright. See docs/OSMOSE_MIDI_PROTOCOL.md and TODO item 8.")
    return 1 if faults else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archives", action="store_true",
                        help="also join run 1 against Haken's shipped .mid "
                             "archives in ref/ (main tree only)")
    args = parser.parse_args()
    if not EXPORT.is_file():
        print(f"{EXPORT} is not here.")
        return 2
    return report(json.loads(EXPORT.read_text()), args.archives)


if __name__ == "__main__":
    sys.exit(main())
