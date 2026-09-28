// RelativeDrag.qml — the ONE place this surface does rotated-input arithmetic.
//
// ─── WHY IT EXISTS ───────────────────────────────────────────────────────────
//
// **`DragHandler.translation` is in SCENE coordinates.** The surface is turned
// 270° inside its window, so scene Y runs along what you SEE as horizontal — a
// fader reading `translation.y` is actuated by dragging sideways. It is not a
// bug that announces itself: on a development Mac at rotation 0 the two agree
// exactly, so it works perfectly until it reaches the panel.
//
// The correct form is `centroid.position - centroid.pressPosition`, which is in
// the handler's OWN item and therefore mapped through the same transform the
// surface is drawn with. It works at any rotation, including none.
//
// `xAxis.enabled: false` does not help either — those axes are scene axes too.
//
// v1 has four copies of that arithmetic and ONE copy of the warning. This is
// one of each, and `test_rotation.py` drives it at all four rotations.
//
// ─── AND WHY IT ALSO WATCHES THE PRESS ───────────────────────────────────────
//
// A control has to look touched from the instant a finger lands, not from the
// moment it has travelled far enough to count as a drag — `startDragDistance`
// is 10px, which is a visible pause on glass. A `DragHandler` only goes active
// past that threshold, and it takes an EXCLUSIVE grab when it does.
//
// `PointHandler` is how to know a finger is down without taking it: it only
// ever grabs passively, so it can watch an area without stealing the tap below
// or the flick around it. `Flickable.moving` cannot answer this — a resting
// thumb moves nothing.
//
// ─── USING IT ────────────────────────────────────────────────────────────────
//
//     RelativeDrag {
//         id: touch
//         anchors.fill: parent
//         enabled: !root.unused
//         onBegan: pressValue = root.value
//         onMovedBy: (dx, dy) => { ...pressValue and dy... }
//     }
//
// `dx`/`dy` are pixels since the press, along the axes you SEE. Consumers scale
// them by whatever they are drawn against — the knob by its cap's height, the
// well by its slot's, the caliper by one step of its ruler — so the travel a
// gesture needs matches the size of the thing under the finger.

import QtQuick

Item {
    id: root

    // Handlers act on their parent item's area, so an unsized RelativeDrag is
    // a control that cannot be touched — silently, since nothing about it looks
    // wrong. Filling the parent is what every consumer wants; override it only
    // to make the target SMALLER than the control, never larger.
    anchors.fill: parent

    // `enabled` is INHERITED, not redeclared. `Item` already has one, and
    // shadowing it is a warning at load — "overrides a member of the base
    // object" — plus two truths about the same question, of which the handlers
    // below would honour the wrong one. An Item's `enabled: false` already
    // stops every handler inside it, which is the whole requirement.

    // A finger is down: pressed OR dragging. Controls read this for their held
    // colour, so it must be true before the drag threshold is crossed.
    readonly property bool pressed: point.active || drag.active
    // Travelling. Distinct from `pressed`, because a control that is being read
    // rather than moved should not animate away from you.
    readonly property bool dragging: drag.active

    // Emitted once, when the drag starts. Consumers latch whatever the gesture
    // is relative TO — the value under the finger at the moment it landed.
    signal began()
    // Emitted on every move, with the travel since the press IN LOCAL PIXELS.
    signal movedBy(real dx, real dy)

    PointHandler { id: point }

    DragHandler {
        id: drag
        // `target: null` — this moves a VALUE, never an item. Left at its
        // default the handler drags the control itself out of the row.
        target: null

        onActiveChanged: if (active) root.began()

        onTranslationChanged: {
            if (!active)
                return
            // LOCAL, not `translation`. See the header: this one line is the
            // whole reason this file exists.
            root.movedBy(centroid.position.x - centroid.pressPosition.x,
                         centroid.position.y - centroid.pressPosition.y)
        }
    }
}
