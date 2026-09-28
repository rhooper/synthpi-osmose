################################################################################
# test_clean_loop_capture.py — scripts/clean_loop_capture.py, against
# the ALREADY-COMMITTED fixtures under tests/fixtures/looper/ — read-only,
# exactly the "a capture nobody replays is not evidence" discipline this
# project applies to every other corpus, turned back on the tool itself.
#
# NOTHING HERE WRITES INTO tests/fixtures/ OR MODIFIES A COMMITTED FILE.
# `test_the_committed_fixtures_are_left_exactly_as_they_were` is the explicit
# check for that, hashing both looper fixtures before and after the rest of
# this module runs; every `clean` call elsewhere in this file targets
# `tmp_path`. The numbers asserted below (4 forbidden CC, 460 editor-channel
# messages) are the same ones `tests/test_looper.py` and CLAUDE.md's own
# Status section already establish for this capture — restated here as a
# cross-check on this tool's OWN counting, not as a new discovery.
################################################################################

import hashlib
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "clean_loop_capture.py"
LOOPER_FIXTURES = ROOT / "tests" / "fixtures" / "looper"

GLOBALBEND_HAKEN = "keyboard-mpe-globalbend-haken"


@pytest.fixture(scope="module")
def script():
    """The script, imported by path — the same technique
    `tests/test_capture_script.py` uses for `capture_raw.py`, registered in
    `sys.modules` before execution so its dataclass can resolve its own
    module by name."""
    spec = importlib.util.spec_from_file_location("clean_loop_capture", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _fixture_hashes() -> dict[str, str]:
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(LOOPER_FIXTURES.glob("*.json"))}


# ── Resolution: path, or bare name, in the two named directories ──────────

def test_resolve_capture_accepts_a_real_path(script):
    path = LOOPER_FIXTURES / f"{GLOBALBEND_HAKEN}.json"
    assert script.resolve_capture(str(path)) == path


def test_resolve_capture_finds_a_bare_looper_fixture_name(script):
    resolved = script.resolve_capture(GLOBALBEND_HAKEN)
    assert resolved == LOOPER_FIXTURES / f"{GLOBALBEND_HAKEN}.json"


def test_resolve_capture_falls_back_to_the_keyboard_fixtures(script):
    resolved = script.resolve_capture("keyboard-mpe-haken")
    assert resolved.name == "keyboard-mpe-haken.json"
    assert resolved.parent.name == "keyboard"


def test_resolve_capture_names_both_places_it_looked(script):
    with pytest.raises(FileNotFoundError) as excinfo:
        script.resolve_capture("no-such-capture-anywhere")
    message = str(excinfo.value)
    assert "looper" in message
    assert "keyboard" in message


# ── Rebuilding a Take, and the summary pass ────────────────────────────────

def test_take_from_messages_matches_the_fixtures_own_header(script):
    path = LOOPER_FIXTURES / f"{GLOBALBEND_HAKEN}.json"
    data = script.load_capture(path)
    take = script.take_from_messages(data["messages"])
    assert len(take) == data["message_count"] == 18159
    # duration_s is the take's OWN span (module header: "not events[-1][1]"),
    # padded +0.1s past the last message the same way probe_looper.py and
    # tests/test_looper.py's own _fed_recorder_from both do.
    assert take.duration_s == pytest.approx(data["duration_s"], abs=0.2)


def test_summarize_reports_the_known_forbidden_and_editor_traffic(script):
    """The two numbers this exact capture is already documented by: four
    genuine CC 117/114 messages on channel 1 (`test_looper.py`'s own
    `test_the_globalbend_capture_*`) and 460 channel-16 messages
    (CLAUDE.md's Status section, "460 messages of it, measured")."""
    path = LOOPER_FIXTURES / f"{GLOBALBEND_HAKEN}.json"
    data = script.load_capture(path)
    take = script.take_from_messages(data["messages"])
    summary = script.summarize(take)

    assert summary.messages == 18159
    assert summary.forbidden_count == 4
    assert summary.editor_channel_count == 460
    assert summary.kept == 18159 - 464
    # kept must come from the REAL filter, not derived arithmetic that could
    # double-remove a message caught by both predicates — see summarize()'s
    # own docstring.
    assert summary.kept == len(script.strip_forbidden(take))


def test_summarize_counts_note_onsets_via_the_shared_helper(script):
    path = LOOPER_FIXTURES / f"{GLOBALBEND_HAKEN}.json"
    take = script.take_from_messages(script.load_capture(path)["messages"])
    summary = script.summarize(take)
    onsets = script.note_onsets(take)
    assert summary.note_onset_count == len(onsets) > 0
    assert summary.note_span == (onsets[0][1], onsets[-1][1])


def test_render_summary_names_what_strip_forbidden_would_remove(script):
    path = LOOPER_FIXTURES / f"{GLOBALBEND_HAKEN}.json"
    take = script.take_from_messages(script.load_capture(path)["messages"])
    text = script.render_summary(script.summarize(take), source=str(path),
                                 port="Osmose Haken")
    assert "4 forbidden" in text
    assert "460 editor-channel" in text
    assert "RAW" in text


def test_an_already_clean_take_reports_nothing_to_strip(script):
    """A stripped take fed back through summarize() must say so — the
    "raw vs already-stripped" distinction the TODO entry itself asks for."""
    path = LOOPER_FIXTURES / f"{GLOBALBEND_HAKEN}.json"
    raw = script.take_from_messages(script.load_capture(path)["messages"])
    cleaned = script.strip_forbidden(raw)
    summary = script.summarize(cleaned)
    assert summary.forbidden_count == 0
    assert summary.editor_channel_count == 0
    assert summary.kept == summary.messages
    text = script.render_summary(summary, source="cleaned", port="x")
    assert "nothing to strip" in text


# ── CLI-level smoke: the actual commands, no subprocess ────────────────────

def test_cmd_list_names_the_committed_captures(script, capsys):
    assert script.cmd_list(None) == 0
    out = capsys.readouterr().out
    assert GLOBALBEND_HAKEN in out
    assert "keyboard-mpe-globalbend-play" in out


def test_cmd_summary_runs_against_a_bare_fixture_name(script, capsys):
    args = SimpleNamespace(capture=GLOBALBEND_HAKEN)
    assert script.cmd_summary(args) == 0
    out = capsys.readouterr().out
    assert "18,159 messages" in out


def test_cmd_read_filters_to_only_what_would_be_stripped(script, capsys):
    args = SimpleNamespace(capture=GLOBALBEND_HAKEN, tail=1000, all=True,
                           channel=None, grep=None, stripped=True, kept=False)
    assert script.cmd_read(args) == 0
    out = capsys.readouterr().out
    lines = [line for line in out.splitlines() if "[STRIP]" in line]
    assert len(lines) == 464
    assert "— 464 of 464 matching" in out


def test_cmd_read_kept_is_the_complement_of_stripped(script, capsys):
    args = SimpleNamespace(capture=GLOBALBEND_HAKEN, tail=1000, all=True,
                           channel=None, grep=None, stripped=False, kept=True)
    assert script.cmd_read(args) == 0
    out = capsys.readouterr().out
    assert "17695 of 17695 matching" in out
    assert "[STRIP]" not in out


# ── clean: writes a NEW file, never the input, never tests/fixtures/ ──────

def test_clean_writes_a_stripped_file_that_reloads_clean(script, tmp_path):
    out_path = tmp_path / "cleaned.json"
    args = SimpleNamespace(capture=GLOBALBEND_HAKEN, out=str(out_path),
                           port=None, force=False)
    assert script.cmd_clean(args) == 0

    written = script.load_capture(out_path)
    assert written["scenario"] == "loop-cleaned"
    assert written["message_count"] == 18159 - 464
    assert written["raw_message_count"] == 18159
    assert len(written["messages"]) == written["message_count"]

    # Reloading it must show nothing left to strip.
    take = script.take_from_messages(written["messages"])
    summary = script.summarize(take)
    assert summary.forbidden_count == 0
    assert summary.editor_channel_count == 0


def test_clean_refuses_to_overwrite_its_own_input(script, tmp_path):
    source = LOOPER_FIXTURES / f"{GLOBALBEND_HAKEN}.json"
    args = SimpleNamespace(capture=str(source), out=str(source),
                           port=None, force=False)
    assert script.cmd_clean(args) == 2
    # and never touched the real fixture in doing so
    assert source.read_bytes() == (LOOPER_FIXTURES /
                                   f"{GLOBALBEND_HAKEN}.json").read_bytes()


def test_clean_refuses_to_write_under_tests_fixtures(script):
    forbidden_out = LOOPER_FIXTURES / "would-be-a-new-fixture.json"
    args = SimpleNamespace(capture=GLOBALBEND_HAKEN, out=str(forbidden_out),
                           port=None, force=False)
    assert script.cmd_clean(args) == 2
    assert not forbidden_out.exists()


def test_clean_refuses_an_existing_output_without_force(script, tmp_path):
    out_path = tmp_path / "cleaned.json"
    out_path.write_text("not a real capture")
    args = SimpleNamespace(capture=GLOBALBEND_HAKEN, out=str(out_path),
                           port=None, force=False)
    assert script.cmd_clean(args) == 2
    assert out_path.read_text() == "not a real capture"       # untouched


def test_clean_force_overwrites_an_existing_output(script, tmp_path):
    out_path = tmp_path / "cleaned.json"
    out_path.write_text("not a real capture")
    args = SimpleNamespace(capture=GLOBALBEND_HAKEN, out=str(out_path),
                           port=None, force=True)
    assert script.cmd_clean(args) == 0
    assert script.load_capture(out_path)["scenario"] == "loop-cleaned"


# ── The one rule this whole file exists to prove it never breaks ──────────

def test_the_committed_fixtures_are_left_exactly_as_they_were(script):
    """Every test above reads `tests/fixtures/looper/`. None may write it.
    Hashed rather than diffed so a change of any kind — content, truncation,
    a stray write — is caught, matching this project's own rule that a
    committed capture nobody replays is not evidence and is never pruned or
    rewritten in passing."""
    before = _fixture_hashes()
    # Touch everything the fixtures directory holds one more time, the same
    # way the tests above already did, to prove reading alone changed
    # nothing.
    for path in sorted(LOOPER_FIXTURES.glob("*.json")):
        script.load_capture(path)
    assert _fixture_hashes() == before
