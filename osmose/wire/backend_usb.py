################################################################################
# backend_usb.py — USB MIDI over python-rtmidi.
#
# The Osmose is class-compliant and needs no driver. It exposes two ports; only
# the Haken one reaches the sound engine (see ports.py for why identifying it
# is fiddlier than it looks).
#
# rtmidi is imported lazily so the rest of the app — and the whole test suite —
# works on a machine without it.
################################################################################

import mido

from ..log import logger
from .ports import PortSpec, PortWatcher
from .ring import Ring

log = logger("midi")


def available() -> bool:
    try:
        import rtmidi  # noqa: F401
    except ImportError:
        return False
    return True


def _rtmidi():
    import rtmidi

    return rtmidi


# Status bytes that mean a human is touching the instrument. Deliberately NOT
# every message: a config dump is hundreds of channel-16 CCs and poly key
# pressures, and the surface asks for one every ten seconds while idle, so
# "any traffic" would mean the panel never dims.
#
# 0xA0 is the awkward one. Poly key pressure IS how a keyboard reports per-note
# aftertouch — and it is also the carrier the Haken protocol uses for bulk
# data, as `sData` on channel 16. Same status nibble, opposite meaning, so the
# CHANNEL is what separates them.
_PERFORMANCE_STATUS = {0x80, 0x90, 0xD0, 0xE0}
_HAKEN_DATA_CHANNEL = 15        # channel 16, one-based


def is_performance(status: int) -> bool:
    """True for a message that means somebody is playing.

    SYSTEM STATUS IS REFUSED FIRST, AND EXPLICITLY. Since the port stopped
    filtering, 0xF0..0xFF reach here — and `status & 0x0F` on one of those is
    not a channel, it is the bottom nibble of a system message (8 for a clock,
    14 for an active sense). The old two lines happened to answer False for
    every one of them, because `0xF8 & 0xF0` is 0xF0 and that is neither in
    the set nor equal to 0xA0. Correct by arithmetic and silent about it,
    which is exactly the kind of accident this whole change is undoing: a
    clock train is not a keypress, and the code should say so rather than
    work out to it.
    """
    if status >= 0xF0:
        return False
    kind, channel = status & 0xF0, status & 0x0F
    if kind in _PERFORMANCE_STATUS:
        return True
    return kind == 0xA0 and channel != _HAKEN_DATA_CHANNEL


class UsbTransport:
    """One rtmidi input and one output, tracking the same named port."""

    def __init__(self, spec: PortSpec, listen_only: bool = False,
                 discard: bool = False, ring: Ring | None = None,
                 wants: int | None = None):
        self.spec = spec
        self.label = spec.label or spec.contains
        # ── THE RING SITS BELOW THE DECISION NOT TO DECODE ────────────────
        #
        # Bound here, once, so the hot path holds a `Port` with its two flag
        # bytes already resolved rather than looking a name up per message. It
        # is recorded BEFORE the `discard` branch below, which is the whole
        # reason it is at this level: the keyboard port is drained without
        # parsing and the ring must still see its bytes, because "what was on
        # the wire" cannot depend on what anything upstream is interested in.
        self._ring = ring.port(self.label) if ring is not None else None
        self._watcher = PortWatcher(spec)
        self._out = None
        self._in = None
        self._port_name: str | None = None
        self.last_error: str | None = None
        # LISTEN-ONLY opens no output handle at all, so `send` cannot reach the
        # wire even if something calls it. That is the point: this is how the
        # keyboard port is opened, and the Osmose "goes insane and requires a
        # reboot" if it receives MIDI at the wrong moment — so "nothing sends
        # there" has to be a property of the object, not a rule to remember.
        self.listen_only = listen_only
        # DISCARD drains without parsing and returns nothing. The keyboard is a
        # firehose — an MPE note carries continuous pitch, pressure and slide on
        # its own channel — and the only question being asked of it is "did
        # anything arrive". Building a mido.Message per event to answer that,
        # and fanning every one of them out to listeners that immediately drop
        # them, is work with no reader.
        self.discard = discard
        #: The one status nibble anything above this port reads (0x90, say), or
        #: None for all of it. Counted and RECORDED either way; what is skipped
        #: is building a message object nobody looks at — on the play port that
        #: was over half of everything parsed while the owner played a chord
        #: (2026-12-03), and parsing is the dearest step on the way in.
        self.wants = wants
        self.received = 0
        # Messages that mean SOMEBODY IS PLAYING, counted apart from the rest.
        # The surface uses this to decide it is not idle, and the distinction is
        # load-bearing: a config dump is hundreds of channel-16 CCs and poly
        # pressures, the idle poll asks for one every ten seconds, so a counter
        # that took all traffic as activity would mean the panel never dimmed at
        # all. Counting by TYPE rather than by PORT also means it does not
        # matter which of the Osmose's two ports the keyboard turns out to use.
        self.performance = 0

    # ── Connection ───────────────────────────────────────────────────────

    @property
    def is_open(self) -> bool:
        return self._in is not None if self.listen_only else self._out is not None

    @property
    def port_name(self) -> str | None:
        return self._port_name

    def port_names(self) -> list[str]:
        """Every output port currently visible. Empty if rtmidi is missing."""
        if not available():
            return []
        try:
            probe = _rtmidi().MidiOut()
            try:
                return list(probe.get_ports())
            finally:
                probe.delete()
        except Exception as exc:            # a broken ALSA sequencer, say
            self.last_error = str(exc)
            return []

    def open(self) -> bool:
        if self.is_open:
            return True
        if not available():
            self.last_error = "python-rtmidi is not installed"
            return False

        names = self.port_names()
        found, _ = self._watcher.check(names)
        if found is None:
            self.last_error = f"no port matching {self.spec.label or self.spec.contains}"
            return False

        try:
            rtmidi = _rtmidi()
            index = names.index(found)

            if not self.listen_only:
                self._out = rtmidi.MidiOut()
                self._out.open_port(index, name="osmose-surface")

            # The input port list can differ from the output list, so match by
            # name again rather than reusing the output index.
            self._in = rtmidi.MidiIn()
            in_names = list(self._in.get_ports())
            in_found = self.spec.match(in_names)
            if in_found is not None:
                self._in.open_port(in_names.index(in_found), name="osmose-surface")
                # ── NOTHING IS IGNORED, AS OF 2026-08-03 ──────────────────
                #
                # This read `ignore_types(sysex=True, timing=True,
                # active_sense=True)` for the whole life of the project, on
                # the reasonable-sounding grounds that we want CCs and the
                # channel-16 stream and active sensing is noise. The cost was
                # that THIS PROJECT HAD NEVER SEEN A SYSEX FROM THIS
                # INSTRUMENT AND COULD NOT CLAIM IT SENDS NONE — the same
                # shape as the realtime finding that is already written down:
                # *the absence of a clock from the corpus was a property of
                # the recorder and not of the instrument.*
                #
                # The owner's instruction was "keep all sysexes and time clock
                # messages", and the architecture that makes it safe is not a
                # narrower filter here — it is that the RECORDER RECORDS
                # EVERYTHING AND EACH DECODER DECIDES WHAT IT CARES ABOUT.
                # `wire/transport.py` holds the vocabulary; `Collector` takes
                # channel messages only (a 300 ms active-sensing train would
                # otherwise hold every collection open for ever, since
                # `QUIET_S` is 0.5); `Keyboard.feed` names the eight types it
                # decodes and falls through to `return False`; `decode`
                # branches on `.type` before it ever reads `.channel`; and
                # `is_performance` below refuses system status outright.
                #
                # WHAT IT BUYS is that the MIDI ring now records both, so the
                # 90-second measurement of 2026-08-02 stops being the only
                # evidence there is: a clock that arrived once an hour, or
                # only under a condition nobody reproduced, would show up in a
                # dump taken hours later rather than needing a probe pointed
                # at the right minute.
                self._in.ignore_types(sysex=False, timing=False,
                                      active_sense=False)
            else:
                self._in.delete()
                self._in = None

        except Exception as exc:
            self.last_error = str(exc)
            self.close()
            return False

        self._port_name = found
        self.last_error = None
        log.info("opened %s", found)
        return True

    def close(self) -> None:
        for handle in (self._in, self._out):
            try:
                if handle is not None:
                    handle.close_port()
                    handle.delete()
            except Exception:
                pass
        self._in = self._out = None
        self._port_name = None

    def gone(self) -> bool:
        """True when the port we hold has vanished from the system list."""
        if not self.is_open:
            return False
        return self._port_name not in self.port_names()

    # ── Traffic ──────────────────────────────────────────────────────────

    def send(self, message: mido.Message) -> None:
        if self._out is None:
            return
        raw = message.bytes()
        try:
            self._out.send_message(raw)
        except Exception as exc:
            self.last_error = str(exc)
            self.close()
            return
        # AFTER THE SEND, so the ring records what really left rather than what
        # was attempted — the outbound half is the evidence for the documented
        # crash ("never transmit while a preset change is underway"), and a
        # message the transport threw on is not evidence of anything.
        if self._ring is not None:
            self._ring.outbound(raw)

    def poll(self) -> list[mido.Message]:
        if self._in is None:
            return []
        received: list[mido.Message] = []
        try:
            while True:
                item = self._in.get_message()
                if item is None:
                    break
                data, _delta = item
                self.received += 1
                if self._ring is not None:
                    self._ring.inbound(data)
                if data and is_performance(data[0]):
                    self.performance += 1
                if self.discard:
                    continue            # counted, never parsed — see __init__
                if (self.wants is not None
                        and not (data and data[0] & 0xF0 == self.wants)):
                    continue            # recorded, never parsed — likewise
                try:
                    received.append(mido.Message.from_bytes(data))
                except (ValueError, IndexError):
                    pass                    # a partial or malformed message
        except Exception as exc:
            self.last_error = str(exc)
            self.close()
        return received
