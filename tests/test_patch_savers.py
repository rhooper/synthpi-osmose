"""The three patch-and-playing screensaver pieces — horizon, reactor,
constellation. Design: docs/superpowers/specs/2026-12-01-patch-savers-design.md.

Every piece's LIT and MOVING checks are `test_screensaver.py`'s
`test_EVERY_piece_DRAWS_and_KEEPS_MOVING`, which walks every name the QML
declares — a piece added there is covered there. What lives here is what that
walk cannot see: an empty patch, a strike, a preset change under a running
piece, and the Rectangle budget.
"""

import pytest

from osmose.qt import probe

from .surface import Surface, run_for, sample_cells
from .test_screensaver import _as_list

#: spec §8: each piece at most ~1,500 Rectangles.
BUDGET = 1500


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def put_up(surface, name):
    """The saver showing `name`, and that piece's root item."""
    surface.models.device.set_idle_state("saver")
    saver = surface.find("screensaver")
    saver.setProperty("index", _as_list(saver.property("names")).index(name))
    run_for(0.1)
    root = probe.find(saver, "saver" + name.capitalize())
    assert root is not None, f"the {name} piece did not load"
    return saver, root


def visible_named(root, name):
    return [item for item in probe.find_all(root, name) if item.isVisible()]


def rectangles(root):
    count, stack = 0, [root]
    while stack:
        item = stack.pop()
        if item.metaObject().className().startswith("QQuickRectangle"):
            count += 1
        stack.extend(item.childItems())
    return count


PIECES = ["horizon"]


@pytest.mark.parametrize("name", PIECES)
def test_each_patch_piece_renders_with_NO_patch_and_NO_history(surface, name):
    """Fresh boot, no instrument: an empty matrix, an empty ribbon, nothing
    played. Still moving (the EVERY_piece walk), and not one QML warning."""
    surface.models.matrix.set_cells({})
    surface.models.current.set_ribbon([])
    put_up(surface, name)
    run_for(0.3)
    surface.assert_quiet()


@pytest.mark.parametrize("name", PIECES)
def test_the_piece_stays_under_budget(surface, name):
    surface.models.matrix.set_cells(sample_cells())
    _, root = put_up(surface, name)
    assert rectangles(root) <= BUDGET


@pytest.mark.parametrize("name", PIECES)
def test_a_preset_change_under_a_live_piece_is_quiet(surface, name):
    surface.models.matrix.set_cells(sample_cells())
    put_up(surface, name)
    surface.models.note_echo.live = True
    surface.models.note_echo.struck.emit(60, 4, 0.9, True)
    run_for(0.1)
    surface.models.matrix.set_cells({})
    surface.models.current.set_ribbon([])
    run_for(0.1)
    surface.models.matrix.set_cells(sample_cells())
    run_for(0.1)
    surface.assert_quiet()


def test_a_strike_raises_a_pillar(surface):
    _, root = put_up(surface, "horizon")
    before = len(visible_named(root, "horizonPillar"))
    surface.models.note_echo.struck.emit(60, 4, 0.9, True)
    run_for(0.1)
    assert len(visible_named(root, "horizonPillar")) == before + 1
