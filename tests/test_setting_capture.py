################################################################################
# test_setting_capture.py — what the engine says it HOLDS as a setting, and
# the save that files it.
#
# Capturing sends NOTHING: every test below that reads a capture also asserts
# the wire stayed quiet where it could have been disturbed. What a captured
# state is APPLIED as is a later task's business; this file is only about the
# four things it is built from (knobs, cells, config, formulas), the JSON they
# travel in, and the two ways a formula edit is forgotten — a recall, and a
# preset change the instrument made on its own front panel.
################################################################################

import pytest

from osmose.core import events as ev
from osmose.core.setting_state import SettingState
from osmose.store.presets import PresetDatabase
from osmose.wire.dump import Cell

from .test_engine import Panel, announcement_messages, config_messages, known
from .test_formula_editor import read_the_block
from .test_formula_read import FORMULA_SELECTOR, LOADED


@pytest.fixture
def panel(param_map, tmp_path):
    store = PresetDatabase(f"sqlite:///{tmp_path / 's.db'}")
    known(store, 30, 7, LOADED)
    built = Panel(param_map, store=store)
    built.deliver(config_messages(LOADED))
    built.advance(1.0)
    built.seen.clear()
    built.wire.sent.clear()
    yield built
    built.engine.close()


@pytest.fixture
def unplaced(param_map, tmp_path):
    """The same preset loaded, but the library has no row for it — which is
    what a preset reached from the instrument's own front panel looks like."""
    built = Panel(param_map,
                  store=PresetDatabase(f"sqlite:///{tmp_path / 'u.db'}"))
    built.deliver(config_messages(LOADED))
    built.advance(1.0)
    built.seen.clear()
    yield built
    built.engine.close()


# ── The state, and the JSON it travels in ────────────────────────────────────

def test_round_trip_json():
    state = SettingState(
        knobs={"macro_1": 12345, "mono_switch": 8},
        cells={(13, 28): Cell(value=49, muted=True, dec_hi=20, dec_lo=5),
               (14, 28): Cell(value=3)},
        config={40: 12, 75: 3},
        formulas={5: {38: 2, 40: 7}, 44: {38: 1}})

    wire = state.to_json()

    assert wire["v"] == 1
    assert all(isinstance(key, str) for key in wire["cells"])
    assert all(isinstance(key, str) for key in wire["config"])
    assert all(isinstance(key, str) for key in wire["formulas"])
    assert SettingState.from_json(wire) == state


def test_from_json_refuses_a_version_it_does_not_know():
    with pytest.raises(ValueError):
        SettingState.from_json({"v": 2, "knobs": {}})
    with pytest.raises(ValueError):
        SettingState.from_json({})


# ── What a capture contains ──────────────────────────────────────────────────

def test_capture_excludes_instrument_scope(panel):
    panel.engine.set_value("headphone_level", 10)
    panel.engine.set_value("mono_switch", 5)

    knobs = panel.engine.capture_setting().knobs

    assert "headphone_level" not in knobs
    assert knobs["mono_switch"] == 5


def test_capture_includes_a_14_bit_macro_at_14_bits(panel):
    panel.engine.set_value("macro_1", 12345)

    assert panel.engine.capture_setting().knobs["macro_1"] == 12345


def test_capture_includes_a_pending_cell_edit(panel):
    panel.engine.set_cell_value(13, 13, 46)

    cells = panel.engine.capture_setting().cells

    assert cells[(13, 13)].value == 46


def test_capture_carries_the_config_the_editor_can_write(panel):
    from osmose.core import config_fields

    editable = min(config_fields.EDITABLE_CONFIG_IDS)
    panel.engine.write_config_field(editable, 1)

    config = panel.engine.capture_setting().config

    assert config[editable] == 1
    assert set(config) <= config_fields.EDITABLE_CONFIG_IDS


def test_capturing_sends_nothing(panel):
    panel.engine.capture_setting()

    assert panel.wire.sent == []


# ── Formula edits ────────────────────────────────────────────────────────────

def test_a_written_formula_is_captured(panel):
    read_the_block(panel)
    assert panel.engine.write_formula(FORMULA_SELECTOR, 38, 2)

    assert panel.engine.capture_setting().formulas == {FORMULA_SELECTOR: {38: 2}}


def test_a_refused_formula_write_is_not_captured(panel):
    # No block in hand: the write is refused, so nothing was poked.
    assert not panel.engine.write_formula(FORMULA_SELECTOR, 38, 2)

    assert panel.engine.capture_setting().formulas == {}


def test_a_capture_is_a_copy_the_engine_does_not_share(panel):
    read_the_block(panel)
    panel.engine.write_formula(FORMULA_SELECTOR, 38, 2)
    taken = panel.engine.capture_setting()

    panel.engine.write_formula(FORMULA_SELECTOR, 38, 3)

    assert taken.formulas == {FORMULA_SELECTOR: {38: 2}}


def test_formula_edits_clear_on_every_recall(panel):
    read_the_block(panel)
    panel.engine.write_formula(FORMULA_SELECTOR, 38, 2)

    panel.engine.recall(30, 7)

    assert panel.engine.capture_setting().formulas == {}


def test_formula_edits_clear_on_a_recall_that_follows_no_write_flag(panel):
    """`_formula_written` False must not be the guard: the dict is what
    capture reads, and a recall restores the formula either way."""
    read_the_block(panel)
    panel.engine.write_formula(FORMULA_SELECTOR, 38, 2)
    panel.engine._formula_written = False

    panel.engine.recall(30, 7)

    assert panel.engine.capture_setting().formulas == {}


def test_formula_edits_clear_on_a_front_panel_preset_change(panel):
    read_the_block(panel)
    panel.engine.write_formula(FORMULA_SELECTOR, 38, 2)

    # No `recall()`: the player turned the instrument's own encoder.
    # The announcement is what carries the new NAME, ~1.4 s ahead of the patch.
    panel.advance(5.0)
    panel.deliver(announcement_messages("another sound"))

    assert panel.engine.capture_setting().formulas == {}


# ── Saving ───────────────────────────────────────────────────────────────────

def test_save_refuses_with_no_known_slot(unplaced):
    assert unplaced.engine.save_setting("bright") is None

    assert unplaced.store.all_settings() == []
    assert unplaced.events(ev.LibraryChanged) == []


def test_save_refuses_a_blank_name(panel):
    assert panel.engine.save_setting("   ") is None

    assert panel.store.all_settings() == []
    assert panel.events(ev.LibraryChanged) == []


def test_save_stores_and_publishes_LibraryChanged(panel):
    panel.engine.set_value("mono_switch", 5)

    saved = panel.engine.save_setting("  bright ")

    assert saved is not None
    assert (saved.bank, saved.program, saved.name) == (30, 7, "bright")
    assert SettingState.from_json(saved.state).knobs["mono_switch"] == 5
    assert panel.store.settings_for(30, 7) == [saved]
    assert len(panel.events(ev.LibraryChanged)) == 1
    assert panel.engine._setting_name == "bright"


def test_save_refuses_while_a_recall_is_unanswered(panel):
    """A capture taken before the dump lands holds no knobs, and a setting
    that looks saved and restores nothing must never be filed."""
    known(panel.store, 30, 8, "next one")
    panel.engine.recall(30, 8)

    assert panel.engine.save_setting("bright") is None
    assert panel.store.all_settings() == []
    assert panel.events(ev.LibraryChanged) == []

    panel.deliver(config_messages("next one"), dt=0.3)
    panel.advance(1.0)

    saved = panel.engine.save_setting("bright")
    assert saved is not None
    assert (saved.bank, saved.program) == (30, 8)


def test_save_refuses_between_a_front_panel_announcement_and_its_config(panel):
    """A preset changed ON THE INSTRUMENT never passes `recall()`, so the gate
    never closes and nothing marks the picture stale. Its ~20-message
    announcement moves the NAME ~1.4 s before the configuration lands, and in
    that gap the knobs, cells and CONFIG on hand are still the LAST preset's —
    a save then would file them under the NEW slot. One preset's state must
    never reach another's."""
    known(panel.store, 30, 8, "next one")

    panel.deliver(announcement_messages("next one"))
    assert panel.engine._name == "next one"
    assert not panel.engine._driver.recall_gate.closed

    assert panel.engine.save_setting("oops") is None
    assert panel.store.all_settings() == []
    assert panel.events(ev.LibraryChanged) == []

    # ~1.4 s on, as the instrument sends it — which also puts it past the
    # storm limiter's window from the fixture's own dump.
    panel.deliver(config_messages("next one"), dt=1.4)
    panel.advance(1.0)

    saved = panel.engine.save_setting("oops")
    assert saved is not None
    assert (saved.bank, saved.program) == (30, 8)


def test_save_refuses_while_the_values_are_stale(panel):
    """The values-stale branch on its own: the gate open, the ribbon current,
    the name configured — and the knobs still not the device's word. Forced,
    because every natural route to it closes the gate or moves the name too,
    and either of those would answer first."""
    panel.engine._set_stale({"values": True})
    assert not panel.engine._driver.recall_gate.closed
    assert not panel.engine._stale["ribbon"]

    assert panel.engine.save_setting("bright") is None
    assert panel.store.all_settings() == []
