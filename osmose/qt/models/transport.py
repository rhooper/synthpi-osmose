################################################################################
# transport.py — the clock master, which is the only part of the arpeggiator
# anything outside the Osmose can reach.
#
# Three values, and one of them is a heartbeat.
#
# ─── `beat` IS EVIDENCE, NOT A TIMER ─────────────────────────────────────────
#
# It is bumped once per quarter note by the same pulse loop that puts the 24
# PPQN on the wire, so the header's flash is in step with what actually went
# down the cable rather than with a second clock that would drift against it.
# Two things follow, and both are the point:
#
#   * a stopped clock produces no beats, so nothing animates while it is
#     stopped. A repeating QML animation would otherwise keep the render thread
#     waking at frame rate for as long as the panel is switched on, which on a
#     1 GB Pi that is also decoding 620-message dumps is not free; and
#   * a flash means a pulse LEFT THE PORT. If the arp is not following, the
#     panel is not the thing that is lying.
#
# It gets its OWN notify signal for that reason. v1 carries all three in one
# `clock` dict behind one `clockChanged`, so the beat dot needs a `Connections`
# block that re-fires on every tempo change as well; `onBeatChanged` is the
# whole of it here.
#
# ─── TEMPO IS THE RATE, SO SETTING IT STARTS IT ──────────────────────────────
#
# There is no tempo message in MIDI — tempo IS the interval between pulses — so
# `bpm` and `running` move in one publication or the panel can show the old
# number against the new state for a frame. They share a notify for that reason
# and `beat` does not share theirs.
#
# ─── AND A MASTER SENDS START, NOT JUST PULSES ───────────────────────────────
#
# Recorded here because this is the file whose name suggests otherwise. A device
# following an external clock begins on `0xFA` and advances on each `0xF8`; a
# perfect 24-PPQN train with no Start in front of it runs nothing. That is
# `core/clock.py`'s business, not this model's — but somebody debugging a
# silent arp will read this file first.
################################################################################

from PySide6.QtCore import Property, QObject, Signal, Slot


class Transport(QObject):
    """Tempo, transport and the beat. Registered as `Transport` under `Osmose`."""

    tempoChanged = Signal()
    beatChanged = Signal()

    #: What the arp page ASKS FOR. Requests, not actions — the wire belongs to
    #: the engine, and a model that could reach it would need one standing
    #: behind it in every test. `wiring.py` connects these, exactly as it does
    #: for `Device` and `Library`.
    #:
    #: THIS MODEL DOES NOT MOVE ITS OWN VALUES. Tapping START does not set
    #: `running`; the engine publishes a `ClockState` and `set_clock` below is
    #: what moves it. That is not ceremony: a clock master sends START and then
    #: ADVANCES on each pulse, and the pulse timer is not the flush timer — so
    #: a surface that believed its own button rather than the engine would show
    #: a running transport through every state that gates the pulse, including
    #: a scan, which is 640 recalls back to back.
    tempoRequested = Signal(float)
    runningRequested = Signal(bool)
    tapRequested = Signal()

    @Slot(float)
    def setTempo(self, bpm: float) -> None:
        self.tempoRequested.emit(float(bpm))

    @Slot(bool)
    def setRunning(self, running: bool) -> None:
        self.runningRequested.emit(bool(running))

    @Slot()
    def tap(self) -> None:
        """Tap tempo. The engine keeps the taps; this only forwards them.

        Deliberately NOT accumulated here. Two taps are a tempo and three are a
        better one, and the averaging window is the same knowledge as the pulse
        rate — which lives beside the thing that sends pulses.
        """
        self.tapRequested.emit()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._bpm = 120.0
        self._running = False
        self._beat = 0

    @Property(float, notify=tempoChanged)
    def bpm(self) -> float:
        return self._bpm

    @Property(bool, notify=tempoChanged)
    def running(self) -> bool:
        return self._running

    @Property(int, notify=beatChanged)
    def beat(self) -> int:
        return self._beat

    def set_clock(self, bpm: float, running: bool, beat: int) -> None:
        """All three from one `ClockState`, emitting only what moved.

        Both fields are written before either signal, so a handler reading
        `running` from `onBeatChanged` — which is what the header does, to
        decide whether to flash — sees the state that caused the beat rather
        than the one before it.
        """
        moved_tempo = (bpm != self._bpm) or (bool(running) != self._running)
        moved_beat = int(beat) != self._beat
        self._bpm, self._running, self._beat = float(bpm), bool(running), int(beat)
        if moved_tempo:
            self.tempoChanged.emit()
        if moved_beat:
            self.beatChanged.emit()
