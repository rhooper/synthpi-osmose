################################################################################
# surface.py — one live v2 surface, for every Stage B test.
#
# NOT IN conftest.py, deliberately. `tests/conftest.py` imports no Qt at all,
# which is what makes "nothing under osmose/ needs a display" visible rather
# than merely true — and every test that does not build a surface (the whole of
# Stage A's suite, which is most of the file count) still runs with no
# QGuiApplication anywhere.
#
# ─── LOADING QML IS NOT EVALUATING IT ────────────────────────────────────────
#
# A throwing binding compiles perfectly, so `rootObjects()` being non-empty
# proves only that the file parsed. `Surface` installs a Qt message handler and
# `assert_quiet()` fails on any warning QML emitted while the test ran — a
# `TypeError: Cannot read property of null` in a delegate is a warning and
# nothing else, and a load-only smoke test sees none of them.
#
# ─── TWO THINGS `processEvents()` DOES NOT DO ────────────────────────────────
#
# It does not advance the WALL CLOCK, so anything driven by a QTimer renders at
# t=0 — `run_for()` sleeps. And it does not run Qt's POLISH phase, which is
# where a positioner lays out: a `Row` whose delegates were just created reports
# height 0 with eleven visible 108px children inside it. Whether polish had
# happened depended on what else in the suite had built a QML engine first,
# which is why v1's `test_preset_panel` once measured an empty panel — failing
# in the suite, passing alone. A test that only ever passes in isolation is
# telling you this.
################################################################################

import os

# Before Qt is imported — the platform plugin is chosen once.
#
# Everything below used to carry an E402 suppression and no longer needs one.
# (Not spelled in full here: ruff parses the literal directive wherever it
# appears in a comment, and warns that this one is malformed prose.)
# MEASURED against ruff 0.16.1: E402 permits an import that follows a bare
# `os.environ` or `sys.path` mutation CALL, and stops permitting it the
# moment an ordinary ASSIGNMENT intervenes — `ROOT = Path(...)` above a
# `sys.path.insert` is what makes the scripts' own suppressions real. So a
# single assignment added between here and the imports below turns eleven
# lines red at once, and the answer then is to restore the suppression
# rather than to move the imports: the platform plugin has to be chosen
# before Qt is loaded, which is the whole point of the arrangement.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import gc
import json
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import (
    QCoreApplication,
    QEvent,
    QObject,
    QtMsgType,
    qInstallMessageHandler,
)
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication

from osmose.core import ribbon

# ...AND ABOVE `app()`, WHICH IS THE FIRST THING HERE THAT MAKES A
# QGuiApplication. `osmose/qt/graphics.py` sets the process-wide surface format
# at IMPORT, and a format set after the context exists is accepted and ignored
# — the same shape as `registry.py` and the first QQmlEngine. On Linux it asks
# for OpenGL ES — the configuration the panel runs, kept after the 3D pieces
# it was for went (2026-09-25; see that module). Imported by NAME rather
# than left to arrive through `qtapp`, because a load-bearing side effect that
# depends on somebody else's import list is one refactor from gone.
from osmose.qt import app as qtapp
from osmose.qt import graphics as _graphics  # noqa: F401
from osmose.qt import probe
from osmose.store.presets import PresetDatabase, SettingRow
from osmose.wire.router import Router

#: THE THREE FACES ARE BUNDLED (`tests/fonts/`, DejaVu 2.37) AND LOADED BY
#: `app()`, so every machine measures the same glyphs. Until 2026-09-28 they
#: were named and not shipped: the dev Mac has no DejaVu at all, so every width
#: test there measured Apple's system face while the CI runner, which does
#: have DejaVu, measured the real thing — and a fit test passed on one and
#: failed on the other with nothing in the assertion to say why. Anything
#: asserting a WIDTH still has to think: every budget on the panel was measured
#: against a condensed face on the Pi, so a width test here is a test of the
#: layout arithmetic at ONE known face, not of whether it fits on the Pi.
#: `measure_panel.py` on the Pi is what answers that.
#:
#: `faceNarrow` is DELIBERATELY A DIFFERENT FAMILY from `faceLabel` here, and
#: not the narrow face any real machine resolves: the note labels are the one
#: thing that asks for it, and a fixture where the two roles were the same
#: string could not tell "bound the narrow role" from "bound the label role".
#: `test_voice_notes.py` reads these by NAME for exactly that reason. It is
#: DejaVu SERIF rather than DejaVu Sans Condensed because a family name is the
#: only handle QML has, and "DejaVu Sans Condensed" is a family only where
#: fontconfig says so (Linux); on macOS the same file registers as a style of
#: "DejaVu Sans". A face that is its own family everywhere is the fixture.
FACES = {"faceLabel": "DejaVu Sans", "faceValue": "DejaVu Sans Mono",
         "faceNarrow": "DejaVu Serif"}

#: The files behind FACES, loaded once per process by `app()`. BOOK AND BOLD
#: OF EACH: the surface asks for `Font.DemiBold` all over, and a family with
#: one weight answers that differently per platform — FreeType takes the
#: nearest weight it has, CoreText falls back to a SYSTEM face — which is
#: how the header's scan line measured 125.5px on Linux and 115.5px on the
#: Mac off "the same" family (2026-09-28). With a Bold file present both
#: pick it, and both measure 125.5.
FONT_FILES = ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf",
              "DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf",
              "DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf")
FONTS_DIR = Path(__file__).resolve().parent / "fonts"

#: Warnings Qt emits about the host rather than about us.
BENIGN = ("Populating font family aliases",)


@dataclass
class SampleRow:
    """A `store.Row`, as far as the browser is concerned.

    A dataclass rather than the real thing because `Library` never touches a
    database — that is the whole point of it — so a fixture that opened one
    would be testing something else.
    """

    name: str = ""
    bank: int | None = 30
    program: int | None = 0
    author: str = ""
    tags: tuple = ()
    macros: tuple = ()
    slider_macro: int | None = None
    favourite: bool = False

    @property
    def placed(self) -> bool:
        return self.bank is not None and self.program is not None


#: Enough library for a browser to be a browser. One Category, one Type and two
#: Characters, so all three filter groups are offered; one favourite, so the
#: star toggle has something to narrow to; and one preset with NO ADDRESS,
#: because that row is greyed and cannot be chosen and is the case a fixture of
#: neat placed presets never renders.
SAMPLE_LIBRARY = [
    SampleRow(name="alenvers", bank=30, program=0, author="G.Bonneau",
              tags=("CL", "AN"), favourite=True),
    SampleRow(name="vintage wide bass", bank=30, program=1,
              author="S.Gulluni", tags=("BA", "AN", "WA")),
    SampleRow(name="tape melody", bank=33, program=84, tags=("CL", "WA")),
    SampleRow(name="saxalam", bank=None, program=None, tags=("BA",)),
]

#: ONE SAVED SETTING, on a preset that is NOT the loaded one — the empty-
#: library trap in its ninth place. A setting is a cell of its own in the
#: browser, with its own tap and its own long-press; with none in the fixture
#: the grid draws no such cell and every sweep and registry check walks past
#: it. On 30:1 so the cell sits mid-grid, after a row that is not CURRENT,
#: which is the ordinary case. The state is never read by the surface — the
#: applier is the engine's — so the smallest valid one does.
SAMPLE_SETTINGS = [
    SettingRow(id=1, bank=30, program=1, name="verse",
               state={"v": 1, "knobs": {}, "cells": {}, "config": {},
                      "formulas": {}},
               updated_at=""),
]


#: The 25 patch points of `fixture alpha`, off the committed capture.
#:
#: A THIRD THING EVERY FIXTURE MUST SET, for the reason it must set `deviceSeen`
#: and a library. `Matrix.grid` draws the rows the PRESET USES, so a surface
#: whose matrix is empty renders a grid with no rows, no cells and no tap
#: targets — and every sweep, every count and every registry check then holds
#: against an editor that is not there. It is the tag-chip trap in its third
#: place: there the fixture's preset carried no tags, then the fixture's library
#: carried no presets, and here the fixture's preset carries no patch.
#:
#: DECODED rather than typed. Twenty-five invented cells would draw a patch no
#: preset can have, and this fixture's whole job is to be a shape the panel will
#: really meet. Cached, because the suite builds several hundred surfaces and
#: this is 952 messages to parse.
@lru_cache(maxsize=1)
def sample_cells() -> dict:
    import mido

    from osmose.wire.dump import decode

    capture = (Path(__file__).parent / "fixtures"
               / "config-dump-alpha.json")
    messages = [mido.Message.from_bytes(b) for b in json.loads(capture.read_text())]
    return decode(messages).cells


#: REPLAYED rather than typed, for `sample_cells`' reason one directory over:
#: an invented chord would exercise the voice lane with a shape no keybed
#: produces, and the four performances are real hands on the real instrument.
#: The moment chosen is the first time four notes are sounding together in the
#: Haken-port MPE capture — the port and mode the voices are decoded from —
#: checked at note events only, so the replay costs a fraction of the file.
#:
#: WITH STRIKES, because a fixture that left `velocityKnown` False would make
#: every velocity binding on the surface invisible to every test and every
#: render — the tag-chip trap, in the dimension this feature exists for. No
#: committed capture holds both ports of one take, so the strikes are a
#: CONSTRUCTED pairing of real halves: each Haken note-on is preceded by a
#: play-port strike of the same key whose velocity is drawn, in order, from
#: the play capture's own 60 real note-ons. The first four are 53, 51, 43,
#: 28 — real hands, really varied, which is what lets a test require the
#: bars to differ. Cached, because the suite builds several hundred surfaces.
@lru_cache(maxsize=1)
def sample_voices() -> tuple:
    import mido

    from osmose.core.keyboard import Keyboard

    fixtures = Path(__file__).parent / "fixtures" / "keyboard"
    strikes = [raw[2] for _at, raw in
               json.loads((fixtures / "keyboard-mpe-play.json")
                          .read_text())["messages"]
               if raw[0] & 0xF0 == 0x90 and raw[2] > 0]
    donated = iter(strikes)
    keys = Keyboard()
    for at, raw in json.loads((fixtures / "keyboard-mpe-haken.json")
                              .read_text())["messages"]:
        message = mido.Message.from_bytes(bytes(raw))
        if message.type in ("note_on", "note_off"):
            picture = keys.voices()
            if len(picture) >= 4:
                return picture
        if message.type == "note_on" and message.velocity:
            keys.strike(mido.Message("note_on", note=message.note,
                                     velocity=next(donated)), at)
        keys.feed(message, at)
    raise AssertionError("keyboard-mpe-haken never holds four notes at once")


#: How much MIDI ring a test surface gets. `build_shell`'s own default is 0 —
#: no ring at all — which for this fixture would be an EMPTY WIRE PANE, and an
#: empty pane is a dead browser in the dimension this feature exists for: the
#: notice, the filters, the row colours and every geometry check would hold
#: against a list that is not there. 0.1 MB is two orders of magnitude under
#: the appliance's 16 and still more than the seed below puts in it.
RING_MB = 0.1

#: 3.5 ms between seeded messages. Not one clock reading, and the difference
#: shows: a ring seeded at a single instant renders every row wearing the same
#: `12:04:31.882`, which reads as a stamp that is not working. This is roughly
#: what a real configuration burst does — ~950 messages in ~1.4 s.
RING_STEP_S = 0.0035


#: A real minute of BOTH ports, for the INFO view's WIRE pane.
#:
#: REPLAYED rather than typed, for `sample_cells`' reason: the pane's whole job
#: is to show what this instrument's wire looks like, and invented bytes would
#: draw a wire no Osmose produces. In the order a session produces them —
#:
#:   somebody playing  80 messages off the play-port MPE performance, so the
#:                     pane has TWO ports to tell apart and the port chip has
#:                     somewhere to cycle to.
#:   what WE sent      the ch16 recall triple. The half that explains the one
#:                     documented crash, and the half a fixture is most likely
#:                     to leave out, because it is the half the captures do not
#:                     lead with.
#:   the dump back     the first 200 messages of the committed configuration
#:                     capture: the identity CCs, the stream headers and the
#:                     beginning of the ch16 `sData` bulk. From the FRONT rather
#:                     than the tail so the default `NO BULK` filter still has
#:                     rows to show — 133 of those 200 survive it, where the
#:                     capture's tail is almost entirely bulk and a seed the
#:                     default filter empties is a seed that tests nothing.
#:   the next poll     two more outbound, which is what really follows a dump.
#:                     They are also the NEWEST rows, so the outbound colour is
#:                     at the top of the list where a screenshot can see it.
#:
#: ...AND ONE INVENTED BYTE, WHICH IS THE ONLY ONE. A single `0xFE` active
#: sensing, labelled here so nobody reads it as evidence: THIS INSTRUMENT HAS
#: NEVER SENT A SYSTEM MESSAGE — 0 sysex and 0 realtime in 45,029 committed
#: received messages, and 90 s of purpose-built listening on both ports found
#: none either. It is in the seed because the ports stopped ignoring realtime
#: on 2026-08-03 precisely so that the first one would land in this buffer, and
#: the pane draws one in the ALERT colour. A colour rule with no subject
#: anywhere in the suite is the trap this project already has a name for: a
#: property accepted and rendered nowhere.
@lru_cache(maxsize=1)
def sample_wire() -> tuple:
    """(outbound, port label, raw bytes), oldest first."""
    fixtures = Path(__file__).parent / "fixtures"
    haken, play = "Osmose Haken", "Osmose Play"

    playing = json.loads((fixtures / "keyboard" / "keyboard-mpe-play.json")
                         .read_text())["messages"]
    rows = [(False, play, bytes(raw)) for _at, raw in playing[:80]]
    rows += [(True, haken, bytes(raw)) for raw in (
        (0xB0 | 15, 0, 30),         # ccBankH — bank 30
        (0xC0 | 15, 7),             # program 7
        (0xB0 | 15, 109, 21),       # ccTask — ask for the configuration
    )]
    dump = json.loads((fixtures / "config-dump-alpha.json").read_text())
    rows += [(False, haken, bytes(raw)) for raw in dump[:200]]
    rows += [(False, haken, b"\xfe")]                      # see above
    rows += [(True, haken, bytes(raw)) for raw in (
        (0xB0 | 15, 109, 21),       # the idle poll, ten seconds later
        (0xB0 | 1, 55, 64),         # a ch2 read: delta 64 READS on this device
    )]
    return tuple(rows)


def seeded_ring(megabytes: float):
    """A `wire.ring.Ring` with `sample_wire()` already in it.

    IT GOES IN THROUGH `Ring.port(...).inbound/outbound`, which is the same
    door `wire/backend_usb.py` uses — so what the fixture holds and what a real
    session holds differ in their contents and in nothing else.

    BOTH CLOCKS ARE INJECTED, which is what the ring's own constructor is for:
    `time.monotonic()` read 288 times inside one loop would file every message
    at the same millisecond, and the pane would render 288 identical stamps.
    """
    from osmose.wire.ring import Ring

    rows = sample_wire()
    span = len(rows) * RING_STEP_S
    ticks = iter([n * RING_STEP_S for n in range(len(rows) + 4)])
    started = time.time() - span
    monotonic, wall = [0.0], [started]

    def read_monotonic() -> float:
        return monotonic[0]

    def read_wall() -> float:
        return wall[0]

    ring = Ring(megabytes=megabytes, clock=read_monotonic,
                wall_clock=read_wall)
    ports = {label: ring.port(label) for label in ("Osmose Haken",
                                                   "Osmose Play")}
    for outbound, label, raw in rows:
        offset = next(ticks)
        monotonic[0], wall[0] = offset, started + offset
        recorder = ports[label]
        (recorder.outbound if outbound else recorder.inbound)(raw)
    return ring


def app() -> QGuiApplication:
    """The one application object. Qt allows exactly one per process — and
    the suite's three faces go in with it, once, so that FACES resolves to
    the bundled files and never to whatever the host substitutes."""
    instance = QGuiApplication.instance()
    if instance is None:
        instance = QGuiApplication([])
        for name in FONT_FILES:
            font_id = QFontDatabase.addApplicationFont(str(FONTS_DIR / name))
            assert font_id >= 0, f"tests/fonts/{name} did not load"
        # UNHINTED, so the same file lays out the same everywhere. FreeType
        # on Linux rounds every advance to whole pixels under its default
        # hinting and CoreText never does: measured 2026-09-28, the header's
        # "SCAN 137/412" at DejaVu Sans 14px was 125.5px on the CI runner and
        # 115.5px on the Mac, off the same TTF. A QML `Text` starts from the
        # application font and overrides family and size only, so the
        # preference set here is the one every item lays out with.
        default = instance.font()
        default.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        instance.setFont(default)
    return instance


def run_for(seconds: float) -> None:
    """Pump events for real wall-clock time.

    `processEvents()` returns the moment the queue is empty, so a loop of it can
    finish in microseconds with no QTimer having fired. Anything asserting about
    an animation, a tick or a layout that needs polish has to spend real
    milliseconds.
    """
    instance = app()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        instance.processEvents()
        time.sleep(0.001)
    instance.processEvents()


def descend(item, matches):
    """Every item in the tree under `item` that `matches`, depth first.

    The tree walk the sweeps share. `childItems()` rather than `children()`:
    the latter includes handlers, timers and animations, which are QObjects but
    not things on screen.
    """
    found = []
    for child in item.childItems():
        if matches(child):
            found.append(child)
        found.extend(descend(child, matches))
    return found


def tap_targets(window, exempt=()):
    """Every VISIBLE item carrying a TapHandler, with its handler.

    A sweep, never a list. An audit of v1 found three of twenty-nine targets
    reacting to a press, and a test naming those twenty-nine would have gone
    stale the moment somebody added the thirtieth. This walks the live tree, so
    a new inert control fails without anyone remembering to add a case.

    The limitation is worth stating: A SWEEP ONLY COVERS WHAT THE FIXTURE
    POPULATES. v1's tag chips escaped it for their entire existence because the
    fixture's preset carried no tags, so the chips rendered empty with their
    handlers disabled — and they sat under the finger minimum the whole time.
    """
    found = []
    for item in descend(window.contentItem(), lambda c: True):
        if not (item.isVisible() and item.width() > 1 and item.height() > 1):
            continue
        if item.objectName() in exempt:
            continue
        for child in item.children():
            if "TapHandler" in child.metaObject().className():
                found.append((item, child))
                break
    return found


def appearance(item):
    """Everything about how a target LOOKS, as a comparable value.

    Not `item.property("color")`, which is what this was and what let a real
    reaction go unnoticed: a `ScaleSelect`'s root is an `Item`, an `Item` has no
    `color`, so the probe read `None` before and `None` after and called a
    control that plainly lights up inert. The colour it changes is on a
    `Rectangle` two levels down.

    So the question is asked of the whole subtree. A target that changes
    ANYTHING visible — its own fill, its opacity, a child's colour — has
    answered the finger, which is the only thing a player can perceive and
    therefore the only thing worth asserting.
    """
    seen = [item.property("opacity"), item.property("scale"),
            str(item.property("color"))]
    seen.extend(str(child.property("color"))
                for child in descend(item, lambda c: True))
    return tuple(seen)


def describe(item):
    """Enough to FIND the thing again.

    A bare type name is not: a surface with nine pages has dozens of
    QQuickRectangles, and knowing that one of them is inert helps nobody.
    """
    from PySide6.QtCore import QPointF
    at = item.mapToScene(QPointF(0, 0))
    return ("%s %.0fx%.0f at (%.0f,%.0f)"
            % (item.objectName() or item.metaObject().className().split("_")[0],
               item.width(), item.height(), at.x(), at.y()))


class _Watch:
    """Every Qt message emitted while a surface is alive."""

    def __init__(self) -> None:
        self.messages: list[tuple[int, str]] = []
        self._previous = qInstallMessageHandler(self._record)

    def _record(self, mode, context, message) -> None:
        self.messages.append((mode, message))

    def release(self) -> None:
        qInstallMessageHandler(self._previous)

    def complaints(self) -> list[str]:
        """Every loud Qt message, minus the kind that is not about us.

        `BENIGN` is host noise. A second, CONDITIONAL exemption lived here
        from 2026-08-05 to 2026-09-25 — Qt Quick 3D saying it cannot draw on
        a software scene graph, allowed only while the platform was a blind
        one (`tests/rhi.py`, in git history) — and went with the 3D pieces.
        """
        loud = (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg,
                QtMsgType.QtFatalMsg)
        return [text for mode, text in self.messages
                if mode in loud and not any(b in text for b in BENIGN)]


class Surface:
    """A built, shown v2 surface, with its models reachable.

    THE QQmlApplicationEngine MUST BE HELD. Dropping it lets Python collect it,
    which deletes the QQuickWindow underneath, and every later call fails with
    "Internal C++ object already deleted" from somewhere unrelated.

    State is driven through `models` — `view.go("fx")`, `device.set_syncing` —
    and never by poking the tree. The tree answers questions about geometry and
    presence, which is what `probe.find` is for.
    """

    def __init__(self, param_map, tmp_path, *, device: bool = True,
                 rotation: int = 0, show: bool = True, animate: bool = False,
                 library: bool = True, keep_cursor: bool = False,
                 proxy_tcp: tuple[str, int] | None = None,
                 proxy_socket: str | None = None,
                 wire_seeded: bool = True):
        self.instance = app()
        self.root = QObject()
        self.watch = _Watch()

        store = PresetDatabase(f"sqlite:///{tmp_path / 'surface.db'}")
        # No transports: this is a surface test, and `build_router` reaches for
        # rtmidi, which is not what any of it is about. It already accepts
        # (and discards) `proxy_tcp`/`proxy_socket` — the FAKE never looks at
        # them, but `build_shell` itself still reads them off its own
        # arguments to decide `Wiring(..., proxied=...)`, which is the one
        # thing `proxy_tcp`/`proxy_socket` below are FOR: a `Surface` that
        # wants the WIRE pane's proxied wording passes one of them and never
        # touches a socket, real or fake.
        real_router, qtapp.build_router = qtapp.build_router, \
            lambda serial_device=None, *, offline=False, ring=None, \
                  proxy_tcp=None, proxy_socket=None, proxy_token=None: \
                Router()
        # ...AND THE RING ARRIVES SEEDED BY DEFAULT, through the same factory
        # the shell calls. Substituted rather than filled afterwards because
        # `Wiring` hands `engine.ring` to `Wire` during `build_shell`, so a
        # ring constructed later is a ring the model was never given — the
        # fixture would then differ from the wiring in the one respect the
        # pane is about. See `seeded_ring`.
        #
        # `wire_seeded=False` IS THE ONE ESCAPE, and it exists for exactly
        # one reason: a proxied session's ring is real but PERMANENTLY EMPTY
        # (`build_router`'s own docstring — the proxy branch never feeds it),
        # and a test proving that empty-and-proxied reads differently from
        # empty-and-off has to start from a ring that really is empty. The
        # real `build_ring` — `qtapp.build_ring` before this swap — is what
        # production calls, so this is not a second fake.
        real_ring, qtapp.build_ring = qtapp.build_ring, \
            seeded_ring if wire_seeded else qtapp.build_ring
        try:
            self.shell = qtapp.build_shell(
                param_map, no_midi=False, store=store, faces=FACES,
                rotation=rotation, parent=self.root, ring_mb=RING_MB,
                keep_cursor=keep_cursor,
                proxy_tcp=proxy_tcp, proxy_socket=proxy_socket,
                fake_wifi=True)
        finally:
            qtapp.build_router = real_router
            qtapp.build_ring = real_ring

        assert self.shell.window is not None, \
            "the v2 QML did not load — the first failure is above this one"

        # FROZEN BY DEFAULT, and that is not a shortcut. Every `Behavior on
        # color` is 90ms, so a press-and-read that pumps for 20ms measures a
        # colour a fifth of the way to where it is going — which reads as "this
        # control did not react" and is a test failing for the renderer's
        # reasons rather than the surface's. Anything actually asserting about
        # an animation asks for `animate=True` and spends real milliseconds.
        if not animate:
            self.models.ui.freeze_animations()

        # FIXTURES MUST SET `seen`. The surface disables its controls when the
        # instrument is missing, so a fixture that leaves it False tests a dead
        # panel — v1 learned this the expensive way and it is the same here.
        if device:
            self.models.device.set_seen(True, "test wire")
            # ...AND SOMETHING SOUNDING, or the voice lane renders its empty
            # state only and every count, sweep and geometry check would hold
            # against bars that are not there — the tag-chip trap in yet
            # another place. A real moment of a real performance, for the
            # reason `sample_cells` is a real decode.
            self.models.voices.set_voices(sample_voices())

        # ...AND THEY MUST SET A LIBRARY, for exactly the same reason.
        #
        # `Library.filterGroups` carries only codes some preset in THIS library
        # actually has, so an empty one offers no filter menus at all — and a
        # browser with no menus and no rows is a dead browser that every sweep
        # and every count passes over in silence. It is the trap that let v1's
        # tag chips escape its press sweep for their whole existence, one level
        # up: there the fixture's preset carried no tags, here the fixture's
        # library carries no presets.
        #
        # A SPREAD, not a repetition: one Category, one Type and two Characters,
        # so all three filter groups are offered. Twelve presets of one group
        # would silently make every menu test a test of one menu.
        if library:
            self.models.library.set_rows(SAMPLE_LIBRARY)
            self.models.library.set_current(SAMPLE_LIBRARY[0].name)
            self.models.library.setSettings(SAMPLE_SETTINGS)
            # ...AND THE LOADED PRESET MUST CARRY TAGS, which is the SAME trap
            # one level down and the one that let v1's tag chips escape its
            # press sweep for their whole existence: the fixture's preset had
            # none, so the chips rendered empty with their handlers off and the
            # sweep — which walks the tree for ENABLED handlers — never counted
            # them. They sat under the 28px finger minimum the entire time.
            #
            # The patch detail is where it bites next: its two tag columns are
            # a Repeater over `tagGroups`, so with no tags there are no chips,
            # no targets and nothing for `test_probe` to find — and `detailTag`
            # would read as a name the surface had stopped rendering.
            #
            # A SPREAD ACROSS THE GROUPS, for the reason SAMPLE_LIBRARY is one:
            # Category, Type, Character AND a Matrix code, so both columns of
            # the detail are populated and the FILTERABLE/not distinction —
            # which decides whether a chip answers a tap at all — is exercised
            # rather than assumed.
            self.models.current.set_identity(
                name=SAMPLE_LIBRARY[0].name, author="G.Bonneau",
                tags=("CL", "BA", "AN", "WA", "DS"))

            # ...AND A PATCH, which is the same trap in a third place — see
            # `sample_cells`. `reopen()` after `set_cells` because that is what
            # the wiring does: a window that has never been placed sits at
            # column 0, and this preset's patch is in the filter block, so the
            # grid would render twelve empty columns of a fully patched preset.
            self.models.matrix.set_cells(sample_cells())
            # ...AND THE RESET BASELINE, exactly as `wiring` supplies it at a
            # preset's first cells. Without it `baselineKnown` is False in
            # every test, the orange changed-mark can never render, and RESET
            # reads "stored state unknown" — so every sweep and count would
            # hold against a mark that cannot appear, which is the trap where
            # a control's enablement hangs off a field the fixture leaves
            # unset (it hid a broken RESTORE from B5 to 2026-08-03).
            self.models.matrix.set_baseline(sample_cells())
            self.models.matrix.reopen()

            # ...AND THE BADGE THE SAME CELLS DRAW, which is the SIXTH place.
            # `set_cells` feeds the matrix EDITOR; the patch badge reads
            # `CurrentPreset.ribbon`, and `wiring.adopt()` fills both from one
            # snapshot. The fixture filled only the first, so every surface
            # test drew 61 unlit stripes over a preset with 25 patch points —
            # `test_the_badge_goes_INVISIBLE_AND_NOT_ABSENT`, the registry
            # check and every press and finger sweep were measuring an empty
            # badge. Decoded from the same capture, so the two cannot disagree.
            self.models.current.set_ribbon(ribbon.stripes(sample_cells()))

            # ...AND A PARAMETER VALUE, which is the SEVENTH and the one with
            # teeth. `PageModel` DROPS a control the loaded FX algorithm has
            # not got and `Params.detailModel` keeps it, drawn struck through —
            # that difference is the patch detail's whole reason for existing.
            # With no algorithm applied nothing is ever dropped, so the two
            # models are row-for-row identical on all nine pages and the
            # difference is unfalsifiable: MEASURED 2026-08-03, all ten
            # `Params.detailModel(` call sites in `PatchDetail.qml` replaced
            # with `Params.pageModel(` — the exact substitution both files warn
            # about in prose — and 203 tests passed.
            #
            # 4 rather than any value: it is an algorithm that NARROWS the FX
            # row, which is the state the whole distinction depends on.
            self.models.params.apply({"fx_algorithm": 4})
            self.models.params.set_slider_macro(1)

            # ...AND AN ADDRESS, which is the same trap in a FOURTH place and
            # the one that cost the most. `wiring._locate` supplies this in the
            # running app — a dump says what is loaded and never where it came
            # from, so the slot is something the STORE answers against the name
            # — and a fixture that skipped it left `canRestore` false. That
            # DISABLES the RESTORE handler, and `tap_targets` walks for enabled
            # handlers, so the sweep stepped over the one control on the patch
            # detail that was broken: `AppShell` called `Library.recall`, which
            # has never existed, from B5 until 2026-08-03.
            #
            # The general shape, for the fifth time: A SWEEP ONLY COVERS WHAT
            # THE FIXTURE POPULATES — and a control whose ENABLEMENT depends on
            # a field the fixture leaves unset is invisible to it in exactly
            # the same way an empty library and an untagged preset were.
            self.models.current.set_address(
                known=True, placed=True, bank=30, program=7)

        # ...AND A CONTROL SOCKET, which is the EIGHTH place and the same
        # trap. `Remote.badge` is "" until somebody claims the instrument, so
        # the header's REMOTE slot is `visible: opacity > 0` = false and the
        # press sweep walks straight past it — the fault flash's twin, and the
        # fault flash is only in the sweep because `--fault` arms it.
        #
        # `share`, DELIBERATELY, AND A SOCKET PATH. The badge must NOT be lit
        # in the resting fixture: `test_header.py` asserts the activity lane
        # is what the header shows at rest, and a REMOTE badge outranking
        # READING in every surface test would rewrite eleven files' worth of
        # expectations for a state no panel is usually in. What this seeds is
        # the SOCKET — so the INFO view's two new rows render their real
        # wording rather than "no control socket", which is the state a
        # running appliance never shows.
        #
        # `test_remote_badge.py` is what puts the badge itself on screen, by
        # claiming the instrument the way the server does.
        self.models.remote.set_state(
            mode="share", clients=[],
            socket="/run/osmose/osmose.ctl", tcp="")

        if show:
            self.shell.window.show()
            run_for(0.05)

    # ── What a test reaches for ──────────────────────────────────────────

    @property
    def models(self):
        return self.shell.models

    @property
    def window(self):
        return self.shell.window

    @property
    def matrix_window(self):
        """The matrix editor's own top-level window, since 2026-08-07 —
        `MatrixWindow.qml`, the second root object `build_qml`'s two
        `load()` calls produce. Not visible unless `ViewState.page ===
        "points"` (`MatrixWindowRouter` owns that), but its tree exists and
        is walkable regardless — `probe.find`/`find_all` never gate on
        `isVisible()`, only on the item existing in the loaded scene."""
        return self.shell.matrix_window

    def find(self, name: str):
        """Either window, main first — a convenience for callers that do
        not need to say which one; `probe.find(self.window, ...)` / `probe.
        find(self.matrix_window, ...)` directly is still there for anything
        that must be exact about which tree a name is (or is not) in."""
        return probe.find(self.window, name) or probe.find(self.matrix_window, name)

    def named(self, name: str):
        found = self.find(name)
        if found is None:
            # Reuse `probe.named`'s own richer miss message (declared vs.
            # not) rather than a second, plainer one here.
            return probe.named(self.window, name)
        return found

    def settle(self, seconds: float = 0.02) -> None:
        run_for(seconds)

    def assert_quiet(self) -> None:
        """No QML warning was emitted. Call at the END of a test.

        A binding that throws is a warning and not an exception, so a test that
        asserts on a property can pass against a surface that is quietly
        printing `TypeError` on every frame.
        """
        complaints = self.watch.complaints()
        assert not complaints, ("QML complained:\n  "
                                + "\n  ".join(complaints[:10]))

    def close(self) -> None:
        """Take the surface DOWN, not just out of sight.

        MEASURED 2026-09-28, serially on the Mac: 200 tests left 338 live
        windows and a 7.6 GB process, because `deleteLater()` posts a
        DeferredDelete that a plain `processEvents()` from loop level zero
        — which is where a harness with no `exec()` always is — never
        delivers, and because the two root windows were never scheduled at
        all (they have no parent; `root.deleteLater()` reaches the models,
        not them). One process building a few hundred surfaces grew until
        the CI runner swapped, and the QML load of the next surface took
        five minutes. `sendPostedEvents(None, DeferredDelete)` is the
        documented way to deliver them from here.
        """
        self.shell.timers.stop()
        self.shell.close_policies()
        self.shell.engine.close()
        for window in (self.shell.matrix_window, self.shell.window):
            if window is not None:
                window.close()
                window.deleteLater()
        if self.shell.qml is not None:
            self.shell.qml.deleteLater()
        self.root.deleteLater()
        self.watch.release()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.instance.processEvents()
        gc.collect()
