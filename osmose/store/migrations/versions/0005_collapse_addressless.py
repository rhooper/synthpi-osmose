"""collapse addressless duplicates

Leaves AT MOST ONE addressless row per name, so that 0006 can put a unique
index on exactly that and the disease becomes unrepresentable.

WHY 0003 DID NOT FINISH THE JOB. 0003 deleted every addressless row whose name
a PLACED row already held, which is the shape that was reported from the field:
a front-panel preset change files an addressless row, a later scan of its bank
adds a placed one, and the browser then shows the preset twice with both copies
highlit. It did not touch the other shape, because nothing had gone looking for
it: SEVERAL ADDRESSLESS ROWS OF THE SAME NAME, with no placed row anywhere.

That one is real too, and it is easier to produce than the first. v1's
`_upsert` looked a row up by SLOT and by nothing else, so an entry with no
bank never matched anything and was INSERTED — every time. `import_json` goes
through `_upsert`, so restoring the JSON export twice doubled every addressless
row in it, and restoring it three times tripled them. The developer database in
this worktree carries the evidence: three rows named `lonely`, four named
`zzz unplaced`, all addressless, all identical.

So this revision does both, in the order that loses nothing:

  1. Carry the star UP to the placed row, while the addressless row that holds
     it still exists. `favourite` is ours — the Haken protocol has no such flag
     in any form and the Osmose's own starred presets live in its browser where
     nothing can read them — so it is the one field a delete could destroy for
     good.
  2. Delete every addressless row whose name a placed row already holds.
  3. Carry the star SIDEWAYS among what is left, onto the survivor of each
     group of addressless namesakes.
  4. Delete all but the lowest id of each such group.

Matched on `lower(trim(name))` throughout, which is what 0003 used and what the
field data needs: a dump's spelling of a name and a scan's differ in case often
enough that an exact match would leave the duplicate in place, and legacy rows
predate the store stripping names on write. The index 0006 creates is on
`lower(name)` alone, per the design — collapsing on the wider expression can
only delete more than that index requires, never less, so 0006 cannot then
fail. A survivor left holding an untrimmed name is one the store's own
`lower(name)` lookup would miss, so trailing space is normalised here too.

Written as SQL rather than an ORM loop so it also works under `--sql`, and so
it is one statement per intent rather than several hundred round trips.

Revision ID: 0005
Revises: 0004
Created: 2026-07-31
"""
from typing import Sequence, Union

from alembic import op

revision: str = '0005'
down_revision: Union[str, None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# A row with no address, whose name is also held by a row that has one.
_HAS_PLACED_TWIN = """
    bank IS NULL AND name IS NOT NULL AND EXISTS (
        SELECT 1 FROM presets AS placed
        WHERE placed.bank IS NOT NULL
          AND placed.name IS NOT NULL
          AND lower(trim(placed.name)) = lower(trim(presets.name)))
"""

# The one addressless row of each name that is being kept: the lowest id, which
# is the oldest and therefore the one anything else in the field is likeliest
# to have been pointing at.
_SURVIVOR = """
    SELECT min(id) FROM presets
    WHERE bank IS NULL AND name IS NOT NULL
    GROUP BY lower(trim(name))
"""


def upgrade() -> None:
    # 1. The star, upwards, while the row carrying it still exists.
    op.execute("""
        UPDATE presets SET favourite = 1
        WHERE bank IS NOT NULL AND name IS NOT NULL AND EXISTS (
            SELECT 1 FROM presets AS stale
            WHERE stale.bank IS NULL
              AND stale.name IS NOT NULL
              AND stale.favourite = 1
              AND lower(trim(stale.name)) = lower(trim(presets.name)))
    """)
    # 2. Everything a placed row already accounts for. (0003 did this once; a
    #    database that has run it has nothing left here, and one restored from
    #    a JSON export since then may well have.)
    op.execute(f"DELETE FROM presets WHERE {_HAS_PLACED_TWIN}")
    # 3. The star, sideways, onto the survivor of each group of namesakes.
    op.execute(f"""
        UPDATE presets SET favourite = 1
        WHERE id IN ({_SURVIVOR}) AND EXISTS (
            SELECT 1 FROM presets AS sibling
            WHERE sibling.bank IS NULL
              AND sibling.name IS NOT NULL
              AND sibling.favourite = 1
              AND lower(trim(sibling.name)) = lower(trim(presets.name)))
    """)
    # 4. The namesakes themselves.
    op.execute(f"""
        DELETE FROM presets
        WHERE bank IS NULL AND name IS NOT NULL AND id NOT IN ({_SURVIVOR})
    """)
    # A survivor whose name has whitespace on it would be invisible to the
    # store's own lookup, which compares `lower(name)` against a stripped
    # string — so the next dump of that preset would insert a second row and
    # 0006's index would allow it, the two names being different.
    op.execute("""
        UPDATE presets SET name = trim(name)
        WHERE bank IS NULL AND name IS NOT NULL AND name <> trim(name)
    """)


def downgrade() -> None:
    """Nothing to do, and nothing that could be done.

    The rows carried no information the survivors do not: a dump's account of a
    preset is the same account another dump of the same preset records.
    Recreating them would mean inventing rows, which is how this database lost
    data twice before. A no-op downgrade is the honest one — and it is also
    what lets 0006's downgrade leave a consistent table behind.
    """
