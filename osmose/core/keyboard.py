################################################################################
# keyboard.py — the MPE stream, as a live picture of what is under the hands.
#
# The Osmose puts its whole performance on the wire — note on and off, per-note
# pitch bend, channel pressure, the Y dimension, and a 14-bit fraction for each
# — at roughly a hundred messages a second while somebody is playing. Until now
# the application COUNTED them (`backend_usb.is_performance`, for the idle
# timer) and discarded every byte. This turns them into state.
#
# ─── ONE PERFORMANCE, TWO WIRES, TWO METHODS ─────────────────────────────────
#
# This section said "IT IS DECIDED BY MESSAGE TYPE, NEVER BY PORT" for as long
# as only one port was parsed, and that doctrine met its limit the day the
# second one was. Measured 2026-08-02, two ports x two modes: the SAME keypress
# arrives on BOTH ports, on channels the two allocate independently — Haken
# ch 2-13 with velocity fixed at 127, play ch 2-16 (or ch 1 in classic) with
# the real strike velocity. Feeding both streams into one per-channel decode
# would draw every note twice and cross-wire the expression of any two notes
# that happen to share a channel NUMBER across the wires.
#
# So the file has two entry points, and the ENGINE says which wire it is
# holding — which it genuinely knows, where a message's bytes genuinely cannot:
#
#   `feed`    the engine's account of the performance — the Haken port, plus
#             any DIN transport. Expression, notes, the voices drawn.
#   `strike`  the KEYBED'S OWN port, read for the one datum the Haken port
#             does not carry: what the note was struck AT. It creates no
#             voice and touches no expression; it donates velocity to the
#             voice the Haken stream holds for the same key.
#
# WITHIN `feed`, type still decides everything — a dump's sData is still never
# a finger — and the old rule survives in scoped form: everything that is not
# the keybed's own output is fed whole, so a keyboard arriving on the DIN port
# would still draw.
#
# ─── THE TRAP THIS FILE EXISTS TO GET RIGHT ──────────────────────────────────
#
# POLY KEY PRESSURE IS THE HAKEN BULK CARRIER. `sData` is 0xAF — poly key
# pressure on channel 16 — and a configuration dump is ~600 of them. It is also,
# on any other channel, exactly how a keyboard reports per-note aftertouch.
# Identical status nibble, opposite meaning, and only the CHANNEL separates
# them. A decoder that missed this would report six hundred phantom notes every
# time the surface polled the instrument, and the visible symptom would be a
# panel that never dims — which nobody would trace back to a MIDI decoder.
#
# The second overlap is CC 74. It is the MPE convention for the Y dimension and
# it is also an unallocated control change on channel 1, which is this device's
# CONTROL channel, carrying the macros, the EQ and the compressor. The
# protocol's published CC list is not exhaustive. So CC 74 is read as expression
# ONLY on a channel that already has a note down — the narrow reading, because
# inventing a voice out of a control change would draw a note nobody played.
#
# ─── WHAT IS PROVEN, AND WHAT IS NOT ─────────────────────────────────────────
#
# `tests/fixtures/config-dump-fat-model-d.json` (off the tree since 2026-09-28: the private osmose-data repository's fixtures/, and git history) was captured with a key held
# down. Three hundred and forty of its 943 messages are channel-2 MPE, in wire
# order: `ccFracXYZ` then Y, over and over, with pitch bend and channel pressure
# through them, ending in `note_off ch2 note 60`. That capture is the whole of
# this project's evidence about the keyboard, and it is evidence about a note
# being RELEASED — it opened with the key already down.
#
# THERE IS NO CAPTURED NOTE-ON. Not one 0x90 in any committed file. So the
# note-on path below is written from the MIDI specification and tested against
# messages a test file built, and it should be read that way until somebody
# records a real one. `scripts/capture_corpus.py keyboard` is how.
#
# ─── PER CHANNEL, NOT PER NOTE ───────────────────────────────────────────────
#
# Bend, pressure and slide are kept against the CHANNEL. That is what MPE means
# — a member channel is the note's private wire — and it has two consequences
# worth stating. Expression arriving BEFORE a note-on belongs to that note, so
# it must be remembered while nothing is sounding; and it is one dict store per
# message on a path that runs a hundred times a second, rather than a lookup of
# which note the channel is currently carrying.
#
# ─── NO CLOCK, NO Qt, NO mido ────────────────────────────────────────────────
#
# `now` arrives as an argument like everywhere else under core/. Messages are
# duck-typed: `core/` may not import mido (tests/test_layering.py), so this
# file reads `.type`, `.channel` and the fields that go with them and never
# names the class they came from.
################################################################################

from collections import deque
from dataclasses import dataclass

#: Channel 16, zero-based — the EaganMatrix configuration channel. Poly key
#: pressure here is `sData` and never a finger. Spelled out rather than imported
#: from `wire.haken` because that would make a decode of the KEYBOARD depend on
#: the configuration protocol, and the whole point of this file is that the two
#: share a wire and mean nothing to each other.
CH_CONFIG = 15

#: The MPE "slide" / timbre dimension. CC 74 by convention, not by this
#: protocol's own list — see the header for why it is read narrowly.
CC_SLIDE = 74

#: `ccFracXYZ`. The MPE+ low 7 bits for the NEXT bend, Y or Z on that channel —
#: a PREFIX, the same shape as the macro fraction CCs, and the committed capture
#: shows the pairing 340 times over: `cc87=50` then `cc74=59`.
CC_FRAC_XYZ = 87

#: MIDI's own channel-mode messages, and the only evidence-backed way this file
#: has of clearing a note whose release was lost.
#:
#: THE INSTRUMENT SENDS ALL-SOUND-OFF ON MEMBER CHANNELS 1-12 WHEN A RECALL WE
#: SENT LANDS — one per channel in `recall-double-burst-b30p07.json` (off the tree since 2026-09-28: the private osmose-data repository's fixtures/, and git history) and in the
#: collision capture, four apiece across the scan segment. It does NOT appear in
#: `front-panel-change.json`, which is 665 messages of a preset changing on the
#: instrument's own panel and carries none at all. `docs/OSMOSE_MIDI_PROTOCOL.md`
#: reports it as something a preset change does, off a monitor's text log; the
#: captures say it is something OUR recall does, and nobody has shown the two are
#: the same event. So all-sound-off is honoured wherever it arrives and nothing
#: is built on the assumption that it always will.
CC_ALL_SOUND_OFF = 120
CC_ALL_NOTES_OFF = 123

#: Semitones either side of centre at full bend. MPE's own default, and the
#: instrument states it: the front-panel capture carries `ch2 RPN 0,0 data 96`,
#: which is 96 semitones of range, so 48 each way.
#:
#: It is a CONSTANT and not a decode. The RPN would have to be tracked per
#: channel to be believed, `bend` below stays normalised so that nothing depends
#: on this number, and a unit configured differently would need the RPN read
#: rather than this edited.
BEND_RANGE_SEMITONES = 48.0

#: 14 bits of bend either side of centre.
_BEND_FULL = 8192.0

#: Full scale for a 7-bit value widened by its `ccFracXYZ`. 127 << 7, NOT 16383
#: — the same convention `core/state.py` already states for the macro fractions,
#: and it is the one that makes the fraction a pure refinement: a device sending
#: no fractions at all still reads exactly `value / 127`, and a full-strength
#: press still reads 1.0 rather than 0.992. The 127 fractions above 16256 are
#: clamped where the float is built.
_FRAC_FULL = float(127 << 7)

#: How many note onsets to remember. Enough for a tempo to be derived from
#: several bars of playing, and bounded because this runs for the life of a
#: session on an appliance with no shell — the one thing in this file with any
#: appetite at all.
ONSETS_KEPT = 64

#: How long a strike and its Haken-port note may sit apart and still be one
#: keypress. The two ports announce the SAME key event and are drained in the
#: same poll, so the real skew is sub-tick; the window is generous against USB
#: buffering and still an order of magnitude tighter than two deliberate
#: presses of one key. UNMEASURED where it matters — no committed capture holds
#: both ports of one take, so the sub-tick claim is inference from the polling
#: design and not from a recording; a joint capture is what would settle it.
STRIKE_WINDOW_S = 0.5


@dataclass(frozen=True)
class Voice:
    """One note that is sounding, with the expression currently on it.

    FROZEN, like every event payload, because this is what leaves the core. The
    live state inside `Keyboard` is mutable dicts of integers; these are built
    at snapshot time, at most one per sounding note per tick.

    The floats are the drawing units — `bend` is -1..1 of the bend range, and
    `pressure` and `slide` are 0..1 — because the alternative is every caller
    dividing by a different constant and one of them getting it wrong.
    """

    channel: int          # zero-based, as it is on the wire
    #: The KEY that was pressed, not the note the Haken port named: that one
    #: is the key plus the preset's own transposition (`Keyboard.transpose`).
    note: int
    velocity: int         # 0..127 — the strike, when correlated; else as fed
    bend: float           # -1.0..1.0 of BEND_RANGE_SEMITONES
    pressure: float       # 0.0..1.0 — channel pressure, or poly for this note
    slide: float          # 0.0..1.0 — the Y dimension; 0.5 is nominal centre
    started_at: float
    #: Whether `velocity` is a MEASUREMENT. True only when a strike off the
    #: keybed's own port correlated with this note; False means `velocity` is
    #: whatever the feeding stream carried — on the Haken port a constant 127,
    #: which is a fact about the wire and not about the hands. A drawing must
    #: not spend a dimension on a value this flag disowns: the honest fallback
    #: is pressure, which is today's picture.
    velocity_known: bool = False
    #: `bend` as it stood when the note STRUCK, same units. `pitch` measures
    #: the glide FROM here — see there for why the strike's own bend is not
    #: a position.
    strike_bend: float = 0.0

    @property
    def bend_semitones(self) -> float:
        return self.bend * BEND_RANGE_SEMITONES

    @property
    def pitch(self) -> float:
        """Where this note actually IS, as a fractional note number.

        The reason a visualisation wants this rather than `note`: on an Osmose
        the pitch under a finger is continuous, and a picture drawn on note
        numbers alone would show a keyboard being played by somebody who never
        moves.

        THE BEND IS MEASURED FROM THE STRIKE, NOT FROM CENTRE (2026-12-01).
        The Haken stream names the nearest note at the strike, so a real
        starting bend is under half a semitone and dropping it costs at most
        that. What it buys: on 'distortion guitar' (`BendRange` 107, MPE+)
        the Osmose sends a full-down bend, -8192, ahead of the first note on
        each member channel and never re-centres it, and read from centre
        that put every note 48 semitones low — an A2..C1 run at pitch -3..-24,
        all clamped to the axis's left edge. What -8192 MEANS there is
        unanswered; a glide after the strike is still drawn either way.
        """
        return self.note + (self.bend - self.strike_bend) * BEND_RANGE_SEMITONES


class Keyboard:
    """What is under the hands right now. Reads no clock, sends nothing.

    `feed` is the hot path — ~100 messages a second while somebody plays, and
    every message of every configuration dump as well — so it is a type test
    and one dict store, and it allocates nothing. `voices()` is the cold path,
    called at most once a tick and only when something moved.
    """

    def __init__(self) -> None:
        # (channel, wire note) -> (velocity, started_at, velocity_known,
        # bend_at_strike, key). Keyed by
        # the pair rather than by the channel: strict MPE puts one note on a
        # channel, but the same key struck twice before the first release is a
        # real state and a decoder that lost the first note there would drop
        # it silently.
        self._down: dict[tuple[int, int], tuple[int, float, bool, int, int]] = {}

        #: The loaded preset's transposition, in semitones: what the Haken
        #: port's note number is, minus the key that was pressed. MEASURED
        #: 2026-12-01 across five presets stored at -24, -12, 0, +12 and
        #: +24: the Haken note was the key plus exactly that, on every key,
        #: and the play port named the key. Read off the preset's own
        #: `idMiddleC` (`state.matrix_facets`); captured per voice at the
        #: strike, so a preset change under a held key does not rename it.
        self.transpose = 0

        # note -> (velocity, at): strikes off the keybed's own port waiting
        # for the Haken note they belong to. Keyed by NOTE NUMBER because the
        # two ports allocate channels independently and the key is the only
        # thing they agree about — sound for the keybed, where one key is one
        # note and cannot be struck twice before it is released. Bounded at
        # 128 entries by its own key space; entries beyond STRIKE_WINDOW_S
        # are ignored at the point of use.
        self._strikes: dict[int, tuple[int, float]] = {}

        # Per CHANNEL, and they outlive the notes on them. See the header.
        self._bend: dict[int, int] = {}         # -8192..8191
        self._pressure: dict[int, int] = {}     # 0..16383
        self._slide: dict[int, int] = {}        # 0..16383
        # The pending `ccFracXYZ`, waiting for the value it refines. Cleared as
        # it is spent, so a controller that stops sending fractions does not
        # leave the last one applied to every value after it.
        self._frac: dict[int, int] = {}

        self.notes_played = 0
        self.last_played_at: float | None = None
        self._onsets: deque[float] = deque(maxlen=ONSETS_KEPT)
        self._changed = False

    # ── The hot path ─────────────────────────────────────────────────────

    def feed(self, message, now: float) -> bool:
        """One message in, from any port. Returns whether the picture moved.

        THE ORDER OF THE BRANCHES IS BY FREQUENCY WHILE PLAYING, which is the
        case that has to be cheap: pitch bend and pressure are continuous,
        note-on and note-off happen once per key. A configuration dump falls
        through the whole chain to `control_change` and is rejected there, but
        a dump is ~600 messages once every two minutes and playing is ~100 a
        second forever, so that is the right way round.
        """
        kind = message.type

        if kind == "pitchwheel":
            # 14 bits already. `ccFracXYZ` is spent on it anyway — MPE+ extends
            # the resolution further — but nothing here needs more than 14, and
            # consuming it is what keeps the fraction from leaking onto the
            # NEXT value, which is the failure that would look like drift.
            self._frac.pop(message.channel, None)
            self._bend[message.channel] = message.pitch
            return self._moved(message.channel, now)

        if kind == "aftertouch":
            self._pressure[message.channel] = self._refine(message.channel,
                                                           message.value)
            return self._moved(message.channel, now)

        if kind == "note_on":
            if message.velocity == 0:
                # MIDI's oldest ambiguity, and running status makes it the
                # COMMON spelling of a release rather than an exotic one.
                return self._release(message.channel, message.note, now)
            # A strike off the keybed's port may already be waiting — the two
            # ports drain in one poll, in either order. Popped even when it
            # is stale: a strike beyond the window is garbage either way, and
            # leaving it would hand its velocity to the NEXT press of the key.
            key = message.note - self.transpose
            strike = self._strikes.pop(key, None)
            if strike is not None and now - strike[1] <= STRIKE_WINDOW_S:
                velocity, known = strike[0], True
            else:
                velocity, known = message.velocity, False
            self._down[(message.channel, message.note)] = (
                velocity, now, known, self._bend.get(message.channel, 0), key)
            self.notes_played += 1
            self._onsets.append(now)
            self.last_played_at = now
            self._changed = True
            return True

        if kind == "note_off":
            return self._release(message.channel, message.note, now)

        if kind == "polytouch":
            if message.channel == CH_CONFIG:
                # `sData`. The bulk carrier, ~600 per dump, and not a finger.
                return False
            self._pressure[message.channel] = self._refine(message.channel,
                                                           message.value)
            return self._moved(message.channel, now)

        if kind == "control_change":
            control = message.control
            if control == CC_FRAC_XYZ:
                # A PREFIX. It refines the value that FOLLOWS it, so it is
                # stored and not applied — reading it as a suffix would attach
                # every fraction to the message before it, which is wrong by
                # one message and looks perfect in every screenshot.
                self._frac[message.channel] = message.value
                return False
            if control == CC_SLIDE:
                # ONLY WHERE A NOTE IS DOWN. CC 74 on channel 1 is as likely to
                # be an unlisted global control as it is to be Y; see the
                # header. `_holding` is the whole of the disambiguation, and it
                # is asked BEFORE the fraction is spent — a CC 74 that is not
                # expression must not consume the prefix belonging to whatever
                # this device meant by it.
                if not self._holding(message.channel):
                    return False
                self._slide[message.channel] = self._refine(message.channel,
                                                            message.value)
                return self._moved(message.channel, now)
            if control in (CC_ALL_SOUND_OFF, CC_ALL_NOTES_OFF):
                return self._release_channel(message.channel)

        # ── EVERYTHING ELSE IS REFUSED, AND THAT NOW INCLUDES MIDI'S OWN
        #    SYSTEM MESSAGES ───────────────────────────────────────────────
        #
        # The eight branches above are this decoder's whole acceptance rule,
        # written as `kind ==` tests, so `.channel` is never read on a message
        # that has not got one and a sysex, a clock or an active sense reaches
        # here and leaves as False. That was true before 2026-08-03 as well —
        # what changed is that it is now REACHABLE, since the ports stopped
        # filtering, and a rule nothing can exercise is not a rule.
        #
        # THE REFUSAL IS FREE, WHICH IS WHY IT IS AT THE BOTTOM. `feed` is the
        # first thing every inbound message touches — 0.149 us per MPE message
        # on the Mac — and a `type in SYSTEM_TYPES` test at the TOP would put
        # a set lookup on all hundred-a-second of them to reject traffic this
        # instrument has never been observed sending. Falling through the
        # chain costs the system message a handful of string comparisons and
        # costs the performance nothing at all, which is the right way round
        # for the same reason the branch order is by frequency.
        #
        # MEASURED on the development Mac, 300,000 iterations each: an MPE
        # pitchwheel — the hot case — is **0.220 us**, and a clock or a sysex
        # falling all the way through is **0.090 / 0.081 us**, which is
        # CHEAPER than the traffic this decoder exists for, because nothing
        # down here touches a field. A guard at the top would have made the
        # 0.220 worse to make the 0.090 better. (A Mac number: this project
        # has been wrong by 60x about one, and the shape of the argument
        # survives the multiplier because both sides scale together.)
        #
        # `tests/test_system_messages.py` drives every mido system type
        # through here, and through the four corpus performances beside them,
        # and requires not one voice.
        return False

    def strike(self, message, now: float) -> bool:
        """A note event off the KEYBED'S OWN port — the velocity donor.

        The play port describes the SAME keypress the Haken port does, from
        the other side: real velocity, no expression fractions, channels
        allocated independently. It must not create voices — that would draw
        every note twice — so this reads exactly one thing from it, the
        note-on, and joins it to the Haken stream BY KEY — the play port's
        note, and the Haken note less the preset's transposition, which is
        the one coordinate the two wires agree about.

        THE JOIN'S FAILURE MODE, STATED: a fast re-strike of one key inside
        `STRIKE_WINDOW_S` where the two ports happen to interleave out of
        order can hand strike N's velocity to press N+1 — one bar one strike
        wrong, corrected at the next event, which is preferred over holding a
        note back for a window that may never close. When no strike correlates
        at all (the play port silent, a MIDI-injected note, an `External MIDI
        Mode` nobody has measured), nothing here fires and the voice keeps
        `velocity_known=False` — the drawing's cue to fall back to pressure,
        which is the picture this surface always drew.

        Returns whether the PICTURE moved, which is true only for the
        reach-back case: the Haken half arrived first and its voice is
        already on screen at the wrong height.

        ITS ACCEPTANCE RULE IS THE NARROWEST IN THE APPLICATION — one type,
        tested first, so a system message arriving on the keys port since the
        filter came off is refused before anything reads a field of it.
        """
        if message.type != "note_on" or message.velocity == 0:
            return False
        note = message.note
        # Reach BACK first: the Haken note may have drained earlier in this
        # same poll. Most recent unclaimed voice of this key wins.
        claimed = None
        claimed_at = -1.0
        for wire, (_velocity, at, known, _strike_bend, key) in self._down.items():
            if key != note or known or now - at > STRIKE_WINDOW_S:
                continue
            if at > claimed_at:
                claimed, claimed_at = wire, at
        if claimed is not None:
            _v, _at, _k, strike_bend, key = self._down[claimed]
            self._down[claimed] = (message.velocity, claimed_at, True,
                                   strike_bend, key)
            self._changed = True
            return True
        self._strikes[note] = (message.velocity, now)
        return False

    def _refine(self, channel: int, value: int) -> int:
        """A 7-bit value plus its pending `ccFracXYZ`, as 14 bits.

        The fraction is SPENT here. `pop` rather than a read, so a value with no
        prefix in front of it is a plain 7-bit one shifted up — not the previous
        fraction applied to a new number, which would leave a control that
        stopped sending fractions permanently off by up to 1/128 and never
        settling.
        """
        return (value << 7) | self._frac.pop(channel, 0)

    def _holding(self, channel: int) -> bool:
        """Whether anything is sounding on this channel.

        A scan of at most twelve entries, and only ever reached by a CC 74 —
        which is a few per second while playing and never during a dump.
        """
        for down_channel, _note in self._down:
            if down_channel == channel:
                return True
        return False

    def _moved(self, channel: int, now: float) -> bool:
        """Record expression that changed. It only counts as PLAYING if there
        is a note under it.

        Two different questions, and they part company here. Pre-note
        expression has to be remembered — it is what says where a note is going
        to start — but a controller idling at a resting pressure must not hold
        the screensaver off for the rest of the session, and `last_played_at`
        is what `core/idle.py` is looking at.
        """
        if not self._holding(channel):
            return False
        self.last_played_at = now
        self._changed = True
        return True

    def _release(self, channel: int, note: int, now: float) -> bool:
        if self._down.pop((channel, note), None) is None:
            # A note this decoder never saw begin. The committed capture opens
            # in exactly that state — the key was already down — so it is a
            # normal thing to be told and not an error.
            return False
        self.last_played_at = now
        self._changed = True
        return True

    def _release_channel(self, channel: int) -> bool:
        gone = [key for key in self._down if key[0] == channel]
        for key in gone:
            del self._down[key]
        self._changed = self._changed or bool(gone)
        return bool(gone)

    # ── The cold path ────────────────────────────────────────────────────

    def voices(self) -> tuple[Voice, ...]:
        """Everything sounding, lowest key first.

        SORTED HERE so that a caller drawing them does not have to, and by
        (key, channel) rather than by key alone: the same note number on two
        channels is a real MPE state, and a picture whose items swap places
        between frames for no reason is a picture that flickers.
        """
        return tuple(
            Voice(channel=channel, note=key, velocity=velocity,
                  bend=self._bend.get(channel, 0) / _BEND_FULL,
                  # CLAMPED, because a full 7-bit value carrying a fraction is
                  # 16383 against a full scale of 16256 — a hair over 1.0, and
                  # a caller multiplying it by a bar's width would draw past the
                  # end of the bar under the hardest press it will ever see.
                  pressure=min(1.0, self._pressure.get(channel, 0) / _FRAC_FULL),
                  slide=min(1.0, self._slide.get(channel, 0) / _FRAC_FULL),
                  started_at=at, velocity_known=known,
                  strike_bend=strike_bend / _BEND_FULL)
            for (channel, _wire), (velocity, at, known, strike_bend, key)
            in sorted(self._down.items(),
                      key=lambda item: (item[1][4], item[0][0]))
        )

    def take_change(self) -> bool:
        """Whether the picture has moved since this was last asked, and reset.

        THE PUBLISH GATE. ~100 messages a second arrive while somebody plays
        and the tick is 16 ms, so the picture is published per TICK rather than
        per message — and only when it actually moved, or an idle panel would
        emit sixty identical events a second for as long as it is switched on.
        """
        changed, self._changed = self._changed, False
        return changed

    def notes_since(self, when: float) -> int:
        """How many notes have STARTED since a given moment.

        The raw material for deriving a tempo from playing rather than from
        tapping, and for any "how busy is this" reading. Bounded by
        `ONSETS_KEPT`, so a window longer than the last few dozen notes
        under-reports rather than growing a list forever.
        """
        return sum(1 for at in self._onsets if at > when)

    def release_all(self) -> None:
        """Everything up, now — for a caller that knows better than the wire.

        A recall is OURS: the instrument does send all-sound-off on every voice
        channel as the preset changes, and this file honours that, but the
        surface knows the recall left before the device has said anything at
        all. Expression is deliberately NOT reset — a channel's bend and
        pressure are where the hand is, and the hand has not moved.
        """
        if self._down:
            self._down = {}
            self._changed = True
