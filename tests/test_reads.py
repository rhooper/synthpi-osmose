################################################################################
# test_reads.py — the two-tier idle poll, and the read that made it possible.
#
# A channel-2 delta of 64 is a no-op and the device echoes the parameter's
# absolute value back on channel 1 (measured 2026-07-31, 25 of 25 parameters,
# checked against dumps either side). That turns one value from ~605 messages
# and ~1.4 s into two messages — so the background poll splits in two: a cheap
# sweep of the CC-addressable values on the short cadence, and the full dump
# much more rarely, for everything a value cannot speak for.
#
# ─── WHAT THIS FILE IS REALLY GUARDING ───────────────────────────────────────
#
# ITS NEIGHBOUR IN THE ENCODING IS DESTRUCTIVE. A delta of **0 is a WRITE** — it
# moved EQ tilt from 64 to 0 on the bench. So "a read never writes" is not a
# tidy property to assert in passing; it is the whole safety of the mechanism,
# and it is asserted here on the WIRE BYTES rather than on an intention, because
# a surface that quietly edits the instrument while claiming to read it presents
# as "the macros drift" and is not a bug report anybody can act on.
#
# The same reasoning is why the canary exists and why it is tested with a fake
# instrument that MOVES: the interesting case is not the one we measured, it is
# the one where a firmware update or a different unit makes the measurement stop
# being true, and nothing on the panel would say so.
#
# Everything here runs at fake time against a fake transport. `Panel` is
# test_engine.py's harness — the shell in forty lines, with `now` a float it
# advances by hand — reused rather than copied, so the sweep is driven through
# exactly the machinery the appliance runs.
################################################################################

import json
from pathlib import Path

import mido
import pytest

from osmose.core.canary import ReadCanary, Trust
from osmose.core.conversation import Conversation, PendingReads
from osmose.core.driver import HAKEN, Driver
from osmose.core.engine import CANARY_PARAM
from osmose.core.events import (
    LabelsChanged,
    PatchDetail,
    PresetIdentity,
    Ribbon,
    SliderMacro,
    Stale,
    SyncState,
    ValuesChanged,
)
from osmose.core.modes import Mode
from osmose.core.timing import (
    IDLE_DUMP_PERIOD_S,
    IDLE_POLL_AFTER_S,
    IDLE_SWEEP_PERIOD_S,
    READ_PATIENCE_S,
)
from osmose.wire import haken
from osmose.wire.router import Router
from tests import synthetic

from .test_engine import Panel, Wire, config_messages, known

#: EQ tilt. What the canary prefers, what `probe_relative.py` probed, and what
#: the protocol document's measurement was taken on.
CANARY_CC = int(haken.CC.EQ_TILT)


################################################################################
# The harness
################################################################################

@pytest.fixture
def panel(param_map):
    """A greeted instrument that has answered once and is now quiet."""
    return Panel(param_map)


def dump_with(values: dict[int, int], name: str = "under test") -> list:
    """A substantive config dump that also states some channel-1 values.

    The canary needs a value the DEVICE stated, not one the surface holds, so
    every test that gets past it starts from one of these.
    """
    return [
        *config_messages(name)[:-1],
        *[haken.control(cc, value) for cc, value in values.items()],
        mido.Message("program_change", channel=haken.CH_CONFIG, program=0),
    ]


def reads(panel: Panel) -> list[tuple[int, int]]:
    """Every channel-2 message that reached the port, as (cc, value)."""
    return [(m.control, m.value) for m in panel.wire.sent
            if m.type == "control_change" and m.channel == haken.CH_RELATIVE]


def writes(panel: Panel) -> list[tuple[int, int]]:
    """Every channel-1 control change that reached the port.

    THE ASSERTION THAT MATTERS. A read must leave this empty.
    """
    return [(m.control, m.value) for m in panel.wire.sent
            if m.type == "control_change" and m.channel == haken.CH_CONTROL]


def idle(panel: Panel) -> None:
    """Wind past the shared predicate's quiet period, and take the frame."""
    panel.advance(IDLE_POLL_AFTER_S + 0.1)


def trust(panel: Panel, value: int = 64) -> None:
    """Get past the connect canary: state a value, then agree three times.

    The device plays its honest self — the echo reports what the dump reported,
    and nothing moves. Every test below that is about the SWEEP starts here, so
    that the check is exercised on the way through rather than mocked away.
    """
    panel.deliver(dump_with({CANARY_CC: value}))
    idle(panel)                                  # ...and the first read goes out
    for _ in range(ReadCanary.NEEDED):
        panel.deliver([haken.control(CANARY_CC, value)])
    assert panel.engine._canary.passed, "the canary never accepted a clean device"


def finish_sweep(panel: Panel) -> None:
    """Let the sweep in progress run out and its unanswered reads expire."""
    for _ in range(len(panel.engine._readable) + 2):
        panel.tick()
    panel.advance(READ_PATIENCE_S + 0.1)
    panel.wire.sent.clear()
    panel.seen.clear()


def ready(panel: Panel) -> None:
    """A device whose read convention is proven and whose sweep is idle."""
    trust(panel)
    finish_sweep(panel)


def one_sweep(panel: Panel) -> list[tuple[int, int]]:
    """Start the next sweep and let it empty. Returns the reads it sent."""
    panel.advance(IDLE_SWEEP_PERIOD_S)
    for _ in range(len(panel.engine._readable) + 2):
        panel.tick()
    return reads(panel)


################################################################################
# The message on the wire
################################################################################

def test_a_read_is_exactly_the_channel_two_no_op(panel):
    """THE BYTES, not the intention.

    `0xB1` is a control change on channel 2, and 64 is the delta that means
    "move this by nothing". Its neighbour, 0, is a WRITE — measured moving EQ
    tilt from 64 to 0 — so this is asserted at the only altitude where a typo
    could not hide.
    """
    ready(panel)
    panel.advance(IDLE_SWEEP_PERIOD_S)

    sent = panel.wire.sent
    assert len(sent) == 1, "a sweep tick put more than one message on the wire"
    assert sent[0].bytes()[0] == 0xB1, "not a control change on channel 2"
    assert sent[0].bytes()[2] == haken.RELATIVE_NO_CHANGE == 64


def test_a_read_never_writes(panel):
    """The property the whole mechanism rests on, over a WHOLE sweep.

    A dump taken either side of the hardware sweep differed in exactly one CC —
    82, ccLoopDetect, a diagnostic that moves between any two dumps. Here the
    equivalent statement is that nothing left on channel 1 at all: no absolute
    control change, no poke, nothing.
    """
    ready(panel)
    one_sweep(panel)

    assert writes(panel) == [], "the sweep put an absolute value on the wire"
    for message in panel.wire.sent:
        assert message.type == "control_change"
        assert message.channel == haken.CH_RELATIVE
        assert message.value == haken.RELATIVE_NO_CHANGE, (
            "a delta other than 64 went out — 0 is a WRITE, and the difference "
            "between the two is the difference between reading a parameter and "
            "moving it")


def test_a_sweep_reads_every_cc_addressable_parameter_once(panel):
    """25 of the surface's 35. The other ten are stream-20 pokes, which have no
    channel-1 form and therefore no channel-2 form either — a dump is still the
    only way to learn one."""
    ready(panel)
    swept = one_sweep(panel)

    expected = [p.midi.cc for p in panel.engine._readable]
    assert len(expected) == 25
    assert [cc for cc, _ in swept] == expected
    assert len({cc for cc, _ in swept}) == len(swept), "a CC was read twice"


def test_the_sweep_is_paced_one_read_per_tick(panel):
    """NOT A BURST OF 25, and the reason is an unmeasured quantity.

    Nothing establishes the rate at which the device starts dropping echoes —
    the hardware sweep sent them one at a time and waited. Bursting would make
    that unknown load-bearing for no gain: at the 16 ms tick, 25 reads spread
    over ~400 ms inside a 10 s period, so the pacing is free.
    """
    ready(panel)
    panel.advance(IDLE_SWEEP_PERIOD_S)
    assert len(reads(panel)) == 1

    for expected in range(2, 6):
        panel.tick()
        assert len(reads(panel)) == expected


################################################################################
# Matching the answer
################################################################################

def test_an_echo_is_matched_by_cc(panel):
    """A read answers the parameter whose CC came back, and only that one."""
    ready(panel)
    panel.advance(IDLE_SWEEP_PERIOD_S)          # macro_1, cc 12
    cc = reads(panel)[0][0]

    panel.deliver([haken.control(cc, 111)])
    # `111 << 7`. A channel-2 read echoes on channel 1 as a plain control
    # change, so it can only ever confirm SEVEN bits — and `macro_1` is 14-bit
    # since 2026-08-03. Written as the shift so the arithmetic is the
    # assertion. See `state.reconcile`: had the top seven AGREED with a
    # fraction we already held, the fraction would have been kept instead.
    assert panel.value("macro_1") == 111 << 7


def test_ccloopdetect_riding_along_does_not_confuse_the_match(panel):
    """CC 82 rides along with some echoes, on BOTH channels.

    So an answer is correlated on the CC NUMBER and never by taking the next
    message that arrives. Nothing in the parameter map is CC 82, so a diagnostic
    that arrives first must simply pass through.
    """
    ready(panel)
    panel.advance(IDLE_SWEEP_PERIOD_S)
    cc = reads(panel)[0][0]

    panel.deliver([
        haken.control(int(haken.CC.LOOP_DETECT), 7),
        haken.control(int(haken.CC.LOOP_DETECT), 9, channel=haken.CH_RELATIVE),
        haken.control(cc, 111),
    ])
    assert panel.value("macro_1") == 111 << 7, \
        "the loop-detect diagnostic was taken as the answer"


def test_echoes_arriving_out_of_order_still_answer_their_own_reads(panel):
    """Several reads can be outstanding at once — one per tick goes out and the
    answers come back when they come back. A table keyed by parameter and
    correlated by CC does not care about order; anything that took "the next
    message" would put macro_2's value on macro_1."""
    ready(panel)
    panel.advance(IDLE_SWEEP_PERIOD_S)          # macro_1
    panel.tick()                                # macro_2
    first, second = [cc for cc, _ in reads(panel)]

    panel.deliver([haken.control(second, 20), haken.control(first, 10)])
    # Both 14-bit, both echoed at seven — see the note above.
    assert panel.value("macro_1") == 10 << 7
    assert panel.value("macro_2") == 20 << 7


def test_only_one_read_per_cc_is_ever_outstanding(panel):
    """A second no-op for a CC already awaiting an echo cannot be told from the
    first one's answer, so the table refuses rather than stacking."""
    ready(panel)
    conversation = panel.engine._conversation
    assert conversation.read_sent("macro_1", 12, now=0.0) is True
    assert conversation.read_sent("macro_1", 12, now=0.0) is False
    assert len(conversation.reads) == 1


################################################################################
# A read answer is one value and never a facet
################################################################################

FACETS = (Stale, PresetIdentity, LabelsChanged, Ribbon, PatchDetail,
          SliderMacro, SyncState)


def test_a_read_answer_is_one_valueschanged_and_no_facets(panel):
    """It says nothing about the name, the labels, the patch or the ribbon, it
    cannot light or clear the reading indicator, and it cannot end a foreground
    wait. The same event a dump's values arrive on, which is what keeps the
    surface ignorant of where a value came from."""
    ready(panel)
    panel.advance(IDLE_SWEEP_PERIOD_S)
    cc = reads(panel)[0][0]
    panel.seen.clear()

    panel.deliver([haken.control(cc, 77)])

    assert [type(e).__name__ for e in panel.events(ValuesChanged)] == \
        ["ValuesChanged"]
    assert panel.events(ValuesChanged)[0].values.keys() == {"macro_1"}
    for facet in FACETS:
        assert panel.events(facet) == [], \
            f"a read answer emitted {facet.__name__}"


def test_a_read_that_agrees_says_nothing_at_all(panel):
    """Every publisher in the engine reports a CHANGE rather than a state, and a
    sweep of an untouched panel agrees twenty-five times out of twenty-five. A
    poll that emitted regardless would re-animate every control on the surface
    every ten seconds."""
    ready(panel)
    panel.deliver(dump_with({12: 55}))
    panel.advance(IDLE_SWEEP_PERIOD_S)
    cc = reads(panel)[0][0]
    panel.seen.clear()

    panel.deliver([haken.control(cc, 55)])
    assert panel.seen == []


def test_a_read_answer_never_writes_the_database(panel, monkeypatch):
    """A CACHED DUMP MEANS "AS IT LOADS", NOT "AS IT WAS LAST SEEN".

    A sweep says what a parameter holds NOW, which is precisely what a snapshot
    must not be — otherwise the poll files somebody's tweak as the preset's own
    state and the next recall paints it, to be contradicted by the device 1.4 s
    later. So the cheap tier emits no store instruction at all.
    """
    ready(panel)
    written: list = []
    monkeypatch.setattr(panel.store, "record",
                        lambda observation: written.append(observation))

    panel.advance(IDLE_SWEEP_PERIOD_S)
    cc = reads(panel)[0][0]
    panel.deliver([haken.control(cc, 77)])

    assert written == [], "a read answer was filed as a statement about a preset"


################################################################################
# The three rules that make it safe
################################################################################

def test_no_read_goes_out_while_a_dump_is_being_collected(panel):
    """RULE ONE, and the sharp one.

    A read sent into an open collection puts a channel-1 CC inside somebody
    else's dump: it resets the collector's quiet timer and joins a burst whose
    message count is a diagnostic the log prints. And the echo would be
    indistinguishable from the 86 channel-1 CCs a dump carries anyway.
    """
    ready(panel)
    panel.advance(IDLE_SWEEP_PERIOD_S)          # a sweep is under way
    assert len(reads(panel)) == 1

    panel.deliver(config_messages("front panel")[:4])   # ...and a burst starts
    assert panel.collecting
    for _ in range(10):
        panel.tick()

    assert len(reads(panel)) == 1, "a read was sent into an open collection"


def test_an_echo_arriving_inside_a_collection_belongs_to_the_dump(panel):
    """The other half of rule one. Even if a read were somehow outstanding when
    a burst opened, its answer is already inside that burst — admitting it as an
    answer as well would count one message twice, and if the burst turns out to
    be a leftover the value is discarded with it."""
    ready(panel)
    panel.advance(IDLE_SWEEP_PERIOD_S)
    cc = reads(panel)[0][0]

    panel.deliver(config_messages("front panel")[:4])
    assert panel.collecting
    panel.seen.clear()
    panel.deliver([haken.control(cc, 3)])

    assert panel.events(ValuesChanged) == [], \
        "an echo inside a capture was admitted as an answer to a read"
    assert "macro_1" in panel.engine._conversation.reads, \
        "the read was spent by a message that belonged to the dump"


def test_a_read_is_refused_while_the_recall_gate_is_shut(panel, param_map):
    """RULE THREE OF THE INSTRUMENT, which outranks everything here. NOTHING may
    be transmitted while a preset change is underway — "either the preset
    doesn't change (best case) or the Osmose goes insane and requires a reboot".

    A read is the first thing this design transmits that is neither a dump
    request nor a user value, and it gets no exemption for being small.
    """
    wire = Wire()
    router = Router()
    router.add(HAKEN, wire)
    router.open_all()
    driver = Driver(router)
    eq_tilt = param_map.by_id("eq_tilt")

    assert driver.read(eq_tilt) is True
    wire.sent.clear()

    driver.recall_gate.close()
    assert driver.read(eq_tilt) is False
    assert wire.sent == [], "a read went out through a shut gate"

    driver.open_gate()
    assert driver.read(eq_tilt) is True


def test_a_read_is_refused_for_a_parameter_with_no_channel_one_form(param_map):
    """The ten stream-20 pokes — FX algorithm, output stage, bend range, both
    pedals, transpose, glide interval, voice priority and the two preserve flags
    — have no channel-1 form, so they have no channel-2 form either."""
    wire = Wire()
    router = Router()
    router.add(HAKEN, wire)
    router.open_all()
    driver = Driver(router)

    assert driver.read(param_map.by_id("bend_range")) is False
    assert wire.sent == []


def test_a_refused_read_leaves_nothing_outstanding(panel, param_map):
    """A read that never went out must not sit in the table for the session:
    that is the stale-lock shape at the smallest scale this system has, and it
    would block its own CC out of every later sweep."""
    ready(panel)
    panel.engine._driver.recall_gate.close()

    assert panel.engine._read(param_map.by_id("eq_tilt"), now=1.0) is False
    assert len(panel.engine._conversation.reads) == 0


def test_no_read_goes_out_during_a_scan(panel, monkeypatch):
    """A SCAN OWNS THE INSTRUMENT. `cc-sweep` is a NORMAL-only task, so this is
    an absence rather than a suppression — and the outstanding reads go with the
    outstanding wait, because an echo cannot survive 640 recalls."""
    ready(panel)
    monkeypatch.setattr(panel.store, "all_slots", lambda banks=None: [(30, 0)])
    panel.advance(IDLE_SWEEP_PERIOD_S)          # a sweep is under way
    assert len(reads(panel)) == 1

    panel.engine.begin_scan("full")
    assert panel.engine._conversation.mode is Mode.SCANNING
    assert len(panel.engine._conversation.reads) == 0, \
        "a read was left outstanding into a scan nothing could answer"
    for _ in range(40):
        panel.tick()

    assert len(reads(panel)) == 1, "the sweep kept reading during a scan"


def test_a_touch_cancels_that_parameters_read(panel):
    """RULE TWO. An echo answering a question asked BEFORE the user moved that
    control is stale by the time it lands, and applying it would drag the knob
    backwards under a finger."""
    ready(panel)
    panel.advance(IDLE_SWEEP_PERIOD_S)
    cc = reads(panel)[0][0]
    assert "macro_1" in panel.engine._conversation.reads

    panel.engine.set_value("macro_1", 3)
    assert "macro_1" not in panel.engine._conversation.reads

    panel.seen.clear()
    panel.deliver([haken.control(cc, 111)])
    assert panel.events(ValuesChanged) == [], \
        "a stale echo moved a control the user had just set"


def test_a_parameter_touched_mid_sweep_is_dropped_from_that_sweep(panel):
    """The other half of rule two, and the half a cancel cannot cover.

    The sweep is paced over ~400 ms, so a touch regularly lands with that
    parameter still in the queue rather than already outstanding. Cancelling
    only what has gone out would let the read be sent a tick later — asking the
    device about a value we are in the middle of setting, whose echo answers
    with the old one.

    A RULE, NOT A RACE. Comparing "touched within three seconds" against the
    shared predicate's "idle for three seconds" would be two identical windows
    deciding the same instant, which is a coin flip; a parameter you moved
    during this sweep is simply not in this sweep.
    """
    ready(panel)
    panel.advance(IDLE_SWEEP_PERIOD_S)          # ...macro_1 goes out
    panel.engine.set_value("comp_ratio", 3)     # cc 92, not yet reached
    panel.advance(IDLE_POLL_AFTER_S + 0.1)      # the touch stops the sweep
    for _ in range(len(panel.engine._readable) + 2):
        panel.tick()

    swept = [cc for cc, _ in reads(panel)]
    assert 92 not in swept, "a parameter touched mid-sweep was read anyway"
    assert 93 in swept, "the rest of the sweep was suppressed as well"


def test_a_parameter_with_a_write_queued_is_not_read(panel, param_map):
    """The driver holds changes per parameter and flushes on the tick, so a
    queued change is a value the device has not been told yet.

    Asserted on the guard rather than through a sweep, and honestly so: `flush`
    is registered before `cc-sweep`, so on every reachable tick the queue has
    already been drained by the time the sweep asks. This is the clause that
    would still hold if that ever moved, and the two rules that really keep a
    read off a control under a finger are the two tests either side of this one.
    """
    ready(panel)
    macro_3 = param_map.by_id("macro_3")
    assert panel.engine._busy(macro_3) is False

    panel.engine._driver.set(macro_3, 100)
    assert panel.engine._busy(macro_3) is True


################################################################################
# The backstop
################################################################################

def test_an_unanswered_read_is_dropped_rather_than_left_outstanding(panel):
    """An echo that never arrives must not leave an entry for the session — the
    POLL_SENT latch and the stale SCAN_LOCK before it, at a smaller scale.
    Expiry is dropping the entry and saying so; there is nothing to retry, since
    the next sweep says everything this one would have."""
    ready(panel)
    panel.advance(IDLE_SWEEP_PERIOD_S)
    assert "macro_1" in panel.engine._conversation.reads

    panel.advance(READ_PATIENCE_S + 0.1)
    assert "macro_1" not in panel.engine._conversation.reads

    finish_sweep(panel)                         # ...and the rest of them
    assert len(panel.engine._conversation.reads) == 0
    assert panel.engine._scheduler.armed("read-backstop") is None, \
        "the backstop stayed armed against an empty table"


def test_a_lost_echo_does_not_hold_its_cc_out_of_the_next_sweep(panel):
    """The ordering READ_PATIENCE_S < IDLE_SWEEP_PERIOD_S, stated as behaviour.

    A read still outstanding refuses the next one for the same CC, so a dropped
    message would silently take that parameter off the poll. It nearly did, for
    a reason that is invisible from the constants: BACKSTOPS RUN LAST WITHIN A
    TICK — everything that could still legitimately answer goes first — so on
    the tick a new sweep starts, the previous sweep's entries are still in the
    table however stale they are, and the FIRST parameter's read was refused as
    a duplicate. One parameter, once per period, with nothing saying so.
    """
    ready(panel)
    one_sweep(panel)                            # ...and nothing answers any of it
    panel.wire.sent.clear()

    assert [cc for cc, _ in one_sweep(panel)] == \
        [p.midi.cc for p in panel.engine._readable]


def test_the_backstop_is_armed_for_the_soonest_read(panel):
    """One deadline covers the whole table. Anything else is twenty-five armed
    tasks, or one that names whichever read happened to be added last."""
    ready(panel)
    panel.advance(IDLE_SWEEP_PERIOD_S)
    first = panel.engine._scheduler.armed("read-backstop")
    panel.tick()

    assert panel.engine._scheduler.armed("read-backstop") == first, \
        "a later read moved the deadline of an earlier one"


################################################################################
# The connect canary
################################################################################

def test_the_canary_disables_reads_when_the_no_op_moves_the_value(panel):
    """THE FAILURE THIS EXISTS FOR, and the only way to see it is to build a
    device that has it.

    If a firmware change ever made delta 64 mean +64, a sweep would not be a
    read at all — it would be twenty-five writes every ten seconds, while
    nobody is touching anything, presenting as "the macros drift". So the
    convention is checked at connect and reads FAIL CLOSED.
    """
    panel.deliver(dump_with({CANARY_CC: 30}))
    idle(panel)
    assert reads(panel), "the canary never asked anything"

    # The instrument answers with a value that MOVED — the "no-op" wrote.
    panel.deliver([haken.control(CANARY_CC, 94)])

    assert panel.engine._canary.trust is Trust.MOVED
    before = len(reads(panel))
    for _ in range(200):
        panel.tick()
    assert len(reads(panel)) == before, \
        "the sweep kept reading after the no-op was shown to write"


def test_a_failed_canary_puts_the_value_back(panel):
    """`probe_relative.py` restores what it touched, for exactly this reason.
    Here the damage is one parameter moved by a message this app sent while
    claiming to be reading, and the baseline is the value the device itself
    stated a moment earlier."""
    panel.deliver(dump_with({CANARY_CC: 30}))
    idle(panel)
    panel.wire.sent.clear()
    panel.deliver([haken.control(CANARY_CC, 94)])
    panel.tick()                                # the queued restore flushes

    assert (CANARY_CC, 30) in writes(panel), \
        "the parameter the probe moved was left where the probe put it"


def test_a_silent_device_disables_reads_too(panel):
    """Fails closed on silence as well. A device that does not answer is a
    device whose echo cannot be relied on, whatever the reason — a different
    `usb haken mode`, a different unit, a different firmware — and the cost of
    being wrong that way is a stale value for one dump period, where the cost of
    being wrong the other way is a surface that quietly edits the instrument."""
    panel.deliver(dump_with({CANARY_CC: 30}))
    for _ in range(60):
        panel.advance(READ_PATIENCE_S + 0.1)

    assert panel.engine._canary.trust is Trust.SILENT
    assert panel.engine._canary.attempts == ReadCanary.ATTEMPTS
    assert writes(panel) == [], \
        "a value was written back on the strength of a silence, in which " \
        "nothing is known to have moved"


def test_the_canary_needs_three_agreeing_echoes(panel):
    """Two could agree by arithmetic accident at an endpoint. Three reads of a
    parameter that is really moving cannot all land on the same number unless it
    is pinned there — and the comparison against the DUMP catches that case."""
    panel.deliver(dump_with({CANARY_CC: 64}))
    idle(panel)
    for expected in (1, 2):
        panel.deliver([haken.control(CANARY_CC, 64)])
        assert len(panel.engine._canary.echoes) == expected
        assert not panel.engine._canary.settled

    panel.deliver([haken.control(CANARY_CC, 64)])
    assert panel.engine._canary.passed


def test_the_canary_waits_for_a_dump_to_measure_against(panel):
    """The baseline comes from a DUMP and never from the surface's own picture,
    which is a mixture of what the device said and what this app sent. With no
    dump there is nothing to check against, and no attempt is spent."""
    idle(panel)
    for _ in range(20):
        panel.tick()

    assert reads(panel) == [], "the canary probed with nothing to compare against"
    assert panel.engine._canary.attempts == 0


def test_nothing_ordinary_is_read_before_the_canary_passes(panel):
    """FAIL CLOSED: reads are off until the check earns them, not on until it
    fails. Everything the canary sends names one parameter."""
    panel.deliver(dump_with({CANARY_CC: 64}))
    idle(panel)
    for _ in range(10):
        panel.tick()

    assert {cc for cc, _ in reads(panel)} == {CANARY_CC}


def test_the_last_attempt_is_not_condemned_before_its_echo_can_arrive(panel):
    """ALWAYS CONFIRM THE STIMULUS OCCURRED BEFORE CONCLUDING FROM SILENCE.

    Running out of attempts is not the same as running out of answers. Declaring
    silence on the tick after the last read went out would condemn it ~16 ms
    later, which is a window in which nothing has yet had a chance to happen —
    two of this project's wrong conclusions came from exactly that. Only the
    backstop says an echo is not coming.
    """
    panel.deliver(dump_with({CANARY_CC: 40}))
    for _ in range(ReadCanary.ATTEMPTS * 3):    # ...each read expiring unanswered
        if panel.engine._canary.spent:
            break
        panel.advance(READ_PATIENCE_S + 0.1)

    canary = panel.engine._canary
    assert canary.spent
    assert CANARY_PARAM in panel.engine._conversation.reads, \
        "the last attempt is not in flight, so this would prove nothing"
    assert not canary.settled, \
        "the canary condemned a read that was still on the wire"

    panel.deliver([haken.control(CANARY_CC, 40)])
    assert canary.echoes == [40], "the last attempt's echo was not counted"


def test_a_canary_out_of_attempts_and_out_of_answers_says_so(panel):
    """The other side of that coin: it must never simply STOP.

    A check that stayed UNKNOWN would leave reads off for the session with the
    sweep called every frame to do nothing and not a line in the log — an
    outcome nobody can act on, which is the stale-latch shape one more time.
    """
    panel.deliver(dump_with({CANARY_CC: 40}))
    for _ in range(ReadCanary.ATTEMPTS * 3):
        if panel.engine._canary.settled:
            break
        panel.advance(READ_PATIENCE_S + 0.1)

    assert panel.engine._canary.trust is Trust.SILENT
    assert "does not answer" in panel.engine._canary.verdict()


def test_a_read_of_an_unreadable_parameter_leaves_nothing_outstanding(panel,
                                                                      param_map):
    """The table is never handed an address that is not one. `Driver.read`
    refuses a poke as well, but not before the entry would have been made — and
    an entry keyed on `cc=None` would collide with the next one."""
    ready(panel)
    assert panel.engine._read(param_map.by_id("pedal_2"), now=1.0) is False
    assert len(panel.engine._conversation.reads) == 0


def test_a_replug_checks_the_convention_again(panel):
    """It may be a different instrument, or the same one on new firmware. The
    check is per connection because that is the granularity at which the answer
    can change."""
    ready(panel)
    assert panel.engine._canary.passed

    panel.wire.unplug()
    panel.advance(1.1)                          # the hotplug task notices
    assert not panel.snapshot.connected

    panel.wire._gone = False
    panel.advance(1.1)
    assert panel.snapshot.connected
    assert not panel.engine._canary.settled, \
        "a replug inherited the previous connection's verdict"


################################################################################
# Two tiers, one predicate
################################################################################

def test_the_two_tiers_fire_at_their_own_cadences(panel):
    """Sharing a `when` predicate is what keeps them ONE POLICY; sharing a row
    would make them one mechanism. They ask different questions of different
    sizes and are believed to different degrees, so the cheap one has to be
    retunable without touching the tier everything else still depends on."""
    ready(panel)
    started = panel.now
    sweeps = dumps = 0
    due = panel.engine._sweep_due

    while panel.now - started < IDLE_DUMP_PERIOD_S * 1.5:
        was_collecting = panel.collecting
        panel.tick(0.05)
        if panel.engine._sweep_due != due:       # a sweep began
            due = panel.engine._sweep_due
            sweeps += 1
        if panel.collecting and not was_collecting:
            dumps += 1
            panel.wire.inbox.extend(config_messages("polled"))

    elapsed = panel.now - started
    assert sweeps == pytest.approx(elapsed / IDLE_SWEEP_PERIOD_S, abs=2), \
        f"the cheap tier swept {sweeps} times in {elapsed:.0f}s"
    assert dumps == pytest.approx(elapsed / IDLE_DUMP_PERIOD_S, abs=1), \
        f"the dump tier ran {dumps} times in {elapsed:.0f}s"
    assert sweeps > dumps * 5, \
        "the cheap tier is not much more frequent than the expensive one, " \
        "which is the entire economy"


def test_neither_tier_runs_while_somebody_is_browsing(panel):
    """BROWSING IS NOT IDLE, and it never was for the dump. It is not for the
    read either: a sweep mid-browse is 50 messages arriving while the user is
    about to recall something, and the shared predicate is where that is said
    once rather than twice."""
    ready(panel)
    panel.engine.set_browsing(True)
    panel.advance(IDLE_DUMP_PERIOD_S + IDLE_POLL_AFTER_S)
    for _ in range(30):
        panel.tick()

    assert reads(panel) == [], "swept the device mid-browse"
    assert not panel.collecting, "polled the device mid-browse"


def test_a_recall_stops_the_rest_of_a_sweep(panel):
    """The predicate is re-evaluated per tick, so a sweep in progress simply
    stops — which is the whole reason it is paced rather than burst. Reads that
    never went out need no cancelling."""
    ready(panel)
    known(panel.store, 30, 4, "somewhere else")
    panel.advance(IDLE_SWEEP_PERIOD_S)
    sent = len(reads(panel))

    panel.engine.recall(30, 4)
    for _ in range(10):
        panel.tick()

    assert len(reads(panel)) == sent, "a read raced a preset change"


def test_the_dump_tier_is_registered_before_the_sweep(panel):
    """ORDER WITHIN A TICK IS REGISTRATION ORDER, and it matters on the tick
    where both tiers come due. With the sweep first, the read leaves and the
    poll then opens its capture, so the echo arrives inside a burst it does not
    belong to — appended to somebody else's dump and discarded with it if that
    dump turns out to be a leftover. With the poll first, the sweep's own
    predicate sees `collecting` and the read is simply not sent."""
    names = list(panel.engine._scheduler._tasks)
    assert names.index("idle-poll") < names.index("cc-sweep")


def test_both_tiers_come_due_together_and_only_the_dump_goes_out(panel):
    """...and here it is, driven. Twelve sweeps to one dump at these periods, so
    the collision is not rare."""
    ready(panel)
    panel.advance(IDLE_DUMP_PERIOD_S)

    assert panel.collecting, "the dump tier did not ask"
    assert reads(panel) == [], \
        "a read was sent on the same tick the poll opened its capture"


################################################################################
# `PendingReads`, on its own
################################################################################

def test_the_table_is_keyed_by_parameter_and_correlated_by_cc():
    """`Dump.ch1_cc` and `Dump.ch16_cc` are keyed by CC number, which is why
    twenty-five patch points once stacked on one key. A table keyed by CC is
    that shape again — unambiguous today by luck rather than by construction."""
    table = PendingReads()
    assert table.sent("eq_tilt", 83, now=0.0) is True
    assert "eq_tilt" in table
    assert table.answered(83, collecting=False) == "eq_tilt"
    assert table.answered(83, collecting=False) is None


def test_an_echo_inside_a_collection_is_not_an_answer():
    table = PendingReads()
    table.sent("eq_tilt", 83, now=0.0)
    assert table.answered(83, collecting=True) is None
    assert "eq_tilt" in table, "the read was spent by a message that was not it"


def test_expiry_hands_back_what_it_dropped():
    table = PendingReads()
    table.sent("eq_tilt", 83, now=0.0)
    table.sent("eq_mix", 85, now=1.0)

    assert table.expire(0.5) == ()
    gone = table.expire(READ_PATIENCE_S + 0.5)
    assert [read.param_id for read in gone] == ["eq_tilt"]
    assert len(table) == 1


def test_the_next_deadline_is_the_soonest_one():
    table = PendingReads()
    assert table.next_deadline is None
    table.sent("eq_tilt", 83, now=10.0)
    table.sent("eq_mix", 85, now=20.0)
    assert table.next_deadline == 10.0 + READ_PATIENCE_S


def test_a_scan_and_a_lost_device_both_clear_the_table():
    """An entry nothing can answer is exactly what the deadline exists to stop
    accumulating."""
    for end in ("scan_started", "device_lost"):
        conversation = Conversation()
        conversation.read_sent("eq_tilt", 83, now=0.0)
        getattr(conversation, end)()
        assert len(conversation.reads) == 0, f"{end} left a read outstanding"


def test_reads_are_not_phases():
    """`Phase` answers *what preset are we waiting to hear about*, and there is
    exactly one of that at a time. Twenty-five reads can be outstanding at once;
    folding them into the enum would put two unrelated state machines in one
    variable and make the transition table their product."""
    from osmose.core.conversation import Phase

    conversation = Conversation()
    for number, param in enumerate(("macro_1", "macro_2", "eq_tilt")):
        conversation.read_sent(param, 12 + number, now=0.0)

    assert len(conversation.reads) == 3
    assert conversation.phase is Phase.IDLE
    assert conversation.reading is False, \
        "a background read lit the reading indicator"


################################################################################
# `ReadCanary`, on its own
################################################################################

def test_a_saturating_no_op_is_caught_by_the_dump_comparison():
    """BOTH HALVES OF THE CHECK ARE LOAD-BEARING, and this is the case that
    proves the second one. If the delta were read as +64, the first read would
    saturate the value at 127 and the second and third would agree with each
    other perfectly — so "the echoes agree" alone passes a device that is being
    written to on every read."""
    canary = ReadCanary()
    canary.watch("eq_tilt", baseline=64)
    for value in (127, 127, 127):
        canary.sent()
        canary.echo(value)

    assert canary.trust is Trust.MOVED
    assert canary.moved_to == 127
    assert "NOT A NO-OP" in canary.verdict()


def test_a_settled_canary_does_not_change_its_mind():
    canary = ReadCanary()
    canary.watch("eq_tilt", baseline=64)
    for _ in range(ReadCanary.NEEDED):
        canary.echo(64)
    assert canary.passed

    assert canary.echo(9) is Trust.PROVEN
    assert canary.missed() is Trust.PROVEN


def test_an_unstarted_canary_allows_nothing():
    """UNKNOWN is not "fine until told otherwise"."""
    canary = ReadCanary()
    assert not canary.passed
    assert not canary.failed
    assert not canary.settled
    assert not canary.started


################################################################################
# WHICH INSTRUMENT THE ANSWER IS ABOUT
#
# The header of canary.py says the measurement the whole cheap tier rests on is
# "one unit, one firmware, one day". The firmware half was unrecordable until
# 2026-08-02 — the Osmose answers no discovery request, not Haken's handshake
# and not MIDI 1.0's own Identity Request — and it turned out it had been
# volunteering the answer in every configuration dump the entire time.
#
# THE FAIL-CLOSED BEHAVIOUR IS UNCHANGED AND MUST STAY THAT WAY. The firmware
# is recorded and reported and never tested against: an allowlist would turn an
# unrecognised version into a refusal to read, where today it is a measurement.
# The tests below assert both halves — that the verdict names it, and that
# trust does not depend on it.
################################################################################

REAL_CAPTURE = Path(__file__).parent / "fixtures" / "config-dump-alpha.json"


def real_dump_messages() -> list:
    """The committed 952-message capture, as messages the harness can deliver.

    DRIVEN FROM THE CAPTURE RATHER THAN CONSTRUCTED, which for this facet is
    not a stylistic preference: `cc102`/`cc103`/`cc104` are three ordinary
    channel-16 CCs among six hundred, and a hand-built fixture that happened to
    include them would only ever be as true as the belief that put them there.
    This file was recorded off the instrument before anybody knew they were in
    it — and, as the test below shows, WHERE in the burst they sit turns out to
    matter, which no constructed fixture would ever have said.
    """
    return [mido.Message.from_bytes(b)
            for b in json.loads(REAL_CAPTURE.read_text())]


def solicited(panel: Panel, messages: list) -> None:
    """Ask for a dump, then let it arrive — which is what the appliance does.

    `resync` opens the answering capture SYNCHRONOUSLY, before the request
    leaves, so a solicited burst is collected from its first byte. That is not
    a detail here: see `test_a_volunteered_dump_can_miss_the_identity`.
    """
    panel.engine.resync()
    panel.deliver(messages)


def test_the_engine_learns_the_firmware_from_a_real_dump(panel):
    assert panel.engine.identity == "", "identified before the device had spoken"
    solicited(panel, real_dump_messages())
    assert panel.engine.identity == "firmware 10.52, Osmose"


def test_a_volunteered_dump_can_miss_the_identity_and_the_session_still_gets_it(panel):
    """THE IDENTITY CCs ARRIVE BEFORE THE FIRST `ccStream`, and an unsolicited
    collection opens ON that ccStream.

    Measured, not reasoned: in the committed capture `ccCVCHigh` is message 104
    and the first `ccStream` is 132, and three of the five committed captures
    have the same ordering. So a dump the device VOLUNTEERS — a front-panel
    preset change — is collected from message 132 onward and the identity is
    simply not in it. The decode is otherwise perfect and nothing anywhere says
    a word.

    THE COLLECTOR IS NOT CHANGED FOR THIS. Opening on `ccStream` is deliberate
    and documented — it is what captures the whole dump instead of the part
    after we noticed — and widening the trigger to `ccVersHi` would make a CC
    that can appear on its own start a collection. The identity is not needed
    urgently enough to pay for that: `resync()` runs at connect and the idle
    poll asks every ten seconds, both solicited, so a session learns it within
    about a second and a half of finding the instrument and then holds it.
    """
    panel.deliver(real_dump_messages())         # ...volunteered, no resync
    assert panel.engine._last_dump.preset_name == synthetic.preset("alpha")["name"]
    assert panel.engine._last_dump.cells, "the decode itself was fine"
    assert panel.engine.identity == "", \
        "an unsolicited collection is no longer opening on ccStream"

    solicited(panel, real_dump_messages())
    assert panel.engine.identity == "firmware 10.52, Osmose"


def test_the_banner_says_the_port_AND_what_is_on_it(panel):
    """`describe()` is what the startup banner prints beside `midi:`.

    It is printed BEFORE the timers start, so at that moment no dump has been
    collected and the firmware genuinely is unknown — which the line has to say
    rather than leave blank, because "missing" and "not yet stated" look
    identical and only one is worth investigating.
    """
    before = panel.engine.describe()
    assert "connected to" in before
    assert "not yet stated" in before and "10.52" not in before

    solicited(panel, real_dump_messages())
    after = panel.engine.describe()
    assert "connected to" in after and "firmware 10.52, Osmose" in after


def test_an_announcement_does_not_identify_anything(panel):
    """The identity rides with the CONFIG, never with the ~20-message
    announcement — asserted across the whole corpus in test_dump.py. Here it
    matters because an announcement reaching `_note_identity` would log a line
    per preset change and, worse, would let a blank overwrite a known one."""
    from .test_engine import announcement_messages

    panel.deliver(announcement_messages("alenvers"))
    assert panel.engine.identity == ""

    solicited(panel, real_dump_messages())
    panel.deliver(announcement_messages("something else"))
    assert panel.engine.identity == "firmware 10.52, Osmose", \
        "an announcement erased what a config dump had established"


def test_the_verdict_names_the_firmware_it_was_proved_against(panel):
    """A log line from some future session has to be evidence about a STATED
    firmware, not about whatever happened to be on the bench that day."""
    solicited(panel, real_dump_messages())
    idle(panel)
    tilt = panel.engine._last_dump.ch1_cc[CANARY_CC]
    for _ in range(ReadCanary.NEEDED):
        panel.deliver([haken.control(CANARY_CC, tilt)])

    canary = panel.engine._canary
    assert canary.passed
    assert canary.firmware == "firmware 10.52, Osmose"
    assert "on firmware 10.52, Osmose" in canary.verdict()


def test_a_failure_names_it_too(panel):
    """The two failure modes read completely differently once the version is
    on them: "this instrument does not answer" is a fact about a unit, and
    "10.52 does not answer" is a fact about a firmware."""
    solicited(panel, real_dump_messages())
    idle(panel)
    tilt = panel.engine._last_dump.ch1_cc[CANARY_CC]
    panel.deliver([haken.control(CANARY_CC, tilt + 1)])

    canary = panel.engine._canary
    assert canary.trust is Trust.MOVED
    assert "on firmware 10.52, Osmose" in canary.verdict()


def test_trust_does_not_depend_on_the_firmware_being_stated(panel):
    """FAIL-CLOSED IS ABOUT WHAT THE DEVICE DOES, NOT WHAT IT SAYS IT IS.

    A dump that states no version — and every dump this project collected
    unsolicited is one — must still be able to prove the read. Anything else
    would be a new way for the sweep to be silently disabled, which is the
    exact failure canary.py exists to make impossible.
    """
    panel.deliver(dump_with({CANARY_CC: 64}))       # no identity CCs in it
    idle(panel)
    for _ in range(ReadCanary.NEEDED):
        panel.deliver([haken.control(CANARY_CC, 64)])

    canary = panel.engine._canary
    assert canary.passed, "an unidentified instrument could not prove the read"
    assert canary.firmware == ""
    assert "on firmware" not in canary.verdict()


def test_the_identity_is_forgotten_when_the_instrument_goes_away(panel):
    """A reconnect may be a different unit, or the same one on new firmware.

    Cleared with the canary and for the same reason: a connection is the
    granularity at which the answer can change, and a verdict naming the
    firmware of the instrument that was unplugged is worse than one naming
    none.
    """
    solicited(panel, real_dump_messages())
    assert panel.engine.identity == "firmware 10.52, Osmose"

    panel.wire.unplug()
    panel.advance(1.1)                          # the hotplug task notices
    assert not panel.snapshot.connected
    panel.wire._gone = False
    panel.advance(1.1)
    assert panel.snapshot.connected
    assert panel.engine.identity == "", \
        "a replug inherited the previous instrument's firmware"
