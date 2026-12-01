// ReactorSaver.qml — the loaded patch as a turning console, the notes as a
// polar piano roll radiating out of its core.
//
// Design: docs/superpowers/specs/2026-12-01-patch-savers-design.md §6.2.
//
//   * The CORE's rings are the patch: the 61 columns as radial ticks (lit in
//     their section's colour), the six front-panel macros as dotted gauges,
//     the instrument's own chains as a fast orbit. A radar arm sweeps round
//     and brightens the ticks it passes.
//   * The HEART swells with how busy the playing has been in the last two
//     seconds.
//   * The NOTES leave the heart at their key's angle (C0..C8 round 330°, the
//     gap at the bottom) and travel outward as they age — a phrase leaves
//     arcs, a chord a burst. Held notes, live only, are steady beams.
//   * The WINGS either side are the patch as telemetry: one bar per patch
//     point, kind-coloured, as long as its magnitude, scrolling up. A strike
//     lights the bars where playing ENTERS the patch (axis or formula values).
//
// Rectangles, Repeaters and transforms only (Screensaver.qml's rule). Ring
// rotations are GPU transforms on containers; per-note and per-flash work is
// one 30 Hz clock, only while active.
import QtQuick 2.15
import Osmose 1.0

Item {
    id: rx
    objectName: "saverReactor"
    anchors.fill: parent
    clip: true

    property bool active: false

    // The core DRIFTS (final review): a centred heart and rings otherwise
    // stand still for the whole dwell.
    readonly property real cx: width / 2 + Math.sin(turn * Math.PI / 90) * 50
    readonly property real cy: height / 2 + Math.cos(turn * Math.PI / 45) * 10

    // The patch, read ONCE here (final review): each is a Python getter that
    // rebuilds and converts a whole list per read.
    readonly property var pts: Matrix.points
    readonly property var ribbon: CurrentPreset.ribbon
    readonly property real rimR: 192
    readonly property real tickR: 168
    readonly property real gaugeR: 134
    readonly property real chainR: 108

    // ── Motion ───────────────────────────────────────────────────────────
    property real turn: 0           // 0..360, slow ring rotation
    property real sweep: 0          // 0..360, the radar arm
    property real scroll: 0         // 0..1, the wings' telemetry
    property real now: 0            // seconds, the notes' clock
    property real lastFlash: -1000  // when a strike last lit the wings

    NumberAnimation on turn { from: 0; to: 360; duration: 120000
                              loops: Animation.Infinite; running: rx.active }
    NumberAnimation on sweep { from: 0; to: 360; duration: 6000
                               loops: Animation.Infinite; running: rx.active }
    NumberAnimation on scroll { from: 0; to: 1; duration: 24000
                                loops: Animation.Infinite; running: rx.active }
    Timer {
        interval: 33; repeat: true; running: rx.active
        onTriggered: rx.now += interval / 1000
    }

    // ── What the patch says ──────────────────────────────────────────────
    function sectionCategory(section) {
        switch (section) {
        case "master":  return "level"
        case "effects": return "mix"
        case "filter":  return "filter"
        case "bank":    return "tone"
        case "shape":   return "time"
        }
        return ""
    }
    function kindCategory(kind) {
        switch (kind) {
        case "axis":          return "macro"
        case "formula":       return "depth"
        case "formula_prime": return "envelope"
        case "decimal":       return "level"
        case "constant":      return "tone"
        case "power":         return "time"
        }
        return "mix"
    }

    // ── The notes ────────────────────────────────────────────────────────
    readonly property real life: 6.0
    function keyAngle(key) {
        var t = (key - Voices.pitchLo) / (Voices.pitchHi - Voices.pitchLo)
        return -165 + Math.max(0, Math.min(1, t)) * 330
    }
    // Strikes in the last two seconds: what the heart swells with.
    property var recent: []
    readonly property real busy: {
        var n = 0
        for (var i = 0; i < recent.length; i++)
            if (now - recent[i] < 2.0)
                n++
        return Math.min(1, n / 8)
    }

    property int nextSlot: 0
    Connections {
        target: NoteEcho
        enabled: rx.active
        function onStruck(key, octave, energy, live) {
            var s = spikes.itemAt(rx.nextSlot)
            if (s !== null) {
                s.key = key
                s.octave = octave
                s.energy = energy
                s.born = rx.now
            }
            rx.nextSlot = (rx.nextSlot + 1) % spikes.count
            rx.lastFlash = rx.now
            rx.flashTint = Theme.voiceColour(octave, energy)
            var kept = rx.recent.filter(function (t) { return rx.now - t < 2.0 })
            kept.push(rx.now)
            rx.recent = kept
        }
    }
    property color flashTint: "#FFFFFF"
    readonly property real flashLevel: Math.max(0, 1 - (now - lastFlash) / 0.7)

    // ── Background: a deep well, lit from the core ──────────────────────
    Rectangle { anchors.fill: parent; color: "#03050D" }
    Repeater {
        model: 4
        Rectangle {
            required property int index
            readonly property real r: rx.rimR + 30 + index * 34
            x: rx.cx - r; y: rx.cy - r
            width: r * 2; height: width
            radius: r
            color: "#0F3A5C"
            opacity: 0.10 - index * 0.02 + rx.busy * 0.04
        }
    }

    // ── The core's rings ────────────────────────────────────────────────
    Item {                                       // decorative outer scale
        x: rx.cx; y: rx.cy
        rotation: -rx.turn * 0.5
        Repeater {
            model: 72
            Item {
                required property int index
                rotation: index * 5
                Rectangle {
                    x: -0.75; y: -rx.rimR - (index % 6 === 0 ? 10 : 5)
                    width: 1.5; height: index % 6 === 0 ? 8 : 3
                    color: "#5FD8FF"
                    opacity: 0.45
                }
            }
        }
    }

    Item {                                       // the 61 columns
        x: rx.cx; y: rx.cy
        rotation: rx.turn
        Repeater {
            model: 61
            Item {
                id: tickArm
                required property int index
                readonly property var stripe: index < rx.ribbon.length
                                              ? rx.ribbon[index] : null
                readonly property bool lit: stripe !== null && stripe.lit
                rotation: index * 360 / 61
                // Brightened by the radar arm as it passes (both in the
                // world frame, so the ring's own turn is added back in).
                readonly property real gap: Math.abs(((rx.sweep - rotation - rx.turn)
                                                      % 360 + 540) % 360 - 180)
                readonly property real glint: Math.max(0, 1 - (180 - gap) / 40)
                Rectangle {
                    readonly property real len: tickArm.lit
                        ? 10 + Math.min(4, tickArm.stripe.sources) * 4 : 4
                    x: -1.5; y: -rx.tickR - len
                    width: 3; height: len
                    radius: 1
                    color: tickArm.lit
                           ? Theme.categoryColour(rx.sectionCategory(tickArm.stripe.section),
                                                  true, false)
                           : "#2A4A66"
                    opacity: (tickArm.lit ? 0.75 : 0.4) + tickArm.glint * 0.5
                }
            }
        }
    }

    Item {                                       // the six macro gauges
        x: rx.cx; y: rx.cy
        rotation: -rx.turn * 1.5
        Repeater {
            model: Params.pageModel(Params.macroPage)
            Item {
                id: gauge
                required property var model
                required property int index
                readonly property real level: model.hi > model.lo
                    ? (model.value - model.lo) / (model.hi - model.lo) : 0
                readonly property int lit: Math.round(level * 12)
                rotation: index * 60
                Repeater {
                    model: 12
                    Item {
                        required property int index
                        rotation: index * 4
                        Rectangle {
                            readonly property bool head: index === gauge.lit - 1
                            x: -(head ? 3.5 : 2); y: -rx.gaugeR - (head ? 3.5 : 2)
                            width: head ? 7 : 4; height: width
                            radius: width / 2
                            color: head ? "#FFFFFF"
                                        : Theme.categoryColour("macro", true, false)
                            opacity: index < gauge.lit ? 0.95 : 0.15
                        }
                    }
                }
            }
        }
    }

    Item {                                       // the chains' orbit
        x: rx.cx; y: rx.cy
        rotation: rx.turn * 3
        Repeater {
            model: Matrix.chains
            Item {
                required property int index
                rotation: index * 360 / Math.max(1, Matrix.chains.length)
                Rectangle {
                    x: -3; y: -rx.chainR - 3
                    width: 6; height: 6; radius: 3
                    color: "#B0F7FF"
                    opacity: 0.8
                }
            }
        }
    }

    Item {                                       // the radar arm, with a trail
        x: rx.cx; y: rx.cy
        rotation: rx.sweep
        Repeater {
            model: 8
            Item {
                required property int index
                rotation: -index * 3
                Rectangle {
                    x: -1; y: -rx.rimR
                    width: 2; height: rx.rimR - 34
                    color: "#7CFFD8"
                    opacity: 0.55 * (1 - index / 8)
                }
            }
        }
    }

    // ── The heart ────────────────────────────────────────────────────────
    Repeater {
        model: 3
        Rectangle {
            required property int index
            readonly property real r: 26 + rx.busy * 18 + index * 9
                                      + Math.sin(rx.sweep * Math.PI / 30 + index) * 2
            x: rx.cx - r; y: rx.cy - r
            width: r * 2; height: width
            radius: r
            color: index === 0 ? Theme.blend("#2BD9FF", rx.flashTint, rx.flashLevel * 0.7)
                               : "transparent"
            border { width: index === 0 ? 0 : 1.5; color: "#2BD9FF" }
            opacity: index === 0 ? 0.35 + rx.busy * 0.5 : 0.5 - index * 0.12
        }
    }

    // ── The notes: spikes travelling out from the heart ─────────────────
    Repeater {
        id: spikes
        model: 48
        Item {
            id: spike
            objectName: "reactorSpike"
            required property int index
            property int key: 60
            property int octave: 4
            property real energy: 0
            property real born: -1000
            readonly property real age: rx.now - born
            readonly property real fade: Math.max(0, 1 - age / rx.life)
            readonly property real reach: 40 + (age / rx.life) * (rx.rimR + 60)
            readonly property color tint: Theme.voiceColour(octave, energy)
            visible: born > -1000 && age < rx.life
            x: rx.cx; y: rx.cy
            rotation: rx.keyAngle(key)
            Rectangle {                          // the streak
                x: -1.5; y: -spike.reach
                width: 3; height: 8 + spike.energy * 42
                radius: 1.5
                color: spike.tint
                opacity: 0.6 * spike.fade
            }
            Rectangle {                          // the head
                x: -5; y: -spike.reach - 5
                width: 10; height: 10; radius: 5
                color: Theme.blend(spike.tint, "#FFFFFF", 0.45)
                opacity: spike.fade
            }
        }
    }

    // ── Held notes, live only ───────────────────────────────────────────
    Repeater {
        model: NoteEcho.live && rx.active ? Voices : null
        Item {
            required property var model
            x: rx.cx; y: rx.cy
            rotation: rx.keyAngle(model.pitch)
            Rectangle {
                x: -width / 2; y: -rx.rimR
                width: 2 + model.pressure * 5
                height: rx.rimR - 30
                color: Theme.voiceColour(model.octave, model.pressure)
                opacity: 0.35 + model.pressure * 0.5
            }
        }
    }

    // ── The wings: the patch as scrolling telemetry ─────────────────────
    readonly property real wingW: cx - rimR - 130
    readonly property int rowsPerWing: 40
    readonly property real rowPitch: height / 32

    Repeater {
        model: rx.rowsPerWing * 2
        Rectangle {
            id: bar
            objectName: "reactorBar"
            required property int index
            readonly property var points: rx.pts
            readonly property bool onRight: index >= rx.rowsPerWing
            readonly property int slot: index % rx.rowsPerWing
            readonly property var point: points.length > 0
                ? points[(index * 7) % points.length] : null
            readonly property bool touched: point !== null && point.touched
            readonly property real flash: touched ? rx.flashLevel : 0
            visible: point !== null
            readonly property real wrapH: rx.rowsPerWing * rx.rowPitch
            readonly property real len: point === null ? 0
                                        : 8 + point.magnitude * (rx.wingW - 8)
            width: len * (0.85 + 0.15 * Math.sin(rx.scroll * 6.283 * 3 + index))
            height: Math.max(2, rx.rowPitch * 0.28)
            radius: height / 2
            x: onRight ? rx.width - 24 - width : 24
            y: ((slot * rx.rowPitch - (onRight ? -1 : 1) * rx.scroll * wrapH)
                % wrapH + wrapH) % wrapH - rx.rowPitch
            color: point === null ? "transparent"
                   : Theme.blend(Theme.categoryColour(rx.kindCategory(point.kind), true, false),
                                 rx.flashTint, flash)
            opacity: (point !== null && point.muted ? 0.15 : 0.42) + flash * 0.55
        }
    }
}
