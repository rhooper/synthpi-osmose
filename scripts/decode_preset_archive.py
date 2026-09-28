#!/usr/bin/env python3
"""Decode a Haken Editor preset ARCHIVE (.mid) into the configuration it states.

WHY THIS MATTERS. `ref/Haken Editor 1052/HE/Firmware/SysPresets/Osmose/` holds
**529 .mid archives — the Osmose's own factory system presets**, listed by
`Firmware/Update File2 1052 Osmose.txt`. An archive is not a song: it is a
recording of the configuration MIDI for one preset, which the Editor plays back
verbatim to load it (`seq` -> `s seqToCont` -> `midiout`, `_Haken_Editor_.maxpat`
obj-22). So every factory preset's control text and its full EaganMatrix patch
are readable OFF DISK, with no instrument and no ~605-message dump. Across the
529 files: 529 carry `s_ConText`, the patch averages 49 points, and **none
carries `s_Name`** — the name is the filename, and `Update File2 1052
Osmose.txt` is what binds it to a slot.

Verified against this repository's own capture: `fat model d.mid` decodes to
byte-identical `s_ConText` and an identical 25-cell patch to
`tests/fixtures/config-dump-fat-model-d.json` (off the tree since 2026-09-28: the private osmose-data repository's fixtures/, and git history), taken off the real Osmose.
`--verify` re-runs that comparison.

TRANSMIT ONLY IN THE READING SENSE. This script opens no MIDI port and writes
nothing. Do not "play" an archive at the instrument on the strength of it.

THE ARCHIVE ENCODING IS NOT THE LIVE ENCODING, and that is the one thing to
carry away before using this for anything:

  * live wire            archive file
    ch16 0xAF (id,val)   ch16 0xDF, ONE byte per sData byte (channel pressure)
    ch16 cc40/41/44      ch15 (0xBE) cc102/103/104 == row / col / value
    ch16 cc43            ch15 cc116
    stream 19 + sData    ch15 CC NUMBER == s_Form_Poke id, after ch15 cc34
                         selects the formula
    stream 20 + sData    ch16 CC number == s_Mat_Poke id — PARTLY DECODED ONLY

    The ch16 CC space is the ragged part: it also carries the ch1 aliases the
    header describes ("cc in brackets are reserved on ch16 for preset files"),
    and nothing in the file distinguishes them. Six ids are confirmed against a
    real dump (`VERIFIED_POKE_IDS`); the rest is printed and not interpreted.

  * ccMatVal in these archives uses the PRE-10.30 value table: W/X/Y/Z, the
    fractional constant, 1..9, squared and cubed sit 22 lower than they do on
    the wire today, because the A'..V' bank (matA_ = 23, "10.30") had not been
    added when they were written. Both numbers are printed.

Usage:
    decode_preset_archive.py <archive.mid>
    decode_preset_archive.py --raw <archive.mid>     # every message, undecoded
    decode_preset_archive.py --verify                # against the repo's capture
"""

import json
import os
import pathlib
import struct
import sys

# ── The archive's own multiplexing ────────────────────────────────────────────
# On ch15 the CC number is an id, not a controller, so these three are the only
# numbers in that space that mean the matrix. They were read out of the files
# and confirmed cell-for-cell against a real dump; the header does not document
# channel 15 at all.
ARC_ROW, ARC_COL, ARC_VAL, ARC_DEC_HI = 102, 103, 104, 116
ARC_FORM_SEL = 34

# ccMatVal, pre-10.30. matA..matV are 1..22 in both; everything above shifted up
# by 22 when the A'..V' bank was inserted at 23.
LEGACY_SHIFT_AT, LEGACY_SHIFT = 23, 22

MUTE_BIT = 0x40

# The ch16 CC space in an archive carries BOTH the bracketed ch1 aliases the
# header describes ("cc in brackets are reserved on ch16 for preset files, but
# will be translated to ch1/ch2") AND s_Mat_Poke ids, and nothing in the file
# says which is which. These five were checked one by one against this repo's
# real capture of `fat model d` and each matched the dump's stream-20 exactly.
# Everything else in that space is REPORTED AND NOT INTERPRETED.
VERIFIED_POKE_IDS = {40: "BendRange", 44: "MiddleC", 48: "MonoInterv",
                     52: "Pedal1", 53: "Pedal2", 54: "JackShift"}


def messages(path: pathlib.Path):
    """Yield (status, data-bytes) for a standard MIDI file, running status honoured."""
    b = path.read_bytes()
    if b[:4] != b"MThd":
        raise SystemExit(f"{path}: not a MIDI file")
    ntracks = struct.unpack(">H", b[10:12])[0]
    i = 8 + struct.unpack(">I", b[4:8])[0]

    def vlq(j):
        v = 0
        while True:
            c = b[j]
            j += 1
            v = (v << 7) | (c & 0x7F)
            if not c & 0x80:
                return v, j

    for _ in range(ntracks):
        if b[i:i + 4] != b"MTrk":
            raise SystemExit(f"{path}: expected MTrk at {i}")
        length = struct.unpack(">I", b[i + 4:i + 8])[0]
        end, i = i + 8 + length, i + 8
        running = None
        while i < end:
            _, i = vlq(i)          # delta time, discarded
            status = b[i]
            if status & 0x80:
                i += 1
                running = status if status < 0xF0 else None
            else:
                status = running
                if status is None:
                    raise SystemExit(f"{path}: data byte with no running status")
            if status == 0xFF:
                i += 1
                n, i = vlq(i)
                i += n
                continue
            if status in (0xF0, 0xF7):
                n, i = vlq(i)
                i += n
                continue
            n = 1 if (status & 0xF0) in (0xC0, 0xD0) else 2
            yield status, tuple(b[i:i + n])
            i += n
        i = end


def to_live_matval(v: int) -> int:
    """Archive ccMatVal -> the value the wire uses today."""
    bare, mute = v & ~MUTE_BIT, v & MUTE_BIT
    if bare >= LEGACY_SHIFT_AT:
        bare += LEGACY_SHIFT
    return bare | mute


class Archive:
    def __init__(self) -> None:
        self.name = ""
        self.context = ""
        self.streams: dict[int, list[int]] = {}
        # ch16 CC number -> value. AMBIGUOUS ON PURPOSE: the archive puts two
        # different things in this space and only part of it is decoded. See
        # docs/HAKEN_EDITOR_EVIDENCE.md § The archive encoding.
        self.ch16_cc: dict[int, int] = {}
        self.ch1: dict[int, int] = {}
        self.cells: dict[tuple[int, int], tuple[int, int]] = {}  # (row,col) -> (val, dec_hi)
        self.formulas: dict[int, dict[int, int]] = {}
        self.framing: list[tuple[int, int]] = []


def decode(path: pathlib.Path) -> Archive:
    a = Archive()
    stream: int | None = None
    pending: list[int] = []
    row = col = dec_hi = None
    formula: int | None = None

    def close_stream():
        nonlocal pending
        if stream is not None and pending:
            a.streams.setdefault(stream, []).extend(pending)
        pending = []

    for status, data in messages(path):
        kind, chan = status & 0xF0, status & 0x0F
        if kind == 0xD0 and chan == 15:          # archive sData: one byte each
            pending.append(data[0])
            continue
        if kind == 0xA0 and chan == 15:          # live sData, if ever present
            pending.extend(data)
            continue
        if kind != 0xB0:
            continue
        cc, value = data
        if chan == 15:                           # ch16
            if cc == 56:
                close_stream()
                stream = None if value == 127 else value
            # Two arms, one body, and SIM114 wants them joined. Refused:
            # 110/119 are framing and 102/103 are the version stamp, and
            # the next reader who has to treat one differently should
            # find them already apart.
            elif cc in (110, 119):  # noqa: SIM114
                a.framing.append((cc, value))
            elif cc in (102, 103):               # ccVersHi / ccVersLo
                a.framing.append((cc, value))
            else:
                a.ch16_cc[cc] = value
        elif chan == 14:                         # ch15 — matrix and formulas
            if cc == ARC_ROW:
                row = value
            elif cc == ARC_COL:
                col = value
            elif cc == ARC_DEC_HI:
                dec_hi = value
            elif cc == ARC_VAL:
                a.cells[(row, col)] = (value, dec_hi)
                dec_hi = None
            elif cc == ARC_FORM_SEL:
                formula = value
            elif cc in (110,):
                a.framing.append((1000 + cc, value))
            elif formula is not None:
                a.formulas.setdefault(formula, {})[cc] = value
        elif chan == 0:
            a.ch1[cc] = value
    close_stream()
    if 0 in a.streams:
        a.name = "".join(chr(c) for c in a.streams[0] if c).strip()
    if 1 in a.streams:
        a.context = "".join(chr(c) for c in a.streams[1] if c)
    return a


def report(path: pathlib.Path) -> None:
    a = decode(path)
    print(f"# {path.name}")
    print(f"control txt {a.context!r}")
    print(f"ch16 cc     {len(a.ch16_cc)} (see VERIFIED_POKE_IDS): "
          + " ".join(f"{k}={v}" for k, v in sorted(a.ch16_cc.items())))
    print("  of those, confirmed s_Mat_Poke ids: "
          + " ".join(f"{VERIFIED_POKE_IDS[k]}({k})={a.ch16_cc[k]}"
                     for k in sorted(VERIFIED_POKE_IDS) if k in a.ch16_cc))
    print(f"patch       {len(a.cells)} points  (value shown as archive -> live)")
    for (r, c), (v, dec) in sorted(a.cells.items()):
        live = to_live_matval(v)
        tail = f"  dec_hi={dec}" if dec is not None else ""
        muted = "  MUTED" if v & MUTE_BIT else ""
        print(f"    row {r:2d} col {c:2d}  {v:3d} -> {live:3d}{tail}{muted}")
    print(f"formulas    {len(a.formulas)} referenced: {sorted(a.formulas)}")


def verify() -> int:
    """Decode `fat model d.mid` and compare with this repo's real capture."""
    from read_editor_patch import REF
    archive = REF / "HE/Firmware/SysPresets/Osmose/fat model d.mid"
    # The hardware capture left the tree 2026-09-28 for the private
    # osmose-data repository (vendor data; git history has it).
    data = os.environ.get("OSMOSE_DATA",
                          str(pathlib.Path(__file__).resolve().parents[2] / "osmose-data"))
    capture = pathlib.Path(data) / "fixtures" / "config-dump-fat-model-d.json"
    if not capture.exists():
        print(f"no capture at {capture} — set OSMOSE_DATA to the osmose-data checkout",
              file=sys.stderr)
        return 2
    a = decode(archive)

    raw = json.loads(capture.read_text())
    row = col = dec = None
    live_cells: dict[tuple[int, int], tuple[int, int]] = {}
    live_text: list[int] = []
    stream = None
    for m in raw:
        if m[0] == 0xAF and stream == 1:
            live_text.extend(m[1:])
        elif m[0] != 0xBF:
            continue
        elif m[1] == 56:
            stream = None if m[2] == 127 else m[2]
        elif m[1] == 40:
            row = m[2]
        elif m[1] == 41:
            col = m[2]
        elif m[1] == 43:
            dec = m[2]
        elif m[1] == 44:
            live_cells[(row, col)] = (m[2], dec)
            dec = None

    ok = True
    text = "".join(chr(c) for c in live_text if c)
    if text != a.context:
        ok = False
        print("control text DIFFERS")
        print(f"  archive {a.context!r}")
        print(f"  capture {text!r}")
    else:
        print(f"control text identical ({len(text)} chars)")

    translated = {k: (to_live_matval(v), d) for k, (v, d) in a.cells.items()}
    if translated != live_cells:
        ok = False
        print("patch DIFFERS")
        for k in sorted(set(translated) | set(live_cells)):
            if translated.get(k) != live_cells.get(k):
                print(f"  {k}: archive {translated.get(k)} capture {live_cells.get(k)}")
    else:
        print(f"patch identical ({len(live_cells)} points, "
              f"including every fractional constant)")
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    if "--verify" in argv:
        return verify()
    args = [a for a in argv[1:] if not a.startswith("-")]
    if not args:
        raise SystemExit(__doc__)
    if "--raw" in argv:
        for status, data in messages(pathlib.Path(args[0])):
            print(f"{status:02x} ch{(status & 0x0F) + 1:<2} {data}")
        return 0
    report(pathlib.Path(args[0]))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    sys.exit(main(sys.argv))
