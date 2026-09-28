"""one addressless row per name, for ever

    CREATE UNIQUE INDEX uq_addressless_name
        ON presets (lower(name)) WHERE bank IS NULL;

WHAT IT REPLACES. v1 repaired addressless duplicates AFTER the write, in
`_absorb_unplaced`, because nothing stopped them being made: identity was the
slot, `UniqueConstraint(bank, program)` was the only ceiling, and SQLite holds
every (NULL, NULL) to be distinct — so there was no limit at all on how many
addressless copies of one preset could accumulate. 61 of the Pi's 670 reached
that state. With this index the merge inside `PresetDatabase.record` is a
≤1-row operation by construction, and the repair has nothing left to do.

WHY PARTIAL. `WHERE bank IS NULL` leaves placed rows alone. Two PLACED rows
sharing a name are two real presets — the factory and expansion banks
genuinely overlap — and a unique index across the whole table would refuse the
second one, which is the same loss the name-keyed store of two versions ago
caused.

WHY FUNCTIONAL. `lower(name)` matches how the store looks a name up. A dump's
spelling and a scan's differ in case often enough that an exact-match index
would let `Xpressive Saw` and `xpressive saw` coexist as two addressless rows,
which is precisely the state being outlawed.

`lower(NULL)` is NULL, and SQLite holds NULLs in a unique index to be distinct,
so an addressless row with no name is unconstrained. Nothing writes one — a
nameless row means "this SLOT was scanned and holds nothing" and always has an
address — and it is recorded here so the gap is not read as an oversight.

SAFE ONLY AFTER 0005, which is why these are two revisions and not one. Against
a database still holding duplicates this raises "UNIQUE constraint failed", and
since a store that cannot be migrated refuses writes, the appliance would come
up with a preset browser that records nothing.

Revision ID: 0006
Revises: 0005
Created: 2026-07-31
"""
from typing import Sequence, Union

from alembic import op

revision: str = '0006'
down_revision: Union[str, None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX = "uq_addressless_name"


def upgrade() -> None:
    # Written as raw SQL rather than through op.create_index(): the expression
    # and the WHERE clause are both dialect-specific spellings, and this is one
    # line that says exactly what lands in sqlite_master.
    #
    # `IF NOT EXISTS` IS DEFENCE, AND THIS COMMENT USED TO CLAIM OTHERWISE. It
    # said the clause was needed "because a database created from the model
    # rather than from the chain — the tmp file every test builds — already
    # carries it". CAUGHT 2026-08-03 by the test audit: **nothing in this
    # repository calls `create_all`**. Every database, the tmp file every test
    # builds included, is built by `schema.upgrade()` running this chain, so the
    # index arrives here and nowhere else and there is no such collision to
    # avoid. What the clause really buys is the one state alembic's own
    # bookkeeping cannot rule out — a database carrying the index while its
    # `alembic_version` says otherwise, which an offline `--sql` run applied by
    # hand, or a stamp rolled back, can both produce. Without it that database
    # raises, and a store that cannot be migrated refuses writes: the appliance
    # comes up with a browser that records nothing. Cheap defence against a
    # loud failure, which is why it stays.
    #
    # `Preset.__table_args__` DECLARES THE SAME INDEX AND BUILDS NOTHING. It is
    # documentation, and it says so at the line;
    # `test_the_model_DOCUMENTS_the_index_the_chain_actually_creates` is what
    # keeps the two spellings identical.
    op.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS {INDEX} "
               f"ON presets (lower(name)) WHERE bank IS NULL")


def downgrade() -> None:
    op.execute(f"DROP INDEX IF EXISTS {INDEX}")
