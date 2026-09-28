#!/usr/bin/env python3
"""Prove every file path the maintained documents name still leads somewhere.

A path in a document is a promise: the reader can go there. This tree's
documents are long, dated, and honest about what was measured — and they name
files by path constantly. Files move (v1's `midi/`, `device/` and `ui/` became
`wire/`, `core/` and `qt/`), get deleted (v1's suite, the MODULES prototype,
the 3D screensavers), or were never committed at all (a session's own
scratch script). Nothing about a stale path LOOKS wrong: it reads perfectly and
leads nowhere. The 2026-09-28 publication review found twenty-five of them.

THE RULE THIS ENFORCES is CLAUDE.md § Conventions' own: a removed file may be
cited if the same paragraph says it was removed and how to find it again. So a
path passes when it exists, when it is the tail of a tracked path (documents
say `session.sh` and `wire/haken.py` for short), when it is a generated file
the tree ignores on purpose (`git check-ignore`), or when its paragraph carries
a removal marker — "removed 2026-08-11", "retired", "never committed", "git
history", `git log --diff-filter=D`. Anything else is reported by file and
line.

WHAT IT CANNOT SEE, stated because a gate's blind spot is the useful half. It
reads only BACKTICKED tokens outside fenced code blocks that end in one of the
tree's own file types, so a path in prose without backticks, or in a fenced
command, is not checked. A marker anywhere in a paragraph exempts every path
in that paragraph, and a markdown table is one paragraph. It checks that a
path resolves, never that what is said about it is true.

`tests/test_doc_paths.py` runs it, because a check nobody runs is not a proof
and this repository has learned that three times.

Usage
-----
    python3 scripts/check_doc_paths.py            # THE GATE, over the maintained docs
    python3 scripts/check_doc_paths.py FILE...    # the same rules over these files
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

#: The MAINTAINED documents: the ones a reader is told to read. Not
#: `docs/superpowers/` — a design spec is a dated snapshot and names the tree
#: as it was the day it was written, which README.md § Repository conventions
#: says is what a snapshot is for.
SOURCES = ("CLAUDE.md", "README.md", "INSTALL.md", "TODO.md", "docs/*.md")

#: A token is checked only if it ends in one of the tree's own file types.
#: This is what keeps `HakenMidi.h` (vendor, gitignored under `ref/`),
#: `cmdline.txt` and `config.txt` (the Pi's boot files), `*.conf` (written to
#: /etc) and bare directory names out of the question.
FILE_TYPES = ("py", "qml", "md", "sh", "yaml", "toml", "mako", "json", "html")
TOKEN = re.compile(r"^(?:[\w.\-]+/)*[\w.\-]+\.(?:" + "|".join(FILE_TYPES) + r")$")
BACKTICKED = re.compile(r"`([^`\n]+)`")

#: What a paragraph must say for a missing path to pass — the tree's own
#: vocabulary for a file that went, read off CLAUDE.md § Conventions and the
#: removal notes already in the docs.
MARKER = re.compile(
    r"\b(?:removed|deleted|archived|retired)\b"
    r"|\bnever (?:existed|committed|been committed)\b"
    r"|\bnot been committed\b"
    r"|diff-filter=D"
    r"|\bgit history\b"
    r"|\bgit show [0-9a-f]{7,}\^?:",
    re.IGNORECASE,
)

#: Paths that belong to ANOTHER project and are named as such — the one
#: exception list, kept short on purpose. `doc/core.md` is pachde-CHEM's.
ELSEWHERE = frozenset({"doc/core.md"})


def _sources(names: list[str]) -> list[Path]:
    if names:
        return [Path(n) for n in names]
    found: list[Path] = []
    for pattern in SOURCES:
        found.extend(sorted(REPO.glob(pattern)))
    return found


def _tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True,
                         text=True, check=True).stdout
    return out.split("\n")


def _ignored(token: str) -> bool:
    """A generated file the tree ignores on purpose counts as resolvable."""
    done = subprocess.run(["git", "check-ignore", "-q", token], cwd=REPO,
                          capture_output=True, check=False)
    return done.returncode == 0


def _paragraphs(text: str):
    """(first_line_number, paragraph_text) for each run of non-blank lines,
    with fenced code blocks left out — a fence holds sample output."""
    start, held, fenced = None, [], False
    for number, line in enumerate(text.split("\n"), start=1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        if line.strip():
            if start is None:
                start = number
            held.append((number, line))
        elif held:
            yield start, held
            start, held = None, []
    if held:
        yield start, held


def check(files: list[Path]) -> tuple[list[str], int, int]:
    """(problems, references_checked, references_under_a_marker)."""
    tracked = _tracked()
    problems, checked, excused = [], 0, 0
    for path in files:
        text = path.read_text()
        for _start, lines in _paragraphs(text):
            marked = any(MARKER.search(line) for _n, line in lines)
            for number, line in lines:
                for token in BACKTICKED.findall(line):
                    token = token.strip()
                    if not TOKEN.match(token) or token in ELSEWHERE:
                        continue
                    checked += 1
                    if (REPO / token).exists():
                        continue
                    if any(t == token or t.endswith("/" + token) for t in tracked):
                        continue
                    if _ignored(token):
                        continue
                    if marked:
                        excused += 1
                        continue
                    problems.append(f"{path.relative_to(REPO) if path.is_absolute() and path.is_relative_to(REPO) else path}:{number}: `{token}`")
    return problems, checked, excused


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="*",
                    help="documents to check instead of the maintained set")
    args = ap.parse_args()
    files = _sources(args.files)
    problems, checked, excused = check(files)
    for problem in problems:
        print(f"  {problem}", file=sys.stderr)
    if problems:
        print(f"\nFAIL — {len(problems)} of {checked} path references in "
              f"{len(files)} files lead nowhere and say nothing about it.",
              file=sys.stderr)
        return 1
    print(f"OK — all {checked} path references in {len(files)} files resolve "
          f"({excused} under a removal marker).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
