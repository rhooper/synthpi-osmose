#!/usr/bin/env python3
"""Play notes into the instrument a running panel holds, record them, and
measure each one - to judge a patch by numbers when nobody can describe a
sound in words.

Usage:

    record_patch_notes.py play --socket PATH --out take.wav   # NEEDS THE INSTRUMENT
    record_patch_notes.py measure reference.wav               # NO HARDWARE - one note per file

Notes go to the Haken port as plain channel-1 note-ons (velocity there is the
initial pressure). The recording is whatever `--device` names; the default is
the interface input the Osmose is wired to on the dev Mac.
"""
# record_patch_notes.py - 2026-12-07.
#
# RECORD LEVEL IS SET ON THE INTERFACE, never on the instrument - see
# scripts/audio_input.py for what touching postgain did to a capture.
import argparse
import sys
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

DEVICE = "828es Ain 3,4"
RATE = 48000
NOTES = (36, 48, 60, 72)          # C2..C5 on the wire
VELOCITIES = (40, 127)
HOLD_S, GAP_S = 3.0, 1.5


def db(x: float) -> float:
    return 20 * np.log10(max(x, 1e-9))


def spectrum(x: np.ndarray, rate: int) -> tuple[np.ndarray, np.ndarray]:
    w = np.hanning(len(x))
    return np.fft.rfftfreq(len(x), 1 / rate), np.abs(np.fft.rfft(x * w)) / (w.sum() / 2)


def measure(x: np.ndarray, rate: int, expect_hz: float | None = None) -> dict:
    """One note, starting at its onset: level, decay, and the harmonics of
    the sustained part against the brightness of the strike."""
    def cut(a, b):
        return x[int(a * rate):int(b * rate)]
    sustain = cut(0.5, min(2.0, len(x) / rate))
    f, s = spectrum(sustain, rate)
    band = (f > 25) & (f < 2500)
    if expect_hz:                                 # the pitch asked for, any octave
        band &= np.min([np.abs(np.log2(f.clip(1) / (expect_hz * o)))
                        for o in (0.25, 0.5, 1, 2, 4)], axis=0) < 0.06
    f0 = f[band][np.argmax(s[band])]

    def harmonics(seg):
        ff, ss = spectrum(seg, rate)
        return [db(ss[np.abs(ff - k * f0) < max(f0 * 0.04, 4)].max(initial=0))
                for k in range(1, 9)]
    hs = harmonics(sustain)
    ha = harmonics(cut(0.0, 0.25))

    def centroid(seg):
        ff, ss = spectrum(seg, rate)
        return float((ff * ss ** 2).sum() / max((ss ** 2).sum(), 1e-12))

    def rms(a, b):
        seg = cut(a, b)
        return db(float(np.sqrt(np.mean(seg ** 2)))) if len(seg) else -180.0
    # What is under 30 Hz, against the whole: DC that reached the output and
    # is being wobbled by a tremolo shows here and nowhere else.
    sub = db(float(np.sqrt((s[f < 30] ** 2).sum() / max((s ** 2).sum(), 1e-18))))
    return {"f0": float(f0), "peak": db(float(np.abs(x).max())), "sub": sub,
            "decay_db": rms(0.1, 0.4) - rms(1.6, 1.9),
            "sustain": [round(float(h - hs[0]), 1) for h in hs],
            "attack": [round(float(h - ha[0]), 1) for h in ha],
            "centroid_attack": centroid(cut(0.0, 0.1)), "centroid_sustain": centroid(sustain)}


def show(label: str, m: dict) -> None:
    print(f"{label:<14} f0 {m['f0']:7.1f} Hz  peak {m['peak']:6.1f} dBFS  "
          f"decay {m['decay_db']:5.1f} dB/1.5s  <30Hz {m['sub']:4.0f} dB  centroid {m['centroid_attack']:5.0f} -> "
          f"{m['centroid_sustain']:5.0f} Hz")
    print(f"{'':<14} sustain H1..8 {m['sustain']}")
    print(f"{'':<14} attack  H1..8 {m['attack']}")


def onset(x: np.ndarray, rate: int) -> int:
    env = np.abs(x)
    over = np.nonzero(env > 0.1 * env.max())[0]
    return max(int(over[0]) - int(0.005 * rate), 0) if len(over) else 0


def play(args) -> int:
    import mido
    import sounddevice as sd

    from osmose.wire.ports import OSMOSE_HAKEN
    from osmose.wire.proxy_transport import connect_unix

    wire = connect_unix(args.socket, port_label=OSMOSE_HAKEN.label)
    # A strike is the notes that go down together: one, or the whole chord.
    # A chord's take is measured at each note's pitch in turn, so a voice that
    # did not sound shows as a missing fundamental.
    plan = [(args.notes, v) for v in args.velocities] if args.chord \
        else [([n], v) for n in args.notes for v in args.velocities]
    slot = HOLD_S + GAP_S
    take = sd.rec(int(RATE * (slot * len(plan) + 1.0)), samplerate=RATE, channels=2,
                  dtype="float32", device=args.device)
    time.sleep(0.5)
    if args.sustain:
        wire.send(mido.Message("control_change", channel=0, control=64, value=127))
    try:
        for together, velocity in plan:
            for n in together:
                wire.send(mido.Message("note_on", channel=0, note=n, velocity=velocity))
            time.sleep(HOLD_S)
            for n in together:
                wire.send(mido.Message("note_off", channel=0, note=n, velocity=0))
            time.sleep(GAP_S)
    finally:
        wire.send(mido.Message("control_change", channel=0, control=64, value=0))
        wire.send(mido.Message("control_change", channel=0, control=123, value=0))
        time.sleep(0.3)
        wire.close()
    sd.wait()
    with wave.open(args.out, "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(3)
        out.setframerate(RATE)
        pcm = (np.clip(take, -1, 1) * 8388607).astype("<i4")
        out.writeframes(pcm.view(np.uint8).reshape(-1, 4)[:, :3].tobytes())
    mono = take.mean(axis=1)
    print(f"{args.out}: peak {db(float(np.abs(take).max())):.1f} dBFS")
    if np.abs(take).max() < 10 ** (-60 / 20):
        print("NOTHING WAS RECORDED above -60 dBFS: wrong input, or the notes did not sound")
        return 1
    for i, (together, velocity) in enumerate(plan):
        seg = mono[int((0.5 + i * slot) * RATE):int((0.5 + (i + 1) * slot) * RATE)]
        step = RATE // 5                          # the level, every 200 ms
        print(f"{'+'.join(map(str, together))} v{velocity:<4} " + " ".join(
            f"{db(float(np.sqrt(np.mean(seg[at:at + step] ** 2)))):4.0f}"
            for at in range(0, len(seg) - step, step)))
        seg = seg[onset(seg, RATE):]
        for note in together:
            show(f"  at {note}", measure(seg, RATE, 440 * 2 ** ((note - 69) / 12)))
    return 0


def measure_file(args) -> int:
    for path in args.files:
        with wave.open(path, "rb") as w:
            rate, width, ch = w.getframerate(), w.getsampwidth(), w.getnchannels()
            raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.uint8)
        raw = raw.reshape(-1, width)
        pad = np.zeros((len(raw), 4 - width), np.uint8)
        ints = np.concatenate([pad, raw], axis=1).view("<i4").ravel() >> (8 * (4 - width))
        x = (ints.reshape(-1, ch).mean(axis=1) / 2 ** (8 * width - 1)).astype(np.float32)
        x = x[onset(x, rate):]
        show(Path(path).name, measure(x, rate))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="verb", required=True)
    p = sub.add_parser("play")
    p.add_argument("--socket", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--device", default=DEVICE)
    p.add_argument("--chord", action="store_true", help="strike all the notes together")
    p.add_argument("--sustain", action="store_true", help="hold the sustain pedal (CC 64) down")
    p.add_argument("--notes", type=lambda t: [int(n) for n in t.split(",")], default=NOTES,
                   help="wire note numbers, comma-separated; repeat one to test retriggering")
    p.add_argument("--velocities", type=lambda t: [int(n) for n in t.split(",")],
                   default=VELOCITIES)
    p.set_defaults(run=play)
    m = sub.add_parser("measure")
    m.add_argument("files", nargs="+")
    m.set_defaults(run=measure_file)
    args = ap.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
