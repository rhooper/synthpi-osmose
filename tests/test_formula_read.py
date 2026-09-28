################################################################################
# test_formula_read.py — a cell says `formula E`; this is the panel that says
# what E is driven by, and the ONE way it could be wrong while looking right.
#
# `tests/test_formulas.py` beside this asserts the DECODE — that stream 19 is
# parsed, that two formulas in one collection are kept apart, that the ids
# arrive in an order it would be legal to write back. This is about the READOUT:
# the request, its refusals, its backstop, and above all the comparison that
# stops a block describing formula 3 from being drawn beside a cell that names
# formula 5.
#
# ─── WHY THAT COMPARISON IS THE SUBJECT OF HALF THIS FILE ───────────────────
#
# `ccFormSel` is a CURSOR the device holds. It survives the request that used
# it, it is moved by anything that asks about a different formula, and it is
# NOT reported on demand — so there is always a block that arrived last and it
# is only sometimes about the cell under the finger. A readout that drew what
# it had would be `Bridge.stale`'s own failure: a reading left on screen
# describing something else, with nothing anywhere saying so.
#
# Three things carry the guard and all three are asserted below: the event
# carries the SELECTOR the device echoed, the engine accepts an answer only for
# the selector it asked about, and the band's binding compares that against the
# cell it is drawn beside. The last one is a QML binding, so it is asserted AT
# THE PIXELS — a model test cannot say a model reaches them.
#
# ─── AND THE READ PATH STILL WRITES NOTHING — NARROWED 2026-08-06 ───────────
#
# Formulas are writable: measured on hardware 2026-08-04, a stream-19 poke
# lands and moves exactly the id it names. Until 2026-08-06 this file pinned
# "no write anywhere": every formula the grid can reach is one the patch USES
# — a cell names it — and "inaudible whether or not it lands" was the probe's
# whole safety argument. Part B of the formula editor design REVERSED that
# for ONE entry point: the standalone FORMULAS view (`InfoView`'s fourth tab)
# writes through `Engine.write_formula`, by the owner's explicit decision
# (§1.2), in-use formulas included. What this file keeps pinning is
# deliberately NARROWER and still absolute: the READ path — `request_formula`,
# its answers, its backstop, and the grid's FORMULA button behind it — puts
# no `ccStream` on the wire in any state. The write path's own proofs live
# in `tests/test_formula_editor.py`.
################################################################################

import mido
import pytest

from osmose.core import events as ev
from osmose.core import patch_points
from osmose.core.timing import FORMULA_PATIENCE_S, TICK_S
from osmose.qt import probe
from osmose.store.presets import PresetDatabase
from osmose.wire import haken

from .surface import Surface, descend, run_for, sample_cells
from .test_engine import Panel, config_messages

#: `fat model d`'s own cells, read off the committed capture: (14, 28) holds
#: `formula E` and (13, 13) holds `X (pitch)`. Named rather than searched, so
#: that a test reading `FORMULA_CELL` knows which fact it is leaning on — and
#: `test_the_fixture_really_holds_these_cells` fails if the capture ever stops
#: agreeing.
FORMULA_CELL = (14, 28)
FORMULA_SELECTOR = 5            # matE
NOT_A_FORMULA_CELL = (13, 13)

#: The value picker's own FORMULA swatches — `value_palette()`'s first
#: FORMULA-bank entry (matA) and a plain CONSTANT swatch beside it (the "1"
#: of the CONSTANT row), used by the long-press peek tests below. Picked
#: independently of `FORMULA_CELL`/`FORMULA_SELECTOR` on purpose: the peek
#: is about the SWATCH under the finger, never the selected cell's own
#: value, and a test that reused the same number for both could not tell
#: the two apart.
SWATCH_FORMULA_A = 1            # matA
SWATCH_CONSTANT_1 = 50          # numOne


#: The preset the fixture's engine believes is loaded. NAMED AND SEEDED,
#: because a formula read is scoped to a preset: the engine starts believing
#: nothing is loaded, so the first dump carrying a name is a PRESET CHANGE and
#: drops the block — correctly, and it would make every test below a test of
#: the empty state. Every burst in this file therefore names this preset unless
#: it is deliberately changing it.
LOADED = "fat model d"


@pytest.fixture
def panel(param_map, tmp_path):
    built = Panel(param_map,
                  store=PresetDatabase(f"sqlite:///{tmp_path / 'f.db'}"))
    # ...and the preset is LOADED before anything asks about its formulas.
    built.deliver(config_messages(LOADED))
    built.advance(1.0)
    built.seen.clear()
    built.wire.sent.clear()
    yield built
    built.engine.close()


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def reads(panel) -> list:
    return panel.events(ev.FormulaRead)


def formula_messages(panel) -> list:
    """Every `ccFormSel` that reached the port."""
    return [m for m in panel.wire.sent
            if m.type == "control_change"
            and m.control == int(haken.CC.FORM_SEL)]


def stream_messages(panel) -> list:
    """Every `ccStream` that reached the port — a WRITE, on any stream.

    Nothing in the readout may open one. The probe's allow list refuses a
    `ccStream` in a read-only action for exactly this reason, and the panel
    has no equivalent gate, so the assertion is the gate.
    """
    return [m for m in panel.wire.sent
            if m.type == "control_change" and m.control == int(haken.CC.STREAM)]


def formula_burst(selector: int, block: dict[int, int],
                  name: str = LOADED) -> list:
    """A configuration dump that describes ONE formula, as the device sends it.

    THE ECHO COMES FIRST AND THAT IS THE POINT. On the wire `ccFormSel` arrives
    on channel 16 in the message immediately before stream 19 opens — index 501
    against 502 in the committed capture — so a dump carrying formulas says
    which formula it is talking about and a reader never has to remember what
    it asked for. `decode` keys `Dump.formulas` on it, and everything in this
    file rests on that ordering.
    """
    messages = config_messages(name)[:-1]
    messages.append(haken.control(haken.CC.FORM_SEL, selector,
                                  channel=haken.CH_CONFIG))
    messages.append(haken.control(haken.CC.STREAM,
                                  int(haken.Stream.FORM_POKE),
                                  channel=haken.CH_CONFIG))
    messages += [haken.s_data(poke_id, value)
                 for poke_id, value in sorted(block.items())]
    messages.append(mido.Message("program_change", channel=haken.CH_CONFIG,
                                 program=0))
    return messages


#: What formula A of "the analog" reported for ids 27/28/29 — X uses no macro,
#: Y and Z both use macro i. The real numbers off the real capture, so a test
#: that renders them renders something the instrument has actually said.
ANALOG_A_MACROS = {27: 0, 28: 1, 29: 1}

#: ...and, beside them, what the SAME capture reported for the operator, the
#: blend state and W's own drive chain — ids 38/39/40/41/42/1/2/3, off
#: `docs/EAGANMATRIX_FORMULAS.md` §3/§4's own table: `fAdd` (W+X+Y+Z), W a
#: constant contributing nothing (`idHeightW` 0), blend `psMacro`, and each
#: axis's own multiplier (`m1p0`/`m10p0`/`m10p0` for X/Y/Z, `m10p0` for W).
#: `tests/test_formulas.py::test_the_config_ids_read_as_one_answer` is the
#: DECODE-level assertion of this same table straight off the fixture; this
#: is the wire-shaped (poke id -> value) form `formula_burst` needs, borrowed
#: onto "fat model d"'s formula E exactly as `ANALOG_A_MACROS` already is —
#: what is real here is the SHAPE, not a claim about which preset holds it.
ANALOG_A_CONFIG_IDS = {38: 0, 39: 3, 40: 0, 41: 4, 42: 0, 1: 3, 2: 4, 3: 4}

#: The same values, keyed the way `patch_points.formula_readout`'s own
#: `config` argument and `dump.formula_config`'s return both are — by name,
#: not by poke id — for tests that call the readout directly rather than
#: going through a wire capture.
ANALOG_A_CONFIG = {"operator": 0, "blend": 3, "w_shape": 0, "w_height": 0,
                   "w_multiplier": 4, "x_multiplier": 3, "y_multiplier": 4,
                   "z_multiplier": 4}

#: A SYNTHETIC block putting every 2026-08-06 field (Part A of
#: docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md) in its
#: non-default state at once — not a real capture, the same "what is real
#: here is the SHAPE" caveat `ANALOG_A_CONFIG_IDS` above already carries.
#: Kept SEPARATE from `ANALOG_A_CONFIG` on purpose, so the older test's
#: exact-match assertions (`"blend  psMacro"`, no suffix) do not have to
#: grow one they were never about. `w_negative` 1 signs a real height;
#: `w_shape` 2 (`wSg1`) puts `w_shape_accessory` in "sg shape" territory;
#: `w_scale` 1 (`wMacro`) makes `w_scale_macro` apply; `blend` 3 (`psMacro`)
#: makes `blend_macro` apply.
FORMULA_ROW_DEMO_CONFIG = {
    "operator": 0, "blend": 3, "blend_macro": 2,
    "w_shape": 2, "w_shape_accessory": 4, "w_height": 42, "w_negative": 1,
    "w_multiplier": 4, "x_multiplier": 3, "y_multiplier": 4,
    "z_multiplier": 4, "w_scale": 1, "w_scale_macro": 0,
}


################################################################################
# The fixture's own facts
################################################################################

def test_the_fixture_really_holds_these_cells():
    """Two addresses this file names, checked against the capture they came
    from. Without this, a change to the fixture turns every assertion below
    into a test of the empty state that still passes."""
    cells = sample_cells()
    assert cells[FORMULA_CELL].value == FORMULA_SELECTOR
    assert patch_points.value_name(FORMULA_SELECTOR) == "formula E"
    assert patch_points.formula_selector(
        cells[NOT_A_FORMULA_CELL].value) == 0


################################################################################
# Asking
################################################################################

def test_a_read_sends_the_selector_and_then_asks_for_the_configuration(panel):
    """THE ORDER IS THE WHOLE MECHANISM. `matRefresh` and `configToMidi` both
    return the eight streams this project has always seen; it is `ccFormSel`
    arriving FIRST that makes the answer carry stream 19 at all. Reversed, the
    dump is an ordinary one and the read can only ever time out."""
    assert panel.engine.request_formula(FORMULA_SELECTOR) is True

    sent = [m for m in panel.wire.sent if m.type == "control_change"]
    selector = next(i for i, m in enumerate(sent)
                    if m.control == int(haken.CC.FORM_SEL))
    request = next(i for i, m in enumerate(sent)
                   if m.control == int(haken.CC.TASK)
                   and m.value == int(haken.Task.CONFIG_TO_MIDI))
    assert selector < request, "the selector must precede the request"
    assert sent[selector].channel == haken.CH_CONFIG
    assert sent[selector].value == FORMULA_SELECTOR


def test_a_read_says_it_is_READING_and_which_formula(panel):
    panel.engine.request_formula(FORMULA_SELECTOR)

    said = reads(panel)[-1]
    assert said.state == "reading"
    assert said.selector == FORMULA_SELECTOR
    assert "formula E" in said.note


def test_selector_0_is_REFUSED_because_nobody_knows_what_it_addresses(panel):
    """q5's residue, and it is a refusal rather than a range check.

    The sweep that would have settled what 0 addresses ran it FIRST with the
    cursor already at 1, so *"0 means 1"* and *"0 was ignored"* are the same
    observation. Nothing may depend on either — and a readout that asked for 0
    would be asking for whatever the cursor already held, which is the exact
    failure the whole selector-carrying design exists to prevent.
    """
    assert panel.engine.request_formula(0) is False
    assert formula_messages(panel) == []
    assert reads(panel)[-1].state == "refused"


@pytest.mark.parametrize("selector", [-1, 45, 128])
def test_a_selector_no_cell_can_name_is_refused(panel, selector):
    assert panel.engine.request_formula(selector) is False
    assert formula_messages(panel) == []


def test_a_read_does_not_go_out_while_a_preset_is_loading(panel):
    """NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY. The Osmose goes insane
    and needs a reboot — a reboot of the instrument — and a formula read is two
    messages that would be in exactly that window."""
    panel.engine._driver.recall_gate.close()

    assert panel.engine.request_formula(FORMULA_SELECTOR) is False
    assert formula_messages(panel) == []
    assert reads(panel)[-1].state == "refused"
    assert "preset" in reads(panel)[-1].note


def test_a_read_with_no_instrument_is_refused_and_says_so(param_map, tmp_path):
    absent = Panel(param_map, device=False,
                   store=PresetDatabase(f"sqlite:///{tmp_path / 'n.db'}"))
    try:
        assert absent.engine.request_formula(FORMULA_SELECTOR) is False
        assert reads(absent)[-1].state == "refused"
        assert "not there" in reads(absent)[-1].note
    finally:
        absent.engine.close()


def test_a_read_is_refused_while_a_dump_is_already_arriving(panel):
    """NEVER READ WHILE COLLECTING, and here the rule bites harder than usual.

    A dump already on the wire was asked for BEFORE this selector was set, so
    it cannot carry stream 19 — the request would be answered by silence and
    give up eight seconds later having transmitted into somebody else's
    capture. Refusing says so in one tap's worth of time instead.
    """
    panel.wire.inbox.extend(config_messages("something")[:-1])
    panel.tick()
    assert panel.engine._collector.collecting

    assert panel.engine.request_formula(FORMULA_SELECTOR) is False
    assert formula_messages(panel) == []
    assert "mid-dump" in reads(panel)[-1].note


def test_a_read_is_refused_while_a_scan_owns_the_instrument(panel):
    """A scan is 640 recalls, each provoking a dump nobody asked for. A cursor
    set in the middle of that would be waiting for an answer that is somebody
    else's."""
    panel.engine.begin_scan("all")
    try:
        assert panel.engine.request_formula(FORMULA_SELECTOR) is False
        assert formula_messages(panel) == []
    finally:
        panel.engine.cancel_scan()


################################################################################
# Answering — and being answered ABOUT THE RIGHT FORMULA
################################################################################

def test_a_dump_carrying_the_block_reports_the_macros(panel):
    panel.engine.request_formula(FORMULA_SELECTOR)
    panel.deliver(formula_burst(FORMULA_SELECTOR, ANALOG_A_MACROS))
    panel.advance(1.0)

    said = reads(panel)[-1]
    assert said.state == "read"
    assert said.selector == FORMULA_SELECTOR
    assert said.macros == {"X": 0, "Y": 1, "Z": 1}
    assert said.ids == len(ANALOG_A_MACROS)


def test_a_dump_carrying_the_block_ALSO_reports_the_operator_blend_and_W(
        panel):
    """The 2026-08-06 extension, end to end: `formula_config` decodes the
    block `engine._note_formula` already has in hand, off the SAME real
    numbers `test_a_dump_carrying_the_block_reports_the_macros` checks the
    macros against — `ANALOG_A_CONFIG_IDS`, formula A of "the analog"."""
    panel.engine.request_formula(FORMULA_SELECTOR)
    panel.deliver(formula_burst(FORMULA_SELECTOR,
                                {**ANALOG_A_MACROS, **ANALOG_A_CONFIG_IDS}))
    panel.advance(1.0)

    said = reads(panel)[-1]
    assert said.state == "read"
    assert said.config == ANALOG_A_CONFIG

    shown = patch_points.formula_readout(
        said.state, said.selector, said.macros, said.ids, said.note,
        said.config)
    assert shown["operator"] == "fAdd"
    assert shown["operator_expression"] == "W+X+Y+Z"
    assert shown["blend"] == "psMacro"
    assert shown["w_contributes"] is False, "idHeightW is 0 in this capture"
    assert shown["w_shape"] == "wSgConstant"
    assert shown["w_multiplier"] == "m10p0"
    assert [a["multiplier"] for a in shown["axes"]] == ["m1p0", "m10p0", "m10p0"]


def test_a_dump_describing_a_DIFFERENT_formula_is_not_an_answer(panel):
    """THE ATTRIBUTION IS THE DEVICE'S OWN ECHO, never what we asked for.

    The cursor is persistent, so a dump the device volunteers — a front-panel
    preset change, a leftover from an earlier read — can carry stream 19 for a
    formula nobody asked about. Taking it would put somebody else's block under
    our selector's number, which is the one way this readout can lie: the panel
    would then be showing formula B's macros captioned `E`.
    """
    panel.engine.request_formula(FORMULA_SELECTOR)
    panel.deliver(formula_burst(2, ANALOG_A_MACROS))
    panel.advance(1.0)

    assert [e.state for e in reads(panel)] == ["reading"], (
        "a block for another formula was accepted as the answer")
    assert panel.snapshot.formula.state == "reading"


def test_an_ORDINARY_dump_leaves_the_read_outstanding(panel):
    """The idle poll and every front-panel change bring dumps with no stream 19
    in them at all. None of them answers this question, and none of them may
    end the wait — the backstop is what does that."""
    panel.engine.request_formula(FORMULA_SELECTOR)
    panel.deliver(config_messages(LOADED))
    panel.advance(1.0)

    assert [e.state for e in reads(panel)] == ["reading"]


def test_a_dump_nobody_asked_about_is_ignored_entirely(panel):
    """The cursor outlives the request that used it, so every later dump in
    this preset carries stream 19 — measured, 686 messages where the same
    preset gave 605. Republishing off each one would make the idle poll change
    what is on screen with nothing having happened."""
    panel.engine.request_formula(FORMULA_SELECTOR)
    panel.deliver(formula_burst(FORMULA_SELECTOR, ANALOG_A_MACROS))
    panel.advance(1.0)
    before = len(reads(panel))

    panel.deliver(formula_burst(FORMULA_SELECTOR, {27: 9, 28: 9, 29: 9}))
    panel.advance(1.0)

    assert len(reads(panel)) == before
    assert panel.snapshot.formula.macros == {"X": 0, "Y": 1, "Z": 1}


################################################################################
# The wall-clock backstop
################################################################################

def test_a_read_that_is_never_answered_SAYS_SO(panel):
    """An indicator that lies once is not believed again. Without this, READ
    FORMULA stays lit for the rest of the session and the lane goes on
    promising an answer that is not coming."""
    panel.engine.request_formula(FORMULA_SELECTOR)
    panel.advance(FORMULA_PATIENCE_S + TICK_S)

    said = reads(panel)[-1]
    assert said.state == "unanswered"
    assert said.selector == FORMULA_SELECTOR
    assert "again" in said.note


def test_the_backstop_does_not_ask_again(panel):
    """A retry is a second ~690-message dump for a readout nobody may still be
    looking at, and the button is right there."""
    panel.engine.request_formula(FORMULA_SELECTOR)
    panel.wire.sent.clear()
    panel.advance(FORMULA_PATIENCE_S + TICK_S)

    assert formula_messages(panel) == []


def test_an_ANSWERED_read_disarms_the_backstop(panel):
    panel.engine.request_formula(FORMULA_SELECTOR)
    panel.deliver(formula_burst(FORMULA_SELECTOR, ANALOG_A_MACROS))
    panel.advance(FORMULA_PATIENCE_S + TICK_S)

    assert [e.state for e in reads(panel)][-1] == "read", (
        "the backstop fired after the question had been answered")


################################################################################
# A preset change takes it WHOLE
################################################################################

def test_a_PRESET_CHANGE_drops_the_block_in_ONE_emission(panel):
    """What the seed cannot answer must not be left on screen.

    Two reasons stacked, and both are fatal on their own: a cell holding
    `formula E` names a DIFFERENT formula in the next sound, so the block would
    be the right letter of the wrong preset; and the device has forgotten too —
    the `ccFormSel` cursor does not survive a recall, measured — so there is
    nothing to re-read it from either.

    ONE emission, saying nothing is held. Marking it unknown and then filling
    it in emits twice and the panel blinks through a state that was never true,
    which is exactly what `Stale` is shaped to avoid one level up.
    """
    panel.engine.request_formula(FORMULA_SELECTOR)
    panel.deliver(formula_burst(FORMULA_SELECTOR, ANALOG_A_MACROS))
    panel.advance(1.0)
    before = len(reads(panel))

    panel.engine._publish_identity(name="something else entirely")

    after = reads(panel)[before:]
    assert [e.state for e in after] == ["none"], (
        "a preset change must drop the block in one publication")
    assert after[0].selector == 0
    assert panel.snapshot.formula.state == "none"


def test_a_PRESET_CHANGE_ABANDONS_AN_OUTSTANDING_READ(panel):
    """The cursor does not survive a recall, so the dump that would have
    carried the block never will. Leaving the wait armed would light READING
    for eight seconds and then report an instrument that answered nothing,
    which is a lie about what happened."""
    panel.engine.request_formula(FORMULA_SELECTOR)

    panel.engine._publish_identity(name="something else entirely")
    panel.advance(FORMULA_PATIENCE_S + TICK_S)

    assert [e.state for e in reads(panel)] == ["reading", "none"]


def test_a_read_of_a_preset_it_is_NOT_about_cannot_be_adopted(panel):
    """The two halves of the guard, together: the block is dropped on the
    preset change, and a dump for the OLD selector arriving afterwards is not
    taken either — because nothing is outstanding to take it."""
    panel.engine.request_formula(FORMULA_SELECTOR)
    panel.engine._publish_identity(name="something else entirely")

    panel.deliver(formula_burst(FORMULA_SELECTOR, ANALOG_A_MACROS,
                                name="something else entirely"))
    panel.advance(1.0)

    assert panel.snapshot.formula.state == "none"


################################################################################
# THE READ PATH IS READ ONLY — narrowed 2026-08-06, not weakened
################################################################################

def test_nothing_here_can_write_a_formula(panel):
    """The READ path puts no `ccStream` on the wire, in any state.

    This used to pin the whole panel; the FORMULAS view's write path
    (`Engine.write_formula`, `tests/test_formula_editor.py`) is now the ONE
    deliberate exception, and what this keeps absolute is the boundary that
    makes the grid's FORMULA button honestly read-only: `request_formula`,
    the dump that answers it and the backstop that gives up on it are a
    question, never an edit — a `ccStream` from any of them would be a
    write nobody committed.
    """
    panel.engine.request_formula(FORMULA_SELECTOR)
    panel.deliver(formula_burst(FORMULA_SELECTOR, ANALOG_A_MACROS))
    panel.advance(FORMULA_PATIENCE_S + TICK_S)

    assert stream_messages(panel) == [], (
        "the formula readout opened a stream — that is a WRITE")


def test_the_grid_entry_point_stays_read_only(surface):
    """The CELL-GATED entry point cannot even ASK for a write.

    `readFormula` and `beginFormulaDetail` are the whole of what the grid's
    FORMULA button reaches, and neither emits `formulaWriteRequested` — the
    FORMULAS view's browse selection (`InfoView`'s fourth tab) is the only
    route to the write slots, and it is not set by anything here. The face
    the grid embeds leaves `writable` at its false default, so its footer
    still says read-only.
    """
    matrix = surface.models.matrix
    written: list = []
    matrix.formulaWriteRequested.connect(lambda *a: written.append(a))

    open_the_grid(surface)
    matrix.select(*FORMULA_CELL)
    matrix.readFormula()
    matrix.set_formula("read", FORMULA_SELECTOR, {"X": 0, "Y": 12, "Z": 1},
                       79, "")
    matrix.beginFormulaDetail()
    # ...and even a write slot called with the grid's read in hand refuses:
    # nothing has browsed a formula, so there is nothing the FORMULAS view
    # is claiming to edit.
    matrix.writeFormulaField("operator", 1)
    matrix.stepFormulaField("w_height", 1)
    run_for(0.05)

    assert written == [], (
        "a cell-gated entry point reached the formula write path")

    face = probe.named(surface.matrix_window, "formulaFace")
    assert any("read-only" in t for t in _texts(face)), (
        "the grid's embedded face stopped calling itself read-only")
    surface.assert_quiet()


################################################################################
# The readout, as the panel spells it
################################################################################

def test_the_readout_leads_with_the_letter_it_describes():
    """The macros and the formula they belong to travel as ONE string, so there
    is no arrangement of this panel in which the second can be read without the
    first."""
    said = patch_points.formula_readout("read", FORMULA_SELECTOR,
                                        {"X": 0, "Y": 12, "Z": 1}, 79)
    assert said["summary"].startswith("E")
    assert "Y m12" in said["summary"] and "Z i" in said["summary"]
    assert "X —" in said["summary"], "0 is no macro and must not read as one"
    assert said["driven"] == 2


def test_no_macros_reported_and_no_macro_at_all_are_DIFFERENT_sentences():
    """An id the block did not carry is a SILENCE and an id carrying 0 is a
    value. Rendering both as three dashes would turn a partial capture into a
    statement about the sound."""
    silent = patch_points.formula_readout("read", 1, {}, 79)
    none = patch_points.formula_readout("read", 1, {"X": 0, "Y": 0, "Z": 0}, 79)
    assert "no macros reported" in silent["summary"]
    assert "no macro drives it" in none["summary"]
    assert silent["axes"] == []
    assert len(none["axes"]) == 3


def test_a_readout_that_holds_nothing_still_has_every_key():
    """A QML `undefined` in a string property is a warning a frame and an empty
    panel — `CurrentPreset.NO_ADDRESS`'s rule, one model over."""
    empty = patch_points.formula_readout()
    full = patch_points.formula_readout("read", 1, {"X": 1}, 79, "note",
                                        ANALOG_A_CONFIG)
    assert set(empty) == set(full)
    assert empty["held"] is False and empty["summary"] == ""
    assert empty["operator"] == "" and empty["w_contributes"] is False


def test_the_operator_blend_and_W_chain_decode_off_the_real_capture():
    """`ANALOG_A_CONFIG` is formula A of "the analog", named — the same
    numbers `tests/test_formulas.py::test_the_config_ids_read_as_one_answer`
    checks at the decode layer, read here through the readout the panel
    actually shows."""
    said = patch_points.formula_readout("read", 1, {"X": 0, "Y": 1, "Z": 1},
                                        79, "", ANALOG_A_CONFIG)
    assert said["operator"] == "fAdd"
    assert said["operator_expression"] == "W+X+Y+Z"
    assert said["blend"] == "psMacro"
    assert said["w_contributes"] is False, "idHeightW is 0 — W is nothing"
    assert said["w_shape"] == "wSgConstant"
    assert said["w_multiplier"] == "m10p0"
    assert [(a["axis"], a["multiplier"]) for a in said["axes"]] == [
        ("X", "m1p0"), ("Y", "m10p0"), ("Z", "m10p0")]


def test_a_block_that_did_not_carry_an_id_reads_as_ABSENT_not_invented():
    """The same discipline `test_no_macros_reported_and_no_macro_at_all_are_
    DIFFERENT_sentences` checks for the macros, one level over: several of
    these ids are meaningfully 0 (`fAdd`, `wSgConstant`, `m0p001`), so a
    default of 0 for a missing id would silently invent a value rather than
    say nothing was reported."""
    nothing = patch_points.formula_readout("read", 1, {"X": 1}, 79)
    assert nothing["operator"] == "" and nothing["operator_expression"] == ""
    assert nothing["blend"] == ""
    assert nothing["w_contributes"] is False
    assert nothing["w_shape"] == "" and nothing["w_multiplier"] == ""
    assert nothing["axes"][0]["multiplier"] == "", (
        "no config at all — an axis reported by `macros` alone must not "
        "invent a multiplier for it")

    partial = patch_points.formula_readout(
        "read", 1, {"X": 1}, 79, "", {"blend": 3})
    assert partial["blend"] == "psMacro"
    assert partial["operator"] == "", "id 38 was never in this config"
    assert partial["w_contributes"] is False, (
        "idHeightW absent must not read as idHeightW == 0 — both look "
        "identical here by construction, but the OPERATOR line beside it "
        "proves the block was partial rather than complete")


def test_W_contributing_is_read_off_idHeightW_ALONE():
    """`w_contributes` is `idHeightW != 0` and nothing else — `idSgW` naming
    a real shape generator (`wSg1`, not `wSgConstant`) does not by itself
    mean the term is heard; the height is what says whether it is."""
    idle = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"w_shape": 2, "w_height": 0})
    assert idle["w_contributes"] is False and idle["w_shape"] == "wSg1"

    driving = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"w_shape": 2, "w_height": 40})
    assert driving["w_contributes"] is True and driving["w_shape"] == "wSg1"


################################################################################
# The 2026-08-06 extension — Part A of docs/superpowers/specs/
# 2026-08-06-formula-editor-design.md: idNegW, idShapeW's other overload,
# and idSWMacr/idBlMacForm's base.
################################################################################

def test_the_signed_height_reads_off_idHeightW_and_idNegW():
    """`w_height` is `idHeightW`'s own magnitude — hundredths, the header's
    own "-1.00..1.27 in 0.01 steps" — signed by `idNegW`. A missing
    `idNegW` reads positive, the header's own default reading
    (`docs/EAGANMATRIX_FORMULAS.md`'s own table: id 13 absent/0 is "off").
    """
    positive = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"w_height": 42, "w_negative": 0})
    assert positive["w_contributes"] is True
    assert positive["w_height"] == "0.42"

    negative = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"w_height": 42, "w_negative": 1})
    assert negative["w_height"] == "-0.42"

    no_sign = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"w_height": 100})
    assert no_sign["w_height"] == "1.00"

    absent = patch_points.formula_readout("read", 1, {}, 79, "", {})
    assert absent["w_height"] == "" and absent["w_contributes"] is False


def test_idShapeW_reads_a_tap_number_or_an_sg_shape_by_idSgW_s_own_context():
    """The overload the header itself states: `idShapeW` is a delay tap#
    when `idSgW` is `wDelay` (12), an sg shape otherwise. Both readings, the
    four anchors the header names by hand past value 12
    (`wSampHoldA`/`...V`/`...A'`/`...V'`), the digits in between that it
    never does, and the "not used" contexts.
    """
    delay = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"w_shape": 12, "w_shape_accessory": 2})
    assert delay["w_shape_accessory"] == "tap 2"

    shape = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"w_shape": 2, "w_shape_accessory": 4})
    assert shape["w_shape_accessory"] == "wTriangle"

    anchor = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"w_shape": 2, "w_shape_accessory": 13})
    assert anchor["w_shape_accessory"] == "wSampHoldA"
    prime_anchor = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"w_shape": 3, "w_shape_accessory": 56})
    assert prime_anchor["w_shape_accessory"] == "wSampHoldV_"

    unnamed = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"w_shape": 2, "w_shape_accessory": 20})
    assert unnamed["w_shape_accessory"] == "20", (
        "value 20 is never individually named in the header — a digit, "
        "not a computed letter (the same idAncVal discipline)")

    for sgw in (0, 1, 13):  # wSgConstant, wSgGated, wRMS
        not_used = patch_points.formula_readout(
            "read", 1, {}, 79, "", {"w_shape": sgw, "w_shape_accessory": 5})
        assert not_used["w_shape_accessory"] == "", (
            f"idSgW {sgw}: the header says idShapeW is not used here")

    no_shape_id = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"w_shape_accessory": 2})
    assert no_shape_id["w_shape_accessory"] == "", (
        "idSgW itself was never in this block — no context to read idShapeW by")
    absent = patch_points.formula_readout("read", 1, {}, 79, "", {})
    assert absent["w_shape_accessory"] == ""


def test_idSWMacr_and_idBlMacForm_are_ZERO_BASED_MEASURED_2026_08_06():
    """MEASURED against real hardware, firmware 10.52, preset "etalophone":
    `ccMacrUses` (CC 36, previously untried) answered a formula whose OWN
    `idSWMacr` held raw 4 when asked about macro 4 — the SAME shared
    numbering `idXMacr` addresses, one LOWER at every value (`idXMacr`'s
    raw 5 is macro `v`). `dump.FORMULA_CONFIG_IDS`'s own comment carries
    the full account; this is the reading it lands in.
    """
    scaled = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"w_scale": 1, "w_scale_macro": 4})
    assert scaled["w_scale"] == "wMacro"
    assert scaled["w_scale_macro"] == "v"

    # Gated on idScaleW actually saying "macro" — a raw idSWMacr present
    # for some OTHER reason must not be read as a macro name.
    not_macro = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"w_scale": 3, "w_scale_macro": 4})
    assert not_macro["w_scale"] == "wDivFings"
    assert not_macro["w_scale_macro"] == ""

    blend_macro = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"blend": 3, "blend_macro": 3})
    assert blend_macro["blend"] == "psMacro"
    assert blend_macro["blend_macro"] == "iv"

    # "the analog"'s OWN real capture: idBlend 3 (psMacro), idBlMacForm 4 —
    # docs/EAGANMATRIX_FORMULAS.md §3's own id table.
    the_analog = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"blend": 3, "blend_macro": 4})
    assert the_analog["blend_macro"] == "v"

    # idBlMacForm's OTHER meaning — a formula reference, when blend is
    # psForm — stays undecoded: the macro name must not appear.
    formula_ref = patch_points.formula_readout(
        "read", 1, {}, 79, "", {"blend": 2, "blend_macro": 3})
    assert formula_ref["blend"] == "psForm"
    assert formula_ref["blend_macro"] == "", (
        "idBlMacForm's formula-space meaning was never tested — must stay "
        "absent, not guessed")

    absent = patch_points.formula_readout("read", 1, {}, 79, "", {})
    assert absent["w_scale_macro"] == "" and absent["blend_macro"] == ""
    assert absent["w_scale"] == ""


def test_the_prime_bank_reads_apart_from_the_first():
    """A'..V' arrived at firmware 10.30 and is a SEPARATE bank, not a
    decoration — the vendor's own archives encode every value above 22
    twenty-two low for exactly that reason."""
    assert patch_points.formula_readout("read", 1, {"X": 1})["summary"][0] == "A"
    assert patch_points.formula_readout(
        "read", 23, {"X": 1})["summary"].startswith("A'")


################################################################################
# The model, and the join it deliberately does not make
################################################################################

def test_the_model_says_WHICH_formula_it_holds(surface):
    matrix = surface.models.matrix
    matrix.set_formula("read", FORMULA_SELECTOR, {"X": 0, "Y": 1, "Z": 1}, 79, "")

    held = matrix.formula
    assert held["selector"] == FORMULA_SELECTOR
    assert held["held"] is True
    assert held["name"] == "formula E"


def test_the_model_does_NOT_fold_in_the_selection(surface):
    """The join is a BINDING and not a field, and this pins the decision.

    A property that folded the two together would need `formulaChanged`
    emitted from every place the selection or the cells move — five call sites,
    one notifier per property, and a missed one is `dataChanged(…, roles)`
    omitting a role: the model right and the delegate never asking again. So
    `Matrix.formula` answers about the BLOCK and nothing else, and moving the
    selection cannot change a word of it.
    """
    matrix = surface.models.matrix
    matrix.set_formula("read", FORMULA_SELECTOR, {"X": 0, "Y": 1, "Z": 1}, 79, "")
    over_the_formula = dict(matrix.formula)

    matrix.select(*NOT_A_FORMULA_CELL)
    assert dict(matrix.formula) == over_the_formula


def test_the_selected_cell_says_which_formula_it_NAMES(surface):
    matrix = surface.models.matrix
    matrix.select(*FORMULA_CELL)
    assert matrix.selected["formula"] == FORMULA_SELECTOR

    matrix.select(*NOT_A_FORMULA_CELL)
    assert matrix.selected["formula"] == 0, (
        "an axis is not a formula, and 0 must never match a held block")


def test_asking_for_a_formula_takes_the_SELECTED_cell_s_own_value(surface):
    """The button cannot ask about a formula other than the one the band is
    describing, because it does not choose the selector at all."""
    matrix = surface.models.matrix
    asked: list[int] = []
    matrix.formulaRequested.connect(asked.append)

    matrix.select(*FORMULA_CELL)
    matrix.readFormula()
    assert asked == [FORMULA_SELECTOR]


def test_a_cell_that_names_no_formula_asks_for_nothing(surface):
    matrix = surface.models.matrix
    asked: list[int] = []
    matrix.formulaRequested.connect(asked.append)

    matrix.select(*NOT_A_FORMULA_CELL)
    matrix.readFormula()
    matrix.clearSelection()
    matrix.readFormula()

    assert asked == []


################################################################################
# ...AND AT THE PIXELS, because a model test cannot say a model reaches them
################################################################################

def open_the_grid(surface):
    surface.models.view.page = "points"
    run_for(0.05)


def lane(surface):
    return probe.named(surface.matrix_window, "matrixFormulaLine")


def test_the_macros_are_ON_SCREEN_beside_the_cell_that_names_them(surface):
    open_the_grid(surface)
    surface.models.matrix.select(*FORMULA_CELL)
    surface.models.matrix.set_formula("read", FORMULA_SELECTOR,
                                      {"X": 0, "Y": 12, "Z": 1}, 79, "")
    run_for(0.05)

    shown = lane(surface)
    assert shown is not None and shown.isVisible()
    assert "Y m12" in shown.property("text")
    surface.assert_quiet()


def test_A_BLOCK_FOR_ANOTHER_FORMULA_IS_NOT_DRAWN(surface):
    """THE FAILURE THIS WHOLE FEATURE HAD TO NOT HAVE.

    The device is holding formula B's block and the finger is on a cell that
    names formula E. Everything upstream is correct — the block is real, it is
    attributed, it arrived from the instrument — and drawing it would still be
    a lie, because the caption beside it says E. The binding compares, and what
    the cell HOLDS goes while what it IS stays: the reading two items to the
    left still says `formula E`.
    """
    open_the_grid(surface)
    surface.models.matrix.select(*FORMULA_CELL)
    surface.models.matrix.set_formula("read", 2, {"X": 0, "Y": 12, "Z": 1},
                                      79, "")
    run_for(0.05)

    shown = lane(surface)
    assert "m12" not in shown.property("text"), (
        "formula B's macros were drawn beside a cell naming formula E")
    assert shown.property("text") == "macros not read"
    band = probe.named(surface.matrix_window, "matrixPointBand")
    assert "formula E" in _texts(band), (
        "what the cell IS must stay; only what it HOLDS goes")


def test_A_BLOCK_IS_NOT_DRAWN_BESIDE_A_CELL_THAT_NAMES_NO_FORMULA(surface):
    """`0 === 0` must never read as agreement. A cell holding `X (pitch)` names
    no formula and a readout holding none has selector 0, and a comparison that
    let those two match would draw a block over every non-formula cell."""
    open_the_grid(surface)
    surface.models.matrix.select(*NOT_A_FORMULA_CELL)
    surface.models.matrix.set_formula("read", FORMULA_SELECTOR,
                                      {"X": 0, "Y": 12, "Z": 1}, 79, "")
    run_for(0.05)

    assert not lane(surface).isVisible()
    assert not probe.named(surface.matrix_window, "matrixFormula").isVisible(), (
        "there is nothing to read for a cell that names no formula")


def test_the_button_is_OFFERED_over_a_formula_and_REACTS(surface):
    """An inert control is indistinguishable from a broken one, and the sweep
    over this page only meets this button when its wandering selection happens
    to land on a formula cell. Named here so it is met every run."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest

    from .surface import appearance

    open_the_grid(surface)
    surface.models.matrix.select(*FORMULA_CELL)
    run_for(0.05)

    button = probe.named(surface.matrix_window, "matrixFormula")
    assert button.isVisible() and button.height() >= 28

    at = button.mapToScene(QPointF(button.width() / 2, button.height() / 2))
    point = QPoint(int(at.x()), int(at.y()))
    before = appearance(button)
    QTest.mousePress(surface.matrix_window, Qt.LeftButton, Qt.NoModifier, point)
    run_for(0.006)
    during = appearance(button)
    QTest.mouseRelease(surface.matrix_window, Qt.LeftButton, Qt.NoModifier, point)
    run_for(0.006)

    assert before != during, "FORMULA looks identical while held"


def test_the_button_s_EDGE_is_1px_AT_REST_and_2px_when_it_has_a_verdict(surface):
    """The edge is the whole of what says whether the question is still open,
    and it is keyed off a BOOLEAN rather than off `verdict === Theme.wellEdge`.

    That comparison was checked and it works — this Qt compares two `color`
    values by value, and the resting edge really did come back 1px through it.
    It is not used, because it makes the WIDTH depend on two colours being
    distinguishable instead of on the state, and this is what would catch the
    day that stopped being true. Named properties because a `border` group
    crosses to Python as a `QQuickPen` and cannot be read.
    """
    open_the_grid(surface)
    surface.models.matrix.select(*FORMULA_CELL)
    run_for(0.05)

    button = probe.named(surface.matrix_window, "matrixFormula")
    assert button.property("edgeWidth") == 1, (
        "the resting edge is 2px — the verdict comparison is not comparing")

    surface.models.matrix.set_formula("read", FORMULA_SELECTOR,
                                      {"X": 0, "Y": 12, "Z": 1}, 79, "")
    run_for(0.05)
    assert button.property("edgeWidth") == 2


def test_the_lane_and_the_button_LEAVE_while_the_picker_is_up(surface):
    """The picker's question is what the cell BECOMES, and its own row needs
    the width — CANCEL alone is 168px. A readout about what the cell currently
    is would be answering a question nobody asked, in the space the answer
    needs."""
    open_the_grid(surface)
    surface.models.matrix.select(*FORMULA_CELL)
    surface.models.matrix.set_formula("read", FORMULA_SELECTOR,
                                      {"X": 0, "Y": 12, "Z": 1}, 79, "")
    run_for(0.05)
    assert lane(surface).isVisible()

    surface.models.matrix.beginPick()
    run_for(0.05)

    assert not lane(surface).isVisible()
    assert not probe.named(surface.matrix_window, "matrixFormula").isVisible()


def test_NOTHING_ON_THE_BAND_MOVED_TO_MAKE_ROOM(surface):
    """A MODAL'S CONTENT IS NOT ITS PANEL HEIGHT and it fails SILENTLY — the
    QML clips, so a row is simply not there. The band is a fixed 42px and the
    only axis with any give is horizontal, so what has to be measured is that
    MUTE has not been pushed anywhere new IT DOES NOT OWN and that nothing
    runs past the edge.

    RE-MEASURED 2026-08-07: `MatrixPointBand.qml` gained a SECOND cluster
    (RESET/HELP/VERIFY/PARK, docs/superpowers/specs/archive/2026-08-07-matrix-
    window-declutter-design.md), docked at the band's own right edge behind
    a hairline divider — `actions` (FORMULA/MUTE) no longer owns that edge
    itself, and now sits just to the divider's LEFT instead. Band 1280x42;
    the page cluster is 938..1272 (RESET 88, HELP 64, VERIFY 84, PARK 80,
    6px gaps), the divider 925..926, and `actions` 707..913 — 116 of
    FORMULA, 6 of gap, 84 of MUTE, MUTE now starting at 829 (was 1188,
    flush to the band's own edge, before the cluster arrived). The lane is
    anchored on both sides, so it can only ever be what is left over.
    """
    open_the_grid(surface)
    surface.models.matrix.select(*FORMULA_CELL)
    surface.models.matrix.set_formula("read", FORMULA_SELECTOR,
                                      {"X": 0, "Y": 12, "Z": 1}, 79, "")
    run_for(0.05)

    band = probe.named(surface.matrix_window, "matrixPointBand")
    mute = probe.named(surface.matrix_window, "matrixMute")
    button = probe.named(surface.matrix_window, "matrixFormula")
    shown = lane(surface)

    assert band.height() == 42
    right_edge = mute.mapToItem(band, mute.position() * 0).x() + mute.width()
    assert right_edge <= band.width(), "MUTE ran off the band"
    assert mute.mapToItem(band, mute.position() * 0).x() == 829, (
        "MUTE moved — the band's right-hand budget has changed")
    lane_right = shown.mapToItem(band, shown.position() * 0).x() + shown.width()
    assert lane_right <= button.mapToItem(band, button.position() * 0).x(), (
        "the readout lane overlaps the buttons")
    surface.assert_quiet()


def _texts(item) -> list[str]:
    """Every string drawn under one item. `findChildren` walks the QOBJECT tree
    and a Repeater delegate's contents are not in it, so this walks
    `childItems()` — which is also what "is it on screen" means."""
    found = []
    stack = [item]
    while stack:
        current = stack.pop()
        text = current.property("text")
        if isinstance(text, str) and text and current.isVisible():
            found.append(text)
        stack.extend(current.childItems())
    return found


################################################################################
# THE FORMULA'S OWN FACE, ON THE ORDINARY GRID (2026-08-05)
#
# §3.4's fuller read — letter, operator, four axis rows, blend — reachable
# from the point band's own FORMULA button once a read is known.
# `FormulaFace.qml` is the one implementation; these tests are about the
# GRID's own state machine around it — `Matrix.formulaDetail` as one more
# occupant of the grid's rectangle.
################################################################################

def test_beginFormulaDetail_is_refused_with_nothing_selected(surface):
    """Same guard as `beginPick` — there is nothing to describe."""
    matrix = surface.models.matrix
    matrix.clearSelection()
    matrix.beginFormulaDetail()
    assert not matrix.formulaDetail


def test_the_detail_opens_only_once_the_button_says_the_read_is_known(surface):
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(*FORMULA_CELL)

    # Nothing read yet: the guard in `beginFormulaDetail` is a backstop, but
    # the button itself must not call it before `readFormula` has answered.
    matrix.beginFormulaDetail()
    assert not matrix.formulaDetail, (
        "opened before anything was known — there is nothing to show yet")

    matrix.set_formula("read", FORMULA_SELECTOR, {"X": 0, "Y": 12, "Z": 1},
                       79, "")
    matrix.beginFormulaDetail()
    assert matrix.formulaDetail
    run_for(0.05)

    view = probe.named(surface.matrix_window, "matrixFormulaDetail")
    assert view.isVisible()
    face = probe.named(surface.matrix_window, "formulaFace")
    assert face.isVisible()
    surface.assert_quiet()


def test_the_face_shows_the_operator_W_chain_and_blend_off_the_real_capture(
        surface):
    """The 2026-08-06 extension, at the pixels. `ANALOG_A_CONFIG` is formula
    A of "the analog", named — the operator (`fAdd — W+X+Y+Z`), W's own
    drive chain (idle: `idHeightW` is 0 in this capture, even though `idSgW`
    names a real shape), each axis's own multiplier, and the blend
    (`psMacro`). `_texts()` walks `childItems()` rather than `findChildren`
    because a `Repeater` delegate's contents are not on the QOBJECT tree.
    """
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(*FORMULA_CELL)
    matrix.set_formula("read", FORMULA_SELECTOR, {"X": 0, "Y": 1, "Z": 1},
                       79, "", ANALOG_A_CONFIG)
    matrix.beginFormulaDetail()
    run_for(0.05)

    face = probe.named(surface.matrix_window, "formulaFace")
    assert face.isVisible()
    shown = _texts(face)
    assert any("fAdd" in t and "W+X+Y+Z" in t for t in shown), shown
    assert any(t.startswith("W") and "idle" in t and "wSgConstant" in t
               and "m10p0" in t for t in shown), shown
    assert any(t.startswith("X") and "m1p0" in t for t in shown), shown
    assert any(t.startswith("Y") and "m10p0" in t for t in shown), shown
    assert any(t == "blend  psMacro" for t in shown), shown
    surface.assert_quiet()


def test_the_face_shows_the_2026_08_06_rows(surface):
    """Part A of docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md,
    at the pixels — `FORMULA_ROW_DEMO_CONFIG` puts every new field in its
    non-default state at once: the signed height and the shape's own
    accessory join W's existing line, a new W SCALE line appears (gated on
    `idScaleW` not being the default), and the blend line grows its own
    macro name.
    """
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(*FORMULA_CELL)
    matrix.set_formula("read", FORMULA_SELECTOR, {"X": 0, "Y": 1, "Z": 1},
                       79, "", FORMULA_ROW_DEMO_CONFIG)
    matrix.beginFormulaDetail()
    run_for(0.05)

    face = probe.named(surface.matrix_window, "formulaFace")
    assert face.isVisible()
    shown = _texts(face)
    assert any(t.startswith("W") and "drives" in t and "wSg1" in t
               and "wTriangle" in t and "m10p0" in t and "height -0.42" in t
               for t in shown), shown
    assert any(t == "W scale  wMacro  i" for t in shown), shown
    assert any(t == "blend  psMacro  iii" for t in shown), shown
    surface.assert_quiet()


def test_the_W_SCALE_row_stays_hidden_at_its_default(surface):
    """`wNone` is `idScaleW`'s own default and the common case — the same
    "nothing to say" gate `blend`'s own row already uses for an absent
    `idBlend`."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(*FORMULA_CELL)
    matrix.set_formula("read", FORMULA_SELECTOR, {"X": 0, "Y": 1, "Z": 1},
                       79, "", ANALOG_A_CONFIG)
    matrix.beginFormulaDetail()
    run_for(0.05)

    face = probe.named(surface.matrix_window, "formulaFace")
    shown = _texts(face)
    assert not any(t.startswith("W scale") for t in shown), shown
    surface.assert_quiet()


def test_the_grid_and_the_navigator_column_headings_LEAVE_while_it_is_up(
        surface):
    """The same discipline HELP/ADD SOURCE/STASH already hold — one
    occupant of the rectangle."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(*FORMULA_CELL)
    matrix.set_formula("read", FORMULA_SELECTOR, {"X": 0, "Y": 12, "Z": 1},
                       79, "")
    matrix.beginFormulaDetail()
    run_for(0.05)

    assert not probe.named(surface.matrix_window, "matrixGrid").isVisible()
    # The point band itself STAYS — "the selected-point band stays
    # underneath saying which cell is being edited", the same argument
    # picking's own borrowed rectangle makes.
    assert probe.named(surface.matrix_window, "matrixPointBand").isVisible()
    surface.assert_quiet()


def test_a_different_selection_closes_an_open_detail(surface):
    """The face is about THIS cell's formula — the same reasoning that
    already closes the picker on a new selection, restated for this state:
    a new cell is a new question."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(*FORMULA_CELL)
    matrix.set_formula("read", FORMULA_SELECTOR, {"X": 0, "Y": 12, "Z": 1},
                       79, "")
    matrix.beginFormulaDetail()
    assert matrix.formulaDetail

    matrix.select(*NOT_A_FORMULA_CELL)
    assert not matrix.formulaDetail, (
        "the detail stayed open describing a cell nobody is looking at")


def test_tapping_FORMULA_progresses_ASK_then_OPEN_then_CLOSE(surface):
    """One button, three taps, no separate control anywhere: ask (nothing
    known), open the fuller face (known), close it (already open) — and a
    fourth tap re-opens rather than re-asking, because the answer is still
    the one the band is describing."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(*FORMULA_CELL)
    run_for(0.05)

    asked: list[int] = []
    matrix.formulaRequested.connect(asked.append)

    button = probe.named(surface.matrix_window, "matrixFormula")
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest

    def tap():
        at = button.mapToScene(QPointF(button.width() / 2, button.height() / 2))
        point = QPoint(int(at.x()), int(at.y()))
        QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier, point)
        run_for(0.05)

    tap()
    assert asked == [FORMULA_SELECTOR], "the first tap must ask"
    assert not matrix.formulaDetail, "nothing is known yet — there is no face"

    matrix.set_formula("read", FORMULA_SELECTOR, {"X": 0, "Y": 12, "Z": 1},
                       79, "")
    run_for(0.02)

    tap()
    assert matrix.formulaDetail, "the second tap, now known, must open the face"
    assert asked == [FORMULA_SELECTOR], "opening a known answer must not re-ask"

    tap()
    assert not matrix.formulaDetail, "the third tap must close it"

    tap()
    assert matrix.formulaDetail, "a fourth tap re-opens rather than re-asking"
    assert asked == [FORMULA_SELECTOR], "the answer was already known — still no re-ask"
    surface.assert_quiet()


################################################################################
# THE VALUE PICKER'S OWN DOOR (2026-08-06): A LONG-PRESS ON A SWATCH
#
# A SECOND way onto `FormulaFace`, alongside the point band's three-tap
# FORMULA button (above). It is a HOLD rather than a tap, and it is about
# the SWATCH under the finger — `value_palette()`'s own FORMULA/FORMULA' rows in the
# picker — never the selected cell's current value, which is what
# `SWATCH_FORMULA_A` being independent of `FORMULA_CELL`/`FORMULA_SELECTOR`
# above is for: a test that let the two collide could not tell "the peek
# reads the swatch" apart from "the peek reads the selection".
#
# `Matrix.beginFormulaPeek`/`cancelFormulaPeek` are asserted at the MODEL
# level; the gesture itself — the Timer in `MatrixCell.qml`, the guard that
# keeps a completed long-press from ALSO committing the swatch it rode in
# on — is asserted AT THE PIXELS, the same split `test_formula_read.py`'s
# own header states for the three-tap button.
################################################################################

def open_the_picker(surface, select=NOT_A_FORMULA_CELL):
    """MATRIX, with the value picker open over an arbitrary cell — the
    swatch under a long-press has nothing to do with which cell happens to
    be selected, so any connected address does."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(*select)
    matrix.beginPick()
    run_for(0.05)
    return probe.named(surface.matrix_window, "detailPointsBand")


def swatch_with_value(band, value):
    cells = descend(band, lambda item: item.objectName() == "matrixCell")
    return next(c for c in cells
               if (c.property("entry") or {}).get("value") == value)


def _press_and_hold(surface, item):
    """Press down on `item`'s centre; returns the point, so the matching
    `_release` lands on the identical pixel."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest
    at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    point = QPoint(int(at.x()), int(at.y()))
    QTest.mousePress(surface.matrix_window, Qt.LeftButton, Qt.NoModifier, point)
    return point


def _release(surface, point):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    QTest.mouseRelease(surface.matrix_window, Qt.LeftButton, Qt.NoModifier, point)


def test_a_long_press_on_a_formula_swatch_shows_ITS_OWN_face(surface):
    """The whole feature: hold the swatch, the popup opens OVER the picker,
    and it asks about the SWATCH's own selector — never the selected cell's,
    which here (`NOT_A_FORMULA_CELL`) names no formula at all.
    """
    matrix = surface.models.matrix
    band = open_the_picker(surface)
    assert matrix.selected["formula"] == 0, (
        "the fixture's own selection must name no formula, or a pass here "
        "could not tell the peek apart from the selected cell's own")

    asked: list[int] = []
    matrix.formulaRequested.connect(asked.append)

    cell = swatch_with_value(band, SWATCH_FORMULA_A)
    point = _press_and_hold(surface, cell)
    run_for(0.5)                # past the 450ms threshold

    assert matrix.formulaPeek == SWATCH_FORMULA_A, (
        "holding the swatch past the threshold did not arm the peek")
    assert asked == [SWATCH_FORMULA_A], "the peek must ask about the SWATCH"
    popup = probe.named(surface.matrix_window, "matrixFormulaPeek")
    assert popup.isVisible()

    # The answer, exactly as `test_the_macros_are_ON_SCREEN_beside_the_
    # cell_that_names_them` above seeds it — direct, with no real wire.
    matrix.set_formula("read", SWATCH_FORMULA_A, {"X": 0, "Y": 1, "Z": 1},
                       79, "")
    run_for(0.02)

    face = probe.named(surface.matrix_window, "matrixFormulaPeekFace")
    assert face.isVisible()
    assert any(t == "formula A" for t in _texts(face)), _texts(face)

    _release(surface, point)
    run_for(0.05)
    assert matrix.formulaPeek == 0, "releasing must end the peek"
    assert not popup.isVisible()
    assert matrix.picking, "the peek must not have closed the picker"
    surface.assert_quiet()


def test_releasing_the_peek_commits_NOTHING(surface):
    """A peek is not a choice. Holding past the threshold and lifting must
    not set the cell to the swatch that was held — only a QUICK tap does
    that, which the next test covers."""
    matrix = surface.models.matrix
    band = open_the_picker(surface)

    committed: list = []
    matrix.valueRequested.connect(lambda *a: committed.append(a))

    cell = swatch_with_value(band, SWATCH_FORMULA_A)
    point = _press_and_hold(surface, cell)
    run_for(0.5)
    assert matrix.formulaPeek == SWATCH_FORMULA_A

    _release(surface, point)
    run_for(0.05)

    assert committed == [], (
        "lifting the finger after a peek committed the swatch's value — "
        "a peek must never choose")
    assert matrix.picking, "the picker closed on its own"
    surface.assert_quiet()


def test_a_quick_tap_on_a_formula_swatch_STILL_SELECTS_and_shows_no_popup(
        surface):
    """The ordinary gesture is unaffected. A tap well under the threshold
    must commit the value exactly as it always has, and the popup must
    never have appeared at all."""
    matrix = surface.models.matrix
    band = open_the_picker(surface)

    committed: list = []
    matrix.valueRequested.connect(lambda *a: committed.append(a))
    asked: list[int] = []
    matrix.formulaRequested.connect(asked.append)

    cell = swatch_with_value(band, SWATCH_FORMULA_A)
    point = _press_and_hold(surface, cell)
    run_for(0.02)                # well under the 450ms threshold
    _release(surface, point)
    run_for(0.05)

    assert matrix.formulaPeek == 0, "a quick tap must never arm the peek"
    assert asked == [], "a quick tap must not ask the instrument anything"
    assert len(committed) == 1 and committed[0][2] == SWATCH_FORMULA_A, (
        "a quick tap on a formula swatch must still commit it")
    assert not matrix.picking, "committing a value must still close the picker"
    surface.assert_quiet()


def test_a_long_press_on_a_NON_formula_swatch_shows_nothing(surface):
    """Nothing to peek at, so nothing happens — and the swatch stays
    ordinarily tappable: releasing after a long hold still commits it,
    the same gesture a quick tap makes once nothing armed a peek in
    between. NOT a dead gesture with no case: the swatch is still live,
    only the extra popup is absent."""
    matrix = surface.models.matrix
    band = open_the_picker(surface)

    committed: list = []
    matrix.valueRequested.connect(lambda *a: committed.append(a))
    asked: list[int] = []
    matrix.formulaRequested.connect(asked.append)

    cell = swatch_with_value(band, SWATCH_CONSTANT_1)
    assert not cell.property("formulaSwatch"), (
        "the fixture's own swatch must not be a formula — or this test "
        "is not exercising the plain-value path at all")
    point = _press_and_hold(surface, cell)
    run_for(0.5)                 # past the threshold — nothing must arm

    assert matrix.formulaPeek == 0
    assert asked == []
    assert not probe.named(surface.matrix_window, "matrixFormulaPeek").isVisible()

    _release(surface, point)
    run_for(0.05)

    assert len(committed) == 1 and committed[0][2] == SWATCH_CONSTANT_1, (
        "a long hold on a plain swatch, released, must still commit it — "
        "there is simply nothing to peek at along the way")
    surface.assert_quiet()


def test_beginFormulaPeek_is_refused_off_the_picker(surface):
    """The picker's own state, and nothing else — the backstop `Matrix`
    keeps beside the QML gate, the same discipline every other `beginX` in
    that file follows."""
    matrix = surface.models.matrix
    assert not matrix.picking

    asked: list[int] = []
    matrix.formulaRequested.connect(asked.append)

    matrix.beginFormulaPeek(SWATCH_FORMULA_A)
    assert matrix.formulaPeek == 0
    assert asked == []


@pytest.mark.parametrize("selector", [-1, 0, 45, 128])
def test_beginFormulaPeek_is_refused_for_a_selector_no_swatch_can_name(
        surface, selector):
    matrix = surface.models.matrix
    open_the_picker(surface)

    asked: list[int] = []
    matrix.formulaRequested.connect(asked.append)

    matrix.beginFormulaPeek(selector)
    assert matrix.formulaPeek == 0
    assert asked == []


def test_beginFormulaPeek_does_not_reask_if_already_held(surface):
    """`browseFormula`'s own no-re-ask rule, restated for the peek — a
    block already held for this selector answers the popup at once."""
    matrix = surface.models.matrix
    open_the_picker(surface)
    matrix.set_formula("read", SWATCH_FORMULA_A, {"X": 0, "Y": 1, "Z": 1},
                       79, "")

    asked: list[int] = []
    matrix.formulaRequested.connect(asked.append)

    matrix.beginFormulaPeek(SWATCH_FORMULA_A)
    assert matrix.formulaPeek == SWATCH_FORMULA_A
    assert asked == [], "the answer was already held — this must not re-ask"


def test_a_second_peek_for_a_different_selector_does_not_show_the_first_answer(
        surface):
    """The exact hazard `FormulaFace`'s own `selector` comparison exists to
    prevent, one level up: peeking A, getting an answer, then peeking a
    SECOND swatch (with no answer for it yet) must not go on describing
    A's block — `Matrix.formula.selector` has to move to the new selector
    at once, the same guard `test_a_dump_describing_a_DIFFERENT_formula_is_
    not_an_answer` pins for the ordinary ask.
    """
    matrix = surface.models.matrix
    open_the_picker(surface)
    matrix.beginFormulaPeek(SWATCH_FORMULA_A)
    matrix.set_formula("read", SWATCH_FORMULA_A, {"X": 0, "Y": 1, "Z": 1},
                       79, "")
    assert matrix.formula["selector"] == SWATCH_FORMULA_A
    assert matrix.formula["held"] is True

    other = SWATCH_FORMULA_A + 1
    matrix.beginFormulaPeek(other)
    assert matrix.formulaPeek == other
    # The engine has not answered YET — simulated exactly as it publishes
    # the instant `ccFormSel` moves (`FormulaRead(state="reading", ...)`,
    # `request_formula`'s own first act), rather than trusting the
    # asynchronous round trip a Surface's faked router may or may not
    # complete on its own.
    matrix.set_formula("reading", other, {}, 0, "reading formula…")
    assert matrix.formula["selector"] == other
    assert matrix.formula["held"] is False, (
        "the second formula has no answer yet — it must read as UNKNOWN, "
        "never inherit the first one's block")


def test_cancelPick_ends_an_outstanding_peek(surface):
    """A peek is a state of the PICKER and cannot outlive it — CANCEL, a
    committed `setValue`, or a preset change (`reopen`) all funnel through
    `cancelPick`, and this is the one test of that funnel."""
    matrix = surface.models.matrix
    open_the_picker(surface)
    matrix.beginFormulaPeek(SWATCH_FORMULA_A)
    assert matrix.formulaPeek == SWATCH_FORMULA_A

    matrix.cancelPick()
    assert matrix.formulaPeek == 0
    assert not matrix.picking


def test_cancelFormulaPeek_is_a_no_op_with_nothing_held(surface):
    matrix = surface.models.matrix
    changed: list = []
    matrix.formulaPeekChanged.connect(lambda: changed.append(1))

    matrix.cancelFormulaPeek()
    assert changed == [], "cancelling nothing still emitted a change"
