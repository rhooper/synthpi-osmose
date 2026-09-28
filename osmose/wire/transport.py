################################################################################
# transport.py — what a MIDI link has to be able to do.
#
# Deliberately free of Qt and of anything Osmose-specific, so both backends can
# be exercised without hardware and the router can be tested against a fake.
#
# Receive is polled rather than callback-driven. RtMidi delivers callbacks on
# its own thread, which would mean marshalling every message back onto the Qt
# thread; polling from the existing frame timer avoids that entirely. The cost
# is up to one tick of latency, which does not matter for a control surface
# that never carries a note stream. If MIDI thru is added later, revisit this.
#
# ─── ...AND WHAT CROSSES ONE, SINCE THE PORTS STOPPED FILTERING ──────────────
#
# `backend_usb.open` handed rtmidi `ignore_types(sysex=True, timing=True,
# active_sense=True)` until 2026-08-03, so no decoder above a transport had
# ever been shown a system message and every one of them was correct BY
# ACCIDENT OF WHAT THE PORT HAPPENED TO DELIVER. The owner's instruction —
# "keep all sysexes and time clock messages" — removed that filter, and the
# doctrine that replaces it is one sentence:
#
#     THE RECORDER RECORDS EVERYTHING; EACH DECODER DECIDES WHAT IT CARES
#     ABOUT.
#
# So the vocabulary lives here, once, and every consumer states its acceptance
# in terms of it rather than in terms of what used to arrive.
################################################################################

from typing import Protocol

import mido

#: Every mido type that carries a CHANNEL — status 0x80..0xEF.
#:
#: THE ACCEPT SET IS THE EXPLICIT ONE, and the refusal is everything else, so
#: a type nobody here has heard of fails CLOSED. `SYSTEM_TYPES` beside it is
#: for naming and for the pin: `tests/test_system_messages.py` asserts the two
#: are disjoint and that their union is exactly mido's own spec table, so a
#: mido that grows a message type fails a test rather than being silently
#: classified as a channel message.
CHANNEL_TYPES = frozenset({
    "note_off", "note_on", "polytouch", "control_change",
    "program_change", "aftertouch", "pitchwheel",
})

#: MIDI's system messages — status 0xF0..0xFF, no channel. These are what the
#: ports began delivering on 2026-08-03. `sysex` is the one with a payload;
#: the rest are one to three bytes and several of them are a FIREHOSE if the
#: device ever sends them (clock is 24 PPQN — 48 messages a second at 120 bpm;
#: active sensing is ~3 a second, for ever).
SYSTEM_TYPES = frozenset({
    "sysex", "quarter_frame", "songpos", "song_select", "tune_request",
    "clock", "start", "continue", "stop", "active_sensing", "reset",
})


def is_channel_message(message) -> bool:
    """True for a message that carries a channel; False for a system message.

    Duck-typed on `.type` rather than on the class, because `core/` may not
    import mido (`tests/test_layering.py`) and this predicate is wanted on
    both sides of that line.

    A SYSTEM MESSAGE HAS NO `.channel` AT ALL — reading one raises
    `AttributeError`, and masking `raw[0] & 0x0F` gives 8 for a clock and 14
    for an active sense, which are lies rather than errors. Anything that
    would ask a message which channel it is on has to ask this first.
    """
    return message.type in CHANNEL_TYPES


def from_wire(raw) -> mido.Message:
    """One MIDI message off the wire's own byte encoding — a plain list of
    ints, the same shape `wire/ring.py`'s `Event.data` and the control
    socket's `midi.send`/`midi.subscribe` both use.

    THE ONE HOME FOR THIS CONVERSION. `core/engine.py` may not import `mido`
    itself (`tests/test_layering.py`), so `Engine.send_raw` — the control
    socket's `midi.send` handler is its one caller — reaches this wire/-layer
    function instead of constructing a `mido.Message` on its own side of
    that line.
    """
    return mido.Message.from_bytes(bytes(raw))


class Transport(Protocol):
    """A bidirectional MIDI link."""

    label: str

    @property
    def is_open(self) -> bool: ...

    def open(self) -> bool:
        """Try to connect. Returns whether it is now open. Must not raise."""

    def close(self) -> None: ...

    def send(self, message: mido.Message) -> None:
        """Send one message. A closed transport drops it silently."""

    def poll(self) -> list[mido.Message]:
        """Every message that has arrived since the last call."""


class NullTransport:
    """Goes nowhere. Used before a device is found, and in tests."""

    label = "none"

    def __init__(self) -> None:
        self.sent: list[mido.Message] = []

    @property
    def is_open(self) -> bool:
        return False

    def open(self) -> bool:
        return False

    def close(self) -> None:
        pass

    def send(self, message: mido.Message) -> None:
        self.sent.append(message)

    def poll(self) -> list[mido.Message]:
        return []
