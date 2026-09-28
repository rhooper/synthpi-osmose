// FormulaChoices.qml — a named vocabulary, one chip per value, the current
// one marked. Factored out of `FormulasView.qml`'s own one-page field
// editor 2026-08-07 so the SHAPE/AXES pages' identical unfold-a-row-of-
// chips interaction has one implementation rather than two copies drifting
// apart the first time either page's needs change.
//
// A FIXED `Grid` with a COMPUTED COLUMN COUNT, never a `Flow` — "the Pi
// measures text differently from the Mac" (CLAUDE.md's own layout trap).
// This component only ever DRAWS; it never calls `Matrix.writeFormulaField`
// itself; the caller does, from `onChosen`, so this stays reusable for
// anything that is a named vocabulary and not specifically a formula field.
import QtQuick
import Osmose

Column {
    id: root

    property var choices: []
    property int current: -1
    property color hue: Theme.coral

    signal chosen(int value)

    height: visible ? grid.implicitHeight : 0

    Grid {
        id: grid
        width: root.width
        // ~210px chips, FLEXED to fill the row exactly — the 2026-08-09
        // takeover gives this grid the whole 866px detail width (design
        // §4's own budget: "(866 − margins) / 4 comfortably clears the
        // 122px FormulaChoices already uses"), and the fixed 118px chip it
        // wore in the 428px inline column elided every englishified
        // operator expression at that width. Four columns at full width,
        // never fewer chips-per-label than before at any width.
        columns: Math.max(1, Math.floor((root.width + 4) / 214))
        columnSpacing: 4
        rowSpacing: 4
        readonly property real chipWidth:
            (width - (columns - 1) * columnSpacing) / columns

        Repeater {
            model: root.choices

            Rectangle {
                id: choiceChip
                objectName: "formulaChoiceChip"
                required property var modelData
                readonly property bool current: root.current === choiceChip.modelData.value
                width: grid.chipWidth
                height: 34
                radius: 3
                color: Theme.pressed(
                    choiceChip.current ? Theme.washed(root.hue, 0.22) : Theme.chassis,
                    choiceTap.pressed)
                border { width: choiceChip.current ? 2 : 1
                         color: choiceChip.current ? root.hue : Theme.wellEdge }

                Text {
                    anchors { left: parent.left; leftMargin: 8
                              right: parent.right; rightMargin: 8
                              verticalCenter: parent.verticalCenter }
                    text: choiceChip.modelData.label
                    elide: Text.ElideRight
                    color: choiceChip.current ? Theme.ink : Theme.inkDim
                    font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
                }

                TapHandler {
                    id: choiceTap
                    onTapped: root.chosen(choiceChip.modelData.value)
                }
            }
        }
    }
}
