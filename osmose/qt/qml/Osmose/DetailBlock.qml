// DetailBlock.qml — one captioned section of the patch detail, and the tap
// that takes you to where its contents actually live.
//
// Every section on this page names something that exists elsewhere on the
// surface: PERFORMANCE is the macro row, GLOBAL FX and MASTER and EQ are three
// of the tabs. None of them was reachable from here, so reading "Threshold
// 103" and wanting to change it meant closing the modal and remembering which
// tab that was on — the page told you everything about the sound except how to
// get at it.
//
// THE WHOLE SECTION IS THE TARGET, not the heading alone. A caption is 17px
// tall, a quarter of a fingertip; a caption plus its rows is at least eighty.
// It also makes the rule one a player can state — you tap the thing you just
// read — rather than one about where exactly to aim within it. The dead space
// under a short section stays dead, deliberately: extending the target to the
// bottom of the column would make two sections in one column behave
// differently from each other depending on which was last.
//
// The destination is named ONCE, in `goesTo`, and it drives both the heading's
// colour and where the tap lands, so a section cannot advertise one page and
// navigate to another.

import QtQuick
import Osmose

Column {
    id: block

    property string caption: ""
    // A page id from osmose.yaml, or "" for a section describing something
    // with no page to go to — the DEVICE facts are matrix ids that no control
    // addresses, so there is nowhere for them to lead and they are not live.
    property string goesTo: ""

    signal chosen(string page)

    // The width is the CALLER'S, always. A Column derives its own width from
    // its children, so a block left to size itself and children sizing
    // themselves from the block would be a binding loop.
    spacing: 0

    DetailCaption {
        width: block.width
        text: block.caption
        // The colour of the page this leads to, now that it leads somewhere.
        // Two sections heading for the same page therefore share a colour,
        // which is the point: the colour is about the destination, not about
        // the section.
        tint: block.goesTo !== "" ? Theme.pageColour(block.goesTo) : Theme.inkFaint
        leads: block.goesTo !== ""
    }

    // The caller's rows follow the caption: children declared where a type is
    // USED are appended to its default property, which for a Column is `data`,
    // so they position after the heading declared above.

    TapHandler {
        enabled: block.goesTo !== ""
        onTapped: block.chosen(block.goesTo)
    }
}
