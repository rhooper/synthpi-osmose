#!/bin/sh
# The whole X session: nothing but the surface.
#
# Installed as an lightdm session (the `osmose.desktop` entry install.sh writes
# to /usr/share/xsessions) and reached by
# autologin, so the panel goes from power-on to controls with no desktop, no
# panel bar and no cursor in between.
#
# The loop is deliberate. The app re-execs itself on deploy (--reload), which
# the loop never notices because os.execv keeps the same pid. But if the app
# genuinely dies, the loop brings it back rather than dropping the panel to a
# blank screen. ssh remains the way in if it ever crash-loops.

APP_DIR="${OSMOSE_DIR:-$HOME/osmose}"

# No blanking, no screensaver, no power management — this is an instrument.
xset s off
xset -dpms
xset s noblank

# The pointer is hidden by the app itself (osmose/qt/cursor.py), scoped to
# its own window and only while input is coming from touch. unclutter would
# blank it across the entire session, including anything else on the display.
#
# ...but the app can only speak for ITS OWN WINDOW, and there are moments when
# there isn't one. `--reload` re-execs the process on deploy, which destroys the
# window and builds a new one several seconds later; the loop below restarts the
# app outright if it ever dies. In both gaps the pointer is over the X ROOT
# window, whose cursor on a bare session is the default black X — nothing here
# ever set one, which is why an X appeared on the panel and why it never
# happened on a desktop, where the session manager sets a root cursor.
#
# So blank the root cursor too. xsetroot touches ONLY the root window, so unlike
# unclutter it still leaves every other client free to choose its own — the
# distinction the paragraph above is about. It needs a bitmap and a mask, and an
# empty pair is written here rather than shipped, so there is no file to lose.
#
# SIXTEEN BY SIXTEEN, measured against the xsetroot on this machine and not
# chosen for looks. An all-zero 1x1 is rejected outright ("bad bitmap format
# file") and 8x8 is rejected as "hotspot is outside cursor bounds"; 16x16 is
# the first size it accepts, and the hotspot is stated rather than left to a
# default that clearly is not 0,0. Nothing is drawn either way — every bit is
# zero and the mask is the same file, so no pixel of it is ever painted.
#
# Failure is not fatal: a visible pointer is worse than no pointer and better
# than no surface.
BLANK="${XDG_RUNTIME_DIR:-/tmp}/osmose-blank-cursor.xbm"
cat > "$BLANK" <<'XBM'
#define blank_width 16
#define blank_height 16
#define blank_x_hot 0
#define blank_y_hot 0
static char blank_bits[] = {
   0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
   0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
   0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
   0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
XBM
xsetroot -cursor "$BLANK" "$BLANK" \
    || echo "xsetroot failed — the root cursor stays visible" >&2

cd "$APP_DIR" || exit 1

# The panel is a 400x1280 portrait panel mounted on its side, so the surface
# has to be turned. It is turned HERE, by Qt, and deliberately NOT by X:
# Option "Rotate" in xorg.conf puts the modesetting driver on a shadow
# framebuffer with page flipping disabled, and the tearing that causes looked
# like a refresh fault on this panel. Override with OSMOSE_ROTATE if the panel
# is ever remounted the other way up.
# 270, not 90: verified on the panel as mounted. 90 renders it upside down.
ROTATE="${OSMOSE_ROTATE:-270}"

# The venv install.sh builds, if there is one. Debian 12 and later mark the
# system Python as externally managed (PEP 668), so `pip install --user` is
# refused outright and everything pip supplies — PySide6 above all — lives in
# $APP_DIR/.venv instead. Falling back to system python3 keeps this working on
# the old 32-bit image, where PySide2 comes from apt and there is no venv at
# all. Getting this wrong does not fail loudly: the app starts, fails to import
# its Qt binding, and the panel stays black.
# POSIX `[`, not bash's `[[`. This file is #!/bin/sh, which on Debian is DASH,
# and dash has no `[[` — it reported "[[: not found", the test came back
# non-zero, and the fallback silently chose the system python3. The app then
# started, failed to import its Qt binding, and the panel stayed black with the
# reason ten lines up in .xsession-errors. tests/test_deploy_scripts.py now
# refuses bashisms in any #!/bin/sh script for exactly this reason.
PY="$APP_DIR/.venv/bin/python3"
[ -x "$PY" ] || PY="python3"
echo "using $PY" >&2

# ── WHICH APP, AND WHICH SURFACE ─────────────────────────────────────────────
#
# `v2` is the rewrite's shell — the new core, the new conversation, the new
# store. A8 made it able to draw EITHER picture, which is what let the
# instrument be driven by everything Stage A built while the surface stayed the
# one that was known to work.
#
# ─── THE STAGE B SURFACE IS THE DEFAULT AS OF B3, 2026-08-02 ────────────────
#
# It draws the header, the macro bay, the control row and the preset panel, and
# every one of those is pixel-identical to v1 where it has been built —
# `--compare` is 0 pixels on all four regions. What it CANNOT do is pick a
# preset: there is no browser until B4, so **the instrument's own front panel is
# the only way to change sounds while this is the default**. That is a deliberate
# choice by the owner and not an oversight.
#
# ── ONE APP, ONE SURFACE, ONE DATABASE (B7) ──────────────────────────────────
#
# There were two of each for the whole of Stage B, and `OSMOSE_SURFACE=v1` /
# `OSMOSE_APP=v1` were the way out of a bad night without a deploy. B7 deleted
# v1, so neither exists any more and the rollback is a checkout:
#
#     git checkout v1-final && scripts/deploy.sh --install
#
# ...and v1 needs its own database, which is `~/osmose/preset_database.db` on
# this machine and `preset_database.json` in the private osmose-data
# repository (in this tree until 2026-09-28). THE TWO CANNOT SHARE A
# FILE: v2 migrates whatever it opens to Alembic revision 0007 and v1's chain
# stops at 0004, after which `upgrade()` fails, the store marks itself
# untrustworthy, and the panel comes up with an EMPTY BROWSER. v2 keeps its own
# at `~/osmose-data/`, which holds the full 640-slot capture, raw messages and
# all. That directory holds the database AND NOTHING ELSE — it was
# `~/osmose-v2/` and was a whole second checkout of the repo while both versions
# were deployed, which made the name a version number rather than a purpose. They reconcile through the JSON export, never by swapping the file.
OSMOSE_DB_URL="${OSMOSE_DB_URL:-sqlite:///$HOME/osmose-data/preset_database_v2.db}"
export OSMOSE_DB_URL
MODULE="osmose.qt.app"
# THE TCP LISTENER IS OPT-IN, since 2026-09-28. The unix socket is always
# there — reaching it already means being the app's user — and a listener on
# the network is an act rather than a default (osmose/control/paths.py says
# the same about the bind address). `install.sh --control-bind 0.0.0.0` (or
# 127.0.0.1 for loopback only) writes OSMOSE_CONTROL_BIND into the session
# entry, and the flag NEEDS ~/.osmose/control.token: install.sh generates it
# then (--control-token-init), and it is copied to the other machine by hand.
# Starting with the flag and no token is FATAL, not a warning — see
# docs/superpowers/specs/archive/2026-08-05-control-socket-design.md §2.
# 2026-08-05 to 2026-09-28 this line passed 0.0.0.0:5510 unconditionally,
# which also meant a fresh install with no token could not start at all.
# A DEPLOY THAT CHANGES THESE ARGUMENTS CANNOT BE PICKED UP BY --reload:
# `sudo systemctl restart lightdm` after any edit here.
set -- --full --reload --rotate "$ROTATE"
if [ -n "${OSMOSE_CONTROL_BIND:-}" ]; then
    set -- "$@" --control-tcp "$OSMOSE_CONTROL_BIND:5510"
fi
echo "using $PY -m $MODULE $*" >&2

while true; do
    "$PY" -m "$MODULE" "$@"
    status=$?
    echo "surface exited ($status) — restarting" >&2
    # Exit 3 is "no derived Haken header tables" (osmose/wire/haken_header.py,
    # INSTALL.md § The header): nothing a restart fixes, and the instructions
    # it just printed would repeat thirty times a minute in .xsession-errors.
    # Wait a minute instead; a deploy that stages them still lands.
    if [ "$status" -eq 3 ]; then
        sleep 60
    else
        sleep 2
    fi
done
