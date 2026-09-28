################################################################################
# test_controls.py — the one contract, and the one drag.
#
# Two things this file exists to stop, both of which v1 has already had:
#
#   THE CONTRACT DRIFTING. `ScaleSelect` emitted `chosen(int)` where the other
#   two emit `moved(int)`, and took neither `display` nor `wash` nor `unused` —
#   so the delegate had to know which form it had loaded, and `Main.qml` grew
#   three call sites that handled the segmented case specially. Every new form
#   would have added another.
#
#   THE ROTATION ARITHMETIC BEING COPIED. `DragHandler.translation` is in SCENE
#   coordinates, so at 270° a fader reading `translation.y` is actuated by
#   dragging SIDEWAYS — and it works perfectly on a development Mac at rotation
#   0, which is why it survived to the panel. v1 has four copies of the correct
#   form and one copy of the warning. The gesture tests below drive the surface
#   at all four rotations, which is the only way to catch a fifth copy written
#   the wrong way.
################################################################################

import re
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from osmose.qt.app import QML_DIR
from osmose.qt.models.params import PageModel

from .surface import Surface, descend

#: The forms a control can take. `Control.qml` is what they inherit.
FORMS = ("KnobDial", "ValueWell", "ScaleSelect", "ToggleSquare")

#: `property <type> <name>` at the top level of a QML file.
PROPERTY = re.compile(r"^\s{4}(?:readonly\s+)?property\s+\w+\s+(\w+)\s*:",
                      re.MULTILINE)
SIGNAL = re.compile(r"^\s{4}signal\s+(\w+)\s*\(", re.MULTILINE)
#: Assignments — `category: "routing"` — which are a form CONFIGURING the
#: contract rather than extending it.
ASSIGNMENT = re.compile(r"^\s{4}(\w+)\s*:\s", re.MULTILINE)


def source(name: str) -> str:
    return (Path(QML_DIR) / "Osmose" / f"{name}.qml").read_text()


def declared_by(name: str) -> set[str]:
    text = source(name)
    return set(PROPERTY.findall(text)) | set(SIGNAL.findall(text))


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


################################################################################
# The contract
################################################################################

def test_the_contract_is_the_page_models_roles():
    """`Control.qml`'s properties ARE `PageModel.ROLES`, name for name.

    A delegate assigns `label: model.label` straight across, so a role renamed
    in Python without being renamed here is a control that reads `undefined` —
    which for an `int` property is 0, a fader sitting at the bottom looking like
    a value rather than like an error.
    """
    roles = {bytes(name).decode() for name in PageModel.ROLES.values()}
    # `paramId` and `widget` are the DELEGATE's, not the control's — which form
    # to load and which parameter moved. See `PageModel.ROUTING`.
    roles -= set(PageModel.ROUTING)
    contract = declared_by("Control")
    missing = sorted(roles - contract)
    assert not missing, (
        f"`PageModel` publishes {missing} and `Control.qml` has no property of "
        f"that name, so every delegate reads undefined for it.")


def test_the_contract_carries_one_signal_for_all_three_forms():
    assert "moved" in declared_by("Control")
    # Matched as CODE, not as text: every one of these files explains in a
    # comment why `chosen` is gone, and a grep for the bare word finds the
    # explanation and calls it the offence.
    emits = re.compile(r"(?<!//)\broot\.chosen\s*\(|^\s*signal\s+chosen\b",
                       re.MULTILINE)
    for form in FORMS:
        assert not emits.search(source(form)), (
            f"{form} still emits `chosen`; the delegate would have to know "
            f"which form it loaded")


@pytest.mark.parametrize("form", FORMS)
def test_every_form_inherits_the_contract_rather_than_restating_it(form):
    """A form that redeclares a contract property has TWO of them.

    QML does not refuse it — the derived one shadows the base — so the delegate
    would set one and the drawing would read the other, silently.
    """
    restated = sorted(declared_by(form) & declared_by("Control"))
    assert not restated, (
        f"{form} redeclares {restated}, which `Control` already has. Setting "
        f"it from the delegate would write the base property and the drawing "
        f"would read the derived one.")


@pytest.mark.parametrize("form", FORMS)
def test_every_form_is_a_control(form):
    body = source(form)
    root = re.search(r"^(\w+)\s*\{$", body, re.MULTILINE)
    assert root and root.group(1) == "Control", (
        f"{form}'s root is {root.group(1) if root else '?'}, not Control — so "
        f"nothing makes it answer to the shared contract.")


@pytest.mark.parametrize("form", FORMS)
def test_a_form_may_configure_the_contract_but_not_extend_it(form):
    """What each form adds of its own, listed rather than forbidden.

    A form is allowed things the others have not got — a knob's sweep, a
    scale's footnote — and pretending otherwise would push geometry into the
    base type. What is refused is a second version of something the contract
    already names. This test is here so that list stays short and visible.
    """
    own = sorted(declared_by(form) - declared_by("Control"))
    assert len(own) < 20, (
        f"{form} declares {len(own)} properties of its own: {own}. That is a "
        f"second contract growing beside the first.")


def test_only_relative_drag_does_the_rotated_arithmetic():
    """One copy of `centroid.position - centroid.pressPosition`, and one of the
    warning. v1 has four of the first and one of the second."""
    culprits = []
    for path in sorted(Path(QML_DIR).rglob("*.qml")):
        if path.name == "RelativeDrag.qml":
            continue
        # The DECLARATION, not the word. `Main.qml` carries the warning in a
        # comment, which is exactly where it should be, and a text grep would
        # report the warning as the violation.
        text = path.read_text()
        if re.search(r"^\s*DragHandler\s*\{|\bcentroid\.pressPosition\b",
                     text, re.MULTILINE):
            culprits.append(path.name)
    assert not culprits, (
        f"{culprits} reach for a DragHandler directly. The surface is turned "
        f"270 degrees, `translation` is in SCENE coordinates, and a copy of "
        f"that arithmetic written the wrong way works perfectly on a Mac at "
        f"rotation 0. Use RelativeDrag.")


################################################################################
# The gesture, at every rotation
################################################################################

def controls_of(surface, kind: str):
    return [item for item in descend(surface.window.contentItem(), lambda c: True)
            if kind in item.metaObject().className()]


def drag_on(surface, item, dx: int, dy: int) -> None:
    """A press, a travel past the drag threshold, and a release.

    IN SCENE COORDINATES, because that is what a finger on the glass produces —
    Qt maps a real touch through the surface's transform before any handler sees
    it, and `QTest` posts into the same path. So the offsets here are the ones
    the DEVICE would generate, and the control has to end up moving the right
    way whatever the rotation is.
    """
    middle = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    start = QPoint(int(middle.x()), int(middle.y()))
    QTest.mousePress(surface.window, Qt.LeftButton, Qt.NoModifier, start)
    # Several steps: one jump past the threshold is a single event and Qt takes
    # the grab on the second, so a lone move can be swallowed entirely.
    for step in range(1, 5):
        QTest.mouseMove(surface.window,
                        QPoint(start.x() + dx * step // 4,
                               start.y() + dy * step // 4))
        surface.settle()
    QTest.mouseRelease(surface.window, Qt.LeftButton, Qt.NoModifier,
                       QPoint(start.x() + dx, start.y() + dy))
    surface.settle()


def drag_path(surface, item, points, watch=None):
    """A press, then a path of waypoints, then a release. Offsets from the press.

    `drag_on` takes ONE vector, which cannot express the gesture the pull-away
    bands are about: down, then aside, then down again. Each leg is interpolated
    in four steps with a `settle()` between, for the reason `drag_on` gives —
    a lone `mouseMove` can be swallowed because Qt takes the grab on the second.

    IN SCENE COORDINATES, as `drag_on` is, so the offsets are the ones a real
    finger would generate through the surface's own transform.
    """
    middle = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    start = QPoint(int(middle.x()), int(middle.y()))
    QTest.mousePress(surface.window, Qt.LeftButton, Qt.NoModifier, start)
    at, seen = (0, 0), []
    for target in points:
        for step in range(1, 5):
            x = at[0] + (target[0] - at[0]) * step // 4
            y = at[1] + (target[1] - at[1]) * step // 4
            QTest.mouseMove(surface.window, QPoint(start.x() + x, start.y() + y))
            surface.settle()
        at = target
        # OBSERVED WITHOUT RELEASING, which is the whole reason this exists.
        # A second `drag_path` is a second PRESS, so anything compared across
        # two of them is comparing two gestures — and the pivot is a property
        # of the seam INSIDE one.
        if watch is not None:
            seen.append(watch())
    QTest.mouseRelease(surface.window, Qt.LeftButton, Qt.NoModifier,
                       QPoint(start.x() + at[0], start.y() + at[1]))
    surface.settle()
    return seen


def a_macro_knob(surface):
    """The first 14-bit knob on the surface — a macro, in the persistent bay."""
    for item in controls_of(surface, "KnobDial"):
        if item.property("bits") == 14:
            return item
    raise AssertionError("no 14-bit knob on the surface; the macros declare bits: 14")


################################################################################
# Pull-away gain bands — the gesture that makes 14 bits reachable
#
# Drag on the knob for coarse; pull aside and the same drag gets finer. The
# thresholds are DERIVED from the cap (58 = its edge, 116 = one width out) and
# are on `|dx|`, never signed — the macro bay is right-anchored, so the
# rightmost macro has 67px to its right and 1213 to its left.
################################################################################

def test_a_coarse_drag_is_UNCHANGED_by_any_of_this(surface):
    """Requirement one is met by not changing anything. A full sweep is one cap
    height, at 7 bits and at 14 — `127 / 116` and `16256 / 116` are the same
    stroke, so nothing a player already knows becomes wrong."""
    knob = a_macro_knob(surface)
    cap = knob.property("hi") - knob.property("lo")
    surface.models.params.setValue(knob.property("label") and "macro_1", cap // 2)
    surface.settle()
    before = knob.property("value")

    drag_path(surface, knob, [(0, -29)])          # a quarter of the cap, upward

    moved = knob.property("value") - before
    assert moved > cap * 0.2, (
        f"a quarter-cap coarse drag moved {moved} of {cap}; the coarse gain is "
        f"not span/capHeight any more")
    assert knob.property("band") == 0



def bands(knob):
    """`fineAt` / `finestAt` / `bandHysteresis` READ OFF THE LIVE KNOB.

    They were pixel literals in five drag paths — 140, 70, 60, 55, 40 — chosen
    against `fineAt` 58 and `finestAt` 116, and every one of them broke the
    moment the owner halved the distances after trying it on the panel. The
    failures said "the pull-away did not reach FINE", which describes the test
    rather than the code.

    A drag path is a claim about WHICH BAND it reaches, never about how many
    pixels that takes — so it is expressed in terms of the boundaries and the
    boundaries have one home. Same lesson as `bondDots` in the screensaver
    tests and `--saver -1`'s hardcoded five.
    """
    fine = int(knob.property("fineAt"))
    finest = int(knob.property("finestAt"))
    hyst = int(knob.property("bandHysteresis"))
    return fine, finest, hyst


def test_CROSSING_A_BAND_BOUNDARY_MOVES_NOTHING(surface):
    """THE ASSERTION THE PIVOT EXISTS FOR, and the one that fails if somebody
    simplifies the re-pivot away.

    A design that recomputed `pressValue - dy * gain(dx)` would jump by a factor
    of SIXTEEN here — and every other assertion in this file would still pass,
    because each of them exercises one band at a time. This is the only test
    that looks at the seam.
    """
    knob = a_macro_knob(surface)

    # ONE gesture, observed at each waypoint: down 40 (coarse), then ASIDE 80
    # without moving vertically at all. The value is a function of vertical
    # travel only, so the second leg must be worth exactly nothing.
    fine, finest, _h = bands(knob)
    mid = (fine + finest) // 2               # inside FINE, whatever FINE is
    seen = drag_path(surface, knob, [(0, -40), (mid, -40)],
                     watch=lambda: (knob.property("value"),
                                    knob.property("band")))
    (before, band_before), (after, band_after) = seen

    assert band_before == 0, "the first leg was not coarse"
    assert band_after == 1, "the pull-away did not reach FINE"
    assert abs(after - before) <= 1, (
        f"crossing into FINE moved the value from {before} to {after} — the "
        f"re-pivot is missing, and the same finger position is being re-read "
        f"at a sixteenth of the gain")


def test_the_FINE_band_is_sixteen_times_finer(surface):
    """1.00 display unit in 18.6px, against 1.16px in coarse."""
    knob = a_macro_knob(surface)

    # Coarse: 20px of travel, measured within one gesture.
    seen = drag_path(surface, knob, [(0, 0), (0, -20)],
                     watch=lambda: knob.property("value"))
    coarse = abs(seen[1] - seen[0])

    # Fine: pull ASIDE first — which moves nothing — then the same 20px.
    seen = drag_path(surface, knob, [(90, 0), (90, -20)],
                     watch=lambda: knob.property("value"))
    fine = abs(seen[1] - seen[0])

    assert knob.property("band") >= 1
    assert 0 < fine < coarse / 4, (
        f"the same 20px of travel moved {fine} in the fine band and {coarse} "
        f"in coarse; the bands are not separated")


def test_a_SEVEN_bit_control_never_leaves_COARSE(surface):
    """29 of the 35. A 7-bit control has 128 states across 116px — 0.91px a
    step — so a fine band on one would be a gesture that changes nothing, which
    is the same mistake as a dimmed unused control that still invites a
    finger."""
    knob = next(k for k in controls_of(surface, "KnobDial")
                if k.property("bits") == 7)
    _f, finest, _h = bands(knob)
    deep = finest + 24                      # comfortably inside FINEST
    drag_path(surface, knob, [(deep, 0), (deep, -20)])
    assert knob.property("band") == 0, (
        "a 7-bit knob entered a gain band; `dx` must stay discarded for it")


def test_a_band_change_RE_PIVOTS_at_the_clamp_so_fine_is_live_at_once(surface):
    """§4.4's decision, pinned: OVERSHOOT IS DISCARDED AT A BAND CHANGE.

    Push to the top, keep pushing 200px, then pull aside into FINE and drag
    back 20px — the value must move by ~20 x 8.76 immediately. The alternative
    (clamp in value space, carry the excess) is what a mouse fader does and is
    wrong here: a fine drag away from the top would do NOTHING until the
    invisible surplus was paid off, which on glass reads as a dead control.
    """
    knob = a_macro_knob(surface)
    hi = knob.property("hi")

    fine, finest, _h = bands(knob)
    mid = (fine + finest) // 2               # inside FINE, whatever FINE is
    seen = drag_path(surface, knob, [(0, -200), (mid, -200), (mid, -180)],
                     watch=lambda: (knob.property("value"),
                                    knob.property("band")))
    (top, _), (pivoted, band), (eased, _) = seen
    assert top == hi, "200px of coarse travel did not reach the top"
    assert band == 1 and pivoted == hi, "the pull-away moved the value"
    dropped = hi - eased
    assert 100 <= dropped <= 300, (
        f"20px of FINE away from the clamp moved {dropped} counts; expected "
        f"~175 (20 x 8.76). 0 means the overshoot was carried across the band "
        f"change; ~2800 means the re-pivot at the clamp is missing")


def test_twenty_crossings_at_constant_dy_are_worth_EXACTLY_ZERO(surface):
    """The prior spec's §4.2 objection to acceleration must not transfer:
    the pivot re-reads a COMMITTED integer at every crossing, so crossings
    cannot accumulate anything.

    THE dy IS HELD CONSTANT THROUGH EVERY CROSSING, and that is the finding
    of writing this test rather than a convenience: the spec's own sketch —
    "out and back ten times with dy returned to its start" — is NOT a
    zero-sum path, because path-independence is spent (§4.3 calls it a
    theorem) and a mouse-move swallowed on one leg makes the two directions
    cross at different dy, which legitimately walks the value ~1100 counts in
    ten cycles with the pivot working perfectly. What must be zero is the
    CROSSING ITSELF: with no vertical travel, twenty of them may not move the
    value one count. A design recomputing `pressValue - dy * gain(dx)` fails
    loudly here — at dy = -30 the value would jump ~233 counts per crossing.
    """
    knob = a_macro_knob(surface)

    fine, finest, _h = bands(knob)
    deep, shallow = finest + 24, fine + 2   # either side of a boundary
    path = [(deep, -30)] + [(shallow, -30), (deep, -30)] * 10  # 20 crossings
    seen = drag_path(surface, knob, path,
                     watch=lambda: knob.property("value"))
    reference = seen[0]
    worst = max(abs(v - reference) for v in seen)
    assert worst <= 1, (
        f"a horizontal shuttle at constant dy moved the value by up to "
        f"{worst} counts; a crossing is being paid for in value")
    assert knob.property("band") == 2


def test_the_band_falls_back_with_HYSTERESIS(surface):
    """A finger resting exactly on a boundary must not chatter between gains."""
    knob = a_macro_knob(surface)
    fine, _fst, hyst = bands(knob)
    drag_path(surface, knob, [(fine + 12, 0)])        # into FINE
    assert knob.property("band") == 1

    drag_path(surface, knob, [(fine + 12, 0), (fine - hyst + 1, 0)])  # inside the guard
    assert knob.property("band") == 1, (
        "the band fell back at 55px; the hysteresis is 6px, so FINE holds "
        "until 52")

    drag_path(surface, knob, [(fine + 12, 0), (fine - hyst - 12, 0)])  # well clear
    assert knob.property("band") == 0


def test_pulling_EITHER_WAY_reaches_the_same_band(surface):
    """`|dx|`, never signed. The macro bay is right-anchored: the rightmost
    macro has 67px to its right and 1213 to its left, so a signed threshold
    would leave one of six knobs un-fine-tunable and differing from its five
    identical-looking neighbours in a way nothing on screen could explain."""
    knob = a_macro_knob(surface)
    fine, finest, _h = bands(knob)
    mid = (fine + finest) // 2               # inside FINE, whatever FINE is
    drag_path(surface, knob, [(mid, 0)])
    right = knob.property("band")
    drag_path(surface, knob, [(-mid, 0)])
    assert right == knob.property("band") == 1


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_dragging_a_knob_up_raises_it_at_every_rotation(param_map, tmp_path,
                                                        rotation):
    """THE TEST THAT WOULD HAVE CAUGHT THE ORIGINAL BUG.

    "Up" means up ON THE PANEL, so the scene-space offset that produces it is
    different at every rotation — which is exactly why `translation` cannot be
    used and `centroid.position` can.
    """
    surface = Surface(param_map, tmp_path, rotation=rotation)
    try:
        model = surface.models.params.pageModel(surface.models.params.macroPage)
        param_id = model.ids()[0]
        surface.models.params.apply({param_id: 64})
        surface.settle()

        knob = controls_of(surface, "KnobDial")[0]
        # Up on the panel, expressed in the scene. The surface is rotated by
        # `rotation` degrees, so a panel-space (0, -40) becomes this.
        travel = {0: (0, -40), 90: (40, 0), 180: (0, 40), 270: (-40, 0)}[rotation]
        drag_on(surface, knob, *travel)

        assert model.data(model.index(0, 0), PageModel.Value) > 64, (
            f"at {rotation} degrees, dragging up on the panel did not raise the "
            f"value — the drag is reading scene axes")
        surface.assert_quiet()
    finally:
        surface.close()


def test_a_drag_asks_the_engine_rather_than_only_moving_the_picture(surface):
    model = surface.models.params.pageModel(surface.models.params.macroPage)
    param_id = model.ids()[0]
    surface.models.params.apply({param_id: 64})
    surface.settle()

    asked = []
    surface.models.params.valueRequested.connect(
        lambda pid, v: asked.append((pid, v)))
    drag_on(surface, controls_of(surface, "KnobDial")[0], 0, -40)

    assert asked, "the drag moved the picture and told nobody"
    assert all(pid == param_id for pid, _ in asked)
    surface.assert_quiet()


def test_a_drag_opens_the_ring_it_was_answering(surface):
    """Touching a confirmed reading makes it a belief again."""
    model = surface.models.params.pageModel(surface.models.params.macroPage)
    param_id = model.ids()[0]
    surface.models.params.apply({param_id: 64})
    assert model.answered(param_id)

    drag_on(surface, controls_of(surface, "KnobDial")[0], 0, -40)
    assert not model.answered(param_id)
    surface.assert_quiet()


def test_a_control_is_lit_from_the_moment_a_finger_lands(surface):
    """Not from when it has travelled far enough to count as a drag.

    `startDragDistance` is 10px, which is a visible pause on glass — touching a
    control and holding still used to light nothing, so the surface looked
    unresponsive at exactly the moment you had committed to it.
    """
    knob = controls_of(surface, "KnobDial")[0]
    middle = knob.mapToScene(QPointF(knob.width() / 2, knob.height() / 2))
    point = QPoint(int(middle.x()), int(middle.y()))

    assert not knob.property("held")
    QTest.mousePress(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()
    assert knob.property("held"), "a resting finger lit nothing"
    QTest.mouseRelease(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()
    assert not knob.property("held")
    surface.assert_quiet()


################################################################################
# The toggle — one square, exactly two options
################################################################################

def toggle_labelled(surface, label):
    found = [t for t in controls_of(surface, "ToggleSquare")
             if t.property("label") == label]
    assert len(found) == 1, f"expected one {label!r} toggle, found {len(found)}"
    return found[0]


def tap_control(surface, item):
    """A press and a release at the control's centre, with no travel between
    them — so `TapHandler.tapped` fires rather than any drag threshold ever
    engaging. The same shape `test_press.py`'s own sweep drives a tap with."""
    middle = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    point = QPoint(int(middle.x()), int(middle.y()))
    QTest.mousePress(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()
    QTest.mouseRelease(surface.window, Qt.LeftButton, Qt.NoModifier, point)
    surface.settle()


def test_a_tap_on_the_toggle_COMMITS_the_other_option(surface):
    """The whole interaction `MatrixCell.qml`'s MUTE button proved: the tap
    flips the SHOWN state, so the request is always about what is on
    screen."""
    surface.models.view.go("playing")
    surface.settle()
    surface.models.params.apply({"mono_switch": 0})
    surface.settle()
    toggle = toggle_labelled(surface, "Mono")
    assert toggle.property("value") == 0

    tap_control(surface, toggle)
    assert toggle.property("value") == 127, (
        "a tap from Off did not commit On — a toggle must always move to the "
        "OTHER option")

    tap_control(surface, toggle)
    assert toggle.property("value") == 0, "a second tap did not flip back"
    surface.assert_quiet()


def test_a_tap_on_the_toggle_asks_the_engine_rather_than_only_moving_the_picture(surface):
    """The exact same requirement `KnobDial`'s own drag is held to — see
    `test_a_drag_asks_the_engine_rather_than_only_moving_the_picture` above —
    driven through a tap instead of a drag, and through the SAME
    `Params.valueRequested` signal every widget reports through."""
    surface.models.view.go("playing")
    surface.settle()
    surface.models.params.apply({"mono_switch": 0})
    surface.settle()

    asked = []
    surface.models.params.valueRequested.connect(
        lambda pid, v: asked.append((pid, v)))
    tap_control(surface, toggle_labelled(surface, "Mono"))

    assert asked == [("mono_switch", 127)], (
        f"expected one request for mono_switch=127, got {asked}")
    surface.assert_quiet()


def test_preserve_bends_ALT_LABEL_still_resolves_under_the_new_widget(surface):
    """A control's displayed LABEL depending on its own CURRENT VALUE — a
    genuinely non-obvious interaction, and the one thing changing
    `preserve_bend`'s widget from `segmented` to `toggle` could have quietly
    broken. `alt_label` is resolved by `Deriver.condition_holds`, which reads
    `options` and `Theme.optionIndex` — nothing about either changes with the
    widget — but this proves it through the REAL tap-driven path rather than
    by inspecting the map.
    """
    surface.models.view.go("playing")
    surface.settle()
    surface.models.params.apply({"preserve_bend": 0})
    surface.settle()
    toggle = toggle_labelled(surface, "On Preset Load")
    assert "power off" not in toggle.property("label")

    tap_control(surface, toggle)
    assert toggle.property("value") == 1, "the tap did not commit KEEP MINE"
    assert "power off" in toggle.property("label"), (
        "preserve_bend's alt_label did not resolve once KEEP MINE was tapped "
        "— the caveat must appear the moment there is something to lose")
    surface.assert_quiet()


def test_a_toggle_with_an_unnamed_value_still_flips_to_a_named_one(surface):
    """`options.length !== 2` is the only refusal `toggle()` carries; an
    unnamed value (index -1) must still resolve to a real option rather than
    doing nothing at all."""
    surface.models.view.go("playing")
    surface.settle()
    surface.models.params.apply({"mono_switch": 8})   # a value NO option names
    surface.settle()
    toggle = toggle_labelled(surface, "Mono")
    assert toggle.property("unnamed") is True

    tap_control(surface, toggle)
    assert toggle.property("value") == 0, (
        "a tap from an unnamed value must land on a real option, not stay "
        "unnamed or silently do nothing")
    surface.assert_quiet()


################################################################################
# The budget
################################################################################

def test_every_page_fits_the_panel(surface):
    """Nothing on screen says when this stops being true — the last tile is
    simply not drawn. The FX row with every dial and the double-wide picker
    needs 1135 of 1280, which is why the row starts at x = 0 and not at the
    macro rule."""
    row = surface.named("detailBay")
    over = []
    for tab in surface.models.params.tabs:
        surface.models.view.go(tab["id"])
        surface.settle()
        if row.width() > 1280:
            over.append(f"{tab['id']} needs {row.width():.0f}")
    assert not over, "these pages run off the panel: " + ", ".join(over)
    surface.assert_quiet()


def test_the_macro_bay_ends_where_the_tab_strip_begins(surface):
    """The macro rule. The preset panel ends at it and the strip starts on it,
    so the three have to agree to the pixel."""
    bay = surface.named("macroBay")
    strip = surface.named("tabStrip")
    assert bay.mapToScene(QPointF(0, 0)).x() == pytest.approx(
        strip.mapToScene(QPointF(0, 0)).x(), abs=1.0)
    surface.assert_quiet()


def test_the_row_is_sized_from_the_model_not_from_its_children(surface):
    """A `Repeater` is ITSELF a child of its parent, so `children.length` is one
    more than the delegate count. Dividing a row by it once made every scan
    option a quarter of the width instead of a third."""
    row = surface.named("detailBay")
    model = surface.models.params.pageModel(surface.models.view.page)
    expected = (model.slotCount * 134) + 9 * max(0, model.slotCount - 1)
    assert row.width() == pytest.approx(expected, abs=0.5)
    surface.assert_quiet()


def test_an_algorithm_with_fewer_dials_shortens_the_row(surface, param_map):
    """And does not leave holes in it. A row of live controls should not
    contain furniture; an empty square still asks to be read."""
    surface.models.view.go("fx")
    surface.settle()
    row = surface.named("detailBay")

    by_dials = sorted(param_map.fx_algorithms, key=lambda a: len(a.dials))
    surface.models.params.apply({"fx_algorithm": by_dials[-1].reci_type})
    surface.settle()
    wide = row.width()

    surface.models.params.apply({"fx_algorithm": by_dials[0].reci_type})
    surface.settle()
    assert row.width() < wide
    surface.assert_quiet()
