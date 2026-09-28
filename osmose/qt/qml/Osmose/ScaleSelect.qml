// ScaleSelect.qml — a discrete choice as a labelled scale with a caliper.
//
// Modelled on the labelled range strip across the top of a Sprague Tel-Ohmike:
// every position named on the scale, and a fixed-form indicator bracketing
// whichever one is selected.
//
// The names are rotated 90 degrees, and that is what makes it work. Upright,
// "Short Reverb" needs ~110px and only two fit, so the scale had to slide and
// you could never see the whole range. On their side they need ~20px, so all
// seven fit at once and NOTHING MOVES except the caliper. Reading a vertical
// word costs a little; losing sight of the other six cost more.
//
// The caliper is two lines either side of the selected name, joined over the
// top by an arch whose rise equals the gap between them. No highlight box and
// no pointer — the arch says "this one" and nothing competes with the name.

import QtQuick
import Osmose

Control {
    id: root

    // Everything this form is TOLD is on `Control` — including `moved(int)`,
    // which it used to spell `chosen(int)`. That was the better word for what
    // this control does and the worse one for a contract: it meant the delegate
    // had to know which of the three forms it had loaded, and `Main.qml` grew
    // three call sites that handled this one specially.

    // A quiet line ABOVE the caption, for something that belongs near the
    // control without being part of it. The FX page puts the build version
    // here: it wants to be findable and it wants to be ignorable, and the top
    // of this tile is the only place on the surface that is genuinely both.
    // Empty everywhere else, so no other scale grows a second line.
    property string footnote: ""

    // The one property whose DEFAULT differs: a scale is a routing choice far
    // more often than it is anything else, and the map says so where it is not.
    category: "routing"

    // -1 IS A STATE THIS CONTROL DRAWS, not a lookup that failed. See
    // `Theme.optionIndex`, which is the one rule and is also Python's.
    readonly property int index: Theme.optionIndex(options, value)
    readonly property var current: index >= 0 ? options[index] : null

    // The instrument holds a value no option on this scale names. It is
    // ordinary — 42 of the 133 vendor presets that set CC 9 are in it — and
    // until 2026-08-02 it was drawn as the FIRST OPTION, so a preset with mono
    // engaged showed the caliper bracketing "Off".
    //
    // Not the same thing as `staleValues`, and the difference is the whole
    // reason it is drawn rather than hidden. Stale means *we do not know yet*,
    // so the reading goes and comes back ~1.4s later. This means *we know
    // exactly what it holds and this scale has no name for it* — hiding that
    // would throw away the one fact there is.
    readonly property bool unnamed: options.length > 0 && index < 0

    readonly property color accent:
        (current && current.tint) ? current.tint
                                  : Theme.categoryColour(category, true, provisional)

    implicitWidth: Theme.slotWidth * 2 + Theme.gap
    implicitHeight: 190

    function move(delta) {
        if (!options.length)
            return
        const next = Math.max(0, Math.min(options.length - 1,
                                          (index < 0 ? 0 : index) + delta))
        if (next !== index) {
            root.value = options[next].value
            root.moved(options[next].value)
        }
    }

    Rectangle {
        id: slot
        objectName: "scaleTile"         // so a test can hold the alpha
        anchors.fill: parent
        // Every tap target on this surface reacts, through Theme.pressed — and
        // this one did not, which on a panel with no cursor and no hover meant
        // no confirmation at all that a tap had landed on the scale rather
        // than beside it. It is the largest control on the page and it was
        // the only silent one.
        //
        // THROUGH GLASS, pressed and all — see docs/TRAPS_SURFACE.md
        // "Theme.pressed() returns an OPAQUE colour", the glass exception.
        color: Theme.glass(Theme.pressed(Theme.well, root.held))
        radius: Theme.radius
        clip: true
        Behavior on color { ColorAnimation { duration: Theme.easeTouch } }

        Rectangle {
            width: parent.width; height: 1; color: Theme.wellEdge
            anchors.top: parent.top
        }

        // Everything below is positioned from these, so the arch cannot drift
        // away from the arms it is supposed to join.
        readonly property real armGap: ruler.step
        readonly property real armTop: ruler.y + 2
        readonly property real armBottom: ruler.y + ruler.height - 2

        // THE CALIPER MOVES AS ONE OBJECT, which needs the animation on the
        // POSITION and not on the two arms. It used to sit on each arm's `x`,
        // and the arch reads `armLeft` directly — so on every change the arch
        // jumped to the new option while the arms were still sliding towards
        // it, and for the length of the transition the instrument came apart
        // into an arc and two unrelated ticks. That is the exact fault the
        // ruler was raised to fix, reintroduced in motion rather than in
        // layout, which is why it survived every screenshot: a still frame of
        // a frozen surface never catches it.
        //
        // easeTouch, not easeExternal. This control is DRAGGED — 180ms of
        // OutCubic trailing a finger is indistinguishable from lag, which §7 of
        // the design doc says not to do — and the option labels beside it have
        // always used easeTouch, so the caliper was arriving 90ms after the
        // name it is supposed to be bracketing had already lit.
        readonly property real armTarget:
            ruler.x + ruler.centreOf(root.index < 0 ? 0 : root.index) - armGap / 2
        property real armLeft: armTarget
        Behavior on armLeft {
            NumberAnimation { duration: Theme.easeTouch; easing.type: Easing.OutCubic }
        }

        // ── The scale ────────────────────────────────────────────────────
        Item {
            id: ruler
            anchors { left: parent.left; right: parent.right; leftMargin: 5; rightMargin: 5 }
            // 18 from the top, was 34. The arch used to float clear of the
            // arms with sixteen pixels of nothing between them, so the caliper
            // read as an arc and two unrelated tick marks rather than as one
            // instrument. Raising the ruler brings the arms up to meet it AND
            // lengthens every label by the same sixteen pixels, because a
            // rotated label's LENGTH is this item's height.
            //
            // The 22 at the bottom is the caption's lane and is unchanged.
            y: 18
            height: parent.height - 40

            readonly property real step: width / Math.max(1, root.options.length)
            function centreOf(i) { return step * (i + 0.5) }

            Repeater {
                model: root.options
                Item {
                    required property int index
                    required property var modelData
                    readonly property bool active: index === root.index

                    width: ruler.step
                    height: ruler.height
                    x: ruler.step * index

                    // Rotated about its own centre, so the layout stays a plain
                    // horizontal row and only the glyphs turn.
                    Text {
                        anchors.centerIn: parent
                        width: parent.height - 8
                        horizontalAlignment: Text.AlignHCenter
                        elide: Text.ElideRight
                        rotation: -90
                        text: modelData.label
                        color: active ? Theme.ink : Theme.inkDim
                        opacity: active ? 1.0 : 0.45
                        font {
                            family: Theme.faceLabel
                            // Into the space the taller ruler just freed. The
                            // labels are the content of this control — seven
                            // algorithm names, all of them on screen at once —
                            // and they were sized for a shorter lane.
                            pixelSize: Theme.sizeTab + 2
                            weight: active ? Font.DemiBold : Font.Normal
                        }
                        Behavior on opacity { NumberAnimation { duration: Theme.easeTouch } }
                        Behavior on color { ColorAnimation { duration: Theme.easeTouch } }
                    }
                }
            }
        }

        // ── The caliper ──────────────────────────────────────────────────
        // Wrapped so the three pieces hide as ONE. Fading them separately is
        // the same mistake the animation notes above describe: what the eye
        // reads as a single instrument has to be driven by a single value.
        Item {
            id: caliper
            objectName: "scaleValue"    // so a test can find what is hidden
            anchors.fill: parent
            // TWO REASONS TO PUT THE CALIPER AWAY, and they are different
            // statements. Stale: we do not know yet. Unnamed: we know, and
            // this scale cannot say it — and a caliper is a claim about WHICH
            // option, so drawing one at all would be the lie.
            opacity: (root.staleValues || root.unnamed) ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }
        // No `Behavior` here any more: `slot.armLeft` carries the one animation
        // and all three pieces read it, so they cannot come apart.
        Rectangle {
            x: slot.armLeft
            y: slot.armTop
            width: 2
            height: slot.armBottom - slot.armTop
            color: root.accent
            // No Behavior here. The whole caliper is carried by slot.armLeft,
            // so that an arm and the arch it joins can never be at different
            // points of the same move.
        }

        Rectangle {
            x: slot.armLeft + slot.armGap - 2
            y: slot.armTop
            width: 2
            height: slot.armBottom - slot.armTop
            color: root.accent
        }

        // The arch joining the two arms, rising by the gap between them.
        // Drawn as dots on a circular path rather than with QtQuick.Shapes —
        // one less module that has to exist on the Pi.
        //
        // For a chord c and rise s, radius = (c^2/4 + s^2) / 2s and the centre
        // sits (radius - s) below the chord.
        Item {
            id: arch
            readonly property real chord: slot.armGap
            // The space above the arms is what the arch has to live in; using
            // the gap between them instead put the apex off the top edge.
            readonly property real rise: slot.armTop - 5
            readonly property real radius: (chord * chord / 4 + rise * rise) / (2 * rise)
            readonly property real halfAngle: Math.asin(Math.min(1, (chord / 2) / radius))
            readonly property real cx: slot.armLeft + chord / 2
            readonly property real cy: slot.armTop + radius - rise

            Repeater {
                model: 30
                Rectangle {
                    required property int index
                    readonly property real a:
                        -arch.halfAngle + 2 * arch.halfAngle * (index / 29)
                    width: 2; height: 2; radius: 1
                    color: root.accent
                    x: arch.cx + arch.radius * Math.sin(a) - 1
                    y: arch.cy - arch.radius * Math.cos(a) - 1
                }
            }
        }
        }   // caliper

        // WHAT THE SCALE IS, not where the caliper sits. This used to be a
        // position counter ("6 / 7"), which repeated what the control already
        // shows — every option is on screen and the caliper brackets the
        // selected one — while nothing anywhere named the parameter itself.
        // The counter appears nowhere else, so nothing lost it.
        // ── ...AND WHAT STANDS IN ITS PLACE ──────────────────────────────
        //
        // IN THE ARCH'S OWN LANE, which is free exactly when this is shown —
        // the arch is the top of the caliper and the caliper is gone. The two
        // other candidates are both taken: bottom-left is `AppShell`'s build
        // stamp, drawn OVER this tile and staying there whatever the page is,
        // and bottom-centre is the caption. Top-LEFT is the footnote.
        //
        // The number is the one thing that is certain here, so it is drawn at
        // full ink where every option label has gone dim. It is not a status
        // colour: nothing is wrong with the instrument or with the connection,
        // and `live`/`busy`/`absent` are for being noticed rather than for
        // being read.
        //
        // Hidden while STALE, because then the value is not ours to state
        // either — `staleValues` says we are showing the previous preset's
        // number, and a number captioned "not on this scale" would be a fact
        // asserted about a preset that is no longer loaded.
        Text {
            objectName: "scaleUnnamed"
            visible: root.unnamed && !root.staleValues
            anchors { top: parent.top; horizontalCenter: parent.horizontalCenter
                      topMargin: 3 }
            text: root.value + " · NOT ON THIS SCALE"
            color: Theme.ink
            font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                   letterSpacing: 0.8 }
        }

        Text {
            objectName: "scaleFootnote"
            visible: root.footnote !== ""
            // Top LEFT, not centred: the caliper's arch is centred and the two
            // collided.
            anchors { top: parent.top; left: parent.left
                      topMargin: 3; leftMargin: 6 }
            text: root.footnote
            color: Theme.fade(Theme.ink, 0.5)
            font { family: Theme.faceValue; pixelSize: Theme.sizeMicro - 1 }
        }

        Text {
            anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter
                      bottomMargin: 5 }
            text: root.label
            color: Theme.inkDim
            font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro; letterSpacing: 0.8 }
            // The third of the three, so the contract is honoured by all of
            // them rather than by whichever happened to get it — see the note
            // on `ValueWell`.
            opacity: root.staleLabel ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }
        }
    }

    // ── Touch ────────────────────────────────────────────────────────────
    // HORIZONTAL, tracking the scale one-to-one, where every slider drags
    // vertically. A different axis for a different kind of control — and the
    // reason `RelativeDrag` reports both: the rotation arithmetic is the same
    // either way, and only the consumer knows which component it wants.
    RelativeDrag {
        id: touch
        property int anchorIndex: 0

        onBegan: anchorIndex = root.index < 0 ? 0 : root.index
        onMovedBy: (dx, dy) => {
            if (!root.options.length)
                return
            const steps = Math.round(dx / ruler.step)
            const next = Math.max(0, Math.min(root.options.length - 1,
                                              anchorIndex + steps))
            if (next !== root.index) {
                root.value = root.options[next].value
                root.moved(root.options[next].value)
            }
        }
    }

    // Every position is visible, so tapping one selects it directly.
    TapHandler {
        id: tapper
        onTapped: (point) => {
            const i = Math.floor((point.position.x - ruler.x) / ruler.step)
            if (i >= 0 && i < root.options.length && i !== root.index) {
                root.value = root.options[i].value
                root.moved(root.options[i].value)
            }
        }
    }

    // The drag and the tap are two handlers on one control, and the surface has
    // ONE press rule, so they feed one value rather than each lighting their
    // own part of it.
    held: touch.pressed || tapper.pressed
}
