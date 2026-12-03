################################################################################
# note_echo.py — the screensavers' one stream of STRIKES, live or replayed.
#
# Design: docs/superpowers/specs/2026-12-01-patch-savers-design.md §5.1.
#
# The three patch pieces (horizon, reactor, constellation) all answer notes,
# and all the same way, so the rule lives here once rather than three times in
# QML: a note BEGINNING is a strike — `{key, octave, energy, at}` — and the
# pieces hear it as `struck(key, octave, energy, live)`.
#
#   * LIVE — the saver was started by hand and stays up while the owner plays
#     (`qt/idle.py`), so every strike is emitted as it happens.
#   * REPLAYING — the saver came up on its own after idle, so the last phrase
#     is played back as an ECHO: original spacing, each gap capped at
#     `GAP_CAP_S`, a `REST_S` pause, then again.
#   * Neither — the saver is down, and nothing is emitted or computed.
#
# ONE ROLLING MEMORY ACROSS PRESETS, the owner's choice: nothing here listens
# to a preset change, so the echo is always the last phrase played, whatever
# it was played on. RAM only; empty after a restart.
#
# THE ENERGY CAN ARRIVE A POLL LATE. The play port's velocity is joined to a
# Haken voice by `Keyboard.strike`, and the two ports drain in either order
# (`Voices.MOVED`'s own note) — so a strike first seen with no velocity is
# corrected, once, when the join lands within `JOIN_S`.
################################################################################

from collections import deque

from PySide6.QtCore import Property, QObject, Signal, Slot

from .voices import Voices


class NoteEcho(QObject):
    """Registered as `NoteEcho` under `Osmose`."""

    #: How many strikes the echo remembers — a phrase, and small enough to
    #: replay without the loop outstaying the saver's two-minute dwell.
    CAPACITY = 48
    #: A rest longer than this is shortened on replay: the echo is a phrase,
    #: not a wait.
    GAP_CAP_S = 0.8
    #: The pause between one pass of the echo and the next.
    REST_S = 2.5
    #: How long after a strike its velocity may still be joined.
    JOIN_S = 0.5

    struck = Signal(int, int, float, bool)
    liveChanged = Signal()
    replayingChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        #: [key, octave, energy, at, known] — lists, so a late join can amend.
        self._history: deque = deque(maxlen=self.CAPACITY)
        #: (channel, note) -> its strike, for the notes sounding right now.
        self._sounding: dict = {}
        self._live = False
        self._replaying = False
        self._cycle_start: float | None = None
        self._offsets: list[float] = []
        self._phrase: list = []
        self._next = 0
        #: LIVE strikes not yet emitted, waiting for their velocity:
        #: [strike, clock-at-first-sight]. See `set_voices`.
        self._pending: list = []
        #: The last `poll` time — the clock a pending strike's wait is
        #: measured on when no further keyboard event arrives.
        self._clock: float | None = None

    # ── Qt's side ────────────────────────────────────────────────────────

    @Property(bool, notify=liveChanged)
    def live(self) -> bool:
        return self._live

    @live.setter
    def live(self, value: bool) -> None:
        if value != self._live:
            self._live = value
            self.liveChanged.emit()

    @Property(bool, notify=replayingChanged)
    def replaying(self) -> bool:
        return self._replaying

    @replaying.setter
    def replaying(self, value: bool) -> None:
        if value != self._replaying:
            self._replaying = value
            self._cycle_start = None
            self.replayingChanged.emit()

    # ── The wiring's side ────────────────────────────────────────────────

    @staticmethod
    def _octave(pitch: float) -> int:
        """`Voices`' own band, so a note is the same colour here as there."""
        return max(0, min(Voices.OCTAVES - 1,
                          int((pitch - Voices.PITCH_LO) // 12)))

    @staticmethod
    def _energy(voice) -> float:
        return voice.velocity / 127.0 if voice.velocity_known else voice.pressure

    def set_voices(self, voices: tuple, at: float) -> None:
        """One `KeyboardState`: record what began, amend a late velocity."""
        now = {}
        for voice in voices:
            ident = (voice.channel, voice.note)
            strike = self._sounding.get(ident)
            if strike is None:
                strike = [voice.note, self._octave(voice.pitch),
                          self._energy(voice), at, voice.velocity_known]
                self._history.append(strike)
                if self._live:
                    # A LIVE STRIKE WAITS FOR ITS VELOCITY (final review):
                    # the play port draining a poll after the Haken port is
                    # the normal case, and one drawn at first sight would be
                    # sized by onset pressure, near 0.
                    if strike[4]:
                        self._emit_live(strike)
                    else:
                        self._pending.append([strike, self._clock])
            elif (voice.velocity_known and not strike[4]
                  and at - strike[3] <= self.JOIN_S):
                strike[2] = self._energy(voice)
                strike[4] = True
            now[ident] = strike
        self._sounding = now
        # Emit what has joined, what was released unjoined, and what has
        # waited past `JOIN_S` on the keyboard's own clock.
        sounding = {id(s) for s in now.values()}
        self._flush(lambda strike, _since: strike[4]
                    or id(strike) not in sounding
                    or at - strike[3] > self.JOIN_S)

    def _emit_live(self, strike) -> None:
        self.struck.emit(strike[0], strike[1], strike[2], True)

    def _flush(self, ready) -> None:
        keep = []
        for strike, since in self._pending:
            if ready(strike, since):
                self._emit_live(strike)
            else:
                keep.append([strike, since])
        self._pending = keep

    def history(self) -> list[dict]:
        """The remembered strikes, oldest first."""
        return [{"key": k, "octave": o, "energy": e, "at": a}
                for k, o, e, a, _known in self._history]

    @Slot(result="QVariantList")
    def phrase(self) -> list:
        """The remembered strikes for a piece that has just come up, so one
        that draws the PHRASE is not empty until the next note."""
        return self.history()

    def _begin_cycle(self, start: float) -> None:
        self._phrase = [tuple(s[:3]) for s in self._history]
        self._offsets = [0.0]
        for before, after in zip(self._history, list(self._history)[1:]):
            gap = min(after[3] - before[3], self.GAP_CAP_S)
            self._offsets.append(self._offsets[-1] + max(0.0, gap))
        self._cycle_start = start
        self._next = 0

    def poll(self, now: float) -> None:
        """The app tick. Releases a live strike that waited out `JOIN_S`, and
        advances the echo; nothing at all while the saver is down."""
        self._clock = now
        if self._pending:
            if not self._live:
                self._pending = []
            else:
                self._flush(lambda _strike, since: since is not None
                            and now - since > self.JOIN_S)
                for entry in self._pending:
                    if entry[1] is None:
                        entry[1] = now
        if not self._replaying or not self._history:
            return
        if self._cycle_start is None:
            self._begin_cycle(now)
        while True:
            elapsed = now - self._cycle_start
            while (self._next < len(self._phrase)
                   and self._offsets[self._next] <= elapsed + 1e-9):
                key, octave, energy = self._phrase[self._next]
                self.struck.emit(key, octave, energy, False)
                self._next += 1
            end = self._offsets[-1] + self.REST_S
            if self._next < len(self._phrase) or elapsed < end:
                return
            # A STALL (a scan, a GC) restarts the echo rather than catching
            # up: every missed pass in one frame would be a burst of light.
            due = self._cycle_start + end
            self._begin_cycle(now if now - due > self.GAP_CAP_S else due)
