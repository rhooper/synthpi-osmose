#!/usr/bin/env python3
"""Shared input-channel selection for every capture script that records
from the Focusrite Scarlett 8i6 (not a 2i4 — confirmed 2026-08-13,
`sd.query_devices()` reports "Scarlett 8i6 USB", 10 in / 6 out).

THE OSMOSE'S OUTPUT IS WIRED TO INPUT CHANNELS 3/4 ON THIS INTERFACE, not
1/2 — measured 2026-08-13: a plain `channels=2` open (what every capture
script used before this fix) reads -81dBFS on a note that reads
-36/-35dBFS on channels 3/4 of a full 10-channel open. The physical cable
moved to 3/4 at some point during this session's hardware work; a bare
2-channel open silently reads whatever's plugged into 1/2 instead,
whether that's the Osmose or nothing.

Every capture script takes `--input-channels` rather than hardcoding a
pair, since the physical wiring can change again and the failure mode
(silent near-noise-floor capture, not an error) is easy to miss.

DO NOT USE POSTGAIN. Tried and reverted 2026-08-13: `postgain` (CC 18,
params/osmose.yaml's "Output stage") is NOT a pure volume control — the
same osmose/params/osmose.yaml comment says the stage is "Pregain -> compressor OR
drive -> postgain", meaning it's part of the preset's own output
character, not a level trim external to it. Pushed to 127 it measured
zero DIGITALLY clipped samples (peak levels alone looked fine) but by
EAR it was audibly distorted — a post-digitization clip count cannot
see analog-stage distortion happening before the signal even reaches
the Focusrite's ADC. Backing off to 75% didn't fix the actual problem:
the instruction was "leave postgain alone" — every preset should be
captured exactly as authored, with recording level controlled entirely
on the AUDIO INTERFACE side (its own input gain), never by touching the
instrument's own parameters. `boost_output()` is now a documented no-op,
kept so every script that already calls it keeps working without a
second edit pass — it sends nothing.
"""
import numpy as np
import sounddevice as sd

DEFAULT_INPUT_CHANNELS = "3,4"


def add_input_channels_arg(parser):
    parser.add_argument(
        "--input-channels", default=DEFAULT_INPUT_CHANNELS,
        help=f"comma-separated 1-indexed Scarlett input channels carrying "
             f"the Osmose (default: {DEFAULT_INPUT_CHANNELS})")


def parse_input_channels(spec):
    lo, hi = (int(x) for x in spec.split(","))
    if lo < 1 or hi < lo:
        raise ValueError(f"bad --input-channels {spec!r} — expected LOW,HIGH, LOW>=1")
    return lo, hi


def rec_open(duration_s, sr, input_channels):
    """Open enough channels to reach the higher of input_channels — the
    caller slices with select() after sd.wait()."""
    _, hi = input_channels
    return sd.rec(int(sr * duration_s), samplerate=sr, channels=hi,
                 dtype="float32", device="Scarlett")


def select(rec, input_channels):
    """The two channels actually carrying the Osmose, as a (frames, 2) array."""
    lo, hi = input_channels
    return rec[:, lo - 1:hi]


def boost_output(link):
    """No-op — see module docstring. DO NOT resurrect this to send CC18
    (postgain) or any other output-stage override; the instruction was
    explicit: leave every preset's own parameters exactly as saved."""
    del link  # unused, deliberately — kept for signature compatibility


def dbfs(x):
    return 20 * np.log10(x) if x > 1e-9 else float("-inf")
