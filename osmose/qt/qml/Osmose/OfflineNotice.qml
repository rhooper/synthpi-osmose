// OfflineNotice.qml — the instrument is not there.
//
// Every control on the surface describes a device that cannot hear it, so the
// controls are dimmed rather than removed: what they READ is still the last
// thing the Osmose reported, which is worth keeping legible, but none of it can
// be acted on and the panel should not pretend otherwise.
//
// RED, and blinking. Neither is decoration. Red is `Theme.statusColour("absent")`
// — the SAME red as the presence dot in the header, which matters because the
// device menu used to show this state in `Theme.coral` while the header showed
// it in this one, so one fact had two colours two inches apart. Blinking,
// because a static warning on a panel you walk past is furniture; this one has
// to be noticeable from across a room and from an angle.
//
// It sits ABOVE the dim overlay deliberately. Everything else on the surface
// goes to 50% after three idle minutes, and the one thing that must stay
// readable while that happens is the reason nothing is working.

import QtQuick 2.15
import Osmose 1.0

Item {
    id: root

    property bool shown: false

    visible: shown
    // 0.5 Hz, the same cadence as the header's wait mark, so the panel has one
    // blink rate rather than a collection of them.
    readonly property int period: 1000

    Column {
        anchors.centerIn: parent
        spacing: 10

        Text {
            id: headline
            objectName: "offlineHeadline"       // so a test can find it
            anchors.horizontalCenter: parent.horizontalCenter
            text: "OSMOSE OFFLINE"
            color: Theme.alert
            font { family: Theme.faceLabel; pixelSize: 40
                   letterSpacing: 6.0; weight: Font.DemiBold }

            // Starts LIT and fades, rather than fading up from nothing — the
            // same argument as the wait mark: a warning that takes a full
            // second to first appear says nothing for the first second of it.
            SequentialAnimation on opacity {
                // FROZEN WITH THE REST, and it is not `duration` that does it.
                // `period` is a local constant, so `freeze_animations` — which
                // zeroes the three `Theme.ease*` values — cannot reach this
                // pulse at all, exactly as it could not reach the beat dot's
                // `Timer`. Two surfaces built moments apart then hold DIFFERENT
                // PHASES of the same one-second fade, so `--compare --offline`
                // reported ~3,800 pixels of the headline and the number moved
                // between runs. A gate that passes when you check it and fails
                // when somebody runs the whole thing is worse than no gate.
                //
                // Gated in BOTH Themes' copies of this file, for the reason the
                // beat dot is: v1's QML is what `--compare` renders on the
                // other side, so freezing one surface alone turns an occasional
                // difference into a permanent one.
                running: root.shown && Theme.easeExternal > 0
                loops: Animation.Infinite
                NumberAnimation { from: 1.0; to: 0.25; duration: root.period
                                  easing.type: Easing.InOutQuad }
                NumberAnimation { to: 1.0; duration: root.period
                                  easing.type: Easing.InOutQuad }
            }
            // A stopped animation leaves opacity wherever it happened to be,
            // so a notice that goes away mid-fade would come back next time at
            // whatever value it stopped on.
            onVisibleChanged: if (!visible) opacity = 1.0
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            // Says what to do about it. The two real causes are a cable and a
            // power switch, and naming them is more use than "check your
            // connection" — this panel is bolted to the instrument it is
            // describing.
            text: "check the USB cable, and that the Osmose is switched on"
            color: Theme.inkDim
            font { family: Theme.faceLabel; pixelSize: Theme.sizeTab }
        }
    }
}
