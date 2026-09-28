#!/usr/bin/env python3
"""One preset, captured once per articulation/playing type explored
tonight, filenames encoding which type — a direct A/B set for comparing
how differently the same preset responds to each. Each capture uses a
generous pre-roll (0.5s, up from the 0.3s used elsewhere tonight) and
verifies the pre-roll is genuinely silent before proceeding, in response
to a concern that some captures may be starting playback before the
recording is truly rolling.

Motion-based types (scratch, varied_pressure) drain inbound MIDI
throughout — Link registers no rtmidi callback, and the engine echoes a
full MPE gesture back per note; undrained input is what caused an
earlier flood incident tonight.

Usage:
    source .venv/bin/activate
    python3 scripts/capture_playing_types.py --bank 33 --program 30
"""
import argparse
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
    add_input_channels_arg,
    boost_output,
    parse_input_channels,
    rec_open,
    select,
)
from capture_raw import Link

SR = 96000
NOTE = 60
VELOCITY = 100
PRE_ROLL_S = 0.5  # still used as a MINIMUM pad once wait_until_quiet confirms silence
MARGIN_S = 1.5
OUT_DIR = os.path.expanduser("~/osmose-data/audio/playing-types")

BEAT_S = 1.0  # 60 BPM, matching capture_pattern1_test.py's own convention
GATE = 0.75
PRESSURE_HIGH = 100  # "regular high pressure" — fixed, not ramped/varied

QUIET_THRESHOLD_DB = -60.0
QUIET_FOR_S = 0.3
QUIET_POLL_S = 0.15
QUIET_TIMEOUT_S = 3.0


def dbfs(x):
    return 20 * np.log10(x) if x > 1e-9 else float("-inf")


def wait_until_quiet(input_channels):
    """A fixed sleep after recall is NOT a reliable pre-roll — measured
    tonight: the first capture after a real preset change showed -39.1dBFS
    in what should have been silence, while every later same-preset
    re-trigger showed a clean -75/-76dBFS. MIDI-level settling
    (wait_until_finished) does not guarantee the ACOUSTIC decay is over.
    Actively poll short probes until QUIET_FOR_S of sustained silence is
    seen, with a wall-clock QUIET_TIMEOUT_S backstop — the same principle
    capture_audio_sweep.py's own AudioTap.wait_until_quiet() already
    established earlier tonight, reapplied here since this script's
    fixed-sleep pre-roll was a regression from it."""
    t0 = time.monotonic()
    consecutive_quiet = 0.0
    while time.monotonic() - t0 < QUIET_TIMEOUT_S:
        probe = select(rec_open(QUIET_POLL_S, SR, input_channels), input_channels)
        sd.wait()
        peak_db = dbfs(float(np.abs(probe).max()))
        if peak_db < QUIET_THRESHOLD_DB:
            consecutive_quiet += QUIET_POLL_S
            if consecutive_quiet >= QUIET_FOR_S:
                return True
        else:
            consecutive_quiet = 0.0
    return False


def silence_everything(link):
    for n in range(128):
        link.send(mido.Message("note_off", channel=0, note=n, velocity=0))
    link.send(mido.Message("aftertouch", channel=0, value=0))
    link.send(mido.Message("control_change", channel=0, control=74, value=0))
    link.send(mido.Message("pitchwheel", channel=0, pitch=0))
    link.send(mido.Message("control_change", channel=0, control=120, value=0))
    link.send(mido.Message("control_change", channel=0, control=123, value=0))


def drain(link):
    while link.inp.get_message() is not None:
        pass


# ── Playing types ───────────────────────────────────────────────────────

def t_rapid_taps_slow_release(link):
    """5 rapid full-force taps (16th-note hold, 16th-note gap between each),
    then a 6th press held and released slowly (0.3s hold, then a 1.5s
    aftertouch ramp-down before note-off) — played live and confirmed
    good before being formalized here."""
    sixteenth_s = BEAT_S / 4
    taps = 5
    release_s = 1.5
    ramp_steps = 40

    for i in range(taps):
        link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=127))
        link.send(mido.Message("aftertouch", channel=0, value=127))
        time.sleep(sixteenth_s)
        link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
        if i < taps - 1:
            time.sleep(sixteenth_s)

    link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=127))
    link.send(mido.Message("aftertouch", channel=0, value=127))
    time.sleep(0.3)
    for i in range(ramp_steps, -1, -1):
        link.send(mido.Message("aftertouch", channel=0, value=round(127 * i / ramp_steps)))
        time.sleep(release_s / ramp_steps)
    link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
    return (taps - 1) * (2 * sixteenth_s) + sixteenth_s + 0.3 + release_s


def t_static_press(link):
    link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=127))
    time.sleep(0.1)
    link.send(mido.Message("aftertouch", channel=0, value=127))
    time.sleep(2.4)
    link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
    return 1.5


def t_tap(link):
    link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=VELOCITY))
    time.sleep(0.08)
    link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
    return 1.5


def t_press_release(link):
    link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=VELOCITY))
    link.send(mido.Message("aftertouch", channel=0, value=80))
    time.sleep(0.4)
    link.send(mido.Message("aftertouch", channel=0, value=0))
    link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
    return 2.0


def t_hold_fast_release(link):
    link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=VELOCITY))
    link.send(mido.Message("aftertouch", channel=0, value=100))
    time.sleep(2.0)
    link.send(mido.Message("aftertouch", channel=0, value=0))
    link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=127))
    return 3.0

def t_hold_slow_release(link):
    link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=VELOCITY))
    link.send(mido.Message("aftertouch", channel=0, value=100))
    time.sleep(2.0)
    for i in range(75, -1, -1):
        link.send(mido.Message("aftertouch", channel=0, value=round(100 * i / 75)))
        time.sleep(0.02)
    link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
    return 4.0


def t_scratch_motion(link):
    link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=VELOCITY))
    time.sleep(0.05)
    link.send(mido.Message("aftertouch", channel=0, value=90))
    t0 = time.monotonic()
    while time.monotonic() - t0 < 6.0:
        t = time.monotonic() - t0
        phase = (t * 2.0) % 1.0
        tri = phase * 2 if phase < 0.5 else 2 - phase * 2
        link.send(mido.Message("control_change", channel=0, control=74,
                               value=round(tri * 127)))
        link.send(mido.Message("pitchwheel", channel=0, pitch=round((tri - 0.5) * 8000)))
        drain(link)
        time.sleep(0.02)
    link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
    return 8.0


def t_varied_pressure(link):
    link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=VELOCITY))
    t0 = time.monotonic()
    while time.monotonic() - t0 < 6.0:
        t = time.monotonic() - t0
        phase = (t * 1.5) % 1.0
        tri = phase * 2 if phase < 0.5 else 2 - phase * 2
        link.send(mido.Message("aftertouch", channel=0, value=round(30 + tri * 90)))
        drain(link)
        time.sleep(0.02)
    link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
    return 8.0


def t_double_tap_16th(link):
    """Two 16th notes (0.25s each at 60 BPM), 75% gate, fixed high pressure."""
    note_val = BEAT_S / 4
    on_dur, off_dur = note_val * GATE, note_val * (1 - GATE)
    for _ in range(2):
        link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=VELOCITY))
        link.send(mido.Message("aftertouch", channel=0, value=PRESSURE_HIGH))
        time.sleep(on_dur)
        link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
        time.sleep(off_dur)
    return 2 * note_val


def t_single_press_half(link):
    """One half note (2.0s at 60 BPM), 75% gate, fixed high pressure."""
    note_val = BEAT_S * 2
    on_dur, off_dur = note_val * GATE, note_val * (1 - GATE)
    link.send(mido.Message("note_on", channel=0, note=NOTE, velocity=VELOCITY))
    link.send(mido.Message("aftertouch", channel=0, value=PRESSURE_HIGH))
    time.sleep(on_dur)
    link.send(mido.Message("note_off", channel=0, note=NOTE, velocity=0))
    time.sleep(off_dur)
    return note_val


# Basic playing first, then the more exotic motion/timing patterns —
# ordering requested directly ("that needs to come first") after hearing
# double_tap_16th and single_press_half live, ahead of the rest.
TYPES = {
    "rapid_taps_slow_release": t_rapid_taps_slow_release,
    "double_tap_16th": t_double_tap_16th,
    "single_press_half": t_single_press_half,
    "static_press": t_static_press,
    "tap": t_tap,
    "press_release": t_press_release,
    "hold_fast_release": t_hold_fast_release,
    "hold_slow_release": t_hold_slow_release,
    "scratch_motion": t_scratch_motion,
    "varied_pressure": t_varied_pressure,
}


def capture_one(link, bank, program, type_name, gesture_fn, total_s, input_channels):
    link.recall(bank, program)
    settled = link.wait_until_finished(settle=0.45, quiet=0.35, timeout=6.0)
    if not settled:
        print(f"  {type_name:20} recall never settled")
        return
    link.reset()

    if not wait_until_quiet(input_channels):
        print(f"  {type_name:20} never reached {QUIET_FOR_S}s of quiet within "
             f"{QUIET_TIMEOUT_S}s — capturing anyway, flagged")
    boost_output(link)
    time.sleep(0.05)

    duration = PRE_ROLL_S + total_s + MARGIN_S
    rec_full = rec_open(duration, SR, input_channels)
    time.sleep(PRE_ROLL_S)

    gesture_fn(link)
    time.sleep(MARGIN_S)
    sd.wait()
    silence_everything(link)
    drain(link)

    rec = select(rec_full, input_channels)
    preroll_samples = rec[:int(SR * PRE_ROLL_S)]
    preroll_peak_db = dbfs(float(np.abs(preroll_samples).max()))
    overall_peak_db = dbfs(float(np.abs(rec).max()))

    clipped = int(np.sum(np.abs(rec) >= 0.999))
    pcm16 = (np.clip(rec, -1.0, 1.0) * 32767.0).astype(np.int16)
    os.makedirs(OUT_DIR, exist_ok=True)
    path = f"{OUT_DIR}/{bank:02d}-{program:03d}-{type_name}.flac"
    tmp_wav = f"{OUT_DIR}/.{bank:02d}-{program:03d}-{type_name}.tmp.wav"
    tmp_flac = f"{OUT_DIR}/.{bank:02d}-{program:03d}-{type_name}.tmp.flac"
    with wave.open(tmp_wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm16.tobytes())
    subprocess.run(["flac", "--best", "-f", "-s", tmp_wav, "-o", tmp_flac],
                   check=True, capture_output=True)
    os.remove(tmp_wav)
    os.replace(tmp_flac, path)
    print(f"  {type_name:20} pre-roll {preroll_peak_db:+6.1f} dBFS  "
         f"peak {overall_peak_db:+6.1f} dBFS  ({clipped} clipped) -> {path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bank", type=int, required=True)
    ap.add_argument("--program", type=int, required=True)
    ap.add_argument("--only", default=None,
                    help="comma-separated type names to run (default: all)")
    add_input_channels_arg(ap)
    args = ap.parse_args()
    input_channels = parse_input_channels(args.input_channels)

    types = TYPES
    if args.only:
        wanted = set(args.only.split(","))
        types = {n: f for n, f in TYPES.items() if n in wanted}
        missing = wanted - set(TYPES)
        if missing:
            print(f"unknown type name(s): {missing} — choices: {list(TYPES)}", file=sys.stderr)
            return 1

    link = Link()
    print(f"port: {link.port_name}")

    def handle_signal(_signum, _frame):
        silence_everything(link)
        sys.exit(0)

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    try:
        for type_name, gesture_fn in types.items():
            total_s = {"static_press": 2.5, "tap": 0.1, "press_release": 0.4,
                      "hold_fast_release": 2.0, "hold_slow_release": 3.5,
                      "scratch_motion": 6.0, "varied_pressure": 6.0,
                      "double_tap_16th": 2 * (BEAT_S / 4), "single_press_half": BEAT_S * 2,
                      "rapid_taps_slow_release": 4 * (2 * BEAT_S / 4) + BEAT_S / 4 + 0.3 + 1.5,
                      }[type_name]
            capture_one(link, args.bank, args.program, type_name, gesture_fn,
                       total_s, input_channels)
    finally:
        silence_everything(link)
        link.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
