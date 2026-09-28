################################################################################
# router.py — the last gate before anything reaches the wire.
#
# Two rules are enforced here rather than at the call site, because "remember
# not to send that" is not a safety mechanism:
#
#   1. CC 117 and CC 114 are never transmitted — `FORBIDDEN_OUTBOUND`, with
#      the reason on each. 117 is reported to silently disable `haken local
#      control` the moment it arrives on the Haken port; the failure mode is a
#      keyboard that stops making sound with nothing on screen to explain it.
#      114 is `cc_txUsg_rxDis`: received by the DSP it switches the instrument
#      into a utility sensor-display mode, so the processing-usage number this
#      project READS is read-only by construction and a naive echo of received
#      traffic would be a mode switch.
#
#   2. Channels 15 and 16 are never forwarded between transports. Expressive E
#      state plainly: "Filter out all messages on MIDI channel 15 & 16." That
#      is Haken Editor traffic. Note this applies to FORWARDING only — this
#      app deliberately sends its own configuration pokes on channel 16, and
#      those originate here rather than being passed through.
#
# The router knows about transports and nothing about the Osmose; device
# semantics live in device/osmose.py.
################################################################################

from collections.abc import Callable, Iterable

import mido

from ..log import logger
from .haken import CC
from .transport import Transport

log = logger("midi")

Listener = Callable[[mido.Message, str], None]

#: CC numbers that must never leave, whatever asked for them, with the reason
#: each is refused — the reason is logged, because a silent refusal and a dead
#: control look identical from the front.
#:
#: 117 — reported to silently disable `haken local control` when it arrives on
#: the Haken port (behavioural, about the instrument; see `haken.MACRO_46_88`).
#:
#: 114 — `cc_txUsg_rxDis` is ONE NUMBER WITH TWO MEANINGS BY DIRECTION:
#: transmitted by the DSP it is processing usage (which the header bar reads),
#: received by it it SWITCHES THE INSTRUMENT into a utility sensor-display
#: mode (HakenMidi.h:901-908). So the number this project reads is read-only
#: by construction, and an echo or a naive thru would be a mode switch. Both
#: are blocked on EVERY channel, the 117 precedent — which makes the ch1
#: macros m43/m85 (114) and m46/m88 (117) unwritable through the router, a
#: cost already accepted and documented for 117.
FORBIDDEN_OUTBOUND: dict[int, str] = {
    int(CC.TX_USAGE): "rx side is a sensor-display mode switch",
    int(CC.MACRO_46_88): "reported to silently disable local control",
}


def is_forbidden_outbound(message: mido.Message) -> bool:
    """True for anything that must never leave, whatever asked for it.

    Tests the TYPE first, so a system message is not asked for a `.control` it
    has not got — reachable since 2026-08-03, when the ports stopped
    filtering and `forward()` became a path a clock could travel.
    """
    return (message.type == "control_change"
            and message.control in FORBIDDEN_OUTBOUND)


def is_editor_channel(message: mido.Message) -> bool:
    """True for channel 15/16 traffic, which must not be forwarded.

    A SYSTEM MESSAGE IS NOT ON A CHANNEL AND SO IS NOT EDITOR TRAFFIC — the
    `getattr` answers None for one and None is not in the tuple, which is the
    right answer and, since the ports stopped filtering, a real one rather
    than a defensive default. Whether a thru mode should forward a clock is a
    question for the thru mode; this rule is about Expressive E's instruction
    to drop channels 15 and 16, and a clock is not on either.
    """
    return getattr(message, "channel", None) in (14, 15)


class Router:
    """Owns the transports, and is the only thing that writes to them."""

    def __init__(self) -> None:
        self._transports: dict[str, Transport] = {}
        self._listeners: list[Listener] = []
        self.blocked_count = 0
        self._warned: set[int] = set()

    # ── Wiring ───────────────────────────────────────────────────────────

    def add(self, key: str, transport: Transport) -> None:
        self._transports[key] = transport

    def get(self, key: str) -> Transport | None:
        return self._transports.get(key)

    def subscribe(self, listener: Listener) -> None:
        """Called with (message, transport key) for everything received."""
        self._listeners.append(listener)

    @property
    def transports(self) -> dict[str, Transport]:
        return dict(self._transports)

    def open_all(self) -> None:
        for transport in self._transports.values():
            transport.open()

    def close_all(self) -> None:
        for transport in self._transports.values():
            transport.close()

    # ── Sending ──────────────────────────────────────────────────────────

    def send(self, key: str, messages: Iterable[mido.Message]) -> int:
        """Send to one transport. Returns how many actually went out."""
        transport = self._transports.get(key)
        if transport is None or not transport.is_open:
            return 0

        sent = 0
        for message in messages:
            if is_forbidden_outbound(message):
                self._block(message)
                continue
            transport.send(message)
            sent += 1
        return sent

    def _block(self, message: mido.Message) -> None:
        self.blocked_count += 1
        # Once PER CC, not once ever: the two refusals have different reasons,
        # and a 114 swallowed under a warning that named 117 would send whoever
        # reads the log looking at the wrong hazard.
        if message.control not in self._warned:
            self._warned.add(message.control)
            log.warning("refused to send CC %d — %s", message.control,
                        FORBIDDEN_OUTBOUND[message.control])

    # ── Receiving ────────────────────────────────────────────────────────

    def poll(self) -> list[tuple[mido.Message, str]]:
        """Drain every transport and fan out to listeners."""
        received: list[tuple[mido.Message, str]] = []
        for key, transport in self._transports.items():
            for message in transport.poll():
                received.append((message, key))

        for message, key in received:
            for listener in self._listeners:
                listener(message, key)
        return received

    # ── Forwarding (not used yet; see docs/DEFERRED.md) ──────────────────

    def forward(self, source_key: str, dest_key: str,
                messages: Iterable[mido.Message]) -> int:
        """Pass traffic TO `dest_key`, applying the filters above.

        Nothing calls this yet — the Pi is a leaf controller. It exists so that
        when thru is added, the filtering is already in the one place that
        cannot be bypassed.

        `source_key` IS NEVER READ, and it is kept deliberately rather than
        dropped. The docstring said "between transports", which is what a
        reader would take it to mean and is not what the body does — the
        parameter is the thru mode's own eventual need (a rule that depends on
        WHERE a message came from, which is the only kind of rule a thru mode
        has) and today it is a promise rather than a mechanism. Flagged by
        the 2026-08-02 documentation audit as latent, because nothing calls
        it, and a future thru mode would otherwise inherit a parameter that
        has never meant anything.
        """
        forwardable = [m for m in messages
                       if not is_editor_channel(m) and not is_forbidden_outbound(m)]
        return self.send(dest_key, forwardable)
