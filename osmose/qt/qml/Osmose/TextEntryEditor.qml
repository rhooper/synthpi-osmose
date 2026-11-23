// TextEntryEditor.qml — one line of text, typed on the panel: a saved
// setting's name, or a Wi-Fi password.
//
// It began (2026-11-23, as SettingNameEditor) as the body of two modals: SAVE
// (`saveSettingModal`, the preset panel's ＋) and RENAME (inside
// `settingActionsModal`). The Wi-Fi view's password entry is the third, which
// is why it is one editor with `secret` and `okLabel` rather than a near-copy.
//
// THE TEXT LIVES HERE, NOT IN THE KEYBOARD. `Keyboard.qml` holds no text of
// its own — it emits a character, a delete and a clear — so an initial value
// is simply this item's `text`, set by whoever opens it.
//
// THE BUTTONS ARE ON THE FIELD'S ROW, not under the keyboard: the modal is
// the panel's full 392 at most, and a row of its own under four rows of keys
// would take the height the keys need to be hit.
//
// A SECRET IS MASKED AND NEVER TRIMMED. A password with a trailing space is a
// different password; a name with one is a typo.

import QtQuick
import Osmose

Item {
    id: root
    // No objectName of its own: every host names its instance
    // (`saveSettingEditor`, `renameSettingEditor`, `wifiPasswordEntry`), so a
    // default here would be a name that is never rendered.

    property string text: ""
    // What OK says it will do — SAVE, RENAME, JOIN. The verb, not "OK", so the
    // last tap names what it commits.
    property string okLabel: "SAVE"
    // A password: drawn as dots until SHOW is on, and handed over untrimmed.
    property bool secret: false
    property bool reveal: false
    property string placeholder: secret ? "password" : "name"
    // Long enough for any name worth reading in a 250px browser cell; a host
    // raises it (a WPA key is up to 64).
    property int maxLength: 32
    // The store refuses an empty name, so OK does too. A host with a stricter
    // rule (a WPA key's 8–63) binds its own.
    property bool acceptable: text.trim() !== ""

    readonly property string value: secret ? text : text.trim()

    signal accepted(string text)
    signal cancelled()

    onVisibleChanged: if (!visible) reveal = false

    readonly property int rowHeight: 52
    readonly property int buttonWidth: 132

    function accept() {
        if (root.acceptable)
            root.accepted(root.value)
    }

    Rectangle {
        id: field
        objectName: "textEntryField"
        anchors { left: parent.left; top: parent.top
                  right: cancel.left; rightMargin: Theme.gap }
        height: root.rowHeight
        radius: Theme.radius
        color: Theme.washed(Theme.ink, 0.12)
        // Coral: what is being typed is the user's, the search field's own
        // typing border.
        border { width: 2; color: Theme.coral }

        Text {
            objectName: "textEntryShown"
            anchors { left: parent.left; right: show.visible ? show.left : parent.right
                      verticalCenter: parent.verticalCenter
                      leftMargin: 14; rightMargin: 14 }
            text: root.text === "" ? root.placeholder
                : (root.secret && !root.reveal ? "•".repeat(root.text.length) : root.text)
            color: root.text !== "" ? Theme.ink : Theme.inkFaint
            elide: Text.ElideLeft
            font { family: Theme.faceValue; pixelSize: Theme.sizePreset
                   italic: root.text === "" }
        }

        Rectangle {
            id: show
            objectName: "textEntryShow"
            visible: root.secret
            anchors { right: parent.right; rightMargin: 6
                      verticalCenter: parent.verticalCenter }
            width: 72
            height: parent.height - 12
            radius: Theme.radius
            color: Theme.pressed(Theme.well, showTap.pressed)
            border { width: 1; color: root.reveal ? Theme.coral : Theme.wellEdge }
            Text {
                anchors.centerIn: parent
                text: root.reveal ? "HIDE" : "SHOW"
                color: Theme.inkDim
                font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                       letterSpacing: 1.2 }
            }
            TapHandler { id: showTap; onTapped: root.reveal = !root.reveal }
        }
    }

    Rectangle {
        id: cancel
        objectName: "textEntryCancel"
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
        objectName: "textEntryOk"
        anchors { top: parent.top; right: parent.right }
        width: root.buttonWidth
        height: root.rowHeight
        radius: Theme.radius
        opacity: root.acceptable ? 1 : 0.4
        color: Theme.pressed(Theme.washed(Theme.coral, 0.18), okTap.pressed)
        border { width: 1; color: Theme.coral }
        Text {
            anchors.centerIn: parent
            text: root.okLabel
            color: Theme.ink
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                   letterSpacing: 1.6; weight: Font.DemiBold }
        }
        TapHandler {
            id: okTap
            enabled: root.acceptable
            onTapped: root.accept()
        }
    }

    Keyboard {
        objectName: "textEntryKeyboard"
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom
                  top: field.bottom; topMargin: Theme.gap }
        onTyped: (c) => {
            if (root.text.length < root.maxLength)
                root.text += c
        }
        onDeleted: root.text = root.text.slice(0, -1)
        onCleared: root.text = ""
        onAccepted: root.accept()
        onCancelled: root.cancelled()
    }
}
