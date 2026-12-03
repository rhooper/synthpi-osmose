// HorizonSaver.qml — the loaded patch as a neon landscape, the notes as light.
//
// Design: docs/superpowers/specs/2026-12-01-patch-savers-design.md §6.1.
//
//   * The SUN is the patch badge: one slice per matrix column (61), cut where
//     the column is silent, coloured by its section where it is lit. It rises
//     and sets, and its slices scroll down through it.
//   * The SKYLINE is the settings: six towers, one per front-panel macro, as
//     tall as the knob is turned and lit window by window; behind them a
//     ridge of spires, one per column, as tall as the patch is busy there.
//   * The FLOOR is a perspective grid in the patch's dominant section colour.
//   * The NOTES are pillars of light on that grid, at their key, as tall as
//     they were struck, receding to the horizon as they age. Held notes
//     (live, hand-started only) are beams leaning with the bend.
//
// Built from Rectangles, Repeaters and transforms only — Screensaver.qml's
// header is the rule. Continuous motion is a handful of animated reals on
// this root; per-note work is one 30 Hz clock, and only while active.
//
// WHAT MOVES TOGETHER MOVES AS ONE ITEM (measured on the Pi 2026-12-03: 46 fps
// with the GUI thread at 95% when every star, spire and floor line solved its
// own place each frame). Star layers and the ridge are containers holding two
// copies side by side, the rays are constants under one moving origin, and a
// sun slice's COLOUR follows its whole-band row rather than the frame.
import QtQuick 2.15
import Osmose 1.0

Item {
    id: hz
    objectName: "saverHorizon"
    anchors.fill: parent
    clip: true

    property bool active: false

    readonly property real horizonY: height * 0.58
    readonly property real floorH: height - horizonY
    // The vanishing point DRIFTS (final review): the horizon's glow and the
    // grid's 25 converging lines otherwise stand still for the whole dwell.
    readonly property real vpX: width / 2 + Math.sin(drift / width * 4 * Math.PI) * 70

    // The patch, read ONCE here: each is a Python getter that rebuilds and
    // converts a whole list per read (final review).
    readonly property var pts: Matrix.points
    readonly property var ribbon: CurrentPreset.ribbon

    // ── Motion: a few animated reals everything else binds to ───────────
    property real drift: 0          // 0..width, the skyline's parallax
    property real phase: 0          // 0..1, the floor's lines coming in
    property real slide: 0          // 0..1, the sun's slices scrolling
    property real rise: 0           // 0..1..0, the sun rising and setting
    property real now: 0            // seconds, the notes' clock

    NumberAnimation on drift { from: 0; to: hz.width; duration: 140000
                               loops: Animation.Infinite; running: hz.active }
    NumberAnimation on phase { from: 0; to: 1; duration: 1400
                               loops: Animation.Infinite; running: hz.active }
    NumberAnimation on slide { from: 0; to: 1; duration: 9000
                               loops: Animation.Infinite; running: hz.active }
    SequentialAnimation on rise {
        running: hz.active; loops: Animation.Infinite
        NumberAnimation { from: 0; to: 1; duration: 30000; easing.type: Easing.InOutSine }
        NumberAnimation { from: 1; to: 0; duration: 30000; easing.type: Easing.InOutSine }
    }
    Timer {
        interval: 33; repeat: true; running: hz.active
        onTriggered: {
            hz.now += interval / 1000
            for (var i = 0; i < pillars.count; i++) {
                var p = pillars.itemAt(i)
                if (p !== null && p.flying && hz.now - p.born >= hz.life)
                    p.flying = false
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

    // How many points each column receives, and the section most of the
    // patch lands in — the ridge's heights and the floor's colour.
    readonly property var columnLoad: {
        var load = []
        for (var c = 0; c < 61; c++)
            load.push(0)
        var pts = hz.pts
        for (var i = 0; i < pts.length; i++)
            if (pts[i].col >= 0 && pts[i].col < 61)
                load[pts[i].col] += 1
        return load
    }
    readonly property color gridColour: {
        var tally = {}, best = "", most = 0
        var pts = hz.pts
        for (var i = 0; i < pts.length; i++) {
            var cat = sectionCategory(pts[i].section)
            if (cat === "")
                continue
            tally[cat] = (tally[cat] || 0) + 1
            if (tally[cat] > most) { most = tally[cat]; best = cat }
        }
        return best === "" ? "#FF2E88" : Theme.categoryColour(best, true, false)
    }

    // The sun's own colours, top to bottom: gold to magenta, mixed once.
    readonly property var sunRows: {
        var rows = []
        for (var i = 0; i < 61; i++)
            rows.push(Theme.blend("#FFD34D", "#FF2E88", i / 61))
        return rows
    }

    // ── The notes' own geometry ─────────────────────────────────────────
    readonly property real life: 10.0
    function keyX(pitch) {
        var t = (pitch - Voices.pitchLo) / (Voices.pitchHi - Voices.pitchLo)
        return 70 + Math.max(0, Math.min(1, t)) * (width - 140)
    }
    // Depth 1 is the near edge of the floor; larger is farther.
    function projectX(x, z) { return vpX + (x - vpX) / z }
    function projectY(z) { return horizonY + floorH / z }

    property int nextSlot: 0
    Connections {
        target: NoteEcho
        enabled: hz.active
        function onStruck(key, octave, energy, live) {
            var p = pillars.itemAt(hz.nextSlot)
            if (p !== null) {
                p.key = key
                p.octave = octave
                p.energy = energy
                p.born = hz.now
                p.flying = true
            }
            hz.nextSlot = (hz.nextSlot + 1) % pillars.count
        }
    }

    // ── SKY ──────────────────────────────────────────────────────────────
    Rectangle {
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: hz.horizonY
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#07021A" }
            GradientStop { position: 0.55; color: "#1E0840" }
            GradientStop { position: 1.0; color: "#5E1460" }
        }
    }

    Repeater {                                   // three layers of stars
        model: 3
        Item {
            id: sky
            objectName: "horizonStars"
            required property int index
            readonly property real depth: 0.3 + index * 0.35
            NumberAnimation on x { from: 0; to: -hz.width; running: hz.active
                                   duration: 140000 / sky.depth
                                   loops: Animation.Infinite }
            Repeater {                           // four twinkle together
                model: 4
                Item {
                    id: cluster
                    required property int index
                    opacity: 0.35 + 0.55 * Math.abs(Math.sin(
                        hz.slide * Math.PI * (1 + sky.index) + index * 0.8 + sky.index))
                    Repeater {
                        model: 12                // six stars, twice over
                        Rectangle {
                            required property int index
                            readonly property int star:
                                (index % 6) * 12 + cluster.index * 3 + sky.index
                            width: star % 5 === 0 ? 2 : 1
                            height: width
                            color: star % 7 === 0 ? "#9FE8FF" : "#FFFFFF"
                            x: (star * 0.6180339887 % 1) * hz.width
                               + (index >= 6 ? hz.width : 0)
                            // A hash, not a second golden step: x and y from
                            // the same sequence put every star on one diagonal.
                            y: Math.abs((Math.sin(star * 12.9898) * 43758.5453) % 1)
                               * (hz.horizonY - 70) + 4
                        }
                    }
                }
            }
        }
    }

    // ── SUN ──────────────────────────────────────────────────────────────
    Item {
        id: sunClip
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: hz.horizonY
        clip: true

        Item {
            id: sun
            readonly property real radius: 150
            width: radius * 2; height: radius * 2
            x: hz.vpX - radius + Math.sin(hz.drift / hz.width * 6.283) * 40
            y: hz.horizonY - radius * (0.95 + 0.55 * hz.rise)

            Repeater {
                model: 3
                Rectangle {
                    required property int index
                    readonly property real grow: 14 + index * 18
                    x: -grow; y: -grow
                    width: sun.width + grow * 2; height: width
                    radius: width / 2
                    color: "#FF3D8B"
                    opacity: 0.10 - index * 0.025
                }
            }

            Repeater {
                id: slices
                model: 61
                Rectangle {
                    required property int index
                    readonly property var stripe: index < hz.ribbon.length
                                                  ? hz.ribbon[index] : null
                    readonly property bool lit: stripe !== null && stripe.lit
                    readonly property real band: sun.height / 61
                    // Slice centre, scrolled down through the disc and wrapped.
                    readonly property real cy: ((index + hz.slide * 61) % 61) * band
                    readonly property int row: cy / band
                    readonly property real dy: cy + band / 2 - sun.radius
                    readonly property real half: Math.sqrt(Math.max(0,
                                                   sun.radius * sun.radius - dy * dy))
                    // The classic cut: unlit slices are thin, and thinner
                    // toward the bottom of the disc.
                    height: lit ? band : band * (0.55 - 0.4 * row / 61)
                    y: cy + (band - height) / 2
                    width: half * 2
                    x: sun.radius - half
                    readonly property color warm: hz.sunRows[row]
                    readonly property color section: lit
                        ? Theme.categoryColour(hz.sectionCategory(stripe.section), true, false)
                        : "#000000"
                    color: lit ? Theme.blend(warm, section, 0.45) : warm
                    opacity: stripe !== null && stripe.muted ? 0.5 : 1
                }
            }
        }
    }

    // ── SKYLINE: the column ridge, then the six macro towers ────────────
    Item {
        NumberAnimation on x { from: 0; to: -hz.width; duration: 560000
                               loops: Animation.Infinite; running: hz.active }
        Repeater {
            model: 122                           // the ridge, twice over
            Rectangle {
                required property int index
                readonly property int column: index % 61
                readonly property real pitch: hz.width / 61
                readonly property int load: hz.columnLoad[column]
                width: pitch - 2
                height: 6 + Math.min(60, load * 14) + (column * 7 % 11)
                x: index * pitch
                y: hz.horizonY - height
                color: "#1B0B36"
                Rectangle {
                    anchors { left: parent.left; right: parent.right; top: parent.top }
                    height: 1
                    color: hz.gridColour
                    opacity: 0.25 + Math.min(0.6, parent.load * 0.15)
                }
            }
        }
    }

    Repeater {
        model: Params.pageModel(Params.macroPage)
        Item {
            id: tower
            required property var model
            required property int index
            readonly property real level: model.hi > model.lo
                ? (model.value - model.lo) / (model.hi - model.lo) : 0
            readonly property real seedX: (index * 0.6180339887 % 1) * hz.width
            width: 40 + (index % 3) * 8
            height: 34 + level * 120
            x: ((seedX - hz.drift * 0.6) % (hz.width + 60) + hz.width + 60)
               % (hz.width + 60) - 60
            y: hz.horizonY - height

            Rectangle {
                anchors.fill: parent
                color: "#110521"
                border { width: 1; color: Qt.darker(hz.gridColour, 1.6) }
            }
            Repeater {
                model: 12
                Rectangle {
                    required property int index
                    width: 5; height: 4
                    x: 7 + (index % 2) * (tower.width - 19)
                    y: tower.height - 10 - Math.floor(index / 2) * 9
                    visible: y > 4
                    color: index % 3 === 0 ? "#6FF6FF" : "#FFD34D"
                    opacity: index < Math.round(tower.level * 12) ? 0.95 : 0.12
                }
            }
        }
    }

    // ── FLOOR ────────────────────────────────────────────────────────────
    Rectangle {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: hz.floorH
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#2A0A3E" }
            GradientStop { position: 1.0; color: "#06020C" }
        }
    }
    Rectangle {                                  // the horizon's own glow line
        anchors { left: parent.left; right: parent.right }
        y: hz.horizonY - 1
        height: 2
        color: hz.gridColour
        opacity: 0.55 + 0.35 * Math.abs(Math.sin(hz.slide * Math.PI))
    }
    Repeater {                                   // lines coming toward you
        model: 14
        Rectangle {
            required property int index
            readonly property real dist: 1 + (13 - index) + (1 - hz.phase)
            anchors { left: parent.left; right: parent.right }
            y: hz.projectY(dist * 0.9)
            height: dist < 2.2 ? 2 : 1
            color: hz.gridColour
            opacity: Math.min(0.8, 1.6 / dist)
        }
    }
    Item {                                       // rays from the vanishing point
        x: hz.vpX; y: hz.horizonY
        Repeater {
            model: 25
            Rectangle {
                required property int index
                readonly property real dx: (index - 12) * 150
                width: 1.5
                height: Math.sqrt(dx * dx + hz.floorH * hz.floorH)
                color: hz.gridColour
                opacity: 0.45
                transformOrigin: Item.Top
                rotation: -Math.atan2(dx, hz.floorH) * 180 / Math.PI
            }
        }
    }

    // ── NOTES: pillars on the floor, receding as they age ────────────────
    Repeater {
        id: pillars
        model: 48
        Item {
            id: pillar
            objectName: "horizonPillar"
            required property int index
            property int key: 60
            property int octave: 4
            property real energy: 0
            property real born: -1000
            property bool flying: false     // a spent one stops following the clock
            readonly property real age: flying ? hz.now - born : hz.life
            readonly property real dist: 1 + age * 0.55
            readonly property real fade: Math.max(0, 1 - age / hz.life)
            readonly property color tint: Theme.voiceColour(octave, energy)
            visible: flying && age < hz.life

            readonly property real baseY: hz.projectY(dist)
            readonly property real h: (40 + energy * 190) / dist
            width: 18 / dist + 2
            height: h
            x: hz.projectX(hz.keyX(key), dist) - width / 2
            y: baseY - h

            Rectangle {                          // the beam
                anchors.fill: parent
                radius: width / 2
                color: pillar.tint
                opacity: 0.85 * pillar.fade
            }
            Rectangle {                          // its white-hot core
                anchors { top: parent.top; bottom: parent.bottom
                          horizontalCenter: parent.horizontalCenter }
                width: Math.max(1, parent.width * 0.35)
                color: Theme.blend(pillar.tint, "#FFFFFF", 0.6)
                opacity: pillar.fade
            }
            Rectangle {                          // the reflection on the grid
                anchors { top: parent.bottom; horizontalCenter: parent.horizontalCenter }
                width: parent.width
                height: parent.height * 0.45
                color: pillar.tint
                opacity: 0.22 * pillar.fade
            }
            Rectangle {                          // the strike, ringing out
                readonly property real t: Math.min(1, pillar.age / 0.8)
                anchors { horizontalCenter: parent.horizontalCenter
                          verticalCenter: parent.bottom }
                width: (30 + t * 260) / pillar.dist
                height: width * 0.22
                radius: height / 2
                color: "transparent"
                border { width: 2; color: pillar.tint }
                opacity: (1 - t) * 0.9
                visible: t < 1
            }
        }
    }

    // ── HELD NOTES, live only: beams that lean with the bend ────────────
    Repeater {
        model: NoteEcho.live && hz.active ? Voices : null
        Rectangle {
            required property var model
            readonly property real lean: (model.pitch - model.note) * 3
            width: 4 + model.pressure * 10
            height: hz.height
            x: hz.keyX(model.pitch) - width / 2
            y: 0
            radius: width / 2
            color: Theme.voiceColour(model.octave, model.pressure)
            opacity: 0.25 + model.pressure * 0.5
            transformOrigin: Item.Bottom
            rotation: lean
        }
    }
}
