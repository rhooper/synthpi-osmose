################################################################################
# test_voice_underlay.py — the live MPE voices as light behind whatever page.
#
# The underlay is the voice lane's sibling with the opposite brief: no axis, no
# labels, no legend — presence, under every page, only while notes are down.
# Like the lane it is a READOUT with no handlers, so the sweeps have nothing to
# say about it and these tests carry the whole burden. What is pinned here and
# nowhere else:
#
#   * WHERE IT SITS — first in the shell's paint order. The control tiles are
#     GLASS as of 2026-08-03, so the order is no longer the whole legibility
#     argument (VoiceUnderlay.qml's header carries the measured budget) — but
#     it is still what keeps the layer UNDER the tiles rather than washed
#     over them. No unit test of the component can see its stacking.
#   * WHAT IT COSTS IDLE — nothing sounding must mean NO delegates, not
#     invisible ones, because an invisible delegate still re-binds on
#     `dataChanged` at up to sixty a second.
#   * THE FADE IS FREEZABLE — its one Behavior's duration is `Theme.ease*`-fed,
#     so `freeze_animations` reaches it. A local constant here is the offline
#     notice's bug over again, and the frozen-surface walk only catches an
#     animation RUNNING during its settle — a count that never changes in that
#     test means this file has to pin the duration itself.
#
# The voices are `sample_voices()` — a real moment of a real performance — and
# the replay test drives the real capture through the real decoder, because a
# constructed fixture is only as true as the belief that built it and this
# stream's beliefs have been wrong before.
################################################################################

import mido
import pytest

from osmose.core.keyboard import Keyboard, Voice
from osmose.qt.models.voices import Voices

from . import corpus
from .surface import Surface, run_for, sample_voices


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    # A page that is NOT the arp page, which is the point: the lane already
    # draws voices there, and the underlay's whole reason to exist is every
    # other page.
    built.models.view.go("fx")
    run_for(0.05)
    yield built
    built.close()


def glows(surface):
    """The glow columns, in the order the Repeater made them — model order."""
    from osmose.qt import probe

    return probe.find_all(surface.window, "voiceGlow")


def test_every_sounding_voice_glows_behind_a_page_that_is_not_the_arp(surface):
    underlay = surface.named("voiceUnderlay")
    assert underlay.property("visible")
    assert len(glows(surface)) == len(sample_voices())
    surface.assert_quiet()


def test_it_is_the_first_thing_painted_so_everything_covers_it(surface):
    """The stacking IS the design: first child of the shell, so every tile
    paints over it — through the tiles' glass the glow reads as light BEHIND
    the control. An underlay declared later in the file would sit OVER the
    pages and read as a wash across every control, text included — and
    nothing else would fail."""
    shell = surface.named("appShell")
    first = shell.childItems()[0]
    assert first.objectName() == "voiceUnderlay"


def test_x_orders_by_pitch_on_the_lane_s_own_axis(surface):
    """Same assertion as the lane's, same reason: `pitch` is the CONTINUOUS
    pitch and the rows arrive sorted by note, so glows out of x order have
    bound `note` or nothing. The two drawings share one axis so a note
    glows here under where its bar stands there."""
    drawn = [item.property("x") for item in glows(surface)]
    assert drawn == sorted(drawn)
    assert len(set(drawn)) == len(drawn), "two voices glowing on one x"


def test_strength_follows_pressure(surface):
    """Pressure is BRIGHTNESS here, same as it always was — the 2026-08-10
    port of the lane's own HEIGHT feature (see test_height_follows_the_
    STRIKE_where_it_was_measured below) rides ALONGSIDE `strength`, not in
    place of it, so both channels move with the hands at once now.
    `strength` is a held property so this can rank two real voices without
    counting pixels — a layer whose glows all came out one intensity would
    pass every count and fail this."""
    voices = sample_voices()
    pressures = [voice.pressure for voice in voices]
    assert max(pressures) - min(pressures) > 0.1, \
        "the fixture stopped exercising the binding"
    strengths = [item.property("strength") for item in glows(surface)]
    assert strengths[pressures.index(max(pressures))] > \
        strengths[pressures.index(min(pressures))]


def constructed(note, pressure, *, known=False, velocity=127, channel=1):
    """`test_voice_lane.py`'s own helper, mirrored — the point, both places,
    is a contrast the real chord cannot supply."""
    return Voice(channel=channel, note=note, velocity=velocity, bend=0.0,
                 pressure=pressure, slide=0.0, started_at=0.0,
                 velocity_known=known)


def test_height_follows_the_STRIKE_where_it_was_measured(surface):
    """The lane's own test, ported 2026-08-10 alongside the feature itself:
    every voice of the real moment carries a measured velocity, so the
    columns must rank by VELOCITY — at a moment where the velocity ranking
    DISAGREES with the pressure ranking, which is what makes this a test of
    the right binding rather than of either. A layer whose columns all
    came out one height passes every count and fails this."""
    voices = sample_voices()
    assert all(voice.velocity_known for voice in voices)
    velocities = [voice.velocity for voice in voices]
    pressures = [voice.pressure for voice in voices]
    assert max(velocities) - min(velocities) > 12, \
        "the fixture stopped exercising the binding"
    assert velocities.index(max(velocities)) != pressures.index(max(pressures)), \
        "the moment stopped telling the two encodings apart"
    heights = [item.property("height") for item in glows(surface)]
    assert heights[velocities.index(max(velocities))] > \
        heights[velocities.index(min(velocities))]
    assert heights.index(max(heights)) == velocities.index(max(velocities))


def test_an_unmeasured_strike_falls_back_to_pressure_not_to_the_wire_s_127(surface):
    """`velocityKnown` false means the Haken port's constant — a fact about
    the wire, not the hands — and drawing it would put every uncorrelated
    note at full height. The stated fallback is pressure, the identical
    rule the lane's own bars follow."""
    surface.models.voices.set_voices((
        constructed(note=48, pressure=0.2),
        constructed(note=52, pressure=0.8),
    ))
    surface.settle()
    soft, hard = (item.property("height") for item in glows(surface))
    assert hard > soft, "the fallback stopped ranking by pressure"

    underlay = surface.named("voiceUnderlay")
    full = underlay.height()      # stub + level 1.0 * (height - stub) == height
    assert hard < full and soft < full, \
        "an unmeasured velocity drew as a fortissimo"


def test_the_diffusion_spreads_with_pressure(surface):
    """'Less diffusion when not pressed hard': a barely-held note is a tight
    line of light, a hard-pressed one a wide glow. `spread` is a held
    property for `strength`'s reason — ranked off the real chord, whose
    pressures vary."""
    voices = sample_voices()
    pressures = [voice.pressure for voice in voices]
    assert max(pressures) - min(pressures) > 0.1, \
        "the fixture stopped exercising the binding"
    spreads = [item.property("spread") for item in glows(surface)]
    assert spreads.index(max(spreads)) == pressures.index(max(pressures))
    assert spreads.index(min(spreads)) == pressures.index(min(pressures))


def test_the_two_drawings_answer_ONE_colour_rule(surface):
    """The lane and the underlay both ask `Theme.voiceColour`, and this reads
    the LIVE items to prove it — a copy of the rule in either file would
    agree today and drift the day somebody edits one of them, making the
    same note two different things on two parts of one panel. The arp page
    is where both render at once."""
    surface.models.view.go("arp")
    surface.settle()
    from osmose.qt import probe

    bars = probe.find_all(surface.window, "voiceBar")
    for bar, glow in zip(bars, glows(surface), strict=True):
        assert bar.property("color") == glow.property("voiceColour")


def test_nothing_sounding_means_no_delegates_not_invisible_ones(surface):
    """Idle must be FREE. `Voices.count === 0` has to empty the Repeater —
    an underlay that merely went transparent would keep ≤12 delegates
    re-binding at up to sixty a second on every page, which is exactly the
    cost the model gate exists to refuse."""
    assert glows(surface)
    surface.models.voices.set_voices(())
    surface.settle()
    assert not surface.named("voiceUnderlay").property("visible")
    assert not glows(surface)

    # ...and the first note brings it back.
    surface.models.voices.set_voices(sample_voices())
    surface.settle()
    assert surface.named("voiceUnderlay").property("visible")
    assert len(glows(surface)) == len(sample_voices())
    surface.assert_quiet()


def test_browsing_gates_the_light_off_covered_is_not_free(surface):
    """The browser's wash is opaque over the whole panel, so an underlay left
    live there would be delegates re-binding under a picture nobody can see
    through. The gate must REVERSE with the page."""
    assert glows(surface)
    surface.models.view.go("presets")
    surface.settle()
    assert not glows(surface)

    surface.models.view.go("fx")
    surface.settle()
    assert len(glows(surface)) == len(sample_voices())
    surface.assert_quiet()


def test_the_arp_page_keeps_its_lane_and_gains_the_light(surface):
    """The owner's words: the KEYS lane stays as it is. Both drawings render
    on the arp page — the lane as the readout, the underlay as presence —
    and they agree about how many notes are sounding."""
    from osmose.qt import probe

    surface.models.view.go("arp")
    surface.settle()
    bars = probe.find_all(surface.window, "voiceBar")
    assert len(bars) == len(sample_voices())
    assert len(glows(surface)) == len(sample_voices())
    surface.assert_quiet()


def test_the_two_drawings_bind_the_model_s_one_axis(surface):
    """The lane and the underlay deliberately share one pitch axis — C0..C8,
    the keybed plus two octaves each side, homed on `Voices` — so a note glows
    under the page exactly
    where its bar stands on the lane. Read off the LIVE items, not the QML
    text: a local `pitchLo: 36` in either file would agree today and drift
    the day somebody edits one of them, and every count and order test
    would keep passing."""
    from osmose.qt.models.voices import Voices

    surface.models.view.go("arp")
    surface.settle()
    lane = surface.named("voiceLane")
    underlay = surface.named("voiceUnderlay")
    for item in (lane, underlay):
        assert item.property("pitchLo") == Voices.PITCH_LO
        assert item.property("pitchHi") == Voices.PITCH_HI


def test_the_fade_is_fed_by_the_ease_the_freeze_reaches(surface):
    """The arrival fade's duration must be zero on a frozen surface. The
    frozen-surface walk (`test_a_frozen_surface_has_NOTHING_still_moving_in
    _it`) only catches an animation RUNNING during its settle, and the count
    never changes there — so a local `duration: 180` would pass it and put
    the offline notice's bug back. This surface is frozen by default, so the
    binding is proven by reading it."""
    underlay = surface.named("voiceUnderlay")

    def animations(node):
        for child in node.children():
            if "Animation" in child.metaObject().className():
                yield child
            yield from animations(child)

    found = list(animations(underlay))
    assert found, "the arrival fade's animation is not in the tree"
    assert all(a.property("duration") == 0 for a in found), (
        "an animation in the underlay holds a duration freeze_animations "
        "could not zero — a local constant is the offline notice's bug")


def test_REAL_a_performance_flows_to_the_glass(surface):
    """The committed Haken-port capture, through the real decoder, into the
    model, counted on the glass — sampled at note events, which is when the
    delegate set changes. The captures do NOT end with hands off the keyboard
    (the recorder stopped first), so the empty end state is driven by
    `release_all`, which is what a recall really does."""
    data = corpus.load("keyboard-mpe-haken")
    keys = Keyboard()
    moments = []
    for at, raw in data["messages"]:
        message = mido.Message.from_bytes(bytes(raw))
        if message.type in ("note_on", "note_off"):
            moments.append(keys.voices())
        keys.feed(message, at)

    assert len(moments) >= 8, "the capture stopped exercising the replay"
    # Eight spread through the performance rather than every event: the model
    # side is already driven over all four captures message by message
    # (test_voices_model), and what is under test here is the JOIN to the
    # delegates, which needs a settle per sample.
    step = max(1, len(moments) // 8)
    for picture in moments[::step]:
        surface.models.voices.set_voices(picture)
        surface.settle(0.01)
        drawn = glows(surface)
        assert len(drawn) == len(picture)
        xs = [item.property("x") for item in drawn]
        assert xs == sorted(xs)

    keys.release_all()
    surface.models.voices.set_voices(keys.voices())
    surface.settle(0.01)
    assert not glows(surface)
    assert not surface.named("voiceUnderlay").property("visible")
    surface.assert_quiet()


# ═══ THE STRIKE REACHES THE PIXELS ═══════════════════════════════════════════
#
# `test_voices_model.py` pins the flare's SHAPE. It cannot say the value is
# attached to anything — this repository has shipped a whole correct chain
# with its top end unbound (every control honoured `staleValues` and nothing
# bound it, so no stale value could ever be hidden). These two read the live
# tree instead.


def _flare_now(surface, velocity_known=True):
    """One struck voice, published at its own onset, into the live surface."""
    voice = Voice(channel=2, note=60, velocity=127, bend=0.0, pressure=0.0,
                  slide=0.5, started_at=100.0, velocity_known=velocity_known)
    surface.models.voices.set_voices((voice,), 100.0)
    run_for(0.05)
    return voice


def test_the_flare_LIFTS_the_glow_and_the_binding_is_actually_attached(surface):
    """The same voice, at onset and after the flare, differs on screen.

    `pressure` is held at 0.0 throughout, so `strength` can only move if the
    flare reached the delegate: a binding that read `undefined` would give
    `Math.min(0.24, NaN)` = NaN and fail the ordering rather than passing
    quietly.
    """
    _flare_now(surface)
    struck = [item.property("strength") for item in glows(surface)]
    assert len(struck) == 1

    settled = Voice(channel=2, note=60, velocity=127, bend=0.0, pressure=0.0,
                    slide=0.5, started_at=100.0, velocity_known=True)
    surface.models.voices.set_voices((settled,), 100.0 + Voices.FLARE_S)
    run_for(0.05)
    after = [item.property("strength") for item in glows(surface)]

    assert struck[0] == pytest.approx(0.24), "a full strike should reach the cap"
    assert after[0] < struck[0], "the flare never reached the drawing"
    assert after[0] == pytest.approx(0.06), "and the floor is pressure's alone"


def test_the_flare_NEVER_pushes_past_the_measured_contrast_CEILING(surface):
    """0.24 is not a style choice — `measure_underlay_contrast.py` measured a
    caption at 4.76:1 against it. The hardest possible case is a note struck
    flat out AND pressed flat out, which without the cap would be 0.42."""
    worst = Voice(channel=2, note=60, velocity=127, bend=0.0, pressure=1.0,
                  slide=0.5, started_at=100.0, velocity_known=True)
    surface.models.voices.set_voices((worst,), 100.0)
    run_for(0.05)
    assert [item.property("strength") for item in glows(surface)] == \
        [pytest.approx(0.24)]


def test_the_flare_WIDENS_the_column_as_well_as_brightening_it(surface):
    """The owner asked for the attack to read more strongly, and spread is the
    half that costs nothing: 45px (NARROWED 2026-11-30 from 60, which was
    narrowed from 92 — the owner's own asks both times) is already the worst case `measure_underlay_contrast.py`
    measured a caption against, so capping here spends headroom exactly as
    the brightness cap does."""
    voice = Voice(channel=2, note=60, velocity=127, bend=0.0, pressure=0.0,
                  slide=0.5, started_at=100.0, velocity_known=True)
    surface.models.voices.set_voices((voice,), 100.0)
    run_for(0.05)
    struck = [item.property("spread") for item in glows(surface)]

    surface.models.voices.set_voices((voice,), 100.0 + Voices.FLARE_S)
    run_for(0.05)
    settled = [item.property("spread") for item in glows(surface)]

    assert struck[0] > settled[0], "the strike did not widen the column"
    assert settled[0] == pytest.approx(15), "and it relaxes to pressure's own"


def test_neither_half_of_the_flare_can_pass_its_MEASURED_ceiling(surface):
    """Struck flat out AND pressed flat out — 0.42 and 75px uncapped."""
    worst = Voice(channel=2, note=60, velocity=127, bend=0.0, pressure=1.0,
                  slide=0.5, started_at=100.0, velocity_known=True)
    surface.models.voices.set_voices((worst,), 100.0)
    run_for(0.05)
    glow = glows(surface)[0]
    assert glow.property("strength") == pytest.approx(0.24)
    assert glow.property("spread") == pytest.approx(45)
