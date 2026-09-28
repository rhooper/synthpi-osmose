################################################################################
# looper.py — the QML model for the SEQ page's transport.
#
# `osmose/core/looper.py` is the mechanism (record/strip/play, bytes only,
# channel-remapped for stacking as of §4); this is a thin QML-facing shell
# over `core.events.LooperState`, the same split every model in this package
# makes — a model never imports `osmose.core`, `wiring.py` is the one file
# that knows both sides.
#
# ONE SIGNAL FOR THE WHOLE STATE, UNLIKE `Transport`'s SPLIT. `Transport`
# separates `tempoChanged` from `beatChanged` because the beat moves twice a
# second at 120 BPM and a listener that cares only about the tempo should not
# re-evaluate on every one of them. This model has no such listener yet — the
# SEQ page is one page reading all of it at once — so one `stateChanged` is
# the honest shape for a first rung, not a premature copy of a split that
# exists for a reason this page does not have.
#
# `playingTakes` REPLACES A SINGLE "IS THIS ONE PLAYING" QUESTION WITH A SET,
# AS OF §4. `activeTake` is kept, unchanged in what it reads (the most
# recently touched take — see `core.events.LooperState`'s own docstring),
# because a chip still needs to know which ONE take's onsets/position the
# rest of the transport is currently showing; `playingTakes` is the new,
# independent question "which chips render as playing".
################################################################################

from PySide6.QtCore import Property, QObject, Signal, Slot


class Looper(QObject):
    """Record/play state for the SEQ page. Registered as `Looper`."""

    stateChanged = Signal()

    #: What the SEQ page ASKS FOR. Requests, not actions — same doctrine as
    #: `Transport.tempoRequested`: the wire belongs to the engine, and a model
    #: that could reach it would need one standing behind it in every test.
    recordToggleRequested = Signal()
    playRequested = Signal()
    stopRequested = Signal()
    selectRequested = Signal(int)
    #: Stacking's own request (§4) — add/remove ONE take from the playing
    #: set, unlike `playRequested` (always restarts `activeTake` alone) and
    #: `selectRequested` (touches no playback at all). The SEQ page's chips
    #: call this on a tap, matching `docs/UI_DESIGN.md`'s multi-select
    #: toggle vocabulary rather than the single-select `selectRequested` used
    #: to drive.
    toggleTakeRequested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._recording = False
        self._playing = False
        self._playing_takes: list[int] = []
        self._take_count = 0
        self._active_take = -1
        self._position_s = 0.0
        self._duration_s = 0.0
        self._onsets: list[dict] = []

    # ── Requests ─────────────────────────────────────────────────────────

    @Slot()
    def recordToggle(self) -> None:
        self.recordToggleRequested.emit()

    @Slot()
    def play(self) -> None:
        self.playRequested.emit()

    @Slot()
    def stop(self) -> None:
        self.stopRequested.emit()

    @Slot(int)
    def select(self, index: int) -> None:
        self.selectRequested.emit(int(index))

    @Slot(int)
    def toggleTake(self, index: int) -> None:
        self.toggleTakeRequested.emit(int(index))

    # ── What the engine last said ────────────────────────────────────────

    @Property(bool, notify=stateChanged)
    def recording(self) -> bool:
        return self._recording

    @Property(bool, notify=stateChanged)
    def playing(self) -> bool:
        return self._playing

    @Property(list, notify=stateChanged)
    def playingTakes(self) -> list[int]:
        """0-based indices of every take currently in the playing set,
        ascending — `SeqPage.qml`'s chips read THIS, not `activeTake`, to
        decide which ones render as playing. `[]` when nothing plays."""
        return list(self._playing_takes)

    @Property(int, notify=stateChanged)
    def takeCount(self) -> int:
        return self._take_count

    @Property(int, notify=stateChanged)
    def activeTake(self) -> int:
        """0-based, or -1 for none — QML has no `None` for an `int` property,
        the same convention `CurrentPreset` uses for an unplaced preset.

        THE MOST RECENTLY TOUCHED TAKE, not necessarily a playing one — see
        `core.events.LooperState`'s own docstring. `playingTakes` is the
        property that answers "which chips are playing"."""
        return self._active_take

    @Property(float, notify=stateChanged)
    def positionS(self) -> float:
        return self._position_s

    @Property(float, notify=stateChanged)
    def durationS(self) -> float:
        return self._duration_s

    @Property(list, notify=stateChanged)
    def onsets(self) -> list[dict]:
        """`[{note, offset}]` — the placeholder timeline named in
        `docs/superpowers/specs/archive/2026-08-05-looper-sequencer-design.md` §6 as
        an acceptable substitute for the sketch's own pitch/time trace."""
        return list(self._onsets)

    def set_state(self, state) -> None:
        """One `core.events.LooperState`, one notify — `wiring.py`'s own
        connection, the same shape as `Transport.set_clock`."""
        self._recording = state.recording
        self._playing = state.playing
        self._playing_takes = list(state.playing_takes)
        self._take_count = state.take_count
        self._active_take = (state.active_take if state.active_take is not None
                             else -1)
        self._position_s = state.position_s
        self._duration_s = state.duration_s
        self._onsets = [{"note": note, "offset": offset}
                        for note, offset in state.onsets]
        self.stateChanged.emit()
