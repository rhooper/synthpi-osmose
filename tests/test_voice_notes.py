################################################################################
# test_voice_notes.py — the note being played, said in words.
#
# The third drawing of one fact, and the only one that spells it. The lane
# (arp page) puts every voice on a ruler labelled at the Cs; the underlay puts
# each under the page as light and is deliberately not a readout at all;
# neither can be asked at a glance WHICH note that was. `VoiceNotes.qml` names
# them.
#
# Like its two siblings it is a READOUT WITH NO HANDLERS, so the press sweeps
# have nothing to say about it and this file carries the whole burden. What is
# pinned here and nowhere else:
#
#   * THE ALIGNMENT, WHICH IS AN INSTRUCTION AND NOT A PREFERENCE. "Aligned
#     just above the bottom of the macro cells — in the grey area (that is the
#     alignment to use, not a constraint on where on the x axis to draw)." So
#     the bottom edge is held against the BAY's own bottom, and the x is
#     asserted to be free — a later tidy-up that anchored this into the macro
#     bay's own width would satisfy every other test in this file.
#   * WHERE IT SITS IN THE PAINT ORDER, which is the one thing that separates
#     it from the underlay: AFTER the bays, not before them. The underlay is
#     the shell's first child so the glass tiles paint over it at 45%, which
#     is right for light and wrong for words.
#   * WHICH NOTE IS NAMED. The text is the KEY (`note`); the position is the
#     CONTINUOUS pitch (`pitch`). On this instrument a held key bends the
#     whole time it is down, so a label bound to `pitch` renames itself under
#     a finger that never moved — and no count, order or colour test in this
#     file would see it.
#   * WHAT IT COSTS IDLE — no delegates, not invisible ones, for the
#     underlay's own reason.
#
# The voices are `sample_voices()`, a real moment of a real performance, for
# the reason its own docstring gives. Its chord is a tight one (C2..F2), which
# is what lets the clamp and the free-x assertions be made against notes that
# are NOT over the macro bay at all — and the constructed voices below reach
# the other end of the axis, which is.
################################################################################

import re

import pytest

from osmose.core.keyboard import Voice
from osmose.qt import probe
from osmose.qt.models.voices import Voices

from .surface import FACES, Surface, run_for, sample_voices


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    # Not the arp page: the lane already draws voices there, and these labels
    # exist for every OTHER page — the same fixture choice the underlay makes.
    built.models.view.go("fx")
    run_for(0.05)
    yield built
    built.close()


def labels(surface):
    """The note names, in the order the Repeater made them — model order."""
    return probe.find_all(surface.window, "voiceNote")


#: A sharp's `#` is drawn raised and smaller, so `text` carries markup — see
#: `Theme.noteMarkup`. This is what a READER sees, which is what almost every
#: test here is actually about; the markup itself has two tests of its own.
TAGS = re.compile(r"<[^>]+>")


def spoken(item):
    """One label's text with its typography taken back off."""
    return TAGS.sub("", item.property("text"))


def constructed(note, pressure, *, channel=1, velocity=127, known=False):
    """`test_voice_underlay.py`'s own helper, mirrored — the point, both
    places, is a note the real chord cannot supply."""
    return Voice(channel=channel, note=note, velocity=velocity, bend=0.0,
                 pressure=pressure, slide=0.0, started_at=0.0,
                 velocity_known=known)


def scene_bottom(item):
    """An item's bottom edge in the window's own frame."""
    from PySide6.QtCore import QPointF

    return item.mapToScene(QPointF(0.0, item.height())).y()


# ── What it says ─────────────────────────────────────────────────────────


def test_every_sounding_voice_is_NAMED(surface):
    assert surface.named("voiceNotes").property("visible")
    drawn = [spoken(item) for item in labels(surface)]
    assert len(drawn) == len(sample_voices())
    assert drawn == ["C2", "D2", "E2", "F2"], \
        "the real chord stopped being the one this file reasons about"
    surface.assert_quiet()


def test_MIDDLE_C_IS_C4_which_is_the_convention_the_whole_panel_uses(surface):
    """MIDI 60 is C4 here — the voice axis runs C0 (12) to C8 (108), the lane
    labels its ticks off that, and the vendor's presets are written against
    it. An octave-out note table is the one thing `Theme.noteName` can get
    wrong while every count and position test in this file still passes."""
    surface.models.voices.set_voices((
        constructed(note=12, pressure=0.5),     # C0, the axis floor
        constructed(note=60, pressure=0.5),     # middle C
        constructed(note=61, pressure=0.5),     # sharps, never flats
        constructed(note=108, pressure=0.5),    # C8, the axis ceiling
    ))
    surface.settle()
    assert [spoken(item) for item in labels(surface)] == \
        ["C0", "C4", "C#4", "C8"]


def test_the_WORD_is_the_key_struck_and_only_the_POSITION_follows_the_bend(
        surface):
    """A held key on an Osmose bends the whole time it is down. The name has
    to state the key — the fact a word can carry — and the x has to state the
    continuous pitch, which is what makes the label read as belonging to the
    column of light under it. Bound the other way round the letter changes
    under a finger that never moved."""
    # A SMALL bend, on purpose: the axis clamps anything past C8, and a
    # clamped voice would prove the clamp rather than the binding.
    bent = Voice(channel=1, note=60, velocity=127, bend=0.05, pressure=0.5,
                 slide=0.0, started_at=0.0, velocity_known=False)
    assert bent.note < bent.pitch < Voices.PITCH_HI, \
        "the fixture stopped exercising the bend inside the axis"
    surface.models.voices.set_voices((bent,))
    surface.settle()
    label, = labels(surface)
    assert spoken(label) == "C4", "the name followed the bend"

    notes = surface.named("voiceNotes")
    span = Voices.PITCH_HI - Voices.PITCH_LO
    want = (bent.pitch - Voices.PITCH_LO) / span * notes.width()
    centre = label.property("x") + label.width() / 2
    assert abs(centre - want) < 0.6, "the position did NOT follow the bend"


def test_a_SHARP_is_raised_and_SMALLER_and_a_natural_is_left_alone(surface):
    """The owner's ask, off the panel: `F#4` and `G4` a semitone apart ran
    together, because the sharp is three glyphs to the natural's two and `#`
    carries as much ink as a letter. Raised and smaller it reads as a
    MODIFIER on the letter, which is what it is.

    Asserted structurally, not against a pixel count: the span's size must be
    strictly SMALLER than the item's own, and raised. A natural must carry no
    markup at all — a function that wrapped what needs no wrapping would pass
    every name test in this file while putting a `<span>` round every label
    on the panel."""
    surface.models.voices.set_voices((
        constructed(note=65, pressure=0.5),      # F4, natural
        constructed(note=66, pressure=0.5),      # F#4
    ))
    surface.settle()
    natural, sharp = labels(surface)

    assert "<" not in natural.property("text"), \
        "a natural was marked up — noteMarkup wrapped what needs no wrapping"
    assert natural.property("text") == "F4"

    marked = sharp.property("text")
    assert "vertical-align:super" in marked, "the sharp is not raised"
    smaller = re.search(r"font-size:(\d+)px", marked)
    assert smaller, marked
    assert 0 < int(smaller.group(1)) < sharp.property("font").pixelSize(), \
        "the raised sharp is not smaller than the name it modifies"
    assert spoken(sharp) == "F#4", "the markup changed the NAME"


def test_the_raised_sharp_costs_well_under_a_full_glyph(surface):
    """What the change is FOR, measured — the same letter, natural against
    sharp, so the `#` is the only difference. Against the fixture's own face
    it costs ~6.2px on a 19.6px `F4`, about a third; a third full-size glyph
    would be half again as much, which is what made `F#4 G4` read as one blob.

    A ceiling rather than an equality: it is a font measurement, and the
    fixture pins DejaVu (`surface.FACES`) where the Pi resolves IBM Plex Sans
    Condensed. What must not happen is a quiet return to a full-size `#`, and
    at 40% that is what this catches.

    IT DOES NOT CLAIM THEY STOP OVERLAPPING. At ~17.8px a semitone two
    adjacent labels still share pixels — `Text` width includes side bearing,
    so the GLYPHS clear where the items do not — and one line at one height
    is the instruction. This makes the collision smaller, not absent."""
    for natural_note in (65, 69):                # F4/F#4, then A4/A#4
        surface.models.voices.set_voices((
            constructed(note=natural_note, pressure=0.5),
            constructed(note=natural_note + 1, pressure=0.5),
        ))
        surface.settle()
        natural, sharp = labels(surface)
        added = sharp.width() - natural.width()
        assert added > 0, "the sharp drew no wider at all — is it drawing?"
        assert added < natural.width() * 0.40, (
            f"the sharp added {added:.1f}px to a {natural.width():.1f}px "
            "name — that is a full-size glyph, not a raised mark")


# ── Where it sits ────────────────────────────────────────────────────────


#: How far the type's own bottom sits above the macro bay's bottom edge. The
#: owner MEASURED this on the panel THREE TIMES — it shipped at 6, went to 3
#: ("move the text down 3px"), and then to 1 once the face and the size had
#: both changed under it ("move labels down 2px"). So it is pinned exactly
#: rather than as a band: a later "tidy" back to a rounder number is a change
#: to something that was looked at on the instrument, which is what this
#: constant exists to say.
BAND_MARGIN = 1


def test_the_band_sits_JUST_ABOVE_the_bottom_of_the_macro_cells(surface):
    """THE OWNER'S OWN ALIGNMENT. The macro cells fill the bay, so their
    bottom IS the bay's bottom — anchored rather than computed from
    `Theme.headerHeight + Theme.macroHeight`, so the band follows if either
    metric moves. Never past the bay's edge into the detail row underneath,
    and never floating up off its floor. Baseline names only — a staggered
    name hangs one line BELOW, by design (see the stagger tests)."""
    floor = scene_bottom(surface.named("macroBay"))
    surface.models.voices.set_voices((
        constructed(note=30, pressure=0.5),
        constructed(note=64, pressure=0.5),
    ))
    surface.settle()
    assert labels(surface)
    for label in labels(surface):
        bottom = scene_bottom(label)
        assert bottom <= floor, "a note name hung below the macro cells"
        assert abs((floor - bottom) - BAND_MARGIN) < 0.6, \
            f"the band moved off the measured {BAND_MARGIN}px"


def test_the_face_is_the_NARROW_role_which_is_the_labels_alone(surface):
    """The owner asked for a narrower font, twice — first "use a narrower
    font" (which moved this off the MONO role onto the label one) and then
    "try arial narrow", which is this: a THIRD role, `faceNarrow`, resolved
    from its own preference list led by Liberation Sans Narrow — Arial
    Narrow's metrics under a licence this project can ship.

    THE ROLE IS THE WHOLE POINT, AND IT IS WHY THIS IS NOT A LINE IN
    `LABEL_FACES`. Adding a narrower face there would re-letter the entire
    panel — every knob caption, every tab, the preset panel — and every width
    budget on the surface was measured against whatever that list resolves
    to. Nothing reports a tab leaving the panel; it simply is not drawn. So
    the note labels carry their own role and nothing already measured moves.

    Asserted against the role and never a family name: the fixture pins three
    distinct families (`surface.FACES`), the Pi resolves Liberation Sans
    Narrow and the dev Mac Arial Narrow. The fixture's narrow face is
    deliberately NOT its label face, or this test could not tell the two
    bindings apart."""
    assert len({FACES["faceLabel"], FACES["faceValue"],
                FACES["faceNarrow"]}) == 3, \
        "the fixture stopped telling the three roles apart"
    for label in labels(surface):
        family = label.property("font").family()
        assert family == FACES["faceNarrow"], family
        assert family != FACES["faceValue"], \
            "the note names went back to the mono face"
        assert family != FACES["faceLabel"], \
            "the note names fell back to the panel's own label face"


def test_the_narrow_face_is_SHIPPED_not_merely_preferred(surface):
    """`deploy/fonts/` is registered before anything is resolved, so a face in
    it wins over whatever the machine has — which is the only way a render on
    the dev Mac is evidence about the panel.

    THIS EXISTS BECAUSE THE MECHANISM WAS DEAD. `config.py` carried
    `load_bundled()` and a comment about IBM Plex winning on a Lite image for
    as long as anyone can tell, while `deploy/fonts/` DID NOT EXIST — so it
    registered nothing, every machine fell down the preference list to
    whatever it happened to have, and the dev Mac and the Pi silently drew two
    different panels. Nothing failed. A preference list whose leader is not
    installed anywhere is not a choice, it is a comment.

    So: whatever `NARROW_FACES` leads with must actually be in the bundle."""
    from osmose.qt import config

    added = config.load_bundled()
    assert added, "deploy/fonts/ registered nothing — the bundle is gone"
    assert config.NARROW_FACES[0] in added, (
        f"NARROW_FACES leads with {config.NARROW_FACES[0]!r}, which "
        f"deploy/fonts/ does not supply (it has {added})")


def test_the_note_size_is_NOT_the_label_size_and_that_is_the_point(surface):
    """`sizeNote` is smaller than `sizeLabel` without being smaller on screen.
    The narrow face's cap height at 17px is taller than the label face's, so
    drawing it at `sizeLabel` would render visibly BIGGER type while every
    measurement that chose the face says it got narrower — the exact trap the
    cap-height normalisation exists to avoid.

    Pinned as a RELATIONSHIP, not a number: if the two are ever made equal,
    somebody has either changed the face or lost the reason."""
    theme_note = surface.named("voiceNotes")
    drawn = {label.property("font").pixelSize() for label in labels(surface)}
    assert len(drawn) == 1, "the labels stopped agreeing about their size"
    size = drawn.pop()
    assert 0 < size, size
    assert theme_note.height() > size, \
        "the band lost the room for the type's own descender"


def test_the_narrow_role_FALLS_BACK_so_it_can_never_be_empty(surface):
    """`faceNarrow` is additive: `registry.build` defaults it to "" and the
    several dozen surfaces in this suite that pass only two faces must go on
    drawing what they always drew. `Ui.faceNarrow` returning `faceLabel` in
    that case is what makes the role safe to add — a machine with none of the
    narrow faces, and every caller written before this existed, land on the
    face the panel already uses rather than on Qt's default sans."""
    from osmose.qt.models.ui import Ui

    bare = Ui("Some Label Face", "Some Mono Face")
    assert bare.faceNarrow == "Some Label Face"

    asked = Ui("Some Label Face", "Some Mono Face", face_narrow="A Narrow One")
    assert asked.faceNarrow == "A Narrow One"


def test_SPACED_labels_share_ONE_baseline_whatever_their_note(surface):
    """Names that do not collide stay on one line, whatever their pressure
    or octave — the stagger is for collisions and nothing else."""
    surface.models.voices.set_voices((
        constructed(note=30, pressure=0.1),
        constructed(note=64, pressure=0.9),
        constructed(note=90, pressure=0.5),
    ))
    surface.settle()
    assert len({scene_bottom(item) for item in labels(surface)}) == 1


def test_the_x_is_NOT_confined_to_the_macro_bay(surface):
    """"...not a constraint on where on the x axis to draw." The real
    chord is C2..F2, which on the C0..C8 axis is nowhere near the bay: these
    labels land on the preset panel's own lower chassis, and that is
    correct. A later tidy-up that parented this inside the bay would pass
    every other test in this file and fail this one."""
    rule = surface.named("appShell").property("macroRule")
    assert rule > 0
    assert all(item.property("x") < rule for item in labels(surface)), \
        "the real chord stopped landing left of the macro rule"


def test_a_note_at_the_top_of_the_axis_lands_ON_the_macro_cells(surface):
    """The other half of the same freedom — and the clamp with it. The axis
    already pins an out-of-range pitch to an end, and a label CENTRED on
    that end would hang half off the panel."""
    surface.models.voices.set_voices((constructed(note=127, pressure=0.5),))
    surface.settle()
    label, = labels(surface)
    notes = surface.named("voiceNotes")
    rule = surface.named("appShell").property("macroRule")
    assert label.property("x") > rule, "a top note missed the macro cells"
    assert label.property("x") + label.width() <= notes.width() + 0.6, \
        "a clamped label hung off the right of the panel"


def test_it_paints_OVER_the_bays_which_is_what_separates_it_from_the_light(
        surface):
    """The underlay is the shell's FIRST child so every tile paints over it
    at 45% glass — right for light, wrong for words. These are declared
    after both bays and therefore over them. Nothing else in this suite
    would notice a name gone to 45% on a near-black tile: it would still be
    counted, positioned and coloured exactly as asserted above."""
    order = [item.objectName() for item in
             surface.named("appShell").childItems()]
    assert order.index("voiceNotes") > order.index("macroBay")
    assert order.index("voiceNotes") > order.index("detailBay")
    assert order.index("voiceNotes") > order.index("voiceUnderlay")
    # ...and still UNDER everything that takes the whole panel.
    for over in ("presetBrowser", "infoView", "screensaver", "dimOverlay"):
        assert order.index("voiceNotes") < order.index(over), over


# ── What it costs, and what turns it off ─────────────────────────────────


def test_the_colour_answers_the_SHARED_voice_rule(surface):
    """The word and the light under it must be one voice. Read off the LIVE
    items, the underlay's own way: a copy of the rule in either file would
    agree today and drift the day somebody edits one of them."""
    glows = probe.find_all(surface.window, "voiceGlow")
    for label, glow in zip(labels(surface), glows, strict=True):
        # `.name()`, not the QColor itself: a `Text.color` and a held
        # `color` property of the same rgb do not compare equal — they
        # reach Python with different QColor specs, and the inequality
        # reads as a colour bug that is not there.
        assert label.property("color").name() == \
            glow.property("voiceColour").name()


def test_nothing_sounding_means_no_delegates_not_invisible_ones(surface):
    """Idle must be FREE, on the underlay's own terms — an invisible
    delegate still re-binds on `dataChanged` at up to sixty a second."""
    assert labels(surface)
    surface.models.voices.set_voices(())
    surface.settle()
    assert not surface.named("voiceNotes").property("visible")
    assert not labels(surface)

    surface.models.voices.set_voices(sample_voices())
    surface.settle()
    assert len(labels(surface)) == len(sample_voices())
    surface.assert_quiet()


def test_browsing_gates_the_names_off_covered_is_not_free(surface):
    """The browser's wash takes the whole panel, and covered is not free."""
    assert labels(surface)
    surface.models.view.go("presets")
    surface.settle()
    assert not surface.named("voiceNotes").property("visible")
    assert not labels(surface)


def test_the_fade_is_fed_by_the_ease_the_freeze_reaches(surface):
    """One event, one arrival: a name that snapped in while its light faded
    up would read as two things happening, so this shares the underlay's own
    `Theme.easeExternal`. Read the same way the underlay's own test reads it
    — the frozen-surface walk only catches an animation RUNNING during its
    settle, so a local `duration: 180` would pass that and put the offline
    notice's bug back. This surface is frozen by default, so the binding is
    proven by reading it."""
    notes = surface.named("voiceNotes")

    def animations(node):
        for child in node.children():
            if "Animation" in child.metaObject().className():
                yield child
            yield from animations(child)

    found = list(animations(notes))
    assert found, "the arrival fade's animation is not in the tree"
    assert all(a.property("duration") == 0 for a in found), (
        "an animation in the note labels holds a duration freeze_animations "
        "could not zero — a local constant is the offline notice's bug")


def test_a_SEMITONE_neighbour_drops_ONE_line_below_and_keeps_its_x(surface):
    """THE STAGGER (2026-11-30). On the C0..C8 axis a semitone is ~13px and
    a name ~20px, so a chromatic neighbour drops one `linePitch` under the
    baseline — DOWN, the owner's choice, because a raised line sat over each
    macro knob's tick dash — and its x still centres on its own column."""
    surface.models.voices.set_voices((
        constructed(note=60, pressure=0.5),
        constructed(note=61, pressure=0.5),
    ))
    surface.settle()
    notes = surface.named("voiceNotes")
    by_name = {spoken(item): item for item in labels(surface)}
    low, high = by_name["C4"], by_name["C#4"]
    drop = scene_bottom(high) - scene_bottom(low)
    assert abs(drop - notes.property("linePitch")) < 0.6, drop
    floor = scene_bottom(surface.named("macroBay"))
    assert scene_bottom(low) <= floor, "the BASELINE name left the bay"


# ── The transposition, stated where the names are ────────────────────────


@pytest.mark.parametrize("transpose, said", [(-12, "−1 OCT"),
                                             (24, "+2 OCT"), (4, "+4 ST")])
def test_a_TRANSPOSED_preset_is_stated_at_the_line_end_AND_beside_the_name(
        surface, transpose, said):
    """The names are the KEYS pressed, so the sound being elsewhere has to be
    said. Two homes on trial (the owner's call): the end of this line, and
    beside the preset's name."""
    surface.models.current.set_patch({"transpose": transpose})
    surface.settle()
    for name in ("voiceTranspose", "presetTranspose"):
        badge = surface.named(name)
        assert badge.property("visible"), name
        assert badge.property("text") == said


def test_an_UNTRANSPOSED_preset_wears_no_badge(surface):
    surface.models.current.set_patch({"transpose": 0})
    surface.settle()
    assert not surface.named("voiceTranspose").property("visible")
    assert not surface.named("presetTranspose").property("visible")
