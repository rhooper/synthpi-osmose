import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from gen_preset_archive import export_to, is_current, report  # noqa: E402

from osmose.store.presets import (  # noqa: E402
    Observation,
    PresetDatabase,
    Source,
)


def _snapshot(preset_name: str) -> dict:
    # `preset_name` MUST vary per call — `to_archive_dict`'s "preset_name" is
    # wire truth read off `Preset.snapshot` (`dump_from_snapshot`), never off
    # the `Preset.name` DB column (see the correspondence test pinning the
    # archive schema's local-only fields to exactly {bank, program,
    # favourite, captured_at, capture} — no `name`). A single shared dict
    # object for every row, as an earlier version of this fixture had, gave
    # every exported file the same "preset_name" regardless of which slot it
    # came from — silently correct-looking, wrong content.
    return {
        "preset_name": preset_name, "control_text": "", "matrix": {}, "formula": {},
        "formulas": {}, "cells": {}, "ch1_cc": {}, "ch16_cc": {}, "macro_lsb": {},
        "macros": {}, "streams": [], "complete": True, "messages": 500,
    }


@pytest.fixture
def tmp_db(tmp_path):
    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'report.db'}")
    db.record(Observation(Source.SCAN, "one", (30, 0), snapshot=_snapshot("one")))
    db.record(Observation(Source.SCAN, "two", (30, 1), snapshot=_snapshot("two")))
    db.record(Observation(Source.SCAN, None, (30, 2)))  # empty slot
    return db


def test_report_counts_eligible_presets(tmp_db):
    text = report(tmp_db)
    assert "2 preset" in text


def test_report_does_not_write_anything(tmp_db, tmp_path):
    report(tmp_db)
    assert not (tmp_path / "presets").exists()


def test_export_writes_one_file_per_eligible_preset(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    written = export_to(tmp_db, out_dir)

    assert (out_dir / "30-000.json").exists()
    assert (out_dir / "30-001.json").exists()
    assert not (out_dir / "30-002.json").exists()  # the empty slot
    assert len(written) == 3  # 2 preset files + index.json


def test_export_leaves_no_tmp_files_behind(tmp_db, tmp_path):
    # Finding 10: each file (including index.json) is written atomically —
    # a `.tmp` sibling then replace, matching PresetDatabase.export_json's
    # own idiom — and none of those temporaries should survive a clean run.
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)

    assert list(out_dir.glob("*.tmp")) == []


def test_export_file_contents_validate_against_the_exporter(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)

    data = json.loads((out_dir / "30-000.json").read_text())
    assert data["preset_name"] == "one"
    assert data["bank"] == 30
    assert data["program"] == 0


def test_export_writes_index_with_light_references(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)

    index = json.loads((out_dir / "index.json").read_text())
    files = {entry["file"] for entry in index["presets"]}
    assert files == {"30-000.json", "30-001.json"}
    assert "config" not in index["presets"][0]


def test_export_bank_program_filters_to_one_preset(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    written = export_to(tmp_db, out_dir, bank=30, program=1)

    assert (out_dir / "30-001.json").exists()
    assert not (out_dir / "30-000.json").exists()
    assert len(written) == 2  # the one preset + index.json


def test_export_index_firmware_is_the_devices_own_string(tmp_path):
    # A snapshot has no top-level "firmware" key of its own — only the raw
    # ch16_cc pair (ccVersHi/ccVersLo) it's decoded from, exactly as
    # `Dump.firmware_text` reads it. This pins that `export_to`'s index
    # firmware comes from the DECODED dump, not a literal `snapshot.get(
    # "firmware")` lookup, which would silently read "" for every export.
    snap = _snapshot("has firmware")
    snap["ch16_cc"] = {"102": 8, "103": 28}  # hi=8, lo=28 -> 1052 -> "10.52"
    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'fw.db'}")
    db.record(Observation(Source.SCAN, "has firmware", (30, 0), snapshot=snap))

    out_dir = tmp_path / "presets"
    export_to(db, out_dir)

    index = json.loads((out_dir / "index.json").read_text())
    assert index["firmware"] == "10.52"


def test_is_current_true_right_after_export(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)

    assert is_current(tmp_db, out_dir) is True


def test_is_current_false_when_a_file_is_stale(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)
    (out_dir / "30-000.json").write_text('{"preset_name": "stale"}')

    assert is_current(tmp_db, out_dir) is False


def test_is_current_false_when_a_file_is_missing(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)
    (out_dir / "30-001.json").unlink()

    assert is_current(tmp_db, out_dir) is False


# ── Findings 1+2+3: a partial export must not truncate the index, and the
# directory/index/database must never be able to silently disagree ─────────


def test_partial_export_leaves_index_covering_the_full_library(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)  # full export first — both presets on disk

    export_to(tmp_db, out_dir, bank=30, program=1)  # then a spot-check

    index = json.loads((out_dir / "index.json").read_text())
    files = {entry["file"] for entry in index["presets"]}
    assert files == {"30-000.json", "30-001.json"}, (
        "a partial --bank/--program export must not truncate index.json down "
        "to just the one preset it wrote — the other files are still there"
    )


def test_is_current_false_when_an_orphaned_file_exists(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)
    # A file that no current candidate corresponds to — e.g. left behind
    # after a slot was rescanned as empty or reconciled away.
    (out_dir / "31-099.json").write_text(json.dumps({"preset_name": "orphan"}))

    assert is_current(tmp_db, out_dir) is False


def test_full_export_prunes_an_orphaned_file(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)
    orphan = out_dir / "31-099.json"
    orphan.write_text(json.dumps({"preset_name": "orphan"}))

    export_to(tmp_db, out_dir)  # full, unfiltered — prunes

    assert not orphan.exists()
    assert is_current(tmp_db, out_dir) is True


def test_partial_export_does_not_prune_an_orphaned_file(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)
    orphan = out_dir / "31-099.json"
    orphan.write_text(json.dumps({"preset_name": "orphan"}))

    export_to(tmp_db, out_dir, bank=30, program=1)  # filtered — must not prune

    assert orphan.exists(), (
        "a --bank/--program export touching one of ~610 files must never "
        "delete the others"
    )


# ── Safety finding: a full export must never wipe out_dir when the
# candidate set is empty, and must never touch a file that doesn't even
# look like an archive filename ──────────────────────────────────────────


def test_full_export_with_zero_candidates_does_not_delete_existing_files(tmp_path):
    # An empty database — e.g. PresetDatabase.load() silently resolving to
    # a fresh, empty database, exactly what happens in a git worktree — must
    # never be read as "the library is genuinely empty, delete everything".
    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'empty.db'}")
    out_dir = tmp_path / "presets"
    out_dir.mkdir(parents=True)
    preexisting = out_dir / "30-000.json"
    preexisting.write_text(json.dumps({"preset_name": "should survive"}))

    export_to(db, out_dir)  # full, unfiltered — zero candidates

    assert preexisting.exists(), (
        "a full export against a database with zero candidates must never "
        "prune out_dir — that's what an unreachable database looks like, "
        "not a genuinely empty library"
    )


def test_full_export_does_not_prune_a_file_that_does_not_look_like_an_archive(
    tmp_db, tmp_path,
):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)  # real candidates now on disk
    stray = out_dir / "not-a-preset.json"
    stray.write_text(json.dumps({"unrelated": True}))
    unpadded = out_dir / "30-5.json"  # missing zero-padding — not _filename()'s format
    unpadded.write_text(json.dumps({"unrelated": True}))

    export_to(tmp_db, out_dir)  # full, unfiltered

    assert stray.exists(), (
        "a file whose name doesn't match the archive filename pattern must "
        "never be considered for deletion, regardless of candidates"
    )
    assert unpadded.exists(), (
        "a file whose name doesn't match the archive filename pattern must "
        "never be considered for deletion, regardless of candidates"
    )


def test_is_current_false_when_index_is_missing(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)
    (out_dir / "index.json").unlink()

    assert is_current(tmp_db, out_dir) is False


def test_is_current_false_when_index_content_has_drifted(tmp_db, tmp_path):
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)
    index = json.loads((out_dir / "index.json").read_text())
    index["presets"][0]["name"] = "tampered"
    (out_dir / "index.json").write_text(json.dumps(index))

    assert is_current(tmp_db, out_dir) is False


def test_is_current_true_when_only_exported_at_differs(tmp_db, tmp_path):
    # index.json's own exported_at timestamp is EXPECTED to differ on every
    # run — that alone must not count as drift.
    out_dir = tmp_path / "presets"
    export_to(tmp_db, out_dir)
    index = json.loads((out_dir / "index.json").read_text())
    index["exported_at"] = "1999-01-01T00:00:00+00:00"
    (out_dir / "index.json").write_text(json.dumps(index))

    assert is_current(tmp_db, out_dir) is True
