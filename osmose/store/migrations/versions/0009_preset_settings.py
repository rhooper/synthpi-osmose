"""preset_settings — the owner's own saved settings, one table, one preset each

WHY A TABLE AND NOT A COLUMN. A preset holds ANY NUMBER of saved settings (a
name each: "bright", "for the live set"), and a JSON list in a `presets` column
would make `lower(name)` uniqueness something Python has to police. A row per
setting lets SQLite refuse the second copy.

    preset_settings
        id          INTEGER PK
        preset_id   INTEGER NOT NULL  -> presets.id  ON DELETE CASCADE
        name        VARCHAR(48) NOT NULL
        state       JSON NOT NULL     opaque to the store; the caller owns its shape
        created_at  VARCHAR(32)       ISO-8601 UTC, like `presets.snapshot_at`
        updated_at  VARCHAR(32)

    CREATE UNIQUE INDEX uq_setting_name ON preset_settings (preset_id, lower(name))

THE INDEX IS RAW SQL, for 0006's reason: the expression is a dialect-specific
spelling, and one line says exactly what lands in sqlite_master. It is
case-insensitive because `Bright` and `bright` on one preset are one setting to
a person with a finger, and `PresetDatabase.save_setting` overwrites rather than
raising when it meets the second.

ON DELETE CASCADE IS DECLARED AND THE STORE DOES NOT ENABLE IT. SQLite enforces
foreign keys only under `PRAGMA foreign_keys=ON`, per connection, and nothing
here sets it. It does not matter today: the only rows `record()` ever deletes
are ADDRESSLESS twins (`_merge_addressless`), and a setting is only ever saved
against a PLACED row. The reads join to `presets`, so an orphan would be
invisible rather than wrong — see `PresetDatabase.settings_for`.

Revision ID: 0009
Revises: 0008
Created: 2026-11-23
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = '0009'
down_revision: Union[str, None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "preset_settings"
INDEX = "uq_setting_name"


def _settled() -> bool:
    """Whether the table is already there.

    Never asked under `--sql`, which has no connection to inspect and emits the
    statements for a database sitting at the previous revision.
    """
    if context.is_offline_mode():
        return False
    return sa.inspect(op.get_bind()).has_table(TABLE)


def upgrade() -> None:
    if not _settled():
        # Server defaults on everything a later caller might leave out, so a
        # row written by hand (or by a tool that predates a column) is still a
        # row. They are left in place for the reason 0002 gives: autogenerate
        # does not compare them, so they will not read as a pending change.
        op.create_table(
            TABLE,
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('preset_id', sa.Integer(), nullable=False),
            sa.Column('name', sa.String(length=48), nullable=False),
            sa.Column('state', sa.JSON(), nullable=False,
                      server_default=sa.text("'{}'")),
            sa.Column('created_at', sa.String(length=32), nullable=False,
                      server_default=sa.text("''")),
            sa.Column('updated_at', sa.String(length=32), nullable=False,
                      server_default=sa.text("''")),
            sa.ForeignKeyConstraint(['preset_id'], ['presets.id'],
                                    ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'))
    # Outside the guard, and IF NOT EXISTS, on 0006's argument: a database can
    # carry the table while alembic_version says otherwise, and a store that
    # cannot be migrated refuses writes.
    op.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS {INDEX} "
               f"ON {TABLE} (preset_id, lower(name))")


def downgrade() -> None:
    op.execute(f"DROP INDEX IF EXISTS {INDEX}")
    if not context.is_offline_mode() and not _settled():
        return
    op.drop_table(TABLE)
