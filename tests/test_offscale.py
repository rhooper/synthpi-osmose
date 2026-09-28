################################################################################
# test_offscale.py — the state a segmented control could not draw.
#
# ─── WHAT WAS WRONG ─────────────────────────────────────────────────────────
#
# `ScaleSelect.index` matched an option by `===` and the caliper read
# `index < 0 ? 0 : index`, so a device value no option named was drawn as the
# FIRST OPTION. That is not a rare corner: `mono_switch` is CC 9, declared 0
# and 127, and across the 529 vendor factory presets it takes
# `{1: 38, 127: 91, 8: 1, 60: 2, 64: 1}` — 42 of the 133 that set it matched
# neither option, and every one of them showed the caliper bracketing "Off"
# while the switch was engaged. Silently: `current` was null and the accent
# fell back to the category colour, which is what an option with no tint looks
# like anyway.
#
# ─── SO THE ASSERTION IS ABOUT PIXELS ───────────────────────────────────────
#
# The model was never the problem — `index` already answered -1. It was the
# gap between the model and the drawing, which is the one thing a unit test
# cannot see: the fix is a `visible:` and an `opacity:` binding, and a test
# that reads `scale.unnamed` would have passed against the broken surface.
#
# Two questions, and they are not the same one:
#
#   A VALUE NO OPTION NAMES MUST NOT DRAW A CALIPER. And *not* "must not draw
#   the same picture as Off" — which is the assertion that first suggested
#   itself and is nearly useless here. The broken surface did NOT render 8 and
#   0 identically: at -1 no option is `active`, so the "Off" label went dim
#   while the caliper stayed exactly where it was. A whole-image comparison
#   therefore passes against the fault, on 12px of grey type, while the
#   instrument the eye actually reads is still bracketing the wrong answer. So
#   the assertion is about the ACCENT — the caliper is the only thing on the
#   tile drawn in it, and there must be none of it.
#
#   ...AND AN ALIAS MUST DRAW AS THE OPTION IT ALIASES. `matches: [1]` is a
#   whole rule that could exist in the loader, cross to QML in `Row.options`
#   and be read by nothing — the shape `staleValues` had for the whole of B2,
#   correct at every level with its top end unattached.
#
# ─── MONO IS A `ToggleSquare` NOW, NOT A `ScaleSelect` — 2026-08-06 ─────────
#
# The Playing/Voice merge compacted `mono_switch`'s two-option scale into one
# square (`widget: toggle`), and the caliper this file's "gate" section counts
# pixels for does not exist on that form — a toggle states its option by FILL
# and by the LABEL TEXT it shows, not by a mark bracketing a name on a strip.
# The doctrine this file exists to defend is unchanged (a value no option
# names must not be drawn as if it were the first one), and it is still
# `mono_switch` that proves it — `test_the_shipped_map_has_exactly_one_alias_
# and_it_is_the_mono_switch` says so — so the gate below reads `ToggleSquare`'s
# own `toggleFace`/`toggleLabel`/`toggleUnnamed`, and the tree section below
# it reads the identical `unnamed`/`index` root properties `ScaleSelect` and
# `ToggleSquare` share (`Theme.optionIndex`, one rule, two drawings).
################################################################################

import pytest
from PySide6.QtGui import QImage

from osmose.params import loader
from osmose.qt.rows import Deriver

from .surface import Surface, descend, run_for

#: What CC 9 actually holds across the 529 vendor factory presets, counted by
#: `scripts/archive.py`. The first two are the switch; the last three
#: are the stragglers, and NONE of the four presets holding them states a mono
#: interval where 126 of the other 129 do — which is why `matches` is a list
#: of measured values and not `nonzero`.
NAMED = (0, 1, 127)
UNNAMED = (8, 60, 64)


@pytest.fixture
def surface(param_map, tmp_path):
    made = Surface(param_map, tmp_path)
    made.models.view.go("playing")
    run_for(0.05)
    yield made
    made.close()


def scale_labelled(surface, label):
    """The one `ScaleSelect` on screen carrying this caption.

    By label, because a delegate has no `objectName` — and `descend` walks
    `childItems()` rather than `children()`, which is also what "is it on
    screen" means.
    """
    found = [item for item in descend(
        surface.window.contentItem(),
        lambda c: "ScaleSelect" in c.metaObject().className())
        if item.property("label") == label]
    assert len(found) == 1, f"expected one {label!r} scale, found {len(found)}"
    return found[0]


def toggle_labelled(surface, label):
    """The one `ToggleSquare` on screen carrying this caption — `Mono`'s own
    form since the 2026-08-06 merge. Same shape as `scale_labelled` above,
    because the two are the same rule (`Theme.optionIndex`) wearing two
    different drawings."""
    found = [item for item in descend(
        surface.window.contentItem(),
        lambda c: "ToggleSquare" in c.metaObject().className())
        if item.property("label") == label]
    assert len(found) == 1, f"expected one {label!r} toggle, found {len(found)}"
    return found[0]


def discrete_labelled(surface, param):
    """Whichever of the two discrete forms this parameter is drawn as."""
    return (toggle_labelled(surface, param.label) if param.widget == "toggle"
            else scale_labelled(surface, param.label))


def grab(surface):
    """The surface as raw RGB32 bytes, plus its geometry.

    Bytes rather than `pixelColor` per pixel: the region check below compares
    whole rows, and 512,000 Python-level calls per comparison is most of a
    second for nothing.
    """
    image = surface.window.grabWindow().convertToFormat(QImage.Format_RGB32)
    assert not image.isNull(), "the grab failed"
    return image, bytes(image.constBits())


def show(surface, value):
    surface.models.params.apply({"mono_switch": value})
    run_for(0.05)
    return grab(surface)


def outside(first, second, region) -> int:
    """Rows differing ANYWHERE outside `region`, which is (x, y, w, h)."""
    image, a = first
    _, b = second
    x, y, w, h = region
    stride, differing = image.bytesPerLine(), 0
    for row in range(image.height()):
        start = row * stride
        if y <= row < y + h:
            left = a[start:start + x * 4] != b[start:start + x * 4]
            right = (a[start + (x + w) * 4:start + stride]
                     != b[start + (x + w) * 4:start + stride])
            differing += bool(left or right)
        elif a[start:start + stride] != b[start:start + stride]:
            differing += 1
    return differing


def tile_of(item):
    """An item's rectangle in surface coordinates, as ints."""
    from PySide6.QtCore import QPointF
    at = item.mapToScene(QPointF(0, 0))
    return (int(at.x()), int(at.y()), int(item.width()), int(item.height()))


################################################################################
# The gate
################################################################################

def face_of(surface):
    """`Mono`'s own `toggleFace` — the Rectangle whose FILL and EDGE state
    which option is current, `ToggleSquare`'s analogue of the caliper."""
    toggle = toggle_labelled(surface, "Mono")
    return next(c for c in descend(toggle, lambda c: True)
                if c.objectName() == "toggleFace")


def label_of(surface):
    return next(c for c in descend(toggle_labelled(surface, "Mono"),
                                   lambda c: True)
               if c.objectName() == "toggleLabel")


@pytest.mark.parametrize("value", UNNAMED)
def test_a_value_no_option_names_DRAWS_NO_NAMED_STATE(surface, value):
    """THE ORIGINAL FAULT, in the currency that catches it.

    A toggle's face and its label text are a claim about WHICH option, and
    there is no option to claim. Comparing whole pictures would not do: a
    binding that drew 8 and 0 differently while still colouring the face as
    an option would pass an "anything changed" assertion while the panel
    keeps naming a value the instrument never claimed.
    """
    show(surface, 0)
    named = face_of(surface).property("edgeColour")
    assert label_of(surface).property("visible") is True, (
        "the fixture draws no named state at all, so this test asserts nothing")
    show(surface, value)
    odd = face_of(surface).property("edgeColour")
    assert odd != named, (
        f"CC 9 = {value} draws the same edge as a named option — the "
        f"instrument is holding a value this toggle has no name for and the "
        f"panel is naming one anyway")
    assert label_of(surface).property("visible") is False, (
        f"CC 9 = {value} still shows an option's label")
    surface.assert_quiet()


def test_an_aliased_value_draws_as_the_option_it_ALIASES(surface):
    """`matches: [1]` reaches the pixels, or it is a rule nothing applies.

    38 factory presets hold CC 9 = 1 and 36 of them also state a musical mono
    interval — the switch's documented job. `fat model d` settles it from the
    other side: the vendor archive says 127 and this instrument's own dump of
    the same preset says 1, `idMonoInt` 12 in both.
    """
    aliased = show(surface, 1)
    written = show(surface, 127)
    assert aliased[1] == written[1], (
        "CC 9 = 1 and CC 9 = 127 are the same state and must draw identically")
    surface.assert_quiet()


def test_the_scale_still_tells_its_own_options_apart(surface):
    """The companion assertion, and it is not redundant.

    A control that had gone blank, or one where every value drew the same
    picture, would pass both tests above.
    """
    assert show(surface, 0)[1] != show(surface, 127)[1]


def test_the_notice_changes_ONLY_the_control_it_belongs_to(surface):
    """A binding too broad passes "did anything change" while hiding a page.

    The second half of the render gate, for the same reason `test_stale_render`
    has one: the notice is drawn inside the tile and nothing outside it may
    move.
    """
    tile = tile_of(toggle_labelled(surface, "Mono"))
    off = show(surface, 0)
    odd = show(surface, 8)
    assert outside(off, odd, tile) == 0, (
        f"CC 9 = 8 changed pixels outside the Mono tile {tile}")


################################################################################
# ...and the tree behind them
################################################################################

def unnamed_notice_of(surface):
    return next(c for c in descend(toggle_labelled(surface, "Mono"),
                                   lambda c: True)
               if c.objectName() == "toggleUnnamed")


@pytest.mark.parametrize("value", UNNAMED)
def test_the_LABEL_IS_PUT_AWAY_rather_than_parked_on_an_option(surface, value):
    """`ToggleSquare`'s own version of the caliper fix.

    A scale can leave its option names on screen and hide only the caliper
    that claims one of them, because the names are the scale itself. A
    toggle's face IS the claim — there is no neutral background of names to
    fall back on — so what "put away" means here is the OPTION'S OWN label
    going invisible in favour of the raw-number notice, never both at once
    and never neither.
    """
    show(surface, value)
    toggle = toggle_labelled(surface, "Mono")
    assert toggle.property("unnamed") is True
    assert toggle.property("index") == -1
    assert label_of(surface).property("visible") is False, (
        "the toggle is a claim about WHICH option, so there must not be one")
    assert unnamed_notice_of(surface).property("visible") is True


@pytest.mark.parametrize("value", NAMED)
def test_a_named_value_leaves_the_notice_out_of_the_picture(surface, value):
    show(surface, value)
    toggle = toggle_labelled(surface, "Mono")
    assert toggle.property("unnamed") is False
    assert label_of(surface).property("visible") is True
    assert unnamed_notice_of(surface).property("visible") is False


def test_the_notice_says_the_number_the_device_ACTUALLY_holds(surface):
    """The one certain thing on the control, so it must be the raw value.

    A notice that said only "unknown" would throw away the fact — and the
    number is what somebody would quote into `docs/WHAT_IS_ADJUSTABLE.md` when
    asking what 60 means.
    """
    show(surface, 60)
    notice = unnamed_notice_of(surface)
    assert notice.property("visible") is True
    assert "60" in notice.property("text")


def test_a_STALE_value_is_not_reported_as_unnamed(surface):
    """Two different statements, and only one of them is ours to make.

    Stale means we are showing the preset we just LEFT — so captioning that
    number "not on this scale" would assert a fact about a preset that is no
    longer loaded. The caliper goes either way; the notice must not appear.
    """
    show(surface, 8)
    surface.models.stale.set_facets({"values": True})
    run_for(0.05)
    notice = unnamed_notice_of(surface)
    assert notice.property("visible") is False
    surface.assert_quiet()


################################################################################
# One rule, four readers
################################################################################

def test_the_QML_and_PYTHON_matchers_agree_on_every_value(param_map, tmp_path):
    """`Theme.optionIndex` and `Deriver.selected_option` are one question.

    Several things answer it — the caliper or the toggle face, the option
    labels, the patch detail's text row and the label/unused conditionals in
    Python — and a disagreement is invisible: a caliper on one option beside a
    reading naming another looks like a binding fault in whichever one you
    happen to be reading. Both discrete forms — `segmented` and `toggle` — read
    the identical `Theme.optionIndex`, so both are swept here.

    Driven through the REAL binding rather than a reimplementation of it, which
    is the only version of this test worth having.
    """
    made = Surface(param_map, tmp_path)
    try:
        deriver = Deriver(param_map)
        for param in param_map.params:
            if param.widget not in ("segmented", "toggle"):
                continue
            made.models.view.go(param.page)
            run_for(0.03)
            control = discrete_labelled(made, param)
            for value in range(param.lo, param.hi + 1):
                made.models.params.apply({param.id: value})
                run_for(0)
                deriver.values[param.id] = value
                expected = deriver.selected_option(param.id)
                index = control.property("index")
                drawn = (param.options[index].id if index >= 0 else None)
                assert drawn == expected, (
                    f"{param.id} at {value}: QML says {drawn!r}, Python says "
                    f"{expected!r}")
    finally:
        made.close()


def test_no_qml_file_re_implements_the_option_lookup():
    """A fifth copy of `===` over `options` is how the four come apart.

    Written as a sweep of the QML rather than a list of the files that are
    right, so the next form to draw a discrete choice fails this without
    anybody remembering to add a case.
    """
    import re
    from pathlib import Path

    from osmose.qt.app import QML_DIR

    loop = re.compile(r"options\[\w+\]\.value\s*===")
    offenders = [path.name for path in Path(QML_DIR).rglob("*.qml")
                 # `Theme.optionIndex` IS the loop. Exempt by name, so moving
                 # the rule somewhere else fails this until the exemption moves
                 # with it.
                 if path.name != "Theme.qml" and loop.search(path.read_text())]
    assert not offenders, (
        f"{offenders} match an option by hand; use `Theme.optionIndex`, which "
        f"is also what `rows.Deriver.selected_option` applies")


def test_every_discrete_control_can_reach_the_state(param_map):
    """It is not a `mono_switch` feature. Eight controls declare `segmented`
    or `toggle` (six and two, since the Playing/Voice merge compacted
    `mono_switch` and `preserve_bend` into the second form), and each of them
    has values in 0..127 that no option names — `pedal_1` declares nine of a
    hundred and twenty-eight, and 4 of the 13 factory presets that set it hold
    one of the other hundred and nineteen.
    """
    discrete = [p for p in param_map.params if p.widget in ("segmented", "toggle")]
    assert len(discrete) >= 8
    for param in discrete:
        claimed = {v for o in param.options for v in (o.value, *o.matches)}
        assert claimed != set(range(param.lo, param.hi + 1)), (
            f"{param.id} names every value it can hold, so it can never be "
            f"unnamed — delete this assertion rather than weakening the state")


def test_the_shipped_map_has_exactly_one_alias_and_it_is_the_mono_switch():
    """Anything ADDED here is a claim about the instrument, and the report in
    `docs/WHAT_IS_ADJUSTABLE.md` §2 names the evidence for the only one there
    is. A second alias appearing with no note beside it fails here first.
    """
    aliased = {p.id: {o.id: o.matches for o in p.options if o.matches}
               for p in loader.load(confirmed=None).params
               if any(o.matches for o in p.options)}
    assert aliased == {"mono_switch": {"on": (1,)}}
