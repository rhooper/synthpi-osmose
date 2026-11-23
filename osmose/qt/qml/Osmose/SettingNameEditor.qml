// SettingNameEditor.qml — a name, typed on the panel, for a saved setting.
//
// The body of two modals: SAVE (`saveSettingModal`, the preset panel's ＋)
// and RENAME (inside `settingActionsModal`, a long-press on a setting's cell).
// One editor for both, so a name is typed the same way whichever door it came
// through.
//
// THE TEXT LIVES HERE, NOT IN THE KEYBOARD. `Keyboard.qml` holds no text of
// its own — it emits a character, a delete and a clear, exactly as the
// browser's search uses it — so an initial name is simply this item's `text`,
// set by whoever opens it, and the keyboard needed no change to be given one.
//
// THE BUTTONS ARE ON THE FIELD'S ROW, not under the keyboard: the modal is
// the panel's full 392 at most, and a row of its own under four rows of keys
// would take the height the keys need to be hit.
//
// No digit row: the keyboard is the search's, and lower case throughout. A
// prefilled "setting 2" is edited with ⌫ and typed letters, and a number can
// only be KEPT, not typed — stated rather than discovered.

import QtQuick
import Osmose

Item {
    id: root
    objectName: "settingNameEditor"

    property string text: ""
    // What OK says it will do — SAVE or RENAME. The verb, not "OK", so the
    // last tap names what it commits.
    property string confirmLabel: "SAVE"

    // The store refuses an empty name, so OK does too, rather than letting a
    // tap land and then saying no.
    readonly property bool acceptable: text.trim() !== ""
    // Long enough for any name worth reading in a 250px browser cell, short
    // enough that the field never has to scroll.
    readonly property int maxLength: 32

    signal accepted(string name)
    signal cancelled()

    readonly property int rowHeight: 52
    readonly property int buttonWidth: 132

    Rectangle {
        id: field
        objectName: "settingNameField"
        anchors { left: parent.left; top: parent.top
                  right: cancel.left; rightMargin: Theme.gap }
        height: root.rowHeight
        radius: Theme.radius
        color: Theme.washed(Theme.ink, 0.12)
        // Coral: what is being typed is the user's, the search field's own
        // typing border.
        border { width: 2; color: Theme.coral }

        Text {
            anchors { left: parent.left; right: parent.right
                      verticalCenter: parent.verticalCenter
                      leftMargin: 14; rightMargin: 14 }
            text: root.text !== "" ? root.text : "name"
            color: root.text !== "" ? Theme.ink : Theme.inkFaint
            elide: Text.ElideLeft
            font { family: Theme.faceValue; pixelSize: Theme.sizePreset
                   italic: root.text === "" }
        }
    }

    Rectangle {
        id: cancel
        objectName: "settingNameCancel"
        anchors { top: parent.top; right: ok.left; rightMargin: Theme.gap }
        width: root.buttonWidth
        height: root.rowHeight
        radius: Theme.radius
        color: Theme.pressed(Theme.well, cancelTap.pressed)
        border { width: 1; color: Theme.wellEdge }
        Text {
            anchors.centerIn: parent
            text: "CANCEL"
            color: Theme.inkDim
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                   letterSpacing: 1.6; weight: Font.DemiBold }
        }
        TapHandler { id: cancelTap; onTapped: root.cancelled() }
    }

    Rectangle {
        id: ok
        objectName: "settingNameOk"
        anchors { top: parent.top; right: parent.right }
        width: root.buttonWidth
        height: root.rowHeight
        radius: Theme.radius
        opacity: root.acceptable ? 1 : 0.4
        color: Theme.pressed(Theme.washed(Theme.coral, 0.18), okTap.pressed)
        border { width: 1; color: Theme.coral }
        Text {
            anchors.centerIn: parent
            text: root.confirmLabel
            color: Theme.ink
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                   letterSpacing: 1.6; weight: Font.DemiBold }
        }
        TapHandler {
            id: okTap
            enabled: root.acceptable
            onTapped: root.accepted(root.text.trim())
        }
    }

    Keyboard {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom
                  top: field.bottom; topMargin: Theme.gap }
        onTyped: (c) => {
            if (root.text.length < root.maxLength)
                root.text += c
        }
        onDeleted: root.text = root.text.slice(0, -1)
        onCleared: root.text = ""
    }
}
