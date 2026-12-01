#!/usr/bin/env python3
"""Render the surface to a PNG without a display, for design review.

Usage:
    python3 scripts/render_ui.py                 # every page
    python3 scripts/render_ui.py --page fx       # one page
    python3 scripts/render_ui.py --out /tmp/ui   # where to write
    python3 scripts/render_ui.py --detail        # ...with the patch detail up
    python3 scripts/render_ui.py --saver -1      # every screensaver piece
    python3 scripts/render_ui.py --page playing --set mono_switch=8
    python3 scripts/render_ui.py --settings      # the browser's saved-setting cells
    python3 scripts/render_ui.py --save-setting  # the SAVE modal, prefilled

Uses the offscreen platform and Qt Quick's software backend, so it works over
ssh and in CI. What it renders is layout and colour, not GPU behaviour — for
touch feel and frame rate you still need the real panel.

`--platform` — a real window for the Qt Quick 3D pieces, which the software
backend refuses to draw — went with those pieces on 2026-09-25 (git history
has both). Everything here renders offscreen again, and the colour count
printed beside each saver PNG is the blank-frame check that flag used to gate
on: one colour is a piece that drew nothing.

TWO PERMANENT LIMITATIONS, both worth knowing before chasing something in a
screenshot. It renders at rotation 0 unless told otherwise, so it can never show
a rotation bug. And it rasterises with QPainter, which ALWAYS ANTIALIASES — so
the 1-device-pixel patch badge looks softer here than it does on the panel. Do
not chase that in the QML.

THERE IS NO `--compare` ANY MORE. For the whole of Stage B this script rendered
BOTH surfaces with the same platform plugin, the same backend, the same settling
and the same grab, and counted the pixels between them — which is what made
"it draws identically to v1" a claim anybody could check rather than an
assertion. It ended at 0 pixels on every region on every page bar three, each of
which was v2 being right or a change that had been asked for. B7 deleted v1, so
there is one side left and nothing to diff against; the gate lives in the git
history and in `CLAUDE.md`.

Created 2026-07-27; `--v2` added 2026-08-01 for Stage B and REMOVED at B7 with
the surface it selected — recorded because the history explains the flags that
remain, not because it is one of them. Became the only
renderer at B7.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

# THE PLATFORM PLUGIN AND THE SCENE-GRAPH BACKEND ARE CHOSEN ONCE, when Qt
# loads, which is long before `main()` builds an ArgumentParser — so they are
# set here, at import. Offscreen and software: this renders layout and colour
# over ssh and in CI, and nothing in the tree needs a real window any more
# (the `--platform` flag that opened one for the 3D pieces went with them,
# 2026-09-25).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


import mido  # noqa: E402
from PySide6.QtCore import QCoreApplication, QEventLoop  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

# IMPORTED FOR ITS SIDE EFFECT — see `osmose/qt/app.py`, which does the same and
# says why. It is repeated here because this script builds its own application
# and grabs the window directly, so it must not depend on the import order of
# whatever it happens to pull in.
from PySide6.QtQuick import QQuickWindow  # noqa: E402,F401

# BEFORE THE QGuiApplication THIS SCRIPT BUILDS, for the reason the registry
# import below is before the first QQmlEngine: `osmose/qt/graphics.py` sets the
# process-wide surface format at import and a format set later is ignored in
# silence. On Linux it asks for OpenGL ES — what the panel runs; see that
# module for why it stayed after the 3D pieces it was for went.
from osmose.qt import graphics as _graphics  # noqa: E402,F401

# BEFORE ANY QQmlEngine IS BUILT, AND THAT IS THE ONLY REASON IT IS UP HERE.
# Importing this registers the v2 singleton types with Qt, and a QML type
# registered after the first engine in the process exists quietly corrupts the
# module's type resolution — reported as "Cannot assign object of type
# QQuickText_QML_164 to list property data", pointing at an innocent Text in an
# unrelated delegate. See osmose/qt/registry.py.
#
# `isort: split` IS WHAT KEEPS THAT SENTENCE TRUE. Ruff's I001 fix sorts this
# whole block alphabetically, which puts `osmose.qt.registry` BELOW six
# `osmose.core.*` and `osmose.params` imports while leaving the paragraph
# above it saying "IT IS UP HERE" — a comment invalidated by a tidy-up, which
# is the failure this file's own trap list is mostly about. Nothing under
# `osmose.core` builds an engine today, so the reorder would not have broken
# anything on the day it was made; it would have removed the reason it must
# not be made later. The directive ends the sort's section here, so the
# registry stays first and the imports below it are still sorted among
# themselves.
from osmose.qt import registry as _v2_registry  # noqa: E402,F401

# isort: split

from osmose import log as applog  # noqa: E402
from osmose.core.events import STALE_FACETS  # noqa: E402
from osmose.core.ribbon import stripes  # noqa: E402
from osmose.core.state import patch_from_dump  # noqa: E402
from osmose.core.tags import category_of as tag_category_of  # noqa: E402
from osmose.core.tags import expand as tag_expand  # noqa: E402
from osmose.params import loader  # noqa: E402
from osmose.store.presets import EXPORT_PATH  # noqa: E402
from osmose.wire.dump import decode as decode_v2  # noqa: E402

#: Every third pixel each way, which is 57,218 of the panel's 512,000. The
#: question is "one colour or thousands", not "which colour where".
COLOUR_STRIDE = 3


def _distinct_colours(image) -> int:
    """How many distinct colours a grab holds.

    Printed beside every saver PNG, because a picture that is the right size
    and saves without complaint can still hold ONE colour — that was the
    signature of a refused `View3D` while the 3D pieces existed, and it is
    still what a piece that drew nothing looks like. "Dark at this phase" and
    "drew nothing" look identical in a screenshot and not at all alike here.
    """
    if image.isNull():
        return 0
    seen = set()
    for y in range(0, image.height(), COLOUR_STRIDE):
        for x in range(0, image.width(), COLOUR_STRIDE):
            seen.add(image.pixel(x, y))
    return len(seen)


def settle(rounds: int = 6) -> None:
    """Let bindings, layout and the render thread catch up."""
    for _ in range(rounds):
        QCoreApplication.processEvents(QEventLoop.AllEvents, 120)


def find(item, name):
    """The one item with this objectName, anywhere below `item`.

    Module scope rather than nested in the screensaver block it started in:
    --filter needs it too, and two copies of a tree walk is how the test
    helpers ended up with three of `find` before conftest.py collected them.
    """
    for child in item.childItems():
        if child.objectName() == name:
            return child
        found = find(child, name)
        if found is not None:
            return found
    return None


def find_all(item, name) -> list:
    """Every item with this objectName below `item` — a Repeater's delegates."""
    found = []
    for child in item.childItems():
        if child.objectName() == name:
            found.append(child)
        found.extend(find_all(child, name))
    return found


def _tap_item(item) -> None:
    """Fire an item's own TapHandler, as a finger would."""
    handler = next(child for child in item.children()
                   if "TapHandler" in child.metaObject().className())
    handler.tapped.emit(None, None)
    settle(2)


def run_for(seconds: float) -> None:
    """Actually let `seconds` of wall clock pass, pumping events throughout.

    `settle()` is not a substitute: processEvents returns as soon as nothing is
    pending, so a loop of it can finish in microseconds and no QTimer ever
    fires. Anything animated by a timer needs this instead.
    """
    import time
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QCoreApplication.processEvents(QEventLoop.AllEvents, 10)
        time.sleep(0.01)


################################################################################
# The Stage B surface
################################################################################

#: The preset control text the patch detail's footer prints verbatim.
#:
#: OVERRIDDEN ON BOTH SIDES, from ONE constant. The committed capture is of a
#: different preset from the one the fixture names, and this string is the one
#: thing on the page that would visibly disagree — it carries the macro labels,
#: the tag codes and the author, all of which the rest of the fixture states.
#: v1 has always overridden it; v2 did not, and since the footer's right-hand
#: text elides from the MIDDLE against whatever room the provenance line leaves,
#: the two sides differed in a 200px block of grey 6px type. Which is to say: a
#: fixture divergence that reads exactly like a text-layout fault.
#:
#: Module scope, not two literals. Two copies of a fixture is how a gate stops
#: meaning anything, and this file has now had four of them.
FIXTURE_CONTROL_TEXT = (
    "i=cutoff_cutoff ii=resonance_filterReso iii=detune_detune "
    "iv=envAmt_filterEnv g1=envTime_filterEnvTime g2=drive_drive "
    "C=CL_BA_BG_DA_WB_OS_DV_PO_SO_AN_WA_SE A=S.Gulluni")

#: Flags naming states the v2 surface has no rendering for yet. Empty since
#: 2026-08-03, when `--filter` — the last holdout — was built for the menus'
#: multi-column redesign; kept as the declared home for the next one rather
#: than deleted, because the refusal in `render_v2` reads it and a flag that
#: silently rendered the wrong thing is how `--filter` spent B4 to B8.
V2_UNBUILT: dict[str, str] = {}


def forms_of(item) -> list:
    """Every ValueWell and KnobDial under `item`, in tree order.

    v1's `--hold` collected exactly these two, and the ordering is the flag's
    contract: `--hold 0` is the first macro in the bay. `ScaleSelect` is left
    out on purpose — a scale's touched state is per-option and `held` on its
    root paints nothing.
    """
    found = []
    for child in item.childItems():
        if any(k in child.metaObject().className()
               for k in ("ValueWell", "KnobDial")):
            found.append(child)
        found.extend(forms_of(child))
    return found


#: A representative `pull` per band, for `--fine`. The marker sits at |dx|/3 on
#: the finger's side, so these park it mid-FINE and pinned-at-the-rim — and
#: they are NEGATIVE because a leftward pull is the one every macro has room
#: for (the rightmost has 67px to its right and 1213 to its left), which is
#: also the direction the tests drag.
FINE_PULL = {0: 0, 1: -80, 2: -174}


def hold_a_control(window, args, page: str):
    """Force one control into its touched state, per --hold / --fine.

    Re-applied per page because the page row is rebuilt on every `go()`;
    `Control.held` is settable as well as bound for exactly this
    (`Control.qml`), so no touch sequence has to be synthesised. Returns the
    held control, or None if the flags refuse the page.
    """
    controls = forms_of(window.contentItem())
    if args.hold >= 0:
        if args.hold >= len(controls):
            print(f"--hold {args.hold}: page {page!r} has only "
                  f"{len(controls)} holdable controls", file=sys.stderr)
            return None
        target = controls[args.hold]
    else:
        # --fine alone: the first 14-bit knob, which is the first macro — the
        # bay is on every page, so this cannot miss.
        target = next((c for c in controls if c.property("bits") == 14), None)
        if target is None:
            print("--fine: no 14-bit control on the surface", file=sys.stderr)
            return None
    target.setProperty("held", True)
    if args.fine is not None:
        if target.property("bits") != 14:
            print(f"--fine: control {args.hold} ({target.property('label')!r}) "
                  f"is 7-bit and has no bands; hold a macro", file=sys.stderr)
            return None
        target.setProperty("band", args.fine)
        target.setProperty("pull", FINE_PULL[args.fine])
    settle(4)
    band = ("COARSE", "FINE", "FINEST")[args.fine] if args.fine is not None else "COARSE"
    print(f"held {target.property('label')!r} "
          f"(bits {target.property('bits')}, band {band})")
    return target


#: Note letters, sharps only — `Theme.noteName`'s table, read backwards. One
#: home in QML and one here is two, and they are allowed to be: this parses
#: what a HUMAN typed on a command line, where that one renders what the
#: instrument reported. They are checked against each other by the render
#: itself — ask for `F#4` and the label has to come back saying `F#4`.
_LETTERS = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def echo_strikes(spec: str) -> list:
    """`--echo 'C3,E4,G4'` as `(key, octave, energy)` strikes, the energy
    spread 0.3..1.0 so the drawings' size and warmth rules are exercised."""
    from osmose.qt.models.voices import Voices

    voices = invented_voices(spec)
    span = max(1, len(voices) - 1)
    return [(v.note, max(0, min(Voices.OCTAVES - 1,
                                int((v.note - Voices.PITCH_LO) // 12))),
             0.3 + 0.7 * (i / span))
            for i, v in enumerate(voices)]


def invented_voices(spec: str) -> tuple:
    """`--voices 'F#4,G4'` as `Voice` rows, for LOOKING AT A DRAWING.

    NOT EVIDENCE, and the distinction matters in this project: every other
    fixture here is replayed from a committed capture of real hands on the
    real instrument, precisely so a picture cannot assert something the wire
    never did. This one is typed, so it may be used to answer "do two labels
    collide" and never to answer anything about what the Osmose does.

    Pressures are spread 0.15..0.9 across the run rather than left flat, so
    the octave/orange colour rule and the underlay's own strength and spread
    are all exercised — a chord at one pressure would make three bindings
    look correct that were never asked a varying question.
    """
    from osmose.core.keyboard import Voice

    names = [part.strip() for part in spec.split(",") if part.strip()]
    if not names:
        raise SystemExit("--voices: no note names in it")

    notes = []
    for name in names:
        letter = name[:2] if len(name) > 1 and name[1] == "#" else name[:1]
        octave = name[len(letter):]
        if letter.upper() not in [p.upper() for p in _LETTERS] or not octave:
            raise SystemExit(f"--voices: {name!r} is not a note name "
                             "(try 'F#4', 'G4', 'A#3')")
        index = [p.upper() for p in _LETTERS].index(letter.upper())
        notes.append((int(octave) + 1) * 12 + index)

    span = max(1, len(notes) - 1)
    return tuple(
        Voice(channel=2 + i, note=note, velocity=100, bend=0.0,
              pressure=0.15 + 0.75 * (i / span), slide=0.0,
              started_at=0.0, velocity_known=True)
        for i, note in enumerate(notes)
    )


def _seed_formula(models, state: str) -> None:
    """Put a formula block on the band, for the formula the SELECTION names.

    THE SELECTOR IS NOT A FLAG, and that is the whole reason this reads the
    model rather than taking a number: the readout's one hazard is a block
    describing a formula other than the one the selected cell names, and a
    script that could seed a mismatch by hand would be a fixture that diverges
    from what the wiring does — which arrives, every time, as a layout fault.
    `--formula miss` is the ONE way to render the mismatch, and it says so in
    its name.

    The macros AND the config are formula A of "the analog", off the real
    capture: X uses no macro, Y and Z both use macro i; the operator is
    fAdd (W+X+Y+Z), W is a constant that contributes nothing (idHeightW is
    0), and the blend is psMacro.
    """
    names = models.matrix.selected["formula"]
    if not names:
        print(f"--formula: the selected cell holds "
              f"{models.matrix.selected['reading']!r} and names no formula — "
              f"the band draws neither the lane nor the button, which IS a "
              f"state worth rendering", file=sys.stderr)
    if state == "reading":
        models.matrix.set_formula(
            "reading", names, {}, 0,
            "reading formula — a whole configuration, about 1.4s")
        return
    if state == "unanswered":
        models.matrix.set_formula(
            "unanswered", names, {}, 0,
            "the instrument did not describe it — ask again")
        return
    # `miss` seeds a block for a DIFFERENT formula, which is the failure the
    # whole design exists to prevent: the lane must read "macros not read"
    # and the letter beside it must still say what the cell holds.
    selector = (names % 22) + 1 if state == "miss" else names
    analog_a_config = {"operator": 0, "blend": 3, "w_shape": 0, "w_height": 0,
                       "w_multiplier": 4, "x_multiplier": 3,
                       "y_multiplier": 4, "z_multiplier": 4}
    models.matrix.set_formula("read", selector, {"X": 0, "Y": 1, "Z": 1}, 79,
                              "", analog_a_config)


def _seed_formula_peek(models) -> None:
    """Hold formula A's own swatch — `value_palette()`'s first FORMULA
    entry, selector 1 — as `MatrixCell.qml`'s Timer would after 450ms, and
    answer it: the SAME "the analog" numbers `_seed_formula` uses, so a
    render sitting beside `--formula read` shows a recognisable face.

    UNLIKE `_seed_formula`, THE SELECTOR IS NOT READ OFF THE SELECTION — the
    whole point of the peek is that it names the SWATCH under the finger,
    never whatever the selected cell (if any) currently holds. `--select`
    may still be given alongside this flag; it changes which cell the
    picker would commit a tap to and nothing about what the peek shows.
    """
    models.matrix.beginFormulaPeek(1)
    analog_a_config = {"operator": 0, "blend": 3, "w_shape": 0, "w_height": 0,
                       "w_multiplier": 4, "x_multiplier": 3,
                       "y_multiplier": 4, "z_multiplier": 4}
    models.matrix.set_formula("read", 1, {"X": 0, "Y": 1, "Z": 1}, 79, "",
                              analog_a_config)


def build_v2(app, args, param_map):
    """A shown v2 surface, with its models. Returns (window, models)."""
    from osmose.qt import app as qtapp
    from osmose.qt.config import resolve_all as v2_faces
    from osmose.store.presets import PresetDatabase

    # IN MEMORY, NEVER `PresetDatabase.load()`. Opening the real file from the
    # v2 package MIGRATES IT to revision 0007, and v1's Alembic chain stops at
    # 0004 — so `upgrade()` fails, the store marks itself untrustworthy, and the
    # panel comes up with an empty browser. A screenshot script is the last
    # thing that should be able to do that, and it would do it silently.
    # ── THE LIBRARY, FROM THE TRACKED EXPORT ─────────────────────────────
    #
    # In memory, and then filled from `preset_database.json` — which is the
    # same file `preset_database.db` was rebuilt from, so the two surfaces are
    # browsing the same ~600 presets. Without this the v2 browser is EMPTY, and
    # `--compare presets` would diff a full grid against "nothing matches" and
    # report 100% for a reason that has nothing to do with the layout.
    #
    # In memory rather than the real file for the reason below, which has bitten
    # once and is not recoverable.
    # THE EXPORT LIVES IN THE PRIVATE osmose-data CHECKOUT since 2026-09-28
    # (the store resolves it); a public clone has none, and renders the
    # suite's own generated library instead — the same shape, invented names.
    store = PresetDatabase("sqlite:///:memory:")
    export = EXPORT_PATH
    if not export.exists():
        export = ROOT / "tests" / "fixtures" / "library-synthetic.json"
    if export.exists():
        store.import_json(export)

    # ── THE MIDI RING, SEEDED, THROUGH THE SHELL'S OWN FACTORY ───────────
    #
    # `build_shell`'s default is no ring at all, and the INFO view's WIRE pane
    # would then render `the midi ring is off` — a true statement about this
    # process and a useless screenshot. Substituted rather than filled
    # afterwards because `Wiring` hands `engine.ring` to `Wire` DURING
    # `build_shell`: a ring made later is a ring the model was never given,
    # which is the eighth version of "anything the wiring does, a fixture has
    # to do too". The seed is `tests/surface.py`'s, so the PNG and the suite
    # are looking at one wire.
    from tests.surface import RING_MB, seeded_ring

    # `--wire-proxied` wants the OPPOSITE of the seed above: a ring that is
    # real (`Wire.available`) but genuinely empty, because that is what a
    # proxied session's own ring actually is — `build_router`'s proxy branch
    # never feeds it. Left as `qtapp.build_ring` (a no-op "swap"), which
    # builds through the SAME real factory production does.
    real_ring, qtapp.build_ring = qtapp.build_ring, \
        qtapp.build_ring if args.wire_proxied else seeded_ring

    # ...AND `build_router` IS FAKED ONLY FOR `--wire-proxied`, the same way
    # `tests/surface.py`'s own `Surface` fakes it: `build_shell` reads
    # `proxy_tcp`/`proxy_socket` off its OWN arguments to decide `proxied`
    # regardless of what actually builds the router, so the fake never has
    # to look real — no socket, real or fake, is ever touched. Without this,
    # passing `proxy_tcp` through to the REAL `build_router` would attempt
    # an actual network connection to a host that does not exist.
    real_router = None
    proxy_kwargs = {}
    if args.wire_proxied:
        from osmose.wire.router import Router

        def fake_router(serial_device=None, *, offline=False, ring=None,
                        proxy_tcp=None, proxy_socket=None, proxy_token=None):
            return Router()

        real_router, qtapp.build_router = qtapp.build_router, fake_router
        proxy_kwargs = {"proxy_tcp": ("render-ui-fake-proxy.invalid", 1)}

    try:
        shell = qtapp.build_shell(param_map, no_midi=True, rotation=args.rotate,
                                  store=store, ring_mb=RING_MB,
                                  faces=v2_faces(), parent=app,
                                  fake_wifi=(args.fake_wifi or args.wifi
                                             or args.wifi_password),
                                  **proxy_kwargs)
    finally:
        qtapp.build_ring = real_ring
        if real_router is not None:
            qtapp.build_router = real_router
    if shell.window is None:
        raise SystemExit("the v2 QML failed to load")

    # Animations do not advance reliably under the offscreen/software backend,
    # so a grab can catch a transition half-finished. Freeze them — and unlike
    # v1, where this was a one-way copy that had already happened, it now
    # propagates through the bindings Theme reads.
    shell.models.ui.freeze_animations()

    models = shell.models
    models.device.set_seen(not args.offline, "Osmose:Osmose  20:1")
    models.device.set_syncing(bool(args.syncing))
    if args.scan == "running":
        models.device.set_scan(running=True, mode="unscanned", done=137,
                               total=412, found=118, eta=551, name="abyss lands")
    models.transport.set_clock(120.0, False, 0)
    # THE CONTROL SOCKET. The path is always seeded — a running appliance
    # always has one, so the INFO view's "no control socket" is a state no
    # screenshot should be OF — and a client only when `--remote` asks. The
    # badge is drawn for `yield`/`offline` and never for `share`, which is
    # exactly what `--remote share` is for: seeing that it stays dark.
    models.remote.set_state(
        mode=args.remote or "share",
        clients=([{"client": "osmosectl 2.6.1", "peer": "unix",
                   "instrument": args.remote, "since": time.time() - 194}]
                 if args.remote else []),
        socket="/run/osmose/osmose.ctl", tcp="")

    # ── THE FIXTURE ─────────────────────────────────────────────────────
    #
    # SEVEN of these diverged from what the wiring does during Stage B, and
    # every one of them showed up in the pixel gate as a layout fault — the
    # macro spread (9.44%), the two slot counts, an empty library (78.82%),
    # unopened modals (70.66%), the preset's address, the control text, and
    # `--dim` at 100%. The gate is gone and the discipline is not: anything
    # `wiring.adopt()` does, this has to do too, or a screenshot is of a state
    # the app cannot actually be in.
    models.params.apply_labels(dict(zip(
        [f"macro_{n}" for n in range(1, 7)],
        ["cutoff", "resonance", "detune", "envAmt", "envTime", "drive"])))
    models.params.set_slider_macro(1)

    # THE PRESET PANEL'S HALF OF THE SAME FIXTURE. The name, the credit and the
    # twelve tags are the worst case the panel is budgeted against.
    models.current.set_identity(
        name=args.name, author="S.Gulluni",
        tags=("CL", "BA", "BG", "DA", "WB", "OS", "DV", "PO", "SO", "AN",
              "WA", "SE"))
    models.current.set_slider_macro(models.params.slider_param_id)
    # ...AND WHERE IT LIVES, which only the STORE can say — a dump reports what
    # is loaded and never where it came from. `wiring._locate` does this in the
    # running app, off the same one lookup; without it the patch detail reads
    # "not in the database" beside a RESTORE it has greyed out, against v1
    # showing "bank 33 · preset 126", a category chip and a star. That is the
    # fourth time a fixture has diverged from what the wiring does, and every
    # one of them presented as a layout fault in the gate.
    located = store.get(args.name)
    if located is not None:
        category = tag_category_of(list(located.tags))
        models.current.set_address(
            known=True, placed=located.placed,
            bank=located.bank if located.placed else -1,
            program=located.program if located.placed else -1,
            favourite=located.favourite, category=category,
            categoryName=tag_expand(category) if category else "")
    # ...AND THE BROWSER HAS TO BE TOLD TOO. In the running app `wiring.py`
    # tells both from one `PresetIdentity`; here the models are driven directly,
    # so a fixture that sets only `CurrentPreset` leaves the browser with no
    # highlighted row and opening at the top instead of at what is loaded.
    models.library.set_current(args.name)
    # AND THE TWO SLOT COUNTS, which the wiring supplies in the running app and
    # a fixture driving the models directly has to hand over itself. Without
    # them the device menu and the scan panel both read zero — and v1 computes
    # its own from its store. Third time this exact shape has appeared: anything the
    # WIRING does, a hand-driven fixture must do too.
    models.library.set_slots(unscanned=len(store.unscanned_slots()),
                             empty=len(store.empty_slots()))
    # ...AND TWO SAVED SETTINGS ON THE LOADED PRESET, for `--settings` and
    # `--save-setting` — the store is in memory, so nothing the owner saved
    # is touched, and the browser is handed them the way `_reload_settings`
    # hands them in the running app. INVENTED NAMES on a real slot: what the
    # picture is evidence of is the cell and the prefill, not any setting.
    if (args.settings or args.save_setting) and located is not None \
            and located.placed:
        empty = {"v": 1, "knobs": {}, "cells": {}, "config": {},
                 "formulas": {}}
        for name in ("verse", "chorus wide"):
            store.save_setting(located.bank, located.program, name, empty)
        models.library.setSettings(store.all_settings())
    # DECODED from the committed capture rather than typed out, for the reason
    # the badge is a picture of twenty-five real connections,
    # and invented ones draw a badge no preset can wear.
    dump_fixture = ROOT / "tests" / "fixtures" / "config-dump-alpha.json"
    captured = decode_v2(
        [mido.Message.from_bytes(b) for b in json.loads(dump_fixture.read_text())])
    models.current.set_ribbon(stripes(captured.cells))
    # ...AND THE SAME CELLS INTO THE MATRIX EDITOR, then `reopen()`. Anything
    # `wiring.adopt()` does, this has to do too — and this one fails in the way
    # the other six did, as a LAYOUT fault: without the cells the grid draws no
    # rows at all and reads as a band that failed to bind, and without the
    # `reopen()` the window sits at column 0 where this preset has nothing, so
    # a fully patched preset renders twelve empty columns.
    models.matrix.set_cells(captured.cells)
    # ...and the RESET baseline, as `wiring` supplies it at a preset's first
    # cells — without it every `--points` render says "stored state unknown"
    # and the orange changed-mark cannot appear at all.
    models.matrix.set_baseline(captured.cells)
    models.matrix.reopen()
    # ...AND THE PATCH ITSELF, off the same capture. Six of the detail's rows,
    # the whole matrix view and both provenance lines read this dict, and an
    # unset one draws "no dump read yet" over a page that is otherwise fully
    # populated — which looks like a decode failure rather than like a fixture
    # that was not told.
    patch = patch_from_dump(captured)
    patch["text"] = FIXTURE_CONTROL_TEXT     # see the constant; v1 does the same
    models.current.set_patch(patch)
    # ...AND THE RAW HALF OF THE SAME STATEMENT into the matrix model —
    # `wiring._on_patch`'s own pairing, the SEVENTH "anything the wiring
    # does, a hand-driven fixture must do too" in this function: without it
    # the CONFIG editor's field list renders every reading as "—" over a
    # band that is plainly showing the values.
    models.matrix.set_config(patch.get("matrixConfig", {}))
    # ...AND THE SESSION'S IDENTITY, off the same capture rather than typed —
    # `wiring.adopt()` reads it from the snapshot, so a fixture that skipped it
    # would render the device menu's INSTRUMENT line as "not yet stated"
    # against a connected, fully seeded surface, which is exactly the state
    # that wording exists to distinguish from this one. `--offline` leaves it
    # unset the way a session with no instrument genuinely is.
    if not args.offline:
        models.device.set_identity(captured.identity)
    # ...AND SOMETHING SOUNDING, or the arp page's voice lane renders only its
    # empty state and the one drawing of the keyboard on this surface never
    # appears in a screenshot. The same real moment `tests/surface.py` seeds —
    # replayed from a committed performance, not typed — so the PNG and the
    # suite are looking at one fixture.
    from tests.surface import sample_voices
    models.voices.set_voices(invented_voices(args.voices) if args.voices
                             else sample_voices())
    # ...and a TRANSPOSED preset, for the badges that state it: the patch
    # the fixture seeded, with only the offset changed.
    if args.transpose:
        models.current.set_patch({**models.current.patch,
                                  "transpose": args.transpose})

    # THE MODALS, driven through `ViewState` rather than by poking the window.
    # That is the whole reason `ViewState` does double duty — it is the stable
    # driving surface for tests and for this script, and v1's
    # `window.setProperty("deviceOpen", ...)` is what it replaces.
    if args.device:
        # `DeviceView`, the separate destination this used to open, retired
        # 2026-08-07 into `InfoView`'s own DEVICE tab (labelled SYSTEM) —
        # the ordinary `infoOpen = true; infoView = "device"` idiom
        # `--detail`/`--info` below already use for their own tabs.
        models.view.infoOpen = True
        models.view.infoView = "device"
    if args.scan:
        if args.scan == "running":
            models.device.set_scan(running=True, mode="unscanned", done=137,
                                   total=412, found=118, eta=551,
                                   name="abyss lands")
        models.view.scanOpen = True

    # POINTS/MATRIX/FORMULAS ARE ALL A PAGE, NOT AN `infoOpen` TAB,
    # since the 2026-08-06 global-nav promotion (docs/superpowers/specs/
    # 2026-08-06-global-nav-design.md §3.1) — `ViewState.page = "points"`
    # rather than `infoView = "points"`, which the tuple refuses these
    # days. `--matrix`/`--formulas` joined this block the SAME day CONFIG
    # and FORMULAS left `InfoView` for `MatrixEditor.qml`'s own corner
    # toggle — `Matrix.infoMode`, not `ViewState.infoView`, is what selects
    # them now. Handled BEFORE the `infoOpen` block above and below because
    # none of these three open it.
    if (args.points or args.matrix or args.formulas
            or args.formulas_written or args.formulas_page
            or args.formula_field or args.matrix_close):
        models.view.page = "points"
        if args.select:
            row, _, col = args.select.partition(",")
            models.matrix.select(int(row), int(col))
        elif args.pick:
            # The palette is REFUSED with nothing selected — there would be
            # nowhere for the value to go — so a flag that opened it
            # without one would render the plain grid and look like the
            # flag had done nothing.
            models.matrix.select(13, 13)
        if args.matrix:
            # CONFIG — the corner toggle's own occupant, re-homed off
            # `InfoView`'s old `matrix` tab. Nothing else in this block
            # applies to it: it describes no cell and has no picker.
            models.matrix.setInfoMode("config")
            if args.config_edit is not None:
                # The 2026-08-09 editor takeover — the same QML-side state
                # a real group-block tap sets (`editing`, then `editingId`
                # for one field's own editor). The write path behind what
                # this renders is INERT (`config_fields.
                # CONFIG_WRITES_VERIFIED` is False), which is exactly why
                # the render exists: the gate's own notice is part of the
                # picture.
                run_for(0.2)
                band = find(shell.matrix_window.contentItem(),
                            "matrixConfigBand")
                if band is None:
                    raise SystemExit("no matrixConfigBand in the tree")
                band.setProperty("editing", True)
                if args.config_edit != "list":
                    band.setProperty("editingId", int(args.config_edit))
        if args.edited and args.select:
            # An unconfirmed edit over the selected cell — `set_pending`,
            # exactly what a real write lays over the grid — so the orange
            # changed-mark, the band's EDITED tag and RESET's count all
            # render. Value 5 (a constant) against the capture's X.
            row, _, col = args.select.partition(",")
            models.matrix.set_pending(
                ((int(row), int(col), 5, False, 0, 0),))
        if args.pick:
            models.matrix.beginPick()
            if args.axes:
                # BOTH flags: the help AS ENTERED FROM THE PICKER — the
                # band's own HELP button — where the VALUES section leads
                # the right lane and CLOSE returns to the palette.
                # `--help-topic` aims it exactly as a chip would.
                models.matrix.beginHelp(args.help_topic)
        elif args.axes:
            # The HELP view — the third occupant of the grid's rectangle.
            # No selection needed: the axes are a fact about the
            # instrument, not about any cell. `--help-topic` aims it.
            models.matrix.beginHelp(args.help_topic)
        if args.formula_peek:
            if not args.pick:
                print("--formula-peek needs --pick — there is no swatch to "
                      "hold without the palette open", file=sys.stderr)
            else:
                _seed_formula_peek(models)
        if args.formula is not None:
            _seed_formula(models, args.formula)
            if args.formula_detail and args.formula == "read":
                # The band's own three-tap mechanism: `beginFormulaDetail`
                # is refused unless the readout is already `known`, which
                # `_seed_formula("read", ...)` just made true.
                models.matrix.beginFormulaDetail()
        # `--dock` existed for one afternoon; VERIFY and HELP are on
        # `MatrixPage`'s own header row now and every `--points` render
        # shows them.

        # FORMULAS — the standalone editor, re-homed off `InfoView`'s old
        # `formulas` tab onto the SAME corner toggle CONFIG uses.
        # `FormulasView.qml` itself is unchanged, so this is the identical
        # seed the old `InfoView` branch below used to carry, moved up
        # here because the door it is reached through moved. Browsing
        # formula E first, because the capture's own cell (14, 28) HOLDS
        # it: the chip renders used, the face renders known, and the
        # persistent in-use warning is on screen — the state the design
        # most needed a picture of. The block is seeded as the wiring
        # would seed it (`set_formula`, raw macros + config), with every
        # 2026-08-06 field in a non-default state so all sixteen editor
        # rows list.
        if (args.formulas or args.formulas_written or args.formulas_page
                or args.formula_field):
            models.matrix.setInfoMode("formulas")
            models.matrix.browseFormula(5)
            models.matrix.set_formula(
                "read", 5, {"X": 0, "Y": 1, "Z": 1}, 79, "",
                {"operator": 0, "blend": 3, "blend_macro": 4,
                 "w_shape": 2, "w_shape_accessory": 4, "w_height": 42,
                 "w_negative": 1, "w_multiplier": 4, "x_multiplier": 3,
                 "y_multiplier": 4, "z_multiplier": 4, "w_scale": 1,
                 "w_scale_macro": 0})
            if args.formulas_written:
                # ...after a write: the SENT status (never "done" —
                # nothing here is acknowledged) and the persistent recall
                # note, worded for a player who has not read the traps.
                models.matrix.report_formula_write(
                    "sent", "W height sent — the Osmose acknowledges "
                            "nothing; a recall is the undo")
            if args.formulas_page:
                # `FormulasView.qml`'s OWN `page` property (0 SHAPE, 1
                # AXES, 2 MACROS) — reached through the tree because
                # `Matrix` owns no notion of which of the three pages is
                # showing; that state belongs to the view alone, the same
                # way `editingKey` always has. `shell.matrix_window`, not
                # `shell.window` — `FormulasView` lives in the matrix
                # editor's own top-level window since 2026-08-07.
                page_index = {"shape": 0, "axes": 1, "macros": 2}[
                    args.formulas_page]
                run_for(0.2)
                view = find(shell.matrix_window.contentItem(),
                           "matrixFormulasBand")
                if view is None:
                    raise SystemExit("no matrixFormulasBand in the tree")
                view.setProperty("page", page_index)
            if args.formula_field:
                # The field's own FULL-PANEL editor, holding the rows area
                # (the 2026-08-09 redesign — the inline unfold this flag
                # was added to document is gone). `editingKey` alone
                # decides which field's editor is up, whatever page the
                # row lives on, so --formulas-page is only needed if the
                # LIST behind the takeover should be a specific page too.
                run_for(0.2)
                view = find(shell.matrix_window.contentItem(),
                           "matrixFormulasBand")
                if view is None:
                    raise SystemExit("no matrixFormulasBand in the tree")
                view.setProperty("editingKey", args.formula_field)

    # `--detail` opens `InfoView` on PRESET — the one view `PatchDetail.
    # qml` left here before CONFIG followed it back out again 2026-08-06.
    # `--info`/`--wire`/`--wire-proxied` open it on DIAGNOSTICS instead,
    # `Diagnostics.qml`'s own content, the SAME day's consolidation's
    # other tab.
    if args.detail:
        models.view.infoOpen = True
        # AFTER `infoOpen`, never before: opening the screen resets the tab
        # to DIAGNOSTICS, so setting it first would be undone on the way
        # in. That reset is deliberate — see `ViewState.infoOpen`. Always
        # `patch` — CONFIG left this screen 2026-08-06, so `--detail` has
        # only the one other tab left to land on.
        models.view.infoView = "patch"
    if args.info or args.wire or args.wire_proxied:
        models.view.infoOpen = True
        models.view.infoView = "diagnostics"
        # A SESSION'S WORTH OF LINES, through the real logger and the real
        # poll — the fixture rule: anything the wiring does, a hand-driven
        # fixture must do too, and the wiring's whole path is "records
        # land in the ring, the tick drains them". Without this the pane
        # renders its empty state, which no running appliance ever shows
        # (the startup banner is logged before the first tick).
        midi_log = applog.logger("midi")
        midi_log.info("opened Osmose:Osmose 20:1")
        midi_log.info("recall bank 33 program 120 — waiting for the device")
        midi_log.info("dump: 943 messages, streams [0 1 5 6 12 14 15 20] "
                      "at +1.42s — substantive [text matrix]")
        applog.logger("scan").warning(
            "device is dumping faster than we can use")
        midi_log.info("reading mark off after 943 messages at +1.42s")
        # The second poll retires the flash the fault below arms, unless
        # --fault asked for it: the view covers the header here, and a
        # flash left armed would leak into --page renders after this one.
        applog.logger("qml").warning(
            "AppShell.qml:801: TypeError: Property 'recall' of object "
            "Library is not a function", extra={"fault": True})
        models.log.poll(0.0)
        if not args.fault:
            models.log.poll(1e9)
        # ...AND THE OTHER PANE, on request. `--wire` is `--info` with the
        # right-hand pane switched over: `Wire.watching` follows the list's
        # own visibility, so the pane fills itself the moment it is on
        # screen and one `poll` is all a still picture needs. The filters
        # are CYCLED rather than set, because a cycle is the only way the
        # panel can reach them and a render that could reach a state the
        # finger cannot would be a render of nothing. `--wire-proxied`
        # implies this too — see `build_v2` for the unseeded ring and the
        # faked `proxy_tcp` that put `Wire` into its fourth empty state.
        if args.wire or args.wire_proxied:
            models.view.detailPane = "wire"
            cycles = {"direction": models.wire.cycleDirection,
                      "port": models.wire.cyclePort,
                      "channel": models.wire.cycleChannel,
                      "kind": models.wire.cycleKind}
            for name in [n.strip() for n in (args.wire_filter or "").split(",")
                         if n.strip()]:
                if name not in cycles:
                    raise SystemExit(
                        f"--wire-filter: no filter {name!r}; there are "
                        f"{', '.join(sorted(cycles))}")
                cycles[name]()
            models.wire.paused = args.wire_paused
            models.wire.poll(0.0)

    # ── The fault flash, on request ──────────────────────────────────────
    #
    # One fault, drained the way the tick drains it, and the flash stays up:
    # nothing else in this script polls, so the 4 s never elapse and the
    # header wears `FAULT` in every page rendered by this run. The record is
    # the RESTORE TypeError as the Qt bridge would have carried it.
    if args.fault and not args.info:
        applog.logger("qml").warning(
            "AppShell.qml:801: TypeError: Property 'recall' of object "
            "Library is not a function", extra={"fault": True})
        models.log.poll(0.0)

    # ── B6's layers ──────────────────────────────────────────────────────
    #
    # Set on the MODEL, and nothing overwrites it: `build_shell` now builds an
    # `IdlePolicy` that would publish `awake` on its next tick, and this script
    # never starts the timers. `--saver` is applied by `render_v2`, which has
    # to reach into the tree for the piece index.
    if args.dim:
        models.device.set_idle_state("dim")
    elif args.saver is not None:
        models.device.set_idle_state("saver")
        # ...AND THE POLICY GOES TOO. On `offscreen` the window receives no
        # input and the policy's timers are never started, so nothing would
        # overwrite the state — but `IdlePolicy` is an application-wide EVENT
        # FILTER, and while `--platform` could open a real, focused, moused-over
        # window (2026-08-05 to 2026-09-25) its first event published `awake`
        # and the grab was of the FX page. `close_policies()` is the shell's
        # own explicit lifetime for it (an event filter is a global cost that
        # otherwise outlives its owner), so this is the documented door rather
        # than a poke, and it stays: a saver render never wants to be woken.
        shell.close_policies()

    if args.stale:
        facets = (list(STALE_FACETS) if args.stale == "all"
                  else [f.strip() for f in args.stale.split(",") if f.strip()])
        # `set_facets` raises on an unknown facet, which is what should happen
        # to a typo on the command line too.
        models.stale.set_facets({f: True for f in facets})

    if args.demo:
        # Spread values out; a screen of identical half-full wells tells you
        # nothing about whether the design reads.
        #
        # SCALED TO EACH PARAMETER'S OWN RANGE, not applied raw. The spread is
        # written in 7-bit and the six macros are 14 — raw, `macro_1` got 96 of
        # 16256, a hub reading of `0.59` with the arc empty on all six, which
        # is a state the real panel would show only for a preset parked at the
        # floor. The sixth fixture divergence, same shape as the other five:
        # the wiring applies a dump's own values and a dump's macro is
        # `msb << 7 | lsb`, which is exactly what `96 * 16256 // 127` comes to
        # (12288 = 96 << 7, the fraction zero). A 7-bit control at (0, 127)
        # reduces to the raw value, so 29 of the 35 render byte-identically —
        # and `transpose` (36..84) stops being handed values outside its own
        # declared range and silently clamped.
        spread = [96, 38, 112, 64, 24, 81, 52, 70, 15, 103, 45, 90]
        models.params.apply(
            {p.id: p.lo + spread[i % len(spread)] * (p.hi - p.lo) // 127
             for i, p in enumerate(param_map.params)
             if p.widget in ("fader", "knob")})
    # An echo, which has four dials where a reverb has six, so the two the
    # algorithm does not use are off the row rather than drawn empty. Pedal 2 is
    # set to CC 12 to agree with the slider macro above — they are one
    # assignment on the Osmose, and a screenshot showing them disagree would be
    # a screenshot of a bug that only exists in the fixture.
    models.params.apply({"fx_algorithm": 4, "pedal_2": 12})

    # ── ONE PARAMETER, BY HAND ───────────────────────────────────────────
    #
    # LAST, so it beats `--demo`'s spread and the two lines above it. The
    # fixture only ever sets knobs and faders, so before this there was no way
    # to look at a SEGMENTED control holding anything but its default — and
    # `mono_switch` at 0 and `mono_switch` at 8 are the two states that were
    # drawing identically. A screenshot could not show the fault because a
    # screenshot could not reach the state.
    for assignment in args.set or ():
        name, _, raw = assignment.partition("=")
        name = name.strip()
        try:
            param_map.by_id(name)
        except KeyError:
            raise SystemExit(f"--set: no parameter {name!r}") from None
        try:
            models.params.apply({name: int(raw)})
        except ValueError:
            raise SystemExit(f"--set {name}: {raw!r} is not a number") from None

    # `--matrix-close` — AFTER every other seed, so the render shows what
    # the x actually restores: the SAME page/formula/cell state `--points`/
    # `--formulas`/etc. above just built, with only the WINDOW swapped
    # back. `ViewState.closeMatrixWindow()` is the identical slot the ×'s
    # own `TapHandler` calls.
    if args.matrix_close:
        models.view.closeMatrixWindow()
        run_for(0.1)

    # THE MATRIX EDITOR IS ITS OWN TOP-LEVEL WINDOW, since 2026-08-07 —
    # `MatrixWindowRouter` already flipped which of `shell.window`/`shell.
    # matrix_window` is mapped the instant `models.view.page = "points"`
    # was set above (it is a live connection to `pageChanged`, not
    # something this script has to drive by hand). What THIS script has to
    # get right is which one it hands back: every `--points`/
    # `--matrix`/`--formulas`/`--formulas-written`/`--formulas-page` render
    # needs the MATRIX window, `--matrix-close` puts it back on the main
    # one, and everything else needs the main one from the start —
    # `render_v2` below reads whichever this returns for every grab and
    # every `find()`.
    matrix_flags = (args.points or args.matrix
                    or args.formulas or args.formulas_written
                    or args.formulas_page or args.formula_field)
    target = (shell.matrix_window
              if matrix_flags and not args.matrix_close
                 and shell.matrix_window is not None
              else shell.window)
    target.show()
    settle(14)   # the first grab lands mid-layout otherwise
    return target, models, shell


def render_v2(app, args, param_map) -> int:
    refused = sorted(name for name in V2_UNBUILT
                     if getattr(args, name, None) not in (None, False, -1))
    if refused:
        print("the v2 surface has no " + ", ".join(refused)
              + " yet:\n  " + "\n  ".join(f"--{n}: {V2_UNBUILT[n]}" for n in refused),
              file=sys.stderr)
        return 2

    window, models, shell = build_v2(app, args, param_map)

    # ── THE FILTER MENUS, which are a STATE of the presets page ──────────
    #
    # `openGroup` lives on the browser ITEM rather than on a model — the
    # Repeater's menus share it so exactly one is ever down — so this is set
    # through the tree, the way `--saver` reaches its piece index. The library
    # here is the tracked export in an in-memory store, so `--filter
    # Character` renders the REAL 37-code menu and not the fixture's two.
    if args.filter:
        if not models.view.go("presets"):
            print("no presets page", file=sys.stderr)
            return 1
        settle(4)
        offered = [g["group"] for g in models.library.filterGroups]
        if args.filter not in offered:
            print(f"no filter group {args.filter!r}; this library offers "
                  f"{', '.join(offered)}", file=sys.stderr)
            return 1
        browser = find(window.contentItem(), "presetBrowser")
        if browser is None:
            print("no presetBrowser in the tree", file=sys.stderr)
            return 1
        if args.overflow:
            # The provoked state, set on the menu ITEM the way the test does:
            # `codes` is a var property, so setProperty replaces the Library
            # binding for the life of this render. The names are sized like
            # real Character names so the columns come out honest widths.
            def is_menu(item):
                return (isinstance(item.property("group"), str)
                        and item.property("group") == args.filter
                        and item.property("codes") is not None)

            def first(item):
                for child in item.childItems():
                    if is_menu(child):
                        return child
                    found = first(child)
                    if found is not None:
                        return found
                return None

            menu = first(browser)
            if menu is None:
                print(f"no {args.filter!r} menu item in the tree",
                      file=sys.stderr)
                return 1
            menu.setProperty("codes",
                             [{"code": f"Z{i:02d}",
                               "name": f"Invented Group {i:02d}"}
                              for i in range(args.overflow)])
            settle(2)
        browser.setProperty("openGroup", args.filter)
        # `place()` runs when the panel turns visible and again when its
        # measured width lands; a real frame lets both happen before the grab.
        run_for(0.1)
        image = window.grabWindow()
        if image.isNull():
            print("grab failed for the filter menu", file=sys.stderr)
            return 1
        path = args.out / f"v2-filter-{args.filter.lower()}.png"
        image.save(str(path))
        print(f"{path}  {image.width()}x{image.height()}")
        return 0

    # ── THE BROWSER'S SEARCH, which forks the ✕'s job ────────────────────
    #
    # With text in the box the ✕ CLEARS rather than closes (2026-08-03), and
    # wears coral to say so. That state exists only while somebody has typed,
    # so no page flag can reach it — `--search alen` renders the clearing ✕
    # and `--search ""` the closing one, the pair a reader compares. The
    # library is the tracked export, so the result count over the grid is a
    # real narrowing and not the fixture's two rows.
    if args.search is not None:
        if not models.view.go("presets"):
            print("no presets page", file=sys.stderr)
            return 1
        settle(4)
        models.library.setSearch(args.search)
        run_for(0.1)
        image = window.grabWindow()
        if image.isNull():
            print("grab failed for the browser", file=sys.stderr)
            return 1
        state = "empty" if args.search == "" else args.search
        path = args.out / f"v2-browser-search-{state}.png"
        image.save(str(path))
        print(f"{path}  {image.width()}x{image.height()}")
        return 0

    # ── SAVED SETTINGS: the browser's setting cells, and the SAVE modal ──
    #
    # `--settings` is the browser opened on the loaded preset, whose two
    # settings `build_v2` seeded — the browser centres on the loaded row, and
    # a preset's settings follow it, so both are on screen with no search.
    # `--save-setting` is the panel's + already tapped: the modal up over the
    # page, its name prefilled as it opens ("setting 1", the two seeded names
    # leaving 1 free).
    # ── WI-FI and the keyboard's symbols page ────────────────────────────
    # Always against `--fake-wifi`'s four networks: the Mac has no nmcli, and
    # a picture of the panel must not depend on which room it was taken in.
    if args.wifi or args.wifi_password or args.keyboard_symbols:
        if args.keyboard_symbols:
            models.view.go("presets")
            settle(2)
            browser = find(window.contentItem(), "presetBrowser")
            browser.setProperty("typing", True)
            settle(2)
            find(window.contentItem(), "searchKeyboard").setProperty("page", "symbols")
            stem = "keyboard-symbols"
        else:
            models.view.infoOpen = True
            models.view.infoView = "device"
            for _ in range(3):
                models.wifi.poll(time.monotonic())
                settle(1)
            _tap_item(find(window.contentItem(), "wifiOpen"))
            for _ in range(3):
                models.wifi.poll(time.monotonic())
                settle(1)
            stem = "wifi"
            if args.wifi_password:
                rows = find_all(window.contentItem(), "wifiRow")
                _tap_item(next(r for r in rows if r.property("ssid") == "MakerSpace-5G"))
                stem = "wifi-password"
        settle(4)
        run_for(0.1)
        image = window.grabWindow()
        if image.isNull():
            print(f"grab failed for {stem}", file=sys.stderr)
            return 1
        path = args.out / f"v2-{stem}.png"
        image.save(str(path))
        print(f"{path}  {image.width()}x{image.height()}")
        return 0

    if args.settings or args.save_setting:
        if args.settings:
            if not models.view.go("presets"):
                print("no presets page", file=sys.stderr)
                return 1
        else:
            models.view.saveSettingOpen = True
        settle(4)
        run_for(0.1)
        image = window.grabWindow()
        if image.isNull():
            print("grab failed for the settings", file=sys.stderr)
            return 1
        stem = "browser-settings" if args.settings else "save-setting"
        path = args.out / f"v2-{stem}.png"
        image.save(str(path))
        print(f"{path}  {image.width()}x{image.height()}")
        return 0

    # ── THE SCREENSAVERS, which are not pages ────────────────────────────
    #
    # Found by objectName rather than driven through a model, because each
    # needs its OWN index set: the saver cycles on a 45-second dwell and would
    # otherwise decide which piece a screenshot caught. `build_v2` has already
    # put `idleState` at `saver`; this only chooses the piece.
    if args.saver is not None:
        saver = find(window.contentItem(), "screensaver")
        if saver is None:
            print("no screensaver in the tree", file=sys.stderr)
            return 1
        # THE RANDOM SEAM, PINNED — the only way to look at a piece that rolls
        # itself. The aurora draws a fresh energy and tilt on every activation
        # (green and quiet at 0, pink and steep at 1), so without this a
        # screenshot of it is one sample of a continuum and two runs are not
        # comparable. `randomOverride` is the saver's own documented seam and
        # it feeds `chance()`, which is what those rolls read.
        if args.saver_chance is not None:
            saver.setProperty("randomOverride", args.saver_chance)
        written = []
        # ASK THE QML HOW MANY THERE ARE. This was `range(5)` while the saver
        # held five pieces, so adding a sixth left `--saver -1` — the flag whose
        # whole job is "render every one" — silently rendering all but the new
        # one, and reporting success. A count restated in a second file is a
        # count that goes stale in exactly the change that makes it matter.
        for i in (range(saver.property("count")) if args.saver < 0
                  else [args.saver]):
            saver.setProperty("index", i)
            # `--echo`: a remembered phrase, struck into the piece one note
            # every quarter-second so the still shows notes at different
            # ages. INVENTED, like --voices: evidence about the drawing only.
            if args.echo:
                run_for(0.3)
                for key, octave, energy in echo_strikes(args.echo):
                    models.note_echo.struck.emit(key, octave, energy, False)
                    run_for(0.25)
            # REAL TIME, not just processEvents. Every piece here is driven by
            # a QML `Timer`, and processEvents returns the moment the queue is
            # empty rather than waiting out its budget — so without sleeping
            # the wall clock barely advances, no timer fires and all five
            # render at t=0. ARPEGGIO shows it plainly: it lights nothing at
            # all until its first 260 ms step.
            run_for(2.5)
            image = window.grabWindow()
            # A QML `var` list crosses as a QJSValue, not a Python list.
            names = saver.property("names")
            names = names.toVariant() if hasattr(names, "toVariant") else names
            # COUNT THE COLOURS AND PRINT THEM beside the file: a picture that
            # is valid, correctly sized and saved without complaint can still
            # hold ONE colour, and a screenshot nobody looks at closely reads
            # that as "the piece is dark at this phase". (This used to REFUSE
            # for the 3D pieces, which drew nothing on this backend; they went
            # 2026-09-25 and no remaining piece can fail that way.)
            distinct = _distinct_colours(image)
            path = args.out / f"v2-saver-{i}-{names[i]}.png"
            image.save(str(path))
            written.append((path, image.width(), image.height(), distinct))
        for path, w, h, distinct in written:
            print(f"{path}  {w}x{h}  {distinct} colours")
        return 0

    pages = [args.page] if args.page else [t["id"] for t in models.params.tabs]
    written = []
    for page in pages:
        if not models.view.go(page):
            print(f"no page {page!r}", file=sys.stderr)
            return 1
        settle(4)
        # `points` OPENS ITS OWN TOP-LEVEL WINDOW, since 2026-08-07 — `go()`
        # above already flipped `MatrixWindowRouter`'s pick via the SAME
        # live `pageChanged` connection production uses; this is only
        # about which window THIS SCRIPT then grabs from, since `window`
        # was fixed once, at `build_v2` time, and a default multi-page
        # sweep (no `--page` given) walks every page including `points`.
        target = (shell.matrix_window
                  if page == "points" and shell.matrix_window is not None
                  else window)
        # PER PAGE, because `go()` rebuilds the page row and a `held` set on a
        # torn-down delegate holds nothing. The macro bay persists, but only
        # incidentally — re-applying is what keeps `--hold N --page eq` true.
        # `points` has no macro bay at all — see `AppShell.qml`'s own
        # comment — so `--hold`/`--fine` have nothing to reach there.
        if (args.hold >= 0 or args.fine is not None) and page != "points":
            held = hold_a_control(target, args, page)
            if held is None:
                return 1
        # RE-APPLIED HERE, not only in `build_v2`: the CONFIG editor's own
        # never-resume rule (`MatrixConfigBand.onWindowOpenChanged`) closes
        # the takeover every time this sweep navigates AWAY from `points`,
        # which the default multi-page walk does before it ever grabs it —
        # so a state set once at build time is gone by grab time, by
        # design. Setting it again after `go(page)` is exactly what a real
        # hand would have to do too.
        if page == "points" and args.matrix and args.config_edit is not None:
            band = find(target.contentItem(), "matrixConfigBand")
            band.setProperty("editing", True)
            if args.config_edit != "list":
                band.setProperty("editingId", int(args.config_edit))
            settle(4)
        image = target.grabWindow()
        if image.isNull():
            print(f"grab failed for page {page}", file=sys.stderr)
            return 1
        path = args.out / f"v2-{page}.png"
        image.save(str(path))
        written.append((path, image.width(), image.height()))
    for path, w, h in written:
        print(f"{path}  {w}x{h}")
    return 0




def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--page", help="render only this page id")
    parser.add_argument("--out", type=Path, default=Path("/tmp/osmose-ui"))
    parser.add_argument("--hold", type=int, default=-1,
                        help="force the Nth knob or well into its touched "
                             "state, to review the accent, the held readout — "
                             "and on a macro, the gain rail (0 is the first "
                             "macro in the bay)")
    parser.add_argument("--fine", type=int, choices=[0, 1, 2], default=None,
                        help="with --hold, put the held macro's rail in band N "
                             "(0 COARSE, 1 FINE, 2 FINEST). Alone, it holds "
                             "the first macro. The rail exists only while "
                             "held, so this is the ONLY way to look at it — "
                             "no test renders these three states side by side")
    parser.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=0,
                        help="render as the panel actually shows it when mounted sideways")
    parser.add_argument("--device", action="store_true",
                        help="open InfoView (labelled SYSTEM) on its DEVICE "
                             "tab, for reviewing it")
    parser.add_argument("--stale", metavar="FACETS",
                        help="mark facets out of date: a comma-separated list of "
                             "name,labels,info,values,ribbon, or 'all'. This is "
                             "the window after a preset change that the seed "
                             "could not answer — it lasts ~1.4s on the real "
                             "panel, which is not long enough to look at.")
    parser.add_argument("--syncing", action="store_true",
                        help="show the panel mid-dump, for reviewing the wait mark")
    parser.add_argument("--scan", choices=["idle", "running"],
                        help="open the scan modal, for reviewing it")
    parser.add_argument("--detail", action="store_true",
                        help="open InfoView on PRESET, for reviewing it")
    parser.add_argument("--name", default="vintage wide bass",
                        help="preset name to show; pick one from the database "
                             "(the longest is 'transitor shimmer keys') so "
                             "InfoView still resolves a slot")
    parser.add_argument("--matrix", action="store_true",
                        help="open the MATRIX page (id `points`) on its "
                             "CONFIG occupant — the stream-20 CONFIGURATION, "
                             "72 of 72 named. CONFIG moved off InfoView onto "
                             "MatrixEditor.qml's own corner toggle "
                             "2026-08-06 (implies --points, never --detail)")
    parser.add_argument("--config-edit", nargs="?", const="list",
                        default=None, metavar="ID",
                        help="--matrix, with the 2026-08-09 CONFIG editor "
                             "takeover up: bare for the 24-id field list, "
                             "or a stream-20 id (75, 105, ...) for that "
                             "field's own editor — the same state a real "
                             "group-block tap sets. The write path behind "
                             "it is INERT (config_fields."
                             "CONFIG_WRITES_VERIFIED is False) and the "
                             "gate's own notice is part of the picture")
    parser.add_argument("--formulas", action="store_true",
                        help="open the MATRIX page on its FORMULAS occupant "
                             "— the standalone FORMULA editor: all 44 "
                             "letters, formula E browsed and READ, the "
                             "in-use warning up (the capture's own cell "
                             "14,28 names E), and the field editor listing "
                             "every decoded id. FORMULAS moved off InfoView "
                             "the same day as CONFIG (implies --points)")
    parser.add_argument("--formulas-written", action="store_true",
                        help="...after a write: the SENT status line and the "
                             "persistent 'changes last until the next "
                             "recall' note (implies --formulas)")
    parser.add_argument("--formulas-page", choices=["shape", "axes", "macros"],
                        help="...on the given page of the paginated detail "
                             "(implies --formulas). Default page is SHAPE")
    parser.add_argument("--formula-field", metavar="KEY",
                        help="...with the named field's own FULL-PANEL "
                             "editor holding the rows area (e.g. operator "
                             "— the englishified chip grid; x_macro — the "
                             "NONE/KNOB/INTERNAL macro picker; w_height — "
                             "the KnobDial), per the 2026-08-09 redesign. "
                             "Sets FormulasView's own editingKey exactly "
                             "as a real row tap does; implies --formulas")
    parser.add_argument("--matrix-close", action="store_true",
                        help="with --points/--matrix/--formulas: "
                             "tap the matrix window's own x AFTER seeding "
                             "everything else, so the render shows the MAIN "
                             "window restored (same page/formula/cell state, "
                             "the matrix window merely hidden) rather than "
                             "the matrix window itself")
    parser.add_argument("--points", action="store_true",
                        help="open the MATRIX page (id `points`) — the GRID "
                             "of patch points, a tab of its own on the main "
                             "strip since 2026-08-06, not part of InfoView")
    parser.add_argument("--remote", metavar="MODE", default=None,
                        choices=["share", "yield", "offline"],
                        help="pretend a remote client is attached in this "
                             "mode. `yield`/`offline` light the REMOTE badge "
                             "beside the wordmark; `share` seeds the client "
                             "listing without lighting it, which is the state "
                             "the badge deliberately does NOT mark.")
    parser.add_argument("--info", action="store_true",
                        help="open InfoView on DIAGNOSTICS — the PROVENANCE, "
                             "one of InfoView's three tabs since 2026-08-06")
    parser.add_argument("--wire", action="store_true",
                        help="...and switch its right-hand pane to WIRE — the "
                             "MIDI RING, live: every byte in and out of BOTH "
                             "ports, off a ring seeded with tests/surface.py's "
                             "own capture (implies --info)")
    parser.add_argument("--wire-filter", metavar="NAMES",
                        help="cycle these WIRE filters once each, comma "
                             "separated: direction, port, channel, kind. "
                             "CYCLED rather than set, because a cycle is the "
                             "only way a finger can reach them")
    parser.add_argument("--wire-paused", action="store_true",
                        help="...with the WIRE pane PAUSED, which is the state "
                             "anybody actually reading it is in")
    parser.add_argument("--wire-proxied", action="store_true",
                        help="...with the WIRE pane PROXIED — the fourth "
                             "empty-state wording, for a session that never "
                             "gets a route to its own ring (--proxy/--proxy-"
                             "socket). No socket is touched: `build_router` "
                             "is faked exactly as it is for the ordinary "
                             "seeded case, and the ring is left UNSEEDED, "
                             "which is what makes it genuinely empty rather "
                             "than the seeded one this script otherwise "
                             "always builds (implies --wire)")
    parser.add_argument("--echo", metavar="NOTES", default=None,
                        help="with --saver: strike these notes into the "
                             "piece a quarter-second apart before the grab — "
                             "`--echo 'C3,E3,G3,C4,G4,E5'`. INVENTED, like "
                             "--voices")
    parser.add_argument("--transpose", metavar="SEMITONES", type=int,
                        default=0,
                        help="the loaded preset's transposition, as its "
                             "patch would state it — `--transpose -12` shows "
                             "the -1 OCT badges. INVENTED, like --voices")
    parser.add_argument("--voices", metavar="NOTES", default=None,
                        help="what is sounding, as note NAMES — "
                             "`--voices 'F#4,G4,A#4,B4'`. The default is the "
                             "committed performance `tests/surface.py` seeds, "
                             "which is a real moment of real hands and is the "
                             "right fixture for almost everything; this is "
                             "for looking at a chord that performance does "
                             "not happen to contain. It is INVENTED and says "
                             "so: nothing here may be cited as evidence about "
                             "the instrument, only about the DRAWING. "
                             "Pressures are spread across the run so the "
                             "octave/orange colour rule is exercised rather "
                             "than one flat value")
    parser.add_argument("--fault", action="store_true",
                        help="log one fault and drain it, so the header wears "
                             "the FAULT flash (and --info shows the line). "
                             "The record is the RESTORE TypeError as the Qt "
                             "bridge would have carried it — the fault the "
                             "whole mechanism exists to make visible")
    parser.add_argument("--pick", action="store_true",
                        help="with --points, open the VALUE PALETTE over the "
                             "grid. Needs a selection, so it implies "
                             "--select 13,13 if none was given")
    parser.add_argument("--axes", action="store_true",
                        help="with --points, open the HELP view — what each "
                             "row and each column is, in Haken's own words. "
                             "Needs no selection")
    parser.add_argument("--help-topic", metavar="TOPICS", default="",
                        help="with --axes, AIM the help view at one or more "
                             "space-separated wiki-anchor topic ids — "
                             "'#row-direct1 #col-a2', '#macro-46-88', "
                             "'#formula-field-w_shape' — scrolled to the "
                             "first and highlighting every one, exactly as "
                             "the \"?\" chips open it (2026-08-09 "
                             "context-help access design). Empty is the "
                             "ordinary page-scope open")
    parser.add_argument("--select", metavar="ROW,COL",
                        help="with --points, select one cell so the band under "
                             "the grid has something to describe. 13,13 is "
                             "Direct1 into the first filter's frequency in the "
                             "committed capture")
    parser.add_argument("--formula", metavar="STATE", default=None,
                        choices=["read", "reading", "unanswered", "miss"],
                        help="with --points --select, put a formula block on "
                             "the band. `read` is the answer for the formula "
                             "the selected cell names; `miss` is a block for a "
                             "DIFFERENT one, which must NOT be drawn")
    parser.add_argument("--formula-detail", action="store_true",
                        help="with --points --select --formula read, open the "
                             "FULL face (§3.4) instead of the band's one-line "
                             "summary — letter, operator, W's own drive chain, "
                             "each axis's macro and multiplier, the blend. "
                             "Needs `read`: there is nothing to open a face "
                             "onto for `reading`/`unanswered`/`miss`")
    parser.add_argument("--formula-peek", action="store_true",
                        help="with --points --pick, hold formula A's own "
                             "swatch (the palette's first FORMULA entry) "
                             "past the long-press threshold and show its "
                             "read-only FormulaFace OVER the picker — a "
                             "SECOND door onto the face, alongside the "
                             "point band's three-tap FORMULA button "
                             "(--formula). Refused "
                             "(with a note on stderr) without --pick: there "
                             "is no swatch to hold")
    parser.add_argument("--edited", action="store_true",
                        help="with --points --select, lay an unconfirmed edit "
                             "over the selected cell so the orange "
                             "changed-mark and RESET's count render")
    parser.add_argument("--filter", metavar="GROUP",
                        help="drop a browser filter menu open (Category, Type, "
                             "Character) — implies --page presets. It only "
                             "opens on a tap and a grab cannot tap; it also "
                             "SHUTS ITSELF after 6s, so the grab is taken at "
                             "once. The menus are multi-column: Character is "
                             "the wide one, and the rightmost button is the "
                             "one that grows leftward")
    parser.add_argument("--search", metavar="TEXT", default=None,
                        help="render the browser with TEXT in the search box "
                             "— the state where the ✕ CLEARS rather than "
                             "closes. '' renders the empty box for comparison")
    parser.add_argument("--settings", action="store_true",
                        help="the browser on the loaded preset (--name) with "
                             "two invented saved settings under it — the "
                             "setting cell: no star, its name, and the "
                             "preset it belongs to beneath")
    parser.add_argument("--fake-wifi", action="store_true",
                        help="build the shell with the scripted four-network "
                             "Wi-Fi (implied by --wifi and --wifi-password)")
    parser.add_argument("--wifi", action="store_true",
                        help="SYSTEM → DEVICE → WI-FI…, against --fake-wifi")
    parser.add_argument("--wifi-password", action="store_true",
                        help="the Wi-Fi view's password entry for MakerSpace-5G")
    parser.add_argument("--keyboard-symbols", action="store_true",
                        help="the browser's search keyboard on its 123 page")
    parser.add_argument("--save-setting", action="store_true",
                        help="the SAVE modal open, as the panel's + opens it: "
                             "the name prefilled, the keyboard up")
    parser.add_argument("--overflow", metavar="N", type=int, default=None,
                        help="with --filter, replace the group's codes with N "
                             "invented ones before opening — the only way to "
                             "LOOK at the states no real tag table reaches: "
                             "~48 shows the rightmost menu sliding LEFTWARD, "
                             "~120 caps the panel at the surface and scrolls "
                             "SIDEWAYS with the hint up. The library cannot "
                             "provoke either (39 Character codes fit), which "
                             "is measured in tests/test_filter_menu.py")
    parser.add_argument("--saver", type=int, default=None, metavar="N",
                        # NO COUNT HERE, and that is the point. This read
                        # "(0-4) ... -1 renders all five" until 2026-08-03 —
                        # stale from the moment the sixth piece landed, in the
                        # very flag whose implementation was fixed to ASK THE
                        # QML for the number rather than restate it. The code
                        # was corrected and the help beside it was not, which
                        # is the same fault one line up: a count restated in a
                        # second place goes stale in exactly the change that
                        # makes it matter.
                        help="render screensaver piece N instead of the "
                             "surface; -1 renders every one (the count and the "
                             "names are read off the QML)")
    parser.add_argument("--saver-chance", type=float, default=None,
                        metavar="V",
                        help="pin the saver's random seam to V in [0,1] — the "
                             "aurora's energy and tilt are rolled from it, so "
                             "0 is a quiet green night at a shallow angle and "
                             "1 a strong pink one at a steep one")
    parser.add_argument("--offline", action="store_true",
                        help="render as though the Osmose were unplugged")
    parser.add_argument("--dim", action="store_true",
                        help="render the 3-minute idle dim")
    parser.add_argument("--demo", action="store_true", default=True,
                        help="use varied values so the fills are legible")
    parser.add_argument("--set", action="append", metavar="ID=VALUE",
                        help="force one parameter to a value, after every other "
                             "fixture line. Repeatable. The only way to look at "
                             "a SEGMENTED control holding anything but its "
                             "default — e.g. --set mono_switch=8, a value the "
                             "device really reports and no option names")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    app = QGuiApplication(sys.argv[:1])
    probed = ROOT / "probe_results.yaml"
    confirmed = None
    if probed.exists():
        import yaml
        data = yaml.safe_load(probed.read_text()) or {}
        confirmed = {k for k, v in (data.get("confirmed") or {}).items() if v}
    param_map = loader.load(confirmed=confirmed)

    return render_v2(app, args, param_map)




if __name__ == "__main__":
    raise SystemExit(main())
