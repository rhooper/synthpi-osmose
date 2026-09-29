#!/usr/bin/env python3
"""Derive the protocol tables from YOUR copy of HakenMidi.h — the header is never shipped.

    python3 scripts/gen_haken_header.py                    # find the header, write ~/.osmose/haken-header.json
    python3 scripts/gen_haken_header.py ~/Downloads/HakenMidi-10.52.h
    python3 scripts/gen_haken_header.py --out PATH         # ...somewhere else ($OSMOSE_HAKEN_TABLES reads it)
    python3 scripts/gen_haken_header.py --check            # is the derived file current? writes nothing
    python3 scripts/gen_haken_header.py --show idFormOp    # one enumerator, its comment, its children — from YOUR copy
    python3 scripts/gen_haken_header.py --show "s_Mat_Poke id Assignments"   # ...or a whole section's keys
    python3 scripts/gen_haken_header.py --print-instructions

WHY THIS EXISTS. `HakenMidi.h` is Haken Audio's copyrighted protocol header,
with a notice and no licence grant. This project reads it — every id name,
every value word, every enum in `osmose/wire/haken.py` — and until 2026-09-29
committed a transcription of it. Now the header is obtained by whoever
installs this (INSTALL.md § The header), this script derives ONE gitignored
data file from it, and `osmose/wire/haken_header.py` is the only reader.
Nothing of Haken's text is in the tree or in the wheel.

WHAT IT DERIVES: a faithful transcription, not a project-processed one. Every
enumerator with its value, line, section, parent and the comment beside it;
every `#define` (the `SSL_*` name lists split into tokens); every comment-only
line. The project's own decisions — which enum member is which identifier,
which vocabularies are honest — live in committed code that READS this file.

THE FILE IS ONE ANONYMOUS C ENUM (lines 54–1652) with section banners
(`// ---- Title ----`), nesting BY CONVENTION rather than by syntax — a
`cc*`/`id*`/`s_*` key line followed by its value lines — inline `/* */`,
several enumerators to a line, bare enumerators (previous + 1), a few
expression values (`ccStat+ch1`, `matV_ - matA`) and, at the far right of
most comments, a version column (`9.10 [COVID19]`) that says WHEN and is
stripped so the note says only WHAT. Two smaller enums follow it.

THE TRAP THE OLD GENERATOR HAD, and which this one closes by parsing the
whole file into sections instead of a window of it: `scripts/gen_matrix_names.py`
harvested the s_Mat_Poke VALUE blocks from the banner to the END of the file,
so `s_Conv_Poke`'s `id_c_dat3 = 7` merged into matrix id 7 (`idSwTogInst`),
the density check saw the collision, and the real three-word vocabulary
(`octPedSw`/`octPedTog`/`octPedInst`) was thrown away for the whole life of
that table. Here every enumerator knows its section, and a key is a key only
within its own.

TWO 10.52 COPIES, ONE CANONICAL TEXT. The Haken Editor's is Windows-1252 and
CRLF; pachde-CHEM's `boneyard/` copy is UTF-8, LF, with two quotes lost to
U+FFFD. `haken_header.canonical_text()` brings both to the same 1,701 ASCII
lines, and `TEXT_SHA256` pins THAT; the raw hash is recorded as provenance.
Any other version fails the pin and is refused with a diagnosis.

Created 2026-09-29, superseding scripts/gen_matrix_names.py (retired the same
day; git history has it).
"""

import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from osmose.wire import haken_header as hh  # noqa: E402

BANNER = re.compile(r"^\s*//\s*-{3,}\s*(.*?)\s*-{3,}\s*$")
DEFINE = re.compile(r"^\s*#define\s+([A-Za-z_]\w*)(\([^)]*\))?\s*(.*)$")
TOKEN = re.compile(r"^([A-Za-z_]\w*)\s*(?:=\s*(.+?))?\s*$")
BLOCK_COMMENT = re.compile(r"/\*.*?\*/")
STRING = re.compile(r'"([^"]*)"')
COPYRIGHT = re.compile(r"\(C\) Copyright (\d{4}-\d{4})")

#: Which enumerators are KEYS in each banner section — the ones that open a
#: block of values — by name prefix. A section not listed is flat: every
#: enumerator top-level. The nesting is the header's own convention (a key
#: line, then its values), stated here rather than inferred from indentation,
#: which the header does not keep consistently (line 1242 is space-indented).
KEY_PREFIXES = {
    "Preset Load and Store": ("cc", "progChg"),
    "Note cc: All MPE Channels": ("cc",),
    "Macros i..vi and 14' m7..m90": ("cc", "id"),
    "Global cc: Absolute ch1 or Relative ch2": ("cc",),
    "General Setup cc: ch16": ("cc",),
    "ccStream: Select a stream": ("s_",),
    "s_Form_Poke id Assignments": ("id",),
    "s_Mat_Poke id Assignments": ("id",),
    "s_Kinet_Poke id Assignments": ("id_",),
    "s_BiqSin_Poke id Assignments": ("id_",),
    "s_Conv_Poke id Assignments": ("id_",),
}

#: The region before the first banner is the status-byte definitions; the
#: table of contents calls it this.
FIRST_SECTION = "Status Bytes"

#: A comment line whose `//` sits this far right (tabs as 4) continues the
#: entry above it rather than heading the one below.
CONTINUATION_COLUMN = 24

#: Structural facts a 10.52 header must state. Not hardware-proved anchors —
#: those are in tests/test_haken_header.py — but the shape of the file: a
#: parse that gets one of these wrong has mis-sectioned something.
STRUCTURE = {"nRows": 17, "nCols": 61, "s_StreamEnd": 127, "ccTask": 109,
             "idBendRange": 40, "ccStream": 56, "matDisBit": 64}


class Refused(SystemExit):
    """A header this script will not derive from. The message says why."""

    def __init__(self, why: str):
        super().__init__(f"REFUSING: {why}")


# ── Expression values ─────────────────────────────────────────────────────────

def evaluate(expr: str, known: dict[str, int], where: str) -> int:
    """`0x3f80`, `ccStat+ch1`, `matV_ - matA`, `lastUserTuning - firstUserTuning + 1`.

    Integers, names already defined, `+ - *`, unary minus and parentheses.
    Anything else refuses: a float, a shift, a call is a `#define`'s business
    and never an enumerator's in this file.
    """
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError:
        raise Refused(f"{where}: cannot parse enumerator value {expr!r}") from None

    def walk(node: ast.AST) -> int:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int) \
                and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.Name):
            if node.id not in known:
                raise Refused(f"{where}: {expr!r} names {node.id!r}, which is not "
                              f"defined above it")
            return known[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            operand = walk(node.operand)
            return -operand if isinstance(node.op, ast.USub) else operand
        if isinstance(node, ast.BinOp):
            left, right = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
        raise Refused(f"{where}: enumerator value {expr!r} uses something this "
                      f"script does not evaluate")

    return walk(tree)


# ── The parse ─────────────────────────────────────────────────────────────────

def parse(text: str) -> dict:
    """The canonical header text -> the JSON's body (everything but provenance)."""
    lines = text.split("\n")
    entries: dict[str, dict] = {}
    sections: list[dict] = []
    ssl: dict[str, list[str]] = {}
    defines: dict[str, dict] = {}
    prose: list[list] = []
    values: dict[str, int] = {}

    section: dict | None = None
    prefixes: tuple[str, ...] = ()
    current_key: str | None = None
    last_on_line: list[str] = []
    prev = "blank"                  # blank | banner | comment | more | entry | define
    last_value = -1
    in_enum = False
    enums_seen = 0
    last_prose = ""
    pending_define: list[str] = []
    pending_define_line = 0

    def open_section(title: str, line_no: int) -> None:
        nonlocal section, prefixes, current_key
        if section is not None and section["title"] == title:
            return
        prefixes = KEY_PREFIXES.get(title, ())
        section = {"title": title, "line": line_no, "key_prefixes": list(prefixes),
                   "names": []}
        sections.append(section)
        current_key = None

    def finish_define(raw_lines: list[str], line_no: int) -> None:
        joined = " ".join(raw_lines)
        match = DEFINE.match(joined)
        if not match:
            raise Refused(f"line {line_no}: malformed #define {joined[:60]!r}")
        name, args, rest = match.group(1), match.group(2) or "", match.group(3)
        rest = BLOCK_COMMENT.sub(" ", rest)
        note = ""
        if "//" in rest:
            rest, note = rest.split("//", 1)
            note = hh.strip_version_column(note)
        body = re.sub(r"\s*\\\s*", " ", rest)
        body = re.sub(r"\s+", " ", body).strip()
        if name.startswith("SSL_"):
            tokens: list[str] = []
            for literal in STRING.findall(body):
                tokens += literal.split()
            ssl[name.removeprefix("SSL_")] = tokens
        if name in defines:
            raise Refused(f"line {line_no}: #define {name} appears twice")
        defines[name] = {"args": args, "text": body, "note": note, "line": line_no}

    for number, raw in enumerate(lines, start=1):
        # A `#define` that continues with `\` swallows its following lines,
        # which are string literals and `/* */` and must not be read as prose.
        if pending_define:
            pending_define.append(raw)
            if not raw.rstrip().endswith("\\"):
                finish_define(pending_define, pending_define_line)
                pending_define = []
                prev = "define"
            continue

        stripped = raw.strip()
        if not stripped:
            prev = "blank"
            continue

        banner = BANNER.match(raw)
        if banner:
            open_section(banner.group(1), number)
            prev = "banner"
            continue

        if stripped.startswith("#"):
            if stripped.startswith("#define"):
                if stripped.endswith("\\"):
                    pending_define = [raw]
                    pending_define_line = number
                else:
                    finish_define([raw], number)
                    prev = "define"
            continue                        # #ifndef / #endif

        if stripped.startswith("//"):
            body = hh.strip_version_column(stripped[2:])
            if body:
                prose.append([number, body])
                last_prose = body
            expanded = raw.expandtabs(4)
            column = len(expanded) - len(expanded.lstrip())
            if body and column >= CONTINUATION_COLUMN and prev in ("entry", "more") \
                    and last_on_line:
                entries[last_on_line[-1]]["more"].append(body)
                prev = "more"
            else:
                prev = "comment"
            continue

        code = raw
        if stripped.startswith("enum"):
            in_enum = True
            last_value = -1
            enums_seen += 1
            if enums_seen == 1:
                open_section(FIRST_SECTION, number)
            else:
                open_section(last_prose, number)
            code = code.split("{", 1)[1] if "{" in code else ""

        code = BLOCK_COMMENT.sub(" ", code)
        note = ""
        if "//" in code:
            code, note = code.split("//", 1)
            note = hh.strip_version_column(note)
        closing = "};" in code
        if closing:
            code = code.split("};", 1)[0]
        if not in_enum and code.strip():
            raise Refused(f"line {number}: code outside any enum: {stripped[:60]!r}")

        names_here: list[str] = []
        for token in code.split(","):
            token = token.strip()
            if not token:
                continue
            match = TOKEN.match(token)
            if not match:
                raise Refused(f"line {number}: not an enumerator: {token!r}")
            name, expr = match.group(1), match.group(2)
            if name in entries:
                raise Refused(f"line {number}: enumerator {name!r} is defined twice "
                              f"(first at line {entries[name]['line']})")
            val = evaluate(expr, values, f"line {number}") if expr else last_value + 1
            last_value = val
            values[name] = val
            if section is None:
                raise Refused(f"line {number}: enumerator {name!r} before any section")
            if prefixes and name.startswith(prefixes):
                current_key = name
                parent = None
            elif prefixes:
                parent = current_key
            else:
                parent = None
            entries[name] = {"value": val, "line": number, "section": section["title"],
                             "parent": parent, "note": note, "more": []}
            section["names"].append(name)
            names_here.append(name)

        if names_here:
            last_on_line = names_here
            prev = "entry"
        if closing:
            in_enum = False
            current_key = None
            prev = "blank"

    if pending_define:
        raise Refused("the file ends inside a #define continuation")
    if in_enum:
        raise Refused("the file ends inside an enum")
    for name, expected in STRUCTURE.items():
        got = values.get(name)
        if got != expected:
            raise Refused(f"{name} parsed as {got!r}, expected {expected} — this is "
                          f"not the 10.52 header, or the parse mis-sectioned it")

    banner_line = lines[0].lstrip("/ ").strip()
    years = COPYRIGHT.search(banner_line)
    return {
        "schema": hh.SCHEMA,
        "header": {"banner": banner_line, "years": years.group(1) if years else None,
                   "lines": len(lines) - (1 if lines and lines[-1] == "" else 0)},
        "text_sha256": hh.text_sha256(text),
        "entries": entries,
        "sections": sections,
        "ssl": ssl,
        "defines": defines,
        "prose": prose,
    }


def derive(header: Path) -> dict:
    """Read, canonicalise, pin, parse. Refuses anything but a 10.52 header."""
    raw = header.read_bytes()
    try:
        text, encoding, crlf = hh.canonical_text(raw)
    except ValueError as exc:
        raise Refused(f"{header}: {exc}") from None
    digest = hh.text_sha256(text)
    if digest != hh.TEXT_SHA256:
        first = text.split("\n", 1)[0].lstrip("/ ").strip()
        count = text.count("\n")
        raise Refused(
            f"{header} is not the 10.52 header this build reads.\n"
            f"  first line: {first!r}\n"
            f"  {count} lines, {len(raw)} bytes, canonical sha256 {digest}\n"
            f"  expected 1701 lines and canonical sha256 {hh.TEXT_SHA256}\n"
            f"  (10.7x, pachde-CHEM's src/em/HakenMidi.h, is 1852 lines and says "
            f"1999-2026; this instrument runs 10.52.)\n\n" + hh.instructions())
    data = parse(text)
    data["source"] = {
        "path": str(header),
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "encoding": encoding,
        "crlf": crlf,
        "known_as": hh.KNOWN_SOURCES.get(hashlib.sha256(raw).hexdigest()),
    }
    return data


def dumps(data: dict) -> str:
    return json.dumps(data, sort_keys=True, indent=1) + "\n"


def comparable(data: dict) -> dict:
    """Everything but where it came from — two copies must derive the same."""
    return {k: v for k, v in data.items() if k != "source"}


# ── --show ────────────────────────────────────────────────────────────────────

def show(name: str) -> int:
    header = hh.require()
    if name in header:
        e = header.entry(name)
        print(f"{e.name} = {e.value}    [{e.section}, line {e.line}"
              f"{', under ' + e.parent if e.parent else ''}]")
        if e.note:
            print(f"  // {e.note}")
        for extra in e.more:
            print(f"  // {extra}")
        kids = header.children(name)
        if kids:
            print(f"  {len(kids)} nested:")
            for k in kids:
                print(f"    {k.name:<20} = {k.value:<5} {k.note}")
            vocab = header.vocabulary(name)
            print("  vocabulary: " + ("dense 0..%d" % (len(vocab) - 1) if vocab
                                       else "NOT dense (gap, repeat or offset) — left as digits"))
        return 0
    if name in header.sections():
        for e in header.keys(name):
            print(f"{e.name:<20} = {e.value:<5} {e.note}")
        return 0
    hits = [s for s in header.sections() if name.lower() in s.lower()]
    near = [n for n in header.names() if name.lower() in n.lower()]
    print(f"no enumerator or section named {name!r}.", file=sys.stderr)
    if hits:
        print("  sections: " + ", ".join(repr(h) for h in hits), file=sys.stderr)
    if near:
        print("  enumerators: " + ", ".join(near[:12]), file=sys.stderr)
    return 1


# ── main ──────────────────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("header", nargs="?", type=Path,
                        help=f"your copy of HakenMidi.h 10.52 (default: ${hh.ENV_HEADER}, "
                             f"${hh.ENV_EDITOR}, a ref/ above this tree, ~/.osmose/)")
    parser.add_argument("--out", type=Path, default=None,
                        help=f"where to write (default ~/{hh.HOME_SUBDIR}/{hh.FILE_NAME})")
    parser.add_argument("--check", action="store_true",
                        help="regenerate in memory and compare; write nothing")
    parser.add_argument("--show", metavar="NAME",
                        help="print one enumerator or one section from the derived file")
    parser.add_argument("--print-instructions", action="store_true",
                        help="the obtaining instructions, as the app prints them")
    args = parser.parse_args(argv)

    if args.print_instructions:
        print(hh.instructions())
        return 0
    if args.show:
        return show(args.show)

    header = args.header or hh.find_header()
    if header is None or not header.is_file():
        print(hh.instructions(reason="no copy of HakenMidi.h was found to derive from."),
              file=sys.stderr)
        return 2
    data = derive(header)

    if args.check:
        target = args.out or hh.tables_path()
        if target is None or not target.is_file():
            print(f"STALE: no derived file to check — run\n"
                  f"  python3 scripts/gen_haken_header.py {header}")
            return 1
        try:
            current = json.loads(target.read_text(encoding="utf-8"))
        except ValueError as exc:
            print(f"STALE: {target} is not JSON ({exc}) — rerun without --check")
            return 1
        if comparable(current) == comparable(data):
            print(f"OK    {target}\n      derived from {current['source']['path']}\n"
                  f"      {current['source'].get('known_as') or 'an unlisted copy; canonical text matches'}")
            return 0
        print(f"STALE {target} — rerun without --check:\n"
              f"  python3 scripts/gen_haken_header.py {header} --out {target}")
        return 1

    out = args.out or (hh.home_dir() / hh.FILE_NAME)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps(data), encoding="utf-8")
    src = data["source"]
    print(f"wrote {out}\n"
          f"  from {header}\n"
          f"  {src['bytes']} bytes, {src['encoding']}, {'CRLF' if src['crlf'] else 'LF'}, "
          f"sha256 {src['sha256'][:12]}… — "
          f"{src['known_as'] or 'not a copy this project has seen, but its text matches'}\n"
          f"  {len(data['entries'])} enumerators in {len(data['sections'])} sections, "
          f"{len(data['defines'])} defines, {len(data['prose'])} comment lines\n"
          f"  python3 scripts/gen_haken_header.py --check   # proves it is current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
