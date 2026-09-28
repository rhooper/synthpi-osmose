// MatrixConfigBand.qml — the EaganMatrix's own configuration, seven columns
// of ~72 named stream-20 ids, grouped by what each value concerns.
//
// CONFIG, one of `MatrixPage.qml`'s nav-band occupants beside GRID, FORMULAS
// and (gated) MODULES — re-homed here 2026-08-06 off `InfoView.qml`'s own
// CONFIG tab, the second time this content has moved house. The data path is
// unchanged, `CurrentPreset.matrixView`/`CurrentPreset.patch.matrixColumns`,
// the same `core/matrix_view.py` packing `InfoView` read, and
// `DetailCaption`/`DetailRow` are the identical delegates PRESET still uses
// there. See `matrix_view.COLUMN_HEIGHT`'s own comment for the budget.
//
// Answers what the machine is SET TO, where the grid answers what it is
// WIRED like and PRESET (still on `InfoView`) answers what this sound DOES.
//
// ── ...AND TWO OF ITS GROUPS OPEN AN EDITOR, 2026-08-09 ────────────────────
//
// OSCILLATORS & FILTERS and ROWS, SHAPES & TIME — `matrix_view.
// EDITABLE_GROUPS`, whose blocks arrive marked `editable` and wear
// `DetailCaption`'s own `leads` chevron, the panel's one idiom for "this
// goes somewhere" — AND, 2026-08-10, a wash+border across the whole block
// too (see `blockWrapper`'s own comment below): the chevron alone was hard
// to notice, the owner's own words, so the whole ~100px+ target now reads
// as a distinct area rather than relying on one small glyph. Tapping the
// BLOCK (never a 20px row: the packer's row height is 8px under the 28px
// finger minimum the touch-sensitivity pass just re-affirmed) swaps the
// columns for a takeover — `FormulasView.qml`'s own editingKey idiom,
// QML-side state — holding the 24 ids as 40px field rows, each opening the
// SAME `FormulaChoices`/`FormulaSteps` editors the FORMULAS takeover uses.
//
// THE WRITE PATH BEHIND THIS EDITOR WENT LIVE 2026-08-09.
// `config_fields.CONFIG_WRITES_VERIFIED` flipped True on a clean
// `scripts/probe_config_params.py` run against the real Osmose
// (design doc §2.1) — `Engine.write_config_field` still checks the
// constant first, but a commit now reaches the wire rather than refusing.
// `idOscFilOpt1..5` stays refused on its own separate per-type vocabulary
// check regardless of this constant.

import QtQuick
import Osmose

Item {
    id: root

    // Mirrors `matrix_view.BLOCK_GAP` — `tests/test_design.py` checks this
    // literal against that constant, the same discipline it already applied
    // to `InfoView.sectionGap` before this content moved.
    readonly property int sectionGap: 6

    readonly property int columns: CurrentPreset.matrixView.columns
    readonly property var matrixView:
        CurrentPreset.patch.matrixColumns !== undefined
        ? CurrentPreset.patch.matrixColumns : []

    // ── The editor takeover — QML-side state, `FormulasView.editingKey`'s
    // own discipline. `editing` is the takeover itself; `editingId` is
    // which field's editor is open inside it, -1 for the field list.
    property bool editing: false
    property int editingId: -1

    // Read ONCE per change, not once per row: `configFields` rebuilds its
    // list on every read, and twenty-one delegates each asking would
    // rebuild it twenty-one times per update.
    readonly property var fields: Matrix.configFields

    // Every dereference below guards on null: `visible: false` does not
    // stop QML evaluating an item's own bindings (the MACROS row's own
    // live-on-the-Pi lesson), and clearing `editingId` re-evaluates them
    // in the frame before the Loader tears its item down.
    readonly property var editingEntry: {
        if (root.editingId < 0) return null
        for (var i = 0; i < root.fields.length; i++)
            if (root.fields[i].pokeId === root.editingId)
                return root.fields[i]
        return null
    }
    readonly property color editHue:
        editingEntry ? Theme.paletteColour(editingEntry.hue) : Theme.coral

    // Leaving CONFIG for another occupant — or closing the matrix window —
    // must never leave a half-open editor to resume into: the matrix
    // window's own 2026-08-09 stepped-back-close lesson, applied here.
    onVisibleChanged: if (!visible) { editing = false; editingId = -1 }
    readonly property bool windowOpen: ViewState.matrixWindowOpen
    onWindowOpenChanged: if (!windowOpen) { editing = false; editingId = -1 }

    // Consecutive-index groups over the field list — `FormulasView.qml`'s
    // own `chunkPairs`, generalized to a group SIZE rather than a fixed
    // pair: this editor's own field list is three columns wide (2026-08-10
    // — the owner's own observation, "the config will fit that way"),
    // where FORMULAS stays two at its own, narrower, detail width.
    function chunkGroups(count, size) {
        var groups = []
        for (var i = 0; i < count; i += size) {
            var group = []
            for (var j = i; j < Math.min(i + size, count); j++) group.push(j)
            groups.push(group)
        }
        return groups
    }

    readonly property int fieldColumns: 3

    // The packer pre-allocates `columns` slots but only fills as many as
    // the capture needs, and `_pack`'s own left-to-right, no-gap invariant
    // (`test_columns_are_filled_left_to_right_with_no_gap_before_the_end`)
    // means any empty ones are always TRAILING. Dividing the band's width
    // by the full `columns` count reserved real screen space for columns
    // that were never going to draw anything — a real capture with only
    // six groups' worth of content ("SURFACE"/"VOICING" … "ROWS, SHAPES &
    // TIME"/"OPTIONS") left a whole 1/7 of the band dead on the right,
    // while the six real columns sat needlessly narrow ("Sg Typ1"
    // truncating to "Sg…"). `usedColumns` counts what will ACTUALLY be
    // visible; `columnWidth()` divides by that instead, so a dump with
    // fewer groups gets WIDER columns, not a wider margin.
    readonly property int usedColumns: {
        var n = 0
        for (var i = 0; i < matrixView.length; i++) {
            if (matrixView[i].length > 0) n++
        }
        return Math.max(n, 1)
    }

    function columnWidth() {
        return (width - Theme.gap * (usedColumns - 1)) / usedColumns
    }

    Repeater {
        model: root.matrixView

        Rectangle {
            id: matrixColumn
            required property int index
            readonly property var blocks: root.matrixView[index]
            // The packer fills left to right and never leaves a gap, so
            // this can only hide a TRAILING column — a capture that came
            // back nearly empty, where seven bare wells would say the band
            // was broken rather than that the dump was. The takeover hides
            // the whole rank: it IS the band while it is up.
            visible: !root.editing && blocks.length > 0
            x: index * (root.columnWidth() + Theme.gap)
            width: root.columnWidth()
            anchors { top: parent.top; bottom: parent.bottom }
            color: Theme.chassis
            radius: Theme.radius
            clip: true

            Column {
                id: matrixStack
                anchors { left: parent.left; right: parent.right
                          top: parent.top; margins: 6 }
                spacing: 0

                Repeater {
                    model: matrixColumn.blocks

                    // A plain Item wrapper, not the Column itself, because
                    // an editable group's own BACKGROUND wash has to sit
                    // BEHIND the caption and rows without joining their
                    // vertical flow — a Column positions every child it has,
                    // background included, which would insert it as an
                    // extra "row" rather than paint under the existing ones.
                    // `objectName`/`groupEditable`/`hue` moved here from the
                    // Column below, unchanged in name and meaning, so
                    // `tests/test_config_editor.py`'s own `_named_all(...,
                    // "matrixConfigGroup")` walk needed no change.
                    Item {
                        id: blockWrapper
                        objectName: "matrixConfigGroup"
                        required property int index
                        readonly property var entry: matrixColumn.blocks[index]
                        // Each group owns a palette slot, decided in Python
                        // by its position in the table there — so a group is
                        // the same colour whatever a given dump happened to
                        // report, which is the only way the colour can mean
                        // the group rather than the capture.
                        readonly property color hue:
                            Theme.paletteColour(entry.hue)
                        // Marked in Python (`matrix_view.EDITABLE_GROUPS`,
                        // carried through a split), never by comparing
                        // caption strings here — a QML string literal is a
                        // second vocabulary that falls out of step with the
                        // first (the `=== "segmented"` trap).
                        readonly property bool groupEditable:
                            entry.editable === true
                        width: matrixStack.width
                        height: matrixBlock.height

                        // THE STRONGER HINT, 2026-08-10 — the owner's own
                        // words: "the small > is hard to notice." A single
                        // angle quote at caption size is legible once you
                        // know to look for it and easy to miss otherwise;
                        // a wash across the WHOLE ~100px+ block plus a hue
                        // border reads as "this is a different kind of
                        // area" at a glance, the way `configEditorReading`'s
                        // own wash+border pill already does for "this is
                        // the value in hand" one level in. `leads` STAYS on
                        // the caption too — the two marks agree rather than
                        // one replacing the other.
                        Rectangle {
                            visible: blockWrapper.groupEditable
                            anchors.fill: parent
                            anchors.margins: -4
                            radius: Theme.radius
                            color: Theme.washed(blockWrapper.hue,
                                                groupTap.pressed ? 0.20 : 0.12)
                            border { width: 1; color: blockWrapper.hue }
                        }

                        Column {
                            id: matrixBlock
                            width: parent.width
                            spacing: 0

                            Item {
                                width: 1
                                height: blockWrapper.index === 0
                                        ? 0 : root.sectionGap
                            }

                            DetailCaption {
                                width: matrixBlock.width
                                text: blockWrapper.entry.caption
                                // `leads` is the panel's one "this goes
                                // somewhere" mark; the press-tint is the
                                // reaction a cursorless surface owes any tap.
                                leads: blockWrapper.groupEditable
                                tint: groupTap.pressed ? Theme.ink
                                                       : blockWrapper.hue
                            }

                            Repeater {
                                model: blockWrapper.entry.rows

                                DetailRow {
                                    required property int index
                                    readonly property var entry:
                                        blockWrapper.entry.rows[index]
                                    width: matrixBlock.width
                                    height: 20
                                    label: entry.label
                                    value: entry.value
                                    // A row with nothing to report — the
                                    // note under FORMULA. It is a sentence,
                                    // not a reading, so it is set as one.
                                    dim: entry.dim === true
                                    tint: blockWrapper.hue
                                }
                            }
                        }

                        // The WHOLE block is the target — ~100px+ against
                        // the 28px floor its own 20px rows cannot meet.
                        TapHandler {
                            id: groupTap
                            enabled: blockWrapper.groupEditable
                            onTapped: root.editing = true
                        }
                    }
                }
            }
        }
    }

    // Only reachable when a dump has never arrived: an empty grid of seven
    // blank columns looks like a decode that failed.
    Text {
        anchors.centerIn: parent
        visible: !root.editing && root.matrixView.length === 0
        text: "no dump read yet"
        color: Theme.inkFaint
        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
    }

    // ── The takeover — the 24 editable ids, then one field's own editor.
    // Always instantiated and visibility-gated (the probe registry's
    // exactly-once walk runs against a resting tree), with the KIND-
    // specific body in a Loader, `FormulasView.qml`'s own shape.
    Item {
        id: editorPanel
        objectName: "configEditorPanel"
        anchors.fill: parent
        visible: root.editing

        Item {
            id: editorHead
            objectName: "configEditorHead"
            width: parent.width
            height: 40

            Row {
                anchors { left: parent.left
                          verticalCenter: parent.verticalCenter }
                spacing: 14

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.editingEntry
                          ? root.editingEntry.label.toUpperCase()
                          : "CONFIG — OSCILLATORS & FILTERS · ROWS, SHAPES & TIME"
                    color: Theme.inkDim
                    font { family: Theme.faceLabel
                           pixelSize: Theme.sizeLabel
                           letterSpacing: 0.6 }
                }

                // The CURRENT reading, ringed in the group's own hue — the
                // identical idiom `formulaEditorReading` wears. Redraws by
                // itself when a write lands and the block republishes,
                // because `editingEntry` is derived off `Matrix.
                // configFields`.
                Rectangle {
                    objectName: "configEditorReading"
                    anchors.verticalCenter: parent.verticalCenter
                    visible: root.editingEntry !== null
                    width: configReadingText.implicitWidth + 24
                    height: 30
                    radius: 3
                    color: Theme.washed(root.editHue, 0.12)
                    border { width: 2; color: root.editHue }

                    Text {
                        id: configReadingText
                        anchors.centerIn: parent
                        text: root.editingEntry && root.editingEntry.known
                              ? root.editingEntry.reading : "—"
                        color: Theme.ink
                        font { family: Theme.faceValue
                               pixelSize: Theme.sizeLabel }
                    }
                }
            }

            // ── "?" — what IS this field, or what is CONFIG at all ────────
            //
            // The owner's own words: "add context help to the config
            // editor." Same A1 + T1 chip every other editor context uses
            // (docs/superpowers/specs/archive/2026-08-09-context-help-access-
            // design.md): beside BACK, aimed at the field IN HAND —
            // `#config-field-<pokeId>`, `config_fields.CONFIG_FIELD_HELP`'s
            // own topic — while one is open, or at `#page-config` (already
            // in `PAGE_HELP`, the general "what is the CONFIG stream"
            // orientation topic) while the LIST is up and no one field is
            // the question yet.
            HelpChip {
                objectName: "configEditorHelpChip"
                anchors { right: configBackButton.left; rightMargin: 10
                          verticalCenter: parent.verticalCenter }
                side: 32
                topic: root.editingId >= 0
                       ? "#config-field-" + root.editingId : "#page-config"
            }

            // ONE way out — from a field's editor it returns to the LIST,
            // from the list to the band, nothing committed either way (the
            // matrix window's own 2026-08-09 CANCEL lesson). A committed
            // value also returns, from its own editor below.
            Rectangle {
                id: configBackButton
                objectName: "configEditorBack"
                anchors { right: parent.right
                          verticalCenter: parent.verticalCenter }
                width: 84
                height: 30
                radius: 3
                color: Theme.pressed(Theme.chassis, configBackTap.pressed)
                border { width: 1; color: Theme.wellEdge }

                Text {
                    anchors.centerIn: parent
                    text: "‹ BACK"
                    color: Theme.inkDim
                    font { family: Theme.faceLabel
                           pixelSize: Theme.sizeMicro + 1
                           letterSpacing: 1.0 }
                }

                TapHandler {
                    id: configBackTap
                    onTapped: {
                        if (root.editingId >= 0) root.editingId = -1
                        else root.editing = false
                    }
                }
            }
        }

        // THE GATE, ON SCREEN — persistent at both levels, because every
        // commit made here today is refused by `Engine.write_config_field`
        // and an editor whose taps quietly do nothing would be worse than
        // no editor. Reads `Matrix.configWritesVerified`, the one constant,
        // so this line and the refusal cannot disagree.
        Text {
            id: gateNotice
            objectName: "configEditorNotice"
            visible: !Matrix.configWritesVerified
            anchors { top: editorHead.bottom
                      left: parent.left; right: parent.right }
            height: visible ? 16 : 0
            text: "read-only: config writes are not verified on this "
                  + "hardware — probe_config_params.py must run clean "
                  + "against the real instrument first"
            elide: Text.ElideRight
            color: Theme.alert
            font { family: Theme.faceValue; pixelSize: Theme.sizeMicro }
        }

        // ── The field list — the 24 ids at 40px rows, THREE columns,
        // scrolling. `FormulasView.qml`'s own row idiom, at its own row
        // height, coloured by each field's GROUP hue.
        Flickable {
            id: fieldList
            objectName: "configFieldList"
            visible: root.editing && root.editingId < 0
            anchors { top: gateNotice.bottom; topMargin: 8
                      left: parent.left; right: parent.right
                      bottom: parent.bottom }
            contentHeight: fieldsColumn.implicitHeight
            clip: true

            Column {
                id: fieldsColumn
                width: fieldList.width
                spacing: 4

                readonly property int columnGap: Theme.gap
                readonly property int columnWidth:
                    Math.floor((fieldsColumn.width
                                - columnGap * (root.fieldColumns - 1))
                               / root.fieldColumns)

                Repeater {
                    model: root.editing
                           ? root.chunkGroups(root.fields.length,
                                              root.fieldColumns) : []

                    Row {
                        id: fieldPairRow
                        required property var modelData
                        width: fieldsColumn.width
                        spacing: fieldsColumn.columnGap

                        Repeater {
                            model: fieldPairRow.modelData

                            Rectangle {
                                id: fieldRow
                                objectName: "configFieldRow"
                                required property int modelData
                                readonly property var entry:
                                    root.fields[fieldRow.modelData]
                                readonly property color hue: entry
                                    ? Theme.paletteColour(entry.hue)
                                    : Theme.inkDim
                                width: fieldsColumn.columnWidth
                                height: 40
                                radius: Theme.radius
                                color: Theme.pressed(Theme.well,
                                                     fieldRowTap.pressed)
                                border { width: 1; color: Theme.wellEdge }

                                Rectangle {
                                    // The group's own hue down the leading
                                    // edge — `DetailRow.marked`'s idiom, so
                                    // the list still says which group a
                                    // field came from.
                                    anchors { left: parent.left; leftMargin: 4
                                              top: parent.top; topMargin: 6
                                              bottom: parent.bottom
                                              bottomMargin: 6 }
                                    width: 2
                                    radius: 1
                                    color: fieldRow.hue
                                }

                                Text {
                                    anchors { left: parent.left; leftMargin: 16
                                              verticalCenter: parent.verticalCenter }
                                    text: fieldRow.entry
                                          ? fieldRow.entry.label.toUpperCase() : ""
                                    color: Theme.inkDim
                                    font { family: Theme.faceLabel
                                           pixelSize: Theme.sizeLabel
                                           letterSpacing: 0.6 }
                                }

                                Text {
                                    anchors { right: parent.right; rightMargin: 16
                                              verticalCenter: parent.verticalCenter }
                                    text: fieldRow.entry && fieldRow.entry.known
                                          ? fieldRow.entry.reading : "—"
                                    color: fieldRow.entry && fieldRow.entry.known
                                           ? Theme.ink : Theme.inkFaint
                                    font { family: Theme.faceValue
                                           pixelSize: Theme.sizeLabel }
                                }

                                TapHandler {
                                    id: fieldRowTap
                                    onTapped: if (fieldRow.entry)
                                        root.editingId = fieldRow.entry.pokeId
                                }
                            }
                        }
                    }
                }
            }
        }

        ScrollHint {
            anchors { right: fieldList.right
                      top: fieldList.top; bottom: fieldList.bottom }
            target: fieldList
            visible: fieldList.visible
        }

        // ── One field's own editor — the SAME components the FORMULAS
        // takeover loads, chosen by kind. A commit returns to the LIST
        // (the grid picker's own commit-closes rule, one level shallower);
        // a step keeps the editor open, exactly as FormulaSteps does there.
        Loader {
            id: fieldEditor
            anchors { top: gateNotice.bottom; topMargin: 10
                      left: parent.left; right: parent.right
                      bottom: parent.bottom }
            active: root.editing && root.editingEntry !== null
            sourceComponent: {
                if (!root.editing || root.editingEntry === null) return null
                return root.editingEntry.kind === "choice"
                       ? configChoiceEditor : configCountEditor
            }
        }
    }

    Component {
        id: configChoiceEditor

        FormulaChoices {
            hue: root.editHue
            choices: root.editingEntry ? root.editingEntry.choices : []
            current: root.editingEntry && root.editingEntry.known
                     ? root.editingEntry.value : -1
            onChosen: (value) => {
                Matrix.writeConfigField(root.editingId, value)
                root.editingId = -1
            }
        }
    }

    Component {
        id: configCountEditor

        Item {
            FormulaSteps {
                anchors.horizontalCenter: parent.horizontalCenter
                stepsEnabled: root.editingEntry !== null
                              && root.editingEntry.known
                onStepped: (delta) =>
                    Matrix.stepConfigField(root.editingId, delta)
            }
        }
    }
}
