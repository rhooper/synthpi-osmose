// MatrixWindow.qml — the matrix editor's own top-level window.
//
// 2026-08-07: the owner's own words — "matrix should open a new window, not
// go to a tab, so we can have more space, and the new window should always
// be closeable via X from any subview of the matrix editor/viewer." This
// file is `Main.qml`'s sibling, not its child: `osmose/qt/app.py`'s
// `build_qml` loads BOTH files onto the SAME `QQmlApplicationEngine`, so
// `rootObjects()` comes back `[mainWindow, matrixWindow]` and every
// singleton (`Matrix`, `ViewState`, `Theme`, ...) is the identical Python
// instance either window reads — `docs/DUAL_PANEL_FEASIBILITY.md` §4 is
// where that was proven, for a different reason (a second physical panel);
// the mechanism is the same one this reuses.
//
// ONE PHYSICAL PANEL, NOT TWO. `session.sh` runs no window manager — "the
// app is the whole X session" (CLAUDE.md) — so there is nothing to raise,
// lower or fullscreen this window on the app's behalf. `osmose/qt/
// matrix_window.py`'s `MatrixWindowRouter` is what does that job, in
// Python, with `.show()`/`.showFullScreen()`/`.hide()` — deliberately NOT a
// QML `visible:`/`visibility:` binding: an imperative `.show()` call from
// Python PERMANENTLY breaks a `visible:` binding on the same property (Qt
// writes from C++ remove the binding), so the moment `main()` or anything
// else touched this window imperatively, a QML-driven `visible:` here would
// have silently stopped tracking `ViewState.matrixWindowOpen` at all. The
// router owns visibility outright; this file states none.
//
// SAME PHYSICAL GEOMETRY AS `Main.qml`'s OWN `win` — the identical panel,
// turned the identical way — duplicated rather than shared, matching
// `Main.qml`'s own stated scope ("the window, the turn, and nothing else"):
// two four-line computed properties are cheaper than a shared component
// whose only two callers are these two files.
//
// THE CLOSE BUTTON AND THE PRIORITY BADGES ARE DECLARED HERE, AFTER
// `MatrixPage`, so they paint ON TOP of it regardless of which of GRID /
// CONFIG / FORMULAS / MODULES / the value picker / HELP / ADD SOURCE /
// STASH / a formula's own detail is currently occupying `MatrixEditor`'s
// rectangle — see `MatrixWindowChrome.qml`'s own header for why floating
// here, rather than living INSIDE `MatrixPage`/`MatrixEditor`, is what
// makes "reachable from literally every subview" true without touching
// either file's own internal state machine.

import QtQuick
import QtQuick.Window
import Osmose

Window {
    id: win
    objectName: "matrixWindow"

    readonly property int surfaceWidth: 1280
    readonly property int surfaceHeight: 400
    readonly property bool turned: Ui.uiRotation === 90 || Ui.uiRotation === 270

    x: 0
    y: 0
    width: turned ? surfaceHeight : surfaceWidth
    height: turned ? surfaceWidth : surfaceHeight
    // A LITERAL, NOT A BINDING — `Window.visible` defaults to `true`, so
    // stating it here is what keeps this window off screen the instant it
    // loads. `MatrixWindowRouter` owns visibility from here on, entirely in
    // Python (`.show()`/`.hide()`) — see its own docstring for why a QML
    // `visible:`/`visibility:` EXPRESSION was rejected: an imperative write
    // from C++/Python to a property that carries a QML binding silently
    // removes the binding, so the router's very first call would have
    // detached this line from `ViewState.matrixWindowOpen` forever. Setting
    // a literal here costs nothing — the router writes over it before
    // anyone could see the window in its literal, undesired `false` state.
    visible: false
    title: "Osmose Matrix"
    color: Theme.chassis

    Item {
        id: matrixSurface
        objectName: "matrixSurface"
        width: win.surfaceWidth
        height: win.surfaceHeight
        anchors.centerIn: parent
        rotation: Ui.uiRotation

        // NO `onStarred`/`onRestored` HANDLERS ANY MORE — both signals left
        // `MatrixPage.qml` entirely 2026-08-07 (docs/superpowers/specs/
        // 2026-08-07-matrix-window-declutter-design.md). The favourite star
        // is gone from this window outright (the toggle still lives in the
        // preset browser); RESET calls `Library.selectPreset` directly from
        // `MatrixPointBand.qml`'s own cluster now, the identical call this
        // handler used to make on its behalf — see that file's own comment.
        MatrixPage {
            id: matrixPage
            objectName: "matrixPage"
            anchors.fill: parent
        }

        MatrixWindowChrome {
            objectName: "matrixWindowChrome"
            anchors.fill: parent
        }
    }
}
