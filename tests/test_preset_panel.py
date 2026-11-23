################################################################################
# test_preset_panel.py — the left-hand panel is budgeted to the pixel.
#
# It has 190px (`Theme.macroHeight`), no scrolling, and every height in it is
# FIXED rather than derived from the font, because the Pi measures text
# differently from the Mac. Overrunning is not an error at runtime: the column
# draws past the bottom of the panel and into the row below, or the last row of
# tags lands over the page's own controls. Nothing on screen says it happened.
#
# So the check has to be an assertion rather than a screenshot, and it has to
# run the REAL surface with real fonts, because `implicitHeight` is whatever the
# text engine says it is.
#
# ─── AND IT HAS TO BE LOADED WITH THE WORST CASE, OR IT CANNOT FAIL ─────────
#
# The store is empty here — every surface test gets a tmp database — so a panel
# left at its defaults has no tags in it at all, and its height would pass this
# while saying nothing. `worst_case()` fills it with more tags than there are
# slots and the longest name in the scanned library.
################################################################################

import pytest
from PySide6.QtCore import QPointF

from osmose.core import tags as preset_tags
from osmose.qt.models import CurrentPreset
from osmose.store.presets import SettingRow

from .surface import SAMPLE_LIBRARY, SAMPLE_SETTINGS, Surface, descend, run_for

#: `Theme.macroHeight`. Stated rather than read, so a Theme change that shrinks
#: the panel fails here instead of quietly agreeing with itself.
PANEL_HEIGHT = 190

#: The longest name in the scanned library. It is what the 40px title shrinks to
#: fit, so the height the block reports with it is the real worst case.
LONGEST_NAME = "transitor shimmer keys"

#: The fixture's loaded preset, and `Theme.inkFaint` — the ink a note that is
#: not the preset's own name is drawn in.
SAMPLE_NAME = SAMPLE_LIBRARY[0].name
FAINT = "#5a5450"


@pytest.fixture
def surface(param_map, tmp_path):
    made = Surface(param_map, tmp_path)
    yield made
    made.close()


def worst_case(surface) -> None:
    """Fill the panel with the most it can ever be asked to show.

    Synthetic rather than read out of the library, and that is deliberate: the
    test database is EMPTY, so taking the worst case from it would leave the
    panel showing nothing and every assertion below would hold against a column
    with no tag rows in it.
    """
    codes = [code for code, group in preset_tags.GROUP_OF.items()
             if group in ("Category", "Type", "Character")]
    assert len(codes) >= CurrentPreset.TAG_SLOTS + 2, "not enough real codes"
    surface.models.current.set_identity(
        name=LONGEST_NAME, author="S.Gulluni",
        tags=tuple(codes[:CurrentPreset.TAG_SLOTS + 2]))
    # REAL TIME, not a settle() loop. Qt lays a positioner out in the POLISH
    # phase and `processEvents()` returns the moment the queue is empty — which
    # can be before polish has run for delegates a Repeater has only just
    # created. The strip then reports height 0 with twelve visible 96px chips
    # inside it, and every assertion here measures an empty panel.
    run_for(0.08)


def tag_strip(surface):
    """The tag lane — a Row of chips, one per slot."""
    strip = surface.find("tagGrid")
    assert strip is not None, "the tag strip is not under the panel"
    return strip


def chips(surface):
    return [item for item in tag_strip(surface).childItems()
            if item.width() > 0 and item.height() > 0]


################################################################################
# The budget
################################################################################

def test_the_panel_fits_its_190px(surface):
    """8 for the badge, 48 for the name, 20 for the credit, 96 for the tags and
    12 of spacing, in 190 — six to spare."""
    column = surface.find("presetPanelColumn")
    assert column is not None, "the preset panel's column is not in the tree"

    worst_case(surface)
    # Non-vacuity: the column must actually be showing a full lane, or its
    # height says nothing whatever about the layout under test.
    assert tag_strip(surface).property("height") > 0, \
        "the tag strip rendered nothing, so this measured an empty panel"

    height = column.property("height")
    assert height <= PANEL_HEIGHT, (
        "the preset panel overruns by %.0fpx with a full tag list — it has no "
        "scrolling, so the overrun is drawn over the row below"
        % (height - PANEL_HEIGHT))
    surface.assert_quiet()


def test_the_name_sits_at_the_top_of_the_panel(surface):
    """It was vertically centred once, which left it floating and spent the
    slack at both ends. It belongs directly under the wordmark, and every pixel
    it is not floating in is a pixel the tag lane can have."""
    column = surface.find("presetPanelColumn")
    assert column.property("y") == 0, \
        "the panel's column is not top-aligned — the name is floating again"


def test_a_tag_chip_is_big_enough_for_a_finger(surface):
    """ASSERTED HERE RATHER THAN LEFT TO THE PRESS SWEEP, and that is the whole
    point of the test. The sweep walks the live tree for ENABLED handlers, and
    a fixture whose preset carries no tags renders the chips empty with their
    handlers off — so v1's sweep never once looked at them, and they sat at
    26px under a 28px floor for as long as they existed.

    Width is the binding dimension: 28.5 against the minimum, which is what the
    1px gaps bought. Height has slack and is where the badge's 12px came from.
    """
    worst_case(surface)
    drawn = chips(surface)
    assert drawn, "the tag strip rendered no chips"
    narrowest = min(chip.width() for chip in drawn)
    shortest = min(chip.height() for chip in drawn)
    assert narrowest >= 28, f"tag chips are {narrowest:.1f}px wide — under a fingertip"
    assert shortest >= 28, f"tag chips are {shortest:.0f}px tall — under a fingertip"


def test_the_strip_draws_exactly_as_many_chips_as_python_sends(surface):
    """Two numbers in two languages describing one layout. QML clips silently
    and Python pads silently, so a mismatch shows up as neither — which is why
    v1 pinned them with a test comparing SOURCE TEXT. Here QML binds to
    `CurrentPreset.tagSlots` and there is one number; what is left to check is
    that it is the number actually DRAWN.

    v1's version of this asserted the declaration alone, and went on being true
    while the strip rendered nothing at all.
    """
    assert tag_strip(surface).property("slots") == CurrentPreset.TAG_SLOTS
    worst_case(surface)
    assert len(chips(surface)) == CurrentPreset.TAG_SLOTS


def test_the_overflow_chip_is_the_last_one_and_answers_no_finger(surface):
    """Fourteen tags into twelve slots. The thirteenth and fourteenth become
    `+3 more`, which stands for no one tag — so it opens nothing, and its
    handler is off rather than opening the browser filtered by "" ."""
    worst_case(surface)
    strip = tag_strip(surface)
    handlers = [child for chip in strip.childItems()
                for child in chip.children()
                if "TapHandler" in child.metaObject().className()]
    assert len(handlers) == CurrentPreset.TAG_SLOTS
    assert sum(1 for h in handlers if not h.property("enabled")) == 1, \
        "exactly one chip — the overflow — should refuse a tap"


################################################################################
# The seam B4 connects
################################################################################

def test_tapping_a_tag_asks_for_that_tag_and_nothing_else(surface):
    """The signal exists, carries the CODE, and fires. Nothing consumes it yet
    — B4's browser is what it is for — and asserting it here is the difference
    between a seam that is exercised and one that is merely declared. That
    distinction is the whole lesson of `Stale.labels`.
    """
    worst_case(surface)
    panel = surface.find("presetPanel")
    heard: list[str] = []
    panel.tagChosen.connect(heard.append)

    strip = tag_strip(surface)
    first = next(chip for chip in strip.childItems() if chip.width() > 0)
    code = first.property("entry")["code"]
    assert code, "the first chip carries no tag, so this tests nothing"

    tap = next(child for child in first.children()
               if "TapHandler" in child.metaObject().className())
    # `tapped` is what the handler emits; driving the signal rather than
    # synthesising a touch keeps this a test of the WIRING, which is what is
    # under review. `test_press.py` is what proves a finger reaches it.
    tap.tapped.emit(None, None)
    run_for(0.02)
    assert heard == [code]


def test_SYSTEM_opens_ALREADY_on_the_diagnostics_tab(surface):
    """It asks about THIS sound, THIS session AND this device, and what it
    opens has to be visible.

    THE FAILURE THIS GUARDS AGAINST IS A SOFT LOCK, not a dead button.
    `ViewState.modal` is `scanOpen || infoOpen`, and `AppShell` turns
    `enabled` off on the header, both bays, this panel and the browser
    whenever it is true — so opening a screen nothing renders disables the
    whole surface with no visible change and nothing on screen to dismiss,
    and only a session restart clears it.

    From here it is TWO state changes, and the order is the mechanism:
    opening `InfoView` deliberately resets the tab to DIAGNOSTICS, so the
    button sets the tab AFTER — and Qt paints no frame until the stack
    unwinds, so the screen must arrive already on DIAGNOSTICS. PATCH — this
    button's own sibling in the column until 2026-08-06 — retired the same
    day its destination (PRESET, CONFIG) folded into the screen this button
    already opened; SYSTEM (INFO until 2026-08-07, when DEVICE folded in as
    a third tab too) is the only door in this column now.

    ASSERTED AT THE EFFECT and not at the affordance, because this project's
    RESTORE answered every finger for months while raising a TypeError: the
    sweep above only ever asks whether a control responds.
    """
    button = surface.find("infoButton")
    assert button is not None and min(button.width(), button.height()) >= 28, \
        "the SYSTEM button is missing or under the finger minimum"
    assert (button.width(), button.height()) == (87, 40), (
        f"SYSTEM is {button.width():.0f}x{button.height():.0f}, not the "
        f"87x40 that matches the tab strip's own cell")

    tap = next(child for child in button.children()
               if "TapHandler" in child.metaObject().className())
    assert tap.property("enabled"), "a finger cannot reach SYSTEM"

    tap.tapped.emit(None, None)
    run_for(0.05)
    assert surface.models.view.infoOpen, "SYSTEM opened nothing"
    assert surface.models.view.infoView == "diagnostics", (
        "InfoView opened on %r — the tab must be set AFTER infoOpen, "
        "which resets it" % surface.models.view.infoView)
    info_band = surface.find("detailInfoBand")
    assert info_band is not None and info_band.isVisible(), (
        "infoView says diagnostics and the INFO band is not what is drawn")
    surface.assert_quiet()


################################################################################
# What the panel is NOT
################################################################################

def test_nothing_on_the_panel_answers_a_tap_but_the_offered_targets(surface):
    """NO PANEL-WIDE TAP HANDLER. One on the whole panel gets its own delivery
    pass, so it fires ALONGSIDE whichever target was actually hit — tapping a
    tag would open the browser and SYSTEM at once. The NAME is not a target
    either: a 340px block of type that silently does something is a target
    whose edges you cannot see.
    """
    worst_case(surface)
    panel = surface.find("presetPanel")
    handled = [item for item in descend(panel, lambda c: True)
               if any("TapHandler" in child.metaObject().className()
                      for child in item.children())]
    names = sorted(item.objectName() for item in handled)
    # Twelve chips carry no objectName of their own; SYSTEM (`infoButton`)
    # is the only named one now that PATCH has left the panel — see the
    # file header — and the panel and the name must not appear at all.
    assert names.count("presetName") == 0, "the name is a tap target again"
    assert "patchButton" not in names, "PATCH left this panel 2026-08-06"
    assert "infoButton" in names, (
        "SYSTEM left the panel — the button without which the DIAGNOSTICS "
        "screen is unreachable from anywhere")
    assert "panelStar" in names, (
        "the star left the panel — the loaded preset's own favourite has no "
        "door but the browser's cell and SYSTEM's PRESET tab")
    assert "panelSave" in names, "SAVE left the panel"
    assert len(handled) == CurrentPreset.TAG_SLOTS + 3, (
        "%d items on the panel take taps; expected twelve chips, SYSTEM, "
        "the star and SAVE" % len(handled))


################################################################################
# The star, 2026-09-26 — the loaded preset's own favourite, under SYSTEM
################################################################################
#
# The owner's request: "a star to favorite the active preset just below
# system". Favourites are OURS — the protocol has no such concept — so the
# star draws a fact only this panel holds, and the two other places it is
# offered (the browser's cell, SYSTEM's PRESET tab) both need a screen
# change to reach. This one is on the resting surface, beside the name it
# is about.

#: `Theme.coral`, stated here the way `PANEL_HEIGHT` is: the one colour that
#: means "what the USER did" on this surface, and the star wears it lit.
CORAL = "#ff7f66"


def _tap(item):
    tap = next(child for child in item.children()
               if "TapHandler" in child.metaObject().className())
    assert tap.property("enabled"), "a finger cannot reach it"
    tap.tapped.emit(None, None)
    run_for(0.05)


def _glyph(star):
    return next(child for child in star.childItems()
                if "Text" in child.metaObject().className())


def test_the_star_sits_directly_under_SYSTEM_and_fills_its_column(surface):
    """Under SYSTEM's left edge, the column's 4px under it, and SYSTEM's own
    40 tall — SHARING SYSTEM'S WIDTH WITH SAVE since 2026-11-23, 41 + 5 + 41
    = 87, so the column is still one stack of two rows — the two-cell stack this column held until PATCH left, which
    governs the row again and puts the panel at its 190 exactly (the 190px
    test above is what says it still fits). It opened at 28, the height that
    left the row to the name column; the owner's "bigger by 2.2x" made the
    glyph 37px, which 28 cannot hold."""
    star = surface.find("panelStar")
    button = surface.find("infoButton")
    assert star is not None, "the star is not on the panel"
    assert star.isVisible(), "the fixture's preset is placed; the star hides"
    save = surface.find("panelSave")
    assert (star.property("width") + 5 + save.property("width")
            == button.property("width")), \
        "the star and SAVE together are not the width of SYSTEM above them"
    # IN THE SCENE: the star sits in a Row of its own beside SAVE, so its
    # `x`/`y` are the Row's and say nothing about SYSTEM's.
    at, under = star.mapToScene(QPointF(0, 0)), button.mapToScene(QPointF(0, 0))
    assert at.x() == under.x()
    assert at.y() == under.y() + button.property("height") + 4, \
        "the star is not directly under SYSTEM"
    assert min(star.width(), star.height()) >= 28, "under the finger minimum"
    assert star.property("height") == button.property("height"), (
        "the star is %.0f tall, not SYSTEM's %.0f — the column is no longer "
        "one stack of two equal cells"
        % (star.property("height"), button.property("height")))
    assert button.property("height") + 4 + star.property("height") == 84, (
        "the buttons' column is %.0f tall, not 84 — the panel's 190 is spent "
        "to the pixel, so any growth here draws over the tag strip"
        % (button.property("height") + 4 + star.property("height")))
    surface.assert_quiet()


def test_the_star_wears_the_loaded_presets_OWN_flag(surface):
    """An outline in the faint ink while the preset is not a favourite, a
    filled coral star while it is — the browser cell's own grammar, so the
    same fact reads the same in both places. Live, not a snapshot: the
    address notifies, and the glyph follows it."""
    star = surface.find("panelStar")
    surface.models.current.set_address(favourite=False)
    run_for(0.05)
    glyph = _glyph(star)
    assert glyph.property("text") == "\u2606", "not a favourite, not an outline"
    assert glyph.property("color").name().lower() != CORAL, \
        "an unstarred preset is wearing the lit colour"

    surface.models.current.set_address(favourite=True)
    run_for(0.05)
    assert glyph.property("text") == "\u2605", "a favourite, not a filled star"
    # `.name()` on both sides: two QColors of one RGB do not compare equal
    # across QML property kinds — CLAUDE.md's own trap.
    assert glyph.property("color").name().lower() == CORAL, \
        "the lit star is not in Theme.coral, the one colour for what the user did"
    surface.assert_quiet()


def test_tapping_the_star_asks_the_library_to_flip_THIS_presets_flag(surface):
    """The panel cannot write. It asks `Library`, which asks the engine — the
    same route the browser's cell takes (`test_wiring.py`'s "starring reaches
    the engine and not the store"). Asserted at the request, with the LOADED
    preset's own address and the OPPOSITE of its current flag."""
    asked = []
    surface.models.library.favouriteRequested.connect(
        lambda bank, program, on: asked.append((bank, program, on)))
    # 30:1 IS THE FIXTURE'S OWN ROW for the loaded name — `Library` refuses
    # a slot it has no row for (the browser cannot star what it cannot
    # show), and the fixture's 30:7 is an address with nothing behind it.
    # On the panel the two always agree: `placed` MEANS the store has the
    # row, and the library is read from the same store.
    surface.models.current.set_address(bank=30, program=1, favourite=False)
    run_for(0.05)

    _tap(surface.find("panelStar"))
    assert asked == [(30, 1, True)], (
        "the star asked for %r — it must name the loaded preset's slot and "
        "the opposite of its flag" % (asked,))
    surface.assert_quiet()


def test_the_star_is_offered_only_for_a_preset_whose_slot_is_KNOWN(surface):
    """There is nothing to hang the flag on otherwise — the same rule as
    SYSTEM's PRESET tab star. Hidden, not merely disabled: an outline that
    answers no finger is a control that looks broken."""
    star = surface.find("panelStar")
    surface.models.current.set_address(placed=False)
    run_for(0.05)
    assert not star.isVisible(), "the star is offered for a preset with no slot"
    surface.models.current.set_address(placed=True)
    run_for(0.05)
    assert star.isVisible()
    surface.assert_quiet()


################################################################################
# Saved settings — SAVE beside the star, and the name line
################################################################################
#
# The star's 87x40 row is split ★ | ＋: two 41px targets with a 5px gap, so
# the column is still 84 tall and the panel still 190. SAVE is offered on
# the star's own condition — a slot is known — because a setting is filed
# under its preset's slot and has nowhere to go without one.

def test_save_is_offered_only_with_a_known_slot(surface):
    star, save = surface.find("panelStar"), surface.find("panelSave")
    button = surface.find("infoButton")
    assert save is not None, "SAVE is not on the panel"
    assert save.isVisible()
    assert star.property("width") == 41 and save.property("width") == 41
    assert save.property("x") == star.property("x") + 41 + 5
    assert save.property("y") == star.property("y")
    assert save.property("height") == button.property("height")

    surface.models.current.set_address(placed=False)
    run_for(0.05)
    assert not save.isVisible(), "SAVE is offered for a preset with no slot"
    surface.models.current.set_address(placed=True)
    run_for(0.05)
    assert save.isVisible()
    surface.assert_quiet()


def _editor(modal):
    return descend(modal, lambda c: c.objectName() == "settingNameEditor")[0]


def test_save_modal_prefills_and_saves(surface):
    # 30:1 already holds the fixture's "verse", so the next free number is 1;
    # with "setting 1" saved too, it is 2.
    surface.models.current.set_address(bank=30, program=1)
    run_for(0.05)
    _tap(surface.find("panelSave"))
    assert surface.models.view.saveSettingOpen, "SAVE did not open its modal"
    assert surface.models.view.modal, "the SAVE modal does not take the surface"
    modal = surface.find("saveSettingModal")
    assert modal.isVisible()
    assert not surface.find("presetPanel").isEnabled(), \
        "the panel is still live behind SAVE — covering is not disabling"
    assert _editor(modal).property("text") == "setting 1"

    saved = []
    surface.models.current.settingSaveRequested.connect(saved.append)
    _tap(descend(modal, lambda c: c.objectName() == "settingNameOk")[0])
    assert saved == ["setting 1"]
    assert not surface.models.view.saveSettingOpen, "OK left the modal up"

    # ...the next free number, past one already taken.
    # Matched without regard to case, as the store's own uniqueness is.
    surface.models.library.setSettings([
        *SAMPLE_SETTINGS,
        SettingRow(id=2, bank=30, program=1, name="Setting 1",
                   state={}, updated_at="")])
    surface.models.view.saveSettingOpen = True
    run_for(0.05)
    assert _editor(modal).property("text") == "setting 2"
    surface.models.view.saveSettingOpen = False

    # ...and an applied setting prefills its OWN name, so saving over it is
    # one tap.
    surface.models.current.set_applied_setting("verse")
    surface.models.view.saveSettingOpen = True
    run_for(0.05)
    assert _editor(modal).property("text") == "verse"
    _tap(descend(modal, lambda c: c.objectName() == "settingNameCancel")[0])
    assert not surface.models.view.saveSettingOpen
    assert saved == ["setting 1"], "CANCEL saved"
    surface.assert_quiet()


def test_the_panel_names_the_applied_setting(surface):
    name = surface.find("presetName")
    note = surface.find("presetApplyNote")
    assert name.property("text") == SAMPLE_NAME
    assert not note.isVisible(), "a note is drawn with nothing to say"

    surface.models.current.set_applied_setting("verse")
    run_for(0.05)
    assert name.property("text") == SAMPLE_NAME + " · verse"

    surface.models.current.set_apply_note("stopped: the preset changed")
    run_for(0.05)
    assert note.isVisible()
    assert note.property("text") == "stopped: the preset changed"
    assert note.property("color").name().lower() == FAINT, \
        "the note is not in the faint ink"

    surface.models.current.clear_setting()
    run_for(0.05)
    assert name.property("text") == SAMPLE_NAME
    assert not note.isVisible()
    surface.assert_quiet()
