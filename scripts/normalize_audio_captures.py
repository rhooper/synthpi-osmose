#!/usr/bin/env python3
"""Trim silence and RMS-normalize the audio-capture corpus in place, with
full untouched originals backed up first.

The noise floor is a REAL MEASUREMENT, not inferred from each file's own
quiet stretches: REFERENCE_FLOOR_DB is the 10th percentile of an 8s
silence recording taken directly off the Focusrite (Osmose confirmed
quiet, nothing sent) — reproduced twice, ~1dB apart (-93.30 and -93.22
dBFS p10; see ~/osmose-data/audio/_silence_reference.wav). A per-file
percentile floor was tried first and failed on 6 files whose own quietest
stretch never gets near true silence (a sustained pad with no real gap in
the capture window, not a silent file) — those measured a per-file floor
30-50dB above the real one and so never crossed their own onset
threshold. The hardware floor is one number for the whole session because
gain staging was set once and held for the entire sweep.

Trim: the onset/offset threshold is the LOUDER (algebraically greater) of
two terms — REFERENCE_FLOOR_DB + ONSET_MARGIN_DB (the fixed hardware
floor, as above) and this file's own peak minus RELATIVE_MARGIN_DB. The
fixed floor alone left real trailing silence in the output: a preset
whose own peak never gets loud (say -45dBFS) has ~38dB of headroom before
the fixed -83.2dBFS floor, so a long, faint, real decay tail (a slowly
dying reverb, mostly) reads as "above threshold" and survives the trim
even though a human in a quiet room calls it silence well before that.
Tying the threshold to the file's OWN peak fixes that for loud presets
(peak -10dBFS -> threshold ~-50dBFS, trimming an inaudible tail
aggressively) while the `max()` keeps a uniformly quiet preset (peak
-45dBFS) from being trimmed past what the -83.2dBFS floor says is real
signal — the relative term would ask for -85dBFS there, below the true
noise floor, so the floor-based term wins instead. own_peak_db is the max
of the same env_db envelope trim_bounds() already computes (a fine peak
proxy — no separate raw-sample peak pass needed), read off BEFORE it is
used to build the threshold. First/last envelope frame past that combined
threshold mark the onset/offset; PRE_ROLL_S/POST_ROLL_S pad around them
so the attack transient and full decay tail survive — the post-roll is
longer on purpose, since a decay can dip below threshold intermittently
before it is really over.

Normalize: gain to bring the TRIMMED audio's RMS (both channels combined)
to TARGET_RMS_DBFS, capped so the post-gain peak never exceeds
CLIP_CEILING — a file whose gain would clip is scaled down to the ceiling
instead and flagged, never clipped.

Idempotent by construction: process_one() always reads from
BACKUP_DIR/<name> when that backup already exists, never from the output
path — so a second (or fifth) run always starts from the true untouched
original instead of re-trimming and re-gaining whatever the previous run
already wrote to AUDIO_DIR. The output path is write-only once a backup
exists; nothing here ever treats it as a source.

Usage:
    source .venv/bin/activate
    python3 scripts/normalize_audio_captures.py            # process all
    python3 scripts/normalize_audio_captures.py --dry-run  # report only
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import wave

import numpy as np

AUDIO_DIR = os.path.expanduser("~/osmose-data/audio")
BACKUP_DIR = os.path.join(AUDIO_DIR, "originals")

WINDOW_S = 0.030
HOP_S = 0.010
FLOOR_PERCENTILE = 10
REFERENCE_FLOOR_DB = -93.2  # measured off real hardware — see module docstring
ONSET_MARGIN_DB = 10.0
RELATIVE_MARGIN_DB = 40.0  # how far below EACH FILE'S OWN peak still counts as signal
PRE_ROLL_S = 0.050
POST_ROLL_S = 0.100
TARGET_RMS_DBFS = -20.0
CLIP_CEILING = 0.999


def dbfs(x):
    return 20 * np.log10(x) if x > 1e-9 else float("-inf")


def read_flac(path):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        subprocess.run(["flac", "-d", "-f", "-s", path, "-o", tmp_path],
                       check=True, capture_output=True)
        with wave.open(tmp_path, "rb") as w:
            sr = w.getframerate()
            frames = w.readframes(w.getnframes())
            data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
            data = data.reshape(-1, w.getnchannels())
        return data, sr
    finally:
        os.remove(tmp_path)


def write_flac(path, data, sr):
    pcm16 = (np.clip(data, -1.0, 1.0) * 32767.0).astype(np.int16)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_wav = tmp.name
    tmp_flac = tmp_wav + ".flac"
    try:
        with wave.open(tmp_wav, "wb") as w:
            w.setnchannels(data.shape[1])
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(pcm16.tobytes())
        subprocess.run(["flac", "--best", "-f", "-s", tmp_wav, "-o", tmp_flac],
                       check=True, capture_output=True)
        os.replace(tmp_flac, path)
    finally:
        if os.path.exists(tmp_wav):
            os.remove(tmp_wav)
        if os.path.exists(tmp_flac):
            os.remove(tmp_flac)


def envelope_db(data, sr):
    """Per-frame RMS (both channels combined), in dB. Returns (env_db, hop_samples)."""
    window = int(WINDOW_S * sr)
    hop = int(HOP_S * sr)
    n = data.shape[0]
    frames = []
    i = 0
    while i < n:
        chunk = data[i:i + window]
        if chunk.shape[0] == 0:
            break
        rms = float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2)))
        frames.append(dbfs(rms))
        i += hop
    return np.array(frames), hop


def trim_bounds(data, sr):
    env_db, hop = envelope_db(data, sr)
    own_floor_db = float(np.percentile(env_db, FLOOR_PERCENTILE))  # diagnostic only
    own_peak_db = float(env_db.max())  # fine peak proxy — reuses the envelope, no raw-sample pass
    threshold = max(REFERENCE_FLOOR_DB + ONSET_MARGIN_DB, own_peak_db - RELATIVE_MARGIN_DB)
    above = np.where(env_db > threshold)[0]
    if above.size == 0:
        # genuinely nothing above the real hardware floor — this IS silent
        return None, own_floor_db, threshold

    onset_frame, offset_frame = int(above[0]), int(above[-1])
    onset_sample = max(0, onset_frame * hop - int(PRE_ROLL_S * sr))
    offset_sample = min(data.shape[0], (offset_frame + 1) * hop + int(POST_ROLL_S * sr))
    return (onset_sample, offset_sample), own_floor_db, threshold


def process_one(path, dry_run):
    name = os.path.basename(path)
    backup_path = os.path.join(BACKUP_DIR, name)
    # Always start from the true original when one is already banked — path
    # itself is the OUTPUT location, and a re-run reading it back would
    # trim and gain an already-processed file a second time. See module
    # docstring ("Idempotent by construction").
    source_path = backup_path if os.path.exists(backup_path) else path
    data, sr = read_flac(source_path)
    orig_duration = data.shape[0] / sr
    orig_rms_db = dbfs(float(np.sqrt(np.mean(data.astype(np.float64) ** 2))))

    bounds, floor_db, threshold_db = trim_bounds(data, sr)
    if bounds is None:
        return {"name": name, "verdict": "no-signal-above-floor",
                "floor_db": floor_db, "orig_duration": orig_duration}

    trimmed = data[bounds[0]:bounds[1]]
    trimmed_duration = trimmed.shape[0] / sr
    trimmed_rms = float(np.sqrt(np.mean(trimmed.astype(np.float64) ** 2)))
    trimmed_rms_db = dbfs(trimmed_rms)
    trimmed_peak = float(np.abs(trimmed).max())

    target_gain = 10 ** ((TARGET_RMS_DBFS - trimmed_rms_db) / 20.0)
    clip_limited = False
    max_gain_before_clip = CLIP_CEILING / trimmed_peak if trimmed_peak > 0 else target_gain
    gain = target_gain
    if target_gain > max_gain_before_clip:
        gain = max_gain_before_clip
        clip_limited = True

    normalized = trimmed * gain
    final_rms_db = dbfs(float(np.sqrt(np.mean(normalized.astype(np.float64) ** 2))))
    final_peak_db = dbfs(float(np.abs(normalized).max()))

    if not dry_run:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        if not os.path.exists(backup_path):
            shutil.copy2(path, backup_path)
        write_flac(path, normalized, sr)

    return {
        "name": name, "verdict": "clip-limited" if clip_limited else "ok",
        "floor_db": floor_db, "threshold_db": threshold_db,
        "orig_duration": orig_duration, "trimmed_duration": trimmed_duration,
        "orig_rms_db": orig_rms_db, "trimmed_rms_db": trimmed_rms_db,
        "gain_db": 20 * np.log10(gain), "final_rms_db": final_rms_db,
        "final_peak_db": final_peak_db,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="report only, write nothing")
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(AUDIO_DIR, "*.flac")))
    if not files:
        print("no FLAC files found in", AUDIO_DIR)
        return 1

    results = []
    for i, path in enumerate(files):
        r = process_one(path, args.dry_run)
        results.append(r)
        if (i + 1) % 50 == 0 or i + 1 == len(files):
            print(f"  {i + 1}/{len(files)} processed", file=sys.stderr)

    no_signal = [r for r in results if r["verdict"] == "no-signal-above-floor"]
    clip_limited = [r for r in results if r["verdict"] == "clip-limited"]
    ok = [r for r in results if r["verdict"] == "ok"]

    print(f"\n{len(files)} files, target RMS {TARGET_RMS_DBFS:+.1f} dBFS"
         f"{'  (DRY RUN — nothing written)' if args.dry_run else ''}")
    print(f"  {len(ok)} normalized cleanly")
    print(f"  {len(clip_limited)} gain-capped to avoid clipping")
    print(f"  {len(no_signal)} had no envelope frame above their own measured floor")

    if ok:
        trims = np.array([r["orig_duration"] - r["trimmed_duration"] for r in ok])
        print(f"\n  trim removed: mean {trims.mean():.2f}s, "
             f"min {trims.min():.2f}s, max {trims.max():.2f}s")

    if clip_limited:
        print("\n--- gain-capped (would have clipped at full target) ---")
        for r in clip_limited:
            print(f"  {r['name']:16} gain {r['gain_db']:+5.1f}dB -> "
                 f"peak {r['final_peak_db']:+.2f} dBFS (RMS landed {r['final_rms_db']:+.2f})")

    if no_signal:
        print(f"\n--- genuinely silent (nothing above {REFERENCE_FLOOR_DB + ONSET_MARGIN_DB:+.1f} "
             f"dBFS reference threshold; left untouched) ---")
        for r in no_signal:
            print(f"  {r['name']:16} own quietest stretch {r['floor_db']:+.2f} dBFS")

    if not args.dry_run and ok:
        print(f"\noriginals backed up to {BACKUP_DIR}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
