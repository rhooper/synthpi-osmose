"""absorb unplaced duplicates

Removes rows that describe a preset already known at an address.

WHY THEY EXIST. The two write paths address a preset differently. `observe`
matches by NAME, because a config dump reports what is loaded and never where
it came from — the only ccBankH in a real capture is 126, the edit buffer.
`_upsert` matches by SLOT, because that is what a scan knows. Change a preset
on the Osmose's own front panel and the first path files it with no address;
scan its bank later and the second path adds a second row for the same sound.
Nothing brought the two together, and `UniqueConstraint(bank, program)` does
not catch it: SQLite holds every (NULL, NULL) to be distinct, so there is no
limit on how many addressless copies can pile up.

WHAT IT LOOKED LIKE. 61 of the Pi's 670 presets were in this state. `ordered()`
sorts unplaced last, so they collected at the BOTTOM of the preset browser,
greyed out because the delegate dims a row with no address — and because
`presetList` marks the current preset by NAME, loading one of them lit up both
copies at once. That is what was reported: four greyed entries under the
`reverberant` filter, with the selected preset highlit twice.

`presets.py::_absorb_unplaced` stops new ones appearing. This clears the ones
already written, and it runs as a migration rather than as a script for the
reason schema.py's header gives: the Pi is an appliance with nobody in front of
it, lightdm autologins straight into the surface, and there is no shell to type
a cleanup into. Opening the store repairs the store.

ONLY THE ADDRESSLESS COPY GOES. Two PLACED rows sharing a name are two real
presets — the factory and expansion banks genuinely overlap — and merging those
would lose one.

Written as SQL rather than as an ORM loop so it also works under `--sql`, and
so it is one statement per intent instead of several hundred round trips.

Revision ID: 0003
Revises: 0002
Created: 2026-07-30
"""
from typing import Sequence, Union

from alembic import op

revision: str = '0003'
down_revision: Union[str, None] = '0002'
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


def upgrade() -> None:
    # The star first, while the row carrying it still exists. `favourite` is
    # OURS — the Haken protocol has no such flag in any form, and the Osmose's
    # own starred presets live in its browser where nothing can read them — so
    # it is the one field that cannot be recovered by re-reading the device.
    op.execute("""
        UPDATE presets SET favourite = 1
        WHERE bank IS NOT NULL AND name IS NOT NULL AND EXISTS (
            SELECT 1 FROM presets AS stale
            WHERE stale.bank IS NULL
              AND stale.name IS NOT NULL
              AND stale.favourite = 1
              AND lower(trim(stale.name)) = lower(trim(presets.name)))
    """)
    op.execute(f"DELETE FROM presets WHERE {_HAS_PLACED_TWIN}")


def downgrade() -> None:
    """Nothing to do, and nothing that could be done.

    The rows carried no information the placed rows do not: a dump's account of
    a preset is the same account a scan of its slot records. Recreating them
    would mean inventing rows, which is how this database lost data twice
    before. A no-op downgrade is the honest one.
    """
