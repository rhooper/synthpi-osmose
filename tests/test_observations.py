################################################################################
# test_observations.py — the single dump -> record mapping.
#
# v1 wrote this twice, in Scanner._entry and MidiLink._remember, and the two had
# already drifted: only the second was guarded on `_clean_recall`. Both
# behaviours were correct; two copies of them is what would have made the NEXT
# divergence invisible. These tests are about the one function, and about the
# instruction being the only thing that differs between its callers.
################################################################################

import pytest

from osmose.core.observations import (
    RecordInstruction,
    empty_slot,
    observation_from_dump,
)
from osmose.store.presets import Observation, PresetDatabase, Source
from osmose.wire.dump import Dump

CONTROL_TEXT = ("i=cutoff_cutoff ii=resonance_filterReso iii=detune_detune\n"
                "iv=filterEnv_envAmt g1=filterTime_envTime g2=drive_drive\n"
                "C=CL_BA_AN\n"
                "A=S.Gulluni")


def dump(name="fat model d", text=CONTROL_TEXT, **fields):
    return Dump(preset_name=name, control_text=text, matrix={53: 14}, **fields)


def test_one_mapping_reads_every_field_out_of_the_control_text():
    obs = observation_from_dump(
        dump(), RecordInstruction(source=Source.SCAN, slot=(30, 2), clean=True))

    assert obs.source is Source.SCAN
    assert obs.name == "fat model d"
    assert obs.slot == (30, 2)
    assert obs.author == "S.Gulluni"
    assert obs.tags == ("CL", "BA", "AN")
    assert obs.macros == ("cutoff", "resonance", "detune", "filterEnv",
                          "filterTime", "drive")
    assert obs.slider_macro == 3, "Pedal2 = 14 is macro iii"


def test_the_macro_tuple_is_always_six_long():
    """The store writes it whole, so a preset that names two macros must leave
    four EMPTY strings rather than a short list — a shorter one silently
    reindexes every label after the gap."""
    obs = observation_from_dump(
        dump(text="i=cutoff ii=res"),
        RecordInstruction(source=Source.FRONT_PANEL))
    assert obs.macros == ("cutoff", "res", "", "", "", "")


def test_a_dump_that_names_nothing_is_a_statement_about_no_preset():
    """Not an error and NOT an empty slot — an empty slot is a positive fact
    with an ADDRESS on it, and only the caller that knows the address can make
    that statement."""
    assert observation_from_dump(
        Dump(), RecordInstruction(source=Source.FRONT_PANEL)) is None
    assert observation_from_dump(
        dump(name="   "), RecordInstruction(source=Source.SCAN, slot=(30, 2))) is None


def test_a_clean_instruction_is_what_keeps_the_snapshot():
    """"As it LOADS", never "as it was last seen". Set by a recall and cleared
    by the first touch of any control, so exactly one dump per recall can be
    kept — otherwise the idle poll files somebody's half-hour-old tweak as the
    preset's own state, the next recall paints that, and the device contradicts
    it 1.4 s later."""
    clean = observation_from_dump(
        dump(), RecordInstruction(source=Source.RECALL_ANSWER, slot=(30, 2),
                                  clean=True))
    dirty = observation_from_dump(
        dump(), RecordInstruction(source=Source.FRONT_PANEL, clean=False))

    assert clean.snapshot["preset_name"] == "fat model d"
    assert dirty.snapshot is None


def test_the_instruction_is_the_only_difference_between_the_two_callers():
    """THE POINT OF THE FILE. A scan and a play-through produce IDENTICAL
    records off the same dump, apart from the things the instruction carries —
    which is what stops the next divergence being invisible.

    Driven with a dump that HAS bytes, or `raw` would be None on both sides and
    the newest field in the mapping would sit outside the guard that exists to
    notice new fields.
    """
    collected = dump(raw=b"\xbf\x38\x14", terminators=1)
    scanned = observation_from_dump(
        collected, RecordInstruction(source=Source.SCAN, slot=(30, 2), clean=True))
    played = observation_from_dump(
        collected, RecordInstruction(source=Source.FRONT_PANEL))

    import dataclasses

    differ = {f.name for f in dataclasses.fields(Observation)
              if getattr(scanned, f.name) != getattr(played, f.name)}
    assert differ == {"source", "slot", "snapshot", "raw"}, \
        "the mapping grew a field the instruction does not account for"


# ── Everything the device said, verbatim ──────────────────────────────────────
# A snapshot is a DECODE and a decode is a claim; the capture is the evidence.
# Every improvement to the decoder so far has been unable to reach data already
# gathered, because what was kept was the reading rather than the reading matter.

def collected(**fields):
    """A dump as the collector hands one over: with the bytes it was made from."""
    return dump(**{"raw": b"\xbf\x38\x14\xaf\x3e\x03\xcf\x00",
                   "terminators": 1, **fields})


def test_a_clean_dump_is_filed_with_the_bytes_it_was_made_from():
    obs = observation_from_dump(
        collected(), RecordInstruction(source=Source.RECALL_ANSWER, slot=(30, 2),
                                       clean=True))
    assert obs.raw is not None
    assert obs.raw.data == b"\xbf\x38\x14\xaf\x3e\x03\xcf\x00"


def test_the_capture_carries_the_facts_the_store_compares_on():
    """The store may not import a decoder, so the three things
    `says_more_than` weighs have to travel beside the blob — worked out by the
    caller that decoded it, which had them anyway."""
    obs = observation_from_dump(
        collected(message_count=650, streams_seen={0, 1, 20}),
        RecordInstruction(source=Source.SCAN, slot=(30, 2), clean=True))

    assert obs.raw.messages == 650
    assert obs.raw.streams == (0, 1, 20)
    assert obs.raw.bursts == 1


def test_a_doubled_capture_says_so():
    """Two bursts in one collection, carried as a fact rather than left to be
    discovered by eye a year from now. It is what stops the bigger, worse blob
    displacing a clean one."""
    obs = observation_from_dump(
        collected(terminators=2),
        RecordInstruction(source=Source.SCAN, slot=(30, 2), clean=True))
    assert obs.raw.bursts == 2


def test_a_truncated_capture_is_still_one_burst():
    obs = observation_from_dump(
        collected(terminators=0),
        RecordInstruction(source=Source.SCAN, slot=(30, 2), clean=True))
    assert obs.raw.bursts == 1


def test_the_bytes_and_the_reading_are_kept_or_dropped_TOGETHER():
    """ONE FLAG, NOT TWO, and this is the assertion that says why.

    `capture_raw.py redecode` writes a snapshot out of every stored capture at
    `clean=True`. So a capture kept from a dump too dirty to cache would come
    back through that door as the preset's own load state — the "as it LOADS,
    not as it was last seen" rule undone one layer down rather than broken.
    """
    dirty = observation_from_dump(
        collected(), RecordInstruction(source=Source.FRONT_PANEL, clean=False))
    assert dirty.snapshot is None and dirty.raw is None


def test_a_dump_rebuilt_from_a_snapshot_offers_no_bytes():
    """It was made from a reading, not from bytes, and saying otherwise would
    file an empty capture — which would turn `raw IS NULL` from "never
    recorded" into a question nobody can answer."""
    from osmose.core.state import dump_from_snapshot, snapshot_from_dump

    rebuilt = dump_from_snapshot(snapshot_from_dump(collected()))
    obs = observation_from_dump(
        rebuilt, RecordInstruction(source=Source.SCAN, slot=(30, 2), clean=True))
    assert obs.raw is None


def test_an_empty_slot_carries_an_address_and_no_name():
    assert empty_slot((30, 1)) == Observation(Source.SCAN, None, (30, 1))


# ── ...and the store agrees ───────────────────────────────────────────────────

def test_a_scan_and_a_front_panel_change_land_on_one_row(tmp_path):
    """The field failure, driven end to end through the mapping rather than
    through hand-built observations: a preset played from the front panel is
    filed addressless, and the scan that later reaches its slot claims that row
    instead of adding a second."""
    store = PresetDatabase(url=f"sqlite:///{tmp_path / 'x.db'}")

    store.record(observation_from_dump(
        dump(name="waterphonie"), RecordInstruction(source=Source.FRONT_PANEL)))
    assert store.get("waterphonie").placed is False

    result = store.record(observation_from_dump(
        dump(name="Waterphonie"),
        RecordInstruction(source=Source.SCAN, slot=(34, 1), clean=True)))

    assert result.absorbed == 1
    assert len([p for p in store.ordered() if p.name.lower() == "waterphonie"]) == 1
    assert store.snapshot_for(34, 1) is not None


def test_the_mapping_never_produces_an_observation_the_store_refuses():
    """`favourite` is refused on everything but an IMPORT, and a dump has no
    opinion about it — so no instruction can ever produce one."""
    for source in Source:
        obs = observation_from_dump(dump(), RecordInstruction(source=source))
        assert obs.favourite is None


@pytest.mark.parametrize("source", list(Source))
def test_every_source_survives_the_round_trip(source, tmp_path):
    store = PresetDatabase(url=f"sqlite:///{tmp_path / f'{source.name}.db'}")
    store.record(observation_from_dump(
        dump(), RecordInstruction(source=source, slot=(30, 2))))
    assert store.at(30, 2).name == "fat model d"
