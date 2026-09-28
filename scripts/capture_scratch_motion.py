#!/usr/bin/env python3
"""33:25 'scratching fdn' stayed silent under every STATIC stimulus tried
tonight (fixed velocity, fixed held pressure, a one-way ramp) — always a
single value settling and holding. `osmose/wire/ports.py`'s own documented
finding is that a plain channel-1 note-on on the Haken port already sounds
and gets echoed as a full MPE gesture — the channel/protocol was never
the problem. What's never been tried is continuous MOVEMENT: the preset's
own name suggests a scratch/rub gesture, which is inherently about a
value oscillating back and forth, not settling anywhere. This sends a
plain channel-1 note-on, then oscillates CC74 (Y/slide) in a triangle
wave for several seconds while holding a moderate channel pressure,
mimicking a real scratching motion rather than a static touch.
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
SCRATCH_S = 6.0
SCRATCH_HZ = 2.0  # back-and-forth cycles per second — a plausible scratch rate
STEP_S = 0.02
MARGIN_S = 1.5
OUT_DIR = os.path.expanduser("~/osmose-data/audio")
BANK, PROGRAM = 33, 25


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


def main():
    link = Link()
    print(f"port: {link.port_name}")

    def handle_signal(_signum, _frame):
        silence_everything(link)
        sys.exit(0)

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    try:
        link.recall(BANK, PROGRAM)
        settled = link.wait_until_finished(settle=0.45, quiet=0.35, timeout=6.0)
        if not settled:
            print("recall never settled — aborting")
            return
        link.reset()
        boost_output(link)
        time.sleep(0.3)

        duration = 0.3 + SCRATCH_S + MARGIN_S
        rec = sd.rec(int(SR * duration), samplerate=SR, channels=INPUT_CHANNELS[1],
                    dtype="float32", device="Scarlett")
        time.sleep(0.3)

        link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=VELOCITY))
        time.sleep(0.05)
        link.send(mido.Message("aftertouch", channel=0, value=PRESSURE))

        t0 = time.monotonic()
        drained = 0
        while time.monotonic() - t0 < SCRATCH_S:
            t = time.monotonic() - t0
            # triangle wave 0..127..0, not a smooth sine — a scratch is a
            # back-and-forth with direction changes, not a gentle drift
            phase = (t * SCRATCH_HZ) % 1.0
            tri = phase * 2 if phase < 0.5 else 2 - phase * 2
            y_value = round(tri * 127)
            bend = round((tri - 0.5) * 2 * 4000)  # a little bend riding along too
            link.send(mido.Message("control_change", channel=0, control=74, value=y_value))
            link.send(mido.Message("pitchwheel", channel=0, pitch=bend))
            # Link registers no rtmidi callback — nothing else drains inbound
            # MIDI while this loop runs, and the engine is documented to echo
            # a full MPE gesture back per note. Undrained input is exactly
            # what caused tonight's earlier MIDI-flood incident; poll it
            # empty every iteration rather than trust nothing arrives.
            while link.inp.get_message() is not None:
                drained += 1
            time.sleep(STEP_S)
        print(f"drained {drained} inbound messages during the scratch loop")

        link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
        time.sleep(MARGIN_S)
        sd.wait()
        silence_everything(link)
        rec = rec[:, INPUT_CHANNELS[0] - 1:INPUT_CHANNELS[1]]

        peak = float(np.abs(rec).max())
        peak_db = dbfs(peak)
        print(f"peak {peak_db:+.1f} dBFS")

        if peak_db < -65.0:
            print("still silent under oscillating Y/bend motion")
            return

        peak_frame = int(np.argmax(np.abs(rec).max(axis=1)))
        print(f"peak at {peak_frame / SR:.2f}s into the {duration:.2f}s capture")

        clipped = int(np.sum(np.abs(rec) >= 0.999))
        pcm16 = (np.clip(rec, -1.0, 1.0) * 32767.0).astype(np.int16)
        path = f"{OUT_DIR}/{BANK:02d}-{PROGRAM:03d}.flac"
        tmp_wav = f"{OUT_DIR}/.{BANK:02d}-{PROGRAM:03d}.tmp.wav"
        tmp_flac = f"{OUT_DIR}/.{BANK:02d}-{PROGRAM:03d}.tmp.flac"
        with wave.open(tmp_wav, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm16.tobytes())
        subprocess.run(["flac", "--best", "-f", "-s", tmp_wav, "-o", tmp_flac],
                       check=True, capture_output=True)
        os.remove(tmp_wav)
        os.replace(tmp_flac, path)
        print(f"stored ({clipped} clipped) -> {path}")
    finally:
        silence_everything(link)
        link.close()


if __name__ == "__main__":
    main()
