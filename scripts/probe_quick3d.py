#!/usr/bin/env python3
"""Does Qt Quick 3D exist, run and cost anything on THIS board?

NO MIDI. Opens no wire, sends nothing, touches no instrument. What it opens
is a WINDOW, on whatever display it is pointed at, because the only honest
answer to "does a 3D scene graph run on the V3D" is a rendered frame.

STATUS 2026-09-25: the pieces this probe was written for — the molecule and
the chain — were removed, and `PySide6-Addons` left `requirements.txt` with
them. This probe still answers its own question; install the wheel by hand
first (`pip install PySide6-Addons`, ~170 MB on the Pi) and expect question 1
to say no until you do.

Three questions, in the order they gate each other:

  1. IS IT INSTALLED — `PySide6.QtQuick3D` (the Python module, from
     PySide6-Addons) and the `QtQuick3D` QML module beside it. Reported
     even when the answer is no, with the paths that were looked at.
  2. DOES IT DRAW — a `View3D` with real meshes, lights and materials, put
     on screen and then GRABBED. A window that maps and stays black is
     indistinguishable from a window that drew nothing, so the verdict is
     read off the PIXELS: distinct colours, and the fraction that are not
     the background.
  3. WHAT DOES IT COST — **not the frame interval**, which is the panel and
     not the scene: Qt paces itself to 60 Hz whatever it is drawing, and
     `vblank_mode=0` does not free it (measured, 2026-08-05, 16.00 ms mean
     under both render loops with Mesa's vsync off). What this reports
     instead is CPU MILLISECONDS PER FRAME across all threads, and
     `--atoms` is the GPU lever: sweep the load until the interval leaves
     16.7 ms and the headroom is the answer.

     Qt 6.11's threaded loop emits no `sync=/render=/swap=` summary in
     `qt.scenegraph.time.renderloop` at all, so the three-part figure in
     `MoleculeSaver.qml` (removed 2026-09-25; git history) cannot be reproduced here and must not be compared
     with anything this prints.

`--rotate 270` is the one that matters here and is NOT decoration: the whole
surface is turned by a `rotation:` on one Item (`Main.qml`), so a `View3D`
in this tree is always inside a rotated parent. Offscreen is Qt Quick 3D's
default render mode and composites through a texture, which is what SHOULD
survive the turn — `--rotate` is how that stops being a hypothesis.

Usage:

    # on the Pi, against the running X display — see the header of
    # docs/QUICK3D_FEASIBILITY.md for the DISPLAY/XAUTHORITY incantation
    python3 scripts/probe_quick3d.py --report-only
    python3 scripts/probe_quick3d.py --frames 300 --rotate 270
    python3 scripts/probe_quick3d.py --frames 300 --grab /tmp/q3d.png

    # WHAT A FRAME COSTS — the CPU line, and the load at which 60 Hz breaks
    python3 scripts/probe_quick3d.py --frames 300 --atoms 25
    python3 scripts/probe_quick3d.py --frames 300 --atoms 25 --flat
    for n in 25 100 400 800; do ... --atoms $n; done   # the headroom sweep

`--flat` draws the same number of moving Rectangles with no 3D at all and
does not even `import QtQuick3D`, which is the control every "3D costs N ms"
claim needs. **Vsync-locked, both read ~16.6 ms whatever they cost** — that
is the panel talking, not the scene, so the comparison is on the CPU line
and on where each one falls off 60 Hz.
"""

import argparse
import colorsys
import importlib.util
import math
import os
import re
import resource
import statistics
import sys
import threading
import time
from pathlib import Path

# ── 1. IS IT INSTALLED ────────────────────────────────────────────────────
#
# Asked BEFORE anything imports QtGui, so a machine with no Addons gets a
# sentence rather than an ImportError traceback out of the middle of a
# window being built.


def _pyside_root() -> Path | None:
    spec = importlib.util.find_spec("PySide6")
    if spec is None or spec.origin is None:
        return None
    return Path(spec.origin).parent


def survey() -> dict:
    """What is on this machine, without importing any of it."""
    root = _pyside_root()
    out: dict = {"pyside6": str(root) if root else None}
    if root is None:
        return out
    out["python_module"] = bool(list(root.glob("QtQuick3D.abi3.so"))
                                or list(root.glob("QtQuick3D*.pyd"))
                                or list(root.glob("QtQuick3D.so")))
    qml = root / "Qt" / "qml"
    out["qml_path"] = str(qml)
    out["qml_module"] = (qml / "QtQuick3D" / "qmldir").is_file()
    libdir = root / "Qt" / "lib"
    out["libs"] = sorted(p.name for p in libdir.glob("*Quick3D*")) \
        if libdir.is_dir() else []
    # macOS ships frameworks rather than a flat lib directory.
    if not out["libs"]:
        fw = root / "Qt" / "lib"
        out["libs"] = sorted(p.name for p in fw.glob("*Quick3D*.framework")) \
            if fw.is_dir() else []
    return out


# ── THE SCENES ────────────────────────────────────────────────────────────
#
# Both are written inline rather than as files under `osmose/qt/qml/`,
# because this is a probe of the RUNTIME and must be able to run against a
# tree that has no 3D in it at all — which is the state it was written to
# report on.
#
# The 3D one is deliberately shaped like the molecule: a small cloud of
# spheres at fixed identity positions, cylinders between them, one directional
# light and one point light, all under a slow tumble. Anything simpler
# (a single cube) proves the plugin loads and says nothing about what the
# piece would actually ask of the board.

IMPORTS_3D = "import QtQuick\nimport QtQuick3D\n"
IMPORTS_FLAT = "import QtQuick\n"

# THE IMPORTS ARE HOISTED OUT OF THE SCENES ON PURPOSE. Each scene is
# inlined into a `Component` in the wrapper below, and QML takes imports at
# the top of a FILE and nowhere else — an `import` inside a component body
# parses as a binding and the error names the token, not the cause. Keeping
# them apart also lets the flat control be built with no `import QtQuick3D`
# in the file at all, so the plugin is never loaded on the run that is
# supposed to be its baseline.

SCENE_3D = """
Item {
    id: root
    property int atoms: %(atoms)d
    property real t: 0
    NumberAnimation on t {
        from: 0; to: 1000; duration: 1000000
        loops: Animation.Infinite; running: true
    }

    View3D {
        anchors.fill: parent
        // OFFSCREEN IS THE DEFAULT AND IS THE ONE THAT SURVIVES A ROTATED
        // PARENT: the 3D scene lands in a texture which the 2D scene graph
        // then draws as an ordinary textured quad, so every 2D transform
        // above it applies exactly as it does to a Rectangle. Inline shares
        // the window's own framebuffer and its depth buffer, which is what
        // a turn would have to fight.
        renderMode: View3D.Offscreen

        environment: SceneEnvironment {
            clearColor: "#0E1013"
            backgroundMode: SceneEnvironment.Color
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.Medium
        }

        PerspectiveCamera {
            position: Qt.vector3d(0, 0, 420)
            clipNear: 1; clipFar: 4000
        }

        DirectionalLight {
            eulerRotation: Qt.vector3d(-30, -35, 0)
            brightness: 1.4
            color: "#FFFFFF"
        }
        PointLight {
            position: Qt.vector3d(220, 220, 260)
            brightness: 12
            color: "#FFF3E0"
        }

        Node {
            eulerRotation.y: root.t * 12
            eulerRotation.x: 18 * Math.sin(root.t * 0.13)

            Repeater3D {
                model: root.atoms
                Model {
                    required property int index
                    readonly property real u: 1 - 2 * (index + 0.5) / root.atoms
                    readonly property real r: Math.sqrt(Math.max(0, 1 - u * u))
                    readonly property real a: index * 2.39996323
                    source: "#Sphere"
                    position: Qt.vector3d(150 * r * Math.cos(a),
                                          150 * u,
                                          150 * r * Math.sin(a))
                    scale: Qt.vector3d(0.28, 0.28, 0.28)
                    materials: PrincipledMaterial {
                        baseColor: Qt.hsva((index %% 12) / 12, 0.55, 0.9, 1)
                        metalness: 0.1
                        roughness: 0.35
                    }
                }
            }
            Repeater3D {
                model: root.atoms
                Model {
                    required property int index
                    readonly property real u: 1 - 2 * (index + 0.5) / root.atoms
                    readonly property real r: Math.sqrt(Math.max(0, 1 - u * u))
                    readonly property real a: index * 2.39996323
                    source: "#Cylinder"
                    position: Qt.vector3d(75 * r * Math.cos(a),
                                          75 * u,
                                          75 * r * Math.sin(a))
                    scale: Qt.vector3d(0.03, 0.75, 0.03)
                    eulerRotation: Qt.vector3d(0, 0, 90 * u)
                    materials: PrincipledMaterial {
                        baseColor: "#8899AA"
                        roughness: 0.6
                    }
                }
            }
        }
    }
}
"""

# ── THE SAME SCENE AS ONE DRAW CALL ───────────────────────────────────────
#
# Two `Model`s carrying an `InstanceList` instead of 2N `Model`s. The
# geometry, the lighting and the tumble are identical; what changes is how
# many objects Qt has to walk, cull, sort and issue per frame. The plain
# scene above turned out to be CPU-bound in exactly that walk — 400 atoms is
# 800 Models at 60.27 ms of CPU a frame, 99.2% of one core — so this is the
# measurement that says whether the ceiling is Qt Quick 3D or the way it was
# asked.
#
# The entries are GENERATED as text rather than built by a `Repeater`,
# because `InstanceList.instances` is a plain object list and there is no
# `Repeater` for it. That is also honest about what the piece would have to
# do: an instanced cloud is rebuilt when the patch changes and is a fixed
# cost per frame thereafter, which is the same shape as the existing
# `rebuild()` / `project()` split.

SCENE_INSTANCED = """
Item {
    id: root
    property int atoms: %(atoms)d
    property real t: 0
    NumberAnimation on t {
        from: 0; to: 1000; duration: 1000000
        loops: Animation.Infinite; running: true
    }

    View3D {
        anchors.fill: parent
        renderMode: View3D.Offscreen
        environment: SceneEnvironment {
            clearColor: "#0E1013"
            backgroundMode: SceneEnvironment.Color
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.Medium
        }
        PerspectiveCamera { position: Qt.vector3d(0, 0, 420)
                            clipNear: 1; clipFar: 4000 }
        DirectionalLight { eulerRotation: Qt.vector3d(-30, -35, 0)
                           brightness: 1.4; color: "#FFFFFF" }
        PointLight { position: Qt.vector3d(220, 220, 260)
                     brightness: 12; color: "#FFF3E0" }

        InstanceList {
            id: balls
            instances: [
%(spheres)s
            ]
        }
        InstanceList {
            id: sticks
            instances: [
%(cylinders)s
            ]
        }

        Node {
            eulerRotation.y: root.t * 12
            eulerRotation.x: 18 * Math.sin(root.t * 0.13)
            Model {
                source: "#Sphere"; instancing: balls
                materials: PrincipledMaterial {
                    baseColor: "#FFFFFF"; metalness: 0.1; roughness: 0.35
                }
            }
            Model {
                source: "#Cylinder"; instancing: sticks
                materials: PrincipledMaterial {
                    baseColor: "#8899AA"; roughness: 0.6
                }
            }
        }
    }
}
"""

SCENE_FLAT = """
Item {
    id: root
    property int atoms: %(atoms)d
    property real t: 0
    NumberAnimation on t {
        from: 0; to: 1000; duration: 1000000
        loops: Animation.Infinite; running: true
    }
    Rectangle { anchors.fill: parent; color: "#0E1013" }
    Item {
        anchors.centerIn: parent
        Repeater {
            model: root.atoms
            Rectangle {
                required property int index
                readonly property real u: 1 - 2 * (index + 0.5) / root.atoms
                readonly property real r: Math.sqrt(Math.max(0, 1 - u * u))
                readonly property real a: index * 2.39996323 + root.t * 0.2
                width: 22; height: 22; radius: 11
                x: 150 * r * Math.cos(a) - 11
                y: 150 * u - 11
                color: Qt.hsva((index %% 12) / 12, 0.55, 0.9, 1)
            }
        }
    }
}
"""

# ── 3. WHAT DOES IT COST ──────────────────────────────────────────────────
#
# THE FRAME INTERVAL IS THE MEASUREMENT, AND IT ONLY MEANS ANYTHING WITH
# VSYNC DEFEATED. Locked to the panel every scene on this board reads 16.6
# ms whatever it costs, which is exactly how "the GPU is idle 80% of every
# frame" was established for the 2D pieces and exactly why that figure
# cannot be compared with a 3D one taken the same way. Run this under
# `vblank_mode=0` — Mesa's own switch, honoured by the V3D driver — and the
# interval becomes the cost, directly, with no parsing.
#
# Qt's `qt.scenegraph.time.renderloop` records are collected too, because
# `blockedForSync` says how much of the GUI thread's frame was spent WAITING
# and is the closest thing to a work/idle split this loop reports. On Qt
# 6.11's threaded loop there is no `sync=/render=/swap=` summary line in
# this category at all — the three-part figure quoted in `MoleculeSaver.qml`
# came off a different Qt and MUST NOT be compared with what this prints.

_PREPARED = re.compile(
    r"polish=(\d+) ms, lock=(\d+) ms, blockedForSync=(\d+) ms, "
    r"animations=(\d+) ms")

_prepared: list[tuple[int, int, int, int]] = []
_renderloop = 0
_complaints: list[str] = []


def _handler(mode, context, message):
    # `mode` and `context` are Qt's own signature and are unread here; the
    # message is the whole payload. THIS RUNS ON THE RENDER THREAD several
    # times a frame, so it does the least it can and prints NOTHING for a
    # record it recognises — a `print` per record was three thousand writes
    # to stderr in a 300-frame run and buried every real complaint in them.
    global _renderloop
    m = _PREPARED.search(message)
    if m:
        _prepared.append(tuple(int(g) for g in m.groups()))
        return
    if "syncAndRender" in message or "polishAndSync" in message:
        _renderloop += 1
        return
    text = message.strip()
    if text:
        _complaints.append(text)
        print("    qt: " + text, file=sys.stderr)


def _entries(n: int, kind: str) -> str:
    """The instance table, in QML, at the same Fibonacci positions.

    Written out rather than looped because `InstanceList.instances` takes a
    plain object list and there is no `Repeater` for one. Colours come from
    the entry rather than from the material, which is what keeps an
    instanced cloud able to say the thing the molecule says: a hue per
    connection kind.
    """
    out = []
    for i in range(n):
        u = 1 - 2 * (i + 0.5) / n
        r = max(0.0, 1 - u * u) ** 0.5
        a = i * 2.39996323
        x, z = 150 * r * math.cos(a), 150 * r * math.sin(a)
        y = 150 * u
        rgb = colorsys.hsv_to_rgb((i % 12) / 12, 0.55, 0.9)
        col = "#{:02X}{:02X}{:02X}".format(*(int(c * 255) for c in rgb))
        if kind == "sphere":
            out.append(f'                InstanceListEntry {{ '
                       f'position: Qt.vector3d({x:.2f}, {y:.2f}, {z:.2f}); '
                       f'scale: Qt.vector3d(0.28, 0.28, 0.28); '
                       f'color: "{col}" }}')
        else:
            out.append(f'                InstanceListEntry {{ '
                       f'position: Qt.vector3d({x / 2:.2f}, {y / 2:.2f}, '
                       f'{z / 2:.2f}); '
                       f'scale: Qt.vector3d(0.03, 0.75, 0.03); '
                       f'eulerRotation: Qt.vector3d(0, 0, {90 * u:.2f}); '
                       f'color: "#8899AA" }}')
    return ",\n".join(out)


def _stats(name: str, xs: list[float]) -> str:
    if not xs:
        return f"    {name:<8} no samples"
    xs = sorted(xs)
    return (f"    {name:<8} mean {statistics.fmean(xs):6.2f}  "
            f"median {statistics.median(xs):6.2f}  "
            f"p95 {xs[int(0.95 * (len(xs) - 1))]:6.2f}  "
            f"max {xs[-1]:6.2f}")


def _board() -> dict:
    """`vcgencmd` if this is a Pi, silence if it is not.

    THE CLOCK AND THE THROTTLE FLAG GO WITH EVERY PI NUMBER. The figures
    this repository used to quote were taken on a board pinned at 600 MHz
    by an under-voltage nobody had diagnosed, so a render time with no
    `throttled=` beside it cannot be compared with anything.
    """
    import shutil
    import subprocess
    if not shutil.which("vcgencmd"):
        return {}
    out = {}
    for key, arg in (("throttled", "get_throttled"),
                     ("arm_hz", "measure_clock arm"),
                     ("temp", "measure_temp")):
        try:
            r = subprocess.run(["vcgencmd", *arg.split()], check=False,
                               capture_output=True, text=True, timeout=5)
            out[key] = r.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--frames", type=int, default=300,
                    help="frames to time before quitting (default 300)")
    ap.add_argument("--warmup", type=int, default=60,
                    help="frames discarded first (default 60) — the first "
                         "frames build pipelines and are not steady state")
    ap.add_argument("--atoms", type=int, default=25,
                    help="how many spheres (default 25, a typical patch)")
    ap.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=0,
                    help="turn the surface, as Main.qml does on the panel")
    ap.add_argument("--flat", action="store_true",
                    help="the 2D control scene — no QtQuick3D at all")
    ap.add_argument("--instanced", action="store_true",
                    help="the same 3D scene as TWO Models carrying "
                         "InstanceLists, instead of 2N Models")
    ap.add_argument("--grab", metavar="PNG",
                    help="write the last frame here and judge its pixels")
    ap.add_argument("--report-only", action="store_true",
                    help="answer question 1 and stop — opens no window")
    ap.add_argument("--qt-timing", action="store_true",
                    help="turn on qt.scenegraph.time.renderloop. PUTS PYTHON "
                         "ON THE RENDER THREAD — see the note at the handler")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=400)
    args = ap.parse_args()

    have = survey()
    print("QtQuick3D on this machine")
    print(f"    PySide6        {have.get('pyside6')}")
    print(f"    python module  {have.get('python_module')}")
    print(f"    QML module     {have.get('qml_module')}  "
          f"({have.get('qml_path')})")
    print(f"    libraries      {len(have.get('libs') or [])}")
    board = _board()
    if board:
        print("    board          " + "  ".join(
            f"{k}={v}" for k, v in board.items()))
    if args.report_only:
        return 0 if (have.get("qml_module") or args.flat) else 1
    if not args.flat and not have.get("qml_module"):
        print("\nNO QtQuick3D QML MODULE — nothing to measure. "
              "PySide6-Addons is what carries it.", file=sys.stderr)
        return 1

    # ── THE GRAB NEEDS THE SINGLE-THREADED LOOP, AND IT IS NOT OPTIONAL ──
    #
    # `QQuickWindow.grabWindow()` blocks the GUI thread on the render thread
    # AND HOLDS THE GIL WHILE IT DOES, so under the threaded render loop the
    # process wedges with every Python thread frozen — a watchdog thread
    # cannot even fire, because firing needs the GIL the blocked call is
    # sitting on. Measured twice, 2026-08-05, at 150 s of a probe that was
    # neither running nor finished.
    #
    # So the pixel question and the cost question are asked in SEPARATE
    # RUNS: `--grab` forces the basic loop, and the timing runs (no grab)
    # keep the threaded one the panel itself uses. Reported rather than
    # silent, because a frame time taken under `basic` is not the app's.
    if args.grab:
        os.environ.setdefault("QSG_RENDER_LOOP", "basic")

    from PySide6.QtCore import QLoggingCategory, QTimer, qInstallMessageHandler
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickView, QQuickWindow

    # BEFORE THE QGuiApplication BELOW, AND THIS IS THE FIX FOR THIS PROBE'S
    # OWN WRONG ANSWER. `--instanced` reported a flat 3.1 ms a frame from 50
    # instances to 3,200 on 2026-08-05, and every one of those runs was
    # drawing ONE cylinder: QRhi will not instance on desktop GL below 3.3 and
    # this board's desktop GL is 3.1, so Qt Quick 3D quietly drew the mesh
    # once at the node transform. A flat line was the signature of the fault
    # and read as the signature of the win. `osmose/qt/graphics.py` asks for
    # OpenGL ES, where the same driver instances happily — and `--grab` is
    # what tells the two apart, which is why the pixel question and the cost
    # question have to be asked of the SAME configuration.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from osmose.qt import graphics as _graphics  # noqa: F401

    qInstallMessageHandler(_handler)
    # OFF BY DEFAULT, AND THAT IS A SAFETY DECISION RATHER THAN A TIDINESS
    # ONE. A Qt message handler runs on WHICHEVER THREAD LOGGED, so turning
    # this category on puts a Python call on the render thread three times a
    # frame — the exact arrangement that wedged this probe three times. It
    # earns its place only when somebody is reading the records.
    if args.qt_timing:
        QLoggingCategory.setFilterRules("qt.scenegraph.time.renderloop=true")

    app = QGuiApplication(sys.argv[:1])

    view = QQuickView()
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    turned = args.rotate in (90, 270)
    view.resize(args.height if turned else args.width,
                args.width if turned else args.height)

    if args.instanced:
        src = SCENE_INSTANCED % {"atoms": args.atoms,
                                 "spheres": _entries(args.atoms, "sphere"),
                                 "cylinders": _entries(args.atoms, "cylinder")}
    else:
        src = (SCENE_FLAT if args.flat else SCENE_3D) % {"atoms": args.atoms}
    # The turn goes on a wrapper, exactly as `Main.qml` puts it on one Item
    # above `AppShell` — so what is measured is a View3D inside a rotated
    # parent and not a View3D that happens to fill a window.
    wrapper = f"""
{IMPORTS_FLAT if args.flat else IMPORTS_3D}
Item {{
    anchors.fill: parent
    Item {{
        id: surface
        width: {args.width}; height: {args.height}
        anchors.centerIn: parent
        rotation: {args.rotate}
        Loader {{ anchors.fill: parent; sourceComponent: piece }}
        // WHERE THE TOP-LEFT OF THE SURFACE ENDED UP. A tumbling ball of
        // spheres is very nearly symmetric, so a grab of it says the scene
        // DREW and says nothing at all about whether the turn was applied
        // — two claims that look identical in one dark image. This 120x10
        // bar sits at surface (0,0) and is asymmetric in both axes, so its
        // position and its long axis in the grab are what the rotation
        // claim actually rests on.
        Rectangle {{ x: 0; y: 0; width: 120; height: 10; color: "#FF4081" }}
    }}
    Component {{ id: piece
{src}
    }}
}}
"""
    # A QQuickView takes a URL and nothing else, so the scene goes through a
    # file. Its own engine is the only one in the process — a second
    # QQmlEngine holding a copy of the same component would register types
    # twice and measure a scene nobody is looking at.
    tmp = Path(os.environ.get("TMPDIR", "/tmp")) / "probe_quick3d_scene.qml"
    tmp.write_text(wrapper)
    view.setSource(tmp.resolve().as_uri())
    if view.status() == QQuickView.Error:
        for e in view.errors():
            print("    QML: " + e.toString(), file=sys.stderr)
        return 2

    intervals: list[float] = []
    state = {"n": 0, "last": 0.0, "cpu0": 0.0, "t0": 0.0}
    grabbed: dict = {}

    def cpu_s() -> float:
        r = resource.getrusage(resource.RUSAGE_SELF)
        return r.ru_utime + r.ru_stime

    # ── THE HOOK IS `afterAnimating`, WHICH IS THE GUI THREAD ────────────
    #
    # `frameSwapped` is emitted on the RENDER thread under the threaded
    # render loop, and a Python slot connected to it with no receiver object
    # is called there, directly. Three separate hangs came out of that on
    # 2026-08-05 and every one parked in `futex_do_wait` with frames counted
    # and no output: `app.quit()` from the render thread, `grabWindow()`
    # from the GUI thread while the render thread waited for the GIL, and
    # finally the 3D scene alone — the flat control survived the same
    # arrangement, so the extra render pass a `View3D` costs is enough to
    # turn contention into a wedge.
    #
    # NONE OF THAT IS A FACT ABOUT QT QUICK 3D. It is a fact about putting
    # Python on the render thread, which this probe did and the app does
    # not. `afterAnimating` is emitted once a frame on the GUI thread, so
    # the count is the same and nothing in the loop ever waits on the
    # interpreter.
    def swapped():
        now = time.perf_counter()
        state["n"] += 1
        if state["last"] and state["n"] > args.warmup:
            intervals.append((now - state["last"]) * 1000.0)
        state["last"] = now
        if state["n"] == args.warmup:
            _prepared.clear()        # steady state starts here
            intervals.clear()
            state["cpu0"] = cpu_s()
            state["t0"] = now

    view.afterAnimating.connect(swapped)
    view.show()

    # ...so the DECISION is taken here instead, on the GUI thread, which is
    # also the only thread allowed to grab a window.
    deadline = time.perf_counter() + 20 + args.frames * 0.05

    def poll():
        done = state["n"] >= args.warmup + args.frames
        if not (done or time.perf_counter() > deadline):
            return
        try:
            view.afterAnimating.disconnect(swapped)
        except (RuntimeError, TypeError):
            pass
        if args.grab and "img" not in grabbed:
            grabbed["img"] = view.grabWindow()
        app.quit()

    watch = QTimer()
    watch.setInterval(100)
    watch.timeout.connect(poll)
    watch.start()

    # A PROBE THAT HANGS ANSWERS NOTHING, and a Qt deadline cannot rescue a
    # deadlocked Qt. This one is outside Qt entirely: a daemon thread that
    # takes the process down and says so. Both hangs this script has had
    # were Python-on-the-render-thread against the GUI thread's GIL, which
    # no QTimer can interrupt.
    def watchdog():
        while time.perf_counter() < deadline + 30:
            time.sleep(1)
        print("\nWATCHDOG — the process was still alive 30 s past its own "
              f"deadline with {state['n']} frames counted. Deadlocked.",
              file=sys.stderr)
        sys.stderr.flush()
        os._exit(5)

    threading.Thread(target=watchdog, daemon=True).start()
    app.exec()

    label = ("FLAT 2D control" if args.flat
             else "QtQuick3D INSTANCED" if args.instanced else "QtQuick3D")
    print(f"\n{label} — "
          f"{state['n']} frames presented, rotate {args.rotate}, "
          f"{args.atoms} atoms")
    print("    render loop    "
          + os.environ.get("QSG_RENDER_LOOP", "threaded (Qt's default here)"))
    vb = os.environ.get("vblank_mode")
    print(f"    vblank_mode    {vb!r}"
          + ("  — VSYNC DEFEATED, the interval IS the cost"
             if vb == "0" else
             "  — vsync-locked, the interval is the PANEL and not the cost"))
    if not state["n"]:
        print("    NOTHING WAS PRESENTED. No frameSwapped at all — the "
              "window never composited.", file=sys.stderr)
        return 3

    print(_stats("interval", intervals))
    # CPU PER FRAME, ALL THREADS, WALL-CLOCKED. Qt paces itself to the
    # panel's 60 Hz whatever the scene costs — `vblank_mode=0` does NOT free
    # it, measured — so the frame INTERVAL cannot say what a frame costs on
    # this board. What CAN is how much CPU the process burns to produce one,
    # and what fraction of a 16.67 ms budget that is. It is silent about the
    # GPU, which is what `--atoms` is for: sweep the load until the interval
    # leaves 16.7 ms and the headroom is the answer.
    if state["cpu0"] and intervals:
        cpu = cpu_s() - state["cpu0"]
        wall = time.perf_counter() - state["t0"]
        n = len(intervals)
        print(f"    cpu            {cpu * 1000 / n:6.2f} ms/frame across all "
              f"threads  ({100 * cpu / wall:5.1f}% of one core, "
              f"{n} frames in {wall:.1f} s)")
    if _prepared:
        print(_stats("polish", [f[0] for f in _prepared]))
        print(_stats("blocked", [f[2] for f in _prepared]))
    print(f"    renderloop     {_renderloop} records")

    if args.grab:
        img = grabbed.get("img")
        if img is None or img.isNull():
            print("    GRAB FAILED — nothing to judge.", file=sys.stderr)
            return 4
        img.save(args.grab)
        # THE PIXELS ARE THE VERDICT. A window that mapped and drew nothing
        # is a uniform image; anything with geometry and a light in it is
        # not. Sampled rather than exhaustive — a 400x1280 grab is half a
        # million reads and the answer does not need all of them.
        seen = set()
        w, h = img.width(), img.height()
        for y in range(0, h, 3):
            for x in range(0, w, 3):
                seen.add(img.pixel(x, y))
        print(f"    grab           {w}x{h} -> {args.grab}, "
              f"{len(seen)} distinct colours in the sample")
        if len(seen) < 8:
            print("    THE FRAME IS ESSENTIALLY UNIFORM — it drew nothing.",
                  file=sys.stderr)
            return 4

    print(f"    graphics api   {QQuickWindow.graphicsApi()}")
    after = _board()
    if after:
        print("    board after    " + "  ".join(
            f"{k}={v}" for k, v in after.items()))
    if _complaints:
        print(f"    {len(_complaints)} Qt complaint(s) — see stderr above")
    return 0


if __name__ == "__main__":
    sys.exit(main())
