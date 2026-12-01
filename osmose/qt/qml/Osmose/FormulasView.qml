// FormulasView.qml — all forty-four formulas, browsable, and the one place
// on this panel a formula can be WRITTEN.
//
// REDESIGNED 2026-08-07 (docs/superpowers/specs/archive/2026-08-06-formula-editor-
// design.md's own scope, built against the mockup at
// docs/superpowers/specs/ — the chip rail moved to the LEFT edge as two
// vertical bank grids, the detail PAGINATED into three taller pages
// (SHAPE / AXES / MACROS), and a STRUCTURE BAR — four dots and an operator,
// not a row of text — sits above them, persistent across all three. Part of
// the SAME redesign that put the matrix editor into its own top-level
// window (`MatrixWindow.qml`), which is what actually bought this file the
// room to make rows taller in the first place: this view's own content did
// not change in KIND, only in LAYOUT.
//
// THE READ IS THE SAME MECHANISM, ONLY THE DOOR IS NEW. Tapping a chip is
// `Matrix.browseFormula`, which asks through the identical `ccFormSel`
// cursor + `configToMidi` path the FORMULA button uses (`formulaRequested`
// -> `Engine.request_formula`).
//
// THE WRITE IS THE POKE THE PROBE MEASURED — one `ccStream 19`, one
// `sData(id, value)` pair, `probe_formula.py` F4 — reached only through
// `Matrix.writeFormulaField`/`stepFormulaField`, which refuse unless the
// held read matches the browsed formula, and `Engine.write_formula` behind
// them refuses again. Every DECODED field is editable (`Matrix.formulaFields`
// is the gate's own list) — this file only changes WHICH PAGE a field's row
// appears on, never which fields exist or how a write reaches the wire.
//
// THE STANDALONE `FormulaFace` IS NO LONGER EMBEDDED HERE, and that is a
// deliberate DROP rather than a fork: every field it drew read-only
// (operator, W's drive chain, the axes, blend) now has its own EDITABLE row
// on one of the three pages, and the structure bar draws the same "what
// feeds this formula" picture spatially instead of in a paragraph. Nothing
// about `FormulaFace.qml` itself changed — the grid's own FORMULA button,
// the value picker's long-press peek and the MODULES drill-in all still
// embed it exactly as before, read-only, and this file simply stopped
// being its fourth embedder.
//
// THE STATUS FOOTER, PERSISTENT ACROSS ALL THREE PAGES — unchanged in
// substance from the one-page version, only moved to a dedicated band so
// paging never hides it:
//   the IN-USE warning     bound to `Matrix.formulaBrowse.inUse`, so it stays
//                          up for as long as the face describes an in-use
//                          formula — a one-shot confirm could be forgotten
//                          between edits (design §5.4). It WARNS and never
//                          refuses: the owner's explicit §1.2 decision.
//
// THE WRITE STATUS AND THE RECALL NOTE (design §5.5/§5.6) WERE REMOVED FROM
// THIS PAGE 2026-08-09, the owner's own call: two more persistent lines cost
// vertical space this page does not have to spare. `Matrix.formulaWriteNote`/
// `formulaWriteState`/`formulaEverWritten` and the engine's own honest
// "sent — the Osmose acknowledges nothing" note text are UNCHANGED — the
// model still records what became of a write, exactly as `Device.dspLoad`
// stayed when ITS bar left the header (CLAUDE.md's own "THE DSP LOAD BAR"
// entry) — only this page's DISPLAY of it is gone. Nothing else on this
// panel shows it either, so the fact is currently unobserved on screen, not
// merely moved.
//
// EDITING A FIELD TAKES OVER THE ROWS AREA, 2026-08-09 (docs/superpowers/
// specs/2026-08-09-formula-value-editor-redesign-design.md §4) — the inline
// unfold is GONE. Tapping any row replaces the field LIST with that field's
// own editor at the full detail width: a header band naming the field and
// its current reading (ringed in the formula's own hue), ONE `‹ BACK` way
// out (the matrix window's own 2026-08-09 one-way-out lesson), and beneath
// it the editor the field's KIND selects — the same "one occupant, the
// whole rectangle" swap `Matrix.picking` already makes of the grid:
//
//   choice   `FormulaChoices`, unchanged in kind, at 866px instead of one
//            428px column, labels englishified through
//            `patch_points.FORMULA_VALUE_ENGLISH` (§5).
//   macro    `FormulaMacroPicker` — NONE / KNOB 1-6 / INTERNAL 7-90, with
//            macros 46/88 REMOVED from the grid entirely (§6/§6a) — never
//            the old ±1/±10 walk through 90 addresses.
//   knob     `KnobDial`, w_height only — the one continuous magnitude
//            (§7). The drag is a stream of `Matrix.stepFormulaField`
//            deltas: the write path is unchanged, only the gesture is.
//   count    `FormulaSteps` (±1/±10) — down to the one field that really
//            is a small number, the W delay tap (0..3).
//
// A tapped value COMMITS AND RETURNS (choice/macro), the same "commit
// closes on the way out" rule `Matrix.setValue` keeps on the grid; BACK
// returns with nothing committed. The step chips' own granularity argument
// is unchanged where they remain: each tap is one poke, which is exactly
// the granularity the write path is measured at.
//
// WHICH FIELD GOES ON WHICH PAGE is `SHAPE_KEYS`/`AXES_KEYS`/`MACROS_KEYS`
// below — a REGROUPING of `Matrix.formulaFields`' existing sixteen possible
// keys, never a second data source. `MACROS` deliberately repeats
// `x_macro`/`y_macro`/`z_macro` from `AXES`: the design's own point is that
// the SAME three ids answer two different questions — "what does this axis
// do" (structural, AXES) and "what macros touch this formula" (relational,
// MACROS) — and a reader asking the second should not have to hold the
// first page's layout in their head to find the answer.
//
// EACH FIELD KEEPS ITS OWN ROW, never merged into a denser one — the
// mockup's own SHAPE page folds W's shape, its delay-tap/sg-shape accessory
// and its multiplier into one line of prose ("wDelay  tap 3 · x0.75"); this
// keeps them as separate, independently tappable rows instead. Three
// distinct stream-19 ids cannot share one edit affordance without a second,
// denser interaction this pass does not build — correctness of what can be
// tapped and written over matching the mockup's row count exactly.
//
// ...AND SCALED TO 70%, LATER THE SAME DAY (docs/superpowers/specs/
// 2026-08-07-matrix-window-declutter-design.md §9, a different design
// pass from the pagination above): the "turned 90°" restructuring earlier
// the same day carried the rail's own width and column count over
// unchanged when it moved to the left edge — only its ORIENTATION
// changed — so this design's 70% scale ended up applying mechanically to
// numbers already in place here. See the rail, field-row and value-text
// comments below for the actual before/after figures. The identity badge
// (30x30) and the page tabs were already at this design's own target
// sizes going in — nothing there needed to move.

import QtQuick
import Osmose

Item {
    id: view

    // Which field is being EDITED — one at a time, the same one-occupant
    // discipline the grid's own rectangle keeps. Since 2026-08-09 a
    // non-empty key means the rows area is TAKEN OVER by that field's own
    // editor (see the file header), not an inline unfold — the property
    // keeps its name and its meaning (`render_ui.py --formula-field` sets
    // it exactly as a real tap does); only what opening it DRAWS changed.
    property string editingKey: ""
    // 0 SHAPE, 1 AXES, 2 MACROS.
    property int page: 0

    readonly property var browse: Matrix.formulaBrowse
    readonly property color hue:
        Theme.formulaColour(view.browse.selector, true)
    // THE SAME STALENESS GUARD `FormulaFace.qml` MAKES — `ccFormSel` is a
    // cursor, so the last block to arrive is only sometimes the one this
    // view is browsing. `Matrix.formulaFields` already refuses to list
    // anything unless the two agree (`_formula_editable()`), so a non-empty
    // list IS "known" — restated here as its own name because the
    // structure bar and the page tabs need the same fact and "the field
    // list happens to be non-empty" would be a strange thing for either to
    // say out loud.
    readonly property bool known: Matrix.formulaFields.length > 0

    readonly property var pageNames: ["SHAPE", "AXES", "MACROS"]
    readonly property var pageKeys: [
        ["operator", "w_shape", "w_shape_accessory", "w_negative",
         "w_multiplier", "w_height", "w_scale", "blend"],
        ["x_macro", "x_multiplier", "y_macro", "y_multiplier",
         "z_macro", "z_multiplier"],
        ["x_macro", "y_macro", "z_macro", "w_scale_macro", "blend_macro"],
    ]
    readonly property var pageFields: {
        const wanted = view.pageKeys[view.page]
        const all = Matrix.formulaFields
        const out = []
        for (const key of wanted) {
            const found = all.find((f) => f.key === key)
            if (found) out.push(found)
        }
        return out
    }

    // TWO COLUMNS, 2026-08-09 — `chunkPairs(count)` turns a field count
    // into `[[0,1],[2,3],...]`, a trailing single-index array if `count`
    // is odd. `pageFieldPairs` chunks `pageFields` — already the
    // PRESENT-ONLY list, so every index it yields is guaranteed visible.
    // `macroPairs` chunks the raw, UNFILTERED `pageKeys[2]` instead (never
    // `pageFields`, since MACROS is its own regrouping of the SAME five
    // keys) — a pair can therefore name a gated-out key, which is exactly
    // why the pair `Row` itself carries an `anyVisible` guard alongside
    // each field's own `visible: entry !== null`.
    function chunkPairs(count) {
        const out = []
        for (let i = 0; i < count; i += 2)
            out.push(i + 1 < count ? [i, i + 1] : [i])
        return out
    }
    readonly property var pageFieldPairs: view.chunkPairs(view.pageFields.length)
    readonly property var macroPairs: view.chunkPairs(view.pageKeys[2].length)

    // WHICH DESTINATION A MACRO ROW NAMES, for the MACROS page's own
    // "drives Axis X" / "scales W" / "sets Blend" wording — a presentation
    // fact about how this page reframes the axis/W-scale/blend fields it
    // shares with SHAPE/AXES, not a second copy of what they hold.
    readonly property var macroDestinations: ({
        "x_macro": {"verb": "drives", "noun": "Axis X", "multiplier": "x_multiplier"},
        "y_macro": {"verb": "drives", "noun": "Axis Y", "multiplier": "y_multiplier"},
        "z_macro": {"verb": "drives", "noun": "Axis Z", "multiplier": "z_multiplier"},
        "w_scale_macro": {"verb": "scales", "noun": "W", "multiplier": ""},
        "blend_macro": {"verb": "sets", "noun": "Blend", "multiplier": ""},
    })

    function fieldByKey(key) {
        return Matrix.formulaFields.find((f) => f.key === key) || null
    }

    // The edited field's own entry, re-read whenever the block moves —
    // `fieldByKey` reads `Matrix.formulaFields`, so this binding follows
    // `formulaBrowseChanged` for free. Null when nothing is being edited,
    // AND when the key names a field the block's own gating dropped
    // (`w_scale_macro` under a non-macro `w_scale`, say) — in which case
    // the takeover below simply is not up, and the list shows instead.
    readonly property var editingEntry:
        view.editingKey === "" ? null : view.fieldByKey(view.editingKey)
    readonly property bool takeover: view.known && view.editingEntry !== null

    // ── The structure bar's own four axis nodes — W, X, Y and Z, each
    // "on" (lit, in the formula's hue) when it actually contributes, and
    // each carrying its OWN leading joiner (`Matrix.formula.
    // structure_joiners`, read off `FORMULA_OPERATOR_EXPRESSIONS` rather
    // than a second table — see `patch_points._structure_joiners`; W's own
    // is `""`, since nothing precedes it). Empty while nothing is `known`,
    // so a `Repeater` over this draws no dots at all rather than four dark,
    // meaningless ones.
    //
    // ONE HOMOGENEOUS REPEATER, DELIBERATELY, over exactly these four and
    // nothing else — BLEND is a fixed trailing element outside it, drawn
    // separately below. An earlier draft folded the three operator glyphs
    // and BLEND into this SAME list (eight entries for four real dots,
    // `visible` toggling the dot `Rectangle` rather than its existing at
    // all) — every entry then unconditionally instantiated that Rectangle,
    // so `probe.find_all` counted eight where only four were real, AND a
    // second draft that gave the dot a CONDITIONAL `objectName` traded that
    // bug for another: `tests/test_probe.py`'s own QML scanner treats
    // `objectName` as a plain string literal (`DECLARATION`'s own comment:
    // one indirection is allowed, for `cloudName`, and this was not that).
    // A single `Repeater` over ONLY the entries that are real dots is what
    // keeps the dot's OWN `objectName` a scannable literal declared exactly
    // once in this file (a second, illustrative mention of that same
    // string anywhere else — even in a comment — is what
    // `test_no_name_is_declared_twice_in_the_qml` itself would then flag,
    // which is why this paragraph names it only by description), while
    // still drawing exactly as many dots as there are real axis nodes —
    // the `REPEATED`, not `WELL_KNOWN`, discipline every other
    // multi-instance name here already follows.
    readonly property var structureAxisNodes: {
        if (!view.known) return []
        const axes = Matrix.formula.axes
        const joiners = Matrix.formula.structure_joiners.length === 3
            ? Matrix.formula.structure_joiners : ["+", "+", "+"]
        return [
            {"label": "W", "on": Matrix.formula.w_contributes, "joiner": ""},
            {"label": axes[0] ? axes[0].axis : "X",
             "on": axes[0] ? axes[0].macro > 0 : false, "joiner": joiners[0]},
            {"label": axes[1] ? axes[1].axis : "Y",
             "on": axes[1] ? axes[1].macro > 0 : false, "joiner": joiners[1]},
            {"label": axes[2] ? axes[2].axis : "Z",
             "on": axes[2] ? axes[2].macro > 0 : false, "joiner": joiners[2]},
        ]
    }

    // ── 1. The rail — all forty-four, two vertical bank grids ────────────
    //
    // 380px, EIGHT columns of ~44px chips — grown from 236px/six columns
    // 2026-08-07 (docs/superpowers/specs/archive/2026-08-07-matrix-window-
    // declutter-design.md's own §9): the freed horizontal space is what the
    // detail's own 56 -> 40px row shrink below buys back, spent here rather
    // than left idle, so each 22-chip bank drops from four chip-rows to
    // three. `Matrix.formulaList` is bank order (A..V then A'..V' — the
    // drift test against `value_palette()` pins this), so a straight 22/22
    // split is the two banks.
    Column {
        id: rail
        objectName: "formulaRail"
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
        width: 380
        spacing: 10

        readonly property int chipColumns: 8
        readonly property int chipGap: 3
        readonly property real chipSize:
            (width - (chipColumns - 1) * chipGap) / chipColumns

        Repeater {
            model: [
                {"label": "FORMULA", "entries": Matrix.formulaList.slice(0, 22)},
                {"label": "FORMULA ′", "entries": Matrix.formulaList.slice(22, 44)},
            ]

            Column {
                id: bank
                required property var modelData
                width: rail.width
                spacing: 4

                Text {
                    width: bank.width
                    horizontalAlignment: Text.AlignRight
                    text: bank.modelData.label
                    color: Theme.inkFaint
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 1.2; weight: Font.DemiBold }
                }

                Grid {
                    columns: rail.chipColumns
                    columnSpacing: rail.chipGap
                    rowSpacing: rail.chipGap

                    Repeater {
                        model: bank.modelData.entries

                        Rectangle {
                            id: chip
                            objectName: "formulaChip"
                            required property var modelData
                            readonly property bool current:
                                view.browse.selector === chip.modelData.selector
                            readonly property color own:
                                Theme.formulaColour(chip.modelData.selector, true)

                            width: rail.chipSize
                            height: rail.chipSize
                            radius: 3
                            // THE FILL SAYS "the loaded patch uses this
                            // one" — the same fact the in-use warning
                            // states in words.
                            color: Theme.pressed(
                                chip.modelData.used
                                    ? Theme.fade(chip.own, 0.30) : Theme.chassis,
                                chipTap.pressed)
                            border { width: chip.current ? 2 : 1
                                     color: chip.current
                                            ? chip.own : Theme.wellEdge }

                            Text {
                                anchors.centerIn: parent
                                text: chip.modelData.brief
                                color: chip.current || chip.modelData.used
                                       ? Theme.ink : Theme.inkDim
                                font { family: Theme.faceLabel
                                       pixelSize: Theme.sizeMicro + 1
                                       weight: chip.current ? Font.DemiBold
                                                            : Font.Normal }
                            }

                            TapHandler {
                                id: chipTap
                                onTapped: {
                                    view.editingKey = ""
                                    view.page = 0
                                    Matrix.browseFormula(chip.modelData.selector)
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // ── The empty state — nothing browsed yet ─────────────────────────────
    Text {
        visible: view.browse.selector === 0
        anchors { left: rail.right; leftMargin: 18; right: parent.right
                  top: parent.top; topMargin: 12 }
        text: "TAP A FORMULA TO READ IT — the whole configuration, about 1.4s"
        wrapMode: Text.WrapAtWordBoundaryOrAnywhere
        color: Theme.inkFaint
        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
               letterSpacing: 1.2 }
    }

    // ── 2. The detail — identity, pagination, the structure bar, the
    // page's own rows ─────────────────────────────────────────────────────
    Column {
        id: detail
        objectName: "formulaDetail"
        visible: view.browse.selector > 0
        anchors { left: rail.right; leftMargin: 18; right: parent.right
                  top: parent.top; bottom: footer.top; bottomMargin: 6 }
        spacing: 8

        // ── 2a. Identity + page tabs ──────────────────────────────────
        Item {
            id: detailHead
            width: detail.width
            height: 34

            Row {
                id: identity
                anchors { left: parent.left; verticalCenter: parent.verticalCenter }
                spacing: 10

                Rectangle {
                    objectName: "formulaLetterBadge"
                    width: 30; height: 30; radius: Theme.radius
                    anchors.verticalCenter: parent.verticalCenter
                    color: view.hue

                    Text {
                        anchors.centerIn: parent
                        text: view.browse.brief
                        color: Theme.chassis
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                               weight: Font.Black }
                    }
                }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: view.known
                          ? Matrix.formula.operator
                            + (Matrix.formula.operator_expression
                               ? "  —  " + Matrix.formula.operator_expression : "")
                          : (Matrix.formula.reading ? "reading…" : "")
                    color: Theme.inkDim
                    font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
                }
            }

            Row {
                id: pageTabs
                objectName: "formulaPageTabs"
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                spacing: 6

                Repeater {
                    model: view.pageNames

                    Rectangle {
                        id: tab
                        objectName: "formulaPageTab"
                        required property int index
                        required property string modelData
                        readonly property bool active: view.page === tab.index
                        width: 76; height: 30; radius: 3
                        color: Theme.pressed(
                            tab.active ? Theme.washed(Theme.pageColour("points"), 0.16)
                                       : Theme.chassis,
                            tabTap.pressed)
                        border { width: tab.active ? 2 : 1
                                 color: tab.active ? Theme.pageColour("points")
                                                    : Theme.wellEdge }

                        Text {
                            anchors.centerIn: parent
                            text: tab.modelData
                            color: tab.active ? Theme.ink : Theme.inkDim
                            font { family: Theme.faceLabel
                                   pixelSize: Theme.sizeMicro + 1
                                   letterSpacing: 1.0
                                   weight: tab.active ? Font.DemiBold : Font.Normal }
                        }

                        TapHandler {
                            id: tabTap
                            onTapped: { view.editingKey = ""; view.page = tab.index }
                        }
                    }
                }
            }
        }

        // ── 2b. The structure bar — W+X+Y+Z into BLEND, spatially ───────
        //
        // FOUR STATIC NODES, an interleaved operator glyph between each,
        // and a fixed trailing arrow+BLEND — see `structureAxisNodes`'s own
        // header for why this is not a `Repeater` over a mixed list. Every
        // node repeats the identical dot+label markup; kept inline four
        // times, rather than factored into a shared component, so the
        // (short) list of `objectName`s this file declares stays a plain
        // grep rather than needing a second file opened to find them.
        Row {
            id: structureBar
            objectName: "formulaStructureBar"
            visible: view.known
            width: detail.width
            height: 22
            spacing: 6

            Repeater {
                model: view.structureAxisNodes

                Row {
                    id: node
                    required property var modelData
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 5

                    Text {
                        visible: node.modelData.joiner !== ""
                        anchors.verticalCenter: parent.verticalCenter
                        text: node.modelData.joiner
                        color: Theme.inkFaint
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                               weight: Font.Bold }
                    }
                    Rectangle {
                        objectName: "formulaStructureDot"
                        width: 12; height: 12; radius: 6
                        anchors.verticalCenter: parent.verticalCenter
                        color: node.modelData.on ? view.hue : "transparent"
                        border { width: 1.5
                                 color: node.modelData.on
                                        ? view.hue : Theme.wellEdge }
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: node.modelData.label
                        color: node.modelData.on ? Theme.ink : Theme.inkFaint
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                               weight: Font.DemiBold }
                    }
                }
            }

            // ── BLEND — always lit, in the SAME formula hue as the four
            // axis nodes (the 2026-08-06 coherence fix this design carries
            // forward: no second "selected" colour competing with it). A
            // fixed trailing element, OUTSIDE the Repeater above — its own
            // dot carries no `objectName`: it never answers a "does this
            // contribute" question the way the other four do, so it is
            // never something a test needs to find by that name.
            Row {
                visible: view.known
                anchors.verticalCenter: parent.verticalCenter
                spacing: 5

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "→"
                    color: Theme.inkFaint
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
                }
                Rectangle {
                    width: 12; height: 12; radius: 6
                    anchors.verticalCenter: parent.verticalCenter
                    color: view.hue
                    border { width: 1.5; color: view.hue }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "BLEND"
                    color: Theme.ink
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                           weight: Font.DemiBold }
                }
            }
        }

        // ── 2c. The rows — the page's own fields ─────────────────────────
        Text {
            visible: view.browse.selector > 0 && !view.known
            width: detail.width
            text: Matrix.formula.reading ? "reading…"
                                         : "not read — tap the formula to ask"
            color: Theme.inkFaint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
        }

        // AN `Item` WRAPPER, NOT A BARE `Flickable`, as this Column's own
        // child — `ScrollHint` below needs to be `fieldsFlick`'s TRUE
        // sibling (Qt anchors refuse a target that is not a parent or a
        // sibling), and `detail` being a `Column` refuses BOTH `fill` on
        // `fieldsFlick` and `top`/`bottom` on `ScrollHint` if either sat
        // directly inside it — see `Column`'s own two-line warning either
        // draft of this hit.
        Item {
            id: rowsWrap
            width: detail.width
            height: detail.height - detailHead.height - structureBar.height
                    - 16

            Flickable {
            id: fieldsFlick
            objectName: "formulaRowsArea"
            // The LIST hides while a field's editor holds the rectangle —
            // a swap, never an overlay, so everything under it is disabled
            // by its own invisibility (the modal trap's cheapest answer).
            visible: view.known && !view.takeover
            anchors.fill: parent
            contentWidth: width
            contentHeight: fieldsColumn.height
            flickableDirection: Flickable.VerticalFlick
            boundsBehavior: Flickable.StopAtBounds
            clip: true

            Column {
                id: fieldsColumn
                width: fieldsFlick.width
                spacing: 6

                // TWO COLUMNS, 2026-08-09, by observation: "it looks like
                // we could fit 2 columns of formula parameters." Every row
                // was already label-left/value-right inside the FULL
                // 866px width while using well under half of it — pairing
                // CONSECUTIVE fields onto one visual row halves the row
                // count on every page (SHAPE 7-8 -> 4, AXES 6 -> 3, MACROS
                // 3-5 -> 2-3), which for AXES also happens to put each
                // axis's own MACRO beside its own MULTIPLIER — the field
                // order was already grouped that way, just never drawn
                // that way. `Theme.gap` (9px) is the gutter between
                // columns — the project's own existing "layout gutter"
                // constant, not a fresh number.
                readonly property int columnGap: Theme.gap
                readonly property int columnWidth:
                    Math.floor((fieldsColumn.width - fieldsColumn.columnGap) / 2)

                // SHAPE and AXES — a taller version of the one-page
                // editor's own row: label left, value right, tap unfolds
                // choice chips or ±1/±10 step chips. `view.pageFieldPairs`
                // chunks `view.pageFields` into consecutive index pairs —
                // `[[0,1],[2,3],...]`, a trailing single-index array if
                // the page's own field count is odd.
                Repeater {
                    model: view.page < 2 ? view.pageFieldPairs : []

                    Row {
                        id: fieldPairRow
                        required property var modelData
                        width: fieldsColumn.width
                        spacing: fieldsColumn.columnGap

                        Repeater {
                            model: fieldPairRow.modelData

                            Column {
                                id: fieldBlock
                                required property int modelData
                                readonly property var entry: view.pageFields[fieldBlock.modelData]
                                readonly property bool editing:
                                    view.editingKey === entry.key
                                width: fieldsColumn.columnWidth
                                spacing: 4

                                Rectangle {
                                    objectName: "formulaFieldRow"
                                    width: fieldBlock.width
                                    // 40, DOWN FROM 56, 2026-08-07 — the same
                                    // declutter that grew the rail: SHAPE's own
                                    // eight rows go from ~4.4 visible idle to ~6.
                                    height: 40
                                    radius: Theme.radius
                                    color: Theme.pressed(
                                        fieldBlock.editing
                                            ? Theme.washed(view.hue, 0.12)
                                            : Theme.well,
                                        rowTap.pressed)
                                    border { width: 1
                                             color: fieldBlock.editing
                                                    ? view.hue : Theme.wellEdge }

                                    Text {
                                        anchors { left: parent.left; leftMargin: 16
                                                  verticalCenter: parent.verticalCenter }
                                        text: fieldBlock.entry.label.toUpperCase()
                                        color: Theme.inkDim
                                        font { family: Theme.faceLabel
                                               pixelSize: Theme.sizeLabel
                                               letterSpacing: 0.6 }
                                    }

                                    Text {
                                        anchors { right: parent.right; rightMargin: 16
                                                  verticalCenter: parent.verticalCenter }
                                        text: fieldBlock.entry.known
                                              ? fieldBlock.entry.reading : "—"
                                        color: fieldBlock.entry.known
                                               ? Theme.ink : Theme.inkFaint
                                        // `sizeLabel` (17px), down from `sizeValue -
                                        // 8` (22px) — the design's own "value type
                                        // 22 -> 17px" at the 40px row height above.
                                        font { family: Theme.faceValue
                                               pixelSize: Theme.sizeLabel }
                                    }

                                    TapHandler {
                                        id: rowTap
                                        onTapped: view.editingKey =
                                            fieldBlock.editing ? "" : fieldBlock.entry.key
                                    }
                                }
                            }
                        }
                    }
                }

                // MACROS — the SAME fields as X/Y/Z's own AXES rows plus
                // W's scale and blend's own, reframed by RELATIONSHIP
                // ("what macros touch this formula") rather than by
                // STRUCTURE. A macro badge in the app's own `macro`
                // category hue stands in for the formula-letter chip, so
                // the page reads as answering a different question at a
                // glance. `view.macroPairs` chunks the raw `pageKeys[2]`
                // (never `formulaFields` itself, since these five keys are
                // a REGROUPING) into consecutive index pairs the same way
                // SHAPE/AXES does — before per-row gating is known, which
                // is why the pair `Row` ALSO needs its own `anyVisible`:
                // a pair whose BOTH keys are gated out this formula must
                // collapse to zero height, not leave an empty gap the
                // Column above would otherwise stack a spacing-gap around.
                Repeater {
                    model: view.page === 2 ? view.macroPairs : []

                    Row {
                        id: macroPairRow
                        required property var modelData
                        width: fieldsColumn.width
                        spacing: fieldsColumn.columnGap
                        readonly property bool anyVisible: {
                            for (const i of macroPairRow.modelData)
                                if (view.fieldByKey(view.pageKeys[2][i]) !== null)
                                    return true
                            return false
                        }
                        visible: macroPairRow.anyVisible
                        height: macroPairRow.anyVisible ? implicitHeight : 0

                        Repeater {
                            model: macroPairRow.modelData

                            Column {
                                id: macroBlock
                                required property int modelData
                                readonly property string key:
                                    view.pageKeys[2][macroBlock.modelData]
                                readonly property var entry: view.fieldByKey(macroBlock.key)
                                readonly property var dest:
                                    view.macroDestinations[macroBlock.key]
                                readonly property bool editing:
                                    view.editingKey === macroBlock.key
                                // `x_macro`/`y_macro`/`z_macro` are 1-based —
                                // 0 genuinely means "no macro" (`macro_label(0)
                                // === "none"`). `w_scale_macro`/`blend_macro` are
                                // ZERO-based instead (MEASURED, `patch_points.
                                // _formula_macro`'s own comment) — raw 0 there
                                // names macro i, a REAL assignment — and either
                                // row is only ever IN `Matrix.formulaFields` at
                                // all while its own gating id already says the
                                // macro reading applies (`formula_fields`'s own
                                // gate), so its mere PRESENCE already means driven.
                                readonly property bool driven:
                                    macroBlock.entry !== null && macroBlock.entry.known
                                    && (macroBlock.key === "w_scale_macro"
                                        || macroBlock.key === "blend_macro"
                                        || macroBlock.entry.value > 0)
                                width: fieldsColumn.columnWidth
                                spacing: 4
                                visible: macroBlock.entry !== null

                                Rectangle {
                                    objectName: "formulaMacroRow"
                                    width: macroBlock.width
                                    // Matches `formulaFieldRow`'s own 40, so SHAPE/
                                    // AXES and MACROS read at the same density.
                                    height: 40
                                    radius: Theme.radius
                                    color: Theme.pressed(
                                        macroBlock.editing
                                            ? Theme.washed(view.hue, 0.12) : Theme.well,
                                        macroRowTap.pressed)
                                    border { width: 1
                                             color: macroBlock.editing
                                                    ? view.hue : Theme.wellEdge }

                                    Row {
                                        anchors { left: parent.left; leftMargin: 16
                                                  verticalCenter: parent.verticalCenter }
                                        spacing: 14

                                        Rectangle {
                                            objectName: "formulaMacroBadge"
                                            width: 52; height: 28; radius: 3
                                            anchors.verticalCenter: parent.verticalCenter
                                            // The SAME zero-based exception
                                            // `macroBlock.driven` states, restated:
                                            // a bare `value <= 0` would badge
                                            // `w_scale_macro`/`blend_macro`'s own
                                            // macro i (raw 0) as "none".
                                            readonly property bool none:
                                                macroBlock.entry === null
                                                || !macroBlock.entry.known
                                                || !macroBlock.driven
                                            color: none ? "transparent"
                                                        : Theme.washed(
                                                              Theme.categoryColour(
                                                                  "macro", true, false), 0.28)
                                            border { width: 1
                                                     color: none
                                                            ? Theme.wellEdge
                                                            : Theme.categoryColour(
                                                                  "macro", true, false) }

                                            Text {
                                                anchors.centerIn: parent
                                                text: macroBlock.entry !== null
                                                      && macroBlock.entry.known
                                                      ? macroBlock.entry.reading : "—"
                                                color: parent.none ? Theme.inkFaint : Theme.ink
                                                font { family: Theme.faceValue
                                                          pixelSize: Theme.sizeMicro + 1
                                                       weight: Font.DemiBold }
                                            }
                                        }

                                        Text {
                                            anchors.verticalCenter: parent.verticalCenter
                                            text: macroBlock.driven
                                                  ? macroBlock.dest.verb + "  "
                                                    + macroBlock.dest.noun
                                                  : "no macro on  " + macroBlock.dest.noun
                                            color: macroBlock.driven ? Theme.ink : Theme.inkFaint
                                            font { family: Theme.faceLabel
                                                   pixelSize: Theme.sizeLabel }
                                        }
                                    }

                                    TapHandler {
                                        id: macroRowTap
                                        onTapped: view.editingKey =
                                            macroBlock.editing ? "" : macroBlock.key
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

            ScrollHint {
                // `fieldsFlick`'s TRUE sibling now — both live inside
                // `rowsWrap`, a plain `Item` and not a `Column`, which is
                // what lets THIS carry `top`/`bottom` and `fieldsFlick`
                // above carry `anchors.fill` at all.
                anchors { right: fieldsFlick.right
                          top: fieldsFlick.top; bottom: fieldsFlick.bottom }
                target: fieldsFlick
                visible: view.known && !view.takeover
            }

            // ── 2d. The takeover — ONE field's own editor, the whole
            // rows rectangle (file header; design §4). Always instantiated
            // and visibility-gated (the probe registry's exactly-once walk
            // runs against a resting tree), with the KIND-specific body in
            // a Loader so a KnobDial exists only while w_height is
            // actually being edited.
            Item {
                id: editorPanel
                objectName: "formulaEditorPanel"
                anchors.fill: parent
                visible: view.takeover

                Item {
                    id: editorHead
                    objectName: "formulaEditorHead"
                    width: parent.width
                    height: 40

                    Row {
                        anchors { left: parent.left
                                  verticalCenter: parent.verticalCenter }
                        spacing: 14

                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: view.editingEntry
                                  ? view.editingEntry.label.toUpperCase() : ""
                            color: Theme.inkDim
                            font { family: Theme.faceLabel
                                   pixelSize: Theme.sizeLabel
                                   letterSpacing: 0.6 }
                        }

                        // The CURRENT reading, ringed in the formula's own
                        // hue — the identical "known value, coloured" idiom
                        // `formulaFieldRow` wears, given a whole band.
                        Rectangle {
                            objectName: "formulaEditorReading"
                            anchors.verticalCenter: parent.verticalCenter
                            width: readingText.implicitWidth + 24
                            height: 30
                            radius: 3
                            color: Theme.washed(view.hue, 0.12)
                            border { width: 2; color: view.hue }

                            Text {
                                id: readingText
                                anchors.centerIn: parent
                                text: view.editingEntry
                                      && view.editingEntry.known
                                      ? view.editingEntry.reading : "—"
                                color: Theme.ink
                                font { family: Theme.faceValue
                                       pixelSize: Theme.sizeLabel }
                            }
                        }
                    }

                    // ── "?" — what IS this field ─────────────────────────
                    //
                    // The context-help chip (A1 + T1, docs/superpowers/
                    // specs/2026-08-09-context-help-access-design.md,
                    // contexts 2 and 3), in the lane that already holds
                    // this editor's chrome, beside BACK. A macro field's
                    // question is the TIER one the picker itself poses —
                    // "what is a knob vs an internal?" — so it aims at
                    // #macro-internal; every other field aims at its own
                    // #formula-field-<key>, the key verbatim. Opening help
                    // leaves this editor for the grid's own rectangle, and
                    // CLOSE returns HERE, mid-edit — `Matrix.beginHelp`'s
                    // origin capture, the design's one mechanism change.
                    HelpChip {
                        objectName: "formulaFieldHelpChip"
                        anchors { right: backButton.left; rightMargin: 10
                                  verticalCenter: parent.verticalCenter }
                        side: 32
                        topic: view.editingEntry
                               && view.editingEntry.kind === "macro"
                               ? "#macro-internal"
                               : "#formula-field-" + view.editingKey
                    }

                    // ONE way out, not two competing ones (§4 — the matrix
                    // window's own 2026-08-09 CANCEL lesson). A committed
                    // value also returns, from its own editor below.
                    Rectangle {
                        id: backButton
                        objectName: "formulaEditorBack"
                        anchors { right: parent.right
                                  verticalCenter: parent.verticalCenter }
                        width: 84
                        height: 30
                        radius: 3
                        color: Theme.pressed(Theme.chassis, backTap.pressed)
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
                            id: backTap
                            onTapped: view.editingKey = ""
                        }
                    }
                }

                Loader {
                    id: editorBody
                    anchors { top: editorHead.bottom; topMargin: 10
                              left: parent.left; right: parent.right
                              bottom: parent.bottom }
                    active: view.takeover
                    sourceComponent: {
                        if (!view.takeover) return null
                        const kind = view.editingEntry.kind
                        if (kind === "choice") return choiceEditor
                        if (kind === "macro") return macroEditor
                        if (kind === "knob") return knobEditor
                        return countEditor
                    }
                }
            }
        }
    }

    // ── The takeover's own editor bodies — one Component per field kind.
    // Every binding inside guards on `view.editingEntry` being non-null:
    // clearing `editingKey` re-evaluates them against null in the frame
    // before the Loader tears the item down (the removed spectrogram
    // saver's teardown lesson, one step milder), and a dereference there is a
    // TypeError four times a frame in a live log.
    Component {
        id: choiceEditor

        // The SAME chip grid the inline unfold used (§5 — "genuinely the
        // smallest change in this document"), at the FULL detail width
        // instead of one 428px column; the labels arrive englishified from
        // `_formula_field_choices` with no work here.
        FormulaChoices {
            hue: view.hue
            choices: view.editingEntry ? view.editingEntry.choices : []
            current: view.editingEntry && view.editingEntry.known
                     ? view.editingEntry.value : -1
            onChosen: (value) => {
                Matrix.writeFormulaField(view.editingKey, value)
                view.editingKey = ""
            }
        }
    }

    Component {
        id: macroEditor

        FormulaMacroPicker {
            hue: view.hue
            entries: view.editingEntry ? view.editingEntry.choices : []
            // `shown`, never `value` — the picker reasons in its own
            // 1-based numbering and the zero-based ids' +1 stays in
            // Python (`patch_points._macro_shown`).
            current: view.editingEntry && view.editingEntry.known
                     ? view.editingEntry.shown : -1
            onPicked: (value) => {
                Matrix.writeFormulaField(view.editingKey, value)
                view.editingKey = ""
            }
            // The picker's own WHY line — the 46/88 CC 117 story, in the
            // help view. `editingKey` is deliberately NOT cleared: help
            // remembers this editor as its origin and CLOSE returns here,
            // mid-choice.
            onWhyTapped: Matrix.beginHelp("#macro-46-88")
        }
    }

    Component {
        id: knobEditor

        // §7 — w_height, the one genuinely continuous field. The DIAL is
        // the stock `KnobDial`, unchanged in its own drawing; the WRITE is
        // the same `stepFormulaField` the ±1/±10 buttons used, fed by the
        // drag instead: `moved(v)` reports the dial's own new absolute
        // value, and `v - entry.value` is exactly the delta that makes the
        // model's `current + delta` land on `v` — correct whether or not
        // the block has echoed the previous poke back yet, because both
        // sides read the SAME current value.
        Item {
            KnobDial {
                objectName: "formulaHeightKnob"
                anchors.horizontalCenter: parent.horizontalCenter
                width: Theme.slotWidth
                height: Math.min(190, parent.height)
                label: view.editingEntry
                       ? view.editingEntry.label.toUpperCase() : ""
                lo: view.editingEntry ? view.editingEntry.lo : 0
                hi: view.editingEntry ? view.editingEntry.hi : 127
                // The MAGNITUDE, `value / 100` at two decimals — the same
                // reading `_formula_field_reading` gives the row; the sign
                // is W SIGN's own separate field (§7). `to` is derived off
                // the field's own ceiling, so 1.27 is stated once, in the
                // table.
                display: ({ from: 0,
                            to: (view.editingEntry
                                 ? view.editingEntry.hi : 127) / 100,
                            decimals: 2 })
                unused: !(view.editingEntry && view.editingEntry.known)
                // Seeded ONCE — the dial owns the value for the length of
                // the edit (its own drag assigns it), and the Loader
                // rebuilds this instance on every open, so a fresh entry
                // is read each time the takeover comes up.
                Component.onCompleted:
                    value = view.editingEntry && view.editingEntry.known
                            ? view.editingEntry.value : 0
                onMoved: (v) => {
                    if (view.editingEntry && view.editingEntry.known)
                        Matrix.stepFormulaField(view.editingKey,
                                                v - view.editingEntry.value)
                }
            }
        }
    }

    Component {
        id: countEditor

        // Down to the ONE field that really is a small number — the W
        // delay tap, 0..3 (`formula_fields`' own wDelay rewrite).
        Item {
            FormulaSteps {
                anchors.horizontalCenter: parent.horizontalCenter
                stepsEnabled: view.editingEntry !== null
                              && view.editingEntry.known
                onStepped: (delta) =>
                    Matrix.stepFormulaField(view.editingKey, delta)
            }
        }
    }

    // ── 3. The in-use warning — WHICH cells are actually using this
    // formula, persistent across every page. The "this formula is in
    // use..." sentence above it, and the write status/recall note that
    // used to follow it, are all gone (2026-08-09, the owner's own call —
    // see the file header) — one bright-red line naming the cells is what
    // is left, bottom-justified with a 1px gap.
    //
    // A PLAIN `Item` WRAPPER, NOT A BARE `Text` — a `Text`'s own `height`
    // bound to ITS OWN `implicitHeight` is a binding loop the moment
    // `elide` is set (eliding depends on the box height, and the box
    // height was just made to depend on the eliding), caught live rather
    // than reasoned out. `anchors.fill` on the inner Text turned out to
    // carry the SAME loop one level up (it sets the Text's `height` to
    // match the wrapper's, which the wrapper's own `height` was in turn
    // computed from) — so the wrapper's height is a FIXED 16px (one
    // `sizeMicro`, 12px, line) rather than derived from the Text at all.
    // Collapsing it to 0 when not in use is what keeps `detail`'s own
    // `bottom: footer.top` anchor from losing a full line's height to an
    // invisible warning on every formula that ISN'T in use — the common
    // case — and `isVisible()` on a QQuickItem already reflects ancestor
    // visibility, so the inner Text needs no `visible` binding of its own.
    Item {
        id: footer
        visible: view.browse.inUse
        height: visible ? 16 : 0
        anchors { left: rail.right; leftMargin: 18; right: parent.right
                  bottom: parent.bottom; bottomMargin: 1 }

        Text {
            id: warningText
            objectName: "formulaInUseWarning"
            anchors { left: parent.left; right: parent.right
                      verticalCenter: parent.verticalCenter }
            text: "used by  " + view.browse.usedBy.join("    ")
            elide: Text.ElideRight
            color: Theme.alert
            font { family: Theme.faceValue; pixelSize: Theme.sizeMicro }
        }
    }
}
