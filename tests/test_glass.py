################################################################################
# test_glass.py — the control tiles the voice underlay glows through.
#
# The owner's ask of 2026-08-03: the squares around the knobs go translucent so
# the background animation shows. That spent the underlay's structural
# legibility guarantee (every control on an opaque well), so what this file
# pins is the shape of what replaced it:
#
#   * EVERY TILE ON BOTH ROWS IS GLASS, at `Theme.glassAlpha` exactly. One
#     opaque tile in a row would read as a fault — a glow stopping dead at
#     one control's edge — and nothing else would fail.
#   * THE COMPENSATION IS REAL: at rest a glass tile composes over the bare
#     chassis to the same pixel the opaque wash gave, proven on a GRAB rather
#     than on the arithmetic, because the arithmetic being right says nothing
#     about what is actually stacked behind the tile (an opaque rectangle
#     snuck between shell and tile would break the compensation invisibly).
#   * A PRESS DOES NOT GO OPAQUE. `Theme.pressed()` returns an opaque colour
#     — the documented trap — so the scale runs it THROUGH `Theme.glass`.
#     Asserted on the held state's alpha, which is exactly the byte the trap
#     would flip to 1.0.
#
# `widget: fader` ships nowhere, so ValueWell's tile cannot be asserted on a
# live page; it carries the identical binding and the identical objectName,
# and the day a fader ships the sweep below picks it up unasked.
################################################################################

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtGui import QImage

from osmose.qt import probe

from .surface import Surface, run_for

GLASS_ALPHA = 0.55      # Theme.glassAlpha — compared, not merely quoted
CHASSIS = (0x09, 0x07, 0x05)   # Theme.chassis


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    built.models.view.go("eq")
    run_for(0.05)
    yield built
    built.close()


TILE_NAMES = ("knobTile", "wellTile", "scaleTile", "toggleTile")


def tiles(surface):
    """Every glass tile on screen, whatever form it is under.

    Four names rather than one because the probe registry requires a name
    to be declared in exactly one file — so the sweep is over the union, and
    a fifth form's tile has to be added here as well as to the registry.
    """
    return [tile
            for name in TILE_NAMES
            for tile in probe.find_all(surface.window, name)]


def test_every_tile_on_both_rows_is_glass(surface):
    """Six macro knobs and the EQ page's detail row, every tile at the one
    alpha. A floor rather than an exact count, so a page with more controls
    fails nothing — and a sweep rather than a list, so a fourth form gaining
    a tile is covered unasked."""
    found = tiles(surface)
    assert len(found) >= 8, "the sweep stopped finding tiles"
    for tile in found:
        colour = tile.property("color")
        assert abs(colour.alphaF() - GLASS_ALPHA) < 0.01, (
            f"a tile is not glass: alpha {colour.alphaF()}")


def test_a_scale_under_a_finger_stays_glass(surface):
    """`Theme.pressed()` returns an OPAQUE colour — the trap list's own words
    — so a scale tile assigned it raw would jump solid under a finger and
    hide the glow for exactly the moment somebody is touching the panel.
    The held colour must shift (the press must still be visible) while the
    alpha holds."""
    surface.models.view.go("playing")     # voice_priority — a live ScaleSelect
                                           # (mono_switch is a ToggleSquare
                                           # since the 2026-08-06 merge)
    surface.settle()
    scale = next(t for t in tiles(surface)
                 if t.parent()
                 and "ScaleSelect" in t.parent().metaObject().className())
    resting = scale.property("color")
    scale.parent().setProperty("held", True)
    surface.settle()
    held = scale.property("color")
    assert abs(held.alphaF() - GLASS_ALPHA) < 0.01, (
        "the press went opaque — Theme.pressed must run THROUGH Theme.glass")
    assert held.rgb() != resting.rgb(), "the press stopped being visible"
    scale.parent().setProperty("held", False)
    surface.assert_quiet()


def test_at_rest_the_glass_composes_to_the_pixel_the_opaque_tile_gave(surface):
    """The compensation: glass.rgb x a + chassis.rgb x (1 - a) must be what
    lands on screen where nothing sounds. Proven on a grab of the window with
    the voices CLEARED — a bright voice behind the sampled tile would fail
    this correctly, because then the tile genuinely does not render at its
    resting colour. Off by more than rounding means either the arithmetic
    or the stacking is wrong: an opaque layer between shell and tile passes
    every property read and fails only pixels."""
    surface.models.voices.set_voices(())
    surface.settle()
    image = surface.window.grabWindow().convertToFormat(QImage.Format_RGB32)
    assert not image.isNull()

    tile = tiles(surface)[0]
    colour = tile.property("color")
    a = colour.alphaF()
    # (6, height - 45): the bottom-left band every control on this surface
    # deliberately leaves clear (AppShell's build-stamp note), high enough to
    # miss the stamp itself if the walk hands back the detail row's first tile.
    scene = tile.mapToScene(QPointF(6, tile.property("height") - 45))
    pixel = image.pixelColor(int(scene.x()), int(scene.y()))
    for got, glass, chassis in (
        (pixel.red(), colour.red(), CHASSIS[0]),
        (pixel.green(), colour.green(), CHASSIS[1]),
        (pixel.blue(), colour.blue(), CHASSIS[2]),
    ):
        expected = glass * a + chassis * (1 - a)
        assert abs(got - expected) <= 2, (
            f"glass did not compose over bare chassis: got {got}, "
            f"expected {expected:.1f}")
    surface.assert_quiet()
