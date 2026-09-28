################################################################################
# clock.py — MIDI clock master for the Osmose's arpeggiator.
#
# WHY THIS IS THE ONLY ARP CONTROL THERE IS. The arpeggiator lives on the
# Osmose *mainboard*, not in the EaganMatrix, so no CC, poke or stream reaches
# its pattern, division, gate, octave range, swing or ratchet — every one of
# them is tier C and always will be. What the arp DOES accept from outside is
# tempo, and Expressive E documents the path themselves (KB article 265, on
# syncing to Ableton): set `ext clock source` to `2/3 usb haken` and it follows
# MIDI beat clock arriving on Port 2. That is this file.
#
# TWO SETTINGS ARE NEEDED ON THE DEVICE, in different menus, and this is almost
# certainly why people report clock sync "not working":
#   1. midi i/o tab  → ext clock source = 2/3 usb haken
#   2. adjust tab    → click the Value Encoder under Tempo to switch the arp
#                      itself from internal to external
# Setting only the first does nothing at all. The panel says so on screen.
#
# 24 PPQN, per the MIDI spec. Expressive E never state it, but the EaganMatrix
# User Guide (p.99) exposes clock to the DSP "normalized to 1.0 for 120 quarters
# per minute" — plain beat clock, and no device deviates.
#
# Qt-free, and time is an argument, so the whole thing tests without a clock.
################################################################################

from dataclasses import dataclass, field

PPQN = 24                  # MIDI beat clock pulses per quarter note
BPM_MIN, BPM_MAX = 20.0, 300.0

# Taps further apart than this start a new measurement rather than extending
# the old one — two taps a minute apart are two intentions, not 1 BPM.
TAP_RESET = 2.5
TAPS_KEPT = 5

# If the caller stops pumping (a stall, a busy dump), do not then emit the
# whole backlog in one burst: the arp would lurch. Skip ahead instead.
MAX_CATCHUP = 4


@dataclass
class Clock:
    """Works out when the next pulse is due. Sends nothing itself."""

    bpm: float = 120.0
    running: bool = False
    _next: float = 0.0
    _taps: list[float] = field(default_factory=list)

    @property
    def interval(self) -> float:
        return 60.0 / (self.bpm * PPQN)

    def set_bpm(self, bpm: float) -> None:
        self.bpm = max(BPM_MIN, min(BPM_MAX, float(bpm)))

    def start(self, now: float) -> None:
        self.running = True
        self._next = now            # first pulse immediately

    def stop(self) -> None:
        self.running = False

    def pulses_due(self, now: float) -> int:
        """How many clock pulses to send right now."""
        if not self.running:
            return 0
        count = 0
        while now >= self._next and count < MAX_CATCHUP:
            self._next += self.interval
            count += 1
        if now >= self._next:
            # Fell far behind. Resynchronise to now rather than paying back a
            # debt of pulses the arp would hear as a stumble.
            self._next = now + self.interval
        return count

    # ── Tap tempo ────────────────────────────────────────────────────────

    def tap(self, now: float) -> float | None:
        """Record a tap. Returns the new BPM once there are enough to mean it.

        The median interval, not the mean: one late tap in four should not drag
        the tempo, and with a handful of samples the median simply ignores it.
        """
        if self._taps and now - self._taps[-1] > TAP_RESET:
            self._taps = []
        self._taps.append(now)
        self._taps = self._taps[-TAPS_KEPT:]

        if len(self._taps) < 3:      # two taps is one interval — not a tempo
            return None
        gaps = sorted(b - a for a, b in zip(self._taps, self._taps[1:]))
        median = gaps[len(gaps) // 2]
        if median <= 0:
            return None
        self.set_bpm(60.0 / median)
        return self.bpm

