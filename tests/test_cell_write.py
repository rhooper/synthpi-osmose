################################################################################
# test_cell_write.py — the wire form of a patch-point write.
#
# NOTHING HERE PROVES THE DEVICE ACCEPTS ONE. Writing a matrix cell is the one
# message form in `wire/haken.py` that has never been sent to an Osmose; these
# tests say that what would be sent is what the header and the vendor's own
# editor describe, and that is a different and much smaller claim.
# `scripts/probe_matrix_write.py` is what would settle the real question.
#
# The sharpest check available without hardware is the round trip: build the
# messages for a cell, feed them to `decode`, and get the cell back. The decoder
# was written from a real capture and is confirmed against 25 real patch points,
# so agreeing with it is agreeing with the instrument's own transmission — which
# is the nearest thing to evidence this can have.
#
# ...AND THE ROUND TRIP DELIBERATELY DOES NOT CLOSE ON THE MUTE. Mute is `+64`
# in a `ccMatVal` on the way IN and a `ccMatOp` operation on the way OUT — two
# representations of one fact, because that is what the device does and what
# the editor sends. The temptation to "simplify" them into one is exactly the
# change that would break the writer while every decoder test went on passing,
# so § The asymmetry below is written to fail loudly if anybody tries.
################################################################################

import importlib.util
import json
import sys
from pathlib import Path

import mido
import pytest

from osmose.wire import haken
from osmose.wire.dump import Cell, decode
from osmose.wire.haken import CC, CH_CONFIG, CellValue

FIXTURES = Path(__file__).parent / "fixtures"
PROBE = (Path(__file__).resolve().parents[1]
         / "scripts" / "probe_matrix_write.py")


def controls(messages):
    """(cc number, value) for each, so an order assertion reads as one."""
    return [(m.control, m.value) for m in messages]


# ── The wire form ─────────────────────────────────────────────────────────────

def test_a_cell_is_addressed_then_committed_then_its_mute_is_stated():
    assert controls(haken.set_cell(13, 16, int(CellValue.FORMULA_A))) == [
        (int(CC.ROW), 13), (int(CC.COL), 16), (int(CC.MAT_VAL), 1),
        (int(CC.MAT_OP), int(haken.MatOp.CLEAR_MUTE))]


def test_every_message_is_on_channel_sixteen():
    """The patch points are ch16 CCs. On channel 1, CC 40 is a macro MSB."""
    assert {m.channel for m in haken.set_cell(0, 0, 50)} == {CH_CONFIG}


def test_the_mute_is_always_stated_either_way():
    """A write that only ever SET the mute would inherit whatever the cell
    already held whenever it meant to clear it, and whether a ccMatVal commit
    clears the flag by itself is unmeasured. So both directions go out."""
    assert controls(haken.set_cell(13, 16, 1, muted=True))[-1] == (
        int(CC.MAT_OP), int(haken.MatOp.SET_MUTE))
    assert controls(haken.set_cell(13, 16, 1, muted=False))[-1] == (
        int(CC.MAT_OP), int(haken.MatOp.CLEAR_MUTE))


def test_a_value_carrying_its_own_mute_bit_is_refused():
    """65 means "constant 2" to this function, and the caller almost certainly
    meant "formula A, muted". Refusing is the only way to tell them apart."""
    with pytest.raises(ValueError, match="mute bit"):
        haken.set_cell(13, 16, 1 + haken.CELL_MUTE_BIT)


@pytest.mark.parametrize("row,col", [(-1, 0), (17, 0), (0, -1), (0, 61)])
def test_an_address_off_the_matrix_is_refused(row, col):
    """17 rows by 61 columns, and a 7-bit CC will happily carry 100."""
    with pytest.raises(ValueError):
        haken.set_cell(row, col, 0)


def test_a_value_the_header_does_not_define_is_refused():
    """61..63 are not in the header's matXxx list. This is an instrument that
    can need a reboot when it dislikes what it receives, so undefined values
    are not sent to find out what they do."""
    with pytest.raises(ValueError):
        haken.set_cell(0, 0, 61)


def test_a_fractional_constant_sends_both_digit_pairs_hi_first():
    """The header's order, and the device's own. Both are sent even when the
    low pair is zero: whether the device clears its digit register after a
    commit is unmeasured, and an omitted zero would inherit the previous
    cell's digits if it does not."""
    assert controls(haken.set_cell(13, 14, int(CellValue.DECIMAL),
                                   dec_hi=40, dec_lo=0)) == [
        (int(CC.ROW), 13), (int(CC.COL), 14),
        (int(CC.MAT_DEC_HI), 40), (int(CC.MAT_DEC_LO), 0),
        (int(CC.MAT_VAL), int(CellValue.DECIMAL)),
        (int(CC.MAT_OP), int(haken.MatOp.CLEAR_MUTE))]


def test_the_digits_are_not_sent_for_anything_but_a_fraction():
    """They belong to the cell that closes after them. Sent in front of a
    formula they would be left standing, and would attach to the next constant
    that happened not to state its own."""
    assert int(CC.MAT_DEC_HI) not in [
        m.control for m in haken.set_cell(0, 0, int(CellValue.ONE), dec_hi=40)]


# ── The asymmetry: mute is an OP going out and a BIT coming back ──────────────
# The four tests below are one claim in four pieces, and they are here to make
# a future "surely these are the same thing" fail immediately and in the right
# place. The claim: `haken` never WRITES `matDisBit`, `dump` always READS it,
# and neither may adopt the other's form.
#
# Both halves are attested, from different sources. The write:
# `HE Matrix.maxpat` obj-8's space bar sends `ccMatOp` 121, and HakenMidi.h
# gives 122 `matSetMute` / 123 `matClrMute` "on ccRow,ccCol matrix point". The
# read: `HE MatrixPlotter.maxpat` obj-4 takes an incoming ccMatVal apart with
# `& 63` and `>> 6`, which is our decoder's arithmetic, and the 529 vendor
# preset archives store the bit the same way.

def test_the_write_path_NEVER_puts_the_mute_bit_in_a_value():
    """+64 in an outgoing ccMatVal is a form nothing attests. Swept over every
    builder here rather than named once, so a new one is covered too."""
    outgoing = (haken.set_cell(13, 16, 1, muted=True)
                + haken.set_cell(13, 16, 1, muted=False)
                + haken.set_cell(9, 27, int(CellValue.DECIMAL), muted=True,
                                 dec_hi=12, dec_lo=34)
                + haken.set_cell_mute(13, 16, True)
                + haken.set_cell_mute(13, 16, False)
                + haken.cell_writes([((5, 12), 1, True, 0, 0),
                                     ((6, 12), 2, False, 0, 0)])
                + haken.select_cell(13, 16) + haken.deselect_cell())
    assert not [m for m in outgoing
                if m.control == int(CC.MAT_VAL)
                and m.value & haken.CELL_MUTE_BIT]


def test_the_read_path_STILL_takes_the_mute_bit_out_of_a_value():
    """Unchanged, and it must stay unchanged: this is what the instrument
    sends, what every committed capture holds, and what 529 vendor archives
    store. Fixing the writer was never a reason to touch the reader."""
    arriving = [haken.control(CC.ROW, 13, channel=CH_CONFIG),
                haken.control(CC.COL, 16, channel=CH_CONFIG),
                haken.control(CC.MAT_VAL, 1 + haken.CELL_MUTE_BIT,
                              channel=CH_CONFIG)]
    assert decode(arriving).cells == {(13, 16): Cell(value=1, muted=True)}


def test_the_two_forms_are_NOT_interchangeable_and_the_round_trip_says_so():
    """THE ASSERTION THAT WOULD FAIL IF SOMEBODY COLLAPSED THEM.

    `decode` reads ccMatVal and ignores ccMatOp — correctly, since ccMatOp is
    not how the device reports a mute — so a muted cell written by `set_cell`
    decodes back UNMUTED, and that gap is the two representations rather than a
    bug. Anybody who "fixes" it by putting +64 back in the value fails the
    first assertion; anybody who teaches `decode` to honour `matSetMute` fails
    the second, and would then also mis-read a real dump's `matRefresh`.
    """
    written = haken.set_cell(13, 16, int(CellValue.FORMULA_A), muted=True)
    assert any(m.control == int(CC.MAT_OP)
               and m.value == int(haken.MatOp.SET_MUTE) for m in written)
    assert decode(written).cells == {(13, 16): Cell(value=1, muted=False)}


def test_a_mute_can_be_written_without_touching_what_the_cell_holds():
    """The smallest observable change the protocol has for a patch point, and
    what the probe uses: no ccMatVal at all, so the connection, its formula and
    its constants are all left exactly as they were."""
    assert controls(haken.set_cell_mute(13, 16, True)) == [
        (int(CC.ROW), 13), (int(CC.COL), 16),
        (int(CC.MAT_OP), int(haken.MatOp.SET_MUTE))]
    assert controls(haken.set_cell_mute(13, 16, False))[-1] == (
        int(CC.MAT_OP), int(haken.MatOp.CLEAR_MUTE))
    assert {m.channel for m in haken.set_cell_mute(0, 0, True)} == {CH_CONFIG}


def test_a_mute_of_an_address_off_the_matrix_is_refused():
    with pytest.raises(ValueError):
        haken.set_cell_mute(17, 0, True)


def test_TOGGLE_MUTE_is_named_but_never_built():
    """A toggle asks the device to decide, so its result depends on a state the
    caller has not read and two of them are a no-op. The enum carries 121
    because it has to be recognisable; nothing here sends it."""
    everything = (haken.set_cell(0, 0, 1, muted=True)
                  + haken.set_cell_mute(0, 0, True)
                  + haken.select_cell(0, 0) + haken.deselect_cell())
    assert not [m for m in everything
                if m.control == int(CC.MAT_OP)
                and m.value == int(haken.MatOp.TOGGLE_MUTE)]


# ── The round trip ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("value,dec_hi,dec_lo", [
    (int(CellValue.FORMULA_A), 0, 0),
    (int(CellValue.FORMULA_V_PRIME), 0, 0),
    (int(CellValue.X), 0, 0),
    (int(CellValue.DECIMAL), 40, 0),
    (int(CellValue.DECIMAL), 12, 34),
    (int(CellValue.NONE), 0, 0),
    (int(CellValue.CUBE), 0, 0),
])
def test_what_we_would_send_decodes_back_to_what_we_meant(value, dec_hi, dec_lo):
    """The decoder was built from a real capture and agrees with 25 real patch
    points, so this is the nearest thing to hardware evidence available here.

    MUTE IS NOT A PARAMETER OF THIS TEST, and used to be. It cannot round-trip
    by construction — see § The asymmetry above — so carrying `muted=True`
    through here would only ever be asserting that the writer had gone back to
    the unattested form."""
    dump = decode(haken.set_cell(9, 27, value, dec_hi=dec_hi, dec_lo=dec_lo))
    assert dump.cells == {(9, 27): Cell(value=value, muted=False,
                                        dec_hi=dec_hi, dec_lo=dec_lo)}


def test_a_fraction_survives_the_round_trip_as_a_number():
    dump = decode(haken.set_cell(13, 14, int(CellValue.DECIMAL),
                                 dec_hi=40, dec_lo=0))
    assert dump.cells[(13, 14)].decimal == pytest.approx(0.40)


# ── A batch, and the cursor ───────────────────────────────────────────────────

def test_a_batch_states_the_whole_address_of_its_first_cell():
    """THE CURSOR IS NOT OURS ALONE. Every dump the device sends moves ccRow
    and ccCol ~25 times, and one can arrive between any two things we send —
    so a batch may assume nothing about where the cursor starts."""
    batch = haken.cell_writes([((5, 12), 1, False, 0, 0)])
    assert controls(batch)[:2] == [(int(CC.ROW), 5), (int(CC.COL), 12)]


def test_a_column_of_cells_sends_its_column_once():
    """Which is what the device does when it reports them, and the reason the
    address is a cursor at all."""
    batch = haken.cell_writes([((5, 12), 1, False, 0, 0),
                               ((6, 12), 2, False, 0, 0),
                               ((7, 12), 3, False, 0, 0)])
    clear = (int(CC.MAT_OP), int(haken.MatOp.CLEAR_MUTE))
    assert controls(batch) == [
        (int(CC.ROW), 5), (int(CC.COL), 12), (int(CC.MAT_VAL), 1), clear,
        (int(CC.ROW), 6), (int(CC.MAT_VAL), 2), clear,
        (int(CC.ROW), 7), (int(CC.MAT_VAL), 3), clear]


def test_a_batch_decodes_back_to_every_cell_it_carried():
    """The elision is only safe if it is invisible to a reader — which the
    decoder is the authority on, since it is the one that has to track the
    same cursor.

    Every cell here is unmuted, and that is not laziness: the mute travels as
    a ccMatOp the decoder does not read, so a muted cell in this fixture would
    be asserting the asymmetry rather than the elision. `test_a_batch_states_a
    _mute_for_every_cell_it_carries` is the other half."""
    wanted = {(5, 12): Cell(value=1), (6, 12): Cell(value=2),
              (5, 40): Cell(value=50), (16, 0): Cell(value=int(CellValue.X))}
    batch = haken.cell_writes([(key, c.value, c.muted, c.dec_hi, c.dec_lo)
                               for key, c in wanted.items()])
    assert decode(batch).cells == wanted


def test_a_batch_states_a_mute_for_every_cell_it_carries():
    """The elision drops a repeated ccRow or ccCol and NOTHING ELSE. A mute op
    that got elided with the address would silently carry the previous cell's
    state into this one, which is the fault the always-state rule exists to
    prevent."""
    batch = haken.cell_writes([((5, 12), 1, True, 0, 0),
                               ((6, 12), 2, False, 0, 0),
                               ((7, 12), 3, True, 0, 0)])
    assert [m.value for m in batch if m.control == int(CC.MAT_OP)] == [
        int(haken.MatOp.SET_MUTE), int(haken.MatOp.CLEAR_MUTE),
        int(haken.MatOp.SET_MUTE)]


def test_an_empty_batch_sends_nothing():
    assert haken.cell_writes([]) == []


# ── The refusal that is not about the matrix at all ───────────────────────────

def test_no_cell_write_can_ever_be_the_dsp_ping():
    """CC 117 disables `haken local control` silently when it arrives on Port
    2, and this is the one file allowed to build messages. A patch-point write
    uses ch16 CC 40..45 so it cannot reach 117 today — asserted rather than
    reasoned about, because the same was true of `set_macro` right up until
    macro 46 resolved to it."""
    every = haken.cell_writes([((row, col), value, False, 0, 0)
                               for row in range(17)
                               for col in range(61)
                               for value in (0, 49, haken.MAT_VALUE_MAX)])
    assert not [m for m in every if m.control == int(CC.MACRO_46_88)]


# ── Selecting, and the handshake nobody knew was there ────────────────────────

def test_a_selection_is_the_address_then_matSelPos():
    """The editor's mouse-up, `HE MatrixPlotter.maxpat` obj-4. `buddy 3` fires
    right to left, so the row goes first — same order as a write."""
    assert controls(haken.select_cell(13, 16)) == [
        (int(CC.ROW), 13), (int(CC.COL), 16),
        (int(CC.MAT_OP), int(haken.MatOp.SELECT_POS))]
    assert {m.channel for m in haken.select_cell(0, 0)} == {CH_CONFIG}


def test_a_selection_of_an_address_off_the_matrix_is_refused():
    with pytest.raises(ValueError):
        haken.select_cell(0, 61)


def test_NOTHING_here_ever_sends_matBegPos():
    """`matSelPos` means "drag value to here" when a `matBegPos` is standing,
    so a stray 116 turns every later selection into a MOVE. There is no builder
    for it, and this is the sweep that keeps it that way."""
    everything = (haken.select_cell(13, 16) + haken.deselect_cell()
                  + haken.set_cell(13, 16, 1, muted=True)
                  + haken.set_cell_mute(13, 16, False)
                  + haken.cell_writes([((5, 12), 1, False, 0, 0)]))
    assert not [m for m in everything
                if m.control == int(CC.MAT_OP)
                and m.value in (int(haken.MatOp.BEGIN_POS),
                                int(haken.MatOp.SELECT_ALT))]


def test_no_builder_ever_sends_an_op_the_header_marks_TRANSMIT_ONLY():
    """117-120 are the device's voice — the highlight and the cell under it.
    Sending one is asking a question in the answering party's words, and the
    enum holds them only so `cursor_echo` can recognise them."""
    tx_only = {int(haken.MatOp.HILITE_WIDE), int(haken.MatOp.HILITE),
               int(haken.MatOp.NO_HILITE), int(haken.MatOp.AT_HILITE)}
    everything = (haken.select_cell(13, 16) + haken.deselect_cell()
                  + haken.set_cell(13, 16, 1, muted=True)
                  + haken.set_cell_mute(13, 16, False))
    assert not [m for m in everything
                if m.control == int(CC.MAT_OP) and m.value in tx_only]


def test_deselecting_parks_the_cursor_where_a_commit_lands_nowhere():
    """Row 15, column 63 — the editor's Escape key verbatim, and its own
    comment calls the pair "impossible row,col". 63 is past nCols (61), which
    is what makes it safe rather than merely unused."""
    assert controls(haken.deselect_cell()) == [
        (int(CC.ROW), 15), (int(CC.COL), 63),
        (int(CC.MAT_OP), int(haken.MatOp.SELECT_POS))]
    assert haken.NOWHERE == (15, 63)


def test_the_park_address_is_one_set_cell_would_refuse():
    """Which is the point of it, and the reason `deselect_cell` does not go
    through `select_cell`."""
    with pytest.raises(ValueError):
        haken.select_cell(*haken.NOWHERE)


# ── The one-message nudge ─────────────────────────────────────────────────────

def test_a_nudge_is_one_ccTask_with_no_address_and_no_value():
    """The gentlest thing this protocol can be asked to do to the matrix, and
    the right first experiment: `ccTask` 89 right, 88 left."""
    up, down = haken.nudge_cell(1), haken.nudge_cell(-1)
    assert (up.channel, up.control, up.value) == (CH_CONFIG, int(CC.TASK), 89)
    assert (down.channel, down.control, down.value) == (CH_CONFIG, int(CC.TASK), 88)


@pytest.mark.parametrize("step", [0, 2, -2, 64])
def test_a_nudge_of_anything_but_one_step_is_refused(step):
    """numDecMat and numIncMat carry no amount. A `nudge_cell(4)` that quietly
    became four messages would be this module inventing a protocol feature."""
    with pytest.raises(ValueError, match="carry no amount"):
        haken.nudge_cell(step)


# ── Hearing the device agree, before anything is committed ────────────────────

def echo_of(*pairs):
    """A window of channel-16 traffic, as (cc, value)."""
    return [haken.control(cc, value, channel=CH_CONFIG) for cc, value in pairs]


def test_the_device_confirming_the_cell_that_was_asked_for():
    """`ccRow`, `ccCol`, the cell's contents, then the highlight — the editor's
    inbound route (`route 45 34 40 41 44 43 42`) in the order it expects."""
    echo = haken.cursor_echo(echo_of(
        (CC.ROW, 13), (CC.COL, 16), (CC.MAT_VAL, 1),
        (CC.MAT_OP, int(haken.MatOp.AT_HILITE)),
        (CC.MAT_OP, int(haken.MatOp.HILITE))))
    assert echo.confirmed_at(13, 16)
    assert (echo.value, echo.muted, echo.contents_reported) == (1, False, True)
    assert echo.wide is False


def test_a_highlight_somewhere_else_is_NOT_a_confirmation():
    """The dangerous case, and the reason this exists at all: the cursor moved
    between the select and now, so a commit would land on the wrong cell."""
    echo = haken.cursor_echo(echo_of(
        (CC.ROW, 9), (CC.COL, 27), (CC.MAT_VAL, 50),
        (CC.MAT_OP, int(haken.MatOp.HILITE))))
    assert echo.hilited
    assert not echo.confirmed_at(13, 16)
    assert echo.confirmed_at(9, 27)


def test_silence_is_not_a_confirmation():
    assert not haken.cursor_echo([]).confirmed_at(13, 16)
    assert haken.cursor_echo([]).row is None


def test_matNoHilite_WITHDRAWS_a_confirmation():
    """`s Hilite.Hide` shuts the editor's keyboard gate. The device is saying
    it has no selection — which is not the same as saying nothing, because a
    commit sent now still goes to wherever the cursor last was."""
    echo = haken.cursor_echo(echo_of(
        (CC.ROW, 13), (CC.COL, 16),
        (CC.MAT_OP, int(haken.MatOp.HILITE)),
        (CC.MAT_OP, int(haken.MatOp.NO_HILITE))))
    assert echo.hilited is False
    assert not echo.confirmed_at(13, 16)


def test_the_wide_highlight_is_reported_as_such():
    echo = haken.cursor_echo(echo_of(
        (CC.ROW, 13), (CC.COL, 16),
        (CC.MAT_OP, int(haken.MatOp.HILITE_WIDE))))
    assert echo.confirmed_at(13, 16) and echo.wide


def test_the_echo_reads_the_mute_bit_the_way_the_editor_does():
    """`& 63` for the value, `>> 6` for the mute — `HE MatrixPlotter.maxpat`
    obj-4, obj-13 and obj-16. THE READ SIDE, where +64 is correct."""
    echo = haken.cursor_echo(echo_of(
        (CC.ROW, 13), (CC.COL, 16),
        (CC.MAT_VAL, int(CellValue.FORMULA_A) + haken.CELL_MUTE_BIT),
        (CC.MAT_OP, int(haken.MatOp.HILITE))))
    assert (echo.value, echo.muted) == (int(CellValue.FORMULA_A), True)


def test_the_echo_reassembles_a_fractional_constant():
    echo = haken.cursor_echo(echo_of(
        (CC.ROW, 13), (CC.COL, 55), (CC.MAT_DEC_HI, 75), (CC.MAT_DEC_LO, 0),
        (CC.MAT_VAL, int(CellValue.DECIMAL)),
        (CC.MAT_OP, int(haken.MatOp.HILITE))))
    assert echo.decimal == pytest.approx(0.75)


def test_the_echo_ignores_everything_that_is_not_channel_sixteen():
    """A window is wall-clock, so somebody playing lands in it. CC 40 on
    channel 1 is a macro MSB and must never be read as a row."""
    echo = haken.cursor_echo(
        [haken.control(CC.ROW, 3), mido.Message("note_off", channel=1, note=60)]
        + echo_of((CC.ROW, 13), (CC.COL, 16),
                  (CC.MAT_OP, int(haken.MatOp.HILITE))))
    assert echo.confirmed_at(13, 16)


def test_the_echo_answers_for_a_WINDOW_and_a_REAL_DUMP_is_not_one(
        the_analog, the_analog_messages):
    """Documented rather than defended, because it cannot be defended: fed a
    whole configuration dump this reports the LAST patch point transmitted and
    looks perfectly well-formed. It is the wrong tool for a dump and says so in
    its docstring; `Dump.cells` is the right one, and here reads all 25 where
    the echo reads one. Pinned so the failure mode is written down as behaviour
    rather than discovered on an instrument.

    What DOES protect a caller is `hilited`: nothing in a dump highlights
    anything, so `confirmed_at` is False for every cell in it — which is the
    check a probe actually makes before it writes."""
    echo = haken.cursor_echo(the_analog_messages)
    last = list(the_analog.cells)[-1]
    assert len(the_analog.cells) == 25
    assert (echo.row, echo.col) == last
    assert not echo.hilited
    assert not any(echo.confirmed_at(*where) for where in the_analog.cells)


# ── The probe's row and column names ──────────────────────────────────────────
# The probe prints a patch as `Direct1 -> OscFilF2 = formula A`, which is the
# only form a person can act on — and a table of 78 names typed out of a header
# is exactly the kind of thing that is wrong in the middle and reads perfectly
# well. The first draft of the column table WAS: it guessed "Conv1, Conv2,
# Reci1..Reci4" for columns 2-7 from the prose in the protocol doc, where the
# header interleaves them (cCnvI1, cCnvM1, cReciR1, cReciR2, cCnvI2, cCnvM2).
#
# So the tables were first checked against a decoding somebody else already
# published — docs/EAGANMATRIX_FORMULAS.md §4 names every one of a real
# preset's 25 patch points, written up before this script existed — and are
# checked here against the generated `beta` patch the same way.

@pytest.fixture(scope="module")
def probe():
    spec = importlib.util.spec_from_file_location("probe_matrix_write", PROBE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def the_analog_messages():
    raw = json.loads((FIXTURES / "config-dump-beta-formulas.json").read_text())
    return [mido.Message.from_bytes(b) for b in raw]


@pytest.fixture(scope="module")
def the_analog(the_analog_messages):
    return decode(the_analog_messages)


@pytest.mark.parametrize("row,col,expected", [
    # The generated `beta` patch, composed to the seven shapes
    # docs/EAGANMATRIX_FORMULAS.md §4 names on a real preset — a formula, a
    # gated W, two fractions, two constants (scripts/gen_test_fixtures.py).
    (13, 16, ("Direct1", "OscFilF2", "formula A")),
    (13, 14, ("Direct1", "OscFilB1", "formula C")),
    (13, 52, ("Direct1", "SgT1", "W (gated)")),
    (13, 55, ("Direct1", "SgF3", "0.6250")),
    (2, 43, ("OscFil2", "C1", "1")),
    (16, 22, ("Multiply", "OscFilF4", "0.3300")),
    (1, 15, ("OscFil1", "OscFilIn2", "1")),
])
def test_the_probe_names_a_real_patch_point_the_way_the_notes_do(
        probe, the_analog, row, col, expected):
    cell = the_analog.cells[(row, col)]
    assert (probe.ROWS[row], probe.COLUMNS[col],
            probe.cell_value_name(cell)) == expected


def test_the_probe_can_name_every_cell_of_a_real_patch(probe, the_analog):
    """No IndexError, no bare number, on all 25 — a table one short at the end
    only fails on the cells nobody happened to pick above."""
    for (row, col), cell in the_analog.cells.items():
        assert probe.ROWS[row] and probe.COLUMNS[col]
        assert not probe.cell_value_name(cell).startswith("value ")


def test_the_probe_only_ever_offers_to_mute_something_that_is_sounding(
        probe, the_analog):
    """`choose` picks the cell to touch. Turning a connection ON is the one
    direction that can get loud, so an already-muted cell is never the
    default and is refused when named explicitly."""
    where = probe.choose(the_analog, None)
    assert not the_analog.cells[where].muted
    assert the_analog.cells[where].value != int(CellValue.NONE)


def test_the_probe_refuses_a_cell_the_preset_does_not_have(probe, the_analog):
    with pytest.raises(SystemExit, match="no patch point"):
        probe.choose(the_analog, "0,0")


# ── ...and which cell the one-message nudge may touch ─────────────────────────

def test_the_nudge_picks_a_NUMERIC_cell_with_room_to_move(probe, the_analog):
    """`numDecMat`/`numIncMat` step a numeric point, and the probe steps up
    then back down — so a value at the end of its range would saturate and the
    restore would read as a failed undo. A fraction is preferred to an integer
    because a hundredth is a smaller change to a sound than a whole unit."""
    where = probe.choose_numeric(the_analog, None)
    cell = the_analog.cells[where]
    assert cell.value == int(CellValue.DECIMAL)
    assert 1 < cell.dec_hi * 100 + cell.dec_lo < 9999
    assert not cell.muted


def test_the_nudge_refuses_a_cell_that_names_a_FORMULA(probe, the_analog):
    """(13, 16) is formula A in this capture. What 88/89 do to a formula cell
    is stated nowhere in the header, so the probe does not find out by trying
    it on somebody's preset."""
    assert the_analog.cells[(13, 16)].value == int(CellValue.FORMULA_A)
    with pytest.raises(SystemExit, match="NUMERIC"):
        probe.choose_numeric(the_analog, "13,16")


def test_the_nudge_asks_quietly_when_read_is_only_offering_advice(probe):
    """`read` prints what `nudge` WOULD use, and a preset with nothing to
    nudge must not make `read` exit."""
    from osmose.wire.dump import Dump

    empty = Dump()
    assert probe.choose_numeric(empty, None, quiet=True) is None
    with pytest.raises(SystemExit, match="no numeric patch point"):
        probe.choose_numeric(empty, None)


def test_describe_can_print_a_cell_that_IS_NOT_THERE(probe):
    """The empty case is the one `create` needs first, and it used to raise.

    `describe(where, None)` dereferenced `cell.value` and died with
    `AttributeError` — on the line that ANNOUNCES the target, so the probe
    could not say what it was about to do to the instrument. It was found on
    2026-08-03 by running `create` without `--yes`, which prints the target and
    then refuses; had the dry run not existed, the first thing to exercise this
    line would have been a run that goes on to write.

    The general shape: **a formatter that only handles the populated case fails
    in the state its caller was written for.** `create` aims exclusively at
    addresses the dump does not mention, so None is not an edge here — it is
    the whole subject.
    """
    assert "not connected" in probe.describe((16, 29), None)
    assert "not connected" in probe.describe((16, 29), None, named=False)
    # ...and the ADDRESS still resolves, which is the half worth printing.
    assert "Multiply" in probe.describe((16, 29), None)
    assert "(16, 29)" in probe.describe((16, 29), None, named=False)


# ── What each action is allowed to do ─────────────────────────────────────────

def test_exactly_the_MUTATING_actions_take_the_lock(probe):
    """The safety model hangs off one table rather than off the action name
    repeated at the lock, the prompt and the interrupt message — which is how
    a new read-only action ends up inside the lock, or a new writing one
    outside it.

    IT EARNED ITS KEEP ON 2026-08-02. `commit` was added — the bare
    ccRow/ccCol/ccMatVal experiment — and this failed on the same run that
    proved the write lands, because the set is spelled out rather than derived.
    That is the design: a new action cannot join ACTIONS without somebody
    stating, here, which side of the lock it belongs on. Enumerating it is the
    point, and a test that counted them would not have asked the question.

    ...AND AGAIN ON 2026-08-03, for `create`, which is the more valuable catch
    of the two: `create` was written in one sitting with `commit` in view and
    would have inherited its handling by resemblance rather than by decision.
    It writes a `ccMatVal` into a cell the dump does not mention and a
    `ccMatVal` 0 to take it away — two mutations, one of them a form nothing
    has ever sent to this instrument. A second consecutive catch is the
    evidence that the enumeration is load-bearing rather than ceremony.
    """
    assert {name for name, (_, mutates) in probe.ACTIONS.items() if mutates} == {
        "nudge", "test", "commit", "create"}
    assert {name for name, (_, mutates) in probe.ACTIONS.items()
            if not mutates} == {"read", "point"}
