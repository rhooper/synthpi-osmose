#!/usr/bin/env python3
"""Recovery pass for presets that come back silent under the plain-press
stimulus capture_audio_sweep.py uses (a script never committed — see
TODO.md § Audio-capture sweep). Adds sustained channel pressure
(value 127) after the note-on — velocity 127 is already the MIDI ceiling,
so pressure is the only "hit it harder" left, and this project's own
findings say pressure (not velocity) is what actually sustains volume on
this instrument. Same output pipeline as the main sweep: FLAC, tiered
release timing pulled from the preset's own RECI_TYPE.

2026-08-12: run against the 7 presets capture_audio_sweep.py's ALSA-xrun
retry logic still could not recover (see TODO.md / RELEASES.md for the
full 609-preset sweep account). 3 of 7 came back with real signal here —
'dubby reeds' (34:28), 'mafrila' (34:48), 'onereed tenor' (34:54) — and
were written into ~/osmose-data/audio/. The other 4 ('empty' 31:15,
'scratching fdn' 33:25, 'testbench' 33:88, 'saxman' 34:62) stayed at the
noise floor even at max velocity + max pressure — a genuine gap, not a
capture bug; nothing louder to try over plain MIDI on this instrument.

Usage (on the Pi, venv active):
    OSMOSE_DB_URL="sqlite:///$HOME/osmose-data/preset_database_v2.db" \\
        python3 scripts/capture_pressure_recovery.py
Edit SLOTS below to target different presets.
"""
import os
import signal
import subprocess
import sys
import time
import wave

sys.path.insert(0, os.path.expanduser("~/osmose"))
sys.path.insert(0, os.path.expanduser("~/osmose/scripts"))

import mido
import numpy as np
import sounddevice as sd
from audio_input import (
    DEFAULT_INPUT_CHANNELS,
    boost_output,
    parse_input_channels,
)
from capture_raw import Link

from osmose.store.presets import PresetDatabase
from osmose.wire import haken

# The Osmose is wired to Scarlett input channels 3/4, not the interface's
# default 1/2 — found 2026-08-13, see audio_input.py.
INPUT_CHANNELS = parse_input_channels(DEFAULT_INPUT_CHANNELS)

SR = 96000
NOTE = 60
VELOCITY = 127
PRESSURE = 127
HOLD_S = 2.0
MARGIN_S = 0.5
OUT_DIR = os.path.expanduser("~/osmose-data/audio")

TIER_SHORT, TIER_MEDIUM, TIER_LONG = (2.0, 8.0), (4.0, 14.0), (7.0, 22.0)
RECI_TIER = {
    haken.ReciType.SHORT_REVERB: TIER_SHORT, haken.ReciType.MOD_DELAY: TIER_MEDIUM,
    haken.ReciType.SWEPT_ECHO: TIER_MEDIUM, haken.ReciType.ANALOG_ECHO: TIER_MEDIUM,
    haken.ReciType.LPF_ECHO: TIER_MEDIUM, haken.ReciType.HPF_ECHO: TIER_MEDIUM,
    haken.ReciType.LONG_REVERB: TIER_LONG,
}

# The 7 presets capture_audio_sweep.py's retry logic still couldn't
# recover as of the 2026-08-12 full-library sweep. Edit freely for a
# future recovery pass.
SLOTS = [
    (31, 15, "empty"),
    (33, 25, "scratching fdn"),
    (33, 88, "testbench"),
    (34, 28, "dubby reeds"),
    (34, 48, "mafrila"),
    (34, 54, "onereed tenor"),
    (34, 62, "saxman"),
]


def dbfs(x):
    return 20 * np.log10(x) if x > 1e-9 else float("-inf")


def tier_for(matrix):
    raw = matrix.get(haken.Mat.RECI_TYPE) if matrix else None
    if raw is None:
        return TIER_SHORT
    try:
        return RECI_TIER.get(haken.ReciType(raw), TIER_MEDIUM)
    except ValueError:
        return TIER_MEDIUM


def silence_everything(link):
    for n in range(128):
        link.send(mido.Message("note_off", channel=0, note=n, velocity=0))
    link.send(mido.Message("aftertouch", channel=0, value=0))
    link.send(mido.Message("control_change", channel=0, control=120, value=0))
    link.send(mido.Message("control_change", channel=0, control=123, value=0))


def capture(link, db, bank, program):
    link.recall(bank, program)
    settled = link.wait_until_finished(settle=0.45, quiet=0.35, timeout=6.0)
    if not settled:
        return "late", "recall never settled"
    link.reset()
    boost_output(link)
    time.sleep(0.3)

    snapshot = db.snapshot_for(bank, program) or {}
    matrix = {int(k): v for k, v in (snapshot.get("matrix") or {}).items()}
    release_s, _ = tier_for(matrix)

    duration = 0.3 + HOLD_S + release_s + MARGIN_S
    frames = int(SR * duration)
    rec = sd.rec(frames, samplerate=SR, channels=INPUT_CHANNELS[1],
                dtype="float32", device="Scarlett")
    time.sleep(0.3)

    link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=VELOCITY))
    time.sleep(0.1)
    link.send(mido.Message("aftertouch", channel=0, value=PRESSURE))
    time.sleep(HOLD_S - 0.1)
    link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
    time.sleep(release_s + MARGIN_S)
    sd.wait()
    silence_everything(link)
    rec = rec[:, INPUT_CHANNELS[0] - 1:INPUT_CHANNELS[1]]

    peak = float(np.abs(rec).max())
    if dbfs(peak) < -65.0:
        return "silent", f"peak {dbfs(peak):+.1f} dBFS — still no real signal"

    clipped = int(np.sum(np.abs(rec) >= 0.999))
    pcm16 = (np.clip(rec, -1.0, 1.0) * 32767.0).astype(np.int16)
    path = f"{OUT_DIR}/{bank:02d}-{program:03d}.flac"
    tmp_wav = f"{OUT_DIR}/.{bank:02d}-{program:03d}.tmp.wav"
    tmp_flac = f"{OUT_DIR}/.{bank:02d}-{program:03d}.tmp.flac"
    with wave.open(tmp_wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm16.tobytes())
    subprocess.run(["flac", "--best", "-f", "-s", tmp_wav, "-o", tmp_flac],
                   check=True, capture_output=True)
    os.remove(tmp_wav)
    os.replace(tmp_flac, path)
    return "stored", f"peak {dbfs(peak):+.1f} dBFS, {clipped} clipped -> {path}"


def main():
    db = PresetDatabase.load()
    link = Link()
    print(f"port: {link.port_name}")

    def handle_signal(_signum, _frame):
        silence_everything(link)
        sys.exit(0)

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    try:
        for bank, program, name in SLOTS:
            verdict, detail = capture(link, db, bank, program)
            print(f"  {bank}:{program:<3} {name!r:20} {verdict:<7} {detail}", flush=True)
    finally:
        silence_everything(link)
        link.close()


if __name__ == "__main__":
    main()
