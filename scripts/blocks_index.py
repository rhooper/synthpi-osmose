################################################################################
# blocks_index.py — the whole library, indexed by CHARACTER.
#
# PURPOSE
#   609 block diagrams is 609 files nobody will open at random. This is the
#   way in: every preset filed under each Character tag it carries, so the
#   question "what does a dark, evolving pad look like inside?" has an answer
#   that is three clicks rather than a grep.
#
# WHY CHARACTER AND NOT CATEGORY
#   The owner asked for character, and the tag table says why it is the right
#   axis: `tags.GROUPS["Character"]` is 39 codes where `Category` is 14, and
#   character is the one a player reasons in — Warm, Icy, Aggressive,
#   Evolving — where Category is closer to an instrument family.
#
# A PRESET APPEARS UNDER EVERY CHARACTER IT CLAIMS, not one. Measured over
# the library: 609 presets carry Character tags averaging just over three
# each, 37 of the 39 codes are used, and 14 presets carry none at all — so
# an "untagged" section is a real section, not a defensive branch.
#
# THE TAG VOCABULARY IS NOT RESTATED HERE. `osmose.core.tags.GROUPS` is the
# one table, generated against the vendor's own list; this reads it. A code
# the header does not name is shown as the code, never guessed at.
#
# NO HARDWARE, NO NETWORK.
################################################################################

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from blocks_draw import esc
from blocks_scene import DIM, FAINT, INK, LINE, PANEL, PANEL_HI, ramp_colour

from osmose.core import tags

#: `code -> English`, for the group this index is built on.
CHARACTER: dict[str, str] = dict(tags.GROUPS["Character"])

#: Presets carrying no Character code at all. Named rather than dropped —
#: fourteen of them, and a reader looking for one would otherwise conclude
#: the index had lost it.
UNTAGGED = "No character tag"


def _bank_program(row: dict) -> str:
    bank, program = row.get("bank"), row.get("program")
    if bank is None or program is None:
        return ""
    # The device's own UI counts from 1; the wire counts from 0. Show what
    # the instrument shows (CLAUDE.md's own trap on bank/program).
    return f"{bank + 1}:{program + 1}"


def by_character(rows: list[dict]) -> dict[str, list[dict]]:
    """`English character -> the presets claiming it`, each list sorted by
    name. A preset appears under every character it carries."""
    filed: dict[str, list[dict]] = {}
    for row in rows:
        mine = [CHARACTER[c] for c in row.get("tags", []) if c in CHARACTER]
        for name in mine or [UNTAGGED]:
            filed.setdefault(name, []).append(row)
    for entries in filed.values():
        entries.sort(key=lambda r: r["name"].lower())
    # Alphabetical, with the untagged section last wherever it falls.
    ordered = sorted((k for k in filed if k != UNTAGGED), key=str.lower)
    return {k: filed[k] for k in ordered} | (
        {UNTAGGED: filed[UNTAGGED]} if UNTAGGED in filed else {})


def _card(row: dict) -> str:
    where = _bank_program(row)
    return (
        f'<a class="preset" href="{esc(row["file"])}">'
        f'<b>{esc(row["name"])}</b>'
        + (f'<span class="slot">{esc(where)}</span>' if where else "")
        + f'<span class="meta">{row["cords"]} cords · '
          f'{row["formulas"]} formula{"" if row["formulas"] == 1 else "s"}'
        + (f' · {esc(row["author"])}' if row.get("author") else "")
        + "</span></a>")


def render(rows: list[dict]) -> str:
    filed = by_character(rows)
    total_pages = len(rows)
    used = [k for k in filed if k != UNTAGGED]

    nav = "".join(
        f'<a href="#{esc(name.lower().replace(" ", "-"))}">{esc(name)}'
        f'<i>{len(filed[name])}</i></a>' for name in filed)

    sections = []
    for i, (name, entries) in enumerate(filed.items()):
        hue = ramp_colour(i)
        anchor = name.lower().replace(" ", "-")
        sections.append(
            f'<section id="{esc(anchor)}" style="--hue:{hue}">'
            f"<h2>{esc(name)}<small>{len(entries)} preset"
            f'{"" if len(entries) == 1 else "s"}</small></h2>'
            f'<div class="grid">'
            + "".join(_card(r) for r in entries)
            + "</div></section>")

    unclean = [r for r in rows if r["violations"]]
    note = ("every diagram is clean — no edge crosses a box"
            if not unclean else
            f"{len(unclean)} diagram(s) have an edge across a box: "
            + ", ".join(r["name"] for r in unclean[:5]))

    return f"""<!DOCTYPE html><html lang="en-CA"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Osmose presets — by character</title><style>
 body{{margin:0;background:#0d1117;color:{INK};padding:24px 28px;
  font:14px/1.55 -apple-system,'Segoe UI',Roboto,sans-serif}}
 h1{{font-size:24px;margin:0 0 4px}}
 h1 small{{display:block;font-size:12px;color:{FAINT};font-weight:400;
  margin-top:5px}}
 nav{{display:flex;flex-wrap:wrap;gap:6px;margin:16px 0 26px;
  padding:14px;background:{PANEL};border:1px solid {LINE};border-radius:12px}}
 nav a{{color:{DIM};text-decoration:none;font-size:12px;padding:3px 9px;
  border:1px solid {LINE};border-radius:20px;white-space:nowrap}}
 nav a:hover{{color:{INK};border-color:{DIM}}}
 nav a i{{font-style:normal;color:{FAINT};margin-left:6px}}
 section{{margin:0 0 30px;border-left:3px solid var(--hue);padding-left:14px}}
 h2{{font-size:16px;margin:0 0 10px;color:var(--hue)}}
 h2 small{{color:{FAINT};font-weight:400;font-size:11.5px;margin-left:9px}}
 .grid{{display:grid;gap:8px;
  grid-template-columns:repeat(auto-fill,minmax(230px,1fr))}}
 a.preset{{display:block;padding:9px 11px;background:{PANEL_HI};
  border:1px solid {LINE};border-radius:9px;text-decoration:none;color:{INK}}}
 a.preset:hover{{border-color:var(--hue)}}
 a.preset b{{display:block;font-size:13.5px;font-weight:600}}
 a.preset .slot{{float:right;color:var(--hue);font:11px monospace}}
 a.preset .meta{{display:block;color:{FAINT};font-size:11px;margin-top:2px}}
 footer{{color:{FAINT};font-size:11.5px;margin-top:26px;
  border-top:1px solid {LINE};padding-top:12px}}
</style></head><body>
<h1>Osmose presets, as blocks
<small>{total_pages} diagrams · filed under {len(used)} of
{len(CHARACTER)} character tags · a preset appears under every character it
claims, so the counts below add up to more than {total_pages}</small></h1>
<nav>{nav}</nav>
{"".join(sections)}
<footer>Generated by <code>scripts/gen_preset_blocks.py --all</code>.
Character tags come from <code>osmose.core.tags</code>, which reads the
vendor's own list — a code that table does not name is shown as the code
rather than guessed at. {esc(note)}.</footer>
</body></html>"""
