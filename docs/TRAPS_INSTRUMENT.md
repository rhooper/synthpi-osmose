# Traps — working on the instrument

Everything here cost real time to find. It was one list in `CLAUDE.md`
until 2026-08-04, when that file reached 3,960 lines; the RULE for each
of these still lives there, one to three lines with a pointer to the
heading below. **This file is the evidence** — what was measured, when,
against which firmware, and what the measurement does not cover.

63 traps. `CLAUDE.md` § Traps is the index.

---

## Working on the instrument

### NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY

- **NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY.** The Osmose "goes insane
  and requires a reboot" — not a glitch. `osmose/core/driver.py` gates every outbound
  message from recall until the device reports back, with a 3 s backstop.

- **...and AS OF 2026-08-03 THERE IS A RING TO LOOK AT AFTERWARDS. WHETHER THE
  INSTRUMENT SAYS ANYTHING AS IT DIES IS STILL UNKNOWN** — that is what it is
  for, and the code says so rather than assuming an answer. `osmose/wire/ring.py`
  keeps the last **16 MB** of every byte in and out, ~3.3 million messages, which
  at the rates this instrument produces is **~14 h idle, ~9 h playing, ~5.6 h
  both**. It writes itself out as a `.mid` when one of three backstops fires, and
  on `kill -USR1 $(pgrep -f osmose.qt.app)`.

  **BOTH DIRECTIONS, IN ONE TIMELINE, AND THE OUTBOUND HALF IS PROBABLY THE
  MORE VALUABLE ONE** — the crash mode above is caused by what WE send, so a
  ring that recorded only inbound would miss the likeliest cause, and *"what did
  we transmit while it was busy"* is a question about INTERLEAVING that two
  separate recordings cannot answer. It records at the TRANSPORT, below the
  `discard=True` on the keys port, so what it holds does not depend on what
  anything upstream happens to decode this week.

  **WHAT IT COULD NOT SEE WAS THE FIRST THING TO READ BEFORE CONCLUDING FROM A
  QUIET RING — AND AS OF 2026-08-03 IT SEES EVERYTHING.** `backend_usb.open`
  used `ignore_types(sysex=True, timing=True, active_sense=True)`, so a
  death-rattle in either form never reached the ring at all; the honest negative
  was **"no sysex was RECORDED, and the port was not listening for one"**, and
  the entry ended *"one argument in `backend_usb.open` is the whole change if it
  is ever wanted"*. It was wanted — *"don't ignore sysex! i bet we've got info
  in sysexes we can use"* — and it is `ignore_types(sysex=False, timing=False,
  active_sense=False)` now. `ring.IGNORED_BY_THE_PORT` is an EMPTY tuple and
  stays rather than going: a reader concluding something from a quiet ring needs
  to know what the recorder was listening for, and an empty tuple states that
  where a deleted name states nothing.

  **THE ARCHITECTURE IS THE WHOLE OF IT, and a narrower filter would have been
  the wrong fix.** Removing a filter at a port hands every decoder above it
  types nothing has ever handed it. The rule that replaces the filter is one
  sentence — **THE RECORDER RECORDS EVERYTHING; EACH DECODER DECIDES WHAT IT
  CARES ABOUT** — and it is worth stating because the four decoders below were
  ALREADY RIGHT and every one of them was right BY ACCIDENT OF WHAT THE PORT
  HAPPENED TO DELIVER, which is not the same thing as being correct:

  ```
  Collector       CHANNEL messages only, and the refusal is above _last_heard
  Keyboard.feed   eight `kind ==` branches; the fall-through IS the refusal
  Keyboard.strike one type, tested first — the narrowest rule here
  decode          branches on .type before it reads a field; COUNTS them
  is_performance  refuses status >= 0xF0 outright
  Router          both predicates test the type or use getattr
  Engine          filters by type NOWHERE, deliberately — three different rules
  ```

  `wire/transport.py` holds the vocabulary once: `CHANNEL_TYPES` is the accept
  set, `SYSTEM_TYPES` is beside it for naming, `is_channel_message` **fails
  CLOSED**, and `tests/test_system_messages.py` pins the pair against mido's own
  spec table so a mido that grows a type fails a test rather than having it
  refused everywhere with nothing saying why.

  **THE ONE THAT WOULD HAVE WEDGED THE APPLICATION IS `Collector`, and it fails
  as a SILENCE.** `QUIET_S` is 0.5 s; active sensing is ~0.3 s apart. A
  collector still taking `_last_heard` from system traffic would never see
  `quiet_for` cross the threshold — so **no collection would ever close, no dump
  would ever be delivered, every later `request_dump` would be refused, and
  `Scanner` would stop**. A clock at 24 PPQN is 48 a second and worse. Hence the
  refusal sits above `_last_heard` and not merely above `_keep`: a configuration
  burst is made of channel messages and terminated by one, so *"has the device
  finished the burst"* is a question about channel traffic, and a heartbeat of
  system messages is not the instrument still talking about a dump. **The ring
  still has them** — it records at the transport, below the collector — which is
  the whole point of recording low and deciding high.

  **TWO REAL FAULTS FELL OUT OF MAKING THOSE BYTES REACHABLE**, both in the file
  that exists to be trusted after a crash. `Ring._walk`'s channel filter masked
  `status & 0x0F`, which **invents** a channel for a system message — 8 for a
  clock, 14 for an active sense — so a filtered live view would have shown a
  clock as channel 9: the `listen` summary's own recorded bug one layer down.
  And `describe` printed everything but sysex as bare hex, in the one readout
  whose entire question is *did anything of this kind arrive at all*.

  **WHAT IT COSTS IF THE INSTRUMENT EVER DOES SEND ONE**, stated rather than
  discovered: clock at 24 PPQN is 48 messages a second and ~4 bytes each here,
  so a clocked session spends the 16 MB in about **4.8 hours** against ~14 h
  idle. Active sensing is about a tenth of that. Both are absorbed; a live VIEW
  would drown in either, which is a filtering question for whatever draws the
  ring rather than a recording question for it.

  Two things caught building it that generalise. **`int(0.010 * 1000)` is
  NINE** — float gives `0.009999999999990905` — so every stamp sat up to a
  millisecond early against the log it exists to be compared with, which is a
  systematic bias of the kind somebody explains rather than notices. And **a
  sysex written into an SMF track as it TRAVELS parses into garbage**: on a wire
  it is `F0 … F7`, in a file it is `F0 <vlq length> <rest>`, and mido reads the
  first data byte as a length and takes the rest of the track with it.

  **...AND THAT RE-FRAMING WAS UNREACHABLE FROM USB UNTIL 2026-08-03, so it had
  never been driven with a sysex in it.** It was written for the GPIO DIN port,
  whose parser ignores nothing, and justified in those terms — while the USB
  ports could not deliver one. `test_ring.py` now takes a sysex the whole way
  round: ring, `.mid`, `scripts/ring.py`, `decode()`, and back out as the
  bytes that crossed the wire. Watched fail: writing the wire form instead makes
  mido reject the trailing `0xF7` as a data byte on the way back, which is the
  LOUD end of the fault — the quiet end is a file in which every message after
  the sysex decodes into something plausible and wrong. **Realtime cannot go
  into a track at all** (`0xFF` starts a meta event), so it is refused and
  COUNTED in the conductor track, and the test pins that count: a dump that
  dropped them silently would read as an instrument that sent none, which is the
  exact confusion the flag change exists to remove.

- **...and A RING DUMP REPLAYS THROUGH THE EXISTING TOOLING, so a crash can
  become a regression test.** `scripts/ring.py json FILE --port …` writes
  the capture shape `tests/corpus.py` and `capture_corpus.py` already read —
  `messages` is what arrived, `sent` is what we transmitted, one clock — and
  `tests/test_ring.py` drives the whole path end to end: a committed capture into
  the ring, out as a `.mid`, back through the script, converted, and `decode()`
  gets `'alenvers'` with the same eight streams, the same 59 patch points and the
  same firmware. **It REFUSES to write JSON for more than one port** rather than
  pouring two into `messages`/`sent`, which would pass every reader in this
  repository and describe an instrument that does not exist — the `decode()`
  returns an empty `Dump` trap, one level up. `--at 15:42:37.358` is the command
  to reach for after a crash: the last thing in a dump is rarely the interesting
  thing, and the log carries time of day only, so the dump's own per-chunk
  anchor is what supplies the day.

- **...and A RING BOUNDED BY MEMORY MUST BE CHUNKED, because you cannot cut a
  byte stream at an arbitrary byte.** The first design bounded it at twenty
  minutes; the owner made it 16 MB, and was right that a byte bound FORCES
  timestamps — with a time bound you can infer *when* from position and with a
  byte bound you cannot. But overwrite the front of a stream of variable-length
  records and the next reader lands inside a VLQ, reads a length that is not one,
  and **every record after it decodes into something plausible and wrong with
  nothing saying so**. Any fix for that is a resync heuristic, in the one file
  that exists to be trusted after a crash. So it is sixteen self-contained
  pieces, each anchored in BOTH clocks — monotonic for the deltas, wall for
  joining to `~/.xsession-errors` — and eviction drops the oldest whole one. The
  price is stated rather than discovered: an eviction throws away up to 6% more
  than it had to.

- **...and A FORENSIC BUFFER AND A LIVE VIEW WANT OPPOSITE THINGS, which is
  cheap to serve and expensive to retrofit.** The dump reads three million
  records once; a view reads fifty, again every frame. Three things in the
  STRUCTURE rather than in the caller make the second affordable, and every one
  of them would have been a rewrite later: a **sequence number per record** so a
  view keeps one integer and `since(cursor)` APPENDS (a jump in it is eviction,
  visible rather than silent); **a checkpoint every 256 records**, because a
  variable-length record can only be read forwards and without them "the last
  fifty" is a decode of up to two hundred thousand; and **filters that are a
  SCAN and never a decode** — port and direction live in the flag byte, channel
  and type in the first payload byte, so filtering makes the walk cheaper rather
  than dearer. Measured on the Mac against a full ring: `tail(50)` **0.099 ms**,
  `since(cursor-100)` **0.149 ms**, a filtered `tail(50)` **0.725 ms**, and the
  append itself **0.585 µs** — but this project has been wrong by 60x about a
  Mac number, so `scripts/time_ring.py` exists and has not been run on the
  Pi. `tail`'s scan default is the part to keep in mind: **with no filter the
  last N records ARE the answer** (0.099 ms), and with one there is no telling
  how far back a match is, so it falls back to a bound of 2,000 records
  (2.69 ms) and **returns fewer rows than asked for rather than scanning back
  through 3.3 million**.

- **...and THE RING DIES WITH THE PROCESS, WHICH IS WHY THE DUMPS ARE
  AUTOMATIC.** `--reload` re-execs on every deploy and `~/.xsession-errors` is
  truncated at session start; the ring is emptier than both. If writing one out
  needed somebody to remember, the FIRST crash after this shipped would produce
  nothing — so three backstops write one unasked: the **recall gate expiring**
  (the documented crash's own signature — from inside the process, "the preset
  didn't change" and "it went insane" are the same silence), the **sync backstop
  giving up**, and the **identity changing under a live connection** (for one
  instrument on one cable, it rebooted). `_report_storm` is deliberately NOT one:
  dumping faster than we can use is a fault of PACE rather than health, it
  happens in ordinary operation, and the ring would be full of exactly the dumps
  the warning is already counting. **A SCAN WRITES NOTHING** — 640 recalls back
  to back and a slow one trips the gate backstop legitimately — and beyond that
  a cooldown, a per-session cap, five files kept, and nothing written when the
  ring is empty, which in the first seconds of a session is the usual state. **A
  dump asked for BY HAND is not rationed**: a person asking is not the failure
  mode any of that defends against. A panel button is refused in writing —
  `docs/DEFERRED.md` §6, and the short form is that the moment worth dumping is
  the moment somebody is power-cycling things rather than reading a modal.

### A clock master sends START, not just pulses

- **A clock master sends START, not just pulses.** A device following an
  external clock begins on `0xFA` and ADVANCES on each `0xF8`; a perfect
  24-PPQN train with no Start in front of it runs nothing — and we DID send
  `0xFC` on halt, so after one stop the instrument was parked where no number
  of clocks would reach it. The arp also needs `ext clock source` set in the
  Osmose's own menu, which is Tier C and unreachable.

### The clock's pulse timer is NOT the flush timer

- **The clock's pulse timer is NOT the flush timer.** It is 2ms where the flush
  is 16, so nothing gating the flush path applies to it — it was pushing 48
  messages a second straight through every recall, and a scan is 640 recalls
  back to back. `_on_pulse` now stops for `device.recalling` and for a scan,
  and DROPS the pulses rather than queueing them: a clock that catches up by
  firing forty at once is worse than one that missed them.

### Never echo CC 117

- **Never echo CC 117** — the DSP ping. The Osmose silently disables `haken
  local control` when it arrives on Port 2.

### A dump is a PARTIAL statement

- **A dump is a PARTIAL statement.** A preset change sends a ~20-message
  announcement *then* the ~650-message config. Apply each facet only if its
  stream is in `Dump.streams_seen`, or you wipe the macro names and arm the rate
  limiter against the real dump. See §4 of the theory doc.

### THE ANNOUNCEMENT CARRIES A TRUNCATED s_ConText

- **THE ANNOUNCEMENT CARRIES A TRUNCATED `s_ConText`, and "twenty messages
  cannot hold the control text" is FALSE.** Both versions said so at length and
  built the guard on it. Measured, from the corpus and from the panel:

  ```
  announcement  (28 msgs, streams [0,1])       'C=CL_PA_FM_LP_SE'
  config       (705 msgs, streams [0,1,…,20])  'i=timbre_timbre … A=G.Bonneau'
  ```

  The tags, and neither the six macro labels nor the author. **Worse than
  carrying none**, because it passes every guard written as "did it tell us the
  text?" while holding almost nothing. So `substantive = told_text or
  told_matrix` was true for an announcement, and once per preset change it armed
  the storm limiter against the config behind it — measured on the panel
  2026-08-01: announced at 22:09:13, config discarded at :14, right values at
  22:10:15. **Sixty-two seconds.** It also ended the wait, wiped the labels and
  the author, blanked the badge, and filed the 172-byte stub as the preset's
  state. **The configuration is the thing that carries `s_Mat_Poke`** — every
  config burst in all four captures has stream 20 and no announcement has it.
  v1 had it too and was never fixed; it is deleted.

### A CAPTURE NOBODY REPLAYS IS NOT EVIDENCE

- **A CAPTURE NOBODY REPLAYS IS NOT EVIDENCE.** The four corpus scenarios were
  taken so the conversation could be asserted against real timing, committed and
  verified — and no test opened them. Every conversation test constructed its
  dumps from the same false belief, down to the fixture's docstring repeating
  it, so the tests and the code agreed with each other and both were wrong about
  the wire. `tests/corpus.py` drives them now. **A constructed fixture can
  only ever be as true as the belief that built it.**

### THE PATCH POINTS ARE NOT IN A STREAM, and streams_seen cannot speak for them

- **THE PATCH POINTS ARE NOT IN A STREAM, and `streams_seen` cannot speak for
  them.** Stream 20 is the matrix's *configuration* — voices, bank types, what
  the pedals do. The patch itself, what the EaganMatrix is actually wired like,
  arrives as bare channel-16 CCs: `ccRow` (40), `ccCol` (41), `ccMatVal` (44)
  commits the cell the first two are pointing at. `Dump.ch16_cc` is keyed by CC
  NUMBER, so for as long as this project has existed all twenty-five of the
  committed fixture's connections stacked on cc 44 and the last one won. Every
  other facet of a dump is guarded on the stream that carries it; this one has
  to be guarded on `substantive`, and NOT on `dump.cells` — that reads
  correctly and means a preset whose matrix is genuinely EMPTY never clears the
  badge, so it wears the previous preset's insignia for as long as it is
  loaded. A dump that carried the config is the authority on the patch whether
  or not it found anything in it. Row and column are a CURSOR that persists
  between messages, and the mute bit (`+64`) rides ABOVE the value — unmasked,
  formula A reads as constant 2.

- **...and THE MUTE IS `+64` ON THE WAY IN AND AN OPERATION ON THE WAY OUT.**
  One fact, two representations, and the temptation to unify them is the trap.
  The device transmits `matDisBit` above the value, the 529 vendor archives
  store it that way, and the Haken Editor's own inbound path takes an arriving
  `ccMatVal` apart with `& 63` and `>> 6` — which is `dump.py`'s arithmetic
  written by the people who wrote the firmware, and the closest thing to an
  independent implementation of our decoder that exists. **The editor never
  WRITES it**: a mute goes out as `ccMatOp` `matTogMute`/`matSetMute`/
  `matClrMute` against the cell `ccRow`/`ccCol` point at. `set_cell(muted=True)`
  built `value | 64` — a form nothing anywhere attests — until 2026-08-02, and
  now commits a bare `ccMatVal` and states the mute as a following `ccMatOp`,
  in BOTH directions, because whether a commit clears the flag by itself is
  unmeasured and a write that only ever set it would inherit whatever the cell
  held. The consequence to keep in mind: **`decode(set_cell(..., muted=True))`
  reports the cell UNMUTED**, and that is correct rather than a bug — the round
  trip cannot close on a field the two directions disagree about the shape of.
  `tests/test_cell_write.py` § *The asymmetry* fails whichever way somebody
  collapses them.

### THE MATRIX SELECTION IS THE ONLY THING IN THIS PROTOCOL THAT ANSWERS

- **THE MATRIX SELECTION IS THE ONLY THING IN THIS PROTOCOL THAT ANSWERS.**
  Everything else is fire-and-forget — a poke, a macro, a recall, none of them
  acknowledge anything, which is why "did that land?" has always cost ~605
  messages. Send `ccRow`, `ccCol`, `ccMatOp` 127 (`matSelPos`) and the device
  replies with `ccRow`, `ccCol`, the cell's own `ccMatVal` and `ccMatOp`
  117/118 (`matHilite`) — and the editor **gates its whole keyboard** on that
  reply, opening on 117/118 and closing on 119. So a write can be aimed and
  confirmed before it is committed, which matters far more here than it does
  there: the editor draws the matrix and the user clicked on it, where this
  project would be writing into an instrument it cannot see, on a cursor every
  dump moves ~25 times. `haken.cursor_echo` decodes that window and
  `confirmed_at(row, col)` is the question — **a highlight somewhere ELSE is
  worse than no highlight at all**, because it means something moved the cursor
  and the commit would land there. Two cautions. `cursor_echo` fed a DUMP
  reports the last patch point transmitted and looks perfectly well-formed, so
  it answers a short window and `Dump.cells` answers a dump. And **never send
  `matBegPos` (116)**: `matSelPos` becomes a DRAG of the value whenever a valid
  `matBegPos` stands elsewhere, so a stray one turns the next selection into a MOVE.

- **...AND THE OSMOSE DOES NOT ANSWER IT. The only handshake in this protocol
  is one this instrument does not have.** Asked twice on 2026-08-02, both ports
  open, nothing ignored: `ccRow`/`ccCol`/`ccMatOp` 127 drew **no reply at all**
  — no row, no column, no `matHilite`. The alternative explanation the probe
  itself offers is eliminated, and that is the part worth copying: `usb haken
  mode` would explain silence, except that the SAME RUN took a configuration
  dump carrying 31 patch points, which travel as exactly this channel-16 CC
  traffic. **The port was demonstrably carrying the matrix while the device
  declined to answer about it**, so the negative is about the firmware and not
  about a menu. `cursor_echo` and `confirmed_at` are therefore correct code
  against a part of the protocol this firmware does not speak back,
  `probe_matrix_write`'s `confirm()` hard-aborts as written, and both
  experiments needed `--unconfirmed` — which means every matrix write this
  project has made was made BLIND, and anything resting on them has to say so.

- **...AND THE MATRIX IS WRITABLE ANYWAY, because a bare `ccRow`/`ccCol` AIMS
  the cursor even though nothing confirms it.** Run 2026-08-02 with the owner's
  explicit authorisation, the two `NEVER RUN` markers lifted for that session.
  `ccTask` 88/89 stepped `BankA -> B1` from 0.2000 to 0.2100 and the inverse
  put it back; `matSetMute`/`matClrMute` muted `Multiply -> SgF2` and unmuted
  it with the value untouched; and a recall away and home discarded a mute left
  standing. **All 31 of the loaded preset's patch points were identical either
  side of both experiments** — which is the whole verification available now
  that the cursor cannot be read, and is also the evidence for the aim:
  `confirm()` sends `ccRow` and `ccCol` before it listens, so **the cell that
  moved is the cell that was addressed**. That is the support
  `haken.set_cell`'s bare triple never had — **the ADDRESSING half of it and
  not the commit**. The loud result to watch for did not happen: **a recall of
  the same preset undoes a matrix edit**, so every edit is to the LOADED sound
  and the browser is already the way out of a mistake.

- **...and THE COMMIT HALF IS MEASURED TOO, so the whole write path is now
  proven.** The line above used to end *"no `ccMatVal` has been sent to this
  day, so what a cell HOLDS is still untouched and still unproven"*; that ran
  out the same evening. `BankA -> B1` went **0.2000 → 0.2001 → 0.2000** under a
  bare `ccRow`/`ccCol`/`ccMatVal`, and all 31 of the loaded preset's patch
  points were identical either side. So: bare addressing works, `ccMatVal`
  commits, `ccMatOp` 122/123 mutes, `ccTask` 88/89 steps, and every one of them
  reverses. **`matSelPos` remains the only thing that does not**, which is why
  verification is after the fact and every write states its address in full.
  **The whole-patch diff is the load-bearing part, not the cell** — a blind
  commit that landed on the WRONG cell looks like a clean success at the cell
  you asked about, by luck, and nothing but comparing all 31 points catches it.
  The 2026-08-02 run wrote a cell that already held a value deliberately, so
  the restore was exact and did not depend on the message under test.

- **...AND THE LAST TWO FORMS RAN ON 2026-08-03: A CONNECTION CAN BE MADE AND
  IT CAN BE REMOVED.** The entry above ended *"two forms are still unproven —
  creating a connection in an empty cell, and removing one with `ccMatVal`
  0"*. Both, on firmware 10.52, into `'smooth operator'` at `Noise -> SL`, an
  address the dump did not mention:

  ```
  baseline   38 patch points
  CREATE     bare ccRow/ccCol/ccMatVal, matDec 0.0100   -> 39 points, exactly 1 differs
  DELETE     ccMatVal 0 (matNC) to the same address     -> 38 points, 0 differ from baseline
  RESTORE    recall 33:48                               -> 38 points, 0 differ
  ```

  So the EaganMatrix is **fully editable over MIDI** — address, commit, mute,
  step, create and delete — and the panel's matrix editor is limited by choice
  rather than by the protocol.

  **WHAT MADE THE EXPERIMENT POSSIBLE IS THE THING IT WAS NOT TESTING.**
  `commit` stopped short of an empty cell for a stated reason: removal is
  `ccMatVal` 0, so a run that could not undo itself would be *relying on the
  very message under test*. What breaks that circle is the already-measured
  fact that **a recall of the same preset discards a matrix edit** — so the
  restore uses neither message, and removal becomes a thing TESTED rather than
  depended on. The cleanup is in a `finally` and runs whatever happened,
  because a restore conditional on success is missing from the one case it
  exists for. The general shape: *when a probe's undo is the message under
  test, find an unrelated undo — otherwise a failure and a clean run are
  indistinguishable.*

  Still blind. `matSelPos` is unanswered by this firmware, so the whole-patch
  diff is the only evidence the writes went where they were aimed — and the
  DELETE's "0 differ from baseline" is the strongest form of it, since it says
  the removal took away exactly what the create had added and nothing else.

### 14-BIT MACROS RE-CONFIRMED 2026-08-03, on the firmware the panel now reports

- **14-BIT MACROS RE-CONFIRMED 2026-08-03, on the firmware the panel now
  reports.** The original measurement was 2026-07-31 and the 14-bit macro work
  shipped partly on the strength of a docstring that called it an *assumption*
  — the two disagreed, and the measurement was the one that was right.
  Re-run: `T1` documented order (fraction, then macro CC) reads back **14-bit**;
  `T2` reversed order reads back **7-bit** and leaves the fraction standing, so
  the prefix really is consumed by the CC that FOLLOWS it and the order is not
  negotiable; `T3` a bare macro CC after a fraction was armed **consumes** it,
  so a stale prefix cannot bleed into somebody else's write; `T4` the value is
  still there 8 s later. What this buys is not the result, which was already
  known — it is that the result is now attached to a firmware version the app
  reads out of every dump, so *"re-run after a firmware update"* has a trigger.
  `probe_macro_lsb.py test`.

### AN EDIT DOES NOT ASSERT A WHOLE CELL, AND A TEST PROVED IT

- **AN EDIT DOES NOT ASSERT A WHOLE CELL, AND A TEST PROVED IT.** The engine
  held one `bool` per address while the mute was the only writable thing, and
  widening that to a whole `Cell` when the value and the step arrived is the
  obvious generalisation and is wrong. **Muting a cell whose VALUE has never
  been read means guessing zero for the value** — and the dump then comes back
  saying `formula X, muted` and the verify calls it a DISAGREEMENT. The device
  did exactly what it was asked; the expectation had invented a second claim
  nobody made. `test_a_dump_that_agrees_CONFIRMS` failed on the first run.
  So `patch_points.CellIntent` carries the cell it predicts AND `claims`, the
  fields it may be judged on: a mute claims `muted` (`matSetMute` explicitly
  does not touch what the cell holds), a value claims both (`set_cell` states
  both), and **a STEP claims NOTHING outside the one measured value class** —
  `ccTask` 88/89 is the DEVICE'S arithmetic, the only measurement is a
  fractional constant moving by 1/100, and predicting a formula letter's step
  would report `confirmed` against a value nobody compared. An intent claiming
  nothing always agrees and is never a confirmation; the panel says how many
  points it could actually judge.

- **...and `_judge_the_patch` COMPARED THE MUTE ALONE**, which was sufficient
  while the mute was all there was and is a hole the moment it is not: **a
  value commit that landed on the wrong cell leaves the mute of the cell you
  aimed at exactly as it was**, so a mute-only check reports `confirmed` by
  luck. It compares whatever the intent claimed now.

### AN UNCONFIRMED EDIT MUST BE DRAWN

- **AN UNCONFIRMED EDIT MUST BE DRAWN, AND EVERY OBJECT IN THE CHAIN WAS RIGHT
  WITHOUT IT.** Pressing MUTE sent three correct messages, a verify confirmed
  them, and the segmented control did not move — because `Matrix.selected.muted`
  read the cells a DUMP reported and this instrument acknowledges nothing, so
  there was no source for what the cell now held until the next configuration
  ~605 messages away. Nothing joined the write to the drawing.
  `Matrix._shown` is the join: `_cells` as the device described them with
  `_pending` laid over the top, and `PatchWrite.pending` carries **the whole
  outstanding set every time** rather than the last write, so the two copies
  cannot drift. **The BADGE deliberately does not get it** — `_publish_ribbon`
  is never fed from an expectation, because the badge is a claim about the
  STORED preset and an unconfirmed edit is not one.

- **...and the READBACK IS DEBOUNCED, which is what protects what is on
  screen.** `PATCH_READBACK_S` is 10 s from the LAST edit, so a run of taps
  costs one ~605-message configuration at the end rather than one apiece — and
  the correction arrives after the taps have stopped rather than repeatedly
  yanking the picture back to a dump taken before the last two. It DEFERS
  rather than giving up when a dump is already arriving or the recall gate is
  shut, and a preset change drops the whole expectation **and says so**, because
  the panel is drawing it.

### TWO EDITS TO ONE CELL MUST COMPOSE

- **TWO EDITS TO ONE CELL MUST COMPOSE.** `Engine.cell_now` reads the
  outstanding expectation first and the device's last word second. Reading the
  DUMP for the second edit would build it on a value the first has already
  replaced — a fault visible only as *"the second tap put the first one
  back"*, which reads as a touch problem rather than a state one.

### ch1_cc IS KEYED BY CC NUMBER TOO, so the macro banks collapse last-wins

- **`ch1_cc` IS KEYED BY CC NUMBER TOO, so the macro banks collapse last-wins.**
  The identical trap to the patch points above, sitting in the other half of the
  same decoder. CC 40–63 and 102–119 each arrive TWICE in a dump — once as
  m7–m48 behind prefix CC 86, once as m49–m90 behind prefix CC 97 — so
  `ch1_cc[40]` holds m49's MSB and m7's is simply gone, and all 48 of the CC 86
  prefixes collapse onto one key as well. It is harmless today only because
  nothing reads the extended macros. **In v2 this is fixed** — `Dump.macros` carries 1..90 as full 14-bit
  values, built off `haken.macro_address` so the bank boundaries are stated
  once. In v1 it stands, and anything reading v1's dumps must key by
  `(prefix, cc)` and walk the RAW messages: `values_from_dump` reads
  `dump.ch1_cc.get(spec.cc)`, which is the MSB alone, so it is structurally
  incapable of telling a 14-bit write from a 7-bit one. The prefix is also the
  only thing that says which bank a CC means — a bare CC 41 is m8 or m50
  depending on a message sent minutes ago.

### haken.set_macro(46) and set_macro(88) each emit ch1 CC 117 — the DSP ping

- **`haken.set_macro(46)` and `set_macro(88)` each emit ch1 CC 117 — the DSP
  ping.** Both resolve to 102 + 15, and `set_macro` has no guard of its own.
  `router.py` blocks CC 117 outbound on every channel, so wiring either one up
  would be a write that silently does nothing; anything BYPASSING the router — a
  probe script talking to rtmidi directly — really would send it, and the Osmose
  then silently disables `haken local control`. Enforce the refusal at the call
  site, as `probe_macro_lsb.py` does.

### macro_address refuses n < 7

- **`macro_address` refuses `n < 7`.** It resolves the extended macros only, so
  the six front-panel macros the surface actually draws are not addressable
  through it at all — they are plain CC 12–17, optionally prefixed by CC 86 like
  everything else. Anything resolving "macro n" across the whole 1–90 range has
  to handle i–vi itself.

### THE NAME ARRIVES ~1.4 s BEFORE THE PATCH DOES

- **THE NAME ARRIVES ~1.4 s BEFORE THE PATCH DOES, so anything computed FROM
  the patch cannot be computed when the name changes.** The two-bursts doctrine
  is usually about not APPLYING an announcement too widely; this is the same
  fact from the other side and it reads as unrelated. `PresetIdentity` fires on
  the ~20-message announcement and `Ribbon` on the ~650-message configuration —
  so `wiring._on_identity` runs with the OUTGOING preset's cells still in every
  model. The matrix editor's window is placed by `busiest_column`, and placing
  it there chose a column range for the sound you had just left, on every
  preset change, with nothing ever correcting it because `set_cells` must not
  move the window (the idle poll delivers one every ten seconds). **It fails
  entirely plausibly**: the columns are real and the cells in them are the new
  preset's, so the only symptom is a window somewhere unhelpful, which reads as
  "this preset has nothing much in it". The rule that comes out of it:
  **anything a preset change invalidates is dropped on the ANNOUNCEMENT;
  anything it has to RECOMPUTE waits for the configuration**, and a flag
  carries the intention between the two. The selection is the first kind and
  the window is the second.

- **...and the model test could not see it.** `test_matrix_editor` drives
  `Matrix.reopen()` directly, with the right cells already loaded — which is
  the one arrangement the live path never produces. `test_wiring.py` publishes
  the two events in the order the engine really publishes them, which is where
  a fault in the JOIN between two correct objects is visible at all.

### A dump answers the question that was asked before it started

- **A dump answers the question that was asked before it started.** The idle
  poll asks for one every ten seconds, a dump takes ~1.4 s, and browsing the
  preset list does not count as touching the panel — so a recall regularly
  lands inside a dump already on the wire. That dump describes the preset you
  just *left*: it put the old name and labels back over the panel, turned
  `READING DEVICE` off while nothing on screen was current, and armed the rate
  limiter against the config that did answer. `midi_link` drops a dump that was
  already being collected when the recall went out, and checks the rest against
  the name the database predicted for the slot.

### Anything that waits on the instrument needs a wall-clock backstop

- **Anything that waits on the instrument needs a wall-clock backstop.** The
  reading indicator is only ever put out by a dump, so a device that goes quiet
  mid-load would leave the panel claiming to be reading for the rest of the
  session — `SYNC_PATIENCE_S`, like `RECALL_SILENCE_S` before it. An indicator
  that lies once is not believed again.

- **...AND IT WENT OUT A FRAME BEFORE THE PATCH IT ANNOUNCED WAS BUILT.**
  `READING` means *what you are looking at is NOT CURRENT YET*, and
  `_apply_facets` DEFERS the patch build to the next tick — `patch_from_dump`
  is 9.42 ms on the Pi, ~150 ids grouped and packed. So the mark cleared inside
  the dump's own call stack and the panel spent the following frame showing the
  previous preset's patch with nothing saying so. Fixed 2026-08-03 by
  **sequencing through the deferral queue rather than by timing it**:
  `Scheduler.defer` is insertion-ordered and `patch-build` goes in first, so
  `reading-off` runs immediately after the build it waits on and no delay has
  to be guessed. It is self-correcting — `_publish_reading` reads the
  conversation's CURRENT state, so a dump that started in between publishes
  nothing — and CONDITIONAL, because an announcement defers no build and
  waiting unconditionally is how a fix becomes a lag. Five tests asserted the
  mark clears in the dump's own call stack; `Panel.after_the_build()` names
  what is being waited for, where a bare `tick()` reads as "and then some time
  passed", which is the sentence somebody deletes when a test starts failing.

- **...and IT WAS ELIDED TO `READING DEVI…` FOR THE WHOLE LIFE OF THE HEADER.**
  The lane's ceiling is `tempoButton.x - x - 12` = **152px** and `READING
  DEVICE` at 20px with 2.4 of letter spacing wants **190**. Nothing said so:
  **eliding is the BACKSTOP and it is silent by design**, since an elided
  message is visible where an overlap is not, and
  `test_the_scan_message_fits_without_being_elided` existed for the scan line
  and was never written for this one — which is the one that most needs it, at
  twice the size. `READING` alone is 101px. **`DEVICE` was the word carrying
  nothing**, the same argument the SCAN line already made one branch above when
  `SCANNING` would not fit.

### An empty slot does not blank the name

- **An empty slot does not blank the name** — the device answers with whatever
  was already loaded, so the slot looks occupied. `Scanner` compares a
  fingerprint of the whole answer.

### THE VENDOR'S .mid PRESET FILES ARE NOT WIRE TRAFFIC

- **THE VENDOR'S `.mid` PRESET FILES ARE NOT WIRE TRAFFIC, and `decode()` says
  nothing about that.** `ref/Haken Editor 1052/HE/Firmware/SysPresets/Osmose/`
  is 529 Osmose factory presets — the corpus this project spent its whole life
  without — and they are the Haken Editor's *archive* format. Hand one to
  `osmose.wire.dump.decode` and it returns an **empty `Dump`**: no exception, no
  warning, nothing anywhere saying the file was not understood. The differences
  are structural — `sData` is `0xDF` channel pressure with ONE byte per message
  rather than `0xAF` with two; a configuration id is the CC NUMBER rather than a
  stream-20 pair; the patch points are on **channel 15**, which the protocol
  does not otherwise use, at CC 102/103/104; and `ccMatVal` predates the A'..V'
  bank so every value above 22 is 22 low. Go through
  `scripts/archive.py`, which proves each rule against the presets held
  in both forms. **And an archive stores only what DIFFERS FROM DEFAULT**,
  so absence is silence and never a value — the exact inverse of a dump, which
  states all 72 ids every time. `docs/HAKEN_ARCHIVE_CORPUS.md`.

### grep 'HakenMidi.h' | head SILENTLY RETURNS NOTHING

- **`grep 'HakenMidi.h' | head` SILENTLY RETURNS NOTHING — THE PIPE IS HALF THE
  BUG, AND MY FIRST DIAGNOSIS OF THIS WAS WRONG.** Measured 2026-08-02, all
  four cells:

  ```
  grep -n 117 HakenMidi.h            6 lines      <- straight to the terminal
  grep -n 117 HakenMidi.h | head     NOTHING      <- piped, or in $( )
  grep -n 117 ref/derived/…h | head  3 lines      <- ASCII copy, piped: fine
  /usr/bin/grep -n 117 …h | head     3 lines      <- real grep, piped: fine
  ```

  It needs **both** conditions: this shell's `grep` is a wrapper around
  **ugrep**, not `/usr/bin/grep`, and it only loses its output when that output
  is piped or captured AND the file contains non-UTF-8 bytes. `HakenMidi.h` has
  exactly two — `0x93`/`0x94`, the cp1252 quotes around *"MPE Strike Value"* on
  one line of prose, in 108,416. Unpiped it is fine, which is why it is so easy
  to convince yourself the file is readable.

  **I FIRST WROTE THIS TRAP BLAMING "macOS grep" AND THE FILE'S ENCODING ALONE**,
  and an audit agent reported it did not reproduce — correctly, because it had
  not piped. Both observations were real and neither cause was. **The symptom
  was right and the mechanism was wrong, which is exactly the failure a trap
  exists to prevent** — a trap that names the wrong cause sends the next reader
  looking in the wrong place, and this one would have had them re-encoding
  files that were never the problem. `type grep` is what settles it.

  The consequence stands whatever the cause: **a negative concluded from a
  piped grep of that header is unsound method**, because it cannot tell
  *absent* from *swallowed*. It bit twice inside an hour: "the header has no
  favourites concept" (true, but not shown) and "CC 111 and CC 117 are not
  named in it" (**both are**). `scripts/ascii_vendor.py` writes
  `ref/derived/` and greps clean through a pipe. The originals stay byte for
  byte as Haken shipped them so they can still be compared against a fresh
  download; the script REFUSES any byte it has no mapping for rather than
  guessing, which is how it stopped on a Cycling '74 file that had nothing to
  do with this instrument.

- **...and CC 117 IS NOT `ccLoopDetect`, WHICH IS 82.** `haken.py` calls 117
  `LOOPBACK_PING` and this file called it "the DSP ping"; the header names
  neither. On **channel 1 CC 117 is `m46`/`m88`** — the macro, exactly as the
  `set_macro` trap below says — and on **channel 16 the vendor's own table
  writes it `(117)`, unnamed**, the convention it uses to distinguish *unnamed*
  from *absent*. The real loopback mechanism is **`ccLoopDetect` = CC 82, "also
  on *ch1*"**, which is the number seen drifting on both channels with nothing
  sent. **The RULE still stands and is a separate claim**: *never send CC 117
  to the Osmose, it silently disables `haken local control`* is behavioural,
  about the instrument rather than about the header, and nothing above touches
  it. The name was ours and it collided with a real vendor mechanism at a
  different number — the `pressure_glide` shape again, a wrong name that named
  something real.

### CC 114 IS THREE UNRELATED THINGS BY CHANNEL AND DIRECTION

- **CC 114 IS THREE UNRELATED THINGS BY CHANNEL AND DIRECTION, AND THE CORPUS
  HAD BEEN CARRYING TWO OF THEM UNREAD.** `cc_txUsg_rxDis` — the vendor's own
  name states the hazard. Ch16, transmitted: **processing usage, `32*dsp# +
  4%units`** (HakenMidi.h:901-2). Ch16, received: **a utility sensor-display
  MODE SWITCH**, so the reading is read-only by construction and `router.py`
  refuses 114 outbound on every channel beside 117 (there is a `ccTask` 114
  too, `matSendArrays` — a third meaning, untouched). Ch1: the macro
  `m43`/`m85`, twice per config dump, always 64. The claim to test was *"CC
  114 appears in no committed capture"* and it was FALSE both ways: the trio
  — one message per DSP, so the Osmose has THREE — rides in the preamble
  answering a recall WE send (`cc118, cc111=1, cc114 ×3, cc111=6, cc109`,
  before the announcement's first `ccStream`), and was invisible because
  `Dump.ch16_cc` is keyed by CC number — the `ccMatVal` collapse, third
  occurrence, so `dsp_usage` is a FIELD and no old snapshot can answer
  retrospectively. **A front-panel change and an idle-poll answer carry
  none, measured across the corpus** — the trigger is OUR recall — so a
  session worked from the instrument's own panel never has a reading, and
  the field stays empty rather than an invented zero. (Until 2026-08-06 this
  fed a 2px header hairline that drew NOTHING for no-data and an empty track
  for zero; the owner asked for the bar removed that day — display only, see
  CLAUDE.md's GLOBAL NAVIGATION entry.) Deliberately not snapshotted: a load
  is a moment, not preset state.
  **...and NO COLLECTION CAN HOLD IT, so the live path reads the wire**: a
  recall opens no capture, a volunteered collection opens ON the
  announcement's first `ccStream` — two messages after the trio — and the
  solicited captures carry no trio at all, so a Dump-only implementation
  passes every corpus test and never observes a live reading at all.
  `Engine._on_message` reads the CCs as they pass; the tick publishes.
  `tests/test_dsp_usage.py`, `docs/OSMOSE_MIDI_PROTOCOL.md` § The DSP load.

- **...and AN ARCHIVE PACKS SEVERAL CONFIGURATION IDS INTO ONE BYTE, which
  read for a year as "the id numbering moved".** The channel-15 bytes are
  `s_Mat_Poke` parameters in the ordinary 10.52 numbering, one to three of them
  per byte — an archive is the DSP's *compressed* preset storage, and the
  header says so at :391. `docs/HAKEN_ARCHIVE_CORPUS.md` §4.2 concluded instead
  that the corpus used a firmware-7.x id table, refused to name twenty-four ids
  on the strength of it, and asked the next reader to go and find that table in
  `Haken Editor.maxpat`. **There is no such table.** The three symptoms all had
  the simpler cause: `98 = 53` is `idOscFilTyp4` 5 with `idOscFilOpt4` 3, and
  the device's own dump of that preset reports id 75 = 5 and id 80 = 3 — **it
  agreed the whole time, and the comparison was made against the wrong id
  numbers so the agreement was invisible.** A renumbering moves an id; it does
  not merge two parameters. The other half of the 7.x story — the `ccMatVal`
  shift of 22, because the A'..V' bank arrived at 10.30 — is real and unchanged;
  both hold at once, because the VALUE encoding moved with the firmware and the
  LAYOUT is a property of the format.

- **...and WHAT SETTLED IT WAS SIX PRESETS SITTING IN `tests/fixtures/corpus/`
  ALL ALONG.** `alenvers`, `algo call`, `altersaw`, `ambiant analog 1` and
  `anatolianpad` are bank 30 programs 7–10 and 30:15, they are ALSO five of
  Haken's 529 archives, and nobody had ever asked what those slots are
  *called*. A wire dump states all 72 ids and an archive states only
  differences, so each pair is an unambiguous answer per byte: **156
  comparisons, 156 agreements.** `scripts/verify_archive_ids.py` re-runs
  it. Fifteen of the twenty-four are named now; nine are not, and **four of
  those nine are ids Haken does not name either** — `SSL_Mat_Poke` writes them
  `(66) (67) (68) (69)`, and an id the vendor writes as its own number in
  parentheses is a POSITIVE finding that closes the question rather than a gap.
  The general shape: *a corpus of files and a corpus of captures are only two
  sources while nothing joins them, and the join here was a filename.*

- **...and THE VERIFIER'S FIRST RUN CAUGHT A CONTAMINATED CAPTURE, which is the
  half worth keeping.** The corpus holds FOUR complete dumps calling themselves
  `alenvers`. Three are identical; the fourth is `poll-recall-collision` burst
  0 — the fixture that exists to demonstrate exactly this — and it carries
  `idMiddleC` 72 and `idReciType` 6 where the other three say 60 and 1, which
  is another preset showing through. Iterating the scenarios in one order
  picked the three and in another the one, so the alignment was a coin toss
  that happened to land right the first time. It settles by MAJORITY now and
  names the outlier. **A capture keyed by the preset it names is not
  necessarily a capture OF that preset** — and the vendor's file sided with the
  three, which is the corroboration nothing else could give.

- **...and `archive.py` POKED id 39 AS `idPoly` with "do not read it as Poly"
  written directly above the line.** Every decoded archive carried a
  `Dump.matrix[39]` that `matrix_names` labels `Poly`, for as long as the file
  has existed. Six pairs now say the archives hold 66 where the device reports
  3 or 4. **A caveat in a comment does not reach a reader of the data** — if a
  value must not be believed, do not put it where believing it is the default.

### A VENDOR TABLE SAYS WHAT IS DOCUMENTED; THE VENDOR'S OWN FILES SAY WHAT IS…

- **A VENDOR TABLE SAYS WHAT IS DOCUMENTED; THE VENDOR'S OWN FILES SAY WHAT IS
  SHIPPED, and the second is the stronger source.** 33 library rows carry a
  `C=` tag code that is in NEITHER of Haken's two tables — `OG` x17, `TO` x10,
  `SC` x2, and four singletons — and `check_tags_against_vendor.py` had
  confirmed the table against both, so the natural reading was that the 33 are
  decode faults: a dropped byte, an author's name leaking out of `A=`. **Five
  of the seven codes are in Haken's own shipped Osmose factory presets**, byte
  for byte, in 13, 9, 2, 1 and 1 of the 529 archives. `OG`/`TO`/`SC`/`BF` are
  an Expressive E extension the tables were never updated for and are now
  `tags.py`'s `Extension` group — **named by their code and grouped by their
  PROVENANCE, because neither meaning nor group is known**: they sit among
  Character codes in all 30 rows (17 + 10 + 2 + 1, none carrying two;
  30 + 3 singletons is the 33), and the `C=` list is not in the vendor's own
  CatsColl order (289 of 529 sorted), so position proves nothing.
  `check_tags_against_vendor.py --corpus`.

- **...and `FG.Bonneau` IS THE VENDOR'S OWN MALFORMED TEXT, so "fix the parser
  so the author cannot bleed into the tag list" fixes the wrong end.** `opeal`
  has an empty author AND an author-shaped tag code, which is exactly what a
  parser dropping an `A=` looks like. `opeal.mid` ships
  `C=CL_FG.Bonneau\nG.Bonneau` — the credit run into the tag list, the `A=`
  gone — read straight out of the `s_ConText` bytes before anything of ours
  touches it, and the Osmose transmits the control text unaltered. **The test
  any offline repair to this library must pass is "would the next recall put it
  back?"** — and a repaired `opeal` fails it, where the two announcement stubs
  pass it, which is the whole difference between the two cases.

- **...and ABSENCE FROM THE CORPUS IS SILENCE ABOUT THE PRESET, not a verdict
  on the code.** The other two singletons — `N` on `mascade`, `A` on `synky` —
  are absent from the archives *because their presets are*: 81 library presets
  are Expressive E's own additions and are not in Haken's factory set at all.
  Left alone. What is suggestive and is not proof: the library holds `synky`
  twice and the two reads disagree by exactly that character — placed
  `CL KY A AN`, addressless `CL KY AN`. `recheck_tags.py` is the hardware
  confirmation and has never been run.

### TWENTY-FOUR STREAM-20 IDS WORE STREAM-24 NAMES

- **TWENTY-FOUR STREAM-20 IDS WORE STREAM-24 NAMES, AND THE HEADER SAID SO ALL
  ALONG.** `gen_matrix_names.py` (retired 2026-09-29 for
  `scripts/gen_haken_header.py`, which parses the whole file into its
  sections) harvested the `s_Mat_Poke` block from its banner to the END OF
  THE FILE. `s_Kinet_Poke` follows it — a stream of its
  own, number 24 — and numbers from zero, so it filled every gap in the
  stream-20 table: ids 0, 8, 17..34, 37, 38, 43 and 47 came out `id_k_P`,
  `id_k2_nn`, `id_k2_not5`. **The vendor writes all twenty-four as `(n)`**,
  which is how `SSL_Mat_Poke` says *this id has no name* — so every one was a
  confident wrong answer where the honest one is a number, and
  `matrix_view.py` grew a `BANK PROPERTIES` group of spring constants and
  masses to hold them. `s_BiqSin_Poke` and `s_Conv_Poke` sit below the kinetic
  block and would have done the same to whatever it left over. **Invisible on
  the panel** because no wire dump carries any of the twenty-four — and LIVE in
  Haken's own shipped presets, which state id 43 in ten of the 529 and id 47 in
  ninety-one. Same shape as `pressure_glide`: the names were real names for
  real things, just not for these ids. The generator now stops at the
  `s_Kinet_Poke` banner and refuses any `id_*` name in the matrix table, which
  catches it from the other side if the banner moves.

- **...and A TEST CAN KEEP ITS NAME AND LOSE ITS MEANING IN THE SAME COMMIT.**
  `test_a_group_with_nothing_reported_does_not_render` asserted `"BANK
  PROPERTIES" not in captions`. Deleting the group made it pass trivially — a
  caption that does not exist is absent from every list — so a test written to
  prove the empty-group rule became a test that proves nothing, silently, in
  the change that removed its subject. It names a group that still exists now.
  **Any assertion of the form "X is not in the output" dies quietly when X
  stops being possible**; pin that X is still a thing the code could emit.

### THE VENDOR'S HakenMidi.h IS NOT UTF-8

- **THE VENDOR'S `HakenMidi.h` IS NOT UTF-8, AND `grep` RETURNS NOTHING FOR IT
  WITHOUT SAYING WHY.** Two bytes in 106 KB — the smart quotes around "MPE
  Strike Value" — make BSD grep treat the whole file as binary, and it exits 0
  with no output and no message. **Every negative concluded from a grep of that
  file is worthless**: *"this id is not named"* and *"there is no table for X"*
  come out identical to a real absence. `grep -a` works, `LC_ALL=C sed` works,
  `awk` at least errors. `ref/derived/…/HakenMidi.h` is an ASCII copy differing
  in exactly those two bytes, same length and same line numbers, so line
  citations carry across. For anything structural, read the bytes and decode
  with `errors="replace"` — and note the general form, which is not about this
  file: **a tool that reports "no matches" and a tool that reports "I declined
  to look" are indistinguishable at the exit code.**

### CC 9 IS ccMonoSwitch, AND THE PLAYING PAGE DREW IT AS pressure_glide FOR THE…

- **CC 9 IS `ccMonoSwitch`, AND THE PLAYING PAGE DREW IT AS `pressure_glide`
  FOR THE WHOLE LIFE OF THIS PROJECT.** The vendor's shipped header names it a mono
  footswitch that enables the mono interval; 529 factory presets say the same thing
  from the other direction — CC 9 is set by 133 of them and takes two values in
  129, 127 (91) and 1 (38), which is a switch and not an amount, and 126 of the
  133 also set poke 48 `idMonoInt` to a musical interval. **The wrong name
  survived because it named something REAL**: pressure glide is an Osmose
  feature and an Osmose menu item, so nothing about the label looked like a
  mistake. Fixed 2026-08-02 — `mono_switch` and `mono_interval`, and the widget
  (`segmented`) and category (`routing`) were already right, so the label was
  the whole of the fault. **The rename crosses THREE files and only one of them
  raises**: `osmose.yaml` plus BOTH copies of `probe_results.yaml` (repo root
  and beside osmose.yaml), and a probe key naming nothing does not error — the
  tier-B control is DROPPED from the surface in silence.
  `test_shipped_probe_results_promote_every_entry` is what catches it.

- **...and AN OPTION NAMES THE VALUES IT MEANS, NOT THE ONE IT WRITES.**
  `ScaleSelect.index` matched by `===`, so the 42 of those 133 presets holding
  a value neither option named — `{1: 38, 8: 1, 60: 2, 64: 1}` — got the
  caliper parked on index 0 and **"Off" bracketed while the switch was
  engaged**. Fixed 2026-08-02 with `Option.matches`: additional device values
  an option SELECTS, where `value` stays what a tap WRITES. **A list and not a
  shape**, and that is the whole decision — `nonzero` and a range both read as
  obviously right and both claim 8, 60 and 64, which nobody has measured.
  The corpus separates them and no rule of shape could: **1 and 127 each travel
  with a musical `idMonoInt` (36 of 38, 90 of 91); 8, 60 and 64 travel with
  none, 4 of 4**, and the switch's documented job is to enable that interval.
  `fat model d` closes it from the other direction — the one preset held both
  as a vendor archive and as a capture off this instrument, agreeing byte for
  byte on the control text and all 25 patch points, **disagrees on exactly this
  field: archive 127, wire 1, `idMonoInt` 12 in both**. So the two are one
  state and the four stragglers are not evidence of anything.
  `tests/test_offscale.py`, `docs/WHAT_IS_ADJUSTABLE.md` §2.

- **...and "NO OPTION NAMES THIS" IS A STATE THE CONTROL DRAWS.** The caliper
  is a claim about WHICH option, so when there is none there is no caliper —
  and in its place, in the arch's own lane, the raw number and the words `NOT
  ON THIS SCALE`. **It is not `staleValues` and must not be folded into it**:
  stale means *we do not know yet* and the reading comes back when the device
  answers, this means *we know exactly what it holds and this scale has no name
  for it*. Hiding it would throw away the only fact there is. The notice is
  hidden WHILE stale for the mirror reason — the number on screen then belongs
  to the preset just left, and captioning it would assert something about a
  preset that is no longer loaded. **Every segmented control can reach this
  state**, and `fx_algorithm` was written up here as the one to watch: the wire
  captures all report a `reci_type` in 0..3, but the 529 archives carry 61 and
  64..69 in 262 of the 325 presets that state it.

- **...and THAT WARNING WAS FALSE, from files that could not have settled it.**
  `idReciType` in an archive is the documented 0..6 with a FLAG BIT above it,
  not 7.x-era numbering. `HakenMidi.h`:1338 gives `R_mask = 0x7` — placed above the
  last type for the firmware's switch — so the firmware masks it exactly
  the way our decoder now does, and two presets held in both forms measure it:
  archive 65 against the device's `idReciType` 1, archive 67 against 3. Nothing
  on the WIRE can carry 64..69. **The alarm was raised from the vendor's files
  alone, which cannot tell "a value the device sends" from "an encoding the
  file uses"** — and six of those files are also captures in
  `tests/fixtures/`, so the thing that would have settled it was already
  committed. `NOT ON THIS SCALE` is right and stays; the control that exercises
  it first is not this one.

### A UNIT THIS PROJECT CANNOT SOURCE IS WORSE THAN NO UNIT

- **A UNIT THIS PROJECT CANNOT SOURCE IS WORSE THAN NO UNIT, and `eq_freq`
  shipped one that was out by half for the whole life of the display
  mechanism.** It declared `scale: log, from: 120, to: 15000` on the note
  *"the manual gives the range as 120 Hz - 15 kHz; frequency is perceived
  logarithmically, so the readout interpolates that way."* The first clause is
  `HakenMidi.h`:504 and gives the **endpoints and nothing else**; the second
  was ours. **At raw 64 the panel said 1.3 kHz and the Haken Editor says
  2 kHz.**

  What makes it worth a trap is how invisible it was. **The endpoints agreed**,
  so every spot check passed; `test_log_scale_midpoint_is_geometric_not
  _arithmetic` asserted `sqrt(120 × 15000) ≈ 1342 Hz`, which is correct
  arithmetic about a curve this project invented and **made the invention look
  checked**. *A test can be right about the code and say nothing about the
  instrument.*

  **The Editor never computes a frequency for CC 84 at all** — its readout is
  nine landmark labels on a strip scrolling linearly in the raw value, with no
  `scale`/`expr`/`pow`/`log`/`table` anywhere on that CC's path. So the vendor
  asserts POINTS and no curve, and `scale: anchors` now states the nine and
  hits every one exactly, interpolating only between them. **The shape of the
  declaration is the shape of the evidence**, which is the transferable part:
  when a source gives you landmarks, do not fit a curve through them and then
  forget which of the two you had.

  The rest of the surface is `docs/KNOB_UNITS.md`: three parameters carry a
  unit and nine carry none, and the nine are a POSITIVE finding — the Haken
  Editor draws every one of them as a bare 0..127 with no numerical style, and
  the two places in the whole Editor that DO append a unit compute it first
  (`440·2^((n-69)/12)` into `%3.1f Hz`, `-int(48(1-v/126))` into `append dB`).
  **When Haken mean a unit, they say it.** That is what makes "no unit" here a
  measured negative rather than a search that stopped.

- **...and `id: on` IS A BOOLEAN.** YAML 1.1 resolves a bare `on`/`off`/`yes`/
  `no`, so `mono_switch`'s two option ids were `True` and `False` from the day
  they were written — the *labels* beside them were quoted and the ids were
  not, which is the tell. Nothing read them, so nothing failed; the first
  `alt_label: { when: mono_switch, is: on }` would have compared the string
  `"on"` against `True` and been quietly false for ever. The loader now refuses
  a non-string option id, and refuses an **unknown key** on an option as well —
  those used to be ignored, so `mathces: [1]` was a control that silently kept
  the fault the key was written to fix.

### Preset names cannot be read in bulk

- **Preset names cannot be read in bulk.** Proven, not assumed: `sysToMidi`
  answers, but what it brackets is analysis slots, all empty.

### THE KEYBOARD ARRIVES ON BOTH PORTS

- **THE KEYBOARD ARRIVES ON BOTH PORTS, DIFFERENTLY, AND THE HAKEN ONE SENDS NO
  VELOCITY AT ALL.** This file said "the keyboard arrives on the HAKEN port, not
  the play port — measured", and the measurement was real but the conclusion was
  half of one. Four captures on 2026-08-02, two ports x two global modes, of
  somebody actually playing:

  ```
                    Haken 28:1                Play 28:0
  MPE mode      ch 2-13, vel 127 fixed    ch 2-16, vel 5..127 (40 values)
  classic MIDI  ch 2-13, vel 127 fixed    ch 1,    vel 10..127 (47 values)
  ```

  **The PORT decides velocity; the MODE decides only the play port's layout.**
  `External MIDI Mode` does not reach the Haken port at all — it is 2-13 either
  way. And the two ports do not even use the same MPE zone: Haken takes twelve
  member channels, the play port fifteen.

  Three consequences. **"Is somebody playing" is still decided by message TYPE
  rather than by port** — that part stands, and matters more now that both ports
  carry notes. The old contradiction is settled: the protocol table's 2-15 and
  the recall captures' 1-12 were each describing a different port. And the
  third RESOLVED on 2026-08-03: the keys transport was `discard=True` — the
  app drained the only source of real velocity this instrument produces —
  until the voice lane drew velocity, which is the exact moment the flag's
  own comment named as the bug. **The play port is PARSED now and routed to
  `Keyboard.strike`, the velocity donor, and NEVER to the voice decode**:
  the two ports announce the SAME keypress on channels they allocate
  independently, so feeding both into one per-channel decode would draw
  every note twice and cross-wire the expression of any two notes sharing a
  channel NUMBER across the wires. The join is by NOTE NUMBER inside
  `STRIKE_WINDOW_S`, reaching back when the Haken half drains first in the
  same poll; a voice with no correlated strike keeps
  `Voice.velocity_known=False` and the drawing falls back to pressure — the
  wire's constant 127 must never be drawn as a measurement.

- **...and NEITHER PORT IS A SUPERSET OF THE OTHER, which the velocity table
  hides.** "The play port has real velocity" reads as *the play port is the
  better one*. Count the control changes in the same four captures and it is a
  trade:

  ```
  keyboard-mpe-haken       cc 74 x1446, cc 87 x6346, cc 82, cc 111
  keyboard-classic-haken   cc 74 x2105, cc 87 x5103, cc 82, cc 111
  keyboard-mpe-play        cc 74 x1875   <- no cc 87 anywhere
  keyboard-classic-play    (none at all) <- no cc 74 either
  ```

  CC 87 is `ccFracXYZ`, the 14-bit fraction that PREFIXES the value it refines.
  It is on the Haken port in both modes and on the play port in neither, so **Y
  and pressure are 7-bit there** — the Haken port is the only place this
  instrument's full expression resolution exists. And `classic MIDI` on the
  play port sends no control change whatsoever: notes, channel pressure and a
  little bend on channel 1, which is plain MIDI 1.0 and exactly what asking for
  classic MIDI ought to mean. **The Haken port carries EXPRESSION and the play
  port carries VELOCITY**, so an application wanting both has to open both —
  and as of 2026-08-03 it does: the trap above records the routing.

- **...and the RELEASE carries velocity on the same port the strike does**, which
  kills the tempting reading. If the Haken port's fixed 127 were about how the
  keybed measures a STRIKE — it senses pressure rather than hammer speed, so it
  might — the release would be free to vary. It is 0 in all 305 Haken-port
  note-offs, where the play port spreads it over 30 and 42 values from the same
  hands. Whatever the port is doing, it is doing to velocity as a whole.

### THE OSMOSE CAN BE PLAYED OVER MIDI — on the HAKEN port, and it ANSWERS

- **THE OSMOSE CAN BE PLAYED OVER MIDI — on the HAKEN port, and it ANSWERS.**
  Four plain channel-1 note-ons at velocity 127 sound, confirmed by ear twice,
  and the engine echoes each back as a complete MPE gesture on a member channel
  it chooses:

  ```
  -> 90 3C 7F                    channel 1, note 60, velocity 127
  <- D6 7F     ch7  chan pressure 127     the EXPRESSION comes first
  <- E6 00 40  ch7  bend centre
  <- B6 4A 40  ch7  cc 74 slide centre
  <- 96 3C 7F  ch7  note ON 60 127        ...then the note
  ```

  Four notes go to four different channels and the set varies per run, so this
  is the sound engine allocating rather than a wire loopback.
  `scripts/probe_standard_midi.py notes --to haken`, which judges itself
  off the echo and looks for OUR pitches on a channel we did not send on — "did
  anything come back" would be satisfied by the heartbeat.

- **...and THE PLAY PORT DOES NOT TAKE MIDI IN**, which is the useful half of
  the result because the hypothesis was well founded. `classic MIDI` on the
  play port *transmits* plain MIDI 1.0, so it looked like the obvious place to
  send plain MIDI. Four notes at velocity 100 and again at 127, in classic
  keyboard mode, with somebody listening: **silence**, and nothing back on
  either port. In hindsight the shape is plain — **the play port is the
  KEYBED'S OUTPUT and the Haken port is where the ENGINE LISTENS** — and it is
  the same lesson the velocity finding taught from the other direction: the two
  ports are not two views of one instrument.

- **...and "IT CANNOT REPORT X" WAS INFERRED FROM CAPTURES IN WHICH NOTHING
  ASKED IT TO.** `probe_standard_midi.py`'s first docstring said in capitals
  that most of this could not be measured from Python — *"if a note lands the
  instrument makes a sound and nothing comes back to say so; the Osmose reports
  its keybed, not its voices"*. Every word of the evidence for that was a
  capture of somebody PLAYING, where it is true. For a note we INJECT the
  device confirms in six messages on the same port. Ears were still what
  settled the first run and what caught the play port's silence — a port that
  says nothing cannot be listened to — but a second run needs nobody.

- **...and THE ENGINE ALLOCATES ONTO CHANNEL 16, the configuration channel.**
  Across three runs the echoed voices took channels 5, 6, 7, 8, 10, 11, 14, 15
  and **16** — above anything the keybed has ever sent, which is 2–13 in both
  modes. So `docs/OSMOSE_MIDI_PROTOCOL.md`'s "members are 2–15" describes what
  the ENGINE can allocate and the recall captures' 1–12 describes the KEYS, and
  this is the first evidence for the top of that range. **`core/keyboard.py`
  already handles it, and the reason is instructive**: it excludes exactly one
  status byte on `CH_CONFIG` — poly key pressure, which is `sData` — so a
  note-on, a channel pressure and a CC 74 on that same channel are read as the
  voice they are. Excluding the whole channel would have read as the safe,
  conservative choice and would have silently dropped one voice in every eight
  the moment this application played a note. It was not obviously better when
  it was written. `test_THE_ENGINE_CAN_ALLOCATE_A_VOICE_ONTO_CHANNEL_16`.

- **...and CC 74 REACHES THE VOICE TOO, so all three MPE dimensions travel
  down channel 1.** It was the last one left untested and deliberately so:
  channel 1 is the CONTROL channel, the published CC list is not exhaustive,
  and an unallocated CC there may be an undocumented parameter. Tested properly
  on 2026-08-02 — a full configuration before, one `ch1 cc74 = 127` with no
  note sounding, a full configuration after, **every field compared** — and
  nothing moved beyond the floor. Then with a note down: the voice landed on
  channel 12 and cc 74 was echoed there, 127 then back to 64.
  **Note the BOUND on the negative**, because it is the interesting part: a
  dump reaches the values, the ten pokes, the matrix, the patch points and both
  texts, and `ch1 cc74` is not among the 86 channel-1 CCs a dump states — so a
  parameter outside all of those would have been invisible to the method. "It
  wrote nothing a configuration carries" is a smaller claim than "it wrote
  nothing", and only the first was measured. `probe_standard_midi.py cc74`.

### THIS FIRMWARE DOES NOT ANSWER EITHER OF MIDI'S OWN RPNs

- **THIS FIRMWARE DOES NOT ANSWER EITHER OF MIDI'S OWN RPNs — 0 and 6 — WHILE
  THE HAKEN POKE FOR THE SAME PARAMETER WORKS.** RPN 0 (pitch bend sensitivity)
  at 12, 24 and 48 semitones moved the echoed deflection not at all; RPN 6 (the
  MPE Configuration Message) narrowing the zone to four members put voices on
  channels 6, 7, 10, 12 and 13. **The decisive evidence for the MPE one is not
  that the channel set changed** — allocation is dynamic and the same eight
  notes take different channels every run, so a DIFFERENT set says nothing
  whatever. It is voices landing OUTSIDE the zone that was asked for.
  And a silent result here is a real negative rather than a dead connection:
  the owner confirmed by ear this session that an injected note sounds, and the
  notes in the very same run came back allocated.

- **...and "CONFIGURATIONS EITHER SIDE SHOWED NOTHING WRITTEN" WAS UNSOUND FOR
  RPN 6, and the probe printed the refutation in the run that produced it.**
  This entry used to carry that sentence for both RPNs. `probe_standard_midi.py
  mpe` ends with *"nothing beyond the floor moved — **the zone is not part of
  the configuration a dump carries, so a dump cannot confirm the restore** and
  the echo above is the only thing that can"*. **A dump that cannot carry the
  zone cannot show the zone unchanged** — the `getattr` shape, where an absent
  field answers *empty* and the two are different answers. So RPN 6's negative
  rests on the ECHO alone, and so does its restore, which the probe states as a
  BELIEF: there is no read path for the zone, so *"put it back to 15 members"*
  assumes the lower zone was the full one. The `RPN 6 = 15` row in the protocol
  doc's table is that put-back and not a third data point.

- **...and THE TWO NEGATIVES ARE NOT THE SAME STRENGTH, which one bullet naming
  both hid.** RPN 0's is nearly closed and RPN 6's is not.
  **RPN 0**: the observable was proved LIVE in the same session, on the same
  preset, through the same echo — `bendpoke` walked `id40` across nine values
  and the echo went 43 → 1365, three points predicted from the other four and
  landing to the unit. So the parameter RPN 0 addresses is one this instrument
  has, exposes and lets you change, *by another route in the same run*, and the
  standard message did not move it. The residue is two narrow things: the RPN
  went out on **channel 1 only** (`send_rpn` hard-codes `0xB0`), and the echo
  reports `sent × R_in / R_out` with `R_out` assumed 48 — so a write into
  `R_out` would also have read flat. Neither is worth a run.
  **RPN 6**: judged purely on where the engine ALLOCATES. A firmware honouring
  it for how it RECEIVES on member channels would be invisible. What would
  settle that is a person at the keybed — `capture_corpus.py keyboard` on both
  ports either side of one RPN 6 — because the MCM's other half is a
  controller's TRANSMIT zone, and that is the same read path `External MIDI
  Mode` has and the same reason it cannot be observed with nobody there.
  **The general form, and it is the `cc74` rule from the other side**: *"it
  wrote nothing a configuration carries"* is a smaller claim than *"it wrote
  nothing"* — and where a BEHAVIOURAL observable exists, name it, name what it
  cannot see, and say whether anything proved it was live.

### THE FACTOR OF 8 WAS THE PRESET'S OWN BEND RANGE, and it is stream-20 id 40

- **THE FACTOR OF 8 WAS THE PRESET'S OWN BEND RANGE, and it is stream-20 id 40.**
  This file and the protocol doc both recorded an unexplained constant: a
  channel-1 bend of +4096 echoed as +512 on the member channel, one sixteenth,
  with no mechanism and a warning not to quote it as a bend range. Measured
  across nine values of `BendRange` (id 40) on 2026-08-02, each poke CONFIRMED
  BY A DUMP before its echo was believed:

  ```
  id40    95    96    97   107   111   117   127     107 = as the preset ships
  echo    43    43    85   512   683   939  1365     of 8192, sent +4096
  R_in   0.5*  0.5   1.0   6.0   8.0  11.0  16.0     semitones   * clamped
  ```

  The engine reads a channel-1 bend at **`max(0.5, (id40 - 95) / 2)` semitones**
  and reports the member channel at ±48. The preset held 107 = ±6, and 48/6
  is 8. **97, 111 and 117 were PREDICTED from the other four and came back to
  the unit** — which is what turns a curve into a formula, and is worth more
  than any of the individual points. The only number not measured is the ±48;
  it is what the instrument announces about its own members and what
  `BEND_RANGE_SEMITONES` already assumed, and every point landing on an exact
  HALF semitone is the evidence that it is right.
  **So the 8 belonged to the PRESET rather than to the instrument**, which is
  exactly why it read as a constant nobody could derive — every recall changes
  it and nothing on the wire mentions it. `BendRange` is under `PresEnc`, so
  this is `Pedal2` again: verify across a recall, not across time.
  **Still ear-only, and NOT RUN**: whether the note SOUNDS at that range. Set
  id40 = 127, hold a channel-1 note, bend fully, listen for sixteen semitones
  rather than six.

- **...and BOTH NUMBERS ABOVE ARE HALF WHAT THEY SHOULD BE, which is why the
  formula still worked.** The entry names ±48 as *"the only number not
  measured"*, and that is exactly the hole. **ONLY THE RATIO `R_in / R_out` WAS
  EVER MEASURED**, so halving both sides is invisible to every one of the seven
  points and to all three predictions. Two vendor sources put it the other way,
  found 2026-08-03 with no instrument:

  ```
  HakenMidi.h:1231-6   maxBendRange = 96 — the maximum is always used internally,
                       whatever ccBendRange says; values above 96 select MPE+
                       ch1's bend range;  #define ch1Bend(b) MAX(1,(b)-96+1)
  Haken Editor umenu   1..7, 12, 24, 36, 48, "96 (maximum)"  |  "96 : 2
                       (MPE+ : ch1)", "96 : 5", "96 : 7", "96 : 12"
  ```

  Put `R_out = 96` in and every measured point becomes an exact INTEGER equal
  to `ch1Bend(b) = b - 95` — 1, 1, 2, 12, 16, 22, 32 — with no factor of a half
  anywhere and the clamp coming from the vendor's own `MAX(1, …)`. The 0.5s
  were an artefact of the assumed denominator.

  **AND THE PARAMETER MEANS TWO DIFFERENT THINGS EITHER SIDE OF 96**, which no
  single readout can carry: at or below 96 the value IS the bend range in
  semitones (the cookbook's *"Set Bend Range = 12, 24, 36, 48 or 96"*, and
  `ocean triggs` 12 and `vbrass 1` 24 are two archives that do exactly that);
  above 96 the members stay at 96 and channel 1 gets `v - 95`. The Editor draws
  that as a PAIR, `96 : 12`, which is what 348 of the 350 archives that state
  it are saying when they hold 107. **The panel reads the MEMBER half, clamped
  — `min(v, 96) st` — as of 2026-08-03, by the owner's request**: §5's "no
  display" is overturned IN the doc rather than rewritten, and the
  load-bearing property is that a clamp can never claim MORE member bend than
  the instrument gives, where the naive identity would over-read by up to
  31 st across the region the factory 107 lives in. Above 96 the hub pins at
  `96 st` while the arc keeps travelling; the ch1 half is deliberately
  unstated — a hub holds one number, and the pair's five glyphs elide against
  a chord the sweep already measured failing at four. `Display.cap` is the
  mechanism, the vendor's own `maxBendRange` as a declaration — **linear
  scale only, because `anchors` structurally cannot hold a flat span** (its
  landmarks are evenly spaced, strictly ascending, geometrically
  interpolated, all three by the shape of `eq_freq`'s evidence). The
  Editor's sixteen-option menu remains the open widget question.

  The general shape is the one to carry: **a measurement of a RATIO does not
  fix either of its terms**, and a formula that predicts correctly is evidence
  about the ratio and about nothing else. Ask what the denominator was, and
  whether anybody measured it.

### A DUMP DOES NOT SAY WHICH SLOT IT CAME FROM

- **A DUMP DOES NOT SAY WHICH SLOT IT CAME FROM, so anything that MOVES the
  preset has to find its way home through the tracked export.**
  `probe_standard_midi.py bank` reads the loaded preset's name off a
  configuration, looks it up among the export's **placed rows only** — 61 of
  the 670 carry no address and every one shares its name with a row that does —
  and refuses to send anything at all unless exactly one matches. Bank select +
  program change on channel 1 works, the device announces a recall we send, and
  `CC 32` alongside it changed nothing.

- **...and `ccBankL` IS RETIRED ON THIS DEVICE, so "untested above program 128"
  was a question about the wrong instrument.** This file, the protocol doc and
  the probe all justified the byte the same way — the header calls it *"optional
  preset# MSB"*, so zero is right under 128 and whether it reaches 128+ is
  untested — and `TODO.md` carried that as an open item. **The header's sequence
  is `ccBankH CATEGORY; ccBankL presetHi; progChg presetLo`**, so it is the high
  bits of a preset number *within one of Haken's 91 tag-named categories*, and
  **the Osmose does not use categories at all**. `Osmose Preset Cookbook` p.596:
  *"Categories are no longer supported … CC32 is no longer used"*, and
  *"CC30..CC89 – 60 Factory Preset Banks (5 used now) / CC90..CC127 – 38 User
  Preset Banks"*. Measured rather than taken on the vendor's word: Haken's
  cat33 is `EM` and **zero** of bank 33's 128 presets carry that tag, cat30 is
  `DY` and two of bank 30's do. `docs/VENDOR_DOCUMENTATION.md` §1.5 had already
  written down that *"the two schemes collide in the same CC"* — **the
  correction was in this repository before the open item was**, which is the
  part worth keeping: a Continuum reading of a Haken header is the default
  failure mode here, and the vendor doc exists to catch it.

- **...and NOTHING ON THIS INSTRUMENT IS ADDRESSED ABOVE PROGRAM 127**, so the
  byte has no destination either. Off `preset_database.json`, no instrument:
  banks 30–33 are 128 placed each, bank 34 is 97 then 31 empty, and the 609 are
  **two alphabetised runs** — `30:0 'abyss lands' .. 34:16 'zenpercs'` is
  **exactly Haken's 529 shipped archives, 529 of 529 by name**, then
  `34:17 'bitcrush keys' .. 34:96 'vorelso'` is the 80 of Expansion 01, none of
  which is among them. **The load-bearing observation is the CROSSINGS, not the
  ceiling**: `PROGRAMS_PER_BANK` is 128 and `all_slots` generates `range(128)`,
  so *"every bank tops out at 127"* is a property of the RECORDER — the clock
  trap again. What is the vendor's own choice is that the alphabet runs straight
  out of `30:127 'edgy fm'` into `31:0 'efferie'` at all four boundaries, so a
  preset numbered 128 within bank 30 would be a second address for one that
  already has one. `scripts/address_space.py --archives`,
  `tests/test_address_space.py`. **Not written as a probe action on purpose**:
  `cc0=30, cc32=1, PC 0` has three outcomes and only one is informative, it
  would contradict both the vendor and the packing, and a command that exists
  is a command somebody runs.

### External MIDI Mode CANNOT BE OBSERVED WITH NOBODY AT THE INSTRUMENT

- **`External MIDI Mode` CANNOT BE OBSERVED WITH NOBODY AT THE INSTRUMENT.**
  The only read path is the play port's channel layout, and that port transmits
  nothing whatsoever unless somebody is playing the keybed — 22 s of listening
  on 2026-08-02 gave two `ch16 cc111` heartbeats on the Haken port and silence
  on the play port. So a probe run alone can only say *unobserved*, and must:
  the mode has four values and it changes the wire. Everything sent on the
  HAKEN port is unaffected — the mode has been measured not to reach it, ch
  2-13 either way — which is why this session's whole result is scoped there.

### probe_standard_midi.py listen PRINTED THE WRONG CHANNEL for its whole…

- **`probe_standard_midi.py listen` PRINTED THE WRONG CHANNEL for its whole
  existence.** Its summary keyed on `raw[0] & 0xF0`, so the ~10 s heartbeat —
  `BF 6F 01`, channel SIXTEEN — came out as `0xb0 cc 111` and reads as channel
  1. On this instrument the channel is frequently the entire meaning (`0xAF` is
  the configuration bulk carrier, `0xA1` is a finger), so a summary that masks
  it off is not a summary of the traffic, it is a different claim about it.
  Fixed 2026-08-02. The general form: **a readout that aggregates has to
  aggregate on everything that distinguishes.**

### THE INSTRUMENT SENDS NO REAL-TIME MESSAGE OF ANY KIND

- **THE INSTRUMENT SENDS NO REAL-TIME MESSAGE OF ANY KIND, and no committed
  file could ever have said so.** Measured 2026-08-02 on both ports with rtmidi
  ignoring nothing, 90 s across three runs, panel down: no clock, no
  start/stop, no active sensing, no MTC. The only unprompted traffic in the
  whole instrument is `ch16 cc111` on the Haken port every 10.05 s. **So the
  Osmose cannot be FOLLOWED as a clock master** — a different question from the
  arp's `ext clock source`, which is about it following us, and the half that
  had never been measured. The general shape is the part worth keeping: every
  capture and probe in this repository sets `ignore_types(timing=True,
  active_sense=True)`, including the app's own transport, so **the absence of a
  clock from the corpus was a property of the recorder and not of the
  instrument**. `sniff_inbound.py` is the one exception and had never been
  aimed at this.

- **...and THE SYSEX HALF WAS NEVER STATED, THOUGH THE SAME RUN MEASURED IT.**
  The entry above names clock, start/stop, active sensing and MTC and says
  nothing whatever about sysex — and `probe_standard_midi.py`'s `Both.__init__`
  has passed **`ignore_types(sysex=False, …)` since the file was written**, so
  those 90 seconds WERE listening for one and the summary table would have
  printed a `0xf0` row had one arrived. **The method covered it and the verdict
  did not**: the verdict tested `>= 0xF8`. So nobody can tell from the record
  whether a sysex arrived and went unremarked or never arrived at all, and
  *"the Osmose sends no sysex"* is a claim this repository has never been
  entitled to make. `cmd_listen`'s verdict is per CLASS now — sysex, system
  common, real-time — each stating the bounded form, *none arrived unprompted
  in N seconds*, never *the device sends none*.

  **The general shape, and it is one this file keeps meeting from new
  directions:** a probe's METHOD and its VERDICT are two different scopes, and
  a negative is only as wide as the narrower of them. `listen`'s instrument was
  right and its conclusion was narrower than its instrument, which reads
  exactly like a question nobody thought to ask.

  **A NEGATIVE IS ALSO THE EXPECTED ANSWER, which is why it is worth closing
  rather than assuming.** The whole Haken protocol is CC-based, and even the
  firmware's own log dump travels as ordinary control changes — `newLogDump =
  0x7d` under `ccDataH`, not a sysex — so a sysex-free instrument is entirely
  plausible. *"Probably none"* and *"measured none"* are different facts, and
  only the second one closes a question. **NOT RE-RUN** — the app now records
  both on its own ports, so the ring answers this over hours rather than
  needing a probe pointed at the right ninety seconds.

- **...and THE COMMITTED CORPUS ANSWERED IT ALL ALONG: 45,029 MESSAGES, NOT
  ONE SYSEX.** Measured 2026-08-03 off disk, no hardware. **The flag every
  capture shares is `ignore_types(sysex=False, timing=True,
  active_sense=True)`** — `capture_corpus.py`, `capture_raw.py`,
  `scan_presets.py`, `probe_identity.py` (since archived; `probe_sysex_identity.py`
is its successor), `probe_favourite.py`,
  `probe_partial_dump.py`, all of them — and `capture_corpus.py`'s own comment
  says why: *"One step MORE inclusive than the app's transport, which also
  ignores sysex … so if one ever arrives it is news."*

  **SO THE TWO HALVES OF THAT ONE FLAG GIVE OPPOSITE ANSWERS, and this file
  had been reading the corpus as silent about both.** The trap above says
  *"every capture and probe in this repository sets `ignore_types(timing=True,
  active_sense=True)`"* — true, and it is the whole of what it names. Sysex
  was **not** ignored, so the same files are REAL EVIDENCE about it: a recall,
  a front-panel change, a poll/recall collision, a scan segment and four
  performances on both ports in both global modes, and **no `0xF0` in any of
  them**. `tests/test_system_messages.py::test_THE_COMMITTED_CORPUS_IS
  _EVIDENCE_ABOUT_SYSEX_AND_NOT_ABOUT_REALTIME` is the assertion, with a
  denominator floor on it because *"X is not in the output"* dies quietly when
  nobody reads X — which is precisely what happened to this corpus once
  before.

  **It does not CLOSE the question**, and the bound is the interesting part:
  nobody has crashed the instrument with a listening port open, no capture
  covers a boot or a power-on, and the app's own ring was blind until today.
  The honest form is *"no sysex in 45,029 messages of recorded traffic across
  eight captures"* — which is a great deal more than *"nobody looked"*, and
  still not *"the device sends none"*.

  **The general shape is the one to carry, because it is the FIRST trap in
  this file being half wrong rather than wrong.** *The absence of X from a
  corpus is a property of the recorder* is right about realtime and wrong
  about sysex, from the same line of the same call — so the question is never
  *"was the corpus filtered?"* but **"which argument, and what did it cover?"**
  A blind spot named at the granularity of a function call is coarser than the
  function.

### Expressive E and this project were both right about velocity

- **Expressive E and this project were both right about velocity, about
  different ports.** Their MPE page says "Triggering a key -> Velocity"; 303
  note-ons on the Haken port say 127 every time. Neither claim named a port.
  When two sources disagree about a device with more than one interface, the
  interface is the first thing to suspect.

  **AND THE VENDOR STATES THE MECHANISM — read 2026-08-04.** The
  reconciliation above is correct and stops at *a fact about ports*;
  Expressive E's knowledge base says why. Article 262 has the EaganMatrix
  ignoring MPE Strike; article 257, under **External MIDI Mode**, has the
  Osmose not using MIDI velocity internally at all and DERIVING the velocity
  it sends to external devices **from the Pressure axis MOTION**.

  So the Haken port's fixed 127 is not a quirk of that wire — **the engine has
  no use for a velocity byte, so nothing varies it** — and the play port's real
  5..127 is SYNTHESISED for our benefit out of how fast pressure came on.

  **WORDING, NOT QUOTATION.** The two sentences above are paraphrase. The
  wording first written here was taken out of a WebFetch answer and set in
  quotation marks, which is a small model's summary presented as the vendor's
  text — see the trap below. Nobody has read these pages directly; treat every
  claim in this entry as *reported by the vendor, transcribed at one remove*.

  **AND IT DOES NOT MAKE THE LANE'S FALLBACK THE SAME QUANTITY**, which is what
  this entry claimed for one commit. Velocity is derived from pressure
  **motion** — a RATE, sampled as the note begins. `Voice.pressure` is a
  **LEVEL**, rebuilt from every `aftertouch`/`polytouch` and re-emitted on the
  tick, so it keeps moving while the note is held. A strike bar is fixed at
  onset and the fallback bar breathes; **related axes, not one measurement at
  two moments**, and `Voice` carries no onset-pressure field to make them one.

  `keyboard.py`'s own comment had it right all along — *"the honest fallback is
  pressure, which is today's picture"*, a statement of PROVENANCE and not a
  ranking. The claim that it undersold itself was answering a phrase no comment
  ever contained.

  **The bound:** the vendor does not give the derivation, so nothing here
  licenses computing a velocity from pressure ourselves and calling it the
  instrument's. The play port is still the only place this instrument's
  velocity exists. `docs/VENDOR_DOCUMENTATION.md` §6.1.

### A WEBFETCH SUMMARY IS NOT THE SOURCE TEXT, AND FOUR "QUOTATIONS" CAME OUT OF ONE

- **A WEBFETCH SUMMARY IS NOT THE SOURCE TEXT, AND FOUR "QUOTATIONS" CAME OUT
  OF ONE.** WebFetch answers a prompt against a page using a small fast model,
  so what comes back is a PARAPHRASE. Four sentences written into
  `docs/VENDOR_DOCUMENTATION.md` §6 on 2026-08-04 came from those answers and
  were set in quotation marks as the vendor's own words.

  **One of them manufactured a finding.** *"Channels 15 & 16 are reserved for
  the Haken Editor"* was recorded as contradicting a measured allocation of
  channel 16, and *"whichever way it resolves, one document here is wrong"* was
  written on the strength of it. The article's actual sentence tells the
  READER not to send note data on those channels — an instruction to a
  controller, silent about what the instrument transmits. **There was no
  contradiction; the paraphrase made one.**

  Also dropped without ellipsis: article 262 qualifies its member range with
  *(#2 to #12 for some presets)*, which is material next to this project's
  separately measured 2–13, and scopes the Strike sentence to the MPE
  implementation — the exact scope the next entry then contradicts.

  **The rule: read the page before putting anything in quotation marks**, and
  where a source has been read at one remove, say so at the claim rather than
  in a preamble.

### VELOCITY ON CHANNEL 1 IS THE INITIAL PRESSURE, and it explains a filed curiosity

- **VELOCITY ON CHANNEL 1 IS THE INITIAL PRESSURE, and it explains a filed
  curiosity.** Article 262, on legacy mono-channel playing: velocity on channel
  1 is interpreted as a first Pressure (Z) value. Nothing in this repository
  knew this. It is why a plain ch1 note-on at velocity 127 SOUNDS — the byte is
  not discarded on that channel, it seeds Z — and it means the "four notes at
  velocity 100 and again at 127" comparison recorded above was varying the
  initial pressure, which is the one reading under which an audible difference
  is expected.

  **THE CHANNEL-PRESSURE REQUIREMENT IS MPE-ONLY, AND ATTACHING IT HERE
  CONTRADICTED THE SENTENCE ABOVE IT.** Article 262 requires channel pressure
  alongside note-ons *in its MPE section*, because pressure describes the
  attack trajectory. Its legacy channel-1 section says channel pressure is
  ignored completely — which is consistent, since on that path the velocity
  byte has already supplied Z. So *anything that PLAYS this instrument needs
  it* is true of MPE sending and false of the legacy path it was written under.

### A PERFORMANCE IS NOT A CONVERSATION, and the corpus tests said so before I did

- **A PERFORMANCE IS NOT A CONVERSATION, and the corpus tests said so before I
  did.** The four keyboard captures were committed into `tests/fixtures/corpus/`
  and three assertions failed at once — the named scenario list, the
  10-config/3-announcement split, and the sweep requiring not one voice out of
  any of it. All three were right: they exist to catch the corpus silently
  changing shape, and widening them to tolerate a performance would have
  defeated each. They live in `tests/fixtures/keyboard/` now, `corpus.py` has
  `performances()` beside `scenarios()`, and a test asserts no performance
  contains a single `0xAF`. **The names state the PORT** — `keyboard-mpe-strike`
  said nothing about which wire it came off, and the wire is the whole finding.
  `capture_corpus.py keyboard` now requires `--mode` (there is no read path for
  `External MIDI Mode`, so if the person at the instrument does not write it
  down, nothing ever can) and refuses to guess the port where the two hosts'
  conventions disagree: a trailing `1` is the Haken port on Linux
  (`Osmose:Osmose 28:1`) and the play port on this Mac (`Osmose Port 1`).

### THE OSMOSE ANSWERS NO DISCOVERY MESSAGE AT ALL — not even MIDI's own

- **THE OSMOSE ANSWERS NO DISCOVERY MESSAGE AT ALL — not even MIDI's own.**
  This file already said it ignores the editor handshake; that one is HAKEN'S,
  and **the Continuum is a different instrument**, so its silence was never
  evidence about the Osmose. MIDI 1.0's universal Identity Request
  (`F0 7E dd 06 01 F7`) is not vendor-specific, had never been tried, and was
  run on 2026-08-02 against both ports and **all 128 device ids**: no reply,
  anywhere. `probe_identity.py`, archived 2026-08-06 — the finding stands;
  `probe_sysex_identity.py` is its smaller live successor.

- **...and THE OTHER THREE STANDARD QUESTIONS ARE ANSWERED TOO — with the same
  silence, measured 2026-08-04.** Identity was the only universal request
  anybody had tried, so *"answers no discovery message"* rested on one message
  and was a wider claim than its evidence. `probe_standard_midi.py sysex` sends
  four, each with its own verdict: Identity Request, **Bulk Tuning Dump
  Request**, **Tuning Dump Request** and **Sample Dump Request**, all at device
  id `0x7F`, on the Haken port, panel down. **No sysex came back to any of
  them.** The tuning pair is the one worth having — `curGloToFlash` takes "the
  calibration and the tuning **Map**", so the instrument demonstrably HAS a
  tuning table, and this says it does not discuss it in MIDI's own standard.

  **THE LIVENESS CONTROL IS WHAT MAKES IT A RESULT.** A silence from a port
  that was never delivering is worth nothing, and the two runs supply it from
  both ends: the `sysex` windows caught the Haken port's `ch16 cc111`
  heartbeat, and a 90 s `listen` immediately afterwards caught **8** of them
  while reporting **no sysex, no system common and no real-time on either
  port**. The probe printed that as a bare *"1 other message"* on the first
  run — the one observation qualifying the whole result, rendered unreadable —
  and names it now, with an explicit refusal to conclude when nothing at all
  arrives.

  **...and the SAME FOUR ON THE PLAY PORT, also silent.** Run straight
  afterwards with `--to play`, both ports still listened to: no sysex to any of
  them. That is consistent with the play port having been measured not to take
  MIDI in — but *notes* were what that measured, and "it ignores note-ons" is
  not "it ignores everything", so it was a separate question and is now a
  separate answer.

  **The liveness on that run is WEAKER IN ONE DIRECTION, and the asymmetry is
  the useful part.** The heartbeat that proved the listener live is `ch16
  cc111` on the HAKEN port; the play listener was open and silent throughout,
  which is its documented resting state — it transmits nothing unless somebody
  is playing. So a reply arriving *on the play port* would have been caught by
  a port this run never independently demonstrated was delivering. The only
  thing that could close that is somebody at the keybed, which is the same
  bound `External MIDI Mode` has.

  Bounded, as ever: *this firmware did not answer within the window*, never
  *the device does not implement it*, because those are the same bytes. And it
  says nothing about what the instrument might VOLUNTEER — no probe can, and
  the ring is the unbounded version of that question.

- **RE-VERIFIED 2026-08-04 BY A SECOND, INDEPENDENT SCRIPT, and the point of it
  is that it is SMALL.** `scripts/probe_sysex_identity.py` asks the
  Identity Request alone, sends exactly one message, and carries no dump rig —
  so its whole method fits on a screen and a reader can CHECK it rather than
  trust it. Run on the Pi with the panel stopped, both Osmose ports open,
  `--window 15` and again at `--window 25`: **no sysex either time**, liveness
  satisfied by 2 x `ch16 cc111` per run, the pair **10.052 s apart in both
  runs** — the documented ~10.05 s heartbeat, to the millisecond, twice.

  It agrees with `probe_standard_midi.py sysex` and overturns nothing. What a
  second script buys that a re-run of the first would not: the two share no
  code, so a defect in the elaborate rig — an ignore flag, a port that was
  never opened, a gather that returned early — cannot produce both silences.
  **The one line both rest on is `ignore_types(sysex=False, …)`**, and the
  small script PRINTS it, because a reader's confidence in this negative rests
  on that line and on nothing else visible in a transcript.

  Bounded exactly as the run above: *this firmware did not answer within the
  window*, on the ports enumerated in its own output, and silent about what the
  instrument may VOLUNTEER.

- **...and NOTHING SENDS A SYSEX HERE WITHOUT PASSING AN ALLOW LIST**, which is
  a deliberate refusal of the obvious shape. A deny list cannot work: the
  dangerous forms are not visibly dangerous. `F0 7E 7F 08 01 …` is a **bulk
  tuning dump** — one byte from the *request* for one — and it OVERWRITES the
  tuning table `curGloToFlash` can then make permanent. So
  `refuse_unless_read_only` enumerates the four questions and refuses
  everything else, in `send`, where every byte the script transmits already
  passes one refusal. **Manufacturer sysex is refused with the writes**:
  `HakenMidi.h`:110 annotates `SysEx = 0xf0` as the old preset-file sysex,
  superseded by sData, so this family's legacy sysex carries A PRESET, nobody here
  knows its layout, and a malformed one is indistinguishable from a good one at
  the wire. Universal Real Time (`0x7F`) is refused entire — every form of it
  this device might parse is a write. Watched refuse: a tuning write, master
  volume, a manufacturer id, GM System On, and a truncated message.

- **...BUT IT VOLUNTEERS ITS VERSION IN EVERY DUMP, and "it will not answer a
  question" is not "it will not say".** I wrote the opposite into the protocol
  doc and had to correct it ten minutes later, which is the instructive part:
  *no reply to a discovery request* ⇒ *the device cannot be identified* is
  false for any device that speaks unprompted. `ch16 cc102/cc103` carry the
  firmware version as `hi<<7 | lo`, and `cc104`'s top 5 bits the hardware type.
  Measured from captures ALREADY IN THIS REPOSITORY, no instrument needed:
  **firmware 10.52, hardw 6 = Osmose**, every capture agreeing
  (`scripts/device_identity.py`). The header this project reasons from
  is 10.52, so its id vocabulary is MATCHED rather than assumed — it had been
  chosen. And every "re-run after a firmware update" flag now has a trigger
  that costs nothing.

- **...AND THE APP READS IT, as of 2026-08-02.** `Dump.firmware`,
  `firmware_text`, `hardware`, `hardware_name` and `identity` — **properties,
  not fields**, because the three CCs already land in `ch16_cc` and `ch16_cc` is
  already carried through a snapshot, so **every dump this project has ever
  cached can answer retrospectively** with no re-decode and no migration. That
  is the opposite of the patch points and the macro fractions, both understood
  too late to grow into the ~592 snapshots taken before them. `Engine.describe()`
  puts it in the startup banner beside the port; `_note_identity` logs it once
  per connection and **WARNS if it ever changes under a live connection**, which
  is the trigger the "re-run after a firmware update" flags never had. The
  canary's verdict names the firmware it proved the channel-2 convention
  against, taken **off the same dump as the baseline** so the value under test
  and the instrument the answer is about cannot be two different statements.
  **The canary still fails closed on what the device DOES and never on what it
  says it is** — an unrecognised version is a measurement, not a refusal to
  read, and a dump stating no version can still prove the convention.

### THE BANNER SAYS "firmware not yet stated", EVERY TIME, and that is correct

- **THE BANNER SAYS "firmware not yet stated", EVERY TIME, and that is correct.**
  It is printed before `timers.start()`, so no dump has been collected — and the
  Osmose answers no discovery request, so there is nothing to ask and nothing to
  wait for. The line says which of the two it is on purpose: *missing* and *not
  yet stated* look identical and only one is worth investigating.

### A DUMP THE DEVICE VOLUNTEERS MAY CARRY NO IDENTITY AT ALL

- **A DUMP THE DEVICE VOLUNTEERS MAY CARRY NO IDENTITY AT ALL.** The identity
  CCs arrive BEFORE the first `ccStream` — message 104 against 132 in the
  committed capture, same ordering in three of the five — and an unsolicited
  collection opens ON that `ccStream`, deliberately, because opening there is
  what captures the whole dump rather than the part after we noticed. So a
  front-panel preset change is collected from the `ccStream` onward and the
  identity is not in it, with a perfect decode and nothing anywhere saying so.
  The collector is NOT changed for it: `resync()` at connect and the ten-second
  idle poll are solicited, and a solicited capture is opened synchronously
  before the request leaves, so a session learns the identity within ~1.5 s of
  finding the instrument. **The general shape is worth more than the case**: a
  trigger-based capture cannot see what precedes its trigger, and what precedes
  it is invisible rather than absent.

### "EXTERNAL MIDI MODE" IS A GLOBAL SETTING THAT CHANGES THE WIRE

- **"EXTERNAL MIDI MODE" IS A GLOBAL SETTING THAT CHANGES THE WIRE**, with four
  values — MPE, classic MIDI, Poly Aftertouch, Multichannel (Expressive E's own
  MPE page). Same hazard as `usb haken mode`: a menu setting that silently
  invalidates a capture, with no way to read it over the wire.

- **...AND AS OF 2026-08-02 THEY ARE FINALLY WRITTEN DOWN.** Read off the
  instrument by the owner, on firmware 10.52:

  ```
  External MIDI Mode   MPE
  usb haken mode       2/3 note & matrix
  ```

  The second was not read from a menu and did not need to be — it is provable
  from behaviour. `3/3 disabled` makes the device answer NOTHING, and this
  session answered eleven dumps of 651 messages each. **A setting with no read
  path can still be observable in what the instrument does**, which is worth
  more than the value itself: the same argument settles `din mode` and
  `local control` if either is ever in doubt.

  Every capture in this repository PREDATES this being recorded, so each one
  was taken in whatever mode the instrument happened to be in — probably these,
  since nobody knowingly changed them, but that is an inference and not a
  record.

- **...and the OTHER port delivers now — to the STRIKE TABLE, never to the
  voices.** This entry said the keys transport was `discard=True` and could
  not deliver a message even if it wanted to; the flag came off 2026-08-03
  when the voice lane drew velocity. What replaced it is a narrower version
  of the old hazard: the engine routes the KEYS transport to
  `Keyboard.strike` (note-ons only, the velocity donor) and every other
  transport to `feed`, so **if `usb haken mode` ever moved the whole
  keyboard to the play port, the voices would STILL go silent** — strikes
  alone create no voice, deliberately, because a play-port note-on
  describes a keypress the Haken stream also describes and drawing both is
  two bars per note. The symptom pair to recognise is unchanged: no voices
  on the lane while `keys_received` counts. `core/keyboard.py`'s header
  carries the two-wires doctrine; the engine's `_on_message` is the split.

### POLY KEY PRESSURE IS THE HAKEN BULK CARRIER AND ALSO PER-NOTE AFTERTOUCH

- **POLY KEY PRESSURE IS THE HAKEN BULK CARRIER AND ALSO PER-NOTE AFTERTOUCH.**
  `sData` is `0xAF` — poly pressure on channel 16 — and a configuration dump is
  ~600 of them; on any other channel the identical status is a finger. Only the
  CHANNEL separates them. A decoder that missed it would report six hundred
  phantom notes on every idle poll, and the visible symptom is **a panel that
  never dims**, which nobody traces back to a MIDI decoder.
  `tests/test_keyboard.py` replays all four corpus scenarios — 7,197
  messages of pure protocol — and requires not one voice out of them.

### A KEYBOARD CAPTURE WAS SITTING IN config-dump-fat-model-d.json THE WHOLE TIME

- **A KEYBOARD CAPTURE WAS SITTING IN `config-dump-fat-model-d.json` THE WHOLE
  TIME.** (The capture is off the tree since 2026-09-28 — the private
  osmose-data repository, and git history; the finger itself is
  `tests/fixtures/gesture-key-release-haken.json` now, and
  `config-dump-alpha.json` carries it through a generated dump the same way.)
  It was recorded with a key held down, so **340 of its 943 messages are
  channel-2 MPE** — `ccFracXYZ` then Y, over and over, with bend and channel
  pressure through them and `note_off ch2 note 60` at the end. Middle C, Y
  sliding 59 → 30, pressure decaying 18 → 0. Nobody looked, because the file is
  named for what it was captured FOR. Two things follow. A dump and the keyboard
  **interleave on the same port**, so `Collector` puts the performance into the
  dump's `raw` bytes — harmless to the decode, and it means a capture is not
  purely a configuration. And **`ccFracXYZ` (CC 87) is a PREFIX**, 340 times
  over: it comes before the value it refines, like the macro fraction CCs, and
  read as a suffix it is wrong by one message and looks perfect in every
  screenshot. Full scale is `127 << 7 = 16256`, not 16383 — the fraction
  *refines* a 7-bit value rather than extending its range, which is what makes a
  stream with no fractions read exactly `value / 127`.

- **...and THERE ARE 437 NOTE-ONS NOW**, where this file said for the whole life
  of the project that there was not one `0x90` in 8,826 committed messages. Both
  questions it left open are answered by the four performances above: the member
  channels are 2–13 on the Haken port and 2–16 or 1 on the play port, which
  settles the protocol table's 2–15 against the recall captures' 1–12 as two
  descriptions of different ports; and velocity is fixed on one wire and real on
  the other. The old caution was right in spirit and is worth keeping in mind
  for the next such gap: *one value for every note is a plausible finding rather
  than a bad take*, and it was — for one of the two ports. What is still
  constructed rather than captured is a note-on with a `ccFracXYZ` on it; the
  play port sends no CC 87 at all, and the Haken port's fraction was only ever
  seen against a note already sounding.

### ALL-SOUND-OFF FOLLOWS OUR RECALL, NOT A PRESET LOAD

- **ALL-SOUND-OFF FOLLOWS OUR RECALL, NOT A PRESET LOAD.**
  `docs/OSMOSE_MIDI_PROTOCOL.md` reports `ch1..ch12 cc120 = 0` as something a
  preset change does, off a monitor's text log. The committed captures say
  otherwise: all three recall-driven scenarios carry it, and
  `front-panel-change.json` — 665 messages of a preset changing on the
  instrument's own panel — carries **none**. So it is honoured wherever it
  arrives and nothing rests on its arriving; `engine.recall` releases the
  picture itself, as step 2b, for the same reason `Bridge.stale` exists.

### Match MIDI ports by name, never index. Bank/program: the device UI shows…

- Match MIDI ports by **name, never index**. Bank/program: the device UI shows
  1–128, the wire is 0–127.

### A write that reads back correct is not a write that LASTS

- **A write that reads back correct is not a write that LASTS.** Every stream-20
  poke was verified by write-then-read against a dump, which is the right method
  and answers a narrower question than it looks like it does. `Pedal2` was
  accepted, confirmed and stable for eighteen seconds — and reverted the moment
  the preset changed. The preserve flags (`PresSurf` 56, `PresPed` 57, `PresEnc`
  58) decide what a preset load may overwrite, and they default to *everything*.
  **Verify a configuration write across a recall, not just across time.**

- **...AND NOT ACROSS A RECALL EITHER — A STREAM-20 POKE DOES NOT SURVIVE POWER
  LOSS WITHOUT `ccTask` 8.** The trap above is one level too shallow, and the
  feature built on it SHIPS TODAY: the Assign and Playing pages' (Assign and
  Voice, before Voice merged into Playing 2026-08-06) *On Preset Load*
  switches write `PresPed`/`PresEnc` into RAM only, so everything a user sets
  there is gone the next time the Osmose is switched off, silently. Measured
  2026-08-02 on firmware 10.52, three power cycles, the last one unplugged from
  the wall so no standby rail could hold RAM:

  ```
  committed 0, cycled            -> 0    survives
  committed 1, unplugged         -> 1    survives, so 0 was NOT a power-on default
  poked 1, NO COMMIT, cycled     -> 0    the poke alone is TRANSIENT; flash won
  ```

  **All three runs were needed and none of them is redundant.** The first alone
  is consistent with 0 simply being the default; the first two together are
  consistent with a plain poke already being persistent. Only the middle row
  kills that, and only the second row kills the default story — a single
  direction can never separate "flash held it" from "it was always going to
  say that". `probe_preserve.py flash | flash-check | flash-restore`.

  **`curGloToFlash` acknowledges NOTHING** — it is `rx:` in the header with no
  `tx:` counterpart, and the commit drew two messages and no `ccTask` 125. So
  silence after it is expected and proves nothing in either direction, which is
  exactly why the power cycle is the only test. And the header's own wording is
  worse than this project's comment was: *"write global/calib/Map/current to
  flash"* — it takes the **calibration and the tuning Map** too, whatever they
  hold, not the field you aimed at.

  **RESOLVED 2026-08-03, AND NOT BY A COMMIT.** The owner's decision: the
  setting is **per-session by intent**, and persisting one belongs to SAVING A
  USER PRESET — not a capability yet, and when it is, this is one of the things
  it saves rather than a separate mechanism. So the panel SAYS the scope
  instead: both switches carry an `alt_label` on themselves, so `On Preset Load
  · until power off` appears only while the switch is ON, which is the one
  state where there is something to lose. **The cheapest honest outcome was the
  one to rule out first**, and it was right — no flash write, so the
  calibration and the tuning Map are never touched by this at all.

- **...and NOTHING IN SOFTWARE CAN CONFIRM THE INSTRUMENT WAS ACTUALLY SWITCHED
  OFF.** A device that was never power cycled reports the RAM value and looks
  identical to a successful commit. That is the one step only the operator can
  get right, and it is the second reason a lone `SURVIVED` means little — the
  `--no-commit` control run is what makes the result robust to the operator
  having skipped it, because the two runs then disagree.

### Always confirm the stimulus occurred before concluding from silence

- **Always confirm the stimulus occurred before concluding from silence.** Two
  wrong conclusions in this project came from watch windows in which nothing
  actually happened.

### collecting answers "is a burst arriving", NOT "has the device finished"

- **`collecting` answers "is a burst arriving", NOT "has the device finished".**
  With ConfigToMidi on, a preset load is TWO bursts — a ~20-message
  announcement then the ~650-message config — with a gap between them, and a
  collection closes after half a second of quiet. Ask for a dump in that gap
  and the second burst lands in the collection you just opened, answering for
  the preset BEFORE. That is how a rescan wrote seven of bank 30's first
  thirty-three slots with the previous slot's preset — and it does not fail
  cleanly: every shifted row is a real preset with a real name, so the run
  carries on one behind until the device catches up. `Scanner` now waits on
  `Osmose.quiet_for` as well as on `SETTLE`.

### A SCAN OWNS THE INSTRUMENT

- **A SCAN OWNS THE INSTRUMENT.** Every one of its 640 recalls makes the device
  volunteer a dump nobody asked for; applying those repainted the surface 640
  times and armed the rate limiter against the dumps the scanner was waiting
  for. `_apply_dump` ignores them while a scan runs, `device.tick()` is not
  called so queued values are held rather than put on the wire mid-recall, and
  `_expire_sync` is skipped because its retry would ask for a dump of its own.

### A PROGRESS LINE MUST NOT MIX PHASES OF A STATE MACHINE

- **A PROGRESS LINE MUST NOT MIX PHASES OF A STATE MACHINE.** `Scanner.index`
  counts slots FINISHED, so `scanner.slot` is the one about to be read while
  `current_name`, `found` and `empty` are the one just read — and
  `scan_presets.py` printed both, so a real rescan showed `the analog` beside
  the words `prog 77` when it is at 76. The stored rows were right the whole
  time. This is the readout somebody watches while diagnosing a suspected
  off-by-one in preset addressing, which is a fault this bank has actually had,
  so it lied about exactly the thing it was being consulted for. `progress()`
  now derives every field from the slot just finished, `tests/test_scanner.py`
  pins the pairing, and the panel's own modal says "just read" rather than
  "reading" for the same reason. The related trap: `pump()` returns False on
  the very call that records the LAST slot, so `while scanner.pump(link)` never
  draws it — the display stopped on 127/128 while the summary said 128.
  **`osmose/core/scanner.py` has the identical shape and no `progress()` at
  all**: the same `index`, `slot`, `current_name`, `found` and `empty`, with
  nothing drawing them yet. Whatever wires the scan panel inherits the
  pairing along with the fields, so it is fixed where it was found and not
  where the surface is going.

### ON CHANNEL 2, A DELTA OF 64 READS AND A DELTA OF 0 WRITES

- **ON CHANNEL 2, A DELTA OF 64 READS AND A DELTA OF 0 WRITES.** Nothing in the
  protocol says which value means "no change", and the two conventions in the
  wild disagree — binary-offset centres on 0, two's-complement and
  sign-magnitude on 64 — so the wrong guess silently moves the parameter you
  meant to inspect. Measured 2026-07-31 on CC 83: delta 0 moved EQ tilt 64 → 0;
  delta 64 left it alone and the device echoed the absolute value back on
  channel 1 in one message. That echo is a **two-message read**, and it works
  for all 25 CC-addressable parameters — 25 of 25 matched a full dump taken
  immediately before, and a dump taken after showed nothing had been written.
  It reaches no stream-20 poke and no patch point. `haken.CH_RELATIVE` is that
  channel; `docs/OSMOSE_MIDI_PROTOCOL.md` § Reading ONE parameter has the
  method and, as importantly, what is still unproven — mid-drag, across a
  recall, and on any other unit.

- **...and because 0 WRITES, "reading" is a thing that has to be re-proved on
  every connection.** If a firmware update or a different unit ever made 64 mean
  +64, a sweep would not be a read at all — it would be 25 WRITES every ten
  seconds while nobody is touching anything, presenting as "the macros drift",
  which is not a bug report anybody can act on. So v2 reads one parameter three
  times at connect and requires all three echoes to agree with each other AND
  with a dump taken before any read went out (`osmose/core/canary.py`). **Both
  halves are load-bearing**: if the delta were taken as +64 the first read
  saturates the value and the second and third agree perfectly, so only the
  dump comparison catches it. It fails CLOSED — reads are off until the check
  passes, silence counts as a failure, and a failure that moved the value puts
  it back, as `probe_relative.py` does.

### A BACKSTOP RUNS LAST WITHIN A TICK

- **A BACKSTOP RUNS LAST WITHIN A TICK, so anything that re-asks on a periodic
  must clear its own predecessor.** Deadlines-last is correct and deliberate —
  it is what lets a dump arriving on this very frame be applied before the wait
  for it is abandoned — but it means that on the tick a new CC sweep starts, the
  PREVIOUS sweep's unanswered reads are still in the table however stale they
  are, and the first parameter's read is refused as a duplicate. One parameter,
  off the poll, once per period, silently. `READ_PATIENCE_S <
  IDLE_SWEEP_PERIOD_S` is necessary and not sufficient; the sweep expires the
  table itself before filling it.

### Registration order is what enforces "never read while collecting"

- **Registration order is what enforces "never read while collecting".** The
  cheap sweep and the full dump share one `when` predicate, and on the tick
  where both come due — every twelfth sweep — order within the tick decides
  everything. `idle-poll` must be registered BEFORE `cc-sweep`: it opens the
  capture, and the sweep's predicate then sees `collecting` and sends nothing.
  The other way round, the read goes out and its echo lands ~2 ms later inside
  the capture the poll just opened, where it is decoded into somebody else's
  dump and discarded with it if that dump is a leftover.

- **...so the surface can be CLOSED-LOOP on 25 of its 35 parameters**, and
  several places in this file and in the docs still assume it cannot be. The
  Osmose announces nothing — front-panel encoders emit no CC and a panel preset
  load sends no Program Change — so following an edit has always meant asking,
  and asking meant ~605 messages and ~1.4 s. It now costs two messages per
  value. What has *not* changed is everything a dump alone carries: the name,
  the macro labels, the control text, the tags, the ten pokes and the matrix.
  So a read is an economy on values and never a replacement for the dump.

### "THERE IS NO PARTIAL DUMP" WAS WRONG, and it was written down three times

- **"THERE IS NO PARTIAL DUMP" WAS WRONG, and it was written down three times.**
  The `ccTask` list was recorded here and in the protocol doc as `configToMidi`,
  `userToMidi`, `sysToMidi`, `loadsToMidi` and nothing else. The copy of
  `HakenMidi.h` that ships with the Haken Editor has **`contTxtToMidi` = 22,
  the preset's control text to MIDI**, which asks for the six macro labels,
  the tags and the author on their own — most of what the preset panel draws,
  for one message instead of ~605 and ~1.4 s. Nothing here has ever sent it.
  Also new in that list: `anlysToMidi` (50), `decPreset`/`incPreset` (52/53) and
  `numDecMat`/`numIncMat` (88/89). **The lesson is not about this protocol**: the
  claim was true of the four values somebody had looked up and was stated as
  true of the enum, and it then propagated into two documents and a design
  rationale. What survives it is correct — `ccStream`+`sData` really is
  write-only, and the matrix and the values really do cost a whole
  configuration, so the database-of-dumps design stands.
  `docs/HAKEN_EDITOR_EVIDENCE.md` §3.1.

- **...AND IT WORKS. `ccTask` 22 RETURNS THE CONTROL TEXT IN 73 MESSAGES.**
  Sent to the instrument 2026-08-02, firmware 10.52, twice: **73 messages
  against 661**, text **IDENTICAL** to the full dump's byte for byte, compared
  facet by facet, with a configuration either side showing nothing written.
  `scripts/probe_partial_dump.py text`. **Two limits decide what it is
  good for, and both are measured**: it carries stream 1 ONLY, so it does NOT
  carry the preset NAME (`s_Name` is stream 0, and `Dump.preset_name` comes
  back empty) — *"which preset is loaded?"* still costs a whole configuration;
  and it is NOT terminated by a channel-16 program change, so a collection
  around it closes on QUIET alone and `Dump.complete` is False for a perfectly
  good reply. **Nothing is rewired for it** — the idle poll, the seed and the
  scanner are all reconsiderable and all untouched.

- **...and THE MESSAGE SAVING IS 9x WHERE THE TIME SAVING IS ABOUT A THIRD.**
  0.39 s and 0.64 s against 0.59–0.99 s for a full dump. Most of a partial's
  wall time is the device's fixed response LATENCY rather than transmission, so
  the 9x is in messages — which is the number that matters on the Pi, since
  messages are what the collector and the decoder pay for against a 16 ms frame
  — and *"nine times faster"* is the wrong quotation. **A ratio measured on the
  wrong quantity is still a real ratio**, which is what makes it easy to repeat.

### ccTask 50 anlysToMidi ANSWERS TOO

- **`ccTask` 50 `anlysToMidi` ANSWERS TOO** — 162 messages carrying **stream 27,
  `s_AnlysName`**, which was not in the `Stream` enum at all: 40 slots, every
  one a single space. It agrees with what was already known from the other
  direction (`sysToMidi` brackets analysis slots and they are empty) and the
  fact worth having is narrower — the task number is LIVE. **A BLANK SLOT IS A
  SPACE, NOT AN EMPTY STRING**, so testing a name for truthiness reports forty
  named analyses, the exact opposite of the finding.

### "IGNORED" AND "NOT IMPLEMENTED" ARE THE SAME BYTES

- **"IGNORED" AND "NOT IMPLEMENTED" ARE THE SAME BYTES, and only two things
  distinguish them.** Both are silence. It did not arise for task 22 because it
  answered, and it will for the next task somebody tries. The cheap check is
  **the header's version stamp against `Dump.firmware`** — every `ccTask` line
  carries the release it arrived in, a task dated after the reported firmware is
  not implemented, and 22's 10.36 against this unit's 10.52 predicted the result
  correctly for nothing. The other is unmeasured: **`ccTask` is a `tx:` report
  channel as well as an `rx:` request one**, so an unimplemented task may
  provoke one — the `contTxtToMidi` reply carried THREE channel-16 CCs and only
  two are accounted for (`ccStream` 1, `s_StreamEnd`); if the third is a
  `ccTask` echo then its absence is the signal. One capture away, and not taken.
  Until then the honest form of a negative is *"this firmware does not answer
  it"* and never *"the device does not implement it"*.

### ch16 cc82 IS ccLoopDetect TOO, AND IT MOVES ON ITS OWN

- **`ch16 cc82` IS `ccLoopDetect` TOO, AND IT MOVES ON ITS OWN.** This project's
  notes record CC 82 as the diagnostic that differs between any two dumps —
  recorded on CHANNEL 1, where `probe_relative.py` measured it — and a dump
  carries the same number on channel 16 as well, which nothing had looked at. So
  the first `text` run reported `ch16 cc82: 16 -> 80` and read as *the request
  wrote something*. `probe_partial_dump.py control` takes two dumps with
  **nothing sent between them** and it moves anyway (94 → 81, and ch1 82 with
  it). **THE FLOOR HAS TO BE MEASURED, not inherited from a note about a
  neighbouring channel** — and a before/after comparison is only ever as good as
  the list of things excluded from it, which is why `control` exists and why it
  belongs in the same session as the run it qualifies.

- **...and THE ANALYSIS WAS SETTLED BEFORE THE WIRE WAS ASKED, which is the
  transferable part.** A `contTxtToMidi` that came back with a TRUNCATED text
  would look exactly like a success — that is not a hypothesis, it is what the
  ~20-message announcement already does, and it cost sixty-two seconds of a
  panel showing the wrong preset because it passed a guard shaped as *"did it
  tell us the text?"*. So the comparator is driven by `probe_partial_dump.py
  verify` and `tests/test_partial_dump.py` against **the committed corpus**,
  where four presets appear as both an announcement and a configuration: six
  real pairs, every one of which must read as `TRUNCATED` and never as
  `IDENTICAL`. **A hardware run then contains exactly one new thing, the wire.**
  The general shape: when a probe's result has to be *judged* rather than
  merely observed, the judgement is the part that can be silently wrong, and it
  is almost always testable off recordings you already have.

### A SHORTENED C= LIST IS A CONTRADICTION, NOT AN OMISSION

- **A SHORTENED `C=` LIST IS A CONTRADICTION, NOT AN OMISSION**, and collapsing
  the two is the tidy-up to refuse. The tag line is transmitted COMPLETE, so a
  shorter one is a different claim about the preset rather than a partial one —
  there is no "and possibly more" in the encoding. It is the same mechanism as
  the four export rows that used to lose tag codes on every restore, and the
  store reasons the same way now — see *The preset database*, where
  `_apply` cites this rule by name. Saying *nothing* about the tags is
  `missing`; saying a *shorter list* is `disagrees`.
  `test_a_SHORTENED_tag_list_contradicts_rather_than_omits`.

- **...and SAYING MORE THAN THE CONFIGURATION IS A CONTRADICTION TOO, which is
  the half that felt natural to get wrong and was.** The comparator shipped
  with fewer-facets-is-fine AND more-facets-is-fine, so a reply INVENTING an
  author, a tag or a macro label read as `TRUNCATED` and `usable` — it would
  have put an author on the panel for a preset that has none. Both texts
  purport to be the same preset's complete `s_ConText` and the configuration is
  the AUTHORITY, so a facet only the candidate states is a claim nothing
  supports. The baseline-with-no-author case is not hypothetical: Haken's own
  `opeal.mid` ships with the `A=` gone and the Osmose transmits it unaltered.
  **A symmetric-looking rule is not automatically a symmetric situation** —
  which of the two texts is the authority is what decides it, and that is not
  visible in the shape of the code.

### WHAT THE SEED CANNOT ANSWER MUST NOT BE LEFT ON SCREEN

- **WHAT THE SEED CANNOT ANSWER MUST NOT BE LEFT ON SCREEN.** A recall
  replaces everything at once and the device takes ~1.4 s to say what with.
  The seed answers most of it from the database at the moment of the tap — but
  an unscanned slot supplies nothing, and a preset never played has no values
  and no patch to predict, so what is showing belongs to the preset just LEFT.
  `Bridge.stale` is five facets in one dict and the surface hides each: on a
  control, what it IS stays and what it HOLDS goes. Mark it in ONE `set_stale`
  AFTER the seed, from a `supplied` set the seed fills — marking everything
  first and letting the seed unmark emits twice, so a CACHED recall, the case
  with no window of wrongness at all, blinks its knobs out and back. It happens
  not to PAINT twice because Qt paints no frame until the stack unwinds, and
  that is not something to rest on. `render_ui.py --stale all` is how to look at a
  state that lasts a second and a half.

### FORMULAS ARE WRITABLE, MEASURED 2026-08-04 — and a recall is the undo

- **FORMULAS ARE WRITABLE, MEASURED 2026-08-04 — and a recall is the undo.**
  Five rungs on firmware 10.52, the surface stopped, `probe_formula.py`:
  `ccFormSel` then `configToMidi` answers with **79 ids** (747 messages,
  streams `[0,1,5,6,14,15,19,20]`); the echo **tracks** the selector for 1..5
  and selector **0 reads back as 1**; a recall leaves **all 79 ids identical**;
  and a stream-19 poke into `id 38` went 0 → 1 with **exactly one id differing
  out of seventy-nine**, restored to zero difference by a recall.

  **THE CURSOR DOES NOT SURVIVE A RECALL**, which is the opposite of what
  `docs/EAGANMATRIX_FORMULAS.md` warned. It persists across plain
  `configToMidi` requests *within* a preset and a preset change drops it — so
  the +19%-per-snapshot cost cannot reach the idle poll, and "park it on close"
  is a nicety rather than a requirement.

  **THE BOUND**: one id, one formula, once. The header's precedence rules are
  untested — `idFormOp` was chosen because it sits in none of those chains — and
  a write into a formula the patch DOES use is untested because **the probe
  refuses it**. That guard was a sentence in a comment for an hour before it was
  code, and the first thing it did once written was refuse formula 3, which the
  loaded preset uses and which the run before it would have written into.

### A FORMULA READOUT MUST SAY WHICH FORMULA IT IS DESCRIBING

- **A FORMULA READOUT MUST SAY WHICH FORMULA IT IS DESCRIBING, because
  `ccFormSel` IS A CURSOR.** Built 2026-08-05, against firmware 10.52. A cell
  says `formula E` and the protocol says nothing more until `ccFormSel` has
  been sent; the band's readout is what sends it and draws the three ids —
  `idXMacr`/`idYMacr`/`idZMacr`, 27/28/29 — that are the only place in the
  whole protocol the instrument states which macros a preset uses.

  **THE HAZARD IS THE CURSOR AND NOT THE DECODE.** `ccFormSel` survives the
  request that used it, so there is always a block that arrived last and it is
  only sometimes about the cell under the finger. Three things carry the guard:

  1. `events.FormulaRead` carries the **selector**, taken from the echo the
     DEVICE sends in the message immediately before stream 19 opens (index 501
     against 502 in the committed capture) — never from what was asked for. A
     dump describing another formula is not an answer and does not end the
     wait.
  2. `Matrix.selected["formula"]` is the cell's own value filtered through
     `patch_points.formula_selector`, which states the two banks (1..22 and
     23..44) in one place.
  3. `MatrixPointBand.formulaKnown` compares the two, and refuses `0 === 0`
     first: a cell naming no formula is 0 and a readout holding none is 0, and
     a comparison that let those match would draw a block over every
     non-formula cell.

  **THE JOIN IS A BINDING AND NOT A MODEL FIELD.** It reads `Matrix.formula`
  and `Matrix.selected`, so QML re-evaluates when either moves. A property
  folding the two together would need `formulaChanged` emitted from all five
  places the selection or the cells move, and a missed one is
  `dataChanged(…, roles)` omitting a role — the model right and the delegate
  never asking again. It is asserted at the PIXELS
  (`tests/test_formula_read.py`), because a model test cannot say a model
  reaches them.

  **WHAT THE READOUT DOES NOT DO.** It does not write: formulas ARE writable
  (F4, above), but every formula this grid can name is one the loaded patch
  USES, and "inaudible whether or not it lands" is the entire safety argument
  for the one formula write ever made here.
  `test_nothing_here_can_write_a_formula` asserts no `ccStream` on any stream
  reaches the port across the whole read path. It does not seed from the
  database either — snapshots carry `formulas`, but a cached block predates any
  edit and would put a second provenance question on a readout whose only job
  is to answer one.

  **WHAT IT COSTS.** One `ccFormSel` and one `configToMidi`; the reply is a
  whole ~690-message dump, ~1.4 s, which is why it is a button and not
  something that follows a tap. The cursor then rides every later dump in the
  same preset — +79 sData pairs, ~+587 bytes on each snapshot `_remember`
  writes — bounded and self-clearing, because the cursor does not survive a
  recall. Nothing parks it: there is nothing to park it to that is not itself a
  formula, and selector 0 reads back as 1.

### `_note_formula` RUNS AFTER `_apply_facets`, AND THE ORDER IS THE RULE

- **`_note_formula` RUNS AFTER `_apply_facets`, AND THE ORDER IS THE RULE.**
  Found by the first run of `tests/test_formula_read.py`, 2026-08-05.
  `_apply_facets` is what publishes a preset change, and a preset change drops
  the block AND any outstanding request — so with the formula noted FIRST, a
  dump that both carried the block and named a new preset adopted it and then
  threw it away in the same call: two publications, `read` then `none`, for a
  formula nobody could still be looking at.

  **IT IS AN ORDERING AND NOT A SECOND GUARD**, which is the part worth
  keeping. The rule being expressed is *a request made about the preset you
  have just left may not be answered by a dump of the one you are now in*, and
  a flag checked in `_note_formula` would be a second copy of a fact
  `_publish_identity` already owns.

  **THE BOUND**: on real hardware the case may be unreachable — the cursor does
  not survive a recall, so a dump that changes the preset should not carry
  stream 19 at all. The ordering is not resting on that: the session's FIRST
  named dump is a preset change from `""` by construction, which is the shape
  the test actually met.

### A cached dump must mean "as it LOADS", not "as it was last seen"

- **A cached dump must mean "as it LOADS", not "as it was last seen".** Only
  the dump answering a recall is kept, and the first touch of any control
  cancels that. Otherwise the idle poll files somebody's tweak as the preset's
  own state, and the next recall paints it and is then contradicted by the
  device 1.4 s later.

### A CHANNEL FILTER ON THE MIDI RING HIDES EVERY SYSTEM MESSAGE

- **A CHANNEL FILTER ON THE MIDI RING HIDES EVERY SYSTEM MESSAGE, and the ring
  is right to do it.** `Ring._walk` refuses a channel match to any status at or
  above `0xF0`, deliberately and with a comment saying so: `status & 0x0F` would
  invent a channel for one — 8 for a clock, 14 for an active sense, 0 for a
  sysex — which is the `probe_standard_midi.py listen` bug one layer down.

  **The consequence is the trap, not the rule.** The two things a reader most
  wants to narrow to and the one thing they most want to see are mutually
  exclusive: ask for channel 16, where every configuration message on this
  instrument lives, and the first sysex this firmware ever sends is filtered
  away. Nothing warns; an empty pane looks the same either way, and the honest
  negative from a quiet wire — *nothing arrived* — is exactly what a narrowed
  filter counterfeits.

  Measured shape of the same problem from the other side: **`types` is an
  allow-list of status high nibbles, so it cannot express a predicate that
  crosses type and channel.** "Hide the configuration bulk" IS such a
  predicate — ch16 poly key pressure — and there is no way to ask for it. What
  makes the `NO BULK` chip honest anyway is a corpus fact rather than an API
  one: **in 45,029 committed messages, including 15,814 of real MPE playing,
  every single 0xA0 is on channel 16.** So dropping the nibble outright drops
  the dump carrier and nothing else *on this instrument*. It would also drop
  genuine per-note aftertouch if this firmware ever sent any, which it never
  has.

  `osmose/qt/models/wire.py` states both at the `CHANNELS` and `KINDS` tables,
  `CH ALL` is the resting state of the channel chip for the first reason, and
  `0xF0` is in every restricted kind set without exception for the second.
  `tests/test_wire_view.py::test_a_system_message_survives_EVERY_kind_filter`
  is what holds the second; the first is a property of the ring and is
  documented rather than defended, because defending it in the model would mean
  filtering after the walk and paying exactly what the filter exists to save.

### THE OUTBOUND HOLD IS A SECOND GATE AND MUST NEVER BE THE RECALL GATE

- **THE OUTBOUND HOLD IS A SECOND GATE AND MUST NEVER BE THE RECALL GATE.**
  Written 2026-08-05, building the control socket's `yield`/`offline` modes and
  its `midi.pause` verb (`docs/superpowers/specs/archive/2026-08-05-control-socket-design.md`).

  `RecallGate` is the most safety-critical piece of state in this system — it
  is what keeps the app from transmitting during a preset change, which the
  Osmose does not survive — and **it is opened by a dump ARRIVING**
  (`Engine._inbound` calls `_driver.open_gate()` unconditionally on every
  harvested collection). So a remote hold that borrowed it would be released
  by the very next thing the instrument said, which is not what *"the remote
  control has the instrument"* means. Worse, it would put a person's request
  and a safety invariant on one flag, where the wrong path clearing it is a
  silent hazard rather than a visible bug.

  `core/driver.OutboundHold` is a separate two-line object beside it. Both are
  consulted, neither can release the other, and `tests/test_outbound_hold.py`
  asserts exactly that in both directions:

  ```
  driver.outbound_hold.hold(); driver.recall_gate.close()
  driver.open_gate()            # what a dump landing does
  -> recall_gate.closed is False AND outbound_hold.held is True
  ```

  **Every sending path asks ONE question**, `Driver.silent`, rather than
  gaining a second `if`. This file already carries the cautionary tale in its
  own comments: the clock master's pulse timer is separate from the flush, so
  nothing gating the flush applied to it and it pushed 48 messages a second
  straight through every recall. A second reason to be quiet had to arrive as
  a widening of the question every path already asks, or the next path is
  written without it. The paths are `send`, `flush_now`, `tick`,
  `select_preset`, `enable_change_reports` and `request_dump`, and the test
  provokes each by name.

  **`select_preset`'s exemption is written out at the one place it applies.**
  It goes out through a CLOSED recall gate on purpose — changing your mind
  mid-load is a person at the panel, and refusing it would leave them looking
  at a preset they have moved on from for up to three seconds. The hold is NOT
  that exception: a client holding `yield` has said the panel is not the one
  driving, and a preset change is the loudest thing this app can send. Folding
  it into `silent` would have made the exemption invisible.

  **Nothing is dropped.** `Driver.tick` keeps its queue while held, so
  `midi.resume` releases what was asked for during the pause. The clock pulse
  is the one exception and drops, for the reason it drops through a recall: a
  clock that catches up by firing forty at once is worse than one that missed
  them.

  `Engine._may_poll` refuses while held too, and that is not about traffic —
  `request_dump` would refuse anyway. It is about not OPENING a collection
  nothing can fill: `_ask` opens the capture before the request leaves,
  because the answer starts arriving immediately, so a poll during a hold
  would arm the sync backstop against a dump nobody asked for and report a
  timeout every period.

### A GATE THAT STOPS *US* MUST NOT ALSO STOP THE REMOTE SENDER IT WAS OPENED FOR

- **A GATE THAT STOPS *US* MUST NOT ALSO STOP THE REMOTE SENDER IT WAS OPENED
  FOR.** Found live against real hardware, 2026-08-05, on the exact report
  "picking a patch didn't get sent to the synth": `midi.subscribe` closes
  `OutboundHold` as its own `yield` claim
  (`Engine.set_outbound_paused(True)`), and `midi.send` — the SAME
  connection's own sending path — went through `Engine.send_raw()` into
  `Driver.send()`, which asked `Driver.silent` whether traffic could leave.
  `Driver.silent` includes `outbound_hold.held`, which the subscribe had
  just set. The proxy was asking its own claim for permission to use the
  thing the claim exists to grant it, and every message was swallowed with
  no error — `sent: 0` if anyone had checked the reply, which nothing did,
  because the wire protocol has no room to say "accepted but discarded."

  Diagnosed off the Pi's own wire ring (`osmosectl wire tail`), not off a
  log line: **zero bytes** of two attempted recalls ever left the Mac,
  against only the periodic ch16 cc111 heartbeat. `--log debug` would not
  have shown this either — `Driver.send` returning 0 is not logged as a
  refusal, the same silence `flush_now`'s and `tick`'s callers already
  accept, because in THEIR case a held send is meant to queue and retry, not
  vanish.

  **The fix is not a bypass of `OutboundHold`, only a narrower one than
  `select_preset`'s.** `Driver.send` gained `honour_hold: bool = True`.
  `RecallGate` stays unconditional — it is hardware safety, and no caller,
  remote or local, gets to opt out of it, unlike the exemption
  `select_preset` already carries. `OutboundHold` alone is skipped when
  `honour_hold=False`, and `Engine.send_raw()` — `midi.send`'s only caller —
  is the one place that passes it. Every other caller of `Driver.send`
  (there is currently only the one, through `read`) is unaffected and still
  asks the full question.

  **The general shape, for the next gate:** a hold exists to say *"stop
  sending as the LOCAL driver"* — it is a distinction between WHO is
  driving, not a blanket silence — so a hold must be asked per-caller
  identity and not folded into the one flag every path already shares.
  `Driver.silent` remains right for `flush_now`/`tick`/`enable_change_reports`
  /`request_dump`, which are all the front panel's own path; it was wrong
  for the one call that IS the remote sender the hold was raised to let
  through. `tests/test_engine.py`'s
  `test_send_raw_is_NOT_held_by_the_OUTBOUND_hold_it_itself_closed` and
  `test_send_raw_is_still_held_by_the_RECALL_gate` hold both halves apart.

### A STATE FLAG READ AFTER THE OPERATION THAT MIGHT FLIP IT MISSES ITS OWN TRANSITION

- **A STATE FLAG READ AFTER THE OPERATION THAT MIGHT FLIP IT MISSES ITS OWN
  TRANSITION.** Found while building the looper's first rung (2026-08-05):
  `Engine._pump_looper` called `Player.pump()` and THEN asked
  `self._player.playing` to decide whether to publish `LooperState` — and
  the exact tick a take finishes is the one where `pump()` itself flips
  `playing` from `True` to `False`, since `Player.pump` stops itself the
  moment the last message goes out. Reading the flag afterwards saw the NEW
  state and concluded there was nothing to say, which is backwards: that is
  the one tick the surface most needed told, because it is the last chance
  to announce "no longer playing" before the state goes quiet for good with
  nothing watching it change again.

  The symptom was silent and durable rather than a crash: `Engine.snapshot()`
  — and so every QML model seeded from it — kept reporting `playing: true`
  for a take that had, internally, already finished, until some UNRELATED
  event happened to trigger a fresh `_publish_looper` and incidentally
  correct it. A `Panel`-harness test caught it (`panel.tick()` in a loop
  until `not engine.snapshot().looper.playing`, which never became true)
  rather than any manual inspection — the same shape as `Driver.send`
  returning 0 with nothing logged as a refusal, two entries up: a widening
  gap between what the object actually holds and what the last publication
  said, with no error anywhere to notice it opening.

  **The fix: read `was_playing = self._player.playing` BEFORE calling
  `pump()`, and publish if `was_playing` regardless of what `playing` reads
  afterwards** — not "publish if playing now", which is the exact
  before/after confusion that hid the bug. The general form: any `_publish_*`
  that decides whether to speak by re-reading the state it is ABOUT, after
  calling the thing that might have just changed it, has a one-tick blind
  spot at precisely the transition that state exists to report. Take the
  BEFORE snapshot first, always, the way `_hotplug`'s own `was = self._connected`
  already does one screen up in `engine.py` — this is that same rule,
  rediscovered.

### A TAKE THAT ENDS ON AN UNRELEASED NOTE FREES ITS CHANNEL THE INSTANT THAT NOTE IS SENT

- **A TAKE THAT ENDS ON AN UNRELEASED NOTE FREES ITS CHANNEL THE INSTANT
  THAT NOTE IS SENT, not when something later releases it.** Found while
  building §4's stacking (2026-08-06), and it cost three failing tests
  before the cause was clear: `Player.pump()`'s own end-of-events check
  (`if self._next_index >= len(events): self.stop()`) runs INSIDE the same
  `pump()` call that just sent the take's final message, and `Player.stop()`
  unconditionally releases every channel-pool reservation this `Player`
  holds. A `Take` whose last recorded event is a note-on with no matching
  note-off — a single-message test fixture, or a genuine recording
  truncated mid-note — therefore reserves a pool channel and gives it back
  in the SAME call, with no tick, no test assertion and no other `Player`
  ever able to observe it as "still held".

  The first three stacking tests in this file were written with exactly
  one event per take (`Take(events=((on, 0.0),), duration_s=0.0)`, the
  shape every pre-stacking `Player` test already used, since a channel
  reservation was not a thing those tests had any reason to care about) and
  every one of them failed with the SECOND take landing on the FIRST take's
  own channel — because the first take's reservation had already been
  released, silently, before the second take's note-on ever asked the pool
  a question. `assert wire.sent[1].channel != on_b.channel` read `1 != 1`
  and gave no hint that the take on the left had already finished.

  **The fix, for a test (not for the mechanism — `Player.stop()` releasing
  on finish is correct and is what makes a naturally-completed take never
  leak a reservation): give a "held" take a second, far-future event** — a
  note-off, or any other message, timestamped well past whatever the test
  actually pumps to — so `_next_index` never reaches `len(events)` and the
  `Player` keeps reporting `playing` (and its reservations) for as long as
  the test needs it to. `tests/test_looper.py`'s own stacking section
  states this in each affected test's docstring rather than leaving the
  extra event unexplained. **The general form: a resource released on
  "finished" is released at the FIRST moment nothing is left to process,
  which for a short or minimal fixture can be the very call that also
  created it** — the same shape as `Take.duration_s` being the SPAN
  recorded and not `events[-1][1]` (`Take`'s own docstring, `looper.py`): a
  structure with an implicit "and then it's over" needs an explicit event
  past the point being tested, or the test never sees the state it thinks
  it is asserting about.

### A SETTING'S APPLIER STARTS ON A CAPTURE OPENED AFTER ITS RECALL

- **A SETTING'S APPLIER STARTS ON A CAPTURE OPENED AFTER ITS RECALL, AND STOPS
  WHEN THE NAME MOVES.** Found 2026-11-23, in review of
  `osmose/core/setting_apply.py`, and pinned by tests rather than measured on
  the instrument. "A dump arrived, it opened `s_Mat_Poke` and it names the
  setting's preset" was the first rule for starting the run, and it is not
  enough: `Conversation.admit` takes a leftover that names the awaited preset
  as the ANSWER (the name rescue, written for a collector that swallowed the
  announcement), so recalling a setting of the preset ALREADY LOADED, inside
  the idle poll's dump of that very preset, hands the applier a dump that
  passes all three tests and describes the moment before the recall — while the
  instrument may be reloading. The applier therefore keeps the collector's
  capture id at the moment the recall went out (`horizon`) and refuses any
  capture at or below it, or with no id at all. Pinned by
  `test_a_leftover_naming_the_SAME_preset_does_not_start_it`.

  **The same test found the cost, which is a pre-existing fault and not this
  feature's:** that leftover also spends the recall's one-dump rate-limit
  exemption, so the real configuration ~1.4 s later is discarded by the storm
  rule (`ignored: ... minimum is 2.00s`) and the run ends on its backstop with
  nothing sent. The failure is safe and silent. `TODO.md` holds it.

- **...AND A PRESET CHANGE MADE ON THE INSTRUMENT NEVER PASSES THROUGH
  `recall()`**, so nothing there can stop a run. The gate stays open, the next
  formula read is answered by the NEW sound, its echo matches the selector it
  asked for, and the setting would be poked into a preset it was not saved
  for. `Applier.step` compares `engine._name` with the setting's preset before
  EVERY phase's work, so nothing more leaves once the name has moved
  (`test_a_front_panel_preset_change_mid_apply_aborts`). **What neither check
  covers:** a front-panel change to a DIFFERENT preset that carries the SAME
  name, which a comparison of names cannot see.

### A SAVE ON THE OSMOSE WRITES THE SLOT THE EDIT WAS LOADED OVER

- **A SAVE ON THE OSMOSE WRITES THE SLOT THE EDIT WAS LOADED OVER.** Found
  2026-12-08, firmware 10.52. `rhodes` 0.8 had been loaded over factory
  `strikey` (bank 34, program 68) by `load_matrix_patch.py` and saved from the
  instrument's own panel the day before. A recall of 34:68 then answered with
  the name `strikey`, 67 cells where the capture in osmose-data has 64, the
  eleven cells of the patch and formula A' filled in — after recalling two
  other presets in between, after a power cycle, and when selected on the
  instrument with nothing sent from here. The name, the control text, the six
  macro values and all 18 formulas the factory patch uses were unchanged.

  Repaired the same day: the eleven cells written back from the capture, A'
  overwritten with the block read from an untouched formula (selector 26), the
  owner saved again, and a recall of another preset and then 34:68 read back
  identical to the capture. The next patch was written over a loaded USER
  preset with no recall and DUPLICATED on the panel: the new slot held it
  across a reload, and 34:68 was still factory.

  **What this does not establish:** which panel action wrote the factory slot
  (the owner's account was "save (duplicate)"), or whether any MIDI recall
  reaches a user preset — none has been tried outside banks 30-34.

### A CONFIG POKE THAT RETYPES A FILTER SLOT TAKES ON ONE DSP OF THREE

- **A CONFIG POKE THAT RETYPES A FILTER SLOT TAKES ON ONE DSP OF THREE.**
  Measured on the keys 2026-12-07, firmware 10.52, with `rhodes` 0.3 over
  `tine`: a stream-20 poke retyping an oscillator-filter slot read back
  correct, and played from the keyboard two notes in three were silent and
  one note of every triad. Twelve notes of twelve had sounded when injected as
  channel-1 note-ons, because those all land on the one DSP that took the
  change — so an injected test passes on a patch that is two-thirds dead.
  Fifteen notes on fifteen member channels is the test that shows it (6 of 15
  dead on 0.3, none on 0.6). `rhodes` 0.5 onward writes cells and formulas
  only. **Not measured:** whether the 24 ids the CONFIG editor writes behave
  the same way; none of them retypes a slot that a loaded patch routes through.

### A NEW NAME IS ANSWERED WITH A DUMP, AND A DUMP MOVES THE MATRIX CURSOR

- **A NEW NAME IS ANSWERED WITH A DUMP, AND A DUMP MOVES THE MATRIX CURSOR.**
  2026-12-07, writing `scripts/load_matrix_patch.py`. With the preset name
  sent ahead of the cells, two or three cells of nine landed nowhere on every
  attempt: the instrument answers a name with a whole configuration, and the
  row and column are a cursor its own dumps move. Two more losses the same
  afternoon, each named by the read-back: bursts of 24 messages at 60 ms lost
  whatever was in the second burst, and a burst that ended between a cell's
  column and its value lost that value. The loader sends formulas, config,
  cells and then the name; a burst is one cell or two pokes at 120 ms and
  never ends inside a write; and a patch that does not read back whole is
  sent again, out loud, up to three times.
