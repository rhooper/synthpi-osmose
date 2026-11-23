################################################################################
# test_setting_apply.py — recalling a SAVED SETTING: the preset, then only what
# differs, and nothing at all until the recall's own configuration has landed.
#
# THE SUBJECT IS WHAT REACHES THE PORT AND WHEN. A setting is applied as a run
# of the engine's ordinary edits — `set_value`, `set_cell_value`,
# `write_config_field`, `request_formula`, `write_formula` — so the gates those
# already carry are not re-proved here. What is proved is the ORDER the applier
# drives them in: nothing before this recall's configuration dump (the
# announcement ~1.4 s earlier is not it, and neither is a leftover naming a
# different preset), only the differences after it, a formula READ before it
# is POKED, and silence from the moment anything says stop.
################################################################################

import mido
import pytest

from osmose.core import config_fields, setting_apply
from osmose.core import events as ev
from osmose.core.driver import messages_for
from osmose.core.setting_state import SettingState
from osmose.core.timing import SETTING_STEP_PATIENCE_S
from osmose.store.presets import PresetDatabase
from osmose.wire import haken
from osmose.wire.dump import Cell

from .test_engine import (
    Panel,
    announcement_messages,
    config_messages,
    known,
    poll_is_due,
)

#: Formula E, and a block for it as the instrument would describe it: X no
#: macro, Y and Z on macro i, the operator 1. `38` is `idFormOp`, `28` is
#: `idYMacr` — one of each of the two ways the held block is keyed.
SELECTOR = 5
BLOCK = {27: 0, 28: 1, 29: 1, 38: 1}

#: What the instrument's dump of "alpha" says, read off a real run of the
#: harness: macro i at CC 12 = 99 (held widened, 99 << 7), the FX algorithm 6,
#: and one patch point.
MACRO = 99 << 7
FX = 6
CELL = (13, 13)
CELL_VALUE = 46


def config_dump(name: str = "alpha", *, cells=((13, 13, CELL_VALUE),),
                fx: int = FX, extra=()) -> list:
    """A configuration dump of `name`: macro i, the FX algorithm, the cells."""
    messages = config_messages(name)[:-1]
    for row, col, value in cells:
        messages += haken.set_cell(row, col, value)
    messages += haken.mat_poke(haken.Mat.RECI_TYPE, fx)
    messages.append(haken.control(12, 99))
    messages += list(extra)
    messages.append(mido.Message("program_change", channel=haken.CH_CONFIG,
                                 program=0))
    return messages


def formula_burst(selector: int, block: dict[int, int],
                  name: str = "alpha") -> list:
    """A configuration carrying ONE formula, its `ccFormSel` echo first."""
    messages = config_dump(name)[:-1]
    messages.append(haken.control(haken.CC.FORM_SEL, selector,
                                  channel=haken.CH_CONFIG))
    messages.append(haken.control(haken.CC.STREAM, int(haken.Stream.FORM_POKE),
                                  channel=haken.CH_CONFIG))
    messages += [haken.s_data(poke_id, value)
                 for poke_id, value in sorted(block.items())]
    messages.append(mido.Message("program_change", channel=haken.CH_CONFIG,
                                 program=0))
    return messages


def same_as_the_dump(**overrides) -> SettingState:
    """A setting identical to what `config_dump()` loads, unless overridden."""
    fields = {"knobs": {"macro_1": MACRO, "fx_algorithm": FX},
              "cells": {CELL: Cell(value=CELL_VALUE)},
              "config": {}, "formulas": {}}
    fields.update(overrides)
    return SettingState(**fields)


@pytest.fixture
def store(tmp_path):
    built = PresetDatabase(f"sqlite:///{tmp_path / 'a.db'}")
    known(built, 30, 7, "alpha")
    known(built, 30, 8, "beta")
    return built


@pytest.fixture
def panel(param_map, store):
    """An instrument with "beta" loaded, so recalling "alpha" is a CHANGE."""
    built = Panel(param_map, store=store)
    built.engine.recall(30, 8)
    built.deliver(config_dump("beta"))
    built.advance(1.0)
    built.seen.clear()
    built.wire.sent.clear()
    yield built
    built.engine.close()


def arm(panel, store, state: SettingState) -> None:
    saved = store.save_setting(30, 7, "darker", state.to_json())
    assert panel.engine.recall_setting(saved.id)
    panel.wire.sent.clear()


def applier(panel):
    return panel.engine._applier


def run(panel, ticks: int = 6) -> None:
    for _ in range(ticks):
        panel.tick()


def streams(panel, stream) -> list[int]:
    """Indices in `wire.sent` of every `ccStream` opening `stream`."""
    return [i for i, m in enumerate(panel.wire.sent)
            if m.type == "control_change" and m.control == int(haken.CC.STREAM)
            and m.value == int(stream)]


def form_sels(panel) -> list[int]:
    return [i for i, m in enumerate(panel.wire.sent)
            if m.type == "control_change"
            and m.control == int(haken.CC.FORM_SEL)]


def outcomes(panel) -> list:
    return panel.events(ev.SettingApply)


# ── Starting ─────────────────────────────────────────────────────────────────

def test_nothing_is_sent_before_the_recalls_config_dump(panel, store):
    arm(panel, store, same_as_the_dump(knobs={"fx_algorithm": 9},
                                       config={min(config_fields
                                                   .EDITABLE_CONFIG_IDS): 3}))

    panel.deliver(announcement_messages("alpha"))
    run(panel, 20)
    panel.advance(1.0)

    assert panel.wire.sent == []
    assert applier(panel).phase == setting_apply.WAIT_DUMP


def test_a_leftover_dump_does_not_start_it(panel, store):
    arm(panel, store, same_as_the_dump(knobs={"fx_algorithm": 9}))

    panel.deliver(config_dump("beta"))
    run(panel)

    assert applier(panel).phase == setting_apply.WAIT_DUMP
    assert panel.wire.sent == []


def test_a_leftover_naming_the_SAME_preset_does_not_start_it(param_map,
                                                            store):
    """"alpha" is loaded and the idle poll is mid-dump of it when a setting of
    "alpha" is tapped. That dump names the awaited preset and `admit` takes it
    as the answer — but it was opened before the recall, so it describes the
    moment before it, while the instrument may still be reloading."""
    panel = Panel(param_map, store=store)
    panel.engine.recall(30, 7)
    panel.deliver(config_dump())
    panel.advance(1.0)

    poll_is_due(panel)
    assert panel.collecting, "the idle poll did not ask for anything"
    leftover = config_dump()
    panel.deliver(leftover[:4])
    arm(panel, store, same_as_the_dump(knobs={"fx_algorithm": 9}))

    panel.deliver(leftover[4:])
    run(panel)

    assert applier(panel).phase == setting_apply.WAIT_DUMP
    assert panel.wire.sent == []

    # ...and the recall's real answer, ~1.4 s on, is turned away by the rate
    # limiter the leftover armed (`admit`'s storm rule, not the applier's),
    # so the run ends on its backstop: the SAFE failure, with nothing sent.
    panel.advance(1.4)
    panel.deliver(config_dump())
    panel.advance(SETTING_STEP_PATIENCE_S)
    run(panel)

    assert applier(panel).phase == setting_apply.ABORTED
    assert outcomes(panel)[-1].state == "aborted"
    # The idle CC sweep's channel-2 reads may go out meanwhile; those are the
    # engine's own. Nothing the setting would send — the FX poke — did.
    assert streams(panel, haken.Stream.MAT_POKE) == []
    panel.engine.close()


def test_a_dump_that_never_comes_aborts(panel, store):
    arm(panel, store, same_as_the_dump(knobs={"fx_algorithm": 9}))

    panel.advance(SETTING_STEP_PATIENCE_S + 0.1)
    run(panel)

    assert applier(panel).phase == setting_apply.ABORTED
    assert outcomes(panel)[-1].state == "aborted"
    assert panel.wire.sent == []


# ── Only what differs ────────────────────────────────────────────────────────

def test_only_the_differences_go_out(param_map, panel, store):
    arm(panel, store, same_as_the_dump(knobs={"macro_1": MACRO,
                                              "fx_algorithm": 7}))

    panel.deliver(config_dump())
    run(panel)

    assert applier(panel).phase == setting_apply.DONE
    assert panel.wire.sent == messages_for(param_map.by_id("fx_algorithm"), 7)


def test_a_cell_difference_is_written(panel, store):
    arm(panel, store, same_as_the_dump(
        cells={CELL: Cell(value=CELL_VALUE), (14, 28): Cell(value=5)}))

    panel.deliver(config_dump())
    run(panel)

    assert applier(panel).phase == setting_apply.DONE
    assert panel.wire.sent == haken.set_cell(14, 28, 5)


def test_a_cell_the_setting_does_not_hold_is_removed(panel, store):
    arm(panel, store, same_as_the_dump(cells={}))

    panel.deliver(config_dump())
    run(panel)

    assert panel.wire.sent == haken.set_cell(*CELL, 0)


def test_a_config_difference_is_written(panel, store):
    editable = min(config_fields.EDITABLE_CONFIG_IDS)
    arm(panel, store, same_as_the_dump(config={editable: 3}))

    panel.deliver(config_dump())
    run(panel)

    assert applier(panel).phase == setting_apply.DONE
    assert panel.wire.sent == haken.poke(haken.Stream.MAT_POKE, editable, 3)


def test_config_is_compared_with_the_NEW_presets_block(param_map, store):
    """The id holds 3 in "beta" and nothing in "alpha". A comparison made
    against what was held before the build — beta's block — would see no
    difference and send nothing."""
    editable = min(config_fields.EDITABLE_CONFIG_IDS)
    panel = Panel(param_map, store=store)
    panel.engine.recall(30, 8)
    panel.deliver(config_dump("beta",
                              extra=haken.poke(haken.Stream.MAT_POKE,
                                               editable, 3)))
    panel.advance(1.0)
    assert panel.engine._matrix_config.get(editable) == 3
    arm(panel, store, same_as_the_dump(config={editable: 3}))

    panel.deliver(config_dump())
    run(panel)

    assert panel.wire.sent == haken.poke(haken.Stream.MAT_POKE, editable, 3)
    panel.engine.close()


# ── Formulas: read, then poke ────────────────────────────────────────────────

def test_formulas_are_read_before_they_are_poked(panel, store):
    # `28` already holds 1 in the block, so only `38` differs.
    arm(panel, store, same_as_the_dump(knobs={"fx_algorithm": 7},
                                       formulas={SELECTOR: {38: 2, 28: 1}}))

    panel.deliver(config_dump())
    run(panel)

    assert applier(panel).phase == setting_apply.FORMULAS
    assert len(form_sels(panel)) == 1
    assert streams(panel, haken.Stream.FORM_POKE) == []
    # ...and the knob went first: the read comes after it.
    assert streams(panel, haken.Stream.MAT_POKE)[0] < form_sels(panel)[0]

    panel.deliver(formula_burst(SELECTOR, BLOCK))
    run(panel)

    assert applier(panel).phase == setting_apply.DONE
    pokes = streams(panel, haken.Stream.FORM_POKE)
    assert len(pokes) == 1
    assert pokes[0] > form_sels(panel)[0]
    assert panel.wire.sent[pokes[0]:] == haken.poke(haken.Stream.FORM_POKE,
                                                    38, 2)


def test_a_formula_read_that_never_answers_aborts(panel, store):
    arm(panel, store, same_as_the_dump(formulas={SELECTOR: {38: 2}}))
    panel.deliver(config_dump())
    run(panel)
    assert applier(panel).phase == setting_apply.FORMULAS

    panel.advance(SETTING_STEP_PATIENCE_S + 0.1)
    run(panel)

    assert applier(panel).phase == setting_apply.ABORTED
    assert outcomes(panel)[-1].state == "aborted"
    assert "formula" in outcomes(panel)[-1].note
    assert streams(panel, haken.Stream.FORM_POKE) == []


# ── Stopping ─────────────────────────────────────────────────────────────────

def test_a_recall_mid_apply_aborts_and_sends_no_more(panel, store):
    arm(panel, store, same_as_the_dump(formulas={SELECTOR: {38: 2}}))
    panel.deliver(config_dump())
    run(panel)
    assert applier(panel).phase == setting_apply.FORMULAS

    panel.engine.recall(30, 8)
    panel.wire.sent.clear()
    # The read the applier asked for arrives anyway, late.
    panel.deliver(formula_burst(SELECTOR, BLOCK))
    run(panel, 20)

    assert applier(panel) is None or applier(panel).phase == \
        setting_apply.ABORTED
    aborted = [o for o in outcomes(panel) if o.state == "aborted"]
    assert len(aborted) == 1 and "formulas" in aborted[0].note
    assert streams(panel, haken.Stream.FORM_POKE) == []
    assert form_sels(panel) == []


def test_a_front_panel_preset_change_mid_apply_aborts(panel, store):
    """A change made at the instrument never passes through `recall()`, so
    the gate stays open — and a formula read answered by the new sound would
    carry the same selector echo."""
    arm(panel, store, same_as_the_dump(formulas={SELECTOR: {38: 2}}))
    panel.deliver(config_dump())
    run(panel)
    assert applier(panel).phase == setting_apply.FORMULAS
    panel.wire.sent.clear()

    panel.deliver(formula_burst(SELECTOR, BLOCK, name="beta"))
    run(panel)

    assert applier(panel).phase == setting_apply.ABORTED
    assert "changed on the instrument" in outcomes(panel)[-1].note
    assert streams(panel, haken.Stream.FORM_POKE) == []
    assert form_sels(panel) == []


def test_a_disconnect_aborts(panel, store):
    arm(panel, store, same_as_the_dump(formulas={SELECTOR: {38: 2}}))
    panel.deliver(config_dump())
    run(panel)

    panel.wire.unplug()
    panel.advance(2.0)

    assert [o.state for o in outcomes(panel)][-1] == "aborted"


# ── What it leaves behind ────────────────────────────────────────────────────

def test_the_factory_snapshot_is_unchanged_after_an_apply(panel, store):
    arm(panel, store, same_as_the_dump(knobs={"fx_algorithm": 7},
                                       cells={(14, 28): Cell(value=5)}))
    panel.deliver(config_dump())
    before = store.snapshot_for(30, 7)
    assert before is not None

    run(panel)
    assert applier(panel).phase == setting_apply.DONE
    # The instrument then reports the applied state, as a readback would.
    panel.deliver(config_dump(cells=((14, 28, 5),), fx=7))
    run(panel)

    assert store.snapshot_for(30, 7) == before


def test_done_names_the_setting_and_a_plain_recall_says_nothing_more(panel,
                                                                    store):
    """The panel's name for what is loaded comes from these events alone —
    `CurrentPreset` names the setting on `done` and drops it when the preset
    name moves (tests/test_current_preset.py). A recall after a finished run
    has nothing to abort, so it says nothing."""
    arm(panel, store, same_as_the_dump(knobs={"fx_algorithm": 7}))

    panel.deliver(config_dump())
    run(panel)

    assert [o.state for o in outcomes(panel)] == ["waiting", "applying",
                                                  "done"]
    assert outcomes(panel)[-1].name == "darker"

    panel.engine.recall(30, 8)

    assert [o.state for o in outcomes(panel)][-1] == "done"


def test_an_unknown_setting_is_refused(panel):
    assert not panel.engine.recall_setting(9999)
    assert panel.wire.sent == []


# ── What it QUEUED goes with it ──────────────────────────────────────────────
#
# `set_value` does not always send: the flush holds a POKE while a capture is
# open, and the driver queues everything while it is silent. A value the
# applier queued and an abort left in the driver's queue would go out on the
# next flush the gate allowed — into whatever preset is loaded by then.

#: `transpose` is a stream-20 poke (id 44), so the flush HOLDS it while a
#: capture is open; "alpha"'s dump does not carry it, so it always differs.
TRANSPOSE = 50


def sends_transpose(param_map, sent) -> bool:
    wanted = messages_for(param_map.by_id("transpose"), TRANSPOSE)
    return any(sent[i:i + len(wanted)] == wanted
               for i in range(len(sent) - len(wanted) + 1))


def test_a_queued_knob_does_not_outlive_a_recall(param_map, panel, store):
    """The reviewer's reproduction: alpha's configuration lands with the start
    of another burst in the same frame, so KNOBS runs with a capture open and
    the flush holds `transpose`. The owner taps beta; beta's announcement
    opens the gate — and nothing of alpha's setting may go out with it."""
    arm(panel, store, same_as_the_dump(knobs={"macro_1": MACRO,
                                              "fx_algorithm": FX,
                                              "transpose": TRANSPOSE}))
    panel.deliver(config_dump() + config_dump()[:4])
    run(panel, 3)

    panel.engine.recall(30, 8)
    panel.wire.sent.clear()
    assert "transpose" not in panel.engine._driver.pending

    panel.advance(1.4)
    panel.deliver(announcement_messages("beta"))
    run(panel, 6)

    assert not sends_transpose(param_map, panel.wire.sent)


def test_an_abort_discards_only_what_the_applier_queued(param_map, panel,
                                                        store):
    """Held by `midi.pause`, KNOBS queues rather than sends. The abort takes
    back exactly what the applier put there — a finger's own value queued
    beside it is the person's and stays."""
    arm(panel, store, same_as_the_dump(knobs={"macro_1": MACRO,
                                              "fx_algorithm": FX,
                                              "transpose": TRANSPOSE}))
    panel.deliver(config_dump())
    panel.engine.set_outbound_paused(True)
    run(panel, 3)
    assert applier(panel).phase != setting_apply.WAIT_DUMP
    assert "transpose" in panel.engine._driver.pending
    panel.engine.set_value("macro_2", 77)

    panel.engine.recall(30, 8)

    pending = panel.engine._driver.pending
    assert "transpose" not in pending
    assert pending["macro_2"][1] == 77

    panel.engine.set_outbound_paused(False)
    run(panel, 3)
    assert not sends_transpose(param_map, panel.wire.sent)


def test_a_phase_waits_while_a_capture_is_open_and_proceeds_after(param_map,
                                                                  panel,
                                                                  store):
    """KNOBS, CELLS and CONFIG wait out a burst, as a formula read does: a
    config poke sent mid-capture makes the report describe a moment that never
    existed, and a knob merely QUEUED behind it is one an abort has to chase."""
    arm(panel, store, same_as_the_dump(knobs={"macro_1": MACRO,
                                              "fx_algorithm": FX,
                                              "transpose": TRANSPOSE}))
    burst = config_dump()
    panel.deliver(config_dump() + burst[:4])
    run(panel, 3)

    assert panel.collecting
    assert applier(panel).phase == setting_apply.KNOBS
    assert panel.engine._driver.pending == {}
    assert panel.wire.sent == []

    panel.deliver(burst[4:])
    run(panel, 6)

    assert applier(panel).phase == setting_apply.DONE
    assert sends_transpose(param_map, panel.wire.sent)
