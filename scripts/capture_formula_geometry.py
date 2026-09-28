#!/usr/bin/env python3
"""ONE-OFF: deep-capture full formula geometry for a handful of presets.

Purpose: the formula scan (scan_formulas.py) keeps a 13-field summary per
formula — enough for W/operator/macros, not for the axis mappers' geometry
(VBeg/VEnd, shelves, transfer curves) or the time block.  The full 79
stream-19 ids ARE on the wire during a read; this script keeps ALL of it,
raw, for a few named presets: one ordinary config dump plus one
`ccFormSel`+`configToMidi` refresh per referenced formula, every byte
appended into a single fixtures-shape JSON per preset.  Feed that file to
gen_preset_report.py / gen_preset_blocks.py and every formula face renders
complete — no --db, no "geometry needs a capture" tags.

    python3 scripts/capture_formula_geometry.py run
    python3 scripts/capture_formula_geometry.py run --slots 34:76
    python3 scripts/capture_formula_geometry.py run \\
        --names 'the analog,fat model d' --out-dir tests/fixtures

Defaults capture the two worked examples at their known slots (34:76
'the analog', 31:29 'fat model d'); names, when used, resolve through the
preset database — on the Pi that is ../osmose-data/preset_database_v2.db,
found automatically (or pass --db-path / set OSMOSE_DB_URL).  Output files:
    <out-dir>/config-dump-full-<slug>.json

PRECONDITIONS — the same as scan_formulas.py, whose Link/lock machinery
this reuses wholesale: the surface app (or any other scanner) must NOT be
running (one exclusive port holder), and `usb haken mode` must be
`2/3 note & matrix`.  Cost: one recall plus ~1.4 s per formula — seconds
per preset, not hours.  This is a ONE-OFF capture tool: it writes files,
never the database, and a re-run simply overwrites them.
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import scan_formulas as sf  # noqa: E402

from osmose.store.presets import PresetDatabase  # noqa: E402

# The Pi keeps the live database OUTSIDE the repo (survives re-deploys):
PI_DB = ROOT.parent / "osmose-data" / "preset_database_v2.db"

# Known wire coordinates for the worked examples (from the scan database);
# defaults use SLOTS, not names, so a name-format mismatch in the DB can
# never block the run — capture_one() cross-checks the recalled name.
DEFAULT_SLOTS = [(34, 76, "the analog"), (31, 29, "fat model d")]


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _db_rows(db_path: Path | None = None):
    """First database that opens AND has rows wins: an explicit --db-path,
    then the default (OSMOSE_DB_URL / repo-root), then the Pi's own
    ../osmose-data/preset_database_v2.db."""
    candidates: list[Path | None] = []
    if db_path:
        candidates.append(db_path)
    candidates.append(None)
    if PI_DB.exists():
        candidates.append(PI_DB)
    tried: list[str] = []
    for cand in candidates:
        try:
            db = PresetDatabase.load(cand)
            if not db.trustworthy:
                tried.append(f"{db.url} (untrustworthy)")
                continue
            rows = list(db.ordered())
            if rows:
                return rows, db.url
            tried.append(f"{db.url} (no rows)")
        except Exception as err:                  # noqa: BLE001 — best-effort
            tried.append(f"{cand}: {err}")
    return [], " ; ".join(tried) or "(no candidates)"


def resolve_slots(args) -> list[tuple[int, int, str]]:
    """(bank, program, name) for every requested preset.  Slots win; names
    are matched forgivingly (strip + casefold) and a miss lists what IS
    there instead of guessing."""
    rows, db_url = _db_rows(args.db_path)
    if args.slots:
        out = []
        for tok in args.slots.split(","):
            bank, program = (int(x) for x in tok.split(":"))
            row = next((r for r in rows
                        if r.bank == bank and r.program == program), None)
            name = getattr(row, "name", "") or tok
            out.append((bank, program, name))
        return out
    if args.names:
        out = []
        for name in (n.strip() for n in args.names.split(",")):
            want = name.casefold()
            hits = [r for r in rows
                    if (r.name or "").strip().casefold() == want]
            if not hits:
                near = sorted({(r.name or "").strip() for r in rows
                               if want[:4] in (r.name or "").casefold()})
                raise SystemExit(
                    f"preset {name!r} not found in {db_url}\n"
                    + (f"  near matches: {', '.join(near[:8])}\n" if near
                       else "")
                    + "  pass --slots bank:program instead")
            hits.sort(key=lambda r: (r.bank, r.program))
            out.append((hits[0].bank, hits[0].program, hits[0].name))
        return out
    return list(DEFAULT_SLOTS)


def capture_one(link, bank: int, program: int, name: str,
                out_path: Path) -> list[str]:
    """Recall, dump, then refresh every referenced formula; keep all raw
    bytes.  Returns trouble strings (empty = clean)."""
    trouble: list[str] = []
    link.recall(bank, program)
    if not link.wait_until_finished(settle=sf.SCAN_SETTLE_S,
                                    quiet=sf.SCAN_QUIET_S,
                                    timeout=sf.SCAN_SLOT_TIMEOUT_S):
        return [f"{bank}:{program} — never went quiet after the recall"]
    link.reset()
    link.ask_config()
    raw = link.collect(sf.SCAN_SLOT_TIMEOUT_S)
    if not raw:
        return [f"{bank}:{program} — no answer to configToMidi"]
    dump = sf.decode_from(raw)
    if not dump.preset_name or not dump.cells:
        return [f"{bank}:{program} — announcement only, no cells"]
    if dump.preset_name != name:
        trouble.append(f"{bank}:{program} — recalled {dump.preset_name!r}, "
                       f"expected {name!r} (kept anyway)")

    selectors = sf.formulas_used(dump.cells)
    print(f"  {dump.preset_name!r} ({bank}:{program}) — "
          f"{len(dump.cells)} cords, {len(selectors)} formula(s)")
    all_raw: list[list[int]] = list(raw)
    for i, selector in enumerate(selectors, 1):
        got = False
        for attempt in (1, 2):
            link.wait_until_finished(settle=0.0, quiet=sf.SCAN_QUIET_S,
                                     timeout=sf.SCAN_SLOT_TIMEOUT_S)
            link.reset()
            link.ask_formula(selector)
            fraw = link.collect(sf.SCAN_SLOT_TIMEOUT_S)
            if fraw and sf.decode_from(fraw).formulas.get(selector):
                all_raw.extend(fraw)
                got = True
                break
            print(f"    formula {selector}: no stream 19 "
                  f"(attempt {attempt})", flush=True)
        print(f"    [{i:2d}/{len(selectors)}] formula {selector} "
              f"{'ok' if got else 'MISSING'}", flush=True)
        if not got:
            trouble.append(f"{bank}:{program} formula {selector} — "
                           "no stream-19 answer after 2 attempts")

    out_path.write_text(json.dumps(all_raw))
    merged = sf.decode_from(all_raw)
    print(f"  -> {out_path}  ({len(all_raw)} messages, "
          f"{len(merged.formulas)}/{len(selectors)} formulas complete)")
    return trouble


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    runner = sub.add_parser("run", help="capture (needs the instrument)")
    runner.add_argument("--names", help="comma-separated preset names "
                        "(matched forgivingly against the database)")
    runner.add_argument("--slots", help="comma-separated bank:program "
                        "(overrides --names; default: "
                        + ", ".join(f"{b}:{p}" for b, p, _n in DEFAULT_SLOTS)
                        + ")")
    runner.add_argument("--port", help="substring of the Haken port's name")
    runner.add_argument("--db-path", type=Path, default=None,
                        help="preset database file (default: OSMOSE_DB_URL, "
                             "repo-root db, then ../osmose-data/"
                             "preset_database_v2.db — first with rows wins)")
    runner.add_argument("--out-dir", type=Path,
                        default=ROOT / "tests" / "fixtures")
    args = ap.parse_args(argv)

    targets = resolve_slots(args)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    link = sf.Link(args.port)
    print(f"port: {link.port_name}")
    trouble: list[str] = []
    started = time.monotonic()
    try:
        sf.refuse_if_busy(link)
        sf.SCAN_LOCK.write_text("capture_formula_geometry\n")
        for bank, program, name in targets:
            out = args.out_dir / f"config-dump-full-{slug(name)}.json"
            trouble += capture_one(link, bank, program, name, out)
    finally:
        sf.SCAN_LOCK.unlink(missing_ok=True)
        link.close()
    print(f"\ndone in {time.monotonic() - started:.0f}s")
    if trouble:
        print(f"{len(trouble)} problem(s):")
        print("\n".join(f"  {t}" for t in trouble))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
