################################################################################
# test_config_editor.py — the CONFIG parameter editor: the write path behind
# THE GATE, the model surface, and the takeover UI on the CONFIG band.
#
# `test_formula_editor.py`'s own three-level shape (engine `panel`, model,
# rendered `surface`), for the 24 stream-20 ids `config_fields.py` covers —
# with the one difference that decides this file's headline tests:
#
#   `Engine.write_config_field` is gated on `config_fields.
#   CONFIG_WRITES_VERIFIED`, flipped True 2026-08-09 on a clean real-hardware
#   probe run (design doc §2.1). The first section proves the GATE MECHANISM
#   itself, monkeypatched shut regardless of today's real value — the
#   refusal path must keep working if a future firmware update ever needs
#   the gate closed again: every write refuses, NOTHING reaches the wire,
#   and the gate is checked BEFORE every other refusal so no state can
#   route around it.
#
#   The second section tests the path BEHIND the gate, monkeypatched open —
#   the wire form, the ordinary hardware gates, and the unconfirmed-edit
#   fold, pinned so the now-live constant enables an already-tested path
#   rather than a first draft.
################################################################################

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from osmose.core import config_fields
from osmose.core import events as ev
from osmose.qt import probe
from osmose.wire import haken

from .surface import Surface, run_for, tap_targets
from .test_engine import Panel, config_messages

LOADED = "fat model d"

#: The synthetic block the model/UI tests seed — oscillator 4 is LP so its
#: Opt row is the cascade count, 5 is OSCpwm so its Opt is a choice, and
#: 1..3 are OSCn so their Opt rows are omitted (`test_config_fields.py`'s
#: own MATRIX, restated string-keyed as `matrixConfig` crosses to Qt).
DEMO_MATRIX = {72: 0, 73: 0, 74: 0, 75: 5, 76: 18,
               77: 0, 78: 0, 79: 0, 80: 3, 81: 1,
               82: 0, 83: 1, 84: 0, 85: 0, 86: 0,
               100: 1, 101: 0, 102: 0, 103: 0, 104: 0,
               105: 0, 106: 0, 107: 2, 108: 0}


@pytest.fixture
def panel(param_map, tmp_path):
    from osmose.store.presets import PresetDatabase
    built = Panel(param_map,
                  store=PresetDatabase(f"sqlite:///{tmp_path / 'c.db'}"))
    built.deliver(config_dump_with_the_24())
    built.advance(1.0)
    built.seen.clear()
    built.wire.sent.clear()
    yield built
    built.engine.close()


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


@pytest.fixture
def surface_gate_shut(param_map, tmp_path, monkeypatch):
    """The SAME surface, built with the gate monkeypatched shut BEFORE the
    QML tree exists — `Matrix.configWritesVerified` is `constant=True`, so a
    binding built off it (the notice's own `visible`/`text`) is evaluated
    ONCE at construction and does not hear a patch applied after the fact.
    Anything asserting what the NOTICE ITSELF says while shut needs this
    fixture rather than a `monkeypatch.setattr` inside the test body."""
    monkeypatch.setattr(config_fields, "CONFIG_WRITES_VERIFIED", False)
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def config_dump_with_the_24() -> list:
    """`config_messages` plus a stream-20 poke per editable id, so the
    engine's held block carries the whole surface under test."""
    import mido
    body = config_messages(LOADED)[:-1]
    for poke_id, value in DEMO_MATRIX.items():
        body += haken.poke(haken.Stream.MAT_POKE, poke_id, value)
    body.append(mido.Message("program_change", channel=haken.CH_CONFIG,
                             program=0))
    return body


def writes(panel) -> list:
    return panel.events(ev.ConfigWrite)


def stream_openers(panel) -> list:
    return [m for m in panel.wire.sent
            if m.type == "control_change"
            and m.control == int(haken.CC.STREAM)]


################################################################################
# THE GATE — every write refuses, and nothing reaches the wire
################################################################################

def test_the_gate_refuses_every_write_and_NOTHING_reaches_the_wire(panel, monkeypatch):
    """The safety property itself, tested as a MECHANISM rather than as
    today's ambient value — `CONFIG_WRITES_VERIFIED` flipped True 2026-08-09
    on a cited real run (§2.1), but the refusal path it gates must still
    work correctly if a future firmware update ever needs it shut again, so
    this monkeypatches the constant rather than trusting whatever it
    currently is. With it False, a write to a perfectly valid id with a
    perfectly valid value refuses, sends nothing, and says why in so many
    words."""
    monkeypatch.setattr(config_fields, "CONFIG_WRITES_VERIFIED", False)
    assert panel.engine.write_config_field(82, 1) is False
    assert panel.wire.sent == []
    said = writes(panel)[-1]
    assert said.state == "refused"
    assert "not verified" in said.note
    assert "probe_config_params" in said.note
    assert "CONFIG_WRITES_VERIFIED" in said.note


def test_the_gate_is_checked_BEFORE_every_other_refusal(panel, monkeypatch):
    """An id outside the 24 and a value off the wire still refuse with the
    GATE's note — proof the gate is the first check, so no argument can
    reach a later branch while it is shut. Monkeypatched shut for the same
    reason as the test above: this is the mechanism, not today's value."""
    monkeypatch.setattr(config_fields, "CONFIG_WRITES_VERIFIED", False)
    assert panel.engine.write_config_field(999, 500) is False
    assert "not verified" in writes(panel)[-1].note
    assert panel.wire.sent == []


def test_the_gate_holds_across_every_id_of_the_24(panel, monkeypatch):
    monkeypatch.setattr(config_fields, "CONFIG_WRITES_VERIFIED", False)
    for poke_id in sorted(config_fields.EDITABLE_CONFIG_IDS):
        assert panel.engine.write_config_field(poke_id, 0) is False
    assert panel.wire.sent == []
    assert all(said.state == "refused" for said in writes(panel))


################################################################################
# BEHIND the gate — monkeypatched OPEN, the test's own laboratory. Pinned
# now so that a future, probe-earned flip enables a tested path.
################################################################################

@pytest.fixture
def opened(monkeypatch):
    monkeypatch.setattr(config_fields, "CONFIG_WRITES_VERIFIED", True)


def test_a_committed_write_is_ONE_ccStream_20_and_its_pair(panel, opened):
    assert panel.engine.write_config_field(82, 1) is True
    streams = stream_openers(panel)
    assert len(streams) == 1, "a poke opens exactly one stream"
    assert streams[0].value == int(haken.Stream.MAT_POKE)
    assert streams[0].channel == haken.CH_CONFIG
    pairs = [m for m in panel.wire.sent if m.type == "polytouch"]
    assert [(m.note, m.value) for m in pairs] == [(82, 1)]
    assert writes(panel)[-1].state == "sent"


def test_an_id_outside_the_24_is_refused_even_open(panel, opened):
    assert panel.engine.write_config_field(40, 1) is False
    assert panel.wire.sent == []
    assert "24 editable" in writes(panel)[-1].note


def test_a_value_off_the_wire_is_refused_even_open(panel, opened):
    assert panel.engine.write_config_field(82, 128) is False
    assert panel.wire.sent == []
    assert "sData" in writes(panel)[-1].note


def test_a_write_is_refused_while_a_preset_is_loading(panel, opened):
    """NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY — the same gate
    every outbound path asks, at the same place."""
    panel.engine._driver.recall_gate.close()
    assert panel.engine.write_config_field(82, 1) is False
    assert panel.wire.sent == []
    assert "preset" in writes(panel)[-1].note


def test_the_write_folds_into_the_patch_and_is_worded_SENT(panel, opened):
    """AN UNCONFIRMED EDIT MUST BE DRAWN — the poke folds into the held
    block and the patch republishes through the same `matrix_facets`
    builder a fresh dump uses, so the band and the editor redraw without a
    re-read the instrument never volunteers. And the note says SENT, never
    done or confirmed, because nobody has either of those facts."""
    assert panel.engine.snapshot().patch["matrixConfig"]["82"] == 0
    panel.engine.write_config_field(82, 1)

    patch = panel.engine.snapshot().patch
    assert patch["matrixConfig"]["82"] == 1
    said = writes(panel)[-1]
    assert said.state == "sent"
    assert "sent" in said.note
    assert "done" not in said.note and "confirmed" not in said.note
    assert "recall" in said.note, "the expected undo must be named"


################################################################################
# The model — `Matrix.configFields`, validation, and the request signal
################################################################################

def seed_config(surface) -> None:
    surface.models.matrix.set_config(
        {str(k): v for k, v in DEMO_MATRIX.items()})


def test_configFields_reads_the_seeded_block(surface):
    seed_config(surface)
    fields = {f["pokeId"]: f for f in surface.models.matrix.configFields}
    assert len(fields) == 21                  # three OSCn Opt rows omitted
    assert fields[75]["reading"] == "Filter: Low Pass"
    assert fields[81]["reading"] == "Exponential (dsp intensive)"
    assert fields[83]["reading"] == "yes"


def test_configWritesVerified_reports_the_gate(surface, monkeypatch):
    """Monkeypatched shut, same as the engine-level gate tests above — the
    property mirrors whatever the constant holds, not a fixed False; today
    it is True, on the strength of the 2026-08-09 real-hardware run."""
    monkeypatch.setattr(config_fields, "CONFIG_WRITES_VERIFIED", False)
    assert surface.models.matrix.configWritesVerified is False


def test_writeConfigField_validates_and_emits_the_request(surface):
    seed_config(surface)
    asked = []
    surface.models.matrix.configWriteRequested.connect(
        lambda poke_id, value: asked.append((poke_id, value)))

    surface.models.matrix.writeConfigField(75, 6)          # HP, a named value
    assert asked == [(75, 6)]

    surface.models.matrix.writeConfigField(75, 99)         # no such choice
    assert asked == [(75, 6)]

    surface.models.matrix.writeConfigField(77, 1)          # an omitted row
    assert asked == [(75, 6)]

    surface.models.matrix.writeConfigField(105, 500)       # a count, clamped
    assert asked == [(75, 6), (105, 127)]


def test_stepConfigField_steps_counts_only_and_clamps(surface):
    seed_config(surface)
    asked = []
    surface.models.matrix.configWriteRequested.connect(
        lambda poke_id, value: asked.append((poke_id, value)))

    surface.models.matrix.stepConfigField(105, 10)
    assert asked == [(105, 10)]
    surface.models.matrix.stepConfigField(105, -10)        # already at 0
    assert asked == [(105, 10)]
    surface.models.matrix.stepConfigField(75, 1)           # a choice: refused
    assert asked == [(105, 10)]


def test_an_unknown_value_cannot_be_stepped_from(surface):
    surface.models.matrix.set_config(
        {str(k): v for k, v in DEMO_MATRIX.items() if k != 105})
    asked = []
    surface.models.matrix.configWriteRequested.connect(
        lambda poke_id, value: asked.append((poke_id, value)))
    surface.models.matrix.stepConfigField(105, 1)
    assert asked == []


def test_the_wiring_routes_a_commit_into_the_gated_engine_path(surface, monkeypatch):
    """End to end through the REAL wiring: a model commit reaches
    `Engine.write_config_field`, whose gate refuses it — and the refusal
    comes back as the model's own note. No wire traffic anywhere.
    Monkeypatched shut: this pins the GATE'S OWN refusal wording, which a
    fixture with no real instrument attached would otherwise shadow with
    ITS own earlier "the instrument is not there" refusal now that the
    real constant is True."""
    monkeypatch.setattr(config_fields, "CONFIG_WRITES_VERIFIED", False)
    seed_config(surface)
    surface.models.matrix.writeConfigField(82, 1)
    run_for(0.05)
    assert surface.models.matrix.configWriteState == "refused"
    assert "not verified" in surface.models.matrix.configWriteNote


################################################################################
# The UI — a group block opens the takeover, field rows open editors, the
# gate's notice is on screen, and nothing added is under the finger minimum
################################################################################

def _walk(item):
    if hasattr(item, "contentItem"):        # a QQuickWindow: start at its root
        item = item.contentItem()
    yield item
    for child in item.childItems():
        yield from _walk(child)


def _named_all(root, name: str) -> list:
    return [item for item in _walk(root) if item.objectName() == name]


def _texts(item) -> list[str]:
    return [text for current in _walk(item)
            if isinstance(text := current.property("text"), str)
            and text and current.isVisible()]


def tap(surface, item) -> None:
    at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                     QPoint(int(at.x()), int(at.y())))
    run_for(0.05)


def real_dump():
    import json as jsonlib
    from pathlib import Path

    import mido

    from osmose.wire.dump import decode
    capture = (Path(__file__).parent / "fixtures"
               / "config-dump-alpha.json")
    return decode([mido.Message.from_bytes(b)
                   for b in jsonlib.loads(capture.read_text())])


def open_config(surface) -> None:
    """The MATRIX window's CONFIG occupant, fed the REAL committed capture
    the same paired way `wiring._on_patch` feeds it: the packed columns
    through `set_patch`, the raw block through `set_config` — one dump,
    both models. The real capture matters here: the plain fixture seeds no
    dump at all, and the ~72-id capture is what puts NON-editable groups
    on screen beside the two editable ones."""
    from osmose.core.state import patch_from_dump
    patch = patch_from_dump(real_dump())
    surface.models.current.set_patch(patch)
    surface.models.matrix.set_config(patch["matrixConfig"])
    surface.models.view.page = "points"
    surface.models.matrix.setInfoMode("config")
    run_for(0.1)


def band_of(surface):
    return probe.named(surface.matrix_window, "matrixConfigBand")


def visible_groups(surface) -> list:
    return [g for g in _named_all(surface.matrix_window, "matrixConfigGroup")
            if g.isVisible()]


def field_row(surface, poke_id: int):
    for row in _named_all(surface.matrix_window, "configFieldRow"):
        if row.isVisible() and row.property("entry") is not None \
                and row.property("entry")["pokeId"] == poke_id:
            return row
    raise AssertionError(f"no visible config field row for id {poke_id}")


def scroll_list_to_end(surface) -> None:
    """A ROW BELOW THE FOLD MUST BE FLICKED TO — the sweep-over-a-Flickable
    rule: a tap aimed at a row outside the viewport lands on whatever is
    clipped over it, and files the row as inert."""
    flick = probe.named(surface.matrix_window, "configFieldList")
    flick.setProperty("contentY",
                      max(0, flick.property("contentHeight") - flick.height()))
    run_for(0.05)


def test_the_two_editable_groups_lead_and_the_rest_do_not(surface):
    """`matrix_view.EDITABLE_GROUPS`' blocks — splits included — carry the
    tap affordance; every other group is inert. Marked in Python, so this
    is also the drift test between the band's marking and the editor's own
    coverage."""
    open_config(surface)
    groups = visible_groups(surface)
    editable = [g for g in groups if g.property("groupEditable")]
    inert = [g for g in groups if not g.property("groupEditable")]
    assert len(editable) >= 2, "both editable groups must be on screen"
    assert len(inert) >= 5, "the real capture fills many read-only groups"
    tap(surface, inert[0])
    assert band_of(surface).property("editing") is False


def test_a_group_tap_opens_the_takeover_list_with_the_gate_notice(surface_gate_shut):
    """Built with the gate shut from construction (`surface_gate_shut` —
    `configWritesVerified` is `constant=True`, so a plain in-body
    monkeypatch is too late to move the notice's own bindings) — the
    notice's OWN wording is what this pins, not today's ambient value
    (True, since the 2026-08-09 real-hardware run)."""
    surface = surface_gate_shut
    open_config(surface)
    target = next(g for g in visible_groups(surface)
                  if g.property("groupEditable"))
    tap(surface, target)

    band = band_of(surface)
    assert band.property("editing") is True
    assert probe.named(surface.matrix_window,
                       "configEditorPanel").isVisible()

    # THE NOTICE — the gate, on screen, in so many words.
    notice = probe.named(surface.matrix_window, "configEditorNotice")
    assert notice.isVisible()
    assert "not verified" in notice.property("text")
    assert "probe_config_params" in notice.property("text")

    rows = [r for r in _named_all(surface.matrix_window, "configFieldRow")
            if r.isVisible()]
    assert len(rows) == 21, (
        "fixture alpha: 24 ids minus the three OSCn Opt rows — "
        "`test_config_fields.py`'s own count, rendered")
    # ...and the columns are gone WHOLE, not covered: the takeover is the
    # band while it is up.
    assert not any(g.isVisible() for g in
                   _named_all(surface.matrix_window, "matrixConfigGroup"))


def test_a_field_row_opens_its_editor_and_a_chip_commits_and_returns(surface):
    open_config(surface)
    tap(surface, next(g for g in visible_groups(surface)
                      if g.property("groupEditable")))
    asked: list = []
    surface.models.matrix.configWriteRequested.connect(
        lambda *args: asked.append(tuple(args)))

    tap(surface, field_row(surface, 75))
    band = band_of(surface)
    assert band.property("editingId") == 75
    head_said = " ".join(_texts(
        probe.named(surface.matrix_window, "configEditorHead")))
    assert "OSC 4 TYPE" in head_said
    assert "Filter: Low Pass" in head_said, (
        "the head must carry the current reading")

    chips = [c for c in _named_all(surface.matrix_window,
                                   "formulaChoiceChip") if c.isVisible()]
    assert len(chips) == 20, "the 20 oscillator/filter types"
    tap(surface, next(c for c in chips
                      if _texts(c) == ["Filter: High Pass"]))

    assert asked == [(75, 6)], "tapping HP must commit id 75 <- 6"
    assert band.property("editingId") == -1, (
        "a committed value RETURNS to the list — the grid picker's own "
        "commit-closes rule, one level shallower")
    assert band.property("editing") is True


def test_BACK_steps_one_level_per_tap_with_nothing_committed(surface):
    open_config(surface)
    tap(surface, next(g for g in visible_groups(surface)
                      if g.property("groupEditable")))
    asked: list = []
    surface.models.matrix.configWriteRequested.connect(
        lambda *args: asked.append(tuple(args)))
    tap(surface, field_row(surface, 75))
    band = band_of(surface)
    assert band.property("editingId") == 75

    back = probe.named(surface.matrix_window, "configEditorBack")
    tap(surface, back)
    assert band.property("editingId") == -1
    assert band.property("editing") is True, "one level back: the list"

    tap(surface, back)
    assert band.property("editing") is False, "one more: the band"
    assert asked == []


def test_a_count_field_steps_and_the_editor_stays_open(surface):
    open_config(surface)
    tap(surface, next(g for g in visible_groups(surface)
                      if g.property("groupEditable")))
    asked: list = []
    surface.models.matrix.configWriteRequested.connect(
        lambda *args: asked.append(tuple(args)))

    scroll_list_to_end(surface)                # id 105 sits below the fold
    tap(surface, field_row(surface, 105))
    chips = [c for c in _named_all(surface.matrix_window,
                                   "formulaStepChip") if c.isVisible()]
    assert len(chips) == 4
    tap(surface, next(c for c in chips if c.property("modelData") == 1))

    assert asked == [(105, 1)]
    assert band_of(surface).property("editingId") == 105, (
        "a step keeps the editor open, exactly as FormulaSteps does on "
        "the FORMULAS takeover")


def test_leaving_CONFIG_closes_the_takeover_never_to_resume(surface):
    """The mode band swaps occupants; coming back must land on the BAND —
    the matrix window's own 2026-08-09 stepped-back-close lesson, applied
    at this level so a half-open editor cannot be resumed into."""
    open_config(surface)
    tap(surface, next(g for g in visible_groups(surface)
                      if g.property("groupEditable")))
    tap(surface, field_row(surface, 75))
    surface.models.matrix.setInfoMode("grid")
    run_for(0.05)
    surface.models.matrix.setInfoMode("config")
    run_for(0.05)
    band = band_of(surface)
    assert band.property("editing") is False
    assert band.property("editingId") == -1


def _under(band, item) -> bool:
    at = item.mapToScene(QPointF(0, 0))
    origin = band.mapToScene(QPointF(0, 0))
    return (origin.x() - 1 <= at.x() and origin.y() - 1 <= at.y()
            and at.x() + item.width() <= origin.x() + band.width() + 1
            and at.y() + item.height() <= origin.y() + band.height() + 1)


def test_NOTHING_the_editor_adds_is_under_the_finger_minimum(surface):
    """The touch-sensitivity pass's own 28px floor, asserted on every state
    this feature adds — which is WHY the entry point is the group BLOCK:
    the band's 20px rows can never be tap targets themselves, and the
    blocks, the field rows, the chips and BACK all clear the floor."""
    open_config(surface)
    band = band_of(surface)

    def sweep(what, floor):
        inside = [item for item, _h in tap_targets(surface.matrix_window)
                  if _under(band, item)]
        assert len(inside) >= floor, (
            f"only {len(inside)} targets on {what}, expected at least "
            f"{floor} — the sweep is measuring something that did not "
            f"render")
        small = [(item.objectName(), item.width(), item.height())
                 for item in inside
                 if min(item.width(), item.height()) < 28]
        assert not small, (
            f"{len(small)} target(s) on {what} are under the 28px finger "
            f"minimum: {small}")

    sweep("the CONFIG band", floor=2)          # the two editable groups

    tap(surface, next(g for g in visible_groups(surface)
                      if g.property("groupEditable")))
    # `_under` keeps only what sits WHOLLY inside the band, which is the
    # honest scope: the rows below the Flickable's fold are positioned
    # outside it. Twelve rows fit the viewport plus BACK.
    sweep("the field list", floor=12)

    tap(surface, field_row(surface, 75))
    sweep("a choice editor", floor=20)         # 20 chips + BACK

    tap(surface, probe.named(surface.matrix_window, "configEditorBack"))
    scroll_list_to_end(surface)                # id 105 sits below the fold
    tap(surface, field_row(surface, 105))
    sweep("a count editor", floor=4)           # 4 step chips + BACK




def test_the_patch_states_the_TRANSPOSITION_only_when_the_block_carries_it():
    """`idMiddleC` less `nnMiddleC`: 'distortion guitar' stores 48, an octave
    down. A block without the id says nothing, and 0 would be a claim."""
    from osmose.core.state import matrix_facets
    from osmose.wire import haken_header
    middle_c = haken_header.value("idMiddleC")
    assert matrix_facets({middle_c: 48})["transpose"] == -12
    assert matrix_facets({middle_c: 84})["transpose"] == 24
    assert "transpose" not in matrix_facets({})
