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
# Vocabularies, transcribed from HakenMidi.h (Haken Editor 1052 copy,
# "User Guides/HakenMidi.h", (C) Lippold Haken 1999-2025).
# Line numbers below are into that file with CRLF stripped.
# ---------------------------------------------------------------------------

# SSL_ch16, HakenMidi.h:185-211. Names in [brackets] there are aliases that the
# DSP translates to ch1/ch2; kept here with the brackets so the distinction
# survives into the output.
CC16 = {
    0: "BankH", 1: "[Mod]", 2: "[Breath]", 4: "[Foot]", 6: "[DataH]",
    7: "[Vol]", 8: "[OctShift]", 9: "[MonoSw]", 10: "[FineTune]",
    11: "[Express]", 12: "[i]", 13: "[ii]", 14: "[iii]", 15: "[iv]",
    16: "[v]", 17: "[vi]", 18: "[Post]", 19: "[AudIn]",
    20: "[Reci1]", 21: "[Reci2]", 22: "[Reci3]", 23: "[Reci4]",
    24: "[ReciMix]", 25: "[RoundRate]", 26: "[Pre]", 27: "[Atten]",
    28: "[RndIni]", 29: "[Jack1]", 30: "[Jack2]", 31: "[Advance]",
    32: "BankL", 34: "FormSel", 35: "FormCopy", 36: "MacrUses", 37: "PedTyp",
    38: "[DataL]",
    40: "Row", 41: "Col", 42: "MatDecLo", 43: "MatDecHi", 44: "MatVal",
    45: "MatOp", 46: "Neighbor", 47: "ModMatInd", 48: "ModMatVal",
    51: "Grid",
    56: "Stream", 57: "AnlysName", 59: "MiniMicro_LB",
    67: "[HpLevel]", 68: "[LineLevel]", 69: "[Sos2]", 70: "[Actuatn]",
    71: "PolyTrad", 72: "PolyDsp", 73: "PolyCvc", 74: "ccY",
    75: "Test", 76: "Min1", 77: "Max1", 78: "Min2", 79: "Max2", 80: "QBias",
    82: "LpDetect",
    83: "[EqTilt]", 84: "[EqFrq]", 85: "[EqMix]", 86: "[FracPed]", 87: "Frac",
    88: "[MSpL]", 89: "[MSpH]", 90: "[ThrDrv]", 91: "[AtkCut]",
    92: "[RatMkp]", 93: "[CoThMix]", 95: "[Reci5]", 96: "[Reci6]",
    97: "[FracPedEx]", 98: "NrpnL", 99: "NrpnH", 100: "RpnL", 101: "RpnH",
    102: "VersHi", 103: "VersLo", 104: "CVCHi", 105: "CVCMed", 106: "CVCLo",
    107: "Cont", 109: "Task",
    110: "DInfo", 111: "LedAes", 112: "Store", 113: "SNBN", 114: "UsgDisp",
    115: "LogDump", 116: "Editor", 118: "EdReply", 119: "ArcCnt",
    120: "SoundOff",
    122: "CRC0", 123: "CRC1", 124: "CRC2", 125: "CRC3", 126: "CRC4",
    127: "MPE",
}

# SSL_ch1_ch2, HakenMidi.h:158-181, condensed to the names this script needs.
CC1 = {
    0: "BankH", 6: "DataH", 7: "Vol", 8: "OctShift", 11: "Express",
    12: "i", 13: "ii", 14: "iii", 15: "iv", 16: "v", 17: "vi",
    18: "Post", 19: "AudIn", 20: "Reci1", 21: "Reci2", 22: "Reci3",
    23: "Reci4", 24: "ReciMix", 25: "RoundRate", 26: "Pre", 27: "Atten",
    29: "Jack1", 30: "Jack2", 31: "Advance", 32: "BankL", 38: "DataL",
    64: "Sus", 65: "Stretch", 66: "Sos", 69: "Sos2", 74: "ccY",
    82: "LpDetect", 83: "EqTilt", 84: "EqFrq", 85: "EqMix",
    86: "FracPed", 87: "Frac", 88: "MSpL", 89: "MSpH",
    90: "ThrDrv", 91: "AtkCut", 92: "RatMkp", 93: "CoThMix",
    95: "Reci5", 96: "Reci6", 97: "FracPedEx", 120: "SoundOff", 127: "MPE",
}

# SSL_streams, HakenMidi.h:213-217.
STREAMS = [
    "Name", "ConText", "Graph", "GraphO1", "GraphO2", "GraphT0", "GraphT1",
    "Log", "UpdF2", "DemoAst", "Float", "Kinetic", "BiqSin", "Sys", "Conv",
    "Thumbnail", "MacroH", "MacroL", "MacrUses", "Form_Poke", "Mat_Poke",
    "Graph_Poke", "GraphO1_Poke", "GraphO2_Poke", "Kinet_Poke",
    "BiqSin_Poke", "Conv_Poke", "AnlysName",
]

# SSL_ccTask, HakenMidi.h:265-289. Only the values this script is likely to
# meet are spelled out; the rest fall back to the positional list.
# SIM905 offers to pre-split this into a list literal. Refused: the split
# form is one 2,000-character line, and what makes this table checkable
# against HakenMidi.h is that it wraps where the header wraps.
_TASK_LIST = (  # noqa: SIM905
    "downloadOkBoot downloadFail downloadOkChained doneCopy downloadOkData "
    "archiveOk archiveFail value7available curGloToFlash reduceGain "
    "reducePoly inFactCalib eraseMessage noSync cvcPower dspMismatch "
    "configToMidi startFirmware startData burnUserArea endDataDownload "
    "midiLoopbackDetected txtToMidi helloWorld begSync endSync doneSync "
    "syncFail doUpdate2 createLed testBegin testErr userToMidi "
    "PresetRequiresManualUpdate resetCalib refineCalib midiTxFullRate "
    "midiTxOneThirdRate midiTx5PercentRate sysToMidi endSysNames factCalib "
    "doUpdateFile1 burnUser489 dspReboot surfAlign addTrim delTrim resetTrim "
    "beginSysNames anlysToMidi storeFactSetup decPreset incPreset "
    "beginUserNames endUserNames clearTopo preEraseUpdF1 preEraseUpdF2 "
    "preEraseUpdF3 remakeSRMahl doneFactProg failFactProg usbTxNoAck "
    "MidiRxOver MidiTxOver MidiRxSyntax MidiRxBitErr sensComm nan dspSeq "
    "burnUserMiniMicro MidiLog0 MidiLog1 MidiLog2 MidiLog3 burnRecov489 "
    "burnRecov364 burnRecovMiniMicro loadsToMidi pitchGrid1 pitchGrid2 "
    "pitchGrid3 pitchGrid4 pitchGrid5 pitchGrid6 pitchGrid7 pitchGrid8 "
    "numDecMat numIncMat mendDisco rebootRecov stageUp stageDown stageDok1 "
    "stageDok2 stageDok3 stageDfail1 stageDfail2 stageDfail3 rebootFinaliz "
    "gridToFlash mendDiv startUpdF2 doneSRMahl pullConv pullSSet DemoUset1 "
    "DemoUset2 DemoUset3 DemoUset4 DemoUset5 DemoUset6 DemoUset7 DemoUset8 "
    "EmptyUset1 EmptyUset2 EmptyUset3 EmptyUset4 EmptyUset5 EmptyUset6 "
    "EmptyUset7 EmptyUset8 burnUser593 burnRecov593 (125) (126) rebootUser"
).split()
TASKS = {i: n for i, n in enumerate(_TASK_LIST)}

# ccCVCHigh top-5-bit "hardw" field, HakenMidi.h:722-727. This is the only
# place in the header where the Osmose is enumerated as hardware.
HARDW = {
    1: "light action full", 2: "light action half",
    3: "classic full", 4: "classic half",
    5: "ContinuuMini", 6: "Osmose (hw_o49)",
    7: "slim 22L6x", 8: "slim 46L6x", 9: "slim 70L6x",
    10: "EaganMatrix Module", 11: "EaganMatrix Micro",
}

# ccDInfo, HakenMidi.h:838-... -- only the handful used at connect.
DINFO = {0: "profileEnd"}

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
