// MatrixPointBand.qml — the selected patch point, spelt out, in one line.
//
// The grid says `A` in a 93px cell because that is what fits. This says
// `Direct1 → OscFilF1 · row 13 · col 28`, which is what the cell means. It was
// a 67px band carrying MUTE, STEP, SET VALUE and VERIFY until the 2026-08-03
// interaction redesign; the CELL is the control now — a tap opens the value
// picker, a double tap clears — so the band dropped to one line, and the 33px
// it gave up bought the grid its eighth row and the column header its type.
// It is 42 rather than the redesign's 34 since later the same day: the
// modal's reclaimed vertical inset landed here, so the buttons reach 36px
// where 30 was scraping the finger minimum. The spec:
// docs/superpowers/specs/archive/2026-08-03-matrix-editor-interaction-design.md.
//
// WHAT REMAINS ON IT, and why each:
//
//   MUTE     the one per-point edit a tap on the cell cannot say. A single
//            toggle — a labelled button whose colour IS the state reads
//            faster than two half-width segments at this size. IT RIDES THE
//            PICKER TOO (the owner, 2026-08-03: "put mute/unmute onto the
//            value picker"), with CANCEL kept on its LEFT — muting does not
//            choose a value, so the palette stays up through it.
//   HELP     while the palette is up only — the hero row's HELP collapses
//            with the hero, and the picker is exactly where somebody asks
//            what `E` means. Closing help RETURNS to the picker.
//   FORMULA  the one READ this page can ask for, and it is on the band rather
//            than the hero row because it is about the SELECTED CELL where
//            VERIFY and HELP are about the page. A cell says `formula E` and
//            the protocol says nothing more until `ccFormSel` has been sent;
//            this sends it. ~1.4 s and a whole configuration, which is why it
//            is a button — the same argument VERIFY makes. There is NO write
//            beside it, deliberately: every formula this grid can name is one
//            the loaded patch USES, and the only formula write ever made here
//            was safe precisely because nothing referenced it. THREE TAPS,
//            2026-08-05: ask, then open `FormulaFace` (the fuller read
//            `MatrixModuleBox.qml` built first, for a drilled-in module
//            port — linked in here rather than left MODULES-only, since it
//            is exactly as read-only as the one-line summary it sits
//            beside), then CLOSE. `Matrix.formulaDetail` is the state.
//   CANCEL / CLOSE   the way out of the palette and the help view. CANCEL is
//            load-bearing: the picker collapses the hero row (X and all), so
//            this band is the only chrome the palette state has — and it is
//            still the ONLY EXIT: HELP and MUTE change what is showing or
//            what the cell does, never where you are.
//
// WHAT LEFT IT, and where to:
//
//   STEP ±   off the surface by the owner's choice, and NOT out of the code —
//            `ccTask` 88/89 is measured and `Matrix.step`, `haken.nudge_cell*`
//            and `patch_points.stepped` all stand. TODO.md marks the road.
//   the source/target NOTES   to the HELP view. This file used to argue "on
//            screen rather than behind a gesture", and the redesign reverses
//            that DELIBERATELY: a labelled HELP button is not a tooltip nobody
//            knows to ask for — which was the objection the old argument was
//            built on — and it explains every axis rather than only the
//            selected pair. The band's 33px is what funded the eighth row.
//   VERIFY and HELP   to the HERO ROW, which is never hidden. They spent a
//            few hours behind a `⋯` dock here — the redesign's answer to "we
//            could make many of the optional buttons hide behind a dock" —
//            and the owner then asked for exactly the reversal: "because that
//            row isn't hidden ever, expand the ... items into the menubar."
//            The write verdict travelled with VERIFY's edge (`PatchDetail`),
//            which is the dock handle's old job; the spec's postscript
//            records both moves.
//
// NOTHING SELECTED IS A STATE IT DRAWS, and it is the state the page opens in.
// The invitation line is the only thing on screen saying what the view is for,
// and it teaches the GESTURES now — this band has already recorded what an
// empty state that undersells costs (it promised READING, and was believed).

import QtQuick
import Osmose

Item {
    id: band

    readonly property var point: Matrix.selected

    function sectionCategory(section) {
        switch (section) {
        case "master":  return "level"
        case "effects": return "mix"
        case "filter":  return "filter"
        case "bank":    return "tone"
        case "shape":   return "time"
        }
        return ""
    }

    readonly property color hue: {
        var c = sectionCategory(point.section)
        return c !== "" ? Theme.categoryColour(c, false, false) : Theme.inkDim
    }

    // ── WHICH FORMULA, AND IS WHAT WE HOLD ABOUT *THIS* ONE ──────────────
    //
    // THE WHOLE HAZARD IS HERE, IN THREE LINES. `ccFormSel` is a cursor the
    // device keeps, so the instrument will happily describe a formula nobody
    // is looking at — and a block drawn without this comparison would be a
    // reading left on screen describing something else, which is the exact
    // failure `Bridge.stale` exists to prevent everywhere else on the surface.
    //
    // A BINDING AND NOT A MODEL FIELD, on purpose. It reads `Matrix.selected`
    // and `Matrix.formula`, so QML re-evaluates it when EITHER moves; a
    // property that folded the two together would need one notifier emitted
    // from five call sites, and a missed one is `dataChanged(…, roles)`
    // omitting a role — the model right and the delegate never asking again.
    //
    // `point.formula` is 0 for a cell holding an axis, a constant or nothing,
    // and `Matrix.formula.selector` is 0 when nothing is held — so a `0 === 0`
    // must never read as agreement, which is what the first clause is for.
    readonly property int names: point.connected ? point.formula : 0
    readonly property bool formulaKnown:
        names > 0 && Matrix.formula.held && Matrix.formula.selector === names
    readonly property bool formulaReading:
        names > 0 && Matrix.formula.reading && Matrix.formula.selector === names

    // What the lane says, in the four states it has. Where the macros are NOT
    // known the letter stays — it is on the reading, two items to the left —
    // and only what the formula HOLDS goes, which is the rule for every other
    // reading on this surface.
    function formulaLine() {
        if (names <= 0)
            return ""
        if (formulaKnown)
            return Matrix.formula.summary
        if (formulaReading)
            return Matrix.formula.note
        if (Matrix.formula.state === "unanswered"
                || Matrix.formula.state === "refused")
            return Matrix.formula.note
        return "macros not read"
    }

    Rectangle {
        id: well
        anchors.fill: parent
        radius: Theme.radius
        color: Theme.chassis
        border { width: 1; color: Theme.wellEdge }

        // ── Nothing selected: the invitation, which teaches the gestures ─
        Text {
            anchors { left: parent.left; leftMargin: 12
                      verticalCenter: parent.verticalCenter }
            visible: band.point.has !== true
            text: "TAP A CELL TO EDIT IT — DOUBLE-TAP CLEARS A CONNECTION"
            color: Theme.inkFaint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                   letterSpacing: 1.4 }
        }

        // ── ...and what is selected ──────────────────────────────────────
        Row {
            id: identity
            anchors { left: parent.left; leftMargin: 12
                      verticalCenter: parent.verticalCenter }
            visible: band.point.has === true
            spacing: 10

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: band.point.source + "  →  " + band.point.target
                // The TARGET COLUMN's section colour, which is what the cell
                // and the navigator are both drawn in — a row feeds many
                // columns, and the column is what the patch is read against.
                color: band.hue
                font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                       weight: Font.Medium }
            }

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "row " + band.point.row + " · col " + band.point.col
                color: Theme.inkFaint
                font { family: Theme.faceValue; pixelSize: Theme.sizeMicro }
            }

            Text {
                anchors.verticalCenter: parent.verticalCenter
                // An address the dump never mentioned is a cell holding
                // nothing — a legitimate thing to aim at. It says so in words
                // rather than showing the grid's em dash, because at this
                // size a dash reads as a missing binding.
                text: band.point.connected ? band.point.reading
                                           : "nothing here"
                color: band.point.connected ? Theme.ink : Theme.inkFaint
                font { family: Theme.faceValue; pixelSize: Theme.sizeLabel
                       italic: !band.point.connected }
            }

            Text {
                anchors.verticalCenter: parent.verticalCenter
                // MUTE IS A STATE OF THE CONNECTION, not of the value, so it
                // is said beside the value rather than folded into it — the
                // reading side of `haken.CELL_MUTE_BIT`'s split.
                visible: band.point.connected && band.point.muted
                text: "MUTED"
                color: Theme.alert
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 1.4; weight: Font.DemiBold }
            }

            Text {
                anchors.verticalCenter: parent.verticalCenter
                // The grid's orange ring, in words, for the selected point —
                // NOT gated on `connected`, because a CLEARED cell is edited
                // while holding nothing, and that is exactly the cell whose
                // mark most needs an explanation next to it.
                visible: band.point.edited === true
                text: "EDITED"
                color: Theme.edited
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 1.4; weight: Font.DemiBold }
            }
        }

        // ── ...and WHAT THE FORMULA IS, between the two ──────────────────
        //
        // ANCHORED BETWEEN THEM AND NOT APPENDED TO EITHER. A `Row` lays out
        // past its parent quite happily and the `Modal` above this clips, so a
        // long reading appended to `identity` would push this off the panel
        // with no warning and no overflow mark — the trap this file's
        // neighbours already record. Bounded on BOTH sides and elided, it
        // cannot move anything.
        //
        // MEASURED 2026-08-05 on the committed capture, the whole 1264px band:
        // `identity` 12..297.6, this lane 313.6..1038 (724.4 wide), `actions`
        // 1050..1256 — 116 of FORMULA, 6 of gap, 84 of MUTE, and MUTE has not
        // moved a pixel (still 1172). The longest string this lane can hold is
        // `V'  ·  X m90   Y m90   Z m90`, well under 300, so the elide is a
        // backstop rather than the normal case.
        Text {
            objectName: "matrixFormulaLine"
            anchors { left: identity.right; leftMargin: 16
                      right: actions.left; rightMargin: 12
                      verticalCenter: parent.verticalCenter }
            // NOT WHILE THE PALETTE OR THE HELP IS UP. The picker's question
            // is what the cell becomes, and its own row needs the width; the
            // help view answers "what does a formula letter mean" at length,
            // which is the same question one level up.
            visible: !Matrix.picking && !Matrix.helping && text !== ""
            text: band.formulaLine()
            elide: Text.ElideRight
            horizontalAlignment: Text.AlignRight
            color: band.formulaKnown ? Theme.ink
                 : Matrix.formula.state === "unanswered"
                   || Matrix.formula.state === "refused" ? Theme.alert
                 : Theme.inkFaint
            font { family: Theme.faceValue; pixelSize: Theme.sizeLabel
                   italic: !band.formulaKnown }
        }

        // ── The right side: three states, one occupant each ──────────────
        //
        // RIGHT-ANCHORED TO THE PAGE CLUSTER'S OWN DIVIDER, NOT TO THE
        // BAND'S EDGE, since 2026-08-07 — except while picking, when the
        // cluster hides and CANCEL/pickHelp need the room it gave up. A
        // conditional anchor rather than a fixed one: anchoring here always
        // to the divider would reserve ~350px of dead space behind CANCEL
        // during picking, since the (invisible) divider and cluster still
        // hold their own geometry when `visible: false`.

        Row {
            id: actions
            anchors { right: Matrix.picking ? parent.right : pageClusterDivider.left
                      rightMargin: Matrix.picking ? 8 : 12
                      verticalCenter: parent.verticalCenter }
            spacing: 6

            // ── "?" — what IS this row, what IS this column ──────────────
            //
            // The context-help chip (A1 + T1, docs/superpowers/specs/
            // 2026-08-09-context-help-access-design.md, context 1). It sits
            // in THIS group — the cell verbs, left of the divider — because
            // "what is Direct1, what is OscFilF1" is a question about the
            // SELECTED CELL, exactly the argument that put FORMULA here and
            // VERIFY on the page cluster. The page cluster's own HELP keeps
            // its job unchanged: page scope, the whole reference — the chip
            // and the button are ONE system at two scopes, never two
            // systems. `Matrix.selectedHelpTopic` is the model's own
            // derivation of the pair, so no name is re-slugged here.
            HelpChip {
                objectName: "matrixCellHelpChip"
                // The same guards as FORMULA: a selected cell (MUTE's own
                // `has` check), and neither the palette nor the help
                // already up — the picker has its own labelled HELP, and
                // during help the question is answered.
                visible: !Matrix.helping && !Matrix.picking
                         && band.point.has === true
                anchors.verticalCenter: parent.verticalCenter
                side: 36
                topic: Matrix.selectedHelpTopic
            }

            // Where CLOSE goes, named — only when it goes somewhere other
            // than the grid, because "returns to the page you are looking
            // at" is noise. The model words the fact (`helpReturn`); this
            // only spells it.
            Text {
                objectName: "matrixHelpReturnNote"
                visible: Matrix.helping && Matrix.helpReturn !== ""
                anchors.verticalCenter: parent.verticalCenter
                text: Matrix.helpReturn === "picker"
                      ? "CLOSE RETURNS TO THE PICKER"
                      : Matrix.helpReturn === "formulas"
                        ? "CLOSE RETURNS TO THE FORMULA EDITOR"
                        : "CLOSE RETURNS TO CONFIG"
                color: Theme.inkFaint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 1.2 }
            }

            // While the palette is up: HELP first, because the palette is
            // where somebody meets a letter they cannot name and the hero
            // row's HELP is collapsed with the hero. `beginHelp` remembers it
            // was entered from the picker and CLOSE returns there — see
            // `Matrix.cancelHelp` — so this is a detour and never an exit.
            Rectangle {
                objectName: "matrixPickHelp"
                visible: Matrix.picking
                anchors.verticalCenter: parent.verticalCenter
                width: 96
                height: 36
                radius: Theme.radius
                color: Theme.pressed(Theme.chassis, pickHelpTap.pressed)
                border { width: 1; color: Theme.wellEdge }

                Text {
                    anchors.centerIn: parent
                    text: "HELP"
                    color: Theme.inkDim
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 1.6; weight: Font.DemiBold }
                }

                TapHandler {
                    id: pickHelpTap
                    onTapped: Matrix.beginHelp()
                }
            }

            // CANCEL IS GONE, 2026-08-09 — the owner's own words: "remove
            // cancel and make the X return to the matrix." The window's own
            // × (`MatrixWindowChrome.qml`) is the ONE way out now, whatever
            // is up: it steps back ONE overlay at a time (picker -> GRID,
            // never straight past it) rather than always closing the whole
            // window, which is what makes reopening the window never resume
            // on a stale picker any more. This band no longer needs its own
            // exit for the picker at all.

            // HELP keeps its own labelled CLOSE, unlike CANCEL above — the
            // owner asked only about the picker's own exit, and this one is
            // still the more visible, closer-at-hand of the two ways out
            // (× is a small corner button; this is a labelled 96px one
            // right where a reader who just asked "what does E mean" is
            // already looking). × still works here too, stepping back to
            // whatever HELP was opened from (the grid, or the picker).
            Rectangle {
                objectName: "matrixHelpClose"
                visible: Matrix.helping
                anchors.verticalCenter: parent.verticalCenter
                width: 96
                height: 36
                radius: Theme.radius
                color: Theme.pressed(Theme.chassis, helpCloseTap.pressed)
                border { width: 1; color: Theme.wellEdge }

                Text {
                    anchors.centerIn: parent
                    text: "CLOSE"
                    color: Theme.inkDim
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 1.6; weight: Font.DemiBold }
                }

                TapHandler {
                    id: helpCloseTap
                    onTapped: Matrix.cancelHelp()
                }
            }

            // ── FORMULA — the one READ this page can ask the device for ──
            //
            // ONLY OVER A CELL THAT NAMES ONE, because the selector IS the
            // cell's value and there is nothing to ask about otherwise — and
            // a `ccFormSel` aimed at a formula nobody is looking at would
            // leave the device holding that cursor for the rest of the
            // preset, which is +79 sData pairs on every dump until the next
            // recall clears it.
            //
            // ITS EDGE WEARS THE VERDICT, exactly as VERIFY's does on the
            // hero row: the reply is a whole configuration ~1.4 s away, so
            // the button has to say whether the question is still open.
            // NAMED — see docs/TRAPS_SURFACE.md "A `border` group crosses to
            // Python as a `QQuickPen` and cannot be read".
            Rectangle {
                id: formula
                objectName: "matrixFormula"
                visible: !Matrix.helping && !Matrix.picking
                         && band.names > 0
                enabled: !band.formulaReading
                anchors.verticalCenter: parent.verticalCenter
                width: 116
                height: 36
                radius: Theme.radius

                // WHETHER THERE IS A VERDICT AT ALL, as a BOOLEAN rather than
                // as `verdict === Theme.wellEdge`.
                //
                // THAT COMPARISON WORKS — checked rather than assumed, this
                // Qt compares two `color` values by value and the resting edge
                // really did come back 1px. It is avoided anyway, because it
                // makes the WIDTH depend on two colours being distinguishable
                // instead of on the state: the day a verdict colour equalled
                // `wellEdge` the edge would silently stop thickening, and the
                // width and the colour would be answering different questions.
                // VERIFY on the hero row keys off `Matrix.writeState`, a
                // string, for the same reason.
                readonly property bool speaking:
                    band.formulaKnown || band.formulaReading
                    || Matrix.formula.state === "unanswered"
                    || Matrix.formula.state === "refused"
                readonly property color verdict:
                    band.formulaKnown ? Theme.statusColour("live")
                  : band.formulaReading ? Theme.coral
                  : Matrix.formula.state === "unanswered"
                    || Matrix.formula.state === "refused" ? Theme.alert
                  : Theme.wellEdge
                readonly property int edgeWidth: speaking ? 2 : 1
                readonly property color edgeColour: verdict

                color: Theme.pressed(
                    band.formulaKnown ? Theme.washed(formula.verdict, 0.20)
                                      : Theme.chassis,
                    formulaTap.pressed)
                border { width: formula.edgeWidth; color: formula.edgeColour }
                opacity: enabled ? 1 : 0.55

                Text {
                    anchors.centerIn: parent
                    text: Matrix.formulaDetail ? "CLOSE"
                        : band.formulaReading ? "READING…" : "FORMULA"
                    color: band.formulaKnown ? Theme.ink : Theme.inkDim
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 1.6
                           weight: band.formulaKnown ? Font.DemiBold
                                                     : Font.Normal }
                }

                TapHandler {
                    id: formulaTap
                    // THREE STATES, ONE BUTTON, THE SAME PROGRESSION A READ
                    // NATURALLY MAKES: ask (nothing known yet), read the
                    // fuller face once the answer is in (§3.4's own,
                    // reachable from the grid since 2026-08-05), close it.
                    // THE MODEL PICKS THE SELECTOR for the ask, not this —
                    // it reads the selected cell's own value, so there is no
                    // way to ask about a formula other than the one the band
                    // is describing.
                    onTapped: {
                        if (Matrix.formulaDetail)
                            Matrix.cancelFormulaDetail()
                        else if (band.formulaKnown)
                            Matrix.beginFormulaDetail()
                        else
                            Matrix.readFormula()
                    }
                }
            }

            // ── MUTE, the one per-point edit the cell's tap cannot say ───
            //
            // `matSetMute`/`matClrMute` against the cell's own address — the
            // form the Haken Editor's source attests, never `+64` in a value.
            // Only a real connection can be muted: an empty cell has nothing
            // to silence, and `matSetMute` on one is a message whose effect
            // nobody has measured.
            //
            // ON THE PICKER TOO, since 2026-08-03 ("put mute/unmute onto the
            // value picker"), and the empty-cell rule DECIDES what it does
            // there: the picker is how a connection is CREATED, so it is
            // routinely open on a cell that is empty right now — and over one
            // MUTE is DISABLED for the picker's whole life, because choosing
            // a value is what closes the picker. The moment a value commits,
            // the grid returns and this same toggle is enabled against the
            // pending connection. Muting a CONNECTED cell from the picker
            // leaves the palette up: a mute chooses no value, and the band's
            // own MUTED tag is the feedback.
            Rectangle {
                id: mute
                objectName: "matrixMute"
                visible: !Matrix.helping && band.point.has === true
                enabled: band.point.connected
                anchors.verticalCenter: parent.verticalCenter
                width: 84
                height: 36
                radius: Theme.radius

                // NAMED — see docs/TRAPS_SURFACE.md "A `border` group crosses
                // to Python as a `QQuickPen` and cannot be read".
                readonly property bool engaged: band.point.muted === true
                readonly property color mark:
                    engaged ? Theme.alert : Theme.wellEdge
                // THE ALERT COLOUR BELONGS TO THE MUTED STATE and not to the
                // press: red marks the state worth noticing, and an open
                // connection is the resting state of every patch point there
                // is. OPAQUE AT REST — see docs/TRAPS_SURFACE.md "Theme.
                // pressed() returns an OPAQUE colour".
                color: Theme.pressed(
                    engaged ? Theme.washed(Theme.alert, 0.22) : Theme.chassis,
                    muteTap.pressed)
                border { width: mute.engaged ? 2 : 1; color: mute.mark }
                opacity: band.point.connected ? 1 : 0.35

                Text {
                    anchors.centerIn: parent
                    text: "MUTE"
                    color: mute.engaged ? Theme.ink : Theme.inkDim
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 1.6
                           weight: mute.engaged ? Font.DemiBold : Font.Normal }
                }

                TapHandler {
                    id: muteTap
                    onTapped: Matrix.setMute(!band.point.muted)
                }
            }

            // THE DOCK USED TO END THE ROW — a 44px `⋯` handle hiding VERIFY
            // and HELP, its edge wearing the write verdict. Removed the same
            // day it landed: the two buttons live on the hero row now and
            // VERIFY's own edge wears the verdict there (`PatchDetail.qml`),
            // so nothing here carries it any more. See the file header.
        }

        // ── The page cluster — RESET, HELP, VERIFY, PARK ─────────────────
        //
        // RELOCATED HERE 2026-08-07 off `MatrixPage.qml`'s own 52px header
        // (docs/superpowers/specs/archive/2026-08-07-matrix-window-declutter-
        // design.md), which shrank to a 36px nav band with no room left for
        // five two-line buttons. Docked at THIS band's own right edge,
        // behind a hairline divider from `actions`' cell-level verbs — the
        // order is deliberate: FORMULA and MUTE address the SELECTED CELL,
        // these four address the PAGE, and the divider is the one visible
        // fact that separates the two vocabularies now that both live on
        // the same 1264px strip.
        //
        // 34px TALL AND SINGLE-LINE, DOWN FROM 42px TWO-LINE. Every subtext
        // this dropped — VERIFY's "a whole dump", PARK's "N parked" —
        // becomes border colour and an inline count instead: the owner's
        // own trade, and the design document's own ledger states what each
        // one became. RESET's "stored state unknown" collapses into its
        // ordinary disabled look (`CurrentPreset.canRestore` is already
        // exactly `address.placed`, so an unplaced or unknown preset was
        // ALREADY disabling RESET before this move — nothing new needed
        // there, only the subtext explaining WHY is gone).
        //
        // VISIBLE WHENEVER THE BAND ITSELF IS: `MatrixEditor.qml` already
        // collapses `MatrixPointBand` to nothing while CONFIG/FORMULAS/
        // MODULES hold the grid's rectangle (`root.swapped`), so this
        // cluster needs no second copy of that guard — only `Matrix.picking`
        // is asked here, because the point band ITSELF stays up (showing
        // CANCEL/MUTE) while the palette is open, and these five page-level
        // verbs address nothing the palette is doing.
        Rectangle {
            id: pageClusterDivider
            visible: !Matrix.picking
            anchors { verticalCenter: parent.verticalCenter; right: pageCluster.left
                      rightMargin: 12 }
            width: 1
            height: 28
            color: Theme.wellEdge
        }

        Row {
            id: pageCluster
            objectName: "matrixPageCluster"
            visible: !Matrix.picking
            anchors { right: parent.right; rightMargin: 8
                      verticalCenter: parent.verticalCenter }
            spacing: 6

            Rectangle {
                objectName: "detailRestore"
                width: 88
                height: 34
                radius: Theme.radius
                opacity: CurrentPreset.canRestore ? 1 : 0.4
                color: Theme.chassis
                border { width: 1; color: Theme.wellEdge }

                Text {
                    anchors.centerIn: parent
                    text: Matrix.baselineKnown && Matrix.editedCount > 0
                          ? "RESET · " + Matrix.editedCount : "RESET"
                    // THREE STATES IN ONE COLOUR CHANNEL, since the 34px
                    // single-line button has no room left for "stored state
                    // unknown"'s own words (dropped along with every other
                    // subtext this cluster shed — see the block comment
                    // above). Edited (orange) and clean-against-a-known-
                    // baseline (`inkDim`, the ordinary label colour) were
                    // already distinguished by the inline count; UNKNOWN
                    // baseline gets the one channel left, `inkFaint` — a
                    // visibly DIMMER label than the clean state's, so
                    // "nothing to report" and "nothing IS known" do not
                    // collapse into the identical pixels `CurrentPreset.
                    // canRestore`'s own opacity would otherwise leave them
                    // as.
                    color: Matrix.baselineKnown && Matrix.editedCount > 0
                           ? Theme.edited
                           : Matrix.baselineKnown ? Theme.inkDim : Theme.inkFaint
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 1.2; weight: Font.DemiBold }
                }

                TapHandler {
                    enabled: CurrentPreset.canRestore
                    onTapped: Library.selectPreset(CurrentPreset.address.bank,
                                                   CurrentPreset.address.program)
                }
            }

            Rectangle {
                objectName: "matrixHelpButton"
                width: 64
                height: 34
                radius: Theme.radius
                color: Theme.pressed(
                    Matrix.helping ? Theme.washed(Theme.ink, 0.10) : Theme.chassis,
                    pageHelpTap.pressed)
                border { width: Matrix.helping ? 2 : 1
                         color: Matrix.helping ? Theme.inkDim : Theme.wellEdge }

                Text {
                    anchors.centerIn: parent
                    text: "HELP"
                    color: Matrix.helping ? Theme.ink : Theme.inkDim
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 1.2; weight: Font.DemiBold }
                }

                TapHandler {
                    id: pageHelpTap
                    onTapped: Matrix.helping ? Matrix.cancelHelp()
                                             : Matrix.beginHelp()
                }
            }

            Rectangle {
                id: pageVerify
                objectName: "matrixVerify"
                width: 84
                height: 34
                radius: Theme.radius

                readonly property color verdict:
                    Matrix.writeState === "confirmed" ? Theme.statusColour("live")
                  : Matrix.writeState === "disagreed" ? Theme.alert
                  : Matrix.writeState === "verifying" ? Theme.coral
                  : Theme.wellEdge
                readonly property int edgeWidth:
                    Matrix.writeState === "idle" ? 1 : 2
                readonly property color edgeColour: verdict

                color: Theme.pressed(
                    Matrix.writeState === "confirmed"
                        || Matrix.writeState === "disagreed"
                    ? Theme.washed(pageVerify.verdict, 0.24) : Theme.chassis,
                    pageVerifyTap.pressed)
                border { width: pageVerify.edgeWidth; color: pageVerify.edgeColour }

                Text {
                    anchors.centerIn: parent
                    text: Matrix.writeState === "verifying" ? "READING…" : "VERIFY"
                    color: Theme.ink
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 1.2; weight: Font.DemiBold }
                }

                TapHandler { id: pageVerifyTap; onTapped: Matrix.verify() }
            }

            Rectangle {
                objectName: "matrixStashButton"
                width: 80
                height: 34
                radius: Theme.radius
                color: Theme.pressed(
                    Matrix.stashing ? Theme.washed(Theme.ink, 0.10)
                                    : Theme.chassis,
                    pageStashTap.pressed)
                border { width: Matrix.stashing ? 2 : 1
                         color: Matrix.stashing ? Theme.inkDim : Theme.wellEdge }

                Text {
                    anchors.centerIn: parent
                    text: Stash.count > 0 ? "PARK · " + Stash.count : "PARK"
                    color: Matrix.stashing ? Theme.ink : Theme.inkDim
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 1.2; weight: Font.DemiBold }
                }

                TapHandler {
                    id: pageStashTap
                    onTapped: {
                        if (Matrix.stashing) {
                            Matrix.cancelStash()
                        } else if (Stash.count > 0) {
                            Matrix.beginStash()
                        } else {
                            Stash.push()
                        }
                    }
                }

                TapHandler {
                    acceptedButtons: Qt.LeftButton
                    longPressThreshold: 0.5
                    onLongPressed: Stash.push()
                }
            }
        }
    }
}
