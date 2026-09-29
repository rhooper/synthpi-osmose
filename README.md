# synthpi-osmose

A touchscreen control surface for the **Expressive E Osmose**, built to sit on top of the synth
beside its knob-driven UI. It gives one-tap access to Macros, Global FX, EQ, the output stage,
Assign, Playing, Tempo, the MATRIX and the preset library — as far as the Osmose's MIDI implementation
allows.

It is a PySide6/QML application, 1280×400, and on the Pi it is not a window in a desktop: it *is*
the X session, from power-on to controls with nothing in between.

## Hardware

| Part | Detail |
|---|---|
| Host | Raspberry Pi 4 |
| Display | Waveshare 7.9" 1280×400 IPS. The panel is natively 400×1280 portrait and mounted on its side; **the app turns its own surface 270°**, and X does not rotate at all |
| Synth link | USB MIDI to the Osmose's **Port 2 ("Osmose Haken")** |
| Second transport | GPIO serial MIDI (UART0/PL011) for DIN in/out |

Development happens on a Mac and the app runs there in a 1280×400 window, but the Mac is a
preview and not a proof: text metrics, timings and rotation all differ. Anything load-bearing gets
confirmed on the Pi.

## Quick start

`INSTALL.md` is the full account for both machines — the development
machine, the Pi as an appliance, the instrument's own settings, and how to
tell it worked. The short form:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
scripts/install_hooks.sh                # a fresh clone has no hooks; see INSTALL.md

python3 -m osmose.qt.app                       # 1280×400 window
python3 -m osmose.qt.app --no-midi             # ...with no instrument attached
python3 -m osmose.qt.app --full                # ...as the panel runs it
```

Tests need no hardware and no display:

```bash
QT_QPA_PLATFORM=offscreen pytest tests/ -q
```

Deploying pushes the tree to the Pi and the running app reloads itself
(`--install` the first time, which takes a stock image to a running surface —
`INSTALL.md` § 3):

```bash
OSMOSE_HOST=synthpi.local scripts/deploy.sh
```

## Device prerequisites

On the Osmose itself, under `global > midi i/o`:

- Control messages are only accepted on **USB Port 2 (Haken)**, MIDI **channel 1**. Port 1
  ("Osmose Play") is the keyboard's output and does not reach the sound engine.
- To use the DIN input instead, set `din mode` to `2/5 dsp in` or `4/5 dsp in + thru`.
- For any state readback, `usb haken mode` must be `2/3 note & matrix`. It defaults to
  `3/3 disabled`.

## Where the depth is

`CLAUDE.md` is the operating manual and the index: every command, and the RULE for each of the
traps this project has paid for (`scripts/split_traps.py --join` counts them). Read it before changing anything. It is deliberately kept
short enough to be read in full, so the evidence behind each rule — what was measured, when,
against which firmware, and what the measurement does *not* cover — lives beside it:

| | |
|---|---|
| `docs/TRAPS_INSTRUMENT.md` | the wire, the dumps, the matrix, the keyboard — what the instrument really does |
| `docs/TRAPS_SURFACE.md` | Qt and QML, touch on a rotated panel, layout and font budgets |
| `docs/TRAPS_TESTING.md` | fixtures, sweeps, and the many ways a green run proves nothing |
| `docs/TRAPS_DATA.md` | the preset store, the migrations, the YAML loader |
| `docs/TRAPS_TOOLING.md` | logging, linting, and the Pi as an appliance |

The reasoning behind the decisions — why a thing is shaped the way it is — lives in:

| | |
|---|---|
| `docs/UI_DESIGN.md` | the design system — colour, type, controls, layout, affordances |
| `docs/THEORY_OF_OPERATION.md` | how it works — data flow, dumps, the store, the appliance |
| `docs/OSMOSE_MIDI_PROTOCOL.md` | the wire protocol, and what is *not* reachable |
| `docs/WHAT_IS_ADJUSTABLE.md` | what the instrument holds, what the panel reaches, what is left |
| `docs/KNOB_UNITS.md` | the unit on each knob, with its source and its confidence |
| `docs/HAKEN_EDITOR_EVIDENCE.md` | what the official editor *sends*, read out of its Max source |
| `docs/HAKEN_ARCHIVE_CORPUS.md` | 529 vendor factory presets, decoded — and why they are not dumps |
| `docs/VENDOR_DOCUMENTATION.md` | what Haken's own guides and headers say |
| `INSTALL.md` | installing: the development machine, the Pi, the instrument, and checking it worked |
| `docs/PI_SETUP.md` | the hardware and its configuration, and why |
| `docs/DEFERRED.md` | things deliberately not done, with reasons |
| `docs/superpowers/specs/` | the design documents, including the superseded original |
| `TODO.md` | where things stand, what is left, and what is blocked on the owner |
| `RELEASES.md` | what shipped, by tag |

**A negative in these documents is scoped on purpose.** *"This firmware did not answer within
the window"* and *"the device does not implement it"* are the same bytes on the wire and are not
the same claim, and the difference has been wrong here often enough to be worth stating. Where a
measurement bounds what it covers, the bound is written down with it.

## Repository conventions

Feature work happens in a git worktree under `.worktrees/`. Scripts live in `scripts/`,
each with a header comment saying what it is for. Versioning is `git describe` — there is no
file to edit. The remote is `origin` on GitHub; every commit to `main` is
tagged by a hook, so a clone needs `scripts/install_hooks.sh` before
its first commit.

Design documents record *why*, and **the reasoning is what must survive, not necessarily the
file**. A stale document may be removed once it is committed in git history, provided the same
commit updates every reference to it and leaves a pointer where a reader would have looked.
A snapshot of one day may go; an explanation of why an approach was rejected stays for as long
as the approach exists.

## Licence

MIT, for this project's own work — `LICENSE`. Everything third-party this
tree carries, transcribes or quotes, and the terms of each, is in `NOTICE`.
The one unresolved item, Haken Audio's protocol header, is set out in
`docs/OSMOSE_MIDI_PROTOCOL.md` § Licensing of `HakenMidi.h`. It is not in
this tree: `INSTALL.md` § 1a says how to obtain it.

## Credits

Protocol knowledge comes from Haken Audio's own `HakenMidi.h` (Lippold Haken, copyright
1999-2025; this instrument runs firmware 10.52 and that is the version this project reads). The
header carries a copyright notice and no licence grant, so it is neither in this repository nor
in the wheel: whoever installs the project obtains their own copy and
`scripts/gen_haken_header.py` derives the protocol tables from it (`INSTALL.md` § 1a). The tree
names the header's identifiers and numbers as protocol facts and quotes none of its wording — a
test fails if any line of it reappears. CI obtains its copy from
[Paul-Dempsey/pachde-CHEM](https://github.com/Paul-Dempsey/pachde-CHEM)'s boneyard at a pinned
commit, not from this repository; that plugin is MIT, the header inside it is not, and bundling
does not relicense. pachde-CHEM is the reference implementation for EaganMatrix control and is
worth reading before inventing anything. The full account is `docs/OSMOSE_MIDI_PROTOCOL.md`
§ Licensing of `HakenMidi.h`; every third party this repository carries, transcribes or quotes
is listed in `NOTICE`.
