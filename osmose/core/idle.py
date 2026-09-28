################################################################################
# idle.py — when to dim, and when to run the screensaver.
#
# THE PANEL HAS NO BACKLIGHT CONTROL AND NO DPMS. `/sys/class/backlight` is
# empty on this Waveshare HDMI panel and the X server has no DPMS extension, so
# there is nothing to turn down: "dim" here is a black overlay at 50% and the
# backlight stays exactly as bright as it was. Two consequences worth stating
# rather than discovering. It saves no power. And it does not rest the panel —
# which makes the SCREENSAVER the only thing standing between a static surface
# and a burnt-in one, so the savers keep moving and avoid parking anything
# bright in one place.
#
# WHAT COUNTS AS ACTIVITY. Touching the panel, and PLAYING. The second matters
# more than it sounds: play for ten minutes without reaching for the panel and a
# touch-only timer would run a screensaver over the controls for the sound
# under your hands. The Osmose's keyboard port is opened listen-only for this
# and nothing else (see wire/ports.py, OSMOSE_KEYS).
#
# ONLY THE DECISION LIVES HERE. Driving it from real input — and swallowing the
# tap that wakes the panel, which must not also press whatever it landed on —
# needs an event filter on the window, so it belongs to the Qt layer. This file
# is the half that can be tested in microseconds, and it is deliberately the
# half that holds the rules.
################################################################################

AWAKE, DIM, SAVER = "awake", "dim", "saver"

DIM_AFTER_S = 3 * 60
SAVER_AFTER_S = 10 * 60
# Shorter when the instrument is not there, because there is nothing on the
# surface worth reading: every control describes a device that cannot hear it.
SAVER_OFFLINE_AFTER_S = 5 * 60


class IdleMachine:
    """When to dim and when to save, given a clock. No Qt, no I/O.

    Written the same way as core/scanner.py and for the same reason: the
    thresholds here are three, five and ten MINUTES, and a test that had to
    wait them out would either not exist or not be run. `pump` takes the time
    as an argument, so the whole state machine is exercised in microseconds.
    """

    def __init__(self, dim_after: float = DIM_AFTER_S,
                 saver_after: float = SAVER_AFTER_S,
                 saver_offline_after: float = SAVER_OFFLINE_AFTER_S):
        self.dim_after = dim_after
        self.saver_after = saver_after
        self.saver_offline_after = saver_offline_after
        self._last_activity = 0.0
        self.state = AWAKE

    def activity(self, now: float) -> None:
        self._last_activity = now
        self.state = AWAKE

    def sleep(self, now: float) -> None:
        """Backdate the last activity past the saver threshold.

        THE STATE IS NOT SET HERE, on purpose — the next `pump` DERIVES
        `saver` from an elapsed time this method made true, which is
        `--saver-now`'s design applied mid-session: the panel is then
        genuinely idle rather than pinned, a touch wakes it through the
        ordinary rule, and `state` remains something this machine worked out
        rather than something it was told. Forcing the state was rejected
        once already (see `IdlePolicy.__init__`) because it produced a saver
        nothing could wake, presenting as a touch fault.

        Backdating by `saver_after` crosses the offline threshold too:
        `pump` takes `min(saver_after, saver_offline_after)` when the device
        is absent, and a minimum can never exceed either operand.
        """
        self._last_activity = now - self.saver_after

    def pump(self, now: float, device_present: bool = True) -> str:
        """Recompute the state. Returns it; also stored on `self.state`."""
        idle_for = now - self._last_activity
        # SOONER of the two when the instrument is absent, not simply the
        # offline one. "Offline saves earlier" is the rule; taking the offline
        # figure outright would make it save LATER than normal for anyone who
        # shortened the ordinary timeout, which is the opposite of what the
        # setting says.
        saver_after = (self.saver_after if device_present
                       else min(self.saver_after, self.saver_offline_after))
        if idle_for >= saver_after:
            self.state = SAVER
        elif idle_for >= self.dim_after:
            self.state = DIM
        else:
            self.state = AWAKE
        return self.state

    def idle_for(self, now: float) -> float:
        return now - self._last_activity
