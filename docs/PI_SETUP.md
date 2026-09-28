# Raspberry Pi setup

## The short version

```bash
scripts/deploy.sh --install          # from the Mac: rsync, then install
~/osmose/deploy/pi/install.sh --dry-run     # on the Pi: see what would change first
```

`deploy/pi/install.sh` takes a stock Raspberry Pi OS image to a running surface: panel
rotation, touch rotation, dependencies, the X session and autologin. It is idempotent, has a
`--dry-run`, and derives the touch matrix from the same `--rotate` flag as the display so the
two cannot drift apart.

The rest of this document is why it does what it does.

---

## What is actually running

Read off the Pi on **2026-08-02**, not assumed. This section said "intended future target:
Trixie 64-bit" and "currently running: Bullseye 32-bit armhf" for a week after the reimage
had happened — a setup document describing a machine two OS releases behind the one in front
of it, while announcing the present as the future.

| | |
|---|---|
| OS | **Debian 13 (Trixie), 64-bit arm64, Lite** — kernel 6.18.34+rpt-rpi-v8 |
| Python | 3.13.5 system; the app's venv is **3.14.3** (pyenv) — the floor in `pyproject.toml`, and what `install.sh` looks for since 2026-09-28 |
| Qt | PySide6 / **Qt 6.11.1**, X11 under lightdm — NOT eglfs; see the rotation section |
| The app | one process, `osmose.qt.app --full --reload --rotate 270`, **254 MB resident** |
| Memory | 3,795 MB total (a 4 GB board — re-read 2026-09-28; the 1 GB board this was first written against is gone) |
| Storage | 15 GB card, 4.0 GB used |

## The hardware, as measured

Read off the running Pi on 2026-07-27, not assumed:

| | |
|---|---|
| Board | Raspberry Pi 4 Model B Rev 1.1, **4 GB RAM** since the board swap (1 GB, 905 MB usable, on 2026-07-27) |
| Panel | Waveshare 7.9", **HDMI variant** — appears as `card0-HDMI-A-1`, native mode **400×1280** |
| Touch | `WaveShare WaveShare` on `event0`, USB HID |
| Touch protocol | **Multitouch protocol B** — `ABS_MT_SLOT`, `ABS_MT_POSITION_X/Y`, `ABS_MT_TRACKING_ID` all present |

> **The panel is the HDMI variant, not DSI.** Any guidance mentioning
> `dtoverlay=vc4-kms-dsi-waveshare-panel` does not apply here. The panel is detected over EDID —
> the old `config.txt` contained no display configuration at all beyond stock
> `display_auto_detect=1` and `dtoverlay=vc4-kms-v3d`.

Genuine multitouch is confirmed at the kernel level, so any single-touch behaviour observed
later is a userspace or compositor problem, not the panel.

## Why 64-bit Lite

The previous install was Raspbian **Bullseye (Debian 11), 32-bit armhf, glibc 2.31, Python 3.9**
— two releases behind, no longer offered for the Pi, and security support ending August 2026.

Two hard constraints drove the reimage rather than an upgrade:

- **PySide6 publishes wheels for x86_64 and aarch64 only, never armhf.** No dist-upgrade crosses
  32→64 bit; that requires a fresh image regardless.
- PySide6 wheels need **glibc ≥ 2.39**. Bullseye has 2.31, Bookworm 2.36, **Trixie 2.41**.

Lite rather than Desktop because `eglfs` talks to KMS/DRM and evdev directly. With no compositor
in the picture we avoid labwc's `mouseEmulation=yes` default, which collapses every touch into a
single emulated mouse pointer before any client sees it — and would silently kill multitouch.
On the 1 GB board this was measured on the saved RAM mattered too.

## Reference: the Bullseye X11 configuration

Preserved verbatim in `deploy/reference/x11-bullseye/`. It is superseded by the eglfs setup
below, but it records **known-good values** — particularly the touch transform, which was
derived on this exact panel.

| File | What it established |
|---|---|
| `98-monitor-rotate.conf` | `Option "Rotate" "left"` on HDMI-1 — 90° CCW gives 1280×400 |
| `99-waveshare-touch.conf` | `TransformationMatrix "0 -1 1  1 0 0  0 0 1"` — the matching 90° CCW touch transform |
| `10-blanking.conf` | DPMS and all blank/standby/suspend timeouts disabled |

The touch matrix is the standard 90°-counter-clockwise rotation. Read as rows:
`x' = -y + 1`, `y' = x`.

## Trixie Lite setup

### 1. Image

Raspberry Pi Imager → **Raspberry Pi OS Lite (64-bit)**, Trixie. Set hostname `synthpi`,
enable SSH, and preload the wifi credentials and your public key in the Imager's advanced options.

### 2. Display rotation — do it in KMS, not in userspace

Because the panel is HDMI and natively portrait, rotate at the kernel level so everything above
it (console, Qt, plymouth) sees 1280×400 already. In `/boot/firmware/cmdline.txt`, append to the
single existing line:

```
video=HDMI-A-1:400x1280M@60,rotate=90 consoleblank=0
```

`consoleblank=0` replaces the old `10-blanking.conf` — there is no X server to disable DPMS in.

### 3. Touch rotation

KMS rotation does **not** rotate touch input; that stays a separate concern, exactly as it was
under X11. Qt's evdev touch plugin takes a rotation parameter:

```
QT_QPA_EGLFS_INTEGRATION=eglfs_kms
QT_QPA_GENERIC_PLUGINS=evdevtouch:/dev/input/event0:rotate=90
```

Match the device by path only after pinning it with a udev rule — `event0` is not stable across
reboots or USB re-enumeration.

> **Verify before writing UI code.** Confirm that a 90° KMS rotation plus `rotate=90` on the
> touch plugin agree, rather than compounding into 180°. If they fight, the fallback is to leave
> KMS unrotated and use `QT_QPA_EGLFS_ROTATION=90`, which rotates scene and input together.

### 4. Packages

*Superseded by `deploy/pi/install.sh`, which finds a Python 3.14 and builds
the venv itself; kept as the record of the first bring-up.*

```bash
sudo apt update && sudo apt install -y python3-pip python3-venv libgles2 libegl1 evtest
python3 -m venv --system-site-packages ~/osmose-venv
~/osmose-venv/bin/pip install PySide6-Essentials mido python-rtmidi pyyaml pyserial
```

`PySide6-Essentials` rather than the full `PySide6` — it excludes WebEngine and the other large
modules, which mattered on the 1 GB board this was written on.

### 5. Serial MIDI (later, Phase 5)

In `/boot/firmware/config.txt`:

```
enable_uart=1
dtoverlay=disable-bt
dtoverlay=midi-uart0
```

`midi-uart0` installs a fake UART clock scaled by 38400/31250, so **opening the port at 38400
puts exactly 31250 on the wire**. Bluetooth owns `ttyAMA0` on a Pi 4, hence `disable-bt`; always
use PL011, never the mini-UART. Also disable the serial console — the old `cmdline.txt` had
`console=serial0,115200`, which must go.

## Day-one verification

Run these before writing UI code. Each can invalidate design work.

```bash
# 1. Multitouch reaches userspace — press three fingers, expect three distinct
#    ABS_MT_TRACKING_ID slots. The kernel reports protocol B, so this should pass.
sudo evtest /dev/input/event0

# 2. Raw drag latency. Some Waveshare Goodix panels ship firmware-level 5-stage
#    moving-average smoothing worth ~300ms of drag lag. That is a driver defect no
#    toolkit can fix, so rule it out before blaming Qt.
sudo evtest /dev/input/event0 | ts '%.s'   # moreutils

# 3. eglfs actually starts and reports 1280x400 the right way up.
QT_QPA_PLATFORM=eglfs QT_LOGGING_RULES='qt.qpa.*=true' ~/osmose-venv/bin/python -c \
  "from PySide6.QtWidgets import QApplication; a=QApplication([]); print(a.primaryScreen().geometry())"
```
