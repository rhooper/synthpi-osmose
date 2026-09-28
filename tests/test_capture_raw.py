################################################################################
# test_capture_raw.py — the formula-selection helpers, no hardware needed.
#
# capture_raw.py's Link class needs a real MIDI port to construct, so most of
# this file tests only the pure functions: formulas_used() and
# missing_formulas(). chase_formulas() is also pure ENOUGH to test here — it
# takes a Link but only ever calls methods on it, so a MagicMock stands in.
# capture_slot()'s own integration of chase_formulas() (Task 3) needs real
# hardware and is NOT unit-tested here — see that task's own step for how
# it's verified.
################################################################################

import sys
from pathlib import Path
from unittest.mock import MagicMock

import mido

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import capture_raw  # noqa: E402
from capture_raw import (  # noqa: E402
    chase_formulas,
    formulas_used,
    missing_formulas,
    walk,
)

from osmose.store.presets import (  # noqa: E402
    Observation,
    PresetDatabase,
    Source,
)
from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import Cell  # noqa: E402


def test_formulas_used_finds_every_distinct_formula_selector():
    cells = {
        (0, 0): Cell(value=1),    # formula A
        (0, 1): Cell(value=5),    # formula E
        (1, 0): Cell(value=1),    # formula A again — must not duplicate
        (1, 1): Cell(value=50),   # a constant, not a formula
        (2, 0): Cell(value=0),    # no connection
    }
    assert formulas_used(cells) == [1, 5]


def test_formulas_used_empty_cells_means_no_formulas():
    assert formulas_used({}) == []


def test_missing_formulas_skips_what_the_database_already_holds(tmp_path):
    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'missing.db'}")
    db.record(Observation(
        Source.FORMULA_READ, "formula test", (30, 50),
        snapshot={"preset_name": "formula test"},
        formulas={1: {"macros": {"X": 0, "Y": 0, "Z": 0}, "config": {}}}))

    assert missing_formulas(db, 30, 50, [1, 5, 12]) == [5, 12]


def test_missing_formulas_with_nothing_stored_wants_everything(tmp_path):
    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'missing_empty.db'}")
    assert missing_formulas(db, 30, 51, [1, 5, 12]) == [1, 5, 12]


def formula_wire_answer(selector, *, note=38, value=2):
    """A minimal, decodable chase answer for ONE formula — `ccFormSel`
    (selector) + one stream-19 poke + terminator. Built via the real wire
    helpers rather than hand-rolled bytes, so a test using this breaks
    (loudly) if the wire encoding ever changes instead of silently testing
    nothing. VERIFIED against a live `decode()` call for selectors 1 and 5
    (see the fix-round-2 report): the `ccFormSel` message is what
    attributes the stream-19 poke that follows to THIS selector — leave it
    out and `dump.formulas` comes back empty, which is exactly the bug an
    earlier draft of this fixture had (see git history on this file)."""
    return [
        list(haken.control(haken.CC.FORM_SEL, selector,
                           channel=haken.CH_CONFIG).bytes()),  # ccFormSel(selector)
        list(haken.control(haken.CC.STREAM, 19,
                           channel=haken.CH_CONFIG).bytes()),  # s_Form_Poke
        list(mido.Message("polytouch", channel=haken.CH_CONFIG,
                          note=note, value=value).bytes()),  # idFormOp
        list(haken.control(haken.CC.STREAM, 127,
                           channel=haken.CH_CONFIG).bytes()),  # s_StreamEnd
        list(mido.Message("program_change", channel=haken.CH_CONFIG,
                          program=0).bytes()),  # terminator
    ]


def test_chase_formulas_asks_every_referenced_formula_every_time():
    """UNCONDITIONAL — CRITICAL 1's OWN FIX. `chase_formulas` takes no
    database and asks for every DISTINCT formula the cells reference on
    EVERY call, never gated on what a database already holds — the
    predecessor of this test proved the OPPOSITE (asked only what a
    `missing_formulas` check found missing), which combined with
    `capture_slot`'s unconditional `raw_authoritative=True` is what
    silently shrank an already-rich capture on a second visit: confirmed
    live, fixed 2026-08-12. There is no "missing" for this function to ask
    about any more — WHETHER a slot is visited at all is `needs_capture`'s
    question, asked once before any recall; once a slot IS being visited,
    every formula its cells reference is asked, full stop."""
    cells = {(0, 0): Cell(value=1), (0, 1): Cell(value=5)}

    link = MagicMock()
    formula_1_answer = formula_wire_answer(1)
    formula_5_answer = formula_wire_answer(5)
    # formulas_used() returns selectors SORTED, so the chase visits 1 then
    # 5 — side_effect answers them in that same order.
    link.collect.side_effect = [formula_1_answer, formula_5_answer]

    raw_messages, formulas_found = chase_formulas(link, cells, base_raw=[])

    assert link.ask_formula.call_count == 2
    assert [call.args[0] for call in link.ask_formula.call_args_list] == [1, 5]
    assert formulas_found.keys() == {1, 5}
    assert raw_messages == formula_1_answer + formula_5_answer


def test_chase_formulas_skips_a_formula_that_gets_no_answer():
    """Not fatal to the slot, not retried — matching `scan_formulas.py`'s
    own `read_one_formula` behaviour. An empty `collect()` (no stream-19
    answer at all) means that one selector contributes nothing to either
    return value, and the chase moves on to the next."""
    cells = {(0, 0): Cell(value=1), (0, 1): Cell(value=5)}

    link = MagicMock()
    formula_5_answer = formula_wire_answer(5)
    link.collect.side_effect = [[], formula_5_answer]   # formula 1: silence

    raw_messages, formulas_found = chase_formulas(link, cells, base_raw=[])

    assert link.ask_formula.call_count == 2
    assert formulas_found.keys() == {5}
    assert raw_messages == formula_5_answer


def _fake_db():
    """A stand-in db whose only real job in these tests is answering
    `report_health()`'s call at the end of `walk()` — real numbers, since a
    bare MagicMock fails `f'{h[...]:.2f}'` formatting outright."""
    db = MagicMock()
    db.health.return_value = {
        "presets": 1, "snapshots": 1, "snapshot_bytes": 100,
        "stubs": 0, "doubled": 0, "captures": 1, "raw_messages": 10,
        "raw_bytes": 100,
    }
    return db


def test_walk_calls_on_slot_for_every_genuine_capture(monkeypatch):
    """update_database.py's whole seam onto this loop: `on_slot` fires once
    per slot capture_slot() actually completed ("stored" or "kept"), in
    order, with (bank, program, verdict, detail) — so a caller composing an
    archive write onto the capture loop never needs to duplicate it."""
    verdicts = iter([("stored", "one"), ("kept", "two")])
    monkeypatch.setattr(capture_raw, "capture_slot",
                        lambda link, db, bank, program, refresh: next(verdicts))

    calls = []
    result = walk(MagicMock(), _fake_db(), [(30, 0), (30, 1)],
                  args=type("Args", (), {"refresh": False})(),
                  on_slot=lambda *a: calls.append(a))

    assert result == 0
    assert calls == [(30, 0, "stored", "one"), (30, 1, "kept", "two")]


def test_walk_does_not_call_on_slot_for_a_trouble_verdict(monkeypatch):
    """A slot that could not be captured cleanly recorded nothing new — an
    on_slot caller archiving the result would just be rewriting the same
    file for no reason, so trouble verdicts are excluded on purpose."""
    monkeypatch.setattr(capture_raw, "capture_slot",
                        lambda link, db, bank, program, refresh:
                        ("refused", "device busy"))

    calls = []
    result = walk(MagicMock(), _fake_db(), [(30, 0)],
                  args=type("Args", (), {"refresh": False})(),
                  on_slot=lambda *a: calls.append(a))

    assert result == 1  # trouble present
    assert calls == []


def test_walk_with_no_on_slot_behaves_exactly_as_before(monkeypatch):
    """The default (every caller before update_database.py existed,
    including capture_raw.py's own CLI) must see no behavioural change."""
    monkeypatch.setattr(capture_raw, "capture_slot",
                        lambda link, db, bank, program, refresh:
                        ("stored", "detail"))

    result = walk(MagicMock(), _fake_db(), [(30, 0)],
                  args=type("Args", (), {"refresh": False})())

    assert result == 0
