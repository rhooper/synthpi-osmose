// ArpPage.qml — clock master for the Osmose's arpeggiator.
//
// This page is deliberately NOT an arpeggiator editor, because there is no such
// thing to build: pattern, division, gate, octave range, swing and ratchet all
// live on the Osmose mainboard, outside the EaganMatrix, and no CC, poke or
// stream reaches any of them. Tempo is the single exception — Expressive E
// document syncing the arp to external MIDI clock — so tempo is the whole page.
//
// The honesty matters more than the feature. Two settings on the device are
// required and they live in two different menus; setting only the first does
// nothing at all, which is almost certainly why people report that clock sync
// "doesn't work". So the requirement is printed on the page rather than in a
// manual nobody will read at the instrument.

import QtQuick 2.15
import Osmose 1.0

Item {
    id: root

    // READ STRAIGHT OFF THE MODEL, where v1 is handed a `clock` dict by
    // Main.qml. A dict has no notify of its own — every field re-reads when
    // ANY of them moves — and `Transport` splits `tempoChanged` from
    // `beatChanged` precisely because the beat moves twice a second at 120 BPM
    // and the tempo does not.
    //
    // The three signals stay, and are answered by `AppShell`. This item knows
    // what a tempo IS and nothing about how it reaches the wire.
    signal tempo(real bpm)
    signal toggle(bool running)
    signal tap()

    readonly property bool running: Transport.running
    readonly property real bpm: Transport.bpm

    Row {
        id: controls
        anchors { left: parent.left; leftMargin: 16
                  verticalCenter: parent.verticalCenter }
        spacing: Theme.gap

        // ── Tempo: the value IS the control ──────────────────────────────
        Rectangle {
            width: Theme.slotWidth * 2 + Theme.gap
            height: Theme.detailHeight - Theme.gap
            radius: Theme.radius
            color: Theme.pageWash("arp")
            border { width: 1; color: Theme.wellEdge }

            Text {
                anchors { top: parent.top; left: parent.left
                          topMargin: 10; leftMargin: 12 }
                text: "TEMPO"
                color: Theme.inkDim
                font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                       letterSpacing: 2.0 }
            }

            Row {
                anchors.centerIn: parent
                spacing: 6
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.bpm.toFixed(1)
                    color: Theme.ink
                    font { family: Theme.faceValue; pixelSize: 46
                           weight: Font.Medium }
                }
                Text {
                    anchors.baseline: parent.children[0].baseline
                    text: "BPM"
                    color: Theme.inkFaint
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                           letterSpacing: 1.4 }
                }
            }

            // Vertical, matching every fader on the panel: down is less. A
            // horizontal drag here would contradict the whole surface.
            // THROUGH `RelativeDrag`, not a bare `DragHandler`. v1 writes the
            // rotated arithmetic out here and writes it CORRECTLY — but a copy
            // of that one line put the obvious way round (`translation.y`)
            // works perfectly on a Mac at rotation 0 and drags sideways on the
            // panel, which is why `test_controls.py` refuses a bare handler
            // anywhere on the surface rather than checking each one is right.
            // A rule that only holds where somebody remembered it is not one.
            RelativeDrag {
                id: drag
                property real startBpm: 0
                onBegan: startBpm = root.bpm
                onMovedBy: (dx, dy) => root.tempo(drag.startBpm - dy * 0.35)
            }
        }

        // ── Tap ──────────────────────────────────────────────────────────
        Rectangle {
            width: Theme.slotWidth
            height: Theme.detailHeight - Theme.gap
            radius: Theme.radius
            // The page's own hue underneath, the press on top — Theme.pressed
            // wraps the whole expression so the pressed state composes with the
            // wash rather than replacing it.
            color: Theme.pressed(tapPress.pressed
                   ? Theme.fade(Theme.categoryColour("time", true, false), 0.30)
                   : Theme.pageWash("arp"), tapPress.pressed)
            border { width: 1; color: Theme.wellEdge }

            Text {
                anchors.centerIn: parent
                text: "TAP"
                color: Theme.ink
                font { family: Theme.faceLabel; pixelSize: Theme.sizeValue
                       letterSpacing: 3.0; weight: Font.DemiBold }
            }

            TapHandler {
                id: tapPress
                onPressedChanged: if (pressed) root.tap()
            }
        }

        // ── Run ──────────────────────────────────────────────────────────
        Rectangle {
            width: Theme.slotWidth
            height: Theme.detailHeight - Theme.gap
            radius: Theme.radius
            // OPAQUE AT REST, then pressed. It had a `running` state and no
            // PRESS state at all — so the biggest control on the page, the one
            // that starts and stops the clock, was identical under a finger.
            // The restored `test_press.py` found it on its first run.
            //
            // `Theme.washed`, not `Theme.fade` — see docs/TRAPS_SURFACE.md
            // "Theme.pressed() returns an OPAQUE colour".
            color: Theme.pressed(
                root.running
                ? Theme.washed(Theme.categoryColour("time", true, false), 0.28)
                : Theme.pageWash("arp"),
                runTap.pressed)
            border {
                width: root.running ? 2 : 1
                color: root.running ? Theme.categoryColour("time", true, false)
                                    : Theme.wellEdge
            }

            Column {
                anchors.centerIn: parent
                spacing: 10

                // Flashes once a quarter note. The only proof from this side
                // that pulses are actually leaving — the Osmose's own screen
                // does not report an incoming clock.
                Rectangle {
                    id: pip
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: 18; height: 18; radius: 9
                    color: Theme.categoryColour("time", true, false)
                    opacity: root.running ? 0.22 : 0.12

                    // The CORE bumps `Transport.beat` once per quarter note,
                    // which is what drives this — so the flash is evidence
                    // that pulses really left, not a local animation
                    // pretending they did.
                    //
                    // ON `beatChanged`, NOT ON THE WHOLE MODEL. v1 is handed a
                    // `clock` DICT and watches `onClockChanged`, which is one
                    // notification for all three fields — so it also flashed
                    // when somebody dragged the tempo, claiming a pulse had
                    // left when what had happened was a slider moving.
                    // `Transport` splits the two signals for exactly this.
                    Connections {
                        target: Transport
                        function onBeatChanged() {
                            if (root.running) flash.restart()
                        }
                    }

                    SequentialAnimation {
                        id: flash
                        NumberAnimation { target: pip; property: "opacity"
                                          to: 1.0; duration: 30 }
                        NumberAnimation { target: pip; property: "opacity"
                                          to: 0.22; duration: 170
                                          easing.type: Easing.OutCubic }
                    }
                }

                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: root.running ? "STOP" : "START"
                    color: Theme.ink
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeTab
                           letterSpacing: 2.4; weight: Font.DemiBold }
                }
            }

            TapHandler { id: runTap; onTapped: root.toggle(!root.running) }
        }

        // ── What the device needs set, on the device ─────────────────────
        // BEHIND A (?), because it is setup and not operation. Two menu paths
        // on the instrument are the difference between this page working and
        // doing nothing at all — so it cannot be deleted — but you read it
        // ONCE, and after that it is four lines of small print occupying a
        // quarter of the page for the rest of the instrument's life. Shut by
        // default and one tap away.
        Rectangle {
            id: help
            objectName: "arpHelp"
            property bool open: false
            width: help.open ? Theme.slotWidth * 4 + Theme.gap * 3
                             : Theme.detailHeight - Theme.gap
            height: Theme.detailHeight - Theme.gap
            radius: Theme.radius
            color: Theme.pressed("transparent", helpTap.pressed)
            border { width: 1; color: Theme.wellEdge }
            Behavior on width { NumberAnimation { duration: Theme.easeTouch
                                                  easing.type: Easing.OutCubic } }

            // The whole block is the target, open or shut: a question mark on
            // its own is well under a finger, and once it is open the way to
            // shut it must not be smaller than the way it was opened.
            TapHandler {
                id: helpTap
                onTapped: help.open = !help.open
            }

            Text {
                anchors.centerIn: parent
                visible: !help.open
                text: "?"
                color: Theme.inkDim
                font { family: Theme.faceLabel; pixelSize: Theme.sizeTab
                       weight: Font.DemiBold }
            }

            Column {
                visible: help.open
                anchors { left: parent.left; right: parent.right
                          verticalCenter: parent.verticalCenter
                          leftMargin: 14; rightMargin: 14 }
                spacing: 7

                Text {
                    text: "BOTH OF THESE, ON THE OSMOSE"
                    color: Theme.inkDim
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                           letterSpacing: 1.8; weight: Font.DemiBold }
                }
                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: "1.  midi i/o  →  ext clock source  =  2/3 usb haken"
                    color: Theme.inkDim
                    font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
                }
                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: "2.  adjust  →  click the encoder under Tempo, to external"
                    color: Theme.inkDim
                    font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
                }
                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: "Step 1 alone does nothing — it only picks the port."
                    color: Theme.inkFaint
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           italic: true }
                }
            }
        }
    }

    // ── The keyboard, live ───────────────────────────────────────────────
    // Every sounding note against a fixed pitch axis — the rest of the band,
    // which is the largest unclaimed rectangle on any page and the reason the
    // lane lives HERE: this is the page AppShell calls "the one page whose
    // subject is a GESTURE", and tempo-derived-from-playing (TODO §3) belongs
    // beside the clock it would drive. When the help block opens it takes
    // most of this width; the lane hides itself below its stated minimum
    // rather than drawing an illegible sliver, and comes back when help shuts.
    VoiceLane {
        objectName: "voiceLane"
        anchors { left: controls.right; leftMargin: Theme.gap
                  right: parent.right; rightMargin: 16
                  verticalCenter: parent.verticalCenter }
        height: Theme.detailHeight - Theme.gap
    }
}
