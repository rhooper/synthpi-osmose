"""A dial's two tap gestures, beside its drag.

A single tap on the RING — the band between the hub and the rim — sets the
value to the angle tapped; a double tap anywhere on the cap puts the control
back where the loaded preset had it. Driven with real presses, at every
rotation the surface supports, because the angle is taken off a position and
a position read in the wrong frame is a quarter turn out and still plausible.
"""

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from osmose.qt.models.params import PageModel

from .surface import Surface
from .test_controls import a_macro_knob, controls_of, drag_on


@pytest.fixture(params=[0, 90, 180, 270])
def surface(request, param_map, tmp_path):
    built = Surface(param_map, tmp_path, rotation=request.param)
    built.turned = request.param
    # What the engine says once a preset has stated its values; without it
    # no dial has a home and a double tap is ignored (asserted below).
    built.models.params.set_homes({f"macro_{n}": 3000 for n in range(1, 7)})
    built.settle()
    yield built
    built.close()


def taps_of(knob):
    return next(c for c in knob.childItems() if c.objectName() == "knobValue")


def tap(surface, knob, angle=None, radius=0.8, times=1):
    """Tap the cap `radius` of the way out, `angle` degrees clockwise from
    twelve o'clock AS THE PANEL IS SEEN; None is dead centre, on the hub."""
    import math
    area = taps_of(knob)
    r = area.width() / 2
    x, y = r, r
    if angle is not None:
        x += radius * r * math.sin(math.radians(angle))
        y -= radius * r * math.cos(math.radians(angle))
    at = area.mapToScene(QPointF(x, y))
    point = QPoint(round(at.x()), round(at.y()))
    # TWO `mouseClick`s ARE NEVER A DOUBLE: QTest pushes its own clock past
    # the double-click interval after every release, on purpose.
    click = QTest.mouseDClick if times == 2 else QTest.mouseClick
    click(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()


def span(knob):
    return knob.property("hi") - knob.property("lo")


@pytest.mark.parametrize("angle, fraction", [(-135, 0.0), (-90, 1 / 6), (0, 0.5),
                                             (90, 5 / 6), (135, 1.0)])
def test_a_tap_on_the_ring_sets_the_value_at_that_angle(surface, angle, fraction):
    knob = a_macro_knob(surface)
    sent = []
    knob.moved.connect(sent.append)

    tap(surface, knob, angle)

    want = knob.property("lo") + fraction * span(knob)
    # A pixel of rounding at 0.8 of a 58px radius is about a degree and a
    # quarter, which is 1/216 of the sweep.
    assert abs(knob.property("value") - want) <= span(knob) / 100, (
        f"a tap at {angle} degrees left the dial on {knob.property('value')}, "
        f"not near {want:.0f}")
    assert sent and sent[-1] == knob.property("value"), "the tap moved nothing on the wire"
    surface.assert_quiet()


def test_the_gap_at_the_bottom_belongs_to_the_nearer_end(surface):
    knob = a_macro_knob(surface)
    tap(surface, knob, 170)
    assert knob.property("value") == knob.property("hi")
    tap(surface, knob, -170)
    assert knob.property("value") == knob.property("lo")


def test_a_tap_on_the_hub_sets_nothing(surface):
    knob = a_macro_knob(surface)
    tap(surface, knob, 90)
    before = knob.property("value")
    sent = []
    knob.moved.connect(sent.append)

    tap(surface, knob)

    assert knob.property("value") == before and not sent


def test_a_double_tap_restores_the_default_from_anywhere_on_the_cap(surface):
    knob = a_macro_knob(surface)
    home = knob.property("home")
    assert knob.property("lo") <= home <= knob.property("hi"), (
        "the macro's row carries no default; `Row.home` is not reaching the dial")
    for where in (None, 135):
        tap(surface, knob, -135)
        assert knob.property("value") != home

        tap(surface, knob, where, times=2)

        assert knob.property("value") == home, (
            f"a double tap at {where} left the dial on {knob.property('value')}")


def test_the_model_hears_the_tap(surface):
    """The dial's own `value` is the drawing; the model is what is sent."""
    model = surface.models.params.pageModel(surface.models.params.macroPage)
    knob = controls_of(surface, "KnobDial")[0]
    tap(surface, knob, 135)
    assert model.data(model.index(0, 0), PageModel.Value) == knob.property("hi")
    tap(surface, knob, None, times=2)
    assert model.data(model.index(0, 0), PageModel.Value) == \
        model.data(model.index(0, 0), PageModel.Home)


def test_a_drag_is_not_a_tap(surface):
    """Travel past the drag threshold cancels the tap: the value moves by the
    travel, a third of the cap, and is not thrown to an end or to the angle
    the finger came up on."""
    knob = a_macro_knob(surface)
    tap(surface, knob, 0)
    middle = knob.property("value")
    up = {0: (0, -40), 90: (40, 0), 180: (0, 40), 270: (-40, 0)}[surface.turned]
    drag_on(surface, knob, *up)
    assert span(knob) / 5 < knob.property("value") - middle < span(knob) / 2
