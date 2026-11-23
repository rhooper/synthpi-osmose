################################################################################
# library.py — every preset we know of, as a model rather than as a property.
#
# ─── NO SQLITE IN A GETTER, AND NO SQLITE IN `data()` ───────────────────────
#
# That is the rule this file exists to keep, and it is what ends v1's browser
# rather than tuning it. There, the list is a `@Property(list)` behind
# `presetInfoChanged` — a signal that fans out to thirteen properties, three of
# which run a full-table SELECT. Qt re-evaluates a property every time its
# notify fires, so typing ONE CHARACTER into the search box rebuilt a
# several-hundred-item list of dicts and re-read the library to count the
# favourites, twice.
#
# A `QAbstractListModel` over an in-memory list fixes the shape instead of the
# symptom. A filter change is one `beginResetModel`/`endResetModel`; `data()` is
# an index into a list; and the rows arrive from the store EXACTLY ONCE, pushed
# in by `wiring.py`, which is the only file allowed to know both sides.
#
# The consequence worth stating: **this class cannot write.** Starring a preset
# and choosing one are both REQUESTS — `favouriteRequested` and
# `recallRequested` — because the store is the engine's and the wire is the
# driver's. It is also what lets every test in `test_library.py` run against a
# plain list with no database anywhere.
#
# ─── TWO LISTS, AND THE DIFFERENCE MATTERS AT EVERY EDGE ────────────────────
#
# `_rows` is the whole library; `_shown` is what survives the search, the
# filters and the favourites toggle. Counts that describe the LIBRARY read
# `_rows` — `favouriteCount` is "show me my 12", so filtering down to nothing
# must not report that you have none — and only `rowCount`/`data` read `_shown`.
#
# ─── A FILTER IS AND, NEVER OR ──────────────────────────────────────────────
#
# Narrowing is what the chips are for. With OR each extra tap shows MORE, which
# is the opposite of what a filter looks like it does.
#
# ─── A SAVED SETTING IS A ROW UNDER ITS PRESET, AND HAS NO FILTERS OF ITS OWN ─
#
# `_rows` stays the library of PRESETS — every count here describes it — and
# `_settings` is the owner's saved settings, filed by slot. `_shown` is the one
# list the delegate reads, and a setting is an entry in it straight after its
# preset's row. It carries the PRESET's address, name and tags (the delegate
# draws it under that preset and a tag filter has to mean the same thing for
# both) and is never the CURRENT row: what is loaded is the preset, and the
# applied setting is `CurrentPreset.setting`.
#
# A setting is shown only when its preset row is. The star, the tag chips and
# the category menu all decide about the PRESET; the search is the one thing a
# setting can answer for itself, so typing a setting's name finds it AND keeps
# the preset above it, and typing a preset's name keeps every setting under it.
# A setting whose slot has no shown row — a re-scan replaced the row, an import
# landed first — is simply not drawn, and nothing here raises for it.
################################################################################

from dataclasses import dataclass

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    Qt,
    Signal,
    Slot,
)

from ...core import tags as preset_tags

#: The longest search the box will hold. A touch keyboard can be held down, and
#: this is longer than any name in the scanned library.
SEARCH_LIMIT = 24

#: How many attribute chips a browser row shows. What it IS and what it is
#: LIKE; Matrix and Setting codes describe construction and would be noise at
#: this size.
ROW_ATTRIBUTES = 5


@dataclass(frozen=True)
class _SettingEntry:
    """One saved setting as a row of the shown list, with its preset's row.

    A pair rather than a copy of the preset's fields, so a delegate reading
    `tags` or `favourite` off a setting is reading the PRESET'S, and the two
    cannot drift.
    """

    setting: object
    preset: object


class Library(QAbstractListModel):
    """Every preset we know of, filtered, for the browser.

    Registered as `Library` under `import Osmose`. Wired by `wiring.py`, which
    reads `store.ordered()` on `LibraryChanged` and hands the rows in, and which
    connects `recallRequested` and `favouriteRequested` back to the engine.
    """

    # Roles. `bank`/`program` are -1 rather than absent for an unplaced preset,
    # so a delegate binding never reads `undefined` — and -1 rather than 0,
    # which is a real slot.
    BANK = Qt.UserRole + 1
    PROGRAM = Qt.UserRole + 2
    NAME = Qt.UserRole + 3
    AUTHOR = Qt.UserRole + 4
    TAGS = Qt.UserRole + 5
    CATEGORY = Qt.UserRole + 6
    ATTRIBUTES = Qt.UserRole + 7
    FAVOURITE = Qt.UserRole + 8
    PLACED = Qt.UserRole + 9
    CURRENT = Qt.UserRole + 10
    # A saved setting's row. `settingId` is -1 on a preset's, as `bank` is.
    IS_SETTING = Qt.UserRole + 11
    SETTING_ID = Qt.UserRole + 12
    SETTING_NAME = Qt.UserRole + 13

    _ROLE_NAMES = {
        BANK: b"bank", PROGRAM: b"program", NAME: b"name", AUTHOR: b"author",
        TAGS: b"tags", CATEGORY: b"category", ATTRIBUTES: b"attributes",
        FAVOURITE: b"favourite", PLACED: b"placed", CURRENT: b"current",
        IS_SETTING: b"isSetting", SETTING_ID: b"settingId",
        SETTING_NAME: b"settingName",
    }

    #: The browse state moved: the search text, the filters, the star toggle.
    browseChanged = Signal()
    #: The library itself changed — counts, menus, what is in it.
    libraryChanged = Signal()
    #: WHERE the loaded preset is in the shown list moved. Its own signal
    #: rather than `browseChanged`, because three separate things move it — a
    #: preset change, a filter, a whole new library — and folding it into any
    #: one of those makes that signal mean something it does not say.
    currentChanged = Signal()
    #: A tag chip was tapped somewhere that wants the browser opened on it.
    browseRequested = Signal()
    #: Load this slot. Connected to `engine.recall`.
    recallRequested = Signal(int, int)
    #: Move this preset's star. Connected to `engine.set_favourite`.
    favouriteRequested = Signal(int, int, bool)
    #: Recall this saved setting. Connected to `engine.recall_setting`.
    settingRecallRequested = Signal(int)
    #: Rename / delete this saved setting. The store's, through the wiring.
    settingRenameRequested = Signal(int, str)
    settingDeleteRequested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: list = []
        self._shown: list = []
        #: The saved settings, by slot — `(bank, program)` to the rows the
        #: store answered in, in the order it answered them.
        self._settings: dict[tuple[int, int], list] = {}
        self._search = ""
        self._filters: set[str] = set()
        self._favourites_only = False
        self._current = ""
        self._slots_unscanned = 0
        self._slots_empty = 0

    # ── The model proper ─────────────────────────────────────────────────

    def roleNames(self) -> dict:
        return {role: QByteArray(name) for role, name in self._ROLE_NAMES.items()}

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._shown)

    def data(self, index, role=Qt.DisplayRole):
        """An index into a list. No query, no allocation beyond the value."""
        if not index.isValid() or not 0 <= index.row() < len(self._shown):
            return None
        item = self._shown[index.row()]
        is_setting = isinstance(item, _SettingEntry)
        row = item.preset if is_setting else item

        # The three that are the setting's own, and the one that is not
        # CURRENT: a setting is never the loaded row.
        if role == self.IS_SETTING:
            return is_setting
        if role == self.SETTING_ID:
            return item.setting.id if is_setting else -1
        if role == self.SETTING_NAME:
            return item.setting.name if is_setting else ""
        if role == self.NAME:
            return row.name or ""
        if role == self.AUTHOR:
            return row.author or ""
        if role == self.PLACED:
            return bool(row.placed)
        if role == self.BANK:
            return row.bank if row.placed else -1
        if role == self.PROGRAM:
            return row.program if row.placed else -1
        if role == self.FAVOURITE:
            return bool(row.favourite)
        if role == self.TAGS:
            return list(row.tags or [])
        if role == self.CATEGORY:
            return preset_tags.category_of(row.tags)
        if role == self.ATTRIBUTES:
            # What it IS and what it is LIKE, and no more than fit.
            return [{"code": code, "name": preset_tags.expand(code)}
                    for code in (row.tags or [])
                    if preset_tags.GROUP_OF.get(code) in ("Type", "Character")
                    ][:ROW_ATTRIBUTES]
        if role == self.CURRENT:
            return (not is_setting
                    and (row.name or "").strip().lower() == self._current)
        return None

    # ── What the wiring puts in ──────────────────────────────────────────

    def set_rows(self, rows) -> None:
        """The whole library, from the store. Read there ONCE per change.

        The browse state SURVIVES it: a star toggled mid-browse republishes the
        library, and clearing the search box there would empty it under
        somebody's finger.
        """
        self._rows = list(rows)
        self._refilter()
        self.libraryChanged.emit()
        self.currentChanged.emit()

    def setSettings(self, settings) -> None:
        """The owner's saved settings, from the store. Read there once per
        change, and filed by slot here so `_refilter` does not search them.

        A SEPARATE CALL FROM `set_rows`, and the order between them does not
        matter: neither reads the other's list until `_refilter`, which both
        end with. The browse state survives it, as it survives a new library.
        """
        filed: dict[tuple[int, int], list] = {}
        for setting in settings:
            filed.setdefault((setting.bank, setting.program), []).append(setting)
        self._settings = filed
        self._refilter()

    @Slot(int, result=str)
    def setting_name(self, setting_id: int) -> str:
        """What this setting is called now, or "" — for the wiring, which has
        to know whether an edit touched the one on the panel, and for the
        RENAME/DELETE modal, which is handed only the id."""
        for group in self._settings.values():
            for setting in group:
                if setting.id == setting_id:
                    return setting.name
        return ""

    @Slot(int, int, result=str)
    def suggestSettingName(self, bank: int, program: int) -> str:
        """"setting N", N the lowest number this slot's settings leave free.

        For the SAVE modal's prefill. Asked when it opens rather than bound:
        it is one answer for one decision, and a binding would re-run it on
        every library change while nobody is looking. Matched without regard
        to case, as the store's own uniqueness is — "Setting 1" takes 1.
        """
        taken = {(s.name or "").strip().casefold()
                 for s in self._settings.get((bank, program), [])}
        number = 1
        while f"setting {number}" in taken:
            number += 1
        return f"setting {number}"

    def set_current(self, name: str) -> None:
        """Which preset is loaded, matched by NAME — all a dump gives us.

        Stripped and lowered once here rather than per row in `data()`: this is
        compared against every visible row on every repaint.
        """
        wanted = (name or "").strip().lower()
        if wanted == self._current:
            return
        self._current = wanted
        if self._shown:
            # ONE role over every row, not a reset. The rows have not changed —
            # a reset would drop the browser's scroll position on every preset
            # change, which is a thing that happens while you are scrolling.
            self.dataChanged.emit(self.index(0, 0),
                                  self.index(len(self._shown) - 1, 0),
                                  [self.CURRENT])
        self.currentChanged.emit()

    def set_slots(self, unscanned: int, empty: int) -> None:
        """Two counts the STORE works out, carried rather than re-derived.

        `unscanned` could be arithmetic here — total, less the empties, less the
        placed rows — and it must not be: `store.unscanned_slots()` already
        answers it exactly, off an index, and a second definition of one fact is
        a second thing to get wrong. The store's is the sharper answer too. It
        is "not in `scanned_slots()`", where the arithmetic would disagree the
        moment a slot is both placed and later recorded empty.
        """
        if (unscanned, empty) == (self._slots_unscanned, self._slots_empty):
            return
        self._slots_unscanned, self._slots_empty = int(unscanned), int(empty)
        self.libraryChanged.emit()

    # ── Searching ────────────────────────────────────────────────────────

    @Property(str, notify=browseChanged)
    def search(self) -> str:
        return self._search

    @Slot(str)
    def setSearch(self, text: str) -> None:
        text = (text or "")[:SEARCH_LIMIT]
        if text != self._search:
            self._search = text
            self._refilter()
            self.browseChanged.emit()

    @Slot(str)
    def appendSearch(self, character: str) -> None:
        self.setSearch(self._search + character)

    @Slot()
    def backspace(self) -> None:
        self.setSearch(self._search[:-1])

    # ── Filtering ────────────────────────────────────────────────────────

    @Property(list, notify=browseChanged)
    def activeFilters(self) -> list[str]:
        return sorted(self._filters)

    @Slot(str)
    def toggleFilter(self, code: str) -> None:
        self._filters.symmetric_difference_update({code})
        self._refilter()
        self.browseChanged.emit()

    @Slot(str)
    def clearFilterGroup(self, group: str) -> None:
        """Drop every filter belonging to one tag group, in ONE go.

        Not by the menu emitting `toggled` for each of its own selections: that
        is one reset per code, and a several-hundred-row list re-filtered and
        re-laid-out two or three times for a single tap.

        The group is looked up in `GROUP_OF` rather than taken from what the
        menu happens to be showing, so a code that has since left a group's list
        cannot be cleared by naming its group.
        """
        doomed = {code for code in self._filters
                  if preset_tags.GROUP_OF.get(code) == group}
        if not doomed:
            return
        self._filters -= doomed
        self._refilter()
        self.browseChanged.emit()

    @Slot()
    def clearBrowse(self) -> None:
        if not (self._search or self._filters):
            return
        self._search, self._filters = "", set()
        self._refilter()
        self.browseChanged.emit()

    @Slot(str)
    def showFilteredBy(self, code: str) -> None:
        """Browse everything sharing one tag — a tag chip's destination.

        REPLACES the whole browse state rather than adding to it: the
        alternative is a tap on "Strings" that lands in the browser still
        narrowed by whatever was last set, which between them can leave an empty
        list reading as "there are no strings".

        A code the browser cannot offer a menu for is REFUSED and moves nothing.
        Matrix and Setting are shown on the patch detail and nowhere else, so a
        filter set from one could not be seen or taken off again — a tap that
        leads somewhere you cannot leave.
        """
        if preset_tags.GROUP_OF.get(code) not in preset_tags.FILTER_GROUPS:
            return
        self._search, self._filters = "", {code}
        self._favourites_only = False
        self._refilter()
        self.browseChanged.emit()
        self.browseRequested.emit()

    @Property(list, notify=libraryChanged)
    def filterGroups(self) -> list[dict]:
        """The groups worth filtering by, carrying only codes THIS library has.

        Offering all 93 would mean most chips match nothing, and on a touch
        panel a control that cannot do anything is worse than no control. A
        two-preset fixture therefore cannot test anything about scrolling here,
        which is a real trap: every menu fits, and "does the hint appear"
        silently becomes a test of nothing.
        """
        present: set[str] = set()
        for row in self._rows:
            present.update(row.tags or ())
        groups = []
        for group in preset_tags.FILTER_GROUPS:
            codes = [{"code": code, "name": name}
                     for code, name in preset_tags.GROUPS[group]
                     if code in present]
            if codes:
                groups.append({"group": group, "codes": codes})
        return groups

    # ── Favourites ───────────────────────────────────────────────────────

    @Property(bool, notify=browseChanged)
    def favouritesOnly(self) -> bool:
        return self._favourites_only

    @Slot()
    def toggleFavouritesOnly(self) -> None:
        self._favourites_only = not self._favourites_only
        self._refilter()
        self.browseChanged.emit()

    @Slot(int, int)
    def toggleFavourite(self, bank: int, program: int) -> None:
        """ASKED FOR, never written. The star is the one field the device has
        no copy of, so the engine owns it and republishes the library."""
        row = next((r for r in self._rows
                    if r.placed and r.bank == bank and r.program == program),
                   None)
        if row is None:
            return
        self.favouriteRequested.emit(bank, program, not row.favourite)

    @Property(int, notify=libraryChanged)
    def favouriteCount(self) -> int:
        """Of the WHOLE library. It is the number beside the star toggle —
        "show me my 12" — so filtering down to nothing must not report none."""
        return sum(1 for row in self._rows if row.favourite)

    # ── Counts ───────────────────────────────────────────────────────────

    @Property(int, notify=libraryChanged)
    def totalCount(self) -> int:
        return len(self._rows)

    @Property(int, notify=currentChanged)
    def shownPresetCount(self) -> int:
        """PRESETS shown, settings left out — the left of the browser's
        `shown / total`. The grid's own `count` holds the setting cells too,
        and against a total of presets that read "611 / 609". On
        `currentChanged` because `_refilter` emits it on every rebuild."""
        return sum(1 for item in self._shown
                   if not isinstance(item, _SettingEntry))

    @Property(int, notify=currentChanged)
    def currentIndex(self) -> int:
        """Where the loaded preset is in the SHOWN list, or -1.

        So the browser can open where you already are. Opening a 592-row grid at
        the top means scrolling to find out what is loaded, every time.

        Answered here rather than by QML walking the model, which is the only
        other way: a `QAbstractListModel` has no iteration a delegate can do —
        reading row N means a `data()` call per row through the metaobject, and
        the browser would do 592 of them on every open.

        Three things move it — a preset change, a filter, a whole new library —
        so it carries its own signal. The same preset is row 300 unfiltered and
        row 2 with a tag chip down.
        """
        for index, row in enumerate(self._shown):
            if isinstance(row, _SettingEntry):
                continue
            if (row.name or "").strip().lower() == self._current:
                return index
        return -1

    @Property(int, notify=libraryChanged)
    def emptyCount(self) -> int:
        """Slots looked at and found holding nothing. An empty slot does not
        blank the device's name — it answers with whatever was already loaded —
        so this is a fingerprint comparison the scanner made, not an absence."""
        return self._slots_empty

    @Property(int, notify=libraryChanged)
    def unscannedCount(self) -> int:
        """Slots never looked at, as the STORE counts them — see `set_slots`."""
        return self._slots_unscanned

    # ── Choosing one ─────────────────────────────────────────────────────

    @Slot(int, int)
    def selectPreset(self, bank: int, program: int) -> None:
        """Load this slot. Refuses one with no address.

        The delegate greys those, and this is the second line of defence: a tap
        that got here anyway would otherwise ask the engine to recall bank -1.

        The ONE-FRAME DEFER IS NOT HERE, and that is deliberate. It belongs to
        whatever closes the browser — Qt paints no frame until the JS call stack
        unwinds, so a recall issued before the page change keeps the browser on
        screen through a model rebuild that is about to be thrown away. See
        `wiring.py`, which arms it on the shell's own tick rather than adding a
        third timer.
        """
        if bank < 0 or program < 0:
            return
        self.recallRequested.emit(bank, program)

    @Slot(int)
    def selectSetting(self, setting_id: int) -> None:
        """Recall this saved setting — its preset, then what it changed.

        A request, like `selectPreset`. An id this list does not hold is
        refused here and asks for nothing: a delegate that outlived its row is
        the only way to get one.
        """
        if self.setting_name(setting_id):
            self.settingRecallRequested.emit(setting_id)

    @Slot(int, str)
    def renameSetting(self, setting_id: int, name: str) -> None:
        if self.setting_name(setting_id):
            self.settingRenameRequested.emit(setting_id, name)

    @Slot(int)
    def deleteSetting(self, setting_id: int) -> None:
        if self.setting_name(setting_id):
            self.settingDeleteRequested.emit(setting_id)

    # ── The one place the shown list is rebuilt ──────────────────────────

    def _refilter(self) -> None:
        """A reset when the SHOWN rows themselves move; a role update when
        they do not.

        A reset rather than per-row insert/remove signals when they genuinely
        do move: a filter change moves most of a several-hundred-row list, and
        hundreds of signals for one tap is what this class exists to stop.

        But `set_rows()` calls this on EVERY library change, including a star
        toggled mid-browse — which republishes the whole library and used to
        reset every time, dropping the GridView's scroll position exactly the
        way `set_current()`'s own comment already warns a reset would for a
        preset change. Toggling a favourite (with `favouritesOnly` off, and
        the toggled preset still matching the current search/filters) moves no
        row's MEMBERSHIP or ORDER — only its own FAVOURITE role — so it now
        takes the identical fast path `set_current()` already does. A search
        or filter change that genuinely narrows or reorders the list still
        resets, unchanged.
        """
        new_shown = self._build_shown()
        if self._same_shape(self._shown, new_shown):
            self._shown = new_shown
            if self._shown:
                self.dataChanged.emit(self.index(0, 0),
                                      self.index(len(self._shown) - 1, 0),
                                      list(self._ROLE_NAMES))
        else:
            self.beginResetModel()
            self._shown = new_shown
            self.endResetModel()
        self.currentChanged.emit()

    @staticmethod
    def _row_key(row):
        """What makes one row the SAME row across a re-filter — an address
        for a placed preset, its name otherwise (all an unplaced one has;
        see `Row.placed`), and the setting's id for a setting."""
        if isinstance(row, _SettingEntry):
            return ("setting", row.setting.id)
        return (row.bank, row.program) if row.placed else row.name

    def _same_shape(self, old_rows: list, new_rows: list) -> bool:
        """Same rows, same order. Content may still differ — that is exactly
        what the role update this guards is FOR."""
        if len(old_rows) != len(new_rows):
            return False
        return all(self._row_key(a) == self._row_key(b)
                   for a, b in zip(old_rows, new_rows))

    def _build_shown(self) -> list:
        """Each preset that survives, and under it the settings that do.

        The search is the only question a setting answers for itself — see the
        header — so it is decided here, where the preset's own answer to it is
        in hand, and `_matches` keeps to the questions about the preset.
        """
        needle = self._search.lower()
        shown: list = []
        for row in self._rows:
            if not self._matches(row):
                continue
            settings = self._settings.get((row.bank, row.program), ()) \
                if row.placed else ()
            if not needle or needle in (row.name or "").lower():
                shown.append(row)
                shown.extend(_SettingEntry(s, row) for s in settings)
                continue
            hits = [s for s in settings if needle in (s.name or "").lower()]
            if hits:
                shown.append(row)
                shown.extend(_SettingEntry(s, row) for s in hits)
        return shown

    def _matches(self, row) -> bool:
        """Whether the PRESET passes the star and the tag filters.

        Not the search: a preset can be shown only because one of its settings
        matched it, which `_build_shown` knows and this does not.
        """
        if self._favourites_only and not row.favourite:
            return False
        # AND, never OR — see the header.
        return self._filters.issubset(set(row.tags or ()))
