// ScanPanel.qml — the contents of the scan modal.
//
// Two states in one panel rather than two dialogs: choose what to scan, then
// watch it happen. The choice buttons stay visible while it runs, dimmed, so
// the panel does not reflow the moment you commit and you can see which mode
// is under way.
//
// The numbers matter here. A full factory rescan is 640 presets at roughly two
// seconds each — twenty minutes of the synth loading a preset every two
// seconds, audibly. Anyone about to start that should see the count and the
// remaining time before and during, not discover it afterwards.

import QtQuick

Item {
    id: root

    // READS `Device` DIRECTLY, where v1 is handed a `scan` QVariantMap. The
    // eight fields are typed properties behind ONE `scanChanged` in v2 — the
    // modal reads six of them at once and a scan publishes them together, so
    // eight separate signals would be eight chances to paint a frame in which
    // `done` had moved and `name` had not. Rebuilding a dict here to hand in
    // would give that atomicity back up for nothing.
    property int total: 0

    readonly property bool running: Device.scanRunning

    signal start(string mode)
    signal cancel()
    signal dismiss()

    function clock(seconds) {
        if (seconds <= 0) return "—"
        var m = Math.floor(seconds / 60), s = Math.floor(seconds % 60)
        return m + ":" + (s < 10 ? "0" : "") + s
    }

    // ── Choices ──────────────────────────────────────────────────────────
    Row {
        id: choices
        anchors { top: parent.top; left: parent.left; right: parent.right }
        spacing: Theme.gap
        opacity: root.running ? 0.35 : 1
        Behavior on opacity { NumberAnimation { duration: Theme.easeTouch } }

        // Named, because the delegates have to divide the row by how many there
        // ARE. Reading `choices.children.length` for that does not work and
        // does not complain: a Repeater is itself a child of its parent, so the
        // count comes back one too many and every option is a quarter of the
        // row instead of a third.
        readonly property var modes: [
            { mode: "unscanned", label: "Unscanned only", count: Library.unscannedCount,
              note: "everything not yet known" },
            // Separate from `unscanned` on purpose: a scan skips known
            // empties so it does not retry every gap forever, which also
            // means nothing ever revisits them.
            { mode: "empty",     label: "Empty slots",    count: Library.emptyCount,
              note: "re-read the ones found bare" },
            { mode: "full",      label: "Full rescan",    count: root.total,
              note: "re-read every slot" }
        ]

        Repeater {
            model: choices.modes

            Rectangle {
                required property var modelData
                // DIVIDED BY WHAT IS ACTUALLY IN THE ROW. This said `/ 2` while
                // the model held THREE entries, so the row came out
                // 1.5 * width + 0.5 * gap and the third option — Full rescan —
                // hung off the right edge of the panel. Nothing reports that: a
                // Row lays out past its parent quite happily and the Modal
                // clips, so the option was simply not there. Off the MODEL's
                // length, never `choices.children.length` — see `modes` above.
                width: (choices.width - Theme.gap * (choices.modes.length - 1))
                       / choices.modes.length
                // Taller: three lines of text in 76px left the label, the count
                // and the note pressed against each other and reading as one
                // block rather than three.
                height: 92
                radius: Theme.radius
                readonly property bool chosen: Device.scanMode === modelData.mode
                readonly property bool usable: modelData.count > 0 && !root.running
                color: chosen && root.running
                       ? Theme.fade(Theme.categoryColour("macro", true, false), 0.20)
                       : Theme.chassis
                border {
                    width: chosen ? 2 : 1
                    color: chosen ? Theme.categoryColour("macro", true, false)
                                  : Theme.wellEdge
                }

                Column {
                    anchors.centerIn: parent
                    spacing: 5
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: modelData.label
                        color: parent.parent.usable || parent.parent.chosen
                               ? Theme.ink : Theme.inkFaint
                        font { family: Theme.faceLabel; pixelSize: Theme.sizePreset }
                    }
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: modelData.count === 0 ? "nothing missing"
                                                    : modelData.count + " slots  ·  ~"
                                                      + Math.round(modelData.count * 2 / 60) + " min"
                        color: Theme.inkDim
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                               letterSpacing: 0.4 }
                    }
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: modelData.note
                        color: Theme.inkFaint
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                               italic: true }
                    }
                }

                TapHandler {
                    enabled: parent.usable
                    onTapped: root.start(modelData.mode)
                }
            }
        }
    }

    // ── Progress ─────────────────────────────────────────────────────────
    Column {
        anchors { top: choices.bottom; left: parent.left; right: parent.right
                  topMargin: 22 }
        spacing: 10
        opacity: root.running ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.easeTouch } }

        // Why a scan did not start. Without this a refusal and a dead button
        // are indistinguishable.
        Text {
            width: parent.width
            visible: text !== "" && !root.running
            text: Device.scanBlocked ? "cannot scan: " + Device.scanBlocked : ""
            color: Theme.alert
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
        }

        Rectangle {
            width: parent.width
            height: 12
            radius: 6
            color: Theme.chassis
            border { width: 1; color: Theme.wellEdge }

            Rectangle {
                height: parent.height
                radius: parent.radius
                width: parent.width * (Device.scanTotal > 0
                                       ? Device.scanDone / Device.scanTotal : 0)
                color: Theme.categoryColour("macro", true, false)
                Behavior on width { NumberAnimation { duration: Theme.easeExternal } }
            }
        }

        Item {
            width: parent.width
            height: counts.implicitHeight

            Text {
                id: counts
                anchors.left: parent.left
                text: Device.scanDone + " / " + Device.scanTotal
                      + "     " + Device.scanFound + " found"
                color: Theme.inkDim
                font { family: Theme.faceValue; pixelSize: Theme.sizeTab }
            }
            Text {
                anchors.right: parent.right
                text: root.clock(Device.scanEta) + " left"
                color: Theme.inkDim
                font { family: Theme.faceValue; pixelSize: Theme.sizeTab }
            }
        }

        Text {
            width: parent.width
            elide: Text.ElideRight
            // Reads as an activity rather than a label, because on a scan this
            // long the moving name is the clearest evidence it is alive.
            //
            // "JUST READ", not "reading": `Device.scanName` is `Scanner.current_name`,
            // which is set when a slot is RECORDED, so by the time it reaches
            // here the device has already moved on to the next slot and the
            // name of the one actually being read is not knowable — that is the
            // whole reason a scan exists. `done` and `found` beside it are
            // counts of finished slots too, so this is the only reading that
            // makes the panel say one thing. The panel shows no slot ADDRESS,
            // which is why this was a wrong verb rather than the contradiction
            // scripts/scan_presets.py printed.
            text: Device.scanName ? "just read  “" + Device.scanName + "”" : "reading…"
            color: Theme.inkFaint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel; italic: true }
        }
    }

    // ── The one button ───────────────────────────────────────────────────
    Rectangle {
        anchors { right: parent.right; bottom: parent.bottom }
        width: 128
        height: 42
        radius: Theme.radius
        color: Theme.chassis
        border { width: 1; color: Theme.wellEdge }

        Text {
            anchors.centerIn: parent
            // Cancel stops at the next preset boundary; every slot already
            // read is checkpointed, so stopping is always safe and never loses
            // more than the one in flight.
            text: root.running ? "Cancel" : "Close"
            color: Theme.ink
            font { family: Theme.faceLabel; pixelSize: Theme.sizeTab }
        }

        TapHandler {
            onTapped: root.running ? root.cancel() : root.dismiss()
        }
    }
}
