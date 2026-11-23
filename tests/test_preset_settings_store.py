################################################################################
# test_preset_settings_store.py — the owner's saved settings, as the store
# keeps them.
#
# A saved setting is OURS the way a star is: nothing on the instrument holds it,
# a scan must never write over it, and it goes out in the export and comes back
# in the import. These tests are about that ownership. What a setting's `state`
# CONTAINS is a later task's business, so the store is only ever handed an
# opaque dict here and asked to give back the same one.
################################################################################

import json
import sqlite3

import pytest
from sqlalchemy import create_engine, inspect, text

from osmose.store.presets import (
    Observation,
    PresetDatabase,
    SettingRow,
    Source,
)

STATE = {"values": {"40": 12, "9": 3}, "cells": {"13,13": 64}}
OTHER = {"values": {"40": 99}, "cells": {}}


def placed(db, bank=30, program=7, name="alenvers"):
    db.record(Observation(Source.SCAN, name, (bank, program)))
    return db


@pytest.fixture
def db(tmp_path):
    return placed(PresetDatabase(url=f"sqlite:///{tmp_path / 'settings.db'}"))


# ── The migration ────────────────────────────────────────────────────────────

def test_migration_0009_adds_the_table_to_a_populated_database(tmp_path):
    from alembic import command
    from alembic.config import Config

    from osmose.store import schema

    path = tmp_path / "at0008.db"
    engine = create_engine(f"sqlite:///{path}")
    config = Config()
    config.set_main_option("script_location", str(schema.MIGRATIONS))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0008")
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO presets (bank, program, name, author, tags, macros,"
            " slider_macro, favourite) VALUES (30, 7, 'alenvers', 'E.E',"
            " '[]', '[]', NULL, 1)"))
    assert not inspect(engine).has_table("preset_settings")
    engine.dispose()

    store = PresetDatabase(url=f"sqlite:///{path}")

    assert store.trustworthy
    connection = sqlite3.connect(path)
    try:
        assert connection.execute(
            "SELECT name, favourite FROM presets").fetchall() == [("alenvers", 1)]
        assert connection.execute(
            "SELECT name FROM sqlite_master WHERE name='uq_setting_name'"
        ).fetchone() is not None
        assert connection.execute("SELECT version_num FROM alembic_version"
                                  ).fetchone()[0] >= "0009"
    finally:
        connection.close()
    assert store.save_setting(30, 7, "bright", STATE) is not None


# ── Saving, listing ──────────────────────────────────────────────────────────

def test_save_then_list(db):
    saved = db.save_setting(30, 7, "bright", STATE)

    assert isinstance(saved, SettingRow)
    assert (saved.bank, saved.program, saved.name) == (30, 7, "bright")
    assert saved.state == STATE
    assert saved.updated_at
    assert db.settings_for(30, 7) == [saved]
    assert db.setting(saved.id) == saved
    assert db.all_settings() == [saved]


def test_settings_are_listed_by_lowercased_name(db):
    for name in ("Zed", "alpha", "Beta"):
        db.save_setting(30, 7, name, STATE)
    assert [s.name for s in db.settings_for(30, 7)] == ["alpha", "Beta", "Zed"]


def test_settings_for_another_slot_are_not_listed(db):
    placed(db, 31, 8, "other")
    db.save_setting(31, 8, "elsewhere", STATE)
    assert db.settings_for(30, 7) == []
    assert [s.name for s in db.all_settings()] == ["elsewhere"]


def test_the_name_is_trimmed(db):
    assert db.save_setting(30, 7, "  bright  ", STATE).name == "bright"


def test_an_empty_name_is_refused(db):
    with pytest.raises(ValueError):
        db.save_setting(30, 7, "   ", STATE)


def test_saving_an_existing_name_in_another_case_overwrites(db):
    """Review Focus 4. The unique index is on lower(name), so the second save
    must be an UPDATE of the first row and never an IntegrityError."""
    first = db.save_setting(30, 7, "Bright", STATE)
    second = db.save_setting(30, 7, "bright", OTHER)

    assert len(db.settings_for(30, 7)) == 1
    assert second.id == first.id
    assert db.settings_for(30, 7)[0].state == OTHER


def test_save_on_an_unplaced_slot_returns_None(db):
    assert db.save_setting(31, 99, "nothing here", STATE) is None
    assert db.all_settings() == []


def test_save_on_a_slot_scanned_empty_returns_None(db):
    db.record(Observation(Source.SCAN, None, (31, 5)))
    assert db.save_setting(31, 5, "nothing here", STATE) is None


def test_the_state_comes_back_as_it_went_in(db):
    """Nothing here interprets it — not even the string keys JSON forces."""
    state = {"a": [1, 2, {"b": None}], "9": 3.5, "flag": True}
    saved = db.save_setting(30, 7, "odd", state)
    assert db.setting(saved.id).state == state


# ── Renaming, deleting ───────────────────────────────────────────────────────

def test_rename(db):
    saved = db.save_setting(30, 7, "bright", STATE)
    assert db.rename_setting(saved.id, "brighter") is True
    assert db.setting(saved.id).name == "brighter"
    assert db.setting(saved.id).state == STATE


def test_rename_may_change_only_the_case(db):
    saved = db.save_setting(30, 7, "bright", STATE)
    assert db.rename_setting(saved.id, "BRIGHT") is True
    assert db.setting(saved.id).name == "BRIGHT"


def test_rename_refuses_a_clash(db):
    one = db.save_setting(30, 7, "one", STATE)
    db.save_setting(30, 7, "two", OTHER)

    assert db.rename_setting(one.id, "TWO") is False
    assert db.setting(one.id).name == "one"


def test_the_same_name_may_live_on_two_presets(db):
    placed(db, 31, 8, "other")
    db.save_setting(30, 7, "bright", STATE)
    assert db.save_setting(31, 8, "bright", OTHER) is not None
    assert len(db.all_settings()) == 2


def test_rename_of_a_missing_setting_is_False(db):
    assert db.rename_setting(12345, "x") is False


def test_delete(db):
    saved = db.save_setting(30, 7, "bright", STATE)
    assert db.delete_setting(saved.id) is True
    assert db.setting(saved.id) is None
    assert db.settings_for(30, 7) == []
    assert db.delete_setting(saved.id) is False


# ── Ownership: nothing the instrument says touches a setting ─────────────────

def test_a_record_never_touches_settings(db):
    saved = db.save_setting(30, 7, "bright", STATE)

    db.record(Observation(Source.SCAN, "alenvers", (30, 7), author="E.E",
                          tags=("CL",), macros=("a", "b")))
    db.record(Observation(Source.SCAN, "alenvers", (30, 7)))

    assert db.settings_for(30, 7) == [saved]


def test_a_rescan_that_renames_the_slot_keeps_its_settings(db):
    """The slot is the identity and the row is updated in place, so the setting
    follows the slot."""
    saved = db.save_setting(30, 7, "bright", STATE)
    db.record(Observation(Source.SCAN, "a different name", (30, 7)))
    assert db.settings_for(30, 7) == [saved]


def test_a_setting_whose_preset_row_has_gone_is_not_listed(db):
    """Review Focus 3. Foreign keys are not enforced here, so the row is
    removed behind the store's back and the setting is left dangling."""
    db.save_setting(30, 7, "bright", STATE)
    connection = sqlite3.connect(db.url.removeprefix("sqlite:///"))
    connection.execute("DELETE FROM presets")
    connection.commit()
    connection.close()

    assert db.settings_for(30, 7) == []
    assert db.all_settings() == []


# ── The export ───────────────────────────────────────────────────────────────

def test_export_import_export_round_trips_settings(db, tmp_path):
    db.save_setting(30, 7, "bright", STATE)
    db.save_setting(30, 7, "dark", OTHER)
    placed(db, 31, 8, "other")
    db.save_setting(31, 8, "bright", OTHER)

    first = tmp_path / "first.json"
    db.export_json(first)
    payload = json.loads(first.read_text())
    assert sorted(payload["settings"],
                  key=lambda s: (s["bank"], s["program"], s["name"])) == [
        {"bank": 30, "program": 7, "name": "bright", "state": STATE},
        {"bank": 30, "program": 7, "name": "dark", "state": OTHER},
        {"bank": 31, "program": 8, "name": "bright", "state": OTHER}]

    fresh = PresetDatabase(url=f"sqlite:///{tmp_path / 'fresh.db'}")
    fresh.import_json(first)
    second = tmp_path / "second.json"
    fresh.export_json(second)

    assert second.read_text() == first.read_text()
    assert [s.state for s in fresh.settings_for(30, 7)] == [STATE, OTHER]


def test_the_export_has_a_settings_list_even_when_there_are_none(db, tmp_path):
    path = tmp_path / "out.json"
    db.export_json(path)
    assert json.loads(path.read_text())["settings"] == []


def test_import_of_an_old_export_without_settings_still_works(db, tmp_path):
    path = tmp_path / "old.json"
    db.export_json(path)
    payload = json.loads(path.read_text())
    del payload["settings"]
    path.write_text(json.dumps(payload))

    fresh = PresetDatabase(url=f"sqlite:///{tmp_path / 'fresh.db'}")
    assert fresh.import_json(path) == 1
    assert fresh.all_settings() == []


def test_import_skips_a_setting_for_an_unknown_slot(db, tmp_path):
    """Review Focus 3, on the way in: an import onto a database that does not
    hold the slot keeps nothing for it, and says so rather than raising."""
    db.save_setting(30, 7, "bright", STATE)
    path = tmp_path / "out.json"
    db.export_json(path)
    payload = json.loads(path.read_text())
    payload["settings"].append(
        {"bank": 34, "program": 120, "name": "ghost", "state": STATE})
    payload["settings"].append(
        {"bank": 30, "program": 7, "name": "", "state": STATE})
    path.write_text(json.dumps(payload))

    fresh = PresetDatabase(url=f"sqlite:///{tmp_path / 'fresh.db'}")
    fresh.import_json(path)

    assert [s.name for s in fresh.all_settings()] == ["bright"]


def test_importing_twice_does_not_duplicate_settings(db, tmp_path):
    db.save_setting(30, 7, "bright", STATE)
    path = tmp_path / "out.json"
    db.export_json(path)

    fresh = PresetDatabase(url=f"sqlite:///{tmp_path / 'fresh.db'}")
    fresh.import_json(path)
    fresh.import_json(path)

    assert len(fresh.all_settings()) == 1


# ── Case-folding must be SQLite's, on both sides of the comparison ───────────
# The unique index is on SQLite's lower(), which folds ASCII only; Python's
# str.lower() folds Unicode. Comparing lower(column) to name.lower() therefore
# misses a row for a name with a non-ASCII capital, and the insert that
# follows trips the index. Each test below used to raise IntegrityError.

def test_saving_a_non_ASCII_capital_name_twice_overwrites(db):
    first = db.save_setting(30, 7, "Étude", STATE)
    second = db.save_setting(30, 7, "Étude", OTHER)

    assert second.id == first.id
    assert [s.state for s in db.settings_for(30, 7)] == [OTHER]


def test_rename_refuses_a_clash_on_a_non_ASCII_capital_name(db):
    db.save_setting(30, 7, "Étude", STATE)
    other = db.save_setting(30, 7, "plain", OTHER)

    assert db.rename_setting(other.id, "Étude") is False
    assert db.setting(other.id).name == "plain"


def test_importing_a_non_ASCII_capital_name_twice_does_not_raise(db, tmp_path):
    db.save_setting(30, 7, "Étude", STATE)
    path = tmp_path / "out.json"
    db.export_json(path)

    fresh = PresetDatabase(url=f"sqlite:///{tmp_path / 'fresh.db'}")
    fresh.import_json(path)
    fresh.import_json(path)

    assert [s.name for s in fresh.all_settings()] == ["Étude"]
