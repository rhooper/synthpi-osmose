# TODO

Rewritten repeatedly since 2026-07-30. Every item here is resumable cold:
what it is, its status, why it matters, where to start. **This file holds
what is open, and nothing else** — `CLAUDE.md` § Conventions has the rule;
`git log` and `RELEASES.md` are where completed work lives.

**Read `CLAUDE.md` first** for the trap list, then `docs/UI_DESIGN.md` and
`docs/THEORY_OF_OPERATION.md` for the reasoning.

**Two 2026-08-03 audits left open**: the "CC 117 disables local control"
provenance is unsourced, and the Stage B pixel figures (0px, 590, 425,
12.32%) are unfalsifiable now the `--compare` gate is gone — quote as
history only.

---

## Publication — 2026-09-28, waiting on the owner

The tree was prepared for publication and pushed as a fresh single-commit
history to `rhooper/synthpi-osmose`, **still private**. Open:

- **PARKED — the owner's call, 2026-09-28: "leave it private for now."**
  `CLAUDE.md` § Status names the gate: Haken Audio's permission or an IP
  opinion on `HakenMidi.h`. Since 2026-09-29 neither the header nor its
  wording is in the tree (obtained per install, derived by
  `scripts/gen_haken_header.py`, gated by `tests/test_haken_header.py`);
  what remains is the use of its identifiers and numbers as protocol facts.
  When that changes, the flip is `gh repo edit --visibility public` on
  `rhooper/synthpi-osmose` and nothing else; the tree is already in its
  public shape.
- **Reaching the Pi's control port from the dev Mac.** Python sockets get
  `No route to host` to `10.19.69.138:5510` at once, while `nc -z -G 5` and
  `ssh -o ConnectTimeout=10` connect — the same Mac oddity `CLAUDE.md`
  records for ssh and ping. The listener is verified ON THE PI (`ss -ltnp`,
  the banner); `osmosectl --host` from this Mac does not work until that is
  understood. The Pi's own venv has no `click`, so `osmosectl.py` cannot run
  there either (`nc -U -i 2 /run/osmose/osmose.ctl` can).
- **Tests that read the preset archive skip without `../osmose-data`** — 18
  by name, in `tests/test_gen_preset_blocks.py` and
  `tests/test_preset_capture.py`. A generated deep capture with 22 formulas
  and ~85 cords would let them run everywhere; not built.

---

## Saved settings — open

How they work is `docs/THEORY_OF_OPERATION.md` § Saved settings; everything
below is what the suite and the Mac's renders could not answer.

- **On-instrument verification, owner present.** Nothing here has touched the
  Osmose. The check is `docs/superpowers/plans/2026-11-23-preset-settings.md`
  § On-instrument check: deploy; tweak a macro, one FX knob, one matrix cell,
  one CONFIG id and one formula field; save "test"; load another preset; tap
  "test"; and with `osmosectl wire tail 60 -f` confirm nothing goes out before
  the configuration dump, only the differences go out after it, and the
  formula's `ccFormSel` read precedes its poke. Then by ear, and recall the
  plain preset to confirm the factory sound returns.
- **Pi font check.** The split ★|+ row (two 41 px targets), the setting
  note on the credit's line, the setting cell's `↳ <preset>` line and the two
  modals were rendered on the Mac only (`render_ui.py --settings`,
  `--save-setting`; the face is per machine). `measure_panel.py` still says
  190 of 190 with 0 spare, so a face 35% wider has nowhere to go.
- **Wi-Fi from the panel is unverified on the Pi** (built 2026-11-23 against
  `FakeNmcli`). To check, owner present or over ssh, with a phone hotspot to
  spare: (1) `nmcli --ask --wait 30 device wifi connect SSID` takes the key on
  a pipe and SAVES it — reboot and see it rejoin; (2) the polkit rule lets the
  session change networks without a prompt; (3) `ps -ef | grep nmcli` during a
  join shows no key; (4) whether real `device wifi connect` makes a NEW
  profile beside an existing same-SSID one (the service handles either, and
  CHANGE PASSWORD relies on it); (5) `nmcli -t -g 802-11-wireless.ssid`
  escapes `:` the way `-f` output does (`split_terse` assumes so); (6) a wrong
  key reports "wrong password; reconnected to …" and leaves no profile behind.
  **If (4) shows reuse, also check (7):** does a WRONG key typed into CHANGE
  PASSWORD get saved into the reused profile on failure? The undo deletes only
  profiles the attempt CREATED, so it cannot restore an overwritten key —
  which would break the owner's "a typo never leaves a bad key saved" rule.
- **A USB keyboard on the Pi**: the session runs no window manager, so check
  that keys reach the window at all; if not, `requestActivate()` on the shell
  window is the fix in scope.
- **Pi renders of the Wi-Fi view and the keyboard's pages**
  (`render_ui.py --wifi`, `--wifi-password`, `--keyboard-symbols`) — Mac only
  so far; the faces are per machine.
- **`scripts/backup_pi.sh` does not save Wi-Fi on Trixie**: it copies
  `wpa_supplicant.conf`, but the networks live in `/etc/netplan` — which is
  exactly what the 2026-11-23 power cut emptied with nothing to restore from.
- **PRE-EXISTING, found during this work, not caused by it: a recall issued
  while the idle poll is mid-dump of the SAME preset loses its real answer.**
  The leftover dump names the awaited preset, so `Conversation.admit` takes it
  as the answer and spends the recall's one-dump rate-limit exemption; the
  real configuration ~1.4 s later lands inside `STORM_WINDOW_S` and is
  discarded (`ignored: ... minimum is 2.00s`). Observed in
  `tests/test_setting_apply.py::test_a_leftover_naming_the_SAME_preset_does_not_start_it`,
  not on hardware, and read against `osmose/core/conversation.py` `admit`. A
  setting's applier aborts safely on its backstop with nothing sent; a plain
  recall in the same window is not corrected either. Start there if a setting
  of the loaded preset "does nothing" after a tap.

---

## Where things stand

Deployed, autostarting across reboots, in daily use — the app is the whole X
session; `session.sh`'s `while true` restarts it on deploy.

| | |
|---|---|
| version | `git describe`, no file to edit; `scripts/version.py bump patch\|minor\|major`. `RELEASES.md` says what each tag holds |
| Pi | Raspberry Pi OS Lite 64-bit (Trixie), arm64, 4 GB, Python 3.14.3, PySide6/Qt 6.11.1 |
| app | `~/osmose` — rsync target of `scripts/deploy.sh` |
| database | `~/osmose-data/preset_database_v2.db`, the only one — full 640-slot capture, raw messages |
| tests | 3,100+, `QT_QPA_PLATFORM=offscreen pytest tests/ -q`, no hardware |
| library | 609 presets, banks 30–34; 31 slots known empty; all cached |
| pages | FX, EQ, Output, Assign, Playing, Tempo (id `arp`), Presets (the Seq tab went 2026-08-09; the looper under it stays), plus MATRIX (`points`, its own top-level window since 2026-08-07, reached from the same tab position) and InfoView, labelled SYSTEM (DIAGNOSTICS/PRESET/DEVICE tabs — `PatchDetail.qml` retired into the first two, DEVICE folded in from its own old `DeviceView` destination). CONFIG/FORMULAS live on MATRIX's own nav band, not SYSTEM. Voice merged into Playing 2026-08-06 |
| instrument | firmware 10.52, hardware Osmose, `usb haken mode` = 2/3 note & matrix |

`session.sh` points `OSMOSE_DB_URL` at the database (`ls -l
/proc/$(pgrep -f osmose.qt.app)/fd` confirms which is open).

Idle: dims after 3 min, screensaves after 10 (5 if the instrument is
missing). PLAYING counts as activity. `--no-saver`/`--cursor` disable both.
Six screensaver pieces (the two 3D ones went 2026-09-25), 120s each, random with the last 3 remembered.

Backups from the reimage are at `../pi-backup-20260729-132046` (outside the
repo — it holds the wifi PSK). `scripts/backup_pi.sh` takes
everything a reimage destroys, both databases included.

### The rollback

`v1-final` is the tag before v1 was deleted — the only way back:

```
git checkout v1-final && OSMOSE_HOST=synthpi.local scripts/deploy.sh --install
```

v1 needs its own database: `~/osmose/preset_database.db`, left untouched at
Alembic revision 0004 (v2 migrates whatever it opens to 0007; the two
versions cannot share a file). `preset_database.json` — in the private
osmose-data repository since 2026-09-28 — is its counterpart. Do not delete
the tag.

A deploy that changes `session.sh`'s arguments cannot be picked up by
`--reload` (the app re-execs itself under the old argv) — follow it with
`ssh synthpi.local 'sudo systemctl restart lightdm'`.

## OPEN — where to pick up

### The Focusrite is an 8i6, not a 2i4 — and the Osmose is wired to inputs 3/4, not 1/2

Measured 2026-08-13: `sd.query_devices()` reports "Scarlett 8i6 USB" (10
in, 6 out) — every reference to "2i4" earlier in this project's own
history was wrong, or the interface was swapped without anyone noticing
the model name. More importantly: **the Osmose's actual output is wired
to input channels 3/4**, and a plain `channels=2` open (what every
capture script used all of tonight, before this fix) silently reads
channels 1/2 instead — verified directly: the identical `channels=2`
call that worked minutes earlier read -81dBFS (noise floor) on a note
that read -36/-35dBFS on channels 3/4 of a full 10-channel open. The
cable was almost certainly moved during tonight's own hardware
troubleshooting (USB port moves, reboots) without it being narrated.
**This does NOT mean the whole 607-preset corpus is wrong** — those were
captured earlier, before the cable moved, and channels 1/2 were correct
then. `scripts/audio_input.py` is now the shared module every
capture script imports for input-channel selection (`--input-channels`,
default `3,4`) — check it's still right before trusting any FUTURE
capture without re-verifying (a 10-channel open + note-on is a 5-second
check, see the module's own diagnostic pattern).

**Also found and applied**: `postgain` (CC 18, `params/osmose.yaml`'s
"Output stage", default 64) was left at each preset's own saved value
all sweep — peaks around -30 to -40dBFS. Swept 64→127 on a quiet preset
and the loudest preset measured in this corpus (31:95 hyoshigi): both
converge to a safe, consistent ~-20.7dBFS with zero clipping — the
output stage's own compressor evidently limits it there. `audio_input.py`'s
`boost_output()` sends CC18=127 after every recall now. **Not yet applied
retroactively to the 607-preset corpus** — those were all captured at the
old default gain; worth knowing if the corpus reads quiet.

**Real capability confirmed**: sent 3 excerpts of a genuine MPE recording
(off a Haken ContinuuMini) on their ORIGINAL member channels (3-12, not
remapped to channel 1) via `scripts/capture_mpe_excerpts.py` —
all three produced clean audible output (-18 to -19.5dBFS, no clipping).
This project's own established finding was that a plain channel-1
note-on gets echoed as a full MPE gesture; this confirms the engine ALSO
accepts genuine pre-formed multi-channel MPE input directly, which had
not been tested before tonight.

### Audio-capture sweep — 607 of 609 presets captured, 2 accepted as permanently silent

Design: `docs/superpowers/specs/2026-08-12-audio-capture-probe-design.md`.
A press-stimulus FLAC capture (96kHz stereo, tiered release timing off
each preset's own `RECI_TYPE`) ran against the full library on real
hardware — recovered from a mid-run Pi undervoltage (PSU since swapped,
`vcgencmd get_throttled` clean) and a subtler ALSA-xrun near-silent-capture
bug (peak-threshold retry). `scripts/capture_pressure_recovery.py`
recovered 3 more via sustained channel pressure (velocity 127 is already
the MIDI ceiling, so pressure is the real "hit it harder"): `34:28` dubby
reeds, `34:48` mafrila, `34:54` onereed tenor.

**The final 4 needed MOTION, not magnitude** — every static stimulus
(max velocity, max held pressure, long holds, repeated taps) failed on
all 4, but the owner reported `33:25` scratching fdn worked when played
from the real keybed. Root cause: `Link` (`scripts/capture_raw.py`)
registers no rtmidi callback, so nothing drains inbound MIDI during a
send loop — and the Haken port echoes a FULL MPE gesture back per note
(`osmose/wire/ports.py`: "a plain channel-1 note-on sent there sounds,
and is echoed back as a full MPE gesture on a member channel the engine
allocates"). Every earlier static-hold attempt was silently starved of
that echo traffic. `scripts/capture_scratch_motion.py` (oscillating
CC74/pitch-bend, draining input every loop iteration) recovered `33:25`;
`scripts/capture_varied_pressure.py` (oscillating channel
pressure, same drain fix) recovered `34:62` saxman. **`31:15` empty and
`33:88` testbench are accepted as genuinely silent by design** (owner's
own call, matching their names) — not pursued further.

**Open question, not yet acted on:** a 10-preset spot check
(`scripts/capture_motion_spotcheck.py`) found the motion stimulus
comes back louder than the original static-press capture on 9 of 10
random presets — mean +8.7dB, up to +11.9dB — suggesting the WHOLE
605-preset corpus may have been captured under a systematically
suboptimal (too quiet) stimulus, not just the 4 outliers. Re-capturing
all 605 with motion would be a multi-hour hardware operation; not started.

**Also found and fixed:** a fixed-sleep pre-roll (0.3–0.5s) is not a
reliable guarantee of silence before triggering a note — measured via
`scripts/capture_playing_types.py`: the first capture after a
genuine preset change showed -39.1dBFS in what should have been silent
pre-roll, while every later same-preset re-trigger showed a clean
-75/-76dBFS. MIDI-level settling (`wait_until_finished`) does not imply
the ACOUSTIC decay is over. Fixed with an active `wait_until_quiet()`
poll (same principle `capture_audio_sweep.py`'s own `AudioTap` already
used — a script that has not been committed; see below) — a regression in tonight's newer one-off scripts, now corrected
there but worth checking before trusting any OTHER one-off capture
script written before this fix landed.

Still open: `capture_audio_sweep.py` itself (the main sweep driver) has
not been committed to the repo — it lives only in a session scratchpad
and on the Pi at `/tmp/capture_audio_sweep.py`. The 607 FLAC files
(`~/osmose-data/audio/`, synced Mac↔Pi, trimmed+RMS-normalized via
`scripts/normalize_audio_captures.py`) exist outside the git repo
entirely — no entry in the preset database or the `presets/` archive (in
the private osmose-data repository since 2026-09-28). Storage/schema was explicitly deferred in the design doc and
still is. `scripts/gen_spectrograms.py` and
`scripts/gen_sparklines.py` (committed) render this corpus into
per-preset spectrogram PNGs and oscilloscope-sparkline GIFs — the latter
wired into the preset picker's hover preview
(`osmose/qt/qml/Osmose/PresetBrowser.qml`).

**Archived 2026-09-28, in git history** — the one-off scripts from the
2026-08-12/13 capture nights, referenced by nothing once their night was
over (`git log --diff-filter=D --name-only -- scripts/<name>.py` finds each):
`capture_capability_suite.py` and `capture_capability_multi.py` (five
synthetic gestures — bend, pressure, glide, poly, mono — against the loaded
preset, and the same across ten), `capture_final_retry.py`,
`capture_scratch_pressure.py` and `capture_scratch_retry.py` (the last stimuli
tried on 33:25 "scratching fdn" and the other never-sounded slots; the
verdict — two accepted as permanently silent — is the heading above),
`trim_pattern_silence.py` (trailing-silence trim for `~/osmose-data/patterns/`,
superseded by `normalize_audio_captures.py`'s measured floor) and
`gen_spectrogram_nav.py` (a local `file://` browsing page for the spectrogram
PNGs, by its own header "not a shareable artifact").

### Looper capture cleaning — (2) BUILT 2026-08-06, (1) still open

Two separate questions were tangled: (1) is the looper staying as a PLAYING
feature — still open, the owner's own uncertainty, not a gap in the build;
(2) the raw capture is independently useful for DEBUGGING regardless —
built, `scripts/clean_loop_capture.py`. (1) is exactly as open as
before.

### Filtered-navigator name bug — PARKED 2026-08-05, by the owner

> "park jumpare — we're going to just accept that the osmose UI has bugs."

Nothing further will be measured; no report goes to Expressive E. Costs
nothing to leave: the fault is on the instrument's own screen, confirmed by
measurement — the MIDI carries the right name, config and patch points
throughout — so no code here needs to defend against it. See item 3b below.
The draft report itself, `docs/OSMOSE_BUG-filtered-navigator-name.md`, was
REMOVED 2026-09-26 on the owner's call — it was never going to be sent, and
`git log --diff-filter=D --name-only -- docs/OSMOSE_BUG-filtered-navigator-name.md`
finds it (last live at 09c67aef) with its reproduction steps and the one
question it left open: the mechanism behind the wrong NAME, distinct from
the confirmed-constant wrong program number, unexplained on purpose.

### The ring has never been read across a crash

No ring dump containing a sysex or clock byte has ever been captured —
after an ordinary session, `kill -USR1 $(pgrep -f "[o]smose.qt.app")` then
`scripts/ring.py read FILE --tail 60`. Watch the conductor line: a
non-zero "N not representable in a track" means realtime actually arrived,
and the ring's span drops from ~14h to ~4.8h. The dump across a CRASH or
power-on is what this was built for and is the one gap no capture can
reach.

SYSTEM's DIAGNOSTICS/WIRE pane answers a live, different question and is
not a substitute — a crash takes the process and the ring with it.

### Looper/sequencer — the decoded-event sequencer, unstarted

Record/play/stack (design: `docs/superpowers/specs/archive/2026-08-05-looper-
sequencer-design.md`) is built and tested; `RELEASES.md` has the account.

**Still queued, unstarted**: the decoded-event sequencer (an editable MODEL
rather than a byte replay — MPE resists quantisation, since a note's
pressure stream IS its expression and can only be resampled, never
snapped), per-playback channel allocation once takes become editable, and
a timeline UI (the surface has no spare room — needs a tab-strip rethink
first). Scoped as the largest single item on this list; wants its own spec
before code.

### QUEUED — advanced arpeggiators: autobass chording, and an AI one

Two asks, 2026-08-04, unstarted. Both GENERATE notes — a write, so every
looper write-constraint applies (recall gate, Haken port only, CC 117/114
stripped, members 2–14 with 15/16 ours, channel pressure required alongside
a note-on). The Osmose's own arpeggiator is unreachable (mainboard-only,
needs a menu setting no protocol here touches) — this is OUR arpeggiator.

**Autobass chording**: derive a bass line from held notes
(`osmose/core/keyboard.py` already tracks them). Open questions: what the
bass IS (chord root, dropped lowest note, or a pattern — needs a person
playing against a candidate rule), which channel it competes for (members
2–14 are shared with the player's own hands, and nothing here knows the
Osmose's polyphony ceiling), and whether it gets its own pressure envelope
(a note with none is an incomplete gesture on this instrument, per the
vendor).

**AI arpeggiator, 5 modes (TBD)**: the Pi is the binding constraint — the
app is the whole X session at ~267MB resident with Qt already using
1.2–1.5 cores, the tick is 16ms, a Python↔QML crossing has measured more
expensive than the arithmetic it replaced, there is no ML dependency
anywhere in this tree (`install.sh` resolves PySide6 with
`--only-binary=:all:`, so a native artifact would ABI-pin it), and a note
must land in musical time — a WORST-CASE latency measured on the Pi, not an
average or a Mac number. A tiny Markov model or quantised RNN fits; a
transformer-shaped model does not. Cheapest first step: hand-written rules
per mode, prove the generation path, then ask whether a model improves on
it. The 5 modes are still an open design question for the owner.

### MATRIX SURFACE NOTES — two open, from the panel 2026-08-04

`RELEASES.md` has the account of what shipped. 5 and 6 remain:

**5. Hide empty columns and rows.** Collides with note 4 (built): the
window mark and its whiskers are a contiguous rectangle in the navigator's
own column-NUMBER coordinate, so dropping empty columns would either lie
about what's on screen or turn the mark into an uglier copy of the load
bars. **Resolution: keep the coordinate whole, make navigation cheap
instead** — a window that SNAPS to the nearest loaded column, rather than
hiding any (the whiskers already show how far there is to go). Rows are
the easier half and mostly done — `_rows_to_draw` shows only rows a preset
USES, and ADD SOURCE is the escape hatch for a hidden-but-needed row.
Columns need the same hatch, since nothing outside the grid states a
column's position the way the navigator does for rows.

**6. Antialiasing to help the horizontal-space problem.** `px` is
deliberately an INTEGER scale (a 1px stripe antialiases into a 2px grey
one — the patch badge already lost this argument once) — worth trying on
the NAVIGATOR ("is there anything here"), never on anything that must be
counted. Note 4 already moved this ground: the navigator's bars are now
spaced 30% apart specifically to be COUNTABLE — re-read the ask before
spending contrast on it.

### EXPLORE — a second physical panel, on the same Pi

Asked 2026-08-06: rather than fitting everything on one panel, add a
second Waveshare 7.9" panel to the SAME Pi 4 (not a second Pi, not a
network-proxied companion). `docs/DUAL_PANEL_FEASIBILITY.md` is the
feasibility pass. **Two genuine unknowns**: whether X can tell two
IDENTICAL touch controllers apart (both report the same USB product
string), and what two live Qt Quick scenes cost together — unmeasured.

A first-cut content split is proposed, not decided: PLAY (PRESETS,
Playing, Tempo, Seq, header) facing the player, BUILD (FX, EQ, Output,
Assign, MATRIX, SYSTEM's four tabs) on a workbench panel. Relieves chrome
pressure but resolves neither the header's own four-badge collision nor
the corner-pill/CLEAR layout collision. Nothing bought, built, or designed
for either panel.

### FORMULAS — still open, in order

Read/write/surface are all built; `RELEASES.md` has the account,
2026-08-05 through 2026-08-09.

- X/Y/Z range/transfer-function detail (`idVBegX`/`idTransX`/etc.) is
  **deliberately not decoded** — the bigger of two lifts, left for later.
- `idBlMacForm`'s FORMULA-space meaning is undecoded (the MACRO half, and
  the base it shares with `idSWMacr`, are already settled) — a separate
  measurement, not an extension of the same one.
- The header's chained-id precedence rules (`idSgW`/`idNegW` before
  `idHeightW`, etc.) are untested; F4 deliberately avoided the family.
- `probe_formula.py` stays stricter than the shipped editor on purpose —
  refuses to write into an in-use formula, where the panel warns instead.
  Permanent, not a TODO.
- **The panel's own in-use write has never been run live** — needs a
  person at the instrument, writing the least-impactful candidate (a
  per-axis multiplier) into an in-use formula while watching for adverse
  device behaviour.
- q5's residue: selector 0 echoed 1 with the cursor already parked at 1 —
  "0 means 1" and "0 was ignored" are the same observation until one run
  parks the cursor elsewhere first. Nothing depends on it.

### Queued, not started

- **Whether `osmose/qt/graphics.py`'s OpenGL ES request should stay now that
  nothing instances.** Introduced 2026-08-05 for the two Qt Quick 3D
  screensaver pieces, removed 2026-09-25, and kept because it is the
  configuration the panel has run every day since. Deciding needs the 2D
  pages compared pixel for pixel across GLES and desktop GL on the Pi, which
  nobody has done (`docs/TRAPS_SURFACE.md`, the instanced-`Model` trap).
  `OSMOSE_GL=desktop` is the switch. Not urgent: what runs, runs.
- **Utility sensor-display mode** for SYSTEM/DEVICE — `cc_txUsg_rxDis`
  received is the mode switch, read-only by construction (`router.py`
  refuses 114 outbound).

### From Expressive E's knowledge base — two open

`docs/VENDOR_DOCUMENTATION.md` §6.

- **A contradiction, cheap to settle**: the vendor reserves channels 15/16
  for the Haken Editor with members at 2–14, but this project recorded an
  injected note echoed back on an ALLOCATED channel of 16. Settle by
  re-running `probe_standard_midi.py notes --to haken` across enough voices
  to exhaust the zone — no writes, the echo is the evidence.
- **Thirty banks nobody has looked at**: CC 0 values 0–29 address
  playlists 1–30 (below the 30–34 the scanner walks), reachable by the
  proven mechanism. Deliberately not probed — 30×128 recalls of an
  in-daily-use instrument, each provoking an unasked-for dump, for a
  capability nothing has asked for. Recorded so nobody re-derives it.

---

## THE BACKLOG, ranked

### 3c. Saving a user preset — DESIGNED 2026-08-03, NOTHING SENT

`docs/superpowers/specs/archive/2026-08-03-saving-user-presets-design.md`. The
irreversible half is deliberately not ours to perform yet.

**The constraint**: every destructive thing this project has done had an
undo (a recall discards the edit); saving has none. The vendor's own Preset
Cookbook settles the approach: **the instrument saves it** — our matrix
edits sit in the same current-preset buffer the front panel's
Presets → Save → DUPLICATE captures.

**The probe ladder, cheapest first**: corpus verify → one-message reads →
recall-as-undo → **R3** (baseline dump, one edit, operator presses
DUPLICATE — never SAVE — recall the saved preset and diff) → `ccStore`
itself, gated on the owner and only if R3 fails.

**Raises the stakes**: the front panel offers SAVE, DUPLICATE, EDIT NAME —
**there is no delete.** So every user preset this project ever causes is
PERMANENT (R3 itself costs one; name it disposable). Doesn't block R3, but
raises the stakes on the `user`-boundary migration (needed before the store
records anything — a user preset named after a factory one would otherwise
enrich the factory row). Also connects to the preserve-switch labels
(`RELEASES.md`): whether a front-panel save captures ids 56/57/58 is R3
plus a power cycle plus a control run, unmeasured.

### 3b. Navigator filter makes the reported preset name wrong

**An Osmose firmware fault, not ours.** With a filter set in the preset
navigator, the instrument reports the name AND program number of the FIRST
entry of the filtered list rather than the preset it actually loads and
sounds — undetectable from outside: the dump's matrix, macros and control
text are all correct for the preset that's playing. The reproduction steps
were in `docs/OSMOSE_BUG-filtered-navigator-name.md`, removed 2026-09-26
and in git history (see the parked entry above for the command). **PARKED
2026-08-05** — see that entry above.

### Adjacent MIDI protocol documentation contradictions

Four real contradictions, recorded rather than touched (none is about
standard MIDI sent TO the device):

- `OSMOSE_MIDI_PROTOCOL.md` calls CC 120 "all-notes-off" twice; it's
  all-sound-off (120) vs. all-notes-off (123) — `keyboard.py` has it right.
- `DEFERRED.md` contradicts itself on whether a front-panel preset load
  emits a Program Change — captures say a panel load sends none (our recall
  does).
- `OSMOSE_MIDI_PROTOCOL.md` and `DEFERRED.md` both state the Osmose can
  follow an external clock — a menu claim, unmeasured, in documents that
  tier everything else. The opposite (no realtime message of any kind) IS
  measured.
- CC 123 is sent BY `probe_standard_midi.py` in five places, labelled
  housekeeping, and appears in no document as something we transmit.

### The MIDI ring is unproven against a real crash

The ring ships and is tested off the committed corpus, but no byte of it
has been near a crashing Osmose. Nobody has crashed the instrument since
it was built — the next crash IS the measurement; `kill -USR1
$(pgrep -f osmose.qt.app)` is the manual path meanwhile. Every timing
figure (`scripts/time_ring.py`) is the MAC's, never run over ssh —
check `vcgencmd get_throttled` first.

---

## Older items, numbered separately — from before 2026-08-02

Predate the backlog above, keep their original numbering.

## 1. `idPresPed` / `idPresEnc` — still open

`idPresSurf` (56), the third preserve flag ("surface processing"),
plausibly covers `mono_interval`/`mono_switch` on the Playing page —
unmeasured. Add ids 44/45/46/48 to `probe_preserve.py`'s `WATCHED` and run
`test`; if they move across a recall, it's a third `On Preset Load`
control, three lines of YAML.

## 2. 14-bit macros — still open

Shipped and touch-tested (`RELEASES.md`). Still open: whether the gesture
is discoverable unprompted, and the bipolar-fill question
(`docs/superpowers/specs/archive/2026-08-03-14bit-macro-touch-design.md` §8.6).
Also unaccounted for: NRPN structure on ch2 (CC 98/99/100/101/6) in the
original 2026-07-30 capture — unknown what it reports.

## 3. Use the keyboard stream — still queued

Core decode and the voice lane are built (`RELEASES.md`,
`docs/superpowers/specs/archive/2026-08-03-keyboard-visualisation-design.md`).

**Still queued**: tempo derived from playing rather than tapping
(`Keyboard.notes_since()` is the raw material; needs a person playing
against a candidate onset-to-beat rule); MPE-aware feedback on the macro
row — untouched. **Nothing has been timed on the Pi** —
`scripts/time_keyboard.py` exists; only Mac numbers exist today,
and this project has been wrong by 60x about a Mac number before.

---

## 6. Jump to a patch by number — discarded, kept for one reason

Dropped by the owner 2026-08-03. The one thing worth keeping: the exact
off-by-one this design surfaced (device shows 1..128 against a 0..127
wire) is what later identified the firmware bug in item 3b (`jumpare`
reporting as `pc_0` against a real program of 109). Full original design
reasoning is in git history, not restated here.

---

## Smaller and deferred

- **The filter menu's idle timers** (6000ms reading, 1200ms after a
  choice) are tuned constants on `FilterMenu` — columns changed reaching,
  not reading.
- `docs/DEFERRED.md` holds things deliberately not done (store/name,
  favourites in the protocol, the arpeggiator itself), each with the
  reasoning. Do not re-litigate without reading it.

---

## Verification, whatever you touch

See `CLAUDE.md` § Commands for the current verification loop — kept there
instead of here so it can't go stale in two places.
