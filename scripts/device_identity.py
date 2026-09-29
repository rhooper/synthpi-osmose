#!/usr/bin/env python3
"""Read the DSP's self-identification out of a captured configuration dump.

    python3 scripts/device_identity.py tests/fixtures/*.json

WHAT IT ANSWERS, from a capture already on disk and with no instrument
present: which HARDWARE the EaganMatrix DSP believes it is running on, and
which FIRMWARE VERSION it is. Both travel in every configuration dump and this
project had never looked at them.

  ch16 cc102 ccVersHi   firmware version, top 7 bits    (tx only)
  ch16 cc103 ccVersLo   firmware version, low 7 bits    version = hi<<7 | lo
  ch16 cc104 ccCVCHigh  5 bits hardware type, 2 bits cvc serial msb
  ch16 cc105 ccCVCMed   cvc serial, middle 7 bits
  ch16 cc106 ccCVCLow   cvc serial, low 7 bits
  ch16 cc111 ccEdState  4 bits led colour, 3 bits AES input rate

All five are transcribed from HakenMidi.h as shipped in the Haken Editor 1052
("User Guides/HakenMidi.h", lines 718-732 and 876-897 with CRLF stripped).

WHY IT MATTERS: two of this project's documents reason from a header whose
version was CHOSEN rather than measured, and the EaganMatrix User Guide (p.149)
warns that an Osmose runs 10.09 DSP firmware while the header is 10.52. The
device settles it in one message pair, and it does so retrospectively -- every
dump ever captured carries the answer.

READ ONLY. This never opens a MIDI port; it reads JSON captures.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# HakenMidi.h:722-727 -- the 5-bit "hardw" field of ccCVCHigh, the one place in
# Haken's protocol where the Osmose is enumerated as a hardware type.
#
# IMPORTED RATHER THAN RESTATED, since 2026-08-02. This script had its own copy
# of the table while it was the only thing that read these CCs; the app reads
# them now (`Dump.hardware_name`, the startup banner, the canary's verdict), and
# two transcriptions of one header disagreeing quietly is exactly the fault this
# project keeps writing down. `haken.py` is where the protocol vocabulary lives.
from osmose.wire import haken_header
from osmose.wire.haken import HARDWARE as HARDW

_H = haken_header.require()

# HakenMidi.h:877-885 -- ccEdState low nibble: the header's led* identifiers,
# read through the derived copy; the English is this project's.
LED = {_H.value("ledOff"): "off", _H.value("ledBlue"): "blue",
       _H.value("ledRed"): "red", _H.value("ledBrightGreen"): "bright green",
       _H.value("ledGreen"): "green", _H.value("ledWhite"): "white (calibrating)",
       _H.value("ledYellow"): "yellow (download)",
       _H.value("ledPurple"): "purple (no AES sync / CVC power off)",
       _H.value("ledBlueGreen"): "blue-green (retired)"}

# HakenMidi.h:887-896 -- ccEdState bits 4-6, likewise.
AES = {_H.value("aesInputNone"): "no AES input stream",
       _H.value("aesInputNonStd"): "AES input, nonstandard rate",
       _H.value("aesInput44p1"): "AES input 44.1 kHz",
       _H.value("aesInput48"): "AES input 48 kHz",
       _H.value("aesInput88p2"): "AES input 88.2 kHz",
       _H.value("aesInput96"): "AES input 96 kHz",
       _H.value("aesInput176p4"): "AES input 176.4 kHz",
       _H.value("aesInput192"): "AES input 192 kHz"}

CH16_CC = 0xBF


def messages(obj):
    """Yield every [status, data1, data2] triple anywhere in a decoded JSON."""
    if isinstance(obj, dict):
        for v in obj.values():
            yield from messages(v)
    elif isinstance(obj, list):
        if len(obj) == 3 and all(isinstance(x, int) for x in obj):
            yield obj
        else:
            for v in obj:
                yield from messages(v)


def identify(path: Path) -> None:
    seen: dict[int, int] = {}
    total = 0
    for m in messages(json.loads(path.read_text())):
        total += 1
        if m[0] == CH16_CC and m[1] in (102, 103, 104, 105, 106, 107, 111, 114):
            seen[m[1]] = m[2]

    print(f"{path.name}   ({total} messages)")
    if not seen:
        print("    no identity CCs in this capture "
              "(an announcement burst does not carry them)")
        print()
        return

    if 102 in seen and 103 in seen:
        raw = (seen[102] << 7) | seen[103]
        print(f"    firmware        cc102={seen[102]} cc103={seen[103]}"
              f"  ->  raw {raw}  =  version {raw // 100}.{raw % 100:02d}")
    if 104 in seen:
        hw = seen[104] >> 2
        print(f"    hardware        cc104={seen[104]}  ->  hardw {hw} = "
              f"{HARDW.get(hw, 'UNKNOWN')}")
        serial = ((seen[104] & 0x03) << 14) | (seen.get(105, 0) << 7) | seen.get(106, 0)
        print(f"    cvc serial      {serial}"
              f"{'  (0 = no CVC attached)' if serial == 0 else ''}")
    if 111 in seen:
        v = seen[111]
        print(f"    ccEdState       cc111={v}  ->  led {LED.get(v & 0x0f, '?')}, "
              f"{AES.get((v & 0x70) >> 4, '?')}")
    if 114 in seen:
        v = seen[114]
        print(f"    dsp usage       cc114={v}  ->  dsp#{v // 32}, "
              f"{(v % 32) * 4}% processing usage")
    if 107 in seen:
        print(f"    ccCont          cc107={seen[107]}")
    print()


def main() -> int:
    paths = [Path(a) for a in sys.argv[1:]]
    if not paths:
        print(__doc__)
        return 2
    for p in paths:
        identify(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
