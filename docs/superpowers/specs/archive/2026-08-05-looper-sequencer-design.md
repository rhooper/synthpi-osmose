# A looper, and the sequencer it becomes — design, 2026-08-05

## 0. What is being designed, and why now

Asked by the owner 2026-08-04, as two entries that TODO.md already records as
one spine: *"a LOOPER: record MPE and stack multiple plays"*, and, the same
day, *"the looper becomes an advanced sequencer"*. Nothing is built. This
document is the spec TODO.md itself asked for: *"this is the largest thing on
this list by a wide margin... and it wants its own spec before any code."*

**Why a design first, and not a first commit.** Three decisions below are
expensive to retrofit if code ships before they are settled:

1. Whether a recorded take is a byte stream or a decoded event model — decided
   at the recorder, and wrong once bytes have already been thrown away.
2. What happens when two takes, or a take and the player's own hands, want the
   same member channel — a channel-allocation policy retrofitted onto a
   working looper is a rewrite of its playback path, not a patch.
3. Whether this needs a new page — this panel is budgeted to the pixel
   (`docs/UI_DESIGN.md` §4), and nine pages plus four detail views already
   fill it.

This document answers all three, plus states the first shippable slice: not
the looper, not the sequencer, but the smallest thing that answers the
question both of them depend on — *does the instrument accept its own
performance back at all* — which TODO.md already names as the right place to
start either way.

---

## 1. The substrate that already exists

**A looper's recorder is a bounded, tapped version of a thing that runs all
the time already**, and this is the load-bearing fact of the whole document.

- **`osmose/wire/ring.py`** records every byte in and out of BOTH MIDI ports,
  with timestamps, in MIDI's own VLQ encoding, bounded at 16 MB and chunked so
  that eviction never corrupts a partial record (`ring.py`'s own header,
  lines 1–90). It is **"Filled by the transports"** — a layer below the
  `Router` and below `Engine` (`osmose/core/engine.py:154`), so it sees
  everything regardless of what any higher layer decodes or discards.
- **`scripts/ring.py json`** converts a capture to the shape
  `tests/corpus.py` and `scripts/capture_corpus.py` both use — a
  *corpus*, not a dump — and `tests/corpus.py`'s own header states the
  project's rule plainly: **"a capture nobody replays is not evidence."** Four
  real captures already exist under `tests/fixtures/corpus/`; performances
  (played, not configured) live separately under `tests/fixtures/keyboard/`,
  and every filename there states which PORT it was taken from, because
  velocity is a property of the port and not of playing style (§6.1 below).
- **`osmose/core/keyboard.py`** already builds a live decoded picture of what
  is under the hands, every tick, and throws it away. `Keyboard.feed()`
  (`keyboard.py:230`) is the hot path — duck-typed MIDI, ~100 messages a
  second while playing, allocating nothing — and it already does the two
  hardest parts of decoding this instrument's performance stream correctly:
  it resolves poly-key-pressure's channel-16 double meaning (bulk dump vs.
  per-note aftertouch), and it tracks per-channel bend/pressure/slide as
  *state*, because MPE expression arriving before a note-on belongs to the
  note that has not started yet. `Voice` (`keyboard.py:156`, frozen dataclass)
  is what `voices()` (`keyboard.py:460`) snapshots at most once a tick — the
  cold path, called from `Engine._on_message` at `engine.py:437-439`, which is
  also exactly where a recorder would tap in.
- **`osmose/core/clock.py`** already exists — 24-PPQN tap-tempo state for the
  arp's external clock — but nothing drives it from playing, and this file's
  own header explains why it is the *only* arp control there is: the
  arpeggiator lives on the Osmose mainboard and accepts tempo and nothing
  else. "Tempo derived from playing" is a queued, separate item; a
  looper/sequencer needing a time base is a **dependency** of that item, not a
  neighbour of it (TODO.md, same entry).
- **`osmose/core/driver.py`** holds `RecallGate` and `OutboundHold`
  (`driver.py:117`, `driver.py:140`) and `Driver.silent`
  (`driver.py:206`) — the one property every outbound path in this codebase
  is required to ask before sending anything. This is the file CLAUDE.md's
  trap index calls `device/osmose.py`; that name does not exist in this tree
  today, and `osmose/core/driver.py` is where the mechanism actually lives —
  worth flagging here since the next reader will grep for the old name and
  find nothing.
- **`osmose/wire/router.py`** holds `FORBIDDEN_OUTBOUND` (`router.py:42`) and
  `is_forbidden_outbound()` / `is_editor_channel()` — the last gate before
  anything reaches the wire, and the one place both CC 117/114 refusal and the
  channel-15/16 forwarding refusal are enforced, rather than at each call
  site, "because 'remember not to send that' is not a safety mechanism"
  (`router.py`'s own header).

Nothing above was built for a looper. All of it already exists because the
same instrument-safety and evidence discipline this project applies
everywhere else happens to be exactly the substrate a looper needs.

---

## 2. The non-negotiable constraints, restated

Each is a measured fact already sitting in this repository, verified against
the cited file for this document rather than taken on the owner's word.

| constraint | source |
|---|---|
| **Never transmit while a preset change is underway.** `RecallGate.closed` blocks every send until the device reports back; a second recall RE-CLOSES rather than being refused. | `osmose/core/driver.py:117-138`, `Driver.silent` at `:206` |
| **Everything goes to the Haken port.** The play port takes no MIDI in at all — measured, four notes and silence. | TODO.md, `docs/TRAPS_INSTRUMENT.md` |
| **CC 117 and CC 114 are refused outbound, on every channel.** 117 silently disables `haken local control`; 114 received is a DSP mode switch, not the read-only usage number this project reads. A capture taken off the wire will contain both, and a verbatim replay must strip them before they reach `Driver`. | `osmose/wire/router.py:42-52`, `FORBIDDEN_OUTBOUND` |
| **Members are channels 2..14 (2..12 for some presets); master is 1; 15/16 are this app's own configuration traffic.** | `docs/VENDOR_DOCUMENTATION.md` §6.2 (Article 262: individual notes 2–14, "2 to 12 for some presets"); `osmose/core/keyboard.py:92`, `CH_CONFIG = 15` (zero-based — channel 16 on the wire) |
| **Channel pressure is required alongside every note-on when sending MPE** — pressure describes the attack trajectory, and a note-on alone is an incomplete gesture rather than a quiet one. | `docs/VENDOR_DOCUMENTATION.md` §6.3 ("the article requires channel pressure alongside note-ons in its MPE section") |
| **Velocity is ignored by the engine on member channels; expression is derived from pressure-axis motion instead.** A loop's expression IS its pressure stream, not its velocities. | `docs/VENDOR_DOCUMENTATION.md` §6.1 (Article 262/257: EaganMatrix ignores MPE Strike velocity; the Osmose's own outbound velocity is *synthesised* from pressure motion, "for our benefit") |
| **The instrument sends no real-time message of any kind** — it cannot be followed as a clock master. A looper/sequencer must be its own time base. | `docs/TRAPS_INSTRUMENT.md`; `osmose/core/clock.py` exists for tap tempo only, nothing drives it from playing |
| **`osmose/core/keyboard.py` already builds a live decoded picture (member channel, bend, pressure, Y) each tick, and throws it away.** The natural seam for both a recorder (bytes) and a decoded event model (objects). | `osmose/core/keyboard.py:155-199`, `Voice` and `Keyboard`; fed at `osmose/core/engine.py:437-439` |
| **The panel is 1280×400, already budgeted to the pixel**: 52px header, 190px macro bay, 158px detail bay; nine pages plus the patch detail's four views. | `docs/UI_DESIGN.md` §4 |

---

## 3. Recommended first rung: "record and replay one take"

**What it concretely means**, as a shippable slice: hold R, play a phrase,
release; the phrase plays back once, on the Haken port, honouring the recall
gate and the outbound hold, with CC 117/114 stripped. One take. No stacking,
no editing, no clock, no UI beyond a script.

This directly answers TODO.md's own framing — *"does the instrument accept
its own performance back"* — without touching channel allocation, which is
where the real design is (§4).

### What changes, roughly

| file | change |
|---|---|
| `osmose/core/looper.py` (new) | `Take` — an immutable, ordered sequence of `(message, offset_seconds)`; `Recorder` — `begin(now)` / `feed(message, now)` / `end(now) -> Take`, duck-typed like `keyboard.py` (no `mido` import — `tests/test_layering.py`'s rule); `strip_forbidden(take)` — filters every recorded message through `router.is_forbidden_outbound` before a take is ever eligible to play back; `Player` — walks a `Take`'s timeline against wall-clock, one message at a time, refusing to send while `driver.silent` |
| `osmose/core/engine.py` | Owns one `Recorder` and one `Player`, the same way it already owns `self._keyboard` and `self._driver`. `_on_message` feeds the recorder while recording (mirroring the `self._keyboard.feed()` call at `:439`); the tick pumps the player while playing, gated on `driver.silent` the same way the clock's `_on_pulse` is gated on `device.recalling` |
| `osmose/wire/router.py` | Unchanged — reused. `is_forbidden_outbound` and `is_editor_channel` are exactly the filter a take's playback runs every message through |
| `scripts/probe_looper.py` (new) | Following the `probe_*.py` convention: record N seconds, strip, play back, report what went out. This is the harness for the first rung — not a UI feature, because TODO.md's framing is a question about the instrument, not about the panel |
| `tests/test_looper.py` (new) | Record → strip → replay against a captured performance (a new `tests/fixtures/keyboard/` capture, or an existing one adapted), asserting CC 117/114 and channel 15/16 never reach `Driver.send` even if the recorded input somehow carried one — defensive, since a legitimate performance capture should not contain them, but the cost of asserting it is nothing |

### What this deliberately does NOT solve yet

- **Stacking.** One take, recorded and played back once, not held in a loop
  and not overdubbed. §4 is where stacking's real cost — channel allocation —
  is designed, and the first rung exists specifically so that question can be
  answered against a working "does it play back at all" rather than in the
  abstract.
- **Muting live hands while a take plays.** The collision between a stacked
  take and the player's own hands is exactly the case §4 designs for; the
  first rung has no live-hands collision because there is no second party
  competing for channels yet.
- **A clock, a metronome, or any notion of tempo.** Playback is timed off the
  take's own recorded offsets and wall-clock, nothing more.
- **Any decoded event model.** The first rung is bytes in, bytes out (filtered),
  never touching `Keyboard`'s decode at all. §6 is where the event model is
  designed, and it is a materially larger piece of work.
- **Persistence.** A take lives in memory for the session. Saving one to disk
  is not attempted here.

---

## 4. Channel allocation for stacking — the open question, answered

**The question TODO.md poses**: two takes stack, or a take collides with the
player's own hands, over the shared member pool (2..14, or 2..12 for some
presets). What happens — remap, drop, or refuse?

### The recommendation

**Remap at note-on time from one shared free-channel pool spanning live hands
and every active take; when the pool is exhausted, DROP the individual
note-on that cannot be assigned a channel; never STEAL a channel that is
already sounding a note, and never refuse to start a whole take.** Live
hands take priority over any stacked take when the pool is contested.

### Why not the other two

- **Refuse the whole take.** Too coarse. Polyphony pressure on this
  instrument is intermittent — chords release, hands move — so a take that
  would mostly play cleanly gets refused wholesale over a moment it might not
  even reach. Trading a rare, local glitch for guaranteed silence is the wrong
  trade, and it is also a UI dead end: a refused take gives a person nothing
  to act on beyond "try again and hope."
- **Steal a sounding channel.** Actively dangerous, not merely impolite, on
  this protocol specifically. MPE keeps bend, pressure and slide *per
  channel*, not per note (`keyboard.py`'s own header: "expression arriving
  before a note-on belongs to that note... it is one dict store per message").
  Reassigning a channel that is mid-note means the NEXT note's expression
  lands on the channel the FIRST note is still using — the first note's
  pitch bends or pressure changes with the second note's gesture, an audible
  corruption of two notes instead of the clean loss of one.

**Drop is the smallest surprising failure this protocol will tolerate.** It
matches a pattern this project has already committed to elsewhere: *"an
unconfirmed edit must be drawn"*, *"the failure mode of a shaky double tap is
a moved selection, not a lost connection"* — the design bias throughout this
codebase is toward a small, local, honest failure over a large, silent, or
outright corrupting one.

**The drop must be visible, not silent.** This project has already been
burned once by an invisible budget failure — *"nothing on screen says when a
budget stops being met"* (`docs/TRAPS_SURFACE.md`) — and a dropped note from
channel exhaustion is exactly that shape of failure. Every drop should go
through `osmose/log.py`'s ring (tag `midi`, consistent with the rest of the
outbound path), not merely be swallowed.

**Live hands over takes, stated as policy rather than left implicit.** A
generated or replayed note silently displacing a note the player is actually
holding would be the worse direction to get this wrong — a person's own
gesture should never lose a channel to a machine's. Takes are the ones that
drop first when the pool is contested.

### The tradeoff, stated

This loses notes under heavy stacking — more simultaneous held notes across
live hands and every playing take than the pool has channels. **The pool size
itself is a guess.** Nothing in this repository knows the Osmose's actual
polyphony ceiling; TODO.md says so outright: *"exceeding it is unmeasured
behaviour."* The member-channel pool (11 or 13, depending on preset) may
already be more generous than the DSP itself can render simultaneously —
this design assumes MPE's own zone size is the binding limit and states, as
its own falsifiable claim (§8), that it may not be.

### Implemented, 2026-08-06 — the recommendation above, as built

Every policy this section names is what shipped, unchanged: remap at
note-on time from one shared pool (`MEMBER_CHANNELS`, the full thirteen —
`osmose/core/looper.py`), drop the individual note-on on exhaustion, never
steal a sounding channel, live hands win a contested channel over any take.
Nothing here was re-decided; what follows is where the recommendation
landed and the two things building it settled that this section left open.

- **`ChannelPool`** (`osmose/core/looper.py`) is the shared free list — one
  instance, owned by `Engine`, handed to every `Player` it builds so a
  note-on on one take can see what a note-on on another, or a live hand's
  `Voice.channel` (`Keyboard.voices()`, read once a tick), already holds.
  `Player.__init__(pool=None)` builds a PRIVATE pool when none is given,
  which is what every pre-stacking caller and every `Player`-level test in
  `tests/test_looper.py` still does — a `Player` with nothing to contend
  against never remaps at all, so stacking cost zero changes to the first
  rung's own tests.
- **The allocator prefers a note's own recorded channel first**, falling
  back to the pool only on a genuine collision — not named as a choice
  above because it was found while building, not while designing: it is
  what makes solo playback byte-for-byte identical to before this pool
  existed (confirmed against 47,208 real captured messages across three
  fixtures — none of them ever has two overlapping notes sharing a
  recorded channel), and it is also the more natural allocator regardless.
- **Freeing is scoped to the SPECIFIC note a release closes out**, not to
  "any note-off on this channel" — `Player._active` maps each take's own
  original recorded channel to whichever pool channel it currently rides,
  cleared only by that channel's own matching release. A retrigger (a
  second note-on with no release between — `keyboard.py`'s own reading of
  the identical ambiguity) is treated as an implicit release of its
  predecessor before requesting a fresh channel, so it is read as
  sequential rather than as a collision with itself.
- **A dropped note-on's own later release is dropped too**, rather than
  sent orphaned on a channel nothing reserved for it (`Player._dropped`)
  — the one edge case this section did not spell out, decided while
  building: the design's own "smallest surprising failure" argument
  applies as much to a stray release as to the original drop.
- **Pre-note expression — bend/pressure/CC 74 arriving before a take's own
  first note-on on a channel — has nowhere to go and rides its original
  channel unreserved**, exactly as it did before this pool existed. Real
  captures genuinely contain this (measured: 158 such messages in the
  first 400 of `keyboard-mpe-haken` alone, a recording that began
  mid-gesture) and there is no note yet to attach a reservation to;
  closing this gap would mean buffering expression against a note that
  has not arrived, which is a materially larger piece of work than this
  rung's own question and the same shape of limitation §5 already names
  for the sequencer's own byte-stream recording.
- **Stopping a take mid-note freed its channel without silencing it, at the
  time this section was written** — `Player.stop()` did not yet synthesise
  a cleanup note-off, first rung included, so it was not a regression;
  what stacking changed was that the freed channel became immediately
  eligible for reuse, where before this pool existed a stuck note only
  ever affected its own, never-reused channel. **Fixed 2026-08-06, the
  owner having reported it**: `Player.stop()` and `Player.play()`
  (restarting) now both send a synthesised release — MIDI's own
  running-status spelling, `.copy(velocity=0)`, not `type="note_off"`,
  which mido refuses on `Message.copy()` — for every note still in
  `Player._active`, gated on `driver.silent` exactly like `pump()`, before
  the pool is released. `pump()`'s own end-of-take auto-stop routes
  through the same call, so a take whose own RECORDING ended on a held
  note is silenced too, not only an early manual stop. See
  `osmose/core/looper.py`'s own module header for the full account; this
  bullet is left in place as the record of what stacking's own build
  found, not what is still true today.
- **`Engine` runs one `Player` per currently playing take** (`self._players:
  dict[int, Player]`, index -> `Player`, present only while playing) rather
  than one `Player` taking a `list[Take]` — chosen because every take's own
  wall-clock position, cursor and remap state are independent per-take
  facts that `Player` already modelled correctly for one; the new work is
  entirely the shared pool, not a second timeline mechanism. `Engine.
  looper_toggle_take(index)` is the new command (add/remove one take from
  the playing set); `looper_play`/`looper_select`/`looper_stop`/
  `looper_record_toggle` keep their §3 meaning exactly, generalised from
  "the one `Player`" to "every `Player` in `_players`" where that reads as
  the same rule (stop-all on a new recording, stop-all on STOP) and left
  alone where it does not (`looper_play` still means "restart the selected
  take alone", never "toggle").

---

## 5. The sequencer's event model, and where it must diverge from the looper

**A loop is a recording; a sequence is a model.** A take captured off the
wire is a byte stream with timestamps — replayable, never editable. Quantising
an onset, transposing a note, or shortening one needs the performance decoded
into events with *identity*, which raw bytes do not carry: a note is a
`(channel, note-number)` pair on the wire, and both halves of that pair are
exactly what an edit wants to change.

### Decide at the recorder — and what is lost if the decision is deferred

**The recommendation is to decode at record time, not at playback or edit
time**, but with a specific discipline carried over from this codebase's own
pattern for partial knowledge: `patch_points.CellIntent` carries only
`claims` — the fields an edit actually asserts, never a whole cell (see the
matrix-editor design, `docs/superpowers/specs/archive/2026-08-03-matrix-editor-interaction-design.md`).
A sequence's decoded event should carry the identical discipline: it claims
exactly what `Keyboard.feed()`'s decode names — channel, note, bend, pressure,
slide, onset — and nothing it did not decode. Any byte the decoder does not
recognise (today: anything that is not note-on/off, pitch bend, channel or
poly pressure, or CC 74/87) must ride alongside the decoded events as an
**undecoded residual**, replayed verbatim by timestamp, exactly as
`Dump.streams_seen` already teaches this codebase — apply only what a stream
actually said, and do not synthesise the rest.

**What converting after the fact would lose, concretely:**

- **Identity.** Once a note is transposed, its own `(channel, note)` key on
  the wire has changed; a byte-stream-only recording has no other name for
  "the note that used to be C4 and is now D4" to hang an edit on. An event
  needs an ID assigned at decode time, before any edit can move the very
  field the wire used to identify it.
- **Anything `Keyboard.feed()` does not name.** A player twiddling a macro
  knob (a channel-1 CC) mid-take is not covered by `Keyboard.feed()` at all
  today — it falls through to `control_change` and is rejected. Deciding
  "bytes vs. events" at record time, with an explicit residual channel for
  the undecoded remainder, is what keeps that traffic from silently
  vanishing; deciding it after the fact, once only the decoded events were
  kept, loses it permanently.
- **The velocity correlation window.** `Keyboard.strike()`'s `STRIKE_WINDOW_S`
  (`keyboard.py:151`) ties a keybed velocity, arriving on the *play* port, to
  the Haken-port note it belongs to, inside a 0.5 s window. If a looper only
  taps the Haken port (simpler, and sufficient for §3's first rung), that
  correlation is unavailable forever — a later decode cannot recover a
  velocity that was never captured. A sequencer wanting real strike velocity
  (rather than the Haken port's fixed 127) must record BOTH ports, the way
  `ring.py` already does, from the start.

### Continuous streams: resample, never quantise

**MPE resists quantisation in a way plain MIDI does not.** A note here is a
gesture on continuous dimensions — bend, pressure, slide — and its pressure
stream IS its expression, because velocity is ignored on member channels
(§2). Snapping the ONSET moves the note; snapping the PRESSURE ENVELOPE
destroys it — quantising each sample's own timestamp independently turns a
smooth swell into a staircase and cannot be undone by anything downstream.

**The rule, stated explicitly for any grid feature:**

1. Store each note's continuous streams as a curve **parameterised over the
   note's own duration** (0..1), not as samples pinned to wall-clock ticks.
2. **An onset move with no duration change is a translation.** Shift the
   whole curve — onset, note-off, and every sample — by the same delta.
   Translation trivially preserves shape.
3. **A duration change (snap-and-stretch, not just snap) requires
   resampling** — reinterpolating the curve onto the new duration, preserving
   its relative shape (attack proportion, sustain contour) rather than
   truncating or repeating samples at the original rate.
4. **Never quantise a continuous sample's timestamp independently of its
   note.** That is the one operation this section forbids outright: it is
   the destructive path, not a lesser version of the safe one.

A grid/quantise UI feature built to this rule acts on note *onsets*, which
have discrete identity and a natural snap target, and leaves the continuous
streams to follow the onset's own transform (§5.2/5.3 above) rather than
being asked "what grid line are you nearest" on their own.

---

## 6. Surface/UI implications — sketched, not designed

**There is no room for a timeline**, and that is a fact rather than a
complaint. `docs/UI_DESIGN.md` §4's budget is exact: 52px header, 190px macro
bay, 158px detail bay, nine pages, and the patch detail is itself four views
deep, none of them idle. A traditional horizontal piano-roll editor does not
fit a 1280×400 panel with this much of it already spoken for, and pretending
otherwise before this spec ships is how a budget gets discovered by a tab
falling off the edge (`docs/TRAPS_SURFACE.md`'s own recorded failure mode).

**Two shapes are worth naming, not building yet:**

- **A tenth page**, using the existing 158px detail-bay budget for a compact
  transport (record / play / stop / overdub) plus a row of take slots — not a
  scrolling piano roll, closer to the matrix editor's per-cell discipline: a
  take is a single tappable object, editing one opens a modal over the
  surface rather than a persistent timeline view. This follows the same "the
  cell is the control" doctrine the matrix editor settled on 2026-08-03
  (`docs/superpowers/specs/archive/2026-08-03-matrix-editor-interaction-design.md`) —
  a note, here, is the cell.
- **A fifth patch-detail view** (LOOP, beside PRESET/MATRIX/CONFIG/INFO),
  reusing the existing modal chrome rather than a new page. Cheaper, but
  architecturally awkward: the patch detail is preset-scoped, and a loop
  recorded under one patch and replayed under another is a real and
  interesting use this project would want, which argues against tying it to
  the detail view at all.

**Editing a sequence, if it is ever built, should not attempt a scrollable
timeline at 400px of vertical panel.** The matrix editor's picker — tap a
cell, edit its value in a modal that takes the surface, CANCEL as the only
exit — is the closer model than any DAW's piano roll. A note selected by
tapping its onset marker in a compact strip, edited in a picker-shaped modal,
is the sketch this document leaves for whoever designs the sequencer's
surface properly; it is explicitly not decided here.

---

## UI Sketch

A visual proposal for §6's "sketched, not designed" timeline, drawn at the
panel's actual 1280×400 (rendered 2x, 2560×800, at
`docs/superpowers/specs/sketches/sequencer-ui-sketch.html`). It answers the
question §6 left open rather than settling for the tenth-page-with-a-modal
compromise §6 named as cheaper: the timeline **is** a tenth page, reached
from the tab strip exactly like the other nine, using the same escape hatch
the preset browser already uses to claim more than the 158px detail bay a
page normally gets (`visible: !ViewState.browsing` hides `MacroBay`; a `SEQ`
tab hiding it for the identical reason is not a new mechanism). This is a
sketch, not a spec — nothing here is sized, tested, or committed to; it is
one way the layout could go, drawn to scale so the *shape* of the proposal
can be judged rather than imagined.

**The load-bearing idea**: a note is not a bar with a decoration under it —
it is the KEYS lane's own continuous-pitch voice trace
(`docs/superpowers/specs/archive/2026-08-03-keyboard-visualisation-design.md`),
unrolled across a second axis instead of frozen at one instant. The lane
already draws `x = continuous pitch (note + bend)`, `colour = octave warmed
by pressure`, `diffusion = pressure`. The timeline keeps every one of those
rules and only swaps which axis carries which: `x` becomes wall-clock time,
`y` takes over the pitch axis the bar-height used to hold, and pressure
moves onto line *thickness* alongside the diffusion it already had —
because height is spent on pitch here and thickness is the one channel nothing
else on this surface already claims. Bend is not drawn *near* the note; it
**is** the note's shape, the same way it already is the KEYS lane's
x-position. This is what makes the resample-not-quantise rule (§5.2) visible
rather than merely obeyed: because each trace is one continuous mark stored
against the note's own 0..1 duration, dragging a note (a translation)
visibly carries its whole wobble along unchanged, and stretching its far
edge (a duration change) visibly re-fits the same shape onto the new length
— a flat rectangular bar cannot show either operation happening, because the
bar was never the data the rule protects. Slide stays undrawn, matching the
KEYS lane's own current, deliberate choice not to draw it anywhere.

Two more borrowings, stated because reuse rather than invention is the whole
argument for this shape: the compact strip at the foot of the page is the
matrix editor's own navigator affordance (`docs/superpowers/specs/archive/2026-08-03-matrix-editor-interaction-design.md`)
— a bar per time-bucket sized by note density, zero drawing as nothing, a
coral frame over the window currently shown, whiskers running out to the
outermost loaded bucket on each side — and an onset marker is a tap target
in the matrix editor's sense (the cell, here the onset, is the control): a
tap selects (the surface's one coral selection accent), a second tap would
open a picker-shaped modal, a double tap would clear. None of that gesture
machinery is built here; only the marker and the selection/edited rings
(`Theme.coral`, `Theme.edited`) are drawn, because the modal itself is a
separate design question §6 already named as open. **The ruler reads
wall-clock seconds, not bars and beats** — deliberately, because there is no
clock in this codebase yet (§2, §7) and a bar grid would be inventing a
tempo the instrument has never stated; playback already runs off a take's
own recorded offsets against wall-clock (§3), and the ruler says so rather
than pretending a grid exists to snap to.

```
1280 × 400, rendered as the panel actually is
┌───────────────────────────────────────────────────────────────────────┐
│OSMOSE ● PRESETS»» [MACROS][FX][EQ][OUTPUT][VOICE][ASSIGN][PLAYING]     │ 52  header
│                                                        [ARP][◆SEQ◆]    │     — unchanged, SEQ is the tenth tab, active
├───────────────────────────────────────────────────────────────────────┤
│[T1][T2][T3][+]  ●REC  ▶PLAY  ■STOP   00:11.480/00:24.000  free timing │ 42  transport — takes, record/play/stop, wall-clock position
├───────────────────────────────────────────────────────────────────────┤
│TIMELINE                                                       7 NOTES │
│C7                                                                      │
│C6                                                                      │
│C5        ╭─(●)══════╮        ╭──────╮        (◉)~~~~~~~               │ 230 the plot — y = continuous pitch (C1..C7, same
│C4  ╭──╮ ╭──╮  (●)═══════════╯        ╰──                              │     bounds as the KEYS lane), x = wall-clock time,
│C3 ╭──────╮                                        ╭──────╮            │     stroke width+glow = pressure, (●) selected onset
│C2 ●═══════════════════════════════════════════════════════           │     (coral ring), (◉) edited onset (orange ring)
├───────────────────────────────────────────────────────────────────────┤
│OTHER      ◆                            ◆                              │ 20  undecoded residual bytes, ridden verbatim
├───────────────────────────────────────────────────────────────────────┤
│  8s    9s     10s     11s     12s     13s    14s                      │ 22  wall-clock ruler — no bar grid; no clock exists
├───────────────────────────────────────────────────────────────────────┤
│▁▂▃▃▂▁┌───────────────────────┐▂▃▅▇███▇▅▃▂▁                            │ 34  overview — matrix navigator's own bar-per-bucket
│      └── coral frame + whiskers, "6.4s of 24s" ──┘                    │     + window frame, reused rather than reinvented
└───────────────────────────────────────────────────────────────────────┘
```

**The cost, stated rather than hidden**: a tenth tab needs a tab-strip
rethink §6 did not attempt. The strip's justified layout shrinks each cell
automatically (today's nine tabs measure ≈87px each across the 849px span
from the macro rule to the panel edge; a tenth brings that to ≈78px), but
whether `ASSIGN`, `PLAYING` and `PRESETS` still fit their captions at that
width is a question for Piboto Condensed on the Pi — the fonts-are-layout
trap applies here exactly as it does to every other budget on this surface,
and the sketch's own tab captions are drawn a size smaller than the shipped
strip's specifically to fit, which is a cost being shown rather than
smoothed over. **Colour**: `SEQ` is drawn in the category wheel's own
`envelope` hue (204°, `#3F98A1`) — unused by any of the nine shipped pages'
`Theme.pageHue` table, and apt, since editing a note's curve over its own
duration is what an envelope is; a real implementation would still need to
run this through `gen_hues.py` to mint it as a tenth `pageHue` entry
formally.

---

## 7. Explicitly deferred / out of scope

- **The MIDI proxy** (`docs/superpowers/specs/archive/2026-08-05-control-socket-design.md`
  phase 2) and whether a take should be visible or controllable over the
  control socket. Undecided territory in that spec too; nothing here depends
  on it.
- **Autobass chording and the AI arpeggiator** — a separate TODO entry that
  shares this spine's write-rules (recall gate, Haken port only, CC 117/114,
  members 2..14) but is its own design question (what the bass IS; whether a
  generated note gets its own pressure envelope) and does not belong in this
  document.
- **Tempo derived from playing.** A dependency of the sequencer, not a part
  of it — queued separately in TODO.md, and `osmose/core/clock.py` is where
  it would land.
- **The Osmose's real polyphony ceiling.** Unmeasured. This design's pool
  size is bounded by MPE's own zone (2..14 or 2..12), not by anything the DSP
  has actually been probed to sustain.
- **Persistence of a take or a sequence to disk.** The first rung (§3) is
  in-memory for the session, deliberately; a save/load format is a separate
  design once there is something worth saving.
- **Overdub-while-playing** — stacking a new take in real time against one
  already looping, rather than recording, stopping, then playing back. §4's
  "live hands over takes" priority was reasoned about the *sequential* case;
  overdub makes the record path and the collision path the same moment, which
  this document has not worked through.

---

## 8. What would falsify or change this design

- **If a probe shows the Osmose's real polyphony ceiling is under the
  member-channel pool's own size (11–13),** §4's drop threshold is reached
  sooner than this document assumes, and the pool size used for allocation
  should be measured rather than inherited from MPE's own zone definition.
  Nothing here has probed this — it is inherited from `docs/VENDOR_DOCUMENTATION.md`
  §6.2 and TODO.md's own "unmeasured" admission, restated, not resolved.
- **If a captured take shows channel-1 macro traffic during a performance**
  (a player twiddling a knob while playing), §5's claim that `Keyboard.feed()`
  is a sufficient decode surface is wrong, and the residual-bytes channel
  described there stops being a defensive nicety and becomes load-bearing on
  day one rather than an edge case.
- **If a capture ever shows CC 117 or CC 114 actually arriving on the wire
  from a real performance** (as opposed to being theoretically possible per
  the router's own rules), the "strip on replay" filter in §3 proves itself
  necessary rather than paranoid. If it never once fires in practice, it
  remains cheap insurance and should stay regardless — the cost of asking is
  one filter pass over a take that plays back rarely, not a hot path.
- **If the owner wants real-time overdub** rather than record-then-play, §4's
  channel-priority ordering needs re-litigating (§7 already names this as
  unworked), because "live hands win" stops being a simple sequential
  precedence and becomes a decision made mid-note, live, on every collision.
- **Nothing in this document was tested against real hardware.** Every
  constraint in §2 is inherited from measurements already committed to this
  repository; no probe was run to write this spec, and none of §3's proposed
  files exist yet. The first thing that should happen after this document is
  accepted is `scripts/probe_looper.py`, because a design this large
  is exactly the kind of claim this project's own conventions say must be
  measured rather than assumed before it is trusted.
