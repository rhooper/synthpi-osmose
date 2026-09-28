################################################################################
# test_doc_paths.py — the thing that keeps a path in a document leading
# somewhere.
#
# The 2026-09-28 publication review found twenty-five paths in the maintained
# documents that led nowhere: v1's directory names used as if current, test
# files deleted with v1's suite and named as live, design specs cited under an
# `archive/` path they never had, a companion page promised and never
# committed. Nothing about any of them looked wrong. `scripts/check_doc_paths.py`
# is the gate; this file is what runs it, because a check nobody runs is not
# a proof — `gen_hues.py --check`, `test_press.py` and `split_traps.py --join`
# each taught that once.
#
# THE RULE IT ENFORCES IS CLAUDE.md § CONVENTIONS' OWN: a removed file may be
# cited when the paragraph says so and says how to find it again. The gate's
# blind spots are stated in the script's own header.
################################################################################

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "scripts" / "check_doc_paths.py"


def _run(*files: Path):
    return subprocess.run(
        [sys.executable, str(CHECKER), *map(str, files)],
        capture_output=True, check=False, text=True, cwd=ROOT)


def test_every_path_named_in_the_maintained_docs_resolves():
    """Exists, is the tail of a tracked path, is generated-and-ignored, or
    sits in a paragraph that says it was removed. Anything else is listed."""
    run = _run()
    assert run.returncode == 0, (
        "a document names a path that leads nowhere and says nothing about it.\n"
        "Run: python3 scripts/check_doc_paths.py\n\n"
        f"{run.stdout}{run.stderr}")


def test_the_gate_has_something_to_police():
    """A floor, because 'nothing failed' and 'nothing was checked' look alike.
    The maintained docs named ~900 checkable paths on 2026-09-28."""
    run = _run()
    counted = [int(w) for w in run.stdout.split() if w.isdigit()]
    assert counted and counted[0] >= 500, (
        f"the gate reported {counted or 'no'} path references — it is "
        f"passing because it found nothing to check.\n{run.stdout}{run.stderr}")


def test_a_missing_path_is_reported_and_a_marked_one_is_not(tmp_path):
    """The known positive. One paragraph names a file that does not exist and
    says nothing; another names one and says it was removed. Only the first
    may be reported, by file and line."""
    doc = tmp_path / "sample.md"
    doc.write_text(
        "# Sample\n\n"
        "See `osmose/no_such_file.py` for the details.\n\n"
        "The old `osmose/gone_for_good.py` (removed 2026-01-01; git history)\n"
        "did the same thing.\n\n"
        "And `osmose/version.py` is real.\n")
    run = _run(doc)
    assert run.returncode == 1, f"the checker passed a missing path:\n{run.stdout}"
    assert "osmose/no_such_file.py" in run.stderr, run.stderr
    assert "sample.md:3" in run.stderr, run.stderr
    assert "gone_for_good" not in run.stderr, (
        "a path whose paragraph says it was removed was reported anyway")
