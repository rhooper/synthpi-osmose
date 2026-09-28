################################################################################
# spectrogram.py — the MIDI ring's raw bytes, live, for the SPECTROGRAM
# screensaver piece. Registered as `Spectrogram` under `Osmose`.
#
# THE SAME LIVE-READ PATTERN AS `Wire`, A SEPARATE OBJECT. `attach(ring)`,
# `watching` gated on whether anything is actually looking, `poll(now)` on the
# tick — but this is not `Wire` itself: `Wire` already owns one cursor and one
# set of filter chips serving the INFO view's WIRE pane, and a screensaver
# piece sharing that cursor would fight it over what "the next unread record"
# means (opening the WIRE pane while the spectrogram is showing would reset
# each other's fill). Two small, focused models reading one ring each is the
# `Wire`/`Log` precedent already in this codebase.
#
# ─── MESSAGES, NOT A FLAT BYTE STREAM ────────────────────────────────────────
#
# The buffer holds `list[list[int]]`, one entry per `Event.data`, in
# ring-arrival order (which already interleaves both ports and both
# directions — see `wire/ring.py`'s own header on why both are recorded at
# all) — never a flat stream of bytes with the message boundary lost. STILL
# no filtering, no channel/kind distinction, no decoding: the unit of "raw"
# is the message rather than the byte, but the CONTENT is exactly as
# undecoded either way. Padding a short message out or truncating a long one
# is `SpectrogramSaver.qml`'s own display concern (`recycle()`), not this
# model's — this file states only what actually crossed the wire, message by
# message.
#
# ─── `watching` IS SET BY THE PIECE'S OWN LIFETIME, NOT A PANE'S VISIBILITY ──
#
# `Wire.watching` follows a modal pane's `visible`. This model's `watching` is
# set by `SpectrogramSaver.qml`'s own `Component.onCompleted`/`onDestruction`
# — the screensaver's `Loader` destroys the previous piece and creates the
# next one on every fade and every sleep/wake, so a piece's own existence
# already means "on screen right now" with no separate signal needed.
#
# ─── THE BUFFER IS BOUNDED, AND THE LAG THIS PRODUCES IS STATED ─────────────
#
# The piece consumes `SpectrogramSaver.qml`'s own `columnMessages` (3)
# messages every `columnIntervalMs` (130) — 3 / 0.13 ~= 23.1 messages/s.
# Idle traffic alone ("~650 messages / 10 s" per `wire/ring.py`'s own header)
# is already faster than that, so the buffer runs at `MAX_BUFFER` almost all
# the time the wire is not silent, and the band trails live traffic by
# roughly `MAX_BUFFER / 23.1 ~= 13` seconds, continuously. This is a
# decorative screensaver with a 120 s dwell, not a diagnostic tool (that is
# `Wire`'s job), so a bounded, known lag beats either unbounded growth or a
# scroll rate tied to instantaneous wire load — see the design doc §3.
################################################################################

from PySide6.QtCore import Property, QObject, Signal, Slot

#: How many MESSAGES this model holds ahead of the piece's own draw. See the
#: file header for the ~13 s steady-state lag this produces at the piece's
#: own 3 messages / 130 ms consumption rate.
MAX_BUFFER = 300

#: How far `since()`/`tail()` may walk in one call. `Wire`'s own bound
#: (`osmose/qt/models/wire.py`'s `SCAN`) — reused rather than re-derived,
#: since the walk cost this bounds is identical to that model's.
SCAN = 4000

#: How many messages `tail()` is asked for when `watching` turns on. Equal to
#: `MAX_BUFFER` — an `Event` IS a message here (no byte/event ratio to guess
#: at any more, unlike the old byte-buffer's own `FIRST_FILL_EVENTS`), so the
#: band opens with the buffer already full of real recent history instead of
#: needing ~9 s (`COLUMNS * columnIntervalMs`) to fill from cold.
FIRST_FILL_MESSAGES = MAX_BUFFER


class Spectrogram(QObject):
    """Raw MIDI-ring MESSAGES, live, as a small bounded FIFO.

    Each entry is one `Event.data` — a list of raw byte ints (0..255) exactly
    as it crossed the wire, message boundary kept, nothing decoded.

    DUCK-TYPED AGAINST THE RING and never imported, exactly like `Wire` —
    `tests/test_layering.py` forbids `osmose/qt/` from reaching `osmose.wire`.
    What this needs of the object `attach()` is handed is `cursor`,
    `oldest_seq`, `since()` and `tail()`.
    """

    stateChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ring = None
        self._watching = False
        self._cursor = 0
        self._buffer: list[list[int]] = []

    # ── What the shell hands it ──────────────────────────────────────────

    def attach(self, ring) -> None:
        """Take the engine's ring, or None when the shell built none.

        None is a real state (`--ring-mb 0`) and not a failure — it is what
        makes this piece SILENCEABLE (see `Screensaver.qml`'s `silent()`),
        the way an empty patch silenced the 3D pieces until 2026-09-25.
        """
        self._ring = ring
        self.stateChanged.emit()

    @Property(bool, notify=stateChanged)
    def available(self) -> bool:
        """Is there a ring at all. False under `--ring-mb 0`."""
        return self._ring is not None

    # ── The piece's own lifetime ─────────────────────────────────────────

    def _get_watching(self) -> bool:
        return self._watching

    def _set_watching(self, value: bool) -> None:
        """Set from the piece's own `Component.onCompleted`/`onDestruction`.

        Turning it ON seeds the buffer from `ring.tail()` — the same "jump to
        recent, do not replay the whole ring" idiom `Wire._refill()` uses on
        unpausing. Turning it OFF drops the buffer: the ring is the record,
        and holding a copy behind a piece that is not even loaded buys
        nothing a fresh seed does not give back next time.
        """
        value = bool(value)
        if value == self._watching:
            return
        self._watching = value
        if value and self._ring is not None:
            self._cursor = self._ring.cursor
            seed = [list(event.data)
                    for event in self._ring.tail(FIRST_FILL_MESSAGES)]
            self._buffer = seed[-MAX_BUFFER:]
        else:
            self._buffer = []
        self.stateChanged.emit()

    watching = Property(bool, _get_watching, _set_watching, notify=stateChanged)

    # ── The tick's side ──────────────────────────────────────────────────

    def poll(self, now: float) -> None:
        """Drain what is new into the buffer. Bounded work, bounded memory."""
        if self._ring is None or not self._watching:
            return
        fresh = self._ring.since(self._cursor, scan=SCAN)
        self._cursor = self._ring.cursor
        for event in fresh:
            self._buffer.append(list(event.data))
        overflow = len(self._buffer) - MAX_BUFFER
        if overflow > 0:
            del self._buffer[:overflow]

    # ── What the piece pulls, one column's worth of messages at a time ────

    @Slot(int, result="QVariantList")
    def takeMessages(self, count: int) -> list:
        """Up to `count` messages, oldest first, and remove them.

        Each returned entry is a message's own raw bytes — status byte
        included, whatever its length actually was; padding a short one or
        truncating a long one is `SpectrogramSaver.qml`'s own display
        concern (`recycle()`), not this model's.

        FEWER THAN `count` IS A TRUE STATEMENT ABOUT A QUIET WIRE, not an
        error — the caller pads the shortfall with its own "no data yet"
        sentinel, exactly as `Ring.tail()` returning fewer rows than asked
        for is a true statement rather than a fault.
        """
        n = min(count, len(self._buffer))
        out = self._buffer[:n]
        del self._buffer[:n]
        return out
