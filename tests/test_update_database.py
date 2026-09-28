################################################################################
# test_update_database.py — the capture+archive wrapper, no hardware needed.
#
# capture_raw.run() is monkeypatched out entirely: this file's job is to
# prove update_database.py wires the archive write onto the capture loop
# correctly, not to re-prove capture_raw.py's own hardware behaviour (that's
# test_capture_raw.py / test_capture_script.py's job) or gen_preset_archive's
# own export correctness (test_gen_preset_archive.py's job).
################################################################################

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import capture_raw  # noqa: E402
import update_database  # noqa: E402

from osmose.store.presets import (  # noqa: E402
    Observation,
    PresetDatabase,
    Source,
)


def _snapshot(preset_name: str) -> dict:
    return {
        "preset_name": preset_name, "control_text": "", "matrix": {}, "formula": {},
        "formulas": {}, "cells": {}, "ch1_cc": {}, "ch16_cc": {}, "macro_lsb": {},
        "macros": {}, "streams": [], "complete": True, "messages": 500,
    }


@pytest.fixture
def tmp_db(tmp_path):
    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'update.db'}")
    db.record(Observation(Source.SCAN, "one", (30, 0), snapshot=_snapshot("one")))
    return db


def test_run_exports_up_front_before_any_capture(monkeypatch, tmp_db, tmp_path):
    """The catch-up export: presets/ reflects the database's CURRENT state
    before a single MIDI byte would move, so a run that captures nothing —
    or crashes before its first slot — still leaves the archive current."""
    monkeypatch.setattr(update_database, "PresetDatabase",
                        type("_", (), {"load": staticmethod(lambda: tmp_db)}))
    monkeypatch.setattr(capture_raw, "run", lambda args, on_slot=None: 0)

    out_dir = tmp_path / "presets"
    args = type("Args", (), {"out": str(out_dir)})()
    result = update_database.cmd_run(args)

    assert result == 0
    assert (out_dir / "30-000.json").exists()
    assert json.loads((out_dir / "30-000.json").read_text())["preset_name"] == "one"


def test_run_exports_again_after_each_slot_via_on_slot(monkeypatch, tmp_db, tmp_path):
    """The hook that makes this 'one sweep' rather than 'capture, then a
    second forgettable export step': a preset added to the database AFTER
    the catch-up export but BEFORE capture_raw.run() (faked here) invokes
    on_slot for it must still land on disk by the time cmd_run returns."""
    monkeypatch.setattr(update_database, "PresetDatabase",
                        type("_", (), {"load": staticmethod(lambda: tmp_db)}))

    def fake_run(args, on_slot=None):
        # Simulate walk() discovering and capturing a SECOND preset that
        # did not exist at catch-up time.
        tmp_db.record(Observation(Source.SCAN, "two", (30, 1),
                                  snapshot=_snapshot("two")))
        on_slot(30, 1, "stored", "detail")
        return 0

    monkeypatch.setattr(capture_raw, "run", fake_run)

    out_dir = tmp_path / "presets"
    args = type("Args", (), {"out": str(out_dir)})()
    update_database.cmd_run(args)

    assert (out_dir / "30-000.json").exists()  # the catch-up export
    assert (out_dir / "30-001.json").exists()  # written by the on_slot hook
    assert json.loads((out_dir / "30-001.json").read_text())["preset_name"] == "two"


def test_run_passes_args_through_to_capture_raw_unchanged(monkeypatch, tmp_db, tmp_path):
    """update_database.py adds no new capture-side behaviour — the SAME
    args namespace capture_raw.py's own CLI would build reaches its run()
    untouched, only with on_slot attached."""
    monkeypatch.setattr(update_database, "PresetDatabase",
                        type("_", (), {"load": staticmethod(lambda: tmp_db)}))

    seen = {}

    def fake_run(args, on_slot=None):
        seen["banks"] = args.banks
        seen["limit"] = args.limit
        seen["on_slot_given"] = on_slot is not None
        return 0

    monkeypatch.setattr(capture_raw, "run", fake_run)

    args = type("Args", (), {"out": str(tmp_path / "presets"),
                             "banks": "30,31", "limit": 5})()
    update_database.cmd_run(args)

    assert seen == {"banks": "30,31", "limit": 5, "on_slot_given": True}


def test_report_combines_capture_health_and_archive_status(monkeypatch, tmp_db, capsys):
    monkeypatch.setattr(update_database, "PresetDatabase",
                        type("_", (), {"load": staticmethod(lambda: tmp_db)}))

    result = update_database.cmd_report(type("Args", (), {})())

    assert result == 0
    out = capsys.readouterr().out
    assert "raw captures" in out          # capture_raw.report_health()
    assert "archive-eligible" in out      # gen_preset_archive.report()
