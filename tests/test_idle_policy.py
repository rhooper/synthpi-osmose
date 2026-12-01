################################################################################
# test_idle_policy.py — the Qt half of the idle policy.
#
# `core/idle.py` decides WHEN, and `tests/test_idle.py` covers that in
# microseconds by handing it a clock. What is left here is everything that
# needed Qt to exist, and it is the half where the interesting failure lives:
#
#   A TAP THAT WAKES THE PANEL MUST NOT ALSO PRESS SOMETHING. You cannot aim at
#   a control you cannot see, and on this surface the first thing under a waking
#   finger is as likely to be a preset recall as anything else. So the filter
#   consumes the WHOLE GESTURE — consume the press alone and the release lands
#   on a control that never saw the press.
#
# Driven by sending real `QEvent`s through the application filter, not by
# calling `eventFilter` directly: what is under test is partly whether the
# filter is INSTALLED and whether returning True actually stops delivery, and a
# direct call answers neither.
################################################################################

import time

import pytest
from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QMouseEvent

from osmose.core.idle import AWAKE, DIM, SAVER, IdleMachine
from osmose.qt.idle import IdlePolicy, NeverIdle
from osmose.qt.models import Device

from .surface import app


@pytest.fixture
def application():
    return app()


class Sink(QObject):
    """Something for an event to arrive at, so "was it delivered" is askable."""

    def __init__(self):
        super().__init__()
        self.seen: list = []

    def event(self, event) -> bool:
        self.seen.append(event.type())
        return True


def press(sink, application) -> None:
    application.sendEvent(sink, QMouseEvent(
        QEvent.MouseButtonPress, QPointF(10, 10), Qt.LeftButton,
        Qt.LeftButton, Qt.NoModifier))


def release(sink, application) -> None:
    application.sendEvent(sink, QMouseEvent(
        QEvent.MouseButtonRelease, QPointF(10, 10), Qt.LeftButton,
        Qt.NoButton, Qt.NoModifier))


def policy(application, *, machine=None, source=None, seen=True, kind=IdlePolicy):
    device = Device()
    device.set_seen(seen, "test wire")
    return kind(application, device, activity_source=source,
                machine=machine or IdleMachine()), device


################################################################################
# Publishing
################################################################################

def test_it_publishes_awake_the_moment_it_exists(application):
    """A panel whose state nothing maintains is a panel that cannot be asked
    what it thinks it is doing."""
    made, device = policy(application)
    assert made.state == AWAKE
    assert device.idleState == AWAKE


def test_the_state_reaches_the_model_and_not_only_the_machine(application):
    """The whole chain, which is the thing a unit test of either half cannot
    see: B2 built `staleValues` correctly the entire way down and never bound
    the top, and every control drew it unconditionally false."""
    machine = IdleMachine(dim_after=0, saver_after=10_000)
    made, device = policy(application, machine=machine)
    made.pump()
    assert made.state == DIM
    assert device.idleState == DIM, "the machine dimmed and the model did not"


def test_an_absent_instrument_saves_sooner(application):
    """There is nothing on the surface worth reading when the Osmose is not
    there — every control describes a device that cannot hear it."""
    machine = IdleMachine(dim_after=0, saver_after=10_000, saver_offline_after=0)
    made, device = policy(application, machine=machine, seen=False)
    made.pump()
    assert device.idleState == SAVER


################################################################################
# Playing counts
################################################################################

def test_playing_keeps_the_panel_awake_without_anybody_touching_it(application):
    """Play for ten minutes without reaching for the panel and a touch-only
    timer runs a screensaver over the controls for the sound under your hands.

    The counter is `Engine.keys_received`, which counts performance messages by
    TYPE on EITHER port — never by port, because which port the keyboard
    arrives on is a setting on the instrument and because the Haken port also
    carries ~650 dump messages every ten seconds.
    """
    played = [0]
    machine = IdleMachine(dim_after=0, saver_after=0)
    made, device = policy(application, machine=machine,
                          source=lambda: played[0])

    played[0] += 1
    made.pump()
    assert device.idleState == AWAKE, "playing did not count as activity"

    made.pump()                              # nothing new arrived
    assert device.idleState == SAVER


def test_a_source_that_raises_does_not_stop_the_panel_dimming(application):
    """The point of polling a counter is that this file cannot be broken by
    whatever produces it."""
    def angry():
        raise RuntimeError("no")

    machine = IdleMachine(dim_after=0, saver_after=10_000)
    made, device = policy(application, machine=machine, source=angry)
    made.pump()
    assert device.idleState == DIM


################################################################################
# The waking tap
################################################################################

def test_a_tap_while_asleep_WAKES_AND_IS_SWALLOWED(application):
    sink = Sink()
    machine = IdleMachine(dim_after=0, saver_after=0)
    made, device = policy(application, machine=machine)
    made.pump()
    assert device.idleState == SAVER

    press(sink, application)
    assert device.idleState == AWAKE, "the tap did not wake the panel"
    assert sink.seen == [], "the waking tap was delivered as well"


def test_the_RELEASE_is_swallowed_TOO(application):
    """Consume the press alone and the release lands on a control that never
    saw the press. The gesture is swallowed as one thing."""
    sink = Sink()
    machine = IdleMachine(dim_after=0, saver_after=0)
    made, _device = policy(application, machine=machine)
    made.pump()

    press(sink, application)
    release(sink, application)
    assert sink.seen == []


def test_the_NEXT_gesture_is_delivered_normally(application):
    """A filter that went on swallowing would be a panel that woke and then
    ignored you — indistinguishable from one that had crashed."""
    sink = Sink()
    machine = IdleMachine(dim_after=0, saver_after=0)
    made, _device = policy(application, machine=machine)
    made.pump()

    press(sink, application)
    release(sink, application)
    press(sink, application)
    assert sink.seen == [QEvent.MouseButtonPress]


def test_a_tap_while_awake_is_not_swallowed(application):
    sink = Sink()
    _made, device = policy(application)
    assert device.idleState == AWAKE

    press(sink, application)
    release(sink, application)
    assert sink.seen == [QEvent.MouseButtonPress, QEvent.MouseButtonRelease]


################################################################################
# sleep_now(): the device menu's manual trigger
################################################################################

def test_sleep_now_DERIVES_saver_and_a_touch_wakes_it(application):
    """At the REAL thresholds, which is the point: `sleep_now` backdates the
    machine rather than shortening anything or forcing anything, so it needs
    no doctored clock to reach `saver` — and the waking touch is a fresh
    gesture, swallowed exactly as a timed-out saver's is."""
    sink = Sink()
    made, device = policy(application)          # default machine: minutes
    try:
        assert device.idleState == AWAKE
        made.sleep_now()
        assert device.idleState == SAVER

        press(sink, application)
        release(sink, application)
        assert device.idleState == AWAKE, "the waking touch did not wake"
        assert sink.seen == [], "the waking touch was ALSO delivered"
    finally:
        made.close()


def test_sleep_now_SURVIVES_the_gesture_that_asked_for_it(application):
    """THE HARD PART, pinned as a sequence rather than a suppression.

    The tap that triggers the saver is itself activity — the policy is an
    application-wide filter, so the very gesture asking for the screensaver
    tells the machine somebody is there. What saves it is ORDER: a
    `TapHandler` fires on the RELEASE, so press and release have both been
    counted as activity BEFORE the handler runs `sleep_now`, and the backdate
    lands after the gesture's last event. This delivers that exact sequence
    and requires the state to hold through the next poll.
    """
    sink = Sink()
    made, device = policy(application)
    try:
        press(sink, application)                 # the triggering tap...
        release(sink, application)               # ...both counted as activity
        made.sleep_now()                         # what its handler then runs
        assert device.idleState == SAVER
        made.pump()                              # the next one-second poll
        assert device.idleState == SAVER, \
            "the triggering gesture cancelled the trigger"
    finally:
        made.close()


def test_sleep_now_is_not_VETOED_by_notes_played_before_the_tap(application):
    """`pump` reads the activity counter, and notes played since the last poll
    would read as fresh activity and silently cancel the request — so
    `sleep_now` syncs the counter first: what has been played is history, not
    a veto. Playing AFTER the trigger does NOT wake it either, since
    2026-12-01: a hand-started saver is a performance visual (the owner's
    call, docs/superpowers/specs/2026-12-01-patch-savers-design.md §5.2)."""
    played = [0]
    made, device = policy(application, source=lambda: played[0])
    try:
        played[0] += 5                           # played, then reached for the menu
        made.sleep_now()
        assert device.idleState == SAVER, \
            "notes played before the tap vetoed the manual saver"

        played[0] += 1                           # a note under a running saver
        made.pump()
        assert device.idleState == SAVER, "playing woke a HAND-STARTED saver"
        assert device.saverLive is True
    finally:
        made.close()


################################################################################
# The road back to the picker
#
# A hand-started saver returns to the device menu when a TOUCH wakes it — you
# came back for the picker, so the picker comes back. The other two wakes must
# not: PLAYING means somebody picked up the instrument, and a menu appearing
# over the surface because they played a chord is a fault; and a saver the
# TIMEOUT started was never picked from a menu, so there is nothing to return
# to. All three branches, because the feature is the distinction.
################################################################################

def test_a_touch_wake_of_a_HAND_STARTED_saver_returns_to_the_picker(application):
    """The signal fires on the touch wake — and ONCE: the intent is spent by
    the wake it aimed, so a LATER, naturally-idle saver cannot inherit it and
    reopen a menu nobody asked for. The waking touches are still swallowed;
    the picker return is a consequence of the wake, never a delivery."""
    sink = Sink()
    made, device = policy(application)
    fired = []
    made.handSaverWokenByTouch.connect(lambda: fired.append(1))
    try:
        made.sleep_now()
        assert device.idleState == SAVER

        press(sink, application)
        release(sink, application)
        assert device.idleState == AWAKE
        assert fired == [1], "the touch wake did not ask for the picker"
        assert sink.seen == [], "the waking touch was ALSO delivered"

        # The intent was consumed: idle out NATURALLY and wake by touch again.
        made._machine.sleep(time.monotonic())
        made.pump()
        assert device.idleState == SAVER
        press(sink, application)
        release(sink, application)
        assert fired == [1], (
            "a naturally-idle saver inherited the hand trigger's intent — "
            "the pick was a moment, and it has already been spent")
    finally:
        made.close()


def test_playing_does_not_wake_a_HAND_STARTED_saver(application):
    """Since 2026-12-01 a hand-started saver is a PERFORMANCE VISUAL: it stays
    up while the owner plays and answers every note (the owner's call,
    patch-savers design §5.2). The intent is NOT spent by playing — a touch
    afterwards still wakes it and still returns to the picker."""
    sink = Sink()
    played = [0]
    made, device = policy(application, source=lambda: played[0])
    fired = []
    made.handSaverWokenByTouch.connect(lambda: fired.append(1))
    try:
        made.sleep_now()
        assert device.saverLive is True

        for _ in range(3):                   # a phrase, poll by poll
            played[0] += 1
            made.pump()
        assert device.idleState == SAVER, "playing woke a hand-started saver"
        assert device.saverLive is True

        press(sink, application)
        release(sink, application)
        assert device.idleState == AWAKE
        assert device.saverLive is False
        assert fired == [1], "the touch after playing lost the picker"
        assert sink.seen == []
    finally:
        made.close()


def test_playing_still_wakes_an_IDLE_started_saver(application):
    """Only the hand-started saver is live: one the TIMEOUT started gives the
    panel back at the first note, so it is ready the moment you return."""
    played = [0]
    machine = IdleMachine(dim_after=0, saver_after=0)
    made, device = policy(application, machine=machine,
                          source=lambda: played[0])
    try:
        made.pump()
        assert device.idleState == SAVER
        assert device.saverLive is False
        played[0] += 1
        made.pump()
        assert device.idleState == AWAKE
    finally:
        made.close()


def test_a_USB_KEY_still_wakes_a_live_saver(application):
    """Only NOTES are ignored; a keyboard key is somebody at the panel."""
    from PySide6.QtGui import QKeyEvent
    sink = Sink()
    made, device = policy(application)
    try:
        made.sleep_now()
        application.sendEvent(sink, QKeyEvent(QEvent.KeyPress, Qt.Key_A,
                                              Qt.NoModifier, "a"))
        assert device.idleState == AWAKE
        assert device.saverLive is False
    finally:
        made.close()


def test_a_TIMED_OUT_saver_wakes_to_the_surface_as_it_always_has(application):
    """Only a HAND-started saver returns to the picker. One that came round
    after ten idle minutes was never picked from a menu — its touch wake must
    land on the panel, exactly as before this feature existed."""
    sink = Sink()
    machine = IdleMachine(dim_after=0, saver_after=0)
    made, device = policy(application, machine=machine)
    fired = []
    made.handSaverWokenByTouch.connect(lambda: fired.append(1))
    try:
        made.pump()
        assert device.idleState == SAVER

        press(sink, application)
        release(sink, application)
        assert device.idleState == AWAKE
        assert fired == [], \
            "a timed-out saver's touch wake asked for the picker"
    finally:
        made.close()


def test_a_saver_now_START_is_not_a_hand_trigger_either(application):
    """`--saver-now` reaches the saver through `start_idle`, not `sleep_now`,
    so nothing is staged: the command line is a configuration, not a finger
    in the device menu, and its wake lands on the surface."""
    device = Device()
    device.set_seen(True, "test wire")
    made = IdlePolicy(application, device,
                      machine=IdleMachine(dim_after=0, saver_after=0),
                      start_idle=True)
    fired = []
    made.handSaverWokenByTouch.connect(lambda: fired.append(1))
    sink = Sink()
    try:
        assert device.idleState == SAVER
        press(sink, application)
        release(sink, application)
        assert device.idleState == AWAKE
        assert fired == [], "--saver-now's wake asked for the picker"
    finally:
        made.close()


################################################################################
# --no-saver
################################################################################

def test_never_idle_stays_awake_through_everything(application):
    """A SUBCLASS RATHER THAN A MISSING OBJECT: the machine still runs and the
    state is still published, so the flag is testable by what it DOES rather
    than only by the absence of something."""
    machine = IdleMachine(dim_after=0, saver_after=0)
    made, device = policy(application, machine=machine, kind=NeverIdle)
    for _ in range(5):
        made.pump()
    assert device.idleState == AWAKE


def test_never_idle_REFUSES_start_idle_rather_than_publishing_it(application):
    """`--no-saver` and `--saver-now` contradict, and the class used to lose.

    MEASURED before the fix: `NeverIdle(..., start_idle=True)` published
    `saver` and logged `panel screensaving`. `pump` was the only thing this
    class overrode, and the OPENING state is not pumped — it is computed once
    in the base constructor, before the subclass has any say. So the invariant
    held for every instant except the first one.

    Nothing reached it, which is why it survived: `main()` refuses the two
    flags together and `build_shell` passes `saver_now and not no_saver`
    besides. Two guards in the caller, for an invariant belonging to the class
    — and a guard that lives in the caller is a guard the NEXT caller has not
    got. Asserted on the model as well as on the policy, because the model is
    what the surface binds `active` to.
    """
    device = Device()
    device.set_seen(True, "test wire")
    made = NeverIdle(application, device, machine=IdleMachine(dim_after=0,
                                                              saver_after=0),
                     start_idle=True)
    try:
        assert made.state == AWAKE
        assert device.idleState == AWAKE, \
            "--no-saver published a screensaver at construction"
    finally:
        made.close()


def test_never_idle_REFUSES_sleep_now_and_stays_awake(application):
    """The surface disables the saver row off `Device.saverAllowed`, but a
    guard that lives only in the QML is a guard a probe script has not got —
    the class itself must hold the flag's meaning."""
    made, device = policy(application, kind=NeverIdle)
    try:
        made.sleep_now()
        assert device.idleState == AWAKE, \
            "--no-saver let a manual trigger screensave anyway"
    finally:
        made.close()


def test_never_idle_never_swallows_a_tap(application):
    """Nothing was ever asleep to wake, so nothing is consumed."""
    sink = Sink()
    machine = IdleMachine(dim_after=0, saver_after=0)
    made, _device = policy(application, machine=machine, kind=NeverIdle)
    made.pump()
    press(sink, application)
    assert sink.seen == [QEvent.MouseButtonPress]


################################################################################
# The filter's LIFETIME, which is a global cost
################################################################################

def test_closing_takes_the_filter_off_the_application(application):
    """AN APPLICATION-WIDE EVENT FILTER OUTLIVES ITS OWNER'S LOGICAL LIFETIME.

    Qt consults every installed filter, in order, for EVERY event — about 0.9
    microseconds each, measured — and drops one only when the object is
    destroyed. For a parented QObject that means "whenever the parent is
    collected", which under a test suite is late or never.

    The v2 suite builds several hundred surfaces. It went from 47 s to 157 s
    the moment this class existed, with all 1,270 tests passing: a slowdown and
    not a failure, which is the kind of regression nobody bisects. So the
    lifetime is explicit — `main()` closes on `aboutToQuit`, and both test
    harnesses close on teardown.
    """
    sink = Sink()
    made, _device = policy(application)
    press(sink, application)
    assert made.state == AWAKE

    made.close()
    made._machine.state = SAVER          # it would swallow, if it were listening
    press(sink, application)
    assert sink.seen == [QEvent.MouseButtonPress, QEvent.MouseButtonPress], \
        "the filter is still installed after close()"


def test_closing_twice_is_harmless(application):
    """`main()` closes on aboutToQuit and a harness closes on teardown; a run
    that does both must not raise on the way out."""
    made, _device = policy(application)
    made.close()
    made.close()


def test_every_transition_is_in_the_log_and_nothing_else_is(application, caplog):
    """THE ONLY WAY TO CONFIRM THIS ON THE PANEL.

    `/dev/fb0` is not the panel — X runs the modesetting driver and scans out
    its own DRM buffers, so the legacy framebuffer is a stale view left over
    from the console and reads as a plausible mostly-black screenshot rather
    than as an error. There is no way to screenshot the running surface over
    ssh, so a state that changes what the whole panel looks like has to be
    confirmable from the log or it cannot be confirmed remotely at all.

    Once per TRANSITION and never per tick: this runs every second for as long
    as the instrument is switched on.
    """
    import logging
    machine = IdleMachine(dim_after=0, saver_after=10_000)
    with caplog.at_level(logging.INFO, logger="osmose.ui"):
        made, _device = policy(application, machine=machine)
        made.pump()
        made.pump()
        made.pump()
        said = [r.message for r in caplog.records if "panel" in r.message]
    assert said == ["panel dimmed (3 min idle)"], \
        f"expected one line for one transition, got {said}"


def test_the_SHELL_is_what_actually_closes_them(param_map, tmp_path):
    """`close()` is pinned above; that `Shell.close_policies()` CALLS it is not.

    MEASURED 2026-08-03: `Shell.close_policies()` replaced with `return` and
    **138 tests passed** — while the same 111 tests went from 18.1 s to
    52.0 s. That is the exact regression this whole mechanism exists to
    prevent, and it is the shape nobody bisects: not a failure, a slowdown.

    The test above builds an `IdlePolicy` by hand and closes it by hand, so it
    can never say anything about the join. This is the join — the same
    reachability-versus-reaction split the surface sweeps make, one layer down:
    knowing the method works is not knowing anything calls it.

    Asserted on `_app`, which `close()` sets to None, because "is this filter
    still installed" has no public answer in Qt — `QCoreApplication` does not
    enumerate its filters. Both policies, because `close_policies` loops over
    two and a loop that dropped one would be invisible from either alone.
    """
    from osmose.qt import app as qtapp

    shell = qtapp.build_shell(param_map, no_midi=True, with_qml=False)
    try:
        installed = [p for p in (shell.idle, shell.cursor) if p is not None]
        assert installed, (
            "this shell installed no event-filter policy at all, so the "
            "assertion below holds over nothing — has build_shell stopped "
            "making them, or does it need a window to make one?")
        assert all(p._app is not None for p in installed), \
            "a policy was already closed before close_policies() ran"

        shell.close_policies()

        still_on = [p for p in installed if p._app is not None]
        assert not still_on, (
            f"{len(still_on)} of {len(installed)} event filter(s) are still "
            f"installed on the application after Shell.close_policies(). Qt "
            f"consults every filter for every event and drops one only when "
            f"the object is destroyed, which under a suite that builds "
            f"hundreds of surfaces is late or never.")
    finally:
        shell.close_policies()
