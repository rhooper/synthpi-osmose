// ValueWell.qml — the continuous control this surface is built from.
//
// The whole cell is the target. There is no handle to hunt for, and the
// GESTURE is never circular: circular gestures on glass are imprecise, because
// there is no detent under your finger and no centre you can feel. Value is
// expressed as light rising in a slot, which reads in a glance.
//
// KnobDial takes the rotary FORM for the parameters the YAML calls `knob`, and
// it does not contradict any of that — it drags vertically, exactly like this
// does. The rotary is the readout; the fader is the control.
//
// Colour carries two things at once. HUE says what the control MEANS — a
// filter is the same blue wherever it appears — and CHROMA says its state:
// muted at rest, vivid under a finger, drained to near-grey when it is tier B
// and nobody has yet proved it does anything.
//
// The reading sits INSIDE the slot. It used to live in a plinth underneath,
// which cost 36px of a 400px panel and put the number somewhere other than the
// thing it describes.
//
// Drag is relative, never absolute. Touching a control must not jump its value
// — on a synth that means a sudden jump in sound.

import QtQuick
import Osmose

Control {
    id: root

    // EVERY property this form answers to is on `Control`. What is left here is
    // what a WELL is: a slot with a fill in it. See Control.qml.


    opacity: unused ? 0.35 : 1.0
    Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }

    implicitWidth: Theme.slotWidth
    implicitHeight: 190

    Rectangle {
        id: slot
        objectName: "wellTile"         // so a test can hold the alpha
        anchors.fill: parent
        // GLASS, not the opaque wash — same treatment as the knob tiles,
        // because the three forms sit shoulder to shoulder in one row and a
        // glow that stopped dead at a well's edge would read as a fault.
        // See Theme.glass; resting pixels are unchanged by construction.
        color: Theme.glass(root.wash)
        radius: Theme.radius
        Behavior on color { ColorAnimation { duration: Theme.easeExternal } }

        // The macro the mod slider drives — the one you can move without
        // touching the panel, so it is worth being able to find instantly.
        border.width: root.linked ? 2 : 0
        border.color: root.tint
        clip: true                      // keeps the fill inside the rounded corners

        Rectangle {
            width: parent.width; height: 1; color: Theme.wellEdge
            anchors.top: parent.top
        }

        // Provisional controls are hatched as well as drained of colour, so the
        // signal survives a glance in bright light where hue alone might not.
        Item {
            anchors.fill: parent
            clip: true
            visible: root.provisional
            Repeater {
                model: Math.max(0, Math.ceil((slot.width + slot.height) / 14))
                Rectangle {
                    width: 1
                    height: (slot.width + slot.height) * 1.5
                    color: Theme.inkFaint
                    opacity: 0.30
                    x: index * 14 - slot.height
                    y: -slot.height * 0.25
                    transformOrigin: Item.TopLeft
                    rotation: 45
                }
            }
        }

        // Positioned by y/height rather than anchors, so the bipolar case
        // (fill growing out from the centre, e.g. EQ tilt) is the same
        // expression as the unipolar one instead of a special case.
        Text {
            anchors { top: parent.top; left: parent.left; right: parent.right
                      topMargin: 9; leftMargin: 4; rightMargin: 4 }
            horizontalAlignment: Text.AlignHCenter
            text: root.label.toUpperCase()
            color: root.held ? root.tint : root.labelTint
            elide: Text.ElideRight
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                   letterSpacing: 1.1; weight: Font.Medium }
            // Honoured here as it is on `KnobDial`, and the reason is v1: its
            // `ValueWell` ACCEPTS `stale`, is handed it at three call sites and
            // reads it in no binding — two of three forms did and the third did
            // not. Latent only because no page declares `widget: fader`, so the
            // first author to write one gets a control still showing the
            // previous preset. A contract honoured by two of three components
            // is not a contract.
            opacity: root.staleLabel ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }
            Behavior on color { ColorAnimation { duration: Theme.easeTouch } }
        }
        // EVERYTHING THAT ASSERTS A VALUE IS IN HERE — the fill, the cap, the
        // grip and the reading — and the well and the label are not. That split
        // is the whole design of hiding a stale control: what it IS stays, what
        // it HOLDS goes, so a row of them can still be told apart.
        //
        // ONE opacity for the four of them — the same v1 gap the label's
        // comment above explains. Nothing failed only because the `well`
        // component is the detail bay's FALLBACK and no page yet declares
        // `widget: fader`; the first that did would see the previous
        // preset's number sit un-greyed for the 1.4 s a dump takes.
        Item {
            id: assembly
            objectName: "wellValue"        // so a test can find what is hidden
            anchors.fill: parent
            opacity: root.staleValues ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }

            Rectangle {
                id: fill
                anchors { left: parent.left; right: parent.right }

                readonly property real mark: slot.height * (1 - root.fraction)
                readonly property real origin: root.centred ? slot.height / 2 : slot.height

                y: Math.min(origin, mark)
                height: Math.abs(origin - mark)

                // Flat, not a gradient. The gradient blurred the boundary, which is
                // the one part of the control you actually read.
                color: Theme.fade(root.tint, root.held ? 0.62 : 0.34)

                Behavior on height {
                    enabled: !root.held     // never animate a finger
                    NumberAnimation { duration: Theme.easeExternal; easing.type: Easing.OutCubic }
                }
            }

            // The cap is the precise reading: a bright line at the value.
            Rectangle {
                anchors { left: parent.left; right: parent.right }
                height: root.held ? 3 : 2
                y: Math.round(slot.height * (1 - root.fraction)) - height / 2
                color: root.tint

                Behavior on y {
                    enabled: !root.held
                    NumberAnimation { duration: Theme.easeExternal; easing.type: Easing.OutCubic }
                }
                Behavior on height { NumberAnimation { duration: Theme.easeTouch } }
                Behavior on color { ColorAnimation { duration: Theme.easeTouch } }
            }
            Item {
                id: grip
                anchors.horizontalCenter: parent.horizontalCenter
                width: Theme.handleWidth
                height: Theme.handleOffset * 2 + 4
                y: Math.round(slot.height * (1 - root.fraction)) - height / 2
                opacity: root.held ? 0.95 : 0.55
                Behavior on opacity { NumberAnimation { duration: Theme.easeTouch } }
                Behavior on y {
                    enabled: !root.held
                    NumberAnimation { duration: Theme.easeExternal; easing.type: Easing.OutCubic }
                }

                Rectangle {
                    anchors { horizontalCenter: parent.horizontalCenter; top: parent.top }
                    width: parent.width; height: 2; radius: 1
                    color: root.held ? Theme.ink : Theme.inkDim
                }
                Rectangle {
                    anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom }
                    width: parent.width; height: 2; radius: 1
                    color: root.held ? Theme.ink : Theme.inkDim
                }
            }

            // Inside the slot, over the fill. Legible because the fill tops out at
            // the tint over a near-black well, well below `ink`.
            Row {
                anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter
                          bottomMargin: 10 }
                spacing: 3

                Text {
                    anchors.baseline: unitLabel.baseline
                    text: root.readout()
                    color: Theme.ink
                    font { family: Theme.faceValue; pixelSize: Theme.sizeValue; weight: Font.Medium }
                }

                Text {
                    id: unitLabel
                    text: root.readoutUnit()
                    visible: text !== ""
                    color: Theme.inkDim
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
                }
            }
        }

    }

    // ── Touch ────────────────────────────────────────────────────────────
    // ONE RelativeDrag per well. Qt routes separate touch points to separate
    // items concurrently, so several wells move at once with no pointer-id
    // bookkeeping of our own.
    //
    // The travel is measured over the SLOT rather than the whole cell, so the
    // distance a value needs matches the height of the thing under your finger.
    RelativeDrag {
        id: touch
        enabled: !root.unused          // nothing to change on a dial in use by nothing
        property int pressValue: 0

        onBegan: pressValue = root.value
        onMovedBy: (dx, dy) => {
            const span = root.hi - root.lo
            const next = Math.round(pressValue - (dy / slot.height) * span)
            const clamped = Math.max(root.lo, Math.min(root.hi, next))
            if (clamped !== root.value) {
                root.value = clamped
                root.moved(clamped)
            }
        }
    }

    // Lit from the moment a finger LANDS, not from when it has travelled far
    // enough to count as a drag: touching a well and holding still used to
    // light nothing, so the surface looked unresponsive at exactly the moment
    // you had committed to it. Settable as well as bound — see Control.held.
    held: touch.pressed
}
