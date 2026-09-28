// MatrixEditor.qml — what the EaganMatrix is actually wired like.
//
// The patch detail's third view. Its siblings are the CURATED page (what this
// sound does, six columns, chosen) and the CONFIGURATION page (what the machine
// is set to, ~72 stream-20 ids). This is neither: it is the GRID — 17 rows of
// sources against 61 columns of destinations, `ccRow`/`ccCol`/`ccMatVal`, which
// is not in a stream at all and is the only part of a preset that says what the
// synthesis graph IS.
//
// ─── THE PAGE IS THREE BANDS AND THE BUDGET IS EXACT ────────────────────────
//
// REVISED 2026-08-07 (docs/superpowers/specs/archive/2026-08-07-matrix-window-
// declutter-design.md): `MatrixPage.qml`'s own header shrank from 52px to a
// 36px nav band and the mode toggle moved off this file's own top-right
// corner into it, and the SOURCE column header grew 20 -> 28 to give the new
// "+" ADD chip room to clear the finger minimum — the freed 16px and the
// spent 8px net an EXTRA 8px, which is exactly a ninth 28px grid row with
// zero slack (`patch_points.VISIBLE_ROWS` moved 8 -> 9 the same day):
//
//   navigator      28   all 61 columns, and where the window is on them
//   gap             5
//   column header  28   which twelve columns the grid is showing, + ADD
//   the grid      252   9 rows x 28 — see core/patch_points.VISIBLE_ROWS
//   gap             5
//   selected point 42   what is under the cursor, and the ways out
//   ────────────────
//                 360
//
// 360, NOT 324, because `MatrixPage.qml`'s own header shed 16px too (52 ->
// 36) — this file's total height grew by the same 16px its neighbour gave
// up, and all of it plus the header's own +8 landed on the grid.
//
// THE EIGHTH ROW AND THE ONE-LINE BAND ARE THE 2026-08-03 INTERACTION
// REDESIGN: the cell itself opens the value picker now (`Matrix.cellTapped`),
// so STEP and SET VALUE left the band, MUTE compacted to one toggle, and
// VERIFY and HELP moved to the hero row — the row that is never hidden —
// where a dock briefly held them (see the spec's postscript). The 33px the
// band gave up bought the grid a row and the column header its bigger type;
// the band's own 34 → 42 is the modal's reclaimed vertical inset ("remove
// the extra padding on that modal", the same day), spent on 36px buttons
// where 30px ones were scraping the finger minimum. The spec is
// docs/superpowers/specs/archive/2026-08-03-matrix-editor-interaction-design.md.
//
// ─── ...AND THE PICKER TAKES THE WHOLE PANEL ────────────────────────────────
//
// While `Matrix.picking`, the hero row and the navigator go (`MatrixPage`
// collapses the nav band; the navigator collapses here) and the freed height
// goes into the swatches: the palette's rows share the grid's 252 plus the
// navigator's 28+5 plus the nav band's 36 — 321px (36, not the old 52, since
// the 2026-08-07 declutter shrank the band that collapses here too — the
// column header stays at its own 28 throughout picking, unlike the navigator,
// because it is still saying "SET TO"). While choosing
// a value you need a target you can hit, not the view segments or the window
// position — and the band underneath USED TO keep its own CANCEL, which was
// the only way out once the hero's X was gone with the hero. The owner,
// 2026-08-03: "on the value picker, remove the hero and navigator, making
// the tap targets bigger." CANCEL itself is gone as of 2026-08-09 —
// `MatrixWindowChrome.qml`'s own × now steps back one overlay at a time
// instead, so the band no longer needs an exit of its own. See that file's
// header for the reasoning.
//
// THE NAVIGATOR IS 28 AND NOT 26, and the two pixels came out of the gaps
// rather than out of the grid. It is a tap target — the whole strip is one —
// and 26 put it under the finger minimum, which is exactly the fault this file
// already records the activity lane carrying for its entire existence.
//
// 316 AND NOT 400, AND THE FIRST DRAFT GOT IT WRONG THE SAME WAY
// `core/matrix_view.py` RECORDS ITS OWN FIRST DRAFT GETTING IT WRONG: the modal
// is 392 of a 400px panel, and `Modal` insets its body 8 above and 8 below, so
// the content is 376 and this band is 376 - 52 hero - 8 of margins. Budgeted
// against the panel instead, the selected-point band was drawn straight over
// the last row of the grid — which does not fail, it just covers the row it is
// describing.
//
// GREW 275 -> 316 IN 2026-08-03 (three changes together): the 15px
// provenance footer became the INFO view, `Modal.qml`'s own body inset
// tightened (see its header), and the panel grew 382 -> 392. That bought a
// seventh source row and 13px for the selected-point band, which is where
// the value editor went.
//
// Nothing here scrolls and nothing here is a Flickable. A row that does not fit
// is REPORTED — `overflow` — rather than paged to, for the same reason the
// configuration view reports `dropped`: the QML clips, so a row nobody drew is
// a row nothing on screen mentions.
//
// ─── WHAT THE MOCKUP ASKED FOR AND WHAT THIS DOES INSTEAD ───────────────────
//
// The approved draft has the cell detail as a SEPARATE PAGE (`POINT`), reached
// by tapping a cell. It is one band here instead. The panel has the 53px for it
// and a drill-down inside a modal you already reached from another modal is a
// level of navigation with no way back that is visible from the top — where a
// band is simply on screen, next to the thing it describes, with the grid still
// there to tap the next cell in.
//
// The draft's `SHAPE` and `ENGINE` pages are not built. `ENGINE` already exists
// as this modal's CONFIGURATION view; `SHAPE` is the formula stream, which this
// instrument sends only for the one formula `ccFormSel` selected — see
// docs/EAGANMATRIX_FORMULAS.md — so a page of 79 parameters would be a page
// about whichever formula happened to be last.
//
// SINCE 2026-08-05 THE BAND ANSWERS THE PART OF IT WORTH ANSWERING, and it
// answers it WITHOUT that hazard: three of the 79 ids — the X/Y/Z macros, the
// only place the protocol states which macros a preset uses — drawn only where
// the block's selector matches the cell the band is describing. A whole SHAPE
// page is still unbuilt and the argument above still holds for it.

import QtQuick
import Osmose

Item {
    id: root

    // ── The budget above, as numbers ─────────────────────────────────────
    readonly property int navigatorHeight: 28
    readonly property int headerHeight: 28
    readonly property int gridRowHeight: 28
    readonly property int pointHeight: 42
    readonly property int bandGap: 5

    // THE SWATCH IS NOT THE CELL ANY MORE, by choice rather than drift. The
    // palette shared the grid's 28px delegate height so the two were the same
    // target — right while it sat in the grid's rectangle, and beside the
    // point once the picker took the panel: a picker is not a readout, and
    // the whole reason the hero and navigator leave is to make these bigger.
    // Eight palette rows into the 309 the collapsed bands free is 38 each.
    readonly property int pickRowHeight: 38
    readonly property int rowHeight: picking ? pickRowHeight : gridRowHeight

    // The row-name column. 118px clears "NegDirect" and "Multiply", which are
    // the two longest of the seventeen, with room for the count beside them.
    readonly property int nameWidth: 118

    readonly property var view: Matrix.grid
    readonly property var chosen: Matrix.selected

    // ── PICKING A VALUE TAKES THE GRID'S OWN RECTANGLE ───────────────────
    //
    // Sixty-one values is too many for a row of buttons and too few to be
    // worth a search — and what it IS is exactly the shape already on screen:
    // rows of at most `WINDOW` cells at a size measured against a fingertip.
    // So the palette borrows the grid's geometry, its delegate and its place
    // on the page, and the selected-point band stays underneath saying which
    // cell is being edited.
    //
    // A STATE AND NOT A MODAL. `MatrixPointBand` already makes the argument: a
    // drill-down inside a modal you reached from another modal is a level of
    // navigation with no way back visible from the top. Swapping one rectangle
    // for another has no navigation at all.
    readonly property bool picking: Matrix.picking
    // ...AND A THIRD STATE, HELP — what each row and each column IS, in
    // Haken's own words, on the same rectangle for the same reason. See
    // `Matrix.beginHelp`.
    readonly property bool helping: Matrix.helping
    // ...AND A FOURTH, ADD SOURCE. The grid draws only the rows the preset
    // USES, which made the reachable set (rows already carrying a connection)
    // x 61 columns — a patch could be rewired and never EXTENDED. This lists
    // all seventeen so an unused one can be armed. Same rectangle, same
    // argument as the other two: swapping one rectangle for another has no
    // navigation to get lost in.
    readonly property bool arming: Matrix.arming
    // ...AND A FIFTH, STASH — parked patches. The entries live on
    // the `Stash` singleton; `Matrix.stashing` is only which of the
    // five occupants has the rectangle.
    readonly property bool stashing: Matrix.stashing
    // ...AND A SIXTH AND SEVENTH, CONFIG and FORMULAS — `MatrixConfigBand.
    // qml` and `FormulasView.qml`, re-homed here 2026-08-06 off `InfoView`'s
    // own CONFIG/FORMULAS tabs, occupants of the corner toggle beside GRID
    // rather than states within the grid's rectangle: neither has a column
    // window to navigate or a single cell to describe underneath it, the
    // identical argument the five above already make for themselves.
    // `Matrix.infoMode` is a separate flag — see its own docstring — so
    // `configMode`/`formulasMode` read as ordinary, everyday features with
    // no off-switch at all.
    readonly property string infoMode: Matrix.infoMode
    readonly property bool configMode: infoMode === "config"
    readonly property bool formulasMode: infoMode === "formulas"
    // Whichever of CONFIG/FORMULAS has swapped the WHOLE band for
    // something that is not the grid — the umbrella every `!root.swapped`
    // guard through this file names.
    readonly property bool swapped: root.configMode || root.formulasMode

    // GRID -> CONFIG -> FORMULAS -> GRID, direct-landing off `MatrixPage.
    // qml`'s own nav band (`gotoMode()`) — see section 0 below.
    // ...AND AN EIGHTH, the formula's own face (§3.4) — `FormulaFace.qml`,
    // reachable from the ordinary grid. Structurally like HELP/ADD SOURCE/
    // STASH (fills the grid's rectangle, the navigator and point band
    // stay), not like PICKING (no delegate reskin — there is no per-cell
    // shape a formula's face could be). Entered from the point band's own
    // FORMULA button once a read is `known`, never from the hero row:
    // `MatrixPointBand.qml`'s header comment already states why FORMULA
    // lives there and not among VERIFY/HELP — it is about the SELECTED
    // CELL, and so is this.
    readonly property bool formulaDetail: Matrix.formulaDetail
    readonly property var rows: picking ? Matrix.palette : view.rows

    // ── THE GRID'S SCROLL POSITION SURVIVES THE PICKER'S LOAN ────────────
    //
    // MEASURED 2026-08-05, and it is not the model's doing: the palette takes
    // this rectangle AND this Flickable, and while it has them the RECTANGLE
    // GROWS. The navigator collapses (28 + 5) and `PatchDetail` collapses the
    // hero (52), so the viewport goes 224 -> 309 while the content shrinks to
    // the palette's eight rows at 38 — 304. Everything fits, `StopAtBounds`
    // does exactly what it is for, and `contentY` is clamped to 0: correct for
    // the palette, and a LOSS for the grid, because closing the picker puts
    // the geometry back and nothing puts the position back.
    //
    // EVERY VALUE EDIT GOES THROUGH THE PICKER — the cell IS the control — so
    // the symptom is "the grid jumps to the top after every edit", which reads
    // as a model resetting itself. There is no `QAbstractItemModel` anywhere
    // on this path: `Matrix.grid` is a plain `QVariant` and the rows are a
    // `Repeater` over a JS array, and swapping that array does NOT move
    // `contentY` — measured, twice, with the row set changing under it.
    //
    // A FLICKABLE OF ITS OWN FOR THE PALETTE, which is what the help, the arm
    // list and the stash all have, would NOT fix this: the grid's own viewport
    // still grows by 85px while the picker is up, and the clamp follows the
    // RECTANGLE and not the rows. So the position is remembered here.
    //
    // ...AND THE LATCH IS WHAT MAKES THE MEMORY SURVIVE, because the rectangle
    // comes back over SEVERAL frames and the Flickable clamps at each one.
    // Measured, closing the picker with the grid 60px down:
    //
    //   contentHeight 418, height 309   the rows are the grid's again and the
    //                                   row height is still the palette's
    //   contentHeight 308, height 309   the row height catches up — content
    //                                   shorter than viewport, so 60 -> 0
    //   height 304, 276, 224            the hero, then the navigator, return
    //
    // A recorder with no latch files each of those clamps over the position it
    // is meant to be keeping: 60 became 4, then 0, and the fix looked like it
    // did nothing at all.
    property real gridScroll: 0
    property bool gridScrollHeld: false
    onPickingChanged: if (picking) gridScrollHeld = true

    // PUT IT BACK ONLY ONCE THE RECTANGLE CAN HOLD IT — never from the flag's
    // own handler, which runs while this Flickable is still the picker's
    // 309px, so a position written there is clamped straight back on the spot.
    function restoreGridScroll() {
        if (picking || !gridScrollHeld)
            return
        // THE CONTENT AND THE ROW HEIGHT SETTLE ON DIFFERENT FRAMES, and the
        // 418 above is the frame where they disagree — the grid's eleven rows
        // still measured at the palette's 38. It clears the width test below
        // on a size that is about to stop existing, which unlatches the memory
        // exactly one frame before the clamp that destroys it. So the content
        // has to be a whole number of GRID rows first: `gridRowHeight` and not
        // `rowHeight`, because `rowHeight` is the very binding that is late.
        if (grid.contentHeight !== view.rows.length * gridRowHeight)
            return
        if (grid.contentHeight - grid.height < gridScroll)
            return
        grid.contentY = gridScroll
        gridScrollHeld = false
    }

    readonly property real cellWidth:
        (width - nameWidth - 2 * (Matrix.windowSpan - 1)) / Matrix.windowSpan

    function cellX(i) {
        return nameWidth + i * (cellWidth + 2)
    }

    // ── 0. The mode toggle — MOVED, 2026-08-07 ───────────────────────────
    //
    // GRID/CONFIG/FORMULAS now live in `MatrixPage.qml`'s own 36px nav
    // band, as three always-visible, direct-landing items instead of the
    // single 92x28 cycling button this used to be
    // (docs/superpowers/specs/archive/2026-08-07-matrix-window-declutter-design.md)
    // — the declutter of the old 52px page header is what bought the room:
    // flat labels read a destination in one tap where a cycling control
    // cost a tap per state skipped, and the nav band that used to hold
    // only the patch name had nothing else competing for its width once
    // the address text and the star left it. `advanceMode()` (the cycling
    // function this button called) is GONE too — `MatrixPage.qml`'s own
    // `gotoMode()` lands directly instead, since a direct-landing tap has
    // no "next" to compute. A FOURTH item, MODULES, lived here briefly
    // (gated behind `Ui.modulesEnabled`) — removed 2026-08-11 along with
    // the whole MODULES prototype; see CLAUDE.md's own note.
    //
    // THE NAVIGATOR IS FULL-BLEED NOW, in consequence: nothing in this file
    // narrows it any more, because nothing in this file floats over its
    // right end.

    // ── 1. The navigator ─────────────────────────────────────────────────

    MatrixNavigator {
        id: navigator
        objectName: "matrixNavigator"
        anchors { top: parent.top; left: parent.left; right: parent.right }
        // COLLAPSED WHILE PICKING, height and all — the header below anchors
        // to its bottom, so a bare `visible: false` would leave a 28px hole
        // exactly where the swatches want to grow. The palette has no window
        // to aim: its rows are the value classes, not the matrix's columns.
        // NOT collapsed for CONFIG/FORMULAS — only hidden, height kept —
        // so the toggle's own 28px band stays reserved and the header
        // below does not creep up under it.
        height: root.picking ? 0 : root.navigatorHeight
        visible: !root.picking && !root.swapped
        columns: Matrix.navigator
        windowStart: Matrix.windowStart
        windowSpan: Matrix.windowSpan
        onAimed: (column) => Matrix.showColumn(column)
    }

    // ── 2. Which columns the grid is showing ─────────────────────────────
    //
    // A header row rather than names inside the cells: a cell is 93px and holds
    // a value, and a column name over twelve cells is read once rather than
    // twelve times. It carries the section colour, so the header and the cells
    // under it agree about which part of the instrument this is.

    Item {
        id: header
        // The gap follows the navigator: collapsed with it while picking, or
        // the caption lane floats 5px below a band that is not there.
        anchors { top: navigator.bottom
                  topMargin: root.picking ? 0 : root.bandGap
                  left: parent.left; right: parent.right }
        height: root.headerHeight

        Text {
            id: sourceCaption
            anchors { left: parent.left; verticalCenter: parent.verticalCenter }
            // NARROWED FROM `root.nameWidth`, 2026-08-07, to leave the ADD
            // chip its own fixed 28px lane — see the chip's own comment
            // below for why the chip's position does not chase this text's
            // length instead. ELIDED, newly: the longest caption here
            // ("ADD A SOURCE ROW") no longer has the full 118px column to
            // itself.
            width: root.nameWidth - 34
            elide: Text.ElideRight
            // `SOURCE ↓ 2`, NOT `2 MORE ROWS`, AND NOT IN THE ALERT COLOUR.
            // Both were right while the grid dropped those rows: they were
            // unreachable, so the count was the only account of them and the
            // alert colour said what the provenance line says of a TRUNCATED
            // dump — *what you are looking at is part of what there is*.
            //
            // The grid scrolls now, so the same number is a different fact. Two
            // more rows are two flicks away rather than gone, and colouring
            // that in the same red as a truncated capture would be crying
            // wolf — the surface has ONE colour for "something is wrong" and
            // spending it on "there is more below" is how `coral` came to carry
            // five unrelated meanings. The arrow is what says which direction.
            // CONFIG/FORMULAS draw NOTHING here: `MatrixConfigBand`/
            // `FormulasView` fill this whole rectangle themselves, and this
            // caption's own `view.overflow` branch is a fact about the
            // GRID's window — showing it here while the grid is not even
            // on screen would be a stale reading with nothing to do with it.
            text: root.swapped ? ""
                : root.formulaDetail ? "THE FORMULA"
                : root.stashing ? "PARKED PATCHES"
                : root.arming ? "ADD A SOURCE ROW"
                : root.helping ? "WHAT THE AXES ARE"
                : root.picking ? "SET TO"
                : root.view.overflow > 0 ? "SOURCE  ↓ " + root.view.overflow
                : "SOURCE"
            color: Theme.inkFaint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                   letterSpacing: 1.4; weight: Font.DemiBold }
        }

        // ── ADD — a "+" chip beside its own noun, 2026-08-07 ─────────────
        //
        // RELOCATED OFF `MatrixPage.qml`'s OLD 60x42 "ADD" BUTTON, which the
        // header declutter had no room left for
        // (docs/superpowers/specs/archive/2026-08-07-matrix-window-declutter-
        // design.md): "SOURCE" — this caption, the header of the 17 source
        // rows ADD arms a new one into — is the noun the verb acts on, and
        // the navigator has no such label to sit beside instead. 28x28,
        // clearing the finger minimum, which is why this lane grew
        // `headerHeight` 20 -> 28 to hold it.
        //
        // A FIXED POSITION, NOT ONE THAT CHASES `sourceCaption`'S WIDTH: the
        // caption reads "SOURCE", "SOURCE ↓ N" or "ADD A SOURCE ROW"
        // depending on state, three different lengths, and a chip that
        // tracked the text would jump sideways exactly when the row-adding
        // flow itself starts — the one moment its position most needs to
        // hold still. `sourceCaption` is narrowed and elided instead, so it
        // stops short of this chip's own fixed lane regardless of what it
        // is saying.
        //
        // THE SAME ARMED-STATE TREATMENT AS BEFORE — only the resting
        // glyph, size and position changed; `Matrix.arming`/`Matrix.
        // beginArming`/`cancelArming` and the `Theme.edited` lit look are
        // all unchanged from the old hero-row button.
        Rectangle {
            id: armChip
            objectName: "matrixArmButton"
            // VISIBLE ONLY WHILE THIS CAPTION IS ACTUALLY SAYING "SOURCE" —
            // the base grid state, and ARMING itself (which is what turns
            // "SOURCE" into "ADD A SOURCE ROW"). Hidden during HELPING,
            // STASHING and the FORMULA detail, whose captions say something
            // this chip has nothing to do with, and while `root.swapped`,
            // which has no SOURCE column at all.
            visible: !root.picking && !root.helping && !root.stashing
                     && !root.swapped && !root.formulaDetail
            x: root.nameWidth - width - 6
            anchors.verticalCenter: parent.verticalCenter
            width: 28
            height: 28
            radius: Theme.radius
            readonly property bool lit: Matrix.arming || Matrix.armedRow >= 0
            color: Theme.pressed(
                lit ? Theme.washed(Theme.edited, 0.14) : Theme.chassis,
                armChipTap.pressed)
            border { width: lit ? 2 : 1
                     color: lit ? Theme.edited : Theme.wellEdge }

            Text {
                anchors.centerIn: parent
                text: "+"
                color: armChip.lit ? Theme.edited : Theme.inkDim
                font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                       weight: Font.DemiBold }
            }

            TapHandler {
                id: armChipTap
                onTapped: Matrix.arming ? Matrix.cancelArming()
                                        : Matrix.beginArming()
            }
        }

        Repeater {
            // NOT WHILE PICKING, AND NOT WHILE HELPING. These are DESTINATION
            // columns; over a palette whose columns are `1 2 3 4 5 6 7 8 9` —
            // or over a help list that is not a table at all — they would be
            // a legend for something that is not showing, sitting exactly
            // where a legend belongs. An absent heading reads as "these need
            // no heading"; a wrong one reads as an answer.
            model: root.picking || root.helping || root.arming
                   || root.stashing || root.swapped || root.formulaDetail
                   ? [] : root.view.columns

            Text {
                required property int index
                required property var modelData
                x: root.cellX(index)
                width: root.cellWidth
                anchors.verticalCenter: parent.verticalCenter
                horizontalAlignment: Text.AlignHCenter
                text: modelData.name
                elide: Text.ElideRight
                color: {
                    var c = navigator.sectionCategory(modelData.section)
                    return c !== "" ? Theme.categoryColour(c, false, false)
                                    : Theme.inkFaint
                }
                // THE ROW NAMES' OWN SIZE, in the 20px lane the redesign paid
                // for. "Slightly bigger" honoured by promotion to an existing
                // Theme size rather than a new one-off constant, so the two
                // axes of the grid read at the same weight.
                font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
            }
        }
    }

    // ── 3. The grid ──────────────────────────────────────────────────────

    // IT SCROLLS AS OF 2026-08-03, and this file used to say in capitals that
    // it did not. The old rule — *a row that does not fit is REPORTED rather
    // than paged to* — was right while the grid was a READOUT: nothing
    // scrolled, the QML clips, and a row nobody drew is a row nothing on screen
    // mentions, so `2 MORE ROWS` in the alert colour was the honest form of a
    // compromise. It stopped being right when the grid became an EDITOR. A row
    // you cannot reach is a row you cannot mute, set or step, and "these are
    // the seven busiest" is not a rule anybody can navigate around.
    //
    // `_rows_to_draw` returns every used row now and the overflow count is a
    // SCROLL HINT rather than an alarm.
    Flickable {
        id: grid
        objectName: "matrixGrid"
        // The help view takes this rectangle whole — `visible` and not
        // `opacity`, so the cells' handlers leave the input path with the
        // pixels. The palette needs no such swap: it borrows the grid's own
        // Repeater through `root.rows`. CONFIG/FORMULAS take the
        // whole BAND instead, so the grid leaves the input path too.
        visible: !root.helping && !root.arming && !root.stashing
                 && !root.swapped && !root.formulaDetail
        // ANCHORED TO THE BAND BELOW IT, not sized from its own rows.
        // `rowHeight * rows.length` is the obvious form and it is ZERO in
        // exactly the state the notice below exists for — so "no dump read
        // yet" centred on the top EDGE of a collapsed item rather than in the
        // 196px it is meant to sit in, which reads as a stray line of grey
        // rather than as the page saying something. The rows lay out from the
        // top either way; only the empty case can tell the difference.
        anchors { top: header.bottom; left: parent.left; right: parent.right
                  bottom: pointBand.top; bottomMargin: root.bandGap }

        contentWidth: width
        contentHeight: root.rows.length * root.rowHeight
        // VERTICAL ONLY, AND STILL VERTICAL ONLY — this property's own
        // `contentX` never moves. The window on sixty-one columns is aimed
        // at a strip that shows all of them at once, and a Flickable that
        // also panned sideways would be a second, blind way of doing the
        // same thing with no map beside it — see TODO.md's own note ("the
        // grid is not a wide surface being looked at through a hole, it is
        // twelve columns rebuilt per window").
        //
        // A HORIZONTAL GESTURE ON THE GRID DOES MOVE THE WINDOW NOW, since
        // 2026-08-09 (docs/superpowers/specs/archive/2026-08-09-matrix-horizontal-
        // scroll-design.md, TODO.md's MATRIX SURFACE NOTES #1) — but through
        // `Matrix.scrollWindow`, the SAME call the navigator's own drag
        // already makes, and through a separate, PASSIVE `PointHandler`
        // declared as this Flickable's sibling below, never through this
        // property. See that block's own header for why a passive point
        // handler and not a second `DragHandler`/`RelativeDrag`.
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: Flickable.StopAtBounds
        clip: true

        // WHERE THE PLAYER SCROLLED TO — see `root.gridScroll`. Recorded as it
        // moves rather than read when the picker opens, because the handler
        // and the anchors both hang off `root.picking` and nothing states
        // which of them Qt evaluates first: by the time a change handler could
        // read this, the rectangle may already have grown and taken the
        // position with it. `gridScrollHeld` is what keeps the picker's own
        // clamps out of the memory, on both sides of the loan.
        onContentYChanged: if (!root.picking && !root.gridScrollHeld)
                               root.gridScroll = contentY

        // ...AND PUT IT BACK WHEN THE RECTANGLE COMES BACK. Both events,
        // because either can be the last one of the transition.
        onHeightChanged: root.restoreGridScroll()
        onContentHeightChanged: root.restoreGridScroll()

        Repeater {
            model: root.rows

            Item {
                id: gridRow
                required property int index
                required property var modelData
                y: index * root.rowHeight
                width: grid.width
                height: root.rowHeight

                Text {
                    anchors { left: parent.left; leftMargin: 4
                              verticalCenter: parent.verticalCenter }
                    width: root.nameWidth - 8
                    text: gridRow.modelData.name
                    elide: Text.ElideRight
                    color: Theme.inkDim
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
                }

                Repeater {
                    model: gridRow.modelData.cells

                    MatrixCell {
                        required property int index
                        required property var modelData
                        x: root.cellX(index)
                        // THE FULL ROW HEIGHT, and no 1px inset. The inset
                        // looked tidier and made the cell 26px — under the
                        // finger minimum — with the two spare pixels belonging
                        // to NO ITEM, so a tap that landed between two rows hit
                        // nothing at all. Abutting borders read as a grid,
                        // which is the right picture for a matrix anyway; the
                        // separation that matters is horizontal and that keeps
                        // its 2px.
                        y: 0
                        width: root.cellWidth
                        height: root.rowHeight
                        entry: modelData
                        swatch: root.picking
                        // WHILE PICKING, THE ACCENT MARKS WHAT THE CELL ALREADY
                        // HOLDS. It is the same statement it makes in the grid
                        // — *this is the one under discussion* — and it is what
                        // turns a wall of seventy-two swatches into a reading:
                        // you can see what the cell is before choosing what it
                        // becomes. A fraction matches on its digits too, or all
                        // twelve stops would light at once.
                        selected: root.picking
                                  ? (root.chosen.value === modelData.value
                                     && (modelData.value !== 49
                                         || root.chosen.dec_hi === modelData.dec_hi))
                                  : (root.chosen.has === true
                                     && root.chosen.row === modelData.row
                                     && root.chosen.col === modelData.col)
                        // THE MODEL ARBITRATES THE TAP. A cell's tap opens the
                        // value picker and a double tap clears — and the two
                        // must not fight, so every completed tap goes to
                        // `cellTapped`, which owns the 300 ms window. The
                        // selection still moves on the FIRST tap's frame; only
                        // the picker's opening waits.
                        onChosen: (r, c) => Matrix.cellTapped(r, c)
                        onPicked: (value, decHi) => Matrix.setValue(value, decHi, 0)
                        // A LONG-PRESS PEEK, on a formula swatch only —
                        // `MatrixCell.qml` never emits either signal for a
                        // plain value or for an ordinary (non-swatch) grid
                        // cell, so wiring both here unconditionally is safe.
                        // See `Matrix.beginFormulaPeek`'s own docstring for
                        // why this is a fourth, separate door onto
                        // `FormulaFace` rather than a reuse of
                        // `beginFormulaDetail`/`browseFormula`.
                        onPeekStarted: (selector) => Matrix.beginFormulaPeek(selector)
                        onPeekEnded: Matrix.cancelFormulaPeek()
                    }
                }
            }
        }

    }

    // ── ...AND A GESTURE ATTACHED TO THE GRID: THE HORIZONTAL WINDOW MOVE ──
    //
    // TODO.md's MATRIX SURFACE NOTES #1, "sideways scrolling on the matrix
    // should move the horizontal window", driving `Matrix.scrollWindow` —
    // a whole-column nudge to `_start`, the SAME call `MatrixNavigator`'s
    // own drag already makes (`onAimed -> showColumn -> _set_start`), and a
    // sibling entry point ALREADY BUILT for exactly this ("Nudge the window
    // along by whole columns. For a drag.", `matrix.py`). Tracks the
    // finger 1:1, the way the vertical `Flickable` above already does,
    // just in whole columns rather than pixels (`scrollWindow`'s own
    // unit) — a first design (a whole-window jump per flick, 2026-08-09)
    // read as a sudden cut rather than a scroll and was replaced by this
    // one the very next day; that design doc is gone (git history has it).
    //
    // A PASSIVE `PointHandler`, NEVER A `DragHandler`. This sits over the
    // SAME rectangle as the vertical `Flickable` above and every
    // `MatrixCell`'s own `TapHandler` inside it, and a passive grab is the
    // one kind that cannot fight either of them for the exclusive one —
    // `MatrixNavigator.qml`'s own header makes the identical argument for
    // the identical reason, and `test_only_relative_drag_does_the_rotated_
    // arithmetic` refuses a bare `DragHandler` anywhere but `RelativeDrag`
    // regardless. `point.position` is already in THIS item's own frame —
    // see `RelativeDrag.qml`'s header on `PointHandler` — so the rotation
    // is handled the way it always is here, without ever touching
    // `DragHandler.translation`.
    //
    // AXIS-LOCKED ONCE, AT THE FIRST DECISIVE MOVEMENT, THEN HELD FOR THE
    // REST OF THE GESTURE — the same shape a `Flickable`'s own diagonal
    // drag resolves with, so an intended vertical scroll never nudges the
    // window from finger wobble, and an intended horizontal drag never
    // stalls because the finger drifted a few px vertically partway
    // through. `axis` is decided once total travel from the press clears
    // the universal 10px drag-vs-tap threshold this surface uses elsewhere
    // (`PresetBrowser.qml`'s own comment); UNDECIDED commits nothing.
    //
    // A CARRY, NOT A ONE-SHOT DELTA. `scrollWindow` only understands WHOLE
    // columns, and pixel movement rarely lands on a whole `cellWidth`
    // boundary — the running remainder (signed, in pixels) accumulates
    // between point-changes and is drained a whole column at a time the
    // moment it crosses one, so no fraction of a drag is ever dropped on
    // the floor and none is ever double-counted.
    //
    // LEFT PAGES FORWARD. Dragging content left brings LATER content into
    // view on every list this surface has, and the window is content here:
    // a leftward drag raises `windowStart` — the window "moves right" along
    // the sixty-one-column strip, exposing what was off the right edge —
    // and a rightward one lowers it. `clamp_window` (`matrix.py`) is what
    // stops either end from running off the matrix, exactly as it already
    // does for the navigator's own drag and tap.
    //
    // ONLY IN THE ORDINARY GRID — the identical five-way guard `grid.
    // visible`'s own neighbours use, PLUS `!root.picking`: `grid` stays
    // THIS rectangle's Flickable while picking, showing the value palette
    // instead of matrix columns (`root.rows`, above), and a drag there
    // would nudge a window that is not even on screen.
    Item {
        id: horizontalGesture
        objectName: "matrixHorizontalGesture"
        anchors.fill: grid
        enabled: !root.picking && !root.helping && !root.arming
                 && !root.stashing && !root.swapped && !root.formulaDetail

        readonly property real threshold: 10
        // Mirrors `root.cellWidth` — the drag-carry's own unit — so a test
        // can compute an exact expected column count without reaching into
        // `root` by a second path.
        readonly property real cellWidth: root.cellWidth

        property real originX: 0
        property real originY: 0
        property real lastX: 0
        property real carry: 0
        // 0 undecided, 1 horizontal (committing), -1 vertical (inert for
        // the rest of this gesture).
        property int axis: 0

        PointHandler {
            onActiveChanged: {
                if (!active) return
                horizontalGesture.originX = point.position.x
                horizontalGesture.originY = point.position.y
                horizontalGesture.lastX = point.position.x
                horizontalGesture.carry = 0
                horizontalGesture.axis = 0
            }
            onPointChanged: {
                if (!active) return
                if (horizontalGesture.axis === 0) {
                    var totalDx = point.position.x - horizontalGesture.originX
                    var totalDy = point.position.y - horizontalGesture.originY
                    if (Math.abs(totalDx) > horizontalGesture.threshold
                            || Math.abs(totalDy) > horizontalGesture.threshold) {
                        horizontalGesture.axis =
                            Math.abs(totalDx) > Math.abs(totalDy) ? 1 : -1
                    }
                }
                if (horizontalGesture.axis !== 1) {
                    // Vertical (or still undecided) — track the baseline so
                    // a LATER lock to horizontal starts from here, not from
                    // the press, which would commit the whole run at once.
                    horizontalGesture.lastX = point.position.x
                    return
                }
                var dx = point.position.x - horizontalGesture.lastX
                horizontalGesture.lastX = point.position.x
                horizontalGesture.carry -= dx
                var whole = Math.trunc(horizontalGesture.carry / root.cellWidth)
                if (whole !== 0) {
                    Matrix.scrollWindow(whole)
                    horizontalGesture.carry -= whole * root.cellWidth
                }
            }
        }
    }

    // ── ...AND A FOURTH THING DRAWN AGAINST THE GRID: THE FORMULA PEEK ──
    //
    // A long-press on a formula swatch, WITHIN the picker (`MatrixCell.qml`'s
    // own Timer + `Matrix.beginFormulaPeek`) — the SAME `FormulaFace`
    // `formulaView` above shows for the point band's own FORMULA button, in
    // the same read-only mode (`writable` left at its default). Unlike
    // `formulaView`, which REPLACES the grid's rectangle until a second tap
    // closes it, this draws OVER the swatches — a peek and not a navigation,
    // by the owner's own words — because its whole life is the press that
    // asked for it: `Matrix.formulaPeek` is 0 the instant the finger lifts
    // or drags away (`cancelFormulaPeek`, `Matrix.py`'s own docstring), and
    // there is no separate CLOSE control for it to need.
    //
    // `Matrix.formulaPeek` NAMES THE SWATCH'S OWN SELECTOR, never the
    // currently selected cell's — the picker is choosing a NEW value, and a
    // long press asks what THAT candidate computes, which can differ from
    // whatever the cell holds right now. `FormulaFace`'s own `selector` prop
    // still does the one guard that matters: `known`/`reading` compare it
    // against `Matrix.formula.selector`, the SAME staleness check the point
    // band already makes independently — `ccFormSel` is a cursor and this
    // is another place that must not forget it.
    Rectangle {
        id: formulaPeek
        objectName: "matrixFormulaPeek"
        visible: root.picking && Matrix.formulaPeek > 0
        anchors.fill: grid
        z: 5
        radius: Theme.radius
        color: Theme.chassis
        border { width: 1; color: Theme.wellEdge }

        FormulaFace {
            // OVERRIDES the component's own default `objectName:
            // "formulaFace"` — deliberately, and the one place in this file
            // that does. Every OTHER embedding (this file's own `formulaView`
            // below, `FormulasView.qml`) is a state that REPLACES whatever
            // was showing, so at most one is ever in
            // the live tree with a real selector at a time and the shared
            // name never collided. This one is a SIBLING, always instantiated
            // alongside `formulaView` the instant the points page is open —
            // `probe.named(..., "formulaFace")` in `tests/test_formula_read.
            // py` started returning THIS (usually invisible) instance instead
            // of the intended one, purely because it appears earlier in this
            // file's own child order. `matrixFormulaPeekFace` is the address
            // a test wanting THIS particular one now has to ask for.
            objectName: "matrixFormulaPeekFace"
            anchors { left: parent.left; leftMargin: 8
                      right: parent.right; rightMargin: 8
                      top: parent.top; topMargin: 8 }
            selector: Matrix.formulaPeek
            valueColour: Theme.formulaColour(Matrix.formulaPeek, true)
        }
    }

    // ── ...AND THE TWO THINGS DRAWN AGAINST THE GRID, AS ITS SIBLINGS ────
    //
    // A `Flickable`'s DEFAULT PROPERTY puts declared children in its
    // `contentItem`, so anything drawn ABOUT a list — a hint, an empty-state
    // notice — scrolls away with the rows it is reporting on. Both of these
    // were inside the plain Item that used to be here and both had to come out
    // when it became a Flickable.
    //
    // The empty case hides it, which is the trap one level down: with no rows
    // `contentHeight` is 0, so a centred notice INSIDE the view looks correct
    // for ever and only a populated list reveals that it moves.

    // Only reachable when a dump has never arrived, or when the loaded preset
    // genuinely has an empty matrix — which is a real state and not an error,
    // so it says which rather than leaving blank rows that read as a decode
    // that failed.
    Text {
        anchors.centerIn: grid
        visible: !root.picking && !root.helping && !root.arming
                 && !root.stashing && !root.swapped && !root.formulaDetail
                 && root.view.rows.length === 0
        text: Matrix.summary.stated > 0
              ? "this preset has no patch points"
              : "no dump read yet"
        color: Theme.inkFaint
        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
    }

    // ── ...and the HELP view, the rectangle's third occupant ─────────────
    //
    // What each row and each column IS, transcribed from the vendor's header —
    // `patch_points.help_entries`, which already says POSITION where the
    // header declines to explain (`cA2`..`cA8`), so nothing here invents in
    // Haken's voice. A state and not a modal, for the palette's own reason;
    // the band underneath grows a CLOSE while it is up.
    //
    // TWO COLUMNS AS OF 2026-08-03 — the owner's "make the help two column".
    // Sources left, destinations right, split on the `group` each entry
    // carries, and the two scroll as ONE Flickable: they are one table of
    // facts, and independent scrollbars on halves of a table is two controls
    // for one reading. What two columns does NOT do is remove the scrolling:
    // the source side alone is 17 rows + a caption = 434px against a 224px
    // viewport, so the hint's condition is still reachable and the test that
    // pins it still has a subject.
    //
    // ...AND TWO MORE SECTIONS THE SAME EVENING ("document the values in the
    // help... also add in the help info on how the various fx, eq, output,
    // voice, assign, and playing map to the matrix"): THE VALUES — what a
    // cell may hold, one topic per class, coloured as the palette colours
    // its swatches — join the destinations on the right, and THE PAGES —
    // the three routes into the instrument, then where each page's controls
    // go — join the sources on the left. Entered FROM THE PICKER the values
    // lead the right lane (`help_entries`' `values_first`), because a reader
    // who left the palette is asking what a letter means.
    // ── 3a½. FORMULA — `FormulaFace` (§3.4), reachable from the ordinary
    // grid via the point band's own FORMULA button once a read is
    // `known`. Fills the grid's rectangle
    // exactly like `helpView` below it — a genuine state and not a modal,
    // because this page is already one level inside a modal
    // (`detailModal`, `AppShell.qml`) and a second one would be a drill-down
    // with no way back visible from the top, the same argument §3.2's own
    // header makes for the picker.
    Item {
        id: formulaView
        objectName: "matrixFormulaDetail"
        visible: root.formulaDetail
        anchors.fill: grid

        FormulaFace {
            anchors { left: parent.left; leftMargin: 8
                      right: parent.right; rightMargin: 8
                      top: parent.top; topMargin: 8 }
            selector: Matrix.selected.formula
            valueColour: Theme.formulaColour(Matrix.selected.value, true)
        }
    }

    Flickable {
        id: helpView
        objectName: "matrixHelp"
        visible: root.helping
        anchors.fill: grid
        contentWidth: width
        contentHeight: Math.max(helpSources.height, helpTargets.height)
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: Flickable.StopAtBounds
        clip: true

        readonly property var entries: root.helping ? Matrix.helpEntries : []
        // 12px of gutter between the halves, and the right half keeps 10
        // clear of the scroll hint's lane.
        readonly property real laneWidth: (width - 12) / 2

        // The lane split, ONCE — the two Repeaters below and the aim
        // arithmetic all go through this one function, so the filters
        // cannot drift from the scroll target. Sources + pages + macros
        // left; destinations + values + formula fields right.
        function laneOf(list, left) {
            return list.filter((e) => left
                ? e.group === "row" || e.group === "pages"
                  || e.group === "macro"
                : e.group === "col" || e.group === "value"
                  || e.group === "formula")
        }
        readonly property var leftEntries: laneOf(entries, true)
        readonly property var rightEntries: laneOf(entries, false)

        // The delegate's own heights, named — the aim below computes a
        // row's y from DATA rather than waiting on layout, and a height
        // that lived only in the delegate would let the two disagree.
        function rowHeightFor(kind) {
            return kind === "caption" ? 26 : kind === "topic" ? 46 : 24
        }

        function laneMetrics(list) {
            var hitY = -1
            var total = 0
            for (var i = 0; i < list.length; i++) {
                if (hitY < 0 && list[i].hit === true)
                    hitY = total
                total += rowHeightFor(list[i].kind)
            }
            return { hitY: hitY, total: total }
        }

        // ── THE AIM — an open with topics scrolls to the first hit ───────
        //
        // T1's whole mechanism (docs/superpowers/specs/archive/2026-08-09-context-
        // help-access-design.md): the SAME view, scrolled so the aimed
        // row(s) are on screen. Both lanes share ONE Flickable, so when
        // both carry a hit the scroll lands on the higher one — a pair
        // (the point band's row + column) is usually visible together,
        // and when it is not, the nearer answer leads. A PAGE-SCOPE open
        // (no hits) deliberately touches nothing: the view keeps whatever
        // position the last reader left, exactly as it always has.
        //
        // TWO TRIGGERS, AND BOTH MATTER. `onEntriesChanged` runs BEFORE
        // the `leftEntries`/`rightEntries` bindings have re-evaluated —
        // measured, not assumed: an aim that read the lane PROPERTIES here
        // saw the previous open's lanes and found zero hits, every time —
        // which is why `aimAtTopics` recomputes the lanes from `entries`
        // itself, fresh. `onContentHeightChanged` is the latch for the
        // frames after: the Columns lay out late and a Flickable clamps
        // `contentY` against its CURRENT bounds (the grid's own
        // scroll-position lesson, one occupant over — "the rectangle
        // comes back over SEVERAL frames, each clamping"), so the aim
        // re-runs as the content height catches up. It is idempotent, and
        // it stops mattering the frame the target fits.
        onEntriesChanged: aimAtTopics()
        onContentHeightChanged: aimAtTopics()

        function aimAtTopics() {
            if (!root.helping)
                return
            var left = laneMetrics(laneOf(entries, true))
            var right = laneMetrics(laneOf(entries, false))
            if (left.hitY < 0 && right.hitY < 0)
                return
            var target = (left.hitY >= 0 && right.hitY >= 0)
                         ? Math.min(left.hitY, right.hitY)
                         : Math.max(left.hitY, right.hitY)
            // One caption's height of breathing room above the hit, and
            // clamped against the DATA-derived content height — what the
            // Flickable will hold once layout settles, not whatever it
            // holds this frame.
            var full = Math.max(left.total, right.total)
            contentY = Math.max(0, Math.min(target - 26,
                                            Math.max(0, full - height)))
        }

        Component {
            id: helpLineDelegate

            Item {
                id: helpLine
                required property var modelData
                width: parent ? parent.width : 0
                // A TOPIC is prose — a value class, a page's route — and
                // wraps to two lines where an axis note is one; the height
                // is the kind's, so the two coexist in one delegate.
                height: helpView.rowHeightFor(modelData.kind)

                // ── The AIMED row's own mark — the "arrive" treatment ────
                //
                // Strong on open, settling to a resting tint after a beat
                // rather than vanishing: the reader who tapped "?" still
                // sees WHICH rows answered after the fade. Behind the
                // texts (declared first), and the animation is gated on
                // `Theme.easeExternal` like every duration that must not
                // outlive `freeze_animations`.
                Rectangle {
                    objectName: "matrixHelpHit"
                    visible: helpLine.modelData.hit === true
                    anchors.fill: parent
                    anchors.margins: 1
                    radius: 3
                    color: Theme.washed(Theme.coral, 0.30)

                    SequentialAnimation on opacity {
                        running: helpLine.modelData.hit === true
                                 && Theme.easeExternal > 0
                        PauseAnimation { duration: 900 }
                        NumberAnimation { to: 0.45; duration: 600
                                          easing.type: Easing.InOutQuad }
                    }
                }

                Text {
                    visible: helpLine.modelData.kind === "caption"
                    anchors { left: parent.left; leftMargin: 4
                              bottom: parent.bottom; bottomMargin: 3 }
                    text: helpLine.modelData.text || ""
                    color: Theme.inkFaint
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 1.4; weight: Font.DemiBold }
                }

                Text {
                    visible: helpLine.modelData.kind !== "caption"
                    anchors { left: parent.left; leftMargin: 4
                              verticalCenter: parent.verticalCenter }
                    width: root.nameWidth - 8
                    text: helpLine.modelData.name || ""
                    elide: Text.ElideRight
                    // A row the preset USES reads at full ink, the rest
                    // dim — so the list reads against the grid it
                    // explains. Columns take their section colour, the
                    // same statement the header over the grid makes — and a
                    // VALUE topic takes its class's palette colour, the same
                    // statement the swatches make (`PALETTE_CATEGORY`,
                    // `tone_prime` included, so A′..V′ reads apart from
                    // A..V here exactly as it does on the picker).
                    color: {
                        if (helpLine.modelData.kind === "col") {
                            var c = navigator.sectionCategory(
                                        helpLine.modelData.section)
                            return c !== ""
                                ? Theme.categoryColour(c, false, false)
                                : Theme.inkDim
                        }
                        if (helpLine.modelData.kind === "topic")
                            return helpLine.modelData.category
                                ? Theme.categoryColour(
                                      helpLine.modelData.category,
                                      false, false)
                                : Theme.inkDim
                        return helpLine.modelData.used
                               ? Theme.ink : Theme.inkDim
                    }
                    font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
                }

                Text {
                    visible: helpLine.modelData.kind !== "caption"
                    anchors { left: parent.left; leftMargin: root.nameWidth
                              right: parent.right; rightMargin: 8
                              verticalCenter: parent.verticalCenter }
                    text: helpLine.modelData.note || ""
                    elide: Text.ElideRight
                    // Topics wrap; axis notes stay one line. `maximumLineCount`
                    // with elide keeps a note that outgrows two lines HONEST —
                    // it ends in an ellipsis rather than overdrawing the row
                    // below, the same silent-backstop argument as the header
                    // lane's eliding.
                    wrapMode: helpLine.modelData.kind === "topic"
                              ? Text.WordWrap : Text.NoWrap
                    maximumLineCount: helpLine.modelData.kind === "topic" ? 2 : 1
                    color: Theme.inkDim
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
                }
            }
        }

        // SOURCES + PAGES + MACROS left, DESTINATIONS + VALUES + FORMULA
        // FIELDS right — the filters (named once, on `helpView`, shared
        // with the aim arithmetic) preserve the flat list's order, which
        // is how `values_first` (help entered from the picker) puts the
        // values at the TOP of the right lane with no layout arithmetic
        // here.
        Column {
            id: helpSources
            x: 0
            width: helpView.laneWidth

            Repeater {
                model: helpView.leftEntries
                delegate: helpLineDelegate
            }
        }

        Column {
            id: helpTargets
            x: helpView.laneWidth + 12
            width: helpView.laneWidth - 10

            Repeater {
                model: helpView.rightEntries
                delegate: helpLineDelegate
            }
        }
    }

    ScrollHint {
        objectName: "matrixHelpHint"
        target: helpView
        // The same restatement as the grid's hint above, mirrored.
        visible: root.helping && needed
        anchors { right: helpView.right; top: helpView.top
                  bottom: helpView.bottom; rightMargin: 1 }
    }

    // HOW MUCH OF THE MATRIX IS UNDER YOUR THUMB. Seventeen source rows against
    // a seven-row viewport, and nothing else on screen distinguishes "the patch
    // ends here" from "there is another screenful below" — which is the exact
    // gap this component was written for on the browser and the filter menus.
    // It carries no handler: on glass you flick the list, and a 4px bar you
    // could drag would be a second way to do the same thing with a far worse
    // hit rate.
    ScrollHint {
        objectName: "matrixScrollHint"
        target: grid
        // `needed` is the hint's own everything-fits guard, restated because
        // overriding `visible` here REPLACES that binding — and the guard has
        // to grow `!helping`: the hint is the GRID's sibling and not its
        // child, so a hidden grid leaves its Flickable arithmetic standing
        // and the bare binding would draw a scrollbar over the help view.
        visible: !root.helping && !root.arming && !root.stashing
                 && !root.swapped && !root.formulaDetail && needed
        anchors { right: grid.right; top: grid.top; bottom: grid.bottom
                  rightMargin: 1 }
    }

    // ── 3c. ADD SOURCE — all seventeen rows, used ones marked ────────────
    //
    // A LIST AND NOT A GRID, because the question is "which source" and not
    // "which cell": seventeen names at a finger's height, the ones this preset
    // already uses at full ink so the list reads against the grid behind it.
    //
    // ARMING SENDS NOTHING. It makes a row DRAWN; the write, if one comes, is
    // the same measured CREATE any empty cell takes. What is different is
    // worth saying where a finger is: every connection this editor could
    // previously make went into a row already carrying signal, so its worst
    // case was a small addition to something already sounding. A row the
    // loaded sound does not touch has unknown audibility.
    Flickable {
        id: armView
        objectName: "matrixArm"
        visible: root.arming
        anchors.fill: grid
        contentWidth: width
        contentHeight: armColumn.height
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: Flickable.StopAtBounds
        clip: true

        Column {
            id: armColumn
            width: armView.width

            Repeater {
                model: root.arming ? Matrix.rowChoices : []

                Item {
                    id: armLine
                    required property var modelData
                    width: armColumn.width
                    // Clear of the 28px finger minimum with room to spare —
                    // seventeen of these scroll, and a list that is tight to
                    // the minimum is a list that mis-taps under a thumb.
                    height: 34

                    Rectangle {
                        anchors.fill: parent
                        anchors.rightMargin: 10
                        radius: Theme.radius
                        // The ARMED row wears the edit colour, because that is
                        // what it is: a change to the patch that is not in the
                        // preset. Everything else is chassis.
                        color: armLine.modelData.row === Matrix.armedRow
                               ? Theme.washed(Theme.edited, 0.10)
                               : armTap.pressed ? Theme.pressed(Theme.chassis)
                                                : "transparent"
                    }

                    Text {
                        anchors { left: parent.left; leftMargin: 8
                                  verticalCenter: parent.verticalCenter }
                        width: root.nameWidth
                        text: armLine.modelData.name || ""
                        elide: Text.ElideRight
                        // Used rows at full ink, unused dim — the same
                        // distinction the help view draws, for the same reason.
                        color: armLine.modelData.used ? Theme.ink : Theme.inkFaint
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                               weight: Font.DemiBold }
                    }

                    Text {
                        anchors { left: parent.left
                                  leftMargin: root.nameWidth + 16
                                  right: parent.right; rightMargin: 74
                                  verticalCenter: parent.verticalCenter }
                        text: armLine.modelData.note || ""
                        elide: Text.ElideRight
                        color: Theme.inkFaint
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro }
                    }

                    Text {
                        anchors { right: parent.right; rightMargin: 18
                                  verticalCenter: parent.verticalCenter }
                        // The COUNT, because "used" is a yes/no and a row with
                        // one point is a different proposition from one with
                        // nine when you are choosing where to add.
                        text: armLine.modelData.used
                              ? armLine.modelData.count + " in use" : "unused"
                        color: armLine.modelData.used ? Theme.inkDim : Theme.inkFaint
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro }
                    }

                    TapHandler {
                        id: armTap
                        // The DEFAULT policy, deliberately: an exclusive grab
                        // makes a handler on top fire the one underneath, and
                        // this list sits over the grid's own cells.
                        onTapped: Matrix.chooseRow(armLine.modelData.row)
                    }
                }
            }
        }
    }

    // ── 3d. STASH — patches parked in RAM, newest first ──────────────────
    //
    // IT EXISTS BECAUSE THE INSTRUMENT HAS NO DELETE: every user preset this
    // project could cause is permanent, so a slot is an expensive place to put
    // something you are unsure about. `core/stash.py` carries the argument.
    //
    // EVERY ROW SAYS WHERE IT CAME FROM, and that is load-bearing rather than
    // informative. The list spans presets by the owner's choice, and a row is a
    // source and a column a destination WITHIN a preset's own matrix — so
    // loading a foreign patch is a real thing to do and cannot be guarded,
    // because every address is valid and the result is always a sound. The
    // origin is stated and a foreign row is MARKED; it is not refused.
    Flickable {
        id: stashView
        objectName: "matrixStash"
        visible: root.stashing
        anchors.fill: grid
        contentWidth: width
        contentHeight: stashColumn.height
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: Flickable.StopAtBounds
        clip: true

        Column {
            id: stashColumn
            width: stashView.width

            Text {
                visible: Stash.count === 0
                width: stashColumn.width
                horizontalAlignment: Text.AlignHCenter
                topPadding: 40
                text: "nothing parked — PARK holds the patch as it stands"
                color: Theme.inkFaint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
            }

            Repeater {
                model: root.stashing ? Stash : null

                Item {
                    id: stashLine
                    required property var model
                    required property int index
                    width: stashColumn.width
                    height: 40

                    Rectangle {
                        anchors { fill: parent; rightMargin: 10; margins: 1 }
                        radius: Theme.radius
                        color: Theme.washed(Theme.chassis, 0.06)
                        border {
                            width: stashLine.model.foreign ? 1 : 0
                            // A FOREIGN row is one taken from another preset.
                            // Marked, never refused — see the header.
                            color: Theme.edited
                        }
                    }

                    Text {
                        anchors { left: parent.left; leftMargin: 10
                                  verticalCenter: parent.verticalCenter }
                        text: stashLine.model.stamp
                        color: Theme.inkDim
                        font { family: Theme.faceValue
                               pixelSize: Theme.sizeMicro }
                    }

                    Text {
                        anchors { left: parent.left; leftMargin: 96
                                  right: parent.right; rightMargin: 260
                                  verticalCenter: parent.verticalCenter }
                        text: stashLine.model.origin
                        elide: Text.ElideRight
                        color: stashLine.model.foreign ? Theme.edited : Theme.ink
                        font { family: Theme.faceLabel
                               pixelSize: Theme.sizeLabel
                               weight: Font.DemiBold }
                    }

                    Text {
                        anchors { right: parent.right; rightMargin: 200
                                  verticalCenter: parent.verticalCenter }
                        text: stashLine.model.count + " cells"
                        color: Theme.inkFaint
                        font { family: Theme.faceLabel
                               pixelSize: Theme.sizeMicro }
                    }

                    Row {
                        anchors { right: parent.right; rightMargin: 18
                                  verticalCenter: parent.verticalCenter }
                        spacing: 6

                        // LOAD applies and keeps; POP applies and forgets —
                        // git's sense, and the owner's choice. DROP forgets
                        // without applying. All three go through the engine's
                        // ordinary edit path: only the DIFFERENCES are sent.
                        Repeater {
                            model: [
                                { "label": "LOAD", "verb": 0 },
                                { "label": "POP",  "verb": 1 },
                                { "label": "DROP", "verb": 2 },
                            ]

                            Rectangle {
                                required property var modelData
                                width: 58
                                height: 30
                                radius: Theme.radius
                                color: Theme.pressed(Theme.chassis,
                                                     verbTap.pressed)
                                border { width: 1; color: Theme.wellEdge }

                                Text {
                                    anchors.centerIn: parent
                                    text: parent.modelData.label
                                    color: Theme.inkDim
                                    font { family: Theme.faceLabel
                                           pixelSize: Theme.sizeMicro
                                           letterSpacing: 1.2
                                           weight: Font.DemiBold }
                                }

                                TapHandler {
                                    id: verbTap
                                    onTapped: {
                                        const i = stashLine.index
                                        if (parent.modelData.verb === 0)
                                            Stash.load(i)
                                        else if (parent.modelData.verb === 1)
                                            Stash.pop(i)
                                        else
                                            Stash.drop(i)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // ── 4. The selected point, and what may be done to it ────────────────
    //
    // NOT DRAWN WHILE THE BAND IS SWAPPED (CONFIG or FORMULAS): neither
    // describes a cell at all, so this band would either repeat a selection
    // shown elsewhere or describe nothing. Collapsed the same way the
    // navigator collapses for picking — height AND visibility — so whatever
    // has swapped in gets its full height rather than a band drawing
    // nothing over a hole.

    MatrixPointBand {
        id: pointBand
        objectName: "matrixPointBand"
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: root.swapped ? 0 : root.pointHeight
        visible: !root.swapped
    }

    // ── 5. CONFIG — the EaganMatrix's own configuration, re-homed here
    // 2026-08-06 off `InfoView`'s own CONFIG tab. This spans the WHOLE
    // rectangle from the top — not `header.bottom` — giving up only a
    // `navigatorHeight + bandGap` strip under the corner toggle rather
    // than the navigator's and header's full height: seven columns of
    // ~72 rows need every pixel `matrix_view.COLUMN_HEIGHT`'s own budget
    // accounts for. `MatrixPage.qml`'s own `collapsed` reclaims the
    // page header's 52px for exactly this reason — see its own comment.
    MatrixConfigBand {
        id: configView
        objectName: "matrixConfigBand"
        visible: root.configMode
        anchors { top: parent.top; topMargin: root.navigatorHeight + root.bandGap
                  left: parent.left; right: parent.right
                  bottom: parent.bottom }
    }

    // ── 6. FORMULAS — the standalone editor, re-homed here 2026-08-06 off
    // `InfoView`'s own FORMULAS tab. `FormulasView.qml` is unchanged and
    // self-contained — this is a re-parenting, not a rewrite: it already
    // reads `Matrix.formulaList`/`formulaBrowse`/`formulaFields` directly,
    // the same singleton this file addresses everywhere else, so there is
    // no second data path to keep in step.
    //
    // 8px LEFT/RIGHT MARGINS, WHICH `FormulasView.qml` DOES NOT SUPPLY
    // ITSELF: its own content (`facePane`, the bank chips) anchors flush
    // to ITS OWN left edge, because on `InfoView` that edge was already
    // 8px in from the window — `content`'s own `anchors.margins: 8`, one
    // level up. Re-parented straight onto `MatrixEditor`'s own rectangle,
    // which has no such margin (the grid itself runs edge to edge), the
    // SAME zero inset put "formula E" and every axis line flush against
    // the panel's true left edge — legible, MEASURED, but uncomfortably
    // tight, where `MatrixConfigBand` beside it never had the problem
    // (its own `matrixStack` bakes in a 6px margin per column). Restoring
    // the margin here, at the anchor, is the fix that does not touch
    // `FormulasView.qml` itself.
    //
    // `clip: true`, WHICH IT NEVER NEEDED ON `InfoView`: `facePane` (the
    // in-use warning, the write status, the recall note) is anchored from
    // its OWN top only, with no bottom bound, and can genuinely run past
    // its nominal footprint — MEASURED with `--formulas-written`, all
    // three of those lines up at once, past even a 20px bottom margin.
    // `InfoView` gave it enough room that this never showed; on this
    // rectangle it ran straight into `AppShell.qml`'s own `buildStamp`
    // (bottom-left, painted OVER this whole page — `MatrixPage` is a
    // sibling of the stamp now, not a screen the stamp sits behind, so no
    // z-order trick from inside this file can cover it). Clipping is the
    // honest fix: a rare, long-tailed combination of states loses its own
    // last line rather than becoming unreadable laid over the stamp's.
    FormulasView {
        id: formulasView
        objectName: "matrixFormulasBand"
        visible: root.formulasMode
        clip: true
        anchors { top: parent.top; topMargin: root.bandGap
                  left: parent.left; leftMargin: 8
                  right: parent.right; rightMargin: 8
                  bottom: parent.bottom; bottomMargin: 20 }
    }
}
