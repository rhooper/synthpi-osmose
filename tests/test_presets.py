################################################################################
# test_presets.py — the preset database and the pedal/slider mapping.
#
# Most of these are regression guards. This data costs 30-40 minutes of audible
# scanning to rebuild and it has been destroyed twice; the ones that look
# paranoid were written after a loss.
#
# ONE WRITE PATH. Everything here goes through `record(Observation)`. v1's put /
# put_empty / observe / observe_and_save are gone, and the `Source` on each
# observation is not decoration — it is what decides whether an empty field may
# blank a full one, so the tests state it deliberately rather than hiding it in
# a helper.
################################################################################

import json
from pathlib import Path

import pytest

from osmose.store.presets import (
    Observation,
    PresetDatabase,
    Source,
    UntrustedDatabase,
)

# Where the package lives, so a subprocess can import it without depending on
# the working directory pytest happened to be started from.
REPO_ROOT = Path(__file__).resolve().parents[1]

from osmose.core.state import macro_driven_by_pedal2  # noqa: E402
from osmose.wire.dump import Dump  # noqa: E402
from tests import synthetic  # noqa: E402

# A URL that imports no driver and therefore always fails to open. Used to
# stand in for a database that is present but unusable.
BROKEN_URL = "postgresql+nosuchdriver://nowhere/db"


@pytest.fixture
def db():
    """A database of its own per test — conftest redirects DB_PATH to tmp."""
    store = PresetDatabase.load()
    store.record(Observation(Source.SCAN, "abyss lands", (30, 0),
                             author="S.Gulluni", tags=("CL",),
                             macros=("a",) * 6, slider_macro=3))
    store.record(Observation(Source.SCAN, "fat model d", (30, 2),
                             author="S.Gulluni"))
    store.record(Observation(Source.SCAN, None, (30, 1)))
    return store


def test_round_trips(db):
    again = PresetDatabase.load()
    assert again.count() == 2
    assert again.get("abyss lands").bank == 30
    assert again.empty == {"30:1"}


def test_empty_slots_are_remembered(db):
    """Without this a re-run retries every gap in every bank forever."""
    assert db.has_slot(30, 1) is True
    assert db.has_slot(30, 3) is False


def test_an_empty_slot_is_not_a_preset(db):
    """Recorded so a scan skips it, but it must never appear in the selector as
    something you can recall."""
    assert "30:1" in db.empty
    assert all(p.program != 1 for p in db.ordered())


def test_recording_a_preset_clears_a_previous_empty(db):
    db.record(Observation(Source.SCAN, "new one", (30, 1)))
    assert "30:1" not in db.empty
    assert db.get("new one").program == 1


def test_ordered_by_bank_then_program(db):
    db.record(Observation(Source.SCAN, "playlist one", (29, 9)))
    assert db.ordered()[0].name == "playlist one"


def test_find_by_name_is_case_insensitive(db):
    assert db.get("  FAT MODEL D ").program == 2
    assert db.get("nonexistent") is None


def test_two_banks_may_hold_the_same_name(db):
    """The factory and expansion banks overlap. Identity is the SLOT now, so
    both survive; under the old name-keyed store one silently replaced the
    other."""
    db.record(Observation(Source.SCAN, "Abyss Lands", (34, 5)))
    placed = {(p.bank, p.program) for p in db.ordered()}
    assert (30, 0) in placed and (34, 5) in placed


def test_rescanning_a_slot_updates_rather_than_duplicates(db):
    before = db.count()
    db.record(Observation(Source.SCAN, "abyss lands", (30, 0), author="new"))
    assert db.count() == before
    assert db.get("abyss lands").author == "new"


def test_unscanned_slots_excludes_everything_already_seen(db):
    remaining = db.unscanned_slots(banks=(30,))
    assert (30, 0) not in remaining      # holds a preset
    assert (30, 1) not in remaining      # known empty
    assert (30, 3) in remaining
    assert len(remaining) == 125


# ── The identity rule, clause by clause ───────────────────────────────────────
# Stated in record()'s docstring and pinned here, because it is the whole of
# what A3 replaced two write paths with.

def test_a_slot_given_means_the_row_is_the_slot(db):
    """Rule 1. The address wins; nothing about the name competes with it."""
    db.record(Observation(Source.SCAN, "renamed on the device", (30, 0)))
    assert db.at(30, 0).name == "renamed on the device"
    assert db.get("abyss lands") is None, "the slot held one preset, not two"
    assert db.count() == 2


def test_no_slot_matches_by_name(db):
    """Rule 2. A dump never says where it came from, so the name is all there
    is, and an addressless observation must enrich the row rather than add one.

    IT USED TO BE CALLED `…_and_prefers_a_placed_row` AND COULD NOT SEE THAT
    HALF. The fixture leaves exactly one row per name, so there was nothing for
    "prefers" to prefer — the assertion held because the only candidate is the
    placed one. `_by_name`'s ordering is asserted below, where the two-row
    state is built.
    """
    db.record(Observation(Source.FRONT_PANEL, "abyss lands", None, author="E.E"))
    entry = db.get("abyss lands")
    assert (entry.bank, entry.program) == (30, 0), "must not lose its address"
    assert entry.author == "E.E"
    assert db.count() == 2, "and must not have made a second row"


def test_a_name_held_BOTH_ways_resolves_to_the_PLACED_row(db):
    """`_by_name`'s `order_by`, against the one state that can tell.

    MEASURED 2026-08-03: `order_by(Preset.bank.is_(None), …)` replaced with
    `order_by(Preset.id)` and NOTHING in the repository failed — 1681 tests.
    The comment on that line calls the ordering load-bearing and `record()`'s
    docstring says why: *"guessing which of two slots a nameless dump came from
    is how one of them gets lost."*

    Constructed, and measured on the mutant:

        rows named 'waterphonie'   [(34, 1, 'placed'), (None, None, 'fp')]
        get(...) real code    ->   bank=34   author='placed'
        get(...) order_by(id) ->   bank=None author='fp'

    The consequence is the 61-duplicate disease from the other end: every
    future front-panel dump would enrich the ADDRESSLESS row for ever and the
    placed one would never learn anything again.

    WRITTEN BEHIND SQLAlchemy'S BACK, for the same reason
    `test_the_database_itself_refuses_a_second_addressless_row` is —
    `record()` will never build this state, because `_merge_addressless`
    destroys it on the way in. That is exactly why no ordinary fixture can
    reach it, and it is the state a database migrated from v1 arrives in.

    THE ADDRESSLESS ROW IS INSERTED FIRST, and that is the whole fixture. Under
    the mutant the fallback ordering is `id`, so a placed row written first
    still comes back first and the test passes against the fault — which is how
    this was nearly written wrong twice. The row order has to be the one that
    makes insertion order the WRONG answer, and it is also the realistic one:
    a front-panel dump teaches the store a name before any scan places it.
    """
    import sqlite3

    path = db.url.removeprefix("sqlite:///")
    connection = sqlite3.connect(path)
    try:
        for bank, program, author in ((None, None, "fp"), (34, 1, "placed")):
            connection.execute(
                "INSERT INTO presets (bank, program, name, author, tags,"
                " macros, favourite) VALUES (?, ?, 'waterphonie', ?,"
                " '[]', '[]', 0)", (bank, program, author))
        connection.commit()
    finally:
        connection.close()

    both = [(row.bank, row.author) for row in db.ordered()
            if row.name == "waterphonie"]
    assert len(both) == 2, (
        f"the two-row state this test is about was not built: {both}. Without "
        f"it the assertion below holds because there is only one candidate.")

    entry = db.get("waterphonie")
    assert (entry.bank, entry.program) == (34, 1), (
        "a name held both placed and addressless resolved to the ADDRESSLESS "
        "row, so every future dump of it would enrich the copy with no address "
        "and the real one would never learn anything again")


def test_a_nameless_dump_with_no_slot_writes_nothing(db):
    """An announcement that carried no name is a statement about no preset.
    Not an error, not an empty slot — an empty slot has an ADDRESS."""
    before = db.count()
    result = db.record(Observation(Source.FRONT_PANEL, None, None))
    assert result.row is None and result.changed is False
    assert db.count() == before


# ── Learning from dumps ───────────────────────────────────────────────────────
# A dump reports the preset that is loaded but NOT where it came from: the only
# ccBankH in a real capture is 126, the edit buffer.

def test_a_dump_enriches_a_known_preset(db):
    db.record(Observation(Source.FRONT_PANEL, "FAT MODEL D", None,
                          macros=("cutoff",) * 6, slider_macro=3))
    entry = db.get("fat model d")
    assert entry.macros == ["cutoff"] * 6
    assert entry.slider_macro == 3
    assert (entry.bank, entry.program) == (30, 2), "must not lose its address"


def test_a_dump_never_overwrites_with_nothing(db):
    db.record(Observation(Source.FRONT_PANEL, "abyss lands", None,
                          author="", tags=(), macros=()))
    assert db.get("abyss lands").author == "S.Gulluni"


def test_a_scan_overwrites_where_a_front_panel_change_enriches(db):
    """THE AUTHORITY RULE, both halves in one test.

    A scan and a recall answer are the device's fresh and COMPLETE account of a
    preset — six macro labels, tags, author, the lot — so an empty field means
    the preset genuinely has nothing there. A front-panel change is partial by
    nature, so an empty field means "I was not told"."""
    db.record(Observation(Source.FRONT_PANEL, "abyss lands", None, author=""))
    assert db.get("abyss lands").author == "S.Gulluni", "enriched, not blanked"

    db.record(Observation(Source.SCAN, "abyss lands", (30, 0), author=""))
    assert db.get("abyss lands").author == "", "a scan says what is really there"
    assert db.get("abyss lands").tags == []


def test_a_recall_answer_carries_the_same_authority_as_a_scan(db):
    db.record(Observation(Source.RECALL_ANSWER, "abyss lands", (30, 0), tags=()))
    assert db.get("abyss lands").tags == []


# ── ...and the OTHER half: how much did this statement contain? ───────────────
# `Source` answers how much authority the SPEAKER has. It cannot answer how much
# a particular statement held, and the two come apart in both directions. See
# `Observation.truncated_text`.

def test_a_TRUNCATED_control_text_is_recognised_by_what_it_HOLDS():
    """Tags, and neither an author nor one macro label. Nothing else is.

    The three facets are one field on the wire — `s_ConText`, macro labels then
    tags then author — and the announcement's copy of it stops after the tags.
    A truncation BEFORE the tags carries nothing and cannot contradict anybody,
    which is why an observation holding no tags at all is whole: there is
    nothing there for a fuller reading to disagree with.
    """
    fragment = Observation(Source.RECALL_ANSWER, "alenvers", None,
                           tags=("CL", "PA", "FM", "LP", "SE"))
    assert fragment.truncated_text is True

    assert Observation(Source.SCAN, "x", (30, 0)).truncated_text is False
    assert Observation(Source.SCAN, "x", (30, 0), author="E.E",
                       tags=("CL",)).truncated_text is False
    assert Observation(Source.SCAN, "x", (30, 0), macros=("timbre",) + ("",) * 5,
                       tags=("CL",)).truncated_text is False
    # An empty-slot statement carries no text at all, so it is never a fragment
    # and always blanks — which is what stops a resumed scan retrying gaps.
    assert Observation(Source.SCAN, None, (30, 1)).truncated_text is False


def test_a_FRAGMENT_may_not_shorten_a_tag_list_however_it_arrived(db):
    """The four export rows, in miniature, at every source there is.

    The fixture's `abyss lands` holds `CL` with an author and six macro labels
    behind it. A statement carrying `CL` and a second code would be enrichment
    and is not what an announcement does: it carries the same line cut short.
    """
    for source, slot in ((Source.IMPORT, None),
                         (Source.FRONT_PANEL, None),
                         (Source.SCAN, (30, 0)),
                         (Source.RECALL_ANSWER, (30, 0))):
        db.record(Observation(source, "abyss lands", slot, tags=("XX",)))
        entry = db.get("abyss lands")
        assert entry.tags == ["CL"], f"{source.value} shortened the tag list"
        assert entry.author == "S.Gulluni", f"{source.value} blanked the author"
        assert entry.macros == ["a"] * 6, f"{source.value} blanked the labels"


def test_a_FRAGMENT_still_FILLS_a_tag_list_that_is_empty(db):
    """`bitcrush keys`, in miniature. The rule is not "a fragment writes nothing".

    A tag list this row does not have is the only account of it there is. The
    asymmetry with the test above is the decision: filling is enrichment,
    shortening is contradiction, and only one of them throws data away.
    """
    db.record(Observation(Source.SCAN, "bitcrush keys", (30, 4),
                          macros=("filter",) + ("",) * 5))
    assert db.get("bitcrush keys").tags == []

    db.record(Observation(Source.FRONT_PANEL, "bitcrush keys", None,
                          tags=("KY", "LF", "NO")))
    assert db.get("bitcrush keys").tags == ["KY", "LF", "NO"]


def test_a_WHOLE_text_at_an_overwriting_source_still_shortens(db):
    """The rule is completeness, NOT "tags are write-once".

    A preset really can be re-saved on the instrument with fewer tags, and the
    configuration that reports it is the authority. Nothing here should make
    the library unable to follow the device downwards.
    """
    db.record(Observation(Source.SCAN, "abyss lands", (30, 0), author="S.Gulluni",
                          tags=(), macros=("a",) * 6))
    assert db.get("abyss lands").tags == []


def test_a_COLLIDED_burst_carries_full_authority_and_HALF_a_text(db):
    """WHY THE RULE IS COMPLETENESS AND NOT THE SOURCE, off a real capture.

    `poll-recall-collision` holds an 810-message dump: the announcement
    and the configuration landed in ONE collection, so it carries stream 20 —
    `substantive`, and therefore `RECALL_ANSWER` authority — with the
    ANNOUNCEMENT's control text on it. Judged by its source alone it would blank
    the author and all six macro labels and file the short tag list. There is no
    address on it that says so and no stream that speaks for it; the only thing
    that does is what it holds.
    """
    from osmose.core.observations import (
        RecordInstruction,
        observation_from_dump,
    )
    from osmose.wire.dump import Stream
    from tests.corpus import bursts

    collided = [b.dump for b in bursts("poll-recall-collision")
                if Stream.MAT_POKE in b.dump.streams_seen
                and "A=" not in b.dump.control_text]
    assert len(collided) == 1, "the corpus capture changed shape"
    dump = collided[0]
    # Solicited configurations off this instrument run 619..686 messages;
    # a burst with an announcement stapled on runs longer. Hundreds, where an
    # announcement is ~30.
    assert dump.message_count > 600, "this is a configuration by any message count"
    assert dump.control_text == synthetic.preset("gamma")["tags_text"], "...with half a text on it"

    obs = observation_from_dump(
        dump, RecordInstruction(source=Source.RECALL_ANSWER, slot=(30, 0)))
    assert obs.source.overwrites is True and obs.truncated_text is True

    db.record(obs)
    entry = db.at(30, 0)
    assert entry.name == synthetic.preset("gamma")["name"], "the name is stream 0 and is not truncated"
    assert entry.author == "S.Gulluni", "the credit survived a half-read text"
    assert entry.macros == ["a"] * 6
    assert entry.tags == ["CL"], "and the fixture's tag list was not replaced"


def test_an_unknown_preset_is_recorded_without_an_address(db):
    db.record(Observation(Source.FRONT_PANEL, "something new", None, author="me"))
    assert db.get("something new").placed is False


def test_a_later_scan_places_what_a_dump_found(db):
    db.record(Observation(Source.FRONT_PANEL, "something new", None, author="me"))
    db.record(Observation(Source.SCAN, "something new", (31, 7), author="me"))
    entry = db.get("something new")
    assert entry.placed and entry.author == "me"


def test_unplaced_presets_sort_after_placed_ones(db):
    db.record(Observation(Source.FRONT_PANEL, "zzz unplaced", None))
    assert [p.name for p in db.ordered()][-1] == "zzz unplaced"


# ── One preset, one row ───────────────────────────────────────────────────────
# The two write paths of v1 addressed a preset DIFFERENTLY: observe() matched by
# NAME, because a dump cannot say where it came from, and put() by SLOT, because
# that is what a scan knows. So the same preset could be written by both and end
# up as two rows — and UniqueConstraint(bank, program) did not stop it, since
# SQLite treats every (NULL, NULL) as distinct.
#
# Found in the field, not theorised: 61 of the Pi's 670 presets had exactly this
# shape. They pile up at the BOTTOM of the browser, because ordered() puts
# unplaced last, and they render greyed out because the delegate reads
# `placed`. Worse, presetList marks the current preset by NAME, so loading one
# highlit both copies at once.

def test_a_scan_absorbs_an_unplaced_row_of_the_same_name(db):
    """The exact field failure: a front-panel preset change is a dump with no
    address, so it is filed unplaced; the scan that later reaches its slot must
    claim that row rather than add a second one."""
    db.record(Observation(Source.FRONT_PANEL, "waterphonie", None, author="E.E"))
    assert db.get("waterphonie").placed is False

    result = db.record(Observation(Source.SCAN, "waterphonie", (34, 1)))
    assert result.absorbed == 1

    rows = [p for p in db.ordered() if p.name == "waterphonie"]
    assert len(rows) == 1, "a scan must not leave the unplaced copy behind"
    assert rows[0].placed and (rows[0].bank, rows[0].program) == (34, 1)


def test_absorbing_keeps_the_star(db, tmp_path):
    """`favourite` is ours and lives nowhere else — the Osmose has no such flag,
    so dropping the row it sits on loses it for good. An import is how an
    unplaced row comes to carry one: the star survives a restore, and the row's
    address may not."""
    path = tmp_path / "starred.json"
    path.write_text(json.dumps({"presets": [{"name": "zazipad", "bank": None,
                                             "program": None, "favourite": True}],
                                "empty": []}))
    db.import_json(path)
    assert db.get("zazipad").placed is False and db.get("zazipad").favourite

    db.record(Observation(Source.SCAN, "zazipad", (34, 15)))
    entry = db.get("zazipad")
    assert entry.placed and entry.favourite is True


def test_absorbing_is_case_insensitive(db):
    """A dump's name and a scan's name differ in case often enough that
    matching exactly would leave the duplicate in place."""
    db.record(Observation(Source.FRONT_PANEL, "Xpressive Saw", None))
    db.record(Observation(Source.SCAN, "xpressive saw", (34, 11)))
    assert len([p for p in db.ordered() if p.name.lower() == "xpressive saw"]) == 1


def test_a_placed_row_never_absorbs_another_placed_row(db):
    """Two banks legitimately hold the same name — the factory and expansion
    banks overlap. Only the ADDRESSLESS copy is a duplicate."""
    db.record(Observation(Source.SCAN, "abyss lands", (34, 5)))
    rows = [p for p in db.ordered() if p.name == "abyss lands"]
    assert len(rows) == 2, "same name in two slots is two real presets"


def test_an_empty_slot_does_not_absorb_anything(db):
    """A record with no name is a slot, not a preset. Nothing should match it."""
    db.record(Observation(Source.FRONT_PANEL, "lonely", None))
    db.record(Observation(Source.SCAN, None, (31, 0)))
    assert db.get("lonely") is not None


# ── The index that makes the duplicates unrepresentable ───────────────────────
# `_absorb_unplaced` was a good function solving the wrong problem: it repaired
# the damage after the write, because nothing stopped the write. A partial
# unique index on lower(name) WHERE bank IS NULL caps addressless rows at one
# per name, for ever, and the merge inside record() becomes a <=1-row operation.

def index_names(store) -> set[str]:
    import sqlite3
    path = store.url.removeprefix("sqlite:///")
    connection = sqlite3.connect(path)
    try:
        return {row[1] for row in connection.execute("PRAGMA index_list(presets)")}
    finally:
        connection.close()


def test_the_partial_unique_index_exists(db):
    assert "uq_addressless_name" in index_names(db)


def test_the_database_itself_refuses_a_second_addressless_row(db):
    """THE POINT OF THE WHOLE MILESTONE, asserted at the level that enforces it.

    Written behind SQLAlchemy's back, because `record()` will never attempt
    this — it matches by name first. The question here is what happens if some
    future write path forgets to, and the answer has to be "the database
    refuses", not "it depends who wrote the code"."""
    import sqlite3

    db.record(Observation(Source.FRONT_PANEL, "the touch satur", None))
    path = db.url.removeprefix("sqlite:///")
    connection = sqlite3.connect(path)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="uq_addressless_name"):
            connection.execute(
                "INSERT INTO presets (bank, program, name, author, tags, macros,"
                " favourite) VALUES (NULL, NULL, 'The Touch Satur', '', '[]', '[]', 0)")
    finally:
        connection.close()


def test_two_placed_rows_of_one_name_are_still_allowed(db):
    """The index is PARTIAL for this reason. A whole-table unique index on the
    name would refuse the second of two real presets, which is the loss the
    name-keyed store of two versions ago caused."""
    db.record(Observation(Source.SCAN, "abyss lands", (31, 3)))
    db.record(Observation(Source.SCAN, "Abyss Lands", (32, 3)))
    assert len([p for p in db.ordered() if p.name.lower() == "abyss lands"]) == 3


def test_many_addressless_rows_with_no_name_are_still_allowed(db):
    """lower(NULL) is NULL and SQLite holds NULLs in a unique index to be
    distinct. Nothing writes such a row — a nameless record always has an
    address — and this says so rather than leaving the gap to be read as an
    oversight."""
    import sqlite3
    path = db.url.removeprefix("sqlite:///")
    connection = sqlite3.connect(path)
    try:
        for _ in range(2):
            connection.execute(
                "INSERT INTO presets (bank, program, name, author, tags, macros,"
                " favourite) VALUES (NULL, NULL, NULL, '', '[]', '[]', 0)")
        connection.commit()
    finally:
        connection.close()
    assert db.count() == 2, "and none of them is a preset"


# ── The star is ours, and only one thing may move it ──────────────────────────

def test_only_an_import_may_carry_a_favourite():
    """A rescan of a slot must not clear a star the owner put there, and the way
    to guarantee that is to refuse the field at construction rather than ignore
    it at the write — a silently-dropped write is this project's signature
    failure."""
    for source in (Source.SCAN, Source.RECALL_ANSWER, Source.FRONT_PANEL):
        with pytest.raises(ValueError, match="favourite"):
            Observation(source, "x", (30, 0), favourite=True)
    assert Observation(Source.IMPORT, "x", (30, 0), favourite=True).favourite


def test_a_rescan_leaves_the_star_alone(db):
    db.set_favourite(30, 0, True)
    db.record(Observation(Source.SCAN, "abyss lands", (30, 0), author="fresh"))
    assert db.get("abyss lands").favourite is True


def test_an_import_that_only_moves_a_star_is_still_committed(db, tmp_path):
    """`_comparable()` leaves `favourite` out on purpose, so a star-only write
    looks like nothing at all — and a record that reports no change does not
    commit. The star would have been kept in memory and thrown away with the
    session."""
    result = db.record(Observation(Source.IMPORT, "abyss lands", (30, 0),
                                   favourite=True))
    assert result.changed is True
    assert PresetDatabase.load().get("abyss lands").favourite is True


def test_re_observing_an_unchanged_preset_reports_no_change(db):
    """The idle poll delivers the same dump every ten seconds; writing it back
    each time is pure cost."""
    result = db.record(Observation(Source.RECALL_ANSWER, "abyss lands", (30, 0),
                                   author="S.Gulluni", tags=("CL",),
                                   macros=("a",) * 6, slider_macro=3))
    assert result.changed is False


def test_a_real_change_is_reported(db):
    result = db.record(Observation(Source.FRONT_PANEL, "abyss lands", None,
                                   author="Someone Else"))
    assert result.changed is True


def test_a_new_row_is_always_a_change(db):
    """`changed` is what reloads the browser's model, and a preset appearing is
    the clearest case there is."""
    assert db.record(Observation(Source.FRONT_PANEL, "brand new", None)).changed


# ── Keeping the dump a preset loads with ──────────────────────────────────────
# The columns above are all NAMES. What a preset's controls are actually set to
# exists only in a config dump, which takes the device ~1.4s to send — and that
# is exactly how long the surface used to show the previous preset's knobs.

SNAPSHOT = {"preset_name": "fat model d", "control_text": "i=cutoff_cutoff",
            "matrix": {"40": 107}, "formula": {}, "ch1_cc": {"12": 64},
            "ch16_cc": {}, "macro_lsb": {"86,12": 51},
            "streams": [1, 20], "complete": True, "messages": 620}


def test_a_snapshot_is_kept_against_the_slot(db):
    db.record(Observation(Source.RECALL_ANSWER, "fat model d", (30, 2),
                          snapshot=SNAPSHOT))
    assert db.snapshot_for(30, 2) == SNAPSHOT


def test_a_slot_never_loaded_has_no_snapshot(db):
    assert db.snapshot_for(30, 0) is None


def test_a_scan_records_the_snapshot_it_captured(db):
    """A scan already takes exactly this dump per slot and used to discard it,
    so one existing run fills the whole library."""
    db.record(Observation(Source.SCAN, "scanned", (31, 4), snapshot=SNAPSHOT))
    assert db.snapshot_for(31, 4) == SNAPSHOT


def test_a_snapshot_alone_is_not_a_change(db):
    """`changed` drives a full reload of the preset model. The browser displays
    no values, and the idle poll brings a fresh dump every ten seconds — folding
    values into `changed` would rebuild the whole model on every poll for a
    difference nobody can see."""
    full = dict(source=Source.RECALL_ANSWER, name="abyss lands", slot=(30, 0),  # noqa: C408 — a kwargs bundle, spread below
                author="S.Gulluni", tags=("CL",), macros=("a",) * 6,
                slider_macro=3)
    db.record(Observation(**full, snapshot=SNAPSHOT))
    result = db.record(Observation(**full,
                                   snapshot={**SNAPSHOT, "ch1_cc": {"12": 99}}))
    assert result.changed is False
    assert result.fresh is True, "...but it WAS written"
    assert db.snapshot_for(30, 0)["ch1_cc"] == {"12": 99}


def stamp_of(store, name):
    """When a preset's snapshot was taken, read straight out of the column."""
    from sqlalchemy import func, select

    from osmose.store.presets import Preset

    with store._session() as session:
        return session.scalar(select(Preset.snapshot_at).where(
            func.lower(Preset.name) == name))


def test_a_snapshot_is_timestamped(db):
    db.record(Observation(Source.RECALL_ANSWER, "fat model d", (30, 2),
                          snapshot=SNAPSHOT))
    assert stamp_of(db, "fat model d").endswith("+00:00"), \
        "ISO-8601 UTC, so it sorts chronologically as plain text"


def test_an_unchanged_snapshot_is_not_rewritten(db):
    """~3KB a row, on a Pi writing to an SD card, and the idle poll brings the
    same dump back every ten seconds. The timestamp is the tell: it would move
    if the row had been written again."""
    db.record(Observation(Source.RECALL_ANSWER, "fat model d", (30, 2),
                          snapshot=SNAPSHOT))
    first = stamp_of(db, "fat model d")
    result = db.record(Observation(Source.RECALL_ANSWER, "fat model d", (30, 2),
                                   snapshot=dict(SNAPSHOT)))
    assert result.fresh is False
    assert stamp_of(db, "fat model d") == first


def test_an_observation_with_no_snapshot_cannot_blank_one(db):
    """LOAD-BEARING, AND NOW A PROPERTY OF THE TYPE. v1 got this from an
    `if "snapshot" in data` guard buried in _upsert — correct, invisible, and
    the only thing standing between a JSON restore and every cached dump in the
    database. `snapshot=None` says "I have nothing to say about it" where a
    reader will see it."""
    db.record(Observation(Source.RECALL_ANSWER, "fat model d", (30, 2),
                          snapshot=SNAPSHOT))
    db.record(Observation(Source.SCAN, "fat model d", (30, 2), author="rescanned"))
    assert db.snapshot_for(30, 2) == SNAPSHOT


def test_importing_json_does_not_blank_a_snapshot(db, tmp_path):
    """The JSON export deliberately carries no snapshots — it exists to be read
    by eye, and 670 blobs of matrix ids would end that. So a restore from it
    must leave the cached dumps alone rather than write None over every one."""
    db.record(Observation(Source.RECALL_ANSWER, "fat model d", (30, 2),
                          snapshot=SNAPSHOT))
    path = tmp_path / "export.json"
    db.export_json(path)
    assert "matrix" not in path.read_text(), "the export must stay readable"

    db.import_json(path)
    assert db.snapshot_for(30, 2) == SNAPSHOT


def test_restoring_the_same_export_twice_does_not_double_the_unplaced_rows(db,
                                                                          tmp_path):
    """v1's `_upsert` looked a row up by SLOT and by nothing else, so an entry
    with no bank never matched and was INSERTED — every time. Restoring the
    export twice doubled every addressless row in it. The index now refuses
    that outright, and record()'s rule 2 means it is never attempted."""
    db.record(Observation(Source.FRONT_PANEL, "the touch satur", None))
    path = tmp_path / "export.json"
    db.export_json(path)
    db.import_json(path)
    db.import_json(path)
    assert len([p for p in db.ordered() if p.name == "the touch satur"]) == 1


def test_absorbing_a_duplicate_keeps_the_placed_row_s_snapshot(db):
    """The two fixes meet here: a front-panel change files an unplaced row, and
    the scan that later places it must not lose the dump either row holds."""
    db.record(Observation(Source.RECALL_ANSWER, "newcomer", None,
                          snapshot=SNAPSHOT))
    db.record(Observation(Source.SCAN, "newcomer", (32, 3), snapshot=SNAPSHOT))
    assert db.snapshot_for(32, 3) == SNAPSHOT
    assert len([p for p in db.ordered() if p.name == "newcomer"]) == 1


def test_the_snapshot_is_not_on_a_row_and_not_in_the_export(db, tmp_path):
    """`Row` reaches Qt several hundred at a time and a ~4.3KB blob on each
    would put megabytes into a model that shows none of them; the export exists
    to be read by eye."""
    db.record(Observation(Source.RECALL_ANSWER, "fat model d", (30, 2),
                          snapshot=SNAPSHOT))
    row = db.at(30, 2)
    assert not hasattr(row, "snapshot")
    assert "snapshot" not in row.to_dict()

    path = tmp_path / "export.json"
    db.export_json(path)
    assert "snapshot" not in path.read_text()


# ── Never destroy a scan ──────────────────────────────────────────────────────
# The old store returned a silently-empty database when the file could not be
# read, and a scan then wrote its first 211 rows over a complete 543-row one.
# There is no write-everything operation left, but a store that cannot be
# OPENED must still refuse writes rather than quietly accept them.

def test_a_database_that_cannot_be_opened_is_untrustworthy():
    assert PresetDatabase(url=BROKEN_URL).trustworthy is False


def test_an_untrustworthy_database_refuses_every_write():
    store = PresetDatabase(url=BROKEN_URL)
    with pytest.raises(UntrustedDatabase):
        store.record(Observation(Source.SCAN, "x", (30, 0)))
    with pytest.raises(UntrustedDatabase):
        store.record(Observation(Source.SCAN, None, (30, 1)))


def test_a_scan_refuses_to_start_on_an_unopenable_database():
    from osmose.core.scanner import Scanner
    scanner = Scanner(PresetDatabase(url=BROKEN_URL))
    scanner.begin([(30, 0)], now=0.0)
    assert scanner.cancelled and scanner.index == 0


def test_a_held_handle_sees_another_processs_writes(db, tmp_path):
    """THE PROPERTY THAT LETS THE HANDLE BE HELD OPEN.

    `MidiLink` used to call `PresetDatabase.load()` on every recall, because the
    standalone scanner writes this same file from another process and the code
    said to read fresh. Reopening is not what makes a read current: an Engine is
    a connection POOL, not a snapshot, and every `_session()` opens its own
    transaction. The reopen cost ~1.8ms on the path where somebody has just
    tapped a preset, and bought nothing.

    Asserted with a real second process, not another handle in this one — the
    whole question is whether SQLite's file locking is what carries the write
    across, and two handles in one interpreter would not answer it.
    """
    import subprocess
    import sys

    from osmose.store.presets import default_url

    db.record(Observation(Source.SCAN, "before", (33, 9)))
    held = PresetDatabase.load()
    assert held.at(33, 9).name == "before"

    subprocess.run(
        [sys.executable, "-c",
         "import os, sys; sys.path.insert(0, %r)\n"
         "os.environ['OSMOSE_DB_URL'] = %r\n"
         "from osmose.store.presets import PresetDatabase, Observation, Source\n"
         "PresetDatabase.load().record("
         "Observation(Source.SCAN, 'after', (33, 9)))"
         % (str(REPO_ROOT), default_url())],
        check=True, capture_output=True)

    assert held.at(33, 9).name == "after", \
        "a held handle must see another process's commits, or it cannot be held"


def test_each_row_commits_as_it_is_read(db):
    """The property that replaced checkpointing: another connection sees a row
    the moment it is written, so nothing is ever pending in memory waiting for
    a save that a crash could lose."""
    db.record(Observation(Source.SCAN, "written just now", (33, 4)))
    assert PresetDatabase.load().get("written just now") is not None


# ── The readable copy that lives in git ───────────────────────────────────────

def test_export_and_import_round_trip(db, tmp_path):
    path = tmp_path / "export.json"
    db.export_json(path)

    fresh = PresetDatabase(url=f"sqlite:///{tmp_path / 'fresh.db'}")
    fresh.import_json(path)
    assert fresh.count() == db.count()
    assert fresh.get("abyss lands").macros == ["a"] * 6
    assert fresh.empty == {"30:1"}, "empty slots must survive, or a scan redoes them"


def test_an_imported_EMPTY_SLOT_BLANKS_a_row_that_still_has_a_name(db, tmp_path):
    """`_apply`'s `or empty_slot`, at the one source that can reach it.

    CAUGHT 2026-08-03 by the test audit: that clause could be deleted with
    nothing in the repository failing. An empty-slot statement is a POSITIVE
    fact — "this slot was scanned and holds nothing" — so it lands whoever said
    it, where every other empty field from a non-overwriting source means "I
    was not told". `SCAN` and `RECALL_ANSWER` overwrite anyway, so the clause is
    only ever load-bearing for `FRONT_PANEL` and `IMPORT`, and only `IMPORT`
    has a way of producing one: `import_json` walks the export's own `empty`
    list and records `name=None` against each slot.

    THE OBVIOUS TEST FOR THIS CANNOT SEE IT.
    `test_export_and_import_round_trip` restores into a FRESH store, so the row
    is newly inserted and its `name` is None whichever branch ran — the
    assertion holds identically against the mutation. What the clause is for is
    a restore over a database that has moved on: the export was written when
    30:0 was empty, a scan or a front-panel change has since put a name there,
    and restoring the older file has to put the emptiness back. So the fixture
    has to hold a NAMED row at the slot before the import, which is what this
    does and what nothing else did.

    BOTH SIDES OF THE CLAUSE ARE ASSERTED, because it appears twice and the two
    occurrences guard different fields: the first the name and the slider
    macro, the second the three facets `s_ConText` carries. Deleting either one
    alone leaves the other's fields correct.

    THE ROW ITSELF IS READ BEHIND SQLAlchemy'S BACK, because `at()` filters
    `name IS NOT NULL` — it answers "what preset is in this slot", and a slot
    with no preset in it correctly answers None. So the public reader cannot
    distinguish a blanked row from an untouched one whose author survived, and
    the fields the second occurrence guards are only visible in the table.
    """
    assert db.at(30, 0).name == "abyss lands", "the slot starts out occupied"

    path = tmp_path / "older-export.json"
    path.write_text(json.dumps({"presets": [], "empty": ["30:0"]}))
    db.import_json(path)

    assert db.at(30, 0) is None, (
        "an empty-slot statement is a fact and must blank the name at any "
        "source — otherwise a restore leaves the library claiming a preset "
        "the device no longer has at that address")
    assert "30:0" in db.empty, "and a resumed scan must not retry the slot"
    assert db.get("abyss lands") is None, "the browser must not still list it"

    import sqlite3

    connection = sqlite3.connect(db.url.removeprefix("sqlite:///"))
    try:
        row = connection.execute(
            "SELECT name, author, tags, macros, slider_macro FROM presets"
            " WHERE bank = 30 AND program = 0").fetchall()
    finally:
        connection.close()
    assert row == [(None, "", "[]", "[]", None)], (
        "the row is emptied and never deleted, and it carries no text at all — "
        "so it is never a fragment and never enriches: everything the old name "
        "brought with it goes too")


def test_the_export_is_written_atomically(db, tmp_path):
    """It is what git tracks; a torn write would commit a broken file."""
    path = tmp_path / "export.json"
    db.export_json(path)
    db.export_json(path)
    assert json.loads(path.read_text())["presets"]
    assert not list(tmp_path.glob("*.tmp"))


# ── Formulas: read once, kept, never blanked by a later gap ───────────────────
#
# `Source.FORMULA_READ` is a fifth, narrower source than the other four: it
# states one preset's own formula macros/config and NOTHING about name,
# author, tags or macro labels — which were already established by an
# earlier, ordinary scan. Every test here passes the preset's REAL current
# name alongside its slot, never `None` — `Observation`'s own rule ("name is
# None with a slot means this slot was scanned and holds nothing") applies to
# EVERY source, `FORMULA_READ` included, and a caller that forgot the real
# name would blank the row exactly as a bug in a scan would. That is a
# discipline the CALLER (`scripts/scan_formula_macros.py`'s own
# would-be persisting sibling) has to keep, not something this test suite can
# make impossible — so it is exercised the correct way here, not the wrong one.

def test_formula_read_source_does_not_overwrite():
    assert Source.FORMULA_READ.overwrites is False


def test_a_formula_read_is_stored_and_read_back(db):
    db.record(Observation(Source.FORMULA_READ, "abyss lands", (30, 0),
                          formulas={1: {"macros": {"X": 0, "Y": 1, "Z": 1},
                                       "config": {"operator": 0}}}))
    stored = db.formulas_for(30, 0)
    assert stored == {"1": {"macros": {"X": 0, "Y": 1, "Z": 1},
                            "config": {"operator": 0}}}


def test_a_formula_read_does_not_touch_any_other_field(db):
    before = db.get("abyss lands")
    db.record(Observation(Source.FORMULA_READ, "abyss lands", (30, 0),
                          formulas={1: {"macros": {"Y": 1}}}))
    after = db.get("abyss lands")
    assert after.author == before.author
    assert after.tags == before.tags
    assert after.macros == before.macros
    assert after.slider_macro == before.slider_macro
    assert after.favourite == before.favourite


def test_a_second_formula_is_added_not_replaced(db):
    """Reading formula 5 today must not lose formula 3, read yesterday."""
    db.record(Observation(Source.FORMULA_READ, "abyss lands", (30, 0),
                          formulas={3: {"macros": {"X": 1}}}))
    db.record(Observation(Source.FORMULA_READ, "abyss lands", (30, 0),
                          formulas={5: {"macros": {"Y": 2}}}))
    stored = db.formulas_for(30, 0)
    assert set(stored) == {"3", "5"}
    assert stored["3"] == {"macros": {"X": 1}}
    assert stored["5"] == {"macros": {"Y": 2}}


def test_rereading_an_identical_formula_writes_nothing(db):
    block = {"macros": {"X": 1}}
    first = db.record(Observation(Source.FORMULA_READ, "abyss lands", (30, 0),
                                  formulas={3: block}))
    assert first.learned_formula is True
    second = db.record(Observation(Source.FORMULA_READ, "abyss lands", (30, 0),
                                   formulas={3: block}))
    assert second.learned_formula is False
    assert second.changed is False


def test_rereading_a_CHANGED_formula_overwrites_that_ONE_entry(db):
    """A formula genuinely can change — the one write path this codebase has
    (`Engine.write_formula`) exists — so a later, DIFFERENT read of the same
    selector must win, not be treated as already-known."""
    db.record(Observation(Source.FORMULA_READ, "abyss lands", (30, 0),
                          formulas={3: {"macros": {"X": 1}}}))
    result = db.record(Observation(Source.FORMULA_READ, "abyss lands", (30, 0),
                                   formulas={3: {"macros": {"X": 2}}}))
    assert result.learned_formula is True
    assert db.formulas_for(30, 0)["3"] == {"macros": {"X": 2}}


def test_no_formulas_given_is_a_no_op(db):
    """The ordinary case — almost every observation says nothing about
    formulas at all, and that must never be mistaken for 'this preset has
    none'."""
    result = db.record(Observation(Source.FRONT_PANEL, "abyss lands", None,
                                   author="S.Gulluni"))
    assert result.learned_formula is False
    assert db.formulas_for(30, 0) is None


def test_an_unplaced_preset_has_no_formulas_for(db):
    assert db.formulas_for(30, 99) is None


# ── Which macro the mod slider drives ─────────────────────────────────────────

def test_pedal2_pointing_at_a_macro():
    """Read off the hardware: Pedal2 = 14 on `flip tube`, which is macro 3."""
    assert macro_driven_by_pedal2(Dump(matrix={53: 14})) == 3


@pytest.mark.parametrize("cc,macro", [(12, 1), (13, 2), (14, 3), (15, 4), (16, 5), (17, 6)])
def test_every_macro_cc_maps(cc, macro):
    assert macro_driven_by_pedal2(Dump(matrix={53: cc})) == macro


def test_pedal2_pointing_at_something_else_is_not_a_macro():
    """64 is sustain — a real assignment, just not one of the macros."""
    assert macro_driven_by_pedal2(Dump(matrix={53: 64})) is None


def test_absent_pedal_assignment():
    assert macro_driven_by_pedal2(Dump()) is None
