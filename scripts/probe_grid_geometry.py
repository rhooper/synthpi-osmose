#!/usr/bin/env python3
# probe_grid_geometry.py — where every matrixCell actually IS, in scene
# coordinates, against the Flickable's clip rectangle.
#
# Written 2026-08-03 to settle a finding of the 2026-08-03 test-suite audit
# (`docs/TEST_AUDIT-2026-08-03.md`, removed 2026-08-04 — `git log
# --diff-filter=D --name-only -- docs/` retrieves it): the fixed press sweep
# reports 20 matrixCells at one y with handler.pressed=False. This measures,
# offscreen and with no hardware, whether those cells sit below the grid's
# fold — present in the scene graph, clipped, and therefore unhittable —
# or whether something else is eating the press.
#
# WHAT ITS FIRST RUN FOUND, before the Modal clamp was fixed:
#
#   grid at y=121, height 186, contentHeight 224, contentY 0, clip True
#   GRID state: 8 rows, overflow 1 — rows at y 289 and 317 OUTSIDE THE CLIP
#   PICK state: 8 palette rows              — the same two, OUTSIDE THE CLIP
#
# 186, not the budgeted 196: `Modal.qml` clamped the patch detail's requested
# 392 to `height - Theme.gap * 2` = 382, so every number in the documented
# budget chain (392 → 376 content → 316 band → 196 grid) was 10px short on
# screen and the seventh row — the one the 2026-08-03 redesign paid for — was
# clipped to 18 of its 28px. The sweep's "inert" cells were rows below the
# fold: reachable by flicking, unhittable at their unscrolled position.
#
# Usage:  QT_QPA_PLATFORM=offscreen python3 scripts/probe_grid_geometry.py

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPointF

from osmose.params import loader
from osmose.qt import probe
from tests.surface import Surface, descend, run_for


def scene(item):
    p = item.mapToScene(QPointF(0, 0))
    return (round(p.x()), round(p.y()))


def report(band, grid, tag):
    _gx, gy = scene(grid)
    top, bottom = gy, gy + grid.height()
    cells = descend(band, lambda it: it.objectName() == "matrixCell")
    rows: dict[int, list] = {}
    for c in cells:
        rows.setdefault(scene(c)[1], []).append(c)
    for y in sorted(rows):
        c0 = rows[y][0]
        inside = top <= y and y + c0.height() <= bottom
        print(f"  {tag} y={y:4d} n={len(rows[y]):2d} "
              f"visible={c0.isVisible()} opacity={c0.property('opacity')} "
              f"{'inside clip' if inside else '** OUTSIDE THE CLIP **'}")


def main():
    surface = Surface(loader.load(), Path(tempfile.mkdtemp()))
    try:
        surface.models.view.page = "points"
        run_for(0.1)
        # `surface.matrix_window`, not `surface.window` — the matrix editor
        # is its own top-level window since 2026-08-07.
        band = probe.named(surface.matrix_window, "detailPointsBand")
        grid = probe.named(surface.matrix_window, "matrixGrid")
        matrix = surface.models.matrix

        _gx, gy = scene(grid)
        print(f"grid at y={gy}, height {grid.height():.0f}, "
              f"contentHeight {grid.property('contentHeight'):.0f}, "
              f"contentY {grid.property('contentY'):.0f}, "
              f"clip {grid.property('clip')}")
        print(f"GRID state: {len(matrix.grid['rows'])} rows, "
              f"overflow {matrix.grid['overflow']}")
        report(band, grid, "grid")

        matrix.select(13, 13)
        matrix.beginPick()
        run_for(0.05)
        print(f"PICK state: {len(matrix.palette)} palette rows, sizes "
              f"{[len(r['cells']) for r in matrix.palette]}")
        print(f"  contentHeight now {grid.property('contentHeight'):.0f}, "
              f"contentY {grid.property('contentY'):.0f}")
        report(band, grid, "pick")
    finally:
        surface.close()


if __name__ == "__main__":
    main()
