"""NoteEcho — the screensavers' one stream of strikes, live or replayed.

Design: docs/superpowers/specs/2026-12-01-patch-savers-design.md §5.1.
"""

import pytest

from osmose.core.keyboard import Voice
from osmose.qt.models.note_echo import NoteEcho

from .surface import app


@pytest.fixture(autouse=True)
def _application():
    app()


def voice(note, *, channel=1, velocity=127, known=False, pressure=0.0):
    return Voice(channel=channel, note=note, velocity=velocity, bend=0.0,
                 pressure=pressure, slide=0.0, started_at=0.0,
                 velocity_known=known)


def caught(echo):
    seen = []
    echo.struck.connect(lambda *args: seen.append(args))
    return seen


def test_a_new_voice_is_one_strike_and_a_held_one_is_not_another():
    echo = NoteEcho()
    echo.set_voices((voice(60),), 1.0)
    echo.set_voices((voice(60, pressure=0.5),), 1.1)
    assert len(echo.history()) == 1


def test_energy_is_velocity_when_known_else_pressure():
    echo = NoteEcho()
    echo.set_voices((voice(60, velocity=64, known=True),
                     voice(64, channel=2, pressure=0.3)), 1.0)
    first, second = echo.history()
    assert first["energy"] == pytest.approx(64 / 127)
    assert second["energy"] == pytest.approx(0.3)


def test_a_strike_that_joins_late_corrects_the_energy():
    """The play port's velocity can drain a poll after the voice appears."""
    echo = NoteEcho()
    echo.set_voices((voice(60, pressure=0.1),), 1.0)
    echo.set_voices((voice(60, velocity=100, known=True, pressure=0.1),), 1.02)
    strike, = echo.history()
    assert strike["energy"] == pytest.approx(100 / 127)


def test_the_octave_is_the_voices_band_of_the_pitch():
    echo = NoteEcho()
    echo.set_voices((voice(60),), 1.0)            # C4 on the C0..C8 axis
    assert echo.history()[0]["octave"] == 4
    assert echo.history()[0]["key"] == 60


def test_history_keeps_the_last_48():
    echo = NoteEcho()
    for i in range(60):
        echo.set_voices((voice(30 + i),), float(i))
        echo.set_voices((), float(i) + 0.5)
    kept = echo.history()
    assert len(kept) == NoteEcho.CAPACITY == 48
    assert kept[0]["key"] == 30 + 12


def test_live_emits_each_strike_and_down_emits_nothing():
    echo = NoteEcho()
    seen = caught(echo)
    echo.set_voices((voice(60),), 1.0)
    echo.poll(2.0)
    assert seen == []
    echo.live = True
    echo.set_voices((voice(60), voice(64, channel=2)), 3.0)
    assert [(key, live) for key, _o, _e, live in seen] == [(64, True)]


def test_nothing_replays_while_the_saver_is_down():
    echo = NoteEcho()
    seen = caught(echo)
    echo.set_voices((voice(60),), 1.0)
    for step in range(500):
        echo.poll(100.0 + step * 0.01)
    assert seen == []


def test_replay_keeps_rhythm_caps_gaps_and_rests():
    echo = NoteEcho()
    for at, key in ((0.0, 60), (0.2, 62), (5.0, 64)):
        echo.set_voices((voice(key),), at)
        echo.set_voices((), at + 0.1)
    seen = []
    echo.struck.connect(lambda key, _o, _e, live: seen.append((key, live, now[0])))
    echo.replaying = True
    now = [100.0]
    while now[0] < 100.0 + 1.0 + NoteEcho.REST_S + 0.5:
        echo.poll(now[0])
        now[0] = round(now[0] + 0.01, 2)
    keys = [key for key, _l, _t in seen]
    assert keys[:4] == [60, 62, 64, 60]
    times = [t - 100.0 for _k, _l, t in seen]
    assert times[1] == pytest.approx(0.2, abs=0.011)
    assert times[2] == pytest.approx(0.2 + NoteEcho.GAP_CAP_S, abs=0.011)
    assert times[3] == pytest.approx(1.0 + NoteEcho.REST_S, abs=0.011)
    assert all(not live for _k, live, _t in seen)


def test_a_preset_change_does_not_clear_the_echo(param_map, tmp_path):
    """The owner's choice: one rolling memory across presets."""
    from osmose.core import events as ev

    from .surface import Surface
    surface = Surface(param_map, tmp_path)
    try:
        echo = surface.models.note_echo
        before = len(echo.history())
        surface.shell.wiring._on_keyboard(
            ev.KeyboardState(voices=(voice(100, channel=9),), at=50.0))
        surface.shell.wiring._on_patch(ev.PatchDetail(patch={"transpose": -12}))
        assert len(echo.history()) == before + 1
    finally:
        surface.close()


def test_the_shell_makes_the_echo_LIVE_only_for_a_hand_started_saver(
        param_map, tmp_path):
    from .surface import Surface
    surface = Surface(param_map, tmp_path)
    try:
        echo, device = surface.models.note_echo, surface.models.device
        assert (echo.live, echo.replaying) == (False, False)
        device.set_idle_state("saver")
        surface.settle()
        assert (echo.live, echo.replaying) == (False, True)
        device.set_saver_live(True)
        surface.settle()
        assert (echo.live, echo.replaying) == (True, False)
        device.set_saver_live(False)
        device.set_idle_state("awake")
        surface.settle()
        assert (echo.live, echo.replaying) == (False, False)
    finally:
        surface.close()
