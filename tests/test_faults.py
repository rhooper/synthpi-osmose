################################################################################
# test_faults.py — a fault must be VISIBLE on the panel, and this is the chain
# that makes it so: something throws -> Qt or the excepthook reports it ->
# osmose.log's ring holds it -> the `Log` model draws it (INFO view) and
# flashes it (header).
#
# THE MECHANISM IS TESTED, NOT JUST THE WIDGET. The fault this feature exists
# for — `Library.recall`'s TypeError, which answered every press of RESTORE
# from B5 until 2026-08-03 with nothing visible but a modal that did not shut
# — travelled as a Qt WARNING out of a QML expression, so the tests here make
# a real QML expression throw and a real Python slot raise, and follow each to
# the ring. A viewer over a list nobody proved gets filled is the same shape
# as a sweep that presses nothing.
################################################################################

import sys
import threading

import pytest
from PySide6.QtCore import QObject, QUrl, Signal, qInstallMessageHandler
from PySide6.QtQml import QQmlComponent, QQmlEngine

from osmose import log as applog
from osmose.qt import qtlog
from osmose.qt.models.eventlog import FLASH_S, Log

from .surface import app


@pytest.fixture(autouse=True)
def _handlers_restored():
    """Process-wide hooks must go back where they were: the surface harness's
    `_Watch` and every other test's expectations sit on the default Qt handler
    and the default excepthook. Levels too, for `test_log.py`'s reason."""
    import logging

    previous_except = sys.excepthook
    previous_thread = threading.excepthook
    level_before = logging.getLogger(applog.ROOT).level
    yield
    sys.excepthook = previous_except
    threading.excepthook = previous_thread
    logging.getLogger(applog.ROOT).setLevel(level_before)


def _drain(model: Log, now: float = 0.0) -> None:
    model.poll(now)


# ── The Qt bridge: what QML says reaches the ring ─────────────────────────────

def test_a_throwing_qml_expression_reaches_the_ring():
    """The RESTORE TypeError's route, driven for real: an expression that
    throws at evaluation, reported by Qt as a warning, bridged into the log as
    a MARKED fault. Loading QML is not evaluating it — so the component is
    CREATED, not merely compiled."""
    app()                                   # qml needs an application
    previous = qtlog.install()
    try:
        engine = QQmlEngine()
        component = QQmlComponent(engine)
        component.setData(
            b"import QtQuick\n"
            b"Item { property int boom: nothingByThisName() }\n",
            QUrl("faults-test.qml"))
        obj = component.create()
        if obj is not None:
            obj.deleteLater()
    finally:
        qInstallMessageHandler(previous)

    mine = [ln for ln in applog.ring().lines()
            if "nothingByThisName" in ln.text]
    assert mine, "the QML throw never reached the ring"
    assert all(ln.tag == "qml" for ln in mine)
    assert all(ln.fault for ln in mine), \
        "a QML warning must be a fault — it is how a throwing binding arrives"
    assert mine[0].level == "WARN"


def test_a_benign_qt_message_is_not_a_fault():
    """Fontconfig grumbles at every cold start. A panel that flashed FAULT at
    every boot would teach the flash to be ignored, so the bridge demotes the
    known-benign lines to info."""
    from PySide6.QtCore import QtMsgType

    app()
    previous = qtlog.install()
    try:
        # The bridge is the installed handler now; hand it the message Qt
        # would, through Qt's own dispatch — qInstallMessageHandler has no
        # emit-side API, so the handler is exercised directly.
        handler_installed = qInstallMessageHandler(previous)
        assert handler_installed is not None
        handler_installed(QtMsgType.QtWarningMsg, None,
                          "Populating font family aliases took 89 ms")
    finally:
        qInstallMessageHandler(previous)

    mine = [ln for ln in applog.ring().lines()
            if "font family aliases" in ln.text]
    assert mine, "the benign line was dropped entirely — it is still a record"
    assert all(not ln.fault for ln in mine)
    assert mine[-1].level == "INFO"


def test_a_raising_python_slot_reaches_the_ring():
    """PySide reports an exception in a Python slot through `PyErr_Print`,
    which calls `sys.excepthook` — measured, not assumed, and this test is
    what keeps that claim attached to the PySide this tree actually runs."""
    class Src(QObject):
        fired = Signal()

    applog.setup("info")
    applog.install_excepthook()
    src = Src()

    def slot():
        raise TypeError("deliberate: the slot blew up")

    src.fired.connect(slot)
    src.fired.emit()

    mine = [ln for ln in applog.ring().lines()
            if "the slot blew up" in ln.text]
    assert mine, "the slot's exception never reached the ring"
    assert all(ln.fault for ln in mine)
    assert any("TypeError" in ln.text for ln in mine), \
        "the traceback's own account is missing"


# ── The model: what the ring holds, the surface can draw ──────────────────────

def test_the_model_drains_the_ring_newest_record_first():
    applog.setup("info")
    model = Log()
    applog.logger("ui").info("first said")
    applog.logger("ui").info("second said")
    _drain(model)
    lines = [model.data(model.index(i, 0), Log.Line)
             for i in range(model.rowCount())]
    younger = next(i for i, ln in enumerate(lines) if "second said" in ln)
    older = next(i for i, ln in enumerate(lines) if "first said" in ln)
    assert younger < older, "newest first means row 0 is the youngest record"
    assert lines[younger].split()[1] == "INFO", \
        "a first line wears the stamp: time, level, tag, text"


def test_a_traceback_block_stays_in_reading_order():
    """Records reverse; a record's own lines must not, or a traceback prints
    feet-first."""
    applog.setup("info")
    model = Log()
    try:
        raise ValueError("block order check")
    except ValueError:
        applog.logger("ui").error("the handler died", exc_info=True)
    _drain(model)
    lines = [model.data(model.index(i, 0), Log.Line)
             for i in range(model.rowCount())]
    head = next(i for i, ln in enumerate(lines) if "the handler died" in ln)
    tail = next(i for i, ln in enumerate(lines) if "block order check" in ln)
    assert head < tail, "the record's first line must come before its traceback"
    assert lines[tail].startswith("    "), \
        "a continuation line is indented, not stamped"
    assert model.data(model.index(head, 0), Log.Fault) is True


def test_the_model_is_bounded_like_the_ring():
    applog.setup("info")
    model = Log()
    log = applog.logger("ui")
    for i in range(applog.RING_LINES + 40):
        log.info("model bound %d", i)
    _drain(model)
    assert model.rowCount() == applog.RING_LINES
    newest = model.data(model.index(0, 0), Log.Line)
    assert "model bound %d" % (applog.RING_LINES + 39) in newest


def test_history_populates_the_viewer_and_does_not_flash():
    """A model built mid-session (every model is) shows what was already said —
    the startup banner is logged before the first poll — and announces none of
    it: a fault flashes at the moment it happens, which is what "for a moment"
    means."""
    applog.setup("info")
    applog.logger("ui").error("an old fault, before the model existed")
    model = Log()
    assert model.rowCount() > 0, "history must populate the viewer"
    assert model.flashText == "", "history must not flash"
    _drain(model, now=100.0)
    assert model.flashText == "", "a poll finding nothing new must not flash"


def test_a_fault_flashes_for_FLASH_S_and_then_stops():
    applog.setup("info")
    model = Log()
    _drain(model, now=10.0)                       # swallow whatever came before
    applog.logger("ui").error("fresh fault")
    _drain(model, now=10.0)
    assert model.flashText == "FAULT"
    _drain(model, now=10.0 + FLASH_S - 0.1)
    assert model.flashText == "FAULT", "the flash expired early"
    _drain(model, now=10.0 + FLASH_S)
    assert model.flashText == "", "the flash never expired"


def test_a_burst_reads_as_a_count_and_a_plain_warning_does_not_flash():
    applog.setup("info")
    model = Log()
    _drain(model, now=5.0)
    applog.logger("ui").warning("operational, not a fault")
    _drain(model, now=5.0)
    assert model.flashText == "", "a plain WARNING must not flash"
    applog.logger("ui").error("fault one")
    applog.logger("qml").warning("fault two", extra={"fault": True})
    _drain(model, now=5.1)
    assert model.flashText == "2 FAULTS"
    # A later fault extends the moment and keeps counting.
    applog.logger("ui").error("fault three")
    _drain(model, now=5.2)
    assert model.flashText == "3 FAULTS"
    _drain(model, now=5.2 + FLASH_S)
    assert model.flashText == ""
