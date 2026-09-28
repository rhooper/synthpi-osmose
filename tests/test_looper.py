################################################################################
# test_looper.py — record -> strip -> replay, at three altitudes.
#
# `osmose/core/looper.py` in isolation (Take/Recorder/strip_forbidden/Player,
# against fake and synthetic messages — including messages manufactured to be
# exactly what `strip_forbidden` exists to catch, since a legitimate captured
# performance should not contain them and the cost of asserting it is
# nothing); against REAL captured performances — the curated
# `tests/fixtures/keyboard/keyboard-mpe-*.json` §3 of the design names as this
# file's material, AND `tests/fixtures/looper/keyboard-mpe-globalbend-haken.json`,
# a real 141s ring dump added 2026-08-05 specifically to test this prototype
# (see that directory's own README for why it lives apart from the curated
# set); and through `Engine`, on the same `Panel` fake-instrument harness
# `test_engine.py` uses throughout — no real MIDI backend anywhere here.
#
# THE ONE ASSERTION THE DESIGN NAMES EXPLICITLY: CC 117/114 and channel 15/16
# must never reach `Driver.send`, even if the recorded input somehow carried
# one. `test_strip_forbidden_*` proves it at the filter; `test_player_strips_*`
# proves the belt-and-braces second pass inside `Player.play` catches it too,
# should a caller ever forget the first; `test_the_globalbend_capture_*` and
# `test_record_strip_replay_never_sends_forbidden_traffic_*` prove it against
# real captured bytes, one of which turns out to genuinely need it — see
# below; `test_engine_playback_is_held_by_the_recall_gate` proves the whole
# pipeline end to end, through `Engine.looper_record_toggle`/`looper_play`.
#
# ─── §8's FALSIFICATION CASE, ANSWERED BY THE GLOBALBEND CAPTURE ────────────
#
# The design's §8 names a specific risk for its own "bytes, not decoded
# events" choice: *"if a captured take shows channel-1 macro traffic during a
# performance, the residual-bytes channel... becomes load-bearing on day one
# rather than an edge case."* `keyboard-mpe-globalbend-haken.json` answers
# it TWICE. First, plainly: real channel-1 CC traffic (12-26, 67-68, 90-97)
# is genuinely interleaved with member-channel note/bend/pressure throughout
# — measured, not assumed — and this file's byte-for-byte recording carries
# it through record/strip/replay unaltered, because nothing here decodes a
# message before deciding whether to keep it. Second, more sharply than
# expected: the SAME capture also contains two genuine CC 117 and two
# genuine CC 114 messages on channel 1 (at ~46.76s and ~46.80s) — so
# `strip_forbidden` is not cheap insurance against a theoretical input here;
# this file is the capture that makes it necessary.
################################################################################

import json
from pathlib import Path

import mido
import pytest

from osmose.core.driver import HAKEN, Driver
from osmose.core.looper import (
    MEMBER_CHANNELS,
    ChannelPool,
    Player,
    Recorder,
    Take,
    note_onsets,
    strip_forbidden,
)
from osmose.core.modes import Mode
from osmose.wire.router import Router

from . import corpus
from .test_engine import Panel, Wire

#: `tests/fixtures/looper/` — deliberately outside `corpus.PERFORMANCES`
#: (`tests/fixtures/keyboard/`), which `test_keyboard.py` asserts the exact
#: contents of. See `tests/fixtures/looper/README.md`.
LOOPER_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "looper"


def build_driver() -> tuple[Driver, Wire]:
    """A `Driver` over a fake, open transport — the same `Wire` `test_engine.py`
    plays the instrument's side of the wire with, without the rest of `Panel`."""
    router = Router()
    wire = Wire()
    router.add(HAKEN, wire)
    return Driver(router), wire


################################################################################
# Take / Recorder
################################################################################

def test_take_is_ordered_and_immutable():
    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    off = mido.Message("note_off", channel=1, note=60)
    take = Take(events=((on, 0.0), (off, 0.5)), duration_s=0.5)
    assert len(take) == 2
    assert take.events[0] == (on, 0.0)
    assert take.events[1] == (off, 0.5)
    with pytest.raises(Exception):  # noqa: B017 — frozen dataclass, exact type varies
        take.events = ()


def test_an_empty_take_has_zero_length_and_zero_onsets():
    take = Take()
    assert len(take) == 0
    assert note_onsets(take) == ()


def test_recorder_is_idle_until_begin():
    rec = Recorder()
    assert not rec.recording
    assert rec.elapsed(10.0) == 0.0
    # Fed before `begin` — silently ignored, the same as `Keyboard.feed`
    # accepting anything with nothing under the hands.
    rec.feed(mido.Message("note_on", channel=1, note=60, velocity=100), 10.0)


def test_recorder_lifecycle_records_relative_offsets():
    rec = Recorder()
    rec.begin(10.0)
    assert rec.recording
    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    off = mido.Message("note_off", channel=1, note=60)
    rec.feed(on, 10.1)
    assert rec.elapsed(10.6) == pytest.approx(0.6)
    rec.feed(off, 10.6)
    take = rec.end(11.0)
    assert not rec.recording
    assert rec.elapsed(20.0) == 0.0
    assert take.events == ((on, pytest.approx(0.1)), (off, pytest.approx(0.6)))
    # The SPAN RECORDED, not the last message's own offset — see `Take`'s
    # docstring: the button was not pressed until 1.0s in, 0.4s after the
    # last message.
    assert take.duration_s == pytest.approx(1.0)


def test_recorder_end_without_begin_raises():
    with pytest.raises(RuntimeError):
        Recorder().end(10.0)


def test_recorder_begin_again_discards_an_unfinished_take():
    rec = Recorder()
    rec.begin(0.0)
    rec.feed(mido.Message("note_on", channel=1, note=1, velocity=1), 0.1)
    rec.begin(5.0)                              # no punch-in: starts fresh
    take = rec.end(5.5)
    assert len(take) == 0
    assert take.duration_s == pytest.approx(0.5)


################################################################################
# strip_forbidden — the one guarantee this file exists to prove
################################################################################

def test_strip_forbidden_removes_cc117_and_cc114_on_every_channel():
    """`router.FORBIDDEN_OUTBOUND` on every one of the 16 channels — the
    macro ping and the DSP-usage-in/mode-switch-out ambiguity, both refused
    regardless of which channel a stray one somehow arrived on."""
    events = tuple(
        (mido.Message("control_change", channel=ch, control=cc, value=1), 0.0)
        for ch in range(16) for cc in (117, 114))
    take = Take(events=events, duration_s=0.0)
    cleaned = strip_forbidden(take)
    assert cleaned.events == ()
    assert cleaned.duration_s == take.duration_s          # untouched


def test_strip_forbidden_removes_channel_15_and_16():
    """Zero-based channels 14 and 15 — one-based 15/16, this app's own
    configuration traffic, `router.is_editor_channel`'s whole rule."""
    events = (
        (mido.Message("control_change", channel=14, control=20, value=1), 0.0),
        (mido.Message("control_change", channel=15, control=20, value=1), 0.0),
        (mido.Message("note_on", channel=14, note=60, velocity=100), 0.0),
    )
    take = Take(events=events, duration_s=0.0)
    assert strip_forbidden(take).events == ()


def test_strip_forbidden_keeps_ordinary_mpe_traffic_unchanged():
    events = (
        (mido.Message("note_on", channel=1, note=60, velocity=100), 0.0),
        (mido.Message("pitchwheel", channel=1, pitch=120), 0.01),
        (mido.Message("polytouch", channel=1, note=60, value=50), 0.02),
        (mido.Message("control_change", channel=1, control=74, value=64), 0.03),
        (mido.Message("note_off", channel=1, note=60), 0.5),
    )
    take = Take(events=events, duration_s=0.5)
    assert strip_forbidden(take).events == events


def test_strip_forbidden_is_idempotent():
    """Running it twice — exactly what `Recorder.end` + `Player.play` do —
    must not remove anything a first pass already let through."""
    events = (
        (mido.Message("note_on", channel=1, note=60, velocity=100), 0.0),
        (mido.Message("control_change", channel=0, control=117, value=1), 0.0),
    )
    take = Take(events=events, duration_s=0.0)
    once = strip_forbidden(take)
    twice = strip_forbidden(once)
    assert once.events == twice.events
    assert len(once) == 1


################################################################################
# note_onsets — the placeholder UI's read-only summary
################################################################################

def test_note_onsets_lists_only_genuine_note_ons():
    events = (
        (mido.Message("note_on", channel=1, note=60, velocity=100), 0.0),
        (mido.Message("pitchwheel", channel=1, pitch=10), 0.05),
        (mido.Message("note_on", channel=1, note=64, velocity=90), 0.1),
        # MIDI's own running-status release — not an onset.
        (mido.Message("note_on", channel=1, note=60, velocity=0), 0.5),
        (mido.Message("note_off", channel=1, note=64), 0.6),
    )
    take = Take(events=events, duration_s=0.6)
    assert note_onsets(take) == ((60, 0.0), (64, pytest.approx(0.1)))


################################################################################
# Player — wall-clock playback, gated on `Driver.silent`
################################################################################

def test_player_is_idle_until_play():
    player = Player()
    assert not player.playing
    assert player.position(5.0) == 0.0


def test_player_stops_immediately_on_an_empty_take_regardless_of_the_gate():
    driver, wire = build_driver()
    driver.recall_gate.close()          # even shut — nothing to wait for
    player = Player()
    player.play(driver, Take(), 0.0)
    assert player.playing
    sent = player.pump(driver, 0.0)
    assert sent == 0
    assert not player.playing
    assert wire.sent == []


def test_player_sends_messages_as_their_offsets_come_due():
    driver, wire = build_driver()
    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    off = mido.Message("note_off", channel=1, note=60)
    take = Take(events=((on, 0.0), (off, 1.0)), duration_s=1.0)
    player = Player()
    player.play(driver, take, 10.0)

    assert player.pump(driver, 10.0) == 1
    assert wire.sent == [on]

    assert player.pump(driver, 10.5) == 0           # `off` not due yet
    assert wire.sent == [on]
    assert player.playing

    assert player.pump(driver, 11.0) == 1
    assert wire.sent == [on, off]
    assert not player.playing                       # finished


def test_player_refuses_to_send_while_the_recall_gate_is_closed():
    driver, wire = build_driver()
    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    # A FAR-FUTURE NOTE-OFF, deliberately: without one the take's only event
    # is an unreleased note-on, and finishing on `pump(driver, 0.0)` below
    # would trigger `stop()`'s own end-of-take cleanup note-off — a second,
    # unrelated message this test (about the GATE, not about cleanup) has no
    # reason to see. See `test_stop_silences_a_note_still_sounding` for that
    # behaviour tested directly.
    off = mido.Message("note_off", channel=1, note=60)
    take = Take(events=((on, 0.0), (off, 100.0)), duration_s=100.0)
    player = Player()
    player.play(driver, take, 0.0)

    driver.recall_gate.close()
    assert player.pump(driver, 0.0) == 0
    assert wire.sent == []
    assert player.playing                           # nothing consumed

    driver.open_gate()
    assert player.pump(driver, 0.0) == 1
    assert wire.sent == [on]


def test_player_refuses_to_send_while_the_outbound_hold_is_held():
    """The FULL gate, both halves — never the remote proxy's
    `honour_hold=False` exemption. See `looper.py`'s own header."""
    driver, wire = build_driver()
    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    # A far-future note-off — see the identical note in
    # `test_player_refuses_to_send_while_the_recall_gate_is_closed`.
    off = mido.Message("note_off", channel=1, note=60)
    take = Take(events=((on, 0.0), (off, 100.0)), duration_s=100.0)
    player = Player()
    player.play(driver, take, 0.0)

    driver.outbound_hold.hold()
    assert player.pump(driver, 0.0) == 0
    assert wire.sent == []

    driver.outbound_hold.release()
    assert player.pump(driver, 0.0) == 1
    assert wire.sent == [on]


def test_a_stalled_player_catches_up_rather_than_dropping():
    """The opposite of `core/clock.py`'s pulse: a one-shot, already-paced
    recording answers a stall by sending everything that fell due while it
    was closed, once, rather than losing any of it."""
    driver, wire = build_driver()
    a = mido.Message("note_on", channel=1, note=60, velocity=100)
    b = mido.Message("note_on", channel=1, note=64, velocity=100)
    # b's own far-future note-off — otherwise `pump(driver, 1.0)` below
    # finishes the take on this call (b is its last event) and `stop()`'s
    # own cleanup note-off would join `wire.sent`, which is not what this
    # test is about. See the same note above.
    off_b = mido.Message("note_off", channel=1, note=64)
    take = Take(events=((a, 0.0), (b, 0.05), (off_b, 100.0)), duration_s=100.0)
    player = Player()
    player.play(driver, take, 0.0)

    driver.recall_gate.close()
    assert player.pump(driver, 0.02) == 0            # both due, gate shut
    driver.open_gate()
    assert player.pump(driver, 1.0) == 2              # BOTH, in one call
    assert wire.sent == [a, b]


def test_player_strips_a_forbidden_message_even_if_the_caller_forgot():
    """Belt and braces: `strip_forbidden` runs a second time inside `play()`,
    so a take that reached the player un-stripped still cannot leak."""
    driver, wire = build_driver()
    good = mido.Message("note_on", channel=1, note=60, velocity=100)
    ping = mido.Message("control_change", channel=0, control=117, value=1)
    config = mido.Message("control_change", channel=15, control=20, value=1)
    off = mido.Message("note_off", channel=1, note=60)
    # `off` releases `good` in the SAME pump call (both at offset 0.0), so
    # the take finishes with nothing left in `_active` — no stop() cleanup
    # to conflate with the stripping this test is actually about.
    take = Take(events=((good, 0.0), (ping, 0.0), (config, 0.0), (off, 0.0)),
                duration_s=0.0)

    player = Player()
    player.play(driver, take, 0.0)                  # NOT pre-stripped
    player.pump(driver, 0.0)
    assert wire.sent == [good, off]


################################################################################
# `stop()`/`play()` silence whatever was still sounding — fixed 2026-08-06.
# See the module header, "STOPPING (OR RESTARTING) A TAKE MID-NOTE SENDS A
# CLEANUP NOTE-OFF". Before this fix `Player` never sent a cleanup note-off
# at all; these tests are the ones that would have failed against the old
# behaviour and pass against the new one.
################################################################################

def test_stop_silences_a_note_still_sounding():
    """The core of the fix: a note-on with no note-off before `stop()` gets
    exactly one synthesized release, for the note it started, on the
    channel it is actually sounding on (unremapped here — a private pool,
    no contention)."""
    driver, wire = build_driver()
    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    off = mido.Message("note_off", channel=1, note=60)
    take = Take(events=((on, 0.0), (off, 100.0)), duration_s=100.0)
    player = Player()
    player.play(driver, take, 0.0)
    player.pump(driver, 0.0)                        # sends `on`; `off` not due
    assert wire.sent == [on]

    player.stop(driver)
    assert len(wire.sent) == 2
    cleanup = wire.sent[1]
    assert cleanup == on.copy(velocity=0)
    assert not player.playing


def test_stop_does_not_silence_a_note_already_released():
    """A note that released cleanly before `stop()` gets no second, orphaned
    release — `_active` no longer carries it once its own note-off has been
    processed, so there is nothing for `_silence_active` to find."""
    driver, wire = build_driver()
    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    off = mido.Message("note_off", channel=1, note=60)
    later = mido.Message("control_change", channel=2, control=74, value=64)
    take = Take(events=((on, 0.0), (off, 0.5), (later, 100.0)), duration_s=100.0)
    player = Player()
    player.play(driver, take, 0.0)
    player.pump(driver, 0.5)                        # sends `on` and `off`; `later` not due
    assert wire.sent == [on, off]
    assert player.playing                           # the take is not finished yet

    player.stop(driver)
    assert wire.sent == [on, off], "nothing already released should be re-silenced"
    assert not player.playing


def test_stop_silences_a_remapped_note_on_its_allocated_channel():
    """The cleanup note-off must ride the channel the note is ACTUALLY
    sounding on — the pool's allocated one — not the take's own recorded
    channel, whenever the two differ: a stacked take contending with
    another for the same original channel, exactly §4's own case."""
    driver, wire = build_driver()
    pool = ChannelPool()
    a_on = mido.Message("note_on", channel=1, note=60, velocity=100)
    a_off = mido.Message("note_off", channel=1, note=60)
    b_on = mido.Message("note_on", channel=1, note=64, velocity=100)
    b_off = mido.Message("note_off", channel=1, note=64)
    player_a = Player(pool)
    player_b = Player(pool)
    player_a.play(driver, Take(events=((a_on, 0.0), (a_off, 100.0)), duration_s=100.0), 0.0)
    player_b.play(driver, Take(events=((b_on, 0.0), (b_off, 100.0)), duration_s=100.0), 0.0)
    player_a.pump(driver, 0.0)
    player_b.pump(driver, 0.0)
    remapped_channel = wire.sent[1].channel
    assert remapped_channel != 1, "recorded on the same channel — B had to move"

    wire.sent.clear()
    player_b.stop(driver)
    assert wire.sent == [b_on.copy(channel=remapped_channel, velocity=0)]
    # A's own note is untouched — `release_all`/`_silence_active` scope to
    # the player asking, never a different one's reservations.
    assert player_a.playing


def test_play_restarting_silences_the_previous_playthrough_s_held_note():
    """Restarting (the transport's own PLAY button, pressed again) is the
    other trigger for the same cleanup: whatever the PREVIOUS play-through
    still had sounding is silenced before the new one begins — `play()`'s
    own docstring, "SILENCES AND RELEASES WHATEVER THIS PLAYER STILL HELD
    FIRST"."""
    driver, wire = build_driver()
    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    off = mido.Message("note_off", channel=1, note=60)
    take = Take(events=((on, 0.0), (off, 100.0)), duration_s=100.0)
    player = Player()
    player.play(driver, take, 0.0)
    player.pump(driver, 0.0)
    assert wire.sent == [on]

    player.play(driver, take, 10.0)                 # restart — note still held
    assert wire.sent == [on, on.copy(velocity=0)]
    assert player.playing
    assert player.position(10.0) == 0.0


def test_pump_reaching_the_end_of_a_take_with_an_unreleased_note_sends_its_own_cleanup():
    """The OTHER trigger for the same cleanup, and the one the design's own
    phrasing ("all notes started DURING RECORDING PLAYBACK") covers beyond
    an early manual stop: a take whose own RECORDING ended on a held note —
    a real, plausible capture, not a hypothetical. `pump()`'s end-of-events
    auto-stop routes through the SAME `stop()`, so this is silenced too, on
    the very tick playback reaches the end of it. See
    `test_a_real_capture_records_strips_and_replays` for the identical
    behaviour against genuine captured bytes, not a synthetic one-event
    take."""
    driver, wire = build_driver()
    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    take = Take(events=((on, 0.0),), duration_s=0.0)     # nothing releases it

    player = Player()
    player.play(driver, take, 0.0)
    sent = player.pump(driver, 0.0)

    # `sent` counts only the take's OWN event — never a cleanup note-off
    # `stop()` adds on the same call. See `pump()`'s own docstring.
    assert sent == 1
    assert wire.sent == [on, on.copy(velocity=0)]
    assert not player.playing


def test_stop_sends_no_cleanup_while_the_recall_gate_is_closed():
    """Gated on `driver.silent` exactly like `pump()` — mirrors
    `test_player_refuses_to_send_while_the_recall_gate_is_closed`'s own
    shape for `stop()`'s cleanup specifically. A refused cleanup is simply
    not sent: no retry, no queue — `stop()` still stops regardless."""
    driver, wire = build_driver()
    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    off = mido.Message("note_off", channel=1, note=60)
    take = Take(events=((on, 0.0), (off, 100.0)), duration_s=100.0)
    player = Player()
    player.play(driver, take, 0.0)
    player.pump(driver, 0.0)
    assert wire.sent == [on]

    driver.recall_gate.close()
    player.stop(driver)
    assert wire.sent == [on], "no cleanup while the gate is shut"
    assert not player.playing                       # stop() still stops


def test_stop_sends_no_cleanup_while_the_outbound_hold_is_held():
    """The other half of `Driver.silent`, re-proved for `stop()`'s cleanup —
    mirrors `test_player_refuses_to_send_while_the_outbound_hold_is_held`."""
    driver, wire = build_driver()
    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    off = mido.Message("note_off", channel=1, note=60)
    take = Take(events=((on, 0.0), (off, 100.0)), duration_s=100.0)
    player = Player()
    player.play(driver, take, 0.0)
    player.pump(driver, 0.0)
    assert wire.sent == [on]

    driver.outbound_hold.hold()
    player.stop(driver)
    assert wire.sent == [on], "no cleanup while the hold is held"
    assert not player.playing


################################################################################
# ChannelPool / stacking (§4) — remap at note-on time, drop when exhausted,
# never steal a channel already sounding a note, live hands always win.
################################################################################

def test_two_takes_on_the_same_original_channel_remap_to_different_channels():
    """The stacking case §4 exists for: two takes recorded on the SAME
    original channel, played back at once, must land on DIFFERENT wire
    channels — the first to claim a channel keeps it (here, its own
    recorded one; see `ChannelPool.allocate`'s "prefer the take's own
    channel" rule), the second is remapped elsewhere.

    BOTH TAKES CARRY A FAR-FUTURE NOTE-OFF, deliberately: a take whose only
    event is an unreleased note-on finishes (and so releases its own
    reservation via `Player.stop()`) the INSTANT that note-on is sent —
    which would make this test pass by accident, with neither take actually
    holding its channel at the moment the other one asks. A pending release
    is what keeps each `Player` reporting `playing` (and its reservation
    live) for the length of this test.
    """
    driver, wire = build_driver()
    pool = ChannelPool()
    on_a = mido.Message("note_on", channel=1, note=60, velocity=100)
    off_a = mido.Message("note_off", channel=1, note=60)
    on_b = mido.Message("note_on", channel=1, note=64, velocity=100)
    off_b = mido.Message("note_off", channel=1, note=64)
    player_a = Player(pool)
    player_b = Player(pool)
    player_a.play(driver, Take(events=((on_a, 0.0), (off_a, 100.0)), duration_s=100.0), 0.0)
    player_b.play(driver, Take(events=((on_b, 0.0), (off_b, 100.0)), duration_s=100.0), 0.0)

    player_a.pump(driver, 0.0)
    player_b.pump(driver, 0.0)

    assert wire.sent == [on_a, wire.sent[1]]        # A: unchanged, own channel
    assert wire.sent[1].channel != on_b.channel      # B: had to move
    assert wire.sent[1].channel in MEMBER_CHANNELS
    assert wire.sent[0].channel != wire.sent[1].channel


def test_a_channel_frees_on_its_own_notes_release_and_no_other():
    """`ChannelPool.release` must be scoped to the SPECIFIC reservation a
    note-off closes out — proved by showing take A's channel survives take
    B's own note-off firing, and that B's note-off DOES free B's own
    channel (confirmed by B's next note-on reusing it)."""
    driver, wire = build_driver()
    pool = ChannelPool()

    a_on = mido.Message("note_on", channel=1, note=60, velocity=100)
    a_off = mido.Message("note_off", channel=1, note=60)  # far future — A stays "held"
    player_a = Player(pool)
    player_a.play(driver, Take(events=((a_on, 0.0), (a_off, 100.0)), duration_s=100.0), 0.0)
    player_a.pump(driver, 0.0)
    assert wire.sent == [a_on]                       # A holds channel 1

    b_on1 = mido.Message("note_on", channel=1, note=64, velocity=100)
    b_off1 = mido.Message("note_off", channel=1, note=64)
    b_on2 = mido.Message("note_on", channel=1, note=67, velocity=100)
    take_b = Take(events=((b_on1, 0.0), (b_off1, 1.0), (b_on2, 2.0)),
                  duration_s=2.0)
    player_b = Player(pool)
    player_b.play(driver, take_b, 0.0)

    player_b.pump(driver, 0.0)                       # b_on1 due
    first_b_channel = wire.sent[-1].channel
    assert first_b_channel != a_on.channel, \
        "A's channel must not be handed to B while A is still sounding"

    player_b.pump(driver, 1.0)                       # b_off1 due
    assert wire.sent[-1].channel == first_b_channel   # released on ITS OWN channel

    player_b.pump(driver, 2.0)                        # b_on2 due
    second_b_channel = wire.sent[-1].channel
    assert second_b_channel != a_on.channel, \
        "b_off1 must not have freed A's channel — that would be freeing on ANY note-off"
    assert second_b_channel == first_b_channel, \
        "b_off1 SHOULD have freed B's own channel, for b_on2 to reuse"


def test_a_live_voice_occupying_a_channel_is_never_handed_to_a_take():
    driver, wire = build_driver()
    pool = ChannelPool()
    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    # A far-future note-off, so this pump call does not finish the take and
    # trigger `stop()`'s own cleanup — see the note in
    # `test_player_refuses_to_send_while_the_recall_gate_is_closed`.
    off = mido.Message("note_off", channel=1, note=60)
    take = Take(events=((on, 0.0), (off, 100.0)), duration_s=100.0)
    player = Player(pool)
    player.play(driver, take, 0.0)

    player.pump(driver, 0.0, live_channels=frozenset({1}))

    assert len(wire.sent) == 1
    assert wire.sent[0].channel != 1
    assert wire.sent[0].channel in MEMBER_CHANNELS


def test_pool_exhaustion_drops_the_note_on_and_the_take_continues_without_orphaning_the_release(
        caplog):
    """When the pool is exhausted: the note-on is dropped (never reaches
    `driver.send`), its own later release is dropped too rather than sent
    orphaned on a channel nothing reserved for it, the take CONTINUES past
    the drop (a later, unrelated note still gets a fair shot once the pool
    is no longer full), and the drop is LOGGED — "visible, not silent",
    the design's own words."""
    driver, wire = build_driver()
    pool = ChannelPool()
    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    off = mido.Message("note_off", channel=1, note=60)
    later = mido.Message("note_on", channel=2, note=64, velocity=100)
    # `later`'s own far-future note-off — otherwise the last pump call below
    # finishes the take on `later` (its last event) and `stop()`'s own
    # cleanup note-off would join `wire.sent`, unrelated to what THIS test
    # is proving. See the identical note elsewhere in this file.
    later_off = mido.Message("note_off", channel=2, note=64)
    take = Take(events=((on, 0.0), (off, 0.1), (later, 0.2), (later_off, 100.0)),
                duration_s=100.0)
    player = Player(pool)
    player.play(driver, take, 0.0)

    full = frozenset(MEMBER_CHANNELS)                # every channel "live"
    with caplog.at_level("WARNING"):
        sent = player.pump(driver, 0.0, live_channels=full)
    assert sent == 0
    assert wire.sent == []
    assert "pool exhausted" in caplog.text

    sent = player.pump(driver, 0.1, live_channels=full)
    assert sent == 0
    assert wire.sent == [], "the dropped note's own release must not be sent orphaned"

    sent = player.pump(driver, 0.2, live_channels=frozenset())
    assert sent == 1
    assert wire.sent == [later], "the take must continue past a dropped note"


def test_a_retrigger_on_the_same_channel_is_not_treated_as_a_pool_collision():
    """A second note-on on the SAME original channel with no note-off between
    (`keyboard.py`'s own "the same key struck twice before release is a
    repeat") must not be read as two notes contending for one channel —
    `_release_original` frees the first reservation before the second one
    is requested, so the pool sees this as sequential, not simultaneous.

    A FAR-FUTURE NOTE-OFF trails the take so it has not finished by the time
    `pool._reserved` is inspected — see the same note on the stacking test
    above for why that matters."""
    driver, wire = build_driver()
    pool = ChannelPool()
    a = mido.Message("note_on", channel=1, note=60, velocity=100)
    b = mido.Message("note_on", channel=1, note=64, velocity=100)  # no note_off between
    hold_off = mido.Message("note_off", channel=1, note=64)
    take = Take(events=((a, 0.0), (b, 0.05), (hold_off, 100.0)), duration_s=100.0)
    player = Player(pool)
    player.play(driver, take, 0.0)

    player.pump(driver, 1.0)                          # a and b due; hold_off is not

    assert wire.sent == [a, b]                        # both kept their own channel
    assert player.playing, "hold_off has not come due — the take must not have finished"
    assert len(pool._reserved) == 1                    # only the LATEST (b's) is held


################################################################################
# The real capture: record -> strip -> replay against genuine MPE traffic
################################################################################

def _fed_recorder_from(messages, limit: int | None = None) -> tuple[Recorder, float]:
    """A `Recorder` fed the given `(at, raw_bytes)` pairs, and the last
    timestamp fed — the shared engine behind every real-capture test below,
    whichever directory the capture came from."""
    rec = Recorder()
    rec.begin(0.0)
    at = 0.0
    for at, raw in messages[:limit] if limit is not None else messages:
        rec.feed(mido.Message.from_bytes(bytes(raw)), at)
    return rec, at


def _fed_recorder(scenario: str, limit: int = 400) -> tuple[Recorder, float]:
    """A `Recorder` fed the first `limit` messages of a curated
    `tests/fixtures/keyboard/` performance."""
    return _fed_recorder_from(corpus.load(scenario)["messages"], limit=limit)


def _load_looper_fixture(name: str) -> dict:
    """A `tests/fixtures/looper/` capture, by name — NOT through
    `corpus.load`, which does not look there. See `LOOPER_FIXTURES`."""
    return json.loads((LOOPER_FIXTURES / f"{name}.json").read_text())


def _notes_left_sounding(take: Take) -> list:
    """Every member-channel note-on in `take` with no matching release
    before the take ends — what `Player._silence_active` cleans up when a
    take (or a truncated slice of a real one) finishes still holding one.
    Mirrors `Player._remap`'s own note-on/note-off tracking; a private,
    uncontended pool (every non-stacking test's own `Player()`) always
    keeps a note-on on its OWN recorded channel, so no `ChannelPool` is
    needed here to answer the same question."""
    active: dict[int, object] = {}
    member = set(MEMBER_CHANNELS)
    for message, _offset in take.events:
        channel = getattr(message, "channel", None)
        if channel not in member:
            continue
        if message.type == "note_on" and message.velocity != 0:
            active[channel] = message
        elif message.type == "note_off" or (message.type == "note_on"
                                             and message.velocity == 0):
            active.pop(channel, None)
    return [note_on.copy(velocity=0) for note_on in active.values()]


@pytest.mark.parametrize("scenario", ["keyboard-mpe-haken", "keyboard-classic-haken"])
def test_a_real_capture_records_strips_and_replays(scenario):
    """§3's own material: `tests/fixtures/keyboard/` — genuine performances,
    both MPE and classic mode, off the Haken port. Round-tripped through the
    whole pipeline, never touching a real MIDI backend."""
    rec, last_at = _fed_recorder(scenario)
    raw_take = rec.end(last_at + 0.1)
    assert len(raw_take) > 0

    take = strip_forbidden(raw_take)
    # A genuine performance capture should carry nothing `strip_forbidden`
    # removes — but the guarantee is asserted regardless of whether this
    # particular capture happens to exercise it (§8 of the design: "the cost
    # of asking is one filter pass ... not a hot path").
    for message, _offset in take.events:
        assert not (message.type == "control_change" and message.control in (117, 114))
        assert getattr(message, "channel", None) not in (14, 15)
    assert len(take) <= len(raw_take)

    driver, wire = build_driver()
    player = Player()
    player.play(driver, take, 100.0)
    sent = player.pump(driver, 100.0 + take.duration_s + 1.0)

    assert not player.playing
    # `sent` counts only the take's OWN events reaching `driver.send` — see
    # `pump()`'s own docstring — never a cleanup note-off `stop()` may add
    # on the same call once the take finishes.
    assert sent == len(take)
    expected = [message for message, _offset in take.events]
    assert wire.sent[:len(expected)] == expected
    # A REAL PERFORMANCE, TRUNCATED TO 400 MESSAGES, CAN GENUINELY END
    # MID-NOTE — and does, for both scenarios here (measured, not assumed:
    # `_notes_left_sounding` reads it off the take itself). `Player.stop()`'s
    # own end-of-take cleanup silences exactly those notes; ORDER is
    # `_active`'s own dict order, an implementation detail this test does
    # not pin, so both sides are sorted by channel before comparing.
    cleanup = _notes_left_sounding(take)
    assert cleanup, "expected this truncated capture to end mid-note"
    tail = wire.sent[len(expected):]
    assert (sorted(tail, key=lambda m: m.channel)
            == sorted(cleanup, key=lambda m: m.channel))
    for message in wire.sent:
        assert not (message.type == "control_change" and message.control in (117, 114))
        assert getattr(message, "channel", None) not in (14, 15)


def test_the_globalbend_capture_preserves_macro_traffic_and_strips_the_rest():
    """`tests/fixtures/looper/keyboard-mpe-globalbend-haken.json` — a real
    141s, 18,159-message ring dump, not a synthetic case. It answers §8's
    falsification test for this design's own "bytes, not decoded events"
    choice (see this module's header): real channel-1 macro CC traffic
    (front-panel movement mid-performance) is genuinely present, interleaved
    with member-channel note/bend/pressure — and this file's byte-for-byte
    recording is what keeps it from silently vanishing, since nothing here
    ever asks what a message MEANS before deciding whether to keep it.

    The SAME capture also turns out to carry two genuine CC 117 and two
    genuine CC 114 messages on channel 1 (~46.76s/~46.80s in) — real
    evidence, not a hypothetical, that `strip_forbidden` is load-bearing on
    day one and not merely cheap insurance.
    """
    data = _load_looper_fixture("keyboard-mpe-globalbend-haken")
    assert data["message_count"] == len(data["messages"]) == 18159
    rec, last_at = _fed_recorder_from(data["messages"])
    raw_take = rec.end(last_at + 0.1)
    assert len(raw_take) == 18159
    assert raw_take.duration_s == pytest.approx(data["duration_s"], abs=0.2)

    # THE REAL EVIDENCE: genuine CC 117/114 on channel 1, present BEFORE
    # stripping — this is not a manufactured case.
    macro_channel = 0  # zero-based channel 1
    forbidden_present = [
        message for message, _offset in raw_take.events
        if message.type == "control_change" and message.channel == macro_channel
        and message.control in (117, 114)]
    assert len(forbidden_present) == 4

    # AND GENUINE, LEGITIMATE CHANNEL-1 MACRO MOVEMENT — CC 12-26/67-68/90-97
    # — present throughout, not itself forbidden.
    macro_ccs_present = {
        message.control for message, _offset in raw_take.events
        if message.type == "control_change" and message.channel == macro_channel
        and message.control not in (117, 114)}
    assert macro_ccs_present, "expected real channel-1 macro CC traffic"

    # This ring dump ALSO carries channel-16 traffic (this app's own
    # configuration channel, zero-based 15) — 460 messages of it, measured —
    # which `strip_forbidden` removes for a different reason
    # (`is_editor_channel`, not `is_forbidden_outbound`). Counted from the
    # raw take itself rather than hard-coded, so this assertion states what
    # the capture actually contains rather than a number transcribed once.
    editor_channel_present = [message for message, _offset in raw_take.events
                              if getattr(message, "channel", None) in (14, 15)]
    assert len(editor_channel_present) > 0

    take = strip_forbidden(raw_take)
    # The four genuine forbidden messages are gone...
    assert not any(
        message.type == "control_change" and message.control in (117, 114)
        for message, _offset in take.events)
    assert not any(getattr(message, "channel", None) in (14, 15)
                   for message, _offset in take.events)
    assert len(take) == (len(raw_take) - len(forbidden_present)
                         - len(editor_channel_present))
    # ...and every legitimate channel-1 macro CC survives UNTOUCHED — the
    # "undecoded residual rides along verbatim" claim, proved rather than
    # merely stated.
    macro_ccs_kept = {
        message.control for message, _offset in take.events
        if message.type == "control_change" and message.channel == macro_channel
        and message.control not in (117, 114)}
    assert macro_ccs_kept == macro_ccs_present

    # 61 genuine note-ons throughout, all on member channels (1..12
    # zero-based) — none lost by the strip, none imagined by `note_onsets`.
    onsets = note_onsets(take)
    assert len(onsets) == 61

    driver, wire = build_driver()
    player = Player()
    player.play(driver, take, 1000.0)
    sent = player.pump(driver, 1000.0 + take.duration_s + 1.0)

    assert not player.playing
    assert sent == len(take) == len(wire.sent)
    for message in wire.sent:
        assert not (message.type == "control_change" and message.control in (117, 114))
        assert getattr(message, "channel", None) not in (14, 15)
    # None of the four genuine forbidden messages reached the wire.
    for message in forbidden_present:
        assert message not in wire.sent


def test_record_strip_replay_never_sends_forbidden_traffic_even_if_the_input_carried_it():
    """The explicit assertion the design calls for: a real performance PLUS
    synthetic CC 117/114 and channel-15/16 traffic mixed in — as if the
    recorder had somehow captured them — must still never reach
    `Driver.send`."""
    rec, last_at = _fed_recorder("keyboard-mpe-haken", limit=200)
    injected = [
        mido.Message("control_change", channel=0, control=117, value=1),
        mido.Message("control_change", channel=15, control=114, value=32),
        mido.Message("control_change", channel=14, control=20, value=64),
        mido.Message("control_change", channel=15, control=20, value=64),
        mido.Message("note_on", channel=14, note=60, velocity=100),
    ]
    for message in injected:
        rec.feed(message, last_at + 0.01)
    take = strip_forbidden(rec.end(last_at + 0.02))

    driver, wire = build_driver()
    player = Player()
    player.play(driver, take, 100.0)
    player.pump(driver, 100.0 + take.duration_s + 1.0)

    assert not player.playing
    for message in wire.sent:
        assert not (message.type == "control_change" and message.control in (117, 114))
        assert getattr(message, "channel", None) not in (14, 15)
    # And none of the five injected messages themselves reached the wire.
    for injected_message in injected:
        assert injected_message not in wire.sent


################################################################################
# Through the engine — the `Panel` harness `test_engine.py` uses throughout
################################################################################

def test_engine_records_and_plays_back_a_take(param_map):
    panel = Panel(param_map)
    engine = panel.engine

    assert not engine.snapshot().looper.recording
    engine.looper_record_toggle()
    assert engine.snapshot().looper.recording
    assert engine.snapshot().looper.take_count == 0

    on = mido.Message("note_on", channel=1, note=60, velocity=100)
    bend = mido.Message("pitchwheel", channel=1, pitch=200)
    off = mido.Message("note_off", channel=1, note=60)
    panel.deliver([on, bend])
    panel.deliver([off])

    engine.looper_record_toggle()
    snap = engine.snapshot()
    assert not snap.looper.recording
    assert snap.looper.take_count == 1
    assert snap.looper.active_take == 0
    # ONE TICK, NOT ZERO: `deliver()` advances the clock before the message
    # reaches `_on_message`, so the note-on's own offset is however long the
    # first `panel.deliver()` call above advanced by — TICK_S, not the
    # instant `looper_record_toggle()` was called.
    assert len(snap.looper.onsets) == 1
    onset_note, onset_offset = snap.looper.onsets[0]
    assert onset_note == 60
    assert 0.0 < onset_offset < 0.1

    panel.wire.sent.clear()
    engine.looper_play()
    assert engine.snapshot().looper.playing

    for _ in range(50):
        if not engine.snapshot().looper.playing:
            break
        panel.tick()

    assert not engine.snapshot().looper.playing
    assert panel.wire.sent == [on, bend, off]


def test_engine_playback_is_held_by_the_recall_gate(param_map):
    """NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY — proved end to end,
    through `Engine.looper_play`, not just at `Player.pump` in isolation."""
    panel = Panel(param_map)
    engine = panel.engine

    engine.looper_record_toggle()
    panel.deliver([mido.Message("note_on", channel=1, note=60, velocity=100)])
    engine.looper_record_toggle()

    panel.wire.sent.clear()
    engine._driver.recall_gate.close()             # a recall is underway
    engine.looper_play()
    panel.tick()
    assert panel.wire.sent == []
    assert engine.snapshot().looper.playing         # waiting, not abandoned

    engine._driver.open_gate()
    panel.tick()
    assert panel.wire.sent != []
    assert not engine.snapshot().looper.playing


def test_engine_looper_record_toggle_refuses_during_a_scan(param_map):
    panel = Panel(param_map)
    engine = panel.engine
    engine._conversation.mode = Mode.SCANNING
    engine.looper_record_toggle()
    assert not engine.snapshot().looper.recording


def test_engine_looper_play_refuses_during_a_scan(param_map):
    panel = Panel(param_map)
    engine = panel.engine
    engine.looper_record_toggle()
    panel.deliver([mido.Message("note_on", channel=1, note=60, velocity=100)])
    engine.looper_record_toggle()

    engine._conversation.mode = Mode.SCANNING
    engine.looper_play()
    assert not engine.snapshot().looper.playing


def test_engine_stop_cancels_an_unfinished_recording(param_map):
    """STOP doubles as cancel: a recording in progress is discarded, never
    stored as a take — the same doubling `set_clock_running(False)` gives
    the arp's own panic button."""
    panel = Panel(param_map)
    engine = panel.engine
    engine.looper_record_toggle()
    panel.deliver([mido.Message("note_on", channel=1, note=60, velocity=100)])
    assert engine.snapshot().looper.recording

    engine.looper_stop()
    snap = engine.snapshot()
    assert not snap.looper.recording
    assert snap.looper.take_count == 0                # never stored


def test_engine_select_refuses_an_out_of_range_index(param_map):
    panel = Panel(param_map)
    engine = panel.engine
    engine.looper_select(0)                            # no takes yet
    assert engine.snapshot().looper.active_take is None

    engine.looper_record_toggle()
    panel.deliver([mido.Message("note_on", channel=1, note=60, velocity=100)])
    engine.looper_record_toggle()

    engine.looper_select(5)                             # still out of range
    assert engine.snapshot().looper.active_take == 0     # unchanged


################################################################################
# Stacking through the engine (§4) — `looper_toggle_take`, multiple `Player`s,
# and a re-proof that the recall gate/outbound hold still refuse ALL of it.
################################################################################

def _record_two_takes(panel, engine, note_a: int = 60, note_b: int = 64):
    """Two short takes, BOTH recorded on the same original channel (1,
    zero-based) — deliberately, so that stacking them is the exact
    contended case §4 exists for, not two takes that happen not to collide.
    """
    engine.looper_record_toggle()
    panel.deliver([mido.Message("note_on", channel=1, note=note_a, velocity=100)])
    panel.deliver([mido.Message("note_off", channel=1, note=note_a)])
    engine.looper_record_toggle()

    engine.looper_record_toggle()
    panel.deliver([mido.Message("note_on", channel=1, note=note_b, velocity=100)])
    panel.deliver([mido.Message("note_off", channel=1, note=note_b)])
    engine.looper_record_toggle()

    assert engine.snapshot().looper.take_count == 2


def test_engine_two_toggled_takes_both_actually_play(param_map):
    """Stacking's own proof: two takes toggled into the playing set both
    produce traffic — neither silently wins at the other's expense — and,
    because both were recorded on the SAME original channel, they must have
    been remapped to DIFFERENT wire channels to coexist at all."""
    panel = Panel(param_map)
    engine = panel.engine
    _record_two_takes(panel, engine, note_a=60, note_b=64)

    panel.wire.sent.clear()
    engine.looper_toggle_take(0)
    assert engine.snapshot().looper.playing_takes == (0,)
    engine.looper_toggle_take(1)
    snap = engine.snapshot()
    assert snap.looper.playing_takes == (0, 1)
    assert snap.looper.playing
    assert snap.looper.active_take == 1, "the take just toggled is now the one shown"

    for _ in range(50):
        if not engine.snapshot().looper.playing:
            break
        panel.tick()

    assert not engine.snapshot().looper.playing
    note_ons = [m for m in panel.wire.sent
               if m.type == "note_on" and m.velocity != 0]
    assert {m.note for m in note_ons} == {60, 64}, \
        "both takes' notes must have reached the wire"
    assert len({m.channel for m in note_ons}) == 2, \
        "recorded on the same channel — stacking must have remapped one"


def test_engine_toggle_take_stops_and_removes_a_playing_take(param_map):
    """The other half of a toggle: tapping an already-playing take's chip
    again stops JUST that one, leaving the rest of the playing set alone."""
    panel = Panel(param_map)
    engine = panel.engine
    _record_two_takes(panel, engine)

    engine.looper_toggle_take(0)
    engine.looper_toggle_take(1)
    assert engine.snapshot().looper.playing_takes == (0, 1)

    engine.looper_toggle_take(0)                       # off again
    assert engine.snapshot().looper.playing_takes == (1,)
    assert engine.snapshot().looper.playing


def test_engine_new_recording_stops_every_playing_take(param_map):
    """STARTING A RECORDING STOPS ALL CURRENTLY PLAYING TAKES, not just one
    — the same rule §3 always had, restated for a playing SET rather than a
    single `Player`. The channel pool must come back empty too: a stopped
    take that left its reservations behind would starve every future one."""
    panel = Panel(param_map)
    engine = panel.engine
    _record_two_takes(panel, engine)

    engine.looper_toggle_take(0)
    engine.looper_toggle_take(1)
    assert engine.snapshot().looper.playing_takes == (0, 1)

    engine.looper_record_toggle()                      # begin take 2
    snap = engine.snapshot()
    assert snap.looper.recording
    assert snap.looper.playing_takes == ()
    assert not snap.looper.playing
    assert engine._channel_pool._reserved == {}, \
        "a stopped take must release every channel it held"

    engine.looper_stop()                                # cancel, tidy up


def test_engine_stacked_playback_is_held_by_the_recall_gate(param_map):
    """Re-proves NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY for the
    STACKED path specifically — the same gate `test_engine_playback_is_held
    _by_the_recall_gate` proves for one take, re-asked here because a second
    `Player` running is exactly the kind of new path that could bypass it by
    accident (each `Player.pump` asks `driver.silent` independently — see
    `Engine._pump_looper`'s own docstring)."""
    panel = Panel(param_map)
    engine = panel.engine
    _record_two_takes(panel, engine)
    engine.looper_toggle_take(0)
    engine.looper_toggle_take(1)

    panel.wire.sent.clear()
    engine._driver.recall_gate.close()
    panel.tick()
    assert panel.wire.sent == []
    assert engine.snapshot().looper.playing_takes == (0, 1), "waiting, not abandoned"

    engine._driver.open_gate()
    for _ in range(50):
        if not engine.snapshot().looper.playing:
            break
        panel.tick()
    assert panel.wire.sent != []
    assert not engine.snapshot().looper.playing


def test_engine_stacked_playback_is_held_by_the_outbound_hold(param_map):
    """The other half of `Driver.silent`, re-proved for stacking — a remote
    client's `yield`/`midi.pause` must silence every stacked take, not just
    the first one `_players` happens to iterate."""
    panel = Panel(param_map)
    engine = panel.engine
    _record_two_takes(panel, engine)
    engine.looper_toggle_take(0)
    engine.looper_toggle_take(1)

    panel.wire.sent.clear()
    engine._driver.outbound_hold.hold()
    panel.tick()
    assert panel.wire.sent == []
    assert engine.snapshot().looper.playing_takes == (0, 1)

    engine._driver.outbound_hold.release()
    for _ in range(50):
        if not engine.snapshot().looper.playing:
            break
        panel.tick()
    assert panel.wire.sent != []
    assert not engine.snapshot().looper.playing


def test_engine_toggle_take_refuses_an_out_of_range_index_and_while_recording(param_map):
    panel = Panel(param_map)
    engine = panel.engine
    engine.looper_toggle_take(0)                        # no takes yet
    assert engine.snapshot().looper.playing_takes == ()

    engine.looper_record_toggle()
    panel.deliver([mido.Message("note_on", channel=1, note=60, velocity=100)])
    # Mid-recording: toggling must be refused, exactly like `looper_play`.
    engine.looper_toggle_take(0)
    assert engine.snapshot().looper.playing_takes == ()
    engine.looper_record_toggle()                       # take 0 stored now

    engine.looper_toggle_take(5)                         # still out of range
    assert engine.snapshot().looper.playing_takes == ()
