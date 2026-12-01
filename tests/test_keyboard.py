################################################################################
# test_keyboard.py — the MPE stream, decoded into a live picture.
#
# ─── WHAT IS REAL HERE, AND WHAT IS INVENTED ─────────────────────────────────
#
# THIS PROJECT HAS NEVER CAPTURED A NOTE-ON. Not one, in any committed file:
# the four corpus scenarios and the two dump fixtures — generated since
# 2026-09-28, to the shape of the real captures — contain zero 0x90. So every test below that starts a note starts it from a
# message THIS FILE BUILT, and a constructed fixture can only ever be as true as
# the belief that built it. Read those as "the decoder does what its author
# meant", never as "the instrument does this".
#
# WHAT IS REAL IS THE GESTURE, AND IT WAS ALREADY IN THE TREE. The capture
# this suite once ran on was taken with a key held down, and nobody had read
# its channel-2 traffic as such. That finger is `fixtures/gesture-key-release-
# haken.json` now — 324 messages, the owner's own — and
# `fixtures/config-dump-alpha.json` carries it interleaved through a generated
# dump the way the original did: 340 of its 952 messages are channel 2 (the
# finger, and the device's own 16-message member-channel setup). In wire
# order they are one complete gesture:
#
#     cc87=50  cc74=59        <- ccFracXYZ, then Y: the LSB PREFIXES its value
#     cc87=25  cc74=57
#     bend lsb=42 msb=59      <- pitch, drifting down
#     ...  334 more ...
#     bend lsb=16 msb=56
#     note_off ch2 note 60    <- the key is released
#     chanpress ch2 0         <- ...and the pressure falls to nothing
#
# Middle C on member channel 2, Y sliding 59 -> 30, channel pressure decaying
# 18 -> 0, and `ccFracXYZ` (CC 87) in front of every Y and every pressure. The
# tests marked REAL below replay those exact bytes. They are the only evidence
# this project has about what the keyboard puts on the wire, and they are
# evidence about the RELEASE of a note rather than its start: the capture opened
# with the key already down.
#
# THE SECOND THING IS THE NEGATIVE. The corpus's four scenarios are ~6,700
# messages of pure protocol — thousands of them channel-16 poly key pressure,
# which is `sData`, the bulk carrier, and shares a status byte with per-note
# aftertouch. Replaying all four through the decoder must produce NOT ONE
# voice. That is the test that would have caught the obvious implementation,
# and it is driven by bytes — this project's own encoders' since 2026-09-28,
# spelling the wire the way the instrument was measured to — rather than by a
# belief about them.
################################################################################

import collections
import json
from pathlib import Path

import mido
import pytest

from osmose.core.keyboard import (
    BEND_RANGE_SEMITONES,
    CC_ALL_NOTES_OFF,
    CC_ALL_SOUND_OFF,
    Keyboard,
)

from . import corpus

FIXTURES = Path(__file__).parent / "fixtures"


def messages(name: str) -> list[mido.Message]:
    """A flat dump fixture, as messages in wire order."""
    raw = json.loads((FIXTURES / f"{name}.json").read_text())
    return [mido.Message.from_bytes(bytes(b)) for b in raw]


@pytest.fixture(scope="module")
def gesture() -> list[mido.Message]:
    """The real capture with a key held down. See the header."""
    return messages("config-dump-alpha")


# Shorthands. `channel` is zero-based throughout, as mido has it — member
# channel 2 in the documentation is channel=1 here, which is the one place this
# file could quietly be off by one, so it is written out at every call site.
def note_on(channel=1, note=60, velocity=100):
    return mido.Message("note_on", channel=channel, note=note, velocity=velocity)


def note_off(channel=1, note=60):
    return mido.Message("note_off", channel=channel, note=note, velocity=0)


# ── The negative, driven by the corpus's protocol messages ────────────────────

@pytest.mark.parametrize("scenario", corpus.scenarios())
def test_REAL_no_protocol_traffic_is_ever_mistaken_for_playing(scenario):
    """A whole corpus scenario must produce not one voice.

    This is the test that earns the decoder its place on the hot path. A dump
    is ~600 channel-16 poly key pressures — `sData`, the bulk carrier — and
    poly key pressure is ALSO how a keyboard reports per-note aftertouch. Same
    status nibble, opposite meaning, and only the channel separates them. Get
    that wrong and every idle poll paints six hundred phantom notes.

    Driven by the committed captures rather than by four messages this file
    chose, because the traffic that would fool a decoder is the traffic nobody
    thinks to construct.
    """
    keys = Keyboard()
    for at, raw in corpus.load(scenario)["messages"]:
        keys.feed(mido.Message.from_bytes(bytes(raw)), at)

    assert keys.voices() == ()
    assert keys.notes_played == 0


# ── The positive, driven by four captures of somebody playing ────────────────
#
# THE HEADER ABOVE IS OUT OF DATE BY DESIGN, and it is left standing because
# what it says was true for the whole life of this project until 2026-08-02:
# there was no captured note-on anywhere, so every note this file starts, it
# started itself. There are 437 of them now, in `fixtures/keyboard/`, and the
# tests below are the first assertions in this repository about what the
# instrument does at the START of a note rather than at the end of one.
#
# The captures are two ports x two `External MIDI Mode` settings, taken minutes
# apart by the same hands. That crossing is the whole point — it is what
# separates a property of the PORT from a property of the MODE, and the answer
# was not the one this project had assumed.

MEASURED = {
    # name                     port    lowest highest  distinct  strike velocities
    "keyboard-mpe-haken":     ("haken", 2, 13,  1, 127, 127),
    "keyboard-classic-haken": ("haken", 2, 13,  1, 127, 127),
    "keyboard-mpe-play":      ("play",  2, 16, 40,   5, 127),
    "keyboard-classic-play":  ("play",  1,  1, 47,  10, 127),
}


def test_the_performances_are_readable_and_say_what_they_are():
    """Non-vacuity, and the reason they are not corpus members.

    A performance contains no dump at all, so `corpus.scenarios()` — which
    several tests assert the exact shape of — must not include them. See
    `tests/corpus.py`'s header; putting them in one directory failed three
    assertions at once and every one of them was right.
    """
    assert corpus.performances() == sorted(MEASURED)
    assert not set(corpus.performances()) & set(corpus.scenarios())


@pytest.mark.parametrize("scenario", sorted(MEASURED))
def test_REAL_the_PORT_decides_velocity_and_the_mode_does_not(scenario):
    """The finding that cost a session at the instrument, pinned to the bytes.

    Expressive E's own MPE page says "Triggering a key -> Velocity". Three
    hundred note-ons off the Haken port say 127, every time. **Both are true**,
    about different ports, and neither claim named one — which is the general
    lesson worth more than the fact: when two sources disagree about a device
    with more than one interface, suspect the interface first.

        External MIDI Mode      Haken 28:1              Play 28:0
        MPE                 ch 2-13, vel 127 fixed  ch 2-16, vel 5..127
        classic MIDI        ch 2-13, vel 127 fixed  ch 1,    vel 10..127

    Read down the columns rather than across the rows: the port is constant and
    the mode changes nothing about it. `External MIDI Mode` does not reach the
    Haken port at all, and the two ports do not even agree on the MPE zone —
    twelve member channels against fifteen.
    """
    port, lowest, highest, distinct, quietest, loudest = MEASURED[scenario]
    data = corpus.load(scenario)
    assert data["port"].endswith("28:1" if port == "haken" else "28:0")

    channels, velocities = set(), set()
    for _at, raw in data["messages"]:
        message = mido.Message.from_bytes(bytes(raw))
        if message.type == "note_on" and message.velocity:
            channels.add(message.channel + 1)   # 1-based, as the docs have it
            velocities.add(message.velocity)

    assert channels, "a performance with no note-on in it proves nothing"
    assert (min(channels), max(channels)) == (lowest, highest)
    assert len(velocities) == distinct
    assert (min(velocities), max(velocities)) == (quietest, loudest)


@pytest.mark.parametrize("scenario", sorted(MEASURED))
def test_REAL_the_RELEASE_carries_velocity_on_the_same_port_the_strike_does(scenario):
    """...and it is the same port, which is what makes it a property of the wire.

    Not a separate finding so much as the same one confirmed from the other
    end. If the Haken port's fixed 127 were about how the keybed measures a
    STRIKE — it senses pressure rather than hammer speed, so one value for
    every note is a plausible finding rather than a bad take — then the release
    would be free to vary. It does not: the Haken port sends note-off velocity
    0, always, in 305 releases, while the play port spreads it over 30 and 42
    values from the same hands. Whatever the port is doing, it is doing it to
    velocity as a whole.
    """
    releases = {mido.Message.from_bytes(bytes(raw)).velocity
                for _at, raw in corpus.load(scenario)["messages"]
                if raw[0] & 0xF0 == 0x80}
    assert releases
    if MEASURED[scenario][0] == "haken":
        assert releases == {0}
    else:
        assert len(releases) > 20 and max(releases) > 0


@pytest.mark.parametrize("scenario", sorted(MEASURED))
def test_REAL_the_decoder_survives_a_whole_performance(scenario):
    """437 real note-ons through the decoder, which had never seen one.

    This asserts the shape of the result rather than its detail — every voice
    accounted for, nothing sounding that was never struck, and the counts
    agreeing — because the detail is what the two tests above are for. What it
    covers that they cannot is the decoder itself meeting real timing, real
    polyphony and the `ccFracXYZ` prefix arriving in front of real values.
    """
    keys = Keyboard()
    started = 0
    for at, raw in corpus.load(scenario)["messages"]:
        message = mido.Message.from_bytes(bytes(raw))
        if message.type == "note_on" and message.velocity:
            started += 1
        keys.feed(message, at)
        assert len(keys.voices()) <= started

    assert keys.notes_played == started
    for voice in keys.voices():
        assert 0 <= voice.note <= 127
        assert 0.0 <= voice.pressure <= 1.0
        assert 0.0 <= voice.slide <= 1.0
        assert -1.0 <= voice.bend <= 1.0


def test_REAL_THE_PLAY_PORT_BUYS_ITS_VELOCITY_WITH_RESOLUTION():
    """NEITHER PORT IS A SUPERSET OF THE OTHER, which the velocity table hides.

    "The play port has real velocity" reads as *the play port is the better
    one*. Count the control changes in the same four files and it is a trade:

        keyboard-mpe-haken       cc 74 x1446, cc 87 x6346, cc 82, cc 111
        keyboard-classic-haken   cc 74 x2105, cc 87 x5103, cc 82, cc 111
        keyboard-mpe-play        cc 74 x1875   <- no cc 87 anywhere
        keyboard-classic-play    (none at all) <- no cc 74 either

    CC 87 is `ccFracXYZ`, the 14-bit fraction that PREFIXES the value it
    refines. It is on the Haken port in both modes and on the play port in
    neither — so Y and pressure are 7-bit there, and the Haken port is the only
    place this instrument's full expression resolution exists. `classic MIDI`
    on the play port sends no control change whatsoever: notes, channel
    pressure and a little bend on channel 1, which is plain MIDI 1.0 and
    exactly what asking for classic MIDI ought to mean.

    So the honest summary is that the Haken port carries EXPRESSION and the
    play port carries VELOCITY, and an application that wants both has to open
    both — which is why `core/keyboard.py` is fed from every port and decides
    by message type. It is also why `wire/ports.py` opening the keys transport
    `discard=True` matters: that is the only source of velocity this instrument
    produces, and the app drains it unparsed.
    """
    fractions, slides = {}, {}
    for scenario in corpus.performances():
        seen = collections.Counter()
        for _at, raw in corpus.load(scenario)["messages"]:
            if raw[0] & 0xF0 == 0xB0:
                seen[raw[1]] += 1
        fractions[scenario] = seen[87]
        slides[scenario] = seen[74]

    assert fractions["keyboard-mpe-haken"] > 1000
    assert fractions["keyboard-classic-haken"] > 1000
    assert fractions["keyboard-mpe-play"] == 0
    assert fractions["keyboard-classic-play"] == 0

    assert slides["keyboard-mpe-play"] > 1000, "the play port does send Y in MPE"
    assert slides["keyboard-classic-play"] == 0, "...and nothing at all in classic"


def test_THE_ENGINE_CAN_ALLOCATE_A_VOICE_ONTO_CHANNEL_16():
    """...and excluding only POLY PRESSURE there turns out to be exactly right.

    Measured 2026-08-02: a plain channel-1 note-on sent to the HAKEN port is
    accepted by the sound engine, which allocates it to a member channel and
    echoes the whole gesture back. Across three runs those channels were
    5, 6, 7, 8, 10, 11, 14, 15 and **16** — the EaganMatrix configuration
    channel, which the keybed has never touched and never will.

    So `CH_CONFIG` is a channel this decoder must read BOTH ways at once: poly
    key pressure on it is `sData`, the configuration bulk carrier, and never a
    finger — while a note-on, a channel pressure and a CC 74 on the very same
    channel are a voice. `core/keyboard.py` excludes exactly one status byte
    there and nothing else, which was written when the only known ch16 traffic
    was protocol, and is what makes this work.

    IT WOULD HAVE BEEN NATURAL TO EXCLUDE THE WHOLE CHANNEL. That reads as the
    safe, conservative choice — "channel 16 is the protocol, leave it alone" —
    and it would have silently dropped one voice in every eight the moment this
    application played a note. The narrow exclusion was not obviously better at
    the time; it is now.
    """
    echo = [                                    # exactly what came back
        mido.Message("aftertouch", channel=15, value=127),
        mido.Message("pitchwheel", channel=15, pitch=0),
        mido.Message("control_change", channel=15, control=74, value=64),
        mido.Message("note_on", channel=15, note=60, velocity=127),
    ]
    keys = Keyboard()
    for index, message in enumerate(echo):
        keys.feed(message, index * 0.01)

    assert keys.notes_played == 1
    voice, = keys.voices()
    assert (voice.channel, voice.note, voice.velocity) == (15, 60, 127)
    assert voice.pressure == 1.0

    # ...and the bulk carrier on the SAME channel is still not a finger.
    #
    # FED INTO `keys` AND NOT INTO A FRESH DECODER, and that is the whole of
    # what this half asserts. It used to build a `quiet = Keyboard()` and push
    # fifty `polytouch` messages through it — which is satisfied by `_moved`'s
    # `if not self._holding(channel): return False` one guard BELOW the
    # `CH_CONFIG` branch, so the branch this test is named for was never
    # reached. MEASURED 2026-08-03: the `CH_CONFIG` exclusion deleted outright
    # and the whole repository passed, 1682 tests.
    #
    # The state that reaches it is the one this test has already built — a
    # voice sounding ON channel 16 — because only then is `_holding` true and
    # only then does the narrow exclusion do any work. That is also the exact
    # combination the docstring above says it exists for: the engine allocates
    # a voice onto the configuration channel AND a dump arrives.
    #
    # `last_played_at` IS THE OBSERVABLE, not `voices()`. The voice is supposed
    # to still be there; what must not happen is six hundred `sData` messages
    # counting as somebody playing — which presents as *a panel that never
    # dims*, and nobody traces that back to a MIDI decoder.
    was_playing_at = keys.last_played_at
    for index in range(50):
        keys.feed(mido.Message("polytouch", channel=15, note=60, value=100),
                  10.0 + index * 0.01)

    assert keys.last_played_at == was_playing_at, (
        "a configuration dump on channel 16 counted as playing — the sData "
        "exclusion is gone, and the symptom is a panel that never dims")
    assert keys.notes_played == 1, "and it must not have invented a note either"


def test_REAL_a_performance_carries_no_configuration_at_all():
    """Why these are not corpus members, stated as a fact about the bytes.

    A conversation scenario is ~600 channel-16 poly key pressures and a
    `ccStream` to say what they are. A performance has neither, in any of the
    four — so a test that walks the corpus asserting things about dumps would
    be walking files that contain none, and one that walks it asserting NO
    voices would be walking files that are nothing but.
    """
    for scenario in corpus.performances():
        for _at, raw in corpus.load(scenario)["messages"]:
            assert raw[0] != 0xAF, f"{scenario} carries sData"


def test_REAL_the_config_dumps_that_carry_no_gesture_produce_nothing():
    """The other dump fixture was captured with nobody touching the keyboard.

    Its twin IS a gesture, so this pair is the control: the same decoder, the
    same kind of file, and the difference between them is a person's hand.
    """
    keys = Keyboard()
    for index, message in enumerate(messages("config-dump-beta-formulas")):
        keys.feed(message, index * 0.001)
    assert keys.voices() == ()
    assert keys.notes_played == 0


# ── The gesture, replayed ─────────────────────────────────────────────────────

def test_REAL_a_capture_may_begin_mid_note_and_must_not_invent_one(gesture):
    """The key was already down when the capture opened.

    There is no note-on in the file — the first thing that happens to note 60
    is that it is RELEASED — so a decoder that inferred a voice from expression
    alone would show a note nobody can account for, and one that fell over on a
    note-off it never saw begin would take the panel with it.
    """
    keys = Keyboard()
    for index, message in enumerate(gesture):
        keys.feed(message, index * 0.001)

    assert keys.voices() == ()
    assert keys.notes_played == 0


def test_REAL_the_expression_arriving_before_a_note_belongs_to_that_note(gesture):
    """MPE state is per CHANNEL and outlives the notes on it.

    Play the whole real gesture into a keyboard, then press a key on the same
    member channel: the note takes the pitch, pressure and slide the channel
    was left holding. That is not a convenience — it is what MPE means, and it
    is why the expression dimensions are kept per channel rather than per note.
    Pre-note expression is how a controller says where a note is going to START,
    and the Osmose's whole premise is that it is never in the middle.
    """
    keys = Keyboard()
    for index, message in enumerate(gesture):
        keys.feed(message, index * 0.001)
    keys.feed(note_on(channel=1, note=64), 1.0)

    voice, = keys.voices()
    assert voice.channel == 1 and voice.note == 64
    # The capture's last bend is lsb=16 msb=56 -> (56 << 7 | 16) - 8192.
    assert voice.bend == pytest.approx(((56 << 7 | 16) - 8192) / 8192.0)
    # ...and its last channel pressure is 0, the finger having left.
    assert voice.pressure == 0.0


def test_REAL_the_last_message_of_the_gesture_is_a_release(gesture):
    """Guards the fixture itself.

    Everything above reads this file for its channel-2 traffic. If a future
    edit ever re-captures it with nobody playing, these tests would all still
    pass while proving nothing whatsoever — the failure mode the corpus file's
    own header exists to warn about. So the shape the tests depend on is
    asserted once, here, where the diff is legible.
    """
    channel_two = [m for m in gesture if getattr(m, "channel", None) == 1]
    assert len(channel_two) == 340
    kinds = {m.type for m in channel_two}
    assert kinds == {"control_change", "pitchwheel", "aftertouch", "note_off"}
    releases = [m for m in channel_two if m.type == "note_off"]
    assert [(m.note, m.velocity) for m in releases] == [(60, 0)]


def test_REAL_ccFracXYZ_refines_the_value_that_FOLLOWS_it(gesture):
    """CC 87 is a PREFIX, exactly like the macro fraction CCs.

    `cc87=50` then `cc74=59` — 340 messages of it, and the header says "MPE+ LSB
    for the next bend/y/z". Reading it as a suffix would attach every fraction
    to the value before it, which is wrong by one message and looks perfect in
    every screenshot.

    Constructed here rather than replayed because the point is a PAIRING, and
    isolating one pair out of a 952-message file proves less than stating it.
    The real file is what says the pairing exists at all; the corpus test above
    is what says nothing else in the protocol produces this shape.
    """
    keys = Keyboard()
    keys.feed(note_on(channel=1), 0.0)
    keys.feed(mido.Message("control_change", channel=1, control=87, value=64), 0.1)
    keys.feed(mido.Message("control_change", channel=1, control=74, value=100), 0.2)

    voice, = keys.voices()
    assert voice.slide == pytest.approx((100 << 7 | 64) / (127 << 7))

    # ...and the fraction is SPENT. A second Y with no prefix in front of it is
    # a plain 7-bit value, not the old fraction applied to a new number — which
    # would make a control that stopped sending fractions drift by up to 1/128
    # and never settle. Note what full scale is: `127 << 7`, so a stream with no
    # fractions in it at all reads exactly `value / 127`.
    keys.feed(mido.Message("control_change", channel=1, control=74, value=100), 0.3)
    voice, = keys.voices()
    assert voice.slide == pytest.approx(100 / 127.0)


def test_a_full_press_reads_as_one_and_never_past_it():
    """The fraction REFINES a 7-bit value; it does not extend its range.

    Widening against 16383 instead would make the hardest press this instrument
    can report land at 0.992 and never reach the end of whatever bar draws it,
    while 127-with-a-fraction would land just past 1.0. Both, and the same
    convention `core/state.py` states for the macro fractions.
    """
    keys = Keyboard()
    keys.feed(note_on(channel=1), 0.0)
    keys.feed(mido.Message("aftertouch", channel=1, value=127), 0.1)
    assert keys.voices()[0].pressure == 1.0

    keys.feed(mido.Message("control_change", channel=1, control=87, value=127), 0.2)
    keys.feed(mido.Message("aftertouch", channel=1, value=127), 0.3)
    assert keys.voices()[0].pressure == 1.0


# ── Notes ─────────────────────────────────────────────────────────────────────

def test_a_note_goes_down_and_comes_up():
    keys = Keyboard()
    keys.feed(note_on(channel=1, note=60, velocity=100), 1.0)

    voice, = keys.voices()
    assert (voice.channel, voice.note, voice.velocity) == (1, 60, 100)
    assert voice.started_at == 1.0
    assert keys.notes_played == 1

    keys.feed(note_off(channel=1, note=60), 2.0)
    assert keys.voices() == ()
    assert keys.notes_played == 1        # a total, not a census


def test_a_note_on_at_velocity_zero_is_a_note_off():
    """The oldest ambiguity in MIDI, and running status makes it the common
    spelling rather than the exotic one."""
    keys = Keyboard()
    keys.feed(note_on(channel=1, note=60, velocity=100), 1.0)
    keys.feed(mido.Message("note_on", channel=1, note=60, velocity=0), 2.0)
    assert keys.voices() == ()


def test_each_member_channel_holds_its_own_note():
    """MPE's whole premise. Two keys means two channels, and the expression on
    one must not reach the other."""
    keys = Keyboard()
    keys.feed(note_on(channel=1, note=60), 1.0)
    keys.feed(note_on(channel=2, note=64), 1.0)
    keys.feed(mido.Message("aftertouch", channel=1, value=100), 1.1)

    low, high = keys.voices()
    assert (low.note, high.note) == (60, 64)
    assert low.pressure == pytest.approx(100 / 127.0)
    assert high.pressure == 0.0


def test_voices_come_back_in_pitch_order():
    """Lowest first, so a caller drawing them does not have to sort.

    Channel breaks the tie, because two notes of the same number on different
    channels is a real MPE state — the same key struck again before the first
    has been released — and a picture whose items swap places between frames
    for no reason is a picture that flickers.
    """
    keys = Keyboard()
    for channel, note in ((3, 72), (1, 60), (2, 64)):
        keys.feed(note_on(channel=channel, note=note), 1.0)
    assert [v.note for v in keys.voices()] == [60, 64, 72]


# ── The strike table: velocity, joined across the two ports ───────────────────
#
# The Haken port fixes velocity at 127 — all 303 committed note-ons — and the
# only real velocity this instrument produces is on the play port, which
# describes the SAME keypress on a channel it allocates independently. So
# `strike()` reads the keybed's own port for exactly one datum and joins it to
# the Haken voice BY NOTE NUMBER, the one coordinate the two wires share. NO
# COMMITTED CAPTURE HOLDS BOTH PORTS OF ONE TAKE — the four performances are
# separate recordings — so the joint tests below construct the interleaving
# out of real halves: real Haken traffic, real play-port velocities, and a
# pairing this file asserts rather than a capture that proves it.

def strike_on(note=60, velocity=53, channel=4):
    """A play-port note-on. The channel is deliberately one the Haken side
    also uses, because the join must never read it."""
    return mido.Message("note_on", channel=channel, note=note, velocity=velocity)


def test_a_strike_before_the_note_donates_its_velocity():
    keys = Keyboard()
    keys.strike(strike_on(note=60, velocity=53), 1.0)
    keys.feed(note_on(channel=8, note=60, velocity=127), 1.01)

    voice, = keys.voices()
    assert (voice.velocity, voice.velocity_known) == (53, True)


def test_a_strike_after_the_note_reaches_back_and_moves_the_picture():
    """The two ports drain in one poll, in either order. When the Haken half
    arrives first its voice is already on screen at velocity 127 — so the
    reach-back must mark the picture CHANGED, or the correction waits for the
    next unrelated movement to be drawn."""
    keys = Keyboard()
    keys.feed(note_on(channel=8, note=60, velocity=127), 1.0)
    assert keys.take_change() is True
    voice, = keys.voices()
    assert (voice.velocity, voice.velocity_known) == (127, False)

    assert keys.strike(strike_on(note=60, velocity=41), 1.01) is True
    assert keys.take_change() is True
    voice, = keys.voices()
    assert (voice.velocity, voice.velocity_known) == (41, True)


def test_a_stale_strike_is_not_a_measurement_and_is_spent():
    """Beyond the window the strike and the note are two different events.
    The stale entry is POPPED even so — leaving it would hand its velocity to
    the NEXT press of the key, which is the silent mis-assignment the window
    exists to bound."""
    keys = Keyboard()
    keys.strike(strike_on(note=60, velocity=90), 1.0)
    keys.feed(note_on(channel=8, note=60, velocity=127), 5.0)

    voice, = keys.voices()
    assert (voice.velocity, voice.velocity_known) == (127, False)

    keys.feed(note_off(channel=8, note=60), 6.0)
    keys.feed(note_on(channel=9, note=60, velocity=127), 6.5)
    voice, = keys.voices()
    assert voice.velocity_known is False, "a stale strike survived to claim it"


def test_a_strike_alone_invents_no_voice_and_no_activity():
    """The play port must not draw. A strike with no Haken note behind it —
    a mode nobody has measured, a note the engine declined — is remembered
    for the window and asserted nowhere: no voice, no onset, no activity,
    nothing published."""
    keys = Keyboard()
    keys.strike(strike_on(note=60, velocity=90), 1.0)

    assert keys.voices() == ()
    assert keys.notes_played == 0
    assert keys.last_played_at is None
    assert keys.take_change() is False


def test_the_join_is_by_note_and_never_by_channel():
    """The two ports allocate channels independently — measured, Haken 2-13
    against play 2-16 — so the same NUMBER on both wires is coincidence and
    the note is the only honest key. The fixture's strike deliberately rides
    a channel the Haken side is also using for a DIFFERENT note."""
    keys = Keyboard()
    keys.feed(note_on(channel=4, note=72, velocity=127), 1.0)
    keys.strike(strike_on(note=60, velocity=33, channel=4), 1.01)
    keys.feed(note_on(channel=9, note=60, velocity=127), 1.02)

    low, high = keys.voices()
    assert (low.note, low.velocity, low.velocity_known) == (60, 33, True)
    assert (high.note, high.velocity, high.velocity_known) == (72, 127, False)


def test_two_keys_at_once_each_take_their_own_strike():
    keys = Keyboard()
    keys.strike(strike_on(note=60, velocity=40), 1.0)
    keys.strike(strike_on(note=64, velocity=90), 1.0)
    keys.feed(note_on(channel=2, note=64, velocity=127), 1.01)
    keys.feed(note_on(channel=3, note=60, velocity=127), 1.01)

    low, high = keys.voices()
    assert (low.velocity, high.velocity) == (40, 90)
    assert low.velocity_known and high.velocity_known


def test_REAL_the_play_port_stream_creates_no_voice_through_strike():
    """A whole real play-port performance through `strike()` — 60 note-ons,
    7,577 messages — and not one voice, not one onset. This is the duplicate
    trap's negative: the play port describes keypresses the Haken stream also
    describes, so a strike that ever drew would put two bars on every note."""
    keys = Keyboard()
    for at, raw in corpus.load("keyboard-mpe-play")["messages"]:
        keys.strike(mido.Message.from_bytes(bytes(raw)), at)

    assert keys.voices() == ()
    assert keys.notes_played == 0
    assert keys.take_change() is False
    assert keys._strikes, "the capture stopped carrying strikes"


def test_REAL_a_joint_performance_correlates_every_note():
    """The mpe-haken capture with a strike injected beside every note-on, the
    velocities REAL — drawn in order from the play capture's own 60 note-ons.

    CONSTRUCTED PAIRING OF REAL HALVES, and the construction is the belief
    under test: the two ports announce one keypress within a poll of each
    other. No committed capture holds both wires of one take, so this is the
    strongest driveable form until somebody records one — see the section
    header. Every voice the replay ever shows must carry a measured velocity,
    and the values must be the ones injected, in order per key.
    """
    play_velocities = [raw[2] for _at, raw in
                       corpus.load("keyboard-mpe-play")["messages"]
                       if raw[0] & 0xF0 == 0x90 and raw[2] > 0]
    assert len(play_velocities) >= 60

    keys = Keyboard()
    injected: dict[tuple[int, int], int] = {}
    donated = iter(play_velocities * 4)     # 203 haken note-ons need >60
    for at, raw in corpus.load("keyboard-mpe-haken")["messages"]:
        message = mido.Message.from_bytes(bytes(raw))
        if message.type == "note_on" and message.velocity:
            velocity = next(donated)
            keys.strike(strike_on(note=message.note, velocity=velocity), at)
            injected[(message.channel, message.note)] = velocity
        keys.feed(message, at)
        for voice in keys.voices():
            assert voice.velocity_known, (
                f"note {voice.note} on ch{voice.channel} never met its strike")
            assert voice.velocity == injected[(voice.channel, voice.note)]

def test_pitch_bend_is_normalised_and_reported_in_semitones():
    """The bend RANGE is not ours to guess, so it is stated once.

    `front-panel-change.json` carries `ch2 RPN 0,0 data 96` — 96 semitones,
    which is MPE's own +/-48. `bend` stays normalised so that a device with a
    different range needs no rescaling of the decoder, and `bend_semitones`
    applies the constant in one place.
    """
    keys = Keyboard()
    keys.feed(note_on(channel=1, note=60), 1.0)
    keys.feed(mido.Message("pitchwheel", channel=1, pitch=8191), 1.1)

    voice, = keys.voices()
    assert voice.bend == pytest.approx(1.0, abs=1e-3)
    assert voice.bend_semitones == pytest.approx(BEND_RANGE_SEMITONES, abs=0.1)
    assert voice.pitch == pytest.approx(60 + BEND_RANGE_SEMITONES, abs=0.1)


def test_REAL_SHAPE_a_full_down_bend_AT_THE_STRIKE_is_not_a_position():
    """'distortion guitar' (BendRange 107, MPE+), off the panel's own ring,
    2026-12-01: `ch2 bend -8192` immediately ahead of `ch2 note on 36`, and
    no bend on that channel again. Read from centre that is 48 semitones
    down and every note clamps to the axis's left edge. `bend` still reports
    the wire; `pitch` measures the glide from the strike, which still moves.
    """
    keys = Keyboard()
    keys.feed(mido.Message("pitchwheel", channel=1, pitch=-8192), 1.0)
    keys.feed(note_on(channel=1, note=36), 1.0)

    voice, = keys.voices()
    assert voice.bend == -1.0
    assert voice.pitch == 36.0

    keys.feed(mido.Message("pitchwheel", channel=1, pitch=-8192 + 2048), 1.1)
    voice, = keys.voices()
    assert voice.pitch == pytest.approx(36 + BEND_RANGE_SEMITONES / 4)


def test_REAL_SHAPE_a_TRANSPOSED_preset_names_the_KEY_and_still_joins_its_strike():
    """Measured 2026-12-01, five presets, middle C and top C on each: the
    Haken note was the key plus the preset's transposition (-24..+24), and
    the play port named the key. So a voice is named by the key, a bend still
    moves it from there, and the play port's velocity still finds it."""
    keys = Keyboard()
    keys.transpose = -12                   # 'distortion guitar'
    keys.strike(strike_on(note=60, velocity=53), 1.0)
    keys.feed(note_on(channel=2, note=48, velocity=127), 1.01)
    keys.feed(note_on(channel=3, note=72, velocity=127), 1.02)
    keys.strike(strike_on(note=84, velocity=41), 1.03)   # reaches back

    low, high = keys.voices()
    assert (low.note, low.pitch, low.velocity, low.velocity_known) == (60, 60.0, 53, True)
    assert (high.note, high.velocity, high.velocity_known) == (84, 41, True)


def test_a_transposition_that_changes_under_a_held_key_does_not_rename_it():
    keys = Keyboard()
    keys.transpose = 24
    keys.feed(note_on(channel=1, note=84), 1.0)
    keys.transpose = 0
    voice, = keys.voices()
    assert voice.note == 60
    keys.feed(note_off(channel=1, note=84), 1.1)
    assert keys.voices() == ()


def test_channel_pressure_and_poly_pressure_reach_the_same_field():
    """One dimension, two spellings.

    MPE says channel pressure and the Osmose sends channel pressure — but poly
    key pressure is the same physical dimension addressed per note, and a
    surface that drew them as two different things would show nothing at all on
    a controller that chose the other spelling.
    """
    keys = Keyboard()
    keys.feed(note_on(channel=1, note=60), 1.0)
    keys.feed(mido.Message("aftertouch", channel=1, value=64), 1.1)
    assert keys.voices()[0].pressure == pytest.approx(64 / 127.0)

    keys.feed(mido.Message("polytouch", channel=1, note=60, value=127), 1.2)
    assert keys.voices()[0].pressure == pytest.approx(1.0)


def test_poly_pressure_on_the_CONFIG_channel_is_sData_and_not_a_finger():
    """0xAF is the Haken bulk carrier. This is the whole trap in one test.

    A dump is ~600 of these and the surface asks for one every two minutes, so
    a decoder that took them for aftertouch would report continuous playing
    forever — and the panel would never dim, which is the symptom nobody
    connects to a MIDI decoder.
    """
    keys = Keyboard()
    keys.feed(note_on(channel=1, note=60), 1.0)
    keys.feed(mido.Message("polytouch", channel=15, note=60, value=127), 1.1)
    assert keys.voices()[0].pressure == 0.0
    assert keys.last_played_at == 1.0        # ...and it is not even activity


def test_slide_is_read_only_where_a_note_is_actually_down():
    """CC 74 is the MPE Y convention and channel 1 is this device's CONTROL
    channel, so the two overlap and only context separates them.

    A bare CC 74 with nothing sounding is therefore not treated as expression
    at all. It is the narrow reading on purpose: `ccPost`, `ccPre`, the EQ trio
    and every macro live on channel 1, the protocol's own list of CC numbers is
    not exhaustive, and inventing a voice out of a control change would put a
    note on screen that nobody played.
    """
    keys = Keyboard()
    keys.feed(mido.Message("control_change", channel=0, control=74, value=100), 1.0)
    assert keys.voices() == ()
    assert keys.last_played_at is None


def test_expression_on_a_silent_channel_is_kept_but_is_not_activity():
    """Two different questions, and they part company here.

    Pre-note expression has to be REMEMBERED — see the real-gesture test above
    — but remembering it must not count as somebody playing, or a controller
    that idles by sending a resting pressure would hold the screensaver off for
    the rest of the session.
    """
    keys = Keyboard()
    keys.feed(mido.Message("pitchwheel", channel=1, pitch=4096), 1.0)
    assert keys.last_played_at is None

    keys.feed(note_on(channel=1, note=60), 2.0)
    assert keys.voices()[0].bend == pytest.approx(0.5, abs=1e-3)
    assert keys.last_played_at == 2.0


# ── Letting go ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("control", [CC_ALL_SOUND_OFF, CC_ALL_NOTES_OFF])
def test_the_channel_mode_messages_release_that_channel_only(control):
    keys = Keyboard()
    keys.feed(note_on(channel=1, note=60), 1.0)
    keys.feed(note_on(channel=2, note=64), 1.0)
    keys.feed(mido.Message("control_change", channel=1, control=control, value=0), 2.0)

    voice, = keys.voices()
    assert voice.channel == 2


def test_REAL_a_recall_releases_every_member_channel():
    """The instrument says so itself: `cc120 = 0` on all twelve member
    channels, in the real capture of a recall.

    This is the backstop that matters, because the alternative is a stuck note.
    A note-off can be lost — a cable, a reboot, a voice stolen — and the panel
    would then draw a key held down for the rest of the session with nothing to
    clear it. There is no wall-clock backstop here on purpose: an Osmose note
    can legitimately be held for minutes, and no capture this project owns says
    how long is too long, so a number invented for it would be a decoder that
    drops real notes.
    """
    keys = Keyboard()
    for channel in range(12):
        keys.feed(note_on(channel=channel, note=60 + channel), 1.0)
    assert len(keys.voices()) == 12

    for at, raw in corpus.load("recall-double-burst")["messages"]:
        keys.feed(mido.Message.from_bytes(bytes(raw)), at)

    assert keys.voices() == ()


def test_REAL_a_FRONT_PANEL_change_does_NOT_release_anything():
    """...and this is why `release_all()` exists and why nothing rests on the
    all-sound-off arriving.

    `docs/OSMOSE_MIDI_PROTOCOL.md` records all-notes-off as something a preset
    change does, read off a monitor's text log. The captures disagree with the
    generalisation: all four recall-driven scenarios carry it on channels 1-12,
    and `front-panel-change.json` — 665 messages of a preset changing on the
    instrument's own front panel — carries not one. Whatever emits it, it is
    tied to the recall we sent rather than to the load.

    Pinned as a fact about the corpus, not as desirable behaviour. If a future
    capture shows a front-panel change releasing its voices, this test is the
    thing that will notice the protocol document was right after all.
    """
    keys = Keyboard()
    keys.feed(note_on(channel=1, note=60), 1.0)

    scenario = corpus.load("front-panel-change")["messages"]
    assert not [raw for _at, raw in scenario
                if (raw[0] & 0xF0) == 0xB0 and raw[1] in (CC_ALL_SOUND_OFF,
                                                          CC_ALL_NOTES_OFF)]
    for at, raw in scenario:
        keys.feed(mido.Message.from_bytes(bytes(raw)), at)

    assert len(keys.voices()) == 1


def test_release_all_is_available_to_a_caller_that_knows_better():
    """A recall is OURS, so the surface need not wait to be told."""
    keys = Keyboard()
    keys.feed(note_on(channel=1, note=60), 1.0)
    keys.release_all()
    assert keys.voices() == ()


# ── What the engine needs from it ─────────────────────────────────────────────

def test_a_change_is_reported_once_and_then_is_not_reported_again():
    """The publish gate. ~100 messages a second arrive while somebody plays and
    the tick is 16 ms, so the picture is published per TICK and not per
    message — but only when it moved, or a panel with nothing happening on it
    would emit sixty identical events a second forever."""
    keys = Keyboard()
    assert keys.take_change() is False

    keys.feed(note_on(channel=1, note=60), 1.0)
    assert keys.take_change() is True
    assert keys.take_change() is False

    keys.feed(mido.Message("aftertouch", channel=1, value=64), 1.1)
    assert keys.take_change() is True


def test_protocol_traffic_does_not_mark_the_picture_as_changed():
    """...and that is what makes the gate worth having. A dump would otherwise
    republish the same unchanged picture ~600 times."""
    keys = Keyboard()
    for at, raw in corpus.load("recall-double-burst")["messages"]:
        keys.feed(mido.Message.from_bytes(bytes(raw)), at)
    assert keys.take_change() is False


def test_activity_is_a_timestamp_and_a_count_and_nothing_derived():
    """`core/idle.py` already owns "has anybody touched anything"; this is the
    raw material and not a second opinion about it."""
    keys = Keyboard()
    assert keys.last_played_at is None
    keys.feed(note_on(channel=1, note=60), 5.0)
    keys.feed(note_off(channel=1, note=60), 6.0)
    keys.feed(note_on(channel=1, note=62), 7.0)
    assert keys.last_played_at == 7.0
    assert keys.notes_played == 2
    assert keys.notes_since(6.5) == 1
    assert keys.notes_since(0.0) == 2


def test_a_long_performance_does_not_grow_without_bound():
    """Nothing here may accumulate. This runs for the life of the session on an
    appliance with no shell, and the onset ring is the only thing in the file
    with an appetite."""
    keys = Keyboard()
    for index in range(5000):
        keys.feed(note_on(channel=index % 12, note=60), float(index))
        keys.feed(note_off(channel=index % 12, note=60), float(index) + 0.1)

    assert keys.voices() == ()
    assert keys.notes_played == 5000
    assert len(keys._onsets) <= keys._onsets.maxlen


################################################################################
# In the engine
#
# The decoder above is pure and testable on its own; this is the half that says
# it is actually CONNECTED to the instrument. `Panel` is test_engine.py's
# harness — the whole Qt shell in forty lines, with time as a float the test
# advances by hand — reused here for the same reason `test_reads.py` reuses it:
# a second copy of it would be a second thing to keep true.
################################################################################

from osmose.core.events import KeyboardState  # noqa: E402

from .test_engine import Panel, config_messages  # noqa: E402


@pytest.fixture
def panel(param_map):
    """A greeted instrument that has answered once and is now quiet."""
    return Panel(param_map)


def test_playing_publishes_the_picture_ONCE_A_TICK_and_not_once_a_message(panel):
    """~100 messages a second arrive and the tick is 16 ms.

    Publishing per message would fan a hundred events a second out to every
    subscriber synchronously, which on this appliance is the panel's own event
    loop. One per tick is the same information at a sixth of the rate, and it is
    also the rate at which anything could be DRAWN.
    """
    panel.deliver([note_on(channel=1, note=60),
                   mido.Message("aftertouch", channel=1, value=40),
                   mido.Message("aftertouch", channel=1, value=80)])

    published = panel.events(KeyboardState)
    assert len(published) == 1
    voice, = published[0].voices
    assert (voice.note, voice.velocity) == (60, 100)
    assert voice.pressure == pytest.approx(80 / 127.0)


def test_nothing_is_published_when_the_picture_has_not_moved(panel):
    """The other half of the gate: silence stays silent.

    A dump is ~600 messages and the surface asks for one every two minutes. An
    engine that republished on every inbound message would repaint a keyboard
    visualisation six hundred times for a preset change nobody played.
    """
    panel.deliver(config_messages("something"))
    panel.advance(1.0)
    assert panel.events(KeyboardState) == []


def test_the_KEYS_port_is_a_velocity_donor_and_NEVER_a_voice(panel):
    """This test used to be `test_the_keyboard_is_read_from_ANY_port` and
    asserted the opposite: a note into the keys port became a voice. That was
    the right property while only one port was parsed — a decoder that only
    listened where the keyboard happened to be would go silent on a menu
    setting — and it stopped being right the day the play port was opened for
    velocity: the two ports announce the SAME keypress, measured, so a keys
    note that drew would put two bars on every note somebody plays. OVERTURNED
    DELIBERATELY; the engine now routes the keys port to `Keyboard.strike`.

    Both halves are asserted: the strike alone publishes NOTHING, and the
    Haken note that follows it carries the strike's velocity as a measurement.
    """
    panel.keys.inbox.append(note_on(channel=1, note=67, velocity=53))
    panel.tick()
    assert panel.events(KeyboardState) == []

    panel.deliver([note_on(channel=8, note=67, velocity=127)])
    published = panel.events(KeyboardState)
    assert len(published) == 1
    voice, = published[0].voices
    assert (voice.note, voice.velocity, voice.velocity_known) == (67, 53, True)


def test_the_reach_back_is_published_for_a_strike_that_drains_late(panel):
    """The other ordering of the same poll: the Haken half is already on
    screen at the wire's constant 127 when the strike arrives. The correction
    must be PUBLISHED — a picture change with no event behind it waits for
    the next unrelated movement to be drawn."""
    panel.deliver([note_on(channel=8, note=60, velocity=127)])
    assert panel.events(KeyboardState)[-1].voices[0].velocity_known is False

    panel.keys.inbox.append(note_on(channel=1, note=60, velocity=41))
    panel.tick()
    voice, = panel.events(KeyboardState)[-1].voices
    assert (voice.velocity, voice.velocity_known) == (41, True)


def test_a_recall_lets_go_of_everything(panel):
    """A recall replaces the whole instrument, so what was under the hands
    belongs to the preset just LEFT.

    The device does say so itself — all-sound-off on all twelve member channels
    — but not until the recall has landed, and the surface knows the recall
    left. This is the same doctrine as `Bridge.stale`: what the panel cannot
    answer for must not be left on screen.
    """
    panel.deliver([note_on(channel=1, note=60)])
    assert panel.engine.snapshot().keyboard != ()

    panel.engine.recall(30, 7)
    panel.tick()
    assert panel.engine.snapshot().keyboard == ()
    assert panel.events(KeyboardState)[-1].voices == ()


def test_the_snapshot_carries_what_a_late_subscriber_would_have_missed(panel):
    """`render_ui.py` builds a surface without driving the instrument, and a
    view built mid-performance has heard no events at all."""
    panel.deliver([note_on(channel=1, note=60),
                   note_on(channel=2, note=64)])
    assert [v.note for v in panel.engine.snapshot().keyboard] == [60, 64]
