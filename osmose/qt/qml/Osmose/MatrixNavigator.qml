// MatrixNavigator.qml — all sixty-one columns, and where the window is on them.
//
// THE BADGE, AT NAVIGATOR SIZE. Same sixty-one entries, same section colours,
// same table (`ribbon.SECTION_OF`) — because the preset panel already draws
// this picture above every preset's name and the whole reason to re-use it here
// is that it is a picture people have already learned. What changes is the JOB:
// the badge answers "does this column do anything", one bit, at one device
// pixel a stripe; this answers "how much, and where am I looking", because a
// map you aim at wants the eye pulled toward the dense part.
//
// So it is NOT `PatchRibbon` with a bigger `px`. That control's own comment
// says why: `px` is an integer scale and at 5px three adjacent lit columns draw
// as one 15px block, so the badge stops being countable — which is the whole
// point of the badge and is not the point of this.
//
// ─── ONE TARGET, NOT SIXTY-ONE ──────────────────────────────────────────────
//
// A column here is ~20px wide, under the 28px finger minimum, and making each
// one a tap target would be sixty-one controls nobody can hit. The whole strip
// is ONE target instead: tap anywhere and the window centres on the column you
// touched, drag and it follows. That is a 1200x30 target, which is the largest
// thing on the surface, and it degrades gracefully — a tap that lands one
// column out moves the window by one column, which is invisible.
//
// ...and it is a `PointHandler`, NOT a `DragHandler`. Two reasons, and the
// second is the one that decides it.
//
// `test_controls.py` refuses a `DragHandler` anywhere but `RelativeDrag.qml`,
// because the surface is turned 270° and `translation` is in SCENE coordinates
// — scene X is what you see as vertical — so every copy of that arithmetic is a
// copy of the same bug waiting to be written. There is meant to be one.
//
// And a `PointHandler` is the right shape anyway: it only ever takes a PASSIVE
// grab, so it reports where the finger is without stealing anything, and
// `point.position` is in THIS item's frame — no translation, no rotation, no
// arithmetic to get wrong. The `TapHandler` beside it is what answers a press
// that never moved.

import QtQuick
import Osmose

Item {
    id: root

    // `Matrix.navigator` — {column, section, name, sources, muted}, always 61.
    property var columns: []
    property int windowStart: 0
    property int windowSpan: 12

    signal aimed(int column)

    readonly property int count: columns ? columns.length : 0
    readonly property real pitch: count > 0 ? width / count : 0

    // ─── AN EMPTY COLUMN IS A GAP, AND THE GAP HAS TO BE WIDE ENOUGH TO SEE ──
    //
    // The strip's job is to show the matrix's SHAPE — where this preset put
    // its connections along sixty-one destinations — and a shape is made of
    // its holes as much as its marks. Two things were flattening it, and only
    // the second was ever written down:
    //
    //   1. Every column drew a bar, because the height had a `Math.max(2, …)`
    //      floor. An empty column was a 2px dash in the same colour family at
    //      the same baseline as a loaded one, so the strip read as an unbroken
    //      ruler with some taller ticks — the empty columns were DRAWN rather
    //      than left out, which is the opposite of a gap.
    //
    //   2. A bar was `pitch - 2` wide out of a 20.7px pitch, so two adjacent
    //      loaded columns met with a 2px seam and drew as one 40px block. That
    //      is `PatchRibbon`'s own recorded failure at `px: 5` arriving here by
    //      a different route: a run of three is not countable, and the number
    //      of columns a patch touches is the first thing this strip is asked.
    //
    // So: nothing at all where a column is empty, and a real gutter where it is
    // not. `GUTTER_SHARE` is a share of the pitch rather than a pixel count
    // because the pitch is `width / 61` and the strip is resized by the modal —
    // a fixed 6px gutter would be a third of the pitch on a narrower panel and
    // a hairline on a wider one.
    readonly property real gutterShare: 0.30
    readonly property real gutter: Math.max(2, pitch * gutterShare)
    readonly property real barWidth: Math.max(1, pitch - gutter)

    // Section -> the surface's own category hues. VERBATIM FROM `PatchRibbon`,
    // and the duplication is deliberate rather than a shared helper: these five
    // lines are the join between two vocabularies (the matrix's sections and
    // the panel's control families) and a Theme function for them would put a
    // patch-editor concern into the file every control on the surface reads.
    function sectionCategory(section) {
        switch (section) {
        case "master":  return "level"
        case "effects": return "mix"
        case "filter":  return "filter"
        case "bank":    return "tone"
        case "shape":   return "time"
        }
        return ""                       // "separator" — never lit
    }

    // EVERY TAP TARGET REACTS TO BEING PRESSED, and this one needed saying
    // out loud: the obvious feedback is the window jumping to your finger, and
    // that is no feedback at all for a tap that lands where the window already
    // is. See docs/UI_DESIGN.md §5 on why a press highlight matters here, and
    // docs/TRAPS_SURFACE.md "Theme.pressed() returns an OPAQUE colour" for
    // why it is opaque at rest.
    Rectangle {
        anchors.fill: parent
        radius: Theme.radius
        color: Theme.pressed(Theme.well, follow.active || tap.pressed)
        border { width: 1; color: Theme.wellEdge }
    }

    // ── Where the window is — a LIFTED WELL, not a frame ─────────────────
    //
    // REMOVED 2026-08-07, the coral `matrixWindowMark` and its two dimension-
    // line whiskers (docs/superpowers/specs/archive/2026-08-07-matrix-window-
    // declutter-design.md, the owner's own review) — "the eye does not scan
    // the strip, it goes to the coral" was exactly right, and the declutter's
    // own argument is that the coral had become one signal too many: FAULT,
    // REMOTE, EDITED and MUTED all already own that colour family, and a
    // frame that is never absent is furniture wearing an alarm colour.
    //
    // WHAT REPLACES IT is deliberately BELOW signal level — a rectangle
    // behind the visible span, blended only 6% of the way from `Theme.well`
    // toward `Theme.ink` (`Theme.blend`, not a new function) — because the
    // strip's drag still needs SOME position feedback: this surface's own
    // rule that every tap target reacts still applies to the drag surface,
    // even minimally. It answers "roughly where is the window" without
    // competing with the load bars, which stay the strip's one loud thing —
    // declared BEFORE the bars' own `Repeater` below, so the wash sits
    // strictly UNDER every bar rather than washing over it.
    //
    // WHAT IS LOST, STATED PLAINLY: the whiskers' answer to "how far does the
    // patch extend beyond the window" is GONE, not relocated. Nothing here
    // states that any more. The navigator runs full-bleed now that the corner
    // toggle no longer narrows it (`MatrixPage.qml`'s own nav band holds the
    // mode toggle instead), so the wider pitch makes the bars themselves
    // easier to compare against the lifted band by eye — but that is a
    // mitigation, not a replacement, and the design document says so too.
    Rectangle {
        id: windowWell
        objectName: "matrixWindowWell"
        x: root.windowStart * root.pitch
        width: root.windowSpan * root.pitch
        anchors { top: parent.top; bottom: parent.bottom }
        radius: Theme.radius
        color: Theme.blend(Theme.well, Theme.ink, 0.06)
        // Same easing as the mark it replaces: the window is dragged, so it
        // has to keep up with the finger without lagging it, but a jump on a
        // TAP reads as teleporting. `easeTouch` is the shortest of the three
        // and is what every other press feedback on the surface uses.
        Behavior on x { NumberAnimation { duration: Theme.easeTouch } }
    }

    Repeater {
        model: root.columns

        Rectangle {
            objectName: "matrixNavigatorColumn"
            // On the DELEGATE ROOT: object-scope lookup reaches the enclosing
            // component root, not up the parent chain.
            required property int index
            required property var modelData

            readonly property string category:
                root.sectionCategory(modelData.section)
            readonly property color hue: category
                ? Theme.categoryColour(category, false, false)
                : Theme.ink
            // How much this column carries, as a share of the busiest. A bar
            // rather than a brightness: brightness at 20px reads as
            // antialiasing, and the question the navigator answers is "where
            // is the patch", which is a quantity.
            readonly property int load: modelData.sources + modelData.muted

            // NOTHING WHERE THERE IS NOTHING — see `gutterShare` above.
            visible: load > 0

            x: index * root.pitch + root.gutter / 2
            width: root.barWidth
            anchors { bottom: parent.bottom; bottomMargin: 4 }
            // The floor is 3 and not 2, and it is unreachable rather than
            // decorative: the smallest load a visible bar can have is 1, which
            // is a third of the 16px lane. It is here so that shrinking the
            // strip can never produce a bar too short to see, which would put
            // a loaded column back into the state this control just left.
            height: Math.max(3, Math.min(1, load / 3) * (root.height - 12))
            radius: 1
            antialiasing: false

            // Two states now, where the badge has three. A muted column is
            // real and silent, so it is drawn and drawn faint — dropping it
            // would lose the one column somebody is most likely to be looking
            // for. The badge's third state, "nothing", is this control's GAP.
            color: modelData.sources > 0 ? hue : Theme.fade(hue, 0.35)
        }
    }

    // ── The one target ───────────────────────────────────────────────────
    PointHandler {
        id: follow
        // `active` while a finger is down anywhere on the strip, and
        // `point.position` is in this item's own frame. Emitting on every
        // change is what makes it a drag; emitting on the first is what makes a
        // press aim immediately rather than after the first movement.
        onPointChanged: if (active) root.aimed(root.columnAt(point.position.x))
        onActiveChanged: if (active) root.aimed(root.columnAt(point.position.x))
    }

    // A finger that lands and lifts without moving may produce no point change
    // at all, so the tap is answered separately. The DEFAULT gesture policy,
    // `DragThreshold`, which takes a passive grab and yields — an exclusive one
    // would fire whatever is under it as well.
    TapHandler {
        id: tap
        onTapped: (eventPoint) => root.aimed(root.columnAt(eventPoint.position.x))
    }

    function columnAt(x) {
        if (pitch <= 0)
            return 0
        return Math.max(0, Math.min(count - 1, Math.floor(x / pitch)))
    }
}
