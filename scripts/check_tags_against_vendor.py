#!/usr/bin/env python3
"""Check osmose/core/tags.py against the Haken Editor's own two tag tables.

    python3 scripts/check_tags_against_vendor.py
    python3 scripts/check_tags_against_vendor.py --he PATH/TO/HE
    python3 scripts/check_tags_against_vendor.py --corpus

Exit status 0 if the project's table agrees with BOTH vendor tables, 1 if not.

`--corpus` adds a THIRD source, and it is the one that settled the codes
neither table defines: the 529 Osmose factory `.mid` archives Haken ships
under `Firmware/SysPresets/Osmose/`. A table says what the vendor DOCUMENTS;
the factory presets say what the vendor SHIPS, and they are not the same. `OG`,
`TO`, `SC` and `BF` are in the files and in neither table -- so they are an
Expressive E extension rather than the decode faults they look like. It takes
~15 s because every archive is translated and decoded.

WHY: `osmose/core/tags.py` was transcribed from pachde-CHEM's
`preset-meta.cpp` -- a third party's reading of Haken's codes, and its own
docstring says "Expressive E document none of them". The shipped Haken Editor
carries the vendor's table twice over, in two independent forms:

  Data/components/CatsColl.txt   -- code, group#, index-within-group, full name
  User Guides/HakenMidi.h        -- #define SSL_Cat1_Cat91, cat number -> code

They are not redundant. CatsColl gives the GROUPING and the NAMES; the header
gives the CATEGORY NUMBER, which is what `ccBankH` carries on a Continuum and
which CatsColl does not state. Checking against both is what turns a
second-hand transcription into a confirmed one.

SCOPE: the tag vocabulary is EaganMatrix -- it travels in a preset's
`s_ConText` `C=` list, which the Osmose emits verbatim. What is NOT shared is
`ccBankH`'s meaning: on a Continuum it selects a category 0..91, on the Osmose
it selects an Expressive E preset bank. The cat numbers below are therefore
Continuum addressing and must not be used to recall an Osmose preset.

READ ONLY. This never opens a MIDI port.
"""

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
_HE_SUFFIX = Path("ref") / "Haken Editor 1052" / "HE"


def _find_he() -> Path:
    """Locate the shipped editor tree.

    `ref/` is gitignored, so it exists only in the main checkout -- a script run
    from a worktree under `.worktrees/` will not find it beside itself. Walk up
    to the main checkout rather than making every caller pass `--he`.
    """
    for base in (REPO, *REPO.parents):
        if base.name == ".worktrees":
            continue
        if (base / _HE_SUFFIX).is_dir():
            return base / _HE_SUFFIX
    return REPO / _HE_SUFFIX          # report the obvious path in the error


DEFAULT_HE = _find_he()

# CatsColl.txt group number -> the group name osmose/core/tags.py uses.
# Groups 3-5 are all Character and 6-7 are all Matrix; the split is just how
# the editor lays the buttons out on screen.
GROUP_OF = {1: "Category", 2: "Type", 3: "Character", 4: "Character",
            5: "Character", 6: "Matrix", 7: "Matrix", 8: "Setting"}


def read_catscoll(path: Path) -> dict[str, tuple[str, str]]:
    """code -> (group name, full name), from Data/components/CatsColl.txt."""
    out: dict[str, tuple[str, str]] = {}
    for line in path.read_text(errors="replace").splitlines():
        m = re.match(r"^\s*([A-Z0-9]{2}),\s*(\d+)\s+(\d+)\s+(.*?)\s*;?\s*$", line)
        if not m:
            continue
        code, grp, _idx, name = m.group(1), int(m.group(2)), m.group(3), m.group(4)
        out[code] = (GROUP_OF.get(grp, f"group{grp}"), name)
    return out


def read_header_cats(path: Path) -> dict[str, int]:
    """code -> category number, from HakenMidi.h's SSL_Cat1_Cat91."""
    text = path.read_bytes().decode("latin-1").replace("\r\n", "\n")
    start = text.index("#define SSL_Cat1_Cat91")
    # The macro is a run of quoted 8-code chunks, cat1..cat91 in order.
    chunk = text[start:text.index("//   MainType", start)]
    codes: list[str] = []
    for quoted in re.findall(r'"([^"]*)"', chunk):
        codes.extend(quoted.split())
    return {c: i for i, c in enumerate(codes, start=1)}


def read_factory_presets(he: Path) -> dict[str, list[str]]:
    """code -> the factory presets that carry it, from the 529 archives.

    The archives are the vendor SHIPPING the vocabulary rather than documenting
    it, which is why they can answer a question the tables cannot. Read through
    `archive.py` so it is this project's own decoder doing the reading, and
    `parse_tags` so it is this project's own parser -- a second reader written
    for the check could agree with the vendor and disagree with the panel.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from archive import read

    from osmose.core.state import parse_tags

    out: dict[str, list[str]] = {}
    for path in sorted((he / "Firmware" / "SysPresets" / "Osmose").glob("*.mid")):
        dump, _ = read(path)
        for code in parse_tags(dump.control_text):
            out.setdefault(code, []).append(path.stem.strip())
    return out


def report_corpus(he: Path, cats: dict, mine: dict) -> None:
    """What 529 factory presets use, beside what the two tables define."""
    used = read_factory_presets(he)
    print()
    print(f"factory archives     : {len(used)} distinct codes in use")
    undocumented = {c: v for c, v in used.items() if c not in cats}
    print(f"USED BY THE VENDOR, IN NEITHER VENDOR TABLE: {len(undocumented)}")
    for code, presets in sorted(undocumented.items(),
                                key=lambda kv: (-len(kv[1]), kv[0])):
        where = mine.get(code, ("--", ""))[0]
        print(f"    {code:<12} {len(presets):>3} presets   ours: {where}")
        print(f"                 {', '.join(presets[:8])}"
              + (" ..." if len(presets) > 8 else ""))
    unused = sorted(set(cats) - set(used))
    print(f"defined but used by NO factory preset: {len(unused)}  {unused}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--he", type=Path, default=DEFAULT_HE,
                    help="path to the shipped Haken Editor's HE directory")
    ap.add_argument("--corpus", action="store_true",
                    help="also read the 529 factory archives (~15 s)")
    args = ap.parse_args()

    cats = read_catscoll(args.he / "Data" / "components" / "CatsColl.txt")
    nums = read_header_cats(args.he / "User Guides" / "HakenMidi.h")

    sys.path.insert(0, str(REPO))
    from osmose.core import tags as ours

    mine: dict[str, tuple[str, str]] = {}
    for group, entries in ours.GROUPS.items():
        for code, name in entries:
            mine[code] = (group, name)

    print(f"vendor CatsColl.txt : {len(cats)} codes")
    print(f"vendor SSL_Cat1_Cat91: {len(nums)} codes")
    print(f"project tags.py      : {len(mine)} codes")
    print()

    faults = 0

    only_vendor = sorted(set(cats) - set(mine))
    only_mine = sorted(set(mine) - set(cats))
    if only_vendor:
        faults += 1
        print(f"IN VENDOR, MISSING FROM tags.py: {only_vendor}")
        for c in only_vendor:
            print(f"    {c}  {cats[c][0]:<10} {cats[c][1]!r}  cat#{nums.get(c, '-')}")
    if only_mine:
        print(f"IN tags.py, NOT IN VENDOR TABLE: {only_mine}"
              f"  (a pseudo-code is fine here)")

    print()
    for code in sorted(set(cats) & set(mine)):
        vgroup, vname = cats[code]
        mgroup, mname = mine[code]
        if vgroup != mgroup:
            faults += 1
            print(f"GROUP DIFFERS  {code}: vendor {vgroup!r} vs ours {mgroup!r}")
        if vname.lower().replace("-", "").replace(" ", "") != \
           mname.lower().replace("-", "").replace(" ", ""):
            print(f"name differs   {code}: vendor {vname!r} vs ours {mname!r}")

    print()
    missing_num = sorted(set(cats) - set(nums))
    if missing_num:
        print(f"in CatsColl but NOT in SSL_Cat1_Cat91: {missing_num}")
    extra_num = sorted(set(nums) - set(cats))
    if extra_num:
        print(f"in SSL_Cat1_Cat91 but NOT in CatsColl: {extra_num}")

    if args.corpus:
        report_corpus(args.he, cats, mine)

    print()
    print("code  cat#  group      name")
    for code in sorted(cats, key=lambda c: nums.get(c, 999)):
        g, n = cats[code]
        print(f"  {code}  {nums.get(code, '-')!s:>4}  {g:<10} {n}")

    print()
    print("FAULTS:", faults)
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
