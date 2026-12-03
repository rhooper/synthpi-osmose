################################################################################
# app.py — the v2 entry point, and the two surfaces it can drive.
#
#   Mac (development):  python3 -m osmose.qt.app
#   ...with no Osmose:  python3 -m osmose.qt.app --no-midi
#   Pi  (appliance):    python3 -m osmose.qt.app --full
#
# ─── ONE SURFACE, AS OF B7 ───────────────────────────────────────────────────
#
# There were two for the whole of Stage B — `--surface v1` loaded
# `osmose_ui/ui/qml/` from where it already lived, and that was the point:
# every behaviour Stage A built could be watched on the real panel against a v1
# that still ran, and `render_ui.py --compare` counted the pixels between them.
# It is what made a fault found in that period unambiguously a UI fault.
#
# B7 deleted it. There is no `--surface`, no `BridgeAdapter` and no compare;
# the rollback is `git checkout v1-final`, and v1 needs its own database, which
# the tracked JSON export and the Pi backups both hold.
#
# The models reach QML as registered singletons under `import Osmose`, and
# there are no context properties at all. A context property is resolved by
# name at binding time with no type behind it, so a typo is `undefined` and a
# renamed property is silence; a singleton is a type, and the same mistake is a
# warning naming the file and the line.
#
# ─── WHAT IS NOT HERE, AND WHY ───────────────────────────────────────────────
#
# v1's app builds three more policy objects: `CursorPolicy`, `IdlePolicy` and
# `Reloader`, and each owns a QTimer where §6.4 permits two in the application.
#
# `--reload` IS WIRED, because the appliance's whole edit-test loop depends on
# it: the app is the X session, and `deploy.sh` expects the process to re-exec
# itself rather than being killed by hand. It does not get a timer — it is a
# counter on the existing 16 ms tick, which is one float comparison on the
# frames it does nothing. See `reload.py`.
#
# `--cursor` and `--no-saver` ARE WIRED as of B6, and neither gets a timer
# either. `IdlePolicy` and `CursorPolicy` each carry a `poll(now)` that `Timers`
# calls after the engine, in a stated order — which matters more here than for
# the reloader, because the idle policy SWALLOWS INPUT, so "did the state change
# before or after the engine decided what this frame was" is a real question.
################################################################################

import argparse
import os
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QUrl, qVersion
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

# IMPORTED FOR ITS SIDE EFFECT, and it belongs HERE rather than at each call
# site. shiboken builds the Python wrapper for a C++ object from the most
# DERIVED type it has seen, so with `QQuickWindow` unimported the object out of
# `rootObjects()` comes back as a plain `QWindow` — which has no
# `contentItem()` and no `childItems()`. Nothing raises: the QML loads, the
# window shows, the app runs, and every `probe.find` answers None.
#
# It has now bitten three times and each looked like a different bug. In
# `render_ui.py` (a rendering fault), in `measure_panel.py` (a missing item),
# and in the whole v2 SUITE at B7 — 76 tests failing with "no item named
# 'surface' in the tree", because the import had been arriving through v1's
# `qtcompat` and deleting v1 took it away. This module builds the window, so
# this module is where the type gets registered; a caller cannot forget what it
# never had to remember.
from PySide6.QtQuick import QQuickWindow  # noqa: F401

from .. import log as logging_setup
from ..control import auth as control_auth
from ..control import paths as control_paths
from ..core.driver import (
    RING_MEGABYTES,
    build_ring,
    build_router,
    ring_dump_dir,
)
from ..core.engine import Engine
from ..core.wifi import WifiService, subprocess_runner
from ..log import logger
from ..params import loader
from ..store.presets import PresetDatabase
from ..version import version as app_version
from . import graphics, qtlog, registry
from .config import resolve_all
from .control import ControlServer, Deps
from .cursor import CursorPolicy
from .idle import SAVER_PIECES, IdlePolicy, NeverIdle, resolve_saver_order
from .keyinput import KeyInputFilter
from .matrix_window import MatrixWindowRouter
from .models import Ui
from .models.wifi import fake_service
from .reload import Reloader
from .timers import Timers
from .wiring import Wiring

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PACKAGE_ROOT.parent

#: The surface, inside the package. It SHIPS — `pyproject.toml`'s package-data
#: names `qml/*.qml`, `qml/Osmose/*.qml` and `qml/Osmose/qmldir` under
#: `osmose.qt`, because a wheel carries `.py` files and nothing else by default
#: and a surface with no QML is an app that imports perfectly and then exits
#: below. This sentence said so for two months before it was true;
#: `tests/test_packaging.py` is what makes it checked rather than believed.
QML_DIR = PACKAGE_ROOT / "qt" / "qml"

#: What `--reload` re-execs AS. Spelt out rather than derived from `__name__`,
#: which is `__main__` under `python -m`: a reloader that brought back the wrong
#: entry point would be the single most confusing bug this file could have, and
#: `tests/test_qt_app.py` asserts this names a module that imports.
ENTRY_POINT = "osmose.qt.app"

log = logger("ui")


def build_qml(models: registry.Singletons, *,
              qml_dir: Path | None = None) -> QQmlApplicationEngine:
    """Load `Main.qml` AND `MatrixWindow.qml` with the models registered as
    singletons.

    THE ORDER IS LOAD-BEARING. `registry.attach` binds the models to THIS
    engine, and the singleton factory fires during `load()` — so attaching
    afterwards is an engine on which every binding reads `undefined`, reported
    one line per binding and never as a missing model.

    TWO `load()` CALLS ON ONE ENGINE, DELIBERATELY, rather than one file
    declaring two top-level `Window`s. `QQmlApplicationEngine.rootObjects()`
    accumulates across every `load()` call made against it — this is the
    ordinary, documented Qt pattern for a multi-window app on one engine,
    and `docs/DUAL_PANEL_FEASIBILITY.md` §4 already found the mechanism
    this needs: `registry.attach`'s per-engine singleton callback is keyed
    by `id(engine)`, not by window, so BOTH root objects see the exact same
    `Matrix`/`Device`/`ViewState`/... instances with no second registration
    of anything. `rootObjects()` is `[mainWindow, matrixWindow]` after this
    call — `build_shell` is what turns that into `Shell.window`/
    `Shell.matrix_window`.
    """
    qml_dir = qml_dir or QML_DIR
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(qml_dir))
    registry.attach(engine, models)
    engine.load(QUrl.fromLocalFile(str(qml_dir / "Main.qml")))
    engine.load(QUrl.fromLocalFile(str(qml_dir / "MatrixWindow.qml")))
    return engine


def build_engine(param_map, no_midi: bool = False,
                 serial_device: str | None = None,
                 store: PresetDatabase | None = None,
                 ring_mb: float = 0,
                 proxy_tcp: tuple[str, int] | None = None,
                 proxy_socket: str | None = None,
                 proxy_token: str | None = None) -> Engine:
    """The one object the Qt layer constructs.

    `--no-midi` gives it a router with NO TRANSPORTS rather than a fake
    instrument — see `build_router(offline=True)` for why that is the quiet
    choice. The echo lives in `BridgeAdapter.setValue` instead, exactly where
    v1's `echo_sink` sat.

    `proxy_tcp`/`proxy_socket` are `--proxy` — see `build_router`'s own
    docstring for what they do and do not carry. An ALTERNATIVE to
    `no_midi`/`serial_device`, never combined with either.

    `ring_mb` is `--ring-mb`, and the ring is built HERE — through
    `core.driver.build_ring`, because `tests/test_layering.py` forbids the
    shell from naming `osmose.wire` at all. It goes to the transports, which
    fill it, AND to the engine, which is the only object that knows when
    something has gone wrong enough to write it out.

    IT DEFAULTS TO ZERO IN THIS FUNCTION AND TO 16 ON THE COMMAND LINE. Several
    hundred tests build a shell, and a 16 MB bytearray apiece is a cost with no
    reader; `main()` is what asks for one.
    """
    ring = build_ring(ring_mb)
    router = build_router(serial_device, offline=no_midi, ring=ring,
                          proxy_tcp=proxy_tcp, proxy_socket=proxy_socket,
                          proxy_token=proxy_token)
    return Engine(param_map, router, store if store is not None
                  else PresetDatabase.load(), ring=ring)


@dataclass
class Shell:
    """Everything `main()` stands up, so that a test can stand up the same thing.

    A dataclass rather than four locals in `main()` because "the app builds"
    is the first thing `tests/test_qt_app.py` has to be able to assert, and a
    test that assembles its own approximation of the composition root is a test
    that goes on passing after the real one has changed.
    """

    engine: Engine
    timers: Timers
    models: registry.Singletons
    wiring: Wiring
    #: B6's two. `idle` always exists — `--no-saver` swaps the CLASS rather
    #: than dropping the object, so the panel can always be asked what it
    #: thinks it is doing. `cursor` is None under `--cursor` and whenever there
    #: is no window to own a pointer.
    #:
    #: BOTH MUST BE CLOSED, and `close_policies()` is how. See
    #: `IdlePolicy.close`: an application-wide event filter is consulted on
    #: every event by every process that has one installed, and Qt drops it
    #: only when the object is destroyed.
    idle: object | None = None
    cursor: object | None = None
    #: The matrix editor's own top-level window, its cursor policy (a
    #: SECOND instance — `CursorPolicy` is scoped to one window, see
    #: `docs/DUAL_PANEL_FEASIBILITY.md` §4), and the router that shows one
    #: of `window`/`matrix_window` and hides the other. All three are None
    #: exactly when `window` is — `with_qml=False`, or the QML failed to
    #: load a second root object at all.
    matrix_window: object | None = None
    matrix_cursor: object | None = None
    matrix_router: object | None = None
    qml: QQmlApplicationEngine | None = None
    #: The remote-control socket, or None when nothing asked for one. It is
    #: built by `build_shell` and LISTENS ONLY WHEN TOLD TO (`main`), so
    #: several hundred tests can stand a shell up without every one of them
    #: binding a socket in the user's runtime directory.
    control: ControlServer | None = None
    #: The Wi-Fi worker behind `models.wifi`. Its THREAD is started by `main()`
    #: (the real one only — a fake runs on the tick) and stopped here, in
    #: `close_policies`, like everything else that outlives a frame.
    wifi_service: WifiService | None = None
    #: The USB keyboard's application-wide filter (`keyinput.py`).
    key_filter: KeyInputFilter | None = None

    #: The root object, TAKEN ONCE AND HELD. It was a property returning
    #: `qml.rootObjects()[0]`, and that is a latent crash rather than a style
    #: question: a `QQmlApplicationEngine`'s root objects have NO QObject
    #: PARENT, so shiboken gives the Python wrapper ownership — and each read of
    #: the property builds a fresh wrapper, so dropping the temporary DESTROYS
    #: THE WINDOW. Under a test it surfaces as
    #:
    #:     RuntimeError: libshiboken: Internal C++ object (QQuickItem) already
    #:     deleted
    #:
    #: from the next thing to touch the tree, and whether it happens at all
    #: depends on when the collector runs — so it passes for whoever held the
    #: result in a local and fails for whoever did not.
    window: object | None = None

    @property
    def config(self) -> Ui:
        """The old name for `models.ui`, which is what `cfg` still points at."""
        return self.models.ui

    def close_policies(self) -> None:
        """Take B6's two event filters off the application, and shut the
        control socket. Idempotent.

        THE SOCKET IS HERE RATHER THAN IN A THIRD `aboutToQuit` CONNECTION for
        the reason the two policies are: a unix socket left bound is a FILE
        left behind, and on the appliance the next session's `listen` would
        find it — `QLocalServer` refuses to bind over one. `listen_unix`
        removes a stale file for that very reason, which makes this the belt
        rather than the braces; the braces still matter under a test suite,
        where several hundred shells are built in one process.
        """
        for policy in (self.idle, self.cursor, self.matrix_cursor,
                      self.matrix_router, self.control, self.key_filter):
            if policy is not None:
                policy.close()
        if self.wifi_service is not None and self.wifi_service.running:
            self.wifi_service.stop()


def build_shell(param_map, *, no_midi: bool = False,
                serial_device: str | None = None, rotation: int = 0,
                store: PresetDatabase | None = None,
                faces: dict | None = None, parent=None,
                with_qml: bool = True,
                reload_roots=None, no_saver: bool = False,
                keep_cursor: bool = False, saver_now: bool = False,
                saver_order=None, ring_mb: float = 0,
                proxy_tcp: tuple[str, int] | None = None,
                proxy_socket: str | None = None,
                proxy_token: str | None = None,
                matrix_fullscreen: bool = False,
                fake_wifi: bool = False) -> Shell:
    """Engine, models, wiring, timers — and, unless asked, the QML.

    Models are built here and BOUND TO THE QML ENGINE inside `build_qml`, which
    is the only ordering that works: see `registry.attach`.

    The timers are NOT started here. Starting them is the last thing `main()`
    does, after the window is up, because the first tick greets the instrument
    and a surface that is not yet built has nowhere to put the answer.

    `matrix_fullscreen` is `--full`, threaded to `MatrixWindowRouter` for
    the SAME `showFullScreen()` treatment `main()` already gives `shell.
    window` by hand — see the router's own docstring for why this is where
    it belongs rather than a second `main()`-only code path. Left False by
    every test and by `render_ui.py`, matching `shell.window`'s own default
    of an ordinary (non-fullscreen) top-level window under
    `QT_QPA_PLATFORM=offscreen`.
    """
    engine = build_engine(param_map, no_midi=no_midi,
                          serial_device=serial_device, store=store,
                          ring_mb=ring_mb, proxy_tcp=proxy_tcp,
                          proxy_socket=proxy_socket, proxy_token=proxy_token)
    reloader = Reloader(reload_roots, module=ENTRY_POINT) if reload_roots else None
    faces = faces if faces is not None else resolve_all()
    models = registry.build(param_map, face_label=faces["faceLabel"],
                            face_value=faces["faceValue"],
                            face_narrow=faces.get("faceNarrow", ""),
                            rotation=rotation,
                            cursor_managed=not keep_cursor, parent=parent)
    # `--no-midi` has no instrument, and the surface must behave as though there
    # were one or the flag produces a dead panel: the controls disable
    #
    # PROXIED, COMPUTED RIGHT HERE OFF THIS FUNCTION'S OWN ARGUMENTS — the
    # one fact `build_engine` already used to choose `build_router`'s proxy
    # branch over local hardware, and the one `Wire.notice` needs so a
    # proxied session's permanently-empty local ring reads as "not
    # available — proxied" rather than "a quiet, healthy instrument". See
    # `build_router`'s own docstring, "THE PROXY PATH DOES NOT FEED
    # `ring`" — the ring this shell built is real, `Wiring` still hands it
    # over below, and it will never receive a message either way.
    wiring = Wiring(engine, models,
                    proxied=proxy_tcp is not None or proxy_socket is not None)

    # AFTER `Wiring`, and that is not cosmetic. `Wiring.__init__` ends in
    # `adopt(engine.snapshot())`, which sets `seen` from the snapshot — and
    # with no router there is no device, so setting it first is setting it and
    # then having it set back. v1 did not have this ordering because the flag
    # lived inside the adapter as `_echo_only` and was consulted on every read
    # rather than written once; the models are written, so the last writer wins
    # and it has to be this one.
    if no_midi:
        models.device.set_seen(True, "echo only (--no-midi)")

        # ...AND IT ECHOES WHAT WOULD HAVE GONE OUT. This lived in
        # `BridgeAdapter.setValue` until B7 deleted the adapter, and it is a
        # capability rather than a nicety: `--no-midi` is how this runs on a
        # machine with no instrument, and a flag that produced a silent panel
        # would be a flag with nothing to show for itself.
        #
        # At INFO rather than DEBUG, unlike the identical trace in `driver.py`.
        # This IS what the flag is for, and a flag whose whole output needed a
        # second flag to become visible would be a poor flag.
        #
        # On `valueRequested`, which is the model's own "a finger moved
        # something" — so it echoes exactly what the surface asked for, before
        # the engine decides whether a router with no transports can carry it.
        midi_log = logger("midi")

        def echo(param_id: str, value: int) -> None:
            try:
                param = param_map.by_id(param_id)
            except KeyError:
                return
            if param.midi.kind == "cc":
                midi_log.info("cc   ch%-2d #%-3d = %-3d  %s",
                              param.midi.channel, param.midi.cc, value, param.id)
            else:
                midi_log.info("poke stream %s id %-3d = %-3d  %s",
                              param.midi.stream, param.midi.poke_id, value,
                              param.id)

        models.params.valueRequested.connect(echo)

    # The one-frame recall deferral. §6.4 permits exactly two QTimers in the
    # application, so this does not get one of its own — it rides the tick,
    # which is why it is a function handed to `Timers` and not a third timer.
    def on_frame() -> None:
        wiring.on_frame()

    # ── THE IDLE POLICY, which does not need a window ────────────────────
    #
    # Built here rather than in `main()` — where v1 builds both of its — so
    # that `Device.idleState` is maintained by anything that stands the shell
    # up, including every test and `render_ui.py`. A state that only the real
    # entry point produces is a state nothing else can be asked about.
    #
    # PLAYING COUNTS, through `Engine.keys_received`: ten minutes at the
    # keyboard without reaching for the panel would otherwise run a screensaver
    # over the controls for the sound under your hands. It polls a counter
    # rather than taking a callback, so neither file imports the other.
    #
    # `--saver-order` IS SET BEFORE THE POLICY RUNS, so a `--saver-now` start
    # already has its cycle when it picks its opening piece. The other way
    # round the saver would open on a piece from the default order and jump on
    # the next binding evaluation, which is a flicker nobody would connect to
    # the flag.
    models.device.set_saver_order(saver_order or [])
    models.device.set_saver_allowed(not no_saver)
    # THE USB KEYBOARD'S FILTER, INSTALLED BEFORE THE IDLE POLICY'S — and the
    # order is the point. Qt runs application filters LAST-INSTALLED FIRST, and
    # this one CONSUMES a key while a keyboard is up; installed after, it took
    # the key before idle saw it, and a dimmed panel typed blind.
    key_filter = KeyInputFilter(models.keyinput, parent=parent)
    if QGuiApplication.instance() is not None:
        QGuiApplication.instance().installEventFilter(key_filter)
    idle_kind = NeverIdle if no_saver else IdlePolicy
    idle = idle_kind(QGuiApplication.instance(), models.device,
                     activity_source=lambda: engine.keys_received, parent=parent,
                     start_idle=saver_now and not no_saver,
                     screen_up=lambda: models.view.screen > 0)

    # THE DEVICE MENU'S MANUAL SAVER TRIGGER. Connected here rather than in
    # `wiring.py` because the idle policy is not the engine's — it is a fact
    # about the HOST, built four lines up, and `Wiring` never sees it. The
    # slot derives the state by backdating the machine (`sleep_now`), so the
    # QML's `active` binding flips inside this same call stack and the
    # screensaver opens on the piece `AppShell` staged a moment earlier.
    models.device.saverRequested.connect(idle.sleep_now)

    # ...AND THE ROAD BACK: a hand-started saver woken BY A TOUCH returns to
    # the picker it was chosen from, so you can look at one piece and
    # immediately try the next. The policy decides WHICH wakes qualify — a
    # touch, never playing (a menu appearing because somebody played a chord
    # would be a fault), never a saver the timeout started — and this line
    # only says where the request lands: `ViewState.infoOpen`/`infoView`,
    # the same two properties `activitySlot`'s own `TapHandler` sets
    # (`Header.qml`'s SOLE remaining door to it since 2026-08-06 — DEVICE
    # itself folded into `InfoView`'s own tab set 2026-08-07, retiring the
    # single `deviceOpen` flag this used to write; see `viewstate.
    # INFO_VIEWS`'s own docstring), so there is one way the menu opens and
    # not two. The waking touch itself is still swallowed; the menu is a
    # consequence of the wake, not something the finger landed on.
    def return_to_picker() -> None:
        models.view.infoOpen = True
        models.view.infoView = "device"

    idle.handSaverWokenByTouch.connect(return_to_picker)

    # THE SCREENS YOU SWIPE BETWEEN. `ViewState.screen` is the request and the
    # idle policy still owns the state, so the two are kept in step here and
    # in both directions: turning to a visualizer is a hand-started saver,
    # turning back is a wake, and a wake by any other road (a USB key,
    # `saver.stop`) puts the display back. Between two visualizers the saver
    # is already up and only the piece changes, which is the QML's business.
    def follow_screen() -> None:
        if not models.view.screen:
            idle.wake()
        elif models.device.idleState != "saver":
            idle.sleep_now()
            if models.device.idleState != "saver":   # --no-saver refused it
                models.view.screen = 0

    def follow_wake() -> None:
        if models.device.idleState != "saver":
            models.view.screen = 0

    models.view.screenChanged.connect(follow_screen)
    models.device.idleChanged.connect(follow_wake)

    # AFTER the wiring, because it is what the tick now drives. The timers are
    # not started here in any case — `main()` does that once the window is up.
    #
    # `models.matrix` polls for one thing: a single tap on a grid cell defers
    # its picker-open by `DOUBLE_TAP_S` so a double tap can mean CLEAR, and
    # §6.4 says that deferral rides the tick rather than owning a QTimer —
    # the same answer the one-frame recall deferral got, one line up.
    #
    # `models.log` polls for two: draining the ring's new lines into the INFO
    # view's log model (records land from off the GUI thread, so a Qt model
    # cannot be pushed into), and expiring the header's fault flash — a decay
    # that rides the tick rather than a QML Timer, which is also what keeps
    # the frozen-surface walk clean.
    # `models.wire` polls for one, and only while somebody is looking: the INFO
    # view's WIRE pane sets `watching` from its own `visible`, and with it False
    # the poll returns on its first line. The MIDI ring takes bytes from
    # rtmidi's callback thread, so this crossing has to happen here for the
    # reason `models.log`'s does.
    #
    # `models.note_echo` polls to advance the screensavers' echo — a replay
    # on the engine's tick rather than a QML Timer, and nothing at all while
    # no saver is up (patch-savers design §5.1).
    #
    # ...and `control` polls for one: pushing new log lines to whoever asked
    # for `log.follow`. It is HERE and not in a thread for the reason
    # `models.log` is: a record lands from whatever thread produced it, and
    # writing to a Qt socket from there would put its I/O on a thread that
    # does not own it. One comparison a frame when nobody is following.
    control = ControlServer(Deps(
        engine=engine, wiring=wiring, models=models, idle=idle,
        log_ring=logging_setup.ring(), version=app_version(),
        saver_pieces=SAVER_PIECES), parent=parent)
    control.attach_model(models.remote)
    timers = Timers(engine, on_frame=on_frame, reloader=reloader,
                    pollers=[idle, models.matrix, models.log, models.wire,
                             models.note_echo, control,
                             models.wifi],
                    parent=parent)

    # `--fake-wifi` is the bench and the suite: no nmcli, no thread, the same
    # four networks every time. It is never in session.sh.
    wifi_service = (fake_service() if fake_wifi
                    else WifiService(subprocess_runner))
    models.wifi.attach(wifi_service)
    shell = Shell(engine=engine, timers=timers, models=models,
                  wiring=wiring, idle=idle, control=control,
                  wifi_service=wifi_service)
    shell.key_filter = key_filter
    if with_qml:
        shell.qml = build_qml(models)
        roots = shell.qml.rootObjects()
        shell.window = roots[0] if roots else None
        # THE MATRIX EDITOR'S OWN TOP-LEVEL WINDOW — `MatrixWindow.qml`,
        # the second root object `build_qml`'s two `load()` calls produce.
        # `None` only if that file failed to load at all, which is a build
        # error rather than a runtime state.
        shell.matrix_window = roots[1] if len(roots) > 1 else None
        # ── AND THE CURSOR POLICY, which does ────────────────────────────
        #
        # Appended rather than passed, because the window it watches did not
        # exist a moment ago. `--cursor` leaves the pointer alone entirely, so
        # there is nothing to build and nothing to poll — unlike `--no-saver`,
        # which still runs its machine (see `NeverIdle`). The asymmetry is
        # real: an idle state is something the surface DRAWS and can be asked
        # about, where the cursor is something we either touch or do not.
        #
        # NOT BUILDING ONE HERE IS ONLY HALF OF `--cursor`. `Modal.qml`'s
        # hover-enabled `MouseArea` blanks the pointer on its own, unrelated
        # to this object — `Ui.cursorManaged`, set from `keep_cursor` above
        # via `registry.build`, is the other half QML reads for itself. See
        # its docstring; skipping `CursorPolicy` alone left every modal
        # still blanking the cursor under `--cursor`.
        if shell.window is not None and not keep_cursor:
            shell.cursor = CursorPolicy(shell.window, QGuiApplication.instance(),
                                        parent=parent)
            timers.pollers.append(shell.cursor)
        # A SECOND INSTANCE, SCOPED TO THE SECOND WINDOW — `CursorPolicy` is
        # explicitly one window's worth of state (`docs/
        # DUAL_PANEL_FEASIBILITY.md` §4 flags this as the one thing that
        # does NOT fall out of sharing one engine for free), so the matrix
        # window needs its own rather than reusing `shell.cursor`, which
        # would go on blanking the pointer over a window nobody can see any
        # more the moment the two swap.
        if shell.matrix_window is not None and not keep_cursor:
            shell.matrix_cursor = CursorPolicy(
                shell.matrix_window, QGuiApplication.instance(), parent=parent)
            timers.pollers.append(shell.matrix_cursor)
        # ── AND THE ROUTER — which of the two is actually mapped ─────────
        #
        # Built whenever BOTH windows exist, uniformly for `main()`, every
        # test's `build_shell()` call and `render_ui.py` alike — see its own
        # docstring for why this must not be a `main()`-only code path.
        if shell.window is not None and shell.matrix_window is not None:
            shell.matrix_router = MatrixWindowRouter(
                models.view, shell.window, shell.matrix_window,
                fullscreen=matrix_fullscreen, parent=parent)
    return shell


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """v1's command line, accepted whole.

    Every flag `osmose_ui.ui.app` takes is taken here, including the four this
    milestone does not act on. A flag that vanishes is a script that dies with
    "unrecognized arguments" on the appliance, where the command line is baked
    into `deploy/pi/session.sh` and nobody is watching the console.
    """
    parser = argparse.ArgumentParser(
        prog="osmose.qt.app", description="Osmose touch control surface (v2 shell)")
    parser.add_argument("--params", type=Path, default=None,
                        help="parameter map to load (default: the bundled osmose.yaml)")
    parser.add_argument("--probed", type=Path, default=None,
                        help="probe results (default: probe_results.yaml at the repo "
                             "root); tier-B parameters absent from it are hidden")
    parser.add_argument("--no-probed", action="store_true",
                        help="ignore probe results and show every tier-B control, hatched")
    parser.add_argument("--full", action="store_true", help="fullscreen — use on the Pi")
    parser.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=0,
                        help="turn the surface inside its window, for a panel mounted "
                             "on its side. Rotating HERE rather than in X keeps the "
                             "panel at its native mode with page flipping enabled; "
                             "X-side rotation forces a shadow framebuffer and tears.")
    parser.add_argument("--reload", action="store_true",
                        help="re-exec when deployed source changes. Rides the "
                             "16 ms tick rather than owning a timer.")
    parser.add_argument("--cursor", action="store_true",
                        help="keep the mouse cursor visible (default: hide it "
                             "over the panel)")
    parser.add_argument("--fake-wifi", action="store_true",
                        help="a scripted Wi-Fi with four networks instead of "
                             "nmcli — for the bench; never on the appliance")
    parser.add_argument("--no-saver", action="store_true",
                        help="never dim or run the screensaver")
    parser.add_argument("--saver-now", action="store_true",
                        help="start screensaving immediately, without waiting "
                             "out the idle timeout (a touch still wakes it)")
    parser.add_argument("--saver-order", metavar="PIECES", default=None,
                        help="'random' — the default when this flag is absent "
                             "— draws screensaver pieces at random, never one "
                             "shown in the last 3. A comma-separated list, by "
                             "name or index (e.g. 'chladni,aurora' or "
                             "'2,3'), supersedes that: exactly these pieces, "
                             f"in this order. Pieces: "
                             f"{', '.join(SAVER_PIECES)}. Repeat a name to "
                             "show it more often; name one to sit on it")
    parser.add_argument("--no-midi", action="store_true",
                        help="print wire messages instead of sending them")
    parser.add_argument("--serial", metavar="DEV", default=None,
                        help="also open GPIO serial MIDI, e.g. /dev/ttyAMA0")
    # ── The MIDI proxy ────────────────────────────────────────────────────
    #
    # docs/superpowers/specs/archive/2026-08-05-midi-proxy-design.md. An ALTERNATIVE
    # to local hardware — mutually exclusive with --no-midi/--serial, and
    # with each other. The Haken port only, this first rung; see
    # `core.driver.build_router`'s own docstring.
    parser.add_argument("--proxy", metavar="HOST:PORT", default=None,
                        help="reach a REMOTE app's control socket over TCP "
                             "instead of local hardware, e.g. "
                             "synthpi.local:5510. Needs "
                             "~/.osmose/control.token, same file "
                             "--control-tcp reads.")
    parser.add_argument("--proxy-socket", metavar="PATH", default=None,
                        help="the same, over a unix socket (an ssh -L "
                             "tunnel's local end, typically) instead of "
                             "TCP. No token needed.")
    parser.add_argument("--verbose-midi", action="store_true",
                        help="log every message sent (raises the midi log to debug)")
    parser.add_argument("--ring-mb", type=float, metavar="MB",
                        default=RING_MEGABYTES,
                        help=f"how much memory the MIDI ring keeps (default "
                             f"{RING_MEGABYTES:g} MB, 0 to turn it off). Every "
                             f"byte in and out of both ports, ~5 bytes a "
                             f"message, dumped as a .mid on a backstop firing "
                             f"or on SIGUSR1")
    # ── The remote-control socket ────────────────────────────────────────
    #
    # THE UNIX SOCKET IS ON BY DEFAULT AND NEEDS NO FLAG, which is what keeps
    # `deploy/pi/session.sh` unchanged — and a deploy that changed
    # `session.sh`'s ARGUMENTS cannot be picked up by `--reload`: the app
    # re-execs itself under the argv computed when the session started, so a
    # rejected flag is exit 2 into a tight restart loop and a blank panel.
    parser.add_argument("--socket", metavar="PATH", default=None,
                        help="where to bind the control socket (default: "
                             "/run/osmose/osmose.ctl if install.sh has made "
                             "that directory, else $XDG_RUNTIME_DIR, else "
                             "$TMPDIR). The path actually chosen is ALWAYS in "
                             "the startup banner — osmosectl mirrors these "
                             "rules and cannot derive a path given here.")
    parser.add_argument("--no-control", action="store_true",
                        help="do not open the control socket at all")
    parser.add_argument("--control-tcp", metavar="[ADDR:]PORT", default=None,
                        help="also listen on TCP. A bare port binds 127.0.0.1; "
                             "reaching it from another machine takes "
                             "'0.0.0.0:5510', so exposing the instrument to a "
                             "network is something somebody typed. NEEDS A "
                             "TOKEN FILE and refuses to start without one.")
    parser.add_argument("--control-token-init", action="store_true",
                        help=f"write {control_auth.TOKEN_DIR}/"
                             f"{control_auth.TOKEN_FILE} if it does not "
                             "exist, print its path, and exit. The token is "
                             "NEVER a flag: /proc/*/cmdline is world-readable "
                             "on the Pi.")
    parser.add_argument("--log", metavar="LEVEL", default=None,
                        help="debug, info, warning, error (default: info, or "
                             f"${logging_setup.ENV_VAR}). Settable from the "
                             "environment because deploy/pi/session.sh bakes in the "
                             "command line, so a flag alone is unreachable on the Pi.")
    return parser.parse_args(argv)


def _confirmed_from(args) -> set[str] | None:
    """Which tier-B parameters a hardware probe has verified, if any."""
    if args.probed is None and not args.no_probed:
        default_probed = REPO_ROOT / "probe_results.yaml"
        if default_probed.exists():
            args.probed = default_probed
    if not args.probed or args.no_probed or not args.probed.exists():
        return None
    import yaml

    data = yaml.safe_load(args.probed.read_text()) or {}
    return {k for k, v in (data.get("confirmed") or {}).items() if v}


def arm_ring_signal(engine: Engine) -> bool:
    """`kill -USR1 <pid>` writes the MIDI ring out. Returns whether it armed.

    ─── WHY A SIGNAL, AND NOT A BUTTON ──────────────────────────────────────

    The appliance has no shell and no keyboard, so the obvious answer is a
    control in the device menu beside RE-READ and SCAN. It is the wrong one
    for THIS, and the reason is the state it has to work in: the moment worth
    dumping is the moment the instrument has stopped answering, which on this
    panel is also the moment somebody is most likely to be power-cycling
    things and least likely to be reading a modal. A signal reaches the
    process from another machine, over the ssh that is already how everything
    else here is diagnosed, without touching the panel at all — and it costs
    no QML, no tap target and nothing in the press sweep.

    `docs/DEFERRED.md` records the panel button as deliberately not done.

    ─── WHY IT WORKS UNDER QT ───────────────────────────────────────────────

    Python delivers a signal only between bytecodes, and a Qt event loop
    blocked in C++ never yields — the classic symptom is a handler that fires
    when you next move the mouse. It is safe here because this application
    runs a 16 ms timer that is never idle, so the interpreter is entered ~60
    times a second whatever the panel is doing.

    Windows has no SIGUSR1. The check is `hasattr` rather than a platform
    test, so it is about the capability rather than about a name.
    """
    import signal

    if not hasattr(signal, "SIGUSR1"):
        return False

    def handler(_signum, _frame):
        engine.dump_ring("SIGUSR1")

    signal.signal(signal.SIGUSR1, handler)
    return True


def resolve_control_tcp(args) -> tuple[str, int, str] | None:
    """`(host, port, token)` for `--control-tcp`, or None when it is off.

    VALIDATED BEFORE THE SHELL IS BUILT, exactly like `--saver-order`: the
    alternative is a panel that comes up, runs for a second and a half, and
    then discovers it cannot honour a flag — by which time the window is on
    screen and an exit code is no longer a useful answer.

    Raises `ValueError` for a spec that is not a port and
    `auth.TokenError` for every way a token file can be wrong. `main` turns
    both into exit 2 with the sentence, which for the token includes the
    command that fixes it.
    """
    if not args.control_tcp:
        return None
    host, port = control_paths.parse_listen(args.control_tcp)
    token = control_auth.read_token(control_auth.token_path())
    return host, port, token


def resolve_proxy(args) -> tuple[tuple[str, int] | None, str | None, str | None]:
    """`(proxy_tcp, proxy_socket, proxy_token)` for `--proxy`/`--proxy-
    socket`, or all-`None` when neither is given — the MIDI proxy,
    docs/superpowers/specs/archive/2026-08-05-midi-proxy-design.md.

    VALIDATED BEFORE THE SHELL IS BUILT, same reason `resolve_control_tcp`
    is: a mistyped address or a missing token is worth an exit code, not a
    panel that comes up and then discovers it cannot reach the instrument.

    `--proxy` NEVER DEFAULTS THE HOST, unlike `--control-tcp`'s bind
    address — a bare port there means "listen on loopback", which has no
    sensible reading for "connect to a remote machine", so `HOST:PORT` is
    required in full.
    """
    if args.proxy and args.proxy_socket:
        raise ValueError(
            "--proxy and --proxy-socket are alternatives, not both")
    if not args.proxy and not args.proxy_socket:
        return None, None, None
    if args.no_midi or args.serial:
        raise ValueError(
            "--proxy/--proxy-socket replace local MIDI; neither combines "
            "with --no-midi or --serial")
    if args.proxy:
        if ":" not in args.proxy:
            raise ValueError(
                "--proxy needs HOST:PORT, e.g. synthpi.local:5510 — unlike "
                "--control-tcp's bind address, a bare port has no default "
                "host here")
        host, _, port = args.proxy.rpartition(":")
        if not port.isdigit():
            raise ValueError("--proxy: %r is not HOST:PORT" % args.proxy)
        token = control_auth.read_token(control_auth.token_path())
        return (host, int(port)), None, token
    return None, args.proxy_socket, None


def open_control(shell: Shell, args, tcp: tuple | None = None) -> None:
    """Bind the control socket(s), and SAY WHERE, whatever happens.

    ─── THE BANNER LINE IS A CONTRACT ───────────────────────────────────────

    `scripts/osmosectl.py` mirrors `control/paths.py`'s PREDICATE — the
    same four candidates in the same order — and deliberately does not connect
    to "the first path that has a socket on it", because that rule reaches a
    stale `$TMPDIR` socket left by an older run while the app listens on
    `/run/osmose`, silently, looking exactly like success.

    So a `--socket PATH` given here cannot be derived by the client at all,
    and this line is the only way anybody learns it. It prints
    UNCONDITIONALLY, with the path verbatim, INCLUDING when the bind fails and
    saying why — a socket that failed to open and said nothing is the one
    state neither end can diagnose.

    ─── AND THE TCP LISTENER IS FATAL WITHOUT A TOKEN ───────────────────────

    Not a warning. The failure mode of a warning is an open synthesiser: the
    line scrolls past in an `~/.xsession-errors` nobody reads and the port is
    up. `read_token` raises for a missing file, an empty one, or a mode any
    other account can read, and each refusal carries the command that fixes
    it.
    """
    server = shell.control
    if server is None:
        return
    endpoint = control_paths.resolve_socket(args.socket)
    if server.listen_unix(endpoint):
        log.info("control socket: %s — %s", endpoint.path, endpoint.why)
    else:
        # `listen_unix` has already said what Qt said. This line is the one
        # that names the path, so that "which socket failed" is answerable
        # from the banner alone.
        log.error("control socket: NOT LISTENING at %s (%s) — osmosectl will "
                  "find nothing there", endpoint.path, endpoint.why)

    if tcp is None:
        return
    host, port, token = tcp
    if server.listen_tcp(host, port, token):
        # ...AND SAY WHAT IT IS EXPOSED TO. `0.0.0.0` is a real port on a real
        # LAN carrying a token in clear, which is the owner's call (§2) and is
        # said out loud rather than assumed.
        log.info("control socket: also on tcp %s:%d, token required%s",
                 host, server.tcp_port,
                 " — REACHABLE FROM THE NETWORK" if host not in
                 ("127.0.0.1", "::1", "localhost") else " (loopback only)")
    else:
        log.error("control socket: NOT LISTENING on tcp %s:%d", host, port)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    # BEFORE anything else does any work. The parameter map is loaded a dozen
    # lines down and can fail, and its failure is the first thing that has to be
    # reportable.
    logging_setup.setup(args.log)
    if args.verbose_midi:
        logging_setup.set_verbose_midi()

    # ...and the two FAULT ROUTES, immediately after, so even a failure during
    # startup lands in the log and the ring. The Qt bridge is installed HERE
    # and never in `build_shell` — see `qtlog.py`: the test harness installs
    # its own capture handler around the shell, and `qInstallMessageHandler`
    # is last-writer-wins, so a bridge inside the shell would silently defeat
    # every "no QML complaints" assertion in the suite. This is what makes a
    # throwing QML binding — RESTORE's TypeError, from B5 to 2026-08-03 —
    # visible on the panel it happens on rather than only in a stderr nobody
    # reads.
    logging_setup.install_excepthook()
    qtlog.install()

    # BEFORE the shell, because a mistyped piece name is worth an exit code
    # rather than a panel that comes up and quietly cycles the wrong things.
    # `--no-saver` cancels both, and that is a CONTRADICTION rather than a
    # precedence: somebody who wrote both meant one of them, and picking one
    # silently is how a flag gets a reputation for not working.
    if args.no_saver and (args.saver_now or args.saver_order):
        log.critical("--no-saver cannot be combined with --saver-now or "
                     "--saver-order: the first says never screensave and the "
                     "others say how. Drop whichever you did not mean.")
        return 2
    # ...AND BEFORE ANY OF IT, the one flag that does its whole job and exits.
    # It is deliberately not something the listener does for itself: "generated
    # on first use and never regenerated silently" means somebody asked once,
    # on purpose, and a listener that quietly minted its own credential would
    # make the fatal check below unreachable and the guarantee worthless.
    if args.control_token_init:
        path = control_auth.token_path()
        control_auth.ensure_token(path)
        log.info("control token: %s — copy it to the other machine; it is "
                 "never printed on a command line and never in argv", path)
        return 0

    saver_order = None
    if args.saver_order:
        try:
            saver_order = resolve_saver_order(args.saver_order)
        except ValueError as exc:
            log.critical("%s", exc)
            return 2

    # A TCP LISTENER WITH NO TOKEN FILE IS FATAL, NOT A WARNING — §2. Resolved
    # here, before the shell, so the exit code is still a useful answer; a
    # panel that discovers this after the window is up has nowhere to say it.
    try:
        control_tcp = resolve_control_tcp(args)
    except (ValueError, control_auth.TokenError) as exc:
        log.critical("%s", exc)
        return 2

    try:
        proxy_tcp, proxy_socket, proxy_token = resolve_proxy(args)
    except (ValueError, control_auth.TokenError) as exc:
        log.critical("%s", exc)
        return 2

    try:
        param_map = loader.load(args.params, confirmed=_confirmed_from(args))
    except loader.ParamMapError as exc:
        log.critical("parameter map: %s", exc)
        return 2

    qml_dir = QML_DIR
    if not (qml_dir / "Main.qml").is_file():
        log.critical("no QML at %s — the surface needs it", qml_dir)
        return 2

    app = QGuiApplication(sys.argv[:1])

    # CTRL-C, ON A TTY. Python only checks for a pending signal between
    # bytecodes, and nothing pumps bytecodes while `app.exec()` sits blocked
    # in Qt's own C++ loop — so left alone, SIGINT is never seen and the
    # panel outlives the terminal that started it. Calling `app.quit()` from
    # the handler, rather than the raise/`SIG_DFL` pattern, goes through
    # Qt's own shutdown, so `aboutToQuit` below still fires and
    # `timers.stop`/`engine.close`/`shell.close_policies` still run — an
    # abrupt process kill would skip all three. It is safe to call from a
    # signal handler for the exact reason `arm_ring_signal` below already is:
    # this application runs a 16 ms timer that is never idle, so the
    # interpreter re-enters Python ~60 times a second and the handler runs
    # promptly rather than waiting on the next keypress or mouse move.
    #
    # `sigint_seen` IS STILL NEEDED, and it is not a leftover — MEASURED: a
    # SIGINT that lands between here and `app.exec()` below (real time; this
    # function does real work — `build_shell` alone loads the QML — not one
    # bytecode) calls `app.quit()` while NO event loop is running yet, and
    # `QCoreApplication::quit()` is documented to do nothing in that case
    # rather than queue itself for the loop that is about to start. Left
    # alone, `app.exec()` then blocks forever on a request it never saw. A
    # NEW QTimer would dodge it — spec §6.4 forbids constructing one anywhere
    # but `timers.py`, and `test_only_timers_py_constructs_a_qtimer` greps
    # for exactly that — so the flag is checked by hand, right before
    # `app.exec()`, and does the same cleanup `aboutToQuit` would have.
    import signal

    sigint_seen = False

    def _on_sigint(_signum, _frame):
        nonlocal sigint_seen
        sigint_seen = True
        log.info("Ctrl-C — shutting down")
        app.quit()

    signal.signal(signal.SIGINT, _on_sigint)

    # WHAT THE RELOADER WATCHES. The package, and `deploy/` because `session.sh`
    # and the fonts ship with it and a changed session script means the next
    # restart is a different one.
    roots = [PACKAGE_ROOT, REPO_ROOT / "deploy"]
    try:
        # `RuntimeError`, NOT `wire.proxy_transport.ProxyError` by name —
        # `qt/` may not import `osmose.wire` (`tests/test_layering.py`), and
        # `ProxyError` is a plain `RuntimeError` subclass for exactly this
        # reason: the shell can catch the base without naming the protocol
        # it is a bad connection to. Connecting is synchronous, inside
        # `build_router`, so a bad host, a refused token or an instrument
        # already held surfaces here rather than as a panel that comes up
        # and then discovers it cannot reach anything.
        shell = build_shell(param_map, no_midi=args.no_midi,
                            serial_device=args.serial, rotation=args.rotate,
                            parent=app,
                            reload_roots=roots if args.reload else None,
                            no_saver=args.no_saver, keep_cursor=args.cursor,
                            saver_now=args.saver_now, saver_order=saver_order,
                            ring_mb=args.ring_mb, proxy_tcp=proxy_tcp,
                            proxy_socket=proxy_socket, proxy_token=proxy_token,
                            matrix_fullscreen=args.full,
                            fake_wifi=args.fake_wifi)
    except RuntimeError as exc:
        log.critical("MIDI proxy: %s", exc)
        return 2
    engine, timers = shell.engine, shell.timers
    if shell.window is None:
        log.critical("QML failed to load")
        return 1

    if args.full:
        shell.window.showFullScreen()

    # NEVER LEAVE THE SCAN LOCK BEHIND: a stale one silently disables the idle
    # poll for every future run, and on the appliance "every future run" means
    # until somebody thinks to look in the home directory.
    app.aboutToQuit.connect(timers.stop)
    app.aboutToQuit.connect(engine.close)
    app.aboutToQuit.connect(shell.close_policies)

    documented = sum(1 for p in param_map.params if p.tier == "A")
    confirmed_count = sum(1 for p in param_map.params if p.confirmed)
    provisional = sum(1 for p in param_map.params if p.provisional)
    breakdown = f"{documented} documented"
    if confirmed_count:
        breakdown += f", {confirmed_count} probe-confirmed"
    if provisional:
        breakdown += f", {provisional} provisional"

    # THE DATE IS HERE AND NOWHERE ELSE. Every other line carries a time of day
    # only, so that it stays readable on a phone over ssh — and lightdm
    # truncates ~/.xsession-errors at session start, so one file is one session
    # and this one line dates the whole of it.
    log.info("osmose surface %s — PySide6 / Qt %s — started %s",
             app_version(), qVersion(),
             datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    # WHICH OpenGL WAS ASKED FOR. `osmose/qt/graphics.py` requests OpenGL ES
    # on Linux — introduced 2026-08-05 for the Qt Quick 3D screensaver pieces,
    # which could not instance on this board's desktop GL 3.1, and KEPT after
    # those pieces went (2026-09-25) because it is the configuration the panel
    # has run every day since. A line in the banner is what makes
    # `OSMOSE_GL=desktop` visible after somebody has set it and forgotten.
    log.info("graphics: requested %s", graphics.REQUESTED)
    log.info("%d parameters (%s) across %d pages",
             len(param_map.params), breakdown, len(param_map.pages))
    # THE PORT, AND WHICH INSTRUMENT IS ON IT. `describe()` carries the
    # device's firmware and hardware type beside the port name — and at THIS
    # moment it will say "firmware not yet stated", every time, because the
    # banner is printed before `timers.start()` and the identity arrives with
    # the first configuration dump about a second and a half later. That is not
    # a gap to be closed: the Osmose answers no discovery request at all, so
    # there is nothing to ask and nothing to wait for. `Engine._note_identity`
    # logs the answer when it lands, once per connection, and the line above is
    # what makes "the version is missing" distinguishable from "the version has
    # not been stated yet".
    log.info("midi: %s", "echo only (--no-midi)" if args.no_midi
             else engine.describe())
    # WHERE A DUMP WOULD GO, AND HOW TO ASK FOR ONE, said at startup rather
    # than left to be discovered — because the moment somebody wants this is
    # the moment they are least able to go and read a source file. The pid is
    # in the line for the same reason: `kill -USR1 <pid>` is then a copy.
    if engine.ring is not None:
        log.info("midi ring: %g MB of every byte in and out, both ports; "
                 "dumps to %s%s", args.ring_mb, ring_dump_dir(),
                 f" — `kill -USR1 {os.getpid()}` writes one now"
                 if arm_ring_signal(engine) else "")
    else:
        log.info("midi ring: off (--ring-mb 0) — nothing will be kept to look "
                 "at if the instrument misbehaves")
    # Said once, at startup, rather than left to be discovered on the panel.
    if args.reload:
        log.info("watching for a deploy — will re-exec once the tree is quiet")
    # SAID WHEN THE POLICY IS NOT THE DEFAULT, and only then. A panel that
    # never dims is indistinguishable from a broken one from the front, and
    # these are the two flags that make it not dim on purpose.
    if args.no_saver:
        log.info("--no-saver: the panel will not dim or screensave")
    if args.cursor:
        log.info("--cursor: the pointer is left alone")
    # SAY WHICH PIECES, RESOLVED, not the string as typed. `--saver-order 2,3`
    # and `--saver-order chladni,aurora` are the same request, and the log is
    # the only way to confirm from off the panel that the flag was understood
    # — there is no way to screenshot the running surface over ssh.
    # `random` resolves to the EMPTY order — the same state as no flag — so
    # it gets its own sentence rather than "cycling " and a blank.
    if saver_order == []:
        log.info("--saver-order random: a random draw, avoiding the last 3 "
                 "shown (the default)")
    elif saver_order is not None:
        log.info("--saver-order: cycling %s, in this order",
                 ", ".join(SAVER_PIECES[i] for i in saver_order))
    if args.saver_now:
        log.info("--saver-now: screensaving from startup — a touch wakes it")

    # THE SOCKET IS OPENED HERE, IN THE BANNER, and that is where its line
    # belongs: it is one of the four things this session is — build, ports,
    # ring, socket — and the one a person on another machine has to know
    # before they can ask anything at all.
    if args.no_control:
        log.info("control socket: off (--no-control) — nothing can drive this "
                 "panel remotely")
    else:
        open_control(shell, args, control_tcp)

    # THE WINDOW THE COMMENT ABOVE WARNED ABOUT, closed: `sigint_seen` can
    # only have been set by real work between there and here, never by
    # `app.exec()` itself, so this is the last point it is still cheap to
    # ask. Same three calls `aboutToQuit` would have made, in the same order.
    if sigint_seen:
        timers.stop()
        engine.close()
        shell.close_policies()
        return 0

    timers.start()
    if not args.fake_wifi:
        shell.wifi_service.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
