// Key.qml — one key of the on-screen keyboard.
//
// Fires on PRESS rather than on release, and lights at the same moment. On a
// panel bolted to an instrument the acknowledgement has to be immediate, and
// waiting for release makes fast typing feel like it is dropping characters
// even when it is not.

import QtQuick
import Osmose

Rectangle {
    id: root

    property string label: ""
    property bool small: false
    property bool repeatable: false
    // A modifier that is ON (SHIFT): coral, the user's own choice.
    property bool lit: false

    signal pressed()

    radius: Theme.radius
    color: tap.pressed ? Theme.fade(Theme.ink, 0.26) : Theme.well
    border { width: 1
             color: root.lit ? Theme.coral
                    : tap.pressed ? Theme.fade(Theme.ink, 0.45) : Theme.wellEdge }
    Behavior on color { ColorAnimation { duration: 60 } }

    Text {
        anchors.centerIn: parent
        text: root.label
        color: tap.pressed || root.lit ? Theme.ink : Theme.inkDim
        font {
            family: Theme.faceLabel
            pixelSize: root.small ? Theme.sizeLabel : Theme.sizeTab + 4
            letterSpacing: root.small ? 1.0 : 0
        }
    }

    TapHandler {
        id: tap
        onPressedChanged: if (pressed) root.pressed()
    }

    // Auto-repeat, only where it was asked for. A repeating letter key would
    // be a menace; a repeating backspace is the difference between correcting
    // a search and retyping it.
    Timer {
        interval: 90
        repeat: true
        running: root.repeatable && tap.pressed
        triggeredOnStart: false
        onTriggered: root.pressed()
    }
}
