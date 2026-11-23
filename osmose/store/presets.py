################################################################################
# presets.py — the preset name database.
#
# WHY A LOCAL DATABASE AT ALL: preset names cannot be read in bulk from an
# Osmose. The protocol appears to offer it — ccTask sysToMidi (39) and
# userToMidi (32), bracketed by begin/endSysNames — and the Osmose does answer
# both. But what comes back is `s_AnlysName` (stream 27), one entry per
# ccAnlysSlot, and on this device all 128 are EMPTY. They are analysis slots,
# not presets. So the only way to learn a name is to LOAD the preset and ask
# what the device now holds: a few hundred loads at ~2s each, audible
# throughout. That is expensive to rebuild, and it has been lost twice.
#
# WHY SQL, AND WHY AN ORM. Both losses had the same shape. Some caller held the
# entire database in memory and wrote all of it back, so a stale copy replaced
# a fresher one; and a read that failed produced a silently-empty database that
# the next write made permanent. Neither is expressible now: there is no
# write-the-whole-thing operation, a scan commits one row per slot inside a
# transaction, and a database that could not be opened refuses writes outright.
# SQLAlchemy rather than the sqlite3 module so that moving to another backend
# stays a URL rather than a rewrite — see default_url().
#
# The shape of the table is versioned, in Alembic revisions under
# device/migrations/, and opening the store applies whatever it is missing —
# see schema.py. create_all() used to be enough and is not: it creates missing
# TABLES and never alters one that exists, so adding `favourite` broke every
# database that already had rows in it.
#
# ONE WRITE PATH. v1 had two, and they addressed a preset differently: observe()
# matched by NAME because a dump never says where it came from, _upsert() by
# SLOT because that is what a scan knows. Nothing reconciled them, so the same
# preset could become two rows — 61 of the Pi's 670 did — and _absorb_unplaced()
# repaired the damage AFTER the write. In v2 there is one entry point,
# `record(Observation)`, the identity rule is stated once in its docstring, and
# the disease is refused by the schema: `uq_addressless_name` is a partial
# unique index that caps addressless rows at one per name, for ever.
#
# ...AND THE BYTES, NOT ONLY WHAT WE MADE OF THEM. `snapshot` is the DECODED
# dump, so every improvement to the decoder has been unable to reach data
# already gathered: the ~592 dumps cached before patch points were understood
# cannot grow cells retrospectively, and the same thing is true right now, twice
# over — `ch1_cc` is keyed by CC number, so forty-two of a preset's ninety macro
# MSBs are destroyed at decode time, and stream 19 appears in NONE of the 596
# snapshots on the Pi because the device only sends it when `ccFormSel` was
# asked first. The decoder has been wrong three times and will be again. `raw`
# keeps what the device actually said, so the next correction is a re-decode
# over this file rather than a twenty-minute audible walk of the instrument.
#
# THE STORE DOES NOT KNOW WHAT A MIDI MESSAGE IS, and that is a rule rather than
# an omission: `tests/test_layering.py` allows this layer sqlalchemy, alembic
# and the logger, and nothing else of ours — a store that could import the
# protocol codec is a store the protocol codec can be refactored into
# corrupting. So `raw` is an opaque byte string, exactly as it arrived and in
# the order it arrived, and the few facts the store has to COMPARE captures on
# travel beside it in `raw_meta`, worked out by the caller that decoded them.
# Turning those bytes back into messages is `mido.parse_all`, one line, in the
# layer that is allowed to say it.
################################################################################

import json
import os
import zlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    Computed,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    create_engine,
    func,
    select,
    text,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    undefer,
)

from ..log import logger
from . import schema

log = logger("presets")

REPO_ROOT = Path(__file__).resolve().parents[2]
DB_NAME = "preset_database.db"


def _data_dir() -> Path:
    """The directory the database lives in.

    v1 DERIVED THIS FROM THE SOURCE TREE and nothing else, which is a
    deployment liability rather than a bug: it means the data a user cannot
    rebuild without half an hour of audible scanning sits inside the directory
    a deploy rsyncs over. It survives only because deploy.sh carries an
    `--exclude '*.db'` that has to be remembered.

    So the search order, most explicit first:

    1. OSMOSE_DATA_DIR — say exactly where, for a packaged install.
    2. The XDG data directory, IF A DATABASE IS ALREADY THERE. Checked ahead of
       the repo so that an installed copy wins over a checkout that happens to
       be on the same machine.
    3. The repo, IF A DATABASE IS ALREADY THERE or this is a git checkout. This
       is the development fallback, and it is also what keeps the Pi's existing
       scan reachable: the deployed tree has no .git but does hold the
       database, beside the code, where v1 put it.
    4. The XDG directory, created on demand. What a fresh install gets.

    (OSMOSE_DB_URL is not consulted here — it names a whole URL rather than a
    directory, may point at something that is not SQLite at all, and is applied
    by default_url() below.)
    """
    explicit = os.environ.get("OSMOSE_DATA_DIR")
    if explicit:
        return Path(explicit).expanduser()

    home = os.environ.get("XDG_DATA_HOME")
    xdg = (Path(home).expanduser() if home else Path.home() / ".local" / "share") / "osmose"
    if (xdg / DB_NAME).exists():
        return xdg
    if (REPO_ROOT / DB_NAME).exists() or (REPO_ROOT / ".git").exists():
        return REPO_ROOT
    return xdg


DB_PATH = _data_dir() / DB_NAME
# The plain-text copy that lives in git. SQLite is a good store and a poor
# diff, and this data has already had to be read by eye — a scan writing one
# preset into 371 slots was obvious at a glance in JSON and would not have been
# in a binary file.
#
# IT IS COMMITTED, DIFFED AND READ BY EYE — in the PRIVATE osmose-data
# repository since 2026-09-28, not in this one: the library is the vendors'
# factory presets, named and credited, and this tree is published without it.
# `_data_repo()` finds that checkout beside this one, or wherever OSMOSE_DATA
# points; with neither, the export falls back to the repo root, which
# .gitignore keeps out of git.


def _data_repo() -> Path | None:
    """The private osmose-data checkout, if there is one.

    `OSMOSE_DATA` says exactly where; otherwise `../osmose-data` beside this
    tree — which on the Pi is `~/osmose-data`, the directory the database
    already lives in, so an export there lands next to what it was made from.
    None when there is neither, which is what a public clone has.
    """
    explicit = os.environ.get("OSMOSE_DATA")
    if explicit:
        return Path(explicit).expanduser()
    # A worktree under `.worktrees/<name>` (CLAUDE.md § Conventions) looks
    # beside the MAIN checkout, where the data repository actually is.
    for root in (REPO_ROOT, REPO_ROOT.parents[1] if REPO_ROOT.parent.name == ".worktrees" else None):
        if root is not None and (root.parent / "osmose-data").is_dir():
            return root.parent / "osmose-data"
    return None


DATA_REPO = _data_repo()
EXPORT_PATH = (DATA_REPO or REPO_ROOT) / "preset_database.json"

#: `gen_preset_archive.py export`'s output — one JSON per preset plus an
#: index — and everything that reads it. The same rule, the same reason.
PRESET_ARCHIVE = (DATA_REPO or REPO_ROOT) / "presets"


def default_url(path: Path | None = None) -> str:
    """Where the database lives, as a URL.

    Overridable with OSMOSE_DB_URL, so pointing this at Postgres is
    configuration rather than a rewrite. That portability is the whole reason
    for an ORM over the sqlite3 module.

    DB_PATH is read from the module at call time rather than bound as a
    default argument, and the test suite depends on it: conftest patches that
    one attribute so nothing in the suite can reach the real database. A
    `from .presets import DB_PATH` anywhere, or a default of `path=DB_PATH`
    here, would bind the original value at import and slip straight past it.
    """
    return os.environ.get("OSMOSE_DB_URL") or f"sqlite:///{Path(path or DB_PATH)}"


def _make_room_for(url: str) -> None:
    """Create the directory a SQLite file is about to be opened in.

    Needed only because the data directory can now be one that does not exist
    yet — SQLite creates a missing FILE and never a missing DIRECTORY, so a
    fresh install resolving to ~/.local/share/osmose would otherwise fail to
    open, mark itself untrustworthy and present as a dead preset browser.
    Anything that is not a local SQLite path is left alone.
    """
    prefix = "sqlite:///"
    if not url.startswith(prefix) or url == prefix:
        return
    Path(url[len(prefix):]).parent.mkdir(parents=True, exist_ok=True)


# The Osmose's own bank map, which is the MAINBOARD's rather than the
# EaganMatrix's categories: 0-29 are playlists, 30-34 factory and expansion.
# Banks 90-94 were once believed to hold the user presets; on this device they
# are not addressable at all, and scanning them fabricated 371 rows. CLAUDE.md
# has the detail.
FACTORY_BANKS = (30, 31, 32, 33, 34)
ALL_BANKS = FACTORY_BANKS
PLAYLIST_BANKS = tuple(range(30))
PROGRAMS_PER_BANK = 128


# The longest a setting's name may be, which is `preset_settings.name`'s width.
# SQLite would store more and enforce nothing, so the store trims to it.
SETTING_NAME_MAX = 48


def _now() -> str:
    """When a snapshot was taken, as ISO-8601 UTC to the second.

    A string rather than a DateTime column so it is JSON-serialisable with no
    encoder, sorts as text into chronological order, and reads correctly by eye.
    UTC always: the Pi has no keyboard to set a timezone from and this is
    compared against nothing but itself.
    """
    return datetime.now(UTC).replace(microsecond=0).isoformat()


class UntrustedDatabase(RuntimeError):
    """Raised rather than write to a database that could not be opened."""


# ── The raw capture: everything the device said, verbatim ─────────────────────
# One version byte, then zlib. The byte is not decoration: a stored blob outlives
# every assumption in this file, and a format that cannot say which format it is
# can only be changed by throwing away what is already written. zlib's own header
# would serve as an accidental marker; an explicit one says so on purpose.
#
# Measured on the two committed captures: 943 messages pack to 2,751 bytes and
# compress to 1,671; 686 messages to 2,057 and 1,144. That is SMALLER than the
# decoded snapshot of the same dump (4,831 and 6,276 bytes) — the thing the
# decoder threw information away to produce costs more to keep than the thing it
# was made from, which is the whole argument for keeping the bytes.
RAW_FORMAT = 1

#: 6 rather than 9. On this data they are byte-for-byte identical (measured on
#: both captures) and 6 is the faster of the two, so 9 would be a cost with no
#: return.
RAW_COMPRESSION = 6

#: Under this many messages a dump is an ANNOUNCEMENT, not a configuration. A
#: preset load is two bursts — ~20 messages saying which preset is coming, then
#: ~620-840 saying what it holds. A snapshot this small in the library is a stub
#: that was filed instead of the real thing; see CLAUDE.md.
STUB_MESSAGES = 100

#: ...and above this many it is TWO bursts in one collection. Measured on the
#: Pi 2026-08-01: banks 30-33 have median 672-682 messages per snapshot and
#: bank 34, rescanned that morning, has median 1,478 with an identical stream
#: set and the same 72 matrix pokes. Both bursts landed in one capture. Nothing
#: about such a row looks wrong — the name matches, the values are sound — so it
#: has to be findable by counting rather than by reading.
DOUBLE_MESSAGES = 1200


def pack_raw(data: bytes) -> bytes:
    """Compress a capture for storage. `data` is the bytes, exactly as sent."""
    return bytes([RAW_FORMAT]) + zlib.compress(bytes(data), RAW_COMPRESSION)


def unpack_raw(blob: bytes | None) -> bytes | None:
    """The bytes back, or None when this preset has no capture.

    NONE AND EMPTY ARE DIFFERENT ANSWERS. None means the device has never been
    recorded for this preset; a capture that exists always holds at least one
    message, because `record()` refuses an empty one. A reader that cannot tell
    the two apart would report a library as fully captured the moment anything
    wrote a zero-length blob.
    """
    if blob is None:
        return None
    if not blob:
        raise ValueError("a stored raw capture is never empty")
    version, body = blob[0], bytes(blob[1:])
    if version != RAW_FORMAT:
        raise ValueError(f"raw capture format {version}, expected {RAW_FORMAT}")
    return zlib.decompress(body)


@dataclass(frozen=True)
class RawCapture:
    """What the device said for one preset, and the little the store must know
    about it to decide whether it is worth more than what is already stored.

    `data` is OPAQUE HERE. The store may not import mido or the wire codec — see
    the header — so the three facts beside it are supplied by the caller that
    decoded the burst, at no extra cost, because that caller had them anyway.

    `bursts` IS THE BOUNDARY, and it is stored because a capture whose
    boundaries are wrong is a capture that cannot be re-decoded reliably, which
    would defeat the entire point of keeping it. A configuration dump ends with
    one channel-16 program change, so a clean capture has exactly one; a capture
    with two is an announcement and a config that landed in the same collection,
    and a re-decode can still split it on the terminator IF it is told to expect
    the split.
    """

    data: bytes
    messages: int
    streams: tuple[int, ...] = ()
    bursts: int = 1

    def says_more_than(self, held: dict | None) -> bool:
        """Whether this capture supersedes the one already stored.

        RAW IS AN ARCHIVE, NOT A MIRROR — and that is the whole of the rule.
        `snapshot` is what the preset holds NOW and every substantive dump
        replaces it. `raw` is the FULLEST account the device has ever given, so
        the newer capture does not automatically win: one that says strictly
        less is refused rather than written over the top.

        In order, and each clause exists because something real produces it:

        1. **Nothing stored — anything is more.**
        2. **A capture may never LOSE a stream.** This is the owner's rule
           ("an announcement must never overwrite a config") in its general
           form: an announcement carries the name stream and nothing else, so a
           config's streams are not a subset of it and it is refused.
        3. **More streams wins.** The formulas case: stream 19 arrives only when
           `ccFormSel` was sent first, so a capture carrying it says something
           no dump in this library has ever said, even if it is shorter.
        4. **Fewer bursts wins.** A doubled capture holds MORE messages and the
           same streams, so without this clause the bank-34 fault would displace
           every clean capture it met — a bigger blob that is worth less.
        5. **More messages wins**, and failing that nothing is written. So
           re-running the capture script over a library it has already walked
           writes nothing at all, which is what makes it resumable.
        """
        if not held:
            return True
        mine, theirs = set(self.streams), set(held.get("streams") or ())
        if theirs - mine:
            return False
        if mine - theirs:
            return True
        held_bursts = int(held.get("bursts") or 1)
        if self.bursts != held_bursts:
            return self.bursts < held_bursts
        return self.messages > int(held.get("messages") or 0)

    def meta(self, at: str) -> dict:
        """What travels beside the blob, as JSON.

        ONE JSON COLUMN RATHER THAN FOUR SMALL ONES, deliberately. `bursts` was
        added the day the doubled captures were found and the next thing the
        decoder learns will want another field; a JSON column absorbs that
        without a migration, where a column per fact needs one each. The ONE
        field bulk queries filter on — `messages` — is lifted back out into a
        generated column with an index, so asking costs nothing. See `Preset`.
        """
        return {"format": RAW_FORMAT, "at": at, "messages": int(self.messages),
                "bursts": int(self.bursts), "streams": sorted(self.streams),
                "bytes": len(self.data)}


class Base(DeclarativeBase):
    pass


class Preset(Base):
    """One slot, or one preset whose slot is not yet known.

    `name` is NULL for a slot that WAS scanned and holds nothing. That is the
    distinction a resumed scan runs on: a row means "we have looked here", so
    the gaps are not retried forever, and no row at all means unscanned.

    `bank` and `program` are NULL for a preset learned from a config dump,
    which reports what is loaded but never where it came from — the only
    ccBankH in a real capture is 126, the edit buffer.
    """

    __tablename__ = "presets"

    # NOTE THE ANNOTATION STYLE, and note that its REASON HAS EXPIRED.
    # SQLAlchemy RESOLVES these at mapping time rather than reading them as
    # text, so deferring them buys nothing — which is why `Optional` is spelt
    # out here instead of `int | None`. That mattered when the Pi ran Python
    # 3.9 and PEP 604 unions did not exist at runtime: the app crash-looped
    # there while passing every test on a developer machine.
    #
    # Both machines are 3.14 now and `int | None` would work. Left as it is
    # because changing the annotation style of a mapped class is a change to
    # what SQLAlchemy infers, and this is a schema at revision 0007 with a
    # 640-row database behind it — not a place to make a cosmetic edit. The
    # comment is kept for the same reason: the next reader should know this is
    # deliberate and not an oversight.
    id: Mapped[int] = mapped_column(primary_key=True)
    bank: Mapped[Optional[int]] = mapped_column(Integer, index=True, default=None)
    program: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    name: Mapped[Optional[str]] = mapped_column(String(64), index=True, default=None)
    author: Mapped[str] = mapped_column(String(64), default="")
    # JSON rather than side tables: SQLAlchemy maps it onto each backend's own
    # JSON type, so this stays portable without normalising a fixed six-element
    # list of macro labels into rows of its own.
    tags: Mapped[List] = mapped_column(JSON, default=list)
    macros: Mapped[List] = mapped_column(JSON, default=list)
    slider_macro: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    # OURS, not the device's. Favourites are not in the Haken protocol in any
    # form — no flag, no tag, nothing — and the Osmose's own starred presets
    # live in its browser where nothing can read them. This is a column in our
    # database, which is the only place it can be.
    favourite: Mapped[bool] = mapped_column(Boolean, default=False)
    # The last config dump this preset answered a recall with, whole. It is the
    # only account of what its controls are actually SET to — the columns above
    # are all names — and the device takes ~1.4s to send one, which is exactly
    # how long the surface used to show the previous preset's knobs and FX.
    #
    # `snapshot_at` is an ISO-8601 UTC string rather than a DateTime: it is
    # JSON-serialisable with no encoder, sorts correctly as text, reads properly
    # by eye in a diff, and sidesteps the naive/aware datetime question that
    # nothing else in this codebase has had to answer.
    snapshot: Mapped[Optional[dict]] = mapped_column(JSON, default=None)
    snapshot_at: Mapped[Optional[str]] = mapped_column(String(32), default=None)

    # ...AND THE BYTES THE SNAPSHOT WAS MADE FROM. A snapshot is a decode, and a
    # decode is a claim; this is the evidence. Every improvement to the decoder
    # so far has been unable to reach data already gathered — the cells, the
    # macro fractions, and right now the extended macro MSBs and stream 19 —
    # because what was kept was the reading rather than the reading matter.
    #
    # DEFERRED, and that is load-bearing rather than tidy. `_locate` selects a
    # whole `Preset` on every write and a scan does that 640 times; the browser
    # asks for the entire library. Neither wants ~1.7KB of compressed MIDI per
    # row, and a column that is loaded only when it is named cannot be dragged
    # onto either path by somebody adding a field to `Row`.
    raw: Mapped[Optional[bytes]] = mapped_column(LargeBinary, default=None,
                                                 deferred=True)
    # The facts about that capture: format, when, how many messages, how many
    # BURSTS, and which streams. See `RawCapture.meta` for why they are one JSON
    # column, and `says_more_than` for what reads them.
    raw_meta: Mapped[Optional[dict]] = mapped_column(JSON, default=None)

    # EACH DISTINCT FORMULA THIS PRESET USES THAT HAS ACTUALLY BEEN READ —
    # `{"<selector>": {"macros": {...}, "config": {...}}, ...}`, string keys
    # (JSON has no integer ones). A formula the preset's OWN cells reference
    # but that has never had its stream 19 asked for is simply ABSENT, never
    # a placeholder — "absent, not zero" is the same discipline `dump.
    # formula_macros` already keeps for one block. NOT reused from
    # `snapshot["formulas"]`, which already technically has room for this:
    # `snapshot` is deliberately excluded from `_comparable()`, `Row` and the
    # export (see the trap below), all places a "how many presets use a
    # non-none macro" query would need to reach — a dedicated, DECODED column
    # is queryable without any of that, in the shape a caller actually wants
    # rather than the raw stream-19 ids `snapshot` would hand back.
    # `0008_formula_macros.py` is the migration; nullable, no server default,
    # the same reason `raw`/`raw_meta` are.
    formulas: Mapped[Optional[dict]] = mapped_column(JSON, default=None)

    # ── Two questions asked of every row at once, answered by SQLite ──────
    # GENERATED, VIRTUAL, INDEXED. Both are already in the table, inside a JSON
    # blob, and both are asked ACROSS THE WHOLE LIBRARY rather than of one row:
    # "which cached dumps are stubs", "which slots still have no capture",
    # "how much has this cost". Answered in Python that is 609 blobs loaded and
    # parsed — 48ms here and several times that on the Pi. As an indexed
    # generated column it is an index scan and 0.07ms, and it CANNOT DRIFT from
    # the JSON it is computed from, which a column written alongside could.
    #
    # VIRTUAL rather than STORED because SQLite's ALTER TABLE will only add a
    # virtual one, and because the value is recomputed from a column in the same
    # row: there is nothing to gain by writing it down twice.
    #
    # NULL WHERE THERE IS NOTHING, which is what makes "never captured"
    # (`raw_messages IS NULL`) a different question from "captured, and small"
    # — the distinction every reader of this pair needs and the reason the
    # migration adds them nullable with no default.
    snapshot_messages: Mapped[Optional[int]] = mapped_column(
        Integer, Computed("json_extract(snapshot, '$.messages')", persisted=False),
        index=True, nullable=True)
    raw_messages: Mapped[Optional[int]] = mapped_column(
        Integer, Computed("json_extract(raw_meta, '$.messages')", persisted=False),
        index=True, nullable=True)

    # DECLARED AFTER THE COLUMNS because the second entry names one of them.
    __table_args__ = (
        # Identity is the SLOT. Two banks may hold the same preset name and
        # both must survive.
        UniqueConstraint("bank", "program", name="uq_preset_slot"),
        # AND THE CEILING ON ADDRESSLESS ROWS: at most one per name, ever.
        #
        # THIS DECLARATION IS DOCUMENTATION AND BUILDS NOTHING, which is worth
        # stating because it reads exactly like the line that does. Nothing in
        # this repository calls `create_all` — `PresetDatabase.__init__` runs
        # `schema.upgrade()`, so every database including the tmp file every
        # test builds gets this index from revision 0006's raw SQL and from
        # nowhere else. CAUGHT 2026-08-03 by the test audit: `sqlite_where`
        # could be deleted from here with nothing in the suite noticing, and
        # 0006's own comment claimed the opposite about why it needs `IF NOT
        # EXISTS`. It is kept because the constraint belongs where the columns
        # are — a reader of this model should not have to go and find a
        # migration to learn that addressless rows are capped — and it is
        # joined to the thing that does the work by
        # `test_the_model_DOCUMENTS_the_index_the_chain_actually_creates`,
        # which compiles this declaration and compares it against what
        # sqlite_master holds after a real migration. A declaration that claims
        # to be load-bearing and is not is worse than none.
        #
        # This is what makes v1's `_absorb_unplaced` impossible rather than
        # merely unnecessary. `uq_preset_slot` cannot help — SQLite holds every
        # (NULL, NULL) to be distinct, so there was no limit at all on how many
        # addressless copies of one preset could pile up, and 61 of the Pi's
        # 670 presets reached exactly that state. A PARTIAL index (`WHERE bank
        # IS NULL`) leaves placed rows alone, so the factory and expansion banks
        # may go on sharing names; a FUNCTIONAL one (`lower(name)`) matches the
        # case-insensitive lookup `_by_name` does, because a dump's spelling of
        # a name and a scan's differ in case often enough to matter.
        #
        # `lower(NULL)` is NULL and SQLite holds NULLs in a unique index to be
        # distinct, so any number of addressless rows with no name is still
        # allowed. Nothing writes one; it is recorded so the absence of a
        # constraint there is not read as an oversight.
        #
        # SQLite's `lower()` FOLDS ASCII ONLY, where Python's `str.lower()`
        # folds the whole of Unicode — so `_by_name` and this index would
        # disagree about a name with an accent in it, and two rows differing
        # only in the case of an É would be allowed. It cannot arise here: a
        # preset name comes off the wire through `close_text()`, which decodes
        # as ASCII, and `haken.encode_name` drops everything else rather than
        # mangling it. Written down because the day that stops being true is
        # not a day anybody will be thinking about an index.
        Index("uq_addressless_name", func.lower(name), unique=True,
              sqlite_where=text("bank IS NULL"),
              postgresql_where=text("bank IS NULL")),
    )

    @property
    def placed(self) -> bool:
        return self.bank is not None and self.program is not None

    def _comparable(self) -> tuple:
        # `favourite` is deliberately absent: it is ours, and a dump saying
        # nothing about it must never look like a change worth writing.
        return (self.name, self.author, tuple(self.tags or []),
                tuple(self.macros or []), self.slider_macro, self.bank, self.program)


class PresetSetting(Base):
    """One saved setting: a named state the owner captured against a preset.

    OURS, like `Preset.favourite` and for the same reason — the protocol has no
    such concept, so this table is the only place the answer can be kept. That
    is why `record()` never writes here and a scan cannot reach it: a setting
    belongs to a PLACED row (`save_setting` refuses an unplaced slot), and the
    row is updated in place by every later observation, so the setting follows
    the slot.

    `state` is OPAQUE to the store. The caller that built it owns its shape, and
    the store's whole promise is to hand back what it was given — string keys
    included, because JSON has no others.

    THE UNIQUE INDEX IS DOCUMENTATION AND BUILDS NOTHING, as `Preset`'s is:
    revision 0009's raw SQL creates `uq_setting_name`, and
    `test_the_model_DOCUMENTS_the_setting_index_the_chain_creates` is what
    keeps the two spellings identical. `ondelete="CASCADE"` is the same kind of
    statement: SQLite only honours it under `PRAGMA foreign_keys=ON`, which
    nothing here sets, so the reads JOIN to `presets` and a dangling row is
    invisible instead of wrong.
    """

    __tablename__ = "preset_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    preset_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("presets.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(SETTING_NAME_MAX), nullable=False)
    state: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # ISO-8601 UTC strings, `_now()`'s format, for `snapshot_at`'s reasons.
    created_at: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False, default="")

    __table_args__ = (
        Index("uq_setting_name", "preset_id", func.lower(name), unique=True),
    )



class Source(Enum):
    """Who is speaking about a preset, and therefore how much they may say.

    The distinction is authority, not provenance for its own sake. A scan and
    the dump answering a recall are the device's fresh and COMPLETE account of
    a preset — six macro labels, tags, author, the lot — so an empty field in
    one of those means the preset genuinely has nothing there, and writing it
    is correct. A front-panel change and a JSON restore are partial by nature,
    so an empty field means "I was not told", and writing it would erase what
    something better-informed had already established.

    IT IS HALF THE RULE AND NOT ALL OF IT. "The device's fresh and COMPLETE
    account" is a claim about the SPEAKER, and a speaker with every right to be
    believed can still hand over half a sentence: an announcement and its
    configuration can land in one collection, and the result carries stream 20
    — full `RECALL_ANSWER` authority — with a control text cut off after the
    tags. `Observation.truncated_text` is the other half, asked of the
    statement rather than of who made it.

    `FORMULA_READ` IS A FIFTH, NARROWER CASE: a `scan_formula_macros.py`-style
    read is neither a front-panel change nor a JSON restore, but it is
    exactly as PARTIAL as either — it states one preset's own formulas and
    NOTHING about name, author, tags or macro labels, because those were
    already established by an earlier, ordinary scan. Reusing `FRONT_PANEL`
    for this would have been a working shortcut (identical `overwrites`
    behaviour) but a dishonest label for something that never touched the
    panel; a fifth member says what the observation actually is.
    """

    SCAN = "scan"
    RECALL_ANSWER = "recall answer"
    FRONT_PANEL = "front panel"
    IMPORT = "import"
    FORMULA_READ = "formula read"

    @property
    def overwrites(self) -> bool:
        """Whether an empty field from this source may blank a full one."""
        return self in (Source.SCAN, Source.RECALL_ANSWER)


@dataclass(frozen=True)
class Observation:
    """One statement about one preset. The ONLY thing `record()` accepts.

    `name` is None with a slot to mean "this slot was scanned and holds
    nothing" — a positive fact rather than an absence, which is what stops a
    resumed scan retrying every gap for ever. `name` is None with no slot at
    all is a statement about nothing and `record()` ignores it.

    `slot` is None for anything learned from a config dump we did not ask for:
    a dump reports what is loaded and never where it came from, and the only
    ccBankH in a real capture is 126, the edit buffer.
    """

    source: Source
    name: str | None
    slot: tuple[int, int] | None
    author: str = ""
    tags: tuple[str, ...] = ()
    macros: tuple[str, ...] = ()
    slider_macro: int | None = None
    # OURS, NOT THE DEVICE'S, and therefore restricted at construction rather
    # than ignored at the write. The Haken protocol has no favourite flag in
    # any form and the Osmose's own starred presets live in its browser where
    # nothing can read them, so a rescan that cleared a star would destroy the
    # only copy of it. An IMPORT is the one observation that legitimately
    # carries one; the other way in is `set_favourite`, which is a user command
    # and not an observation of anything. Silently dropping a `favourite` on a
    # SCAN would be this project's signature failure — a write that looks like
    # it happened — so it raises.
    favourite: bool | None = None
    snapshot: dict | None = None
    # Everything the device said, verbatim, if the caller kept it. None means
    # "I have nothing to say about the bytes" and NEVER "there were none" —
    # exactly as `snapshot` does, and for the same reason: `import_json` and
    # every enriching observation come through here carrying neither, and a
    # write that treated absence as emptiness would blank the one thing in this
    # table that cannot be re-derived from anything else.
    raw: RawCapture | None = None
    # One formula's own macros/config, keyed by selector (int, coerced to
    # string on write — see `Preset.formulas`'s own comment). None means "I
    # read nothing new about this preset's formulas" — the ordinary case,
    # since reading one costs a real `ccFormSel`+`configToMidi` round trip and
    # most observations never ask. `PresetDatabase._store_formulas` MERGES
    # this into whatever the row already held rather than replacing it: a
    # scan that reads formula 5 today must not erase formula 3 read
    # yesterday, so THIS is the one field on this dataclass that is additive
    # rather than authoritative-per-source.
    formulas: dict[int, dict] | None = None
    # A caller-side override for `_store_raw`'s `says_more_than()` comparison.
    # THE COMPARISON CANNOT SEE "HOW MANY FORMULAS", ONLY "HOW MANY BURSTS" —
    # a capture with more formula reads chained onto it has more bursts by
    # construction, which `says_more_than`'s "fewer bursts wins" rule (built
    # to reject the historical bank-34 double-burst fault) would read as
    # WORSE rather than better. A caller that already ran its own
    # completeness check before capturing — the unified capture tool's own
    # chase loop — sets this to skip the heuristic and write unconditionally.
    # Defaults to False so every existing caller keeps today's behaviour.
    raw_authoritative: bool = False

    def __post_init__(self) -> None:
        if self.favourite is not None and self.source is not Source.IMPORT:
            raise ValueError(
                f"a {self.source.value} observation may not carry `favourite`: "
                f"the star is ours and the device has no opinion about it. "
                f"Use PresetDatabase.set_favourite() for a user command.")
        if self.slot is not None:
            slot = tuple(self.slot)
            if len(slot) != 2:
                raise ValueError(f"a slot is (bank, program), got {self.slot!r}")
            # Normalised so `[30, 2]` and `(30, 2)` are the same observation.
            # Two records that mean the same thing and do not compare equal is
            # how a test passes against a value the store never saw.
            object.__setattr__(self, "slot", slot)

    @property
    def clean_name(self) -> str | None:
        """The name as it will be stored: stripped, and None when empty."""
        return (self.name or "").strip() or None

    @property
    def truncated_text(self) -> bool:
        """Whether this is a FRAGMENT of the control text rather than all of it.

        THE THREE FACETS ARE ONE FIELD ON THE WIRE. The six macro labels, the
        tag list and the author all travel in `s_ConText`, in that order, and a
        preset change transmits it TWICE — once inside the ~20-message
        announcement, cut off after the tags, and once inside the ~650-message
        configuration, whole:

            announcement  'C=CL_PA_FM_LP_SE'
            configuration 'i=timbre_timbre … C=CL_PA_FM_LP_SE … A=G.Bonneau'

        So an observation that states the TAGS and states neither an author nor
        a single macro label is that field cut short. It is the one shape in
        which a truncated text has anything to say at all — a truncation before
        the `C=` says nothing and cannot contradict anybody.

        THIS IS INFERRED FROM WHAT THE OBSERVATION HOLDS, not from where it came
        from, and that is the whole point: `Source` answers *how much authority
        does the speaker have*, and it cannot answer *how much did this
        particular statement contain*. The two come apart in a measured case —
        `tests/fixtures/corpus/poll-recall-collision-b30p07.json` (off the tree since 2026-09-28: the private osmose-data repository's fixtures/, and git history) holds an
        810-message dump that carries stream 20, and therefore full
        `RECALL_ANSWER` authority, with the ANNOUNCEMENT's truncated text on it
        because both bursts landed in one collection. Judged by its source alone
        it would blank the author and all six macro labels and file the short
        tag list; judged by what it holds, it enriches and cannot contradict.

        THE ONE THING IT CANNOT SEE: a preset whose control text is genuinely
        nothing but a tag list — no author, no macro labels — reads as
        truncated, so a scan of it could never blank a stale author. No such
        preset exists in the 609-row library or in Haken's 529 factory
        archives, and the failure is in the safe direction: it keeps a credit
        rather than losing one.
        """
        return bool(self.tags) and not self.author and not any(self.macros)


@dataclass(frozen=True)
class RecordResult:
    """What `record()` did.

    `changed` and `fresh` are DELIBERATELY SEPARATE and mean different things.
    `changed` is "something the browser displays is different", and it is what
    makes the surface rebuild a several-hundred-item model; a snapshot is
    values, the browser shows none of them, and the idle poll brings a fresh
    dump every ten seconds whose values drift constantly. Folding the two
    together would rebuild the whole preset model every ten seconds for a
    difference nobody can see. The commit still has to happen, which is what
    `fresh` is for.
    """

    row: Row | None                # None only for an observation about nothing
    changed: bool = False
    fresh: bool = False            # a snapshot was written
    absorbed: int = 0              # addressless rows merged into a placed one
    # A raw capture was written. A THIRD ANSWER RATHER THAN A WIDER `fresh`,
    # for the same reason `fresh` is not `changed`: the two can disagree in both
    # directions. A capture that says less than the stored one is refused while
    # its snapshot is still written, and a re-run of the capture script over a
    # library it has already walked writes neither — which is how it reports
    # that it had nothing to do rather than pretending it did work.
    captured: bool = False
    # A NEW formula was merged in. Separate from `changed`/`fresh` for the
    # identical reason those two are separate from each other: the browser
    # shows none of this, and re-reading a formula the row already held
    # writes nothing, same shape as `captured`.
    learned_formula: bool = False


@dataclass
class Row:
    """A detached copy of one preset, for handing to Qt.

    The UI outlives any session and touching an expired ORM instance raises, so
    nothing mapped ever leaves this module.
    """

    name: str = ""
    bank: int | None = None
    program: int | None = None
    author: str = ""
    tags: list = field(default_factory=list)
    macros: list = field(default_factory=list)
    slider_macro: int | None = None
    favourite: bool = False

    @property
    def placed(self) -> bool:
        return self.bank is not None and self.program is not None

    def to_dict(self) -> dict:
        return {"bank": self.bank, "program": self.program, "name": self.name,
                "author": self.author, "tags": list(self.tags),
                "macros": list(self.macros), "slider_macro": self.slider_macro,
                "favourite": self.favourite}


@dataclass(frozen=True)
class SettingRow:
    """A detached copy of one saved setting, with the slot it belongs to.

    `bank` and `program` come from the preset row it is joined to, which is how
    a caller addresses a setting without holding a preset id. `state` is the
    caller's own dict, returned as stored and never interpreted here. Frozen,
    since it is handed to Qt and compared in tests; the dict inside is a copy
    nobody else holds.
    """

    id: int
    bank: int
    program: int
    name: str
    state: dict
    updated_at: str


def _detach(row: Preset) -> Row:
    return Row(name=row.name or "", bank=row.bank, program=row.program,
               author=row.author or "", tags=list(row.tags or []),
               macros=list(row.macros or []), slider_macro=row.slider_macro,
               favourite=bool(row.favourite))


class PresetDatabase:
    """The store. Every method commits; nothing is held back for a later save."""

    def __init__(self, url: str | None = None, trustworthy: bool = True):
        self.url = url or default_url()
        self.trustworthy = trustworthy
        self._engine = None
        if not trustworthy:
            return
        try:
            _make_room_for(self.url)
            self._engine = create_engine(self.url, future=True)
            # Migrating on open is what stops a deploy needing a command run by
            # hand on a machine that has no keyboard; schema.py says why.
            schema.upgrade(self._engine)
        except (SQLAlchemyError, schema.MigrationFailed, OSError) as error:
            # Never stop the surface from starting; refuse to WRITE instead. A
            # database left half-migrated is exactly as unsafe to write to as
            # one that would not open at all, so both land here.
            #
            # OSError joins them because _make_room_for() may now have to
            # create the data directory, and a read-only home is one more way
            # to arrive at a store that cannot be written — not a reason for a
            # black screen.
            log.error("cannot open %s: %s", self.url, error)
            self.trustworthy = False
            self._engine = None

    @classmethod
    def load(cls, path: Path | None = None) -> PresetDatabase:
        """Kept as the name every caller already uses."""
        return cls(url=default_url(path))

    def _session(self) -> Session:
        if not self.trustworthy or self._engine is None:
            raise UntrustedDatabase("the preset database could not be opened")
        return Session(self._engine, future=True)

    # ── Writing ──────────────────────────────────────────────────────────

    def record(self, obs: Observation) -> RecordResult:
        """Write one observation. THE ONLY WRITE PATH INTO THIS TABLE.

        THE IDENTITY RULE, in order:

        1. **A slot given means the row IS the slot.** Upsert by
           `(bank, program)` — that is the preset's address and nothing else
           competes with it. Then merge the at-most-one ADDRESSLESS row holding
           the same `lower(name)` into it: `favourite` is OR-ed across and the
           addressless row is deleted. That is the front-panel-then-scan
           sequence, which is how the duplicates arose in the first place.

        2. **No slot means match by NAME, placed rows first.** Two banks
           legitimately share names — the factory and expansion banks overlap —
           so a placed match is ENRICHED and never re-addressed; guessing which
           of two slots a nameless dump came from is how one of them gets lost.
           With no placed match it is the unique addressless row, and failing
           that a new addressless insert.

        `uq_addressless_name` is what makes step 1's merge a ≤1-row operation
        performed INSIDE the write, rather than v1's repair performed after it.

        AUTHORITY IS THE SOURCE'S, AND COMPLETENESS IS THE OBSERVATION'S OWN.
        `SCAN` and `RECALL_ANSWER` overwrite, because they are the device's
        fresh and complete account of a preset; `FRONT_PANEL` and `IMPORT`
        enrich, and never overwrite something with nothing. The one exception is
        an empty-slot statement — see `_apply`.

        ...AND A TRUNCATED CONTROL TEXT IS DEMOTED WHOEVER SENT IT, as of
        2026-08-02. The rule used to be the source's alone, and "enrich, never
        overwrite something with nothing" was not what the code did: it
        overwrote something with something DIFFERENT. Measured by importing the
        tracked 670-row export into an in-memory store — the export lists placed
        rows first, so each of the 61 addressless rows lands SECOND and wins,
        and 53 of them were learned from a ~20-message announcement whose
        `s_ConText` stops after the tags. Four placed rows lost tag codes on
        every restore, from the very file that exists to protect the data:
        `dubby reeds` OG and CN, `kinell` and `mafrila` OG, `synky` A. One
        gained three onto an empty row (`bitcrush keys`), which is enrichment
        and is kept.

        WHAT DID NOT CHANGE IS THE FRONT-PANEL PATH, which is why the rule is
        completeness and not address. A preset change learned from the
        instrument's own panel arrives as a configuration — author, six macro
        labels and the whole tag line — so it is whole, it enriches exactly as
        it did, and a preset the library has never seen is still learned by name
        with no address. What it can no longer do is shorten a tag list it only
        half read. `Observation.truncated_text` states how that is recognised
        and what it cannot see.

        THE SNAPSHOT IS WRITTEN ONLY WHEN PRESENT AND DIFFERENT. A JSON restore
        carries no snapshots at all, so `Observation.snapshot` is None and the
        cached dumps are safe BY TYPE. v1 got the same protection from an
        `if "snapshot" in data` guard buried inside `_upsert` — correct, load
        bearing, and completely invisible: it was the only thing standing
        between `import_json` and blanking every cached dump in the database,
        from the very file that exists to protect them.

        THE RAW CAPTURE IS UPDATED, NEVER REPLACED WHOLESALE. It has an
        authority rule of its own and it is NOT the source's, because it is not
        a statement about what the preset is — it is the evidence, and evidence
        is judged on how much of it there is. A capture supersedes the stored
        one only when it says MORE: it may not lose a stream, more streams beat
        fewer, fewer bursts beat more, and more messages beat fewer. So an
        announcement can never overwrite a config whoever sent it, a
        formula-carrying capture displaces one without stream 19 even though it
        is shorter, and an identical re-capture writes nothing. The whole rule
        is `RawCapture.says_more_than`, stated once, with the reason for each
        clause beside it.
        """
        # A dump that named nothing, arriving with no slot to file it against,
        # is a statement about no preset. There is nothing to write and nothing
        # to report; saying so here keeps the case out of every branch below.
        if obs.clean_name is None and obs.slot is None:
            return RecordResult(None)

        with self._session() as session:
            row, created = self._locate(session, obs)
            before, star = row._comparable(), bool(row.favourite)
            self._apply(row, obs)
            absorbed = (self._merge_addressless(session, row)
                        if obs.slot is not None and row.name else 0)
            # A MOVED STAR IS A CHANGE, and it has to be asked about separately
            # because `_comparable()` deliberately leaves `favourite` out — a
            # dump that says nothing about it must never look like a change
            # worth writing. Only two things can move it: an IMPORT, and a
            # merge rescuing one off a row about to be deleted. Both are real,
            # both show in the browser, and neither would have COMMITTED at all
            # if this were folded into the trap that keeps dumps quiet.
            changed = (created or row._comparable() != before
                       or bool(row.favourite) != star)
            fresh = self._store_snapshot(row, obs.snapshot)
            captured = self._store_raw(row, obs.raw, force=obs.raw_authoritative)
            learned_formula = self._store_formulas(row, obs.formulas)
            if changed or fresh or absorbed or captured or learned_formula:
                session.commit()
            return RecordResult(_detach(row), changed, fresh, absorbed,
                                captured, learned_formula)

    @classmethod
    def _locate(cls, session: Session, obs: Observation) -> tuple[Preset, bool]:
        """The row this observation is about, and whether it had to be made."""
        if obs.slot is not None:
            bank, program = obs.slot
            row = session.scalar(select(Preset).where(Preset.bank == bank,
                                                      Preset.program == program))
            if row is not None:
                return row, False
            row = Preset(bank=bank, program=program)
            session.add(row)
            return row, True

        row = cls._by_name(session, obs.clean_name or "")
        if row is not None:
            return row, False
        row = Preset()
        session.add(row)
        return row, True

    @staticmethod
    def _apply(row: Preset, obs: Observation) -> None:
        """Copy an observation's fields onto a row, at its source's authority.

        TWO QUESTIONS, NOT ONE, and until 2026-08-02 only the first was asked.
        `Source` says how much authority the SPEAKER has — a scan and a recall
        answer are the device's complete account of a preset, so an empty field
        in one of those is a fact and writing it is right. `truncated_text`
        says how much this particular STATEMENT contained, which no source can
        answer, and the two come apart in both directions: an announcement can
        arrive at full authority (the poll/recall collision in the corpus) and
        a front-panel change can arrive whole.

        A FRAGMENT MAY FILL A GAP AND MAY NOT CONTRADICT. That is the rule for
        the three facets `s_ConText` carries, whoever sent them: a truncated
        text never blanks an author or a macro label it did not mention, and
        its tag list is written only onto a row that has none. See
        `record()` for the measurement that changed this.

        `name` and `slider_macro` are NOT `s_ConText` — the name is stream 0
        and the slider link is a stream-20 poke — so truncation says nothing
        about either and neither is guarded here.
        """
        name = obs.clean_name
        if obs.slot is not None:
            row.bank, row.program = obs.slot

        # AN EMPTY SLOT IS A POSITIVE STATEMENT, not an absence, so it lands
        # whatever said it. "This slot was scanned and holds nothing" is the
        # fact that stops a resumed scan retrying every gap for ever, and the
        # `empty` list of a JSON export exists to carry exactly it. It carries
        # no text at all, so it is never a fragment and always blanks.
        empty_slot = obs.slot is not None and name is None
        whole_text = not obs.truncated_text

        if obs.source.overwrites or empty_slot:
            row.name = name
            row.slider_macro = obs.slider_macro
        else:
            if name:
                row.name = name
            if obs.slider_macro is not None:
                row.slider_macro = obs.slider_macro

        if whole_text and (obs.source.overwrites or empty_slot):
            row.author = obs.author or ""
            row.tags = list(obs.tags)
            row.macros = list(obs.macros)
        else:
            if obs.author:
                row.author = obs.author
            # ENRICHMENT IS ALLOWED AND CONTRADICTION IS NOT, and the asymmetry
            # is deliberate rather than an oversight. A tag list this row does
            # not have is the only account of it there is, and `bitcrush keys`
            # in the tracked export is exactly that case — an addressless
            # announcement holding `KY LF NO` against a placed row holding
            # none. A tag list it DOES have was read from a fuller text, and a
            # shorter one is a different claim about the preset rather than a
            # partial one: the `C=` line is transmitted complete, so there is
            # no "and possibly more" in the encoding for a fragment to be
            # appealing to. Same reasoning as the partial-dump comparator's
            # `disagrees` against its `missing`.
            if obs.tags and (whole_text or not row.tags):
                row.tags = list(obs.tags)
            if obs.macros and any(obs.macros):
                row.macros = list(obs.macros)

        # Restricted to IMPORT by Observation.__post_init__, so there is no
        # second place for that rule to drift out of step with this one.
        if obs.favourite is not None:
            row.favourite = bool(obs.favourite)

    @staticmethod
    def _store_snapshot(row: Preset, snapshot: dict | None) -> bool:
        """Keep a dump against this preset. Reports whether it was worth writing.

        An identical snapshot is not rewritten: the idle poll re-reads the
        device every ten seconds and the answer is usually the same one, and
        this is a ~3KB blob per row on a Pi writing to an SD card.
        """
        if snapshot is None or snapshot == row.snapshot:
            return False
        row.snapshot = snapshot
        row.snapshot_at = _now()
        return True

    @staticmethod
    def _store_raw(row: Preset, capture: RawCapture | None, *,
                   force: bool = False) -> bool:
        """Keep the bytes a preset answered with. Reports whether it wrote.

        THE COMPARISON NEVER TOUCHES `row.raw`. That column is deferred, so
        reading it here to see whether one exists would fetch ~1.7KB off the
        card on every write and undo the point of deferring it. `raw_meta` is a
        few dozen bytes, is loaded with the row, and holds everything the
        decision needs — which is why the facts travel beside the blob rather
        than only inside it.

        An EMPTY capture is nothing to say, not a statement that the device was
        silent. Nothing constructs one; refusing it here is what keeps
        `raw IS NULL` meaning "never recorded" for ever.

        `force` skips the `says_more_than()` comparison entirely — for a
        caller (the unified capture tool) that already decided, before ever
        touching the instrument, that this capture is needed. See
        `Observation.raw_authoritative`'s own comment for why the generic
        heuristic cannot be trusted for that caller's capture shape.
        """
        if capture is None or not capture.data or capture.messages <= 0:
            return False
        if not force and not capture.says_more_than(row.raw_meta):
            return False
        row.raw = pack_raw(capture.data)
        row.raw_meta = capture.meta(_now())
        return True

    @staticmethod
    def _store_formulas(row: Preset, formulas: dict[int, dict] | None) -> bool:
        """Merge newly-read formulas into whatever this preset already held.
        Reports whether anything changed. UNION, NEVER REPLACE.

        This is the one field in this whole module that behaves this way —
        every other one is authoritative-per-source (`Source.overwrites`) or
        "newer wins" (`_store_snapshot`) or "more wins" (`_store_raw`).
        Formulas are neither: reading formula 5 today says NOTHING about
        whether formula 3, read yesterday, is still correct — it almost
        certainly still is, since a formula's own configuration only changes
        via the one write path this codebase's own panel gates behind a held
        read matching the browsed selector — so blanking it because today's
        observation did not mention it would be exactly the "silent empty
        field" failure `Source.overwrites` exists to prevent for every OTHER
        column, applied here by a different route.

        Re-reading a formula this row ALREADY has is a plain dict comparison
        away from a no-op write — an identical block changes nothing and
        reports no change, the same "do not write what did not change"
        discipline `_store_snapshot` already keeps.
        """
        if not formulas:
            return False
        held = dict(row.formulas or {})
        changed = False
        for selector, block in formulas.items():
            key = str(int(selector))
            if held.get(key) != block:
                held[key] = block
                changed = True
        if not changed:
            return False
        row.formulas = held
        return True

    @staticmethod
    def _by_name(session: Session, name: str) -> Preset | None:
        # Placed rows first, so a name that exists both placed and unplaced
        # resolves to the one with an address.
        return session.scalars(
            select(Preset)
            .where(func.lower(Preset.name) == name.lower())
            .order_by(Preset.bank.is_(None), Preset.bank, Preset.program)).first()

    @staticmethod
    def _merge_addressless(session: Session, row: Preset) -> int:
        """Claim the ADDRESSLESS row holding this name, and drop it.

        This is the second half of identity rule 1, and it is the whole of what
        `_absorb_unplaced` used to be — except that it now runs against a table
        where `uq_addressless_name` guarantees there is AT MOST ONE such row.
        v1 could make no such promise, so the same function was a repair with
        no ceiling on how much there was to repair.

        `favourite` comes across because it is ours alone and the deleted row
        is the only place it could have been. Everything else is the device's
        own account of itself, and the row being kept has just been given the
        fresher copy.

        ONLY THE ADDRESSLESS COPY GOES. Two PLACED rows sharing a name are two
        real presets — merging those once lost one of them — which is why the
        index is partial and this query says `bank IS NULL`.
        """
        # No `id !=` guard, deliberately: `row` is placed — the caller checked —
        # so `bank IS NULL` cannot match it. An id comparison would be worse
        # than redundant here, because a row just handed to session.add() has
        # id None until it is flushed, and `id != NULL` is NULL in SQL, which
        # matches nothing and would have silently merged only pre-existing rows.
        #
        # Read as a list rather than as one row so this is still correct against
        # a database opened before 0006 created the index. It is expected to
        # find one or none.
        twins = session.scalars(
            select(Preset).where(Preset.bank.is_(None),
                                 Preset.name.is_not(None),
                                 func.lower(Preset.name) == row.name.lower())).all()
        for twin in twins:
            row.favourite = bool(row.favourite or twin.favourite)
            session.delete(twin)
        return len(twins)

    # ── Reading, and the one field the user owns ─────────────────────────

    def set_favourite(self, bank: int, program: int, on: bool) -> None:
        """The explicit user command, and the only write that is not a record().

        It is not an observation of anything: nobody told us this, the owner
        decided it. `Observation.__post_init__` refuses `favourite` from every
        source but IMPORT precisely so that this stays the only way a star
        moves under a finger.
        """
        with self._session() as session:
            row = session.scalar(select(Preset).where(Preset.bank == bank,
                                                      Preset.program == program))
            if row is not None:
                row.favourite = bool(on)
                session.commit()

    # ── Saved settings: ours, like the star ──────────────────────────────

    @staticmethod
    def _setting_row(setting: PresetSetting, preset: Preset) -> SettingRow:
        return SettingRow(id=setting.id, bank=preset.bank, program=preset.program,
                          name=setting.name, state=dict(setting.state or {}),
                          updated_at=setting.updated_at or "")

    def settings_for(self, bank: int, program: int) -> list[SettingRow]:
        """The settings saved against one slot, by `lower(name)`.

        JOINED TO `presets`, AND THAT IS WHAT MAKES A DANGLING ROW HARMLESS.
        SQLite will not cascade a delete without `PRAGMA foreign_keys=ON`, which
        nothing here enables, so a setting whose preset row has gone is simply
        never returned. Review Focus 3: nothing crashes, nothing is listed.
        """
        with self._session() as session:
            rows = session.execute(
                select(PresetSetting, Preset)
                .join(Preset, Preset.id == PresetSetting.preset_id)
                .where(Preset.bank == bank, Preset.program == program,
                       Preset.name.is_not(None))
                .order_by(func.lower(PresetSetting.name), PresetSetting.id)).all()
            return [self._setting_row(s, p) for s, p in rows]

    def all_settings(self) -> list[SettingRow]:
        """Every saved setting, in slot order and then name order.

        What the browser lists, and what the export writes — the one ordering,
        so an export is the same bytes whenever the data is.
        """
        with self._session() as session:
            rows = session.execute(
                select(PresetSetting, Preset)
                .join(Preset, Preset.id == PresetSetting.preset_id)
                .where(Preset.bank.is_not(None), Preset.program.is_not(None),
                       Preset.name.is_not(None))
                .order_by(Preset.bank, Preset.program,
                          func.lower(PresetSetting.name), PresetSetting.id)).all()
            return [self._setting_row(s, p) for s, p in rows]

    def setting(self, setting_id: int) -> SettingRow | None:
        with self._session() as session:
            found = session.execute(
                select(PresetSetting, Preset)
                .join(Preset, Preset.id == PresetSetting.preset_id)
                .where(PresetSetting.id == setting_id)).first()
            return self._setting_row(*found) if found is not None else None

    def save_setting(self, bank: int, program: int, name: str,
                     state: dict) -> SettingRow | None:
        """Save `state` under `name` against a slot; None if no preset is there.

        The explicit user command, written like `set_favourite` and for the
        same reason: it is not an observation of anything, so it is not a
        `record()` and a scan cannot undo it.

        A PLACED ROW ONLY — one with an address and a name, as `at()` reads it.
        A slot that was never scanned, or was scanned and holds nothing, has no
        row to hang a setting on, and `None` is how the caller learns that.

        A NAME ALREADY HELD, IN ANY CASE, IS OVERWRITTEN (Review Focus 4). The
        index is on `lower(name)`, so inserting `bright` beside `Bright` would
        raise; to a person saving it twice they are one setting, so the row is
        updated in place — its id kept, the newer spelling adopted — and
        nothing raises. THE FOLD IS SQLITE'S ON BOTH SIDES of the comparison
        (`lower(column) = lower(:name)`): its `lower()` folds ASCII only and
        Python's `str.lower()` folds Unicode, so comparing one to the other
        misses a row named `Étude` and the insert then trips the index. An empty name is a caller's bug and raises ValueError;
        that is the one other thing this refuses, and it is not a quiet None
        because None here means "no such slot".
        """
        name = (name or "").strip()[:SETTING_NAME_MAX].strip()
        if not name:
            raise ValueError("a setting needs a name")
        with self._session() as session:
            preset = session.scalar(select(Preset).where(
                Preset.bank == bank, Preset.program == program,
                Preset.name.is_not(None)))
            if preset is None:
                return None
            now = _now()
            setting = session.scalar(select(PresetSetting).where(
                PresetSetting.preset_id == preset.id,
                func.lower(PresetSetting.name) == func.lower(name)))
            if setting is None:
                setting = PresetSetting(preset_id=preset.id, name=name,
                                        state=state, created_at=now,
                                        updated_at=now)
                session.add(setting)
            else:
                setting.name = name
                setting.state = state
                setting.updated_at = now
            session.commit()
            return self._setting_row(setting, preset)

    def rename_setting(self, setting_id: int, name: str) -> bool:
        """Rename; False on a clash with another setting of that preset, on an
        empty name, or when there is no such setting.

        Changing only the CASE of its own name is not a clash. The index is
        case-insensitive, so the check has to exclude the row itself or `bright`
        could never become `Bright`.
        """
        name = (name or "").strip()[:SETTING_NAME_MAX].strip()
        if not name:
            return False
        with self._session() as session:
            setting = session.get(PresetSetting, setting_id)
            if setting is None:
                return False
            clash = session.scalar(select(PresetSetting.id).where(
                PresetSetting.preset_id == setting.preset_id,
                PresetSetting.id != setting.id,
                func.lower(PresetSetting.name) == func.lower(name)))
            if clash is not None:
                return False
            setting.name = name
            setting.updated_at = _now()
            session.commit()
            return True

    def delete_setting(self, setting_id: int) -> bool:
        with self._session() as session:
            setting = session.get(PresetSetting, setting_id)
            if setting is None:
                return False
            session.delete(setting)
            session.commit()
            return True

    def get(self, name: str) -> Row | None:
        with self._session() as session:
            row = self._by_name(session, (name or "").strip())
            return _detach(row) if row is not None else None

    def at(self, bank: int, program: int) -> Row | None:
        """The preset in a slot, or None.

        `get` looks up by NAME, which is what a dump can be matched on; this
        looks up by ADDRESS, which is what a recall knows. The surface uses it
        to fill itself in the moment a preset is asked for, rather than showing
        default labels for the second and a half until the device answers.
        """
        with self._session() as session:
            row = session.scalar(select(Preset).where(
                Preset.bank == bank, Preset.program == program,
                Preset.name.is_not(None)))
            return _detach(row) if row is not None else None

    def snapshot_for(self, bank: int, program: int) -> dict | None:
        """The stored dump for a slot, or None if it has never been loaded.

        SEPARATE FROM `at()`, AND NOT A FIELD ON `Row`, on purpose. A Row is
        what leaves this module and reaches Qt: the bridge holds several hundred
        of them and feeds them to the browser's model. Hanging a ~3KB blob on
        each would put megabytes into a model that displays none of it. Only the
        one preset being recalled needs its dump, and this is how that one is
        asked for.
        """
        with self._session() as session:
            return session.scalar(select(Preset.snapshot).where(
                Preset.bank == bank, Preset.program == program,
                Preset.name.is_not(None)))

    def formulas_for(self, bank: int, program: int) -> dict | None:
        """The formulas READ SO FAR for a slot, or None if none have been.

        Same reason `snapshot_for` is separate from `at()` and not a field on
        `Row`: this is asked of the ONE preset a caller cares about, never of
        the whole library at once, and every one of these is potentially a
        multi-formula JSON blob — no reason to carry it into the browser's
        model when nothing there displays it. `dict` keys are selectors as
        STRINGS (`Preset.formulas`'s own comment) — callers coerce back to
        int themselves; this method states only what is stored, not a
        reading of it.
        """
        with self._session() as session:
            return session.scalar(select(Preset.formulas).where(
                Preset.bank == bank, Preset.program == program,
                Preset.name.is_not(None)))

    def has_slot(self, bank: int, program: int) -> bool:
        """Whether this slot has been looked at — holding a preset or empty."""
        with self._session() as session:
            return bool(session.scalar(
                select(func.count()).select_from(Preset)
                .where(Preset.bank == bank, Preset.program == program)))

    def scanned_slots(self) -> set[tuple[int, int]]:
        with self._session() as session:
            return set(session.execute(
                select(Preset.bank, Preset.program)
                .where(Preset.bank.is_not(None), Preset.program.is_not(None))).all())

    def ordered(self) -> list[Row]:
        """Every preset: placed by slot, then unplaced by name.

        Empty slots are recorded but are not presets, so they are left out.

        SELECTS THE EIGHT COLUMNS A `Row` HAS, NOT THE ROW. `select(Preset)`
        fetches every column, and two of them are large: SQLAlchemy's JSON type
        runs `json.loads` on each snapshot as it comes back, so asking for the
        library parsed 609 cached dumps — 56ms here, and this is a Pi. The
        browser displays none of it. Naming the columns takes that to 3.6ms and,
        more usefully, makes the cost of a NEW large column zero rather than
        something the next person has to notice.
        """
        with self._session() as session:
            rows = session.execute(
                select(Preset.name, Preset.bank, Preset.program, Preset.author,
                       Preset.tags, Preset.macros, Preset.slider_macro,
                       Preset.favourite)
                .where(Preset.name.is_not(None))
                .order_by(Preset.bank.is_(None), Preset.bank, Preset.program,
                          Preset.name)).all()
            return [Row(name=name or "", bank=bank, program=program,
                        author=author or "", tags=list(tags or []),
                        macros=list(macros or []), slider_macro=slider,
                        favourite=bool(favourite))
                    for name, bank, program, author, tags, macros, slider,
                    favourite in rows]

    def archive_candidates(self) -> list[Preset]:
        """Every placed preset with a substantive snapshot — bank, program and
        snapshot all not-null — with `raw` loaded and UNPACKED, ready for
        `osmose.core.archive.to_archive_dict()`.

        Returns live `Preset` instances with every column that function reads
        already populated (via `undefer(Preset.raw)` below plus the plain
        eager columns), so they stay safely readable after this method's own
        session closes — nothing `to_archive_dict` touches is a relationship
        needing a fresh query, only already-loaded scalar/JSON columns.

        `raw` GETS THE SAME UNPACKING `raw_for()` ALREADY DOES, and asking
        for the whole row instead of the one column does not exempt it.
        `record()` writes `Preset.raw` through `pack_raw()` — a version byte
        plus zlib, `_store_raw`'s own doing — so what SQLAlchemy hands back
        for that column is the compressed blob, never the bytes the device
        actually sent. `to_wire_dict()` base64-encodes `row.raw` as-is and
        has no way to know it needs decompressing first (it is handed a
        plain `Preset` and may not import this module's pack format), so the
        unpacking happens here, once, before any caller ever sees the row.
        `unpack_raw` already returns None for a preset with no capture, so an
        eligible row that was never captured is unaffected.
        """
        with self._session() as session:
            rows = session.execute(
                select(Preset)
                .options(undefer(Preset.raw))
                .where(Preset.bank.is_not(None), Preset.program.is_not(None),
                       Preset.snapshot.is_not(None))
                .order_by(Preset.bank, Preset.program)
            ).scalars().all()
            for row in rows:
                row.raw = unpack_raw(row.raw)
            return list(rows)

    def count(self) -> int:
        with self._session() as session:
            return session.scalar(select(func.count()).select_from(Preset)
                                  .where(Preset.name.is_not(None))) or 0

    @property
    def empty(self) -> set[str]:
        with self._session() as session:
            rows = session.execute(select(Preset.bank, Preset.program)
                                   .where(Preset.name.is_(None))).all()
            return {f"{b}:{p}" for b, p in rows if b is not None}

    def empty_slots(self, banks=ALL_BANKS) -> list[tuple[int, int]]:
        """Slots looked at and found to hold nothing.

        Worth being able to re-read on its own. `unscanned` deliberately skips
        these — that is what stops a resumed scan retrying every gap forever —
        but an empty slot is not permanently empty: the library changes, and an
        early scan may have recorded one wrongly before the scanner could tell
        an empty slot from the device simply repeating itself.
        """
        wanted = set(banks)
        with self._session() as session:
            rows = session.execute(
                select(Preset.bank, Preset.program)
                .where(Preset.name.is_(None), Preset.bank.is_not(None))).all()
        return sorted((b, pr) for b, pr in rows if b in wanted)

    def all_slots(self, banks=ALL_BANKS) -> list[tuple[int, int]]:
        return [(b, p) for b in banks for p in range(PROGRAMS_PER_BANK)]

    def unscanned_slots(self, banks=ALL_BANKS) -> list[tuple[int, int]]:
        known = self.scanned_slots()
        return [slot for slot in self.all_slots(banks) if slot not in known]

    # ── The bytes, and the questions asked of the whole library ──────────
    #
    # EVERYTHING BELOW IS ANSWERED BY SQLITE. The alternative — and what the
    # code that wanted these answers used to have to do — is `SELECT snapshot
    # FROM presets`, 609 blobs of JSON parsed into Python dicts to count a key
    # in each. That is 48ms on a Mac for a question SQLite answers off an index
    # in 0.07ms, and the Pi is the machine that matters.
    #
    # `json_extract` and `json_each` are SQLite's spelling. They are the one
    # place in this file that is not portable, and they are all READS: pointing
    # OSMOSE_DB_URL at another backend still gets a working store, with this
    # section to reimplement. That trade is deliberate — the surface asks these
    # questions of a Raspberry Pi's SD card, not of a cluster.

    def raw_for(self, bank: int, program: int) -> bytes | None:
        """Everything the device said for this slot, verbatim, or None.

        The bytes come back exactly as they arrived and in the order they
        arrived; `mido.parse_all` is what turns them back into messages, in a
        layer allowed to know what one is. None means never recorded — see
        `unpack_raw`, which is where absent and empty are kept apart.

        SEPARATE FROM `snapshot_for` AND FROM `Row` for the reason every large
        column here is: the browser holds several hundred rows and shows none of
        this. Only the preset being re-decoded needs its bytes.
        """
        with self._session() as session:
            return unpack_raw(session.scalar(select(Preset.raw).where(
                Preset.bank == bank, Preset.program == program)))

    def raw_meta_for(self, bank: int, program: int) -> dict | None:
        """What is known ABOUT that capture, without fetching it.

        Message count, burst count, streams and size. Enough to decide whether
        a slot is worth re-reading, at a few dozen bytes instead of ~1.7KB.
        """
        with self._session() as session:
            return session.scalar(select(Preset.raw_meta).where(
                Preset.bank == bank, Preset.program == program))

    def slots_without_raw(self, banks=ALL_BANKS) -> list[tuple[int, int]]:
        """Placed presets with no capture WORTH THE NAME. THE RESUME QUERY.

        Driven off the generated column, so a run interrupted at slot 400 works
        out where to start again without reading a single blob.

        A STUB COUNTS AS MISSING. `record()` will keep an announcement when
        there is nothing at all — it is data and the rule is not to throw data
        away — but twenty messages are a name, not a configuration, and a
        capture run that skipped those slots would leave the library looking
        complete while it was not. Empty slots are excluded: there is nothing
        there to record.
        """
        wanted = set(banks)
        with self._session() as session:
            rows = session.execute(
                select(Preset.bank, Preset.program)
                .where(Preset.name.is_not(None), Preset.bank.is_not(None),
                       (Preset.raw_messages.is_(None)
                        | (Preset.raw_messages < STUB_MESSAGES)))
                .order_by(Preset.bank, Preset.program)).all()
        return [(b, p) for b, p in rows if b in wanted]

    def slots_missing_stream(self, stream: int,
                             banks=ALL_BANKS) -> list[tuple[int, int]]:
        """Placed presets whose capture does not carry a given stream.

        THE FORMULAS QUESTION. Stream 19 arrives only when `ccFormSel` was sent
        before the request, so it is in none of the 596 snapshots on the Pi and
        in no capture taken before this existed. A slot with no capture at all
        counts as missing it, which is what makes this the right list to hand a
        capture run that is filling a specific gap.
        """
        wanted = set(banks)
        with self._session() as session:
            rows = session.execute(text(
                "SELECT bank, program FROM presets "
                " WHERE name IS NOT NULL AND bank IS NOT NULL "
                "   AND (raw_meta IS NULL OR NOT EXISTS ("
                "         SELECT 1 FROM json_each(presets.raw_meta, '$.streams')"
                "          WHERE json_each.value = :stream)) "
                " ORDER BY bank, program"), {"stream": int(stream)}).all()
        return [(b, p) for b, p in rows if b in wanted]

    def capture_status(self, banks=ALL_BANKS
                       ) -> list[tuple[int, int, int | None, dict | None, dict | None]]:
        """Every placed preset's `(bank, program, raw_messages, snapshot,
        formulas)`, in ONE query — what `capture_raw.py`'s `needs_capture()`
        walks to find every slot that still needs a capture, without asking
        SQLite once per row.

        `snapshot_for()` and `formulas_for()` exist for the ONE-slot
        question — a recall painting a single preset's knobs. Deciding this
        for the WHOLE library the same way is exactly the per-row query
        this section's own header warns against: up to 1+2N round trips for
        N placed presets, where every OTHER method here costs one.
        MEASURED 2026-08-12: ~0.9ms for `slots_without_raw()` against ~80ms
        for the per-row version of `needs_capture()` this replaced, on the
        tracked JSON export — worst case for the old query, BEST case for
        the per-row one (no row there carries a snapshot; a real Pi
        database row always does, so the real gap is larger still).

        `raw_messages` IS THE OTHER HALF OF THE QUESTION, added after the
        first cut of this method carried only `snapshot`/`formulas` and a
        review caught what that missed: a preset can have a snapshot (every
        row in the real library, from before this branch existed) and a
        complete `formulas` dict while holding NO raw capture at all — a
        snapshot alone does not mean `capture_slot()` has ever run for that
        slot. `raw_messages` is the same generated, indexed column
        `slots_without_raw()` already reads, so this costs nothing extra to
        select; `needs_capture()` compares it against `STUB_MESSAGES`
        exactly as `slots_without_raw()` does, in memory rather than in SQL,
        since it is answering both axes (raw presence AND formula
        completeness) from the same one fetched row.

        THREE of the five columns come back, not `ordered()`'s narrow eight
        nor `select(Preset)`'s everything — deliberately: the caller needs
        each row's own CONTENT (which formula selectors the cells
        reference, which of those this database already holds, whether a
        capture exists at all), not a projection that leaves any of those
        three questions to a second query. Naming exactly these columns
        still skips the one genuinely large deferred one (`raw` itself) and
        the five plain ones `ordered()` already established the pattern of
        leaving out.
        """
        wanted = set(banks)
        with self._session() as session:
            rows = session.execute(
                select(Preset.bank, Preset.program, Preset.raw_messages,
                       Preset.snapshot, Preset.formulas)
                .where(Preset.bank.is_not(None), Preset.name.is_not(None))
                .order_by(Preset.bank, Preset.program)).all()
        return [(b, p, msgs, snap, forms) for b, p, msgs, snap, forms in rows
                if b in wanted]

    def stub_slots(self) -> list[tuple[int, int]]:
        """Slots whose CACHED DUMP is an announcement rather than a config.

        The fault CLAUDE.md records: an announcement reached the store first,
        took the recall context with it, and its ~20-message snapshot went over
        the real one. Such a row does not fail loudly — the seed treats a stub
        as a hit, marks the values supplied, and paints the previous preset's
        knobs un-greyed. Counting is the only way to find them, and an indexed
        generated column is what makes counting free.
        """
        return self._slots_where(Preset.snapshot_messages < STUB_MESSAGES)

    def doubled_slots(self) -> list[tuple[int, int]]:
        """Slots whose cached dump is TWO bursts collected as one.

        See DOUBLE_MESSAGES. The values in such a row are sound and its name is
        right, so nothing about it reads as broken; what is wrong is that the
        collection boundary was not where the device put it, and a capture with
        the same fault cannot be re-decoded reliably.
        """
        return self._slots_where(Preset.snapshot_messages > DOUBLE_MESSAGES)

    def _slots_where(self, condition) -> list[tuple[int, int]]:
        """One condition on `snapshot_messages`, and NOTHING ELSE IN THE SQL.

        MEASURED, because it is not obvious and it is worth 8.5ms: SQLite picks
        ONE index per table, and adding either `bank IS NOT NULL` or `ORDER BY
        bank, program` makes it prefer the slot index — at which point it has to
        evaluate `json_extract` over every one of 609 five-kilobyte snapshots to
        test the condition, and the query goes from 0.006ms to 8.6ms. The
        filtering and the ordering are done here instead, over a handful of
        rows, and the index stays the driver.
        """
        with self._session() as session:
            rows = session.execute(
                select(Preset.bank, Preset.program).where(condition)).all()
        return sorted((b, p) for b, p in rows if b is not None)

    def patch_point_counts(self) -> dict[tuple[int, int], int]:
        """How many EaganMatrix connections each cached dump found.

        `cells` is a JSON OBJECT keyed "row,col", so counting its members is
        `json_each` and a correlated count — which SQLite does in one statement
        over the whole library where Python has to parse every snapshot to reach
        the same answer. The badge above each preset's name draws exactly this.
        """
        with self._session() as session:
            rows = session.execute(text(
                "SELECT bank, program, "
                "       (SELECT count(*) FROM json_each(presets.snapshot, '$.cells'))"
                "  FROM presets "
                " WHERE snapshot IS NOT NULL AND bank IS NOT NULL")).all()
        return {(b, p): n or 0 for b, p, n in rows}

    def health(self) -> dict:
        """The whole library's state, in ONE statement and no Python parsing.

        What a capture run prints before it starts and after it finishes, and
        the answer to "what is this costing": how many presets, how many carry a
        cached dump, how many of those are stubs or doubles, how many have been
        captured raw, and what the bytes come to.

        EIGHT SUBQUERIES RATHER THAN EIGHT `FILTER` CLAUSES OVER ONE SCAN, and
        the difference is 10.9ms against 1.9ms. A `count(*) FILTER (WHERE
        snapshot_messages < 100)` has to be evaluated for every row, which means
        `json_extract` over 609 five-kilobyte snapshots; the same count written
        as its own subquery is answered off the index without reading a snapshot
        at all. Each predicate is spelled so an index can drive it — `> 0`
        rather than `IS NOT NULL`, which SQLite answers with a scan.

        What is left is the two byte totals, which genuinely have to read every
        value, and are 1.8ms of the 1.9.
        """
        with self._session() as session:
            row = session.execute(text(
                "SELECT (SELECT count(*) FROM presets WHERE name IS NOT NULL),"
                "       (SELECT count(*) FROM presets WHERE snapshot_messages > 0),"
                "       (SELECT count(*) FROM presets WHERE snapshot_messages < :stub),"
                "       (SELECT count(*) FROM presets WHERE snapshot_messages > :double),"
                "       (SELECT count(*) FROM presets WHERE raw_messages > 0),"
                "       (SELECT coalesce(sum(length(raw)), 0) FROM presets),"
                "       (SELECT coalesce(sum(raw_messages), 0) FROM presets"
                "         WHERE raw_messages > 0),"
                "       (SELECT coalesce(sum(length(snapshot)), 0) FROM presets)"),
                {"stub": STUB_MESSAGES, "double": DOUBLE_MESSAGES}).one()
        presets, snapshots, stubs, doubled, captures, raw_bytes, raw_msgs, snap_bytes = row
        return {"presets": presets, "snapshots": snapshots, "stubs": stubs,
                "doubled": doubled, "captures": captures,
                "raw_bytes": raw_bytes, "raw_messages": raw_msgs,
                "snapshot_bytes": snap_bytes}

    # ── The readable copy ────────────────────────────────────────────────

    def export_json(self, path: Path | None = None) -> Path:
        path = Path(path or EXPORT_PATH)
        # SETTINGS ARE OWNER DATA, like `favourite`: nothing on the instrument
        # can say them again, so the export is the only copy that survives a
        # reimage. Addressed by SLOT and not by row id, which is not stable
        # across databases.
        payload = {"presets": [r.to_dict() for r in self.ordered()],
                   "empty": sorted(self.empty),
                   "settings": [{"bank": s.bank, "program": s.program,
                                 "name": s.name, "state": s.state}
                                for s in self.all_settings()]}
        temporary = Path(str(path) + ".tmp")
        temporary.write_text(json.dumps(payload, indent=1))
        temporary.replace(path)
        return path

    def import_json(self, path: Path | None = None) -> int:
        """Read a JSON export in. Used to migrate, and to restore.

        Every entry goes through `record()` like everything else, at
        `Source.IMPORT` — which enriches rather than overwrites, and is the one
        source allowed to carry `favourite`, because a star is the single field
        in this table that cannot be recovered by re-reading the device.

        The export carries NO snapshots and NO raw captures by design (it exists
        to be read by eye, and 609 blobs of compressed MIDI would end that), so
        `Observation.snapshot` and `Observation.raw` are None for every row here
        and both are left alone. That is a property of the type rather than of a
        guard somebody has to remember.
        """
        data = json.loads(Path(path or EXPORT_PATH).read_text())
        added = 0
        for entry in data.get("presets", []):
            name = (entry.get("name") or "").strip()
            if not name:
                continue
            bank, program = entry.get("bank"), entry.get("program")
            self.record(Observation(
                source=Source.IMPORT, name=name,
                slot=None if bank is None or program is None else (bank, program),
                author=entry.get("author") or "",
                tags=tuple(entry.get("tags") or ()),
                macros=tuple(entry.get("macros") or ()),
                slider_macro=entry.get("slider_macro"),
                favourite=bool(entry["favourite"]) if "favourite" in entry else None))
            added += 1
        for slot in data.get("empty", []):
            bank, program = slot.split(":")
            self.record(Observation(source=Source.IMPORT, name=None,
                                    slot=(int(bank), int(program))))
        # AFTER THE PRESETS LOOP, so every placed row the settings hang on
        # exists. A setting whose slot is not in this database — or has no
        # name, or holds nothing — is skipped and logged rather than invented
        # a preset for: a setting is a view onto a preset this library has.
        for entry in data.get("settings", []):
            bank, program = entry.get("bank"), entry.get("program")
            name = (entry.get("name") or "").strip()
            if bank is None or program is None or not name:
                log.warning("import: skipping a malformed setting %r", entry)
                continue
            if self.save_setting(bank, program, name,
                                 entry.get("state") or {}) is None:
                log.warning("import: skipping setting %r for %d:%d — no such "
                            "preset here", name, bank, program)
        return added
