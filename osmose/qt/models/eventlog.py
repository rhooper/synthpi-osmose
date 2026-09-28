################################################################################
# eventlog.py — the ring, as rows the INFO view draws and a flash the header
# wears. Registered as `Log` under `Osmose`.
#
# Two features over one store: the log VIEWER (the INFO view's right-hand
# pane, most recent 1,000 lines, newest first) and the FAULT FLASH beside the
# OSMOSE wordmark. Both read `osmose.log`'s ring, which is fed by every Python
# record, by the Qt message bridge (a throwing QML binding arrives as a
# QtWarningMsg — the RESTORE TypeError's route), and by the excepthook.
#
# ─── IT POLLS, ON THE TICK, AND THAT IS A THREAD DECISION ────────────────────
#
# Records land in the ring from whatever thread produced them — rtmidi's
# callback thread, a dying worker via threading.excepthook — and a Qt model
# must only ever be touched from the GUI thread. So nothing pushes into this
# model: it sits in `Timers.pollers` (§6.4's answer — no third QTimer) and
# drains the ring's new lines once per 16 ms frame, keyed by the ring's own
# monotonic seq so a quiet frame costs one comparison.
#
# ─── NEWEST FIRST, BY RECORD AND NOT BY LINE ─────────────────────────────────
#
# The owner's ask is "reverse order recent first", and the unit that can be
# reversed is the RECORD: a traceback is several lines of one record, and
# reversing those too would print it feet-first. `LogLine.rec` is what lets
# this model reverse blocks while keeping each block in reading order.
################################################################################

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    Qt,
    Signal,
)

from ... import log as applog

#: How long the header wears a fault, in seconds. "For a moment" is the
#: owner's phrase; 4 s is the number, chosen against the eases rather than
#: picked round: it is ~22x `Theme.easeExternal` (180 ms), so the fade in and
#: out cost a tenth of the dwell and the word is legible for the rest — long
#: enough to be seen from playing position, short enough that the slot goes
#: back to READING/no-device duty inside a breath. The decay rides the tick
#: (`poll`), not a QML Timer, so the frozen-surface walk has nothing to catch.
FLASH_S = 4.0


class Log(QAbstractListModel):
    """The ring as a Qt model, newest record first, plus the header's flash.

    `Log`, not `Faults` — the viewer shows everything the log said, and the
    flash is a property OF the log (which records were faults), not a second
    store.
    """

    Line = Qt.UserRole + 1
    Level = Qt.UserRole + 2
    Fault = Qt.UserRole + 3

    ROLES = {Line: b"line", Level: b"level", Fault: b"fault"}

    flashChanged = Signal()
    countChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        #: Newest record first; within a record, reading order. `LogLine`s
        #: held as-is, like `Voices` holds the engine's dataclasses — the
        #: composed display string is built in `data()` for the ~20 delegates
        #: a ListView actually instantiates, not for all 1,000 rows.
        history = applog.ring().lines()
        self._lines: list[applog.LogLine] = _newest_record_first(history)
        self._seq = history[-1].seq if history else 0
        #: HISTORY DOES NOT FLASH. A fault flashes at the moment it happens —
        #: that is what "for a moment" means — and a model built mid-session
        #: (every model is) would otherwise announce old news at startup.
        self._flash_until: float | None = None
        self._flash_records = 0

    # ── Qt's side ────────────────────────────────────────────────────────

    def roleNames(self) -> dict:
        return {role: QByteArray(name) for role, name in self.ROLES.items()}

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._lines)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._lines):
            return None
        line = self._lines[index.row()]
        if role == self.Line:
            # The record's first line wears the stamp, the same shape as the
            # stderr line; a continuation (a traceback frame) is indented
            # under it, so a block reads as one event and not as several.
            if line.first:
                return "%s %-5s [%s] %s" % (line.time, line.level, line.tag,
                                            line.text)
            return "    " + line.text
        if role == self.Level:
            return line.level
        if role == self.Fault:
            return line.fault
        return None

    @Property(int, notify=countChanged)
    def count(self) -> int:
        """How many lines the viewer holds — the empty state hangs off it."""
        return len(self._lines)

    @Property(str, notify=flashChanged)
    def flashText(self) -> str:
        """What the header wears, or "" when it wears nothing.

        A COUNT, not the first line: the header lane's ceiling is ~152px and a
        message would be elided into noise, where `FAULT` / `n FAULTS` fits
        and says the one thing a player can act on — go and look (tapping it
        opens the log). The count is faults within THIS flash, so a burst
        reads as a burst and the number resets once the flash has expired.
        """
        if self._flash_until is None:
            return ""
        if self._flash_records == 1:
            return "FAULT"
        return "%d FAULTS" % self._flash_records

    # ── The tick's side ──────────────────────────────────────────────────

    def poll(self, now: float) -> None:
        """Drain the ring's new lines; arm and expire the flash.

        One `beginInsertRows` for the whole batch — a frame's records arrive
        as one block at row 0 — and one trim from the bottom, so a storm costs
        two model signals per frame however loud it is.
        """
        fresh = applog.ring().since(self._seq)
        if fresh:
            self._seq = fresh[-1].seq
            block = _newest_record_first(fresh)
            self.beginInsertRows(QModelIndex(), 0, len(block) - 1)
            self._lines[0:0] = block
            self.endInsertRows()
            if len(self._lines) > applog.RING_LINES:
                first_gone = applog.RING_LINES
                self.beginRemoveRows(QModelIndex(), first_gone,
                                     len(self._lines) - 1)
                del self._lines[first_gone:]
                self.endRemoveRows()
            self.countChanged.emit()

            fault_records = len({line.rec for line in fresh if line.fault})
            if fault_records:
                self._flash_until = now + FLASH_S
                self._flash_records += fault_records
                self.flashChanged.emit()

        if self._flash_until is not None and now >= self._flash_until:
            self._flash_until = None
            self._flash_records = 0
            self.flashChanged.emit()


def _newest_record_first(lines: list) -> list:
    """Reverse by RECORD, preserving each record's own line order."""
    blocks: list[list] = []
    for line in lines:
        if blocks and blocks[-1][0].rec == line.rec:
            blocks[-1].append(line)
        else:
            blocks.append([line])
    out: list = []
    for block in reversed(blocks):
        out.extend(block)
    return out
