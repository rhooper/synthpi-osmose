#!/usr/bin/env python3
"""Prove every rule in CLAUDE.md still leads to its evidence heading.

CLAUDE.md's trap list is the RULE, one to three lines apiece; the EVIDENCE —
what was measured, when, against which firmware, and what the measurement
does not cover — lives in five topic documents under `docs/`. There is no
per-trap link between the two: a rule in CLAUDE.md and its `###` heading in
the doc are the same sentence typed twice, and a reader finds the evidence by
looking up the words they just read. That is cheap and it is also silent —
nothing about a rule whose heading was reworded LOOKS wrong. It reads
perfectly, and leads nowhere. This is the gate: every `###` in a topic doc
must have a rule in CLAUDE.md, in the same section, in the same order,
opening with the same words. `tests/test_traps.py` runs it, because a check
nobody runs is not a proof and this repository has learned that three times.

HISTORY, FOR CONTEXT ONLY. CLAUDE.md was 3,960 lines on 2026-08-04, of which
3,075 were the trap list — 261 entries loaded into every session before
anybody had asked a question. This script did that day's extraction: it lifted
each entry's text out of CLAUDE.md verbatim and filed it under an anchor
heading in the doc for its section, then verified nothing was dropped or
reflowed on the way out. That machinery (`--write`/`--check`, the parser, the
grouping-by-continuation, the anchor-slug logic) is retired as of 2026-08-06 —
CLAUDE.md's trap sections are the SHORT form now, hand-condensed since that
day, and re-running an extraction against them would overwrite the topic docs'
own longer evidence with truncated copies of the current rules. `git log
--follow -- scripts/split_traps.py` has the original if a trap list
ever grows long enough to need re-splitting.

Usage
-----
    python3 scripts/split_traps.py           # THE GATE: rules <-> evidence
    python3 scripts/split_traps.py --join     # same thing, spelled out
"""

import argparse
import re
import sys
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CLAUDE_MD = REPO / "CLAUDE.md"
DOCS = REPO / "docs"

#: Which trap section files into which document — the grouping the trap list
#: was already organised by: WHAT YOU WOULD BE DOING when you hit the trap. A
#: reader writing QML wants the touch and layout traps in the same file, and
#: never wants the store's.
LAYOUT: dict[str, tuple[str, str]] = {
    "Working on the instrument": (
        "TRAPS_INSTRUMENT.md",
        "Traps — working on the instrument",
    ),
    "Writing QML": ("TRAPS_SURFACE.md", "Traps — the surface"),
    "Touch and rotation": ("TRAPS_SURFACE.md", "Traps — the surface"),
    "Layout and fonts": ("TRAPS_SURFACE.md", "Traps — the surface"),
    "Testing": ("TRAPS_TESTING.md", "Traps — testing"),
    "The preset database": ("TRAPS_DATA.md", "Traps — the store and the loader"),
    "Python and the loader": ("TRAPS_DATA.md", "Traps — the store and the loader"),
    "Logging": ("TRAPS_TOOLING.md", "Traps — logging, linting, the appliance"),
    "Linting": ("TRAPS_TOOLING.md", "Traps — logging, linting, the appliance"),
    "The appliance": ("TRAPS_TOOLING.md", "Traps — logging, linting, the appliance"),
}


def _norm(text: str) -> str:
    """Reduce a headline to the words in it, for comparing two spellings.

    A rule in CLAUDE.md and its heading in the doc are the same sentence typed
    twice, so they differ in the ways prose differs — a heading truncated with
    an ellipsis, emphasis moved, a backtick added. None of those mean the join
    is broken and all of them break `==`.
    """
    text = unicodedata.normalize("NFKD", text)
    text = re.sub(r"[`*_]", "", text).replace("…", "").replace("...", "")
    text = re.sub(r"[^a-z0-9 ]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def _headings_by_section() -> dict[str, list[str]]:
    """Every `###` in the topic docs, grouped by the `##` it sits under."""
    found: dict[str, list[str]] = {}
    for doc in sorted({v[0] for v in LAYOUT.values()}):
        section = None
        for line in (DOCS / doc).read_text().split("\n"):
            if line.startswith("## "):
                section = line[3:].strip()
                found.setdefault(section, [])
            elif line.startswith("### ") and section is not None:
                found[section].append(line[4:].strip())
    return found


def _rules_by_section() -> dict[str, list[str]]:
    """Every top-level bullet in CLAUDE.md's trap sections, grouped the same way.

    Fenced blocks are skipped — a rule may quote a capture whose lines
    legitimately begin with `-`.
    """
    found: dict[str, list[str]] = {}
    section, fenced = None, False
    for line in CLAUDE_MD.read_text().split("\n"):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        if line.startswith("## "):
            section = line[3:].strip()
            if section in LAYOUT:
                found.setdefault(section, [])
        elif line.startswith("- ") and section in LAYOUT:
            found[section].append(line[2:])
    return found


def join() -> int:
    """Prove every rule in CLAUDE.md still leads to its evidence."""
    headings, rules = _headings_by_section(), _rules_by_section()
    problems: list[str] = []

    for section in LAYOUT:
        theirs, ours = headings.get(section, []), rules.get(section, [])
        if len(theirs) != len(ours):
            problems.append(
                f"{section}: {len(theirs)} headings in {LAYOUT[section][0]} "
                f"against {len(ours)} rules in CLAUDE.md"
            )
            continue
        for heading, rule in zip(theirs, ours, strict=True):
            a, b = _norm(heading), _norm(rule)
            # Either may be the longer spelling: the doc heading is cut at a
            # clause boundary, and a rule may complete it.
            if not (b.startswith(a[:60]) or a.startswith(b[:60])):
                problems.append(
                    f"{section}: a rule and its heading have parted company\n"
                    f"      doc: {heading[:72]}\n"
                    f"   CLAUDE: {rule[:72]}"
                )

    for problem in problems:
        print(f"  {problem}", file=sys.stderr)
    total = sum(len(v) for v in headings.values())
    if problems:
        print(f"\nFAIL — {len(problems)} of {total} traps do not join.", file=sys.stderr)
        return 1
    print(f"OK — all {total} rules in CLAUDE.md join their evidence heading.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--join", action="store_true",
                    help="explicit spelling of the only thing this does")
    ap.parse_args()
    return join()


if __name__ == "__main__":
    raise SystemExit(main())
