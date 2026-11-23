// DeviceMenu.qml — everything you do TO the instrument, in one place.
//
// It exists because these actions had nowhere reliable to live. Re-reading the
// device moved into the patch detail, which is unreachable while browsing; and
// the scan button was `visible: unscannedCount > 0`, so the moment the library
// was fully scanned it vanished and a rescan became impossible. Both are
// occasional, deliberate operations rather than performance gestures, which is
// exactly what a menu is for.
//
// Reached from `activitySlot`, the header's activity lane — it already
// carries the connection dot, and it is the SOLE door into it since the
// wordmark's own tap was removed 2026-08-06.
//
// EMBEDDED IN `InfoView.qml` AS ITS DEVICE TAB SINCE 2026-08-07, at full
// width instead of a 760x320 modal — this file's own content is UNCHANGED,
// only what draws it around it. Passed through `DeviceView.qml` first
// (2026-08-06, also full-width, but its OWN full-screen destination with no
// path to the rest of `InfoView`) before the owner asked for it folded into
// that screen's own tab set instead — "move Device button to a tab in
// INFO." `InfoView.qml`'s own header has the fuller account.

import QtQuick
import Osmose

Item {
    id: root

    // Reads the singletons directly — see `ScanPanel` for why the v2 surface
    // does that where v1 hands properties in.

    signal reread()
    signal scan()
    signal dismissed()
    signal saverPicked(int piece)
    signal wifiRequested()

    // THE SCREENSAVER ITEM ITSELF, handed in by `AppShell`. Not a list of
    // names: `Screensaver.qml`'s `names` is the one authority on which index
    // is which piece and `silent(i)` is its own rule about which piece has
    // nothing to say — restating either here would be the third copy
    // `SAVER_PIECES`' comment forbids. Reading `silent()` in a binding is
    // live, not a snapshot: it reads a notifying property, so a silenced
    // piece's button wakes the moment its data arrives.
    property var saver: null

    // The one place the row explains a refusal. `--no-saver` takes the
    // whole row (`NeverIdle` pins the state awake, so a tap would silently
    // do nothing); each live-data piece with nothing to draw yet takes its
    // OWN button, for the reason the cycle skips it — a whole dwell of
    // deliberate nothing reads as a hang, not as a screensaver.
    //
    // A FUNCTION, NOT A SINGLE TERNARY, since 2026-08-09: composed from
    // whichever causes are live right now, so a caption is never shown, or
    // half-shown, for a reason that is not the case. Two causes were live
    // until the 3D pieces went (2026-09-25); the spectrogram's remains, and
    // the next live-data piece adds a line here rather than a sentence.
    function saverCaption() {
        if (!Device.saverAllowed)
            return "off — --no-saver"
        if (root.saver === null)
            return ""
        var reasons = []
        if (root.saver.silent(root.saver.names.indexOf("spectrogram")))
            reasons.push("the spectrogram has no midi ring to draw yet")
        return reasons.join(" · ")
    }

    Column {
        anchors.fill: parent
        spacing: 12

        // What the device is doing, before what you can do to it: half of why
        // you open this is to find out whether it is talking at all.
        Grid {
            columns: 2
            rowSpacing: 5
            columnSpacing: 18

            Text {
                text: "STATUS"
                color: Theme.inkFaint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 2.0; weight: Font.DemiBold }
            }
            Text {
                text: Device.syncing ? "reading…"
                                   : (Device.seen ? "connected" : "no device")
                color: Device.seen ? Theme.ink : Theme.alert
                font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
            }

            Text {
                text: "INSTRUMENT"
                color: Theme.inkFaint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 2.0; weight: Font.DemiBold }
            }
            Text {
                // WHICH FIRMWARE AM I ARGUING WITH — this menu is where
                // somebody looks when the panel and the instrument disagree,
                // and a firmware change is the trigger for every finding
                // flagged "re-run after a firmware update". `Device.identity`
                // is the SESSION'S answer, sticky per connection, so it does
                // not blank when a volunteered dump arrives without the
                // identity CCs — that per-capture honesty belongs to the INFO
                // view, which is a page about the capture. The two silences
                // here: "not yet stated" is a connected instrument that has
                // not dumped yet (~1.5 s, and nothing to ask — the Osmose
                // answers no discovery request); "—" is no instrument, the
                // same absence PORT shows.
                objectName: "menuIdentity"
                text: Device.identity !== "" ? Device.identity
                    : (Device.seen ? "not yet stated" : "—")
                color: Theme.inkDim
                font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
            }

            Text {
                text: "BUILD"
                color: Theme.inkFaint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 2.0; weight: Font.DemiBold }
            }
            Text {
                // The one place the panel says which build it is. It matters
                // more here than it looks: the app reloads itself on deploy, so
                // "did that change land" is otherwise unanswerable from the
                // instrument — and after a dozen deploys in an afternoon that
                // is exactly the question.
                objectName: "buildVersion"
                text: Ui.buildVersion
                color: Theme.inkDim
                font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
            }

            Text {
                text: "PORT"
                color: Theme.inkFaint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 2.0; weight: Font.DemiBold }
            }
            Text {
                text: Device.portName !== "" ? Device.portName : "—"
                color: Theme.inkDim
                font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
            }

            Text {
                text: "WI-FI"
                color: Theme.inkFaint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 2.0; weight: Font.DemiBold }
            }
            Text {
                // The network the panel is on — or, on a machine with no
                // nmcli, why there is none to show (`Wifi.reason`).
                objectName: "wifiStatus"
                text: !Wifi.available ? (Wifi.reason !== "" ? Wifi.reason : "checking…")
                    : Wifi.connectedSsid !== ""
                        ? Wifi.connectedSsid
                        : "not connected"
                color: Wifi.available && Wifi.connectedSsid !== "" ? Theme.inkDim
                                                                   : Theme.inkFaint
                font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
            }

            Text {
                text: "PRESETS"
                color: Theme.inkFaint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 2.0; weight: Font.DemiBold }
            }
            Text {
                text: Library.totalCount + " known"
                      + (Library.unscannedCount > 0 ? "  ·  " + Library.unscannedCount + " unscanned"
                                            : "  ·  all scanned")
                      + (Library.emptyCount > 0 ? "  ·  " + Library.emptyCount + " empty" : "")
                color: Theme.inkDim
                font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
            }
        }

        // ── The screensavers, by hand ────────────────────────────────────
        //
        // A machine action like the two below it — the menu is where those
        // live — and NOT a preview: tapping a piece genuinely puts the panel
        // to sleep, by backdating the idle machine (`IdlePolicy.sleep_now`),
        // so a touch wakes it exactly as a timed-out saver wakes — and the
        // touch that wakes it brings THIS MENU back, so the next piece is
        // one tap away. Only a touch: a playing wake leaves the surface
        // clear, and a timed-out saver never returns here. Compact on
        // purpose: six full-width `Action`s would not fit the modal, and a
        // piece needs only its name — the detail line all six share is the
        // caption's.
        Column {
            spacing: 4

            Row {
                spacing: 8

                Text {
                    text: "SCREENSAVER"
                    color: Theme.inkFaint
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 2.0; weight: Font.DemiBold }
                }
                Text {
                    objectName: "saverCaption"
                    text: root.saverCaption()
                    visible: text !== ""
                    color: Theme.inkFaint
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro }
                }
            }

            Row {
                spacing: 8

                Repeater {
                    model: root.saver !== null ? root.saver.names : []

                    Rectangle {
                        id: piece
                        required property int index
                        required property var modelData
                        objectName: "saverPiece"
                        // The row divides the modal's 736px of content among
                        // however many pieces the saver declares — COMPUTED,
                        // because a width typed for six was one piece away
                        // from a button walking off the modal's edge with no
                        // warning (the Row-lays-out-past-its-parent trap).
                        // Eight pieces: 85px each plus seven 8px gaps = 736.
                        // 34 tall clears the 28px finger minimum; width
                        // stays above it until ~20 pieces.
                        width: root.saver !== null
                               ? Math.floor((736 - 8 * (root.saver.names.length - 1))
                                            / root.saver.names.length)
                               : 98
                        height: 34
                        radius: Theme.radius
                        enabled: Device.saverAllowed
                                 && root.saver !== null && !root.saver.silent(index)
                        opacity: enabled ? 1 : 0.4
                        color: pieceTap.pressed ? Theme.fade(Theme.ink, 0.18)
                                                : Theme.well
                        border { width: 1
                                 color: pieceTap.pressed
                                        ? Theme.fade(Theme.ink, 0.4)
                                        : Theme.wellEdge }
                        Behavior on color { ColorAnimation { duration: 70 } }

                        Text {
                            anchors.centerIn: parent
                            text: piece.modelData.toUpperCase()
                            color: Theme.ink
                            font { family: Theme.faceLabel
                                   pixelSize: Theme.sizeMicro
                                   letterSpacing: 1.2; weight: Font.DemiBold }
                        }

                        TapHandler {
                            id: pieceTap
                            enabled: piece.enabled
                            onTapped: root.saverPicked(piece.index)
                        }
                    }
                }
            }
        }

        Row {
            spacing: Theme.gap

            Action {
                width: 210
                label: Device.syncing ? "READING…" : "RE-READ DEVICE"
                detail: "fetch the configuration again"
                enabled: Device.seen && !Device.syncing
                onTriggered: root.reread()
            }

            Action {
                width: 210
                label: "SCAN PRESETS…"
                // Always offered, never conditional on there being anything
                // missing: a full rescan is exactly what you want after the
                // library has changed, and hiding the button made it
                // impossible.
                detail: Library.unscannedCount > 0 ? Library.unscannedCount + " not yet named"
                                           : "re-read the whole library"
                enabled: Device.seen
                onTriggered: root.scan()
            }

            Action {
                objectName: "wifiOpen"
                width: 210
                label: "WI-FI…"
                detail: "join, change, forget"
                enabled: Wifi.available
                onTriggered: root.wifiRequested()
            }

            Action {
                width: 140
                label: "CLOSE"
                detail: ""
                onTriggered: root.dismissed()
            }
        }
    }
}
