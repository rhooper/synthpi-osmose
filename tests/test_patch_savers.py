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
from osmose.wire import haken
from osmose.wire.dump import Cell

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


PIECES = ["horizon", "reactor", "constellation"]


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


def test_the_horizon_has_a_SPREAD_of_stars(surface):
    """An `id: layer` (a built-in Item property) made every star's place NaN,
    with no warning and every other test green, 2026-12-03."""
    _, root = put_up(surface, "horizon")
    places, stack = set(), list(probe.find_all(root, "horizonStars"))
    while stack:
        item = stack.pop()
        if item.metaObject().className().startswith("QQuickRectangle"):
            places.add((round(item.x()), round(item.y())))
        stack.extend(item.childItems())
    assert len(places) > 100, f"only {len(places)} distinct star places"


def test_a_strike_raises_a_pillar(surface):
    _, root = put_up(surface, "horizon")
    before = len(visible_named(root, "horizonPillar"))
    surface.models.note_echo.struck.emit(60, 4, 0.9, True)
    run_for(0.1)
    assert len(visible_named(root, "horizonPillar")) == before + 1


def test_a_strike_fires_a_spike_and_writes_a_bar_of_the_phrase(surface):
    """The wings are the phrase: a bar a note, the newest lowest, longer the
    higher the key."""
    _, root = put_up(surface, "reactor")
    spikes = len(visible_named(root, "reactorSpike"))
    assert not visible_named(root, "reactorBar"), "nothing has been played"
    for key, octave in ((48, 3), (72, 5)):
        surface.models.note_echo.struck.emit(key, octave, 0.2, True)
    run_for(0.1)
    assert len(visible_named(root, "reactorSpike")) == spikes + 2
    low, high = sorted(visible_named(root, "reactorBar"), key=lambda b: b.y())
    assert (low.property("key"), high.property("key")) == (48, 72)
    assert high.property("len") > low.property("len") + 50


def test_the_reactor_comes_up_WITH_the_phrase_already_played(surface):
    from osmose.core.keyboard import Voice
    for at, note in enumerate((60, 64, 67)):
        surface.models.note_echo.set_voices(
            (Voice(channel=1, note=note, velocity=90, bend=0.0, pressure=0.5,
                   slide=0.0, started_at=at, velocity_known=True),), at)
    _, root = put_up(surface, "reactor")
    bars = sorted(visible_named(root, "reactorBar"), key=lambda b: b.y())
    assert [b.property("key") for b in bars][:3] == [60, 64, 67]


def test_the_hidden_note_drawings_REST_under_a_saver(surface):
    """Covered is not free: the glow and the names re-bound behind the piece
    at every poll, 2026-12-03."""
    from .surface import sample_voices
    surface.models.voices.set_voices(sample_voices())
    run_for(0.1)
    names = ("voiceGlow", "voiceNote")
    page = surface.window.contentItem()
    assert all(probe.find_all(page, n) for n in names), "nothing was drawn"
    put_up(surface, "reactor")
    assert not any(probe.find_all(page, n) for n in names)


def _three_links(touched):
    """Three links from two source rows; `touched` of them carry an axis."""
    V = haken.CellValue
    noise, osc = haken.MATRIX_ROWS.index("Noise"), haken.MATRIX_ROWS.index("OscFil1")
    values = [V.X, V.FORMULA_A, V.ONE][:touched] + [V.ONE] * (3 - touched)
    return {(noise, 20): Cell(value=values[0]), (osc, 21): Cell(value=values[1]),
            (osc, 30): Cell(value=values[2])}


def test_a_strike_launches_packets_from_touched_links(surface):
    surface.models.matrix.set_cells(_three_links(touched=2))
    _, root = put_up(surface, "constellation")
    assert visible_named(root, "constellationPacket") == []
    surface.models.note_echo.struck.emit(60, 4, 0.7, True)
    run_for(0.1)
    assert len(visible_named(root, "constellationPacket")) == 2


def test_an_all_constant_patch_launches_from_every_link(surface):
    surface.models.matrix.set_cells(_three_links(touched=0))
    _, root = put_up(surface, "constellation")
    surface.models.note_echo.struck.emit(60, 4, 0.7, True)
    run_for(0.1)
    assert len(visible_named(root, "constellationPacket")) == 3


# ── Final review fixes ───────────────────────────────────────────────────────

from pathlib import Path  # noqa: E402

QML = Path(__file__).resolve().parent.parent / "osmose/qt/qml/Osmose"


def test_the_patch_is_read_ONCE_per_piece_not_once_per_delegate():
    """Final review, Important 2: `Matrix.points` and `CurrentPreset.ribbon`
    are Python getters that rebuild and convert a whole list per read; read
    inside an 80-bar delegate that is 80 rebuilds per preset change, a hitch
    on the Pi. Each piece reads each ONCE, into a root property."""
    for name in ("HorizonSaver.qml", "ReactorSaver.qml", "ConstellationSaver.qml"):
        text = (QML / name).read_text()
        for getter in ("Matrix.points", "CurrentPreset.ribbon"):
            assert text.count(getter) <= 1, f"{name} reads {getter} {text.count(getter)} times"


def test_constellation_dots_never_solve_their_own_curve():
    """Final review, Important 3: a dot is two constant weights over its
    link's ends (`Curve`), never a call to `curve()` in a binding."""
    text = (QML / "ConstellationSaver.qml").read_text()
    delegates = text[text.index("// ── Chains"):text.index("// ── Stars")]
    assert "cs.curve(" not in delegates


@pytest.mark.parametrize("name, prop", [("horizon", "vpX"), ("reactor", "cx")])
def test_nothing_bright_is_PARKED_the_centre_drifts(surface, name, prop):
    """Final review: the horizon's glow line and vanishing point, and the
    reactor's heart, stood still for the whole dwell — and `--saver-order`
    can pin one piece for ever. Their centre drifts."""
    _, root = put_up(surface, name)
    first = root.property(prop)
    run_for(1.0)
    assert root.property(prop) != first, f"{name}'s {prop} never moves"
