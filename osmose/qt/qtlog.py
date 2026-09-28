################################################################################
# qtlog.py — Qt's messages, routed into the app's own log (and so into the ring).
#
# QML ERRORS AND WARNINGS DO NOT GO THROUGH PYTHON LOGGING. A binding that
# throws compiles perfectly — "loading QML is not evaluating it" — and at
# runtime the throw is a message to Qt's OWN handler, whose default writes a
# bare line to stderr and nothing else. On the appliance that stderr is
# ~/.xsession-errors, truncated per session and read by nobody, which is how
# `Library.recall`'s TypeError answered EVERY press of RESTORE from B5 until
# 2026-08-03 with the only visible symptom being a modal that did not shut.
# THIS FILE IS WHERE THAT FAULT WOULD HAVE APPEARED: the bridge below hands
# every Qt message to `osmose.log`, so it lands in .xsession-errors with a
# timestamp AND in the ring the INFO view's log viewer and the header's fault
# flash read.
#
# INSTALLED BY `main()`, NOT BY `build_shell()`, and the difference is the test
# harness: `tests/surface.py` installs its own capture handler (`_Watch`)
# BEFORE building the shell, and `qInstallMessageHandler` is last-writer-wins —
# a bridge installed inside `build_shell` would silently take the suite's
# QML-warning assertions with it (they assert "no complaints", so they would
# pass vacuously, which is the worst way for a gate to go). The running app and
# `render_ui.py` install it; a test that wants it installs it itself and
# restores what it displaced.
################################################################################

from PySide6.QtCore import QtMsgType, qInstallMessageHandler

from ..log import logger

#: Messages that arrive at warning level and are not faults — Qt grumbling
#: about the host, not the surface failing. The one entry is the same one
#: `tests/surface.py` filters from its complaint list: fontconfig says it on
#: every cold start, and a panel that flashed FAULT at every boot would teach
#: the flash to be ignored.
BENIGN = ("Populating font family aliases",)

log = logger("qml")


def _text(context, message: str) -> str:
    """The message, with the QML position when Qt states one and the message
    itself does not. A QML runtime error usually carries its own `file:line:`
    prefix; a C++-side warning usually does not."""
    if context is not None and context.file and str(context.file) not in message:
        return "%s:%d: %s" % (context.file, context.line or 0, message)
    return message


def install() -> object:
    """Route Qt's message stream through the app's log. Returns the handler it
    DISPLACED, so a caller that must restore the world (a test) can.

    The default handler is deliberately not chained: it would write a second,
    stamp-less copy of every line to the same stderr the log already writes to.
    One channel, one format.

    The level mapping is the honest one, not the flattering one:

      QtDebugMsg    -> debug          (invisible at the default level, like
                                       every other debug in the app)
      QtInfoMsg     -> info
      QtWarningMsg  -> warning, MARKED as a fault — this is the level Qt
                       reports a throwing binding, a TypeError in a handler,
                       and a failed property assignment at, and it is the
                       whole reason this module exists. BENIGN entries are
                       demoted to info instead.
      QtCriticalMsg -> error          (a fault by level)
      QtFatalMsg    -> critical, logged BEFORE Qt aborts the process — the
                       ring will not survive to show it, but stderr does.
    """
    def bridge(mode, context, message) -> None:
        text = _text(context, message)
        if mode == QtMsgType.QtDebugMsg:
            log.debug("%s", text)
        elif mode == QtMsgType.QtInfoMsg or any(b in message for b in BENIGN):
            log.info("%s", text)
        elif mode == QtMsgType.QtWarningMsg:
            log.warning("%s", text, extra={"fault": True})
        elif mode == QtMsgType.QtCriticalMsg:
            log.error("%s", text)
        else:
            log.critical("%s", text)

    return qInstallMessageHandler(bridge)
