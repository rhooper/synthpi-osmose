################################################################################
# backend_serial.py — MIDI over the Pi's GPIO UART.
#
# The baud rate looks wrong and is not. `dtoverlay=midi-uart0` installs a fake
# UART clock scaled by 38400/31250, so asking for 38400 puts exactly 31250 on
# the wire. Requesting 31250 directly would need termios2/BOTHER, because
# Linux's tty layer only exposes standard speeds — which is the whole reason
# the overlay exists.
#
# Also required on a Pi 4, in /boot/config.txt:
#     enable_uart=1
#     dtoverlay=disable-bt      # Bluetooth otherwise owns ttyAMA0
#     dtoverlay=midi-uart0
# and the serial console removed from cmdline.txt. Always PL011 (ttyAMA0),
# never the mini-UART, whose clock follows the VPU core frequency.
#
# No ttymidi daemon: pyserial plus mido's incremental parser is about thirty
# lines, stays inside this process, and has fewer moving parts for one port.
################################################################################

import mido

from ..log import logger
from .ring import Ring

log = logger("midi")

# The overlay's scaled clock means this figure yields 31250 baud on the wire.
MIDI_BAUD_VIA_OVERLAY = 38400
MIDI_BAUD_TRUE = 31250


def available() -> bool:
    try:
        import serial  # noqa: F401
    except ImportError:
        return False
    return True


class SerialTransport:
    """MIDI in/out on a serial device."""

    def __init__(self, device: str = "/dev/ttyAMA0",
                 baud: int = MIDI_BAUD_VIA_OVERLAY, label: str = "DIN",
                 ring: Ring | None = None):
        self.device = device
        self.baud = baud
        self.label = label
        self._port = None
        self._parser = mido.Parser()
        self.last_error: str | None = None
        # RECORDED PER PARSED MESSAGE, NOT PER READ, and that is forced rather
        # than chosen: a serial line delivers ARBITRARY CHUNKS — a read can end
        # in the middle of a message and the next one carry the rest — so what
        # arrives is not message-aligned and one read may not be a whole
        # anything. `message.bytes()` is the parser's reassembly, which is what
        # a ring reader can make sense of, and it is the one place the ring
        # stores something other than the bytes that crossed the wire. The USB
        # ports have no such problem and record the wire bytes themselves.
        self._ring = ring.port(label) if ring is not None else None

    @property
    def is_open(self) -> bool:
        return self._port is not None

    def open(self) -> bool:
        if self.is_open:
            return True
        if not available():
            self.last_error = "pyserial is not installed"
            return False

        import serial

        try:
            self._port = serial.Serial(self.device, baudrate=self.baud, timeout=0)
        except Exception as exc:            # missing device, busy, no permission
            self.last_error = str(exc)
            self._port = None
            return False

        self.last_error = None
        log.info("opened %s at %s (%s on the wire)",
                 self.device, self.baud, MIDI_BAUD_TRUE)
        return True

    def close(self) -> None:
        try:
            if self._port is not None:
                self._port.close()
        except Exception:
            pass
        self._port = None

    def send(self, message: mido.Message) -> None:
        if self._port is None:
            return
        raw = message.bytes()
        try:
            self._port.write(bytes(raw))
        except Exception as exc:
            self.last_error = str(exc)
            self.close()
            return
        if self._ring is not None:
            self._ring.outbound(raw)

    def poll(self) -> list[mido.Message]:
        if self._port is None:
            return []
        try:
            waiting = self._port.in_waiting
            if waiting:
                # Feed the parser rather than decoding here: MIDI on a serial
                # line arrives in arbitrary chunks, and running status means a
                # message can omit its own status byte.
                self._parser.feed(self._port.read(waiting))
        except Exception as exc:
            self.last_error = str(exc)
            self.close()
            return []
        received = list(self._parser)
        if self._ring is not None:
            for message in received:
                self._ring.inbound(message.bytes())
        return received
