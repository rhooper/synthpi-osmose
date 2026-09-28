#!/usr/bin/env python3
"""Repair the tracked preset export from Haken's own factory archives.

    python3 scripts/repair_from_archives.py            # report only
    python3 scripts/repair_from_archives.py --write    # apply
    python3 scripts/repair_from_archives.py --json PATH --he PATH

READ ONLY on `ref/`. Never opens a MIDI port. The only file it can write is
`preset_database.json`, and only with `--write`.

WHY THIS EXISTS
    `ref/Haken Editor 1052/HE/Firmware/SysPresets/Osmose/` holds 529 `.mid`
    archives -- the Osmose's own factory presets, as Haken ships them.
    `scripts/archive.py` translates one into the wire form so that THIS
    project's decoder reads it, and `docs/HAKEN_ARCHIVE_CORPUS.md` §2 proves
    the translation against `fat model d`, the one preset held in both forms:
    25 of 25 patch points identical and the control text byte-for-byte, all 158
    characters. So the archive is a trustworthy second source for everything
    that travels in `s_ConText` -- the six macro labels, the `C=` tags and the
    `A=` author -- and it is available with no instrument in the room.

    Two things in the library need it.

    (a) TWO PLACED ROWS ARE ANNOUNCEMENT-ONLY STUBS. `op2bell` (32:78) and
        `opead` (32:79) carry tags and nothing else -- no macro labels, no
        author, no mod-slider link. That is exactly the fingerprint CLAUDE.md
        records: a preset load is TWO bursts, the ~20-message announcement
        carries a TRUNCATED `s_ConText` holding the tags alone, and for a while
        `_remember` let that announcement spend the recall context the ~650
        message configuration behind it needed.

    (b) FIFTEEN ROWS KEEP THE WIRE'S UNDERSCORE ESCAPING in `author`:
        `C.Duquesne_E.Eagan` where the credit is `C.Duquesne E.Eagan`. The
        control text is space-separated, so a space would end the field;
        `parse_author` has undone it since a9c790d and every row written since
        is clean. These fifteen predate it. It is STORED DATA, not a live
        parser bug -- proven, because the archive's text put through the
        current `parse_author` gives the spaced form for all fifteen.

WHAT IT MAY OVERWRITE, AND WHAT IT MAY NOT
    A repair that blanked a good row would be worse than the stubs, so the
    rules are narrow and stated rather than implied:

    * FILL ONLY WHAT IS EMPTY. `author`, `macros` and `slider_macro` are
      written only where the library holds nothing and the archive holds
      something. A value that disagrees is never touched -- there is exactly
      one in 529 (`fukuel`'s mod-slider target, archive iv, library i) and it
      is left alone, because the corpus cannot tell an Expressive E revision to
      the shipped sound from a stale row.
    * TAGS ARE NEVER TOUCHED. 529 of 529 already agree, and tags are the one
      field a truncated announcement DOES carry correctly, so there is nothing
      to repair and everything to lose.
    * NAME, BANK, PROGRAM, FAVOURITE and the `empty` list are never touched. A
      star cannot be recovered by re-reading the device; the others are the
      row's identity.
    * The escaping fix is applied only where `unescape_credit(stored)` equals
      the archive's author -- i.e. where the stored form differs from the
      vendor's by the encoding ALONE.

AN ADDRESSLESS ROW IS NOT INERT, WHICH IS WHY IT IS NOT SIMPLY SKIPPED
    61 of the export's 670 rows carry no address; each shares its name with a
    placed row, and the browser shows 609. It is tempting to read those 61 as
    dead weight that `record()` collapses on the way in. THEY ARE NOT. Rule 2
    matches an addressless observation BY NAME, placed rows first, and `_apply`
    at a non-overwriting source still writes every field the observation holds
    non-empty. So a value sitting on an addressless row lands on the PLACED row
    on every restore -- and lands SECOND, because the export lists placed rows
    first.

    That cuts both ways and this script treats the two halves differently:

    * An EMPTY field on an addressless row writes nothing, so it is left empty.
      Filling it would change no outcome and would erase the evidence of what
      those rows are -- 53 of the 61 are announcement-learned stubs.
    * A NON-EMPTY field on an addressless row DOES reach the library, so it is
      unescaped like any other. Without this the repair to `waterphonie` would
      be undone by the first restore, by its own twin.

    Reported and NOT acted on: five addressless rows hold a `tags` list that
    differs from their placed twin's, and four of the five are SHORTER --
    `dubby reeds` loses OG and CN, `kinell` and `mafrila` lose OG, `synky`
    loses A. Proven, not inferred: importing just those rows into an in-memory
    store gives the short list. That is a fault in the store's enrichment rule
    rather than in the data, and it is left for somebody to decide on
    deliberately; see CLAUDE.md.

WHY THIS IS SAFE TO DO OFFLINE
    Every field written here is one the next recall of that preset would
    supply anyway. A `RECALL_ANSWER` overwrites the row wholesale
    (`store/presets.py::_apply`), so the repair is self-correcting against the
    instrument rather than something the instrument has to be told about.

    The confidence is not uniform, and the difference is worth stating. The
    macro labels and the author are TEXT, and the Osmose was proven to transmit
    Haken's control text unaltered. `slider_macro` is `s_Mat_Poke` id 53
    (Pedal2), a configuration value the instrument could in principle hold
    differently -- and does for one preset in 528.
"""

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from archive import read  # noqa: E402

from osmose.core.state import (  # noqa: E402
    macro_driven_by_pedal2,
    parse_author,
    parse_macro_labels,
    unescape_credit,
)
from osmose.store.presets import EXPORT_PATH  # noqa: E402

_ARCHIVES = Path("ref") / "Haken Editor 1052" / "HE" / "Firmware" / \
            "SysPresets" / "Osmose"
MACRO_SLOTS = 6


def _find_archives() -> Path:
    """Locate the shipped factory presets.

    `ref/` is gitignored, so it exists only in the main checkout -- a script run
    from a worktree under `.worktrees/` will not find it beside itself. Walk up
    to the main checkout rather than making every caller pass `--he`. Lifted
    from `check_tags_against_vendor.py`, which hit this first.
    """
    for base in (REPO, *REPO.parents):
        if base.name == ".worktrees":
            continue
        if (base / _ARCHIVES).is_dir():
            return base / _ARCHIVES
    return REPO / _ARCHIVES              # report the obvious path in the error


def load_archives(root: Path) -> dict[str, dict]:
    """Every factory preset, keyed by name, as the library stores its fields.

    The FILENAME is the preset name -- there is no `s_Name` stream in any of
    the 529 files. One of them is `fm piano1 .mid`, with a trailing space that
    the library does not have, so the stem is stripped.
    """
    out: dict[str, dict] = {}
    for path in sorted(root.glob("*.mid")):
        dump, _ = read(path)
        labels = parse_macro_labels(dump.control_text)
        out[path.stem.strip()] = {
            "author": parse_author(dump.control_text),
            "macros": [labels.get(n, "") for n in range(1, MACRO_SLOTS + 1)],
            "slider_macro": macro_driven_by_pedal2(dump),
        }
    return out


def _filled(value) -> bool:
    """Does the library hold anything here? A list of six empty strings is not
    a value -- that is precisely what an announcement-only stub looks like."""
    if isinstance(value, list):
        return any(value)
    return value is not None and value != ""


def plan(rows: list[dict], archives: dict[str, dict]) -> dict[str, list]:
    """What would be written, what would not, and what only gets reported.

    Nothing here mutates anything. `--write` applies `fills` and `unescapes`
    and nothing else.
    """
    out = {"fills": [], "unescapes": [], "disagreements": [], "shadowing": []}
    placed = {r["name"]: r for r in rows if r.get("bank") is not None}

    for row in rows:
        addressless = row.get("bank") is None
        vendor = archives.get(row.get("name"))

        if addressless:
            # It reaches the placed row on restore, so what it HOLDS has to be
            # right; what it lacks is somebody else's business. See the header.
            twin = placed.get(row.get("name"))
            if twin is not None:
                for field in ("author", "tags", "macros", "slider_macro"):
                    ours = row.get(field)
                    if _filled(ours) and ours != twin.get(field):
                        out["shadowing"].append((row, field, ours,
                                                 twin.get(field)))

        if vendor is None:              # Expressive E's own additions: 80 rows
            continue
        for field in ("author", "macros", "slider_macro"):
            ours, theirs = row.get(field), vendor[field]
            if ours == theirs or not _filled(theirs):
                continue
            if not _filled(ours):
                if not addressless:
                    out["fills"].append((row, field, ours, theirs))
            elif field == "author" and unescape_credit(ours) == theirs:
                out["unescapes"].append((row, field, ours, theirs))
            else:
                out["disagreements"].append((row, field, ours, theirs))
    return out


def _where(row: dict) -> str:
    if row.get("bank") is None:
        return f"  --:--  {row['name']!r}"
    return f"{row['bank']}:{row['program']:<3} {row['name']!r}"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path, default=EXPORT_PATH,
                    help="the tracked export to read, and with --write, rewrite")
    ap.add_argument("--he", type=Path, default=None,
                    help="path to the SysPresets/Osmose directory")
    ap.add_argument("--write", action="store_true",
                    help="apply the repairs. Without it nothing is written.")
    args = ap.parse_args(argv)

    root = args.he or _find_archives()
    if not root.is_dir():
        print(f"no factory archives at {root}", file=sys.stderr)
        return 2

    payload = json.loads(args.json.read_text())
    rows = payload.get("presets", [])
    archives = load_archives(root)

    placed = [r for r in rows if r.get("bank") is not None]
    matched = [r for r in placed if r.get("name") in archives]
    print(f"archives {len(archives)}   export rows {len(rows)} "
          f"({len(placed)} placed, {len(rows) - len(placed)} addressless)")
    print(f"placed rows with a factory archive: {len(matched)}")
    print()

    work = plan(rows, archives)
    fills, unescapes = work["fills"], work["unescapes"]

    print(f"FILL an empty field from the archive  : {len(fills)}")
    for row, field, _, theirs in fills:
        print(f"    {_where(row):<28} {field:<12} <- {theirs!r}")
    print(f"UNDO the wire's underscore escaping   : {len(unescapes)}")
    for row, field, ours, theirs in unescapes:
        print(f"    {_where(row):<28} {ours!r} -> {theirs!r}")
    print(f"DISAGREE with the archive, LEFT ALONE : "
          f"{len(work['disagreements'])}")
    for row, field, ours, theirs in work["disagreements"]:
        print(f"    {_where(row):<28} {field:<12} library {ours!r} "
              f"archive {theirs!r}")
    print(f"ADDRESSLESS ROWS THAT SHADOW A PLACED ONE ON RESTORE : "
          f"{len(work['shadowing'])}")
    for row, field, ours, twin in work["shadowing"]:
        print(f"    {_where(row):<28} {field:<12} would write {ours!r}")
        print(f"    {'':<28} {'':<12}        over {twin!r}")
    print()

    if not args.write:
        print("report only. --write applies the first two lists and no other.")
        return 0

    for row, field, _, theirs in fills + unescapes:
        row[field] = list(theirs) if isinstance(theirs, list) else theirs
    args.json.write_text(json.dumps(payload, indent=1))
    print(f"wrote {len(fills) + len(unescapes)} repairs to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
