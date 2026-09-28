################################################################################
# test_remote_badge.py — REMOTE, on a live surface, in the lane it shares.
#
# The badge is the fault flash's twin and inherits its whole hazard: it is
# `visible: opacity > 0`, so a fixture that never lights it leaves a control
# the press sweep walks straight past. That is the tag-chip trap — a sweep only
# covers what the fixture populates — and this file is the answer, the same way
# `render_ui.py --fault` is the answer for the flash.
#
# ─── FOUR THINGS WANT ONE SLOT, AND ORDER IS THE WHOLE DESIGN ────────────────
#
# One slot beside the wordmark is what keeps PRESETS from sliding sideways
# every time the device draws breath, so a third claimant had to be RANKED
# rather than placed. The order is by what a person can act on:
#
#   FAULT    an event that never comes back if it is missed          4 s
#   SCAN     a twenty-minute operation with a moving number
#   REMOTE   a state that will still be true in twenty minutes
#   READING  ~1.4 s, recurring, and it comes back by itself
#
# ─── AND IT MUST NOT EXPIRE ──────────────────────────────────────────────────
#
# `Log.flashText` clears after FLASH_S = 4 s because a fault is an EVENT. This
# reports a STATE, and a state indicator that times out is a lie the moment it
# does — the remote client is still holding the instrument at second five.
################################################################################

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from osmose.qt.models.eventlog import FLASH_S

from .surface import Surface

#: A fingertip. The badge carries a TapHandler, so it is a control.
MIN_TARGET = 28


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def hold(surface, mode: str, client: str = "osmosectl 2.6.1") -> None:
    """Claim the instrument the way `qt/control.py` does — through the model's
    one setter, because that is the only door the server has either."""
    surface.models.remote.set_state(
        mode=mode, clients=[{"client": client, "peer": "unix",
                             "instrument": mode, "since": 1234.0}],
        socket="/run/osmose/osmose.ctl", tcp="")
    surface.settle()


def badge(surface):
    return surface.named("remoteSlot")


# ── What it says ──────────────────────────────────────────────────────────────


def test_the_resting_panel_wears_NO_badge(surface):
    """`share` is the default and the no-op — a client that says nothing about
    the instrument changes nothing about it, so nothing is marked."""
    assert badge(surface).property("opacity") == 0
    assert not badge(surface).isVisible()
    surface.assert_quiet()


def test_share_is_NOT_marked_even_with_a_client_attached(surface):
    """Marking it would train the eye to ignore the badge, which is the
    failure mode of every indicator that is usually on."""
    hold(surface, "share")
    assert surface.models.remote.count == 1, "the fixture did not attach one"
    assert badge(surface).property("opacity") == 0
    surface.assert_quiet()


@pytest.mark.parametrize("mode,text", [("yield", "REMOTE"),
                                       ("offline", "REMOTE · OFFLINE")])
def test_yield_and_offline_are_both_drawn_and_say_which(surface, mode, text):
    hold(surface, mode)
    assert badge(surface).isVisible()
    assert surface.named("remoteBadgeText").property("text") == text
    surface.assert_quiet()


def test_the_badge_is_not_the_ALERT_colour(surface):
    """A fault is WRONG and this is merely TRUE. Sharing the alert red would
    make a remote session read as a failure at a glance across a room, which
    is the only distance this badge is ever read at."""
    hold(surface, "yield")
    theme = surface.named("remoteSlot").property("accent")
    fault = surface.named("faultFlashText").property("color")
    assert theme != fault
    surface.assert_quiet()


# ── The lane it shares ────────────────────────────────────────────────────────


def test_the_badge_takes_the_lane_from_READING(surface):
    """READING is up for ~1.4 s at a time and recurs; a state indicator
    interrupted by a transient one is a state indicator nobody trusts."""
    surface.models.device.set_syncing(True)
    surface.settle()
    assert surface.named("activitySlot").isVisible()

    hold(surface, "yield")
    assert badge(surface).isVisible()
    assert not surface.named("activitySlot").isVisible()
    surface.assert_quiet()


def test_a_SCAN_takes_the_lane_back(surface):
    """Twenty minutes with a moving number, against a word that will still be
    true at the end of it. A countdown replaced by a steady word for the whole
    of a scan would read as a panel that had stopped."""
    hold(surface, "offline")
    surface.models.device.set_scan(running=True, mode="unscanned", done=137,
                                   total=412, found=118, eta=551, name="abyss")
    surface.settle()
    assert not badge(surface).isVisible()
    assert surface.named("activitySlot").isVisible()
    assert "137" in surface.named("activityText").property("text")
    surface.assert_quiet()


def test_a_FAULT_outranks_even_the_badge(surface):
    """An event that never comes back if it is missed, against a state that
    is still there four seconds later."""
    hold(surface, "offline")
    assert badge(surface).isVisible()

    surface.models.log.poll(0.0)
    _arm_a_fault(surface)
    assert surface.named("faultSlot").isVisible()
    assert not badge(surface).isVisible()

    # ...AND THE BADGE COMES BACK. That is the half that makes the ranking
    # safe: the flash is the only one of the four that expires, so every
    # other claimant returns by itself.
    surface.models.log.poll(FLASH_S + 1.0)
    surface.settle()
    assert not surface.named("faultSlot").isVisible()
    assert badge(surface).isVisible()


def _arm_a_fault(surface) -> None:
    from osmose import log as applog

    applog.logger("qml").warning("something threw", extra={"fault": True})
    surface.models.log.poll(0.0)
    surface.settle()


def test_the_badge_does_NOT_expire(surface):
    """Unlike the flash beside it. Polled well past `FLASH_S`, because that is
    the one number in this lane that makes anything go away."""
    hold(surface, "yield")
    for tick in range(int(FLASH_S) + 4):
        surface.models.log.poll(float(tick))
        surface.settle()
    assert badge(surface).isVisible()
    assert surface.named("remoteBadgeText").property("text") == "REMOTE"
    surface.assert_quiet()


# ── The target ────────────────────────────────────────────────────────────────


def test_the_badge_is_big_enough_for_a_finger(surface):
    hold(surface, "yield")
    item = badge(surface)
    assert item.height() >= MIN_TARGET
    assert item.width() >= MIN_TARGET
    surface.assert_quiet()


def test_the_badge_never_reaches_the_tempo(surface):
    """The same hard ceiling the other two claimants have, and for the same
    reason: this lane ends where the tempo begins, and an overlap is INVISIBLE
    where an elided message is merely short."""
    hold(surface, "offline")
    item, tempo = badge(surface), surface.named("tempoButton")
    right = item.mapToScene(QPointF(item.width(), 0)).x()
    assert right <= tempo.mapToScene(QPointF(0, 0)).x()
    surface.assert_quiet()


def test_the_badge_reacts_to_being_pressed(surface):
    """There is no cursor and no hover on this panel, so the press highlight
    is the ONLY confirmation a tap landed where it was aimed."""
    from .surface import appearance

    hold(surface, "yield")
    item = badge(surface)
    at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    point = QPoint(int(at.x()), int(at.y()))
    before = appearance(item)
    QTest.mousePress(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()
    during = appearance(item)
    QTest.mouseRelease(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()
    assert before != during, "the badge looks identical while held"


def test_tapping_it_opens_INFO_and_not_PATCH(surface):
    """OPEN FIRST, AIM SECOND. `infoOpen`'s setter resets `infoView` to
    DIAGNOSTICS ON OPEN — deliberately, see viewstate.py — so the other
    order reads as a tap that half worked. Opens `InfoView` on DIAGNOSTICS,
    where the old INFO view's content lives. The press sweep cannot reach
    this, which is why it is named here.
    """
    hold(surface, "offline")
    item = badge(surface)
    at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    point = QPoint(int(at.x()), int(at.y()))
    QTest.mousePress(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    QTest.mouseRelease(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()

    assert surface.models.view.infoOpen is True
    assert surface.models.view.infoView == "diagnostics"
    # ...and on the LOG pane, not WIRE — `infoView`'s setter resets it, and
    # arriving at MIDI traffic is a poor answer to "who has my instrument".
    assert surface.models.view.detailPane == "log"


# ── The INFO view, which is where the tap lands ───────────────────────────────


def test_the_INFO_view_names_the_client_the_mode_and_the_socket(surface):
    """The badge says THAT somebody has it; this says WHO, and WHERE THE
    SOCKET IS — which is the only place a person standing at the instrument
    can learn either. The startup banner has the path and the banner is in an
    `~/.xsession-errors` that needs ssh."""
    hold(surface, "offline", client="osmosectl 2.6.1")
    surface.models.view.infoOpen = True
    surface.models.view.infoView = "diagnostics"
    surface.settle()

    summary = surface.models.remote.summary
    assert "osmosectl 2.6.1" in summary
    assert "offline" in summary
    assert surface.models.remote.endpoint == "/run/osmose/osmose.ctl"
    surface.assert_quiet()


def test_a_listening_socket_with_nobody_on_it_SAYS_SO(surface):
    """Three states, three wordings. An empty string for "nobody attached"
    makes a working socket look broken — the same argument `Wire.notice`
    makes one pane over."""
    assert surface.models.remote.summary == "listening — nobody attached"
    surface.assert_quiet()
