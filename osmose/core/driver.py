################################################################################
# driver.py — the SEND half. What leaves for the instrument, and when it may.
#
# This is v1's `device/osmose.py` minus the receive half, which A2 took into
# `wire/collector.py`. What is left is the part that was correct and hard-won:
# the coalescing queue, the wire form of one parameter change, and the recall
# gate.
#
# ─── THE RECALL GATE ─────────────────────────────────────────────────────────
#
# NOTHING MAY BE TRANSMITTED WHILE A PRESET CHANGE IS UNDERWAY. Paul Dempsey,
# who wrote pachde-CHEM against an Osmose: "It does not tolerate MIDI input
# while a preset change is underway AT ALL. Either the preset doesn't change
# (best case) or the Osmose goes insane and requires a reboot." That is a reboot
# of the instrument, not a glitch, and this surface makes recall the primary
# interaction — the browser is a list of 592 of them, and a scan is 640 recalls
# back to back.
#
# So the gate is HERE, in the one place every outbound message passes through,
# and never at a call site. It closes the instant a recall leaves and opens when
# the device reports back — which is what makes the window exactly as long as it
# needs to be, because the device announces the load itself (ConfigToMidi).
#
# WHAT IS HELD IS NOT DROPPED. These are coalesced values and the newest wins
# anyway, so they go out intact the moment the device is ready. A control that
# silently lost the value under a finger would be a worse bug than the latency.
#
# TWO THINGS THIS FILE DOES NOT DO, and both are deliberate:
#
#   It does not read a clock. The gate's 3 s backstop is a `Task` the engine
#   arms (`recall-gate-backstop`, spec §6.2), so the deadline is expressed once,
#   in the same table as every other deadline in the system, instead of as a
#   timestamp comparison hidden inside a property — which is how v1 spells it
#   and one of the three different spellings v1 gives its three backstops.
#
#   It does not know what a dump is. `open_gate()` is called by the engine on
#   ANY finished collection, because whatever the device was reporting, it has
#   finished talking and the preset change is over.
#
# ─── COALESCING ──────────────────────────────────────────────────────────────
#
# A drag reports on every touch event, which on this panel is well over a
# hundred a second per finger. Sending each one would flood a 31250-baud link
# and gains nothing, because only the newest value of a given parameter matters.
# Changes are held per parameter and flushed on the tick, so the latency cost is
# at most one frame.
#
# ─── OPEN LOOP ───────────────────────────────────────────────────────────────
#
# Expressive E: "There is no full bidirectional synchronization between Osmose
# and Haken Editor. It is expected that the user interface of Osmose will not
# update when changing macros via the Haken Editor." The front panel emits no CC
# and no Program Change. So what this file sends is what we last SENT, never
# what the device holds, and there is no readback to reconcile.
################################################################################

import logging

from ..log import WIRE, logger
from ..params.loader import Param
from ..wire import haken

#: RE-EXPORTED FOR THE SHELL, which may not import `osmose.wire` at all
#: (`tests/test_layering.py`) and has to print this number in `--help`. One
#: home for it, in `wire/ring.py`, where the arithmetic that justifies 16 is.
from ..wire.ring import DEFAULT_MEGABYTES as RING_MEGABYTES  # noqa: F401
from ..wire.router import Router

log = logger("midi")
wire = logger(WIRE)          # every message sent; --verbose-midi only

#: Router keys. The Osmose's sound-engine port, and the keyboard's own output —
#: which is opened listen-only and read for two things: that somebody is
#: playing (so the panel does not screensaver over the controls for the sound
#: being made), and the STRIKE VELOCITY, which no other port carries and which
#: the engine routes to `Keyboard.strike` alone.
HAKEN = "haken"
KEYS = "keys"


def messages_for(param: Param, value: int) -> list:
    """The wire form of one parameter change: a list of mido Messages.

    Control changes go on channel 1; configuration pokes go on channel 16 as
    `ccStream` followed by an `sData` pair. Both come out of HakenMidi.h — see
    docs/OSMOSE_MIDI_PROTOCOL.md.

    The return type says `list` rather than `list[mido.Message]` because `core/`
    may not import mido (tests/test_layering.py). Nothing in this layer
    builds a message itself; every one of them comes out of `wire/haken.py`,
    which is the file that knows the protocol.
    """
    spec = param.midi
    if spec.kind == "cc":
        # ── 14 BITS, IF THE PARAMETER DECLARED THEM ──────────────────────
        #
        # The fractional LSB goes out FIRST and refines the CC that follows
        # it. Only a parameter carrying `bits: 14` and an `lsb_cc` gets here;
        # the loader refuses the declaration without the prefix, because the
        # failure would be silent — the top seven bits would go out alone and
        # look exactly like a control that worked, at 1/128 of the resolution
        # the panel was drawing.
        #
        # THE CHANNEL IS NOT PASSED because `fine_control` is channel-1 only:
        # `ccFracIM48` is a channel-1 mechanism and the six macros are
        # channel-1 controls. A 14-bit poke does not exist.
        if param.bits == 14:
            return haken.fine_control(spec.cc, value, lsb_cc=spec.lsb_cc)
        return [haken.control(spec.cc, value, channel=spec.channel - 1)]

    if spec.kind == "poke":
        return haken.poke(haken.Stream(spec.stream), spec.poke_id, value)

    raise ValueError(f"{param.id}: unsupported midi kind {spec.kind!r}")


class RecallGate:
    """Open or shut. Shut means nothing may go on the wire.

    A two-line class rather than a boolean because the boolean is the single
    most safety-critical piece of state in the system, and one written as
    `self._recalling` next to thirteen other flags is one that gets cleared by
    the wrong path. Here there is one way in and one way out, and the engine's
    backstop task addresses it by name.
    """

    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        """A recall has gone out. A SECOND ONE RE-CLOSES rather than being
        refused: changing your mind about which preset you want must stay
        possible, and the engine re-arms the backstop with it."""
        self.closed = True

    def open(self) -> None:
        self.closed = False


class OutboundHold:
    """Held or released. Held means WE are not talking; the device still is.

    A SECOND GATE, DELIBERATELY NOT THE FIRST ONE. `RecallGate` is the
    instrument-safety mechanism — the one that keeps this app from making the
    Osmose "go insane and require a reboot" — and it is opened by the arrival
    of a dump. Anything that borrowed it would be released by a dump landing,
    which is not what "the remote control has the instrument" means, and it
    would put a person's request and a safety invariant on one flag where the
    wrong path clearing it is a silent hazard rather than a visible bug.

    So: two objects, both consulted, neither able to release the other. This
    one is held by the control socket's `yield` and `offline` modes and by
    `midi.pause` — which are the same mechanism with two doors, settled by
    writing them (§9.1 of the design).

    WHAT IT DOES NOT DO IS DROP ANYTHING. `Driver.tick` keeps its queue while
    held, so `midi.resume` releases what was already queued rather than
    discarding a session's worth of knob movements. The one exception is the
    clock pulse, which drops for the reason it drops through a recall: a clock
    that catches up by firing forty at once is worse than one that missed them.
    """

    def __init__(self) -> None:
        self.held = False

    def hold(self) -> None:
        self.held = True

    def release(self) -> None:
        self.held = False


class Driver:
    """Sends parameter changes to the Osmose. Knows nothing about Qt or time."""

    def __init__(self, router: Router):
        self.router = router
        self.recall_gate = RecallGate()
        #: The remote control's hold. See `OutboundHold` for why it is not the
        #: gate above.
        self.outbound_hold = OutboundHold()

        self._pending: dict[str, tuple[Param, int]] = {}
        self.sent_count = 0
        # A `ccEdState` (ch16 CC 111) has arrived at some point — the only
        # thing the Osmose says unprompted, every ~10.05 s.
        #
        # IT WAS `ping_seen` AND IT WAS WRITTEN AND NEVER READ, while three
        # separate files described the panel's presence mark as being driven by
        # it. What drives that mark is `device.set_seen(...)` from
        # `wiring.py`, with `snapshot.connected` / `event.connected` — PORT
        # PRESENCE — and `models/device.py`'s own first section heading says so
        # four lines above the sentence that contradicted it. The indicator was
        # never wrong on screen; it was right for a reason no document stated.
        # Found by the 2026-08-02 documentation audit.
        #
        # KEPT RATHER THAN DELETED, and the distinction is the reason: "the
        # port is open" and "the instrument has volunteered something" are
        # different facts, and the second is the one that separates a live
        # instrument from a powered hub. Nothing gates on it yet.
        self.heartbeat_seen = False

    # ── May anything go out at all ───────────────────────────────────────

    @property
    def silent(self) -> bool:
        """Nothing may leave, for either of the two reasons it might not.

        ONE READING SITE PER SENDING PATH. The clock master is this file's own
        cautionary tale: its pulse timer is separate from the flush, so
        nothing gating the flush applied to it and it pushed 48 messages a
        second straight through every recall. A second reason to be quiet had
        to arrive as a widening of the ONE question every path already asks,
        not as a second `if` some path would be written without.
        """
        return self.recall_gate.closed or self.outbound_hold.held

    # ── Presence ─────────────────────────────────────────────────────────

    @property
    def connected(self) -> bool:
        """Whether the Haken port is open.

        Port presence, not traffic — see `events.DeviceStatus`.
        """
        transport = self.router.get(HAKEN)
        return transport is not None and transport.is_open

    @property
    def port_name(self) -> str:
        transport = self.router.get(HAKEN)
        return getattr(transport, "port_name", None) or ""

    # ── Queueing ─────────────────────────────────────────────────────────

    def set(self, param: Param, value: int) -> None:
        """Queue a parameter change. Sent on the next flush."""
        value = max(param.lo, min(param.hi, int(value)))
        self._pending[param.id] = (param, value)

    @property
    def pending(self) -> dict[str, tuple[Param, int]]:
        """What is queued, for anything that needs to assert on it."""
        return dict(self._pending)

    def discard(self, ids) -> None:
        """Take these parameters back out of the queue, unsent.

        For a caller that queued something on a moment that has since gone —
        a saved setting's applier, aborted by a recall, whose queued values
        would otherwise go out on the next flush the gate allows, into the
        preset loaded BY THEN. The caller names exactly what it queued; the
        rest of the queue is somebody's finger and is not ours to drop.
        """
        for param_id in ids:
            self._pending.pop(param_id, None)

    def flush_now(self, param: Param, value: int) -> int:
        """Send one change immediately, bypassing coalescing.

        For discrete choices — an FX algorithm, the output stage — where there
        is no stream of intermediate values to collapse and a tick of delay is
        just lag.
        """
        if self.silent:
            # Even a discrete choice waits. Queued, so nothing is lost —
            # which is also what makes `midi.resume` release what was already
            # asked for rather than discarding it.
            self.set(param, value)
            return 0

        value = max(param.lo, min(param.hi, int(value)))
        self._pending.pop(param.id, None)
        sent = self.router.send(HAKEN, messages_for(param, value))
        self.sent_count += sent
        self._trace(param, value)
        return sent

    def tick(self, now: float, collecting: bool = False) -> int:
        """Flush the queue. Returns how many messages went out.

        `now` is taken and not used, deliberately: every `Task.fire` in this
        system is called with the instant of its tick, and a signature that
        opted out would have to be special-cased at the one place a flush is
        registered.
        """
        if self.silent:
            return 0

        if not self._pending:
            return 0

        pending, self._pending = self._pending, {}

        if collecting:
            # HOLD CONFIGURATION POKES WHILE THE DEVICE IS REPORTING ITS STATE.
            # Changing config mid-dump makes the report describe a moment that
            # never existed. Ordinary CCs go out regardless: they cannot corrupt
            # an inbound capture, and stalling a fader for half a second to be
            # tidy is a worse bug than the one it avoids.
            held = {pid: entry for pid, entry in pending.items()
                    if entry[0].midi.kind == "poke"}
            pending = {pid: entry for pid, entry in pending.items()
                       if entry[0].midi.kind != "poke"}
            self._pending.update(held)

        total = 0
        for param, value in pending.values():
            try:
                messages = messages_for(param, value)
            except ValueError as exc:
                log.error("%s", exc)
                continue
            total += self.router.send(HAKEN, messages)
            self._trace(param, value)

        self.sent_count += total
        return total

    # ── Straight to the wire ─────────────────────────────────────────────

    def send(self, messages, *, honour_hold: bool = True) -> int:
        """Put messages on the Haken port, subject to the gate.

        THE GATE IS HERE AND NOT AT THE CALL SITES. The clock master is the
        cautionary tale: its pulse timer is its own — 2 ms where the flush is
        16 — so nothing gating the flush path applied to it, and it pushed 48
        messages a second straight through every recall. It gates itself as
        well, because a pulse held is a pulse that must be DROPPED rather than
        queued; but it cannot be the only thing standing between this
        instrument and a reboot.

        `honour_hold=False` is the ONE exemption, and it is narrower than
        `select_preset`'s: `RecallGate` still applies unconditionally — that
        is hardware safety and no caller gets to opt out of it — but
        `OutboundHold` does not, because the caller asking for it IS the
        remote sender `OutboundHold` exists to let through. Found live,
        2026-08-05: `midi.send`'s own `yield` claim closed `OutboundHold` and
        then `Engine.send_raw()` asked the SAME gate whether ITS OWN traffic
        could go out — a proxied recall closed the hold and then silently ate
        every message it sent afterwards. `Engine.send_raw` is the only
        caller that passes `honour_hold=False`.
        """
        if self.recall_gate.closed:
            return 0
        if honour_hold and self.outbound_hold.held:
            return 0
        sent = self.router.send(HAKEN, messages)
        self.sent_count += sent
        return sent

    def read(self, param: Param) -> bool:
        """Ask the device what one parameter currently holds. Two messages.

        THE ONE ADDITION TO v1's SENDING BEHAVIOUR, and it is here rather than
        in `wire/` because it must sit behind the gate. A read is the first
        thing this design transmits that is neither a dump request nor a user
        value, and it gets no exemption for being small: NOTHING MAY BE
        TRANSMITTED WHILE A PRESET CHANGE IS UNDERWAY.

        It sends a single channel-2 control change carrying
        `haken.RELATIVE_NO_CHANGE` and expects the device to answer on channel 1
        with the absolute value. The 64 is named in `wire/haken.py` and nowhere
        else, because its neighbour is not an inert alternative: a delta of **0
        WRITES**, measured moving EQ tilt from 64 to 0.

        Returns False, and sends nothing, when the gate is shut, the port is
        gone, or the parameter has no channel-1 form at all — the ten stream-20
        pokes are not readable and never will be. IT DOES NOT QUEUE: a read is
        not a value to be coalesced, and one that waited out a recall would be
        answering a question about the preset before. The caller is the sweep,
        which simply tries again on its next period.
        """
        spec = param.midi
        if spec.kind != "cc" or spec.cc is None:
            return False
        # Through `send`, so the gate is consulted in the one place it lives.
        if not self.send([haken.read_request(spec.cc)]):
            return False
        if wire.isEnabledFor(logging.DEBUG):
            wire.debug("read ch%-2d #%-3d      %s", haken.CH_RELATIVE + 1,
                       spec.cc, param.id)
        return True

    def select_preset(self, bank: int, program: int) -> int:
        """Recall a preset: bank select then program change, on channel 1.

        Sent immediately rather than coalesced — there are no intermediate
        values to collapse, and a preset change is not something to delay.

        IT GOES OUT THROUGH A CLOSED GATE, which is the one exception and the
        reason `send` is not used here. A second recall while the first is still
        loading is a person changing their mind, and refusing it would leave the
        panel showing a preset the user has already moved on from for up to
        three seconds. The device tolerates the recall itself; what it does not
        tolerate is *other* traffic during one.

        THE OUTBOUND HOLD IS NOT THAT EXCEPTION. Changing your mind mid-recall
        is a person at the panel; a remote client holding `yield` has said the
        panel is not the one driving, and a preset change is the loudest thing
        this app can send. So the gate's exemption is written out at the ONE
        place it applies and the hold is asked separately, rather than both
        being folded into `silent` and the exemption becoming invisible.
        """
        if self.outbound_hold.held:
            return 0
        sent = self.router.send(HAKEN, haken.select_preset(bank, program))
        self.sent_count += sent
        # Silence starts the instant the recall leaves.
        self.recall_gate.close()
        return sent

    def open_gate(self) -> None:
        """The device has finished talking, so the preset change is over."""
        self.recall_gate.open()

    def enable_change_reports(self) -> bool:
        """Ask the device to announce its own changes.

        `ConfigToMidi` (stream 20, id 59) is the header's flag for emitting the
        configuration whenever it changes, and it does exactly that: change the
        preset on the front panel and a full dump arrives unasked, terminated by
        bank-select + program-change reporting which preset loaded. This is what
        makes the surface able to follow the hardware; without it the Osmose is
        silent about front-panel changes and the UI goes stale with no way to
        know.

        The setting does not survive a power cycle, so it is re-sent on connect.
        """
        if not self.connected or self.outbound_hold.held:
            return False
        self.router.send(HAKEN, haken.mat_poke(haken.Mat.CONFIG_TO_MIDI, 1))
        return True

    def request_dump(self) -> None:
        """Ask for a full configuration dump.

        THE COLLECTION IS OPENED BY THE CALLER, BEFORE THIS. `ccTask` is one
        message and the ~620 that answer it start arriving immediately, so
        anything that opened the capture afterwards would miss the head of its
        own answer.
        """
        if self.outbound_hold.held:
            return
        self.router.send(HAKEN, [haken.request_config_dump()])

    # ── The wire log ─────────────────────────────────────────────────────

    def _trace(self, param: Param, value: int) -> None:
        """Every message that went on the wire — `--verbose-midi` only.

        On its own logger, held at INFO by `log.setup()` so it does NOT come
        along with `--log debug`. A dump is ~620 messages: asking for debug in
        order to find out why the panel lagged behind a preset change would
        otherwise be answered with six hundred lines of MIDI around about eight
        lines of reasoning.
        """
        if not wire.isEnabledFor(logging.DEBUG):
            return
        spec = param.midi
        if spec.kind == "cc":
            detail = f"cc   ch{spec.channel:<2} #{spec.cc:<3}"
        else:
            detail = f"poke s{spec.stream} id {spec.poke_id:<3}"
        wire.debug("%s = %-3d  %s", detail, value, param.id)


# ── The wiring, as a factory ─────────────────────────────────────────────────

def build_ring(megabytes: float = 0):
    """A MIDI ring buffer, or None if the budget is zero.

    HERE RATHER THAN IN THE SHELL, and the reason is `tests/test_layering.py`:
    `osmose/qt/` may not import `osmose.wire`, because it wants an instrument
    and not a protocol. The shell needs to CREATE a ring — it owns the command
    line, and `--ring-mb 0` is how somebody turns it off — so the factory has
    to sit at the same boundary `build_router` does.

    `RING_MEGABYTES` is re-exported above for the same reason and no other:
    `--ring-mb`'s default has to be printable in `--help`, and the number has
    ONE home, in `wire/ring.py`, where the arithmetic that justifies it is.
    Two homes for one number is the shape `Modal.inset` exists to avoid.
    """
    if not megabytes:
        return None
    from ..wire.ring import Ring

    return Ring(megabytes=megabytes)


def ring_dump_dir():
    """Where a ring dump is written. Re-exported for the same reason as
    `RING_MEGABYTES`: the shell says so in its banner and may not import
    `osmose.wire` to find out."""
    from ..wire.ring import dump_dir

    return dump_dir()


def build_router(serial_device: str | None = None, *,
                 offline: bool = False, ring=None,
                 proxy_tcp: tuple[str, int] | None = None,
                 proxy_socket: str | None = None,
                 proxy_token: str | None = None) -> Router:
    """A router wired for the Osmose, plus optional GPIO serial MIDI.

    `proxy_tcp`/`proxy_socket` are the MIDI proxy — docs/superpowers/specs/archive/
    2026-08-05-midi-proxy-design.md — an ALTERNATIVE to local hardware, not
    an addition to it: at most one of `proxy_tcp`, `proxy_socket` may be
    given, and neither combines with `serial_device`. The HAKEN port is
    wired to a `ProxyTransport` reaching a REMOTE app's control socket
    instead of `UsbTransport` reaching local hardware; the play port is
    deliberately left unwired for this first rung (see `ProxyTransport`'s
    own docstring on `port_label`). Connecting is SYNCHRONOUS and can
    raise `wire.proxy_transport.ProxyError` — the caller decides what a
    failed proxy connection means for startup, the same way it already
    decides what a missing serial device means.

    Carried from v1's `device/osmose.py:362`, and kept HERE rather than in the
    Qt shell for one reason: §7 says "`core/engine.py` is the only object the Qt
    layer constructs", and an `Engine` takes a `Router`. Naming the two
    transports from the shell would put `osmose.wire` in the shell's import
    budget, which is a wider grant than the shell needs — it wants an
    instrument, not a protocol.

    `offline` is `--no-midi`: a router with NO TRANSPORTS, rather than a fake
    instrument. A always-open echo transport would read as connected, so the
    engine would greet it, ask it for a dump, and then warn twice every
    twenty-odd seconds for the rest of the session when nothing answered.
    Nothing is on the wire because there is no wire, which is what the flag
    means.

    `ring` is a `wire.ring.Ring` or None, and it is handed to EVERY transport:
    both Osmose ports and the GPIO DIN port if there is one. One ring across
    all of them is deliberate — the whole value is in the interleaving, and
    three separate recordings could not say what we were sending on the Haken
    port while the keybed was talking on the other.

    THE PROXY PATH DOES NOT FEED `ring`. The real record of every byte
    already exists — on the REMOTE app's own ring, which `midi.subscribe`
    is reading from — and a second, local ring recording the same bytes a
    second time is not built here. `kill -USR1` on the Pi remains the one
    place to pull a dump from a proxied session.

    The imports are deferred so that importing this module does not drag in
    rtmidi: `tests` builds a `Driver` against fakes several hundred times and
    none of it wants a MIDI backend.
    """
    router = Router()
    if proxy_tcp is not None or proxy_socket is not None:
        assert not (proxy_tcp and proxy_socket), \
            "proxy_tcp and proxy_socket are alternatives, not both"
        from ..wire import proxy_transport
        from ..wire.ports import OSMOSE_HAKEN

        if proxy_tcp is not None:
            host, port = proxy_tcp
            transport = proxy_transport.connect_tcp(
                host, port, token=proxy_token, port_label=OSMOSE_HAKEN.label)
        else:
            transport = proxy_transport.connect_unix(
                proxy_socket, port_label=OSMOSE_HAKEN.label)
        router.add(HAKEN, transport)
        return router
    if offline:
        return router

    from ..wire.backend_usb import UsbTransport
    from ..wire.ports import OSMOSE_HAKEN, OSMOSE_KEYS

    router.add(HAKEN, UsbTransport(OSMOSE_HAKEN, ring=ring))
    # The keyboard's own port, LISTEN-ONLY — no output handle at all, so
    # "nothing transmits there" is a property of the object rather than a rule
    # anyone has to remember.
    #
    # PARSED as of the velocity work, and it used to be `discard=True`. This is
    # the only port carrying real strike velocity — the Haken port fixes it at
    # 127 in all 303 committed note-ons — so the engine routes it to
    # `Keyboard.strike`, the velocity donor, and never to the voice decode.
    # `wire/ports.py` records the trade both ways.
    #
    # ...AND THE RING WOULD SEE IT EITHER WAY, which is worth keeping now that
    # the flag is gone. The ring records bytes at the TRANSPORT, below whatever
    # the app decides to parse — so a dump holds this port whether or not
    # anything upstream wanted it. That matters more than it sounds: nobody
    # knows which port an Osmose would speak on as it died, and a ring watching
    # only the port we happen to decode could not answer the question it exists
    # for.
    #
    # NOTE-ONS ALONE COME UP FROM IT: `Keyboard.strike` is the port's one
    # reader, and that is all it reads.
    router.add(KEYS, UsbTransport(OSMOSE_KEYS, listen_only=True, ring=ring,
                                  wants=0x90))

    if serial_device:
        from ..wire.backend_serial import SerialTransport

        router.add("din", SerialTransport(serial_device, ring=ring))

    return router
