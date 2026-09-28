################################################################################
# test_traps.py — the thing that keeps a rule joined to its evidence.
#
# On 2026-08-04 CLAUDE.md was 3,960 lines, of which 3,075 were the trap list,
# every entry in the context of every session before anybody had asked a
# question. The compaction kept the RULE there, one to three lines apiece, and
# moved the EVIDENCE — what was measured, when, against which firmware, and
# what the measurement does not cover — into five topic documents.
#
# THE POINTER IS THE WORDS THEMSELVES, WHICH IS WHY THIS FILE EXISTS. There is
# no per-trap link and no anchor to maintain: a rule in CLAUDE.md and its `###`
# heading in the doc are the same sentence typed twice, and the reader finds
# the evidence by looking up the words they just read. That is cheap and it is
# also silent — nothing about a rule whose heading was reworded LOOKS wrong. It
# reads perfectly, and leads nowhere.
#
# A CHECK NAMED IN A DOCUMENT AND RUN BY NOTHING IS A CHECK THAT DOES NOT
# EXIST. `gen_hues.py --check` proved that the expensive way, `test_press.py`
# proved it a second time, and `split_traps.py --join` is not going to be the
# third.
#
# WHAT IT CANNOT SEE, stated because a gate's blind spot is the useful half:
# it compares HEADLINES. A rule whose headline still matches while its body has
# drifted from the evidence underneath passes here, and so does a doc heading
# whose entry was gutted. This asserts the two files still refer to each other,
# never that either is true.
################################################################################

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPLIT_TRAPS = ROOT / "scripts" / "split_traps.py"

#: The five topic documents, and the CLAUDE.md sections that feed them. Named
#: here rather than imported so that deleting a document fails THIS test with
#: its own diagnosis, instead of failing on an import somewhere less obvious.
TRAP_DOCS = [
    "TRAPS_INSTRUMENT.md",
    "TRAPS_SURFACE.md",
    "TRAPS_TESTING.md",
    "TRAPS_DATA.md",
    "TRAPS_TOOLING.md",
]


def test_every_rule_in_CLAUDE_md_joins_the_evidence_it_points_at():
    """`--join`: same sections, same order, same opening words.

    Watched fail: reordering two bullets in one section, and rewording a
    heading past the sixty characters the comparison uses — the first reports
    the pair that parted company, the second names the section and both
    spellings.
    """
    run = subprocess.run(
        [sys.executable, str(SPLIT_TRAPS), "--join"],
        capture_output=True,
        check=False,
        text=True,
        cwd=ROOT,
    )
    assert run.returncode == 0, (
        "a trap's rule no longer joins its evidence heading.\n"
        "Run: python3 scripts/split_traps.py --join\n\n"
        f"{run.stdout}{run.stderr}"
    )


def test_the_trap_documents_are_all_present():
    """The join gate reads these five; a missing one must say so HERE.

    Without this, deleting a document makes `--join` report that a whole
    section has zero headings against N rules — true, and a diagnosis three
    steps from the cause.
    """
    missing = [d for d in TRAP_DOCS if not (ROOT / "docs" / d).is_file()]
    assert not missing, f"trap documents named by the join gate are gone: {missing}"


def test_the_gate_has_something_to_police():
    """A floor, because "nothing failed" and "nothing was checked" look alike.

    `--join` over zero traps passes perfectly. The count is the denominator
    that makes the pass mean something: 175 is what the compaction produced
    and 214 is the count on 2026-09-28 — a floor rather than an equality,
    since traps get added, but one close enough to the truth to notice a
    section going missing.
    """
    run = subprocess.run(
        [sys.executable, str(SPLIT_TRAPS), "--join"],
        capture_output=True,
        check=False,
        text=True,
        cwd=ROOT,
    )
    counted = [int(w) for w in run.stdout.split() if w.isdigit()]
    assert counted and counted[0] >= 205, (
        f"the join gate reported {counted or 'no'} traps — it is passing "
        f"because it found nothing to check.\n{run.stdout}{run.stderr}"
    )
