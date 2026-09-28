################################################################################
# test_probe.py — the objectName registry, checked BOTH WAYS.
#
# v1 has 31 `findChild`-by-`objectName` call sites with the name spelt out at
# each. Renaming an `objectName` — a thing you do while rearranging QML without
# thinking of it as an API change — breaks whichever of those nobody ran that
# week, and it breaks by returning `None`, so the failure surfaces as
# `AttributeError: 'NoneType'` several frames from the cause.
#
# Making the names a declared set is only half of it. The half that matters is
# that the check runs in BOTH directions:
#
#   * a name in `WELL_KNOWN` that is not in the live tree — the item was
#     renamed, or stopped being rendered, and every caller is about to get None;
#   * an `objectName` in the QML that is not in `WELL_KNOWN` — a 32nd
#     undocumented literal, growing the problem back.
#
# And EXACTLY ONCE, not merely at least once. `find()` returns whichever the
# walk reached first, so a name used twice is a test that goes on passing while
# reading the wrong item — the failure mode with no symptom at all.
################################################################################

import re
from pathlib import Path

import pytest

from osmose.qt import probe
from osmose.qt.app import QML_DIR

from .surface import Surface

#: `objectName: "thing"` in any of the v2 QML. Anchored on the property name so
#: a string that merely contains the words does not count. (A `cloudName`
#: indirection was allowed here for the 3D pieces, 2026-08-05 to 2026-09-25.)
DECLARATION = re.compile(r'objectName\s*:\s*"([^"]+)"')


def declared_in_qml() -> dict[str, list[str]]:
    """Every `objectName` in `qt/qml/**`, and which files declare it."""
    found: dict[str, list[str]] = {}
    for path in sorted(Path(QML_DIR).rglob("*.qml")):
        for name in DECLARATION.findall(path.read_text()):
            found.setdefault(name, []).append(path.name)
    return found


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    # A SWEEP ONLY COVERS WHAT THE FIXTURE POPULATES, and the registry check is
    # a sweep. The slider-link halo is drawn on one macro and only when there is
    # one, so a fixture that never sets it would report `linkGlow` as missing
    # for the rest of the project's life.
    built.models.params.set_slider_macro(1)
    built.settle()
    yield built
    built.close()


# ── The QML side ──────────────────────────────────────────────────────────────

def test_every_name_in_the_qml_is_declared_in_the_registry():
    """A name added to a .qml without a line in `WELL_KNOWN` fails here.

    The registry is meant to be the list of what can be looked up. A name that
    exists in the tree and not in the registry is one nobody can find on
    purpose — and the next test cannot notice it going away.
    """
    undeclared = {name: files for name, files in declared_in_qml().items()
                  if not probe.declared(name)}
    assert not undeclared, (
        "these objectNames are in the QML but in neither probe table:\n  "
        + "\n  ".join(f"{n} ({', '.join(f)})" for n, f in undeclared.items())
        + "\nAdd a line saying what each is FOR — that sentence is the whole "
          "value of the registry.")


def test_every_name_in_the_registry_is_declared_in_the_qml():
    """The other direction: a registry entry with no QML behind it.

    Caught here rather than by the tree walk below because it is a different
    fault with a different fix — the tree walk cannot tell "renamed in the QML"
    from "conditionally not rendered right now".
    """
    in_qml = declared_in_qml()
    orphaned = sorted((set(probe.WELL_KNOWN) | set(probe.REPEATED)) - set(in_qml))
    assert not orphaned, (
        f"probe.WELL_KNOWN declares {orphaned}, which no .qml under "
        f"{QML_DIR} sets. Either the item was renamed, or the entry outlived "
        f"the item it named.")


def test_no_name_is_declared_twice_in_the_qml():
    """Two files, one name. `find()` would answer with whichever came first."""
    doubled = {n: f for n, f in declared_in_qml().items() if len(f) > 1}
    assert not doubled, f"declared more than once: {doubled}"


# ── The live tree ─────────────────────────────────────────────────────────────

def test_every_registered_name_occurs_exactly_once_in_the_tree(surface):
    """The tree is the thing that actually has to answer.

    Loading QML is not evaluating it, so this is deliberately run against a
    SHOWN window: an item inside a component that failed to instantiate is
    absent from the tree while the file it is in parsed perfectly.

    TWO WINDOWS, SINCE 2026-08-07 — `surface.matrix_window` as well as
    `surface.window`. `probe.find_all` never gates on `isVisible()`
    (`MatrixWindowRouter` only ever `.hide()`s the one that is not current,
    never destroys it), so a name declared once, in EITHER window's QML,
    still counts as exactly one — the sum across both is the fact this test
    is actually about.
    """
    counts = {name: (len(probe.find_all(surface.window, name))
                      + len(probe.find_all(surface.matrix_window, name)))
              for name in probe.WELL_KNOWN}
    wrong = {n: c for n, c in counts.items() if c != 1}
    assert not wrong, (
        f"expected exactly one item per registered name; got {wrong}. "
        f"0 means it is not being rendered — check the surface loaded at all. "
        f"2 or more means `probe.find` has been answering with whichever the "
        f"walk reached first.")
    surface.assert_quiet()


def test_named_says_what_it_looked_for(surface):
    """A miss must name the name, not become an AttributeError two frames on."""
    with pytest.raises(LookupError, match="notAThing"):
        probe.named(surface.window, "notAThing")
    # ...and it says whether the name was even declared, which is the difference
    # between "this moved" and "this was never a thing".
    with pytest.raises(LookupError, match="NOT EVEN DECLARED"):
        probe.named(surface.window, "notAThing")


def test_find_tolerates_a_miss(surface):
    """Half the callers are assertions that something is ABSENT.

    The press sweep with a modal up has to be able to ask "is the tab strip
    reachable" and be told no, so `find` returns None where `named` raises.
    """
    assert probe.find(surface.window, "notAThing") is None
    assert probe.find(None, "surface") is None


def test_every_repeated_name_occurs_at_least_once(surface):
    """`REPEATED` is once PER CONTROL, so the invariant is different.

    Not weaker — different. There are six knobs in the macro bay and every one
    of them has a hub, so "exactly one" is simply false here; what would be a
    real fault is a name that has stopped being rendered at all, which is what
    every caller of these gets as an empty list rather than as an error.
    """
    counts = {name: (len(probe.find_all(surface.window, name))
                      + len(probe.find_all(surface.matrix_window, name)))
              for name in probe.REPEATED if name not in probe.UNREACHABLE}
    missing = sorted(name for name, count in counts.items() if count == 0)
    assert not missing, (
        f"{missing} are declared as repeated names and are not in the tree at "
        f"all. Either the control stopped rendering them, or this fixture's "
        f"page has none of the form that carries them — check which before "
        f"deleting the entry.")


def test_the_two_tables_do_not_overlap():
    """A name in both is a name with two contradictory invariants."""
    both = sorted(set(probe.WELL_KNOWN) & set(probe.REPEATED))
    assert not both, f"{both} are in WELL_KNOWN and REPEATED"


def test_an_unreachable_name_still_has_a_reason(param_map):
    """The exemption expires on its own, which is the only kind worth having.

    `wellValue` is exempt because nothing in `osmose.yaml` says `widget: fader`,
    so `ValueWell` — the detail bay's fallback form — is never instantiated. The
    day somebody writes one, the exemption is wrong and this says so, rather
    than the control silently going uncovered by the sweep that would otherwise
    have found it.
    """
    widgets = {p.widget for p in param_map.params}
    for name, needs in probe.UNREACHABLE.items():
        assert name in probe.REPEATED or name in probe.WELL_KNOWN, \
            f"{name} is exempt from a check it is not subject to"
        widget = needs.split(":")[-1].strip()
        assert widget not in widgets, (
            f"{name} is exempt because no control uses `{needs}` — and one now "
            f"does. Delete the exemption; the sweep can reach it.")

