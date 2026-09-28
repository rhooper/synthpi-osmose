################################################################################
# test_haken.py — pin down the EaganMatrix wire format.
#
# These assert exact bytes against HakenMidi.h. No hardware needed.
################################################################################

import mido
import pytest

from osmose.wire import haken
from osmose.wire.haken import CC, CompOpt, Mat, ReciType, Stream, Task


def raw(msgs):
    """Flatten messages to a list of byte tuples for exact comparison."""
    if isinstance(msgs, mido.Message):
        msgs = [msgs]
    return [tuple(m.bytes()) for m in msgs]


# ── Plain controls ────────────────────────────────────────────────────────────

def test_control_defaults_to_channel_1():
    # Osmose accepts controls on channel 1 only; 0xB0 is CC on channel 1.
    assert raw(haken.control(CC.I, 64)) == [(0xB0, 12, 64)]


def test_macro_cc_numbers_match_header():
    expected = {CC.I: 12, CC.II: 13, CC.III: 14, CC.IV: 15, CC.V: 16, CC.VI: 17}
    for cc, number in expected.items():
        assert int(cc) == number


@pytest.mark.parametrize("value", [-1, 128, 255])
def test_control_rejects_out_of_range(value):
    with pytest.raises(ValueError):
        haken.control(CC.I, value)


# ── sData: the protocol's stand-in for SysEx ──────────────────────────────────

def test_s_data_is_channel_16_poly_key_pressure():
    # 0xAF = poly key pressure (0xA0) on channel 16 (0x0F).
    assert raw(haken.s_data(20, 99)) == [(0xAF, 20, 99)]


def test_poke_is_stream_select_then_one_sdata():
    # Header order: ccStream stream_Poke; sData(id, value). No StreamEnd.
    assert raw(haken.mat_poke(Mat.COMP_OPT, CompOpt.DRIVE)) == [
        (0xBF, 56, 20),   # ccStream (CC 56) on ch16 selecting s_Mat_Poke (20)
        (0xAF, 16, 1),    # sData: (CompOpt id 16, drive)
    ]


def test_reci_type_poke_selects_algorithm():
    assert raw(haken.mat_poke(Mat.RECI_TYPE, ReciType.LONG_REVERB)) == [
        (0xBF, 56, 20),
        (0xAF, 62, 6),
    ]


def test_stream_pads_odd_payload_and_terminates():
    # Streams must carry an even number of sData bytes and end with StreamEnd.
    msgs = raw(haken.stream_bytes(Stream.NAME, b"abc"))
    assert msgs == [
        (0xBF, 56, 0),        # select s_Name
        (0xAF, 0x61, 0x62),   # "ab"
        (0xAF, 0x63, 0x00),   # "c" + zero pad
        (0xBF, 56, 127),      # s_StreamEnd
    ]


def test_stream_with_even_payload_is_not_padded():
    msgs = raw(haken.stream_bytes(Stream.NAME, b"ab"))
    assert len(msgs) == 3  # select, one sData, end


# ── Tasks ─────────────────────────────────────────────────────────────────────

def test_config_dump_request():
    # ccTask (CC 109) on ch16 with configToMidi (16).
    assert raw(haken.request_config_dump()) == [(0xBF, 109, 16)]


def test_task_values_match_header():
    assert (Task.CONFIG_TO_MIDI, Task.USER_TO_MIDI) == (16, 32)
    assert (Task.SYS_TO_MIDI, Task.LOADS_TO_MIDI) == (39, 79)


# ── Preset select ─────────────────────────────────────────────────────────────

def test_preset_select_uses_channel_1_without_bank_lsb():
    # The Osmose diverges here from other EaganMatrix devices, which would use
    # channel 16 and send a bank LSB as well.
    assert raw(haken.select_preset(bank=3, program=17)) == [
        (0xB0, 0, 3),    # ccBankH on ch1
        (0xC0, 17),      # program change on ch1
    ]


def test_preset_select_rejects_out_of_range_bank():
    with pytest.raises(ValueError):
        haken.select_preset(bank=128, program=0)


# ── Extended macros: the easiest thing in this protocol to get wrong ──────────

@pytest.mark.parametrize("n,lsb,msb", [
    (7,  86,  40),   # start of the lower bank
    (30, 86,  63),   # end of the CC 40-63 run
    (31, 86, 102),   # lower bank continues into CC 102-119
    (48, 86, 119),   # end of the lower bank
    (49, 97,  40),   # upper bank REUSES CC 40-63, distinguished by CC 97
    (72, 97,  63),
    (73, 97, 102),
    (90, 97, 119),   # end of the upper bank
])
def test_macro_address_boundaries(n, lsb, msb):
    addr = haken.macro_address(n)
    assert (addr.lsb_cc, addr.msb_cc) == (lsb, msb)


def test_lower_and_upper_banks_share_cc_numbers():
    """m7 and m49 both live on CC 40 — only the preceding LSB CC tells them apart."""
    assert haken.macro_address(7).msb_cc == haken.macro_address(49).msb_cc == 40
    assert haken.macro_address(7).lsb_cc != haken.macro_address(49).lsb_cc


@pytest.mark.parametrize("n", [0, 6, 91, 200])
def test_macro_address_rejects_out_of_range(n):
    with pytest.raises(ValueError):
        haken.macro_address(n)


def test_set_macro_sends_lsb_before_msb():
    # The LSB selects which bank the following MSB refers to, so order matters.
    msgs = raw(haken.set_macro(7, 0x2000))
    assert msgs == [
        (0xB0, 86, 0x00),   # ccFracIM48, LSB = 0
        (0xB0, 40, 0x40),   # m7 MSB = 0x2000 >> 7
    ]


def test_set_macro_splits_14_bit_value():
    msgs = raw(haken.set_macro(90, 0x3FFF))
    assert msgs == [(0xB0, 97, 0x7F), (0xB0, 119, 0x7F)]


def test_set_macro_rejects_out_of_range_value():
    with pytest.raises(ValueError):
        haken.set_macro(7, 0x4000)


# ── Inbound filtering ─────────────────────────────────────────────────────────

def test_the_HEARTBEAT_is_ccEdState_on_channel_16():
    """The only unprompted traffic this instrument produces, ~10.05 s apart.

    IT WAS `test_dsp_ping_is_recognised` AND IT PINNED THE BUG. The old
    assertion was that `is_dsp_ping` returns True for a **channel 1** CC 117 —
    which is `m46`/`m88`, a macro MSB, and is what the predicate was actually
    matching on: twice per configuration dump, 24 times across the ten
    committed captures, and never once the thing its docstring named. There is
    no channel-16 CC 117 anywhere in this repository.

    A test can pin a fault as firmly as it pins a feature, and this one did for
    the life of the project — because it asserted the behaviour the code had
    rather than the behaviour the docstring claimed, and nobody compared the
    two. Found by the 2026-08-02 documentation audit.
    """
    beat = mido.Message("control_change", channel=haken.CH_CONFIG,
                        control=int(haken.CC.ED_STATE), value=1)
    assert haken.is_heartbeat(beat)


def test_a_MACRO_is_not_a_heartbeat_however_familiar_the_number():
    """THE CHANNEL IS HALF THE PREDICATE.

    `HakenMidi.h` reuses small integers across five namespaces and the sharpest
    is the same CC number meaning different things on channel 1 and channel 16
    — CC 40 is a macro AND `ccRow`, CC 44 is a macro AND `ccMatVal`, CC 117 is
    a macro and unnamed. A predicate on a CC number with no channel test is a
    predicate on half a message.
    """
    # The exact message the old predicate called a ping: a macro MSB.
    macro = mido.Message("control_change", channel=haken.CH_CONTROL,
                         control=int(haken.CC.MACRO_46_88), value=1)
    assert not haken.is_heartbeat(macro)

    # ...and the heartbeat's own number on the WRONG channel is not one either.
    assert not haken.is_heartbeat(
        mido.Message("control_change", channel=haken.CH_CONTROL,
                     control=int(haken.CC.ED_STATE), value=1))
    assert not haken.is_heartbeat(
        mido.Message("control_change", control=12, value=1))


def test_CC_117_is_still_refused_outbound_whatever_it_is_called():
    """THE RULE IS A SEPARATE CLAIM FROM THE NAME, and it survives the rename.

    "Never send CC 117, it silently disables `haken local control`" is
    behavioural — about the instrument — where the name was ours and collided
    with a real vendor mechanism at a different number. It is also the half
    with NO PROVENANCE: every occurrence states it and none cites a source, a
    date or an observation, and it is not in `HakenMidi.h`, whose local-control
    CC is `ccLocal` = 122. Enforced structurally regardless.
    """
    from osmose.wire.router import is_forbidden_outbound
    assert int(haken.CC.MACRO_46_88) == 117
    # ON EVERY CHANNEL, which is the point of the refusal being structural:
    # the rule is about the number reaching the instrument at all.
    for channel in (0, 1, 15):
        blocked = mido.Message("control_change", channel=channel,
                               control=117, value=1)
        assert is_forbidden_outbound(blocked), (
            f"CC 117 is no longer refused outbound on channel {channel + 1}")


def test_editor_traffic_covers_channels_15_and_16():
    for channel in (14, 15):
        msg = mido.Message("control_change", channel=channel, control=56, value=20)
        assert haken.is_editor_traffic(msg)
    assert not haken.is_editor_traffic(
        mido.Message("control_change", channel=0, control=12, value=1))


# ── 14-bit control changes ────────────────────────────────────────────────────

def test_fine_control_sends_the_FRACTION_FIRST():
    """THE PREFIX COMES FIRST AND THAT IS THE WHOLE FORMAT.

    `ccFracIM48` (86) carries the low seven bits of the control change that
    FOLLOWS it. Read the other way round it is wrong by one message and looks
    perfect in every screenshot — which is why this asserts the ORDER and not
    merely the pair. The device transmits it this way always: 48 prefixes per
    dump, each immediately before a macro CC, no strays in either direction.
    """
    assert raw(haken.fine_control(12, (100 << 7) | 42)) == [
        (0xB0, 86, 42),     # ccFracIM48 — the LOW seven, first
        (0xB0, 12, 100),    # the macro's own CC — the HIGH seven
    ]


def test_FINE_MAX_is_127_shifted_not_16383():
    """The fraction REFINES a 7-bit value rather than extending its range.

    `127 << 7` is 16256. A control declared 0..16383 would be unreachable in
    its top 127 counts and would read ~1% low against the instrument's own idea
    of full scale — and a stream carrying no fractions at all reads exactly
    `value / 127`, which only holds at this ceiling.
    """
    assert haken.FINE_MAX == 16256
    assert raw(haken.fine_control(12, haken.FINE_MAX)) == [
        (0xB0, 86, 0), (0xB0, 12, 127)]
    with pytest.raises(ValueError, match="16256"):
        haken.fine_control(12, 16383)


def test_the_six_macros_are_NOT_addressable_through_macro_address():
    """`macro_address` resolves the EXTENDED macros m7..m90 only, where the
    same CC number means two different macros depending on which prefix
    preceded it. Macros i..vi are plain CC 12..17 and go through
    `fine_control`; anything resolving "macro n" across the whole 1..90 range
    has to handle i..vi itself."""
    for n in (1, 6):
        with pytest.raises(ValueError):
            haken.macro_address(n)
    assert haken.macro_address(7).lsb_cc == int(haken.CC.FRAC_I_M48)
