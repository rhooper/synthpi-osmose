// Diagnostics.qml — the provenance, and the LOG/WIRE toggle. What did the
// last capture actually say.
//
// GlobalView's DIAGNOSTICS segment, verbatim content lifted out of
// PatchDetail.qml's old INFO band 2026-08-06
// (docs/superpowers/specs/archive/2026-08-06-global-nav-design.md §3.3) — the SAME
// component, given more room than the 1272x392 modal gave it, since
// GlobalView is the whole 1280x400 surface rather than a box inside it.
// Nothing about what any line here READS changed in the move; only the
// CONTAINER did, exactly as the design doc's own words put it: this is a
// merge of the DOOR and not of the two questions DEVICE and DIAGNOSTICS ask.
//
// `id: info` stays, rather than becoming `root`, because every reference
// inside this file was already written against that name and renaming forty
// of them for a file split would be all of the churn for nothing anybody can
// see — the same argument `PatchDetail.qml`'s own header makes about
// `detailView`'s ids.
//
// SIZING: no `anchors` of its own. `GlobalView` fills this in with
// `anchors.fill: parent` (plus its own margins) exactly as `PatchDetail.qml`
// used to size the identical content off `hero.bottom` — the arithmetic
// below (`provenanceWidth`, `sidePane.listTop`) is read off `width`/`height`
// either way and does not care which parent is providing them.

import QtQuick 2.15
import Osmose 1.0

Item {
    id: info
    objectName: "detailInfoBand"

    readonly property var patch: CurrentPreset.patch
    readonly property bool read: patch.messages !== undefined
                                 && patch.messages > 0

    // WHICH INSTRUMENT, RUNNING WHAT — the first thing about a capture.
    // The Osmose answers no discovery request, so a dump is the ONLY
    // place this exists — and the two silences are different states and
    // must not share a wording. "not yet stated" is the session before
    // any dump has been collected: nothing has arrived and there is
    // nothing to ask, which is the panel's state for the first second
    // and a half of every connection. "not stated in this capture" is a
    // dump that decoded perfectly WITHOUT the identity CCs — normal for
    // a collection the device volunteered, which opens on the first
    // `ccStream` and the identity precedes it. Neither is drawn as a
    // value, because neither is one.
    function accountOfTheInstrument() {
        if (!info.read)
            return "not yet stated"
        return info.patch.identity !== undefined
               && info.patch.identity !== ""
             ? info.patch.identity
             : "not stated in this capture"
    }

    function accountOfTheDump() {
        if (!info.read)
            return "no dump read yet"
        return info.patch.messages + " messages  ·  streams "
             + (info.patch.streams || []).join(" ")
             + "  ·  " + (info.patch.complete ? "complete" : "TRUNCATED")
    }

    // How much of the CONFIGURATION could be NAMED, which is the entire
    // value of the CONFIG page: 72 of 72 means it is showing the
    // configuration, anything less means it is showing part of it.
    function accountOfTheMatrix() {
        if (!info.read)
            return "—"
        var line = info.patch.matrix + " matrix ids  ·  "
                 + info.patch.matrixNamed + " named  ·  "
                 + (info.patch.formula > 0
                    ? info.patch.formula + " formula ids"
                    : "no formula reported")
        if (info.patch.matrixDropped > 0)
            line += "  ·  " + info.patch.matrixDropped + " WOULD NOT FIT"
        return line
    }

    // ...and how much of the PATCH there IS. The device transmits only the
    // points that are wired, so there is no denominator in the dump to
    // state it against — it counts what is there and says how much of it is
    // SILENT, which is the one fact the badge deliberately cannot show.
    //
    // IT DOES NOT HANG OFF `read`, WHICH THE OTHER TWO DO. `read` asks
    // whether a DUMP has been collected, and what became of a WRITE is a
    // fact about the write — so a note that only appeared once a dump had
    // arrived would be hidden in exactly the state somebody has just done
    // something in.
    function accountOfThePatch() {
        var s = Matrix.summary
        if (s.stated === 0)
            return "no patch points read yet"
        var line = s.connections + " patch point"
                 + (s.connections === 1 ? "" : "s") + "  ·  "
                 + s.rows + " source" + (s.rows === 1 ? "" : "s") + " into "
                 + s.columns + " column" + (s.columns === 1 ? "" : "s")
        if (s.muted > 0)
            line += "  ·  " + s.muted + " MUTED"
        return line
    }

    // The provenance keeps the LEFT of the band; the log viewer below
    // takes the rest. 0.62 is MEASURED, not round: the widest account
    // line — THE DUMP's "943 messages · streams 0 1 5 6 12 14 15 20 ·
    // complete" at the committed capture — wants 583px after the 184px
    // caption column, and 0.62 of the 1256px band leaves it 595. The
    // value texts are clamped and elide as the backstop, but eliding THIS
    // line costs its last word, which is `complete`/`TRUNCATED` — the one
    // word the whole DIAGNOSTICS view exists to show — so the split is
    // sized so the backstop is never earning its keep at the known-widest
    // state. The log keeps the ~460px that shows a line's head: time,
    // level, tag, and most of the message, with the tail elided.
    readonly property real provenanceWidth: Math.round(width * 0.62)

    Column {
        id: provenance
        anchors { left: parent.left; top: parent.top }
        width: info.provenanceWidth
        spacing: 10

        // An explicit Row rather than a fifth entry in the Repeater's
        // model, for the reason CONTROL TEXT below is one: the value Text
        // carries an objectName so a test can assert the identity reached
        // the DRAWN item — this project's standing lesson being that a
        // test asserting about a model can never tell you the model is
        // connected to anything. Same caption/value shape as the
        // delegates beside it, and first, because which instrument
        // running what firmware is the first thing about a capture.
        Row {
            spacing: 14

            Text {
                width: 170
                horizontalAlignment: Text.AlignRight
                text: "THE INSTRUMENT"
                color: Theme.inkFaint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 1.4; weight: Font.DemiBold }
            }

            Text {
                objectName: "detailInstrument"
                // CLAMPED to the provenance pane. A Row lays out past its
                // parent quite happily, and before the log pane existed
                // there was nothing to the right for these lines to draw
                // over — the render showed "complete" sitting inside the
                // log the moment the pane arrived.
                width: info.provenanceWidth - 170 - 14
                elide: Text.ElideRight
                text: info.accountOfTheInstrument()
                color: Theme.inkDim
                font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
            }
        }

        Repeater {
            model: [
                { "caption": "THE DUMP",   "text": info.accountOfTheDump(),
                  "alert": info.read && !info.patch.complete },
                { "caption": "THE CONFIGURATION", "text": info.accountOfTheMatrix(),
                  "alert": info.read && info.patch.matrixDropped > 0 },
                { "caption": "THE PATCH",  "text": info.accountOfThePatch(),
                  "alert": false },
                { "caption": "THE LAST WRITE",
                  "text": Matrix.writeNote !== "" ? Matrix.writeNote
                                                  : "nothing written this session",
                  "alert": Matrix.writeState === "disagreed"
                           || Matrix.writeState === "refused" },
                // ── HOW MUCH OF THE LIBRARY HAS BEEN SCANNED ─────────
                //
                // Missing from this pane entirely until now — the only
                // place any of `Library`'s own scan counts showed was
                // `DeviceMenu`'s PRESETS row, behind the wordmark, two
                // taps from here. Same wording as that row (`N known ·
                // N unscanned`/`all scanned` · `N empty`) so the two
                // never disagree about the same numbers in different
                // words. NOT gated on `info.read`, for `THE PATCH`'s own
                // reason above: the library's scan state is a fact fed
                // by the SCANNER over time, not by the capture on screen.
                { "caption": "THE LIBRARY",
                  "text": Library.totalCount + " known"
                        + (Library.unscannedCount > 0
                           ? "  ·  " + Library.unscannedCount + " unscanned"
                           : "  ·  all scanned")
                        + (Library.emptyCount > 0
                           ? "  ·  " + Library.emptyCount + " empty" : ""),
                  "alert": Library.unscannedCount > 0 },
                // ── WHO ELSE IS DRIVING THIS PANEL ──────────────────
                //
                // Where the header's REMOTE badge lands, and the only
                // place a person standing at the instrument can learn
                // either half of it: who is attached, and WHERE THE
                // SOCKET IS. The startup banner has the path, and the
                // banner is in an `~/.xsession-errors` that needs ssh —
                // which is exactly the thing somebody at the panel has
                // not got.
                //
                // It is `alert` when the instrument is HELD, because
                // that is the state in which the panel's own controls
                // are not reaching the instrument — the one fact on
                // this page a player would otherwise diagnose as a
                // broken cable.
                { "caption": "REMOTE CONTROL",
                  "text": Remote.summary,
                  "alert": Remote.badge !== "" },
                { "caption": "THE SOCKET",
                  "text": Remote.endpoint !== "" ? Remote.endpoint
                                                 : "not listening",
                  "alert": false }
            ]

            Row {
                id: line
                required property var modelData
                spacing: 14

                Text {
                    width: 170
                    horizontalAlignment: Text.AlignRight
                    text: line.modelData.caption
                    color: Theme.inkFaint
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 1.4; weight: Font.DemiBold }
                }

                Text {
                    // Clamped like the identity line above, and for the
                    // same reason: the longest of these — THE DUMP's
                    // stream list — reached into the log pane unclamped.
                    width: info.provenanceWidth - 170 - 14
                    elide: Text.ElideRight
                    text: line.modelData.text
                    color: line.modelData.alert ? Theme.alert : Theme.inkDim
                    font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
                }
            }
        }

        // ── The control text, verbatim ───────────────────────────────
        //
        // The single string the name, author, tags and all six macro
        // labels were parsed out of, INCLUDING the parts the parser did not
        // recognise. It is here rather than folded into the fields above
        // for a reason this project has already been bitten by: Haken's own
        // `opeal.mid` ships `C=CL_FG.Bonneau\nG.Bonneau` — the credit run
        // into the tag list with the `A=` gone — and the Osmose transmits
        // the control text unaltered. The parsed view cannot show that; the
        // raw bytes are the only place a malformation is visible.
        //
        // WRAPPED, WHERE IT USED TO ELIDE FROM THE MIDDLE. Eliding from the
        // middle was right for a strip, because the interesting parts are
        // at both ends — the macro assignments open it and `C=`/`A=` close
        // it. On a page there is room for all of it, and there is nothing
        // to choose between.
        Item { width: 1; height: 4 }

        Row {
            spacing: 14

            Text {
                width: 170
                horizontalAlignment: Text.AlignRight
                text: "CONTROL TEXT"
                color: Theme.inkFaint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       letterSpacing: 1.4; weight: Font.DemiBold }
            }

            Text {
                objectName: "detailControlText"
                width: info.provenanceWidth - 170 - 14
                text: info.patch.text !== undefined && info.patch.text !== ""
                      ? info.patch.text : "—"
                wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                maximumLineCount: 6
                elide: Text.ElideRight
                color: Theme.inkFaint
                font { family: Theme.faceValue; pixelSize: Theme.sizeMicro }
            }
        }
    }

    // ── The right-hand pane: TWO accounts, one at a time ─────────────
    //
    // LOG is what the APP said; WIRE is what crossed the CABLE. They are
    // different questions about the same second and the pane names both,
    // which is why the caption became a pair of segments rather than a
    // heading.
    //
    // ONE AT A TIME, AND THAT IS AN ARITHMETIC DECISION RATHER THAN A
    // TASTE ONE. The provenance column takes ~62% of the band's width
    // (measured — see `provenanceWidth`), which leaves this pane the rest.
    // Splitting it vertically was tried on paper first: a WIRE pane needs a
    // 30px caption row and a 30px filter strip before it draws anything, so
    // the two lists would come out far shorter than either deserves. What
    // is lost is reading the two SIDE BY SIDE, and that loss is bounded:
    // `scripts/ring.py read FILE --at 15:42:37.358 --window 2`
    // answers exactly that question against a dumped ring, off the wall
    // clock both panes print. What only the panel can answer is *what is
    // happening right now*, and for that one pane at a time with a one-tap
    // switch is the whole of it.
    //
    // The empty states and the scroll hints are SIBLINGS of their lists,
    // never children — a Flickable's default property would scroll them
    // away with the rows they describe — and the pane's height comes from
    // its anchors rather than its content, so a notice has somewhere real
    // to sit in the one state it renders.
    Item {
        id: sidePane
        objectName: "detailSidePane"
        anchors { left: provenance.right; leftMargin: 18; right: parent.right
                  top: parent.top; bottom: parent.bottom }

        //: `log` or `wire`, off `ViewState` — see `DETAIL_PANES` for why it
        //: is a model property and not a local one, and for where the
        //: reset to LOG lives (the header's FAULT flash opens this view,
        //: and a fault must not land on a pane showing MIDI).
        readonly property bool onWire: ViewState.detailPane === "wire"
        readonly property var paneChoices: [
            { "id": "log", "label": "LOG" },
            { "id": "wire", "label": "WIRE" }]
        //: Where either list starts. A NUMBER rather than a conditional
        //: anchor, so the two lists are anchored identically and neither
        //: can move without the other. 30 is a chip, 6 is the gap.
        readonly property real listTop: onWire ? 30 + 6 + 30 + 6 : 30 + 6

        Row {
            id: paneTabs
            anchors { left: parent.left; top: parent.top }
            spacing: 6

            Repeater {
                model: sidePane.paneChoices

                Rectangle {
                    id: paneTab
                    objectName: "detailPaneSegment"
                    required property int index
                    // Indexed rather than `modelData`, for the reason the
                    // view segments above are: a `required property var
                    // modelData` in a delegate nested in another
                    // Repeater's delegate can resolve to the OUTER one.
                    readonly property var entry: sidePane.paneChoices[index]
                    readonly property bool on:
                        ViewState.detailPane === entry.id

                    width: 62
                    height: 30
                    radius: Theme.radius
                    color: Theme.pressed(
                        on ? Theme.washed(Theme.coral, 0.22) : Theme.chassis,
                        tabTap.pressed)
                    readonly property color mark:
                        on ? Theme.coral : Theme.wellEdge
                    border { width: paneTab.on ? 2 : 1; color: paneTab.mark }

                    Text {
                        anchors.centerIn: parent
                        text: paneTab.entry.label
                        color: paneTab.on ? Theme.ink : Theme.inkDim
                        font { family: Theme.faceLabel
                               pixelSize: Theme.sizeMicro
                               letterSpacing: 1.4
                               weight: paneTab.on ? Font.DemiBold
                                                  : Font.Normal }
                    }

                    TapHandler {
                        id: tabTap
                        onTapped: ViewState.detailPane = paneTab.entry.id
                    }
                }
            }
        }

        // WHAT THE PANE IS HOLDING, on the caption row's right. On WIRE it
        // is the two rates — see `Wire.status` for why both — and on LOG
        // it is the line count, which is the same fact in the same place.
        Text {
            objectName: "detailPaneStatus"
            anchors { left: paneTabs.right; leftMargin: 10
                      right: parent.right; rightMargin: 8
                      verticalCenter: paneTabs.verticalCenter }
            horizontalAlignment: Text.AlignRight
            elide: Text.ElideLeft
            text: sidePane.onWire ? Wire.status
                                  : Log.count + " lines · newest first"
            color: Theme.inkFaint
            font { family: Theme.faceValue; pixelSize: Theme.sizeMicro }
        }

        // ── The WIRE pane's four filters ─────────────────────────────
        //
        // WITHOUT THESE THE PANE CANNOT BE LOOKED AT, which is the reason
        // they are here rather than deferred: idle traffic alone is ~65
        // messages a second and playing is ~450, so an unfiltered list
        // inserts seven rows per frame. `NO BULK` is the default and the
        // one that does the work — it drops ch16 `sData`, which is 290 of
        // a 943-message configuration dump.
        //
        // A ROW LAYS OUT PAST ITS PARENT QUITE HAPPILY, so a fifth chip
        // would simply not be on screen. The widths below sum to 338 of
        // the pane's own width and `test_wire_view.py::
        // test_the_filter_strip_fits_the_pane` is what says so after a font
        // change rather than before one.
        Row {
            id: wireChips
            visible: sidePane.onWire
            anchors { left: parent.left; top: paneTabs.bottom; topMargin: 6 }
            spacing: 6

            WireChip {
                objectName: "wirePause"
                width: 58
                label: "PAUSE"
                engaged: Wire.paused
                onTapped: Wire.paused = !Wire.paused
            }
            WireChip {
                objectName: "wireDirection"
                width: 62
                label: Wire.directionLabel
                engaged: Wire.directionLabel !== "IN OUT"
                onTapped: Wire.cycleDirection()
            }
            WireChip {
                objectName: "wirePort"
                width: 82
                label: Wire.portLabel
                engaged: Wire.portLabel !== "ALL PORTS"
                onTapped: Wire.cyclePort()
            }
            WireChip {
                objectName: "wireChannel"
                width: 68
                label: Wire.channelLabel
                engaged: Wire.channelLabel !== "CH ALL"
                onTapped: Wire.cycleChannel()
            }
            WireChip {
                objectName: "wireKind"
                width: 68
                label: Wire.kindLabel
                engaged: Wire.kindLabel !== "ALL"
                onTapped: Wire.cycleKind()
            }
        }

        // ── LOG: the appliance's only readable account of itself ─────
        //
        // Everything the app says goes to a stderr nobody standing at the
        // instrument can see — lightdm truncates it per session and the
        // panel cannot be screenshotted over ssh — so until this pane
        // existed, a throwing QML binding was invisible from the front
        // (`Library.recall`'s TypeError, B5 to 2026-08-03: every press of
        // RESTORE, and the only symptom was a modal that did not shut).
        // The most recent 1,000 lines, NEWEST FIRST — `Log` orders
        // RECORDS, not lines, so a traceback still reads top-down — live,
        // because the model drains its ring on every tick and inserts at
        // row 0, which is on screen whenever the view rests at its top.
        ListView {
            id: logList
            objectName: "detailLogList"
            visible: !sidePane.onWire
            anchors { left: parent.left; right: parent.right; rightMargin: 8
                      top: parent.top; topMargin: sidePane.listTop
                      bottom: parent.bottom }
            clip: true
            model: Log

            // A CHEAP delegate, priced for the Pi: one Text, no
            // Rectangle, a FIXED height (the Pi measures text differently
            // from the Mac, and 1,000 derived heights would each be a
            // layout question). The model holds 1,000 rows; a ListView
            // instantiates only the ~19 in the viewport plus its cache,
            // so the row count costs memory in the model and not
            // delegates in the scene.
            delegate: Text {
                required property var model
                width: ListView.view ? ListView.view.width : 0
                height: 15
                text: model.line
                elide: Text.ElideRight
                color: model.fault ? Theme.alert
                     : model.level === "WARN" ? Theme.statusColour("busy")
                     : model.level === "DEBUG" ? Theme.inkFaint
                     : Theme.inkDim
                font { family: Theme.faceValue; pixelSize: Theme.sizeMicro }
            }
        }

        // `needed &&`, NOT a bare condition. Overriding `visible` REPLACES
        // the component's own `visible: needed`, and a hint that ignores
        // it draws a full-height bar over a list that entirely fits —
        // which says "there is more below" in exactly the case where there
        // is not. Caught by LOOKING at the render, one pane over.
        ScrollHint {
            visible: needed && !sidePane.onWire
            anchors { right: parent.right
                      top: logList.top; bottom: logList.bottom }
            target: logList
        }

        Text {
            visible: !sidePane.onWire && logList.count === 0
            anchors { left: parent.left; top: parent.top
                      topMargin: sidePane.listTop + 4 }
            text: "nothing logged yet"
            color: Theme.inkFaint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
        }

        // ── WIRE: every byte in and out of BOTH ports, live ──────────
        //
        // `osmose/wire/ring.py` has recorded this since 2026-08-03 and
        // NOTHING DREW IT: 16 MB kept so that a crash could be read after
        // the fact, dumped as a real `.mid` on a backstop or on
        // `kill -USR1`. This is the second reader of the same buffer and
        // the first one that runs while the instrument is plugged in.
        //
        // `Wire.watching` IS SET FROM THIS LIST'S OWN VISIBILITY, and it
        // is what stops the model decoding 450 events a second behind a
        // shut view. Assigned rather than bound: a `Binding` on a Python
        // property would restore its old value on destruction, and the
        // model is a singleton that outlives every pane.
        ListView {
            id: wireList
            objectName: "detailWireList"
            visible: sidePane.onWire
            onVisibleChanged: Wire.watching = visible
            Component.onCompleted: Wire.watching = visible
            anchors { left: parent.left; right: parent.right; rightMargin: 8
                      top: parent.top; topMargin: sidePane.listTop
                      bottom: parent.bottom }
            clip: true
            model: Wire

            // The log delegate's shape, for the log delegate's reasons —
            // and the colours say the one thing a reader of this buffer
            // most needs: WHICH DIRECTION. The documented crash mode is
            // caused by what WE send, so outbound is the lit half.
            delegate: Text {
                required property var model
                width: ListView.view ? ListView.view.width : 0
                height: 15
                text: model.line
                elide: Text.ElideRight
                // A SYSTEM MESSAGE IS THE ONE WORTH STOPPING AT. No sysex
                // and no realtime byte has ever been seen from this
                // instrument — 0 in 45,029 committed received messages —
                // and the ports stopped ignoring them so that the first
                // one would land here.
                //
                // WHITE RATHER THAN `Theme.alert`, and that was a LOOK at
                // the render: alert is `statusColour("absent")`, a red
                // near enough to the outbound coral that at 12px the two
                // read as one state with a wobble in it. The brightest row
                // on the pane cannot be confused with the second brightest.
                color: model.notable ? Theme.inkBright
                     : model.outbound ? Theme.coral
                     : Theme.inkDim
                font { family: Theme.faceValue; pixelSize: Theme.sizeMicro }
            }
        }

        ScrollHint {
            visible: needed && sidePane.onWire       // see the log's
            anchors { right: parent.right
                      top: wireList.top; bottom: wireList.bottom }
            target: wireList
        }

        // AN EMPTY WIRE MEANS THREE DIFFERENT THINGS and `Wire.notice`
        // keeps them apart: the ring is off, the ring is empty, or the
        // filter matches nothing. A pane that drew one wording for all
        // three would report a switched-off recorder as a silent
        // instrument, which is the strongest negative this project can
        // draw and the easiest one to draw wrongly.
        Text {
            visible: sidePane.onWire && Wire.notice !== ""
            anchors { left: parent.left; right: parent.right; rightMargin: 8
                      top: parent.top; topMargin: sidePane.listTop + 4 }
            elide: Text.ElideRight
            text: Wire.notice
            color: Theme.inkFaint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
        }
    }
}
