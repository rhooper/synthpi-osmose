#!/usr/bin/env python3
"""Measure what the voice underlay costs the glass tiles' legibility.

Usage:
    QT_QPA_PLATFORM=offscreen python3 scripts/measure_underlay_contrast.py

NO HARDWARE. Renders the EQ page twice — nothing sounding, then one
constructed WORST-CASE voice (full pressure: peak alpha 0.24, full 45px
spread, the colour rule's hottest orange) parked directly under the first
tile's caption — and reports:

  * the luminance LIFT the glow puts behind a clean patch of tile,
  * the caption's text/background contrast ratio, before and under the glow.

The numbers this script exists to police are LOAD-BEARING and written into
`VoiceUnderlay.qml`'s header: the control tiles are glass (`Theme.glass`,
alpha 0.55) precisely so the glow shows through them, so the underlay's
brightness and the tiles' text contrast are one coupled budget. The budget
was first measured 2026-08-03 against the slide-to-white colour rule; the
octave/orange rule replaced that rule THE SAME DAY, and orange at full
pressure is a different luminance from near-white at full slide — so the
worst case moved and had to be re-taken. Re-run this after touching
`Theme.voiceColour`, `voiceGlow.strength`, `voiceGlow.spread`, or
`Theme.glassAlpha`.

Method: text pixels are found in the IDLE grab (the caption's own hue is the
brightest thing in its strip), background is the strip's darkest quartile,
and contrast is WCAG's (L1 + 0.05) / (L2 + 0.05) on relative luminance.
Coarse, but the SAME coarse both sides of the comparison, which is what a
budget needs.

Created 2026-08-03.
"""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import os  # noqa: E402

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from osmose.core.keyboard import Voice  # noqa: E402
from osmose.params import loader  # noqa: E402


def luminance(r: float, g: float, b: float) -> float:
    """WCAG relative luminance from 0..1 sRGB channels."""
    def lin(v: float) -> float:
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(a: float, b: float) -> float:
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def grab(surface):
    image = surface.shell.window.grabWindow()
    width, height = image.width(), image.height()
    rows = []
    for y in range(height):
        row = []
        for x in range(width):
            c = image.pixelColor(x, y)
            row.append((c.redF(), c.greenF(), c.blueF()))
        rows.append(row)
    return rows


def main() -> int:
    from tests.surface import Surface, run_for

    param_map = loader.load()
    with tempfile.TemporaryDirectory() as tmp:
        surface = Surface(param_map, Path(tmp))
        surface.models.view.go("eq")
        run_for(0.05)

        # The first tile's caption strip, read off the live tree so the
        # numbers survive a relayout: the strip is the caption's own rect.
        from osmose.qt import probe

        window = surface.shell.window
        captions = [item for item in probe._walk(window)
                    if item.metaObject().className().startswith("QQuickText")
                    and item.property("text") == "Tilt"
                    and item.isVisible()]
        assert captions, "the EQ page stopped captioning its first tile 'Tilt'"
        caption = captions[0]
        scene = caption.mapToScene(caption.boundingRect().topLeft())
        cx = scene.x() + caption.width() / 2
        x0, x1 = int(scene.x()) - 4, int(scene.x() + caption.width()) + 4
        y0, y1 = int(scene.y()) - 2, int(scene.y() + caption.height()) + 2

        # Nothing sounding.
        surface.models.voices.set_voices(())
        run_for(0.05)
        idle = grab(surface)

        # The worst case: full pressure — peak alpha, full spread, hottest
        # orange — parked so the glow's centre is the caption's centre. The
        # pitch is derived from the underlay's own mapping (x = t * width),
        # off the model's OWN bounds, and the fraction goes through `bend`
        # in its real unit: -1..1 of the ±48 st range. The first draft
        # passed the fraction raw and put the voice nine semitones off,
        # which measured a glow parked over nothing and read as "no cost".
        from osmose.core.keyboard import BEND_RANGE_SEMITONES
        from osmose.qt.models.voices import Voices

        span = Voices.PITCH_HI - Voices.PITCH_LO
        pitch = Voices.PITCH_LO + span * (cx / window.width())
        surface.models.voices.set_voices((
            Voice(channel=1, note=round(pitch), velocity=127,
                  bend=(pitch - round(pitch)) / BEND_RANGE_SEMITONES,
                  pressure=1.0, slide=0.0, started_at=0.0,
                  velocity_known=True),))
        run_for(0.05)
        lit = grab(surface)

        # Text pixels: the top 2% of the strip's IDLE luminance — the glyph
        # cores, which are far fewer pixels than the caption item's own
        # bounding box (the first draft took the top quartile and measured
        # mostly background against background, 1.00:1 either side).
        # Background: the darkest quartile. The same masks index both grabs.
        strip = [(x, y) for y in range(y0, y1) for x in range(x0, x1)]
        lums_idle = {(x, y): luminance(*idle[y][x]) for x, y in strip}
        ranked = sorted(strip, key=lums_idle.get)
        text_px = ranked[-max(8, len(ranked) // 50):]
        back_px = ranked[:len(ranked) // 4]

        def median(values):
            values = sorted(values)
            return values[len(values) // 2]

        text_idle = median([lums_idle[p] for p in text_px])
        back_idle = median([lums_idle[p] for p in back_px])
        text_lit = median([luminance(*lit[p[1]][p[0]]) for p in text_px])
        back_lit = median([luminance(*lit[p[1]][p[0]]) for p in back_px])
        assert text_idle > back_idle * 2, \
            "the strip found no glyphs — the caption moved or went dim"

        # Two lifts, and they are different claims. THROUGH THE GLASS: the
        # biggest move on a tile pixel (the strip's background mask), which
        # is what sits behind text and pays (1 - glassAlpha) of the glow.
        # ON BARE CHASSIS: the biggest move anywhere in the band, which
        # includes the seams between tiles where the glow is uncut — always
        # the larger number, and never behind anything anybody reads.
        tile_lift = max(luminance(*lit[p[1]][p[0]]) - lums_idle[p]
                        for p in back_px)
        band = range(max(0, y0 - 30), min(window.height(), y1 + 60))
        chassis_lift = max(luminance(*lit[y][x]) - luminance(*idle[y][x])
                           for y in band for x in range(x0 - 40, x1 + 40))

        print(f"caption 'Tilt' strip x {x0}..{x1} y {y0}..{y1}, "
              f"glow centred at x {cx:.0f} (pitch {pitch:.1f})")
        print(f"idle:  text L {text_idle:.4f}  back L {back_idle:.4f}  "
              f"contrast {contrast(text_idle, back_idle):.2f}:1")
        print(f"worst: text L {text_lit:.4f}  back L {back_lit:.4f}  "
              f"contrast {contrast(text_lit, back_lit):.2f}:1")
        print(f"lift through the glass, max on a tile pixel:  +{tile_lift:.4f}")
        print(f"lift on bare chassis, max in the glow column: +{chassis_lift:.4f}")
        surface.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
