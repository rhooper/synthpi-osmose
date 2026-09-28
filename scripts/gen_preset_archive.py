#!/usr/bin/env python3
"""Write docs/schemas-conformant per-preset archive files from the real
preset library, and rebuild a database FROM them the other way.

    python3 scripts/gen_preset_archive.py report              # NO WRITE
    python3 scripts/gen_preset_archive.py export               # writes presets/
    python3 scripts/gen_preset_archive.py export --bank 34 --program 60
    python3 scripts/gen_preset_archive.py export --check       # is presets/ current?
    python3 scripts/gen_preset_archive.py import --db NEW.db   # rebuild a fresh db from presets/

`import` needs NO HARDWARE. An entry with no raw capture is skipped and
counted, never guessed at. The preset's own state (cells, config, macros,
ch1/ch16 CCs, formulas) is rebuilt from the archive's own already-decoded
fields, NOT by re-decoding the raw bytes — a real round trip (export ->
import -> export) proved why: the raw capture is the ordinary ask PLUS
every formula chase concatenated, and decoding the whole thing picks up
transient wire state a real capture's own snapshot never carries — ch16_cc's
ccFormSel (34) ends up holding whichever formula was asked LAST, an
artifact of the walk order, not a fact about the preset. The archive's own
fields are exactly what the original ordinary-ask-only snapshot held; raw
bytes are decoded separately, ONLY for the raw capture's own metadata
(message/stream/burst counts) and to store the bytes themselves unchanged.

See docs/superpowers/specs/2026-08-11-preset-archive-schema-design.md for
the design this implements.
"""

import argparse
import base64
import dataclasses
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.core.archive import to_archive_dict  # noqa: E402
from osmose.core.observations import (  # noqa: E402
    RecordInstruction,
    observation_from_dump,
)
from osmose.store.presets import (  # noqa: E402
    PRESET_ARCHIVE,
    PresetDatabase,
    RawCapture,
    Source,
)
from osmose.version import version as app_version  # noqa: E402
from osmose.wire.dump import Cell, Dump, decode  # noqa: E402

#: Resolved by the store: the private osmose-data checkout beside this tree
#: (or `OSMOSE_DATA`), else `presets/` here, which .gitignore keeps out of git.
PRESETS_DIR = PRESET_ARCHIVE

# What _filename() itself produces — <bank:02d>-<program:03d>.json. Anything
# NOT shaped like this is never even a candidate for pruning, whatever else
# is true about it.
_ARCHIVE_FILENAME_RE = re.compile(r"^\d{2}-\d{3}\.json$")


def report(db: PresetDatabase) -> str:
    """A read-only summary — how many presets would be exported, and what's
    missing. Writes nothing."""
    candidates = db.archive_candidates()
    with_formulas = sum(1 for row in candidates if row.formulas)
    with_raw = sum(1 for row in candidates if row.raw)
    lines = [
        f"database: {db.url}",
        f"{len(candidates)} preset(s) archive-eligible (placed, substantive snapshot)",
        f"  {with_formulas} carry decoded formula data",
        f"  {with_raw} carry the raw MIDI capture",
    ]
    return "\n".join(lines)


def cmd_report(args) -> int:
    db = PresetDatabase.load()
    if not db.trustworthy:
        print(f"could not open {db.url}", file=sys.stderr)
        return 2
    print(report(db))
    return 0


def _filename(row) -> str:
    """The one place `<bank>-<program>.json` gets spelled out — export_to()
    and is_current() MUST agree on this, or --check cannot mean anything."""
    return f"{row.bank:02d}-{row.program:03d}.json"


def _write_json(path: Path, data) -> None:
    """Write atomically: a `.tmp` sibling, then replace — the same idiom
    `PresetDatabase.export_json` already uses, so a failure partway through
    a write never leaves a half-written file where a reader expects a whole
    one."""
    temporary = Path(str(path) + ".tmp")
    temporary.write_text(json.dumps(data, indent=1))
    temporary.replace(path)


def _archive_plan(candidates: list) -> tuple[dict[str, dict], list[dict], str]:
    """One pass over the FULL, unfiltered candidate set: every preset's
    archive dict (keyed by its filename), the light index entries, and the
    firmware string index.json carries. The single source export_to() and
    is_current() both build index.json's content from, so a --bank/--program
    export's index can never disagree with what a --check compares against,
    and a partial export's index is never truncated to just what it wrote.
    """
    by_filename: dict[str, dict] = {}
    index_entries: list[dict] = []
    firmware = ""
    for row in candidates:
        filename = _filename(row)
        data = to_archive_dict(row)
        by_filename[filename] = data
        index_entries.append({"bank": row.bank, "program": row.program,
                              "name": row.name or "", "file": filename})
        # `to_archive_dict` only carries "firmware" when the dump that fed
        # this preset actually stated one (see `Dump.firmware_text`) — there
        # is no top-level "firmware" key on the SNAPSHOT itself, only the raw
        # ch16_cc pair it's decoded from. The first preset that DID hear an
        # identity speaks for the whole export.
        if not firmware and data.get("firmware"):
            firmware = data["firmware"]
    return by_filename, index_entries, firmware


def _index_payload(index_entries: list[dict], firmware: str) -> dict:
    return {
        "schema_version": "1.0.0",
        "exported_at": datetime.now(UTC).isoformat(),
        "firmware": firmware,
        "app_version": app_version(),
        "presets": index_entries,
    }


def _prune_orphans(out_dir: Path, current_files: set[str]) -> None:
    """Delete any `*.json` file in out_dir (other than index.json) that no
    longer corresponds to a current candidate — e.g. left behind after a
    preset's slot was rescanned as empty or reconciled away. Called ONLY
    from a full, unfiltered export_to(); a partial export must never touch
    files it did not write.

    Two guards, both load-bearing:

    - `current_files` empty means "prune nothing". A candidate set of zero
      is far more likely to mean the database couldn't be reached correctly
      (PresetDatabase.load() silently resolving to a fresh, empty database —
      exactly what a git worktree's `.git` FILE, not directory, produces)
      than "the library is genuinely empty and every archived file should
      go". Never treat zero candidates as license to delete.
    - Only a file whose name matches `_filename()`'s own
      `<bank:02d>-<program:03d>.json` shape is ever considered, regardless
      of whether it matches a current candidate. A mistyped `--out` pointing
      at some unrelated directory of JSON files must never lose anything
      that doesn't even look like an archive file in the first place.
    """
    if not current_files:
        return
    for path in out_dir.glob("*.json"):
        if path.name == "index.json":
            continue
        if not _ARCHIVE_FILENAME_RE.match(path.name):
            continue
        if path.name not in current_files:
            path.unlink()


def export_to(db: PresetDatabase, out_dir: Path, *,
              bank: int | None = None, program: int | None = None) -> list[Path]:
    """Write one archive file per eligible preset matching the bank/program
    filter (if any), plus index.json. Returns every path written this call.

    A --bank/--program filter narrows which FILES get (re)written — it never
    narrows what index.json describes. The index is always built from the
    FULL unfiltered candidate set, so it keeps telling the truth about every
    file already sitting in out_dir from a previous full export, not just
    the one preset this call happened to touch.

    Orphan pruning (a file with no corresponding candidate any more) runs
    ONLY when this call is itself unfiltered — a partial export touching one
    of ~610 files must never delete the other ~609.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    candidates = db.archive_candidates()
    by_filename, index_entries, firmware = _archive_plan(candidates)
    is_filtered = bank is not None or program is not None

    written: list[Path] = []
    for filename, data in by_filename.items():
        if bank is not None and data["bank"] != bank:
            continue
        if program is not None and data["program"] != program:
            continue
        path = out_dir / filename
        _write_json(path, data)
        written.append(path)

    index_path = out_dir / "index.json"
    _write_json(index_path, _index_payload(index_entries, firmware))
    written.append(index_path)

    if not is_filtered:
        _prune_orphans(out_dir, set(by_filename))

    return written


def is_current(db: PresetDatabase, out_dir: Path) -> bool:
    """Does presets/ already match what a full, unfiltered export_to() would
    write right now? Three directions, all must hold:

    - every candidate has an up-to-date file on disk;
    - every `*.json` file on disk (besides index.json) corresponds to a
      current candidate — no orphans left behind by a rescanned/reconciled
      slot;
    - index.json itself matches what export_to() would currently produce,
      aside from its own `exported_at` timestamp, which is expected to
      differ on every run and so is excluded from the comparison.
    """
    candidates = db.archive_candidates()
    by_filename, index_entries, firmware = _archive_plan(candidates)

    for filename, data in by_filename.items():
        path = out_dir / filename
        if not path.exists():
            return False
        try:
            on_disk = json.loads(path.read_text())
        except json.JSONDecodeError:
            return False
        if on_disk != data:
            return False

    if out_dir.exists():
        for path in out_dir.glob("*.json"):
            if path.name != "index.json" and path.name not in by_filename:
                return False

    index_path = out_dir / "index.json"
    if not index_path.exists():
        return False
    try:
        on_disk_index = json.loads(index_path.read_text())
    except json.JSONDecodeError:
        return False
    expected_index = _index_payload(index_entries, firmware)
    on_disk_index.pop("exported_at", None)
    expected_index.pop("exported_at", None)
    return on_disk_index == expected_index


def cmd_export(args) -> int:
    db = PresetDatabase.load()
    if not db.trustworthy:
        print(f"could not open {db.url}", file=sys.stderr)
        return 2
    out_dir = Path(args.out) if args.out else PRESETS_DIR
    if args.check:
        current = is_current(db, out_dir)
        print("current" if current else "STALE — run without --check to regenerate")
        return 0 if current else 1
    written = export_to(db, out_dir, bank=args.bank, program=args.program)
    print(f"wrote {len(written)} file(s) to {out_dir}")
    return 0


def _numbered(entries) -> dict[int, int]:
    return {int(k): int(v) for k, v in (entries or {}).items()}


def _fractioned(entries) -> dict[tuple[int, int], int]:
    """macro_lsb's key is a PAIR ("prefix,msb"), the same shape
    `dump_from_snapshot`'s own `fractioned()` unpacks — see that function's
    docstring for why this is worth a fraction's whole seven bits rather
    than treating an absent one as zero."""
    out: dict[tuple[int, int], int] = {}
    for key, value in (entries or {}).items():
        prefix, _, msb = str(key).partition(",")
        out[(int(prefix), int(msb))] = int(value)
    return out


def _dump_from_archive(data: dict) -> Dump:
    """The Dump the ORIGINAL ordinary-ask snapshot held, rebuilt from the
    archive's own already-decoded fields — see the module docstring for why
    this is NOT the same as decoding the raw capture: the raw bytes are the
    ordinary ask plus every formula chase concatenated, and its ccFormSel
    (ch16_cc key 34) ends up parked on whichever formula was asked last, an
    artifact of the walk rather than a fact about the preset. The archive's
    `config`/`cells`/`ch1_cc`/`ch16_cc`/`macro_lsb`/`macros`/`streams_seen`/
    `message_count` are exactly what `to_wire_dict` read off that ORIGINAL
    snapshot, so reusing them here is the faithful direction — verified by
    an actual round trip (export -> import -> export) across the real
    609-preset library."""
    cells: dict[tuple[int, int], Cell] = {}
    for c in data.get("cells", []):
        cells[(c["row"], c["col"])] = Cell(value=c["value"], muted=c["muted"],
                                           dec_hi=c["dec_hi"], dec_lo=c["dec_lo"])
    return Dump(preset_name=data.get("preset_name", "") or "",
               control_text=data.get("control_text", "") or "",
               matrix=_numbered(data.get("config")),
               cells=cells,
               ch1_cc=_numbered(data.get("ch1_cc")),
               ch16_cc=_numbered(data.get("ch16_cc")),
               macro_lsb=_fractioned(data.get("macro_lsb")),
               macros=_numbered(data.get("macros")),
               streams_seen=set(data.get("streams_seen") or []),
               complete=bool(data.get("complete")),
               message_count=int(data.get("message_count") or 0))


def import_from(archive_dir: Path, db: PresetDatabase) -> dict:
    """Rebuild `db` from every entry in `archive_dir`. Returns
    {"imported": N, "no_raw": N, "no_name": N} — the two skip reasons kept
    apart because they mean different things: `no_raw` is an entry this
    function refuses to guess at (see the module docstring), `no_name` is
    `observation_from_dump` correctly refusing a dump that names no preset
    (an empty slot has no archive entry to import in the first place, since
    `archive_candidates()` never selected one).

    `Source.IMPORT` — the source this project's own `Observation.__post_init__`
    reserves for exactly this direction, the only one allowed to carry
    `favourite` (the device has no opinion about it; only an import or
    `set_favourite` legitimately does).

    Raw bytes ARE decoded, but only to learn the raw capture's own metadata
    (message/stream/burst counts) for `RawCapture` and to confirm they parse
    at all — the preset's own state comes from `_dump_from_archive`, not
    from this decode. `formulas` is read straight off the archive's own
    `{"macros": ..., "config": ...}` blocks (dropping the computed "letter"
    key `to_wire_dict` adds on the way out) rather than re-derived via
    `formula_macros`/`formula_config` from a wire-id decode — the archive
    already holds exactly what `_store_formulas` expects.
    """
    imported = no_raw = no_name = 0
    for path in sorted(archive_dir.glob("*.json")):
        if path.name == "index.json":
            continue
        data = json.loads(path.read_text())
        raw_b64 = data.get("raw")
        if not raw_b64:
            no_raw += 1
            continue
        raw_bytes = base64.b64decode(raw_b64)
        raw_dump = decode(list(mido.parse_all(raw_bytes)))

        obs = observation_from_dump(
            _dump_from_archive(data),
            RecordInstruction(source=Source.IMPORT,
                              slot=(data["bank"], data["program"]),
                              clean=True))
        if obs is None:
            no_name += 1
            continue
        capture = RawCapture(data=raw_bytes, messages=raw_dump.message_count,
                             streams=tuple(sorted(raw_dump.streams_seen)),
                             bursts=max(1, raw_dump.terminators))
        formulas = {int(sel): {"macros": entry.get("macros", {}),
                               "config": entry.get("config", {})}
                   for sel, entry in (data.get("formulas") or {}).items()}
        obs = dataclasses.replace(obs, raw=capture, raw_authoritative=True,
                                  formulas=formulas or None,
                                  favourite=data.get("favourite"))
        db.record(obs)
        imported += 1
    return {"imported": imported, "no_raw": no_raw, "no_name": no_name}


def cmd_import(args) -> int:
    archive_dir = Path(args.archive) if args.archive else PRESETS_DIR
    if not archive_dir.exists():
        print(f"no archive at {archive_dir}", file=sys.stderr)
        return 2
    db = PresetDatabase(url=f"sqlite:///{args.db}")
    stats = import_from(archive_dir, db)
    print(f"imported {stats['imported']} preset(s) into {args.db}")
    if stats["no_raw"]:
        print(f"  {stats['no_raw']} entry(ies) skipped — no raw capture "
              f"to decode (see the module docstring)")
    if stats["no_name"]:
        print(f"  {stats['no_name']} entry(ies) skipped — decoded to no name")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    reporter = sub.add_parser("report", help="NO WRITE — counts and coverage")
    reporter.set_defaults(func=cmd_report)

    exporter = sub.add_parser("export", help="write presets/<bank>-<program>.json")
    exporter.add_argument("--bank", type=int)
    exporter.add_argument("--program", type=int)
    exporter.add_argument("--out", help=f"defaults to {PRESETS_DIR}")
    exporter.add_argument("--check", action="store_true",
                          help="NO WRITE — is presets/ current against the database?")
    exporter.set_defaults(func=cmd_export)

    importer = sub.add_parser("import", help="rebuild a database from presets/")
    importer.add_argument("--archive", help=f"defaults to {PRESETS_DIR}")
    importer.add_argument("--db", required=True,
                          help="path to the (new) sqlite file to write")
    importer.set_defaults(func=cmd_import)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
