#!/usr/bin/env python3
"""Spectrogram PNGs for the audio-capture corpus (~/osmose-data/audio/).

Height is fixed at HEIGHT_PX; width varies per file so that duration maps
linearly to pixels, calibrated so the corpus's 90th-percentile duration
lands at WIDTH_AT_P90 — most files fit in that width, the longest 10%
run wider rather than squeezing everyone else into a sliver.

Two stages, both in this one script:

  --stage1   renders a handful of representative files in every candidate
             color scheme side by side, as one comparison PNG, so a scheme
             can be picked by eye before spending the time on all 605.
  --all [--scheme NAME]
             renders every file in ~/osmose-data/audio/ under NAME (default
             DEFAULT_SCHEME, "inferno" — the pick that came out of --stage1
             review) to ~/osmose-data/spectrograms/<scheme>/<bank>-<program>.png

Frequency axis is log-spaced 20Hz-24kHz across the HEIGHT_PX rows (low
frequencies get more vertical resolution, matching how these sounds are
actually heard).

MAGNITUDE MAPPING, measured against the real corpus rather than assumed
(2026-08-13): a population analysis (150 files, log-spaced bands, FFT_SIZE
as below) found two real problems with a flat [DB_FLOOR, 0] mapping. (1)
At the original FFT_SIZE=2048, 36 of 100 log-spaced bands (20-514Hz) had
ZERO FFT bins inside their edges — always floor-colored regardless of
content, because 2048 samples at 96kHz gives only 46.9Hz/bin, coarser
than the band spacing down there. Every capture is the SAME note (middle
C, ~261.6Hz fundamental — CLAUDE.md's own stimulus design), so this dead
zone swallowed the note's own fundamental. FFT_SIZE=8192 (11.7Hz/bin,
85ms/frame — an acceptable time-resolution cost for held, not transient,
material) shrinks the dead zone to 17 bands under 138Hz; NEAREST_BIN
fallback in compute_spectrogram's row loop closes what's left, borrowing
the single nearest FFT bin rather than leaving a band black for a
resolution accident. (2) Energy rolls off hard with frequency (measured
mean per-band level drops ~40dB from the harmonic region to 15kHz), so a
SINGLE ceiling left everything above a few kHz perpetually dim regardless
of a preset's own treble content. BAND_CEILING_DB is a per-band ceiling —
each row's own measured 95th-percentile level (150-file sample, lightly
smoothed, clamped to [DB_FLOOR+20, 45]) — so each frequency band's real
range gets the color gradient's full contrast, not just the bands near
whatever the loudest overall band happens to be. DB_FLOOR stays a single
global value (tied to the measured hardware noise floor, not per-band —
see normalize_audio_captures.py's REFERENCE_FLOOR_DB for the same
principle) since a per-band floor risks reading real quiet content as
silence.

PRIMARY SCHEME: inferno, chosen after visual review of --stage1 against
magma/viridis/classic/mono. magma, viridis and classic are kept as
selectable options (SELECTABLE_SCHEMES); mono was dropped by the same
review.

Usage:
    source .venv/bin/activate
    python3 scripts/gen_spectrograms.py --stage1
    python3 scripts/gen_spectrograms.py --all                 # inferno, the default
    python3 scripts/gen_spectrograms.py --all --scheme magma  # or one of the others
"""
import argparse
import glob
import os
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

AUDIO_DIR = os.path.expanduser("~/osmose-data/audio")
OUT_DIR = os.path.expanduser("~/osmose-data/spectrograms")

HEIGHT_PX = 100
WIDTH_AT_P90 = 1000
WIDTH_PERCENTILE = 90
MIN_WIDTH_PX = 10

FFT_SIZE = 8192
FREQ_LO = 20.0
FREQ_HI = 24000.0  # up from 20000 — the corpus is 96kHz (Nyquist 48kHz),
                   # and 24kHz keeps a full extra octave of legitimate
                   # content in view rather than stopping at the
                   # traditional "audible range" convention
DB_FLOOR = -70.0

# The alternative to BAND_CEILING_DB below: one flat ceiling for every
# row, same as this script's very first version. "weighted" (the default)
# gives each frequency band the color range's full contrast against its
# OWN typical level; "linear" gives every band the same contrast against
# the SAME reference level, so a band's brightness is directly comparable
# to every other band's, at the cost of dimming everything that naturally
# sits below the loudest band (see the docstring's rolloff measurement).
# --mapping picks between them; --compare-mapping renders both side by
# side over STAGE1_SAMPLES for a by-eye judgment.
LINEAR_CEILING_DB = 0.0

# Per-band ceiling, row 0 = lowest frequency (20Hz) .. row 99 = highest
# (24kHz) — see the module docstring. Measured, not designed: the shape
# (rises through the harmonic region, falls off above ~5kHz) is the
# corpus's own energy distribution, not a hand-picked curve.
BAND_CEILING_DB = [
    5.4, 3.5, 1.6, 0.1, 0.4, 0.7, 1.0, 1.4, 3.2, 5.1,
    7.0, 8.9, 12.3, 13.9, 15.6, 17.8, 20.0, 19.1, 18.2, 15.8,
    12.8, 10.6, 14.6, 18.5, 25.4, 31.4, 32.4, 26.8, 21.5, 15.9,
    12.1, 11.4, 12.8, 17.5, 23.1, 24.0, 23.7, 23.4, 18.9, 16.6,
    17.8, 17.6, 18.0, 23.2, 24.6, 21.3, 23.8, 26.2, 21.5, 20.9,
    22.1, 21.9, 20.4, 24.2, 20.6, 20.4, 21.0, 22.4, 19.6, 21.2,
    20.7, 20.7, 19.1, 20.4, 18.5, 19.6, 18.5, 17.3, 15.6, 15.9,
    14.3, 13.1, 13.2, 12.0, 10.6, 9.8, 8.6, 7.3, 6.2, 5.3,
    3.7, 2.4, 1.2, -0.1, -1.7, -3.2, -4.7, -6.5, -8.3, -9.9,
    -11.0, -12.2, -13.1, -14.4, -16.2, -18.0, -19.2, -20.1, -20.6, -20.3,
]

# Approximate control-point gradients (RGB 0-255), linearly interpolated.
# magma/viridis/inferno are close reproductions of the matplotlib
# perceptually-uniform maps' anchor colors — not bit-exact, close enough
# to judge the FAMILY of look. classic is the traditional rainbow/jet
# spectrogram look (Audition, Sonic Visualiser); mono is plain grayscale.
# Every scheme's position-0.0 stop is pure black (0, 0, 0) — near-silence
# must read as true background, not as a scheme's own saturated low color
# (magma/inferno's near-black was already fine; viridis's dark purple and
# classic's bright blue were not, and rendered quiet regions as a solid
# color field instead of background).
SCHEMES = {
    "magma": [
        (0.00, (0, 0, 0)), (0.25, (81, 18, 124)), (0.50, (183, 55, 121)),
        (0.75, (252, 137, 97)), (1.00, (252, 253, 191)),
    ],
    "viridis": [
        (0.00, (0, 0, 0)), (0.25, (59, 82, 139)), (0.50, (33, 145, 140)),
        (0.75, (94, 201, 98)), (1.00, (253, 231, 37)),
    ],
    "inferno": [
        (0.00, (0, 0, 0)), (0.25, (87, 16, 110)), (0.50, (188, 55, 84)),
        (0.75, (249, 142, 9)), (1.00, (252, 255, 164)),
    ],
    "classic": [
        (0.00, (0, 0, 0)), (0.25, (0, 183, 255)), (0.50, (0, 255, 60)),
        (0.75, (255, 255, 0)), (1.00, (220, 0, 0)),
    ],
    "mono": [
        (0.00, (0, 0, 0)), (1.00, (255, 255, 255)),
    ],
}

# Chosen after visual review of --stage1 (2026-08-13): inferno for the
# actual corpus render, magma/viridis/classic kept as picker-selectable
# alternates, mono dropped. SCHEMES above still carries mono's definition
# (cheap to keep, no reason to delete a working gradient) but it is not
# offered as a CLI choice — see build_arg_parser.
DEFAULT_SCHEME = "inferno"
SELECTABLE_SCHEMES = ["inferno", "magma", "viridis", "classic"]

# A handful of files spanning the corpus's range, for --stage1. Picked by
# hand from earlier peak-stats/z-score analysis: a quiet sustained pad, a
# loud percussive transient, a long-tail reverb preset, and a plain
# mid-range one — different SHAPES of spectrogram, not just different
# levels (levels are already normalized).
STAGE1_SAMPLES = ["30-011.flac", "31-095.flac", "30-069.flac", "30-051.flac"]


def list_audio_files():
    return sorted(f for f in glob.glob(os.path.join(AUDIO_DIR, "*.flac"))
                 if "originals" not in f and not os.path.basename(f).startswith("_"))


def get_duration(path):
    out = subprocess.run(
        ["metaflac", "--show-total-samples", "--show-sample-rate", path],
        check=True, capture_output=True, text=True).stdout.split()
    samples, sr = int(out[0]), int(out[1])
    return samples / sr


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


def compute_spectrogram(mono, sr, width_px, height_px=HEIGHT_PX, mapping="weighted"):
    n = mono.shape[0]
    window = np.hanning(FFT_SIZE).astype(np.float32)
    freqs = np.fft.rfftfreq(FFT_SIZE, d=1.0 / sr)

    # exactly width_px frame centers spanning the whole signal
    centers = np.linspace(0, max(n - FFT_SIZE, 0), width_px).astype(int)
    frames = np.zeros((width_px, FFT_SIZE), dtype=np.float32)
    for i, start in enumerate(centers):
        chunk = mono[start:start + FFT_SIZE]
        if chunk.shape[0] < FFT_SIZE:
            chunk = np.pad(chunk, (0, FFT_SIZE - chunk.shape[0]))
        frames[i] = chunk
    spec = np.abs(np.fft.rfft(frames * window, axis=1))
    spec_db = 20 * np.log10(spec + 1e-9)  # (width_px, n_freq_bins)

    band_edges = np.logspace(np.log10(FREQ_LO), np.log10(min(FREQ_HI, sr / 2)),
                             height_px + 1)
    band_centers = np.sqrt(band_edges[:-1] * band_edges[1:])
    bin_row = np.clip(np.searchsorted(band_edges, freqs, side="right") - 1,
                      0, height_px - 1)

    # BAND_CEILING_DB was measured at HEIGHT_PX=100 rows; a caller passing
    # a different height_px falls back to a flat ceiling rather than
    # indexing the wrong row. "linear" always uses the flat ceiling.
    if mapping == "linear":
        ceilings = [LINEAR_CEILING_DB] * height_px
    elif height_px == len(BAND_CEILING_DB):
        ceilings = BAND_CEILING_DB
    else:
        ceilings = [LINEAR_CEILING_DB] * height_px

    # every row is written unconditionally below (real bins or the
    # nearest-bin fallback), so this starts as normalized 0..1, not dB
    img = np.zeros((height_px, width_px), dtype=np.float32)
    for row in range(height_px):
        mask = bin_row == row
        if mask.any():
            row_db = spec_db[:, mask].max(axis=1)
        else:
            # band narrower than the FFT's own bin spacing (only happens
            # at the low-frequency end) — borrow the single nearest bin
            # rather than leaving this band permanently floor-colored.
            nearest_bin = int(np.argmin(np.abs(freqs - band_centers[row])))
            row_db = spec_db[:, nearest_bin]
        ceiling = ceilings[row]
        img[height_px - 1 - row] = np.clip(
            (row_db - DB_FLOOR) / (ceiling - DB_FLOOR), 0.0, 1.0)
    return img


def colorize(spec01, scheme_name):
    stops = SCHEMES[scheme_name]
    positions = np.array([p for p, _ in stops])
    colors = np.array([c for _, c in stops], dtype=np.float32)
    flat = spec01.ravel()
    idx = np.clip(np.searchsorted(positions, flat) - 1, 0, len(stops) - 2)
    p0, p1 = positions[idx], positions[idx + 1]
    c0, c1 = colors[idx], colors[idx + 1]
    t = np.where(p1 > p0, (flat - p0) / (p1 - p0), 0.0)
    rgb = c0 + (c1 - c0) * t[:, None]
    return rgb.reshape(*spec01.shape, 3).astype(np.uint8)


def width_for(duration_s, p90_duration_s):
    px = round(duration_s / p90_duration_s * WIDTH_AT_P90)
    return max(MIN_WIDTH_PX, px)


def render_one(path, p90_duration_s, scheme_name, mapping="weighted"):
    mono, sr = read_flac_mono(path)
    duration = mono.shape[0] / sr
    width_px = width_for(duration, p90_duration_s)
    spec01 = compute_spectrogram(mono, sr, width_px, mapping=mapping)
    rgb = colorize(spec01, scheme_name)
    return Image.fromarray(rgb, mode="RGB")


def _comparison_sheet(files, p90, columns, cell_fn, out_path):
    """Shared grid-drawing for --stage1 (columns = schemes) and
    --compare-mapping (columns = mappings) — one row per sample file, one
    column per thing being compared, each cell from cell_fn(path, column)."""
    label_w = 90
    col_w = WIDTH_AT_P90 + 20
    row_imgs = []
    for path in files:
        cells = [cell_fn(path, col) for col in columns]
        row_h = max(c.height for c in cells)
        row_imgs.append((os.path.basename(path), cells, row_h))

    header_h = 24
    total_h = header_h + sum(h + 10 for _, _, h in row_imgs)
    total_w = label_w + len(columns) * col_w
    sheet = Image.new("RGB", (total_w, total_h), (20, 20, 20))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()

    for c, name in enumerate(columns):
        draw.text((label_w + c * col_w + 4, 4), name, fill=(255, 255, 255), font=font)

    y = header_h
    for name, cells, row_h in row_imgs:
        draw.text((4, y + row_h // 2), name.replace(".flac", ""),
                  fill=(255, 255, 255), font=font)
        for c, img in enumerate(cells):
            sheet.paste(img, (label_w + c * col_w, y))
        y += row_h + 10

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    sheet.save(out_path)
    print(f"comparison ({len(columns)} columns x {len(files)} samples) -> {out_path}")


def _stage1_files():
    files = [os.path.join(AUDIO_DIR, name) for name in STAGE1_SAMPLES
            if os.path.exists(os.path.join(AUDIO_DIR, name))]
    if not files:
        return None, None
    durations = [get_duration(f) for f in files]
    p90 = float(np.percentile(durations, WIDTH_PERCENTILE)) or 1.0
    return files, p90


def compare_mapping(out_path):
    """--compare-mapping: 'try a linear spectrogram gradient instead of
    our weighted one' — same STAGE1_SAMPLES, DEFAULT_SCHEME, side by side
    under both magnitude mappings, for a by-eye judgment rather than
    swapping the default and hoping."""
    files, p90 = _stage1_files()
    if not files:
        print("none of the STAGE1_SAMPLES files exist — edit the list", file=sys.stderr)
        return 1
    _comparison_sheet(
        files, p90, ["linear", "weighted"],
        lambda path, mapping: render_one(path, p90, DEFAULT_SCHEME, mapping=mapping),
        out_path)
    return 0


def stage1(out_path):
    files = [os.path.join(AUDIO_DIR, name) for name in STAGE1_SAMPLES
            if os.path.exists(os.path.join(AUDIO_DIR, name))]
    if not files:
        print("none of the STAGE1_SAMPLES files exist — edit the list", file=sys.stderr)
        return 1

    durations = [get_duration(f) for f in files]
    p90 = float(np.percentile(durations, WIDTH_PERCENTILE)) or 1.0

    label_w = 90
    scheme_names = SELECTABLE_SCHEMES
    col_w = WIDTH_AT_P90 + 20
    row_imgs = []
    for path in files:
        cells = [render_one(path, p90, name) for name in scheme_names]
        row_h = max(c.height for c in cells)
        row_imgs.append((os.path.basename(path), cells, row_h))

    header_h = 24
    total_h = header_h + sum(h + 10 for _, _, h in row_imgs)
    total_w = label_w + len(scheme_names) * col_w
    sheet = Image.new("RGB", (total_w, total_h), (20, 20, 20))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()

    for c, name in enumerate(scheme_names):
        draw.text((label_w + c * col_w + 4, 4), name, fill=(255, 255, 255), font=font)

    y = header_h
    for name, cells, row_h in row_imgs:
        draw.text((4, y + row_h // 2), name.replace(".flac", ""),
                  fill=(255, 255, 255), font=font)
        for c, img in enumerate(cells):
            sheet.paste(img, (label_w + c * col_w, y))
        y += row_h + 10

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    sheet.save(out_path)
    print(f"stage1 comparison ({len(scheme_names)} schemes x {len(files)} samples) -> {out_path}")
    return 0


def stage2(scheme_name, mapping="weighted"):
    if scheme_name not in SCHEMES:
        print(f"unknown scheme {scheme_name!r} — choices: {', '.join(SELECTABLE_SCHEMES)}",
             file=sys.stderr)
        return 1

    files = list_audio_files()
    if not files:
        print("no FLAC files found in", AUDIO_DIR)
        return 1

    print("reading durations for width calibration...", file=sys.stderr)
    durations = {f: get_duration(f) for f in files}
    p90 = float(np.percentile(list(durations.values()), WIDTH_PERCENTILE))
    print(f"p90 duration = {p90:.2f}s -> {WIDTH_AT_P90}px", file=sys.stderr)

    # a non-default mapping gets its own subdirectory so a --mapping linear
    # trial run never overwrites the weighted (default) corpus render
    out_dir = os.path.join(OUT_DIR, scheme_name if mapping == "weighted"
                           else f"{scheme_name}-{mapping}")
    os.makedirs(out_dir, exist_ok=True)
    for i, path in enumerate(files):
        stem = os.path.splitext(os.path.basename(path))[0]
        out_path = os.path.join(out_dir, f"{stem}.png")
        img = render_one(path, durations[path], scheme_name, mapping=mapping)
        img.save(out_path)
        if (i + 1) % 50 == 0 or i + 1 == len(files):
            print(f"  {i + 1}/{len(files)} rendered", file=sys.stderr)

    print(f"{len(files)} spectrograms ({scheme_name}, {mapping}) -> {out_dir}/")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage1", action="store_true",
                    help="render the scheme comparison sheet and exit")
    ap.add_argument("--compare-mapping", action="store_true",
                    help="render linear vs weighted side by side over "
                         "STAGE1_SAMPLES and exit")
    ap.add_argument("--scheme", choices=SELECTABLE_SCHEMES,
                    help=f"render the full corpus under this scheme "
                         f"(default when --all: {DEFAULT_SCHEME})")
    ap.add_argument("--mapping", choices=["weighted", "linear"], default="weighted",
                    help="magnitude-to-color mapping for --all (default weighted)")
    ap.add_argument("--all", action="store_true",
                    help=f"render the full corpus under {DEFAULT_SCHEME} "
                         "(or --scheme, if given)")
    ap.add_argument("--out", default=os.path.join(OUT_DIR, "_stage1_comparison.png"))
    args = ap.parse_args()

    if args.stage1:
        return stage1(args.out)
    if args.compare_mapping:
        return compare_mapping(os.path.join(OUT_DIR, "_mapping_comparison.png"))
    if args.all or args.scheme:
        return stage2(args.scheme or DEFAULT_SCHEME, mapping=args.mapping)
    ap.error("pass --stage1, --compare-mapping, or --all [--scheme NAME] [--mapping NAME]")


if __name__ == "__main__":
    sys.exit(main())
