################################################################################
# survey_archives.py — what 529 Osmose factory presets say, decoded by our own
# decoder.
#
# PURPOSE
#   `ref/Haken Editor 1052/HE/Firmware/SysPresets/Osmose/` is 529 Haken Editor
#   preset archives, one per Osmose FACTORY preset. Until this existed the
#   project had four captures. This walks all of them through
#   `scripts/archive.py` (which translates an archive into wire form) and
#   then through `osmose.wire.dump.decode`, and reports:
#
#     health   — do they decode, and does the control text survive
#     text     — our parsers' reading of every preset, against preset_database.json
#     mat      — which s_Mat_Poke ids a preset actually CARRIES, and their ranges
#     macros   — whether any factory preset sets an extended macro m7..m90
#     cells    — the EaganMatrix patch-point distribution across the library
#     forms    — how many formulas a preset defines
#     unknown  — the fields of the archive format that are not settled
#
# USAGE
#   python3 scripts/survey_archives.py                # everything
#   python3 scripts/survey_archives.py mat cells      # named sections
#   python3 scripts/survey_archives.py --dir <path>
#
#   Read-only. It opens files under `ref/` and `preset_database.json` and writes
#   nothing anywhere.
#
# THE ONE CAVEAT THAT GOVERNS EVERY NUMBER BELOW
#   An archive stores only what DIFFERS FROM DEFAULT (HakenMidi.h:391). So
#   "id 45 appears in 10 of 529" means ten presets moved it, not that 519 hold
#   zero — the file cannot say what the default is. Absence is silence, not a
#   value. That is the opposite of a configuration dump, which states all 72
#   ids every time.
################################################################################

import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from archive import read

from osmose.core.state import (
    macro_driven_by_pedal2,
    parse_author,
    parse_macro_labels,
    parse_tags,
)
from osmose.store.presets import EXPORT_PATH
from osmose.wire import haken, matrix_names

REPO = Path(__file__).resolve().parents[1]
# `ref/` is not tracked, so it is in the MAIN checkout and not in a worktree
# under `.worktrees/`. Look up the tree rather than assuming which one this is.
_TAIL = Path("ref") / "Haken Editor 1052" / "HE" / "Firmware" / "SysPresets" / "Osmose"
CORPUS = next((base / _TAIL for base in (REPO, *REPO.parents)
               if (base / _TAIL).is_dir()), REPO / _TAIL)

# THE ROW AND COLUMN NAMES ARE `osmose.wire.haken`'s NOW. They were stated here
# from the header AND in `probe_matrix_write.py` from the header, and the two
# spellings had already drifted (`CnvI1` here, `CnvIdx1` there; `Sep` here, `—`
# there). One statement, in the file that transcribes the rest of HakenMidi.h.
row_name = haken.row_name
col_name = haken.col_name
ROWS = haken.MATRIX_ROWS
COLS = haken.MATRIX_COLUMNS


def cell_value_name(value: int) -> str:
    if value == 0:
        return "NC"
    if 1 <= value <= 22:
        return chr(ord("A") + value - 1)
    if 23 <= value <= 44:
        return chr(ord("A") + value - 23) + "'"
    return {45: "W", 46: "X", 47: "Y", 48: "ZZ", 49: "dec",
            59: "sq", 60: "cu"}.get(value,
                                    str(value - 49) if 50 <= value <= 58
                                    else f"?{value}")


def load_corpus(directory: Path):
    rows = []
    for path in sorted(directory.glob("*.mid")):
        dump, notes = read(path)
        rows.append((path.stem, dump, notes))
    return rows


def library() -> dict[str, dict]:
    data = json.loads(EXPORT_PATH.read_text())
    return {r["name"]: r for r in data["presets"] if r.get("name")}


# ── sections ──────────────────────────────────────────────────────────────────

def section_health(rows, _lib):
    print("## health")
    n = len(rows)
    no_text = [name for name, d, _ in rows if not d.control_text]
    no_cells = [name for name, d, _ in rows if not d.cells]
    odd = [name for name, _, x in rows if x.odd_stream_bytes]
    other = [name for name, _, x in rows if x.other_channels]
    print(f"  files                      : {n}")
    print(f"  decoded with a control text: {n - len(no_text)}")
    print(f"  decoded with patch points  : {n - len(no_cells)}")
    print(f"  odd-length stream runs     : {len(odd)} {odd[:6]}")
    print(f"  messages off ch15/ch16     : {len(other)} {other[:6]}")
    print(f"  no s_Name stream anywhere  : "
          f"{all(0 not in x.streams for _, _, x in rows)}")
    versions = collections.Counter(x.version for _, _, x in rows)
    print(f"  ccVersHi/Lo                : {versions.most_common()}")
    streams = collections.Counter(s for _, _, x in rows for s in set(x.streams))
    print(f"  streams present            : {sorted(streams.items())}")
    if no_text:
        print(f"  NO CONTROL TEXT            : {no_text}")


def section_text(rows, lib):
    print("## text — our parsers against preset_database.json")
    matched = missing = 0
    bad_author, bad_tags, bad_macros, bad_slider = [], [], [], []
    for name, dump, _ in rows:
        row = lib.get(name)
        if row is None:
            missing += 1
            continue
        matched += 1
        author = parse_author(dump.control_text)
        tags = parse_tags(dump.control_text)
        labels = parse_macro_labels(dump.control_text)
        macros = [labels.get(i, "") for i in range(1, 7)]
        if author != (row.get("author") or ""):
            bad_author.append((name, author, row.get("author")))
        if sorted(tags) != sorted(row.get("tags") or []):
            bad_tags.append((name, tags, row.get("tags")))
        if macros != (row.get("macros") or [""] * 6):
            bad_macros.append((name, macros, row.get("macros")))
        # `macro_driven_by_pedal2` reads s_Mat_Poke 53 — one of the five ids
        # the alignment PROVED — and the library holds the answer the device
        # gave for the same preset. That makes this a check of the reading and
        # of the id at once, 529 times, and it is the only one of these four
        # that does not go through the control text.
        slider = macro_driven_by_pedal2(dump)
        if slider != row.get("slider_macro"):
            bad_slider.append((name, slider, row.get("slider_macro"),
                               dump.mat(53)))
    print(f"  filenames present in the library : {matched} of {len(rows)}")
    print(f"  filenames the library does NOT have: {missing}")
    # Classified, because the three kinds mean completely different things:
    # a library row that is EMPTY never received a substantive dump, a row that
    # differs only in underscores is the wire escaping surviving into the
    # database, and anything else is a real disagreement about the preset.
    empty = [i for i in bad_author if not i[2]]
    escaped = [i for i in bad_author
               if i[2] and i[1] == " ".join(i[2].replace("_", " ").split())]
    real = [i for i in bad_author if i not in empty and i not in escaped]
    print(f"  author disagreements : {len(bad_author)}"
          f"  ({len(empty)} library-empty, {len(escaped)} underscores kept in"
          f" the library, {len(real)} genuine)")
    for item in real[:12]:
        print(f"     GENUINE {item}")
    for item in escaped[:4]:
        print(f"     escaping {item}")
    print(f"  tag disagreements    : {len(bad_tags)}")
    for item in bad_tags[:12]:
        print(f"     {item}")
    print(f"  macro-label disagreements : {len(bad_macros)}")
    for item in bad_macros[:12]:
        print(f"     {item}")
    print(f"  mod-slider target disagreements (poke 53) : {len(bad_slider)}")
    for item in bad_slider[:12]:
        print(f"     {item}   (name, archive, library, raw id53)")
    only_here = sorted({n for n, _, _ in rows} - set(lib))
    print(f"  in the corpus and not the library ({len(only_here)}): "
          f"{only_here[:20]}")
    only_lib = sorted(set(lib) - {n for n, _, _ in rows})
    print(f"  in the library and not the corpus ({len(only_lib)}): "
          f"{only_lib[:20]}")


def section_mat(rows, _lib):
    print("## mat — which configuration ids a preset CARRIES")
    print("   (absent = at its default; an archive stores only differences)")
    print()
    print("   ch16 pokes — the id numbering is CONFIRMED for 40/44/48/53/54")
    print("   against the device's own dump of `fat model d`. RAW bytes: id 62")
    print("   carries a flag above idReciType and `Dump.matrix` holds the")
    print("   masked 0..6, so 64..69 here is 0..5 there. Id 39 is not idPoly")
    print("   and is no longer poked at all (six pairs say 66 against 3 or 4).")
    _mat_table(rows, "mat_from_ch16", name=True)
    print()
    print("   ch15 bytes AS THE FILE WROTE THEM. These keys are NOT s_Mat_Poke")
    print("   ids — each byte packs one to three parameters. Shown so the raw")
    print("   distribution can still be read; `?` marks that the 10.52 name")
    print("   beside the number is the WRONG one for this column.")
    _mat_table(rows, "mat_from_ch15", name=False)
    print()
    print("   ...UNPACKED, at their real 10.52 ids. Established against six")
    print("   presets held both as a vendor archive and as a wire dump off this")
    print("   instrument; see ARCHIVE_CH15 in scripts/archive.py.")
    _mat_table(rows, "mat_unpacked", name=True)
    print()
    print("   ch15 bytes NOBODY NAMES — live in the vendor's own presets, and")
    print("   named neither here nor in Haken's SSL_Mat_Poke list.")
    _mat_table(rows, "unnamed_ch15", name=False)


def _mat_table(rows, attribute: str, name: bool):
    seen = collections.defaultdict(collections.Counter)
    for _, _, notes in rows:
        for poke_id, value in getattr(notes, attribute).items():
            seen[poke_id][value] += 1
    print(f"  {'id':>4} {'10.52 name':<14} {'presets':>7} {'distinct':>8} "
          f"{'range':>10}  commonest")
    for poke_id in sorted(seen):
        vals = seen[poke_id]
        total = sum(vals.values())
        top = ", ".join(f"{v}({c})" for v, c in vals.most_common(4))
        label = matrix_names.matrix_name(poke_id)
        if not name:
            label = "?" + label
        print(f"  {poke_id:>4} {label:<14} "
              f"{total:>7} {len(vals):>8} {min(vals):>4}..{max(vals):<4}  {top}")
    absent = [i for i in sorted(set(range(128)) - set(seen))
              if not matrix_names.matrix_name(i).startswith("id ")]
    print(f"  10.52-named ids no factory preset carries this way: {absent}")


CH1_NAMES = {
    8: "ccOctShift", 9: "ccMonoSwitch", 10: "ccFineTune", 11: "ccExpress",
    12: "i", 13: "ii", 14: "iii", 15: "iv", 16: "v", 17: "vi",
    18: "ccPost", 19: "ccAudIn", 20: "ccReci1", 21: "ccReci2", 22: "ccReci3",
    23: "ccReci4", 24: "ccReciMix", 25: "ccRoundRate", 26: "ccPre",
    27: "ccAtten", 28: "ccRndIni", 29: "ccJack1", 30: "ccJack2",
    64: "ccSus", 65: "ccStretch", 66: "ccSos", 69: "ccSos2",
    83: "ccEqTilt", 84: "ccEqFreq", 85: "ccEqMix",
    90: "ccThrDrv", 91: "ccAtkCut", 92: "ccRatMkp", 93: "ccCoThMix",
    95: "ccReci5", 96: "ccReci6",
}
# The seventeen docs/WHAT_IS_ADJUSTABLE.md §3 lists as reported by the device
# and drawn by nothing. Marked so the answer to "does the factory set it?" is
# readable off the same table.
UNDRAWN = {8, 10, 19, 25, 27, 28, 31, 64, 65, 66, 69, 76, 77, 78, 79, 82, 127}


def section_ch1(rows, _lib):
    print("## ch1 — the ordinary controls, and which of them the factory moves")
    print("   `*` marks one of the seventeen in docs/WHAT_IS_ADJUSTABLE.md §3")
    print("   that the device reports and the panel does not draw.")
    seen = collections.defaultdict(collections.Counter)
    for _, dump, _ in rows:
        for cc, value in dump.ch1_cc.items():
            seen[cc][value] += 1
    print(f"  {'cc':>4} {'name':<13} {'presets':>7} {'distinct':>8} {'range':>10}")
    for cc in sorted(seen):
        vals = seen[cc]
        mark = "*" if cc in UNDRAWN else " "
        print(f" {mark}{cc:>4} {CH1_NAMES.get(cc, ''):<13} "
              f"{sum(vals.values()):>7} {len(vals):>8} "
              f"{min(vals):>4}..{max(vals):<4}")
    print("  ch16-native pedal range and tuning (ccMin1/Max1/Min2/Max2 are 76-79,")
    print("  and they are ch16 in a preset file, not ch1):")
    native = collections.defaultdict(collections.Counter)
    for _, dump, _ in rows:
        for cc, value in dump.ch16_cc.items():
            native[cc][value] += 1
    for cc in sorted(c for c in native if c in
                     (51, 57, 59, 75, 76, 77, 78, 79, 80, 82)):
        vals = native[cc]
        print(f"   ch16 CC{cc:>4}: {sum(vals.values()):>4} presets, "
              f"{len(vals)} distinct, {min(vals)}..{max(vals)}")


def section_mono(rows, _lib):
    """docs/WHAT_IS_ADJUSTABLE.md §2 open question 2, at 529 presets.

    The claim there is that CC 9 is `ccMonoSwitch` and not `pressure_glide`,
    on the strength of TWO captures in which it moved with `idMonoInt` (48).
    529 vendor presets can say whether they travel together.
    """
    print("## mono — is CC 9 ccMonoSwitch? (WHAT_IS_ADJUSTABLE §2)")
    both = only_cc = only_id = neither = 0
    pairs = collections.Counter()
    for _, dump, _ in rows:
        cc9 = dump.ch1_cc.get(9)
        interval = dump.mat(48)
        if cc9 is not None and interval is not None:
            both += 1
            pairs[(cc9, interval)] += 1
        elif cc9 is not None:
            only_cc += 1
        elif interval is not None:
            only_id += 1
        else:
            neither += 1
    print(f"  both CC 9 and poke 48 : {both}")
    print(f"  CC 9 alone            : {only_cc}")
    print(f"  poke 48 alone         : {only_id}")
    print(f"  neither               : {neither}")
    print(f"  (cc9, interval) pairs : {pairs.most_common(10)}")


def section_macros(rows, _lib):
    print("## macros")
    # `Dump.macros` is deliberately empty here and that is CORRECT, not a bug:
    # it is only filled when a cc86/cc97 fraction prefix precedes the macro CC,
    # and an archive never sends one. So the six are read off `ch1_cc`, at the
    # seven bits the archive actually states, and the absence of any prefix is
    # itself the finding about m7..m90.
    six = collections.Counter()
    values = collections.defaultdict(collections.Counter)
    extended = []
    fractions = 0
    for name, dump, notes in rows:
        for n, cc in enumerate(range(12, 18), start=1):
            if cc in dump.ch1_cc:
                six[n] += 1
                values[n][dump.ch1_cc[cc]] += 1
        above = {n: v for n, v in dump.macros.items() if n > 6}
        if above:
            extended.append((name, above))
        fractions += len(dump.macro_lsb)
    print("  presets setting macro i..vi away from default:")
    for n in range(1, 7):
        vals = values[n]
        span = f"{min(vals)}..{max(vals)}" if vals else "-"
        print(f"     macro {n} : {six[n]:>3} of {len(rows)}   range {span}")
    print(f"  presets setting ANY extended macro m7..m90   : {len(extended)}")
    for item in extended[:10]:
        print(f"     {item}")
    print(f"  macro fraction prefixes (cc86/cc97) in the corpus: {fractions}")
    print("  (so every factory macro is 7-bit in the archive, and no preset "
          "in the vendor's own Osmose set touches m7..m90)")


def section_cells(rows, _lib):
    print("## cells — the EaganMatrix patch points")
    counts = [len(d.cells) for _, d, _ in rows]
    counts.sort()
    n = len(counts)
    print(f"  presets            : {n}")
    print(f"  total patch points : {sum(counts)}")
    print(f"  min / median / mean / max : {counts[0]} / {counts[n//2]} / "
          f"{sum(counts)/n:.1f} / {counts[-1]}")
    print(f"  deciles            : "
          f"{[counts[int(n*p/10)] for p in range(1, 10)]}")
    busiest = sorted(rows, key=lambda r: -len(r[1].cells))[:8]
    print(f"  busiest            : "
          f"{[(nm, len(d.cells)) for nm, d, _ in busiest]}")
    emptiest = [nm for nm, d, _ in rows if len(d.cells) <= 3]
    print(f"  three points or fewer ({len(emptiest)}): {emptiest[:12]}")

    pairs = collections.Counter()
    rowuse = collections.Counter()
    coluse = collections.Counter()
    values = collections.Counter()
    muted = 0
    for _, dump, _ in rows:
        for (r, c), cell in dump.cells.items():
            pairs[(r, c)] += 1
            rowuse[r] += 1
            coluse[c] += 1
            values[cell.value] += 1
            muted += bool(cell.muted)
    print(f"  distinct (row,col) used : {len(pairs)} of {17*61}")
    print(f"  muted points            : {muted}")
    print("  commonest patch points:")
    for (r, c), count in pairs.most_common(25):
        print(f"     {count:>4}  ({r:2d},{c:2d})  {row_name(r):<9} -> "
              f"{col_name(c)}")
    print("  rows by use  : " +
          ", ".join(f"{row_name(r)}={n}" for r, n in rowuse.most_common()))
    print("  columns never used: " +
          str([col_name(c) for c in range(61) if c not in coluse]))
    print("  cell values: " +
          ", ".join(f"{cell_value_name(v)}={n}" for v, n in values.most_common(20)))
    primed = {v: n for v, n in values.items() if 23 <= v <= 44}
    print(f"  values in the A'..V' band (should be empty — the archive "
          f"cannot encode it): {primed}")


def section_forms(rows, _lib):
    print("## forms — s_Form_Poke, which a dump costs 1.4 s each to read")
    counts = [len(d.formulas) for _, d, _ in rows]
    total = sum(counts)
    print(f"  formulas defined across the corpus : {total}")
    print(f"  per preset  min/median/max         : "
          f"{min(counts)}/{sorted(counts)[len(counts)//2]}/{max(counts)}")
    hist = collections.Counter(counts)
    print(f"  histogram                          : {sorted(hist.items())}")
    ids = collections.Counter()
    for _, dump, _ in rows:
        for block in dump.formulas.values():
            ids.update(block.keys())   # KEYS: Counter.update(dict) adds the VALUES
    print(f"  distinct s_Form_Poke ids seen      : {len(ids)}")
    print("  commonest ids: " +
          ", ".join(f"{matrix_names.formula_name(i)}({n})"
                    for i, n in ids.most_common(18)))


def section_unknown(rows, _lib):
    print("## unknown — the archive fields this reading does not explain")
    ch16 = collections.defaultdict(collections.Counter)
    ch15 = collections.defaultdict(collections.Counter)
    unnamed = collections.defaultdict(collections.Counter)
    for _, _, notes in rows:
        for cc, vals in notes.unresolved_ch16.items():
            ch16[cc].update(vals)
        for cc, vals in notes.unresolved_ch15.items():
            ch15[cc].update(vals)
        for cc, value in notes.unnamed_ch15.items():
            unnamed[cc][value] += 1
    for label, table in (("ch16", ch16), ("ch15", ch15)):
        for cc in sorted(table):
            vals = table[cc]
            print(f"  {label} CC{cc:3d}: n={sum(vals.values()):5d} "
                  f"distinct={len(vals):3d} {vals.most_common(6)}")
    print()
    print("  ch15 CONFIGURATION bytes nobody names — these are pokes, and they")
    print("  are separated from the lines above because their KIND is settled")
    print("  and only their meaning is not. 66..69 are ids the vendor leaves")
    print("  unnamed too (HakenMidi.h:251 writes them '(66) (67) (68) (69)').")
    for cc in sorted(unnamed):
        vals = unnamed[cc]
        print(f"  ch15 CC{cc:3d}: n={sum(vals.values()):5d} "
              f"distinct={len(vals):3d} {vals.most_common(6)}")
    print()
    print("  and the one id whose archive value contradicts the capture:")
    print("     s_Mat_Poke 39 — six presets held in both forms say the archive")
    print("     holds 66 where the device reports 3 or 4. Counted, never poked.")


SECTIONS = {
    "health": section_health, "text": section_text, "ch1": section_ch1,
    "mat": section_mat, "mono": section_mono,
    "macros": section_macros, "cells": section_cells, "forms": section_forms,
    "unknown": section_unknown,
}


def main(argv: list[str]) -> int:
    directory = CORPUS
    if "--dir" in argv:
        directory = Path(argv[argv.index("--dir") + 1])
    wanted = [a for a in argv if a in SECTIONS] or list(SECTIONS)
    if not directory.is_dir():
        print(f"no corpus at {directory}")
        return 2
    rows = load_corpus(directory)
    lib = library()
    for name in wanted:
        SECTIONS[name](rows, lib)
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
