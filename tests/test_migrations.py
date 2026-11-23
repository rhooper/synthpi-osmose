################################################################################
# test_migrations.py — the schema is versioned, and opening the store applies
# whatever it is missing.
#
# The case that made this necessary is the one in the middle: the Pi holds the
# only scan worth keeping, hundreds of slots at ~2s each and audible
# throughout, in a database that predates Alembic. Adding one column to the
# model made every read of it fail. So these tests are mostly about a database
# that ALREADY EXISTS surviving contact with a new revision — the brand-new
# case is the easy one and it is not the one that loses data.
################################################################################

# Python on the Pi is 3.9, where `str | None` in an annotation raises at
# def time rather than being deferred.
import sqlite3

import pytest
from sqlalchemy import create_engine, inspect

from osmose.store import schema
from osmose.store.presets import Base, Observation, PresetDatabase, Source

# The `presets` table as create_all() built it before `favourite` existed,
# transcribed from what sqlite_master reports on the Pi. Raw SQL on purpose:
# building it through the current model could not express the old shape, which
# is the entire thing being tested.
OLD_SCHEMA = """
CREATE TABLE presets (
    id INTEGER NOT NULL,
    bank INTEGER,
    program INTEGER,
    name VARCHAR(64),
    author VARCHAR(64) NOT NULL,
    tags JSON NOT NULL,
    macros JSON NOT NULL,
    slider_macro INTEGER,
    PRIMARY KEY (id),
    CONSTRAINT uq_preset_slot UNIQUE (bank, program)
);
CREATE INDEX ix_presets_bank ON presets (bank);
CREATE INDEX ix_presets_name ON presets (name);
"""


def revision(path) -> str | None:
    """What alembic_version says, read behind SQLAlchemy's back."""
    connection = sqlite3.connect(path)
    try:
        return connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    except sqlite3.OperationalError:
        return None
    finally:
        connection.close()


def head() -> str:
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    config = Config()
    config.set_main_option("script_location", str(schema.MIGRATIONS))
    return ScriptDirectory.from_config(config).get_current_head()


@pytest.fixture
def old_database(tmp_path):
    """A database in exactly the state the Pi's was in: the previous schema,
    real rows, and no alembic_version at all."""
    path = tmp_path / "old.db"
    connection = sqlite3.connect(path)
    connection.executescript(OLD_SCHEMA)
    connection.execute(
        "INSERT INTO presets (bank, program, name, author, tags, macros, slider_macro)"
        " VALUES (31, 7, 'flip tube', 'E.E', '[\"CL\"]', '[\"delayFB\"]', 3)")
    connection.commit()
    connection.close()
    return path


# ── A database that does not exist yet ────────────────────────────────────────

def test_a_new_database_comes_up_at_head_and_works(tmp_path):
    path = tmp_path / "new.db"
    store = PresetDatabase(url=f"sqlite:///{path}")
    assert store.trustworthy
    store.record(Observation(Source.SCAN, "abyss lands", (30, 0),
                             author="S.Gulluni"))
    assert store.get("abyss lands").bank == 30
    assert revision(path) == head()


def test_a_new_database_gets_every_column_the_model_declares(tmp_path):
    """Nothing is left for a later revision to add: head is head."""
    path = tmp_path / "new.db"
    PresetDatabase(url=f"sqlite:///{path}")
    engine = create_engine(f"sqlite:///{path}")
    columns = {c["name"] for c in inspect(engine).get_columns("presets")}
    engine.dispose()
    assert columns == {c.name for c in Base.metadata.tables["presets"].columns}


# ── A database written before Alembic existed ─────────────────────────────────
# This is what the Pi had. Stamping is what makes it cheap and safe: the
# baseline is not RUN against it, it is recorded as already applied, so the
# rows are never rebuilt or copied.

def test_the_old_schema_keeps_its_rows_and_gains_favourite(old_database):
    store = PresetDatabase(url=f"sqlite:///{old_database}")
    assert store.trustworthy, "an old database must not become unwritable"

    row = store.get("flip tube")
    assert (row.bank, row.program) == (31, 7)
    assert (row.author, row.tags, row.macros, row.slider_macro) == \
        ("E.E", ["CL"], ["delayFB"], 3)
    assert row.favourite is False

    store.set_favourite(31, 7, True)
    assert store.get("flip tube").favourite is True


def test_an_old_database_is_stamped_and_then_upgraded(old_database):
    assert revision(old_database) is None
    PresetDatabase(url=f"sqlite:///{old_database}")
    assert revision(old_database) == head()


def test_the_existing_rows_are_not_rebuilt(old_database):
    """The primary keys survive, so nothing copied the table through a
    replacement and renumbered it. A scan's identity is its slot, but anything
    holding an id would still be pointing at a different preset afterwards."""
    before = sqlite3.connect(old_database).execute(
        "SELECT id, name FROM presets").fetchall()
    PresetDatabase(url=f"sqlite:///{old_database}")
    after = sqlite3.connect(old_database).execute(
        "SELECT id, name FROM presets").fetchall()
    assert after == before


# ── 0003: the addressless duplicates the field produced ───────────────────────
# Transcribed from the Pi, where 61 of 670 presets were in this state: one row
# with an address, one without, the same name on both. See the revision's
# docstring for how the two write paths produced them.

@pytest.fixture
def database_with_duplicates(tmp_path):
    """A pre-0003 database holding the exact shape found in the field."""
    path = tmp_path / "dupes.db"
    connection = sqlite3.connect(path)
    connection.executescript(OLD_SCHEMA)
    connection.execute("ALTER TABLE presets ADD COLUMN favourite BOOLEAN DEFAULT 0")
    rows = [
        # name,            bank, program, favourite  — the placed copy
        ("waterphonie",      34,  1, 0),
        ("xpressive saw",    34, 11, 0),
        ("zazipad",          34, 15, 0),
        ("abyss lands",      30,  0, 1),
        # ...and the same names again in another bank, which is NOT a duplicate
        ("waterphonie",      31,  4, 0),
    ]
    for name, bank, program, fav in rows:
        connection.execute(
            "INSERT INTO presets (bank, program, name, author, tags, macros, favourite)"
            " VALUES (?, ?, ?, '', '[]', '[]', ?)", (bank, program, name, fav))
    # The addressless copies observe() filed from front-panel changes. Case
    # differs on one of them, as it does in real control text.
    for name, fav in (("waterphonie", 0), ("Xpressive Saw", 1), ("zazipad", 0),
                      ("the touch satur", 0)):
        connection.execute(
            "INSERT INTO presets (bank, program, name, author, tags, macros, favourite)"
            " VALUES (NULL, NULL, ?, 'E.E', '[]', '[]', ?)", (name, fav))
    connection.commit()
    connection.close()
    return path


def test_the_addressless_duplicates_are_absorbed(database_with_duplicates):
    store = PresetDatabase(url=f"sqlite:///{database_with_duplicates}")
    names = [p.name for p in store.ordered()]

    assert names.count("waterphonie") == 2, "two BANKS is two real presets"
    assert [n for n in names if n.lower() == "xpressive saw"] == ["xpressive saw"]
    assert names.count("zazipad") == 1
    assert all(p.placed for p in store.ordered() if p.name != "the touch satur")


def test_an_addressless_row_with_no_twin_is_left_alone(database_with_duplicates):
    """It is the only record that the preset exists at all. Deleting every
    unplaced row would throw away everything learned from the front panel."""
    store = PresetDatabase(url=f"sqlite:///{database_with_duplicates}")
    orphan = store.get("the touch satur")
    assert orphan is not None and orphan.placed is False


def test_absorbing_carries_the_star_to_the_row_that_survives(database_with_duplicates):
    """`favourite` is ours alone — no flag for it exists in the Haken protocol —
    so the deleted row is the only place it could have been."""
    store = PresetDatabase(url=f"sqlite:///{database_with_duplicates}")
    assert store.get("xpressive saw").favourite is True
    assert store.get("abyss lands").favourite is True, "an existing star survives"
    assert store.get("zazipad").favourite is False, "and none is invented"


# ── 0005 and 0006: the disease, and then the schema that refuses it ───────────
# 0003 removed every addressless row whose name a PLACED row already held, which
# is the shape that was reported. It did not touch the OTHER shape, because
# nothing had gone looking for it: several addressless rows of the SAME name and
# no placed row anywhere. That one is easier to produce — v1's `_upsert` looked a
# row up by SLOT and by nothing else, so an entry with no bank never matched and
# was INSERTED every time, and restoring the JSON export twice doubled every
# addressless row in it.
#
# 0005 collapses both. 0006 then makes the whole family unrepresentable.

@pytest.fixture
def database_with_namesakes(tmp_path):
    """A pre-0005 database carrying what a doubled JSON restore leaves behind.

    Transcribed from the developer database in this worktree, which has three
    rows named `lonely` and four named `zzz unplaced`, all addressless, all
    identical.
    """
    path = tmp_path / "namesakes.db"
    connection = sqlite3.connect(path)
    connection.executescript(OLD_SCHEMA)
    connection.execute("ALTER TABLE presets ADD COLUMN favourite BOOLEAN DEFAULT 0")
    # Three copies of one preset, the star on the LAST of them — so a naive
    # "keep the first" would lose it.
    for favourite in (0, 0, 1):
        connection.execute(
            "INSERT INTO presets (bank, program, name, author, tags, macros, favourite)"
            " VALUES (NULL, NULL, 'lonely', 'E.E', '[]', '[]', ?)", (favourite,))
    # ...and a pair differing only in case, which an exact-match collapse would
    # leave behind and 0006 would then refuse to index.
    for name in ("zzz unplaced", "ZZZ Unplaced"):
        connection.execute(
            "INSERT INTO presets (bank, program, name, author, tags, macros, favourite)"
            " VALUES (NULL, NULL, ?, '', '[]', '[]', 0)", (name,))
    # ...and one with trailing space, which the store's own lower(name) lookup
    # would miss for ever, so it would grow a second row on the next dump.
    connection.execute(
        "INSERT INTO presets (bank, program, name, author, tags, macros, favourite)"
        " VALUES (NULL, NULL, 'the touch satur ', '', '[]', '[]', 0)")
    connection.commit()
    connection.close()
    return path


def test_addressless_namesakes_are_collapsed_to_one(database_with_namesakes):
    store = PresetDatabase(url=f"sqlite:///{database_with_namesakes}")
    assert store.trustworthy
    names = [p.name.lower() for p in store.ordered()]
    assert names.count("lonely") == 1
    assert names.count("zzz unplaced") == 1
    assert len(names) == 3


def test_the_star_survives_the_collapse(database_with_namesakes):
    """It is on the copy that gets deleted, and it is the one field in this
    table that cannot be recovered by re-reading the device."""
    store = PresetDatabase(url=f"sqlite:///{database_with_namesakes}")
    assert store.get("lonely").favourite is True


def test_a_surviving_name_is_trimmed(database_with_namesakes):
    """An untrimmed survivor is invisible to `_by_name`, which compares
    lower(name) against a stripped string — so the next dump of that preset
    would insert a second row, and 0006's index would ALLOW it, the two names
    being genuinely different."""
    store = PresetDatabase(url=f"sqlite:///{database_with_namesakes}")
    assert store.get("the touch satur") is not None


def test_the_partial_unique_index_is_there_afterwards(database_with_namesakes):
    """ASSERTED HERE BECAUSE AUTOGENERATE IS BLIND TO IT.
    `test_the_migrations_build_exactly_what_the_model_declares` compares the
    model against the migrated database and would catch a missing column — but
    SQLAlchemy's SQLite dialect cannot reflect an expression-based index, so it
    skips this one on BOTH sides and reports no difference either way. Nothing
    else in the suite would notice the index failing to be created."""
    PresetDatabase(url=f"sqlite:///{database_with_namesakes}")
    connection = sqlite3.connect(database_with_namesakes)
    try:
        created = dict(connection.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='index'").fetchall())
    finally:
        connection.close()
    assert "uq_addressless_name" in created
    assert "lower(name)" in created["uq_addressless_name"]
    assert "WHERE bank IS NULL" in created["uq_addressless_name"]


def test_the_index_comes_after_the_collapse():
    """They are two revisions and not one because 0006 raises "UNIQUE
    constraint failed" against a database that still holds duplicates — and a
    store that cannot be migrated refuses writes, so the appliance would come
    up with a preset browser that records nothing."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    config = Config()
    config.set_main_option("script_location", str(schema.MIGRATIONS))
    assert ScriptDirectory.from_config(config).get_revision("0006").down_revision \
        == "0005"


def test_migrating_twice_is_not_a_failure(database_with_namesakes):
    """`CREATE UNIQUE INDEX IF NOT EXISTS`. A database built from the model
    rather than from the chain already carries the index, and an appliance
    opens its store on every start."""
    PresetDatabase(url=f"sqlite:///{database_with_namesakes}")
    assert PresetDatabase(url=f"sqlite:///{database_with_namesakes}").trustworthy


# ── 0005 step 1, which nothing reached until 2026-08-03 ───────────────────────
# EVERY OTHER FIXTURE IN THIS FILE STARTS BEFORE 0003, AND 0003 CARRIES THE STAR
# UP TOO. So `test_the_star_survives_the_collapse` and its neighbours pass on
# 0003's work: by the time 0005 runs there is no addressless row left with a
# placed twin, its first statement matches nothing, and deleting that statement
# outright changes no result anywhere in the suite. CAUGHT by the test audit;
# the case 0005 exists for needs a database at revision 0004, which this file
# had no way of building.
#
# The state is ordinary and it is what the field produces. A Pi that was already
# migrated to 0004 goes on being used — a preset changed at the front panel
# files an addressless row, somebody stars it, a later scan of that bank files a
# placed one — and the next deploy is what runs 0005 against it. 0003 is long
# stamped and will never look at those rows.

REVISION_0004_SCHEMA = OLD_SCHEMA + """
ALTER TABLE presets ADD COLUMN favourite BOOLEAN DEFAULT 0;
ALTER TABLE presets ADD COLUMN snapshot JSON;
ALTER TABLE presets ADD COLUMN snapshot_at VARCHAR(32);
CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL,
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);
INSERT INTO alembic_version (version_num) VALUES ('0004');
"""


@pytest.fixture
def database_at_0004(tmp_path):
    """A database STAMPED AT 0004, holding the shape 0003 would have eaten.

    Built by hand rather than by running the chain to 0004 and stopping,
    because the columns are what the revision numbers mean and writing them out
    is what makes the starting point readable. `test_the_fixture_really_is_at
    _0004_and_therefore_0003_never_runs` is what stops it silently becoming a
    pre-0003 fixture again.
    """
    path = tmp_path / "at-0004.db"
    connection = sqlite3.connect(path)
    connection.executescript(REVISION_0004_SCHEMA)
    # The pair 0005 step 1 exists for: a starred addressless row and the placed
    # row of the same name. Case differs, as it does in real control text.
    connection.execute(
        "INSERT INTO presets (bank, program, name, author, tags, macros, favourite)"
        " VALUES (34, 1, 'waterphonie', 'E.E', '[]', '[]', 0)")
    connection.execute(
        "INSERT INTO presets (bank, program, name, author, tags, macros, favourite)"
        " VALUES (NULL, NULL, 'Waterphonie', 'E.E', '[]', '[]', 1)")
    # ...and the control, which is what stops "carry the star up" being
    # satisfied by "star everything": the same pair with no star on it.
    connection.execute(
        "INSERT INTO presets (bank, program, name, author, tags, macros, favourite)"
        " VALUES (34, 15, 'zazipad', '', '[]', '[]', 0)")
    connection.execute(
        "INSERT INTO presets (bank, program, name, author, tags, macros, favourite)"
        " VALUES (NULL, NULL, 'zazipad', '', '[]', '[]', 0)")
    connection.commit()
    connection.close()
    return path


def test_the_fixture_really_is_at_0004_and_therefore_0003_never_runs(database_at_0004):
    """The whole point of the fixture, asserted rather than assumed.

    If this ever reads None again the database is being stamped at the baseline
    and 0003 runs first — at which point the test below passes on 0003's carry
    and says nothing whatever about 0005, which is the state it was written to
    escape.
    """
    assert revision(database_at_0004) == "0004"


def test_0005_carries_the_star_UP_where_0003_is_long_past(database_at_0004):
    """0005's first statement, on its own, with 0003 out of reach.

    `favourite` is ours — the Haken protocol has no such flag in any form — so
    the addressless row about to be deleted in step 2 is the only place the
    star exists, and a collapse that ran the delete without the carry would
    destroy the one field in this table that cannot be recovered by re-reading
    the device.
    """
    store = PresetDatabase(url=f"sqlite:///{database_at_0004}")
    assert store.trustworthy

    assert store.get("waterphonie").favourite is True, \
        "the star was on the addressless copy and step 2 deletes that row"
    assert store.get("zazipad").favourite is False, "and none is invented"


def test_0005_still_collapses_the_pair_it_took_the_star_from(database_at_0004):
    """Step 2, from the same starting point — otherwise the test above would
    hold just as well against a revision that carried the star and left both
    rows standing, which 0006's index then refuses."""
    store = PresetDatabase(url=f"sqlite:///{database_at_0004}")
    rows = [(p.name.lower(), p.placed) for p in store.ordered()]
    assert rows.count(("waterphonie", True)) == 1
    assert rows.count(("waterphonie", False)) == 0
    assert len(rows) == 2


# ── The A3 gate ───────────────────────────────────────────────────────────────
# The migration that matters is the one that runs on the field database, not the
# one that runs on an empty file. So: export the JSON BEFORE the migration —
# straight from SQL, because opening the store is what migrates it — export it
# again after, and require the difference to be EMPTY except for the collapsed
# duplicates.

def export_by_hand(path) -> dict:
    """`PresetDatabase.export_json` computed straight from SQL.

    It has to be by hand: opening the database through PresetDatabase migrates
    it, so there is no way to ask the store what it looked like beforehand. The
    query mirrors `ordered()` and `Row.to_dict()` exactly.
    """
    import json

    connection = sqlite3.connect(path)
    try:
        rows = connection.execute(
            "SELECT bank, program, name, author, tags, macros, slider_macro,"
            " favourite FROM presets WHERE name IS NOT NULL"
            " ORDER BY bank IS NULL, bank, program, name").fetchall()
        blanks = connection.execute(
            "SELECT bank, program FROM presets WHERE name IS NULL").fetchall()
    finally:
        connection.close()
    return {"presets": [{"bank": b, "program": p, "name": n, "author": a,
                         "tags": json.loads(t), "macros": json.loads(m),
                         "slider_macro": s, "favourite": bool(f)}
                        for b, p, n, a, t, m, s, f in rows],
            "empty": sorted(f"{b}:{p}" for b, p in blanks if b is not None)}


@pytest.fixture
def pi_shaped_database(tmp_path):
    """670 rows with 61 addressless duplicates — the Pi's own arithmetic.

    Three kinds of addressless row, because the migration treats them
    differently and only one of them may survive:

      * 40 whose name a placed row already holds (0003's case, and the one
        reported from the field: four greyed entries under one filter, with the
        selected preset highlit twice).
      * 21 in seven groups of three sharing a name with no placed row anywhere,
        which is what restoring a JSON export three times leaves behind.
      * 5 genuine orphans — a preset learned from the front panel and never
        scanned. These are the whole record that it exists and must survive.
    """
    path = tmp_path / "pi.db"
    connection = sqlite3.connect(path)
    connection.executescript(OLD_SCHEMA)
    connection.execute("ALTER TABLE presets ADD COLUMN favourite BOOLEAN DEFAULT 0")

    def add(bank, program, name, favourite=0):
        connection.execute(
            "INSERT INTO presets (bank, program, name, author, tags, macros,"
            " slider_macro, favourite) VALUES (?, ?, ?, 'E.E', '[\"CL\"]',"
            " '[\"cutoff\"]', 3, ?)", (bank, program, name, favourite))

    placed = 0
    for bank in (30, 31, 32, 33, 34):
        for program in range(122):
            add(bank, program, f"preset {bank}-{program}", favourite=program % 17 == 0)
            placed += 1
    for bank in (30, 31, 32, 33, 34):        # the gaps a scan found empty
        for program in range(122, 128):
            connection.execute(
                "INSERT INTO presets (bank, program, name, author, tags, macros)"
                " VALUES (?, ?, NULL, '', '[]', '[]')", (bank, program))

    for n in range(40):                      # a placed twin, star on the copy
        add(None, None, f"PRESET 30-{n}".lower().upper(), favourite=1)
    for group in range(7):                   # namesakes, no placed row at all
        for copy in range(3):
            add(None, None, f"front panel {group}", favourite=copy == 2)
    for n in range(5):                       # genuine orphans
        add(None, None, f"orphan {n}")

    connection.commit()
    connection.close()
    assert placed == 610
    return path


def grouped(entries) -> dict:
    """The export, indexed by what identifies a preset: its address and name."""
    from collections import defaultdict

    out = defaultdict(list)
    for entry in entries:
        out[(entry["bank"], entry["program"], entry["name"].strip().lower())] \
            .append(entry)
    return out


def test_the_migration_touches_nothing_but_the_duplicates(pi_shaped_database, tmp_path):
    """THE GATE. Everything that is not a collapsed duplicate must come through
    unaltered — this data is 30-40 minutes of audible scanning and it has been
    destroyed twice.

    The one change a migration is permitted is a star being LIT: `favourite` is
    ours alone, and a row about to be deleted may be the only place a copy of
    it exists. Nothing may put one out and nothing else may move at all.
    """
    import json

    before = export_by_hand(pi_shaped_database)
    store = PresetDatabase(url=f"sqlite:///{pi_shaped_database}")
    assert store.trustworthy
    after = json.loads(store.export_json(tmp_path / "after.json").read_text())

    assert after["empty"] == before["empty"], "an empty slot is a scan's answer too"

    was, now = grouped(before["presets"]), grouped(after["presets"])
    assert not set(now) - set(was), \
        f"the migration invented presets: {sorted(set(now) - set(was))}"

    placed_names = {key[2] for key in was if key[0] is not None}
    # The names whose star is about to be carried off an addressless row and up
    # onto the placed one. Only UP, and only off an addressless row: two placed
    # rows sharing a name are two real presets and do not share a star.
    rescued = {key[2] for key, rows in was.items()
               if key[0] is None and any(r["favourite"] for r in rows)}
    absorbed = surplus = 0
    for key, originals in was.items():
        bank, name = key[0], key[2]
        survivors = now.get(key, [])

        if bank is not None:
            assert len(survivors) == len(originals) == 1, \
                f"a PLACED row was collapsed: {key} — two banks sharing a name " \
                f"are two real presets, and merging those once lost one"
        elif not survivors:
            # An addressless row may vanish entirely, but ONLY when a placed
            # row already accounts for the preset. Otherwise it was the whole
            # record that the preset exists.
            assert name in placed_names, \
                f"the only record of {name!r} was deleted"
            absorbed += len(originals)
            continue
        else:
            assert len(survivors) == 1, "0006 could not have indexed this"
            surplus += len(originals) - 1

        kept = survivors[0]
        assert {**kept, "favourite": None, "name": None} == \
               {**originals[0], "favourite": None, "name": None}, \
            f"the migration altered a preset it had no business touching: {key}"
        assert kept["favourite"] == (any(o["favourite"] for o in originals)
                                     or (bank is not None and name in rescued)), \
            "a star may be carried off a deleted row; it may never be put out " \
            "or invented"

    # The 40 addressless rows that had a placed twin, and 14 of the 21
    # namesakes — three copies of seven presets, one copy of each surviving.
    assert (absorbed, surplus) == (40, 14)
    assert len(before["presets"]) - len(after["presets"]) == absorbed + surplus


def test_the_gate_leaves_a_database_the_index_accepts(pi_shaped_database):
    """The collapse is not merely tidy — it is the precondition for 0006, and
    a database that still held a duplicate would refuse the index and take the
    whole store down with it."""
    store = PresetDatabase(url=f"sqlite:///{pi_shaped_database}")
    unplaced = [p for p in store.ordered() if not p.placed]
    assert len(unplaced) == 7 + 5, "seven collapsed groups and five orphans"
    assert len({p.name.lower() for p in unplaced}) == len(unplaced)
    assert all(p.favourite for p in unplaced if p.name.startswith("front panel"))


def test_a_hand_added_favourite_column_is_not_a_failure(tmp_path):
    """The Pi's live database is not quite the old schema: `favourite BOOLEAN
    DEFAULT 0` was added there by hand to unstick the app before any of this
    existed. A blind ADD COLUMN raises "duplicate column name" on it, and since
    an unopenable database refuses writes, that would land the appliance with a
    preset browser that cannot record anything."""
    path = tmp_path / "pi.db"
    connection = sqlite3.connect(path)
    connection.executescript(OLD_SCHEMA)
    connection.execute("ALTER TABLE presets ADD COLUMN favourite BOOLEAN DEFAULT 0")
    connection.execute(
        "INSERT INTO presets (bank, program, name, author, tags, macros, favourite)"
        " VALUES (30, 1, 'kept', 'x', '[]', '[]', 1)")
    connection.commit()
    connection.close()

    store = PresetDatabase(url=f"sqlite:///{path}")
    assert store.trustworthy
    assert store.get("kept").favourite is True
    assert revision(path) == head()


# ── A database already at the newest revision ─────────────────────────────────

def test_reopening_at_head_changes_nothing(tmp_path):
    """PresetDatabase is constructed afresh on every idle poll and every
    observation, so this path runs constantly."""
    path = tmp_path / "new.db"
    PresetDatabase(url=f"sqlite:///{path}").record(
        Observation(Source.SCAN, "abyss lands", (30, 0)))
    at_head = revision(path)

    reopened = PresetDatabase(url=f"sqlite:///{path}")
    assert reopened.get("abyss lands") is not None
    assert revision(path) == at_head


def test_being_at_head_does_not_build_the_migration_machinery(tmp_path, monkeypatch):
    """It costs one SELECT against alembic_version. Asserted by making the
    upgrade command explode: if it is reached at all, this fails."""
    path = tmp_path / "new.db"
    PresetDatabase(url=f"sqlite:///{path}")

    from alembic import command
    monkeypatch.setattr(command, "upgrade", lambda *a, **k: pytest.fail(
        "an up-to-date database must not run migrations"))
    monkeypatch.setattr(command, "stamp", lambda *a, **k: pytest.fail(
        "an up-to-date database must not be re-stamped"))
    assert PresetDatabase(url=f"sqlite:///{path}").trustworthy


# ── Failing to migrate is not a crash ─────────────────────────────────────────
# Same rule as failing to open, and for the same reason: the app IS the X
# session on the Pi, so anything raised out of the constructor is a black
# screen rather than an error anyone can read.

def test_an_unknown_revision_makes_the_database_untrustworthy(tmp_path):
    """A database stamped by a newer deploy and then rolled back to this one.
    Alembic cannot find the revision, and guessing would be how a scan gets
    overwritten."""
    path = tmp_path / "future.db"
    connection = sqlite3.connect(path)
    connection.executescript(OLD_SCHEMA)
    connection.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    connection.execute("INSERT INTO alembic_version VALUES ('9999_from_the_future')")
    connection.commit()
    connection.close()

    store = PresetDatabase(url=f"sqlite:///{path}")
    assert store.trustworthy is False


def test_a_missing_alembic_is_reported_rather_than_raised(tmp_path, monkeypatch):
    """The Pi can have the code rsynced without install.sh having been re-run.
    A surface with a dead preset browser says what is wrong; an app that
    refuses to import says nothing at all."""
    import builtins
    real_import = builtins.__import__

    def refuse(name, *args, **kwargs):
        if name.split(".")[0] == "alembic":
            raise ImportError("No module named 'alembic'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", refuse)
    assert PresetDatabase(url=f"sqlite:///{tmp_path / 'x.db'}").trustworthy is False


def test_the_sql_can_be_read_before_it_is_run(tmp_path):
    """`alembic upgrade head --sql` prints the statements instead of executing
    them, which is a reasonable thing to want to do to this database before
    letting anything near it. It also has no connection to inspect, so the
    revisions must not assume one — 0002 asks whether its column already
    exists, and asking is what broke this the first time."""
    import io

    from alembic import command
    from alembic.config import Config

    unopenable = tmp_path / "never-opened.db"
    buffer = io.StringIO()
    config = Config(output_buffer=buffer)
    config.set_main_option("script_location", str(schema.MIGRATIONS))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{unopenable}")
    command.upgrade(config, "head", sql=True)

    printed = buffer.getvalue()
    assert "CREATE TABLE presets" in printed
    assert "ADD COLUMN favourite" in printed
    assert not unopenable.exists(), "--sql must not touch the database"


# ── The model and the migrations must not drift apart ─────────────────────────

@pytest.mark.filterwarnings("ignore:Skipped unsupported reflection")
@pytest.mark.filterwarnings("ignore:autogenerate skipping metadata-specified")
def test_the_migrations_build_exactly_what_the_model_declares(tmp_path):
    """The guard against the mistake this whole mechanism exists to fix:
    someone adds a column to Preset and does not write the revision. Everything
    passes on a developer's machine, because a tmp database is created from the
    model and never migrated at all, and the Pi is what breaks.

    AND IT HAS ONE BLIND SPOT, which the two filters above name rather than
    hide: SQLAlchemy's SQLite dialect cannot reflect an EXPRESSION-BASED index,
    so `uq_addressless_name` is skipped on both sides and compares equal
    whether or not it exists. `test_the_partial_unique_index_is_there_afterwards`
    is what actually asserts it, by reading sqlite_master.
    """
    from alembic.autogenerate import compare_metadata
    from alembic.runtime.migration import MigrationContext

    path = tmp_path / "migrated.db"
    PresetDatabase(url=f"sqlite:///{path}")
    engine = create_engine(f"sqlite:///{path}")
    with engine.connect() as connection:
        difference = compare_metadata(MigrationContext.configure(connection),
                                      Base.metadata)
    engine.dispose()
    assert difference == []


def _one_line(sql: str) -> str:
    """A CREATE INDEX statement with its whitespace and `IF NOT EXISTS` gone.

    The two sides being compared are written by different tools — one by
    SQLAlchemy's compiler, one by hand into a migration — so neither indentation
    nor the defensive clause is a difference worth failing on. Everything that
    decides what the index MEANS survives this: the name, `UNIQUE`, the table,
    the expression and the WHERE.
    """
    return " ".join(sql.replace("IF NOT EXISTS ", "").split())


def test_the_model_DOCUMENTS_the_index_the_chain_actually_creates(tmp_path):
    """`Preset.__table_args__`'s Index builds nothing, and must not drift.

    CAUGHT 2026-08-03 by the test audit: `sqlite_where` could be deleted from
    the model with the whole suite still green. Nothing here calls
    `create_all` — `PresetDatabase.__init__` runs `schema.upgrade()`, so the
    index every database has comes from 0006's raw SQL and from nowhere else,
    and the declaration beside the columns is a comment that happens to be
    executable. 0006's own docstring said the opposite, and gave that
    non-existent path as the reason it needs `IF NOT EXISTS`.

    So the declaration is kept as DOCUMENTATION and joined to the thing that
    does the work, which is the only arrangement that makes it worth having:
    compile the model's Index for SQLite, migrate a real database, and require
    sqlite_master to hold the same statement. Delete `sqlite_where` or
    `unique=True` from the model, or change either side's expression, and this
    is what says so.

    `test_the_partial_unique_index_is_there_afterwards` asks whether the index
    EXISTS. This asks whether the two spellings of it agree — a different
    question, and the one autogenerate is structurally unable to answer, since
    SQLAlchemy's SQLite dialect cannot reflect an expression-based index and
    skips it on both sides.
    """
    from sqlalchemy.dialects import sqlite as sqlite_dialect
    from sqlalchemy.schema import CreateIndex

    path = tmp_path / "declared.db"
    PresetDatabase(url=f"sqlite:///{path}")
    connection = sqlite3.connect(path)
    try:
        built = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='index' AND name=?",
            ("uq_addressless_name",)).fetchone()
    finally:
        connection.close()
    assert built is not None, "0006 did not create the index at all"

    declared = next(index for index in Base.metadata.tables["presets"].indexes
                    if index.name == "uq_addressless_name")
    compiled = str(CreateIndex(declared).compile(
        dialect=sqlite_dialect.dialect()))

    assert _one_line(compiled) == _one_line(built[0]), (
        "the model declares one index and 0006 creates another. The model's "
        "copy builds nothing — it is documentation — so the migration is the "
        "one that is right and the declaration is the one to correct.")


def test_every_revision_is_reachable_from_one_head():
    """Two heads mean two people generated a revision against the same parent,
    and `upgrade head` then fails outright rather than picking one."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    config = Config()
    config.set_main_option("script_location", str(schema.MIGRATIONS))
    assert len(ScriptDirectory.from_config(config).get_heads()) == 1


def test_the_baseline_is_the_revision_an_old_database_is_stamped_at():
    """schema.BASELINE names a revision that has to keep existing; a typo would
    only show up on a machine that has an old database, which is never a
    developer's."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    config = Config()
    config.set_main_option("script_location", str(schema.MIGRATIONS))
    scripts = ScriptDirectory.from_config(config)
    assert scripts.get_revision(schema.BASELINE).down_revision is None


# ── The tests must never migrate the real database ────────────────────────────

def test_migrations_run_against_the_redirected_path(tmp_path):
    """conftest points DB_PATH at tmp for every test. The migration has to
    follow it there — a runner that resolved its own URL would upgrade the
    developer's real database instead, and this data has been destroyed twice
    already."""
    store = PresetDatabase.load()
    assert str(tmp_path) in store.url
    assert revision(tmp_path / "test-only.db") == head()


# ── 0009: the owner's saved settings ──────────────────────────────────────────

def test_the_model_DOCUMENTS_the_setting_index_the_chain_creates(tmp_path):
    """Same arrangement as `uq_addressless_name`'s test above: the model's
    Index builds nothing, so compile it and require sqlite_master to hold the
    same statement 0009's raw SQL wrote. Autogenerate cannot ask — it cannot
    reflect an expression index."""
    from sqlalchemy.dialects import sqlite as sqlite_dialect
    from sqlalchemy.schema import CreateIndex

    path = tmp_path / "settings-index.db"
    PresetDatabase(url=f"sqlite:///{path}")
    connection = sqlite3.connect(path)
    try:
        built = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='index' AND name=?",
            ("uq_setting_name",)).fetchone()
    finally:
        connection.close()
    assert built is not None, "0009 did not create the index at all"

    declared = next(index for index in Base.metadata.tables["preset_settings"].indexes
                    if index.name == "uq_setting_name")
    compiled = str(CreateIndex(declared).compile(dialect=sqlite_dialect.dialect()))

    assert _one_line(compiled) == _one_line(built[0])


def test_0009_is_a_no_op_on_a_database_that_already_has_the_table(tmp_path):
    """A database carrying the table while alembic_version still says 0008 —
    an offline `--sql` run applied by hand — must come up, not refuse writes."""
    path = tmp_path / "half.db"
    PresetDatabase(url=f"sqlite:///{path}")
    connection = sqlite3.connect(path)
    connection.execute("UPDATE alembic_version SET version_num = '0008'")
    connection.commit()
    connection.close()

    store = PresetDatabase(url=f"sqlite:///{path}")
    assert store.trustworthy
    assert revision(path) == head()


def test_0009_downgrades_cleanly_and_leaves_presets_alone(tmp_path):
    from alembic import command
    from alembic.config import Config

    path = tmp_path / "down.db"
    store = PresetDatabase(url=f"sqlite:///{path}")
    store.record(Observation(Source.SCAN, "alenvers", (30, 7)))
    engine = create_engine(f"sqlite:///{path}")
    config = Config()
    config.set_main_option("script_location", str(schema.MIGRATIONS))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "0008")
    engine.dispose()

    connection = sqlite3.connect(path)
    try:
        assert connection.execute(
            "SELECT name FROM sqlite_master WHERE name IN "
            "('preset_settings', 'uq_setting_name')").fetchall() == []
        assert connection.execute("SELECT name FROM presets").fetchall() == [("alenvers",)]
    finally:
        connection.close()
