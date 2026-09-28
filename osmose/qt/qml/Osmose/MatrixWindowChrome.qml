// MatrixWindowChrome.qml — the ONLY persistent chrome inside the matrix
// editor's own window: a universal close, and the header's own priority
// badge, given a second home.
//
// FLOATS, DELIBERATELY, RATHER THAN LIVING INSIDE `MatrixPage`/
// `MatrixEditor`'s OWN LAYOUT. "Always closeable via X from any subview of
// the matrix editor/viewer" (the owner's own words, 2026-08-07) means the
// grid, CONFIG, FORMULAS, MODULES, the value picker, HELP, ADD SOURCE,
// STASH and a formula's own detail ALL have to answer it — and those are
// nine different states of `MatrixEditor`'s one rectangle, several of which
// (the picker above all) deliberately give up EVERY pixel of chrome they
// can to maximise their own room (see `MatrixEditor.qml`'s own header on
// the picker's swatch budget). Reaching into each of those states to add a
// close control would mean nine places that must agree, and the picker
// would need the ONE thing its whole redesign removed the room for. A
// SIBLING drawn AFTER `MatrixPage` in `MatrixWindow.qml`, at `z` above
// everything, sidesteps all of it: this file knows nothing about which
// state the grid is in and never has to.
//
// THE ONE PLACE THIS COSTS SOMETHING: the value picker's own top band is
// genuinely empty real estate (`MatrixEditor.qml`'s "SET TO" caption, 20px
// tall, left-aligned) with no reserved corner the way GRID/CONFIG/FORMULAS/
// MODULES already keep clear for `matrixModeToggle`. The close button here
// (36x36, a few px of margin) oversails that band by a handful of pixels
// into the picker's own top-right swatch — accepted rather than reworking
// the picker's own tested pixel budget for a corner it was never asked to
// give up. `matrixModeToggle`'s OWN `rightMargin` was widened (see
// `MatrixEditor.qml`) to leave this button room in every OTHER state, so
// the picker is the only overlap that exists at all.
//
// THE PRIORITY BADGE IS THE IDENTICAL STATE `Header.qml` READS, NEVER A
// SECOND NOTION OF "IS THERE A FAULT." Same four singletons
// (`Log.flashText`, `Device.scanRunning`/`syncing`, `Remote.badge`), same
// FAULT > SCAN > REMOTE > READING order CLAUDE.md already states — this is
// a second QML VIEW of that one Python truth, not a duplicate of the truth
// itself. It floats to the LEFT of the close button rather than reserving
// its own permanent margin in `MatrixEditor`'s layout: a badge is up for
// seconds (READING), minutes (SCAN) or indefinitely-but-rarely (REMOTE,
// FAULT) — reserving a lane for it every single frame the matrix editor is
// open would cost width the ordinary, badge-free case never needs.
//
// THE CLOSE IS CONTEXT-SENSITIVE AS OF 2026-08-09 — the owner's own words:
// "the X closes out the matrix, but when we reopen the matrix, it will
// resume on that picker... remove cancel and make the X return to the
// matrix." The picker's own CANCEL button (`MatrixPointBand.qml`) is gone;
// × is now the ONE way out of every overlay, and it steps back ONE LEVEL
// rather than always leaving outright: with the picker (or HELP, ADD
// SOURCE, STASH, a formula's own detail) up, × cancels THAT and lands back
// on GRID, still inside the window; only from plain GRID does × close the
// window. This is a genuine change to this file's own earlier claim
// ("this file knows nothing about which state the grid is in and never has
// to") — it now has to, for exactly the five overlay states, so that
// reopening the window can never resume on a stale one. `chrome.
// leaveOverlays()` is the OTHER shape, used by the badge tap below: that
// tap is always LEAVING (to INFO), never stepping back, so it clears every
// overlay unconditionally rather than one at a time.
import QtQuick
import Osmose

Item {
    id: chrome

    readonly property bool faultUp: Log.flashText !== ""
    readonly property bool scanUp: !chrome.faultUp && Device.scanRunning
    readonly property bool remoteUp:
        !chrome.faultUp && !Device.scanRunning && Remote.badge !== ""
    readonly property bool readingUp:
        !chrome.faultUp && !chrome.scanUp && !chrome.remoteUp && Device.syncing

    readonly property string badgeText:
        chrome.faultUp ? Log.flashText
      : chrome.scanUp ? "SCAN " + Device.scanDone + "/" + Device.scanTotal
      : chrome.remoteUp ? Remote.badge
      : chrome.readingUp ? "READING" : ""

    readonly property color badgeHue:
        chrome.faultUp ? Theme.alert
      : chrome.scanUp ? Theme.statusColour("busy")
      : chrome.remoteUp ? Theme.categoryColour("macro", true, false)
      : Theme.statusColour("busy")

    // Unconditionally clear every one of the five overlays — the badge
    // tap's own shape, since it is always LEAVING rather than stepping
    // back. `cancelHelp()` FIRST: it can RESTORE picking on its own
    // (`Matrix._help_origin`, when help was opened from the picker — and
    // an info MODE when it was opened from the formula editor, which is
    // fine here: modes persist across a window close by design), so
    // calling `cancelPick()` afterward is what actually leaves nothing
    // up. The other three are independent of that pair — the rectangle
    // holds ONE occupant, so at most one of them was ever true.
    function leaveOverlays() {
        Matrix.cancelHelp()
        Matrix.cancelPick()
        Matrix.cancelArming()
        Matrix.cancelStash()
        Matrix.cancelFormulaDetail()
    }

    // ── The close, ALWAYS on screen, now stepping back ONE OVERLAY at a
    // time before it ever closes the window ───────────────────────────────
    Rectangle {
        id: closeButton
        objectName: "matrixWindowClose"
        anchors { top: parent.top; topMargin: 4
                  right: parent.right; rightMargin: 4 }
        width: 36
        height: 36
        radius: Theme.radius
        z: 10
        color: Theme.pressed(Theme.washed(Theme.chassis, 0.30), closeTap.pressed)
        border { width: 1; color: Theme.wellEdge }

        Text {
            anchors.centerIn: parent
            text: "×"
            color: Theme.ink
            font { family: Theme.faceLabel; pixelSize: Theme.sizeValue + 2 }
        }

        TapHandler {
            id: closeTap
            onTapped: {
                // ONE STEP BACK, not `leaveOverlays()` — checked in an order
                // that does not matter, since the rectangle holds at most
                // one of these at once. `cancelHelp()` may itself restore
                // picking (help opened FROM the picker) — that IS the
                // correct one-step-back answer for that case, not a bug.
                if (Matrix.picking) Matrix.cancelPick()
                else if (Matrix.helping) Matrix.cancelHelp()
                else if (Matrix.arming) Matrix.cancelArming()
                else if (Matrix.stashing) Matrix.cancelStash()
                else if (Matrix.formulaDetail) Matrix.cancelFormulaDetail()
                else ViewState.closeMatrixWindow()
            }
        }
    }

    // ── The badge, only while one of the four is actually true ───────────
    Rectangle {
        id: badge
        objectName: "matrixWindowBadge"
        visible: chrome.badgeText !== ""
        anchors { top: parent.top; topMargin: 4
                  right: closeButton.left; rightMargin: 8 }
        width: badgeLabel.implicitWidth + 20
        height: 36
        radius: Theme.radius
        z: 10
        color: Theme.washed(Theme.chassis, 0.30)
        border { width: 1; color: chrome.badgeHue }

        Row {
            anchors.centerIn: parent
            spacing: 6

            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: 7; height: 7; radius: 3.5
                color: chrome.badgeHue

                SequentialAnimation on opacity {
                    running: chrome.readingUp
                    loops: Animation.Infinite
                    NumberAnimation { from: 1.0; to: 0.35; duration: 700
                                      easing.type: Easing.InOutQuad }
                    NumberAnimation { to: 1.0; duration: 700
                                      easing.type: Easing.InOutQuad }
                }
            }

            Text {
                id: badgeLabel
                objectName: "matrixWindowBadgeText"
                anchors.verticalCenter: parent.verticalCenter
                text: chrome.badgeText
                elide: Text.ElideRight
                color: chrome.badgeHue
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 1.0; weight: Font.DemiBold }
            }
        }

        TapHandler {
            id: badgeTap
            onTapped: {
                // OPEN FIRST, AIM SECOND — `Header.qml`'s own discipline for
                // the identical taps: FAULT/REMOTE reach `InfoView` on
                // DIAGNOSTICS, SCAN/READING reach it on DEVICE (labelled
                // SYSTEM; `DeviceView` retired 2026-08-07, folded in as a
                // third tab — see `InfoView.qml`'s own header). Both live
                // in the MAIN window, so this tap CLOSES the matrix window
                // on its way there — there is nowhere else for either
                // screen to appear. `leaveOverlays()`, NOT one step: this
                // tap is always LEAVING, so whatever overlay happened to be
                // up must not still be there the next time the window opens.
                chrome.leaveOverlays()
                ViewState.closeMatrixWindow()
                ViewState.infoOpen = true
                ViewState.infoView = (chrome.faultUp || chrome.remoteUp)
                                      ? "diagnostics" : "device"
            }
        }
    }
}
