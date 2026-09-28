################################################################################
# test_header.py — the 52px strip, on a live surface.
#
# ─── LOADING QML IS NOT EVALUATING IT ────────────────────────────────────────
#
# A throwing binding compiles perfectly, so every test here builds the real
# window, SHOWS it, and reads real properties off real items — and each ends
# with `assert_quiet()`, because a `TypeError` in a binding is a warning on
# stderr and nothing else. A load-only smoke test sees none of them.
#
# ─── THREE KINDS OF ASSERTION, AND WHY EACH EXISTS ───────────────────────────
#
#   the SIGNALS   — the presence mark, the activity lane, the beat dot. Each
#                   carries an invariant invisible in a screenshot: the mark
#                   must be the generated green or the generated red and never
#                   the surface's own palette, and the beat must be driven by
#                   the clock rather than by a timer of its own, because an
#                   animation running on an idle panel costs frames on a 1 GB
#                   Pi for as long as the instrument is switched on.
#
#   the BUDGET    — nothing on screen says when a width budget stops being met.
#                   The last tab simply leaves the panel; a status message one
#                   word too long simply draws over the tempo. Neither raises.
#
#   the TARGETS   — there is no cursor and no hover on this panel, so a press
#                   highlight is the ONLY confirmation that a tap landed where
#                   it was aimed. An inert control is indistinguishable from a
#                   broken one.
################################################################################

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from osmose.qt.models.viewstate import BROWSE_PAGE

from .surface import Surface, appearance, descend, describe, tap_targets

#: A fingertip is about 45px. Anything smaller is a target you cannot hit
#: reliably on glass, whatever it looks like.
MIN_TARGET = 28

#: The header's targets, in the order they sit. Named so a failure says
#: which. `brandButton` left this list 2026-08-06 — the wordmark's own
#: `TapHandler` was removed by request, and `activitySlot` is now the SOLE
#: door to SYSTEM's DEVICE tab (`InfoView.qml`; was `DeviceView` before
#: 2026-08-07) from this header.
HEADER_TARGETS = ("activitySlot", "tempoButton")


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


@pytest.fixture
def animated(param_map, tmp_path):
    """A surface whose animations actually run. For the beat, and nothing else.

    Everything else is frozen — see `Surface` — because a `Behavior on color`
    is 90ms and a press-and-read that pumps for 20ms would measure a colour a
    fifth of the way to where it is going.
    """
    built = Surface(param_map, tmp_path, animate=True)
    yield built
    built.close()


def strip_of(surface):
    return surface.named("tabStrip")


################################################################################
# It is there at all
################################################################################

def test_the_surface_is_1280_by_400(surface):
    """Every budget on the panel is measured against these two numbers."""
    item = surface.named("surface")
    assert (item.width(), item.height()) == (1280, 400)
    surface.assert_quiet()


def test_the_header_spans_the_panel_at_its_budgeted_height(surface):
    """52 of the 400: 52 header + 190 macro bay + 158 detail bay."""
    header = surface.named("header")
    assert header.width() == 1280
    assert header.height() == 52
    surface.assert_quiet()


def test_the_window_turns_and_the_surface_does_not(surface, param_map, tmp_path):
    """ONE `rotation:` line, in Main.qml, and the surface stays 1280x400.

    Everything below it is laid out at a fixed size regardless of how the panel
    is mounted; only the container knows about rotation. If the surface itself
    changed size at 270 then every layout test would be measuring a different
    thing depending on a deployment flag.
    """
    turned = Surface(param_map, tmp_path, rotation=270)
    try:
        item = turned.named("surface")
        assert (item.width(), item.height()) == (1280, 400)
        assert item.rotation() == 270
        assert (turned.window.width(), turned.window.height()) == (400, 1280)
        turned.assert_quiet()
    finally:
        turned.close()


################################################################################
# The signals
################################################################################

def test_the_presence_mark_is_outside_the_surfaces_own_palette(surface):
    """It was coral-or-grey, which is the resting colour of everything around
    it, and read as decoration. A signal has to sit outside the palette it is
    reporting on — so this asserts the two status colours by NAME, not by eye.
    """
    from osmose.qt.probe import named
    mark = surface.named("presenceMark")
    theme_live = _theme_call(surface, "statusColour", "live")
    theme_absent = _theme_call(surface, "statusColour", "absent")

    surface.models.device.set_seen(True, "wire")
    surface.settle()
    assert mark.property("markColour").name() == theme_live.name()

    surface.models.device.set_seen(False)
    surface.settle()
    assert mark.property("markColour").name() == theme_absent.name()
    assert theme_live.name() != theme_absent.name()
    assert named(surface.window, "presenceMark") is mark
    surface.assert_quiet()


def test_the_activity_lane_stays_reachable_when_there_is_nothing_urgent_to_say(
        surface):
    """`activitySlot` is the SOLE door to SYSTEM's DEVICE tab since the
    wordmark's own tap was removed (2026-08-06) — and so the ONE way to
    reach SCAN PRESETS…. It used to go `visible: text !== ""` and vanish in
    exactly this state (present, idle), a real regression once it stopped
    being a REDUNDANT door. `DEVICE` is what it says instead of nothing, and
    the slot stays visible and tappable."""
    text = surface.named("activityText")
    surface.settle()
    assert text.property("text") == "DEVICE"
    assert surface.named("activitySlot").isVisible()
    surface.assert_quiet()


@pytest.mark.parametrize("state,expected", [
    ({"seen": False}, "no device"),
    ({"seen": True, "syncing": True}, "READING"),
    ({"seen": True, "syncing": True, "scan": True}, "SCAN 137/412"),
    ({"seen": False, "syncing": True, "scan": True}, "SCAN 137/412"),
])
def test_the_lane_says_the_thing_that_causes_the_others(surface, state, expected):
    """Ordered by what causes what. A scan produces hundreds of dumps, so it
    speaks for them rather than flickering against them; and either of those
    outranks "no device", which cannot be true while the device is answering.
    """
    device = surface.models.device
    device.set_seen(state.get("seen", True), "wire")
    device.set_syncing(state.get("syncing", False))
    if state.get("scan"):
        device.set_scan(running=True, done=137, total=412)
    surface.settle()
    assert surface.named("activityText").property("text") == expected
    surface.assert_quiet()


def test_reading_is_the_loudest_thing_on_the_panel(surface):
    """It means what you are looking at is NOT CURRENT YET. It is also the
    state you are in for a second and a half after every replug, which is
    exactly when a quiet grey "reading device…" told nobody anything."""
    text = surface.named("activityText")
    surface.models.device.set_seen(True, "wire")
    surface.settle()

    surface.models.device.set_syncing(True)
    surface.settle()
    reading_size = text.property("font").pixelSize()
    assert text.property("reading") is True

    surface.models.device.set_syncing(False)
    surface.models.device.set_scan(running=True, done=1, total=9)
    surface.settle()
    assert text.property("reading") is False
    assert reading_size > text.property("font").pixelSize(), \
        "READING must be bigger than the scan line, which is a routine message"
    surface.assert_quiet()


def test_a_scan_is_boxed_and_a_passing_message_is_not(surface):
    """A twenty-minute operation with a modal of its own, told apart from a
    status line by the border rather than by the words."""
    slot = surface.named("activitySlot")
    surface.models.device.set_syncing(True)
    surface.settle()
    # `edgeWidth`, not `border.width`: a `border` group crosses to Python as a
    # `QQuickPen` and raises "Can't find converter for 'QQuickPen*'".
    assert slot.property("edgeWidth") == 0

    surface.models.device.set_scan(running=True, done=1, total=9)
    surface.settle()
    assert slot.property("edgeWidth") == 1
    surface.assert_quiet()


def test_the_activity_lane_never_reaches_the_tempo(surface):
    """It used to be free to grow into whatever was to its right, and what was
    to its right was nothing — so a scan message one word longer than the gap
    drew over the tempo, two strings on top of each other with nothing
    reporting it. Eliding is the backstop; not overlapping is the rule.
    """
    slot, tempo = surface.named("activitySlot"), surface.named("tempoButton")
    surface.models.device.set_scan(running=True, done=137, total=412,
                                   name="a preset with a very long name indeed")
    surface.settle()
    right = slot.mapToScene(QPointF(slot.width(), 0)).x()
    left = tempo.mapToScene(QPointF(0, 0)).x()
    assert right <= left, (
        f"the activity lane runs to x={right:.0f} and the tempo starts at "
        f"x={left:.0f} — they are drawn on top of each other")
    surface.assert_quiet()


def test_the_READING_message_fits_without_being_elided(surface):
    """It did not, for the whole life of the header, and nothing said so.

    Measured 2026-08-03: the lane's ceiling is ~152px and `READING DEVICE` at
    20px with 2.4 of letter spacing wants 190, so the panel drew
    `READING DEVI…` every time it read the instrument. Eliding is the BACKSTOP
    and it is silent by design — an elided message is visible where an overlap
    is not — so the only thing that would ever have caught this is the
    assertion below, which existed for the scan line and not for this one.

    THE READING LINE IS THE ONE THAT MOST NEEDS IT, which is the part worth
    keeping: it is the loudest thing on the panel by design, at 20px against
    the scan line's 10, so it is both the message most likely to overrun the
    lane and the one an elision is most obvious on.
    """
    text = surface.named("activityText")
    surface.models.device.set_seen(True, "wire")
    surface.models.device.set_syncing(True)
    surface.settle()
    assert text.property("text") == "READING"
    assert text.property("implicitWidth") <= text.width() + 0.5, (
        "the reading line is being elided: it wants "
        f"{text.property('implicitWidth'):.0f}px and has "
        f"{text.width():.0f}px")
    surface.assert_quiet()


def test_the_scan_message_is_the_short_word_and_the_lane_does_the_arithmetic(surface):
    """"SCAN", not "SCANNING": the lane is ~195px and the longer word needs 244
    of it on the Pi, where Piboto Condensed is not the font this was measured
    in. An elided message is visible; the point is that it should not have to
    be — ON THE PANEL.

    THE FIT ITSELF IS A PANEL MEASUREMENT AND NOT ONE THIS SUITE CAN MAKE.
    This was `..._fits_without_being_elided` and asserted `implicitWidth <=
    width` until 2026-09-28, and it held on the Mac only because the Mac was
    silently drawing Apple's system face for a "DejaVu Sans" it did not have
    (the fonts trap in TRAPS_TESTING.md). With the suite's face shipped and
    Bold beside it, the line measures 125.5px in DejaVu Sans Bold with 1.2px
    of letter spacing on every machine, against a 122.7px budget: elided by
    three pixels here, in a face 20-odd percent wider than the panel's own
    condensed one, and not elided on the Pi, where it was measured. So this
    asserts what is true everywhere — the word is the short one, and the
    lane does the arithmetic the header says it does — and leaves the fit
    to `measure_panel.py` on the Pi.
    """
    text = surface.named("activityText")
    surface.models.device.set_scan(running=True, done=137, total=412)
    surface.settle()
    shown = text.property("text")
    assert shown.startswith("SCAN ") and "SCANNING" not in shown, shown
    slot = text.parentItem()
    budget = slot.property("ceiling") - slot.property("padding")
    assert text.width() == pytest.approx(
        min(text.property("implicitWidth"), budget), abs=0.5), (
        "the lane no longer clamps the line to its ceiling less the padding")
    surface.assert_quiet()


def test_the_dot_rests_dimmer_while_the_clock_is_stopped(animated):
    """Two brightnesses — the same answer the arp page's pip gives. Bright
    means sending; dim means "this is the tempo you have set"."""
    dot = animated.named("beatDot")
    animated.models.transport.set_clock(120.0, True, 0)
    animated.settle()
    running_rest = dot.property("restOpacity")
    animated.models.transport.set_clock(120.0, False, 0)
    animated.settle()
    assert dot.property("restOpacity") < running_rest
    animated.assert_quiet()


def test_the_beat_dot_is_driven_by_the_beat_and_not_by_a_timer(animated):
    """The flash is EVIDENCE that a pulse left the port. Driven by anything
    else, a dead arp looks alive."""
    dot = animated.named("beatDot")
    animated.models.transport.set_clock(120.0, True, 0)
    animated.settle(0.05)
    rest = dot.property("opacity")

    animated.models.transport.set_clock(120.0, True, 1)
    animated.settle(0.04)
    assert dot.property("opacity") > rest, "a beat did not light the dot"
    assert dot.property("scale") > 1.0, "a beat did not grow the dot"
    animated.assert_quiet()


def test_a_stopped_clock_brightens_the_dot_but_does_not_grow_it(animated):
    """The scale says "a pulse just left the port". There is no pulse when the
    clock is stopped, and a dot that swelled anyway would be the panel claiming
    to be sending — so the local timer's flash is opacity only.

    250ms is comfortably more than one 120 BPM quarter note, so the timer has
    certainly fired inside the window.
    """
    dot = animated.named("beatDot")
    animated.models.transport.set_clock(120.0, False, 0)
    animated.settle(0.25)
    assert dot.property("scale") == 1.0
    animated.assert_quiet()


def test_a_frozen_surface_has_NOTHING_still_moving_in_it(surface, param_map,
                                                         tmp_path):
    """A FROZEN SURFACE MUST BE STATIC, and zeroing the durations is not enough.

    `freeze_animations` zeroes `easeExternal`, `easeTouch` and `easeDim` so a
    grab never catches a half-finished transition. The beat dot's resting pulse
    is driven by a **Timer**, which none of those reach — so it went on
    restarting, and every screenshot caught the dot at whatever phase the wall
    clock happened to hold.

    That is not cosmetic: it made the Stage B render gate non-deterministic in
    the way that hides from the obvious check. `--compare header --page playing`
    on its own is 0 pixels; the same page inside a full eight-page run is 77,
    because by then the two surfaces have been alive for different lengths of
    time and their pulses have drifted apart. The brighter side even flips
    between pages. A gate that passes when you test it and fails when somebody
    runs the whole thing is worse than no gate.

    Asserted as "nothing is running" rather than as "the beat dot's timer is
    off", so a SECOND free-running timer added later fails here too.

    ...AND ANIMATIONS AS WELL AS TIMERS, which is B6's addition and cost the
    same afternoon twice. The offline notice's headline pulses through a
    `SequentialAnimation on opacity` whose duration is a LOCAL CONSTANT
    (`period: 1000`) rather than one of the `Theme.ease*` values, so freezing
    could not reach it either — and `--compare --offline` then reported ~3,800
    pixels of a 40px headline held at two different points of the same
    one-second fade. Same failure as the beat dot, a different mechanism, and
    invisible to a walk that only looks for `Timer`.

    IN EVERY STATE THE SURFACE CAN BE IN, not only the resting one. The notice
    is `visible: shown`, and the fixture's instrument is present — so with one
    state checked the animation is not in the tree walk at all and the whole
    assertion holds against something that is not there. That is the same trap
    as the tag chips and the activity lane, one level up.
    """
    # THE SCREENSAVER IS EXEMPT, and it is the only thing that is.
    #
    # It exists BECAUSE this panel has no backlight control and no DPMS, so a
    # static surface is a burnt-in one — "keeps moving" is not decoration, it
    # is the entire mitigation. Freezing it would also make `--saver` useless:
    # every piece is timer-driven and ARPEGGIO lights nothing at all until its
    # first 260 ms step, so five screenshots at t=0 would be five black frames.
    #
    # The cost is stated rather than discovered: THERE IS NO PIXEL GATE ON THE
    # SAVERS, on either surface, and there cannot be one — two surfaces built
    # moments apart hold different phases of a 45-second cycle. They are
    # reviewed by eye from `render_ui.py --saver -1`.
    #
    # Named by SUBTREE, so anything new inside the saver is covered by the
    # exemption and anything new anywhere else is not.
    where_saver = None

    def under_saver(item):
        walk = item
        while walk is not None:
            if walk is where_saver:
                return True
            walk = walk.parentItem()
        return False

    def moving(where):
        nonlocal where_saver
        where_saver = where.find("screensaver")
        return [child
                for item in descend(where.window.contentItem(), lambda c: True)
                if not under_saver(item)
                for child in item.children()
                if ("Timer" in child.metaObject().className()
                    or "Animation" in child.metaObject().className())
                and child.property("running")]

    states = {
        "resting": lambda: None,
        "offline": lambda: surface.models.device.set_seen(False, ""),
        "dim": lambda: surface.models.device.set_idle_state("dim"),
        "saver": lambda: surface.models.device.set_idle_state("saver"),
    }
    for name, put_it_in in states.items():
        put_it_in()
        surface.settle(0.05)
        still = moving(surface)
        assert not still, (
            "%d thing(s) still moving on a frozen surface in the %s state: %s"
            % (len(still), name,
               [f"{t.metaObject().className()} in "
                f"{(t.parent().objectName() if t.parent() else '') or '?'}"
                for t in still]))
    surface.models.device.set_seen(True, "test wire")
    surface.models.device.set_idle_state("awake")

    # ...and it still pulses when it is NOT frozen, which is the other half:
    # a fix that simply stopped the dot would pass the assertion above and
    # leave the panel without its resting tempo mark.
    live = Surface(param_map, tmp_path, animate=True)
    try:
        live.models.transport.set_clock(120.0, False, 0)
        live.settle(0.05)
        ticking = [child for child in live.named("beatDot").children()
                   if "Timer" in child.metaObject().className()]
        assert ticking and ticking[0].property("running"), \
            "the resting pulse does not run on a surface that is not frozen"
    finally:
        live.close()


def test_the_reading_shows_the_tempo_the_core_holds(surface):
    surface.models.transport.set_clock(96.4, True, 0)
    surface.settle()
    assert surface.named("bpmReadout").property("text") == "96"
    surface.assert_quiet()


################################################################################
# The budget
################################################################################

def test_the_tab_strip_starts_on_the_macro_rule(surface):
    """The strip used to be sized by its own captions and pushed against the
    right, so the gap in front of it was whatever nine words happened not to
    need — a ragged left edge on the one run of controls that is on screen
    whatever page you are on."""
    shell = surface.named("appShell")
    strip = strip_of(surface)
    rule = shell.property("macroRule")
    assert strip.mapToScene(QPointF(0, 0)).x() == pytest.approx(rule, abs=1.0)
    assert strip.mapToScene(QPointF(strip.width(), 0)).x() == pytest.approx(1280, abs=1.0)
    surface.assert_quiet()


def test_every_page_gets_exactly_one_tab(surface):
    rendered = [t["id"] for t in strip_of(surface).property("tabs").toVariant()]
    declared = [t["id"] for t in surface.models.params.tabs]
    assert sorted(rendered) == sorted(declared)
    surface.assert_quiet()


def test_the_browser_leads_the_strip(surface):
    """One strip, with PRESETS at its head — and drawn at full white, the only
    thing on the surface that is. It picks a SOUND where every other tab picks
    a set of parameters, and the head of the run is a strong enough position to
    say that without taking it off the map."""
    strip = strip_of(surface)
    rendered = [t["id"] for t in strip.property("tabs").toVariant()]
    assert rendered[0] == BROWSE_PAGE
    assert strip.property("emphasised") == BROWSE_PAGE
    surface.assert_quiet()


def test_the_tabs_fit_the_strip_they_are_given(surface):
    """Nothing on screen says when this stops being true — the last tab simply
    leaves the panel."""
    strip = strip_of(surface)
    count = len(strip.property("tabs").toVariant())
    cell = strip.property("cellWidth")
    spacing = strip.property("spacing")
    assert count * cell + spacing * (count - 1) <= strip.width() + 0.5
    assert cell >= 60, f"a tab is only {cell:.0f}px wide; a finger is about 45"
    surface.assert_quiet()


def test_MATRIX_sits_immediately_after_PRESETS_on_the_strip(surface):
    """MATRIX (id `points`) promoted onto the tab strip 2026-08-06
    (docs/superpowers/specs/archive/2026-08-06-global-nav-design.md §3.1) — reached
    in one tap now rather than two (PATCH, then the MATRIX segment) behind a
    door that said nothing about what was behind it.

    SECOND, not first: `Header.qml`'s `tabs:` binding pulls TWO heads now,
    PRESETS then `points`, rather than the one head every other tab strip
    reorder in this project has needed — see its own comment on why
    `osmose.yaml` does not simply put `points` first (that position is `fx`'s,
    the app's landing page, and letting `points` claim it would have moved
    the landing page and `dismissBrowser()`'s own target too).
    """
    strip = strip_of(surface)
    rendered = [t["id"] for t in strip.property("tabs").toVariant()]
    assert rendered[0] == BROWSE_PAGE
    assert rendered[1] == "points", (
        f"MATRIX is not second on the strip — got {rendered!r}")
    surface.assert_quiet()


def test_at_EIGHT_tabs_the_cell_clears_the_REAL_finger_minimum(surface):
    """§3.1/§4 item 1 of the global-nav design: MATRIX's promotion made this
    a 9-tab strip, with `cellWidth` (~87.2px) fractionally under the nominal
    `Theme.tabMinWidth` (88px) — a design nicety from when tabs sized to
    their captions, not a hard usability floor. The considered choice was to
    accept that rather than add overflow/scroll behaviour to a component
    that has never needed it (`TabStrip.qml`'s own comment at the
    `Math.max(Theme.tabMinWidth, …)` fallback explains why that branch is
    unreachable in the app regardless).

    DOWN TO EIGHT, 2026-08-09 — SEQ commented out of `osmose.yaml` (the
    owner's own words: "remove the sequencer tab"), so the count this test
    pins is one lower than the design's own 9. Still worth asserting
    explicitly rather than dynamically off `Params.tabs`: an unnoticed
    further change to the tab list should fail this test loudly, the same
    reason the original pinned 9. This pins the cell against the REAL 28px
    finger minimum this codebase applies everywhere else on this exact
    panel, not the 88px nominal one `test_the_tabs_fit_the_strip_they_are_
    given`'s `>= 60` already covers loosely.
    """
    strip = strip_of(surface)
    count = len(strip.property("tabs").toVariant())
    cell = strip.property("cellWidth")
    assert count == 8, f"expected 8 tabs on the strip, got {count}"
    assert cell >= 28, (
        f"a tab is only {cell:.0f}px wide — under the 28px finger minimum")
    surface.assert_quiet()


def test_the_header_leaves_when_the_browser_arrives(surface):
    """Invisible AND inert — an invisible Item receives no input. Left visible,
    the strip sits directly over the browser's search box, so tapping search
    changed page."""
    header = surface.named("header")
    assert header.isVisible()
    surface.models.view.go(BROWSE_PAGE)
    surface.settle()
    assert not header.isVisible()
    surface.assert_quiet()


################################################################################
# The targets
################################################################################

def _everything_visible(surface) -> None:
    """Put the surface in the state that renders every target it can.

    A SWEEP ONLY COVERS WHAT THE FIXTURE POPULATES, and the activity lane is
    `visible: text !== ""` — so a device that is present and idle leaves it
    empty and out of the tree walk entirely. v1's tag chips escaped its sweep
    for their whole existence for exactly this reason, and sat under the finger
    minimum the entire time.

    MID-DUMP, NOT ABSENT, and the difference is the whole point of this comment.
    Unplugging the instrument does fill the lane — with "no device" — and it
    also makes `controlsLive` false, which DISABLES the entire detail bay. The
    sweep then walks a row of controls that cannot receive a press and reports
    every one of them as inert. A fixture that populates one thing can
    depopulate another, and here the two are on opposite sides of the panel.
    """
    surface.models.device.set_seen(True, "test wire")
    surface.models.device.set_syncing(True)
    surface.settle()


def test_the_sweep_finds_the_headers_three(surface):
    """Non-vacuity, and by NAME. A walk that found nothing would pass every
    assertion below it."""
    _everything_visible(surface)
    found = {item.objectName() for item, _ in tap_targets(surface.window)}
    missing = [name for name in HEADER_TARGETS if name not in found]
    assert not missing, f"the sweep did not reach {missing}"
    surface.assert_quiet()


def test_every_target_is_big_enough_for_a_finger(surface):
    _everything_visible(surface)
    small = [describe(item) for item, _ in tap_targets(surface.window)
             if item.width() < MIN_TARGET or item.height() < MIN_TARGET]
    assert not small, "too small to hit reliably: " + ", ".join(small)
    surface.assert_quiet()


def test_every_target_reacts_to_being_pressed(surface):
    """The wordmark and the tempo were both bare Rows with a TapHandler on
    them: 20px tall and identical whether or not your finger was on them.

    A TEST THAT PRESSES REAL THINGS CHANGES REAL STATE, and here it changes it
    in a way that hides the rest of the sweep: the first tab pressed is PRESETS,
    tapping it opens the browser, and the header is `visible: !browsing` — so
    every target after it is on an invisible item that receives no input, and
    they all read as inert with `handler.pressed` False. The state is restored
    between presses and each round re-walks the tree, exactly as v1's does.

    `kept` IS WHY `seen` MEANS ANYTHING — see `test_press.py`'s own docstring.
    `tap_targets()` builds a fresh PySide wrapper per walk and CPython recycles
    the address of the one just dropped, so an `id()` noted and not held
    identifies nothing. MEASURED 2026-08-03: this sweep pressed **3 of its 20
    targets** — `brandButton`, `activitySlot` and `tempoButton`, sixty times
    between them — and **no tab was ever pressed at all**, so every tab on the
    strip could be made inert with this test still green. `brandButton` left
    the tree 2026-08-06 — the wordmark's own `TapHandler` was removed by
    request — so the header now contributes `activitySlot` and `tempoButton`
    alone; the assertion below counts `HEADER_TARGETS` rather than restating
    a number here for the same reason it always has.
    """
    _everything_visible(surface)
    home = surface.models.view.page
    inert, pressed, kept = [], 0, []
    seen: set[int] = set()

    def restore():
        surface.models.view.dismissModals()
        surface.models.view.go(home)
        _everything_visible(surface)

    for _round in range(60):
        restore()
        todo = [(i, h) for i, h in tap_targets(surface.window)
                if id(i) not in seen]
        if not todo:
            break
        item, _handler = todo[0]
        seen.add(id(item))
        kept.append(item)          # holds the wrapper; see the docstring

        at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        point = QPoint(int(at.x()), int(at.y()))
        if not (0 <= point.x() < surface.window.width()
                and 0 <= point.y() < surface.window.height()):
            continue
        before = appearance(item)
        QTest.mousePress(surface.window, Qt.LeftButton, Qt.NoModifier, point)
        surface.settle()
        during = appearance(item)
        QTest.mouseRelease(surface.window, Qt.LeftButton, Qt.NoModifier, point)
        surface.settle()
        pressed += 1
        if before == during:
            inert.append(describe(item))

    # Coverage is asserted, not assumed: the three header targets plus a tab
    # per page. A sweep that silently pressed two things would pass the
    # assertion below it.
    expected = len(HEADER_TARGETS) + len(surface.models.params.tabs)
    assert pressed >= expected, (
        f"only {pressed} of an expected {expected} targets were pressed — the "
        f"sweep is not sweeping")
    assert not inert, (
        f"{len(inert)} target(s) look identical while held, so a player cannot "
        f"tell a tap that landed from one that missed: {', '.join(sorted(inert))}")
    surface.assert_quiet()


def test_the_activity_slot_opens_the_device_menu(surface):
    """It is the way to the port name, the re-read and the scan — the first
    thing anyone reaches for when the instrument is misbehaving, and the
    header's SOLE door to it as of 2026-08-06 — see the test below.

    Opens `InfoView` (labelled SYSTEM) on its DEVICE tab — `DeviceMenu`'s
    content, full-screen through 2026-08-06's consolidation as `DeviceView`,
    folded into SYSTEM as a third tab 2026-08-07.

    Driven from the ORDINARY connected-and-idle state on purpose — no
    `set_syncing(True)` to give the lane something to say first. That was
    once required (the slot went `visible: text !== ""`, so idle-and-seen
    was the ONE state that hid its own sole door) and masked the exact
    regression `test_the_activity_lane_stays_reachable_...` now pins.
    """
    surface.settle()
    _tap(surface, "activitySlot")
    assert surface.models.view.infoOpen
    assert surface.models.view.infoView == "device"
    surface.assert_quiet()


def test_the_wordmark_no_longer_opens_the_device_menu(surface):
    """`brandButton`'s `TapHandler` was removed 2026-08-06 at the owner's
    request — the wordmark is a label now, and `activitySlot` above is the
    header's sole remaining door into SYSTEM's DEVICE tab."""
    _tap(surface, "wordmark")
    assert not surface.models.view.infoOpen
    surface.assert_quiet()


def test_the_tempo_goes_to_the_page_that_owns_it(surface):
    """The one reading in the header that is also a setting, and it was the one
    thing on the surface you could see but not reach."""
    _tap(surface, "tempoButton")
    assert surface.models.view.page == "arp"
    surface.assert_quiet()


def test_a_modal_makes_the_header_inert(surface):
    """A `MouseArea` above a `TapHandler` does not stop it — only
    `enabled: false` does. `InfoView`'s CLOSE button sits exactly over
    the PRESETS tab, so dismissing it changed page."""
    header = surface.named("header")
    assert header.isEnabled()
    surface.models.view.infoOpen = True
    surface.settle()
    assert not header.isEnabled()
    surface.assert_quiet()


def test_the_header_stays_live_with_no_instrument(surface):
    """Deliberately narrower than `controlsLive`: the wordmark opens the device
    menu, and that is where the port name and the re-read live — the one thing
    you actually want to reach when the Osmose has gone."""
    surface.models.device.set_seen(False)
    surface.settle()
    assert surface.named("appShell").property("offline") is True
    assert surface.named("appShell").property("controlsLive") is False
    assert surface.named("header").isEnabled()
    surface.assert_quiet()


################################################################################
# Helpers
################################################################################

def _tap(surface, name: str) -> None:
    item = surface.named(name)
    at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    point = QPoint(int(at.x()), int(at.y()))
    QTest.mouseClick(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()


def _theme_call(surface, function: str, *args):
    """Ask the live Theme singleton, rather than restating its table here.

    A test that hard-codes `#6BBF73` passes for as long as nobody regenerates
    the hues, and then fails for a reason that has nothing to do with what it
    is testing. What is asserted is that the mark uses the STATUS palette.
    """
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    engine = QQmlEngine.contextForObject(surface.window).engine()
    component = QQmlComponent(engine)
    literal = ", ".join(f'"{a}"' for a in args)
    component.setData(
        f"import QtQuick\nimport Osmose\n"
        f"QtObject {{ property color out: Theme.{function}({literal}) }}".encode(),
        QUrl())
    obj = component.create()
    assert obj is not None, component.errorString()
    obj.setParent(surface.window)          # else Python collects it mid-read
    return obj.property("out")


################################################################################
# The fault flash — an exception, visible beside the name of the instrument
#
# The appliance has no other channel: stderr lands in a per-session file
# nobody reads and the panel cannot be screenshotted over ssh, so RESTORE's
# TypeError answered every finger from B5 to 2026-08-03 with nothing visible
# at all. These tests drive the real chain the header binds to — a fault
# record in the ring, drained by `Log.poll` — and not a property poked on the
# item, because the join between the model and the pixels is the part no unit
# test can see.
################################################################################

def _fault(surface, now: float, n: int = 1) -> None:
    """A real fault record, drained the way the tick drains it."""
    from osmose import log as applog
    for i in range(n):
        applog.logger("ui").error("deliberate header-test fault %d", i)
    surface.models.log.poll(now)
    surface.settle()


def test_a_fault_flashes_beside_the_wordmark_and_fits_unelided(surface):
    """The flash takes the activity lane's slot — one slot is the lane's whole
    design — and must FIT it: eliding is the silent backstop, and `READING
    DEVICE` sat elided for the whole life of the header because no test asked.
    Asserted at a two-digit count, the widest text the flash produces."""
    from osmose.qt.models.eventlog import FLASH_S

    slot = surface.named("faultSlot")
    text = surface.named("faultFlashText")
    assert not slot.isVisible(), "the flash is up with nothing to say"

    surface.models.device.set_syncing(True)
    surface.settle()
    activity = surface.named("activitySlot")
    assert activity.isVisible(), "READING should hold the slot before the fault"

    _fault(surface, now=50.0, n=12)
    assert slot.isVisible()
    assert text.property("text") == "12 FAULTS"
    assert text.property("implicitWidth") <= text.width() + 0.5, (
        "the fault flash is being elided: it wants "
        f"{text.property('implicitWidth'):.0f}px and has {text.width():.0f}")
    assert slot.width() <= slot.property("ceiling") + 0.5, \
        "the flash outgrew the lane and is drawing over the tempo"
    assert not activity.isVisible(), \
        "two messages side by side is how PRESETS came to slide"

    # ...and it is a MOMENT: the same poll that armed it expires it, so no
    # QML Timer exists here for the frozen walk to catch.
    surface.models.log.poll(50.0 + FLASH_S)
    surface.settle()
    assert not slot.isVisible(), "the flash never expired"
    assert activity.isVisible(), "READING did not come back after the flash"
    surface.models.device.set_syncing(False)


def test_tapping_the_flash_opens_the_log_itself(surface):
    """`n FAULTS` is deliberately not the message — the lane cannot fit one —
    so the tap must hand you the place the whole line is: `InfoView`'s
    DIAGNOSTICS tab and its log viewer. A flash you cannot follow is a
    rumour."""
    _fault(surface, now=200.0)
    assert surface.named("faultSlot").isVisible()
    _tap(surface, "faultSlot")
    assert surface.models.view.infoOpen is True
    assert surface.models.view.infoView == "diagnostics"
    surface.models.view.dismissModals()
    surface.models.log.poll(9999.0)          # retire the flash for whoever is next


def test_the_flash_reacts_under_a_finger(surface):
    """There is no cursor and no hover on this panel; the press highlight is
    the only confirmation a tap landed. The sweep cannot reach this control —
    it is invisible unless a fault is FLASHING, the activity-lane trap again —
    so it is pressed here by name."""
    _fault(surface, now=300.0)
    slot = surface.named("faultSlot")
    at = slot.mapToScene(QPointF(slot.width() / 2, slot.height() / 2))
    point = QPoint(int(at.x()), int(at.y()))
    before = appearance(slot)
    QTest.mousePress(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()
    during = appearance(slot)
    QTest.mouseRelease(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()
    assert before != during, "the flash does not react to a finger"
    surface.models.view.dismissModals()
    surface.models.log.poll(9999.0)
