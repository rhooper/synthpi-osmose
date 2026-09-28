################################################################################
# reload.py — restart the surface when its code changes on disk.
#
# The Pi runs this app as the WHOLE X SESSION, so exiting would drop the panel to
# a blank screen. Instead the process re-executes itself with `os.execv`: same
# pid, same session, new code, and nothing above it needs to know. `session.sh`'s
# restart loop never even notices.
#
# ─── IT HAS NO TIMER OF ITS OWN, AND THAT IS THE POINT ───────────────────────
#
# v1's `Reloader` owns a 1 s QTimer, which is the third in an application §6.4
# permits two of — and that is the whole reason the A8 shell shipped with
# `--reload` accepted and not wired. But the reason for the limit is that five
# independent timers in three files have no stated order within a frame, and a
# poll that runs off the EXISTING 16 ms tick has no such problem: it is a
# counter, it costs one integer comparison on the frames it does not act, and it
# runs in a known position relative to everything else.
#
# ─── AND WHY IT POLLS AT ALL ─────────────────────────────────────────────────
#
# Rather than `QFileSystemWatcher`: the tree is a few hundred files, rsync
# replaces files by RENAME — which watchers routinely miss — and a stat sweep at
# this size is cheap. Measured on the Pi before it was called cheap; see
# `PERIOD_S` below.
#
# ─── THE QUIET PERIOD IS NOT OPTIONAL ────────────────────────────────────────
#
# A deployment is an rsync, which rewrites several hundred files over a second
# or two. Re-exec on the FIRST change and the app comes back up on a half-copied
# tree — a QML file from the new build against a Python module from the old one,
# which fails in whatever way that particular pair happens to fail in. So the
# tree has to be quiet for `SETTLE_S` before anything happens.
################################################################################

import os
import sys
from collections.abc import Iterable
from pathlib import Path

from ..log import logger

log = logger("ui")

#: `.txt` is here for exactly one file: `_version.txt`, which `deploy.sh` stamps
#: because the deployed tree has no `.git` to derive a version from. Without it
#: a release-only deploy — a tag and nothing else — left the surface running the
#: previous build's number and reporting it in the device menu, which is the one
#: place anybody looks to answer "is the new one on there yet".
WATCHED_SUFFIXES = (".py", ".qml", ".yaml", ".js", ".txt")

#: How often to sweep. A whole second between stats, because the sweep is the
#: only part of this that costs anything and nobody is waiting on a faster
#: answer — a deploy takes longer than this to copy.
PERIOD_S = 1.0

#: How long the tree must be QUIET before re-exec. Longer than the gap between
#: two files in one rsync and shorter than anybody's patience.
SETTLE_S = 1.5


def source_files(roots: Iterable[Path]) -> dict[Path, float]:
    """Every watchable file under `roots`, with its mtime."""
    seen: dict[Path, float] = {}
    for root in roots:
        root = Path(root)
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if path.suffix in WATCHED_SUFFIXES and path.is_file():
                try:
                    seen[path] = path.stat().st_mtime
                except OSError:
                    # Vanished mid-rsync. Not an error and not worth a line: the
                    # next sweep sees whatever replaced it, and the difference
                    # is itself what keeps the settle timer running.
                    pass
    return seen


class Reloader:
    """Watches a tree and re-execs once changes stop arriving.

    Plain Python, no QObject and no signal: it is driven by `poll(now)` from the
    shell's tick and it does exactly one thing at the end. A signal would imply
    somebody could usefully act between the decision and the `execv`, and
    nobody can — the process is about to stop existing.
    """

    def __init__(self, roots: Iterable[Path], module: str,
                 period_s: float = PERIOD_S, settle_s: float = SETTLE_S):
        self._roots = [Path(r) for r in roots]
        #: What to re-exec AS. Passed in rather than hard-coded, because the two
        #: entry points differ and a reloader that brought back the other one
        #: would be the single most confusing bug this file could have.
        self._module = module
        self._period_s = period_s
        self._settle_s = settle_s
        self._snapshot = source_files(self._roots)
        self._swept_at: float | None = None
        self._dirty_since: float | None = None

    def poll(self, now: float) -> bool:
        """Called every tick. True if it is about to re-exec (it will not return).

        Cheap on the frames it does nothing: one float comparison. The stat
        sweep happens at most once a second.
        """
        if self._swept_at is not None and now - self._swept_at < self._period_s:
            return False
        self._swept_at = now

        current = source_files(self._roots)
        if current != self._snapshot:
            self._snapshot = current
            self._dirty_since = now          # still arriving; wait
            return False

        if self._dirty_since is None:
            return False
        if now - self._dirty_since < self._settle_s:
            return False

        self._dirty_since = None
        self.exec_replacement()
        return True

    def exec_replacement(self) -> None:
        """Replace this process with a fresh one. Same pid, same session."""
        log.info("source changed — re-execing %s", self._module)
        sys.stdout.flush()
        sys.stderr.flush()
        os.execv(sys.executable,
                 [sys.executable, "-m", self._module, *sys.argv[1:]])
