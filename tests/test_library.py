################################################################################
# test_library.py — the browser's model, with no store and no surface.
#
# ─── THE RULE THIS FILE EXISTS TO POLICE: NO SQLITE IN A GETTER ─────────────
#
# v1's browser is a `@Property(list)` returning a freshly built list of dicts,
# behind `presetInfoChanged` — which fans out to thirteen properties, three of
# which run a full-table SELECT. Qt re-evaluates a property every time its
# notify fires, so typing one character into the search box rebuilt a
# several-hundred-item list of dicts and re-read the library to count the
# favourites, twice.
#
# A `QAbstractListModel` over an in-memory list fixes the shape rather than the
# symptom: a filter change is one `beginResetModel`/`endResetModel`, `data()` is
# an index into a list, and the rows come from the store EXACTLY ONCE — pushed
# in by `wiring.py`, which is the only file allowed to know both sides.
#
# So `FakeRows` here is a plain list. If any test in this file needed a database
# to run, the rule would already be broken.
################################################################################

from dataclasses import dataclass, field

import pytest
from PySide6.QtCore import QModelIndex

from osmose.core import tags as preset_tags
from osmose.qt.models import Library
from tests import synthetic

from .surface import app


@pytest.fixture(autouse=True)
def _application():
    app()


@dataclass
class FakeRow:
    """`store.Row`, as far as the browser is concerned."""

    name: str = ""
    bank: int | None = 30
    program: int | None = 0
    author: str = ""
    tags: list = field(default_factory=list)
    macros: list = field(default_factory=list)
    slider_macro: int | None = None
    favourite: bool = False

    @property
    def placed(self) -> bool:
        return self.bank is not None and self.program is not None


def rows(*specs) -> list[FakeRow]:
    return [FakeRow(**spec) for spec in specs]


#: A library with enough shape to filter, search and star against. `CL` is a
#: Category, `BA` a Type, `AN`/`WA` Characters — a spread rather than twelve of
#: one group, because a filter menu built from one group tests nothing.
LIBRARY = rows(
    {"name": "alenvers", "bank": 30, "program": 0, "author": "G.Bonneau",
     "tags": ["CL", "AN"], "favourite": True},
    {"name": "vintage wide bass", "bank": 30, "program": 1,
     "author": "S.Gulluni", "tags": ["BA", "AN", "WA"]},
    {"name": "tape melody", "bank": 33, "program": 84, "tags": ["CL", "WA"]},
    # NO ADDRESS. Learned from a dump — we know it exists and what its macros
    # are, and not where it lives, so it cannot be recalled.
    {"name": "saxalam", "bank": None, "program": None, "tags": ["BA"]},
)


def build(library=LIBRARY) -> Library:
    model = Library()
    model.set_rows(library)
    return model


def role_of(model, name: bytes) -> int:
    """The role number QML would resolve `name` to.

    `bytes(value)` IS LOAD-BEARING. `roleNames()` hands back `QByteArray`
    values, and a `QByteArray` compares equal to the matching `bytes` while
    HASHING differently — so a dict keyed on the raw values looks correct and
    raises `KeyError` on every lookup.
    """
    return {bytes(value): role for role, value in model.roleNames().items()}[name]


def names(model) -> list[str]:
    role = role_of(model, b"name")
    return [model.data(model.index(row, 0), role)
            for row in range(model.rowCount(QModelIndex()))]


def emissions(signal) -> list:
    seen: list = []
    signal.connect(lambda *args: seen.append(args))
    return seen


################################################################################
# It is a model, and the rows come from outside it
################################################################################

def test_an_empty_library_is_a_model_with_no_rows_and_not_an_error():
    """A store that will not open must never stop the panel working — the
    browser is simply empty until it does. Loud in the log, and nothing here."""
    model = Library()
    assert model.rowCount(QModelIndex()) == 0
    assert model.totalCount == 0


def test_every_row_the_delegate_reads_is_a_role():
    """A role left out is a field the delegate cannot ask for. Asserted as a
    SET so a new role fails this rather than being quietly unused."""
    model = build()
    assert {bytes(v) for v in model.roleNames().values()} == {
        b"bank", b"program", b"name", b"author", b"tags", b"category",
        b"attributes", b"favourite", b"placed", b"current",
        b"isSetting", b"settingId", b"settingName"}


def test_the_whole_library_is_there_before_anything_is_filtered():
    assert names(build()) == ["alenvers", "vintage wide bass", "tape melody",
                              "saxalam"]


def test_a_preset_with_no_slot_says_so_rather_than_guessing_one():
    """`placed` is what the delegate greys out. A dump reports what is loaded
    and never where it came from, so an addressless row is a real preset we
    cannot recall — and -1 rather than 0, which is a real slot."""
    model = build()
    placed = role_of(model, b"placed")
    bank = role_of(model, b"bank")
    last = model.index(3, 0)
    assert model.data(last, placed) is False
    assert model.data(last, bank) == -1


################################################################################
# Searching and filtering — one reset, over a list already in memory
################################################################################

def test_searching_narrows_by_name_and_ignores_case():
    model = build()
    model.setSearch("BASS")
    assert names(model) == ["vintage wide bass"]


def test_a_search_that_matches_nothing_is_an_empty_model_not_the_whole_library():
    model = build()
    model.setSearch("zzzz")
    assert names(model) == []
    # ...and the total is still the whole library, because that is what the
    # browser's "N of M" line reads.
    assert model.totalCount == 4


def test_typing_and_deleting_go_through_one_setter():
    model = build()
    model.appendSearch("b")
    model.appendSearch("a")
    assert model.search == "ba"
    model.backspace()
    assert model.search == "b"


def test_the_search_is_bounded():
    """A touch keyboard can be held down. Twenty-four characters is longer than
    any name in the library and the box has a width."""
    model = build()
    for _ in range(40):
        model.appendSearch("x")
    assert len(model.search) == 24


def test_a_filter_is_a_tag_every_shown_preset_must_have():
    model = build()
    model.toggleFilter("AN")
    assert names(model) == ["alenvers", "vintage wide bass"]


def test_two_filters_are_AND_and_not_OR():
    """Narrowing is what the chips are for. OR would make each extra tap show
    MORE, which is the opposite of what a filter looks like it does."""
    model = build()
    model.toggleFilter("AN")
    model.toggleFilter("WA")
    assert names(model) == ["vintage wide bass"]


def test_tapping_a_live_filter_takes_it_off_again():
    model = build()
    model.toggleFilter("AN")
    model.toggleFilter("AN")
    assert len(names(model)) == 4
    assert model.activeFilters == []


def test_clearing_a_group_drops_every_filter_in_it_in_one_go():
    """One reset, not one per code. The alternative re-filters and re-lays-out
    a several-hundred-row list two or three times for a single tap."""
    model = build()
    model.toggleFilter("AN")
    model.toggleFilter("WA")
    model.toggleFilter("CL")
    said = emissions(model.browseChanged)
    model.clearFilterGroup("Character")
    assert model.activeFilters == ["CL"]
    assert len(said) == 1


def test_a_group_is_looked_up_rather_than_taken_from_the_menu():
    """`GROUP_OF` decides, so a code that has since left a group's list cannot
    be cleared by naming its group."""
    model = build()
    model.toggleFilter("CL")
    model.clearFilterGroup("Character")
    assert model.activeFilters == ["CL"], "a Category was cleared as a Character"


def test_clearing_the_browse_drops_the_search_and_the_filters_together():
    model = build()
    model.setSearch("a")
    model.toggleFilter("AN")
    model.clearBrowse()
    assert (model.search, model.activeFilters) == ("", [])
    assert len(names(model)) == 4


def test_clearing_a_browse_that_is_already_clear_says_nothing():
    model = build()
    said = emissions(model.browseChanged)
    model.clearBrowse()
    assert said == []


################################################################################
# The filter menus — only codes some preset actually has
################################################################################

def test_the_menus_offer_only_what_this_library_contains():
    """Offering all 93 would mean most chips match nothing, and on a touch
    panel a control that cannot do anything is worse than no control."""
    model = build()
    offered = {code["code"] for group in model.filterGroups
               for code in group["codes"]}
    assert offered == {"CL", "BA", "AN", "WA"}


def test_a_group_with_nothing_in_it_is_not_offered_at_all():
    model = build(rows({"name": "one", "tags": ["CL"]}))
    assert [group["group"] for group in model.filterGroups] == ["Category"]


def test_the_menus_are_the_browsers_own_groups_and_not_all_five():
    """Matrix and Setting describe construction. A filter set from one would
    have no menu in the browser to display it or take it off again."""
    model = build()
    assert all(group["group"] in preset_tags.FILTER_GROUPS
               for group in model.filterGroups)


################################################################################
# Favourites — the one field the device has no copy of
################################################################################

def test_the_favourites_toggle_narrows_to_the_starred():
    model = build()
    model.toggleFavouritesOnly()
    assert names(model) == ["alenvers"]


def test_the_star_is_a_REQUEST_because_the_model_cannot_write():
    """It goes to the engine, which owns the store and publishes
    `LibraryChanged` — that is what re-reads. A model that wrote to a database
    would need one standing behind it in every test in this file."""
    model = build()
    asked = emissions(model.favouriteRequested)
    model.toggleFavourite(30, 1)
    assert asked == [(30, 1, True)], "the star should be asked for, and inverted"


def test_starring_a_slot_that_is_not_in_the_library_asks_for_nothing():
    model = build()
    asked = emissions(model.favouriteRequested)
    model.toggleFavourite(99, 99)
    assert asked == []


def test_the_favourite_count_is_of_the_WHOLE_library_not_the_filtered_view():
    """It is the number beside the star toggle — "show me my 12" — so filtering
    down to nothing must not report that you have no favourites."""
    model = build()
    model.setSearch("zzzz")
    assert model.favouriteCount == 1


def test_starring_a_preset_DOES_NOT_reset_the_model():
    """The engine republishes the WHOLE library on a star toggle —
    `set_rows()` again, same as any other `LibraryChanged` — and a reset
    there used to drop the browser's scroll position on every single star
    tap, the same trap `set_current()`'s own comment already names for a
    preset change. The rows have not moved, only one's own `favourite`
    role — a `dataChanged`, never a `modelReset`."""
    model = build()
    resets = emissions(model.modelReset)
    changed = emissions(model.dataChanged)

    starred = rows(
        {"name": "alenvers", "bank": 30, "program": 0,
         "author": "G.Bonneau", "tags": ["CL", "AN"], "favourite": True},
        {"name": "vintage wide bass", "bank": 30, "program": 1,
         "author": "S.Gulluni", "tags": ["BA", "AN", "WA"], "favourite": True},
        {"name": "tape melody", "bank": 33, "program": 84,
         "tags": ["CL", "WA"]},
        {"name": "saxalam", "bank": None, "program": None, "tags": ["BA"]},
    )
    model.set_rows(starred)

    assert resets == []
    assert len(changed) == 1
    role = role_of(model, b"favourite")
    assert model.data(model.index(1, 0), role) is True


def test_favouriting_OUT_OF_A_FILTERED_view_still_resets():
    """The opposite case: `favouritesOnly` is on, and unstarring the one
    starred preset removes it from what is shown — the rows themselves
    move, so this is exactly the reset the fast path must still take."""
    model = build()
    model.toggleFavouritesOnly()
    resets = emissions(model.modelReset)

    unstarred = rows(
        {"name": "alenvers", "bank": 30, "program": 0,
         "author": "G.Bonneau", "tags": ["CL", "AN"], "favourite": False},
        {"name": "vintage wide bass", "bank": 30, "program": 1,
         "author": "S.Gulluni", "tags": ["BA", "AN", "WA"]},
        {"name": "tape melody", "bank": 33, "program": 84,
         "tags": ["CL", "WA"]},
        {"name": "saxalam", "bank": None, "program": None, "tags": ["BA"]},
    )
    model.set_rows(unstarred)

    assert len(resets) == 1
    assert names(model) == []


################################################################################
# Choosing one
################################################################################

def test_choosing_a_preset_asks_for_a_recall():
    model = build()
    asked = emissions(model.recallRequested)
    model.selectPreset(33, 84)
    assert asked == [(33, 84)]


def test_a_preset_with_no_slot_cannot_be_chosen():
    """There is nowhere to recall it FROM. The delegate greys it, and this is
    the second line of defence — a tap that reached here would otherwise ask
    the engine to recall bank -1."""
    model = build()
    asked = emissions(model.recallRequested)
    model.selectPreset(-1, -1)
    assert asked == []


def test_the_loaded_preset_is_marked_and_only_that_one():
    """Matched by NAME, because that is all a dump gives. `current` is what the
    delegate highlights."""
    model = build()
    model.set_current("tape melody")
    current = role_of(model, b"current")
    marked = [model.data(model.index(row, 0), current)
              for row in range(model.rowCount(QModelIndex()))]
    assert marked == [False, False, True, False]


def test_the_mark_ignores_case_and_surrounding_space():
    """A dump's name arrives padded — `preset ' '` is a real log line."""
    model = build()
    model.set_current("  Tape Melody  ")
    current = role_of(model, b"current")
    assert model.data(model.index(2, 0), current) is True


################################################################################
# Arriving from a tag
################################################################################

def test_a_tag_REPLACES_the_browse_rather_than_adding_to_it():
    """A tap on "Strings" that landed in a browser still narrowed by whatever
    was last set can show an empty list, which reads as "there are no
    strings"."""
    model = build()
    model.setSearch("zzz")
    model.toggleFilter("CL")
    model.toggleFavouritesOnly()
    model.showFilteredBy("AN")
    assert model.search == ""
    assert model.activeFilters == ["AN"]
    assert model.favouritesOnly is False


def test_arriving_from_a_tag_asks_for_the_browser():
    model = build()
    asked = emissions(model.browseRequested)
    model.showFilteredBy("AN")
    assert len(asked) == 1


def test_a_tag_with_no_menu_is_REFUSED_and_moves_nothing():
    """Matrix and Setting codes are shown on the patch detail and nowhere else,
    so a filter set from one could not be seen or taken off again — a tap that
    leads somewhere you cannot leave."""
    model = build()
    asked = emissions(model.browseRequested)
    model.toggleFilter("CL")
    model.showFilteredBy("AD")        # a Matrix code
    assert asked == []
    assert model.activeFilters == ["CL"], "a refused tag changed the browse"


################################################################################
# The counts the browser reports
################################################################################

def test_the_counts_describe_the_library_and_the_scan():
    """`unscanned` and `empty` are CARRIED, not derived. `store.unscanned_slots`
    already answers the first exactly, off an index, and a second definition of
    one fact is a second thing to get wrong — the arithmetic version would
    disagree the moment a slot was both placed and later recorded empty."""
    model = Library()
    model.set_rows(LIBRARY)
    model.set_slots(unscanned=606, empty=31)
    assert model.totalCount == 4
    assert model.emptyCount == 31
    assert model.unscannedCount == 606


################################################################################
# What Qt is actually told
################################################################################

def test_a_filter_change_is_ONE_reset_and_not_a_row_at_a_time():
    """`beginResetModel`/`endResetModel` over an in-memory list. Removing rows
    one by one would emit hundreds of signals for one tap."""
    model = build()
    resets = emissions(model.modelAboutToBeReset)
    model.toggleFilter("AN")
    assert len(resets) == 1


def test_rebuilding_from_the_store_keeps_the_browse_state():
    """A star toggled mid-browse republishes the library. Losing the search
    text there would clear the box under somebody's finger."""
    model = build()
    model.setSearch("bass")
    model.toggleFilter("AN")
    model.set_rows(LIBRARY)
    assert model.search == "bass"
    assert model.activeFilters == ["AN"]
    assert names(model) == ["vintage wide bass"]


################################################################################
# The tracked export, driven rather than described
#
# `library-synthetic.json` stands in for the tracked export the library was
# once committed as (`preset_database.json`, vendor data, out of the tree
# 2026-09-28 — git history), generated to the same shape: 670 rows, 609 placed,
# 61 addressless twins, five of them disagreeing. Until 2026-08-02 nothing
# opened the real one. That is the shape this project keeps finding:
# four committed captures sat unread while every test built its fixtures from
# the belief they disprove. So this reads the real file.
################################################################################

def test_the_tracked_export_still_carries_its_61_addressless_duplicates():
    """A FACT ABOUT THE COMMITTED FILE, asserted so a change to it is noticed.

    61 of the 670 rows have no bank or program — learned from a dump, never
    placed by a scan — and each one's name also appears on a placed row. That is
    what v1's `_upsert` re-inserted on every restore, from the very file that
    exists to protect the data.
    """
    import json
    from pathlib import Path

    export = Path(__file__).resolve().parent / "fixtures" / "library-synthetic.json"
    if not export.exists():
        pytest.skip("no tracked export in this tree")
    entries = json.loads(export.read_text())["presets"]
    addressless = [row for row in entries if row.get("bank") is None]
    seen: dict[str, int] = {}
    for row in entries:
        key = (row.get("name") or "").strip().lower()
        seen[key] = seen.get(key, 0) + 1
    doubled = [name for name, count in seen.items() if count > 1]

    assert len(entries) == 670
    assert len(addressless) == 61
    assert len(doubled) == 61, (
        "every addressless row should share its name with a placed one; if this "
        "moved, --compare surface --page presets will differ by a new amount")


def test_v2_refuses_the_duplicates_v1_restores(tmp_path):
    """THE 590 PIXELS `--compare surface --page presets` STILL REPORTS, and the
    reason the gate for the browser is not zero.

    v1 shows `670 / 670` and v2 shows `609 / 609` off the same file, and v2 is
    the right one: `record()` matches by name when there is no slot, and a
    partial unique index on `lower(name) WHERE bank IS NULL` means the database
    itself will not hold the second copy. v1 addresses a row by slot and only by
    slot, so an addressless entry matches nothing and is inserted again — 61
    duplicate rows per restore, piling up greyed at the bottom of the browser
    with both copies highlit at once.

    Driven against the committed export rather than a constructed one, because
    a constructed fixture can only ever be as true as the belief that built it.
    """
    from pathlib import Path

    from osmose.store.presets import PresetDatabase

    export = Path(__file__).resolve().parent / "fixtures" / "library-synthetic.json"
    if not export.exists():
        pytest.skip("no tracked export in this tree")

    store = PresetDatabase("sqlite:///:memory:")
    store.import_json(export)
    rows = store.ordered()
    assert len(rows) == 609, "v2 should collapse each addressless duplicate"

    # ...and it stays 609 however many times it is restored. That is the half
    # v1 got wrong: the count grew by 61 EVERY TIME.
    store.import_json(export)
    store.import_json(export)
    assert len(store.ordered()) == 609


def test_no_placed_row_in_the_export_is_an_announcement_only_stub():
    """THE FINGERPRINT, asserted rather than remembered.

    A preset load is TWO bursts, and the ~20-message announcement carries a
    TRUNCATED `s_ConText` holding the tags and neither the six macro labels nor
    the author. A row learned from one of those has tags and nothing else, and
    the whole surface treats it as a hit: the seed marks `values` SUPPLIED and
    therefore NOT stale while painting nothing.

    Two placed rows were exactly that — `op2bell` (32:78) and `opead` (32:79) —
    and both were repaired offline from Haken's own factory archives by
    `scripts/repair_from_archives.py`. This fails if a third appears.

    NOTE THE SCOPE: placed rows only. 53 of the 61 addressless rows are stubs
    too, by construction — they were learned from a front-panel change and
    never placed — and `record()` matches them onto the placed row by name, so
    what they lack costs nothing. What they HOLD is a different question; see
    the test below.
    """
    import json
    from pathlib import Path

    export = Path(__file__).resolve().parent / "fixtures" / "library-synthetic.json"
    if not export.exists():
        pytest.skip("no tracked export in this tree")
    entries = json.loads(export.read_text())["presets"]

    stubs = [f"{row['bank']}:{row['program']} {row['name']!r}"
             for row in entries
             if row.get("bank") is not None and row.get("tags")
             and not row.get("author") and not any(row.get("macros") or ())]
    assert stubs == [], (
        "announcement-only rows in the tracked export. Haken's factory "
        "archives can repair any of these offline: "
        "python3 scripts/repair_from_archives.py")


def test_no_stored_author_carries_the_wires_underscore_escaping():
    """`C.Duquesne_E.Eagan` is the wire's encoding, not the credit.

    The control text is space-separated, so a space would end the `A=` field.
    `parse_author` has undone it since a9c790d, so every row written since is
    clean; fifteen predated it and were stored raw. That is DATA and not a
    parser bug — proven, because Haken's own archives put through the current
    parser give the spaced form for all fifteen — so it was cleaned in the file
    rather than papered over at each display site.
    """
    import json
    from pathlib import Path

    export = Path(__file__).resolve().parent / "fixtures" / "library-synthetic.json"
    if not export.exists():
        pytest.skip("no tracked export in this tree")
    entries = json.loads(export.read_text())["presets"]

    escaped = sorted({row["author"] for row in entries
                      if "_" in (row.get("author") or "")})
    assert escaped == [], "underscored credits are back in the tracked export"


def _tracked_export():
    """The tracked JSON export's preset rows, or a skip. READ-ONLY input."""
    import json
    from pathlib import Path

    export = Path(__file__).resolve().parent / "fixtures" / "library-synthetic.json"
    if not export.exists():
        pytest.skip("no tracked export in this tree")
    return export, json.loads(export.read_text())["presets"]


def test_an_addressless_export_row_ENRICHES_the_placed_one_and_cannot_shorten_it():
    """THE 61 ARE NOT DEAD WEIGHT, and reading them as such used to lose tags.

    BEHAVIOUR CHANGED DELIBERATELY, 2026-08-02. This test was
    `..._WRITES_ONTO_the_placed_one_on_restore` and asserted the damage: four
    placed rows lost tag codes on every restore, from the very file that exists
    to protect the data. It was written to state the mechanism so that a change
    to it would be a decision rather than an accident, and this is that
    decision.

    THE MECHANISM IS UNCHANGED. `record()` rule 2 still matches an addressless
    observation by NAME, placed rows first; the export still lists placed rows
    first, so the addressless copy still lands SECOND. What changed is what it
    is allowed to say when it gets there. `_apply` now asks a second question —
    `Observation.truncated_text` — and 53 of the 61 answer yes: they were
    learned from a ~20-message announcement whose `s_ConText` stops after the
    tags, so they hold a tag list and neither an author nor one macro label.

    A FRAGMENT MAY FILL A GAP AND MAY NOT CONTRADICT. So:

      - `dubby reeds` keeps OG and CN, `kinell` and `mafrila` keep OG, `synky`
        keeps A — four rows, five codes, every restore.
      - `bitcrush keys` still GAINS `KY LF NO` onto a row that had none, which
        is the enriching half and is why the rule is not "a fragment writes
        nothing".

    THE ASYMMETRY IS THE DECISION. Three of the four shortened lists are the
    placed row's own list with the tail cut off, which is what a truncated
    transmission looks like; `synky` drops a middle character and is a
    disagreement of a different kind (CLAUDE.md records both reads). Neither
    is an omission — the `C=` line is transmitted complete, so a shorter one is
    a different claim rather than a partial one, and the fuller read is the one
    with a whole control text behind it.
    """
    from osmose.store.presets import PresetDatabase

    export, entries = _tracked_export()

    placed = {r["name"]: r for r in entries if r.get("bank") is not None}
    shadowed = {r["name"] for r in entries if r.get("bank") is None
                and r.get("tags") and r["tags"] != placed[r["name"]]["tags"]}
    lib = synthetic.library()
    assert shadowed == set(lib["disagreeing"]), "the export's five disagreements moved"

    store = PresetDatabase("sqlite:///:memory:")
    store.import_json(export)
    by_name = {row.name: row for row in store.ordered()}

    # The four the fragment used to shorten. Each keeps the placed row's
    # list, and every code the fragment left out is still on it.
    twins = {r["name"]: r for r in entries if r.get("bank") is None}
    for name in lib["shortened"] + [lib["middle"]]:
        assert by_name[name].tags == placed[name]["tags"], name
        left_out = set(placed[name]["tags"]) - set(twins[name]["tags"])
        assert left_out and left_out <= set(by_name[name].tags), name

    # ...and the one it legitimately filled.
    assert placed[lib["fill"]]["tags"] == []
    assert by_name[lib["fill"]].tags == lib["fill_tags"]


def test_THREE_restores_of_the_tracked_export_lose_no_tag_code_anywhere():
    """THE FILE THAT EXISTS TO PROTECT THE DATA MUST NOT COST ANY OF IT.

    The whole export, restored three times into one store, compared against
    every PLACED row of the file it came from — not against the addressless
    twin, and not by name alone. 61 of the 670 names occur twice, so a
    name-keyed comparison here is a comparison against the wrong 670 rows;
    that is the mistake `docs/HAKEN_ARCHIVE_CORPUS.md` §2 made and it grew a
    story to explain the artefact.

    THREE RATHER THAN ONE because degradation of this shape compounds: the
    fault this replaced took two codes off `dubby reeds` on the first restore
    and the row that came back was then itself the input to the second. A
    single round trip can be clean while a repeated one bleeds.
    """
    from osmose.store.presets import PresetDatabase

    export, entries = _tracked_export()
    placed = [r for r in entries if r.get("bank") is not None]
    assert len(placed) == 609 and len(entries) == 670

    store = PresetDatabase("sqlite:///:memory:")
    for _ in range(3):
        store.import_json(export)

    held = {(r.bank, r.program): r for r in store.ordered() if r.placed}
    assert len(store.ordered()) == 609, "the addressless rows collapsed"

    lost = {}
    for row in placed:
        got = held.get((row["bank"], row["program"]))
        assert got is not None, f"{row['name']} lost its slot"
        missing = [c for c in (row.get("tags") or ()) if c not in got.tags]
        if missing:
            lost[f"{row['bank']}:{row['program']} {row['name']}"] = missing
    assert lost == {}, "tag codes destroyed by restoring the backup"

    # The author and the six macro labels travel in the same field and are
    # protected by the same rule, so they are asserted here rather than in a
    # test of their own that could be deleted separately.
    for row in placed:
        got = held[(row["bank"], row["program"])]
        assert got.author == (row.get("author") or ""), row["name"]
        stated = [m for m in (row.get("macros") or ()) if m]
        assert [m for m in got.macros if m] == stated, row["name"]


################################################################################
# The four codes Haken never defined
################################################################################

def test_the_extension_codes_are_vendor_vocabulary_not_corruption():
    """`OG`, `TO`, `SC` and `BF` looked like decode faults and are not.

    None of the four is in CatsColl.txt or in SSL_Cat1_Cat91, so for as long as
    this project has had a tag table they have rendered under "Unrecognised",
    beside a genuinely corrupt `FG.Bonneau`. All four are in Haken's own
    shipped Osmose factory presets — 13, 9, 2 and 1 of the 529 archives — so
    they are an Expressive E extension the vendor's tables were never updated
    for. `check_tags_against_vendor.py --corpus` is the evidence and needs no
    instrument; this pins the conclusion for a tree with no `ref/` in it.

    What they MEAN is still unknown, so the name is the code and the group
    claims nothing beyond where they came from.
    """
    assert set(preset_tags.GROUPS["Extension"]) == {
        ("BF", "BF"), ("OG", "OG"), ("SC", "SC"), ("TO", "TO")}
    for code in ("BF", "OG", "SC", "TO"):
        assert preset_tags.GROUP_OF[code] == "Extension"
        assert preset_tags.expand(code) == code


def test_extension_codes_are_shown_and_not_filterable():
    """Shown on the patch detail, offered by no browser menu.

    The same rule as Matrix and Setting, for the same reason: `showFilteredBy`
    refuses a code whose group has no menu, so a filter set from one could
    never be seen or taken off again.
    """
    assert "Extension" in preset_tags.DETAIL_GROUPS
    assert "Extension" not in preset_tags.FILTER_GROUPS
    shown = preset_tags.grouped(["CL", "PA", "OG"])
    assert [g["group"] for g in shown] == ["Category", "Type", "Extension"]
    assert [g["filterable"] for g in shown] == [True, True, False]


def test_the_two_single_character_codes_are_STILL_unrecognised():
    """`N` on `mascade` and `A` on `synky`, and the corpus cannot speak for them.

    Both presets are among the 81 library rows the 529-file factory set does
    NOT contain, so their absence from it is silence rather than a verdict —
    the same discipline the corpus document applies to a missing poke. They
    stay in the unknown bucket, drawn rather than dropped.
    """
    shown = preset_tags.grouped(["CL", "KY", "A", "AN"])
    assert shown[-1]["group"] == "Unrecognised"
    assert shown[-1]["tags"] == [{"code": "A", "name": "A"}]


################################################################################
# Saved settings, listed after their preset
################################################################################

@dataclass
class FakeSetting:
    """`store.SettingRow`, as far as the browser is concerned."""

    id: int
    bank: int
    program: int
    name: str
    state: dict = field(default_factory=dict)
    updated_at: str = ""


#: alenvers has two, tape melody one. Slot order, then name — the order
#: `all_settings()` answers in.
SETTINGS = [
    FakeSetting(1, 30, 0, "bright"),
    FakeSetting(2, 30, 0, "warm"),
    FakeSetting(3, 33, 84, "live"),
]


def with_settings(settings=SETTINGS) -> Library:
    model = build()
    model.setSettings(settings)
    return model


def labels(model) -> list[str]:
    """What the browser would list: a preset by name, a setting as `> name`."""
    out = []
    is_setting = role_of(model, b"isSetting")
    setting_name = role_of(model, b"settingName")
    name = role_of(model, b"name")
    for row in range(model.rowCount(QModelIndex())):
        index = model.index(row, 0)
        if model.data(index, is_setting):
            out.append("> " + model.data(index, setting_name))
        else:
            out.append(model.data(index, name))
    return out


def test_a_preset_row_is_not_a_setting():
    model = with_settings()
    index = model.index(0, 0)
    assert model.data(index, role_of(model, b"isSetting")) is False
    assert model.data(index, role_of(model, b"settingId")) == -1
    assert model.data(index, role_of(model, b"settingName")) == ""


def test_settings_follow_their_preset():
    model = with_settings()
    assert labels(model) == ["alenvers", "> bright", "> warm",
                             "vintage wide bass", "tape melody", "> live",
                             "saxalam"]
    bright = model.index(1, 0)
    assert model.data(bright, role_of(model, b"isSetting")) is True
    assert model.data(bright, role_of(model, b"settingId")) == 1
    # It is drawn under its preset, so it carries the preset's address and
    # name for the delegate, and is not itself the loaded row.
    assert model.data(bright, role_of(model, b"name")) == "alenvers"
    assert model.data(bright, role_of(model, b"bank")) == 30
    assert model.data(bright, role_of(model, b"program")) == 0
    assert model.data(bright, role_of(model, b"current")) is False


def test_a_hidden_preset_hides_its_settings():
    model = with_settings()
    model.toggleFilter("BA")
    assert labels(model) == ["vintage wide bass", "saxalam"]
    model.clearBrowse()
    model.toggleFilter("CL")
    assert labels(model) == ["alenvers", "> bright", "> warm",
                             "tape melody", "> live"]


def test_a_setting_whose_preset_row_is_gone_is_simply_not_shown():
    model = with_settings([FakeSetting(9, 31, 5, "orphan")])
    assert labels(model) == ["alenvers", "vintage wide bass", "tape melody",
                             "saxalam"]


def test_search_matches_a_setting_name_and_keeps_its_preset():
    model = with_settings()
    model.setSearch("WARM")
    assert labels(model) == ["alenvers", "> warm"]


def test_search_matching_a_preset_name_shows_all_its_settings():
    model = with_settings()
    model.setSearch("alen")
    assert labels(model) == ["alenvers", "> bright", "> warm"]


def test_favourites_only_keeps_starred_presets_settings():
    model = with_settings()
    model.toggleFavouritesOnly()
    assert labels(model) == ["alenvers", "> bright", "> warm"]


def test_the_loaded_preset_row_stays_the_current_one():
    model = with_settings()
    model.set_current("alenvers")
    assert model.currentIndex == 0
    model.set_current("tape melody")
    # alenvers' two settings sit between: the index is of the shown list.
    assert model.currentIndex == 4
    assert model.rowCount(QModelIndex()) == 7


def test_tapping_a_setting_emits_its_id():
    model = with_settings()
    seen = emissions(model.settingRecallRequested)
    model.selectSetting(2)
    assert seen == [(2,)]


def test_tapping_a_setting_that_is_not_listed_asks_for_nothing():
    model = with_settings()
    seen = emissions(model.settingRecallRequested)
    model.selectSetting(99)
    model.selectSetting(-1)
    assert seen == []


def test_rename_and_delete_are_requests_the_model_cannot_carry_out():
    model = with_settings()
    renames = emissions(model.settingRenameRequested)
    deletes = emissions(model.settingDeleteRequested)
    model.renameSetting(1, "brighter")
    model.deleteSetting(3)
    model.renameSetting(99, "nope")
    model.deleteSetting(99)
    assert renames == [(1, "brighter")]
    assert deletes == [(3,)]


def test_new_settings_do_not_reset_a_model_that_kept_its_shape():
    """Rows with the same membership and order take the role-update path, as a
    star toggle does — so a rename does not drop the browser's scroll."""
    model = with_settings()
    resets = emissions(model.modelReset)
    changed = emissions(model.dataChanged)
    model.setSettings([FakeSetting(1, 30, 0, "brighter"), SETTINGS[1],
                       SETTINGS[2]])
    assert resets == []
    assert len(changed) == 1
    index = model.index(1, 0)
    assert model.data(index, role_of(model, b"settingName")) == "brighter"
    # ...and the signal names the new roles, or a delegate never re-reads them.
    announced = set(changed[0][2])
    assert {role_of(model, b"isSetting"), role_of(model, b"settingId"),
            role_of(model, b"settingName")} <= announced


def test_adding_a_setting_resets_because_the_shape_moved():
    model = build()
    resets = emissions(model.modelReset)
    model.setSettings(SETTINGS)
    assert len(resets) == 1
    assert model.rowCount(QModelIndex()) == 7


def test_settings_survive_a_new_library():
    model = with_settings()
    model.set_rows(LIBRARY)
    assert labels(model)[:3] == ["alenvers", "> bright", "> warm"]


def test_the_counts_of_the_library_are_of_presets_only():
    model = with_settings()
    assert model.totalCount == 4
    assert model.favouriteCount == 1


def test_the_suggested_setting_name_is_the_lowest_number_this_slot_leaves_free():
    """The SAVE modal's prefill. Per SLOT, and matched without regard to
    case as the store's uniqueness is — "Setting 1" takes 1."""
    from osmose.store.presets import SettingRow
    library = Library()
    assert library.suggestSettingName(30, 1) == "setting 1"

    def row(sid, program, name):
        return SettingRow(id=sid, bank=30, program=program, name=name,
                          state={}, updated_at="")
    library.setSettings([row(1, 1, "Setting 1"), row(2, 1, "setting 3"),
                         row(3, 2, "setting 2")])
    assert library.suggestSettingName(30, 1) == "setting 2"
    assert library.suggestSettingName(30, 2) == "setting 1"


def test_the_shown_count_is_of_presets_not_of_cells():
    """The browser's `shown / total` is presets against presets; a saved
    setting's cell is in the grid and not in either number."""
    from osmose.store.presets import SettingRow
    library = build()
    before = library.shownPresetCount
    assert before == library.rowCount()
    placed = next(r for r in LIBRARY if r.placed)
    library.setSettings([SettingRow(id=1, bank=placed.bank,
                                    program=placed.program, name="verse",
                                    state={}, updated_at="")])
    assert library.rowCount() == before + 1
    assert library.shownPresetCount == before
