// MatrixCell.qml — one patch point in the grid.
//
// Wide and short: ~93 x 28, which is the shape the panel can afford and the
// shape a fingertip is unambiguous about. The 28px finger minimum is met on the
// axis that could fail it; the other axis has three times the slack.
//
// FOUR STATES AND THEY ARE ALL DIFFERENT THINGS TO KNOW.
//
//   empty      nothing here. The commonest cell by a long way, so it is drawn
//              as little as possible — a hairline well and no text — or a
//              window of twelve columns reads as twelve columns of furniture.
//   connected  the value, in the TARGET COLUMN's section colour. Not the row's:
//              a row feeds many columns and the column is what the patch is
//              being read against, which is also how the badge is coloured.
//   muted      real, and silent. Dashed would be the obvious answer and QML has
//              no dashed border, so it is the same fill at a third strength
//              with the value struck through — present, legible, and plainly
//              not doing anything.
//   selected   a coral outline, the surface's one accent, exactly as the
//              navigator's window mark uses it. It is an OUTLINE and not a fill
//              because the fill already means something here.
//
// The value is the SHORT form (`A`, `X`, `.40`) — `core/patch_points.brief`.
// "formula A" does not fit and does not need to: the selected-point band under
// the grid spells out whatever is selected, one tap away.
//
// ─── A FIFTH GESTURE, ON A SWATCH ONLY: THE LONG-PRESS PEEK (2026-08-06) ────
//
// A formula SWATCH in the picker (`swatch && formulaValue`) can be held past
// a threshold to preview its own `FormulaFace` — `MatrixEditor.qml`'s own
// popup, over the picker. `TapHandler.longPressThreshold`/`longPressed()`
// need Qt 6.15; this project targets 6.11.1 (`QT_VERSION_STR`), so the hold
// is timed by hand — a `Timer` bound to `tap.pressed`, the SAME boolean
// `Key.qml`'s own auto-repeat Timer already reads, rather than a second
// TapHandler: two TapHandlers on one Item both take the DEFAULT passive
// grab and neither steals from the other (see the touch-and-rotation traps
// on `TapHandler.gesturePolicy`), so layering a Timer beside the existing
// one is the smaller change and there is only ever one `pressed` boolean to
// reason about.
//
// A LONG PRESS IS STILL A COMPLETE TAP AS FAR AS `TapHandler.tapped` IS
// CONCERNED — press and release with no drag past the threshold fires
// `tapped` REGARDLESS OF DURATION. Left alone, lifting the finger after a
// peek would ALSO commit the swatch just previewed, which is exactly the
// "peek, not a navigation" the owner asked this NOT to be. `longPressFired`
// is the guard: set when the Timer fires, and checked (and cleared) inside
// `onTapped` before anything is emitted — a plain quick tap never sets it,
// so the ordinary picker gesture is entirely unaffected.

import QtQuick
import Osmose

Rectangle {
    id: cell

    objectName: "matrixCell"

    // As `Matrix.grid` delivers one: {row, col, value, muted, brief, section,
    // connected}. One object rather than seven properties, for the reason every
    // delegate in `PatchDetail.qml` takes `required property var model`: naming
    // them individually in a delegate that IS the drawn item shadows the
    // properties the drawing reads.
    property var entry: null
    property bool selected: false

    //: One completed tap on this cell. The RECEIVER arbitrates what it meant —
    //: `Matrix.cellTapped` owns the single/double-tap window, so a double tap
    //: arrives here as two `chosen` emissions and this file stays a drawing.
    //: The handler below keeps the DEFAULT gesture policy on purpose: it is
    //: the only one that takes a passive grab, which is what lets a flick
    //: through the grid scroll instead of activating the cell it started on.
    signal chosen(int row, int col)
    //: Tapped while the cell is a value-palette swatch. A separate signal and
    //: not a flag on `chosen`, because the two carry different things: an
    //: address in one case and a value with its decimal digits in the other.
    signal picked(int value, int decHi)
    //: Whether this cell is a swatch rather than a patch point.
    property bool swatch: false

    //: A formula swatch was held past the long-press threshold — the
    //: selector is `entry.value` itself, `patch_points.formula_selector`'s
    //: own identity in this range (1..44). The RECEIVER
    //: (`MatrixEditor.qml`) asks the instrument and shows the popup for
    //: exactly as long as `peekEnded` has not followed.
    signal peekStarted(int selector)
    //: The hold ended — release, or a drag that cancelled the grab. Always
    //: paired with a `peekStarted`, and harmless to emit without one.
    signal peekEnded()
    //: Whether THIS swatch names a formula at all — a plain value has
    //: nothing for a long-press to show, so the Timer below never arms for
    //: one. `formulaValue` (below) is the identical test the swatch's own
    //: hue already makes; restated here as a name that says what it gates.
    readonly property bool formulaSwatch: cell.swatch && cell.formulaValue
    property bool longPressFired: false

    readonly property bool connected: entry !== null && entry.connected === true
    readonly property bool muted: entry !== null && entry.muted === true
    // Whether this address differs from the STORED preset — what RESET would
    // put back. Palette swatches carry no such field and `=== true` makes the
    // undefined read as false rather than as a warning per frame.
    readonly property bool edited: entry !== null && entry.edited === true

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

    // THE ENTRY'S OWN CATEGORY FIRST, and the column's SECTION second. A patch
    // point is coloured by WHERE IT GOES — the section of the destination
    // column, which is the thing the grid is read against and how the badge is
    // coloured. A value-palette swatch has no destination at all, so it states
    // its own category (`patch_points.PALETTE_CATEGORY`) and is coloured by
    // WHAT IT IS. Inventing a fake `section` for a swatch would have this
    // infer a destination that does not exist.
    readonly property string category:
        entry === null ? ""
      : entry.category !== undefined && entry.category !== "" ? entry.category
      : sectionCategory(entry.section)
    // A FORMULA VALUE CARRIES ITS OWN LETTER'S COLOUR — `Theme.formulaColour`,
    // the generated 26° ramp centred on tone's hue ("give slightly different
    // colors to every letter and prime and sync that to the global palette",
    // 2026-08-03). `value` is on both a grid entry and a swatch entry, and 0
    // (empty, matNC) is outside the ramp by construction.
    readonly property bool formulaValue:
        entry !== null && entry.value !== undefined
        && entry.value >= 1 && entry.value <= 44
    readonly property color hue:
        swatch && formulaValue ? Theme.formulaColour(entry.value, false)
      : category !== "" ? Theme.categoryColour(category, false, false)
      : Theme.ink

    radius: 2
    // OPAQUE AT REST, via `Theme.washed` — see docs/TRAPS_SURFACE.md
    // "Theme.pressed() returns an OPAQUE colour".
    color: Theme.pressed(
               !connected ? Theme.chassis
             : muted ? Theme.washed(hue, 0.14)
             : Theme.washed(hue, 0.34),
               tap.pressed)
    // NAMED — see docs/TRAPS_SURFACE.md "A `border` group crosses to Python
    // as a `QQuickPen` and cannot be read". Without it, a test asserting the
    // selected cell wears the accent would have nothing to look at, and the
    // whole chain from `Matrix.select` down to a pixel could be correct in
    // every part and unattached at the top. These two ARE what the border
    // draws.
    readonly property int edgeWidth: cell.selected ? 2 : 1
    readonly property color edgeColour:
        cell.selected ? Theme.coral
      : cell.connected ? Theme.fade(cell.hue, 0.55)
      : Theme.fade(Theme.ink, 0.08)

    border { width: cell.edgeWidth; color: cell.edgeColour }

    // THE ORANGE CHANGED-MARK — "you have changed this and not saved it".
    // Its own ring rather than a third arm on `edgeColour`, for two reasons:
    // the selection outline and this mark must COMPOSE (a selected, edited
    // cell is both facts at once, so the ring insets 2px under the coral),
    // and `edgeWidth == 2` is the currency the selection tests count in — a
    // mark that widened the border would read as a second selection to every
    // one of them. `Theme.edited` is the vocabulary note: hue 61, not the
    // coral accent and not the alert red.
    Rectangle {
        objectName: "matrixEditedRing"
        visible: cell.edited && !cell.swatch
        anchors { fill: parent; margins: cell.selected ? 2 : 0 }
        radius: 2
        color: "transparent"
        border { width: 2; color: Theme.edited }
    }

    Text {
        anchors.centerIn: parent
        text: cell.entry !== null ? cell.entry.brief : ""
        // A PALETTE SWATCH'S LETTER WEARS ITS OWN HUE ("colorize the values
        // editor cells/text to match the previously established colors",
        // 2026-08-03) — the HELD band, not the resting one, because the fill
        // is the resting hue washed into the well and same-band text on it
        // is the classic way to lose a label. MEASURED, worst pair first:
        // FRACTION (mix) 4.57:1, then tone 4.69, level 4.87, time 5.05,
        // filter 5.17 — all past the 4.5:1 the glass work set as the bar
        // (resting-band text is 3.1:1 across the board, which is why it is
        // not used). Under a finger the lifted fill drops the pair to ~3:1,
        // which is transient and above the large-text line. CLEAR keeps ink:
        // it has no category, deliberately, and inventing a hue for "nothing"
        // would put a colour on the one swatch that means the absence of one.
        //
        // A FORMULA LETTER WEARS ITS OWN colour IN THE GRID TOO, since the
        // same evening — "give slightly different colors to every letter and
        // prime" overturns the grid-letters-stay-ink rule for exactly the 44
        // formula values and no others: the grid's FILLS still colour by
        // destination column (the badge's own rule, unchanged), and a
        // constant or an axis letter stays ink there. The ramp's held band
        // measures 4.54:1 at worst over the grid's section washes.
        color: cell.muted ? Theme.inkFaint
             : cell.formulaValue
               ? Theme.formulaColour(cell.entry.value, true)
             : cell.swatch && cell.category !== ""
               ? Theme.categoryColour(cell.category, true, false)
             : Theme.ink
        // A mute is a fact about the CONNECTION and not about the value, so
        // the value is struck rather than dimmed away: you still have to be
        // able to read what it was in order to decide whether to bring it back.
        font { family: Theme.faceValue; pixelSize: Theme.sizeLabel
               strikeout: cell.muted }
    }

    TapHandler {
        id: tap
        // The DEFAULT policy, `DragThreshold`, and not one of the exclusive
        // ones: an exclusive grab here would fire the navigator's drag handler
        // as well, and the grid sits directly under it.
        onPressedChanged: {
            // Cleared at the START of every press, not only consumed at the
            // end: a grab that is CANCELLED (a drag steals it, the picker
            // scrolls) skips `onTapped` entirely, and without this a flag
            // left set by an earlier peek would silently swallow the very
            // next ordinary tap on this same swatch.
            if (pressed) cell.longPressFired = false
            else cell.peekEnded()
        }
        onTapped: {
            // A LONG PRESS IS STILL A TAP, as far as this handler is
            // concerned — see the file header. Consuming the flag here,
            // rather than in `onPressedChanged`, means this check never
            // depends on which of the two fires first on release.
            if (cell.longPressFired) {
                cell.longPressFired = false
                return
            }
            cell.swatch ? cell.picked(cell.entry.value, cell.entry.dec_hi)
                        : cell.chosen(cell.entry.row, cell.entry.col)
        }
    }

    // THE HOLD ITSELF — see the file header for why a Timer and not
    // `TapHandler.longPressThreshold` (Qt 6.15+; this project is on 6.11.1).
    // 450ms, the common long-press figure this codebase has no prior constant
    // for. Only ever armed for a formula swatch: a plain value or a grid cell
    // has no `FormulaFace` to show, so holding one does nothing extra — no
    // dead gesture that looks like it might be doing something.
    Timer {
        id: longPress
        interval: 450
        running: cell.formulaSwatch && tap.pressed
        onTriggered: {
            cell.longPressFired = true
            cell.peekStarted(cell.entry.value)
        }
    }
}
