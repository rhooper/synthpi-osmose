"""raw capture, and two generated columns to ask about it with

Gives each preset room to remember EVERYTHING THE DEVICE SAID, not only what
this year's decoder made of it.

WHY. `snapshot` is a decode, and a decode is a claim. Every improvement to the
decoder so far has been unable to reach data already gathered: the ~592 dumps
cached before patch points were understood cannot grow cells retrospectively,
and two more of the same are live right now — `ch1_cc` is keyed by CC number, so
forty-two of a preset's ninety macro MSBs are destroyed at decode time, and
stream 19 (the formulas) appears in NONE of the 596 snapshots on the Pi, because
the device sends it only when `ccFormSel` was asked first. Each time, the only
way to recover the data has been a twenty-minute audible walk of the instrument.
With the bytes on disk the next correction is a local re-decode.

FOUR COLUMNS, ALL NULLABLE, NO SERVER DEFAULT. Every row that already exists
simply has no capture yet, and `raw IS NULL` has to keep meaning exactly that —
`--autogenerate` would emit `nullable=False` with no default, which SQLite
refuses on a table that already has rows, and which would in any case turn
"never recorded" into "recorded as nothing".

    raw                BLOB     one version byte, then zlib of the messages
                                exactly as they arrived, concatenated. ~1.7KB
                                for a 943-message capture, which is LESS than
                                the 4.8KB decoded snapshot of the same dump.
    raw_meta           JSON     format, when, how many messages, how many
                                BURSTS, which streams, how many bytes.
    raw_messages       INTEGER  GENERATED from raw_meta, indexed.
    snapshot_messages  INTEGER  GENERATED from snapshot, indexed.

WHY TWO OF THEM ARE GENERATED. Both are already in the table, inside JSON, and
both are asked of the WHOLE LIBRARY rather than of one row: which slots have
never been captured (a capture run resuming), which cached dumps are stubs,
which are two bursts collected as one. In Python that is 609 blobs loaded and
parsed — 48ms on a developer's Mac, and this ships to a Raspberry Pi. As an
indexed generated column it is an index scan at 0.07ms, and it cannot drift from
the JSON it is computed from, which a plain column written alongside could.

VIRTUAL, NOT STORED, and that is not a preference: SQLite's ALTER TABLE will add
a virtual generated column and refuses a stored one. Raw SQL rather than
`op.add_column(..., sa.Computed(...))` for the same reason 0006 is raw SQL — the
expression and the VIRTUAL keyword are dialect-specific spellings and this is
one line that says exactly what lands in sqlite_master.

SIZE. Measured on the two committed captures: 1,671 and 1,144 bytes compressed.
Across 609 presets that is roughly 1MB — against a database that is ~2.6MB today
and a 15GB card. A capture that carries stream 19 is larger, because it carries
something no scan has ever recorded.

Follows 0004's shape: the `_settled()` guard, so re-running against a database
that already has the columns is not a failure, and batch mode on the way down
because SQLite's ALTER TABLE will not drop a column.

Revision ID: 0007
Revises: 0006
Created: 2026-08-01
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = '0007'
down_revision: Union[str, None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = ("raw", "raw_meta", "raw_messages", "snapshot_messages")

# name -> the JSON path it is computed from. Written as a table because the two
# are the same statement twice and a typo in one of them would be a column that
# is silently always NULL — an index over nothing, and a query that answers
# "none of them" for ever.
_GENERATED = {
    "raw_messages": ("raw_meta", "$.messages"),
    "snapshot_messages": ("snapshot", "$.messages"),
}


def _settled() -> bool:
    """Whether the columns are already there.

    Never asked under `--sql`, which has no connection to inspect and which
    emits statements for a database sitting at the previous revision — one that
    by definition does not have them yet.
    """
    if context.is_offline_mode():
        return False
    present = {column["name"]
               for column in sa.inspect(op.get_bind()).get_columns("presets")}
    return all(name in present for name in _COLUMNS)


def upgrade() -> None:
    if _settled():
        return
    op.add_column('presets', sa.Column('raw', sa.LargeBinary(), nullable=True))
    op.add_column('presets', sa.Column('raw_meta', sa.JSON(), nullable=True))
    for column, (source, path) in _GENERATED.items():
        op.execute(f"ALTER TABLE presets ADD COLUMN {column} INTEGER "
                   f"GENERATED ALWAYS AS (json_extract({source}, '{path}')) VIRTUAL")
        op.execute(f"CREATE INDEX IF NOT EXISTS ix_presets_{column} "
                   f"ON presets ({column})")


def downgrade() -> None:
    if not context.is_offline_mode() and _settled() is False:
        return
    for column in _GENERATED:
        op.execute(f"DROP INDEX IF EXISTS ix_presets_{column}")
    # Batch mode, because dropping a column is one of the many things SQLite's
    # ALTER TABLE will not do. It rebuilds the table, which is also how the
    # generated columns go: they exist only in the schema.
    with op.batch_alter_table('presets', schema=None) as batch_op:
        for name in _COLUMNS:
            batch_op.drop_column(name)
    # ...AND PUT BACK WHAT THE REBUILD SILENTLY TOOK. A batch rebuild copies the
    # table through a replacement built from what SQLAlchemy can REFLECT, and it
    # cannot reflect an expression-based partial index — it says so, as a
    # warning, on the way past. So 0006's `uq_addressless_name` disappears, and
    # since 0006 stays stamped as applied nothing ever recreates it: the ceiling
    # on addressless duplicates would be gone and the next front-panel change
    # would start piling them up again. Measured, not feared — downgrading this
    # revision drops it. Identical statement to 0006's, `IF NOT EXISTS` so that
    # a dialect which DID keep the index is not a failure.
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_addressless_name "
               "ON presets (lower(name)) WHERE bank IS NULL")
