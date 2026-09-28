################################################################################
# blocks_scene.py — one preset as a graph of boxes, containers and wires.
#
# PURPOSE
#   The MODEL half of `gen_preset_blocks.py`: what boxes exist, what ports
#   they carry, which container each sits in, and what connects to what.
#   `blocks_draw.py` knows how to draw a box; `elk_bridge.py` knows how to
#   place one; this knows what the preset actually SAYS.
#
# THE HIERARCHY, and why it is the shape it is
#   Five containers, left to right, each pinned by an ELK layer constraint:
#
#     PLAY    the PHYSICAL controls — the keyboard's four axes, the pitch
#             strip, the six macro knobs, the mod slider and the pedal jack.
#             Pinned FIRST. This is the owner's own brief: "consolidation of
#             the 'physical' inputs and outputs is the goal".
#     CV      the shape generators and the formula rack — everything that
#             makes a control signal without making a sound.
#     VOICE   the five Osc/Filter slots, the three banks, the noise source
#             and the four Direct rails: where audio happens, per voice.
#     MASTER  the global chain, once for the whole instrument.
#     OUT     the L/R pair, pinned LAST. One box, gathering what leaves.
#
#   Flow stays left to right. The containers are the point, not the axis —
#   again the owner's call, given the choice.
#
# EVERY PORT ID CONTAINS AN UNDERSCORE, deliberately
#   graphviz compass points (`n ne e se s sw w nw c _`) are all one or two
#   lowercase characters and none contains an underscore, so a port named
#   `ax_w` can never be mistaken for one. The old graphviz source had a port
#   literally called `w` on the touch node beside compass points also written
#   `w`, and `splines=ortho` discarded the lot. ELK has no compass points at
#   all, but the naming rule costs nothing and the confusion cost a day.
#
# NO HARDWARE, NO NETWORK.
################################################################################

import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from blocks_draw import (
    ARROW_AUDIO,
    ARROW_CONTROL,
    ARROW_UNSTATED,
    SCALE,
    Box,
    Chip,
    container_svg,
    label_anchor,
    text_width,
    wire,
)
from elk_bridge import ELK_ROOT, PORT_CONSTRAINTS, absolutise, edge_segments

from osmose.core import patch_points as PP
from osmose.wire import haken as HK
from osmose.wire import matrix_names as MN
from osmose.wire.dump import Dump

# ------------------------------------------------------------------ palette
# The DOCUMENT vocabulary, not the panel's. `docs/superpowers/specs/sketches/
# eaganmatrix-signal-flow.html` established these for diagrams on a #0d1117
# page, and the 24 rendered PNGs under docs/images/eaganmatrix/ already use
# them. `Theme.qml`'s OKLCH palette is the PANEL's, tuned for a #090705
# chassis, and mixing the two is how a document stops matching its own
# figures.
AUDIO, CV_HUE, BUS, FEEDBACK = "#e8b64c", "#5cc8ff", "#8ce99a", "#ff7a6e"
FORMULA_HUE, INK, DIM, FAINT = "#c792ea", "#dbe2ea", "#8b98a9", "#5c6879"
PANEL, PANEL_HI, LINE = "#161b22", "#1c2330", "#2d3646"
KEYS = ("i", "ii", "iii", "iv", "v", "vi")

#: Clear space between two labels queued on one socket.
LABEL_GAP = 9.0

#: One hue per formula, so a cord and the face it comes from agree on sight.
#:
#: This was a hand-picked list of TWELVE, which is fine until a preset uses
#: more than twelve formulas — and the median preset in this library uses
#: eighteen, the worst twenty-two. Formulas A and M then wore the same
#: colour, which is precisely the confusion the colour exists to prevent.
#: Generated now, so all 44 selectors are distinct: same ramp as the
#: sources, LIFTED in lightness so a formula's line reads as a family
#: against them rather than as one more source.
FORMULA_RAMP_L, FORMULA_RAMP_S = 0.78, 0.72


# ------------------------------------------------- a colour per SOURCE
#
# HUE SAYS WHERE A LINE COMES FROM. The v3 MODULES grammar already made the
# split this depends on: the KIND of a line is told by its pattern and its
# terminal (solid cable / dashed chain / dotted thread), never by colour —
# which leaves hue free to carry identity.
#
# It was spent on CATEGORY instead until 2026-08-12, so every module-to-
# module cord on the page was the same amber and every thread the same blue.
# On a preset with eighty cords that is a picture you cannot trace: the
# owner's words were "too many of same color to trace complexity". A category
# is already legible from the boxes at either end; which of twenty sources a
# line left is not legible from anything else.
#
# GENERATED, not picked, so "add to the palette as needed" needs no edit: the
# ramp is even in hue and constant in lightness and chroma, and the golden
# angle keeps neighbours far apart whatever the count. Lightness and
# saturation are fixed at values that hold up on the #0d1117 page — bright
# enough to read as a wire, not so bright that forty of them glare.

_RAMP_L, _RAMP_S = 0.70, 0.62
_GOLDEN_ANGLE = 137.507764


def _hsl_hex(hue_deg: float, sat: float, light: float) -> str:
    import colorsys
    r, g, b = colorsys.hls_to_rgb((hue_deg % 360) / 360.0, light, sat)
    return f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"


def ramp_colour(index: int) -> str:
    """The `index`-th source colour. Stable, unbounded, evenly spread."""
    return _hsl_hex(index * _GOLDEN_ANGLE, _RAMP_S, _RAMP_L)

#: The container frames.
CONTAINER_HUE = {"play": CV_HUE, "cv": FORMULA_HUE, "voice": AUDIO,
                 "master": "#2ca9a9", "out": BUS}

#: `SECTION_CATEGORY` is `matrix_modules`' join from a ribbon section to a
#: Theme category; this maps that category onto the DOCUMENT palette, so a
#: module box wears the hue of what it does.
CATEGORY_HUE = {"level": BUS, "mix": "#2ca9a9", "filter": "#ff6680",
                "tone": AUDIO, "time": CV_HUE}

#: Ids 12-17 are macros i..vi as plain CC — `macro_address` refuses n < 7,
#: and the six front-panel macros are CC 12-17 (CLAUDE.md).
PEDAL_TO_MACRO = {12: 1, 13: 2, 14: 3, 15: 4, 16: 5, 17: 6}

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def note_name(nn: int) -> str:
    return f"{NOTE_NAMES[nn % 12]}{nn // 12 - 1}"


def formula_letter(sel: int) -> str:
    if 1 <= sel <= 22:
        return chr(ord("A") + sel - 1)
    if 23 <= sel <= 44:
        return chr(ord("A") + sel - 23) + "′"
    return f"#{sel}"


def fcolour(sel: int) -> str:
    """Formula `sel`'s own colour — its face, its swatch and its cords.

    Offset by half a golden angle from the source ramp so a formula's line
    is unlikely to land on the same hue as some module's, and lifted in
    lightness so the two families read apart even when they do.
    """
    return _hsl_hex((sel - 1) * _GOLDEN_ANGLE + _GOLDEN_ANGLE / 2,
                    FORMULA_RAMP_S, FORMULA_RAMP_L)


def macro_labels(dump: Dump) -> dict[str, str]:
    """The preset's own names for its six knobs, off the control text."""
    names: dict[str, str] = {}
    for line in dump.macro_names or []:
        if "=" in line and not line.startswith(("A=", "C=")):
            for part in line.split():
                if "=" in part:
                    key, value = part.split("=", 1)
                    names[key] = value.split("_")[0]
    return names


def macro_name(names: dict[str, str], n: int) -> str:
    """`MN.macro_label` gives i..vi / m7..m90; this adds the preset's own
    word for the six that have one."""
    label = MN.macro_label(n)
    own = names.get(label)
    return f"macro {label} ({own})" if own else f"macro {label}"


# ------------------------------------------------------------------- scene

@dataclass
class Wire:
    """One connection, in model terms. `hue` says what it CARRIES; `kind`
    says what sort of relation it is, by dash pattern and terminal."""
    source: str                 # "boxid.portid"
    target: str
    hue: str
    kind: str = "cable"
    label: str = ""
    muted: bool = False
    count: int = 1              # merged duplicates: ×2, ×3
    #: The port this line left BEFORE `_spread_fan_outs` gave it a jack of
    #: its own. That split is what stops N cords sharing one origin point,
    #: but it also erases which rail or which axis they came from — and that
    #: is exactly what the colour should key on. Twenty cords off Direct 1
    #: want ONE colour between them, not twenty and not the same colour as
    #: Multiply's.
    origin: str = ""
    #: What the vendor's note says arrives at this line's DESTINATION —
    #: `blocks_draw.ARROW_FORMS`. Inferred, and the page says so.
    arrival: str = ARROW_UNSTATED


@dataclass
class Scene:
    boxes: dict[str, Box] = field(default_factory=dict)
    #: container id -> (label, [box ids], layer constraint or "")
    containers: dict[str, tuple[str, list[str], str]] = field(
        default_factory=dict)
    wires: list[Wire] = field(default_factory=list)
    footnotes: list[str] = field(default_factory=list)

    def add(self, box: Box, container: str) -> Box:
        self.boxes[box.id] = box
        self.containers[container][1].append(box.id)
        return box

    def link(self, w: Wire) -> None:
        self.wires.append(w)

    # ------------------------------------------------------------- to ELK

    def to_elk(self) -> dict:
        children = []
        for cid, (_label, members, constraint) in self.containers.items():
            if not members:
                continue
            options = {"elk.algorithm": "layered", "elk.direction": "RIGHT",
                       "elk.padding": "[top=34,left=16,bottom=16,right=16]"}
            if constraint:
                options["elk.layered.layering.layerConstraint"] = constraint
            children.append({
                "id": cid, "layoutOptions": options,
                "children": [self.boxes[b].elk(PORT_CONSTRAINTS)
                             for b in members]})
        seen: set[str] = set()
        edges = []
        for i, w in enumerate(self.wires):
            key = f"{w.source}->{w.target}"
            if key in seen:
                continue
            seen.add(key)
            edge = {"id": f"w{i}", "sources": [w.source],
                    "targets": [w.target]}
            if w.label:
                edge["labels"] = [{"text": w.label,
                                   "width": 7.0 * len(w.label) + 4,
                                   "height": 12}]
            edges.append(edge)
        return {"id": "root", "layoutOptions": dict(ELK_ROOT),
                "children": children, "edges": edges}

    # ------------------------------------------------------------- to SVG

    def to_svg(self, laid: dict) -> tuple[str, float, float]:
        origins, leaves = absolutise(laid)
        by_id = {b["id"]: b for b in leaves}

        parts = []
        for cid, (label, members, _c) in self.containers.items():
            if not members:
                continue
            node = _find(laid, cid)
            if not node:
                continue
            ox, oy = origins[cid]
            parts.append(container_svg(cid, label, ox, oy,
                                       node.get("width", 0),
                                       node.get("height", 0),
                                       CONTAINER_HUE.get(cid, DIM)))
        member_of = {b: cid for cid, (_l, members, _c) in
                     self.containers.items() for b in members}
        for bid, box in self.boxes.items():
            if bid in by_id:
                parts.append(box.svg(by_id[bid]["x"], by_id[bid]["y"],
                                     container=member_of.get(bid, "")))

        drawn = {}
        for w in self.wires:
            drawn.setdefault(f"{w.source}->{w.target}", w)

        # SEVERAL CORDS CAN LAND ON ONE SOCKET, and with the same setback
        # each their labels sit exactly on top of each other — every one of
        # the 37 colliding label pairs measured on presets/30-000.json
        # shared a destination port. Walk each port's arrivals and push each
        # label back past the ones already placed there.
        stacked: dict[str, float] = {}
        rank: dict[str, int] = {}
        for edge in edge_segments(laid, origins):
            spec = drawn.get(f"{edge['source']}->{edge['target']}")
            if not spec:
                continue
            label = spec.label
            if spec.count > 1:
                label = f"{label} ×{spec.count}" if label else f"×{spec.count}"
            at = None
            if label:
                setback = stacked.get(spec.target, 0.0)
                place = rank.get(spec.target, 0)
                stacked[spec.target] = setback + text_width(
                    label, 9.5 * SCALE) + LABEL_GAP
                rank[spec.target] = place + 1
                at = _place_label(edge["points"], label, setback, place,
                                  leaves)
            # WHERE the label goes is `blocks_draw.label_anchor`'s business —
            # just short of the destination, not the midpoint.
            parts.append(wire(
                edge["points"], spec.hue, kind=spec.kind,
                edge_id=edge["id"],
                source=spec.source.split(".")[0],
                target=spec.target.split(".")[0],
                label=label, label_at=at, arrival=spec.arrival,
                muted=spec.muted))

        width = laid.get("width", 0) + 20
        height = laid.get("height", 0) + 20
        return "".join(parts), width, height

    def hues(self) -> set[str]:
        return {w.hue for w in self.wires}

    def colour_by_source(self) -> None:
        """Give every source box its own hue — see the note beside
        `ramp_colour`.

        Two exemptions, both because the colour already MEANS something the
        reader can check:

          - a formula's cords keep `fcolour(sel)`, which is the same hue its
            own face and its swatch wear. Breaking that to satisfy a general
            rule would cost more than the rule is worth.
          - the master chain's serial links stay one colour, because they
            are one signal passing through stages rather than many sources.

        Assignment is by the ORDER a source first appears in `self.boxes`,
        which is build order, which is stable for a given preset — so the
        same preset always renders the same colours, and two presets do not
        have to agree.
        """
        seen: dict[str, str] = {}
        for wire_ in self.wires:
            key = wire_.origin or wire_.source
            box = key.split(".")[0]
            if box.startswith("f") and box[1:].isdigit():
                continue                        # a formula owns its hue
            if box in _MASTER_STAGES:
                continue                        # one signal, one colour
            if key not in seen:
                seen[key] = ramp_colour(len(seen))
            wire_.hue = seen[key]

        # ...and a box whose lines all share one colour wears it too, so the
        # boxes ARE the key and the legend need not enumerate colours it
        # cannot predict. A box with several origins (the keyboard has four
        # axes) keeps its own accent — one of its four would be a lie.
        by_box: dict[str, set[str]] = {}
        for key, hue in seen.items():
            by_box.setdefault(key.split(".")[0], set()).add(hue)
        for box_id, hues in by_box.items():
            if len(hues) == 1 and box_id in self.boxes:
                self.boxes[box_id].accent = next(iter(hues))


#: The master chain's own box ids — their serial links keep one colour.
_MASTER_STAGES = frozenset({"msum", "mcv1", "mrec", "mcv2", "mout", "meq",
                            "mcmp"})


def _place_label(points: list, text: str, setback: float, rank: int,
                 boxes: list[dict]) -> tuple[float, float]:
    """A label's position — near its destination, and NOT on a box.

    The one hard constraint is the second. A queued setback walks a label
    backwards along its own line, and where two boxes are close together —
    the master chain's stages are adjacent by construction — that walk
    carries it straight over the box behind. Measured: the per-socket queue
    fixed 30 of 37 stacked pairs and put four labels on top of `msum` and
    `mcv1` doing it.

    So: try the queued position, and if it lands on a box, step down a rank
    at a time until it is clear. Vertical space between lanes is space the
    line does not have to own. If nothing is clear — which needs a very
    crowded socket — take the last try rather than looping.
    """
    size = 9.5 * SCALE
    width = text_width(text, size)
    for attempt in range(_LABEL_TRIES):
        spot = label_anchor(points, width, size,
                            0.0 if attempt else setback,
                            rank + attempt)
        box = (spot[0] - width, spot[1] - size * 0.85,
               spot[0], spot[1] + size * 0.2)
        if not any(box[0] < b["x"] + b["width"] and b["x"] < box[2]
                   and box[1] < b["y"] + b["height"] and b["y"] < box[3]
                   for b in boxes):
            return spot
    return spot


#: How many ranks down to try before giving up and drawing it anyway.
_LABEL_TRIES = 6


def _find(node: dict, nid: str) -> dict | None:
    if node.get("id") == nid:
        return node
    for kid in node.get("children") or []:
        found = _find(kid, nid)
        if found:
            return found
    return None


# -------------------------------------------------------------- the values

def value_chip(point) -> Chip:
    """One cord's value, as a pill. A MUTED cord gets its pill struck
    through rather than dropped — `PP.points` deliberately keeps muted
    points, and drawing them as live wires was a lie the old generator told
    on 801 cells across 289 presets."""
    kind = PP.value_kind(point.value)
    name = PP.value_name(point.value, point.dec_hi, point.dec_lo)
    short = {"W (gated)": "W gate", "X (pitch)": "X pitch"}.get(name, name)
    if kind in ("formula", "formula_prime"):
        return Chip(short, fcolour(point.value), struck=point.muted)
    if HK.row_name(point.row) == "Multiply":
        return Chip("× " + short, FEEDBACK, ink="#ffffff",
                    struck=point.muted)
    fill = {"axis": CV_HUE, "decimal": "#c98a00", "constant": "#c98a00",
            "power": FEEDBACK}.get(kind, FAINT)
    ink = "#0d1117" if kind in ("axis", "decimal", "constant") else "#ffffff"
    return Chip(short, fill, ink=ink, struck=point.muted)


# ------------------------------------------- the inferred arrival mark
#
# READ THE NOTE ON `blocks_draw.ARROW_FORMS` FIRST. This project's own
# reasoning (`docs/EAGANMATRIX_AS_MODULAR.md` §9) says the engine has no
# audio/CV wall and that a UI drawing one invents it. The owner chose to
# draw it anyway; this is the form that survives the vendor's own
# counterexample, because it describes the DESTINATION rather than the line.

#: Destination columns whose vendor note documents them as carrying audio.
#: `docs/TERMINOLOGY.md:228` marks the Osc/Filter `In` column `[V]` — "a
#: module's audio-rate input column" — and the master and convolution
#: columns are the buses and the convolvers' own signal inputs.
_AUDIO_COLUMNS = frozenset({
    0, 1, 8, 9, 10,          # Master SL, SR, SM, L, R
    2, 3, 6, 7,              # Convolution 1/2 In and Mix
    12, 15, 18, 21, 24,      # Osc/Filter 1-5 In
})

#: Columns whose note documents a control role — a frequency, a bandwidth,
#: a rate, a trigger, a recirculator parameter.
_CONTROL_COLUMNS = frozenset({
    4, 5,                                        # Recirculator 1, 2
    13, 14, 16, 17, 19, 20, 22, 23, 25, 26,      # Osc/Filter F and B
    *range(51, 61),                              # SgF / SgT 1-5
})


def arrival_of(column: int) -> str:
    """What the vendor's own note says arrives at this column.

    Everything else — the bank columns — reads UNSTATED, and that is not a
    gap in this table. `haken.MATRIX_COLUMN_NOTES` deliberately stops at
    "Bank X, column N" for columns 2..8 because the header does, and
    `matrix_modules`' own rule is that where the header stops speaking the
    icon stops too. A bank's first column is no better off: `idBankA`
    selects the bank's whole function, so what column 1 carries depends on
    a setting rather than on the column.
    """
    if column in _AUDIO_COLUMNS:
        return ARROW_AUDIO
    if column in _CONTROL_COLUMNS:
        return ARROW_CONTROL
    return ARROW_UNSTATED
