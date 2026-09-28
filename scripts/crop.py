#!/usr/bin/env python3
"""Crop and enlarge a region of a rendered surface, so it can be LOOKED at.

    python3 scripts/crop.py /tmp/osmose-ui/surface-fx.png 0 0 620 52
    python3 scripts/crop.py surface-fx.png 0 0 620 52 --out /tmp/hdr.png

Arguments are `left top width height` in the 1280x400 surface's own
coordinates, which is how every measurement in the design docs is written.
The output is scaled up so 1px of panel is legible.

macOS `sips` will do this too, but its `--cropOffset` is measured from the
CENTRE of the image and reads exactly like a top-left origin, so a crop of
(0, 0) silently returns the middle of the picture. That cost twenty minutes
once; this is four lines and unambiguous.

Created 2026-07-30.
"""

import argparse
from pathlib import Path

from PIL import Image

DEFAULT_DIR = Path("/tmp/osmose-ui")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("image", type=Path)
    parser.add_argument("left", type=int)
    parser.add_argument("top", type=int)
    parser.add_argument("width", type=int)
    parser.add_argument("height", type=int)
    parser.add_argument("--out", type=Path, default=Path("/tmp/osmose-crop.png"))
    parser.add_argument("--scale", type=float, default=0.0,
                        help="default: whatever makes the result ~1100px wide")
    args = parser.parse_args()

    path = args.image if args.image.exists() else DEFAULT_DIR / args.image.name
    image = Image.open(path)
    box = image.crop((args.left, args.top,
                      args.left + args.width, args.top + args.height))
    scale = args.scale or max(1.0, 1100 / max(1, box.width))
    box = box.resize((int(box.width * scale), int(box.height * scale)),
                     Image.NEAREST)
    box.save(args.out)
    print(f"{args.out}  {box.width}x{box.height}  (x{scale:.1f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
