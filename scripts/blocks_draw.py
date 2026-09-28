################################################################################
# blocks_draw.py — measure a box, then draw the same box.
#
# PURPOSE
#   ELK takes a width and a height and gives back coordinates. It cannot
#   measure text, so we must — and then draw exactly what we measured.
#
# THE ONE DEFECT THE LAYOUT INVARIANT CANNOT SEE
#   `elk_bridge.overlaps()` proves no edge crosses a box. It says NOTHING
#   about whether the text fits inside the box it was told the size of. If a
#   measurement comes out smaller than the rendering, the words spill out over
#   the very wires that invariant exists to keep clean — and the invariant
#   still passes, because ELK laid out a wrongly-sized rectangle perfectly.
#   Graphviz measured its own text; nothing does now. So:
#
#     `text_width()` IS THE ONLY FUNCTION HERE ALLOWED TO MEASURE TEXT, AND
#     `Box.svg()` IS THE ONLY PLACE ALLOWED TO DRAW ONE.
#
#   `Box.elk()` and `Box.svg()` both read `self.width` and `self.row_y(i)`.
#   There is no second path, and a change to one is a change to both.
#
#   Four defences, strongest first:
#     1. every `<text>` carries `textLength` — the browser FORCES the run to
#        the width the layout was computed from, so measurement and rendering
#        agree by construction whatever font actually resolves
#     2. the `<svg>` pins `font-family` to a metric-compatible trio and never
#        inherits the page's own
#     3. a `clipPath` per box, so even a catastrophic metric cannot put a
#        glyph outside its own rectangle
#     4. `tests/test_blocks_draw.py` asserts no box is narrower than its
#        widest row
#
# THE METRICS
#   `_ADVANCE` below is the Adobe Helvetica advance-width table, 1/1000 em,
#   codepoints 32..126, regular and bold. Read off the real fonts on this
#   machine 2026-08-12 rather than typed from a document, and cross-checked:
#   **Helvetica.ttc and Arial.ttf agree on all 95 codepoints, exactly** — zero
#   disagreements over 0.5/1000em — which is what makes the fallback chain in
#   `SVG_FONT` safe rather than hopeful. Menlo is uniformly 602/1000.
#
#   It is UNKERNED, so it over-estimates slightly on real text (worst measured
#   case ~1.9% on a realistic string). Over-estimating is the safe direction:
#   a box comes out a little roomy, never a little tight.
#
#   DO NOT let the SVG inherit the document font. `-apple-system` resolves to
#   SFNS, which measures ~7.9% NARROWER than this table — every box would be
#   visibly loose on a Mac and differently wrong on the Pi.
#
# NO HARDWARE, NO NETWORK, no dependency beyond the standard library.
################################################################################

import html
import itertools
import math
from dataclasses import dataclass, field

#: Metric-compatible, and measured to be so. Never the page's own font.
SVG_FONT = "Helvetica, Arial, 'Liberation Sans', sans-serif"
SVG_MONO = "Menlo, 'DejaVu Sans Mono', monospace"

#: 1/1000 em, codepoints 32..126. See the header for provenance.
_ADVANCE = {
    "regular": (
        278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333,
        278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278,
        584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278,
        500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944,
        667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556,
        278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500,
        278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584),
    "bold": (
        278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333,
        278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333,
        584, 584, 584, 611, 975, 722, 722, 722, 722, 667, 611, 778, 722, 278,
        556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944,
        667, 667, 611, 333, 278, 333, 584, 556, 333, 556, 611, 556, 611, 556,
        333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556,
        333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584),
}
_MONO_ADVANCE = 602

#: Anything outside 32..126 — an arrow, a middle dot, a musical sharp. The
#: table cannot speak for it, so assume the widest ordinary glyph rather than
#: the average: under-measuring is the failure that spills text.
_UNKNOWN = 1015


def text_width(text: str, size: float, *, bold: bool = False,
               mono: bool = False) -> float:
    """The ONLY text measurement in this project's diagram path. See header."""
    if mono:
        return len(text) * _MONO_ADVANCE * size / 1000.0
    table = _ADVANCE["bold" if bold else "regular"]
    total = 0
    for ch in text:
        code = ord(ch)
        total += table[code - 32] if 32 <= code <= 126 else _UNKNOWN
    return total * size / 1000.0


# --------------------------------------------------------------- geometry

#: EVERY type size here is a base times `SCALE`, so the whole diagram grows
#: from ONE number rather than from nine edits that can disagree. Raised to
#: 1.2 at the owner's request 2026-08-12 ("adjust base font size to be 120%
#: bigger"). Row heights, padding and glyphs scale with it — a bigger face in
#: a fixed row is text overlapping its neighbour.
SCALE = 1.2

#: The line under a box title — "middle C ⇒ F5", an oscillator type, a
#: formula's capture state. DOUBLED the same day, on the same request: it
#: carries real readings and was the least legible text on the page. That
#: makes it LARGER than the title above it, which is unusual and deliberate;
#: drop the `* 2` to bring it back under the title if that reads wrong.
NOTE_SIZE = 9.5 * 2 * SCALE

PAD_X, PAD_Y = 10.0 * SCALE, 8.0 * SCALE
TITLE_SIZE, ROW_SIZE = 12.5 * SCALE, 11.5 * SCALE
CHIP_SIZE = 10.0 * SCALE
TITLE_H = 22.0 * SCALE
ROW_H = 18.0 * SCALE
NOTE_H = NOTE_SIZE + 4.0
PORT_W = 8.0
RADIUS = 9.0            # the corner radius on every routed edge
GLYPH = 14.0 * SCALE    # a port glyph's drawn size, from a 16x16 logical box


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


# ------------------------------------------------------------------ glyphs

#: Ported from the removed `MatrixPortIcon.qml` (retrieve with
#: `git show e35dc0ba^:osmose/qt/qml/Osmose/MatrixPortIcon.qml`). Every glyph
#: is drawn into a 16x16 logical box; Canvas `moveTo`/`lineTo`/
#: `quadraticCurveTo` map 1:1 onto SVG `M`/`L`/`Q`.
#:
#: `loop` is the only conversion that is not transcription. Canvas
#: `arc(8, 8, 5, 0.6, 2*pi - 0.6)` in y-DOWN coordinates starts at
#: (8+5cos0.6, 8+5sin0.6) = (12.1267, 10.8232), ends at (12.1267, 5.1768) and
#: sweeps 5.0832 rad = 291.2 degrees. Over 180 -> large-arc-flag 1; canvas's
#: default increasing-angle direction is clockwise on screen -> sweep-flag 1.
#: Hence `A 5 5 0 1 1`.
_STROKE = "stroke-width=\"1.7\" fill=\"none\" stroke-linecap=\"round\" " \
          "stroke-linejoin=\"round\""


def _glyph_body(kind: str) -> str:
    base, _, variant = kind.partition("_")
    bias = -1.4 if variant == "left" else 1.4 if variant == "right" else 0.0
    b = bias
    if base == "in":
        return (f'<path d="M {3 + b} 4 L {9 + b} 8 L {3 + b} 12"/>'
                f'<path d="M {12 + b} 3 L {12 + b} 13"/>')
    if base == "out":
        return '<path d="M 4 3 L 4 13"/><path d="M 7 4 L 13 8 L 7 12"/>'
    if base == "freq":
        return '<path d="M 2 8 Q 4.5 3 8 8 Q 11.5 13 14 8"/>'
    if base == "band":
        return '<path d="M 3 12 L 3 7 Q 8 2 13 7 L 13 12"/>'
    if base == "pan":
        return ('<path d="M 3 11 L 13 11"/>'
                f'<circle cx="{8 + bias * 2.4}" cy="6.5" r="2.1" '
                'fill="currentColor" stroke="none"/>')
    if base == "mix":
        return '<path d="M 3 3 L 8 8 M 3 13 L 8 8 L 13 8"/>'
    if base == "loop":
        return ('<path d="M 12.13 10.82 A 5 5 0 1 1 12.13 5.18"/>'
                '<path d="M 9.53 9.42 L 12.13 10.82 L 11.13 13.42"/>')
    if base == "trigger":
        return '<path d="M 2 11 L 6 11 L 6 4 L 10 4 L 10 11 L 14 11"/>'
    if base == "multiply":
        return '<path d="M 4 4 L 12 12 M 12 4 L 4 12"/>'
    if base == "negate":
        return '<path d="M 3.5 8 L 12.5 8" stroke-width="2.4"/>'
    if base == "node":
        return '<circle cx="8" cy="8" r="3" fill="currentColor" stroke="none"/>'
    if base == "noise":
        return "".join(
            f'<circle cx="{x}" cy="{y}" r="1.15" fill="currentColor" '
            'stroke="none"/>'
            for x, y in ((4, 4), (11, 5), (7, 8), (3, 11), (12, 12), (8, 3)))
    if base == "bank":
        if variant == "a":
            return ('<circle cx="8" cy="8" r="4" fill="currentColor" '
                    'stroke="none"/>')
        if variant == "b":
            return ('<rect x="4" y="4" width="8" height="8" '
                    'fill="currentColor" stroke="none"/>')
        return ('<path d="M 8 3 L 13.5 12.5 L 2.5 12.5 Z" '
                'fill="currentColor" stroke="none"/>')
    if base == "slot":
        return ('<rect x="5" y="5" width="6" height="6" fill="none" '
                'opacity="0.55"/>')
    if base == "shape":
        return _SHAPE_BODIES.get(variant, "")
    return ""


# ------------------------------------------------------------ signal shapes
#
# What a shape generator PRODUCES, and what an axis's transfer function DOES
# — the same 16x16 box, the same stroke, so they read as one family with the
# port glyphs above rather than as a second vocabulary.
#
# THE VENDOR STATES EACH SHAPE'S OWN RANGE and the drawing honours it
# (`HakenMidi.h:1038-1052`): ramps are "0..1" and "1..0", pulse is "1 on, 0
# off", triangle is "0..1..0" — all UNIPOLAR, so they sit on the floor at
# y=13 and rise to y=3. Only two are bipolar and they are drawn about the
# midline y=8: `wSquare` ("square (1 then -1)") and `wSine` ("sine (-1..1)").
# Drawing a unipolar ramp centred, or a sine on the floor, would say
# something about the signal that the header contradicts.
#
# `shape_sine` IS THE `freq` PATH, deliberately — the same one-cycle curve,
# so the two can never drift apart, and it fixes this family's baseline,
# amplitude and margins for free.
#
# THE `Dn` PAIR CANNOT BE DRAWN FROM THE HEADER'S COMMENTS, which are a
# vendor copy-paste bug: `wGentleDn` (8) and `wSteepDn` (9) both read "S
# with gentle/steep START", word for word identical to the Up pair at 6 and
# 7. What actually distinguishes them is `ENDHI()` at `HakenMidi.h:1050` —
# true for `wRampUp`, `wGentleUp`, `wSteepUp`, i.e. exactly those END HIGH.
# So the Dn pair end low, and it is that macro, not the prose, that licenses
# drawing them falling.

_FLOOR, _PEAK, _MID = 13.0, 3.0, 8.0

_SHAPE_BODIES: dict[str, str] = {
    # ── the 13 shape-generator waveforms ────────────────────────────────
    # "ramp 0..1" / "ramp 1..0"
    "ramp_up": '<path d="M 2 13 L 14 3"/>',
    "ramp_dn": '<path d="M 2 3 L 14 13"/>',
    # "pulse (1 on, 0 off)" — high first
    "pulse": '<path d="M 2 13 L 2 3 L 8 3 L 8 13 L 14 13"/>',
    # "pulse at end" — the same gate, late
    "pulse_end": '<path d="M 2 13 L 8 13 L 8 3 L 14 3 L 14 13"/>',
    # "triangle (0..1..0)"
    "triangle": '<path d="M 2 13 L 8 3 L 14 13"/>',
    # "Hann (raised cosine)" — one smooth hump, floor to floor
    "hann": '<path d="M 2 13 Q 8 -1 14 13"/>',
    # the four S-curves. Up: floor to peak; Dn: peak to floor (ENDHI).
    # "gentle" leaves its start slowly, "steep" leaves it fast.
    "gentle_up": '<path d="M 2 13 Q 10 13 14 3"/>',
    "steep_up": '<path d="M 2 13 Q 6 3 14 3"/>',
    "gentle_dn": '<path d="M 2 3 Q 10 3 14 13"/>',
    "steep_dn": '<path d="M 2 3 Q 6 13 14 13"/>',
    # "square (1 then -1)" — BIPOLAR, about the midline
    "square": '<path d="M 2 8 L 2 4 L 8 4 L 8 12 L 14 12 L 14 8"/>',
    # "sine (-1..1)" — BIPOLAR. The `freq` path, verbatim.
    "sine": '<path d="M 2 8 Q 4.5 3 8 8 Q 11.5 13 14 8"/>',
    # "sample&hold" — held steps at unrelated levels
    "samphold": '<path d="M 2 11 L 6 11 L 6 5 L 9 5 L 9 13 L 12 13 '
                'L 12 7 L 14 7"/>',

    # ── the axis transfer functions ─────────────────────────────────────
    # These are mappings, not waveforms: input left to right, output low to
    # high, so a straight diagonal IS the identity and everything else is
    # read against it.
    "linear": '<path d="M 2 13 L 14 3"/>',
    # accelerating and decelerating
    "squared": '<path d="M 2 13 Q 10 13 14 3"/>',
    "sqroot": '<path d="M 2 13 Q 6 3 14 3"/>',
    # sigmoids, gentle and steep in the middle
    "gentle_s": '<path d="M 2 13 C 8 13 8 3 14 3"/>',
    "steep_s": '<path d="M 2 13 C 11 13 5 3 14 3"/>',
    # staircases
    "two_step": '<path d="M 2 13 L 8 13 L 8 8 L 14 8 L 14 3"/>',
    "three_step": '<path d="M 2 13 L 6 13 L 6 9 L 10 9 L 10 5 L 14 5"/>',
    # octaves and kHz — both exponential in what they map onto, drawn as a
    # rising curve with the axis marked, not as a plain diagonal
    "octaves": '<path d="M 2 13 Q 11 13 14 3"/><path d="M 2 13 L 14 13"/>',
    "khz": '<path d="M 2 13 Q 11 13 14 3"/><path d="M 2 13 L 2 3"/>',
    # "off" — the term is mapped to nothing. A flat line on the floor, which
    # is what it does, rather than an empty box, which says nothing.
    "off": '<path d="M 2 13 L 14 13"/>',
    # the user-drawn curve. Deliberately a squiggle: the shape is whatever
    # somebody drew and this project has never read it.
    "graph": '<path d="M 2 12 Q 5 4 8 9 Q 11 14 14 4"/>',
}

#: Every kind `matrix_modules.py` can hand us, plus the signal shapes — so a
#: test can walk them all. A kind absent from here is a kind nothing renders
#: a check for.
GLYPH_KINDS = ("in", "in_left", "in_right", "out", "freq", "band",
               "pan_left", "pan_right", "pan_center", "mix", "loop",
               "trigger", "multiply", "negate", "node", "noise",
               "bank_a", "bank_b", "bank_c", "slot",
               *(f"shape_{name}" for name in _SHAPE_BODIES))

#: The two the header calls bipolar, drawn about the midline. Named here so
#: a test can assert the other eleven stay on the floor.
BIPOLAR_SHAPES = ("shape_square", "shape_sine")


def glyph(kind: str, x: float, y: float, tint: str,
          size: float = GLYPH) -> str:
    """One port glyph, placed. `currentColor` carries the tint into the
    filled shapes so a glyph never needs a second colour vocabulary — the
    monochrome-per-section rule the QML kept."""
    body = _glyph_body(kind)
    if not body:
        return ""
    scale = size / 16.0
    return (f'<g transform="translate({x:.2f},{y:.2f}) scale({scale:.4f})" '
            f'color="{tint}" stroke="{tint}" {_STROKE}>{body}</g>')


# ----------------------------------------------------------- rounded edges

def rounded_path(points: list[tuple[float, float]],
                 radius: float = RADIUS) -> str:
    """An orthogonal polyline as a path with rounded corners.

    Three things matter, and each was got wrong first:

    DEDUPE FIRST, INCLUDING COLLINEAR POINTS. ELK emits zero-length segments;
    a unit vector over one divides by zero. And a "corner" whose two segments
    are parallel is not a corner — filleting it bulges the curve off what
    should be a straight line.

    CLAMP TO HALF OF *EACH* NEIGHBOUR, not to the whole segment. Two adjacent
    corners share the segment between them, so each may consume at most half
    of it; they can then meet exactly and never cross. Clamping to the full
    length lets a short segment fold the path back on itself.

    `Q` WITH THE CORNER AS THE CONTROL POINT, not `A`. The quadratic is
    tangent to both segments at the points it joins them, which is the whole
    visual requirement, and it needs no large-arc/sweep reasoning — which is
    where hand-rolled orthogonal rounding usually goes wrong.
    """
    pts = _clean(points)
    if len(pts) < 2:
        return ""
    if len(pts) == 2:
        return (f"M {pts[0][0]:.2f} {pts[0][1]:.2f} "
                f"L {pts[1][0]:.2f} {pts[1][1]:.2f}")
    out = [f"M {pts[0][0]:.2f} {pts[0][1]:.2f}"]
    for prev, corner, nxt in zip(pts, pts[1:], pts[2:], strict=False):
        len_in = math.dist(prev, corner)
        len_out = math.dist(corner, nxt)
        r = min(radius, len_in / 2.0, len_out / 2.0)
        if r < 0.5:                       # no room for a fillet worth drawing
            out.append(f"L {corner[0]:.2f} {corner[1]:.2f}")
            continue
        enter = _towards(corner, prev, r)
        leave = _towards(corner, nxt, r)
        out.append(f"L {enter[0]:.2f} {enter[1]:.2f}")
        out.append(f"Q {corner[0]:.2f} {corner[1]:.2f} "
                   f"{leave[0]:.2f} {leave[1]:.2f}")
    out.append(f"L {pts[-1][0]:.2f} {pts[-1][1]:.2f}")
    return " ".join(out)


def _clean(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for p in points:
        if not pts or math.dist(pts[-1], p) > 0.01:
            pts.append(p)
    out = pts[:1]
    for a, b, c in zip(pts, pts[1:], pts[2:], strict=False):
        cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(cross) > 0.01:
            out.append(b)
    if len(pts) > 1:
        out.append(pts[-1])
    return out


#: How far back from the arrowhead a label sits, before its own width is
#: taken off. Enough to clear the marker (9px) and the destination's port
#: dot without drifting so far back that the label stops belonging to the
#: end it names.
LABEL_SETBACK = 16.0


def label_anchor(points: list[tuple[float, float]], width: float,
                 size: float, extra: float = 0.0,
                 rank: int = 0) -> tuple[float, float]:
    """Where a line's label goes: just short of the END it arrives at.

    At the MIDPOINT — where this used to put them — a label on a line that
    runs 7,000px across the page names a line the reader cannot follow to
    either end without losing it. Against the destination, the label answers
    the question actually being asked: *what is arriving here?*

    Walks BACKWARDS along the polyline rather than using the last segment
    alone, because ELK's last segment is often the short stub into the port
    and there is no room on it. The label is right-aligned to end at the
    anchor, so it reads into the arrowhead rather than through it.

    `extra` pushes it further back still, and is what stops labels stacking:
    SEVERAL CORDS CAN LAND ON ONE SOCKET — four arrive at `sg1.sg_rate_51`
    on `presets/30-000.json` — and with the same setback each their labels
    sit exactly on top of each other. Measured before this existed: all 37
    colliding label pairs on that preset shared a destination port, and NO
    amount of padding between boxes moved the number, because the crowding
    was never between layers. `blocks_scene` walks each port's arrivals and
    hands the second one the first's width, and so on.

    ...but only as far as the LINE ALLOWS. A short cord has nowhere to put
    the third label queued on it, and walking past the start lands the
    label on the SOURCE box — which is how a first attempt at this turned
    one label-over-a-box into four. When the queue does not fit, the label
    falls back to the base setback and steps DOWN by `rank` instead, which
    is space the line does not have to own.
    """
    if len(points) < 2:
        return (points[0][0] - width, points[0][1] - 5.0) if points else (0, 0)

    usable = sum(math.dist(a, b) for a, b in itertools.pairwise(points))
    want = LABEL_SETBACK + width + extra
    drop = 0.0
    if want > usable - LABEL_SETBACK:
        want = LABEL_SETBACK + width
        drop = rank * (size * 1.25)
    travelled = 0.0
    anchor = points[0]
    for far, near in zip(reversed(points), reversed(points[:-1]), strict=True):
        leg = math.dist(near, far)
        if travelled + leg >= want:
            anchor = _towards(far, near, want - travelled)
            break
        travelled += leg
        anchor = near

    end = points[-1]
    vertical = abs(end[0] - points[-2][0]) < abs(end[1] - points[-2][1])
    if vertical:
        # Beside the line, not across it.
        return (anchor[0] + 6.0 + drop, anchor[1])
    return (anchor[0], anchor[1] - 5.0 - size * 0.15 - drop)


def _towards(origin: tuple[float, float], target: tuple[float, float],
             distance: float) -> tuple[float, float]:
    dx, dy = target[0] - origin[0], target[1] - origin[1]
    length = math.hypot(dx, dy) or 1.0
    return (origin[0] + dx / length * distance,
            origin[1] + dy / length * distance)


# ------------------------------------------------------------ the three kinds

#: From the v3 MODULES grammar (`git show 2540c3d^:docs/superpowers/specs/
#: 2026-08-07-matrix-v3-modular-rework-design.md`, §2): three kinds of line,
#: told apart on PATTERN and TERMINAL, never on hue — because hue is spent
#: saying what the line CARRIES.
#:
#: EVERY kind ends in a small arrowhead as of 2026-08-12, at the owner's
#: request. Direction is the one thing an open ring could not say, and on a
#: page where a line can run most of 9,000px "which end is the destination"
#: is not answerable from the boxes alone — both ends are boxes.
#:
#: The grammar survives it: `pattern` still separates the three kinds, and
#: chain and thread keep their open ring, drawn just BEHIND the arrow rather
#: than in place of it (`marker-end` takes one marker, so the ring is drawn
#: as its own circle at a setback). Chain keeps its ⟲ as well.
LINE_KINDS = {
    "cable":  {"dash": None,  "width": 2.0, "ring": False},
    "chain":  {"dash": "6 4", "width": 1.8, "ring": True},
    "thread": {"dash": "2 4", "width": 1.5, "ring": True},
}

#: How far back from the arrow tip the open ring sits, along the last
#: segment. Clear of the arrowhead, close enough to read as one terminal.
RING_SETBACK = 11.0

#: The invisible stroke that makes a line clickable. Wide enough to hit with
#: a mouse, narrow enough that two lines a lane apart are still separable.
HIT_WIDTH = 13.0


#: The arrowhead's own size, in user units. SMALL deliberately: one sits at
#: the end of every line, and at 609 diagrams a heavy head reads as a blob
#: where the wire meets its socket rather than as a direction.
ARROW_W, ARROW_H = 7.0, 5.6


#: The three arrowheads, and what the fill is being spent on.
#:
#: THIS IS AN INFERENCE AND THE PAGE SAYS SO. `docs/EAGANMATRIX_AS_MODULAR.md`
#: §9 is explicit that the engine has NO audio/CV wall — "noise can set a
#: reverb time; an SG can be an oscillator" — and that a UI partitioning
#: "audio" from "modulation" invents a wall the machine does not have. Drawn
#: anyway at the owner's decision, in the one form the vendor's own
#: counterexample survives: the mark is keyed on the DESTINATION, never on
#: the line. The same noise row therefore arrives `audio` at a filter's
#: input, `control` at a shape generator's rate, and `control` at its
#: trigger — three honest marks, one source, and no claim that the signal
#: itself has a type.
#:
#:   audio    solid head   the destination's own vendor note documents it
#:                         as carrying audio
#:   control  hollow head  the note documents a control role
#:   unstated dim head     the header stops speaking (bank columns 2-8),
#:                         so the mark stops too — 0.55, the same opacity
#:                         `slot` already uses to say nothing
ARROW_AUDIO, ARROW_CONTROL, ARROW_UNSTATED = "audio", "control", "unstated"
ARROW_FORMS = (ARROW_AUDIO, ARROW_CONTROL, ARROW_UNSTATED)

#: `slot`'s own "say nothing" opacity, reused rather than re-chosen.
UNSTATED_ALPHA = 0.55


def markers(hues: set[str]) -> str:
    """Three small arrowheads per hue actually used — see `ARROW_FORMS`.

    NOT `context-stroke`: that is SVG 2 and Safari only gained it in 16.4.
    A marker per hue is a few dozen tiny defs, works everywhere, and makes it
    impossible for a terminal to disagree with the line it ends.
    """
    tip = f"M0,0 L{ARROW_W},{ARROW_H / 2} L0,{ARROW_H} z"
    out = []
    for hue in sorted(hues):
        key = hue.lstrip("#")
        for form in ARROW_FORMS:
            if form == ARROW_CONTROL:
                body = (f'<path d="{tip}" fill="none" stroke="{hue}" '
                        f'stroke-width="1.4" stroke-linejoin="round"/>')
            elif form == ARROW_UNSTATED:
                body = (f'<path d="{tip}" fill="{hue}" '
                        f'opacity="{UNSTATED_ALPHA}"/>')
            else:
                body = f'<path d="{tip}" fill="{hue}"/>'
            out.append(
                f'<marker id="arrow-{form}-{key}" markerWidth="{ARROW_W}" '
                f'markerHeight="{ARROW_H}" refX="{ARROW_W}" '
                f'refY="{ARROW_H / 2}" orient="auto" '
                f'markerUnits="userSpaceOnUse">{body}</marker>')
    return "".join(out)


def wire(points: list[tuple[float, float]], hue: str, *, kind: str = "cable",
         edge_id: str = "", source: str = "", target: str = "",
         label: str = "", label_at: tuple[float, float] | None = None,
         arrival: str = ARROW_UNSTATED, muted: bool = False) -> str:
    """One drawn connection: the path, its terminal, and any label.

    `data-edge`/`data-from`/`data-to` are what the page's hover and
    click-to-isolate read; they are stamped here so the interaction layer
    needs no second source of truth about the graph.
    """
    spec = LINE_KINDS[kind]
    d = rounded_path(points)
    if not d:
        return ""
    key = hue.lstrip("#")
    dash = spec["dash"]
    attrs = [f'd="{d}"', 'fill="none"', f'stroke="{hue}"',
             f'stroke-width="{spec["width"]}"', 'stroke-linecap="round"',
             'stroke-linejoin="round"',
             f'marker-end="url(#arrow-{arrival}-{key})"']
    if muted:
        # A muted cord is still a cord — drawn, and drawn as not sounding.
        attrs += ['stroke-dasharray="3 5"', 'opacity="0.4"']
    elif dash:
        attrs.append(f'stroke-dasharray="{dash}"')
    # A transparent fat stroke UNDER the visible one, purely to be clicked.
    # A 1.5px dotted thread is a 1.5px target: `pointer-events` on a path
    # with `fill="none"` only hits the stroke itself, so without this a line
    # is essentially unclickable and the click falls through to the
    # background, which CLEARS the selection — the exact opposite of what
    # was asked for.
    body = (f'<path d="{d}" fill="none" stroke="transparent" '
            f'stroke-width="{HIT_WIDTH}" stroke-linecap="round" '
            f'stroke-linejoin="round" pointer-events="stroke"/>'
            f"<path {' '.join(attrs)}/>")
    if spec["ring"]:
        # Behind the arrow, not instead of it — `marker-end` takes exactly
        # one marker, so the ring is drawn as its own circle at a setback
        # along the last segment. That keeps the v3 grammar's terminal while
        # the arrow answers which end is the destination.
        at = _towards(points[-1], points[-2], RING_SETBACK)
        body += (f'<circle cx="{at[0]:.2f}" cy="{at[1]:.2f}" r="2.8" '
                 f'fill="#0d1117" stroke="{hue}" stroke-width="1.5"/>')
    if kind == "chain":
        end = points[-1]
        body += (f'<text x="{end[0] - 16:.2f}" y="{end[1] - 7:.2f}" '
                 f'fill="{hue}" font-size="10" '
                 f'font-family="{SVG_FONT}">⟲</text>')
    if label and label_at:
        # WHERE it goes is the scene's decision, not this function's: only
        # the scene knows where the boxes are, and a label's one hard
        # constraint is not landing on one. See `blocks_scene.to_svg`.
        size = 9.5 * SCALE
        width = text_width(label, size)
        at = label_at
        # Drawn TWICE: once as a fat dark stroke, once as the fill. That
        # halo is what lets a label sit on top of the lines it describes
        # without needing the router to reserve a clear lane for it — which
        # ELK will not do, and which would cost far more space than this.
        common = (f'x="{at[0]:.2f}" y="{at[1]:.2f}" '
                  f'font-size="{size:.2f}" font-family="{SVG_FONT}" '
                  f'textLength="{width:.2f}" lengthAdjust="spacing"')
        body += (f'<text {common} fill="none" stroke="#0d1117" '
                 f'stroke-width="3.5" stroke-linejoin="round">'
                 f"{esc(label)}</text>"
                 f'<text {common} fill="{hue}">{esc(label)}</text>')
    return (f'<g class="edge" data-edge="{esc(edge_id)}" '
            f'data-from="{esc(source)}" data-to="{esc(target)}">{body}</g>')


# --------------------------------------------------------------- Row and Box

@dataclass
class Chip:
    """A value pill inside a row — the coloured swatch a cord's value wears."""
    text: str
    fill: str
    ink: str = "#0d1117"
    struck: bool = False        # a muted cord's value, drawn and struck out

    @property
    def width(self) -> float:
        return text_width(self.text, CHIP_SIZE, bold=True) + 12.0 * SCALE


@dataclass
class Row:
    """One line inside a box. A row with a `port` is a socket an edge may
    attach to; the port's y is `Box.row_y(i)`, and ELK is handed exactly
    that."""
    text: str = ""
    port: str | None = None
    side: str = "WEST"          # WEST = an input socket, EAST = an output
    icon: str = ""              # a `GLYPH_KINDS` kind, or ""
    bold: bool = False
    mono: bool = False
    colour: str = "#dbe2ea"
    size: float = ROW_SIZE
    chips: list[Chip] = field(default_factory=list)
    dim: bool = False

    @property
    def width(self) -> float:
        w = text_width(self.text, self.size, bold=self.bold, mono=self.mono)
        if self.icon:
            w += GLYPH + 5.0 * SCALE
        if self.chips:
            w += sum(c.width + 4.0 * SCALE for c in self.chips) + 6.0 * SCALE
        return w


@dataclass
class Box:
    """A drawn rectangle that knows its own size and its own SVG.

    `elk()` and `svg()` both read `width` and `row_y(i)`. That is the whole
    guarantee that what was laid out is what is drawn — see this module's
    header.
    """
    id: str
    title: str
    rows: list[Row] = field(default_factory=list)
    accent: str = "#4c97ff"
    fill: str = "#161d2b"
    dashed: bool = False
    note: str = ""              # a second line under the title
    #: The note is usually a quiet reading. It turns RED when it reports a
    #: GAP — an incomplete capture — because that is the one case a reader
    #: must not skim past.
    note_colour: str = "#8b98a9"

    @property
    def width(self) -> float:
        widest = text_width(self.title, TITLE_SIZE, bold=True)
        if self.note:
            widest = max(widest, text_width(self.note, NOTE_SIZE))
        for row in self.rows:
            widest = max(widest, row.width)
        return round(widest + 2 * PAD_X + 2 * PORT_W, 2)

    @property
    def height(self) -> float:
        head = TITLE_H + (NOTE_H if self.note else 0.0)
        return round(head + ROW_H * len(self.rows) + 2 * PAD_Y, 2)

    def row_y(self, index: int) -> float:
        """The vertical centre of row `index`, in the box's own frame."""
        head = TITLE_H + (NOTE_H if self.note else 0.0)
        return PAD_Y + head + ROW_H * index + ROW_H / 2.0

    # --------------------------------------------------------------- to ELK

    def elk(self, port_constraints: str, **layout) -> dict:
        options = {"elk.portConstraints": port_constraints}
        options.update(layout)
        ports = []
        for i, row in enumerate(self.rows):
            if not row.port:
                continue
            east = row.side == "EAST"
            ports.append({
                "id": f"{self.id}.{row.port}",
                "width": PORT_W, "height": PORT_W,
                "x": self.width - PORT_W if east else 0.0,
                "y": self.row_y(i) - PORT_W / 2.0,
                "layoutOptions": {"elk.port.side": row.side,
                                  "elk.port.index": str(i)},
            })
        node = {"id": self.id, "width": self.width, "height": self.height,
                "layoutOptions": options}
        if ports:
            node["ports"] = ports
        return node

    def port_offset(self, port: str) -> tuple[float, float]:
        """Where a named port sits inside this box — for drawing, since ELK
        is told the same numbers."""
        for i, row in enumerate(self.rows):
            if row.port == port:
                x = self.width if row.side == "EAST" else 0.0
                return (x, self.row_y(i))
        return (0.0, self.height / 2.0)

    # --------------------------------------------------------------- to SVG

    def svg(self, x: float, y: float, container: str = "") -> str:
        """`container` is stamped as `data-in`, which is what lets clicking a
        region light everything inside it — the page's script has no other
        way to know which boxes a container holds."""
        clip = f"clip-{self.id}"
        parts = [
            (f'<clipPath id="{clip}"><rect x="{x:.2f}" y="{y:.2f}" '
             f'width="{self.width:.2f}" height="{self.height:.2f}" rx="6"/>'
             "</clipPath>"),
            (f'<rect x="{x:.2f}" y="{y:.2f}" width="{self.width:.2f}" '
             f'height="{self.height:.2f}" rx="6" fill="{self.fill}" '
             f'stroke="{self.accent}" stroke-width="1.6"'
             + (' stroke-dasharray="5 4"' if self.dashed else "") + "/>"),
        ]
        inner = [self._title_svg(x, y)]
        if self.note:
            inner.append(self._text(
                x + PAD_X + PORT_W, y + PAD_Y + TITLE_H + NOTE_SIZE * 0.82,
                self.note, NOTE_SIZE, self.note_colour))
        for i, row in enumerate(self.rows):
            inner.append(self._row_svg(x, y, i, row))
        parts.append(f'<g clip-path="url(#{clip})">{"".join(inner)}</g>')
        held = f' data-in="{esc(container)}"' if container else ""
        return (f'<g class="box" data-node="{esc(self.id)}"{held}>'
                + "".join(parts) + "</g>")

    def _title_svg(self, x: float, y: float) -> str:
        return self._text(x + PAD_X + PORT_W, y + PAD_Y + TITLE_SIZE,
                          self.title, TITLE_SIZE, self.accent, bold=True)

    def _row_svg(self, x: float, y: float, index: int, row: Row) -> str:
        cy = y + self.row_y(index)
        cursor = x + PAD_X + PORT_W
        out = []
        if row.port:
            px = x + self.width - PORT_W / 2.0 if row.side == "EAST" \
                else x + PORT_W / 2.0
            out.append(f'<circle cx="{px:.2f}" cy="{cy:.2f}" r="3.2" '
                       f'fill="{self.accent}"/>')
        if row.icon:
            out.append(glyph(row.icon, cursor, cy - GLYPH / 2.0,
                             self.accent))
            cursor += GLYPH + 5.0 * SCALE
        if row.text:
            out.append(self._text(cursor, cy + row.size * 0.35, row.text,
                                  row.size, row.colour, bold=row.bold,
                                  mono=row.mono, dim=row.dim))
            cursor += text_width(row.text, row.size, bold=row.bold,
                                 mono=row.mono) + 6.0 * SCALE
        for chip in row.chips:
            out.append(self._chip_svg(cursor, cy, chip))
            cursor += chip.width + 4.0 * SCALE
        return "".join(out)

    def _chip_svg(self, x: float, cy: float, chip: Chip) -> str:
        w = chip.width
        h = 14.0 * SCALE
        body = (f'<rect x="{x:.2f}" y="{cy - h / 2:.2f}" width="{w:.2f}" '
                f'height="{h:.2f}" rx="3" fill="{chip.fill}"/>'
                + self._text(x + 6.0 * SCALE, cy + CHIP_SIZE * 0.35,
                             chip.text, CHIP_SIZE, chip.ink, bold=True))
        if chip.struck:
            body += (f'<line x1="{x + 3:.2f}" y1="{cy:.2f}" '
                     f'x2="{x + w - 3:.2f}" y2="{cy:.2f}" '
                     f'stroke="{chip.ink}" stroke-width="1.2" '
                     'opacity="0.8"/>')
        return body

    @staticmethod
    def _text(x: float, y: float, text: str, size: float, colour: str, *,
              bold: bool = False, mono: bool = False,
              dim: bool = False) -> str:
        """`textLength` on EVERY run. That is what makes the browser render
        the exact width this module measured, whatever font it resolves —
        see the header."""
        width = text_width(text, size, bold=bold, mono=mono)
        family = SVG_MONO if mono else SVG_FONT
        attrs = [f'x="{x:.2f}"', f'y="{y:.2f}"', f'fill="{colour}"',
                 f'font-size="{size}"', f'font-family="{family}"',
                 f'textLength="{width:.2f}"', "lengthAdjust=\"spacing\""]
        if bold:
            attrs.append('font-weight="600"')
        if dim:
            attrs.append('opacity="0.55"')
        return f"<text {' '.join(attrs)}>{esc(text)}</text>"


#: How strongly a container's own hue tints the ground behind it. LOW on
#: purpose: the boxes inside carry their own fills and their own accents, so
#: a wash strong enough to be obvious is a wash that fights every one of
#: them. This is a GROUPING cue, not a colour in its own right.
CONTAINER_WASH = 0.085


def container_svg(cid: str, label: str, x: float, y: float, w: float,
                  h: float, hue: str) -> str:
    """A container: a shaded, labelled frame around the boxes it groups.

    Shaded at the owner's request 2026-08-12 — an outline alone did not read
    as one thing at the width these diagrams reach (7,000px is ordinary), and
    the whole point of the containers is that the physical inputs and the
    output are each ONE thing.
    """
    return (f'<g class="container" data-node="{esc(cid)}">'
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" '
            f'height="{h:.2f}" rx="12" fill="{hue}" '
            f'fill-opacity="{CONTAINER_WASH}" stroke="{hue}" '
            f'stroke-width="1.4" stroke-opacity="0.55"/>'
            + Box._text(x + 16 * SCALE, y + 19 * SCALE, label,
                        12.0 * SCALE, hue, bold=True)
            + "</g>")


def used_hues(*groups) -> set[str]:
    """Every hue any drawn line uses, so `markers()` emits exactly those."""
    return {h for h in itertools.chain(*groups) if h}
