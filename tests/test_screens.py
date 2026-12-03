"""The four screens — the display and three visualizers, a swipe apart.

Driven with REAL TOUCHES through the window, at the panel's own rotation as
well as none: what is under test is who gets the gesture, and a signal emitted
by hand answers nothing about that.
"""

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from osmose.qt import probe
from osmose.qt.models.viewstate import VISUALIZERS

from .surface import Surface, descend, run_for
from .test_screensaver import _as_list


@pytest.fixture(params=[0, 270])
def surface(request, param_map, tmp_path):
    built = Surface(param_map, tmp_path, rotation=request.param)
    yield built
    built.close()


_devices = []


def drag(surface, item, start, by, steps=12):
    """One finger: down at `start` in `item`, along `by`, and up."""
    if not _devices:
        _devices.append(QTest.createTouchDevice())

    def at(fraction):
        point = item.mapToScene(QPointF(start[0] + by[0] * fraction,
                                        start[1] + by[1] * fraction))
        return QPoint(round(point.x()), round(point.y()))

    window, device = surface.window, _devices[0]
    QTest.touchEvent(window, device).press(1, at(0), window).commit()
    for step in range(1, steps + 1):
        run_for(0.004)
        QTest.touchEvent(window, device).move(1, at(step / steps),
                                              window).commit()
    run_for(0.004)
    QTest.touchEvent(window, device).release(1, at(1), window).commit()
    run_for(0.05)


def swipe(surface, dx, dy=0):
    """Across the preset panel, or wherever that is under a visualizer."""
    shell = probe.named(surface.window, "appShell")
    drag(surface, shell, (300 if dx < 0 else 100, 150), (dx, dy))


def showing(surface):
    saver = probe.named(surface.window, "screensaver")
    if not saver.property("active"):
        return ""
    return _as_list(saver.property("names"))[saver.property("index")]


def test_swiping_LEFT_walks_every_screen_and_comes_round(surface):
    for name in VISUALIZERS:
        swipe(surface, -200)
        assert showing(surface) == name
        assert surface.models.device.saverLive, \
            "a visualizer must answer the notes being played"
        assert probe.find(surface.window, "saver" + name.capitalize())
    swipe(surface, -200)
    assert showing(surface) == ""
    assert surface.models.device.idleState == "awake"
    assert not surface.models.view.modal
    surface.assert_quiet()


def test_swiping_RIGHT_walks_them_the_other_way(surface):
    for name in reversed(VISUALIZERS):
        swipe(surface, 200)
        assert showing(surface) == name
    swipe(surface, 200)
    assert showing(surface) == ""


def test_a_tap_on_a_visualizer_returns_to_the_DISPLAY(surface):
    """Not to the SYSTEM picker, which is where a piece picked there goes."""
    swipe(surface, -200)
    swipe(surface, 0)
    assert showing(surface) == ""
    assert surface.models.view.screen == 0
    assert not surface.models.view.infoOpen


def test_a_short_or_a_STEEP_drag_turns_nothing(surface):
    swipe(surface, -80)
    swipe(surface, -130, 100)
    assert showing(surface) == ""


def test_a_drag_that_starts_on_a_KNOB_is_the_knob_s(surface):
    """Sideways on a knob is its gain rail. A swipe there would put a
    visualizer over the control somebody is in the middle of setting."""
    bay = probe.named(surface.window, "macroBay")
    knobs = descend(bay, lambda i: i.metaObject().className()
                    .startswith("KnobDial"))
    assert knobs, "no knob to drag"
    knob = knobs[-1]
    drag(surface, knob, (knob.width() / 2, knob.height() / 2), (-250, 5))
    assert abs(knob.property("pull")) > 200, "the knob never got the drag"
    assert surface.models.view.screen == 0
    assert showing(surface) == ""


def test_the_browser_and_a_modal_do_not_swipe(surface):
    surface.models.view.go("presets")
    swipe(surface, -200)
    assert surface.models.view.screen == 0
    surface.models.view.dismissBrowser()
    surface.models.view.scanOpen = True
    run_for(0.05)
    swipe(surface, -200)
    assert surface.models.view.screen == 0


def test_a_visualizer_leaves_nothing_under_it_LIVE(surface):
    from .test_modals import reachable, under
    surface.models.view.screen = 1
    run_for(0.05)
    zone = probe.named(surface.window, "visualizerSwipe")
    assert not [i for i, _h in reachable(surface) if not under(zone, i)]


def test_a_visualizer_stays_up_through_PLAYING_and_the_dwell(surface):
    surface.models.view.screen = 2
    saver = probe.named(surface.window, "screensaver")
    saver.setProperty("fadeMs", 20)
    saver.setProperty("dwell", 1)
    played = surface.shell.idle._read_source()
    surface.shell.idle._activity_source = lambda: played + 5
    surface.shell.idle.pump()
    run_for(1.3)
    assert showing(surface) == VISUALIZERS[1]


def test_any_other_wake_puts_the_display_back(surface):
    """A USB key, or `saver.stop` on the control socket."""
    surface.models.view.screen = 2
    QTest.keyClick(surface.window, Qt.Key_A)
    run_for(0.05)
    assert surface.models.view.screen == 0
    assert not surface.models.view.infoOpen

    surface.models.view.screen = 2
    surface.shell.idle.wake()
    assert surface.models.view.screen == 0


def test_shutting_everything_on_top_shuts_a_visualizer_but_wakes_no_SAVER(
        surface):
    view = surface.models.view
    view.screen = 1
    view.dismissModals()
    assert (view.screen, surface.models.device.idleState) == (0, "awake")

    surface.shell.idle.sleep_now()
    view.dismissModals()
    assert surface.models.device.idleState == "saver"


def test_the_visualizers_are_pieces_the_saver_HAS(surface):
    names = _as_list(probe.named(surface.window, "screensaver")
                     .property("names"))
    assert set(VISUALIZERS) <= set(names)
