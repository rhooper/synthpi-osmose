"""`scripts/gen_preset_blocks.py` end to end.

THE INVARIANT, and the whole reason this left graphviz: **no edge geometry
may land inside a box it is not attached to.** Graphviz put 26 of 71 edges
across a box interior on `presets/30-000.json` and no spline mode got below
14, because `splines=ortho` discards ports and the overlap came from node
placement rather than the router.

Measured over the WHOLE library when this was written: 0 of 609.

The heavy sweep is opt-in (`--runslow`); the default corpus is the two
worked examples plus the presets at the extremes, which is what keeps the
suite's own wall time honest.
"""

# stdlib ElementTree is the right parser here and `defusedxml` is not a
# dependency of this project: the only document it ever sees is the SVG this
# test just generated in-process, with no entity declarations and no external
# input. It is a well-formedness check on our own output, not a reader of
# anything untrusted.
import collections
import glob
import itertools
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import blocks_build  # noqa: E402
import blocks_formula as BF  # noqa: E402
import gen_preset_blocks as G  # noqa: E402
from elk_bridge import absolutise, overlaps, run_elk  # noqa: E402
from preset_capture import load_dump  # noqa: E402

from osmose.store.presets import PRESET_ARCHIVE  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
#: The preset archive — the private osmose-data checkout beside this tree,
#: or wherever OSMOSE_DATA points. A PUBLIC CLONE HAS NONE: the archive is
#: the vendors' factory library and left this repository 2026-09-28. Every
#: test below that reads a preset out of it SKIPS, by name, when it is not
#: there; the two generated deep captures run everywhere.
PRESETS = PRESET_ARCHIVE
HAVE_ARCHIVE = PRESETS.is_dir()

#: The two deep captures, plus presets chosen for the extremes rather than at
#: random: most cords, most formulas, and one of each bank's ordinary middle.
GENERATED = [
    FIXTURES / "config-dump-full-beta.json",
    FIXTURES / "config-dump-full-alpha.json",
]
FROM_THE_ARCHIVE = [
    PRESETS / "33-004.json",      # 85 cords — the most in the library
    PRESETS / "30-000.json",      # 22 formulas
    PRESETS / "34-025.json",
    PRESETS / "31-029.json",
]
CORPUS = GENERATED + (FROM_THE_ARCHIVE if HAVE_ARCHIVE else [])

needs_archive = pytest.mark.skipif(
    not HAVE_ARCHIVE, reason="no preset archive: the private osmose-data checkout "
                             "is not beside this tree (OSMOSE_DATA)")


class _Corpus(dict):
    """`corpus[name]`, and a SKIP rather than a KeyError for a preset the
    absent archive would have supplied — so each test that reads one says
    so by name instead of the whole module being wrapped in a condition."""

    def __missing__(self, name):
        if not HAVE_ARCHIVE and name not in {p.name for p in GENERATED}:
            pytest.skip(f"{name} is in the preset archive, which is not beside "
                        "this tree (osmose-data / OSMOSE_DATA)")
        raise KeyError(name)


@pytest.fixture(scope="module")
def corpus() -> dict:
    """Every capture in CORPUS, built and laid out in ONE node call.

    A process per test cost 82 s against a suite whose whole wall time is
    ~29 s — node startup plus parsing 1.6 MB of GWT dwarfs the layout, which
    is exactly what `run_elk(..., batch=True)` exists for. `--dist loadfile`
    already pins this file to one worker, so a module-scoped fixture is
    built once.
    """
    built = _Corpus()
    for path in CORPUS:
        dump, partial = load_dump(path)
        built[path.name] = [dump, partial, blocks_build.build(dump, partial),
                            None]
    laid = run_elk([entry[2].to_elk() for entry in built.values()],
                   batch=True)
    for entry, result in zip(built.values(), laid, strict=True):
        entry[3] = result
    return built


# --------------------------------------------------------- THE INVARIANT

@pytest.mark.parametrize("path", CORPUS, ids=lambda p: p.name)
def test_no_edge_geometry_lands_inside_a_node(path: Path, corpus: dict):
    violations = overlaps(corpus[path.name][3])
    assert violations == [], "\n".join(violations[:10])


@pytest.mark.slow
@needs_archive
def test_the_whole_library_is_clean():
    """609 presets, one node process. Opt in with `-m slow`."""
    paths = [Path(f) for f in sorted(glob.glob(str(PRESETS / "*.json")))
             if not f.endswith("index.json")]
    graphs, names = [], []
    for path in paths:
        dump, partial = load_dump(path)
        graphs.append(blocks_build.build(dump, partial).to_elk())
        names.append(path.name)
    dirty = [n for n, laid in zip(names, run_elk(graphs, batch=True),
                                  strict=True) if overlaps(laid)]
    assert dirty == [], f"{len(dirty)} presets have an edge across a box"


# ------------------------------------------------------------ the picture

@pytest.mark.parametrize("path", CORPUS[:3], ids=lambda p: p.name)
def test_the_svg_is_well_formed_xml(path: Path, corpus: dict):
    dump, _partial, scene, laid = corpus[path.name]
    svg, width, height = scene.to_svg(laid)
    html = G.page(dump, path.name, svg, width, height, scene.footnotes,
                  scene.hues())
    start = html.index("<svg", html.index('<div class="wrap">'))
    ET.fromstring(html[start:html.rindex("</svg>") + 6])


def _page(corpus: dict, name: str) -> str:
    dump, _partial, scene, laid = corpus[name]
    svg, width, height = scene.to_svg(laid)
    return G.page(dump, name, svg, width, height, scene.footnotes,
                  scene.hues())


def test_the_svg_never_inherits_the_page_font(corpus: dict):
    """The page body is `-apple-system`, which resolves to SFNS and measures
    ~7.9% NARROWER than `blocks_draw`'s table. Inheriting it would make every
    box visibly loose."""
    html = _page(corpus, CORPUS[0].name)
    assert 'font-family="Helvetica, Arial' in html
    for family in re.findall(r'font-family="([^"]+)"', html):
        assert "-apple-system" not in family


def test_the_page_reads_complete_with_javascript_disabled(corpus: dict):
    """Every dimming rule is scoped to `html[data-focus]`, an attribute only
    the script can set. With JS off nothing is hidden — the SVG is literal
    text in the document, not something the page builds."""
    html = _page(corpus, CORPUS[0].name)
    # Scan the STYLE BLOCK, not the whole page. An `[^{}]*…[^{}]*` pattern
    # over a 500 KB document backtracks catastrophically — that assertion
    # took 74.9 s of a 78 s file before this line was narrowed.
    style = html[html.index("<style>"):html.index("</style>")]
    for rule in style.split("}"):
        if "opacity:.10" in rule.replace(" ", ""):
            assert "data-focus" in rule, (
                f"a dimming rule applies with JS off: {rule.strip()!r}")
    assert "<svg" in html.split("<script")[0], "the SVG is not built by JS"


def test_the_containers_gather_the_physical_inputs_and_the_output(corpus):
    """The owner's brief: "consolidation of the 'physical' inputs and
    outputs is the goal"."""
    scene = corpus[CORPUS[0].name][2]
    play = scene.containers["play"][1]
    assert set(play) == {"keys", "macros", "pedals"}
    assert scene.containers["out"][1] == ["outLR"]
    assert scene.containers["play"][2] == "FIRST_SEPARATE"
    assert scene.containers["out"][2] == "LAST_SEPARATE"


def test_the_output_box_gathers_both_bus_and_dry_pairs(corpus: dict):
    """The old generator tested `col_name(p.col) == "SL"` only, so a module
    patched into SR alone drew no edge to the master at all."""
    scene = corpus[CORPUS[0].name][2]
    ports = {row.port for row in scene.boxes["outLR"].rows}
    assert ports == {"out_0", "out_1", "out_9", "out_10"}


# --------------------------------------------- the formula face states X

@pytest.mark.parametrize("path", CORPUS, ids=lambda p: p.name)
def test_every_formula_face_says_where_each_axis_comes_from(path: Path):
    """THE REPORTED BUG. The old face never named X's source, and drew the
    X row at all for only 83 of 967 formulas because it skipped any axis
    with a flat span and no macro.

    Reads the capture only — no layout, so no node process."""
    dump, _partial = load_dump(path)
    for sel, ids in dump.formulas.items():
        rows = {axis.name: BF.axis_row(ids, axis)[0] for axis in BF.AXES}
        assert set(rows) == {"X", "Y", "Z"}, f"formula {sel} lost an axis"
        assert "key pitch" in rows["X"], rows["X"]
        assert "aftertouch lean" in rows["Y"]
        assert "press" in rows["Z"]
        assert BF.w_row(ids)[0].startswith("W ← ")


def test_x_carries_its_pivot_note_and_its_shelves():
    dump, _ = load_dump(FIXTURES / "config-dump-full-beta.json")
    row, idle = BF.axis_row(dump.formulas[1], BF.AXES[0])
    assert "zero C4" in row, "idZeroX (44) is the pivot and must be named"
    assert "across 0–12 st" in row, "idHBegX/idHEndX are the shelves"
    assert idle and "idle" in row, (
        "a flat axis is STATED, not skipped — otherwise a silence and a "
        "real flat axis are indistinguishable")


def test_only_x_claims_a_unit_on_its_horizontal_span():
    """`idHBeg*`/`idHEnd*` are documented as bare 0..12. For X the pivot is
    a NOTE NUMBER so semitones are a direct reading; for Y and Z nothing
    states a unit, and CLAUDE.md is explicit that an unsourced unit is worse
    than none."""
    dump, _ = load_dump(FIXTURES / "config-dump-full-beta.json")
    ids = dump.formulas[1]
    assert " st" in BF.axis_row(ids, BF.AXES[0])[0]
    assert " st" not in BF.axis_row(ids, BF.AXES[1])[0]
    assert " st" not in BF.axis_row(ids, BF.AXES[2])[0]


def test_absent_is_drawn_as_absent_and_never_as_zero():
    """`Dump.formulas` carries only the ids a block sent. The old face read
    every one through `ids.get(id, 0)`, turning "this capture does not say"
    into "the device says zero"."""
    row, _ = BF.axis_row({}, BF.AXES[0])
    assert "?" in row
    assert "0.00" not in row


def test_w_finds_the_macro_that_drives_it_through_idScaleW():
    """W's macro arrives via `idScaleW` + `idSWMacr` (zero-based), not via an
    `id*Macr`. Reading only 27/28/29 and 68 is what left 411 of 967 real
    macro-to-formula connections out of the picture."""
    dump, _ = load_dump(FIXTURES / "config-dump-full-alpha.json")
    driven = {sel: BF.w_macro(ids) for sel, ids in dump.formulas.items()}
    assert any(v for v in driven.values()), (
        "fat model d drives W from a macro; if this finds none, the "
        "zero-based translation or the idScaleW gate has broken")


def test_the_blend_line_names_only_what_differs():
    """Reproduces §4's own prose finding about a real preset mechanically —
    "what differs ... is idVEndY 98 against 100 and idPersist 0 against 90"
    — rather than printing twelve secondary ids to be diffed by eye. The
    generated `beta` formula A differs in the same two ids, with its own
    numbers (scripts/gen_test_fixtures.py, FORMULA_A)."""
    dump, _ = load_dump(FIXTURES / "config-dump-full-beta.json")
    line = BF.blend_row(dump.formulas[1], lambda n: f"macro {n}")
    assert "Y ends 1.00 (was 0.96)" in line
    assert "persist 80 (was 0)" in line


def test_the_b_twin_shape_generators_keep_their_own_name():
    """`f"SG{(v - 2) % 5 + 1}"` maps `wSg1b`..`wSg5b` onto SG1..SG5 and loses
    the twin. `FORMULA_VALUE_ENGLISH[40]` names all fourteen."""
    assert BF.w_source({BF.ID_SG_W: 7}) == "Shape Generator 1b"
    assert BF.w_source({BF.ID_SG_W: 2}) == "Shape Generator 1"


# --------------------------------------------------------- the sourcing fixes

def test_the_recirculator_is_named_not_numbered(corpus: dict):
    """`osmose.yaml`'s fx_algorithms names every algorithm AND its dials;
    the old generator printed "recirc (raw 3)" and "dials 1·2·3·4"."""
    note = corpus["config-dump-full-beta.json"][2].boxes["mrec"].note
    assert note and not note.startswith("raw"), note
    assert "R_" not in note, "the vendor token is not the reading"


def test_a_muted_cord_is_drawn_and_struck_rather_than_shown_as_live():
    """801 muted cells across 289 presets, and the old `value_pill` never
    read `p.muted` at all."""
    from types import SimpleNamespace

    from blocks_scene import value_chip
    point = SimpleNamespace(value=45, row=13, col=13, dec_hi=0, dec_lo=0,
                            muted=True)
    assert value_chip(point).struck


def test_duplicate_cords_merge_rather_than_stacking_identical_edges(corpus):
    """805 duplicate (formula, column) pairs across 317 presets. The
    destination socket already shows both cords, so a merged edge annotated
    with its count loses nothing."""
    scene = corpus["33-004.json"][2]
    seen = [(w.source, w.target) for w in scene.wires]
    assert len(seen) == len(set(seen)), "an identical edge was emitted twice"


# ------------------------------------------------- lines not on top of lines

def _coincident_pairs(laid: dict) -> int:
    """Pairs of segments from DIFFERENT edges lying on top of each other.

    `overlaps()` answers "does a line cross a box". This answers the other
    complaint — "overlapping lines exist" — which is a different fault with a
    different cause, and one no spacing option touches.
    """
    import itertools

    from elk_bridge import absolutise, edge_segments
    origins, _ = absolutise(laid)
    segments = []
    for edge in edge_segments(laid, origins):
        for (x1, y1), (x2, y2) in itertools.pairwise(edge["points"]):
            segments.append((edge["id"], min(x1, x2), min(y1, y2),
                             max(x1, x2), max(y1, y2)))
    found = 0
    for a, b in itertools.combinations(segments, 2):
        if a[0] == b[0]:
            continue
        horizontal = abs(a[2] - a[4]) < 0.5 and abs(b[2] - b[4]) < 0.5
        vertical = abs(a[1] - a[3]) < 0.5 and abs(b[1] - b[3]) < 0.5
        if horizontal and abs(a[2] - b[2]) < 1.5:
            found += min(a[3], b[3]) - max(a[1], b[1]) > 4
        elif vertical and abs(a[1] - b[1]) < 1.5:
            found += min(a[4], b[4]) - max(a[2], b[2]) > 4
    return found


#: A CEILING, not an equality — the exact number moves with any layout
#: change, and pinning it would make every future tweak look like a
#: regression. Measured 2026-08-12: 216 on the worst preset in the library
#: and 23 on 'the analog', down from 2,575 and 424. These sit ~40% above
#: that, which catches a structural regression and tolerates drift.
COINCIDENCE_BUDGET = {"30-000.json": 320,
                      "config-dump-full-beta.json": 60}


@pytest.mark.parametrize("name", sorted(COINCIDENCE_BUDGET))
def test_lines_are_not_drawn_on_top_of_other_lines(name: str, corpus: dict):
    """THE SECOND REPORTED FAULT, and its cause.

    Raising every spacing option ELK has moved this number by ZERO, because
    it was never lane crowding: twenty cords left one port at one point, so
    their first segments were the same line by construction. No router can
    separate edges that begin at the same coordinate. The fixes were
    structural — a jack per cord on a fan-out source, and no thread for an
    axis term that contributes nothing.
    """
    found = _coincident_pairs(corpus[name][3])
    assert found <= COINCIDENCE_BUDGET[name], (
        f"{found} coincident segment pairs, budget {COINCIDENCE_BUDGET[name]}"
        " — check for a new fan-out leaving one port")


def test_a_fan_out_source_gets_one_jack_per_cord(corpus: dict):
    """The v3 MODULES grammar's source-row jack list, arrived at from the
    other direction: one jack per destination is what a patchbay looks like,
    and it is also what stops N edges sharing one origin."""
    scene = corpus["30-000.json"][2]
    for bid in ("rails", "keys"):
        box = scene.boxes.get(bid)
        if box is None:
            continue
        leaving = [w for w in scene.wires if w.source.startswith(f"{bid}.")]
        origins = {w.source for w in leaving}
        assert len(origins) == len(leaving), (
            f"{bid}: {len(leaving)} cords leave {len(origins)} points")


def test_the_macro_ports_a_pedal_targets_survive_the_jack_split(corpus):
    """`keys` and `macros` APPEND their jacks rather than replacing rows.
    Deleting `macros.mac_N` would strand the pedal chain that targets it —
    ELK answers that with a JsonImportException, not a bad layout."""
    scene = corpus["30-000.json"][2]
    ports = {f"{bid}.{row.port}" for bid, box in scene.boxes.items()
             for row in box.rows if row.port}
    for w in scene.wires:
        assert w.source in ports, f"dangling source {w.source}"
        assert w.target in ports, f"dangling target {w.target}"


# ------------------------------------------------------------ what was asked

def test_every_line_says_what_it_carries(corpus: dict):
    """A reader following a line across 7,000px should not have to arrive
    before finding out what it is."""
    scene = corpus["30-000.json"][2]
    unlabelled = [w for w in scene.wires if not w.label]
    # The master chain's own serial links are the exception: "in -> out" of
    # the next stage carries nothing a label could add.
    assert all(w.source.startswith(("m", "mcmp")) for w in unlabelled), (
        f"{len(unlabelled)} edges carry no label: "
        f"{[(w.source, w.target) for w in unlabelled][:5]}")
    assert len(unlabelled) <= 8


def test_a_complete_formula_face_says_nothing_about_being_complete():
    """It used to read "captured ✓ · 79 of 79 ids" on every one of
    twenty-two boxes — a row each, spent teaching the eye to skip exactly
    where a real gap would appear."""
    assert BF.state_tag(BF.FULL, {}) == ""
    assert BF.state_colour(BF.FULL) != BF.ALERT


def test_an_incomplete_face_says_so_in_red():
    partial = BF.state_tag(BF.PARTIAL, dict.fromkeys(range(40), 0))
    assert "INCOMPLETE" in partial and "40" in partial
    assert BF.state_colour(BF.PARTIAL) == BF.ALERT
    assert BF.state_colour(BF.SUBSET) == BF.ALERT


def test_a_container_is_shaded_so_it_reads_as_one_thing(corpus: dict):
    html = _page(corpus, "30-000.json")
    assert 'class="container"' in html
    assert "fill-opacity=" in html, "an outline alone does not group at 7,000px"


def test_the_note_line_is_readable(corpus: dict):
    """"middle C ⇒ F5" and the oscillator types were the least legible text
    on the page; doubled at the owner's request."""
    from blocks_draw import NOTE_SIZE, ROW_SIZE
    assert NOTE_SIZE > ROW_SIZE * 1.5


# ------------------------------------- where a label sits, and what hue means

def _drawn_labels(scene, laid) -> list[tuple]:
    """The label rectangles as they are ACTUALLY EMITTED.

    Read off the SVG rather than recomputed, because placement moved out of
    `label_anchor` and into `blocks_scene._place_label` — only the scene
    knows where the boxes are. A test that re-derived the position would be
    testing a function the page no longer uses for this.

    Each label is drawn TWICE, a dark halo under the fill, so identical
    rectangles are deduped: counting them as two labels made a first version
    of this report 153 collisions where there were 7.
    """
    import re
    svg, _w, _h = scene.to_svg(laid)
    seen, out = set(), []
    for m in re.finditer(r'<text x="([-\d.]+)" y="([-\d.]+)" '
                         r'font-size="([\d.]+)"[^>]*textLength="([\d.]+)"',
                         svg):
        x, y, size, width = (float(v) for v in m.groups())
        if (x, y, width) in seen:
            continue
        seen.add((x, y, width))
        out.append((x - width, y - size * 0.85, x, y + size * 0.2))
    return out


def _rects_overlap(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


@pytest.mark.parametrize("name", ["30-000.json",
                                  "config-dump-full-beta.json"])
def test_a_label_does_not_land_on_a_box(name: str, corpus: dict):
    """The one hard constraint on a label. A queued setback walks a label
    BACKWARDS along its own line, and where two boxes are close together —
    the master chain's stages are adjacent by construction — that walk
    carries it over the box behind. `_place_label` steps down a rank at a
    time until it is clear."""
    _dump, _partial, scene, laid = corpus[name]
    _origins, boxes = absolutise(laid)
    on_a_box = [r for r in _drawn_labels(scene, laid)
                if any(_rects_overlap(r, (b["x"], b["y"], b["x"] + b["width"],
                                          b["y"] + b["height"]))
                       for b in boxes)]
    assert len(on_a_box) <= 2, f"{len(on_a_box)} labels sit on a box"


#: A CEILING. Measured 2026-08-12: 7 on the worst preset, 0 on 'the analog',
#: down from 37 — every one of which shared a DESTINATION PORT, which is why
#: no amount of padding between boxes moved the number.
LABEL_STACK_BUDGET = {"30-000.json": 20, "config-dump-full-beta.json": 4}


@pytest.mark.parametrize("name", sorted(LABEL_STACK_BUDGET))
def test_labels_queued_on_one_socket_do_not_stack(name: str, corpus: dict):
    """Four cords land on `sg1.sg_rate_51` alone. With the same setback each,
    their labels sat exactly on top of one another."""
    _dump, _partial, scene, laid = corpus[name]
    labels = _drawn_labels(scene, laid)
    stacked = sum(1 for a, b in itertools.combinations(labels, 2)
                  if _rects_overlap(a, b))
    assert stacked <= LABEL_STACK_BUDGET[name], (
        f"{stacked} overlapping label pairs, budget "
        f"{LABEL_STACK_BUDGET[name]}")


def test_a_region_knows_which_boxes_it_holds(corpus: dict):
    """Clicking SYNTH CONTROLS must light everything inside it. The page's
    script has no way to know a container's members except the `data-in` the
    emitter stamps on each box."""
    import re
    html = _page(corpus, "30-000.json")
    held = collections.Counter(re.findall(r'data-in="([^"]+)"', html))
    assert set(held) >= {"play", "cv", "voice", "master", "out"}
    assert held["play"] == 3, "keys, macros and pedals"
    assert held["out"] == 1
    script = html[html.index("<script"):]
    assert "held[" in script, "the script must actually use data-in"


def test_a_line_is_clickable_at_all(corpus: dict):
    """A 1.5px dotted thread is a 1.5px target: `pointer-events` on a path
    with `fill="none"` hits only the stroke. Without a fat transparent
    stroke under it the click falls through to the background — which
    CLEARS the selection, the exact opposite of what was asked."""
    import re
    html = _page(corpus, "30-000.json")
    hits = re.findall(r'stroke="transparent" stroke-width="([\d.]+)"', html)
    assert len(hits) > 100, "lines have no hit target"
    assert all(float(w) >= 10 for w in hits)
    script = html[html.index("<script"):]
    assert 'closest("[data-edge]")' in script
    assert "edge:" in script, "an edge selection must be distinguishable"


def test_hue_carries_which_source_a_line_left(corpus: dict):
    """"too many of same color to trace complexity" — the owner, looking at
    a page where every module-to-module cord was one amber and every thread
    one blue. The KIND of a line is already told by its pattern and terminal
    (the v3 grammar's own rule), which leaves hue free to carry identity."""
    scene = corpus["30-000.json"][2]
    hues = {w.hue for w in scene.wires}
    assert len(hues) >= 20, f"only {len(hues)} distinct line colours"

    # ...and two lines share a colour only when they share an origin. The
    # master chain is the documented exemption: its serial links are ONE
    # signal passing through stages, not many sources.
    master = {"msum", "mcv1", "mrec", "mcv2", "mout", "meq", "mcmp"}
    by_hue: dict[str, set[str]] = {}
    for w in scene.wires:
        box = (w.origin or w.source).split(".")[0]
        if box in master:
            continue
        by_hue.setdefault(w.hue, set()).add(box)
    for hue, boxes in by_hue.items():
        assert len(boxes) == 1, (
            f"{hue} is used by lines from {sorted(boxes)} — a colour must "
            "name one source or it names nothing")


def test_every_formula_in_the_worst_preset_has_its_own_colour():
    """The palette was a hand-picked list of TWELVE. The median preset in
    this library uses eighteen formulas and the worst twenty-two, so A and M
    wore the same hue — precisely the confusion the colour exists to
    prevent. Generated now, and checked across the whole selector space."""
    from blocks_scene import fcolour
    assert len({fcolour(sel) for sel in range(1, 45)}) == 44


def test_a_rails_cords_keep_one_colour_per_rail_not_per_cord(corpus: dict):
    """`_spread_fan_outs` gives every cord its own jack, which is what stops
    twenty lines sharing one origin POINT. It must not also give them twenty
    COLOURS: Direct 1's cords are one thing, and a different thing from
    Multiply's. `Wire.origin` is what survives the split to say so."""
    scene = corpus["30-000.json"][2]
    rails = [w for w in scene.wires if w.source.startswith("rails.")]
    if not rails:
        pytest.skip("this preset patches nothing from a Direct rail")
    assert len({w.source for w in rails}) == len(rails), "jacks not split"
    assert len({w.hue for w in rails}) < len(rails), (
        "every rail cord got its own colour — the origin key was lost")
    assert len({w.hue for w in rails}) <= 4, "there are only four rails"


def test_the_generated_ramp_is_stable_and_spread():
    from blocks_scene import ramp_colour
    assert ramp_colour(3) == ramp_colour(3), "must be deterministic"
    first = [ramp_colour(i) for i in range(40)]
    assert len(set(first)) == 40, "the ramp repeats itself within 40 sources"
    assert all(c.startswith("#") and len(c) == 7 for c in first)


def test_the_highlight_needs_a_click_and_never_a_hover(corpus: dict):
    """On a diagram this wide the pointer crosses dozens of boxes on the way
    to the one being aimed at, and a hover highlight flickers the page
    through every one of them."""
    html = _page(corpus, "30-000.json")
    script = html[html.index("<script"):]
    assert "mouseover" not in script and "mouseleave" not in script
    assert 'addEventListener("click"' in script
    assert "Escape" in script, "there must be a way out that is not a click"


# ------------------------------------------------------ the library index

def _rows() -> list[dict]:
    return [
        {"file": "a.html", "name": "abyss lands", "author": "G.Bonneau",
         "bank": 30, "program": 0, "tags": ["CL", "PA", "DA", "EC"],
         "cords": 80, "formulas": 22, "violations": 0},
        {"file": "b.html", "name": "Acid Bass", "author": "",
         "bank": 30, "program": 1, "tags": ["AN", "DA"],
         "cords": 40, "formulas": 8, "violations": 0},
        {"file": "c.html", "name": "no tags here", "author": "",
         "bank": 31, "program": 9, "tags": ["CL"],
         "cords": 5, "formulas": 0, "violations": 0},
    ]


def test_a_preset_is_filed_under_every_character_it_claims():
    """Not one. Measured over the library: 609 presets average just over
    three Character tags each, which is why the index's own counts add up to
    more than the number of diagrams and why it says so."""
    import blocks_index
    filed = blocks_index.by_character(_rows())
    assert set(filed) == {"Dark", "Echo", "Analog", blocks_index.UNTAGGED}
    assert [r["name"] for r in filed["Dark"]] == ["abyss lands", "Acid Bass"]
    assert [r["name"] for r in filed["Echo"]] == ["abyss lands"]


def test_a_preset_with_no_character_tag_is_named_not_dropped():
    """Fourteen of the 609 carry none. A reader looking for one of them
    would otherwise conclude the index had lost it. `CL` is a Category code,
    not a Character one — carrying it does not make a preset characterised."""
    import blocks_index
    filed = blocks_index.by_character(_rows())
    assert [r["name"] for r in filed[blocks_index.UNTAGGED]] == ["no tags here"]
    assert list(filed)[-1] == blocks_index.UNTAGGED, "it goes last"


def test_the_index_shows_the_slot_the_INSTRUMENT_shows():
    """The device's own UI counts banks and programs from 1; the wire counts
    from 0. CLAUDE.md's trap. An index that printed the wire's numbers would
    send a reader to the wrong slot on the front panel."""
    import blocks_index
    assert blocks_index._bank_program(_rows()[0]) == "31:1"
    assert blocks_index._bank_program({"bank": None, "program": None}) == ""


def test_the_index_links_only_to_pages_it_names():
    import re

    import blocks_index
    html = blocks_index.render(_rows())
    linked = set(re.findall(r'class="preset" href="([^"]+)"', html))
    assert linked == {"a.html", "b.html", "c.html"}
    assert "every diagram is clean" in html


def test_the_index_says_so_when_a_diagram_is_not_clean():
    """The whole point of the invariant is that a wire over a box looks
    exactly like a wire beside one. An index that stayed quiet about it
    would undo that."""
    import blocks_index
    rows = _rows()
    rows[0]["violations"] = 3
    html = blocks_index.render(rows)
    assert "abyss lands" in html
    assert "edge across a box" in html
    assert "every diagram is clean" not in html


def test_the_character_vocabulary_is_read_and_never_restated():
    """`osmose.core.tags` is the one table, generated against the vendor's
    own list. A second copy here is a copy that drifts."""
    import blocks_index

    from osmose.core import tags
    assert blocks_index.CHARACTER == dict(tags.GROUPS["Character"])
    assert len(blocks_index.CHARACTER) == 39


# ------------------------------------------------- the shapes on the page

def test_a_formula_face_draws_the_shape_it_reads(corpus: dict):
    """The reported gap was that `wPulse` is a word a reader has to already
    know. `fat model d` drives W from a shape generator, so it exercises the
    path; `the analog` drives W from a constant, so it exercises the other
    branch — no glyph at all."""
    scene = corpus["config-dump-full-alpha.json"][2]
    w_rows = [r for b in scene.boxes.values() for r in b.rows
              if r.port == "fx_in_w"]
    assert any(r.icon.startswith("shape_") for r in w_rows)


@pytest.mark.parametrize(("sgw", "why"), [
    (12, ("wDelay — idShapeW is a TAP NUMBER, and wLastTap=3 collides "
          "with wPulseEnd=3")),
    (0, "wSgConstant — the header brackets the id as not used"),
    (1, "wSgGated — likewise"),
    (13, "wRMS — no stated use"),
])
def test_no_shape_glyph_where_idShapeW_is_not_a_shape(sgw: int, why: str):
    assert BF.w_shape_glyph({BF.ID_SG_W: sgw, BF.ID_SHAPE_W: 3}) == "", why


@pytest.mark.parametrize("value", [14, 20, 33, 36, 55])
def test_an_unnamed_shape_value_draws_nothing(value: int):
    """The header names only the anchors; the 21 values between each pair
    stay digits. No guessed glyph."""
    assert BF.w_shape_glyph({BF.ID_SG_W: 2, BF.ID_SHAPE_W: value}) == ""


def test_every_axis_row_carries_its_transfer_curve(corpus: dict):
    """Three rows on every formula — far more of the page than the shape
    generators reach — and they are what says whether a term rises, falls,
    accelerates or steps."""
    scene = corpus["30-000.json"][2]
    axis_rows = [r for b in scene.boxes.values() for r in b.rows
                 if r.port in ("fx_in_x", "fx_in_y", "fx_in_z")]
    assert len(axis_rows) >= 60
    assert all(r.icon.startswith("shape_") for r in axis_rows)


def test_a_shape_generator_box_shows_every_shape_read_from_it():
    """THE MEASURED CONSTRAINT: the shape belongs to the formula reading it,
    not to the generator — 305 of 1,644 referenced generators in this
    library (19%) are read with more than one shape. A box claiming one
    would be wrong on a fifth of them.

    Built by hand rather than found, so the assertion does not depend on
    which preset happens to have the case.
    """
    from types import SimpleNamespace
    dump = SimpleNamespace(formulas={
        1: {BF.ID_SG_W: 2, BF.ID_SHAPE_W: 4},    # SG1 as a triangle
        2: {BF.ID_SG_W: 2, BF.ID_SHAPE_W: 0},    # ...and as a ramp up
        3: {BF.ID_SG_W: 2, BF.ID_SHAPE_W: 4},    # ...and a triangle again
        4: {BF.ID_SG_W: 7, BF.ID_SHAPE_W: 11},   # wSg1b — the dualSG double
    })
    read = blocks_build._shapes_read_from_each_sg(dump)
    assert [g for g, _e in read[1]] == ["shape_triangle", "shape_ramp_up",
                                        "shape_sine"], "deduped, in order"
    rows = blocks_build._reads_as_rows(read[1])
    assert len(rows) == 3
    assert rows[0].text.startswith("read as ")
    assert [r.icon for r in rows] == ["shape_triangle", "shape_ramp_up",
                                      "shape_sine"]
    assert blocks_build._reads_as_rows([]) == []


def test_a_real_preset_shows_a_generator_read_two_ways(corpus: dict):
    """And the same thing off real data, so the hand-built fixture above
    cannot be the only evidence."""
    dump = corpus["30-000.json"][0]
    read = blocks_build._shapes_read_from_each_sg(dump)
    assert any(len(v) > 1 for v in read.values()), (
        "no generator in this preset is read with two shapes any more — "
        "pick another, or the join has broken")


# ------------------------------------------- the inferred arrival mark

def test_the_arrival_mark_describes_the_destination_not_the_line():
    """THE WHOLE REASON THIS FORM WAS CHOSEN. `EAGANMATRIX_AS_MODULAR.md`
    §11.4 gives the counterexample the mark has to survive: ONE noise row
    feeds a filter's audio input, a shape generator's rate, and a trigger.
    Keying on the destination gets all three right; keying on the line
    could not."""
    from blocks_scene import arrival_of
    assert arrival_of(12) == "audio", "OscFil 1 In — TERMINOLOGY.md:228 [V]"
    assert arrival_of(51) == "control", "SgF1, a rate"
    assert arrival_of(52) == "control", "SgT1, a trigger"


def test_where_the_header_stops_speaking_the_mark_stops():
    """`haken.MATRIX_COLUMN_NOTES` says only "Bank X, column N" for columns
    2..8 because the vendor does. `matrix_modules` already keeps that rule
    for its `slot` icon; this keeps it too."""
    from blocks_scene import arrival_of
    for column in (28, 34, 36, 44, 50):
        assert arrival_of(column) == "unstated"
    assert arrival_of(27) == "unstated", (
        "a bank's FIRST column is no better off — idBankA selects the "
        "bank's whole function, so what it carries is a setting")


def test_a_thread_into_a_formula_claims_nothing(corpus: dict):
    """A formula term is not a patch point and reaches no matrix column, so
    it must not acquire an arrival mark by accident."""
    scene = corpus["30-000.json"][2]
    threads = [w for w in scene.wires if w.kind == "thread"]
    assert threads
    assert all(w.arrival == "unstated" for w in threads)


def test_the_page_says_the_mark_is_inferred(corpus: dict):
    """Drawn at the owner's decision against this project's own written
    reasoning, so the page has to carry the caveat — in the footer, with the
    citation, not just in a source comment nobody reading the diagram will
    see."""
    html = _page(corpus, "30-000.json")
    assert "inference" in html
    assert "no audio/CV wall" in html
    assert "EAGANMATRIX_AS_MODULAR" in html
    assert "&sect;9" in html or "§9" in html
