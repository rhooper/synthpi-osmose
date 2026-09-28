// DetailRow.qml — one line of the patch detail: what it is, and what it says.
//
// The name runs from the left, the reading is flush right, and the gap between
// them is what your eye runs down. The reading is set in the VALUE face for the
// same reason every well on the surface uses it: digits of different widths
// have to line up vertically or a column of numbers reads as ragged rather than
// as a column.
//
// Two optional marks, both carrying meaning the text alone cannot:
//
//   `fraction`  a hairline under the row showing where the value sits in its
//               range. Six macro numbers are six things to read; six lengths
//               are one shape to glance at, and comparing them is the whole
//               point of putting the macros in a column.
//   `marked`    a bar down the leading edge — the same 2px the macro knob uses
//               for the control the mod slider drives, so the mark means the
//               same thing in both places.
//
// The height is fixed, not derived from the text. The six columns are budgeted
// against a 400px panel and rows that measured differently under the Pi's
// condensed font would drop the last one off the bottom.

import QtQuick
import Osmose

Item {
    id: row

    property string lead: ""        // the roman numeral, for the macros
    property string label: ""
    property string value: ""
    property color tint: Theme.inkDim
    // The NAME's colour, which is plain ink on most rows because the name is
    // just a name and the reading is what carries meaning. Two columns set it,
    // and only because the name means something there in its own right: a
    // macro's name is what decides its family colour, and an FX dial's name
    // belongs to the loaded algorithm — both are coloured that way on the
    // surface itself, and a colour that means one thing on the panel and
    // another in the page describing the panel is worse than no colour.
    property color labelTint: Theme.inkDim
    property real fraction: -1      // < 0 draws no level rule at all
    property bool dim: false        // it exists but does nothing here
    property bool marked: false

    implicitHeight: 20

    Rectangle {
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom
                  bottomMargin: 3 }
        width: 2
        radius: 1
        visible: row.marked
        color: row.tint
    }

    Text {
        id: numeral
        anchors { left: parent.left; leftMargin: 6
                  verticalCenter: parent.verticalCenter }
        // Wide enough for "iii", which is the widest of the six and three times
        // the width of "i" — sized to the narrowest of them, the numerals ran
        // into the names beside them.
        width: row.lead !== "" ? 25 : 0
        visible: row.lead !== ""
        text: row.lead
        color: Theme.inkFaint
        font { family: Theme.faceValue; pixelSize: Theme.sizeMicro
               letterSpacing: 0.6 }
    }

    Text {
        id: reading
        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
        text: row.value
        color: row.dim ? Theme.inkFaint : row.tint
        font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
    }

    // Last, and anchored BETWEEN the other two, so when a reading is long
    // ("Long Reverb", "Pedal 2 / Slider") it is the name that gives way. The
    // name is usually guessable from its neighbours; the reading never is.
    Text {
        anchors { left: numeral.right; leftMargin: row.lead !== "" ? 4 : 6
                  right: reading.left; rightMargin: 7
                  verticalCenter: parent.verticalCenter }
        text: row.label
        elide: Text.ElideRight
        // `dim` still wins: a dial this algorithm does not have is drained
        // whatever colour the column would otherwise give its names.
        color: row.dim ? Theme.inkFaint : row.labelTint
        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel }
    }

    // Starts where the NAME does, not where the row does: run it under the
    // numeral as well and it reads as an underline on the numeral rather than
    // as a level belonging to the row.
    //
    // A wash behind the row was tried instead, so that the shorter rows
    // elsewhere on the page could carry one too. It reads as a SELECTION —
    // half the label highlighted — rather than as a length, which is the one
    // thing it must not do.
    Rectangle {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom
                  leftMargin: row.lead !== "" ? 31 : 6; bottomMargin: 1 }
        height: 2
        visible: row.fraction >= 0
        color: Theme.fade(Theme.ink, 0.08)

        // The fill animates its LEVEL, never its width. Width also depends on
        // layout, and an anchored track's width passes through a negative
        // value while its column is still finding its size — a Behavior on
        // width caught that very first change and animated out of it, which
        // under the offscreen backend (where animations never advance) left
        // every early-built rule stuck empty: the renders showed the six
        // PERFORMANCE rules blank while the panel showed them full. The level
        // only changes when a dump changes the VALUE, which is the one change
        // worth easing.
        Rectangle {
            property real level: Math.max(0, Math.min(1, row.fraction))
            height: parent.height
            width: parent.width * level
            color: Theme.fade(row.tint, 0.9)
            Behavior on level { NumberAnimation { duration: Theme.easeExternal } }
        }
    }
}
