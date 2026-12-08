################################################################################
# params.py — the parameter map, as QML sees it.
#
# ─── WHY THIS KILLS `Bridge.revision` STRUCTURALLY ──────────────────────────
#
# v1's `paramsFor(page)` is a `@Slot`, and a Slot CANNOT NOTIFY. So `revision`
# exists purely to give QML something to re-read — `readonly property var items:
# { if (bridge.revision < 0) return []; ... }`, a reference to a counter placed
# in a binding to make the binding depend on it — and every code path that
# changes a value or a label has to remember to bump it.
#
# `Bridge.set_slider_macro` carries a nine-line comment about the day one path
# forgot: the slider link learned from a dump sat invisible until some unrelated
# change forced a rebind, and the patch detail opened saying the slider drives
# "nothing".
#
# **A slot returning a stable MODEL OBJECT does not need to notify.** The object
# notifies through `dataChanged`, which delegates consume natively. Forgetting
# to bump something cannot freeze anything, because there is nothing to bump.
#
# It is also the fix for the query storm. `dataChanged(row, row, [Value])`
# repaints ONE delegate; v1's `valuesReset` re-evaluates the whole page, and a
# drag emits at frame rate.
#
# ─── THE MODEL FILTERS, NOT THE VIEW ─────────────────────────────────────────
#
# An FX algorithm the device has fewer dials for leaves those controls out of
# the row entirely — a row of live controls should not contain furniture, and an
# empty square still asks to be read and still invites a finger. Filtering in
# the MODEL rather than in QML is what makes that an insert/remove with the
# animation and the accessibility that implies, instead of a `visible: false`
# that leaves a hole a `Row` still spaces around.
#
# ─── AND IT SENDS NOTHING ────────────────────────────────────────────────────
#
# `setValue` writes what the surface believes and EMITS `valueRequested`.
# `wiring.py` connects that to `engine.set_value`. A model that could reach the
# engine would be a model that needs one to be tested, and every invariant here
# would then be an integration test.
################################################################################

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QObject,
    Qt,
    Signal,
    Slot,
)

from ...log import logger
from ...params.loader import ParamMap
from .. import rows

log = logger("ui")


class PageModel(QAbstractListModel):
    """One YAML page, as a list of controls. Stable for the life of the app.

    STABLE IS THE WHOLE POINT: `Params.pageModel("fx")` returns the same object
    every time, so a `Repeater`'s `model:` binding is evaluated once and every
    later change arrives as `dataChanged` on the rows that moved.
    """

    ParamId = Qt.UserRole + 1
    Label = Qt.UserRole + 2
    Widget = Qt.UserRole + 3
    Lo = Qt.UserRole + 4
    Hi = Qt.UserRole + 5
    Value = Qt.UserRole + 6
    Centred = Qt.UserRole + 7
    Provisional = Qt.UserRole + 8
    Unused = Qt.UserRole + 9
    Display = Qt.UserRole + 10
    Category = Qt.UserRole + 11
    Linked = Qt.UserRole + 12
    Options = Qt.UserRole + 13
    Answered = Qt.UserRole + 14
    Bits = Qt.UserRole + 15
    Home = Qt.UserRole + 16

    #: Role → the name a delegate reads it by. These names ARE the control
    #: contract (§8.4) and `test_controls.py` asserts the three forms declare
    #: exactly them.
    ROLES = {
        ParamId: b"paramId", Label: b"label", Widget: b"widget", Lo: b"lo",
        Hi: b"hi", Value: b"value", Centred: b"centred",
        Provisional: b"provisional", Unused: b"unused", Display: b"display",
        Category: b"category", Linked: b"linked", Options: b"options",
        Answered: b"answered", Bits: b"bits", Home: b"home",
    }

    #: Roles the DELEGATE uses and the control never sees. `paramId` says which
    #: parameter moved when one does, and `widget` decides which of the three
    #: forms to load — both are `ControlSlot`'s business, and a `KnobDial` that
    #: knew its own parameter id would be a control that could address the
    #: engine. `test_controls.py` subtracts these before comparing the roles to
    #: `Control.qml`'s properties.
    ROUTING = ("paramId", "widget")

    #: The row count changed, so anything sized from it must re-measure.
    widthChanged = Signal()

    #: What a RESYNC can move. A value change touches `Value` and `Answered`
    #: only; the FX algorithm renames and recolours its neighbours and can take
    #: them out of the row altogether, a preset's macro names move both the
    #: label and the hue, and the slider link moves `Linked`.
    #:
    #: `Linked` IS ON THIS LIST BECAUSE IT WAS NOT, and the omission reproduced
    #: v1's oldest surface bug in a brand-new mechanism: the ring around the
    #: macro the Osmose's own slider drives simply did not appear. The model had
    #: it right — `Row.linked` was True — and the delegate never re-read the
    #: role, because a `dataChanged` that names roles tells a delegate to
    #: re-read EXACTLY THOSE. Caught by `--compare macros`, which is what that
    #: gate is for; no test asserted it and none would have.
    INFLUENCED = [Label, Category, Unused, Options, Linked]

    def __init__(self, page_id: str, params, deriver: rows.Deriver,
                 *, drop_unused: bool = True, parent=None):
        super().__init__(parent)
        self._page_id = page_id
        #: Every parameter the page declares, in the YAML's order — including
        #: the ones currently filtered out, because an algorithm change has to
        #: be able to bring them back.
        self._declared = tuple(params)
        self._deriver = deriver
        #: THE CONTROL ROW AND THE PATCH DETAIL WANT OPPOSITE THINGS FROM THE
        #: SAME PAGE, which is the whole reason this flag exists.
        #:
        #: A dial the loaded FX algorithm has not got is FURNITURE on the row —
        #: an empty square that still asks to be read and still invites a
        #: finger — so the row leaves it out. On the detail it is a FACT, and
        #: one of the more useful ones: the page exists to say what this sound
        #: is made of, and "this algorithm does not have a damping control" is
        #: part of that. v1 draws it named and struck through with a dash.
        #:
        #: So the detail cannot be served by the row's model, and the discovery
        #: that it cannot is what decided the shape of B5's second half. One
        #: class with one flag rather than two classes: the difference between
        #: the two views is this line, and stating it twice is how they drift.
        self._drop_unused = bool(drop_unused)
        self._answered: dict[str, bool] = {p.id: False for p in self._declared}
        self._rows: list[rows.Row] = []
        #: param id -> its index in `_rows`. See `row_for`.
        self._at: dict[str, int] = {}
        self._rebuild()

    # ── Qt's side ────────────────────────────────────────────────────────

    def roleNames(self) -> dict:
        return {role: QByteArray(name) for role, name in self.ROLES.items()}

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        """NO DERIVATION HERE, and no store call anywhere near it.

        `data()` is called once per role per delegate per repaint. Everything it
        returns was computed when something actually changed.
        """
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        row = self._rows[index.row()]
        if role == self.ParamId:
            return row.id
        if role == self.Label:
            return row.label
        if role == self.Widget:
            return row.widget
        if role == self.Lo:
            return row.lo
        if role == self.Hi:
            return row.hi
        if role == self.Value:
            return row.value
        if role == self.Centred:
            return row.centred
        if role == self.Provisional:
            return row.provisional
        if role == self.Unused:
            return row.unused
        if role == self.Display:
            return row.display
        if role == self.Category:
            return row.category
        if role == self.Linked:
            return row.linked
        if role == self.Options:
            return row.options
        if role == self.Answered:
            return self._answered.get(row.id, False)
        if role == self.Bits:
            return row.bits
        if role == self.Home:
            return row.home
        return None

    # ── Reading it from Python ───────────────────────────────────────────

    @Property(str, constant=True)
    def pageId(self) -> str:
        return self._page_id

    def ids(self) -> list[str]:
        """The visible controls, in order. What the layout tests measure."""
        return [row.id for row in self._rows]

    #: A discrete control takes TWO slots: its options are names rather than
    #: numbers, and a name needs the room.
    SPAN = {"segmented": 2}

    @Property(int, notify=widthChanged)
    def slotCount(self) -> int:
        """How many slot-widths this row occupies.

        Published so `ControlRow` can size itself with arithmetic instead of
        walking its own delegates. Counting delegates is the trap: a `Repeater`
        is ITSELF a child of its parent, so `children.length` is one more than
        the number of rows, and dividing a row by it once made every scan option
        a quarter of the width instead of a third.
        """
        return sum(self.SPAN.get(row.widget, 1) for row in self._rows)

    def answered(self, param_id: str) -> bool:
        """Did the instrument speak for this reading, or did we?"""
        return self._answered.get(param_id, False)

    def row_for(self, param_id: str) -> int:
        """Where a control sits, or -1.

        A DICT, rebuilt whenever the rows move. It was a linear scan, and the
        profile on the Pi counted 18,900 of them for 2,065 real changes — the
        scan itself was cheap and there were three hundred times too many.
        """
        return self._at.get(param_id, -1)

    # ── Changes ──────────────────────────────────────────────────────────

    def value_changed(self, param_id: str) -> None:
        """One control moved. ONE delegate repaints.

        Silent if the control is not on this page or is currently filtered out —
        which is not an error: every page model is told about every value, and
        that is cheaper than working out which pages care.
        """
        index = self.row_for(param_id)
        if index < 0:
            return
        row = self._rows[index]
        value = self._deriver.values.get(param_id, row.value)
        if value == row.value:
            return
        # `replace`, NOT `deriver.row()`. Rebuilding the whole Row to change one
        # integer re-ran the label priority, both algorithm scans and the
        # options comprehension — 0.43 s of a 1.44 s profile on the Pi, to
        # produce a row identical in every field but this one. Nothing else CAN
        # have changed: a value change is not an influencer change, and one that
        # is goes through `resync`.
        self._rows[index] = row.with_value(value)
        at = self.index(index, 0)
        self.dataChanged.emit(at, at, [self.Value])

    def answered_changed(self, param_id: str) -> None:
        index = self.row_for(param_id)
        if index < 0:
            return
        at = self.index(index, 0)
        self.dataChanged.emit(at, at, [self.Answered])

    def set_answered(self, param_id: str, answered: bool) -> None:
        if self._answered.get(param_id) == answered:
            return
        self._answered[param_id] = answered
        self.answered_changed(param_id)

    def resync(self) -> None:
        """Something an influencer touched: relabel, recolour, refilter.

        Insertions and removals go through `beginInsertRows`/`beginRemoveRows`
        one at a time. `beginResetModel` would be four lines shorter and would
        destroy and rebuild every delegate on the page — on a change that
        typically moves ONE of them, and on a 1 GB Pi.
        """
        wanted = self._wanted()
        wanted_ids = [p.id for p in wanted]
        structural = False

        # Removals first, from the end, so earlier indices stay valid.
        for index in range(len(self._rows) - 1, -1, -1):
            if self._rows[index].id not in wanted_ids:
                self.beginRemoveRows(QModelIndex(), index, index)
                del self._rows[index]
                self.endRemoveRows()
                structural = True

        # Then insertions, in the order the page declares them.
        for position, param in enumerate(wanted):
            if position < len(self._rows) and self._rows[position].id == param.id:
                continue
            self.beginInsertRows(QModelIndex(), position, position)
            self._rows.insert(position, self._deriver.row(param))
            self.endInsertRows()
            structural = True

        if structural:
            self._reindex()
            self.widthChanged.emit()

        # Then everything that merely CHANGED. One span rather than one
        # emission per row: a delegate re-reads only the roles it was told
        # about, and the page is at most eight controls wide.
        if not self._rows:
            return
        changed, moved = [], False
        for index, existing in enumerate(self._rows):
            fresh = self._deriver.row(self._param(existing.id))
            if fresh != existing:
                moved = True
            changed.append(fresh)
        self._rows = changed
        self._reindex()
        if moved:
            self.dataChanged.emit(self.index(0, 0),
                                  self.index(len(self._rows) - 1, 0),
                                  self.INFLUENCED + [self.Value, self.Home])

    def _wanted(self) -> list:
        """The parameters this model shows, in the page's declared order.

        The ONE place `drop_unused` is read, so `_rebuild` and `resync` cannot
        come to disagree about what the model holds — which would present as a
        page that is right until an algorithm changes and then never recovers.
        """
        if not self._drop_unused:
            return list(self._declared)
        return [p for p in self._declared if not self._deriver.is_unused(p)]

    def _rebuild(self) -> None:
        self._rows = [self._deriver.row(p) for p in self._wanted()]
        self._reindex()

    def _reindex(self) -> None:
        self._at = {row.id: index for index, row in enumerate(self._rows)}

    def _param(self, param_id: str):
        for param in self._declared:
            if param.id == param_id:
                return param
        raise KeyError(param_id)


class Params(QObject):
    """The parameter map and the values in it. Registered as `Params`."""

    tintChanged = Signal()
    askedChanged = Signal()
    #: A finger moved something. `wiring.py` connects this to
    #: `engine.set_value`; nothing here knows an engine exists.
    valueRequested = Signal(str, int)

    def __init__(self, param_map: ParamMap, parent=None):
        super().__init__(parent)
        self._map = param_map
        self._deriver = rows.Deriver(param_map)
        self._influencers = self._deriver.influencers()
        self._tint = self._deriver.algorithm_tint()
        # Built once, in the map's order. A list of dicts rather than a model
        # because it is eight items that never change.
        self._tabs = [{"id": page.id, "label": page.label}
                      for page in param_map.tab_pages]
        #: One stable model per page, INCLUDING the persistent macro page, which
        #: has no tab and is drawn by `MacroBay`. Built eagerly: there are nine
        #: of them, they are cheap, and building on first request would put the
        #: cost on the first tap of a tab rather than on startup.
        self._pages: dict[str, PageModel] = {
            page.id: PageModel(page.id, param_map.for_page(page.id),
                               self._deriver, parent=self)
            for page in param_map.pages
        }
        #: The same pages again for the patch detail, holding the controls the
        #: row filters out. See `PageModel._drop_unused` for why the detail
        #: cannot read the row's model.
        #:
        #: A SECOND MODEL AND NOT A SLOT RETURNING DICTS — see the header of
        #: this file for why (`Bridge.revision`, and the day `set_slider_macro`
        #: forgot to bump it). These ride the same `dataChanged` the row does:
        #: there is nothing to bump and therefore nothing to forget.
        self._detail: dict[str, PageModel] = {
            page.id: PageModel(page.id, param_map.for_page(page.id),
                               self._deriver, drop_unused=False, parent=self)
            for page in param_map.pages
        }
        #: influencer id -> the page models whose rows its value can move. An
        #: FX algorithm renames the dials that carry a `dial:` number and
        #: enables or disables whatever names it in an `alt_label` or
        #: `unused_when`; nothing else on the surface can hear it.
        self._dependents: dict[str, list[PageModel]] = {}
        for name in self._influencers:
            pages = []
            for page in param_map.pages:
                params = param_map.for_page(page.id)
                depends = any(
                    (name == "fx_algorithm" and param.dial is not None)
                    or (param.alt_label is not None
                        and param.alt_label.when == name)
                    or (param.unused_when is not None
                        and param.unused_when.when == name)
                    for param in params)
                if depends:
                    pages.append(self._pages[page.id])
                    # The detail model of the same page depends on exactly the
                    # same influencers — MORE of them, if anything, since it is
                    # the one that renders `unused` rather than filtering on
                    # it. Appended here rather than in a second loop so a page
                    # cannot be on one list and off the other.
                    pages.append(self._detail[page.id])
            self._dependents[name] = pages

        #: param id -> the models that draw it: the page's row model and the
        #: page's detail model. Built once; a parameter cannot be on two PAGES,
        #: and the map would be malformed if it were.
        #:
        #: Both, always. A dump arriving while the patch detail is open must
        #: move the number on it, and telling only the row would leave the
        #: modal showing the values as they stood when it opened — stale in the
        #: one place somebody went looking for the truth.
        self._pages_of: dict[str, list[PageModel]] = {
            param.id: [self._pages[page.id], self._detail[page.id]]
            for page in param_map.pages
            for param in param_map.for_page(page.id)
        }

        # ── The "BEND & PEDALS" summary — a CURATED subset, not a page ──────
        #
        # `PatchDetail.qml`'s summary column reads `Params.detailModel(page)`
        # wherever it wants a WHOLE page's controls — `macroPage` for
        # PERFORMANCE, `eqPage` for EQ — because those pages hold exactly what
        # the column wants. `bend_range` and `preserve_bend` do not have that
        # property any more: the 2026-08-06 Playing/Voice merge put them on
        # `playing`, which the summary must NOT show in full (Mono, Interval,
        # Middle C, Priority, Headphone, Line Out alongside them), so a THIRD
        # model — built from the same two `Param` objects and the same
        # `Deriver`, never a page of its own — is what keeps the summary at
        # exactly the two rows it always had.
        self._bend_summary = PageModel(
            "bend_range_summary",
            [param_map.by_id("bend_range"), param_map.by_id("preserve_bend")],
            self._deriver, drop_unused=False, parent=self)
        # Told about both parameters exactly as their real page's row and
        # detail models are — a dump landing while this is on screen must
        # move it too, and `preserve_bend`'s `alt_label` names ITSELF, so its
        # own resync list has to carry this model as well or the caveat here
        # would go stale the moment the switch is tapped.
        for param_id in ("bend_range", "preserve_bend"):
            self._pages_of[param_id].append(self._bend_summary)
        self._dependents.setdefault("preserve_bend", []).append(self._bend_summary)

    # ── The map ──────────────────────────────────────────────────────────

    @Property(list, constant=True)
    def tabs(self) -> list[dict]:
        """Every page that gets a tab, `{id, label}`, in the YAML's order.

        `constant=True` because it genuinely is: the map is read once at
        startup. v1 declares `tabsChanged` and never emits it — the signal
        exists only because PySide2 rejects `constant` on a decorator Property.

        The ordering is NOT done here. `tabs` is a faithful account of the map;
        where a tab is DRAWN — PRESETS at the head of the strip, in full white —
        is the header's business. A model that reordered would make `hasPage`
        and the strip two views of a list that can disagree.
        """
        return list(self._tabs)

    @Property(int, constant=True)
    def macroCount(self) -> int:
        """How many controls the always-visible bay holds.

        `AppShell` computes the macro rule from it — the vertical the preset
        panel ends at and the tab strip begins at — so the header can be laid
        out without the bay existing.
        """
        page = self._map.persistent_page
        return len(self._map.for_page(page.id)) if page else 0

    @property
    def page_ids(self) -> tuple[str, ...]:
        """The ids `ViewState` validates destinations against.

        A plain Python property, NOT a `Property`: QML has `tabs` and does not
        need a second view of the same list.
        """
        return tuple(page.id for page in self._map.tab_pages)

    @Slot(str, result=QObject)
    def pageModel(self, page_id: str) -> PageModel | None:
        """The stable model for a page. The same object every time."""
        return self._pages.get(page_id)

    @Slot(str, result=QObject)
    def detailModel(self, page_id: str) -> PageModel | None:
        """The same page for the patch detail, keeping the unused controls.

        A DIFFERENT OBJECT FROM `pageModel`, and asserted to be: handing the
        detail the row's model would silently drop exactly the rows the detail
        exists to name. See `PageModel._drop_unused`.
        """
        return self._detail.get(page_id)

    @Slot(result=QObject)
    def bendSummaryModel(self) -> PageModel:
        """`bend_range` and `preserve_bend`, and never the other six controls
        Playing also holds. See the comment in `__init__` — `PatchDetail.qml`'s
        "BEND & PEDALS" summary is the one caller, and it wants exactly these
        two whatever else the Playing page grows.
        """
        return self._bend_summary

    @property
    def persistent_page(self) -> str:
        page = self._map.persistent_page
        return page.id if page else ""

    @Property(str, constant=True)
    def macroPage(self) -> str:
        """The page the always-visible bay draws. `MacroBay` binds to it."""
        return self.persistent_page

    # ── Colour ───────────────────────────────────────────────────────────

    @Property(str, notify=tintChanged)
    def algorithmTint(self) -> str:
        """The colour of the FX algorithm loaded.

        The FX page borrows it for its wells and labels, so the page has an
        identity you recognise before reading a word of it — a page identity
        that costs no pixels.
        """
        return self._tint

    # ── The answered ring ────────────────────────────────────────────────

    @Property(int, notify=askedChanged)
    def askedCount(self) -> int:
        """How many readings on this instrument are OURS rather than its.

        A closed ring around a reading means the instrument said so; an open one
        means we did. This is the header's summary of the open ones — `4 ASKED`.
        At zero the clause is not drawn, which is the settled state and is
        therefore the quietest.
        """
        return sum(1 for page in self._pages.values() for param_id in page.ids()
                   if not page.answered(param_id))

    # ── A finger ─────────────────────────────────────────────────────────

    @Slot(str, int)
    def setValue(self, param_id: str, value: int) -> None:
        """A control moved. Clamp, store, open its ring, and ask.

        THE RING OPENS HERE and closes in `apply()`. Between the two, the
        reading on screen is a belief: the device has not echoed it, and if it
        refuses the value the reading is what moves when the next dump lands.
        """
        try:
            param = self._map.by_id(param_id)
        except KeyError:
            return          # a stale binding during a page swap; nothing to do

        value = max(param.lo, min(param.hi, int(value)))
        if self._deriver.values.get(param_id) == value:
            return
        self._deriver.values[param_id] = value
        self._announce_value(param_id)
        self._set_answered({param_id: False})
        self.valueRequested.emit(param_id, value)
        if param_id in self._influencers:
            self._resync_pages()

    @Slot(str, result=int)
    def value(self, param_id: str) -> int:
        return self._deriver.values.get(param_id, 0)

    # ── The instrument ───────────────────────────────────────────────────
    # Wiring only: no `@Slot`, so QML cannot reach them.

    def apply(self, values: dict[str, int]) -> None:
        """Values the instrument reported. Every ring they touch CLOSES.

        CLAMPED, exactly as `setValue` clamps. Not every parameter runs 0–127:
        `transpose` is 36–84, so a 24 arriving for it gives a fraction of −0.25
        and draws a knob a quarter-turn PAST its own end — a shape that is not a
        reading of anything. Left unclamped it also flows onward, since
        `askedCount` and the patch detail read the same store of values.

        An out-of-range value means the parameter map is wrong about that
        control, which is worth knowing, so it is said at debug rather than
        swallowed. Not at info: a dump carries thirty-five values and the idle
        poll asks for one every ten seconds.
        """
        moved = []
        for param_id, value in values.items():
            if param_id not in self._deriver.values:
                continue
            param = self._map.by_id(param_id)
            clamped = max(param.lo, min(param.hi, int(value)))
            if clamped != int(value):
                log.debug("%s reported %s, outside its %d..%d — clamped to %d",
                          param_id, value, param.lo, param.hi, clamped)
            if self._deriver.values[param_id] != clamped:
                self._deriver.values[param_id] = clamped
                moved.append(param_id)
        for param_id in moved:
            self._announce_value(param_id)
        # Every id the dump SPOKE FOR, not only the ones that moved: a value
        # the device confirmed unchanged is just as confirmed as one it
        # corrected, and an unmoved reading left showing an open ring would say
        # the dump had not answered for it.
        self._set_answered({param_id: True for param_id in values
                            if param_id in self._deriver.values})
        # ON `moved`, NOT ON `values`. Every dump carries `fx_algorithm`, so
        # testing what the dump MENTIONS meant relabelling and refiltering all
        # nine pages ten seconds apart forever, for a value that had not
        # changed since the last time. What renames a dial is the algorithm
        # BECOMING something else.
        shifted = [param_id for param_id in moved
                   if param_id in self._influencers]
        if shifted:
            self._resync_pages(shifted)

    def apply_labels(self, labels: dict[str, str]) -> None:
        """What the preset calls its macros. Renames and RECOLOURS them.

        A macro's family is read from the name the preset gave it, so a label
        change moves the hue as well — which is why this goes through the same
        resync an influencer does rather than touching one role.
        """
        if labels == self._deriver.labels:
            return
        self._deriver.labels = dict(labels)
        self._resync_pages()

    def set_homes(self, homes: dict[str, int]) -> None:
        """What each control held as the loaded preset loaded, WHOLE — the
        value a double tap on a dial restores. Clamped as `apply` clamps."""
        clamped = {}
        for param_id, value in homes.items():
            if param_id not in self._deriver.values:
                continue
            param = self._map.by_id(param_id)
            clamped[param_id] = max(param.lo, min(param.hi, int(value)))
        if clamped != self._deriver.homes:
            self._deriver.homes = clamped
            self._resync_pages()

    def set_slider_macro(self, macro: int | None) -> None:
        """Which macro the Osmose's own slider drives, or None.

        v1 forgot to notify on this path and the link sat invisible until some
        unrelated change forced a rebind — the patch detail opened saying the
        slider drives "nothing". There is nothing to forget here: `linked` is a
        role, and `resync` emits it.
        """
        wanted = f"macro_{macro}" if macro else ""
        if wanted != self._deriver.slider_macro:
            self._deriver.slider_macro = wanted
            self._resync_pages()

    @property
    def slider_param_id(self) -> str:
        """The linked macro as a PARAMETER ID, or "".

        Plain Python and not a `Property`, because QML has no use for it —
        `linked` is a role on the row. It exists so `CurrentPreset` can carry
        the same string for the patch detail's "the slider drives …" line
        without a second copy of the `macro_N` spelling, which is already in
        four places across the two packages.
        """
        return self._deriver.slider_macro

    # ── Housekeeping ─────────────────────────────────────────────────────

    def _announce_value(self, param_id: str) -> None:
        """Tell the ONE page this parameter is on.

        It used to tell all nine, on the reasoning that asking which page cares
        costs more than letting eight of them decline. On the Pi that reasoning
        was worth 0.65 s of a 1.44 s profile: 18,585 `value_changed` calls for
        2,065 real changes. A parameter belongs to exactly one page, and
        `_pages_of` says which — the row's model and the detail's, which are
        two views of that one page and never of two.
        """
        for page in self._pages_of.get(param_id, ()):
            page.value_changed(param_id)

    def _set_answered(self, answers: dict[str, bool]) -> None:
        """Move the rings, and say so only if the COUNT moved.

        `askedCount` walks every row on every page, so it is read once at each
        end rather than per parameter — and the pages are addressed through
        `_pages_of` for the same reason `_announce_value` is.

        THE COUNT STILL WALKS `_pages` ALONE. Every parameter now has two
        models and both are told, so counting over both would report twice the
        open rings — `4 ASKED` reading 8, in the header, permanently. The rings
        are held in step rather than only on the row because a ring is a fact
        about a reading, and the detail draws readings.
        """
        before = self.askedCount
        for param_id, answered in answers.items():
            for page in self._pages_of.get(param_id, ()):
                page.set_answered(param_id, answered)
        if self.askedCount != before:
            self.askedChanged.emit()

    def _resync_pages(self, influencers=None) -> None:
        """Relabel and refilter the pages that DEPEND on what moved.

        All of them when `influencers` is None — a preset's macro names and the
        slider link can touch any page, and both are rare. But an FX algorithm
        change is neither rare nor wide: it renames the FX row and nothing else,
        and resyncing all nine cost 0.38 s of a 1.1 s profile on the Pi, eight
        ninths of it rebuilding rows that could not have changed.
        """
        if influencers is None:
            affected = list(self._pages.values()) + list(self._detail.values())
        else:
            affected = {id(page): page for name in influencers
                        for page in self._dependents.get(name, ())}.values()
        for page in affected:
            page.resync()
        tint = self._deriver.algorithm_tint()
        if tint != self._tint:
            self._tint = tint
            self.tintChanged.emit()
