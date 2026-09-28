################################################################################
# matrix_window.py — which of the two top-level windows is mapped, and who
# decides.
#
# 2026-08-07: the matrix editor is a genuine second `QQuickWindow`
# (`MatrixWindow.qml`), not a page drawn inside `Main.qml`'s own — the
# owner's own words: "matrix should open a new window, not go to a tab, so
# we can have more space." `session.sh` runs no window manager at all (`the
# app is the whole X session`, CLAUDE.md) — there is no compositor to raise,
# lower or fullscreen a second top-level window on this appliance's behalf,
# so THIS app is that window manager, for exactly its own two windows.
#
# ONE PHYSICAL PANEL, NEVER TWO WINDOWS MAPPED AT ONCE. `docs/
# DUAL_PANEL_FEASIBILITY.md` answered a DIFFERENT question — a second
# physical screen — and its finding that one `QQmlApplicationEngine` can
# host more than one top-level `Window` with every singleton shared for
# free is exactly what makes this simpler special case correct: two
# `Window`s, one screen, and `.show()`/`.hide()` alone is the whole of the
# stacking policy, because a window that is not mapped cannot be seen or
# racing to be on top of anything.
################################################################################

from PySide6.QtCore import QObject


class MatrixWindowRouter(QObject):
    """Shows the matrix window and hides the main one, or the reverse.

    Reads `ViewState.page` directly rather than a second stored flag — see
    `ViewState.matrixWindowOpen`'s own docstring for why. Constructed once,
    inside `build_shell`, so it applies uniformly whether the app is driven
    by `main()`, by a test's `build_shell()` call, or by `render_ui.py`
    — none of which go through `main()`'s own `--full` handling for the
    MAIN window today, and this router is what gives the matrix window the
    identical account rather than a second, `main()`-only code path.

    `fullscreen` mirrors `--full`. Left False by every test and by
    `render_ui.py`, which is deliberate: `showFullScreen()` under
    `QT_QPA_PLATFORM=offscreen` (every test in this suite) has no real
    display to cover, and an ordinary `.show()` is what leaves the window's
    QML-declared 1280x400 (or turned) geometry as the thing under test.
    """

    def __init__(self, view, main_window, matrix_window,
                fullscreen: bool = False, parent=None):
        super().__init__(parent)
        self._view = view
        self._main = main_window
        self._matrix = matrix_window
        self._fullscreen = fullscreen
        #: None on construction so the FIRST `sync()` always acts, whichever
        #: way `ViewState.page` starts — never skipped as "no change from
        #: the one true starting state" the way a bool default would be.
        self._matrix_open: bool | None = None
        view.pageChanged.connect(self.sync)
        self.sync()

    def _show(self, window) -> None:
        # NO `.raise_()`. Stacking order only matters between two windows
        # that are BOTH mapped, and `sync()` never leaves that true — the
        # other window is always `.hide()`-d in the same call. Asking for
        # it anyway cost a real warning under `QT_QPA_PLATFORM=offscreen`
        # ("This plugin does not support raise()"), which every test in
        # this suite runs under and `_QmlWatch`/`assert_quiet` both treat
        # as a failure.
        if self._fullscreen:
            window.showFullScreen()
        else:
            window.show()

    def sync(self) -> None:
        """Map whichever window `ViewState.page` now names, unmap the
        other. A no-op past the first call unless the open/closed fact
        itself moved — `pageChanged` fires for every ordinary page change
        too, and `.show()`/`.hide()` on a window already in that state is
        harmless but there is no reason to ask X twice a tick for nothing.
        """
        open_ = self._view.matrixWindowOpen
        if open_ == self._matrix_open:
            return
        self._matrix_open = open_
        if open_:
            if self._main is not None:
                self._main.hide()
            if self._matrix is not None:
                self._show(self._matrix)
        else:
            if self._matrix is not None:
                self._matrix.hide()
            if self._main is not None:
                self._show(self._main)

    def close(self) -> None:
        """Disconnect from `ViewState`. Idempotent, the same discipline
        `Shell.close_policies()` asks of everything else it closes — a
        stray connection into a Python object a test has otherwise finished
        with is exactly the kind of thing that turns into "Internal C++
        object already deleted" three lines later."""
        try:
            self._view.pageChanged.disconnect(self.sync)
        except (RuntimeError, TypeError):
            pass
