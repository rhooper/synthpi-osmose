################################################################################
# schema.py — bring the preset database to the newest revision, when it opens.
#
# WHY MIGRATIONS AT ALL. Base.metadata.create_all() creates missing TABLES and
# never alters an existing one. Adding the `favourite` column to the model was
# therefore invisible to every database that already existed, and the Pi — the
# only machine with a scan on it worth keeping — started answering every read
# with "no such column: presets.favourite". Alembic is what makes the next
# column a deploy rather than a rebuild.
#
# WHY IT RUNS ITSELF, RATHER THAN FROM A COMMAND. The Pi is an appliance with
# nobody in front of it: lightdm autologins into deploy/pi/session.sh and the
# surface IS the X session. There is no shell to type `alembic upgrade head`
# into and no console to read the error on, so a deploy that needed one would
# present as a black screen. Opening the store migrates the store.
#
# WHY NOTHING HERE RAISES PAST PresetDatabase. This data has been destroyed
# twice and the rule that came out of it is that a database which cannot be
# opened refuses WRITES rather than stopping the app — see the header in
# presets.py. A migration can fail in more ways than SQLAlchemy has exceptions
# for, so every one of them comes back as MigrationFailed and the caller
# decides.
################################################################################

from pathlib import Path

from sqlalchemy import inspect

# The revisions live beside the model they migrate, so `osmose/store/` is one
# directory holding both the schema and the history of the schema. The path
# is derived from __file__ and never from the working directory, which on the
# Pi is wherever session.sh happened to be started from.
MIGRATIONS = Path(__file__).resolve().parent / "migrations"

# What a database with tables but no alembic_version is taken to already hold:
# the schema create_all() built before any of this existed.
BASELINE = "0001"


class MigrationFailed(RuntimeError):
    """The database could not be brought to the newest revision."""


def upgrade(engine) -> None:
    """Migrate this engine's database to head.

    Three states occur in the field and all three are handled here:

    * **Nothing there.** A developer's tmp file, a reimaged card. There is no
      alembic_version and no `presets` table, so every revision runs and builds
      the table from scratch.
    * **Tables but no alembic_version.** Every database predating this module,
      the Pi's included. It is stamped at the baseline — which says "you
      already have that revision, do not run it" — and only the revisions after
      it apply. Its rows are never rebuilt, copied or read.
    * **Already at head.** By far the commonest, because PresetDatabase is
      constructed afresh on every idle poll and on every observation. It costs
      one SELECT against alembic_version; env.py is not executed and no
      migration machinery is built.
    """
    try:
        from alembic import command
        from alembic.config import Config
        from alembic.runtime.migration import MigrationContext
        from alembic.script import ScriptDirectory
    except ImportError as error:
        # Imported here rather than at module scope so that a Pi which has had
        # the code rsynced but not `deploy/pi/install.sh` re-run comes up with
        # a working surface and a dead preset browser, instead of failing to
        # import and leaving an empty screen.
        raise MigrationFailed(f"alembic is not installed ({error})") from error

    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    try:
        head = ScriptDirectory.from_config(config).get_current_head()
        with engine.begin() as connection:
            current = MigrationContext.configure(connection).get_current_revision()
            if current == head:
                return
            # Alembic runs against the connection already open here rather than
            # resolving a URL of its own, so the database that gets migrated is
            # provably the one that was opened — tests point OSMOSE_DB_URL and
            # DB_PATH at a tmp file precisely so the real one is never touched.
            config.attributes["connection"] = connection
            if current is None and inspect(connection).has_table("presets"):
                command.stamp(config, BASELINE)
            command.upgrade(config, "head")
    except Exception as error:
        # Deliberately broad. A revision file with a syntax error, a version
        # recorded that no longer exists on disk and a locked file are all
        # real ways for this to fail, and none of them should be a black
        # screen; the caller turns this into a store that refuses to write.
        raise MigrationFailed(f"{type(error).__name__}: {error}") from error
