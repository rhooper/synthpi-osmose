#!/usr/bin/env python3
"""3 short excerpts sliced from one real MPE recording (off a Haken
ContinuuMini — same EaganMatrix family as the Osmose), replayed through
the Osmose and captured. Genuine standalone short MPE demo files don't
really exist as distributed content (checked extensively); this is the
one verified real MPE recording found, sliced into 3 distinct clean
windows (each starts/ends exactly at a note boundary, no truncated
notes) rather than 3 independently-sourced files.

Source: Cmini.mid, Poly Expression community forum (keymanpal, 2023).
125.5s original; excerpts below.

UNLIKE every other capture script tonight, this one sends on the
ORIGINAL MPE member channels the file specifies (3-12), NOT remapped to
channel 1 — that's the actual question this test answers: does the
engine accept genuine multi-channel MPE input the way it accepts a
plain channel-1 note-on (this project's own established finding), or
does real polyphonic-MPE need something else? Reported either way.

Uses the corrected input channels (3,4 on the Focusrite — audio_input.py).
postgain is NEVER touched — see audio_input.py's boost_output() docstring,
tried and reverted after it audibly distorted the recordings.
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
MARGIN_S = 1.5
OUT_DIR = os.path.expanduser("~/osmose-data/audio/patterns")
PRESET_LABEL = "kinetic-analog"
SOURCE_MID = "/tmp/Cmini.mid"

QUIET_THRESHOLD_DB = -60.0
QUIET_FOR_S = 0.3
QUIET_POLL_S = 0.15
QUIET_TIMEOUT_S = 3.0

INPUT_CHANNELS = parse_input_channels(DEFAULT_INPUT_CHANNELS)

# (label, window_start_s, window_end_s) — each a clean note-boundary-aligned
# slice of the source file, picked by hand from a full note-onset/offset scan
EXCERPTS = [
    ("mpe1-two-notes", 77.0, 84.5),        # ch3 note60, ch4 note64 — two adjacent notes
    ("mpe2-four-notes", 108.0, 114.8),     # ch7-10, four notes in quick succession
    ("mpe3-long-note", 114.3, 123.4),      # ch11 note62 — one long expressive note
]


def silence_everything(link):
    for ch in range(16):
        for n in range(128):
            link.send(mido.Message("note_off", channel=ch, note=n, velocity=0))
        link.send(mido.Message("aftertouch", channel=ch, value=0))
        link.send(mido.Message("pitchwheel", channel=ch, pitch=0))
    link.send(mido.Message("control_change", channel=0, control=74, value=0))
    link.send(mido.Message("control_change", channel=0, control=120, value=0))
    link.send(mido.Message("control_change", channel=0, control=123, value=0))


def drain(link):
    while link.inp.get_message() is not None:
        pass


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


def slice_excerpt(path, start_s, end_s):
    """Every message in [start_s, end_s), with time relative to start_s."""
    mid = mido.MidiFile(path)
    t = 0.0
    tempo = 500000
    out = []
    for msg in mid.tracks[0]:
        t += mido.tick2second(msg.time, mid.ticks_per_beat, tempo)
        if msg.type == "set_tempo":
            tempo = msg.tempo
        if msg.is_meta:
            continue
        if start_s <= t < end_s:
            out.append((t - start_s, msg))
    out.sort(key=lambda pair: pair[0])
    return out


def play_excerpt(link, messages, total_s):
    t0 = time.monotonic()
    for rel_t, msg in messages:
        target = t0 + rel_t
        while True:
            now = time.monotonic()
            if now >= target:
                break
            time.sleep(min(0.01, target - now))
            drain(link)
        link.send(msg)
        drain(link)
    # in case the excerpt ends with a still-open note (shouldn't, given
    # the windows were picked at note boundaries, but this is real data
    # from an unverified-by-hand source — safety net either way)
    while time.monotonic() - t0 < total_s:
        drain(link)
        time.sleep(0.01)


def run_excerpt(link, label, messages, total_s):
    if not wait_until_quiet():
        print(f"  {label}: never reached quiet — capturing anyway, flagged")
    boost_output(link)
    time.sleep(0.05)

    est_duration = total_s + MARGIN_S + 1.0
    rec_full = rec_open(est_duration, SR, INPUT_CHANNELS)
    time.sleep(0.3)

    play_excerpt(link, messages, total_s)
    time.sleep(MARGIN_S)
    sd.wait()
    silence_everything(link)
    drain(link)

    rec = select(rec_full, INPUT_CHANNELS)
    peak_db = dbfs(float(np.abs(rec).max()))
    clipped = int(np.sum(np.abs(rec) >= 0.999))
    verdict = "AUDIBLE" if peak_db > -60.0 else "silent"
    print(f"  {label}: {total_s:.2f}s excerpt, {len(messages)} events, "
         f"peak {peak_db:+.1f} dBFS ({verdict}), {clipped} clipped")

    pcm16 = (np.clip(rec, -1.0, 1.0) * 32767.0).astype(np.int16)
    os.makedirs(OUT_DIR, exist_ok=True)
    path = f"{OUT_DIR}/{PRESET_LABEL}-{label}.flac"
    tmp_wav = f"{OUT_DIR}/.{label}.tmp.wav"
    tmp_flac = f"{OUT_DIR}/.{label}.tmp.flac"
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
    if not os.path.exists(SOURCE_MID):
        print(f"missing {SOURCE_MID} — scp it there first", file=sys.stderr)
        return 1

    link = Link()
    print(f"port: {link.port_name}  (NO RECALL — testing whatever is currently loaded, "
         f"sending on ORIGINAL MPE member channels 3-12)")

    def handle_signal(_signum, _frame):
        silence_everything(link)
        sys.exit(0)

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    try:
        for label, start_s, end_s in EXCERPTS:
            messages = slice_excerpt(SOURCE_MID, start_s, end_s)
            channels_used = sorted({msg.channel + 1 for _, msg in messages
                                    if hasattr(msg, "channel")})
            print(f"\n{label}: {len(messages)} events, channels {channels_used}, "
                 f"{end_s - start_s:.2f}s window")
            run_excerpt(link, label, messages, end_s - start_s)
    finally:
        silence_everything(link)
        link.close()
    print("\nsuite complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
