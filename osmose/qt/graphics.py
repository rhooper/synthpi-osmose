"""Which OpenGL this process asks for, and why the answer is ES.

─── THE MEASUREMENT THAT MADE THIS FILE ────────────────────────────────────

**`InstanceList` DOES NOT WORK ON THIS PI UNDER DESKTOP OpenGL, AND IT FAILS
BY DRAWING ONE OBJECT.** Measured on the board 2026-08-05, with the molecule:
the whole piece came back as a single white cylinder the size of the screen,
150 distinct colours against the Mac's 8,555. Qt Quick 3D does not refuse an
instanced `Model` whose RHI cannot instance — it draws the mesh ONCE, at the
node's own transform, in the material's base colour. There is no warning.

The cause is a version test, and both halves of it are worth knowing:

    Mesa 25.0.7 / V3D 4.2.14 gives desktop **GL 3.1** and **GLES 3.1**
    QRhi enables instancing at desktop **GL 3.3** or **GLES 3.0**

So the hardware can instance — `glDrawElementsInstanced` is core in GL 3.1 —
and Qt will not use it, because the threshold it checks for the desktop
profile is 3.3 and this board stops at 3.1. Asking for OpenGL ES instead
crosses a threshold that is two whole versions lower, on the same driver and
the same silicon.

    desktop GL 3.1   molecule  150 colours, one white cylinder
    GLES 3.0         molecule  4,232 colours, the object

**AND IT INVALIDATES A NUMBER THIS REPOSITORY ALREADY BELIEVED.**
`docs/QUICK3D_FEASIBILITY.md` reported instanced scenes at a flat 3.1 ms a
frame from 50 instances to 3,200 — "the per-frame cost stops being a function
of the patch at all" — and that measurement was taken on desktop GL, where
every one of those runs was drawing ONE cylinder. A flat line was the
signature of the fault and read as the signature of the win. `--grab` and the
cost sweep were run separately, which is exactly how the two halves missed
each other; the probe's own pixel judgement never saw an instanced frame.

─── WHAT THIS DOES, AND WHERE IT HAS TO BE CALLED ──────────────────────────

`prefer_instancing()` sets the process-wide default `QSurfaceFormat` to
OpenGL **ES 3.0** on Linux, which is the lowest version that buys instancing —
requesting 3.1 works here too and 3.0 is likelier to be honoured on a driver
that has less. On macOS it does nothing at all: Qt uses Metal there and the
surface format is not consulted.

**IT MUST RUN BEFORE THE FIRST `QGuiApplication` IN THE PROCESS**, for the
same reason `registry.py` must run before the first `QQmlEngine`: the format
is read once, when the context is created, and setting it afterwards is
accepted and ignored. So it is called AT IMPORT, and the import is what has to
be in the right place — `osmose/qt/app.py`, `tests/surface.py` and the two
scripts that build their own application all import this module above the line
that makes one.

`OSMOSE_GL=desktop` opts out, for a Linux host where an ES context cannot be
created at all.

─── STATUS, 2026-09-25: THE PIECES THIS WAS FOR ARE GONE ───────────────────

The molecule and the chain were removed on the owner's call (git history has
them), so nothing in this tree instances anything any more. The request STAYS,
deliberately: it is the configuration the panel has run every day since
2026-08-05, and dropping it would put the whole surface on a GL flavour that
has not been looked at since then. Whether desktop GL should come back is a
measurement nobody has taken — `TODO.md` carries it — and until it is taken,
"what the panel runs" is the safe answer. Nothing else here changed.
"""

import os
import sys

#: What was asked for, so a banner or a test can say. Set by
#: `prefer_instancing()`; `None` until it has run.
REQUESTED: str | None = None


def prefer_instancing() -> str:
    """Ask for a GL flavour that can draw instanced geometry. Idempotent.

    Returns what it asked for: `"gles"`, `"desktop"` (opted out) or
    `"not-applicable"` (macOS, where Metal decides and this is moot).
    """
    global REQUESTED
    if REQUESTED is not None:
        return REQUESTED
    if sys.platform == "darwin":
        REQUESTED = "not-applicable"
        return REQUESTED
    if os.environ.get("OSMOSE_GL", "").lower() == "desktop":
        REQUESTED = "desktop"
        return REQUESTED

    from PySide6.QtGui import QSurfaceFormat

    fmt = QSurfaceFormat.defaultFormat()
    fmt.setRenderableType(QSurfaceFormat.RenderableType.OpenGLES)
    # 3.0 AND NOT 3.1, deliberately. QRhi's GLES threshold for instancing is
    # 3.0, and a driver hands back the highest context compatible with what
    # was asked for — the Pi answers this request with ES 3.1 either way, and
    # asking for the minimum is what keeps this working on a board with less.
    fmt.setVersion(3, 0)
    QSurfaceFormat.setDefaultFormat(fmt)
    REQUESTED = "gles"
    return REQUESTED


# AT IMPORT, and the import site is the load-bearing part — see the module
# docstring. Importing this module below a `QGuiApplication(...)` is accepted
# silently and does nothing.
prefer_instancing()
