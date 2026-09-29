# M0 — what the instrument said

**Measured 2026-07-31, on the Osmose, over USB.** Two results, and they are the
two largest protocol findings this project has had since the patch points. One
of them makes a read cost two messages where it cost six hundred; the other
makes a macro have 16384 steps where it had 128.

The session plan that produced these — the order, the budget, and what blocks
what — was `docs/M0_HARDWARE_SESSION.md`, removed 2026-08-04 once the session
had been run and its answers landed here (`git log --diff-filter=D --name-only
-- docs/` retrieves it). **This file is the answers**, in one place, because they are cited
from several documents and because the session's own instruction was that a
probe whose answer is not written down has to be run again, and running it again
needs the instrument.

Each finding below says what is **proven**, what is **not**, and **what would
settle** the part that is not. That split is the point of the file. Two wrong
conclusions in this project came from watch windows in which nothing actually
happened, so an unrun test is recorded as unrun and never as a negative.

| | |
|---|---|
| `docs/OSMOSE_MIDI_PROTOCOL.md` | the wire protocol — where both findings live as protocol facts |
| `docs/superpowers/specs/archive/2026-07-31-v2-value-resolution-design.md` | what the 14-bit answer means for the surface |
| `scripts/probe_relative.py` | performs finding 1; its header is the reasoning |
| `scripts/probe_macro_lsb.py` | performs finding 2; likewise |

---

## 1. A channel-2 delta of 64 is a read

### What is proven

**Sending a relative delta of 64 on channel 2 changes nothing, and the device
echoes that parameter's current absolute value back on channel 1.** That echo is
a **two-message read** of a single parameter, where the only prior option was
`configToMidi` — about 620 messages and ~1.4 s for the whole configuration.

Swept across **all 25 CC-addressable parameters** in the map — the six macros,
FX mix and the six FX dials, the three EQ controls, both gains, the four
compressor controls, pressure glide, and the two output levels:

- **25 of 25 echoed.**
- **Every echo matched a full dump taken immediately before it**, which is what
  makes this a read rather than a coincidence: the comparison is against the
  device's own statement of its state, not against what we believed we had set.
- **Nothing was written.** A dump taken afterwards agreed with the dump taken
  before.

**Delta 0 is destructive, and that is the trap.** Nothing in the protocol says
which value means "no change", and the conventions in the wild disagree —
binary-offset centres on 0, two's-complement and sign-magnitude both centre on
64. The wrong guess does not fail, it *writes*: delta 0 drove EQ tilt from 64 to
0. The probe targets EQ tilt for exactly this reason — a tone change, documented
as 64 = flat, and restorable — rather than a gain.

`haken.CH_RELATIVE` is that channel. It has been defined since the beginning and
its comment still says "unused here".

### What this does not reach

- **The ten stream-20 pokes** — the FX algorithm, bend range, the pedals, the
  preserve flags. They have no channel-1 form at all, so there is nothing for a
  relative control to echo.
- **The patch points**, and everything else a dump alone carries: the preset
  name, the six macro labels, the control text, the tags, and the matrix. A read
  is an economy on *values* and never a replacement for the dump.

### What is not proven, and what would settle it

| open | what would settle it |
|---|---|
| whether an echo is reliable **mid-drag**, when the surface is already sending on channel 1 at 62.5 messages a second | send a read while a drag is in flight and check the echo arrives, is attributable, and does not disturb the drag |
| whether a read is safe **across a recall** — the standing rule is that a write which reads back correct is not a write that lasts, and the analogous question for a read is whether one issued near a preset change is answered for the right preset | issue reads at measured offsets either side of a recall and compare each against the dump that recall produced |
| whether it holds on **another unit or another firmware** | run `probe_relative.py` on a second instrument |
| what the **rate limit** is — 25 reads is 50 messages, and nothing establishes how fast they may be issued | sweep the 25 at decreasing intervals until an echo is dropped |

---

## 2. The Osmose accepts a 14-bit macro

### What is proven

`scripts/probe_macro_lsb.py test`, against the instrument:

```
  macro 1
    T1 documented order (lsb, msb) : 14-bit
    T2 reversed order   (msb, lsb) : 7-bit
    T4 still there 8s later        : held
  m7
    T1 documented order (lsb, msb) : 14-bit
    T2 reversed order   (msb, lsb) : 7-bit
    T4 still there 8s later        : held
  T3 latch: the fraction was CONSUMED
```

**The Osmose accepts an inbound fraction. A macro has 16384 steps, not 128.**
This was the open question the whole of the value-resolution design was gated on,
and the answer is yes.

Four things follow, each of them load-bearing somewhere:

- **It works in both banks.** Macro 1 is one of the six the surface actually
  draws — a front-panel macro, which `HakenMidi.h` describes as only
  *optionally* 14-bit. m7 is extended, which the header says is *always* 14-bit,
  and which no Osmose preset uses, so it is the quietest place the mechanism can
  be observed. Both came back 14-bit. The probe tested one of each precisely
  because a mixed answer was the third possibility.
- **Order is not negotiable: prefix first.** Reversed, the macro landed 7-bit
  and the fraction was left *pending* inside the device — exactly what the
  header predicts (*"cc86 and cc97 values not applied until subsequent macro cc
  arrives"*). This is why `control_14` returns the pair as one list and why the
  design asserts, rather than assumes, that nothing is ever interleaved between
  a prefix and its MSB.
- **A fraction is durable.** Still reported 8 s later, on both macros. There is
  no internal 7-bit path quantising it away a moment after it is accepted.
- **A fraction is CONSUMED by the macro CC it precedes, not latched.** A bare
  macro CC that follows does not pick it up. So a stale prefix cannot bleed
  sideways into another client's macro write, and two editors on one wire cannot
  silently desynchronise through this mechanism.

That last one is worth dwelling on, because it is the uncommon case where a
defensive choice turned out to be the measured one — twice, in two different
files:

- `wire/dump.py`'s decoder clears its prefix register on the *next* channel-1
  CC of any kind. It was written that way because the device's behaviour was
  unknown and consuming was safe under either answer. The device consumes, so
  the decoder now mirrors the receiver exactly rather than merely erring towards
  safety.
- The value-resolution design **rejected** the obvious "skip the prefix when the
  low seven bits have not changed" optimisation, partly on the grounds that it
  relied on a latch nobody had measured. The measurement makes that stronger
  than caution: because the fraction is consumed, a skipped prefix does not
  leave the previous one in place — the header's rule that a macro cc with no
  cc86 before it has a low seven bits of zero applies, and the skip would
  silently write a value the panel never showed.

### The structure is always there, and the fractions are normally zero

`probe_macro_lsb.py read`, on the same device, in one dump: **48 × CC 86 and
42 × CC 97**, **90 of 90 macros reported**, and **every fraction zero** in that
preset. Those counts are the bank sizes and nothing else — 6 + 24 + 18 = 48 for
macros i–vi and m7–m48 behind CC 86, and 42 for m49–m90 behind CC 97.

Two consequences:

- **A dump always carries the prefixes**, whatever the parameter map says. So
  `bits: 7` must remain a *working* configuration rather than merely an untested
  one: a 14-bit reading arriving at a 7-bit parameter has to narrow, not raise.
- **A nonzero fraction can only have come from us**, which is what made the test
  sharp. It is also what makes the restore verifiable.

### What is not proven, and what would settle it

| open | what would settle it |
|---|---|
| **T5 — does a fraction survive a front-panel encoder touch?** The mainboard may round-trip macros through a 7-bit path of its own, which is the analogue of the across-a-recall question for this parameter. **It was not run**: it needs a person at the instrument to turn an encoder | `probe_macro_lsb.py test --panel`, with somebody there. The probe asks, waits, and refuses to conclude if nothing happened |
| whether this holds on **another firmware or another unit** | re-run `probe_macro_lsb.py test` after any firmware update, and on a second instrument if one is ever to hand. The whole result rests on one unit at one version |
| whether a fraction survives a **recall** | it is not a meaningful question here and the probe's header explains why at length: a macro value is part of the preset and a preset load is *supposed* to replace it, so a recall test could only report "the new preset set its own macros". The preserve flags govern surface processing, pedals and encoding — not macro values |
| whether the **extended macros** (m7–m90) are usefully addressable at all | not a resolution question. m7 was written to and read back, so the addressing works; nothing here says what any of them does in an Osmose preset |

**Macros 46 and 88 remain refused.** Both resolve to channel-1 CC 117, the DSP
ping, whose arrival silently disables `haken local control`. `router.py` blocks
CC 117 outbound, so the app has never hit it; a probe talking to rtmidi directly
would, so `probe_macro_lsb.py` enforces the refusal itself. `haken.set_macro`
still has no guard of its own.

---

## 3. Two observations from the same session

Recorded as observations, not identifications. Both were seen while watching the
wire for something else, which is exactly when a thing that changes on its own
gets mistaken for a parameter.

**The Osmose volunteers CC 111 on channel 16 about every ten seconds,
unprompted, value 1.** It is written down because an unexplained periodic
message is the kind of thing that quietly becomes part of somebody's evidence —
a "response" to a command that in fact arrived on its own schedule.

**SETTLED, and the answer was already in this repository when the question was
asked.** This paragraph offered two settling conditions and said "that is the
whole of what is known"; the first was ALREADY MET, twice over. The header
defines **`ccEdState = 111`, the instrument's state information for the editor
(`HakenMidi.h:876`)** — a bitfield of `sLedBits` (LED colour) and `sAesBits`
(AES rate), which is why the ch16 display table at `:204` calls cc111 `LedAes`
— and `docs/VENDOR_DOCUMENTATION.md` had already decoded it correctly. The
observed values check out exactly: **value 1 = ledBlue + aesInputNone in 26
occurrences; value 6 = ledYellow ("download, etc") in 6, and all six are in the
three recall-driven captures**, none in `front-panel-change` or the
performances.

So the document that asked the question was never told the answer. That is the
failure worth naming — not the unknown, but a question and its answer sitting
in one repository with nothing joining them.

It is `CC.ED_STATE` in `osmose/wire/haken.py` now, and `haken.is_heartbeat`
tests for it. **It is also NOT what this project called "the DSP ping"** — that
name pointed at CC 117, which on channel 1 is the macro `m46`/`m88` and has
never appeared on channel 16 in any capture here. CC 111 is the real
unprompted traffic, and the only unprompted traffic there is.

**CC 82 is `LOOP_DETECT` (`ccLoopDetect`), and it changes between any two
dumps.** It is a diagnostic. It is already named in `haken.py` and it is not in
the parameter map, so nothing reads it as a control — but it will show up in any
by-hand diff of two dumps, and it must not be mistaken for a parameter that
drifts on its own.

---

## 4. The instrument was put back

Every probe restores what it touched, including on Ctrl-C, and every restore is
verified against a fresh dump rather than against what we believe we sent. After
the session:

- **macros back to their original values**
- **EQ tilt back to 64** — the parameter delta 0 moved
- **no non-zero fractions left behind** — checked by reading the pairs back,
  which is decisive precisely because every fraction is normally zero
- a **604-message dump**, **72 matrix entries**, **25 cells**

That last line is the shape of a healthy dump and is worth keeping as a
reference: a good configuration dump is ~600 messages, an announcement is about
twenty, and anything in between is a truncation.

---

## 5. The YAML change the 14-bit answer calls for is blocked on the loader

**`osmose/params/osmose.yaml` was deliberately left alone.** This section records
what the change is, why it was not made, and what does it — because a YAML file
declaring keys nothing reads is worse than one that does not.

The value-resolution design § 1.4 specifies, for each of the six macros:

```yaml
  - { id: macro_1, label: Macro 1, page: macros, widget: knob, tier: A, category: macro,
      bits: &macro_bits 14, midi: { kind: cc, cc: 12, lsb_cc: 86 },
      range: [0, 16256], default: mid }
```

— `bits` anchored once so the six cannot drift apart, `midi.lsb_cc` naming the
prefix CC, `default: mid` so the midpoint follows the resolution, and the range
widened to **0–16256**. That is `127 << 7`, and it is Haken's own `max14 =
0x3F80`. **Not 16383**: with `hi = 16256` a full-scale seven-bit reading of 127
widens by shifting to exactly `hi`, so the endpoint is reachable from a dump; at
16383 it would land 127 units short and full scale would be unreachable from any
dump the device ever sends.

**`osmose/params/loader.py` supports none of it**, and each key fails silently in
its own way:

| key | what the loader does today |
|---|---|
| `bits` | not in `_build_param`'s `known` set, so it lands in `Param.extra`. `param.bits` does not exist; nothing reads it; the YAML looks correct and declares nothing |
| `midi.lsb_cc` | `_build_midi` reads named keys and drops the rest, with no `extra` bucket at all. Discarded in silence |
| `default: mid` | goes through `int(entry["default"])`, which raises a bare `ValueError` — not a `ParamMapError`, so not a message that says which entry or what to do |
| `range: [0, 16256]` | accepted, and this is the dangerous one. `haken.control(12, 8191)` raises inside the flush loop, which logs and continues, so the six knobs would move on screen and put **nothing** on the wire — one error line per flush, on hardware, in a log nobody is reading |

The design already names this: **§1's loader work, the YAML at 14, and A6's
`messages_for` dispatch are one commit.** Any two of the three without the
third is a silent failure. It is **B1** that carries it — A1 was supposed to and
carried `loader.py` and `osmose.yaml` verbatim instead, which is recorded in §8
and §9.5 of the design rather than quietly renumbered, because "we chose seven"
and "nothing can say fourteen" are different states.

**What has landed**, and is why the gap is only the declaration:

- `Dump.macro_lsb`, keyed by `(prefix_cc, msb_cc)` so the two banks do not
  collapse onto one CC number, consume-once (A2, `osmose/wire/dump.py`).
- The `"86,12"` snapshot round trip, so fractions survive the database, and
  `Reading`, so a value and the resolution it was stated at travel together
  (A3, `osmose/core/state.py`).

`values_from_dump` therefore returns `bits=7` for everything, and says so in its
own docstring. That is honest rather than wrong: with no `param.bits` and no
`midi.lsb_cc`, nothing can say which of `dump.macro_lsb`'s pairs belongs to
which parameter. The fractions are decoded and cached; only the declaration is
missing.

---

## 4. Two more answers, measured the same evening

Both are cheap reads with nothing written, and both narrow what the channel-2
echo is good for.

### 4.1 A macro's echo is SEVEN bits. P3 — answered, no.

Reading a macro over channel 2 returns **one message**, the macro's own CC with
its MSB, and **no `ccFracIM48` in front of it**:

```
  macro 1 (cc12), no prefix sent   ->  ch1 cc12 = 48
  macro 1 (cc12), cc86=0 first     ->  ch1 cc12 = 48
  eq_tilt (cc83), the control      ->  ch1 cc83 = 64
```

Sending a prefix on the way in does not make one come back. So the two
mechanisms are asymmetric, and the asymmetry has a consequence worth stating
before anything is built on it:

> **A macro can be WRITTEN at fourteen bits and READ back at seven.**

The fraction is only ever recoverable from a dump. That is not fatal — a dump
carries every fraction, and the surface caches it — but it decides one thing
about the answered ring: on a macro, a closed ring can only mean *the top seven
bits are confirmed*. A fine adjustment inside one MSB step will close the ring
without having confirmed the thing that actually moved. Either the ring means
something weaker on macros and says so, or a macro's confirmation waits for a
dump. That is a design decision for B2 and it should be taken deliberately
rather than discovered.

### 4.2 An extended macro DOES echo. P2 — answered yes, with a caveat.

`ch2 cc40 = 64` returns `ch1 cc40 = 64`, which is `zero14 >> 7` — the value
every extended macro holds in this preset. So the echo reaches m7–m90 and is not
restricted to the twenty-five parameters `osmose.yaml` declares.

**The bank is not disambiguated by this measurement, and cannot be by this
preset.** `cc40` is m7 behind prefix 86 and m49 behind prefix 97, and both read
64 here because every extended macro is at rest. Sending the prefix first
changed nothing observable. Settling it needs a preset in which m7 and m49 hold
*different* values — which, per §1, may not exist in this library, and which the
`Dump.macros` change is the way to find out.

### 4.3 CC 82 rides along with an echo

Several reads returned `ch1 cc82` and `ch16 cc82` alongside the answer —
`ccLoopDetect`, with a different value each time. It is a diagnostic and not a
parameter, but a read path that assumes "one message out, one message back" will
see it. **Match the echo on its CC number; do not take the next message that
arrives.**

---

## 5. Bank 34's rows do not match the instrument

Found by accident, while testing whether a preset recall clears the formula
cursor. It does — and the recall landed on a different preset than the database
predicted.

**The database is one slot high around its gaps.** Measured by recalling a wire
slot and reading back the name the device reports:

```
 wire prog  device holds              database says at N
        74  'telecasta'               'tb seq-3os'          (db has telecasta at 75)
        75  'tesla pad'               'telecasta'           (tesla pad is absent)
        76  'the analog'              — no row —            (db has the analog at 77)
        77  'the touch satur'         'the analog'          (db has it at 78)
        78  'tinette'                 'the touch satur'
```

**Bank 34 holds 81 rows across programs 0–97, with seventeen gaps** — 34, 37,
41, 43, 46, 50, 58, 61, 64, 68, 73, 76, 80, 86, 89, 92 and 95. Those are not
recorded empties; the database has no empty rows at all. They are slots with no
row, and at the two probed (50 and 76) **the instrument has a preset there**.

**It is the shifted-slot bug, and `repair_shifted_slots.py` was written for it.**
That script's own header records the mechanism and the date: below about 0.35 s
the Osmose answers a slot query with the preset that was loaded *before*, so the
scan records slot N with slot N−1's preset — and a rescan of bank 30 on
2026-07-31 shifted 7 of its first 33. The fingerprint comparison that detects an
empty slot then compounds it: a lagging dump looks identical to the previous
slot's, so the scanner concludes "empty" and writes no row at all, which is
where a gap comes from.

**It is localised, not library-wide.** Twelve slots sampled across banks 30–34:
eleven matched, and the only failure was in bank 34. Banks 30, 31, 32 and 33
each hold 127–128 contiguous rows with no gaps.

**What it costs the owner**: tapping a preset in the browser at or after one of
those seventeen sites loads the neighbouring sound, and seventeen presets are
missing from the library entirely.

**What would fix it**: a rescan of bank 34 alone — 128 recalls, a few minutes,
and the scanner now waits on `Osmose.quiet_for` as well as `SETTLE`, which is
the fix that stopped this recurring. Do not rescan from this Mac while the panel
is also running; a scan owns the instrument.

**Not done here.** A rescan rewrites the owner's data, and doing that unattended
on the strength of two probed slots is not a call to make for somebody. The
measurement is recorded; the decision is theirs.

### 5.1 Repaired, 2026-08-01 — and the export was the good copy

Both v1 fixes were deployed (`1.1.0+17.g2763df8`), the thirteen stub snapshots
were cleared, and **bank 34 was rescanned**: 128 rows, 97 named, 31 empty, **no
gaps**. Verified two ways, which is what makes it trustworthy rather than merely
finished:

- against the instrument — `telecasta` 74, `tesla pad` 75, `the analog` 76,
  `the touch satur` 77, `tinette` 78, each matching a slot probed by hand
  before the rescan;
- against `preset_database.json` — **zero disagreements**, 609 placed presets
  on both sides.

**The tracked JSON export had been right the whole time.** It held bank 34
correctly while *both* SQLite databases — the Pi's and the Mac's — carried the
shift. That is the export earning its keep exactly as `THEORY_OF_OPERATION.md`
argues it should: SQLite is a good store and a poor diff, and the thing you can
read by eye is the thing you can check.

So the repair of the Mac's development copy was simply `import_json`, which also
put the day's other fix under real load: **a second import left the row count
unchanged at 670 with 61 addressless rows.** Before the fix that second import
would have added sixty-one duplicates.

**One cosmetic bug found on the way.** `scan_presets.py`'s progress line prints
the slot it is about to read next beside the name it has just read, so the two
are off by one on screen — the line reads `prog 77 … the analog` for a preset
the database correctly files at 76. The stored data is right; only the display
lags. Worth fixing, because this is precisely the kind of display that gets
trusted while diagnosing an off-by-one.

---

## 6. An hour lost to reading the wrong decoder — 2026-08-01

**§2 stands. Nothing was wrong with the instrument.** This section records an
hour of false negatives, because the shape of the mistake is one this project
has now met four times and the fourth one fooled the person who had just
written the other three down.

**The symptom.** Fresh test scripts reported the fraction as ignored on every
macro, on both hosts, on two presets, before and after a power cycle, at three
message spacings, through the ALSA sequencer and through a single raw `amidi`
write. Ordinary 7-bit writes landed throughout. The obvious reading was that
the device had stopped accepting `ccFracIM48`.

**The cause.** Those scripts read the fraction as
`getattr(dump, "macro_lsb", {}).get((86, 12), 0)` after calling
`osmose_ui.midi.dump.decode()` — **v1's decoder, which has no `macro_lsb`
field at all.** The `getattr` default returned `{}`, every lookup returned 0,
and every macro read as `lsb 0->0 ignored`. The device was accepting fractions
the entire time.

**Re-run pairing the prefix with the CC that follows it, by walking the raw
messages: 4 of 4 landed** — macros i, ii, iv and m7, on the Mac, after the
power cycle. The device had also been sending its usual 48 + 42 prefixes in
every dump throughout, which was the clue that should have been read first.

**The trap, stated so the next reader does not repeat it:**

> **A fraction cannot be read through `dump.ch1_cc`, and asking a v1 `Dump` for
> `macro_lsb` fails silently.** `ch1_cc` is keyed by CC number, so a dump's 48
> prefix messages collapse onto one key — which is why `macro_lsb` is keyed by
> `(prefix, msb)` and why `probe_macro_lsb.py` walks raw messages instead of
> calling `decode()`. Its docstring says exactly this. Any fraction read must
> use `osmose.wire.dump` (v2) or pair the messages by hand; a v1 `Dump` will
> report no fractions, cheerfully, forever.

This is the same failure as JSON's missing integer keys, JSON's missing tuple
keys, and `ch1_cc` collapsing the macro banks: **a reader that finds nothing
and reports it as the device having said nothing.** Two packages coexisting
during the migration adds a new way to reach it — the v1 name still imports,
still runs, and answers a slightly older question.

**What it cost**: a power cycle, moving the instrument between hosts twice, and
a wrong entry in this file that had to be retracted. What it did not cost: any
harm to the instrument, which was healthy and correct throughout.

---

## 7. T5 answered — the front panel clears the fraction. 2026-08-01

The last open question in M0, measured cleanly by `scripts/
probe_panel_fraction.py` — a one-off diagnostic, archived 2026-08-06 now that
its single question is answered here; `git log --follow` retrieves it:

```
baseline: macro 1 msb=49 lsb=0
armed:    msb=49 lsb=100          <- the fraction is in place
the encoder moved: msb 49 -> 52   <- the stimulus is CONFIRMED, not assumed
after:    msb=56 lsb=0            <- the fraction is gone
```

**A front-panel encoder touch overwrites the macro at seven bits.** The
resolution is real in the EaganMatrix — it is accepted, it reads back, and §2
showed it holds for at least eight seconds — but it does not survive a hand on
the instrument.

### What this costs, and what it does not

It does **not** kill fine adjustment. The panel and the encoders are two ways to
set one value, and last-writer-wins is ordinary behaviour for a control surface.
A fine value dialled in on the panel is simply lost when that macro's encoder is
turned, which is what a player would expect of any two controls wired to the
same parameter.

**What it does cost is the panel's ability to KNOW.** Combined with §4.1 — a
macro's channel-2 echo is seven bits and carries no prefix — the surface cannot
detect that its fraction was discarded without paying for a whole dump. So:

- the **answered ring** on a macro can only ever mean *the top seven bits are
  confirmed*. After an encoder touch it would close, truthfully, over a value
  whose fine part is gone;
- a **cached fine value** is a belief with a short half-life, and the surface
  must not present it as more than that;
- the honest design is that **fine mode is a gesture for the moment**, useful
  while you are working on the panel, and not a setting the panel defends.

### The consequence for §2's gate

`macro_bits: 14` stays justified — the device accepts fractions on both hosts.
But the resolution design must say plainly that a fraction is **transient with
respect to the instrument's own controls**, and B2 must decide what the ring
means on a macro rather than inheriting the rule written for parameters the
panel is the only writer of.

### On the probe itself

It did the thing it was written to do: it refused to conclude until it had seen
the MSB move. An earlier attempt at this same question, folded into
`probe_macro_lsb.py test --panel` as a fifth trial, produced "the fraction did
not land" twice — because the encoder was being turned during the four trials
before it. One question, one gesture, and a confirmed stimulus is the difference
between a measurement and a story.

---

## 8. The library is captured — 2026-08-01

**609 of 609 presets, raw.** Every message the instrument sent, stored as it
arrived, so a decoder improvement is now a local re-decode rather than twenty
audible minutes of the owner's instrument.

```
  presets 609   cached dumps 609 (4.28 MB)   stubs 0   doubled 0
  raw captures 609   487,649 messages   0.77 MB   (1,257 bytes each)
```

**Proved rather than asserted**, by re-decoding 120 presets from the database
alone with no instrument attached:

| | |
|---|---|
| re-decoded from the archive | 120 / 120 |
| carrying all **90** macros | 120 / 120 |
| carrying **formulas** (stream 19) | 120 / 120 |
| patch points | min 8, median 56, max 111 |

Three things that were true this morning and are not now. The library could
answer for **48** macros per preset, because `ch1_cc` collapsed the extended
banks; it now answers for **90**. **No** snapshot carried stream 19, so nothing
could say which macros a formula used; every one does. And 96 of bank 34's 97
snapshots were **doubled** — two bursts in one collection from that morning's
rescan — where the count is now **zero**, because a clean capture replaced each
of them.

**One slot refused itself and then succeeded on the retry.** `31:110` reported
*"late: the device never went quiet after the recall — asking anyway would read
the preset before"*, which is the shifted-slot discipline working: it declined
to store a preset it could not youch for rather than filing a plausible wrong
one. A second run took it (`june sunset`, 941 messages). That is the difference
between this capture and the rescan that put bank 34 seventeen slots out of
true — the failure mode is a refusal, not a silent shift.

**Where it lives, and why not in the panel's database.** `~/osmose-v2/
preset_database_v2.db`, seeded from a copy of the live one. v1 cannot read a
v2-migrated database at all (see the trap list) — its Alembic chain stops at
0004, so a database stamped 0007 fails `upgrade()` and the panel comes up with
an empty browser. The two reconcile at cutover through the JSON export.

**And the archive maintains itself from here.** The live path keeps its bytes
now, so any preset the owner plays is archived on the spot; a scan is for
filling gaps, not for staying current.
