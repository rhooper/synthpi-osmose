// ReactorSaver.qml — the loaded patch as a turning console, the notes as a
// polar piano roll radiating out of its core.
//
// Design: docs/superpowers/specs/2026-12-01-patch-savers-design.md §6.2.
//
//   * The CORE's rings are the patch: the 61 columns as radial ticks (lit in
//     their section's colour), the six front-panel macros as dotted gauges,
//     the instrument's own chains as a fast orbit. A radar arm sweeps round
//     and brightens the ticks it passes.
//   * Inside the orbit, a HEXAGON and two counter-turning TRIANGLES breathe
//     with the playing and warm to the last note's colour.
//   * It is LIT FROM ABOVE: stacked plates with a bright upper edge and a
//     shadow below, a well sunk in the middle, a shaded sphere for the heart.
//     Nothing SNAPS: what a strike changes is eased, from wherever it was.
//   * The HEART swells with how busy the playing has been in the last two
//     seconds.
//   * The NOTES leave the heart at their key's angle (C0..C8 round 330°, the
//     gap at the bottom) and travel outward as they age — a phrase leaves
//     arcs, a chord a burst. Held notes, live only, are steady beams.
//   * The WINGS either side are THE PHRASE (the owner's ask, 2026-12-03; they
//     were the patch's points): one bar a note, the newest at the bottom and
//     the rest stepping up, so a melody leaves its own outline. As LONG as the
//     key is high, as BRIGHT and thick as it was struck, in the key's own hue
//     (`Theme.keyNeon`), which its spike wears too.
//
// Rectangles, Repeaters and transforms only (Screensaver.qml's rule). Ring
// rotations are GPU transforms on containers; per-note work is one per-frame
// clock, only while active. Plate gradients are constant, because a moving
// gradient stop rebuilds a texture every frame.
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
    readonly property var ribbon: CurrentPreset.ribbon
    readonly property real rimR: 192
    readonly property real tickR: 168
    readonly property real gaugeR: 134
    readonly property real chainR: 108

    // ── Motion ───────────────────────────────────────────────────────────
    property real turn: 0           // 0..360, slow ring rotation
    property real sweep: 0          // 0..360, the radar arm
    readonly property int arm: Math.floor((sweep - turn + 360) % 360 / 2) * 2
    property real now: 0            // seconds, the notes' clock

    NumberAnimation on turn { from: 0; to: 360; duration: 120000
                              loops: Animation.Infinite; running: rx.active }
    NumberAnimation on sweep { from: 0; to: 360; duration: 6000
                               loops: Animation.Infinite; running: rx.active }
    // A day long and linear: a clock that moves every frame, not a loop.
    NumberAnimation on now { from: 0; to: 86400; duration: 86400000
                             running: rx.active }

    Timer {
        interval: 250; repeat: true; running: rx.active
        onTriggered: {
            for (var i = 0; i < spikes.count; i++) {
                var s = spikes.itemAt(i)
                if (s !== null && s.flying && rx.now - s.born >= rx.life)
                    s.flying = false
            }
        }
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
                s.energy = energy
                s.born = rx.now
                s.flying = true
            }
            rx.nextSlot = (rx.nextSlot + 1) % spikes.count
            rx.write(key, energy)
            flash.restart()
            rx.flashTint = Theme.keyNeon(key)
            var kept = rx.recent.filter(function (t) { return rx.now - t < 2.0 })
            kept.push(rx.now)
            rx.recent = kept
        }
    }
    property color flashTint: "#FFFFFF"
    Behavior on flashTint { ColorAnimation { duration: 250 } }
    // No `from`: a strike during the last one's fade rises from where it is.
    property real flashLevel: 0
    SequentialAnimation {
        id: flash
        NumberAnimation { target: rx; property: "flashLevel"; to: 1
                          duration: 160; easing.type: Easing.OutSine }
        NumberAnimation { target: rx; property: "flashLevel"; to: 0
                          duration: 1300; easing.type: Easing.InOutSine }
    }
    // What the COLOURS follow, in sixteenths: the same fade to the eye, and not
    // forty mixes a frame for as long as somebody plays.
    readonly property real warmth: Math.round(flashLevel * 16) / 16
    // `busy` moves in eighths; this is what the drawing follows.
    property real swell: busy
    Behavior on swell { NumberAnimation { duration: 900
                                          easing.type: Easing.OutSine } }

    // A regular polygon's outline, centred on its own origin, first corner up.
    // `r` is the corner radius. Round-ended bars, so the corners close.
    component Polygon: Item {
        id: poly
        property int sides: 6
        property real r: 50
        property real line: 2
        property color tint: "#FFFFFF"
        property bool lit: true     // false for a shadow: one flat colour
        Repeater {
            model: poly.sides
            Item {
                id: edge
                required property int index
                rotation: (index + 0.5) * 360 / poly.sides
                // 1 facing the light above, -1 facing away.
                readonly property real facing: poly.lit
                    ? Math.round(Math.cos((rotation + poly.rotation)
                                          * Math.PI / 180) * 24) / 24 : 0
                Rectangle {
                    width: 2 * poly.r * Math.sin(Math.PI / poly.sides) + poly.line
                    height: poly.line
                    radius: poly.line / 2
                    x: -width / 2
                    y: -poly.r * Math.cos(Math.PI / poly.sides) - poly.line / 2
                    color: edge.facing >= 0
                           ? Theme.blend(poly.tint, "#FFFFFF", edge.facing * 0.55)
                           : Theme.blend(poly.tint, "#000000", -edge.facing * 0.5)
                }
            }
        }
    }

    // A polygon held above the plate, over its own soft shadow. The shadow is
    // a sibling, not a child: it falls DOWN the panel whatever way it turns.
    component Raised: Item {
        id: raised
        property int sides: 6
        property real r: 50
        property real line: 4
        property real lift: 6
        property real spin: 0
        property color tint: "#FFFFFF"
        Repeater {
            model: 3
            Polygon {
                required property int index
                y: raised.lift
                lit: false
                sides: raised.sides; r: raised.r
                line: raised.line + 1 + index * 3
                tint: "#000000"
                opacity: 0.22
                rotation: raised.spin
            }
        }
        Polygon {
            sides: raised.sides; r: raised.r; line: raised.line
            tint: raised.tint
            rotation: raised.spin
        }
    }

    // A round plate: a shadow below it, a rim bright at the top, a face that
    // darkens downward. `sunk` turns the light over, which makes it a well.
    component Plate: Item {
        id: plate
        property real r: 100
        property bool sunk: false
        property color high: "#1B3C5C"
        property color low: "#081322"
        Repeater {
            model: plate.sunk ? 0 : 5
            Rectangle {
                required property int index
                readonly property real s: plate.r + 1 + index * 3
                x: -s; y: -s + 7
                width: s * 2; height: width; radius: s
                color: "#000000"
                opacity: 0.16
            }
        }
        Rectangle {
            x: -plate.r; y: -plate.r
            width: plate.r * 2; height: width; radius: plate.r
            gradient: Gradient {
                GradientStop { position: 0; color: plate.sunk ? "#01030A" : "#5FD0FF" }
                GradientStop { position: 1; color: plate.sunk ? "#B04DFF" : "#02050C" }
            }
        }
        Rectangle {
            readonly property real s: plate.r - 2
            x: -s; y: -s
            width: s * 2; height: width; radius: s
            gradient: Gradient {
                GradientStop { position: 0; color: plate.sunk ? plate.low : plate.high }
                GradientStop { position: 1; color: plate.sunk ? plate.high : plate.low }
            }
        }
    }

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
            color: "#3A1FA8"
            opacity: 0.10 - index * 0.02 + rx.swell * 0.04
        }
    }

    // ── The plates the rings sit on, each a step higher ─────────────────
    Plate { x: rx.cx; y: rx.cy; r: rx.rimR + 14; high: "#2A1670"; low: "#0A0524" }
    Plate { x: rx.cx; y: rx.cy; r: 152; high: "#123F9C"; low: "#060F33" }
    Plate { x: rx.cx; y: rx.cy; r: 119; high: "#0A6FB0"; low: "#071C46" }
    Plate { x: rx.cx; y: rx.cy; r: 74; sunk: true; high: "#3A1478"; low: "#05020F" }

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
                // In whole steps of 2 degrees: sixty-one of these a frame was
                // the piece's largest standing cost.
                readonly property real gap: Math.abs((rx.arm - rotation + 900)
                                                     % 360 - 180)
                readonly property real glint: Math.max(0, 1 - (180 - gap) / 40)
                Rectangle {
                    readonly property real len: tickArm.lit
                        ? 10 + Math.min(4, tickArm.stripe.sources) * 4 : 4
                    x: -1.5; y: -rx.tickR - len
                    width: 3; height: len
                    radius: 1
                    color: tickArm.lit
                           ? Theme.neon(Theme.categoryColour(
                                 rx.sectionCategory(tickArm.stripe.section), true, false))
                           : "#2A4A66"
                    opacity: (tickArm.lit ? 0.95 : 0.5) + tickArm.glint * 0.5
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
                                        : Theme.neon(Theme.categoryColour("macro", true, false))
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
                    color: "#5CFFF0"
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
                    color: "#3DFFC0"
                    opacity: 0.55 * (1 - index / 8)
                }
            }
        }
    }

    // ── The heart: a sphere, lit from above ─────────────────────────────
    Item {
        id: heart
        x: rx.cx; y: rx.cy
        // SCALED, never re-cut: a radius that moves rebuilds every circle's
        // geometry every frame, and a scale is one number.
        readonly property real r: 44
        scale: (30 + rx.swell * 14 + Math.sin(rx.sweep * Math.PI / 90) * 1.5) / r
        readonly property color tint: Theme.blend("#00E0FF", rx.flashTint,
                                                  rx.warmth * 0.7)
        Repeater {                               // its shadow in the well
            model: 4
            Rectangle {
                required property int index
                readonly property real s: heart.r + index * 3
                x: -s; y: -s + 8
                width: s * 2; height: width; radius: s
                color: "#000000"
                opacity: 0.2
            }
        }
        Repeater {                               // dark rim to bright crown
            model: 16
            Rectangle {
                required property int index
                readonly property real t: index / 15
                readonly property real s: heart.r * (1 - t * 0.86)
                x: -s; y: -s - heart.r * 0.42 * t
                width: s * 2; height: width; radius: s
                color: t < 0.6 ? Theme.blend("#052033", heart.tint, t / 0.6)
                               : Theme.blend(heart.tint, "#FFFFFF", (t - 0.6) * 1.6)
            }
        }
    }

    // ── The lattice: a hexagon holding two counter-turning triangles ────
    Raised {
        x: rx.cx; y: rx.cy
        sides: 6; line: 5; lift: 6
        r: 98
        scale: 0.98 + rx.swell * 0.04
        tint: Theme.blend("#FF1FB4", rx.flashTint, rx.warmth * 0.5)
        spin: -rx.turn * 2
    }
    Repeater {
        model: 2
        Raised {
            required property int index
            x: rx.cx; y: rx.cy
            sides: 3; line: 4; lift: 9 + index * 4
            r: 88
            scale: 0.98 + rx.swell * 0.04
            tint: Theme.blend(index === 0 ? "#FFB300" : "#7A3DFF",
                              rx.flashTint, rx.warmth * 0.5)
            spin: (index === 0 ? 1 : -1) * rx.turn * 2 + index * 60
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
            property real energy: 0
            property real born: -1000
            property bool flying: false     // a spent one stops following the clock
            readonly property real age: flying ? rx.now - born : rx.life
            readonly property real fade: Math.ceil(Math.max(0, 1 - age / rx.life) * 20) / 20
            readonly property real reach: 40 + (age / rx.life) * (rx.rimR + 60)
            readonly property color tint: Theme.keyNeon(key)
            readonly property color core: Theme.blend(tint, "#FFFFFF", 0.25)
            visible: flying && age < rx.life
            x: rx.cx; y: rx.cy
            rotation: rx.keyAngle(key)
            Item {                               // one thing moves, not two
                y: -spike.reach
                Rectangle {                      // the streak
                    x: -1.5
                    width: 3; height: 8 + spike.energy * 42
                    radius: 1.5
                    color: spike.tint
                    opacity: 0.85 * spike.fade
                }
                Rectangle {                      // the head
                    x: -5; y: -5
                    width: 10; height: 10; radius: 5
                    color: spike.core
                    opacity: spike.fade
                }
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
                color: Theme.keyNeon(model.note)
                opacity: 0.35 + model.pressure * 0.5
            }
        }
    }

    // ── The wings: the phrase, newest at the bottom ─────────────────────
    readonly property real wingW: width / 2 - 50 - rimR - 80
    readonly property int bars: 36              // more than the panel is tall
    readonly property real barPitch: 12.5
    property int written: 0                     // notes since the piece came up

    // ONE SLOT A NOTE, and the whole column steps up under it: the other bars
    // are not asked anything. A slot's place is its note's number, for ever.
    function write(key, energy) {
        var bar = phrase.itemAt(written % bars)
        if (bar === null)
            return
        bar.key = key
        bar.energy = energy
        bar.number = written
        written += 1
    }
    Component.onCompleted: {
        var heard = NoteEcho.phrase().slice(-bars)
        for (var i = 0; i < heard.length; i++)
            write(heard[i].key, heard[i].energy)
        step.enabled = true                     // what was heard is just THERE
    }

    Item {
        // Swaying, so a phrase left standing does not park on the panel.
        x: Math.sin(rx.turn * Math.PI / 60) * 10
        y: rx.height - 14 - (rx.written - 1) * rx.barPitch
        Behavior on y {
            id: step
            enabled: false
            NumberAnimation { duration: 220; easing.type: Easing.OutCubic }
        }
        Repeater {
            id: phrase
            model: rx.bars
            Item {
                id: bar
                objectName: "reactorBar"
                required property int index
                property int key: 60
                property real energy: 0
                property int number: -1
                readonly property real len: 24 + (rx.wingW - 24)
                    * Math.max(0, Math.min(1, (key - 24) / 72))
                readonly property real thick: 4 + energy * 5
                readonly property color tint: Theme.keyNeon(key)
                visible: number >= 0
                y: number * rx.barPitch
                opacity: 0.6 + energy * 0.4
                Repeater {
                    model: 2                    // the left wing and its mirror
                    Rectangle {
                        required property int index
                        x: index === 0 ? 24 : rx.width - 24 - width
                        y: -height / 2
                        width: bar.len; height: bar.thick; radius: height / 2
                        color: bar.tint
                    }
                }
            }
        }
    }
    // Older bars sink into the dark as they climb.
    Repeater {
        model: 2
        Rectangle {
            required property int index
            x: index === 0 ? 0 : rx.width - width
            width: rx.wingW + 40; height: rx.height * 0.7
            gradient: Gradient {
                GradientStop { position: 0; color: "#E603050D" }
                GradientStop { position: 1; color: "#0003050D" }
            }
        }
    }
}
