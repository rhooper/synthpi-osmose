################################################################################
# voices.py — every sounding note, as rows the voice lane draws.
#
# `core/keyboard.py` decodes the MPE stream into `Voice` tuples and the engine
# publishes them at most once a tick and only when something moved. This model
# is the surface's copy, and its whole design is the update rate: while
# somebody plays expressively that is up to sixty updates a second, which is a
# rate no other model on this surface is asked to take.
#
# ─── WHY A `QAbstractListModel`, STATED IN NUMBERS ───────────────────────────
#
# A `property var` list of dicts re-instantiates every delegate each time the
# property is assigned — ~12 delegates, 60 times a second, on a Pi that is
# currently throttled to 600 MHz. A list model splits the two things that
# actually happen:
#
#   * EXPRESSION MOVED (bend, pressure, slide) — the common case, every tick
#     while playing. The voice SET is unchanged, so this is one
#     `dataChanged(0, n-1, [Pitch, Pressure, Slide])` and the delegates
#     persist; only the bindings on those three roles re-evaluate.
#   * A NOTE BEGAN OR ENDED — once per key event, not per tick. The rows
#     change identity, so this is a model reset of at most a dozen rows.
#
# The identity of a row is `(channel, note)`, exactly the key the decoder
# holds a sounding note by, and the order is the decoder's own — by note then
# channel — so rows do not swap places while a bend moves through another
# voice's pitch. `dataChanged` NAMES its roles because that is the contract:
# a role left off the list is a value the delegate never re-reads
# (`PageModel.INFLUENCED` is the scar).
#
# ─── THE VELOCITY ROLE, AND THE DECISION IT OVERTURNS ────────────────────────
#
# This section said "NO VELOCITY ROLE, DELIBERATELY" while the play port —
# the only source of real velocity this instrument produces — was drained
# unparsed. The port is OPEN now and `Keyboard.strike` joins its note-ons to
# the Haken voices, so the value varies and the lane draws it: the old
# reasoning's condition ("fed by a value that never varies") no longer holds,
# and the overturn is recorded in the design doc's third addendum rather
# than silently.
#
# `velocityKnown` rides beside it because the join can FAIL — a MIDI-injected
# note, a play port gone quiet, a mode nobody has measured — and the wire's
# constant 127 must not be drawn as a measurement. The drawings fall back to
# pressure, which is the picture this surface always drew.
#
# ─── NO SLIDE ROLE ANY MORE, by the same doctrine that refused velocity ──────
#
# The colour rule became octave-plus-pressure (the owner's ask: octave says
# where, orange says how hard), so nothing draws slide — and a role nothing
# draws is the `stale.labels` shape this header used to cite about velocity.
# The core still DECODES slide (`Voice.slide`); the day a drawing wants Y
# back, the field is waiting and this model grows the role again.
################################################################################

import math

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    Qt,
    Signal,
)


class Voices(QAbstractListModel):
    """What is under the hands right now. Registered as `Voices` under `Osmose`.

    NOT `Keys` — that is QtQuick's own attached type, and a singleton by that
    name would shadow it inside every Item — and not `Keyboard`, which is the
    search keyboard component already in the module.
    """

    # ── The pitch axis, ONE home for two drawings ────────────────────────
    #
    # The voice lane and the voice underlay deliberately share one axis, so a
    # note glows under the page exactly where its bar stands on the lane. Both
    # QML files BIND these rather than declaring their own — two copies of one
    # axis is how the two drawings would come to disagree, silently, with
    # every count and every order test still passing.
    #
    # C0..C8 (MIDI 12..108), FIXED — the owner's ask of 2026-11-30: "all 8
    # octaves fit without shifting left/right". The keybed is C2..C6 (36..84,
    # measured: the committed `keyboard-mpe-haken` performance touches 36 and
    # 84 exactly) and the octave buttons move it two octaves each way, so
    # this is every note the keybed can play under any octave shift, on one
    # axis that never moves. It replaces C1..C7-plus-a-slide (2026-09-18),
    # whose window followed the lowest note in whole octaves; git history
    # has it. (The axis's whole history: A0..C8 at birth, the measured
    # C2..C6, C1..C7, C1..C7 sliding, C0..C8, all of MIDI for a day, this.)
    #
    # IT IS AN AXIS OF KEYS, and that is what lets it be this narrow. The
    # Haken port reports the key PLUS the preset's own transposition (up to
    # +-24 in the factory library), which pushed 'distortion guitar' off the
    # left edge and briefly made this 0..127. Since 2026-12-01 a voice's
    # `note` is the key pressed (`Keyboard.transpose`), so only the octave
    # buttons move a note along here.
    # `test_REAL_the_keybed_sits_INSIDE_the_axis` holds the containment.
    #
    # Notes from OUTSIDE the axis are still defined: MIDI runs 0..127 and
    # every drawing CLAMPS a pitch to the axis ends rather than drawing
    # off-panel — a note at 120 pins at the right edge, visible and
    # wrong-looking, which is the honest state.
    PITCH_LO = 12.0
    PITCH_HI = 108.0

    #: How close two notes may be, in semitones, before their NAMES collide
    #: and `VoiceNotes.qml` drops one onto its second line. At 96 semitones
    #: across the 1280px panel a semitone is ~13.3px and a name like `C#4`
    #: is ~20px, so one semitone collides and two (~26.7px) clear.
    LABEL_GAP = 2.0

    #: How many octave bands the axis holds: eight whole octaves C0..C8 plus
    #: the top C, which is the last band alone (as is anything clamped in
    #: from above). `Theme.voiceHue` must hold exactly this many entries —
    #: test_design compares the two counts — because the band index is this
    #: model's `octave` role and the colour is Theme's `voiceColour(octave, …)`.
    OCTAVES = int((PITCH_HI - PITCH_LO) // 12) + 1

    Channel = Qt.UserRole + 1
    Note = Qt.UserRole + 2
    Pitch = Qt.UserRole + 3
    Pressure = Qt.UserRole + 4
    Velocity = Qt.UserRole + 5
    VelocityKnown = Qt.UserRole + 6
    Octave = Qt.UserRole + 7
    Flare = Qt.UserRole + 8
    Tier = Qt.UserRole + 9

    ROLES = {
        Channel: b"channel", Note: b"note", Pitch: b"pitch",
        Pressure: b"pressure", Velocity: b"velocity",
        VelocityKnown: b"velocityKnown", Octave: b"octave",
        Flare: b"flare", Tier: b"tier",
    }

    #: How long the strike stays visible, in seconds. The underlay spends it
    #: as an ATTACK — see `Flare` in `data()` — and 0.35 s is a judgement
    #: rather than a measurement: long enough to be seen (~21 frames at 60 Hz),
    #: short enough to read as a hit rather than a swell, and over well before
    #: a held note has settled. Nobody has watched this on the panel yet.
    FLARE_S = 0.35

    #: What can move without a note beginning or ending. `Note` and `Channel`
    #: are the row's IDENTITY — when either changes the row is a different
    #: voice and the set path below resets instead. `Velocity` and
    #: `VelocityKnown` are here because the strike may REACH BACK: the play
    #: port can drain after the Haken port in the same poll, correcting a
    #: voice already on screen — a role left off this list is a value the
    #: delegate never re-reads (`PageModel.INFLUENCED` is the scar). `Octave`
    #: because a bend can carry the continuous pitch across a C, and `Tier`
    #: because a bend can carry it next to (or away from) a neighbour.
    MOVED = [Pitch, Pressure, Velocity, VelocityKnown, Octave, Flare, Tier]

    countChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        #: The engine's `Voice` dataclasses, held as-is. `data()` reads
        #: attributes straight off them — copying into dicts per update would
        #: be work per tick for no reader.
        self._voices: tuple = ()
        #: Each row's label line, parallel to `_voices`. See `_tiers`.
        self._tier: tuple = ()
        #: The moment `_voices` describes, on the engine's clock. `Flare` is
        #: the only reader; it is stored rather than sampled because a model
        #: that called `time.monotonic()` itself would disagree with
        #: `Voice.started_at` under every test that drives a fake clock.
        self._at: float = 0.0

    # ── Qt's side ────────────────────────────────────────────────────────

    def roleNames(self) -> dict:
        return {role: QByteArray(name) for role, name in self.ROLES.items()}

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._voices)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._voices):
            return None
        voice = self._voices[index.row()]
        if role == self.Channel:
            return voice.channel
        if role == self.Note:
            return voice.note
        if role == self.Pitch:
            return voice.pitch
        if role == self.Pressure:
            return voice.pressure
        if role == self.Velocity:
            # 0..1, the drawings' unit — pressure and slide already arrive
            # normalised from the core, and a delegate dividing by 127 itself
            # is a constant waiting to be wrong in one of two files.
            return voice.velocity / 127.0
        if role == self.VelocityKnown:
            return voice.velocity_known
        if role == self.Flare:
            # THE STRIKE AS AN ATTACK, 1.0 down to 0.0 over `FLARE_S`.
            #
            # WHY THE UNDERLAY CANNOT JUST DRAW `Velocity` THE WAY THE LANE
            # DOES. Expressive E state the mechanism (docs/VENDOR_DOCUMENTATION
            # §6.1): the Osmose does not use MIDI velocity internally, and the
            # velocity it sends is derived from the pressure axis MOTION. So
            # velocity is a RATE, sampled as the note begins, where `pressure`
            # is a LEVEL that goes on moving for as long as the key is held.
            # The lane can spend a rate on bar HEIGHT because a bar is read
            # once; a layer of light that stood at the strike forever would be
            # asserting that the rate is still true a minute later.
            #
            # An attack is the honest shape for it, and it is the shape the
            # instrument itself has: velocity IS how fast pressure came on.
            #
            # ZERO WHEN THE STRIKE IS NOT A MEASUREMENT, which is the same
            # refusal `velocity_known` exists for — the Haken port sends a
            # constant 127 and a flare drawn off it would fire identically for
            # every note ever played, which is a fact about the wire.
            if not voice.velocity_known:
                return 0.0
            age = self._at - voice.started_at
            if age < 0.0 or age >= self.FLARE_S:
                return 0.0
            # Quadratic ease-out: most of it is spent in the first third, so it
            # reads as a hit decaying rather than a linear ramp being lowered.
            return (voice.velocity / 127.0) * (1.0 - age / self.FLARE_S) ** 2
        if role == self.Tier:
            return self._tier[index.row()]
        if role == self.Octave:
            # Which band of the keybed the CONTINUOUS pitch is in right now —
            # clamped, like the drawings' x, so an out-of-axis note wears the
            # end band's colour rather than indexing off the table.
            return max(0, min(self.OCTAVES - 1,
                              int((voice.pitch - self.PITCH_LO) // 12)))
        return None

    # ── The axis, as QML reads it ────────────────────────────────────────
    @Property(float, constant=True)
    def pitchLo(self) -> float:
        """The axis floor: C0, two octaves under the keybed."""
        return self.PITCH_LO

    @Property(float, constant=True)
    def pitchHi(self) -> float:
        """The axis ceiling: C8, two octaves over the keybed."""
        return self.PITCH_HI

    @Property(int, constant=True)
    def octaves(self) -> int:
        """How many octave bands the axis holds — what `Theme.voiceHue` must
        match, and what a QML-side test can read without importing Python."""
        return self.OCTAVES

    @Property(int, notify=countChanged)
    def count(self) -> int:
        """How many notes are sounding. The lane's `N VOICES` readout and its
        empty state both hang off this, and it notifies only when the NUMBER
        moves — a bend sweeping through twelve held notes says nothing here."""
        return len(self._voices)

    # ── The wiring's side ────────────────────────────────────────────────

    def _tiers(self, voices: tuple) -> tuple:
        """Which line each voice's NAME goes on: 0 the baseline, 1 below it.

        Walked lowest pitch first, each name takes the baseline if it clears
        the last name placed there by `LABEL_GAP`, else the second line if it
        clears that one's, else the baseline anyway — three names inside two
        semitones cannot all be separated on two lines, and an overlap drawn
        where the notes are is honest where a name moved elsewhere is not. So
        a chromatic run alternates 0/1/0/1 and a whole-tone pair stays 0/0.
        """
        tiers = [0] * len(voices)
        last = [-math.inf, -math.inf]
        for i in sorted(range(len(voices)), key=lambda i: voices[i].pitch):
            pitch = voices[i].pitch
            tier = (0 if pitch - last[0] >= self.LABEL_GAP
                    else 1 if pitch - last[1] >= self.LABEL_GAP
                    else 0)
            tiers[i] = tier
            last[tier] = pitch
        return tuple(tiers)

    def set_voices(self, voices: tuple, at: float = 0.0) -> None:
        """One `KeyboardState`, already gated to once a tick by the engine.

        EMPTY IS A STATEMENT — a recall lets go of everything before the
        device has said anything, and the lane must clear at that moment
        rather than hold the previous preset's hands on screen.

        `at` is the event's own moment, and `Flare` is what reads it. It
        defaults so that the several tests and fixtures that build a picture
        without a clock keep working; they get flare 0, which is what a voice
        with no measured strike would give them anyway.

        **THE FLARE DECAYS ON PUBLICATIONS, NOT ON TIME.** This model is only
        re-read when `dataChanged` fires, so a note held perfectly still —
        no pressure movement, no bend — stops republishing and its flare stops
        where it stood. On this instrument that is close to unreachable, since
        pressure is the expression axis and never sits exactly still under a
        finger; it is written down because it is the one way the attack can
        look wrong, and the fix if it ever shows would be a tick the engine
        already has rather than an animation in the QML.
        """
        voices = tuple(voices)
        self._at = at
        same_set = (
            len(voices) == len(self._voices)
            and all(new.channel == old.channel and new.note == old.note
                    for new, old in zip(voices, self._voices))
        )
        if same_set:
            if not voices:
                return                      # still nothing; nothing to say
            self._voices = voices
            self._tier = self._tiers(voices)
            self.dataChanged.emit(self.index(0, 0),
                                  self.index(len(voices) - 1, 0), self.MOVED)
            return
        count_moved = len(voices) != len(self._voices)
        self.beginResetModel()
        self._voices = voices
        self._tier = self._tiers(voices)
        self.endResetModel()
        if count_moved:
            self.countChanged.emit()
