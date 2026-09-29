################################################################################
# test_help_topics.py — context-sensitive help access: the aimed help view.
#
# docs/superpowers/specs/archive/2026-08-09-context-help-access-design.md — the
# access mockups' own recommendation, A1 + T1: a "?" chip beside its noun
# (36px in the point band, 32px in the formula editor's chrome lane, never
# under the 28px finger floor) opening the EXISTING help occupant aimed at a
# topic — scrolled to it, highlighting it — never a popover, never a second
# help system. The load-bearing contract is the TOPIC KEY: the help wiki's
# own anchor ids (`#row-direct1`, `#macro-46-88`, `#formula-field-w_shape`),
# derived in exactly one place per family so a chip and the table cannot
# drift apart in silence — and where they COULD drift, this file is the
# loud failure.
#
# The one genuine mechanism change is the RETURN PATH: `_pick_behind_help`
# ("help remembers it was entered from the picker") generalised to
# `_help_origin` ("help remembers WHATEVER it was entered from"), so CLOSE
# puts back the picker mid-choice, the FORMULAS editor mid-edit, or nothing
# at all — and the matrix window's × steps back through an aimed help
# exactly as it steps back through a plain one.
################################################################################

import re
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from osmose.core import patch_points
from osmose.qt import probe
from osmose.wire import haken

from .surface import Surface, descend, run_for
from .test_config_editor import field_row, open_config, visible_groups
from .test_formula_editor import DEMO_RAW_CONFIG, DEMO_RAW_MACROS

QML_DIR = Path(__file__).resolve().parents[1] / "osmose" / "qt" / "qml"


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def open_the_grid(surface):
    surface.models.view.page = "points"
    run_for(0.08)


def tap(surface, item) -> None:
    at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                     QPoint(int(at.x()), int(at.y())))
    run_for(0.05)


def open_the_formula_editor(surface, key: str) -> None:
    """FORMULAS mode, a block held, one field's editor taken over — the
    state both formula-editor "?" contexts start from."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.setInfoMode("formulas")
    matrix.browseFormula(5)
    matrix.set_formula("read", 5, DEMO_RAW_MACROS, 79, "", DEMO_RAW_CONFIG)
    run_for(0.05)
    view = probe.named(surface.matrix_window, "matrixFormulasBand")
    view.setProperty("editingKey", key)
    run_for(0.05)


def hits_on_screen(surface) -> list:
    help_view = probe.named(surface.matrix_window, "matrixHelp")
    return [item for item in descend(help_view, lambda i: True)
            if item.objectName() == "matrixHelpHit" and item.isVisible()]


################################################################################
# The topic contract — loud where it could drift
################################################################################

def test_every_topic_the_surface_can_emit_has_an_entry():
    """THE DRIFT TEST. The chips derive their topics three ways — the model
    (`cell_help_topic`), a QML ternary (`#formula-field-` + editingKey) and
    QML literals (`#macro-internal`, `#macro-46-88`) — and nothing at
    runtime makes a wrong derivation fail a frame. This does: every id any
    chip can emit must resolve to a help entry, with the window aimed the
    way `beginHelp` itself aims it."""
    # Every row, and every column — the pair chip's whole range. A column
    # topic is checked against the window `beginHelp` would move to.
    for row in range(patch_points.ROWS):
        anchor = patch_points.help_anchor("row", haken.row_name(row))
        assert anchor in patch_points.help_topics({}, 0), anchor
    from osmose.core.ribbon import COLUMNS
    for col in range(COLUMNS):
        anchor = patch_points.help_anchor("col", haken.col_name(col))
        start = patch_points.window_showing(col, 0)
        assert anchor in patch_points.help_topics({}, start), anchor
    # Every formula field key, verbatim — the editor chip's ternary.
    topics = patch_points.help_topics({}, 0)
    for entry in patch_points.formula_fields(
            DEMO_RAW_MACROS, DEMO_RAW_CONFIG):
        assert f"#formula-field-{entry['key']}" in topics, entry["key"]
    # The macro tier ids the formula editor emits.
    assert "#macro-internal" in topics
    assert "#macro-46-88" in topics


def test_every_topic_LITERAL_in_the_qml_is_a_known_one():
    """The QML's own string literals, greppable — `beginHelp("#…")` and any
    `topic:` binding carrying a bare anchor. A literal nothing answers to
    would otherwise fail only as a warning in a live log."""
    # The topic FAMILIES are part of the pattern, deliberately: a bare
    # `"#..."` match also catches every hex colour literal in the tree,
    # and a prefix like `"#formula-field-"` (the editor chip's ternary
    # stem, completed at runtime) is not itself a topic.
    anchor = re.compile(
        r'"(#(?:row|col|value|page|macro|formula-field)-[a-z0-9_]+'
        r'(?:-[a-z0-9_]+)*)"')
    literals = set()
    for qml in QML_DIR.rglob("*.qml"):
        text = qml.read_text()
        literals.update(re.findall(r'beginHelp\("([^"]+)"\)', text))
        literals.update(anchor.findall(text))
    assert literals, "the QML emits no topic literals at all — the chips " \
                     "have lost their aims"
    known = patch_points.help_topics({}, 0)
    unknown = sorted(t for t in literals if t not in known)
    assert not unknown, f"QML names topics nothing answers to: {unknown}"


def test_an_unknown_topic_is_refused_loudly_not_silently(surface, caplog):
    """A miss is a drifted derivation, and the model SAYS SO — a warning
    naming the id — then still opens page-scope rather than dying."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    with caplog.at_level("WARNING"):
        matrix.beginHelp("#no-such-topic")
    assert "#no-such-topic" in caplog.text
    assert matrix.helping, "a bad topic must still open the help, page-scope"
    assert matrix.helpTopics == []
    matrix.cancelHelp()
    surface.assert_quiet()


################################################################################
# The aimed open — scroll and highlight
################################################################################

def test_a_topic_scrolls_the_help_to_its_entry_and_highlights_it(surface):
    """T1's whole visible behaviour: the SAME view `beginHelp()` always
    opened, scrolled so the aimed row is on screen, wearing a highlight.
    The formula-field section is the deepest content in the right lane, so
    aiming there from a fresh open MUST move `contentY`."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    help_view = probe.named(surface.matrix_window, "matrixHelp")

    matrix.beginHelp("#formula-field-blend")
    run_for(0.1)
    assert matrix.helping
    assert help_view.property("contentY") > 0, (
        "aiming at the deepest section left the view at the top — the "
        "scroll-to is not running")
    marks = hits_on_screen(surface)
    assert len(marks) == 1, (
        f"expected exactly one highlighted row, found {len(marks)}")
    matrix.cancelHelp()
    surface.assert_quiet()


def test_the_cells_pair_highlights_BOTH_its_rows(surface):
    """The point band's chip asks about a PAIR — the row in the sources
    lane, the column in the destinations lane — because the topic is the
    cell's own two axes."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(13, 28)
    run_for(0.05)

    matrix.beginHelp(matrix.selectedHelpTopic)
    run_for(0.1)
    entries = matrix.helpEntries
    hit = [(e["kind"], e["name"]) for e in entries if e["hit"]]
    assert sorted(k for k, _ in hit) == ["col", "row"], (
        f"the pair must mark one row and one column, got {hit}")
    assert len(hits_on_screen(surface)) == 2
    matrix.cancelHelp()
    surface.assert_quiet()


def test_a_column_topic_off_window_moves_the_window_to_show_it(surface):
    """The help follows the window, so aiming at a column IS aiming the
    window — a `#col-…` outside the twelve in view moves them."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.showColumn(6)
    run_for(0.05)
    start = matrix.grid["start"]
    target_col = start + patch_points.WINDOW + 5
    anchor = patch_points.help_anchor("col", haken.col_name(target_col))

    matrix.beginHelp(anchor)
    run_for(0.05)
    new_start = matrix.grid["start"]
    assert new_start <= target_col < new_start + patch_points.WINDOW, (
        f"column {target_col} is still outside the window at {new_start}")
    assert anchor in matrix.helpTopics
    matrix.cancelHelp()
    surface.assert_quiet()


def test_opening_help_with_no_topic_behaves_exactly_as_before(surface):
    """THE REGRESSION HALF. Every HELP button this surface always had calls
    `beginHelp()` bare — page scope: no hits, no scroll-to, and the view
    keeps whatever position the last reader left, exactly as it always
    has."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    help_view = probe.named(surface.matrix_window, "matrixHelp")

    matrix.beginHelp()
    run_for(0.1)
    assert matrix.helpTopics == []
    assert not hits_on_screen(surface)
    assert help_view.property("contentY") == 0
    matrix.cancelHelp()

    # ...and a LATER page-scope open inherits nothing from an aimed one —
    # not its topics, and not a scroll-to: the position stays wherever the
    # aimed session left it, which is the view's own long-standing
    # keep-your-place behaviour.
    matrix.beginHelp("#formula-field-blend")
    run_for(0.1)
    aimed_y = help_view.property("contentY")
    assert aimed_y > 0
    matrix.cancelHelp()
    matrix.beginHelp()
    run_for(0.1)
    assert matrix.helpTopics == []
    assert not hits_on_screen(surface)
    assert help_view.property("contentY") == aimed_y, (
        "a page-scope open moved the scroll — the aim must touch nothing "
        "when there is nothing to aim at")
    matrix.cancelHelp()
    surface.assert_quiet()


def test_the_help_documents_the_MACROS_and_the_FORMULA_FIELDS(surface):
    """The two content groups the access design folded in — the macro
    tiers (the 46/88 CC 117 story included) on the left lane, the editable
    stream-19 ids in the header's own words on the right."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.beginHelp()
    run_for(0.05)
    help_view = probe.named(surface.matrix_window, "matrixHelp")
    texts = [str(item.property("text") or "")
             for item in descend(help_view, lambda i: True)]
    assert any("THE MACROS" in t for t in texts), (
        "the macro tiers are not documented")
    assert any("CC 117" in t for t in texts), (
        "the 46/88 collision story is not in the help")
    assert any("THE FORMULA FIELDS" in t for t in texts), (
        "the formula fields are not documented")
    from osmose.wire import haken_header
    precedence = haken_header.note("idSgW")
    assert precedence and any(precedence in t for t in texts), (
        "the header's own W-shape line, read from the derived copy, is not on screen")
    matrix.cancelHelp()
    surface.assert_quiet()


################################################################################
# The chips — three contexts, sized to the floor
################################################################################

def test_the_cell_chip_opens_help_aimed_at_the_selected_pair(surface):
    open_the_grid(surface)
    matrix = surface.models.matrix
    chip = probe.named(surface.matrix_window, "matrixCellHelpChip")
    assert not chip.isVisible(), "the chip must not draw with no selection"

    matrix.select(13, 28)
    run_for(0.05)
    assert chip.isVisible()
    assert chip.width() == 36 and chip.height() == 36, (
        "the band chip is 36x36 — level with FORMULA and MUTE, and never "
        "under the 28px finger floor")

    tap(surface, chip)
    assert matrix.helping, "the chip did not open the help"
    hit = [(e["kind"], e["name"]) for e in matrix.helpEntries if e["hit"]]
    assert sorted(k for k, _ in hit) == ["col", "row"], (
        f"the chip must aim at the cell's own pair, got {hit}")
    matrix.cancelHelp()
    surface.assert_quiet()


def test_the_field_editor_chip_aims_at_the_field_and_CLOSE_returns_mid_edit(
        surface):
    """Context 3 — a choice field's own "?" opens #formula-field-<key>, and
    the return path is the design's one mechanism change: CLOSE restores
    FORMULAS with the SAME field still open, mid-edit."""
    open_the_formula_editor(surface, "w_shape")
    matrix = surface.models.matrix
    view = probe.named(surface.matrix_window, "matrixFormulasBand")
    chip = probe.named(surface.matrix_window, "formulaFieldHelpChip")
    assert chip.isVisible()
    assert chip.width() == 32 and chip.height() == 32

    tap(surface, chip)
    assert matrix.helping
    assert matrix.infoMode == "grid", (
        "the help lives on the grid's own rectangle — FORMULAS must have "
        "given the band back")
    assert matrix.helpTopics == ["#formula-field-w_shape"]
    assert matrix.helpReturn == "formulas"

    matrix.cancelHelp()
    run_for(0.05)
    assert matrix.infoMode == "formulas", "CLOSE did not return to FORMULAS"
    assert view.property("editingKey") == "w_shape", (
        "the detour lost the field being edited")
    surface.assert_quiet()


def test_a_macro_fields_chip_asks_the_tier_question(surface):
    """Context 2 — a macro field's "?" aims at #macro-internal, the question
    the picker itself poses ("what is a knob vs an internal?")."""
    open_the_formula_editor(surface, "x_macro")
    chip = probe.named(surface.matrix_window, "formulaFieldHelpChip")
    assert chip.property("topic") == "#macro-internal"

    tap(surface, chip)
    matrix = surface.models.matrix
    assert matrix.helping
    assert matrix.helpTopics == ["#macro-internal"]
    matrix.cancelHelp()
    surface.assert_quiet()


def test_the_macro_pickers_WHY_line_opens_the_46_88_story(surface):
    """The seam already asks its own question, so the answer attaches to
    it: the caption naming the absence of 46/88 is a 28px tappable line
    opening #macro-46-88."""
    open_the_formula_editor(surface, "x_macro")
    matrix = surface.models.matrix
    why = probe.named(surface.matrix_window, "formulaMacroWhy")
    assert why.isVisible()
    assert why.height() == 28, "the WHY line must clear the finger floor"

    tap(surface, why)
    assert matrix.helping
    assert matrix.helpTopics == ["#macro-46-88"]
    hit = [e["name"] for e in matrix.helpEntries if e["hit"]]
    assert hit == ["46 · 88"]
    # ...and CLOSE returns to the picker, mid-choice.
    matrix.cancelHelp()
    run_for(0.05)
    view = probe.named(surface.matrix_window, "matrixFormulasBand")
    assert matrix.infoMode == "formulas"
    assert view.property("editingKey") == "x_macro"
    surface.assert_quiet()


################################################################################
# The return path, generalised — and the window's ×
################################################################################

@pytest.mark.parametrize("origin", ["grid", "picker", "formulas"])
def test_CLOSE_returns_to_whatever_help_was_entered_from(surface, origin):
    open_the_grid(surface)
    matrix = surface.models.matrix

    if origin == "picker":
        matrix.select(13, 13)
        run_for(0.05)
        matrix.beginPick()
    elif origin == "formulas":
        matrix.setInfoMode("formulas")
    run_for(0.05)

    matrix.beginHelp("#macro-none")
    run_for(0.05)
    assert matrix.helping
    expected_note = {"grid": "", "picker": "picker",
                     "formulas": "formulas"}[origin]
    assert matrix.helpReturn == expected_note

    matrix.cancelHelp()
    run_for(0.05)
    assert not matrix.helping
    assert matrix.picking == (origin == "picker")
    assert matrix.infoMode == ("formulas" if origin == "formulas" else "grid")
    surface.assert_quiet()


def test_the_return_note_names_where_CLOSE_goes(surface):
    """A detour that says where it ends is a detour a player will actually
    take — the band's note draws only when the answer is not 'the grid'."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    note = probe.named(surface.matrix_window, "matrixHelpReturnNote")

    matrix.beginHelp()
    run_for(0.05)
    assert not note.isVisible(), (
        "'returns to the page you are looking at' is noise — the note must "
        "stay down for a grid-entered help")
    matrix.cancelHelp()

    matrix.setInfoMode("formulas")
    run_for(0.05)
    matrix.beginHelp("#macro-46-88")
    run_for(0.05)
    assert note.isVisible()
    assert "FORMULA EDITOR" in str(note.property("text"))
    matrix.cancelHelp()
    surface.assert_quiet()


def test_an_explicit_navigation_forgets_the_help_origin(surface):
    """The nav band stays reachable while help is up, and a tap there is a
    statement of where to be — it must not fight the restore. Before the
    origin was cleared first, `setInfoMode("config")` mid-help restored the
    picker UNDER the config band: two occupants at once."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.select(13, 13)
    run_for(0.05)
    matrix.beginPick()
    matrix.beginHelp()
    run_for(0.05)

    matrix.setInfoMode("config")
    run_for(0.05)
    assert matrix.infoMode == "config"
    assert not matrix.helping
    assert not matrix.picking, (
        "an explicit navigation resurrected the picker help was entered "
        "from — the origin must be forgotten first")
    surface.assert_quiet()


def test_the_windows_x_steps_back_through_an_AIMED_help_too(surface):
    """`helping` was already one of the ×'s five one-step-back overlay
    states — verified here WITH a topic and a non-grid origin rather than
    assumed: the first tap cancels the help (which restores FORMULAS, the
    correct one-step-back answer), the window stays open."""
    open_the_grid(surface)
    matrix = surface.models.matrix
    matrix.setInfoMode("formulas")
    run_for(0.05)
    matrix.beginHelp("#macro-46-88")
    run_for(0.05)
    assert matrix.helping

    close = probe.named(surface.matrix_window, "matrixWindowClose")
    tap(surface, close)
    assert not matrix.helping, "the first tap did not cancel the help"
    assert surface.models.view.page == "points", (
        "the first tap closed the whole window instead of stepping back")
    assert matrix.infoMode == "formulas", (
        "stepping back through help must land where help came from")
    surface.assert_quiet()


################################################################################
# THE CONFIG EDITOR'S OWN CHIP — added 2026-08-10, the owner's own words:
# "add context help to the config editor." ONE chip, in the editor's shared
# header (`configEditorHelpChip`), covering BOTH of the editor's own states:
# the field LIST (aimed at `#page-config`, already in `PAGE_HELP` — the
# general "what is the CONFIG stream" topic) and a single field's own editor
# (aimed at `config_fields.CONFIG_FIELD_HELP`'s own `#config-field-<pokeId>`).
# The return path needed NO new code: `_help_origin` already generalises
# over `info_mode`, and `config` is one of its three values alongside `grid`
# and `formulas` — `setInfoMode("config")` on cancel is the SAME restore the
# formulas tests above already exercise, and `MatrixConfigBand.qml`'s own
# `editing`/`editingId` are QML-local properties that survive the detour for
# the identical reason `FormulasView.qml`'s `editingKey` already does: the
# component is hidden, never destroyed, while `infoMode` points elsewhere.
################################################################################

def test_the_config_list_chip_aims_at_the_page_topic(surface):
    """The chip lives inside the editor's own takeover (`editorPanel`,
    `visible: root.editing`) — it has no home on the plain 7-column CONFIG
    band, which names eleven groups at once and no one topic could speak
    for. Reached by tapping an editable group first, same as any field."""
    open_config(surface)
    tap(surface, next(g for g in visible_groups(surface)
                      if g.property("groupEditable")))
    run_for(0.05)

    matrix = surface.models.matrix
    chip = probe.named(surface.matrix_window, "configEditorHelpChip")
    assert chip.isVisible()
    assert chip.width() == 32 and chip.height() == 32

    assert chip.property("topic") == "#page-config", (
        "with no field open, the chip must ask the general CONFIG question")
    tap(surface, chip)
    assert matrix.helping
    assert matrix.infoMode == "grid", (
        "help lives on the grid's own rectangle — CONFIG must have given "
        "the band back")
    assert matrix.helpTopics == ["#page-config"]
    assert matrix.helpReturn == "config"

    matrix.cancelHelp()
    run_for(0.05)
    assert matrix.infoMode == "config", "CLOSE did not return to CONFIG"
    surface.assert_quiet()


def test_the_config_field_chip_aims_at_the_field(surface):
    """The field editor's own '?' opens #config-field-<pokeId>, and CLOSE
    returns to CONFIG — but NOT mid-edit, unlike the formula field editor's
    own chip: `MatrixConfigBand.qml`'s `onVisibleChanged` resets `editing`/
    `editingId` whenever the band is hidden (the design's own "never-resume"
    rule, "no half-open editor to resume into", predating this chip and
    unrelated to it) — and leaving CONFIG for the help view's own grid
    rectangle hides the band exactly as leaving the page or closing the
    window already did. The reset is correct and untouched; this test
    pins what a HELP detour does today rather than assuming it matches
    FORMULAS."""
    open_config(surface)
    band = probe.named(surface.matrix_window, "matrixConfigBand")
    tap(surface, next(g for g in visible_groups(surface)
                      if g.property("groupEditable")))
    tap(surface, field_row(surface, 75))    # Osc 4 Type
    run_for(0.05)

    matrix = surface.models.matrix
    chip = probe.named(surface.matrix_window, "configEditorHelpChip")
    assert chip.isVisible()
    assert chip.property("topic") == "#config-field-75"

    tap(surface, chip)
    assert matrix.helping
    assert matrix.helpTopics == ["#config-field-75"]
    assert matrix.helpReturn == "config"

    matrix.cancelHelp()
    run_for(0.05)
    assert matrix.infoMode == "config", "CLOSE did not return to CONFIG"
    assert band.property("editingId") == -1, (
        "the never-resume reset should have cleared the field on the way "
        "out — if this now holds 75, the reset rule changed and this "
        "test (and its docstring) need revisiting, not silencing")
    surface.assert_quiet()


def test_every_config_field_topic_resolves_to_a_real_help_entry(surface):
    """The drift guard: every id `config_fields.EDITOR_IDS` names must have
    a `#config-field-<id>` entry in `patch_points.help_entries` — the same
    loud-failure discipline the formula fields' own topics are held to."""
    from osmose.core import config_fields

    open_config(surface)
    matrix = surface.models.matrix
    for poke_id in config_fields.EDITOR_IDS:
        topic = f"#config-field-{poke_id}"
        matrix.beginHelp(topic)
        run_for(0.02)
        assert matrix.helpTopics == [topic], (
            f"{topic!r} did not resolve — config_fields.CONFIG_FIELD_HELP "
            f"and EDITOR_IDS have drifted apart")
        matrix.cancelHelp()
        run_for(0.02)
    surface.assert_quiet()
