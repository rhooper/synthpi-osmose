// VoiceUnderlay.qml — the live MPE voices, as light behind whatever page is up.
//
// The VOICE LANE on the arp page is the readout: an axis, labels, a legend.
// This is not a second readout — it is PRESENCE. While notes are down, each
// voice is a soft column of light under the page, and while nothing sounds the
// layer does not exist at all. The owner's words: "the MPE voices render as a
// dim layer under whatever page is up, appearing only while notes are down."
//
// ─── LEGIBILITY: ONCE STRUCTURAL, NOW A MEASURED BUDGET ─────────────────────
//
// It is the FIRST child of `AppShell`, so everything else paints over it.
// This section used to end there: every control sat on an OPAQUE well, so
// the layer could only ever show where the CHASSIS is and no number could
// be sat behind. THE OWNER SPENT THAT GUARANTEE ON 2026-08-03 — the control
// tiles are GLASS now (`Theme.glass`, alpha 0.55), so the glow shows
// through the squares around the knobs, which was the ask. What survives by
// construction, and what is measured:
//
//   * A KNOB'S READING is still safe structurally — the hub it sits in is
//     opaque `Theme.chassis`, so the brightest possible voice puts nothing
//     behind a knob's number.
//   * EVERYTHING ELSE ON A TILE pays (1 - glassAlpha) = 45% of the glow.
//     RE-MEASURED 2026-08-03 when the octave/orange colour rule replaced
//     slide-to-white — the worst case MOVED, because orange at full
//     pressure is a far lower luminance than near-white at full slide.
//     `scripts/measure_underlay_contrast.py` is the measurement,
//     with the theoretical worst case (full pressure: 0.24 alpha, the
//     rule's hottest orange) parked directly under the EQ page's first
//     caption. RE-RUN AGAIN 2026-08-10 when the spread narrowed 92 -> 60px
//     (the owner's own ask): the caption now reads 4.81:1 idle and 4.81:1
//     under the glow — UNCHANGED, because the narrower spread no longer
//     reaches this particular caption's own pixels AT ALL at its worst-
//     case placement. The PEAK lift anywhere is essentially the same as
//     before (`strength`'s own ceiling did not move) — +0.0139 on a tile
//     pixel, +0.0322 on bare chassis, both within rounding of the pre-
//     narrowing figures — the change is in HOW MUCH SCREEN reaches that
//     peak, not the peak itself. The OLD rule's ceiling was ~2:1
//     (near-white under a caption); the orange rule's own measured
//     ceiling is 4.81:1 or better everywhere probed, so both changes
//     since have only relaxed the budget, never spent it. RE-RUN
//     2026-11-30 when the spread narrowed again, 60 -> 45px: 4.81:1 idle
//     and under the glow, +0.0139 on a tile pixel — unchanged. The
//     bare-chassis figure now reads +0.3584, IDENTICAL at v3.1.3 before
//     this narrowing, so it is not the glow's width; the likeliest cause is
//     the note names (2026-09-18), which paint text into that column and
//     postdate the +0.0322 above. Not yet confirmed.
//
// So this layer's brightness (0.06..0.24 below) is now LOAD-BEARING for
// tile legibility, not merely aesthetic: raise it, or raise `glassAlpha`'s
// complement, and the caption numbers above move together. The preset
// panel's text is unchanged — full white straight on the chassis over the
// uncut glow, contrast to spare, as before.
//
// ─── THE SAME VOCABULARY AS THE LANE, DELIBERATELY ──────────────────────────
//
// AND THE STRIKE IS AN ATTACK, added 2026-08-04. Expressive E state that the
// Osmose does not use MIDI velocity internally and DERIVES the velocity it
// sends from the pressure axis's MOTION — so velocity is a RATE at onset where
// `pressure` is a LEVEL. The lane can spend a rate on bar height because a bar
// is read once; a layer of light standing at the strike would assert a minute
// later that the note is still being struck. So `model.flare` rides on top and
// decays (`Voices.FLARE_S`), capped at the SAME 0.24 the contrast proof was
// taken against — it spends headroom and never creates any, which is why no
// number in `measure_underlay_contrast.py` moved. Zero when the strike is not
// a measurement. `docs/superpowers/specs/archive/2026-08-04-underlay-strike-flare-design.md`.
//
// x is the CONTINUOUS pitch (note plus bend) on the lane's own fixed axis —
// C0..C8, the keybed plus two octaves each side, bound off `Voices` so neither
// drawing can drift from the other; intensity is pressure; the COLOUR is
// `Theme.voiceColour`, the
// octave hue warmed toward orange by pressure — the identical rule the
// lane's bars follow, kept in Theme precisely so the two cannot diverge. And
// the SPREAD of each column follows pressure too: a barely-held note is a
// tight line of light, a hard-pressed one a wide warm glow. Still not the
// page's hue, which was considered and rejected: the voices are a fact about
// the HANDS, independent of the page, and recolouring them per page would
// make the same note look like nine different things. (Slide coloured both
// drawings until the octave rule took the channel; the overturn is in the
// design doc's third addendum.)
//
// ─── ARRIVAL AND DEPARTURE ──────────────────────────────────────────────────
//
// The layer fades in over `Theme.easeExternal` (180 ms) — the surface's named
// duration for "something the instrument did", fast enough that the light is
// fully up inside a note's own attack, slow enough that the first note does
// not read as a flash on a panel that was dark a frame ago. Departure needs
// almost nothing from us, because the INSTRUMENT decays it: on an Osmose,
// pressure falls to ~0 before the note-off arrives (the committed gesture,
// tests/fixtures/gesture-key-release-haken.json, ends 18 → 0 then note_off), so each column has already dimmed to
// its floor before its row leaves the model. The same 180 ms covers the
// residual. Individual voices inside a sounding chord arrive and leave hard,
// exactly as they do on the lane — the data is the animation, and a Behavior
// per bar would fight 60 Hz data.
//
// No Timer, no free-running animation: the one Behavior's duration is
// `Theme.easeExternal`, which `freeze_animations` zeroes, so
// `test_a_frozen_surface_has_NOTHING_still_moving_in_it` stays whole.
//
// ─── WHAT IT COSTS, AND WHEN IT COSTS NOTHING ───────────────────────────────
//
// Idle is FREE: `Voices.count === 0` makes the layer invisible, the
// Repeater's model `null`, and no delegate exists — the only standing cost is
// the `count` binding, which notifies only when the number moves. While
// playing it is ≤12 Rectangles whose bindings re-evaluate on the same
// `dataChanged` the lane already takes; a Rectangle gradient is
// vertex-coloured geometry, not a texture, so a stop colour moving is a
// handful of vertices. Browsing gates it off (`!ViewState.browsing`) because
// the browser's wash is opaque over the whole panel — covered is not free,
// an obscured delegate still re-binds at up to sixty a second.

import QtQuick
import Osmose

Item {
    id: root

    // The lane's axis, from the SAME home: C0 (12) .. C8 (108), the keybed
    // plus two octaves each side, bound off `Voices` so a note glows here
    // exactly under where its bar stands there — two local copies is how
    // the two drawings would drift.
    readonly property real pitchLo: Voices.pitchLo
    readonly property real pitchHi: Voices.pitchHi

    opacity: Voices.count > 0 ? 1 : 0
    // ...and not under a SCREENSAVER, which covers the panel the same way.
    visible: opacity > 0 && !ViewState.browsing && Device.idleState !== "saver"
    Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }

    function pitchX(pitch) {
        const t = (pitch - pitchLo) / (pitchHi - pitchLo)
        return Math.max(0, Math.min(1, t)) * width
    }

    Repeater {
        // No delegates unless the layer is actually on screen — `visible`
        // reads EFFECTIVE visibility, so this also empties while browsing.
        model: root.visible ? Voices : null

        Rectangle {
            objectName: "voiceGlow"
            required property var model

            // The lane's colour rule, from the ONE home both drawings share:
            // the octave hue, warmed toward orange by pressure.
            readonly property color voiceColour:
                Theme.voiceColour(model.octave, model.pressure)

            // THE LANE'S OWN BAR-HEIGHT FEATURE, PORTED HERE 2026-08-10 —
            // the owner's own ask: "copy the bar height feature from the
            // keyboard visualizer... to the background bars." This reverses
            // `test_strength_follows_pressure`'s own prior reasoning
            // ("pressure is BRIGHTNESS here — the lane already spends
            // height on it"), a deliberate earlier choice to keep the two
            // drawings' vocabularies distinct; the owner's later, more
            // specific ask wins. `level` is `VoiceLane.qml`'s own bar
            // formula verbatim — the STRIKE where it was measured
            // (`velocityKnown`), PRESSURE where it was not, never the
            // wire's constant 127 standing in for either. `stub` is a
            // SHARE of this column's own height rather than the lane's
            // fixed 6px, since the underlay's height varies by page
            // (`AppShell.qml`'s content area) where the lane's does not.
            readonly property real level:
                model.velocityKnown ? model.velocity : model.pressure
            readonly property real stub: root.height * 0.08

            // Pressure is the Osmose's expressive dimension and here it is
            // BRIGHTNESS: 0.06 at rest so a barely-touched key is still a
            // presence, 0.24 flat out — dim enough that white text over it
            // keeps its contrast, and three stacked voices in a cluster stay
            // under half. A held property so a test can rank two voices
            // without counting pixels. LOAD-BEARING for the glass tiles —
            // re-measured 2026-08-03 with the orange rule in place, see the
            // header — so neither endpoint moves without re-taking those
            // numbers.
            //
            // AND THE STRIKE RIDES ON TOP AS AN ATTACK, capped at the SAME
            // 0.24. `model.flare` is 1.0 at the note's onset decaying to 0
            // over `Voices.FLARE_S`, and it is zero whenever the strike was
            // not a measurement — see the role's own reasoning in
            // `models/voices.py`. Velocity on this instrument is the pressure
            // axis's MOTION (docs/VENDOR_DOCUMENTATION §6.1), so it is a rate
            // at onset and belongs in a transient, never in a steady level.
            //
            // THE CAP IS WHY NO CONTRAST NUMBER MOVES. `min` holds the worst
            // case at the 0.24 that `measure_underlay_contrast.py` already
            // measured a caption against (4.76:1), so the flare spends
            // HEADROOM and never creates any: a barely-held note struck hard
            // flares the whole way, and a note already pressed flat out has
            // nothing left to give — which is honest, because it is already
            // as bright as this layer goes.
            readonly property real strength:
                Math.min(0.24, 0.06 + model.pressure * 0.18 + model.flare * 0.18)

            // THE DIFFUSION FOLLOWS PRESSURE: 15px barely held — a defined
            // line of light through a 9px seam — up to 45 flat out, wide
            // enough to read as a glow. It was a fixed 72, then 28..92,
            // then 20..60 (2026-08-10, the owner's ask, the same day as the
            // lane's own halo); NARROWED by 0.75 on 2026-11-30 with the
            // C0..C8 axis — the ratio a semitone shrank by, 17.8 to 13.3px
            // — the owner's ask again. It composes with `strength` so a
            // light touch is tight AND dim, a hard press wide AND warm. A
            // held property for the same reason `strength` is one.
            //
            // AND THE STRIKE WIDENS IT TOO, added 2026-08-04 when the owner
            // asked for the attack to read more strongly, RESCALED to the
            // narrower ceiling the same day the ceiling itself narrowed.
            // `measure_underlay_contrast.py` was RE-RUN against this new,
            // SMALLER worst case (45px; 60 before, 92 before that) — see its own comment below
            // for the result — so capping here still spends headroom and
            // never creates any: a barely-held note struck hard flares the
            // whole way, and a note already pressed flat out has nothing
            // left to give.
            readonly property real spread:
                Math.min(45, 15 + model.pressure * 30 + model.flare * 30)
            width: spread
            // THE HEIGHT FEATURE, PORTED FROM THE LANE — see `level`/`stub`
            // above. Bottom-anchored so a column RISES from the floor the
            // way a bar chart (and the lane's own bars) reads, rather than
            // growing symmetrically from the centre.
            height: stub + level * (root.height - stub)
            y: root.height - height
            x: root.pitchX(model.pitch) - width / 2

            // Transparent at the edges THROUGH THE SAME HUE — a literal
            // "transparent" is transparent BLACK, and interpolating through
            // it darkens the shoulders (`Theme.fade`'s trap, one step over).
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0
                               color: Theme.fade(voiceColour, 0) }
                GradientStop { position: 0.5
                               color: Theme.fade(voiceColour, strength) }
                GradientStop { position: 1.0
                               color: Theme.fade(voiceColour, 0) }
            }
        }
    }
}
