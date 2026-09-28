################################################################################
# timers.py — the only two QTimers in the application.
#
# v1 has five, in three files, and none of them knows about the others: a 16 ms
# flush, a 1 s port scan, a 10 s idle poll, a 2 ms clock pulse and a 1 s reload
# watch. Four of those are now rows in `core/scheduler.py`'s task table, run off
# the tick below, so their order within a frame is stated in one place instead of
# being whatever Qt's timer queue happened to do.
#
#   tick   16 ms                  engine.tick(monotonic())
#   pulse   2 ms, PreciseTimer    engine.pulse(monotonic())
#
# ─── WHY THE PULSE IS NOT A TASK ─────────────────────────────────────────────
#
# 24 PPQN at 240 BPM is a pulse every 10 ms and at 300 BPM every 8.3 ms, neither
# of which a 16 ms cadence can deliver at all. So it has to be its own timer —
# AND BECAUSE IT IS ITS OWN TIMER, NOTHING GATING THE TICK APPLIES TO IT. That
# is how v1 came to push 48 messages a second straight through every recall, and
# a scan is 640 recalls back to back: the one thing this instrument does not
# survive. `Engine.pulse` gates itself on the recall gate and on SCANNING, and
# DROPS what it missed rather than paying back a debt of pulses the arp would
# hear as a stumble.
#
# It also only RUNS while the clock does. A stopped clock has nothing to send,
# and 500 wakeups a second to discover that is 500 wakeups a second an appliance
# does not need to spend. `ClockState` is what starts and stops it, because that
# event is published by every path that can change the transport — the button,
# and setting a tempo, which starts the clock because there is no tempo message
# in MIDI and tempo IS the rate of the pulse train.
#
# ─── TWO THIRD TIMERS THAT AREN'T ────────────────────────────────────────────
#
# `Bridge.selectPreset` defers its recall by one frame so that Qt can paint the
# browser leaving before the work starts (Qt paints no frame until the JS call
# stack unwinds). v1 spends a 16 ms single-shot QTimer on that. Here the tick IS
# the frame: `on_frame` is called after `engine.tick()` every 16 ms, and the
# adapter dispatches its pending recall from there. Same latency, same reason,
# no third timer.
#
# The RELOADER is the second. v1 gives it a 1 s QTimer, which is what left
# `--reload` accepted and unwired in the A8 shell — and the Pi's whole edit-test
# loop depends on it, because the app is the X session and deploy expects it to
# re-exec itself. It is a counter on the tick instead: one float comparison on
# the frames it does nothing, a stat sweep at most once a second, and a stated
# position in the frame rather than whatever Qt's timer queue happened to do.
################################################################################

import time

from PySide6.QtCore import QObject, Qt, QTimer

from ..core.engine import Engine
from ..core.events import ClockState, Event
from ..core.timing import PULSE_S, TICK_S


class Timers(QObject):
    """The Qt shell's whole relationship with time."""

    def __init__(self, engine: Engine, on_frame=None, reloader=None,
                 pollers=(), parent=None):
        super().__init__(parent)
        self._engine = engine
        self._on_frame = on_frame
        #: Optional, and it does NOT get a timer. See `reload.py`: the reason
        #: §6.4 limits timers is that independent ones have no stated order
        #: within a frame, and a counter riding the tick has a stated one.
        self._reloader = reloader
        #: Anything else with a `poll(now)`, run in the order given AFTER the
        #: engine. B6's two: the idle policy and the cursor policy.
        #:
        #: THE SAME ARGUMENT AS THE RELOADER, and it is the argument §6.4 asks
        #: for rather than an exemption from it. v1 gives each of these its own
        #: `QTimer` — five across three files, none aware of the others — and
        #: the cost is not the wakeups, it is that no one can say what happens
        #: first on a frame where several come due. That mattered here before
        #: it was written down: the idle policy SWALLOWS INPUT, so "did the
        #: state change before or after the engine decided what this frame
        #: was" is a real question, and the answer is now in this file rather
        #: than in Qt's timer queue.
        #: A LIST, and public, because one of the two cannot exist yet when
        #: this is constructed: `CursorPolicy` takes the window, and the window
        #: is created by `build_qml` afterwards. Appending is how it joins the
        #: frame rather than reaching for a `QTimer` of its own — which is
        #: exactly the pressure §6.4 exists to resist, since "it only needs a
        #: little one" is how v1 got to five.
        self.pollers = list(pollers)

        self.tick = QTimer(self)
        self.tick.setInterval(round(TICK_S * 1000))
        self.tick.timeout.connect(self._fire_tick)

        self.pulse = QTimer(self)
        self.pulse.setInterval(round(PULSE_S * 1000))
        # PRECISE, and it is the only timer in the system that asks for it. A
        # coarse Qt timer may fire up to 5% early or be coalesced with others,
        # which at 2 ms is most of the interval — the tick can absorb that and a
        # 24-PPQN train cannot.
        self.pulse.setTimerType(Qt.PreciseTimer)
        self.pulse.timeout.connect(self._fire_pulse)

        engine.events.subscribe(self._on_event)

    # ── Driving ──────────────────────────────────────────────────────────

    def start(self) -> None:
        """Start the tick. The pulse waits for the clock to be running."""
        self.tick.start()

    def stop(self) -> None:
        self.tick.stop()
        self.pulse.stop()

    def _fire_tick(self) -> None:
        """One frame: the engine first, then whatever the surface deferred.

        THAT ORDER MATTERS. `engine.recall()` has no `now` of its own — a tap
        does not come from a frame — so it uses the instant of the last tick.
        Dispatching a deferred recall AFTER `engine.tick()` means that instant
        is this frame's rather than the previous one's, which is 16 ms of
        accuracy on the recall gate's 3 s backstop for free.
        """
        now = time.monotonic()
        # BEFORE the engine, and it matters on exactly one frame: `poll` does
        # not return when it decides to reload — `os.execv` replaces the
        # process — so anything after it would be skipped on that frame anyway.
        # Doing it first means the frame that re-execs did no half of a tick.
        if self._reloader is not None and self._reloader.poll(now):
            return
        self._engine.tick(now)
        if self._on_frame is not None:
            self._on_frame()
        # LAST, and given the SAME `now` the engine ran against. The idle
        # policy publishes what the panel believes about itself, and computing
        # that against a second reading of the clock would let it disagree with
        # the frame it is describing by however long the frame took.
        for poller in self.pollers:
            poller.poll(now)

    def _fire_pulse(self) -> None:
        self._engine.pulse(time.monotonic())

    # ── The clock decides whether the pulse runs ─────────────────────────

    def _on_event(self, event: Event) -> None:
        if not isinstance(event, ClockState):
            return
        if event.running and not self.pulse.isActive():
            self.pulse.start()
        elif not event.running and self.pulse.isActive():
            self.pulse.stop()
