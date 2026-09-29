#!/usr/bin/env python3
"""Make ASCII-clean copies of the vendor's text files, because grep LIES on them.

    python3 scripts/ascii_vendor.py          # write ref/derived/, report
    python3 scripts/ascii_vendor.py --check  # verify they are current

THE FAULT THIS EXISTS FOR, and it is the silent kind. `HakenMidi.h` — the
vendor header this whole project reasons from — contains two cp1252 bytes:
0x93 and 0x94, the smart quotes around "MPE Strike Value" on one line of prose.
That is enough to make **grep return NOTHING for the entire file** on macOS:

    $ grep -n "117" "ref/.../HakenMidi.h"
    $                                    <- no output, exit as if no matches

No error. No warning. Exit status indistinguishable from "there are no
matches". `awk` at least says "multibyte conversion failure" before giving up;
grep just goes quiet.

**SO EVERY NEGATIVE ANYBODY HAS EVER CONCLUDED FROM GREPPING THIS HEADER IS
UNSOUND** — not necessarily wrong, but arrived at by a method that cannot tell
*absent* from *unreadable*, which is the same shape as half the traps in
`CLAUDE.md`. It bit twice on 2026-08-02 inside an hour: once concluding the
header has no favourites concept (true, as it turns out, but not shown), and
once concluding CC 111 and CC 117 were unnamed in it (both ARE named).

WHY A COPY AND NOT AN EDIT. `ref/` is 183 MB of somebody else's application,
gitignored, not ours to redistribute, and this project's standing rule is that
it is READ ONLY — so that it can be re-synced from the vendor's own download
and compared byte for byte against what they ship. Editing the header in place
would destroy exactly that property, and the corruption would be invisible: an
ASCII-ised header looks perfect and no longer matches what Haken published.
The copies go in `ref/derived/`, which is inside the gitignore and so is never
committed or redistributed either.

WHAT IT DOES NOT DO. It does not "strip" anything. Each non-ASCII byte is
TRANSLITERATED to the ASCII that means the same thing — a left double quote
becomes `"` — and the report says exactly which bytes were replaced and where,
so a reader can check that nothing of consequence was changed. A byte it has no
mapping for is a HARD ERROR rather than a guess: silently mangling a vendor
source is the failure mode this file exists to prevent, and doing it in the
name of fixing a search would be perfect.

Created 2026-08-02, after grep silently answered "no matches" for a header that
contained the answer.

WHAT THIS IS NOT, since 2026-09-29: the way the app reads the header. That is
`scripts/gen_haken_header.py`, which derives the protocol tables from the
reader's own copy — canonicalised through the same TRANSLITERATE table this
script now imports from `osmose/wire/haken_header.py`. This one still makes a
greppable copy of every vendor text file, header included.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# THE ONE TABLE, since 2026-09-29: the loader that reads the DERIVED header
# (scripts/gen_haken_header.py writes it, osmose/wire/haken_header.py reads
# it) needs the same byte map to canonicalise a Windows-1252 copy, so it owns
# the table and this script borrows it. Two copies would have drifted in the
# one direction nothing checks.
from osmose.wire.haken_header import TRANSLITERATE  # noqa: E402

VENDOR = ROOT / "ref"
DERIVED = VENDOR / "derived"

#: Which vendor files are worth a clean copy: HAKEN'S OWN DOCUMENTATION, and
#: not the Max/C74 runtime the editor happens to be built on. The first run of
#: this refused on `max-keycommands.txt` (byte 0xE2, a UTF-8 lead byte) — which
#: is Cycling '74's file about keyboard shortcuts in Max, has nothing to say
#: about this instrument, and would have had its encoding guessed at for no
#: reason. Narrow scope IS the safety property here: every file this touches
#: should be one somebody might actually cite as evidence.
WANTED = (
    "HE/User Guides/HakenMidi.h",
    "HE/User Guides/*.txt",
    "HE/Firmware/*.txt",
)


def targets() -> list[Path]:
    found: list[Path] = []
    for pattern in WANTED:
        for root in VENDOR.iterdir():
            if not root.is_dir() or root == DERIVED:
                continue
            found += [p for p in root.glob(pattern) if p.is_file()]
    return sorted(set(found))


def clean(raw: bytes, where: Path) -> tuple[str, dict[int, int]]:
    """Transliterate, or refuse. Returns the text and a byte->count report."""
    seen: dict[int, int] = {}
    out: list[str] = []
    for byte in raw:
        if byte < 128:
            out.append(chr(byte))
            continue
        seen[byte] = seen.get(byte, 0) + 1
        if byte not in TRANSLITERATE:
            raise SystemExit(
                f"REFUSING: {where.name} contains byte {byte:#04x}, which this "
                f"script has no mapping for.\n"
                f"  Guessing would silently mangle a vendor source, which is "
                f"the exact fault\n  this script exists to prevent. Add it to "
                f"TRANSLITERATE with a comment saying\n  what it means, having "
                f"looked at the context first.")
        out.append(TRANSLITERATE[byte])
    return "".join(out), seen


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true",
                        help="verify the copies are current; write nothing")
    args = parser.parse_args()

    if not VENDOR.is_dir():
        print(f"no {VENDOR.relative_to(ROOT)}/ — nothing to do. It is "
              f"gitignored, so a fresh\nclone will not have it.", file=sys.stderr)
        return 0

    found = targets()
    if not found:
        print("no vendor text files found.", file=sys.stderr)
        return 1

    stale = 0
    for path in found:
        text, replaced = clean(path.read_bytes(), path)
        out = DERIVED / path.relative_to(VENDOR)
        note = (f"  {', '.join(f'{b:#04x} x{n}' for b, n in sorted(replaced.items()))}"
                if replaced else "  pure ASCII already")

        if args.check:
            # BYTES, not read_text(): the copies keep the vendor's CRLF, and
            # read_text()'s universal newlines fold it away — so this said
            # STALE for every current copy from 2026-08-02 to 2026-09-29.
            current = out.is_file() and out.read_bytes() == text.encode("ascii")
            print(f"{'OK  ' if current else 'STALE'} {out.relative_to(ROOT)}\n{note}")
            stale += 0 if current else 1
            continue

        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text)
        print(f"wrote {out.relative_to(ROOT)}\n{note}")

    if args.check and stale:
        print(f"\n{stale} copy/copies are stale — rerun without --check.")
        return 1
    if not args.check:
        print(f"\n{len(found)} file(s). grep these, not the originals:\n"
              f"  {DERIVED.relative_to(ROOT)}/\n"
              f"The originals stay byte-for-byte as Haken shipped them, so they "
              f"can still be\ncompared against a fresh download.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
