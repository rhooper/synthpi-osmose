################################################################################
# test_clock.py — the MIDI clock master.
#
# Time is an argument to every method, so tempo behaviour that would take
# minutes to observe on hardware is checked exactly and instantly here.
################################################################################

import pytest

from osmose.core.clock import BPM_MAX, BPM_MIN, PPQN, Clock


def pump(clock, seconds, step=0.001, start=0.0):
    """Run the clock for a span and count what it emitted."""
    now, total = start, 0
    while now < start + seconds:
        now += step
        total += clock.pulses_due(now)
    return total


def test_it_emits_24_pulses_per_quarter_note():
    """The MIDI spec's rate. Expressive E never state it, but the EaganMatrix
    guide exposes clock 'normalized to 1.0 for 120 quarters per minute' — plain
    beat clock, and nothing deviates from 24."""
    clock = Clock(bpm=120)
    clock.start(0.0)
    # 120 bpm = 2 quarters per second = 48 pulses, plus the one at start.
    assert pump(clock, 1.0) == PPQN * 2 + 1


@pytest.mark.parametrize("bpm", [60, 90, 120, 174])
def test_the_rate_tracks_the_tempo(bpm):
    clock = Clock(bpm=bpm)
    clock.start(0.0)
    expected = bpm / 60 * PPQN
    assert abs(pump(clock, 4.0) / 4.0 - expected) < 1.0


def test_a_stopped_clock_emits_nothing():
    assert pump(Clock(bpm=120), 2.0) == 0


def test_stopping_mid_run_stops_immediately():
    clock = Clock(bpm=120)
    clock.start(0.0)
    pump(clock, 0.5)
    clock.stop()
    assert pump(clock, 5.0, start=0.5) == 0


def test_a_stall_does_not_pay_back_a_burst_of_pulses():
    """If the app is busy — a config dump is 620 messages — the clock must not
    then dump every missed pulse at once. The arp would hear that as a lurch,
    which is worse than the tempo simply resuming."""
    clock = Clock(bpm=120)
    clock.start(0.0)
    assert clock.pulses_due(10.0) <= 4, "emitted a backlog after a stall"
    # and it carries on cleanly from there
    assert abs(pump(clock, 1.0, start=10.0) - 48) < 3


def test_the_tempo_is_clamped_to_something_playable():
    clock = Clock()
    clock.set_bpm(10_000)
    assert clock.bpm == BPM_MAX
    clock.set_bpm(-4)
    assert clock.bpm == BPM_MIN


# ── Tap tempo ─────────────────────────────────────────────────────────────────

def test_two_taps_are_not_yet_a_tempo():
    """One interval is a guess, not a measurement."""
    clock = Clock()
    assert clock.tap(0.0) is None
    assert clock.tap(0.5) is None


def test_four_even_taps_give_the_tempo():
    clock = Clock()
    for t in (0.0, 0.5, 1.0, 1.5):
        clock.tap(t)
    assert clock.bpm == pytest.approx(120, abs=0.5)


def test_one_late_tap_does_not_drag_the_tempo():
    """The median, not the mean: a fumbled tap in the middle of a good run
    should be ignored outright rather than averaged in."""
    clock = Clock()
    for t in (0.0, 0.5, 1.0, 1.9, 2.4):     # the fourth is badly late
        clock.tap(t)
    assert clock.bpm == pytest.approx(120, abs=6)


def test_a_long_pause_starts_a_new_measurement():
    """Two taps a minute apart are two intentions, not 1 BPM."""
    clock = Clock()
    for t in (0.0, 0.5, 1.0, 1.5):
        clock.tap(t)
    assert clock.tap(60.0) is None, "kept counting across a 59-second gap"


def test_tapping_while_running_does_not_stop_the_clock():
    clock = Clock()
    clock.start(0.0)
    for t in (0.1, 0.6, 1.1, 1.6):
        clock.tap(t)
    assert clock.running
    assert clock.bpm == pytest.approx(120, abs=0.5)
