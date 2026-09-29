################################################################################
# test_packaging.py — what a WHEEL of this package actually carries.
#
# A wheel carries `.py` files and nothing else by default. `pyproject.toml`'s
# `package-data` comment knew that — it was written the day the parameter map
# failed to ship — and it still missed the surface itself: `osmose/qt/qml/` is
# 54 QML files and a `qmldir`, has no `__init__.py`, and until 2026-09-28 was
# named by NO package-data pattern at all. A non-editable `pip install .`
# imported perfectly and then exited with "no QML at …" from `app.py`'s main.
# Nobody saw it because nothing ever installed non-editably: the Pi runs an
# rsync'd tree and the dev machine runs `pip install -e`.
#
# IT IS THE `gen_hues.py --check` TRAP IN ITS PACKAGING FORM: a claim in a
# file (`app.py`'s "it SHIPS — pyproject.toml names qt/qml/** as package
# data") that nothing ran. This file builds a real wheel and reads it back, so
# the claim is checked on every run rather than believed.
#
# IT SKIPS WHEN `build` IS ABSENT, the way `test_lint.py` skips without ruff:
# `build` is in the `dev` extra and the Pi has no business carrying a wheel
# builder. The message says what to install. It is NOT marked `slow` — that
# mark means the opt-in 609-preset sweep, and taking the packaging gate out of
# the default run would recreate the gap this file closes.
#
# THE BUILD IS ISOLATED (`python -m build` makes its own venv with the
# `[build-system]` requirements), so the first run on a clean machine needs
# the network, exactly as `pip install .` would; after that it is pip's cache
# and ~5-8 s. setuptools leaves `build/` and `*.egg-info/` in the tree, both
# gitignored.
#
# Watched fail, 2026-09-28: with the `"osmose.qt"` package-data line absent,
# `test_the_wheel_carries_the_surface` fails naming `osmose/qt/qml/Main.qml`.
################################################################################

import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
QML_DIR = ROOT / "osmose" / "qt" / "qml"
MIGRATIONS = ROOT / "osmose" / "store" / "migrations"


@pytest.fixture(scope="module")
def wheel(tmp_path_factory):
    """One wheel per module, built from this tree, opened for reading."""
    pytest.importorskip(
        "build", reason="`build` is not installed — `pip install -e '.[dev]'`")
    out = tmp_path_factory.mktemp("wheel")
    done = subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--outdir", str(out),
         str(ROOT)],
        capture_output=True, text=True, check=False)
    assert done.returncode == 0, (
        "the wheel did not build:\n" + done.stdout[-3000:] + done.stderr[-3000:])
    made = sorted(out.glob("*.whl"))
    assert len(made) == 1, f"expected one wheel, found {made}"
    with zipfile.ZipFile(made[0]) as archive:
        yield archive


def _names(archive) -> set[str]:
    return set(archive.namelist())


def test_the_wheel_carries_the_surface(wheel):
    """The three files without which the app is a window with nothing in it."""
    names = _names(wheel)
    for path in ("osmose/qt/qml/Main.qml", "osmose/qt/qml/MatrixWindow.qml",
                 "osmose/qt/qml/Osmose/qmldir"):
        assert path in names, (
            f"{path} is not in the wheel — `pyproject.toml`'s package-data "
            "does not name it, so a non-editable install has no surface")


def test_every_qml_file_on_disk_is_in_the_wheel(wheel):
    """Set equality, not a count: a `.qml` added in a NEW subdirectory would
    match no pattern and ship nowhere, and a count would still be 'plenty'."""
    on_disk = {p.relative_to(ROOT).as_posix() for p in QML_DIR.rglob("*.qml")}
    assert len(on_disk) >= 50, "non-vacuity: the QML tree is not where expected"
    in_wheel = {n for n in _names(wheel) if n.endswith(".qml")}
    assert in_wheel == on_disk, (
        f"missing from the wheel: {sorted(on_disk - in_wheel)}; "
        f"in the wheel but not on disk: {sorted(in_wheel - on_disk)}")


def test_the_parameter_map_and_the_migrations_ship(wheel):
    """What `package-data` already covered, held to the same standard."""
    names = _names(wheel)
    for path in ("osmose/params/osmose.yaml", "osmose/params/probe_results.yaml",
                 "osmose/store/migrations/env.py",
                 "osmose/store/migrations/script.py.mako"):
        assert path in names, f"{path} is not in the wheel"
    versions = {p.relative_to(ROOT).as_posix()
                for p in (MIGRATIONS / "versions").glob("*.py")}
    assert len(versions) >= 8, "non-vacuity: the migrations are not where expected"
    assert versions <= names, (
        f"migrations missing from the wheel: {sorted(versions - names)}")


def test_nothing_generated_or_cached_ships(wheel):
    """The gitignored stamp must not ride along stale, and bytecode never.

    AND THE DERIVED HEADER TABLES, NEVER: `osmose/wire/haken-header.json` is
    a full derivative of Haken's copyrighted header, gitignored, and sits IN
    THE TREE after every deploy (scripts/deploy.sh stages it for the Pi).
    `include-package-data` is on and setuptools re-reads a stale
    `*.egg-info/SOURCES.txt`, so "package-data does not name it" is a
    configuration and this is the check.
    """
    names = _names(wheel)
    assert "osmose/_version.txt" not in names, (
        "a stale version stamp shipped; the deploy writes its own")
    assert "osmose/wire/haken-header.json" not in names, (
        "the derived HakenMidi.h tables shipped in the wheel — they are Haken's "
        "text and are obtained per install, never distributed")
    assert "osmose/wire/haken_header.py" in names, "the loader itself must ship"
    stray = [n for n in names if "__pycache__" in n or n.endswith(".pyc")]
    assert not stray, f"bytecode in the wheel: {stray[:5]}"


def test_the_version_is_the_tag_and_not_a_number_in_a_file(wheel):
    """`pyproject.toml` carried `version = "0.0.1"` beside 136 real tags. The
    wheel's METADATA must come from the same place `git describe` does."""
    from osmose import version as tool
    meta = next(n for n in _names(wheel) if n.endswith(".dist-info/METADATA"))
    text = wheel.read(meta).decode()
    line = next(ln for ln in text.splitlines() if ln.startswith("Version: "))
    got = line.split(": ", 1)[1]
    assert got != "0.0.1", "the placeholder version is back in pyproject.toml"
    assert got.startswith(tool.semver()), (
        f"the wheel says {got}; git says {tool.version()}")


def test_requirements_txt_is_dependencies_plus_tools():
    """Two lists, one truth. requirements.txt is what the Pi installs from and
    what the dev machine's first command reads; pyproject.toml is what a wheel
    consumer gets. They drifted once (sqlalchemy and alembic missing from the
    second) and the panel came up with no library. Names compare
    case-insensitively — PEP 503 says `Pillow` and `pillow` are one project."""
    import tomllib

    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    declared = set(project["dependencies"]) | set(
        project["optional-dependencies"]["tools"])
    listed = {line.strip() for line in
              (ROOT / "requirements.txt").read_text().splitlines()
              if line.strip() and not line.lstrip().startswith("#")}

    def norm(spec: str) -> str:
        return spec.replace(" ", "").lower()

    assert {norm(d) for d in declared} == {norm(r) for r in listed}, (
        f"pyproject says {sorted(declared)}; requirements.txt says "
        f"{sorted(listed)}")


def test_the_app_imports_nothing_from_the_tools_extra():
    """The reason `tools` is an extra: nothing under osmose/ needs it."""
    import re

    pattern = re.compile(r"^\s*(?:import|from)\s+(numpy|sounddevice|PIL|click)\b",
                         re.MULTILINE)
    offenders = [p.relative_to(ROOT).as_posix()
                 for p in (ROOT / "osmose").rglob("*.py")
                 if pattern.search(p.read_text())]
    assert not offenders, (
        f"the app imports a `tools` package: {offenders} — move it to "
        "`dependencies` or stop importing it")


def test_the_wheel_declares_the_licence_and_carries_both_files(wheel):
    """PEP 639: the SPDX expression in METADATA and LICENSE plus NOTICE under
    the dist-info's licenses/ directory. NOTICE is where every third party
    this tree quotes is named; a wheel without it ships the claims and not
    the attributions."""
    names = _names(wheel)
    meta = next(n for n in names if n.endswith(".dist-info/METADATA"))
    text = wheel.read(meta).decode()
    assert "License-Expression: MIT" in text, "no SPDX licence expression in METADATA"
    for name in ("LICENSE", "NOTICE"):
        assert any(n.endswith(f".dist-info/licenses/{name}") for n in names), (
            f"{name} is not in the wheel's licenses/ directory")
