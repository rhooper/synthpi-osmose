################################################################################
# haken_header.py — the reader's OWN copy of HakenMidi.h, read and never shipped.
#
# `HakenMidi.h` is Haken Audio's protocol header: Lippold Haken's copyrighted
# file, carrying a notice and no licence grant. Until 2026-09-29 this tree
# transcribed it — a generated module of its id names and value words, the
# enums typed out by hand in `haken.py`, and its sentences quoted in help
# text — and that transcription was the one thing standing between the
# repository and a public release. Now the header is OBTAINED by whoever
# installs this (INSTALL.md § The header says how; `instructions()` below says
# the same thing at the moment it matters), `scripts/gen_haken_header.py`
# derives ONE data file from it, and this module is the only thing that reads
# that file. Nothing of Haken's text is committed, and nothing of it is in the
# wheel: the derived file is gitignored and `pyproject.toml`'s package-data
# does not name it — `tests/test_packaging.py` asserts the absence rather
# than believing the configuration.
#
# WHAT IS DERIVED, EXACTLY. A faithful transcription: every enumerator with
# its value, its line, its section and the comment beside it; every `#define`;
# the space-separated `SSL_*` name lists; every comment-only line. It is a
# full derivative of Haken's file and gets `ref/`'s discipline — never
# committed, never attached to an issue, never copied into `docs/`. What the
# tree commits instead is the PROJECT'S reading of it: which identifier each
# enum member stands for (`haken.py`), which vocabularies are honest and which
# are context-dependent (`matrix_names.py`), and the project's own words for
# what a control does. Where a document once quoted the header it now cites a
# line, and `gen_haken_header.py --show idFormOp` prints that line from the
# reader's own copy.
#
# TWO COPIES OF 10.52 EXIST AND THEY ARE NOT BYTE-IDENTICAL. The Haken Editor
# build-1052 download carries the header as Windows-1252 with CRLF; the copy
# in pachde-CHEM's `boneyard/` was re-encoded upstream to UTF-8 with LF, and
# its two curly quotes (line 401, "MPE Strike Value") came through as U+FFFD.
# After decoding, transliteration and line-ending normalisation they are the
# same 1,701 ASCII lines, so the pin is on THAT text (`TEXT_SHA256`) and the
# raw hash is recorded as provenance only. Any other version — pachde's
# `src/em/HakenMidi.h` is 10.7x, 1,852 lines — fails the pin by itself; no
# version sniffing is needed or done.
#
# STDLIB ONLY, and importable with nothing derived: `load()` is what fails,
# with `HeaderMissing`, and `require()` is the one place that turns that into
# "print the instructions and exit 3". `haken.py` and `matrix_names.py` call
# `require()` at import, and every other importer in the tree reaches the
# tables through one of those two — so `python3 -m osmose.qt.app`, every
# script and every stray import refuse the same way, with the same text and
# no traceback. `tests/conftest.py` asks first and calls `pytest.exit`, so a
# suite without the tables is one message rather than a hundred collection
# errors.
#
# Created 2026-09-29.
################################################################################

import functools
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

#: Bumped when the JSON's shape changes; an older file is refused with the
#: remediation, not read into the wrong keys.
SCHEMA = 1

#: sha256 of the CANONICAL header text — decoded, transliterated to ASCII,
#: LF-ended — which both known 10.52 copies share. The one pin.
TEXT_SHA256 = "5c97aa465dc5405f4bc152130c3efe079cb0a949b87c4c782b08a04924c4f62b"

#: sha256 of the two raw files this project has read, by label. Provenance
#: ONLY: a copy whose raw hash is unknown but whose canonical text matches the
#: pin is accepted and labelled as such. Never compared against for refusal.
KNOWN_SOURCES = {
    "b7421dcd47f20280055aeb5e64222157682833b8ad5e1904ac54103d3eae6a20":
        "Haken Editor build 1052, HE/User Guides/HakenMidi.h (Windows-1252, CRLF)",
    "76bce1deb6060510dec99111ec72305e8dba0895b040547ceb00b5dac2b82ddc":
        "pachde-CHEM boneyard/HakenMidi-10.52.h at 0558c20f (UTF-8, LF)",
}

#: Where the second copy is: pachde-CHEM's `boneyard/`, at the commit that
#: last touched it (2025-12-12), NOT at `main` — a moved or edited file fails
#: by name rather than by drift. Its `src/em/HakenMidi.h` is 10.7x and wrong.
BONEYARD_COMMIT = "0558c20feaaa590a302e214de2ac54c1c57e7419"
BONEYARD_URL = ("https://raw.githubusercontent.com/Paul-Dempsey/pachde-CHEM/"
                f"{BONEYARD_COMMIT}/boneyard/HakenMidi-10.52.h")
#: Where the first copy is: inside the Haken Editor download, build 1052.
EDITOR_URL = "https://www.hakenaudio.com/editor-and-firmware"
EDITOR_PATH = "HE/User Guides/HakenMidi.h"

ENV_TABLES = "OSMOSE_HAKEN_TABLES"     # the derived JSON, exactly here
ENV_HEADER = "OSMOSE_HAKEN_HEADER"     # the header, exactly here
ENV_EDITOR = "HAKEN_EDITOR_REF"        # the Haken Editor tree (read_editor_patch.py's)
FILE_NAME = "haken-header.json"
HOME_SUBDIR = ".osmose"                # the directory control.token already lives in

#: Every non-ASCII byte a Windows-1252 copy may carry, and the ASCII that
#: means the same thing. Anything else refuses — `scripts/ascii_vendor.py`
#: shares this table and its rule: guessing at a vendor byte is the fault
#: that file exists to prevent.
TRANSLITERATE = {
    0x91: "'", 0x92: "'",          # curly single quotes
    0x93: '"', 0x94: '"',          # curly double quotes
    0x96: "-", 0x97: "--",         # en dash, em dash
    0x85: "...",                   # ellipsis
    0xA0: " ",                     # non-breaking space
    0xB0: " deg",                  # degree sign
    0xB5: "u",                     # micro sign
}

#: The same table for a copy somebody has already decoded to UTF-8 — plus
#: U+FFFD, which is what the boneyard copy has where its two quotes were.
_UNICODE = {
    "\u2018": "'", "\u2019": "'",          # curly single quotes
    "\u201c": '"', "\u201d": '"',          # curly double quotes
    "\ufffd": '"',                          # the boneyard copy's lost quotes
    "\u2013": "-", "\u2014": "--",         # en dash, em dash
    "\u2026": "...",                        # ellipsis
    "\u00a0": " ",                          # non-breaking space
    "\u00b0": " deg",                       # degree sign
    "\u00b5": "u",                          # micro sign
}


class HeaderMissing(RuntimeError):
    """No usable derived tables. The message IS the obtaining instructions."""


@dataclass(frozen=True)
class Entry:
    name: str
    value: int
    line: int
    section: str
    parent: str | None
    note: str            # the comment beside it, version column stripped
    more: tuple[str, ...]  # the comment lines that continue it


# ── Canonical text ────────────────────────────────────────────────────────────

def canonical_text(raw: bytes) -> tuple[str, str, bool]:
    """The header as one ASCII, LF-ended string: (text, encoding, had_crlf).

    Strict UTF-8 first (the boneyard copy), then Windows-1252 byte by byte
    through TRANSLITERATE (the editor's). An unmapped byte or character is a
    `ValueError` naming it — never a guess.
    """
    try:
        decoded = raw.decode("utf-8")
        encoding = "utf-8"
    except UnicodeDecodeError:
        out: list[str] = []
        for byte in raw:
            if byte < 128:
                out.append(chr(byte))
            elif byte in TRANSLITERATE:
                out.append(TRANSLITERATE[byte])
            else:
                raise ValueError(
                    f"byte {byte:#04x} has no transliteration; this is not a "
                    f"copy of HakenMidi.h this project knows how to read") from None
        decoded = "".join(out)
        encoding = "cp1252"
    had_crlf = "\r\n" in decoded
    text = decoded.replace("\r\n", "\n")
    if not text.isascii():
        folded = []
        for ch in text:
            if ch.isascii():
                folded.append(ch)
            elif ch in _UNICODE:
                folded.append(_UNICODE[ch])
            else:
                raise ValueError(
                    f"character U+{ord(ch):04X} has no transliteration; this is "
                    f"not a copy of HakenMidi.h this project knows how to read")
        text = "".join(folded)
    return text, encoding, had_crlf


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("ascii")).hexdigest()


# ── Where things are ──────────────────────────────────────────────────────────

def home_dir() -> Path:
    """`~/.osmose/`, read at call time so a test can move HOME."""
    return Path.home() / HOME_SUBDIR


def candidates() -> list[tuple[str, Path | None, str]]:
    """Every place the derived tables may be, in order, with a status word.

    (1) `$OSMOSE_HAKEN_TABLES` — set-but-absent is an ERROR, not a fall-through:
        it is what lets a test, or a deploy, say "this file and no other".
    (2) `~/.osmose/haken-header.json` — the generator's default output; one
        derivation serves every clone and worktree on a machine, and a wheel
        install whose site-packages is read-only.
    (3) beside this module — what `scripts/deploy.sh` stages and the Pi runs on.
    """
    out: list[tuple[str, Path | None, str]] = []
    env = os.environ.get(ENV_TABLES)
    if env:
        path = Path(env).expanduser()
        out.append((f"${ENV_TABLES}={path}", path, "present" if path.is_file() else "ABSENT"))
        return out
    out.append((f"${ENV_TABLES}", None, "unset"))
    for path in (home_dir() / FILE_NAME, Path(__file__).resolve().parent / FILE_NAME):
        out.append((str(path), path, "present" if path.is_file() else "absent"))
    return out


def tables_path() -> Path | None:
    """The derived JSON the loader will read, or None."""
    for _label, path, status in candidates():
        if path is not None and status == "present":
            return path
    return None


def find_header() -> Path | None:
    """The reader's copy of the header, or None. For the GENERATOR only.

    (1) `$OSMOSE_HAKEN_HEADER`; (2) `$HAKEN_EDITOR_REF/HE/User Guides/HakenMidi.h`
    (the variable scripts/read_editor_patch.py already honours); (3) any
    `HakenMidi*.h` under a `ref/` found walking UP from this file — a worktree
    under `.worktrees/` has no `ref/` of its own, the main checkout does —
    preferring an original over `ref/derived/`'s ASCII copy; (4) `~/.osmose/`.
    """
    env = os.environ.get(ENV_HEADER)
    if env:
        path = Path(env).expanduser()
        return path if path.is_file() else None
    editor = os.environ.get(ENV_EDITOR)
    if editor:
        path = Path(editor).expanduser() / EDITOR_PATH
        if path.is_file():
            return path
    for base in Path(__file__).resolve().parents:
        ref = base / "ref"
        if ref.is_dir():
            found = sorted(p for p in ref.rglob("HakenMidi*.h") if p.is_file())
            if found:
                originals = [p for p in found if "derived" not in p.parts]
                return (originals or found)[0]
    home = home_dir()
    if home.is_dir():
        found = sorted(p for p in home.glob("HakenMidi*.h") if p.is_file())
        if found:
            return found[0]
    return None


# ── The instructions, in one place ────────────────────────────────────────────

def instructions(looked_at: list[tuple[str, Path | None, str]] | None = None,
                 reason: str | None = None) -> str:
    """The obtaining text. `--print-instructions` and INSTALL.md say the same."""
    lines = []
    if reason:
        lines.append(f"osmose: {reason}")
    else:
        lines.append(f"osmose: the derived Haken protocol tables ({FILE_NAME}) "
                     f"were not found.")
    if looked_at:
        for label, _path, status in looked_at:
            lines.append(f"  {label:<48} {status}")
    lines += [
        "",
        "HakenMidi.h is Haken Audio's copyrighted protocol header and is not part of",
        "this distribution. Obtain the 10.52 copy yourself, then derive the tables:",
        f"  EITHER  the Haken Editor build 1052 from {EDITOR_URL},",
        f'          file "{EDITOR_PATH}"',
        f"          (sha256 {_short(KNOWN_SOURCES, 'Haken Editor')})",
        f"  OR      curl -O {BONEYARD_URL}",
        f"          (sha256 {_short(KNOWN_SOURCES, 'pachde')})",
        "  THEN    python3 scripts/gen_haken_header.py /path/to/HakenMidi.h",
        "          python3 scripts/gen_haken_header.py --check",
        f"The derived file goes to ~/{HOME_SUBDIR}/{FILE_NAME} by default; ${ENV_TABLES}",
        "names another. Any other version of the header is refused: this instrument",
        "runs firmware 10.52, and pachde-CHEM's src/em/HakenMidi.h is 10.7x.",
        "INSTALL.md § The header is the full account.",
    ]
    return "\n".join(lines)


def _short(sources: dict[str, str], label: str) -> str:
    for digest, name in sources.items():
        if label in name:
            return digest
    raise KeyError(label)


# ── The loaded header ─────────────────────────────────────────────────────────

class Header:
    """The derived JSON, indexed. Every accessor answers from the file alone."""

    def __init__(self, data: dict, path: Path | None = None):
        self.path = path
        self.schema: int = data["schema"]
        self.banner: dict = data["header"]
        self.source: dict = data["source"]
        self.text_sha256: str = data["text_sha256"]
        self._entries: dict[str, Entry] = {
            name: Entry(name=name, value=raw["value"], line=raw["line"],
                        section=raw["section"], parent=raw["parent"],
                        note=raw["note"], more=tuple(raw["more"]))
            for name, raw in data["entries"].items()}
        self._sections: list[dict] = data["sections"]
        self._ssl: dict[str, list[str]] = data["ssl"]
        self._defines: dict[str, dict] = data["defines"]
        self._prose: list[tuple[int, str]] = [tuple(p) for p in data["prose"]]
        # Order is the header's: a section lists its names in file order, and
        # `children()` answers in that order too, collisions kept.
        self._ordered: list[Entry] = [
            self._entries[name] for section in self._sections
            for name in section["names"]]
        self._children: dict[str, list[Entry]] = {}
        for e in self._ordered:
            if e.parent is not None:
                self._children.setdefault(e.parent, []).append(e)

    # ── one entry ──
    def entry(self, name: str) -> Entry:
        try:
            return self._entries[name]
        except KeyError:
            raise KeyError(f"HakenMidi.h defines no enumerator {name!r}") from None

    def value(self, name: str) -> int:
        return self.entry(name).value

    def note(self, name: str) -> str:
        return self.entry(name).note

    def more(self, name: str) -> tuple[str, ...]:
        return self.entry(name).more

    def line(self, name: str) -> int:
        return self.entry(name).line

    def __contains__(self, name: str) -> bool:
        return name in self._entries

    def names(self) -> list[str]:
        return [e.name for e in self._ordered]

    # ── structure ──
    def children(self, parent: str) -> list[Entry]:
        """The enumerators nested under `parent`, in file order, collisions kept."""
        self.entry(parent)
        return list(self._children.get(parent, ()))

    def vocabulary(self, parent: str) -> dict[int, str] | None:
        """The children as value -> name, ONLY if they enumerate 0, 1, 2 … with
        no gap and no repeated number — the rule `gen_matrix_names.py` kept,
        because a block that fails it would render a confident lie:
        `idShapeW`'s `wLastTap` and `wPulseEnd` are both 3, `idAncVal2` is
        sparse, `idHBegX` holds a bound rather than a value.
        """
        block = self.children(parent)
        if not block:
            return None
        values = [e.value for e in block]
        if len(set(values)) != len(values) or sorted(values) != list(range(len(values))):
            return None
        return {e.value: e.name for e in block}

    def sections(self) -> list[str]:
        return [s["title"] for s in self._sections]

    def keys(self, section: str) -> list[Entry]:
        """The top-level enumerators of a section (the `cc*`/`id*` keys), in order."""
        for s in self._sections:
            if s["title"] == section:
                return [self._entries[n] for n in s["names"]
                        if self._entries[n].parent is None]
        raise KeyError(f"no section {section!r}; the sections are {self.sections()}")

    def section_entries(self, section: str) -> list[Entry]:
        for s in self._sections:
            if s["title"] == section:
                return [self._entries[n] for n in s["names"]]
        raise KeyError(f"no section {section!r}; the sections are {self.sections()}")

    # ── the rest of the file ──
    def ssl(self, name: str) -> list[str]:
        """An `SSL_*` list's tokens — `"Row"`, `"(33)"` (unnamed), `"[Mod]"` (alias)."""
        try:
            return list(self._ssl[name])
        except KeyError:
            raise KeyError(f"no SSL_{name}; the lists are {sorted(self._ssl)}") from None

    def define(self, name: str) -> str:
        try:
            return self._defines[name]["text"]
        except KeyError:
            raise KeyError(f"HakenMidi.h has no #define {name}") from None

    def defines(self) -> dict[str, dict]:
        return dict(self._defines)

    def prose(self) -> list[tuple[int, str]]:
        """Every comment-only line, (line, text)."""
        return list(self._prose)


# ── Loading ───────────────────────────────────────────────────────────────────

def _read(path: Path) -> Header:
    """Read and validate one file. Raises HeaderMissing with the remediation."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HeaderMissing(instructions(
            reason=f"{path} could not be read as the derived tables ({exc}).")) from None
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise HeaderMissing(instructions(
            reason=f"{path} was written by another generator (schema "
                   f"{data.get('schema') if isinstance(data, dict) else '?'}, "
                   f"this build reads {SCHEMA}) — re-run scripts/gen_haken_header.py."))
    if data.get("text_sha256") != TEXT_SHA256:
        raise HeaderMissing(instructions(
            reason=f"{path} was derived from a header this build does not know "
                   f"(text sha256 {data.get('text_sha256')!r}, expected "
                   f"{TEXT_SHA256}) — this instrument runs firmware 10.52."))
    return Header(data, path)


def load_from(path: Path) -> Header:
    """Uncached. For the generator's `--check` and for tests."""
    return _read(path)


@functools.cache
def load() -> Header:
    """The tables, read once per process. Raises HeaderMissing."""
    looked = candidates()
    path = tables_path()
    if path is None:
        raise HeaderMissing(instructions(looked))
    return _read(path)


def require() -> Header:
    """`load()`, or the instructions on stderr and exit status 3.

    Called at import by `haken.py` and `matrix_names.py` — the two modules
    every consumer of the tables goes through — so a process without them
    stops with the same text everywhere, and no traceback.
    """
    try:
        return load()
    except HeaderMissing as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(3) from None


# ── Module-level delegates, for the common questions ─────────────────────────

def value(name: str) -> int:
    return load().value(name)


def note(name: str) -> str:
    return load().note(name)


def more(name: str) -> tuple[str, ...]:
    return load().more(name)


def line(name: str) -> int:
    return load().line(name)


def entry(name: str) -> Entry:
    return load().entry(name)


def children(parent: str) -> list[Entry]:
    return load().children(parent)


def vocabulary(parent: str) -> dict[int, str] | None:
    return load().vocabulary(parent)


def keys(section: str) -> list[Entry]:
    return load().keys(section)


def ssl(name: str) -> list[str]:
    return load().ssl(name)


def define(name: str) -> str:
    return load().define(name)


def prose() -> list[tuple[int, str]]:
    return load().prose()


#: A comment's far-right version column — `9.10 [COVID19]`, `6.14[BPK] 7.35`,
#: `[7.44]`, `6.19 re-add` — which the generator strips from every note so the
#: JSON holds what the line SAYS and not when it was said. Here rather than in
#: the generator because `ascii_vendor.py` and the tests want the same rule.
_VERSION_TOKEN = re.compile(
    r"^(\[?\d{1,2}\.\d{2}\]?(\[[A-Za-z0-9]+\])?|\[[A-Za-z0-9]+\]|re-add)$")


def strip_version_column(text: str) -> str:
    """Drop trailing version tokens; collapse the alignment whitespace."""
    segments = [s.strip() for s in re.split(r"[ \t]*\t[ \t]*|[ ]{2,}", text.strip())]
    segments = [s for s in segments if s]
    while segments and all(_VERSION_TOKEN.match(t) for t in segments[-1].split()):
        segments.pop()
    # `...remap channels to n+1 [7.44]` — one space, so no segment boundary.
    return re.sub(r"\s*\[\d{1,2}\.\d{2}\]$", "", " ".join(segments))


if __name__ == "__main__":
    # `python3 -m osmose.wire.haken_header` answers "where are the tables?",
    # which scripts/deploy.sh asks before it stages them.
    found = tables_path()
    for label, _path, status in candidates():
        print(f"  {label:<48} {status}")
    if found is None:
        print(instructions(), file=sys.stderr)
        raise SystemExit(3)
    print(found)
