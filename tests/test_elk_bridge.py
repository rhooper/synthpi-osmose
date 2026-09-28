"""`scripts/elk_bridge.py` and the vendored elkjs behind it.

Two of these carry the weight:

`test_the_overlap_checker_can_actually_fail` — a checker with no
known-positive is not a checker. The invariant test everywhere else asserts
`overlaps(...) == []`, which a checker that always returns `[]` would pass
on every input for ever. This one hands it a graph with an edge driven
straight through a box and demands it complain.

`test_every_elk_option_we_set_changes_the_geometry` — ELK ignores an option
id it does not know AND an unparseable value on one it does, silently. That
is exactly the `splines=ortho` failure this project left graphviz over. An
option in `ELK_ROOT` that moves nothing is either a typo or dead weight, and
either way must not sit there looking load-bearing.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from elk_bridge import (  # noqa: E402
    BRIDGE,
    ELK_ROOT,
    PORT_CONSTRAINTS,
    VENDOR,
    absolutise,
    edge_segments,
    overlaps,
    run_elk,
)

#: elkjs@0.12.0's `lib/elk.bundled.js`, verbatim. See vendor/README.md — this
#: is a supply-chain pin AND the enforcement of "never edited", which is what
#: keeps EPL-2.0's source-availability obligation off this project.
ELK_SHA256 = "1222e44f953ce7746af23801e723708f8e6f436b8b377a6a5fc7552f34a307b3"
ELK_BYTES = 1_609_707


def _box(bid: str, ins: list[str], outs: list[str], width: int = 140) -> dict:
    ports = [(p, "WEST") for p in ins] + [(p, "EAST") for p in outs]
    return {
        "id": bid, "width": width, "height": 16 * len(ports) + 24,
        "layoutOptions": {"elk.portConstraints": PORT_CONSTRAINTS},
        "ports": [
            {"id": f"{bid}.{p}", "width": 8, "height": 8,
             "x": 0 if side == "WEST" else width - 8, "y": 12 + 16 * i,
             "layoutOptions": {"elk.port.side": side, "elk.port.index": str(i)}}
            for i, (p, side) in enumerate(ports)],
    }


def _graph(**root_options) -> dict:
    """A graph shaped like a REAL preset, because a small one cannot exercise
    the options this suite has to judge.

    Sized off the library as it stands: 18 formulas is the median of the 609
    archive entries, five Osc/Filter slots and three banks are the fixed
    hardware, and the axis and macro feeds are what actually make a fan-out.
    A four-box toy said `thoroughness` and `nodeNodeBetweenLayers` did
    nothing, which was the toy's fault and not the option's.

    Carries every shape that breaks layout engines: containers pinned to the
    first and last layer, ports at fixed positions, edges that SKIP layers,
    a heavy fan-out and fan-in, and edge labels.
    """
    options = dict(ELK_ROOT)
    options.update(root_options)

    modules = [f"osc{i}" for i in range(1, 6)] + [f"bank{c}" for c in "ABC"]
    children = [
        {"id": "play",
         "layoutOptions": {"elk.algorithm": "layered", "elk.direction": "RIGHT",
                           "elk.layered.layering.layerConstraint":
                               "FIRST_SEPARATE"},
         "children": [_box("keys", [], ["ax_w", "ax_x", "ax_y", "ax_z"]),
                      _box("macros", [], [f"m{i}" for i in range(1, 7)])]},
        *[_box(f"f{i}", ["in_w", "in_x", "in_y", "in_z"], ["out_v"])
          for i in range(1, 19)],
        *[_box(f"osc{i}", ["in_a", "in_b", "in_c"], ["bus"])
          for i in range(1, 6)],
        *[_box(f"bank{c}", ["in_1", "in_2"], ["bus"]) for c in "ABC"],
        {"id": "out",
         "layoutOptions": {"elk.algorithm": "layered", "elk.direction": "RIGHT",
                           "elk.layered.layering.layerConstraint":
                               "LAST_SEPARATE"},
         "children": [_box("lr", ["in_l", "in_r", "in_sl", "in_sr"], [])]},
    ]

    edges, n = [], 0
    for i in range(1, 19):
        for axis in ("x", "y", "z"):
            n += 1
            edges.append({"id": f"axis{n}", "sources": [f"keys.ax_{axis}"],
                          "targets": [f"f{i}.in_{axis}"]})
        n += 1
        edges.append({"id": f"macro{n}", "sources": [f"macros.m{(i % 6) + 1}"],
                      "targets": [f"f{i}.in_w"]})
    for i in range(1, 19):
        target = modules[i % len(modules)]
        port = "in_a" if target.startswith("osc") else "in_1"
        n += 1
        edges.append({"id": f"cord{n}", "sources": [f"f{i}.out_v"],
                      "targets": [f"{target}.{port}"],
                      "labels": [{"text": chr(64 + i), "width": 10,
                                  "height": 12}]})
    for target in modules:
        n += 1
        edges.append({"id": f"bus{n}", "sources": [f"{target}.bus"],
                      "targets": ["lr.in_sl"]})
    # SKIPS every layer between PLAY and OUT — the shape that made graphviz
    # draw straight through whatever stood in the way.
    edges.append({"id": "skip", "sources": ["keys.ax_w"],
                  "targets": ["lr.in_r"]})
    return {"id": "root", "layoutOptions": options, "children": children,
            "edges": edges}


LEAVES = {"keys", "macros", "lr", *[f"f{i}" for i in range(1, 19)],
          *[f"osc{i}" for i in range(1, 6)], *[f"bank{c}" for c in "ABC"]}


# ----------------------------------------------------------------- the pin

def test_the_vendored_elk_is_the_pinned_build():
    blob = (VENDOR / "elk.bundled.js").read_bytes()
    assert len(blob) == ELK_BYTES
    assert hashlib.sha256(blob).hexdigest() == ELK_SHA256, (
        "scripts/vendor/elk.bundled.js is not the pinned elkjs@0.12.0. "
        "If this was a deliberate re-pin, update vendor/README.md and the "
        "constants here together — and re-run the option-sensitivity test, "
        "because ELK ignores options it does not know WITHOUT SAYING SO, so a "
        "version bump can quietly stop honouring half of ELK_ROOT.")


def test_the_licence_text_ships_beside_it():
    """EPL-2.0 is satisfied by shipping the file unmodified WITH its licence
    and a statement of provenance. All three live or none do."""
    licence = (VENDOR / "LICENSE-EPL-2.0.md").read_text()
    assert "Eclipse Public License - v 2.0" in licence
    readme = (VENDOR / "README.md").read_text()
    assert ELK_SHA256 in readme, "the README's pin must match the file"
    assert "EPL-2.0 OR GPL-3.0-or-later" in readme, "record the DUAL grant"


# -------------------------------------------------------------- the bridge

def test_the_bridge_lays_out_a_graph():
    laid = run_elk(_graph())
    _, leaves = absolutise(laid)
    assert {b["id"] for b in leaves} == LEAVES
    assert all(b["width"] > 0 and b["height"] > 0 for b in leaves)


def test_the_bridge_drops_gwt_identity_hashes():
    """`$H` is GWT's per-object identity hashcode. Left in, two runs of the
    same input differ by a few hundred meaningless integers."""
    assert "$H" not in json.dumps(run_elk(_graph()))


def test_the_bridge_is_deterministic():
    assert json.dumps(run_elk(_graph())) == json.dumps(run_elk(_graph()))


def test_batch_matches_one_at_a_time():
    """`--batch` reuses one ELK instance across graphs. If that were not
    equivalent, a 609-preset sweep would disagree with a single render and
    the fast path would be a lie."""
    one = [run_elk(_graph()), run_elk(_graph(**{"elk.spacing.nodeNode": "40"}))]
    many = run_elk([_graph(), _graph(**{"elk.spacing.nodeNode": "40"})],
                   batch=True)
    assert json.dumps(many) == json.dumps(one)


@pytest.mark.parametrize(("stdin", "why"), [
    (b"not json", "stdin that is not JSON"),
    (b"[]", "an array without --batch"),
])
def test_the_bridge_refuses_bad_input_with_exit_2(stdin: bytes, why: str):
    done = subprocess.run(["node", str(BRIDGE)], input=stdin,
                          capture_output=True, check=False)
    assert done.returncode == 2, why
    assert done.stderr, "a refusal must say what it refused"


# ------------------------------------------------- the invariant, and its teeth

def test_no_edge_geometry_lands_inside_a_node():
    assert overlaps(run_elk(_graph())) == []


def test_the_overlap_checker_can_actually_fail():
    """THE KNOWN-POSITIVE. Hand-place a box on top of a routed edge and
    demand the checker says so. Without this, `overlaps` could return `[]`
    unconditionally and every other assertion in this suite would still pass.
    """
    laid = run_elk(_graph())
    segments = edge_segments(laid, absolutise(laid)[0])
    longest = max(segments, key=lambda s: len(s["points"]))
    (x1, y1), (x2, y2) = longest["points"][0], longest["points"][1]
    mid_x, mid_y = (x1 + x2) / 2, (y1 + y2) / 2

    # A leaf sitting squarely on the middle of that first segment.
    laid["children"].append({"id": "trespasser",
                             "x": mid_x - 30, "y": mid_y - 20,
                             "width": 60, "height": 40})
    found = overlaps(laid)
    assert found, "the checker did not notice a box laid over an edge"
    assert any("trespasser" in v for v in found)


def test_the_checker_allows_an_edge_to_touch_its_own_endpoints():
    """An edge attached to `f1.fx_out` necessarily meets `f1`'s rectangle at
    the port. If the checker counted that, every clean layout would fail and
    the invariant would be unusable."""
    laid = run_elk(_graph())
    _, leaves = absolutise(laid)
    assert len(leaves) == len(LEAVES)
    assert overlaps(laid) == []


# ------------------------------------------ the graphviz lesson, generalised

#: Two deliberately different values per option. Geometry must move between
#: them, or the option is doing nothing.
SENSITIVITY: dict[str, tuple[str, str]] = {
    "elk.algorithm": ("layered", "stress"),
    "elk.direction": ("RIGHT", "DOWN"),
    "elk.edgeRouting": ("ORTHOGONAL", "POLYLINE"),
    "elk.hierarchyHandling": ("INCLUDE_CHILDREN", "SEPARATE_CHILDREN"),
    "elk.layered.nodePlacement.strategy": ("BRANDES_KOEPF", "SIMPLE"),
    "elk.layered.thoroughness": ("10", "1"),
    "elk.spacing.nodeNode": ("28", "90"),
    "elk.spacing.edgeNode": ("18", "70"),
    "elk.spacing.edgeLabel": ("14", "50"),
    "elk.layered.spacing.nodeNodeBetweenLayers": ("140", "320"),
    "elk.layered.spacing.edgeNodeBetweenLayers": ("20", "80"),
    "elk.layered.spacing.edgeEdgeBetweenLayers": ("12", "60"),
    "elk.layered.edgeLabels.sideSelection": ("ALWAYS_UP", "ALWAYS_DOWN"),
    "elk.padding": ("[top=28,left=28,bottom=28,right=28]",
                    "[top=90,left=90,bottom=90,right=90]"),
}

#: The one option in `ELK_ROOT` that cannot be judged by moving geometry —
#: see `test_the_crossing_strategy_is_a_consistency_requirement`.
NOT_A_GEOMETRY_KNOB = "elk.layered.crossingMinimization.strategy"


def _edge_labels(node: dict) -> list[str]:
    """Every edge label's position, which is geometry too.

    It was left out of the first version of `_geometry`, and the two options
    that place labels — `elk.spacing.edgeLabel` and
    `elk.layered.edgeLabels.sideSelection` — were therefore reported INERT
    when in fact they were the only things working. An incomplete digest
    accuses the subject of the digest's own gap.
    """
    out = []
    for edge in node.get("edges") or []:
        for i, label in enumerate(edge.get("labels") or []):
            out.append(f"{edge['id']}#{i}@"
                       f"{label.get('x', 0):.2f},{label.get('y', 0):.2f}")
    for kid in node.get("children") or []:
        out.extend(_edge_labels(kid))
    return out


def _geometry(laid: dict) -> str:
    """ONLY the coordinates — boxes, edge polylines and edge labels. Never
    the whole returned object: ELK echoes `layoutOptions` straight back, so
    comparing that would score a nonsense option id as live, which is how the
    first version of this test passed a deliberately bogus key."""
    origins, leaves = absolutise(laid)
    parts = [f"{b['id']}@{b['x']:.2f},{b['y']:.2f}+{b['width']}x{b['height']}"
             for b in sorted(leaves, key=lambda b: b["id"])]
    for edge in sorted(edge_segments(laid, origins), key=lambda e: e["id"]):
        pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in edge["points"])
        parts.append(f"{edge['id']}:{pts}")
    parts.extend(sorted(_edge_labels(laid)))
    return "|".join(parts)


def test_the_sensitivity_table_covers_every_option_we_set():
    assert set(SENSITIVITY) | {NOT_A_GEOMETRY_KNOB} == set(ELK_ROOT), (
        "ELK_ROOT and the sensitivity table have drifted apart — an option "
        "with no case here is an option nothing proves is doing anything")
    for key, (first, _second) in SENSITIVITY.items():
        assert ELK_ROOT[key] == first, (
            f"{key}: the table's first value must be the one we ship")


@pytest.mark.parametrize("option", sorted(SENSITIVITY))
def test_every_elk_option_we_set_changes_the_geometry(option: str):
    first, second = SENSITIVITY[option]
    a = _geometry(run_elk(_graph(**{option: first})))
    b = _geometry(run_elk(_graph(**{option: second})))
    assert a != b, (
        f"{option} moved nothing between {first!r} and {second!r}. ELK "
        "accepts an option it does not honour without complaining, so an "
        "inert entry in ELK_ROOT reads as load-bearing and is not. Either "
        "find a value that bites, or delete the option.")


def test_the_crossing_strategy_is_a_consistency_requirement():
    """`elk.layered.crossingMinimization.strategy` is the one entry in
    `ELK_ROOT` that cannot be judged by moving geometry, so it gets its own
    proof.

    Under `INCLUDE_CHILDREN`, every hierarchical child must use the SAME
    crossing-minimisation processor as the root. Change the root's alone and
    ELK raises `UnsupportedGraphException` — which is also the only case
    found where ELK complains about anything at all, and therefore the one
    place `elk_layout.mjs`'s exit-3 path is exercised for real.
    """
    with pytest.raises(SystemExit) as raised:
        run_elk(_graph(**{NOT_A_GEOMETRY_KNOB: "NONE"}))
    assert "UnsupportedGraphException" in str(raised.value)
    assert "LAYER_SWEEP" in str(raised.value), (
        "the message should name the processor the containers are using")


def test_elk_ignores_an_option_id_it_does_not_know():
    """THE CONTROL for the sensitivity test, and the reason it compares
    geometry only — never the returned object, which echoes `layoutOptions`
    straight back and would score this as live.

    Asserts the BAD behaviour deliberately: no raise, no warning, identical
    layout. If a future elkjs starts refusing unknown ids, this test failing
    is the news.
    """
    bogus = {"elk.no.such.option.at.all": "17"}
    assert _geometry(run_elk(_graph(**bogus))) == _geometry(run_elk(_graph()))


def test_elk_ignores_an_unparseable_value_and_falls_back_to_its_own_default():
    """The sharper half of the same trap, and the one that actually bites.

    `{"elk.spacing.nodeNode": "not-a-number"}` does not raise — but nor does
    it keep the 28 we asked for. ELK discards the value and uses its OWN
    default, so the layout silently stops being the one that was configured.
    Proven both ways: the bad value differs from our setting, and equals the
    layout with the option left out entirely.
    """
    bad = _geometry(run_elk(_graph(**{"elk.spacing.nodeNode": "not-a-number"})))
    assert bad != _geometry(run_elk(_graph())), (
        "an unparseable value did NOT change the layout, so ELK is honouring "
        "our 28 after all — better than documented; re-read this suite's "
        "premise before relying on it")

    without = dict(ELK_ROOT)
    del without["elk.spacing.nodeNode"]
    bare = {"id": "root", "layoutOptions": without,
            "children": _graph()["children"], "edges": _graph()["edges"]}
    assert bad == _geometry(run_elk(bare)), (
        "a rejected value should land on ELK's own default")
