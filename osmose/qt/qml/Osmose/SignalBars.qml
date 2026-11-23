// SignalBars.qml — a Wi-Fi signal as four rising bars, drawn rather than typed.
//
// Drawn because the Pi's faces may lack the block characters (▂▄▆█) that
// render fine on the Mac, and a glyph a face lacks is drawn as a box — a
// render taken on the Mac is not evidence about the panel (CLAUDE.md).

import QtQuick
import Osmose

Row {
    id: root
    // nmcli's 0-100
    property int signal: 0
    readonly property int filled: signal > 75 ? 4 : signal > 50 ? 3 : signal > 25 ? 2 : 1
    property color ink: Theme.inkDim

    spacing: 2
    Repeater {
        model: 4
        Rectangle {
            required property int index
            anchors.bottom: parent.bottom
            width: 4
            height: 4 + index * 4
            radius: 1
            color: index < root.filled ? root.ink : Theme.fade(root.ink, 0.22)
        }
    }
}
