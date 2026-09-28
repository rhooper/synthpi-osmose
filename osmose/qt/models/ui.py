################################################################################
# ui.py — the runtime facts QML cannot work out for itself.
#
# The font families that actually exist on THIS machine, how far the surface is
# turned, what build this is, and the three animation durations. Everything here
# is decided by the host rather than by the design, which is exactly why it is a
# singleton and not a constant in `Theme.qml`.
#
# ─── WHY A SINGLETON, AND NOT A COPY ──────────────────────────────────────────
#
# `Theme.qml` does `import Osmose` and binds `faceLabel: Ui.faceLabel` directly
# — no copy, no `Component.onCompleted` handler, no window in which the value
# is wrong. That is also what makes `freezeAnimations()` — which `render_ui.py`
# calls so a screenshot never catches a half-finished transition — actually
# propagate: it travels through the same ordinary bindings, so nothing can be
# caught mid-copy.
#
# ─── FONTS ARE LAYOUT ────────────────────────────────────────────────────────
#
# Every width budget on this surface was measured against a CONDENSED face.
# Without one the panel comes up overlapping and elided with no error anywhere,
# so `faceLabel` is not cosmetic. QML's `font` value type exposes `family` — one
# string, not a CSS-style fallback stack — so the winner has to be picked here,
# against what is installed, and handed over. See `qt/config.py`.
################################################################################

from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from ...version import short as short_version

#: Rotations the surface knows how to be. Anything else is a typo that would
#: otherwise produce a panel at an angle nobody can read, so it is rejected at
#: the door rather than drawn.
ROTATIONS = (0, 90, 180, 270)

#: Where `scripts/gen_sparklines.py` writes its oscilloscope preview
#: GIFs — `~/osmose-data`, not this project's own tree (see CLAUDE.md's "THE
#: PI'S LAYOUT"), the same convention `gen_sparklines.py`'s own `OUT_DIR`
#: hardcodes rather than reading `store/presets.py`'s `OSMOSE_DATA_DIR`: the
#: capture/generation scripts and the app have never shared that override, so
#: this does not invent a second one. A module-level constant, not a literal
#: inline in `sparklineUrl`, so a test can `monkeypatch.setattr` it.
SPARKLINE_DIR = Path.home() / "osmose-data" / "sparklines"


class Ui(QObject):
    """Host facts, notifying. Registered as `Ui` under `import Osmose`."""

    facesChanged = Signal()
    rotationChanged = Signal()
    easingChanged = Signal()

    def __init__(self, face_label: str, face_value: str, rotation: int = 0,
                 face_narrow: str = "",
                 ease_external: int = 180, ease_touch: int = 90,
                 ease_dim: int = 900, cursor_managed: bool = True,
                 parent=None):
        super().__init__(parent)
        if rotation not in ROTATIONS:
            raise ValueError(f"rotation {rotation} is not one of {ROTATIONS}")
        self._face_label = face_label
        self._face_value = face_value
        self._face_narrow = face_narrow
        self._rotation = rotation
        self._ease_external = ease_external
        self._ease_touch = ease_touch
        self._ease_dim = ease_dim
        self._cursor_managed = cursor_managed

    # ── The faces ────────────────────────────────────────────────────────

    @Property(str, notify=facesChanged)
    def faceLabel(self) -> str:
        """The condensed face every width budget on the panel was measured in."""
        return self._face_label

    @Property(str, notify=facesChanged)
    def faceValue(self) -> str:
        """The mono face. Numerals read as measurement rather than as styling."""
        return self._face_value

    @Property(str, notify=facesChanged)
    def faceNarrow(self) -> str:
        """The narrowest face this machine has, for the note labels alone.

        FALLS BACK TO `faceLabel` WHEN NOTHING SET IT, which is what makes
        this role additive: every caller that predates it — `registry.build`'s
        own default, and the several dozen test surfaces that pass two faces —
        keeps drawing exactly what it drew before. See `qt/config.py` for why
        this is a separate list rather than a line in `LABEL_FACES`: adding a
        narrower face there would re-letter the whole panel, and every width
        budget on it was measured against whatever that list resolves to.
        """
        return self._face_narrow or self._face_label

    def set_faces(self, label: str, value: str, narrow: str = "") -> None:
        if (label, value, narrow) == (self._face_label, self._face_value,
                                      self._face_narrow):
            return
        self._face_label, self._face_value = label, value
        self._face_narrow = narrow
        self.facesChanged.emit()

    # ── The turn ─────────────────────────────────────────────────────────

    @Property(int, notify=rotationChanged)
    def uiRotation(self) -> int:
        """How far to turn the surface inside its window, in degrees.

        WHY THE APP ROTATES ITSELF. The panel is physically 400x1280 and the
        surface is 1280x400, so something must turn it. Letting X do it
        (`Option "Rotate" "left"`) puts the modesetting driver on a shadow
        framebuffer and DISABLES PAGE FLIPPING, so every repaint tears — which
        on this panel showed up as a high-frequency flicker that read as a
        refresh or interlace fault. Rotating in Qt instead is a transform on the
        scene graph, done by the GPU as part of drawing, with X left at the
        panel's native mode and page flipping intact.

        It also means input and picture cannot disagree: Qt maps touch through
        the same transform it draws with, so there is no second rotation setting
        to drift out of step. The one thing that does NOT come free is
        `DragHandler.translation`, which is in scene coordinates — see
        `RelativeDrag.qml`, which is the only place that arithmetic lives.
        """
        return self._rotation

    def set_rotation(self, degrees: int) -> None:
        if degrees not in ROTATIONS:
            raise ValueError(f"rotation {degrees} is not one of {ROTATIONS}")
        if degrees != self._rotation:
            self._rotation = degrees
            self.rotationChanged.emit()

    # ── The cursor ───────────────────────────────────────────────────────

    @Property(bool, constant=True)
    def cursorManaged(self) -> bool:
        """False under `--cursor` — QML must leave the pointer alone too.

        `CursorPolicy` is the WINDOW half of "hide the pointer over the
        panel", and `--cursor` already turns it off entirely
        (`build_shell` builds no `CursorPolicy` at all when the flag is
        given, rather than building one and telling it to do nothing). But
        `Modal.qml`'s hover-enabled `MouseArea` sets its OWN `cursorShape`
        unconditionally — that is QML acting on the same fact from a second
        place, and it has no way to see a Python CLI flag. `--cursor`
        silenced `CursorPolicy` and left every modal still blanking the
        pointer the moment it was hovered, which is exactly what "--cursor
        doesn't fix modals" was reporting: correct everywhere CursorPolicy
        was the one deciding, wrong over any modal because THAT decision was
        never Python's to begin with.

        `constant=True` for the same reason `buildVersion` is: fixed at
        startup from the command line, and `--reload` re-execs rather than
        reloading.
        """
        return self._cursor_managed

    # ── The sparkline preview ────────────────────────────────────────────

    @Slot(int, int, result=str)
    def sparklineUrl(self, bank: int, program: int) -> str:
        """The `file://` URL for one preset's oscilloscope-sparkline GIF.

        `scripts/gen_sparklines.py` writes
        `~/osmose-data/sparklines/<bank:02d>-<program:03d>.gif` — outside
        this project's own tree, so QML cannot resolve one as a bundled
        asset — and a handful of presets have no audio capture at all and
        so will never have a file (see TODO.md). Returns "" for either
        case, and `PresetBrowser.qml`'s delegate never sets
        `AnimatedImage.source` to anything else.

        Checked HERE rather than left to `AnimatedImage.status ===
        Error`: a QML image load failure is a Qt WARNING, and
        `qtlog.install()` routes every Qt warning into the fault system —
        FAULT flashing on the header because a preset simply has no
        preview yet would be exactly wrong. `tests/surface.py`'s
        `assert_quiet()` would catch it too, on the very first hover any
        test drove over a preset missing one.

        A `Slot` rather than a `Property`: this takes an argument, so it
        is a per-preset LOOKUP, not a host fact every delegate could read
        the same value from — unlike `cursorManaged`, which any delegate
        needs identically. Called only while a delegate is actually
        hovered (see `PresetBrowser.qml`), so this is one `Path.is_file()`
        per hover-in, not a cost paid by the whole grid.
        """
        path = SPARKLINE_DIR / f"{bank:02d}-{program:03d}.gif"
        return path.as_uri() if path.is_file() else ""

    # ── The build ────────────────────────────────────────────────────────

    @Property(str, constant=True)
    def buildVersion(self) -> str:
        """`git describe`, or what deploy stamped into the payload.

        `constant=True` because it genuinely is: the version cannot change
        inside a running process, and `--reload` re-execs rather than reloading.
        A constant Property is read once per binding instead of being
        re-evaluated whenever some unrelated signal fires.
        """
        return short_version()

    # ── The three durations ──────────────────────────────────────────────
    # Named by WHAT CAUSED THE CHANGE rather than by how long they are, because
    # that is the thing a reader has to get right: something the instrument did
    # eases in slowly enough to be noticed, something a finger did answers at
    # once, and the dimmer is slow enough not to read as a fault.

    @Property(int, notify=easingChanged)
    def easeExternal(self) -> int:
        return self._ease_external

    @Property(int, notify=easingChanged)
    def easeTouch(self) -> int:
        return self._ease_touch

    @Property(int, notify=easingChanged)
    def easeDim(self) -> int:
        return self._ease_dim

    @Slot()
    def freezeAnimations(self) -> None:
        """Zero every duration, so a screenshot cannot catch a half-drawn frame.

        A `Slot` as well as a Python method because `render_ui.py` is not the
        only caller that matters: a QML-side test harness has to be able to
        reach it too, and a screenshot taken mid-transition is not a bug that
        announces itself — it is one blurred pixel row in an image nobody
        re-reads.

        Animations do not tick reliably offscreen in any case, so a non-zero
        duration under `QT_QPA_PLATFORM=offscreen` means "whatever the animation
        happened to be at when the render ran", which is not reproducible.
        """
        if not (self._ease_external or self._ease_touch or self._ease_dim):
            return
        self._ease_external = self._ease_touch = self._ease_dim = 0
        self.easingChanged.emit()

    def freeze_animations(self) -> None:
        """The Python spelling, for `render_ui.py` and the tests.

        A wrapper rather than `freeze_animations = freezeAnimations`: PySide's
        metaclass scans class attributes for slots, so an alias would publish
        the *snake_case* name to QML as well. Half the point of the naming
        split is that QML can only reach what carries a `@Slot`.
        """
        self.freezeAnimations()
