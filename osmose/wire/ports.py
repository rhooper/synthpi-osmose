################################################################################
# ports.py — finding the right MIDI port, and noticing when it comes and goes.
#
# Ports are matched by NAME, never by index: indices shift whenever anything is
# plugged or unplugged, so an index cached at startup silently starts pointing
# at a different device.
#
# The Osmose makes this harder than usual, because the two ports it exposes are
# named differently on different platforms (measured, not assumed):
#
#   macOS   'Osmose Play'          'Osmose Haken'
#   macOS   'Osmose Port 1'        'Osmose Port 2'
#   Linux   'Osmose:Osmose  20:0'  'Osmose:Osmose  20:1'
#
# On Linux both ports carry the same name and are told apart only by the
# trailing ALSA `client:port`. The client number (20 here) is itself unstable
# across re-enumeration, so the only durable discriminator is the sub-port
# index. Port 1 is the Haken port — what Expressive E's documentation calls
# "Port 2" — and is the one connected to the sound engine.
################################################################################

import re
from dataclasses import dataclass

# Matches the ALSA suffix, e.g. "... 20:1" -> client 20, port 1.
_ALSA_SUFFIX = re.compile(r"(\d+):(\d+)\s*$")


def alsa_subport(port_name: str) -> int | None:
    """The ALSA sub-port index, or None if this name has no ALSA suffix."""
    match = _ALSA_SUFFIX.search(port_name)
    return int(match.group(2)) if match else None


@dataclass(frozen=True)
class PortSpec:
    """How to recognise a port across platforms.

    `prefer` wins outright when some port carries it — that is the macOS case,
    where the name is unambiguous. Otherwise `contains` narrows to the device
    and `subport` picks between its identically-named ports, which is the Linux
    case.
    """

    contains: str
    prefer: str | tuple[str, ...] | None = None
    subport: int | None = None
    label: str = ""

    def match(self, names: list[str]) -> str | None:
        """The best matching port name, or None."""
        wanted = (self.prefer,) if isinstance(self.prefer, str) else (self.prefer or ())
        for want in wanted:
            for name in names:
                if want.lower() in name.lower():
                    return name

        candidates = [n for n in names if self.contains.lower() in n.lower()]
        if not candidates:
            return None

        if self.subport is not None:
            for name in candidates:
                if alsa_subport(name) == self.subport:
                    return name
            # Named like the device but with no ALSA suffix to disambiguate.
            # Guessing which of several identical names is the right one would
            # send control data to the keyboard port, so refuse instead.
            if len(candidates) > 1:
                return None

        return candidates[0]


# ══ THE TWO PORTS ARE TWO DIFFERENT THINGS ═══════════════════════════════════
#
# Not two views of one instrument — which is how this project read them for
# most of its life, and every correction since has been a consequence of that.
# Measured 2026-08-02, firmware 10.52, `usb haken mode` = 2/3 note & matrix,
# from four captures of somebody playing and from notes injected deliberately:
#
#                        HAKEN  (ALSA 28:1)          PLAY  (ALSA 28:0)
#   configuration        yes — the whole protocol    none
#   engine accepts in    YES, on channel 1           NO — silent, both modes
#   keybed out           ch 2-13, velocity 127 fixed ch 2-16 or ch 1, real vel
#   ccFracXYZ (cc 87)    yes — 14-bit expression     NEVER
#   idles                ch16 cc111 every 10.05s     absolutely nothing
#
# THE HAKEN PORT CARRIES EXPRESSION AND THE PLAY PORT CARRIES VELOCITY, and
# neither is a superset. `classic MIDI` on the play port is plain MIDI 1.0 with
# no control change of any kind, so the Y dimension and the pressure fraction
# do not exist there at all.
#
# **THE ENGINE LISTENS ON THE HAKEN PORT AND NOWHERE ELSE.** A plain channel-1
# note-on sent there sounds, and is echoed back as a full MPE gesture on a
# member channel the engine allocates — channels 5..16 have been seen, which is
# ABOVE anything the keybed sends. The same note on the play port does nothing
# and says nothing. So the play port is the keybed's OUTPUT and the Haken port
# is the instrument's INPUT, and the setting's own name has been saying so all
# along: *note & matrix*.
#
# The Osmose's sound-engine port. Everything this app sends goes here; port 0
# is the keyboard's output and does not reach the EaganMatrix at all.
OSMOSE_HAKEN = PortSpec(
    contains="Osmose",
    prefer=("Haken", "Port 2"),
    subport=1,
    label="Osmose Haken",
)

# The keyboard's own output. Opened LISTEN-ONLY: nothing is ever sent here —
# `UsbTransport(listen_only=True)` has no output handle at all, so that is
# structural rather than a convention somebody has to remember. (And the play
# port does not take MIDI in anyway — measured, four notes and silence.)
#
# IT IS PARSED NOW, since the voice lane began drawing strike heights off
# real velocity — `discard=True` came off. What the flag's trade bought and
# cost is now inverted and still worth stating:
#
#   what parsing costs   one mido.Message per play-port event — ~270/s while
#                        playing hard (measured off keyboard-mpe-play, 7,577
#                        messages in 28 s), a few per 16 ms tick, each of
#                        which `Keyboard.strike` dismisses with one type test
#                        unless it is a note-on.
#   what it buys         the only real velocity this instrument produces
#                        (5..127, ~40 distinct values). The Haken port sends
#                        127 for every note ever recorded off it.
#
# The two ports' notes arriving twice for one keypress is settled in
# `core/engine.py`: this port feeds `Keyboard.strike`, the velocity donor, and
# NEVER the voice decode, because a play-port note-on describes a keypress
# the Haken stream also describes.
#
# `prefer` is what names it on macOS; on Linux both ports are literally
# "Osmose:Osmose  20:N" and the sub-port index is the only discriminator, which
# is why PortSpec has one.
OSMOSE_KEYS = PortSpec(
    contains="Osmose",
    prefer=("Play", "Port 1"),
    subport=0,
    label="Osmose Play",
)


class PortWatcher:
    """Notices ports appearing and disappearing.

    RtMidi has no hotplug notification of any kind, so this polls. The caller
    decides how often; once or twice a second is plenty for a control surface,
    and enumerating ports is cheap.
    """

    def __init__(self, spec: PortSpec):
        self.spec = spec
        self._last: str | None = None

    def check(self, names: list[str]) -> tuple[str | None, bool]:
        """Return (matching port name or None, whether it changed since last call)."""
        found = self.spec.match(names)
        changed = found != self._last
        self._last = found
        return found, changed

    @property
    def current(self) -> str | None:
        return self._last
