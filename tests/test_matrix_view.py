################################################################################
# test_matrix_view.py — the EaganMatrix's own configuration, arranged to be read.
#
# Three things can go wrong here and none of them looks like a failure. The
# GROUPING can lose an id, which shows up on screen as a value filed under
# "unrecognised" as though the header had never named it. The READINGS can call
# a flag by its digit or a controller number by its magnitude. And the PACKING
# can overrun the column it was budgeted, which the QML clips silently — the
# last line of every column simply is not drawn, and nothing says so.
#
# The real capture is used wherever a shape matters, because 72 ids arranged
# into seven columns is a property of THAT data, not of data I imagined.
################################################################################

import json
import re
from itertools import pairwise
from pathlib import Path

import mido
import pytest

from osmose.core import matrix_view
from osmose.core.state import patch_from_dump
from osmose.wire import matrix_names
from osmose.wire.dump import Dump, decode

FIXTURE = Path(__file__).parent / "fixtures" / "config-dump-alpha.json"


@pytest.fixture(scope="module")
def real_dump() -> Dump:
    return decode([mido.Message.from_bytes(b)
                   for b in json.loads(FIXTURE.read_text())])


def height_of(column: list[dict]) -> int:
    """What one packed column will actually measure once QML draws it."""
    return sum((matrix_view.BLOCK_GAP if n else 0)
               + matrix_view.CAPTION_HEIGHT
               + len(block["rows"]) * matrix_view.ROW_HEIGHT
               for n, block in enumerate(column))


# ── The grouping ──────────────────────────────────────────────────────────────

def test_every_id_the_header_names_is_placed_in_a_group():
    """A missing id does not error — it falls through to UNRECOGNISED and is
    shown as though Haken had never named it, which is precisely the thing this
    view exists to stop."""
    placed = [number for _, ids in matrix_view.GROUPS for number in ids]
    assert sorted(placed) == sorted(matrix_names.MATRIX)


def test_no_id_is_in_two_groups_at_once():
    placed = [number for _, ids in matrix_view.GROUPS for number in ids]
    assert len(placed) == len(set(placed))


def test_groups_hold_only_ids_the_header_knows():
    """A typo'd id would render as the literal string "id 999"."""
    for caption, ids in matrix_view.GROUPS:
        for number in ids:
            assert number in matrix_names.MATRIX, f"{caption}: {number}"


def test_a_group_with_nothing_reported_does_not_render():
    """Every id the header names is grouped whether this Osmose sends it or
    not. A heading with nothing under it is not information.

    IT USED TO NAME "BANK PROPERTIES" AND THAT WAS A DEAD ASSERTION WAITING TO
    HAPPEN. That group held twenty-four `s_Kinet_Poke` ids which had leaked
    into the stream-20 table; when it was deleted on 2026-08-02 this test went
    on passing, because a caption that does not exist is trivially not in the
    list. Name a group that IS in `GROUPS`, so the assertion fails if the
    empty-group rule stops working rather than if the group stops existing."""
    view = matrix_view.columns_from({39: 4})
    captions = [block["caption"] for column in view["columns"] for block in column]
    assert any(caption == "BANKS" for caption, _ in matrix_view.GROUPS)
    assert "BANKS" not in captions
    assert "VOICING" in captions


def test_an_id_outside_the_header_is_shown_rather_than_dropped():
    view = matrix_view.columns_from({200: 7})
    blocks = [b for column in view["columns"] for b in column]
    stray = next(b for b in blocks if b["caption"] == matrix_view.UNRECOGNISED_CAPTION)
    assert stray["rows"] == [{"label": "id 200", "value": "7", "dim": False}]
    assert view["named"] == 0


def test_a_groups_hue_is_fixed_by_the_table_not_by_the_dump():
    """Otherwise the same group changes colour depending on what the device
    happened to report, and the colour means the capture rather than the group.
    """
    alone = matrix_view.columns_from({62: 2})["columns"]
    crowded = matrix_view.columns_from({1: 0, 39: 4, 52: 64, 62: 2})["columns"]

    def hue_of(columns, caption):
        return next(b["hue"] for c in columns for b in c if b["caption"] == caption)

    assert hue_of(alone, "GLOBAL FX") == hue_of(crowded, "GLOBAL FX")


def test_neighbouring_groups_do_not_share_a_hue():
    """Nine palette slots walked in steps of four, which is coprime with nine —
    so consecutive groups land 160 degrees apart and a column boundary reads as
    one."""
    hues = [matrix_view._hue(i) for i in range(len(matrix_view.GROUPS))]
    assert len(set(hues[:9])) == 9
    for one, other in pairwise(hues):
        assert one != other


# ── What the numbers mean ─────────────────────────────────────────────────────

def test_a_flag_reads_as_a_word():
    assert matrix_view.reading(15, 1) == "yes"      # idNoRecirc
    assert matrix_view.reading(15, 0) == "no"


def test_a_whole_numbered_family_of_flags_reads_alike():
    """idFilEx1 carries the header's "true to enable…" note and idFilEx2..5
    carry nothing at all, so a rule sniffed from the note would print one of
    the five as a word and four as digits."""
    assert {matrix_view.reading(n, 1) for n in (82, 83, 84, 85, 86)} == {"yes"}


def test_a_pedal_assignment_reads_as_the_controller_it_is():
    """64 is sustain and 12 is macro i. Both look like magnitudes bare."""
    assert matrix_view.reading(52, 64) == "cc 64"
    assert matrix_view.reading(53, 12) == "cc 12"


def test_channel_pressure_is_not_called_a_controller():
    """The header gives idPressure 127 as "use channel pressure", so "cc 127"
    would name a controller the device never sends."""
    assert matrix_view.reading(42, 127) == "channel"
    assert matrix_view.reading(42, 70) == "cc 70"


def test_a_note_number_says_so():
    assert matrix_view.reading(45, 60) == "nn 60"     # idSplitPoint


def test_an_enum_with_a_real_vocabulary_block_reads_as_a_name():
    """`matrix_names.MATRIX_VALUES` is GENERATED off the same header this
    file's other names come from — not a second hand-kept copy — so there is
    no drift for `reading` to protect against by refusing to decode it."""
    assert matrix_view.reading(62, 2) == "R_swepEcho"     # idReciType
    assert matrix_view.reading(6, 1) == "LRR"             # idPrio


def test_a_family_with_an_ENGLISHIFIED_table_reads_the_english_not_the_raw_code():
    """`_ENGLISH_BY_ID` (2026-08-10 — "OSCj? What is OSC illator j vs i")
    answers BEFORE the generated table's own raw code for the families it
    covers — Typ, SgTyp, both Row types — so the read-only CONFIG band and
    the CONFIG editor (`config_fields.py`, which reads through this same
    function) show one word, never two."""
    assert matrix_view.reading(72, 5) == "Filter: Low Pass"   # idOscFilTyp1
    assert matrix_view.reading(72, 2) == "Oscillator (jenny)"  # OSCj
    assert matrix_view.reading(100, 0) == "Continuous Cycle"  # idSgTyp1
    assert matrix_view.reading(106, 1) == "Tap 1 and Tap 2"   # idRowTyp1
    assert matrix_view.reading(107, 3) == "Audio L and R"     # idRowTyp2


def test_an_id_the_generator_refuses_to_guess_at_is_left_as_the_digit():
    """`idBankA` is one of `MAT_VOCAB_SUPPRESS`'s three families: one block
    serves bankA/B/C and then overrides itself for C alone, which no flat
    table can express without lying about at least one of them — so it has
    no `MATRIX_VALUES` entry at all, and the honest fallback is the number
    the device actually sent."""
    assert matrix_view.reading(91, 5) == "5"              # idBankA


# ── The formula stream ────────────────────────────────────────────────────────

def test_the_formula_stream_has_no_block_here_at_all():
    """"The config page should have everything that is reachable via
    grid/formulas removed" — the owner's own words, 2026-08-09. CONFIG used
    to carry an unattributed FORMULA block reading whatever `Dump.formula`'s
    cursor last touched; the grid's own point band and the standalone
    FORMULAS editor both already show a formula's own settings, properly
    attributed and properly decoded, which this block never was.
    `columns_from` no longer even TAKES a formula argument — there is no
    way to ask it for one by accident."""
    import inspect

    assert "formula" not in inspect.signature(matrix_view.columns_from).parameters
    assert not hasattr(matrix_view, "FORMULA_CAPTION")
    blocks = [b for c in matrix_view.columns_from({39: 4})["columns"] for b in c]
    assert all(b["caption"] != "FORMULA" for b in blocks)


# ── The packing ───────────────────────────────────────────────────────────────

def test_a_real_dump_fits_the_columns_it_is_given(real_dump):
    view = matrix_view.columns_from(real_dump.matrix)
    assert view["dropped"] == 0
    assert len(view["columns"]) == matrix_view.COLUMNS
    for number, column in enumerate(view["columns"], start=1):
        assert height_of(column) <= matrix_view.COLUMN_HEIGHT, f"column {number}"


def test_a_real_dump_shows_every_value_it_carries(real_dump):
    """The point of the page. Anything short of all of them and it is showing
    part of the configuration while looking like it shows the whole."""
    shown = sum(len(b["rows"]) for c in view_of(real_dump) for b in c)
    assert shown == len(real_dump.matrix) == 72


def view_of(dump: Dump) -> list[list[dict]]:
    return matrix_view.columns_from(dump.matrix)["columns"]


def test_every_id_in_a_real_dump_could_be_named(real_dump):
    view = matrix_view.columns_from(real_dump.matrix)
    assert view["named"] == len(real_dump.matrix)


def test_columns_are_filled_left_to_right_with_no_gap_before_the_end(real_dump):
    """"Filled left to right" was never "every one of the seven has
    something" — `MatrixConfigBand.qml`'s own `visible: blocks.length > 0`
    already anticipates a TRAILING empty column ("a capture that came back
    nearly empty, where seven bare wells would say the band was broken
    rather than that the dump was"). The real invariant `_pack` promises is
    that once a column is empty every column after it is too — a filled
    column can never follow an empty one. Removing the FORMULA block
    (2026-08-09) is what first makes the real capture actually reach this
    case: one content group fewer no longer fills all seven."""
    seen_empty = False
    for number, column in enumerate(view_of(real_dump), start=1):
        if not column:
            seen_empty = True
            continue
        assert not seen_empty, f"column {number} is filled after an empty one"


def test_the_real_capture_STILL_SPLITS_A_GROUP(real_dump):
    """NON-VACUITY for the two tests below, and the margin is ONE.

    Both of them assert only inside `if caption.startswith("… ")`, so a
    `COLUMN_HEIGHT` generous enough that nothing has to split makes both pass
    having executed no assertion at all. That is the shape this file has
    already been bitten by twice — `test_nothing_is_dropped_silently` passed
    vacuously the moment the modal grew, and
    `test_a_group_with_nothing_reported_does_not_render` is the entry CLAUDE.md
    draws the rule from.

    MEASURED 2026-08-03 against the committed capture at the shipped budget:

        COLUMN_HEIGHT     : 304
        captions          : 12
        continuation ones : 1   ['… OSCILLATORS & FILTERS']

    ONE. `COLUMN_HEIGHT` moved 263 → 304 as recently as 2026-08-03 when the
    modal grew ten pixels, so this is not a theoretical margin — and the
    failure would be silent, because raising it further is caught loudly by
    `test_columns_are_filled_left_to_right_with_none_left_empty` for an
    unrelated reason. Somebody repairing THAT would not notice these two had
    gone quiet.
    """
    captions = [b["caption"] for c in view_of(real_dump) for b in c]
    splits = [c for c in captions if c.startswith("… ")]
    assert splits, (
        f"no group splits at COLUMN_HEIGHT {matrix_view.COLUMN_HEIGHT}, so the "
        f"two tests below assert nothing. Either the budget grew or the named "
        f"table shrank; whichever it is, the splitting rules are now unpoliced "
        f"and this capture can no longer speak for them.")


def test_a_split_group_names_itself_again(real_dump):
    """A column headed by nothing is a column you cannot read. The parts after
    the first repeat the caption with an ellipsis, which is what a newspaper
    does and for the same reason.

    Asserts only under the `… ` guard — see the non-vacuity test above, which
    is what says the guard still opens."""
    captions = [b["caption"] for c in view_of(real_dump) for b in c]
    for caption in captions:
        if caption.startswith("… "):
            assert caption[2:] in captions


def test_a_split_never_strands_a_single_row(real_dump):
    """A caption with one line under it reads as debris rather than as a group,
    so the packer takes fewer rows than would fit to leave a headable
    remainder. Only splits are held to this — a group that genuinely holds one
    value is one line and always was."""
    blocks = [b for c in view_of(real_dump) for b in c]
    split = {b["caption"].lstrip("… ") for b in blocks
             if b["caption"].startswith("… ")}
    for block in blocks:
        if block["caption"].lstrip("… ") in split:
            assert len(block["rows"]) >= matrix_view._MIN_PART, block["caption"]


def test_nothing_is_dropped_silently():
    """More rows than columns hold: the count comes back rather than vanishing,
    and the INFO view puts it on screen.

    A DELIBERATELY OVERSTUFFED INPUT, and it has to be: at `COLUMN_HEIGHT` 304
    the whole named table fits with room to spare, so the real id set no longer
    exercises this at all. The test is about the packer REPORTING what it could
    not place, and that has to be provoked rather than waited for — the taller
    modal of 2026-08-03 turned `crowded` into a case that fits.

    THE ALARM THIS REPLACES IS THE POINT. `matrix_view._pack` drops silently
    because the QML clips, so a block that will not fit is a block nothing on
    screen mentions — and a test that stopped provoking a drop would go on
    passing while proving nothing, which is the shape `test_a_group_with_
    nothing_reported_does_not_render` is already recorded as having taken.
    """
    crowded = {number: 1 for number in matrix_names.MATRIX}
    crowded.update({1000 + n: 1 for n in range(60)})
    view = matrix_view.columns_from(crowded)
    placed = sum(len(b["rows"]) for c in view["columns"] for b in c)
    assert view["dropped"] > 0, (
        "nothing was dropped, so this proves nothing about the reporting it "
        "exists for — make the input bigger, do not delete the assertion")
    assert placed + view["dropped"] == len(crowded)


def test_an_empty_dump_packs_without_looping():
    """The packer moves to the next column when a block will not fit, and an
    empty column has nowhere to move to."""
    assert matrix_view.columns_from({})["dropped"] == 0


# ── Reaching the surface ──────────────────────────────────────────────────────

def test_the_patch_carries_the_matrix_view(real_dump):
    patch = patch_from_dump(real_dump)
    assert len(patch["matrixColumns"]) == matrix_view.COLUMNS
    assert patch["matrixNamed"] == 72
    assert patch["matrixDropped"] == 0


def test_the_patch_view_and_the_matrix_view_agree_about_the_count(real_dump):
    """The footer prints both, and two numbers that disagree about the same
    capture would be worse than either alone."""
    patch = patch_from_dump(real_dump)
    assert patch["matrixNamed"] <= patch["matrix"]


# ── The geometry is PUBLISHED, not mirrored ───────────────────────────────────
#
# v1 keeps `ROW_HEIGHT`, `CAPTION_HEIGHT`, `BLOCK_GAP` and `COLUMNS` in Python
# as constants MIRRORING literals in its QML, kept in step by a test that
# compares SOURCE TEXT with a regular expression
# (`tests/test_design.py::test_the_packer_and_the_qml_agree_on_how_tall_a_row_is`).
#
# That is a good test of a bad arrangement. The packing is only as good as its
# idea of how tall a row is, and getting it wrong clips the last line of every
# column away — no error, no warning, just missing values on a page whose whole
# point is that nothing is missing. A regex over a QML file is what stands
# between that and shipping, and it can only police the literals somebody
# remembered to write a pattern for.
#
# v2 publishes the packer's own numbers through `CurrentPreset.matrixView` and
# QML reads them, so there is nothing to keep in step and nothing to regex. The
# v1 test stays until B7 because v1's QML is still drawable (`--surface v1`);
# these are what say the mirror is gone on this side.

def test_the_surface_reads_the_packers_own_numbers():
    from PySide6.QtWidgets import QApplication

    from osmose.qt.models import CurrentPreset
    QApplication.instance() or QApplication([])

    published = CurrentPreset().matrixView
    assert published["columns"] == matrix_view.COLUMNS
    assert published["rowHeight"] == matrix_view.ROW_HEIGHT
    assert published["captionHeight"] == matrix_view.CAPTION_HEIGHT
    assert published["blockGap"] == matrix_view.BLOCK_GAP
    assert published["band"] == matrix_view.COLUMN_HEIGHT


def test_the_qml_does_not_keep_a_SECOND_COPY_of_the_column_count():
    """The one number whose duplication actually clipped a column away.

    Asserted on the source text, which is exactly the technique this replaces —
    and here that is the point: the claim IS about what the file contains. A
    literal creeping back is how the mirror returns, and it would return
    looking like a tidy-up.

    `MatrixConfigBand.qml`, NOT `InfoView.qml` — CONFIG moved house
    2026-08-06, off `InfoView`'s own tab onto `MatrixEditor.qml`'s corner
    toggle, and the read moved with it.
    """
    qml = (Path(__file__).resolve().parents[1] / "osmose" / "qt" / "qml"
           / "Osmose" / "MatrixConfigBand.qml").read_text()
    assert "CurrentPreset.matrixView.columns" in qml, \
        "MatrixConfigBand no longer reads the packer's column count"
    assert not re.search(r"property int matrixColumns:\s*\d", qml), \
        "MatrixConfigBand has gone back to hard-coding the column count"
