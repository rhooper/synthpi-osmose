// ConstellationSaver.qml — the loaded patch as a turning star map; the notes
// as light racing through its own wiring.
//
// Design: docs/superpowers/specs/2026-12-01-patch-savers-design.md §6.3.
//
//   * STARS: every source row the patch uses on an outer ellipse (coloured by
//     row FAMILY — rows have no section), every column it reaches on an inner
//     one turning the other way (coloured by section). A fake tilt — scale and
//     opacity by where a star is on its ellipse — gives the sky depth.
//   * LINKS: one dotted curve per patch point, source star to destination
//     star, kind-coloured, as dense as its magnitude; muted links sparse, edited
//     ones warmed toward `voiceHot`. CHAINS are faint dotted arcs from a
//     destination back to its source row — the patch's feedback.
//   * PULSES: playing enters the patch at its TOUCHED points (an axis or a
//     formula value), so a strike ignites every touched link at its midpoint
//     and a packet in the note's colour races to the destination, which
//     flares, then one dimmer hop along a chain if one leaves there. A patch
//     with nothing touched launches from every link, so playing always shows.
//   * NEBULA: soft blobs drifting behind, in the patch's two busiest sections.
//
// THE MAP IS DIM AND DUSTY, THE NOTES ARE NOT (the owner's ask, 2026-12-03: a
// quiet note was lost among the link dots). Links lean toward slate and stay
// under half strength; a packet is its key's own neon round a
// white core, never smaller than a near star, however softly it was struck.
//
// Rectangles, Repeaters and transforms only (Screensaver.qml's rule). One
// 30 Hz tick places the STARS, only while active. A link's dots follow from
// its two ends alone: the curve is bowed toward the centre, so about the
// centre a dot is `a * wa + b * wb` with weights that never change (`Curve`).
// Measured on the Pi 2026-12-03: 42 fps when each dot read a shared array.
import QtQuick 2.15
import Osmose 1.0

Item {
    id: cs
    objectName: "saverConstellation"
    anchors.fill: parent
    clip: true

    property bool active: false

    readonly property real cx: width / 2
    readonly property real cy: height / 2
    readonly property int linkPool: 64
    readonly property int dotsPerLink: 12
    readonly property int chainPool: 16
    readonly property int packetPool: 96

    property real now: 0
    property real turn: 0                        // radians, advanced per tick

    // ── Palette ──────────────────────────────────────────────────────────
    function sectionCategory(section) {
        switch (section) {
        case "master":  return "level"
        case "effects": return "mix"
        case "filter":  return "filter"
        case "bank":    return "tone"
        case "shape":   return "time"
        }
        return "routing"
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
    // Source families from the cool end of the voice arc: where sound comes
    // FROM reads cool against the warmer destinations.
    readonly property var familyHue: ({
        "oscfil": Theme.voiceHue[3], "bank": Theme.voiceHue[2],
        "audio": Theme.voiceHue[4], "sub": Theme.voiceHue[1],
        "direct": Theme.voiceHue[5], "other": Theme.voiceHue[0] })

    // ── The patch, as stars and links ────────────────────────────────────
    // The patch, read ONCE here (final review): a Python getter rebuilds and
    // converts a whole list per read.
    readonly property var pts: Matrix.points
    readonly property var sources: Matrix.sources
    readonly property var dests: {
        var seen = {}, out = [], pts = cs.pts
        for (var i = 0; i < pts.length; i++)
            if (seen[pts[i].col] === undefined) {
                seen[pts[i].col] = out.length
                out.push({ "col": pts[i].col, "section": pts[i].section })
            }
        return out
    }
    readonly property var links: {
        var pts = cs.pts, out = []
        var srcAt = {}, dstAt = {}
        for (var s = 0; s < sources.length; s++)
            srcAt[sources[s].row] = s
        for (var d = 0; d < dests.length; d++)
            dstAt[dests[d].col] = d
        for (var i = 0; i < pts.length && out.length < linkPool; i++)
            out.push({ "src": srcAt[pts[i].row], "dst": dstAt[pts[i].col],
                       "kind": pts[i].kind, "muted": pts[i].muted,
                       "edited": pts[i].edited, "touched": pts[i].touched,
                       "magnitude": pts[i].magnitude, "col": pts[i].col })
        return out
    }
    readonly property var chainLinks: {
        var out = [], srcAt = {}, dstAt = {}
        for (var s = 0; s < sources.length; s++)
            srcAt[sources[s].row] = s
        for (var d = 0; d < dests.length; d++)
            dstAt[dests[d].col] = d
        var ch = Matrix.chains
        for (var i = 0; i < ch.length && out.length < chainPool; i++)
            if (srcAt[ch[i].row] !== undefined && dstAt[ch[i].col] !== undefined)
                out.push({ "dst": dstAt[ch[i].col], "src": srcAt[ch[i].row],
                           "col": ch[i].col })
        return out
    }
    readonly property var nebulaHues: {
        var tally = {}, pts = cs.pts
        for (var i = 0; i < pts.length; i++) {
            var c = sectionCategory(pts[i].section)
            tally[c] = (tally[c] || 0) + 1
        }
        var ranked = Object.keys(tally).sort(function (a, b) { return tally[b] - tally[a] })
        var first = ranked.length > 0 ? Theme.categoryColour(ranked[0], true, false) : "#5B2C9F"
        var second = ranked.length > 1 ? Theme.categoryColour(ranked[1], true, false) : "#1F6FA8"
        return [first, second]
    }

    // ── Geometry, once per tick ─────────────────────────────────────────
    // geo.src[i] / geo.dst[i] = {x, y, depth}; depth 0 far .. 1 near.
    property var geo: ({ "src": [], "dst": [] })
    function place(n, i, rx, ry, angle) {
        var a = angle + i * 2 * Math.PI / Math.max(1, n)
        var depth = (Math.sin(a) + 1) / 2
        return { "x": cx + rx * Math.cos(a), "y": cy + ry * Math.sin(a) * 0.85,
                 "depth": depth }
    }
    function recompute() {
        var src = [], dst = []
        for (var i = 0; i < sources.length; i++)
            src.push(place(sources.length, i, width * 0.42, height * 0.40, turn))
        for (var j = 0; j < dests.length; j++)
            dst.push(place(dests.length, j, width * 0.22, height * 0.22, -turn * 1.4 + 0.7))
        geo = { "src": src, "dst": dst }
    }
    function shownDots(link) {
        return link.muted ? 3 : 6 + Math.round(link.magnitude * (dotsPerLink - 6))
    }
    // A point on a link's curve, t 0 (source) .. 1 (destination); bowed
    // toward the centre so the map reads as a web rather than a hairball.
    function curve(a, b, t) {
        if (a === undefined || b === undefined)
            return { "x": -100, "y": -100 }
        var mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2
        var qx = mx + (cx - mx) * 0.35, qy = my + (cy - my) * 0.35
        var u = 1 - t
        return { "x": u * u * a.x + 2 * u * t * qx + t * t * b.x,
                 "y": u * u * a.y + 2 * u * t * qy + t * t * b.y }
    }

    onSourcesChanged: recompute()
    onDestsChanged: recompute()
    onLinksChanged: recompute()
    onChainLinksChanged: recompute()
    Component.onCompleted: recompute()

    Timer {
        interval: 33; repeat: true; running: cs.active
        onTriggered: {
            cs.now += interval / 1000
            cs.turn += interval / 1000 * 2 * Math.PI / 110
            var held = 0
            for (var i = 0; i < heldVoices.count; i++) {
                var v = heldVoices.itemAt(i)
                if (v !== null)
                    held = Math.max(held, v.pressure)
            }
            cs.held = held
            for (var k = 0; k < packets.count; k++) {
                var p = packets.itemAt(k)
                if (p !== null && p.flying && p.t > 2)
                    p.flying = false
            }
            cs.recompute()
        }
    }
    property real held: 0

    // ── Pulses ───────────────────────────────────────────────────────────
    property int nextPacket: 0
    property var flareAt: ({})                   // dest index -> arrival time
    Connections {
        target: NoteEcho
        enabled: cs.active
        function onStruck(key, octave, energy, live) {
            var any = false
            for (var i = 0; i < cs.links.length; i++)
                if (cs.links[i].touched) { any = true; break }
            var flares = Object.assign({}, cs.flareAt)
            var tint = Theme.keyNeon(key)
            for (var j = 0; j < cs.links.length; j++) {
                var link = cs.links[j]
                if (any && !link.touched)
                    continue
                var p = packets.itemAt(cs.nextPacket)
                if (p === null)
                    break
                p.link = j
                p.start = any ? 0.5 : 0.0
                p.speed = 0.3 + energy * 0.45
                p.tint = tint
                p.energy = energy
                p.chain = cs.chainFrom(link.col)
                p.born = cs.now
                p.flying = true
                flares[link.dst] = cs.now + (1 - p.start) / p.speed
                cs.nextPacket = (cs.nextPacket + 1) % cs.packetPool
            }
            cs.flareAt = flares
        }
    }
    // Bounds-checked HERE, not by the packet's own `alive`: when a preset
    // change shrinks `links`, a packet's position can be asked for in the
    // same frame, before its `alive` has caught up.
    function packetAt(link, chain, t) {
        if (t <= 1) {
            if (link < 0 || link >= links.length)
                return null
            return curve(geo.src[links[link].src], geo.dst[links[link].dst], t)
        }
        if (chain < 0 || chain >= chainLinks.length)
            return null
        return curve(geo.dst[chainLinks[chain].dst], geo.src[chainLinks[chain].src], t - 1)
    }
    function chainFrom(col) {
        for (var i = 0; i < chainLinks.length; i++)
            if (chainLinks[i].col === col)
                return i
        return -1
    }

    // A soft round glow, centred on its own origin. NESTED BANDS, NOT STACKED
    // DISCS: each pixel is covered once, so its level is rounded once. Discs
    // faint enough not to show an edge each round to nothing in 8 bits, and
    // ones strong enough to survive draw a visible ring apiece.
    component Glow: Item {
        id: glow
        property int bands: 10
        property int band: 2        // px, whole: a border snaps to pixels
        property real peak: 0.3
        property color hue: "#FFFFFF"
        Repeater {
            model: glow.bands
            Rectangle {
                required property int index
                readonly property real t: (index + 0.5) / glow.bands
                readonly property real r: (index + 1) * glow.band
                x: -r; y: -r
                width: r * 2; height: width; radius: r
                color: "transparent"
                border.width: glow.band
                border.color: Qt.rgba(glow.hue.r, glow.hue.g, glow.hue.b,
                                      glow.peak * Math.pow(1 - t * t, 2))
            }
        }
    }

    // ── Background ──────────────────────────────────────────────────────
    Rectangle { anchors.fill: parent; color: "#04030C" }

    Repeater {                                   // the nebula
        model: 4
        Glow {
            required property int index
            hue: cs.nebulaHues[index % 2]
            band: 5
            bands: 32 + index * 8
            peak: 0.13
            x: cs.cx + Math.cos(cs.turn * 0.6 + index * 1.7) * cs.width * 0.3
            y: cs.cy + Math.sin(cs.turn * 0.45 + index * 2.3) * cs.height * 0.3
        }
    }

    Repeater {                                   // the dust, ten twinkling as one
        model: 6
        Item {
            id: dust
            required property int index
            opacity: 0.25 + 0.5 * Math.abs(Math.sin(cs.now * 0.7 + index))
            Repeater {
                model: 10
                Rectangle {
                    required property int index
                    readonly property int mote: index * 6 + dust.index
                    width: 1; height: 1
                    color: "#CFE8FF"
                    x: Math.abs((Math.sin(mote * 12.9898) * 43758.5453) % 1) * cs.width
                    y: Math.abs((Math.sin(mote * 78.233) * 12543.123) % 1) * cs.height
                }
            }
        }
    }

    // The dots of one curve, between two stars of `geo`, about the centre.
    component Curve: Item {
        id: arc
        property var from
        property var to
        property int count: 0            // dots drawn
        property int slots: 12           // places along the whole curve
        property real size: 2
        property color tint: "#FFFFFF"
        readonly property bool placed: from !== undefined && to !== undefined
        readonly property real ax: placed ? from.x - cs.cx : 0
        readonly property real ay: placed ? from.y - cs.cy : 0
        readonly property real bx: placed ? to.x - cs.cx : 0
        readonly property real by: placed ? to.y - cs.cy : 0
        x: cs.cx - size / 2
        y: cs.cy - size / 2
        visible: placed
        Repeater {
            model: arc.count
            Rectangle {
                required property int index
                readonly property real t: (index + 0.5) / arc.slots
                readonly property real bow: 0.65 * t * (1 - t)
                readonly property real wa: (1 - t) * (1 - t) + bow
                readonly property real wb: t * t + bow
                width: arc.size; height: width; radius: width / 2
                x: arc.ax * wa + arc.bx * wb
                y: arc.ay * wa + arc.by * wb
                color: arc.tint
            }
        }
    }

    // ── Chains: faint arcs, destination back to source ──────────────────
    Repeater {
        model: cs.chainLinks.length
        Curve {
            required property int index
            readonly property var chain: cs.chainLinks[index]
            from: chain === undefined ? undefined : cs.geo.dst[chain.dst]
            to: chain === undefined ? undefined : cs.geo.src[chain.src]
            count: 6; slots: 6
            tint: "#8FA9C8"
            opacity: 0.3
        }
    }

    // ── Links: dotted curves ─────────────────────────────────────────────
    Repeater {
        model: cs.links.length
        Curve {
            required property int index
            readonly property var link: cs.links[index]
            readonly property bool there: link !== undefined
            from: there ? cs.geo.src[link.src] : undefined
            to: there ? cs.geo.dst[link.dst] : undefined
            count: there ? cs.shownDots(link) : 0
            slots: cs.dotsPerLink
            readonly property real near: placed ? to.depth : 0.5
            // In quarter pixels, so a dot is re-cut rarely and not every tick.
            size: Math.round((2 + near * 1.5) * 4) / 4
            tint: there ? Theme.blend(Theme.categoryColour(cs.kindCategory(link.kind), true, false),
                                      link.edited ? "#FF8000" : "#4C5A80", 0.5)
                        : "#000000"
            opacity: there ? (link.muted ? 0.15 : 0.28 + near * 0.27)
                             + (link.touched ? cs.held * 0.4 : 0)
                           : 0
        }
    }

    // ── Stars ────────────────────────────────────────────────────────────
    Repeater {                                   // sources, outer ellipse
        model: cs.sources
        Rectangle {
            required property int index
            required property var modelData
            readonly property var at: cs.geo.src[index]
            readonly property real size: 7 + (at === undefined ? 0 : at.depth * 7)
            width: size; height: size; radius: size / 2
            x: at === undefined ? -20 : at.x - size / 2
            y: at === undefined ? -20 : at.y - size / 2
            color: cs.familyHue[modelData.family] || Theme.voiceHue[0]
            opacity: at === undefined ? 0 : 0.55 + at.depth * 0.45
            Glow {
                x: parent.width / 2; y: parent.height / 2
                scale: parent.width * 1.6 / 21
                bands: 7; band: 3
                hue: parent.color
                peak: 0.4
            }
        }
    }
    Repeater {                                   // destinations, inner ellipse
        model: cs.dests
        Rectangle {
            required property int index
            required property var modelData
            readonly property var at: cs.geo.dst[index]
            readonly property real arrival: cs.flareAt[index] !== undefined
                                            ? cs.flareAt[index] : -1000
            readonly property real flare: Math.max(0, 1 - Math.abs(cs.now - arrival) / 0.35)
            readonly property real size: 5 + (at === undefined ? 0 : at.depth * 5) + flare * 10
            width: size; height: size; radius: size / 2
            x: at === undefined ? -20 : at.x - size / 2
            y: at === undefined ? -20 : at.y - size / 2
            color: Theme.blend(Theme.categoryColour(cs.sectionCategory(modelData.section),
                                                    true, false), "#FFFFFF", flare * 0.6)
            opacity: at === undefined ? 0 : 0.5 + at.depth * 0.5
        }
    }

    // ── Packets of light ────────────────────────────────────────────────
    Repeater {
        id: packets
        model: cs.packetPool
        Rectangle {
            id: packet
            objectName: "constellationPacket"
            required property int index
            property int link: -1
            property int chain: -1
            property real start: 0.5
            property real speed: 1
            property real energy: 0
            property real born: -1000
            property color tint: "#FFFFFF"
            property bool flying: false     // a spent one stops following the clock
            readonly property real t: flying ? start + (cs.now - born) * speed : 99
            readonly property bool onChain: t > 1 && chain >= 0
                                           && chain < cs.chainLinks.length
            readonly property bool alive: flying && link >= 0
                                          && link < cs.links.length
                                          && (t <= 1 || (onChain && t <= 2))
            readonly property var at: alive ? cs.packetAt(link, chain, t) : null
            visible: alive
            readonly property real size: (9 + energy * 6) * (onChain ? 0.7 : 1)
            width: size; height: size; radius: size / 2
            x: at === null ? 0 : at.x - size / 2
            y: at === null ? 0 : at.y - size / 2
            color: Theme.blend(tint, "#FFFFFF", 0.6)
            opacity: onChain ? 0.75 : 1
            Glow {
                x: parent.width / 2; y: parent.height / 2
                scale: parent.width * 1.7 / 12
                bands: 2; band: 6       // 96 of these: the §8 budget
                hue: packet.tint
                peak: 0.95
            }
        }
    }

    // Held notes are read here, live only, for the links' glow.
    Repeater {
        id: heldVoices
        model: NoteEcho.live && cs.active ? Voices : null
        Item {
            required property var model
            readonly property real pressure: model.pressure
        }
    }
}
