# Theory of operation

How the surface works, from a finger on glass to a byte on the wire and back.
The companion to `UI_DESIGN.md`, which covers how it *looks*.

**REVISED 2026-08-03.** The 2026-08-02 documentation audit found this file
had not been touched since before the corrections of 2026-08-02, and CLAUDE.md
points new readers here as *"how it works"* — so five superseded claims and
eight module paths that no longer exist were being taught as current. Each is
corrected IN PLACE with what replaced it, rather than deleted: the reasoning
that produced a wrong answer is worth as much as the answer, and this project
has already been bitten by a correction filed ninety lines away from the claim
it corrects under a different heading.

What changed: the announcement carries a truncated `s_ConText` (it does not
carry "only the name"); `ccTask` has more than four values and one of them
returns the control text in 73 messages; the read loop is half closed; the
analysis slots are 40 spaces and not 128 empties; the keyboard arrives on BOTH
ports; and `midi/`, `device/` and `ui/` became `wire/`, `core/` and `qt/`.

---

## 1. The shape

```
touch → Bridge → osmose/qt/wiring.py → osmose/core/engine.py → osmose/wire/router.py → transport
                      ▲                                      │
                      └────────────── dumps ─────────────────┘
```

**`osmose/wire/` and `osmose/core/` contain no Qt.** They test without a GUI,
and the driver survives a toolkit swap. (They were `midi/` and `device/` in v1;
`tests/test_layering.py` is what enforces the boundary now, and it catches an
import across it on the first run — it caught `osmose/qt/models/matrix.py`
reaching for `osmose.wire.dump` on 2026-08-03.) `osmose/qt/wiring.py` is the only place the two meet: it
owns four timers and nothing else knows they exist.

| timer | rate | job |
|---|---|---|
| flush | 16 ms | drain coalesced parameter changes to the wire |
| scan | 1 Hz | notice the Osmose being plugged in or pulled out |
| idle | 1 Hz | re-read the device once the panel is left alone |
| pulse | 2 ms | MIDI clock, only while the clock runs |

The hotplug scan is a poll because **RtMidi has no hotplug notification of any
kind**. Ports are matched by NAME, never index — indices shift on
re-enumeration — and on Linux both Osmose ports carry the same name, so the ALSA
sub-port index is the only durable discriminator (`osmose/wire/ports.py`).

**Two rules live in `osmose/wire/router.py` rather than at call sites**, because
"remember not to send that" is not a safety mechanism: CC 117 is never
transmitted (it is the DSP ping, and the Osmose silently disables `haken local
control` when it sees one), and channels 15/16 are never *forwarded*.

---

## 2. The parameter map is the source of truth

`osmose/params/osmose.yaml` defines every control: id, page, widget, range,
MIDI address, category, tier. The backend builds its dispatch table from it and
the frontend renders pages from the same schema. **Adding or relabelling a
control is a YAML edit** — no Python, no QML. Keep it that way; it is the main
reason this project is easy to modify.

A control can also declare `alt_label` (rename itself when another parameter
holds a given option), `unused_when` (blank itself when it does nothing) and
`display` (show a real quantity instead of a raw 0–127). Anything the loader
does not understand stays in `Param.extra`, so an unwired field is visible
rather than silently swallowed.

### Three tiers of reachability

- **A** — documented by Expressive E. Reliable.
- **B** — in Haken's header but not published. Probed on hardware; every one
  works. `probe_results.yaml` decides what happens to them: listed and they
  render normally, absent and they are hidden.
- **C** — unreachable, because they are Osmose *mainboard* features rather than
  EaganMatrix ones. The mainboard is a MIDI proxy **in front of** the sound
  engine, which is why sensitivity is out of reach.

Full protocol detail is in `OSMOSE_MIDI_PROTOCOL.md`.

---

## 3. Sending

`Osmose.set()` **coalesces**: a drag reports over a hundred times a second per
finger, and only the newest value of a given parameter matters. Changes are held
per parameter and flushed on `tick()`, so latency costs at most one frame.

**The loop is HALF CLOSED, and this said "open" until 2026-08-03.** Expressive
E: *"There is no full bidirectional synchronisation between Osmose and Haken
Editor."* That is still the shape of it — but a two-message read was found on
2026-07-31 and ships.

**On channel 2 a delta of 64 is a no-op and the device echoes the parameter's
absolute value back on channel 1.** 25 of 25 CC-addressable parameters
answered, every echo matching a full dump taken immediately before, and nothing
was written. So the surface is CLOSED-LOOP on those 25 for two messages instead
of ~605 — `core/engine.py` registers `cc-sweep` and `core/canary.py` re-proves
the convention on every connection, because a firmware that made 64 mean +64
would turn every read into a WRITE.

What has NOT changed is everything a dump alone carries: the name, the macro
labels, the control text, the tags, the ten stream-20 pokes and the matrix. A
read is an economy on values and never a replacement for the dump.

### The recall gate

**Nothing may be transmitted while a preset change is underway.** Paul Dempsey,
who wrote pachde-CHEM against an Osmose: *"It does not tolerate MIDI input while
a preset change is underway at all. Either the preset doesn't change (best case)
or the Osmose goes insane and requires a reboot."*

That is a reboot of the instrument, not a glitch, and this surface makes recall
the primary interaction — the browser is 609 of them. So `osmose/core/engine.py`
gates every outbound message from the moment a recall is sent until the device
reports back, with a 3 s backstop so a dump that never arrives cannot mute the
surface for good. **Changes are held, not dropped.**

---

## 4. Receiving: a dump is a PARTIAL statement

Asking `ccStream`/`configToMidi` returns ~650 messages over ~1.4 s.
`osmose/wire/dump.py` decodes them; `osmose/core/state.py` turns them into UI state.

**A preset change sends two transmissions, not one.** First a ~28-message
*announcement*, then the full config a second or two later.

**THE ANNOUNCEMENT CARRIES A TRUNCATED `s_ConText`, and this paragraph said the
opposite until 2026-08-03.** It read *"carrying only the new name"* and derived
the guard below from *"twenty messages cannot hold `s_ConText`"*. Both are
false, and the second is the sharper error — measured, from the corpus and from
the panel:

```
announcement  (28 msgs, streams [0,1])       'C=CL_PA_FM_LP_SE'
config       (705 msgs, streams [0,1,…,20])  'i=timbre_timbre … A=G.Bonneau'
```

The tags, and neither the six macro labels nor the author. **That is worse than
carrying none**, because it passes every guard written as *"did it tell us the
text?"* — so `substantive = told_text or told_matrix` was true for an
announcement, and once per preset change it armed the storm limiter against the
config behind it. Measured on the panel: announced at 22:09:13, config
discarded at :14, right values at 22:10:15. **Sixty-two seconds.**

The announcements are 27, 28 and 35 messages across the corpus. "~20" is an
approximation rather than a falsehood, but it is the number the error above
turned on, so it is worth knowing it was never twenty.

So **each facet is applied only if the stream carrying it was present**, guarded
on `Dump.streams_seen`. Applying an announcement whole wiped the macro names,
the author, the tags and the mod-slider link — and worse, it set `_applied_at`,
arming the 2 s rate limiter against the real config behind it. That dump was
then *dropped*, not deferred, and the panel waited for the idle poll: thirteen
seconds. The sync log prints `streams [...]` now, so the next fault of this
shape is one line of log.

The rate limiter exists because a device once got stuck and delivered 34 dumps
in 30 seconds; applying one ends in `valuesReset`, which re-animates every
control, so the panel flickered continuously and read as a hardware fault.

### A dump also answers a question asked BEFORE it started

The second half of the same lesson. A dump is not only partial, it is *late*:
it describes the moment it was asked for, not the moment it lands. The idle
poll asks for one every ten seconds, a dump takes ~1.4 s, and browsing the
preset list does not count as touching the panel — so the poll runs while
somebody chooses, and a recall lands inside a dump already on the wire perhaps
one time in seven. Tapping a second preset before the first one's config
arrives does the same thing without any poll at all.

Applied, that dump put the preset you had just *left* back over the database's
prediction, turned `READING DEVICE` off while nothing on screen was current —
the indicator means "this is NOT current yet", so going out early is worse than
never lighting — and armed the 2 s rate limiter, so the config that did answer
the recall was dropped rather than deferred. That last part is the
thirteen-second bug in different clothes.

Two signals separate the answer from the leftovers, and they are trusted
differently because they are worth different amounts:

- **Where it came from is certain.** The collector holds one capture at a time,
  so a collection already open when the recall went out was requested before
  it. Such a dump is *discarded*.
- **What it calls itself is a guess.** `_seed_from_database` looked the slot up
  to fill the panel ahead of the device, so the answer's name is known before it
  arrives — but that prediction is absent for an unscanned slot and wrong for a
  preset renamed since. So a name mismatch is never grounds to throw a dump
  away; it only means the wait is not over. The device still wins.

`_wanted` — the exemption that keeps a dump the user is waiting for out of the
rate limiter — is spent by the dump that *answers*, not by the first dump of any
kind. The announcement used to spend it, which left the config behind it subject
to the 2 s window: two presets tapped a second apart and the second one's config
was dropped.

**And the wait has a wall-clock backstop**, `SYNC_PATIENCE_S`, because the flag
is otherwise only ever cleared by a dump: an instrument unplugged or rebooted
mid-load would leave the panel claiming to be reading for the rest of the
session. Nobody should ever see it fire; it says so in `~/.xsession-errors` when
it does.

**Only a preset load triggers a dump.** Front-panel edits to FX, EQ and so on
are *not* announced — measured by before/after diff — which is why the idle poll
exists, and why it only runs when the panel has been left alone.

---

## 5. The preset database

**Preset names cannot be read in bulk. This is proven, not assumed.**
`sysToMidi` and `userToMidi` both answer on an Osmose with correct begin/end
markers, which is exactly the trap: what they bracket is `s_AnlysName`, one
entry per analysis slot. Measured directly through `ccTask` 50 on 2026-08-02:
**40 slots, every one a single SPACE** — not 128, and not empty. **A BLANK SLOT
IS A SPACE AND NOT AN EMPTY STRING**, so testing a name for truthiness reports
forty named analyses, which is the exact opposite of the finding and the
misreading this correction exists to prevent. The headline — no bulk name read
— is unaffected. Firmware 2.0 moved presets to
the Osmose mainboard. So the only way to learn a name is to **load** the preset
and ask what the device now holds — about two seconds each, and audible.

`osmose/core/scanner.py` walks the banks. It is **Qt-free and non-blocking**: a
deadline machine whose `pump(link, now)` takes the time as an argument. That is
not fussiness — the panel's own scan runs in the UI event loop, where a blocking
two-second read per preset would stop the progress bar painting and Cancel
answering. It also makes a twenty-minute scan testable in microseconds.

**An empty slot does not blank the name.** Selecting one leaves the previous
preset loaded and the device answers with *that*, so the slot looks occupied.
The scanner compares a **fingerprint** of the whole answer — name, control text
and matrix — and an unchanged answer means the recall did nothing. Without this,
one preset was written into 123 slots of a bank that is not addressable at all.

### The store

**SQL via SQLAlchemy**, `sqlite:///preset_database.db`, overridable with
`OSMOSE_DB_URL`. Identity is the **slot**, `UniqueConstraint(bank, program)`. A
NULL `name` means "scanned and holds nothing", which is what stops a resumed
scan retrying every gap; NULL `bank`/`program` means a preset learned from a
dump whose address is unknown.

**Opening the store migrates it** (Alembic, `osmose/store/migrations`). Three states
are handled: nothing there runs every revision; tables but no `alembic_version`
is *stamped* at the baseline so hundreds of slots of audible scanning are never
rebuilt; already at head costs one SELECT. It runs itself because the Pi is an
appliance — a deploy that needed `alembic upgrade head` typed at a shell would
present as a black screen.

**This replaced a single JSON document, and that is why.** Both times the data
was destroyed it was the same shape: a caller held the whole database in memory
and wrote all of it back. Neither is expressible now — there is no
write-everything operation, a scan commits one row per slot, and a store that
cannot be opened refuses writes rather than throwing.

`preset_database.json` is the **export**, and it is what git tracks — in the
private osmose-data repository since 2026-09-28, not in this tree: SQLite is a
good store and a poor diff, and this data has needed reading by eye.

**The database also learns from playing.** Every preset change delivers name,
author, tags and macro labels. Matching is by NAME, because a dump cannot say
where a preset came from — the only `ccBankH` in a real capture is 126, the edit
buffer. The exception is a recall the app itself sent, where the slot is known.

**And it fills the panel ahead of the device.** A recall takes ~1.4 s to come
back; the database already knows that preset's macro names, so they go up
immediately. It is a prediction, and the dump overwrites it.

### The cached dump

Names were all it could predict, and that was the whole of the complaint: the
macro *labels* changed at the moment of the tap and every knob, the entire FX
page and the patch detail went on showing the **previous** preset until the
config arrived.

**"`ccTask` HAS EXACTLY FOUR VALUES" WAS WRONG, and this was the third place it
was written down.** The list recorded here was `configToMidi`, `userToMidi`,
`sysToMidi`, `loadsToMidi`. `HakenMidi.h` also has **`contTxtToMidi` = 22**,
the preset's control text to MIDI — sent to the instrument on 2026-08-02
and answered in **73 messages against 661**, text identical to the full dump's
byte for byte. Also in that list: `anlysToMidi` (50), `decPreset`/`incPreset`
(52/53) and `numDecMat`/`numIncMat` (88/89), all since used.

**The design below survives on other grounds, and that is why it is still
here.** Task 22 carries stream 1 ONLY, so it does not carry the preset NAME
(`s_Name` is stream 0) — *"which preset is loaded?"* still costs a whole
configuration — and it is not terminated by a program change, so a collection
around it closes on quiet alone. The claim that was WRONG is the one about the
enum; the conclusion it was used to support is independently true. The lesson
is not about this protocol: the claim was true of the four values somebody had
looked up and was stated as true of the enum, and it then propagated into two
documents and a design rationale.

So the only way to answer at the moment of the tap is to have kept the answer.

Each preset therefore stores **the whole decoded dump** (`snapshot`, ~4.3 KB,
plus an ISO-8601 `snapshot_at`). Seeding from it costs 0.28 ms and recovers all
35 parameters, against ~1.4 s of waiting.

Three properties are worth stating because each was a decision:

* **The RAW dump is stored, not the rendered patch view.** `matrix_view` decides
  grouping and column packing; baking today's layout into the database would go
  stale the moment it changed, against a re-scan of twenty audible minutes. The
  same readers run over a cached dump and a live one, so the two cannot drift.
* **Only a CLEAN dump is kept** — the one answering a recall, with no control
  touched since. A snapshot has to mean *what this preset loads as*; otherwise
  recalling it would restore a half-hour-old tweak and be contradicted by the
  device a second later.
* **A right prediction costs nothing.** `Bridge.apply` only emits when a value
  differs, so the arriving dump is silent when the cache was correct and the
  knobs move once. A *wrong* one moves them twice, which is the honest signal
  that the preset was edited on the instrument.

A scan fills the whole library for free — it already captured exactly this dump
per slot and used to discard it once the name was read out.

**The patch view is built one tick behind.** Seeding was 14.4 ms of Python on
the Pi and 9.4 ms of it was `patch_from_dump`, which groups ~150 matrix ids and
packs them into balanced columns — the content of a **modal that is shut** when
somebody taps a preset. Spending it inline meant the macro names could not be
painted until it finished, because a call stack paints nothing until it unwinds.
It now runs on the next tick and coalesces, so flicking through presets builds
one patch rather than one per tap, and the seed costs 4.4 ms.

The same figure is 0.15 ms on a development Mac. **Measure the tap path on the
Pi**; a 60× gap is the difference between free and most of the budget.

### A scan owns the instrument

Two things about a scan are easy to get wrong and cost real data.

**`collecting` answers "is a burst arriving", not "has the device finished".**
With `ConfigToMidi` on, a preset load is TWO bursts — a ~20-message
announcement then the ~650-message config — with a gap between them, and a
collection closes after half a second of quiet. Ask for a dump in that gap and
the second burst lands in the collection just opened, answering for the preset
*before*. Measured: a rescan put the previous slot's preset into seven of bank
30's first thirty-three. It does not fail cleanly — every shifted row is a real
preset with a real name, so the run carries on one behind until the device
catches up. `Scanner` waits on `Osmose.quiet_for` as well as on `SETTLE`, with a
backstop so a device that never stops talking cannot stall the run.

**And nothing else may talk.** Each of a scan's 640 recalls makes the device
volunteer a dump nobody asked for; applying those repainted the surface 640
times and armed the rate limiter against the dumps the scanner *was* waiting
for. They are ignored while a scan runs, `device.tick()` is not called so queued
values are held rather than put on the wire during a preset change, and the
sync retry is skipped because it would ask for a dump of its own.

`scripts/repair_shifted_slots.py` puts shifted slots back from a
known-good `.db` or `.json` and clears their caches. The tell it looks for is a
name on two **consecutive** slots.

### Saved settings

A **setting** is a named copy of what you did to a preset: the knobs, the patch
points, the CONFIG ids and the formula fields you moved. The instrument has no
delete (`osmose/core/stash.py`), so a tweak worth keeping used to cost a
permanent slot; a setting costs a row in our own database and nothing on the
instrument. It is the durable form of what the stash holds in RAM, and like the
star it is OURS — the protocol has no such concept.

**The table.** `preset_settings` (migration 0009): `preset_id` (cascade),
`name` (48 characters, stripped), `state` (JSON), the two dates. Uniqueness is
`(preset_id, lower(name))` — raw SQL like 0006's, with the model declaring it as
documentation. Reads JOIN `presets`, so a setting whose preset row has gone is
invisible rather than a crash. **Owner data, in the star's position**: it goes
out in `export_json` as a top-level `settings` list keyed by `bank, program`
(never by row id), comes back in `import_json` (an unknown slot is skipped and
logged), and a scan or a `record()` never touches it.

**What a setting holds** (`setting_state.SettingState`, `{"v": 1}`; JSON keys
are strings, so cells are `"row,col"` and ids `"40"`, coerced back on load):

| | |
|---|---|
| knobs | every parameter whose `scope` is `preset` — a 14-bit macro at 14 bits |
| cells | the whole ribbon plus any unconfirmed edit (`cell_now`), with mute and decimal parts |
| config | the editable CONFIG ids only |
| formulas | the pokes **this session** sent (`Engine._formula_edits`), per selector |

**`scope` is the line between a preset and the instrument** (`osmose.yaml`,
loader-validated, default `preset`). `headphone_level`, `line_level`,
`preserve_bend` and `preserve_pedals` are `instrument`: a preset load does not
set them, so a setting neither captures nor applies them. Formulas are the
odd one: a formula cannot be read in bulk, so only what was written is held,
and a recall — or a front-panel preset change — clears the record. The
front-panel half is NAME-based (`_publish_identity`, on the name moving): a
different preset carrying the same name would not clear it.

**Saving** (`Engine.save_setting`) refuses with a warning, and stores nothing,
for a blank name, a slot the library does not place (a front-panel change gives
no address — the same lookup the star uses), and **while a preset is loading**:
the recall gate closed, or the `values` or `ribbon` facet stale, because the
knobs of the preset just left would be filed under the new one — **or the
loaded name not yet the one the last configuration described**
(`Engine._configured_name`, set where the ribbon is applied from a dump). That
last is the front-panel case: a change made on the instrument never passes
`recall()`, so the gate never closes and nothing is staled, and its
announcement moves the name ~1.4 s before the configuration lands. By name, as
everything here is: a different preset of the same name would pass. Saving a
name that differs only in case overwrites it and takes the new spelling.

**Applying** (`osmose/core/setting_apply.py`, `Engine.recall_setting`). The
sequence is the preset first, then only what differs:

1. `recall_setting` recalls the preset through the ordinary `recall()` — gate,
   cached seed, everything — and arms an `Applier` with the collector's current
   capture id as its **horizon**.
2. The applier **starts on this recall's configuration dump**, never on the
   gate opening: a dump that opened `s_Mat_Poke`, naming the setting's preset,
   out of a capture opened *after* the horizon. The gate reopens on the
   announcement and on the idle poll's leftover, and neither is the patch.
3. One phase per tick, queued behind the engine's own deferred patch build so
   the comparison is against the NEW preset's `_matrix_config`: KNOBS (`set_value`
   where the held value differs), CELLS (`Stash.difference`'s rule, then
   `_write_cells`; a saved cell of value 0 is no connection; a differing mute
   follows with `set_cell_mute`), CONFIG (`write_config_field` where it differs),
   FORMULAS. KNOBS, CELLS and CONFIG **wait while a capture is open**, as the
   formula read does, each inside its own backstop: a poke sent mid-burst makes
   the report describe a moment that never existed.
4. **A formula is read before it is poked.** A stream-19 poke lands wherever
   `ccFormSel` points, so each saved formula is `request_formula`, wait for the
   echo of that selector, then `write_formula` for the ids whose held value
   differs — one at a time, because the cursor is one cursor.

The applier **has no send path of its own**: every message leaves through the
door a finger uses, so the recall gate, the outbound hold and every refusal
apply unchanged, and a refusal from any of them **aborts** the run. It also
aborts — sending nothing further — on another recall, a scan, a disconnect, a
preset-name change made on the instrument itself (checked before every phase,
because that path never passes through `recall()`), and a wall-clock backstop
(`SETTING_STEP_PATIENCE_S`) on every wait. It never retries. **What it
QUEUED goes with it**: `set_value` does not always send — the flush holds a poke
while a capture is open, and the driver queues everything while it is silent —
so the applier records what KNOBS left in the queue, and the engine takes
exactly those back (`Driver.discard`) on an abort, on a recall after a finished
run, and on the name moving; an entry a finger has since overwritten stays. `SettingApply`
events (`waiting`, `applying`, `done`, `aborted` + note) carry the result to
the panel, which wears ` · <setting>` on the preset name and the abort note on
the credit's line; any other recall forgets the setting.

**The surface.** The browser (`Library`) files a setting's cell straight after
its preset — no star, its name, and `↳ <preset>` beneath; a search that hits a
preset keeps its settings, one that hits a setting keeps its preset. A tap goes
through the same one-frame deferral a preset tap uses (`Wiring._pending_recall`,
last tap wins); a 450 ms hold opens RENAME / DELETE (two taps, nothing undoes
it). On the panel the star's 87x40 slot is split into ★ and `+` (SAVE), both
offered only for a placed slot; the save modal prefills the applied setting's
name or the lowest free `setting N`. Both modals live in `AppShell` and count in
`ViewState.modal`, which is what disables what is behind them.

**What this does not do.** It is evidence from tests and renders, not yet from
the instrument (`TODO.md`). The on-screen keyboard has no digits, so a typed
name cannot contain a number. A setting is for a preset in a slot; there is no
setting of a setting, and no way to apply one to a different preset.

---

## 6. Idle, dimming and the screensaver

Three hardware facts shape all of it:

- **No backlight control and no DPMS.** `/sys/class/backlight` is empty and the
  X server has no DPMS extension. "Dim" is a black overlay: it saves no power
  and rests no pixels, which makes the **screensaver the only burn-in
  mitigation available**.
- **`QtQuick.Particles` is not installed** on the Pi, and `ShaderEffect` takes
  inline GLSL on Qt 5 and precompiled `.qsb` on Qt 6.
- **The keyboard arrives on BOTH PORTS, differently**, and this said "the HAKEN
  port, not the play port" until 2026-08-03. The measurement behind that was
  real and the conclusion was half of one. Four captures, two ports x two
  global modes, of somebody actually playing:

  ```
                    Haken 28:1                Play 28:0
  MPE mode      ch 2-13, vel 127 fixed    ch 2-16, vel 5..127 (40 values)
  classic MIDI  ch 2-13, vel 127 fixed    ch 1,    vel 10..127 (47 values)
  ```

  **The PORT decides velocity; the MODE decides only the play port's layout.**
  Neither port is a superset of the other: the Haken port carries `ccFracXYZ`
  (CC 87) and the play port carries none, so Y and pressure are 7-bit there —
  the Haken port is where this instrument's full expression resolution lives,
  and the play port is where its only real velocity does.

**Activity means touching the panel OR playing.** The second matters: ten
minutes at the keyboard without reaching for the panel would otherwise
screensaver over the controls for the sound under your hands.

Activity is decided by message **type** (`backend_usb.is_performance`) and not
by port — which is still right, and the REASON given for it was wrong. This
said *"which port carries the keys is a setting on the instrument"*; no setting
moves the keys off the Haken port at all. `External MIDI Mode` changes only the
PLAY port's channel layout, and the keys reach the Haken port as ch 2-13 either
way. Deciding by type is correct because BOTH ports carry notes, which is a
better reason than the one it replaces. The awkward case is `0xA0`:
poly key pressure is both per-note aftertouch and the Haken protocol's bulk-data
carrier, so the channel separates them — ch16 is data, anything else is a finger.

Counting *all* traffic would be equally broken: the idle poll fetches a
~650-message dump every ten seconds, so the panel would never dim.

`IdleMachine` takes its clock as an argument, for the same reason `Scanner`
does: the thresholds are three, five and ten minutes.

**A tap while dimmed or saving only wakes.** That is an event filter on the
window rather than a `MouseArea` — a filter can *consume* the event and sees
touches that never reach an item — and it swallows the whole **gesture**, not
just the press, or the release lands on a control that never saw the press.

---

## 7. The clock

The arpeggiator itself is unreachable — pattern, division, gate, octave range,
swing and ratchet are all mainboard. **Tempo is not**, so the Arp tab is a clock
master: 24 PPQN on its own 2 ms `PreciseTimer`, because 240 BPM is a pulse every
10 ms and the 16 ms flush timer could not deliver it.

Tap tempo takes the **median** interval, so one fumbled tap in four is ignored
rather than averaged in, and a stall never repays its backlog.

**Two device settings are required, in two different menus**, and setting only
the first does nothing — which is why clock sync is widely reported as broken.
The page prints both.

---

## 8. The appliance

The Pi is a **4 GB Pi 4** running Raspberry Pi OS Lite 64-bit (Trixie), arm64,
Python 3.14.3 in its venv (the system's is 3.13), PySide6 / Qt 6.11.1. **The
app is the whole X session**: lightdm
autologins into the `osmose.desktop` session entry `deploy/pi/install.sh`
writes, which runs `deploy/pi/session.sh`,
which loops the app so a crash comes back rather than dropping to a blank
screen.

**The app rotates itself; X does not.** X-side rotation (`Option "Rotate"`)
forces the modesetting driver onto a shadow framebuffer and disables page
flipping — on this panel that read as a high-frequency refresh fault. Qt turns
one container holding the whole surface, a GPU transform during normal drawing.
Qt maps input through the same transform, so **the picture and the finger cannot
disagree** and there is no touch matrix to drift out of step. The boot console
is rotated separately with `fbcon=rotate:`, which touches neither X nor KMS.

Everything pip supplies lives in `$APP_DIR/.venv` — Debian 12+ marks the system
Python externally managed (PEP 668), so `pip install --user` does not warn, it
**refuses**. `deploy.sh` excludes `.venv` from its rsync and stamps the version
into the payload, because the deployed tree has no `.git`.

`deploy/pi/install.sh` is idempotent and owns the whole setup. **Five things a
Lite image lacks that a desktop image gave for free**, every one of which failed
quietly: pip and venv, X and lightdm, a condensed font, Qt 6's eight xcb
libraries, and `graphical.target` — without which lightdm is *enabled and never
started*, and the panel is simply black.

### Wi-Fi, from the panel

SYSTEM → DEVICE shows the network the panel is on, and `WI-FI…` opens a view
that joins, reconnects, re-passwords and forgets networks — for the occasional
move (a maker space, a changed home password), and as the recovery when an
unclean power-off zeroes the saved networks, which it did on 2026-11-23.
`docs/superpowers/specs/2026-11-23-wifi-settings-design.md` is the design.

**Through `nmcli`, never through a file.** NetworkManager owns the networks
(on Trixie it keeps them as netplan files, `/etc/netplan/90-NM-*.yaml`), and
polkit lets an active local session in `netdev` or `sudo` change them, which
the autologin session is. `osmose/core/wifi.py` holds the parsers, a
`WifiService` and `FakeNmcli`:

- **One operation at a time, on one worker thread** — refresh, rescan, join,
  connect, change password, forget. The GUI never waits: the `Wifi` model
  (`osmose/qt/models/wifi.py`) reads the service's snapshot on the tick and its
  slots only queue. While DEVICE or the view is on screen it refreshes every
  5 s.
- **A key never goes in argv.** It reaches `nmcli --ask` on stdin;
  `/proc/*/cmdline` is world-readable, the same reason the control token is
  never in argv. It is never logged, stored or published.
- **A failed join is undone** (the owner's rule): every profile the attempt
  made is deleted and the connection that was active before is re-activated,
  so a typo never leaves a bad key saved or the panel offline. CHANGE PASSWORD
  is a join that replaces the old profiles only on success — which is also how
  it avoids `connection modify … psk KEY`, a key in argv. A failed CONNECT goes
  back too.
- **Every change is on the card before it is reported:** `os.sync()` runs
  before the result is published, because a change that never reached the card
  is exactly what the power cut left behind.
- **What is supported:** open (and OWE) and PSK networks — WPA, WPA2, WPA3.
  Enterprise and WEP are listed and refused in words; hidden networks are not
  offered.
- **`--fake-wifi`** swaps in `FakeNmcli` (four networks) and runs the queue on
  the tick with no thread — the suite, `render_ui.py` and the bench. It is
  never on the appliance; the real worker is started by `main()`.

**What is not yet measured on the Pi** is in `TODO.md`: that `nmcli --ask`
takes the key from a pipe and saves it across a reboot, and that a USB key
reaches a window with no window manager.

### A USB keyboard

There are no text fields on this surface — the search and `TextEntryEditor`
are labels a `Keyboard.qml` fills through its signals — so a plugged-in
keyboard is handled in one place. `osmose/qt/keyinput.py`'s application filter,
while an on-screen keyboard is visible, turns key presses addressed to a window
into that keyboard's signals (a character, Backspace, Return as accept, Escape
as cancel); with none visible it consumes nothing. A KeyPress is WAKING for the
idle policy and is not swallowed. Characters come from `event.text()`, so the
Pi's X keymap decides the layout.

---

## 9. Testing

```bash
QT_QPA_PLATFORM=offscreen pytest tests/ -q     # ~3,100, no hardware needed
python3 scripts/render_ui.py            # PNGs of every page
```

The suite runs **on both machines** since the Pi moved to Qt 6, which closed the
biggest gap in it: 71 tests used to be gated on `importorskip("PySide6")` and
silently skipped there, and **five separate faults were green on the Mac and
broken only on the Pi**.

Three things worth knowing about testing this surface:

- **Loading QML is not evaluating it.** A binding that throws compiles
  perfectly and a load-only smoke test passes. Render, or run.
- **`settle()` pumps events but does not advance the wall clock**, so anything
  driven by a `QTimer` renders at t=0. `run_for()` actually sleeps.
- **Sweeps beat lists.** `test_press.py` walks the live tree rather than naming
  targets, so a new inert control fails it without anyone remembering to add a
  case — and it found two things a hand-written list would not have.

`tests/conftest.py` owns `build_surface()` and the tree helpers. There were once
eight copies of that fixture, and the divergence was not hypothetical: six of
them silently built a *disabled* panel.
