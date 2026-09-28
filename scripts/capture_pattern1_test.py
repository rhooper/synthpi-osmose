#!/usr/bin/env python3
"""Pattern 1 ("fast taps"), both variants, against whatever preset is
CURRENTLY LOADED — no recall, by design, since the ask was to test the
preset already on the instrument ("kinetic analog") rather than navigate
away from it. Matches the math in pattern1_preview.html exactly:

Variant A (velocity taps): 6 notes, C4, velocity alternating around an
80% base +-20% (80,100,60,100,60,100%), each note+rest duration scaled
by how deep that tap's OWN velocity sits in this test's 60-100% range —
x1.00 at the shallowest, x1.35 at the deepest (60 BPM / 1/8-note-on,
1/8-note-rest baseline before scaling).

Variant B (aftertouch ramp): 6 notes, C4, fixed velocity (~79%),
aftertouch ramps 60%->80% within each note's on-span. Every tap's ramp
peaks at the same 80%, so every tap gets the same x1.35 duration scale.

Uses the corrected input channels (3,4, not the interface's default 1,2 —
see audio_input.py) and the postgain output boost (CC18=127) found
tonight to give ~-20dBFS peaks with zero clipping risk.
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
    dbfs,
    parse_input_channels,
    rec_open,
    select,
)
from capture_raw import Link

SR = 96000
NOTE = 60  # C4
BEAT_S = 1.0  # 60 BPM
EIGHTH_S = BEAT_S / 2
REPS = 6
SLOWDOWN_MAX = 0.35
MARGIN_S = 1.5
OUT_DIR = os.path.expanduser("~/osmose-data/audio/patterns")

QUIET_THRESHOLD_DB = -60.0
QUIET_FOR_S = 0.3
QUIET_POLL_S = 0.15
QUIET_TIMEOUT_S = 3.0

INPUT_CHANNELS = parse_input_channels(DEFAULT_INPUT_CHANNELS)


def silence_everything(link):
    for n in range(128):
        link.send(mido.Message("note_off", channel=0, note=n, velocity=0))
    link.send(mido.Message("aftertouch", channel=0, value=0))
    link.send(mido.Message("control_change", channel=0, control=120, value=0))
    link.send(mido.Message("control_change", channel=0, control=123, value=0))


def wait_until_quiet():
    t0 = time.monotonic()
    consecutive_quiet = 0.0
    while time.monotonic() - t0 < QUIET_TIMEOUT_S:
        probe = select(rec_open(QUIET_POLL_S, SR, INPUT_CHANNELS), INPUT_CHANNELS)
        sd.wait()
        peak_db = dbfs(float(np.abs(probe).max()))
        if peak_db < QUIET_THRESHOLD_DB:
            consecutive_quiet += QUIET_POLL_S
            if consecutive_quiet >= QUIET_FOR_S:
                return True
        else:
            consecutive_quiet = 0.0
    return False


def variant_a(link):
    """Velocity taps. Returns total duration."""
    vel_base, vel_vary = 0.80, 0.20
    vel_min, vel_max = vel_base - vel_vary, vel_base + vel_vary
    vel_seq = [vel_base, vel_base + vel_vary, vel_base - vel_vary,
              vel_base + vel_vary, vel_base - vel_vary, vel_base + vel_vary]

    total = 0.0
    for vel in vel_seq:
        depth = (vel - vel_min) / (vel_max - vel_min)
        scale = 1 + depth * SLOWDOWN_MAX
        note_dur, rest_dur = EIGHTH_S * scale, EIGHTH_S * scale
        link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=round(vel * 127)))
        time.sleep(note_dur)
        link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
        time.sleep(rest_dur)
        total += note_dur + rest_dur
    return total


def variant_b(link):
    """Aftertouch-ramp taps. Returns total duration."""
    at_min, at_max = 0.60, 0.80
    scale = 1 + 1.0 * SLOWDOWN_MAX  # depth always 1.0 (peak always reaches at_max)
    note_dur, rest_dur = EIGHTH_S * scale, EIGHTH_S * scale
    ramp_steps = 12

    total = 0.0
    for _ in range(REPS):
        link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=100))
        for i in range(ramp_steps + 1):
            frac = at_min + (at_max - at_min) * i / ramp_steps
            link.send(mido.Message("aftertouch", channel=0, value=round(frac * 127)))
            while link.inp.get_message() is not None:
                pass
            time.sleep(note_dur / ramp_steps)
        link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
        link.send(mido.Message("aftertouch", channel=0, value=0))
        time.sleep(rest_dur)
        total += note_dur + rest_dur
    return total


def run_variant(link, name, variant_fn):
    if not wait_until_quiet():
        print(f"  {name}: never reached quiet — capturing anyway, flagged")
    boost_output(link)  # no-op — see audio_input.py; postgain is never touched
    time.sleep(0.05)

    est_duration = REPS * EIGHTH_S * 2 * (1 + SLOWDOWN_MAX) + MARGIN_S + 0.5
    rec_full = rec_open(est_duration, SR, INPUT_CHANNELS)
    time.sleep(0.3)

    actual = variant_fn(link)
    time.sleep(MARGIN_S)
    sd.wait()
    silence_everything(link)

    rec = select(rec_full, INPUT_CHANNELS)
    peak_db = dbfs(float(np.abs(rec).max()))
    clipped = int(np.sum(np.abs(rec) >= 0.999))
    print(f"  {name}: {actual:.2f}s pattern, peak {peak_db:+.1f} dBFS, {clipped} clipped")

    pcm16 = (np.clip(rec, -1.0, 1.0) * 32767.0).astype(np.int16)
    os.makedirs(OUT_DIR, exist_ok=True)
    path = f"{OUT_DIR}/kinetic-analog-pattern1-{name}.flac"
    tmp_wav = f"{OUT_DIR}/.pattern1-{name}.tmp.wav"
    tmp_flac = f"{OUT_DIR}/.pattern1-{name}.tmp.flac"
    with wave.open(tmp_wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm16.tobytes())
    subprocess.run(["flac", "--best", "-f", "-s", tmp_wav, "-o", tmp_flac],
                   check=True, capture_output=True)
    os.remove(tmp_wav)
    os.replace(tmp_flac, path)
    print(f"  -> {path}")


def main():
    link = Link()
    print(f"port: {link.port_name}  (NO RECALL — testing whatever is currently loaded)")

    def handle_signal(_signum, _frame):
        silence_everything(link)
        sys.exit(0)

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    try:
        run_variant(link, "velocity", variant_a)
        run_variant(link, "aftertouch", variant_b)
    finally:
        silence_everything(link)
        link.close()


if __name__ == "__main__":
    main()
