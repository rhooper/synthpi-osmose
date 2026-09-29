#!/usr/bin/env bash
# Deploy the surface to the Pi.
#
#   scripts/deploy.sh              # push code; the running app reloads itself
#   scripts/deploy.sh --install    # also run deploy/pi/install.sh on the Pi
#   scripts/deploy.sh --install --rotate right --no-restart
#
# The plain form is the edit-test loop: rsync the tree and the running app
# notices, waits for the copy to settle, and re-execs. No ssh, no restart.
#
# --install is the one-time setup: X session entry, lightdm autologin, packages.
#
# Created 2026-07-27.

set -euo pipefail

# The defaults are a hostname the reader chose at imaging time (docs/PI_SETUP.md
# says to set `synthpi`; `.local` because a DNS search domain can capture the
# bare name — CLAUDE.md § Commands) and a path RELATIVE TO THE PI LOGIN'S HOME,
# the same `~/osmose` session.sh and INSTALL.md name. rsync and both ssh
# commands below resolve it against $HOME there, so no user name is baked in.
HOST="${OSMOSE_HOST:-synthpi.local}"
DEST="${OSMOSE_DIR:-osmose}"
# A CONNECT TIMEOUT ON EVERY HOP, rsync's included. Not for a Pi that is off —
# that fails fast by itself — but because on the dev Mac a BARE
# `ssh synthpi.local` can fail with `Undefined error: 0` while the same call
# with ConnectTimeout set succeeds: 2026-09-25, every attempt, sandboxed or
# not, with ping dropped as well. The option moves OpenSSH from a blocking
# connect() to a non-blocking one it polls itself, and whatever on that Mac
# breaks the first leaves the second alone. The mechanism is unidentified; the
# option is harmless where it is not needed, and every ssh in this session
# that carried it got through while every one without it did not.
SSH_OPTS=(-o ConnectTimeout=10)
unset CDPATH
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." >/dev/null && pwd)"

install_mode=false
if [[ "${1:-}" == "--install" ]]; then
    install_mode=true
    shift
    INSTALL_ARGS="$*"        # anything after --install goes to the installer
fi

echo "==> syncing $REPO -> $HOST:$DEST"
cd "$REPO"
# --delete removes anything on the Pi that is not in the repo, so every file
# that LIVES on the Pi and is not tracked has to be named here. The preset
# database is the one that matters: it is gitignored, it takes 20-30 minutes of
# audible scanning to rebuild, and without this line every deploy destroyed it.
# Stamp the build into the payload. The Pi has no .git — it is excluded just
# below, deliberately, because an appliance should not carry the history of how
# it got here — so this file is the only way the running surface can say which
# build it is. Written BEFORE the rsync so it ships with it.
python3 "$(dirname "$0")/version.py" stamp >/dev/null
echo "==> deploying $(python3 "$(dirname "$0")/version.py")"

# THE DERIVED HEADER TABLES, STAGED THE SAME WAY. The app refuses to start
# without them (osmose/wire/haken_header.py; INSTALL.md § The header), and the
# Pi has no HakenMidi.h of its own and never will: it gets the DERIVED file,
# by this rsync, from wherever this machine keeps it — ~/.osmose/ by default.
# Resolved through the loader's own search so deploy and app cannot disagree
# about where it is; checked against the header when one is here, so a stale
# derivation never ships; copied into the tree BEFORE the rsync, like the
# stamp above. And an ABORT when there is nothing to stage, because `--delete`
# below would otherwise strip the Pi's copy and leave a panel that says so.
tables="$(python3 -m osmose.wire.haken_header 2>/dev/null | tail -1)"
if [[ -z "$tables" || ! -f "$tables" ]]; then
    python3 scripts/gen_haken_header.py --print-instructions >&2
    echo "deploy.sh: no derived Haken header tables to stage — nothing deployed" >&2
    exit 1
fi
if python3 -c 'import sys; from osmose.wire import haken_header as h; sys.exit(0 if h.find_header() else 1)'; then
    python3 scripts/gen_haken_header.py --check >/dev/null || {
        echo "deploy.sh: $tables is STALE against the header on this machine —" >&2
        echo "           python3 scripts/gen_haken_header.py   # then deploy again" >&2
        exit 1
    }
fi
cp "$tables" osmose/wire/haken-header.json
echo "==> staged $tables"

# ── BYTECODE IS NOT PROTECTED BY BEING EXCLUDED ──────────────────────────────
#
# `--exclude` means "do not transfer" AND "do not delete on the receiver", so a
# package deleted from the repo leaves its `__pycache__` behind for ever. That
# is not tidiness: a directory of `.pyc` files with no `.py` beside them is an
# implicit NAMESPACE PACKAGE, so `import osmose_ui` still SUCCEEDS after v1 was
# deleted and hands back an empty module — and the error that follows names
# something else entirely.
#
# `--delete-excluded` is the flag that looks like the fix and is not. Tried, on
# a dry run, WITH `--filter='protect ...'` rules for the data files: it reported
# `*deleting preset_database.json` and `*deleting preset_database.db`. The
# protect rules did not hold, and the database is the one irreplaceable thing on
# this machine — it was built by loading every preset in turn, audibly, over
# half an hour. So the excludes keep their protection and the bytecode is swept
# separately, which cannot touch anything that is not regenerable by definition.
#
# BEFORE the rsync, not after. `--delete` will not remove a directory that still
# has an excluded file in it, so sweeping afterwards leaves the empty package
# dirs standing until the NEXT deploy — and an empty `osmose_ui/` is still an
# importable namespace package.
ssh "${SSH_OPTS[@]}" "$HOST" "find $DEST -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null; true"

# `ref` IS THE VENDOR'S OWN TREE — the Haken Editor and the header itself,
# gitignored, 183 MB — and until 2026-09-29 every deploy carried it to the
# appliance. The Pi reads the DERIVED tables staged above and nothing else of
# it. An exclude does not delete what an earlier deploy already put there;
# `rm -rf ~/osmose/ref` on the Pi, once, is the other half.
rsync -az --delete -e "ssh ${SSH_OPTS[*]}" \
    --exclude '.git' --exclude '.venv' --exclude '.worktrees' --exclude 'ref' \
    --exclude '__pycache__' --exclude '*.pyc' --exclude '.pytest_cache' \
    --exclude 'preset_database.json' --exclude 'preset_database.json.*' \
    --exclude '*.db' --exclude '*.db-wal' --exclude '*.db-shm' \
    ./ "$HOST:$DEST/"

if ! $install_mode; then
    echo "==> done. The running surface will reload itself within ~3s."
    exit 0
fi

echo "==> running the installer on $HOST"
# Everything about how the Pi is set up lives in deploy/pi/install.sh so there
# is one place to read, and so it can be run directly on the Pi too.
ssh -t "${SSH_OPTS[@]}" "$HOST" "$DEST/deploy/pi/install.sh ${INSTALL_ARGS:-}"
exit 0

