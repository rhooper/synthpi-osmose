// ToggleSquare.qml — a two-option choice as ONE square, not a scale.
//
// `ScaleSelect` is right for a run of names along a strip; it is a two-slot
// control that reads a caliper bracketing one of them. For exactly two
// options that is more pixels than the choice needs — `MatrixCell.qml`'s own
// MUTE button proved the shape first, on the same page's selected-point band:
// "at 30px a labelled button whose colour IS the state reads faster than two
// half-width segments." This is that doctrine as a `Control`, sized like a
// single knob rather than MUTE's fixed 84x36, because a detail-row slot is
// what every other form here already claims.
//
// ONE square. Its FILL states which of the two options is current — the
// SECOND option washed in, the first left at rest, matching MUTE's own
// "engaged is the colour that shows" rule — and its face carries that
// option's own label, in words, so the tap target says what it is without
// requiring the caption above it. A tap commits the OTHER option: "the tap
// flips the SHOWN state, so the request is always about what is on screen."
//
// A toggle reads `options` exactly as `ScaleSelect` does — same `value`,
// same `matches`, same `Theme.optionIndex` — so the UNNAMED-VALUE state
// (the device holding something neither option names, e.g. `mono_switch`'s
// real 8/60/64) is drawn rather than silently defaulted to the first option,
// the same fix `ScaleSelect.unnamed` exists for. The loader refuses anything
// but exactly two options for this widget — see `loader._build_param`.

import QtQuick
import Osmose

Control {
    id: root

    // The one property whose DEFAULT differs, matching `ScaleSelect`: a
    // two-option toggle is a routing choice far more often than anything
    // else, and the map says so where it is not.
    category: "routing"

    implicitWidth: Theme.slotWidth
    implicitHeight: 190

    // -1 is a state this control draws, not a lookup that failed — the same
    // rule `ScaleSelect.index` reads, off the same `Theme.optionIndex`.
    readonly property int index: Theme.optionIndex(options, value)
    readonly property var current: index >= 0 ? options[index] : null
    // The instrument holds a value NEITHER option names. Ordinary for
    // `mono_switch` — 42 of 133 vendor presets land here — and drawn rather
    // than hidden, exactly as `ScaleSelect.unnamed` is: hiding it would throw
    // away the one fact there is, which is that this square has no name for
    // what the device is holding.
    readonly property bool unnamed: options.length > 0 && index < 0

    readonly property color accent:
        (current && current.tint) ? current.tint
                                  : Theme.categoryColour(category, true, provisional)

    //: A tap commits the OTHER option from whichever is current. Unnamed
    //: reads as "not option 1" — same arithmetic as `ScaleSelect.move`
    //: treating an unnamed value as sitting before option 0 — so a tap from
    //: there lands on option 0, the scale's own default.
    function toggle() {
        if (options.length !== 2)
            return
        const next = root.index === 0 ? 1 : 0
        root.value = options[next].value
        root.moved(options[next].value)
    }

    opacity: unused ? 0.35 : 1.0
    Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }

    Rectangle {
        id: slot
        objectName: "toggleTile"        // so a test can hold the alpha
        anchors.fill: parent
        // GLASS, not the opaque wash — the same treatment as the other three
        // forms' tiles, because all four sit shoulder to shoulder in one row.
        color: Theme.glass(root.wash)
        radius: Theme.radius
        Behavior on color { ColorAnimation { duration: Theme.easeExternal } }

        Rectangle {
            width: parent.width; height: 1; color: Theme.wellEdge
            anchors.top: parent.top
        }

        // Provisional controls are hatched as well as drained of colour,
        // matching `ValueWell`'s own recipe — the signal survives a glance
        // in bright light where hue alone might not.
        Item {
            anchors.fill: parent
            clip: true
            visible: root.provisional
            Repeater {
                model: Math.max(0, Math.ceil((slot.width + slot.height) / 14))
                Rectangle {
                    required property int index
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

        Text {
            id: name
            anchors { top: parent.top; left: parent.left; right: parent.right
                      topMargin: 12; leftMargin: 8; rightMargin: 8 }
            text: root.label
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            color: root.held ? root.tint : root.labelTint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel; letterSpacing: 1.2 }
            Behavior on color { ColorAnimation { duration: Theme.easeTouch } }
            opacity: root.staleLabel ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }
        }

        // ── The square itself ───────────────────────────────────────────
        // EVERYTHING THAT ASSERTS A VALUE IS IN HERE, and the well and the
        // label are not — the same split that hides a stale control by what
        // it HOLDS rather than what it IS, so a row of them can still be
        // told apart.
        Item {
            id: state
            objectName: "toggleValue"       // so a test can find what is hidden
            anchors { top: name.bottom; left: parent.left; right: parent.right
                      bottom: parent.bottom; topMargin: 10
                      leftMargin: 9; rightMargin: 9; bottomMargin: 12 }
            opacity: root.staleValues ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }

            // THE FILL IS THE STATE. `engaged` reads as the SECOND option
            // being current — matching `matrixMute`'s own rule, where the
            // interesting state (muted, mono ON, KEEP MINE) is the one that
            // washes in, and the resting one stays quiet.
            //
            // NAMED, not inline: a QML `border` group crosses to Python as a
            // `QQuickPen` and cannot be read, so `edgeWidth`/`edgeColour` are
            // what a test actually has — the same fix `MatrixCell.qml`'s own
            // `edgeWidth`/`edgeColour` exists for.
            Rectangle {
                id: face
                objectName: "toggleFace"
                anchors.fill: parent
                radius: Theme.radius
                readonly property bool engaged: root.index === 1
                readonly property int edgeWidth: face.engaged ? 2 : 1
                readonly property color edgeColour:
                    root.unnamed ? Theme.fade(Theme.ink, 0.16) : root.accent
                // OPAQUE AT REST, via `Theme.washed` — see
                // docs/TRAPS_SURFACE.md "Theme.pressed() returns an OPAQUE
                // colour".
                color: Theme.pressed(
                    root.unnamed ? Theme.well
                  : face.engaged ? Theme.washed(root.accent, 0.34)
                                 : Theme.washed(root.accent, 0.14),
                    tap.pressed)
                border { width: face.edgeWidth; color: face.edgeColour }
                Behavior on color { ColorAnimation { duration: Theme.easeTouch } }
            }

            Text {
                objectName: "toggleUnnamed"
                // TWO REASONS TO HIDE THIS, and they are different statements
                // — the same distinction `ScaleSelect.scaleUnnamed` draws.
                // Stale: we do not know yet, so the reading goes and comes
                // back ~1.4s later. Unnamed: we KNOW, and this square has no
                // name for it. `state.opacity` already fades the whole square
                // for the first, but a test reads `visible` as a property and
                // not as composited pixels, so it has to be said here too.
                visible: root.unnamed && !root.staleValues
                anchors.centerIn: parent
                width: parent.width - 12
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                text: root.value + " · NOT ON THIS SCALE"
                color: Theme.ink
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 0.8 }
            }

            Text {
                objectName: "toggleLabel"
                visible: !root.unnamed
                anchors.centerIn: parent
                width: parent.width - 12
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                text: root.current ? root.current.label.toUpperCase() : ""
                color: Theme.ink
                font { family: Theme.faceValue; pixelSize: Theme.sizeLabel + 1
                       weight: Font.DemiBold }
            }
        }
    }

    // ── Touch ────────────────────────────────────────────────────────────
    // One tap, one commit — there is nothing to drag between two options.
    TapHandler {
        id: tap
        onTapped: root.toggle()
    }

    held: tap.pressed
}
