"""favourite

Adds the star. Favourites are not in the Haken protocol in any form — no flag,
no tag, no per-preset metadata — and the Osmose's own starred presets live in
its browser where nothing can read them, so this column is the only place the
answer can be kept.

Two departures from what `--autogenerate` wrote, both of which fail in the
field:

  * It emitted `nullable=False` with no default. SQLite cannot add a NOT NULL
    column to a table that already has rows unless it is told what to put in
    them, and the databases this runs against have several hundred.
  * It assumed the column is absent. On the Pi it is not: that database already
    reads `favourite BOOLEAN DEFAULT 0`, added by hand to unstick the app
    before Alembic existed. A blind ADD COLUMN raises "duplicate column name"
    there, and since a database that cannot be opened refuses writes, the
    appliance would come up unable to record anything.

Revision ID: 0002
Revises: 0001
Created: 2026-07-28
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = '0002'
down_revision: Union[str, None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _settled() -> bool:
    """Whether the column is already there.

    Never asked under `--sql`, which has no connection to inspect and which
    emits the statements for a database sitting at the previous revision — one
    that by definition does not have the column yet.
    """
    if context.is_offline_mode():
        return False
    return any(column["name"] == "favourite"
               for column in sa.inspect(op.get_bind()).get_columns("presets"))


def upgrade() -> None:
    if _settled():
        return
    # The server default is what gives the rows already in the table a value.
    # It is then left in place rather than dropped: taking it off would mean
    # copying the whole table through a replacement, and autogenerate does not
    # compare server defaults, so the difference from what create_all() builds
    # will not be reported later as a change still needing a migration.
    op.add_column('presets', sa.Column('favourite', sa.Boolean(), nullable=False,
                                       server_default=sa.text('0')))


def downgrade() -> None:
    if not context.is_offline_mode() and not _settled():
        return
    # Batch mode, because dropping a column is one of the many things SQLite's
    # ALTER TABLE will not do.
    with op.batch_alter_table('presets', schema=None) as batch_op:
        batch_op.drop_column('favourite')
