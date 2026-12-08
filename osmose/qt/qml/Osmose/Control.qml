// Control.qml — the ONE contract every form on this surface answers to.
//
// `KnobDial`, `ValueWell` and `ScaleSelect` all inherit it. That is not
// tidiness: v1 declares the same fourteen properties three times, and
// `ScaleSelect` had already drifted into needing its own handling at three call
// sites in `Main.qml` — a `chosen(int)` signal where the others emit
// `moved(int)`, no `display`, no `wash`, no `unused`. So the renderer had a
// fork in it, and every new form would have added another.
//
// Inheriting means the fork is impossible rather than merely discouraged:
// `ControlSlot` sets the same properties whichever form it loads, and
// `test_controls.py` asserts the three declare nothing of their own that the
// contract has not got.
//
// THE NAMES ARE `PageModel.ROLES`. A delegate assigns `label: model.label`,
// `value: model.value` and so on straight across, so a role renamed in Python
// without being renamed here is a control that silently reads `undefined` —
// which for an `int` property is 0, a fader that sits at the bottom and looks
// like a value rather than like an error. `test_controls.py` compares the two
// lists.
//
// ─── WHAT IS DELIBERATELY NOT HERE ───────────────────────────────────────────
//
// No geometry, no colour, no `implicitWidth`. A knob is drawn as a ring and a
// well as a slot; the only thing they genuinely share is what they are TOLD.
// A base type that also laid itself out would make every form's layout a
// negotiation with its parent class.

import QtQuick

Item {
    id: root

    // ── What it is ───────────────────────────────────────────────────────
    property string label: ""
    property string category: "macro"    // what it MEANS; picks the hue
    property bool provisional: false     // tier B — unproven on hardware
    property bool unused: false          // no such dial under this algorithm
    property bool linked: false          // the one macro the slider drives

    // ── What it holds ────────────────────────────────────────────────────
    property int value: 64
    property int lo: 0
    property int hi: 127
    property bool centred: false         // bipolar: the fill grows from mid
    property var display: null           // { unit, scale, from, to, decimals }
    // 7 or 14 — the parameter's DECLARED resolution, not the resolution any
    // particular reading came back at. Only the six macros are 14, and it is
    // what selects the pull-away gain bands: a fine band on a 7-bit control
    // would be a gesture that changes nothing, which is the same mistake as a
    // dimmed unused control that still invites a finger.
    //
    // STRUCTURAL — it never changes for a parameter — so it rides in the
    // initial data rather than being derived per repaint.
    property int bits: 7
    // Where a double-tap puts the control: what it held when the loaded
    // preset LOADED (`Homes`, off the engine). -1 is "none known" — the
    // preset has not stated it yet, the parameter is instrument-wide, or the
    // form was built by hand — and a form holding it ignores the double-tap.
    property int home: -1
    property var options: []             // [{ id, label, value, tint }]

    // ── What is known about what it holds ────────────────────────────────
    // The reading does not describe what is loaded — a preset changed and the
    // device has not said what with yet. On a control, WHAT IT IS stays and
    // WHAT IT HOLDS goes, so a row of them can still be told apart.
    property bool staleValues: false
    // The label itself is not known to be current. Set in v1 and RENDERED
    // NOWHERE for its entire existence: `bridge.stale.labels` does not appear
    // in a single .qml file. A facet the surface computed, stored, notified on
    // and ignored — and nothing failed, which is exactly the problem.
    property bool staleLabel: false
    // The instrument confirmed this reading. A CLOSED ring means it said so; an
    // open one means we did, and until it echoes, the number is a belief.
    property bool answered: true

    // ── How it is painted ────────────────────────────────────────────────
    property color wash: Theme.categoryWash(category, provisional)
    property color labelTint: Theme.inkDim

    // ── What a finger did ────────────────────────────────────────────────
    // ONE signal for all three forms. `ScaleSelect` emitted `chosen(int)`,
    // which is a better word for what it does and a worse one for a contract:
    // it meant the delegate had to know which form it had loaded.
    signal moved(int value)

    // ── State every form derives the same way ────────────────────────────
    readonly property real fraction: (value - lo) / Math.max(1, hi - lo)
    // Settable as well as bound, so `render_ui.py --hold` can review the
    // touched state without synthesising a touch sequence.
    property bool held: false
    readonly property color tint: Theme.categoryColour(category, held, provisional)

    // A raw 0–127 says nothing about where an EQ crossover sits. `Theme` owns
    // the interpolation, because the patch detail renders the same values as
    // text and a copy per renderer is how the two come to disagree.
    function readout() { return Theme.readout(value, lo, hi, display) }
    function readoutUnit() { return Theme.readoutUnit(value, lo, hi, display) }
}
