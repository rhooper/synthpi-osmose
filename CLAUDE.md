# synthpi-osmose — working notes

Touchscreen control surface for the Expressive E Osmose. Raspberry Pi 4 +
Waveshare 7.9" 1280×400 panel, USB MIDI to the synth. Developed on a Mac,
deployed to the Pi.

**This file is the operating manual and the trap INDEX.** Each trap keeps its
rule; the evidence — what was measured, when, against which firmware, and what
it does *not* cover — lives in five topic documents, under a heading with the
same words as the rule:

| | |
|---|---|
| `docs/TRAPS_INSTRUMENT.md` | the wire, the dumps, the matrix, the keyboard |
| `docs/TRAPS_SURFACE.md` | Qt and QML, touch on a rotated panel, layout and fonts |
| `docs/TRAPS_TESTING.md` | fixtures, sweeps, and how a green run proves nothing |
| `docs/TRAPS_DATA.md` | the preset store, the migrations, the YAML loader |
| `docs/TRAPS_TOOLING.md` | logging, linting, the appliance |

The reasoning — why a thing is shaped the way it is — lives in `docs/`; read it
before changing anything substantial:

| | |
|---|---|
| `docs/UI_DESIGN.md` | the design system — colour, type, controls, layout, affordances |
| `docs/THEORY_OF_OPERATION.md` | how it works — data flow, dumps, the store, the appliance |
| `docs/OSMOSE_MIDI_PROTOCOL.md` | the wire protocol, and what is *not* reachable |
| `docs/PI_SETUP.md` | the hardware and its configuration |
| `docs/QUICK3D_FEASIBILITY.md` | **does Qt Quick 3D run on this board?** yes — measured for the two 3D savers, REMOVED 2026-09-25; the answer and the method outlive them |
| `docs/DEFERRED.md` | things deliberately not done, with reasons |
| `docs/WHAT_IS_ADJUSTABLE.md` | what the instrument holds, what the panel reaches, and what is left |
| `docs/HAKEN_ARCHIVE_CORPUS.md` | 529 vendor factory presets, decoded — and why they are not dumps |
| `docs/HAKEN_EDITOR_EVIDENCE.md` | **what the official editor SENDS** — read out of its Max source, not inferred |
| `docs/KNOB_UNITS.md` | **what the official editor SHOWS** — the unit on each knob, per parameter, with its source and its confidence |
| `docs/VENDOR_DOCUMENTATION.md` | what Haken's own guides and headers say, scoped engine/Osmose/Continuum |
| `TODO.md` | **START HERE** — where things stand, what is left, and what is blocked on the owner |
| `INSTALL.md` | how to install BOTH machines from nothing, and how to tell it worked; `docs/PI_SETUP.md` is the why |

---

## Commands

```bash
source .venv/bin/activate && pip install -r requirements.txt

python3 -m osmose.qt.app                           # run locally (1280x400 window)
python3 -m osmose.qt.app --no-midi                 # ...with no instrument; echoes the wire
python3 -m osmose.qt.app --full                    # ...as the panel runs it
QT_QPA_PLATFORM=offscreen pytest tests/ -q         # 3,519: 3,514 pass, 5 skipped — everywhere,
                                                    # while SEQ is commented out of osmose.yaml
                                                    # (tests/test_seq_page.py). Nothing skips on
                                                    # the Mac alone any more: the 3D savers' real-
                                                    # window tests went with them, 2026-09-25.
                                                    # WITHOUT ../osmose-data (a public clone): 18
                                                    # more skip, BY NAME — the block-diagram and
                                                    # capture tests that read the preset archive

pip install -e '.[dev]'                            # ...and the linter
ruff check osmose/ scripts/ tests/                 # must be CLEAN; tests/test_lint.py runs it
ruff check osmose/ scripts/ tests/ --statistics    # ...by rule, when it is not
ruff check osmose/ scripts/ tests/ --diff --fixable RULE   # look BEFORE fixing. Never a bare --fix

# EVERY PAGE AND EVERY STATE, AS PNGs. `--help` is the full list; these are the
# ones worth knowing about. The FONT IS PER MACHINE — see the trap — so run it
# on the Pi (QT_QPA_PLATFORM=offscreen, over ssh) for anything about type.
python3 scripts/render_ui.py                # every page
python3 scripts/render_ui.py --page fx --set mono_switch=8   # one page, one value forced
python3 scripts/render_ui.py --voices 'F#4,G4'   # ...with a chord of your own; INVENTED,
                                                    # so evidence about the DRAWING and never the wire
python3 scripts/render_ui.py --detail        # SYSTEM's PRESET tab      --info  its DIAGNOSTICS
python3 scripts/render_ui.py --device        # ...and its DEVICE tab
python3 scripts/render_ui.py --wire          # DIAGNOSTICS on WIRE: the MIDI ring, live
python3 scripts/render_ui.py --wire --wire-filter kind,port --wire-paused   # ...filtered, held
python3 scripts/render_ui.py --wire-proxied  # ...its FOURTH empty state: no route to any data
# THE MATRIX WINDOW — its three occupants and their takeovers.
python3 scripts/render_ui.py --matrix        # CONFIG: 72 of 72 ids named
python3 scripts/render_ui.py --matrix --config-edit      # ...the 24-id editor takeover
python3 scripts/render_ui.py --matrix --config-edit 75   # ...one field (75 chips, 105 ±1/±10)
python3 scripts/render_ui.py --formulas      # FORMULAS: two-bank rail, SHAPE page
python3 scripts/render_ui.py --formulas-page axes|macros  # ...pages 2 and 3 of 3
python3 scripts/render_ui.py --formulas-written           # ...after a write: SENT, recall note
python3 scripts/render_ui.py --formula-field w_height     # ...a field's full-panel editor
python3 scripts/render_ui.py --points --select 13,28      # GRID: the patch grid
python3 scripts/render_ui.py --points --pick              # ...the VALUE PALETTE over it
python3 scripts/render_ui.py --points --axes              # ...HELP: every axis, Haken's words
python3 scripts/render_ui.py --points --axes --help-topic "#macro-46-88"   # ...AIMED at a topic
python3 scripts/render_ui.py --points --select 14,28 --formula read        # the FORMULA readout
python3 scripts/render_ui.py --points --select 14,28 --formula read --formula-detail  # §3.4 face
python3 scripts/render_ui.py --points --pick --formula-peek   # ...the same face, held over the picker
python3 scripts/render_ui.py --points --select 13,28 --edited # an unsaved edit: ring, RESET count
python3 scripts/render_ui.py --matrix-close  # ...THEN the ×: a window swap, never a state reset
# THE STATES THE PANEL WEARS.
python3 scripts/render_ui.py --fault --page fx   # the header's FAULT flash; --fault --points
                                                    # is the MATRIX WINDOW's own chrome wearing it
python3 scripts/render_ui.py --offline --page fx # ...no instrument     --dim  the 3-minute idle dim
python3 scripts/render_ui.py --remote yield  # ...the REMOTE badge (`share` is NOT marked)
python3 scripts/render_ui.py --stale values --fine 1   # a STALE macro mid-drag: rail, no number
python3 scripts/render_ui.py --fine 0|1|2    # the macro GAIN RAIL: COARSE|FINE|FINEST
python3 scripts/render_ui.py --filter Character  # the browser's real 37-code menu
python3 scripts/render_ui.py --filter Character --overflow 120   # ...past the surface: scroll+hint
python3 scripts/render_ui.py --search alen   # the browser's CLEARING ✕; --search "" the closing one
python3 scripts/render_ui.py --settings      # the browser with two SAVED SETTINGS under the loaded preset
python3 scripts/render_ui.py --save-setting  # ...the SAVE modal over the panel, name prefilled
python3 scripts/render_ui.py --wifi          # SYSTEM → DEVICE → WI-FI…, against --fake-wifi's four networks
python3 scripts/render_ui.py --wifi-password # ...its password entry      --keyboard-symbols  the 123 page
python3 -m osmose.qt.app --no-midi --fake-wifi   # the bench: scripted Wi-Fi, no nmcli. NEVER on the appliance
python3 scripts/render_ui.py --saver -1      # every screensaver; count read off the QML
python3 scripts/render_ui.py --saver 3 --saver-chance 0   # ...the AURORA pinned: 0 quiet, 1 strong
python3 scripts/time_seed.py                # what a whole dump costs
python3 scripts/time_keyboard.py            # ...and what the MPE decoder costs
python3 scripts/time_ring.py                # ...and the MIDI ring

# THE MIDI RING — 16 MB of every byte in and out of BOTH ports, ~5h at
# idle+playing, and READABLE ON THE PANEL (DIAGNOSTICS' WIRE pane, above).
kill -USR1 $(pgrep -f osmose.qt.app)               # on the Pi: write the ring out NOW
python3 scripts/ring.py list                # NO HARDWARE — what dumps are on this machine
python3 scripts/ring.py read FILE --tail 60 # ...the last 60, decoded, with provenance
python3 scripts/ring.py read FILE --at 15:42:37.358 --window 2   # what SURROUNDED a log line
python3 scripts/ring.py read FILE --out --channel 16             # only what WE sent, on ch16
python3 scripts/ring.py json FILE --port 'Osmose Haken'          # ...as a corpus capture: it REPLAYS
python3 scripts/gen_hues.py --check         # colour tables still generated?
python3 scripts/crop.py surface-fx.png 0 0 620 52   # ...and LOOK at a corner
python3 scripts/measure_panel.py            # where the preset panel's 190px went — 190 of 190, 0 spare
python3 scripts/measure_underlay_contrast.py   # NO HARDWARE — the glass budget; re-run after touching voiceColour, strength, spread or glassAlpha
python3 scripts/probe_grid_geometry.py      # NO HARDWARE — every matrixCell against the grid's clip; what caught the Modal clamp
python3 scripts/version.py                  # what build is this?

python3 scripts/gen_test_fixtures.py        # tests/fixtures/ — the suite's captures, GENERATED: no factory
                                                    # preset in the tree. tests/fixtures/README.md says what is
                                                    # composed and what is recorded (the owner's own playing)
python3 scripts/gen_test_fixtures.py --check   # ...current? tests/test_gen_test_fixtures.py runs it
python3 scripts/gen_api_schema.py           # docs/api/ — the control socket's LINES, as JSON Schema
python3 scripts/gen_api_schema.py --check   # ...current? tests/test_api_schema.py runs it

# THE PRESET ARCHIVE AND THE LIBRARY'S EXPORT ARE NOT IN THIS TREE (2026-09-28):
# they are the vendors' factory presets and live in the PRIVATE osmose-data
# repository, checked out BESIDE this one (../osmose-data — on the Pi that is
# ~/osmose-data already) or wherever OSMOSE_DATA points. osmose/store/presets.py
# resolves both; without that checkout the tools say so, the suite runs on its
# generated fixtures, and tests that read the archive SKIP by name.
python3 scripts/gen_preset_archive.py report              # NO WRITE — counts, what's missing, against docs/schemas/osmose-preset-archive.schema.json
python3 scripts/gen_preset_archive.py export               # writes ../osmose-data/presets/<bank>-<program>.json + index.json, the whole library
python3 scripts/gen_preset_archive.py export --bank 34 --program 60   # one preset, for spot-checking — index.json still covers the FULL library, never truncated to the one file written
python3 scripts/gen_preset_archive.py export --check       # is the archive current against the DB? tests/test_gen_preset_archive.py runs it
python3 scripts/gen_preset_archive.py import --db NEW.db   # the other direction — rebuild a database from the archive, NO HARDWARE.
                                                                    # export -> import -> export is byte-identical (barring captured_at)
                                                                    # across the real 609-preset library; tests/test_gen_preset_archive_import.py pins it

# ONE PRESET AS A PICTURE — NEEDS `node` 18+, NOT graphviz (see the trap
# below). elkjs is VENDORED, so no network; the page is a static SVG that
# reads fine with JavaScript off.
python3 scripts/gen_preset_blocks.py ../osmose-data/presets/30-051.json    # the block DATAFLOW diagram
python3 scripts/gen_preset_blocks.py tests/fixtures/config-dump-full-beta.json
                                                    # ...off a deep capture: all 79 stream-19
                                                    # ids per formula, so every face is complete
python3 scripts/gen_preset_report.py ../osmose-data/presets/30-051.json    # the same capture, as prose
python3 scripts/example/elk_blocks_example.py --open        # ...the SAME diagram type over SIX
                                                    # INVENTED boxes — no instrument, no database, no
                                                    # network. What to hand somebody who asks what the
                                                    # graph is: the five steps, one readable file
scripts/example/make_zip.sh OUT.zip          # ...as a standalone bundle. Re-runs the demo INSIDE
                                                    # the staged copy before zipping, and carries
                                                    # vendor/ whole — elkjs is EPL-2.0
python3 scripts/capture_formula_geometry.py run             # NEEDS THE INSTRUMENT — writes
                                                    # the deep captures the two fixtures above are
QT_QPA_PLATFORM=offscreen pytest tests/ -q -m slow   # ...the 609-preset layout sweep, opt-in

scripts/install_hooks.sh                    # the post-commit AND post-merge bumps; .git/ is not tracked
scripts/install_hooks.sh --check            # ...is it in place? exit 1 if not
scripts/recover_syncthing_git.sh            # `fatal: bad object HEAD` on EVERY git command?
                                                    # Syncthing strands .git/objects/ as
                                                    # `.syncthing.<name>.tmp` and the objects are all
                                                    # fine. Report only; --write copies them back.
                                                    # An rsync of .git/ from a healthy machine is the
                                                    # better fix when there IS one. EITHER WAY, DELETE
                                                    # the `.syncthing.*.tmp` files afterwards: they are
                                                    # what keeps `git fsck` red once the objects are
                                                    # back (2026-09-23), and the script's header says how
python3 scripts/probe_quick3d.py --report-only   # is Qt Quick 3D even here? NO WIRE
python3 scripts/probe_quick3d.py --frames 120 --rotate 270 --grab /tmp/q3d.png
python3 scripts/probe_quick3d.py --frames 240 --atoms 1600 --instanced
# ...NEEDS `pip install PySide6-Addons` FIRST: out of requirements.txt since the
# 3D savers went (2026-09-25). Opens a window; deploys nothing.
# ITS INSTANCED NUMBERS WERE WRONG — corrected in docs/QUICK3D_FEASIBILITY.md
# §4b: every run drew ONE cylinder, since QRhi will not instance on this
# board's desktop GL. Ask the pixel question and the cost question together.

# THE CONTROL SOCKET — reach the RUNNING panel without restarting it.
# NEEDS THIS PROJECT'S .venv ACTIVE: osmosectl.py traded "stdlib only, no
# venv" for click's shell completion and help-on-bare-invocation, deliberately.
# NO MIDI PORT; --port is TCP.
# docs/superpowers/specs/archive/2026-08-05-control-socket-design.md is the spec.
eval "$(_OSMOSECTL_COMPLETE=zsh_source python3 scripts/osmosectl.py)"  # in .zshrc, once
python3 scripts/osmosectl.py status         # version, firmware, preset, clients
python3 scripts/osmosectl.py saver list     # ...start [piece] | stop
python3 scripts/osmosectl.py midi pause     # ...the outbound gate; resume releases
python3 scripts/osmosectl.py view page fx   # ...global device|diagnostics|patch | matrix grid|config|formulas | close
                                                    # A NAMED SET; `view matrix` doesn't navigate — pair it with `view page points`
python3 scripts/osmosectl.py log tail 40    # what the app SAID; `follow` streams
python3 scripts/osmosectl.py wire tail 60   # what crossed the CABLE; since|stats
python3 scripts/osmosectl.py wire tail 60 -f  # ...and keep going; ^C to stop. Polls wire.since — no wire.follow verb
python3 scripts/osmosectl.py wire dump json # ...write the ring out, get the path
python3 scripts/osmosectl.py --json status  # the protocol, unrendered
python3 scripts/osmosectl.py --instrument yield view page arp   # panel says REMOTE
python3 scripts/osmosectl.py --host synthpi.local --port 5510 status
# ...TCP needs the listener (`install.sh --control-bind 0.0.0.0`, opt-in) and
# ~/.osmose/control.token at mode 0600. THE TOKEN IS NEVER IN ARGV —
# /proc/*/cmdline is world-readable on the Pi, so --token exists only to refuse.
# The unix socket asks for none: reaching it already meant being the app's user.

python3 scripts/probe_preserve.py read      # on the Pi: safe, reports the flags
python3 scripts/probe_preserve.py test      # ...the 2x2 across a recall, restores
python3 scripts/probe_preserve.py flash --yes    # ccTask 8. WRITES FLASH. Then POWER CYCLE
python3 scripts/probe_preserve.py flash-check     # ...after it. Reads the receipt, compares
python3 scripts/probe_preserve.py flash-restore --yes  # put it back. --no-commit is the control
python3 scripts/probe_favourite.py verify   # NO HARDWARE — the differ, against the corpus
python3 scripts/probe_favourite.py control  # the session floor: 3 dumps, nothing touched
python3 scripts/probe_favourite.py watch    # does the OSMOSE's own favourite reach the wire?
python3 scripts/probe_relative.py           # is a ch2 delta a READ? answered yes; re-run after a firmware update
python3 scripts/capture_corpus.py keyboard --mode mpe   # record PLAYING; sends nothing
python3 scripts/capture_corpus.py verify    # NO HARDWARE — replay every capture and judge it
python3 scripts/probe_matrix_write.py read  # the loaded patch, named. Safe: one message
python3 scripts/probe_standard_midi.py bendhear --yes  # NEEDS EARS. Two sweeps, A/B
python3 scripts/probe_matrix_write.py point # does the cursor CONFIRM? 3 messages, writes nothing
python3 scripts/probe_matrix_write.py nudge --unconfirmed  # ccTask 88/89. RUN 2026-08-02: it WORKS
python3 scripts/probe_matrix_write.py test --unconfirmed --home 33:58 --elsewhere 33:59  # mute; T1/T2/T3 all pass
python3 scripts/probe_matrix_write.py create --yes --unconfirmed  # RUN 2026-08-03: create AND delete WORK
python3 scripts/probe_standard_midi.py listen   # BOTH ports, nothing ignored. Sends nothing
python3 scripts/probe_standard_midi.py notes --to haken   # PLAY IT. The echo is the proof
python3 scripts/probe_standard_midi.py cc74 --to haken --yes      # dumps either side; writes nothing
python3 scripts/probe_standard_midi.py bendrange --to haken --yes # RPN 0 — NOT ANSWERED; id40 is the handle
python3 scripts/probe_standard_midi.py bendpoke --to haken --yes  # stream20 id40 — THIS is the bend range
python3 scripts/probe_standard_midi.py bank --to haken --yes      # CHANGES THE PRESET, then puts it back
python3 scripts/probe_standard_midi.py mpe --to haken --yes       # RPN 6 — NOT ANSWERED, on ALLOCATION alone
python3 scripts/probe_sysex_identity.py     # ONE question, one message. Panel must be DOWN; RE-RUN 2026-08-04
python3 scripts/probe_config_params.py read           # the 24 CONFIG-editor ids, named. Safe: one message
python3 scripts/probe_config_params.py undo --home 33:58   # THE CONTROL: is a recall an undo? Writes NOTHING
python3 scripts/probe_config_params.py test --unconfirmed  # stream-20 poke/verify/restore/verify — NEVER YET RUN
python3 scripts/probe_config_params.py sweep --unconfirmed # ...every testable id of the 24 — prerequisite
                                                                   # for config_fields.CONFIG_WRITES_VERIFIED (see Status)
python3 scripts/probe_partial_dump.py verify   # NO HARDWARE — the comparator, against the corpus
python3 scripts/probe_partial_dump.py control  # what moves between two dumps when NOTHING is asked
python3 scripts/probe_partial_dump.py text     # ccTask 22 IS a partial dump: 73 msgs vs 661. Writes nothing
python3 scripts/probe_partial_dump.py analysis # ccTask 50. One message, writes nothing
python3 scripts/probe_partial_dump.py preset --yes-change-the-preset  # ccTask 52/53 — CHANGES THE PRESET, then puts it back
python3 scripts/probe_looper.py verify      # NO HARDWARE — record/strip/replay every committed capture
python3 scripts/probe_looper.py record --seconds 8 --yes   # THE REAL THING — records, then PLAYS IT BACK
python3 scripts/clean_loop_capture.py list          # NO HARDWARE — captures under tests/fixtures/looper/
python3 scripts/clean_loop_capture.py summary keyboard-mpe-globalbend-haken  # onsets, channels, what strip_forbidden would remove
python3 scripts/clean_loop_capture.py read FILE --stripped --all   # decode, filtered to only the forbidden traffic
python3 scripts/clean_loop_capture.py clean FILE --out /tmp/cleaned.json   # writes a NEW file; never the input, never tests/fixtures/

# A DESIGNED PATCH, WRITTEN OVER A BASE PRESET through the running panel's
# control socket (forward the Pi's with `ssh -N -L ./o.ctl:/run/osmose/osmose.ctl`
# — a RELATIVE local path needs the `./`, and keep it short: 104 bytes).
# Formulas are copied from ../osmose-data at run time. Recalling the base undoes it.
python3 scripts/load_matrix_patch.py plan scripts/patches/rhodes.json   # NO HARDWARE — what would be sent
python3 scripts/load_matrix_patch.py load scripts/patches/rhodes.json --socket ./o.ctl   # recall base, write, READ BACK
python3 scripts/load_matrix_patch.py undo scripts/patches/rhodes.json --socket ./o.ctl   # recall the base
python3 scripts/load_matrix_patch.py plan scripts/patches/suitcase.json # ...the Suitcase variant: deep tremolo, both sides
python3 scripts/record_patch_notes.py play --socket ./o.ctl --out take.wav   # NEEDS THE INSTRUMENT AND EARS OFF: plays, records, measures
python3 scripts/record_patch_notes.py measure reference.wav            # NO HARDWARE — the same numbers for any one-note recording

python3 scripts/ascii_vendor.py             # grep LIES on HakenMidi.h — make a clean copy FIRST
python3 scripts/ascii_vendor.py --check     # ...are the copies current?

# THE HEADER — HakenMidi.h 10.52 is NOT IN THIS TREE and the app REFUSES TO
# START without what is derived from it (INSTALL.md § 1a: obtain it, derive).
python3 scripts/gen_haken_header.py              # find the header, write ~/.osmose/haken-header.json
python3 scripts/gen_haken_header.py --check      # ...current? tests/test_haken_header.py runs it
python3 scripts/gen_haken_header.py --show idSgW    # the header's own line, from YOUR copy — the
                                                    # answer to "what does the header say"; never quote it
python3 scripts/gen_haken_header.py --print-instructions   # what the app prints when it refuses
python3 -m osmose.wire.haken_header              # where the derived tables are, in search order

# NO HARDWARE, NO NETWORK — reading the Haken Editor in ref/ (main tree only; ref/ is gitignored)
python3 scripts/read_editor_patch.py sends              # every ch16 CC the editor transmits
python3 scripts/read_editor_patch.py feeders "s txMatCfg"   # every stream-20 id it writes
python3 scripts/read_editor_patch.py show "HE Matrix.maxpat" obj-8   # the matrix write path
python3 scripts/decode_preset_archive.py --verify       # 529 factory presets, off disk
python3 scripts/verify_archive_ids.py                   # 156 comparisons: archive vs wire, SAME preset
python3 scripts/survey_archives.py mat                  # ch15 bytes, unpacked — and the nine nobody names
python3 scripts/decode_preset_archive.py "…/SysPresets/Osmose/fat model d.mid"
python3 scripts/repair_from_archives.py                 # library vs the vendor; REPORT ONLY
python3 scripts/repair_from_archives.py --write         # ...and fix what only the vendor knows
python3 scripts/check_tags_against_vendor.py --corpus   # tag codes: documented vs SHIPPED
python3 scripts/device_identity.py tests/fixtures/*.json   # which firmware? off disk
python3 scripts/address_space.py --archives             # every bank is 128; run 1 is the vendor's 529

scripts/deploy.sh                           # push; the app reloads itself
scripts/deploy.sh --install                 # + run deploy/pi/install.sh
scripts/backup_pi.sh                        # everything a reimage destroys
```

**`scripts/deploy.sh` does NOT restart the session.** The app re-execs
itself, which picks up new code and not a new command line — see the trap about
`session.sh`'s arguments. If `session.sh` changed, follow the deploy with
`ssh synthpi.local 'sudo systemctl restart lightdm'`.

`ssh synthpi` — **or `synthpi.local`, if the bare name resolves somewhere else.**
A DNS search domain can capture it: as of 2026-08-02, on the dev Mac, `synthpi`
resolves through a DNS search domain to an unrelated public address, and ssh fails
with `No route to host` — indistinguishable from a Pi that's switched off.
`dscacheutil -q host -a name synthpi` is what says so; `dns-sd -G v4
synthpi.local` and `ping synthpi.local` find the real one. (`host
synthpi.local` answers NXDOMAIN and proves nothing — `host` doesn't consult
mDNS.) `deploy.sh` takes `OSMOSE_HOST`.

**And as of 2026-09-25, from the dev Mac, a BARE `ssh synthpi.local` fails
with `Undefined error: 0` and `ping` gets nothing back while the Pi is UP —
and `ssh -o ConnectTimeout=10 synthpi.local` gets straight in.** Every
attempt, sandboxed or not. Resolution is fine (`dns-sd` answers
the Pi's LAN address); the blocking connect is what fails, and the option makes it a
non-blocking one. `deploy.sh` carries it on every hop. Add it before
concluding the Pi is off.

**`.local` IS MULTICAST, AND MULTICAST STOPS AT THE ROUTER.** The Pi advertises
`synthpi.local`, `_ssh._tcp` and (with the TCP listener on) `_osmose-ctl._tcp`
through avahi (`deploy/pi/avahi-*.service`, written by `install.sh`) — but on
2026-11-23 the Mac was on 10.76.8.0/22 and the Pi on 10.80.1.0/24, and none of it
crossed. That is not a Pi fault: a router has to reflect mDNS between the two.
Until then, use the IP with `-o HostKeyAlias=synthpi.local`, so the recorded
host key still checks it.

Everything the app says lands in `~/.xsession-errors`, on stderr,
one line per record:

```
12:04:31.882 INFO  [midi]    opened /dev/ttyUSB0 at 38400 (31250 on the wire)
12:04:33.104 WARN  [midi]    device is dumping faster than we can use
```

**...and in a RING the panel itself can show** — the same records, the most
recent 1,000 lines, newest first, live, on InfoView (SYSTEM)'s DIAGNOSTICS tab
(`Diagnostics.qml`), no ssh and no file. Faults — ERROR+, a Qt/QML warning, an
uncaught exception — flash `FAULT` beside the OSMOSE wordmark for 4 s; tapping
it opens that log. `osmose/log.py` holds the ring, `qtlog.py` and
`install_excepthook()` are the routes, `models/eventlog.py` is the model.
**stderr is still the durable account** — the ring is the visible one, fed from
the same tree so the two cannot disagree.

**That pane has two segments, LOG and WIRE, one at a time** (462px cannot hold
two lists): LOG is what the app SAID, WIRE is what crossed the CABLE.
`models/wire.py` reads `wire/ring.py`'s live API on the tick, only while the
pane is on screen. Four cycling filters (`PAUSE`, direction, port, channel,
kind), `NO BULK` by default, and the status line carries BOTH rates — what the
wire is doing and what you are being shown.

**THE CONTROL SOCKET reaches the log, the MIDI ring and the panel itself
without ssh and without restarting anything.** Line-delimited JSON, twenty-four
verbs. On by default at `/run/osmose/osmose.ctl` — four fallback rules, and
**the path chosen is always in the startup banner**, because `osmosectl`
mirrors the rules and cannot derive a `--socket` given by hand.
`--control-tcp [ADDR:]PORT` adds a tokened TCP listener and is FATAL without
`~/.osmose/control.token`. **On the appliance it is OPT-IN since 2026-09-28**:
`session.sh` passes it only when `install.sh --control-bind <addr>` wrote
`OSMOSE_CONTROL_BIND` into the session entry (which also makes the token); the
unix socket is always on.

A client claims the instrument at the handshake — `share` (the no-op default),
`yield` (we stop sending) or `offline` (we stop drawing too) — and only one
connection may hold either of the last two. `yield`/`offline` light **REMOTE**
beside the wordmark, which persists and never expires; tapping it opens INFO,
where who is attached and where the socket is are both answered.
`osmose/control/` is the pure protocol, `osmose/qt/control.py` the servers, and
`docs/superpowers/specs/archive/2026-08-05-control-socket-design.md` the design.

```bash
python3 -m osmose.qt.app --control-token-init   # write the TCP token, print its path, exit
nc -U -i 2 /run/osmose/osmose.ctl < requests.txt   # -i or nc closes before the reply
```

**THE MIDI PROXY** adds `midi.subscribe` / `midi.unsubscribe` / `midi.send` on
that same socket. A `midi.subscribe` connection claims `yield` automatically —
the same one-holder mechanism, not a second gate — and streams every message
crossing the Haken port in the shape `wire.tail` already answers with.
`midi.send` takes a BATCH (`messages`, a list, never a singular `message`) and
goes through the exact gated `Driver.send()` a local transport uses, so
`RecallGate`/`OutboundHold`/the CC 117/114 refusal all still apply per message.

`osmose/wire/proxy_transport.py` is the MAC-SIDE half: a drop-in `Transport`
reaching a REMOTE app's socket instead of local hardware, with two background
threads because `wire/` may not import Qt — one batching queued sends at 1/60 s
(`Router.send()` calls `Transport.send()` once per message with no I/O between,
so batching cannot happen at that interface), the other turning streamed
messages back into `poll()`able ones. **The Haken port only**; `port_label` is
where the play port would be added.

**THE PROXY PATH DOES NOT FEED `ring`** — the real record already exists on the
REMOTE app's own ring, which `midi.subscribe` reads from, and a second local
ring recording the same bytes twice is deliberately not built. A proxied
session's own ring is therefore real but permanently empty, which reads
identically to a healthy quiet instrument, so `Wiring.proxied` is a FOURTH
`Wire.notice` state saying so in as many words. `render_ui.py --wire-proxied`
renders it without touching a socket, real or fake.

**THE REAL HAKEN EDITOR CAN REACH A PROXIED OSMOSE**, which matters because it
can WRITE things this panel cannot. `scripts/osmose_midi_bridge.py`
wires the same `ProxyTransport` to a virtual CoreMIDI port pair instead of to
this project's `Router`, so "Osmose Proxy" appears in every other app's MIDI
port list exactly as the real device does. It claims `yield` the same way
`--proxy` does, so **only one of `--proxy` or this bridge can hold the remote
app at a time**.

```bash
python3 -m osmose.qt.app --proxy synthpi.local:5510      # a REMOTE app instead of local
                                                          # hardware; needs the token
python3 -m osmose.qt.app --proxy-socket /tmp/tunnel.ctl   # ...or an ssh -L tunnel, no token
python3 scripts/osmose_midi_bridge.py --host synthpi.local --port 5510
osmosectl wire tail 60 -f   # alongside it: the wire-level account of what the editor sends
```

Tags are `midi`, `scan`, `presets`, `ui`, `wire`, `wifi` — plus `qml` (the Qt
message bridge) and `fault` (the excepthook). `wifi` names networks and never a
key. Time of day only — the **date is
in the startup banner**, and lightdm truncates the file at session start, so one
file is one session. Level comes from `--log debug|info|warning|error` or
**`OSMOSE_LOG`**; the environment matters because `deploy/pi/session.sh` bakes in
the command line.

**`--log debug` and `--verbose-midi` are different questions.** Debug explains
what the surface DECIDED — every dump's streams, whether it counted as state,
what cleared the reading mark and at what offset from the recall. `--verbose-midi`
is the `wire` tag, every message sent, and it is pinned out of `debug` on purpose:
a dump is ~620 messages and would bury the eight lines that answer anything.

To find out why the panel lags a preset change:

```
OSMOSE_LOG=debug   # then change a preset and read the [midi] lines
15:42:37.358 DEBUG [midi]  recall bank 30 program 7 — waiting for the device
15:42:37.362 DEBUG [midi]  seed: 'alenvers' — 6 macro names, 5 tags, no values
15:42:37.566 DEBUG [midi]  dump: 20 messages ... at +0.21s — ANNOUNCEMENT ONLY
15:42:38.776 DEBUG [midi]  dump: 620 messages ... at +1.42s — substantive [text matrix]
15:42:38.777 DEBUG [midi]  reading mark off after 620 messages at +1.42s
```

**The Pi**: Raspberry Pi OS Lite 64-bit (Trixie), arm64, Python 3.14.3 (pyenv; the
system's is 3.13),
PySide6 / Qt 6.11.1, ~267 MB resident. The app is the whole X session.

**Versioning** is `git describe` — there is no file to edit. `version.py bump
patch|minor|major` tags; everything between tags reports `1.0.0+7.g1a2b3c4`.
Deploy stamps it into the payload, because the deployed tree has no `.git`.

**...AND IT IS AUTOMATIC SINCE 2026-08-05: EVERY COMMIT TO `main` IS TAGGED,
AND THE COMMIT DECIDES THE LEVEL.** `scripts/hooks/post-commit` runs
`version.py bump auto --allow-dirty`; `scripts/install_hooks.sh` is what
puts it where git looks, because `.git/` is not tracked and a hook nobody
installed is a file. **Run it after a fresh clone** — `--check` says whether it
is in place.

- **`auto` IS A HEURISTIC OVER THE DIFF AND SAYS SO.** This is an appliance
  with one user, so `version.py` mechanises its own translation of semver:
  MINOR when the commit ADDS something a player could notice (a new `.qml`,
  a new module under `osmose/`, a new migration, a new `- id:` in the
  parameter tables), PATCH otherwise — erring toward MINOR since a refactor
  that splits a module reads as an addition, and over-reporting a capability
  is the cheaper error. `tests/test_version_decide.py` is the twelve cases.
- **MAJOR IS NEVER INFERRED**, and a `Version: major|minor|patch|skip` trailer
  in the commit message always wins — consulted FIRST, not as a tie-break.
  `skip` tags nothing at all.
- **The `+N` in `git describe` is permanently `+0`.** The version says WHICH
  commit and no longer says HOW FAR past a release, and `RELEASES.md` — which
  is organised by tag — gains a row a commit. `auto` does not change this.
- **It is `post-commit`, not `pre-commit`.** `pre-commit` runs before the
  commit object exists, so `HEAD` there is the PARENT and every tag would name
  the commit before its own. It also only fires **on `main` in any worktree**:
  `.git/hooks` is shared by all of them, and several agent worktrees committing
  at once would otherwise race for one tag namespace.
- **`git merge` DOES NOT RUN `post-commit`, so a clean merge to `main` landed
  UNTAGGED.** Git runs `post-commit` from `git commit` alone; a merge runs
  `post-merge`, which now execs the same file. Found 2026-09-24 merging
  `blocks-polish`; v2.19.0 was cut by hand. `install_hooks.sh --check` lists
  both.

---

## Conventions

- Feature work happens in a git worktree under `.worktrees/`; commit each
  logical change.
- **`v1-final` is the tag before v1 was deleted.** It is the only rollback:
  `git checkout v1-final`, and it needs `preset_database.json` — in the
  private osmose-data repository since 2026-09-28 — restored into v1's own
  file. Do not delete the tag.
- Scripts go in `scripts/` with a header comment stating purpose and usage.
- Plan and design documents in `docs/` record *why*, and **the reasoning is what
  must survive — not necessarily the file**. Amended 2026-08-03, having been an
  unqualified "never deleted".

  **A stale document may be removed if it is committed in git history**, which
  is the whole condition: `git log --diff-filter=D --name-only -- <path>` finds
  it again, so nothing is lost and the working tree stops carrying a wrong
  answer. Three things go WITH the removal, in the same commit:

  1. **Every reference to it, updated.** This is the load-bearing part. Deleting
     a file other documents point at is the failure this repository has hit
     three times — `test_design.py` took `gen_hues.py --check` with it,
     `test_press.py` was named as the gate by five files while not existing.
     `grep -rn` for the path is what finds them.
  2. **A pointer left where the reader would have looked**, saying the file
     existed, why it went, and how to retrieve it — so the next reader learns a
     fact rather than finding a gap.
  3. **A record in a document that is MAINTAINED rather than snapshotted**, if
     anything in it is still live.

  **The distinction is snapshot versus reasoning.** A `HANDOFF-*.md` is a
  photograph of one day and is wrong the next; a design document explaining why
  an approach was rejected stays true for as long as the approach exists.
  Removing the first is maintenance and removing the second is vandalism, and
  the test is *"could this become stale?"* — if it cannot, it is reasoning.
  Never remove an UNTRACKED document: git history is the whole safety net, and
  a file that was never committed has none.
- **TODO.md holds what is open, and nothing else.** Added 2026-08-11, after a
  single session ran two compaction passes on it in a row — 3,514 lines,
  because "DONE 2026-07-30" and "SHIPPED 2026-08-03" and "ANSWERED 2026-08-04"
  had all been left standing beside whatever was still genuinely open on the
  same item, one dated label at a time, for a week and a half. The label
  doesn't matter — DONE, ANSWERED, SHIPPED, MEASURED, CLOSED, CONFIRMED, all
  mean the same thing here — completed work does not stay in this file, full
  stop. `git log` has every commit; `RELEASES.md` has the day-by-day account,
  in prose, of what was built and why. **When an item resolves, cut the
  resolved half of it and keep only what's still open** — a mixed item ("(2)
  BUILT, (1) still open") loses its own built half the moment it's read, not
  at the next cleanup pass. A fully resolved item loses the whole entry.
  **PARKED is the one exception**, because it isn't completion — it's a live
  decision to not work on something, made by the owner, and the decision
  itself is what has to stay findable. A DISCARDED feature's reasoning, if
  something load-bearing elsewhere depends on it (an off-by-one, a rejected
  approach nobody should re-propose), gets ONE line and a pointer to git
  history — not the reasoning restated in full a second time.

---

# Traps

Everything below cost real time to find. They are grouped by what you would be
doing when you hit them.

## Working on the instrument

**Evidence: `docs/TRAPS_INSTRUMENT.md`** — every headline below is a heading
there, in this order, with what was measured and what it does not cover.

- **NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY.** The Osmose "goes
  insane and requires a reboot"; `osmose/core/driver.py` gates every outbound
  message from recall until the device reports back.
- **A clock master sends START, not just pulses.** A perfect 24-PPQN train with
  no `0xFA` in front of it runs nothing.
- **The clock's pulse timer is NOT the flush timer**, so nothing gating the
  flush path applies to it — `_on_pulse` stops for `device.recalling` and for a
  scan itself.
- **Never echo CC 117** — the Osmose silently disables `haken local control`
  when it arrives on Port 2.
- **A dump is a PARTIAL statement.** Apply each facet only if its stream is in
  `Dump.streams_seen`.
- **THE ANNOUNCEMENT CARRIES A TRUNCATED `s_ConText`**, and "twenty messages
  cannot hold the control text" is FALSE — so a guard shaped *"did it tell us
  the text?"* passes on almost nothing.
- **A CAPTURE NOBODY REPLAYS IS NOT EVIDENCE.** `tests/corpus.py` drives the
  four scenarios now.
- **THE PATCH POINTS ARE NOT IN A STREAM, and `streams_seen` cannot speak for
  them.** Guard them on `substantive` and never on `dump.cells`.
- **THE MATRIX SELECTION IS THE ONLY THING IN THIS PROTOCOL THAT ANSWERS** —
  and this firmware does NOT answer it, so every matrix write works BLIND.
  Never send `matBegPos` (116).
- **14-BIT MACROS RE-CONFIRMED 2026-08-03, on the firmware the panel now
  reports.** The fraction CC must come BEFORE the macro CC.
  `probe_macro_lsb.py test`.
- **AN EDIT DOES NOT ASSERT A WHOLE CELL, AND A TEST PROVED IT.**
  `patch_points.CellIntent` carries `claims`, the only fields it may be judged
  on.
- **AN UNCONFIRMED EDIT MUST BE DRAWN**, because the instrument acknowledges
  nothing. `Matrix._shown` lays `_pending` over the device's cells.
- **TWO EDITS TO ONE CELL MUST COMPOSE.** `Engine.cell_now` reads the
  outstanding expectation first and the device's last word second.
- **`ch1_cc` IS KEYED BY CC NUMBER TOO, so the macro banks collapse
  last-wins.** Read `Dump.macros`, which carries 1..90 as full 14-bit values.
- **`haken.set_macro(46)` and `set_macro(88)` each emit ch1 CC 117 — the DSP
  ping.** `router.py` blocks it outbound; enforce the refusal at the call site
  as well.
- **`macro_address` refuses `n < 7`.** The six front-panel macros are plain
  CC 12–17.
- **THE NAME ARRIVES ~1.4 s BEFORE THE PATCH DOES**, so drop what a preset
  change INVALIDATES on the announcement and RECOMPUTE on the configuration.
- **A dump answers the question that was asked before it started.** A recall
  lands inside the idle poll's dump of the preset you just left; `midi_link`
  drops that one.
- **Anything that waits on the instrument needs a wall-clock backstop** —
  `SYNC_PATIENCE_S`, like `RECALL_SILENCE_S`.
- **An empty slot does not blank the name** — the device answers with whatever
  was already loaded. `Scanner` compares a fingerprint of the whole answer.
- **THE VENDOR'S `.mid` PRESET FILES ARE NOT WIRE TRAFFIC**, and `decode` hands
  one back as an empty `Dump`, silently. Go through
  `scripts/archive.py` — an archive states only DIFFERENCES.
- **`grep 'HakenMidi.h' | head` SILENTLY RETURNS NOTHING — THE PIPE IS HALF
  THE BUG.** Read `ref/derived/`, which `ascii_vendor.py` writes.
- **CC 114 IS THREE UNRELATED THINGS BY CHANNEL AND DIRECTION** — DSP usage
  out, a mode SWITCH in, the macro `m43`/`m85` on ch1. `router.py` refuses it
  outbound.
- **A VENDOR TABLE SAYS WHAT IS DOCUMENTED; THE VENDOR'S OWN FILES SAY WHAT IS
  SHIPPED, and the second is the stronger source.** `tags.py`'s `Extension`
  group holds what is in neither table.
- **TWENTY-FOUR STREAM-20 IDS WORE STREAM-24 NAMES, AND THE HEADER SAID SO ALL
  ALONG.** The vendor writes them `(n)`, which means *no name*.
- **THE VENDOR'S `HakenMidi.h` IS NOT UTF-8, AND `grep` RETURNS NOTHING FOR IT
  WITHOUT SAYING WHY.** `ref/derived/…/HakenMidi.h` is an ASCII copy at the
  same lines.
- **CC 9 IS `ccMonoSwitch`, AND THE PLAYING PAGE DREW IT AS `pressure_glide`
  FOR THE WHOLE LIFE OF THIS PROJECT.** A dud probe key drops the renamed
  control from the surface in silence.
- **A UNIT THIS PROJECT CANNOT SOURCE IS WORSE THAN NO UNIT**, and `eq_freq`
  shipped an invented log taper; `scale: anchors` states the vendor's own
  landmarks instead.
- **Preset names cannot be read in bulk.** Proven, not assumed: `sysToMidi`
  answers, but what it brackets is analysis slots, all empty.
- **THE KEYBOARD ARRIVES ON BOTH PORTS, DIFFERENTLY, AND THE HAKEN ONE SENDS
  NO VELOCITY AT ALL.** The play port feeds `Keyboard.strike` ONLY, never the
  voice decode.
- **THE OSMOSE CAN BE PLAYED OVER MIDI — on the HAKEN port, and it ANSWERS.**
  The member channel the engine allocates can be **16**; the PLAY port takes no
  MIDI in at all.
- **THIS FIRMWARE DOES NOT ANSWER EITHER OF MIDI'S OWN RPNs — 0 and 6 — WHILE
  THE HAKEN POKE FOR THE SAME PARAMETER WORKS.** Use stream-20 id 40 for bend
  range.
- **THE FACTOR OF 8 WAS THE PRESET'S OWN BEND RANGE, and it is stream-20 id
  40.** Every point is `ch1Bend(b) = b - 95`, and the panel shows `min(v, 96)
  st` (`Display.cap`).
- **A DUMP DOES NOT SAY WHICH SLOT IT CAME FROM, so anything that MOVES the
  preset has to find its way home through the tracked export** — placed rows
  only.
- **`External MIDI Mode` CANNOT BE OBSERVED WITH NOBODY AT THE INSTRUMENT**, so
  a probe run alone can only say *unobserved*.
- **`probe_standard_midi.py listen` PRINTED THE WRONG CHANNEL for its whole
  existence.** A readout that aggregates has to aggregate on everything that
  distinguishes.
- **THE INSTRUMENT SENDS NO REAL-TIME MESSAGE OF ANY KIND**, so it cannot be
  FOLLOWED as a clock master. Sysex is a separate, bounded answer.
- **Expressive E and this project were both right about velocity, about
  different ports.** The play port's velocity is derived from Pressure axis
  MOTION, which is a RATE.
- **A WEBFETCH SUMMARY IS NOT THE SOURCE TEXT, AND FOUR "QUOTATIONS" HERE CAME
  OUT OF ONE.** Read the page before putting anything in quotation marks.
- **VELOCITY ON CHANNEL 1 IS THE INITIAL PRESSURE, and it explains a filed
  curiosity.** Channel pressure is required alongside a note-on when sending
  MPE, and IGNORED on channel 1.
- **A PERFORMANCE IS NOT A CONVERSATION, and the corpus tests said so before I
  did.** Performances live in `tests/fixtures/keyboard/`, and every name states
  the PORT.
- **THE OSMOSE ANSWERS NO DISCOVERY MESSAGE AT ALL — not even MIDI's own.** It
  VOLUNTEERS its firmware in every dump, and nothing sends a sysex here without
  passing `refuse_unless_read_only`.
- **THE BANNER SAYS "firmware not yet stated", EVERY TIME, and that is
  correct.** It prints before the first dump, and there is nothing to ask.
- **A DUMP THE DEVICE VOLUNTEERS MAY CARRY NO IDENTITY AT ALL** — the identity
  CCs precede the first `ccStream`, and an unsolicited collection opens ON it.
- **"EXTERNAL MIDI MODE" IS A GLOBAL SETTING THAT CHANGES THE WIRE**, with no
  way to read it. Read off the instrument 2026-08-02: MPE, and `2/3 note &
  matrix`.
- **POLY KEY PRESSURE IS THE HAKEN BULK CARRIER AND ALSO PER-NOTE
  AFTERTOUCH.** `sData` is `0xAF`, so only the CHANNEL separates a dump from a
  finger.
- **A KEYBOARD CAPTURE WAS SITTING IN `config-dump-fat-model-d.json` THE WHOLE
  TIME**, so a capture is not purely a configuration. `ccFracXYZ` (CC 87) is a
  PREFIX. The capture itself left the tree 2026-09-28 (osmose-data, and
  git history); `config-dump-alpha.json` carries the same finger through a
  generated dump.
- **ALL-SOUND-OFF FOLLOWS OUR RECALL, NOT A PRESET LOAD**, so nothing rests on
  its arriving — `engine.recall` releases the picture itself.
- **Match MIDI ports by name, never index. Bank/program: the device UI shows
  1–128, the wire is 0–127.**
- **A write that reads back correct is not a write that LASTS.** Verify across
  a RECALL, not just across time — the preserve flags (`PresSurf` 56, `PresPed`
  57, `PresEnc` 58) default to letting a preset load overwrite everything; a
  poke is RAM only.
- **Always confirm the stimulus occurred before concluding from silence.** Two
  wrong conclusions in this project came from watch windows in which nothing
  actually happened.
- **`collecting` answers "is a burst arriving", NOT "has the device
  finished".** The second burst lands in the collection you just opened;
  `Scanner` waits on `Osmose.quiet_for` too.
- **A SCAN OWNS THE INSTRUMENT**, which volunteers a dump at every recall:
  `_apply_dump` ignores them, `device.tick()` is not called, and `_expire_sync`
  is skipped.
- **A PROGRESS LINE MUST NOT MIX PHASES OF A STATE MACHINE.** `Scanner.index`
  counts slots FINISHED, so `progress()` derives every field from the slot just
  finished.
- **ON CHANNEL 2, A DELTA OF 64 READS AND A DELTA OF 0 WRITES.** Because 0
  writes, `core/canary.py` re-proves the convention at every connection.
- **A BACKSTOP RUNS LAST WITHIN A TICK, so anything that re-asks on a periodic
  must clear its own predecessor** — the sweep expires its own table before
  filling it.
- **Registration order is what enforces "never read while collecting".**
  `idle-poll` must be registered BEFORE `cc-sweep`.
- **"THERE IS NO PARTIAL DUMP" WAS WRONG, and it was written down three
  times.** `ccTask` 22 `contTxtToMidi` returns the control text — stream 1
  ONLY, so no preset NAME.
- **`ccTask` 50 `anlysToMidi` ANSWERS TOO** — 40 analysis slots, and **A BLANK
  SLOT IS A SPACE, NOT AN EMPTY STRING**.
- **"IGNORED" AND "NOT IMPLEMENTED" ARE THE SAME BYTES, and only two things
  distinguish them.** The honest form of a negative is *this firmware does not
  answer it*.
- **`ch16 cc82` IS `ccLoopDetect` TOO, AND IT MOVES ON ITS OWN.** MEASURE THE
  FLOOR in the same session — `probe_partial_dump.py control`.
- **A SHORTENED `C=` LIST IS A CONTRADICTION, NOT AN OMISSION.** The tag line
  is transmitted COMPLETE, so a shorter one `disagrees` where silence is
  `missing`.
- **WHAT THE SEED CANNOT ANSWER MUST NOT BE LEFT ON SCREEN.** `Bridge.stale`:
  on a control, what it IS stays and what it HOLDS goes. Mark it in ONE
  `set_stale` AFTER the seed.
- **FORMULAS ARE WRITABLE, MEASURED 2026-08-04 — and a recall is the undo.** A
  stream-19 poke moves exactly the id it names, and the cursor does NOT survive
  a recall. `probe_formula.py` REFUSES a formula the loaded patch uses.
- **A FORMULA READOUT MUST SAY WHICH FORMULA IT IS DESCRIBING, because
  `ccFormSel` IS A CURSOR.** `FormulaRead` carries the SELECTOR off the
  device's own echo, and `0 === 0` is refused FIRST.
- **`_note_formula` RUNS AFTER `_apply_facets`, AND THE ORDER IS THE RULE.** A
  request about the preset you have just left may not be answered by a dump of
  the one you are now in.
- **A cached dump must mean "as it LOADS", not "as it was last seen".** Only
  the dump answering a recall is kept, and the first touch of any control
  cancels that.
- **A CHANNEL FILTER ON THE MIDI RING HIDES EVERY SYSTEM MESSAGE, and the ring
  is right to do it.** Narrowing to ch16 filters away the first sysex this
  firmware ever sends.
- **THE OUTBOUND HOLD IS A SECOND GATE AND MUST NEVER BE THE RECALL GATE.**
  `RecallGate` is opened by a DUMP ARRIVING, so anything borrowing it is
  released by the next dump. `Driver.silent` is the question every sending
  path asks; `select_preset`'s exemption is written at the one place it
  applies.
- **A GATE THAT STOPS *US* MUST NOT ALSO STOP THE REMOTE SENDER IT WAS
  OPENED FOR.** `midi.subscribe` closes `OutboundHold` as its own `yield`
  claim, and `midi.send` — that SAME connection's sending path — asked the
  hold it had just closed for permission, and lost every message with no
  error. `Driver.send(..., honour_hold=False)` is `Engine.send_raw()`'s one
  exemption; `RecallGate` stays unconditional for everyone.
- **A STATE FLAG READ AFTER THE OPERATION THAT MIGHT FLIP IT MISSES ITS OWN
  TRANSITION.** `_pump_looper` asked `Player.playing` AFTER calling
  `pump()`, which is precisely when a finishing take flips it, so the tick a
  take stopped went unreported until something unrelated refreshed it. Read
  the BEFORE state first, always, the way `_hotplug`'s own `was =
  self._connected` already does.
- **A TAKE THAT ENDS ON AN UNRELEASED NOTE FREES ITS CHANNEL THE INSTANT
  THAT NOTE IS SENT, not when something later releases it.** `Player.pump`'s
  end-of-events check calls `stop()` (releasing every pool reservation)
  inside the SAME call that sent the take's final message, so a one-event
  test fixture never holds its channel long enough for a second take to see
  it as taken — give a "held" take a second, far-future event.
- **A SETTING'S APPLIER STARTS ON A CAPTURE OPENED AFTER ITS RECALL, AND STOPS
  WHEN THE NAME MOVES.** A name and `s_Mat_Poke` are not enough — the idle
  poll's leftover dump of the SAME preset passes both and describes the moment
  before the recall; and a front-panel change never reaches `recall()`.
- **A SAVE ON THE OSMOSE WRITES THE SLOT THE EDIT WAS LOADED OVER.** A patch
  loaded over factory 34:68 and saved on the panel replaced the factory
  preset, under its old name. Duplicate from a USER preset; verify by recall.
- **A CONFIG POKE THAT RETYPES A FILTER SLOT TAKES ON ONE DSP OF THREE**, and
  injected channel-1 notes all land on that one, so every injected test
  passes. A patch here is cells and formulas only.
- **A NEW NAME IS ANSWERED WITH A DUMP, AND A DUMP MOVES THE MATRIX CURSOR.**
  `load_matrix_patch.py` sends the name LAST, one cell or two pokes a burst,
  and reads everything back.

## Writing QML

**Evidence: `docs/TRAPS_SURFACE.md`** — every headline below is a heading there, in this order, with what was measured and what it does not cover.

- **QML coerces a string to a `color` on ASSIGNMENT, never as a function
  ARGUMENT.** Read a colour's channels through `Theme.asColour()`. Nothing
  warns.
- **Loading QML is not evaluating it.** A throwing binding compiles perfectly.
  Render or run; a load-only smoke test proves nothing.
- **A QML TYPE MUST BE REGISTERED BEFORE THE FIRST `QQmlEngine` IN THE
  PROCESS** — not before the one that uses it. The error names an innocent
  item elsewhere; `osmose/qt/registry.py` registers at IMPORT.
- **`qmlRegisterSingletonInstance` binds an instance to ONE engine.** Use
  `qmlRegisterSingletonType` with a per-engine callback, and force
  `CppOwnership`.
- **`findChild(QObject, name)` finds the right object and returns the WRONG
  WRAPPER** — and later `Internal C++ object already deleted` on a live item.
  Ask for `QQuickItem`, as `osmose/qt/probe.py` does.
- **A `QQmlApplicationEngine`'s root objects have NO PARENT, so Python owns
  them.** Take the window once and hold it — a property that rebuilds the
  wrapper per read destroys it.
- **`findChild`/`findChildren` walk the QOBJECT tree**, and a `Repeater`
  delegate's contents are not in it. Walk `childItems()`, as
  `osmose/qt/probe.py` does.
- **`dataChanged(first, last, roles)` tells a delegate to re-read EXACTLY
  those roles.** A role left off is a value the delegate never asks for again
  — invisible to any unit test.
- **A derived type that REDECLARES a base property has two of them** — and a
  delegate's `required property` IS that redeclaration: take `required
  property var model`.
- **TWO MODELS OF ONE PAGE CAN WANT OPPOSITE THINGS, and the row's is not the
  detail's.** `Params.detailModel(page)` keeps what `PageModel` drops
  (`drop_unused=False`).
- **A property can be accepted and rendered nowhere** — a whole chain can be
  correct with its top end unattached. `tests/test_stale_render.py` is what
  sees it.
- **A RENDER DIFF MUST ASK BOTH QUESTIONS, or it passes a facet bound too
  broadly.** Each facet declares the REGION it may touch, and the pixels
  outside it must be identical.
- **AN `objectName` ON A NON-VISUAL QObject CAN NEVER BE FOUND.** A
  `TapHandler`, `Timer` or animation is not on the visual tree. Reach it
  through `item.children()`.
- **`Qt.callLater()` runs its closure OUTSIDE the binding scope**, so
  component `id`s are not resolvable inside it — silently, every time.
- **Object-scope lookup reaches the enclosing COMPONENT ROOT, not up the
  parent chain.** A `required property modelData` alias must go on the
  delegate root.
- **Never name an `id` after a built-in `Item` property** — `id: scale` reads
  `undefined` — and never a PROPERTY after a FINAL one: `baseline` refuses to
  load. `VoiceLane.qml` says `floorLine`.
- **A hover-enabled `MouseArea` APPLIES its `cursorShape`**, defaulting to an
  arrow, overriding the blank cursor. Set `Qt.BlankCursor` on any that is
  added.
- **A HARDCODED `cursorShape` CANNOT HEAR A PYTHON FLAG.** `--cursor` skips
  building `CursorPolicy` on the window, but `Modal.qml`'s own `MouseArea`
  set `Qt.BlankCursor` as a QML literal with no way to know the flag exists.
  `Ui.cursorManaged`, threaded through `registry.build`, is the route from
  the CLI into QML; there are no context properties in this surface, by
  rule.
- **`PathAngleArc.moveToStart` DEFAULTS TO TRUE**, which for the second arc of
  a ring sector draws a chord across the shape.
- **`Shapes` angles start at THREE o'clock**; the knob's start at twelve.
- **Size from `Theme` constants**, never from a parent `Positioner` — that is
  a binding loop, and a `Row` anchored left *and* right spans the window.
- **A `Flickable`'s default property puts declared children in its
  `contentItem`** — draw anything *against* a list as its SIBLING, and
  overriding that sibling's `visible` REPLACES the component's own guard.
- **A `Flickable` CLAMPS `contentY` WHEN ITS VIEWPORT GROWS, and the matrix
  grid lost its scroll that way on every single edit.** Restoring the position
  needs a LATCH: the rectangle comes back over SEVERAL frames, each clamping.
- **`Theme.pressed()` returns an OPAQUE colour** (`Theme.blend` ends alpha
  1.0) — be opaque at rest, or `Theme.glass(Theme.pressed(...))` for a GLASS
  tile, never in a `Modal`.
- **`transform` CROSSES AS A `QQmlListProperty` AND HAS NO CONVERTER** — and
  `probe.find` cannot see a `Scale`/`Rotation` either. Give it an `objectName`
  and `findChild(QObject, …)`.
- **A `border` group crosses to Python as a `QQuickPen` and cannot be read**,
  so anything a test must assert about it needs a named property.
- **A property bound to a JS FUNCTION'S return value crosses as a
  `QJSValue`**, not the auto-converted dict a property bound to plain model
  data gets. `.toVariant()` is what actually unwraps it; `item.property(
  "entry").get(...)` raises `AttributeError` with nothing pointing at why.
- **AN ITEM SIZED FROM ITS OWN CONTENT IS ZERO WHEN IT HAS NONE, and that is
  exactly when the empty-state notice inside it has to be read.** Anchor the
  container to whatever is below it instead.
- **`Grid` with BOTH `rows` and `columns` pinned does not re-lay-out** when
  its delegates arrive late. Use a `Row` for a row.
- **A `Repeater` is itself a CHILD of its parent**, so `children.length` is
  one more than the number of delegates. Divide by the model's own length.
- **A `Row` lays out past its parent quite happily** and the `Modal` above it
  clips — no warning, no overflow indicator, just a missing option.
- **Animate the POSITION, not the pieces.** Several items meaning one thing
  need one animated value between them.
- **`Theme.pressed` returns an OPAQUE colour** — via `Theme.blend`, alpha 1.0.
  Give it an opaque rest colour (`Theme.washed`) first.
- **The `Window` attached property needs `import QtQuick.Window 2.15` in that
  very file** under Qt 5.
- **Measure on the Pi, not on the Mac**, and **check `vcgencmd get_throttled`
  before quoting a Pi number** — the old figures were under-voltage.
- **Qt PAINTS NO FRAME until the JS call stack unwinds**, so "close this and
  then do the work" cannot be fixed by reordering two lines.
  `Bridge.selectPreset` arms a one-frame timer.
- **The window cursor is not yours alone.** A `QQuickWindow` UNSETS it on
  leave, falling back to X's black root cursor on the Pi. `CursorPolicy` and
  `session.sh` are the two halves.
- **A HAND-COMPUTED GEOMETRY TABLE CANNOT SURVIVE A VARIED PARAMETER — the
  derivation has to become the declaration.** The aurora's `widthAt(i)` IS the
  formula now, and the test asserts the GEOMETRY off the live item plus a
  CEILING.
- **AN RGB BLEND BETWEEN TWO SATURATED HUES PASSES THROUGH THE DESATURATED
  MIDDLE.** `auroraField.curtain()` walks the HUE upward round the wheel;
  downward is the SHORT way for some pairs and wrong.
- **A CONTINUOUSLY MOVING GRADIENT STOP REBUILDS A TEXTURE EVERY FRAME.** Qt
  keys a `Rectangle`'s gradient on its stops; the aurora's `heat` is QUANTISED
  to 32 steps.
- **A BINDING WITH NO REACTIVE DEPENDENCIES IS A COMPUTE-ONCE, and
  `Component.onCompleted` IS TOO LATE FOR AN ANIMATION'S `to`.** A binding
  evaluates on first READ, before the first delegate asks; `root.chance()` is
  the aurora's seam.
- **PLATE CARRÉE ON THE ALT-AZIMUTH SPHERE IS NOT SHAPE-TRUE, and every star
  is still at exactly the right altitude and azimuth.** `StarField.qml` is
  STEREOGRAPHIC; the test states a CONSTANT RATIO, not a scale.
- **A HEIGHT FLOOR ON A QUANTITY BAR DRAWS ZERO AS SOMETHING, and sixty-one of
  them are a RULER rather than a shape.** `visible: load > 0` is the fix, and
  the neighbour gap must be a SHARE of the pitch.
- **A QT SIGNAL EMITTED ON THE RENDER THREAD CALLS PYTHON THERE, AND THE
  DEADLOCK IT CAUSES HOLDS THE GIL, so a watchdog cannot fire either.**
  `frameSwapped` is that signal; use `afterAnimating`.
  `qInstallMessageHandler` is the same hazard by another door.
- **VSYNC CANNOT BE DEFEATED FROM MESA, SO A FRAME INTERVAL ON THIS PANEL IS
  NOT A COST.** Measure CPU ms/frame across threads, and sweep the LOAD until
  60 Hz breaks.
- **QT QUICK 3D DRAWS NOTHING UNDER `QT_QPA_PLATFORM=offscreen`, WHICH IS THE
  PLATFORM EVERY TOOL HERE USES.** `View3D` refuses on the SOFTWARE backend:
  `loaded: True`, no warning, one colour. `tests/rhi.py` and
  `render_ui.py --platform` WERE the escape route until the 3D savers went
  (2026-09-25; git history). Anything 3D that comes back needs one again,
  and it must never skip.
- **AN INSTANCED `Model` DRAWS *ONE* OBJECT WHEN THE RHI CANNOT INSTANCE, AND
  DESKTOP OpenGL ON THIS PI CANNOT.** `osmose/qt/graphics.py` asks for GLES
  before the first `QGuiApplication`, and a cost that comes back flat in the
  load is the signature of a load that is not being drawn. The 3D savers are
  gone (2026-09-25) and the GLES request stays; `TODO.md` holds the question.
- **FOUR THINGS NOW WANT THE HEADER'S ONE SLOT, AND THE ORDER IS BY WHAT A
  PERSON CAN ACT ON.** FAULT (4 s, and never comes back if it is missed)
  outranks SCAN (twenty minutes, a moving number) outranks REMOTE (a state
  still true in twenty minutes) outranks READING (~1.4 s, recurring). The
  flash is the ONLY one that expires, which is what makes the ranking safe —
  every other claimant returns by itself.
- **A `widget ===` STRING COMPARE IS A SECOND VOCABULARY THAT CAN FALL OUT OF
  STEP WITH THE FIRST.** `grep -rn '=== "segmented"'` finds every such site;
  `loader.DISCRETE_WIDGETS` is the one list a NEW discrete widget must be
  checked against by hand — nothing makes a QML string literal consult it.

## Touch and rotation

**Evidence: `docs/TRAPS_SURFACE.md`** — every headline below is a heading there, in this order, with what was measured and what it does not cover.

- **`DragHandler.translation` is in SCENE coordinates — never use it here.**
  The surface is turned 270°. Use `centroid.position -
  centroid.pressPosition`.
- **A modal must DISABLE what is behind it, not merely cover it.** A
  `MouseArea` above a `TapHandler` does not stop it. `enabled: false` does.
- **A `TapHandler.gesturePolicy` that takes an EXCLUSIVE grab makes a handler
  on top fire the one underneath as well.** Only the default `DragThreshold`
  yields, and lets a `Flickable` steal; travel past `startDragDistance`
  cancels it.
- **`PointHandler` is how to know a finger is down without taking it.** It
  only ever takes a passive grab — which `Flickable.moving` cannot tell you.
- **A popup must be parented INSIDE the surface**, never to
  `Window.contentItem`, or it is laid out in the unrotated frame.
- **Do not put `Option "Rotate"` back in xorg.conf.** It forces a shadow
  framebuffer and tears — and `/dev/fb0` IS NOT THE PANEL: **no screenshot of
  the running panel over ssh.**
- **Touch is genuine multitouch protocol B**, so single-touch behaviour is
  always a userspace bug, never the panel.

## Layout and fonts

**Evidence: `docs/TRAPS_SURFACE.md`** — every headline below is a heading there, in this order, with what was measured and what it does not cover.

- **Fonts are layout.** Every width budget was measured against **Piboto
  Condensed**, which a Lite image has not got. Nothing errors.
- **`render_ui.py` RESOLVES FONTS PER MACHINE, so a render taken on the Mac is
  not evidence about the panel** — DIN Condensed there, Piboto Condensed here,
  35% wider for `F#4`. `deploy/fonts/` is the fix (a BUNDLED face renders
  identically on both); `QT_QPA_PLATFORM=offscreen` runs `render_ui.py` **on
  the Pi**, which is the only way to see a face that is not bundled.
- **Nothing on screen says when a budget stops being met** — a tab simply
  leaves the panel, a row is simply not drawn. The preset panel is **190 of
  190** (2026-11-23, and the same before saved settings). `measure_panel.py`.
- **THE ACTIVITY LANE'S 425 PIXELS ARE v2 BEING RIGHT, and that took a week to
  connect up.** **Before chasing a non-zero region, check whether v2 is the
  side that is correct** — it was, twice.
- **THE PANEL'S PIXEL GATE IS DELIBERATELY BROKEN AS OF 2026-08-02.** The
  patch badge was widened by request, so `--compare panel` is **12.32%**. A
  NEW non-zero region is still a fault.
- **`PatchRibbon.barHeight` is separate from `px` for a reason.** WIDTH is how
  countable the stripes are; HEIGHT is only how easy the band is to see.
- **A 1px stripe that antialiases is a 2px grey one.** `px` is an INTEGER
  scale. `render_ui.py` always antialiases; do not chase that in the QML.
- **A MODAL'S CONTENT IS NOT ITS PANEL HEIGHT**, and it fails silently — the
  QML clips, so a row is simply not there. `Modal.edge` is 4.
- **The Pi measures text differently from the Mac.** Prefer a fixed `Grid`
  with a computed column count over a `Flow`, and fixed row heights over
  derived ones.

## Logging

**Evidence: `docs/TRAPS_TOOLING.md`** — every headline below is a heading there, in this order, with what was measured and what it does not cover.

- **`logging.StreamHandler` resolves `sys.stderr` ONCE, when constructed.**
  `log._StderrHandler` looks it up per record.
- **`propagate` is off on the `osmose` logger.** Alembic configures the root
  logger from a shell, and a propagating record prints twice.
- **`logger()` configures on first use. Deliberate** — this is an
  application, not a library.
- **STDERR IS NOT THE ONLY CHANNEL ANY MORE — THE RING IS THE ONE THE PANEL
  CAN SHOW.** `osmose/log.py` keeps `RING_LINES` = 1,000; `models/eventlog.py`
  drains it ON THE TICK, off the GUI thread. Newest RECORD first.
- **QML ERRORS DO NOT GO THROUGH PYTHON LOGGING, and the bridge that routes
  them MUST NOT be installed by `build_shell`.** `qtlog.install()` is
  last-writer-wins, and one there displaces `tests/surface.py`'s own.
- **WHAT THE FAULT ROUTES COVER, exactly.** Qt messages, `sys.excepthook`
  (Python slots invoked from Qt included) and `threading.excepthook`. NOT a
  swallowed `except`, `sys.unraisablehook`, a C++ fatal, `KeyboardInterrupt`.
- **THE FLASH RIDES THE TICK, NOT A QML TIMER.** `FLASH_S` = 4 s, armed and
  expired by `Log.poll`. Tapping it opens the log OPEN FIRST, AIM SECOND.

## The preset database

**Evidence: `docs/TRAPS_DATA.md`** — every headline below is a heading there, in this order, with what was measured and what it does not cover.

- **Two write paths address a preset DIFFERENTLY, and they used to make two
  rows.** `observe()` matches by NAME, `_upsert()` by SLOT; 61 of 670 doubled.
  A partial unique index on `lower(name) WHERE bank IS NULL` refuses the
  second copy; `_absorb_unplaced` reconciles old pairs.
- **`getattr(x, "field", default)` ON A DATACLASS IS A SILENT WRONG ANSWER.**
  It turns "this field does not exist" into "this field is empty". Read
  fractions through `osmose.wire.dump`.
- **THE MIGRATION IS ONE-WAY, AND v1 CANNOT FOLLOW.** v2 stamps a database at
  Alembic 0005-0007 and v1's chain stops at 0004, so v1 marks itself
  untrustworthy and comes up with no library at all. v2 takes the XDG
  directory (`_data_dir()` rule 2). **Check `alembic_version` first.**
- **JSON has no integer keys** — and no TUPLE keys either, which is the same
  trap one level worse. `matrix`, `formula`, `ch1_cc` and `ch16_cc` come back
  keyed `"40"`, a patch point as `"[13, 13]"`, and nothing raises.
  `dump_from_snapshot` coerces; cells are stored `"13,13"`.
- **`_upsert` guards on `"snapshot" in data` for the same reason it guards
  `favourite`.** `import_json` comes through there and the export carries no
  snapshots — writing unconditionally blanks every cached dump on restore.
- **THE ANNOUNCEMENT WAS SPENDING WHAT THE CONFIG NEEDED, so a scan filled
  the cache and ordinary use emptied it.** A ~20-message announcement filed a
  293-byte stub over the 5,622-byte config. `_remember` takes `substantive`
  FROM `_apply_dump`; v2 cannot have it at all.
- **THE 61 ADDRESSLESS EXPORT ROWS ARE NOT DEAD WEIGHT, AND FOUR PRESETS USED
  TO LOSE TAG CODES ON EVERY RESTORE.** The fix is COMPLETENESS and not
  address: `Observation.truncated_text` asks what a statement HOLDS. A
  fragment may fill a gap and may NEVER shorten a tag list. This export is
  670 rows where the library is 609 — match the PLACED row.
- **Keep the snapshot out of `_comparable()`, out of `Row`, and out of the
  export.** `changed` reloads a several-hundred-item model; `Row` reaches Qt
  hundreds at a time; the export is read by eye.
- **A held `PresetDatabase` is as fresh as a reopened one.** An `Engine` is a
  connection pool, not a snapshot. Reopening it per recall cost 1.8 ms.
- **`Preset.__table_args__`'s `uq_addressless_name` BUILDS NOTHING.** Nothing
  calls `create_all` — every database gets that index from revision 0006's
  raw SQL alone. The declaration stays as DOCUMENTATION, pinned by
  `test_the_model_DOCUMENTS_the_index_the_chain_actually_creates`.
- **SQLITE'S `lower()` FOLDS ASCII ONLY, AND PYTHON'S `.lower()` DOES NOT.**
  `lower(column) == name.lower()` misses `Étude` and the insert then hits the
  unique index. Fold both sides in SQLite: `func.lower(a) == func.lower(b)`.

## Python and the loader

**Evidence: `docs/TRAPS_DATA.md`** — every headline below is a heading there, in this order, with what was measured and what it does not cover.

- **The YAML loader rejects duplicate keys.** PyYAML keeps the last one
  silently, which once left a *different* entry with no category at all.
- **A `segmented` control's default comes from its first option**, not the
  midpoint of its range — and a bare `on`/`off`/`yes`/`no` in one is a
  BOOLEAN, so an unquoted option id is `True`. The loader refuses both.
- **Write `Mapped[Optional[int]]`**, never `Mapped[int | None]`: SQLAlchemy
  resolves those annotations at mapping time, and `from __future__ import
  annotations` does not save you. `UP045`/`UP006` are refused in
  `pyproject.toml`.
- **`alembic revision --autogenerate` emits `nullable=False` with no server
  default**, which SQLite refuses on a table that already has rows.

## Linting

`ruff` arrived 2026-08-03. `pyproject.toml`'s `[tool.ruff]` carries the rule
selection with a reason on every `ignore`, and `tests/test_lint.py` is what
runs it — the config is not the gate, the test is.

**Evidence: `docs/TRAPS_TOOLING.md`** — every headline below is a heading there, in this order, with what was measured and what it does not cover.

- **RUFF'S DEFAULT RULE SET IS NOT THE ONE ITS DOCUMENTATION DESCRIBES, and
  the difference is 400 rules.** 413 on 0.16.1; the `dev` extra pins
  `ruff>=0.16,<0.17`. **Read `ruff check --show-settings` first.**
- **A BARE `ruff --fix` ON THIS TREE WOULD HAVE DELETED 149 `# noqa`
  COMMENTS.** `--diff --fixable RULE` first, one rule at a time; ask `RUF100`
  only as part of the whole configuration.
- **E402 PERMITS A CALL BEFORE AN IMPORT AND REFUSES AN ASSIGNMENT.** A file
  that only CALLS needs no suppression; one naming its root does. Describe a
  suppression in prose, never quote it.
- **IMPORT SORTING WOULD HAVE DEMOTED `render_ui.py`'s REGISTRY IMPORT AND
  LEFT THE PARAGRAPH SAYING IT WAS FIRST.** `# isort: split` ends the
  section; read what the comments CLAIM about the order.
- **`ruff format` IS NOT RUN AND MUST NOT BE.** This tree hand-aligns tables
  and prose, and measurements cite a line.
- **THERE IS NO `target-version`, DELIBERATELY.** Ruff reads it from
  `requires-python` (`>=3.14`); a second home would drift below the floor.
- **A RULE IGNORED IN THE CONFIG IS A RULE NOBODY ARGUES WITH AGAIN.**
  `BLE001` and `S110` were an argument about twenty SITES. **Prefer the
  narrowest scope that does not make you write the same comment twice.**

## The appliance

**Evidence: `docs/TRAPS_TOOLING.md`** — every headline below is a heading there, in this order, with what was measured and what it does not cover.

- **A Lite image lacks five things a desktop image gave for free**: pip and
  venv, X and lightdm, a condensed font, Qt 6's eight xcb libraries, and
  `graphical.target`. All five are in `install.sh`.
- **PEP 668**: Debian 12+ marks the system Python externally managed, so
  `pip install --user` does not warn, it **refuses**.
- **`git rm -r` DOES NOT DELETE A PACKAGE — it deletes the TRACKED files in
  it.** An ignored `.pyc` with no `.py` beside it is an implicit NAMESPACE
  PACKAGE: the import SUCCEEDS and returns an empty module. `rm -rf` instead,
  then check the import really fails.
- **A DEPLOY THAT CHANGES `session.sh`'s ARGUMENTS CANNOT BE PICKED UP BY
  `--reload`.** The app re-execs ITSELF under the old argv: exit 2, a restart
  loop, a blank panel. `sudo systemctl restart lightdm` is the only fix.
- **`session.sh` is `#!/bin/sh`, which on Debian is DASH.** A `[[ ]]` in it
  takes the `||` branch and `dash -n` cannot catch it.
  `tests/test_deploy_scripts.py` does.
- **`cmdline.txt` must stay ONE LINE.** A stray newline silently drops every
  parameter after it, including `root=`.
- **GPIO serial MIDI: `dtoverlay=midi-uart0` makes 38400 put exactly 31250 on
  the wire.** Always PL011, never the mini-UART.
- **If a compositor is ever introduced**, Raspberry Pi OS's `labwc` ships
  `<mouseEmulation>yes</mouseEmulation>`, which collapses every touch into one
  mouse pointer **before any client sees it**.
- **`/var/run/osmose.ctl` CANNOT BE CREATED BY THIS APP** — `/var/run` is a
  symlink to `/run`, `drwxr-xr-x root root`, and the app is an ordinary user
  under lightdm. `deploy/pi/osmose-tmpfiles.conf` is the answer and a `mkdir`
  in `session.sh` is not: `/run` is a TMPFS, so the directory survives until
  the next power cut and then the socket falls back to `$TMPDIR` **silently**
  while the client is still looking in `/run`.
- **A UNIX SOCKET PATH HAS A HARD 104-BYTE CEILING AND QT CALLS IT `Name
  error`** — no length, no path, no mention of a limit, and it reads like a
  permissions problem. It is `sun_path`, not Qt. Every socket test in this
  suite failed on its first run because pytest's `tmp_path` on macOS is ~140
  characters; `control/paths.too_long()` is asked BEFORE Qt is.
- **A CLIENT THAT IS STILL PUMPING ITS EVENT LOOP IS NOT A SLOW CLIENT.** Qt's
  `QLocalSocket` reads into an unbounded INTERNAL buffer on the peer's
  behalf. The `MAX_UNSENT_BYTES` bound catches a peer that has STOPPED; one
  that is merely slow to call `readAll` is bounded by its own memory and not
  by ours.
- **`nc -U` CLOSES THE INSTANT STDIN ENDS**, so `printf … | nc -U SOCKET`
  prints nothing and looks exactly like a dead socket. `-i 2` is what makes
  the control socket drivable by hand.
- **GRAPHVIZ `splines=ortho` SILENTLY DISCARDS EVERY PORT**, which is why
  `gen_preset_blocks.py` uses **ELK** (vendored elkjs + node) since
  2026-08-12. `tests/test_gen_preset_blocks.py` asserts the invariant the
  whole move exists for: 0 of 609 presets have an edge across a box.
- **ELK IGNORES AN OPTION ID IT DOES NOT KNOW *AND* AN UNPARSEABLE VALUE ON
  ONE IT DOES, SILENTLY** — `splines=ortho` again with the sign flipped.
  `test_every_elk_option_we_set_changes_the_geometry` drives every key twice
  and demands the geometry move; compare GEOMETRY ONLY, labels included.
- **ELK ANSWERS IN RELATIVE COORDINATES, AND THE EDGE'S FRAME IS NOT THE
  NODE'S.** Get it wrong and an overlap checker passes on everything, which
  is worse than failing — `test_the_overlap_checker_can_actually_fail` lays
  a box over a routed edge and demands a complaint.
- **UNDER `INCLUDE_CHILDREN`, EVERY HIERARCHICAL CHILD MUST USE THE SAME
  CROSSING-MINIMISATION PROCESSOR AS THE ROOT.** Changing the root's alone
  throws `UnsupportedGraphException` — and it is the only case found where
  ELK complains about anything at all.
- **NOTHING MEASURES THE TEXT ANY MORE** — ELK takes a width and a height,
  so a box measured too small spills its text over the wires while the
  overlap invariant still passes. `blocks_draw.text_width()` is the ONLY
  measurer and `Box.svg()` the ONLY drawer; the `<svg>` pins its own
  `font-family`.
- **THE HEADER IS READ, NEVER SHIPPED.** `HakenMidi.h` is obtained per
  install and `gen_haken_header.py` derives ONE gitignored data file from
  it; `pyproject.toml` names no such package-data and `test_packaging.py`
  ASSERTS the wheel lacks it rather than believing that. `deploy.sh`
  stages it into the tree before the rsync and excludes `ref/`. Two 10.52
  copies exist and are NOT byte-identical: the pin is on the CANONICAL
  text, and the raw hash is provenance.
- **THE HEADER'S WORDING NEVER ENTERS THE TREE, AND THE GATE READS THE
  JSON, NOT A LIST.** `test_no_header_wording_is_in_the_tree` normalises
  every comment of the loaded header and searches every tracked file;
  24 characters is where ordinary English stops colliding. A document that
  needs the header's line says `--show`; it never quotes.

## Testing

**Evidence: `docs/TRAPS_TESTING.md`** — every headline below is a heading there, in this order, with what was measured and what it does not cover.

- **`settle()` pumps events but does not advance the WALL CLOCK**, nor run
  Qt's POLISH phase. `run_for()` sleeps.
- **The tag chips escaped the press sweep for their whole existence.** A sweep
  walks for ENABLED handlers. Ask what the fixture leaves invisible.
- **A press sweep must restore the PAGE between presses, not just the
  modals.** The header is `visible: !browsing`.
- **A PAGE-SWAPPING CONTROL INSIDE A SCOPED PRESS SWEEP STARVES THE REST OF
  IT, not just itself.** The MODULES toggle swaps `detailPointsBand`'s whole
  content for a subtree a TENTH its size, and the sweep keeps "succeeding"
  every round while spending its 250-round budget on the wrong page. Restore
  it FIRST, same as the picker and the pending tap already are.
- **A test that presses real things changes real state.** Restore between
  presses, and assert how many targets were *actually* reached.
- **Prefer a sweep to a list.** `test_press.py` walks the tree, so a new inert
  control fails it with no case to remember.
- **Fixtures must set `deviceSeen`.** A False one tests a dead panel;
  `conftest.build_surface()` does it.
- **AN EMPTY LIBRARY IS A DEAD BROWSER, and every sweep passes over it in
  silence.** `tests/surface.py` seeds it. Read `wiring.adopt()` beside the
  fixture.
- **EVERY FIXTURE DIVERGENCE FROM WHAT THE WIRING DOES ARRIVES AS A LAYOUT
  FAULT.** Read `wiring.adopt()` beside `build_v2()` for the next one.
- **A GITIGNORED DATABASE IS AN EMPTY ONE IN A WORKTREE.** Never point
  `OSMOSE_DB_URL` at the real file from a script.
- **A two-preset fixture cannot test anything about scrolling.**
  `test_filters.browsing_a_library` seeds enough to overflow.
- **pyflakes cannot see uses inside `QTest` call chains.** Pruning "unused"
  imports on its word broke 30 tests.
- **`render_ui.py` renders at rotation 0 and rasterises with QPainter.** Only
  the SAVERS have been checked on the panel.
- **A SCRIPT MUST IMPORT `QQuickWindow` ITSELF, or it measures nothing.**
  Every lookup answers None; never reproduces under pytest.
- **AN APPLICATION-WIDE EVENT FILTER IS A GLOBAL COST THAT OUTLIVES ITS
  OWNER.** `Shell.close_policies()` is the explicit lifetime.
- **"THE PICTURE CHANGED" CAN BE TRUE FOR A DETAIL AND FALSE FOR THE POINT.**
  Prefer a currency only the subject uses — `tests/test_offscale.py`.
- **A GENERATOR'S `--check` IS ONLY A PROOF IF SOMETHING RUNS IT.** `grep -rn`
  a deleted path: `test_press.py` was named as the gate by five files while
  not existing.
- **`freeze_animations` ZEROES DURATIONS AND CANNOT REACH A `Timer`**, nor a
  local `duration`: gate both on `Theme.easeExternal > 0`.
- **`ruff check ... | tail -1` REPORTS SUCCESS FOR A FAILING RUN.** Read the
  EXIT CODE; the last line is the fix hint, not the verdict.
- **A TEST THAT SKIPS ITSELF IS THE SAME OBJECT AS A TEST THAT DOES NOT
  EXIST** — read the count, `3 skipped` is not `3 passed`.
- **A PIECE IS A STATE OF ONE `Loader`, AND FIVE OF THE SIX HAD NEVER BEEN ON
  SCREEN IN THE SUITE.** Put each piece up; compare a surface with ITSELF
  0.35 s later.
- **THE DWELL HAS A FLOOR, AND UNDER IT THE PANEL GOES BLACK AND STAYS
  BLACK.** A `dwell` shorter than one fade leg restarts the animation,
  silently.
- **A `Behavior`-shaped exponential decay where you expect a linear ramp means
  something is RESTARTING the animation**, not that the animation is slow.
- **AN EMPTY PARAMETRIZE DELETES ITS TEST AND PYTEST CALLS IT A SKIP.**
  `empty_parameter_set_mark = "fail_at_collect"` makes it a collection ERROR.
- **TWO `QColor`s OF THE SAME RGB DO NOT COMPARE EQUAL ACROSS QML PROPERTY
  KINDS.** A `Text.color` against a held `readonly property color` of the same
  `#rrggbb` fails `==` on the SPEC, and reads as a colour bug in a binding
  that is correct. Compare `.name()` when the two sides are different kinds.
- **A SIBLING GUARD CAN HIDE A SUBJECT AS COMPLETELY AS A FIXTURE CAN.** Ask
  which line returns first, and where the fixture STARTS.
- **`id()` IS NOT AN IDENTITY UNLESS THE WRAPPER IS HELD, AND IT TURNED THREE
  SWEEPS INTO LOOPS.** Hold the wrappers (`kept.append(item)`); floor on
  distinct TARGETS, not presses.
- **`QTest.mousePress` AT A NEW POSITION SENDS A MOUSEMOVE FIRST**, so the
  swallow gets the blame. Drive a waking gesture with `QTest.touchEvent`.
- **A SWEEP OVER A `Flickable` MUST FLICK, and SO DOES A CELL BELOW THE
  FOLD.** A row past the viewport files as INERT; `_into_view` scrolls first.
- **THE SUITE'S WALL TIME IS ONE FILE, so consolidating anywhere else buys
  nothing.** `--dist loadfile`, and a lone green is LESS trustworthy than a
  suite green.
- **THE FIXTURE'S SIXTH AND SEVENTH INVISIBLE SUBJECTS** were the patch BADGE
  and a VALUE; seeding was not enough.
- **A PROBE'S PORT ANNOUNCEMENT MUST *LEAD* WITH THE WORD `port`, and a
  sentence containing it does not.** `tests/test_probe_ports.py` also wants
  BOTH wires opened.
- **A `close()` THAT ONLY SCHEDULES A DELETE, IN A HARNESS WITH NO EVENT
  LOOP, DELETES NOTHING.** `deleteLater()` posts a DeferredDelete that a
  plain `processEvents()` from loop level zero never delivers, and a root
  window has no parent to cascade from. `tests/surface.py`'s `close()`
  closes both windows, schedules them, and delivers with
  `sendPostedEvents(None, QEvent.DeferredDelete)` — measured 2026-09-28
  after 338 leaked windows, 7.6 GB and five CI runs that swapped to death.
- **THE SUITE'S PINNED FACES WERE NAMED, NOT SHIPPED, so a width test
  measured a different font on every machine.** The dev Mac has no DejaVu
  and resolved every one to Apple's system face; the CI runner had the
  real thing. `tests/fonts/` bundles the three and `app()` loads them;
  `faceNarrow` is DejaVu Serif because "DejaVu Sans Condensed" is a family
  only where fontconfig says so.
- **A RENAMED QML FILE LIVES ON IN A STALE `build/lib`, and the wheel test
  reads both.** `test_packaging.py` then reports a file "in the wheel but not
  on disk". `rm -rf build`; it is a cache, not a packaging bug.
- **TWO `QTest.mouseClick`s ARE NEVER A DOUBLE TAP.** QTest moves its own
  clock past the double-click interval after every click. Use
  `QTest.mouseDClick`.

---

## Status

**One package, one surface, one suite, one database.** v1 was deleted
2026-08-02. The app is the whole X session on the Pi — autostarts across
reboots, re-execs itself on deploy, sends MIDI and seeds itself from the
device on connect. Firmware **10.52**, hardware Osmose. **609 presets**
across banks 30–34 (31 slots known empty), every one carrying its own
config dump, so a recall paints the right knobs at the moment of the tap.

**Eight tabs on the main strip**: PRESETS, FX, EQ, Output, Assign, Playing,
Tempo (id `arp`, labelled TEMPO since 2026-09-26), MATRIX (id `points`). Seq is commented out of `osmose.yaml`'s `pages:`
list on the owner's own call — deliberately reversible, and the looper backend
underneath it is untouched (see below).

**SYSTEM** — internally `InfoView` — is one full-screen destination reached
from the header's own button, a FAULT flash, or the REMOTE badge, never from
the OSMOSE wordmark. Three tabs: DIAGNOSTICS (session provenance plus the
LOG/WIRE pane described in Commands above), PRESET, and DEVICE (status, port,
screensaver picker, RE-READ/SCAN).

**THE LOADED PRESET'S FAVOURITE HAS A STAR ON THE PANEL ITSELF** (`panelStar`,
2026-09-26, the owner's placement): 87x40 directly under SYSTEM, ☆ in the
faint ink or ★ in coral, offered only while the slot is known, and a tap is
`Library.toggleFavourite` on the loaded address. The third place the flag is
offered and the only one on the resting surface — the browser's cell and
SYSTEM's PRESET tab both need a screen change. Favourites are OURS; the
protocol has no such concept (`docs/WHAT_IS_ADJUSTABLE.md` item 8).

**SAVED SETTINGS** (2026-11-23, unverified on the instrument): a named copy of
what you did to a preset — knobs, patch points, CONFIG ids and the formula
fields written this session — kept in OUR database (`preset_settings`, migration
0009) and never on the instrument, which has no delete. SAVE is the `+` beside
the star; a setting is a cell in the browser straight after its preset, and a
tap recalls the preset and then writes only what differs
(`osmose/core/setting_apply.py`: through the doors a finger uses, never a send
path of its own, starting on the recall's own configuration dump and aborting on
anything else). Params carry a `scope` — `instrument` ones (`headphone_level`,
`line_level`, the preserve flags) are never captured. `docs/THEORY_OF_OPERATION.md`
§ Saved settings is the account; `TODO.md` holds what is not yet checked.

**WI-FI FROM THE PANEL** (2026-11-23, unverified on the Pi): SYSTEM → DEVICE
shows the network and `WI-FI…` joins, reconnects, re-passwords and forgets —
through `nmcli` on one worker thread (`osmose/core/wifi.py`), the key on stdin
and never in argv, a failed join UNDONE and the previous network restored (the
owner's rule), every change `sync`ed to the card before it is reported. The
keyboard gained SHIFT and a `123` page, `TextEntryEditor` serves names and
passwords, and a plugged-in USB keyboard types into whichever keyboard is up
(`osmose/qt/keyinput.py`). `--fake-wifi` is the bench and the suite.
`docs/THEORY_OF_OPERATION.md` § 8 is the account; `TODO.md` holds the Pi checks.

**MATRIX is its own top-level `Window`, not a tab-embedded page**
(`MatrixWindow.qml`, shown/hidden by `MatrixWindowRouter`, because `session.sh`
runs no window manager of its own). Its × is context-sensitive: with an overlay
up (the value picker, help, arm, stash, a formula's detail) it cancels just
that overlay; only from plain GRID does it close the window. Reopening never
resumes on an overlay. A nav band offers three direct-landing modes:

- **GRID** — the patch point grid. A long-press on a formula swatch inside the
  value picker peeks its read-only face without committing the swatch; a
  completed sideways drag scrolls the window. "?" chips aim the existing HELP
  view at a topic rather than opening a popover.
- **CONFIG** — 72 stream-20 config ids, read and englishified (oscillator
  filter names sourced from the vendor's own Max editor, not just the header).
  24 of them are editable and **the write gate is open**
  (`config_fields.CONFIG_WRITES_VERIFIED = True`, after
  `probe_config_params.py` ran clean on real hardware).
- **FORMULAS** — all 44 formulas (A..V, A′..V′) browsable and genuinely
  writable, the only embedding of the formula face that is; the grid stays
  read-only. Two chip-bank rail, three paginated detail pages
  (SHAPE/AXES/MACROS). Tapping a field opens a full-panel editor with a macro
  picker (NONE/KNOB 1-6/INTERNAL 7-90 — **46 and 88 excluded**, their CC pair
  MSB collides with CC 117, the DSP ping) and a `KnobDial` for `w_height`.

**MODULES — a gated 2D prototype of the matrix, and its v3 masonry-rack
rework — was removed deliberately**: the owner is redesigning it from scratch
separately, not reverting working code. Its three design docs went with it and
are recorded, not lost — `git log --diff-filter=D --name-only -- <path>`.

**THE VOICES ARE DRAWN THREE WAYS**, all off one model and one axis
(`Voices` — a local copy of either is how the drawings drift): the KEYS lane
on the arp page (bars on a ruler, `VoiceLane.qml`), the UNDERLAY behind
every page (columns of light, under the glass tiles, `VoiceUnderlay.qml`),
and — added 2026-09-18 — the NOTE NAMES (`VoiceNotes.qml`), one line of type
bottom-anchored to the macro bay's own bottom edge with the x left free to
the pitch axis, the owner's own alignment. It is the only one of the three
painted **over** the bays: the underlay is the shell's first child so the
tiles glass it to 45%, which is right for light and a smudge for words. The
TEXT is the key struck and the X is the continuous pitch, so a bend moves
the word without renaming it; the sharp is raised and smaller
(`Theme.noteMarkup`, `Text.RichText` — `StyledText` silently drops `<sup>`),
in `Theme.faceNarrow` at `Theme.sizeNote`.

**THE AXIS IS C0..C8, FIXED, AND IT IS AN AXIS OF KEYS** (2026-12-01). The
Haken port reports the key PLUS the preset's own transposition (stream-20
`idMiddleC` less `nnMiddleC`; -24..+24 in the factory library, measured exact
on five presets). `state.matrix_facets` states it as `transpose` and
`Keyboard.transpose` takes it off, so a voice's `note` is the KEY pressed —
which is also what lets the play port's velocity find a transposed note. Only
the octave buttons move a note along the axis. The transposition is shown as a
badge (`−1 OCT`, `+4 ST`) in two places, both kept by the owner — beside the
preset name (`presetTranspose`, always on) and at the note line's end
(`voiceTranspose`, fading in and out with the names). `Theme.voiceHue` has nine entries (`Voices.OCTAVES`;
`test_design` holds the count). At ~13px a semitone, colliding NOTE NAMES
stagger: the `tier` role drops a name within `Voices.LABEL_GAP` of its
neighbour one line BELOW the bay, because a raised line covered the knobs'
tick dashes. `Theme.noteName` is the one note table (middle C is C4).
**`Voice.pitch` measures the bend FROM THE STRIKE**: 'distortion guitar' sends
a full-down member bend ahead of each channel's first note and never
re-centres it. The keyboard-visualisation design doc's fourth through eighth
addenda hold the reasoning.

**THE LOOPER** (`osmose/core/looper.py`) records a take off the wire,
strips CC 117/114, and plays any number back at once through one shared
`ChannelPool`. RAM only, no clock, no decoded event model. Its own tab is
currently unreachable (Seq, above); whether it stays as a feature at all is
still the owner's open question, not a gap in the build.

**Eight screensaver pieces**, cycled randomly, last three remembered. The two
Qt Quick 3D pieces, `molecule` and `chain`, were removed 2026-09-25 on the
owner's call, and the byte-grid `spectrogram` 2026-12-01; git history has
both. **Three pieces are drawn from the LOADED PATCH and the most recent
NOTES** (2026-12-01): `horizon` (the patch as a neon landscape, notes as
pillars of light), `reactor` (a turning console, notes as a polar roll) and
`constellation` (a star map, notes as light through the patch's own wiring).
`NoteEcho` (`qt/models/note_echo.py`) is their one stream of strikes: **LIVE
while a HAND-STARTED saver is up — which playing no longer wakes; a touch or
a key still does** — and a looping ECHO of the last phrase otherwise, one
rolling memory across presets. Playing enters a patch at its TOUCHED points
(an axis or formula value; rows are signal sources, not the performance), and
a point's `value` is a CODE, so `Matrix.points` carries `magnitude` and
`touched`. `render_ui.py --saver N --echo 'C3,E4,G4'` strikes a phrase into a
piece for a still. `docs/superpowers/specs/2026-12-01-patch-savers-design.md`
is the design.

**THE DISPLAY AND THREE VISUALIZERS ARE A LOOP OF FOUR SCREENS**, a sideways
swipe apart (2026-12-03): `ViewState.screen`, 0 the display, then `VISUALIZERS`
— horizon, reactor, constellation. A tap on one goes back to the display.
`SwipeZone.qml` sits BENEATH every control, so a drag that starts on a knob,
scale or tempo stays that control's own (sideways on a knob is its gain rail).
A visualizer is a hand-started saver to `qt/idle.py`, which lets its touches
through instead of waking; it stays on its piece with no dwell, and `screen > 0`
counts as `modal`. `tests/test_screens.py` drives it with real touches.

**THE PI'S LAYOUT: `~/osmose` is the app, `~/osmose-data` is the
database.** One database, `~/osmose-data/preset_database_v2.db`, holding
the full 640-slot capture with raw messages; the running process holds it
open (`ls -l /proc/$(pgrep -f osmose.qt.app)/fd` is how to check).
**The rollback is a checkout, not an environment variable:**

```
git checkout v1-final && OSMOSE_HOST=synthpi.local scripts/deploy.sh --install
```

...and v1 needs its own untouched database (`~/osmose/preset_database.db`
on the Pi, left at Alembic revision 0004, `preset_database.json` in the
private osmose-data repository — it was in this one until 2026-09-28) — the
two versions cannot share a file, since v2 migrates whatever it opens to
revision 0009. Do not delete the `v1-final` tag.

**Open and blocked, right now:**

- **`HakenMidi.h`'s license is unresolved.** The header carries a bare
  copyright notice with no grant; this project's own prior claim that it
  was "MIT, via pachde-CHEM" was wrong and corrected 2026-08-10 (see
  `docs/OSMOSE_MIDI_PROTOCOL.md` § Licensing of `HakenMidi.h`). **Since
  2026-09-29 neither the header nor its wording is in the tree**: it is
  obtained per install (`INSTALL.md` § 1a), `scripts/gen_haken_header.py`
  derives a gitignored data file, `osmose/wire/haken_header.py` reads it at
  start — refusing with the instructions and exit 3 without it — and
  `tests/test_haken_header.py` fails if a line of the header's text
  reappears. What the tree commits is the header's identifiers and numbers,
  as protocol facts. **Whether that suffices for a public or open-source
  release is still Haken Audio's or an IP lawyer's call** — the explicit
  long-term goal of this project.

  **THE PUBLICATION TREE EXISTS AND IS STILL PRIVATE, 2026-09-28.** This
  `main` is a single-commit orphan (v3.0.0) with no vendor data in it or
  behind it, pushed to `rhooper/synthpi-osmose` — set PRIVATE until the
  owner flips it, against exactly the rule above. The full history lives on
  as `private-main` in `rhooper/synthpi-osmose-private` (tag
  `archive/full-history-2026-09-28`), and the Osmose-specific data in the
  private `osmose-data` repository beside this checkout. `NOTICE` and
  `docs/OSMOSE_MIDI_PROTOCOL.md` § Licensing state the header's status
  honestly either way; the flip is `gh repo edit --visibility public`, and
  it is the owner's.

  **This is NOT the same question as the vendored elkjs**, and the two must
  not be conflated when the release question is next asked. `scripts/
  vendor/elk.bundled.js` is `EPL-2.0 OR GPL-3.0-or-later` — a real dual
  grant, taken on the EPL arm, satisfied by shipping the file unmodified
  with its licence text and provenance, reaching nothing else in this tree.
  That one is RESOLVED; `scripts/vendor/README.md` is the record, and
  a sha256 test enforces "unmodified", which is what keeps EPL's
  source-availability clause off this project.
- **The full formula scan has not been run** against the real library
  (`scripts/scan_formulas.py`, built and tested, ~2.5h) — so
  `Preset.formulas` is still empty everywhere and
  `preset_capture.load_dump`'s reconstruct-from-archive path has never had
  data. It is not dead code: it is the shape the picture takes the day that
  scan runs, and `tests/test_preset_capture.py` builds an entry by hand to
  keep it honest until then. Note the raw captures answer the same questions
  better — every one of the 609 archive entries now carries one.
- **The looper has never run against real hardware**
  (`probe_looper.py record --yes` is the real thing); its future as a
  feature is still open.

**Where to look next:**

| | |
|---|---|
| `TODO.md` | where things stand, what is open, what is blocked on the owner |
| `RELEASES.md` | the full day-by-day account of how this was built — what was measured, what was rejected, and why — organised by tag where tags exist and by date otherwise |
| `docs/` | the reasoning — see the table at the top of this file |
