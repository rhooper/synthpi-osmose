################################################################################
# test_current_preset.py — who the loaded preset is, with no engine behind it.
#
# ─── "None MEANS THIS DID NOT SAY" IS THE WHOLE FILE ────────────────────────
#
# A dump is a PARTIAL STATEMENT. A preset change sends a ~20-message
# announcement carrying the name and a truncated tag line, and only then the
# ~650-message configuration carrying the author, the macro labels and the
# matrix. So `set_identity` has to distinguish "the author is empty" from "this
# burst did not mention the author" — and the announcement is the case that
# proves it, because getting it wrong wipes the credit off the panel a second
# before the config would have filled it in.
#
# That distinction is why `PresetIdentity`'s fields default to None rather than
# to "", and most of what follows is asserting that this model honours it.
################################################################################

import pytest

from osmose.core import matrix_view
from osmose.core import tags as preset_tags
from osmose.core.ribbon import Stripe
from osmose.qt.models import CurrentPreset

from .surface import app


@pytest.fixture(autouse=True)
def _application():
    app()


def emissions(signal) -> list:
    seen: list = []
    signal.connect(lambda *args: seen.append(args))
    return seen


################################################################################
# Identity, and what a partial statement may not do
################################################################################

def test_a_fresh_panel_claims_no_preset():
    current = CurrentPreset()
    assert current.name == ""
    assert current.author == ""
    assert current.tagChips == []


def test_the_announcement_names_the_preset_and_touches_nothing_else():
    """THE CASE THIS MODEL EXISTS FOR. An announcement is a name and a
    truncated tag line; the author arrives a second later with the config. If
    `None` were taken as "empty", the credit would be wiped off the panel in
    the window between the two bursts — a blank where the right answer was
    already showing."""
    current = CurrentPreset()
    current.set_identity(name="alenvers", author="G.Bonneau", tags=("CL", "PA"))
    current.set_identity(name="jenny choir")
    assert current.name == "jenny choir"
    assert current.author == "G.Bonneau"
    assert [chip["code"] for chip in current.tagChips] == ["CL", "PA"]


def test_an_author_the_config_states_as_empty_really_does_clear():
    """The other half. "" is a statement and None is not, so a preset with no
    credit must not inherit the last one's."""
    current = CurrentPreset()
    current.set_identity(name="a", author="G.Bonneau")
    current.set_identity(name="b", author="")
    assert current.author == ""


def test_the_name_and_the_rest_notify_separately():
    """They arrive in different bursts and they hide behind different stale
    facets — `name` and `info`. One signal for both would repaint the credit
    and twelve tag chips every time an announcement landed."""
    current = CurrentPreset()
    named = emissions(current.nameChanged)
    informed = emissions(current.infoChanged)
    current.set_identity(name="jenny choir")
    assert len(named) == 1 and informed == []


def test_saying_the_same_thing_twice_says_nothing():
    """The idle poll brings a dump every ten seconds and the loaded preset is
    usually the same one. A notification per poll is twelve chips rebuilt for a
    difference nobody can see."""
    current = CurrentPreset()
    current.set_identity(name="a", author="b", tags=("CL",))
    said = emissions(current.infoChanged) + emissions(current.nameChanged)
    current.set_identity(name="a", author="b", tags=("CL",))
    assert said == []


################################################################################
# The tag chips — twelve slots, thirteen tags
################################################################################

def test_the_category_leads_because_it_is_what_the_preset_IS():
    current = CurrentPreset()
    # `PA` (Type) listed before `CL` (Category); the chip order is not the
    # device's order.
    current.set_identity(tags=("PA", "CL"))
    assert current.tagChips[0]["code"] == "CL"
    assert preset_tags.GROUP_OF["CL"] == "Category"


#: A realistic spread — one Category and twelve Characters. Taking the first
#: thirteen codes out of `GROUP_OF` instead would give thirteen CATEGORIES,
#: which no preset carries and which quietly turns the ordering assertions
#: below into tests of nothing.
THIRTEEN = ("CL",) + tuple(c for c, group in preset_tags.GROUP_OF.items()
                           if group == "Character")[:12]


def test_the_thirteenth_tag_is_SAID_rather_than_dropped():
    """The panel fits twelve and presets carry up to thirteen — 48 of the 592
    scanned carry more than eight. A silently dropped tag is a preset the panel
    describes incompletely with no sign that it has."""
    current = CurrentPreset()
    current.set_identity(tags=THIRTEEN)
    chips = current.tagChips
    assert len(chips) == CurrentPreset.TAG_SLOTS
    assert chips[-1]["code"] == "", "the overflow chip carries no tag"
    assert chips[-1]["name"] == "+2 more"


def test_exactly_twelve_tags_need_no_overflow_chip():
    """The off-by-one this arithmetic invites: at the limit every tag is shown
    and none of them is spent on saying so."""
    current = CurrentPreset()
    current.set_identity(tags=THIRTEEN[:12])
    chips = current.tagChips
    assert len(chips) == 12
    assert all(chip["code"] for chip in chips)


def test_the_slot_count_is_one_number_that_qml_binds_to():
    """v1 has `TAG_SLOTS = 12` in Python and `readonly property int slots: 12`
    in QML, kept in step by a test comparing source text. QML clips silently and
    Python pads silently, so a mismatch shows up as neither."""
    current = CurrentPreset()
    index = current.metaObject().indexOfProperty("tagSlots")
    assert current.metaObject().property(index).isConstant()
    assert current.tagSlots == CurrentPreset.TAG_SLOTS == 12


def test_a_code_the_library_cannot_expand_is_kept():
    """The library really does contain `BF`, `OG` and `SC`. A panel that drops
    what it does not understand is a panel that is confidently incomplete."""
    current = CurrentPreset()
    current.set_identity(tags=("ZZ",))
    assert [chip["code"] for chip in current.tagChips] == ["ZZ"]


################################################################################
# The address — and the honest refusal
################################################################################

def test_nothing_is_known_about_a_preset_nobody_has_placed():
    """A dump reports what is loaded and NEVER where it came from, so an
    address is something the database supplies or nothing at all. Reported
    honestly rather than as a slot number that was guessed — which matters
    because this bank has actually had an off-by-one in preset addressing."""
    current = CurrentPreset()
    assert current.address["known"] is False
    assert current.address["bank"] == -1 and current.address["program"] == -1
    assert current.canRestore is False


def test_a_placed_preset_can_be_restored():
    current = CurrentPreset()
    current.set_address(known=True, placed=True, bank=30, program=7)
    assert current.canRestore is True
    assert (current.address["bank"], current.address["program"]) == (30, 7)


def test_a_preset_learned_from_a_dump_is_known_but_NOT_restorable():
    """The distinction the button depends on: we know the preset exists and
    what its macros are, and there is nowhere to reload it FROM. Disabled says
    that; failing on the tap does not."""
    current = CurrentPreset()
    current.set_address(known=True, placed=False)
    assert current.address["known"] is True
    assert current.canRestore is False


def test_a_new_preset_clears_the_old_address_rather_than_keeping_it():
    """The worst available failure here is showing the PREVIOUS preset's slot
    beside this one's name, because it reads as an answer."""
    current = CurrentPreset()
    current.set_address(known=True, placed=True, bank=30, program=7)
    current.set_address(known=False)
    assert current.address["known"] is False
    assert current.address["bank"] == -1


################################################################################
# The badge
################################################################################

def test_the_badge_is_always_its_full_width():
    """Sixty-one stripes whether the patch is dense or empty. The silhouette is
    FIXED — that is what makes two presets comparable at a glance — and the
    column is budgeted to the pixel, so a badge that changed length would move
    the name under somebody's eye."""
    current = CurrentPreset()
    current.set_ribbon([Stripe(column=n) for n in range(61)])
    assert len(current.ribbon) == 61
    assert not any(stripe["lit"] for stripe in current.ribbon)


def test_an_empty_matrix_CLEARS_the_badge():
    """Guarded on the dump having carried the configuration and never on
    whether it found any cells: a preset whose matrix is genuinely empty must
    clear the badge, or it wears the previous preset's insignia for as long as
    it is loaded."""
    current = CurrentPreset()
    current.set_ribbon([Stripe(column=0, sources=3)])
    current.set_ribbon([Stripe(column=0)])
    assert not any(stripe["lit"] for stripe in current.ribbon)


def test_a_muted_connection_is_real_and_does_not_light_the_stripe():
    """The badge is a picture of what the patch DOES."""
    current = CurrentPreset()
    current.set_ribbon([Stripe(column=0, sources=0, muted=2)])
    assert current.ribbon[0]["muted"] == 2
    assert current.ribbon[0]["lit"] is False


################################################################################
# The geometry QML reads instead of keeping its own copy
################################################################################

def test_the_matrix_geometry_comes_from_the_packer():
    """ONE DIRECTION OF TRUTH. The packer decides which group starts a new
    column, and it can only do that if its idea of a row's height is the one
    QML draws — get them out of step and the last line of every column is
    clipped away with no error and no warning. v1 keeps two copies and a test
    comparing source text with regexes; this is the copy, so the regexes go."""
    current = CurrentPreset()
    assert current.matrixView == {
        "columns": matrix_view.COLUMNS,
        "rowHeight": matrix_view.ROW_HEIGHT,
        "captionHeight": matrix_view.CAPTION_HEIGHT,
        "blockGap": matrix_view.BLOCK_GAP,
        "band": matrix_view.COLUMN_HEIGHT,
    }


def test_the_geometry_is_constant():
    current = CurrentPreset()
    index = current.metaObject().indexOfProperty("matrixView")
    assert current.metaObject().property(index).isConstant()


################################################################################
# A saved setting, applied
################################################################################

def test_a_fresh_panel_has_no_setting_and_no_note():
    current = CurrentPreset()
    assert current.setting == ""
    assert current.applyNote == ""


def test_current_preset_shows_the_applied_setting_and_the_abort_note():
    current = CurrentPreset()
    setting = emissions(current.settingChanged)
    note = emissions(current.applyNoteChanged)

    current.set_setting_apply("waiting", "bright")
    assert (current.setting, current.applyNote) == ("", "")

    current.set_setting_apply("applying", "bright")
    assert (current.setting, current.applyNote) == ("", "")

    current.set_setting_apply("done", "bright")
    assert (current.setting, current.applyNote) == ("bright", "")
    assert len(setting) == 1

    current.set_setting_apply("aborted", "bright",
                              "a scan began, 3 of 9 differences sent")
    assert current.setting == ""
    assert current.applyNote == "a scan began, 3 of 9 differences sent"
    assert len(setting) == 2 and len(note) == 1

    current.set_setting_apply("waiting", "warm")
    assert current.applyNote == ""


def test_an_unchanged_setting_says_nothing():
    current = CurrentPreset()
    current.set_setting_apply("done", "bright")
    setting = emissions(current.settingChanged)
    note = emissions(current.applyNoteChanged)
    current.set_setting_apply("done", "bright")
    assert setting == [] and note == []


def test_another_preset_arriving_forgets_the_setting_and_its_note():
    """The setting is a fact about the loaded preset. A name that MOVES ends
    it; the idle poll's dump of the same preset must not."""
    current = CurrentPreset()
    current.set_identity(name="alenvers")
    current.set_setting_apply("done", "bright")
    current.set_identity(name="alenvers", author="G.Bonneau")
    assert current.setting == "bright"
    current.set_identity(name="tape melody")
    assert current.setting == ""
    current.set_setting_apply("aborted", "bright", "a scan began")
    current.set_identity(name="saxalam")
    assert current.applyNote == ""


def test_saving_a_setting_is_a_request_for_the_engine():
    current = CurrentPreset()
    seen = emissions(current.settingSaveRequested)
    current.saveSetting("bright")
    assert seen == [("bright",)]


def test_a_saved_setting_is_the_loaded_one():
    current = CurrentPreset()
    current.set_applied_setting("bright")
    assert current.setting == "bright"
    assert current.applyNote == ""


def test_a_refusal_note_can_be_set_and_cleared():
    current = CurrentPreset()
    note = emissions(current.applyNoteChanged)
    current.set_apply_note("a preset is still loading")
    assert current.applyNote == "a preset is still loading"
    current.set_apply_note("")
    assert current.applyNote == ""
    assert len(note) == 2
