################################################################################
# env.py — how Alembic reaches this project's database and its model.
#
# Two callers, one file. `alembic upgrade head` typed at a shell arrives with
# nothing but alembic.ini; the app arrives from schema.py with a live
# connection already open. The connection wins when it is there, so a
# migration run by the app touches exactly the database the app opened rather
# than whatever the environment would have resolved to independently.
################################################################################

import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine

# Alembic execs this file with whatever the working directory happens to be,
# and on the Pi that is wherever deploy/pi/session.sh was started from. Locate
# the repo from this file instead: migrations/ -> store/ -> osmose/ -> root.
_ROOT = str(Path(__file__).resolve().parents[3])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from osmose.store.presets import Base, default_url  # noqa: E402

config = context.config

# Only the command line supplies an ini file. The app builds its Config in
# code, and reconfiguring the running surface's logging as a side effect of
# opening its database would be a surprising thing for it to do.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Preset.__table__ hangs off this, so `--autogenerate` diffs against the same
# declarative model the app maps its rows with. There is no second description
# of the schema to keep in step.
target_metadata = Base.metadata


def _url() -> str:
    """Where to migrate, when no connection was handed in.

    default_url() honours OSMOSE_DB_URL. Hardcoding a URL here would migrate
    the bundled SQLite file while the app read and wrote somewhere else.
    """
    return config.get_main_option("sqlalchemy.url", None) or default_url()


def _run(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        # SQLite's ALTER TABLE can add a column and essentially nothing else —
        # no drop, no type change, no constraint change. Batch mode renders
        # those as a copy through a replacement table, so the first revision
        # that alters an existing column is generated as SQL SQLite will
        # actually accept rather than as SQL it refuses at runtime.
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return
    engine = create_engine(_url(), future=True)
    try:
        with engine.begin() as owned:
            _run(owned)
    finally:
        engine.dispose()


def run_migrations_offline() -> None:
    """`alembic upgrade --sql`, which emits the statements instead of running
    them. Kept because reading the SQL before it touches this database is a
    reasonable thing to want to do to it."""
    context.configure(url=_url(), target_metadata=target_metadata,
                      literal_binds=True, render_as_batch=True,
                      dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
