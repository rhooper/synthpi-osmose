################################################################################
# test_dump.py — decoding a real config dump.
#
# The fixture is an actual capture from the hardware, not invented bytes: a
# decoder tested only against what I imagined the format to be would prove
# nothing about the device.
################################################################################

import json
from pathlib import Path

import mido
import pytest

from osmose.core.state import (
    labels_from_dump,
    parse_author,
    parse_macro_labels,
    parse_tags,
    unescape_credit,
    values_from_dump,
)
from osmose.params import loader
from osmose.wire.dump import (
    MACRO_MSB_CCS,
    MACRO_NUMBER,
    Cell,
    Dump,
    decode,
    split_control_text,
    summarise,
)
from osmose.wire.haken import CC, CH_CONFIG, CH_CONTROL, CellValue, Mat, Stream
from tests import synthetic

FIXTURE = Path(__file__).parent / "fixtures" / "config-dump-alpha.json"


@pytest.fixture(scope="module")
def real_dump():
    raw = json.loads(FIXTURE.read_text())
    return decode([mido.Message.from_bytes(b) for b in raw])


@pytest.fixture(scope="module")
def param_map():
    return loader.load()


# ── Against the real capture ──────────────────────────────────────────────────

def test_dump_is_complete(real_dump):
    """The terminating channel-16 program change was seen."""
    assert real_dump.complete is True
    assert real_dump.message_count > 500


def test_reads_the_preset_name(real_dump):
    assert real_dump.preset_name == synthetic.preset("alpha")["name"]


def test_reads_global_controls(real_dump):
    # Echoed back on channel 1 — the same CCs we send.
    assert real_dump.cc(CC.I) == 68
    assert real_dump.cc(CC.II) == 58
    assert real_dump.cc(CC.PRE) == 64


def test_reads_matrix_configuration(real_dump):
    # Pedal assignment values ARE CC numbers: 64 is sustain, 12 is macro i,
    # which is exactly what Expressive E document as the defaults.
    assert real_dump.mat(Mat.PEDAL_1) == 64
    assert real_dump.mat(Mat.PEDAL_2) == 12
    assert real_dump.mat(Mat.BEND_RANGE) == 103
    assert real_dump.mat(Mat.COMP_OPT) in (0, 1)


def test_sees_the_expected_streams(real_dump):
    assert int(Stream.NAME) in real_dump.streams_seen
    assert int(Stream.CON_TEXT) in real_dump.streams_seen
    assert int(Stream.MAT_POKE) in real_dump.streams_seen


# ── The patch itself ──────────────────────────────────────────────────────────
# The matrix's PATCH POINTS do not travel in a stream. They ride as plain
# channel-16 control changes — ccRow (40), ccCol (41), ccMatVal (44) — which is
# why they went unnoticed for so long: `ch16_cc` is keyed by CC number, so all
# twenty-five of them landed on top of one another and the last one won.

def test_reads_every_patch_point(real_dump):
    """`ccMatVal` appears twenty-five times in this capture."""
    assert len(real_dump.cells) == 25


def test_a_patch_point_says_where_it_is_and_what_it_holds(real_dump):
    """Row 13 is Direct1; column 13 is the first filter's frequency.

    X is concert pitch, so this is the connection that makes the filter track
    the keyboard — the most characteristic line in a subtractive patch, and
    exactly what a subtractive patch ought to contain.
    """
    assert real_dump.cells[(13, 13)] == Cell(value=CellValue.X)


def test_a_fractional_constant_carries_its_digits(real_dump):
    """Direct1 into the first filter's bandwidth: the constant 0.35.

    ccMatDecHi and ccMatDecLo arrive BEFORE the ccMatVal that commits them, and
    are omitted entirely when zero — so a decoder that forgets to clear them
    hands the next plain constant the previous cell's fraction.
    """
    cell = real_dump.cells[(13, 14)]
    assert cell.value == CellValue.DECIMAL
    assert cell.decimal == 0.35


def test_the_digits_are_CLEARED_by_the_commit_that_spends_them():
    """The other half of the docstring above, which the capture cannot state.

    THE TEST ABOVE DOES NOT TEST THIS, and said it did. MEASURED 2026-08-03:
    `dec_hi = dec_lo = 0` deleted from `dump.py` — the exact fault its
    docstring describes, *"a decoder that forgets to clear them hands the next
    plain constant the previous cell's fraction"* — and the whole wire group
    passed, 359 tests. The committed capture never places a digitless constant
    after a decimal one at any address an assertion reads, so the corpus cannot
    exercise the reset. The only thing in the tree that noticed was
    `test_collector.py`'s v1 byte-for-byte gate, which reports it as a
    whole-dict diff naming nothing.

    So it is CONSTRUCTED rather than captured, and that is the right way round
    here: the register reset is a property of the decoder's state machine
    between two cells, and *"absence is silence"* means no capture can be
    relied on to contain the adjacency. A constructed fixture is only as true
    as the belief that built it — the belief here is one line of the protocol
    (`ccMatDecHi`/`ccMatDecLo` are omitted entirely when zero) and the capture
    above is what attests it.
    """
    messages = [
        # A fractional constant that states its digits: 0.40.
        cc(CC.ROW, 13), cc(CC.COL, 14),
        cc(CC.MAT_DEC_HI, 40), cc(CC.MAT_DEC_LO, 0),
        cc(CC.MAT_VAL, int(CellValue.DECIMAL)),
        # ...and one that states NONE, which on this wire is how zero travels.
        cc(CC.ROW, 13), cc(CC.COL, 15),
        cc(CC.MAT_VAL, int(CellValue.DECIMAL)),
    ]
    cells = decode(messages).cells

    assert cells[(13, 14)].decimal == 0.40, "the cell that spent the digits"
    assert cells[(13, 15)] == Cell(value=int(CellValue.DECIMAL)), (
        "the second constant inherited the first one's fraction — the digit "
        "registers were not cleared by the ccMatVal that spent them")


# ── Macro labels ──────────────────────────────────────────────────────────────

def test_macro_labels_from_the_real_preset(real_dump):
    labels = parse_macro_labels(real_dump.control_text)
    assert labels == dict(enumerate(synthetic.preset("alpha")["labels"], start=1))


def test_g1_g2_are_macros_5_and_6():
    """HakenMidi.h calls ccV/ccVI 'Gen1'/'Gen2'; the preset text says g1/g2."""
    labels = parse_macro_labels("i=a_a ii=b_b iii=c_c iv=d_d g1=e_e g2=f_f")
    assert labels[5] == "e" and labels[6] == "f"


def test_category_and_author_lines_are_not_macros():
    """C= and A= look like assignments and must not be mistaken for one."""
    text = "i=cutoff_cutoff\nC=CL_BA_AN\nA=S.Gulluni"
    labels = parse_macro_labels(text)
    assert labels == {1: "cutoff"}


def test_display_name_wins_over_internal_name():
    """`resonance_filterReso` — the first part is what the Osmose shows."""
    assert parse_macro_labels("ii=resonance_filterReso")[2] == "resonance"


def test_missing_macros_are_simply_absent():
    labels = parse_macro_labels("i=one_one g2=six_six")
    assert set(labels) == {1, 6}


def test_empty_control_text_is_harmless():
    assert parse_macro_labels("") == {}
    assert parse_macro_labels("no assignments here") == {}


# ── The author ────────────────────────────────────────────────────────────────

def test_author_comes_from_the_a_line():
    assert parse_author("i=cutoff_cutoff\nC=CL_BA\nA=S.Gulluni") == "S.Gulluni"


def test_author_underscores_are_spaces():
    """Multi-author credits arrive as `A=C.Duquesne_E.Eagan`: the control text
    is space-separated, so the underscore is wire encoding, not the name. It
    is undone at the parse point rather than at each display site."""
    assert parse_author("A=C.Duquesne_E.Eagan") == "C.Duquesne E.Eagan"


def test_author_with_a_stray_space_does_not_double_up():
    """One factory preset really carries `A=C.Duquesne _E.Eagan_G.Bonneau`;
    a plain replace would render the doubled gap."""
    assert (parse_author("A=C.Duquesne _E.Eagan_G.Bonneau")
            == "C.Duquesne E.Eagan G.Bonneau")


def test_no_author_line_is_empty_not_an_error():
    assert parse_author("i=cutoff_cutoff") == ""
    assert parse_author("") == ""


def test_the_underscore_rule_is_reachable_without_a_control_text():
    """`unescape_credit` is the rule on its own, and it has a second caller.

    Fifteen rows of the tracked export held the UNDERSCORED spelling — written
    before `parse_author` undid it — and `repair_from_archives.py` has to ask
    whether a stored credit differs from the vendor's by the ENCODING alone.
    Reaching that through `parse_author("A=" + stored)` works and reads as a
    trick; one rule belongs in one place.
    """
    assert unescape_credit("C.Duquesne_E.Eagan") == "C.Duquesne E.Eagan"
    assert unescape_credit("C.Duquesne _E.Eagan_G.Bonneau") == \
        "C.Duquesne E.Eagan G.Bonneau"
    assert unescape_credit("S.Gulluni") == "S.Gulluni"
    assert unescape_credit("") == ""


def test_a_preset_with_no_A_line_is_the_VENDORS_text_not_our_failure():
    """Haken's own `opeal.mid` ships `C=CL_FG.Bonneau\\nG.Bonneau` — the credit
    run into the `C=` list and the `A=` gone — and the Osmose transmits the
    control text unaltered, which §2 of the corpus document proves byte for
    byte on `fat model d`. So the library's empty author and its undefined
    `FG.Bonneau` tag are both faithful, and neither is a parser fault to fix.
    """
    vendors_own = ("i=attackRatio_fmRatio ii=fmRatio_fmRatio\n"
                   "C=CL_FG.Bonneau\nG.Bonneau\n")
    assert parse_author(vendors_own) == ""
    assert parse_tags(vendors_own) == ["CL", "FG.Bonneau"]


def test_labels_are_keyed_by_param_id(real_dump, param_map):
    labels = labels_from_dump(real_dump, param_map)
    assert labels["macro_1"] == synthetic.preset("alpha")["labels"][0]
    assert labels["macro_6"] == synthetic.preset("alpha")["labels"][5]


# ── Dump to UI values ─────────────────────────────────────────────────────────

def test_values_cover_cc_and_poke_params(real_dump, param_map):
    values = values_from_dump(real_dump, param_map)
    # `68 << 7 | 0` — the macros are 14-bit as of 2026-08-03 and the capture's
    # fraction is 0, as every fraction in it is. That zero is not an accident
    # of this parameter: all ninety pairs in the reference capture carry 0,
    # which is exactly what makes `probe_macro_lsb.py test` sharp — a nonzero
    # one coming back can only have come from us.
    assert values["macro_1"].value == 8704     # from a channel-1 CC, widened
    assert values["pedal_1"].value == 64       # from a matrix poke
    assert values["bend_range"].value == 103


def test_a_value_arrives_with_the_resolution_it_was_read_at(real_dump, param_map):
    """A VALUE AND ITS RESOLUTION ARE ONE FACT. Only the six macros can ever be
    14-bit, and a dump may or may not have carried the prefix that says so — a
    snapshot cached before the fractions were decoded knows seven bits, a
    truncated dump the same, and the device's own front panel reports at seven
    whatever the parameter is declared as. Return the number alone and every
    caller has to supply the other half from somewhere; guess low and a finely
    set macro ratchets to the nearest 1/128 every ten seconds while nobody is
    touching anything.

    THE DECLARATION EXISTS NOW — `bits: 14` and `midi.lsb_cc`, added
    2026-08-03 — so this asserts the thing it was written for rather than the
    placeholder it had to settle for: a macro reads at FOURTEEN when the dump
    carried its fraction and at SEVEN when it did not, and says which."""
    from osmose.core.state import Reading

    values = values_from_dump(real_dump, param_map)
    assert values["macro_1"] == Reading(8704, bits=14)
    # ...and nothing else claims fourteen. Only the six macros can.
    assert {k for k, r in values.items() if r.bits == 14} == {
        f"macro_{n}" for n in range(1, 7)}

    # ── A DUMP THAT CARRIED NO FRACTION READS AT SEVEN, AND SAYS SO ──────
    #
    # Not a fallback — the common case. A snapshot cached before the fractions
    # were decoded knows the top seven bits and nothing else; a truncated dump
    # is the same; and the device's own front panel reports at seven whatever
    # the parameter is declared as. Widening such a value by shifting it would
    # INVENT the low seven, and a caller told `bits=7` can decide once instead
    # of guessing.
    thin = values_from_dump(Dump(ch1_cc={12: 68}), param_map)
    assert thin["macro_1"] == Reading(68, bits=7)


def test_unmentioned_params_are_left_alone(param_map):
    """Absent from the dump means unknown, not zero — inventing a default here
    would be the exact bug this whole feature exists to fix."""
    values = values_from_dump(Dump(), param_map)
    assert values == {}


def test_values_are_clamped_to_the_parameter_range(param_map):
    """Against the parameter's OWN range, and after any widening.

    THE OLD DOCSTRING PREDICTED ITS OWN OBSOLESCENCE and was right: *"correct
    while the reading and the declaration are the same resolution, which is
    every parameter today … clamping a seven-bit number against [0, 16256] is
    a no-op that reads as though it did something."* The macros are 14-bit as
    of 2026-08-03, so both halves are now real and are asserted separately.
    """
    # A 7-bit parameter, clamped as it always was.
    assert values_from_dump(Dump(ch1_cc={83: 200}), param_map)["eq_tilt"].value == 127

    # A 14-bit one, clamped after the fraction has widened it. `127 << 7 | 127`
    # is 16383, which is above FINE_MAX — the fraction refines a 7-bit value
    # rather than extending its range, so the top 127 counts are unreachable
    # and a device that sent them would be clamped rather than believed.
    wide = Dump(ch1_cc={12: 127}, macro_lsb={(86, 12): 127})
    assert values_from_dump(wide, param_map)["macro_1"].value == 16256

    # ...AND THE NO-OP THE OLD DOCSTRING NAMED IS NOW REACHABLE. A seven-bit
    # reading of a 14-bit parameter is not clamped by [0, 16256] at all — it
    # cannot be, it is 128x too small to touch the ceiling. That is why
    # `Reading` carries the resolution: the clamp is not what makes such a
    # value safe, saying which resolution it came at is.
    thin = values_from_dump(Dump(ch1_cc={12: 100}), param_map)["macro_1"]
    assert (thin.value, thin.bits) == (100, 7)


# ── Stream state machine ──────────────────────────────────────────────────────

def cc(control, value, channel=CH_CONFIG):
    return mido.Message("control_change", channel=channel, control=control, value=value)


def sdata(a, b):
    return mido.Message("polytouch", channel=CH_CONFIG, note=a, value=b)


def test_sdata_belongs_to_whichever_stream_is_open():
    """The same bytes mean different things depending on the preceding
    ccStream, which is why decoding has to be a state machine."""
    decoded = decode([
        cc(CC.STREAM, int(Stream.MAT_POKE)), sdata(62, 3),
        cc(CC.STREAM, int(Stream.NAME)), sdata(0x61, 0x62),
    ])
    assert decoded.matrix == {62: 3}
    assert decoded.preset_name == "ab"


def test_text_padding_is_stripped():
    decoded = decode([cc(CC.STREAM, int(Stream.NAME)), sdata(0x61, 0x00)])
    assert decoded.preset_name == "a"


def test_stream_end_closes_the_stream():
    decoded = decode([
        cc(CC.STREAM, int(Stream.MAT_POKE)), sdata(62, 3),
        cc(CC.STREAM, int(Stream.STREAM_END)),
        sdata(99, 99),                        # orphaned — no stream open
    ])
    assert decoded.matrix == {62: 3}


def test_channel_1_and_16_cc_are_kept_apart():
    decoded = decode([cc(20, 5, channel=0), cc(20, 9, channel=CH_CONFIG)])
    assert decoded.ch1_cc[20] == 5
    assert decoded.ch16_cc[20] == 9


def test_empty_input_decodes_to_nothing():
    decoded = decode([])
    assert decoded.message_count == 0 and decoded.complete is False


# ── The boundary, counted ─────────────────────────────────────────────────────
# `complete` says a terminator arrived. It cannot say TWO did, and two is a
# different fault with no other symptom: measured on the Pi, bank 34's snapshots
# have a median of 1,478 messages against 672-682 for banks 30-33 with an
# identical stream set — both bursts of a preset load in one collection. The
# name is right and the values are sound, so counting is the only way to find it.

def terminator():
    return mido.Message("program_change", channel=CH_CONFIG, program=0)


def test_one_burst_has_one_terminator():
    decoded = decode([cc(CC.STREAM, int(Stream.NAME)), sdata(0x61, 0x62),
                      terminator()])
    assert decoded.complete is True and decoded.terminators == 1


def test_two_bursts_in_one_capture_are_counted_as_two():
    """`complete` reads True for both and says nothing about the difference.
    The count is what travels into `RawCapture.bursts`, which is what stops a
    doubled capture displacing a clean one — a bigger blob worth less."""
    decoded = decode([cc(CC.STREAM, int(Stream.NAME)), sdata(0x61, 0x62),
                      terminator(),
                      cc(CC.STREAM, int(Stream.NAME)), sdata(0x63, 0x64),
                      terminator()])
    assert decoded.complete is True and decoded.terminators == 2


def test_a_truncated_burst_has_none():
    """It is still one burst — one that never ended. `capture_of` reads this as
    `max(1, ...)` for exactly that reason."""
    decoded = decode([cc(CC.STREAM, int(Stream.NAME)), sdata(0x61, 0x62)])
    assert decoded.complete is False and decoded.terminators == 0


# ── ...and the bytes stay out of the snapshot ─────────────────────────────────

def test_decoding_does_not_claim_bytes_it_was_not_given():
    """`decode` is a pure parse and it is frequently handed a RE-parse of bytes
    already in the archive — `capture_raw.py redecode` is exactly that. A Dump
    that claimed those as a fresh capture would re-file what it was reading,
    and for a doubled capture would rewrite `bursts` 2 -> 1 and lose the only
    marker that says the boundary is wrong. Only the collector fills this."""
    assert decode([cc(CC.STREAM, int(Stream.NAME)), sdata(0x61, 0x62)]).raw == b""


def test_a_snapshot_does_not_carry_the_bytes():
    """They live in `raw`, one column over, compressed. A base64 copy inside the
    snapshot would roughly double what the archive costs and say nothing new —
    and `snapshot` is loaded by every reader of a cached dump, where `raw` is
    deferred and fetched only for the preset being re-decoded."""
    from osmose.core.state import dump_from_snapshot, snapshot_from_dump

    live = Dump(preset_name="alenvers", streams_seen={1, 20},
                raw=b"\xbf\x38\x00\xaf\x61\x62", terminators=1)
    snapshot = snapshot_from_dump(live)

    assert not any("raw" in key for key in snapshot)
    assert dump_from_snapshot(snapshot).raw == b"", \
        "a dump rebuilt from a reading must not claim to be the reading matter"


def test_split_control_text_handles_a_single_line():
    assert split_control_text("only one") == ["only one"]


# ── Displayed quantities ──────────────────────────────────────────────────────

def test_eq_freq_endpoints(param_map):
    """0 and 127 must land exactly on the header's 120 Hz and 15 kHz.

    `HakenMidi.h`:504 — `ccEqFreq = 84`, glossed with its two endpoints,
    120 Hz and 15 kHz.
    These two were never in doubt and are DERIVED now rather than declared:
    they are the ends of the landmark list, so a `from` cannot come to
    disagree with `anchors[0]`.
    """
    d = param_map.by_id("eq_freq").display
    assert (d.low, d.high, d.scale) == (120.0, 15000.0, "anchors")
    assert (d.anchors[0], d.anchors[-1]) == (120.0, 15000.0)


def test_eq_freq_lands_on_EVERY_vendor_landmark_exactly(param_map):
    """The nine the Haken Editor puts round the arc, at the raw values it
    puts them at — 0, 15.875, 31.75, ... 127, eight equal spacings.

    ─── THIS REPLACES A TEST THAT PINNED A GUESS ──────────────────────────

    It stood as `test_log_scale_midpoint_is_geometric_not_arithmetic`:
    *"a log sweep puts the midpoint at sqrt(120*15000) ~= 1342 Hz"*. True of
    a log sweep, and the control is not one — the Editor's own readout says
    **2 kHz** at raw 64. The assertion was correct arithmetic about a curve
    this project invented, and it made the invention look checked. That is
    the shape to watch for: a test can be right about the code and say
    nothing about the instrument.
    """
    p = param_map.by_id("eq_freq")
    d = p.display
    expected = [120, 135, 330, 885, 2000, 3800, 6500, 10300, 15000]
    assert list(d.anchors) == expected

    def scaled(value):                       # `Theme.scaled`, transcribed
        t = (value - p.lo) / max(1, p.hi - p.lo)
        last = len(d.anchors) - 1
        at = max(0.0, min(1.0, t)) * last
        i = min(last - 1, int(at))
        return d.anchors[i] * (d.anchors[i + 1] / d.anchors[i]) ** (at - i)

    for index, landmark in enumerate(expected):
        raw = p.lo + (p.hi - p.lo) * index / (len(expected) - 1)
        assert scaled(raw) == pytest.approx(landmark), (
            f"landmark {index} ({landmark} Hz) sits at raw {raw}, and the "
            f"reading there is {scaled(raw):.1f}")

    # ...and the midpoint the old test pinned is now the vendor's, not ours.
    assert scaled(63.5) == pytest.approx(2000)
    assert scaled(64) > 1900, (
        "raw 64 is back near the log curve's 1.34 kHz — the guess is back")


def _scaled(param, value):
    """`Theme.scaled`, in Python, for asserting about a declared display.

    The one interpolation lives in QML because three things render a value.
    This is a transcription for the map's OWN arithmetic, and it is only ever
    pointed at displays whose scale is linear and whose endpoints are integers
    — where "transcription" cannot drift into "second opinion".
    """
    d = param.display
    t = (value - param.lo) / max(1, param.hi - param.lo)
    v = d.low + (d.high - d.low) * t
    return min(v, d.cap) if d.cap is not None else v


def test_transpose_reads_the_offset_from_middle_C_at_every_position(param_map):
    """`idMiddleC` is a note number and the panel draws the TRANSPOSE.

    `HakenMidi.h`:1293 — the middle-C transpose: nnMiddleC is normal and 59
    sounds a half step lower, with `nnMiddleC = 60`. So one count is one semitone and
    60 is the zero, and there is no curve to get wrong: the assertion is every
    one of the 49 positions, not the endpoints, because an off-by-one here
    would be worse than showing the raw note number.
    """
    p = param_map.by_id("transpose")
    assert (p.lo, p.hi, p.default) == (36, 84, 60)
    assert p.display.unit == "st" and p.display.signed
    for value in range(p.lo, p.hi + 1):
        assert _scaled(p, value) == value - 60


def test_mono_interval_states_semitones_and_INVENTS_NOTHING(param_map):
    """The unit is the whole of the claim — the number is untouched.

    Attested by the Haken Editor's own menu for poke 48 (`0 Off · 1 Semitone ·
    2 2nd … 12 Octave · 24 2 Octaves · 96 Maximum`), which is what overturned
    the refusal this parameter used to carry. What must NOT follow from that
    is any re-ranging: 62 and 64 occur in the vendor's own factory presets and
    nobody names them, so a display that moved the number would be asserting
    something about values the source does not cover.
    """
    p = param_map.by_id("mono_interval")
    assert p.display.unit == "st"
    assert not p.display.signed, "an interval has no direction to sign"
    for value in (0, 1, 2, 7, 12, 24, 36, 62, 64, 96, 127):
        assert _scaled(p, value) == value


def test_bend_range_reads_MEMBER_semitones_and_pins_at_the_vendors_96(param_map):
    """`min(v, 96) st` — the whole answer to the question the label asks.

    `HakenMidi.h`:1231-6: at or below 96 the raw value IS the member bend
    range in semitones, and above it the members stay at `maxBendRange = 96`
    while the excess selects MPE+ channel 1's range. So the reading is the
    identity map with the vendor's own ceiling on it, and the clamp is the
    load-bearing half: **the one outcome worse than a raw number is a reading
    claiming more member bend than the instrument gives**, which is exactly
    what an uncapped identity would do at the factory-standard 107 (348 of
    the 350 archives that state this parameter).

    What the reading does NOT state — deliberately, argued in
    docs/KNOB_UNITS.md §5 — is the ch1 half above 96. The Editor draws that
    as a pair (`96 : 12`); a knob hub has one number.
    """
    p = param_map.by_id("bend_range")
    assert p.display.unit == "st"
    assert not p.display.signed, "a range has no direction to sign"
    assert p.display.cap == 96
    for value in range(p.lo, p.hi + 1):
        assert _scaled(p, value) == min(value, 96)
    # The factory value and the ceiling, by name: 107 means "members 96,
    # ch1 12", and the member half is what the knob answers.
    assert _scaled(p, 107) == 96
    assert _scaled(p, 96) == 96
    assert _scaled(p, 12) == 12


def test_the_map_declares_a_display_ONLY_where_something_attests_the_unit(param_map):
    """The list is short on purpose, and shortening it is not a regression.

    A unit this project cannot source is worse than no unit — a knob reading
    `-6.0 dB` off a curve nobody measured lies every time it is looked at. So
    the set of parameters carrying a display is pinned, and ADDING one has to
    fail this test and be argued for in `docs/KNOB_UNITS.md`.

    The eleven that are deliberately absent are the interesting half: the
    Haken Editor draws every one of them as a bare 0..127 with no numerical
    style at all (see the doc's §3), so there is no unit to copy even from the
    people who wrote the firmware.
    """
    declared = {p.id for p in param_map.params if p.display}
    assert declared == {"macro_1", "macro_2", "macro_3", "macro_4", "macro_5",
                        "macro_6", "eq_freq", "transpose", "mono_interval",
                        "bend_range"}

    for absent in ("eq_tilt", "eq_mix", "fx_mix", "comp_mix", "pregain",
                   "postgain", "comp_threshold", "comp_attack", "comp_ratio",
                   "headphone_level", "line_level"):
        assert param_map.by_id(absent).display is None, \
            f"{absent} gained a unit — docs/KNOB_UNITS.md says why it has none"


# ── Validation of the new fields ──────────────────────────────────────────────

def test_alt_label_requires_a_label(tmp_path):
    from osmose.params.loader import ParamMapError
    path = tmp_path / "p.yaml"
    path.write_text("""
pages: [{id: a}]
params:
  - id: x
    page: a
    widget: knob
    tier: A
    midi: {kind: cc, cc: 12}
    alt_label: {when: y, is: z}
""")
    with pytest.raises(ParamMapError, match="alt_label needs `label`"):
        loader.load(path)


def test_log_display_rejects_a_zero_start(tmp_path):
    from osmose.params.loader import ParamMapError
    path = tmp_path / "p.yaml"
    path.write_text("""
pages: [{id: a}]
params:
  - id: x
    page: a
    widget: knob
    tier: A
    midi: {kind: cc, cc: 12}
    display: {scale: log, from: 0, to: 100}
""")
    with pytest.raises(ParamMapError, match="log display needs a positive"):
        loader.load(path)


def test_a_display_REFUSES_an_unknown_key(tmp_path):
    """`Option` learned this the expensive way; `display` inherits the lesson.

    An ignored key is a control that silently keeps the fault the key was
    written to fix — `mathces: [1]` on an option, and here `sined: true` would
    be a bipolar knob reading `12` where the author wrote `+12`, with nothing
    anywhere saying so and only the eye able to catch it.
    """
    from osmose.params.loader import ParamMapError
    path = tmp_path / "p.yaml"
    path.write_text("""
pages: [{id: a}]
params:
  - id: x
    page: a
    widget: knob
    tier: A
    midi: {kind: cc, cc: 12}
    display: {unit: st, sined: true}
""")
    with pytest.raises(ParamMapError, match=r"unknown key\(s\) \['sined'\]"):
        loader.load(path)


@pytest.mark.parametrize(("display", "complaint"), [
    ("{scale: anchors}", "needs an `anchors` list"),
    ("{scale: log, from: 1, to: 9, anchors: [1, 9]}", "carried and never consulted"),
    ("{scale: anchors, anchors: [120]}", "at least two landmarks"),
    ("{scale: anchors, anchors: [0, 120]}", "must be positive"),
    ("{scale: anchors, anchors: [120, 80, 900]}", "must ascend"),
])
def test_an_anchored_display_refuses_a_HALF_DECLARATION(tmp_path, display, complaint):
    """Five ways of writing a landmark list that would read plausibly.

    Every one is the same fault from a different side — a declaration whose
    scale and whose data disagree about which is in charge. The `anchors`
    beside a `log` is the one worth naming: nothing would raise, the list
    would be carried through `to_dict` into QML, and `Theme.scaled` would go
    on evaluating the log branch — a control interpolating one way while its
    author had written down the other.
    """
    from osmose.params.loader import ParamMapError
    path = tmp_path / "p.yaml"
    path.write_text(f"""
pages: [{{id: a}}]
params:
  - id: x
    page: a
    widget: knob
    tier: A
    midi: {{kind: cc, cc: 12}}
    display: {display}
""")
    with pytest.raises(ParamMapError, match=complaint):
        loader.load(path)


@pytest.mark.parametrize(("display", "complaint"), [
    ("{unit: st, from: 0, to: 127, cap: 127}", "strictly inside"),
    ("{unit: st, from: 0, to: 127, cap: 150}", "strictly inside"),
    ("{unit: st, from: 0, to: 127, cap: 0}", "strictly inside"),
    ("{unit: st, from: 0, to: 127, cap: many}", "must be a number"),
    ("{unit: Hz, scale: anchors, anchors: [120, 15000], cap: 96}",
     "needs `scale: linear`"),
    ("{unit: Hz, scale: log, from: 1, to: 127, cap: 96}",
     "needs `scale: linear`"),
])
def test_a_capped_display_refuses_a_cap_that_would_lie(tmp_path, display, complaint):
    """A cap outside (from, to) is a declaration that can never do anything —
    at or above `to` it never bites, at or below `from` it erases the scale —
    and a cap on a non-linear display is either a second home for a ceiling
    the anchors already state or an untested branch. Refused rather than
    carried, for the reason `Option` refuses an unknown key: a declaration
    that is silently inert keeps the fault it was written to fix.
    """
    from osmose.params.loader import ParamMapError
    path = tmp_path / "p.yaml"
    path.write_text(f"""
pages: [{{id: a}}]
params:
  - id: x
    page: a
    widget: knob
    tier: A
    midi: {{kind: cc, cc: 12}}
    display: {display}
""")
    with pytest.raises(ParamMapError, match=complaint):
        loader.load(path)


# ── Macros 5 and 6 have two spellings in the wild ─────────────────────────────

def test_macro_labels_accept_roman_v_and_vi():
    """`flip tube` uses v=/vi= where `fat model d` uses g1=/g2=. HakenMidi.h
    names those macros BOTH ccV/ccVI and Gen1/Gen2, so presets use either —
    knowing only the `g` form is why exactly 5 and 6 came up unnamed."""
    text = ("i=structure_structure ii=brightness_brightness iii=speed_speed "
            "iv=echoAmt_delayAmt v=delayFB vi=body_body")
    assert parse_macro_labels(text) == {
        1: "structure", 2: "brightness", 3: "speed",
        4: "echoAmt", 5: "delayFB", 6: "body",
    }


def test_macro_labels_still_accept_g1_and_g2():
    text = "i=cutoff_cutoff g1=filterTime_envTime g2=drive_drive"
    labels = parse_macro_labels(text)
    assert (labels[5], labels[6]) == ("filterTime", "drive")


def test_a_value_with_no_internal_name_is_fine():
    """`v=delayFB` carries no underscore at all."""
    assert parse_macro_labels("v=delayFB")[5] == "delayFB"


def test_vi_is_not_mistaken_for_v_or_i():
    """Alternation order matters: `v` first would leave a stray `i=`, and a
    naive `i` would never match inside `vi` because of the word boundary."""
    labels = parse_macro_labels("v=five_five vi=six_six iv=four_four")
    assert (labels[4], labels[5], labels[6]) == ("four", "five", "six")


# ── Keeping a dump for next time ──────────────────────────────────────────────
# A dump is the only account of what a preset's controls are set to and takes
# the device ~1.4s to send. Storing one is what lets a recall paint the right
# knobs at the moment of the tap instead of a second and a half later.

def test_a_snapshot_round_trips():
    from osmose.core.state import dump_from_snapshot, snapshot_from_dump

    original = Dump(preset_name="alenvers", control_text="i=cutoff_cutoff A=E.E",
                    matrix={40: 107, 53: 14}, formula={6: 3},
                    ch1_cc={12: 64, 83: 64}, ch16_cc={109: 16},
                    streams_seen={1, 20}, complete=True, message_count=620)

    back = dump_from_snapshot(snapshot_from_dump(original))
    assert back == original


def test_a_snapshot_survives_json_with_its_keys_still_numbers():
    """THE TRAP. JSON has no integer keys, so matrix/formula/ch1_cc come back
    as {"40": 107}. Nothing raises on that — every reader simply finds nothing
    and reports the dump as having said nothing, which is a cache that silently
    does not work while looking like it does."""
    import json

    from osmose.core.state import dump_from_snapshot, snapshot_from_dump

    original = Dump(matrix={40: 107}, formula={6: 3}, ch1_cc={12: 64},
                    ch16_cc={56: 20}, streams_seen={20})
    back = dump_from_snapshot(json.loads(json.dumps(snapshot_from_dump(original))))

    assert back.matrix == {40: 107}
    assert back.formula == {6: 3}
    assert back.ch1_cc == {12: 64}
    assert back.ch16_cc == {56: 20}
    assert back.streams_seen == {20}
    assert all(isinstance(k, int) for k in back.matrix)
    assert back.mat(40) == 107, "mat() takes an int and would miss a string key"


def test_a_cached_dump_reads_the_same_as_a_live_one():
    """The point of storing the RAW dump rather than the rendered patch view:
    the same readers run over both, so a cached preset and a just-arrived one
    cannot drift apart."""
    import json

    from osmose.core.state import (
        dump_from_snapshot,
        patch_from_dump,
        snapshot_from_dump,
        values_from_dump,
    )
    from osmose.params import loader

    live = Dump(preset_name="alenvers", control_text="i=cutoff_cutoff",
                matrix={15: 0, 39: 8, 62: 6}, formula={6: 3},
                ch1_cc={12: 100, 20: 33, 83: 70}, streams_seen={1, 20},
                complete=True, message_count=620)
    cached = dump_from_snapshot(json.loads(json.dumps(snapshot_from_dump(live))))

    param_map = loader.load()
    assert values_from_dump(cached, param_map) == values_from_dump(live, param_map)
    assert values_from_dump(cached, param_map), "a snapshot that yields nothing"
    assert patch_from_dump(cached) == patch_from_dump(live)


def test_the_patch_survives_json_with_its_keys_still_a_pair_of_numbers():
    """THE SAME TRAP AS ABOVE, ONE LEVEL WORSE.

    A cell is keyed by (row, column). JSON has no integer keys and no TUPLE
    keys at all — `json.dumps` turns `(13, 13)` into the string `"[13, 13]"`
    without complaint, and nothing on the way back knows to undo it. Every
    reader would then find no cells and draw an empty badge for a preset that
    is full of connections.
    """
    import json

    from osmose.core.state import dump_from_snapshot, snapshot_from_dump

    original = Dump(cells={(13, 13): Cell(value=CellValue.X),
                           (13, 14): Cell(value=CellValue.DECIMAL, dec_hi=40),
                           (16, 0): Cell(value=CellValue.FORMULA_A, muted=True)})
    back = dump_from_snapshot(json.loads(json.dumps(snapshot_from_dump(original))))

    assert back.cells == original.cells
    assert all(isinstance(k, tuple) and len(k) == 2 for k in back.cells)
    assert back.cells[(13, 14)].decimal == 0.40
    assert back.cells[(16, 0)].muted is True


def test_a_snapshot_written_before_cells_existed_still_loads():
    """Every one of the Pi's ~592 cached dumps predates this.

    Snapshots hold the DECODED dump, not the raw messages, so those rows cannot
    grow cells — they refill as presets are recalled. Reading one must give a
    patch with no connections, not an exception.
    """
    from osmose.core.state import dump_from_snapshot

    assert dump_from_snapshot({"preset_name": "alenvers",
                               "matrix": {"40": 107}}).cells == {}


def test_an_empty_snapshot_is_a_dump_that_said_nothing():
    """A row written before caching existed has no snapshot; anything reading
    one must get a Dump that reports nothing rather than raising."""
    from osmose.core.state import dump_from_snapshot

    assert dump_from_snapshot({}) == Dump()


# ── The macro fraction prefix ─────────────────────────────────────────────────
# Every macro the device reports arrives as a PAIR: CC 86 (ccFracIM48) or CC 97
# (ccFracM49M90) carrying the low seven bits, immediately followed by the
# macro's own CC carrying the high seven — `value14 = (msb << 7) | lsb`. The
# header: "cc86 and cc97 values not applied until subsequent macro cc arrives".
#
# `ch1_cc` is keyed by CC NUMBER and cannot hold any of this: all 48 of a dump's
# cc86 messages land on one key, and CC 40..63 / 102..119 each arrive twice, so
# m7's MSB is overwritten by m49's. That is the same collapse that hid the patch
# points on ccMatVal for the life of this project, in the other half of the same
# decoder. `macro_lsb` is keyed by the pair and does not repeat it.

def ch1(control, value):
    return cc(control, value, channel=CH_CONTROL)


def test_the_committed_capture_carries_ninety_prefix_pairs(real_dump):
    """48 on cc86 — macros i..vi plus m7..m48 — and 42 on cc97, m49..m90.
    Ninety macros, every one of them prefixed, in a real capture."""
    assert len(real_dump.macro_lsb) == 90
    assert len([k for k in real_dump.macro_lsb if k[0] == int(CC.FRAC_I_M48)]) == 48
    assert len([k for k in real_dump.macro_lsb if k[0] == int(CC.FRAC_M49_M90)]) == 42


def test_the_prefix_never_lands_in_ch1_cc(real_dump):
    """It is not a parameter and there is nothing to set. Left in, cc86 reads as
    a phantom control holding the last macro's fraction."""
    assert int(CC.FRAC_I_M48) not in real_dump.ch1_cc
    assert int(CC.FRAC_M49_M90) not in real_dump.ch1_cc


def test_every_prefix_in_the_capture_is_zero(real_dump):
    """RECORDED BECAUSE IT IS WHAT MAKES THE HARDWARE PROBE SHARP. Nothing else
    in a dump can produce a nonzero fraction, so a nonzero value coming back
    after `probe_macro_lsb.py test` writes one can only have come from us.

    If this ever fails, the device has sent a real fraction of its own and the
    open question — does the Osmose STORE macros at 14 bits — has answered
    itself. That is a result, not a broken test.
    """
    assert set(real_dump.macro_lsb.values()) == {0}


def test_a_prefix_binds_only_to_the_cc_that_immediately_follows_it():
    """CONSUME-ONCE, NOT STICKY. Whether the DEVICE latches its prefix is
    unproven — that is probe_macro_lsb.py's T3 — and consuming it here means a
    stray prefix cannot bleed into a later macro whichever way the answer
    falls. Any channel-1 CC consumes it, not only a macro one."""
    decoded = decode([ch1(int(CC.FRAC_I_M48), 5), ch1(int(CC.EQ_TILT), 64),
                      ch1(int(CC.I), 60)])

    assert (int(CC.FRAC_I_M48), int(CC.I)) not in decoded.macro_lsb
    assert decoded.ch1_cc[int(CC.EQ_TILT)] == 64
    assert decoded.ch1_cc[int(CC.I)] == 60, "the macro's own value is unaffected"


def test_the_two_banks_do_not_collide():
    """CC 40 is m7 behind cc86 and m49 behind cc97. `ch1_cc[40]` holds whichever
    came last and always will; keying by the pair distinguishes them, and gets
    that for free from the thing that already had to be remembered."""
    decoded = decode([ch1(int(CC.FRAC_I_M48), 5), ch1(40, 1),
                      ch1(int(CC.FRAC_M49_M90), 9), ch1(40, 2)])

    assert decoded.macro_lsb[(int(CC.FRAC_I_M48), 40)] == 5
    assert decoded.macro_lsb[(int(CC.FRAC_M49_M90), 40)] == 9
    assert decoded.ch1_cc[40] == 2, "unchanged: the last one still wins there"


def test_a_macro_with_no_prefix_in_front_of_it_records_no_pair():
    """The header: "if there is no preceding cc86 then low 7' are zero". An
    absent fraction is absent — inventing a zero entry would make a bare CC
    indistinguishable from a prefixed one that happened to carry nothing."""
    decoded = decode([ch1(int(CC.I), 60)])

    assert decoded.macro_lsb == {}
    assert decoded.ch1_cc[int(CC.I)] == 60


def test_a_prefix_with_nothing_after_it_is_simply_dropped():
    """A capture can end mid-pair — a dump that was truncated, or a collection
    that closed on quiet. There is no macro to attach the fraction to."""
    decoded = decode([ch1(int(CC.I), 60), ch1(int(CC.FRAC_I_M48), 7)])

    assert decoded.macro_lsb == {}
    assert int(CC.FRAC_I_M48) not in decoded.ch1_cc


def test_the_fourteen_bit_value_is_the_pair_read_together():
    """What the whole mechanism is for. The header's own worked example is
    cc86=108 then cc14=57 giving iii = 0x1CEC — which is exactly this
    arithmetic, and exactly what `haken.set_macro` already computes."""
    decoded = decode([ch1(int(CC.FRAC_I_M48), 108), ch1(int(CC.III), 57)])

    lsb = decoded.macro_lsb[(int(CC.FRAC_I_M48), int(CC.III))]
    assert (decoded.ch1_cc[int(CC.III)] << 7) | lsb == 0x1CEC


# ── ...and through the snapshot ───────────────────────────────────────────────

def test_the_fractions_survive_json_with_their_keys_still_a_pair_of_numbers():
    """THE TUPLE-KEY TRAP FOR THE THIRD TIME IN THIS PROJECT.

    First integer keys — `matrix`, `formula`, `ch1_cc`, `ch16_cc` come back as
    `{"40": 107}`. Then tuple keys — a patch point is `(row, col)` and
    `json.dumps` turns it into the string `"[13, 13]"`, so every cached preset
    drew an EMPTY badge while being full of connections. `macro_lsb` is keyed
    `(86, 12)` and would go exactly the same way: nothing raises, every reader
    simply finds no fractions, and the cache does nothing at all while looking
    like it works.
    """
    import json

    from osmose.core.state import dump_from_snapshot, snapshot_from_dump

    original = Dump(ch1_cc={int(CC.III): 57},
                    macro_lsb={(int(CC.FRAC_I_M48), int(CC.III)): 108,
                               (int(CC.FRAC_M49_M90), 40): 9})
    back = dump_from_snapshot(json.loads(json.dumps(snapshot_from_dump(original))))

    assert back.macro_lsb == original.macro_lsb
    assert all(isinstance(k, tuple) and len(k) == 2 for k in back.macro_lsb)


def test_a_cached_dump_still_answers_at_the_resolution_it_was_taken_at():
    """The test is not "it round-trips" — it is that THE READER WHOSE SILENCE
    IS THE FAILURE still gets the fractions. `values_from_dump` is the one that
    would quietly report seven bits for a preset the device described at
    fourteen, and no exception, no log line and nothing on the panel would say
    so."""
    import json

    from osmose.core.state import dump_from_snapshot, snapshot_from_dump

    live = decode([ch1(int(CC.FRAC_I_M48), 108), ch1(int(CC.III), 57)])
    cached = dump_from_snapshot(json.loads(json.dumps(snapshot_from_dump(live))))

    key = (int(CC.FRAC_I_M48), int(CC.III))
    assert cached.macro_lsb[key] == 108
    assert (cached.ch1_cc[int(CC.III)] << 7) | cached.macro_lsb[key] == 0x1CEC


def test_a_snapshot_written_before_the_fractions_existed_still_loads():
    """The ~592 dumps cached before `macro_lsb` existed carry none, and cannot
    grow them: a snapshot holds the DECODED dump and the prefixes were dropped
    at decode time. They read as seven bits, which is genuinely all they know,
    and refill as presets are recalled — exactly as `cells` did."""
    from osmose.core.state import dump_from_snapshot

    assert dump_from_snapshot({"preset_name": "alenvers",
                               "ch1_cc": {"12": 64}}).macro_lsb == {}


# ── All ninety macros ─────────────────────────────────────────────────────────
# `macro_lsb` fixed half of the collapse — the LOW seven bits are keyed by the
# pair and no longer overwrite each other. The MSBs still landed in `ch1_cc`,
# keyed by CC number, where CC 40..63 and 102..119 each arrive TWICE in a dump:
# once as m7..m48 behind prefix 86, once as m49..m90 behind prefix 97. So
# `ch1_cc[40]` holds m49 and m7 is simply gone, and every snapshot ever written
# has been discarding forty-two of the ninety macros.
#
# `Dump.macros` is the pairing done at the one place that has both halves AND
# the prefix that says which bank they belong to: macro number -> 14-bit value.

CAPTURES = (FIXTURE, Path(__file__).parent / "fixtures"
            / "config-dump-beta-formulas.json")


@pytest.fixture(scope="module")
def analog_dump():
    """"fixture beta" — the other committed capture, and the only one with a
    non-rest extended macro in it."""
    raw = json.loads(CAPTURES[1].read_text())
    return decode([mido.Message.from_bytes(b) for b in raw])


@pytest.mark.parametrize("path", CAPTURES, ids=("alpha", "beta"))
def test_ninety_of_ninety_macros_come_out_of_a_real_capture(path):
    """Both captures, all ninety, no gaps — against hardware rather than against
    an idea of the format. Ninety is the whole set: i..vi, then m7..m90."""
    dump = decode([mido.Message.from_bytes(b) for b in json.loads(path.read_text())])

    assert sorted(dump.macros) == list(range(1, 91))
    assert len(dump.macro_lsb) == 90, "one pair per macro, and every one used"


def test_the_extended_macro_msbs_no_longer_collapse(analog_dump):
    """THE TEST THAT WOULD HAVE CAUGHT IT, and it needs no synthetic bytes.

    "fixture beta" holds m46 at MSB 90 while every other extended macro sits at
    `zero14` — and m46 and m88 SHARE CC 117, so `ch1_cc[117]` reads 64, which
    is m88's rest value. Read through `ch1_cc` the preset has no macro 46 and
    never did; nothing raises, nothing logs, and the survivor is a real macro
    holding a plausible number.
    """
    assert analog_dump.macros[46] == (90 << 7)
    assert analog_dump.macros[88] == (64 << 7), "at rest — zero14"
    assert analog_dump.ch1_cc[117] == 64, "the collapse itself, still there"

    # And the two really are one CC apart from being indistinguishable.
    from osmose.wire.haken import macro_address
    assert macro_address(46).msb_cc == macro_address(88).msb_cc == 117


def test_a_macro_is_the_fourteen_bit_value_of_its_pair(real_dump):
    """`(msb << 7) | lsb`, the same arithmetic `haken.set_macro` writes with.
    Macro i of "fixture alpha" is CC 12 = 68, prefixed by a zero fraction."""
    assert real_dump.macros[1] == (real_dump.ch1_cc[int(CC.I)] << 7)
    assert real_dump.macros[1] == 8704
    assert real_dump.macro_lsb[(int(CC.FRAC_I_M48), int(CC.I))] == 0


def test_the_bank_boundaries_are_the_ones_haken_states():
    """FOUR BOUNDARIES, verified against `haken.macro_address` rather than
    restated here — one wrong entry mislabels a macro instead of failing, and a
    table nobody can check is worse than no table.

    m7 -> CC 40, m31 -> CC 102 (both behind prefix 86); m49 -> CC 40,
    m73 -> CC 102 (both behind prefix 97). The ends matter as much as the
    starts, so those are asserted too.
    """
    from osmose.wire.haken import macro_address

    for number in range(7, 91):
        address = macro_address(number)
        assert MACRO_NUMBER[(address.lsb_cc, address.msb_cc)] == number

    lower, upper = int(CC.FRAC_I_M48), int(CC.FRAC_M49_M90)
    assert MACRO_NUMBER[(lower, 40)] == 7 and MACRO_NUMBER[(lower, 63)] == 30
    assert MACRO_NUMBER[(lower, 102)] == 31 and MACRO_NUMBER[(lower, 119)] == 48
    assert MACRO_NUMBER[(upper, 40)] == 49 and MACRO_NUMBER[(upper, 63)] == 72
    assert MACRO_NUMBER[(upper, 102)] == 73 and MACRO_NUMBER[(upper, 119)] == 90

    assert len(MACRO_NUMBER) == 90
    assert sorted(MACRO_NUMBER.values()) == list(range(1, 91))


def test_the_front_panel_six_are_handled_here_because_haken_refuses_them():
    """`macro_address` resolves the EXTENDED macros only and raises below 7, so
    i..vi cannot come from it. They are plain CC 12..17, prefixed by ccFracIM48
    like the rest of the lower bank."""
    from osmose.wire.haken import macro_address

    with pytest.raises(ValueError, match="out of range"):
        macro_address(6)

    for number in range(1, 7):
        assert MACRO_NUMBER[(int(CC.FRAC_I_M48), 11 + number)] == number


def test_the_msb_cc_set_is_the_msb_half_of_the_table():
    """Derived rather than written twice — the two cannot drift. 48 numbers, and
    24 of them mean two different macros depending on the prefix."""
    assert MACRO_MSB_CCS == (frozenset(range(12, 18)) | frozenset(range(40, 64))
                             | frozenset(range(102, 120)))
    assert len(MACRO_MSB_CCS) == 48


def test_the_two_banks_land_on_two_different_macros():
    """CC 40 is m7 behind cc86 and m49 behind cc97. This is the whole fault in
    four messages: `ch1_cc[40]` can only be one of them and always will be."""
    decoded = decode([ch1(int(CC.FRAC_I_M48), 5), ch1(40, 1),
                      ch1(int(CC.FRAC_M49_M90), 9), ch1(40, 2)])

    assert decoded.macros[7] == (1 << 7) | 5
    assert decoded.macros[49] == (2 << 7) | 9
    assert decoded.ch1_cc[40] == 2, "unchanged: the last one still wins there"


def test_a_macro_with_no_prefix_is_not_claimed_for_either_bank():
    """Without a prefix, CC 41 is m8 or m50 depending on a message sent minutes
    ago. `ch1_cc` is that macro's only account, at seven bits, which is what it
    is worth — a guess here would be indistinguishable from a reading."""
    decoded = decode([ch1(41, 60)])

    assert decoded.macros == {}
    assert decoded.ch1_cc[41] == 60


def test_the_upper_prefix_does_not_name_a_front_panel_macro():
    """ccFracM49M90 is the upper bank's prefix and macros i..vi have no
    representation in it, so (97, 12) addresses nothing. The fraction is still
    recorded — that pairing is observed — but no macro number is invented."""
    decoded = decode([ch1(int(CC.FRAC_M49_M90), 5), ch1(int(CC.I), 60)])

    assert decoded.macros == {}
    assert decoded.macro_lsb[(int(CC.FRAC_M49_M90), int(CC.I))] == 5
    assert decoded.ch1_cc[int(CC.I)] == 60


# ── ...and through the snapshot ───────────────────────────────────────────────

def test_the_macros_survive_json_with_their_keys_still_numbers():
    """JSON has no integer keys, for the fourth time in this file. A reader that
    asks for `macros[46]` against `{"46": 11520}` finds nothing and reports a
    macro the device described as one it never mentioned."""
    from osmose.core.state import dump_from_snapshot, snapshot_from_dump

    original = Dump(macros={1: 8704, 46: 11520, 90: 8192})
    back = dump_from_snapshot(json.loads(json.dumps(snapshot_from_dump(original))))

    assert back.macros == original.macros
    assert all(isinstance(k, int) for k in back.macros)
    assert back.macros[46] == 11520


def test_a_cached_dump_knows_as_many_macros_as_the_wire_did(analog_dump):
    """THE POINT OF PUTTING IT IN THE SNAPSHOT. `macros` cannot be rebuilt from
    what the snapshot already held: `ch1_cc` lost forty-two of the MSBs before
    it was written and `macro_lsb` carries the low seven bits only. Leave it out
    and a cached preset answers for 48 macros where the live one answered for
    90 — the cache silently knowing less than the wire."""
    from osmose.core.state import dump_from_snapshot, snapshot_from_dump

    cached = dump_from_snapshot(
        json.loads(json.dumps(snapshot_from_dump(analog_dump))))

    assert cached.macros == analog_dump.macros
    assert len(cached.macros) == 90
    assert cached.macros[46] == 11520, "the one the collapse used to eat"


def test_a_snapshot_written_before_the_macros_existed_still_loads():
    """Every cached dump on the Pi predates this. They refill as presets are
    recalled, exactly as `cells` did — but unlike `cells`, which read as a
    preset with no connections, these read as 48 macros out of 90, which is the
    harder kind to notice."""
    from osmose.core.state import dump_from_snapshot

    assert dump_from_snapshot({"preset_name": "alenvers",
                               "ch1_cc": {"12": 64}}).macros == {}


################################################################################
# What the device says about ITSELF
#
# THE OSMOSE ANSWERS NO DISCOVERY REQUEST — not Haken's editor handshake, and
# not MIDI 1.0's own universal Identity Request, which was tried on 2026-08-02
# against both ports and all 128 device ids and drew silence everywhere. It
# volunteers its firmware and its hardware type in every configuration dump
# regardless, and nothing read them for the whole life of this project.
#
# EVERY ASSERTION BELOW IS DRIVEN FROM A COMMITTED CAPTURE and needs no
# instrument, which is the point: the answer was retrospectively available from
# files that had been in this repository for months.
################################################################################


def test_the_dump_states_the_firmware_it_came_from(real_dump):
    """`cc102=8 cc103=28` -> `8 << 7 | 28` = 1052 = version 10.52.

    The raw number is hundredths, so the text form is not cosmetic — 1052 read
    as a version is nine hundred and fifty-two wrong.
    """
    assert real_dump.firmware == 1052
    assert real_dump.firmware_text == "10.52"


def test_the_dump_states_which_instrument_it_came_from(real_dump):
    """`cc104=24` -> `24 >> 2` = 6 = Osmose.

    The low two bits are the top of the CVC serial, not part of the hardware
    field — read whole, cc104 says "hardware 24", which the header does not
    enumerate at all.
    """
    assert real_dump.ch16_cc[int(CC.CVC_HIGH)] == 24
    assert real_dump.hardware == 6
    assert real_dump.hardware_name == "Osmose"


def test_the_identity_is_one_phrase_so_the_wording_cannot_drift(real_dump):
    """Three callers say this — the banner, the sync line and the canary's
    verdict — and each building the phrase itself is three ways to disagree."""
    assert real_dump.identity == "firmware 10.52, Osmose"
    assert "firmware 10.52, Osmose" in summarise(real_dump)


def test_the_other_committed_capture_agrees():
    """A DIFFERENT PRESET, A DIFFERENT DAY, THE SAME INSTRUMENT. One capture
    saying 10.52 is a reading; two agreeing is a fact about the unit, and it
    is what lets the header this project reasons from be called MATCHED rather
    than assumed."""
    path = FIXTURE.with_name("config-dump-beta-formulas.json")
    other = decode([mido.Message.from_bytes(b)
                    for b in json.loads(path.read_text())])
    assert other.firmware_text == "10.52"
    assert other.hardware_name == "Osmose"


def test_a_dump_that_did_not_say_says_None_and_not_zero():
    """A ~20-message ANNOUNCEMENT carries no identity, and that is normal.

    Zero would be a plausible wrong answer twice over — firmware "0.00" and
    hardware 0, which the header does not enumerate — and the whole point of
    the field is to be a trigger for the "re-run after a firmware update"
    flags. A trigger that reads 0.00 on every announcement fires constantly.
    """
    empty = Dump()
    assert empty.firmware is None
    assert empty.hardware is None
    assert empty.firmware_text == "" and empty.hardware_name == ""
    assert empty.identity == ""


def test_half_an_answer_is_not_half_a_version():
    """One byte of two is a WRONG version, not an approximate one — `hi` alone
    would read 8 as 0.08 and `lo` alone 28 as 0.28."""
    assert decode([cc(CC.VERS_HI, 8)]).firmware is None
    assert decode([cc(CC.VERS_LO, 28)]).firmware is None
    assert decode([cc(CC.VERS_HI, 8), cc(CC.VERS_LO, 28)]).firmware == 1052


def test_an_unenumerated_hardware_type_says_its_number():
    """The header stops at 11. A twelfth instrument must not read as "Osmose",
    and must not read as nothing either — the number is the finding."""
    assert decode([cc(CC.CVC_HIGH, 12 << 2)]).hardware_name == "hardw 12"


def test_the_patch_view_carries_the_identity_to_the_surface(real_dump):
    """`patch_from_dump` is how the INFO view learns it — TODO item 6.

    The identity was measured, logged and invisible: the banner, one log line
    per connection and the canary's verdict were the only places it reached.
    The patch dict is the carrier the detail modal already reads, and because
    `identity` is a property over `ch16_cc` — which a snapshot round-trips —
    every dump ever cached answers retrospectively through the same reader.
    """
    from osmose.core.state import patch_from_dump

    assert patch_from_dump(real_dump)["identity"] == "firmware 10.52, Osmose"


def test_the_patch_view_says_nothing_for_a_dump_that_did_not_say(real_dump):
    """Empty string, never a plausible zero — the same rule as the properties.

    A volunteered collection opens ON the first `ccStream` and the identity
    CCs precede it, so a front-panel preset change decodes perfectly with no
    identity in it. The INFO view words that as "not stated in this capture",
    and the empty string here is what it words it FROM.
    """
    from dataclasses import replace

    from osmose.core.state import patch_from_dump

    stripped = replace(real_dump, ch16_cc={
        k: v for k, v in real_dump.ch16_cc.items()
        if k not in (int(CC.VERS_HI), int(CC.VERS_LO), int(CC.CVC_HIGH))})
    assert stripped.message_count > 500, "the stripped dump must still READ"
    assert patch_from_dump(stripped)["identity"] == ""


def test_every_config_burst_in_the_corpus_states_it_and_no_announcement_does():
    """THE IDENTITY TRAVELS WITH THE CONFIGURATION, in all four scenarios.

    This is the same split `substantive` already turns on — stream 20 rides
    with the config and never with the announcement — so anything reading the
    identity inherits the announcement guard for free rather than needing one
    of its own. Asserted across the whole corpus so that a capture taken after
    a firmware update fails here rather than being quietly believed.
    """
    from . import corpus

    config, announcements = 0, 0
    for name in corpus.scenarios():
        for burst in corpus.substantial(name):
            told_matrix = int(Stream.MAT_POKE) in burst.dump.streams_seen
            if told_matrix:
                config += 1
                assert burst.dump.identity == "firmware 10.52, Osmose", \
                    f"{name} burst {burst.index} did not state the device"
            else:
                announcements += 1
                assert burst.dump.identity == "", \
                    f"{name} burst {burst.index} is an announcement with an identity"
    assert config == 10 and announcements == 3, \
        f"the corpus changed shape: {config} config bursts, {announcements} announcements"


################################################################################
# A seven-bit reading of a fourteen-bit control
#
# THE COMMON CASE, not an edge one. The device's front panel reports at seven
# bits whatever the parameter is declared as, a truncated dump carries no
# fractions, and every snapshot cached before the fractions were decoded knows
# the top seven and nothing else. The idle poll delivers one every ten seconds.
################################################################################

def test_a_seven_bit_reading_that_CONFIRMS_the_top_keeps_our_fraction(param_map):
    """Otherwise a finely-set macro RATCHETS to the nearest 1/128 every ten
    seconds while nobody is touching anything.

    No gesture to correlate it with, no error, no log line — it presents as
    "the macros drift", which is not a bug report anybody can act on. This is
    the exact failure `Reading` was built to make impossible, and `reconcile`
    is the function that has to act on it: `Reading` only carries the fact.
    """
    from osmose.core.state import Reading, reconcile

    macro = param_map.by_id("macro_1")
    held = Reading((100 << 7) | 46, bits=14)          # we set it finely

    # The device confirms the top seven and CANNOT say anything about the low
    # seven. Everything it is able to state agrees, so nothing has moved.
    assert reconcile(macro, Reading(100, bits=7), held) is held


def test_a_seven_bit_reading_that_DISAGREES_widens_by_shifting(param_map):
    """The value has genuinely moved and the low seven are unknown. Zero is the
    only defensible filler — and every fraction in the reference capture is
    zero, so it is also the likeliest."""
    from osmose.core.state import Reading, reconcile

    macro = param_map.by_id("macro_1")
    held = Reading((100 << 7) | 46, bits=14)
    assert reconcile(macro, Reading(64, bits=7), held) == Reading(64 << 7, bits=7)


def test_a_FOURTEEN_bit_reading_always_wins(param_map):
    """It is the whole fact — there is nothing left for us to contribute."""
    from osmose.core.state import Reading, reconcile

    macro = param_map.by_id("macro_1")
    fresh = Reading((7 << 7) | 3, bits=14)
    assert reconcile(macro, fresh, Reading(16000, bits=14)) is fresh


def test_a_SEVEN_bit_control_is_never_touched_by_any_of_this(param_map):
    """Twenty-nine of the thirty-five parameters. A rule that widened them
    would multiply every FX dial by 128."""
    from osmose.core.state import Reading, reconcile

    tilt = param_map.by_id("eq_tilt")
    incoming = Reading(64, bits=7)
    assert reconcile(tilt, incoming, Reading(10, bits=7)) is incoming
