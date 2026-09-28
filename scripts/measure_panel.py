#!/usr/bin/env python3
"""What the preset panel's 190px is actually spent on, on THIS machine.

    QT_QPA_PLATFORM=offscreen python3 scripts/measure_panel.py

The panel has no scrolling and every height in it is fixed, because the Pi
measures text differently from the Mac — so "will a taller tag chip fit" is a
question with two answers and neither of them can be reasoned out. This prints
both: run it here, run it over ssh on the Pi, and size the chips to whichever
machine has less room.

It measured v1's panel until 2026-08-02, which by then was the wrong one: the
two had diverged when the patch badge was widened, and the numbers were close
enough to be believed — v1 reports 183 of 190 on the Pi and the surface that
ships reports 185. `--v1` went with the rest of v1 at B7.

tests/test_preset_panel.py asserts the total. This says where it went.

Created 2026-07-30; pointed at v2 2026-08-02; v1 removed at B7.
"""

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# IMPORTED FOR ITS SIDE EFFECT, and without it this script measures nothing.
#
# shiboken picks the Python wrapper for a C++ object from the most derived type
# it has SEEN, so with `QQuickWindow` unimported `rootObjects()[0]` comes back
# as a plain `QWindow` — which has no `contentItem()` and no `childItems()`, so
# every lookup answers None and the script reports "the preset panel column is
# not in the tree". The QML loaded perfectly; the window is on screen; the item
# is in it.
#
# Under pytest something else in the suite has always imported it first, which
# is what makes this specific to scripts. `render_ui.py` carries the same
# import and the same reason.
from PySide6.QtQuick import QQuickWindow  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PANEL = 190          # Theme.macroHeight


def worst_case_tags() -> tuple[str, ...]:
    """Twelve codes, which is `CurrentPreset.TAG_SLOTS` and the most that fit.

    THE FULL ROW, not a typical one. A panel measured against a preset carrying
    four tags fits comfortably and says nothing about the one that carries
    twelve — and the twelfth chip at 28.5px against a 28px finger minimum is
    the tightest thing on the surface.
    """
    return ("CL", "BA", "BG", "DA", "WB", "OS", "DV", "PO", "SO", "AN",
            "WA", "SE")


def measure(column, grid, label: str) -> None:
    print(f"{label}")
    print(f"panel budget   : {PANEL}")
    for child in column.childItems():
        kind = child.metaObject().className().split("_")[0]
        print(f"  {kind:<12} {child.property('height'):6.1f}")
    print(f"  spacing x2   {column.property('spacing') * 2:6.1f}")
    print(f"column total   : {column.property('height'):.1f}")

    spare = PANEL - column.property("height")
    chips = [c for c in grid.childItems() if c.property("width")] if grid else []
    if chips:
        print(f"\ntag strip      : {len(chips)} chips of "
              f"{chips[0].property('width'):.1f} x "
              f"{chips[0].property('height'):.0f}")
    else:
        print("\ntag strip      : EMPTY — the fixture's preset carries no tags, "
              "so this measured a panel with no chips in it")
    print(f"SPARE          : {spare:.1f}px")
    if grid is not None:
        print(f"  -> a chip could be {grid.property('height') + spare:.0f}px tall")


def measure_v2() -> int:
    """The surface that ships."""
    import tempfile

    from osmose.params import loader

    # `tests/`, NOT `tests/v2/`. The suite moved at B7 when v1 was deleted and
    # this line did not, so the documented invocation has raised
    # `ModuleNotFoundError: No module named 'surface'` ever since — silently, in
    # the sense that nothing runs it. CLAUDE.md names this script as one of the
    # two things that report the preset panel's 190px budget, a budget with no
    # on-screen failure mode at all, so one of the two warnings was unavailable.
    #
    # IMPORTED AS A PACKAGE MODULE rather than by pushing the directory onto
    # `sys.path`: `tests/surface.py` does `from .surface import ...` internally
    # in its siblings, so a bare `import surface` gets a second, unrelated copy
    # of the module if anything else has already imported the package one.
    sys.path.insert(0, str(ROOT))
    from tests.surface import Surface, run_for

    param_map = loader.load()
    with tempfile.TemporaryDirectory() as tmp:
        built = Surface(param_map, Path(tmp))
        try:
            # THE WORST CASE, SET HERE. `Surface` seeds five tag codes so the
            # chips exist at all — see the trap about a fixture that leaves
            # them empty — but five is not what this script is asking about.
            built.models.current.set_identity(name="vintage wide bass",
                                              author="S.Gulluni",
                                              tags=worst_case_tags())
            run_for(0.1)   # POLISH, which settle() does not run — see the traps
            column = built.find("presetPanelColumn")
            if column is None:
                print("the preset panel column is not in the tree",
                      file=sys.stderr)
                return 2
            measure(column, built.find("tagGrid"), "the preset panel")
        finally:
            built.close()
    return 0



def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    return measure_v2()


if __name__ == "__main__":
    raise SystemExit(main())
