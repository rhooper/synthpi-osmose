// FormulaMacroPicker.qml — a macro ADDRESS, picked, never stepped to.
//
// §6 of docs/superpowers/specs/archive/2026-08-09-formula-value-editor-redesign-
// design.md: `x_macro`/`y_macro`/`z_macro`/`w_scale_macro`/`blend_macro`
// stopped being `"count"` fields walked ±1/±10 through 90 addresses (the
// design's own worst "before" case — macro 46 from "none" was eleven taps
// with no shortcut) and became `"macro"` kind, opening this. Three tiers:
//
//   NONE       one swatch, the field's own rest state — ABSENT from
//              `entries` for the zero-based ids (`w_scale_macro`/
//              `blend_macro`), whose raw 0 already names macro i.
//   KNOB       the six physical front-panel macros, roman numerals, always
//              fully visible with no scrolling — the row a player reaches
//              for first should cost one tap, not a scroll-then-tap.
//   INTERNAL   the extended macros 7-90, a scrolling grid — WITH 46 AND 88
//              NOT IN THE MODEL AT ALL (§6a): their CC pair MSB is
//              literally CC 117, the DSP ping, and a picker that OFFERS
//              them invites a player into the trap `router.py`'s outbound
//              refusal keeps this codebase's own writes out of. The
//              exclusion lives in `patch_points._macro_choices` — this
//              component draws what it is given and never re-derives the
//              list, so there is no second copy to drift.
//
// EVERYTHING HERE IS IN THE PICKER'S OWN 1-BASED NUMBERING (`entries[].
// value`, `current`) — `macro_label`'s space, 0 none / 1..6 / 7..90. The
// zero-based ids' raw +1/-1 translation is `Matrix.writeFormulaField`'s own
// write boundary and `patch_points._macro_shown`'s read boundary; it never
// reaches QML.
//
// A FIXED `Grid` WITH A COMPUTED COLUMN COUNT, never a `Flow` — "the Pi
// measures text differently from the Mac" (CLAUDE.md's own layout trap),
// the same reasoning `FormulaChoices.qml` states. This component only ever
// DRAWS; the caller commits from `onPicked`, exactly as `FormulaChoices`'
// own `onChosen` contract keeps it reusable.
import QtQuick
import Osmose

Item {
    id: root

    //: `[{value, label, tier}, ...]` — `patch_points._macro_choices`' own
    //: shape, display numbering, 46/88 already absent.
    property var entries: []
    //: The current value in the SAME numbering (`entry.shown`), -1 for none.
    property int current: -1
    property color hue: Theme.coral

    signal picked(int value)
    //: The INTERNAL header's "WHY" line was tapped — the 46/88 CC 117
    //: story. A SIGNAL, not a `Matrix.beginHelp` call, for the same reason
    //: `picked` is one: this component only ever DRAWS, and the caller
    //: decides what a tap means, which is what keeps it reusable.
    signal whyTapped()

    readonly property var noneEntries:
        root.entries.filter((e) => e.tier === "none")
    readonly property var knobEntries:
        root.entries.filter((e) => e.tier === "knob")
    readonly property var internalEntries:
        root.entries.filter((e) => e.tier === "internal")

    // ONE swatch, three tiers — the delegate is shared so the objectName
    // below is declared exactly once in this file (`test_no_name_is_
    // declared_twice_in_the_qml`'s own rule), and so the three Repeaters
    // cannot drift apart the first time a size changes.
    Component {
        id: swatchDelegate

        Rectangle {
            id: swatch
            objectName: "formulaMacroSwatch"
            required property var modelData
            readonly property bool current:
                root.current === swatch.modelData.value
            width: swatch.modelData.tier === "none" ? 96 : 64
            height: 34
            radius: 3
            color: Theme.pressed(
                swatch.current ? Theme.washed(root.hue, 0.22) : Theme.chassis,
                swatchTap.pressed)
            border { width: swatch.current ? 2 : 1
                     color: swatch.current ? root.hue : Theme.wellEdge }

            Text {
                anchors.centerIn: parent
                text: swatch.modelData.label
                color: swatch.current ? Theme.ink : Theme.inkDim
                font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
            }

            TapHandler {
                id: swatchTap
                onTapped: root.picked(swatch.modelData.value)
            }
        }
    }

    Column {
        id: fixedTiers
        anchors { left: parent.left; right: parent.right; top: parent.top }
        spacing: 6

        // ── NONE — collapses away entirely for the zero-based ids, which
        // have no rest state to offer, rather than showing a swatch whose
        // tap the model would refuse.
        Row {
            visible: root.noneEntries.length > 0
            height: visible ? 34 : 0
            spacing: 4

            Repeater {
                model: root.noneEntries
                delegate: swatchDelegate
            }
        }

        Text {
            text: "KNOB"
            color: Theme.inkFaint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                   letterSpacing: 1.2; weight: Font.DemiBold }
        }

        Row {
            spacing: 4

            Repeater {
                model: root.knobEntries
                delegate: swatchDelegate
            }
        }

        // ── The INTERNAL header, and the seam's own question made a door ─
        //
        // 46 and 88 are ABSENT from the grid below (`_macro_choices`, §6a),
        // and a list with two silent gaps invites exactly one question — so
        // the caption that states the fact is now TAPPABLE, opening the
        // help view on #macro-46-88, the CC 117 collision story (the
        // context-help access design's context 2). The seam stays stated
        // where it is made; the WHY is 28px tall, the finger floor.
        Row {
            spacing: 10

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "INTERNAL · 7–90"
                color: Theme.inkFaint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 1.2; weight: Font.DemiBold }
            }

            Rectangle {
                objectName: "formulaMacroWhy"
                anchors.verticalCenter: parent.verticalCenter
                width: whyText.implicitWidth + 16
                height: 28
                radius: 3
                color: Theme.pressed(Theme.chassis, whyTap.pressed)
                border { width: 1; color: Theme.wellEdge }

                Text {
                    id: whyText
                    anchors.centerIn: parent
                    text: "46 + 88 NOT OFFERED — CC 117 · WHY"
                    color: Theme.inkDim
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 1.2 }
                }

                TapHandler {
                    id: whyTap
                    onTapped: root.whyTapped()
                }
            }
        }
    }

    Flickable {
        id: internalFlick
        anchors { left: parent.left; right: parent.right
                  top: fixedTiers.bottom; topMargin: 6; bottom: parent.bottom }
        contentWidth: width
        contentHeight: internalGrid.height
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: Flickable.StopAtBounds
        clip: true

        Grid {
            id: internalGrid
            width: internalFlick.width
            columns: Math.max(1, Math.floor((width + 4) / 68))
            columnSpacing: 4
            rowSpacing: 4

            Repeater {
                model: root.internalEntries
                delegate: swatchDelegate
            }
        }
    }

    ScrollHint {
        anchors { right: internalFlick.right
                  top: internalFlick.top; bottom: internalFlick.bottom }
        target: internalFlick
    }
}
