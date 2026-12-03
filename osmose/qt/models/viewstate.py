################################################################################
# viewstate.py — what is on screen, and what is on top of it.
#
# Which page, which modals are up, and the two things derived from those. It is
# the smallest model here and it does the most load-bearing work, because it is
# the answer to two separate questions that used to be answered in two places.
#
# ─── ONE: IT IS WHERE `set_browsing` COMES FROM ──────────────────────────────
#
# The core holds off its ten-second idle poll while the preset browser is open,
# and it has to, for a reason that took a while to find: browsing touches
# nothing on the panel, so the idle timer counts it as idle and polls — and a
# dump takes ~1.4 s, so a poll started while somebody was scrolling was
# regularly still on the wire when the recall went out. That dump then described
# the preset you had just LEFT.
#
# In v1 the surface tells the bridge (`onBrowsingChanged: bridge.setBrowsing`)
# from `Main.qml`, which means the core's precondition is fed by a line in a
# 1,482-line QML file. Here `browsing` is a property of the object that knows
# what page is up, `browsingChanged` is a signal, and `wiring.py` connects it to
# `engine.set_browsing`. Nothing has to remember.
#
# ─── TWO: IT IS THE DRIVING SURFACE FOR TESTS AND SCREENSHOTS ────────────────
#
# `render_ui.py` and the press sweep set `ViewState.page` and `detailOpen`
# rather than poking `window.setProperty("page", ...)`. The QML tree stops being
# the API for STATE — it remains the API for geometry and presence, which is
# what a tree is actually good for. A test that reaches into the tree to set
# something is a test that breaks when the tree is rearranged, which is the
# whole business of Stage B.
#
# ─── AND `modal` IS NOT A CONVENIENCE ────────────────────────────────────────
#
# A modal must DISABLE what is behind it, not merely cover it. `Modal.qml`
# swallows mouse events with a MouseArea, and a `TapHandler` on an item below
# gets its own delivery pass that no overlay interrupts — so the patch detail's
# CLOSE button, which sits exactly over the PRESETS tab, changed page as it
# dismissed. `enabled: false` is what actually stops a pointer handler, and
# `AppShell` drives it from here. Qt Quick Controls' `Popup { modal: true }`
# has the identical hole, which is one of the two reasons this project does not
# use Controls.
################################################################################

from PySide6.QtCore import Property, QObject, Signal, Slot

from ...log import logger

log = logger("ui")

#: The page that IS the preset browser. Named once, in Python, because it is now
#: rendered in two places — as the head of the tab strip, drawn at full white —
#: and read by `browsing`. A second `"presets"` string literal is exactly how
#: those come to disagree and the tab appears in both or in neither.
BROWSE_PAGE = "presets"

#: Which segment of `InfoView` is up — the ONE full-screen destination this
#: surface has (reached from the header's INFO button, a FAULT flash, or the
#: REMOTE badge), holding what used to be reached through several separate
#: doors: `PatchDetail`'s old PRESET/CONFIG views, the old INFO band, and a
#: separate `DeviceView` screen. Each move folded an existing screen in as a
#: tab rather than growing a second full-screen destination — see CLAUDE.md's
#: own SYSTEM section for the full account.
#:
#: `diagnostics` is first and is the default landing tab (`Diagnostics.qml`'s
#: own content — the provenance pane and the LOG/WIRE toggle); `patch` is
#: PRESET (same content, same `Params.detailModel`/`matrix_view` reads
#: `PatchDetail.qml` used); `device` is `DeviceMenu.qml`'s content (status,
#: port, screensaver picker, RE-READ/SCAN), folded in 2026-08-07 in place of
#: its own `deviceOpen` flag — every former caller now sets `infoOpen =
#: True; infoView = "device"` instead, the same two-property idiom every
#: other tab already used.
#:
#: `matrix`/`formulas` (CONFIG and the standalone formula editor) passed
#: through this tuple too, briefly, before settling on `MatrixEditor.qml`'s
#: own corner toggle instead — see `osmose.qt.models.matrix.INFO_MODES` for
#: where they live now. Reaching them from here meant leaving `points` (the
#: only page that can WRITE to the instrument) and leaving again to get
#: back; the toggle removes that round trip.
#:
#: THE TUPLE IS THE GATE: `infoView`'s setter refuses an id that is not
#: here, so a stale value from a script or a control-socket client renders
#: nothing rather than silently failing.
#:
#: "INFO" IS RENAMED **SYSTEM** ON SCREEN (2026-08-07) — the label only.
#: This id, the `infoOpen`/`infoView` properties, `InfoView.qml`'s filename
#: and this whole module keep the old name: an identifier is renamed only
#: where the old name would confuse a reader, not by reflex whenever a
#: label changes.
INFO_VIEWS = ("diagnostics", "patch", "device")

#: Which account the DIAGNOSTICS segment's right-hand side is showing.
#:
#: `log` IS WHAT THE APP SAID; `wire` IS WHAT CROSSED THE CABLE. Two answers to
#: two questions about the same second, and the pane shows one at a time
#: because 462px cannot hold two lists — the arithmetic lives in
#: `Diagnostics.qml`, UNCHANGED by the 2026-08-06 consolidation that gave it
#: two siblings (PRESET, CONFIG) on the same door; the NAME did not move
#: either, because the choice it carries — LOG or WIRE — is unchanged by
#: where it is drawn.
#:
#: HERE RATHER THAN AS A QML PROPERTY, which is the convention this surface
#: keeps rather than a preference: state that a test or `render_ui.py` has to
#: put the panel into lives on a model, and the tree is for geometry and
#: presence. It also puts the reset beside `infoView`'s, where the reason for
#: it is legible — the header's FAULT flash opens `InfoView` on DIAGNOSTICS,
#: and a fault must not land on a pane showing MIDI; the same rule applies to
#: `infoView`'s own reset below.
DETAIL_PANES = ("log", "wire")

#: The screens a sideways swipe turns to, left of the ordinary display and
#: right of it: `screen` 0 is the display, 1.. are these, and the row is a
#: LOOP. Names out of `Screensaver.names` — the three pieces that draw the
#: patch and the playing, which is what makes them worth swiping to.
VISUALIZERS = ("horizon", "reactor", "constellation")


class ViewState(QObject):
    """Page and modal state. Registered as `ViewState` under `import Osmose`."""

    pageChanged = Signal()
    browsingChanged = Signal(bool)
    modalChanged = Signal()
    scanChanged = Signal()
    infoChanged = Signal()
    saveSettingChanged = Signal()
    settingActionsChanged = Signal()
    infoViewChanged = Signal()
    detailPaneChanged = Signal()
    screenChanged = Signal()

    def __init__(self, pages: list[str] | tuple[str, ...] = (), parent=None):
        super().__init__(parent)
        #: Every page the parameter map declares, in its order. THE MAP IS THE
        #: SOURCE OF TRUTH for what pages exist, so every hard-coded destination
        #: on the surface — the tempo readout jumping to `arp`, the browser
        #: leaving for wherever it came from — is validated against this. A page
        #: renamed in the YAML must not leave a navigation target pointing at
        #: nothing: `page` set to an id no tab has renders a blank surface with
        #: no way back.
        self._pages = tuple(pages)
        self._page = self._pages[0] if self._pages else ""
        self._scan_open = False
        self._info_open = False
        self._save_setting_open = False
        #: The saved setting whose RENAME/DELETE are up, or -1. An id and not
        #: a flag, because the modal has to know WHICH setting a long-press
        #: was on, and a second property set beside a flag is two writes that
        #: can be seen apart.
        self._setting_actions = -1
        self._info_view = INFO_VIEWS[0]
        self._detail_pane = DETAIL_PANES[0]
        self._screen = 0

    # ── Where you are ────────────────────────────────────────────────────

    @Property(str, notify=pageChanged)
    def page(self) -> str:
        return self._page

    @page.setter
    def page(self, page_id: str) -> None:
        self.go(page_id)

    @Property(str, constant=True)
    def browsePage(self) -> str:
        """The id of the browser page. See `BROWSE_PAGE`."""
        return BROWSE_PAGE

    @Property(list, constant=True)
    def pages(self) -> list[str]:
        return list(self._pages)

    @Slot(str, result=bool)
    def hasPage(self, page_id: str) -> bool:
        """Does the parameter map declare this page?

        Every hard-coded destination goes through it, so a page renamed in the
        YAML makes the control that pointed at it INERT rather than making the
        surface blank.
        """
        return page_id in self._pages

    @Slot(str, result=bool)
    def go(self, page_id: str) -> bool:
        """Change page, if there is one. Returns whether it happened.

        REFUSING IS LOUD. A silent refusal here is a tab that does nothing, and
        a tab that does nothing is indistinguishable on a touch panel from one
        whose finger target is in the wrong place — which this project has
        actually had. The log line names the id, so the YAML edit that caused
        it is findable.
        """
        if page_id == self._page:
            return True
        if not self.hasPage(page_id):
            log.warning("no page %r — the parameter map declares %s",
                        page_id, ", ".join(self._pages) or "none")
            return False
        was_browsing = self.browsing
        self._page = page_id
        self.pageChanged.emit()
        if self.browsing != was_browsing:
            self.browsingChanged.emit(self.browsing)
        return True

    @Property(bool, notify=browsingChanged)
    def browsing(self) -> bool:
        """The browser is up, and it has the whole panel.

        Picking a sound is not something you do while playing, so it takes the
        surface rather than sharing it with the controls.
        """
        return self._page == BROWSE_PAGE

    @Slot()
    def dismissBrowser(self) -> None:
        """Leave the browser for the first page that is not it.

        Deliberately not "wherever you came from": the browser is reached from
        nine places and returning to the last of them means what you see after
        picking a sound depends on what you last did rather than on what you
        just tapped.
        """
        for page_id in self._pages:
            if page_id != BROWSE_PAGE:
                self.go(page_id)
                return
        log.warning("nowhere to go from the browser — no other page is declared")

    # ── The matrix editor's own top-level window ─────────────────────────
    #
    # 2026-08-07: the owner's own words — "matrix should open a new window,
    # not go to a tab, so we can have more space, and the new window should
    # always be closeable via X from any subview of the matrix editor/
    # viewer." `MatrixWindow.qml` is a genuine SECOND top-level `Window`,
    # not an item inside `Main.qml`'s own — `osmose/qt/matrix_window.py`'s
    # `MatrixWindowRouter` is what shows one and hides the other, since
    # `session.sh` runs no window manager and this app is its own.
    #
    # DELIBERATELY STILL `page === "points"`, NOT A SECOND STORED FLAG. The
    # tab strip already calls `ViewState.go("points")` for the MATRIX tab
    # with no special-casing, `open_the_grid()`'s `surface.models.view.page
    # = "points"` idiom (and every test built on it) keeps working
    # unchanged, and `MatrixWindowRouter` reads this SAME property to decide
    # which window is mapped — one source of truth, computed here rather
    # than duplicated. `matrixWindowOpen` is the READS-AS-A-WINDOW name for
    # exactly that fact, so `MatrixWindow.qml`'s own close button and the
    # router's own code can say what they mean without spelling out the
    # string `"points"` a third place.
    @Property(bool, notify=pageChanged)
    def matrixWindowOpen(self) -> bool:
        return self._page == "points"

    @Slot()
    def closeMatrixWindow(self) -> None:
        """The × — universal, reachable from every subview the matrix
        editor can be in. Returns to the FIRST declared page (`fx`, the
        landing page), the identical "predictable, not remembered" choice
        `dismissBrowser` already makes rather than tracking wherever you
        were before — see its own docstring.
        """
        self.go(self._pages[0] if self._pages else "")

    # ── The screens you swipe between ────────────────────────────────────

    @Property(int, notify=screenChanged)
    def screen(self) -> int:
        """0 is the ordinary display; 1.. is a visualizer. See `VISUALIZERS`.

        It counts as `modal`: a visualizer takes touches rather than being
        woken by them, and what it covers must not hear them too.
        """
        return self._screen

    @screen.setter
    def screen(self, screen: int) -> None:
        self._set_modal("_screen", int(screen) % (len(VISUALIZERS) + 1),
                        self.screenChanged)

    @Property(str, notify=screenChanged)
    def visualizer(self) -> str:
        """The piece this screen shows, or empty on the ordinary display."""
        return VISUALIZERS[self._screen - 1] if self._screen else ""

    @Slot(int)
    def turnScreen(self, step: int) -> None:
        """One screen along: +1 for a swipe LEFT, as on any paged display."""
        self.screen = self._screen + step

    # ── What is on top ───────────────────────────────────────────────────

    @Property(bool, notify=scanChanged)
    def scanOpen(self) -> bool:
        return self._scan_open

    @scanOpen.setter
    def scanOpen(self, is_open: bool) -> None:
        self._set_modal("_scan_open", bool(is_open), self.scanChanged)

    @Property(bool, notify=infoChanged)
    def infoOpen(self) -> bool:
        """Is `InfoView` — DIAGNOSTICS/PRESET/DEVICE, full-screen — up.

        THE ONLY FULL-SCREEN DESTINATION: one screen, one flag to open it,
        and `infoView` decides which of its tabs is showing. See
        `INFO_VIEWS`'s own docstring for how DEVICE and the others folded
        into it.
        """
        return self._info_open

    @infoOpen.setter
    def infoOpen(self, is_open: bool) -> None:
        self._set_modal("_info_open", bool(is_open), self.infoChanged)
        # Reset on OPEN, not on close — the same discipline `detailOpen`
        # used to apply to `detailView` before PatchDetail retired:
        # DIAGNOSTICS is the segment every entry point that does not name one
        # explicitly (a script setting only `infoOpen`) should land on, and a
        # screen that reopens wherever it was left makes what you see depend
        # on what you last did rather than on what you just tapped. The three
        # entry points that always want DIAGNOSTICS (the FAULT flash, the
        # REMOTE badge, INFO) still set `infoView` themselves right after —
        # "OPEN FIRST, AIM SECOND" — which this reset does not make redundant,
        # since a caller that opens `infoOpen` alone (PRESET/CONFIG's own
        # `navigated`/`browsed` handlers do not; nothing else does today)
        # must still land somewhere valid.
        if self._info_open:
            self.infoView = INFO_VIEWS[0]

    @Property(bool, notify=saveSettingChanged)
    def saveSettingOpen(self) -> bool:
        """Is the SAVE modal up — the loaded preset's knobs, cells and
        formulas, about to be filed under a name. Opened by the panel's ＋."""
        return self._save_setting_open

    @saveSettingOpen.setter
    def saveSettingOpen(self, is_open: bool) -> None:
        self._set_modal("_save_setting_open", bool(is_open),
                        self.saveSettingChanged)

    @Property(int, notify=settingActionsChanged)
    def settingActions(self) -> int:
        """The saved setting whose RENAME/DELETE are up, or -1 for none.
        Opened by a long-press on its cell in the browser."""
        return self._setting_actions

    @settingActions.setter
    def settingActions(self, setting_id: int) -> None:
        self._set_modal("_setting_actions", max(-1, int(setting_id)),
                        self.settingActionsChanged)

    @Property(str, notify=infoViewChanged)
    def infoView(self) -> str:
        """Which segment of `InfoView` is up. See `INFO_VIEWS`."""
        return self._info_view

    @infoView.setter
    def infoView(self, view: str) -> None:
        if view not in INFO_VIEWS:
            log.warning("no info view %r — there are %s",
                        view, ", ".join(INFO_VIEWS))
            return
        if view != self._info_view:
            self._info_view = view
            self.infoViewChanged.emit()
        # ALWAYS, and not only when the view actually changed — carried over
        # from `globalPane`'s own former discipline. Tapping the header's
        # FAULT flash sets `infoView` to `diagnostics` on a screen that may
        # already be on DIAGNOSTICS with the WIRE pane up, and arriving at
        # MIDI traffic is a poor answer to "something threw". `infoOpen`'s
        # own reset is one level up and cannot cover that path (a screen
        # already open on DIAGNOSTICS never re-triggers it).
        self.detailPane = DETAIL_PANES[0]

    @Property(str, notify=detailPaneChanged)
    def detailPane(self) -> str:
        """Which account the DIAGNOSTICS segment's right side shows.

        See `DETAIL_PANES`. The name outlived `PatchDetail` itself — the
        choice it carries (LOG or WIRE) is unchanged by which QML file draws
        it; only `Diagnostics.qml`, inside `InfoView`, reads it now.
        """
        return self._detail_pane

    @detailPane.setter
    def detailPane(self, pane: str) -> None:
        if pane not in DETAIL_PANES:
            log.warning("no detail pane %r — there are %s",
                        pane, ", ".join(DETAIL_PANES))
            return
        if pane != self._detail_pane:
            self._detail_pane = pane
            self.detailPaneChanged.emit()

    @Property(bool, notify=modalChanged)
    def modal(self) -> bool:
        """Anything modal is up, so the surface underneath must be DISABLED."""
        return (self._scan_open or self._info_open
                or self._save_setting_open or self._setting_actions >= 0
                or self._screen > 0)

    @Slot()
    def dismissModals(self) -> None:
        """Shut everything on top, in one notification.

        One method rather than two assignments because two assignments are
        two `modalChanged` emissions and two chances for the surface to be
        re-enabled for a frame under a modal that is still up.
        """
        was_modal = self.modal
        self._scan_open = self._info_open = False
        self._save_setting_open = False
        self._setting_actions = -1
        had_screen, self._screen = self._screen, 0
        self.scanChanged.emit()
        self.infoChanged.emit()
        self.saveSettingChanged.emit()
        self.settingActionsChanged.emit()
        # Only if it moved: the idle policy follows this one, and an idle
        # saver must not be woken by somebody shutting a modal.
        if had_screen:
            self.screenChanged.emit()
        if was_modal:
            self.modalChanged.emit()

    def _set_modal(self, field: str, is_open: bool | int,
                   notify: Signal) -> None:
        """Set one modal flag and emit `modalChanged` only if the sum moved.

        `settingActions` is an id rather than a flag, -1 for shut; it comes
        through here all the same, since only its equality is compared.

        The field is written BEFORE either signal, so a handler that reads
        `modal` during its own notification sees the state that caused it — the
        same discipline `Stale.set_facets` follows, and for the same reason.
        Leaning on "Qt paints no frame until the stack unwinds" would make the
        correctness of this depend on the renderer.
        """
        if getattr(self, field) == is_open:
            return
        was_modal = self.modal
        setattr(self, field, is_open)
        notify.emit()
        if self.modal != was_modal:
            self.modalChanged.emit()
