################################################################################
# conftest.py — the v2 suite.
#
# ─── THE ONE QApplication, CREATED BEFORE ANY TEST MODULE IS IMPORTED ────────
#
# Qt allows exactly one application object per process and it CANNOT BE
# UPGRADED. Several tests only need a `QCoreApplication` and used to create one
# themselves; whichever ran first won, so a later test that needed a real window
# inherited a non-GUI application and Qt ABORTED the interpreter — not an
# exception, a SIGABRT, mid-suite, with the failure pointing at the innocent
# test rather than at the one that made the wrong object.
#
# THIS FILE USED TO SAY "NO QT HERE, AND THAT IS THE POINT", and that it was
# self-sufficient because nothing under `osmose/` imports Qt. Half of that is
# true and still is: `test_layering.py` keeps the CORE clean. The other half
# was wrong, and B7 is what proved it — the surface tests were inheriting their
# application from `tests/conftest.py`, v1's file, which created one at import
# time for exactly the reason above. Deleting v1 took it away and 76 tests
# failed with `no item named 'surface' in the tree`: the QML had loaded against
# nothing.
#
# The general shape is the one this project keeps meeting. **A file that
# declares itself independent is not independent; the import that would have
# failed is the proof, and it only runs once the other thing is gone.**
################################################################################

import os
import subprocess

# The suite must never need a display. Set before Qt is imported — it is read
# once, when the platform plugin is chosen.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _workers() -> int:
    """How many xdist workers, leaving the EFFICIENCY cores free.

    `-n auto` takes every logical core, and on an Apple Silicon machine four of
    those are efficiency cores — so a full-tilt suite pins the whole package,
    starves anything else running beside it, and (measured this session, with
    several agents each running their own suite) turns a 29 s run into 3:10.
    The performance cores are what this suite is fast on; the efficiency ones
    are what everything ELSE needs to stay responsive.

    **IT ASKS FOR THE PERFORMANCE CORES RATHER THAN SUBTRACTING FOUR**, and
    that distinction is the whole reason this is a function. The owner's rule
    was "ncpus - 4", which is exactly right HERE — 12 logical, 8 performance,
    4 efficiency. It is wrong on the Pi, which has four cores and no
    efficiency/performance split at all: `4 - 4` is zero workers, and a hard
    -4 would have turned the appliance's own test run into an error the first
    time anybody tried it. A rule that encodes the INTENT survives the machine
    changing; a rule that encodes one machine's arithmetic does not.

    `PYTEST_XDIST_AUTO_NUM_WORKERS` is xdist's own documented override for what
    `auto` resolves to, so `-n auto` stays in `addopts` and nothing here has to
    interpose on plugin ordering. An explicit `-n` on the command line still
    wins over both.
    """
    if os.uname().sysname == "Darwin":
        try:
            out = subprocess.run(
                ["sysctl", "-n", "hw.perflevel0.logicalcpu"],
                capture_output=True, text=True, timeout=5, check=False)
            performance = int(out.stdout.strip())
            if performance >= 2:
                return performance
        except (ValueError, OSError, subprocess.SubprocessError):
            pass  # Intel Mac, or sysctl unavailable — fall through to the count.
    # Everywhere else, including the Pi: no split to respect, so leave one core
    # for the rest of the machine and never go below two.
    return max(2, (os.cpu_count() or 4) - 1)


os.environ.setdefault("PYTEST_XDIST_AUTO_NUM_WORKERS", str(_workers()))

# E402 FROM HERE DOWN, AND THE MECHANISM IS WORTH KNOWING: E402 permits a bare
# CALL before an import — which is why `os.environ.setdefault` above never
# needed a suppression — and refuses a `def`. Adding `_workers()` is what put
# these below "code", not any change to the imports themselves. The arrangement
# is deliberate either way: the environment must be set before Qt is imported.
import pytest  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

# BEFORE THE APPLICATION, and that is the whole reason it is on this line.
# `osmose/qt/graphics.py` sets the process-wide `QSurfaceFormat` at import, and
# a format set after the graphics context exists is accepted and ignored — the
# same shape as registering a QML type after the first QQmlEngine. It changes
# nothing under `offscreen`, which is what this suite runs on and which has no
# graphics context at all; it is here so that a run with `QT_QPA_PLATFORM=xcb`
# gets the OpenGL ES that Qt Quick 3D needs before it will instance anything.
from osmose.qt import graphics as _graphics  # noqa: E402,F401

# A QGuiApplication IS a QCoreApplication, so a test that only wanted the
# lesser one still gets what it asked for.
_app = QGuiApplication.instance() or QGuiApplication([])

# THE DERIVED HEADER TABLES, ASKED FOR ONCE. `osmose.wire.haken`, which the
# engine import below reaches, calls `haken_header.require()` and exits 3
# without them — under pytest that would be one collection error per test
# file, a hundred copies of the same instructions. Ask first, stop once, and
# say what INSTALL.md § The header says.
from osmose.wire import haken_header as _haken_header  # noqa: E402

try:
    _haken_header.load()
except _haken_header.HeaderMissing as _missing:
    pytest.exit(str(_missing), returncode=3)

# AFTER the application, and E402 is right to notice: the arrangement is
# deliberate, so the suppression states it rather than the imports moving.
from osmose.core import engine as _engine  # noqa: E402
from osmose.params import loader as _loader  # noqa: E402
from osmose.store import presets as _presets  # noqa: E402

# ── One logger tree ───────────────────────────────────────────────────────────
# There used to be a de-duplication here, because `osmose_ui/log.py` and
# `osmose/log.py` both named their logger tree "osmose" and each kept a
# module-global `_handler` to make setup() idempotent — a mechanism that cannot
# see the other copy, so importing both put TWO handlers on
# `logging.getLogger("osmose")` and wrote every record twice.
#
# `osmose/log.py` inspects the tree instead of trusting its global, which was
# correct in either import order and is now simply correct: there is no other
# copy. `tests/test_log.py` is what keeps it that way, and it is worth keeping
# — the same fault returns the moment anything else configures this tree.


# ── The real database is off limits ───────────────────────────────────────────
# CARRIED FROM v1 DELIBERATELY, AND NOT NEGOTIABLE. A verification snippet once
# constructed a Scanner without a save_path. That falls back to DB_PATH, and
# two fake presets were written over a real 543-row scan — half an hour of
# audible scanning, destroyed by a test. Nothing in this suite has any business
# touching the file the user's machine keeps its data in.

@pytest.fixture(autouse=True)
def _never_touch_the_real_database(monkeypatch, tmp_path):
    """Redirect the default database for every test.

    One patch is enough only because `default_url()` reads `DB_PATH` from the
    module at call time. A `from .presets import DB_PATH` would bind the
    original value at import and slip straight past this.

    OSMOSE_DB_URL is cleared as well: it takes precedence over the path, so an
    inherited one would send every test at whatever the developer has
    configured — which on this machine is the real database.

    OSMOSE_DATA_DIR joins it for v2. It is the new middle step in the search
    order — see osmose/store/presets.py — so an inherited one would defeat the
    DB_PATH patch in exactly the same way, and it would do so SILENTLY, since
    a redirected store still works perfectly. It just works on the wrong file.
    """
    monkeypatch.delenv("OSMOSE_DB_URL", raising=False)
    monkeypatch.delenv("OSMOSE_DATA_DIR", raising=False)
    monkeypatch.setattr(_presets, "DB_PATH", tmp_path / "test-only.db")


# ── ...and neither is the real scan lock ──────────────────────────────────────

@pytest.fixture(autouse=True)
def _never_touch_the_real_scan_lock(monkeypatch, tmp_path):
    """Redirect the cross-process scan lock for every test.

    It lives at `~/.osmose-scan.lock` and its ABSENCE is what lets the idle poll
    run, so a test that left one behind would silently disable the background
    re-read on the developer's own machine for every future session — the exact
    failure `_pump_scan` unlinks it to avoid, arriving by the back door.
    """
    monkeypatch.setattr(_engine, "SCAN_LOCK", tmp_path / "scan.lock")


@pytest.fixture(scope="session")
def param_map():
    """The parameter map. Loaded once — it is a YAML parse, and every test that
    builds an engine needs it."""
    return _loader.load()
