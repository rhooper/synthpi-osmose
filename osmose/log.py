################################################################################
# log.py — one place that decides what the surface says, and where.
#
# This replaced twenty-two bare print() calls scattered across nine modules.
# They were not bad prints — nearly all of them flushed, and most carried a
# `[midi]` or `[scan]` tag, which is why they were readable at all — but they
# had no timestamps, no levels, and no agreement about which stream they went
# to. On the Pi the app IS the X session, so stdout and stderr both end up in
# ~/.xsession-errors, and the file therefore said WHAT happened in a system
# that runs for days without ever saying WHEN.
#
# THE FORMAT IS THE POINT:
#
#   12:04:31.882 INFO  [midi]    opened /dev/ttyUSB0 at 38400 (31250 on wire)
#   12:04:33.104 WARN  [midi]    device is dumping faster than we can use
#   12:04:33.940 ERROR [scan]    refusing to start: the database could not be
#
# Time of day, not a full date, because a line has to stay short enough to read
# on a phone over ssh. The date is written once, in the startup banner, and
# lightdm truncates .xsession-errors at session start — so one file is one
# session and one banner dates the whole of it.
#
# EVERYTHING GOES TO STDERR. Not because any of it is an error, but because the
# alternative is what was there before: two streams interleaving in one file
# with no way to tell which line came from which, and `[midi] opened <port>` on
# stderr while `[midi] synced from device` went to stdout. One stream, one
# ordering, and stdout is left free for anything that is genuinely a program's
# output.
################################################################################

import logging
import os
import sys
import threading
import traceback
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime

#: Every logger in the app hangs off this, so one setLevel reaches all of them
#: and nothing here can be silenced by somebody else's logging config.
ROOT = "osmose"

#: Overridable without editing deploy/pi/session.sh, which is the only reason
#: --verbose-midi was unreachable on the Pi: its command line is baked in there.
ENV_VAR = "OSMOSE_LOG"

DEFAULT_LEVEL = "INFO"

#: Every message that went on the wire. Held OUT of the general debug level and
#: given its own switch, because the two are different questions and one buries
#: the other: a config dump is ~620 messages, so `--log debug` asked in order to
#: find out why the panel lagged behind a preset change would answer with six
#: hundred lines of MIDI and about eight lines of reasoning.
WIRE = "midi.wire"

#: WARNING and CRITICAL are 7 and 8 characters against INFO's 4, which is
#: enough to break the column the eye follows down the page.
_SHORT = {"WARNING": "WARN", "CRITICAL": "CRIT"}

################################################################################
# THE RING — the panel's own copy of what stderr was told.
#
# stderr lands in ~/.xsession-errors, and on the appliance NOBODY IS LOOKING AT
# IT: there is no shell on the panel, lightdm truncates the file at session
# start, and there is no way to screenshot the running surface over ssh. So a
# QML binding that throws — a warning on stderr and nothing else — is invisible
# to anyone standing at the instrument. This project shipped exactly that:
# `Library.recall` raised a `TypeError` on EVERY press of RESTORE from B5 until
# 2026-08-03, abandoning the handler on its first line, and the only visible
# symptom was that the modal did not shut. The ring is what lets the surface
# SHOW its own log (the INFO view) and flash a fault beside the wordmark, so
# the next such failure announces itself on the panel it happens on.
#
# It sits BESIDE `_StderrHandler`, never instead of it: the file is still the
# durable account, the ring is the visible one, and both are fed by the same
# logger tree so they cannot disagree about what was said.
################################################################################

#: The owner's figure: "the most recent 1000 lines". A line is a `LogLine` of
#: five short strings and two ints — ~150 bytes of text plus object overhead,
#: so the ring tops out around 300–400 KB, which is noise against the app's
#: ~267 MB resident on the Pi.
RING_LINES = 1000


@dataclass(frozen=True)
class LogLine:
    """One DISPLAYED line. A multi-line record — a traceback — is several of
    these sharing one `rec`, so a reader can keep the block together while
    ordering blocks newest-first."""

    seq: int          #: per-line, monotonic; `since()` keys on it
    rec: int          #: per-RECORD, monotonic; a traceback shares one
    first: bool       #: the record's first line — the one that wears the stamp
    time: str         #: "12:04:31.882", same form as the stderr line
    level: str        #: already shortened — WARN, not WARNING
    tag: str          #: midi, scan, ui, qml, fault, ...
    text: str         #: one line, no newline
    fault: bool       #: arms the header flash — see `_RingHandler.emit`


class _Ring:
    """A bounded, thread-safe store of the most recent RING_LINES lines.

    THREAD-SAFE BECAUSE THE WRITERS ARE NOT ALL ON THE GUI THREAD: rtmidi
    delivers on its own thread, `threading.excepthook` reports from whichever
    thread died, and the reader (the `Log` model's poll) is on the tick. One
    lock, held for appends and snapshots only.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._lines: deque[LogLine] = deque(maxlen=RING_LINES)
        self._seq = 0
        self._rec = 0

    def append(self, *, time: str, level: str, tag: str, text: str,
               fault: bool) -> None:
        with self._lock:
            self._rec += 1
            for i, line in enumerate(text.splitlines() or [""]):
                self._seq += 1
                self._lines.append(LogLine(
                    seq=self._seq, rec=self._rec, first=(i == 0), time=time,
                    level=level, tag=tag, text=line, fault=fault))

    def since(self, seq: int) -> list[LogLine]:
        """Every retained line newer than `seq`, oldest first. The poll's
        question, and the reason `seq` exists at all: a reader keeps the last
        seq it saw and pays only for what is new."""
        with self._lock:
            return [line for line in self._lines if line.seq > seq]

    def lines(self) -> list[LogLine]:
        """A snapshot, oldest first."""
        with self._lock:
            return list(self._lines)

    def clear(self) -> None:
        """For tests. The counters do NOT reset — a reader holding a seq from
        before the clear must not mistake new lines for ones it has seen."""
        with self._lock:
            self._lines.clear()


_ring = _Ring()


def ring() -> _Ring:
    """The one ring. Module-level, like the logger tree it shadows."""
    return _ring


class _RingHandler(logging.Handler):
    """Feeds the ring from the same records `_StderrHandler` writes.

    WHAT COUNTS AS A FAULT — the classification the header flash runs on:
    ERROR and CRITICAL always; anything below that only when the record was
    marked (`extra={"fault": True}`), which is how the Qt message bridge flags
    a QML warning — the level Qt reports a throwing binding at. A plain
    WARNING is an operational condition ("device is dumping faster than we can
    use"), not an exception, and does not flash.
    """

    def emit(self, record: logging.LogRecord) -> None:
        try:
            text = record.getMessage()
            if record.exc_info and record.exc_info[0] is not None:
                text += "\n" + "".join(
                    traceback.format_exception(*record.exc_info)).rstrip()
            level = record.levelname
            _ring.append(
                # Through UTC and back so the stamp is timezone-aware the whole
                # way (DTZ), landing on the same LOCAL time of day the stderr
                # formatter prints — the two accounts must agree to the line.
                time=(datetime.fromtimestamp(record.created, tz=UTC)
                      .astimezone().strftime("%H:%M:%S")
                      + ".%03d" % record.msecs),
                level=_SHORT.get(level, level),
                tag=record.name.rsplit(".", 1)[-1],
                text=text,
                fault=(record.levelno >= logging.ERROR
                       or bool(getattr(record, "fault", False))))
        # The logger is the last thing allowed to raise — same rule as the
        # stderr handler above.
        except Exception:  # noqa: BLE001  # pragma: no cover
            self.handleError(record)


class _StderrHandler(logging.Handler):
    """Writes to whatever `sys.stderr` is AT THE MOMENT OF THE CALL.

    Not a `logging.StreamHandler`, and the difference is not stylistic. A
    StreamHandler resolves `sys.stderr` once, when it is constructed, and holds
    that object forever — which breaks in both of the places this app cares
    about. pytest's capsys swaps `sys.stderr` after import, so tests asserting
    on what the surface said would see an empty capture and pass for the wrong
    reason; `ui/reload.py` re-execs the process on deploy, and anything holding
    a stale stream across that is a hazard nobody would think to look for.

    It also flushes every record. The prints this replaced almost all passed
    `flush=True`, deliberately: on the Pi stderr is redirected to a file, which
    makes it block-buffered, and a message explaining why the app is about to
    die is worth nothing if it is still sitting in a buffer when it does.
    """

    def emit(self, record: logging.LogRecord) -> None:
        try:
            stream = sys.stderr
            stream.write(self.format(record) + "\n")
            stream.flush()
        # THE LOGGER IS THE LAST THING ALLOWED TO RAISE. `handleError` is
        # logging's own hook for exactly this, and a handler that threw
        # would take down whatever was trying to report a problem.
        except Exception:  # noqa: BLE001  # pragma: no cover
            self.handleError(record)


class _Tagged(logging.Formatter):
    """Turns `osmose.midi` into the `[midi]` the old prints wrote by hand."""

    def format(self, record: logging.LogRecord) -> str:
        tag = record.name.rsplit(".", 1)[-1]
        # Padded OUTSIDE the brackets rather than inside them: `[midi]   ` reads
        # as a tag followed by a gutter, `[midi   ]` reads as a typo.
        record.where = ("[%s]" % tag).ljust(10)
        record.level = _SHORT.get(record.levelname, record.levelname)
        return super().format(record)


_handler: logging.Handler | None = None


def _ours(handler: logging.Handler) -> bool:
    """Whether this handler is one of ours — including the OTHER copy's.

    BY CLASS NAME AND NOT BY `isinstance`, and that is the whole point of this
    function. `osmose_ui/log.py` and this file both name their logger tree
    "osmose" — the v1 one because it always did, this one because it is now the
    package's own name — so importing both puts two handlers on
    `logging.getLogger("osmose")` and every record is written twice. They are
    two distinct classes with identical behaviour and identical names, so
    `isinstance` says no and the eye says yes; the eye is right.
    """
    return type(handler).__name__ == _StderrHandler.__name__


def _one_handler_only() -> logging.Handler | None:
    """Leave exactly one of our handlers on the tree, and return it.

    IT INSPECTS THE TREE RATHER THAN TRUSTING A MODULE GLOBAL. A global is how
    both copies of this file make `setup()` idempotent, and a global cannot see
    the other copy — so whichever package is imported second adds a duplicate
    and doubles every line. Asking the logger what is actually attached is
    correct in either import order, and it costs one walk of a one-element list
    at import time.

    AT CUTOVER THIS IS A NO-OP WITH NOTHING TO DELETE: with v1 gone there is one
    handler, the loop finds it, and nothing is removed.

    The FIRST survives. Both are `_StderrHandler` with the same formatter
    writing to whatever `sys.stderr` currently is, so which one survives changes
    nothing about the output — only how many copies of it there are.
    """
    root = logging.getLogger(ROOT)
    mine = [h for h in root.handlers if _ours(h)]
    for duplicate in mine[1:]:
        root.removeHandler(duplicate)
    return mine[0] if mine else None


def setup(level: str | int | None = None) -> None:
    """Install the handler and set the level. Safe to call repeatedly.

    One handler is guaranteed; the level is applied every time, so `--log` can
    override what the environment asked for without the caller having to know
    whether anything is configured yet.
    """
    global _handler
    root = logging.getLogger(ROOT)

    _handler = _one_handler_only()
    if _handler is None:
        _handler = _StderrHandler()
        _handler.setFormatter(_Tagged(
            fmt="%(asctime)s.%(msecs)03d %(level)-5s %(where)s%(message)s",
            datefmt="%H:%M:%S"))
        root.addHandler(_handler)

    # The ring rides beside stderr, deduplicated the same way and for the same
    # reason: setup() is called by main(), by logger() on first use, and by any
    # test that wants a level, and a second copy would put every line in the
    # viewer twice.
    if not any(type(h).__name__ == _RingHandler.__name__
               for h in root.handlers):
        root.addHandler(_RingHandler())
    # Nothing above this is ours. Left propagating, a library that configures
    # the root logger — alembic does, from the command line — would print every
    # one of these a second time. Re-asserted on every setup() rather than only
    # on the first, because the handler may be one the other copy installed and
    # this is the flag that says whose tree it is.
    root.propagate = False

    if level is None:
        level = os.environ.get(ENV_VAR) or DEFAULT_LEVEL
    if isinstance(level, str):
        level = getattr(logging, level.upper(), logging.INFO)
    root.setLevel(level)

    # Pinned, so it does NOT inherit a debug root. Set here rather than left to
    # the caller because the default has to hold for every entry point, and
    # re-set on every setup() so a later `--log debug` cannot lift it.
    logging.getLogger("%s.%s" % (ROOT, WIRE)).setLevel(logging.INFO)


def logger(tag: str) -> logging.Logger:
    """The logger for one subsystem: `midi`, `scan`, `presets`, `ui`.

    CONFIGURES ON FIRST USE, which for a library would be rude and for this is
    correct. `osmose` is one application, not something anybody imports for
    parts, and the failure it avoids is the one this project's trap list is
    made of: a thing that does not work and says nothing about it. Without
    this, any entry point that forgot `setup()` — a script, a test, a `python
    -m` invocation — would silently drop every INFO the app produced and hand
    WARNING and above to logging's unformatted last-resort handler.

    IT CHECKS THE TREE EVERY TIME, not just when this module has never
    configured anything. Until v1 is gone there are two copies of this file
    sharing one logger tree, and either can be imported first: a check that ran
    only when our own global was None would miss the case where v1 configured
    AFTER us, which is the doubling this guards against. `logger()` is called
    once per module at import, not once per record, so the walk is free.
    """
    if _one_handler_only() is None:
        setup()
    return logging.getLogger("%s.%s" % (ROOT, tag))


def install_excepthook() -> None:
    """Route uncaught Python exceptions through the log — and so into the ring.

    The panel is the whole X session, and an uncaught exception's default
    account is a traceback on a stderr nobody is looking at. Installed by
    `main()`, after `setup()`, so the appliance gets it and a bare import of
    this module does not change process-wide hooks under anybody's feet.

    WHAT THIS COVERS, exactly: exceptions that reach `sys.excepthook` — which
    on this stack includes exceptions raised in Python slots invoked from Qt,
    because PySide reports those through `PyErr_Print` and `PyErr_Print` calls
    `sys.excepthook` (asserted by `tests/test_faults.py` rather than taken on
    faith) — and exceptions that kill a non-main thread, via
    `threading.excepthook`. What it does NOT cover: exceptions somebody's
    `except` swallowed, `sys.unraisablehook` cases (a throwing `__del__`), and
    anything fatal at the C++ level, which no Python hook can see.

    `KeyboardInterrupt` is handed to the default hook untouched: a ^C at a
    development shell is a request, not a fault, and flashing FAULT for it
    would teach the flash to be ignored.
    """
    def hook(exc_type, exc, tb) -> None:
        # A ^C and a deliberate `sys.exit` are both REQUESTS, not faults.
        # SystemExit joined this on 2026-08-03, having cost the REBOOT button
        # its whole effect: raised from a Qt slot it reached here rather than
        # the interpreter, so flashing FAULT was the only thing that
        # happened. `Engine.reboot` itself is gone (2026-08-07 — the button
        # never reached it in the first place, so rather than wire it up the
        # whole feature was removed) — the exemption stays regardless, on
        # the general principle stated above: SOME future deliberate exit
        # reached from a Qt slot will hit this same hook, and a genuine
        # request must not flash FAULT either, whatever raises it.
        if issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
            sys.__excepthook__(exc_type, exc, tb)
            return
        text = "".join(traceback.format_exception(exc_type, exc, tb)).rstrip()
        logger("fault").error("uncaught: %s", text)

    sys.excepthook = hook
    threading.excepthook = lambda args: hook(
        args.exc_type, args.exc_value, args.exc_traceback)


def set_verbose_midi(on: bool = True) -> None:
    """What `--verbose-midi` does now.

    It used to be a constructor argument threaded from app.py through MidiLink
    into Osmose and stored as an attribute, guarding an `if self.verbose` around
    each trace. It is a log level, and always was.

    It lifts ONLY the wire log. `--log debug` is the other question — why the
    surface did what it did — and neither should turn the other on.
    """
    logger(WIRE).setLevel(logging.DEBUG if on else logging.INFO)
