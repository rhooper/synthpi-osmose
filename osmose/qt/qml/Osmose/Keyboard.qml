// Keyboard.qml — the on-screen keyboard for searching the preset library.
//
// Lower case throughout, because every preset name in the library is lower
// case and the search is case-insensitive anyway. A shift key would be a
// control that changes nothing.
//
// Sized from the space it is given rather than from a fixed key size: the
// panel is 400px tall and the keyboard is the thing most worth making big,
// since it is the only part of this surface anyone types on.

import QtQuick
import Osmose

Item {
    id: root

    signal typed(string character)
    signal deleted()
    signal cleared()

    readonly property var rows: ["qwertyuiop", "asdfghjkl", "zxcvbnm"]
    readonly property int columns: 10
    readonly property real gap: 4
    readonly property real keyWidth: (width - gap * (columns - 1)) / columns
    // Four rows: three of letters and one for space and the destructive keys.
    readonly property real keyHeight: (height - gap * 3) / 4

    Column {
        anchors.fill: parent
        spacing: root.gap

        Repeater {
            model: root.rows

            Row {
                required property var modelData
                // Centred, so the stagger reads as a keyboard rather than as
                // rows that failed to line up.
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: root.gap

                Repeater {
                    model: modelData.length

                    Key {
                        required property int index
                        width: root.keyWidth
                        height: root.keyHeight
                        label: modelData[index]
                        onPressed: root.typed(modelData[index])
                    }
                }
            }
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: root.gap

            Key {
                width: root.keyWidth * 2 + root.gap
                height: root.keyHeight
                label: "clear"
                small: true
                onPressed: root.cleared()
            }
            Key {
                width: root.keyWidth * 5 + root.gap * 4
                height: root.keyHeight
                label: "space"
                small: true
                onPressed: root.typed(" ")
            }
            Key {
                width: root.keyWidth * 3 + root.gap * 2
                height: root.keyHeight
                label: "⌫"          // erase to the left
                onPressed: root.deleted()
                // Held down, it keeps deleting. Retyping a long search because
                // you mistyped one letter is the sort of thing that makes an
                // on-screen keyboard hateful.
                repeatable: true
            }
        }
    }
}
