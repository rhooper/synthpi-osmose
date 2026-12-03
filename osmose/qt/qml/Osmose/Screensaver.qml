// Screensaver.qml — six pieces, one at a time, on a 1280x400 letterbox.
//
// WHY IT EXISTS AT ALL. This panel has no backlight control and no DPMS —
// `/sys/class/backlight` is empty and the X server has no DPMS extension — so
// nothing can turn it down or off. The surface is otherwise a static image
// left on for as long as the instrument is switched on, which is exactly the
// recipe for a burnt-in one. The screensaver is the only mitigation available,
// which is why every piece here KEEPS MOVING and none of them parks anything
// bright in one place.
//
// WHAT THEY ARE MADE OF, and it is a deliberate restriction: `Rectangle`,
// `Repeater`, and transforms. Nothing else.
//
//   * `Canvas` is the software rasteriser — the one thing this project has
//     banned from the start.
//   * `QtQuick.Particles` IS NOT INSTALLED ON THE PI. Checked, not assumed:
//     /usr/lib/arm-linux-gnueabihf/qt5/qml/QtQuick holds Controls.2, Layouts,
//     Shapes, Templates.2 and Window.2, and nothing else.
//   * `ShaderEffect` would be the obvious way to draw all of this, and it
//     cannot be written once for both: Qt 5 takes GLSL source inline, Qt 6
//     requires it precompiled to .qsb. It would run on the Pi and render
//     nothing on the Mac, which is where these are designed and screenshotted.
//   * `Shapes` IS available and IS used elsewhere, but every `Shape` here
//     would want `layer.enabled` for antialiasing, and that is one offscreen
//     buffer each. A field of plain Rectangles batches into a single draw.
//
// So the curves are drawn as DOTS rather than as paths. That is not a
// compromise made grudgingly — at this size a dotted curve reads better than a
// stroked one, and it costs one batched quad per dot with no API-version risk
// at all.
//
// EVERYTHING STOPS WHEN IT IS NOT SHOWING. Every Timer and every animation in
// here is gated on `root.active`, for the same reason the header's wait mark
// is: this is a 1 GB Pi 4 and an animation that runs while nobody is looking
// costs frames for as long as the instrument is on.

import QtQuick 2.15
import Osmose 1.0

Item {
    id: root

    // Nothing in here runs unless this is true. Bound by the caller to
    // whether the saver is actually on screen.
    property bool active: false

    // Seconds on each piece before moving to the next.
    //
    // 120 AS OF 2026-08-03, by request, and it was 45. What that number is NOT
    // about is burn-in: every piece here is in constant motion by construction,
    // so no arrangement of lit pixels stays put within a piece however long it
    // is up, and the dwell buys variety rather than protection. Forty-five
    // seconds was too little of it — a piece was gone before it had finished
    // arriving (the old molecule showed it most plainly: a full tumble took
    // ~55 s and the breathe ~130).
    //
    // IT MUST STAY WELL ABOVE `fadeMs` x 2, and that is a hard floor rather
    // than a preference. The Timer RESTARTS the fade rather than queueing it,
    // so a dwell shorter than one leg means the fade is restarted before it
    // ever reaches the `ScriptAction` in its middle: the index never advances,
    // the panel fades to black and STAYS there, with no warning anywhere. Seen,
    // at dwell 1 against a 1200 ms leg, while driving this from a test.
    property int dwell: 120

    // How long each half of the crossfade takes. A NAMED CONSTANT rather than
    // two literals, because the dwell's floor above is stated in terms of it
    // and a number two things depend on wants one home — `Modal.inset`'s
    // argument. It is also what lets a test drive a whole cycle in a second
    // instead of five.
    property int fadeMs: 1200

    property int index: 0
    readonly property int count: 8

    // The names are for the tests and for anyone reading a log, not for the
    // screen. Nothing here is labelled: a screensaver that captions itself is
    // a screensaver you read instead of ignore.
    readonly property var names: ["lissajous", "partials", "chladni",
                                  "aurora", "arpeggio", "horizon",
                                  "reactor", "constellation"]

    // A piece with nothing true to say yields its slot. A piece reading live
    // data can have nothing to draw, and a whole dwell of deliberate nothing
    // on a panel whose whole job is to keep pixels moving is
    // indistinguishable from a hang. Skipping is the saver's form of
    // silence — the grid has room to say WHICH nothing; this does not.
    //
    // Until 2026-09-25 the molecule and chain pieces were silent here too,
    // on an empty or unread patch (`Matrix.points`); they were removed on
    // the owner's call and are in git history. The shape survives them: a
    // piece is silenced BY NAME, on its own fact, and the pool adapts.
    //
    // NO PIECE IS SILENT since the spectrogram went (2026-12-01, replaced by
    // pieces that read the patch and the playing, which always have
    // something to draw). The function stays, so the next piece reading
    // live data has its door.
    function silent(i) {
        return false
    }

    // Which pieces to cycle, by index. EMPTY MEANS ALL OF THEM, RANDOMISED —
    // the default, and also what `--saver-order random` resolves to, so the
    // two are ONE state rather than two representations that could drift.
    // A NON-EMPTY order SUPERSEDES the randomisation and is honoured
    // literally, in sequence: the flag's help says "in this order", and a
    // flag that names an order and then shuffles it is a lie.
    // `--saver-order` fills it through `Device.saverOrder`; nothing else
    // writes it.
    //
    // Duplicates are meaningful (a piece named twice comes round twice as
    // often, and there is no other weighting) and a single entry is a
    // legitimate way to sit on one piece for ever.
    property var order: []

    readonly property var cycle: (order && order.length > 0)
                                 ? order : defaultOrder()
    readonly property bool randomised: !(order && order.length > 0)

    // The last pieces SHOWN, newest first, capped at `memory` — what the
    // random draw avoids, so nothing comes round twice close together
    // (2026-08-03, by request: "keeping track of the last 3 screensavers
    // shown"). Recorded on every index change — the one funnel every path
    // that puts a piece on screen goes through — plus the wake path's
    // drew-the-same-piece case below, which changes nothing and so fires no
    // signal. The arpeggio's trail is the same idiom one component down.
    property var history: []
    readonly property int memory: 3

    onIndexChanged: history = [index].concat(history).slice(0, memory)

    // THE DEVICE MENU'S MANUAL PICK: which piece the NEXT activation opens
    // on, CONSUMED by it. -1 — the resting state — means nobody asked and
    // the wake draws as it always has. `AppShell` stages this a moment
    // before `Device.sleepNow()` flips `active`, so the two land in one
    // call stack and there is no frame between them for a random draw to
    // paint first.
    //
    // A PICK IS A MOMENT, NOT A CONFIGURATION — it starts the cycle AT the
    // piece and pins nothing: the dwell advances past it exactly as it
    // advances past a drawn piece, `order` is untouched, and the next
    // natural idle draws randomly as before. Sitting on one piece for ever
    // is `--saver-order`'s job, a stated configuration rather than a tap.
    // The pick still enters `history` (the lines below run for it), so the
    // following draw honours it like any other showing.
    property int nextPiece: -1

    // A SCREEN THAT WAS SWIPED TO STAYS THAT SCREEN. `ViewState.visualizer`
    // names it, and while it does the piece is neither drawn at random nor
    // moved on by the dwell. READ THROUGH A FUNCTION, not a bound property:
    // the screen changing is what flips `active`, inside one call stack, and
    // a binding could still hold the old answer — the Loader would build a
    // random piece and throw it away.
    function chosen() { return names.indexOf(ViewState.visualizer) }

    // Which side the next chosen piece comes in from: +1 the right, -1 the
    // left. Staged by `AppShell` as the swipe ends, like `nextPiece`.
    property int arriving: 1

    function showChosen() {
        fade.stop()
        stage.opacity = 1
        index = chosen()
        arrive.restart()
    }

    Connections {
        target: ViewState
        function onScreenChanged() {
            if (root.active && root.chosen() >= 0)
                root.showChosen()
        }
    }

    NumberAnimation {
        id: arrive
        target: slide; property: "x"
        from: root.arriving * root.width; to: 0
        duration: Theme.easeExternal * 2; easing.type: Easing.OutCubic
    }

    // THE RANDOM SOURCE HAS A SEAM, because Math.random has already produced
    // a false pass in this file's tests once — twelve rounds of `assert
    // index != 5` passed one run in nine against a broken skip. A REAL in
    // [0, 1) rather than a substitutable function, because a Python test
    // cannot hand QML a callable; negative — the shipped state — means
    // Math.random.
    property real randomOverride: -1
    function chance() {
        return randomOverride >= 0 ? randomOverride : Math.random()
    }

    // What the next random draw may land on: the cycle's distinct members,
    // minus the silent, minus as much of the history as the pool can afford.
    // THE MEMORY ADAPTS RATHER THAN THE DRAW FAILING — avoiding
    // min(memory, pool - 1) recent pieces can exclude at most pool - 1
    // distinct values, so a non-empty pool always leaves at least one
    // candidate and the empty answer means exactly "everything is silent".
    // No piece can be silent now (the spectrogram's no-ring fact went with
    // it, 2026-12-01), so the adaptation is reachable only through an
    // explicit order, which the random draw never uses. Re-done rather than
    // trusted at every change of `silent()` (the chain, 2026-08-03;
    // spectrogram, 2026-08-09; the 3D pieces' removal, 2026-09-25; the
    // spectrogram's removal, 2026-12-01), exactly as the old sentence here
    // asked.
    function candidates() {
        var c = cycle
        var seen = ({})
        var pool = []
        for (var i = 0; i < c.length; i++) {
            var n = Number(c[i])
            if (!silent(n) && seen[n] === undefined) {
                seen[n] = true
                pool.push(n)
            }
        }
        if (pool.length === 0)
            return pool
        var recent = history.slice(0, Math.min(memory, pool.length - 1))
        var out = []
        for (i = 0; i < pool.length; i++)
            if (recent.indexOf(pool[i]) < 0)
                out.push(pool[i])
        return out
    }

    function defaultOrder() {
        var all = []
        for (var i = 0; i < count; i++)
            all.push(i)
        return all
    }

    // RANDOMISED, it is one draw from `candidates()` — bounded work, no loop
    // that could hang, and an empty pool stays where it is exactly as the
    // sequential lap does. That branch still cannot be reached from the
    // default order (a missing ring silences one piece of six) and is kept
    // for the explicit orders that can reach it.
    //
    // SEQUENTIAL, IT WALKS `cycle`, NOT THE RAW INDEX. Stepping the index by
    // one would ignore the order entirely while still looking correct for
    // the all-pieces case, which is every case anybody tests by eye.
    //
    // AND IT GIVES UP AFTER A FULL LAP. The old form skipped ONE silent piece,
    // which was sufficient while only one piece could be silent and the
    // cycle was every piece. An order of a silent piece alone (the
    // spectrogram with no ring, until 2026-12-01) is every entry silent —
    // and a loop that kept looking would hang the UI thread rather than draw
    // nothing. A full lap with no survivor means
    // there is nothing to show, so it stays where it is.
    function advance(from) {
        if (randomised) {
            var pool = candidates()
            if (pool.length === 0)
                return Number(from)
            return pool[Math.floor(chance() * pool.length) % pool.length]
        }
        var c = cycle
        var at = c.indexOf(Number(from))
        for (var step = 1; step <= c.length; step++) {
            var n = c[(at + step) % c.length]
            if (!silent(n))
                return n
        }
        return Number(from)
    }

    anchors.fill: parent
    visible: active
    clip: true

    Rectangle { anchors.fill: parent; color: Theme.chassis }

    // Cycling. One Loader with a fade rather than two cross-faded, because two
    // live pieces means two sets of timers running at once — briefly double
    // the cost, on the machine least able to afford it.
    Timer {
        interval: root.dwell * 1000
        repeat: true
        // NOT while there is only one piece to show. `advance` would return
        // the piece already up, so the fade would darken the panel to black
        // and bring the SAME drawing back every `dwell` — a visible
        // artefact that reads as a glitch rather than as a cycle. A
        // single-entry `--saver-order` is a request to sit and look at one.
        running: root.active && root.cycle.length > 1
                 && ViewState.visualizer === ""
        onTriggered: fade.restart()
    }

    // A RANDOM piece on every wake, not piece 0. The reset exists so the panel
    // does not resume mid-fade on a screen that was blank a moment ago, and a
    // random start satisfies that equally — where a fixed one meant that in
    // normal use (idle ten minutes, wake, repeat) `lissajous` was the only
    // piece most sessions ever showed, from the same starting figure each
    // time. 2026-07-31 spec §1.6.
    //
    // RANDOMISED, the wake asks `advance` — one rule for wake and dwell, so
    // the history is honoured here too and the piece the saver went dark on
    // does not greet the next wake. An EXPLICIT order keeps the plain random
    // member: its cycle is a stated sequence, the history is not consulted
    // in that mode, and duplicates in the order weight this pick on purpose.
    // The history line covers the draw that lands on the piece already held
    // — no index change, no signal, and a piece about to be SHOWN again must
    // still be the newest thing in the memory.
    onActiveChanged: if (active) {
        if (chosen() >= 0) {
            showChosen()
        } else if (nextPiece >= 0) {
            // The manual pick, first and consumed: it outranks both draws
            // for this one activation and no other. A silent pick falls
            // through `advance` rather than showing a whole dwell of
            // nothing — defensive only, since the menu disables the button
            // of a silent piece, but a guard that lives in the caller is a
            // guard the next caller has not got.
            var asked = nextPiece
            nextPiece = -1
            index = silent(asked) ? advance(asked) : asked
        } else if (randomised) {
            index = advance(index)
        } else {
            var c = cycle
            var i = c[Math.floor(chance() * c.length) % c.length]
            index = silent(i) ? advance(i) : i
        }
        if (history[0] !== index)
            history = [index].concat(history).slice(0, memory)
        stage.opacity = 1
    }

    SequentialAnimation {
        id: fade
        NumberAnimation { target: stage; property: "opacity"; to: 0
                          duration: root.fadeMs; easing.type: Easing.InOutQuad }
        ScriptAction { script: root.index = root.advance(root.index) }
        NumberAnimation { target: stage; property: "opacity"; to: 1
                          duration: root.fadeMs; easing.type: Easing.InOutQuad }
    }

    Loader {
        id: stage
        anchors.fill: parent
        transform: Translate { id: slide }
        active: root.active
        sourceComponent: root.index === 0 ? lissajous
                       : root.index === 1 ? partials
                       : root.index === 2 ? chladni
                       : root.index === 3 ? aurora
                       : root.index === 4 ? arpeggio
                       : root.index === 5 ? horizon
                       : root.index === 6 ? reactor
                       : constellation
    }

    // ── 1. LISSAJOUS ────────────────────────────────────────────────────
    // Two oscillators, one on each axis, at a ratio that is nearly but not
    // quite rational — so the figure never closes and precesses instead. That
    // is not decoration: a synthesiser's two detuned oscillators do exactly
    // this, and the beat you hear is the drift you are watching.
    //
    // The continuous motion is a GPU `rotation` on the container, which costs
    // one matrix. Only the slow phase drift touches the dots, at 20 Hz.
    Component {
        id: lissajous
        Item {
            id: lis
            anchors.fill: parent
            property real phase: 0

            // NINE LOBES, by request 2026-08-03, and the dot count moved with
            // the ratio rather than being left alone. `x` completes `ratio`
            // cycles while `y` completes one, so the figure touches each side
            // `ratio` times — the ratio IS the lobe count, and it was 1.5.
            //
            // 220 dots over nine cycles is 24 a cycle, and a sine sampled 24
            // times reads as beads rather than as a curve at this size. 396 is
            // 44 a cycle, which is what 220 gave the old figure across its
            // busiest stretch. This piece is drawn as DOTS on purpose — see
            // the file header — so dot SPACING is the legibility budget, and a
            // ratio change that left the count alone would quietly coarsen it.
            readonly property int dots: 396
            readonly property real ratio: 9.0 + 0.0015

            Timer {
                interval: 50; repeat: true; running: root.active
                onTriggered: lis.phase += 0.006
            }

            Item {
                anchors.centerIn: parent
                width: 1; height: 1
                NumberAnimation on rotation {
                    running: root.active
                    loops: Animation.Infinite
                    from: 0; to: 360; duration: 240000    // four minutes a turn
                }

                Repeater {
                    model: lis.dots
                    Rectangle {
                        required property int index
                        readonly property real t: index / lis.dots * 2 * Math.PI
                        width: 4; height: 4; radius: 2
                        // Centred on the parent's origin, hence the halves.
                        x: Math.sin(t * lis.ratio + lis.phase) * 566 - 2
                        y: Math.sin(t) * 176 - 2
                        color: Theme.paletteColour(Math.floor(index / lis.dots * 9))
                        opacity: 0.45 + 0.5 * Math.abs(Math.cos(t + lis.phase))
                    }
                }
            }
        }
    }

    // ── 2. PARTIALS ─────────────────────────────────────────────────────
    // The EaganMatrix is an ADDITIVE engine: a sound there is a stack of
    // partials with their own envelopes. This is that stack, breathing — each
    // bar on its own slow period, none of them harmonically related to the
    // next, so the field never settles into a pattern.
    Component {
        id: partials
        Item {
            id: par
            anchors.fill: parent
            property real t: 0
            readonly property int bars: 56

            Timer {
                interval: 50; repeat: true; running: root.active
                onTriggered: par.t += 0.05
            }

            Row {
                anchors.centerIn: parent
                spacing: 8
                Repeater {
                    model: par.bars
                    Rectangle {
                        required property int index
                        // Irrational-ish rates: two bars that shared a period
                        // would rise and fall together and read as a pattern.
                        readonly property real rate: 0.11 + index * 0.0137
                        // The GOLDEN ANGLE, and it is the whole difference
                        // between a spectrum and a wallpaper. At a round offset
                        // like 0.7 the phase repeats every ~9 bars and the row
                        // came out as six identical humps marching across the
                        // panel; 2.39996 is 2π/φ², which never comes back into
                        // step with itself.
                        readonly property real amp:
                            0.5 + 0.5 * Math.sin(par.t * rate + index * 2.39996)
                        // A partial's amplitude falls with its number, which is
                        // what makes a spectrum look like a spectrum rather
                        // than like a graphic equaliser.
                        readonly property real rolloff: 1.0 - index / par.bars * 0.72
                        width: 14
                        height: 8 + amp * rolloff * 300
                        radius: 6
                        anchors.verticalCenter: parent.verticalCenter
                        color: Theme.paletteColour(index % 9)
                        opacity: 0.22 + amp * 0.5
                    }
                }
            }
        }
    }

    // ── 3. CHLADNI ──────────────────────────────────────────────────────
    // Sand on a bowed plate collects where the plate is NOT moving. The nodal
    // lines are where sin(m·πx)·sin(n·πy) crosses zero, and m and n are which
    // mode the plate is in — so drifting them is walking through the modes.
    // Physical modelling is what this instrument does; this is what it looks
    // like.
    //
    // 46 x 15 rather than a fine grid: 690 dots is a field, and every one of
    // them re-evaluates on each phase step. A grid fine enough to draw crisp
    // lines would be five thousand bindings at 8 Hz on a Pi.
    //
    // A RANDOM PLATE ON EVERY SHOWING, AND A FASTER SWEEP THROUGH THE MODES —
    // 2026-08-04, by request: "make chladni change more rapidly so it's not
    // the same effective shape all the time, init it from a random setup".
    // It opened at m = 4, n = 2 EVERY time and crept at 0.029 and 0.018 modes
    // a second, so every showing began on the identical cross and the first
    // half-minute was a slow smear of that one figure.
    //
    // NEITHER HALF COSTS A FRAME, which is why it is safe to ask for. The
    // per-second work here is (dots x bindings x steps a second), and the step
    // rate is untouched at 8.3 Hz: a binding re-evaluates because `m` was
    // ASSIGNED, not because of how far it moved. Same 690 items, same 120 ms
    // interval, same `Grid` relayout — a bigger delta is free, and this is an
    // argument from construction rather than a measurement. TODO item 7 has
    // the measurement that makes the question answerable at all: the whole
    // saver budget is render mean 1.80 ms against a 16 ms vsync period, and
    // the ONE lever that ever moved the board's temperature was ITEM COUNT,
    // which nothing below changes.
    Component {
        id: chladni
        Item {
            id: chl
            anchors.fill: parent
            readonly property int cols: 46
            readonly property int rows: 15

            // THE MODES ARE BOUNDED NOW, AND THE CEILING IS THE FIFTEEN ROWS.
            // A dot field IS a sampling grid: sin(m*PI*v) read at fifteen rows
            // gives 15/m samples a half-cycle, so by m = 7.5 the vertical
            // detail is at Nyquist and the figure stops being a figure and
            // becomes aliasing. The old drift was monotonic and unbounded — m
            // climbed from 4.0 at 0.029/s with nothing to stop it, so a 120 s
            // dwell ended at exactly 7.5. 6.0 leaves 2.5 samples a half-cycle
            // at the worst case; a higher ceiling wants more ROWS, which is
            // more items, which is the one thing measured to cost heat.
            readonly property real modeLow: 2.0
            readonly property real modeHigh: 6.0
            // ...AND THE TWO MAY NEVER MEET. At m == n the superposition below
            // is identically zero, `quiet` is 1 for every dot, and all 690 go
            // to full size at full opacity — a uniformly lit lattice, which is
            // the opposite of a Chladni figure and, on a panel whose whole
            // problem is burn-in, the worst single frame available. A mode
            // apart is where the picture still reads.
            readonly property real modeGap: 1.0

            property real m: 4.0
            property real n: 2.0
            property real dm: 0.017
            property real dn: -0.011

            // Per step, signed. 0.012..0.022 at the 120 ms interval is
            // 0.10..0.18 modes a second, four to six times the old
            // 0.029/0.018 — a whole mode every six to ten seconds, which is
            // "more rapidly" without becoming a flicker: the plate still
            // reads as being swept through its modes rather than shimmering.
            function speed() {
                return (0.012 + Math.random() * 0.010)
                       * (Math.random() < 0.5 ? -1 : 1)
            }

            // THE RANDOM SETUP, ROLLED HERE BECAUSE HERE IS ONCE PER SHOWING.
            // The stage `Loader` takes `active: root.active` and switches
            // `sourceComponent` with the index, so this component is built
            // exactly when the piece goes up and destroyed when it comes down:
            // `Component.onCompleted` IS "the piece became active", once, and
            // there is no per-frame randomness anywhere.
            Component.onCompleted: {
                // Two modes at least `modeGap` apart and both in range, with
                // no rejection loop: draw the LOWER from the part of the range
                // that can still leave room above it, then the upper from what
                // is left. Which one becomes `m` does not matter — the
                // function below is antisymmetric in m and n and is then taken
                // absolute, so the swapped pair draws the identical plate.
                var lower = modeLow + Math.random() * (modeHigh - modeLow - modeGap)
                chl.m = lower
                chl.n = lower + modeGap
                          + Math.random() * (modeHigh - modeGap - lower)
                chl.dm = speed()
                chl.dn = speed()
            }

            // A BILLIARD IN ONE DIMENSION: two modes walking at constant
            // speed, reflecting off the ends of the range and off EACH OTHER.
            // The old drift was two positive constants, so the pair climbed
            // together for ever — which is the aliasing above AND half of "the
            // same effective shape all the time", because a near-constant
            // m - n is a constant character however far both have travelled.
            // Bouncing them makes the SEPARATION a moving quantity too.
            //
            // The collision SWAPS the speeds, which is what equal masses do
            // and what guarantees the pair parts again: whichever was closing
            // is now the slower of the two. Nothing here can loop or stall —
            // every branch is one arithmetic step and a mode that lands
            // outside the range is pulled back on the next tick.
            Timer {
                interval: 120; repeat: true; running: root.active
                onTriggered: {
                    var nextM = chl.m + chl.dm
                    var nextN = chl.n + chl.dn
                    if (nextM < chl.modeLow || nextM > chl.modeHigh) {
                        chl.dm = -chl.dm
                        nextM = chl.m + chl.dm
                    }
                    if (nextN < chl.modeLow || nextN > chl.modeHigh) {
                        chl.dn = -chl.dn
                        nextN = chl.n + chl.dn
                    }
                    if (Math.abs(nextM - nextN) < chl.modeGap) {
                        var closing = chl.dm
                        chl.dm = chl.dn
                        chl.dn = closing
                        nextM = chl.m + chl.dm
                        nextN = chl.n + chl.dn
                    }
                    chl.m = nextM
                    chl.n = nextN
                }
            }

            Grid {
                anchors.centerIn: parent
                columns: chl.cols
                rowSpacing: 22
                columnSpacing: 22
                Repeater {
                    model: chl.cols * chl.rows
                    Rectangle {
                        required property int index
                        readonly property real u: (index % chl.cols) / (chl.cols - 1)
                        readonly property real v: Math.floor(index / chl.cols) / (chl.rows - 1)
                        // The DIFFERENCE of the two modes, not their product.
                        // sin(mu)sin(nv) alone is separable — it is a grid of
                        // horizontal and vertical lines, which is exactly what
                        // it drew: bands across the panel and nothing else.
                        // Chladni's figures come from the plate being able to
                        // vibrate in BOTH orientations at once, so the real
                        // function is the superposition, and that is what
                        // curves.
                        readonly property real a: Math.abs(
                            Math.sin(chl.m * Math.PI * u) * Math.sin(chl.n * Math.PI * v)
                            - Math.sin(chl.n * Math.PI * u) * Math.sin(chl.m * Math.PI * v))
                        // The sand collects where the plate is STILL, so the
                        // dots are brightest at the nodes and vanish at the
                        // antinodes. Inverted on purpose: the pattern everyone
                        // recognises is the sand, not the motion under it.
                        readonly property real quiet: 1.0 - Math.min(1.0, a)
                        width: 2 + quiet * 6
                        height: width
                        radius: width / 2
                        color: Theme.paletteColour(Math.floor(u * 9))
                        opacity: 0.05 + Math.pow(quiet, 4) * 0.9
                    }
                }
            }
        }
    }

    // ── 4. AURORA ───────────────────────────────────────────────────────
    // The slow one, and the only piece here with no instrument behind it — a
    // set of five is allowed one that is simply quiet. Broad gradient fields
    // drifting through each other at different rates, over the northern sky
    // as it stands from Detroit (StarField.qml, added 2026-08-04).
    //
    // Cheap by construction: five items, five GPU transforms, no per-frame JS
    // at all. `Gradient` on a Rectangle is vertical-only in Qt 5 — the Qt 6
    // orientation property does not exist there — so the bands are turned with
    // `rotation` instead, which works on both.
    Component {
        id: aurora
        Item {
            id: auroraField
            anchors.fill: parent

            // ── THE ENERGY, ROLLED ONCE PER ACTIVATION ────────────────────
            // 2026-08-04, by request: "vary intensity each time the saver
            // starts so it's never the same. vary the angle too."
            //
            // A BINDING WITH NO REACTIVE DEPENDENCIES IS A COMPUTE-ONCE, and
            // that is the whole reason these are bindings rather than a
            // `Component.onCompleted`. The `to:` of each band's opacity
            // animation reads `hiOpacity`, and an animation reads its `to`
            // when it STARTS — which is the moment the delegate is created,
            // during the `Repeater` below. `Component.onCompleted` on this
            // item fires AFTER every delegate exists, so a roll made there
            // would be a whole 17-30 s half-cycle late and the first swing of
            // the piece would be somebody else's energy. Evaluated on first
            // read, these are in place before the first delegate asks.
            //
            // `root.chance()` rather than `Math.random()` for the same reason
            // `advance()` uses it: it is the file's one random SEAM, and a
            // Python test cannot hand QML a callable. Note that a pinned
            // `randomOverride` makes energy and tilt the SAME number, which is
            // exactly what a deterministic test wants and is why neither is
            // derived from the other.
            readonly property real energyFloor: 0.12
            readonly property real energySpan: 0.88
            property real energy: energyFloor + energySpan * root.chance()

            // ── COLOUR TRACKS ENERGY, AND IT IS REAL PHYSICS ──────────────
            // Green is atomic oxygen's 557.7 nm line at around 100 km, and it
            // is the common aurora — the one a quiet night at this latitude
            // gets. Red and pink are the 630.0 nm line from oxygen HIGHER up,
            // at 200-400 km, which needs more energetic particles to excite;
            // the magenta fringe below an active curtain is that red mixed
            // with molecular nitrogen's blue-violet. So the mapping is MORE
            // ENERGY, PINKER, and it runs in both of the senses the request
            // asked for: per activation, and live as a band flares.
            //
            // THE LIVE COUPLING IS THE POINT — "cycle between green and
            // pinks, depending on the intensity". A band's `heat` reads its
            // own animated opacity, so the curtain that is flaring right now
            // is the pink one and its neighbours at the bottom of their swing
            // stay green. Five bands on periods that do not divide each other
            // means the panel always holds some of each.
            //
            // ...BUT THE COLOUR IS QUANTISED AND THE OPACITY IS NOT.
            // Re-deriving `band` every frame would be free; rebuilding the
            // five-stop GRADIENT every frame is not — Qt keys a rectangle's
            // gradient texture on its stops, so a continuously moving colour
            // uploads five new 1-D textures per frame for a hue step of about
            // a thousandth. At 32 steps over a ~20 s half-swing that is one
            // rebuild every 0.6 s per band, and the step is invisible.
            readonly property int heatSteps: 32

            //: How hard the heat ramp is bent toward the green end. 1.0 is
            //: the straight ramp; above it, more of every night is green and
            //: the pinks belong to a crest of a strong one. A GAMMA rather
            //: than a scale so both ends stay put — see `heat`.
            readonly property real greenBias: 1.9

            //: How far past magenta the HOT end sits, as a fraction of the
            //: wheel. Added 2026-08-05 by request — and it is physically the
            //: right direction: 630 nm oxygen is what reddens an active
            //: curtain, which is the same line this file's ramp comment
            //: already names.
            //:
            //: UPWARD, so it goes magenta -> red and NEVER through orange —
            //: orange and yellow are at 30..60 degrees, which is PAST red the
            //: way this walk travels. The size is bounded by something real:
            //: band 0 already walks 202 degrees from sage to magenta, and
            //: `test_the_colour_ENDPOINTS...` refuses a walk of 215 or more as
            //: a ramp lapping the wheel. +10 leaves it at 212. More red than
            //: this needs that bound re-argued rather than merely raised.
            readonly property real redLift: 10.0 / 360.0

            // ── THE RAMP GOES ROUND THE WHEEL, NOT ACROSS THE MIDDLE ──────
            // `Theme.blend` interpolates in RGB, and a straight line in RGB
            // from a green to a pink passes through the desaturated middle:
            // the first band came out KHAKI BROWN at half heat, on a piece
            // whose previous commit exists entirely to keep the warm end of
            // the palette off this screen. Seen in the render, not reasoned
            // about.
            //
            // So the hue is interpolated and the ramp walks UPWARD round the
            // wheel — green, teal, blue, violet, pink — which is the same
            // cool half that commit chose, and which is also what the sky
            // does: the 630 nm oxygen red that makes an active curtain pink
            // arrives mixed with molecular nitrogen's blue-violet bands, so
            // the path between the two ends really is through violet and not
            // through orange. Downward would be the SHORTER way round for
            // some of these pairs, and it is the wrong one every time.
            //
            // Saturation and lightness interpolate straight, because neither
            // has a wheel to go the wrong way round.
            // The hot end, rotated `redLift` further round the wheel. A
            // FUNCTION and not an expression at the call site for `vivid`'s
            // reason: a palette entry is a STRING, and reading `.hslHue` off
            // one gives `undefined` — which `Qt.hsla` turns into transparent
            // black, and black on a near-black panel reads as subtle rather
            // than as a bug.
            function redward(c) {
                var k = Theme.asColour(c)
                return Qt.hsla((k.hslHue + redLift) % 1,
                               k.hslSaturation, k.hslLightness, 1.0)
            }

            function curtain(cool, hot, t) {
                var a = Theme.asColour(cool), b = Theme.asColour(hot)
                var d = (b.hslHue - a.hslHue + 1) % 1
                return Qt.hsla((a.hslHue + d * t) % 1,
                               a.hslSaturation
                                   + (b.hslSaturation - a.hslSaturation) * t,
                               a.hslLightness
                                   + (b.hslLightness - a.hslLightness) * t,
                               1.0)
            }

            // The opacity swing, also energy's: a weak aurora is a faint even
            // glow and a strong one has curtains that come and go. Both ends
            // move, so a low-energy night never reaches a high-energy night's
            // floor and the two do not merely differ in contrast.
            readonly property real loOpacity: 0.10 + 0.08 * energy
            readonly property real hiOpacity: 0.38 + 0.42 * energy

            // ── THE ANGLE, AND THE WIDTH THAT MUST FOLLOW IT ──────────────
            // The tilt of the whole curtain, rolled per activation like the
            // energy. Bounded BELOW because the width below is 2 * (200 + 132
            // cos t) / sin t and that runs away as the angle goes to zero: it
            // is 2372 px at 16 degrees and already 2712 at 14, for a rectangle
            // 264 px tall on a 400 px panel. Sixteen is where the geometry
            // stops being worth the picture.
            readonly property real tiltFloor: 16
            readonly property real tiltSpan: 16
            property real tilt: tiltFloor + tiltSpan * root.chance()
            // The fan between the five bands, unchanged: the shallowest band
            // is `tilt` and the steepest `tilt + 4 * spread`.
            readonly property real spread: 9

            function angleAt(i) { return tilt + i * spread }

            // EACH RECT IS EXACTLY ITS BAND NOW, not a 2200x2200 square. The
            // squares were 24.2 megapixels of geometry a frame, 88% of it
            // fully transparent pixels (stops 0.44/0.56 light 12% of the
            // height), on a 0.51-megapixel panel. The V3D clips to the
            // viewport, so what the GPU actually shaded was five full-panel
            // alpha-blended layers — most of them blending alpha-0 fragments
            // for nothing. Shrinking each rect to the band alone cuts the
            // geometry ~14x and roughly halves the on-panel blended fill;
            // the pixels that remain are the ones carrying the picture.
            //
            // THE GEOMETRY IS DERIVED, NOT GUESSED. The band's centre is
            // pinned at (400 + 300*index, 200), rotation about the centre.
            // Top and bottom edges sit at exactly alpha 0, so they may cross
            // the frame invisibly; the only edges that can EVER show are the
            // two SIDE edges — the stripe's end caps, which is what came
            // into frame at 900x900 and read as five overlapping BLOCKS with
            // hard diagonal seams, the one thing an aurora must not have.
            // A cap sits off-panel (above or below — centre y is fixed, so
            // this is drift-independent) iff
            //     (W/2)*sin(theta) - halfBand*cos(theta) > halfPanel
            // so W_min = 2*(halfPanel + halfBand*cos(theta))/sin(theta).
            //
            // THE WIDTHS USED TO BE A TABLE, AND A VARIED ANGLE IS EXACTLY
            // WHAT A TABLE CANNOT SURVIVE. `[2280, 1480, 1120, 900, 760]`
            // was hand-computed to clear that bound at 18/27/36/45/54
            // degrees and at nothing else — so rolling the tilt without
            // rolling the widths with it walks the end caps straight back
            // into frame, which is the recorded failure this note exists
            // about. The bound is the declaration now: `widthAt` IS the
            // formula, with the same 8% + 40 px of slack the old table
            // carried (it cleared its own bounds by 70-170 px), and the
            // panel and the band height are read rather than typed so
            // touching either moves every width with it.
            readonly property real halfPanel: height / 2
            readonly property real halfBand: bandHeight / 2
            readonly property real bandHeight: 264
            readonly property real capSlack: 1.08
            readonly property real capPad: 40

            function minWidthAt(i) {
                var t = angleAt(i) * Math.PI / 180
                return 2 * (halfPanel + halfBand * Math.cos(t)) / Math.sin(t)
            }
            function widthAt(i) {
                return Math.ceil(minWidthAt(i) * capSlack + capPad)
            }

            // The sky goes UNDER the bands: declared first, so it is first in
            // the child order and lowest in the stack. It is the only static
            // thing in the piece, which is why it has a drift of its own —
            // see StarField.qml.
            StarField { active: root.active; dwell: root.dwell }

            Repeater {
                model: 5
                Rectangle {
                    required property int index
                    readonly property real baseX:
                        400 + index * 300 - width / 2
                    width: auroraField.widthAt(index)
                    // The whole visible profile: a 132px linear ramp up and
                    // 132 down. Stops 0/0.5/1 on 264 are the SAME PIXELS the
                    // old 0.44/0.50/0.56 on 2200 drew — both ramp over
                    // 0.06 * 2200 = 132 — so the look is unchanged by
                    // construction, not by eye alone.
                    height: auroraField.bandHeight
                    x: baseX
                    y: auroraField.halfPanel - height / 2
                    rotation: auroraField.angleAt(index)
                    // VIBRANT, 2026-08-04. This drew `paletteColour` raw, and
                    // that palette is deliberately MUTED because its other
                    // consumer is the matrix view's block packer, where a
                    // block sits behind text. Nothing is read over an aurora,
                    // so the hues are spent at full strength here — see
                    // `Theme.vivid`, which does the `asColour` the string
                    // palette requires before it can read a channel.
                    //
                    // FIVE STOPS, NOT THREE. The extra pair at 0.34/0.66 hold
                    // the band near full colour across its middle third and
                    // put the whole falloff in the outer thirds, so the band
                    // reads as a lit curtain rather than a soft smear. The
                    // 132px ramp the geometry note derives is unchanged in
                    // EXTENT — the profile inside it is what moved.
                    // ...AND THE COOL HALF OF THE PALETTE, NOT EVERY OTHER
                    // ENTRY. `index * 2` picked 0,2,4,6,8 — which starts at the
                    // WARM end (rust, olive) and reads as autumn however hard
                    // it is saturated. 3..7 is sage, teal, steel, periwinkle,
                    // mauve: green through violet, which is the ramp an actual
                    // aurora runs and the reason the piece is called one.
                    //
                    // THE TWO ENDS OF THE HEAT RAMP, 2026-08-04. The COOL end
                    // is what the piece drew before and each band keeps its
                    // own; the HOT end is the palette's magenta corner, and
                    // the bands alternate between its two entries so a whole
                    // panel at full energy is a range of pinks rather than
                    // one. They CONVERGE as the energy rises, and that is the
                    // physics rather than a compromise: an active curtain is
                    // red-pink throughout, and the bands are still told apart
                    // by being at different points of their own swings.
                    readonly property color coolEnd:
                        Theme.vivid(Theme.paletteColour(index + 3), 2.2)
                    readonly property color hotEnd:
                        auroraField.redward(
                            Theme.vivid(Theme.paletteColour(8 - (index % 2)),
                                        2.4))

                    // Where this band sits in its own swing, 0 at the trough
                    // and 1 at the crest. Read off the LIVE animated opacity,
                    // which is what makes the hue follow the flare.
                    readonly property real flare:
                        auroraField.hiOpacity > auroraField.loOpacity
                        ? Math.max(0, Math.min(1,
                            (opacity - auroraField.loOpacity)
                            / (auroraField.hiOpacity - auroraField.loOpacity)))
                        : 0
                    // ENERGY MULTIPLIES THE FLARE, it does not add to it — so
                    // a low-energy night stays green even at the top of a
                    // swing, which is what a low-energy night looks like. The
                    // 0.35 floor inside is what keeps a HIGH-energy night from
                    // going fully green at the bottom of one. Quantised: see
                    // `heatSteps`.
                    //
                    // ...AND THEN BENT TOWARD GREEN, 2026-08-05, by request.
                    // `greenBias` is a gamma and not a scale, which is the
                    // point: it FIXES BOTH ENDS — 0 stays the band's own cool
                    // colour and 1 still reaches the magenta corner — and
                    // pulls everything between them down the ramp. A scale
                    // would have taken the pink away entirely, and a strong
                    // night is supposed to be pink.
                    //
                    // At 1.9 a half-heat band sits at 0.27 of the way round
                    // rather than 0.5 — green-teal where it used to be blue —
                    // so most of a night reads green and the pinks are what a
                    // crest of a strong one does.
                    readonly property real heat:
                        Math.round(Math.pow(Math.max(0, Math.min(1,
                            auroraField.energy * (0.35 + 0.65 * flare))),
                            auroraField.greenBias)
                            * auroraField.heatSteps) / auroraField.heatSteps
                    readonly property color band:
                        auroraField.curtain(coolEnd, hotEnd, heat)
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: "transparent" }
                        GradientStop { position: 0.34
                                       color: Theme.fade(band, 0.85) }
                        GradientStop { position: 0.5; color: band }
                        GradientStop { position: 0.66
                                       color: Theme.fade(band, 0.85) }
                        GradientStop { position: 1.0; color: "transparent" }
                    }
                    // A LITERAL, NOT A BINDING, and it has to be: the
                    // `SequentialAnimation on opacity` below is a property
                    // VALUE SOURCE and takes the property over, so a binding
                    // here would be discarded rather than honoured. 0.36 is
                    // inside [loOpacity, hiOpacity] for EVERY energy the roll
                    // can produce — the ranges all contain [0.18, 0.43] — so
                    // the first frame is never outside its own swing however
                    // the night came out.
                    opacity: 0.36
                    // Each band drifts at its own rate and none of the periods
                    // divide into another, so the field never repeats.
                    SequentialAnimation on x {
                        running: root.active
                        loops: Animation.Infinite
                        NumberAnimation { to: baseX + 260
                                          duration: 26000 + index * 5100
                                          easing.type: Easing.InOutSine }
                        NumberAnimation { to: baseX - 260
                                          duration: 26000 + index * 5100
                                          easing.type: Easing.InOutSine }
                    }
                    SequentialAnimation on opacity {
                        running: root.active
                        loops: Animation.Infinite
                        // A WIDER SWING AS WELL AS A HIGHER FLOOR. 0.10..0.40
                        // kept every band permanently half-present; 0.16..0.72
                        // lets one flare while its neighbours recede, which is
                        // what an aurora does and what the old range flattened.
                        // BOTH ENDS ARE THE ENERGY'S now — 0.10..0.38 at the
                        // quietest, 0.18..0.80 at the strongest, with the old
                        // fixed pair sitting inside that at about 0.75.
                        NumberAnimation { to: auroraField.hiOpacity
                                          duration: 17000 + index * 3300
                                          easing.type: Easing.InOutSine }
                        NumberAnimation { to: auroraField.loOpacity
                                          duration: 17000 + index * 3300
                                          easing.type: Easing.InOutSine }
                    }
                }
            }
        }
    }

    // ── 5. ARPEGGIO ─────────────────────────────────────────────────────
    // The instrument itself, playing nobody. Forty-nine keys — the Osmose's
    // own count — with notes moving through them in a pattern that turns over
    // slowly. The Arp tab next door is a clock master with no arpeggiator to
    // show; this is what it would look like if there were one.
    //
    // Lit keys are held in a JS array and only the ones that CHANGE are
    // touched, so a step costs a handful of property writes rather than 49
    // binding re-evaluations.
    Component {
        id: arpeggio
        Item {
            id: arp
            anchors.fill: parent
            readonly property int keys: 49
            property int step: 0
            // ONE note at a time, not a chord. Lighting the whole figure at
            // once put five unrelated keys on at unrelated places and read as a
            // scatter; an arpeggio is a chord played ONE NOTE AT A TIME, and
            // the 900ms decay below is what leaves the rest of the figure
            // glowing behind the note that is sounding. That trail is the
            // picture — three or four keys lit in a gradient, moving.
            property int note: -1
            // The last few notes, newest FIRST. The trail is held explicitly
            // rather than left to a Behavior's decay: a Behavior animates a
            // key back toward its unlit colour, which works, but what is on
            // screen then depends on exactly when the frame was drawn — and a
            // still of it showed a single lit key with no trail at all. An
            // array says what the picture is, and a test can read it.
            property var trail: []
            readonly property int trailLength: 6
            property int span: 5
            property int stride: 4
            property int rootKey: 16

            Timer {
                interval: 220; repeat: true; running: root.active
                onTriggered: {
                    var k = arp.step % arp.span
                    arp.note = (arp.rootKey + k * arp.stride) % arp.keys
                    var next = [arp.note].concat(arp.trail)
                    arp.trail = next.slice(0, arp.trailLength)
                    arp.step += 1
                    // At the top of each figure, move it. Both the root and the
                    // shape drift, and neither cycle divides the other, so the
                    // pattern does not come round again on any useful timescale.
                    if (k === arp.span - 1) {
                        arp.rootKey = (arp.rootKey + 5) % (arp.keys - 20)
                        arp.stride = 3 + (arp.step / 7) % 4
                        arp.span = 4 + (arp.step / 11) % 3
                    }
                }
            }

            Row {
                anchors.centerIn: parent
                spacing: 3
                Repeater {
                    model: arp.keys
                    Rectangle {
                        required property int index
                        // Where this key sits in the trail: 0 is sounding now,
                        // -1 is not in it at all.
                        readonly property int age: arp.trail.indexOf(index)
                        readonly property bool on: age >= 0
                        // 1.0 for the note being struck, falling away behind it.
                        readonly property real heat:
                            age < 0 ? 0 : 1.0 - age / arp.trailLength
                        // The black keys of a real octave, so the bed reads as
                        // a keyboard rather than as a row of bars.
                        readonly property bool sharp:
                            [1, 3, 6, 8, 10].indexOf(index % 12) >= 0
                        width: 22
                        height: sharp ? 150 : 240
                        radius: 3
                        anchors.verticalCenter: parent.verticalCenter
                        // The unlit keys were `Theme.well` at half opacity on a
                        // chassis background, which is very nearly the same
                        // colour — so there was no keyboard on screen at all,
                        // only whichever note happened to be sounding. The bed
                        // has to be visible for the notes to be ON something.
                        readonly property color bed: sharp ? Theme.chassis : Theme.well
                        color: on ? Theme.blend(bed, Theme.paletteColour(index % 9), heat)
                                  : bed
                        border { width: 1
                                 color: on ? Theme.fade(Theme.paletteColour(index % 9),
                                                        0.35 + heat * 0.65)
                                           : Theme.fade(Theme.ink, sharp ? 0.10 : 0.20) }
                        opacity: sharp && !on ? 0.7 : 0.95
                        // Softens the step between trail positions so a note
                        // fades rather than dropping a rung.
                        Behavior on color { ColorAnimation { duration: 180 } }
                    }
                }
            }
        }
    }

    // ── 6. HORIZON ──────────────────────────────────────────────────────
    // The loaded patch as a neon landscape and the notes as light — the
    // first of three pieces drawn from the patch and the playing.
    // Design: docs/superpowers/specs/2026-12-01-patch-savers-design.md §6.1.
    Component {
        id: horizon
        HorizonSaver { active: root.active }
    }

    // ── 7. REACTOR ──────────────────────────────────────────────────────
    // The patch as a turning console, the notes as a polar piano roll.
    // Design: docs/superpowers/specs/2026-12-01-patch-savers-design.md §6.2.
    Component {
        id: reactor
        ReactorSaver { active: root.active }
    }

    // ── 8. CONSTELLATION ────────────────────────────────────────────────
    // The patch as a turning star map, the notes as light racing through
    // its own wiring.
    // Design: docs/superpowers/specs/2026-12-01-patch-savers-design.md §6.3.
    Component {
        id: constellation
        ConstellationSaver { active: root.active }
    }
}
