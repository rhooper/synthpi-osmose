################################################################################
# test_keyinput.py — a plugged-in USB keyboard types where the on-screen one is.
#
# Two halves. The filter itself, against a bare QWindow: it consumes keys only
# while a keyboard is on screen and leaves them alone otherwise. And the whole
# surface, through the real window: what is typed lands in the browser's search,
# Return and Escape are its DONE — and a key wakes a dimmed or saving panel
# without being swallowed, which is the idle policy's half.
################################################################################

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent, QWindow
from PySide6.QtTest import QTest

from osmose.core.idle import AWAKE, SAVER, IdleMachine
from osmose.qt.idle import IdlePolicy
from osmose.qt.keyinput import KeyInput, KeyInputFilter
from osmose.qt.models import Device

from .surface import Surface, app, run_for


@pytest.fixture
def application():
    return app()


class SinkWindow(QWindow):
    def __init__(self):
        super().__init__()
        self.seen: list = []

    def event(self, event) -> bool:
        if event.type() in (QEvent.KeyPress, QEvent.KeyRelease):
            self.seen.append(event.type())
            return True
        return super().event(event)


def key(application, target, code, text=""):
    application.sendEvent(target, QKeyEvent(QEvent.KeyPress, code, Qt.NoModifier, text))


def filtered(application):
    keys = KeyInput()
    filt = KeyInputFilter(keys)
    application.installEventFilter(filt)
    return keys, filt


def test_keys_pass_through_when_no_keyboard_is_visible(application):
    keys, filt = filtered(application)
    try:
        got = []
        keys.typed.connect(got.append)
        sink = SinkWindow()
        key(application, sink, Qt.Key_A, "a")
        assert sink.seen == [QEvent.KeyPress]
        assert got == []
    finally:
        application.removeEventFilter(filt)


def test_an_active_keyboard_takes_the_keys(application):
    keys, filt = filtered(application)
    try:
        token = keys.newToken()
        keys.noteKeyboard(token, True)
        events = []
        keys.typed.connect(lambda c: events.append(("typed", c)))
        keys.deleted.connect(lambda: events.append(("deleted",)))
        keys.accepted.connect(lambda: events.append(("accepted",)))
        keys.cancelled.connect(lambda: events.append(("cancelled",)))
        sink = SinkWindow()
        key(application, sink, Qt.Key_A, "A")
        key(application, sink, Qt.Key_Exclam, "!")
        key(application, sink, Qt.Key_Backspace, "\b")
        key(application, sink, Qt.Key_Return, "\r")
        key(application, sink, Qt.Key_Escape, "\x1b")
        key(application, sink, Qt.Key_Shift)          # no text: not consumed
        assert events == [("typed", "A"), ("typed", "!"), ("deleted",),
                          ("accepted",), ("cancelled",)]
        assert sink.seen == [QEvent.KeyPress]          # only the bare SHIFT
        keys.noteKeyboard(token, False)
        assert not keys.property("active")
    finally:
        application.removeEventFilter(filt)


def test_a_key_wakes_an_idle_panel_and_is_not_swallowed(application):
    device = Device()
    device.set_seen(True, "test wire")
    policy = IdlePolicy(application, device,
                        machine=IdleMachine(dim_after=0, saver_after=0))
    try:
        policy.pump()
        assert device.idleState == SAVER
        sink = SinkWindow()
        key(application, sink, Qt.Key_A, "a")
        assert device.idleState == AWAKE
        assert sink.seen == [QEvent.KeyPress]
    finally:
        policy.close()


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def type_text(window, text):
    """`QTest.keyClicks` is QWidget-only; a QQuickWindow takes one key at a time."""
    for char in text:
        QTest.keyClick(window, char)


def typing_browser(surface):
    surface.models.view.go("presets")
    run_for(0.06)
    browser = surface.named("presetBrowser")
    browser.setProperty("typing", True)
    run_for(0.06)
    return browser


def test_typing_reaches_the_browser_search(surface):
    typing_browser(surface)
    type_text(surface.window, "Ab1!")
    run_for(0.02)
    assert surface.models.library.property("search").endswith("Ab1!")


def test_backspace_deletes(surface):
    typing_browser(surface)
    type_text(surface.window, "abc")
    QTest.keyClick(surface.window, Qt.Key_Backspace)
    run_for(0.02)
    assert surface.models.library.property("search").endswith("ab")


def test_return_accepts_and_escape_closes_the_search(surface):
    browser = typing_browser(surface)
    QTest.keyClick(surface.window, Qt.Key_Return)
    run_for(0.02)
    assert not browser.property("typing")
    browser.setProperty("typing", True)
    run_for(0.04)
    QTest.keyClick(surface.window, Qt.Key_Escape)
    run_for(0.02)
    assert not browser.property("typing")


def test_only_one_keyboard_is_ever_visible(surface):
    keys = surface.models.keyinput
    assert keys.property("keyboards") == 0
    browser = typing_browser(surface)
    assert keys.property("keyboards") == 1
    browser.setProperty("typing", False)
    surface.models.view.go("fx")
    surface.models.view.setProperty("saveSettingOpen", True)
    run_for(0.06)
    assert keys.property("keyboards") == 1


def test_two_keyboards_are_two_tokens_and_hiding_one_leaves_the_other(application):
    keys = KeyInput()
    first, second = keys.newToken(), keys.newToken()
    assert first != second
    keys.noteKeyboard(first, True)
    keys.noteKeyboard(second, True)
    keys.noteKeyboard(first, False)
    assert keys.property("active") and keys.property("keyboards") == 1
    keys.noteKeyboard(second, False)
    assert not keys.property("active")


def test_showing_and_hiding_keyboards_repeatedly_never_strands_one(surface):
    """`id()` of a QML item's wrapper is not an identity — the same item can
    arrive with a new one, and two items with the same. Counting by it left a
    keyboard counted after it hid, and then every key was swallowed."""
    keys = surface.models.keyinput
    surface.models.view.go("presets")
    run_for(0.06)
    browser = surface.named("presetBrowser")
    for _ in range(4):
        browser.setProperty("typing", True)
        run_for(0.03)
        assert keys.property("keyboards") == 1
        browser.setProperty("typing", False)
        run_for(0.03)
        assert keys.property("keyboards") == 0


def test_a_key_wakes_the_panel_even_while_a_keyboard_takes_it(application, param_map):
    """Qt runs application filters LAST-INSTALLED FIRST. Installed after the
    idle policy, the key filter took a typed key and idle never saw it — so a
    dimmed panel with the password entry up typed blind."""
    from osmose.qt import app as qtapp
    shell = qtapp.build_shell(param_map, no_midi=True, with_qml=False, fake_wifi=True)
    try:
        keys = shell.models.keyinput
        keys.noteKeyboard(keys.newToken(), True)
        shell.idle.sleep_now()
        assert shell.models.device.idleState != AWAKE
        sink = SinkWindow()
        typed = []
        keys.typed.connect(typed.append)
        key(application, sink, Qt.Key_A, "a")
        assert shell.models.device.idleState == AWAKE
        assert typed == ["a"]
    finally:
        shell.close_policies()
        shell.engine.close()
