################################################################################
# test_collector.py — gathering a burst, and knowing WHICH burst it was.
#
# Two things are being pinned here and they are not the same size.
#
# The first is parity: the collector is the receive half of v1's device driver
# and it must gather exactly what v1 gathered, out of the same capture, message
# for message. That is asserted against v1's own code at the bottom of this
# file — the only place in the v2 suite that imports osmose_ui, and it is worth
# the import, because a decoder tested against my idea of v1's rules would
# prove nothing about v1.
#
# The second is new, and it is the point of the milestone: every collection has
# an id, and a caller that recorded `current_capture_id` before it asked the
# instrument a question can tell that question's answer from a dump that was
# already on the wire — by comparing two integers. Those comparisons are tested
# directly rather than through a conversation that does not exist yet, because
# they are the load-bearing arithmetic of everything above this file.
#
# The clock is a float that this file advances by hand. Nothing here sleeps and
# nothing reads a real clock, which is the whole reason the collector takes
# `now` as an argument.
################################################################################

import dataclasses
import json
from pathlib import Path

import mido

from osmose.wire.collector import QUIET_S, CaptureInfo, Collector
from osmose.wire.haken import CC, CH_CONFIG, Stream
from tests import synthetic

FIXTURE = Path(__file__).parent / "fixtures" / "config-dump-alpha.json"


# ── The shapes of the messages that matter ────────────────────────────────────

def cc(control, value, channel=CH_CONFIG):
    return mido.Message("control_change", channel=channel, control=control, value=value)


def opener(value=int(Stream.MAT_POKE)):
    """The ccStream that opens a dump — and the only thing that ever does."""
    return cc(CC.STREAM, value)


def sdata(a, b):
    return mido.Message("polytouch", channel=CH_CONFIG, note=a, value=b)


def terminator():
    """The channel-16 program change the device ends a dump with."""
    return mido.Message("program_change", channel=CH_CONFIG, program=0)


def burst(size=3):
    """A whole volunteered dump: opener, some payload, terminator."""
    return [opener()] + [sdata(i, i) for i in range(size)] + [terminator()]


def feed_all(collector, messages, now):
    for message in messages:
        collector.feed(message, now)


# ── Identity ──────────────────────────────────────────────────────────────────

def test_a_capture_id_increments_every_time_a_collection_opens():
    collector = Collector()
    assert collector.current_capture_id == 0, "nothing has been collected yet"

    feed_all(collector, burst(), 1.0)
    assert collector.current_capture_id == 1
    feed_all(collector, burst(), 2.0)
    assert collector.current_capture_id == 2
    assert collector.request_dump(3.0) == 3


def test_the_capture_id_does_not_move_while_a_collection_is_open():
    """A question asked in the middle of a burst must get the SAME horizon as
    one asked at its start, or the burst would stop being a leftover halfway
    through itself."""
    collector = Collector()
    collector.feed(opener(), 1.0)
    seen = [collector.current_capture_id]
    for _ in range(5):
        collector.feed(sdata(1, 2), 1.0)
        seen.append(collector.current_capture_id)
    assert seen == [1] * 6


def test_the_capture_id_survives_the_collection_that_carried_it():
    """It is a high-water mark, not a state. A question asked while nothing is
    arriving records the id of the LAST capture, and the burst that answers it
    opens the next one — strictly higher, which is what makes the comparison
    work in the quiet case as well as the busy one."""
    collector = Collector()
    feed_all(collector, burst(), 1.0)
    collector.tick(1.0)
    assert collector.collecting is False
    assert collector.current_capture_id == 1


def test_a_requested_capture_is_solicited_and_a_volunteered_one_is_not():
    collector = Collector()
    collector.request_dump(1.0)
    feed_all(collector, burst(), 1.1)
    _, asked_for = collector.tick(1.2)

    feed_all(collector, burst(), 2.0)
    _, volunteered = collector.tick(2.1)

    assert asked_for.solicited is True
    assert volunteered.solicited is False
    assert (asked_for.id, volunteered.id) == (1, 2)
    assert asked_for.opened_at == 1.0, "opened when it was asked for"


def test_request_dump_is_refused_while_a_collection_is_open():
    """v1's `request_state` returns False and sends nothing in this case; the
    refusal is the same one, and the caller must not transmit on a None.

    It is narrow on purpose: v1 also refuses while recalling and while
    disconnected, and both of those live above the wire layer now.
    """
    collector = Collector()
    collector.feed(opener(), 1.0)

    assert collector.request_dump(1.1) is None
    assert collector.current_capture_id == 1, "a refusal opens nothing"


# ── The horizon ───────────────────────────────────────────────────────────────
# `capture.id <= horizon` is the whole provenance rule. Everything in this
# section is that one comparison, tested against the situations it exists for.

def test_a_capture_already_open_when_the_question_was_asked_is_a_leftover():
    """The idle poll asks for a dump every ten seconds and a dump takes ~1.4s,
    so a recall regularly lands inside one already on the wire. That dump
    describes the preset you just LEFT."""
    collector = Collector()
    collector.feed(opener(), 1.0)            # a poll's dump, already arriving

    horizon = collector.current_capture_id   # ...and now we recall a preset
    collector.feed(terminator(), 1.2)
    dump, capture = collector.tick(1.3)

    assert dump is not None
    assert capture.id <= horizon, "the dump that was already arriving is a leftover"


def test_a_capture_opened_after_the_question_is_the_answer():
    collector = Collector()
    feed_all(collector, burst(), 1.0)
    collector.tick(1.1)

    horizon = collector.current_capture_id   # the recall goes out here
    feed_all(collector, burst(), 2.0)        # the device announces the load
    _, capture = collector.tick(2.1)

    assert capture.id > horizon, "the burst that came after the question answers it"


def test_a_solicited_capture_answers_the_question_that_opened_it():
    """THE ONE PLACE THE RECIPE HAS TO BE READ CAREFULLY. `request_dump` opens
    the answering capture itself, synchronously, so a horizon read AFTER that
    call is the answer's own id and the comparison would then discard the very
    dump that was asked for. Read it first, or take one off the returned id.
    """
    collector = Collector()
    feed_all(collector, burst(), 1.0)
    collector.tick(1.1)

    horizon = collector.current_capture_id           # before the question
    capture_id = collector.request_dump(2.0)         # ...which opens capture 2
    feed_all(collector, burst(), 2.1)
    _, capture = collector.tick(2.2)

    assert capture.id == capture_id
    assert capture.id > horizon, "our own dump must not read as a leftover"
    assert capture_id - 1 == horizon, "the other way to get the same horizon"


def test_the_second_of_two_questions_makes_the_first_ones_answer_a_leftover():
    """The double tap needs no special case. Tapping a second preset before the
    first one's config lands re-arms the wait with a HIGHER horizon, so the
    first recall's own answer is now a leftover on the same clause as
    everybody else's."""
    collector = Collector()
    first = collector.current_capture_id             # tap one

    feed_all(collector, burst(), 1.0)                # the first recall's dump
    second = collector.current_capture_id            # tap two, mid-burst
    collector.feed(terminator(), 1.1)
    _, capture = collector.tick(1.2)

    assert capture.id > first, "it answered the first tap"
    assert capture.id <= second, "...and is stale by the time the second lands"


# ── Opening and closing ───────────────────────────────────────────────────────

def test_a_volunteered_burst_opens_on_the_ccstream_and_keeps_it():
    """Opening AT the ccStream rather than one message later is what captures
    the whole dump instead of the part after we noticed."""
    collector = Collector()
    feed_all(collector, [opener(int(Stream.NAME)), sdata(0x61, 0x62), terminator()], 1.0)
    dump, _ = collector.tick(1.1)

    assert dump.preset_name == "ab", "the opening ccStream was collected too"
    assert dump.message_count == 3


def test_nothing_before_a_ccstream_is_collected():
    """The device talks all the time — pings, performance traffic, its own
    channel-2 echo. Only a ccStream means a dump is starting."""
    collector = Collector()
    collector.feed(cc(int(CC.MACRO_46_88), 0, channel=0), 1.0)
    collector.feed(mido.Message("aftertouch", channel=0, value=64), 1.0)

    assert collector.collecting is False
    assert collector.current_capture_id == 0
    assert collector.tick(1.1) is None


def test_a_collection_closes_on_the_channel_16_program_change():
    collector = Collector()
    collector.feed(opener(), 1.0)
    assert collector.collecting is True

    collector.feed(terminator(), 1.0)
    assert collector.collecting is False, "the terminator ends it there and then"


def test_a_collection_closes_after_the_quiet_period():
    """A truncated dump is still worth decoding, and waiting forever for a
    terminator that never comes is worse."""
    collector = Collector()
    feed_all(collector, [opener(), sdata(1, 2)], 1.0)

    assert collector.tick(1.0 + QUIET_S) is None, "not quiet long enough yet"
    assert collector.collecting is True

    dump, _ = collector.tick(1.0 + QUIET_S + 0.01)
    assert dump.message_count == 2
    assert collector.collecting is False


def test_a_collection_that_has_heard_nothing_does_not_time_out():
    """CARRIED FROM v1 DELIBERATELY, not overlooked. `_quiet_ticks` only closes
    a collection `and self._collected`, so a request the device never answered
    leaves the collector collecting and every later request refused. The wire
    layer cannot tell "no answer yet" from "no answer coming" — that is what the
    wall-clock backstop above it is for, and an indicator that lies once is not
    believed again.
    """
    collector = Collector()
    collector.request_dump(1.0)

    assert collector.tick(1.0 + QUIET_S * 10) is None
    assert collector.collecting is True
    assert collector.request_dump(1.0 + QUIET_S * 10) is None


def test_a_finished_dump_is_only_ever_handed_over_by_tick():
    """v1 delivered by callback, from inside the MIDI read, so a dump could
    arrive re-entrantly — which v1's own Scanner works around by storing it and
    letting its pump do the work. Here that is the only shape there is."""
    collector = Collector()
    feed_all(collector, burst(), 1.0)

    assert collector.collecting is False, "closed by the terminator"
    harvested = collector.tick(1.1)
    assert harvested is not None, "and handed over only when asked"
    assert collector.tick(1.2) is None, "once, not every tick after"


def test_two_finished_captures_are_both_harvested_in_order():
    """The window harvest-on-tick opens that v1 did not have: a terminator can
    land, a new ccStream can arrive, and the next tick is still a frame away.
    A single slot would silently overwrite, and a dump that vanishes without a
    trace is the failure this project keeps having to write down."""
    collector = Collector()
    feed_all(collector, [opener(int(Stream.NAME)), sdata(0x61, 0x61), terminator()], 1.0)
    feed_all(collector, [opener(int(Stream.NAME)), sdata(0x62, 0x62), terminator()], 1.01)

    first, first_capture = collector.tick(1.02)
    second, second_capture = collector.tick(1.03)

    assert (first.preset_name, second.preset_name) == ("aa", "bb")
    assert (first_capture.id, second_capture.id) == (1, 2)
    assert collector.tick(1.04) is None


# ── Everything the device said, verbatim ──────────────────────────────────────
# A dump is a READING and the decoder has been wrong three times: the ~592 dumps
# cached before the patch points were understood hold no cells, `ch1_cc`
# destroyed forty-two of every preset's ninety macro MSBs, and stream 19 is in
# no snapshot at all. Each cost a twenty-minute audible walk of the instrument to
# recover, or has not been recovered. The collector is the only thing that has
# the bytes before anything has made a claim about them, so it keeps them.

def test_a_harvested_dump_carries_the_bytes_it_was_made_from():
    """`mido.parse_all` gives back the very messages, in order — which is the
    whole promise, since a re-decode next year is the reason to keep them."""
    collector = Collector()
    sent = [opener(int(Stream.NAME)), sdata(0x61, 0x62), terminator()]
    feed_all(collector, sent, 1.0)
    dump, _ = collector.tick(1.1)

    assert [m.bytes() for m in mido.parse_all(dump.raw)] == [m.bytes() for m in sent]
    assert len(mido.parse_all(dump.raw)) == dump.message_count


def test_the_bytes_are_the_capture_and_not_the_traffic_around_it():
    """The committed file is 952 messages of which the dump is 822: it opens at
    the first ccStream and ends at the terminator, with performance traffic on
    either side. The bytes have to be the same window the decode was, or the
    archive would say something the reading never did."""
    messages = captured_messages()
    _, (mine, _) = replay(messages)

    opens_at = next(i for i, m in enumerate(messages)
                    if m.type == "control_change" and m.channel == CH_CONFIG
                    and m.control == int(CC.STREAM))
    window = messages[opens_at:opens_at + 822]

    again = mido.parse_all(mine.raw)
    assert len(again) == mine.message_count == 822
    assert [m.bytes() for m in again] == [m.bytes() for m in window]


def test_a_re_decode_of_those_bytes_is_the_same_dump():
    """THE POINT OF KEEPING THEM, on the collector's own output rather than
    through the store: a decoder improvement has to be able to reach data
    already gathered, and it can only do that if what was gathered still
    decodes to what it decoded to."""
    from osmose.core.state import snapshot_from_dump
    from osmose.wire.dump import decode

    _, (mine, _) = replay(captured_messages())
    again = decode(mido.parse_all(mine.raw))

    assert snapshot_from_dump(again) == snapshot_from_dump(mine)
    assert again.cells == mine.cells and again.macros == mine.macros


def test_each_capture_carries_only_its_own_bytes():
    """Two bursts can close before either is harvested — that is the window
    harvest-on-tick opens. A shared buffer would file the first preset's bytes
    against the second, which is unnoticeable afterwards and is exactly the
    class of fault the boundary counting exists to catch."""
    collector = Collector()
    first = [opener(int(Stream.NAME)), sdata(0x61, 0x61), terminator()]
    second = [opener(int(Stream.NAME)), sdata(0x62, 0x62), terminator()]
    feed_all(collector, first, 1.0)
    feed_all(collector, second, 1.01)

    one, _ = collector.tick(1.02)
    two, _ = collector.tick(1.03)

    assert mido.parse_all(one.raw) == first
    assert mido.parse_all(two.raw) == second


def test_a_dump_that_was_never_collected_has_no_bytes():
    """`decode` is a pure parse and its input is often a RE-parse of bytes
    already stored. A Dump that says it was made from bytes it was not is how
    `capture_raw.py redecode` would come to re-file the very capture it was
    reading."""
    from osmose.wire.dump import decode

    assert decode(burst()).raw == b""


# ── quiet_for ─────────────────────────────────────────────────────────────────

def test_quiet_for_is_infinite_before_the_instrument_has_said_anything():
    """The honest answer, and the same one v1 gives in practice — it measures
    from zero on a monotonic clock, so its first reading is however long the
    machine has been up."""
    assert Collector().quiet_for(1.0) == float("inf")


def test_quiet_for_counts_from_the_last_message_collected_or_not():
    """It answers for the PORT, not for the collection. A device that is
    talking without having started a dump is not a device that has finished."""
    collector = Collector()
    collector.feed(mido.Message("aftertouch", channel=0, value=64), 5.0)

    assert collector.collecting is False
    assert collector.quiet_for(5.25) == 0.25


# ── The two-burst gap ─────────────────────────────────────────────────────────
# `collecting` answers "is a burst arriving", NOT "has the device finished". A
# preset load is TWO bursts — a ~20-message announcement then the ~650-message
# configuration — with a gap between them.

def test_the_gap_between_the_two_bursts_is_not_the_end_of_the_dump():
    collector = Collector()
    feed_all(collector, [opener(), sdata(1, 1)], 1.0)      # the announcement
    collector.tick(1.0 + QUIET_S + 0.01)                   # ...closes on quiet

    assert collector.collecting is False, "no burst is arriving"
    assert collector.quiet_for(1.6) < 1.0, "...and the device is not finished"


def test_asking_in_the_gap_swallows_the_second_burst():
    """THE TRAP, ASSERTED RATHER THAN FIXED. Nothing in the wire layer can
    refuse this: the collector cannot know that a second burst is coming. Ask
    for a dump in the gap and the configuration lands in the collection you just
    opened, answering for the preset BEFORE — which is how a rescan wrote seven
    of bank 30's first thirty-three slots with the previous slot's preset, and
    it does not fail cleanly, because every shifted row is a real preset with a
    real name. The caller consults `quiet_for` as well as `collecting`; that is
    what `Scanner` learned to do and it is why `quiet_for` is public.
    """
    collector = Collector()
    feed_all(collector, [opener(int(Stream.NAME)), sdata(0x61, 0x61)], 1.0)
    collector.tick(1.0 + QUIET_S + 0.01)                   # announcement closes

    assert collector.request_dump(1.6) is not None, "nothing here refuses it"
    feed_all(collector, [opener(int(Stream.NAME)), sdata(0x62, 0x62), terminator()], 1.7)
    dump, capture = collector.tick(1.8)

    assert capture.solicited is True, "it is filed as our answer"
    assert dump.preset_name == "bb", "...and it is the OTHER burst of the load"


# ── Against the committed capture ─────────────────────────────────────────────
# A2's gate. The extraction must not change what a dump means, so the answer is
# compared with what v1's own collector produced out of the same messages
# (the frozen answer is regenerated with the fixture now — `decoded-alpha.json`).

def replay(messages, solicited=False):
    """Feed a capture through a collector one message at a time, as the wire
    would, and harvest whatever it made of it."""
    collector = Collector()
    now = 0.0
    if solicited:
        collector.request_dump(now)
    for message in messages:
        now += 0.001
        collector.feed(message, now)
    return collector, collector.tick(now + 0.001)


def captured_messages():
    return [mido.Message.from_bytes(b) for b in json.loads(FIXTURE.read_text())]


#: What v1's decoder made of the committed capture, FROZEN AT THE B7 CUTOVER.
#:
#: This used to be computed by importing `osmose_ui.device.osmose` and feeding
#: it the wire — the only import of v1 in the whole v2 suite, and the gate that
#: said the two decoders agreed. v1 is gone, and deleting the test with it would
#: have thrown away the evidence rather than the dependency.
#:
#: So the answer is committed instead. It was generated from the real v1 while
#: it still existed, on the commit tagged `v1-final`, and asserting against it
#: says the same thing the live comparison did — *this decoder still produces
#: what it produced on the day the two were proved identical*. What it can no
#: longer catch is a change to v1, which is fine: there is no v1 to change.
V1_OUTPUT = json.loads((FIXTURE.parent / "decoded-alpha.json").read_text())


def plain(o):
    """The same shaping the fixture was written with — JSON has no tuple keys
    and no sets, and `comparable()` produces both."""
    if isinstance(o, dict):
        return {(",".join(map(str, k)) if isinstance(k, tuple) else str(k)): plain(v)
                for k, v in o.items()}
    if isinstance(o, set):
        return sorted(plain(v) for v in o)
    if isinstance(o, (list, tuple)):
        return [plain(v) for v in o]
    return o


def comparable(dump):
    """A dump as plain data, so two copies of the same dataclass can be
    compared. `Cell` is defined in both packages and a frozen dataclass only
    ever equals its own class, so `cells` would differ for a reason that has
    nothing to do with what the device said."""
    return {
        "preset_name": dump.preset_name,
        "control_text": dump.control_text,
        "matrix": dump.matrix,
        "formula": dump.formula,
        "cells": {k: dataclasses.astuple(c) for k, c in dump.cells.items()},
        "ch16_cc": dump.ch16_cc,
        "streams_seen": dump.streams_seen,
        "complete": dump.complete,
        "message_count": dump.message_count,
    }


def test_the_committed_capture_replays_to_what_v1_produced():
    """THE GATE. Same messages, same boundaries, same decode — every field v1
    knew about, out of a collector that gathered them a message at a time.

    Against a FROZEN answer since B7; see `V1_OUTPUT`.
    """
    messages = captured_messages()
    _, harvested = replay(messages)
    assert harvested is not None, "the replay produced no dump at all"
    mine, _ = harvested

    assert plain(comparable(mine)) == V1_OUTPUT["comparable"]


def test_the_only_deliberate_difference_is_where_the_macro_fractions_live():
    """`ch1_cc` is otherwise identical. CC 86 and CC 97 are gone from it on
    purpose — they are the macro fraction prefixes, they are not parameters, and
    all 48 of the cc86 messages collapsed onto one key, so what v1 holds there
    is the LAST macro of each bank and nothing else. m48 and m90 both report on
    ch1 CC 119, and their fractions are now readable BY NAME."""
    messages = captured_messages()
    _, (mine, _) = replay(messages)
    theirs = {int(n): v for n, v in V1_OUTPUT["ch1_cc"].items()}

    assert mine.ch1_cc == {n: v for n, v in theirs.items() if n not in (86, 97)}
    assert 86 in theirs and 97 in theirs, "v1 really did keep them"
    assert mine.macro_lsb[(86, 119)] == theirs[86]     # m48
    assert mine.macro_lsb[(97, 119)] == theirs[97]     # m90


def test_the_collector_takes_the_dump_out_of_the_traffic_around_it():
    """The capture is 952 messages of which the dump is 822: it opens at the
    first ccStream and ends at the channel-16 program change, with performance
    traffic on either side. Decoding the file wholesale — which every other test
    of the decoder does, correctly, because it is testing the decoder — reads
    channel-1 CCs from AFTER the dump into it."""
    messages = captured_messages()
    _, (mine, capture) = replay(messages)

    assert mine.message_count == 822
    assert len(messages) == 952
    assert capture.solicited is False, "the device volunteered this one"
    assert capture.id == 1


def test_a_solicited_replay_keeps_everything_from_the_moment_it_was_asked():
    """Asked for rather than volunteered, the collection starts immediately, so
    it also holds the traffic before the ccStream. It still ends at the
    terminator: what closes a capture is the device saying it has finished, not
    the port going quiet."""
    messages = captured_messages()
    _, (mine, capture) = replay(messages, solicited=True)

    assert capture.solicited is True
    assert mine.message_count == 872, "everything up to and including the terminator"
    assert mine.preset_name == synthetic.preset("alpha")["name"]


def test_the_capture_info_is_immutable():
    """It is provenance. Something that could be edited after the fact is not."""
    capture = CaptureInfo(id=1, opened_at=0.0, solicited=True)
    try:
        capture.id = 2
    except dataclasses.FrozenInstanceError:
        return
    raise AssertionError("CaptureInfo let its id be rewritten")
