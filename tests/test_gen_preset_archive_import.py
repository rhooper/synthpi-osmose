################################################################################
# test_gen_preset_archive_import.py — export_to() -> import_from() ->
# export_to() round trips to the SAME files. No hardware: the fixture is a
# real, previously-captured config dump (with formulas), decoded once and
# recorded like any real capture would be.
#
# WHY THIS FILE EXISTS. A first pass at import_from() passed dump.formulas
# (wire-id keyed: {selector: {poke_id: value}}) straight through as
# Observation.formulas, which _store_formulas silently stored in the WRONG
# shape — every re-exported formula came back with empty "macros"/"config"
# — and a second bug (macro_lsb never reconstructed at all) only showed up
# once the first was fixed. Neither was caught by a schema check or a type
# checker; only a real round trip against real data caught either. This
# file is that round trip, kept small and fast instead of needing the full
# 609-preset library the bugs were actually found against.
################################################################################

import dataclasses
import json
import sys
from pathlib import Path

import mido
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from gen_preset_archive import export_to, import_from  # noqa: E402

from osmose.core.observations import (  # noqa: E402
    RecordInstruction,
    observation_from_dump,
)
from osmose.store.presets import (  # noqa: E402
    PresetDatabase,
    RawCapture,
    Source,
)
from osmose.wire.dump import (  # noqa: E402
    decode,
    formula_config,
    formula_macros,
)

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def captured_db(tmp_path):
    """A database holding ONE real, formula-bearing capture — the same
    fixture test_capture_script.py's own `config_burst` reads, recorded the
    way a genuine capture_raw.py capture_slot() run would: snapshot AND raw
    bytes both set, formulas carried on the Observation ALREADY
    englishified via formula_config()/formula_macros() — `dump.formulas`
    itself is wire-id keyed and passing it straight through is exactly the
    bug this file exists to catch; a first draft of this very fixture did
    that by mistake, and test_round_trip_preserves_formula_macros_and_config's
    own precondition check is what caught it."""
    triples = json.loads(
        (FIXTURES / "config-dump-beta-formulas.json").read_text())
    messages = [mido.Message.from_bytes(bytes(t)) for t in triples]
    dump = decode(messages)
    assert dump.formulas, "fixture must carry at least one formula, or this test proves nothing"
    formulas = {selector: {"macros": formula_macros(block),
                           "config": formula_config(block)}
               for selector, block in dump.formulas.items()}

    obs = observation_from_dump(
        dump, RecordInstruction(source=Source.SCAN, slot=(30, 7), clean=True))
    raw_bytes = b"".join(bytes(m.bytes()) for m in messages)
    obs = dataclasses.replace(
        obs, raw=RawCapture(data=raw_bytes, messages=len(messages),
                            streams=tuple(sorted(dump.streams_seen)), bursts=1),
        raw_authoritative=True, formulas=formulas)

    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'source.db'}")
    db.record(obs)
    return db


def test_import_from_rebuilds_every_eligible_preset(captured_db, tmp_path):
    export_to(captured_db, tmp_path / "archive")

    fresh = PresetDatabase(url=f"sqlite:///{tmp_path / 'fresh.db'}")
    stats = import_from(tmp_path / "archive", fresh)

    assert stats == {"imported": 1, "no_raw": 0, "no_name": 0}


def test_round_trip_export_import_export_is_byte_identical(captured_db, tmp_path):
    """The actual finding: export, import into a FRESH database, export
    again — every field except captured_at (which legitimately differs,
    since the import genuinely happens at a different time) must match."""
    export_to(captured_db, tmp_path / "original")

    fresh = PresetDatabase(url=f"sqlite:///{tmp_path / 'fresh.db'}")
    import_from(tmp_path / "original", fresh)
    export_to(fresh, tmp_path / "roundtrip")

    original = json.loads((tmp_path / "original" / "30-007.json").read_text())
    roundtrip = json.loads((tmp_path / "roundtrip" / "30-007.json").read_text())
    original.pop("captured_at", None)
    roundtrip.pop("captured_at", None)
    assert original == roundtrip


def test_round_trip_preserves_formula_macros_and_config(captured_db, tmp_path):
    """Pins the FIRST bug directly: a formula's macros/config must survive
    the round trip with real content, not come back as {} — which is what
    passing dump.formulas' wire-id shape straight through used to do,
    silently, with no error and no empty-collection warning either."""
    export_to(captured_db, tmp_path / "original")
    original = json.loads((tmp_path / "original" / "30-007.json").read_text())
    a_formula = next(iter(original["formulas"].values()))
    assert a_formula["config"] or a_formula["macros"], (
        "fixture's own formula must carry real content, or this test proves nothing")

    fresh = PresetDatabase(url=f"sqlite:///{tmp_path / 'fresh.db'}")
    import_from(tmp_path / "original", fresh)
    export_to(fresh, tmp_path / "roundtrip")

    roundtrip = json.loads((tmp_path / "roundtrip" / "30-007.json").read_text())
    assert roundtrip["formulas"] == original["formulas"]


def test_round_trip_preserves_macro_lsb(captured_db, tmp_path):
    """Pins the SECOND bug directly: macro_lsb was never reconstructed at
    all in an early version of _dump_from_archive, so every fraction came
    back as {} regardless of what the original snapshot held."""
    export_to(captured_db, tmp_path / "original")
    original = json.loads((tmp_path / "original" / "30-007.json").read_text())

    fresh = PresetDatabase(url=f"sqlite:///{tmp_path / 'fresh.db'}")
    import_from(tmp_path / "original", fresh)
    export_to(fresh, tmp_path / "roundtrip")

    roundtrip = json.loads((tmp_path / "roundtrip" / "30-007.json").read_text())
    assert roundtrip["macro_lsb"] == original["macro_lsb"]


def test_import_skips_an_entry_with_no_raw_capture(tmp_path):
    """no_raw is a REFUSAL, not a guess — an archive entry written before a
    raw capture existed for that slot must not be silently imported from
    its own already-decoded fields (see the module docstring's own
    reasoning for why import, unlike the render scripts, does not fall
    back)."""
    archive = tmp_path / "archive"
    archive.mkdir()
    (archive / "30-000.json").write_text(json.dumps({
        "preset_name": "no raw here", "bank": 30, "program": 0,
        "config": {}, "cells": [], "macros": {}, "ch1_cc": {}, "ch16_cc": {},
        "macro_lsb": {}, "streams_seen": [], "complete": True,
        "message_count": 0,
    }))

    fresh = PresetDatabase(url=f"sqlite:///{tmp_path / 'fresh.db'}")
    stats = import_from(archive, fresh)

    assert stats == {"imported": 0, "no_raw": 1, "no_name": 0}


def test_import_skips_index_json(captured_db, tmp_path):
    export_to(captured_db, tmp_path / "archive")
    assert (tmp_path / "archive" / "index.json").exists()

    fresh = PresetDatabase(url=f"sqlite:///{tmp_path / 'fresh.db'}")
    stats = import_from(tmp_path / "archive", fresh)

    assert stats["imported"] == 1  # not 2 — index.json was not treated as a preset
