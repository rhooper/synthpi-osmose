################################################################################
# test_layering.py — the direction of every import inside osmose/.
#
# THIS TEST IS THE POINT OF THE PACKAGE. v1 kept its layers apart by discipline:
# the device model never imported Qt because nobody wrote the line, and that
# held for as long as everybody remembered. It is not a rule until something
# fails when it is broken, and the failure has to name the file and the line or
# it is a puzzle rather than a message.
#
# Four rules, and the reason for each:
#
#   wire/    is the bottom. It may reach mido, rtmidi and pyserial, and of ours
#            only the logger. A protocol codec that knew what a preset was
#            could not be tested against a capture file alone.
#   store/   may reach the logger and NOTHING else of ours. It is the one thing
#            here that outlives a process, and it has been destroyed twice; a
#            store that could call into the device model is a store the device
#            model can be refactored into corrupting.
#   control/ is the remote-control protocol and may reach the logger and
#            NOTHING else of ours — the same budget as `store/`, for a
#            different reason: it is a codec plus a verb table, and a verb
#            table that could import the engine would be one nobody could test
#            without an instrument. What the verbs REACH is handed to
#            `qt/control.py` as objects, which is exactly how
#            `qt/models/wire.py` reads the MIDI ring without importing `wire`.
#   core/    may reach wire, store and params — downward, and only downward.
#   qt/      is the top, and the ONE place allowed to know Qt exists. It may
#            reach core, store and params. It may not reach wire — it wants an
#            instrument, not a protocol, and `core.driver.build_router` is how
#            it gets one — and it may not import a line of osmose_ui Python.
#            (A8 loads v1's QML by PATH, which is a read of a data file.)
#   NOBODY   ELSE imports Qt, and nobody at all imports osmose_ui. That is the
#            rule that makes the surface replaceable: everything below qt/ is
#            testable with no display, and deleting a surface stays a deletion
#            because nothing beneath it can name it.
#
# The walk is over the AST rather than over the import system, so it sees an
# import inside a function — which is where the interesting violations hide,
# since a module-scope one tends to announce itself as a circular import long
# before anybody reads a layering rule.
################################################################################

import ast
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1] / "osmose"

# Qt in any spelling. `qtcompat` is v1's shim, and it is on this list because
# importing it is exactly as much of a violation as importing PySide6 directly
# — more insidious, in fact, since the name does not look like Qt.
QT = ("PySide6", "PySide2", "PyQt5", "PyQt6", "qtcompat", "shiboken6", "shiboken2")

# Per layer: which non-stdlib distributions it may reach, and which OTHER parts
# of `osmose` it may reach. A layer may always import itself. Both sets are
# written out rather than inferred, so widening one is a visible edit to this
# file and turns up in review as the decision it is.
LAYERS = {
    # The package root: log.py and version.py. Stdlib only, and nothing of
    # ours — everything else is allowed to depend on these, so they must be
    # able to depend on nothing.
    "": {"third_party": set(), "internal": set()},
    "wire": {
        "third_party": {"mido", "rtmidi", "serial"},
        "internal": {"osmose.log"},
    },
    "store": {
        "third_party": {"sqlalchemy", "alembic"},
        "internal": {"osmose.log"},
    },
    "params": {
        "third_party": {"yaml"},
        "internal": {"osmose.log"},
    },
    # The control protocol. Stdlib only — json, hmac, secrets — and of ours
    # the logger. It is deliberately as poor as the store: the servers that
    # bind a socket are in `qt/`, and the ring, the engine and the idle policy
    # reach this package only as objects somebody handed it.
    "control": {
        "third_party": set(),
        "internal": {"osmose.log"},
    },
    "core": {
        "third_party": set(),
        "internal": {"osmose.log", "osmose.wire", "osmose.store", "osmose.params"},
    },
    # The Qt shell. `PySide6` is declared here and NOWHERE else, which is what
    # makes `test_nothing_below_the_shell_imports_qt` below a one-line rule
    # rather than a list of exceptions. `osmose.wire` is deliberately absent:
    # the shell asks `core.driver.build_router` for an instrument and never
    # names a transport, a port or a message.
    # `osmose.control` is here and `osmose.wire` still is not, which is the
    # distinction worth reading: the shell may hold a `QLocalServer` and a
    # verb table, and it still may not name a transport, a port or a MIDI
    # message. The control package hands it neither.
    "qt": {
        "third_party": {"PySide6", "yaml"},
        "internal": {"osmose.log", "osmose.version", "osmose.core",
                     "osmose.store", "osmose.params", "osmose.control"},
    },
}

#: The only layer allowed to import Qt. One name, so that widening it is an
#: edit to this line rather than to a predicate.
SHELL = "qt"

# ── Temporary allowances ──────────────────────────────────────────────────────
# Each entry is (module, imported) and MUST name the milestone that deletes it.
# Empty is the correct state. It is here as a declared, reviewable place to put
# a known violation, so that the alternative — quietly widening LAYERS above and
# losing the fact that it was ever a compromise — is never the easy path.
ALLOWANCES: dict[tuple[str, str], str] = {}


def source_files():
    return sorted(p for p in PACKAGE.rglob("*.py"))


def layer_of(path: Path) -> str:
    """Which layer a file belongs to: its first directory under osmose/.

    A file directly in osmose/ is layer "", the root. Anything deeper than one
    directory — store/migrations/versions/, say — belongs to the layer at the
    top of its path, which is what makes a migration answer to the store's
    rules rather than to none.
    """
    parts = path.relative_to(PACKAGE).parts
    return parts[0] if len(parts) > 1 else ""


def module_name(path: Path) -> str:
    parts = path.relative_to(PACKAGE).with_suffix("").parts
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(("osmose",) + parts)


def imports_in(path: Path):
    """Every import in a file, as (line, dotted target), absolute.

    Relative imports are resolved against the file's own package, because
    `from ..wire.dump import decode` and `from osmose.wire.dump import decode`
    are the same statement and only one of them is greppable.
    """
    tree = ast.parse(path.read_text(), filename=str(path))
    package = module_name(path).split(".")
    if path.name != "__init__.py":
        package = package[:-1]

    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                found.append((node.lineno, node.module or ""))
                continue
            base = package[: len(package) - (node.level - 1)]
            target = list(base) + ((node.module or "").split(".") if node.module else [])
            if node.module:
                found.append((node.lineno, ".".join(target)))
            else:
                # `from . import schema` — each name is a sibling module.
                found.extend((node.lineno, ".".join(target + [a.name]))
                             for a in node.names)
    return found


def verdict(imported: str, layer: str) -> str | None:
    """Why this import is not allowed from this layer, or None if it is."""
    root = imported.split(".")[0]

    if root in QT or imported.split(".")[-1] in QT:
        if layer == SHELL and root in LAYERS[SHELL]["third_party"]:
            return None                    # the shell, and only the shell
        return (f"imports Qt. Only osmose/{SHELL}/ may — everything below it "
                f"has to be testable with no display")
    if root == "osmose_ui":
        return "imports osmose_ui. The v2 package may not depend on v1"

    if root == "osmose":
        target_layer = imported.split(".")[1] if imported.count(".") >= 1 else ""
        if target_layer == layer:
            return None                                  # intra-layer, always fine
        allowed = LAYERS[layer]["internal"]
        if any(imported == a or imported.startswith(a + ".") for a in allowed):
            return None
        return (f"reaches osmose.{target_layer} from {layer or 'the package root'}, "
                f"which may only reach {sorted(allowed) or ['nothing of ours']}")

    if root in sys.stdlib_module_names:
        return None
    if root in LAYERS[layer]["third_party"]:
        return None
    return (f"imports {root!r}, which is not in {layer or 'the package root'}'s "
            f"declared dependencies {sorted(LAYERS[layer]['third_party']) or ['(stdlib only)']}")


@pytest.mark.parametrize("path", source_files(), ids=lambda p: str(p.name))
def test_every_import_respects_its_layer(path):
    """One file, every import in it, checked against its layer's budget."""
    module = module_name(path)
    layer = layer_of(path)
    broken = []
    for line, imported in imports_in(path):
        if ALLOWANCES.get((module, imported)):
            continue
        why = verdict(imported, layer)
        if why:
            broken.append(f"  {path}:{line}  `{imported}` — {why}")
    assert not broken, (
        f"\n{module} is in the {layer or 'root'} layer and broke its rules:\n"
        + "\n".join(broken))


def test_the_layers_are_all_accounted_for():
    """Every directory under osmose/ has a rule, so a new one cannot slip in
    unruled — which would otherwise KeyError rather than fail readably, and a
    new layer is exactly the moment somebody should have to state its budget."""
    seen = {layer_of(p) for p in source_files()}
    assert seen <= set(LAYERS), (
        f"no layering rule for {sorted(seen - set(LAYERS))} — add it to LAYERS "
        f"in this file, stating what it may depend on")


def test_nothing_below_the_shell_imports_qt():
    """Stated separately from the per-file rule because it is the one that
    makes the rest of the package worth having: everything below `qt/` is
    testable without a display, and a single Qt import anywhere beneath the
    surface takes that away silently.

    `osmose/qt/` is the exception and is the whole of it. It is named by
    DIRECTORY rather than by file, so a second module added to the shell needs
    no edit here and a Qt import that appears in `core/` still fails — which is
    the direction that matters."""
    offenders = [f"{path}:{line} imports {imported}"
                 for path in source_files()
                 if layer_of(path) != SHELL
                 for line, imported in imports_in(path)
                 if imported.split(".")[0] in QT]
    assert not offenders, ("Qt reached below osmose/%s/:\n" % SHELL
                           + "\n".join(offenders))


def test_the_shell_is_the_only_thing_that_knows_qt():
    """...and it really does import it, so the rule above is not vacuous.

    A rule that would still pass if the shell were deleted is a rule nobody
    finds out has stopped applying."""
    importers = {layer_of(path) for path in source_files()
                 for _, imported in imports_in(path)
                 if imported.split(".")[0] in QT}
    assert importers == {SHELL}, (
        f"expected only osmose/{SHELL}/ to import Qt, found {sorted(importers)}")


def test_nothing_under_osmose_imports_osmose_ui():
    """v2 is a greenfield package that coexists with v1 until cutover. It may
    be read FROM, never read INTO — the moment osmose/ depends on osmose_ui/,
    deleting v1 stops being a deletion and becomes a migration."""
    offenders = [f"{path}:{line} imports {imported}"
                 for path in source_files()
                 for line, imported in imports_in(path)
                 if imported.split(".")[0] == "osmose_ui"]
    assert not offenders, "v2 reached back into v1:\n" + "\n".join(offenders)


def test_the_store_cannot_reach_the_device_model():
    """The rule that has already cost real data. Spelled out on its own so that
    a failure says WHY rather than just naming a budget: the preset database is
    the one thing here that survives a restart, and keeping it beneath the
    device model is what stops a change up there being able to reach it."""
    offenders = []
    for path in source_files():
        if layer_of(path) != "store":
            continue
        for line, imported in imports_in(path):
            if imported.startswith(("osmose.core", "osmose.wire")):
                offenders.append(f"{path}:{line} imports {imported}")
    assert not offenders, (
        "the store reached up into the layers above it:\n" + "\n".join(offenders))


def test_the_allowance_list_names_a_milestone():
    """An allowance with no owner is a permanent exception wearing a temporary
    label."""
    for (module, imported), milestone in ALLOWANCES.items():
        assert milestone.strip(), (
            f"the allowance for {module} -> {imported} does not say which "
            f"milestone removes it")
