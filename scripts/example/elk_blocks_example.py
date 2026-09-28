#!/usr/bin/env python3
"""elk_blocks_example.py — the smallest complete block DATAFLOW diagram.

Purpose: a worked, self-contained example of the diagram type
`scripts/gen_preset_blocks.py` renders for every preset in the library
(`docs/presets/blocks/*.html`) — a directed graph laid out by ELK as a
LAYERED (Sugiyama) graph, left to right, with ORTHOGONAL edge routing and
rounded corners, boxes gathered into regions, and every line starting and
stopping on a NAMED SOCKET rather than on a box edge.

The graph below is six invented boxes — a toy synth voice. Nothing here
reaches the instrument, the preset library, the database or the network, so
the file can be read start to finish as the answer to "how do I draw one of
these?".

WHAT IT DEMONSTRATES, in the order the code does it:

  1. MEASURE THE BOXES OURSELVES. ELK takes a width and a height and cannot
     measure text. Under-measure and the words spill out over the very wires
     step 4 exists to keep clean — and step 4 still passes, because ELK laid
     out the wrongly-sized rectangle perfectly. `blocks_draw.text_width()` is
     this project's ONLY measurer and is imported rather than re-implemented.
  2. DESCRIBE THE GRAPH TO ELK: nodes, hierarchical regions, and `FIXED_POS`
     ports at the exact socket rows step 5 will draw. Both `elk()` and `svg()`
     read the same `width`/`row_y()`, which is the whole guarantee that what
     was laid out is what is drawn.
  3. LAY IT OUT — one `node` subprocess; elkjs is vendored beside the bridge.
  4. CHECK THE INVARIANT. `elk_bridge.overlaps()`: no edge geometry inside a
     box it is not attached to. THIS IS THE WHOLE REASON THE PROJECT LEFT
     GRAPHVIZ — `splines=ortho` silently discarded every port, and 26 of 71
     edges crossed a box interior with no spline mode fixing it.
  5. DRAW EXACTLY WHAT WAS MEASURED, at the coordinates ELK answered with.

THE ONE THING THAT IS EASIEST TO GET WRONG: ELK answers in RELATIVE
coordinates, and an edge's frame is NOT its node's — `absolutise()` and
`edge_segments()` are what convert, and a checker written without them
passes on everything, which is worse than failing.

WHAT THE REAL GENERATOR ADDS, and where: a vocabulary read off the app's own
modules so the picture cannot drift from the panel (`blocks_scene.py`), port
glyphs, value pills and formula faces (`blocks_draw.py`), one hue per source,
and a click-to-focus script over the finished SVG (`gen_preset_blocks.py`).
None of that changes the five steps above.

Usage:
    python3 scripts/example/elk_blocks_example.py [-o OUT.html] [--open]

REQUIRES node 18+ on PATH (`brew install node` / `apt install nodejs`).
elkjs is vendored under `scripts/vendor/`, so there is NO NETWORK and
NO HARDWARE. `scripts/vendor/README.md` is that pin's record.
"""

import argparse
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Two homes, because this file ships two ways. In the repository the modules
# it borrows sit one level up, in `scripts/`; in the standalone zip
# they sit BESIDE it. Inserting both is what lets the same file run unchanged
# either way. (Calls only — an assignment here would be an E402 that a call
# is not.)
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blocks_draw import esc, rounded_path, text_width
from elk_bridge import (
    ELK_ROOT,
    PORT_CONSTRAINTS,
    absolutise,
    edge_segments,
    overlaps,
    run_elk,
)

# The DOCUMENT palette, not the panel's — see `blocks_scene.py`'s own note on
# why a diagram on a #0d1117 page does not borrow `Theme.qml`'s OKLCH ramp.
AUDIO, CV, INK, DIM, FAINT = "#e8b64c", "#5cc8ff", "#dbe2ea", "#8b98a9", "#5c6879"
PANEL, PANEL_HI, LINE = "#161b22", "#1c2330", "#2d3646"

# Type sizes and paddings. Every one of these is read TWICE — once by `elk()`
# to size the node, once by `svg()` to draw it — and there is no third path.
TITLE_SIZE, ROW_SIZE, LABEL_SIZE = 15.0, 13.5, 11.0
PAD_X, PAD_Y = 12.0, 9.0
TITLE_H, ROW_H = 27.0, 22.0
PORT_W = 8.0            # the socket square ELK is told about
RADIUS = 9.0            # the corner radius on every routed edge


# --------------------------------------------------------------------- model

@dataclass
class Box:
    """One rectangle: a title, then one row per socket. Inputs sit on the
    WEST edge and outputs on the EAST, which is what makes a left-to-right
    `layered` graph read as a signal chain."""

    id: str
    title: str
    ins: tuple[str, ...] = ()
    outs: tuple[str, ...] = ()
    hue: str = AUDIO

    @property
    def rows(self) -> list[tuple[str, str]]:
        return ([("WEST", name) for name in self.ins]
                + [("EAST", name) for name in self.outs])

    @property
    def width(self) -> float:
        widest = text_width(self.title, TITLE_SIZE, bold=True)
        for _side, name in self.rows:
            widest = max(widest, text_width(name, ROW_SIZE))
        return round(widest + 2 * PAD_X + 2 * PORT_W, 2)

    @property
    def height(self) -> float:
        return round(TITLE_H + ROW_H * len(self.rows) + 2 * PAD_Y, 2)

    def row_y(self, index: int) -> float:
        """The vertical centre of row `index`, in this box's own frame."""
        return PAD_Y + TITLE_H + ROW_H * index + ROW_H / 2.0

    def elk(self) -> dict:
        """This box as an ELK node. `FIXED_POS` because we hand ELK each
        socket's exact position — free information it would otherwise have to
        guess at, and measured to give the fewest bend points."""
        ports = []
        for i, (side, name) in enumerate(self.rows):
            ports.append({
                "id": f"{self.id}.{name}",
                "width": PORT_W, "height": PORT_W,
                "x": self.width - PORT_W if side == "EAST" else 0.0,
                "y": self.row_y(i) - PORT_W / 2.0,
                "layoutOptions": {"elk.port.side": side,
                                  "elk.port.index": str(i)},
            })
        return {"id": self.id, "width": self.width, "height": self.height,
                "layoutOptions": {"elk.portConstraints": PORT_CONSTRAINTS},
                "ports": ports}

    def svg(self, x: float, y: float) -> str:
        parts = [(f'<rect x="{x:.2f}" y="{y:.2f}" width="{self.width:.2f}" '
                  f'height="{self.height:.2f}" rx="6" fill="#161d2b" '
                  f'stroke="{self.hue}" stroke-width="1.6"/>'),
                 _text(x + PAD_X + PORT_W, y + PAD_Y + TITLE_SIZE,
                       self.title, TITLE_SIZE, self.hue, bold=True)]
        for i, (side, name) in enumerate(self.rows):
            cy = y + self.row_y(i)
            px = x + self.width - PORT_W / 2.0 if side == "EAST" \
                else x + PORT_W / 2.0
            parts.append(f'<circle cx="{px:.2f}" cy="{cy:.2f}" r="3.2" '
                         f'fill="{self.hue}"/>')
            if side == "EAST":
                parts.append(_text(x + self.width - PAD_X - PORT_W,
                                   cy + ROW_SIZE * 0.35, name, ROW_SIZE,
                                   DIM, anchor="end"))
            else:
                parts.append(_text(x + PAD_X + PORT_W, cy + ROW_SIZE * 0.35,
                                   name, ROW_SIZE, DIM))
        return f'<g>{"".join(parts)}</g>'


@dataclass
class Wire:
    source: str             # "box.socket"
    target: str
    label: str = ""
    hue: str = AUDIO


@dataclass
class Region:
    """A hierarchical child of the root — the frames the boxes sit inside."""

    id: str
    label: str
    boxes: list[Box] = field(default_factory=list)


# ------------------------------------------------------------------ the graph
#
# A toy voice, so the shape of the picture is recognisable without knowing
# anything about the EaganMatrix: two physical controls at the left, three
# modules in the middle, the output at the right.

REGIONS = [
    Region("play", "PLAY", [
        Box("keys", "keyboard", outs=("pitch", "pressure"), hue=CV),
        Box("lfo", "LFO", outs=("out",), hue=CV),
    ]),
    Region("voice", "VOICE", [
        Box("osc", "oscillator", ins=("pitch", "fm"), outs=("audio",)),
        Box("filt", "filter", ins=("in", "cutoff"), outs=("audio",)),
        Box("amp", "VCA", ins=("in", "gain"), outs=("audio",)),
    ]),
    Region("master", "MASTER", [
        Box("out", "output", ins=("left", "right")),
    ]),
]

WIRES = [
    Wire("keys.pitch", "osc.pitch", "1:1", CV),
    Wire("keys.pressure", "filt.cutoff", "0.62", CV),
    Wire("keys.pressure", "amp.gain", "0.90", CV),
    Wire("lfo.out", "osc.fm", "vib", CV),
    Wire("osc.audio", "filt.in"),
    Wire("filt.audio", "amp.in"),
    Wire("amp.audio", "out.left"),
    Wire("amp.audio", "out.right"),
]


# ----------------------------------------------------------------- to ELK

def to_elk(regions: list[Region], wires: list[Wire]) -> dict:
    """The graph ELK is asked to lay out.

    NOTE WHAT IS *NOT* SET ON A REGION: `elk.layered.crossingMinimization.
    strategy`. Under the root's `INCLUDE_CHILDREN`, every hierarchical child
    must use the SAME crossing-minimisation processor as the root — override
    one and ELK throws `UnsupportedGraphException`, which is the only case
    found where it complains about anything at all rather than ignoring it.
    """
    children = [{
        "id": region.id,
        "layoutOptions": {"elk.algorithm": "layered",
                          "elk.direction": "RIGHT",
                          "elk.padding": "[top=34,left=16,bottom=16,right=16]"},
        "children": [box.elk() for box in region.boxes],
    } for region in regions]

    edges = []
    for i, wire in enumerate(wires):
        edge = {"id": f"w{i}", "sources": [wire.source],
                "targets": [wire.target]}
        if wire.label:
            # ELK cannot measure a label either — same rule as a box.
            edge["labels"] = [{"text": wire.label,
                               "width": text_width(wire.label, LABEL_SIZE) + 6,
                               "height": LABEL_SIZE + 3}]
        edges.append(edge)

    # Edges are declared on the ROOT and name PORTS, never boxes: ELK works
    # out for itself which region each end lands in.
    return {"id": "root", "layoutOptions": dict(ELK_ROOT),
            "children": children, "edges": edges}


# ----------------------------------------------------------------- to SVG

def _text(x: float, y: float, text: str, size: float, colour: str, *,
          bold: bool = False, anchor: str = "start") -> str:
    """Every `<text>` carries `textLength`, so what was MEASURED is what is
    DRAWN even if the reader's font substitutes something a shade wider."""
    weight = ' font-weight="600"' if bold else ""
    end = ' text-anchor="end"' if anchor == "end" else ""
    width = text_width(text, size, bold=bold)
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size:.1f}"'
            f' fill="{colour}"{weight}{end} textLength="{width:.2f}"'
            f' lengthAdjust="spacingAndGlyphs">{esc(text)}</text>')


def to_svg(laid: dict, regions: list[Region],
           wires: list[Wire]) -> tuple[str, float, float]:
    origins, leaves = absolutise(laid)
    by_id = {leaf["id"]: leaf for leaf in leaves}
    parts = []

    for region in regions:
        node = next((c for c in laid.get("children", [])
                     if c["id"] == region.id), None)
        if not node:
            continue
        ox, oy = origins[region.id]
        parts.append(
            f'<rect x="{ox:.2f}" y="{oy:.2f}" width="{node["width"]:.2f}" '
            f'height="{node["height"]:.2f}" rx="12" fill="none" '
            f'stroke="{LINE}" stroke-width="1.2" stroke-dasharray="6 5"/>'
            + _text(ox + 16, oy + 22, region.label, 12.0, FAINT, bold=True))

    for region in regions:
        for box in region.boxes:
            spot = by_id.get(box.id)
            if spot:
                parts.append(box.svg(spot["x"], spot["y"]))

    hue_of = {f"w{i}": wire.hue for i, wire in enumerate(wires)}
    for seg in edge_segments(laid, origins):
        hue = hue_of.get(seg["id"], AUDIO)
        parts.append(f'<path d="{rounded_path(seg["points"], RADIUS)}" '
                     f'fill="none" stroke="{hue}" stroke-width="1.8" '
                     f'marker-end="url(#head-{hue.lstrip("#")})"/>')

    # A label's own x/y are relative to the EDGE's container, exactly as a
    # section's are — the same frame, and the same way to get it wrong.
    for node in [laid, *laid.get("children", [])]:
        for edge in node.get("edges") or []:
            ox, oy = origins.get(edge.get("container", node["id"]), (0.0, 0.0))
            for label in edge.get("labels") or []:
                parts.append(_text(ox + label["x"], oy + label["y"] + LABEL_SIZE,
                                   label["text"], LABEL_SIZE, FAINT))

    return "".join(parts), laid["width"], laid["height"]


def page(svg: str, width: float, height: float, complaints: list[str]) -> str:
    heads = "".join(
        f'<marker id="head-{hue.lstrip("#")}" viewBox="0 0 10 10" refX="9" '
        f'refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        f'<path d="M0,1 L9,5 L0,9 z" fill="{hue}"/></marker>'
        for hue in (AUDIO, CV))
    verdict = ("no edge crosses a box it is not attached to"
               if not complaints else
               f"{len(complaints)} OVERLAP(S) — see stdout")
    return f"""<!DOCTYPE html><html lang="en-CA"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ELK blocks — a worked example</title><style>
 body{{margin:0;background:#0d1117;color:{INK};padding:24px;
  font:14px/1.55 -apple-system,'Segoe UI',Roboto,sans-serif}}
 h1{{font-size:21px;margin:0 0 4px}}
 h1 small{{display:block;font-size:11.5px;color:{FAINT};font-weight:400;
  margin-top:5px}}
 .legend{{display:flex;gap:16px;flex-wrap:wrap;font:11px monospace;
  color:{DIM};margin:10px 0}}
 .legend i{{display:inline-block;width:13px;height:3px;border-radius:2px;
  vertical-align:middle;margin-right:5px}}
 .wrap{{background:{PANEL};border:1px solid {LINE};border-radius:14px;
  padding:12px;overflow-x:auto}}
 footer{{color:{FAINT};font-size:11.5px;margin-top:14px;max-width:70ch}}
 code{{color:{DIM}}}
</style></head><body>
<h1>a toy voice — as blocks
<small>laid out by ELK (<code>elk.layered</code>, orthogonal, left to right)
&middot; generated by
<code>scripts/example/elk_blocks_example.py</code></small></h1>
<div class="legend">
 <span><i style="background:{AUDIO}"></i>audio</span>
 <span><i style="background:{CV}"></i>control</span>
 <span>invariant: {verdict}</span>
</div>
<div class="wrap"><svg xmlns="http://www.w3.org/2000/svg"
 width="{width:.0f}" height="{height:.0f}"
 viewBox="0 0 {width:.0f} {height:.0f}"
 font-family="Helvetica, Arial, 'Liberation Sans', sans-serif">
<defs>{heads}</defs>
<rect width="{width:.0f}" height="{height:.0f}" fill="{PANEL_HI}" rx="10"/>
{svg}</svg></div>
<footer><p>Six invented boxes, no instrument and no network. The
<code>&lt;svg&gt;</code> pins its own <code>font-family</code> because the
page's <code>-apple-system</code> measures ~7.9% narrower than the Helvetica
table every box width here was computed from &mdash; a box measured too small
is laid out perfectly and then spills its text over the wires.</p>
<p>The real generator, <code>scripts/gen_preset_blocks.py</code>, is
these same five steps over a captured preset: same bridge, same invariant,
a vocabulary read off the app's own modules, and one hue per source.</p>
</footer></body></html>
"""


# -------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-o", "--out", type=Path,
                    default=here / "elk-blocks-example.html",
                    help="where to write the page (default: beside this file)")
    ap.add_argument("--open", action="store_true",
                    help="open the finished page in the default browser")
    args = ap.parse_args(argv)

    graph = to_elk(REGIONS, WIRES)
    laid = run_elk(graph)

    # THE INVARIANT, checked before anything is written. It is reported rather
    # than fatal here so a broken example still produces a page to look at;
    # `tests/test_gen_preset_blocks.py` asserts the same thing across all 609
    # presets, where it IS fatal.
    complaints = overlaps(laid)
    for line in complaints:
        print(f"OVERLAP: {line}", file=sys.stderr)

    svg, width, height = to_svg(laid, REGIONS, WIRES)
    args.out.write_text(page(svg, width, height, complaints), encoding="utf-8")

    boxes = sum(len(region.boxes) for region in REGIONS)
    print(f"{args.out} — {boxes} boxes, {len(WIRES)} wires, "
          f"{width:.0f}x{height:.0f}, "
          + ("clean" if not complaints else f"{len(complaints)} overlaps"))
    if args.open:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open",
                        str(args.out)], check=False)
    return 1 if complaints else 0


if __name__ == "__main__":
    raise SystemExit(main())
