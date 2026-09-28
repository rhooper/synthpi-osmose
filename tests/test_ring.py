################################################################################
# test_ring.py — the MIDI ring buffer, driven with the real corpus.
#
# THE RING IS DRIVEN WITH REAL CAPTURES AND NOT WITH INVENTED MESSAGES, for the
# reason `tests/corpus.py` exists at all: a constructed fixture can only ever be
# as true as the belief that built it, and this project has already shipped a
# whole guard built on a wrong belief about what an announcement contains. So
# the shape tests below push all four conversations and all four performances —
# 8,826 real messages of protocol and playing — through the ring and require
# them back byte for byte.
#
# THE OTHER HALF IS EVICTION, and it cannot be driven with real data because
# the buffer is sixteen megabytes and the corpus is a fraction of one. Both
# clocks are injectable (`Ring(clock=..., wall_clock=...)`, the `IdleMachine`
# pattern) and so is the SIZE, so filling past the budget is a loop rather than
# a wait — and the assertion is the one that matters: THE OLDEST GOES, THE
# NEWEST STAYS, AND WHAT COMES BACK STILL PARSES.
################################################################################

import json
import pathlib
import sys

import mido
import pytest

from osmose.wire import ring as ring_module
from osmose.wire.ring import (
    MAX_PORTS,
    Event,
    Ring,
    corpus_json,
    dump_name,
    midi_bytes,
    prune,
    read_vlq,
    vlq,
)
from tests import synthetic

from . import corpus

HAKEN = "Osmose Haken"
PLAY = "Osmose Play"


class Fake:
    """A clock somebody else advances. Two of them, because the ring keeps
    both: monotonic for the deltas and wall for joining to the log."""

    def __init__(self, start: float = 1000.0, wall: float = 1_785_000_000.0):
        self.now = start
        self._wall_at_start = wall
        self._start = start

    def advance(self, seconds: float) -> None:
        self.now += seconds

    def clock(self) -> float:
        return self.now

    def wall(self) -> float:
        return self._wall_at_start + (self.now - self._start)


def build(**kwargs) -> tuple[Ring, Fake]:
    fake = Fake()
    return Ring(clock=fake.clock, wall_clock=fake.wall, **kwargs), fake


# ── The encoding ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("value, encoded", [
    (0, b"\x00"),
    (0x40, b"\x40"),
    (0x7F, b"\x7f"),
    (0x80, b"\x81\x00"),
    (0x2000, b"\xc0\x00"),
    (0x100000, b"\xc0\x80\x00"),
    (0x0FFFFFFF, b"\xff\xff\xff\x7f"),
])
def test_the_vlq_is_MIDIs_own(value, encoded):
    """The worked examples from the Standard MIDI File specification.

    They are the specification's OWN table rather than numbers chosen here,
    which is what makes this a test of conformance instead of a test that the
    encoder agrees with the decoder."""
    assert vlq(value) == encoded
    assert read_vlq(encoded, 0) == (value, len(encoded))


def test_a_negative_delta_is_refused_rather_than_wrapping():
    """A VLQ has no sign. Silently encoding -1 as an enormous positive would
    put one record several days into the future and every reader would believe
    it."""
    with pytest.raises(ValueError, match="negative"):
        vlq(-1)


# ── Both directions, both ports, one timeline ────────────────────────────────

def test_both_directions_land_in_ONE_ordered_timeline():
    """The whole reason the ring exists. The documented crash is caused by what
    WE send, so `what did we transmit while it was busy` is the question — and
    it is a question about INTERLEAVING, which two separate recordings cannot
    answer."""
    ring, fake = build(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    for index in range(5):
        fake.advance(0.010)
        port.inbound([0xAF, index, 0])
        fake.advance(0.001)
        port.outbound(b"\xb0\x00\x1e")

    events = list(ring.events())
    assert [event.outbound for event in events] == [False, True] * 5
    assert [round(event.offset, 3) for event in events[:4]] == [0.010, 0.011,
                                                                0.021, 0.022]


def test_the_ports_are_told_apart_and_the_labels_come_back():
    ring, fake = build(megabytes=0.1, chunks=4)
    haken, play = ring.port(HAKEN), ring.port(PLAY)
    haken.inbound(b"\xbf\x6f\x01")
    fake.advance(0.005)
    play.inbound(b"\x92\x3c\x64")

    assert [event.port for event in ring.events()] == [HAKEN, PLAY]
    assert ring.ports == (HAKEN, PLAY)


def test_asking_for_the_same_port_twice_does_not_spend_an_index():
    """A transport reopens after every replug, and `UsbTransport.__init__` is
    where the recorder is bound — so a ring that handed out a fresh index per
    call would run out of its eight after seven cable pulls."""
    ring, _ = build(megabytes=0.1, chunks=4)
    first, second = ring.port(HAKEN), ring.port(HAKEN)
    first.inbound(b"\xbf\x6f\x01")
    second.outbound(b"\xb0\x00\x1e")
    assert ring.ports == (HAKEN,)
    assert {event.port for event in ring.events()} == {HAKEN}


def test_a_ninth_port_is_refused_by_NAME_rather_than_silently_colliding():
    """Three bits of the flag byte. A ninth would wrap onto the first and its
    traffic would be filed under somebody else's name."""
    ring, _ = build(megabytes=0.1, chunks=4)
    for index in range(MAX_PORTS):
        ring.port(f"port {index}")
    with pytest.raises(ValueError, match="three bits"):
        ring.port("one too many")


# ── The real corpus, in and back out ─────────────────────────────────────────

@pytest.mark.parametrize("name", corpus.scenarios() + corpus.performances())
def test_every_committed_capture_survives_the_ring_byte_for_byte(name):
    """Real timing, real messages, both kinds of capture.

    A shape mismatch — a length nibble that cannot hold a payload, a delta that
    rounds the wrong way, a chunk boundary landing mid-record — shows up here
    immediately and would not show up against three invented control changes."""
    data = corpus.load(name)
    ring, fake = build(megabytes=1, chunks=8)
    port = ring.port(HAKEN)

    previous = 0.0
    for at, raw in data["messages"]:
        fake.advance(at - previous)
        previous = at
        port.inbound(raw)

    events = list(ring.events())
    assert len(events) == len(data["messages"])
    assert [list(event.data) for event in events] == [raw for _at, raw
                                                      in data["messages"]]
    # ...and the timeline is the instrument's own, to the millisecond the ring
    # stores. The corpus carries four decimal places; the ring carries three.
    # `offset` runs from the ring's FIRST CHUNK ANCHOR, which the fake clock
    # puts at the capture's own zero.
    for event, (at, _raw) in zip(events, data["messages"], strict=True):
        assert event.offset == pytest.approx(at, abs=0.002)


def test_the_whole_corpus_costs_about_five_bytes_a_message():
    """The arithmetic the header states, measured rather than asserted from
    the design. If this drifts, the '16 MB is ~3.3 million messages' figure —
    which is the answer to 'how far back does it reach' — has drifted with it."""
    ring, fake = build(megabytes=1, chunks=8)
    port = ring.port(HAKEN)
    total = 0
    for name in corpus.scenarios():
        previous = 0.0
        for at, raw in corpus.load(name)["messages"]:
            fake.advance(at - previous)
            previous = at
            port.inbound(raw)
            total += 1
    stats = ring.stats()
    assert stats.messages == total
    assert 4.5 <= stats.used / total <= 6.0, (
        f"{stats.used / total:.2f} bytes a message, where the header's table "
        f"says 5 — the capacity figure in it is derived from this")


# ── Eviction ─────────────────────────────────────────────────────────────────

def test_the_OLDEST_goes_and_the_NEWEST_stays():
    """Fill past the budget and prove which end went.

    Driven by SIZE and by an injected clock, so it is a loop and not a wait —
    the suite cannot spend twenty minutes and could never spend sixteen
    megabytes of real traffic."""
    ring, fake = build(megabytes=0.05, chunks=5)
    port = ring.port(HAKEN)

    written = []
    while ring.chunks_evicted < 2:
        fake.advance(0.001)
        raw = bytes([0xAF, len(written) % 128, (len(written) // 128) % 128])
        port.inbound(raw)
        written.append(raw)

    survived = [event.data for event in ring.events()]
    assert survived, "everything was evicted"
    assert survived[-1] == written[-1], "the newest record did not survive"
    assert written[0] not in survived[:1], "the oldest record was not evicted"
    # It is a SUFFIX of what went in: a ring that dropped from the middle, or
    # that resynchronised onto a boundary that was not one, would fail here
    # while still returning a plausible number of plausible messages.
    assert survived == written[len(written) - len(survived):]


def test_eviction_never_exceeds_the_budget_and_never_empties_the_ring():
    """The bound is MEMORY, and it is a fact rather than an estimate: the
    buffer is allocated once and eviction is what keeps it honest. The floor
    matters as much as the ceiling — a ring that evicted everything the moment
    it filled would satisfy 'never exceeds the budget' perfectly."""
    ring, fake = build(megabytes=0.05, chunks=5)
    port = ring.port(HAKEN)
    for index in range(20_000):
        fake.advance(0.0005)
        port.inbound([0xAF, index % 128, 0])
        stats = ring.stats()
        assert stats.used <= stats.capacity

    stats = ring.stats()
    assert stats.chunks_evicted > 0
    assert stats.used >= stats.capacity * (ring._chunks - 2) / ring._chunks, (
        "the ring is holding much less than it paid for — eviction is dropping "
        "more than one chunk, or a chunk is closing far short of full")


def test_what_survives_eviction_still_parses_as_a_MIDI_FILE():
    """The reason chunks exist at all. A circular byte stream cut at an
    arbitrary offset leaves the next reader inside a VLQ, and every record
    after it decodes into something plausible and wrong."""
    ring, fake = build(megabytes=0.05, chunks=5)
    haken, play = ring.port(HAKEN), ring.port(PLAY)
    while ring.chunks_evicted < 2:
        fake.advance(0.002)
        haken.inbound([0xAF, 1, 2])
        haken.outbound(b"\xb0\x00\x1e")
        play.inbound([0x92, 60, 100])

    raw = midi_bytes(ring.events(), stats=ring.stats(), marks=ring.chunk_marks())
    assert raw.startswith(b"MThd")
    parsed = mido.MidiFile(file=_reader(raw))
    played = [message for track in parsed.tracks for message in track
              if not message.is_meta]
    assert len(played) == sum(1 for _ in ring.events())


def _reader(data: bytes):
    import io

    return io.BytesIO(data)


def test_time_is_injectable_all_the_way_to_the_wall_clock():
    """Both clocks, not just the one the deltas use. The wall clock is what
    makes a dump joinable to `~/.xsession-errors`, and a test that could not
    control it could not assert that the join is right."""
    ring, fake = build(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    port.inbound(b"\xbf\x6f\x01")
    fake.advance(12.5)
    port.inbound(b"\xbf\x6f\x01")

    events = list(ring.events())
    assert events[1].wall - events[0].wall == pytest.approx(12.5, abs=0.002)
    assert events[0].wall == pytest.approx(1_785_000_000.0, abs=0.002)


def test_each_chunk_carries_its_own_absolute_time():
    """Deltas say what the SHAPE of a session was; they say nothing about
    when. A dump has to be correlatable against a log stamped in local time, so
    every surviving chunk anchors itself."""
    ring, fake = build(megabytes=0.02, chunks=4)
    port = ring.port(HAKEN)
    while len(ring.chunk_marks()) < 3:
        fake.advance(0.001)
        port.inbound([0xAF, 0, 0])

    marks = ring.chunk_marks()
    assert marks[0][0] == 0.0
    offsets = [offset for offset, _wall in marks]
    walls = [wall for _offset, wall in marks]
    assert offsets == sorted(offsets)
    for (offset, wall) in marks:
        assert wall - walls[0] == pytest.approx(offset, abs=0.002)


# ── Awkward payloads ─────────────────────────────────────────────────────────

def test_a_payload_longer_than_the_length_nibble_still_round_trips():
    """Fourteen bytes is the free case and fifteen is where the escape starts.
    Sysex is the only thing this large and the input port ignores it, so this
    is the branch nothing in ordinary operation would ever exercise."""
    ring, _ = build(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    for length in (1, 14, 15, 16, 200):
        port.outbound(bytes([0xF0] + [0x7F] * (length - 1)))

    assert [len(event.data) for event in ring.events()] == [1, 14, 15, 16, 200]


def test_a_message_too_large_for_a_chunk_is_counted_rather_than_raising():
    """A ring that could take the panel down would be a worse bug than
    anything it helps diagnose. The count is what says it happened."""
    ring, _ = build(megabytes=0.008, chunks=2)
    port = ring.port(HAKEN)
    port.outbound(bytes(9_000))
    assert ring.stats().refused == 1
    assert ring.messages == 0


def test_a_gap_longer_than_a_single_VLQ_byte_survives():
    """127 ms is one byte of delta. The idle poll is ten seconds apart and a
    panel can sit untouched for an hour, so the multi-byte branch is the
    ORDINARY case between bursts rather than an edge."""
    ring, fake = build(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    port.inbound(b"\xbf\x6f\x01")
    fake.advance(3600.0)
    port.inbound(b"\xbf\x6f\x01")

    events = list(ring.events())
    assert events[1].offset == pytest.approx(3600.0, abs=0.002)


# ── The MIDI file ────────────────────────────────────────────────────────────

def test_the_dump_is_a_real_midi_file_mido_can_open():
    ring, fake = build(megabytes=0.5, chunks=4)
    haken, play = ring.port(HAKEN), ring.port(PLAY)
    previous = 0.0
    for at, raw in corpus.load("recall-double-burst")["messages"]:
        fake.advance(at - previous)
        previous = at
        haken.inbound(raw)
    fake.advance(0.5)
    haken.outbound(b"\xb0\x00\x1e")
    play.inbound(b"\x92\x3c\x64")

    parsed = mido.MidiFile(file=_reader(midi_bytes(
        ring.events(), stats=ring.stats(), marks=ring.chunk_marks(),
        reason="a test")))
    names = [track.name for track in parsed.tracks]
    assert names[0] == "osmose midi ring"
    assert f"IN  {HAKEN}" in names
    assert f"OUT {HAKEN}" in names
    assert f"IN  {PLAY}" in names
    # ONE TICK IS ONE MILLISECOND, which is what makes the numbers in the file
    # the numbers in the log.
    assert parsed.ticks_per_beat == 1000
    assert parsed.length == pytest.approx(previous + 0.5, abs=0.01)


def test_the_direction_survives_as_a_TRACK_NAME_and_the_timeline_does_not_split():
    """SMF's own vocabulary for `one timeline, several sources`. A player
    merges tracks by time, so soloing OUT is possible and the interleaving is
    still exactly what happened."""
    ring, fake = build(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    for index in range(4):
        fake.advance(0.100)
        port.inbound([0xAF, index, 0])
        fake.advance(0.050)
        port.outbound(bytes([0xB0, 0x00, index]))

    parsed = mido.MidiFile(file=_reader(midi_bytes(ring.events())))
    merged = [message for message in parsed if not message.is_meta]
    assert len(merged) == 8
    inbound = next(t for t in parsed.tracks if t.name.startswith("IN "))
    outbound = next(t for t in parsed.tracks if t.name.startswith("OUT"))
    assert len([m for m in inbound if not m.is_meta]) == 4
    assert len([m for m in outbound if not m.is_meta]) == 4


def test_the_file_SAYS_what_it_is_and_why_it_was_written():
    """A dump found on disk six months from now has to explain itself. The
    capture corpus makes the same argument with its `notes` field."""
    ring, fake = build(megabytes=0.02, chunks=4)
    port = ring.port(HAKEN)
    while ring.chunks_evicted < 1:
        fake.advance(0.001)
        port.inbound([0xAF, 0, 0])

    parsed = mido.MidiFile(file=_reader(midi_bytes(
        ring.events(), stats=ring.stats(), marks=ring.chunk_marks(),
        reason="the recall gate expired")))
    text = " ".join(message.text for message in parsed.tracks[0]
                    if message.type == "text")
    assert "osmose midi ring" in text
    assert "the recall gate expired" in text
    assert "evicted" in text, (
        "a dump that is the TAIL of a longer session has to say so, or a "
        "reader takes its first message for the start of the story")
    markers = [message for message in parsed.tracks[0] if message.type == "marker"]
    assert markers, "the per-chunk absolute anchors did not reach the file"


def test_a_sysex_is_REFRAMED_for_the_file_rather_than_written_as_it_travelled():
    """On a wire a sysex is `F0 … F7`; in a file it is `F0 <vlq length> <rest>`.
    Writing the wire form gives a file that parses into garbage and complains
    about none of it — mido reads the first data byte as a length.

    Nothing this app sends is a sysex and the USB ports ignore inbound ones, so
    this is the DIN port's branch. It is asserted because the failure is silent
    and would take the rest of the track with it."""
    ring, fake = build(megabytes=0.1, chunks=4)
    port = ring.port("DIN")
    port.inbound(b"\xf0\x00\x00\x37\x06\x01\xf7")
    fake.advance(0.010)
    port.inbound(b"\xbf\x6f\x01")

    parsed = mido.MidiFile(file=_reader(midi_bytes(ring.events())))
    played = [m for track in parsed.tracks for m in track if not m.is_meta]
    assert [m.type for m in played] == ["sysex", "control_change"]
    assert played[0].data == (0x00, 0x00, 0x37, 0x06, 0x01)


def test_a_realtime_byte_is_skipped_and_the_file_says_how_many():
    """Nothing has ever seen one from this instrument — rtmidi is opened
    `ignore_types(timing=True, active_sense=True)` — so this is a guard rather
    than a case. It is asserted because a realtime byte written into a track
    would be read as the start of a meta event and would corrupt everything
    after it."""
    ring, fake = build(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    port.inbound(b"\xf8")
    fake.advance(0.010)
    port.inbound(b"\xbf\x6f\x01")

    parsed = mido.MidiFile(file=_reader(midi_bytes(ring.events(),
                                                   stats=ring.stats())))
    played = [m for track in parsed.tracks for m in track if not m.is_meta]
    assert len(played) == 1
    text = " ".join(m.text for m in parsed.tracks[0] if m.type == "text")
    assert "not representable" in text


# ── The corpus shape ─────────────────────────────────────────────────────────

def test_one_port_writes_a_capture_the_EXISTING_tooling_reads():
    """`messages` is what arrived and `sent` is what we transmitted, on one
    clock — which is exactly what `tests/corpus.py` and
    `scripts/capture_corpus.py` already mean by those two arrays. So a
    crash can become a regression test rather than a story."""
    ring, fake = build(megabytes=0.5, chunks=4)
    port = ring.port(HAKEN)
    previous = 0.0
    for at, raw in corpus.load("recall-double-burst")["messages"]:
        fake.advance(at - previous)
        previous = at
        port.inbound(raw)
    fake.advance(0.1)
    port.outbound(b"\xb0\x00\x1e")

    written = json.loads(corpus_json(ring.events(), ports=ring.ports,
                                     stats=ring.stats()))
    assert written["scenario"] == "ring"
    assert written["port"] == HAKEN
    assert len(written["messages"]) == written["message_count"]
    assert [row[1] for row in written["messages"]] == [
        raw for _at, raw in corpus.load("recall-double-burst")["messages"]]
    assert len(written["sent"]) == 1
    assert written["sent"][0][1] == [0xB0, 0x00, 0x1E]
    assert len(written["sent"][0]) == 3, "capture_corpus reads (t, raw, note)"


def test_the_corpus_shape_SAYS_it_is_a_ring_and_not_a_scenario():
    """The trap this repository already has, one level up: `decode()` returns
    an empty `Dump` for a vendor archive with no exception and nothing anywhere
    saying the file was not understood. A ring dump that looked like a captured
    scenario would be the same fault — nobody chose its contents, it may be the
    tail of a longer session, and its duration is whatever the buffer held."""
    ring, fake = build(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    fake.advance(0.010)
    port.inbound(b"\xbf\x6f\x01")

    written = json.loads(corpus_json(ring.events(), ports=ring.ports,
                                     stats=ring.stats(), reason="a test"))
    assert written["scenario"] == "ring"
    assert "RING DUMP" in written["notes"]
    assert "not a captured scenario" in written["notes"]
    assert "a test" in written["notes"]


def test_two_ports_REFUSE_the_capture_shape_rather_than_being_merged():
    """A corpus capture is ONE port. Two poured into `messages` and `sent`
    would pass every reader in this repository and describe an instrument that
    does not exist: the Haken port's fixed velocity interleaved with the play
    port's real one, on one wire that never carried both."""
    ring, fake = build(megabytes=0.1, chunks=4)
    haken, play = ring.port(HAKEN), ring.port(PLAY)
    haken.inbound(b"\xbf\x6f\x01")
    fake.advance(0.005)
    play.inbound(b"\x92\x3c\x64")

    with pytest.raises(ValueError, match="ONE port"):
        corpus_json(ring.events(), ports=ring.ports)

    only = json.loads(corpus_json(ring.events(), ports=ring.ports, port=PLAY))
    assert only["port"] == PLAY
    assert len(only["messages"]) == 1


def test_a_ring_dump_read_back_through_tests_corpus_gives_the_same_messages():
    """The claim the whole JSON path is for: existing machinery replays it.

    `corpus.bursts()` is what drives every conversation test, and it reads
    `messages` off a file — so a ring written this way is admissible evidence
    in the same sense a capture is."""
    source = corpus.load("front-panel-change")
    ring, fake = build(megabytes=0.5, chunks=4)
    port = ring.port(HAKEN)
    previous = 0.0
    for at, raw in source["messages"]:
        fake.advance(at - previous)
        previous = at
        port.inbound(raw)

    written = json.loads(corpus_json(ring.events(), ports=ring.ports))
    replayed = [mido.Message.from_bytes(bytes(raw))
                for _at, raw in written["messages"]]
    original = [mido.Message.from_bytes(bytes(raw))
                for _at, raw in source["messages"]]
    assert replayed == original


# ── Housekeeping ─────────────────────────────────────────────────────────────

def test_a_dump_is_named_so_that_sorting_it_orders_it_and_it_says_why():
    name = dump_name(1_785_000_000.0, "the recall gate expired")
    assert name.startswith("ring-")
    assert name.endswith(".mid")
    assert "the-recall-gate-expired" in name
    assert dump_name(1_785_000_000.0, "") < dump_name(1_785_000_100.0, "")


def test_pruning_keeps_the_newest_and_removes_the_rest(tmp_path):
    """A dump is up to the whole budget and the Pi runs off an SD card, so a
    feature that writes one per alarm and never tidies fills a disk somewhere
    between three and thirty crashes from now."""
    for index in range(6):
        (tmp_path / f"ring-2026080{index}-000000.mid").write_bytes(b"MThd")
    (tmp_path / "not-a-ring.mid").write_bytes(b"MThd")

    removed = prune(tmp_path, keep=2)
    left = sorted(p.name for p in tmp_path.glob("*.mid"))
    assert len(removed) == 4
    assert left == ["not-a-ring.mid", "ring-20260804-000000.mid",
                    "ring-20260805-000000.mid"]


def test_the_dump_directory_is_not_the_source_tree(tmp_path, monkeypatch):
    """The same argument the preset database's `_data_dir()` makes: a deploy
    rsyncs over the source tree, and the one file you want after a crash is
    the one a deploy would have replaced."""
    monkeypatch.delenv("OSMOSE_RING_DIR", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert ring_module.dump_dir() == tmp_path / "osmose" / "midi-ring"

    monkeypatch.setenv("OSMOSE_RING_DIR", str(tmp_path / "elsewhere"))
    assert ring_module.dump_dir() == tmp_path / "elsewhere"


def test_writing_both_forms_creates_the_directory_and_returns_the_path(tmp_path):
    ring, fake = build(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    fake.advance(0.010)
    port.inbound(b"\xbf\x6f\x01")

    midi = ring.write_midi(tmp_path / "deep" / "ring.mid", reason="a test")
    js = ring.write_json(tmp_path / "deep" / "ring.json", reason="a test")
    assert midi.exists() and js.exists()
    assert mido.MidiFile(midi).tracks
    assert json.loads(js.read_text())["scenario"] == "ring"


def test_an_empty_ring_writes_a_file_rather_than_failing():
    """The state a dump is most likely to be taken in is not the interesting
    one — somebody triggers it a second after the process started. An exception
    from the diagnostic path would be a diagnostic that stops working exactly
    when it is needed."""
    ring, _ = build(megabytes=0.1, chunks=4)
    ring.port(HAKEN)
    raw = midi_bytes(ring.events(), stats=ring.stats(), marks=ring.chunk_marks())
    assert mido.MidiFile(file=_reader(raw)).tracks
    assert json.loads(corpus_json(ring.events(), ports=ring.ports))["messages"] == []


def test_a_one_chunk_ring_is_refused():
    """With one chunk, eviction empties the ring completely — so the object
    would be silently useless rather than merely small."""
    with pytest.raises(ValueError, match="two chunks"):
        Ring(megabytes=1, chunks=1)


# ── Reading it live ──────────────────────────────────────────────────────────
#
# A SECOND READER OF THE SAME DATA, and its needs are the opposite of the
# dump's: a few dozen rows out of millions, asked for again every frame or two,
# on a machine with a 16 ms tick. The forensic record is still the point — none
# of this may cost the append anything — but a structure that could only ever
# be read whole would have to be rebuilt to serve a view, and that is a
# decision worth making once rather than twice.

def filled(ring, port, count, *, every=0.001, fake=None, raw=None):
    for index in range(count):
        if fake is not None:
            fake.advance(every)
        port.inbound(raw if raw is not None else [0xAF, index % 128, 0])


def test_a_view_APPENDS_from_a_cursor_rather_than_re_reading():
    """The shape the log viewer already uses against `osmose/log.py`: keep one
    integer, ask `since(it)` next frame, insert what comes back in one block.
    Re-reading is what makes a live view expensive, and at ~100 messages a
    second re-reading is what it would do."""
    ring, fake = build(megabytes=0.5, chunks=4)
    port = ring.port(HAKEN)
    filled(ring, port, 20, fake=fake)

    cursor = ring.cursor
    assert ring.since(cursor) == [], "nothing has happened since"

    filled(ring, port, 5, fake=fake)
    fresh = ring.since(cursor)
    assert [event.seq for event in fresh] == [20, 21, 22, 23, 24]
    assert ring.since(fresh[-1].seq + 1) == []


def test_the_sequence_number_counts_the_SESSION_and_not_the_buffer():
    """So a view can tell "nothing new" from "records were evicted out from
    under me" — a jump in `seq` is the second, and it is visible rather than
    silent."""
    ring, fake = build(megabytes=0.02, chunks=4)
    port = ring.port(HAKEN)
    while ring.chunks_evicted < 1:
        fake.advance(0.001)
        port.inbound([0xAF, 0, 0])

    assert ring.oldest_seq > 0, "nothing was evicted"
    # `scan` past the whole ring, or the cap below would be what decides where
    # this starts and the test would be about the cap.
    rows = ring.since(0, scan=1_000_000)
    assert rows[0].seq == ring.oldest_seq
    assert rows[-1].seq == ring.cursor - 1
    assert [row.seq for row in rows] == list(range(rows[0].seq, ring.cursor))


def test_the_tail_does_not_read_the_whole_buffer_to_show_fifty_rows():
    """A record is variable-length, so a chunk can only be read FORWARDS from
    its start — which without checkpoints makes "the last fifty" a decode of up
    to two hundred thousand. Asserted by COUNTING THE BYTES TOUCHED rather than
    by timing, because a timing assertion on a shared runner is a flake."""
    ring, fake = build(megabytes=1, chunks=4)
    port = ring.port(HAKEN)
    filled(ring, port, 20_000, fake=fake)

    seen = []
    real = ring_module.read_vlq
    ring_module.read_vlq = lambda buf, at: (seen.append(at), real(buf, at))[1]
    try:
        rows = ring.tail(50)
    finally:
        ring_module.read_vlq = real

    assert [row.seq for row in rows] == list(range(19_950, 20_000))
    assert len(seen) < 400, (
        f"{len(seen)} records walked to show 50 — the checkpoint index is not "
        f"being used, and on the Pi that is a dropped frame per refresh")


def test_the_tail_reaches_back_further_WHEN_A_FILTER_ASKS_IT_TO():
    """With no filter the last N records ARE the answer; with one there is no
    telling how far back a match is. Both bounds are deliberate and the second
    is the one that can under-deliver."""
    ring, fake = build(megabytes=1, chunks=4)
    haken, play = ring.port(HAKEN), ring.port(PLAY)
    play.inbound(b"\x92\x3c\x64")
    filled(ring, haken, 500, fake=fake)

    assert ring.tail(10) == ring.tail(10, scan=10)
    assert len(ring.tail(5, port=PLAY)) == 1, \
        "the default scan did not reach past 500 unmatching records"
    assert ring.tail(5, port=PLAY, scan=10) == [], \
        "an explicit scan was not honoured"


def test_since_BOUNDS_ITS_OWN_WORK_when_a_view_has_been_away():
    """A paused view comes back to a cursor a hundred thousand records behind,
    and catching that up in one frame is not something a 16 ms tick can pay
    for. It starts at `cursor - scan` instead, and the caller sees the gap as a
    jump in `seq` rather than as a stutter."""
    ring, fake = build(megabytes=1, chunks=4)
    port = ring.port(HAKEN)
    filled(ring, port, 5_000, fake=fake)

    caught_up = ring.since(0, scan=100)
    assert len(caught_up) == 100
    assert caught_up[0].seq == 4_900, "it walked further back than it was told"


def test_a_filter_is_a_SCAN_and_never_a_decode():
    """Port and direction are in the flag byte; channel and type are the first
    byte of the payload. All three are read without slicing the payload out or
    building an `Event`, so filtering makes the walk CHEAPER rather than
    dearer — which is what lets a view offer it at all against ~100 messages a
    second."""
    ring, fake = build(megabytes=0.5, chunks=4)
    haken, play = ring.port(HAKEN), ring.port(PLAY)
    haken.inbound(b"\xbf\x6f\x01")          # ch16 cc
    fake.advance(0.001)
    haken.outbound(b"\xb0\x00\x1e")         # ch1 cc, ours
    fake.advance(0.001)
    play.inbound(b"\x92\x3c\x64")           # ch3 note on
    fake.advance(0.001)
    haken.inbound(b"\xaf\x00\x01")          # ch16 sData

    assert len(ring.tail(10, port=PLAY)) == 1
    assert len(ring.tail(10, outbound=True)) == 1
    assert len(ring.tail(10, channels={15})) == 2       # zero-based: channel 16
    assert len(ring.tail(10, types={0xB0})) == 2
    assert len(ring.tail(10, types={0xB0}, channels={15})) == 1
    assert len(ring.tail(10, port={HAKEN, PLAY})) == 4


def test_the_walk_and_the_dump_see_the_same_records():
    """`events()` is `_walk()` with no start and no filter. Stated as a test
    because the dump is the load-bearing path and a live-view refactor that
    quietly changed what a dump contains would be the worst outcome here."""
    ring, fake = build(megabytes=0.5, chunks=4)
    haken, play = ring.port(HAKEN), ring.port(PLAY)
    for index in range(50):
        fake.advance(0.002)
        haken.inbound([0xAF, index, 0])
        play.outbound(b"\xb0\x00\x1e")

    assert [(e.seq, e.data) for e in ring.events()] \
        == [(e.seq, e.data) for e in ring.since(0, scan=10_000)]


@pytest.mark.parametrize("raw, said", [
    (b"\xbf\x6f\x01", "ch16 cc 111 = 1"),
    (b"\xb0\x00\x1e", "ch1 cc 0 = 30"),
    (b"\xaf\x0c\x22", "ch16 sData 12 34"),
    (b"\xa1\x3c\x40", "ch2 poly 60 = 64"),
    (b"\x92\x3c\x64", "ch3 note on 60 v100"),
    (b"\x92\x3c\x00", "ch3 note off 60 v0"),
    (b"\x82\x3c\x28", "ch3 note off 60 v40"),
    (b"\xd6\x7f", "ch7 pressure 127"),
    (b"\xe6\x00\x40", "ch7 bend +0"),
    (b"\xc0\x07", "ch1 program 7"),
    (b"\xf0\x00\x00\x37\xf7", "sysex, 5 bytes"),
])
def test_a_record_says_what_it_is_without_touching_the_rest(raw, said):
    """`B0 72 01` helps nobody, and decoding a whole chunk to show twenty rows
    is the wasteful version. `Event.text` is a property, so it costs nothing
    until something asks."""
    assert ring_module.describe(raw) == said


def test_the_readout_NAMES_sData_because_only_the_channel_separates_them():
    """Poly key pressure on channel 16 is the Haken bulk carrier — a
    configuration dump is ~600 of them — and on any other channel the identical
    status byte is a finger. A readout that aggregated over that would not be a
    readout of this instrument's traffic; it is the same fault
    `probe_standard_midi.py listen` had when it masked the channel off."""
    assert "sData" in ring_module.describe(b"\xaf\x00\x01")
    assert "sData" not in ring_module.describe(b"\xa1\x3c\x40")


def test_an_event_says_which_way_it_went_in_one_glyph():
    ring, fake = build(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    port.inbound(b"\xbf\x6f\x01")
    fake.advance(0.001)
    port.outbound(b"\xb0\x00\x1e")
    assert [event.arrow for event in ring.events()] == ["<-", "->"]
    assert [event.text for event in ring.events()] == ["ch16 cc 111 = 1",
                                                       "ch1 cc 0 = 30"]


def test_the_checkpoint_index_is_a_PERCENT_of_the_budget_and_not_a_multiple():
    """It is memory ON TOP of the 16 MB, so the figure has to be small and has
    to be stated. Three uint32 per 256 records."""
    ring, fake = build(megabytes=1, chunks=4)
    port = ring.port(HAKEN)
    filled(ring, port, 40_000, fake=fake)

    index_bytes = sum(len(marks) for marks in ring._index) * 4
    assert index_bytes < ring.capacity * 0.02, (
        f"{index_bytes} bytes of index against a {ring.capacity} byte buffer")


# ── The join ─────────────────────────────────────────────────────────────────
#
# A WHOLE CHAIN CAN BE CORRECT WITH ITS TOP END UNATTACHED, and this project has
# shipped exactly that: `staleValues` was plumbed the entire way down to three
# renderers and never bound at the top, so every control drew `false`
# unconditionally while the property, the plumbing and the drawing were all
# right. A ring with a perfect encoder that nothing feeds is the same object.

class FakeIn:
    """rtmidi's input handle: `get_message()` until it returns None."""

    def __init__(self, messages):
        self._queue = list(messages)

    def get_message(self):
        return (self._queue.pop(0), 0.0) if self._queue else None


class FakeOut:
    def __init__(self):
        self.sent = []

    def send_message(self, raw):
        self.sent.append(list(raw))


def _transport(**kwargs):
    from osmose.wire.backend_usb import UsbTransport
    from osmose.wire.ports import OSMOSE_HAKEN

    return UsbTransport(OSMOSE_HAKEN, **kwargs)


def test_the_transport_really_records_what_arrives_and_what_leaves():
    ring, _ = build(megabytes=0.1, chunks=4)
    transport = _transport(ring=ring)
    transport._in = FakeIn([[0xBF, 0x6F, 0x01], [0xAF, 0x00, 0x01]])
    transport._out = FakeOut()

    transport.poll()
    transport.send(mido.Message("control_change", channel=0, control=0, value=30))

    events = list(ring.events())
    assert [event.outbound for event in events] == [False, False, True]
    assert [list(event.data) for event in events] == [
        [0xBF, 0x6F, 0x01], [0xAF, 0x00, 0x01], [0xB0, 0x00, 0x1E]]


def test_a_DISCARDING_port_still_reaches_the_ring():
    """THE POINT OF PUTTING IT AT THIS LEVEL. The keys transport is opened
    `discard=True` — drained without parsing, because for years the only
    question asked of it was "did anything arrive" — and it carries the only
    real velocity this instrument produces. What the ring holds must not depend
    on what anything upstream happens to decode this week."""
    ring, _ = build(megabytes=0.1, chunks=4)
    transport = _transport(listen_only=True, discard=True, ring=ring)
    transport._in = FakeIn([[0x92, 60, 100], [0x82, 60, 40]])

    assert transport.poll() == [], "discard should parse nothing"
    assert [list(event.data) for event in ring.events()] == [
        [0x92, 60, 100], [0x82, 60, 40]]


def test_a_send_that_THREW_is_not_recorded():
    """The outbound half is the evidence for the documented crash, so it has
    to mean "this left" rather than "this was attempted"."""
    class Broken:
        def send_message(self, raw):
            raise OSError("the cable went")

    ring, _ = build(megabytes=0.1, chunks=4)
    transport = _transport(ring=ring)
    transport._out = Broken()
    transport.send(mido.Message("control_change", channel=0, control=0, value=30))

    assert list(ring.events()) == []
    assert ring.messages == 0


def test_the_serial_backend_records_what_its_PARSER_reconstructed():
    """A serial line delivers ARBITRARY CHUNKS — a read can end in the middle
    of a message and the next one carries the rest — so the bytes that arrive
    are not message-aligned and one read is not necessarily a whole anything.
    `message.bytes()` is the parser's reassembly and it is what goes in, which
    is the one place the ring stores something other than the wire bytes."""
    from osmose.wire.backend_serial import SerialTransport

    class FakePort:
        def __init__(self, data):
            self.data = data
            self.written = bytearray()

        @property
        def in_waiting(self):
            return len(self.data)

        def read(self, count):
            taken, self.data = self.data[:count], self.data[count:]
            return taken

        def write(self, raw):
            self.written += raw

    ring, _ = build(megabytes=0.1, chunks=4)
    transport = SerialTransport("/dev/null", ring=ring)
    # A message split across two reads: nothing comes out of the first.
    transport._port = FakePort(bytes([0x90, 60]))
    assert transport.poll() == []
    transport._port.data = bytes([100, 0x90, 62, 100])
    assert len(transport.poll()) == 2
    transport.send(mido.Message("control_change", channel=0, control=0, value=30))

    assert [list(event.data) for event in ring.events()] == [
        [0x90, 60, 100], [0x90, 62, 100], [0xB0, 0x00, 0x1E]]


def test_build_router_hands_the_SAME_ring_to_every_transport():
    """One ring across both ports, because the whole value is the
    interleaving: three separate recordings could not say what we were sending
    on the Haken port while the keybed was talking on the other."""
    from osmose.core.driver import build_ring, build_router

    ring = build_ring(1)
    router = build_router("/dev/null", ring=ring)
    for transport in router.transports.values():
        assert transport._ring is not None
        assert transport._ring._ring is ring
    assert len(ring.ports) == len(router.transports)


def test_no_budget_means_no_ring_at_all_rather_than_an_empty_one():
    from osmose.core.driver import build_ring

    assert build_ring(0) is None
    assert build_ring(1) is not None


# ── The whole way round ──────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def script():
    """`scripts/ring.py`, imported by path."""
    import importlib.util

    path = (pathlib.Path(__file__).resolve().parents[1] / "scripts"
            / "ring.py")
    spec = importlib.util.spec_from_file_location("ring_script", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_a_CRASH_CAN_BECOME_A_REGRESSION_TEST(script, tmp_path):
    """THE CLAIM THE WHOLE OUTPUT DESIGN RESTS ON, end to end and with nothing
    stubbed: a real capture goes into the ring, the ring writes a `.mid`, the
    script reads it back, converts one port to the capture shape, and
    `osmose.wire.dump.decode` gets the same preset out of it as the file this
    started from.

    Every link in that is a place a shape mismatch could hide, and each one is
    silent on its own — `decode()` returns an EMPTY `Dump` for a file it does
    not understand, with no exception and nothing anywhere saying so, which is
    a trap this repository already has one level up.
    """
    from osmose.wire.dump import decode

    source = corpus.load("recall-double-burst")
    ring, fake = build(megabytes=0.5, chunks=4)
    haken, play = ring.port(HAKEN), ring.port(PLAY)
    previous = 0.0
    for at, raw in source["messages"]:
        fake.advance(at - previous)
        previous = at
        haken.inbound(raw)
    fake.advance(0.4)
    haken.outbound(b"\xb0\x00\x1e")
    play.inbound(b"\x92\x3c\x64")           # the other port, so the JSON refuses

    written = ring.dump(tmp_path, reason="a test")
    rows = script.events_of(mido.MidiFile(written))
    assert len(rows) == len(source["messages"]) + 2

    with pytest.raises(ValueError, match="ONE port"):
        corpus_json(rows, ports=(HAKEN, PLAY))

    replayed = json.loads(corpus_json(rows, ports=(HAKEN, PLAY), port=HAKEN))
    dump = decode([mido.Message.from_bytes(bytes(raw))
                   for _at, raw in replayed["messages"]])
    original = decode([mido.Message.from_bytes(bytes(raw))
                       for _at, raw in source["messages"]])

    assert dump.preset_name == original.preset_name == synthetic.preset("gamma")["name"]
    assert sorted(dump.streams_seen) == sorted(original.streams_seen)
    assert dump.cells == original.cells
    assert dump.identity == original.identity == "firmware 10.52, Osmose"
    assert len(replayed["sent"]) == 1, "the outbound half did not survive"


def test_A_SYSEX_SURVIVES_THE_WHOLE_WAY_ROUND_AND_A_CLOCK_IS_COUNTED(
        script, tmp_path):
    """The same claim as the test above, asked about the traffic the ports
    only began delivering on 2026-08-03.

    A SYSEX ON A WIRE IS NOT A SYSEX IN A FILE. On the wire it is `F0 … F7`;
    in an SMF track it is `F0 <vlq length> <rest>`, and writing the wire form
    produces a file in which mido reads the first DATA byte as a length and
    takes the rest of the track with it — every message after it decodes into
    something plausible and wrong, with nothing saying so. `_track_event` has
    always re-framed it, for the GPIO DIN port's sake; until the USB ports
    stopped ignoring sysex the branch could never fire in practice, so this
    is the first time the round trip has been driven with one in it.

    A CLOCK CANNOT GO IN AT ALL and must therefore be COUNTED. `0xFF` in a
    track is the start of a meta event and a running-status fragment cannot be
    written without knowing what preceded it, so realtime is refused — and the
    conductor track states how many, because a number that is normally zero is
    the only way anybody finds out it stopped being zero. A dump that silently
    dropped them would read as an instrument that sent none, which is the
    exact confusion this whole change exists to remove.
    """
    from osmose.wire.dump import decode

    source = corpus.load("recall-double-burst")
    wire_sysex = b"\xf0\x00\x00\x37\x06\x02\x0a\x34\xf7"

    ring, fake = build(megabytes=0.5, chunks=4)
    haken = ring.port(HAKEN)
    haken.inbound(wire_sysex)
    previous = 0.0
    for at, raw in source["messages"]:
        fake.advance(at - previous)
        previous = at
        haken.inbound(raw)
    for _ in range(7):                      # a clock train through the middle
        haken.inbound(b"\xf8")
    haken.inbound(b"\xfe")                  # ...and one active sense

    written = ring.dump(tmp_path, reason="a sysex test")
    rows = script.events_of(mido.MidiFile(written))

    # THE SYSEX CAME BACK AS THE BYTES THAT CROSSED THE WIRE. Not the file's
    # own framing, and not truncated — which is what the mis-framing failure
    # would look like from here.
    sysexes = [bytes(row.data) for row in rows if row.data[:1] == b"\xf0"]
    assert sysexes == [wire_sysex]

    # ...and the eight realtime bytes are ABSENT from the file and REPORTED
    # in it. `+ 1` is the sysex; the clocks and the sense are the difference.
    assert len(rows) == len(source["messages"]) + 1
    assert not [row for row in rows if row.data[0] >= 0xF8]
    assert "8 not representable in a track" in "\n".join(
        script.provenance(mido.MidiFile(written)))

    # THE DECODE IS UNMOVED BY EITHER. A sysex is not a configuration message
    # and `decode` branches on type before it reads a field, so the preset
    # that comes back is the preset that went in.
    replayed = json.loads(corpus_json(rows, ports=(HAKEN,), port=HAKEN))
    dump = decode([mido.Message.from_bytes(bytes(raw))
                   for _at, raw in replayed["messages"]])
    assert dump.preset_name == synthetic.preset("gamma")["name"]
    assert dump.identity == "firmware 10.52, Osmose"
    assert dump.cells == decode([mido.Message.from_bytes(bytes(raw))
                                 for _at, raw in source["messages"]]).cells


def test_the_script_can_turn_a_LOG_STAMP_into_an_offset(script, tmp_path):
    """The command to reach for after a crash. The last thing in a dump is
    rarely the interesting thing; the interesting thing is what surrounded a
    moment named in `~/.xsession-errors`, which carries TIME OF DAY ONLY — the
    date is in the startup banner — so the dump's own chunk anchor is what
    supplies the day."""
    ring, fake = build(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    for index in range(50):
        fake.advance(0.100)
        port.inbound([0xAF, index, 0])

    written = ring.dump(tmp_path, reason="a test")
    midi = mido.MidiFile(written)
    origin = script._origin(midi)
    assert origin == pytest.approx(1_785_000_000.0, abs=0.01), \
        "the absolute anchor did not survive into the file"

    stamp = ring_module._local(origin + 2.5).strftime("%H:%M:%S.%f")[:-3]
    assert script._wall_from(stamp, origin) == pytest.approx(origin + 2.5,
                                                             abs=0.01)


def test_the_stamp_lines_up_with_a_log_line_by_eye():
    """`12:04:31.882` — the shape `~/.xsession-errors` prints, which is the
    whole reason the wall clock is kept beside the monotonic one."""
    event = Event(offset=0.0, wall=1_785_000_000.123, outbound=False,
                  port=HAKEN, data=b"\xbf\x6f\x01")
    assert len(event.stamp) == len("12:04:31.882")
    assert event.stamp.endswith(".123")
