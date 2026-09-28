################################################################################
# test_design.py — the generated colour tables are still generated.
#
# `scripts/gen_hues.py` OWNS every colour table in Theme.qml. Colour on
# this surface is one OKLCH sample at a fixed lightness and chroma, because
# OKLCH's L channel is perceptually linear — a dozen hues at L=0.63 genuinely
# look equally bright. Hand-editing a hex value breaks that silently: nothing
# errors, one colour just quietly shouts louder than its neighbours.
#
# `gen_hues.py` has always said "`--check` is the proof, and tests/test_design.py
# runs it" — and this file did not exist, because it went with v1's suite at
# B7. So the tables were unpoliced for exactly as long as nobody looked, and
# the way that surfaced was adding four codes to `osmose/core/tags.py`: the
# generator knew about them, `Theme.qml` did not, and the only thing that would
# have said so was a script somebody had to remember to run.
################################################################################

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _gen_hues():
    """Import the generator by path — `scripts/` is not a package."""
    path = ROOT / "scripts" / "gen_hues.py"
    spec = importlib.util.spec_from_file_location("gen_hues", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("gen_hues", module)
    spec.loader.exec_module(module)
    return module


def test_Theme_qml_still_matches_its_generator(capsys):
    """`gen_hues.py --check`, as a test rather than as a habit.

    It covers the control-state tables, the nine-hue palette, the page hues,
    the status colours and `tagHue` — which is one entry per tag code, so
    adding a code to `osmose/core/tags.py` and forgetting Theme.qml fails here
    rather than rendering that tag in the unknown-tag fallback.
    """
    faults = _gen_hues().check()
    assert faults == 0, capsys.readouterr().err


def test_every_macro_family_and_control_category_has_a_hue():
    """Four source files claim this file holds two sides together; here is one.

    `macro_meaning.FAMILIES` is every category a macro NAME can map to and
    `loader.VALID_CATEGORIES` is every category a control can declare. Each
    must have an entry in the generated hue table, or a recognised macro or a
    perfectly ordinary knob renders in the fallback colour — which looks
    deliberate and says nothing.
    """
    from osmose.core.macro_meaning import FAMILIES
    from osmose.params.loader import VALID_CATEGORIES

    hues = set(_gen_hues().hues())
    assert FAMILIES <= hues
    assert VALID_CATEGORIES <= hues
    assert hues == FAMILIES | VALID_CATEGORIES, (
        "a hue nothing can wear, or the two sets have drifted apart")


def test_the_patch_detail_metrics_still_match_the_QML():
    """`matrix_view`'s row heights MIRROR the QML and cannot be read from it.

    The packing is only as good as its idea of how tall a row is: get it wrong
    and the last line of every column is clipped away with nothing to say it
    happened. A source-text check, because these are literals in QML and there
    is no engine involved in the packing.

    `InfoView.qml`, NOT `PatchDetail.qml` — CONFIG's content (and PRESET's)
    moved there 2026-08-06 when `PatchDetail` retired; the literal itself
    (`sectionGap`) travelled with it unchanged.
    """
    from osmose.core import matrix_view

    qml = ROOT / "osmose" / "qt" / "qml" / "Osmose"
    assert f"implicitHeight: {matrix_view.ROW_HEIGHT}" in \
        (qml / "DetailRow.qml").read_text()
    assert f"height: {matrix_view.CAPTION_HEIGHT}" in \
        (qml / "DetailCaption.qml").read_text()
    assert f"readonly property int sectionGap: {matrix_view.BLOCK_GAP}" in \
        (qml / "InfoView.qml").read_text()


def test_every_tag_code_has_a_colour():
    """The generator's own assertion, reached from the suite.

    `tag_hues()` asserts `covered == defined` — every code the project defines
    gets exactly one sample and no code gets two. It is the check that catches
    a new group added to `GROUPS` and not to the generator's band list, which
    would otherwise render as the fallback grey and read as deliberate.

    STRICTLY WEAKER THAN THE TEST ABOVE, and kept anyway for one reason.
    MEASURED 2026-08-03: adding a tag code the generator knows and `Theme.qml`
    does not fails BOTH tests with the identical message, because `check()`
    reaches `tag_hues()` and that assertion is the first thing it hits; a
    hand-edited hex in `Theme.qml` fails only the one above. So there is no
    mutation this test catches alone. What it does is fail with the two SETS in
    the message rather than with the generator's own text, which is the
    difference between "tag wheel out of step" and knowing which code — and
    that is worth one assertion, not a rewrite.
    """
    from osmose.core import tags

    assert set(_gen_hues().tag_hues()) == set(tags.NAMES)


def test_the_voice_hue_table_holds_one_colour_per_keybed_octave_band():
    """`Theme.voiceColour` indexes `voiceHue` with the model's `octave` role,
    and the two counts have separate homes by necessity — the table is
    generated, the band arithmetic lives on `Voices` beside the axis it is
    derived from. A table one entry short would silently give the top band
    the clamp's colour; one entry long would carry a hue nothing can wear.
    """
    from osmose.qt.models.voices import Voices

    assert len(_gen_hues().voice_table()) == Voices.OCTAVES


def test_Modal_qmls_own_defaults_are_still_what_scanModal_lays_out_against():
    """`Modal.qml`'s defaults, pinned on their own — `scanModal` is the only
    remaining caller that uses them unmodified, since `PatchDetail`'s own
    override (`inset`/`sideInset` down to 4, "remove the extra padding on
    that modal") retired 2026-08-06 along with the `Modal` it was on
    (`InfoView` is full-screen, not a `Modal` — see the next test). Kept
    narrow, on purpose: nothing downstream derives arithmetic FROM these two
    numbers any more, so there is nothing left to cross-check them against.
    """
    modal = (ROOT / "osmose" / "qt" / "qml" / "Osmose" / "Modal.qml").read_text()
    assert "property int inset: 8" in modal, (
        "Modal.qml's default vertical inset is no longer 8 — scanModal lays "
        "out against it.")
    assert "property int sideInset: 12" in modal, (
        "Modal.qml's default side inset is no longer 12; see above.")


# `test_InfoViews_content_area_is_still_the_one_matrix_view_budgets_against`
# LIVED HERE UNTIL 2026-08-06, when CONFIG left `InfoView` for `MatrixEditor.
# qml`'s own corner toggle (alongside FORMULAS — see `viewstate.INFO_VIEWS`
# and `Matrix.infoMode`). It asserted a chain of SOURCE-TEXT arithmetic
# (window minus margins minus hero minus band padding) against `InfoView.
# qml`, a screen `matrix_view.COLUMN_HEIGHT` no longer budgets against at
# all — a green run there would have proved nothing about the screen CONFIG
# actually draws on now. `git log --diff-filter=M -- tests/test_design.py`
# around 2026-08-06 has the arithmetic this replaced, in full, for history.
#
# ITS REPLACEMENT IS THE STRONGER CHECK ITS OWN DOCSTRING ALREADY NAMED:
# `tests/test_matrix_editor.py::test_the_CONFIG_band_gets_the_room_matrix_
# view_budgets_against` asks the LIVE rendered tree rather than recomputing
# arithmetic a step removed from it, the same shape `test_the_grid_RENDERS_
# the_rows_the_budget_pays_for` already used for the grid's own budget.
