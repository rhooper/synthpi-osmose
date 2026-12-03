// SwipeZone.qml — a sideways swipe, as one event.
//
// ON THE RELEASE, NOT ON THE WAY. Turning the screen disables what is under
// the finger, and a gesture cut off in the middle has its remaining moves
// delivered to whatever is there next — which is another of these.
//
// BENEATH A CONTROL THIS LOSES, AND THAT IS THE DESIGN. `RelativeDrag` takes
// an exclusive grab and the topmost one is offered it first, so a drag that
// starts on a knob is the knob's — sideways is its gain rail — while a drag
// that starts on anything that only takes taps is a swipe.

import QtQuick

Item {
    id: root

    // +1 for a swipe LEFT (the next screen), -1 for one to the right.
    signal swiped(int step)

    // How far counts, and how level it must be. A tenth of the panel: past
    // any wobble in a tap or a missed knob, well inside one thumb's travel.
    readonly property real reach: 120
    readonly property real level: 2

    RelativeDrag {
        id: drag
        property real dx: 0
        property real dy: 0
        onBegan: { dx = 0; dy = 0 }
        onMovedBy: (x, y) => { dx = x; dy = y }
        onDraggingChanged: {
            if (!dragging && Math.abs(dx) >= root.reach
                    && Math.abs(dx) > root.level * Math.abs(dy))
                root.swiped(dx < 0 ? 1 : -1)
        }
    }
}
