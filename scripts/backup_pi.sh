#!/usr/bin/env bash
# backup_pi.sh — take everything off the Pi that a reimage would destroy.
#
#   scripts/backup_pi.sh [destination]
#
# Default destination is ../pi-backup-<date>, DELIBERATELY OUTSIDE THE REPO:
# this captures wpa_supplicant.conf, which holds the wifi PSK in clear, and a
# secret does not belong in git even a local-only one.
#
# What is worth taking, and what is not:
#
#   THE PRESET DATABASE is the only truly irreplaceable thing here — it was
#   built by LOADING every preset in turn, about two seconds each and audible,
#   because names cannot be read in bulk from this instrument. The repo tracks
#   an export of it, but the export only carries NAMED rows: the live database
#   also holds "scanned and holds nothing" markers with a NULL name, and those
#   are what stop a resumed scan retrying every gap. So the raw .db comes too.
#
#   THE WIFI CONFIG matters more than it looks. This Pi has eth0 DOWN and lives
#   on wlan0, so an image that comes up without the network is an image with no
#   way back into it.
#
#   THE CONFIG FILES are mostly reproducible from deploy/pi/install.sh, but
#   they are taken anyway as the record of what was actually RUNNING and
#   working — an installer is a claim and these are the evidence.
#
# Created 2026-07-29, before reimaging to 64-bit for Qt 6.

set -euo pipefail

# `OSMOSE_HOST` FIRST, because that is what `deploy.sh` takes and the two
# being different is how a backup silently goes to the wrong machine — or, as
# happened here, to no machine: bare `synthpi` resolves through a DNS search
# domain to a Cloudflare address on this Mac, and the failure looks exactly
# like a Pi that is switched off. `OSMOSE_PI` is still honoured so an old
# invocation does not break.
HOST="${OSMOSE_HOST:-${OSMOSE_PI:-synthpi.local}}"
# OBSERVED, 2026-07-30: this substitution returned TWO lines, so DEST held an
# embedded newline, `mkdir -p` made a directory literally named
# "synthpi-osmose<newline>", and the whole backup went inside it — written
# correctly, verified correctly by the check at the bottom, and findable by
# nothing. `ls` showed the repo name twice with a blank line between.
#
# The mechanism is not proven. `cd` printing its destination when CDPATH is
# consulted is the usual cause and CDPATH IS set on this machine
# (`.:$HOME:$HOME/Devel:...`), but the failure did not
# reproduce under `zsh -c` or `bash -c` with CDPATH set, so something about the
# interactive environment is doing it and this comment should not pretend
# otherwise. `CDPATH= cd --` costs nothing and closes the usual cause; the
# `--` additionally stops a destination beginning with `-` being read as a
# flag. If a stray newline ever comes back, it was something else.
DEST="${1:-$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)/../pi-backup-$(date +%Y%m%d-%H%M%S)}"

mkdir -p "$DEST"/{data,config,system}
echo "==> backing up $HOST to $DEST"

# ── The data ─────────────────────────────────────────────────────────────────
# BOTH DATABASES, and getting this wrong at B7 would have been unrecoverable.
# This script fetched `osmose/preset_database.db` alone — v1's — and v2 keeps
# its own at `osmose-data/preset_database_v2.db` because the two CANNOT share a
# file: v2 migrates what it opens to Alembic revision 0007 and v1's chain stops
# at 0004, after which v1 marks the store untrustworthy and comes up with no
# library at all. So for the whole of Stage B this backed up the copy that was
# about to be DELETED and not the copy that was about to become the only one.
#
# v2's is also the bigger claim: 7.0 MB against 2.8, because it holds each
# preset's raw dump messages where v1 holds the decoded snapshot.
echo "--> preset databases"
scp -q "$HOST:osmose/preset_database.db" "$DEST/data/preset_database.db" \
    2>/dev/null || echo "    (no v1 database — expected after the B7 cutover)"
scp -q "$HOST:osmose-data/preset_database_v2.db" \
    "$DEST/data/preset_database_v2.db" \
    || echo "    (NO v2 DATABASE — this is the one that matters)"

# A fresh export as well as the raw file. SQLite is a good store and a poor
# diff; this is the copy a human can read, and the one that survives a
# schema the next machine cannot open.
# Exported LOCALLY from the copy just taken, not on the Pi: it proves the file
# that came across is readable, which is the one thing a backup has to be.
# FROM v2's, which is the live one. Read-only — `export` opens the file that
# came across, in the backup directory, never the Pi's and never the repo's.
OSMOSE_DB_URL="sqlite:///$DEST/data/preset_database_v2.db" \
    python3 "$(dirname "$0")/presets_db.py" export --json "$DEST/data/preset_database.json" \
    >/dev/null 2>&1 || echo "    (export failed — the raw .db above is the copy that matters)"

echo "--> historical database backups"
scp -qr "$HOST:preset-backups" "$DEST/data/" 2>/dev/null || echo "    (none)"

# ── Getting back in ──────────────────────────────────────────────────────────
echo "--> network and access"
ssh "$HOST" 'sudo cat /etc/wpa_supplicant/wpa_supplicant.conf' > "$DEST/config/wpa_supplicant.conf" 2>/dev/null \
    || echo "    (no wpa_supplicant.conf)"
scp -q "$HOST:.ssh/authorized_keys" "$DEST/config/authorized_keys" 2>/dev/null || true
ssh "$HOST" 'hostname; id -un; id -u' > "$DEST/config/identity.txt"

# ── What was actually running ────────────────────────────────────────────────
echo "--> boot, X11 and session config"
ssh "$HOST" 'sudo tar -c -C / boot/config.txt boot/cmdline.txt \
                 etc/X11/xorg.conf.d etc/lightdm 2>/dev/null' \
    | tar -x -C "$DEST/config" 2>/dev/null || echo "    (partial)"

echo "--> system facts"
{
    echo "# Captured $(date -u +%FT%TZ) from $HOST"
    echo
    ssh "$HOST" 'echo "## uname"; uname -a
                 echo; echo "## os-release"; cat /etc/os-release
                 echo; echo "## dpkg architecture"; dpkg --print-architecture
                 echo; echo "## glibc"; ldd --version | head -1
                 echo; echo "## python"; python3 -V
                 echo; echo "## memory"; free -h
                 echo; echo "## disk"; df -h /
                 echo; echo "## MIDI ports"; aconnect -o 2>/dev/null || true
                 echo; echo "## display"; DISPLAY=:0 xrandr 2>/dev/null | head -5 || true'
} > "$DEST/system/facts.txt" 2>&1

echo "--> installed packages"
ssh "$HOST" 'dpkg-query -W -f="\${binary:Package}\t\${Version}\n"' > "$DEST/system/packages.tsv"
ssh "$HOST" 'apt-mark showmanual' > "$DEST/system/packages-manual.txt" 2>/dev/null || true
ssh "$HOST" 'python3 -m pip freeze' > "$DEST/system/pip-freeze.txt" 2>/dev/null || true

echo "--> last session log"
scp -q "$HOST:.xsession-errors" "$DEST/system/xsession-errors.txt" 2>/dev/null || true

# ── Prove it ─────────────────────────────────────────────────────────────────
echo
echo "==> verifying"
python3 - "$DEST" <<'PY'
import sqlite3, sys, pathlib
dest = pathlib.Path(sys.argv[1])

# THE v2 DATABASE IS THE ONE THAT MUST BE THERE. v1's is optional after the
# B7 cutover and absent from a machine that never ran it; a verifier that
# failed on the old file would fail every backup from then on, and one that
# passed on the old file alone would report a successful backup of nothing
# that matters.
def check(path, *, required):
    if not path.exists():
        if required:
            sys.exit(f"FAILED: {path.name} did not come across")
        print(f"    {path.name}: absent (fine — v1 is gone)")
        return
    c = sqlite3.connect(path)
    rows = c.execute("select count(*) from presets").fetchone()[0]
    named = c.execute(
        "select count(*) from presets where name is not null").fetchone()[0]
    print(f"    {path.name}: {rows} rows, {named} named "
          f"({path.stat().st_size} bytes)")
    if required and rows == 0:
        sys.exit(f"FAILED: {path.name} is empty")

check(dest / "data/preset_database_v2.db", required=True)
check(dest / "data/preset_database.db", required=False)
for want in ("config/wpa_supplicant.conf", "config/authorized_keys",
             "config/boot/config.txt", "system/packages.tsv"):
    p = dest / want
    print(f"    {'ok  ' if p.exists() and p.stat().st_size else 'MISS'} : {want}")
PY

echo
echo "==> done: $DEST"
echo "    NOTE: config/wpa_supplicant.conf holds the wifi PSK in clear."
echo "    This directory is outside the repo on purpose. Do not commit it."
