################################################################################
# registry.py — building the singletons and handing them to QML.
#
# One URI, `Osmose`, and everything QML can reach is registered into it here.
# There are NO context properties in the v2 surface, and that is a rule rather
# than a style: a context property is resolved by name at binding time with no
# type behind it, so a typo is `undefined` and a renamed property is silence.
# A registered singleton is a type — `Ui.faceLabl` is a warning on the console
# naming the file and the line.
#
# ─── THE MODULE IS BOTH PYTHON AND QML, AND THEY MERGE ──────────────────────
#
# `qt/qml/Osmose/qmldir` declares `module Osmose` and lists the QML components
# (`Theme`, `AppShell`, `Header`, …); this file registers the Python objects
# into the same URI. Qt 6 merges them, so one `import Osmose` brings in both —
# and, measured rather than assumed, a QML singleton INSIDE that module may
# `import Osmose` itself and read the Python ones. That self-import is what
# `Theme.qml` needs in order to bind `faceLabel: Ui.faceLabel` directly, which
# is the whole point of §8.2's deleted copy dance.
#
# The one thing that does not work is a `qmldir` entry without the `singleton`
# keyword: `Theme 1.0 Theme.qml` registers a TYPE, and `Theme.faceLabel` on a
# type is `undefined` with no warning anywhere. It looks exactly like a font
# that failed to resolve.
#
# ─── TWO QT RULES, BOTH SILENT, BOTH LEARNED THE HARD WAY ───────────────────
#
# **A QML TYPE MUST BE REGISTERED BEFORE ANY `QQmlEngine` EXISTS.** Not before
# the engine that will use it — before the FIRST one in the process, full stop.
# Register after that and the module's type resolution is quietly corrupted, and
# the error names neither the type nor the engine:
#
#     TabStrip.qml:124: Cannot assign object of type "QQuickText_QML_6" to
#     list property "data"; expected "QObject"
#
# ...pointing at a `Text` inside a Repeater delegate that has nothing whatever
# to do with it, in a file that loads perfectly on its own. `QQuickText` IS a
# `QObject`, so the message is not even true. That is why `_install_types()` runs
# at IMPORT, at the bottom of this file: `osmose.qt.app` imports this module, so
# nothing in THIS package can build an engine without having registered first.
#
# That guarantee stops at the package boundary, and one caller is already
# outside it. `scripts/render_ui.py --compare-header` builds v1's engine
# and then v2's, and v1's comes from `osmose_ui`, which has never heard of this
# file — so a lazy `from osmose.qt import app` inside the v2 branch is exactly
# late enough to break. It imports this module at the top of the file instead,
# with a comment pointing back here. Anything else that renders both surfaces
# has to do the same.
#
# **`qmlRegisterSingletonInstance` BINDS AN INSTANCE TO ONE ENGINE.** Qt says so
# itself, once, on stderr — "Singleton registered by registerSingletonInstance
# must only be accessed from one engine" — and then hands the second engine a
# null pointer, after which every binding on it reads `undefined`. The suite
# builds a surface per test, so that is not an edge case here; it is the normal
# path. And the obvious fix, calling it again for the second engine, is exactly
# the first rule being broken.
#
# `qmlRegisterSingletonType` with a CALLBACK is the multi-engine form and the
# answer to both. The types go in once, at import, before anything; the callback
# fires once per engine per singleton, during that engine's `load()`, and
# returns the instance bound to it. Ownership is forced to C++ — otherwise the
# engine takes the object and deletes it with itself, leaving the surface bound
# to a dead QObject, which does not raise. It reads as default values: the right
# layout with every number wrong.
################################################################################

from dataclasses import dataclass

from PySide6.QtQml import QQmlEngine, qmlRegisterSingletonType

from ..log import logger
from ..params.loader import ParamMap
from .keyinput import KeyInput
from .models import (
    CurrentPreset,
    Device,
    Library,
    Log,
    Looper,
    Matrix,
    NoteEcho,
    Params,
    Remote,
    Spectrogram,
    Stale,
    Stash,
    Transport,
    Ui,
    ViewState,
    Voices,
    Wifi,
    Wire,
)

#: The QML module every v2 file imports. One string, because a second spelling
#: of it is a module that resolves to nothing and a surface that does not load.
URI = "Osmose"
MAJOR, MINOR = 1, 0

log = logger("ui")


@dataclass
class Singletons:
    """Every object QML can reach, held so Python outlives the QML engine.

    A dataclass rather than five locals, for the reason `Shell` is one: these
    are what a test drives the surface through — `ViewState.page`,
    `Device.set_syncing`, `Stale.set_facets` — and a test that assembles its own
    approximation of them is a test that goes on passing after the real
    composition root has changed.
    """

    ui: Ui
    view: ViewState
    params: Params
    device: Device
    transport: Transport
    stale: Stale
    current: CurrentPreset
    library: Library
    matrix: Matrix
    voices: Voices
    log: Log
    wire: Wire
    spectrogram: Spectrogram
    note_echo: NoteEcho
    stash: Stash
    remote: Remote
    looper: Looper
    wifi: Wifi
    keyinput: KeyInput

    def as_dict(self) -> dict[str, object]:
        """QML name → instance."""
        return {"Ui": self.ui, "ViewState": self.view, "Params": self.params,
                "Device": self.device, "Transport": self.transport,
                "Stale": self.stale, "CurrentPreset": self.current,
                "Library": self.library, "Matrix": self.matrix,
                "Voices": self.voices, "Log": self.log,
                "Wire": self.wire, "Spectrogram": self.spectrogram,
                "NoteEcho": self.note_echo,
                "Stash": self.stash,
                "Remote": self.remote, "Looper": self.looper,
                "Wifi": self.wifi, "KeyInput": self.keyinput}


def build(param_map: ParamMap, *, face_label: str, face_value: str,
          face_narrow: str = "", rotation: int = 0,
          cursor_managed: bool = True, parent=None) -> Singletons:
    """Construct every singleton. No Qt engine and no instrument required.

    `ViewState` is handed `Params.page_ids` rather than reading the map itself,
    so "what pages exist" is answered in one place. A tab the strip can draw and
    a destination `go()` refuses are otherwise two lists that drift.

    `cursor_managed` is `--cursor`'s negation — see `Ui.cursorManaged` for why
    QML needs to be told this as well as `build_shell` skipping `CursorPolicy`.
    """
    params = Params(param_map, parent=parent)
    return Singletons(
        ui=Ui(face_label, face_value, rotation=rotation,
              face_narrow=face_narrow, cursor_managed=cursor_managed,
              parent=parent),
        view=ViewState(params.page_ids, parent=parent),
        params=params,
        device=Device(parent=parent),
        transport=Transport(parent=parent),
        stale=Stale(parent=parent),
        current=CurrentPreset(parent=parent),
        library=Library(parent=parent),
        matrix=Matrix(parent=parent),
        voices=Voices(parent=parent),
        log=Log(parent=parent),
        wire=Wire(parent=parent),
        spectrogram=Spectrogram(parent=parent),
        note_echo=NoteEcho(parent=parent),
        stash=Stash(parent=parent),
        remote=Remote(parent=parent),
        looper=Looper(parent=parent),
        wifi=Wifi(parent=parent),
        keyinput=KeyInput(parent=parent),
    )


# ── Which models each engine gets ─────────────────────────────────────────────
# Keyed by `id()` and dropped when the engine is destroyed. A strong key would
# keep every engine the suite has ever built alive, and a weak one is a race
# between the Python wrapper and the C++ object it stands for.

_BOUND: dict[int, Singletons] = {}

#: Every name QML can resolve, and the Python type behind it. One tuple, so
#: that adding a model is one edit and `test_models.py` can assert this list
#: against `Singletons`' own fields — a model added to the dataclass and
#: forgotten here is a name QML cannot resolve.
REGISTERED = (("Ui", Ui), ("ViewState", ViewState), ("Params", Params),
              ("Device", Device), ("Transport", Transport), ("Stale", Stale),
              ("CurrentPreset", CurrentPreset), ("Library", Library),
              ("Matrix", Matrix), ("Voices", Voices), ("Log", Log),
              ("Wire", Wire), ("Spectrogram", Spectrogram),
              ("NoteEcho", NoteEcho),
              ("Stash", Stash), ("Remote", Remote),
              ("Looper", Looper), ("Wifi", Wifi),
              ("KeyInput", KeyInput))


def attach(engine: QQmlEngine, singletons: Singletons) -> None:
    """Bind these models to this engine. Call BEFORE the engine loads anything.

    Pure bookkeeping — it touches no Qt registry, because by the time any engine
    exists it is far too late to. The callback below fires during `load()`, so
    an engine nothing was attached to resolves every singleton to nothing, which
    QML reports as `Unable to assign [undefined]` one line per binding and never
    as a missing model. Hence the loud lookup failure.

    The binding is dropped when the engine is destroyed. Keyed by `id()`: a
    strong key would keep every engine the suite ever built alive, and a weak
    one is a race between the Python wrapper and the C++ object it stands for.
    """
    key = id(engine)
    _BOUND[key] = singletons
    engine.destroyed.connect(lambda *_: _BOUND.pop(key, None))


def _factory(name: str):
    """The per-engine resolver Qt calls once, on first use of `name`."""

    def make(engine, *_unused):
        # `*_unused` because this API carries a second script-engine argument in
        # other bindings of it; PySide6 passes one.
        singletons = _BOUND.get(id(engine))
        if singletons is None:
            log.error("QML asked this engine for %s and nothing was attached to "
                      "it — every binding on it will read as undefined. "
                      "registry.attach() must run before engine.load().", name)
            return None
        instance = singletons.as_dict()[name]
        # WITHOUT THIS THE ENGINE TAKES THE OBJECT and deletes it with itself,
        # leaving Python holding a reference to a destroyed QObject.
        QQmlEngine.setObjectOwnership(instance, QQmlEngine.CppOwnership)
        return instance

    return make


def _install_types() -> None:
    """Give Qt the five names. AT IMPORT, before any engine can exist.

    Called once, from the bottom of this module. It is deliberately not lazy and
    deliberately not guarded by a flag that something could reset: the whole
    failure this avoids is a registration that arrives too late, and "too late"
    means "after the first QQmlEngine anywhere in the process".
    """
    for name, python_type in REGISTERED:
        qmlRegisterSingletonType(python_type, URI, MAJOR, MINOR, name,
                                 _factory(name))


_install_types()
