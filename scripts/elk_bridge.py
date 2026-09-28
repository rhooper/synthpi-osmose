################################################################################
# elk_bridge.py — hand a graph to ELK and get coordinates back.
#
# PURPOSE
#   `scripts/vendor/elk_layout.mjs` is the node half; this is the Python
#   half, plus the layout options this project actually uses and the geometry
#   check that says whether they worked.
#
# WHY ELK AND NOT GRAPHVIZ — measured on `presets/30-000.json`, 2026-08-12,
# before the change, because "graphviz can't do this" is a claim and not an
# excuse:
#   - `splines=ortho` SILENTLY DISCARDS PORTS. The generated source said
#     `touch:x:e -> OscFil1:in13:w`; the SVG graphviz emitted for it read
#     `touch:e -> OscFil1:w`. Every socket-precise attachment, thrown away at
#     render time, with no warning.
#   - 26 of 71 edges crossed a box interior, and NO spline mode fixed it
#     (`spline` 16/71, `polyline` 14/71, `curved` 17/71) — the cause was node
#     PLACEMENT, not the router.
#   - graphviz has no rounded-corner option for orthogonal edges at all.
#
# THE TRAP THIS FILE EXISTS TO GUARD AGAINST
#   **ELK silently ignores an option id it does not know, AND an unparseable
#   value on an id it does.** `{"elk.spacing.nodeNode": "not-a-number"}` lays
#   out at the default and reports nothing. That is `splines=ortho` again with
#   the sign flipped: a setting that looks load-bearing and does nothing.
#   `tests/test_gen_preset_blocks.py` therefore drives every key in `ELK_ROOT`
#   twice with different values and asserts the GEOMETRY moves — never the
#   returned object, which echoes `layoutOptions` back and would score a
#   nonsense id as live.
#
# NO HARDWARE, NO NETWORK. Needs node 18+ on PATH.
################################################################################

import itertools
import json
import subprocess
from pathlib import Path

VENDOR = Path(__file__).resolve().parent / "vendor"
BRIDGE = VENDOR / "elk_layout.mjs"

#: Options on the ROOT graph. Every one of these is proven to do something —
#: `tests/test_elk_bridge.py` drives each twice with different values and
#: demands the geometry move.
#:
#: SEVEN options that read as though they belong here and provably do NOTHING
#: are deliberately absent. Do not add any of them back without a test showing
#: it bites:
#:
#:   elk.spacing.labelNode        no effect on this graph shape at all
#:   elk.layered.mergeEdges       ditto
#:   elk.edgeLabels.inline        ditto
#:   elk.spacing.edgeEdge         `layered` routes by LAYER — the option that
#:                                actually spaces edges is
#:                                `elk.layered.spacing.edgeEdgeBetweenLayers`,
#:                                below, which does bite
#:   elk.spacing.portsSurrounding inert under `FIXED_POS`: we hand ELK each
#:                                port's exact position, so there is nothing
#:                                left for it to space. (It bites under
#:                                `FIXED_SIDE`, which is not what we ship.)
#:   elk.layered.spacing.baseValue  a DEFAULT for the four explicit
#:                                `elk.layered.spacing.*` values below, every
#:                                one of which we set — so it is overridden in
#:                                full. Measured: it bites only with those
#:                                four removed.
ELK_ROOT: dict[str, str] = {
    "elk.algorithm": "layered",
    "elk.direction": "RIGHT",
    "elk.edgeRouting": "ORTHOGONAL",
    # Edges may cross a container boundary and still be routed. Without this,
    # a cord from the PLAY container into a module inside VOICE is laid out
    # against the container rather than against the box it actually reaches.
    "elk.hierarchyHandling": "INCLUDE_CHILDREN",
    "elk.layered.nodePlacement.strategy": "BRANDES_KOEPF",
    # NOT a free knob, and the only entry here whose proof is not "the
    # geometry moves". Under INCLUDE_CHILDREN every hierarchical child must
    # use the SAME crossing-minimisation processor as the root, so changing
    # this one value throws `UnsupportedGraphException` rather than laying
    # out differently. Stating it explicitly is what keeps root and
    # containers in step; see the test that pins exactly that.
    "elk.layered.crossingMinimization.strategy": "LAYER_SWEEP",
    "elk.layered.thoroughness": "10",
    "elk.spacing.nodeNode": "28",
    "elk.spacing.edgeNode": "18",
    "elk.spacing.edgeLabel": "14",
    # Raised from 72 at the owner's request, for label room. Note it is NOT
    # what fixed labels stacking on each other — every colliding pair
    # measured shared a DESTINATION PORT, which no between-layer gap can
    # separate (see `blocks_scene`'s per-socket queue). This buys breathing
    # space around the lanes the labels sit in, which is a real gain and a
    # different one.
    "elk.layered.spacing.nodeNodeBetweenLayers": "140",
    "elk.layered.spacing.edgeNodeBetweenLayers": "20",
    "elk.layered.spacing.edgeEdgeBetweenLayers": "12",
    "elk.layered.edgeLabels.sideSelection": "ALWAYS_UP",
    "elk.padding": "[top=28,left=28,bottom=28,right=28]",
}

#: On a LEAF box. `FIXED_POS` rather than `FIXED_SIDE` because this project
#: computes each socket row's exact y itself (`Box.row_y`), so handing ELK the
#: position is free information — and measured, it produced the FEWEST
#: bendpoints of the three (158, against 160 for FIXED_ORDER and 194 for
#: FIXED_SIDE) at the same zero overlap.
PORT_CONSTRAINTS = "FIXED_POS"


def run_elk(graph: dict, *, batch: bool = False):
    """`graph` -> the same graph with `x`/`y` on every node, port, label and
    edge bendpoint. With `batch=True`, `graph` is a LIST of graphs and a list
    comes back — one node process for all of them, which is what makes a
    609-preset sweep two seconds instead of four minutes."""
    payload = json.dumps(graph).encode()
    argv = ["node", str(BRIDGE)] + (["--batch"] if batch else [])
    try:
        done = subprocess.run(argv, input=payload, capture_output=True,
                              check=True)
    except FileNotFoundError:
        raise SystemExit(
            "node not found on PATH — install Node 18+ "
            "(brew install node / apt install nodejs)") from None
    except subprocess.CalledProcessError as err:
        raise SystemExit(
            f"ELK layout failed:\n{err.stderr.decode()}") from None
    return json.loads(done.stdout)


# ------------------------------------------------------------------ geometry

def absolutise(root: dict) -> tuple[dict, list[dict]]:
    """ELK answers in RELATIVE coordinates, and getting that wrong is the
    easiest way to write a check that passes on everything.

      - a node's `x`/`y` are relative to its PARENT
      - an edge section's coordinates are relative to the edge's own
        `container` — which under `INCLUDE_CHILDREN` is the LOWEST COMMON
        ANCESTOR of its endpoints, not the root and not either endpoint

    Returns `(origins, leaves)`: `origins` maps every node id to its absolute
    top-left, and `leaves` is every node with no children, each carrying
    absolute `x`/`y` alongside its own width and height.
    """
    origins: dict[str, tuple[float, float]] = {}
    leaves: list[dict] = []

    def walk(node: dict, ox: float, oy: float) -> None:
        ax, ay = ox + node.get("x", 0.0), oy + node.get("y", 0.0)
        origins[node["id"]] = (ax, ay)
        kids = node.get("children") or []
        if kids:
            for kid in kids:
                walk(kid, ax, ay)
        else:
            leaves.append({"id": node["id"], "x": ax, "y": ay,
                           "width": node.get("width", 0.0),
                           "height": node.get("height", 0.0)})

    # The root's own x/y are its position in nothing; the tree starts at 0,0.
    for kid in root.get("children") or []:
        walk(kid, 0.0, 0.0)
    origins[root["id"]] = (0.0, 0.0)
    return origins, leaves


def edge_segments(root: dict, origins: dict) -> list[dict]:
    """Every edge, as absolute polylines: `{id, source, target, points}`."""
    out: list[dict] = []

    def walk(node: dict) -> None:
        for edge in node.get("edges") or []:
            # `container` names the node the sections are relative to. ELK
            # writes it; when it is absent the edge belongs to `node` itself.
            cid = edge.get("container", node["id"])
            ox, oy = origins.get(cid, (0.0, 0.0))
            for sec in edge.get("sections") or []:
                pts = [(sec["startPoint"]["x"] + ox, sec["startPoint"]["y"] + oy)]
                for bp in sec.get("bendPoints") or []:
                    pts.append((bp["x"] + ox, bp["y"] + oy))
                pts.append((sec["endPoint"]["x"] + ox, sec["endPoint"]["y"] + oy))
                out.append({"id": edge["id"],
                            "source": (edge.get("sources") or [""])[0],
                            "target": (edge.get("targets") or [""])[0],
                            "points": pts})
        for kid in node.get("children") or []:
            walk(kid)

    walk(root)
    return out


def overlaps(root: dict, *, margin: float = 3.0) -> list[str]:
    """THE INVARIANT, and the whole reason this project left graphviz: no
    edge geometry may land inside a box it is not attached to.

    Two questions, because a bendpoint check alone misses a segment that
    passes clean through:
      (a) no bendpoint strictly inside any leaf rectangle
      (b) no segment overlapping any leaf rectangle other than its own
          endpoints' boxes

    (b) is EXACT rather than conservative: `ORTHOGONAL` routing emits only
    axis-aligned segments, so a segment's bounding box IS the segment.

    Returns a list of human-readable violations; empty means clean.
    """
    origins, leaves = absolutise(root)
    bad: list[str] = []

    #: A port belongs to its box, so an edge attached to `f3.fx_out` must be
    #: allowed to touch `f3`. Ports are children of a node in ELK's model but
    #: are not `children`, so map each port id back to the node that owns it.
    owner: dict[str, str] = {}

    def map_ports(node: dict) -> None:
        for port in node.get("ports") or []:
            owner[port["id"]] = node["id"]
        for kid in node.get("children") or []:
            map_ports(kid)

    map_ports(root)

    for edge in edge_segments(root, origins):
        ends = {owner.get(edge["source"], edge["source"]),
                owner.get(edge["target"], edge["target"])}
        pts = edge["points"]
        for x, y in pts:
            for box in leaves:
                if box["id"] in ends:
                    continue
                if (box["x"] + margin < x < box["x"] + box["width"] - margin
                        and box["y"] + margin < y
                        < box["y"] + box["height"] - margin):
                    bad.append(f"{edge['id']}: bend point ({x:.1f}, {y:.1f}) "
                               f"is inside {box['id']}")
        for (x1, y1), (x2, y2) in itertools.pairwise(pts):
            lo_x, hi_x = min(x1, x2), max(x1, x2)
            lo_y, hi_y = min(y1, y2), max(y1, y2)
            for box in leaves:
                if box["id"] in ends:
                    continue
                bx2, by2 = box["x"] + box["width"], box["y"] + box["height"]
                if (lo_x < bx2 - margin and hi_x > box["x"] + margin
                        and lo_y < by2 - margin and hi_y > box["y"] + margin):
                    bad.append(f"{edge['id']}: segment ({x1:.1f}, {y1:.1f})"
                               f"-({x2:.1f}, {y2:.1f}) crosses {box['id']}")
    return bad
