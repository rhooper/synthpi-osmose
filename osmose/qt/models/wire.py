################################################################################
# wire.py — the MIDI ring, live, as rows the INFO view draws. Registered as
# `Wire` under `Osmose`.
#
# THE SECOND READER OF `osmose/wire/ring.py`, and the first one that runs while
# the instrument is plugged in. The ring records every byte in and out of BOTH
# ports as a forensic record — 16 MB, ~5 hours, dumped as a real `.mid` when a
# backstop fires or on `kill -USR1` — and until this file existed NOTHING drew
# it. The dump is what survives a crash; this is what answers *what is
# happening right now*, at the panel, with no ssh and no file.
#
# ─── THE RATE IS THE DESIGN PROBLEM, AND IT IS NOT A SMALL ONE ───────────────
#
# Measured off this repository's own committed captures, which is the only
# honest place to get the numbers:
#
#     a configuration dump   943 messages, 290 of them ch16 sData
#     idle, dumps included   ~650 messages every ten seconds  =  ~65/s
#     playing, Haken port    15,814 messages in 35.0 s        =  ~450/s
#
# A naive live list at 450/s inserts seven rows PER 16 ms FRAME, which is both
# unreadable and a cost nothing gets back. So the filters below are not polish:
# without them this view cannot be looked at. Three of the four are handed
# straight to `Ring._walk`, which rejects on the flag byte and the first
# payload byte WITHOUT slicing the payload or building an `Event` — filtering
# makes the walk cheaper rather than dearer.
#
# ─── ...AND A PAUSE, BECAUSE A STREAM YOU CANNOT STOP IS ONE YOU CANNOT READ ──
#
# `paused` stops this model draining. IT DOES NOT STOP THE RING, which goes on
# recording at full rate — the forensic record wins over the view, every time,
# and a pause that punched a hole in the buffer would be the view compromising
# the thing it is a convenience for. Unpausing JUMPS to the newest rather than
# catching up: the cursor is by then thousands of records behind, `since()`
# bounds its own work anyway, and "what is happening now" is the question this
# pane exists to answer.
#
# ─── IT POLLS, ON THE TICK, AND THAT IS A THREAD DECISION ────────────────────
#
# The same one `models/eventlog.py` made and for the same reason: bytes land in
# the ring from rtmidi's callback thread, and a Qt model must only ever be
# touched from the GUI thread. So nothing pushes into this — it sits in
# `Timers.pollers` and drains what is new once per frame, in ONE
# `beginInsertRows` block.
#
# AND IT DOES NOTHING AT ALL UNLESS SOMETHING IS DRAWING IT. `watching` is set
# from the pane's own `visible`, and the pane lives inside a modal that is shut
# almost always. A model that decoded 450 events a second into strings nobody
# can see would be a permanent cost for an occasional view.
#
# ─── NEWEST FIRST ────────────────────────────────────────────────────────────
#
# `Ring.since()` and `Ring.tail()` both answer OLDEST FIRST, because that is
# the order a list appends in; this model reverses each block and inserts at
# row 0, so the newest record is at the top and a live view resting at its top
# never has to scroll. `Log` does the identical thing and had to be careful
# about reversing by RECORD rather than by line; here a record IS a row, so
# there is nothing to keep together.
################################################################################

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    Qt,
    Signal,
    Slot,
)

#: How many rows the model keeps. The list shows ~16 at a time; the rest is
#: scrollback. Small on purpose — the RING is the record, and holding a second
#: copy of it as formatted strings would be 16 MB of text for a pane nobody has
#: open. 500 rows is ~35 KB and about eight seconds of unfiltered playing.
MAX_ROWS = 500

#: How many rows a first fill asks for — on opening the pane, on unpausing, and
#: after any filter change. Enough to fill the viewport several times over so
#: the list opens with something to scroll, and far short of `MAX_ROWS` so the
#: fill is not itself the expensive thing.
FIRST_FILL = 120

#: How far back `since()` may walk in one frame, in records. THIS MODEL OWNS
#: THE NUMBER rather than taking the ring's default, because the same constant
#: is what tells `poll` whether records went past unread: the ring answers from
#: `max(cursor, oldest_seq, messages - scan)` and says so by a jump in `seq`,
#: and a jump nobody counted is a gap nobody knows about. At 450/s this is
#: nearly nine seconds of the worst traffic this instrument produces, so it is
#: only ever reached by a frame that did not happen.
SCAN = 4000

#: How long a rate sample covers. Long enough that a dump's 943-message burst
#: does not read as 60,000/s, short enough to follow.
RATE_WINDOW_S = 1.0

# ── The filters, each as a cycle of named states ──────────────────────────────
#
# A CYCLING CHIP RATHER THAN A MENU, and the reason is the pane: 462px holds
# four chips at the 28px finger minimum and holds no dropdown at all. Each
# state is a named answer rather than a checkbox combination, so the label IS
# the filter and there is no state the strip cannot say out loud.

#: (label, `outbound` as `Ring._walk` wants it).
DIRECTIONS = (("IN OUT", None), ("IN", False), ("OUT", True))

#: (label, ZERO-BASED channels). Channel 16 is 15, which is where every
#: configuration message on this instrument lives.
#:
#: THE RING REFUSES A SYSTEM MESSAGE ANY CHANNEL MATCH — deliberately, because
#: `status & 0x0F` would invent one (8 for a clock, 0 for a sysex) — so
#: narrowing the channel hides sysex and realtime, which are the rarest and
#: most interesting things that can appear here. `CH ALL` is the default for
#: that reason and the chip is the only place a channel is ever narrowed.
CHANNELS = (("CH ALL", None), ("CH 16", (15,)), ("CH 1-15", tuple(range(15))))

#: (label, status high nibbles to admit). `None` admits everything.
#:
#: 0xF0 IS IN EVERY RESTRICTED SET, WITHOUT EXCEPTION. The USB ports stopped
#: ignoring sysex, timing and active sensing on 2026-08-03 precisely so that a
#: system message could reach this buffer, and no instrument in this project's
#: life has ever produced one — 0 sysex in 45,029 committed received messages.
#: A kind filter that could hide the first one would be a filter that defeats
#: the change that made it possible.
#:
#: `NO BULK` DROPS 0xA0, AND WHAT THAT COSTS IS MEASURED. Poly key pressure on
#: channel 16 is the Haken bulk carrier — 290 of a 943-message dump, 1,790 of a
#: 4,286-message scan segment — and in all 45,029 committed messages, INCLUDING
#: 15,814 of real MPE playing, every single 0xA0 is on channel 16. So on this
#: instrument this chip drops the configuration carrier and nothing else. It
#: would also drop genuine per-note aftertouch if this firmware ever sent any,
#: and that is stated here rather than discovered later.
KINDS = (
    ("ALL", None),
    ("NO BULK", (0x80, 0x90, 0xB0, 0xC0, 0xD0, 0xE0, 0xF0)),
    ("NOTES", (0x80, 0x90, 0xC0, 0xF0)),
    ("CC", (0xB0, 0xC0, 0xF0)),
)

#: What the port chip says when it is not narrowing.
ALL_PORTS = "ALL PORTS"


def port_tag(name: str) -> str:
    """`Osmose Haken` -> `HAKEN`. The row's port column, in six characters.

    THE LAST WORD, because every port this project opens is `Osmose <what>` and
    the first word is the part that is the same on both. Truncated rather than
    abbreviated: a made-up contraction is a thing to decode, where a truncation
    is visibly a truncation, and the chip beside the list carries the full name
    for anybody who needs it.
    """
    word = name.split()[-1] if name.split() else name
    return word.upper()[:6]


class Wire(QAbstractListModel):
    """The MIDI ring as live rows, filtered, pausable, newest first.

    DUCK-TYPED AGAINST THE RING and never imported: `tests/test_layering.py`
    forbids `osmose/qt/` from reaching `osmose.wire`, which is the rule that
    keeps the shell wanting an instrument rather than a protocol. What this
    needs of the object `attach()` is handed is `cursor`, `oldest_seq`,
    `messages`, `ports`, `stats()`, `since()` and `tail()` — the read API
    `wire/ring.py` was shaped to serve a live reader with.
    """

    Line = Qt.UserRole + 1
    Outbound = Qt.UserRole + 2
    Notable = Qt.UserRole + 3

    ROLES = {Line: b"line", Outbound: b"outbound", Notable: b"notable"}

    countChanged = Signal()
    stateChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ring = None
        self._proxied = False
        self._rows: list[tuple[str, bool, bool]] = []
        self._cursor = 0
        self._watching = False
        self._paused = False
        self._dropped = 0

        self._direction = 0
        self._channel = 0
        self._kind = 1          # NO BULK: idle traffic is unreadable without it
        self._port: str | None = None

        #: `None` UNTIL THE FIRST POLL, and not 0.0. `Timers` hands the tick's
        #: `time.monotonic()`, which is never zero — but `render_ui.py` and
        #: every test in this repository poll at 0.0, and a falsy-check would
        #: re-arm the sample on every one of those frames and report 0/s for
        #: ever. A sentinel that cannot be a reading.
        self._sampled_at: float | None = None
        self._sampled_total = 0
        self._sampled_shown = 0
        self._shown_since_sample = 0
        self._wire_rate = 0
        self._shown_rate = 0

    # ── What the shell hands it ──────────────────────────────────────────

    def attach(self, ring, *, proxied: bool = False) -> None:
        """Take the engine's ring, or None when the shell built none.

        None is a REAL STATE and not a failure: `--ring-mb 0` turns the
        recorder off, and the pane then says so rather than drawing an empty
        list that looks like a wire with nothing on it.

        `proxied` is `--proxy`/`--proxy-socket` — see `notice` for why a
        proxied session needs a wording of its own. THE RING OBJECT CAN
        STILL EXIST here (unless `--ring-mb 0` is ALSO given): the shell
        builds it exactly as it always does, but `build_router`'s proxy
        branch never hands it to a transport — see that function's own
        docstring, "THE PROXY PATH DOES NOT FEED `ring`" — so it stays
        permanently empty. Before this flag, that empty-forever ring read
        through `available`/`notice` exactly like a healthy, quiet local
        one, which is the bug this parameter closes.
        """
        self._ring = ring
        self._proxied = proxied
        self.stateChanged.emit()

    # ── Qt's side ────────────────────────────────────────────────────────

    def roleNames(self) -> dict:
        return {role: QByteArray(name) for role, name in self.ROLES.items()}

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        line, outbound, notable = self._rows[index.row()]
        if role == self.Line:
            return line
        if role == self.Outbound:
            return outbound
        if role == self.Notable:
            return notable
        return None

    # ── What the pane binds to ───────────────────────────────────────────

    @Property(bool, notify=stateChanged)
    def available(self) -> bool:
        """Is there a ring at all. `--ring-mb 0` is how there is not."""
        return self._ring is not None

    @Property(bool, notify=stateChanged)
    def proxied(self) -> bool:
        """Is this session's OWN ring reachable, or is it running proxied.

        Distinct from `available`: a proxied session's ring object still
        exists (`available` stays True unless `--ring-mb 0` is ALSO given)
        — it is simply never fed, because `--proxy`/`--proxy-socket` reach
        a remote app's control socket instead of local hardware and
        `build_router`'s proxy branch does not hand the ring to that
        transport. `notice` is where this actually reaches the pane; this
        property exists so a test — or the QML, if it ever wants to draw
        the state some OTHER way than the notice text — can ask directly
        rather than parsing a sentence.
        """
        return self._proxied

    @Property(int, notify=countChanged)
    def count(self) -> int:
        return len(self._rows)

    def _get_watching(self) -> bool:
        return self._watching

    def _set_watching(self, value: bool) -> None:
        """Set from the pane's own `visible`. Nothing is decoded when False.

        Turning it OFF drops every row: the ring is the record and these are a
        formatted copy of a few hundred of them, so keeping the copy alive
        behind a shut modal buys nothing a re-fill does not.
        """
        value = bool(value)
        if value == self._watching:
            return
        self._watching = value
        if value:
            self._refill()
        else:
            self._replace([])
        self.stateChanged.emit()

    watching = Property(bool, _get_watching, _set_watching, notify=stateChanged)

    def _get_paused(self) -> bool:
        return self._paused

    def _set_paused(self, value: bool) -> None:
        value = bool(value)
        if value == self._paused:
            return
        self._paused = value
        if not value and self._watching:
            # JUMP, don't catch up. See the file header.
            self._refill()
        self.stateChanged.emit()

    paused = Property(bool, _get_paused, _set_paused, notify=stateChanged)

    # ── The four chips: a label to draw and a tap that advances it ───────

    @Property(str, notify=stateChanged)
    def directionLabel(self) -> str:
        return DIRECTIONS[self._direction][0]

    @Property(str, notify=stateChanged)
    def channelLabel(self) -> str:
        return CHANNELS[self._channel][0]

    @Property(str, notify=stateChanged)
    def kindLabel(self) -> str:
        return KINDS[self._kind][0]

    @Property(str, notify=stateChanged)
    def portLabel(self) -> str:
        return ALL_PORTS if self._port is None else port_tag(self._port)

    @Slot()
    def cycleDirection(self) -> None:
        self._direction = (self._direction + 1) % len(DIRECTIONS)
        self._filter_changed()

    @Slot()
    def cycleChannel(self) -> None:
        self._channel = (self._channel + 1) % len(CHANNELS)
        self._filter_changed()

    @Slot()
    def cycleKind(self) -> None:
        self._kind = (self._kind + 1) % len(KINDS)
        self._filter_changed()

    @Slot()
    def cyclePort(self) -> None:
        """ALL PORTS, then each port the ring has actually seen, in its order.

        OFF THE RING RATHER THAN A LIST HERE. A port is registered when a
        transport opens, so a session with the keyboard port unplugged has one
        and a `--no-midi` session has none — and a chip offering a port that
        does not exist would filter every row away with no way to tell that
        from a quiet wire.
        """
        names = list(self._ring.ports) if self._ring is not None else []
        if not names:
            self._port = None
        else:
            order = [None, *names]
            here = order.index(self._port) if self._port in order else 0
            self._port = order[(here + 1) % len(order)]
        self._filter_changed()

    def _filter_changed(self) -> None:
        if self._watching:
            self._refill()
        self.stateChanged.emit()

    # ── The status line, which is where the honesty lives ────────────────

    @Property(str, notify=stateChanged)
    def status(self) -> str:
        """`3,204 msg · 65/s wire · 4/s shown`, plus what is being withheld.

        THE TWO RATES ARE THE POINT. A filtered view says nothing about how
        loud the wire is, so a pane showing four rows a second over an
        instrument doing four hundred would read as a quiet instrument. Both
        numbers, always, and the difference between them IS the filter.

        IT DOES NOT SAY `PAUSED`, AND IT DID FOR ONE RENDER. The line is drawn
        `ElideLeft` in the ~342px left over beside the LOG/WIRE segments, and a
        fifth field pushed the message COUNT off the left-hand end — `… msg ·
        0/s wire · 0/s shown · PAUSED`. The PAUSE chip is lit two pixels below
        and says the same thing unambiguously, so the duplicate was the field
        to lose. `SKIPPED` stays and is deliberately LAST: eliding from the
        left keeps the alarming end, which is the right way round for a field
        that is absent unless something went wrong.
        """
        if self._ring is None:
            return "ring off"
        stats = self._ring.stats()
        parts = ["%s msg" % format(stats.messages, ","),
                 "%d/s wire" % self._wire_rate,
                 "%d/s shown" % self._shown_rate]
        if self._dropped:
            parts.append("%s SKIPPED" % format(self._dropped, ","))
        return "  ·  ".join(parts)

    @Property(str, notify=countChanged)
    def notice(self) -> str:
        """What an empty list MEANS. Four different things, four wordings.

        An empty list is the state a viewer is least able to interpret and the
        one it renders most often at first — the same argument the INFO view's
        `not yet stated` / `not stated in this capture` split makes one pane
        over.

        PROXIED IS CHECKED BEFORE "nothing has crossed the wire yet", and
        that order matters: a proxied session's ring is EMPTY FOREVER — see
        `attach` — so without this check every proxied session would read as
        the single most reassuring wording this pane has ("a quiet, healthy
        local instrument") for exactly the state that most needs to say
        otherwise. `--ring-mb 0` still wins over both: with no ring object
        at all there is nothing to call proxied-but-unfed, and that is the
        more fundamental fact to report.
        """
        if self._ring is not None and self._rows:
            return ""
        if self._ring is None:
            return "the midi ring is off — start with --ring-mb"
        if self._proxied:
            return ("not available — this session is proxied; see the "
                     "remote app's own WIRE pane, or `osmosectl wire tail`")
        if not self._ring.messages:
            return "nothing has crossed the wire yet"
        return "nothing on the wire matches this filter"

    # ── The tick's side ──────────────────────────────────────────────────

    def poll(self, now: float) -> None:
        """Drain what is new. One `beginInsertRows` for the whole frame."""
        if self._ring is None or not self._watching:
            return
        if not self._paused:
            self._drain()
        self._sample(now)

    def _drain(self) -> None:
        ring = self._ring
        # WHAT WENT PAST UNREAD, counted rather than inferred. The ring answers
        # from `max(cursor, oldest_seq, messages - scan)`, so a frame that did
        # not happen — a rebuild, a long modal, a stalled tick — silently moves
        # the floor past our cursor. `SKIPPED` in the status is that number.
        floor = max(ring.oldest_seq, ring.messages - SCAN)
        if floor > self._cursor:
            self._dropped += floor - self._cursor
            self.stateChanged.emit()
        fresh = ring.since(self._cursor, scan=SCAN, limit=MAX_ROWS,
                           **self._only())
        self._cursor = ring.cursor
        if not fresh:
            return
        block = [_row(event) for event in reversed(fresh)]
        self._shown_since_sample += len(block)
        self.beginInsertRows(QModelIndex(), 0, len(block) - 1)
        self._rows[0:0] = block
        self.endInsertRows()
        if len(self._rows) > MAX_ROWS:
            self.beginRemoveRows(QModelIndex(), MAX_ROWS, len(self._rows) - 1)
            del self._rows[MAX_ROWS:]
            self.endRemoveRows()
        self.countChanged.emit()

    def _sample(self, now: float) -> None:
        """Both rates, over `RATE_WINDOW_S` of wall time."""
        total = self._ring.messages
        if self._sampled_at is None:
            self._sampled_at, self._sampled_total = now, total
            return
        elapsed = now - self._sampled_at
        if elapsed < RATE_WINDOW_S:
            return
        wire = int((total - self._sampled_total) / elapsed + 0.5)
        shown = int(self._shown_since_sample / elapsed + 0.5)
        self._sampled_at, self._sampled_total = now, total
        self._shown_since_sample = 0
        if (wire, shown) != (self._wire_rate, self._shown_rate):
            self._wire_rate, self._shown_rate = wire, shown
            self.stateChanged.emit()

    # ── Filling ──────────────────────────────────────────────────────────

    def _only(self) -> dict:
        """The three filters `Ring._walk` takes, as it wants them."""
        only = {}
        outbound = DIRECTIONS[self._direction][1]
        if outbound is not None:
            only["outbound"] = outbound
        channels = CHANNELS[self._channel][1]
        if channels is not None:
            only["channels"] = set(channels)
        kinds = KINDS[self._kind][1]
        if kinds is not None:
            only["types"] = set(kinds)
        if self._port is not None:
            only["port"] = self._port
        return only

    def _refill(self) -> None:
        """The newest matching rows, from scratch. Opening, unpausing, filters.

        `tail()` FALLS BACK TO ITS OWN SCAN BOUND when a filter is set, so a
        filter matching nothing recent returns fewer rows than asked for rather
        than walking three million records for them. That is the ring's trade
        and it is the right one here: an empty list with `nothing on the wire
        matches this filter` under it is a true statement about the last few
        thousand messages, which is the only window a live view is about.
        """
        if self._ring is None:
            self._replace([])
            return
        rows = self._ring.tail(FIRST_FILL, **self._only())
        self._cursor = self._ring.cursor
        self._replace([_row(event) for event in reversed(rows)])

    def _replace(self, rows: list) -> None:
        self.beginResetModel()
        self._rows = rows
        self.endResetModel()
        self.countChanged.emit()


def _row(event) -> tuple[str, bool, bool]:
    """One `Event` as (line, outbound, notable).

    COMPOSED HERE AND NOT IN `data()`, which is the opposite of what `Log`
    does, and the reason is the rate: a log record arrives a few times a
    second and a delegate re-reads its role on every scroll, so `Log` pays the
    formatting per VISIBLE row. Here the arrival rate is the expensive side —
    `Event.text` is a property that decodes on read, so a `data()` that called
    it would decode the same bytes again on every repaint of every visible row.
    Format once, on the way in.

    THE FULL STAMP, hours included, because the LOG pane is directly above this
    one and `12:04:31.882` is exactly what it prints. Lining the two up by eye
    is what the ring's per-chunk wall clock exists for.
    """
    data = event.data
    return ("%s %s %-6s %s" % (event.stamp, event.arrow,
                               port_tag(event.port), event.text),
            event.outbound,
            bool(data) and data[0] >= 0xF0)
