################################################################################
# test_spectrogram_model.py — `Spectrogram`, the MIDI ring's raw MESSAGES,
# live, with no Qt scene anywhere. The QML piece's own tests (the wheel
# colour function, the conveyor, the piece's lifetime driving `watching`,
# the pad/truncate-to-3-rows logic) live in `test_screensaver.py`'s own
# "── The spectrogram ──" section, alongside every other screensaver piece;
# this file is the model half, the same split `test_wire_view.py` makes for
# `Wire`.
#
# 2026-08-09: this file was rewritten wholesale for the message-aligned
# buffer (`takeBytes()` -> `takeMessages()`) — see `spectrogram.py`'s own
# header for why. Every `port.outbound(...)`/`.inbound(...)` call below is
# ONE MESSAGE (one `Event`), and `takeMessages()` returns a list of such
# messages, each still its own list of raw bytes — never flattened.
#
# THE FIXTURE IS THE FIRST THING TO CHECK IF THESE GO QUIET. `seeded_ring`
# (from `tests.surface`) is the same seeded ring `test_wire_view.py` uses —
# real bytes, real diversity — so a test here failing because the seed
# changed is a fixture problem, not a model one.
################################################################################

import pytest

from osmose.qt.models.spectrogram import (
    FIRST_FILL_MESSAGES,
    MAX_BUFFER,
    Spectrogram,
)
from osmose.wire.ring import Ring

from .surface import RING_MB, seeded_ring


@pytest.fixture
def ring():
    return seeded_ring(RING_MB)


@pytest.fixture
def spectrogram(ring):
    """A `Spectrogram` already watching a seeded ring. No Qt scene anywhere."""
    model = Spectrogram()
    model.attach(ring)
    model.watching = True
    return model


# ── attach() / available ─────────────────────────────────────────────────────

def test_available_follows_attach():
    model = Spectrogram()
    assert model.available is False, "nothing was attached yet"
    model.attach(Ring(megabytes=RING_MB))
    assert model.available is True
    model.attach(None)
    assert model.available is False, "--ring-mb 0 must read back as unavailable"


# ── watching: the piece's own lifetime, not a pane's visibility ─────────────

def test_watching_off_by_default_and_seeds_from_tail_when_turned_on(ring):
    model = Spectrogram()
    model.attach(ring)
    assert model.takeMessages(FIRST_FILL_MESSAGES * 4) == [], \
        "a model nobody has turned on must hold nothing"

    model.watching = True
    seeded = model.takeMessages(FIRST_FILL_MESSAGES * 4)
    assert seeded, (
        "turning watching on did not seed from ring.tail() — the piece would "
        "open on 9+ seconds of placeholder instead of real recent history")
    assert all(0 <= b <= 255 for message in seeded for b in message), \
        "the seed must be real byte values, not something else"


def test_watching_off_DROPS_the_buffer(spectrogram):
    """The ring is the record; a copy held behind an unloaded piece buys
    nothing a fresh seed does not give back next time."""
    assert spectrogram.takeMessages(1), "the fixture's own seed is empty"
    spectrogram.watching = True   # re-seed after the drain above
    assert spectrogram.available

    spectrogram.watching = False
    assert spectrogram.takeMessages(10_000) == [], \
        "turning watching off did not drop the buffer"


def test_watching_TWICE_in_a_row_is_a_no_op():
    """Setting the same value must neither re-seed nor drop the buffer."""
    model = Spectrogram()
    ring_obj = Ring(megabytes=RING_MB)
    model.attach(ring_obj)
    model.watching = True
    port = ring_obj.port("Osmose Haken")
    port.outbound(bytes([200]))
    model.poll(1.0)
    assert model.takeMessages(10_000) == [[200]]

    port.outbound(bytes([201]))
    model.poll(2.0)
    model.watching = True   # already True — must be a no-op either way
    assert model.takeMessages(10_000) == [[201]], (
        "re-asserting watching=True either re-seeded (pulling 200 back in "
        "from the ring's own history) or dropped the buffer (losing 201)")


# ── poll(): raw messages, in ring-arrival order, nothing decoded ───────────

def test_poll_is_gated_on_watching_and_on_no_ring():
    model = Spectrogram()
    ring_obj = Ring(megabytes=RING_MB)
    port = ring_obj.port("Osmose Haken")

    # No ring at all.
    model.poll(1.0)
    assert model.takeMessages(1) == []

    # A ring, but not watching.
    model.attach(ring_obj)
    port.outbound(bytes([9]))
    model.poll(1.0)
    assert model.takeMessages(1) == [], "polled while not watching"


def test_poll_drains_new_messages_in_RING_ARRIVAL_ORDER():
    """Every message, status byte included, undecoded, in the order the ring
    recorded them — both directions, both ports, merged."""
    model = Spectrogram()
    ring_obj = Ring(megabytes=RING_MB)
    model.attach(ring_obj)
    model.watching = True
    assert model.takeMessages(10_000) == [], "a fresh empty ring seeds nothing"

    haken = ring_obj.port("Osmose Haken")
    play = ring_obj.port("Osmose Play")
    # A CC message (status byte included), then an inbound one from the OTHER
    # port, interleaved — the merge is the ring's own arrival order, not a
    # per-port grouping.
    haken.outbound(bytes([0xB0 | 15, 109, 21]))
    play.inbound(bytes([0x90, 60, 100]))
    model.poll(1.0)

    got = model.takeMessages(10_000)
    assert got == [[0xB0 | 15, 109, 21], [0x90, 60, 100]], (
        "the buffer must hold every message, status byte included, in the "
        "exact order the ring saw them — decoded meaning plays no part here")


def test_a_sysex_ARRIVES_AS_ONE_MESSAGE_full_length():
    """'Raw' is taken literally — a whole framed sysex is not special-cased
    or trimmed HERE, unlike `Wire`'s own `describe()`, which counts it
    rather than showing it. Truncating a longer-than-3-byte message to fit
    the piece's own 3-row message slot is `SpectrogramSaver.qml`'s own
    display decision (`recycle()`) — this model states only what actually
    crossed the wire."""
    model = Spectrogram()
    ring_obj = Ring(megabytes=RING_MB)
    model.attach(ring_obj)
    model.watching = True
    ring_obj.port("Osmose Haken").inbound(bytes([0xF0, 0x00, 0x00, 0x37, 0xF7]))
    model.poll(1.0)
    assert model.takeMessages(10_000) == [[0xF0, 0x00, 0x00, 0x37, 0xF7]]


def test_A_CLOCK_TICK_IS_NOT_SPECIAL_CASED_EITHER():
    """2026-08-09, by request: "also include clock ticks." Nothing in this
    pipe filters realtime bytes at all — `ring.py`'s own header records the
    filter that used to drop sysex/clock/active-sensing was REMOVED project-
    wide ("don't ignore sysex! ... keep all sysexes and time clock
    messages"), and `Engine.pulse()` sends its own 24-PPQN train through the
    SAME `Driver.send()` -> `Router` -> `Transport` path every other outbound
    message uses, recorded by `Port.outbound()` "as close to the wire as the
    app can get." A clock message (`0xF8`, one byte) reaching this model is
    therefore a fact about the wire, not something this file has to special-
    case — this test pins that a run of them survives `poll()`/
    `takeMessages()` completely unfiltered and undeduplicated, each its own
    one-byte message, exactly like the sysex above is its own multi-byte
    one."""
    model = Spectrogram()
    ring_obj = Ring(megabytes=RING_MB)
    model.attach(ring_obj)
    model.watching = True
    haken = ring_obj.port("Osmose Haken")
    # A short clock train, one message each — 0xF8 is `haken.realtime(
    # "clock")`'s own wire encoding — interleaved with an ordinary channel
    # message, the same "nothing here distinguishes kinds" claim the merge
    # test above makes for two ports.
    haken.outbound(bytes([0xF8]))
    haken.outbound(bytes([0xF8]))
    haken.outbound(bytes([0xB0 | 15, 109, 21]))
    haken.outbound(bytes([0xF8]))
    model.poll(1.0)
    assert model.takeMessages(10_000) == [
        [0xF8], [0xF8], [0xB0 | 15, 109, 21], [0xF8]], (
        "a clock message must pass through exactly like any other, in "
        "arrival order, never dropped and never coalesced")


# ── takeMessages(): FIFO, and a shortfall is a fact, not an error ──────────

def test_takeMessages_is_FIFO_and_REMOVES_what_it_returns():
    model = Spectrogram()
    ring_obj = Ring(megabytes=RING_MB)
    model.attach(ring_obj)
    model.watching = True
    port = ring_obj.port("Osmose Haken")
    for v in (10, 20, 30, 40):
        port.outbound(bytes([v]))
    model.poll(1.0)

    assert model.takeMessages(2) == [[10], [20]]
    assert model.takeMessages(2) == [[30], [40]], \
        "a second call must not repeat what the first already took"
    assert model.takeMessages(2) == [], "the buffer is empty now"


def test_takeMessages_returns_FEWER_than_asked_when_the_wire_is_quiet():
    """A quiet wire's true answer is a short list, never an error and never
    invented data — the caller (the piece's own `recycle()`) pads the
    shortfall with its own -1 sentinel."""
    model = Spectrogram()
    ring_obj = Ring(megabytes=RING_MB)
    model.attach(ring_obj)
    model.watching = True
    port = ring_obj.port("Osmose Haken")
    port.outbound(bytes([1]))
    port.outbound(bytes([2]))
    port.outbound(bytes([3]))
    model.poll(1.0)
    assert model.takeMessages(8) == [[1], [2], [3]]
    assert model.takeMessages(8) == []


# ── The bound, and what it keeps ────────────────────────────────────────────

def test_the_buffer_is_BOUNDED_at_MAX_BUFFER_and_keeps_the_NEWEST():
    model = Spectrogram()
    ring_obj = Ring(megabytes=RING_MB)
    model.attach(ring_obj)
    model.watching = True
    port = ring_obj.port("Osmose Haken")

    total = MAX_BUFFER + 500
    for v in range(total):
        port.outbound(bytes([v % 256]))
    model.poll(1.0)

    got = model.takeMessages(total * 2)
    assert len(got) == MAX_BUFFER, (
        f"the buffer held {len(got)} messages against a bound of "
        f"{MAX_BUFFER} — unbounded growth is exactly what a 120 s dwell "
        f"must not risk")
    # The OLDEST 500 messages (values 0..499, mod 256) were pushed out; what
    # remains is the newest MAX_BUFFER, in order.
    expected_first = (total - MAX_BUFFER) % 256
    assert got[0] == [expected_first], (
        "the overflow trimmed from the WRONG end — the newest messages must "
        "survive, not the oldest")
