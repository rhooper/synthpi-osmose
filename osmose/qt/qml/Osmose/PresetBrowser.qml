// PresetBrowser.qml — the whole screen, for finding one preset among hundreds.
//
// It takes over the panel rather than sharing it. Picking a sound is not a
// performance gesture done alongside playing; it is a thing you stop to do, and
// the library is ~600 presets and 93 tag codes, neither of which is browsable in
// the 158px strip the other pages live in.
//
// THE KEYBOARD IS NOT ALWAYS THERE. Most of the time you are reading, not
// typing, and a keyboard parked on the right costs a third of the screen for
// nothing. It appears when the search box is tapped and goes away when the
// search is cleared, and the results take the full width the rest of the time.
//
// Colour comes from the preset's Haken CATEGORY — Keyboard, Strings, Winds —
// which is the one tag group that says what KIND of instrument it is. The others
// say what it is LIKE, and those ride along as small attribute cells.
//
// ─── WHAT CHANGED FROM v1, AND IT IS ALL ON THIS SIDE OF THE SEAM ──────────
//
// v1 is handed `presets: bridge.presetList` — a freshly built JS array of dicts
// behind a signal that also runs three full-table SELECTs — so every delegate
// reads `modelData.name`. Here the model IS the model: `Library` is a
// `QAbstractListModel` and a delegate reads its ROLES, which Qt hands it without
// a property re-evaluation anywhere.
//
// The consequence for the delegate is `required property` per role instead of
// one `modelData`, and it removes a trap rather than adding ceremony: v1 needs
// `readonly property var entry: modelData` aliased on the delegate ROOT because
// object-scope lookup reaches the enclosing component root and not up the parent
// chain, and the star's handler sits two levels down. Roles are resolved by the
// delegate's own context and that whole question disappears.

import QtQuick
import Osmose

Item {
    id: root

    signal dismissed()

    // Typing is a mode you enter and leave. Entered by tapping the box, left by
    // the Done key — never implicitly, or the keyboard would vanish under your
    // hand mid-word.
    property bool typing: false

    // Which filter menu is down, "" for none. Held HERE rather than in each
    // menu so that opening one shuts the others by construction: the state that
    // must be exclusive is one value, so there is no pair of booleans that can
    // both end up true.
    property string openGroup: ""

    readonly property real keyboardWidth: 470
    readonly property int barHeight: 56

    onVisibleChanged: {
        // A menu left down would still be down on the next open, over results
        // it was never opened against.
        openGroup = ""
        typing = false
        if (visible)
            // Show where you already are. Opening a ~600-row list at the top
            // means scrolling to find out what is loaded, every time.
            Qt.callLater(root.showCurrent)
    }

    function showCurrent() {
        // `Library.currentIndex` rather than a walk. A QAbstractListModel has
        // no iteration a delegate can do — reading row N from QML means a
        // `data()` call through the metaobject, and this would be ~600 of them
        // on every open. Python already knows the answer.
        if (Library.currentIndex >= 0)
            results.positionViewAtIndex(Library.currentIndex, GridView.Center)
        else
            results.positionViewAtBeginning()
    }

    // Tapping a result loads it and leaves, ALWAYS. This was once conditional on
    // a search being active, so that browsing could audition several without the
    // browser closing — but that is not how it is used: you come here to pick a
    // sound and then play it, and having to dismiss the browser afterwards was a
    // second step for no gain. Auditioning is what the star and the search are
    // for.
    //
    // `selectPreset` does NOT recall inside this handler — the wiring holds it
    // one frame. Qt paints no frame until the JS call stack unwinds, so the
    // browser would otherwise stay up through a rebuild of a view that is one
    // line from being destroyed.
    function pick(bank, program) {
        Library.selectPreset(bank, program)
        typing = false
        dismissed()
    }

    // A SAVED SETTING LEAVES THE SAME WAY. Its recall is the preset's and
    // then what the setting changed, and the wiring holds it the same one
    // frame — so the browser is gone before any of it starts.
    function pickSetting(settingId) {
        Library.selectSetting(settingId)
        typing = false
        dismissed()
    }

    // The browser wears its own page hue like every other page. It is the one
    // page that fills the screen, so the wash is the only thing saying which
    // page you are on — there is no tab strip visible from in here.
    Rectangle {
        anchors.fill: parent
        color: Theme.pageWash("presets")
    }

    // ── The bar: filters, search, and the way out ────────────────────────
    Row {
        id: filters
        anchors { left: parent.left; top: parent.top
                  leftMargin: Theme.gap; topMargin: Theme.gap }
        spacing: 8

        // Favourites are OURS — the protocol has no such concept — so this sits
        // with the filters rather than pretending to be a device tag.
        Rectangle {
            objectName: "favouritesToggle"
            width: 108
            height: 46
            radius: Theme.radius
            // OPAQUE AT REST, via `Theme.washed` — see docs/TRAPS_SURFACE.md
            // "Theme.pressed() returns an OPAQUE colour".
            color: Theme.pressed(
                Library.favouritesOnly ? Theme.washed(Theme.coral, 0.22)
                                       : Theme.well, favTap.pressed)
            border { width: 1
                     color: Library.favouritesOnly ? Theme.coral : Theme.wellEdge }
            Row {
                anchors.centerIn: parent
                spacing: 6
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "★"
                    color: Library.favouritesOnly ? Theme.coral : Theme.inkDim
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeTab + 2 }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: Library.favouriteCount
                    color: Library.favouritesOnly ? Theme.ink : Theme.inkDim
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeTab }
                }
            }
            TapHandler { id: favTap; onTapped: Library.toggleFavouritesOnly() }
        }

        Repeater {
            model: Library.filterGroups

            // INDEXED rather than taking `modelData`: that name is also what the
            // ListView delegate INSIDE FilterMenu needs, and with both in scope
            // the delegate's read resolves to the outer group object, so every
            // row renders blank.
            FilterMenu {
                required property int index
                // Inside the rotated surface, so the list is laid out in the
                // same frame it is drawn in.
                overlay: root
                group: Library.filterGroups[index].group
                codes: Library.filterGroups[index].codes
                active: Library.activeFilters
                // ONE menu open at a time, and the browser is what holds which.
                // A menu cannot decide this for itself: shutting the others
                // means reaching sideways into its siblings, and the Repeater is
                // the only thing that knows they exist.
                openGroup: root.openGroup
                onRequestOpen: (g) => root.openGroup = g
                onToggled: (code) => Library.toggleFilter(code)
                onCleared: Library.clearFilterGroup(group)
            }
        }
    }

    Rectangle {
        id: field
        objectName: "searchField"
        anchors { top: parent.top; right: back.left
                  topMargin: Theme.gap; rightMargin: 8 }
        width: root.keyboardWidth
        height: root.barHeight - Theme.gap
        radius: Theme.radius
        color: Theme.pressed(
            root.typing ? Theme.washed(Theme.ink, 0.12) : Theme.well,
            fieldTap.pressed)
        border { width: root.typing ? 2 : 1
                 color: root.typing ? Theme.coral : Theme.wellEdge }

        Text {
            anchors { left: parent.left; verticalCenter: parent.verticalCenter
                      leftMargin: 14 }
            text: Library.search !== "" ? Library.search : "search"
            color: Library.search !== "" ? Theme.ink : Theme.inkFaint
            // Deliberately left at the old size while everything else grew: it
            // is a field you type into, not a label you read across the room,
            // and it has to hold a couple of dozen characters.
            font { family: Theme.faceValue; pixelSize: 19
                   italic: Library.search === "" }
        }

        // The count is the whole feedback loop for typing: it says whether the
        // next letter is worth pressing. `results.count` is the model's own row
        // count, so there is no array to be undefined on the first frame — which
        // is what v1 had to guard against here.
        Text {
            objectName: "resultCount"
            anchors { right: parent.right; verticalCenter: parent.verticalCenter
                      rightMargin: 14 }
            // PRESETS against presets: the grid's own `count` holds the
            // saved-setting cells too, and read "611 / 609".
            text: Library.shownPresetCount + " / " + Library.totalCount
            color: Theme.inkFaint
            font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
        }

        // Typing shuts any open menu: the keyboard takes the right-hand third
        // and a Character list is wide enough to sit under it.
        TapHandler {
            id: fieldTap
            onTapped: { root.openGroup = ""; root.typing = true }
        }
    }

    // ONE ✕, TWO JOBS, AND THE STATE SAYS WHICH. With text in the search box
    // the ✕ CLEARS it and the browser stays up; only on an empty search does
    // it dismiss the panel. That is the conventional pattern, and the cost is
    // stated rather than discovered: closing while searching takes TWO taps.
    // Deliberate — the panel is still dismissible without ambiguity, because
    // picking a result dismisses whatever the search holds, and the second tap
    // on the ✕ follows the first with nothing in between to miss.
    //
    // It clears the SEARCH ALONE, never the filters. `clearBrowse()` drops
    // both, and the filters have their own menus with their own CLEAR — a ✕
    // beside the search field that quietly emptied three menus would be acting
    // on things it does not sit next to.
    //
    // The two jobs LOOK different: while it would clear, the glyph and border
    // wear coral — the accent the Theme scopes to "what the USER did", which
    // is exactly what a typed search is, and the same accent the field's own
    // typing border uses. InkDim means it will close, as every other modal's
    // ✕ does.
    Rectangle {
        id: back
        objectName: "browserClose"
        // What the next tap DOES, readable by the drawing and the handler
        // alike so the two cannot disagree.
        readonly property bool clearing: Library.search !== ""
        anchors { top: parent.top; right: parent.right
                  topMargin: Theme.gap; rightMargin: Theme.gap }
        width: 64
        height: root.barHeight - Theme.gap
        radius: Theme.radius
        color: Theme.pressed(Theme.well, closeTap.pressed)
        border { width: 1; color: back.clearing ? Theme.coral : Theme.wellEdge }
        Text {
            anchors.centerIn: parent
            text: "✕"
            color: back.clearing ? Theme.coral : Theme.inkDim
            font { family: Theme.faceLabel; pixelSize: Theme.sizeTab + 2 }
        }
        // Default gesturePolicy (DragThreshold) on purpose, like every other
        // target on this surface: it is the only policy that takes a passive
        // grab, so it cannot fire anything underneath.
        TapHandler {
            id: closeTap
            onTapped: back.clearing ? Library.setSearch("")
                                    : root.dismissed()
        }
    }

    // ── Results ──────────────────────────────────────────────────────────
    GridView {
        id: results
        objectName: "presetGrid"
        anchors { left: parent.left; top: filters.bottom; bottom: parent.bottom
                  leftMargin: Theme.gap; topMargin: 8
                  bottomMargin: Theme.gap }
        // The keyboard's half of the screen, but only while it is there.
        width: parent.width - Theme.gap * 2
             - (root.typing ? root.keyboardWidth + Theme.gap : 0)
        Behavior on width { NumberAnimation { duration: Theme.easeTouch
                                              easing.type: Easing.OutCubic } }

        // Vertical. The old selector scrolled sideways because it lived in a
        // strip wider than it was tall; with the whole screen that is no longer
        // true, and a list this long is expected to flick downwards.
        flow: GridView.FlowLeftToRight
        // Columns sized so a name fits, rather than a fixed count: with the
        // keyboard out there is room for four, and squeezing three across the
        // full width would just pad them.
        cellWidth: width / Math.max(3, Math.floor(width / 250))
        cellHeight: 76
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: Library

        delegate: Item {
            id: cellRoot
            // ONE PER ROLE, resolved by the delegate's own context. v1 aliases
            // `modelData` onto the delegate root because object-scope lookup
            // reaches the enclosing component root and not up the parent chain,
            // and the star's handler is two levels down. Roles have no such
            // question.
            required property string name
            required property int bank
            required property int program
            required property string category
            required property var attributes
            required property bool favourite
            required property bool placed
            required property bool current
            // A SAVED SETTING is a row of its own, straight after its preset,
            // and reports its preset's name, slot and tags through the roles
            // above — so a setting's spine is its preset's category and its
            // `bank`/`program` are the slot it recalls. These three are the
            // setting's own.
            required property bool isSetting
            required property int settingId
            required property string settingName

            // Set when the hold below opens RENAME/DELETE, so the release
            // that follows is not ALSO a tap — `MatrixCell.qml`'s peek, the
            // same guard for the same reason: a TapHandler reports a press
            // and release as `tapped` whatever the time between them.
            property bool longPressFired: false

            width: results.cellWidth
            height: results.cellHeight

            Rectangle {
                id: cell
                anchors { fill: parent; rightMargin: 6; bottomMargin: 6 }
                radius: Theme.radius
                opacity: cellRoot.placed ? 1 : 0.4

                // THE RESTING FILL, HELD OPAQUE ON PURPOSE. It used to be
                // `Theme.fade(tag, 0.30)` — the tag's colour at 30% over the
                // page wash — and that cannot be pressed (docs/TRAPS_SURFACE.md
                // "Theme.pressed() returns an OPAQUE colour"). Blended from the
                // wash it is drawn on instead, which is the same colour by a
                // different route.
                readonly property color rest: cellRoot.current
                    ? Theme.blend(Theme.pageWash("presets"),
                                  Theme.tagColour(cellRoot.category), 0.30)
                    : Theme.well

                // §5 of the design doc: one rule for press feedback, and it
                // lifts towards ink so it composes with what the cell is already
                // doing. A current preset keeps its tint and its 2px border and
                // gets brighter; an ordinary one lifts off the well.
                color: Theme.pressed(cell.rest, cellTap.pressed)
                border { width: cellRoot.current ? 2 : 1
                         color: Theme.pressed(cellRoot.current
                                              ? Theme.tagColour(cellRoot.category)
                                              : Theme.wellEdge, cellTap.pressed) }
                // `Theme.easeTouch` rather than a literal, so
                // `freeze_animations()` can zero it — a literal duration cannot
                // be frozen and a test asserting the pressed colour would race
                // the transition.
                Behavior on color { ColorAnimation { duration: Theme.easeTouch } }

                // The category, as a bar down the leading edge. Tinting the
                // whole cell would make a screen of thirty a patchwork; an edge
                // reads as a spine you can run your eye down.
                Rectangle {
                    anchors { left: parent.left; top: parent.top
                              bottom: parent.bottom; margins: 3 }
                    // Doubled: at 4px the category was a hairline you had to
                    // look for rather than a spine you run your eye down.
                    width: 8
                    radius: 3
                    color: Theme.tagColour(cellRoot.category)
                }

                // Hover preview: the preset's own oscilloscope trace, off
                // `gen_sparklines.py`'s corpus. A MOUSE-ONLY affordance — this
                // is a touch panel in production and `HoverHandler` never
                // fires off a finger, which is expected, not a bug (the same
                // non-exclusive-handler shape as `PointHandler`, CLAUDE.md's
                // "Touch and rotation" trap section — it never takes a grab,
                // so it costs the tap handler below nothing). On the Mac dev
                // build, where a real pointer exists, it is what this whole
                // feature is for.
                //
                // `enabled: cellRoot.placed` because an unplaced row has no
                // bank/program to look a file up by.
                HoverHandler {
                    id: sparklineHover
                    enabled: cellRoot.placed
                }

                // Inset off the SPINE (its own 3+8+3 = 14px) so the category
                // colour still reads while the preview is up, and off the
                // cell's own rounded corners (`Theme.radius`) on the other
                // three sides — simplest way to avoid a square corner poking
                // past a rounded one without a separate clip mask.
                //
                // Declared BELOW the spine and ABOVE the Column: paint order
                // is declaration order absent an explicit `z`, so the name
                // and tag chips draw OVER the trace and stay readable, and
                // the trace draws over (not under) the spine's own rect —
                // which is why it is inset clear of it instead.
                AnimatedImage {
                    id: sparklinePreview
                    objectName: "sparklinePreview"
                    anchors { fill: parent
                              leftMargin: 14; rightMargin: Theme.radius
                              topMargin: Theme.radius; bottomMargin: Theme.radius }
                    fillMode: AnimatedImage.PreserveAspectCrop
                    asynchronous: true
                    // Only asked for while actually hovered — `Ui.
                    // sparklineUrl()` is a lookup (one `Path.is_file()`), not
                    // a stored fact, so this is one stat call per hover-in,
                    // not a per-frame cost, and NOTHING decodes or animates
                    // for a cell nobody is pointing at. "" for a preset with
                    // no capture at all (four, permanently — see TODO.md) or
                    // one the corpus sweep has not reached yet; `source: ""`
                    // is simply blank and never `AnimatedImage.Error`, which
                    // is the whole reason the check lives in Python and not
                    // in this file's own `onStatusChanged` (see `Ui.
                    // sparklineUrl`'s docstring on the fault-flash risk).
                    source: sparklineHover.hovered
                        ? Ui.sparklineUrl(cellRoot.bank, cellRoot.program) : ""
                    // Full-tile but semi-opaque rather than a flat swap, so
                    // the reveal reads as a translucent overlay laid on top
                    // of the resting tile instead of replacing it outright —
                    // there is no existing precedent on this surface for a
                    // media preview to match, so this is a judgment call,
                    // not a measured budget the way `Theme.glassAlpha` is.
                    // Gated on `status === Ready` rather than on `hovered`
                    // alone so the fade-IN waits for a real frame instead of
                    // animating up over whatever the item last painted.
                    opacity: status === AnimatedImage.Ready ? 0.88 : 0
                    Behavior on opacity { NumberAnimation { duration: Theme.easeTouch
                                                            easing.type: Easing.OutCubic } }
                }

                Column {
                    visible: !cellRoot.isSetting
                    anchors { left: parent.left; right: parent.right
                              verticalCenter: parent.verticalCenter
                              leftMargin: 22; rightMargin: 34 }
                    spacing: 3

                    // THE NAME CARRIES THE CATEGORY, brightened. The cell
                    // already had the colour twice — the spine and the border
                    // when current — and the name, which is the largest thing in
                    // the cell and the thing you are actually reading, was the
                    // one part drawn in plain ink. A screen of thirty read as
                    // thirty grey rows with a stripe you had to look for.
                    //
                    // Lifted 0.4 toward ink rather than used neat: the tag table
                    // sets Category at the spine's own lightness, which is right
                    // for an 8px bar and too dark for a word.
                    Text {
                        width: parent.width
                        text: cellRoot.name
                        color: Theme.blend(Theme.tagColour(cellRoot.category),
                                           Theme.ink, 0.4)
                        elide: Text.ElideRight
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeTab + 2
                               weight: cellRoot.current ? Font.DemiBold : Font.Normal }
                    }

                    // Clipped rather than elided: a half-drawn word at the cell
                    // edge reads as damage, and these are supporting detail —
                    // losing the last one costs nothing.
                    Item {
                        width: parent.width
                        height: 17
                        clip: true

                        Row {
                            spacing: 3
                            Repeater {
                                model: cellRoot.attributes
                                Rectangle {
                                    required property var modelData
                                    width: attr.implicitWidth + 9
                                    height: 17
                                    radius: 2
                                    // The tag's own colour, so a row's
                                    // attributes are told apart by colour as
                                    // well as by reading them — and the same tag
                                    // matches its chip on the preset panel and
                                    // in the detail.
                                    color: Theme.fade(Theme.tagColour(modelData.code), 0.26)
                                    Text {
                                        id: attr
                                        anchors.centerIn: parent
                                        text: modelData.name
                                        // The tag's own colour on the word, same
                                        // reason as the preset panel's chips: at
                                        // arm's length the wash is a whisper and
                                        // the word is what the eye actually gets.
                                        color: Theme.tagColour(modelData.code)
                                        font { family: Theme.faceLabel
                                               pixelSize: Theme.sizeMicro - 1 }
                                    }
                                }
                            }
                        }
                    }
                }

                // A SAVED SETTING'S FACE: its own name where a preset's goes,
                // in the same face and the same category-lifted ink, and the
                // preset it belongs to underneath in the faint one — the
                // arrow says "under", which is where it sits in the list.
                // No tag chips (they are the preset's, one cell up) and no
                // star (the flag is the preset's too). The right margin is
                // the star's lane given back.
                //
                // A LOADER so the name below exists only on a setting's row:
                // `settingCell` is a registered name, and a preset's cell
                // carrying it invisible would answer every `find_all` with
                // six hundred settings that are not there.
                Loader {
                    active: cellRoot.isSetting
                    anchors { left: parent.left; right: parent.right
                              verticalCenter: parent.verticalCenter
                              leftMargin: 22; rightMargin: 12 }
                    sourceComponent: Column {
                        objectName: "settingCell"
                        spacing: 3

                        Text {
                            width: parent.width
                            text: cellRoot.settingName
                            color: Theme.blend(Theme.tagColour(cellRoot.category),
                                               Theme.ink, 0.4)
                            elide: Text.ElideRight
                            font { family: Theme.faceLabel
                                   pixelSize: Theme.sizeTab + 2 }
                        }
                        Text {
                            width: parent.width
                            height: 17
                            text: "\u21b3 " + cellRoot.name
                            color: Theme.inkFaint
                            elide: Text.ElideRight
                            verticalAlignment: Text.AlignVCenter
                            font { family: Theme.faceLabel
                                   pixelSize: Theme.sizeMicro + 2 }
                        }
                    }
                }

                TapHandler {
                    id: cellTap
                    // `!starTap.pressed` IS THE BELT ALONGSIDE THE BRACES
                    // BELOW. `gesturePolicy: DragThreshold`'s passive grab
                    // and the star's own higher z-order were measured
                    // sufficient against MOUSE-simulated taps (the table
                    // below), but this panel's touch is genuine multitouch
                    // protocol B — a different event stream than
                    // `QTest.mousePress` synthesises, and CLAUDE.md's own
                    // trap on it: "single-touch behaviour is always a
                    // userspace bug, never the panel." Refusing outright for
                    // the whole DURATION a finger is down on the star —
                    // rather than trusting grab arbitration to have sorted
                    // out which handler owns the point by release — cannot
                    // depend on that nuance either way.
                    enabled: cellRoot.placed && !starTap.pressed
                    // WRITTEN OUT ALTHOUGH IT IS THE DEFAULT, because the two
                    // alternatives read better on paper and both break the star.
                    // All three were measured against four requirements — light
                    // up while held, go dark when the finger leaves, do not load
                    // on a flick, and do not load when the star two levels up is
                    // what was tapped:
                    //
                    //   DragThreshold        ✓ ✓ ✓ ✓
                    //   WithinBounds         ✓ ✓ ✓ ✗  also loads the preset
                    //   ReleaseWithinBounds  ✓ ✗ ✓ ✗  also loads it, and stays
                    //                                 lit while the finger is
                    //                                 away from the cell
                    //
                    // Both of the others take an EXCLUSIVE grab, and that is
                    // what does it: the star's own handler is on top and still
                    // fires, so starring a preset recalled it as well.
                    // `DragThreshold` takes a passive grab and yields.
                    //
                    // What it costs: the tap is cancelled once the finger
                    // travels `startDragDistance`, measured at 10px here, so a
                    // slide of 12px inside a 250x70 cell aborts a tap that never
                    // left it. That is the same bargain every other target on
                    // this surface makes, and it is what lets a flick through a
                    // ~600-preset grid scroll instead of loading whatever it
                    // started on.
                    gesturePolicy: TapHandler.DragThreshold
                    // Cleared at the START of every press: a press that is
                    // cancelled (a flick steals it) never reaches `onTapped`,
                    // and a flag left set would swallow the next real tap.
                    onPressedChanged: if (pressed) cellRoot.longPressFired = false
                    onTapped: {
                        if (cellRoot.longPressFired) {
                            cellRoot.longPressFired = false
                            return
                        }
                        if (cellRoot.isSetting)
                            root.pickSetting(cellRoot.settingId)
                        else
                            root.pick(cellRoot.bank, cellRoot.program)
                    }
                }

                // THE HOLD — RENAME and DELETE for a saved setting, and for
                // nothing else: a preset has nothing a long-press would do, and
                // a gesture that does nothing must not look as if it might.
                // A Timer on `cellTap.pressed` and not `longPressThreshold`,
                // which needs Qt 6.15 — `MatrixCell.qml`'s reasoning, and its
                // 450ms. Opening the modal disables the browser under the
                // finger, which cancels the press; the flag covers the case
                // where the release lands first.
                Timer {
                    interval: 450
                    running: cellRoot.isSetting && cellTap.pressed
                    onTriggered: {
                        cellRoot.longPressFired = true
                        ViewState.settingActions = cellRoot.settingId
                    }
                }

                // On top of the cell's own handler, so starring never recalls.
                // Given a real target rather than relying on the glyph's own
                // bounds: a 20px character is a poor thing to hit on glass.
                Item {
                    anchors { right: parent.right; top: parent.top
                              rightMargin: 6; topMargin: 4 }
                    width: 40
                    height: 34
                    // The flag is the PRESET'S; a setting under it has none.
                    visible: !cellRoot.isSetting

                    Text {
                        anchors.centerIn: parent
                        text: cellRoot.favourite ? "★" : "☆"
                        // PRESSED IS A THIRD STATE, not a shade of the other
                        // two. The star had `favourite ? coral : inkFaint` and
                        // nothing else, so it was identical under a finger —
                        // and the toggle it performs is invisible until the
                        // finger LIFTS, which makes it the worst case for
                        // having no press feedback: you cannot tell a tap that
                        // landed from one that missed until after it has
                        // either happened or not.
                        //
                        // Found by the restored `test_press.py`. It took a
                        // suite run rather than the file alone, because
                        // pressing one star rebuilds the grid and a NEIGHBOUR's
                        // rebuild changed this one's appearance between the
                        // two reads — three of the four cells passed by
                        // accident. A false pass from a side effect is what a
                        // per-target appearance check cannot see on its own.
                        color: starTap.pressed ? Theme.ink
                             : cellRoot.favourite ? Theme.coral : Theme.inkFaint
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeTab + 4 }
                    }

                    TapHandler {
                        id: starTap
                        enabled: cellRoot.placed && !cellRoot.isSetting
                        // No `Qt.callLater` here. It runs its closure OUTSIDE
                        // the QML binding scope, so component ids are not
                        // resolvable in it — the previous version threw
                        // "ReferenceError: results is not defined" every single
                        // time, silently. The view keeps its place on its own.
                        onTapped: Library.toggleFavourite(cellRoot.bank,
                                                          cellRoot.program)
                    }
                }
            }
        }

        Text {
            anchors.centerIn: parent
            visible: results.count === 0
            text: "nothing matches"
            color: Theme.inkFaint
            font { family: Theme.faceLabel; pixelSize: Theme.sizePreset; italic: true }
        }
    }

    // A SIBLING of the grid, not a child. A `Flickable`'s default property puts
    // declared children in its `contentItem` — which is how the "nothing
    // matches" notice above gets away with it, since an empty grid has nothing
    // to scroll — and a hint written inside would slide away with the rows it
    // reports on.
    //
    // It rides in the 6px gutter the delegates already leave at their right
    // edge, so it costs the results nothing. Anchored to the GRID rather than to
    // the browser because the grid's width ANIMATES when the keyboard appears,
    // and the hint has to arrive with it.
    ScrollHint {
        target: results
        anchors { right: results.right; rightMargin: 1
                  top: results.top; bottom: results.bottom }
    }

    // ── Keyboard, only while typing ──────────────────────────────────────
    Item {
        anchors { right: parent.right; top: filters.bottom; bottom: parent.bottom
                  rightMargin: Theme.gap; topMargin: 8; bottomMargin: Theme.gap }
        width: root.keyboardWidth
        visible: root.typing

        Keyboard {
            objectName: "searchKeyboard"
            anchors { fill: parent; bottomMargin: done.height + 8 }
            onTyped: (c) => Library.appendSearch(c)
            onDeleted: Library.backspace()
            onCleared: Library.clearBrowse()
            // Return and Escape from a USB keyboard both mean DONE here: a
            // search has nothing to confirm and nothing to throw away.
            onAccepted: root.typing = false
            onCancelled: root.typing = false
        }

        Rectangle {
            id: done
            objectName: "keyboardDone"
            anchors { bottom: parent.bottom; left: parent.left; right: parent.right }
            height: 44
            radius: Theme.radius
            color: Theme.well
            border { width: 1; color: Theme.wellEdge }
            Text {
                anchors.centerIn: parent
                text: "DONE"
                color: Theme.inkDim
                font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                       letterSpacing: 2.4; weight: Font.DemiBold }
            }
            TapHandler { onTapped: root.typing = false }
        }
    }
}
