"""formulas — each preset's own X/Y/Z macro assignments and W-chain config

WHY. Nothing in the ordinary preset dump ever carries stream 19 — the device
sends it only once `ccFormSel` has named a formula first, which no scan has
ever done (`0007_raw_capture.py`'s own header). "Axes X/Y/Z macro are always
none" turned out to be false the moment it was checked live (CLAUDE.md's own
2026-08-09 entry, one preset), and answering "how common is a non-none macro,
across the whole library" needs this data captured once and kept — a
`scripts/scan_formula_macros.py`-style read costs one extra
`ccFormSel`+`configToMidi` round trip PER DISTINCT FORMULA A PRESET USES, and
that cost is real (`docs/EAGANMATRIX_FORMULAS.md` §6: ~15s for "the analog"'s
eleven formulas, ~2.5h for the whole library) — worth paying once and storing,
never worth re-asking the instrument for.

ONE COLUMN, NOT REUSED FROM `snapshot`. `Dump.formulas` already has a slot
for exactly this shape (`dict[selector, {poke_id: value}]`), and `snapshot`
already carries whatever `Dump.formulas` held verbatim — but `snapshot` is
deliberately excluded from `_comparable()`, from `Row`, and from the export
(CLAUDE.md's own "keep the snapshot out of..." trap: `changed` reloads a
several-hundred-item model, `Row` reaches Qt hundreds at a time, the export
is read by eye) — exactly the places a "how many presets use a non-none
macro" question would need to reach. A dedicated, DECODED column is queryable
without any of that cost, and keeps the shape any future query needs
(`macros`, not raw ids) rather than the raw stream-19 block a caller would
have to re-decode every time.

    formulas   JSON   {"<selector>": {"macros": {"X":.., "Y":.., "Z":..},
                        "config": {...}}, ...} — string keys (JSON has no
                       integer keys; `dump_from_snapshot`'s own coercion is
                       the precedent), one entry per DISTINCT formula this
                       preset's cells reference and that has actually been
                       read. A formula the preset uses but that has never
                       been asked for is simply ABSENT from the dict, never
                       a placeholder "unknown" entry — the same "absent, not
                       zero" discipline `dump.formula_macros`/`macros` (the
                       Observation field, `dict[str,int]`) already keep.

NULLABLE, NO SERVER DEFAULT, same reason 0004/0007 both give: every row that
already exists has simply never had ITS formulas read, and `formulas IS
NULL` has to keep meaning exactly that — `--autogenerate` would emit
`nullable=False` with no default, which SQLite refuses on a table that
already has rows.

Follows 0007's own shape: the `_settled()` guard, batch mode on the way
down (SQLite's `ALTER TABLE` will not drop a column), and putting back
`uq_addressless_name` afterward — a batch rebuild cannot reflect an
expression-based partial index, so 0006's own ceiling on addressless
duplicates would silently vanish on downgrade otherwise.

Revision ID: 0008
Revises: 0007
Created: 2026-08-09
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = '0008'
down_revision: Union[str, None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = ("formulas",)

# 0007's own two raw-SQL-added VIRTUAL GENERATED columns — copied here rather
# than imported from that file, since migration files are independent, each
# loaded on its own by Alembic. Needed for the downgrade's own workaround; see
# its comment.
_GENERATED = {
    "raw_messages": ("raw_meta", "$.messages"),
    "snapshot_messages": ("snapshot", "$.messages"),
}


def _settled() -> bool:
    """Whether the column is already there. See 0007's own copy of this."""
    if context.is_offline_mode():
        return False
    present = {column["name"]
               for column in sa.inspect(op.get_bind()).get_columns("presets")}
    return all(name in present for name in _COLUMNS)


def upgrade() -> None:
    if _settled():
        return
    op.add_column('presets', sa.Column('formulas', sa.JSON(), nullable=True))


def downgrade() -> None:
    if not context.is_offline_mode() and _settled() is False:
        return

    # DROP THE TWO GENERATED COLUMNS TOO, THEN PUT THEM BACK — MEASURED, NOT
    # GUESSED, and it took two tries. A batch rebuild that drops ONLY
    # `formulas` while `raw_messages`/`snapshot_messages` (0007's own
    # raw-SQL VIRTUAL GENERATED columns) stay in place emits a CREATE TABLE
    # with `snapshot_messages` declared TWICE — `sqlite3.OperationalError:
    # duplicate column name` — caught by actually running the downgrade
    # chain, not by reasoning about it: Alembic's batch reflection cannot
    # cleanly rebuild a table that already carries a raw-SQL-added generated
    # column past an UNRELATED column drop. 0007's own downgrade never hits
    # this, because it drops BOTH generated columns in the same batch it
    # drops `raw`/`raw_meta` — there is no "rebuild past them" case for it
    # to hit. Dropping them here too sidesteps the bug the identical way.
    #
    # ...AND THEIR OWN INDEXES HAVE TO GO FIRST, SEPARATELY, RAW. Batch mode
    # also auto-PRESERVES indexes across a rebuild — it reflects
    # `ix_presets_raw_messages`/`ix_presets_snapshot_messages` off the table
    # BEFORE the drop and tries to recreate both once the new table exists,
    # which fails with `no such column: raw_messages` because the batch just
    # dropped the column that index names. Dropping the indexes first, via
    # raw SQL, before batch mode ever reflects the table, is what stops it
    # trying.
    for column in _GENERATED:
        op.execute(f"DROP INDEX IF EXISTS ix_presets_{column}")
    with op.batch_alter_table('presets', schema=None) as batch_op:
        for name in _COLUMNS:
            batch_op.drop_column(name)
        for name in _GENERATED:
            batch_op.drop_column(name)
    for column, (source, path) in _GENERATED.items():
        op.execute(f"ALTER TABLE presets ADD COLUMN {column} INTEGER "
                   f"GENERATED ALWAYS AS (json_extract({source}, '{path}')) VIRTUAL")
        op.execute(f"CREATE INDEX IF NOT EXISTS ix_presets_{column} "
                   f"ON presets ({column})")
    # SAME REASON 0007's OWN DOWNGRADE RESTATES THIS: a batch rebuild copies
    # the table through what SQLAlchemy can REFLECT, and it cannot reflect an
    # expression-based partial index — 0006's `uq_addressless_name` silently
    # disappears otherwise, and since 0006 stays stamped as applied nothing
    # ever recreates it on its own.
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_addressless_name "
               "ON presets (lower(name)) WHERE bank IS NULL")
