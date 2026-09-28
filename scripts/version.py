#!/usr/bin/env python3
"""Show or bump the project's semantic version.

    python3 scripts/version.py                 # what is this build?
    python3 scripts/version.py bump patch      # tag the next patch
    python3 scripts/version.py bump minor
    python3 scripts/version.py bump major
    python3 scripts/version.py stamp           # write _version.txt

THE VERSION IS A GIT TAG, and nothing else. There is no VERSION file to edit,
no constant to forget, and therefore no way for the number to disagree with the
history. Bumping means tagging; everything between tags reports itself as
`1.2.0+7.g1a2b3c4`, which says exactly how far past a release it is.

WHAT EACH BUMP MEANS HERE, since "public API" is the wrong frame for an
appliance with one user:

    MAJOR  the instrument has to be reconfigured, or a stored thing has to be
           rebuilt — a database migration that cannot be applied, a change to
           what the Osmose's own menus must be set to.
    MINOR  a new page, a new control, a new capability. Anything a player would
           notice as "it does something it did not do before".
    PATCH  a fix, a refactor, a tuning change. The instrument behaves as it did,
           only correctly.

`bump` refuses on a dirty tree, because a tag that points at a commit which is
not what was tested is worse than no tag at all.

Created 2026-07-29.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from osmose import version as _version  # noqa: E402

# ONE PACKAGE SINCE B7. It was two while both were deployed, and it had to be:
# each `version.py` reads `_version.txt` from beside ITSELF, so stamping only
# v1's left the v2 shell reporting **0.0.0** on the Pi — and the device menu is
# the one place anybody looks to answer "is the new one on there yet", so the
# surface that WAS the new one was the only one unable to say so.
STAMPERS = (_version,)


def git(*args: str, check: bool = True) -> str:
    done = subprocess.run(["git", *args], cwd=ROOT,
                          capture_output=True, text=True, check=False)
    if check and done.returncode != 0:
        raise SystemExit(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout.strip()


#: A release tag, with an optional PRE-RELEASE suffix — `v2.0.0a2`, `v1.3.0rc1`.
#:
#: THE SUFFIX IS THE WHOLE OF THE BUG THIS FIXES. It used to be
#: `re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", tag)`, which does not match
#: `v2.0.0a2` at all — so with the tree tagged `v2.0.0a2` the highest tag this
#: could SEE was `v1.2.0`, and `bump minor` produced **v1.3.0 on a commit
#: already past v2.0.0a2**. The version went BACKWARDS, silently, and
#: `git describe` then reported a build number lower than what was already
#: deployed — on a panel whose device menu is the one place anybody looks to
#: answer "is the new one on there yet".
#:
#: `osmose/version.py` had it right the whole time: it describes with
#: `--match "v[0-9]*.[0-9]*"`, which DOES match a pre-release. So the reporting
#: half of this feature and the bumping half disagreed about what counts as a
#: tag, in two files, and nothing compared them.
TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?$")

#: Pre-release ranks. `2.0.0a2` < `2.0.0b1` < `2.0.0rc1` < `2.0.0`, which is
#: semver's own rule: a pre-release sorts BELOW the release it precedes. The
#: empty marker is the release itself and has to rank highest, so it is a
#: sentinel rather than a missing key.
STAGES = {"a": 0, "b": 1, "rc": 2}
RELEASED = 3


def tag_order(tag: str) -> tuple | None:
    """A sortable key for a release tag, or None if it is not one.

    `v1-final` is deliberately not one: it marks the commit before v1 was
    deleted and is not a version anybody bumps from.
    """
    m = TAG.fullmatch(tag)
    if m is None:
        return None
    major, minor, patch, stage, number = m.groups()
    return (int(major), int(minor), int(patch),
            RELEASED if stage is None else STAGES[stage],
            int(number) if number else 0)


def latest_tag() -> tuple[str, tuple] | None:
    """The highest existing tag and its sort key. Pre-releases included."""
    best = None
    for tag in git("tag", "--list", "v[0-9]*").splitlines():
        key = tag_order(tag.strip())
        if key is not None and (best is None or key > best[1]):
            best = (tag.strip(), key)
    return best


# ── Deciding a bump from the commit itself ───────────────────────────────────
#
# THE OWNER ASKED FOR "standard semver rules", AND SEMVER'S OWN RULES DO NOT
# REACH. Semver sorts changes by what they do to a PUBLIC API, and the header
# above already says why that is the wrong frame here: there is no API, there
# is an appliance with one user. So what is mechanised is this file's own
# translation of semver — major/minor/patch as *the instrument*, *a player* and
# *a fix* — and the honest name for the mechanism is a HEURISTIC over the diff,
# not a rule.
#
# Two things follow from calling it that:
#
#   * MAJOR IS NEVER INFERRED. It means the instrument has to be reconfigured
#     or a stored thing rebuilt, and nothing in a diff can be trusted to say
#     so. It takes the trailer.
#   * THE TRAILER ALWAYS WINS. `Version: minor` in the commit message is the
#     correction for every case the heuristic reads wrongly, and it is the
#     first thing consulted rather than a tie-break.
#
# The heuristic errs toward MINOR on purpose. A refactor that splits one module
# into two reads as an addition and files as minor, which is a version number
# spent for nothing; the opposite error files a new page as a patch, and a
# version that under-reports a capability is the one somebody acts on.

#: `Version: major` — case-insensitive, anywhere in the message, last one wins.
#: `skip` is the fourth value and tags nothing at all.
TRAILER = re.compile(r"^\s*Version:\s*(major|minor|patch|skip)\s*$",
                     re.IGNORECASE | re.MULTILINE)

#: An ADDED file at one of these is a capability somebody could notice.
#: Modifications are not: editing a QML file is how every fix to a control is
#: made, and it is the arrival of a new one that is the new thing.
MINOR_IF_ADDED = (
    "osmose/qt/qml/",                       # a new control, page or saver piece
    "osmose/store/migrations/versions/",    # the store learns a new shape
)

#: A new MODULE under `osmose/` — `core/stash.py` was the PARK feature and
#: `control/protocol.py` is the remote-control one. `tests/` and `scripts/` are
#: deliberately outside: a tool is not something a player can notice.
MINOR_NEW_MODULE = "osmose/"

#: A new `- id:` in the parameter tables is a new page, control or option, and
#: it is a CONTENT change rather than a new file — the one place where reading
#: the diff's text earns its keep.
PARAMS = "osmose/params/"
NEW_ID = re.compile(r"^\+\s*- id:", re.MULTILINE)


def commit_changes(rev: str = "HEAD") -> list[tuple[str, str]]:
    """`[(status, path)]` for `rev` against its FIRST parent.

    First parent, so a merge commit is judged on what it brought to this
    branch — `git show --name-status` on a merge prints nothing at all, which
    would silently file every merge as a patch.
    """
    parent = git("rev-parse", "--verify", f"{rev}^1", check=False)
    if not parent:
        # A root commit has no parent. Diff against the empty tree.
        parent = git("hash-object", "-t", "tree", "/dev/null")
    out = git("diff", "--name-status", parent, rev)
    changes = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            changes.append((parts[0][:1], parts[-1]))
    return changes


def decide(changes: list[tuple[str, str]], message: str,
           params_diff: str = "") -> str:
    """`major`, `minor`, `patch` or `skip`. Pure — every input is passed in."""
    found = TRAILER.findall(message or "")
    if found:
        return found[-1].lower()

    for status, path in changes:
        if status != "A":
            continue
        if path.startswith(MINOR_IF_ADDED):
            return "minor"
        if (path.startswith(MINOR_NEW_MODULE) and path.endswith(".py")
                and not path.endswith("__init__.py")):
            return "minor"

    if any(path.startswith(PARAMS) for _status, path in changes) \
            and NEW_ID.search(params_diff):
        return "minor"

    return "patch"


def decide_for_head() -> tuple[str, str]:
    """`(part, why)` for the commit at HEAD."""
    changes = commit_changes()
    message = git("log", "-1", "--format=%B")
    params_diff = ""
    if any(path.startswith(PARAMS) for _status, path in changes):
        parent = git("rev-parse", "--verify", "HEAD^1", check=False) or \
            git("hash-object", "-t", "tree", "/dev/null")
        params_diff = git("diff", parent, "HEAD", "--", PARAMS)
    part = decide(changes, message, params_diff)
    if TRAILER.findall(message or ""):
        return part, "the commit message says so"
    if part == "minor":
        return part, "the commit ADDS something a player could notice"
    return part, "nothing added that a player could notice"


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action")
    bump = sub.add_parser("bump", help="tag the next version")
    bump.add_argument("part", choices=["major", "minor", "patch", "auto"],
                      help="`auto` reads HEAD's own diff and message — see "
                           "`decide`. It is what the post-commit hook passes.")
    bump.add_argument("-m", "--message", default=None,
                      help="annotation for the tag (default: the version)")
    bump.add_argument("--allow-dirty", action="store_true",
                      help="tag HEAD even with an unclean working tree — for "
                           "the post-commit hook, which tags a COMMIT and has "
                           "no opinion about what is left unstaged beside it")
    sub.add_parser("stamp", help="write _version.txt in every package")

    args = parser.parse_args()

    if args.action is None:
        print(_version.version())
        return 0

    if args.action == "stamp":
        # One version, written into each package. `stamp()` derives it from git
        # itself, so they cannot disagree — but they are printed separately so a
        # deploy that silently stopped writing one is visible in the output.
        for module in STAMPERS:
            print(f"{module.__name__}: {module.stamp()}")
        return 0

    # bump
    #
    # THE DIRTY CHECK GUARDS A HAND-CUT RELEASE, and `--allow-dirty` is what a
    # HOOK passes instead. The two are asking different questions: a person
    # typing `bump minor` means "release what I have been testing", and the
    # working tree is the thing they were testing. `post-commit` means "label
    # the commit that was just made", and a tag is a pointer to a COMMIT — a
    # file left unstaged beside it is not in the tag and cannot make it wrong.
    #
    # It is a flag rather than a relaxation because the guarantee really is
    # weaker: nothing tested HEAD either. Whoever passes it is saying so.
    if not args.allow_dirty and git("status", "--porcelain"):
        print("refusing to tag a dirty tree — a tag has to point at something\n"
              "that was actually tested. Commit or stash first.", file=sys.stderr)
        return 1

    # `auto` — the commit decides. Resolved HERE and not inside the arithmetic
    # so that everything below carries on seeing one of the three literals, and
    # so the reason is printed whatever it decided: a version that moved for a
    # reason nobody can see is one nobody trusts.
    part = args.part
    if part == "auto":
        part, why = decide_for_head()
        if part == "skip":
            print(f"no tag: the commit message asked for none ({why})")
            return 0
        print(f"auto: {part} — {why}")
    args.part = part

    found = latest_tag()
    was, key = found if found else ("nothing", (0, 0, 0, RELEASED, 0))
    major, minor, patch, stage, _number = key

    # BUMPING FROM A PRE-RELEASE COUNTS THE BASE VERSION, not the number of
    # alphas. `v2.0.0a2` is a pre-release OF 2.0.0, so a minor bump from it is
    # 2.1.0 and a patch bump is 2.0.0 — the release it was always heading for,
    # which is the one case where a "patch" bump does not move the patch digit.
    if args.part == "major":
        major, minor, patch = major + 1, 0, 0
    elif args.part == "minor":
        minor, patch = minor + 1, 0
    elif stage != RELEASED:
        pass                            # v2.0.0a2 -> v2.0.0
    else:
        patch += 1
    tag = f"v{major}.{minor}.{patch}"

    if tag in git("tag", "--list").splitlines():
        print(f"{tag} already exists", file=sys.stderr)
        return 1

    # A VERSION MAY NEVER GO BACKWARDS, and this is the assertion that would
    # have caught the bug above on the day rather than after a tag was pushed.
    # It is deliberately not a restatement of the arithmetic — it compares the
    # RESULT against every tag that exists, so a fault in the parsing, the
    # ordering or the bump all fail here alike.
    if found is not None and tag_order(tag) <= key:
        print(f"refusing to tag {tag}: it does not sort above {was}, so the "
              f"version would go BACKWARDS. Every build between tags reports "
              f"itself as `<tag>+N`, and the panel's device menu is where "
              f"somebody checks whether the new one is on there.",
              file=sys.stderr)
        return 1

    git("tag", "-a", tag, "-m", args.message or tag)
    print(f"{was.lstrip('v')} -> {tag[1:]}")
    print(f"  {_version.version()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
