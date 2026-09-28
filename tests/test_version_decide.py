################################################################################
# test_version_decide.py — which bump a commit earns, decided from the commit.
#
# The post-commit hook tags every commit to `main`, and since the owner asked
# for *"minor and point releases automatically, using standard semver rules to
# decide which"* the LEVEL comes out of `version.py`'s `decide`.
#
# ─── WHY THIS FILE IS WORTH ITS LINES ────────────────────────────────────────
#
# The function runs inside a git hook, on every commit, where a wrong answer is
# invisible: nobody reads a version number to check it, they read it to find
# out something else. A heuristic nobody tests is a heuristic that drifts to
# always-patch the first time a path is renamed, and always-patch is exactly
# the state the owner asked to be fixed.
#
# It is a HEURISTIC and not a rule, which is the reason for the last two tests:
# the trailer has to beat it, and MAJOR has to be unreachable without one.
################################################################################

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _version_module():
    """`scripts/` is not a package, so it is loaded by path."""
    spec = importlib.util.spec_from_file_location(
        "_version_tool", ROOT / "scripts" / "version.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def tool():
    return _version_module()


# ── The trailer, which beats everything ─────────────────────────────────────

@pytest.mark.parametrize("part", ["major", "minor", "patch", "skip"])
def test_the_trailer_wins_over_anything_the_diff_says(tool, part):
    """`Version: x` is the correction for every case the heuristic reads
    wrongly, so it is consulted FIRST rather than as a tie-break. The diff here
    would otherwise say `minor` on its own."""
    changes = [("A", "osmose/qt/qml/Osmose/Brand.qml")]
    assert tool.decide(changes, f"Did a thing\n\nVersion: {part}\n") == part


def test_the_trailer_is_case_insensitive_and_the_LAST_one_wins(tool):
    """A commit message that quotes an earlier one — which happens here, the
    messages are prose — must not be steered by the quotation."""
    message = "Reverts a commit whose message said\n  Version: major\n\nVersion: Patch\n"
    assert tool.decide([], message) == "patch"


def test_MAJOR_IS_NEVER_INFERRED(tool):
    """It means the instrument has to be reconfigured or a stored thing
    rebuilt. NOTHING in a diff can be trusted to say that, so the only route to
    it is a person typing the trailer.

    The inputs below are the most drastic a commit here can be: a new
    migration, a new module, a new page and a new QML file all at once.
    """
    everything = [
        ("A", "osmose/store/migrations/versions/0009_rebuild.py"),
        ("A", "osmose/core/upheaval.py"),
        ("A", "osmose/qt/qml/Osmose/Upheaval.qml"),
        ("M", "osmose/params/osmose.yaml"),
    ]
    assert tool.decide(everything, "Everything changed",
                       params_diff="+  - id: upheaval\n") != "major"


# ── MINOR: something a player could notice ARRIVED ──────────────────────────

@pytest.mark.parametrize("path", [
    "osmose/qt/qml/Osmose/NewControl.qml",
    "osmose/store/migrations/versions/0008_thing.py",
    "osmose/core/looper.py",
    "osmose/control/protocol.py",
])
def test_an_ADDED_capability_is_minor(tool, path):
    assert tool.decide([("A", path)], "a commit") == "minor"


def test_a_new_id_in_the_PARAMETER_TABLES_is_minor(tool):
    """A new page, control or option is a CONTENT change to a YAML file rather
    than a new file, so it is the one place the diff's text is read."""
    assert tool.decide([("M", "osmose/params/osmose.yaml")], "a commit",
                       params_diff="   - id: fx\n+  - id: chorus\n") == "minor"


# ── PATCH: the default, and the cases that must NOT reach minor ─────────────

@pytest.mark.parametrize("changes, why", [
    ([("M", "osmose/qt/qml/Osmose/NewControl.qml")],
     "EDITING a control is how every fix to one is made"),
    ([("A", "tests/test_thing.py")],
     "a test is not something a player can notice"),
    ([("A", "scripts/probe_thing.py")],
     "nor is a tool"),
    ([("A", "osmose/control/__init__.py")],
     "an empty package marker is not a capability"),
    ([("M", "docs/UI_DESIGN.md"), ("M", "CLAUDE.md")],
     "documents do not move the instrument"),
    ([("D", "osmose/core/gone.py")],
     "a DELETION is not an addition, and the status is what says so"),
    ([], "an empty commit"),
])
def test_these_are_patches(tool, changes, why):
    assert tool.decide(changes, "a commit") == "patch", why


def test_a_params_file_touched_WITHOUT_a_new_id_is_a_patch(tool):
    """Retuning a control's range is the commonest edit that file gets."""
    assert tool.decide([("M", "osmose/params/osmose.yaml")], "a commit",
                       params_diff="-  max: 100\n+  max: 127\n") == "patch"


def test_the_params_diff_is_only_consulted_for_params_files(tool):
    """Otherwise any diff that happens to contain `+  - id:` — a doc showing an
    example, a test fixture — would file as minor."""
    assert tool.decide([("M", "docs/UI_DESIGN.md")], "a commit",
                       params_diff="+  - id: example\n") == "patch"


# ── The join to git, which is the part a pure test cannot reach ────────────

def test_a_MERGE_is_judged_against_its_FIRST_parent(tool):
    """`git show --name-status` on a merge prints NOTHING, so a commit_changes
    built on it would file every merge as a patch — and a merge is exactly
    where a new capability arrives on this branch, because feature work happens
    in worktrees.

    This asserts the implementation asks for the first parent explicitly.
    """
    source = (ROOT / "scripts" / "version.py").read_text()
    assert "^1" in source, (
        "commit_changes no longer diffs against the first parent; a merge "
        "would report no changes at all")


def test_decide_is_pure(tool):
    """Every input is passed in — no git, no filesystem. That is what lets the
    twelve cases above exist at all, and it is worth pinning: the obvious
    'improvement' is to have `decide` look something up for itself."""
    import inspect
    names = list(inspect.signature(tool.decide).parameters)
    assert names == ["changes", "message", "params_diff"], names
