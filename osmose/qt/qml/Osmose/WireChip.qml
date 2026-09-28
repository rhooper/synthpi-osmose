// WireChip.qml — one filter on the INFO view's WIRE pane.
//
// A CYCLE, NOT A CHECKBOX, and that is a space decision made honestly. The pane
// is 462px wide and the filters are four: direction, port, channel and kind.
// Four dropdowns do not fit, and four checkbox groups fit even less — so each
// chip carries the NAME OF THE STATE IT IS IN and a tap advances it. The strip
// then reads as a sentence about what is on screen, which is what a filtered
// live view most needs to say: `IN OUT · ALL PORTS · CH ALL · NO BULK`.
//
// FIXED WIDTH, sized for its own longest label. A chip that resized as it
// cycled would make the whole strip reflow under the finger that tapped it, and
// a label is at most nine characters here (`ALL PORTS`) so the cost is a few
// pixels of air on the shorter states.
//
// 30px TALL, which is the 28px finger minimum plus two. The pane cannot pay for
// the 36px the matrix band's chips get and this is not a control anybody holds.

import QtQuick
import Osmose

Rectangle {
    id: root

    property string label: ""
    //: Lit when this chip is NARROWING something. The resting state of every
    //: filter here is "showing everything", so lit means "there is traffic you
    //: are not looking at" — which is the fact worth marking.
    property bool engaged: false

    signal tapped()

    height: 30
    radius: Theme.radius

    // OPAQUE AT REST, via `Theme.washed` — see docs/TRAPS_SURFACE.md
    // "Theme.pressed() returns an OPAQUE colour".
    color: Theme.pressed(engaged ? Theme.washed(Theme.coral, 0.22)
                                 : Theme.chassis, tap.pressed)
    // NAMED — see docs/TRAPS_SURFACE.md "A `border` group crosses to Python
    // as a `QQuickPen` and cannot be read".
    readonly property color mark: engaged ? Theme.coral : Theme.wellEdge
    border { width: root.engaged ? 2 : 1; color: root.mark }

    Text {
        anchors.centerIn: parent
        text: root.label
        color: root.engaged ? Theme.ink : Theme.inkDim
        font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
               letterSpacing: 1.2
               weight: root.engaged ? Font.DemiBold : Font.Normal }
    }

    TapHandler {
        id: tap
        onTapped: root.tapped()
    }
}
