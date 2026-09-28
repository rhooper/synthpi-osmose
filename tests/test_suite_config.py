################################################################################
# test_suite_config.py — the thing that makes `[tool.pytest.ini_options]` more
# than a text file, in the way `test_lint.py` does for `[tool.ruff]`.
#
# ─── A COMPUTED PARAMETRIZE THAT GOES EMPTY DELETES ITS OWN TEST ────────────
#
# Thirty of this suite's parametrized tests take their argvalues from something
# computed rather than from a literal list — a glob (`shell_scripts()`,
# `source_files()`, `scripts_that_open_a_port()`), a corpus reader
# (`corpus.scenarios()`), a derived table (`UNNAMED`, `STALE_FACETS`,
# `list(Source)`). Every one of them is a test whose SUBJECT is discovered, and
# discovery is exactly the thing that can quietly stop discovering: a moved
# directory, a renamed API, a filtered subset that filters everything out.
#
# pytest's DEFAULT for an empty parameter set is to emit one `SKIPPED`. That is
# the failure mode this project already has a rule for — *a test that skips
# itself is the same object as a test that does not exist, and `3 skipped` and
# `3 passed` are two different results* — and it is worse here than for
# `test_lint.py`'s deliberate opt-out, because nobody CHOSE it: the skip appears
# with no reason attached, in a run that reports success, for a test that was
# passing yesterday.
#
# MEASURED 2026-08-03, `source_files()` stubbed to `return []`:
#
#   default (`skip`)          5 passed, 1 skipped, 1 failed   <- the skip is the
#                                                                deleted test
#   `fail_at_collect`         ERROR collecting tests/test_layering.py
#                             Empty parameter set in
#                             'test_every_import_respects_its_layer' at line 182
#
# ─── WHY A SETTING AND NOT THIRTY MORE FLOOR TESTS ──────────────────────────
#
# Two files already write the floor by hand and both say why they had to:
# `test_deploy_scripts.test_there_are_scripts_to_check` and
# `test_probe_ports.test_there_are_port_opening_scripts_to_check`, the second
# with a second floor for the SUBSET (`probes_that_listen`) because the parent
# being non-empty says nothing about the child. They are right, they are worth
# keeping, and they cover two of the thirty. The setting covers the other
# twenty-eight without anybody remembering — the same argument the store makes
# for a partial unique index over a rule somebody has to apply: *structurally
# impossible rather than remembered*.
#
# It does not REPLACE the hand-written floors. `assert len(found) >= 5` says a
# rule that matches almost nothing is enforcing almost nothing, which is a
# statement about the shape of the corpus that no setting can make. The setting
# only catches the collapse to zero.
################################################################################

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "pyproject.toml"

#: A file whose only test is parametrized over nothing. Written to a tmp_path
#: rather than kept in `tests/` because a file in `tests/` is collected by the
#: real run, and this one is supposed to be a collection ERROR.
EMPTY_PARAMETRIZE = '''
import pytest


@pytest.mark.parametrize("case", [])
def test_over_nothing(case):
    raise AssertionError("this body can never run")
'''


def run_pytest(target: Path, *extra: str) -> subprocess.CompletedProcess:
    """A child pytest reading THIS repository's configuration.

    `-c` is load-bearing and not tidiness. pytest picks its rootdir and its ini
    file from the common ancestor of the arguments, so a test file under
    `tmp_path` finds no `pyproject.toml` at all and the child then runs on
    pytest's defaults — which would make this whole file pass whatever the
    repository is configured to do, in exactly the direction that reads as
    success.

    `-n0` because `addopts` carries `-n auto`, and spinning a worker per core to
    collect one file costs seconds for nothing. Disabling xdist is not disabling
    what is under test: `empty_parameter_set_mark` is applied during collection,
    which happens in the controller either way.
    """
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-c", str(CONFIG),
         "--rootdir", str(ROOT), "-n0", "-q", str(target), *extra],
        cwd=ROOT, capture_output=True, text=True, check=False)


def test_an_empty_parameter_set_is_a_COLLECTION_ERROR(tmp_path):
    """The gate itself: a test parametrized over nothing must not pass quietly.

    It asserts on the MESSAGE and not only on the exit code, because a child
    pytest exits non-zero for a dozen reasons — a syntax error in the generated
    file, a missing plugin, a bad `-c` path — and every one of them would
    satisfy `returncode != 0` while proving nothing about the setting.
    """
    target = tmp_path / "test_generated_empty.py"
    target.write_text(EMPTY_PARAMETRIZE)

    done = run_pytest(target)

    assert done.returncode != 0, (
        "a test parametrized over nothing was collected without complaint:\n"
        + done.stdout + done.stderr)
    assert "Empty parameter set" in done.stdout + done.stderr, (
        "the run failed, but not for the reason this test is about:\n"
        + done.stdout + done.stderr)


def test_WITHOUT_the_setting_the_same_file_reports_success(tmp_path):
    """The control, and it is the half that makes the test above mean anything.

    `test_lint.py` learned this the expensive way and wrote it down: *a gate
    that passes without its configuration has not been tested*. Here the
    configuration is one line in `pyproject.toml`, so the cheap way to watch
    the gate fail is to take that line away — `-o` overrides it back to
    pytest's default — and see the same file come back as a green run with one
    silent skip. That skip IS the deleted test, and it is what thirty
    parametrized tests in this suite would degrade to.

    If this test ever fails, the setting has stopped being the thing that makes
    the difference and the one above is passing for some other reason.
    """
    target = tmp_path / "test_generated_empty.py"
    target.write_text(EMPTY_PARAMETRIZE)

    done = run_pytest(target, "-o", "empty_parameter_set_mark=skip")

    assert done.returncode == 0, (
        "expected pytest's own default to swallow this quietly:\n"
        + done.stdout + done.stderr)
    assert "1 skipped" in done.stdout, (
        "the default did not produce the silent skip this file is about:\n"
        + done.stdout)


def test_the_repository_is_configured_for_it():
    """Non-vacuity for both tests above, and it names the file it reads.

    The two tests above drive a CHILD pytest against `-c pyproject.toml`, so
    they would keep passing if the setting were moved to a `pytest.ini` that
    the real suite does not read, or if `-c` were pointed somewhere else during
    a refactor. This is the assertion that the line is in the file the suite
    actually runs under.
    """
    text = CONFIG.read_text()
    assert "empty_parameter_set_mark" in text, (
        f"{CONFIG} no longer sets empty_parameter_set_mark, so a computed "
        f"parametrize that stops finding anything is a silent skip again — "
        f"and there are thirty of them in this suite.")
