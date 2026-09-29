################################################################################
# blocks_build.py — turn one `Dump` into a `Scene`.
#
# Everything here is a READING of the capture. No layout, no drawing: those
# are `elk_bridge.py` and `blocks_draw.py`. See `blocks_scene.py` for the
# container plan and the port-naming rule.
#
# THE SOURCING RULE, applied throughout
#   Where this project already owns the honest word for a value, use it.
#   `matrix_view.reading()` covers all 72 stream-20 ids; `params.loader`
#   covers the ch1 CCs and names every recirculator algorithm and its dials;
#   `matrix_modules` names every module and port. The old generator printed a
#   digit or a guess in ten places where one of those three already had the
#   answer — "encoding 65" for a controller select, "recirc (raw 3)" where
#   the vendor says Analog Echo, "value 5" for a bank the header names, and a
#   routed sustain pedal labelled "unrouted".
#
# NO HARDWARE, NO NETWORK.
################################################################################

import itertools
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import blocks_formula as BF
import matrix_modules as MM
from blocks_draw import Row
from blocks_scene import (
    ARROW_UNSTATED,
    AUDIO,
    BUS,
    CATEGORY_HUE,
    CV_HUE,
    DIM,
    FEEDBACK,
    INK,
    KEYS,
    PEDAL_TO_MACRO,
    Box,
    Scene,
    Wire,
    arrival_of,
    fcolour,
    formula_letter,
    macro_labels,
    macro_name,
    note_name,
    value_chip,
)

from osmose.core import matrix_view as MV
from osmose.core import patch_points as PP
from osmose.params import loader
from osmose.wire import haken as HK
from osmose.wire import haken_header as HH
from osmose.wire.dump import Dump

#: stream-20 ids this reads directly. Each is corroborated in the comment
#: where it is used; ids with no source are not read at all.
ID_BEND_RANGE = int(HK.Mat.BEND_RANGE)          # idBendRange — HakenMidi.h:1231
ID_PRESSURE = HH.value("idPressure")            # a controller select; 127 means
#                                                 channel pressure
ID_MIDDLE_C = HH.value("idMiddleC")             # stream 20. NOT stream 19's
#                                                 idZeroX, which is also 44.
ID_PEDAL_1, ID_PEDAL_2 = int(HK.Mat.PEDAL_1), int(HK.Mat.PEDAL_2)   # HakenMidi.h:1316-7
ID_RECI_TYPE = int(HK.Mat.RECI_TYPE)
ID_ROW_TYP1, ID_ROW_TYP2 = int(HK.Mat.ROW_TYP_1), int(HK.Mat.ROW_TYP_2)
ID_OSC_TYPE = {s: HH.value(f"idOscFilTyp{s}") for s in range(1, 6)}
ID_SG_MODE = {n: HH.value(f"idSgTyp{n}") for n in range(1, 6)}

#: `ccRow` -> the module whose OUTPUT that row carries.
ROW_MODULE = {1: "OscFil1", 2: "OscFil2", 3: "OscFil3", 4: "OscFil4",
              5: "OscFil5", 6: "BankA", 7: "BankB", 8: "BankC"}

#: The four Direct rails, rows 13-16. Most cords START here and the old
#: generator drew no box for any of them.
RAIL_ROWS = {13: "Direct 1", 14: "Direct 2", 15: "NegDirect", 16: "Multiply"}

#: The master chain, in order. `cols` are the matrix columns whose cords are
#: CV into that stage — the old generator funnelled all seven into one
#: `fxcv` node with a single edge to the recirculator, which is wrong for
#: five of them.
MASTER_CHAIN = (
    ("msum", "Σ all voices", ()),
    ("mcv1", "Convolution 1", (2, 3)),
    ("mrec", "Recirculator", (4, 5)),
    ("mcv2", "Convolution 2", (6, 7)),
    ("mout", "Out M", (8,)),
    ("meq", "EQ", ()),
    ("mcmp", "Compressor", ()),
)

_PARAMS = loader.load()


def _cc(dump: Dump, number: int, default: int = 0) -> int:
    return dump.ch1_cc.get(number, default)


def _module_box_id(name: str) -> str:
    return name.replace("/", "").replace(" ", "")


def build(dump: Dump, partial: set[int]) -> Scene:
    scene = Scene()
    for cid, label, constraint in (
            ("play", "SYNTH CONTROLS", "FIRST_SEPARATE"),
            ("cv", "CONTROL — shape generators and formulas", ""),
            ("voice", "VOICE — one per note held", ""),
            ("master", "MASTER — global, once for the instrument", ""),
            ("out", "OUT", "LAST_SEPARATE")):
        scene.containers[cid] = (label, [], constraint)

    points = PP.points(dump.cells)
    by_col: dict[int, list] = {}
    for p in points:
        by_col.setdefault(p.col, []).append(p)
    names = macro_labels(dump)

    _play(scene, dump, names)
    formulas = _cv(scene, dump, partial, names, by_col)
    _voice(scene, dump, by_col, points)
    _master(scene, dump, by_col)
    _out(scene, dump, by_col, points)
    _connect(scene, dump, points, by_col, formulas, names)
    # LAST, so it sees every wire: hue carries which SOURCE a line left,
    # since the kind is already told by pattern and terminal.
    scene.colour_by_source()
    _footnotes(scene, dump, points)
    return scene


# ------------------------------------------------------------------- PLAY

def _play(scene: Scene, dump: Dump, names: dict[str, str]) -> None:
    bend = dump.matrix.get(ID_BEND_RANGE, 96)
    # `Display.cap`: the panel shows min(v, 96) st, and a value past 96 is
    # the preset's own ch1 range on top. Same reading here.
    bend_txt = (f"±{bend} st" if bend <= 96
                else f"±96 st (ch1 {bend - 95})")
    # id 42 is a CONTROLLER SELECT, not an "encoding": the header says
    # the controller for finger pressure is chosen here, 127 meaning channel pressure.
    # `matrix_view.reading` is where that wording lives.
    pressure = MV.reading(ID_PRESSURE, dump.matrix[ID_PRESSURE]) \
        if ID_PRESSURE in dump.matrix else "?"
    middle_c = dump.matrix.get(ID_MIDDLE_C)

    keys = Box(id="keys", title="KEYBOARD", accent=CV_HUE,
               note=(f"middle C ⇒ {note_name(middle_c)}"
                     if middle_c is not None else ""),
               rows=[
                   Row(text="W — 1 while a key is held (the gate)",
                       port="ax_w", side="EAST", icon="node", colour=INK),
                   Row(text=f"X — pitch, lateral {bend_txt}",
                       port="ax_x", side="EAST", icon="node", colour=INK),
                   Row(text="Y — aftertouch lean, 0…1",
                       port="ax_y", side="EAST", icon="node", colour=INK),
                   Row(text=f"Z — press ({pressure})",
                       port="ax_z", side="EAST", icon="node", colour=INK),
               ])
    scene.add(keys, "play")

    macro_rows = []
    for m in range(1, 7):
        key = KEYS[m - 1]
        pct = dump.macros.get(m, 0) / 16256 * 100
        own = names.get(key, "")
        macro_rows.append(Row(
            text=f"{key} · {own or '—'} · {pct:.0f}%",
            port=f"mac_{m}", side="EAST", colour=INK))
    scene.add(Box(id="macros", title="MACRO KNOBS", accent=CV_HUE,
                  rows=macro_rows), "play")

    ped1 = dump.matrix.get(ID_PEDAL_1, 0)
    ped2 = dump.matrix.get(ID_PEDAL_2, 0)
    scene.add(Box(id="pedals", title="PEDALS", accent=CV_HUE, rows=[
        Row(text=f"mod slider → {_pedal_word(ped2, names)}",
            port="ped_slider", side="EAST", colour=INK),
        Row(text=f"pedal jack → {_pedal_word(ped1, names)}",
            port="ped_jack", side="EAST", colour=INK),
    ]), "play")


def _pedal_word(value: int, names: dict[str, str]) -> str:
    """A pedal's destination. The old generator printed
    `raw 64 — unrouted` for the single most ordinary setting there is:
    CC 64 is SUSTAIN, and a routed sustain pedal is not unrouted.
    `matrix_view.reading` names the CC; the macro map names the six that
    are macros."""
    if value in PEDAL_TO_MACRO:
        key = KEYS[PEDAL_TO_MACRO[value] - 1]
        own = names.get(key)
        return f"macro {key}" + (f" ({own})" if own else "")
    return MV.reading(ID_PEDAL_1, value)


# --------------------------------------------------------------------- CV

def _cv(scene: Scene, dump: Dump, partial: set[int], names: dict[str, str],
        by_col: dict[int, list]) -> dict[int, dict[int, int]]:
    read_as = _shapes_read_from_each_sg(dump)
    for sg in range(1, 6):
        f_col, t_col = 51 + 2 * (sg - 1), 52 + 2 * (sg - 1)
        if f_col not in by_col and t_col not in by_col:
            continue
        mode = MV.reading(ID_SG_MODE[sg], dump.matrix[ID_SG_MODE[sg]]) \
            if ID_SG_MODE[sg] in dump.matrix else ""
        rows = [*_reads_as_rows(read_as.get(sg, [])),
                Row(text="rate", port=f"sg_rate_{f_col}", icon="freq",
                    colour=INK, chips=[value_chip(p)
                                       for p in by_col.get(f_col, [])]),
                Row(text="trigger", port=f"sg_trig_{t_col}", icon="trigger",
                    colour=INK, chips=[value_chip(p)
                                       for p in by_col.get(t_col, [])]),
                Row(text="out — read inside a formula as W",
                    port="sg_out", side="EAST", icon="out", colour=DIM)]
        scene.add(Box(id=f"sg{sg}", title=f"SHAPE GEN {sg}", accent=CV_HUE,
                      note=mode, rows=rows), "cv")

    word = lambda n: macro_name(names, n)          # noqa: E731
    for sel in sorted(dump.formulas):
        ids = dump.formulas[sel]
        state = BF.state_of(ids, reconstructed=sel in partial)
        hue = fcolour(sel)
        rows = [Row(text=BF.operator_line(ids), mono=True, colour="#efe5ff")]

        text, idle = BF.w_row(ids)
        rows.append(Row(text=text, port="fx_in_w", colour=INK, dim=idle,
                        icon=BF.w_shape_glyph(ids)))
        for axis in BF.AXES:
            text, idle = BF.axis_row(ids, axis)
            rows.append(Row(text=text, port=f"fx_in_{axis.name.lower()}",
                            colour=INK, dim=idle,
                            icon=BF.axis_curve_glyph(ids, axis)))
        blend = BF.blend_row(ids, word)
        if blend:
            rows.append(Row(text=blend, port="fx_in_bl", colour="#cbb6f0",
                            size=10.5))
        rows.append(Row(text=BF.tail_row(ids), colour="#cbb6f0", size=9.5))
        rows.append(Row(text="value", port="fx_out", side="EAST",
                        icon="out", colour=DIM))
        scene.add(Box(id=f"f{sel}", title=f"FORMULA {formula_letter(sel)}",
                      accent=hue, note=BF.state_tag(state, ids),
                      note_colour=BF.state_colour(state),
                      dashed=state != BF.FULL, rows=rows), "cv")
    return dump.formulas


# ------------------------------------------------------------------ VOICE

def _voice(scene: Scene, dump: Dump, by_col: dict[int, list],
           points: list) -> None:
    wanted: dict[str, list[dict]] = {}
    for record in MM.as_records():
        if record["name"] in ("Master", "Convolution 1", "Convolution 2",
                              "Recirculator"):
            continue                     # those live in MASTER / OUT
        if record["name"].startswith("Shape Gen"):
            continue                     # drawn above, one box each
        used = [p for p in record["ports"] if p["column"] in by_col]
        outputs = [p for p in points
                   if ROW_MODULE.get(p.row) == _module_box_id(record["name"])]
        if used or outputs:
            wanted[record["name"]] = used

    for record in MM.as_records():
        name = record["name"]
        if name not in wanted:
            continue
        bid = _module_box_id(name)
        hue = CATEGORY_HUE.get(record["category"], AUDIO)
        rows = [Row(text=port["label"], port=f"in_{port['column']}",
                    icon=port["icon"], colour=INK,
                    chips=[value_chip(p) for p in by_col[port["column"]]])
                for port in wanted[name]]
        outs = [p for p in points if ROW_MODULE.get(p.row) == bid]
        if outs:
            rows.append(Row(
                text="out → " + ", ".join(
                    sorted({HK.col_name(p.col) for p in outs})),
                port="bus_out", side="EAST", icon="out", colour=BUS))
        scene.add(Box(id=bid, title=name.upper(), accent=hue,
                      note=_module_note(dump, name), rows=rows), "voice")

    _sources(scene, dump, points)


def _module_note(dump: Dump, name: str) -> str:
    if name.startswith("Osc/Filter"):
        slot = int(name[-1])
        poke = ID_OSC_TYPE[slot]
        return MV.reading(poke, dump.matrix[poke]) \
            if poke in dump.matrix else ""
    if name.startswith("Bank "):
        letter = name[-1]
        poke = {"A": 91, "B": 92, "C": 93}[letter]
        return MV.reading(poke, dump.matrix[poke]) \
            if poke in dump.matrix else ""
    return ""


def _sources(scene: Scene, dump: Dump, points: list) -> None:
    """The rows most cords START from, none of which had a box before.

    Rows 13-16 are the Direct rails — measured across the library, Direct 1
    alone is 17,421 cells. `matrix_modules.ROW_ICONS` gives each its glyph.
    """
    live = {p.row for p in points}
    rails = [(row, label) for row, label in RAIL_ROWS.items() if row in live]
    if rails:
        scene.add(Box(
            id="rails", title="RAILS", accent=DIM,
            note="where a cord starts when nothing generates it",
            rows=[Row(text=label, port=f"rail_{row}", side="EAST",
                      icon=MM.row_icon(row), colour=INK)
                  for row, label in rails]), "voice")
    if 0 in live:
        scene.add(Box(id="noise", title="NOISE", accent=DIM,
                      rows=[Row(text="noise samples", port="noise_out",
                                side="EAST", icon=MM.row_icon(0),
                                colour=INK)]), "voice")


# ----------------------------------------------------------------- MASTER

def _master(scene: Scene, dump: Dump, by_col: dict[int, list]) -> None:
    reci = dump.matrix.get(ID_RECI_TYPE)
    for bid, title, cols in MASTER_CHAIN:
        rows = [Row(text="in", port="ms_chain_in", icon="in", colour=DIM)]
        for col in cols:
            if col in by_col:
                rows.append(Row(
                    text=HK.col_name(col), port=f"ms_in_{col}", icon="mix",
                    colour=INK, chips=[value_chip(p) for p in by_col[col]]))
        rows.append(Row(text="out", port="ms_chain_out", side="EAST",
                        icon="out", colour=DIM))
        scene.add(Box(id=bid, title=title, accent=CATEGORY_HUE["mix"],
                      note=_master_note(bid, dump, reci), rows=rows),
                  "master")
    for (a, _t, _c), (b, _t2, _c2) in itertools.pairwise(MASTER_CHAIN):
        scene.link(Wire(f"{a}.ms_chain_out", f"{b}.ms_chain_in",
                        CATEGORY_HUE["mix"]))


def _master_note(bid: str, dump: Dump, reci) -> str:
    if bid == "mrec":
        # `osmose.yaml`'s fx_algorithms names every recirculator algorithm
        # AND its four dials. The old generator printed "recirc (raw 3)" and
        # "dials 1·2·3·4" while this table sat beside it.
        if reci is None:
            return "?"
        for algo in _PARAMS.fx_algorithms:
            if algo.reci_type == reci:
                dials = " · ".join(
                    f"{name} {_cc(dump, 20 + i)}"
                    for i, name in enumerate(algo.dials[:4]))
                return f"{algo.label} — {dials} · mix {_cc(dump, 24)}"
        return MV.reading(ID_RECI_TYPE, reci)
    if bid == "meq":
        return (f"tilt {_cc(dump, 83, 64)} · freq {_cc(dump, 84, 64)} · "
                f"mix {_cc(dump, 85)}")
    if bid == "mcmp":
        return (f"{_cc(dump, 90)} · {_cc(dump, 91)} · {_cc(dump, 92)} · "
                f"mix {_cc(dump, 93)}")
    if bid == "msum":
        return "the SL / SR bus"
    if bid == "mout":
        return "wet ⇄ dry"
    return ""


# -------------------------------------------------------------------- OUT

def _out(scene: Scene, dump: Dump, by_col: dict[int, list],
         points: list) -> None:
    rows = []
    for col, label in ((0, "SL — voice sum, left"),
                       (1, "SR — voice sum, right"),
                       (9, "L — dry left"), (10, "R — dry right")):
        chips = [value_chip(p) for p in by_col.get(col, [])]
        rows.append(Row(text=label, port=f"out_{col}",
                        icon="pan_left" if col in (0, 9) else "pan_right",
                        colour=INK, chips=chips))
    scene.add(Box(id="outLR", title="OUT L / R", accent=BUS,
                  note=f"post gain {_cc(dump, 18)}", rows=rows), "out")
    scene.link(Wire("mcmp.ms_chain_out", "outLR.out_0", BUS))


# ------------------------------------------------------------------ wiring

def _connect(scene: Scene, dump: Dump, points: list, by_col: dict[int, list],
             formulas: dict, names: dict[str, str]) -> None:
    def port_of(col: int) -> str | None:
        """Which box.port a cord landing in `col` reaches."""
        for bid, _t, cols in MASTER_CHAIN:
            if col in cols and f"{bid}.ms_in_{col}" in _ports(scene):
                return f"{bid}.ms_in_{col}"
        if col in (0, 1, 9, 10):
            return f"outLR.out_{col}"
        if 51 <= col <= 60:
            sg = (col - 51) // 2 + 1
            kind = "rate" if col % 2 else "trig"
            candidate = f"sg{sg}.sg_{kind}_{col}"
            return candidate if candidate in _ports(scene) else None
        record = MM.module_for_column(col)
        if not record:
            return None
        candidate = f"{_module_box_id(record[0])}.in_{col}"
        return candidate if candidate in _ports(scene) else None

    merged: dict[tuple[str, str], Wire] = {}

    def add(source: str, target: str, hue: str, *, kind: str = "cable",
            label: str = "", muted: bool = False,
            column: int | None = None) -> None:
        if not source or not target:
            return
        key = (source, target)
        if key in merged:
            merged[key].count += 1
            return
        # The arrival mark describes the DESTINATION COLUMN, which is why
        # it is passed here rather than derived from the target port: a
        # thread into a formula reaches no matrix column at all and stays
        # unstated, which is correct — a formula term is not a patch point.
        merged[key] = Wire(source, target, hue, kind=kind, label=label,
                           muted=muted,
                           arrival=(arrival_of(column) if column is not None
                                    else ARROW_UNSTATED))

    for p in points:
        target = port_of(p.col)
        if not target:
            continue
        # EVERY line says what it carries. A cord's own value is the honest
        # label for it — the destination pill states the same thing, but a
        # reader following a line across 7,000px should not have to arrive
        # before finding out what it is.
        carried = PP.value_name(p.value, p.dec_hi, p.dec_lo)
        kind = PP.value_kind(p.value)
        if kind in ("formula", "formula_prime") and p.value in formulas:
            add(f"f{p.value}.fx_out", target, fcolour(p.value),
                label=formula_letter(p.value), muted=p.muted, column=p.col)
            continue
        source_module = ROW_MODULE.get(p.row)
        if source_module and f"{source_module}.bus_out" in _ports(scene):
            add(f"{source_module}.bus_out", target, AUDIO,
                label=carried, muted=p.muted, column=p.col)
        elif p.row in RAIL_ROWS and f"rails.rail_{p.row}" in _ports(scene):
            add(f"rails.rail_{p.row}", target,
                FEEDBACK if p.row in (15, 16) else CV_HUE,
                label=carried, muted=p.muted, column=p.col)
        elif p.row == 0 and "noise.noise_out" in _ports(scene):
            add("noise.noise_out", target, AUDIO, label=carried,
                muted=p.muted, column=p.col)

    # Voice buses into the master sum — BOTH SL and SR. The old generator
    # tested `col_name(p.col) == "SL"` only, so a module patched into SR
    # alone drew no edge at all; cols 0 and 1 carry 3,548 and 3,582 cells
    # across the library.
    for p in points:
        module = ROW_MODULE.get(p.row)
        if module and p.col in (0, 1) and f"{module}.bus_out" in _ports(scene):
            add(f"{module}.bus_out", "msum.ms_chain_in", BUS,
                label=HK.col_name(p.col), muted=p.muted, column=p.col)

    # The axis and macro feeds into each formula. Drawn as THREADS, not
    # cables: they are what drives a term, not what it carries.
    for sel, ids in sorted(formulas.items()):
        if f"f{sel}.fx_in_w" not in _ports(scene):
            continue
        for axis in BF.AXES:
            lower = axis.name.lower()
            # ONLY where the term is live. Every formula's X comes from key
            # pitch by construction, so drawing that for all of them states
            # one obvious fact N times — and MEASURED on presets/30-000, 43
            # of 66 axis terms are idle, so most of those lines said "this
            # contributes nothing". They were also 38% of all edges and,
            # leaving three points, the single biggest source of lines drawn
            # on top of each other: 2,575 coincident segment pairs, halved
            # by this one change. The face still states the source in words
            # for every axis, live or not.
            if not BF.axis_row(ids, axis)[1]:
                add(f"keys.ax_{lower}", f"f{sel}.fx_in_{lower}", CV_HUE,
                    kind="thread", label=axis.name)
            macro = BF.axis_macro(ids, axis)
            if macro and 1 <= macro <= 6:
                add(f"macros.mac_{macro}", f"f{sel}.fx_in_{lower}", CV_HUE,
                    kind="thread", label=f"{KEYS[macro - 1]}→{axis.name}")
        sg_value = ids.get(BF.ID_SG_W)
        if sg_value == 1:
            add("keys.ax_w", f"f{sel}.fx_in_w", CV_HUE, kind="thread",
                label="W gate")
        elif sg_value is not None and 2 <= sg_value <= 11:
            sg = (sg_value - 2) % 5 + 1
            if f"sg{sg}.sg_out" in _ports(scene):
                add(f"sg{sg}.sg_out", f"f{sel}.fx_in_w", CV_HUE,
                    kind="thread", label=f"SG{sg}")
        w_macro = BF.w_macro(ids)
        if w_macro and 1 <= w_macro <= 6:
            add(f"macros.mac_{w_macro}", f"f{sel}.fx_in_w", CV_HUE,
                kind="thread", label=f"{KEYS[w_macro - 1]}→W")
        blend = BF.blend_macro(ids)
        if blend and 1 <= blend <= 6 and f"f{sel}.fx_in_bl" in _ports(scene):
            add(f"macros.mac_{blend}", f"f{sel}.fx_in_bl", CV_HUE,
                kind="thread", label=f"{KEYS[blend - 1]}→blend")

    # The pedals reach their macro. A CHAIN: a control acting on a control.
    for value, port in ((dump.matrix.get(ID_PEDAL_2, 0), "ped_slider"),
                        (dump.matrix.get(ID_PEDAL_1, 0), "ped_jack")):
        if value in PEDAL_TO_MACRO:
            add(f"pedals.{port}", f"macros.mac_{PEDAL_TO_MACRO[value]}",
                CV_HUE, kind="chain",
                label=KEYS[PEDAL_TO_MACRO[value] - 1])

    scene.wires.extend(merged.values())
    _spread_fan_outs(scene)


#: Boxes whose rows are a plain list of what leaves them, so REPLACING that
#: list with one row per cord loses nothing.
_JACK_REPLACE = ("rails", "noise")

#: Boxes whose rows say something a jack list would throw away — the axis
#: descriptions, the knob names and their live values — so the jacks are
#: APPENDED and the original rows keep their ports. That matters beyond
#: tidiness: a pedal chain TARGETS `macros.mac_N`, and deleting those ports
#: leaves ELK with a dangling reference and an import exception.
_JACK_APPEND = ("keys", "macros")

#: Below this, one row per source reads better than one row per cord.
_JACK_LIST_FLOOR = 3


def _spread_fan_outs(scene: Scene) -> None:
    """Give a fan-out source ONE PORT PER CORD instead of one per rail.

    THE MEASUREMENT THIS EXISTS FOR. `presets/30-000.json` had **2,575 pairs
    of segments belonging to different edges lying on top of each other** —
    the "overlapping lines" the owner reported. Raising every spacing option
    ELK has changed that number by ZERO, because the cause was never lane
    crowding: twenty cords left `rails.rail_13` from a single point, so their
    first segments were the same line by construction. No router can separate
    edges that start at the same coordinate.

    Splitting that one port into twenty took the count to 242 — with the
    idle-axis threads dropped as well, a 91% reduction from 2,575.

    This is also the source-row JACK LIST from the removed v3 MODULES
    grammar, arrived at from the opposite direction: `SourceModuleBox.qml`
    drew one jack per destination because that is what a patchbay looks
    like. It turns out to be what the router needs, too.
    """
    for bid in _JACK_REPLACE + _JACK_APPEND:
        box = scene.boxes.get(bid)
        if not box:
            continue
        leaving = [w for w in scene.wires if w.source.startswith(f"{bid}.")]
        if len(leaving) <= max(len(box.rows), _JACK_LIST_FLOOR):
            continue
        was = {row.port: row for row in box.rows}
        jacks = []
        for i, w in enumerate(leaving):
            origin = was.get(w.source.split(".", 1)[1])
            name = _jack_name(origin)
            jacks.append(Row(text=f"{name} → {w.target.split('.')[0]}",
                             port=f"jack{i}", side="EAST",
                             icon=origin.icon if origin else "node",
                             colour=INK))
            w.origin = w.source          # keeps the colour key — see Wire
            w.source = f"{bid}.jack{i}"
        if bid in _JACK_REPLACE:
            box.rows = jacks
        else:
            # Keep the descriptions AND their ports — see `_JACK_APPEND`.
            box.rows = [*box.rows, *jacks]


def _jack_name(origin) -> str:
    """The short name a jack row leads with — "X", "i", "Direct 1".

    Taken from the FIRST field of the row it replaces, because those rows
    read "X — pitch, lateral ±96 st" and "i · cutoff · 42%": a jack list
    wants the handle, not the whole sentence.
    """
    if origin is None:
        return "?"
    head = origin.text.split(" — ")[0].split(" · ")[0]
    return head.strip() or "?"


def _ports(scene: Scene) -> set[str]:
    return {f"{bid}.{row.port}" for bid, box in scene.boxes.items()
            for row in box.rows if row.port}


def _footnotes(scene: Scene, dump: Dump, points: list) -> None:
    """What the picture cannot show, said in words UNDER it.

    `ghost` and `parked` used to be graph nodes held in place by an
    invisible edge, which distorts the layout to say something that is not a
    connection.
    """
    referenced = {p.value for p in points
                  if PP.value_kind(p.value) in ("formula", "formula_prime")}
    missing = sorted(referenced - set(dump.formulas))
    if missing:
        scene.footnotes.append(
            "Not in this capture: formula "
            + ", ".join(formula_letter(v) for v in missing)
            + " — a cord names it, but no block for it was read.")

    live = {p.row for p in points}
    for poke, rows, what in ((ID_ROW_TYP1, (9, 10), "row 1"),
                             (ID_ROW_TYP2, (11, 12), "row 2")):
        if any(r in live for r in rows):
            continue
        # WHAT those rows ARE is a setting, not a constant. Measured across
        # the library: id 106 is `Tap 1 and Tap 2` on 317 of 609 presets and
        # `Audio L and R` on 291 — so the old hardcoded "Audio In L/R rows"
        # was wrong more often than right.
        named = MV.reading(poke, dump.matrix[poke]) \
            if poke in dump.matrix else "not stated in this capture"
        scene.footnotes.append(f"No cords on {what} ({named}).")


def _shapes_read_from_each_sg(dump: Dump) -> dict[int, list[tuple[str, str]]]:
    """`SG number -> [(glyph, English), ...]`, every DISTINCT shape any
    formula reads from that generator.

    A LIST, NOT A VALUE, and that is the whole point. The shape is not a
    property of the generator — `docs/terminology.yaml:519-529`: it "is
    chosen PER USE by each formula reading it". Measured across the
    library, 305 of 1,644 referenced generators (19%) are read with more
    than one shape: 276 with two, 24 with three, four with four, one with
    five. A box claiming one shape would be wrong on a fifth of them.

    Ordered by first appearance so the same preset always renders the same
    way, and deduped so two formulas reading the same shape say it once.
    """
    found: dict[int, list[tuple[str, str]]] = {}
    for _sel, ids in sorted(dump.formulas.items()):
        sgw = ids.get(BF.ID_SG_W)
        if sgw is None or sgw not in PP._SGW_SHAPE_GENERATORS:
            continue
        glyph = BF.w_shape_glyph(ids)
        if not glyph:
            continue
        # `wSg1b`..`wSg5b` (7..11) are the dualSG doubles of 1..5.
        number = (sgw - 2) % 5 + 1
        english = PP._SG_SHAPE_ENGLISH.get(ids.get(BF.ID_SHAPE_W, -1), "")
        entry = (glyph, english)
        if entry not in found.setdefault(number, []):
            found[number].append(entry)
    return found


def _reads_as_rows(shapes: list[tuple[str, str]]) -> list[Row]:
    """The SG box's own "read as" rows — one per distinct shape, so a
    generator read three ways shows three."""
    if not shapes:
        return []
    return [Row(text=("read as " if i == 0 else "        ") + english,
                icon=glyph, colour=DIM, size=10.5 * 1.2)
            for i, (glyph, english) in enumerate(shapes)]
