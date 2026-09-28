#!/usr/bin/env python3
"""Animated oscilloscope-style waveform loops ("sparklines") for the audio-
capture corpus (~/osmose-data/audio/) — a picker-chip-sized preview thumbnail,
not a spectrogram (see the sibling script for that).

Each output is a short, LOOPING animated GIF: a bright trace on a near-black
background, in the shape of a classic scrolling-oscilloscope / SoundCloud-
style waveform. Presets range from ~1s to ~20s+ long, and this sits in a grid
of many small chips that would all be animating at once, so the timeline is
never literal real-time playback — every file, however long, is compressed
into the SAME fixed FRAME_COUNT, one sweep of the recording's own ACTIVE
span per loop — the active span excludes a flat, already-decayed tail
(find_active_end), so the sweep never spends frames crawling across
something a small chip cannot show moving. Fixed frame count keeps render
cost and file size identical across the whole corpus regardless of preset
length, the same reason the sibling spectrogram script maps duration to
pixel width instead of using a fixed time-per-pixel.

Two stages, both in this one script:

  --stage1   renders ONE representative file (first --sample given, else
             30-051.flac if present, else the first file found) to
             ~/osmose-data/sparklines/_stage1_demo.gif and exits — a demo
             to review before spending the time on all 605.
  --all      renders every file in ~/osmose-data/audio/ to
             ~/osmose-data/sparklines/<bank>-<program>.gif. THIS IS STAGE 2
             and is NOT invoked by --stage1 — a separate, explicit flag.

Usage:
    source .venv/bin/activate
    python3 scripts/gen_sparklines.py --stage1
    python3 scripts/gen_sparklines.py --all
"""
import argparse
import glob
import os
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw

AUDIO_DIR = os.path.expanduser("~/osmose-data/audio")
OUT_DIR = os.path.expanduser("~/osmose-data/sparklines")

# The preset picker's GridView delegate: `cellHeight` is a hard-coded 76px
# literal (PresetBrowser.qml ~line 283), the drawn tile is inset by
# rightMargin/bottomMargin: 6 (~lines 307-309), and `cellWidth` is a
# RESPONSIVE formula (~line 282, ~250px target per column, floor of 3
# columns) — so the true width varies with window size. 244x70 is the
# reference size for a typical resolved cellWidth (~250px minus the 6px
# inset), used only as this script's DEFAULT; width/height are parameters
# so a future integration can size a sparkline to whatever cellWidth
# resolves to at runtime, rather than baking in one number.
DEFAULT_WIDTH_PX = 244
DEFAULT_HEIGHT_PX = 70

# 30 frames at 33ms is a ~1s loop (~30fps) — raised from an earlier 20
# frames/60ms (~16.7fps) for visibly smoother motion, with FRAME_DURATION_MS
# cut roughly in step so the LOOP stays close to a second rather than the
# sweep itself pacing faster (the ask was smoothness, not speed). Still
# cheap in absolute terms (30 x 605 = 18,150 small frame renders), and
# PIL's automatic dedup of bit-identical adjacent frames (see save_gif)
# means the extra frames cost nothing extra to encode across a near-silent
# stretch, only across genuine motion.
FRAME_COUNT = 30
FRAME_DURATION_MS = 33

# Each frame draws the envelope of a SLIDING WINDOW over the whole
# recording, not a single instantaneous slice — a window this narrow (1/8
# of the file) reads as a moving trace sweeping across the sound rather
# than a strobe of independent single-column samples, which is what an
# oscilloscope actually shows when its timebase is slower than the input.
WINDOW_FRACTION = 0.125

# Trace resolution: one min/max envelope pair per column of the OUTPUT
# image, not per source sample — the corpus is 96kHz, and no chip this
# small can show more detail than its own pixel width.
ENVELOPE_COLS_FACTOR = 1  # columns of envelope per pixel of width

# Oscilloscope-phosphor green — bright, fully saturated, reads instantly as
# "scope trace" against black. Near-black rather than literal (0,0,0) so a
# thin trace at the very top/bottom of its swing doesn't fuse with a pure-
# black chip background if one is ever composited underneath.
TRACE_COLOR = (60, 255, 140, 255)
BG_COLOR = (8, 14, 10, 255)  # near-black, faint green cast — "screen off"
# The trace fades in/out across the loop's own start/end so the seam where
# frame N-1 cuts back to frame 0 doesn't read as a visible jump — a cheap
# alpha taper on the DRAWN column range, not a blend between frames.
EDGE_FADE_COLS = 3

# A file this short has too few samples for the sliding-window envelope to
# say anything; render_one falls back to the whole signal as one window
# rather than dividing it into a WINDOW_FRACTION slice of almost nothing.
MIN_SAMPLES_FOR_SWEEP = 2000

# Tail trim: the corpus is already silence-trimmed at the very end, but a
# long reverb/decay tail can stay technically non-zero (and so untouched by
# that trim) while reading as a dead flat line at chip scale — the sweep
# should not spend frames crawling across span it cannot show moving.
TAIL_SLICE_S = 0.05    # scan granularity: coarse enough to ignore single-
                        # sample noise, fine enough to place the cut to 50ms
TAIL_FLAT_PX = 1.0     # a peak-to-trough range this small, in the SAME px
                        # units render_frame draws in, reads as a flat line
                        # rather than a moving trace on a height_px-tall chip
TAIL_MIN_RUN_S = 0.3   # only a SUSTAINED flat run touching the true end
                        # counts — one quiet 50ms slice bordering real
                        # signal must not truncate the interesting part

# A handful of representative files for --stage1: pick the FIRST one found
# among these (a plain mid-range preset), falling back to whatever exists.
STAGE1_CANDIDATES = ["30-051.flac", "30-000.flac"]


def list_audio_files():
    return sorted(f for f in glob.glob(os.path.join(AUDIO_DIR, "*.flac"))
                 if "originals" not in f and not os.path.basename(f).startswith("_"))


def read_flac_mono(path):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        subprocess.run(["flac", "-d", "-f", "-s", path, "-o", tmp_path],
                       check=True, capture_output=True)
        with wave.open(tmp_path, "rb") as w:
            sr = w.getframerate()
            nch = w.getnchannels()
            frames = w.readframes(w.getnframes())
            data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
            data = data.reshape(-1, nch)
        return data.mean(axis=1), sr
    finally:
        os.remove(tmp_path)


def envelope(mono, n_cols):
    """min/max per column, for one window of the signal — the classic
    "two lines" waveform look, cheap because it never touches a sample
    outside its own column's slice."""
    n = mono.shape[0]
    if n == 0:
        return np.zeros(n_cols), np.zeros(n_cols)
    edges = np.linspace(0, n, n_cols + 1).astype(int)
    lo = np.empty(n_cols, dtype=np.float32)
    hi = np.empty(n_cols, dtype=np.float32)
    for i in range(n_cols):
        chunk = mono[edges[i]:edges[i + 1]]
        if chunk.size == 0:
            lo[i] = hi[i] = 0.0
        else:
            lo[i] = chunk.min()
            hi[i] = chunk.max()
    return lo, hi


def find_active_end(mono, sr, height_px):
    """The sample index where the RENDERED trace, at height_px, stops
    moving for good — scanned backward from the file's true end so the
    sweep's analysis window can stop there instead, rather than spending
    frames on a tail that reads as flat regardless of what it contains.
    Falls back to the whole file (never trims to nothing) if the recording
    is flat throughout, or if the flat run at the end is too short to be
    worth cutting for."""
    n = mono.shape[0]
    if n == 0:
        return n
    slice_len = max(1, int(sr * TAIL_SLICE_S))
    n_slices = max(1, n // slice_len)
    half = height_px / 2.0 - 1.0  # same scale render_frame draws hi/lo at

    flat = np.empty(n_slices, dtype=bool)
    for i in range(n_slices):
        chunk = mono[i * slice_len:(i + 1) * slice_len]
        span_px = (float(chunk.max()) - float(chunk.min())) * half if chunk.size else 0.0
        flat[i] = span_px <= TAIL_FLAT_PX

    tail_slices = 0
    for i in range(n_slices - 1, -1, -1):
        if not flat[i]:
            break
        tail_slices += 1

    min_run_slices = max(1, round(TAIL_MIN_RUN_S / TAIL_SLICE_S))
    if tail_slices < min_run_slices:
        return n  # no sustained flat tail worth cutting

    active_slices = n_slices - tail_slices
    if active_slices <= 0:
        return n  # the WHOLE file is flat — render it rather than nothing

    return active_slices * slice_len


def window_bounds(n_samples, frame_idx, frame_count):
    """The [start, end) sample range shown by one frame — a sliding window
    that sweeps across n_samples (the caller's already tail-trimmed active
    span, not necessarily the file's true length) over the course of the
    loop, wrapping so the last frame ends where the first frame begins (the
    seam GIF loops on)."""
    if n_samples < MIN_SAMPLES_FOR_SWEEP:
        return 0, n_samples
    window_len = max(1, int(n_samples * WINDOW_FRACTION))
    span = n_samples - window_len
    start = int(span * frame_idx / frame_count)
    return start, start + window_len


def render_frame(mono, frame_idx, frame_count, width_px, height_px):
    n = mono.shape[0]
    start, end = window_bounds(n, frame_idx, frame_count)
    chunk = mono[start:end]
    n_cols = max(1, width_px * ENVELOPE_COLS_FACTOR)
    lo, hi = envelope(chunk, n_cols)

    img = Image.new("RGBA", (width_px, height_px), BG_COLOR)
    draw = ImageDraw.Draw(img)
    mid = height_px / 2.0
    half = height_px / 2.0 - 1.0  # 1px margin so a full-scale peak isn't clipped
    col_w = width_px / n_cols

    for c in range(n_cols):
        x = (c + 0.5) * col_w
        y_top = mid - hi[c] * half
        y_bot = mid - lo[c] * half
        if y_bot - y_top < 1.0:  # near-silence: still draw a visible dot, not nothing
            y_top -= 0.5
            y_bot += 0.5
        # Taper alpha across the first/last few columns so the loop's seam
        # (frame_count-1 -> 0) doesn't read as a hard cut in trace brightness.
        fade = min(1.0, c / EDGE_FADE_COLS, (n_cols - 1 - c) / EDGE_FADE_COLS) \
            if EDGE_FADE_COLS > 0 else 1.0
        fade = max(0.35, fade)  # never fade all the way to invisible
        color = TRACE_COLOR[:3] + (int(TRACE_COLOR[3] * fade),)
        draw.line([(x, y_top), (x, y_bot)], fill=color, width=max(1, round(col_w)))

    return img


def render_frames(path, width_px, height_px, frame_count=FRAME_COUNT):
    mono, sr = read_flac_mono(path)
    active_end = find_active_end(mono, sr, height_px)
    sweep = mono[:active_end]  # cut the flat tail OUT of the sweep's own
    # timeline — the trimmed samples are never read again, not merely
    # skipped past, so the 605-file batch pays no cost for a tail nobody
    # will see move
    return [render_frame(sweep, i, frame_count, width_px, height_px)
            for i in range(frame_count)]


def tail_trim_report(path, height_px):
    """How much of a file's own tail find_active_end would cut, in
    seconds — for --stage1's own printout, not used by rendering itself."""
    mono, sr = read_flac_mono(path)
    active_end = find_active_end(mono, sr, height_px)
    return mono.shape[0] / sr, active_end / sr


def save_gif(frames, out_path, duration_ms=FRAME_DURATION_MS):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    # RGBA frames need `disposal=2` (clear to background each frame) or a
    # transparent trace from frame N shows through frame N+1's background —
    # GIF has no real alpha compositing between frames, only a single
    # transparent-color index per frame.
    frames[0].save(out_path, save_all=True, append_images=frames[1:],
                   duration=duration_ms, loop=0, disposal=2)


def stage1(width_px, height_px, out_path):
    candidates = STAGE1_CANDIDATES + list_audio_files()
    path = None
    for name in candidates:
        p = name if os.path.isabs(name) else os.path.join(AUDIO_DIR, name)
        if os.path.exists(p):
            path = p
            break
    if path is None:
        print("no FLAC files found in", AUDIO_DIR, file=sys.stderr)
        return 1

    total_s, active_s = tail_trim_report(path, height_px)
    frames = render_frames(path, width_px, height_px)
    save_gif(frames, out_path)
    size_kb = os.path.getsize(out_path) / 1024.0
    trimmed_s = total_s - active_s
    trim_note = (f", tail trimmed {trimmed_s:.2f}s of {total_s:.2f}s"
                 if trimmed_s > 0.01 else f", no tail trim ({total_s:.2f}s)")
    print(f"stage1 demo ({os.path.basename(path)}, {len(frames)} frames, "
          f"{width_px}x{height_px}{trim_note}) -> {out_path} ({size_kb:.1f} KB)")
    return 0


def stage2(width_px, height_px):
    files = list_audio_files()
    if not files:
        print("no FLAC files found in", AUDIO_DIR)
        return 1

    os.makedirs(OUT_DIR, exist_ok=True)
    for i, path in enumerate(files):
        stem = os.path.splitext(os.path.basename(path))[0]
        out_path = os.path.join(OUT_DIR, f"{stem}.gif")
        frames = render_frames(path, width_px, height_px)
        save_gif(frames, out_path)
        if (i + 1) % 50 == 0 or i + 1 == len(files):
            print(f"  {i + 1}/{len(files)} rendered", file=sys.stderr)

    print(f"{len(files)} sparklines -> {OUT_DIR}/")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage1", action="store_true",
                    help="render one demo GIF and exit")
    ap.add_argument("--all", action="store_true",
                    help="render every file in the corpus (stage 2 — the full batch)")
    ap.add_argument("--width", type=int, default=DEFAULT_WIDTH_PX,
                    help=f"frame width in px (default {DEFAULT_WIDTH_PX}, "
                         "the reference preset-chip size)")
    ap.add_argument("--height", type=int, default=DEFAULT_HEIGHT_PX,
                    help=f"frame height in px (default {DEFAULT_HEIGHT_PX}, "
                         "the reference preset-chip size)")
    ap.add_argument("--out", default=os.path.join(OUT_DIR, "_stage1_demo.gif"))
    args = ap.parse_args()

    if args.stage1:
        return stage1(args.width, args.height, args.out)
    if args.all:
        return stage2(args.width, args.height)
    ap.error("pass --stage1 or --all")


if __name__ == "__main__":
    sys.exit(main())
