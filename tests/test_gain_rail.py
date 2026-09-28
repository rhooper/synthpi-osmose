################################################################################
# test_gain_rail.py — the rail that reports the pull-away gesture, and the
# split hub reading. Companion to the band tests in test_controls.py: those
# prove the MODEL (band, pivot, hysteresis), these prove the band reaches the
# PIXELS — this project's standing lesson being that a test asserting about a
# model can never tell you the model is connected to anything.
#
# ─── THE CURRENCY IS THE TINT, per test_offscale.py ─────────────────────────
#
# A whole-image comparison passes against the fault — satisfied by 12px of
# grey type — so each assertion counts pixels of ONE colour in the rail's own
# tile. The rail is the only thing in that tile drawn in `root.tint`: the
# hairline is ink, the slot is the wash, the word in COARSE is inkDim. So
# "is the rail lit, and where" is a number that cannot be satisfied by a
# binding nobody rendered.
################################################################################

import math

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest

from .surface import Surface, descend
from .test_controls import a_macro_knob, bands, controls_of, drag_path


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def part_of(item, name):
    """The one descendant of `item` carrying this objectName.

    `descend` over `childItems()` rather than `probe.find` from the window,
    because rail parts are REPEATED — six knobs each carry one — so the
    question is always "this knob's", never "the surface's".
    """
    found = [c for c in descend(item, lambda c: True)
             if c.objectName() == name]
    assert len(found) == 1, f"expected one {name!r} under the knob, got {len(found)}"
    return found[0]


def tile_of(item, height=None):
    """An item's rectangle in surface coordinates, as ints."""
    at = item.mapToScene(QPointF(0, 0))
    return (int(at.x()), int(at.y()), int(item.width()),
            int(item.height() if height is None else height))


def tint_pixels(surface, knob, region):
    """Where in `region` the knob's own tint colour is, as (column, row)s.

    The tint is read LIVE off the control rather than computed, because it is
    a different colour held and at rest — and the rail is only ever lit while
    held, so the colour that matters is whichever the knob is wearing now.
    """
    image = surface.window.grabWindow().convertToFormat(QImage.Format_RGB32)
    assert not image.isNull(), "the grab failed"
    wanted = knob.property("tint").rgb()
    x, y, w, h = region
    return [(column, row)
            for row in range(y, y + h) for column in range(x, x + w)
            if image.pixelColor(column, row).rgb() == wanted]


def press(surface, item):
    middle = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    point = QPoint(int(middle.x()), int(middle.y()))
    QTest.mousePress(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()
    return point


def release(surface, point):
    QTest.mouseRelease(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()


################################################################################
# The rail
################################################################################

def test_at_REST_the_rail_shows_no_tint_at_all(surface):
    """A single hairline in ink, and nothing else. Six lit segments at rest
    would put a permanent instrument on a knob for a state the knob is not in."""
    knob = a_macro_knob(surface)
    rail = part_of(knob, "gainRail")
    assert rail.isVisible(), "the macro's rail assembly is not even in the tree"
    # The tree end: the bar and the word are held-only.
    assert not part_of(knob, "railMarker").isVisible()
    assert not part_of(knob, "railWord").isVisible()
    # ...and the pixel end, which is the one that catches a binding nobody
    # rendered: no tint anywhere in the rail's tile.
    assert tint_pixels(surface, knob, tile_of(rail)) == [], (
        "the rail is drawing tint at rest; it must be only a hairline")
    surface.assert_quiet()


def test_the_rail_appears_on_PRESS_with_no_travel(surface):
    """THE DISCOVERABILITY CLAIM, and the one assertion that pins it.

    The single action that discovers the gesture is the action the player was
    going to take anyway: the rail is up — marker mid-rail, a segment lit —
    before the finger has moved one pixel. `RelativeDrag.began` does not fire
    until the 10px drag threshold, so this is also the test that fails if the
    reset moves back onto `onBegan`: the rail would come up wearing the
    PREVIOUS gesture's band.
    """
    knob = a_macro_knob(surface)
    rail = part_of(knob, "gainRail")
    tile = tile_of(rail)

    # Leave a previous gesture's band standing, so "the rail resets on the
    # press" is asserted against a dirty state and not a fresh surface.
    fine, finest, _h = bands(knob)
    drag_path(surface, knob, [(-((fine + finest) // 2), 0)])
    assert knob.property("band") == 1

    point = press(surface, knob)
    try:
        assert knob.property("band") == 0, (
            "a fresh press did not clear the previous gesture's band")
        assert knob.property("pull") == 0
        lit = tint_pixels(surface, knob, tile)
        assert lit, ("a press with no travel lit nothing — the one moment the "
                     "gesture can be discovered")
        # The marker sits mid-rail: some of the tint is at the centre.
        centre = tile[0] + tile[2] // 2
        assert any(abs(column - centre) <= 2 for column, _ in lit), (
            "the marker is not at the centre on a travel-free press")
    finally:
        release(surface, point)

    assert tint_pixels(surface, knob, tile) == [], (
        "the rail stayed lit after the finger left")
    surface.assert_quiet()


def test_the_lit_segment_moves_OUTWARD_as_the_finger_pulls(surface):
    """Pixels, not the `band` property — test_controls already owns the model.

    Pulled LEFT, because every macro has at least 498px to its left where the
    rightmost has 67 to its right — and the assertion is the tint's bounding
    edge, not its area, since three segments are the same size.
    """
    knob = a_macro_knob(surface)
    rail = part_of(knob, "gainRail")
    bar = tile_of(rail, height=4)          # the bar only: the word, tinted in
                                           # the fine bands, sits below it

    def leftmost():
        lit = tint_pixels(surface, knob, bar)
        assert lit, "the rail is not lit mid-gesture"
        return min(column for column, _ in lit)

    fine, finest, _h = bands(knob)
    into_fine, into_finest = (fine + finest) // 2, finest + 24
    seen = drag_path(surface, knob, [(0, 0), (-into_fine, 0), (-into_finest, 0)],
                     watch=leftmost)
    assert seen[0] > seen[1] > seen[2], (
        f"the lit edge did not move outward with |dx|: {seen} (surface x, "
        f"smaller is further out on a leftward pull)")
    # ...and FINEST's segment reaches the rim of the rail.
    assert seen[2] <= bar[0] + 1, (
        f"in FINEST the lit segment stops {seen[2] - bar[0]}px short of the rim")
    surface.assert_quiet()


def test_the_rail_fits_the_190px_macro_cell(surface):
    """Read off the LIVE items, so a font change or a `Theme.macroHeight`
    change fails here rather than pushing the rail quietly out of the cell.
    Nothing on screen says when a budget stops being met."""
    knob = a_macro_knob(surface)
    assert knob.height() == 190, "the macro cell is no longer 190px"
    rail = part_of(knob, "gainRail")
    top = knob.mapToScene(QPointF(0, 0)).y()
    bottom = rail.mapToScene(QPointF(0, rail.height())).y()
    used = bottom - top
    assert used <= 190, (
        f"label + cap + rail + word need {used:.0f}px of the macro cell's 190")
    # And the sum is REAL — the rail genuinely sits below the cap, so a broken
    # anchor that parked it at y=0 cannot pass as a generous budget.
    cap = part_of(knob, "knobValue")
    cap_bottom = cap.mapToScene(QPointF(0, cap.height())).y()
    assert rail.mapToScene(QPointF(0, 0)).y() > cap_bottom, (
        "the rail is not below the cap; the budget above measured nothing")
    surface.assert_quiet()


def test_a_SEVEN_bit_knob_has_NO_rail(surface):
    """29 of the 35. A 7-bit control has one gain, so a rail on it would be an
    instrument reporting a gesture that does not exist — the dimmed-unused
    mistake one level down. Asserted at both ends: the tree, and the pixels
    while held."""
    knob = next(k for k in controls_of(surface, "KnobDial")
                if k.property("bits") == 7)
    assert not part_of(knob, "gainRail").isVisible()

    # While pressed, the strip below the cap — where a rail would draw — holds
    # not one pixel of the tint. The cap itself is excluded: the pointer and
    # the arc are legitimately tinted.
    cap = part_of(knob, "knobValue")
    left = int(knob.mapToScene(QPointF(0, 0)).x())
    top = int(cap.mapToScene(QPointF(0, cap.height())).y())
    bottom = int(knob.mapToScene(QPointF(0, knob.height())).y())
    strip = (left, top, int(knob.width()), bottom - top)
    assert strip[3] > 0, "no space below the cap; the strip measures nothing"
    point = press(surface, knob)
    try:
        assert tint_pixels(surface, knob, strip) == [], (
            "a 7-bit knob is drawing rail tint below its cap")
    finally:
        release(surface, point)
    surface.assert_quiet()


################################################################################
# The split readout
################################################################################

def hub_texts(knob):
    """The hub's two Texts — the big reading and the lane under it."""
    cap = part_of(knob, "knobValue")
    texts = [c for c in descend(cap, lambda c: True)
             if "Text" in c.metaObject().className()]
    assert len(texts) == 2, f"expected the hub's two Texts, found {len(texts)}"
    return texts


def test_a_14bit_hub_reads_WHOLE_over_FRACTION(surface):
    """`50` at the full value size, `.39` in the unit lane — split by Theme,
    so the two halves are readout()'s own answer cut in two and rejoin to
    exactly what a text context prints."""
    surface.models.params.apply({f"macro_{n}": 8192 for n in range(1, 7)})
    surface.settle()
    knob = a_macro_knob(surface)
    big, lane = hub_texts(knob)

    # 8192 of 16256 is 50.3937... — "50.39" joined.
    assert big.property("text") == "50"
    assert lane.property("text") == ".39"
    assert lane.isVisible()
    assert big.property("text") + lane.property("text") == (
        "%.2f" % (8192 / 16256 * 100))
    surface.assert_quiet()


def test_the_fraction_WINS_the_lane_from_the_percent_sign(surface):
    """`unit: '%'` stays true in the YAML — the patch detail has room for
    `42.31 %` — but under a knob wearing the macro's own name a percent sign
    says nothing, and the hundredths are the only thing on screen that moves
    during a fine drag."""
    knob = a_macro_knob(surface)
    _, lane = hub_texts(knob)
    assert "%" not in lane.property("text"), (
        "the percent sign is occupying the lane the hundredths need")
    surface.assert_quiet()


def test_the_14bit_hub_keeps_its_27px_and_full_scale_fits_the_chord(surface):
    """The size keys on `bits === 14`, not on the presence of a `display` —
    which silently shrank the macro reading 27px → 22 when the macros gained a
    percentage. And at full scale the whole part is `100`, whose width must
    sit inside the hub's chord at the text's own height: the
    `test_the_panel_fits_its_190px` shape, catching a font change nothing
    else reports."""
    surface.models.params.apply({f"macro_{n}": 16256 for n in range(1, 7)})
    surface.settle()
    knob = a_macro_knob(surface)
    big, lane = hub_texts(knob)

    size = big.property("font").pixelSize()
    assert size == 27, (
        f"the 14-bit hub reads at {size}px; declaring the display shrank it "
        f"again")
    assert big.property("text") == "100"
    assert lane.property("text") == ".00"

    cap = part_of(knob, "knobValue")
    inner = cap.property("inner")                      # the hub's radius
    chord = 2 * math.sqrt(inner ** 2 - (0.71 * size / 2) ** 2)
    assert big.width() <= chord, (
        f"`100` at {size}px is {big.width():.1f}px against a {chord:.1f}px "
        f"chord — the whole part no longer fits its own hub")
    surface.assert_quiet()


def test_a_SEVEN_bit_scaled_reading_is_UNCHANGED(surface):
    """`eq_freq` keeps the joined form, the unit in the lane, and the 22px a
    wide scaled reading (`1.3` + `kHz`) genuinely needs. Nothing about the 29
    changes, and that is the finding."""
    surface.models.view.go("eq")
    surface.settle()
    scaled = next(k for k in controls_of(surface, "KnobDial")
                  if k.property("bits") == 7
                  and k.property("display") is not None)
    big, lane = hub_texts(scaled)
    assert big.property("font").pixelSize() == 22
    assert lane.property("text") in ("Hz", "kHz"), (
        "a 7-bit display knob's lane must keep its unit")

    plain = next(k for k in controls_of(surface, "KnobDial")
                 if k.property("bits") == 7 and k.property("display") is None)
    big, _ = hub_texts(plain)
    assert big.property("font").pixelSize() == 27
    surface.assert_quiet()


################################################################################
# The SIGN, and what a scaled reading costs the hub
################################################################################

def knob_for(surface, param_map, param_id):
    """The KnobDial drawing one parameter, with its page already shown.

    Found by LABEL: a control carries no parameter id, and the label is what
    the map guarantees is unique within a page. `alt_label` can move one — none
    of the parameters here declares it, and the assertion below would say so.
    """
    param = param_map.by_id(param_id)
    surface.models.view.go(param.page)
    surface.settle()
    found = [k for k in controls_of(surface, "KnobDial")
             if k.property("label") == param.label]
    assert len(found) == 1, (
        f"expected one knob labelled {param.label!r} on the {param.page} page "
        f"for {param_id!r}, got {len(found)}")
    return found[0]


def test_a_SIGNED_reading_REACHES_THE_PIXELS_with_its_plus(surface, param_map):
    """`+12`, drawn — not `Display.signed`, which no drawing has to honour.

    The whole point of the property is that a bipolar scale's reading says
    which side of the centre it is on, and this project's standing lesson is
    that a chain can be correct the entire way down with its top end
    unattached: `staleValues` was built through four files and bound to
    nothing, and every unit test passed. So the assertion is the STRING IN THE
    HUB, at four values, including the one that must NOT carry a plus.
    """
    knob = knob_for(surface, param_map, "transpose")
    for value, expected in ((72, "+12"), (60, "0"), (48, "-12"), (84, "+24")):
        surface.models.params.apply({"transpose": value})
        surface.settle()
        big, lane = hub_texts(knob)
        assert big.property("text") == expected, (
            f"transpose {value} drew {big.property('text')!r}, wanted "
            f"{expected!r} — the sign is not reaching the hub")
        assert lane.property("text") == "st"
    surface.assert_quiet()


def test_eq_freq_DRAWS_the_vendor_landmark_and_not_our_old_guess(surface, param_map):
    """`2.0` + `kHz` at raw 64, where the log taper drew `1.3`.

    The interpolation lives in `Theme.scaled` and the landmarks live in the
    YAML, and `test_dump.py` asserts about both — which between them cannot
    say that the new branch is REACHED. `scale: anchors` falling through to
    the linear arm would draw `7.6 kHz` and every model assertion would still
    hold, so this reads the hub.
    """
    knob = knob_for(surface, param_map, "eq_freq")
    for value, whole, unit in ((64, "2.0", "kHz"), (0, "120", "Hz"),
                               (127, "15", "kHz")):
        surface.models.params.apply({"eq_freq": value})
        surface.settle()
        big, lane = hub_texts(knob)
        assert (big.property("text"), lane.property("text")) == (whole, unit), (
            f"eq_freq {value} drew {big.property('text')!r} "
            f"{lane.property('text')!r}, wanted {whole!r} {unit!r}")
    surface.assert_quiet()


def test_eq_freq_NEVER_READS_1000_Hz(surface, param_map):
    """The kilohertz threshold is on the ROUNDED value, not the raw one.

    `readout` prints `String(Math.round(v))` below a kilohertz, so 999.6 Hz
    took the Hz branch and came out **`1000`** — four glyphs where every other
    reading on this surface is at most three, saying the same thing as
    `1.0 kHz` in a form nobody would write. At the un-displayed 27px it is
    61.9px against a 53.7px chord and would have elided.

    It was reachable only once `eq_freq` became anchored: under the old log
    taper the reading stepped 973 -> 1.0 and skipped the boundary by luck.
    Found by the sweep below, which walks every device value — the endpoints
    say nothing about a threshold in the middle.
    """
    knob = knob_for(surface, param_map, "eq_freq")
    big, lane = hub_texts(knob)
    p = param_map.by_id("eq_freq")
    for value in range(p.lo, p.hi + 1):
        surface.models.params.apply({"eq_freq": value})
        reading, unit = big.property("text"), lane.property("text")
        assert reading != "1000", (
            f"eq_freq {value} reads `1000 {unit}` — the Hz/kHz threshold is "
            f"being tested before the rounding again")
        # ...and the two halves cannot disagree: a reading under 100 in the
        # kHz lane, or a four-figure one in the Hz lane, is the threshold
        # having been asked twice and answered differently.
        assert (unit == "kHz") == (float(reading) < 100), (
            f"eq_freq {value} reads {reading!r} {unit!r} — the number and the "
            f"unit are using different thresholds")
    surface.assert_quiet()


def test_ZERO_IS_NEVER_SIGNED(surface, param_map):
    """`+0` is not a reading, and the guard is on the FORMATTED text.

    Testing the scaled value instead would put a plus on anything above zero
    before rounding — at two decimals `-0.001` formats as `-0.00`, so a
    `v > 0` test flips the sign while the digits stay put. Middle C is the one
    place on the surface where the centre is a value the device really holds.
    """
    knob = knob_for(surface, param_map, "transpose")
    surface.models.params.apply({"transpose": 60})
    surface.settle()
    big, _ = hub_texts(knob)
    assert big.property("text") == "0"
    surface.assert_quiet()


def test_an_UNSIGNED_display_states_its_unit_and_MOVES_NOTHING(surface, param_map):
    """`mono_interval` adds a unit to the number and nothing else.

    The Haken Editor names poke 48's values as intervals, which is what let
    this parameter have a unit at all — and it names 0..12, 24, 36 and 96, so
    the honest display is the device's own number with `st` beside it. A
    re-ranging would be a claim about 62 and 64, which occur in the vendor's
    own factory presets and which nobody names.
    """
    knob = knob_for(surface, param_map, "mono_interval")
    for value in (0, 7, 12, 96, 127):
        surface.models.params.apply({"mono_interval": value})
        surface.settle()
        big, lane = hub_texts(knob)
        assert big.property("text") == str(value)
        assert lane.property("text") == "st"
    surface.assert_quiet()


def test_bend_range_PINS_at_96_while_the_raw_value_keeps_going(surface, param_map):
    """The hub draws the MEMBER range, which stops growing at the vendor's 96.

    Below 97 the raw value is the semitone count and the reading is the
    identity; at the factory-standard 107 — which means "members 96, ch1 12"
    — the hub must say `96` and never `107`, because 107 st of member bend is
    a claim the instrument does not honour (`maxBendRange = 96, "max bend
    always used internally"`). The clamp is the whole point of the display:
    an uncapped identity would over-read by up to 31 semitones across the
    MPE+ region, which is the one outcome worse than the raw number.
    """
    knob = knob_for(surface, param_map, "bend_range")
    for value, reading in ((0, "0"), (12, "12"), (48, "48"), (96, "96"),
                           (97, "96"), (107, "96"), (127, "96")):
        surface.models.params.apply({"bend_range": value})
        surface.settle()
        big, lane = hub_texts(knob)
        assert big.property("text") == reading, (
            f"bend_range {value} reads {big.property('text')!r} — above 96 "
            f"the member range is pinned and the hub must say so")
        assert lane.property("text") == "st"
    surface.assert_quiet()


def test_EVERY_declared_display_FITS_the_hub_at_EVERY_value(surface, param_map):
    """The layout budget for units, swept rather than spot-checked.

    A unit that elides the number it qualifies is a net loss, and nothing on
    screen says when a budget stops being met — eliding is the silent
    backstop, which is how `READING DEVICE` spent the whole life of the header
    drawn as `READING DEVI…`. So this walks every device value of every 7-bit
    parameter that declares a display, takes the string QML ACTUALLY DREW
    (never a second copy of `Theme.readout`, which is how two renderers come
    to disagree), and measures it in the hub's own font against the hub's own
    chord.

    IT IS THE DETAIL ROW THAT IS TIGHT, and that is why the sweep exists: its
    hub is 57.0px across where the macro bay's is 69.6, so a reading has ~19px
    less to live in on the eight pages where every 7-bit control lives.

    ─── AND THE 22px IS NOT WHAT SAVES IT, WHICH I HAD TO MEASURE TWICE ────

    I wrote this docstring first claiming the `- 6` a display costs is
    load-bearing — that `999`, which `eq_freq` really reaches just under
    1 kHz, is 50.3px against a 50.2px chord at 27px and would elide without
    it. Then I PROVOKED the gate by forcing 27px on every 7-bit display, and
    **it passed**. The chord model this file already uses takes the line's
    height as `0.71 × pixelSize` — the cap height of digits, which have no
    descenders — where I had used the whole em, and at 0.71 the chord at 27px
    is 53.7 and `999` fits with 3.4px to spare.

    So the honest statement is that the shrink buys MARGIN (13.9px of spare at
    22px against 3.4 at 27) and is not the difference between fitting and
    eliding for anything declared today. **An assertion nobody has watched
    fail is an assertion about nothing**, and what this one really catches is
    a display DECLARED too wide — a `decimals: 2` on a 7-bit control, a
    `from`/`to` that needs four digits — which is the failure a future unit
    would actually arrive as. That is the provocation it was checked against.
    """
    from PySide6.QtGui import QFontMetricsF

    checked = 0
    for param in param_map.params:
        if param.display is None or param.bits == 14 or param.widget != "knob":
            continue
        knob = knob_for(surface, param_map, param.id)
        cap = part_of(knob, "knobValue")
        big, _ = hub_texts(knob)
        font = big.property("font")
        metrics = QFontMetricsF(font)
        # The hub is a circle, so the room a line of type has is the CHORD at
        # that line's height and not the diameter.
        inner = cap.property("inner")
        chord = 2 * math.sqrt(inner ** 2 - (0.71 * font.pixelSize() / 2) ** 2)

        widest, width = "", 0.0
        for value in range(param.lo, param.hi + 1):
            surface.models.params.apply({param.id: value})
            text = big.property("text")
            here = metrics.horizontalAdvance(text)
            if here > width:
                widest, width = text, here
        assert width <= chord, (
            f"{param.id} draws {widest!r} at {width:.1f}px against a "
            f"{chord:.1f}px chord — its unit is eliding its own number")
        checked += 1

    assert checked >= 3, (
        f"only {checked} displays were measured; this sweep is the budget for "
        f"units and an empty one would hold against a surface with none")
    surface.assert_quiet()
