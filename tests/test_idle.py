################################################################################
# test_idle.py — dimming and the screensaver.
#
# The thresholds here are three, five and ten MINUTES. A test that waited them
# out would not be run, so IdleMachine takes the clock as an argument and the
# whole state machine is exercised in microseconds — the same reason
# core/scanner.py is built that way.
#
# v1's file also covered IdlePolicy: the event filter that drives this from
# real input and SWALLOWS the waking tap, so that a finger landing on a dark
# panel does not also press whatever was under it. That half is Qt and arrives
# with the Qt layer. It is the more interesting half — you cannot aim at a
# control you cannot see, and on this surface the first thing under a waking
# finger is as likely as not to be a preset recall, which the Osmose reboots
# over if it arrives at the wrong moment — so it is noted here rather than
# quietly dropped.
################################################################################

from osmose.core.idle import AWAKE, DIM, SAVER, IdleMachine

# ── The machine ───────────────────────────────────────────────────────────────

def test_it_starts_awake_and_stays_awake_for_the_first_three_minutes():
    m = IdleMachine()
    m.activity(1000.0)
    assert m.pump(1000.0) == AWAKE
    assert m.pump(1000.0 + 179) == AWAKE


def test_three_minutes_dims_and_ten_saves():
    m = IdleMachine()
    m.activity(0.0)
    assert m.pump(181) == DIM
    assert m.pump(599) == DIM
    assert m.pump(601) == SAVER


def test_an_absent_instrument_saves_after_five_rather_than_ten():
    """Nothing on the surface is worth reading when the device is not there —
    every control describes something that cannot hear it."""
    m = IdleMachine()
    m.activity(0.0)
    assert m.pump(301, device_present=True) == DIM
    assert m.pump(301, device_present=False) == SAVER


def test_activity_wakes_it_from_anywhere():
    m = IdleMachine()
    m.activity(0.0)
    assert m.pump(700) == SAVER
    m.activity(700)
    assert m.state == AWAKE
    assert m.pump(701) == AWAKE


def test_the_dim_threshold_still_applies_when_offline():
    """5 minutes to the saver, but the 3-minute dim is on the way there — the
    two rules compose rather than one replacing the other."""
    m = IdleMachine()
    m.activity(0.0)
    assert m.pump(200, device_present=False) == DIM


# ── sleep(): the manual trigger's half of the machine ─────────────────────────

def test_sleep_backdates_so_the_state_is_DERIVED_not_forced():
    """The device menu's manual trigger, at the machine level.

    `sleep` writes no state — it moves `_last_activity` past the saver
    threshold and the next `pump` works `saver` out for itself, which is
    `--saver-now`'s design applied mid-session. The assertion that matters is
    the second one: a touch wakes it through the ordinary rule, because the
    machine was never told anything it has to be untold.
    """
    m = IdleMachine()
    m.activity(1000.0)
    m.sleep(1000.0)
    assert m.state == AWAKE, "sleep() set the state itself — it must derive"
    assert m.pump(1000.0) == SAVER
    m.activity(1001.0)
    assert m.pump(1001.0) == AWAKE
    # ...and the dim threshold sits behind it again, untouched.
    assert m.pump(1001.0 + 181) == DIM


def test_sleep_crosses_the_OFFLINE_threshold_too():
    """`pump` offline takes min(saver_after, saver_offline_after), and a
    minimum can never exceed either operand — so backdating by `saver_after`
    is enough whichever clock is in force. Pinned with an offline threshold
    LONGER than the ordinary one, the case where 'backdate by the offline
    figure' would silently fall short."""
    m = IdleMachine(saver_after=10, saver_offline_after=100)
    m.activity(50.0)
    m.sleep(50.0)
    assert m.pump(50.0, device_present=False) == SAVER
