################################################################################
# keyinput.py — a plugged-in USB keyboard types where the on-screen one is.
#
# THERE ARE NO TEXT FIELDS ON THIS SURFACE. The browser's search and the
# TextEntryEditor are labels a `Keyboard.qml` fills through its signals, so a
# physical keyboard is supported in ONE place: while an on-screen keyboard is
# visible, this filter turns key presses into that keyboard's own signals —
# a character, a delete, an accept (Return) and a cancel (Escape) — and the
# host cannot tell a finger from a key.
#
# WHILE NO KEYBOARD IS VISIBLE IT CONSUMES NOTHING. Keys pass through, and
# `idle.py` treats a KeyPress as WAKING like a touch, without swallowing it.
#
# ONLY EVENTS ADDRESSED TO A WINDOW. An application-wide filter sees an event
# once per object it is delivered to, and QQuickWindow forwards a key to its
# focus item with a second send — consuming at the window is consuming once.
#
# AN APPLICATION-WIDE EVENT FILTER IS A GLOBAL COST THAT OUTLIVES ITS OWNER
# (CLAUDE.md's trap): `Shell.close_policies()` removes it, like the idle and
# cursor policies.
#
# THE LAYOUT IS THE PI'S X KEYMAP: characters are `event.text()`, as typed.
################################################################################

from PySide6.QtCore import Property, QEvent, QObject, Qt, Signal, Slot
from PySide6.QtGui import QGuiApplication, QWindow


class KeyInput(QObject):
    """Registered as `KeyInput` under `import Osmose`. Relayed by Keyboard.qml."""

    typed = Signal(str)
    deleted = Signal()
    accepted = Signal()
    cancelled = Signal()
    activeChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        # TOKENS, NOT `id()`. A QML item reaches Python as a wrapper that can
        # be freed after the call and its address reused — the same item can
        # arrive with a new `id()` and two items with the same one (CLAUDE.md's
        # trap). Each Keyboard takes a token once and names itself by it.
        self._visible: set[int] = set()
        self._next = 0

    @Slot(result=int)
    def newToken(self) -> int:
        """A Keyboard's own name for itself, taken once when it is created."""
        self._next += 1
        return self._next

    @Slot(int, bool)
    def noteKeyboard(self, token: int, visible: bool) -> None:
        """A Keyboard.qml says whether it is on screen."""
        before = len(self._visible)
        if visible:
            self._visible.add(token)
        else:
            self._visible.discard(token)
        if len(self._visible) != before:
            self.activeChanged.emit()

    @Property(bool, notify=activeChanged)
    def active(self) -> bool:
        return bool(self._visible)

    @Property(int, notify=activeChanged)
    def keyboards(self) -> int:
        """How many are visible — one at most; a test holds it to that."""
        return len(self._visible)

    def handle(self, event) -> bool:
        """Turn one KeyPress into a signal. True if it was taken."""
        code = event.key()
        if code == Qt.Key_Backspace:
            self.deleted.emit()
        elif code in (Qt.Key_Return, Qt.Key_Enter):
            self.accepted.emit()
        elif code == Qt.Key_Escape:
            self.cancelled.emit()
        else:
            text = event.text()
            if not text or not text.isprintable():
                return False
            self.typed.emit(text)
        return True


class KeyInputFilter(QObject):
    """The application-wide half. Installed by `build_shell`, removed by
    `close_policies` through `close()`."""

    def __init__(self, key_input: KeyInput, parent=None):
        super().__init__(parent)
        self._keys = key_input

    def eventFilter(self, watched, event) -> bool:
        if (event.type() == QEvent.KeyPress and self._keys.active
                and isinstance(watched, QWindow)):
            return self._keys.handle(event)
        return False

    def close(self) -> None:
        application = QGuiApplication.instance()
        if application is not None:
            application.removeEventFilter(self)
