# Installing

Two machines run this tree. A **development machine** (a Mac, in practice)
runs the app in a 1280×400 window, runs the tests, and is where every deploy
starts from. The **Raspberry Pi** runs the app as its whole X session, from
power-on to controls. The tree is the same on both: the Pi's copy arrives by
rsync from the development machine and never carries `.git`.

This file is the *how*. `docs/PI_SETUP.md` is the *why* behind every choice on
the Pi, and `CLAUDE.md` § Commands is the full list of what the tree can do
once it is installed.

---

## 1. The development machine

Needs: **Python 3.14** (the floor in `pyproject.toml`), git, and — only for the
block-diagram tooling — `node` 18 or newer. No display server is needed for
the tests; they run offscreen.

```bash
git clone https://github.com/rhooper/synthpi-osmose.git
cd synthpi-osmose
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # what the app needs
pip install -e '.[dev,tools]'          # ...ruff, xdist, build — and the tooling the suite imports
scripts/install_hooks.sh        # the post-commit and post-merge version tags
scripts/install_hooks.sh --check   # ok post-commit / ok post-merge
```

**The Osmose-specific data is not in this repository.** The scanned
library's export (`preset_database.json`) and the exported preset archive
(`presets/`) are the vendors' factory presets and live in a private
repository, `osmose-data`, checked out beside this tree (`../osmose-data`) or
wherever `OSMOSE_DATA` points; `osmose/store/presets.py` resolves it. Without
it the suite runs on its own generated fixtures (`tests/fixtures/README.md`
says what those are), the tests that read the archive skip by name, and the
archive tooling reports nothing to read.

**Run the hooks step on every fresh clone.** `.git/` is not tracked, so a
clone has no hooks until that script links them, and without them a commit
to `main` gets no tag — the version reported by every deploy simply stops
advancing. Versioning is `git describe`; there is no version file.

Then:

```bash
python3 -m osmose.qt.app --no-midi     # no instrument: the window, echoing the wire
python3 -m osmose.qt.app               # with the Osmose on USB
QT_QPA_PLATFORM=offscreen pytest tests/ -q
ruff check osmose/ scripts/ tests/     # must be clean; the suite runs it too
```

What you do not have to install:

- **Fonts.** `deploy/fonts/` is bundled and registered by the app before any
  face is resolved, on both machines. `deploy/fonts/README.md` says why.
- **The vendor sources beyond the header.** `ref/` (the Haken Editor) is
  gitignored and only the scripts that read it need it; each says so. The
  header itself is required, once — § 1a.
- **Audio-capture libraries beyond pip.** `numpy`, `sounddevice` and `Pillow`
  are the `tools` extra (and in `requirements.txt`) for the capture scripts
  under `scripts/`.
  The app itself imports none of them. On Linux, `sounddevice` also needs the
  system PortAudio library (`libportaudio2`), which the Pi installer does
  **not** put on — see § 3.

The preset database is created on first run. `osmose/store/presets.py`'s
`_data_dir()` states the search order (`OSMOSE_DATA_DIR`, then the XDG data
directory if a database is already there, then the tree). It is gitignored
and a deploy never touches it.

## 1a. The header

**`HakenMidi.h` is not in this repository, and the app will not start without
what is derived from it.** It is Haken Audio's protocol header for the
EaganMatrix — Lippold Haken's copyrighted file, carrying a notice and no
licence grant — and this project reads it rather than redistributes it:
every id name, every value word and every enum under `osmose/wire/` comes
out of the reader's own copy, derived once into a data file that is
gitignored and never in the wheel. The version must be **10.52**, the
firmware this instrument runs; any other is refused by name.

Two copies of 10.52 are known, and either derives the same tables:

```bash
# EITHER  the Haken Editor, build 1052, from https://www.hakenaudio.com/editor-and-firmware
#         — the file is HE/User Guides/HakenMidi.h inside it
#           (sha256 b7421dcd47f20280055aeb5e64222157682833b8ad5e1904ac54103d3eae6a20)
# OR      the copy pachde-CHEM keeps in its boneyard, at a pinned commit
#           (sha256 76bce1deb6060510dec99111ec72305e8dba0895b040547ceb00b5dac2b82ddc)
curl -O https://raw.githubusercontent.com/Paul-Dempsey/pachde-CHEM/0558c20feaaa590a302e214de2ac54c1c57e7419/boneyard/HakenMidi-10.52.h

python3 scripts/gen_haken_header.py HakenMidi-10.52.h   # derives ~/.osmose/haken-header.json
python3 scripts/gen_haken_header.py --check              # ...and proves it is current
python3 scripts/gen_haken_header.py --show idFormOp      # the header's own line, from your copy
```

The two raw files differ in encoding and line endings (the editor's is
Windows-1252 with CRLF; the boneyard copy was re-encoded upstream and lost
two quote characters to U+FFFD), so the generator pins the **canonical**
text — sha256 `5c97aa465dc5405f4bc152130c3efe079cb0a949b87c4c782b08a04924c4f62b` after
decoding, transliteration and line-ending normalisation — and records the
raw hash as provenance. pachde-CHEM's `src/em/HakenMidi.h` is 10.7x and is
refused by that pin.

Where the derived file goes, in the order the app looks: `$OSMOSE_HAKEN_TABLES`
(set but absent is an error, not a fall-through), `~/.osmose/haken-header.json`
(the generator's default — one derivation serves every clone, worktree and
wheel install on the machine), then beside the package at
`osmose/wire/haken-header.json` (what `scripts/deploy.sh` stages for the
Pi). `--out PATH` writes elsewhere. The generator finds the header through
`$OSMOSE_HAKEN_HEADER`, `$HAKEN_EDITOR_REF`, any `ref/` above the tree, or
`~/.osmose/`; a positional path overrides all of them.

Without the derived file, `python3 -m osmose.qt.app`, every script and
`pytest` print these instructions and stop — the app and the scripts with
exit status 3, pytest with its usage-error status 4, since the refusal
happens while its conftest is imported. The suite's
`tests/test_haken_header.py` runs the generator's `--check` where a header
is present, and asserts everywhere that none of the header's wording is in
the tree. CI obtains the boneyard copy itself, at that same pinned commit.

## 2. The instrument

On the Osmose, under `global > midi i/o`: the panel talks to **USB Port 2
("Osmose Haken")** on MIDI channel 1, and readback needs `usb haken mode` set
to **`2/3 note & matrix`** (it defaults to disabled). `README.md` § Device
prerequisites has the full list, including the DIN option.

## 3. The Pi

Start from **Raspberry Pi OS Lite, 64-bit** (Trixie at the time of writing —
`docs/PI_SETUP.md` § Why 64-bit Lite), with ssh enabled and your key on it,
the panel on HDMI and the Osmose on USB. Everything from a stock image to a
running surface is one script, and it is run **from the development
machine**, which rsyncs the tree first:

```bash
OSMOSE_HOST=synthpi.local scripts/deploy.sh --install
OSMOSE_HOST=synthpi.local scripts/deploy.sh --install --dry-run   # see it first
```

`--install` runs `deploy/pi/install.sh` on the Pi. Its steps, in order:
preflight; dependencies (a venv under the app that can see the system
packages — `python3-yaml`, `python3-rtmidi` and `python3-serial` from apt;
PySide6, mido, SQLAlchemy and Alembic from pip); base packages (X and
lightdm, which a Lite image lacks, and the fonts); the boot console's
rotation; display and touch rotation; the X session; the control socket's
directory under `/run`; autologin; a verification pass; and a lightdm
restart. It is idempotent and safe to re-run after a flag change or
an OS upgrade. `--rotate` sets the display and the touch matrix from one
value so the two cannot drift; the default is what this panel needs. Run it
on the Pi directly as `~/osmose/deploy/pi/install.sh --help` for the rest.

**The derived header tables ride along.** `deploy.sh` stages
`~/.osmose/haken-header.json` (§ 1a) into the tree before the rsync,
checks it against the header when one is on this machine, and aborts if
there is nothing to stage — the Pi never holds the header itself, `ref/` is
no longer rsynced, and the installer's verification pass reports
`ok   haken header tables`.

**Python 3.14 on the Pi.** Trixie ships 3.13 and the app's floor is 3.14, for
a reason that is not a preference (`pyproject.toml` says which). The installer
looks for an interpreter that is 3.14 or newer — `--python <path>`, then
`python3.14` on PATH, then pyenv's under the app user's home, then whatever
`python3` is — and stops with the pyenv and uv one-liners if it finds none.
It refuses to reuse a venv built by an older interpreter rather than rebuild
it silently. Its verify pass ends with `python >= 3.14` and `the app imports`,
the second being the store module the floor exists for. `python-rtmidi` has
no 3.14 wheel for the Pi, so the installer puts the toolchain and ALSA
headers on and builds it once.

**What it does not install.** The audio-capture scripts' extras — `numpy`,
`sounddevice`, `Pillow`, and the system `libportaudio2` — are a manual step
on the Pi (`~/osmose/.venv/bin/pip install numpy sounddevice Pillow` and
`sudo apt install libportaudio2`), and only if you run those scripts there.
The app needs none of them.

**Reaching the Pi.** Use `synthpi.local`, and pass it as `OSMOSE_HOST`: the
bare name `synthpi` can be captured by a DNS search domain and resolve to the
wrong address. If a bare `ssh synthpi.local` fails with `Undefined error: 0`
while the Pi is up, add `-o ConnectTimeout=10`; `deploy.sh` carries that
option on every hop already. Ping proves nothing here — ICMP is dropped.

**Every later deploy** is the plain form. The running app watches its own
tree and re-execs itself once the copy settles. `deploy.sh` defaults to
`synthpi.local` and to `~/osmose` on the Pi; `OSMOSE_HOST` and `OSMOSE_DIR`
override them:

```bash
OSMOSE_HOST=synthpi.local scripts/deploy.sh
```

The one thing a plain deploy cannot pick up is a change to
`deploy/pi/session.sh`'s command line, because the app re-execs under its
old arguments. After such a change:

```bash
ssh synthpi.local 'sudo systemctl restart lightdm'
```

**Where things live on the Pi.** `~/osmose` is the app; `~/osmose-data/
preset_database_v2.db` is the database, which `session.sh` points the app at.
The database is the one thing a reimage destroys that cannot be rebuilt
without half an hour of audible scanning — `scripts/backup_pi.sh`
takes it, and everything else worth keeping, off the Pi. To fill it on a new
install: SYSTEM → DEVICE → SCAN.

**The control socket over the network.** The unix socket at
`/run/osmose/osmose.ctl` is always on and needs no token: reaching it already
means being the app's user. A TCP listener is opt-in, because exposing an
instrument to a network should be an act rather than a default:

```bash
OSMOSE_HOST=synthpi.local scripts/deploy.sh --install --control-bind 0.0.0.0   # the LAN
OSMOSE_HOST=synthpi.local scripts/deploy.sh --install --control-bind 127.0.0.1 # loopback only
```

That writes `OSMOSE_CONTROL_BIND` into the session entry, so `session.sh`
passes `--control-tcp <addr>:5510`, and generates `~/.osmose/control.token`
on the Pi if it is not there (starting with the flag and no token is fatal by
design). Copy that file to `~/.osmose/control.token` on the development
machine, mode `0600`, and `scripts/osmosectl.py --host synthpi.local --port
5510` reaches the running panel. Changing the bind is a change to the session
entry, so it takes `sudo systemctl restart lightdm`.

## 4. Checking it worked

```bash
ssh synthpi.local 'grep "osmose surface" ~/.xsession-errors | tail -1'   # the build that is running
ssh synthpi.local 'tail -20 ~/.xsession-errors'                        # ...and what it said since
python3 scripts/osmosectl.py --host synthpi.local --port 5510 status
ssh synthpi.local '~/osmose/.venv/bin/python3 -m osmose.wire.haken_header'   # where the derived tables are
```

The banner names the build, the Qt version and the start time. Within a few
seconds of it, `[midi]` lines report the instrument's firmware and the first
sync. The panel's own SYSTEM → DEVICE tab shows the same build number and
the port. `deploy.sh` stamps the build into the payload before every rsync,
which is the only way a tree with no `.git` can say which commit it is.
