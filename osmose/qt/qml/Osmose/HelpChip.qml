// HelpChip.qml — a "?" chip beside its noun, opening the help view AIMED.
//
// The context-help access design's A1 affordance (docs/superpowers/specs/
// 2026-08-09-context-help-access-design.md): the ADD "+" chip's own grammar
// — a glyph is legible exactly when it sits beside the thing it explains —
// at 36px in the point band (level with FORMULA and MUTE) and 32px in the
// formula editor's own header lane, never under the 28px finger minimum the
// 2026-08-09 touch pass made a floor.
//
// ONE component for every context so the sizes and the topic plumbing
// cannot drift apart: the use site sets `topic` (a wiki-anchor id, or the
// model-derived pair `Matrix.selectedHelpTopic`) and `side`, and the tap is
// always the same `Matrix.beginHelp(topic)` — the EXISTING help occupant,
// aimed, never a popover or a second help system (T2, mocked and rejected
// in the same design). An id nothing answers to is refused loudly by the
// model, not silently here.
import QtQuick
import Osmose

Rectangle {
    id: chip

    //: The anchor id(s) this chip aims at — space-separated, `beginHelp`'s
    //: own contract. Empty falls back to a page-scope open, which is never
    //: what a chip beside a noun should do — set it.
    property string topic: ""
    //: `size` would shadow nothing today, but `side` says what it is: one
    //: edge of a square.
    property int side: 36

    width: side
    height: side
    radius: Theme.radius
    color: Theme.pressed(Theme.chassis, chipTap.pressed)
    border { width: 1; color: Theme.wellEdge }

    Text {
        anchors.centerIn: parent
        text: "?"
        color: Theme.inkDim
        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
               weight: Font.DemiBold }
    }

    TapHandler {
        id: chipTap
        onTapped: Matrix.beginHelp(chip.topic)
    }
}
