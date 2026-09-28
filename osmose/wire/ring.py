################################################################################
# ring.py — the last N megabytes of MIDI, both directions, both ports.
#
# ─── WHAT QUESTION THIS EXISTS TO ANSWER ─────────────────────────────────────
#
# The owner crashed the Osmose on 2026-08-03 and asked whether the instrument
# says anything as it dies. NOBODY KNOWS. That is the whole point of this file:
# it is an instrument for finding out, not a feature built on an answer. If the
# Osmose emits a diagnostic in its last breath, a ring dumped afterwards is the
# only place it could be; if it emits nothing at all, that is a measurement too,
# and it is one this repository currently cannot make.
#
# ─── THE DECISION THAT MATTERS MOST: BOTH DIRECTIONS ─────────────────────────
#
# The one crash mode this project has documented is caused by what WE send:
#
#     NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY. The Osmose "goes insane
#     and requires a reboot" — not a glitch.
#
# So a ring that recorded only inbound would miss the most likely cause, and
# the OUTBOUND half in the run-up is probably the more valuable one. Both go
# into ONE ordered timeline with a direction marker, because the ordering
# BETWEEN them is the question — "what did we send while it was busy" is a
# question about interleaving and cannot be answered from two separate files.
#
# BOTH PORTS, too, and the keyboard port is recorded even though the app throws
# its messages away (`UsbTransport(discard=True)` drains without parsing). The
# ring sits at the byte level, below the decision not to decode, so what it
# holds does not depend on what anything upstream happens to be interested in
# this week.
#
# ─── THE BOUND IS MEMORY, NOT TIME, AND THAT IS WHY THERE ARE TIMESTAMPS ─────
#
# The first design bounded the ring at twenty minutes. The owner changed it to
# a fixed 16 MB, and was right that the change forces timestamps: with a time
# bound you can infer WHEN from position in the buffer, and with a byte bound
# you cannot. A fixed byte budget also means the cost is a FACT rather than an
# estimate — the buffer is allocated once, at startup, and never grows.
#
# ─── THE ENCODING IS MIDI'S OWN ──────────────────────────────────────────────
#
# A Standard MIDI File track is exactly this structure: a variable-length
# quantity delta time, then the raw status and data bytes. Reusing it buys
# three things — it is compact (one byte of delta covers 127 ticks, and this
# ring's tick is a millisecond), the arithmetic is already specified, and a
# DUMPED RING IS A REAL `.mid` FILE that any MIDI tool can open. See
# `midi_bytes` for how the direction marker survives into that file: as
# separate NAMED TRACKS, which is SMF's own way of saying "these happened on
# one timeline and came from different places".
#
# ─── WHY CHUNKS, AND NOT A CIRCULAR BYTE STREAM ──────────────────────────────
#
# A ring of variable-length records has one real problem: YOU CANNOT CUT AT AN
# ARBITRARY BYTE. Overwrite the front of a byte stream and the next reader
# lands in the middle of a VLQ, reads a delta that is not one, and every record
# after it is garbage — with nothing anywhere saying so, because a wrong length
# byte produces a plausible-looking message rather than an error. Any fix for
# that is a resync heuristic, and a heuristic in the one file that exists to be
# trusted after a crash is the wrong trade.
#
# So the buffer is CHUNKED: `chunks` equal slices of one pre-allocated
# bytearray, each a self-contained record stream with its own absolute anchor,
# and eviction drops the OLDEST WHOLE CHUNK. Every surviving chunk parses on
# its own, a dump is a concatenation, and there is no ambiguity to resolve. The
# price is stated rather than discovered: the ring holds between
# `(chunks - 1) / chunks` and all of its capacity, so at the default 16 chunks
# an eviction throws away up to 6% more than it had to.
#
# ─── EACH CHUNK CARRIES AN ABSOLUTE TIME ─────────────────────────────────────
#
# Deltas alone say what the SHAPE of an event stream was and nothing about
# when it happened, and the reason to keep this at all is to correlate a crash
# against `~/.xsession-errors`, which is stamped in local time to the
# millisecond. So each chunk records BOTH `time.monotonic()` (which the deltas
# are measured against, and which no clock adjustment can move) and
# `time.time()` (which is what the log is in). One anchor per chunk costs
# 16 bytes per megabyte and makes the ring joinable to everything else.
#
# ─── WHAT IT COSTS ───────────────────────────────────────────────────────────
#
#     record   VLQ(delta_ms)  1 byte for any gap under 128 ms
#              flag           1 byte: 3 bits port, 1 bit direction, 4 bits length
#              payload        3 bytes for a channel message
#              ------------------------------------------------------------
#                             5 bytes for the overwhelming majority
#
# 16 MB is therefore about 3.3 MILLION messages. At the rates this instrument
# actually produces:
#
#     idle poll only     ~650 messages / 10 s  =    65/s   ->  ~14 hours
#     somebody playing   ~6,000 / minute       =   100/s   ->   ~9 hours
#     both at once                                 165/s   ->   ~5.6 hours
#
# The twenty minutes originally asked for is the FLOOR of what this holds, by
# two orders of magnitude, and it holds it under a fixed allocation.
#
# THE APPEND IS ON THE HOT PATH and is written accordingly: no per-message
# Python object beyond the payload the caller already had, no allocation in the
# common case (the delta and the flag are written as single bytes by index),
# and one slice assignment for the payload. Measured 2026-08-03 on the
# development Mac at **0.70 us per message**, against `Keyboard.feed`'s 0.149
# on the same machine and 5.0 bytes stored per message exactly as the table
# above predicts. AT 165 MESSAGES A SECOND THAT IS 0.012% OF ONE CORE — but
# **this project has been wrong by 60x about a Mac number** (`patch_from_dump`,
# 0.15 ms here and 9.42 ms there), so it is an ESTIMATE until somebody runs
# `scripts/time_ring.py` over ssh. Even sixty times worse it is 0.7% of
# a core, which is the reason this was not agonised over further.
#
# ─── WHAT IT CAN SEE, WHICH IS EVERYTHING ────────────────────────────────────
#
# The ports ignore nothing (`IGNORED_BY_THE_PORT`, below, is empty) — the
# owner's instruction: "don't ignore sysex! ... keep all sysexes and time
# clock messages." So a sysex or a realtime byte on either USB port reaches
# this file and is recorded.
#
# WHAT THAT BUYS IS A STANDING OBSERVATION IN PLACE OF A BOUNDED ONE. The
# measurement of 2026-08-02 — no clock, no start/stop, no active sensing, no
# MTC — was 90 seconds across three runs with a purpose-built listener. A
# clock arriving once an hour, or only after some condition nobody
# reproduced, is invisible to that and visible in a ring dumped a shift later.
#
# AND WHAT IT COSTS IF THE INSTRUMENT EVER DOES SEND ONE. Clock is 24 PPQN —
# **48 messages a second at 120 bpm**, four bytes each in this encoding — so a
# clocked session spends the 16 MB in about **4.8 hours** on the clock alone,
# against ~14 h idle. Active sensing at ~300 ms is ~3.3 a second and costs
# about a tenth of that. Both are absorbed; neither is free, and a live view
# would drown in either, which is a filtering question for whatever draws this
# rather than a recording question for this file.
#
# ─── WHAT IT DOES NOT SURVIVE ────────────────────────────────────────────────
#
# It is in memory, so it dies with the process. `--reload` re-execs on every
# deploy and `~/.xsession-errors` is truncated at session start; the ring is
# emptier than both. That is why the ALARM dumps exist (see
# `core/engine.py:_ring_alarm`): a ring nobody thought to write out is a ring
# that was never worth having.
################################################################################

import json
import os
import struct
import time
from array import array
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..log import logger

log = logger("midi")

#: The default budget, in megabytes. The owner's number. On a Pi 4 the app is
#: ~267 MB resident, so this is about 6% more — and it is allocated once at
#: startup rather than grown, which is what makes the figure a fact.
DEFAULT_MEGABYTES = 16

#: How many self-contained pieces the budget is cut into. Eviction granularity
#: is one of these: 16 means an eviction can throw away up to 6% more history
#: than it strictly had to, in exchange for every surviving piece parsing on
#: its own with no resync.
DEFAULT_CHUNKS = 16

#: How many dumps a directory keeps. Each is up to the whole budget and the Pi
#: runs off an SD card, so a feature that writes one per alarm and never tidies
#: fills a disk somewhere between three and thirty crashes from now. Five is
#: enough that a session's worth of related events survives together.
DEFAULT_KEEP = 5

#: One checkpoint per this many records — see `Ring._index`. A power of two so
#: the hot path's test is an AND, and 256 because it bounds a `tail()` read at
#: 255 records of wasted decoding (~0.3 ms here, so ~1 ms on the Pi) for 1% of
#: the buffer's memory.
INDEX_EVERY = 256
INDEX_MASK = INDEX_EVERY - 1

#: How many records `tail()` and `since()` will walk before giving up.
#:
#: A BOUND ON THE WORK AND THEREFORE ON THE ANSWER, which is the trade a 16 ms
#: tick forces: a filter that matches nothing recent returns fewer rows than
#: asked for rather than scanning back through 3.3 million records to find
#: them. MEASURED at 2.69 ms on the Mac against a full ring, so plausibly ~8 ms
#: on the Pi — which is why it is the FALLBACK and not the default: it is paid
#: only by a filtered `tail()`, which happens when a view opens or a filter
#: changes, and never by the per-frame `since(cursor)`.
DEFAULT_SCAN = 2000

#: How many ports one ring can tell apart. Three bits in the flag byte. The
#: Osmose has two and the GPIO DIN port would be a third; eight is room to
#: spare without spending a second byte on every message.
MAX_PORTS = 8

#: The flag byte. Length lives in the bottom nibble so that a message of 14
#: bytes or fewer — which is everything this protocol sends except sysex —
#: costs no length byte at all.
_LEN_MASK = 0x0F
_LEN_ESCAPE = 0x0F              # ...and 15 means "the real length follows"
_OUTBOUND = 0x10
_PORT_SHIFT = 5

#: Worst case bytes of framing around one payload: a 5-byte delta (which is
#: 32 bits of milliseconds, ~49 days), the flag, and a 3-byte length escape.
_MAX_FRAMING = 9

#: The SMF time base. 1000 ticks per beat with a tempo of 1,000,000 us per beat
#: makes one tick exactly one millisecond, which is the resolution the ring
#: stores and the resolution the log prints.
TICKS_PER_BEAT = 1000
US_PER_BEAT = 1_000_000


# ── Variable-length quantities ───────────────────────────────────────────────

def vlq(value: int) -> bytes:
    """MIDI's variable-length quantity: 7 bits a byte, high bit = "more".

    The same encoding a Standard MIDI File uses for a delta time, which is the
    whole reason this ring can be poured into one.
    """
    if value < 0:
        raise ValueError(f"a VLQ cannot be negative, got {value}")
    out = bytearray([value & 0x7F])
    value >>= 7
    while value:
        out.insert(0, (value & 0x7F) | 0x80)
        value >>= 7
    return bytes(out)


def _local(when: float) -> datetime:
    """A wall-clock timestamp as LOCAL NAIVE TIME, which is the answer here.

    Everything a ring dump is joined against is local: `~/.xsession-errors`
    carries time of day only, the startup banner supplies the date beside it,
    and the person reading a dump is standing in front of the Pi. An aware UTC
    stamp would read as a different day from the clock on the wall — the same
    argument `pyproject.toml` already makes for DTZ005, one rule along. Written
    once so the reason is written once.
    """
    return datetime.fromtimestamp(when)  # noqa: DTZ006


def read_vlq(buf, at: int) -> tuple[int, int]:
    """Decode a VLQ at `at`. Returns (value, index after it)."""
    value = 0
    while True:
        byte = buf[at]
        at += 1
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, at


# ── What comes back out ──────────────────────────────────────────────────────

@dataclass(frozen=True)
class Event:
    """One recorded message, decoded.

    Built on READ and never on write — the whole point of the encoding is that
    the hot path allocates nothing of this shape. Decoding a 16 MB ring makes a
    few million of these and that is fine; it happens once, offline, after
    something has already gone wrong.
    """

    #: Seconds since the ring's oldest surviving record. What an SMF tick is.
    offset: float
    #: `time.time()` — the clock `~/.xsession-errors` is stamped in.
    wall: float
    #: True if WE sent it. The half that matters for the documented crash.
    outbound: bool
    port: str
    data: bytes
    #: Which record this is, counted from the start of the SESSION and not from
    #: the start of the buffer — so a live view keeps one integer, asks
    #: `since(it)` next frame, and a jump in this number is the ring having
    #: evicted records out from under it. Defaulted so that a hand-built
    #: `Event` in a test does not have to invent one.
    seq: int = 0

    @property
    def stamp(self) -> str:
        """`12:04:31.882`, to line up against a log line by eye."""
        return _local(self.wall).strftime("%H:%M:%S.%f")[:-3]

    @property
    def text(self) -> str:
        """`ch16 cc 111 = 1`. A PROPERTY, so it costs nothing until read.

        Raw bytes are what the ring stores and `B0 72 01` helps nobody, so the
        decode has to exist — but decoding a whole chunk to show twenty rows is
        the wasteful version, and this is per record and touches nothing else.
        """
        return describe(self.data)

    @property
    def arrow(self) -> str:
        """`->` for outbound, `<-` for inbound. One glyph, two directions."""
        return "->" if self.outbound else "<-"


#: MIDI's system messages by status byte, for `describe`. `0xF0` is handled
#: separately — it is the only one with a payload worth counting — and `0xF4`
#: and `0xF5` are undefined, so a status not in this table still prints as
#: hex, which is the honest answer for a byte nobody has a name for.
_SYSTEM_NAMES = {
    0xF1: "mtc quarter frame",
    0xF2: "song position",
    0xF3: "song select",
    0xF6: "tune request",
    0xF7: "sysex end",
    0xF8: "clock",
    0xF9: "0xF9 undefined",
    0xFA: "start",
    0xFB: "continue",
    0xFC: "stop",
    0xFD: "0xFD undefined",
    0xFE: "active sensing",
    0xFF: "system reset",
}


def describe(data: bytes) -> str:
    """One message as something a person can read: `ch16 cc 111 = 1`.

    CHEAP AND PER RECORD. A live view shows a few dozen rows out of millions,
    so anything that had to decode a chunk to render one line would be the
    wrong shape; this touches nothing but the bytes handed to it and builds no
    `mido.Message`.

    IT NAMES `sData` AND NOTHING ELSE OF THE PROTOCOL. Poly key pressure on
    channel 16 is the Haken bulk carrier — a configuration dump is ~600 of them
    — and on any other channel the identical status byte is a finger. That
    distinction is the one this project has been bitten by often enough that a
    readout omitting it is not a readout of this instrument's traffic. Every
    other Haken meaning (which CC is which macro, what a `ccTask` number does)
    belongs to whatever is DRAWING this, which can afford a table.

    ...AND IT NAMES MIDI'S OWN SYSTEM MESSAGES, which since 2026-08-03 can
    actually occur here. A sysex says its length rather than its bytes,
    because the interesting fact about the first one this instrument ever
    sends is that it exists; the rest are named because `0xF8` printed as hex
    is a row a reader has to look up, and the whole question these are being
    recorded for is *did anything of this kind arrive at all*.
    """
    if not data:
        return "(empty)"
    status = data[0]
    kind, channel = status & 0xF0, (status & 0x0F) + 1
    if status >= 0xF0:
        if status == 0xF0:
            return f"sysex, {len(data)} bytes"
        name = _SYSTEM_NAMES.get(status)
        if name is not None:
            tail = " ".join("%02X" % b for b in data[1:])
            return f"{name} {tail}".rstrip()
        return "0x%02X %s" % (status, " ".join("%02X" % b for b in data[1:]))

    tail = data[1:]
    def byte(index: int) -> int:
        return tail[index] if len(tail) > index else 0

    if kind == 0x80:
        return f"ch{channel} note off {byte(0)} v{byte(1)}"
    if kind == 0x90:
        return (f"ch{channel} note off {byte(0)} v0" if byte(1) == 0
                else f"ch{channel} note on {byte(0)} v{byte(1)}")
    if kind == 0xA0:
        # THE ONE PLACE THE CHANNEL IS THE WHOLE MEANING.
        if channel == 16:
            return f"ch16 sData {byte(0)} {byte(1)}"
        return f"ch{channel} poly {byte(0)} = {byte(1)}"
    if kind == 0xB0:
        return f"ch{channel} cc {byte(0)} = {byte(1)}"
    if kind == 0xC0:
        return f"ch{channel} program {byte(0)}"
    if kind == 0xD0:
        return f"ch{channel} pressure {byte(0)}"
    if kind == 0xE0:
        return f"ch{channel} bend {(byte(1) << 7 | byte(0)) - 8192:+d}"
    return " ".join("%02X" % b for b in data)


@dataclass(frozen=True)
class Stats:
    """What the ring holds right now. Cheap — no decoding."""

    capacity: int
    used: int
    messages: int
    chunks_live: int
    chunks_evicted: int
    #: Seconds between the oldest surviving chunk's anchor and the last record.
    span_s: float
    oldest_wall: float
    newest_wall: float
    ports: tuple[str, ...]
    #: Messages that would not fit in a whole chunk and were refused. Should be
    #: zero for ever; a non-zero one means somebody is sending a sysex larger
    #: than a chunk, and it is counted rather than raised because the ring must
    #: never be the thing that takes the panel down.
    refused: int

    def describe(self) -> str:
        return (f"{self.messages:,} messages, {self.used / 1e6:.2f} MB of "
                f"{self.capacity / 1e6:.1f} MB, {self.span_s / 60:.1f} min, "
                f"{self.chunks_evicted} chunk(s) evicted")


# ── The recorder handed to one transport ─────────────────────────────────────

class Port:
    """A ring, bound to one port's name and to the two flag bytes it needs.

    The flags are resolved ONCE, here, rather than per message. That is the
    whole reason this object exists instead of a `record(port, direction, raw)`
    call: the hot path should not be looking a string up in a dict sixty
    thousand times a minute.
    """

    __slots__ = ("_in", "_out", "_ring", "label")

    def __init__(self, ring: Ring, label: str, index: int) -> None:
        self._ring = ring
        self.label = label
        self._in = index << _PORT_SHIFT
        self._out = (index << _PORT_SHIFT) | _OUTBOUND

    def inbound(self, raw) -> None:
        """Something arrived. `raw` may be bytes or rtmidi's list of ints."""
        self._ring.record(self._in, raw)

    def outbound(self, raw) -> None:
        """Something left. THIS IS THE HALF THAT EXPLAINS THE DOCUMENTED
        CRASH, so it is recorded as close to the wire as the app can get: after
        the router's filters, after the recall gate, at the transport."""
        self._ring.record(self._out, raw)


class Ring:
    """A fixed-size, chunked, self-describing record of everything on the wire.

    Time is injectable — both clocks — because the alternative is a test that
    waits. `IdleMachine` is the established pattern here and this is the same
    one: nothing in this file reads a clock it was not given.
    """

    def __init__(self, *, megabytes: float = DEFAULT_MEGABYTES,
                 chunks: int = DEFAULT_CHUNKS,
                 clock: Callable[[], float] = time.monotonic,
                 wall_clock: Callable[[], float] = time.time) -> None:
        if chunks < 2:
            raise ValueError("a ring needs at least two chunks — with one, "
                             "eviction empties it completely")
        self._chunk_bytes = max(4096, int(megabytes * 1_000_000) // chunks)
        self._chunks = chunks
        self._buf = bytearray(self._chunk_bytes * chunks)
        self._clock = clock
        self._wall_clock = wall_clock

        # Per slot, all pre-sized: a plain list index is cheaper than anything
        # structured and this is read and written per message.
        self._used = [0] * chunks
        self._anchor = [0.0] * chunks          # time.monotonic() at chunk start
        self._anchor_wall = [0.0] * chunks     # time.time() at the same instant
        self._cursor_ms = [0] * chunks         # ms of delta written so far
        self._first_seq = [0] * chunks         # `messages` when the chunk opened
        self._count = [0] * chunks             # records in it
        # ── THE CHECKPOINTS, AND WHY A LIVE VIEW NEEDS THEM ──────────────
        # A record is variable-length, so a chunk can only be read FORWARDS
        # from its start — which makes "show me the last fifty messages" a
        # decode of up to two hundred thousand. Every `INDEX_EVERY`th record
        # therefore writes (byte offset, elapsed ms, index) into an array, and
        # because the interval is fixed the lookup is arithmetic rather than a
        # search: checkpoint k IS record 256k.
        #
        # It costs three uint32 per 256 records — about 9 KB per megabyte of
        # payload, ~150 KB across a 16 MB ring, which is 1% ON TOP of the
        # budget and is stated here rather than hidden inside it.
        self._index: list[array] = [array("I") for _ in range(chunks)]

        self.messages = 0
        self._head = 0
        self._live: deque[int] = deque([0])
        self._open(0)

        self._ports: list[str] = []
        self.chunks_evicted = 0
        self.refused = 0
        self.last_wall = self._anchor_wall[0]

    # ── Registration ─────────────────────────────────────────────────────

    def port(self, label: str) -> Port:
        """A recorder for one named port. Idempotent — the same label gives
        the same index, so reopening a transport after a replug does not spend
        one of the eight."""
        if label not in self._ports:
            if len(self._ports) >= MAX_PORTS:
                raise ValueError(
                    f"a ring can tell {MAX_PORTS} ports apart and this is the "
                    f"{len(self._ports) + 1}th ({label!r}); the port index is "
                    f"three bits of the flag byte")
            self._ports.append(label)
        return Port(self, label, self._ports.index(label))

    @property
    def ports(self) -> tuple[str, ...]:
        return tuple(self._ports)

    @property
    def capacity(self) -> int:
        return self._chunk_bytes * self._chunks

    # ── The hot path ─────────────────────────────────────────────────────

    def record(self, flag: int, raw) -> None:
        """Append one message. Called for EVERY byte that crosses the wire.

        `raw` is whatever the transport already had — `bytes` from
        `mido.Message.bytes()` on the way out, rtmidi's `list[int]` on the way
        in. Both slice-assign into a bytearray directly, so neither is
        converted and nothing is allocated for the payload.

        IT NEVER RAISES. A ring that could take the panel down would be a worse
        bug than any it helps diagnose, so a message too large for a whole
        chunk is counted and dropped.
        """
        n = len(raw)
        chunk = self._chunk_bytes
        if n + _MAX_FRAMING > chunk:
            self.refused += 1
            return

        now = self._clock()
        head = self._head
        used = self._used[head]
        if used + n + _MAX_FRAMING > chunk:
            head = self._advance(now)
            used = 0

        # Delta from an INTEGER CURSOR rather than from the previous message's
        # float time: rounding each gap independently drifts, and a ring whose
        # last hour is a second out of step with the log is a ring that answers
        # the correlation question wrongly rather than not at all.
        #
        # ROUNDED, NOT TRUNCATED, and the half is not cosmetic: 0.010 seconds
        # of float arithmetic is 0.009999999999990905, so `int()` files a
        # ten-millisecond gap as nine. Every stamp would sit up to a
        # millisecond early against the log it exists to be compared with, and
        # a systematic bias is exactly the kind of error somebody explains
        # rather than notices.
        before = self._cursor_ms[head]
        elapsed = int((now - self._anchor[head]) * 1000.0 + 0.5)
        delta = elapsed - before
        if delta < 0:                       # a monotonic clock cannot, a fake can
            delta = 0
        else:
            self._cursor_ms[head] = elapsed

        # A CHECKPOINT EVERY 256 RECORDS, so a live view can start reading near
        # the end instead of at the beginning. Written BEFORE the record, with
        # the elapsed time as it stood before this record's delta, because that
        # is the state a decoder has to resume from.
        index = self._count[head]
        if not index & INDEX_MASK:
            self._index[head].extend((used, before, index))
        self._count[head] = index + 1

        buf = self._buf
        p = head * chunk + used
        if delta < 0x80:
            buf[p] = delta
            p += 1
        else:
            encoded = vlq(delta)
            buf[p:p + len(encoded)] = encoded
            p += len(encoded)

        if n < _LEN_ESCAPE:
            buf[p] = flag | n
            p += 1
        else:
            buf[p] = flag | _LEN_ESCAPE
            p += 1
            encoded = vlq(n)
            buf[p:p + len(encoded)] = encoded
            p += len(encoded)

        buf[p:p + n] = raw
        self._used[head] = p + n - head * chunk
        self.messages += 1
        self.last_wall = self._anchor_wall[head] + self._cursor_ms[head] / 1000.0

    def _advance(self, now: float) -> int:
        """Move to the next chunk, evicting the oldest if the ring is full."""
        head = (self._head + 1) % self._chunks
        if len(self._live) >= self._chunks:
            self._live.popleft()            # the oldest, which is this slot
            self.chunks_evicted += 1
        self._head = head
        self._live.append(head)
        self._open(head, now)
        return head

    def _open(self, slot: int, now: float | None = None) -> None:
        self._used[slot] = 0
        self._cursor_ms[slot] = 0
        self._first_seq[slot] = self.messages
        self._count[slot] = 0
        del self._index[slot][:]
        self._anchor[slot] = self._clock() if now is None else now
        self._anchor_wall[slot] = self._wall_clock()

    # ── Reading it back ──────────────────────────────────────────────────

    def stats(self) -> Stats:
        live = list(self._live)
        used = sum(self._used[slot] for slot in live)
        oldest = self._anchor_wall[live[0]] if live else 0.0
        return Stats(
            capacity=self.capacity,
            used=used,
            messages=self.messages,
            chunks_live=sum(1 for slot in live if self._used[slot]),
            chunks_evicted=self.chunks_evicted,
            span_s=max(0.0, self.last_wall - oldest),
            oldest_wall=oldest,
            newest_wall=self.last_wall,
            ports=self.ports,
            refused=self.refused,
        )

    # ── Reading it back: the whole thing, for a dump ─────────────────────

    def events(self, **only) -> Iterator[Event]:
        """Every surviving message, oldest first. `**only` is `_walk`'s filter.

        `offset` is seconds from the OLDEST SURVIVING chunk's anchor, so the
        timeline starts at zero however much has been evicted, and `wall` is
        the absolute time that offset corresponds to.
        """
        return self._walk(**only)

    # ── ...and reading it back for a LIVE VIEW ───────────────────────────
    #
    # A SECOND READER OF THE SAME DATA, and its needs are the opposite of the
    # dump's: a few dozen rows rather than three million, asked for again every
    # frame or two, on a machine with a 16 ms tick. Three things make that
    # affordable and each is in the structure rather than in the caller.
    #
    # A SEQUENCE NUMBER PER RECORD, so a view APPENDS instead of re-reading.
    # `cursor` is what to remember and `since(cursor)` is what to ask next
    # frame — the shape the log viewer already uses against `osmose/log.py`,
    # one `beginInsertRows` per frame.
    #
    # CHECKPOINTS, so `tail()` does not have to start at the beginning of a
    # megabyte to show the last fifty rows.
    #
    # AND FILTERS THAT ARE A SCAN RATHER THAN A DECODE. Port and direction are
    # in the flag byte; channel and type are the first byte of the payload.
    # All three are read WITHOUT slicing the payload out or building an
    # `Event`, so filtering makes the walk cheaper rather than dearer — which
    # matters, because at ~100 messages a second an unfiltered live list is
    # unreadable long before it is expensive.

    @property
    def cursor(self) -> int:
        """The sequence number the NEXT record will have. What a view keeps."""
        return self.messages

    @property
    def oldest_seq(self) -> int:
        """The oldest sequence number still in the ring.

        A view that comes back to a cursor older than this has had records
        evicted from under it — `since()` starts from here instead, and the
        gap is visible as a jump in `Event.seq` rather than being silent.
        """
        for slot in self._live:
            if self._used[slot]:
                return self._first_seq[slot]
        return self.messages

    def since(self, seq: int, *, limit: int | None = None,
              scan: int = DEFAULT_SCAN, **only) -> list[Event]:
        """Everything from `seq` onwards, oldest first. For an appending view.

        `scan` BOUNDS THE WORK AND THEREFORE THE ANSWER. A view that was paused
        for ten minutes comes back to a cursor a hundred thousand records
        behind, and catching it up in one frame is not something a 16 ms tick
        can pay for — so the walk starts at `cursor - scan` if the gap is
        wider, and the caller sees it as a jump in `seq`.
        """
        start = max(seq, self.oldest_seq, self.messages - scan)
        rows = self._walk(start, **only)
        return list(rows) if limit is None else list(deque(rows, maxlen=limit))

    def tail(self, count: int, *, scan: int | None = None,
             **only) -> list[Event]:
        """The last `count` matching records, OLDEST FIRST.

        Oldest first because that is the order a list model appends in;
        `[::-1]` is free for a view that wants the newest at the top.

        `scan` DEFAULTS TO WHAT THE QUESTION NEEDS, which is the difference
        between an affordable first fill and a wasted one: with no filter the
        last `count` records ARE the answer, so there is nothing to scan past
        them; with a filter there is no telling how far back a match is, so it
        falls back to `DEFAULT_SCAN`. Measured on the Mac against a full 16 MB
        ring: an unfiltered `tail(50)` is **0.10 ms** where the flat 2,000 was
        **2.60 ms**, and the Pi multiplies whichever of those it is given.

        A FILTER THAT MATCHES NOTHING RECENT THEREFORE RETURNS FEWER ROWS THAN
        ASKED FOR, deliberately: `scan` is the bound, and a first fill that
        walked three million records looking for one channel would drop frames
        for an answer nobody is waiting on.
        """
        if scan is None:
            scan = DEFAULT_SCAN if only else count
        start = max(self.oldest_seq, self.messages - scan)
        return list(deque(self._walk(start, **only), maxlen=count))

    # ── The walk ─────────────────────────────────────────────────────────

    def _walk(self, start_seq: int = 0, *, port=None, outbound=None,
              channels=None, types=None) -> Iterator[Event]:
        """Decode from `start_seq` forwards, yielding what matches.

        `port` is a name or a set of them, `outbound` a bool, `channels` a set
        of ZERO-BASED channel numbers (channel 16 is 15, which is where every
        configuration message on this instrument lives), and `types` a set of
        status high nibbles — 0x90 note on, 0xB0 control change, 0xA0 poly key
        pressure, which on channel 16 is the Haken bulk carrier `sData`.
        """
        live = [slot for slot in self._live if self._used[slot]]
        if not live:
            return
        origin = self._anchor[live[0]]
        buf = self._buf
        ports = self._ports
        want_ports = None
        if port is not None:
            names = {port} if isinstance(port, str) else set(port)
            want_ports = {i for i, name in enumerate(ports) if name in names}

        for slot in live:
            first = self._first_seq[slot]
            if first + self._count[slot] <= start_seq:
                continue                    # this whole chunk is behind us
            base = slot * self._chunk_bytes
            end = base + self._used[slot]
            anchor = self._anchor[slot]
            anchor_wall = self._anchor_wall[slot]

            at, elapsed, seq = base, 0, first
            if start_seq > first:
                # CHECKPOINT k IS RECORD 256k, so the lookup is arithmetic and
                # not a search. Landing before the target is fine and costs at
                # most 255 records of decoding; landing after it would be a
                # silently missing row.
                marks = self._index[slot]
                k = min((start_seq - first) // INDEX_EVERY, len(marks) // 3 - 1)
                if k > 0:
                    at = base + marks[k * 3]
                    elapsed = marks[k * 3 + 1]
                    seq = first + marks[k * 3 + 2]

            while at < end:
                delta, at = read_vlq(buf, at)
                elapsed += delta
                flag = buf[at]
                at += 1
                n = flag & _LEN_MASK
                if n == _LEN_ESCAPE:
                    n, at = read_vlq(buf, at)
                here, seq = seq, seq + 1
                at_data, at = at, at + n
                # ── EVERY REJECTION BELOW HAPPENS WITHOUT SLICING ─────────
                if here < start_seq:
                    continue
                if outbound is not None and bool(flag & _OUTBOUND) is not outbound:
                    continue
                index = flag >> _PORT_SHIFT
                if want_ports is not None and index not in want_ports:
                    continue
                if channels is not None or types is not None:
                    status = buf[at_data] if n else 0
                    if types is not None and status & 0xF0 not in types:
                        continue
                    # A SYSTEM MESSAGE HAS NO CHANNEL, so it can never match a
                    # channel filter — and `status & 0x0F` would invent one
                    # for it (8 for a clock, 14 for an active sense, 0 for a
                    # sysex). Refused explicitly rather than left to
                    # arithmetic, because since the ports stopped filtering
                    # these really do appear in the buffer, and a view showing
                    # "channel 9" for a clock is the `listen` summary's own
                    # bug one layer down.
                    if channels is not None and (
                            status >= 0xF0 or status & 0x0F not in channels):
                        continue
                seconds = elapsed / 1000.0
                yield Event(
                    seq=here,
                    offset=anchor - origin + seconds,
                    wall=anchor_wall + seconds,
                    outbound=bool(flag & _OUTBOUND),
                    port=ports[index] if index < len(ports) else f"port {index}",
                    data=bytes(buf[at_data:at_data + n]),
                )

    def chunk_marks(self) -> list[tuple[float, float]]:
        """(offset, wall) for the start of each surviving chunk.

        The absolute anchors, in the form the SMF writer puts into the file —
        so the joinability to the log survives the dump rather than being a
        property of the live object only.
        """
        live = [slot for slot in self._live if self._used[slot]]
        if not live:
            return []
        origin = self._anchor[live[0]]
        return [(self._anchor[slot] - origin, self._anchor_wall[slot])
                for slot in live]

    # ── Getting it out ───────────────────────────────────────────────────

    def write_midi(self, path: Path, *, reason: str = "") -> Path:
        """Dump the ring as a Standard MIDI File. Returns the path written."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(midi_bytes(self.events(), stats=self.stats(),
                                    marks=self.chunk_marks(), reason=reason))
        return path

    def dump(self, directory: Path, *, reason: str = "",
             keep: int = DEFAULT_KEEP) -> Path:
        """Write a named, dated `.mid` into `directory` and tidy up after it.

        THE NAME COMES FROM THE RING'S OWN CLOCK, not from `time.time()` at the
        call site, and that is two things at once. It makes the file named for
        THE LAST THING IN IT rather than for the moment somebody got round to
        writing it — which is the timestamp anybody correlating against a log
        actually wants. And it keeps `core/` clock-free:
        `tests/test_scheduler.py::test_nothing_under_core_reads_the_clock`
        fails on a `time.time()` anywhere under `osmose/core/`, and the engine
        is what calls this.
        """
        directory = Path(directory)
        # ...AND IT IS MADE UNIQUE, because the stamp is to the SECOND and two
        # dumps inside one second would silently be one file. That is not
        # hypothetical: the name comes from the ring's own clock, so an
        # instrument that has stopped talking altogether stamps every dump
        # with the same instant — the exact case the whole feature is for.
        base = dump_name(self.last_wall, reason)
        path = directory / base
        suffix = 1
        while path.exists():
            suffix += 1
            path = directory / f"{base[:-4]}-{suffix}.mid"
        path = self.write_midi(path, reason=reason)
        prune(directory, keep=keep)
        return path

    def write_json(self, path: Path, *, port: str | None = None,
                   reason: str = "") -> Path:
        """Dump one PORT in the corpus capture shape. Returns the path.

        REFUSES TO MERGE TWO PORTS, and that refusal is the point. A corpus
        capture is one port's traffic with `messages` inbound and `sent`
        outbound; two ports poured into those two arrays would produce a file
        that passes every reader in this repository and describes an instrument
        that does not exist. `decode()` returning an empty `Dump` with no
        warning is the trap this project already has, and this is the same
        shape one level up.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(corpus_json(self.events(), ports=self.ports,
                                    port=port, stats=self.stats(),
                                    reason=reason))
        return path


# ── Standard MIDI File ───────────────────────────────────────────────────────

def _meta(kind: int, payload: bytes) -> bytes:
    return b"\xff" + bytes([kind]) + vlq(len(payload)) + payload


def _track(events: list[tuple[int, bytes]], name: str) -> bytes:
    """One MTrk chunk from (absolute tick, event bytes) pairs."""
    out = bytearray()
    out += b"\x00" + _meta(0x03, name.encode("ascii", "replace"))
    previous = 0
    for tick, payload in events:
        out += vlq(max(0, tick - previous))
        out += payload
        previous = tick
    out += b"\x00" + _meta(0x2F, b"")
    return b"MTrk" + struct.pack(">I", len(out)) + bytes(out)


def _track_event(data: bytes) -> bytes | None:
    """This message as SMF track bytes, or None if a track cannot carry it.

    A CHANNEL MESSAGE GOES IN AS ITSELF. A SYSEX IS RE-FRAMED — in a file it is
    `F0 <vlq length> <rest>` rather than the raw `F0 … F7` that crosses a wire,
    and writing the wire form produces a file that parses into garbage without
    complaining. Nothing this app sends is a sysex; both branches became
    ordinary rather than defensive on 2026-08-03, when the USB ports stopped
    ignoring anything and a sysex from the instrument — if there is one —
    began reaching the ring for the first time.

    EVERYTHING ELSE IS REFUSED and COUNTED. System-common and realtime bytes
    have no place in a track — 0xFF would be read as the start of a meta event
    — and a running-status fragment cannot be written without knowing what
    preceded it. The conductor track states how many were skipped, because a
    number that is normally zero is the only way anybody finds out it stopped
    being zero.
    """
    if not data:
        return None
    status = data[0]
    if 0x80 <= status < 0xF0:
        return data
    if status == 0xF0:
        body = data[1:]
        if body[-1:] == b"\xf7":
            body = body[:-1]
        return b"\xf0" + vlq(len(body) + 1) + body + b"\xf7"
    return None


#: WHAT THE RING CANNOT SEE — EMPTY, since the ports now ignore nothing (see
#: the file header). It held `("sysex", "timing", "active sensing")` while
#: `wire/backend_usb.py` opened rtmidi with `ignore_types(sysex=True,
#: timing=True, active_sense=True)`.
#:
#: THE CONSTANT STAYS RATHER THAN GOING, because a reader concluding something
#: from a quiet ring needs to know what the recorder was listening for — and
#: an empty tuple is a positive statement of that where a deleted name is
#: nothing at all. The honest negative from a ring is now *"no sysex was
#: recorded in this window, and the port WAS listening for one"*, which is a
#: measurement rather than a blind spot. `midi_bytes` reports separately, per
#: dump, how many events a track could not carry — a realtime byte has no
#: place in an SMF track and is counted there rather than silently dropped.
IGNORED_BY_THE_PORT: tuple[str, ...] = ()


def midi_bytes(events: Iterable[Event], *, stats: Stats | None = None,
               marks: Iterable[tuple[float, float]] = (),
               reason: str = "") -> bytes:
    """Render events as a format-1 SMF, one named track per port and direction.

    THE DIRECTION SURVIVES AS A TRACK NAME, which is SMF's own vocabulary for
    "one timeline, several sources" — a player merges the tracks by time, so
    the interleaving that the whole ring exists to show is preserved exactly,
    and any MIDI tool can solo one side.

    One tick is one millisecond (`TICKS_PER_BEAT` at `US_PER_BEAT`), so the
    numbers in the file are the numbers in the log.
    """
    tracks: dict[tuple[str, bool], list[tuple[int, bytes]]] = {}
    skipped = 0
    counted = 0
    for event in events:
        counted += 1
        payload = _track_event(event.data)
        if payload is None:
            skipped += 1
            continue
        tracks.setdefault((event.port, event.outbound), []).append(
            (int(event.offset * 1000.0 + 0.5), payload))

    conductor: list[tuple[int, bytes]] = [
        (0, _meta(0x51, struct.pack(">I", US_PER_BEAT)[1:])),
    ]
    for line in _provenance(stats, reason, counted, skipped, tracks):
        conductor.append((0, _meta(0x01, line.encode("ascii", "replace"))))
    for offset, wall in marks:
        stamp = _local(wall).isoformat(timespec="milliseconds")
        conductor.append((int(offset * 1000.0),
                          _meta(0x06, f"chunk {stamp}".encode("ascii", "replace"))))
    conductor.sort(key=lambda item: item[0])

    parts = [_track(conductor, "osmose midi ring")]
    for (port, outbound), rows in sorted(tracks.items(),
                                         key=lambda kv: (kv[0][1], kv[0][0])):
        parts.append(_track(rows, f"{'OUT' if outbound else 'IN '} {port}"))

    header = struct.pack(">4sIHHH", b"MThd", 6, 1, len(parts), TICKS_PER_BEAT)
    return header + b"".join(parts)


def _provenance(stats: Stats | None, reason: str, counted: int,
                skipped: int, tracks: dict) -> list[str]:
    """The text events at tick 0. What this file IS, in the file itself.

    A dump found on disk six months from now has to be able to say where it
    came from without anybody having to remember, which is the same argument
    the capture corpus's `notes` field makes.
    """
    lines = ["osmose midi ring - every byte in and out, both ports",
             "1 tick = 1 ms; tracks are named IN/OUT <port>"]
    if reason:
        lines.append(f"dumped because: {reason}")
    if stats is not None:
        lines.append(f"held {stats.messages:,} messages in "
                     f"{stats.used / 1e6:.2f} MB of {stats.capacity / 1e6:.1f} MB")
        if stats.chunks_evicted:
            lines.append(f"{stats.chunks_evicted} chunk(s) evicted - this is "
                         f"the tail of a longer session")
        if stats.refused:
            lines.append(f"{stats.refused} message(s) refused as too large")
        if stats.oldest_wall:
            begins = _local(stats.oldest_wall)
            ends = _local(stats.newest_wall)
            lines.append(f"{begins.isoformat(timespec='milliseconds')} .. "
                         f"{ends.isoformat(timespec='milliseconds')} local")
    lines.append(f"{counted:,} events, {len(tracks)} track(s)"
                 + (f", {skipped} not representable in a track" if skipped else ""))
    return lines


# ── The corpus capture shape ─────────────────────────────────────────────────

def corpus_json(events: Iterable[Event], *, ports: tuple[str, ...],
                port: str | None = None, stats: Stats | None = None,
                reason: str = "") -> str:
    """One port's traffic in the shape `tests/corpus.py` and
    `scripts/capture_corpus.py` already read.

    `messages` is what arrived and `sent` is what we transmitted, on ONE clock,
    which is precisely what those two files mean by them — so a ring dumped
    this way replays through the same machinery, and a crash can become a
    regression test rather than a story.

    IT IS LABELLED `ring` AND SAYS SO IN `notes`. It is not a scenario: nobody
    chose what went into it, it may be the tail of a longer session, and its
    `duration_s` is whatever the buffer happened to hold. A file that looked
    like a capture and was not would be worse than no file.
    """
    rows = list(events)
    if port is None:
        seen = {event.port for event in rows} or set(ports)
        if len(seen) > 1:
            raise ValueError(
                "this ring holds " + ", ".join(sorted(seen)) + " and the "
                "capture shape describes ONE port — name which, or write the "
                "MIDI file, which keeps them apart as separate tracks")
        port = next(iter(seen), ports[0] if ports else "")
    rows = [event for event in rows if event.port == port]

    origin = rows[0].offset if rows else 0.0
    inbound = [[round(e.offset - origin, 4), list(e.data)]
               for e in rows if not e.outbound]
    outbound = [[round(e.offset - origin, 4), list(e.data), "ring"]
                for e in rows if e.outbound]

    notes = ("a MIDI RING DUMP, not a captured scenario: the last N megabytes "
             "of traffic on this port, kept in memory so that something exists "
             "to look at after the instrument misbehaves. Nobody chose its "
             "contents and it may be the tail of a longer session.")
    if reason:
        notes += f" Dumped because: {reason}."

    head = {
        "scenario": "ring",
        "captured": datetime.now().isoformat(timespec="seconds"),
        "port": port,
        "version": "ring",
        "notes": notes,
        "message_count": len(inbound),
        "duration_s": round(rows[-1].offset - origin, 4) if rows else 0.0,
        "ring_ports": list(ports),
        "ring_chunks_evicted": stats.chunks_evicted if stats else 0,
        "ring_first_wall": (_local(rows[0].wall).isoformat(
            timespec="milliseconds") if rows else ""),
    }

    def array(name: str, entries: list[str]) -> str:
        if not entries:
            return f'  "{name}": []'
        body = ",\n".join(f"    {entry}" for entry in entries)
        return f'  "{name}": [\n{body}\n  ]'

    parts = [f"  {json.dumps(key)}: {json.dumps(value)}"
             for key, value in head.items()]
    parts.append(array("sent", [f"[{t:.4f}, {json.dumps(raw)}, {json.dumps(note)}]"
                                for t, raw, note in outbound]))
    parts.append(array("messages", [f"[{t:.4f}, {json.dumps(raw)}]"
                                    for t, raw in inbound]))
    return "{\n" + ",\n".join(parts) + "\n}\n"


# ── Where dumps go ───────────────────────────────────────────────────────────

def dump_dir() -> Path:
    """The directory ring dumps are written to.

    `OSMOSE_RING_DIR` overrides, then the XDG data directory — the same place
    the preset database went for the same reason: NOT the source tree, which a
    deploy rsyncs over, and not the repository, which a `git clean` empties.
    Deliberately independent of `store/presets.py`'s `_data_dir()`, because
    `wire/` may not import `store/` and a ring must work in a process that has
    no database at all.
    """
    explicit = os.environ.get("OSMOSE_RING_DIR")
    if explicit:
        return Path(explicit).expanduser()
    home = os.environ.get("XDG_DATA_HOME")
    base = Path(home).expanduser() if home else Path.home() / ".local" / "share"
    return base / "osmose" / "midi-ring"


def prune(directory: Path, keep: int) -> list[Path]:
    """Delete all but the newest `keep` dumps. Returns what went.

    A dump is up to the whole budget and the Pi runs off an SD card, so a
    feature that writes one per alarm and never tidies is a feature that fills
    a disk somewhere between three and thirty crashes from now.
    """
    found = sorted(directory.glob("ring-*.mid"), key=lambda p: p.name)
    removed = []
    for path in found[:max(0, len(found) - keep)]:
        try:
            path.unlink()
        except OSError as exc:              # a read-only card, say
            log.warning("could not remove the old ring dump %s: %s", path, exc)
            continue
        removed.append(path)
    return removed


def dump_name(when: float, reason: str) -> str:
    """`ring-20260803-170412-recall-gate.mid` — sortable, and it says why."""
    stamp = _local(when).strftime("%Y%m%d-%H%M%S")
    tag = "".join(c if c.isalnum() else "-" for c in reason.lower()).strip("-")
    tag = "-".join(part for part in tag.split("-") if part)[:40]
    return f"ring-{stamp}{'-' + tag if tag else ''}.mid"
