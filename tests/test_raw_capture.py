################################################################################
# test_raw_capture.py — keeping everything the device said, permanently.
#
# WHAT THIS IS GUARDING. A snapshot is a DECODE, and every improvement to the
# decoder has so far been unable to reach data already gathered: the ~592 dumps
# cached before patch points were understood cannot grow cells retrospectively,
# `ch1_cc` still collapses forty-two of a preset's ninety macro MSBs, and stream
# 19 is in none of the 596 snapshots on the Pi. Each of those cost a
# twenty-minute audible walk of the instrument to recover, or has not been
# recovered at all. Keeping the bytes ends that — so the test that matters most
# in this file is `test_a_stored_capture_decodes_to_the_same_dump`: a capture
# taken today must be re-decodable by a decoder written next year.
#
# BOTH COMMITTED CAPTURES, EVERY TIME. They are real hardware traffic and they
# differ in ways that matter: "fat model d" has 943 messages including keyboard
# pitchwheel and aftertouch mixed into the dump, "the analog" has 686 and is the
# only one carrying stream 19. A round trip that worked for one and not the
# other would be a codec that had learned this project's own fixtures.
################################################################################

import json
import sqlite3
from pathlib import Path

import mido
import pytest
from sqlalchemy import create_engine, inspect, text

from osmose.core.state import snapshot_from_dump
from osmose.store.presets import (
    DOUBLE_MESSAGES,
    RAW_FORMAT,
    STUB_MESSAGES,
    Observation,
    PresetDatabase,
    RawCapture,
    Source,
    pack_raw,
    unpack_raw,
)
from osmose.wire.dump import decode

FIXTURES = Path(__file__).parent / "fixtures"
CAPTURES = ("config-dump-alpha.json",
            "config-dump-beta-formulas.json")


def messages_of(name: str) -> list:
    return [mido.Message.from_bytes(b)
            for b in json.loads((FIXTURES / name).read_text())]


def wire_bytes(messages) -> bytes:
    """The messages as they went down the wire: concatenated, in order.

    THE ONE LINE THE STORE MAY NOT WRITE. `tests/test_layering.py` allows the
    store sqlalchemy, alembic and the logger and nothing else of ours, so it
    cannot import mido and cannot know that a message has bytes. It keeps an
    opaque blob; turning one back into messages is `mido.parse_all`, here.
    """
    return b"".join(bytes(m.bytes()) for m in messages)


def capture_of(name: str, **kwargs) -> RawCapture:
    messages = messages_of(name)
    dump = decode(messages)
    return RawCapture(data=wire_bytes(messages), messages=len(messages),
                      streams=tuple(sorted(dump.streams_seen)),
                      **{"bursts": 1, **kwargs})


@pytest.fixture
def db():
    """A database of its own per test — conftest redirects DB_PATH to tmp."""
    store = PresetDatabase.load()
    store.record(Observation(Source.SCAN, "fat model d", (30, 2)))
    return store


# ── The round trip, against real hardware traffic ─────────────────────────────

@pytest.mark.parametrize("name", CAPTURES)
def test_the_bytes_survive_the_codec(name):
    """pack -> unpack -> parse gives back the very messages, in order."""
    original = messages_of(name)
    again = mido.parse_all(unpack_raw(pack_raw(wire_bytes(original))))
    assert [m.bytes() for m in again] == [m.bytes() for m in original]


@pytest.mark.parametrize("name", CAPTURES)
def test_the_bytes_survive_the_database(db, name):
    """...and the same again through a real SQLite column, which is where a
    codec that only worked in memory would come apart: a BLOB round trip has to
    survive the driver's own idea of what bytes are."""
    original = messages_of(name)
    db.record(Observation(Source.RECALL_ANSWER, "fat model d", (30, 2),
                          raw=capture_of(name)))

    stored = mido.parse_all(db.raw_for(30, 2))
    assert [m.bytes() for m in stored] == [m.bytes() for m in original]


@pytest.mark.parametrize("name", CAPTURES)
def test_a_stored_capture_decodes_to_the_same_dump(db, name):
    """THE WHOLE POINT OF THIS MILESTONE, stated as one assertion.

    A dump decoded from the stored bytes must be indistinguishable from one
    decoded off the wire. That is what makes a decoder improvement a local
    re-decode over this file instead of another twenty minutes of the
    instrument playing to itself — and what would fail, loudly, if the codec
    ever dropped a message, reordered one, or lost a running-status byte.
    """
    live = decode(messages_of(name))
    db.record(Observation(Source.RECALL_ANSWER, "fat model d", (30, 2),
                          raw=capture_of(name)))
    again = decode(mido.parse_all(db.raw_for(30, 2)))

    assert snapshot_from_dump(again) == snapshot_from_dump(live)
    assert again.preset_name == live.preset_name
    assert again.cells == live.cells and again.macros == live.macros
    assert again.formulas == live.formulas


def test_the_capture_that_carries_the_formulas_still_does(db):
    """"the analog" is the only capture with stream 19 in it, and stream 19 is
    in NO snapshot in the library — the device sends it only when `ccFormSel`
    was asked first. If a re-decode could not get it back, the capture run has
    no reason to exist."""
    db.record(Observation(Source.RECALL_ANSWER, "fat model d", (30, 2),
                          raw=capture_of(CAPTURES[1])))
    again = decode(mido.parse_all(db.raw_for(30, 2)))
    assert 19 in again.streams_seen
    assert sorted(again.formulas) == [1] and len(again.formulas[1]) == 79


def test_a_capture_is_smaller_than_the_snapshot_it_was_decoded_into(db):
    """The bytes cost LESS than what the decoder made of them, which is the
    argument for keeping both and the reason this is affordable at all."""
    capture = capture_of(CAPTURES[0])
    packed = pack_raw(capture.data)
    snapshot = json.dumps(snapshot_from_dump(decode(messages_of(CAPTURES[0]))))
    assert len(packed) < len(snapshot)
    assert len(packed) < len(capture.data), "and smaller than the wire"


def test_the_blob_says_which_format_it_is():
    """A stored blob outlives every assumption in the module that wrote it. One
    version byte is what makes changing the format possible without throwing
    away what is already on disk."""
    packed = pack_raw(b"\xbf\x38\x00")
    assert packed[0] == RAW_FORMAT
    with pytest.raises(ValueError, match="format"):
        unpack_raw(bytes([RAW_FORMAT + 7]) + packed[1:])


def test_absent_and_empty_are_different_answers(db):
    """`raw IS NULL` has to keep meaning "never recorded". A reader that could
    not tell that from a zero-length capture would report a library as fully
    captured the moment anything wrote one."""
    assert unpack_raw(None) is None
    assert db.raw_for(30, 2) is None
    with pytest.raises(ValueError, match="never empty"):
        unpack_raw(b"")


def test_an_empty_capture_is_never_written(db):
    """...so the case above cannot arise from this code. Nothing constructs an
    empty capture; refusing it here is what keeps the guarantee."""
    result = db.record(Observation(Source.SCAN, "fat model d", (30, 2),
                                   raw=RawCapture(b"", 0, (), 1)))
    assert result.captured is False
    assert db.raw_for(30, 2) is None


# ── Update, never replace ─────────────────────────────────────────────────────
# The rule is `RawCapture.says_more_than`, and every clause of it exists because
# something real produces it. RAW IS AN ARCHIVE, NOT A MIRROR: `snapshot` is
# what the preset holds now, `raw` is the fullest account the device has ever
# given, so the newer capture does not automatically win.

ANNOUNCEMENT = RawCapture(b"\xbf\x38\x00\xaf\x68\x69", 20, (0,), 1)
CONFIG = RawCapture(b"\xbf\x38\x01" * 3, 650, (0, 1, 5, 6, 12, 14, 15, 20), 1)
WITH_FORMULAS = RawCapture(b"\xbf\x38\x13" * 3, 686,
                           (0, 1, 5, 6, 12, 14, 15, 19, 20), 1)
DOUBLED = RawCapture(b"\xbf\x38\x01" * 6, 1478, (0, 1, 5, 6, 12, 14, 15, 20), 2)


def store(db, capture, source=Source.RECALL_ANSWER):
    return db.record(Observation(source, "fat model d", (30, 2), raw=capture))


def test_nothing_stored_means_anything_is_more(db):
    assert store(db, ANNOUNCEMENT).captured is True


def test_an_announcement_never_overwrites_a_config(db):
    """The owner's rule, and the reason the comparison is on STREAMS rather than
    on size alone: an announcement is a name and nothing else, so a config's
    streams are not a subset of it."""
    store(db, CONFIG)
    assert store(db, ANNOUNCEMENT).captured is False
    assert db.raw_meta_for(30, 2)["messages"] == 650


def test_a_config_supersedes_an_announcement(db):
    store(db, ANNOUNCEMENT)
    assert store(db, CONFIG).captured is True
    assert db.raw_meta_for(30, 2)["messages"] == 650


def test_more_streams_wins_even_when_it_is_shorter(db):
    """A formula-carrying capture says something no dump in this library has
    ever said. Length is the LAST clause, not the first."""
    store(db, CONFIG)
    shorter = RawCapture(WITH_FORMULAS.data, 400, WITH_FORMULAS.streams, 1)
    assert store(db, shorter).captured is True
    assert 19 in db.raw_meta_for(30, 2)["streams"]


def test_a_capture_may_never_lose_a_stream(db):
    """The general form of the announcement rule. A plain configToMidi answer
    arriving after a ccFormSel one must not throw the formulas away."""
    store(db, WITH_FORMULAS)
    assert store(db, CONFIG).captured is False
    assert 19 in db.raw_meta_for(30, 2)["streams"]


def test_LOSING_A_STREAM_IS_REFUSED_EVEN_WHEN_THE_LOSER_IS_LONGER(db):
    """Clause 2 on its own, which no fixture above could isolate.

    MEASURED 2026-08-03: `if theirs - mine: return False` deleted outright —
    the owner's rule, *"an announcement must never overwrite a config"* — and
    all 46 tests in this file PASSED. Every pair above has the message count
    agreeing with the stream rule (an announcement is 20 messages against a
    config's 650), so **clause 5 does clause 2's work by accident** and nothing
    asks what happens when the two disagree.

    They disagree whenever the shorter capture is the richer one, which is not
    hypothetical: `contTxtToMidi` answers in 73 messages carrying stream 1
    alone, and a scan segment can put a doubled 900-message announcement on the
    wire. Held here is a SHORT config carrying stream 20; arriving is a LONG
    announcement carrying neither it nor stream 1.

    Clause 5 would take the longer one and destroy the only account of the
    matrix this library has — and `raw` is an archive rather than a mirror, so
    there is nothing to re-derive it from. That is the one clause whose failure
    loses evidence permanently, which is why it is worth a fixture of its own.
    """
    short_config = RawCapture(b"\xbf\x38\x01" * 3, 100, (0, 1, 20), 1)
    long_announcement = RawCapture(b"\xbf\x38\x00" * 9, 900, (0,), 1)
    assert long_announcement.messages > short_config.messages, (
        "the whole point of this fixture is that the LOSER is longer; without "
        "that, clause 5 refuses it and clause 2 is never consulted")

    store(db, short_config)
    assert store(db, long_announcement).captured is False, (
        "a 900-message announcement displaced a 100-message configuration — "
        "the stream test is gone and length is deciding, so the only account "
        "of the matrix this library holds has been overwritten with one that "
        "does not carry it")
    assert db.raw_meta_for(30, 2)["streams"] == [0, 1, 20]


def test_a_doubled_capture_does_not_displace_a_clean_one(db):
    """Two bursts in one collection hold MORE messages and the same streams, so
    without the burst clause the bank-34 fault would overwrite every clean
    capture it met — a bigger blob that is worth less."""
    store(db, CONFIG)
    assert store(db, DOUBLED).captured is False
    assert db.raw_meta_for(30, 2)["bursts"] == 1


def test_a_clean_capture_displaces_a_doubled_one(db):
    store(db, DOUBLED)
    assert store(db, CONFIG).captured is True
    assert db.raw_meta_for(30, 2)["bursts"] == 1


def test_more_messages_wins_when_nothing_else_separates_them(db):
    store(db, CONFIG)
    longer = RawCapture(CONFIG.data + b"\xbf\x38\x7f", 840, CONFIG.streams, 1)
    assert store(db, longer).captured is True
    assert db.raw_meta_for(30, 2)["messages"] == 840


def test_recapturing_the_same_thing_writes_nothing(db):
    """What makes the capture script resumable: a re-run over a library it has
    already walked has nothing to do, and says so."""
    assert store(db, CONFIG).captured is True
    assert store(db, CONFIG).captured is False


def test_an_observation_with_no_capture_cannot_blank_one(db):
    """The same protection `snapshot` has, and by the same mechanism: absence is
    a type, not a guard somebody has to remember."""
    store(db, CONFIG)
    db.record(Observation(Source.SCAN, "fat model d", (30, 2), author="rescan"))
    assert db.raw_meta_for(30, 2)["messages"] == 650


def test_a_capture_is_stamped(db):
    store(db, CONFIG)
    assert db.raw_meta_for(30, 2)["at"].endswith("+00:00")


def test_the_meta_says_everything_the_rule_needs_without_the_blob(db):
    """The comparison must never touch the deferred column: reading it to see
    whether a capture exists would fetch ~1.7KB off the card on every write."""
    store(db, WITH_FORMULAS)
    meta = db.raw_meta_for(30, 2)
    assert set(meta) == {"format", "at", "messages", "bursts", "streams", "bytes"}
    assert meta["bytes"] == len(WITH_FORMULAS.data)


# ── ...and it stays out of everything that would carry it somewhere costly ────

def test_a_capture_alone_is_not_a_change(db):
    """`changed` drives a full reload of a several-hundred-item model. The
    browser displays no bytes."""
    result = store(db, CONFIG)
    assert result.captured is True and result.changed is False


def test_the_capture_is_not_on_a_row_and_not_in_the_export(db, tmp_path):
    """`Row` reaches Qt several hundred at a time; the export exists to be read
    by eye, and 609 blobs of compressed MIDI would end that."""
    store(db, CONFIG)
    row = db.at(30, 2)
    assert not hasattr(row, "raw")
    assert "raw" not in row.to_dict()

    path = tmp_path / "export.json"
    db.export_json(path)
    assert "raw" not in path.read_text()


def test_importing_json_does_not_blank_a_capture(db, tmp_path):
    """A restore comes from the file that exists to protect this data. It must
    not be the thing that destroys the one part of it a re-read cannot rebuild
    cheaply."""
    store(db, CONFIG)
    path = tmp_path / "export.json"
    db.export_json(path)
    db.import_json(path)
    assert db.raw_meta_for(30, 2)["messages"] == 650


def test_the_library_query_does_not_fetch_the_capture(db):
    """`ordered()` names its eight columns, so a new large column costs it
    nothing. Asserted by asking SQLAlchemy what it emitted rather than by
    timing, which would be a flaky test of the same fact."""
    from sqlalchemy import event

    store(db, CONFIG)
    seen = []

    def watch(connection, cursor, statement, *rest):
        seen.append(statement)

    event.listen(db._engine, "before_cursor_execute", watch)
    try:
        db.ordered()
    finally:
        event.remove(db._engine, "before_cursor_execute", watch)

    library = " ".join(s for s in seen if "FROM presets" in s)
    assert library, "the library was not read at all"
    assert "presets.raw" not in library and "presets.snapshot" not in library


# ── The questions the whole library is asked, answered by SQLite ──────────────

@pytest.fixture
def library(db):
    """Four presets in two banks, with the four states that matter."""
    db.record(Observation(Source.SCAN, "captured", (30, 0),
                          snapshot={"messages": 650}, raw=CONFIG))
    db.record(Observation(Source.SCAN, "with formulas", (30, 1),
                          snapshot={"messages": 686}, raw=WITH_FORMULAS))
    db.record(Observation(Source.SCAN, "stub", (31, 0),
                          snapshot={"messages": 20}))
    db.record(Observation(Source.SCAN, "doubled", (31, 1),
                          snapshot={"messages": 1478}))
    db.record(Observation(Source.SCAN, None, (31, 2)))       # an empty slot
    return db


def test_slots_without_a_capture_is_the_resume_query(library):
    assert library.slots_without_raw() == [(30, 2), (31, 0), (31, 1)]
    assert library.slots_without_raw(banks=(31,)) == [(31, 0), (31, 1)]


def test_an_empty_slot_is_not_something_to_capture(library):
    """There is nothing in it to record, so a capture run must not stop there."""
    assert (31, 2) not in library.slots_without_raw()


def test_a_slot_holding_only_an_announcement_still_needs_capturing(db):
    """`record()` keeps an announcement when there is nothing at all — it is
    data, and the rule is not to throw data away — but twenty messages are a
    name, not a configuration. A resume that counted one as done would leave the
    library looking complete while it was not."""
    db.record(Observation(Source.SCAN, "fat model d", (30, 2), raw=ANNOUNCEMENT))
    assert db.raw_meta_for(30, 2)["messages"] == 20, "kept, all the same"
    assert db.slots_without_raw() == [(30, 2)]

    db.record(Observation(Source.SCAN, "fat model d", (30, 2), raw=CONFIG))
    assert db.slots_without_raw() == []


def test_slots_missing_a_stream_counts_never_captured_as_missing(library):
    """The formulas question, and the right list to hand a run that is filling
    one specific gap."""
    missing = library.slots_missing_stream(19)
    assert (30, 1) not in missing, "this one has stream 19"
    assert (30, 0) in missing and (31, 0) in missing


def test_the_stub_and_the_double_are_both_findable(library):
    """Neither reads as broken — a stub is a real announcement and a doubled row
    has the right name and sound values — so both have to be found by counting.
    The counting is an index scan on a generated column."""
    assert library.stub_slots() == [(31, 0)]
    assert library.doubled_slots() == [(31, 1)]


def test_the_generated_columns_are_computed_by_the_database(library):
    """Not written by this code, so they cannot drift from the JSON they come
    from. Asked through a second connection, behind SQLAlchemy's back."""
    path = library.url.removeprefix("sqlite:///")
    connection = sqlite3.connect(path)
    try:
        rows = dict(connection.execute(
            "SELECT program, snapshot_messages FROM presets WHERE bank = 30"))
        assert rows[0] == 650 and rows[1] == 686
        assert connection.execute(
            "SELECT count(*) FROM presets WHERE raw_messages IS NULL"
        ).fetchone()[0] == 4, "two captured, four not — including the empty slot"
    finally:
        connection.close()


def test_both_generated_columns_are_indexed(library):
    path = library.url.removeprefix("sqlite:///")
    connection = sqlite3.connect(path)
    try:
        names = {row[1] for row in connection.execute("PRAGMA index_list(presets)")}
        assert {"ix_presets_snapshot_messages", "ix_presets_raw_messages"} <= names
        plan = connection.execute(
            "EXPLAIN QUERY PLAN SELECT bank, program FROM presets "
            "WHERE snapshot_messages < 100").fetchall()
        assert any("ix_presets_snapshot_messages" in str(step) for step in plan), \
            "the index has to be USED, not merely present"
    finally:
        connection.close()


def test_the_stub_query_is_answered_by_the_index_and_not_by_a_scan(library):
    """THE PLAN, NOT THE RESULT, and that is the point of the test.

    Measured: adding `bank IS NOT NULL` to this query, or an `ORDER BY bank,
    program`, makes SQLite prefer the SLOT index — and it then has to evaluate
    `json_extract` over every one of 609 five-kilobyte snapshots to test the
    condition. 0.006ms becomes 8.6ms and NOTHING ABOUT THE ANSWER CHANGES, so
    the only way to notice is to ask what the plan was.
    """
    from sqlalchemy import event

    emitted = []

    def watch(connection, cursor, statement, parameters, *rest):
        emitted.append((statement, parameters))

    event.listen(library._engine, "before_cursor_execute", watch)
    try:
        library.stub_slots()
    finally:
        event.remove(library._engine, "before_cursor_execute", watch)

    statement, parameters = emitted[-1]
    connection = sqlite3.connect(library.url.removeprefix("sqlite:///"))
    try:
        plan = " ".join(str(step) for step in connection.execute(
            "EXPLAIN QUERY PLAN " + statement, parameters).fetchall())
    finally:
        connection.close()
    assert "ix_presets_snapshot_messages" in plan, plan
    assert "SCAN presets" not in plan, plan


def test_health_answers_the_whole_library_in_one_statement(library):
    health = library.health()
    assert health["presets"] == 5 and health["snapshots"] == 4
    assert health["stubs"] == 1 and health["doubled"] == 1
    assert health["captures"] == 2
    assert health["raw_messages"] == 650 + 686
    assert health["raw_bytes"] > 0


def test_patch_points_are_counted_by_the_database(db):
    """`cells` is a JSON object keyed "row,col", so counting its members is
    `json_each` — one statement over the library where Python has to parse
    every snapshot to reach the same answer."""
    snapshot = snapshot_from_dump(decode(messages_of(CAPTURES[1])))
    db.record(Observation(Source.SCAN, "the analog", (32, 0), snapshot=snapshot))
    counts = db.patch_point_counts()
    assert counts[(32, 0)] == len(snapshot["cells"]) == 25


def test_the_thresholds_bracket_a_real_dump():
    """A guard on the two constants themselves: a real configuration dump has to
    sit between them, or `stub_slots` and `doubled_slots` would be reporting on
    healthy rows."""
    for name in CAPTURES:
        count = len(messages_of(name))
        assert STUB_MESSAGES < count < DOUBLE_MESSAGES


# ── What the store may not know ───────────────────────────────────────────────

def test_the_store_keeps_a_capture_it_cannot_read():
    """THE SHAPE THE LAYERING RULE FORCES, said as behaviour rather than as an
    import check — `test_layering.py` already walks every import in the package
    and would fail first.

    The store may reach sqlalchemy, alembic and the logger, and nothing else of
    ours: it cannot know what a MIDI message is. So a capture is opaque bytes
    plus whatever the caller who decoded them chose to say, and the store's own
    rule has to work on nothing but that. Anything at all round-trips.
    """
    nonsense = RawCapture(b"not midi at all", 4, (1, 20), 1)
    assert unpack_raw(pack_raw(nonsense.data)) == nonsense.data
    assert nonsense.says_more_than({"streams": [1], "messages": 2}), \
        "the rule reads what it was TOLD, never the bytes"


# ── 0007, against a database that already has rows in it ──────────────────────
# The case that matters is never the empty one. The Pi holds 609 presets and 596
# cached dumps behind a scan that costs twenty audible minutes to rebuild, and
# `--autogenerate` would have emitted `nullable=False` with no server default,
# which SQLite refuses on a populated table — and which would in any case turn
# "never recorded" into "recorded as nothing".

BEFORE_0007 = "0006"


def at_revision(path, revision: str):
    """A database migrated to one particular revision and no further."""
    from alembic import command
    from alembic.config import Config

    from osmose.store import schema

    engine = create_engine(f"sqlite:///{path}")
    config = Config()
    config.set_main_option("script_location", str(schema.MIGRATIONS))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)
    return engine


@pytest.fixture
def older_database(tmp_path):
    """A database at the revision before this one, holding a preset and the
    cached dump that preset loads with — the shape the Pi's is in."""
    path = tmp_path / "older.db"
    engine = at_revision(path, BEFORE_0007)
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO presets (bank, program, name, author, tags, macros,"
            " favourite, snapshot, snapshot_at)"
            " VALUES (31, 7, 'flip tube', 'E.E', '[\"CL\"]', '[\"delayFB\"]', 1,"
            "         '{\"messages\": 650}', '2026-07-30T10:00:00+00:00')"))
    engine.dispose()
    return path


def version_of(path) -> str:
    connection = sqlite3.connect(path)
    try:
        return connection.execute(
            "SELECT version_num FROM alembic_version").fetchone()[0]
    finally:
        connection.close()


def test_an_older_database_is_upgraded_by_opening_it(older_database):
    """There is no shell on the appliance to type `alembic upgrade` into.

    Asserts the SCRIPT DIRECTORY's own head, not a literal "0007" —
    `test_every_revision_is_reachable_from_one_head`'s own idiom — because
    this test's job is "opening upgrades all the way," not "opening stops
    at any one particular revision." A hardcoded "0007" went stale the
    moment 0008 (`formulas`) existed; querying Alembic directly means it
    never can again.
    """
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    from osmose.store import schema

    assert version_of(older_database) == BEFORE_0007
    store = PresetDatabase(url=f"sqlite:///{older_database}")
    assert store.trustworthy
    config = Config()
    config.set_main_option("script_location", str(schema.MIGRATIONS))
    [head] = ScriptDirectory.from_config(config).get_heads()
    assert version_of(older_database) == head


def test_the_rows_and_their_snapshots_survive(older_database):
    store = PresetDatabase(url=f"sqlite:///{older_database}")
    row = store.at(31, 7)
    assert (row.name, row.author, row.favourite) == ("flip tube", "E.E", True)
    assert store.snapshot_for(31, 7) == {"messages": 650}


def test_an_existing_row_has_no_capture_rather_than_an_empty_one(older_database):
    """ABSENT, NOT EMPTY. Every row that already exists simply has not been
    recorded yet, and the resume query has to be able to say so."""
    store = PresetDatabase(url=f"sqlite:///{older_database}")
    assert store.raw_for(31, 7) is None
    assert store.raw_meta_for(31, 7) is None
    assert store.slots_without_raw() == [(31, 7)]


def test_the_generated_column_reads_the_snapshot_that_was_already_there(
        older_database):
    """The point of computing it rather than writing it: rows that predate the
    column are covered by it the moment it exists, with nothing rewritten."""
    store = PresetDatabase(url=f"sqlite:///{older_database}")
    assert store.health()["snapshots"] == 1
    assert store.stub_slots() == [] and store.doubled_slots() == []


def test_opening_it_twice_is_not_a_failure(older_database):
    """A virtual generated column is invisible to `PRAGMA table_info`, so a
    settled-check that used it would think the column was missing and try to add
    it again — `duplicate column name`, and a store that refuses every write."""
    PresetDatabase(url=f"sqlite:///{older_database}")
    again = PresetDatabase(url=f"sqlite:///{older_database}")
    assert again.trustworthy
    assert again.at(31, 7).name == "flip tube"


def test_the_new_columns_are_all_there_and_match_the_model(older_database):
    from osmose.store.presets import Base

    PresetDatabase(url=f"sqlite:///{older_database}")
    engine = create_engine(f"sqlite:///{older_database}")
    columns = {c["name"] for c in inspect(engine).get_columns("presets")}
    engine.dispose()
    assert {"raw", "raw_meta", "raw_messages", "snapshot_messages"} <= columns
    assert columns == {c.name for c in Base.metadata.tables["presets"].columns}


def test_going_back_down_keeps_the_index_the_rebuild_would_drop(older_database):
    """MEASURED, NOT FEARED. A batch rebuild copies the table through a
    replacement built from what SQLAlchemy can REFLECT, and it cannot reflect an
    expression-based partial index — so 0006's `uq_addressless_name` disappears
    on the way down, and since 0006 stays stamped nothing would ever put it
    back. The ceiling on addressless duplicates would be gone."""
    from alembic import command
    from alembic.config import Config

    from osmose.store import schema

    PresetDatabase(url=f"sqlite:///{older_database}")
    engine = create_engine(f"sqlite:///{older_database}")
    config = Config()
    config.set_main_option("script_location", str(schema.MIGRATIONS))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, BEFORE_0007)
    engine.dispose()

    connection = sqlite3.connect(older_database)
    try:
        names = {row[1] for row in connection.execute("PRAGMA index_list(presets)")}
        assert "uq_addressless_name" in names
        assert connection.execute(
            "SELECT name FROM presets").fetchone()[0] == "flip tube"
    finally:
        connection.close()


def test_raw_authoritative_bypasses_says_more_than(tmp_path):
    """A caller that already knows a new capture is an improvement can say
    so directly, rather than losing to the fewer-bursts heuristic — the
    exact situation the unified capture tool's formula chase produces:
    more formulas chased means more bursts, which the generic comparison
    would otherwise read as WORSE."""
    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'raw_auth.db'}")

    # A big single-burst-looking capture stored first — plausible values,
    # not tied to any one formula count.
    first = RawCapture(data=b"\x01" * 500, messages=500,
                       streams=(0, 1, 5, 6, 12, 14, 15, 19, 20), bursts=1)
    db.record(Observation(Source.SCAN, "raw auth test", (30, 40),
                          snapshot={"preset_name": "raw auth test"}, raw=first))

    # A capture with MORE bursts (more formulas chased) but otherwise the
    # same streams set — says_more_than() alone would reject this as
    # "more bursts, same streams" (its own "fewer bursts wins" rule).
    fuller = RawCapture(data=b"\x02" * 900, messages=900,
                        streams=(0, 1, 5, 6, 12, 14, 15, 19, 20), bursts=5)

    without_override = db.record(Observation(
        Source.SCAN, "raw auth test", (30, 40),
        snapshot={"preset_name": "raw auth test"}, raw=fuller))
    assert not without_override.captured, (
        "control: without the override, says_more_than() should still "
        "reject a more-bursts-same-streams capture, confirming the test "
        "fixture actually exercises the heuristic this task bypasses")

    with_override = db.record(Observation(
        Source.SCAN, "raw auth test", (30, 40),
        snapshot={"preset_name": "raw auth test"}, raw=fuller,
        raw_authoritative=True))
    assert with_override.captured, (
        "raw_authoritative=True must store the fuller capture even though "
        "says_more_than() alone would have rejected it")

    stored = db.raw_for(30, 40)
    assert stored == b"\x02" * 900


def test_raw_authoritative_default_is_false_and_unused_by_existing_callers(tmp_path):
    """Every existing call site constructs Observation without naming this
    field — confirm the default keeps their behaviour identical (a capture
    that says_more_than() would reject is still rejected)."""
    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'raw_auth_default.db'}")
    big = RawCapture(data=b"\x01" * 500, messages=500,
                     streams=(0, 1, 5, 6, 12, 14, 15, 19, 20), bursts=1)
    db.record(Observation(Source.SCAN, "default test", (30, 41),
                          snapshot={"preset_name": "default test"}, raw=big))

    smaller = RawCapture(data=b"\x02" * 100, messages=100,
                         streams=(0, 1, 5, 6, 12, 14, 15, 20), bursts=1)
    result = db.record(Observation(Source.SCAN, "default test", (30, 41),
                                   snapshot={"preset_name": "default test"},
                                   raw=smaller))
    assert not result.captured
    assert db.raw_for(30, 41) == b"\x01" * 500
