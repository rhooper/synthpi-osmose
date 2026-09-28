# Deferred features

Designed, addressed, and deliberately **not built yet**. Each entry carries enough detail to be
picked up without re-researching. v1 scope is Macros + Global FX + EQ + gains only.

See `OSMOSE_MIDI_PROTOCOL.md` for the underlying addressing.

---

## Pedal assignment: why it may appear to lag — **RESOLVED 2026-07-30**

> **The answer was neither of the two candidates below.** The assignment lands immediately and
> lasts — until the next preset load, which by default is allowed to set its own. The missing
> piece was `idPresPed` (id 57), a flag we had never set and which does not appear anywhere in
> the reasoning below because nobody had looked for it.
>
> Measured: `Pedal2` written to 12, confirmed 12, recalled another preset, came back **13**.
> With `idPresPed` = 1, the same sequence held at 12. `BendRange` has the identical fault under
> `idPresEnc` (id 58). Both are now controls on the Assign and Playing pages (Assign and Voice,
> before Voice merged into Playing 2026-08-06), defaulting off —
> turning one on is a global mode change, and 670 scanned presets set their own.
>
> See `docs/OSMOSE_MIDI_PROTOCOL.md`, `scripts/probe_preserve.py`,
> `tests/test_preserve_flash.py`.
>
> **The lesson is the reusable part**, and it is now in CLAUDE.md: *a write that reads back
> correct is not a write that lasts.* Every tier-B poke on this instrument was verified by
> write-then-read, which was the right method for the question asked and answered a narrower
> question than anyone thought.

Owner's report: *"it seems like sending the pedal assign eventually takes effect."* Paused for
a meeting, 2026-07-28. Everything below is measured, so do not re-derive it — and it is all
still true, which is exactly why it did not find the answer.

**The write is not the problem.** A `s_Mat_Poke` to `Pedal2` (id 53) lands in the EaganMatrix in
under 0.3 s and stays there — checked at 0.3, 1.3, 3.3, 8.3 and 18.3 seconds, never reverting.
The probe is `scripts/` material if it is wanted again; it reads the value from a config
dump, pokes a different macro, re-reads on a schedule, then restores the original.

**There is no "send it straight to the Osmose" path.** The device exposes exactly two MIDI
ports, `20:0` (play) and `20:1` (Haken). There is no third or fourth "SCRIPT" port, so
Expressive E's Ctrl-E SysEx protocol (MMA ID `00 21 26`) is not live in this firmware. Port 1
reaches the mainboard but nothing public documents a control protocol on it, and blind probing
is not worth it on a device that can need a reboot when it dislikes what it receives.

**Two candidates remain, needing opposite fixes.** They are separated by ONE observation: after
changing the assignment, does the mod slider drive the new macro straight away?

1. *The slider lags.* The EaganMatrix holds the new assignment but the pedal still behaves as
   the MAINBOARD believes. This is what the Osmose Preset Cookbook means by *"Do not set pedal
   controls in the editor — set on Osmose."* Not fixable from here; the honest answer would be
   to drop the Assign page's pedal controls.
2. *The slider is immediate but the PANEL shows the old value.* Ours. Poke parameters are
   fire-and-forget — the app sends and trusts, and only the 10 s idle poll re-reads — so the
   surface can disagree with the device. Fixed by confirming a poke with a read.

Note the measurement weakens the cookbook's warning for this particular parameter: the poke is
clean, immediate and stable rather than fought or reverted. Do not remove the Assign page until
the observation above says which case this is.

---

## Threads for the seed and the dump decode — **NOT DONE, 2026-07-31**

Asked for directly, after `patch_from_dump` was found costing 9.42 ms on the
tap path: *"use multiple threads or async to avoid that kind of locking."*
Deferring it to the next tick took 69% off the critical path (14.4 ms → 4.4 ms)
without a thread, and that is why there is no thread. The reasoning is worth
keeping, because the request will come back.

**What a thread could legitimately take.** `patch_from_dump`, `dump.decode` and
`values_from_dump` are pure functions over plain dicts — no Qt, no database, no
device. A `QThread` computing one and handing the result back on a queued
connection is the textbook Qt pattern and would be correct here.

**What it could not.** `bridge.set_patch`, and every other bridge call, must
happen on the GUI thread — Qt's rule, not a preference. So a worker buys you a
result to marshal back, never the ability to touch the surface from elsewhere.

**Why it buys less than it looks like.** All of this is CPU-bound pure Python,
so the GIL is held throughout: a worker does not run *alongside* the GUI thread,
it takes turns with it every few milliseconds. That is enough to stop a long
computation blocking a repaint — which is the actual complaint — but it does not
reduce the work, and on a 4-core Pi already at 265 MB it adds a thread, a queue
and a class of ordering bugs to save an amount of time a `QTimer` saves for
nothing.

**When to revisit.** If something on this path ever becomes genuinely long
(hundreds of ms) or genuinely blocking (a slow SD-card read, a network call),
the calculus flips and the seam is already in the right place: the pure
functions in `osmose/core/state.py` have no Qt in them precisely so they can move.
Until then, one tick later is the cheaper answer to the same question.

## 0. Fast patch selector — wanted for the second iteration

Requested explicitly. A quick way to jump between presets from the panel rather than
scrolling the Osmose's own encoder.

What is already established and makes this tractable:

- **Recall works** via `CC 0` (bank) + Program Change on channel 1 — documented, tier A.
- **The preset name is readable**: `s_Name` in a config dump decodes to e.g. `fat model d`.
- **So does the author and category tags**: the `s_ConText` stream carries `C=` category codes
  and `A=` author alongside the macro assignments.

What still blocks a *browser*, as opposed to a selector over a known list:

- ~~The Osmose announces nothing when its preset changes.~~ **Wrong — it does.** With
  `ConfigToMidi` (id 59) = 1 a full dump arrives unasked on every preset change, ending with
  bank-select + program-change telling you which preset loaded. The app now follows front-panel
  preset changes automatically. The earlier claim came from watch windows where no change
  actually occurred.
- **A dump costs ~620 messages and ~1.4 s**, so it is still not something to poll — but it does
  not need polling, because the device volunteers it.
- Still open: the ProgramChange in that terminator reports the preset *number*, so a selector
  could show where you are in a list without a name database. Names for other presets still need
  the one-off scan below.
- **Names cannot be enumerated live** — pachde-CHEM warns a full scan "can take nearly an hour
  on Osmose". A local name database is needed.

Sketch: build the name database once by walking bank/program and reading `s_Name` per preset
(slow, one-off, cacheable to disk), then the selector is instant and offline. Playlists
(banks 0–29) are the better target than the raw factory banks, since you control their contents.

## 1. Preset / playlist recall

**Addressing:** `CC 0` (bank) → Program Change, on channel 1 to USB Port 2.

Playlists (banks 0–29, 128 slots each) are the right target rather than the raw factory banks,
because you control what goes in them — a playlist is effectively a user-defined page of the
control surface.

**Watch for:**
- The device UI displays banks and programs as **1–128**; the wire is **0–127**.
- Bank number spaces collide: 0–29 are playlists, 30–34 are factory/expansion.
- Preset **names cannot be read live** — firmware 2.0 moved presets to the Osmose mainboard, and
  pachde-CHEM warns a full scan *"can take nearly an hour on Osmose."* A local name database is
  required. Candidate sources: the per-preset info popup on the device, or files dumped by
  Osmose Updater's Advanced Mode (see `segfault16/osmose-usersettings` for the file format).
- The device emits **no** Program Change when a preset is changed on the front panel, so the UI
  cannot track panel-initiated preset changes.

---

## 2. MIDI clock master + tap tempo

The Osmose **cannot send its own clock** but *can* receive one — `global > midi i/o >
ext clock source` selects `1/3 usb play`, `2/3 usb haken`, or `3/3 din`.

Since the arpeggiator has no CC control whatsoever (see Tier C), being its clock source is the
**only real handle this surface has on the Playing menu**. That makes this disproportionately
valuable relative to its complexity.

Scope: a tap-tempo button, a BPM readout, start/stop, and a steady `0xF8` clock at 24 PPQN from
the asyncio loop. Verify whether the Osmose also honours Start/Stop/Continue for arpeggiator
transport — Expressive E documents clock sync but never mentions transport messages.

---

## 3. Tier-B pages — Comp/Drive, Voice, Assign

**Comp/Drive is done** — CC 90/91/92 and `CompOpt` were confirmed on hardware 2026-07-27 and
now ship as normal controls. What remains here is Voice and Assign.

| Page | Controls | Addressing |
|---|---|---|
| Comp/Drive | output stage switch | ch16 stream 20, id 16 (`CompOpt`): 0 = compressor, 1 = drive |
| | comp threshold / drive amount | CC 90 |
| | comp attack | CC 91 |
| | comp ratio / drive makeup | CC 92 |
| | mix (shared by both stages) | CC 93 — already Tier A |
| Voice | pitch-slider bend range | ch16 stream 20, id 40 (`BendRange`) |
| Assign | pedal 1 target | ch16 stream 20, id 52 (`Pedal1`) |
| | pedal 2 / mod slider target | ch16 stream 20, id 53 (`Pedal2`) |

Also probe Global FX algorithm select (id 62, `ReciType`) and dials 5–6 (CC 95/96), which would
extend the existing v1 FX page rather than adding a new one.

---

## 3b. Parse the configuration dump — newly viable

`ch16 CC109 = 16` (`configToMidi`) **is answered by the Osmose** — verified 2026-07-27, see
`OSMOSE_MIDI_PROTOCOL.md`. Around 750 messages come back, 288 of them `sData` pairs, ending
with a channel-16 Program Change.

Nothing parses them yet. Doing so would give, in rough order of value:

1. **Seeding the UI from the device** at startup, so the surface shows what the Osmose actually
   holds rather than its own defaults. This is the single biggest honesty improvement available.
2. **Verifying tier-B parameters empirically** — poke `idCompOpt`, dump, and see whether the
   value changed. That turns the whole tier-B question from "probe by ear" into a test.
3. Reading the current FX algorithm, bend range and pedal assignments.

The decoder needs: a `ccStream` state machine (CC 56 on ch16 selects which stream the following
`sData` belongs to), the `s_Mat_Poke` id table (already in `osmose/wire/haken.py` as `Mat`), and
ASCII assembly for `s_Name` / `s_ConText`. Set `Mat.CONFIG_TO_MIDI` (id 59) to have the device
re-dump on every change instead of polling.

Worth checking first whether this depends on `usb haken mode` being `2/3 note & matrix`.

## 4. Info tab

A read-only view of Tier-C parameters — arpeggiator, sensitivity, pressure glide — stating plainly
that they are device-only and why. The purpose is orientation, not control: knowing *why*
something isn't touchable is worth screen space, once we know which ones actually matter in use.

Layout can be adjusted to surface whichever turn out to be reached for most often. Deliberately
not a mirrored notepad — a hand-maintained copy of device state drifts silently out of sync and
is worse than nothing.

---

## 5. MIDI thru / router mode

The Pi is a leaf controller for now. If other gear later passes through it:

- **Filter CC 117 in both directions.** It is the DSP ping; the Osmose silently disables
  `haken local control` when CC 117 arrives on Port 2.
- **Filter channels 15 and 16** — Haken Editor traffic, explicitly not to be forwarded or
  recorded.
- The Osmose's own MPE+ output is dense; do not route it to a 31250-baud DIN port.

The `osmose/wire/router.py` transport abstraction already accommodates this; it is a filtering and
routing-table addition, not an architectural change.

---

## 6. A panel control for the MIDI ring — **DELIBERATELY NOT BUILT, 2026-08-03**

The ring (`osmose/wire/ring.py`) keeps the last 16 MB of every byte in and out of both ports and
writes it out as a `.mid` when a backstop fires or on `kill -USR1 <pid>`. The obvious missing
piece is a button in the device menu, beside RE-READ and SCAN, because the appliance has no
shell and no keyboard.

**It is the wrong control for this, and the reason is the state it would have to work in.** The
moment worth dumping is the moment the instrument has stopped answering — which on this panel is
also the moment somebody is unplugging things and power-cycling the Osmose, and least likely to
be reading a modal. A signal reaches the process from another machine, over the ssh that is
already how everything else here is diagnosed, and costs no QML, no tap target, nothing in the
press sweep and nothing in the 190px preset column.

**And the automatic dumps are what make it unnecessary.** Three backstops write one without
anybody asking (`Engine._alarm`), which is the case a button could never cover: nobody presses a
button for an event they did not notice.

What would change the decision: a report that a crash happened and no dump was written, because
the trigger conditions did not fire. Then the honest fix is a WIDER trigger rather than a button
— the ring is on a 16 ms tick and a person is not.

**Not deferred and not wanted: forwarding the ring anywhere live.** Anything reading it in the
process should go through `Ring.since(cursor)` (see §"reading it back for a live view"), which
is bounded per frame; a listener fanned out per message would put a Python call on the hot path
of every byte the instrument sends.
