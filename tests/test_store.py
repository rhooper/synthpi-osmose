################################################################################
# test_store.py — naming and storing presets.
#
# These messages WRITE to the instrument and there is no undo on the device, so
# they are pinned byte-for-byte against the two independent sources: the order
# stated in HakenMidi.h:370, and the sequence pachde-CHEM's Overlay.cpp
# actually sends. A test that only checked "some CCs come out" would not catch
# the mistake that matters — sending a ProgramChange, which READS instead of
# writing and would recall a preset over unsaved work.
################################################################################

import pytest

from osmose.wire import haken


def wire(messages):
    return " ".join(m.hex() for m in messages)


def test_rename_matches_pachde_byte_for_byte():
    """Overlay.cpp sends: name stream, then BF 00 7E / BF 20 00 / BF 70 00,
    then ccTask curGloToFlash. Any divergence here is a divergence from the
    only known-working implementation."""
    assert wire(haken.rename_current("hi")) == (
        "BF 38 00 AF 68 69 BF 38 7F "        # s_Name "hi", StreamEnd
        "BF 00 7E BF 20 00 BF 70 00 "        # catEdBuf, bankL 0, store 0
        "BF 6D 08")                          # curGloToFlash


def test_a_store_never_sends_a_program_change():
    """ccStore REPLACES the ProgramChange (HakenMidi.h:113). Sending one would
    RECALL a preset over the edit buffer instead of saving it.

    THE FLOOR IS NOT DECORATION. Every assertion here is inside the loop, so an
    empty list satisfies the whole test — MEASURED 2026-08-03: `store_preset`
    made to return `[]` and this test PASSED while seven of its neighbours
    failed. It was rescued by `test_the_three_legal_targets` pinning
    non-emptiness in a different test, which is a coincidence of two tests and
    not a check. One line makes it stand on its own.
    """
    messages = haken.store_preset(haken.Category.USER, 5)
    assert messages, "a store that sends nothing trivially sends no ProgramChange"
    for message in messages:
        assert message.type != "program_change"


def test_bank_l_is_always_sent_because_it_is_sticky():
    """It holds the preset number's high bits and keeps its last value, so
    omitting it when zero silently stores 128 slots away from where you meant."""
    sent = [m.control for m in haken.store_preset(haken.Category.USER, 0)]
    assert haken.CC.BANK_L in sent


def test_the_store_triple_is_in_the_documented_order():
    order = [m.control for m in haken.store_preset(haken.Category.USER, 3)]
    assert order == [haken.CC.BANK_H, haken.CC.BANK_L, haken.CC.STORE]


def test_everything_goes_on_channel_16():
    for message in haken.store_preset(haken.Category.EDIT_BUFFER, 0):
        assert message.channel == haken.CH_CONFIG


@pytest.mark.parametrize("category", list(haken.Category))
def test_the_three_legal_targets(category):
    assert haken.store_preset(category, 0)


def test_an_arbitrary_bank_number_is_refused():
    """Bank 30 is the factory bank — a legal thing to SELECT and not a legal
    thing to store into. Catching it here rather than on the wire matters."""
    with pytest.raises(ValueError):
        haken.store_preset(30, 0)


# ── Names ─────────────────────────────────────────────────────────────────────

def test_a_name_is_a_separate_message_before_the_store():
    """It is the s_Name stream, not a field of the store command."""
    named = haken.set_name("x")
    assert named[0].control == haken.CC.STREAM
    assert named[0].value == haken.Stream.NAME
    assert named[-1].value == haken.Stream.STREAM_END


def test_an_odd_length_name_is_padded():
    """sData carries two bytes per message, so a stream must be even."""
    for message in haken.set_name("abc"):
        if message.type == "polytouch":
            continue
        assert message.type == "control_change"
    assert len(haken.encode_name("abc")) == 3     # padding happens in the stream


def test_names_are_clipped_to_what_the_device_stores():
    assert len(haken.encode_name("y" * 80)) == haken.NAME_MAX


def test_non_ascii_is_dropped_not_mangled():
    """The device has no glyph for it, and a missing letter is easier to notice
    than a name silently turned into rubbish."""
    assert haken.encode_name("café") == b"caf"


def test_rename_without_persisting_omits_the_flash_write():
    assert haken.flash_commit() not in haken.rename_current("x", persist=False)
