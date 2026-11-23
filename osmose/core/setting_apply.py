################################################################################
# setting_apply.py — putting a SAVED SETTING back: the preset first, then only
# what differs, and nothing at all while the preset is still changing.
#
#   WAIT_DUMP → KNOBS → CELLS → CONFIG → FORMULAS (read → echo → pokes)* → DONE
#                                   any of them → ABORTED
#
# ─── IT HAS NO SEND PATH OF ITS OWN ─────────────────────────────────────────
#
# Every message it causes leaves through a door a finger already uses —
# `set_value`, `set_cell_value`/`set_cell_mute` (via `_write_cells`),
# `write_config_field`, `request_formula`, `write_formula` — so the recall
# gate, the outbound hold, `note_user_send` (which keeps the preset's factory
# snapshot "as it LOADS") and every refusal those carry apply unchanged. A
# refusal from any of them ABORTS the run: what is left of it would be aimed
# at a moment that has gone, and a burst at an instrument mid-preset-change is
# the one thing this project never sends.
#
# ─── IT STARTS ON THIS RECALL'S CONFIGURATION, NEVER ON THE GATE ────────────
#
# The gate reopens on ANY dump — the ~20-message announcement that arrives
# ~1.4 s before the patch, or the idle poll's leftover dump of the preset just
# left — so "the gate is open" is not "the preset is loaded". `on_dump` takes
# only a dump that opened `s_Mat_Poke` (a configuration, not an announcement)
# and names the setting's preset — and whose CAPTURE OPENED AFTER THE RECALL.
# The name is not enough on its own: recalling a setting of the preset already
# loaded can land inside the idle poll's dump of that very preset, which names
# it, carries `s_Mat_Poke`, and is admitted (`Conversation.admit` takes a
# leftover that names the awaited preset as the answer). It still describes
# the moment BEFORE the recall, while the instrument may be reloading. So the
# applier keeps the recall's `horizon` (the collector's capture id when it
# went out) and refuses any capture at or below it. If the real answer was
# swallowed into that leftover, the WAIT_DUMP backstop aborts: a safe failure.
# The engine then queues the
# first step BEHIND its own deferred patch build, so `_matrix_config` — the
# CONFIG phase's comparison — is the new preset's and not the seed's.
#
# ─── FORMULAS ARE READ BEFORE THEY ARE POKED ────────────────────────────────
#
# A stream-19 poke lands wherever the device's `ccFormSel` cursor is, and
# `write_formula` refuses unless a held read for that selector proves where.
# So each saved formula is one wait: ask, see the echo, then poke only the ids
# whose held value differs. One at a time, because the cursor is one cursor.
#
# ─── IT NEVER RETRIES ───────────────────────────────────────────────────────
#
# Each wait has a wall-clock backstop (`SETTING_STEP_PATIENCE_S`). Past it, or
# on a recall, a scan or a disconnect, the run ABORTS with a note naming the
# phase it reached, and the panel says the setting was only partly applied.
################################################################################

from ..log import logger
from ..wire import haken, matrix_names
from ..wire.dump import FORMULA_CONFIG_IDS, FORMULA_MACRO_AXES, Cell
from .modes import Mode
from .setting_state import SettingState
from .timing import SETTING_STEP_PATIENCE_S

log = logger("midi")

WAIT_DUMP = "WAIT_DUMP"
KNOBS = "KNOBS"
CELLS = "CELLS"
CONFIG = "CONFIG"
FORMULAS = "FORMULAS"
DONE = "DONE"
ABORTED = "ABORTED"

FINISHED = frozenset({DONE, ABORTED})


def same_name(a: str, b: str) -> bool:
    return (a or "").strip().lower() == (b or "").strip().lower()


def held_formula_value(formula, poke_id: int) -> int | None:
    """What a held `FormulaRead` says `poke_id` holds, or None if it does not.

    The held block is keyed two ways — the three macro ids by AXIS, the rest by
    `FORMULA_CONFIG_IDS`' names — exactly as `Engine.write_formula` folds a
    poke back in. None means the block did not carry it, which the caller
    treats as a difference: poking an id that already holds the value costs two
    messages, and skipping one that does not loses the setting.
    """
    if poke_id in matrix_names.FORMULA_XYZ_MACRO_IDS:
        axis = FORMULA_MACRO_AXES[
            matrix_names.FORMULA_XYZ_MACRO_IDS.index(poke_id)]
        return formula.macros.get(axis)
    for key, pid in FORMULA_CONFIG_IDS.items():
        if pid == poke_id:
            return formula.config.get(key)
    return None


class Applier:
    """One saved setting on its way back to the instrument. See the header."""

    def __init__(self, state: SettingState, name: str, preset_name: str,
                 armed_at: float, *, horizon: int = 0) -> None:
        self.state = state
        self.name = name
        self.preset_name = preset_name
        self.phase = WAIT_DUMP
        #: `Collector.current_capture_id` as the recall left: a capture with
        #: an id at or below it was already open, so it cannot be the answer.
        self.horizon = horizon
        #: The phase it had reached when it stopped; for the note.
        self.reached = WAIT_DUMP
        self.note = ""
        self._deadline = armed_at + SETTING_STEP_PATIENCE_S
        self._formulas = sorted(state.formulas)
        #: The selector whose read is outstanding, or None between reads.
        self._asked: int | None = None
        #: What KNOBS left in the driver's QUEUE rather than on the wire, by
        #: parameter id, at the value it queued — so an abort can take back
        #: exactly these and nothing a finger queued (`Engine._drop_setting_queue`).
        self.queued: dict[str, int] = {}

    @property
    def finished(self) -> bool:
        return self.phase in FINISHED

    # ── What moves it ────────────────────────────────────────────────────

    def on_dump(self, dump, capture_id: int | None = None,
                now: float | None = None) -> bool:
        """A dump was admitted. Is it the one this recall was waiting for?

        Only a CONFIGURATION (it opened `s_Mat_Poke`) naming the setting's
        preset, out of a capture opened AFTER the recall (`capture_id` above
        the horizon; an unknown id is refused). Returns whether it started the
        run.
        """
        if self.phase != WAIT_DUMP:
            return False
        if capture_id is None or capture_id <= self.horizon:
            return False
        if haken.Stream.MAT_POKE not in dump.streams_seen:
            return False
        if not same_name(dump.preset_name, self.preset_name):
            return False
        self.phase = KNOBS
        if now is not None:
            # A fresh backstop for the phases' own wait (`step`): the one the
            # recall armed has been spending itself on the dump.
            self._deadline = now + SETTING_STEP_PATIENCE_S
        return True

    def abort(self, note: str) -> None:
        """Stop, and send nothing more. Idempotent; a finished run stays put."""
        if self.finished:
            return
        self.reached = self.phase
        self.phase = ABORTED
        self.note = f"{note} — stopped at {self.reached.lower()}"
        log.warning("setting %r: %s", self.name, self.note)

    def step(self, engine, now: float) -> None:
        """Do one phase's work, or check one wait. Never more than one phase."""
        if self.finished:
            return
        if engine._conversation.mode is Mode.SCANNING:
            self.abort("a scan owns the instrument")
            return
        if self.phase == WAIT_DUMP:
            if now > self._deadline:
                self.abort(f"the preset's configuration never arrived within "
                           f"{SETTING_STEP_PATIENCE_S:.0f}s")
            return
        # A PRESET CHANGE MADE ON THE INSTRUMENT ITSELF never passes through
        # `recall()`, so nothing else stops the run: the gate stays open, and
        # the next formula read would be answered by the NEW sound, its echo
        # matching the selector, and the setting poked into it. Asked before
        # every phase's work, so nothing more leaves once the name has moved.
        if not same_name(engine._name, self.preset_name):
            self.abort("the preset changed on the instrument")
            return
        # ...AND NOTHING WHILE A BURST IS ARRIVING, as `_formula_step` already
        # waits. A config poke sent mid-capture makes the report describe a
        # moment that never existed — the flush holds a knob's poke for that
        # reason, which leaves it QUEUED, where an abort has to chase it — and
        # a cell or CONFIG write lands in the same report. Inside the phase's
        # own backstop, so an instrument that never stops talking ends the run.
        if self.phase in (KNOBS, CELLS, CONFIG) and engine._collector.collecting:
            if now > self._deadline:
                self.abort("the instrument stayed busy past "
                           f"{SETTING_STEP_PATIENCE_S:.0f}s")
            return
        if self.phase == KNOBS:
            self._knobs(engine)
            self.phase = CELLS
            self._deadline = now + SETTING_STEP_PATIENCE_S
        elif self.phase == CELLS:
            if self._cells(engine):
                self.phase = CONFIG
                self._deadline = now + SETTING_STEP_PATIENCE_S
        elif self.phase == CONFIG:
            if self._config(engine):
                self.phase = FORMULAS
                self._deadline = now + SETTING_STEP_PATIENCE_S
        elif self.phase == FORMULAS:
            self._formula_step(engine, now)

    # ── The phases ───────────────────────────────────────────────────────

    def _knobs(self, engine) -> None:
        """`set_value` for each knob whose held value differs.

        Compared at the resolution the engine HOLDS — `Reading.value` is the
        parameter's own domain, a 14-bit macro already widened — so a dump
        that reports the saved value is no difference. Queued, not sent: the
        next flush puts them out, and it runs ahead of the next phase's step.
        """
        for param_id, value in sorted(self.state.knobs.items()):
            try:
                param = engine._map.by_id(param_id)
            except KeyError:
                log.warning("setting %r: no parameter %r any more — skipped",
                            self.name, param_id)
                continue
            if param.scope != "preset":
                continue
            reading = engine._values.get(param_id)
            if reading is not None and int(reading.value) == int(value):
                continue
            engine.set_value(param_id, int(value))
            # `set_value` returns nothing, so a refusal cannot be seen here —
            # and "queued" is not "sent": the flush holds a poke while a
            # capture is open, and the driver queues everything while it is
            # silent. What is still queued is recorded, and an abort discards
            # it rather than let it reach whatever preset is loaded next.
            entry = engine._driver.pending.get(param_id)
            if entry is not None:
                self.queued[param_id] = entry[1]

    def _cells(self, engine) -> bool:
        """`Stash.difference`'s rule against the ribbon, then `_write_cells`.

        A saved cell of value 0 is NO CONNECTION — a pending removal captured
        through `cell_now` — and is left out of the wanted patch, so it reads as
        absent (removed if the instrument holds one) rather than as a write of
        nothing to an empty point.

        `set_cell_value` carries over the mute the cell already holds, so a
        saved mute that differs is stated after it with `set_cell_mute`.
        """
        saved = {address: cell for address, cell in self.state.cells.items()
                 if cell.value != 0}
        current = engine._ribbon
        wanted: dict[tuple[int, int], Cell] = {}
        for address, cell in saved.items():
            if current.get(address) != cell:
                wanted[address] = cell
        for address in current:
            if address not in saved:
                wanted[address] = Cell(value=0)
        if not wanted:
            return True
        if not engine._write_cells(wanted):
            self.abort("a patch point write was refused")
            return False
        for (row, col), cell in sorted(wanted.items()):
            if cell.value == 0 or engine.cell_now(row, col).muted == cell.muted:
                continue
            if not engine.set_cell_mute(row, col, cell.muted):
                self.abort("a patch point mute was refused")
                return False
        return True

    def _config(self, engine) -> bool:
        for poke_id, value in sorted(self.state.config.items()):
            if engine._matrix_config.get(poke_id) == value:
                continue
            if not engine.write_config_field(poke_id, value):
                self.abort(f"the CONFIG write to id {poke_id} was refused")
                return False
        return True

    def _formula_step(self, engine, now: float) -> None:
        if self._asked is None:
            if not self._formulas:
                self.phase = DONE
                return
            if engine._collector.collecting:
                # A dump somebody else asked for is arriving; `request_formula`
                # would refuse. Wait it out, inside the same backstop.
                if now > self._deadline:
                    self.abort("the instrument stayed busy past "
                               f"{SETTING_STEP_PATIENCE_S:.0f}s")
                return
            selector = self._formulas[0]
            if not engine.request_formula(selector):
                self.abort(f"the read of formula {selector} was refused")
                return
            self._asked = selector
            self._deadline = now + SETTING_STEP_PATIENCE_S
            return

        selector = self._asked
        formula = engine._formula
        if formula.state == "read" and formula.selector == selector:
            for poke_id, value in sorted(self.state.formulas[selector].items()):
                if held_formula_value(engine._formula, poke_id) == value:
                    continue
                if not engine.write_formula(selector, poke_id, value):
                    self.abort(f"a poke to formula {selector} was refused")
                    return
            self._formulas.pop(0)
            self._asked = None
            self._deadline = now + SETTING_STEP_PATIENCE_S
            return
        if formula.state == "unanswered" and formula.selector == selector:
            self.abort(f"formula {selector} was never described")
            return
        if now > self._deadline:
            self.abort(f"formula {selector} was not described within "
                       f"{SETTING_STEP_PATIENCE_S:.0f}s")
