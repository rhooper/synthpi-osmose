// PresetPanel.qml — what is loaded, and what the panel does not know about it.
//
// The macro row's remaining width, ~449px of it. Everything shown here was
// already decoded from the config dump and thrown away before this existed, so
// it costs nothing and makes the space deliberate rather than bare.
//
// ─── IT IS BUDGETED TO THE PIXEL, AND NOTHING SAYS WHEN IT STOPS FITTING ────
//
// 10 for the patch badge, 72 for the name/button row, 88 for the tag strip
// and 8 of spacing — `measure_panel.py` is what says the total rather than
// this comment claiming one. A row that overruns is drawn OVER the one below
// it rather than clipped, so no screenshot shows the fault and no warning is
// emitted; `test_the_panel_fits_its_190px` and `measure_panel.py` are what
// say so.
//
// Anything added here has to be taken from something, and the TAG LANE is
// where it comes from: a chip's tap target is bounded by its WIDTH — 28.5
// against a 28px minimum — so height is the one dimension with slack. That is
// where the badge's 12px came from, 108 to 96.
//
// ONE BUTTON NOW, NOT TWO. `patchButton` (PATCH) LEFT THIS PANEL 2026-08-06 —
// its destination, `PatchDetail`'s PRESET/CONFIG views, folded into the same
// screen `infoButton` already opens (the owner's own words: "INFO will
// contain the tabs from PATCH and INFO"). The buttons' own column shrank
// from 84 (two 40px buttons stacked, 4px apart) back to 40 — INFO alone,
// still 87x40, matching the tab strip's own post-MATRIX-promotion cell — so
// the name/button row is once again governed by the name column's own 72
// (48 name + 4 + 20 credit), not by the buttons beneath it.
//
// THE STAR JOINED THAT COLUMN 2026-09-26 (`panelStar`, 87x40, under SYSTEM):
// the loaded preset's own favourite, by the owner's placement. It began at
// 87x28 — 40 + 4 + 28 being exactly the name column's 72 — and grew the
// same day, by request ("bigger by 2.2x"), to SYSTEM's own 40: the glyph is
// 37px and a 28px box could not hold it. 40 + 4 + 40 = 84 is the two-button
// stack this column held until 2026-08-06, it governs the row again, and
// the panel lands on 190 EXACTLY — `measure_panel.py` says 0 to spare.
//
// SAVE SHARES THE STAR'S ROW since 2026-11-23 (`panelSave`, a saved
// setting): the 87x40 split into two 41px targets and a 5px gap, so nothing
// above moved. The applied setting rides the NAME (` · verse`) and its note
// the CREDIT'S line, because there is no other row to give either.
//
// ─── EACH STALENESS FACET IS RENDERED HERE, BY NAME ─────────────────────────
//
//   Stale.ribbon → the badge's opacity     Stale.name → the name's
//   Stale.info   → the credit AND the tag row, together
//
// A recall replaces everything at once and the device takes ~1.4 s to say what
// with, so what the seed could not answer for must not be left on screen. The
// badge goes INVISIBLE and not absent: this column does not scroll, so a badge
// that stopped taking its 8px would slide the name and the credit up for the
// second and a half it is missing — a bigger lie than the one being fixed. The
// name likewise is hidden rather than blanked, because the type shrinks to fit
// and an empty string would re-lay-out the block.
//
// The credit and the tags share `info` because both describe the preset, and a
// row of the PREVIOUS one's tags is the most confidently wrong thing this panel
// could show — they are what somebody reads to decide what the sound is.
//
// ─── EVERY TARGET ON THIS PANEL LOOKS LIKE A TARGET ─────────────────────────
//
// SYSTEM (`infoButton`; INFO until 2026-08-07 — the button, `objectName`
// and property it sets kept the old name, only the drawn word changed),
// the star under it (`panelStar`, 2026-09-26), and each tag chip. NO PANEL-WIDE TAP HANDLER: a handler on the whole
// panel gets its own delivery pass, so it would fire ALONGSIDE whichever one was
// actually hit — tapping a tag would open the browser and SYSTEM at once. The
// NAME is not a target either: a 340px block of TYPE that silently does
// something is a target whose edges you cannot see, so a tap meant for a tag
// opened a screen instead.

import QtQuick
import Osmose

Item {
    id: root

    // Emitted when a tag chip is tapped — "give me a different sound LIKE this
    // one". B4 connects it to the browser's filter; see `AppShell`.
    signal tagChosen(string code)

    Column {
        id: column
        objectName: "presetPanelColumn"   // measured by a test

        // TOP, not centred. The name is the first thing on the panel and it
        // sits directly under the wordmark, which is where the eye already is —
        // and every pixel the block is not floating in is a pixel the tags
        // below can have.
        //
        // NO RIGHT MARGIN ON THE COLUMN. It carried 44 for the (i)'s lane, and
        // widening that to 86 for a labelled PATCH button took the tag chips
        // from 28.5px to 25.0 — under the finger minimum, caught at once by
        // `test_a_tag_chip_is_big_enough_for_a_finger`.
        //
        // The margin was in the wrong place all along, and the (i) was small
        // enough that it never showed. The button is on the NAME row, two rows
        // above the tags; nothing in the tag lane can reach it whatever width
        // that lane has. So the lane is `nameLane` now, on the row that needs
        // it, and the tags get the whole panel back.
        //
        // The name is the one thing here that gives width away for nothing:
        // `fontSizeMode: Text.HorizontalFit` shrinks it to a 28px floor, so a
        // narrower lane costs a slightly smaller name on the longest titles
        // and nothing at all on the rest.
        anchors { left: parent.left; right: parent.right; top: parent.top }
        // 4, and "budgeted to the pixel" is meant literally — see the header.
        // Nothing here gets smaller TYPE, though; this panel is read across a
        // synthesizer and the type on it has only ever gone up.
        spacing: 4

        // THE PATCH BADGE, above the name it belongs to.
        //
        // This preset's EaganMatrix — one stripe per matrix column, at TRUE
        // SIZE: 61 x 8, one device pixel each. Not scaled, and that is the
        // whole point of it. At 1px the stripes can be COUNTED, which is what
        // lets two presets be told apart by their insignia rather than by their
        // general colouring.
        PatchRibbon {
            objectName: "patchRibbon"
            stripes: CurrentPreset.ribbon
            // TWO DEVICE PIXELS A STRIPE, 122 across, asked for 2026-08-02.
            //
            // Still an INTEGER scale, which is the constraint that matters: at
            // a fractional one Qt lays the rectangles on half-pixel boundaries
            // and the renderer blends each across two columns, turning a crisp
            // barcode into grey. The recorded objection to scaling up is about
            // 5px — where three adjacent lit columns draw as one 15px block and
            // the badge reads as regions rather than as something countable —
            // and 2px is comfortably the near side of that.
            px: 2
            // ...and 10 tall, not the 16 that `8 * px` would have given. The
            // column had six spare pixels in 190 and this spent two of them,
            // leaving four. `measure_panel.py` is what says so.
            barHeight: 10
            opacity: Stale.ribbon ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }
        }

        // WHAT USED TO BE HERE: "N slots not scanned yet". It was the THIRD
        // place that number appeared — the device menu's summary line carries
        // it, and the SCAN action's own detail line carries it again, both of
        // them beside the button that acts on it. Here it was a caveat with
        // nothing to do about it, and it cost a whole row of tags in a column
        // with none to spare.

        // ONE ROW HOLDING TWO COLUMNS: the name over the credit, and INFO
        // alone on the right (PATCH's departure is in the file header). The
        // credit sits under the name at the altitude INFO used to share
        // with PATCH, so the two text rows and the one button still pair
        // off into columns of their own; the arithmetic is name 48 + 4 +
        // credit 20 = 72 on the left, 40 of one button on the right, and
        // the row is the taller of the two — once again the name column's,
        // now that the buttons' column is shorter than it rather than
        // taller.
        Row {
            width: parent.width
            spacing: 10
            //: 87 for the button and 10 for this Row's own spacing,
            //: matching the tab strip's own post-MATRIX-promotion cell —
            //: unchanged by PATCH leaving, since INFO alone still reads as
            //: the same weight of target as the nine tabs above it.
            readonly property int nameLane: 97

            Column {
                width: parent.width - parent.nameLane
                spacing: 4

                // THE NAME, AND THE PRESET'S TRANSPOSITION BESIDE IT when it
                // has one (`-1 OCT`). The note names on the panel are the KEYS
                // pressed, and this is what says the sound is elsewhere. Always
                // there, where `VoiceNotes`' chip comes and goes with the
                // notes; the owner kept both.
                Item {
                    width: parent.width
                    height: presetNameText.height

                    Text {
                        id: presetNameText
                        objectName: "presetName"
                        // ...AND THE SAVED SETTING ON IT, while one is applied —
                        // the same line, because a setting is not a different
                        // sound but this one as somebody left it. It shrinks with
                        // the name rather than taking a row: the column has no
                        // row to give.
                        text: CurrentPreset.setting !== ""
                              ? CurrentPreset.name + " \u00b7 " + CurrentPreset.setting
                              : CurrentPreset.name
                        // The macro hue while a dump is on the wire: the name is the
                        // largest thing on the panel, so it is where "this is being
                        // re-read" can be said without adding anything.
                        color: Device.syncing
                               ? Theme.categoryColour("macro", true, false) : Theme.ink
                        // Nothing is known about the slot — not even its name — so the
                        // previous preset's is not left standing in for it. Invisible
                        // rather than blanked; see the header.
                        opacity: Stale.name ? 0 : 1
                        Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }
                        // THE INNER COLUMN'S WIDTH, which is the row's less the
                        // buttons' lane — the lane the (i)'s 44px margin became, on
                        // the row that needs it, so the tag lane below keeps the
                        // whole panel.
                        width: parent.width - (presetTranspose.visible
                                               ? presetTranspose.width + 8 : 0)
                        horizontalAlignment: Text.AlignLeft
                        elide: Text.ElideRight
                        // Shrinks to fit rather than eliding: the longest name in the
                        // scanned library ("transitor shimmer keys", 22 chars) overruns
                        // this panel at 40px, and a name cut short is useless where a
                        // slightly smaller one is not. The floor keeps a pathological
                        // name from dwindling to a caption; elide stays as the backstop
                        // past it.
                        fontSizeMode: Text.HorizontalFit
                        minimumPixelSize: 28
                        font { family: Theme.faceLabel; pixelSize: 40; weight: Font.Medium }
                        Behavior on color { ColorAnimation { duration: Theme.easeTouch } }
                    }

                    Text {
                        id: presetTranspose
                        objectName: "presetTranspose"
                        text: CurrentPreset.transposeLabel
                        visible: text !== "" && !Stale.name
                        anchors { right: parent.right
                                  baseline: presetNameText.baseline }
                        color: Theme.inkDim
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                               weight: Font.Medium }
                    }
                }

                // THE CREDIT, under the name it credits. This is the panel's copy
                // and, as of 2026-08-03, the ONLY copy on the surface — the hero
                // row's `by …` line came off by the owner's request, and it could
                // because this one is on every page. Do not remove it in some
                // future space hunt without giving the author a home first.
                //
                // THE APPLY NOTE SHARES ITS LINE, after it, in the faint ink:
                // what a setting could not do ("stopped: the preset
                // changed"), or why a save or a rename was refused. It stays
                // until the next save, apply or rename, or a preset change,
                // which is `CurrentPreset`'s rule and not this file's. On the
                // credit's line because the 190 has no other: the credit is
                // short, and the note elides into what is left.
                Item {
                    width: parent.width
                    height: Math.max(credit.implicitHeight, applyNote.implicitHeight)
                    // FROM THE TEXTS, NEVER FROM `credit.visible`: a child's
                    // `visible` reads its EFFECTIVE visibility, which is false
                    // while this is — so a line that started empty would never
                    // come back once it had something to say.
                    visible: credit.text !== "" || applyNote.text !== ""

                    Text {
                        id: credit
                        objectName: "presetCredit"
                        text: CurrentPreset.author ? "by " + CurrentPreset.author : ""
                        visible: text !== ""
                        opacity: Stale.info ? 0 : 1
                        Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }
                        color: Theme.inkDim
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeTab }
                    }

                    Text {
                        id: applyNote
                        objectName: "presetApplyNote"
                        anchors { left: credit.text !== "" ? credit.right : parent.left
                                  leftMargin: credit.text !== "" ? 12 : 0
                                  right: parent.right; baseline: credit.baseline }
                        text: CurrentPreset.applyNote
                        visible: text !== ""
                        elide: Text.ElideRight
                        color: Theme.inkFaint
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeTab }
                    }
                }
            }

            Column {
                spacing: 4

                // ...AND SYSTEM ASKS ABOUT THIS SOUND, AND THIS SESSION. It
                // used to go to the browser, which is what a `››` said and
                // an `(i)` does not: one is a direction and the other is a
                // question, and the mark changed while the destination did
                // not.
                //
                // Getting a DIFFERENT sound is the PRESETS tab's job, and a tag
                // chip's — both of which look like what they are.
                //
                // THE ONLY DOOR IN THIS COLUMN AS OF 2026-08-06 (PATCH's
                // departure and the consolidation are in the file header).
                // It opens `InfoView.qml` full-screen — PRESET (what this
                // sound DOES) and CONFIG (what the machine is SET TO) among
                // its tabs. Behind it is also the only place on this
                // surface where the synthesis graph can be read (and, via
                // CONFIG's own MATRIX tab having promoted to the main
                // strip, no longer edited from here at all).
                //
                // RENAMED SYSTEM, 2026-08-07 — the owner's own instruction
                // — and it earned the wider word THE SAME DAY: `DeviceView`
                // (what this session is talking to — STATUS, the port, the
                // screensaver picker, RE-READ/SCAN — Reboot removed the
                // same day, its own tap never having reached
                // `Engine.reboot()`) folded in as a third tab, DEVICE,
                // beside DIAGNOSTICS and PRESET. INFO
                // undersold what was behind this button even before that —
                // "information ABOUT what" was always the session and the
                // machine as much as the sound — and SYSTEM is the word for
                // all three now. The internal name did not follow: `infoOpen`,
                // `infoView`, `InfoView.qml`, and this button's own
                // `objectName` ("infoButton", named after the property it
                // sets) all keep INFO, the standing rule that an identifier
                // is renamed only where the old one would confuse a reader
                // — see `Diagnostics.qml`'s own header on `id: info`.
                //
                // 87 x 40, matching the tab strip's own cell — drawn rather
                // than lettered at a size that happens to measure right:
                // `SYSTEM` is under budget at micro with 1.6 of spacing on
                // this machine even though it is two characters longer than
                // `INFO` was, and the Pi lays out in a font nobody measured
                // here. A rectangle told its width is the width it has on
                // both.
                //
                // THE ORDER OF THE TWO ASSIGNMENTS IS THE MECHANISM. Opening
                // `InfoView` RESETS `infoView` to DIAGNOSTICS (deliberate —
                // see `ViewState.infoOpen`), so the tab is set AFTER,
                // exactly as `render_ui.py --info` does — and Qt paints no
                // frame until this stack unwinds, so the screen arrives
                // already on DIAGNOSTICS rather than visibly switching.
                Rectangle {
                    objectName: "infoButton"
                    width: 87; height: 40; radius: Theme.radius
                    color: Theme.pressed("transparent", infoTap.pressed)
                    border { width: 2; color: Theme.inkDim }

                    Text {
                        anchors.centerIn: parent
                        text: "SYSTEM"
                        color: Theme.inkDim
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                               letterSpacing: 1.6; weight: Font.DemiBold }
                    }

                    // NO `objectName` ON A HANDLER, though v1 gives this one. A
                    // `TapHandler` is a QObject child of the item it acts for and
                    // is not on the VISUAL tree, so `probe.find` — which walks
                    // `childItems()`, because that is also what "is it on screen"
                    // means — can never return it. A name there reads as something
                    // findable and is not one; `test_probe.py` fails on it, which
                    // is the registry earning its keep. Tests reach a handler
                    // through the item that owns it.
                    TapHandler {
                        id: infoTap
                        // LIVE SINCE B5's SECOND HALF, when this was still
                        // `patchButton` — the comment it carried is worth
                        // keeping because the rule it states outlived the
                        // rename:
                        //
                        // `ViewState.modal` is `scanOpen || infoOpen`, and
                        // `AppShell` turns `enabled` off on the header, both
                        // bays, this panel and the browser whenever it is
                        // true. So setting `infoOpen` while nothing DRAWS it
                        // would disable the entire surface with no visible
                        // change and nothing on screen to dismiss — a soft
                        // lock that only a session restart clears. `InfoView`
                        // closes this one by rendering what it opens.
                        //
                        // THE GENERAL RULE: a state that gates the surface must not
                        // be settable before something renders it. `test_modals.py`
                        // asserts the gate holds and that every way INTO it has a
                        // way out — the second half is what nothing asserted.
                        onTapped: {
                            ViewState.infoOpen = true
                            ViewState.infoView = "diagnostics"
                        }
                    }
                }

                // ...AND THE STAR, 2026-09-26 — the owner's own placement:
                // "a star to favorite the active preset just below system".
                // Favourites are OURS (the protocol has no such concept), and
                // this is the third place the flag is offered and the only one
                // on the RESTING surface: the browser's cell and SYSTEM's
                // PRESET tab both need a screen change to reach, and the
                // matrix window's own star left in the 2026-08-07 declutter.
                //
                // 87 x 40: SYSTEM's own cell, so the column reads as one
                // stack of two. It was 87 x 28 for the first hour of its
                // life — the height that kept the buttons' column at the
                // name column's 72 — and the owner asked for the star
                // "bigger by 2.2x": 17px → 37px, which a 28px box cannot
                // hold. At 40 the column is 84, the two-button stack it held
                // until PATCH left, and the panel is at its 190 exactly.
                //
                // OFFERED ONLY FOR A PRESET WHOSE SLOT IS KNOWN, the same rule
                // as `detailStar`: there is nothing to hang the flag on
                // otherwise. Hidden rather than disabled — an outline that
                // answers no finger reads as broken. It does NOT follow
                // `Stale.name`: the star is about the SLOT, which the recall
                // named, not about what the dump has yet to say.
                //
                // SPLIT WITH SAVE, 2026-11-23: ★ | +, two 41px targets and a
                // 5px gap in the star's own 87x40, so the column is still 84
                // and the panel still 190 — no row was added, and none could
                // be. Both are offered on the same rule, a known slot: a saved
                // setting is filed under its preset's slot and has nowhere to
                // go without one. 41 is over the 28px finger minimum and the
                // 37px star still fits it.
                Row {
                    spacing: 5

                    Rectangle {
                        objectName: "panelStar"
                        width: 41; height: 40; radius: Theme.radius
                        visible: CurrentPreset.address.placed === true
                        color: Theme.pressed("transparent", starTap.pressed)

                        Text {
                            anchors.centerIn: parent
                            text: CurrentPreset.address.favourite === true ? "★" : "☆"
                            // Coral means only what the USER did — the browser
                            // cell's own grammar, so one fact reads the same in
                            // both places.
                            color: CurrentPreset.address.favourite === true
                                   ? Theme.coral : Theme.inkFaint
                            // 2.2x the label size, by request — 37px, from the
                            // 17 it opened at. Computed from the Theme constant
                            // rather than typed, so it follows a type change.
                            font { family: Theme.faceLabel
                                   pixelSize: Math.round(Theme.sizeLabel * 2.2) }
                        }

                        TapHandler {
                            id: starTap
                            onTapped: Library.toggleFavourite(CurrentPreset.address.bank,
                                                              CurrentPreset.address.program)
                        }
                    }

                    // SAVE: what the knobs, the cells and the formulas hold now,
                    // under a name — `saveSettingModal`, in `AppShell`, because a
                    // modal takes the whole surface and this panel is 190 of it.
                    // A plain "+" and not the full-width one: the Pi's faces are
                    // not the Mac's, and a glyph a face lacks is a box.
                    Rectangle {
                        objectName: "panelSave"
                        width: 41; height: 40; radius: Theme.radius
                        visible: CurrentPreset.address.placed === true
                        color: Theme.pressed("transparent", saveTap.pressed)

                        Text {
                            anchors.centerIn: parent
                            text: "+"
                            color: Theme.inkDim
                            font { family: Theme.faceLabel
                                   pixelSize: Math.round(Theme.sizeLabel * 2.2) }
                        }

                        TapHandler {
                            id: saveTap
                            onTapped: ViewState.saveSettingOpen = true
                        }
                    }
                }
            }
        }

        // ONE ROW, AND THE NAMES ARE ON THEIR SIDE — the same trick
        // `ScaleSelect` plays, for the same reason and with the same arithmetic
        // behind it. Upright, a tag name needs ~110px and three fit across;
        // turned, it needs the width of one line and TWELVE fit. The count has
        // gone 15 → 12 → 9 → 11 → 12 as the chips grew for fingers and then
        // found room again.
        //
        // A Row, and never a Flow: a Flow wraps on MEASURED text width, so the
        // same tags take a different number of rows on the Pi than on the Mac,
        // and this panel has a hard 190 to live in.
        //
        // A Row rather than a one-row Grid, and that is a bug fix rather than a
        // tidy-up. `Grid` WITH BOTH `rows` AND `columns` PINNED does not
        // re-lay-out when its delegates arrive late: the chips were the right
        // size and visible, the model held eleven, and the Grid reported 353x0
        // — so the panel silently had no tags in it. It showed up only when
        // another engine had run first in the same process, which is to say as
        // a test that passed alone and failed in the suite.
        Row {
            id: tagGrid
            objectName: "tagGrid"
            width: parent.width
            // ONE PIXEL, AND THAT IS WHAT BUYS THE TWELFTH CHIP. The lane is
            // ~353px however it is divided, so the only way to add a chip
            // without taking every chip below the 28px finger minimum is to
            // spend the GAPS instead: eleven gaps of 3 is 33px, of 1 is 11px,
            // and the 22px recovered is most of a chip. Twelve chips then come
            // out at 28.5px, where twelve at spacing 3 would have been 26.7 and
            // would not have cleared it.
            //
            // It reads as separation rather than as a crack because the chips
            // are drawn as OUTLINES: two 1px borders a pixel apart are three
            // distinct lines, where two filled blocks a pixel apart would have
            // looked like one block with a scratch down it.
            spacing: 1
            opacity: Stale.info ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }

            // ONE NUMBER, and it comes from Python. v1 declares `slots: 12`
            // here and `TAG_SLOTS = 12` in the bridge, matched by a test
            // comparing source text — QML clips silently and Python pads
            // silently, so a mismatch shows up as neither.
            readonly property int slots: CurrentPreset.tagSlots
            readonly property real cell:
                (width > 0 ? width - spacing * (slots - 1) : 320) / slots
            // What is left of the panel once the badge, the name and the author
            // have taken theirs, less a couple of pixels of margin. 88, not 96:
            // PATCH and INFO grew to 87x40 2026-08-06 (matching the tab strip's
            // own post-MATRIX-promotion cell), which pushed the name/buttons
            // row's own height from 72 to 84 — 12px more than before, where
            // the badge's own 12px came from this same lane at 108. A chip's
            // tap target is bounded by its WIDTH, which this does not touch;
            // `measure_panel.py` is what says the trade lands exactly on 190.
            readonly property real lane: 88

            Repeater {
                model: CurrentPreset.tagChips

                Rectangle {
                    id: chip
                    required property var modelData
                    readonly property var entry: modelData
                    width: tagGrid.cell
                    height: tagGrid.lane
                    radius: Theme.radius

                    // OUTLINED, NOT FILLED. A tag says what a preset IS; it is
                    // not a control you set. Drawing it as a border and letting
                    // the chassis through says that — and it is what makes
                    // twelve fit, because outlines a pixel apart still read as
                    // separate where filled blocks merge.
                    //
                    // The colour is the browser's colour for this tag, so a
                    // preset looks the same wherever you meet it, and it moves
                    // to the EDGE rather than being lost: an outline at full
                    // strength carries a hue better than a 26% wash ever did.
                    //
                    // The overflow chip has no tag and no colour, so it keeps
                    // the neutral edge it always had.
                    readonly property color edge:
                        entry.code === ""
                        ? Theme.inkFaint
                        : Theme.tagColour(entry.code)

                    // These ARE buttons, and on a panel with no cursor and no
                    // hover a press highlight is the ONLY confirmation that a
                    // tap landed on the chip you aimed at — which at 28px wide
                    // is not a small question. So the FILL is what a press
                    // brings, from nothing to a wash of the tag's own colour:
                    // the chip is empty at rest and answers by filling in.
                    color: chipTap.pressed
                           ? Theme.washed(edge, 0.30) : "transparent"
                    Behavior on color { ColorAnimation { duration: Theme.easeTouch } }
                    border { width: 1; color: edge }

                    TapHandler {
                        id: chipTap
                        enabled: entry.code !== ""
                        onTapped: root.tagChosen(entry.code)
                    }

                    // Rotated about its own centre, so the Row stays a plain
                    // line of upright cells and only the glyphs turn — the same
                    // arrangement `ScaleSelect` uses. A rotated label's READING
                    // LENGTH is the chip's height, which is why `width` is set
                    // from it.
                    Text {
                        anchors.centerIn: parent
                        width: chip.height - 12
                        rotation: -90
                        horizontalAlignment: Text.AlignHCenter
                        text: entry.name
                        elide: Text.ElideRight
                        // The name carries the tag's own colour: at this size
                        // the wash alone did not separate — every chip read as
                        // the same grey-brown — and the word is the largest
                        // thing on the chip, so it is where colour actually
                        // shows. Drained construction tags go grey by the same
                        // rule, which is the point of them.
                        color: entry.code === "" ? Theme.inkDim
                               : Theme.tagColour(entry.code)
                        font { family: Theme.faceLabel
                               pixelSize: Theme.sizeMicro + 3 }
                    }
                }
            }
        }
    }
}
