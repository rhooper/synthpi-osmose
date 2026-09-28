// FilterMenu.qml — one tag group, as a menu rather than a wall of chips.
//
// Character alone has 37 codes. Laid out as chips they had to be tiny and
// still overflowed a strip that scrolled sideways, so half of them were
// off-screen and an active one could be somewhere you could not see. A closed
// menu is one target with a readable label, and open it uses the height AND
// the width the panel actually has: entries lay out in COLUMNS (top to
// bottom, then rightward), because on a 1280x400 surface a single column
// held about eight of Character's 37 and the rest lived behind a flick.
//
// The menu stays open after a choice, briefly. Filters combine, so picking one
// often means considering the next, and shutting the instant a row was tapped
// would make setting two an exercise in reopening — but a choice IS a statement
// that you found what you came for, so it gets a much shorter fuse than reading
// does. See shutAfterIdle / shutAfterChoice.
//
// THE SHUT BUTTON NAMES THE CHOICE, not just how many. "Category 1" said that a
// filter was on and made you open the menu to learn which — which matters most
// in the one case you did not set it yourself, arriving here by tapping a tag
// on the patch detail. It shows the tag's own name in the tag's own colour, so
// the group you narrowed and the colour it wears in the results below are one
// fact rather than two.
//
// AND IT CAN BE UNDONE FROM THE OUTSIDE. Until now the only ways to drop a
// filter were to reopen its menu and tap the lit row again, or to press the
// keyboard's `clear` — and that keyboard is only on screen WHILE YOU ARE
// TYPING, so a filter set without ever opening the search box could not be
// cleared at all without going hunting for it. The `✕` clears this group.
//
// AND IT SHUTS ITSELF. There is no scrim over an open list and nowhere on the
// panel that means "not this" — the only ways out were a second tap on the same
// button or a tap on another one, both of which are actions you take to do
// something else. A menu opened by mistake stayed down over the results.

import QtQuick
import Osmose

Item {
    id: root

    property string group: ""
    property var codes: []            // [{code, name}]
    property var active: []
    // Which group is open — owned by the parent, so exactly one menu is ever
    // down. Two open at once genuinely overlap: they are parented to the same
    // overlay and placed under their own buttons, and a 37-entry list is far
    // wider and taller than the gap between two buttons.
    property string openGroup: ""
    readonly property bool open: group !== "" && openGroup === group
    // Where the open list is parented. It MUST be an item inside the rotated
    // surface — the panel is portrait and the whole surface is turned 270
    // degrees inside it, so anything parented to the window's contentItem is
    // laid out in the unrotated frame. That is what happened: the lists were
    // drawn 240x381 at (440,890), unrotated, in a window only 400 wide, so
    // they were off-screen entirely and no dropdown ever appeared.
    property Item overlay: null

    signal toggled(string code)
    signal cleared()
    signal requestOpen(string group)     // "" to shut

    // TWO COUNTDOWNS, because a menu you are reading and a menu you have just
    // used are in different states and one number cannot serve both.
    //
    // `shutAfterIdle` has to survive READING. It was calibrated at 6000 when
    // Character was a single scrolling column read in four or five flicks;
    // the columns (2026-08-03) put the whole group on screen at once, but the
    // budget is a READING one rather than a scrolling one — 37 entries take
    // seconds to read however they are arranged, and a still finger over an
    // unscrolled list is exactly the state the 800ms this started as got
    // wrong, when the menu shut in the middle of being read. So the figure
    // is deliberately unchanged: nothing about the columns makes reading
    // faster, only reaching.
    //
    // `shutAfterChoice` is short because a choice is a statement that you found
    // what you came for. It is not instant: filters combine, and tapping a
    // second row inside the window restarts it, so picking three tags in a row
    // works — it is only stopping that ends it.
    readonly property int shutAfterIdle: 6000
    readonly property int shutAfterChoice: 1200

    // Which of the two is running. Reset on every open, so the menu always
    // starts out with the reading budget rather than inheriting the last
    // session's hurry.
    property bool justChose: false
    onOpenChanged: justChose = false

    readonly property var chosenCodes: {
        var out = []
        for (var i = 0; i < codes.length; ++i)
            if (active.indexOf(codes[i].code) >= 0)
                out.push(codes[i])
        return out
    }
    readonly property int chosen: chosenCodes.length
    // Taken in the GROUP's order rather than the selection's: `active` is a set
    // on the Python side and arrives sorted by two-letter code, which is an
    // order nothing on screen shows, so the button would otherwise name a
    // different tag depending on which happened to sort first.
    readonly property color chosenTint:
        chosen > 0 ? Theme.tagColour(chosenCodes[0].code) : Theme.coral

    implicitWidth: 190
    implicitHeight: 46

    // ── The widest name in this group ───────────────────────────────────
    // Character runs to "Electric Piano" and Type to "Sound Design"; at the old
    // fixed 240 those elided inside a menu that had most of a 1280px panel
    // going spare. MEASURED rather than guessed, because the Pi measures text
    // differently from the Mac — the same Flow wrapped to three rows there and
    // four here.
    //
    // Assigned from a function, not written as a binding: a binding that sets
    // `metrics.text` while computing something that reads `metrics.width` is a
    // loop.
    property real widest: 0
    TextMetrics {
        id: metrics
        font { family: Theme.faceLabel; pixelSize: Theme.sizeTab }
    }
    function measure() {
        var w = 0
        for (var i = 0; i < codes.length; ++i) {
            metrics.text = codes[i].name
            w = Math.max(w, metrics.width)
        }
        widest = w
    }
    onCodesChanged: measure()
    Component.onCompleted: measure()

    Rectangle {
        id: button
        anchors.fill: parent
        radius: Theme.radius
        // The chosen tag colours its own button, so the strip says which
        // filters are on AND what colour they wear in the results without
        // being read at all.
        // OPAQUE AT REST, via `Theme.washed` — see docs/TRAPS_SURFACE.md
        // "Theme.pressed() returns an OPAQUE colour".
        color: Theme.pressed(
            root.open ? Theme.washed(Theme.ink, 0.14)
                      : (root.chosen > 0 ? Theme.washed(root.chosenTint, 0.16)
                                         : Theme.well),
            buttonTap.pressed)
        border { width: 1
                 color: root.chosen > 0 ? root.chosenTint : Theme.wellEdge }

        Text {
            id: caption
            anchors { left: parent.left; leftMargin: 14
                      right: clear.visible ? clear.left : chevron.left
                      rightMargin: 6
                      verticalCenter: parent.verticalCenter }
            elide: Text.ElideRight
            // ONE choice is named. Several cannot be — the button holds one
            // name — so the first is named and the rest counted, which still
            // says more than a bare total did.
            text: root.chosen === 0 ? root.group
                : root.chosen === 1 ? root.chosenCodes[0].name
                : root.chosenCodes[0].name + " +" + (root.chosen - 1)
            color: root.chosen > 0 ? root.chosenTint : Theme.inkDim
            font { family: Theme.faceLabel; pixelSize: Theme.sizeTab
                   weight: root.chosen > 0 ? Font.DemiBold : Font.Normal }
        }

        Text {
            id: chevron
            anchors { right: parent.right; rightMargin: 12
                      verticalCenter: parent.verticalCenter }
            text: root.open ? "▴" : "▾"
            color: Theme.inkDim
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
        }

        TapHandler {
            id: buttonTap
            onTapped: root.requestOpen(root.open ? "" : root.group)
        }

        // INSIDE the button, and declared after the chevron. Both matter.
        // Inside, because anchoring reaches only a parent or a SIBLING and the
        // chevron is the button's child — as a sibling of the button this threw
        // "Cannot anchor to an item that isn't a parent or sibling" on every
        // render. After, because it overlaps the button's own tap handler and
        // this is the control that UNDOES something, so it has to win. 40px of
        // target for a 15px glyph, for the same reason.
        Item {
            id: clear
            objectName: "filterClear"          // so a test can press it
            visible: root.chosen > 0
            anchors { right: chevron.left
                      verticalCenter: parent.verticalCenter }
            width: 40
            height: parent.height
            // NO PRESS COLOUR OF ITS OWN, AND IT IS MEASURED RATHER THAN
            // ASSUMED. This sits INSIDE the button and overlaps its handler;
            // pressing here leaves `clearTap.pressed` FALSE and lights the
            // BUTTON instead — checked directly, `self: False  parent: True`.
            // So the control does answer a finger; the reaction simply belongs
            // to the item underneath it.
            //
            // A binding on `clearTap.pressed` was written here and removed
            // again for that reason: it would never have become true, which is
            // a property accepted and rendered nowhere. `test_press.EXEMPT`
            // carries the exemption and the measurement.
            Text {
                anchors.centerIn: parent
                text: "✕"
                color: root.chosenTint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
            }
            TapHandler { id: clearTap; onTapped: root.cleared() }
        }
    }

    // The list. Parented to the browser rather than to the button, so it can
    // be taller and WIDER than the strip the button lives in — but never above
    // the surface, or it leaves the rotation behind.
    //
    // MULTI-COLUMN, as of 2026-08-03, because the panel is 1280x400 — wide and
    // short. A single column at the 38px row height holds about eight entries
    // in the room under the bar, so Character's 37 spent its life behind four
    // flicks of vertical scrolling. Laid out in columns the whole group is on
    // screen at once: entries fill a column top to bottom, then the next
    // column to its right. The panel GROWS rightward from its own button
    // first; when the surface's right edge runs out, `place()`'s clamp slides
    // it leftward instead — which is the asked-for order, stated once in the
    // clamp rather than per column — and only when the whole width is spent
    // does it scroll, SIDEWAYS, never down. Sideways is the axis this panel
    // actually has, and vertical overflow is structurally impossible here:
    // `rowsPerColumn` is derived from the room below the button, so the
    // column count absorbs whatever the group holds.
    Item {
        id: panel
        objectName: "filterMenuPanel"      // so a test can find it
        parent: root.overlay !== null ? root.overlay : root
        visible: root.open

        readonly property int rowHeight: 38
        readonly property int colSpacing: 8

        // How many rows one column can hold in the room under the bar. `y` is
        // set by `place()`, so this settles on the frame the menu opens —
        // every button lives in the same 46px strip, so it never moves after
        // that. Never below one, or an absurdly short overlay would divide by
        // zero further down.
        readonly property real roomBelow:
            (parent ? parent.height : 400) - y - Theme.gap
        readonly property int rowsPerColumn:
            Math.max(1, Math.floor((roomBelow - 12) / rowHeight))
        readonly property int columnCount:
            Math.max(1, Math.ceil(root.codes.length / rowsPerColumn))
        // ...and once the column count is settled, the rows are BALANCED
        // across it: ten Category codes at a capacity of eight drew as a full
        // column beside a two-entry one, with the panel's whole height spent
        // covering results a shorter menu would have left readable. Balancing
        // never adds a column — ceil(n / ceil(n / cap)) <= cap — so capacity
        // is untouched and only the dead space under a short last column goes.
        readonly property int balancedRows:
            Math.max(1, Math.ceil(root.codes.length / columnCount))
        readonly property int shownRows:
            Math.min(root.codes.length, balancedRows)

        // What one column asks for: the group's widest name, 10 of inset and
        // 34 for the tick column. The 12 of panel margins are paid once, on
        // the whole, not per column.
        readonly property real naturalColumn: root.widest + 44

        // Never narrower than its own button, and never wider than the
        // surface it is drawn in — past that cap the columns keep their
        // natural width and the lane scrolls sideways instead of shrinking,
        // because a column squeezed under its widest name elides exactly the
        // entries it exists to offer.
        readonly property real wanted:
            Math.max(root.width,
                     columnCount * naturalColumn
                     + (columnCount - 1) * colSpacing + 12)
        width: root.overlay !== null
               ? Math.min(wanted, root.overlay.width - Theme.gap * 2)
               : wanted

        // Positioned when it OPENS, not by a binding. mapToItem() is a
        // function call, not a reactive expression: it does not re-evaluate
        // when the menu is laid out, so as a binding it ran once before the
        // Row had positioned anything and every menu landed at x = 0, stacked
        // on top of each other at the left edge.
        function place() {
            if (root.overlay === null)
                return
            var at = root.mapToItem(root.overlay, 0, 0)
            // THE FILL ORDER LIVES IN THIS CLAMP, stated once rather than per
            // column. The panel starts at its own button and its columns grow
            // to the RIGHT of it; when the surface's right edge runs out, the
            // min() slides the panel LEFTWARD instead, so further columns
            // spend the room on the button's other side; and when the max()
            // bites too the whole width is spent, which is exactly the state
            // where the lane inside scrolls sideways. Clamped rather than
            // right-aligned, so it still starts at its own button wherever
            // there is room for it to.
            x = Math.max(Theme.gap,
                         Math.min(at.x, root.overlay.width - width - Theme.gap))
            y = at.y + root.height + 4
        }
        // The clamp above reads `width`, which is only correct once `widest`
        // has been measured — so a menu placed before that would be positioned
        // against the wrong width and stay there.
        onWidthChanged: if (root.open) place()
        onVisibleChanged: if (visible) place()

        // As tall as its tallest column and no taller — a group smaller than
        // one column keeps the short panel it always had. Never taller than
        // the room, by construction: `rowsPerColumn` was derived from it.
        height: shownRows * rowHeight + 12
        z: 50

        Rectangle {
            anchors.fill: parent
            radius: Theme.radius
            color: Theme.chassis
            border { width: 1; color: Theme.wellEdge }
        }

        // IS A FINGER ON THE LIST. A PointHandler never takes an exclusive
        // grab — only a passive one — so it can watch the whole panel without
        // taking the tap away from the row underneath or the flick away from
        // the ListView. A TapHandler or a MouseArea here would do both.
        //
        // It is what makes a HELD finger count as activity. `list.moving` only
        // covers a finger that is dragging or a list still coasting; a finger
        // resting on a row while its owner reads the rest of the list moves
        // nothing, and without this the menu would shut under it.
        PointHandler {
            id: touch
        }

        Flickable {
            id: list
            anchors { fill: parent; margins: 6 }
            clip: true
            contentWidth: lane.width
            contentHeight: height
            flickableDirection: Flickable.HorizontalFlick
            boundsBehavior: Flickable.StopAtBounds

            // Going back to the list is going back to READING, so the short
            // post-choice budget is given up and the long one returns. Without
            // this, one tap would put the menu on a 1.2s fuse for the rest of
            // the time it was open, however much scrolling came after.
            onMovingChanged: if (moving) root.justChose = false

            // What a column is actually DRAWN at. While everything fits the
            // columns share the panel's width — which for one column is the
            // full-width row the menu always had — and once the panel is
            // capped at the surface's edge the max() pins them at their
            // natural width, so overflow becomes sideways travel rather than
            // narrower columns eliding their own entries.
            readonly property real cellWidth:
                Math.max(panel.naturalColumn,
                         (width - (panel.columnCount - 1) * panel.colSpacing)
                         / panel.columnCount)

            // A Grid with ONE dimension pinned — `rows`, filling top to
            // bottom then rightward. Pinning both is the documented trap: it
            // does not re-lay-out when delegates arrive late, and reported
            // 353x0 around eleven visible chips the day it was tried.
            Grid {
                id: lane
                rows: panel.balancedRows
                flow: Grid.TopToBottom
                columnSpacing: panel.colSpacing

                Repeater {
                    model: root.codes

                    delegate: Rectangle {
                        required property var modelData
                        readonly property var entry: modelData
                        readonly property bool on:
                            root.active.indexOf(entry.code) >= 0
                        readonly property color tint: Theme.tagColour(entry.code)
                        width: list.cellWidth
                        height: panel.rowHeight
                        radius: Theme.radius
                        // The tag's own colour, the same one it shows
                        // everywhere else. This used to be presetColour, a
                        // Category-only table, so every Type and Character row
                        // lit up in the same fallback grey and the menus
                        // disagreed with the chips.
                        //
                        // OPAQUE AT REST AND BLENDED FROM THE PANEL, so a
                        // press can lift it. It was `on ? Theme.fade(tint,
                        // 0.28) : "transparent"` with no pressed term anywhere
                        // — a row that answered every finger and looked
                        // identical while held, which the press sweep only
                        // catches when it reaches an open menu inside the
                        // menu's own 6 s fuse, so it sat here from the menu's
                        // first day until 2026-08-03. The pixels at rest are
                        // unchanged: `fade(tint, 0.28)` over the panel's
                        // chassis IS `blend(chassis, tint, 0.28)`, and
                        // "transparent" over chassis IS chassis — see
                        // docs/TRAPS_SURFACE.md "Theme.pressed() returns an
                        // OPAQUE colour" for why that distinction matters.
                        color: Theme.pressed(
                            on ? Theme.blend(Theme.chassis, tint, 0.28)
                               : Theme.chassis,
                            rowTap.pressed)

                        Text {
                            anchors { left: parent.left; leftMargin: 10
                                      right: tick.left; rightMargin: 6
                                      verticalCenter: parent.verticalCenter }
                            elide: Text.ElideRight
                            text: entry.name
                            // EVERY row wears its tag's colour, not only the
                            // chosen ones: it is the same colour that tag has
                            // in the results below and on the patch detail, so
                            // an open menu reads as a legend for what you are
                            // about to see rather than as a list of words. The
                            // unchosen are held back with opacity rather than
                            // with a different colour, so the choice still
                            // reads first without the hue having to change to
                            // say so.
                            color: parent.on ? Theme.ink : parent.tint
                            opacity: parent.on ? 1.0 : 0.75
                            font { family: Theme.faceLabel
                                   pixelSize: Theme.sizeTab
                                   weight: parent.on ? Font.DemiBold
                                                     : Font.Normal }
                        }
                        Text {
                            id: tick
                            anchors { right: parent.right; rightMargin: 10
                                      verticalCenter: parent.verticalCenter }
                            text: parent.on ? "✓" : ""
                            color: parent.tint
                            font { family: Theme.faceLabel
                                   pixelSize: Theme.sizeTab }
                        }
                        TapHandler {
                            id: rowTap
                            onTapped: {
                                root.toggled(entry.code)
                                root.justChose = true
                            }
                        }
                    }
                }
            }
        }

        // A SIBLING of the list, never a child. A Flickable's default property
        // puts declared children in its contentItem, so a hint written inside
        // it would scroll away with the rows it is reporting on.
        //
        // HORIZONTAL, because that is the only way this menu can overflow now
        // — the column count absorbs the vertical. It sits in the panel's own
        // 6px bottom margin rather than taking height from the rows, and it
        // hides itself while everything fits, which with today's tag tables
        // is always: 37 Character codes make five columns of a 1262px cap.
        // It exists because the cap is derived from MEASURED text and the Pi
        // measures text differently from the Mac — the day a group outgrows
        // the surface, the degradation must be sideways travel that says so,
        // never entries silently clipped at the edge.
        ScrollHint {
            target: list
            horizontal: true
            anchors { left: parent.left; leftMargin: 6
                      right: parent.right; rightMargin: 6
                      bottom: parent.bottom; bottomMargin: 2 }
        }
    }

    // THE WAY OUT THAT IS NOT AN ACTION.
    //
    // `running` is a BINDING and there is no restart() anywhere, which is the
    // whole design rather than a stylistic choice: a Timer whose `running` goes
    // false and true again begins its interval from zero, so every term below
    // going false postpones the shut for nothing more than being written down.
    // Calling restart() imperatively would break this binding the first time it
    // ran, and the menu would then shut under a moving list.
    //
    //   root.open      — opening it starts the countdown
    //   list.moving    — dragging or coasting; a flick postpones it
    //   touch.active   — a finger anywhere on the panel, moving or not
    //
    // A row tap is covered by the third: pressing stops the timer, releasing
    // starts a fresh one — this time the SHORT one, because `justChose` is set
    // by the same tap. Changing a running Timer's interval restarts it, so the
    // order those two land in does not matter.
    Timer {
        id: idleShut
        // NO `objectName`. This is a Timer, and `probe.find` walks the
        // VISUAL tree — a name here reads as findable and is not. v1 has
        // one because its tests reach the QObject tree instead.
        interval: root.justChose ? root.shutAfterChoice : root.shutAfterIdle
        running: root.open && !list.moving && !touch.active
        onTriggered: root.requestOpen("")
    }
}
