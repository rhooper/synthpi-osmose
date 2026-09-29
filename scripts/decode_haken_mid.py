#!/usr/bin/env python3
"""Decode a Haken Editor .mid file into named protocol traffic.

    python3 scripts/decode_haken_mid.py FILE.mid [FILE.mid ...]
    python3 scripts/decode_haken_mid.py --raw FILE.mid      # no folding

WHAT THIS IS FOR: the shipped Haken Editor carries .mid files that are not
music -- they are recorded protocol. `Data/Continuum Request Profile.mid` is
the editor's connect-time interrogation; `Firmware/*.mid` are firmware and
synthesis-data images; `Firmware/SysPresets/**` are preset archives. Read as
notes they are gibberish; read against HakenMidi.h they are a transcript.

It names every message from the header's own vocabularies, so the output can
be checked against `HakenMidi.h` line by line rather than believed.

SCOPE WARNING, and it is the whole reason this script prints what it prints:
a file called "Continuum ..." is evidence about a CONTINUUM. The Osmose shares
the EaganMatrix sound engine and NOT the mainboard around it, so a message in
here is only evidence about our instrument if it addresses the engine. The
summary at the end splits the traffic on exactly that line and refuses to
guess for anything it cannot place.

READ ONLY. This never opens a MIDI port.
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

import mido

# ---------------------------------------------------------------------------
# Vocabularies, READ from the derived HakenMidi.h — the header's own SSL_*
# lists and blocks through osmose/wire/haken_header.py (INSTALL.md § The
# header), never transcribed here. Line numbers are into the 10.52 file.
# ---------------------------------------------------------------------------
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from osmose.wire import haken_header
from osmose.wire.haken import HARDWARE as HARDW

_H = haken_header.require()


def _ssl_table(name: str) -> dict[int, str]:
    """An SSL_* list as number -> name, skipping the `(n)` unnamed slots.

    Names in [brackets] in SSL_ch16 are aliases the DSP translates to
    ch1/ch2; they keep their brackets so the distinction survives into the
    output.
    """
    return {i: token for i, token in enumerate(_H.ssl(name))
            if not token.startswith("(")}


CC16 = _ssl_table("ch16")          # SSL_ch16,    HakenMidi.h:185-211
CC1 = _ssl_table("ch1_ch2")        # SSL_ch1_ch2, HakenMidi.h:158-181
STREAMS = _H.ssl("streams")        # SSL_streams, HakenMidi.h:213-217
TASKS = _ssl_table("ccTask")       # SSL_ccTask,  HakenMidi.h:265-289
# ccDInfo, HakenMidi.h:838-... -- only the one used at connect.
DINFO = {_H.value("profileEnd"): "profileEnd"}

# Which ch16 CCs address the SHARED EaganMatrix engine, and which address the
# host device's own hardware. This split is the point of the script: it is
# stated once, here, and everything downstream reads it.
ENGINE_CC = {
    0, 32, 34, 35, 36, 38, 40, 41, 42, 43, 44, 45, 46, 47, 48, 51, 56,
    57, 71, 72, 87, 109, 112,
}
HOST_HARDWARE_CC = {75, 76, 77, 78, 79, 80, 104, 105, 106, 111, 113, 114}


def cc_name(channel: int, control: int) -> str:
    table = CC16 if channel == 15 else CC1
    return table.get(control, f"cc{control}")


def scope_of(channel: int, control: int) -> str:
    """EaganMatrix / host-hardware / unknown, for one ch16 CC."""
    if channel != 15:
        return "engine"          # ch1/ch2 control traffic is the engine's
    if control in ENGINE_CC:
        return "engine"
    if control in HOST_HARDWARE_CC:
        return "host-hardware"
    return "unknown"


def describe(msg) -> str:
    if msg.type == "control_change":
        ch, cc, val = msg.channel + 1, msg.control, msg.value
        name = cc_name(msg.channel, cc)
        extra = ""
        if msg.channel == 15 and cc == 56:
            extra = f"  -> stream {val} = s_{STREAMS[val]}" if val < len(STREAMS) else f"  -> stream {val} = ?"
        elif msg.channel == 15 and cc == 109:
            extra = f"  -> task {val} = {TASKS.get(val, '?')}"
        elif msg.channel == 15 and cc == 110:
            extra = f"  -> dinfo {val} = {DINFO.get(val, '?')}"
        elif msg.channel == 15 and cc == 104:
            hw, ser = val >> 2, val & 0x03
            extra = f"  -> hardw {hw} = {HARDW.get(hw, '?')}, serial msb {ser}"
        elif msg.channel == 15 and cc == 116:
            extra = "  -> 'Continuum Editor is out there'"
        return f"ch{ch:<2} cc{cc:<3} {name:<12} = {val:<4}{extra}"
    if msg.type == "polytouch":
        # sData: two 7-bit bytes per message, on ch16. HakenMidi.h:81.
        return (f"ch{msg.channel + 1:<2} sData        ({msg.note:>3},{msg.value:>3})"
                f"   {_ascii(msg.note)}{_ascii(msg.value)}")
    if msg.type == "aftertouch":
        # Channel pressure, ONE 7-bit byte. The header defines sData as
        # polyphonic pressure (0xAF), but the preset archives under
        # User Guides/Tutorials use channel pressure (0xDF) and carry one byte
        # per message -- readable as ASCII, so it is the same payload in an
        # older frame. Noted rather than explained; the archives that use it
        # stamp firmware 5.50 in cc102/103.
        return (f"ch{msg.channel + 1:<2} chanPress    ({msg.value:>3})"
                f"        {_ascii(msg.value)}")
    if msg.type == "program_change":
        return f"ch{msg.channel + 1:<2} progChg      = {msg.program}"
    return f"ch{getattr(msg, 'channel', -1) + 1:<2} {msg.type} {msg}"


def _ascii(b: int) -> str:
    return chr(b) if 32 <= b < 127 else "."


def report(path: Path, raw: bool) -> None:
    mid = mido.MidiFile(path)
    msgs = [m for track in mid.tracks for m in track if not m.is_meta]
    print("=" * 78)
    print(path.name)
    print(f"  format {mid.type}, {len(mid.tracks)} track(s), "
          f"{len(msgs)} non-meta messages, {path.stat().st_size} bytes")
    print("=" * 78)

    kinds = Counter(m.type for m in msgs)
    print("message types:", dict(kinds))

    scopes = Counter()
    for m in msgs:
        if m.type == "control_change":
            scopes[scope_of(m.channel, m.control)] += 1
        elif m.type == "polytouch":
            scopes["engine"] += 1          # sData is always engine config
        else:
            scopes["unknown"] += 1
    print("scope split:", dict(scopes))
    print()

    if raw or len(msgs) <= 400:
        for i, m in enumerate(msgs):
            print(f"  {i:>4}  {describe(m)}")
    else:
        for i, m in enumerate(msgs[:120]):
            print(f"  {i:>4}  {describe(m)}")
        print(f"  ... {len(msgs) - 240} messages elided ...")
        for i, m in enumerate(msgs[-120:], start=len(msgs) - 120):
            print(f"  {i:>4}  {describe(m)}")
    print()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--raw", action="store_true", help="print every message")
    args = ap.parse_args()
    for p in args.files:
        try:
            report(p, args.raw)
        except Exception as exc:                      # noqa: BLE001
            print(f"{p.name}: could not read as a MIDI file: {exc!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
