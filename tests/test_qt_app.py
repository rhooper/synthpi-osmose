################################################################################
# test_qt_app.py — the Qt shell (A8): two timers, one event bus, v1's QML.
#
# ─── LOADING QML IS NOT EVALUATING IT ────────────────────────────────────────
#
# A throwing binding compiles perfectly, so `rootObjects()` being non-empty
# proves only that the file parsed. Every test here that cares about the surface
# SHOWS the window and pumps, with a Qt message handler installed to catch the
# warnings QML emits at runtime — a `TypeError: Cannot read property of null` in
# a delegate is a warning and nothing else, and a load-only smoke test sees none
# of them. `_QmlWatch` is what turns that into a failure.
#
# ─── AND `processEvents()` IS NOT WALL CLOCK ─────────────────────────────────
#
# It returns the moment the queue is empty, so a loop of it can finish in
# microseconds with no QTimer having fired at all. The whole point of this file
# is the two timers, so `run_for` sleeps: anything asserting about a tick has to
# spend real milliseconds.
################################################################################

import os

# Before Qt is imported — the platform plugin is chosen once. tests/conftest.py
# does this too, but this file must not depend on a v1 conftest that goes away
# at cutover.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import time

import mido
import pytest
from PySide6.QtCore import QObject, QTimer, QtMsgType, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication

from osmose.core.driver import HAKEN, KEYS
from osmose.core.timing import TICK_S
from osmose.qt import app as _app_module
from osmose.qt import app as qtapp
from osmose.qt import timers as timers_module
from osmose.qt.models.params import PageModel
from osmose.store.presets import PresetDatabase
from osmose.wire import haken
from osmose.wire.router import Router
from osmose.wire.transport import NullTransport

# The families every other test in the tree uses. Resolving the real ones costs
# half a second of font-database population and says nothing about this code.
FACES = {"faceLabel": "DejaVu Sans", "faceValue": "DejaVu Sans Mono"}


################################################################################
# The instrument's side of the wire — the same shape tests/test_engine.py uses
################################################################################

class Wire(NullTransport):
    """An open transport whose device side the test plays by hand."""

    label = "wire"
    port_name = "wire"
    last_error = None

    def __init__(self) -> None:
        super().__init__()
        self.inbox: list = []
        self.sent: list = []
        self.performance = 0
        self._open = True

    @property
    def is_open(self) -> bool:
        return self._open

    def open(self) -> bool:
        self._open = True
        return True

    def close(self) -> None:
        self._open = False

    def gone(self) -> bool:
        return False

    def poll(self) -> list:
        got, self.inbox = self.inbox, []
        return got

    def send(self, message) -> None:
        self.sent.append(message)


def config_burst(name: str = "tester") -> list:
    """A config dump in miniature: a name, a poke, and the terminator."""
    return [*haken.stream_bytes(haken.Stream.NAME, haken.encode_name(name)),
            *haken.mat_poke(haken.Mat.PRES_PED, 0),
            mido.Message("program_change", channel=haken.CH_CONFIG, program=0)]


################################################################################
# Driving
################################################################################

def app() -> QGuiApplication:
    return QGuiApplication.instance() or QGuiApplication([])


def run_for(seconds: float) -> None:
    """Spend `seconds` of WALL CLOCK, pumping throughout.

    Not interchangeable with a `processEvents` loop: that returns as soon as the
    queue is empty, and every assertion in this file is about a QTimer.
    """
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app().processEvents()
        time.sleep(0.002)
    app().processEvents()


class _QmlWatch:
    """Every Qt warning and worse, for the duration of a `with`.

    QML reports a throwing binding as a WARNING and carries on drawing, so
    without this a delegate that reads a property off nothing renders a blank
    row and the test passes.
    """

    def __init__(self) -> None:
        self.records: list[str] = []
        self._previous = None

    def __enter__(self):
        loud = (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg,
                QtMsgType.QtFatalMsg)

        def handler(kind, context, message):
            if kind in loud:
                self.records.append(message)
        self._previous = qInstallMessageHandler(handler)
        return self

    def __exit__(self, *exc):
        qInstallMessageHandler(self._previous)
        return False

    @property
    def complaints(self) -> list[str]:
        """...minus the ones that are about this machine rather than this code.

        The font-alias line is emitted by the offscreen platform plugin when a
        preferred family is missing, which on a headless runner it always is.
        """
        return [r for r in self.records
                if "font family aliases" not in r
                and "Populating font family" not in r]


class Shell:
    """A shell on a fake instrument, torn down properly.

    THE QQmlApplicationEngine MUST BE HELD. Dropping it lets Python collect it,
    which deletes the QQuickWindow underneath, and every later call fails with
    "Internal C++ object already deleted" from somewhere unrelated.
    """

    def __init__(self, param_map, tmp_path, device: bool = True,
                 no_midi: bool = False, with_qml: bool = True):
        self.root = QObject()
        self.wire = Wire()
        self.keys = Wire()
        self._router = Router()
        if device:
            self._router.add(HAKEN, self.wire)
            self._router.add(KEYS, self.keys)
        store = PresetDatabase(f"sqlite:///{tmp_path / 'shell.db'}")

        # `build_router` reaches for rtmidi, which is not what any of this is
        # about; the transports above are the instrument for these tests.
        monkey = self._router

        def fake_router(serial_device=None, *, offline=False, ring=None,
                        proxy_tcp=None, proxy_socket=None, proxy_token=None):
            return Router() if offline else monkey

        self._real_build_router = qtapp.build_router
        qtapp.build_router = fake_router
        try:
            self.shell = qtapp.build_shell(param_map, no_midi=no_midi,
                                           store=store, faces=FACES,
                                           parent=self.root, with_qml=with_qml)
        finally:
            qtapp.build_router = self._real_build_router

    # ── Convenience ──────────────────────────────────────────────────────

    @property
    def engine(self):
        return self.shell.engine

    @property
    def models(self):
        return self.shell.models

    @property
    def timers(self):
        return self.shell.timers

    @property
    def window(self):
        return self.shell.window

    def start(self) -> None:
        self.timers.start()

    def show(self) -> None:
        window = self.window
        assert window is not None, "QML failed to load"
        window.show()
        run_for(0.05)

    def deliver(self, messages) -> None:
        self.wire.inbox.extend(messages)

    def close(self) -> None:
        self.timers.stop()
        self.shell.close_policies()
        self.engine.close()
        if self.shell.qml is not None:
            self.shell.qml.deleteLater()
        self.root.deleteLater()
        app().processEvents()


@pytest.fixture
def shell(param_map, tmp_path):
    built = Shell(param_map, tmp_path)
    yield built
    built.close()


################################################################################
# It comes up, and the QML EVALUATES
################################################################################

def test_the_shell_builds_and_the_qml_evaluates(param_map, tmp_path):
    """The whole composition root, offscreen, with the surface actually drawn.

    `rootObjects()` alone would prove only that Main.qml parsed. So the window
    is shown, the event loop is pumped, and every Qt warning in that window is a
    failure — which is the only way a throwing binding ever announces itself.
    """
    with _QmlWatch() as watch:
        built = Shell(param_map, tmp_path)
        try:
            built.show()
            built.start()
            run_for(0.15)

            window = built.window
            assert window is not None
            # It laid out at the surface's real size, so bindings ran rather
            # than merely compiling.
            assert window.width() == 1280 and window.height() == 400
            # ...and the tab strip came from the parameter map through the
            # models, which is the one binding that proves the seam works.
            # `page` is `ViewState`'s now, not a window property: v1 carried
            # the current page on its root `Window` and v2 does not.
            assert built.models.view.page
            assert len(built.models.params.tabs) == len(param_map.tab_pages)
        finally:
            built.close()

    assert not watch.complaints, (
        "the QML complained while it was being evaluated:\n  "
        + "\n  ".join(watch.complaints))


def test_the_qml_is_v1s_own_file_and_is_not_copied(param_map):
    """A8 exists to be COMPARED against v1, and a copy drifts within a week."""
    assert qtapp.QML_DIR == qtapp.PACKAGE_ROOT / "qt" / "qml"
    assert (qtapp.QML_DIR / "Main.qml").is_file()


################################################################################
# Exactly two timers (spec §6.4)
################################################################################

def test_exactly_two_timers_exist(shell):
    """Two, both in `timers.py`, and nothing else owns one.

    Counted from the shell's own parent rather than from the QGuiApplication:
    the application object outlives every test in the session and anything a
    previous one parented to it would be counted here as this one's.
    """
    found = shell.root.findChildren(QTimer)
    assert len(found) == 2, (
        f"expected two QTimers in the shell, found {len(found)}: "
        + ", ".join(t.parent().__class__.__name__ for t in found))
    assert {t.parent() for t in found} == {shell.timers}
    assert {t.interval() for t in found} == {16, 2}


def test_only_timers_py_constructs_a_qtimer():
    """The rule as a rule, not as a count.

    An object-level count passes the moment somebody uses
    `QTimer.singleShot`, which owns no child and is exactly the shape v1's
    one-frame recall deferral has. So the source is checked as well: A8's
    answer to that deferral is the tick it already has, and if a third timer is
    ever genuinely needed this is where the argument gets made.
    """
    import pathlib

    shell_dir = pathlib.Path(_app_module.__file__).parent
    # `rglob`, NOT `glob`. MEASURED 2026-08-03: a literal `QTimer.singleShot(0,
    # …)` added to `osmose/qt/models/viewstate.py` and this test PASSED — the
    # non-recursive glob never looked into `models/`, which is where the shell
    # keeps most of its code, and `singleShot` is the exact shape the docstring
    # above says an object count cannot see. So the file that was supposed to
    # be the backstop had the same blind spot as the thing it backs up.
    found = sorted(shell_dir.rglob("*.py"))
    assert len(found) > 5, (
        f"only {len(found)} file(s) under {shell_dir} — this test reports no "
        f"offenders when it is looking at nothing")

    offenders = []
    for path in found:
        if path.name == "timers.py":
            continue
        for number, line in enumerate(path.read_text().splitlines(), start=1):
            # Construction and the static single-shot. Prose about timers is not
            # a timer, and the reasoning for the two that exist is written down
            # in three of these files on purpose.
            if "QTimer(" in line or "QTimer." in line:
                offenders.append(f"{path.name}:{number}: {line.strip()}")
    assert not offenders, (
        "only osmose/qt/timers.py may reach for a QTimer (spec §6.4):\n  "
        + "\n  ".join(offenders))


def test_the_pulse_runs_only_while_the_clock_does(shell):
    """500 wakeups a second to discover there is nothing to send is 500 an
    appliance does not need to spend — and `ClockState` is published by every
    path that can start the transport, including setting a tempo."""
    shell.start()
    run_for(0.05)
    assert shell.timers.tick.isActive()
    assert not shell.timers.pulse.isActive()

    shell.models.transport.setRunning(True)
    assert shell.timers.pulse.isActive()

    shell.models.transport.setRunning(False)
    assert not shell.timers.pulse.isActive()

    # ...and a TEMPO starts it too, because there is no tempo message in MIDI:
    # tempo IS the rate of the pulse train, so a tempo nobody is sending is a
    # number on the panel and nothing on the wire.
    shell.models.transport.setTempo(107.0)
    assert shell.timers.pulse.isActive()
    assert shell.models.transport.running is True


def test_the_tick_drives_the_engine(shell):
    """Everything in this system happens inside one of these."""
    before = shell.engine.snapshot()
    shell.start()
    run_for(0.1)
    # The hotplug task runs on the tick and greets the instrument, which is
    # visible as the device having been found.
    assert shell.models.device.seen is True
    assert before.connected is False


################################################################################
# ConfigToMidi at startup (spec §7)
################################################################################

def test_startup_turns_config_reports_on(shell):
    """THE ONE CONNECTION THAT WOULD OTHERWISE NEVER GET THEM.

    `Engine._connected` starts False and is what the engine last TOLD anybody
    rather than what the transport says, so frame one sees a device appear and
    greets it exactly as it greets a replug. Initialising it from
    `driver.connected` would read as tidier and would make startup the one
    connection with ConfigToMidi off — a surface that follows the front panel
    after a cable has been pulled and reinserted, and never otherwise.

    Verified HERE, through the Qt path, because that is the claim §7 makes and
    the tick is what turns it into an event.
    """
    shell.start()
    run_for(0.1)

    assert shell.wire.sent, "nothing at all reached the instrument on the first frames"
    # `ccStream` selecting the matrix stream, then the sData pair carrying
    # (id 59, value 1). Compared as BYTES, because the pair is a control change
    # followed by a channel-16 polytouch — the protocol's bulk-data primitive,
    # standing in for the SysEx the EaganMatrix does not use — and comparing
    # only the CCs would pass on the stream select alone.
    sent = [bytes(m.bytes()) for m in shell.wire.sent]
    wanted = [bytes(m.bytes()) for m in haken.mat_poke(haken.Mat.CONFIG_TO_MIDI, 1)]
    assert any(sent[i:i + len(wanted)] == wanted for i in range(len(sent))), (
        f"ConfigToMidi was never enabled; the wire saw {sent}")


def test_and_it_asks_what_is_loaded_after_it_has(shell):
    """Order matters — the reply to the request is itself a dump, so change
    reports go on FIRST."""
    shell.start()
    run_for(0.1)

    request = [i for i, m in enumerate(shell.wire.sent)
               if m.type == "control_change" and m.control == int(haken.CC.TASK)]
    stream = [i for i, m in enumerate(shell.wire.sent)
              if m.type == "control_change" and m.control == int(haken.CC.STREAM)]
    assert request, "the engine never asked the device for its state"
    assert stream and stream[0] < request[0], (
        "the dump was requested before change reports were enabled")


################################################################################
# The recall gate — the safety-critical one
################################################################################

def test_nothing_is_transmitted_while_a_recall_is_underway(shell):
    """NOTHING MAY BE TRANSMITTED WHILE A PRESET CHANGE IS UNDERWAY.

    "It does not tolerate MIDI input while a preset change is underway at all.
    Either the preset doesn't change (best case) or the Osmose goes insane and
    requires a reboot." That is a reboot of the instrument, not a glitch, and
    this surface makes recall the primary interaction.

    Driven through the SHELL — a tap on the model, the real 16 ms QTimer, the
    real driver — because the gate is only worth anything if the path the panel
    actually uses goes through it.
    """
    shell.start()
    run_for(0.1)
    shell.wire.sent.clear()

    # A tap. It is dispatched one frame later, so that Qt can paint the browser
    # leaving before any of this work starts.
    shell.models.library.selectPreset(30, 7)
    assert not shell.wire.sent, "the recall went out inside the tap's own stack"
    run_for(0.1)

    recall = list(shell.wire.sent)
    assert any(m.type == "program_change" for m in recall), "no recall was sent"
    assert shell.engine._driver.recall_gate.closed, "the gate did not close"

    # Now move a control, and give the flush several frames to misbehave.
    shell.models.params.setValue("macro_1", 100)
    run_for(0.2)
    assert shell.wire.sent == recall, (
        "traffic reached the instrument during a preset change: "
        f"{[m for m in shell.wire.sent if m not in recall]}")

    # ...AND IT IS HELD, NOT DROPPED. A control that silently lost the value
    # under a finger would be a worse bug than the latency.
    shell.deliver(config_burst("after"))
    run_for(0.9)                     # a burst closes after half a second of quiet
    assert not shell.engine._driver.recall_gate.closed, "the gate never reopened"
    late = [m for m in shell.wire.sent if m not in recall]
    # BOTH MESSAGES OF THE PAIR, and in order. `macro_1` is 14-bit as of
    # 2026-08-03, so 100 goes out as `ccFracIM48` (86) = 100 followed by
    # CC 12 = 0 — the fraction is a PREFIX and refines the value that follows
    # it. Asserting only the CC 12 would have passed against a held value
    # whose fraction was dropped, which is the whole of what the hold has to
    # preserve.
    pair = [(m.control, m.value) for m in late
            if m.type == "control_change" and m.control in (86, 12)]
    assert pair[:2] == [(86, 100), (12, 0)], (
        f"the held value never went out, or lost its fraction: {late}")


def test_the_seed_reaches_the_panel_at_the_moment_of_the_tap(shell):
    """The headline of Stage A, as the panel sees it.

    A recall replaces everything at once and the device takes ~1.4 s to say
    what with. The seed answers what the database already knows AT THE TAP, and
    ONE `Stale` says what it could not — so the name, the credit, the tags and
    the macro labels are right immediately, and the knobs go blank rather than
    going on showing the preset just LEFT.
    """
    from osmose.store.presets import Observation, Source

    shell.engine.store.record(Observation(
        source=Source.SCAN, name="alenvers", slot=(30, 7),
        macros=("cutoff", "resonance"), author="S.Gulluni", tags=("ST", "PL")))
    shell.start()
    run_for(0.1)

    shell.models.library.selectPreset(30, 7)
    run_for(0.05)

    current, stale = shell.models.current, shell.models.stale
    assert current.name == "alenvers"
    assert current.author == "S.Gulluni"
    assert [chip["code"] for chip in current.tagChips if chip["code"]] == \
        ["ST", "PL"]
    macros = shell.models.params.pageModel(shell.models.params.macroPage)
    assert macros.data(macros.index(0, 0), PageModel.Label) == "cutoff"
    # ...and what the seed could NOT answer is hidden rather than left lying.
    # This slot has never been loaded, so there is no cached dump: no values and
    # no patch to predict.
    assert stale.name is False
    assert stale.labels is False
    assert stale.info is False
    assert stale.values is True
    assert stale.ribbon is True


def test_a_second_tap_in_one_frame_is_one_recall(shell):
    """Changing your mind must stay possible, and sending both would put a
    preset change on the wire DURING a preset change."""
    shell.start()
    run_for(0.1)
    shell.wire.sent.clear()

    shell.models.library.selectPreset(30, 7)
    shell.models.library.selectPreset(31, 2)
    run_for(0.1)

    changes = [m for m in shell.wire.sent if m.type == "program_change"]
    assert len(changes) == 1
    assert changes[0].program == 2


def test_the_pulse_really_reaches_the_wire(shell):
    """The 2 ms timer drives the engine, and a START goes in front of the train.

    A device following an external clock begins on `0xFA` and ADVANCES on each
    `0xF8`; a perfect 24-PPQN train with no Start in front of it runs nothing.
    """
    shell.start()
    run_for(0.1)
    shell.wire.sent.clear()

    shell.models.transport.setRunning(True)
    run_for(0.3)

    kinds = [m.type for m in shell.wire.sent]
    assert kinds and kinds[0] == "start", f"no Start led the train: {kinds[:4]}"
    # 24 PPQN at 120 BPM is 48 a second, so ~14 in 0.3 s. Asserted loosely: a
    # test machine under load is exactly the case a tight bound would fail on,
    # and what is being proved is that the timer runs at all.
    assert kinds.count("clock") >= 4, f"only {kinds.count('clock')} pulses in 0.3 s"

    shell.models.transport.setRunning(False)
    assert shell.wire.sent[-1].type == "stop", "the arp was left mid-phrase"


def test_the_clock_is_dropped_rather_than_queued_during_a_recall(shell):
    """THE PULSE TIMER IS NOT THE FLUSH TIMER, and that is the whole trap.

    It is 2 ms where the flush is 16, so nothing gating the flush path applies
    to it — v1 pushed 48 messages a second straight through every recall, and a
    scan is 640 recalls back to back. And what is missed is DROPPED: a clock
    that catches up by firing forty at once is worse than one that missed them.
    """
    shell.start()
    run_for(0.1)
    shell.models.transport.setRunning(True)
    run_for(0.1)

    shell.models.library.selectPreset(30, 7)
    run_for(0.05)
    assert shell.engine._driver.recall_gate.closed
    during = list(shell.wire.sent)

    run_for(0.25)
    new = shell.wire.sent[len(during):]
    assert not [m for m in new if m.type == "clock"], (
        f"{len([m for m in new if m.type == 'clock'])} pulses went out during a "
        "preset change")

    # ...and nothing was owed on the far side of it.
    shell.deliver(config_burst("after"))
    run_for(0.7)
    mark = len(shell.wire.sent)
    run_for(0.05)
    caught_up = [m for m in shell.wire.sent[mark:] if m.type == "clock"]
    assert len(caught_up) < 10, (
        f"the clock paid back a debt of {len(caught_up)} pulses in one frame")


################################################################################
# --no-midi
################################################################################

def test_no_midi_comes_up_live(param_map, tmp_path):
    """The echo sink STANDS IN for the instrument, so the surface has to behave
    as though one were plugged in.

    With the controls gated on `deviceSeen`, leaving it False makes `--no-midi`
    produce a dead panel blinking OSMOSE OFFLINE — the exact opposite of what
    the flag is for.
    """
    built = Shell(param_map, tmp_path, device=False, no_midi=True)
    try:
        built.start()
        run_for(0.1)
        assert built.models.device.seen is True
        # ...and it is honest about there being nothing there.
        assert "not connected" in built.engine.describe()
        # A control still moves, and nothing raises for want of a port.
        built.models.params.setValue("macro_1", 42)
        run_for(0.05)
        assert built.models.params.value("macro_1") == 42
    finally:
        built.close()


def test_no_midi_echoes_what_would_have_gone_out(param_map, tmp_path, caplog):
    """"print wire messages instead of sending them" — at INFO, because a flag
    whose whole output needed a SECOND flag to become visible would be a poor
    flag."""
    import logging

    built = Shell(param_map, tmp_path, device=False, no_midi=True,
                  with_qml=False)
    try:
        with caplog.at_level(logging.INFO, logger="osmose.midi"):
            built.models.params.setValue("macro_1", 42)
        assert any("macro_1" in record.getMessage() for record in caplog.records)
    finally:
        built.close()


def test_a_real_run_does_not_echo(shell, caplog):
    """...and with an instrument attached the echo is off, or every drag frame
    would write a line to the appliance's session log."""
    import logging

    with caplog.at_level(logging.INFO, logger="osmose.midi"):
        shell.models.params.setValue("macro_1", 42)
    assert not [r for r in caplog.records if "macro_1" in r.getMessage()]


################################################################################
# The event seam
################################################################################

def test_each_consumer_subscribes_ONCE(param_map, tmp_path):
    """ONE SUBSCRIPTION PER CONSUMER, not forty call sites.

    v1's MidiLink reached into its Bridge from sixty-odd places and the ones
    that forgot are in the trap list. A facet that stops appearing on the panel
    should be a question about one file.

    TWO consumers now that v1 is gone, and they are NAMED rather than counted,
    so that a third appearing is a decision somebody makes here: `Wiring` for
    the models, and the timers watching for `ClockState`.
    """
    built = Shell(param_map, tmp_path, with_qml=False)
    try:
        subscribers = built.engine.events._subscribers
        owners = {getattr(s, "__self__", None).__class__.__name__
                  for s in subscribers}
        assert owners == {"Wiring", "Timers"}
        assert len(subscribers) == 2
    finally:
        built.close()


def test_a_dump_reaches_the_surface(shell):
    """End to end: bytes on the wire, through the collector, the conversation
    and the engine, out as events, onto the models the surface binds to."""
    shell.start()
    run_for(0.1)

    shell.deliver(config_burst("jenny choir"))
    run_for(0.9)
    assert shell.models.current.name == "jenny choir"


def test_the_library_is_read_once_and_held(param_map, tmp_path):
    """v1 queries SQLite from inside a property getter, which Qt re-evaluates
    every time its notify signal fires — so tapping a preset ran a 600-row query
    several times over for a browser one line from being destroyed.

    Counted rather than inspected, because what matters is how often the STORE
    is asked. `Library` is a `QAbstractListModel` holding rows it was handed, so
    reading it a hundred times touches no database at all — which is the whole
    difference from v1 and is what the loop below pins.
    """
    built = Shell(param_map, tmp_path, with_qml=False)
    try:
        library, store = built.models.library, built.engine.store
        reads = []
        real = store.ordered
        store.ordered = lambda: (reads.append(1), real())[1]

        for _ in range(5):
            assert library.rowCount() == 0
            assert library.totalCount == 0
            assert library.favouriteCount == 0
        assert not reads, (
            f"reading the model asked the store {len(reads)} times; it holds "
            "its rows and must not")

        # ...and only something the BROWSER DISPLAYS puts it back. The idle poll
        # brings a dump every ten seconds whose values drift constantly, and
        # `LibraryChanged` is deliberately not emitted for those.
        from osmose.core.events import LibraryChanged

        # ONE READ PER CHANGE. It was two while both surfaces existed — the
        # adapter re-read for v1's browser and `Wiring` for v2's model — and
        # B7 made it one, which is the number this asserts rather than a
        # nuisance it tolerates.
        before = len(reads)
        built.engine.events.publish(LibraryChanged())
        assert len(reads) - before == 1, (
            f"expected one read for the wiring; got {len(reads) - before}")
    finally:
        built.close()


################################################################################
# The command line
################################################################################

@pytest.mark.parametrize("flag", ["--no-midi", "--full", "--reload",
                                  "--verbose-midi", "--cursor", "--no-saver",
                                  "--no-probed"])
def test_v1s_flags_are_all_accepted(flag):
    """A flag that vanishes is a script that dies with "unrecognized arguments"
    on the appliance, where the command line is baked into session.sh and
    nobody is watching the console."""
    assert qtapp.parse_args([flag]) is not None


def test_the_SAVER_flags_are_accepted_and_carry_their_values():
    """Same reason as the sweep above, and the same failure on the appliance.

    `--saver-now` and `--saver-order` are not v1's, so they do not belong in a
    test named for v1's — but a flag that stops parsing is `error: unrecognized
    arguments`, exit 2, and `session.sh`'s restart loop trying again
    immediately: a blank panel in a tight loop on a deploy whose own output
    said "done". The command line is baked into `session.sh` and nobody is
    watching the console.
    """
    assert qtapp.parse_args(["--saver-now"]).saver_now is True
    assert qtapp.parse_args(["--saver-order", "chladni,aurora"]).saver_order \
        == "chladni,aurora"
    # ...and the resolver is NOT applied by the parser: `main()` resolves it so
    # a mistyped piece name is an exit code rather than a panel that comes up
    # and quietly cycles the wrong things.
    assert qtapp.parse_args([]).saver_now is False
    assert qtapp.parse_args([]).saver_order is None


def test_no_saver_CONTRADICTS_the_other_two_rather_than_winning():
    """Somebody who wrote both meant one of them.

    Picking one silently is how a flag gets a reputation for not working, so
    `main()` refuses the pair outright. Asserted on the EXIT CODE because that
    is what the appliance sees.
    """
    assert qtapp.main(["--no-saver", "--saver-now"]) == 2
    assert qtapp.main(["--no-saver", "--saver-order", "chladni"]) == 2
    # ...and a mistyped piece is refused before a window is ever built.
    assert qtapp.main(["--saver-order", "molecul"]) == 2


def test_the_rotation_and_log_flags_carry_values():
    args = qtapp.parse_args(["--rotate", "270", "--log", "debug",
                             "--serial", "/dev/ttyAMA0"])
    assert args.rotate == 270
    assert args.log == "debug"
    assert args.serial == "/dev/ttyAMA0"


def test_the_tick_interval_is_the_cores_own_number():
    """One number, in `core/timing.py`, so that "what waits on the instrument
    and for how long" is one grep."""
    assert round(TICK_S * 1000) == 16
    assert timers_module.TICK_S is TICK_S


def test_SIGINT_on_a_tty_exits_the_panel_cleanly(tmp_path):
    """Ctrl-C used to do nothing. `QGuiApplication`'s own C++ construction
    leaves SIGINT wherever the platform integration put it, and Python only
    checks for a pending signal BETWEEN BYTECODES — nothing was pumping any
    while `app.exec()` sat blocked in Qt's C++ loop, so the interpreter never
    got a chance to raise it.

    THIS CANNOT BE ASKED IN-PROCESS. `tests/conftest.py` already built the
    one `QGuiApplication` this test file shares, and `main()` constructs its
    own — a second one aborts the interpreter, the exact hazard
    `conftest.py`'s own header describes. A REAL subprocess and a REAL
    `os.kill` is the only way to ask the real question.
    """
    import signal
    import subprocess
    import sys

    env = dict(os.environ)
    env["OSMOSE_DB_URL"] = f"sqlite:///{tmp_path / 'sigint_test.db'}"
    proc = subprocess.Popen(
        [sys.executable, "-m", "osmose.qt.app", "--no-midi", "--no-control",
         "--no-saver"],
        cwd=qtapp.REPO_ROOT, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        # WAIT FOR THE BANNER, NOT A FIXED SLEEP — the line `main()` logs
        # once the shell is built and `timers.start()` is about to hand
        # control to `app.exec()`. Sending SIGINT any earlier tests startup,
        # not shutdown.
        deadline = time.time() + 20
        seen_banner = False
        while time.time() < deadline:
            line = proc.stdout.readline()
            if not line:
                if proc.poll() is not None:
                    break
                continue
            if "osmose surface" in line:
                seen_banner = True
                break
        assert seen_banner, (
            "the app never logged its startup banner — nothing to send "
            "Ctrl-C to")

        proc.send_signal(signal.SIGINT)
        try:
            remaining = proc.communicate(timeout=10)[0]
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            pytest.fail("SIGINT did not exit the panel within 10s — it "
                        "outlived the terminal that started it")
        assert proc.returncode == 0, (
            f"exit code {proc.returncode} after SIGINT, expected a clean "
            f"0; tail of output:\n{remaining[-2000:]}")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate()


################################################################################
# The reloader, which is what makes the appliance iterable
################################################################################

def test_the_entry_point_it_would_re_exec_actually_imports():
    """`--reload` replaces the process with `python -m <ENTRY_POINT>`.

    Derived from `__name__` it would be `__main__` under `python -m`, and a
    reloader that brought back the wrong entry point is the most confusing bug
    this file could have: the panel comes back looking almost right, running
    something else.
    """
    import importlib.util
    assert importlib.util.find_spec(qtapp.ENTRY_POINT) is not None


def test_the_reloader_waits_for_the_tree_to_go_quiet(tmp_path):
    """A DEPLOYMENT IS AN RSYNC, which rewrites hundreds of files over a second
    or two. Re-exec on the first change and the app comes back on a half-copied
    tree — new QML against old Python, failing however that pair happens to."""
    from osmose.qt.reload import Reloader

    watched = tmp_path / "tree"
    watched.mkdir()
    (watched / "a.py").write_text("x = 1")

    fired = []
    reloader = Reloader([watched], module="osmose.qt.app",
                        period_s=0.0, settle_s=1.0)
    reloader.exec_replacement = lambda: fired.append(True)

    assert reloader.poll(0.0) is False           # nothing has changed

    (watched / "b.py").write_text("y = 2")
    assert reloader.poll(1.0) is False           # noticed, now waiting
    assert not fired

    (watched / "c.py").write_text("z = 3")       # still arriving
    assert reloader.poll(1.5) is False
    assert not fired

    assert reloader.poll(2.0) is False           # quiet, but not long enough
    assert not fired

    assert reloader.poll(3.0) is True            # quiet for a full settle
    assert fired == [True]


def test_the_reloader_sweeps_at_most_once_a_period(tmp_path):
    """A stat sweep of a few hundred files on every 16 ms tick would be the one
    thing on this list that actually costs something."""
    from osmose.qt import reload as reload_module

    watched = tmp_path / "tree"
    watched.mkdir()
    (watched / "a.py").write_text("x = 1")

    swept = []
    real = reload_module.source_files
    reload_module.source_files = lambda roots: (swept.append(1) or real(roots))
    try:
        reloader = reload_module.Reloader([watched], module="osmose.qt.app",
                                          period_s=1.0)
        swept.clear()
        for frame in range(60):                  # one second of 16 ms ticks
            reloader.poll(frame * 0.016)
        assert len(swept) == 1, f"swept {len(swept)} times in one second"
    finally:
        reload_module.source_files = real


def test_a_shell_without_reload_roots_has_no_reloader(param_map, tmp_path):
    """The default. `--reload` is a deployment flag, not a development one."""
    built = Shell(param_map, tmp_path, with_qml=False)
    try:
        assert built.timers._reloader is None
    finally:
        built.close()
