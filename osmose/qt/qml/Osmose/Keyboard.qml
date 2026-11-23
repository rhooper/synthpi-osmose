// Keyboard.qml — the panel's on-screen keyboard: the browser's search, a saved
// setting's name, and a Wi-Fi password.
//
// TWO PAGES AND A SHIFT, since 2026-11-23. It began lower case only — every
// preset name is lower case and the search ignores case, so a shift "would
// change nothing" — and a Wi-Fi password then needed capitals, digits and
// symbols, which a setting's name could use as well. `123` turns to digits and
// symbols, `ABC` back; SHIFT capitalises ONE letter, a double tap locks it, and
// on the symbols page it gives a third set (the brackets, `\` and the backtick).
//
// THE KEYBOARD HOLDS NO TEXT. It emits a character, a delete, a clear, an
// accept and a cancel, and its host decides what each one means.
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
    signal accepted()
    signal cancelled()

    // "letters" | "symbols"
    property string page: "letters"
    // "off" | "once" | "lock"
    property string shift: "off"
    // A second SHIFT inside this window locks it, as on a phone.
    readonly property int lockWindowMs: 400
    property double lastShiftAt: 0

    readonly property var letterRows: ["qwertyuiop", "asdfghjkl", "zxcvbnm"]
    readonly property var symbolRows: ["1234567890", "-/:;()$&@\"", ".,?!'#%*+="]
    // The third set: what is left on a PC keyboard once the first two pages
    // have taken their share. Row 2 trades `@` and `"` (still on the unshifted
    // page) for the backslash and the backtick.
    readonly property var shiftedSymbolRows: ["[]{}<>^_|~", "\\`-/:;()$&", ".,?!'#%*+="]

    readonly property bool upper: page === "letters" && shift !== "off"
    readonly property var rows: page === "letters"
        ? letterRows.map(r => upper ? r.toUpperCase() : r)
        : (shift !== "off" ? shiftedSymbolRows : symbolRows)

    readonly property int columns: 10
    readonly property real gap: 4
    readonly property real keyWidth: (width - gap * (columns - 1)) / columns
    // Four rows: three of characters and one for the modifiers and space.
    readonly property real keyHeight: (height - gap * 3) / 4

    function span(n) { return keyWidth * n + gap * (n - 1) }

    function emitChar(c) {
        root.typed(c)
        // One capital, then lower case again. On the symbols page SHIFT is a
        // PAGE (the third set) and stays put, as a phone's `#+=` does.
        if (shift === "once" && page === "letters")
            shift = "off"
    }

    function pressShift() {
        const now = Date.now()
        if (shift === "lock")
            shift = "off"
        else if (shift === "once" && now - lastShiftAt < lockWindowMs)
            shift = "lock"
        else
            shift = shift === "once" ? "off" : "once"
        lastShiftAt = now
    }

    // A USB keyboard, while this one is on screen: the same signals a finger
    // would cause, so no host can tell the difference (`keyinput.py`).
    Connections {
        target: KeyInput
        enabled: root.visible
        function onTyped(c) { root.typed(c) }
        function onDeleted() { root.deleted() }
        function onAccepted() { root.accepted() }
        function onCancelled() { root.cancelled() }
    }
    // Named by a token, never by the item: see `KeyInput.newToken`.
    readonly property int keyToken: KeyInput.newToken()
    onVisibleChanged: KeyInput.noteKeyboard(keyToken, visible)
    Component.onCompleted: if (visible) KeyInput.noteKeyboard(keyToken, true)
    Component.onDestruction: KeyInput.noteKeyboard(keyToken, false)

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
                        objectName: "kbKey"
                        width: root.keyWidth
                        height: root.keyHeight
                        label: modelData[index]
                        onPressed: root.emitChar(modelData[index])
                    }
                }
            }
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: root.gap

            Key {
                objectName: "kbShift"
                width: root.span(1.5)
                height: root.keyHeight
                // The label IS the state: lit for one capital, and "SHIFT"
                // in capitals once a double tap has locked it.
                label: root.shift === "lock" ? "SHIFT" : "shift"
                small: true
                lit: root.shift !== "off"
                onPressed: root.pressShift()
            }
            Key {
                objectName: "kbPage"
                width: root.span(1.5)
                height: root.keyHeight
                label: root.page === "letters" ? "123" : "ABC"
                small: true
                onPressed: {
                    root.page = root.page === "letters" ? "symbols" : "letters"
                    root.shift = "off"
                }
            }
            Key {
                objectName: "kbClear"
                width: root.span(1.5)
                height: root.keyHeight
                label: "clear"
                small: true
                onPressed: root.cleared()
            }
            Key {
                objectName: "kbSpace"
                width: root.span(3)
                height: root.keyHeight
                label: "space"
                small: true
                onPressed: root.emitChar(" ")
            }
            Key {
                objectName: "kbBackspace"
                width: root.span(2.5)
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
