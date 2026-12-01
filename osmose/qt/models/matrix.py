################################################################################
# matrix.py — the EaganMatrix patch, as the surface holds it.
#
# `CurrentPreset.ribbon` is the badge, one bit per column, on the critical path
# because it is drawn above the preset's name. This is the EDITOR's model: the
# whole patch, a window on it, which cell is selected, and the two commands the
# surface may issue about one. It is separate for the reason `Library` is
# separate from `CurrentPreset` — it holds a view state (the window, the
# selection) that belongs to nobody else, and it changes when a finger moves
# rather than when the instrument speaks.
#
# ─── THE WINDOW FOLLOWS THE PRESET, NOT THE DUMP ────────────────────────────
#
# `set_cells` NEVER moves the window and never drops the selection. That is the
# whole of the rule, and it is not obvious: the idle poll delivers a `Ribbon`
# event every ten seconds, so a model that re-opened its window on every set of
# cells would yank the grid out from under a finger twice a minute while
# somebody was reading it. `reopen()` is the separate call, and `wiring.py`
# makes it exactly when the preset NAME changed — which is the only thing that
# means "these are a different patch's cells".
#
# The selection IS re-resolved against the new cells, keeping its address. That
# is what makes a verify legible: the cell you muted is still selected and its
# reading has changed under it.
#
# ─── WHAT MAY BE WRITTEN ────────────────────────────────────────────────────
#
# ALL THREE ARE WRITABLE, CONFIRMED 2026-08-03:
#
#   MUTE   `matSetMute`/`matClrMute` against the cell `ccRow`/`ccCol` state.
#          The smallest observable change the protocol has, the one form the
#          Haken Editor's own source attests, and never `+64` in a value.
#   VALUE  a bare `ccRow`/`ccCol`/`ccMatVal`. The one form the editor never
#          uses — it drives the matrix through a cursor this Osmose does not
#          implement — and MEASURED here on 2026-08-02: `BankA -> B1` went
#          0.2000 -> 0.2001 -> 0.2000 with all 31 patch points identical
#          either side. `value` 0 is `matNC`, which is how a connection is
#          removed.
#   STEP   `ccTask` 88/89, one message, after a bare `ccRow`/`ccCol` that aims
#          it. Measured the same day. It carries NO ADDRESS of its own, which
#          is why `haken.nudge_cell_at` restates one — the cursor is not ours,
#          and a dump moves it ~25 times.
#
# WHAT A STEP BECOMES IS THE DEVICE'S ARITHMETIC. Only the fractional-constant
# case is measured (one hundredth), so `patch_points.stepped` predicts that and
# claims nothing anywhere else — a readback then says the point could not be
# judged rather than confirming a value nobody checked.
#
# ─── AN EXPECTATION IS DRAWN AND IS NEVER A READING ─────────────────────────
#
# `_pending` is what was asked for and not yet answered, laid over `_cells` by
# `_shown`. The badge does NOT get it — `CurrentPreset.ribbon` is fed from the
# engine's `_ribbon`, which no expectation ever touches — because the badge is
# a claim about the STORED preset and an unconfirmed edit is not one.
#
# ─── THE HANDSHAKE THIS INSTRUMENT DOES NOT IMPLEMENT ───────────────────────
#
# `haken.select_cell` + `cursor_echo` is the only acknowledgement in the whole
# protocol, and the Haken Editor gates its entire keyboard on it. MEASURED ON
# THIS OSMOSE, 2026-08-02: `ccRow`/`ccCol`/`ccMatOp` 127 draws NO REPLY AT ALL —
# six seconds, both ports open, nothing ignored, panel stopped, `usb haken mode`
# at `2/3 note & matrix`. So `confirmed_at` cannot be used to aim a write here,
# and nothing in this model tries: `set_cell_mute` states the address in full in
# the same three messages that carry the operation, which is the whole reason
# `haken.py` restates it rather than trusting a cursor.
#
# What is left is COMMIT-THEN-VERIFY, and it costs ~605 messages and ~1.4 s — so
# it is an explicit action with a button, never something that follows a touch.
################################################################################

import time

from PySide6.QtCore import Property, QObject, Signal, Slot

from ...core import config_fields, patch_points
from ...log import logger

log = logger("ui")

#: The band's OTHER two occupants, beside GRID — CONFIG (the EaganMatrix's
#: own configuration, `core/matrix_view.py`) and FORMULAS (the standalone
#: editor, `FormulasView.qml`), re-homed onto `MatrixEditor.qml` 2026-08-06
#: off `InfoView`'s own CONFIG/FORMULAS tabs, the second time either has
#: moved house. "grid" is the ordinary state — the patch grid itself.
INFO_MODES = ("grid", "config", "formulas")

#: What `writeState` can hold. Each is a different thing to say to the person at
#: the panel, and they are NOT a progress bar — `sent` and `confirmed` are
#: separated because on this instrument the first is all we ever get for free.
WRITE_STATES = ("idle", "sent", "verifying", "confirmed", "disagreed", "refused")

#: The double-tap window, and it is THIS MODULE'S number rather than Qt's.
#: `TapHandler.exclusiveSignals` would arbitrate natively — on
#: `QStyleHints.mouseDoubleClickInterval`, which is platform-owned with no
#: public setter, so every test of the gesture would wait wall clock and the
#: panel's feel could not be tuned. Owning the interval keeps the cell's
#: TapHandler exactly as the traps require (default `DragThreshold`, passive
#: grab, a flick still steals cleanly) and makes the state machine
#: deterministic under test through `flushTap`. 0.3 s is under the two-tap
#: round trip the SET VALUE button used to cost, and the SELECTION feedback is
#: immediate either way — only the picker's opening waits.
#:
#: IT IS A DEADLINE AND NOT A QTimer, because §6.4 permits exactly two of
#: those and both are `timers.py`'s — the same answer the one-frame recall
#: deferral and the reloader already got. `poll(now)` rides the 16 ms tick
#: (`Timers.pollers`), so the picker opens on the first frame past the
#: deadline: at most one tick late, which a finger cannot tell.
DOUBLE_TAP_S = 0.3


class Matrix(QObject):
    """The loaded patch, a window on it, and what may be done to one point.

    Registered as `Matrix` under `import Osmose`. Fed by `wiring.py` from the
    `Ribbon` event, which carries `Dump.cells` — the same cells the badge is
    built from, so the two are pictures of one thing by construction.
    """

    patchChanged = Signal()
    windowChanged = Signal()
    armingChanged = Signal()
    stashingChanged = Signal()
    selectionChanged = Signal()
    writeChanged = Signal()
    pickingChanged = Signal()
    helpingChanged = Signal()
    formulaChanged = Signal()
    infoModeChanged = Signal()
    formulaDetailChanged = Signal()
    #: The FORMULAS view's own two: which formula is browsed (and whether the
    #: loaded patch uses it), and what became of a write. Separate from
    #: `formulaChanged` because the browse selection and the write verdict
    #: move on taps where the block moves on dumps.
    formulaBrowseChanged = Signal()
    formulaWriteChanged = Signal()
    #: The VALUE PICKER's own way onto `FormulaFace` — a long-press on a
    #: formula swatch, and which selector it names (0 = none held). See
    #: `beginFormulaPeek`'s own docstring for why this is a fourth, separate
    #: piece of state rather than a reuse of `formulaDetailChanged` or
    #: `formulaBrowseChanged`.
    formulaPeekChanged = Signal()
    #: The CONFIG editor's own two, `formulaBrowseChanged`/
    #: `formulaWriteChanged`'s twins one stream over: the raw stream-20 block
    #: the field table reads, and what became of a write — which today is
    #: always a REFUSAL, because `config_fields.CONFIG_WRITES_VERIFIED` is
    #: False until `probe_config_params.py` has run on real hardware.
    configChanged = Signal()
    configWriteChanged = Signal()

    #: Back the other way. `wiring.py` turns these into engine calls; the model
    #: never reaches the core, exactly as `Library.recallRequested` does not.
    muteRequested = Signal(int, int, bool)
    #: `(row, col, value, dec_hi, dec_lo)` — a bare `ccRow`/`ccCol`/`ccMatVal`.
    #: The decimals are carried always and read only when `value` is `matDec`,
    #: because a signal that changed shape per value class would need every
    #: connection to know the classes.
    valueRequested = Signal(int, int, int, int, int)
    #: `(row, col, step)` — `ccTask` 88/89, and `step` is +1 or -1 only.
    stepRequested = Signal(int, int, int)
    verifyRequested = Signal()
    #: `(selector)` — describe ONE of the forty-four formulas. A READ: the two
    #: messages are `ccFormSel` and `configToMidi`, both of which this project
    #: sends constantly. The grid's FORMULA button reaches nothing else; the
    #: FORMULAS view asks through this same signal — the identical
    #: `ccFormSel` cursor mechanism, only the entry point differs.
    formulaRequested = Signal(int)
    #: `(selector, poke_id, value)` — write ONE id of ONE formula, from the
    #: FORMULAS view alone. `wiring.py` connects it to `engine.write_formula`,
    #: which refuses unless the block for that selector is in hand — the
    #: cursor cannot be read back, so a held read is the only honest address
    #: check. Part B of the 2026-08-06 formula editor design.
    formulaWriteRequested = Signal(int, int, int)
    #: `(poke_id, value)` — write ONE stream-20 CONFIG id, from the CONFIG
    #: band's editor alone. `wiring.py` connects it to
    #: `engine.write_config_field`, WHOSE GATE REFUSES EVERYTHING while
    #: `config_fields.CONFIG_WRITES_VERIFIED` is False — no poke to these 24
    #: ids has ever been verified on hardware, and until
    #: `probe_config_params.py` runs clean on the Pi this signal's whole
    #: journey ends in a refused note, never a wire message.
    configWriteRequested = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cells: dict = {}
        self._pending: dict = {}
        # THE BASELINE: the loaded preset's cells AS IT LOADED — the cached
        # recall-answer snapshot, or the first configuration after a preset
        # change, which is the dump that refreshes that cache. It is what
        # RESET (a recall of the preset's own slot) returns you to, because a
        # recall of the same preset discards every matrix edit — measured.
        # `None` means NO BASELINE (an unscanned slot, a preset learned only
        # by name, the gap between a preset change and its configuration),
        # and then nothing is marked and `baselineKnown` says so on RESET's
        # own caption. `wiring.py` feeds it; nothing in this model guesses it.
        self._baseline: dict | None = None
        self._start = 0
        #: One source row the preset does NOT use, made reachable on purpose.
        #: None is the normal state; `reopen` returns it there.
        self._armed: int | None = None
        self._selected: tuple[int, int] | None = None
        self._write_state = "idle"
        self._write_note = ""
        self._picking = False
        self._helping = False
        #: Whether the ADD SOURCE list is up — the fourth state of the
        #: grid's rectangle, beside grid/picker/help.
        self._arming = False
        #: Whether the STASH list is up — the rectangle's fifth
        #: occupant. The entries live on the `Stash` model; this
        #: is only which of the five is on screen, and it is here
        #: because `Matrix` owns that rectangle.
        self._stashing = False
        # Which of the band's OTHER two occupants is up — see `INFO_MODES`.
        # `setInfoMode` forces every sibling occupant back to its resting
        # state on the way in, so this can never disagree with `picking`/
        # `helping`/`arming`/`stashing` about which one is up.
        self._info_mode = "grid"
        # WHERE the help view was entered FROM — `None` while help is down,
        # else `{"picking": bool, "info_mode": str}`, captured by `beginHelp`
        # before it cancels anything. It is what makes closing the help
        # RETURN to wherever it was opened from (the picker, the FORMULAS
        # editor — a detour, never an exit) and what puts the VALUES section
        # first in `helpEntries` when the origin was the picker, because a
        # reader arriving from the palette is asking about a value.
        # GENERALISED 2026-08-09 from a single `_pick_behind_help` bool, the
        # context-help design's one genuine mechanism change: the formula
        # editor's "?" chips enter help from `infoMode == "formulas"`, and
        # CLOSE has to put THAT back too. Consumed by `cancelHelp`; reset by
        # `reopen` BEFORE it cancels, or a preset change would resurrect the
        # old preset's picker — and by `setInfoMode` before its own cancels,
        # because an explicit navigation states where to be
        # and a `cancelHelp` that then restored the origin would land the
        # surface somewhere nobody asked for.
        self._help_origin: dict | None = None
        # Which help rows the current open is AIMED at — the wiki-anchor
        # topic ids (`#row-direct1`, `#macro-46-88`), resolved and validated
        # by `_aim_help`. Empty for a page-scope open, which is every HELP
        # button this surface always had.
        self._help_topics: tuple[str, ...] = ()
        # The tap arbiter — see `cellTapped`. A live deadline means "a single
        # tap happened and the picker has not opened yet"; the address is what
        # a second tap has to match to be a double.
        self._tap_address: tuple[int, int] | None = None
        self._tap_deadline: float | None = None
        # The formula block the instrument has described, as `formula_readout`
        # spells it. It says WHICH formula it is about and nothing about the
        # selection — see the `formula` property for where the two are joined
        # and why it is not here.
        self._formula: dict = patch_points.formula_readout()
        # The RAW numbers behind `_formula` — `dump.formula_macros`/
        # `dump.formula_config`'s own dicts, kept beside the worded readout
        # because the FORMULAS editor needs the value it would be WRITING and
        # the readout holds only the words. Same lifetime as `_formula`:
        # replaced whole by every `set_formula`.
        self._formula_macros: dict = {}
        self._formula_config: dict = {}
        #: Whether the formula's own face (§3.4 — see `FormulaFace.qml`) is
        #: up in place of the point band — one more occupant of the grid's
        #: rectangle, same discipline as `picking`/`helping`/`arming`/
        #: `stashing`. Linked into the grid itself: it is a pure READ, no
        #: riskier than the one-line band summary it sits beside.
        self._formula_detail = False
        #: The value picker's own occupant of the same face — which SWATCH
        #: (not which selected cell) is held past the long-press threshold,
        #: 0 for none. Lives for exactly as long as `MatrixCell.qml`'s own
        #: Timer says the hold has lasted; `cancelPick` ends it too, so it
        #: can never outlive the picker itself. See `beginFormulaPeek`.
        self._formula_peek = 0
        # The FORMULAS view's own state: which of the forty-four is browsed
        # (0 = none yet), what the last write reported, and whether ANY write
        # has been sent since the block was last dropped — the gate on the
        # face's "changes last until the next recall" note. The write state
        # resets when a `none` readout arrives (a preset change, or a recall
        # after a write — the engine drops the block on both).
        self._browse_selector = 0
        self._formula_write_state = "idle"
        self._formula_write_note = ""
        self._formula_written = False
        # The CONFIG editor's own state: the raw stream-20 block (int-keyed
        # here; it arrives string-keyed off the patch dict, the QVariantMap
        # boundary), and the last write's verdict — today always a refusal,
        # see `configWriteRequested`'s own comment.
        self._config: dict[int, int] = {}
        self._config_write_state = "idle"
        self._config_write_note = ""

    # ── What is on screen: the device's word, with ours laid over it ─────

    @property
    def _shown(self) -> dict:
        """What the panel draws. The dump, with any outstanding edit on top.

        TWO DICTS AND NOT ONE, and the separation is the whole mechanism. This
        instrument acknowledges NOTHING — no reply to `matSelPos`, measured —
        so between a tap and the readback ~10 s later there is no source for
        what a cell now holds except what we asked for. Merging the two at
        write time would lose the ability to tell them apart, and the moment a
        dump arrives it is the dump that must win.

        THE PANEL SHIPPED WITHOUT THIS AND THE BUG WAS INVISIBLE TO EVERY
        TEST. `setMute` emitted its signal, the engine sent three correct
        messages, a verify confirmed them — and `selected.muted` read `_cells`,
        so the segmented control never moved. Every object in the chain was
        right; nothing joined the write to the drawing.
        """
        if not self._pending:
            return self._cells
        return {**self._cells, **self._pending}

    # ── What the device said ─────────────────────────────────────────────

    def set_cells(self, cells: dict) -> None:
        """The patch, as a dump reported it.

        Does NOT move the window and does NOT drop the selection — see the
        header. It re-resolves the selection against the new cells, which is
        what makes a mute look like it landed rather than like the panel
        forgot what you were looking at.
        """
        if cells == self._cells:
            return
        self._cells = dict(cells)
        self.patchChanged.emit()
        # ...AND `windowChanged`, WHICH IS `grid`'s NOTIFIER AND NOT `patch`'s.
        # The window has not moved and the grid's CONTENTS have, so the one
        # signal QML re-reads `grid` on has to fire — this is the same shape as
        # `dataChanged(first, last, roles)` omitting a role: the model is
        # right, and the delegate never asks again.
        self.windowChanged.emit()
        # ...and `formulaBrowseChanged`, which is `formulaBrowse`'s — the
        # in-use warning is a fact about the CELLS, so it must re-read when
        # they move, for the same reason as the two above.
        self.formulaBrowseChanged.emit()
        if self._selected is not None:
            self.selectionChanged.emit()

    def set_baseline(self, cells: dict) -> None:
        """The stored preset's cells — what RESET would put back.

        Called by `wiring.py` at the first cells of a newly loaded preset:
        the seeded snapshot when there is one (which IS the cached
        recall-answer, the coordinator state "as it LOADS"), or the first
        configuration otherwise. NEVER from the idle poll — the poll reports
        the device's current state, edits included, so a baseline that
        followed it would mark nothing for ever while looking correct.
        """
        cells = dict(cells)
        if cells == self._baseline:
            return
        self._baseline = cells
        self._emit_cells_changed()

    def clear_baseline(self) -> None:
        """A preset change is underway and the old baseline describes the
        preset just left. Between now and the new preset's first cells there
        is NO baseline: nothing is marked, and RESET's caption says the
        stored state is unknown rather than silently marking nothing."""
        if self._baseline is None:
            return
        self._baseline = None
        self._emit_cells_changed()

    def _emit_cells_changed(self) -> None:
        self.patchChanged.emit()
        self.windowChanged.emit()
        self.formulaBrowseChanged.emit()
        if self._selected is not None:
            self.selectionChanged.emit()

    @property
    def _edited(self) -> frozenset:
        return patch_points.edited_points(self._shown, self._baseline)

    @Property(bool, notify=patchChanged)
    def baselineKnown(self) -> bool:
        return self._baseline is not None

    @Property(int, notify=patchChanged)
    def editedCount(self) -> int:
        """How many addresses differ from the stored preset — the number on
        RESET's caption, counted over the WHOLE matrix and not the window,
        because RESET recalls the whole preset."""
        return len(self._edited)

    @Property(int, notify=windowChanged)
    def armedRow(self) -> int:
        """The unused source row the player has deliberately made reachable.

        -1 when none, because QML reads a missing int as 0 and 0 is `Direct1` —
        a real row. `armRow(-1)` disarms.
        """
        return -1 if self._armed is None else self._armed

    @Slot(int)
    def armRow(self, row: int) -> None:
        """Make one row the preset does not use reachable, or -1 to stop.

        A VIEW CONCERN AND NOT A DEVICE ONE — nothing is sent, and an armed row
        that is never written simply draws empty. The write, if one comes, is
        the same measured CREATE any other empty cell takes.

        WHAT IS DIFFERENT ABOUT IT, and it is worth stating where somebody
        will read it: every connection this editor could previously make went
        into a row that was ALREADY CARRYING SIGNAL, so its worst case was a
        small addition to something already sounding. A row the loaded sound
        does not touch has unknown audibility — RESET is still the undo, and
        the palette's smallest swatch is .05.
        """
        wanted = None if row < 0 or row >= patch_points.ROWS else row
        if wanted == self._armed:
            return
        self._armed = wanted
        self.windowChanged.emit()

    def reopen(self) -> None:
        """A different preset is loaded: put the window where its patch is.

        Called from `wiring.py` on a preset NAME change and from nowhere else.
        The selection goes with it: an address that meant `Direct1 -> Fil1 Freq`
        in one sound means nothing in the next, and a selected-point band left
        describing the previous preset's cell is the exact failure `Bridge.stale`
        exists to prevent everywhere else on the surface.
        """
        self._cancel_tap()
        # BEFORE the cancels: `cancelHelp` restores the state it was entered
        # from, and a preset change must not resurrect the OLD preset's
        # picker (or formula editor) over the new preset's grid.
        self._help_origin = None
        self.cancelPick()
        self.cancelHelp()
        self.cancelArming()
        self.cancelStash()
        self.clearSelection()
        # AND THE ARMED ROW GOES WITH THE SELECTION, for its reason: arming
        # says "this preset does not use Noise and I want it to", which is a
        # statement about the preset that just left.
        self._armed = None
        self._set_start(patch_points.busiest_column(self._shown))
        self._set_write("idle", "")

    @Property(list, notify=patchChanged)
    def navigator(self) -> list:
        """Sixty-one entries — the whole matrix as a strip. See `patch_points`."""
        return patch_points.navigator(self._shown)

    @Property(list, notify=patchChanged)
    def points(self) -> list:
        """Every connection in the loaded patch, whole-matrix and flat.

        THE ONE WHOLE-PATCH VIEW QML CAN REACH. `grid` is windowed to twelve
        columns and `navigator` is a per-column marginal, so anything drawing
        the patch AS A STRUCTURE — the screensaver's molecule was the customer
        (`docs/superpowers/specs/archive/2026-08-03-more-screensavers-design.md`
        §3; removed 2026-09-25, and this stays as the honest source for the
        next such reader) — had no honest source: the full set lived in `_shown` with no Property
        over it. Same source as `navigator` (`_shown`, so an unconfirmed edit
        is drawn here exactly as the grid draws it) and the same notifier,
        which both `set_cells` and `set_pending` emit.

        Muted points are included and flagged, exactly as `patch_points.points`
        includes them: presence and silence are different facts, and the
        reader decides what silence draws — the badge drops them, the grid
        shows them faint.

        `edited` AND `brief` JOINED THIS 2026-08-05, both off facts `grid`
        already carries per cell — originally for the MODULES prototype
        (removed 2026-08-11, see CLAUDE.md), the reader that needed the
        WHOLE patch rather than one windowed row. `edited` was read
        for that reason by the molecule/chain screensavers from
        2026-08-09 until their removal on 2026-09-25. `brief` (`Point.brief` — `A`, `.40`, `2`) lets a caller
        hand a real point straight to `MatrixCell` as an `entry`, the SAME
        delegate the grid uses, rather than a second implementation of
        `short_value_name`.
        """
        edited = self._edited
        return [{"row": p.row, "col": p.col, "value": p.value,
                 "muted": p.muted, "kind": p.kind, "section": p.section,
                 "brief": p.brief,
                 # Same set `grid`'s own cells carry it off.
                 "edited": (p.row, p.col) in edited,
                 # The screensavers' two (patch-savers design §5.3): how big
                 # to draw it, and whether playing reaches it.
                 "magnitude": patch_points.magnitude(p),
                 "touched": patch_points.touched(p)}
                for p in patch_points.points(self._shown)]

    @Property(list, notify=patchChanged)
    def sources(self) -> list:
        """Every source ROW the patch uses, with its family — rows have no
        section, so this is what colours one (patch-savers design §6.3)."""
        rows = sorted({p.row for p in patch_points.points(self._shown)})
        return [{"row": row, "family": patch_points.row_family(row)}
                for row in rows]

    @Property(list, notify=patchChanged)
    def chains(self) -> list:
        """Where the preset drives a block AND listens to the same block.

        `points` is bipartite — rows into columns, nothing joining a column to
        anything — and that is a property of the MATRIX rather than of the
        instrument: a block's input columns and its output row are the two ends
        of one signal chain, and Haken's own tables say so (`OscFilF1` is the
        1st oscillator/filter's frequency input, `OscFil1` its output row).
        See `patch_points.chains`, which derives the join from
        those names and fails safe where there is none.

        A SECOND LIST RATHER THAN A FLAG ON A POINT, because a chain is not a
        patch point and nothing reading `points` should have to learn to skip
        it: a point is what the sound's AUTHOR chose and a chain is the same in
        every preset ever made. Only the drawing decides what to do with that,
        and the molecule drew them faint and uncoloured (removed 2026-09-25).

        Same source and same notifier as `points`, so an unconfirmed edit that
        completes a chain shows it immediately, exactly as the grid shows the
        edit itself.
        """
        return [{"col": col, "row": row}
                for col, row in patch_points.chains(self._shown)]

    @Property("QVariant", notify=patchChanged)
    def summary(self) -> dict:
        return patch_points.summary(self._shown)

    # ── The window ───────────────────────────────────────────────────────

    @Property("QVariant", notify=windowChanged)
    def grid(self) -> dict:
        """The rows this preset uses, against the visible columns.

        Notified by BOTH `patchChanged` and `windowChanged`? No — by
        `windowChanged` alone, and `set_cells` emits that too. One notifier per
        property, because a `Property` with two is a property QML re-reads for
        one of them and not the other, silently.
        """
        return patch_points.grid(self._shown, self._start, self._edited,
                                 self._armed)

    @Property(int, notify=windowChanged)
    def windowStart(self) -> int:
        return self._start

    @Property(int, constant=True)
    def windowSpan(self) -> int:
        return patch_points.WINDOW

    @Slot(int)
    def showColumn(self, column: int) -> None:
        """Move the window so `column` is in the middle of it, if it can be.

        CENTRED RATHER THAN LEFT-ALIGNED. The navigator is a map you aim at, so
        the column under the finger has to be the one you meant — put it at the
        left edge and half the window is behind you, which reads as the window
        having jumped past the thing you pointed at.

        ...AND IT CANCELS A PENDING PICKER-OPEN. A tap on a cell defers its
        picker by `DOUBLE_TAP_S`; a finger that has moved on to the navigator
        inside that window is navigating, and a palette that opened under its
        next tap would be the modal-under-the-finger fault.
        """
        self._cancel_tap()
        self._set_start(patch_points.clamp_window(
            int(column) - patch_points.WINDOW // 2))

    @Slot(int)
    def scrollWindow(self, columns: int) -> None:
        """Nudge the window along by whole columns. For a drag."""
        self._cancel_tap()
        self._set_start(patch_points.clamp_window(self._start + int(columns)))

    def _set_start(self, start: int) -> None:
        if start != self._start:
            self._start = start
            self.windowChanged.emit()

    # ── The selection ────────────────────────────────────────────────────

    @Property(bool, notify=selectionChanged)
    def hasSelection(self) -> bool:
        return self._selected is not None

    @Property("QVariant", notify=selectionChanged)
    def selected(self) -> dict:
        """The selected cell, RESOLVED AGAINST THE CURRENT PATCH.

        Every field is present even when nothing is selected, so a binding
        never reads `undefined` — the same rule `CurrentPreset.NO_ADDRESS`
        follows, and for the same reason: a QML `undefined` in a string
        property is a warning per frame and an empty panel.
        """
        if self._selected is None:
            return {"has": False, "row": -1, "col": -1, "value": 0,
                    "muted": False, "connected": False, "source": "",
                    "target": "", "reading": "", "kind": "none",
                    "section": "separator", "dec_hi": 0, "dec_lo": 0,
                    "sourceNote": "", "targetNote": "", "edited": False,
                    "formula": 0}
        row, col = self._selected
        cell = self._shown.get((row, col))
        point = patch_points.Point(
            row=row, col=col,
            value=cell.value if cell else 0,
            muted=bool(cell and cell.muted),
            dec_hi=cell.dec_hi if cell else 0,
            dec_lo=cell.dec_lo if cell else 0)
        return {
            "has": True, "row": row, "col": col,
            "value": point.value, "muted": point.muted,
            # An address the dump never mentioned is a cell holding nothing —
            # which is a legitimate thing to select and the only way to aim at
            # an empty point. `connected` is what separates the two, and it is
            # NOT `value != 0`: a `matNC` the device sent is also unconnected.
            "connected": point.value != 0,
            "source": point.source, "target": point.target,
            "reading": point.reading, "kind": point.kind,
            "section": point.section,
            # THE DIGITS, and they are not decoration. The value palette marks
            # what the cell already holds, and a fractional constant is `matDec`
            # for all twelve of its stops — so a swatch matching on `value`
            # alone would light every one of them at once.
            "dec_hi": point.dec_hi, "dec_lo": point.dec_lo,
            # Haken's own words for what the two axes ARE. `OscFilF1` fits a
            # cell and says nothing to anybody who has not read the header,
            # and this panel has no hover and no manual to look it up in.
            "sourceNote": point.source_note, "targetNote": point.target_note,
            # Whether this address differs from the stored preset — the
            # band's EDITED tag, the same fact the grid's orange ring marks.
            "edited": (row, col) in self._edited,
            # WHICH FORMULA THIS POINT NAMES — 1..44, or 0 for a cell holding
            # an axis, a constant or nothing. It is `value` filtered through
            # one range test, and it is HERE rather than in the binding so
            # that the two banks are spelt out in one place: this is the
            # number the formula readout is compared against, and a readout
            # that matched on a wrong range would describe the wrong formula
            # while looking perfectly correct.
            "formula": patch_points.formula_selector(point.value),
        }

    @Property(str, notify=selectionChanged)
    def selectedHelpTopic(self) -> str:
        """The selected cell's own help-topic PAIR (`"#row-… #col-…"`), or
        `""` with nothing selected. Derived HERE, in one place, so the point
        band's "?" chip never re-slugs a display name — the anchor contract
        has exactly one Python derivation and the drift test covers it."""
        if self._selected is None:
            return ""
        row, col = self._selected
        return patch_points.cell_help_topic(row, col)

    @Slot(int, int)
    def select(self, row: int, col: int) -> None:
        """Aim at one patch point. LOCAL ONLY — nothing goes on the wire.

        This deliberately does NOT send `haken.select_cell`. On this instrument
        `matSelPos` draws no reply (see the header), so the message would buy
        nothing and would move the device's own cursor — which is a state we
        cannot read back and which `haken.set_cell` warns about at length.
        Every write this model issues restates its address in full instead.
        """
        address = (int(row), int(col))
        # A select is not a tap, so a picker-open deferred by one must not
        # fire over it — `wiring` selects on adoption and the sweeps select to
        # restore, and both want the state they asked for and not the state a
        # 300 ms timer was about to make. `cellTapped` arms its timer AFTER
        # calling this, so the tap path is unaffected.
        self._cancel_tap()
        if address == self._selected:
            return
        # A DIFFERENT CELL IS A DIFFERENT QUESTION, so the palette shuts. It
        # cannot be reached from the grid while it is up — the palette IS the
        # grid's rectangle — but `wiring` and a test both select directly, and
        # a palette still open over a cell nobody chose would commit to it.
        self.cancelPick()
        # THE FORMULA FACE IS ABOUT THIS CELL TOO — the same reasoning, not
        # copied blindly: `formulaDetail` describes `Matrix.formula`, and
        # `_note_formula`'s own rule is that a block is only about the cell
        # whose `selector` it matches. A new selection makes the open face
        # describe a cell nobody is looking at any more.
        self.cancelFormulaDetail()
        self._selected = address
        self.selectionChanged.emit()
        # A new cell is a new question, so whatever the last write reported is
        # no longer about what is on screen.
        self._set_write("idle", "")

    @Slot()
    def clearSelection(self) -> None:
        if self._selected is None:
            return
        self._selected = None
        self.selectionChanged.emit()

    # ── The tap, arbitrated ──────────────────────────────────────────────
    #
    # THE CELL IS THE CONTROL as of the 2026-08-03 interaction redesign: a tap
    # opens the value picker whatever the cell holds, and a double tap clears
    # a populated one. The two must not fight, and the arbitration lives HERE
    # rather than in Qt's `exclusiveSignals` — see `DOUBLE_TAP_S` for why.
    #
    # The FIRST tap selects on its own frame, so the accent and the band answer
    # immediately; only the picker's opening waits out the window. A second tap
    # on the SAME address inside it is a double — clear if connected, open at
    # once if blank, because clearing nothing is a no-op and the only thing a
    # fast second tap on an empty cell can mean is impatience. A second tap on
    # a DIFFERENT address is a moved finger and a new single tap, never a
    # clear: the failure mode of a shaky double tap is a moved selection, not
    # a lost connection.

    @Slot(int, int)
    def cellTapped(self, row: int, col: int) -> None:
        """One completed tap on a grid cell. The model decides what it meant."""
        address = (int(row), int(col))
        now = time.monotonic()
        if (self._tap_deadline is not None and now < self._tap_deadline
                and self._tap_address == address):
            self._cancel_tap()
            cell = self._shown.get(address)
            if cell is not None and cell.value != 0:
                # The double-tap CLEAR — the same `ccMatVal` 0 the picker's
                # CLEAR swatch sends, one gesture sooner. No confirm guard,
                # argued in the spec: a recall of the same preset undoes any
                # matrix edit (measured), and the edit is drawn and read back.
                self.setValue(0, 0, 0)
            else:
                self.beginPick()
            return
        self._cancel_tap()
        self.select(row, col)
        self._tap_address = address
        self._tap_deadline = now + DOUBLE_TAP_S

    def poll(self, now: float) -> None:
        """Open a pending pick once its window has closed. Rides the tick —
        `Timers.pollers`, the §6.4 answer — so "later" has a stated place in
        the frame instead of a third QTimer in Qt's queue."""
        if self._tap_deadline is not None and now >= self._tap_deadline:
            self._open_pending_pick()

    @Slot()
    def flushTap(self) -> None:
        """Fire a pending picker-open NOW. The test seam.

        The interval exists for fingers; a test that waited it out would be
        asserting about the wall clock. This is `randomOverride`'s argument in
        the saver: give the nondeterministic part a handle, then assert the
        machine and not a sample of it.
        """
        if self._tap_deadline is not None:
            self._open_pending_pick()

    @property
    def tap_pending(self) -> bool:
        """Whether a single tap is waiting to become the picker. Python-side
        only — nothing in QML needs it, so it is not a `Property`."""
        return self._tap_deadline is not None

    def _open_pending_pick(self) -> None:
        self._tap_address = None
        self._tap_deadline = None
        self.beginPick()

    def _cancel_tap(self) -> None:
        self._tap_address = None
        self._tap_deadline = None

    # ── Writing ──────────────────────────────────────────────────────────

    @Property(str, notify=writeChanged)
    def writeState(self) -> str:
        return self._write_state

    @Property(str, notify=writeChanged)
    def writeNote(self) -> str:
        """One sentence for the panel. It is the whole feedback loop.

        `sent` and `confirmed` are different words on purpose: the instrument
        acknowledges nothing, so "sent" is the honest end of an unverified
        write and a control that said "done" would be claiming a fact nobody
        has.
        """
        return self._write_note

    @Slot(bool)
    def setMute(self, muted: bool) -> None:
        """Mute or unmute the selected point, without touching what it holds."""
        if self._selected is None:
            return
        row, col = self._selected
        self.muteRequested.emit(row, col, bool(muted))

    # ── Choosing a value ─────────────────────────────────────────────────
    #
    # THE PALETTE IS A STATE OF THIS PAGE AND NOT A MODAL. It takes the grid's
    # own rectangle and the grid's own geometry — see `patch_points.value_palette`
    # — so tapping VALUE swaps one for the other with the selected-point band
    # unchanged underneath, saying which cell is being edited. A third modal
    # reached from the second would have no way back visible from the top.

    @Property(bool, notify=pickingChanged)
    def picking(self) -> bool:
        """Whether the value palette is up in place of the grid."""
        return self._picking

    @Property(list, notify=pickingChanged)
    def palette(self) -> list:
        """Every value a patch point may hold. Constant; see `patch_points`."""
        return patch_points.value_palette()

    @Slot()
    def beginPick(self) -> None:
        """Show the palette. Refused with nothing selected — there would be
        nowhere for the value to go, and a palette that opened anyway would
        take a tap and silently discard it."""
        if self._selected is None or self._picking:
            return
        # One rectangle, one occupant: the palette and the help view swap the
        # same pixels, and both up at once would draw whichever is later in
        # the file over the other with nothing saying so. The return origin is
        # dropped FIRST: an explicit `beginPick` states where to be, and a
        # `cancelHelp` that then restored a picker would re-enter this slot
        # and emit `pickingChanged` twice for one change.
        self._help_origin = None
        self.cancelHelp()
        self.cancelArming()
        self.cancelStash()
        self.cancelFormulaDetail()
        self._picking = True
        self.pickingChanged.emit()

    @Slot()
    def cancelPick(self) -> None:
        if not self._picking:
            return
        self._picking = False
        self.pickingChanged.emit()
        # A PEEK IS A STATE OF THE PICKER AND CANNOT OUTLIVE IT — closing the
        # picker any other way (CANCEL, a committed `setValue`, `reopen` on a
        # preset change) all funnel through here, exactly the way `setValue`
        # already relies on this one slot to shut the palette on the way out.
        self.cancelFormulaPeek()

    # ── The help view ────────────────────────────────────────────────────
    #
    # WHAT EACH ROW AND COLUMN IS, IN HAKEN'S OWN WORDS — a third state of the
    # grid's rectangle, beside the grid and the palette, for the palette's own
    # reason: this page is already a modal reached from a modal, and swapping
    # the rectangle has no navigation at all. The content is
    # `patch_points.help_entries`, which transcribes and never invents — the
    # vendor's tables already say POSITION where the header stops speaking.

    @Property(bool, notify=helpingChanged)
    def helping(self) -> bool:
        """Whether the help view is up in place of the grid."""
        return self._helping

    @Property(list, notify=windowChanged)
    def helpEntries(self) -> list:
        """Every axis the grid can show, named and explained — plus the
        values and the pages, since 2026-08-03. Follows the window —
        `windowChanged` is the notifier because the columns listed ARE the
        window's, and `set_cells` emits it too so the used-row marks stay
        true.

        ENTERED FROM THE PICKER, THE VALUES LEAD: `_help_origin` is
        already the fact that says where the reader came from, and a reader
        who left the palette is asking what a letter means, not which
        columns are in view. The QML's binding re-evaluates on `helping`, so
        the reorder is read at the moment the view opens.

        AIMED, SINCE 2026-08-09: `topics` marks the row(s) `beginHelp` was
        given, and the QML scrolls to the first mark and highlights every
        one. Page-scope opens carry no topics and read exactly as they
        always did.
        """
        return patch_points.help_entries(
            self._shown, self._start,
            values_first=bool(self._help_origin
                              and self._help_origin.get("picking")),
            topics=self._help_topics)

    @Property(list, notify=helpingChanged)
    def helpTopics(self) -> list:
        """The anchor ids the open help is aimed at — empty page-scope."""
        return list(self._help_topics)

    @Property(str, notify=helpingChanged)
    def helpReturn(self) -> str:
        """Where CLOSE goes, named — `""` (the grid, the unremarkable case),
        `"picker"`, or an info mode (`"formulas"`/`"config"`). The band's
        return note reads it, because a detour that says where it ends is a
        detour a player will actually take."""
        if not self._helping or not self._help_origin:
            return ""
        mode = self._help_origin.get("info_mode", "grid")
        if mode != "grid":
            return mode
        if self._help_origin.get("picking"):
            return "picker"
        return ""

    @Property(bool, notify=stashingChanged)
    def stashing(self) -> bool:
        """Whether the parked-patch list is up."""
        return self._stashing

    @Slot()
    def beginStash(self) -> None:
        if self._stashing:
            return
        self._cancel_tap()
        self.cancelPick()
        self.cancelHelp()
        self.cancelArming()
        self.cancelFormulaDetail()
        self._stashing = True
        self.stashingChanged.emit()

    @Slot()
    def cancelStash(self) -> None:
        if not self._stashing:
            return
        self._stashing = False
        self.stashingChanged.emit()

    @Property(bool, notify=armingChanged)
    def arming(self) -> bool:
        """Whether the source list is up."""
        return self._arming

    @Property(list, notify=windowChanged)
    def rowChoices(self) -> list:
        """All seventeen source rows, marked with what this preset uses.

        `windowChanged` rather than `patchChanged` for `grid`'s own reason —
        it is what `set_cells` emits, and one notifier per property.
        """
        return patch_points.row_choices(self._shown)

    @Slot()
    def beginArming(self) -> None:
        """Show the source list. Allowed with nothing selected: choosing a row
        to extend the patch with is not a statement about a cell."""
        if self._arming:
            return
        self._cancel_tap()
        self.cancelPick()
        self.cancelHelp()
        self.cancelStash()
        self.cancelFormulaDetail()
        self._arming = True
        self.armingChanged.emit()

    @Slot()
    def cancelArming(self) -> None:
        if not self._arming:
            return
        self._arming = False
        self.armingChanged.emit()

    @Slot(int)
    def chooseRow(self, row: int) -> None:
        """Arm a row from the list and close it.

        Arming a row the preset ALREADY uses is not an error and is not a
        no-op worth refusing — it simply changes nothing, because the row is
        drawn either way. Refusing would make the list's used rows unpressable,
        and a sweep files an unpressable control as inert.
        """
        self.armRow(row)
        self.cancelArming()

    @Slot()
    @Slot(str)
    def beginHelp(self, topic: str = "") -> None:
        """Show the help view. Allowed with nothing selected — the axes are a
        fact about the instrument, not about any cell.

        FROM ANYWHERE IT IS A DETOUR: `_help_origin` captures where the
        reader came from BEFORE anything is cancelled, and `cancelHelp` puts
        that state back — the picker mid-choice, the FORMULAS editor
        mid-edit. A reader who left a half-made choice to ask what `E` means
        comes back to it.

        `topic` AIMS the open — zero or more space-separated anchor ids
        (`"#row-direct1 #col-a2"`, the point band's pair; `"#macro-46-88"`,
        the macro picker's WHY line). Empty is today's page-scope open,
        unchanged. A `#col-…` topic outside the window MOVES the window to
        show it — the help follows the window, so aiming at a column is
        aiming the window too. An id nothing answers to is refused LOUDLY
        (a warning naming it) rather than silently highlighting nothing;
        the open itself still happens, page-scope.
        """
        if self._helping:
            return
        self._cancel_tap()
        origin = {"picking": self._picking, "info_mode": self._info_mode}
        self.cancelPick()
        # AND THE SOURCE LIST, because the rectangle holds ONE occupant. This
        # was one-directional when arming landed — `beginArming` cancelled
        # help and `beginHelp` did not cancel arming — so the two could both
        # be up, with whichever `visible` binding won drawing over the other.
        # `test_the_arm_list_and_the_picker_cannot_both_be_up` is what caught
        # it, on its first run.
        self.cancelArming()
        self.cancelStash()
        self.cancelFormulaDetail()
        # ...AND CONFIG/FORMULAS GIVE THE BAND BACK: the help view lives on
        # the GRID's own rectangle, so an open from the formula editor's "?"
        # chips has to land the band on GRID first — the origin above is
        # what returns it. Direct assignment rather than `setInfoMode`,
        # which would clear the origin this open just captured.
        if self._info_mode != "grid":
            self._info_mode = "grid"
            self.infoModeChanged.emit()
        self._help_origin = origin
        self._aim_help(topic)
        self._helping = True
        self.helpingChanged.emit()

    def _aim_help(self, topic: str) -> None:
        """Resolve a topic string into validated hit ids, moving the window
        for an out-of-view column. LOUD on a miss: a topic key is the
        contract between the "?" chips and this table, and a chip emitting
        an id nothing answers to is a drifted derivation, not a quiet
        no-op."""
        wanted = tuple(dict.fromkeys(t for t in topic.split() if t))
        if not wanted:
            self._help_topics = ()
            return
        for one in wanted:
            col = patch_points.column_for_help_topic(one)
            if col is not None:
                self._set_start(patch_points.window_showing(col, self._start))
        known = patch_points.help_topics(self._shown, self._start)
        for one in wanted:
            if one not in known:
                log.warning("help topic %r has no entry — opening page-scope",
                            one)
        self._help_topics = tuple(t for t in wanted if t in known)

    @Slot()
    def cancelHelp(self) -> None:
        if not self._helping:
            return
        # Consumed, not merely read: whatever happens below, a LATER help
        # session entered from the grid must not inherit this one's origin.
        origin = self._help_origin or {}
        self._help_origin = None
        self._help_topics = ()
        self._helping = False
        self.helpingChanged.emit()
        # The return path, generalised: an info mode is restored through the
        # ordinary `setInfoMode` (whose cancel discipline is all no-ops at
        # this point), the picker through the same direct flip the old
        # `_pick_behind_help` restore always used — and only with a cell
        # still selected, because a palette needs somewhere for its value
        # to go.
        mode = origin.get("info_mode", "grid")
        if mode != "grid":
            self.setInfoMode(mode)
        elif (origin.get("picking") and self._selected is not None
              and not self._picking):
            self._picking = True
            self.pickingChanged.emit()

    # ── The formula's own face, on the grid ─────────────────────────────
    #
    # `FormulaFace.qml` (§3.4) — letter, operator, four axis rows, blend —
    # reachable from the ordinary grid. It answers `Matrix.formula`/
    # `patch_points.formula_readout()` exactly as the band's one-line
    # summary already does; nothing here reads or writes anything new.

    @Property(bool, notify=formulaDetailChanged)
    def formulaDetail(self) -> bool:
        """Whether the formula face is up in place of the point band."""
        return self._formula_detail

    def _formula_known(self) -> bool:
        """The Python side of `MatrixPointBand.qml`'s own `formulaKnown` —
        `ccFormSel` is a cursor, so the held block is only about the
        selected cell when its `selector` still matches what the cell
        names. Kept here too, and not only in QML, so `beginFormulaDetail`
        can refuse on its own rather than trusting every future caller to
        gate the tap first."""
        if self._selected is None:
            return False
        wanted = self.selected["formula"]
        return (wanted > 0 and self._formula["held"]
                and self._formula["selector"] == wanted)

    @Slot()
    def beginFormulaDetail(self) -> None:
        """Refused with nothing selected or nothing known — QML gates the
        tap on `band.formulaKnown` too, so this is a backstop and not the
        only guard."""
        if not self._formula_known() or self._formula_detail:
            return
        self._cancel_tap()
        self.cancelPick()
        self.cancelHelp()
        self.cancelArming()
        self.cancelStash()
        self._formula_detail = True
        self.formulaDetailChanged.emit()

    @Slot()
    def cancelFormulaDetail(self) -> None:
        if not self._formula_detail:
            return
        self._formula_detail = False
        self.formulaDetailChanged.emit()

    # ── The formula's own face, PEEKED from the value picker ─────────────
    #
    # A SECOND way onto `FormulaFace`, 2026-08-06, beside the point band's
    # own three-tap FORMULA button (ASK/OPEN/CLOSE, above — about the
    # SELECTED cell), which is a TAP that leaves something open until a
    # second one closes it; this is a HOLD, and it is
    # about a SWATCH — one row of `value_palette()`'s FORMULA/FORMULA′ banks
    # — never the selected cell's current value. The owner's own words: "a
    # peek, not a navigation." `MatrixCell.qml`'s own Timer decides when a
    # hold has lasted long enough to become one (`formulaSwatch && tap.
    # pressed`, the same `TapHandler.pressed` boolean `Key.qml`'s auto-repeat
    # Timer already reads) and `pressed` going false decides when it ends —
    # this model tracks only WHICH selector is being peeked, the way
    # `formulaDetail` above tracks only whether the button's own face is open.
    #
    # THE SAME ASK, DELIBERATELY NOT A THIRD ONE: `formulaRequested` is the
    # identical signal `readFormula`/`browseFormula` already emit —
    # `ccFormSel` then `configToMidi`, `engine.request_formula` on the far
    # end — so a peeked formula answers through the SAME `FormulaRead`/
    # `Matrix.formula` state every other embedding of `FormulaFace` already
    # reads, and the identical staleness guard (the face's own `selector`
    # argument compared against `Matrix.formula.selector`) applies with no
    # new code anywhere. NOT routed through `browseFormula` though its shape
    # is close enough to borrow from: that call also moves `_browse_selector`,
    # the FORMULAS view's OWN state, and a swatch held for a second in the
    # picker has nothing to do with what that separate, WRITABLE view is
    # browsing — reusing it would leave a peek quietly pre-loading a formula
    # into a writable editor the player never opened.

    @Property(int, notify=formulaPeekChanged)
    def formulaPeek(self) -> int:
        """The swatch selector currently held past the long-press threshold,
        or 0. Names the SWATCH being considered, not the selected cell's
        current value — the picker is choosing a NEW value, and a hold asks
        what that CANDIDATE computes."""
        return self._formula_peek

    @Slot(int)
    def beginFormulaPeek(self, selector: int) -> None:
        """A formula swatch was held past the threshold, in the picker.

        Refused off the picker, or for a selector no swatch can name — QML
        gates the gesture too (`MatrixCell.formulaSwatch`), but every other
        `beginX` in this file keeps its own backstop and this is no
        exception. Re-asking is skipped exactly as `browseFormula` skips it:
        a block already held for this selector is not asked for twice.
        """
        selector = int(selector)
        if not self._picking or not patch_points.formula_selector(selector):
            return
        if selector != self._formula_peek:
            self._formula_peek = selector
            self.formulaPeekChanged.emit()
        if not (self._formula["held"] and self._formula["selector"] == selector):
            self.formulaRequested.emit(selector)

    @Slot()
    def cancelFormulaPeek(self) -> None:
        """The hold ended — the finger lifted, or dragged off the swatch.
        Closes the popup and commits nothing: unlike `setValue`, no cell
        changes and the picker's own selection and scroll are untouched."""
        if self._formula_peek == 0:
            return
        self._formula_peek = 0
        self.formulaPeekChanged.emit()

    # ── The band's other two occupants: CONFIG and FORMULAS ──────────────
    #
    # Re-homed here 2026-08-06 from `InfoView`'s own CONFIG/FORMULAS tabs —
    # `MatrixEditor.qml`'s corner toggle cycles GRID -> CONFIG -> FORMULAS
    # -> GRID. See `INFO_MODES`'s own docstring.

    @Property(str, notify=infoModeChanged)
    def infoMode(self) -> str:
        """Which of CONFIG/FORMULAS is up in place of the grid, or `"grid"`
        for neither. See `MatrixEditor.qml`'s own header."""
        return self._info_mode

    @Slot(str)
    def setInfoMode(self, mode: str) -> None:
        """Show CONFIG or FORMULAS in place of the grid, or return to it.

        Cancels every rectangle occupant on the way in — the identical
        discipline every `beginX` in this file already follows, because
        CONFIG and FORMULAS have no more business coexisting with the
        picker, the help view or arming than one another. Refuses a name
        `INFO_MODES` does not carry, logging rather than raising — the same
        shape `ViewState.infoView`'s own setter refuses an unknown tab.
        """
        if mode not in INFO_MODES:
            log.warning("no matrix info mode %r — there are %s",
                        mode, ", ".join(INFO_MODES))
            return
        if mode == self._info_mode:
            return
        if mode != "grid":
            self._cancel_tap()
            # The help ORIGIN before the cancels: `cancelPick` runs before
            # `cancelHelp` here, so a surviving origin would restore
            # `picking` UNDER the mode being set — both flags up, the exact
            # disagreement this discipline exists to make impossible.
            self._help_origin = None
            self.cancelPick()
            self.cancelHelp()
            self.cancelArming()
            self.cancelStash()
            self.cancelFormulaDetail()
        self._info_mode = mode
        self.infoModeChanged.emit()

    # THERE IS NO DOCK ANY MORE. VERIFY and HELP are plain `Slot` calls,
    # reached from elsewhere on the panel; the only view state this model
    # still owns for the rectangle is `picking` and `helping`.

    @Slot(int)
    @Slot(int, int, int)
    def setValue(self, value: int, dec_hi: int = 0, dec_lo: int = 0) -> None:
        """Commit what the selected point HOLDS. `ccMatVal`.

        `value` 0 is `matNC` and is how a connection is REMOVED — the same
        message either way, which is why deleting is not a second slot.

        THE DECIMALS ARE ALWAYS ACCEPTED AND ONLY EVER READ FOR `matDec`. Two
        registered signatures rather than defaults alone: QML resolves a slot
        by the signature it was registered with, so a one-argument call from a
        delegate that knows nothing about fractional constants needs one to
        land on.
        """
        if self._selected is None:
            return
        # SHUT ON THE WAY OUT, always. A palette left up behind a commit is a
        # grid nobody can see the result on — the whole reason the value is
        # worth setting is to watch the cell change.
        self.cancelPick()
        row, col = self._selected
        self.valueRequested.emit(row, col, int(value),
                                 int(dec_hi), int(dec_lo))

    @Slot(int)
    def step(self, direction: int) -> None:
        """Step the selected point by one — `ccTask` 88/89, one message.

        REFUSED FOR ANYTHING BUT +1/-1 HERE AS WELL AS IN `haken`, because a
        delegate passing a distance is the plausible mistake and the protocol
        has no multi-step form to answer it with: the message carries no
        amount, so a 5 would silently become a 1 somewhere below.
        """
        if self._selected is None:
            return
        if direction not in (1, -1):
            log.warning("a matrix step is +1 or -1, not %r — `numDecMat` and "
                        "`numIncMat` carry no amount", direction)
            return
        row, col = self._selected
        self.stepRequested.emit(row, col, int(direction))

    @Slot()
    def verify(self) -> None:
        """Ask the device for a whole configuration and compare it.

        ~605 messages and ~1.4 s, which is why it is a button. It is also the
        ONLY confirmation available: `matSelPos` gets no reply on this
        instrument, so there is nothing cheaper to fall back to.

        IT REMAINS A BUTTON THOUGH THE READBACK IS NOW AUTOMATIC. The two ask
        the same question and differ in who asked: the deadline fires because
        somebody stopped editing, this fires because somebody wants to know
        NOW, and ten seconds is a long time to wonder.
        """
        self._set_write("verifying", "reading the whole configuration back…")
        self.verifyRequested.emit()

    # ── What a formula IS ────────────────────────────────────────────────
    #
    # A cell says `formula E`. Stream 19 says what E computes, and the one part
    # of it this panel has room for is the part nothing else in the protocol
    # states at all: WHICH MACROS DRIVE IT. See `docs/EAGANMATRIX_FORMULAS.md`
    # §5 — the control text labels i..vi and stops, and all 84 extended macros
    # sit at their rest value in every capture, so a value cannot tell "wired"
    # from "never used".
    #
    # ─── THE ONE WAY THIS CAN BE WRONG WHILE LOOKING RIGHT ───────────────
    #
    # `ccFormSel` is a CURSOR the device holds. So there is always a block that
    # arrived last, and it is only sometimes the block for the cell under the
    # finger — a readout that drew whatever it had would be `Bridge.stale`'s own
    # failure, a reading left on screen describing something else. The whole
    # answer is that this property NEVER SAYS "the formula": it says which
    # formula, off the selector the DEVICE echoed, and the drawing compares that
    # against the cell it is drawn beside.
    #
    # THE JOIN IS A BINDING AND NOT A FIELD, deliberately. A property that
    # folded in the selection would need `formulaChanged` emitted from every
    # place the selection or the cells move — five call sites, one notifier per
    # property, and a missed one is exactly the `dataChanged(…, roles)` fault
    # this file already carries a note about. A QML binding reading BOTH
    # `Matrix.formula` and `Matrix.selected` is re-evaluated when either moves,
    # which is the property system doing the bookkeeping instead.
    # `MatrixPointBand.qml`'s `formulaKnown` is that binding, and
    # `test_formula_read.py` asserts it at the pixels — a model test cannot say
    # a model reaches pixels.

    @Property("QVariant", notify=formulaChanged)
    def formula(self) -> dict:
        """The block the instrument described, and which formula it was.

        Every key is present in every state, so a binding never reads
        `undefined` — `patch_points.formula_readout` is the one shape.
        """
        return dict(self._formula)

    def set_formula(self, state: str, selector: int, macros: dict,
                    ids: int, note: str, config: dict | None = None) -> None:
        """What the engine made of a formula read. ONE call, whole state.

        Never a mark-then-fill: `Stale`'s rule at this granularity. A preset
        change arrives here as the empty state rather than as a clear followed
        by something, so the panel cannot blink through a state that was never
        true.

        `config` defaults to `None` (read as empty) rather than being
        required: every existing caller that has nothing but the macros to
        report — `render_ui.py`'s `reading`/`unanswered` seeds among them —
        stays a five-argument call, and the readout's own shape already
        treats an absent id as absent rather than invented.
        """
        built = patch_points.formula_readout(state, selector, macros, ids,
                                             note, config)
        # The raws are kept in step even when the WORDED readout comes out
        # identical — they are what `formulaFields` and the step slot read.
        self._formula_macros = dict(macros or {})
        self._formula_config = dict(config or {})
        if built == self._formula:
            return
        self._formula = built
        self.formulaChanged.emit()
        # The FORMULAS view's fields and browse card both read the block too.
        self.formulaBrowseChanged.emit()
        if built["state"] == "none" and self._formula_written:
            # The block was dropped whole — a preset change, or a recall
            # after a write. Whatever was poked is gone with it, so the
            # "changes last until the next recall" note and the last write's
            # verdict must go too: the recall it promised has happened.
            self._formula_written = False
            self._formula_write_state = "idle"
            self._formula_write_note = ""
            self.formulaWriteChanged.emit()

    @Slot()
    def readFormula(self) -> None:
        """Ask the instrument to describe the formula the SELECTED cell names.

        REFUSED FOR A CELL THAT NAMES NONE, in the model rather than only in
        the button's `enabled`: a selector taken from an axis or a constant
        would address a formula nobody is looking at, and the device would hold
        that cursor for the rest of the preset.

        IT IS A READ AND THERE IS NO WRITE BESIDE IT. Formulas are writable —
        measured — but every formula reachable from this grid is one the loaded
        patch USES, and "inaudible whether or not it lands" is the entire
        safety argument for the only formula write ever made here.
        """
        if self._selected is None:
            return
        cell = self._shown.get(self._selected)
        selector = patch_points.formula_selector(cell.value if cell else 0)
        if not selector:
            log.warning("no formula to read: the selected cell holds %r",
                        patch_points.value_name(cell.value if cell else 0))
            return
        self.formulaRequested.emit(selector)

    # ── The FORMULAS view: browse all 44, edit the one in hand ───────────
    #
    # Part B of docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md.
    # Everything above this section is cell-gated: the FORMULA button reaches
    # a formula only through a cell that names it, and stays a purely read.
    # This is the standalone entry point — a list of
    # all forty-four, independent of any selection — and the ONE place a
    # formula write leaves the surface. Selecting which formula still goes
    # through the identical `ccFormSel` cursor mechanism (`formulaRequested`
    # -> `engine.request_formula`); only the entry point and the writability
    # are new.

    @Property(list, notify=patchChanged)
    def formulaList(self) -> list:
        """All 44 formulas, in bank order, each marked with whether the
        loaded patch uses it. The enumeration IS `patch_points.formula_list`
        — `value_palette()`'s own FORMULA rows, filtered — so the browsable
        list and the picker's swatches cannot drift. `used` is the same
        identity `probe_formula.py`'s own guard computes: a cell's value IS
        the selector. `patchChanged` because `used` is a fact about the
        cells."""
        used = {patch_points.formula_selector(p.value)
                for p in patch_points.points(self._shown)}
        return [{**entry, "used": entry["selector"] in used}
                for entry in patch_points.formula_list()]

    @Property("QVariant", notify=formulaBrowseChanged)
    def formulaBrowse(self) -> dict:
        """The browsed formula, and whether the loaded patch REFERENCES it —
        the in-use warning's whole source. `usedBy` names the cell(s), in
        `Point.source -> Point.target`'s own words, because a warning that
        only says "in use" without saying by what is less actionable than
        one that names the cell (design §5.4)."""
        selector = self._browse_selector
        used_by = ([f"{p.source} → {p.target}"
                    for p in patch_points.points(self._shown)
                    if patch_points.formula_selector(p.value) == selector]
                   if selector else [])
        return {"selector": selector,
                "name": (patch_points.value_name(selector)
                         if selector else ""),
                "brief": (patch_points.short_value_name(selector)
                          if selector else ""),
                "inUse": bool(used_by), "usedBy": used_by}

    def _formula_editable(self) -> bool:
        """Whether the held block IS the browsed formula's — the same
        staleness guard `formulaKnown` makes for the grid, restated for the
        browse selection. The write slots refuse on it, and `formulaFields`
        answers empty, so nothing can edit a block that describes some other
        formula."""
        return (self._browse_selector > 0 and self._formula["held"]
                and self._formula["selector"] == self._browse_selector)

    @Property(list, notify=formulaBrowseChanged)
    def formulaFields(self) -> list:
        """The browsed formula, field by field, for the editor's controls —
        `patch_points.formula_fields` over the RAW block. Empty unless the
        held read matches the browse selection, which is what keeps every
        control on the view honest about which formula it would be writing.
        """
        if not self._formula_editable():
            return []
        return patch_points.formula_fields(self._formula_macros,
                                           self._formula_config)

    @Slot(int)
    def browseFormula(self, selector: int) -> None:
        """Browse one formula, and ask the instrument to describe it.

        The ask goes through `formulaRequested` — the SAME cursor mechanism
        the grid's FORMULA button uses — unless the held block already
        describes this formula, in which case there is nothing to ask (the
        same no-re-ask rule the button's fourth tap keeps). Tapping the
        browsed formula again while it is NOT held re-asks, which is the
        retry after an `unanswered`.
        """
        selector = int(selector)
        if not patch_points.formula_selector(selector):
            log.warning("no formula %r to browse — selectors are 1..44",
                        selector)
            return
        if selector != self._browse_selector:
            self._browse_selector = selector
            self.formulaBrowseChanged.emit()
        if not (self._formula["held"]
                and self._formula["selector"] == selector):
            self.formulaRequested.emit(selector)

    @Slot(str, int)
    def writeFormulaField(self, key: str, value: int) -> None:
        """Commit one field of the browsed formula. The ONE write on this
        model, and it is FORMULAS-view-only by construction: it writes the
        BROWSED formula, which only that view sets.

        Refused unless the held block matches the browse selection — the
        engine re-checks against its own copy, so this is the first of two
        gates, not the only one. A `choice` value must be one the field
        offers; a `macro` value likewise — it arrives in the PICKER'S OWN
        1-based numbering, is validated against the same offered list
        (which is what enforces the CC117 46/88 exclusion: `_macro_choices`
        never offers them, so membership refuses them with no second list),
        and the zero-based ids translate to their raw value HERE, the write
        boundary (`patch_points.ZERO_BASED_MACRO_KEYS`); a `count`/`knob`
        is clamped to the field's own bounds.
        """
        if not self._formula_editable():
            log.warning("formula write refused: the block for the browsed "
                        "formula is not in hand — read it first")
            return
        entry = next((f for f in self.formulaFields if f["key"] == key), None)
        if entry is None:
            log.warning("no editable formula field %r right now — the "
                        "block's own gating ids decide which apply", key)
            return
        value = int(value)
        if entry["kind"] in ("choice", "macro"):
            if value not in {c["value"] for c in entry["choices"]}:
                log.warning("%s has no value %d — the choices are %s",
                            entry["label"], value,
                            ", ".join(str(c["value"])
                                      for c in entry["choices"]))
                return
            if (entry["kind"] == "macro"
                    and key in patch_points.ZERO_BASED_MACRO_KEYS):
                value -= 1
        else:
            value = max(entry["lo"], min(entry["hi"], value))
        self.formulaWriteRequested.emit(self._browse_selector,
                                        entry["pokeId"], value)

    @Slot(str, int)
    def stepFormulaField(self, key: str, delta: int) -> None:
        """Step one COUNT or KNOB field by `delta`, clamped to its bounds.

        The arithmetic is here rather than in QML so the clamp and the
        current raw value live beside the table that defines them. A step
        that lands where the field already is sends nothing — the ends of
        the range are not an infinite supply of identical pokes.

        `knob` steps exactly as `count` does — the KnobDial's drag is a
        stream of small deltas through this same slot, never a new write
        primitive (§7 of the 2026-08-09 redesign). `macro` fields are NOT
        steppable any more: a macro number is an ADDRESS, not a magnitude,
        and their picker commits through `writeFormulaField` instead.
        """
        if not self._formula_editable():
            log.warning("formula step refused: the block for the browsed "
                        "formula is not in hand — read it first")
            return
        entry = next((f for f in self.formulaFields if f["key"] == key), None)
        if entry is None or entry["kind"] not in ("count", "knob"):
            log.warning("no steppable formula field %r right now", key)
            return
        if not entry["known"]:
            log.warning("%s was not reported by this block — nothing to "
                        "step from", entry["label"])
            return
        wanted = max(entry["lo"], min(entry["hi"], entry["value"] + int(delta)))
        if wanted == entry["value"]:
            return
        self.formulaWriteRequested.emit(self._browse_selector,
                                        entry["pokeId"], wanted)

    @Property(str, notify=formulaWriteChanged)
    def formulaWriteState(self) -> str:
        return self._formula_write_state

    @Property(str, notify=formulaWriteChanged)
    def formulaWriteNote(self) -> str:
        """One sentence for the face — `Matrix.writeNote`'s own discipline:
        `sent` is the honest end of an unverified write, and there is no
        readback behind this one at all."""
        return self._formula_write_note

    @Property(bool, notify=formulaWriteChanged)
    def formulaEverWritten(self) -> bool:
        """Whether ANY formula write has been sent since the block was last
        dropped — the gate on the face's persistent "changes last until the
        next recall" note (design §5.6). Cleared when a `none` readout
        arrives, because the engine drops the block on exactly the recalls
        that undo the writes."""
        return self._formula_written

    def report_formula_write(self, state: str, note: str) -> None:
        """What the engine made of a formula write. Fed by `wiring.py` from
        `FormulaWrite`, exactly as `report_write` is from `PatchWrite`."""
        if state == "sent":
            self._formula_written = True
        if (state, note) == (self._formula_write_state,
                             self._formula_write_note):
            return
        self._formula_write_state, self._formula_write_note = state, note
        self.formulaWriteChanged.emit()

    # ── The CONFIG editor — the field table over the raw stream-20 block ──
    #
    # The FORMULAS editor's shape one stream over, with no cursor and no
    # held-block address check (stream 20 is the machine's one configuration
    # block, addressed completely by the poke itself) — and with THE GATE in
    # its place: `config_fields.CONFIG_WRITES_VERIFIED` is False, the engine
    # refuses every write while it stays so, and `configWritesVerified`
    # below is how the band's editor says that on screen instead of offering
    # a commit that silently does nothing.

    def set_config(self, config: dict) -> None:
        """The raw stream-20 block, as `wiring._on_patch` hands it off the
        patch dict — string-keyed there (the QVariantMap boundary), int
        coerced here, `dump_from_snapshot`'s own discipline."""
        coerced = {int(number): int(value)
                   for number, value in (config or {}).items()}
        if coerced == self._config:
            return
        self._config = coerced
        self.configChanged.emit()

    @Property(list, notify=configChanged)
    def configFields(self) -> list:
        """The 24 editable ids, field by field — `config_fields.
        config_fields` over the raw block. Empty until a dump has arrived,
        which is the same silence the band's own "no dump read yet" notice
        already words."""
        return config_fields.config_fields(self._config)

    @Property(bool, constant=True)
    def configWritesVerified(self) -> bool:
        """THE GATE, read-only, for the editor's own on-screen notice.
        Constant by construction: flipping it is a source edit citing a
        clean `probe_config_params.py` run, never something a session does.
        """
        return config_fields.CONFIG_WRITES_VERIFIED

    @Slot(int, int)
    def writeConfigField(self, poke_id: int, value: int) -> None:
        """Commit one CONFIG id. The FIRST of two gates — the engine
        re-checks everything against its own state, `CONFIG_WRITES_VERIFIED`
        above all — so this validates the SHAPE: the id must be one the
        current block lists (an omitted Opt row cannot be written, because
        no vocabulary could be sourced for it), a `choice` value must be
        one the field offers, and a `count` is clamped to its bounds."""
        poke_id, value = int(poke_id), int(value)
        entry = next((f for f in self.configFields
                      if f["pokeId"] == poke_id), None)
        if entry is None:
            log.warning("no editable config field %r right now — the block's "
                        "own pairings decide which apply", poke_id)
            return
        if entry["kind"] == "choice":
            if value not in {c["value"] for c in entry["choices"]}:
                log.warning("%s has no value %d — the choices are %s",
                            entry["label"], value,
                            ", ".join(str(c["value"])
                                      for c in entry["choices"]))
                return
        else:
            value = max(entry["lo"], min(entry["hi"], value))
        self.configWriteRequested.emit(poke_id, value)

    @Slot(int, int)
    def stepConfigField(self, poke_id: int, delta: int) -> None:
        """Step one COUNT field by `delta`, clamped — `stepFormulaField`'s
        twin, for the two count shapes here (`idTimeSel`, and an
        `idOscFilOpt` paired with a filter). A step that lands where the
        field already is sends nothing."""
        poke_id = int(poke_id)
        entry = next((f for f in self.configFields
                      if f["pokeId"] == poke_id), None)
        if entry is None or entry["kind"] != "count":
            log.warning("no steppable config field %r right now", poke_id)
            return
        if not entry["known"]:
            log.warning("%s was not reported by this block — nothing to "
                        "step from", entry["label"])
            return
        wanted = max(entry["lo"], min(entry["hi"], entry["value"] + int(delta)))
        if wanted == entry["value"]:
            return
        self.configWriteRequested.emit(poke_id, wanted)

    @Property(str, notify=configWriteChanged)
    def configWriteState(self) -> str:
        return self._config_write_state

    @Property(str, notify=configWriteChanged)
    def configWriteNote(self) -> str:
        """One sentence for the band — today always the gate's own refusal,
        which is exactly what the editor should show for a commit nobody
        has verified the instrument accepts."""
        return self._config_write_note

    def report_config_write(self, state: str, note: str) -> None:
        """What the engine made of a config write. Fed by `wiring.py` from
        `ConfigWrite`, exactly as `report_formula_write` is from
        `FormulaWrite`."""
        if (state, note) == (self._config_write_state,
                             self._config_write_note):
            return
        self._config_write_state, self._config_write_note = state, note
        self.configWriteChanged.emit()

    def report_write(self, state: str, note: str, pending=()) -> None:
        """What the engine made of it, and what is still outstanding.

        `pending` is the WHOLE set every time — see `events.PatchWrite`. It is
        applied even when the state is unusable, because a refusal is exactly
        the moment the overlay must be right: the write did not happen, so
        whatever the panel was about to draw for it must not appear.
        """
        self.set_pending(pending)
        if state not in WRITE_STATES:
            log.warning("no write state %r — there are %s",
                        state, ", ".join(WRITE_STATES))
            return
        self._set_write(state, note)

    def set_pending(self, pending) -> None:
        """The edits sent and not yet answered, laid over what the device said.

        `((row, col, value, muted, dec_hi, dec_lo), ...)` — flat tuples rather
        than `Cell`s, because this crosses an event boundary and the event
        belongs to the core rather than to the surface. `patch_points` rebuilds
        them: `osmose.qt` may not reach `osmose.wire`, and `test_layering`
        caught the import that assumed otherwise on the first run.

        IT EMITS THE SAME THREE SIGNALS `set_cells` DOES, for the same reason:
        `grid` is notified by `windowChanged` alone, so a change to the cells
        that fired only `patchChanged` would leave every delegate in the grid
        drawing what it last read. That is `dataChanged(…, roles)` omitting a
        role — the model right, and the delegate never asking again.
        """
        built = patch_points.cells_from_pending(pending)
        if built == self._pending:
            return
        self._pending = built
        self.patchChanged.emit()
        self.windowChanged.emit()
        self.formulaBrowseChanged.emit()
        if self._selected is not None:
            self.selectionChanged.emit()

    def _set_write(self, state: str, note: str) -> None:
        if (state, note) == (self._write_state, self._write_note):
            return
        self._write_state, self._write_note = state, note
        self.writeChanged.emit()
