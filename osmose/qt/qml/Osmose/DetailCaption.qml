// DetailCaption.qml — the heading over one block of the patch detail.
//
// Deliberately the smallest type on the page. A caption is NAVIGATION, not
// content: the names and numbers under it are what you came to read, and the
// detail view already asks your eye to find its way around six columns. Set at
// the same size as the content they would compete with it, and a heading that
// competes with what it heads is just noise.
//
// Its height is fixed rather than derived from the font, because the columns
// are budgeted to the pixel against a 400px panel and a caption that measures
// differently on the Pi than on the Mac would push the last row of a column
// out of sight.
//
// `leads` marks a section you can tap to go where its contents live. The mark
// is one angle quote at the far right, which is exactly what the preset panel
// on the macro row uses to say the same thing — one idiom for "this goes
// somewhere", not a second one invented here. A bordered pill was the
// alternative and is wrong at this size: five of them would turn a dense page
// of readings into a page of buttons, and these are headings and words rather
// than controls.

import QtQuick
import Osmose

Text {
    id: caption

    property color tint: Theme.inkFaint
    property bool leads: false

    height: 17
    verticalAlignment: Text.AlignBottom
    elide: Text.ElideRight
    // Keeps a long heading off the chevron: elide measures against the padded
    // width, so the text gives way rather than running underneath the mark.
    rightPadding: leads ? 14 : 0
    color: tint
    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
           letterSpacing: 1.8; weight: Font.DemiBold }

    Text {
        anchors { right: parent.right; verticalCenter: parent.verticalCenter
                  verticalCenterOffset: 1 }
        visible: caption.leads
        text: "›"          // single right angle quote, the panel's own mark
        // The heading's colour, which is the destination page's: the mark and
        // the word it follows say one thing between them.
        color: caption.tint
        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
    }
}
