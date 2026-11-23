#!/usr/bin/env bash
#
# install.sh — take a stock Raspberry Pi OS image to a running Osmose control
# surface: panel rotation, touch rotation, dependencies, and autostart.
#
# Run it ON the Pi, from the deployed tree:
#
#     ~/osmose/deploy/pi/install.sh
#     ~/osmose/deploy/pi/install.sh --rotate right --no-restart
#
# Or from the Mac, which rsyncs first:  scripts/deploy.sh --install
#
# Idempotent — safe to re-run after changing a flag or upgrading the OS.
#
# Created 2026-07-27.

set -euo pipefail
unset CDPATH

# ── Defaults ──────────────────────────────────────────────────────────────────

ROTATE=270                        # degrees the APP turns its surface; verified on this panel
OUTPUT=""                         # autodetected if empty
TOUCH_PRODUCT="WaveShare"         # xinput MatchProduct substring
APP_USER="${SUDO_USER:-$USER}"
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." >/dev/null && pwd)"
RESTART=true
DRY_RUN=false
PYTHON=""                         # interpreter for the venv; the first 3.14+ found if empty
CONTROL_BIND=""                   # TCP control listener bind address; none = unix socket only

usage() {
    sed -n '2,17p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
    cat <<EOF

Options:
  --rotate <0|90|180|270>                how far the APP turns its surface (default: $ROTATE)
  --output <name>                        X output, e.g. HDMI-1 (default: autodetect)
  --touch-product <substring>            touchscreen match string (default: $TOUCH_PRODUCT)
  --user <name>                          account to autologin (default: $APP_USER)
  --dir <path>                           where the app lives (default: $APP_DIR)
  --python <path>                        interpreter to build the venv with (default: the first 3.14+ found)
  --control-bind <addr>                  also listen for control on TCP 5510 at this address
                                         (0.0.0.0 for the LAN, 127.0.0.1 for loopback; default: unix socket only)
  --no-restart                           configure but do not restart lightdm
  --dry-run                              print what would change, touch nothing
  -h, --help
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --rotate)        ROTATE="$2"; shift 2 ;;
        --output)        OUTPUT="$2"; shift 2 ;;
        --touch-product) TOUCH_PRODUCT="$2"; shift 2 ;;
        --user)          APP_USER="$2"; shift 2 ;;
        --dir)           APP_DIR="$2"; shift 2 ;;
        --python)        PYTHON="$2"; shift 2 ;;
        --control-bind)  CONTROL_BIND="$2"; shift 2 ;;
        --no-restart)    RESTART=false; shift ;;
        --dry-run)       DRY_RUN=true; RESTART=false; shift ;;
        -h|--help)       usage; exit 0 ;;
        *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

say()  { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
note() { printf '    %s\n' "$*"; }
warn() { printf '    \033[33m!  %s\033[0m\n' "$*" >&2; }
die()  { printf '\n\033[31mfailed: %s\033[0m\n' "$*" >&2; exit 1; }

run() {
    if $DRY_RUN; then printf '    would run: %s\n' "$*"; else "$@"; fi
}

write_file() {
    # write_file <path> <<<content — via sudo, or echo it under --dry-run
    local path="$1" content
    content="$(cat)"
    if $DRY_RUN; then
        printf '    would write %s:\n' "$path"
        printf '%s\n' "$content" | sed 's/^/        /'
        return
    fi
    printf '%s\n' "$content" | sudo tee "$path" >/dev/null
    note "wrote $path"
}

# ── Rotation tables ───────────────────────────────────────────────────────────
#
# Display rotation and touch rotation are separate settings, and getting them
# THERE IS NO TOUCH MATRIX ANY MORE, and that is the point.
#
# This used to derive an X touch matrix from an X display rotation, because the
# two are separate settings and getting them inconsistent is the easiest
# mistake here. That whole class of bug is now gone: X does not rotate at all.
# The APP turns its own surface, and Qt maps input through the same transform
# it draws with, so the picture and the finger cannot disagree.
#
# X-side rotation was also what made the panel tear. Option "Rotate" puts the
# modesetting driver on a shadow framebuffer and disables page flipping; on
# this panel that read as a high-frequency refresh or interlace fault.

case "$ROTATE" in
    0|90|180|270) ;;
    *) die "--rotate must be one of: 0 90 180 270 (got '$ROTATE')" ;;
esac

# ── PYTHON 3.14, OR NOTHING ───────────────────────────────────────────────────
#
# `pyproject.toml` says `requires-python = ">=3.14"` and the floor is
# load-bearing: every `from __future__ import annotations` is gone from the
# tree, so an unquoted forward reference (`osmose/store/presets.py`'s
# `RecordResult.row: Row | None`, with `Row` defined below it) is legal only
# under PEP 649. On 3.13 that is a NameError on the first import of the store.
# Trixie's system python3 is 3.13.5, so until 2026-09-28 this installer built
# a venv that could not import the app; the owner's own Pi worked because its
# venv had been built by hand from pyenv's 3.14.3. Now the interpreter is
# FOUND — `--python`, then `python3.14`/`python3.15` on PATH, then pyenv's
# under the app user's home, then whatever `python3` is — and each candidate
# has to say it is 3.14 or newer, or the install stops here and says how to
# get one.
py_is_314() {
    "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 14) else 1)' \
        >/dev/null 2>&1
}

find_python() {
    local home cand
    home=$(getent passwd "$APP_USER" | cut -d: -f6)
    if [[ -n "$PYTHON" ]]; then
        py_is_314 "$PYTHON" && { echo "$PYTHON"; return 0; }
        die "--python $PYTHON is $("$PYTHON" --version 2>&1), below the 3.14 floor"
    fi
    for cand in python3.15 python3.14 \
                "$home"/.pyenv/versions/3.1[4-9].*/bin/python3 python3; do
        if [[ "$cand" == /* ]]; then
            [[ -x "$cand" ]] || continue
        else
            cand=$(command -v "$cand" 2>/dev/null) || continue
        fi
        py_is_314 "$cand" && { echo "$cand"; return 0; }
    done
    return 1
}

# ── 0. Preflight ──────────────────────────────────────────────────────────────

say "Preflight"

[[ -f /etc/os-release ]] || die "not a Linux system I recognise"
. /etc/os-release
note "os        : ${PRETTY_NAME:-unknown}"
note "arch      : $(dpkg --print-architecture)"
PY_BOOT=$(find_python) || die "no Python 3.14+ found (system python3 is $(python3 --version 2>&1)).
  The floor is load-bearing — see pyproject.toml. Either:
    pyenv:  curl https://pyenv.run | bash && pyenv install 3.14.3
    uv:     curl -LsSf https://astral.sh/uv/install.sh | sh && uv python install 3.14
  or pass --python /path/to/python3.14"
note "python    : $PY_BOOT ($("$PY_BOOT" --version 2>&1))"
note "app dir   : $APP_DIR"
note "user      : $APP_USER"
# No touch matrix is reported because there is not one any more, and that is
# the feature: display rotation and touch rotation used to be two settings
# derived from this one flag, which is precisely how they drifted apart. Qt maps
# input through the same transform it draws with, so the picture and the finger
# cannot disagree. This line still named the variable that used to hold it, and
# under `set -u` that is a hard failure — it just never ran again after the
# matrix was removed, so nobody found out until the first install on a fresh
# machine.
note "rotation  : $ROTATE  (the APP turns itself; X stays at native)"

[[ -f "$APP_DIR/osmose/qt/app.py" ]] \
    || die "no app at $APP_DIR — deploy the tree first, or pass --dir"

id "$APP_USER" >/dev/null 2>&1 || die "no such user: $APP_USER"

if [[ -z "$OUTPUT" ]]; then
    # Prefer a connected output from DRM, which works with no X running.
    for card in /sys/class/drm/card*-*/; do
        [[ "$(cat "$card/status" 2>/dev/null)" == connected ]] || continue
        OUTPUT="$(basename "$card")"
        OUTPUT="${OUTPUT#card*-}"                 # card0-HDMI-A-1 -> HDMI-A-1
        OUTPUT="${OUTPUT/HDMI-A-/HDMI-}"          # xrandr calls it HDMI-1
        break
    done
fi
[[ -n "$OUTPUT" ]] || die "no connected display found — pass --output"
note "output    : $OUTPUT"

if ! sudo -n true 2>/dev/null; then
    note "sudo password will be requested"
fi

# ── 1. Dependencies ───────────────────────────────────────────────────────────

say "Installing dependencies"

# WHERE PYTHON PACKAGES GO, and why it is not `pip install --user` any more.
#
# Debian 12 and later — which is every 64-bit image worth using — mark the
# system Python as EXTERNALLY MANAGED (PEP 668), and `pip install --user`
# refuses outright with `error: externally-managed-environment`. It is not a
# warning and there is no fallback: the install simply stops. Bullseye had no
# such thing, so nothing here ever hit it.
#
# A venv is the answer rather than --break-system-packages, because this
# machine is an appliance whose whole job is running one program: there is
# nothing to be gained from putting that program's dependencies where every
# other program can trip over them. `--system-site-packages` was meant to keep
# the apt-installed ones (python3-rtmidi, python3-yaml) visible; on a 3.14
# venv it cannot — apt's are 3.13's dist-packages — so those three are asked
# for by trying, below, like everything else pip supplies.
#
# scripts/deploy.sh already excludes .venv from its rsync, so a deploy
# cannot clobber it, and session.sh prefers it if it exists.
VENV="$APP_DIR/.venv"
PY="$PY_BOOT"
[[ -x "$VENV/bin/python3" ]] && PY="$VENV/bin/python3"

VENV_ANNOUNCED=0
ensure_venv() {
    if [[ -x "$VENV/bin/python3" ]]; then
        # A venv built by an earlier interpreter is a venv that cannot import
        # the app. Said, never silently rebuilt: it is the app user's venv.
        py_is_314 "$VENV/bin/python3" || die "$VENV is $("$VENV/bin/python3" --version 2>&1), below the 3.14 floor — rm -rf $VENV and re-run"
        return 0
    fi
    # Announced once. Under --dry-run the venv is never actually created, so
    # every later caller would re-announce it and the output reads as four
    # separate venvs being built.
    if (( ! VENV_ANNOUNCED )); then
        note "creating $VENV (PEP 668 makes --user impossible on Debian 12+)"
        VENV_ANNOUNCED=1
    fi
    run "$PY_BOOT" -m venv --system-site-packages "$VENV"
    [[ -x "$VENV/bin/python3" ]] && PY="$VENV/bin/python3"
}

# `python3 -m pip`, never the `pip` launcher: a launcher's shebang names the
# interpreter that made the venv, and one moved-and-renamed pyenv later it is
# a file that "cannot execute" while the module runs fine.
pip_into_venv() {
    ensure_venv
    run "$VENV/bin/python3" -m pip install --quiet "$@"
}

# Asked by TRYING, which is the only answer that cannot go stale — and asked
# with the VENV'S pip, which is the one that will do the real install. The
# system pip cannot be used for this: a Lite image has no pip at all
# (`/usr/bin/python3: No module named pip`), so the probe would fail for a
# reason that has nothing to do with the wheel and quietly hand the machine
# Qt 5 — and Trixie DOES package python3-pyside2, so that fallback is live and
# would have been taken silently on a 64-bit machine.
pip_can_get() {
    ensure_venv
    local pip=()
    if [[ -x "$VENV/bin/python3" ]]; then
        pip=("$VENV/bin/python3" -m pip)
    elif python3 -m pip --version >/dev/null 2>&1; then
        pip=(python3 -m pip)
    else
        # Only reachable under --dry-run, where the bootstrap apt above did not
        # really run and so there is no pip to ask. Answering "no" here would be
        # actively misleading: Trixie DOES package python3-pyside2, so the dry
        # run reported "Qt binding: PySide2 (apt)" on a 64-bit machine that will
        # in fact get Qt 6. Fall back to the rule the probe exists to avoid
        # hard-coding — PySide6 ships aarch64 and x86_64 and never armhf — and
        # let the real run confirm it by trying.
        case "$(dpkg --print-architecture)" in
            arm64|amd64) return 0 ;;
            *)           return 1 ;;
        esac
    fi
    "${pip[@]}" download "$1" --no-deps --only-binary=:all: \
        -d /tmp/_wheelprobe >/dev/null 2>&1
}

# BOOTSTRAP FIRST. Everything below needs a venv, and a venv needs python3-venv;
# the probe needs a pip. Neither is on a Lite image, and apt is the only way to
# get them, so this pass runs before any decision is made. It is also where the
# packages that do not depend on the Qt choice live — asking apt twice is
# cheaper than getting the order wrong.
# X and lightdm are in here because a LITE image has neither, and the old
# 32-bit machine was a desktop install where both came for free. Without them
# the install runs almost to the end and then fails writing the session file,
# because /usr/share/xsessions does not exist — which is a confusing way to be
# told "there is no X server on this computer".
#
# Deliberately NOT a desktop environment, only the pieces the appliance needs.
# Raspberry Pi OS's desktop images default to a Wayland compositor, and labwc
# ships <mouseEmulation>yes</mouseEmulation>, which collapses every touch into
# one emulated mouse pointer BEFORE any client sees it — that would break
# multitouch for every toolkit alike, so the compositor must not arrive by
# accident as somebody's dependency.
# WHAT QT 6's XCB PLUGIN NEEDS, which is more than a Lite image carries and
# more than Qt 5 needed. The PySide6 wheel bundles Qt itself but NOT these —
# they are system X libraries — and the failure is memorable: the app starts,
# Qt reports
#
#   qt.qpa.plugin: Could not load the Qt platform plugin "xcb" ... even though
#   it was found
#
# and aborts, which reads as "Qt is broken" rather than "eight small libraries
# are absent". The list is not guessed: it is what `ldd` on the shipped
# libqxcb.so reported as "not found" on a fresh Trixie Lite install.
#
# Only the xcb-cursor one is named in Qt's own message, and installing just
# that leaves seven others missing and the message unchanged.
# FONTS ARE LAYOUT HERE, not decoration, and a Lite image carries almost none.
# The surface is budgeted to the pixel — the FX row is seven controls plus a
# double-wide selector in 1280, the preset panel's column has four pixels of
# slack in 190 — and every one of those budgets was measured against
# PIBOTO CONDENSED, which ships with the Raspberry Pi OS DESKTOP image and not
# with Lite. Left out, osmose/qt/config.py falls down its preference list to DejaVu
# Sans, which is materially wider, and the panel comes up with labels
# overlapping and readings cut off with an ellipsis. Nothing errors: it just
# quietly stops fitting.
#
# fonts-dejavu-extra rides along because it supplies DejaVu Sans Condensed, the
# NEXT entry in that preference list — so if Piboto ever disappears from the
# archive the fallback is still a condensed face rather than a wide one.
#
# fonts-liberation-sans-narrow is a THIRD ROLE and not a replacement for
# Piboto: it serves `config.py`'s own NARROW_FACES list, which only the note
# labels (`VoiceNotes.qml`) ask for, so nothing measured against Piboto moves.
#
# IT IS THE FALLBACK, NOT THE FACE. That list now leads with Oswald, which is
# SHIPPED in `deploy/fonts/` rather than installed — the only way the dev Mac
# and this panel draw the same thing, which they demonstrably did not before.
# This package stays because a bundle can go missing and the role should still
# resolve to something narrow: Debian describes it as "Sans-serif Narrow fonts
# to replace commonly used Arial Narrow", and Arial Narrow was the owner's own
# first ask. It was tried as the primary and measured at 2.7% on an `F#4 G4`
# pair (25.6 -> 24.0px on the sharp, but 18.2 -> 18.6px on the natural), which
# is what sent the search to a bundled face instead. Oswald is 19%.
FONTS=(fonts-piboto fonts-dejavu-core fonts-dejavu-extra
       fonts-liberation-sans-narrow)

XCB_RUNTIME=(
    libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1
    libxcb-render-util0 libxcb-shape0 libxcb-xkb1 libxkbcommon-x11-0
)

say "Installing base packages"
run sudo apt-get update -qq
run sudo apt-get install -y -qq \
    python3-venv python3-pip \
    python3-yaml python3-rtmidi python3-serial \
    xserver-xorg xinit lightdm \
    x11-xserver-utils \
    avahi-daemon libnss-mdns \
    "${FONTS[@]}" \
    "${XCB_RUNTIME[@]}"

# WHICH QT, and the order here is the whole point: prefer Qt 6, accept Qt 5.
#
# PySide6 publishes wheels for aarch64 and x86_64 and NEVER for armhf. That is
# the only thing that rules it out — the glibc figure this comment used to
# carry (">= 2.39") was wrong, and it mattered, because it set the reimage
# target two Debian releases higher than necessary. Measured: the aarch64 wheel
# resolves at manylinux_2_31, which even Bullseye satisfies.
#
# So the test is not "which OS is this" but "can pip actually get a wheel for
# this interpreter" — asked by trying, which is the only answer that cannot be
# out of date. On a 64-bit image that succeeds and we get Qt 6; on the old
# armhf one it fails and Debian's PySide2 takes over. The app runs on either
# so this is a preference, not a requirement.
#
# The Qt 5 QML modules are installed ONLY on the PySide2 path. PySide6-Essentials
# carries QtQuick, QtQuick.Shapes, QtQuick.Window and QtQuick.Controls inside
# the wheel — checked, not assumed — so on Qt 6 the apt ones are dead weight
# that would sit alongside a second, different Qt.
QT_PACKAGES=()
QT_CHOICE=""

if "$PY" -c 'import PySide6' 2>/dev/null; then
    QT_CHOICE="PySide6 (already present)"
elif pip_can_get PySide6-Essentials; then
    QT_CHOICE="PySide6 (pip)"
elif "$PY" -c 'import PySide2' 2>/dev/null; then
    QT_CHOICE="PySide2 (already present)"
elif apt-cache show python3-pyside2.qtquick >/dev/null 2>&1; then
    QT_CHOICE="PySide2 (apt)"
    QT_PACKAGES=(python3-pyside2.qtcore python3-pyside2.qtgui
                 python3-pyside2.qtqml python3-pyside2.qtquick
                 qml-module-qtquick2 qml-module-qtquick-window2
                 qml-module-qtquick-shapes)
else
    die "no Qt binding available: pip has no PySide6 wheel for this platform
     and apt has no python3-pyside2. On 32-bit Raspberry Pi OS the first is
     expected; the second means the apt sources are wrong."
fi
note "Qt binding: $QT_CHOICE"

if (( ${#QT_PACKAGES[@]} )); then
    run sudo apt-get install -y -qq "${QT_PACKAGES[@]}"
fi

# Everything from pip goes through the venv — see ensure_venv above for why
# `pip install --user` is not an option on Debian 12 and later.
case "$QT_CHOICE" in
    "PySide6 (pip)") pip_into_venv PySide6-Essentials ;;
esac

# PySide6-Addons (Qt Quick 3D) was installed here 2026-08-05 to 2026-09-25 for
# the two 3D screensaver pieces, removed with them. An existing venv keeps the
# wheel until somebody `pip uninstall`s it; nothing in the tree imports it.

"$PY" -c 'import mido' 2>/dev/null || pip_into_venv mido

# The preset store and its migrations. Both are pure Python and install
# everywhere, including from piwheels on armhf. Alembic runs when the database
# is opened, so without it the surface still comes up but the preset browser
# reports that it could not open the store and refuses to write.
"$PY" -c 'import sqlalchemy' 2>/dev/null || pip_into_venv 'sqlalchemy>=2.0'
"$PY" -c 'import alembic' 2>/dev/null || pip_into_venv 'alembic>=1.13'

# apt's python3-yaml / -serial / -rtmidi above are the SYSTEM interpreter's
# and a 3.14 venv sees none of them, so each is asked for the same way.
# python-rtmidi has no cp314 aarch64 wheel (checked 2026-09-28), so it builds
# from source — the toolchain and the ALSA headers come first, and only then.
"$PY" -c 'import yaml' 2>/dev/null || pip_into_venv pyyaml
"$PY" -c 'import serial' 2>/dev/null || pip_into_venv pyserial
if ! "$PY" -c 'import rtmidi' 2>/dev/null; then
    pip_can_get python-rtmidi \
        || run sudo apt-get install -y -qq build-essential libasound2-dev
    pip_into_venv python-rtmidi
fi

# ── 2. Display and touch ──────────────────────────────────────────────────────

say "Configuring the boot console"

# THE BOOT TEXT, which is a different problem from the surface and has a
# different answer. Everything before the app starts — the kernel's messages,
# fsck, a login prompt if anything goes wrong — is drawn by the framebuffer
# console straight into the panel's native 400x1280 portrait mode, so on a panel
# mounted on its side it runs vertically and is unreadable exactly when you most
# need to read it.
#
# `fbcon=rotate:` fixes only the CONSOLE. It is not the X-side rotation this
# project banned: that was Option "Rotate", which forces the modesetting driver
# onto a shadow framebuffer, disables page flipping and made the panel tear.
# fbcon touches neither X nor KMS scanout, so it cannot bring that back.
#
# The value tracks --rotate, because the console and the surface are correcting
# for the SAME physical mounting. fbcon counts the same direction Qt does.
FBCON_ROTATE=$(( ROTATE / 90 ))
CMDLINE=/boot/firmware/cmdline.txt
[[ -f "$CMDLINE" ]] || CMDLINE=/boot/cmdline.txt

if [[ -f "$CMDLINE" ]]; then
    current="$(cat "$CMDLINE")"
    wanted="$(printf '%s' "$current" | sed -E 's/ *\bfbcon=rotate:[0-9]+//g') fbcon=rotate:$FBCON_ROTATE"
    # cmdline.txt MUST stay a single line — the bootloader reads one line and a
    # stray newline silently drops every parameter after it, which on this file
    # includes the root filesystem.
    wanted="$(printf '%s' "$wanted" | tr -s ' ' | sed 's/^ //;s/ $//')"
    if [[ "$current" == "$wanted" ]]; then
        note "console rotation already set (fbcon=rotate:$FBCON_ROTATE)"
    else
        run sudo cp "$CMDLINE" "$CMDLINE.osmose-backup"
        if $DRY_RUN; then
            note "would set: $wanted"
        else
            printf '%s\n' "$wanted" | sudo tee "$CMDLINE" >/dev/null
            note "set fbcon=rotate:$FBCON_ROTATE in $CMDLINE (takes effect on reboot)"
        fi
    fi
    # Runtime too, so a console switched to before the next reboot is readable.
    [[ -w /sys/class/graphics/fbcon/rotate_all ]] &&
        run sudo sh -c "echo $FBCON_ROTATE > /sys/class/graphics/fbcon/rotate_all" || true
else
    warn "no cmdline.txt found — boot text will stay unrotated"
fi

say "Configuring display and touch"

run sudo mkdir -p /etc/X11/xorg.conf.d

write_file /etc/X11/xorg.conf.d/98-osmose-rotate.conf <<EOF
# Managed by deploy/pi/install.sh — edits will be overwritten.
#
# DELIBERATELY NO ROTATION. The Waveshare 7.9" panel is natively portrait
# (400x1280) and is mounted on its side, but X runs it at its NATIVE
# orientation and the app turns its own surface (session.sh --rotate).
#
# Do not put Option "Rotate" back. It forces the modesetting driver onto a
# shadow framebuffer and disables page flipping, so every repaint tears — on
# this panel that looked like a refresh or interlace fault, and it is what this
# file existed to cause. Rotating in Qt is a GPU transform during drawing.

Section "Device"
    Identifier "vc4"
    Driver "modesetting"
EndSection
EOF

write_file /etc/X11/xorg.conf.d/99-osmose-touch.conf <<EOF
# Managed by deploy/pi/install.sh — edits will be overwritten.
#
# NO TransformationMatrix, on purpose. X shows the panel at its native
# orientation and Qt maps touch through the same transform it draws with, so a
# matrix here would turn the input a second time and your finger would land
# somewhere else. The section stays so libinput is chosen explicitly.

Section "InputClass"
    Identifier "Osmose touch"
    MatchIsTouchscreen "on"
    MatchProduct "$TOUCH_PRODUCT"
    Driver "libinput"
EndSection
EOF

write_file /etc/X11/xorg.conf.d/10-osmose-blanking.conf <<'EOF'
# Managed by deploy/pi/install.sh — edits will be overwritten.
#
# An instrument panel must never blank. Doing it at the server level rather
# than with `xset` means it holds before any session starts.

Section "Extensions"
    Option "DPMS" "Disable"
EndSection

Section "ServerLayout"
    Identifier "ServerLayout0"
    Option "StandbyTime" "0"
    Option "SuspendTime" "0"
    Option "OffTime"     "0"
    Option "BlankTime"   "0"
EndSection
EOF

# ── 3. The session ────────────────────────────────────────────────────────────

say "Installing the session"

[[ -x "$APP_DIR/deploy/pi/session.sh" ]] || run chmod +x "$APP_DIR/deploy/pi/session.sh"

# The session entry is where the appliance's configuration lives: lightdm
# starts it with no shell profile, so anything session.sh needs to know
# arrives as `env` assignments on this one line. `--control-bind` adds
# OSMOSE_CONTROL_BIND, and session.sh passes --control-tcp only when it is set.
write_file /usr/share/xsessions/osmose.desktop <<EOF
[Desktop Entry]
Name=Osmose Surface
Comment=Touch control surface for the Expressive E Osmose
Exec=/usr/bin/env OSMOSE_ROTATE=$ROTATE${CONTROL_BIND:+ OSMOSE_CONTROL_BIND=$CONTROL_BIND} $APP_DIR/deploy/pi/session.sh
Type=Application
DesktopNames=Osmose
EOF

# A TCP listener with no token file is FATAL at startup — the design's own
# rule — so asking for one here also makes the token, as the app user, if it
# is not already there. It stays on this machine; copying it to another is
# a hand's job (INSTALL.md § 3).
if [[ -n "$CONTROL_BIND" ]]; then
    APP_HOME=$(getent passwd "$APP_USER" | cut -d: -f6)
    if [[ ! -f "$APP_HOME/.osmose/control.token" ]]; then
        run sudo -u "$APP_USER" env HOME="$APP_HOME" \
            sh -c "cd $APP_DIR && $PY -m osmose.qt.app --control-token-init"
    else
        note "control token already at $APP_HOME/.osmose/control.token"
    fi
fi

# ── 3b. The control socket's directory ────────────────────────────────────────

say "Installing the control socket directory"

# /run/osmose, made by systemd at every boot. THE APP CANNOT MAKE IT ITSELF:
# /var/run is a symlink to /run, which is drwxr-xr-x root root, and the app runs
# as $APP_USER under lightdm — binding a socket there needs root, which this app
# does not have and should not want.
#
# A mkdir here would work exactly once. /run is a TMPFS and is empty after every
# boot, so the directory would survive until the next power cut and then not —
# and the failure is silent: the app falls back to $XDG_RUNTIME_DIR or $TMPDIR
# while osmosectl, which mirrors the same rules in the same order, is still
# looking in /run. systemd-tmpfiles recreates it before any session starts,
# which is the only place that guarantee can live.
#
# The user is substituted rather than hard-coded: a reimage under a different
# account would otherwise get a directory the app cannot write, which produces
# precisely the silent fallback above.
TMPFILES_SRC="$APP_DIR/deploy/pi/osmose-tmpfiles.conf"
if [[ -f "$TMPFILES_SRC" ]]; then
    write_file /etc/tmpfiles.d/osmose.conf < <(
        sed "s/%OSMOSE_USER%/$APP_USER/g" "$TMPFILES_SRC")
    # ...AND APPLIED NOW, so the socket works without a reboot. `--create`
    # only creates what is missing, so re-running the installer is safe.
    run sudo systemd-tmpfiles --create /etc/tmpfiles.d/osmose.conf
else
    warn "no $TMPFILES_SRC — the control socket will fall back to \$TMPDIR"
fi

# ── 3c. Advertising on the LAN (DNS-SD) ───────────────────────────────────────
#
# avahi publishes `synthpi.local` by itself; these add the SERVICES, so a Mac
# browsing `_ssh._tcp` (Finder, `dns-sd -B`) finds the panel without its IP.
# MULTICAST DOES NOT CROSS A ROUTER: a machine on another subnet sees none of
# this unless the router repeats mDNS (an "mDNS reflector"), measured
# 2026-11-23 with the Mac on 10.76.8.0/22 and the Pi on 10.80.1.0/24.
#
# The control port is advertised ONLY while the TCP listener is on, and taken
# down when it is not — an advertised port nothing answers is a lie the browser
# on the other end has no way to detect.
AVAHI_DIR="$APP_DIR/deploy/pi"
write_file /etc/avahi/services/ssh.service < "$AVAHI_DIR/avahi-ssh.service"
if [[ -n "$CONTROL_BIND" ]]; then
    write_file /etc/avahi/services/osmose-ctl.service < "$AVAHI_DIR/avahi-osmose-ctl.service"
else
    run sudo rm -f /etc/avahi/services/osmose-ctl.service
fi
run sudo systemctl enable --now avahi-daemon
run sudo systemctl reload avahi-daemon

# ── 4. Autologin ──────────────────────────────────────────────────────────────

say "Configuring autologin"

# BOOT TO GRAPHICS, and this is the step whose absence makes everything else
# look fine and do nothing. A LITE image defaults to `multi-user.target` — a
# console — so installing lightdm ENABLES it but nothing ever pulls it in.
# After a reboot the machine comes up on the network, `systemctl is-enabled
# lightdm` says "enabled", the autologin config is exactly right, and the panel
# is black. The only thing that says why is `systemctl get-default`.
#
# On the old desktop image this was already graphical, which is why the
# installer never needed it.
if [[ "$(systemctl get-default 2>/dev/null)" != "graphical.target" ]]; then
    run sudo systemctl set-default graphical.target
    note "boot target: multi-user -> graphical (a Lite image boots to a console)"
else
    note "boot target: graphical.target"
fi

LIGHTDM_CONF=/etc/lightdm/lightdm.conf
[[ -f "$LIGHTDM_CONF" ]] || die "$LIGHTDM_CONF not found — is lightdm installed?"

if $DRY_RUN; then
    note "would set autologin-user=$APP_USER, autologin-session=osmose, user-session=osmose"
else
    sudo cp -n "$LIGHTDM_CONF" "$LIGHTDM_CONF.osmose-backup" 2>/dev/null || true

    set_seat_key() {
        local key="$1" value="$2"
        if grep -qE "^#?$key=" "$LIGHTDM_CONF"; then
            sudo sed -i "s|^#\?$key=.*|$key=$value|" "$LIGHTDM_CONF"
        else
            sudo sed -i "/^\[Seat:\*\]/a $key=$value" "$LIGHTDM_CONF"
        fi
    }

    set_seat_key autologin-user "$APP_USER"
    set_seat_key autologin-session osmose
    set_seat_key user-session osmose
    note "autologin-user=$APP_USER, session=osmose"
fi

# ── 5. Verify ─────────────────────────────────────────────────────────────────

say "Verifying"

ok=true
check() {
    if eval "$2" >/dev/null 2>&1; then note "ok   $1"; else warn "MISSING  $1"; ok=false; fi
}

if ! $DRY_RUN; then
    check "rotation config"  "[[ -f /etc/X11/xorg.conf.d/98-osmose-rotate.conf ]]"
    check "touch config"     "[[ -f /etc/X11/xorg.conf.d/99-osmose-touch.conf ]]"
    check "blanking config"  "[[ -f /etc/X11/xorg.conf.d/10-osmose-blanking.conf ]]"
    check "session entry"    "[[ -f /usr/share/xsessions/osmose.desktop ]]"
    # THE SOCKET DIRECTORY, and it is checked for WRITABILITY rather than for
    # existence: a directory made for the wrong user exists perfectly and the
    # app falls back to $TMPDIR without saying anything, which is the one
    # failure mode this whole arrangement is meant to remove.
    check "control socket dir" "sudo -u $APP_USER test -w /run/osmose"
    check "session runnable" "[[ -x $APP_DIR/deploy/pi/session.sh ]]"
    check "autologin set"    "grep -q '^autologin-session=osmose' $LIGHTDM_CONF"
    check "boots to graphics" "[[ \"\$(systemctl get-default)\" == graphical.target ]]"
    check "lightdm enabled"  "systemctl is-enabled lightdm >/dev/null"
    # $PY, not python3. Everything pip supplies lives in the venv now, so
    # checking the system interpreter reported "MISSING Qt bindings" on a
    # machine where PySide6 was installed and working — a verify step that
    # fails while the thing it verifies is fine is worse than none.
    check "Qt binding"       "cd $APP_DIR && $PY -c 'import PySide6.QtQuick'"
    check "Qt version"       "cd $APP_DIR && $PY -c 'from PySide6.QtCore import qVersion; print(qVersion())'"
    check "parameter map"    "cd $APP_DIR && $PY -c 'from osmose.params import loader; loader.load()'"
    # The DERIVED HakenMidi.h tables, which deploy.sh stages into the tree and
    # without which the app exits 3 with instructions nobody on the panel can
    # read. INSTALL.md § The header.
    check "haken header tables" "cd $APP_DIR && $PY -c 'from osmose.wire import haken_header; haken_header.load()'"
    # THE FLOOR, AND THE ONE MODULE THAT PROVES IT: presets.py is where the
    # unquoted forward reference lives, so importing it is the whole question.
    check "python >= 3.14"   "$PY -c 'import sys; sys.exit(sys.version_info < (3, 14))'"
    check "the app imports"  "cd $APP_DIR && $PY -c 'import osmose.store.presets'"
    if [[ -n "$CONTROL_BIND" ]]; then
        check "control token"    "sudo -u $APP_USER test -f $(getent passwd "$APP_USER" | cut -d: -f6)/.osmose/control.token"
        check "session binds TCP" "grep -q 'OSMOSE_CONTROL_BIND=$CONTROL_BIND' /usr/share/xsessions/osmose.desktop"
    fi
    # Fonts are LAYOUT here. Every width budget on the surface was measured
    # against a condensed face; without one the panel comes up with labels
    # overlapping and readings elided, and nothing anywhere reports an error.
    check "condensed font"   "fc-list : family | grep -qi condensed"

    # Retire the hand-made configs this script replaces. Two Monitor sections
    # agree only by luck, and would fight the moment --rotate changes. Renamed
    # rather than deleted — xorg reads *.conf only, so .superseded is inert and
    # still there if you want to look.
    for stale in 98-monitor-rotate.conf 99-waveshare-touch.conf 10-blanking.conf; do
        path="/etc/X11/xorg.conf.d/$stale"
        if [[ -f "$path" ]]; then
            sudo mv "$path" "$path.superseded"
            note "retired  $stale -> $stale.superseded"
        fi
    done
fi

# ── 6. Start ──────────────────────────────────────────────────────────────────

if $RESTART; then
    say "Restarting lightdm"
    warn "this ends the current desktop session"
    run sudo systemctl restart lightdm
    sleep 6
    if pgrep -f "osmose.qt.app" >/dev/null; then
        note "surface is running (pid $(pgrep -f osmose.qt.app | head -1))"
    else
        warn "surface not running yet — check ~$APP_USER/.xsession-errors"
        ok=false
    fi
else
    say "Not restarting"
    note "apply with: sudo systemctl restart lightdm   (or reboot)"
fi

if $DRY_RUN; then
    say "Dry run — nothing was changed"
elif $ok; then
    say "Done"
else
    say "Done, with warnings above"
    exit 1
fi
