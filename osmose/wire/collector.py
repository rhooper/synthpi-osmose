################################################################################
# collector.py — one burst of inbound traffic, gathered into one Dump, named.
#
# This is the RECEIVE half of v1's device/osmose.py — the `_collecting` /
# `_collected` / `_quiet_ticks` machinery at osmose.py:298-354 — lifted out with
# its behaviour intact and given the one thing v1 never had: an IDENTITY for
# each collection.
#
# WHY AN IDENTITY. A dump answers the question that was asked before it started.
# The idle poll asks for one every ten seconds, a dump takes ~1.4s, and a recall
# therefore lands inside a dump already on the wire regularly — a dump that
# describes the preset you just LEFT. v1 knows this: it records one boolean,
# `_leftover = self.device.collecting`, at the one call site that remembered to.
# A boolean can describe exactly one outstanding question and has to be set by
# hand; an id and a comparison scale. A caller records
# `horizon = collector.current_capture_id` before it asks anything, and any dump
# whose `capture.id <= horizon` was already being collected at that moment, so
# it CANNOT be the answer — by arithmetic on two integers, not by a flag
# somebody remembered.
#
# NOTHING IS DELIVERED BY CALLBACK. v1's `_on_dump` / `_unsolicited_handler`
# pair meant a finished dump arrived re-entrantly from inside the MIDI read,
# which v1's own `Scanner._receive` already works around by storing it and
# letting `pump` do the work. Here the collector accumulates, `tick()` harvests,
# and nothing calls back — so a caller can never be re-entered by the wire.
#
# NO CLOCK. Every method that needs the time is given it. That is the pump
# pattern v1's Scanner and IdleMachine already use, promoted to the wire layer,
# and it is what lets the whole conversation above this file be tested at fake
# time with no hardware and no sleeping.
#
# AND IT KEEPS THE BYTES, not only what was made of them. A Dump is a READING
# and the decoder has been wrong three times: the ~592 dumps cached before the
# patch points were understood hold no cells and cannot grow them, `ch1_cc`
# destroyed forty-two of every preset's ninety macro MSBs, and stream 19 is in
# no snapshot in the library. Each cost a twenty-minute audible walk of the
# instrument to recover, or has not been recovered. This is the only place that
# has a burst before anything has made a claim about it, so `Dump.raw` is filled
# here — and only here, so that a dump re-read from the archive cannot be filed
# back as a fresh capture of itself.
################################################################################

from collections import deque
from dataclasses import dataclass

import mido

from .dump import Dump, decode
from .haken import CC, CH_CONFIG
from .transport import is_channel_message

# How long a silence has to be before a collection is called finished.
#
# v1 counts TICKS — `QUIET_TICKS_TO_END_DUMP = 30` at a 16ms tick, so a shade
# under half a second — because v1's tick was the only clock it had. This is
# that same half-second said in the units the rest of v2 uses. A dump arrives as
# one continuous burst, so any real gap this long means it has stopped; and a
# shorter timeout means a collection opened by a stray ccStream unblocks the
# next question quickly.
QUIET_S = 0.5


@dataclass(frozen=True)
class CaptureInfo:
    """Which collection a dump came out of.

    `solicited` says how it opened, not who it is for: True when `request_dump`
    opened it, False when the device volunteered a ccStream. It is the weaker of
    the two facts here — the horizon comparison on `id` is what decides whether
    a dump answers a given question, and it holds for a volunteered dump (the
    announcement after a recall) exactly as it does for an asked-for one.
    """

    id: int
    opened_at: float
    solicited: bool


class Collector:
    """Gathers inbound messages into dumps, one capture at a time."""

    def __init__(self) -> None:
        self._capture: CaptureInfo | None = None       # the collection now open
        self._collected: list[mido.Message] = []
        # THE SAME BURST, AS IT WENT DOWN THE WIRE. Accumulated here rather than
        # joined at harvest because this is the only place that has the bytes
        # before anything has made a claim about them — everything above is a
        # reading, and the decoder has been wrong three times. See `Dump.raw`.
        #
        # A `bytearray` extended per message costs 0.40 us each and lands on the
        # frame the message arrives in; the same 943 messages joined at harvest
        # are 0.35 ms in the ONE frame that also decodes and repaints. Identical
        # work, spent where there is room for it.
        self._bytes = bytearray()
        # Closed, not yet harvested. A QUEUE rather than a single slot because
        # harvest-on-tick opens a window v1 did not have: v1 delivered a
        # finished dump from inside the MIDI read, so a second collection could
        # not begin before the first had been handed over. Here the terminator
        # can land, a new ccStream can arrive, and the next tick is still a
        # frame away. One slot would silently overwrite — and a dump that
        # vanishes without a trace is the exact failure this project keeps
        # having to write down.
        self._finished: deque[tuple[list[mido.Message], bytes, CaptureInfo]] = deque()
        self._last_capture_id = 0
        self._last_heard: float | None = None

    # ── Opening ──────────────────────────────────────────────────────────

    def request_dump(self, now: float) -> int | None:
        """Open a collection for a dump we are about to ask for.

        Returns the capture id, or None if this collector is already collecting
        — in which case the caller MUST NOT send its request, exactly as v1's
        `request_state` returns False and sends nothing.

        THIS DOES NOT TRANSMIT. The wire layer's send half lives in the router
        and the driver; all this does is decide that the next burst belongs to a
        question of ours and give it a name. The caller sends
        `haken.request_config_dump()` on being handed an id.

        The refusal here is narrow on purpose. v1's `request_state` also refuses
        while `recalling` and while disconnected, and both of those stay above
        this file: `recalling` is the driver's transmit gate, and whether a port
        is open is the router's business. A collector that knew about either
        would be a codec that knew what a preset change was.
        """
        if self._capture is not None:
            return None
        return self._open(now, solicited=True).id

    def _open(self, now: float, *, solicited: bool) -> CaptureInfo:
        self._last_capture_id += 1
        self._capture = CaptureInfo(id=self._last_capture_id, opened_at=now,
                                    solicited=solicited)
        self._collected = []
        self._bytes = bytearray()
        return self._capture

    # ── Receiving ────────────────────────────────────────────────────────

    def feed(self, message: mido.Message, now: float) -> None:
        """One message in from the instrument's Haken port.

        Everything the device says is heard, whether or not it is being
        collected — `quiet_for` answers for the port, not for the collection.

        ─── WHAT THIS ACCEPTS: CHANNEL MESSAGES, AND NOTHING ELSE ───────────

        Stated rather than inherited. The ports opened
        `ignore_types(sysex=True, timing=True, active_sense=True)` until
        2026-08-03, so a system message could not reach this file and the
        absence of a guard was invisible. It is the sharpest consequence of
        removing that filter, and it is a WEDGE rather than a decode fault:

          * `QUIET_S` is 0.5 s and active sensing is ~0.3 s apart, so a device
            that sent it would keep `quiet_for` under the threshold for ever.
            `tick()` would then never close a collection, no dump would ever
            be delivered, `request_dump` would refuse every later question,
            and `Scanner` — which waits on `quiet_for` — would stop. A clock
            at 24 PPQN is worse: 48 a second.
          * `_keep` would put the bytes into `Dump.raw`, so a capture written
            out of a collection would carry a clock train interleaved with the
            configuration and would no longer be a recording of a dump.

        A configuration burst is made of channel messages and terminated by
        one, so "has the device finished the burst" is a question about
        channel traffic. That is why the refusal is ABOVE `_last_heard` and
        not merely above `_keep`: a heartbeat of system messages is not the
        instrument still talking about a dump.

        THE RING STILL HAS THEM. It records at the transport, below this
        file, so refusing them here costs no evidence — which is the whole
        point of recording low and deciding high.

        WHAT THE GUARD COSTS, measured on the development Mac over 300,000
        iterations: `is_channel_message` is **0.058 us**, so a channel-16 CC
        through this method goes from ~0.106 to **0.164 us** and a refused
        system message costs **0.082**. A configuration dump is ~650
        messages, so the guard adds ~38 us to a dump that takes the
        instrument 1.4 seconds to send. It is at the TOP rather than beside
        `_keep` because what it is protecting is `_last_heard`, and that is
        correctness rather than economy.
        """
        if not is_channel_message(message):
            return
        self._last_heard = now

        if self._capture is not None:
            self._keep(message)
            # The dump ends with a channel-16 program change. Closing on a
            # quiet period as well is what makes a truncated dump still worth
            # decoding: waiting forever for a terminator that never comes is
            # worse than decoding what did arrive.
            if message.type == "program_change" and message.channel == CH_CONFIG:
                self._close()
            return

        # An unsolicited dump — the device announcing a change we did not make,
        # which in practice means the preset was changed on the front panel.
        # ccStream only ever appears as the opening of a dump, so it is a
        # reliable trigger, and opening HERE rather than one message later is
        # what captures the whole dump instead of the part after we noticed.
        if (message.type == "control_change"
                and message.channel == CH_CONFIG
                and message.control == int(CC.STREAM)):
            self._open(now, solicited=False)
            self._keep(message)

    def _keep(self, message: mido.Message) -> None:
        """One message into the open collection — as a message AND as bytes.

        ONE FUNCTION BECAUSE THERE ARE TWO CALL SITES. A volunteered dump is
        opened BY its first message, so that message is appended from a
        different branch than every message after it; keeping the bytes in only
        one of the two branches dropped the opening `ccStream` from the archive
        while leaving the decode perfect, which is a capture that reparses to
        586 messages where the dump it came from had 587. Nothing downstream
        could notice — the store is told the count by the decoder, not by the
        blob.

        `message.bytes()` is the message as it would be re-sent, so a capture
        reparses to the very messages that made it. That is the same definition
        `capture_raw.py` stores with, so a slot captured by the script and one
        captured by playing the instrument are the same kind of thing.
        """
        self._collected.append(message)
        self._bytes.extend(message.bytes())

    def _close(self) -> None:
        capture, self._capture = self._capture, None
        messages, self._collected = self._collected, []
        data, self._bytes = bytes(self._bytes), bytearray()
        if capture is not None:
            self._finished.append((messages, data, capture))

    # ── Harvesting ───────────────────────────────────────────────────────

    def tick(self, now: float) -> tuple[Dump, CaptureInfo] | None:
        """Close a collection that has gone quiet, and hand over one finished.

        At most one per call, oldest first. The caller's ordering is therefore
        the wire's ordering, and a tick that finds two never has to decide which
        of them is more urgent.
        """
        if (self._capture is not None and self._collected
                and self.quiet_for(now) > QUIET_S):
            # `and self._collected` is v1's, and it is deliberate: a collection
            # that has heard NOTHING does not time out here. A solicited capture
            # the device never answered therefore stays open, and every later
            # `request_dump` is refused — which is v1's behaviour exactly, and
            # is why the wall-clock backstop above this file (v1's
            # SYNC_PATIENCE_S) exists. Anything that waits on the instrument
            # needs one; this file is not the place for it, because the wire
            # layer cannot tell "no answer yet" from "no answer coming".
            self._close()

        if not self._finished:
            return None
        messages, data, capture = self._finished.popleft()
        dump = decode(messages)
        # THE BYTES TRAVEL WITH THE READING, and they are attached here rather
        # than inside `decode` because `decode` is a pure parse whose input is
        # often a RE-parse of bytes already stored. A dump that came off the
        # wire can say what it was made from; one rebuilt from a snapshot or
        # re-read from the archive cannot, and must not pretend to — that is
        # what keeps `capture_raw.py redecode` from re-filing the very capture
        # it was decoding.
        dump.raw = data
        return dump, capture

    def abandon(self) -> bool:
        """Give up on a collection the device never answered. Returns whether
        there was one.

        THE LEVER FOR THE PARAGRAPH ABOVE. `tick` deliberately will not close a
        capture that has heard NOTHING, because the wire layer cannot tell "no
        answer yet" from "no answer coming" — but without a way to say so from
        above, a solicited capture the device ignored stays open for the rest of
        the session and every later `request_dump` is refused. The idle poll
        then never asks again, the retry behind the reading indicator's backstop
        is silently a no-op, and the surface stops following the instrument with
        nothing anywhere saying why. v1 has the identical wedge
        (`_finish_collection` requires `self._collected`), and its own test for
        the retry papers over it by calling `_finish_collection()` by hand.
        Carrying the wedge across was not the intention.

        IT REFUSES WHILE ANYTHING HAS ACTUALLY ARRIVED, and that guard is the
        whole safety of the thing. A caller above cannot tell "the question was
        ignored" from "the answer is coming in slowly": the backstop is eight
        seconds and a device dribbling a ~620-message dump over longer than that
        is unwell but is still ANSWERING. Discarding that would throw away a
        real capture on the strength of a clock. A burst that has stopped is
        already closed and queued by `tick()` half a second later, so an open
        capture with messages in it is one still being spoken — and what this
        discards is therefore always an empty one.

        NOTHING IS DELIVERED. There is no dump here to decode, and a fabricated
        empty one would be a statement the device never made.

        The decision is not this file's: only the engine knows how long it was
        prepared to wait and whether asking again is new information.
        """
        if self._capture is None or self._collected:
            return False
        self._capture = None
        return True

    # ── What the caller needs to know ────────────────────────────────────

    @property
    def collecting(self) -> bool:
        """Whether a burst is arriving RIGHT NOW.

        IT DOES NOT ANSWER "HAS THE DEVICE FINISHED", AND THE DIFFERENCE HAS
        COST REAL DATA. With ConfigToMidi on, a preset load is TWO bursts — a
        ~20-message announcement, then the ~650-message configuration — with a
        gap between them, and a collection closes after half a second of quiet.
        So there is a window in which nothing is being collected and the
        instrument is not finished either. Ask for a dump in that window and the
        second burst lands in the collection you just opened, answering for the
        preset BEFORE. That is how a rescan wrote seven of bank 30's first
        thirty-three slots with the previous slot's preset — and it does not
        fail cleanly: every shifted row is a real preset with a real name, so
        the run carries on one behind until the device catches up.

        `quiet_for` is the other half of the question, and a caller that is
        about to ask the instrument something needs both.
        """
        return self._capture is not None

    @property
    def current_capture_id(self) -> int:
        """The id of the most recent collection to OPEN; 0 before any has.

        THIS IS WHAT A CALLER RECORDS AS ITS `horizon` BEFORE PUTTING A QUESTION
        TO THE INSTRUMENT, and it is the centrepiece of the design this file
        exists to serve. Do not simplify it away, and do not reset it: a dump
        whose `capture.id <= horizon` was already being collected when the
        question went out, so it cannot be the answer to it. It is a leftover BY
        CONSTRUCTION. Three things fall out of that one comparison, all of which
        v1 needs a hand-set boolean and several paragraphs of reasoning for:
        the leftover discard, a second preset tapped before the first one's
        config lands, and the poll-versus-recall race.

        It does not reset when a collection closes, on purpose. A question asked
        while nothing is being collected records the id of the LAST capture, and
        the burst that answers it opens the next one — a strictly higher id.

        READ IT BEFORE THE QUESTION GOES OUT, NEVER AFTER. `request_dump` opens
        the answering capture itself and synchronously, so a horizon read after
        that call is the answer's OWN id and the comparison then throws away the
        very dump that was asked for. For a solicited dump, read this first, or
        take one off the id `request_dump` hands back.
        """
        return self._last_capture_id

    def quiet_for(self, now: float) -> float:
        """Seconds since ANYTHING last arrived from the instrument.

        A DURATION rather than a timestamp, so a caller keeping time on a
        different clock can use it without the two having to agree — which is
        also why it takes `now` rather than reading one.

        It exists because "is a dump still arriving" is not the same question as
        "has the device finished talking"; see `collecting`. Before the
        instrument has said anything at all this is infinite, which is the
        honest answer and the same one v1 gives in practice (it measures from
        zero on a monotonic clock, so its first reading is however long the
        machine has been up).
        """
        if self._last_heard is None:
            return float("inf")
        return now - self._last_heard
