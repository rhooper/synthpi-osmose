################################################################################
# test_lint.py — the thing that makes `[tool.ruff]` more than a text file.
#
# A CHECK NAMED IN A DOCUMENT AND RUN BY NOTHING IS A CHECK THAT DOES NOT
# EXIST. `gen_hues.py --check` proved that the expensive way: its own docstring
# said "tests/test_design.py runs it" for months after that file had been
# deleted with v1's suite, so every colour table in `Theme.qml` was unpoliced
# and nothing anywhere said so. `test_press.py` did it a second time, named as
# the gate by five files while not existing. This file is here so `ruff` does
# not become the third.
#
# IT SKIPS RATHER THAN FAILS WHEN RUFF IS ABSENT, deliberately. `ruff` is in
# the `dev` extra and not in `requirements.txt` — the Pi installs the second
# and has no business carrying a linter — so a tree that can run the surface
# may legitimately have no ruff in it. A hard failure there would say "your
# code is wrong" about a missing tool, which is the same confusion as a grep
# that cannot tell `no matches` from `I declined to look`.
#
# WHAT IT DOES NOT DO IS PIN A VERSION. The `dev` extra asks for `>=0.16,<0.17`
# because ruff's DEFAULT rule set is the base of this project's selection and
# that default moves between releases — measured, 0.16.1 enables 413 rules
# where the documentation still describes four prefixes. If somebody installs
# 0.17 and this test starts failing, the findings are the answer: read them,
# and either fix them or say in `pyproject.toml` why not. That is the gate
# working, not the gate being wrong.
#
# ── WHAT EACH OF THE THREE ACTUALLY GATES ON, MEASURED 2026-08-03 ────────────
#
# `CLAUDE.md` said for a day that "all three lint tests were run with
# `[tool.ruff]` deleted from `pyproject.toml` and all three fail". **Two
# thirds of that was wrong**, and the audit that re-ran it said so:
#
#   - the RUF100 test counted substrings and read no configuration at all, so
#     it could not fail from that edit under ANY circumstances;
#   - the provocation was performed in a WORKTREE, where ruff walked upwards
#     past the section-less file and resolved the MAIN TREE's config two
#     directories up — so the E402 assertion held while the tree under test
#     was configuring nothing.
#
# Both are repaired here, and each test now has its own recorded mutation with
# the numbers it produced. The general rule this file exists to serve: **an
# assertion nobody has watched fail is an assertion about nothing**, and for a
# check that reads its own configuration the way to watch it fail is to take
# the configuration away — in the directory the test will actually run in.
################################################################################

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

#: This tree's own configuration file, named ABSOLUTELY and on purpose. Ruff
#: discovers a config by walking UPWARDS, and a git worktree sits two levels
#: under the repository that owns it — so "the pyproject.toml above me" and
#: "this tree's pyproject.toml" are different files whenever the work is being
#: done where this project does its work.
CONFIG = ROOT / "pyproject.toml"

#: What the config was reasoned against. Everything under the package, the
#: scripts and the suite itself — a linter aimed only at the shipped code
#: would have missed 44 of the 45 stale suppressions this config found.
TARGETS = ("osmose", "scripts", "tests")


def ruff() -> str:
    """Where ruff is, or a skip.

    BESIDE `sys.executable` FIRST, AND THAT IS THE HALF THAT MATTERS. `pip
    install ruff` into the project venv puts the binary in that venv's `bin/`,
    and a suite run as `/path/to/.venv/bin/python -m pytest` — which is how
    every measurement in this repository is taken — does NOT have that `bin/`
    on PATH. `shutil.which` alone therefore answers None with ruff sitting
    two directories away, and the whole file skips while looking like it ran.
    A gate that silently opts out is the failure this file was written to
    prevent, so it checks the interpreter's own environment before the
    ambient one.
    """
    beside = Path(sys.executable).parent / ("ruff.exe" if
                                            sys.platform == "win32" else "ruff")
    if beside.exists():
        return str(beside)
    found = shutil.which("ruff")
    if found is None:
        pytest.skip("ruff is not installed — `pip install -e '.[dev]'`")
    return found


def resolved_settings() -> str:
    """`--show-settings`, PROVED to have come from this tree's own file.

    Deliberately WITHOUT `--config`: the question these two callers ask is
    *which configuration does ruff find here*, and handing it the answer makes
    the question unaskable. Pinning belongs on the lint RUN, where the
    question is a different one — see `test_the_tree_lints_clean`.

    MEASURED 2026-08-03, in a worktree at `.claude/worktrees/agent-…`, with
    the `[tool.ruff]` blocks deleted from that worktree's `pyproject.toml`:

        Settings path: "/Users/…/synthpi-osmose/pyproject.toml"

    — the MAIN tree's, two directories up, E402 duly enabled, every assertion
    below holding while the tree under test configured nothing. That is the
    walk-upward case the docstrings here have always named and the one case
    they could not see. `--show-settings` prints the file it resolved on its
    second line; asking it is the whole fix.

    AND THE ASSERTION HOLDS WHERE THERE IS NOTHING ABOVE TO INHERIT FROM,
    which is the case a worktree measurement cannot speak for. Ruff's
    discovery skips a `pyproject.toml` that carries no `[tool.ruff]` section
    rather than stopping at it — that is *why* it walked past — so a
    standalone checkout with the section deleted finds no configuration at
    all. MEASURED, a bare tree under `/tmp`: `--show-settings` prints
    `Resolved settings for:` and **no `Settings path:` line whatsoever**. So
    the same assertion fails there too, and the message says both.
    """
    done = subprocess.run([ruff(), "check", "--show-settings",
                           "osmose/log.py"],
                          cwd=ROOT, capture_output=True, text=True,
                          check=False)
    assert done.returncode == 0, done.stderr
    assert f'Settings path: "{CONFIG}"' in done.stdout, (
        f"ruff did not resolve THIS tree's configuration. It walks UPWARDS, "
        f"skipping any pyproject.toml with no [tool.ruff] section — so a "
        f"tree whose section has been dropped either inherits the rules of "
        f"whatever contains it (a worktree finds the main repository's) or "
        f"finds nothing at all and lints against ruff's bare default. Every "
        f"assertion here then describes somebody else's rule set, or none. "
        f"Expected {CONFIG}.\n"
        # The parentheses are load-bearing: `a + b or c` binds as `(a + b) or
        # c`, and `a` is never empty, so the fallback would never be reached.
        + ("\n".join(line for line in done.stdout.splitlines()
                     if "Settings path" in line)
           or "  ...and ruff printed NO `Settings path:` line at all, which "
              "is what it says when it found no configuration anywhere."))
    return done.stdout


def enabled_rules(settings: str) -> set[str]:
    """The codes in `linter.rules.enabled`, and ONLY those.

    `--show-settings` prints rule names in the shape `long-name (CODE)` in
    three separate places, and two of them mean something other than *this
    rule is on*: `linter.rules.should_fix`, and — the one that bites — every
    `linter.per_file_ignores` entry, which lists the rules a file is EXEMPT
    from in the identical format.

    MEASURED 2026-08-03. With `E4`/`E7`/`E9` taken out of `extend-select` and
    `osmose/log.py` given a per-file exemption for E402 instead, the string
    `module-import-not-at-top-of-file (E402)` still occurs once in the output
    — at line 894, inside `per_file_ignores` — and the substring assertion
    this function replaces PASSED. It was satisfied by the rule being
    switched OFF for a file, which is the exact inverse of what it claims.
    Slicing the enabled block is what makes the claim true.

    (`should_fix` cannot produce the same false positive today: it is 423
    rules against `enabled`'s 423, identical, and `fixable`/`unfixable` can
    only ever narrow it. It is excluded anyway, because a block that answers a
    different question is not evidence for this one whichever way it happens
    to be populated.)
    """
    lines = settings.splitlines()
    start = lines.index("linter.rules.enabled = [")
    end = lines.index("]", start)
    return {line.rsplit("(", 1)[1].rstrip("),")
            for line in lines[start + 1:end] if "(" in line}


def test_the_tree_lints_clean():
    """`ruff check`, over exactly what the configuration was written for.

    A finding here is not automatically a fault in the code. It may be a rule
    nobody has decided about yet — in which case the decision belongs in
    `pyproject.toml` with the reason beside it, in the voice of the rest of
    that file, and not in a blanket `--ignore` on somebody's shell history.

    `--config` PINS THE RULE SET TO THIS TREE'S FILE, and that is the whole
    difference between a lint run and a lint run that means something here.
    Unpinned, a worktree whose `[tool.ruff]` had been dropped would be linted
    against the parent repository's rules — measured, and the failure it
    produced was an accident worth reading: 52 findings, all `BLE001`/`S110`,
    because the inherited `per-file-ignores` are relative to the PARENT's
    project root and matched none of the worktree's files. It went red for a
    reason that has nothing to do with the section being missing, and in a
    checkout with no repository above it the same edit would have produced a
    different number again.

    MEASURED 2026-08-03, `[tool.ruff]` deleted from this worktree's
    `pyproject.toml`, everything else untouched:

        unpinned   Found 52 errors.     inherited config, wrong project root
        --config   Found 232 errors.    ruff's bare default, 114 stale noqa

    Pinned it fails for the stated reason — E402 is not in ruff's default, so
    every suppression naming it becomes a `RUF100 unused-noqa` — and it fails
    the same way wherever the tree is checked out.

    Note what `--config` is NOT: `--isolated`. That would discard the
    configuration entirely and lint against ruff's own 413-rule default, which
    is the BASE of this project's selection and not the selection. It is the
    right flag for asking *what would a tree configure on its own?* and the
    wrong one for asking *is this tree clean?*
    """
    done = subprocess.run([ruff(), "check", "--config", str(CONFIG), *TARGETS],
                          cwd=ROOT, capture_output=True, text=True,
                          check=False)
    assert done.returncode == 0, (
        "ruff has something to say:\n" + done.stdout + done.stderr)


def test_the_configuration_is_the_one_being_read():
    """Non-vacuity, and it has two specific failures in mind.

    `ruff` walks upwards for a `pyproject.toml` and silently uses whatever it
    finds, so a run from the wrong directory — or a tree where the
    `[tool.ruff]` section has been dropped — checks a DIFFERENT rule set and
    reports clean for the wrong reason. E402 is the tell: it is not in ruff's
    default, this project enables it, and 145 `# noqa` comments in the tree
    depend on that. If it is off, every one of them is dead and the suite
    above is passing against a linter nobody configured.

    `resolved_settings()` answers the first failure — *whose* file — and
    `enabled_rules()` the second — *enabled*, rather than merely mentioned
    somewhere in the settings dump. Both are recorded measurements rather than
    precautions; the docstrings on the two helpers have the numbers.

    MEASURED 2026-08-03, `[tool.ruff]` deleted from this worktree's
    `pyproject.toml`:

        AssertionError: ruff resolved a pyproject.toml that is not this
        tree's. … Settings path: "/Users/…/synthpi-osmose/pyproject.toml"
    """
    settings = resolved_settings()
    assert "E402" in enabled_rules(settings), (
        "E402 is not enabled, so the tree's E402 suppressions suppress "
        "nothing and `ruff check` passing says less than it looks like. "
        "Is pyproject.toml's [tool.ruff.lint] section still there, and does "
        "extend-select still carry the E4 prefix?")


def test_there_are_suppressions_for_RUF100_to_police():
    """Non-vacuity for the check above, in BOTH of its halves.

    `test_the_tree_lints_clean` covers RUF100 along with everything else — so
    on its own it would keep passing if every `# noqa` in the tree were
    deleted, which is precisely the state this configuration exists to
    prevent. A hundred and forty-five of them are suppressions on deliberately
    late imports and on reasoned-about bare excepts, and losing them silently
    is one `ruff check --select RUF100 --fix` away.

    THE TRAP THAT COMMAND HIDES, since it is the obvious thing to type:
    `--select RUF100` reports 159 unused suppressions in this tree and every
    one is a lie. RUF100 judges a `# noqa` against the CURRENTLY ENABLED
    rules, so narrowing the selection to look at one rule turns every
    suppression for every OTHER rule into an unused one — and `--fix` on that
    answer removes them. RUF100 is only ever asked as part of the whole
    configuration.

    IT USED TO BE THE COUNT ALONE, WHICH IS HALF A CLAIM. Counting substrings
    reads no ruff configuration at all, so the test could report success over
    a tree in which RUF100 was switched off and nothing was policing the
    suppressions it was counting — and it was written up in `CLAUDE.md` as one
    of three tests that fail when `[tool.ruff]` is deleted, which it cannot
    do under any circumstances. Both halves are asserted now:

        the rule is ON      or the 145 suppressions are unpoliced text
        there are >50       or the rule has nothing to police

    NEITHER HALF IS PROVOKED BY DELETING `[tool.ruff]`, and that is a real
    finding rather than a gap. MEASURED 2026-08-03: RUF100 is inside ruff's
    413-rule default, so it survives the section going away — `unused-noqa
    (RUF100)` is in `linter.rules.enabled` with no configuration at all. The
    edit that kills it is the one somebody actually makes: putting RUF100 in
    `[tool.ruff.lint] ignore`, which is the natural response to those 159
    false findings. MEASURED with exactly that edit, the tree still linting
    clean and the other two tests still green:

        1 failed, 2 passed
        AssertionError: RUF100 is not enabled, so the 145 suppressions
        counted below are unpoliced text.

    AND THE COUNT HALF WAS PROVOKED SEPARATELY, because a two-clause assertion
    where only one clause has ever been watched fail is one assertion and a
    hope. The mutation is what `--fix` would do: every `# noqa:` stripped from
    every `.py` under the three targets. Run against a COPY of the tree under
    `/tmp` with this module's `ROOT` and `CONFIG` repointed at it — the repo
    itself was never edited, and the copy carries the real `pyproject.toml` so
    the RUF100 clause above passes and the failure can only be this one:

        only 0 suppressions left in the tree. RUF100 has almost nothing to
        police, which is either a large deliberate cleanup or somebody has
        run `ruff check --select RUF100 --fix`

    (`/tmp` is a symlink to `/private/tmp` on macOS and ruff reports the
    resolved path, so the repointed `CONFIG` has to be the real one or the
    run fails on the wrong assertion — which it did, first time.)
    """
    assert "RUF100" in enabled_rules(resolved_settings()), (
        "RUF100 is not enabled, so the suppressions counted below are "
        "unpoliced text: a `# noqa` naming a rule that has since been "
        "switched off would sit there for ever with nothing reporting it. "
        "Has RUF100 been added to [tool.ruff.lint] ignore? The 159 false "
        "findings from `--select RUF100` are not a reason to — see above.")

    written = 0
    for target in TARGETS:
        for path in (ROOT / target).rglob("*.py"):
            written += sum("# noqa:" in line for line in
                           path.read_text().splitlines())
    assert written > 50, (
        f"only {written} suppressions left in the tree. RUF100 has almost "
        "nothing to police, which is either a large deliberate cleanup or "
        "somebody has run `ruff check --select RUF100 --fix` — see above "
        "for why that command is not what it looks like.")
