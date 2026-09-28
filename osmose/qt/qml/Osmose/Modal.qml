// Modal.qml — a panel that takes the whole surface until it is dismissed.
//
// The dimming rectangle is not decoration. It carries a MouseArea covering the
// entire window whose only job is to SWALLOW input, so nothing behind the modal
// can be touched. On an instrument that matters more than on a desktop: the
// controls underneath are live, connected to a synthesizer, and a stray palm
// while reading a dialog would otherwise change the sound.
//
// It deliberately does NOT close on a tap outside. Everything this is used for
// is either in progress or a decision, and both deserve a real button.
//
// DIMMING IS NOT ENOUGH ON ITS OWN. The MouseArea below stops mouse events
// reaching items underneath, but a TapHandler on one of those items gets its
// own delivery pass and is NOT blocked by it — so the caller must also
// DISABLE whatever is behind. Main.qml gates the whole surface on `win.modal`
// for exactly this reason: the patch detail's CLOSE button lands on top of the
// PRESETS tab, and without that gate, dismissing it changed page.
//
// ONE THING ON SCREEN GATES ITSELF A DIFFERENT WAY, AND IT WILL NOT TURN UP
// IN A `ViewState.modal`/`win.modal` GREP: the screensaver's dim and full
// states. `osmose/qt/idle.py`'s `IdlePolicy` installs an application-level
// event filter that swallows an entire press-to-release gesture whenever
// `Device.idleState != AWAKE`, BEFORE Qt Quick's own hit-testing runs at
// all — a release can never land on a control that never saw the press.
// Audited alongside every `enabled: false`-based gate 2026-08-09 and found
// correct, just built on a different mechanism for a reason specific to it
// (there is no single item to disable; the whole surface is asleep).

import QtQuick
import Osmose

Item {
    id: modal
    anchors.fill: parent
    visible: opacity > 0
    opacity: shown ? 1 : 0

    property bool shown: false
    property string title: ""
    property alias content: body.data
    // Sized from its content, but never wider than the panel it sits on.
    property real panelWidth: 620
    property real panelHeight: 300

    // ── WHAT THE BODY IS INSET BY, STATED ONCE ───────────────────────────
    //
    // `matrix_view.COLUMN_HEIGHT` and `patch_points.VISIBLE_ROWS` are both
    // arithmetic that starts here, in prose, in Python that cannot see this
    // file — so the way those stay true is for the numbers to have one home
    // and for a change to them to be a change to one line. `test_design.py`
    // is what compares the two sides.
    //
    // OVERRIDABLE AS OF 2026-08-03 ("remove the extra padding on that modal"),
    // and no longer readonly for exactly that reason: the patch detail sets
    // both to 4 at its instantiation in `AppShell.qml`, because it is the only
    // modal that fills the panel and the only one budgeted to the pixel. The
    // titled modals keep these defaults — their margins are doing the work of
    // separating a heading from a body, and nobody asked about them.
    // `test_design.py` pins the defaults HERE and the override THERE.
    property int inset: 8
    property int sideInset: 12

    // ── ...AND THE CLAMP BELOW MUST BE ABLE TO HONOUR THE REQUEST ────────
    //
    // The panel is sized `min(request, window - margin)`, and the margin was
    // `Theme.gap * 4` of width and `Theme.gap * 2` of height — which quietly
    // handed 1244x382 to the one modal that asked for 1272x392. Every number
    // in the documented budget chain (392 panel → 376 content → 316 band →
    // 196 grid) was 10px short ON SCREEN while `test_design.py` proved the
    // prose against the literals: the seventh grid row — the one the
    // 2026-08-03 redesign paid for — rendered 18 of its 28px, and the press
    // sweep read the rows below the fold as inert controls. MEASURED
    // 2026-08-03, `scripts/probe_grid_geometry.py`.
    //
    // Four pixels of chassis on every side is the patch detail's own stated
    // design (`AppShell.qml`); every other modal asks for far less than the
    // window and never meets the clamp. The margin exists so a modal cannot
    // touch the window edge, and 4 is enough for that.
    readonly property int edge: 4

    Behavior on opacity { NumberAnimation { duration: Theme.easeTouch } }

    Rectangle {
        anchors.fill: parent
        color: Theme.fade(Theme.chassis, 0.86)
        MouseArea {
            objectName: "modalDim"
            anchors.fill: parent
            // Both, because a synth panel sees touch and the design tool sees
            // a mouse; either one reaching a live fader would be a real edit.
            hoverEnabled: true
            // A hover-enabled MouseArea APPLIES its cursorShape, and that
            // defaults to an arrow — so this one put a mouse pointer on the
            // panel over every open modal, overriding the blank cursor that
            // ui/cursor.py sets on the window. This is the only MouseArea in
            // the whole tree, which is why the arrow appeared on the patch
            // detail and nowhere else.
            //
            // `Ui.cursorManaged` IS `--cursor`'S NEGATION, READ HERE ON
            // PURPOSE. `CursorPolicy` — the Python object `--cursor` skips
            // building — is scoped to the WINDOW; this MouseArea sets its
            // own cursor from QML and has never gone through it, so skipping
            // CursorPolicy alone left every modal blanking the pointer
            // under `--cursor` regardless — "--cursor doesn't fix modals",
            // reported testing on the Mac with a real mouse. See
            // `Ui.cursorManaged`'s own docstring.
            cursorShape: Ui.cursorManaged ? Qt.BlankCursor : Qt.ArrowCursor
            preventStealing: true
            onWheel: (w) => w.accepted = true
        }
    }

    Rectangle {
        id: panel
        width: Math.min(modal.panelWidth, modal.width - 2 * modal.edge)
        height: Math.min(modal.panelHeight, modal.height - 2 * modal.edge)
        anchors.centerIn: parent
        radius: Theme.radius * 2
        color: Theme.well
        border { width: 1; color: Theme.wellEdge }

        // Rises slightly as it appears — enough to read as arriving rather
        // than as having always been there, and nothing more.
        transform: Translate {
            y: modal.shown ? 0 : 10
            Behavior on y { NumberAnimation { duration: Theme.easeTouch
                                              easing.type: Easing.OutCubic } }
        }

        Text {
            id: heading
            anchors { top: parent.top; left: parent.left
                      topMargin: modal.title !== "" ? 18 : 0
                      leftMargin: modal.inset }
            // A modal whose content names itself — the patch detail opens with
            // the preset's own name set large — costs nothing for a heading it
            // does not want. Left at its implicit height an empty Text still
            // takes a full line, and on a 400px panel that line is a row of
            // information.
            height: modal.title !== "" ? implicitHeight : 0
            visible: modal.title !== ""
            text: modal.title
            color: Theme.inkDim
            font { family: Theme.faceLabel; pixelSize: Theme.sizeTab
                   letterSpacing: 2.4; weight: Font.DemiBold }
        }

        Item {
            id: body
            // 8/8/12 FOR AN UNTITLED MODAL, where it was 14/18/22. Asked for
            // 2026-08-03: the patch detail is the only modal that fills the
            // panel and the only one whose content is budgeted to the pixel,
            // and 26px of vertical inset is most of a grid row it could have
            // instead. A titled modal keeps its 18/16, because there the
            // margin is doing the work of separating a heading from a body.
            //
            // TIGHTENED IN ONE PLACE AND NOT PER MODAL. `matrix_view.py` and
            // `patch_points.py` both derive their budgets from these numbers
            // in prose, and the way that stays true is for there to be one set
            // of them.
            anchors { top: heading.bottom; left: parent.left; right: parent.right
                      bottom: parent.bottom
                      topMargin: modal.title !== "" ? 16 : modal.inset
                      leftMargin: modal.sideInset; rightMargin: modal.sideInset
                      bottomMargin: modal.inset }
        }
    }
}
