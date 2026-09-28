################################################################################
# version.py — what build is this, and where did it come from.
#
# THE SOURCE OF TRUTH IS GIT TAGS. Nothing is kept in a file that somebody has
# to remember to edit, because that file is always out of date exactly when it
# matters: the interesting question is never "what does VERSION say", it is
# "which of the fifteen things I deployed this afternoon is actually on the
# instrument right now".
#
# So the version is `git describe`:
#
#     v1.2.0                 exactly a tagged release
#     v1.2.0+7.g1a2b3c4      seven commits past it
#     v1.2.0+7.g1a2b3c4.dirty  ...with uncommitted changes
#     v1.2.0+dirty           uncommitted changes on the release itself
#
# EVERYTHING AFTER THE `+` IS PEP 440's LOCAL SEGMENT, and "dirty" has to
# live there too: `3.0.4.dirty` — which is what a dirty tree ON a tag
# rendered until 2026-09-28 — is not a version at all, and setuptools
# refuses it, so neither a wheel nor `pip install -e .` could be built from
# a tree with local changes. Found by tests/test_packaging.py the first time
# it ran on a dirty tree; the hook tags every commit, so the tree is
# usually clean and the case had never come up.
#
# THE PI HAS NO .git. scripts/deploy.sh excludes it, deliberately — the
# appliance should not carry the history of how it got here. So deploy STAMPS
# the answer into `_version.txt` alongside this file, and that stamp is what the
# Pi reports. A stamped tree is a deployed tree, which is the honest reading:
# what is running there came from a machine that did know.
#
# Order matters. The stamp is checked FIRST, because on a developer's machine
# both exist and the stamp is the older answer — but a stamped tree that also
# has git is a checkout somebody rsynced into, and then the stamp is wrong.
# Hence: git wins when it is available, stamp otherwise.
################################################################################

import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAMP = HERE / "_version.txt"
ROOT = HERE.parent

#: What a repository with no tags at all reports.
UNTAGGED = "0.0.0"


def _from_git() -> str | None:
    """`git describe`, rendered as semver + build metadata, or None."""
    if not (ROOT / ".git").exists():
        return None
    try:
        described = subprocess.run(
            ["git", "describe", "--tags", "--always", "--dirty=.dirty",
             # A DOT IS REQUIRED, and that is not fussiness. `v[0-9]*` alone
             # matches `v1-final` — the tag marking the commit before v1 was
             # deleted — so the moment it existed every build reported
             # `1-final+4.g427495f`. A version scheme should only be moved by
             # tags that ARE versions.
             "--match", "v[0-9]*.[0-9]*"],
            cwd=ROOT, capture_output=True, text=True, timeout=5,
            check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if described.returncode != 0:
        return None
    raw = described.stdout.strip()
    if not raw:
        return None

    # git describe gives `v1.2.0-7-g1a2b3c4`; semver wants the distance and the
    # hash as BUILD METADATA, after a `+`, so that 1.2.0+7... still compares
    # equal to 1.2.0 under the spec and sorts sanely everywhere else.
    dirty = raw.endswith(".dirty")
    if dirty:
        raw = raw[: -len(".dirty")]
    parts = raw.lstrip("v").rsplit("-", 2)
    if len(parts) == 3 and parts[2].startswith("g"):
        version = f"{parts[0]}+{parts[1]}.{parts[2]}"
    elif raw and not raw.startswith("v") and "." not in raw:
        # `--always` fell back to a bare hash: no tags exist yet.
        version = f"{UNTAGGED}+g{raw}"
    else:
        version = raw.lstrip("v")
    if not dirty:
        return version
    return f"{version}.dirty" if "+" in version else f"{version}+dirty"


def _from_stamp() -> str | None:
    try:
        text = STAMP.read_text().strip()
    except OSError:
        return None
    return text or None


def version() -> str:
    """The running build, best answer available."""
    return _from_git() or _from_stamp() or UNTAGGED


def semver() -> str:
    """Just MAJOR.MINOR.PATCH, with any build metadata dropped."""
    return version().split("+")[0].split(".dirty")[0]


def stamp(value: str | None = None) -> str:
    """Write the version where a tree without git can still read it.

    Called by deploy.sh immediately before the rsync, so the file it writes is
    part of the payload.
    """
    value = value or version()
    STAMP.write_text(value + "\n")
    return value


__version__ = version()


def short() -> str:
    """A version for a LABEL rather than a log.

    `1.0.0+1.ge82c427.dirty` is the honest full answer and far too long for a
    10px line on a control. This keeps the release and the distance — which is
    what anyone reading it off the panel actually wants ("am I on the build I
    just deployed") — and drops the hash.
    """
    full = version()
    base, _, meta = full.partition("+")
    dirty = meta.endswith("dirty")
    if dirty:
        meta = meta.removesuffix("dirty").rstrip(".")
    if not meta:
        return base + ("*" if dirty else "")
    distance = meta.split(".")[0]
    return f"{base}+{distance}" + ("*" if dirty else "")
