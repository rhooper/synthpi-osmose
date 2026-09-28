################################################################################
# stash.py — the parked patches, as rows the panel lists.
#
# `core/stash.py` holds the argument for why a stash exists (the Osmose has no
# DELETE, so a preset slot is a permanent thing to spend on a maybe) and does
# all the work. This is the Qt end: a list model over `Entry`, plus the three
# verbs as slots so QML never touches the engine directly.
#
# ─── EVERY ROW SAYS WHERE IT CAME FROM, AND THAT IS NOT DECORATION ───────────
#
# The list spans presets — one flat list, the owner's choice over the narrower
# "cleared on preset change" that was first asked for. A row is a source and a
# column a destination WITHIN the loaded preset's own matrix, so cell (13, 28)
# in one sound is not the same connection as (13, 28) in another. Loading a
# foreign patch is allowed and CANNOT be guarded: every address is valid and
# the result is always a sound. `origin` is the only thing standing between a
# deliberate cross-load and an accident, so it is on every row and it is not
# abbreviated away when the column is tight.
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


class Stash(QAbstractListModel):
    """Parked patches, newest first."""

    Stamp = Qt.UserRole + 1
    Origin = Qt.UserRole + 2
    Count = Qt.UserRole + 3
    Foreign = Qt.UserRole + 4

    ROLES = {
        Stamp: b"stamp", Origin: b"origin", Count: b"count",
        Foreign: b"foreign",
    }

    countChanged = Signal()
    #: QML asks; `wiring` connects these to the engine. The model does not hold
    #: an engine, for the reason every other model here does not: a model that
    #: could send would be a model a test could not build without a device.
    pushRequested = Signal()
    loadRequested = Signal(int)
    popRequested = Signal(int)
    dropRequested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries: tuple = ()
        #: The loaded preset's name, so a row can say whether it is FOREIGN.
        #: Held rather than looked up: this model has no route to the engine.
        self._current = ""

    # ── Qt's side ────────────────────────────────────────────────────────

    def roleNames(self) -> dict:
        return {role: QByteArray(name) for role, name in self.ROLES.items()}

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._entries)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._entries):
            return None
        entry = self._entries[index.row()]
        if role == self.Stamp:
            return entry.stamp
        if role == self.Origin:
            return entry.origin
        if role == self.Count:
            return entry.count
        if role == self.Foreign:
            # WHETHER LOADING IT WOULD CROSS PRESETS. The surface marks it; it
            # does not refuse it, because the owner chose the spanning list
            # deliberately and a refusal would make the feature they asked for
            # unreachable. Marking is what an unguardable action gets.
            return bool(self._current) and entry.origin != self._current
        return None

    @Property(int, notify=countChanged)
    def count(self) -> int:
        return len(self._entries)

    @Property(bool, notify=countChanged)
    def any(self) -> bool:
        """Whether there is anything to load or pop — the enable gate for two
        of the three buttons."""
        return bool(self._entries)

    # ── The verbs, for QML ───────────────────────────────────────────────

    @Slot()
    def push(self) -> None:
        self.pushRequested.emit()

    @Slot(int)
    def load(self, index: int) -> None:
        """Apply and KEEP."""
        self.loadRequested.emit(int(index))

    @Slot(int)
    def pop(self, index: int) -> None:
        """Apply and FORGET — git's sense, and the owner's choice."""
        self.popRequested.emit(int(index))

    @Slot(int)
    def drop(self, index: int) -> None:
        """Forget without applying."""
        self.dropRequested.emit(int(index))

    # ── The wiring's side ────────────────────────────────────────────────

    def set_entries(self, entries: tuple) -> None:
        """The whole list every time. It is at most `CAPACITY` long, so a
        model reconciling deltas would be reconciling a list it can simply be
        handed."""
        entries = tuple(entries)
        if entries == self._entries:
            return
        moved = len(entries) != len(self._entries)
        self.beginResetModel()
        self._entries = entries
        self.endResetModel()
        if moved:
            self.countChanged.emit()

    def set_current(self, name: str) -> None:
        """Which preset is loaded, so `foreign` can be answered."""
        name = name or ""
        if name == self._current:
            return
        self._current = name
        if self._entries:
            self.dataChanged.emit(self.index(0, 0),
                                  self.index(len(self._entries) - 1, 0),
                                  [self.Foreign])
