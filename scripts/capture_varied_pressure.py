#!/usr/bin/env python3
"""33:25 'scratching fdn' came back to life under CONTINUOUS Y/bend motion
after every STATIC stimulus failed — the missing ingredient wasn't
magnitude, it was movement. This applies the same idea to channel
pressure itself for the 3 presets still silent: 31:15 empty, 33:88
testbench, 34:62 saxman. Oscillates channel pressure in a triangle wave
(not a smooth sine — real finger pressure isn't perfectly sinusoidal)
between a low and high value for several seconds, rather than a fixed
hold, on the theory that some presets gate on pressure CHANGE rather
than pressure LEVEL.

Same safety fix as capture_scratch_motion.py: Link registers no rtmidi
callback, so inbound MIDI is drained explicitly every loop iteration —
the engine echoes a full MPE gesture back per note, and undrained input
is what caused tonight's earlier flood incident.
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
PRESSURE_LO = 30
PRESSURE_HI = 120
VARY_S = 6.0
VARY_HZ = 1.5
STEP_S = 0.02
MARGIN_S = 1.5
OUT_DIR = os.path.expanduser("~/osmose-data/audio")

SLOTS = [
    (31, 15, "empty"),
    (33, 88, "testbench"),
    (34, 62, "saxman"),
]


def dbfs(x):
    return 20 * np.log10(x) if x > 1e-9 else float("-inf")


def silence_everything(link):
    for n in range(128):
        link.send(mido.Message("note_off", channel=0, note=n, velocity=0))
    link.send(mido.Message("aftertouch", channel=0, value=0))
    link.send(mido.Message("control_change", channel=0, control=120, value=0))
    link.send(mido.Message("control_change", channel=0, control=123, value=0))


def capture(link, bank, program):
    link.recall(bank, program)
    settled = link.wait_until_finished(settle=0.45, quiet=0.35, timeout=6.0)
    if not settled:
        return "late", None, 0
    link.reset()
    boost_output(link)
    time.sleep(0.3)

    duration = 0.3 + VARY_S + MARGIN_S
    rec = sd.rec(int(SR * duration), samplerate=SR, channels=INPUT_CHANNELS[1],
                dtype="float32", device="Scarlett")
    time.sleep(0.3)

    link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=VELOCITY))

    t0 = time.monotonic()
    drained = 0
    while time.monotonic() - t0 < VARY_S:
        t = time.monotonic() - t0
        phase = (t * VARY_HZ) % 1.0
        tri = phase * 2 if phase < 0.5 else 2 - phase * 2
        value = round(PRESSURE_LO + tri * (PRESSURE_HI - PRESSURE_LO))
        link.send(mido.Message("aftertouch", channel=0, value=value))
        while link.inp.get_message() is not None:
            drained += 1
        time.sleep(STEP_S)

    link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
    time.sleep(MARGIN_S)
    sd.wait()
    silence_everything(link)
    rec = rec[:, INPUT_CHANNELS[0] - 1:INPUT_CHANNELS[1]]

    peak = float(np.abs(rec).max())
    if dbfs(peak) < -65.0:
        return "silent", peak, drained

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
    return f"stored ({clipped} clipped)", peak, drained


def main():
    link = Link()
    print(f"port: {link.port_name}")

    def handle_signal(_signum, _frame):
        silence_everything(link)
        sys.exit(0)

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    try:
        for bank, program, name in SLOTS:
            verdict, peak, drained = capture(link, bank, program)
            peak_str = f"{dbfs(peak):+.1f} dBFS" if peak is not None else "n/a"
            print(f"  {bank}:{program:<3} {name!r:12} {verdict:<20} "
                 f"{peak_str:>10}  drained {drained}", flush=True)
    finally:
        silence_everything(link)
        link.close()


if __name__ == "__main__":
    main()
