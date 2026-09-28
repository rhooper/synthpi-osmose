// VoiceLane.qml — every sounding note, drawn live against a fixed pitch axis.
//
// The only place on this surface that shows what the hands are DOING. The
// Osmose reports its whole performance — note, continuous pitch, pressure and
// the Y dimension, at up to a hundred messages a second — and until this lane
// the application decoded all of it and drew none.
//
// ─── WHAT ENCODES WHAT, AND WHY ─────────────────────────────────────────────
//
// x is `pitch` — the CONTINUOUS pitch, note plus bend, because on an Osmose
// the pitch under a finger moves and a picture drawn on note numbers alone
// shows a keyboard played by somebody who never does (core/keyboard.py says
// this on `Voice.pitch`). The axis is C1..C7 — the keybed's measured C2..C6
// plus an octave each side, the owner's request, so MIDI-injected notes the
// engine allocates have somewhere to stand instead of pinning at the keybed's
// edge; `models/voices.py` records the override of the measured choice.
// FIXED for the badge's reason: a fixed silhouette makes two moments
// comparable. The bounds live on `Voices` (one home, the underlay binds the
// same two), and pitches beyond them still clamp to the ends rather than
// leaving the lane — visible and wrong-looking, which is the honest state.
//
// Bar HEIGHT is the STRIKE — velocity, when it is a measurement. The play
// port is parsed now (`Keyboard.strike` joins its note-ons to the Haken
// voices by key), and `velocityKnown` says whether the join happened: when it
// did not — a MIDI-injected note, a quiet play port, a mode nobody has
// measured — the bar falls back to PRESSURE, which is the picture this lane
// always drew, rather than standing at the wire's constant 127. Over a small
// stub either way, so a resting note is still a note on screen.
//
// Bar COLOUR is `Theme.voiceColour` — the octave hue warmed toward orange by
// pressure — and the DIFFUSION around the bar spreads with pressure too:
// a barely-held note is a tight cool line, a hard-pressed one a warm glow.
// The rule lives in Theme because the underlay draws the identical one, and
// a colour rule in only one of two files makes the same note two different
// things on one panel. Slide is no longer drawn anywhere — the colour
// channel it rode is spoken for, and the overturn is in the design doc's
// third addendum.
//
// (This header said VELOCITY IS DELIBERATELY ABSENT until the owner asked
// for it; the flag its absence rested on, `discard=True`, is gone and
// `wire/ports.py` records the trade inverted.)
//
// ─── NOTHING HERE ANIMATES ──────────────────────────────────────────────────
//
// No Timer, no Behavior, no animation anywhere in this file. The data itself
// is continuous — the engine publishes at most once a tick and only when the
// picture moved — and an animation smoothing 60 Hz data would only fight it.
// It also keeps `test_a_frozen_surface_has_NOTHING_still_moving_in_it` exactly
// as strong as it is.

import QtQuick
import Osmose

Rectangle {
    id: root

    // C1 (24) .. C7 (96): the keybed plus an octave each side. BOUND, never
    // declared — the underlay shares this axis and two local copies is how
    // they would drift.
    readonly property real pitchLo: Voices.pitchLo
    readonly property real pitchHi: Voices.pitchHi

    // The page accent — the same hue the tempo tile and the run pip use, so
    // the lane reads as part of the arp page rather than a ninth category.
    readonly property color accent: Theme.categoryColour("time", true, false)

    // BELOW THIS, SAY NOTHING. The help block expands to four slots and takes
    // most of the band; a 110px sliver of a seven-octave axis is not a
    // reading, it is decoration pretending to be one. Hiding is a stated choice here, not
    // a silent budget failure: the help block is setup text, read rarely, and
    // while it is open the lane's absence is the honest state.
    readonly property int minimumWidth: 260
    visible: width >= minimumWidth

    radius: Theme.radius
    color: Theme.pageWash("arp")
    border { width: 1; color: Theme.wellEdge }

    // ── The plot's own rectangle ─────────────────────────────────────────
    readonly property real plotLeft: 14
    readonly property real plotWidth: width - plotLeft * 2
    readonly property real ceiling: 36          // under the KEYS label
    readonly property real floorLine: height - 30  // above the octave labels
    readonly property real room: floorLine - ceiling

    function pitchX(pitch) {
        const t = (pitch - pitchLo) / (pitchHi - pitchLo)
        return plotLeft + Math.max(0, Math.min(1, t)) * plotWidth
    }

    Text {
        anchors { top: parent.top; left: parent.left
                  topMargin: 10; leftMargin: 12 }
        text: "KEYS"
        color: Theme.inkDim
        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
               letterSpacing: 2.0 }
    }

    // How many notes are sounding, while any are. `count` has its own notify
    // and moves only when the NUMBER does — a bend sweeping through twelve
    // held notes re-reads nothing here.
    Text {
        objectName: "voiceCount"
        anchors { top: parent.top; right: parent.right
                  topMargin: 10; rightMargin: 12 }
        visible: Voices.count > 0
        text: Voices.count + (Voices.count === 1 ? " VOICE" : " VOICES")
        color: root.accent
        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
               letterSpacing: 1.4 }
    }

    // ── The axis ─────────────────────────────────────────────────────────
    Rectangle {
        x: root.plotLeft; y: root.floorLine
        width: root.plotWidth; height: 1
        color: Theme.fade(Theme.ink, 0.16)
    }

    // A tick and a label at every C. Seven of them — still sparse enough to
    // be a ruler rather than a grid at ~91px apart on the lane's usual width.
    // The first and last sit ON the axis ends, so their labels align INWARD
    // from their ticks: a centred end label overhangs the plot inset, which
    // is how C8 rendered half off the lane's edge on the original 88-key axis.
    //
    // EVERY NUMBER HERE USED TO BE HARDCODED, AND THE AXIS NOW MOVES. This
    // read `octaves: 7`, `24 + index * 12` and `"C" + (index + 1)` — three
    // copies of an origin that was fixed when they were written and is not
    // any more (2026-09-18: the window slides in whole octaves when a note
    // is played outside it). Left alone, the bars and the glow would have
    // moved while this ruler stayed put, labelling C1 where C3 now stands —
    // and nothing would have failed, because no test on the underlay or the
    // note labels reads a tick's own text. `test_the_ruler_FOLLOWS_the_axis`
    // is the gate that does.
    readonly property int octaves: Voices.octaves
    Repeater {
        model: root.octaves

        Item {
            required property int index
            readonly property int octaveNote: root.pitchLo + index * 12
            x: root.pitchX(octaveNote)

            Rectangle {
                x: -width / 2; y: root.ceiling
                width: 1; height: root.room
                color: Theme.fade(Theme.ink, 0.07)
            }
            Text {
                // NAMED so a test can read what the ruler SAYS. It was
                // anonymous while the axis was fixed, which is exactly how
                // three hardcoded origins survived in here: nothing outside
                // this file could see a tick's own text.
                objectName: "octaveLabel"
                // First label grows rightward from its tick, last leftward,
                // the rest centre — the ruler convention for end labels.
                x: parent.index === 0 ? 0
                 : parent.index === root.octaves - 1 ? -width
                 : -width / 2
                y: root.floorLine + 6
                // Off the note itself through the ONE note table, not
                // arithmetic on the index. The old form was `"C" + (index +
                // 1)` with a comment explaining the off-by-one — which was
                // correct only while the axis started at C1, and is a wrong
                // answer with no warning the moment it does not.
                text: Theme.noteName(parent.octaveNote)
                color: Theme.inkFaint
                font { family: Theme.faceValue; pixelSize: Theme.sizeMicro - 1 }
            }
        }
    }

    // ── The voices ───────────────────────────────────────────────────────
    Repeater {
        // GATED ON EFFECTIVE VISIBILITY. `ArpPage` is instantiated whatever
        // page is showing, and an invisible delegate still re-evaluates on
        // `dataChanged` — so playing on the FX page would otherwise re-bind
        // bars nobody can see at up to sixty a second. With `null` there are
        // no delegates at all until the lane is actually on screen.
        model: root.visible ? Voices : null

        // `required property var model`, never the role names — a delegate
        // asking for `pressure` by name would shadow nothing here, but the
        // convention is the file-wide rule in PatchDetail.qml and one shape is
        // easier to keep right than two.
        Rectangle {
            id: bar
            objectName: "voiceBar"
            required property var model
            readonly property real stub: 6

            // THE STRIKE, when it was measured; PRESSURE when it was not.
            // `velocityKnown` false means the wire's constant 127 — a fact
            // about the port, not the hands — and a wall of full bars would
            // be drawing the flag's absence as a fortissimo.
            readonly property real level: model.velocityKnown ? model.velocity
                                                              : model.pressure

            // 4, against ~7.6px per semitone at the lane's usual width —
            // what the C1..C7 axis pays for its two extra octaves. The
            // history is spacing-driven each time: 7px at the 88-key axis's
            // ~5.5px a semitone was too wide, 5px on the keybed's ~11px was
            // comfortable, and the widened axis brings the spacing down to
            // ~7.6px, where 5px leaves 2.6px between chromatic neighbours —
            // a cluster of adjacent notes is what MPE hands actually
            // produce — and 4px leaves 3.6px, which still reads as two bars.
            width: 4
            radius: 2
            x: root.pitchX(model.pitch) - width / 2
            height: stub + level * (root.room - stub)
            y: root.floorLine - height
            // The shared rule: octave hue, warmed toward orange by pressure.
            color: Theme.voiceColour(model.octave, model.pressure)

            // ── The diffusion ────────────────────────────────────────────
            // Spreads WITH pressure: a light touch is a defined line with a
            // whisper of halo, a hard press a glow. z: -1 paints it under
            // its own bar; the gradient fades through the SAME hue, because
            // a literal "transparent" is transparent BLACK and darkens the
            // shoulders (Theme.fade's trap, one step over).
            //
            // NARROWED 2026-08-10, the owner's own ask — was 10 + pressure
            // x 46 (10..56px); a cluster of adjacent MPE notes at ~7.6px
            // apart (this bar's own `width` comment) had neighbouring
            // halos overlapping well before either bar was pressed hard.
            Rectangle {
                id: halo
                objectName: "voiceHalo"
                z: -1
                readonly property real spread: 8 + bar.model.pressure * 28
                readonly property real strength: 0.10 + bar.model.pressure * 0.25
                width: spread
                height: bar.height
                x: (bar.width - width) / 2
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    // QUALIFIED through the id, never bare: an unqualified
                    // name in a GradientStop resolves against the component
                    // ROOT (the bar), not up the visual parent chain.
                    GradientStop { position: 0.0
                                   color: Theme.fade(bar.color, 0) }
                    GradientStop { position: 0.5
                                   color: Theme.fade(bar.color, halo.strength) }
                    GradientStop { position: 1.0
                                   color: Theme.fade(bar.color, 0) }
                }
            }
        }
    }
}
