"""snapshot

Gives each preset room to remember the config dump it loads with.

WHY. Recalling a preset fills the name, the six macro LABELS, the author and
the tags instantly, because those are in this table. Every knob position and
the whole FX page keep showing the PREVIOUS preset for about a second and a
half, because they are not — they exist only inside a config dump, and the
device takes ~1.4s to send one. There is no shortcut on the wire: ccTask offers
configToMidi, userToMidi, sysToMidi and loadsToMidi and nothing narrower, and
the ccStream/sData poke primitive is write-only. The only way to answer at the
moment of the tap is to have kept the answer.

TWO COLUMNS, BOTH NULLABLE, NO SERVER DEFAULT. Every row that already exists
simply has no snapshot yet and acquires one the next time that preset is
loaded — or all at once, the next time a scan runs, since a scan already
captures exactly this dump per slot and threw it away.

`snapshot_at` is a STRING holding ISO-8601 UTC, not a DateTime. It is
JSON-serialisable without a custom encoder, sorts lexicographically into
chronological order, reads correctly by eye in a diff, and avoids the
naive/aware datetime distinction that nothing else here has had to take a
position on. Nothing compares it in SQL.

SIZE. A serialised dump is ~3KB — around 400 (id, value) pairs plus the control
text — so a full 670-preset library adds roughly 2MB. `backup_pi.sh` copies the
raw .db, so it survives a reimage; the JSON export deliberately does not carry
it (see presets.py), because that file exists to be read by eye and 670 blobs
of matrix ids would end that.

Follows 0002's shape: the `_settled()` guard, so re-running against a database
that already has the columns is not a failure, and batch mode on the way down
because SQLite's ALTER TABLE will not drop a column.

Revision ID: 0004
Revises: 0003
Created: 2026-07-30
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = '0004'
down_revision: Union[str, None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = ("snapshot", "snapshot_at")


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
    # Nullable with no server default: "no snapshot yet" is a real and expected
    # state, and unlike 0002's boolean there is no sensible value to fill the
    # existing rows with. Inventing one would be inventing a dump.
    op.add_column('presets', sa.Column('snapshot', sa.JSON(), nullable=True))
    op.add_column('presets', sa.Column('snapshot_at', sa.String(length=32),
                                       nullable=True))


def downgrade() -> None:
    if not context.is_offline_mode() and _settled() is False:
        return
    # Batch mode, because dropping a column is one of the many things SQLite's
    # ALTER TABLE will not do.
    with op.batch_alter_table('presets', schema=None) as batch_op:
        for name in _COLUMNS:
            batch_op.drop_column(name)
