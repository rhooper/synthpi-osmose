################################################################################
# test_stale_render.py — B3'S GATE. Does each facet CHANGE THE PICTURE?
#
# ─── WHY THIS TEST EXISTS AT ALL ────────────────────────────────────────────
#
# `Stale.labels` was computed, stored and notified on for the whole of v1's
# life, and `bridge.stale.labels` appears in no `.qml` file — grep it. Four
# other facets were rendered; that one was a value the surface maintained
# perfectly and never drew. Nothing failed. No unit test could see it, because
# the model was RIGHT: it is only the gap between the model and the pixels that
# was wrong, and nothing in this project could previously look at that gap.
#
# The same shape shows up twice more nearby. v1's `ValueWell` accepts `stale`,
# is given it at three call sites, and honours it in no binding — latent only
# because no page declares `widget: fader`. And `PageModel.INFLUENCED` once
# omitted `Linked` from its role list, so the slider-link ring simply did not
# appear: a model that was correct and a delegate that never asked again.
#
# ─── SO THE ASSERTION IS ABOUT PIXELS, AND IT IS ONE FACET AT A TIME ────────
#
# Render the surface. Set ONE facet. Render again. The images must differ. A
# facet that changes nothing on screen fails — which is the only way to state
# "this is drawn somewhere" without naming where and going stale the moment it
# moves.
#
# One at a time matters: setting all five and seeing a difference would pass
# with four renderers and a spare, which is exactly the state that shipped.
#
# ─── AND EACH ONE MUST CHANGE ONLY WHAT IT OWNS ─────────────────────────────
#
# The second half of the gate, and the one that catches the opposite mistake. A
# facet bound to something too broad — `opacity` on the panel rather than on the
# name — passes "did anything change" while hiding four things when it was asked
# to hide one. So each facet also declares the REGION it may touch, and the
# pixels outside it must be identical.
################################################################################

import pytest

from osmose.core.events import STALE_FACETS

from .surface import Surface, run_for

#: Surface coordinates of what each facet is allowed to change, and the renderer
#: it names. `None` means "anywhere" — used by nothing, deliberately: a facet
#: with no bounded region is a facet nobody has decided the meaning of.
#:
#: The panel is (0, 52, 431, 190); the macro bay is (431, 52, 849, 190); the
#: control row is (0, 242, 1280, 158).
REGIONS = {
    # The badge, 61x8 above the name, at the top of the panel column.
    "ribbon": (0, 52, 431, 40),
    # The name, 48px of it under the badge.
    "name":   (0, 52, 431, 120),
    # The credit and the tag lane, the bottom two thirds of the panel.
    "info":   (0, 100, 431, 142),
    # Every control's value assembly — the macro bay and the detail row both.
    "values": (0, 52, 1280, 348),
    # The macro labels, which live in the macro bay only.
    "labels": (431, 52, 849, 190),
}


@pytest.fixture
def surface(param_map, tmp_path):
    made = Surface(param_map, tmp_path)
    # A PRESET THE PANEL CAN ACTUALLY DRAW. Every one of these facets hides
    # something, so a facet whose subject is EMPTY hides nothing and the test
    # passes for the wrong reason — an author of "" is `visible: false` before
    # anything is marked stale.
    made.models.current.set_identity(name="vintage wide bass", author="S.Gulluni",
                                     tags=("CL", "BA", "BG", "DA", "WB", "OS"))
    made.models.params.apply_labels(
        {f"macro_{n}": name for n, name in
         enumerate(["cutoff", "resonance", "detune", "envAmt", "envTime",
                    "drive"], start=1)})
    made.models.params.apply({"macro_1": 96, "macro_2": 38, "macro_3": 112,
                              "macro_4": 64, "macro_5": 24, "macro_6": 81})
    made.models.view.go("fx")
    run_for(0.08)
    yield made
    made.close()


def grab(surface):
    from PySide6.QtGui import QImage
    image = surface.window.grabWindow()
    assert not image.isNull(), "the grab failed"
    return image.convertToFormat(QImage.Format_RGB32)


def differing(first, second, region=None) -> int:
    """How many pixels differ, optionally only inside `region`."""
    x, y, w, h = region or (0, 0, first.width(), first.height())
    count = 0
    for row in range(y, min(y + h, first.height())):
        for column in range(x, min(x + w, first.width())):
            if (first.pixelColor(column, row).rgb()
                    != second.pixelColor(column, row).rgb()):
                count += 1
    return count


################################################################################
# The gate
################################################################################

@pytest.mark.parametrize("facet", STALE_FACETS)
def test_every_facet_changes_the_picture(surface, facet):
    """A facet that draws nothing fails HERE and nowhere else.

    If this fails for `labels`, the decision recorded in the architecture doc's
    §10.2 has been reversed — either wire it to the macro bay's label opacity,
    or take it out of `STALE_FACETS` altogether. What it may not be is a value
    the surface maintains and ignores.
    """
    before = grab(surface)
    surface.models.stale.set_facets({facet: True})
    run_for(0.05)
    after = grab(surface)

    moved = differing(before, after)
    assert moved > 0, (
        f"marking {facet!r} stale changed nothing on screen. It is computed, "
        f"stored and notified on, and no binding reads it — which is precisely "
        f"the state `labels` was in for four milestones.")
    surface.assert_quiet()


@pytest.mark.parametrize("facet", STALE_FACETS)
def test_every_facet_changes_only_what_it_owns(surface, facet):
    """The opposite mistake, and the reason "did anything change" is not enough.

    A facet bound too broadly — `opacity` on the whole panel rather than on the
    name — passes the test above while hiding four things it was asked to leave
    alone. On this panel that is the difference between "we do not know this
    preset's values yet" and a panel that has gone blank.
    """
    before = grab(surface)
    surface.models.stale.set_facets({facet: True})
    run_for(0.05)
    after = grab(surface)

    x, y, w, h = REGIONS[facet]
    outside = differing(before, after) - differing(before, after, (x, y, w, h))
    assert outside == 0, (
        f"marking {facet!r} stale changed {outside} pixels outside "
        f"{REGIONS[facet]}, which is the region it is supposed to own")


def test_the_badge_goes_INVISIBLE_AND_NOT_ABSENT(surface):
    """The column is budgeted to the pixel and does not scroll, so a badge that
    stopped taking its 8px would slide the name and the credit up for the
    second and a half it is missing — a bigger lie than the one being fixed."""
    column = surface.find("presetPanelColumn")
    tall = column.property("height")
    surface.models.stale.set_facets({"ribbon": True})
    run_for(0.05)
    assert column.property("height") == tall, \
        "hiding the badge moved the block under it"


def test_the_name_goes_INVISIBLE_AND_NOT_BLANK(surface):
    """The type shrinks to fit, so an empty string would re-lay-out the block
    and the name would come back at a different size than it left."""
    name = surface.find("presetName")
    surface.models.stale.set_facets({"name": True})
    run_for(0.05)
    assert name.property("text") == "vintage wide bass"
    assert name.property("opacity") == 0


def test_a_clean_recall_does_not_blink(surface):
    """The case with no window of wrongness at all: everything the seed
    answered, nothing to hide. It must not flicker on the way through.

    Marking everything stale and letting the seed unmark as it goes emits
    twice, which is what this rules out — the engine sends ONE `Stale` per
    recall, computed after the seed, from what it managed to supply.
    """
    said = []
    for name in STALE_FACETS:
        getattr(surface.models.stale, f"{name}Changed").connect(
            lambda name=name: said.append(name))
    surface.models.stale.set_facets({facet: False for facet in STALE_FACETS})
    assert said == [], "a recall that answered everything still emitted"
