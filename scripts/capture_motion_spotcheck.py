#!/usr/bin/env python3
"""Spot check: does the motion-based stimulus (continuous Y/bend + held
pressure, the technique that recovered 33:25 and 34:62 tonight) produce
meaningfully different results than the original static press across
ORDINARY presets that already captured fine — or was static press only
ever a problem for the handful of outliers? 10 random presets, re-captured
with motion, compared against each one's own untouched original (in
~/osmose-data/audio/originals/, the true pre-normalization static-press
capture — comparing against the current corpus files would be unfair,
since those are already RMS-normalized to a common target).

Same safety fix as tonight's other motion scripts: Link registers no
rtmidi callback, so inbound MIDI is drained explicitly throughout.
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

# The Osmose is wired to Scarlett input channels 3/4, not the interface's
# default 1/2 — found 2026-08-13, see audio_input.py.
INPUT_CHANNELS = parse_input_channels(DEFAULT_INPUT_CHANNELS)

SR = 96000
NOTE = 60
VELOCITY = 100
PRESSURE = 90
MOTION_S = 6.0
MOTION_HZ = 2.0
STEP_S = 0.02
MARGIN_S = 1.5
ORIG_DIR = os.path.expanduser("~/osmose-data/audio/originals")

SLOTS = [
    (33, 30), (33, 6), (31, 77), (31, 56), (31, 108),
    (31, 127), (31, 8), (30, 88), (32, 2), (33, 9),
]


def dbfs(x):
    return 20 * np.log10(x) if x > 1e-9 else float("-inf")


def silence_everything(link):
    for n in range(128):
        link.send(mido.Message("note_off", channel=0, note=n, velocity=0))
    link.send(mido.Message("aftertouch", channel=0, value=0))
    link.send(mido.Message("control_change", channel=0, control=74, value=0))
    link.send(mido.Message("pitchwheel", channel=0, pitch=0))
    link.send(mido.Message("control_change", channel=0, control=120, value=0))
    link.send(mido.Message("control_change", channel=0, control=123, value=0))


def original_peak_db(bank, program):
    path = os.path.join(ORIG_DIR, f"{bank:02d}-{program:03d}.flac")
    if not os.path.exists(path):
        return None
    tmp_wav = "/tmp/_spotcheck_orig.wav"
    subprocess.run(["flac", "-d", "-f", "-s", path, "-o", tmp_wav],
                   check=True, capture_output=True)
    with wave.open(tmp_wav, "rb") as w:
        frames = w.readframes(w.getnframes())
        data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    os.remove(tmp_wav)
    return dbfs(float(np.abs(data).max())) if data.size else None


def capture_motion(link, bank, program):
    link.recall(bank, program)
    settled = link.wait_until_finished(settle=0.45, quiet=0.35, timeout=6.0)
    if not settled:
        return None
    link.reset()
    boost_output(link)
    time.sleep(0.3)

    duration = 0.3 + MOTION_S + MARGIN_S
    rec = sd.rec(int(SR * duration), samplerate=SR, channels=INPUT_CHANNELS[1],
                dtype="float32", device="Scarlett")
    time.sleep(0.3)

    link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=VELOCITY))
    time.sleep(0.05)
    link.send(mido.Message("aftertouch", channel=0, value=PRESSURE))

    t0 = time.monotonic()
    while time.monotonic() - t0 < MOTION_S:
        t = time.monotonic() - t0
        phase = (t * MOTION_HZ) % 1.0
        tri = phase * 2 if phase < 0.5 else 2 - phase * 2
        y_value = round(tri * 127)
        bend = round((tri - 0.5) * 2 * 4000)
        link.send(mido.Message("control_change", channel=0, control=74, value=y_value))
        link.send(mido.Message("pitchwheel", channel=0, pitch=bend))
        while link.inp.get_message() is not None:
            pass
        time.sleep(STEP_S)

    link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
    time.sleep(MARGIN_S)
    sd.wait()
    silence_everything(link)
    rec = rec[:, INPUT_CHANNELS[0] - 1:INPUT_CHANNELS[1]]

    return dbfs(float(np.abs(rec).max()))


def main():
    link = Link()
    print(f"port: {link.port_name}")

    def handle_signal(_signum, _frame):
        silence_everything(link)
        sys.exit(0)

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    try:
        print(f"{'bank:prog':>10}  {'static (orig)':>14}  {'motion':>10}  {'delta':>7}")
        for bank, program in SLOTS:
            orig_db = original_peak_db(bank, program)
            motion_db = capture_motion(link, bank, program)
            orig_str = f"{orig_db:+.1f} dBFS" if orig_db is not None else "n/a"
            motion_str = f"{motion_db:+.1f} dBFS" if motion_db is not None else "n/a"
            delta_str = (f"{motion_db - orig_db:+.1f}"
                        if orig_db is not None and motion_db is not None else "n/a")
            print(f"{bank:02d}:{program:<6} {orig_str:>14}  {motion_str:>10}  {delta_str:>7}",
                 flush=True)
    finally:
        silence_everything(link)
        link.close()


if __name__ == "__main__":
    main()
