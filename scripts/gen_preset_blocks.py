#!/usr/bin/env python3
"""Render a preset as a block-style DATAFLOW diagram — one HTML page.

Purpose: the same capture gen_preset_report.py reads, drawn as a directed
graph and laid out by ELK (`elk.layered`, Sugiyama): the physical controls
→ formulas → modules → master → out, left to right. The five containers are
the point — the synth's PHYSICAL inputs gathered at the left, the L/R output
gathered into one box at the right — and orthogonal edges with rounded
corners start and stop on a box edge, never across one.

WHY NOT GRAPHVIZ, since this used `dot` until 2026-08-12. Measured on
presets/30-000.json before the change:
  - `splines=ortho` SILENTLY DISCARDS PORTS: the source said
    `touch:x:e -> OscFil1:in13:w`, the SVG read `touch:e -> OscFil1:w`
  - 26 of 71 edges crossed a box interior, and no spline mode fixed it
    (spline 16/71, polyline 14/71, curved 17/71) — it was node placement,
    not the router
  - there is no rounded-corner option for orthogonal edges at all
ELK reserves routing lanes between layers, so an orthogonal edge cannot
cross a box; `tests/test_gen_preset_blocks.py` asserts exactly that on every
run. See scripts/vendor/README.md.

Usage:
    python3 scripts/gen_preset_blocks.py presets/30-051.json [-o OUT.html]

The positional argument is any capture scripts/preset_capture.py can
read — an archive entry (`presets/<bank>-<program>.json`) or a bare list of
raw messages (`tests/fixtures/config-dump-*.json`).

REQUIRES node 18+ on PATH (`brew install node` / `apt install nodejs`);
elkjs itself is vendored, so there is NO NETWORK and NO HARDWARE. Vocabulary
comes from the same modules the panel uses — patch_points, matrix_view,
matrix_names, params.loader, matrix_modules — so the diagram cannot drift
from the app.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import blocks_build
import blocks_index
from blocks_draw import esc, markers
from blocks_scene import DIM, FAINT, INK, LINE, PANEL, PANEL_HI
from elk_bridge import overlaps, run_elk
from preset_capture import load_dump

from osmose.core import patch_points as PP
from osmose.store.presets import PRESET_ARCHIVE
from osmose.wire.dump import Dump

#: HUE SAYS WHERE A LINE CAME FROM, one colour per source — see
#: `blocks_scene.colour_by_source`. So the legend cannot enumerate colours;
#: it explains the rule, and the boxes themselves are the key.
LEGEND_NOTE = (
    "Every source owns a colour: a line's hue says which box it left, so a "
    "cord can be followed across the page. A formula's cords wear the same "
    "hue as its own face."
)

#: Read WITH the picture, not instead of it — the three line kinds are told
#: apart by pattern and terminal, so hue stays free to say what a line
#: carries. From the v3 MODULES grammar; see blocks_draw.LINE_KINDS.
KINDS = (
    ("cable", "a cord: what a patch point actually connects"),
    ("chain", "a control acting on another control"),
    ("thread", "what drives a formula term"),
)

#: What the arrowhead's fill says. INFERRED — see the footer, and the note
#: on `blocks_draw.ARROW_FORMS`.
ARRIVALS = (
    ("audio", "arrives somewhere the vendor documents as carrying audio"),
    ("control", "arrives somewhere documented as a control input"),
    ("unstated", "the header does not say (the bank columns)"),
)


def page(dump: Dump, source: str, svg: str, width: float, height: float,
         footnotes: list[str], hues: set[str]) -> str:
    author = next((line[2:] for line in (dump.macro_names or [])
                   if line.startswith("A=")), "")
    swatches = f'<span>{esc(LEGEND_NOTE)}</span>'
    kinds = "".join(
        f'<span><svg width="34" height="10" aria-hidden="true">'
        f'<line x1="1" y1="5" x2="33" y2="5" stroke="{INK}" '
        f'stroke-width="{1.5 if kind == "thread" else 2}" '
        f'stroke-linecap="round"'
        + (' stroke-dasharray="6 4"' if kind == "chain"
           else ' stroke-dasharray="2 4"' if kind == "thread" else "")
        + f"/></svg>{esc(text)}</span>" for kind, text in KINDS)
    heads = "".join(
        f'<span><svg width="20" height="10" aria-hidden="true">'
        f'<line x1="0" y1="5" x2="9" y2="5" stroke="{INK}" '
        f'stroke-width="2"/>'
        + (f'<path d="M9,1 L16,5 L9,9 z" fill="none" stroke="{INK}" '
           f'stroke-width="1.4"/>' if form == "control"
           else f'<path d="M9,1 L16,5 L9,9 z" fill="{INK}"'
                + (' opacity="0.55"' if form == "unstated" else "") + "/>")
        + f"</svg>{esc(text)}</span>" for form, text in ARRIVALS)
    notes = "".join(f"<li>{esc(note)}</li>" for note in footnotes)
    firmware = (f"{dump.firmware // 100}.{dump.firmware % 100}"
                if dump.firmware else "not stated")

    return f"""<!DOCTYPE html><html lang="en-CA"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(dump.preset_name or "(unnamed)")} — blocks</title><style>
 body{{margin:0;background:#0d1117;color:{INK};
  font:14px/1.5 -apple-system,'Segoe UI',Roboto,sans-serif;padding:24px}}
 h1{{font-size:21px;margin:0 0 4px}}
 h1 small{{display:block;font-size:11.5px;color:{FAINT};font-weight:400;
  margin-top:4px}}
 .legend{{display:flex;gap:14px;flex-wrap:wrap;font:11px monospace;
  color:{DIM};margin:8px 0}}
 .legend span{{display:inline-flex;align-items:center;gap:5px}}
 .legend i{{display:inline-block;width:13px;height:10px;border-radius:4px}}
 .wrap{{background:{PANEL};border:1px solid {LINE};border-radius:14px;
  padding:12px;overflow-x:auto}}
 footer{{color:{FAINT};font-size:11.5px;margin-top:14px}}
 footer ul{{margin:6px 0;padding-left:18px}}
 .hint{{color:{DIM};font-size:11px;margin:4px 0 10px}}
 /* NOTHING is dimmed until the script sets data-focus on <html>, so the
    page reads complete with JavaScript disabled. */
 svg [data-node],svg [data-edge]{{transition:opacity .12s}}
 html[data-focus] svg [data-state="far"]{{opacity:.10}}
 html[data-focus] svg [data-state="near"]{{opacity:1}}
 html[data-focus] svg [data-state="self"] rect{{stroke-width:3}}
</style></head><body>
<h1>{esc(dump.preset_name or "(unnamed)")} — as blocks
<small>{esc(author)} · firmware {firmware} · every fact from
{esc(source)} · laid out by ELK (elk.layered, orthogonal): the physical
controls at the left, the L/R output at the right</small></h1>
<div class="legend">{swatches}</div>
<div class="legend">{kinds}</div>
<div class="legend">{heads}</div>
<p class="hint">Click a box to light everything it touches, a line to light
just that line and the two boxes it joins, or a region's frame to light
everything inside it. Click again, click the background, or press Escape to
clear.</p>
<div class="wrap"><svg xmlns="http://www.w3.org/2000/svg"
 width="{width:.0f}" height="{height:.0f}"
 viewBox="0 0 {width:.0f} {height:.0f}"
 font-family="Helvetica, Arial, 'Liberation Sans', sans-serif">
<defs>{markers(hues)}</defs>
<rect width="{width:.0f}" height="{height:.0f}" fill="{PANEL_HI}" rx="10"/>
{svg}</svg></div>
<footer><ul>{notes}</ul>
<p><b>The arrowhead's fill is this project's inference, not the
instrument's own distinction.</b> The EaganMatrix has no audio/CV wall —
noise can set a reverb time, a shape generator can be an oscillator, an
oscillator can be an LFO — and partitioning &ldquo;audio&rdquo; from
&ldquo;modulation&rdquo; invents a wall the engine does not have
(<code>docs/EAGANMATRIX_AS_MODULAR.md</code> &sect;9). The mark here
describes the DESTINATION, never the line, which is why one noise row can
arrive solid at a filter's input and hollow at a shape generator's rate.
Where the vendor's own column note stops &mdash; the bank columns &mdash;
the mark stops with it.</p>
<p>Waveform and curve glyphs are drawn from the header's own stated ranges
(<code>HakenMidi.h:1038-1057</code>): only <em>square</em> and <em>sine</em>
are bipolar and sit on the midline, the rest run 0..1 from the floor. A
shape generator's box lists every shape read from it, because the shape
belongs to the formula reading it and not to the generator &mdash; 19% of
generators in this library are read with more than one.</p>
Generated by scripts/gen_preset_blocks.py. A cord's value sits as a
pill on the socket it lands in; a muted cord is drawn dashed with its pill
struck through rather than left out. Formula faces state where each of
W/X/Y/Z comes from, and a term that is real but contributes nothing is
dimmed and marked <em>idle</em> rather than hidden.</footer>
<script>
(function () {{
  var svg = document.querySelector(".wrap svg"); if (!svg) return;
  var root = document.documentElement;
  var edges = [].slice.call(svg.querySelectorAll("[data-edge]"));
  var nodes = [].slice.call(svg.querySelectorAll("[data-node]"));
  var adj = {{}};
  edges.forEach(function (e) {{
    (adj[e.dataset.from] = adj[e.dataset.from] || []).push(e);
    (adj[e.dataset.to] = adj[e.dataset.to] || []).push(e);
  }});
  // Which boxes each region holds, off the `data-in` the emitter stamps.
  // Without this a click on SYNTH CONTROLS lights the frame and dims
  // everything it contains, which is the opposite of what a region is for.
  var held = {{}};
  nodes.forEach(function (n) {{
    var box = n.dataset['in'];
    if (box) (held[box] = held[box] || []).push(n.dataset.node);
  }});
  var byEdge = {{}};
  edges.forEach(function (e) {{ byEdge[e.dataset.edge] = e; }});
  var pinned = null;
  svg.style.cursor = "pointer";
  function apply(id) {{
    if (!id) {{
      root.removeAttribute("data-focus");
      nodes.concat(edges).forEach(function (g) {{
        g.removeAttribute("data-state"); }});
      return;
    }}
    // A LINE was clicked: light it and the two boxes it joins, and nothing
    // else. Following one cord to both its ends is the question a diagram
    // this wide is hardest to answer by eye.
    if (id.indexOf("edge:") === 0) {{
      var picked = byEdge[id.slice(5)];
      if (!picked) return;
      root.setAttribute("data-focus", "1");
      var ends = {{}};
      ends[picked.dataset.from] = 1; ends[picked.dataset.to] = 1;
      nodes.forEach(function (n) {{
        n.setAttribute("data-state",
          ends[n.dataset.node] ? "self" : "far"); }});
      edges.forEach(function (e) {{
        e.setAttribute("data-state", e === picked ? "near" : "far"); }});
      return;
    }}
    root.setAttribute("data-focus", "1");
    // A region stands for everything inside it: clicking one selects all
    // its boxes, so its own internal wiring stays lit rather than dimmed.
    var chosen = {{}}; chosen[id] = 1;
    (held[id] || []).forEach(function (m) {{ chosen[m] = 1; }});
    var live = {{}};
    Object.keys(chosen).forEach(function (c) {{
      live[c] = 1;
      (adj[c] || []).forEach(function (e) {{
        live[e.dataset.from] = 1; live[e.dataset.to] = 1; }});
    }});
    nodes.forEach(function (n) {{
      n.setAttribute("data-state", chosen[n.dataset.node] ? "self"
        : live[n.dataset.node] ? "near" : "far"); }});
    edges.forEach(function (e) {{
      e.setAttribute("data-state",
        (chosen[e.dataset.from] || chosen[e.dataset.to]) ? "near" : "far"); }});
  }}
  // CLICK ONLY — no hover. On a diagram this wide the pointer crosses
  // dozens of boxes on the way to the one being aimed at, and a hover
  // highlight flickers the whole page through every one of them. A click is
  // a decision; a pointer merely passing through is not.
  svg.addEventListener("click", function (ev) {{
    // A line first: its hit stroke sits inside the box groups' own bounds,
    // so asking for the node first would never reach it.
    var line = ev.target.closest("[data-edge]");
    var want = line ? "edge:" + line.dataset.edge : null;
    if (!want) {{
      var g = ev.target.closest("[data-node]");
      want = g ? g.dataset.node : null;
    }}
    pinned = (want && want !== pinned) ? want : null;
    apply(pinned);
  }});
  document.addEventListener("keydown", function (ev) {{
    if (ev.key === "Escape") {{ pinned = null; apply(null); }} }});
}})();
</script></body></html>"""


def render(dump: Dump, source: str,
           partial: set[int]) -> tuple[str, list[str]]:
    """`(html, violations)`. `violations` is empty when no edge crosses a
    box — the invariant this whole change exists for."""
    scene = blocks_build.build(dump, partial)
    laid = run_elk(scene.to_elk())
    violations = overlaps(laid)
    svg, width, height = scene.to_svg(laid)
    return page(dump, source, svg, width, height, scene.footnotes,
                scene.hues()), violations


# --------------------------------------------------------------- the library

#: Chunk size for `--all`. One node process per chunk rather than one for the
#: whole library: 609 laid-out graphs held at once is a lot of memory for no
#: gain, and 609 separate node starts is 0.3 s of bundle parsing each. Sixty
#: is comfortably inside both.
CHUNK = 60


def _slug(text: str) -> str:
    keep = [c.lower() if c.isalnum() else "-" for c in text]
    return "".join(keep).strip("-").replace("--", "-") or "unnamed"


def generate_all(sources: list[Path], out_dir: Path) -> list[dict]:
    """Every capture in `sources` -> one page each in `out_dir`.

    Returns a row per preset for the index: name, author, tags, file, and
    whatever the diagram itself found (cords, formulas, any edge that
    crossed a box).
    """
    import json as _json

    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    for start in range(0, len(sources), CHUNK):
        batch = sources[start:start + CHUNK]
        built = []
        for path in batch:
            dump, partial = load_dump(path)
            entry = _json.loads(path.read_text())
            entry = entry if isinstance(entry, dict) else {}
            built.append((path, dump, blocks_build.build(dump, partial), entry))
        laid = run_elk([scene.to_elk() for _p, _d, scene, _e in built],
                       batch=True)
        for (path, dump, scene, entry), placed in zip(built, laid,
                                                      strict=True):
            svg, width, height = scene.to_svg(placed)
            name = _slug(dump.preset_name or path.stem)
            page_file = out_dir / f"{path.stem}-{name}.html"
            page_file.write_text(page(dump, path.name, svg, width, height,
                                      scene.footnotes, scene.hues()))
            rows.append({
                "file": page_file.name,
                "name": dump.preset_name or path.stem,
                "author": entry.get("author") or "",
                "bank": entry.get("bank"), "program": entry.get("program"),
                "tags": entry.get("tags") or [],
                "cords": len(PP.points(dump.cells)),
                "formulas": len(dump.formulas),
                "violations": len(overlaps(placed)),
            })
        print(f"  {min(start + CHUNK, len(sources))}/{len(sources)}",
              flush=True)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("capture", type=Path, nargs="?",
                    help="an archive entry or a raw-message capture")
    ap.add_argument("-o", "--out", type=Path, default=None)
    ap.add_argument("--all", type=Path, metavar="DIR",
                    help="render EVERY preset in presets/ into DIR, plus an "
                         "index grouped by Character tag")
    args = ap.parse_args()

    if args.all:
        library = sorted(p for p in PRESET_ARCHIVE.glob("*.json")
                         if p.name != "index.json")
        if not library:
            raise SystemExit(f"no presets under {PRESET_ARCHIVE} — the archive "
                             "lives in the private osmose-data checkout beside "
                             "this tree, or wherever OSMOSE_DATA points")
        print(f"rendering {len(library)} presets into {args.all}/")
        rows = generate_all(library, args.all)
        index = args.all / "index.html"
        index.write_text(blocks_index.render(rows))
        bad = [r for r in rows if r["violations"]]
        print(f"{len(rows)} pages + {index}")
        if bad:
            print(f"  WARNING: {len(bad)} preset(s) have an edge across a "
                  f"box: {[r['name'] for r in bad][:5]}", file=sys.stderr)
        return

    if not args.capture:
        ap.error("give a capture, or --all DIR")

    dump, partial = load_dump(args.capture)
    html, violations = render(dump, args.capture.name, partial)
    out = args.out or args.capture.with_suffix(".blocks.html")
    out.write_text(html)
    print(f"{dump.preset_name!r}: {len(PP.points(dump.cells))} cords, "
          f"{len(dump.formulas)} formula(s) "
          f"({len(partial)} reconstructed) -> {out}")
    if violations:
        # NEVER SILENT. The whole reason this left graphviz is that a wire
        # drawn over a box looked exactly like a wire drawn beside one.
        print(f"  WARNING: {len(violations)} edge(s) cross a box:",
              file=sys.stderr)
        for line in violations[:5]:
            print(f"    {line}", file=sys.stderr)


if __name__ == "__main__":
    main()
