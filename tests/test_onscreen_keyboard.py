################################################################################
# test_onscreen_keyboard.py — the on-screen keyboard's two pages, its SHIFT, and the one
# text editor that a setting's name and a Wi-Fi password are both typed into.
#
# Keys are PRESSED, through the window, at their own centres: a `Key` fires on
# press, and a test that emitted its signal would prove the handler exists and
# not that a finger can reach it.
################################################################################

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from .surface import Surface, descend, run_for


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def search_keyboard(surface):
    surface.models.view.go("presets")
    run_for(0.06)
    browser = surface.named("presetBrowser")
    browser.setProperty("typing", True)
    run_for(0.06)
    return surface.named("searchKeyboard")


def keys(keyboard):
    return [k for k in descend(keyboard, lambda c: c.objectName().startswith("kb"))
            if k.isVisible()]


def key(keyboard, label):
    found = [k for k in keys(keyboard) if k.property("label") == label]
    assert found, f"no visible key {label!r} — {[k.property('label') for k in keys(keyboard)]}"
    return found[0]


def press(surface, item):
    at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    point = QPoint(int(at.x()), int(at.y()))
    QTest.mousePress(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    run_for(0.01)
    QTest.mouseRelease(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    run_for(0.01)


def typed(surface, keyboard, *labels):
    for label in labels:
        press(surface, key(keyboard, label))


def search_text(surface) -> str:
    return surface.models.library.property("search")


def test_shift_once_capitalises_one_letter(surface):
    kb = search_keyboard(surface)
    typed(surface, kb, "shift", "A", "b")
    assert search_text(surface).endswith("Ab")
    assert kb.property("shift") == "off"


def test_shift_double_tap_locks(surface):
    kb = search_keyboard(surface)
    typed(surface, kb, "shift", "shift")          # twice, inside the lock window
    assert kb.property("shift") == "lock"
    typed(surface, kb, "A", "B")
    assert search_text(surface).endswith("AB")
    typed(surface, kb, "SHIFT")
    assert kb.property("shift") == "off"


def test_symbols_page_types_digits_and_symbols(surface):
    kb = search_keyboard(surface)
    typed(surface, kb, "123", "1", "0", "@", "#")
    assert search_text(surface).endswith("10@#")
    typed(surface, kb, "ABC")
    assert kb.property("page") == "letters"


def test_shifted_symbols_third_set(surface):
    kb = search_keyboard(surface)
    typed(surface, kb, "123", "shift", "[", "\\")
    assert search_text(surface).endswith("[\\")


def _editor_keyboard(surface, which: str):
    """The SAVE modal's keyboard, or the browser's."""
    if which == "search":
        return search_keyboard(surface)
    surface.models.view.setProperty("saveSettingOpen", True)
    run_for(0.06)
    editor = surface.named("saveSettingEditor")
    return descend(editor, lambda c: c.objectName() == "textEntryKeyboard")[0]


@pytest.mark.parametrize("which", ["search", "save"])
def test_every_key_is_at_least_28px_on_each_host(surface, which):
    kb = _editor_keyboard(surface, which)
    for page in ("letters", "symbols"):
        kb.setProperty("page", page)
        run_for(0.02)
        for k in keys(kb):
            assert k.width() >= 28 and k.height() >= 28, (
                f"{which}/{page}: {k.property('label')!r} is "
                f"{k.width():.0f}x{k.height():.0f}")


def test_secret_entry_masks_and_show_reveals(surface):
    surface.models.view.setProperty("saveSettingOpen", True)
    run_for(0.06)
    editor = surface.named("saveSettingEditor")
    editor.setProperty("secret", True)
    editor.setProperty("text", "abc123")
    run_for(0.02)
    shown = descend(editor, lambda c: c.objectName() == "textEntryShown")[0]
    assert shown.property("text") == "••••••"
    show = descend(editor, lambda c: c.objectName() == "textEntryShow")[0]
    assert show.isVisible()
    press(surface, show)
    assert shown.property("text") == "abc123"


def test_setting_name_can_now_contain_digits(surface):
    kb = _editor_keyboard(surface, "save")
    editor = surface.named("saveSettingEditor")
    editor.setProperty("text", "")
    typed(surface, kb, "123", "2")
    assert editor.property("text") == "2"
