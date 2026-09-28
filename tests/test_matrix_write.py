################################################################################
# test_matrix_write.py — the one write into a patch point, and its refusals.
#
# NOTHING HERE TOUCHES AN INSTRUMENT. A `Router` with a recording transport is
# what the engine sends into, so "what would go on the wire" is a list of mido
# messages a test can read — which is the only way to assert the thing that
# actually matters here: that a write is THREE MESSAGES stating their own
# address, and that it does not go out at all when the recall gate is shut.
#
# ─── WHY THE GATE IS THE FIRST TEST ─────────────────────────────────────────
#
# NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY. The Osmose "goes insane and
# requires a reboot" — a reboot of the instrument, not a glitch — and this is
# the newest thing in the system that can put bytes on the wire. It goes through
# `Driver.send` for that reason and for no other, and a refusal is REPORTED
# rather than queued: a value can wait out a recall because the newest one wins
# anyway, but an edit that landed a second and a half later, after the preset had
# changed under it, would be an edit to a different sound.
################################################################################

import pytest

from osmose.core import events as ev
from osmose.core.conversation import Facet
from osmose.wire import haken
from osmose.wire.dump import Cell, Dump

from .test_engine import Panel


@pytest.fixture
def panel(param_map, tmp_path):
    """The engine's own harness — `Panel`, from `test_engine.py`.

    Reused rather than rebuilt: it already models the shell's two timers as
    `tick()` and `pulse()`, answers the startup handshake and records what
    reached the port. A second approximation of it here would be a second thing
    to keep in step with the engine, and this file is about three messages.
    """
    from osmose.store.presets import PresetDatabase

    built = Panel(param_map,
                  store=PresetDatabase(f"sqlite:///{tmp_path / 'w.db'}"))
    yield built
    built.engine.close()


def written(panel) -> list:
    return panel.events(ev.PatchWrite)


def matrix_messages(panel) -> list:
    """What went out on channel 16 for the matrix — ccRow, ccCol, ccMatOp.

    Filtered rather than asserted whole: the engine also sends the ConfigToMidi
    poke and the idle poll's `ccTask`, and a test that asserted on the raw list
    would fail whenever an unrelated periodic came due.
    """
    matrix_ccs = {int(haken.CC.ROW), int(haken.CC.COL), int(haken.CC.MAT_OP),
                  int(haken.CC.MAT_VAL), int(haken.CC.MAT_DEC_HI),
                  int(haken.CC.MAT_DEC_LO)}
    return [m for m in panel.wire.sent
            if m.type == "control_change" and m.control in matrix_ccs]


def a_dump_with(cells) -> Dump:
    return Dump(cells=dict(cells), matrix={1: 0}, streams_seen={0, 1, 20},
                complete=True, message_count=650)


################################################################################
# The gate
################################################################################

def test_a_write_does_not_go_out_while_a_preset_is_loading(panel):
    """The one rule this instrument does not forgive.

    It goes through `Driver.send` for this and for no other reason. The clock
    master is the cautionary tale: its pulse timer is its own, so nothing
    gating the flush path applied to it and it pushed 48 messages a second
    straight through every recall.
    """
    panel.engine._driver.recall_gate.close()

    assert panel.engine.set_cell_mute(13, 13, True) is False
    assert matrix_messages(panel) == [], "bytes left the port during a recall"

    refusals = written(panel)
    assert [e.state for e in refusals] == ["refused"]
    assert "preset" in refusals[0].note, (
        "a refusal has to say WHICH refusal it was — 'the instrument is not "
        "there' and 'a preset is loading' lead to different things to do next")


def test_a_write_with_no_instrument_is_refused_and_says_so(param_map, tmp_path):
    """The patch detail stays live with nothing plugged in, BY DESIGN — it
    reads from the local database and is worth opening. So the refusal has to
    be here rather than in a control the surface disabled."""
    from osmose.store.presets import PresetDatabase

    absent = Panel(param_map, device=False,
                   store=PresetDatabase(f"sqlite:///{tmp_path / 'none.db'}"))
    try:
        assert absent.engine.set_cell_mute(13, 13, True) is False
        assert [e.state for e in written(absent)] == ["refused"]
        assert "not there" in written(absent)[0].note
    finally:
        absent.engine.close()


def test_an_address_off_the_matrix_is_refused_before_anything_is_built(panel):
    """`haken._check_address` is the one statement of the bounds, and the
    ValueError out of it must reach the surface as a sentence rather than as a
    traceback out of a signal handler."""
    assert panel.engine.set_cell_mute(99, 13, True) is False
    assert matrix_messages(panel) == []
    assert [e.state for e in written(panel)] == ["refused"]


################################################################################
# What actually goes on the wire
################################################################################

def test_a_mute_is_three_messages_that_state_their_own_address(panel):
    """THE CURSOR IS NOT TRUSTED AND IS NOT USED.

    The device holds ccRow and ccCol between messages, and its own dumps move
    them ~25 times each — so eliding an unchanged one would be right until the
    idle poll answered, and then would aim at whatever the dump left behind.
    `matSetMute` acts "on ccRow,ccCol matrix point" and this restates both in
    the same breath as the operation.

    NO `matSelPos` ANYWHERE, which is the other half. It is the protocol's one
    handshake and this instrument does not implement it — measured 2026-08-02,
    six seconds, both ports, no reply of any kind — so sending one would move a
    cursor nothing can read back and buy nothing at all.
    """
    assert panel.engine.set_cell_mute(13, 13, True) is True

    assert [(m.control, m.value) for m in matrix_messages(panel)] == [
        (int(haken.CC.ROW), 13),
        (int(haken.CC.COL), 13),
        (int(haken.CC.MAT_OP), int(haken.MatOp.SET_MUTE)),
    ]
    assert all(m.channel == haken.CH_CONFIG for m in matrix_messages(panel))

    panel.wire.sent.clear()
    panel.engine.set_cell_mute(13, 13, False)
    assert matrix_messages(panel)[-1].value == int(haken.MatOp.CLEAR_MUTE)


def test_a_MUTE_sends_no_value_and_no_matSelPos(panel):
    """A mute touches the flag and nothing else, and aims at no cursor.

    IT WAS `test_no_ccMatVal_IS_EVER_SENT` UNTIL 2026-08-03. `ccMatVal` was the
    form the Haken Editor never uses and nobody had proved, so nothing was
    allowed to send one at all — and then `probe_matrix_write.py commit` sent
    one to this instrument and it landed, reversibly, with all 31 patch points
    identical either side. So the prohibition is gone and what is left is the
    narrower fact worth keeping: `matSetMute` explicitly does not touch what a
    cell holds, so a mute that carried a value would be writing something
    nobody asked it to.

    `matSelPos` stays refused for a different reason and forever: it is
    attested and USELESS here, because the reply it exists for does not come.
    """
    panel.engine.set_cell_mute(13, 13, True)
    panel.engine.set_cell_mute(0, 0, False)
    sent = matrix_messages(panel)
    assert not [m for m in sent if m.control == int(haken.CC.MAT_VAL)]
    assert not [m for m in sent
                if m.control == int(haken.CC.MAT_OP)
                and m.value in (int(haken.MatOp.SELECT_POS),
                                int(haken.MatOp.BEGIN_POS),
                                int(haken.MatOp.TOGGLE_MUTE))]


def test_a_write_reports_SENT_and_never_DONE(panel):
    """The Osmose acknowledges nothing, so "sent" is the honest end of it and
    a control saying "done" would be claiming a fact nobody has.

    IT USED TO SAY `VERIFY`, and that stopped being true on 2026-08-03 when the
    readback became automatic — telling somebody to press a button that is
    about to press itself is worse than saying nothing. The words that must
    NEVER appear are the ones that claim the device agreed, and those are what
    this asserts now: the note may promise a reading and may not report one.
    """
    panel.engine.set_cell_mute(13, 13, True)
    said = written(panel)
    assert [e.state for e in said] == ["sent"]
    note = said[0].note.lower()
    assert "acknowledges nothing" in note
    assert "reading back" in note, (
        "the note does not say what happens next; the readback is debounced "
        "and silent, so the panel saying so is the only account of it")
    for claim in ("done", "confirmed", "saved", "stored"):
        assert claim not in note, (
            f"an unacknowledged write's note contains {claim!r} — this "
            f"instrument replies to nothing, so there is no such fact")


def test_a_write_marks_the_preset_as_no_longer_AS_IT_LOADS(panel):
    """Same rule as `set_value`, and it is the STORE's rather than the wire's:
    a cached snapshot has to mean "what you get when you recall this", or
    recalling would restore somebody's edit and the dump would contradict it
    1.4 s later.

    `Wait.clean` is where it lives — structurally scoped to one recall, so a
    mute made under one preset cannot mark the next one dirty. Asserted through
    a real recall rather than by reading the flag cold, because with no wait
    outstanding `note_user_send` correctly does nothing at all.
    """
    panel.engine.recall(30, 0)
    assert panel.engine._conversation._wait.clean is True

    panel.engine._driver.open_gate()          # the device has finished loading
    panel.engine.set_cell_mute(13, 13, True)

    assert panel.engine._conversation._wait.clean is False, (
        "a matrix edit left the recall looking clean, so its dump would be "
        "filed as the preset's own state")


################################################################################
# Verifying — the only confirmation there is
################################################################################

def test_verify_with_nothing_written_says_so_and_asks_for_no_dump(panel):
    """~605 messages is not something to spend on a question nobody asked."""
    before = len(panel.wire.sent)
    assert panel.engine.verify_patch() is False
    assert [e.state for e in written(panel)] == ["idle"]
    assert len(panel.wire.sent) == before


def test_a_dump_that_agrees_CONFIRMS(panel):
    panel.engine.set_cell_mute(13, 13, True)
    panel.engine.verify_patch()

    panel.engine._apply_facets(
        a_dump_with({(13, 13): Cell(value=46, muted=True)}), Facet.RIBBON)

    assert [e.state for e in written(panel)][-1] == "confirmed"


def test_a_dump_that_DISAGREES_names_the_cell(panel):
    """A DISAGREEMENT IS A FINDING AND NOT AN ERROR. `set_cell_mute` has never
    been sent to this instrument, and the preserve flags mean a write can be
    accepted, read back correct, and reverted by the next preset load — which
    is a third fact again and the one `probe_preserve.py` exists for."""
    panel.engine.set_cell_mute(13, 13, True)
    panel.engine.verify_patch()

    panel.engine._apply_facets(
        a_dump_with({(13, 13): Cell(value=46, muted=False)}), Facet.RIBBON)

    verdict = written(panel)[-1]
    assert verdict.state == "disagreed"
    assert "Direct1" in verdict.note and "OscFilF1" in verdict.note


def test_a_verify_answers_even_when_the_patch_did_not_CHANGE(panel):
    """`_publish_ribbon` is gated on the cells having MOVED, and a write the
    device ignored outright moves nothing. A verify that silently never
    answered because the patch came back identical is the worst possible
    reading of "no reply" — so the judgement hangs off `_apply_facets` and not
    off the publish."""
    unchanged = {(13, 13): Cell(value=46, muted=False)}
    panel.engine._apply_facets(a_dump_with(unchanged), Facet.RIBBON)

    panel.engine.set_cell_mute(13, 13, True)
    panel.engine.verify_patch()
    panel.engine._apply_facets(a_dump_with(unchanged), Facet.RIBBON)

    assert [e.state for e in written(panel)][-1] == "disagreed"


def test_a_dump_ARRIVING_UNASKED_does_not_report_a_verdict(panel):
    """The idle poll brings one every ten seconds. A verdict per poll would
    turn the button's answer into background chatter, and the state it left on
    the panel would be about a question nobody asked."""
    panel.engine.set_cell_mute(13, 13, True)
    before = len(written(panel))

    panel.engine._apply_facets(
        a_dump_with({(13, 13): Cell(value=46, muted=False)}), Facet.RIBBON)

    assert len(written(panel)) == before


def test_a_PRESET_CHANGE_throws_the_expectations_away(panel):
    """`(13, 13)` is `Direct1 -> OscFilF1` in every preset and means something
    different in each, so an expectation carried across a preset change would
    compare a claim about one sound against a dump of another and report a
    disagreement with nothing wrong. It hangs off the NAME rather than off
    `recall()`, so a front-panel change clears it too."""
    panel.engine.set_cell_mute(13, 13, True)
    assert panel.engine._patch_expect

    panel.engine._publish_identity(name="something else entirely")

    assert panel.engine._patch_expect == {}
    assert panel.engine.verify_patch() is False
    assert [e.state for e in written(panel)][-1] == "idle"


################################################################################
# The debounced readback — the instrument acknowledges nothing, so it is asked
################################################################################

def test_an_edit_ARMS_a_readback_and_another_edit_PUSHES_IT_OUT(panel):
    """A DEBOUNCE AND NOT A DELAY, which is the whole of the design.

    Every edit re-arms it, so a run of taps costs ONE ~605-message
    configuration at the end rather than one apiece — and the correction, when
    it comes, arrives after the taps have stopped rather than repeatedly
    yanking the picture back to a dump taken before the last two. That second
    reason is the one that is easy to lose: between the send and the readback
    the panel draws the edit optimistically, because nothing else can say what
    a cell now holds.
    """
    from osmose.core.timing import PATCH_READBACK_S

    panel.engine.set_cell_mute(13, 13, True)
    first = panel.engine._scheduler.armed("patch-readback")
    assert first is not None, "an edit armed no readback at all"

    panel.advance(PATCH_READBACK_S / 2)
    panel.engine.set_cell_mute(13, 14, True)
    second = panel.engine._scheduler.armed("patch-readback")
    assert second > first, (
        "a second edit did not push the readback out; a run of taps would "
        "spend a whole configuration in the middle of itself")


def test_the_readback_ASKS_and_says_which_points_it_could_judge(panel):
    """It goes through `verify_patch`, so there is ONE comparison and one set
    of words on the panel. What differs is who asked."""
    from osmose.core.timing import PATCH_READBACK_S

    panel.engine.set_cell_mute(13, 13, True)
    before = len(panel.wire.sent)
    panel.advance(PATCH_READBACK_S + 1)

    assert len(panel.wire.sent) > before, (
        "the readback deadline came and went and nothing was asked")
    assert [e.state for e in written(panel)][-1] == "verifying"


def test_a_readback_DEFERS_while_a_dump_is_already_arriving(panel):
    """A dump on the wire will answer this question anyway, so asking for a
    second one is ~605 messages spent to learn nothing — and `Collector` would
    take the reply into somebody else's capture besides."""
    from osmose.core.timing import PATCH_READBACK_S

    panel.engine.set_cell_mute(13, 13, True)
    panel.engine._driver.recall_gate.close()      # a preset is loading
    panel.advance(PATCH_READBACK_S + 1)

    assert [e.state for e in written(panel)][-1] != "verifying", (
        "the readback asked for a configuration with the recall gate shut")
    assert panel.engine._scheduler.armed("patch-readback") is not None, (
        "it gave up instead of trying again — the expectation is still "
        "outstanding and nothing else will ever check it")


def test_a_PRESET_CHANGE_drops_the_expectation_AND_says_so(panel):
    """`(13, 13)` means `Direct1 -> OscFilF1` in every preset and something
    different in each, so an expectation cannot survive one.

    IT HAS TO BE ANNOUNCED, not merely dropped: the panel is DRAWING the
    expectation, so a silent clear leaves the previous sound's edit laid over
    the new sound's cells — the exact failure `Bridge.stale` exists to prevent
    everywhere else on the surface.
    """
    panel.engine.set_cell_mute(13, 13, True)
    assert panel.engine._patch_expect

    panel.engine._publish_identity(name="something else")

    assert not panel.engine._patch_expect
    assert written(panel)[-1].pending == (), (
        "the preset changed and the panel was never told to stop drawing the "
        "old sound's edit")
    assert panel.engine._scheduler.armed("patch-readback") is None, (
        "a readback is still armed for an expectation that no longer exists")


################################################################################
# The two writes that were unproven until 2026-08-02
################################################################################

def test_a_VALUE_commit_is_the_bare_triple_and_states_the_mute(panel):
    """`ccRow`, `ccCol`, `ccMatVal`, then the mute — the form the Haken Editor
    never uses and the one MEASURED on this instrument.

    THE MUTE TRAVELS WITH IT because whether a bare `ccMatVal` clears the flag
    is unmeasured, so a write that said nothing about it would inherit whatever
    the cell held.
    """
    panel.engine.set_cell_value(13, 13, 46)
    sent = matrix_messages(panel)
    assert [(m.control, m.value) for m in sent] == [
        (int(haken.CC.ROW), 13),
        (int(haken.CC.COL), 13),
        (int(haken.CC.MAT_VAL), 46),
        (int(haken.CC.MAT_OP), int(haken.MatOp.CLEAR_MUTE)),
    ]


def test_a_FRACTIONAL_constant_sends_BOTH_digits_even_when_the_low_pair_is_zero(panel):
    """The header says `ccMatDecLo` is "omitted when zero" and the editor does
    omit it — but that is a statement about a value the sender knows it just
    set. Whether the DEVICE clears its own register after a commit is
    unmeasured, so an omitted zero could inherit the previous cell's digits."""
    panel.engine.set_cell_value(13, 13, int(haken.CellValue.DECIMAL), 20, 0)
    controls = [m.control for m in matrix_messages(panel)]
    assert controls.count(int(haken.CC.MAT_DEC_LO)) == 1


def test_a_STEP_aims_the_cursor_before_it_steps(panel):
    """`ccTask` 88/89 carries NO ADDRESS — it acts on the device's own cursor,
    and a configuration dump moves that ~25 times, once every ten seconds from
    the idle poll alone. Sent blind it steps whichever cell the last dump
    happened to leave it on."""
    panel.engine.nudge_cell(13, 13, 1)
    sent = matrix_messages(panel)
    assert [(m.control, m.value) for m in sent] == [
        (int(haken.CC.ROW), 13), (int(haken.CC.COL), 13)]
    tasks = [m for m in panel.wire.sent
             if getattr(m, "control", None) == int(haken.CC.TASK)]
    assert tasks and tasks[-1].value == int(haken.Task.NUM_INC_MAT)


def test_a_STEP_of_an_UNPREDICTABLE_cell_claims_nothing_and_says_so(panel):
    """What a step BECOMES is the device's arithmetic. The only measurement is
    a fractional constant moving by one hundredth — one value class — so a step
    of a formula letter predicts nothing, and the readback reports the point as
    unjudged rather than confirming a value nobody checked.

    A confident wrong prediction is the failure to avoid: it reads `confirmed`
    while being exactly as uninformed as reading nothing at all.
    """
    panel.engine._ribbon[(13, 13)] = Cell(value=1)          # formula A
    panel.engine.nudge_cell(13, 13, 1)
    assert panel.engine._patch_expect[(13, 13)].claims == frozenset()

    panel.engine.verify_patch()
    panel.engine._apply_facets(
        a_dump_with({(13, 13): Cell(value=2)}), Facet.RIBBON)

    verdict = written(panel)[-1]
    assert verdict.state == "confirmed", (
        "an unpredictable step was called a DISAGREEMENT — it made no claim, "
        "so there was nothing for the dump to contradict")
    assert "not predictable" in verdict.note, (
        "the panel says `confirmed` about a point that was never compared")


def test_a_STEP_of_a_FRACTIONAL_constant_predicts_the_ONE_measured_case(panel):
    """`BankA -> B1` went 0.2000 -> 0.2100 under `numIncMat` on 2026-08-02,
    which is `dec_hi` by one. That is the only class with a measurement behind
    it and it is the only class predicted."""
    panel.engine._ribbon[(6, 25)] = Cell(value=int(haken.CellValue.DECIMAL),
                                         dec_hi=20)
    panel.engine.nudge_cell(6, 25, 1)
    intent = panel.engine._patch_expect[(6, 25)]
    assert intent.cell.dec_hi == 21
    assert intent.claims == frozenset({"value"})


def test_MUTING_a_cell_whose_value_was_never_read_claims_only_the_MUTE(panel):
    """AN EDIT DOES NOT ASSERT A WHOLE CELL, and this is where that was found.

    `matSetMute` explicitly leaves what the cell holds alone. Widening the
    expectation to a whole `Cell` — which looked like the obvious
    generalisation when the mute stopped being the only writable thing — means
    guessing zero for a value nobody has read, and the dump then comes back
    saying `formula X, muted` and the verify calls it a DISAGREEMENT. The
    device did exactly what it was asked; the expectation invented a second
    claim nobody made.
    """
    panel.engine.set_cell_mute(13, 13, True)
    assert panel.engine._patch_expect[(13, 13)].claims == frozenset({"muted"})

    panel.engine.verify_patch()
    panel.engine._apply_facets(
        a_dump_with({(13, 13): Cell(value=46, muted=True)}), Facet.RIBBON)

    assert [e.state for e in written(panel)][-1] == "confirmed"


def test_TWO_edits_to_ONE_cell_COMPOSE(panel):
    """Mute it, then step it: the second must build on the first.

    Reading the DUMP for the second edit's starting point would build it on a
    value the first has already replaced, silently undoing it — a fault only
    ever visible as "the second tap put the first one back", which reads as a
    touch problem rather than as a state one.
    """
    panel.engine._ribbon[(13, 13)] = Cell(value=int(haken.CellValue.DECIMAL),
                                          dec_hi=20)
    panel.engine.set_cell_mute(13, 13, True)
    panel.engine.nudge_cell(13, 13, 1)

    intent = panel.engine._patch_expect[(13, 13)]
    assert intent.cell.muted is True, "the step discarded the mute before it"
    assert intent.cell.dec_hi == 21


def test_a_REFUSED_edit_leaves_NO_expectation_behind(panel):
    """The panel draws the outstanding set, so a claim left behind by a write
    that never happened would have it showing an edit the instrument has never
    heard of — which is the one failure worse than a control that does not
    move."""
    panel.engine._driver.recall_gate.close()
    assert panel.engine.set_cell_mute(13, 13, True) is False
    assert panel.engine._patch_expect == {}
    assert written(panel)[-1].pending == ()
