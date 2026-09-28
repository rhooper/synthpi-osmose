"""`scripts/blocks_draw.py` — measuring a box, then drawing it.

THE DEFECT THESE GUARD AGAINST is the one `elk_bridge.overlaps()` cannot
see: ELK is handed a width and a height, so a box measured too small is laid
out perfectly and then spills its text over the wires. The layout invariant
passes either way. These are the only assertions standing between that and
a shipped page.
"""

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from blocks_draw import (  # noqa: E402
    GLYPH_KINDS,
    LINE_KINDS,
    PAD_X,
    PORT_W,
    ROW_H,
    SVG_FONT,
    Box,
    Chip,
    Row,
    markers,
    rounded_path,
    text_width,
    wire,
)

# ------------------------------------------------------------- the metrics

def test_the_measurer_is_monotonic_and_scales():
    assert text_width("", 12) == 0
    assert text_width("W", 12) > text_width("i", 12)
    assert text_width("WW", 12) == pytest.approx(2 * text_width("W", 12))
    assert text_width("Wave", 24) == pytest.approx(2 * text_width("Wave", 12))


def test_bold_is_never_narrower_than_regular():
    """The title is bold and the box is sized from it. If bold measured
    narrower anywhere, the title would be the one thing that overflows."""
    for s in ("iii", "Wave", "OscFil1", "FORMULA A", "SLOT 1 · Oscillator"):
        assert text_width(s, 12.5, bold=True) >= text_width(s, 12.5)


def test_mono_is_uniform():
    assert text_width("iii", 11.5, mono=True) == text_width("WWW", 11.5,
                                                            mono=True)


def test_an_unknown_glyph_is_measured_WIDE_not_average():
    """Arrows, middle dots and sharps are all over this diagram's text and
    none is in a 32..126 table. Under-measuring is the failure that spills
    text out of a box, so the unknown width is the widest ordinary glyph."""
    assert text_width("→", 12) > text_width("W", 12)
    assert text_width("·", 12) > text_width("W", 12)


# ------------------------------------------------ the box sizes itself right

def _box(**kw) -> Box:
    return Box(id="b", title=kw.pop("title", "TITLE"), **kw)


def test_a_box_is_never_narrower_than_its_widest_row():
    """THE ASSERTION THAT MATTERS. Every row, the title and the note must fit
    between the padding and the port columns."""
    box = _box(
        title="SLOT 1 · Oscillator (DSF)",
        note="a note that is considerably longer than the title above it",
        rows=[Row(text="freq =", icon="freq", chips=[Chip("X pitch", "#4c97ff"),
                                                     Chip("W gate", "#59c059")]),
              Row(text="an unusually long row of text indeed", mono=True),
              Row(text="→ SL", side="EAST", icon="out")])
    room = box.width - 2 * PAD_X - 2 * PORT_W
    assert room >= text_width(box.title, 12.5, bold=True)
    assert room >= text_width(box.note, 9.5)
    for row in box.rows:
        assert room >= row.width, f"{row.text!r} does not fit"


def test_a_row_counts_its_icon_and_its_chips():
    plain = Row(text="freq =")
    with_icon = Row(text="freq =", icon="freq")
    with_chip = Row(text="freq =", chips=[Chip("X pitch", "#4c97ff")])
    assert with_icon.width > plain.width
    assert with_chip.width > plain.width


def test_the_height_follows_the_row_count():
    one, three = _box(rows=[Row()]), _box(rows=[Row(), Row(), Row()])
    assert three.height - one.height == pytest.approx(2 * ROW_H)


def test_elk_ports_and_drawn_ports_are_the_same_numbers():
    """The whole guarantee: `elk()` and `svg()` read `row_y` and `width`, so
    a port ELK routes to is the port drawn. Assert it rather than trust it."""
    box = _box(rows=[Row(text="a", port="in_x"),
                     Row(text="b", port="out_v", side="EAST"),
                     Row(text="c")])
    ports = {p["id"]: p for p in box.elk("FIXED_POS")["ports"]}
    assert set(ports) == {"b.in_x", "b.out_v"}
    assert ports["b.in_x"]["x"] == 0.0
    assert ports["b.out_v"]["x"] == box.width - PORT_W
    for i, name in ((0, "in_x"), (1, "out_v")):
        centre = ports[f"b.{name}"]["y"] + PORT_W / 2.0
        assert centre == pytest.approx(box.row_y(i))
        assert box.port_offset(name)[1] == pytest.approx(box.row_y(i))
    assert "ports" not in _box(rows=[Row(text="c")]).elk("FIXED_POS")


# --------------------------------------------------------------- the drawing

def test_every_text_run_carries_textLength():
    """The browser then forces each run to the width the layout was computed
    from, whatever font it resolves — which is what makes the measurement and
    the rendering agree by construction rather than by luck."""
    svg = _box(note="a note",
               rows=[Row(text="freq =", icon="freq",
                         chips=[Chip("X pitch", "#4c97ff")]),
                     Row(text="mono", mono=True)]).svg(0, 0)
    assert svg.count("<text") == svg.count("textLength=")
    assert svg.count("<text") >= 4


def test_the_svg_never_inherits_the_page_font():
    """`-apple-system` (the page's own) measures ~7.9% narrower than this
    module's table. Inheriting it would make every box visibly loose on a
    Mac and differently wrong on the Pi."""
    svg = _box(rows=[Row(text="freq =")]).svg(0, 0)
    for family in re.findall(r'font-family="([^"]+)"', svg):
        assert family in (SVG_FONT, "Menlo, 'DejaVu Sans Mono', monospace")
        assert "-apple-system" not in family


def test_a_box_clips_its_own_contents():
    """The last line of defence: even a catastrophically wrong metric cannot
    put a glyph outside its own rectangle."""
    svg = _box(rows=[Row(text="x")]).svg(0, 0)
    assert "<clipPath" in svg and 'clip-path="url(#clip-b)"' in svg


def test_a_box_is_stamped_for_the_interaction_layer():
    assert 'class="box" data-node="b"' in _box().svg(0, 0)


@pytest.mark.parametrize("kind", GLYPH_KINDS)
def test_every_glyph_kind_draws_something(kind: str):
    from blocks_draw import glyph
    drawn = glyph(kind, 0, 0, "#ffffff")
    assert drawn and ("<path" in drawn or "<circle" in drawn
                      or "<rect" in drawn)


def test_an_unknown_glyph_kind_draws_nothing_rather_than_guessing():
    from blocks_draw import glyph
    assert glyph("no_such_icon", 0, 0, "#fff") == ""


# ------------------------------------------------------- the rounded corners

def test_a_collinear_midpoint_is_not_filleted():
    """ELK emits points along a straight run. Filleting one bulges the curve
    off a line that should be straight."""
    d = rounded_path([(0, 0), (100, 0), (106, 0), (106, 60)])
    assert d.count("Q") == 1, f"expected one real corner, got {d}"


def test_a_zero_length_segment_does_not_divide_by_zero():
    assert rounded_path([(0, 0), (0, 0), (50, 0), (50, 50)])


def test_two_corners_sharing_a_short_segment_never_cross():
    """The clamp is half of EACH neighbour, so adjacent fillets may meet
    exactly and never fold the path back on itself. A 6px segment between two
    corners gets 3px of radius on each side."""
    pts = [(0, 0), (20, 0), (20, 6), (80, 6)]
    d = rounded_path(pts)
    # every command here (M, L, Q) takes whole x,y pairs in order, so the
    # numbers alternate x, y, x, y — do NOT try to match them positionally
    # against " " boundaries, which is how the first version of this test
    # read every number as both an x and a y and accused the path.
    nums = [float(v) for v in re.findall(r"-?\d+\.\d+", d)]
    xs, ys = nums[0::2], nums[1::2]
    assert len(xs) == len(ys)
    assert min(xs) >= -0.01 and max(xs) <= 80.01
    assert min(ys) >= -0.01 and max(ys) <= 6.01, (
        "a fillet escaped the polyline's own bounding box")
    assert d.count("Q") == 2, "both corners should be filleted"


def test_a_two_point_line_needs_no_fillet():
    assert rounded_path([(0, 0), (50, 0)]) == "M 0.00 0.00 L 50.00 0.00"


# ---------------------------------------------------------- the three kinds

def test_the_three_line_kinds_differ_by_pattern_and_terminal_not_hue():
    """From the v3 MODULES grammar: hue is spent saying what a line CARRIES,
    so the kind must be legible with the colour removed."""
    hue = "#c792ea"
    drawn = {k: wire([(0, 0), (40, 0), (40, 30)], hue, kind=k)
             for k in LINE_KINDS}
    assert 'stroke-dasharray="6 4"' in drawn["chain"]
    assert 'stroke-dasharray="2 4"' in drawn["thread"]
    assert "stroke-dasharray" not in drawn["cable"]
    # The ring is drawn as its own circle BEHIND the arrow, not as the
    # marker — `marker-end` takes exactly one.
    assert "<circle" in drawn["chain"] and "<circle" in drawn["thread"]
    assert "<circle" not in drawn["cable"]
    assert "⟲" in drawn["chain"] and "⟲" not in drawn["thread"]


@pytest.mark.parametrize("kind", sorted(LINE_KINDS))
def test_every_kind_of_line_ends_in_an_arrow(kind: str):
    """Direction is the one thing an open ring could not say, and on a page
    where a line runs most of 9,000px "which end is the destination" is not
    answerable from the boxes — both ends are boxes."""
    drawn = wire([(0, 0), (40, 0), (40, 30)], "#c792ea", kind=kind)
    # The FORM of the head says what arrives (see ARROW_FORMS); that every
    # kind ends in one at all is what says which way it goes.
    assert 'marker-end="url(#arrow-' in drawn


def test_the_arrowhead_is_small():
    """One sits at the end of every line across 609 diagrams; a heavy head
    reads as a blob where the wire meets its socket, not as a direction."""
    from blocks_draw import ARROW_H, ARROW_W, ROW_H
    assert ARROW_W <= 8.0 and ARROW_H <= 6.0
    assert ARROW_H < ROW_H / 2, "an arrow must not crowd its own socket row"


def test_a_muted_cord_is_drawn_and_drawn_as_not_sounding():
    plain = wire([(0, 0), (40, 0)], "#e8b64c")
    muted = wire([(0, 0), (40, 0)], "#e8b64c", muted=True)
    assert "opacity=" not in plain
    assert 'opacity="0.4"' in muted and "stroke-dasharray" in muted


def test_an_edge_is_stamped_with_both_its_endpoints():
    drawn = wire([(0, 0), (40, 0)], "#fff", edge_id="e1", source="a",
                 target="b")
    assert 'data-edge="e1"' in drawn
    assert 'data-from="a"' in drawn and 'data-to="b"' in drawn


def test_markers_are_emitted_per_hue_not_via_context_stroke():
    """`context-stroke` is SVG 2 and Safari only gained it in 16.4. A marker
    per hue works everywhere and cannot disagree with its own line."""
    from blocks_draw import ARROW_FORMS
    defs = markers({"#4c97ff", "#e8b64c"})
    assert "context-stroke" not in defs
    for key in ("4c97ff", "e8b64c"):
        for form in ARROW_FORMS:
            assert f'id="arrow-{form}-{key}"' in defs


# ------------------------------------------------------------ signal shapes

def test_only_the_two_bipolar_shapes_begin_on_the_midline():
    """The header states each shape's own range and the drawing honours it:
    ramps are "0..1", pulse is "1 on, 0 off", triangle is "0..1..0" — all
    UNIPOLAR, so they rest on the floor. Only `wSquare` ("1 then -1") and
    `wSine` ("-1..1") are bipolar, and a bipolar signal rests at zero, which
    is the midline. Drawing a unipolar ramp centred would say something
    about the signal the header contradicts.
    """
    from blocks_draw import _SHAPE_BODIES, BIPOLAR_SHAPES

    on_midline = set()
    for name, body in _SHAPE_BODIES.items():
        first = body.split("M ", 1)[1].split("L")[0].split("Q")[0].split("C")[0]
        if float(first.split()[1]) == 8.0:
            on_midline.add(f"shape_{name}")
    assert on_midline == set(BIPOLAR_SHAPES)


def test_the_sine_glyph_is_the_freq_glyph():
    """Same one-cycle curve, so the two can never drift apart — and it fixes
    the whole family's baseline, amplitude and margins."""
    from blocks_draw import _SHAPE_BODIES, _glyph_body
    assert _SHAPE_BODIES["sine"] == _glyph_body("freq")


def test_a_shape_kind_nobody_named_draws_nothing():
    """The header names only some `idShapeW` values; the 21 between each
    sparse anchor stay digits. A glyph family must fall through to no
    picture rather than a guessed one — the same discipline `slot` keeps."""
    from blocks_draw import glyph
    assert glyph("shape_no_such_wave", 0, 0, "#fff") == ""
    assert glyph("shape_", 0, 0, "#fff") == ""


def test_every_shape_is_reachable_through_GLYPH_KINDS():
    """A kind absent from that tuple is a kind the parametrized sweep above
    never renders."""
    from blocks_draw import _SHAPE_BODIES, GLYPH_KINDS
    assert {f"shape_{n}" for n in _SHAPE_BODIES} <= set(GLYPH_KINDS)


# --------------------------------------------------- the inferred arrowhead

def test_the_three_arrowheads_are_visibly_different():
    """Solid, hollow and dim. If two rendered the same the mark would be
    decorative."""
    from blocks_draw import ARROW_FORMS, markers

    defs = markers({"#4c97ff"})
    bodies = {}
    for form in ARROW_FORMS:
        chunk = defs.split(f'id="arrow-{form}-4c97ff"')[1].split("</marker>")[0]
        bodies[form] = chunk
    assert 'fill="none"' in bodies["control"], "control must be hollow"
    assert 'opacity="0.55"' in bodies["unstated"], "unstated must be dim"
    assert "fill=\"none\"" not in bodies["audio"]
    assert "opacity" not in bodies["audio"]
    assert len(set(bodies.values())) == 3


@pytest.mark.parametrize("form", ["audio", "control", "unstated"])
def test_a_line_ends_in_the_arrowhead_its_arrival_asks_for(form: str):
    drawn = wire([(0, 0), (40, 0)], "#c792ea", arrival=form)
    assert f'marker-end="url(#arrow-{form}-c792ea)"' in drawn


def test_an_unmarked_line_claims_nothing():
    """The default must be the one that makes no claim."""
    from blocks_draw import ARROW_UNSTATED
    assert 'url(#arrow-unstated-' in wire([(0, 0), (40, 0)], "#c792ea")
    assert ARROW_UNSTATED == "unstated"
