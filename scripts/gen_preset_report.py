#!/usr/bin/env python3
"""Render a preset as a self-contained HTML "patch sheet".

Purpose: one document per preset — masthead (name, author, tags), the six
macro knobs as the control text names them, the config rack englishified
(slot types, banks, shape generators, playing params), the master strip
(EQ / compressor / recirculator dials), the MATRIX drawn as a pin grid, a
derived signal-topology graph (module→module cords only), the full cord
list, and a face for every formula the capture holds — axis maps drawn as
the shelf/ramp graphs they are.

Usage:
    python3 scripts/gen_preset_report.py presets/30-051.json [-o OUT.html]

The positional argument is any capture scripts/preset_capture.py can
read — an archive entry (`presets/<bank>-<program>.json`, with or without a
raw capture) or a bare list of raw messages
(`tests/fixtures/config-dump-*.json`, as scripts/
capture_formula_geometry.py writes them). See that module's header for the
three shapes and how they are told apart.

NO HARDWARE, NO NETWORK.  Vocabulary comes from osmose.wire.haken /
matrix_names, osmose.core.patch_points and osmose.core.config_fields — the
same tables the panel draws from, so this report cannot drift from the app.
"""

import argparse
import html
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from preset_capture import load_dump  # noqa: E402

from osmose.core import config_fields as CF  # noqa: E402
from osmose.core import patch_points as PP  # noqa: E402
from osmose.wire import haken as HK  # noqa: E402
from osmose.wire import matrix_names as MN  # noqa: E402
from osmose.wire.dump import Dump  # noqa: E402

# ---------------------------------------------------------------- palette

INK = "#dbe2ea"
DIM = "#8b98a9"
FAINT = "#5c6879"
LINE = "#2d3646"
PANEL = "#161b22"
CARD = "#10151d"
KIND_COLOUR = {
    "formula": "#c792ea",
    "formula_prime": "#e0aaff",
    "axis": "#5cc8ff",
    "decimal": "#e8b64c",
    "constant": "#e8b64c",
    "power": "#ff9d6e",
    "none": "#3a4557",
}

MULT = ["×0.001", "×0.01", "×0.1", "×1", "×10", "×100", "×1000", "×1"]
TRANS_YZ = ["linear", "S-curve", "squared", "square root", "2-step", "3-step"]
AXIS_MODE = ["continuous", "initial", "derivative", "relative/release-F",
             "cont-NT/release-P"]
OPERATORS = ["fAdd", "fWMul", "fZMul", "fPairMul", "fPairAdd"]
# Recirculator type order is UNVERIFIED against the wire — raw value shown too.
RECIRC = ["Short reverb", "Long reverb", "Mod delay", "Swept echo",
          "Analog echo", "LPF echo", "HPF echo"]

# formula twin ids: primary -> secondary (the BLEND's B side)
TWINS = {42: 73, 45: 75, 46: 76, 51: 77, 52: 78, 58: 79, 59: 80,
         63: 81, 48: 82, 96: 97, 13: 14, 56: 100, 57: 101}

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]



def note_name(nn: int) -> str:
    return f"{NOTE_NAMES[nn % 12]}{nn // 12 - 1}"


def esc(s: object) -> str:
    return html.escape(str(s))


# ---------------------------------------------------------------- widgets

def knob(label: str, value: int, hi: int = 127, sub: str = "",
         colour: str = "#5cc8ff") -> str:
    """A small SVG arc dial."""
    frac = 0 if hi == 0 else max(0.0, min(1.0, value / hi))
    sweep = 270 * frac
    import math
    a0 = math.radians(135)
    a1 = math.radians(135 + sweep)
    cx, cy, r = 30, 30, 22

    def pt(a: float) -> str:
        return f"{cx + r * math.cos(a):.1f} {cy + r * math.sin(a):.1f}"

    large = 1 if sweep > 180 else 0
    return (
        f'<div class="knob"><svg viewBox="0 0 60 74" width="76">'
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{LINE}" stroke-width="5"/>'
        f'<path d="M {pt(a0)} A {r} {r} 0 {large} 1 {pt(a1)}" fill="none" '
        f'stroke="{colour}" stroke-width="5" stroke-linecap="round"/>'
        f'<text x="30" y="34" text-anchor="middle" font-size="11" fill="{INK}">{esc(sub or value)}</text>'
        f'<text x="30" y="68" text-anchor="middle" font-size="9.5" fill="{DIM}">{esc(label)}</text>'
        f"</svg></div>"
    )


def axis_map(vbeg: int, vend: int, hbeg: int, hend: int, trans: str,
             neg_beg: bool, neg_end: bool) -> str:
    """The shelf/ramp graph an axis mapper IS (v in 0..100, h in 0..12)."""
    w, h = 150, 64
    pad = 8
    def x(hp: float) -> float:
        return pad + (w - 2 * pad) * hp / 12
    def y(vp: float) -> float:
        return h - pad - (h - 2 * pad) * vp / 100
    x0, x1 = x(hbeg), x(hend)
    y0, y1 = y(vbeg), y(vend)
    mid = "" if trans != "squared" else f" Q {x0 + (x1 - x0) * 0.7:.0f} {y0:.0f}"
    path = (f"M {pad} {y0:.0f} H {x0:.0f}"
            + (f"{mid} {x1:.0f} {y1:.0f}" if mid else f" L {x1:.0f} {y1:.0f}")
            + f" H {w - pad}")
    sign = ("−" if neg_beg else "") + ("→−" if neg_end else "")
    return (
        f'<svg viewBox="0 0 {w} {h}" width="{w}" class="amap">'
        f'<rect x="0" y="0" width="{w}" height="{h}" rx="6" fill="{CARD}" stroke="{LINE}"/>'
        f'<path d="{path}" fill="none" stroke="#c792ea" stroke-width="2"/>'
        f'<circle cx="{x0:.0f}" cy="{y0:.0f}" r="2.6" fill="#c792ea"/>'
        f'<circle cx="{x1:.0f}" cy="{y1:.0f}" r="2.6" fill="#c792ea"/>'
        + (f'<text x="{w-10}" y="12" text-anchor="end" font-size="9" fill="#ff9d94">{sign}</text>' if sign else "")
        + "</svg>"
    )


# ---------------------------------------------------------------- sections

def masthead(d: Dump, source: str) -> str:
    lines = d.macro_names or []
    author = next((ln[2:] for ln in lines if ln.startswith("A=")), "")
    tagline = next((ln[2:] for ln in lines if ln.startswith("C=")), "")
    tags = tagline.split("_") if tagline else []
    chips = "".join(f'<span class="pill">{esc(t)}</span>' for t in tags)
    return (
        f'<header><h1>{esc(d.preset_name or "(unnamed)")}'
        f'<small>{esc(author)} · firmware {d.firmware_text if hasattr(d, "firmware_text") else d.firmware}'
        f" · {d.message_count} messages · streams {sorted(d.streams_seen)}"
        f" · source {esc(source)}</small></h1>"
        f'<div class="tags">{chips}</div></header>'
    )


def macro_row(d: Dump) -> str:
    lines = d.macro_names or []
    names = {}
    for ln in lines:
        if "=" in ln and not ln.startswith(("A=", "C=")):
            for part in ln.split():
                if "=" in part:
                    key, val = part.split("=", 1)
                    names[key] = val.split("_")[0]
    keys = ["i", "ii", "iii", "iv", "v", "vi"]
    knobs = "".join(
        knob(f"{k} · {names.get(k, '—')}", d.macros.get(n + 1, 0), hi=16256,
             sub=f"{d.macros.get(n + 1, 0) / 16256 * 100:.0f}%", colour="#5cc8ff")
        for n, k in enumerate(keys))
    gen = "".join(f'<span class="pill">{esc(k)} = {esc(v)}</span>'
                  for k, v in names.items() if k not in keys)
    extended = {n: v for n, v in d.macros.items() if n > 6 and v != 64 * 128}
    ext = ('<p class="note">extended macros off-centre: '
           + ", ".join(f"m{n}={v}" for n, v in sorted(extended.items()))
           + "</p>") if extended else ""
    return (f'<section><h2>MACROS — the six knobs, as this preset names them</h2>'
            f'<div class="krow">{knobs}</div>{gen and f"<p class=note>generic controllers: {gen}</p>"}{ext}</section>')


def rack(d: Dump) -> str:
    readings = {f["pokeId"]: f for f in CF.config_fields(matrix=d.matrix)}

    def cell(pid: int, fallback_label: str = "") -> str:
        f = readings.get(pid)
        if f:
            label, reading = f["label"], f.get("reading") or f.get("value")
        else:
            label = fallback_label or MN.matrix_name(pid) or f"id {pid}"
            reading = d.matrix.get(pid, "—")
        return (f'<div class="cfg"><span>{esc(label)}</span>'
                f"<b>{esc(reading)}</b></div>")

    slots = "".join(cell(72 + n) + cell(77 + n) for n in range(5))
    banks = "".join(cell(pid) for pid in (91, 92, 93, 64, 65, 70, 71, 99, 98))
    sgs = "".join(cell(pid) for pid in (100, 101, 102, 103, 104, 105, 106, 107))

    bend = d.matrix.get(40, 96)
    bend_txt = (f"{bend} st" if bend <= 96
                else f"96 st : ch1 {bend - 95} (MPE+)")
    mono = d.matrix.get(9, 0)
    playing = (
        f'<div class="cfg"><span>Bend range (id 40)</span><b>{bend_txt}</b></div>'
        f'<div class="cfg"><span>Middle C (id 44)</span>'
        f'<b>{note_name(d.matrix.get(44, 60))} ({d.matrix.get(44, 60) - 60:+d} st)</b></div>'
        f'<div class="cfg"><span>Mono interval (id 48)</span><b>{d.matrix.get(48, 0)}</b></div>'
        f'<div class="cfg"><span>Mono function (id 46)</span><b>{d.matrix.get(46, 0)}{" · off" if not mono else ""}</b></div>'
        f'<div class="cfg"><span>Pressure enc. (id 42)</span>'
        f'<b>{d.matrix.get(42, 0)}{" (MPE+)" if d.matrix.get(42) == 70 else ""}</b></div>'
        f'<div class="cfg"><span>Pedal 1 → (id 52)</span><b>{_pedal(d.matrix.get(52, 0))}</b></div>'
        f'<div class="cfg"><span>Mod slider → (id 53)</span><b>{_pedal(d.matrix.get(53, 0))}</b></div>'
    )
    reci = d.matrix.get(62, 0)
    reci_txt = (f"{RECIRC[reci]} [order unverified]" if 0 <= reci < len(RECIRC)
                else str(reci))
    fx = (f'<div class="cfg"><span>Recirculator (id 62)</span><b>{esc(reci_txt)} · raw {reci}</b></div>'
          f'<div class="cfg"><span>Recirc cols → dials (ids 3/4)</span>'
          f'<b>{d.matrix.get(3, 0)} / {d.matrix.get(4, 0)}</b></div>')
    return (
        "<section><h2>THE RACK — what is loaded in each bay (stream 20)</h2>"
        '<div class="rackgrid">'
        f'<div class="rackpanel"><h3>OSC / FILTER SLOTS 1–5</h3>{slots}</div>'
        f'<div class="rackpanel"><h3>BANKS A · B · C</h3>{banks}</div>'
        f'<div class="rackpanel"><h3>SHAPE GENERATORS + TIME</h3>{sgs}</div>'
        f'<div class="rackpanel"><h3>PLAYING</h3>{playing}</div>'
        f'<div class="rackpanel"><h3>FX STRUCTURE</h3>{fx}</div>'
        "</div></section>")


def _pedal(v: int) -> str:
    return {12: "macro i", 13: "macro ii", 14: "macro iii", 15: "macro iv",
            16: "macro v", 17: "macro vi"}.get(v, str(v))


def master_strip(d: Dump) -> str:
    cc = d.ch1_cc
    groups = [
        ("EQ", [(83, "tilt (64=flat)"), (84, "freq"), (85, "mix")], "#8ce99a"),
        ("COMP / OUT", [(90, "thr·drv"), (91, "atk·cut"), (92, "rat·mkp"),
                        (93, "mix"), (26, "pre gain"), (18, "post gain")], "#8ce99a"),
        ("RECIRC DIALS", [(20, "dial 1"), (21, "dial 2"), (22, "dial 3"),
                          (23, "dial 4"), (24, "mix")], "#e8b64c"),
    ]
    out = []
    for title, items, colour in groups:
        ks = "".join(knob(lbl, cc.get(n, 0), colour=colour) for n, lbl in items)
        out.append(f'<div class="mgroup"><h3>{title}</h3><div class="krow">{ks}</div></div>')
    return ("<section><h2>MASTER STRIP — the ch1 knobs (raw 0–127; "
            "few have published units)</h2>"
            f'<div class="mstrip">{"".join(out)}</div></section>')


def grid_svg(d: Dump) -> str:
    pts = PP.points(d.cells)
    rows = sorted({p.row for p in pts})
    cols = sorted({p.col for p in pts})
    cw, ch, left, top = 66, 34, 96, 66
    w = left + len(cols) * cw + 12
    h = top + len(rows) * ch + 12
    out = [f'<svg viewBox="0 0 {w} {h}" style="max-width:100%">']
    out.append(f'<rect width="{w}" height="{h}" rx="10" fill="{PANEL}"/>')
    for i, c in enumerate(cols):
        x = left + i * cw + cw / 2
        out.append(f'<text x="{x}" y="{top - 40}" text-anchor="middle" font-size="10" '
                   f'fill="{DIM}" transform="rotate(-38 {x} {top - 40})">{esc(HK.col_name(c))}</text>')
    for j, r in enumerate(rows):
        y = top + j * ch + ch / 2
        out.append(f'<text x="{left - 10}" y="{y + 3}" text-anchor="end" font-size="11" '
                   f'fill="{INK}">{esc(HK.row_name(r))}</text>')
        out.append(f'<line x1="{left}" y1="{top + j * ch}" x2="{w - 12}" '
                   f'y2="{top + j * ch}" stroke="{LINE}" stroke-width="0.5"/>')
    for i in range(len(cols) + 1):
        out.append(f'<line x1="{left + i * cw}" y1="{top}" x2="{left + i * cw}" '
                   f'y2="{h - 12}" stroke="{LINE}" stroke-width="0.5"/>')
    for p in pts:
        i, j = cols.index(p.col), rows.index(p.row)
        x, y = left + i * cw + cw / 2, top + j * ch + ch / 2
        colour = KIND_COLOUR.get(PP.value_kind(p.value), "#3a4557")
        label = PP.short_value_name(p.value, p.dec_hi, p.dec_lo) \
            if hasattr(PP, "short_value_name") else PP.value_name(p.value, p.dec_hi, p.dec_lo)
        dash = ' stroke-dasharray="3 2"' if p.muted else ""
        fill = "none" if p.muted else colour
        tcol = "#0d1117" if not p.muted else colour
        out.append(f'<rect x="{x - 27}" y="{y - 12}" width="54" height="24" rx="12" '
                   f'fill="{fill}" stroke="{colour}"{dash}/>')
        out.append(f'<text x="{x}" y="{y + 4}" text-anchor="middle" font-size="10.5" '
                   f'font-weight="600" fill="{tcol}">{esc(label)}</text>')
    out.append("</svg>")
    legend = "".join(
        f'<span><i style="background:{c}"></i>{k.replace("_", " ")}</span>'
        for k, c in KIND_COLOUR.items() if k != "none")
    s = PP.summary(d.cells)
    return ("<section><h2>THE MATRIX — every pin in this preset</h2>"
            f'<p class="note">{s["connections"]} cords · {s["rows"]} rows · '
            f'{s["columns"]} columns · {s["muted"]} muted</p>'
            f'<div class="card">{"".join(out)}'
            f'<div class="legend">{legend}</div></div></section>')


COL_MODULE = {}
for _c in range(61):
    _n = HK.col_name(_c)
    if _n.startswith("OscFil"):
        COL_MODULE[_c] = "OscFil" + _n[-1]
    elif _n[0] in "ABC" and _n[1:].isdigit():
        COL_MODULE[_c] = "Bank" + _n[0]
    elif _n.startswith(("SgF", "SgT")):
        COL_MODULE[_c] = "SG" + _n[-1]
    else:
        COL_MODULE[_c] = "Master"

ROW_MODULE = {0: "Noise", 1: "OscFil1", 2: "OscFil2", 3: "OscFil3",
              4: "OscFil4", 5: "OscFil5", 6: "BankA", 7: "BankB", 8: "BankC",
              9: "AudioIn", 10: "AudioIn", 11: "Sub", 12: "Sub"}


def topology(d: Dump) -> str:
    pts = PP.points(d.cells)
    audio = [p for p in pts if p.row in ROW_MODULE]
    param = [p for p in pts if p.row not in ROW_MODULE]
    nodes: dict[str, int] = {}
    for p in audio:
        nodes.setdefault(ROW_MODULE[p.row], 0)
        nodes.setdefault(COL_MODULE[p.col], 0)
    for p in param:
        nodes.setdefault(COL_MODULE[p.col], 0)
        nodes[COL_MODULE[p.col]] += 1
    readings = {f["pokeId"]: f.get("reading", "") for f in CF.config_fields(matrix=d.matrix)}
    sub = {f"OscFil{n}": readings.get(71 + n, "") for n in range(1, 6)}

    lanes = [["Noise", "AudioIn", "Sub"],
             ["OscFil1", "OscFil2", "OscFil3", "OscFil4", "OscFil5"],
             ["BankA", "BankB", "BankC", "SG1", "SG2", "SG3", "SG4", "SG5"],
             ["Master"]]
    pos = {}
    for lx, lane in enumerate(lanes):
        present = [n for n in lane if n in nodes]
        for ly, n in enumerate(present):
            pos[n] = (60 + lx * 250, 60 + ly * 74)
    w = 60 + 4 * 250
    h = max((y for _, y in pos.values()), default=60) + 90
    out = [(f'<svg viewBox="0 0 {w} {h}" style="max-width:100%">'
            f'<defs><marker id="tp" markerWidth="8" markerHeight="8" refX="7" refY="4" '
            f'orient="auto"><path d="M0,0L8,4L0,8z" fill="#e8b64c"/></marker></defs>'
            f'<rect width="{w}" height="{h}" rx="10" fill="{PANEL}"/>')]
    for p in audio:
        a, b = ROW_MODULE[p.row], COL_MODULE[p.col]
        if a not in pos or b not in pos or a == b:
            continue
        (x1, y1), (x2, y2) = pos[a], pos[b]
        label = PP.value_name(p.value, p.dec_hi, p.dec_lo)
        out.append(f'<path d="M {x1 + 170} {y1 + 24} C {x1 + 215} {y1 + 24}, '
                   f'{x2 - 45} {y2 + 24}, {x2 - 4} {y2 + 24}" fill="none" '
                   f'stroke="#e8b64c" stroke-width="1.6" marker-end="url(#tp)" opacity="0.85"/>')
        out.append(f'<text x="{(x1 + x2 + 170) / 2}" y="{(y1 + y2) / 2 + 18}" '
                   f'text-anchor="middle" font-size="9" fill="#e8b64c">{esc(label)}</text>')
    selfloops = [p for p in audio if ROW_MODULE[p.row] == COL_MODULE[p.col]]
    for name, (x, y) in pos.items():
        extra = esc(sub.get(name, "") or "")
        pc = nodes.get(name, 0)
        loop = any(ROW_MODULE.get(p.row) == name == COL_MODULE[p.col] for p in selfloops)
        out.append(f'<rect x="{x}" y="{y}" width="170" height="48" rx="9" '
                   f'fill="{CARD}" stroke="{"#ff7a6e" if loop else "#3a4557"}"/>')
        out.append(f'<text x="{x + 85}" y="{y + 20}" text-anchor="middle" '
                   f'font-size="12" fill="{INK}">{esc(name)}</text>')
        out.append(f'<text x="{x + 85}" y="{y + 35}" text-anchor="middle" '
                   f'font-size="9" fill="{DIM}">{extra}'
                   f'{(" · " if extra and pc else "")}{f"{pc} value cords" if pc else ""}'
                   f'{" · SELF-FEEDBACK" if loop else ""}</text>')
    out.append("</svg>")
    return ("<section><h2>SIGNAL TOPOLOGY — module→module cords only "
            "(value cords counted per module)</h2>"
            f'<div class="card">{"".join(out)}</div></section>')


def cord_list(d: Dump) -> str:
    pts = PP.points(d.cells)
    rows = []
    for p in pts:
        colour = KIND_COLOUR.get(PP.value_kind(p.value), INK)
        rows.append(
            f"<tr{' class=muted' if p.muted else ''}>"
            f"<td>{esc(HK.row_name(p.row))}</td><td>→ {esc(HK.col_name(p.col))}</td>"
            f'<td style="color:{colour}">{esc(PP.value_name(p.value, p.dec_hi, p.dec_lo))}'
            f'{" [muted]" if p.muted else ""}</td>'
            f'<td class="dim">({p.row},{p.col})</td></tr>')
    return ("<section><h2>EVERY CORD</h2><div class='card'><table>"
            "<tr><th>row</th><th>column</th><th>pin value</th><th>cell</th></tr>"
            + "".join(rows) + "</table></div></section>")


def _fmt(ids: dict[int, int], pid: int, kind: str = "raw") -> str:
    v = ids.get(pid, 0)
    if kind == "v100":
        return f"{v / 100:.2f}"
    if kind == "mult":
        return MULT[v] if v < len(MULT) else str(v)
    if kind == "transyz":
        return TRANS_YZ[v] if v < len(TRANS_YZ) else str(v)
    if kind == "mode":
        return AXIS_MODE[v] if v < len(AXIS_MODE) else str(v)
    return str(v)


def _macro_label(v: int, names: dict[str, str], zero_based: bool = False) -> str:
    if zero_based:
        v += 1
    if v == 0:
        return "none"
    keys = ["i", "ii", "iii", "iv", "v", "vi"]
    if 1 <= v <= 6:
        k = keys[v - 1]
        return f"{k} ({names.get(k, '?')})"
    return f"m{v}"



def formula_letter(sel: int) -> str:
    """1..22 -> A..V, 23..44 -> A\u2032..V\u2032 (the ccMatVal/ccFormSel numbering)."""
    if 1 <= sel <= 22:
        return chr(ord("A") + sel - 1)
    if 23 <= sel <= 44:
        return chr(ord("A") + sel - 23) + "\u2032"
    return f"#{sel}"

def formula_face(sel: int, ids: dict[int, int], d: Dump,
                 partial: bool = False) -> str:
    names = {}
    for ln in d.macro_names or []:
        if "=" in ln and not ln.startswith(("A=", "C=")):
            for part in ln.split():
                if "=" in part:
                    k, v = part.split("=", 1)
                    names[k] = v.split("_")[0]
    letter = formula_letter(sel)
    op_i = ids.get(38, 0)
    op = OPERATORS[op_i] if op_i < len(OPERATORS) else str(op_i)
    op_expr = PP.FORMULA_OPERATOR_EXPRESSIONS.get(op, "")
    w_src_choices = {0: "constant 1", 1: "GATE (finger down)", 12: "delay tap",
                     13: "RMS follower"}
    w_src_v = ids.get(40, 0)
    w_src = w_src_choices.get(w_src_v, f"SG{(w_src_v - 2) % 5 + 1}"
                              + ("b" if w_src_v > 6 else ""))
    w_shape = ""
    if 2 <= w_src_v <= 11:
        w_shape = getattr(PP, "_SG_SHAPE_ENGLISH", {}).get(ids.get(50, 0),
                                                           str(ids.get(50, 0)))
    height = ids.get(42, 0) / 100 * (-1 if ids.get(13) else 1)
    w_line = (f"W = {w_src}"
              + (f" · shape {w_shape}" if w_shape else "")
              + f" · height {height:+.2f} · {_fmt(ids, 41, 'mult')}"
              + (f" · scaled by macro {_macro_label(ids.get(67, 0), names, True)}"
                 if ids.get(66) else ""))
    zone = ""
    if ids.get(118, 0) != 0 or ids.get(119, 127) not in (119, 127):
        zone = (f" · zone {note_name(ids.get(118, 0))}–{note_name(ids.get(119, 119))}"
                + (" · repeats each octave" if ids.get(124) else ""))

    axes = []
    for axis, (vb, ve, hb, he, tr, mac, mul, mode, nb, ne) in {
        "X": (45, 46, 43, 49, 85, 27, 1, 4, 15, 17),
        "Y": (51, 52, 53, 54, 55, 28, 2, 5, 19, 21),
        "Z": (58, 59, 60, 61, 62, 29, 3, 6, 23, 25),
    }.items():
        vbv, vev = ids.get(vb, 0), ids.get(ve, 0)
        active = vbv != vev or ids.get(mac, 0)
        tr_txt = _fmt(ids, tr, "transyz") if axis != "X" else \
            ("kHz" if ids.get(tr) == 1 else str(ids.get(tr, 0)))
        extra = ""
        if axis == "X":
            extra = (f" · zero at {note_name(ids.get(44, 60))}"
                     + (f" · quantized ({ids.get(112)})" if ids.get(112) else ""))
        svg = axis_map(vbv, vev, ids.get(hb, 0), ids.get(he, 12), tr_txt,
                       bool(ids.get(nb)), bool(ids.get(ne)))
        axes.append(
            f'<div class="axis{" quiet" if not active else ""}">'
            f"<h4>{axis}</h4>{svg}"
            f'<p>{vbv / 100:.2f} → {vev / 100:.2f} · {tr_txt} · {_fmt(ids, mul, "mult")}'
            f" · macro {_macro_label(ids.get(mac, 0), names)}"
            f" · {_fmt(ids, mode, 'mode')}{extra}</p></div>")

    if partial:
        chips = []
        for axis, mac_id, mul_id in (("X", 27, 1), ("Y", 28, 2), ("Z", 29, 3)):
            m = ids.get(mac_id, 0)
            if m:
                chips.append(f"{axis} × macro "
                             f"{_macro_label(m, names)} ({MULT[ids.get(mul_id, 3)]})")
        axes = [('<p class="chips"><b>AXES</b> '
                 + esc(" · ".join(chips) or "no macro riders") +
                 " — geometry (VBeg/VEnd, curves) not in the scan; "
                 "needs a wire capture</p>")]
    diffs = []
    for a, b in TWINS.items():
        if ids.get(a, 0) != ids.get(b, 0):
            name = MN.FORMULA.get(a, (f"id{a}",))[0]
            diffs.append(f"{name} {ids.get(a, 0)}→{ids.get(b, 0)}")
    blend_v = ids.get(39, 0)
    blend = ""
    if blend_v or diffs:
        blend = (f'<p class="chips"><b>BLEND</b> raw {blend_v} · driven by '
                 f"{_macro_label(ids.get(68, 0), names, True)} · morphs: "
                 f'{esc(", ".join(diffs) or "nothing (sets identical)")}</p>')
    anc = ""
    if ids.get(56, 0) or ids.get(57, 0) or ids.get(100, 0) or ids.get(101, 0):
        anc = (f'<p class="chips"><b>ANCILLARY</b> op1 {ids.get(56, 0)} '
               f"val {ids.get(57, 0)} · op2 {ids.get(100, 0)} val {ids.get(101, 0)}"
               + (" · column limiter" if ids.get(9) else "")
               + (" · kHz→nn" if ids.get(10) else "")
               + (" · all fingers" if ids.get(11) else "") + "</p>")
    time_chips = (f'<p class="chips"><b>TIME</b> persist {ids.get(63, 0)}'
                  f" · interp {ids.get(48, 0)} · reluct {ids.get(96, 0)}</p>")
    used_by = sorted(HK.row_name(p.row) + "→" + HK.col_name(p.col)
                     for p in PP.points(d.cells) if p.value == sel)
    used = (f'<p class="note">on the patchbay at: {esc(", ".join(used_by))}</p>'
            if used_by else '<p class="note">not referenced by any pin — '
            "reachable only through another formula's math</p>")
    src_note = ('<p class="note">from the formula-scan database — '
                "13-field subset</p>" if partial else "")
    if partial:
        anc = ""
        time_chips = ""
        zone = ""
    body = ("".join(axes) if partial
            else f'<div class="axes">{"".join(axes)}</div>')
    return (
        f'<div class="card face"><h3>formula {esc(letter)} '
        f'<span class="op">{esc(op)} — {esc(op_expr)}</span>'
        + ('<span class="pill" style="margin-left:8px">scan · subset</span>'
           if partial else "") + "</h3>"
        f'<p class="chips"><b>W</b> {esc(w_line)}{esc(zone)}</p>'
        f"{body}{blend}{anc}{time_chips}{src_note}{used}</div>")


def formulas_section(d: Dump, partial: set[int]) -> str:
    faces = "".join(formula_face(sel, ids, d, partial=sel in partial)
                    for sel, ids in sorted(d.formulas.items()))
    referenced = sorted({p.value for p in PP.points(d.cells)
                         if PP.value_kind(p.value) in ("formula", "formula_prime")})
    missing = [formula_letter(v) for v in referenced if v not in d.formulas]
    note = ""
    if missing:
        note = (f'<p class="note warn">referenced but in neither this '
                f'capture nor the scan database: '
                f'{esc(", ".join(map(str, missing)))}.</p>')
    if not faces and not note:
        return ""
    return ("<section><h2>FORMULAS — the CV rack, as captured</h2>"
            + note + faces + "</section>")


# ---------------------------------------------------------------- document

STYLE = f"""
 body{{margin:0;background:#0d1117;color:{INK};font:15px/1.5 -apple-system,'Segoe UI',Roboto,sans-serif;padding:0 26px 70px}}
 header{{max-width:1180px;margin:30px auto 0}}
 main{{max-width:1180px;margin:0 auto}}
 h1{{font-size:25px;margin:0}} h1 small{{display:block;font-size:12.5px;color:{FAINT};font-weight:400;margin-top:5px}}
 h2{{font-size:15px;margin:34px 0 10px;letter-spacing:.4px;color:{INK}}}
 h3{{font:600 11px monospace;letter-spacing:1px;color:{FAINT};margin:0 0 8px}}
 .tags{{margin-top:8px}}
 .pill{{display:inline-block;font:600 10.5px monospace;padding:2px 8px;border-radius:999px;border:1px solid {LINE};color:{DIM};margin:0 4px 4px 0}}
 section{{margin-bottom:8px}}
 .card{{background:{PANEL};border:1px solid {LINE};border-radius:12px;padding:16px 18px;overflow-x:auto}}
 .krow{{display:flex;flex-wrap:wrap;gap:2px}}
 .knob{{display:inline-block}}
 .note{{color:{DIM};font-size:12.5px}} .warn{{color:#ff9d94}}
 .rackgrid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}}
 .rackpanel{{background:{PANEL};border:1px solid {LINE};border-radius:12px;padding:12px 14px}}
 .cfg{{display:flex;justify-content:space-between;gap:8px;font-size:12.5px;padding:3px 0;border-bottom:1px solid #1e2530}}
 .cfg span{{color:{DIM}}} .cfg b{{color:{INK};font-weight:600;text-align:right}}
 .mstrip{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}}
 .mgroup{{background:{PANEL};border:1px solid {LINE};border-radius:12px;padding:12px 14px}}
 table{{border-collapse:collapse;width:100%;font:12.5px monospace}}
 th{{text-align:left;color:{FAINT};font-size:10px;letter-spacing:1px;padding:4px 10px;border-bottom:1px solid {LINE}}}
 td{{padding:4px 10px;border-bottom:1px solid #1e2530}} .dim{{color:{FAINT}}}
 tr.muted td{{opacity:.45}}
 .legend{{display:flex;gap:14px;margin-top:10px;font:11px monospace;color:{DIM};flex-wrap:wrap}}
 .legend i{{display:inline-block;width:14px;height:10px;border-radius:3px;margin-right:5px;vertical-align:-1px}}
 .face{{margin-bottom:14px}}
 .face .op{{font:400 12px monospace;color:#c792ea;margin-left:10px}}
 .face h3{{font-size:14px;color:{INK};letter-spacing:0}}
 .chips{{font-size:12.5px;color:{DIM};margin:6px 0}} .chips b{{color:#c792ea;font-family:monospace;font-size:10.5px;letter-spacing:1px;margin-right:6px}}
 .axes{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin:8px 0}}
 .axis{{background:{CARD};border:1px solid {LINE};border-radius:10px;padding:8px 10px}}
 .axis.quiet{{opacity:.45}}
 .axis h4{{margin:0 0 6px;font:600 11px monospace;color:#5cc8ff}}
 .axis p{{font-size:11px;color:{DIM};margin:6px 0 0}}
 footer{{max-width:1180px;margin:30px auto 0;color:{FAINT};font-size:11.5px;line-height:1.6}}
"""


def report(capture: Path, out: Path) -> None:
    d, partial = load_dump(capture)
    doc = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<title>{esc(d.preset_name)} — patch sheet</title>"
        f"<style>{STYLE}</style></head><body>"
        + masthead(d, capture.name)
        + "<main>"
        + macro_row(d)
        + rack(d)
        + master_strip(d)
        + grid_svg(d)
        + topology(d)
        + cord_list(d)
        + formulas_section(d, partial)
        + "</main><footer>Generated by scripts/gen_preset_report.py "
        f"from {esc(capture.name)} ({d.message_count} messages). Vocabulary "
        "from osmose.wire.haken / matrix_names, osmose.core.patch_points and "
        "config_fields — the panel's own tables. Raw 0–127 values are shown "
        "raw where no unit is published (see docs/KNOB_UNITS.md); the "
        "recirculator algorithm order is unverified.</footer></body></html>")
    out.write_text(doc)
    print(f"{d.preset_name!r}: {len(PP.points(d.cells))} cords, "
          f"{len(d.formulas)} formula(s) captured "
          f"({len(partial)} partial) -> {out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("capture", type=Path,
                    help="an archive entry, presets/<bank>-<program>.json")
    ap.add_argument("-o", "--out", type=Path, default=None)
    args = ap.parse_args()
    out = args.out
    if out is None:
        out = args.capture.with_suffix(".html")
    report(args.capture, out)


if __name__ == "__main__":
    main()
