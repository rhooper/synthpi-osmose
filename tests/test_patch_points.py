################################################################################
# test_patch_points.py — the patch READ model, against the committed capture.
#
# `tests/fixtures/config-dump-alpha.json` is 952 messages in the instrument's
# own wire order and it decodes to 25 patch points. It is the fixture rather
# than a constructed dict for the reason `tests/corpus.py` exists: A
# CONSTRUCTED FIXTURE CAN ONLY EVER BE AS TRUE AS THE BELIEF THAT BUILT IT —
# and since 2026-09-28 the capture is GENERATED (scripts/gen_test_fixtures.py),
# composed to the shape a real preset's matrix was measured to have and read
# back through the same decoder the panel uses, so the belief under test is
# still "what does a preset's matrix look like on the wire".
#
# Constructed cells DO appear below, and only where a real one cannot answer:
# the committed patch uses eight of the seventeen rows, so "a preset using more
# rows than the grid can draw" has no capture and has to be built.
################################################################################

import json
from pathlib import Path

import mido
import pytest

from osmose.core import patch_points, ribbon
from osmose.wire import haken
from osmose.wire.dump import Cell, decode

FIXTURE = Path(__file__).parent / "fixtures" / "config-dump-alpha.json"


@pytest.fixture(scope="module")
def cells():
    """The 25 patch points of `fixture alpha`, decoded off the wire bytes."""
    messages = [mido.Message.from_bytes(b) for b in json.loads(FIXTURE.read_text())]
    return decode(messages).cells


# ── The name tables ───────────────────────────────────────────────────────────


def test_the_two_axes_cover_their_whole_range():
    """17 rows and 61 columns, which is what `_check_address` enforces.

    The assert in `haken.py` runs at import and would already have failed, so
    this is here for the case somebody makes it conditional: a table one short
    silently renames every column after the gap.
    """
    assert len(haken.MATRIX_ROWS) == 17
    assert len(haken.MATRIX_COLUMNS) == 61
    assert len(set(haken.MATRIX_COLUMNS)) == 61, "no column name may repeat"


def test_out_of_range_is_named_rather_than_raised():
    """A decode reports what arrived; an eighteenth row is a finding."""
    assert haken.row_name(17) == "row 17"
    assert haken.col_name(63) == "col 63"
    assert haken.col_name(-1) == "col -1"


def test_the_names_are_stated_ONCE_and_the_scripts_import_them():
    """The two script copies had already drifted before they were unified.

    `probe_matrix_write.py` said `CnvIdx1` where `survey_archives.py` said
    `CnvI1`, and column 11 was `—` in one and `Sep` in the other — two readings
    of one header, each correct-looking, disagreeing about what a printed patch
    point is called. This fails if a third copy appears: a script that spells
    its own table is a script whose output cannot be compared with the panel's.
    """
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    offenders = []
    for path in sorted(scripts.glob("*.py")):
        if path.name in _MAY_NAME_COLUMNS:
            continue
        text = path.read_text()
        # The tell is the literal, not the name: any file spelling out the
        # irregular head of the ccCol block has a copy of the table.
        if '"ReciR1"' in text or "'ReciR1'" in text:
            offenders.append(path.name)
    assert offenders == [], (
        "these scripts spell the ccCol table out instead of importing "
        f"haken.MATRIX_COLUMNS: {offenders}")


def test_the_one_file_allowed_to_name_columns_checks_itself_against_the_wire():
    """`matrix_modules.py` is the single exemption above, and this is the
    reason it is safe to grant.

    It names all 60 destination columns — but to GROUP them into the
    seventeen modules `haken.MATRIX_COLUMNS`' own construction already
    implies, not to restate them. The drift the test above prevents cannot
    happen here, because the module asserts every name against
    `haken.MATRIX_COLUMNS` at import: a column it misspells is a column no
    module claims, and the assert fires. That is a stronger guarantee than
    not naming them at all, and it is checked here rather than believed.

    It lived at `osmose/core/matrix_modules.py` until 2026-08-11 and moved
    to `scripts/` on 2026-08-12, which is the only reason the sweep
    above started seeing it.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                           / "scripts"))
    import matrix_modules

    named = [port.column_name
             for _module, ports in matrix_modules.DESTINATION_MODULES
             for port in ports]
    assert len(named) == len(set(named)), "a column is claimed twice"
    for column_name in named:
        assert column_name in haken.MATRIX_COLUMNS, (
            f"{column_name!r} is not a column the wire has — the assert "
            "inside matrix_modules.py should have caught this at import")
    # ...and the exemption covers exactly one file, so it cannot quietly
    # become a licence for the next script that fancies its own table.
    assert _MAY_NAME_COLUMNS == frozenset({"matrix_modules.py"})


#: The ONE script permitted to spell column names out. See the test directly
#: above for why, and never extend this without an equivalent proof.
_MAY_NAME_COLUMNS = frozenset({"matrix_modules.py"})


# ── What a value says ─────────────────────────────────────────────────────────


def test_the_second_formula_bank_keeps_its_prime():
    """23 is A', not A, and the prime is the half of the number that says which
    bank. The vendor's own archive format predates the second bank, so this is
    exactly the distinction `docs/HAKEN_ARCHIVE_CORPUS.md` records as being
    22 low in 529 files."""
    assert patch_points.value_name(1) == "formula A"
    assert patch_points.value_name(22) == "formula V"
    assert patch_points.value_name(23) == "formula A'"
    assert patch_points.value_name(44) == "formula V'"
    assert patch_points.short_value_name(23) == "A'"
    # ...and the KIND keeps it too, as of 2026-08-03 — the banks are two
    # kinds so everything grouping or colouring by kind can tell them apart,
    # and the palette maps the second to its own derived family colour.
    assert patch_points.value_kind(22) == "formula"
    assert patch_points.value_kind(23) == "formula_prime"
    assert patch_points.value_kind(44) == "formula_prime"
    assert patch_points.PALETTE_CATEGORY["formula_prime"] == "tone_prime"
    assert (patch_points.PALETTE_CATEGORY["formula_prime"]
            != patch_points.PALETTE_CATEGORY["formula"])


def test_a_value_the_header_does_not_define_is_reported_not_invented():
    """61..63 fit on a 7-bit wire and are in no `matXxx`."""
    assert patch_points.value_name(61) == "value 61"
    assert patch_points.value_kind(61) == "unknown"


def test_the_short_form_of_a_fraction_is_two_digits():
    """`.40`, never `0.4000` — twelve of those across a window is a wall."""
    assert patch_points.short_value_name(49, dec_hi=40, dec_lo=0) == ".40"
    assert patch_points.value_name(49, dec_hi=40, dec_lo=0) == "0.4000"


def test_no_connection_reads_as_nothing_at_cell_size():
    """An empty cell and a `matNC` cell are the same state and draw the same."""
    assert patch_points.short_value_name(0) == ""
    assert patch_points.value_name(0) == "—"


# ── The patch itself ──────────────────────────────────────────────────────────


def test_the_committed_capture_is_the_subtractive_patch_the_notes_describe(cells):
    """25 connections, and the four shapes `docs/OSMOSE_MIDI_PROTOCOL.md`
    names on a real preset, composed into this one."""
    found = patch_points.points(cells)
    assert len(found) == 25
    said = {(p.source, p.target): p.reading for p in found}
    assert said[("Direct1", "OscFilF1")] == "X (pitch)"
    assert said[("Direct1", "OscFilB1")] == "0.3500"
    assert said[("Noise", "OscFilIn4")] == "formula D"
    assert said[("BankA", "OscFilIn4")] == "1"


def test_the_device_transmits_only_the_points_that_are_WIRED(cells):
    """MEASURED, and it is the opposite of what stream 20 does.

    The configuration states all ~72 ids every time; the patch states 25 cells
    and NOT ONE of them is `matNC`. So `Dump.cells` of 25 is a patch of 25,
    never a matrix of 1,037 mostly empty — which is what decides that the grid
    has to synthesise its own empty cells rather than expecting the dump to
    carry them, and that "how full is this preset" has no denominator in the
    dump at all.
    """
    assert len(cells) == 25
    assert all(cell.value != 0 for cell in cells.values())


def test_matNC_is_still_refused_because_CLEARING_a_point_is_what_sends_one(cells):
    """A `matNC` is a legal ccMatVal and no capture here holds one.

    The guard is not dead code: clearing a point is exactly what would put one
    on the wire, and an editor that counted it would draw a connection where
    the device had just removed it. `ribbon.stripes` has the identical guard,
    and the two must not come to disagree about what a connection is.
    """
    cleared = dict(cells)
    cleared[(13, 13)] = Cell(value=0)
    assert len(cleared) == len(cells)
    assert len(patch_points.points(cleared)) == len(patch_points.points(cells)) - 1
    assert ribbon.stripes(cleared)[13].sources \
        == ribbon.stripes(cells)[13].sources - 1


def test_a_muted_point_is_listed_where_the_badge_leaves_it_dark(cells):
    """Two pictures of one patch, and they differ ON PURPOSE.

    The badge is what the patch DOES, so a mute does not light a stripe. The
    editor is what the patch IS, so a mute is a row you can find and clear —
    hiding it would leave no way back to the point you just silenced.
    """
    # Column 30 is untouched by this preset, so the mute is the only thing
    # feeding it and the stripe can say so without a second source confusing it.
    muted = dict(cells)
    muted[(13, 30)] = Cell(value=46, muted=True)

    stripe = ribbon.stripes(muted)[30]
    assert not stripe.lit and stripe.muted == 1

    point = next(p for p in patch_points.points(muted) if (p.row, p.col) == (13, 30))
    assert point.muted and point.reading == "X (pitch)"


def test_the_grid_and_the_badge_colour_a_column_the_same_way(cells):
    """One section table, so the navigator and the badge are one picture."""
    for entry in patch_points.navigator(cells):
        assert entry["section"] == ribbon.SECTION_OF[entry["column"]]


# ── The window ────────────────────────────────────────────────────────────────


def test_the_window_opens_where_the_connections_are(cells):
    """Not column 0. The master section holds a handful and the filter block
    holds most of a subtractive patch, so opening at the origin shows an empty
    grid for the great majority of presets — which reads as "no patch"."""
    start = patch_points.busiest_column(cells)
    window = range(start, start + patch_points.WINDOW)
    inside = sum(1 for p in patch_points.points(cells) if p.col in window)
    everywhere = len(patch_points.points(cells))
    assert inside > everywhere / 3
    # ...and nothing beats it.
    for other in range(61 - patch_points.WINDOW + 1):
        span = range(other, other + patch_points.WINDOW)
        assert sum(1 for p in patch_points.points(cells) if p.col in span) <= inside


def test_an_empty_patch_opens_at_the_beginning():
    """Nothing to centre on, so there is nothing better than column 0."""
    assert patch_points.busiest_column({}) == 0
    assert patch_points.busiest_column({(0, 5): Cell(value=0)}) == 0


def test_the_window_cannot_run_off_either_end():
    assert patch_points.clamp_window(-4) == 0
    assert patch_points.clamp_window(999) == 61 - patch_points.WINDOW
    assert patch_points.busiest_column({(13, 60): Cell(value=46)}) \
        == 61 - patch_points.WINDOW


def test_the_grid_states_every_cell_in_the_window_including_the_empty_ones(cells):
    """An editor has to be able to aim at an empty cell — that is what one is
    FOR. So the grid is dense and `connected` is what says which is which."""
    view = patch_points.grid(cells, patch_points.busiest_column(cells))
    assert view["span"] == patch_points.WINDOW
    for row in view["rows"]:
        assert len(row["cells"]) == patch_points.WINDOW
        assert [c["col"] for c in row["cells"]] \
            == list(range(view["start"], view["start"] + patch_points.WINDOW))
    assert any(not c["connected"] for row in view["rows"] for c in row["cells"])


def test_the_rows_are_the_ones_the_PRESET_uses_not_the_window(cells):
    """A grid whose axes move while you scroll is one you cannot read: the cell
    under your finger would be a different row after the drag than before it."""
    left = patch_points.grid(cells, 0)
    right = patch_points.grid(cells, 40)
    assert [r["row"] for r in left["rows"]] == [r["row"] for r in right["rows"]]
    assert {r["row"] for r in left["rows"]} <= set(patch_points.used_rows(cells))


def test_EVERY_used_row_is_in_the_grid_and_overflow_counts_the_scroll(cells):
    """Constructed, because the committed capture uses eight of seventeen.

    IT USED TO DROP AND THE ASSERTION HAS BEEN INVERTED DELIBERATELY. `grid`
    returned the seven busiest rows and reported the rest as `overflow`, which
    was right while the grid was a READOUT: nothing scrolled, the QML clips,
    and a row nobody drew is a row nothing on screen mentions.

    It stopped being right when the grid became an EDITOR — a row you cannot
    reach is a row you cannot mute, set or step. Every used row is present now,
    and `overflow` is how many of them are off the bottom of the viewport at
    rest: a scroll hint, not a loss.
    """
    crowded = {(row, 13): Cell(value=46) for row in range(17)}
    view = patch_points.grid(crowded, 8)
    assert len(view["rows"]) == 17, (
        "a row is missing from the grid — it cannot be selected, so it cannot "
        "be edited, and nothing in the model says it exists")
    assert view["overflow"] == 17 - patch_points.VISIBLE_ROWS


def test_NO_row_is_dropped_and_the_order_is_the_MATRIX_S(cells):
    """The selection rule is gone; the ORDERING rule that outlived it is not.

    This was `test_the_rows_that_are_DROPPED_are_the_ones_carrying_least`, and
    it made two claims at once: that the rows kept are the busiest, and that
    the rows kept are drawn in matrix order. Scrolling retired the first — no
    row is dropped, so there is nothing to choose — and left the second exactly
    as it was.

    ROW ORDER IS THE MATRIX'S OWN AXIS. A grid that sorted by weight could not
    be compared with the next preset, which is the same argument that keeps the
    badge at a fixed sixty-one stripes, and it would move a row UP THE SCREEN
    the moment somebody muted something in the row above it — under a finger
    that is about to tap the next cell.
    """
    weight = {}
    for point in patch_points.points(cells):
        weight[point.row] = weight.get(point.row, 0) + 1

    view = patch_points.grid(cells, 0)
    drawn = [r["row"] for r in view["rows"]]
    assert drawn == sorted(weight), (
        "the grid does not draw exactly the rows this preset uses, in matrix "
        "order")
    assert 13 in drawn, "the busiest row is missing from a grid that drops none"
    # `max(0, …)`, not a bare subtraction: the committed capture uses eight
    # of the seventeen rows (this file's own header), which is UNDER
    # `VISIBLE_ROWS` (nine, since 2026-08-07) — this fixture fits entirely
    # within the viewport now, and `grid()`'s own overflow is clamped at
    # zero rather than going negative.
    assert view["overflow"] == max(0, len(weight) - patch_points.VISIBLE_ROWS)


def test_the_summary_counts_what_is_stated_as_well_as_what_is_wired(cells):
    """They are the same number until a `matNC` has arrived — see the module."""
    account = patch_points.summary(cells)
    assert account["connections"] == 25
    assert account["muted"] == 0
    assert account["stated"] == len(cells) == 25
    assert account["rows"] == len(patch_points.used_rows(cells)) == 8
    assert account["columns"] == 13


# ── The chains, which are the INSTRUMENT and not the preset ───────────────────


def test_a_chain_joins_a_blocks_INPUT_COLUMNS_to_its_OUTPUT_ROW():
    """Derived from Haken's two name tables, and they say it in as many words.

        ccCol 13  `OscFilF1`   the 1st oscillator/filter's frequency input
        ccRow  1  `OscFil1`    the 1st oscillator/filter's output

    All three of a block's columns land on the same row, and so do its two
    shape-generator columns, because a shape generator shapes one
    oscillator/filter. The eight slots of a bank land on that bank's output.
    """
    source = patch_points._chain_source
    for part in ("In", "F", "B"):
        assert haken.MATRIX_ROWS[source(haken.MATRIX_COLUMNS.index(
            f"OscFil{part}3"))] == "OscFil3"
    for part in ("F", "T"):
        assert haken.MATRIX_ROWS[source(haken.MATRIX_COLUMNS.index(
            f"Sg{part}3"))] == "OscFil3"
    for slot in range(1, 9):
        assert haken.MATRIX_ROWS[source(haken.MATRIX_COLUMNS.index(
            f"B{slot}"))] == "BankB"


def test_the_MASTER_columns_have_no_chain_because_signal_LEAVES_there():
    """`SL`, `SR`, `SM`, `L`, `R` and the two convolutions are where the matrix
    ends. A chain from one of them would be an invention, and the whole reason
    the mapping is matched on the vendor's spelling rather than computed from
    index arithmetic is that a name it does not recognise gets no chain at all.
    """
    for name in ("SL", "SR", "CnvI1", "CnvM1", "ReciR1", "SM", "L", "R", "Sep"):
        assert patch_points._chain_source(
            haken.MATRIX_COLUMNS.index(name)) is None
    # ...and the whole 0..60 range answers one or the other, never raises.
    answered = [patch_points._chain_source(c)
                for c in range(len(haken.MATRIX_COLUMNS))]
    assert sum(a is not None for a in answered) == 49
    assert all(a is None or 0 <= a < len(haken.MATRIX_ROWS) for a in answered)


def test_a_chain_needs_BOTH_ENDS_IN_THE_PATCH(cells):
    """The discipline that keeps this a fact about the SOUND.

    Every oscillator/filter has an output row whether or not a preset listens
    to it, so a chain drawn wherever a block is merely FED would add structure
    that is not part of this patch — the same mistake as drawing all 61 columns
    of the grid rather than the ones the preset uses. It appears only where the
    preset both drives a block and takes its output back.
    """
    found = patch_points.chains(cells)
    fed = {p.col for p in patch_points.points(cells)}
    heard = {p.row for p in patch_points.points(cells)}
    for col, row in found:
        assert col in fed and row in heard

    named = {(haken.col_name(c), haken.row_name(r)) for c, r in found}
    # The fixture's own story, composed to the shape the protocol doc
    # describes on a real preset: filter 1 driven at frequency and bandwidth
    # and heard back, filter 4 driven and heard, Bank A driven at four slots
    # and heard.
    assert ("OscFilF1", "OscFil1") in named
    assert ("OscFilIn4", "OscFil4") in named
    assert ("A1", "BankA") in named
    assert len(found) == 11

    # `OscFilIn1` is NOT among them, and that is the rule doing its job rather
    # than an omission: nothing in this preset feeds filter 1's input.
    assert haken.MATRIX_COLUMNS.index("OscFilIn1") not in fed
    assert ("OscFilIn1", "OscFil1") not in named


def test_a_patch_that_only_FEEDS_a_block_has_no_chain():
    """The negative, provoked rather than waited for — with the committed
    capture alone the assertion above could hold vacuously if `chains` simply
    returned everything it was fed."""
    into_filter_1 = {(13, 13): Cell(value=2)}       # Direct1 -> OscFilF1
    assert patch_points.chains(into_filter_1) == []

    # ...and adding the other half is what creates it: OscFil1 -> SL.
    both = dict(into_filter_1)
    both[(1, 0)] = Cell(value=2)
    assert patch_points.chains(both) == [(13, 1)]


# ═══ ARMING AN UNUSED SOURCE ROW ═════════════════════════════════════════════
#
# `grid` draws the rows a preset USES, so for the life of this editor the
# touchable set was (rows already carrying a connection) x 61 columns — a patch
# could be rewired and never EXTENDED. Nobody noticed because the probe had the
# same blind spot: its helper is named `_empty_cell_in_a_used_row`.


def test_an_unused_row_is_NOT_drawn_until_it_is_armed():
    """The gap itself, pinned — so nobody 'fixes' it back."""
    cells = {(3, 10): Cell(value=5)}
    plain = patch_points.grid(cells, 0)
    assert [row["row"] for row in plain["rows"]] == [3]

    armed = patch_points.grid(cells, 0, armed=0)
    assert [row["row"] for row in armed["rows"]] == [0, 3]


def test_an_armed_row_is_drawn_EMPTY_and_every_cell_is_aimable():
    """An armed row must be a full row of empty targets, or arming it buys
    nothing: the whole point is aiming at a cell that does not exist yet."""
    armed = patch_points.grid({(3, 10): Cell(value=5)}, 0, armed=0)
    row = next(r for r in armed["rows"] if r["row"] == 0)
    assert len(row["cells"]) == patch_points.WINDOW
    assert all(cell["value"] == 0 and not cell["muted"] for cell in row["cells"])


def test_arming_a_row_the_preset_ALREADY_uses_changes_nothing():
    """Not an error and not a duplicate row — the list offers all seventeen,
    and refusing the used ones would make them unpressable, which a sweep
    files as inert."""
    cells = {(3, 10): Cell(value=5)}
    assert patch_points.grid(cells, 0, armed=3) == patch_points.grid(cells, 0)


def test_arming_does_not_disturb_the_rows_that_were_there():
    cells = {(3, 10): Cell(value=5), (9, 2): Cell(value=7)}
    before = patch_points.grid(cells, 0)["rows"]
    after = patch_points.grid(cells, 0, armed=0)["rows"]
    kept = [row for row in after if row["row"] != 0]
    assert kept == before


def test_row_choices_names_all_seventeen_and_marks_what_is_USED():
    """`used` is what separates rewiring from extending, and it is a fact
    about the loaded patch rather than about the instrument."""
    choices = patch_points.row_choices({(3, 10): Cell(value=5),
                                        (3, 11): Cell(value=6)})
    assert len(choices) == patch_points.ROWS
    used = [c for c in choices if c["used"]]
    assert [c["row"] for c in used] == [3]
    assert used[0]["count"] == 2
    assert all(c["name"] and c["note"] for c in choices), \
        "a row named and unexplained is the thing MATRIX_ROW_NOTES exists for"


# ── What the screensavers read (patch-savers design §5.3) ────────────────────

def _pt(value, **kw):
    return patch_points.Point(0, 20, value, **kw)


def test_magnitude_is_the_points_own_number_or_a_size_by_kind():
    V, m = haken.CellValue, patch_points.magnitude
    assert m(_pt(V.DECIMAL, dec_hi=25)) == pytest.approx(0.25)
    assert m(_pt(V.ONE)) == pytest.approx(1 / 9)
    assert m(_pt(V.NINE)) == pytest.approx(1.0)
    assert m(_pt(V.SQUARE)) == pytest.approx(0.7)
    assert m(_pt(V.CUBE)) == pytest.approx(0.85)
    assert m(_pt(V.X)) == pytest.approx(1.0)
    assert m(_pt(V.FORMULA_A)) == pytest.approx(0.8)
    assert m(_pt(V.FORMULA_V_PRIME)) == pytest.approx(0.8)


def test_touched_is_where_playing_enters():
    V, t = haken.CellValue, patch_points.touched
    assert t(_pt(V.W))
    assert t(_pt(V.FORMULA_A))
    assert t(_pt(V.FORMULA_A_PRIME))
    assert not t(_pt(V.ONE))
    assert not t(_pt(V.DECIMAL, dec_hi=50))


def test_every_source_row_has_a_family():
    rows, family = haken.MATRIX_ROWS, patch_points.row_family
    assert len(patch_points.ROW_FAMILIES) == 6
    assert {family(r) for r in range(len(rows))} <= set(patch_points.ROW_FAMILIES)
    assert family(rows.index("Noise")) == "other"
    assert family(rows.index("Multiply")) == "other"
    assert family(rows.index("OscFil3")) == "oscfil"
    assert family(rows.index("BankB")) == "bank"
    assert family(rows.index("AudioR")) == "audio"
    assert family(rows.index("SubL")) == "sub"
    assert family(rows.index("NegDirect")) == "direct"


def test_the_matrix_model_hands_the_savers_magnitude_touched_and_sources():
    from osmose.qt.models.matrix import Matrix

    from .surface import app
    app()
    V = haken.CellValue
    noise, osc2 = haken.MATRIX_ROWS.index("Noise"), haken.MATRIX_ROWS.index("OscFil2")
    model = Matrix()
    model.set_cells({(noise, 20): Cell(value=V.X), (osc2, 21): Cell(value=V.ONE)})
    by_row = {p["row"]: p for p in model.points}
    assert by_row[noise]["touched"] is True
    assert by_row[noise]["magnitude"] == pytest.approx(1.0)
    assert by_row[osc2]["touched"] is False
    assert sorted((s["row"], s["family"]) for s in model.sources) == [
        (noise, "other"), (osc2, "oscfil")]
