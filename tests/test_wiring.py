################################################################################
# test_wiring.py — the one file that knows both sides, and the one that can
# forget.
#
# `wiring.py` is what keeps the models Qt-only and the core Qt-free. The cost of
# that split is that it has to be COMPLETE: an event with no line in it is a
# surface that has quietly stopped updating, and the only symptom is a panel
# that looks right and is out of date. So the first test here is not about
# behaviour at all — it is a census.
################################################################################

import inspect
from dataclasses import dataclass, field

import pytest

from osmose.core import events as ev
from osmose.qt.registry import build
from osmose.qt.wiring import IGNORED, Wiring
from osmose.wire.dump import Cell

from .surface import app


@pytest.fixture(autouse=True)
def _application():
    app()


@dataclass
class FakeSetting:
    """`store.SettingRow`, as far as the wiring reads it."""

    id: int
    bank: int
    program: int
    name: str
    state: dict = field(default_factory=dict)
    updated_at: str = ""


@dataclass
class FakeRow:
    """What `store.get(name)` answers with — the fields the address reads."""

    name: str = "alenvers"
    bank: int = 30
    program: int = 7
    placed: bool = True
    favourite: bool = False
    author: str = ""
    tags: tuple = ()


class FakeStore:
    """A lookup by name, and the ability to refuse.

    `trustworthy` is not decoration. v2 migrates a database to revision 0007
    and v1's chain stops at 0004, so a store really can come up unable to
    answer anything — and the panel's honest response is "no address", never a
    guessed slot.
    """

    def __init__(self, rows=(), trustworthy=True, raises=False):
        self.rows = {row.name: row for row in rows}
        self.trustworthy = trustworthy
        self.raises = raises
        self.asked: list[str] = []
        self.reads = 0
        self.settings: list = []
        self.setting_reads = 0
        self.renamed: list = []
        self.deleted: list = []

    def get(self, name):
        self.asked.append(name)
        if self.raises:
            raise RuntimeError("the preset database could not be opened")
        return self.rows.get(name)

    # ── What the browser reads. Counted, because "once per change" is the
    #    whole point of the Library model and a test can watch it.

    def ordered(self):
        self.reads += 1
        if self.raises:
            raise RuntimeError("the preset database could not be opened")
        return list(self.rows.values())

    def unscanned_slots(self, banks=None):
        return [(30, n) for n in range(3)]

    # ── Saved settings. A list of `SettingRow`-shaped things, and the two
    #    owner edits the wiring performs itself.
    def all_settings(self):
        self.setting_reads += 1
        if self.raises:
            raise RuntimeError("the preset database could not be opened")
        return list(self.settings)

    def rename_setting(self, setting_id, name):
        self.renamed.append((setting_id, name))
        found = next((s for s in self.settings if s.id == setting_id), None)
        if found is None or any(o.name.lower() == name.lower()
                                for o in self.settings
                                if o is not found and o.bank == found.bank
                                and o.program == found.program):
            return False
        found.name = name
        return True

    def delete_setting(self, setting_id):
        self.deleted.append(setting_id)
        before = len(self.settings)
        self.settings = [s for s in self.settings if s.id != setting_id]
        return len(self.settings) < before

    def empty_slots(self, banks=None):
        return [(30, 99)]


class FakeEngine:
    """An event bus, a store, and the two methods the wiring calls back into.

    No instrument and no scheduler — the wiring's whole job is a translation,
    and a translation should be testable without the thing being translated.
    The store is here because the wiring genuinely has to reach one: a dump
    reports what is loaded and never where it came from, so an address is a
    lookup by name and there is nowhere else it can happen without a model
    reaching a database.
    """

    def __init__(self, store=None) -> None:
        self.events = ev.EventBus()
        self.store = store if store is not None else FakeStore()
        self.browsing: list[bool] = []
        self.sent: list[tuple[str, int]] = []
        self.recalled: list[tuple[int, int]] = []
        self.starred: list[tuple[int, int, bool]] = []
        self.resyncs = 0
        self.cancels = 0
        self.tempos: list = []
        self.transport: list = []
        self.taps = 0
        self.scans: list[str] = []
        # The matrix editor's commands. They are here for the same reason
        # `recall` and `set_favourite` are: the wiring connects them at
        # construction, so a fake that has not got them fails every test in
        # this file at once rather than the one about writing — which is what
        # happened when `set_cell_value` and `nudge_cell` joined them on
        # 2026-08-03, and is the failure mode working.
        self.mutes: list[tuple[int, int, bool]] = []
        self.values_written: list[tuple[int, int, int, int, int]] = []
        self.steps: list[tuple[int, int, int]] = []
        self.verifies = 0
        # ...AND THE ONE READ THE MATRIX ASKS FOR, connected at construction
        # like every line above it. That is the third entry in this comment's
        # own list — `set_cell_value`, `nudge_cell`, and now this — and a
        # fake without it fails every test in this file at once rather than
        # the one about formulas, which is the failure mode working.
        self.formulas_read: list[int] = []
        self.formulas_written: list[tuple[int, int, int]] = []
        self.config_written: list[tuple[int, int]] = []
        self.stash_pushes: list = []
        self.stash_applies: list = []
        self.stash_drops: list = []
        # THE MIDI RING, WHICH THE WIRING HANDS STRAIGHT TO `Wire`. None is the
        # real shape of `--ring-mb 0` and the pane draws it as its own notice,
        # so a fake without the ATTRIBUTE is the same failure this class's
        # own comments already record above: `set_cell_value`. It fails every
        # test in this file at once, which is the failure mode working.
        self.ring = None
        self.looper_record_toggles = 0
        self.looper_plays = 0
        self.looper_stops = 0
        self.looper_selects: list[int] = []
        self.looper_toggle_takes: list[int] = []
        # Saved settings: connected eagerly like everything above.
        self.setting_recalls: list[int] = []
        self.setting_saves: list[str] = []
        self.save_answer = None
        self._snapshot = ev.EngineSnapshot()

    def snapshot(self) -> ev.EngineSnapshot:
        return self._snapshot

    def set_browsing(self, browsing: bool) -> None:
        self.browsing.append(browsing)

    def set_value(self, param_id: str, value: int) -> None:
        self.sent.append((param_id, value))

    def recall(self, bank: int, program: int) -> None:
        self.recalled.append((bank, program))

    def set_favourite(self, bank: int, program: int, on: bool) -> None:
        self.starred.append((bank, program, on))

    def resync(self) -> None:
        self.resyncs += 1

    def begin_scan(self, mode: str) -> None:
        self.scans.append(mode)

    def cancel_scan(self) -> None:
        self.cancels += 1

    def set_tempo(self, bpm: float) -> None:
        self.tempos.append(bpm)

    def set_clock_running(self, running: bool) -> None:
        self.transport.append(running)

    def tap(self) -> None:
        self.taps += 1

    def set_cell_mute(self, row: int, col: int, muted: bool) -> bool:
        self.mutes.append((row, col, muted))
        return True

    def set_cell_value(self, row: int, col: int, value: int,
                       dec_hi: int = 0, dec_lo: int = 0) -> bool:
        self.values_written.append((row, col, value, dec_hi, dec_lo))
        return True

    def nudge_cell(self, row: int, col: int, step: int) -> bool:
        self.steps.append((row, col, step))
        return True

    def verify_patch(self) -> bool:
        self.verifies += 1
        return True

    def request_formula(self, selector: int) -> bool:
        self.formulas_read.append(selector)
        return True

    # ...AND THE ONE FORMULA WRITE, 2026-08-06 — the FORMULAS view's field
    # editor. Connected at construction like every other line, so this class
    # has now done its all-tests-at-once failure a THIRD time; the structural
    # reason is documented on the stash's three below.
    def write_formula(self, selector: int, poke_id: int, value: int) -> bool:
        self.formulas_written.append((selector, poke_id, value))
        return True

    # ...AND THE CONFIG WRITE, 2026-08-09 — a FOURTH all-tests-at-once
    # failure for the same structural reason the comment above records. The
    # REAL engine's end of this connection is gated on
    # `config_fields.CONFIG_WRITES_VERIFIED` (flipped True 2026-08-09 on a
    # cited real-hardware run — design doc §2.1); this stub exists so
    # `Wiring.__init__`'s eager connect can find the name, same as every
    # entry above, independent of the real gate's own value.
    def write_config_field(self, poke_id: int, value: int) -> bool:
        self.config_written.append((poke_id, value))
        return True

    # THE STASH'S THREE. Missing them failed all of `test_wiring` at once when
    # the stash landed — the SECOND time this class has done that
    # (`set_cell_value` before it), and the reason is structural rather than
    # careless: `Wiring.__init__` connects a signal to `engine.<name>` eagerly,
    # so a fake short of one method fails at CONSTRUCTION and every test in the
    # file dies with the same `AttributeError` a long way from the cause.
    def stash_push(self, stamp: str) -> int:
        self.stash_pushes.append(stamp)
        return 0

    def stash_apply(self, index: int, *, take: bool = False) -> bool:
        self.stash_applies.append((index, take))
        return True

    def stash_drop(self, index: int) -> bool:
        self.stash_drops.append(index)
        return True

    # THE LOOPER'S FIVE (four from §3, plus `looper_toggle_take` from §4's
    # stacking), connected eagerly like every line above — a fake short one
    # method fails the whole file at construction, same failure mode
    # `set_cell_value`/the stash already record here.
    def recall_setting(self, setting_id: int) -> bool:
        self.setting_recalls.append(setting_id)
        return True

    def save_setting(self, name: str):
        self.setting_saves.append(name)
        return self.save_answer

    def looper_record_toggle(self) -> None:
        self.looper_record_toggles += 1

    def looper_play(self) -> None:
        self.looper_plays += 1

    def looper_stop(self) -> None:
        self.looper_stops += 1

    def looper_select(self, index: int) -> None:
        self.looper_selects.append(index)

    def looper_toggle_take(self, index: int) -> None:
        self.looper_toggle_takes.append(index)


@pytest.fixture
def wired(param_map):
    engine = FakeEngine()
    models = build(param_map, face_label="a", face_value="b")
    return engine, models, Wiring(engine, models)


def _cell(value: int = 2) -> Cell:
    """One live patch point. `value` 0 is NO connection, so it must not be 0."""
    return Cell(value=value)


def test_the_matrix_window_is_placed_from_the_NEW_presets_cells(wired):
    """THE NAME ARRIVES ~1.4 s BEFORE THE PATCH DOES, and the window has to
    wait for the second one.

    A preset change is TWO bursts: a ~20-message announcement carrying the name
    and then the ~650-message configuration carrying the matrix. `PresetIdentity`
    fires on the first, `Ribbon` on the second. So a `reopen()` made at the
    moment the name changed would compute `busiest_column` from the OUTGOING
    preset's cells — and `set_cells` deliberately never moves the window, so
    nothing would ever correct it. The grid would open on a column range chosen
    for the wrong sound, every time, and look perfectly plausible doing it.

    The SELECTION goes at the announcement, which is the opposite half of the
    same argument: an address that meant `Direct1 -> OscFilF1` in the preset you
    just left means something else now, and leaving it on the band for a second
    and a half is exactly the state `Bridge.stale` exists to prevent.
    """
    engine, models, _wiring = wired
    matrix = models.matrix

    # A preset whose patch is at the far LEFT of the matrix.
    engine.events.publish(ev.PresetIdentity(name="left hand"))
    engine.events.publish(ev.Ribbon(cells={(13, 1): _cell(), (13, 2): _cell()}))
    assert matrix.windowStart == 0
    matrix.select(13, 1)

    # ...and now one whose patch is at the far RIGHT. The name comes first.
    engine.events.publish(ev.PresetIdentity(name="right hand"))
    assert matrix.hasSelection is False, (
        "the previous preset's cell is still described on the band")

    engine.events.publish(ev.Ribbon(cells={(13, 59): _cell(), (13, 60): _cell()}))
    assert matrix.windowStart == 61 - matrix.windowSpan, (
        "the window was placed from the OUTGOING preset's cells — it opens on "
        "a column range chosen for the wrong sound")


def test_a_dump_of_the_SAME_preset_still_leaves_the_window_alone(wired):
    """The other half, and the reason the flag exists rather than `set_cells`
    simply always re-opening: the idle poll delivers a `Ribbon` every ten
    seconds, and a window that moved on each one would not hold still long
    enough to read."""
    engine, models, _wiring = wired
    matrix = models.matrix

    engine.events.publish(ev.PresetIdentity(name="one sound"))
    engine.events.publish(ev.Ribbon(cells={(13, 59): _cell()}))
    placed = matrix.windowStart

    matrix.showColumn(0)
    engine.events.publish(ev.Ribbon(cells={(13, 59): _cell(), (13, 60): _cell()}))

    assert matrix.windowStart == 0 != placed, (
        "an idle poll moved the window out from under the reader")


def test_the_RESET_baseline_is_the_presets_FIRST_cells_and_the_poll_cannot_move_it(wired):
    """The orange changed-mark's whole correctness, in the JOIN.

    The baseline must be the preset AS IT LOADS — the seeded snapshot or the
    answering configuration, whichever Ribbon arrives first after the name
    changed — because that is what RESET (a recall of the preset's own slot)
    puts back. The WRONG baseline is the idle poll's, and it is wrong in a
    way that reads as correct: the poll reports the device's current state,
    edits included, so a baseline that followed it would diff to nothing for
    ever. Only a wiring test can see this — the model is correct whichever
    Ribbon feeds it.
    """
    engine, models, _wiring = wired
    matrix = models.matrix

    engine.events.publish(ev.PresetIdentity(name="a sound"))
    assert matrix.baselineKnown is False, (
        "a preset change left the previous preset's baseline standing — "
        "every mark drawn in the next 1.4 s would be a diff against the "
        "sound just left")

    # The first Ribbon after the name change: the seed, or the answer.
    stored = {(13, 1): _cell(), (13, 2): _cell()}
    engine.events.publish(ev.Ribbon(cells=stored))
    assert matrix.baselineKnown is True and matrix.editedCount == 0

    # The idle poll, ten seconds later, reporting an instrument somebody has
    # edited: the CELLS follow it and the BASELINE must not.
    engine.events.publish(ev.Ribbon(cells={(13, 1): _cell()}))
    assert matrix.editedCount == 1, (
        "the poll's Ribbon moved the baseline with the cells, so a live edit "
        "diffs against itself and the mark can never appear")


def test_an_edit_before_the_ANSWERING_ribbon_must_not_become_the_RESET_baseline(wired):
    """The 2026-08-04 report's real mechanism (TODO.md's "OPEN BUG — RESET
    can go dark"), not the surface — `test_NO_NAVIGATION_ANYWHERE_clears_
    RESET_with_an_edit_outstanding` (test_matrix_editor.py) already rules
    that out.

    `_matrix_reopen` used to adopt WHATEVER `Ribbon` arrived next after a
    name change, however much later and whatever had happened meanwhile. If
    the preset's own config is late — or dropped, when `_publish_ribbon`
    skips a dump whose cells match what was last shown — and an edit lands
    first, the device then reports the EDITED value, and adopting it as the
    baseline makes `editedCount` read 0 with the edit still on the cell:
    RESET believes there is nothing to undo, which is worse than the
    honest "stored state unknown" the gap is supposed to mean.

    `event.clean` is the fix — the engine's own `Conversation.
    clean_since_identity`, cleared by the very `note_user_send()` every
    edit already calls — asked instead of re-derived from an unbounded
    latch.
    """
    engine, models, _wiring = wired
    matrix = models.matrix

    engine.events.publish(ev.PresetIdentity(name="a sound"))
    assert matrix.baselineKnown is False

    # An edit lands on the new preset before its own configuration does —
    # sent, fire-and-forget, with no readback: a later poll reports it baked
    # straight into the cells, not the sound as it loads.
    edited = {(13, 1): _cell(9)}
    engine.events.publish(ev.Ribbon(cells=edited, clean=False))

    assert matrix.baselineKnown is False, (
        "an edited poll became the baseline, so RESET now believes THIS is "
        "the stored state and there is nothing to undo")
    assert matrix.editedCount == 0, (
        "with no known baseline nothing can be marked — the same honest "
        "silence the gap right after the name change already means")

    # ONE SHOT, EVEN A SPENT ONE: `clean_since_identity` cannot go back to
    # True without a NEW identity change (only `note_user_send` clears it,
    # and nothing sets it again until the next name change), so a later
    # Ribbon for the SAME load would only ever repeat the same dirty
    # answer. A genuinely clean answer belongs to the NEXT preset, and the
    # ordinary mechanism still works for it.
    engine.events.publish(ev.PresetIdentity(name="a different sound"))
    engine.events.publish(ev.Ribbon(cells={(13, 1): _cell(2)}, clean=True))
    assert matrix.baselineKnown is True and matrix.editedCount == 0


################################################################################
# The census
################################################################################

def event_classes():
    """Every concrete Event the core declares."""
    return {obj for _name, obj in inspect.getmembers(ev, inspect.isclass)
            if issubclass(obj, ev.Event) and obj is not ev.Event}


def test_every_event_is_either_handled_or_declared_ignored():
    """The rule that makes forgetting impossible.

    Not "handled" — DECLARED. An event that carries no surface state is a
    legitimate thing, and `IGNORED` is where it says so with a reason and a
    milestone. What is refused is silence.
    """
    accounted = set(Wiring._HANDLERS) | set(IGNORED)
    orphans = sorted(c.__name__ for c in event_classes() - accounted)
    assert not orphans, (
        f"{orphans} reach the surface through nothing. Give each a handler, or "
        f"a line in wiring.IGNORED saying which milestone claims it.")


def test_nothing_is_both_handled_and_ignored():
    both = sorted(c.__name__ for c in set(Wiring._HANDLERS) & set(IGNORED))
    assert not both, f"{both} are in both tables; one of them is a lie"


def test_every_ignored_entry_names_a_reason():
    vague = [c.__name__ for c, why in IGNORED.items() if len(why) < 20]
    assert not vague, f"{vague} are ignored for no stated reason"


def test_an_unhandled_event_is_loud(wired, caplog):
    """A subscriber that silently drops something is a panel that silently
    stops updating."""

    class Surprise(ev.Event):
        pass

    engine, _models, _wiring = wired
    engine.events.publish(Surprise())
    assert "Surprise" in caplog.text


################################################################################
# What actually reaches the models
################################################################################

def test_the_device_arriving_reaches_the_header(wired):
    engine, models, _ = wired
    engine.events.publish(ev.DeviceStatus(connected=True, port_name="Osmose Port 2"))
    assert models.device.seen
    assert models.device.portName == "Osmose Port 2"


def test_the_sessions_identity_reaches_the_device_menu(wired):
    """`DeviceIdentity` is the ENGINE'S sticky copy speaking, never a dump —
    which is the whole flicker guard: a volunteered dump has no identity CCs
    and the engine publishes nothing for it, so nothing here can blank the
    menu's line. The empty publication is real, though: a replug genuinely
    un-knows the instrument."""
    engine, models, _ = wired
    engine.events.publish(ev.DeviceIdentity(stated="firmware 10.52, Osmose"))
    assert models.device.identity == "firmware 10.52, Osmose"
    engine.events.publish(ev.DeviceIdentity(stated=""))
    assert models.device.identity == ""


def test_adopt_carries_the_sessions_identity(param_map):
    """A surface built after the first dump cannot wait for the next event —
    the engine publishes identity on CHANGE, which for one instrument on one
    cable is exactly once per session, possibly long before this surface
    existed."""
    engine = FakeEngine(FakeStore([]))
    engine._snapshot = ev.EngineSnapshot(identity="firmware 10.52, Osmose")
    models = build(param_map, face_label="a", face_value="b")
    Wiring(engine, models)
    assert models.device.identity == "firmware 10.52, Osmose"


def test_the_reading_indicator_is_driven_by_sync_state(wired):
    engine, models, _ = wired
    engine.events.publish(ev.SyncState(reading=True))
    assert models.device.syncing
    engine.events.publish(ev.SyncState(reading=False))
    assert not models.device.syncing


def test_scan_progress_arrives_whole(wired):
    engine, models, _ = wired
    engine.events.publish(ev.ScanProgress(running=True, done=137, total=412,
                                          found=101, name="abyss lands",
                                          mode="full"))
    assert (models.device.scanRunning, models.device.scanDone) == (True, 137)
    assert models.device.scanTotal == 412
    assert models.device.scanName == "abyss lands"


def test_the_clock_reaches_the_tempo_block(wired):
    engine, models, _ = wired
    engine.events.publish(ev.ClockState(bpm=128.0, running=True, beat=3))
    assert (models.transport.bpm, models.transport.running) == (128.0, True)
    assert models.transport.beat == 3


def test_one_subscription_for_the_lot(wired):
    """Not one per model. The models do not know the bus exists."""
    engine, _models, wiring = wired
    assert engine.events._subscribers == [wiring.dispatch]


################################################################################
# The preset panel — two bursts composing into one picture
################################################################################

def test_the_announcement_and_the_config_compose(param_map):
    """THE SEQUENCE THE PANEL ACTUALLY SEES, in order. An announcement names
    the preset and carries a truncated tag line; the configuration a second
    later carries the author and the rest. The first must not blank what the
    second is about to supply, and the second must not be discarded for having
    arrived late."""
    engine = FakeEngine(FakeStore([FakeRow(name="jenny choir")]))
    models = build(param_map, face_label="a", face_value="b")
    Wiring(engine, models)

    engine.events.publish(ev.PresetIdentity(name="jenny choir",
                                            tags=("CL", "PA")))
    assert models.current.name == "jenny choir"
    assert models.current.author == ""

    engine.events.publish(ev.PresetIdentity(author="G.Bonneau",
                                            tags=("CL", "PA", "AI")))
    assert models.current.name == "jenny choir", "the config had no name in it"
    assert models.current.author == "G.Bonneau"
    assert len(models.current.tagChips) == 3


def test_the_address_is_looked_up_against_the_name_that_just_changed(wired):
    engine, models, _ = wired
    engine.store.rows = {"alenvers": FakeRow()}
    engine.events.publish(ev.PresetIdentity(name="alenvers"))
    assert models.current.address["known"] is True
    assert (models.current.address["bank"],
            models.current.address["program"]) == (30, 7)
    assert models.current.canRestore


def test_a_burst_with_no_name_does_not_re_ask_the_database(wired):
    """The config carries the author and not the name, and the answer cannot
    have changed — asking again is a SELECT per preset change for nothing."""
    engine, _models, _ = wired
    engine.store.rows = {"alenvers": FakeRow()}
    engine.events.publish(ev.PresetIdentity(name="alenvers"))
    engine.events.publish(ev.PresetIdentity(author="G.Bonneau"))
    assert engine.store.asked == ["alenvers"]


def test_a_preset_the_database_never_heard_of_has_no_address(wired):
    engine, models, _ = wired
    engine.events.publish(ev.PresetIdentity(name="alenvers"))
    engine.events.publish(ev.PresetIdentity(name="something else"))
    assert models.current.address["known"] is False
    assert models.current.canRestore is False


def test_an_untrustworthy_store_is_not_asked_at_all(param_map):
    """v1 logged the same failure once per preset change. An untrustworthy
    database knows nothing about where anything is, and that is an answer —
    not an error to repeat into the session log until it fills up."""
    engine = FakeEngine(FakeStore([FakeRow()], trustworthy=False))
    models = build(param_map, face_label="a", face_value="b")
    Wiring(engine, models)
    engine.events.publish(ev.PresetIdentity(name="alenvers"))
    assert engine.store.asked == []
    assert models.current.address["known"] is False


def test_a_store_that_raises_leaves_the_panel_standing(param_map, caplog):
    """Said once, and the panel carries on with no address rather than the
    surface coming down over a database fault."""
    engine = FakeEngine(FakeStore([FakeRow()], raises=True))
    models = build(param_map, face_label="a", face_value="b")
    Wiring(engine, models)
    engine.events.publish(ev.PresetIdentity(name="alenvers"))
    assert models.current.address["known"] is False
    assert "alenvers" in caplog.text


def test_the_badge_is_cleared_by_a_patch_with_nothing_in_it(wired):
    """Guarded on the dump having carried the configuration, never on whether
    it found cells — otherwise a preset with a genuinely empty matrix wears the
    previous one's insignia for as long as it is loaded."""
    engine, models, _ = wired
    engine.events.publish(ev.Ribbon(cells={(13, 13): _cell()}))
    assert any(stripe["lit"] for stripe in models.current.ribbon)
    engine.events.publish(ev.Ribbon(cells={}))
    assert not any(stripe["lit"] for stripe in models.current.ribbon)
    assert len(models.current.ribbon) == 61, "the silhouette is fixed"


def test_staleness_reaches_the_facets(wired):
    engine, models, _ = wired
    engine.events.publish(ev.Stale(facets={"values": True, "ribbon": True}))
    assert models.stale.values and models.stale.ribbon
    assert not models.stale.name


def test_the_snapshot_paints_the_panel_too(param_map):
    """The same census the header got at B1. A surface built after the engine
    started has to be able to draw the loaded preset without waiting for the
    next dump — which is ~1.4 s away at best and ten seconds away at worst."""
    engine = FakeEngine(FakeStore([FakeRow(name="alenvers")]))
    engine._snapshot = ev.EngineSnapshot(
        preset_name="alenvers", author="G.Bonneau", tags=("CL", "AI"),
        stale={"values": True})
    models = build(param_map, face_label="a", face_value="b")
    Wiring(engine, models)

    assert models.current.name == "alenvers"
    assert models.current.author == "G.Bonneau"
    assert models.current.canRestore
    assert models.stale.values
    assert len(models.current.ribbon) == 61


def test_the_keyboard_reaches_the_voice_lane(wired):
    """`KeyboardState` came off `IGNORED` on 2026-08-03 — the voice lane on
    the arp page is the consumer the entry was waiting for. The event is
    already gated to once a tick by the engine; here it only has to arrive."""
    engine, models, _ = wired
    sounding = ev.Voice(channel=3, note=60, velocity=127, bend=0.0,
                        pressure=0.5, slide=0.25, started_at=0.0)
    engine.events.publish(ev.KeyboardState(voices=(sounding,)))
    assert models.voices.count == 1

    # EMPTY IS A STATEMENT — a recall lets go of everything before the device
    # has said a word, and the lane must clear rather than hold the previous
    # hands on screen.
    engine.events.publish(ev.KeyboardState(voices=()))
    assert models.voices.count == 0


def test_the_snapshot_carries_the_keyboard_too(param_map):
    """A surface built mid-performance has heard no `KeyboardState` at all —
    `EngineSnapshot.keyboard` exists for exactly this consumer, and `adopt()`
    must hand it over or a render_ui fixture and the running app diverge."""
    engine = FakeEngine()
    engine._snapshot = ev.EngineSnapshot(keyboard=(
        ev.Voice(channel=2, note=64, velocity=127, bend=0.0,
                 pressure=0.7, slide=0.0, started_at=0.0),))
    models = build(param_map, face_label="a", face_value="b")
    Wiring(engine, models)

    assert models.voices.count == 1


def test_the_slider_link_reaches_both_things_that_draw_it(wired):
    """`Params` draws the ring on the macro it moves; `CurrentPreset` carries
    the id as text for the patch detail's line about it. One number, two
    consumers, and neither derives it from the other."""
    engine, models, _ = wired
    engine.events.publish(ev.SliderMacro(macro=3))
    assert models.current.sliderMacro == "macro_3"
    assert models.params.slider_param_id == "macro_3"
    engine.events.publish(ev.SliderMacro(macro=None))
    assert models.current.sliderMacro == ""


def test_the_slider_link_is_SPELT_THE_SAME_whether_adopted_or_published(param_map):
    """One state, one spelling.

    The two setters take different things and both accept an int without
    complaint: `Params.set_slider_macro` wants the macro NUMBER and spells the
    id itself, `CurrentPreset.set_slider_macro` wants the ID. `adopt()` handed
    the snapshot's number to both, so a surface built AFTER a dump had arrived
    carried `"3"` where one built before it carried `"macro_3"` — the same
    instrument in the same state describing itself two ways depending on the
    order of two unrelated events. Latent until B5, because nothing drew it.
    """
    engine = FakeEngine(FakeStore([]))
    engine._snapshot = ev.EngineSnapshot(preset_name="alenvers", slider_macro=3)
    models = build(param_map, face_label="a", face_value="b")
    Wiring(engine, models)

    assert models.current.sliderMacro == "macro_3"
    assert models.current.sliderMacro == models.params.slider_param_id


################################################################################
# The browser — the library, and what a finger asks the core to do
################################################################################

def test_the_library_is_read_at_the_first_paint(param_map):
    """A surface built after the engine started cannot replay what it missed,
    and the browser is the one thing with no event to wait for — nothing
    republishes a library that has not changed."""
    engine = FakeEngine(FakeStore([FakeRow(name="alenvers")]))
    models = build(param_map, face_label="a", face_value="b")
    Wiring(engine, models)
    assert models.library.totalCount == 1
    assert engine.store.reads == 1


def test_the_library_is_re_read_ONLY_when_something_displayed_changed(wired):
    """`LibraryChanged` is deliberately not emitted for a fresh snapshot: the
    idle poll brings a dump every ten seconds whose values drift constantly, and
    rebuilding a several-hundred-item model for a difference nobody can see is
    how a surface comes to stutter for no reason."""
    engine, _models, _ = wired
    before = engine.store.reads
    engine.events.publish(ev.ValuesChanged(values={}))
    assert engine.store.reads == before, "a value change re-read the library"
    engine.events.publish(ev.LibraryChanged())
    assert engine.store.reads == before + 1


def test_a_star_toggled_in_the_browser_moves_the_ADDRESS_too(wired):
    """THE GAP B3 LEFT AND NAMED. `address.favourite` is read out of the row,
    and starring is exactly what changes it — so without this the patch detail's
    star and the browser's disagree for up to ten seconds, two controls showing
    one fact differently."""
    engine, models, _ = wired
    engine.store.rows = {"alenvers": FakeRow(favourite=False)}
    engine.events.publish(ev.PresetIdentity(name="alenvers"))
    assert models.current.address["favourite"] is False

    engine.store.rows = {"alenvers": FakeRow(favourite=True)}
    engine.events.publish(ev.LibraryChanged())
    assert models.current.address["favourite"] is True


def test_the_loaded_preset_is_marked_in_the_browser(wired):
    engine, models, _ = wired
    engine.events.publish(ev.PresetIdentity(name="alenvers"))
    engine.store.rows = {"alenvers": FakeRow()}
    engine.events.publish(ev.LibraryChanged())
    current = {bytes(v): k for k, v in models.library.roleNames().items()}[b"current"]
    assert models.library.data(models.library.index(0, 0), current) is True


def test_starring_reaches_the_engine_and_not_the_store(wired):
    """The model cannot write. It asks, and the engine — which owns the store —
    publishes `LibraryChanged`, which is what re-reads."""
    engine, models, _ = wired
    engine.store.rows = {"alenvers": FakeRow(bank=30, program=7)}
    engine.events.publish(ev.LibraryChanged())
    models.library.toggleFavourite(30, 7)
    assert engine.starred == [(30, 7, True)]


def test_an_untrustworthy_store_gives_an_EMPTY_browser_and_not_a_crash(param_map):
    """v2 migrates a database to 0007 and v1's chain stops at 0004, so a store
    really can come up unable to answer anything. The panel must still work."""
    engine = FakeEngine(FakeStore([FakeRow()], trustworthy=False))
    models = build(param_map, face_label="a", face_value="b")
    Wiring(engine, models)
    assert models.library.totalCount == 0
    assert engine.store.reads == 0


def test_a_library_read_that_raises_leaves_the_browser_empty_and_says_so(param_map,
                                                                        caplog):
    engine = FakeEngine(FakeStore([FakeRow()], raises=True))
    models = build(param_map, face_label="a", face_value="b")
    Wiring(engine, models)
    assert models.library.totalCount == 0
    assert "could not read the preset library" in caplog.text


################################################################################
# The device menu and the scan panel
################################################################################

def test_the_menus_ASK_and_do_not_act(wired):
    """The instrument belongs to the driver and the store to the engine, so a
    model that reached either would need one standing behind it in every test.
    Same shape as `Library`'s star and recall."""
    engine, models, _ = wired
    models.device.reread()
    models.device.startScan("unscanned")
    models.device.cancelScan()
    assert (engine.resyncs, engine.scans, engine.cancels) == (1, ["unscanned"], 1)


def test_every_matrix_EDIT_reaches_the_engine_and_carries_its_address(wired):
    """Three writes now, where the editor had one for its whole life.

    Each states its own address in full — this instrument does not answer
    `matSelPos`, so there is no cursor to aim at and a model that emitted a
    bare "step the selected thing" would be asking the device to act on a
    position nobody can read.
    """
    engine, models, _ = wired
    models.matrix.select(13, 13)

    models.matrix.setMute(True)
    models.matrix.setValue(46)
    models.matrix.setValue(49, 20, 0)
    models.matrix.step(1)
    models.matrix.step(-1)

    assert engine.mutes == [(13, 13, True)]
    assert engine.values_written == [(13, 13, 46, 0, 0), (13, 13, 49, 20, 0)]
    assert engine.steps == [(13, 13, 1), (13, 13, -1)]


def test_a_step_of_anything_but_ONE_never_leaves_the_model(wired):
    """`numDecMat`/`numIncMat` carry NO AMOUNT, so a distance passed in would
    silently become a single step somewhere below — which reads as "the panel
    ignored how hard I pressed" rather than as a fault."""
    engine, models, _ = wired
    models.matrix.select(13, 13)
    for distance in (0, 5, -3, 127):
        models.matrix.step(distance)
    assert engine.steps == []


def test_what_is_OUTSTANDING_reaches_the_model_with_the_verdict(wired):
    """`PatchWrite.pending` is what makes an edit visible before the readback.

    The engine builds the sentence AND the set; this carries both across
    untouched. A wiring that passed the state and dropped the pending would
    leave the panel showing the device's last word for ten seconds after a tap
    — which is the fault the whole mechanism exists for.
    """
    _engine, models, wiring = wired
    wiring.dispatch(ev.PatchWrite(state="sent", note="mute sent",
                                  pending=((13, 13, 46, True, 0, 0),)))
    assert models.matrix.selected["has"] is False, "nothing is selected yet"
    models.matrix.select(13, 13)
    assert models.matrix.selected["muted"] is True
    assert models.matrix.selected["value"] == 46

    wiring.dispatch(ev.PatchWrite(state="confirmed", note="confirmed",
                                  pending=()))
    assert models.matrix.selected["muted"] is False, (
        "the outstanding set emptied and the panel is still drawing it")


################################################################################
# The one-frame defer
################################################################################

def test_a_recall_WAITS_ONE_FRAME(wired):
    """Qt paints no frame until the JS call stack unwinds, so a recall issued
    inside the tap handler keeps the browser on screen through everything it
    sets off — a several-hundred-row rebuild for a view one line from being
    destroyed. Deferring does not make that work faster; it makes it not happen.
    """
    engine, models, wiring = wired
    models.library.selectPreset(33, 84)
    assert engine.recalled == [], "the recall went out inside the tap"
    wiring.on_frame()
    assert engine.recalled == [(33, 84)]


def test_a_frame_with_nothing_pending_does_nothing(wired):
    engine, _models, wiring = wired
    wiring.on_frame()
    wiring.on_frame()
    assert engine.recalled == []


def test_only_the_LAST_choice_in_a_frame_is_recalled(wired):
    """Two taps inside one frame is a finger sliding off one row onto another.
    Recalling both would put the instrument through two preset changes back to
    back, and NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY."""
    engine, models, wiring = wired
    models.library.selectPreset(30, 1)
    models.library.selectPreset(33, 84)
    wiring.on_frame()
    assert engine.recalled == [(33, 84)]


def test_a_tag_chip_opens_the_browser(wired):
    """The model decides WHETHER — a Matrix code is refused — and the wiring
    decides where that is, because a page is `ViewState`'s business."""
    engine, models, _ = wired
    engine.store.rows = {"alenvers": FakeRow(tags=["AN"])}
    engine.events.publish(ev.LibraryChanged())
    models.library.showFilteredBy("AN")
    assert models.view.browsing


def test_a_refused_tag_does_not_open_the_browser(wired):
    _engine, models, _ = wired
    models.library.showFilteredBy("AD")      # a Matrix code — no menu for it
    assert not models.view.browsing


################################################################################
# ...and what goes back the other way
################################################################################

def test_opening_the_browser_tells_the_core_to_hold_off(wired):
    """The idle poll's precondition, fed by the object that knows what is on
    screen. Browsing touches nothing on the panel, so the idle timer counts it
    as idle and polls — and a dump takes ~1.4 s, so it is regularly still on the
    wire when the recall goes out, describing the preset you just LEFT.
    """
    engine, models, _ = wired
    models.view.go(models.view.browsePage)
    assert engine.browsing == [True]
    models.view.dismissBrowser()
    assert engine.browsing == [True, False]


def test_the_first_paint_comes_from_the_snapshot_not_from_events(param_map):
    """A surface built after the engine started cannot replay what it missed,
    and an event bus should not have to promise that it could."""
    engine = FakeEngine()
    engine._snapshot = ev.EngineSnapshot(
        connected=True, port_name="Osmose Port 2", reading=True,
        clock=ev.ClockState(bpm=96.0, running=True, beat=2),
        scan=ev.ScanProgress(running=True, done=7, total=128))
    models = build(param_map, face_label="a", face_value="b")
    Wiring(engine, models)

    assert models.device.seen and models.device.syncing
    assert models.device.portName == "Osmose Port 2"
    assert models.device.scanDone == 7
    assert (models.transport.bpm, models.transport.beat) == (96.0, 2)


################################################################################
# The transport — B6's arp page asks, the engine answers
################################################################################

def test_the_arp_page_asks_rather_than_acting(wired):
    """`Transport` cannot reach the wire, and must not.

    A model that could would need an engine standing behind it in every test —
    and this one in particular must not move its own values: a clock master
    sends START and then ADVANCES on each pulse, and the pulse timer is gated
    on things the surface cannot see (a recall, a scan). A surface that
    believed its own button would show a running transport through every one
    of them.
    """
    engine, models, _ = wired
    models.transport.setTempo(96.5)
    models.transport.setRunning(True)
    models.transport.tap()

    assert engine.tempos == [96.5]
    assert engine.transport == [True]
    assert engine.taps == 1
    # ...and NOTHING moved on the model itself: the engine publishes ClockState
    # and `set_clock` is the only thing that writes these.
    assert models.transport.bpm == 120.0
    assert not models.transport.running


def test_the_clock_moves_only_when_the_core_says_so(wired):
    engine, models, _ = wired
    engine.events.publish(ev.ClockState(bpm=96.5, running=True, beat=3))
    assert models.transport.bpm == 96.5
    assert models.transport.running
    assert models.transport.beat == 3


################################################################################
# `offline` — the surface stops being written to, and repaints on release
################################################################################

def test_a_frozen_wiring_drops_what_the_engine_says(wired):
    """`offline` is the control socket's third mode and it is one line on top
    of the second: `yield` stops us SENDING, this stops us APPLYING. The
    engine goes on collecting and decoding — none of it reaches a model."""
    engine, models, wiring = wired
    engine.events.publish(ev.ClockState(bpm=96.5, running=True, beat=3))
    assert models.transport.bpm == 96.5

    wiring.set_frozen(True)
    engine.events.publish(ev.ClockState(bpm=140.0, running=False, beat=9))
    assert models.transport.bpm == 96.5, "a frozen surface still moved"
    assert models.transport.beat == 3


def test_unfreezing_REPAINTS_rather_than_waiting_for_the_next_event(wired):
    """Whatever happened during the freeze was dropped, so a surface that
    simply resumed would keep showing the frozen picture until the idle poll
    brought a dump up to TEN SECONDS later — a panel that looks broken for
    exactly as long as it takes somebody to stop watching."""
    engine, models, wiring = wired
    wiring.set_frozen(True)
    engine.events.publish(ev.PresetIdentity(name="alenvers"))
    assert models.current.name != "alenvers"

    # The engine's own state moved while nobody was applying it. `adopt` is
    # what a surface built mid-session already does.
    engine._snapshot = ev.EngineSnapshot(preset_name="alenvers")
    wiring.set_frozen(False)
    assert models.current.name == "alenvers"


def test_freezing_twice_is_not_two_repaints(wired):
    """`set_frozen` is idempotent, so a client re-announcing its mode does not
    re-adopt a several-hundred-row library for nothing."""
    engine, _models, wiring = wired
    before = engine.store.reads
    wiring.set_frozen(True)
    wiring.set_frozen(True)
    wiring.set_frozen(False)
    wiring.set_frozen(False)
    assert wiring.frozen is False
    assert engine.store.reads == before + 1, "adopt ran more than once"


################################################################################
# Saved settings
################################################################################

def test_library_changed_after_a_save_reaches_the_browsers_settings(wired):
    """`Engine.save_setting` publishes `LibraryChanged` and nothing else, so
    that one event has to carry the settings to the browser too."""
    engine, models, _ = wired
    engine.store.rows = {"alenvers": FakeRow(bank=30, program=7)}
    engine.events.publish(ev.LibraryChanged())
    assert models.library.rowCount() == 1

    engine.store.settings = [FakeSetting(1, 30, 7, "bright")]
    engine.events.publish(ev.LibraryChanged())
    assert models.library.rowCount() == 2


def test_settings_are_read_when_the_surface_is_built(param_map):
    store = FakeStore([FakeRow(bank=30, program=7)])
    store.settings = [FakeSetting(1, 30, 7, "bright")]
    engine = FakeEngine(store)
    models = build(param_map, face_label="a", face_value="b")
    Wiring(engine, models)
    assert models.library.rowCount() == 2


def test_an_untrustworthy_store_lists_no_settings(param_map):
    store = FakeStore([FakeRow()], trustworthy=False)
    store.settings = [FakeSetting(1, 30, 7, "bright")]
    engine = FakeEngine(store)
    models = build(param_map, face_label="a", face_value="b")
    Wiring(engine, models)
    assert store.setting_reads == 0


def test_a_store_that_cannot_read_settings_leaves_the_presets(wired, caplog):
    engine, models, _ = wired
    engine.store.rows = {"alenvers": FakeRow()}
    engine.events.publish(ev.LibraryChanged())

    def broken():
        raise RuntimeError("locked")
    engine.store.all_settings = broken
    engine.events.publish(ev.LibraryChanged())
    assert models.library.rowCount() == 1
    assert "settings" in caplog.text


def test_tapping_a_setting_reaches_the_engine(wired):
    engine, models, wiring = wired
    engine.store.rows = {"alenvers": FakeRow(bank=30, program=7)}
    engine.store.settings = [FakeSetting(4, 30, 7, "bright")]
    engine.events.publish(ev.LibraryChanged())
    models.library.selectSetting(4)
    # HELD ONE FRAME, as a preset's tap is: nothing yet, inside the handler.
    assert engine.setting_recalls == []
    wiring.on_frame()
    assert engine.setting_recalls == [4]


def test_the_last_tap_in_a_frame_is_the_only_recall(wired):
    """A preset and a setting share ONE pending slot, so whichever was
    tapped last is the one recall — never both."""
    engine, models, wiring = wired
    engine.store.rows = {"alenvers": FakeRow(bank=30, program=7)}
    engine.store.settings = [FakeSetting(4, 30, 7, "bright")]
    engine.events.publish(ev.LibraryChanged())
    models.library.selectSetting(4)
    models.library.selectPreset(30, 7)
    wiring.on_frame()
    assert engine.recalled == [(30, 7)]
    assert engine.setting_recalls == []

    models.library.selectPreset(30, 7)
    models.library.selectSetting(4)
    wiring.on_frame()
    assert engine.recalled == [(30, 7)]
    assert engine.setting_recalls == [4]
    wiring.on_frame()
    assert engine.setting_recalls == [4], "a pending recall fires once"


def test_tapping_a_setting_forgets_the_applied_one_at_once(wired):
    engine, models, _ = wired
    engine.store.rows = {"alenvers": FakeRow(bank=30, program=7)}
    engine.store.settings = [FakeSetting(4, 30, 7, "bright")]
    engine.events.publish(ev.LibraryChanged())
    engine.events.publish(ev.SettingApply(state="done", name="bright"))
    models.library.selectSetting(4)
    assert models.current.setting == ""


def test_renaming_a_setting_goes_to_the_store_and_the_browser_follows(wired):
    engine, models, _ = wired
    engine.store.rows = {"alenvers": FakeRow(bank=30, program=7)}
    engine.store.settings = [FakeSetting(4, 30, 7, "bright")]
    engine.events.publish(ev.LibraryChanged())
    models.library.renameSetting(4, "brighter")
    assert engine.store.renamed == [(4, "brighter")]
    role = {bytes(v): k for k, v in models.library.roleNames().items()}
    assert models.library.data(models.library.index(1, 0),
                               role[b"settingName"]) == "brighter"
    assert models.current.applyNote == ""


def test_a_rename_that_clashes_says_so_and_changes_nothing(wired):
    engine, models, _ = wired
    engine.store.rows = {"alenvers": FakeRow(bank=30, program=7)}
    engine.store.settings = [FakeSetting(4, 30, 7, "bright"),
                             FakeSetting(5, 30, 7, "warm")]
    engine.events.publish(ev.LibraryChanged())
    models.library.renameSetting(4, "WARM")
    assert models.current.applyNote != ""
    role = {bytes(v): k for k, v in models.library.roleNames().items()}
    assert models.library.data(models.library.index(1, 0),
                               role[b"settingName"]) == "bright"


def test_deleting_a_setting_goes_to_the_store_and_the_browser_follows(wired):
    engine, models, _ = wired
    engine.store.rows = {"alenvers": FakeRow(bank=30, program=7)}
    engine.store.settings = [FakeSetting(4, 30, 7, "bright")]
    engine.events.publish(ev.LibraryChanged())
    models.library.deleteSetting(4)
    assert engine.store.deleted == [4]
    assert models.library.rowCount() == 1


def test_deleting_the_applied_setting_clears_it_from_the_panel(wired):
    engine, models, _ = wired
    engine.store.rows = {"alenvers": FakeRow(bank=30, program=7)}
    engine.store.settings = [FakeSetting(4, 30, 7, "bright")]
    engine.events.publish(ev.LibraryChanged())
    engine.events.publish(ev.SettingApply(state="done", name="bright"))
    models.library.deleteSetting(4)
    assert models.current.setting == ""


def test_renaming_the_applied_setting_renames_it_on_the_panel(wired):
    engine, models, _ = wired
    engine.store.rows = {"alenvers": FakeRow(bank=30, program=7)}
    engine.store.settings = [FakeSetting(4, 30, 7, "bright")]
    engine.events.publish(ev.LibraryChanged())
    engine.events.publish(ev.SettingApply(state="done", name="bright"))
    models.library.renameSetting(4, "brighter")
    assert models.current.setting == "brighter"


def test_the_appliers_progress_reaches_the_current_preset(wired):
    engine, models, _ = wired
    engine.events.publish(ev.SettingApply(state="waiting", name="bright"))
    assert models.current.setting == ""
    engine.events.publish(ev.SettingApply(state="applying", name="bright"))
    assert models.current.setting == ""
    engine.events.publish(ev.SettingApply(state="done", name="bright"))
    assert models.current.setting == "bright"
    engine.events.publish(ev.SettingApply(state="aborted", name="bright",
                                          note="a scan began"))
    assert models.current.setting == ""
    assert models.current.applyNote == "a scan began"


def test_a_plain_recall_forgets_the_applied_setting(wired):
    """The engine clears its own name on every recall. A recall of the preset
    that is ALREADY loaded moves no name, so the panel is told here."""
    engine, models, _ = wired
    engine.events.publish(ev.SettingApply(state="done", name="bright"))
    models.library.selectPreset(30, 7)
    assert models.current.setting == ""


def test_saving_asks_the_engine_and_the_panel_shows_the_new_setting(wired):
    engine, models, _ = wired
    engine.save_answer = FakeSetting(4, 30, 7, "bright")
    models.current.saveSetting("bright")
    assert engine.setting_saves == ["bright"]
    assert models.current.setting == "bright"
    assert models.current.applyNote == ""


def test_a_refused_save_says_so_on_the_panel(wired):
    engine, models, _ = wired
    engine.save_answer = None
    models.current.saveSetting("bright")
    assert engine.setting_saves == ["bright"]
    assert models.current.setting == ""
    assert models.current.applyNote != ""


def test_a_blank_name_is_refused_without_asking_the_engine(wired):
    engine, models, _ = wired
    models.current.saveSetting("   ")
    assert engine.setting_saves == []
    assert "name" in models.current.applyNote
