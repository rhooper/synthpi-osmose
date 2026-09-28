// Action.qml — a labelled button for a deliberate, occasional operation.
//
// Carries a line of detail under its name. These are things done rarely and
// with intent — re-read the device, scan the library — so the cost of a wrong
// tap is higher than the cost of the words.

import QtQuick
import Osmose

Rectangle {
    id: root

    property string label: ""
    property string detail: ""

    signal triggered()

    height: 58
    radius: Theme.radius
    opacity: enabled ? 1 : 0.4
    color: tap.pressed ? Theme.fade(Theme.ink, 0.18) : Theme.well
    border { width: 1
             color: tap.pressed ? Theme.fade(Theme.ink, 0.4) : Theme.wellEdge }
    Behavior on color { ColorAnimation { duration: 70 } }

    Column {
        anchors.centerIn: parent
        spacing: 2

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.label
            color: Theme.ink
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                   letterSpacing: 1.6; weight: Font.DemiBold }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.detail
            visible: text !== ""
            color: Theme.inkFaint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro }
        }
    }

    TapHandler {
        id: tap
        enabled: root.enabled
        onTapped: root.triggered()
    }
}
