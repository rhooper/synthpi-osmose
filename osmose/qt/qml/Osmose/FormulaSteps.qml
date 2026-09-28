// FormulaSteps.qml — ±1/±10, the step interaction every COUNT field on the
// FORMULAS editor shares. Factored out of `FormulasView.qml` 2026-08-07,
// the same move `FormulaChoices.qml` makes for the CHOICE fields: the
// SHAPE/AXES pages' own field rows and the MACROS page's macro-badge rows
// are visually different but step identically, and this is now the one
// place that interaction is built.
//
// EACH TAP IS ONE POKE, and the model (`Matrix.stepFormulaField`) clamps
// and drops a step that lands where the field already is — this component
// has no opinion about bounds; it only reports which button was pressed.
import QtQuick
import Osmose

Row {
    id: root

    // `stepsEnabled`, NOT `enabled` — `Item` already declares that one, and
    // redeclaring it here silently makes TWO (CLAUDE.md's own QML trap:
    // "A derived type that REDECLARES a base property has two of them").
    property bool stepsEnabled: true
    signal stepped(int delta)

    height: visible ? 34 : 0
    spacing: 4

    Repeater {
        model: [-10, -1, 1, 10]

        Rectangle {
            id: stepChip
            objectName: "formulaStepChip"
            required property var modelData
            width: 64
            height: 34
            radius: 3
            enabled: root.stepsEnabled
            opacity: enabled ? 1 : 0.35
            color: Theme.pressed(Theme.chassis, stepTap.pressed)
            border { width: 1; color: Theme.wellEdge }

            Text {
                anchors.centerIn: parent
                text: (stepChip.modelData > 0 ? "+" : "") + stepChip.modelData
                color: Theme.inkDim
                font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
            }

            TapHandler {
                id: stepTap
                onTapped: root.stepped(stepChip.modelData)
            }
        }
    }
}
