// WifiView.qml — SYSTEM → DEVICE → WI-FI…: join, reconnect, re-password and
// forget networks, from the panel (2026-11-23).
//
// A TAKEOVER, not a modal: it replaces DEVICE's own column inside InfoView
// (the `MatrixConfigBand` editor pattern), and leaving the tab closes it.
// docs/superpowers/specs/2026-11-23-wifi-settings-design.md is the design.
//
// EVERYTHING THAT HAPPENS IS `Wifi`'S. A tap queues an operation; the result
// comes back as `Wifi.resultText`, in words — "connected to X", "wrong
// password; reconnected to Y" — because a failed join is UNDONE by the service
// (the owner's rule) and the text is the only place that undo is visible.
//
// THREE STATES, ONE AT A TIME: the list; a saved network's chooser (CONNECT,
// CHANGE PASSWORD, FORGET); and the password entry. FORGET takes a second tap,
// and on the network the panel is connected THROUGH, both FORGET and CHANGE
// PASSWORD first say what that costs.

import QtQuick
import Osmose

Item {
    id: root
    objectName: "wifiView"

    signal closed()

    // "list" | "chooser" | "entry"
    property string mode: "list"
    property string selected: ""
    // "join" | "change"
    property string entryOp: "join"
    // "" | "forget" | "change" — the first tap of a two-tap action.
    property string armed: ""
    readonly property bool selectedActive: selected !== "" && selected === Wifi.connectedSsid
    // The 5 s background refresh is not something to wait for: an action
    // queued behind it simply runs after it, so only a USER'S operation
    // makes the view inert.
    readonly property bool idle: Wifi.busy === "" || Wifi.busy === "refresh"

    readonly property string activeWarning:
        "you are connected through this network — the panel, and ssh, will go offline"

    // Clearing the entry is part of every reset: a typed key is kept nowhere
    // once the entry is gone.
    function reset() { mode = "list"; selected = ""; armed = ""; entryOp = "join"; entry.text = "" }

    function choose(network) {
        reset()
        selected = network.ssid
        if (network.saved)
            mode = "chooser"
        else if (network.security === "psk")
            openEntry("join")
        else
            // Open networks join at once; an unsupported one is refused by the
            // service with its own sentence, so the panel never words it twice.
            Wifi.join(network.ssid, "")
    }

    function openEntry(op) {
        entryOp = op
        armed = ""
        entry.text = ""
        mode = "entry"
    }

    onVisibleChanged: if (!visible) reset()

    // ── The head: what is connected, and what can be done ───────────────────
    Item {
        id: head
        visible: root.mode !== "entry"
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: 40

        Text {
            id: title
            anchors { left: parent.left; verticalCenter: parent.verticalCenter }
            text: "WI-FI"
            color: Theme.inkFaint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                   letterSpacing: 2.0; weight: Font.DemiBold }
        }
        Text {
            anchors { left: title.right; leftMargin: 18; verticalCenter: parent.verticalCenter
                      right: rescan.left; rightMargin: Theme.gap }
            text: !Wifi.available ? (Wifi.reason !== "" ? Wifi.reason : "checking…")
                : Wifi.connectedSsid !== ""
                    ? "connected: " + Wifi.connectedSsid
                    : "not connected"
            color: Theme.inkDim
            elide: Text.ElideRight
            font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
        }
        Rectangle {
            id: rescan
            objectName: "wifiRescan"
            anchors { right: close.left; rightMargin: Theme.gap; verticalCenter: parent.verticalCenter }
            width: 120; height: 36
            radius: Theme.radius
            opacity: rescanTap.enabled ? 1 : 0.4
            color: Theme.pressed(Theme.well, rescanTap.pressed)
            border { width: 1; color: Theme.wellEdge }
            Text { anchors.centerIn: parent; text: "RESCAN"; color: Theme.inkDim
                   font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel; letterSpacing: 1.4 } }
            TapHandler { id: rescanTap; enabled: root.idle && Wifi.available
                         onTapped: Wifi.rescan() }
        }
        Rectangle {
            id: close
            objectName: "wifiClose"
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            width: 120; height: 36
            radius: Theme.radius
            color: Theme.pressed(Theme.well, closeTap.pressed)
            border { width: 1; color: Theme.wellEdge }
            Text { anchors.centerIn: parent; text: "CLOSE"; color: Theme.inkDim
                   font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel; letterSpacing: 1.4 } }
            // CLOSE never cancels an operation in flight: it finishes in the
            // background, and its result is there the next time this opens.
            TapHandler { id: closeTap; onTapped: { root.reset(); root.closed() } }
        }
    }

    // What happened, in words, and whether it is still happening.
    Row {
        id: status
        visible: root.mode !== "entry"
        anchors { left: parent.left; right: parent.right; top: head.bottom }
        height: 24
        spacing: 14
        Text {
            objectName: "wifiBusy"
            visible: !root.idle
            text: "working…"
            color: Theme.inkDim
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
        }
        Text {
            objectName: "wifiResult"
            text: Wifi.resultText
            color: Wifi.resultOk ? Theme.inkDim : Theme.alert
            font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
        }
    }

    // ── The list: visible networks, strongest first, then saved-out-of-range ─
    Flickable {
        id: list
        visible: root.mode === "list"
        anchors { left: parent.left; right: parent.right; top: status.bottom
                  bottom: parent.bottom; topMargin: 4 }
        contentHeight: listColumn.height
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        Column {
            id: listColumn
            width: list.width
            spacing: 4

            Repeater {
                model: Wifi.networks
                delegate: Rectangle {
                    required property var modelData
                    objectName: "wifiRow"
                    property string ssid: modelData.ssid
                    width: listColumn.width
                    height: 44
                    radius: Theme.radius
                    color: Theme.pressed(Theme.well, rowTap.pressed)
                    border { width: 1; color: modelData.current ? Theme.coral : Theme.wellEdge }
                    opacity: modelData.security === "unsupported" ? 0.55 : 1
                    Text {
                        anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter
                                  right: tail.left; rightMargin: 12 }
                        text: (modelData.current ? "●  " : "") + modelData.ssid
                        color: Theme.ink
                        elide: Text.ElideRight
                        font { family: Theme.faceValue; pixelSize: Theme.sizeLabel + 2 }
                    }
                    Text {
                        id: tail
                        anchors { right: bars.left; rightMargin: 14; verticalCenter: parent.verticalCenter }
                        // Words, not a padlock: an emoji a Pi face lacks is a box.
                        text: [modelData.saved ? "saved" : "",
                               modelData.security === "unsupported" ? "not supported"
                                   : modelData.security === "psk" ? "secured" : "open"]
                              .filter(s => s !== "").join("   ")
                        color: Theme.inkDim
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
                    }
                    SignalBars {
                        id: bars
                        anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
                        signal: modelData.signal
                    }
                    TapHandler { id: rowTap; enabled: root.idle
                                 onTapped: root.choose(modelData) }
                }
            }

            Text {
                visible: Wifi.outOfRange.length > 0
                topPadding: 8
                text: "SAVED, NOT IN RANGE"
                color: Theme.inkFaint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 2.0; weight: Font.DemiBold }
            }

            Repeater {
                model: Wifi.outOfRange
                delegate: Rectangle {
                    required property string modelData
                    objectName: "wifiSavedRow"
                    property string ssid: modelData
                    width: listColumn.width
                    height: 40
                    radius: Theme.radius
                    color: Theme.pressed(Theme.well, savedTap.pressed)
                    border { width: 1; color: Theme.wellEdge }
                    Text {
                        anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter }
                        text: modelData
                        color: Theme.inkDim
                        font { family: Theme.faceValue; pixelSize: Theme.sizeLabel + 2 }
                    }
                    TapHandler { id: savedTap; enabled: root.idle
                                 onTapped: root.choose({ ssid: modelData, saved: true,
                                                         security: "psk" }) }
                }
            }
        }
    }

    // ── A saved network's chooser ─────────────────────────────────────────────
    Column {
        objectName: "wifiChooser"
        visible: root.mode === "chooser"
        anchors { left: parent.left; right: parent.right; top: status.bottom; topMargin: 10 }
        spacing: 12

        Text {
            text: root.selected
            color: Theme.ink
            font { family: Theme.faceValue; pixelSize: Theme.sizePreset }
        }

        Text {
            objectName: "wifiWarning"
            visible: root.armed !== ""
            width: parent.width
            wrapMode: Text.WordWrap
            text: (root.selectedActive ? root.activeWarning + " — " : "")
                  + "tap " + (root.armed === "forget" ? "FORGET" : "CHANGE PASSWORD")
                  + " again to go ahead"
            color: Theme.alert
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
        }

        Row {
            spacing: Theme.gap
            Action {
                objectName: "wifiConnect"
                width: 200
                label: "CONNECT"
                detail: root.selectedActive ? "already connected" : "use the saved password"
                enabled: root.idle && !root.selectedActive
                onTriggered: { Wifi.connect(root.selected); root.reset() }
            }
            Action {
                objectName: "wifiChangePassword"
                width: 240
                label: "CHANGE PASSWORD"
                detail: root.armed === "change" ? "tap again" : "type the new one"
                enabled: root.idle
                onTriggered: {
                    if (root.selectedActive && root.armed !== "change")
                        root.armed = "change"
                    else
                        root.openEntry("change")
                }
            }
            Action {
                objectName: "wifiForget"
                width: 200
                label: "FORGET"
                detail: root.armed === "forget" ? "tap again to forget" : "remove it"
                enabled: root.idle
                onTriggered: {
                    if (root.armed !== "forget") {
                        root.armed = "forget"
                    } else {
                        Wifi.forget(root.selected)
                        root.reset()
                    }
                }
            }
            Action {
                objectName: "wifiBack"
                width: 140
                label: "BACK"
                detail: ""
                onTriggered: root.reset()
            }
        }
    }

    // ── The password ─────────────────────────────────────────────────────────
    TextEntryEditor {
        id: entry
        objectName: "wifiPasswordEntry"
        visible: root.mode === "entry"
        anchors { horizontalCenter: parent.horizontalCenter; top: parent.top
                  bottom: parent.bottom }
        width: Math.min(parent.width, 980)
        secret: true
        maxLength: 64
        placeholder: "password for " + root.selected
        okLabel: root.entryOp === "join" ? "JOIN" : "SAVE"
        acceptable: Wifi.validKey(text)
        onAccepted: (key) => {
            if (root.entryOp === "join")
                Wifi.join(root.selected, key)
            else
                Wifi.changePassword(root.selected, key)
            root.reset()
        }
        onCancelled: root.reset()
    }
}
