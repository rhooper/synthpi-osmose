"""baseline schema

The `presets` table exactly as Base.metadata.create_all() built it before
Alembic existed, so that the databases already in the field — the Pi's, with
several hundred scanned rows behind it — can be stamped at this revision
without being touched. Transcribed by autogenerating against the model as it
stood at commit 59ecbf8, then checked column for column against the schema
sqlite_master reports on the Pi's live file.

Nothing here should ever be edited. A change to the schema is the next
revision, not a correction to this one: the whole point is that this describes
what the existing databases ALREADY contain.

Revision ID: 0001
Revises:
Created: 2026-07-28
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'presets',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('bank', sa.Integer(), nullable=True),
        sa.Column('program', sa.Integer(), nullable=True),
        sa.Column('name', sa.String(length=64), nullable=True),
        sa.Column('author', sa.String(length=64), nullable=False),
        sa.Column('tags', sa.JSON(), nullable=False),
        sa.Column('macros', sa.JSON(), nullable=False),
        sa.Column('slider_macro', sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        # Identity is the SLOT. Two banks may hold the same preset name and
        # both must survive; a name-keyed store silently replaced one with the
        # other.
        sa.UniqueConstraint('bank', 'program', name='uq_preset_slot'),
    )
    op.create_index(op.f('ix_presets_bank'), 'presets', ['bank'], unique=False)
    op.create_index(op.f('ix_presets_name'), 'presets', ['name'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_presets_name'), table_name='presets')
    op.drop_index(op.f('ix_presets_bank'), table_name='presets')
    op.drop_table('presets')
