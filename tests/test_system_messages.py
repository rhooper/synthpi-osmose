################################################################################
# test_system_messages.py — the ports ignore nothing, and every consumer says
# what it accepts.
#
# ─── WHAT CHANGED, AND WHY THIS FILE EXISTS ──────────────────────────────────
#
# `backend_usb.open` handed rtmidi `ignore_types(sysex=True, timing=True,
# active_sense=True)` for the whole life of this project. So THIS PROJECT HAD
# NEVER SEEN A SYSEX FROM THIS INSTRUMENT and could not claim it sends none —
# the identical shape as the realtime finding already written down, where *the
# absence of a clock from the corpus was a property of the recorder and not of
# the instrument*. The owner's instruction was "don't ignore sysex! ... keep
# all sysexes and time clock messages".
#
# Removing a filter at the port means every decoder above it is suddenly
# handed message types nothing has ever handed it. The architecture that makes
# that safe is one sentence — THE RECORDER RECORDS EVERYTHING; EACH DECODER
# DECIDES WHAT IT CARES ABOUT — and this file is what turns the sentence into
# something that fails.
#
# ─── DRIVEN THROUGH THE REAL THING, NOT AROUND IT ────────────────────────────
#
# The end-to-end tests push a REAL corpus burst through a REAL `UsbTransport`
# (its rtmidi handle faked, nothing else), into a REAL `Ring`, out of
# `poll()` as mido messages, and into the three consumers — with a sysex, a
# clock and an active sense interleaved through it. That is the test that
# matters: a synthetic message fed straight to a decoder proves the decoder
# and says nothing about the join.
#
# ─── THE ONE THAT WOULD HAVE WEDGED THE APPLICATION ──────────────────────────
#
# `Collector.QUIET_S` is 0.5 s. Active sensing is ~0.3 s apart. Had `feed`
# kept updating `_last_heard` from system traffic, `quiet_for` would never
# have crossed the threshold, no collection would ever have closed, no dump
# would ever have been delivered, every later `request_dump` would have been
# refused and the scanner — which waits on `quiet_for` — would have stopped.
# A clock at 24 PPQN is 48 a second and worse.
# `test_ACTIVE_SENSING_DOES_NOT_HOLD_A_COLLECTION_OPEN` is that regression.
#
# ─── WHICH OF THESE HAVE BEEN WATCHED FAIL, AND WHICH ARE PINS ───────────────
#
# Measured by reverting each change and re-running, 2026-08-03. SEVEN fail on
# the old code and are regressions in the ordinary sense:
#
#     THE_PORT_IGNORES_NOTHING                          the flag itself
#     a_collection_of_a_REAL_dump_is_unchanged_…        Collector's rule
#     ACTIVE_SENSING_DOES_NOT_HOLD_A_COLLECTION_OPEN    ...and the wedge
#     a_sysex_ALONE_never_opens_a_collection
#     a_CHANNEL_FILTER_never_matches_a_system_message   the ring's filter
#     END_TO_END_a_real_dump_with_a_sysex_in_it_…       the join
#     the_ring_NAMES_what_it_records                    `describe`
#
# THE REST CANNOT FAIL AGAINST THE PREVIOUS CODE, and saying so is the point.
# `is_performance` already answered False for every system status by
# arithmetic (`0xF8 & 0xF0` is 0xF0, which is neither in the set nor 0xA0);
# `Keyboard.feed` already fell through its eight `kind ==` branches to
# `return False`; the router's two predicates already tested the type or used
# `getattr`. Every one of those was CORRECT BY ACCIDENT OF WHAT THE PORT
# HAPPENED TO DELIVER — the behaviour was right and nothing exercised it,
# because no system message could reach any of them. These tests do not
# report a bug that was fixed. They make an unreachable branch reachable and
# pin the answer, so a later rewrite of the arithmetic cannot lose it in
# silence, which is exactly what the change to the port was for.
################################################################################

import mido
import pytest
from mido.messages import specs

from osmose.core.keyboard import Keyboard
from osmose.wire import router as router_module
from osmose.wire.backend_usb import is_performance
from osmose.wire.collector import QUIET_S, Collector
from osmose.wire.dump import decode
from osmose.wire.ring import Ring, describe, midi_bytes
from osmose.wire.transport import (
    CHANNEL_TYPES,
    SYSTEM_TYPES,
    is_channel_message,
)

from . import corpus

HAKEN = "Osmose Haken"

#: One of every system message MIDI has, as bytes on a wire. `0xF4`, `0xF5`,
#: `0xF9` and `0xFD` are undefined and mido will not build them, so what is
#: here is what could actually arrive AND be parsed.
SYSTEM_ON_THE_WIRE: list[tuple[str, list[int]]] = [
    ("sysex", [0xF0, 0x00, 0x00, 0x37, 0x06, 0x01, 0xF7]),
    ("quarter_frame", [0xF1, 0x01]),
    ("songpos", [0xF2, 0x01, 0x02]),
    ("song_select", [0xF3, 0x05]),
    ("tune_request", [0xF6]),
    ("clock", [0xF8]),
    ("start", [0xFA]),
    ("continue", [0xFB]),
    ("stop", [0xFC]),
    ("active_sensing", [0xFE]),
    ("reset", [0xFF]),
]


def system_messages() -> list[mido.Message]:
    return [mido.Message.from_bytes(bytes(raw)) for _name, raw in
            SYSTEM_ON_THE_WIRE]


# ══ What the corpus can and cannot answer ═════════════════════════════════════

def test_THE_COMMITTED_CORPUS_IS_EVIDENCE_ABOUT_SYSEX_AND_NOT_ABOUT_REALTIME():
    """A measurement that was sitting on disk, and an asymmetry nobody had
    noticed in the flag every capture shares.

    `capture_corpus.py` opens its port
    `ignore_types(sysex=False, timing=True, active_sense=True)`, and its own
    comment says why: *"One step MORE inclusive than the app's transport,
    which also ignores sysex. There is no SysEx in this protocol — the header
    says so — so if one ever arrives it is news."* Every file under
    `fixtures/corpus/` and `fixtures/keyboard/` was taken through it.

    SO THE TWO HALVES OF THAT FLAG GIVE OPPOSITE ANSWERS, and this repository
    had been treating the corpus as silent about both:

      * SYSEX WAS NOT IGNORED. These captures were listening, across a recall,
        a front-panel change, a poll/recall collision, a scan segment and four
        performances on both ports in both global modes. **Not one `0xF0` in
        any of them** is a real negative about the instrument, made off disk,
        with no hardware and no probe run.
      * TIMING AND ACTIVE SENSING WERE IGNORED. Their absence here is a
        property of the RECORDER and says nothing whatever — which is the
        trap this project already has written down, and it turns out to be
        HALF right about the flag it names.

    It does not close the sysex question. Nobody has crashed the instrument
    with a listening port open, no capture covers a boot, and the app's own
    ring was blind until 2026-08-03 — the honest form is *"no sysex in 45,029
    messages of recorded traffic across eight captures"*, which is a great
    deal more than this repository has ever been able to say.
    """
    counted = 0
    system: dict[int, int] = {}
    for name in corpus.scenarios() + corpus.performances():
        # `messages` ONLY. `sent` is what WE transmitted and this app has
        # never sent a sysex, so counting it would inflate the denominator
        # with traffic that could not have been evidence either way.
        for row in corpus.load(name)["messages"]:
            raw = row[1]
            if not raw:
                continue
            counted += 1
            if raw[0] >= 0xF0:
                system[raw[0]] = system.get(raw[0], 0) + 1

    assert not system, f"a system message IS in the corpus: {system}"
    # THE FLOOR IS THE ASSERTION. "No 0xF0 anywhere" is of the form *X is not
    # in the output* and dies quietly the day the corpus stops being read —
    # which has happened here before, when four captures sat committed and
    # verified and no test opened them.
    # ~44,500 as of the 2026-09-28 regeneration (the corpus is composed to
    # the real captures' shape and comes out a few hundred messages shorter).
    assert counted > 40_000, counted
    assert len(corpus.scenarios()) >= 4 and len(corpus.performances()) >= 4


# ══ The vocabulary ════════════════════════════════════════════════════════════

def test_the_two_sets_are_exactly_midos_own_table():
    """The accept set is written out by hand, so something has to say it is
    the right hand-written set.

    A mido that grew a message type would otherwise land it in neither —
    `is_channel_message` fails CLOSED, so the new type would be refused
    everywhere and nothing would say why. This is the pin that turns that into
    a failing test in the release that introduces it.
    """
    every = {spec["type"] for spec in specs.SPECS}
    channel = {spec["type"] for spec in specs.SPECS
               if spec["status_byte"] < 0xF0}

    assert CHANNEL_TYPES == channel
    assert SYSTEM_TYPES == every - channel
    assert not CHANNEL_TYPES & SYSTEM_TYPES
    assert CHANNEL_TYPES | SYSTEM_TYPES == every
    # Non-vacuity: the sets are the interesting size rather than empty.
    assert len(CHANNEL_TYPES) == 7
    assert len(SYSTEM_TYPES) >= 10


@pytest.mark.parametrize("name, raw", SYSTEM_ON_THE_WIRE)
def test_every_system_message_is_refused_by_the_predicate(name, raw):
    message = mido.Message.from_bytes(bytes(raw))
    assert message.type == name
    assert not is_channel_message(message)
    # And the reason it matters: none of them HAS a channel, so anything that
    # asked would raise rather than get a wrong answer.
    assert not hasattr(message, "channel")


def test_a_channel_message_is_accepted():
    for message in (mido.Message("note_on", channel=1, note=60, velocity=90),
                    mido.Message("control_change", channel=15, control=56,
                                 value=20),
                    mido.Message("polytouch", channel=15, note=0, value=1)):
        assert is_channel_message(message)


# ══ The flag itself ═══════════════════════════════════════════════════════════

class FakeMidiIn:
    def __init__(self, names):
        self._names = names
        self.ignored = None
        self.opened = None

    def get_ports(self):
        return list(self._names)

    def open_port(self, index, name=None):
        self.opened = index

    def ignore_types(self, sysex=True, timing=True, active_sense=True):
        self.ignored = {"sysex": sysex, "timing": timing,
                        "active_sense": active_sense}

    def get_message(self):
        return None

    def close_port(self):
        pass

    def delete(self):
        pass


class FakeMidiOut(FakeMidiIn):
    def send_message(self, raw):
        pass


def test_THE_PORT_IGNORES_NOTHING(monkeypatch):
    """The whole change, asserted where it happens rather than by grepping.

    It is one keyword argument, which is exactly what makes it worth a test:
    a default of True is what `ignore_types` means when it is called with no
    arguments at all, so a future edit that dropped the call would restore the
    old blindness silently.
    """
    from osmose.wire import backend_usb
    from osmose.wire.ports import OSMOSE_HAKEN

    names = ["Osmose Osmose Haken 28:1"]
    handles = []

    class FakeRtMidi:
        @staticmethod
        def MidiOut():                      # rtmidi's own capitalisation
            handle = FakeMidiOut(names)
            handles.append(handle)
            return handle

        @staticmethod
        def MidiIn():                       # rtmidi's own capitalisation
            handle = FakeMidiIn(names)
            handles.append(handle)
            return handle

    monkeypatch.setattr(backend_usb, "available", lambda: True)
    monkeypatch.setattr(backend_usb, "_rtmidi", lambda: FakeRtMidi)

    transport = backend_usb.UsbTransport(OSMOSE_HAKEN)
    assert transport.open(), transport.last_error

    settings = [h.ignored for h in handles if h.ignored is not None]
    assert settings == [{"sysex": False, "timing": False,
                         "active_sense": False}]


@pytest.mark.parametrize("status", [0xF0, 0xF1, 0xF2, 0xF6, 0xF8, 0xFA,
                                    0xFC, 0xFE, 0xFF])
def test_a_system_status_is_never_a_PERFORMANCE(status):
    """The idle timer's rule. `status & 0x0F` on a clock is 8 and on an active
    sense is 14 — neither is a channel, and `is_performance` used to reach the
    right answer by arithmetic that never said so. A wrong answer here means a
    panel that never dims, which nobody traces back to a MIDI decoder."""
    assert not is_performance(status)


def test_the_performance_rule_still_separates_sData_from_a_finger():
    """The non-vacuity floor for the test above: refusing EVERYTHING would
    satisfy it, and the distinction this predicate exists for is between two
    messages that share a status nibble."""
    assert not is_performance(0xAF)         # sData — the bulk carrier
    assert is_performance(0xA1)             # the same status, a finger
    assert is_performance(0x91)             # note on
    assert not is_performance(0xBF)         # the heartbeat


# ══ The collector ═════════════════════════════════════════════════════════════

def _burst():
    """The biggest real burst in the corpus — a whole configuration."""
    found = max(corpus.substantial("recall-double-burst"),
                key=lambda burst: len(burst.messages))
    assert len(found.messages) > 500
    return found


def test_a_collection_of_a_REAL_dump_is_unchanged_by_system_traffic():
    """Interleaved through a real configuration, byte for byte identical.

    Both halves matter. The DECODE has to be the same object it would have
    been — same name, same streams, same patch points — and `Dump.raw` has to
    be the same BYTES, because a capture written out of a collection is
    supposed to be a recording of a dump and a clock train through it is a
    recording of something else.
    """
    burst = _burst()
    strays = system_messages()

    clean = Collector()
    clean.request_dump(0.0)
    for index, message in enumerate(burst.messages):
        clean.feed(message, index * 0.001)
    clean.feed(mido.Message("program_change", channel=15, program=0), 9.0)
    pure, _ = clean.tick(9.0)

    dirty = Collector()
    dirty.request_dump(0.0)
    for index, message in enumerate(burst.messages):
        dirty.feed(message, index * 0.001)
        dirty.feed(strays[index % len(strays)], index * 0.001)
    dirty.feed(mido.Message("program_change", channel=15, program=0), 9.0)
    mixed, _ = dirty.tick(9.0)

    assert mixed.raw == pure.raw
    assert mixed.message_count == pure.message_count
    assert mixed.preset_name == pure.preset_name != ""
    assert mixed.streams_seen == pure.streams_seen
    assert mixed.cells == pure.cells and len(pure.cells) > 20


def test_ACTIVE_SENSING_DOES_NOT_HOLD_A_COLLECTION_OPEN():
    """THE WEDGE. Active sensing is ~0.3 s apart and `QUIET_S` is 0.5, so a
    collector that took system traffic as the instrument still talking would
    never close a collection at all — no dump delivered, every later
    `request_dump` refused, the scanner stopped. It fails as a silence rather
    than as an exception, which is why it is pinned rather than reasoned
    about."""
    assert QUIET_S == 0.5, "the arithmetic below is about this number"

    collector = Collector()
    collector.request_dump(0.0)
    collector.feed(mido.Message("control_change", channel=15, control=56,
                                value=0), 0.0)

    # ...then nothing but active sensing, at the interval a device that sends
    # it uses, for four seconds.
    sense = mido.Message.from_bytes(b"\xfe")
    at = 0.0
    while at < 4.0:
        at += 0.3
        collector.feed(sense, at)
        collector.tick(at)

    assert collector.quiet_for(4.0) >= 4.0 - 1e-9, (
        "quiet_for must answer about the BURST, not about any byte at all")
    assert not collector.collecting, "the collection should have closed"


def test_a_sysex_ALONE_never_opens_a_collection():
    """Only a channel-16 `ccStream` opens one. A device that volunteered a
    sysex must not be mistaken for one starting a dump — the collection would
    then swallow whatever really did arrive next."""
    collector = Collector()
    for message in system_messages():
        collector.feed(message, 0.0)
    assert not collector.collecting
    assert collector.current_capture_id == 0
    assert collector.quiet_for(1.0) == float("inf")


# ══ The keyboard ══════════════════════════════════════════════════════════════

@pytest.mark.parametrize("name, raw", SYSTEM_ON_THE_WIRE)
def test_no_system_message_is_ever_read_as_a_finger(name, raw):
    keys = Keyboard()
    message = mido.Message.from_bytes(bytes(raw))
    for _ in range(50):
        assert keys.feed(message, 1.0) is False
        assert keys.strike(message, 1.0) is False
    assert keys.voices() == ()
    assert keys.notes_played == 0
    assert keys.last_played_at is None


@pytest.mark.parametrize("scenario", corpus.scenarios())
def test_REAL_protocol_traffic_WITH_system_messages_through_it_plays_nothing(
        scenario):
    """The corpus-wide negative, with the new traffic interleaved.

    `tests/test_keyboard.py` already drives every scenario and requires not
    one voice; this is that assertion asked again about a wire the ports no
    longer filter. It is not a weakening of it — the original stands
    untouched, and this adds messages rather than removing any.
    """
    keys = Keyboard()
    strays = system_messages()
    for index, (at, raw) in enumerate(corpus.load(scenario)["messages"]):
        keys.feed(mido.Message.from_bytes(bytes(raw)), at)
        keys.feed(strays[index % len(strays)], at)

    assert keys.voices() == ()
    assert keys.notes_played == 0


def test_a_PERFORMANCE_still_plays_with_system_traffic_through_it():
    """The non-vacuity floor. Every assertion above is of the form "nothing
    happened", and a `feed` that had been broken into rejecting everything
    would satisfy all of them. So: a real performance, with the same strays
    interleaved, must still produce the same notes."""
    strays = system_messages()
    counts = []
    for kind in (False, True):
        keys = Keyboard()
        for index, (at, raw) in enumerate(
                corpus.load("keyboard-mpe-haken")["messages"]):
            keys.feed(mido.Message.from_bytes(bytes(raw)), at)
            if kind:
                keys.feed(strays[index % len(strays)], at)
        counts.append(keys.notes_played)

    assert counts[0] == counts[1] > 0


# ══ The router ════════════════════════════════════════════════════════════════

@pytest.mark.parametrize("name, raw", SYSTEM_ON_THE_WIRE)
def test_the_routers_two_rules_do_not_raise_on_a_system_message(name, raw):
    """Both are reachable now: `forward()` is the thru path and it applies
    both to whatever it is handed. Neither may ask a message for a field it
    has not got."""
    message = mido.Message.from_bytes(bytes(raw))
    assert router_module.is_forbidden_outbound(message) is False
    assert router_module.is_editor_channel(message) is False


# ══ The ring ══════════════════════════════════════════════════════════════════

@pytest.mark.parametrize("name, raw", SYSTEM_ON_THE_WIRE)
def test_the_ring_records_a_system_message_byte_for_byte(name, raw):
    ring = Ring(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    port.inbound(raw)

    event, = ring.events()
    assert list(event.data) == raw
    assert event.port == HAKEN and not event.outbound


def test_the_ring_NAMES_what_it_records():
    """A live view of a ring full of `0xF8` rows a reader has to look up is
    not a readout. The whole question these are recorded for is *did anything
    of this kind arrive at all*, so the answer has to be legible."""
    assert describe(b"\xf0\x00\x00\x37\x06\x01\xf7") == "sysex, 7 bytes"
    assert describe(b"\xf8") == "clock"
    assert describe(b"\xfe") == "active sensing"
    assert describe(b"\xfa") == "start"
    assert describe(b"\xfc") == "stop"
    assert describe(b"\xff") == "system reset"
    # ...and the protocol distinction it already made is untouched.
    assert describe(b"\xaf\x00\x01") == "ch16 sData 0 1"
    assert describe(b"\xa1\x3c\x40") == "ch2 poly 60 = 64"


def test_a_CHANNEL_FILTER_never_matches_a_system_message():
    """`status & 0x0F` invents a channel for one — 8 for a clock, 14 for an
    active sense — so a filtered view would show a clock as channel 9 and an
    active sense as channel 15, which is the `listen` summary's own recorded
    bug one layer down."""
    ring = Ring(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    port.inbound([0xB8, 0x01, 0x02])        # ch9 CC — a real channel 8
    port.inbound([0xF8])                    # clock — `& 0x0F` is also 8
    port.inbound([0xBF, 0x6F, 0x01])        # ch16 — the heartbeat
    port.inbound([0xFE])                    # active sense — `& 0x0F` is 14

    assert [list(e.data) for e in ring.tail(10, channels={8})] == [
        [0xB8, 0x01, 0x02]]
    assert [list(e.data) for e in ring.tail(10, channels={15})] == [
        [0xBF, 0x6F, 0x01]]
    # Unfiltered, all four are still there — the filter narrows the view and
    # never the recording.
    assert len(ring.tail(10)) == 4


def test_a_SYSEX_survives_the_round_trip_into_a_standard_midi_file():
    """On a wire a sysex is `F0 … F7`; in a file it is `F0 <vlq length>
    <rest>`, and writing the wire form produces a file that parses into
    garbage without complaining. That branch existed for the DIN port and was
    unreachable from USB until the filter came off."""
    ring = Ring(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    payload = [0xF0, 0x00, 0x00, 0x37, 0x06, 0x01, 0x02, 0x03, 0xF7]
    port.inbound(payload)

    data = midi_bytes(ring.events(), stats=ring.stats())
    parsed = mido.MidiFile(file=__import__("io").BytesIO(data))
    found = [m for track in parsed.tracks for m in track if m.type == "sysex"]
    assert len(found) == 1
    assert found[0].bytes() == payload


def test_REALTIME_IS_COUNTED_RATHER_THAN_SILENTLY_DROPPED():
    """A realtime byte has no place in an SMF track — `0xFF` would be read as
    the start of a meta event — so it cannot be written. It is REPORTED in the
    conductor track instead, because a number that is normally zero is the
    only way anybody finds out it stopped being zero."""
    ring = Ring(megabytes=0.1, chunks=4)
    port = ring.port(HAKEN)
    port.inbound([0xBF, 0x6F, 0x01])
    for _ in range(5):
        port.inbound([0xF8])

    text = midi_bytes(ring.events(), stats=ring.stats()).decode(
        "latin-1", errors="replace")
    assert "6 events" in text
    assert "5 not representable in a track" in text


# ══ End to end: a real burst, through a real transport, with strays in it ═════

class FakeIn:
    def __init__(self, messages):
        self._queue = list(messages)

    def get_message(self):
        return (self._queue.pop(0), 0.0) if self._queue else None


def test_END_TO_END_a_real_dump_with_a_sysex_in_it_reaches_everything():
    """The join, which is the part no unit test can speak for.

    A real configuration burst with a sysex, a clock and an active sense
    interleaved goes through a real `UsbTransport` — only its rtmidi handle
    faked — into a real `Ring` and out of `poll()`. Then:

      * the RING has every byte, including all three strays;
      * `poll()` PARSES them rather than dropping them, so the transport is
        not quietly filtering where the port stopped;
      * the COLLECTOR builds the same `Dump` it would have built without
        them, with the same raw bytes;
      * the KEYBOARD reports no voice out of any of it.
    """
    from osmose.wire.backend_usb import UsbTransport
    from osmose.wire.ports import OSMOSE_HAKEN

    burst = _burst()
    strays = system_messages()
    wire: list[list[int]] = []
    for index, message in enumerate(burst.messages):
        wire.append(list(message.bytes()))
        if index % 97 == 0:
            wire.append(list(strays[index % len(strays)].bytes()))

    ring = Ring(megabytes=1.0, chunks=4)
    transport = UsbTransport(OSMOSE_HAKEN, ring=ring)
    transport._in = FakeIn(wire)
    received = transport.poll()

    assert [list(e.data) for e in ring.events()] == wire
    assert len(received) == len(wire), "poll() must parse what it recorded"
    assert {m.type for m in received} >= {"sysex", "clock", "active_sensing"}

    def collect(messages):
        collector = Collector()
        collector.request_dump(0.0)
        for index, message in enumerate(messages):
            collector.feed(message, index * 0.001)
        collector.feed(mido.Message("program_change", channel=15, program=0),
                       9.0)
        return collector.tick(9.0)[0]

    # THE COMPARISON IS AGAINST A CLEAN COLLECTION AND NOT AGAINST THE BURST,
    # because a real configuration is terminated by a channel-16 program
    # change of its own and a collection closes ON it — so the burst is
    # longer than the collection it produces, and comparing to the whole
    # thing would fail for a reason that has nothing to do with this test.
    reading = collect(received)
    expected = collect(burst.messages)
    assert reading.raw == expected.raw
    assert reading.preset_name == expected.preset_name != ""
    assert reading.cells == expected.cells and len(expected.cells) > 20
    assert decode(burst.messages).preset_name == expected.preset_name

    keys = Keyboard()
    for index, message in enumerate(received):
        keys.feed(message, index * 0.001)
    assert keys.voices() == ()
    assert keys.notes_played == 0


def test_a_port_that_WANTS_note_ons_still_records_and_counts_the_rest():
    """The play port, 2026-12-03: one reader, one type, and over half of every
    message parsed while a chord was held was pressure nobody read. Skipping
    the parse must not skip the recording, nor the idle policy's count."""
    from osmose.wire.backend_usb import UsbTransport
    from osmose.wire.ports import OSMOSE_KEYS

    wire = [[0x92, 60, 80], [0xD2, 40], [0xE2, 0, 64], [0xF8], [0x82, 60, 0]]
    ring = Ring(megabytes=1.0, chunks=4)
    transport = UsbTransport(OSMOSE_KEYS, listen_only=True, ring=ring,
                             wants=0x90)
    transport._in = FakeIn(wire)

    assert [m.type for m in transport.poll()] == ["note_on"]
    assert transport.received == len(wire)
    assert transport.performance == 4
    assert [list(e.data) for e in ring.events()] == wire
