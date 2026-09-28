################################################################################
# test_voice_lane.py — the keyboard, drawn: every sounding note on the arp page.
#
# The lane is a READOUT — no handlers, nothing to press — so the sweeps have
# nothing to say about it and these tests carry the whole burden. They assert
# GEOMETRY off the live items rather than pixels: x must order by pitch and
# height must follow pressure, because those two bindings are the entire
# meaning of the drawing and a lane rendering all its bars at one height would
# still satisfy every count.
#
# The voices are `sample_voices()` — a real moment of a real performance,
# seeded by `tests/surface.py` for every surface — so what is asserted here is
# a shape the panel will actually meet, not a chord this file invented.
################################################################################

import pytest

from osmose.core.keyboard import Voice

from .surface import Surface, run_for, sample_voices


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    built.models.view.go("arp")
    run_for(0.05)
    yield built
    built.close()


def bars(surface):
    """The voice bars, in the order the Repeater made them — model order."""
    from osmose.qt import probe

    return probe.find_all(surface.window, "voiceBar")


def constructed(note, pressure, *, known=False, velocity=127, channel=1):
    """A voice this file built — used ONLY where the point is a contrast the
    real chord cannot supply: the committed four-note moment sits entirely in
    one octave band, and every one of its strikes is measured."""
    return Voice(channel=channel, note=note, velocity=velocity, bend=0.0,
                 pressure=pressure, slide=0.0, started_at=0.0,
                 velocity_known=known)


def test_every_sounding_voice_is_a_bar(surface):
    lane = surface.named("voiceLane")
    assert lane.property("visible")
    assert len(bars(surface)) == len(sample_voices())
    surface.assert_quiet()


def test_x_orders_by_pitch_which_is_the_whole_point(surface):
    """The bars must sit in pitch order left to right. `Voice.pitch` is the
    CONTINUOUS pitch — note plus bend — and the model's rows arrive sorted by
    note, so a lane drawing them out of x order has bound `note` or nothing."""
    drawn = [item.property("x") for item in bars(surface)]
    assert drawn == sorted(drawn)
    assert len(set(drawn)) == len(drawn), "two voices drawn on one x"


def test_height_follows_the_STRIKE_where_it_was_measured(surface):
    """Every voice of the real moment carries a measured velocity (the
    fixture injects real play-port strikes), so the bars must rank by
    VELOCITY — and the moment is one where the velocity ranking DISAGREES
    with the pressure ranking, which is what makes this a test of the right
    binding rather than of either. A lane whose bars all came out one height
    — the role unbound, the ValueWell shape — passes every count and fails
    this."""
    voices = sample_voices()
    assert all(voice.velocity_known for voice in voices)
    velocities = [voice.velocity for voice in voices]
    pressures = [voice.pressure for voice in voices]
    assert max(velocities) - min(velocities) > 12, \
        "the fixture stopped exercising the binding"
    assert velocities.index(max(velocities)) != pressures.index(max(pressures)), \
        "the moment stopped telling the two encodings apart"
    heights = [item.property("height") for item in bars(surface)]
    assert heights[velocities.index(max(velocities))] > \
        heights[velocities.index(min(velocities))]
    assert heights.index(max(heights)) == velocities.index(max(velocities))


def test_an_unmeasured_strike_falls_back_to_pressure_not_to_the_wire_s_127(surface):
    """`velocityKnown` false means the Haken port's constant — a fact about
    the wire, not the hands — and drawing it would put every uncorrelated
    note at full height. The stated fallback is pressure: today's picture.
    Constructed, because the fixture's strikes all correlate."""
    surface.models.voices.set_voices((
        constructed(note=48, pressure=0.2),
        constructed(note=52, pressure=0.8),
    ))
    surface.settle()
    soft, hard = (item.property("height") for item in bars(surface))
    assert hard > soft, "the fallback stopped ranking by pressure"

    lane = surface.named("voiceLane")
    full = 6 + (lane.property("room") - 6)      # stub + level 1.0
    assert hard < full and soft < full, \
        "an unmeasured velocity drew as a fortissimo"


def test_colour_is_the_octave_warmed_by_pressure(surface):
    """The shared rule (`Theme.voiceColour`), read off the live bars: two
    resting notes an octave apart wear DIFFERENT hues, and the same note
    pressed hard moves toward orange — more red than its resting self.
    Constructed, because the committed chord sits entirely in one octave
    band and cannot exercise either contrast."""
    surface.models.voices.set_voices((
        constructed(note=40, pressure=0.0),
        constructed(note=52, pressure=0.0, channel=2),
        constructed(note=64, pressure=1.0, channel=3),
    ))
    surface.settle()
    low, mid, pressed = (item.property("color") for item in bars(surface))
    assert low != mid, "two octaves drew as one colour"
    rest_mid = mid
    # The pressed bar must be warmer than ITS OWN octave's rest colour.
    surface.models.voices.set_voices((constructed(note=64, pressure=0.0),))
    surface.settle()
    rest, = (item.property("color") for item in bars(surface))
    assert pressed.redF() > rest.redF(), "pressure stopped warming the colour"
    assert pressed != rest_mid


def test_the_diffusion_spreads_with_pressure(surface):
    """'Less diffusion when not pressed hard' — the halo behind each bar must
    rank its width by pressure, off the real chord, whose pressures vary."""
    from osmose.qt import probe

    voices = sample_voices()
    pressures = [voice.pressure for voice in voices]
    assert max(pressures) - min(pressures) > 0.1
    spreads = [item.property("spread")
               for item in probe.find_all(surface.window, "voiceHalo")]
    assert len(spreads) == len(voices)
    assert spreads.index(max(spreads)) == pressures.index(max(pressures))
    assert spreads.index(min(spreads)) == pressures.index(min(pressures))


def test_the_count_readout_agrees(surface):
    count = surface.named("voiceCount")
    assert count.property("visible")
    assert count.property("text") == f"{len(sample_voices())} VOICES"


def test_off_the_arp_page_no_delegate_exists_at_all(surface):
    """The Repeater's model is gated on the lane's EFFECTIVE visibility.
    `ArpPage` is instantiated whatever page is showing and an invisible
    delegate still re-evaluates on `dataChanged` — so playing on the FX page
    would otherwise re-bind bars nobody can see at up to sixty a second."""
    assert bars(surface)
    surface.models.view.go("fx")
    surface.settle()
    assert not bars(surface)

    # ...and coming back re-makes them from the model that kept updating.
    surface.models.view.go("arp")
    surface.settle()
    assert len(bars(surface)) == len(sample_voices())


def test_the_help_block_taking_the_band_hides_the_lane_and_shutting_it_returns(surface):
    """The stated compression rule: below `minimumWidth` the lane says nothing
    rather than drawing an 88-key axis in a sliver. Hiding is the design's own
    words — the help block is setup text — and it must REVERSE."""
    lane = surface.named("voiceLane")
    help_block = surface.named("arpHelp")
    assert lane.property("visible")

    help_block.setProperty("open", True)
    run_for(0.05)
    assert lane.property("width") < lane.property("minimumWidth")
    assert not lane.property("visible")

    help_block.setProperty("open", False)
    run_for(0.05)
    assert lane.property("visible")
    surface.assert_quiet()


# ── The axis slides, and the ruler has to come with it ───────────────────


def ruler(surface):
    """What the lane's ruler SAYS, tick by tick, left to right."""
    from osmose.qt import probe

    return [item.property("text")
            for item in probe.find_all(surface.window, "octaveLabel")]


def test_the_ruler_FOLLOWS_the_axis(surface):
    """THE GATE THIS WHOLE FEATURE NEEDED, and the one nothing else gives.

    `VoiceLane.qml` carried three copies of a fixed origin — `octaves: 7`,
    `24 + index * 12`, and `"C" + (index + 1)` with a comment explaining its
    own off-by-one. All three were correct while the axis could not move.
    Once it slides (2026-09-18), the bars and the glow move and an unfixed
    ruler stays put, labelling C1 where C3 now stands — and every other test
    in this suite still passes, because none of them reads a tick's own text.
    """
    surface.models.view.go("arp")
    surface.settle()
    assert ruler(surface) == ["C1", "C2", "C3", "C4", "C5", "C6", "C7"]

    # ...a note under the floor slides the window down one octave.
    surface.models.voices.set_voices((constructed(note=23, pressure=0.5),))
    surface.settle()
    assert surface.models.voices.shift == -1, "the fixture stopped shifting"
    assert ruler(surface) == ["C0", "C1", "C2", "C3", "C4", "C5", "C6"]

    # ...and home again when the hands come off.
    surface.models.voices.set_voices(())
    surface.settle()
    assert ruler(surface) == ["C1", "C2", "C3", "C4", "C5", "C6", "C7"]


def test_the_axis_REACHES_QML_after_a_shift(surface):
    """`pitchLo`/`pitchHi` were `Property(..., constant=True)`, and QML reads
    a constant property exactly ONCE. Left that way the Python would shift,
    every test in test_voices_model.py would pass, and all three drawings
    would go on using the axis they read at load — with nothing failing
    anywhere. Read off the LIVE items, which is the only place that shows."""
    from osmose.qt import probe
    from osmose.qt.models.voices import Voices

    surface.models.view.go("arp")
    surface.settle()
    lane = surface.named("voiceLane")
    assert lane.property("pitchLo") == Voices.PITCH_LO

    surface.models.voices.set_voices((constructed(note=23, pressure=0.5),))
    surface.settle()
    assert lane.property("pitchLo") == Voices.PITCH_LO - 12, \
        "the shift never reached QML — is the property still constant=True?"
    assert lane.property("pitchHi") == Voices.PITCH_HI - 12

    # ...and every drawing that shares the axis agrees about where it is.
    for name in ("voiceUnderlay", "voiceNotes"):
        item = probe.find(surface.window, name)
        assert item.property("pitchLo") == lane.property("pitchLo"), name
        assert item.property("pitchHi") == lane.property("pitchHi"), name


def test_a_shifted_note_is_drawn_INSIDE_the_lane_not_pinned_to_its_edge(surface):
    """What the shift is FOR. Before it, a note under the axis clamped to the
    floor and sat there — visible and wrong-looking, which was the honest
    state when the window could not move. Now the window comes to it."""
    surface.models.view.go("arp")
    surface.models.voices.set_voices((constructed(note=23, pressure=0.5),))
    surface.settle()
    bar, = bars(surface)
    lane = surface.named("voiceLane")
    left = lane.property("plotLeft")
    assert bar.property("x") > left + 4, "the note is still pinned to the end"
