// Main.qml — the window, the turn, and nothing else.
//
// v1's is 1,482 lines: the header, the macro bay, the preset panel, the detail
// bay, the patch detail, the device menu, the wait mark and the screensavers,
// all in one file, all reaching sideways into each other through `win.`
// properties. That worked and it is why the whole surface had to be read before
// any of it could be changed.
//
// What is left here is the only thing that genuinely belongs to the WINDOW: how
// big it is given how far the surface is turned, and the one `rotation:` line.
// Everything else is `AppShell`.

import QtQuick
import QtQuick.Window
import Osmose

Window {
    id: win

    // The WINDOW matches the physical screen; the SURFACE inside is always
    // 1280x400 and gets turned to fit. On the Pi the panel is a 400x1280
    // portrait panel mounted on its side.
    readonly property int surfaceWidth: 1280
    readonly property int surfaceHeight: 400
    readonly property bool turned: Ui.uiRotation === 90 || Ui.uiRotation === 270

    width: turned ? surfaceHeight : surfaceWidth
    height: turned ? surfaceWidth : surfaceHeight
    visible: true
    title: "Osmose Surface"
    color: Theme.chassis

    // ── The surface, and the ONE place it is turned ──────────────────────
    //
    // Everything below is laid out at a fixed 1280x400 regardless of how the
    // panel is mounted; only this container knows about rotation. Turning it
    // here is a transform on the scene graph, applied by the GPU while drawing,
    // so X can be left at the panel's NATIVE mode with no rotation of its own —
    // which is what keeps page flipping enabled and stops the tearing that read
    // as a refresh fault. Do not put `Option "Rotate"` back in xorg.conf.
    //
    // Qt maps input through this transform too, so every handler below receives
    // coordinates in surface space and there is no second touch-rotation
    // setting to drift out of step with the picture. The one thing that does
    // NOT come free is `DragHandler.translation`, which is in SCENE
    // coordinates — scene Y is what you see as horizontal at 270°. That
    // arithmetic lives in `RelativeDrag.qml` and nowhere else.
    Item {
        id: surface
        objectName: "surface"
        width: win.surfaceWidth
        height: win.surfaceHeight
        anchors.centerIn: parent
        rotation: Ui.uiRotation

        AppShell {
            objectName: "appShell"
            anchors.fill: parent
        }
    }
}
