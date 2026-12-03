################################################################################
# test_voices_model.py — the sounding notes, as rows the voice lane draws.
#
# `models/voices.py` exists for one rate: up to sixty updates a second while
# somebody plays, which no other model on this surface is asked to take. Its
# whole design is the split between EXPRESSION MOVED (dataChanged on the
# roles that moved, delegates persist) and A NOTE BEGAN OR ENDED (that note's
# own row comes or goes). The tests here pin that split, because getting it wrong does not
# fail — it re-instantiates a dozen delegates sixty times a second on a
# throttled Pi and reads as "the panel stutters while playing".
#
# ─── REAL WHERE IT CAN BE ────────────────────────────────────────────────────
#
# The tests marked REAL replay the committed performances — real hands on the
# real instrument, both ports, both modes — through the real decoder and into
# the model, snapshotting at note events the way the engine snapshots at
# ticks. A constructed fixture can only ever be as true as the belief that
# built it, and this stream's beliefs have been wrong here before (the
# note-on path was written from the spec for the whole life of the decoder).
# Constructed voices appear below only where the point is a TRANSITION the
# captures cannot isolate — one field moving with everything else held.
################################################################################

import mido
import pytest

from osmose.core.keyboard import BEND_RANGE_SEMITONES, Keyboard, Voice
from osmose.qt.models.voices import Voices

from . import corpus
from .surface import app, sample_voices


@pytest.fixture(autouse=True)
def _application():
    """Qt wants one, even for objects that never reach a screen."""
    app()


def emissions(signal) -> list:
    seen: list = []
    signal.connect(lambda *args: seen.append(args))
    return seen


def voice(channel=1, note=60, pressure=0.5, slide=0.0, bend=0.0) -> Voice:
    return Voice(channel=channel, note=note, velocity=127, bend=bend,
                 pressure=pressure, slide=slide, started_at=0.0)


def read(model: Voices) -> list[tuple]:
    """Every row, through `data()` — the path a delegate actually takes."""
    return [
        (model.data(model.index(row, 0), Voices.Channel),
         model.data(model.index(row, 0), Voices.Note),
         model.data(model.index(row, 0), Voices.Pitch),
         model.data(model.index(row, 0), Voices.Pressure),
         model.data(model.index(row, 0), Voices.Velocity),
         model.data(model.index(row, 0), Voices.VelocityKnown),
         model.data(model.index(row, 0), Voices.Octave))
        for row in range(model.rowCount())
    ]


def expected(voice) -> tuple:
    """What `data()` must answer for one `Voice`, role for role."""
    return (voice.channel, voice.note, voice.pitch, voice.pressure,
            voice.velocity / 127.0, voice.velocity_known,
            max(0, min(Voices.OCTAVES - 1,
                       int((voice.pitch - Voices.PITCH_LO) // 12))))


# ── REAL: the four performances, replayed into the model ─────────────────────

@pytest.mark.parametrize("scenario", corpus.performances())
def test_REAL_a_whole_performance_flows_through_the_model(scenario):
    """Replay a real performance; at every note event push the picture into
    the model and require the rows to agree with the decoder, row for row and
    role for role.

    Note events rather than every message because that is where the row SET
    changes — the moments a wrong same-set judgement would either miss a reset
    or pay one it did not need.
    """
    keys, model = Keyboard(), Voices()
    snapshots = 0
    for at, raw in corpus.load(scenario)["messages"]:
        message = mido.Message.from_bytes(bytes(raw))
        keys.feed(message, at)
        if message.type in ("note_on", "note_off"):
            picture = keys.voices()
            model.set_voices(picture)
            snapshots += 1
            assert model.count == len(picture)
            assert read(model) == [expected(v) for v in picture]
    assert snapshots > 100, "the capture stopped being a performance"

    # THE CAPTURES DO NOT END WITH THE HANDS OFF THE KEYBOARD — measured, not
    # assumed: mpe-haken ends with (ch6, 59) still down and mpe-play with
    # three notes, because the recorder stopped before the release. The first
    # draft asserted `count == 0` here, which was a belief about the fixture
    # and the fixture disagreed. What really empties the picture in the app is
    # a recall's `release_all`, so that is what is driven.
    model.set_voices(keys.voices())
    assert model.count == len(keys.voices())
    keys.release_all()
    model.set_voices(keys.voices())
    assert model.count == 0


def test_REAL_expression_moving_is_an_update_and_never_a_reset():
    """Hold the mpe-haken capture at a real chord, then replay the next
    stretch of pure expression into the model: the row set is unchanged, so
    the model must answer with `dataChanged` naming the three moving roles and
    not one reset — the difference between re-binding and re-instantiating a
    dozen delegates at sixty a second."""
    keys, model = Keyboard(), Voices()
    data = corpus.load("keyboard-mpe-haken")

    messages = [(at, mido.Message.from_bytes(bytes(raw)))
                for at, raw in data["messages"]]
    # Feed up to the moment the committed chord is down (the same moment
    # `sample_voices` freezes), then walk forward through expression only.
    start = None
    for index, (at, message) in enumerate(messages):
        keys.feed(message, at)
        if len(keys.voices()) >= 4:
            start = index + 1
            break
    assert start is not None
    model.set_voices(keys.voices())

    resets = emissions(model.modelReset)
    changes = emissions(model.dataChanged)
    counts = emissions(model.countChanged)
    updates = 0
    for at, message in messages[start:]:
        if message.type in ("note_on", "note_off"):
            break
        if keys.feed(message, at):
            model.set_voices(keys.voices())
            updates += 1

    assert updates > 5, "the stimulus never occurred — no expression moved"
    assert changes and not resets and not counts
    moved = {role for _a, _b, roles in changes for role in roles}
    assert Voices.Pressure in moved and moved <= set(Voices.MOVED)
    assert any(set(roles) != set(Voices.MOVED) for _a, _b, roles in changes), \
        "every role is named on every change, whatever moved"


def test_REAL_the_sample_moment_is_a_usable_fixture():
    """`sample_voices()` is what every surface and every screenshot seeds, so
    its shape is load-bearing: several voices, real pressure on at least one,
    and pitches inside the lane's C0..C8 axis."""
    picture = sample_voices()
    assert len(picture) >= 4
    assert any(v.pressure > 0.1 for v in picture)
    assert all(Voices.PITCH_LO <= v.pitch <= Voices.PITCH_HI for v in picture)
    # ...and MEASURED, VARIED velocities, or every velocity binding on the
    # surface is invisible to every test and every render — the tag-chip
    # trap in the dimension the strike table exists for.
    assert all(v.velocity_known for v in picture)
    velocities = [v.velocity for v in picture]
    assert max(velocities) - min(velocities) > 12, \
        "the fixture stopped exercising the velocity binding"


def test_REAL_the_keybed_sits_INSIDE_the_axis_and_the_captures_place_it():
    """This was `test_REAL_the_axis_is_the_keybed_and_the_captures_prove_it`,
    asserting equality — and the AXIS WIDENED PAST THE EVIDENCE on
    2026-08-03, by the owner's call (C1..C7, then C0..C8 on 2026-11-30)
    where the measured keybed is C2..C6. Re-provoked rather than loosened: the
    MEASUREMENT is still asserted exactly — the mpe-haken performance
    touches 36.0 and 84.0, both extremes of the 49 keys, and the continuous
    pitch never leaves them in any capture — and the axis must contain it
    STRICTLY, so an axis that shrank back to the keybed fails here, and a
    re-captured corpus that plays outside the keybed re-argues the pair."""
    lo, hi = 200.0, -1.0
    for name in corpus.performances():
        keys = Keyboard()
        for at, raw in corpus.load(name)["messages"]:
            keys.feed(mido.Message.from_bytes(bytes(raw)), at)
            for v in keys.voices():
                lo, hi = min(lo, v.pitch), max(hi, v.pitch)
    assert (lo, hi) == (36.0, 84.0), "the keybed measurement itself moved"
    assert Voices.PITCH_LO < lo, "the axis no longer clears the keybed's floor"
    assert hi < Voices.PITCH_HI, "the axis no longer clears the keybed's ceiling"


def test_a_note_from_beyond_the_axis_wears_the_end_band():
    """MIDI runs 0..127 and the axis is 12..108, so out-of-range notes are
    still reachable — from MIDI injection, not from the keybed — and the
    `octave` role must clamp to the end bands rather than index off the hue
    table. (The x clamp is the drawings' own `pitchX` and is asserted at the
    surface; this is the model's half.)"""
    model = Voices()
    model.set_voices((
        Voice(channel=1, note=6, velocity=127, bend=0.0, pressure=0.0,
              slide=0.0, started_at=0.0),
        Voice(channel=2, note=120, velocity=127, bend=0.0, pressure=0.0,
              slide=0.0, started_at=0.0),
    ))
    low, high = read(model)
    assert low[6] == 0
    assert high[6] == Voices.OCTAVES - 1


# ── Constructed: the transitions the captures cannot isolate ─────────────────

def test_a_note_beginning_and_ending_touches_ONLY_ITS_OWN_ROW():
    """A reset rebuilds every held note's delegate in every drawing: 40 ms a
    key on the Pi, 2026-12-03, and the reactor saver stuttered under a chord."""
    model = Voices()
    low, mid, high = (voice(channel=1, note=60), voice(channel=2, note=64),
                      voice(channel=3, note=67))
    model.set_voices((low, high))
    resets = emissions(model.modelReset)
    added = emissions(model.rowsInserted)
    gone = emissions(model.rowsRemoved)
    counts = emissions(model.countChanged)

    model.set_voices((low, mid, high))
    assert [(a[1], a[2]) for a in added] == [(1, 1)] and not gone
    assert [row[1] for row in read(model)] == [60, 64, 67]

    model.set_voices((mid, high))
    assert [(g[1], g[2]) for g in gone] == [(0, 0)] and len(added) == 1
    assert [row[1] for row in read(model)] == [64, 67]
    assert not resets and len(counts) == 2


def test_survivors_in_ANOTHER_ORDER_and_a_DOUBLED_identity_reset():
    """What rows cannot be matched by. The app sorts, so neither is ordinary;
    both must still come out right."""
    model = Voices()
    a, b = voice(channel=1, note=60), voice(channel=2, note=64)
    model.set_voices((a, b))
    resets = emissions(model.modelReset)
    model.set_voices((b, a))
    assert [row[1] for row in read(model)] == [64, 60] and len(resets) == 1
    model.set_voices((a, a))
    assert [row[1] for row in read(model)] == [60, 60] and len(resets) == 2


def test_the_same_notes_moving_their_expression_do_not_reset():
    model = Voices()
    model.set_voices((voice(note=60, pressure=0.2),))
    resets = emissions(model.modelReset)
    counts = emissions(model.countChanged)
    changes = emissions(model.dataChanged)

    model.set_voices((voice(note=60, pressure=0.9, bend=0.1),))
    assert not resets and not counts
    assert len(changes) == 1
    assert read(model)[0][3] == 0.9


def test_a_voice_changing_identity_at_the_same_count_is_a_new_row():
    """Legato between two ticks: one note released and another struck. The
    COUNT is unchanged — so `countChanged` must stay quiet or the readout
    re-renders for nothing — but the rows are different voices and reusing
    the delegate bindings would draw the old note at the new pitch."""
    model = Voices()
    model.set_voices((voice(channel=1, note=60),))
    added = emissions(model.rowsInserted)
    gone = emissions(model.rowsRemoved)
    counts = emissions(model.countChanged)

    model.set_voices((voice(channel=3, note=67),))
    assert len(added) == 1 and len(gone) == 1 and not counts
    assert read(model)[0][0] == 3 and read(model)[0][1] == 67


def test_empty_is_a_statement_and_is_made_once():
    """A recall lets go of everything before the device says a word; the lane
    must clear at that moment. And a still keyboard staying still says
    NOTHING — sixty identical empties a second is the fault `take_change`
    exists to stop one layer up, so the model must not undo it."""
    model = Voices()
    model.set_voices((voice(),))
    resets = emissions(model.modelReset)

    model.set_voices(())
    assert model.count == 0 and len(resets) == 1

    model.set_voices(())
    model.set_voices(())
    assert len(resets) == 1, "an empty repeated is not a new statement"


def test_the_roles_are_what_the_lane_reads():
    """The role names ARE the delegate contract — `model.pitch` in QML is this
    dict, and a renamed role is a lane that silently reads `undefined`."""
    assert {bytes(name) for name in Voices().roleNames().values()} == {
        b"channel", b"note", b"pitch", b"pressure",
        b"velocity", b"velocityKnown", b"octave", b"flare", b"tier"}


def test_the_velocity_role_EXISTS_and_the_slide_role_does_not():
    """Each half of this OVERTURNS a pinned decision, deliberately.

    `test_there_is_no_velocity_role_and_that_is_a_decision` stood here while
    the play port — the only source of real velocity this instrument produces
    — was drained unparsed, and its own reasoning named the condition: a role
    fed by a value that never varies is the `stale.labels` shape. The port is
    open and `Keyboard.strike` joins its velocities to the voices, so the
    value varies and the role is fed; the design doc's third addendum records
    the overturn.

    And SLIDE leaves by the identical doctrine, from the other side: the
    colour rule became octave-plus-pressure (the owner's ask), nothing draws
    slide anywhere, and a role nothing draws must go. The core still decodes
    `Voice.slide` for the day a drawing wants Y back.
    """
    names = {bytes(name) for name in Voices().roleNames().values()}
    assert b"velocity" in names and b"velocityKnown" in names
    assert b"slide" not in names


def test_a_reach_back_strike_is_an_update_the_delegates_re_read():
    """The play port can drain after the Haken port in one poll, so a voice
    already on screen gets its velocity corrected — the SAME (channel, note)
    set, so this must be `dataChanged` naming `Velocity` and `VelocityKnown`,
    not a reset. A role left off the list is a value the model has right and
    the delegate never asks for again — the slider-link ring's bug, pinned
    here for the one role that changes after the row exists."""
    model = Voices()
    model.set_voices((voice(note=60),))
    assert read(model)[0][4:6] == (1.0, False)

    changes = emissions(model.dataChanged)
    resets = emissions(model.modelReset)
    corrected = Voice(channel=1, note=60, velocity=41, bend=0.0,
                      pressure=0.5, slide=0.0, started_at=0.0,
                      velocity_known=True)
    model.set_voices((corrected,))
    assert not resets and len(changes) == 1
    assert Voices.Velocity in changes[0][2]
    assert Voices.VelocityKnown in changes[0][2]
    assert read(model)[0][4:6] == (41 / 127.0, True)


# ═══ THE STRIKE AS AN ATTACK ═════════════════════════════════════════════════
#
# `Flare` is the one role that is a function of TIME rather than of the last
# message, so it is the one role a still picture can get wrong. It exists
# because velocity on this instrument is the pressure axis's MOTION — a rate
# sampled as the note begins (docs/VENDOR_DOCUMENTATION §6.1) — where
# `pressure` is a level that goes on moving. A rate drawn as a steady level
# would assert at t+60s that the note is still being struck.


def _struck(velocity: int, *, at: float, known: bool = True) -> Voice:
    """One voice with a known strike, started at `at`."""
    return Voice(channel=2, note=60, velocity=velocity, bend=0.0,
                 pressure=0.0, slide=0.5, started_at=at,
                 velocity_known=known)


def flare_of(model: Voices) -> float:
    return model.data(model.index(0, 0), Voices.Flare)


def test_the_flare_is_full_at_the_onset_and_gone_by_FLARE_S():
    """The whole shape, at three points, on the engine's own clock."""
    model = Voices()
    model.set_voices((_struck(127, at=0.0),), 0.0)
    assert flare_of(model) == pytest.approx(1.0)

    model.set_voices((_struck(127, at=0.0),), Voices.FLARE_S / 2)
    assert 0.0 < flare_of(model) < 1.0

    # EXACTLY at the end, and after it. `at=0.0` rather than a round number
    # plus an offset on purpose: `10.0 + 0.35 - 10.0` is 0.34999999999999964,
    # so a test written that way measures its own cancellation and reports a
    # 1e-31 flare as a failure of the guard.
    model.set_voices((_struck(127, at=0.0),), Voices.FLARE_S)
    assert flare_of(model) == 0.0
    model.set_voices((_struck(127, at=0.0),), Voices.FLARE_S * 3)
    assert flare_of(model) == 0.0


def test_the_flare_decays_MONOTONICALLY_and_front_loads():
    """Quadratic ease-out: it must fall, and be past half before halfway.

    A linear ramp passes the first assertion and fails the second, which is
    the difference between a hit decaying and a level being lowered.
    """
    model = Voices()
    seen = []
    for step in range(11):
        at = 10.0 + Voices.FLARE_S * step / 10.0
        model.set_voices((_struck(127, at=10.0),), at)
        seen.append(flare_of(model))
    assert seen == sorted(seen, reverse=True)
    assert seen[5] < 0.5


def test_the_strike_SCALES_the_flare():
    """A softer strike flares less, at the same age."""
    model = Voices()
    model.set_voices((_struck(127, at=0.0),), 0.0)
    hard = flare_of(model)
    model.set_voices((_struck(32, at=0.0),), 0.0)
    assert 0.0 < flare_of(model) < hard


def test_an_UNMEASURED_strike_NEVER_flares():
    """The Haken port's constant 127 must not fire an attack.

    This is the same refusal `velocity_known` exists for. Drawn off that
    wire, every note ever played would flare identically at full — a fact
    about the wire wearing the appearance of a fact about the hands.
    """
    model = Voices()
    model.set_voices((_struck(127, at=0.0, known=False),), 0.0)
    assert flare_of(model) == 0.0


def test_a_clockless_caller_gets_no_flare_rather_than_a_wrong_one():
    """`set_voices` without `at` is the fixtures' path, and must be inert.

    A model that sampled its own clock would compute an age against a
    `started_at` from a different one and flare for an unbounded time.
    """
    model = Voices()
    model.set_voices((_struck(127, at=1_000.0),))
    assert flare_of(model) == 0.0


def test_the_flare_is_in_MOVED_or_the_delegate_would_never_re_read_it():
    """The scar this list carries is `PageModel.INFLUENCED`: a role left off
    is a value the model has right and the drawing asks for exactly once."""
    assert Voices.Flare in Voices.MOVED


def test_the_flare_CANNOT_push_the_underlay_past_its_measured_ceiling():
    """The contrast proof is `strength <= 0.24`; this is the arithmetic half.

    `measure_underlay_contrast.py` measured a caption at 4.76:1 against a
    worst case of 0.24 alpha and 92px spread. The QML caps with `Math.min`,
    so what has to hold here is that the INPUTS cannot conspire to exceed it
    by more than the cap absorbs — i.e. that flare is bounded 0..1 like
    pressure, and that neither can go negative and buy headroom back.
    """
    model = Voices()
    for velocity, age in ((127, 0.0), (1, 0.0), (127, Voices.FLARE_S * 0.99)):
        model.set_voices((_struck(velocity, at=0.0),), age)
        assert 0.0 <= flare_of(model) <= 1.0


# ── The axis is FIXED, C0..C8 ────────────────────────────────────────────
#
# The owner, 2026-11-30: "all 8 octaves fit without shifting left/right". It
# replaces the whole-octave slide of 2026-09-18 (git history has its tests).


def test_the_axis_is_C0_to_C8_and_constant():
    model = Voices()
    assert (model.pitchLo, model.pitchHi) == (12.0, 108.0)
    assert model.octaves == 9, "eight octaves plus the top C"


@pytest.mark.parametrize("note", [0, 11, 12, 60, 108, 109, 127])
def test_no_note_moves_the_axis(note):
    model = Voices()
    model.set_voices((voice(note=note),))
    model.set_voices((voice(note=note, bend=-1.0),))
    assert (model.pitchLo, model.pitchHi) == (Voices.PITCH_LO, Voices.PITCH_HI)


# ── The note names' stagger ──────────────────────────────────────────────────


def tiers(model: Voices) -> list[int]:
    return [model.data(model.index(row, 0), Voices.Tier)
            for row in range(model.rowCount())]


def chord(*notes):
    return tuple(voice(channel=i + 2, note=n) for i, n in enumerate(notes))


@pytest.mark.parametrize("notes, want", [
    ((60,), [0]),
    ((60, 64, 67), [0, 0, 0]),            # spaced: nothing collides
    ((60, 62), [0, 0]),                   # a whole tone clears LABEL_GAP
    ((60, 61), [0, 1]),                   # a semitone does not
    ((60, 61, 62, 63), [0, 1, 0, 1]),     # a chromatic run alternates
])
def test_a_name_that_would_collide_takes_the_second_line(notes, want):
    model = Voices()
    model.set_voices(chord(*notes))
    assert tiers(model) == want


def test_three_names_inside_two_semitones_overlap_on_the_baseline():
    """Two lines cannot separate three; the third goes back to the baseline
    over its own column rather than somewhere it is not."""
    model = Voices()
    half = 0.5 / BEND_RANGE_SEMITONES
    model.set_voices((voice(channel=2, note=60),
                      voice(channel=3, note=60, bend=half),
                      voice(channel=4, note=61)))
    assert tiers(model) == [0, 1, 0]


def test_the_stagger_follows_PITCH_not_row_order():
    """Rows are in the decoder's order; the stagger walks by pitch."""
    model = Voices()
    model.set_voices(chord(61, 60))
    assert sorted(zip([61, 60], tiers(model))) == [(60, 0), (61, 1)]


def test_a_bend_that_brings_two_names_together_re_staggers():
    model = Voices()
    model.set_voices(chord(60, 64))
    assert tiers(model) == [0, 0]
    moved = emissions(model.dataChanged)
    model.set_voices(chord(60, 64)[:1]
                     + (voice(channel=3, note=64,
                              bend=-3.0 / BEND_RANGE_SEMITONES),))
    assert tiers(model) == [0, 1]
    assert Voices.Tier in moved[-1][2], "a delegate would never re-read it"
