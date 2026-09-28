// ScrollHint.qml — where you are in a long list, and how much of it there is.
//
// Two lists on this surface can run off the edge of what they are drawn in —
// the browser's grid at 670 presets off the bottom, and a filter menu's
// columns off the SIDE (they lay out in columns as of 2026-08-03, so their
// overflow axis is horizontal) — and neither said so. Nothing on screen
// distinguished "the list ends here" from "there is another screenful under
// your thumb", so the only way to find out was to flick and see.
//
// IT IS A HINT, NOT A CONTROL, and that is the whole shape of it. On glass you
// flick the list; nobody aims a finger at a 4px bar, and one you could drag
// would be a second way to do the same thing with a far worse hit rate. So it
// carries no handler of any kind — nothing here can be pressed, which is also
// why tests/test_press.py never sees it.
//
// DRAWN, NOT IMPORTED. QtQuick.Controls has a ScrollBar and its presence on the
// Pi is unproven: QtQuick.Particles is NOT installed there, which is the whole
// reason the screensavers are built from Rectangle and Repeater, and a missing
// module is a blank screen rather than an error anyone sees. Flickable already
// publishes both numbers this needs.

import QtQuick
import Osmose

Item {
    id: root

    // The list being described. ListView and GridView are both Flickables, so
    // one component serves both.
    property Flickable target: null

    // Which way the content runs. The filter menus lay their entries out in
    // COLUMNS and overflow sideways (2026-08-03), so the hint reads the
    // horizontal half of `visibleArea` for them — same arithmetic, other
    // axis. Default false, so the two vertical call sites (the browser's
    // grid, the matrix editor) are byte-identical to what they were.
    property bool horizontal: false

    // How much of the content is on screen, and where the visible slice starts.
    // Both are fractions of the whole content. The default of a full extent when
    // there is no target is what makes `needed` false, so an unwired hint is
    // invisible rather than a bar stuck at the top.
    readonly property real extent:
        target ? (horizontal ? target.visibleArea.widthRatio
                             : target.visibleArea.heightRatio) : 1
    readonly property real at:
        target ? (horizontal ? target.visibleArea.xPosition
                             : target.visibleArea.yPosition) : 0

    // INVISIBLE WHEN EVERYTHING FITS. A bar running the full height of a list
    // says "there is more" in exactly the case where there is not. The zero
    // check is the moment before a model has populated, when both numbers read
    // 0 and the arithmetic below would divide by nothing.
    readonly property bool needed: extent > 0 && extent < 1

    // A thumb sized honestly against 670 presets is two pixels tall, which reads
    // as a speck of dirt rather than as a position. Floored, with the travel
    // scaled to match so the end of the list still puts it at the bottom.
    readonly property int minLength: 26

    // 4px across whichever way it runs; the call site anchors the long sides.
    implicitWidth: 4
    implicitHeight: 4
    visible: needed

    Rectangle {
        id: track
        anchors.fill: parent
        radius: width / 2
        // Barely there. It exists so the thumb's LENGTH can be read against
        // something — extent is a ratio and a ratio needs a denominator — and
        // not so the gutter itself is a thing you look at.
        color: Theme.fade(Theme.ink, 0.07)
    }

    Rectangle {
        id: thumb
        // The LONG dimension carries the extent and the travel; the short one
        // fills the track. Which is which follows the axis.
        width: root.horizontal
               ? Math.max(root.minLength, root.extent * root.width)
               : root.width
        radius: Math.min(width, height) / 2
        color: Theme.fade(Theme.ink, 0.30)
        height: root.horizontal
                ? root.height
                : Math.max(root.minLength, root.extent * root.height)
        // `at` runs from 0 to (1 - extent), not to 1, so it is renormalised
        // before being spent on the travel the thumb actually has. Clamped as
        // well: a Flickable that overshoots its bounds reports a negative
        // position, and both lists here are StopAtBounds today but that is a
        // property of the call sites rather than of this file.
        x: root.horizontal && root.extent < 1
           ? Math.max(0, Math.min(root.width - width,
                                  root.at / (1 - root.extent)
                                  * (root.width - width)))
           : 0
        y: !root.horizontal && root.extent < 1
           ? Math.max(0, Math.min(root.height - height,
                                  root.at / (1 - root.extent)
                                  * (root.height - height)))
           : 0
        // No Behavior. A flick is direct manipulation, and an indicator that
        // eased after the content it reports would read as lag.
    }
}
