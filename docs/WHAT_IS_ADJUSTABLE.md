# What is adjustable on a loaded patch, and what the surface reaches

Written 2026-08-02, to answer one question the owner asked in one sentence:

> a minimalist Haken patch editor that lets us adjust various values without
> being a full editor — specifically things that are adjustable for that patch
> that aren't exposed.

So this is an **inventory**, not a design. It says what the instrument reports,
what the surface already drives, what is left over, by what mechanism each
leftover could be reached, and — for every one of them — whether that mechanism
is *proven*, *inferred* or *untried*. The design decision is the owner's; this
document exists so it can be made against measurements instead of against
memory.

Everything below is traceable to one of five places, and the text says which
every time:

- **the header** — `HakenMidi.h` 10.52, Haken Audio's own protocol definition
  — © Lippold Haken, no licence grant; see `docs/OSMOSE_MIDI_PROTOCOL.md`
  § Licensing of `HakenMidi.h`. Read from the copy pachde-CHEM (itself MIT)
  bundles at `boneyard/HakenMidi-10.52.h`; bundling does not relicense it. Use
  10.52; the 10.7x copy at `src/em/` describes a later firmware.
- **the captures** — `tests/fixtures/config-dump-fat-model-d.json` (943
  messages) and `tests/fixtures/config-dump-with-formulas-the-analog.json`
  (686 messages), both taken off this instrument and both off the tree since
  2026-09-28 (the private osmose-data repository; git history). Referred to
  below as **A** and **B**.
- **arithmetic on the captures** — decoding them with `osmose.wire.dump` and
  comparing against `osmose/params/osmose.yaml`. Reproduce with the recipe in
  §9.
- **prior measurement in this repo** — `docs/M0_RESULTS.md`,
  `docs/LIBRARY_SURVEY.md`, `docs/EAGANMATRIX_FORMULAS.md`,
  `docs/OSMOSE_MIDI_PROTOCOL.md`. Cited by section rather than restated.
- **Haken Audio's own pages** — `hakenaudio.com/sound-engine` and
  `/editor-and-firmware`, which describe the engine's modules and what the
  shipped editor covers. Marketing copy, so useful for *what exists* and
  worthless for *what a number means*.

**A fifth source arrived after this was written, and it answers several of the
questions below.** `docs/HAKEN_ARCHIVE_CORPUS.md` decodes **529 Osmose factory
presets** out of the vendor's own Haken Editor download — where this document
had two captures. Read it beside §3 (which of the seventeen undrawn CCs the
factory actually moves), §4 (which configuration ids a preset carries at all,
and which are not expressible in a preset file), §5 (no factory preset touches
m7..m90, in either bank, with no decoder in the way), §6.1 (26,028 patch points,
of which `fat model d`'s 25 is below the 10th percentile) and §10's questions
2 and 7, both of which it settles as far as files can. It also corrects one
thing here: the header it cites is now in the repository at
`ref/Haken Editor 1052/HE/User Guides/HakenMidi.h`, same version, from Haken
rather than from a mirror.

Where something is inferred it is marked as inferred and the reason is given. A
wrong inventory is worse than no inventory, because everything built on it is
confidently wrong and nothing anywhere says so.

---

## 1. The short answer

**The surface drives 35 parameters. A single configuration dump off this
instrument states 223 of them**, and a formula adds 79 more per formula. The gap
is not exotic: most of it is ordinary channel-1 CCs and stream-20 pokes of
exactly the two kinds the surface already sends.

Counted off the two committed captures, which agree on every total:

| territory | reported | surfaced | mechanism to write | proven? |
|---|---:|---:|---|---|
| channel-1 CCs, incl. macros i–vi | 42 | 25 | ch1 CC | **proven for the 25**; the other 17 are the same class |
| extended macros m7–m90 | 84 | 0 | ch1 CC + fraction prefix | **proven** — m7 written and read back |
| stream-20 configuration | 72 | 10 | ch16 `ccStream` + `sData` | **proven** for 7 of the 10; the class is proven |
| EaganMatrix patch points | 25 | 0 — drawn read-only | ch16 `ccRow`/`ccCol`/`ccMatVal` | **unproven — nobody has ever sent one** |
| formula parameters (stream 19) | 79 per formula | 0 | ch16 `ccStream` 19 + `sData` | **unproven** |

**Recommended first pass, and the reasoning is in §3:** the seventeen
**channel-1 CCs the device reports and nothing draws** — fine tune, the two
rounding controls, stretch, octave shift, and the four pedal min/max values.
They need no new mechanism, no new protocol claim and no probe to be safe; they
are readable by the existing two-message channel-2 echo; and two of them
(`ccMin2` = 1 in both captures) are already visibly *not* at their obvious
default, which means the instrument is holding a value nobody on this panel can
see or change.

**Recommended second pass:** the **sound-engine structure** — the five
oscillator/filter types and options, the three bank types, the five shape
generator types. These are stream-20 pokes on a mechanism already proven by
`ReciType`, they are demonstrably per-preset (§4.2), and the header carries
enough of a vocabulary to name most of them.

**Recommended against, on evidence:** the **extended macros** as a page of their
own. §5.

---

## 2. What the surface drives today

`osmose/params/osmose.yaml`, counted: **35 parameters — 25 channel-1 CCs and 10
stream-20 pokes**, across nine pages.

```
cc     9 12 13 14 15 16 17 18 20 21 22 23 24 26 67 68
      83 84 85 90 91 92 93 95 96
poke   6 16 40 44 48 52 53 57 58 62
```

Two things about that list are worth saying out loud before the gaps are
counted.

**Twenty-five of the thirty-five are closed-loop and ten are not.** The
channel-2 no-op echo reaches every `kind: cc` parameter and no `kind: poke` one
(`docs/OSMOSE_MIDI_PROTOCOL.md` § Reading ONE parameter). So anything added as a
CC is cheap to *follow* as well as to set, and anything added as a poke costs a
whole dump to confirm. That asymmetry should drive the order the editor is
built in, and it is the second reason §3 leads with the CCs.

**CC 9 is very probably mislabelled, and the header says so.** `osmose.yaml`
calls it `pressure_glide`; the header calls it **`ccMonoSwitch` — a mono
footswitch that enables the mono interval**. Across the two captures it moves with
`idMonoInt` (48), which the surface draws as `glide_interval`:

| | CC 9 | id 48 `idMonoInt` |
|---|---:|---:|
| A `fat model d` | 1 | 12 |
| B `the analog` | 0 | 0 |

Two presets is two presets, so this is **strong evidence and not proof**. But it
resolves an ambiguity `docs/OSMOSE_MIDI_PROTOCOL.md` records as open ("CC 9 is
`pressure_glide` in the parameter table and *pressure glide* is also in the Tier
C list… Unresolved, and recorded rather than reconciled"), and it points at a
coherent unexposed group: **mono switch (CC 9, drawn) + mono interval (id 48,
drawn) + mono function (id 46, `idMonoFunc`, nine named values, NOT drawn)**. If
the pair on the Playing page really is Haken's mono/legato feature rather than
Expressive E's pressure glide, then the page is showing two thirds of a control
and calling it something else. **Measurement that would settle it:** set
`idMonoFunc` to each of 0..8 and play a legato phrase; or simply set CC 9 = 1
with `idMonoInt` = 7 and listen for a fifth. Either is a minute's work at the
instrument.

#### ...AND IT WAS SETTLED WITHOUT THE INSTRUMENT, ON 2026-08-02

The two presets above became 529. `docs/HAKEN_ARCHIVE_CORPUS.md` §3 counts
them: CC 9 is set by **133** factory presets and takes **two values in 129 —
127 (91 presets) and 1 (38)**, and **126 of the 133 also set poke 48
`idMonoInt`** to a musical interval. The paragraph above proposed listening for
a fifth as the minute of instrument time that would settle it; what actually
settled it was files already on disk, and the "minute at the instrument" was
never spent. **The renames landed**: `pressure_glide` → `mono_switch`,
`glide_interval` → `mono_interval`, in `osmose/params/osmose.yaml` and in both
copies of `probe_results.yaml`.

Two things did **not** change, and deliberately. The widget was already
`segmented` — a switch, which is what the corpus says CC 9 is — and the category
was already `routing`, which is what every mode selector on this surface
carries. The label was the only thing wrong, and a control whose name is wrong
is worse than one that is missing, because a reader trusts it.

#### ...AND THE PANEL COULD NOT DRAW IT UNTIL LATER THE SAME DAY

`ScaleSelect.index` matched an option by `===`, and the map had no way to say
anything else. So a preset holding **CC 9 = 1 — 38 of the 133 — matched neither
option**, and it was worse than that: the corpus reports
`{1: 38, 127: 91, 8: 1, 60: 2, 64: 1}`, so **42 of the 133 matched neither**,
the four stragglers being values 8, 60 and 64. The caliper fell back to index 0
and bracketed **"Off" while the switch was engaged**, silently — `current` was
null, the accent fell back to the category colour, and nothing on the panel
distinguished it from a preset that really is off.

**The rule is `matches`, and it is a LIST rather than a shape.** An option now
names the device values it MEANS as well as the one a tap WRITES:

```yaml
- { id: "off", label: "Off", value: 0 }
- { id: "on",  label: "On",  value: 127, matches: [1] }
```

The two candidate shape rules — `match: nonzero`, or an option carrying a range
— both read as obviously right and both claim 8, 60 and 64, which nobody has
measured. **The corpus separates the two groups and no rule of shape could.**
Cross-tabulating CC 9 against poke 48 `idMonoInt` over all 529 archives:

| CC 9 | presets | also state a mono interval | intervals seen |
|---:|---:|---:|---|
| 1 | 38 | **36** | 2, 3, 4, 12, 96 |
| 127 | 91 | **90** | 2, 3, 4, 7, 11, 12, 96 |
| 8 | 1 | 0 | — |
| 60 | 2 | 0 | — |
| 64 | 1 | 0 | — |

The header says the switch *enables the mono interval*. A value that travels
with one is the switch on; a value that travels with none, in four presets out
of 529, is not evidence of anything. **`fat model d` closes it from the other
direction**: it is the one preset held both as a vendor archive and as a
capture off this instrument, the two agree byte for byte on the control text
and on all 25 patch points (§2 of `docs/HAKEN_ARCHIVE_CORPUS.md` lists what
matches), and they disagree on **exactly this field — archive 127, wire 1, with
`idMonoInt` 12 in both**. One preset, two representations, the two values in
question.

**And a value no option names is now DRAWN**, which is the more general half of
the fix: the caliper is a claim about which option, so there is none, and the
raw number stands in its place captioned `NOT ON THIS SCALE`. That is a state
distinct from `Bridge.stale` — *we know exactly what it holds and this scale
cannot say it*, against *we do not know yet* — and it is what makes 8, 60 and
64 answerable rather than merely unclaimed. `docs/UI_DESIGN.md` §3.

**Every segmented control can reach it** — and `fx_algorithm`, which was
written up here as the one to watch, **turns out not to be, and the reason is
worth more than the reassurance.** All five committed wire captures report
`idReciType` in 0..3, inside the map's seven options, and 262 of the 325
archives that state it hold 61 or 64..69, which read as a value this instrument
could one day report and no option could name. It is the documented 0..6 with a
flag bit above it: `HakenMidi.h`:1338 gives **`R_mask = 0x7`** — placed above the last
type for the firmware's switch — so the firmware masks it the same way,
and `alenvers` (archive 65) and `ambiant analog 1` (archive 67) are measured
against the device's own `idReciType` 1 and 3. Nothing on the wire can carry
64..69; the flag is an archive-format thing and what it means is still unknown.

**The lesson is about where the hazard was looked for.** Six archives in that
corpus are also configuration dumps in this repository, so the question "does
this instrument ever report a value my scale cannot name?" had an answer
sitting in `tests/fixtures/` the whole time — and the alarm was raised instead
from the vendor's files alone, which cannot distinguish *a value the device
sends* from *an encoding the file uses*. The `NOT ON THIS SCALE` state is right
and stays; the preset that will exercise it first is not this one.

The third member of the mono group, `idMonoFunc` (poke 46, set by 16 factory
presets at values 2..7), is still drawn by nothing.

#### ...AND `mono_interval`'s OWN REFUSAL WENT THE SAME WAY, 2026-08-03

The section above says the corpus made 2, 3, 4, 7, 11, 12 and 96 look musical
while stopping short of calling them semitones — `osmose.yaml` carried that as
a written decision, *"an inference from plausibility and not a measurement, so
the control still shows the number the device holds rather than a made-up
unit."* The Haken Editor's own menu for poke 48 names every one of them:
`0 Off · 1 Semitone · 2 2nd · … · 12 Octave · 24 2 Octaves · 96 Maximum`. So
the reading was right, what it lacked was a source, and **the source was in
`ref/`** — the same shape as the paragraph above, where the minute at the
instrument was never spent because files on disk answered first.

It also places the value the corpus could never explain: **96 is `Maximum`**,
which is why sixteen factory presets hold eight octaves. The panel draws
`12 st` now. `docs/KNOB_UNITS.md` §3.

---

## 2A. What a knob is MEASURED in

Answered per parameter, with the source and the confidence, in
**`docs/KNOB_UNITS.md`** — a separate document because it is a different
question from this one. This file asks *what does the instrument hold and can
the panel reach it*; that one asks *and what is the number in it measured in*.

The short form: **three of seventeen carry a unit, nine carry none, and the
nine are a positive finding.** The Haken Editor draws every one of those nine
as a bare 0..127 with no numerical style at all, and the only two places in
the whole Editor that append a unit compute it first — so *when Haken mean a
unit, they say it*, and their silence here is evidence rather than a gap in
the search.

Three results from it bear on this document directly:

- **`idMiddleC` (44) is `value - 60` semitones**, stated outright by
  `HakenMidi.h`:1293 with `nnMiddleC = 60` at :59 — reference point, step size
  and direction in one line. It is listed at §4 below among *"the three that
  have not been proven individually"*, and that is about a WRITE landing;
  what the number MEANS was never in doubt and nobody had quoted the line.
- **`idBendRange` (40) means two different things either side of 96** — the
  member bend range in semitones at or below it, channel 1's `v - 95` above
  it, which the Editor draws as a pair (`96 : 12`). It also corrects a
  factor of two in this project's measured formula: only the RATIO was ever
  measured, and the assumed member range of ±48 should be 96.
- **CC 67 and CC 68 are not preset data.** `(for OS)` in the header, absent
  from all 529 archives, constant across all ten committed dumps, and the
  Editor has no control for either. They are output-hardware globals the
  panel happens to draw beside preset parameters.

---

## 3. The seventeen channel-1 CCs nobody draws

**Measured** by decoding both captures and subtracting `osmose.yaml`. The device
reports **84 channel-1 CCs** in every dump, of which 42 are macro MSBs (§5)
and 42 are ordinary controls. Twenty-five of those 42 are on the panel. These
seventeen are not:

| CC | header name | what the header says | A | B | verdict |
|---:|---|---|---:|---:|---|
| 8 | `ccOctShift` | the octave pedal: 60 normal, 48 and 72 an octave down or up | 60 | 60 | **candidate** — a DSP-side octave transpose |
| 10 | `ccFineTune` | fine tune, 4..124 for −60..+60 cents | 64 | 64 | **candidate** — the most obviously useful thing on this list |
| 19 | `ccAudIn` | the audio-in level | 0 | 0 | **17 of the 529 factory presets set it, 1..87** — see below |
| 25 | `ccRoundRate` | the round rate | 0 | 0 | **candidate** — pairs with `idRoundMode` (10) |
| 27 | `ccAtten` | output attenuation, saved only on the Slim | 127 | 127 | **do not** — pachde-CHEM records that this does not work on Osmose; use CC 18 |
| 28 | `ccRndIni` | round initial | 0 | 0 | **candidate** — the other half of rounding |
| 31 | `ccAdvance` | advance to the next user preset | 0 | 0 | a command, not a value |
| 64 | `ccSus` | sustain pedal | 0 | 0 | transient pedal state, not a setting |
| 65 | `ccStretch` | 0..127 from normal to twice-stretched intervals | 0 | 0 | **candidate** — stretched tuning |
| 66 | `ccSos` | sostenuto 1 | 0 | 0 | transient |
| 69 | `ccSos2` | sostenuto 2 | 0 | 0 | transient |
| 76 | `ccMin1` | pedal 1's minimum data value | 0 | 0 | **candidate** |
| 77 | `ccMax1` | pedal 1's maximum data value | 127 | 127 | **candidate** |
| 78 | `ccMin2` | pedal 2's minimum data value | **1** | **1** | **candidate** — and note it is not 0 |
| 79 | `ccMax2` | pedal 2's maximum data value | 127 | 127 | **candidate** |
| 82 | `ccLoopDetect` | a random pattern for loopback detection | 91 | 86 | diagnostic; it moves between any two dumps |
| 127 | `ccMpe` | "taken over by MPE: data is polyphony, or 0 to end MPE" | 1 | 1 | encoding, and dangerous to guess at |

**Eight candidates**, and they fall into three groups a touch panel could hold
comfortably:

- **Tuning** — fine tune (10), stretch (65).
- **Rounding** — round rate (25), round initial (28), and `idRoundMode` (10)
  from §4, which has four named values. This is the Continuum's pitch-rounding
  behaviour, which on an Osmose is the thing that decides how a slide settles
  onto a note. It is the group most likely to change how the instrument *feels*
  to play, and none of it is on the panel.
- **Pedal range** — `ccMin1`/`ccMax1`/`ccMin2`/`ccMax2` (76–79). The Assign page
  already picks *what* each pedal sends; this is *how far*. The header lists
  exactly these under `idPresPed`'s protection ("preserve Pedal assignments
  (Ped1/2, jackShift, min, max)"), so the `On Preset Load` control the Assign
  page already has covers them too — which means the trap that bit `Pedal2` is
  already answered for this group before it is built.

### What is proven about writing these, and what is not

**Proven:** the mechanism. A channel-1 control change is what the surface sends
for 25 parameters and has sent since the project began.

**Proven:** the device *holds* a value for each of the seventeen. They are in
the channel-1 block of every configuration dump, which is the device stating its
own state.

**Not proven:** that the Osmose *accepts* a write to any specific one of them.
Expressive E publish twenty CCs (KB 259) and this list is not among them; the
header describes a Continuum, and there is an Expressive E mainboard translation
layer in between. The project has already been surprised in exactly this area
twice — `ccAtten` (27) is documented in the header and does nothing on an
Osmose, and `ccMonoSwitch` is apparently mislabelled in our own parameter map.

**The measurement is cheap and it is already built.** For each candidate:

1. Read it with the channel-2 no-op (`haken.read_request`) and check the echo
   against a dump. That establishes the CC answers at all.
2. Write a different value on channel 1.
3. Read it again, and take a dump.

Two messages per read, one per write. It is the same shape as
`probe_relative.py` and it restores what it touched. **This is the probe worth
writing first**, and it is strictly safer than anything else in this document:
every one of the eight candidates is a restorable scalar, and `ccFineTune` at
64 and `ccRoundRate` at 0 are recorded here so a botched run has a number to go
back to.

---

## 4. Stream 20 — 62 of the 72 reported ids are not on the panel

**Measured.** Both captures report exactly **72** `s_Mat_Poke` ids, the same 72
in each. Ten are drawn. The other 62 are listed in full by
`osmose/wire/matrix_names.py`'s table (read from the derived header since
2026-09-29; `scripts/gen_matrix_names.py` is retired) and rendered, read-only
and un-named, by the patch detail's matrix view.

### 4.1 The mechanism is proven; individual ids are not

**And the editor drives 71 of the header's 74 named ids through this one
mechanism** — `docs/HAKEN_EDITOR_EVIDENCE.md` §2.2, which also lists them by the
editor's own UI grouping. That does not make any individual id safe on an
Osmose; it does settle that the id space is exactly as documented and is written
the way we write it. The three the editor never writes are `ConfigToMidi` (59) —
its own comment says *"not set or read by Editor; it indicates the Continuum
should output any config changes to Midi; used by third party devices"*, which
is this project — and the two analysis-slot ids.

`docs/OSMOSE_MIDI_PROTOCOL.md` § Tier B records `ReciType` (62) as *"the
decisive one: it proves the channel-16 poke **mechanism**, not just a single
parameter"*, confirmed by ear. `CompOpt` (16), `BendRange` (40), `Pedal1` (52)
and `Pedal2` (53) followed by write-then-read against a dump, and `PresPed` (57)
and `PresEnc` (58) were both set and read back by `probe_preserve.py`'s 2×2.
**Seven of the ten drawn pokes have been proven individually; the three that
have not are `idPrio` (6), `idMiddleC` (44) and `idMonoInt` (48).** So a poke
lands.

Two caveats carry forward to everything in this section:

- **A write that reads back correct is not a write that LASTS.** `Pedal2` was
  accepted, confirmed and stable for eighteen seconds and reverted at the next
  preset change. The three preserve flags — `PresSurf` (56), `PresPed` (57),
  `PresEnc` (58) — decide what a preset load may overwrite, and only two of them
  are on the panel. **`PresSurf` is unexposed**, and `TODO.md` item 1
  already suspects that the Playing page's `mono_interval` and `transpose` live
  under it, unmeasured. Anything added from the SURFACE group below inherits
  that question.
- **Nothing here has a channel-1 form, so nothing here has a channel-2 read.**
  Confirming a poke costs a whole dump, ~605 messages and ~1.4 s.

### 4.2 The sound-engine structure, and the evidence that it is per-preset

Eighteen of the 72 ids differ between the two captures. Ten of the eighteen are
already drawn, which is the check that the comparison is working. Of the other
eight, two are global plumbing (`idAction` 12, a global options setting;
`idCfgOut` 59, which this app turns on itself). **The remaining six are the
sound engine's own structure:**

| id | name | A | B | what it selects |
|---:|---|---:|---:|---|
| 72 | `idOscFilTyp1` | 0 `OSCn` | 18 `OSCpwm` | oscillator/filter 1's type |
| 73 | `idOscFilTyp2` | 0 `OSCn` | 19 `LPladder` | …2's |
| 75 | `idOscFilTyp4` | 5 `LP` | 17 `GDEL` | …4's |
| 78 | `idOscFilOpt2` | 0 | 1 | …2's variant (`l_Trans` / `l_Diode` here) |
| 80 | `idOscFilOpt4` | 3 | 0 | …4's variant |
| 81 | `idOscFilOpt5` | 3 | 0 | …5's variant |
| 91 | `idBankA` | 5 `WaveBank` | 0 `BiqBank` | what bank A is |
| 100 | `idSgTyp1` | 1 `singleCycle` | 0 `contCycle` | shape generator 1's cycle mode |

Two presets, eight structural differences. **These are per-preset and they
vary** — which is the whole case for them being worth reaching. They are also
what the sound-engine page means by its module list: *"Five flexible summation
oscillators"*, *"Five versatile multimode filters"*, *"Two powerful biquad
filter banks"*, *"Five independent Shape Generators (SGs), each with controls
for cycle mode, frequency, and trigger"*. The five oscillator/filter slots are
one array of five, each with a type and an option; the surface draws none of it.

#### ...AND 529 FACTORY PRESETS NOW ANSWER FOR THAT GROUP, as of 2026-08-02

The table above is two captures. `docs/HAKEN_ARCHIVE_CORPUS.md` §4.2 could not
be quoted beside it until now — it held the vendor's numbers for these exact
ids and refused to name them, on the reading that the archives use 7.x-era
`s_Mat_Poke` numbering. **That reading was wrong.** The bytes are the ordinary
10.52 ids, PACKED several to a byte, and the mapping is measured against six
presets held both as a Haken archive and as a configuration dump off this
instrument — 156 comparisons, 156 agreements
(`scripts/verify_archive_ids.py`).

So every id in §4.2's table can now be counted across the whole factory set.
"Presets" is how many of the 529 store a non-default value; absence is silence:

| id | name | factory presets | distinct | range |
|---:|---|---:|---:|---|
| 72 | `idOscFilTyp1` | 129 | 11 | 0..13 |
| 73 | `idOscFilTyp2` | 177 | 12 | 0..14 |
| 74 | `idOscFilTyp3` | 149 | 15 | 0..14 |
| 75 | `idOscFilTyp4` | **406** | 14 | 0..14 |
| 76 | `idOscFilTyp5` | **328** | 14 | 0..14 |
| 77–81 | `idOscFilOpt1..5` | 129, 177, 149, 406, 328 | ≤4 | 0..3 |
| 91 | `idBankA` | **380** | 9 | 1..10 |
| 92 | `idBankB` | 206 | 9 | 1..10 |
| 93 | `idBankC` | 179 | 6 | 1..8 |
| 98/99 | `idBankParamB` / `idBankParamA` | 384 each | | 0..7 |
| 100–102 | `idSgTyp1..3` | 475 each | ≤4 | 0..3 |
| 103/104 | `idSgTyp4` / `idSgTyp5` | 235 each | ≤4 | 0..3 |
| 105 | `idTimeSel` | 235 | | 0..5 |
| 106 | `idRowTyp1` | 264 | | 0..2 |
| 64/65 | `idSSetA` / `idSSetB` | 128 / 94 | 32 / 27 | 0..37 |
| 70/71 | `idBqExtA` / `idBqExtB` | 98 each | 7 | 0..6 |

**Three things follow for §4.2's recommendation, and one of them narrows it.**

* **The case is stronger than two presets could make it.** `idBankA` is set by
  380 of 529 and the shape generators by 475 — these are not exotica, they are
  what a factory sound is made of.
* **Slots 4 and 5 carry most of the traffic** (406 and 328 against 129 for slot
  1), so a per-slot detail that shows all five equally is drawing mostly
  defaults. Same shape as §6's finding that two matrix rows carry half the
  patch points.
* **`idSSetA`/`idSSetB` deserve their own treatment and §4.3 already says why.**
  128 presets pick a spectral set out of 38, and which list of 38 depends on
  the bank type beside it — so this is the case for an editor rather than a
  table, and it is now a case with numbers on it.

**What the corpus still cannot say** is what a default IS. An archive stores
only differences, so "406 presets set `idOscFilTyp4`" means 406 moved it; the
other 123 are wherever the firmware starts, and a file cannot say where that
is. The two captures above remain the only thing that can.

### 4.3 The value vocabularies exist, mechanically, in the header

This matters because an editor of these is useless without words. `idBankA = 5`
is not a control anybody can operate; `Bank A: WaveBank` is.

**Measured** by running the then-generator `gen_matrix_names.py`'s own harvester
(retired 2026-09-29) over the `s_Mat_Poke` block, which it had never been pointed
at (at the time it harvested value words for the *formula* block only):

- **31 matrix ids have a nested value block** in the header.
- **14 of those blocks enumerate 0, 1, 2 … complete**, which is the generator's
  existing test for "safe to render as a word".

That count understates it, because of a structural quirk worth recording: **the
header nests a family's vocabulary under the LAST id of the family.** `OSCn …
LPladder` sits under `idOscFilTyp5` (76), not under `idOscFilTyp1` (72);
`contCycle … dualSG` under `idSgTyp5` (104). So a generator needs a small
family-alias table — `72,73,74,75 → 76`, `100..103 → 104`, `3 → 4`, `95,97 →`
their B-siblings — of exactly the kind `VOCAB_ALIAS` already is for the formula
block.

Three blocks are genuinely ambiguous and must NOT be rendered as words:

- **`idOscFilOpt1..5` (77–81)** is *overloaded by its sibling*. The header
  spells it out: `oscFilOpt=0..3` is a filter cascade depth when the type is a
  filter, `m_lin`/`m_exp` when the type is `OSCpwm`, `p_sum7`/`p_rampup`/… when
  it is `OSCp`, `j_SharpDecay`/… when it is `OSCj`, `l_Trans`/`l_Diode` when it
  is `LPladder`. Every one of those starts at 0, so a flat table would render
  four different meanings as one. **An editor CAN do this correctly and a static
  table cannot** — the option's vocabulary is a function of the type beside it,
  and the editor has the type. That is a real reason for the editor to exist
  rather than a bigger table.
- **`idBankC` (93)** shares its block with `idBankA`/`idBankB` and then
  overrides 0..3 with `VDelay`/`SDelay`/`MDelay`/`FDelay`. Bank A and bank B
  take the first reading, bank C the second.
- **`idSSetA`/`idSSetB` (64, 65)** name 37 spectral sets, and which list applies
  depends on the bank type — `Live`/`ss_Bell`/… for HarMan and ModMan,
  `addM`/`add1stDecade`/… for Additive. Same shape as the option ids.

### 4.4 The rest of the 62, grouped

Not every one of the 62 is worth a control. Sorted by what they are:

- **SURFACE / feel** — `idSplitMode` (1, seven named values), `idSplitPoint`
  (45, a note number), `idRoundMode` (10, four named values), `idReverse` (9),
  `idMonoFunc` (46, nine named values), `idTArea` (60), `idNoteMode` (2, six
  named values). Under `PresSurf`, which is unexposed. **The most
  player-facing group in this section.**
- **Engine structure** — §4.2, plus `idFilEx1..5` (82–86, "audio-rate coefficient
  update"), `idBankB`/`idBankC` (92, 93), `idColMode*` (94–97), `idBankParam*`
  (98, 99), `idSgTyp2..5` (101–104), `idRowTyp1/2` (106, 107, three and five
  named values), `idTimeSel` (105, "50 ms × 2^n"), `idAliasDelay` (108),
  `idBqExtA/B` (70, 71), `idSSetA/B` (64, 65).
- **Recirculator** — `idNoRecirc` (15) and `idReciCol1`/`idReciCol2` (3, 4),
  which say **which of the six dials the two assignable recirculator columns
  drive**. The FX page draws six dials whose meaning is positional and
  algorithm-dependent; these two ids are part of why. Worth understanding before
  building anything on the FX page.
- **Encoding / routing** — `idRouting` (36, six documented bits), `idFrontBack`
  (41), `idPressure` (42, where 70 = MPE+), `idProgram` (35), `idCvcCfg` (63),
  `idAes3` (13). Under `PresEnc`, which IS exposed. **High blast radius**:
  `idPressure` decides how Z is encoded, and getting it wrong silently changes
  what every note sends.
- **Global / not per-preset** — `idAction` (12), `idBigFontPop` (14, an Editor
  display preference), `idCfgOut` (59, which this app owns), `idOkIncComp` (5),
  `idOkExpPoly` (11), `idPoly` (39, drawn nowhere but reported as a "fact" on
  the patch detail), `idSwTogInst` (7), `idJackShift` (54), `idPresSurf` (56).
- ~~**Reported as 0 in both captures and unexplained** — the BankA/BankB
  kinetic properties, which this Osmose does not report at all
  (`matrix_view.py` places them for completeness and the group renders
  empty).~~ **THERE WERE NEVER ANY KINETIC PROPERTIES IN STREAM 20.** Corrected
  2026-08-02. `id_k_P`, `id_k2_nn` and twenty-two others are `s_Kinet_Poke`
  ids — **stream 24**, a separate id space with its own vocabulary — and they
  reached `matrix_names.MATRIX` because the generator harvested past the end of
  the s_Mat_Poke block and into the one below it. The vendor's own
  `SSL_Mat_Poke` writes every one of those twenty-four numbers as `(n)`, which
  is how the header says *this id has no name*. So the 72 a dump reports are
  now 72 of 73 named rather than 72 of 97, the `BANK PROPERTIES` group is gone,
  and an id 43 that ever arrived renders as `id 43`.

  **The reason it survived is the reason `pressure_glide` did**: the names were
  real names for real things, just not for these ids, and a group headed BANK
  PROPERTIES full of spring constants and masses reads as thoroughness. It was
  invisible on the panel because no wire dump carries any of the twenty-four —
  but Haken's own shipped presets do: an archive states id 43 in ten of the 529
  and id 47 in ninety-one, and `survey_archives.py` printed them as `_k2_nn`
  and `_k2_not5` for as long as it has existed.

---

## 5. The extended macros m7–m90 — reachable, and the library does not use them

This was the strongest a-priori candidate: 84 parameters, decoded in full 14-bit
by `Dump.macros`, drawn by nothing. **The evidence in this repo already answers
it, and the answer is no.**

**What is proven.**

- **The device reports all ninety**, always, LSB first: 48 × CC 86 and 42 × CC
  97 per dump, each immediately before a macro CC, no strays
  (`docs/M0_RESULTS.md` §2). Both captures decode 90 of 90.
- **The device ACCEPTS a write, including the fraction.** `probe_macro_lsb.py
  test` wrote macro 1 and **m7** and read both back 14-bit, in the documented
  order, still there eight seconds later (`docs/M0_RESULTS.md` §2). So m7–m90
  are addressable and writable. That is settled.

**What the library says.** `docs/LIBRARY_SURVEY.md`, read-only against the Pi's
596 cached dumps, with a bar set *before* the measurement — build it if one
preset in ten sets an extended macro:

- **11 of 596 presets (1.8%)** set any extended macro away from rest. Ten of the
  eleven are one designer's contiguous block of ten, plus one more by the same
  author. Read as designs rather than as rows, that is **two** uses in a library
  of 609.
- **No preset names an extended macro.** Ten distinct keys across 596 control
  texts — `i ii iii iv v vi g1 g2 C A` — and nothing else. So a control for m53
  would be a knob labelled `m53` for as long as it existed.
- The two committed captures agree: nothing away from rest in A, and one
  sighting in B — **m46, whose MSB CC is 117**, the DSP ping, so even that is
  ambiguous.

**The honest caveat, carried from the survey:** m7–m48 is *unmeasured*, not
unused. The v1 decoder destroyed those MSBs before any snapshot was written, and
every cached snapshot predates the fix. v2's `Dump.macros` fixes it going
forward, so a re-scan — or simply a few dozen recalls — would close the question.
To overturn the verdict, ≥49 further presets would have to set only lower-bank
macros and nothing in the upper bank, which is a habit nobody has been observed
to have.

**Recommendation.** Not a page. If m7–m90 are shown at all, show them
*conditionally* — a strip in the patch detail that appears only when the loaded
preset sets one, which on this library means eleven presets in 609. The
capability is real and demonstrated; the demand is not there.

**And the trap, which is live whatever is decided.** `haken.set_macro(46)` and
`set_macro(88)` each resolve to channel-1 CC 117 — the DSP ping — and
`set_macro` has **no guard of its own**. `router.py` blocks CC 117 outbound on
every channel, so wiring either up would be a write that silently does nothing;
anything bypassing the router really would send it, and the Osmose then silently
disables `haken local control`. `probe_macro_lsb.py` enforces the refusal at the
call site and anything else that addresses macros by number must too. Note also
that `macro_address` **refuses n < 7** — it resolves the extended macros only —
so the six the surface actually draws are not addressable through it at all.

---

## 6. The patch points, and the formulas

Both are real editing territory and both are further away than §3 and §4.

### 6.1 The EaganMatrix patch points — writing is UNPROVEN

Twenty-five cells in each capture. Reading is settled and decoded
(`Dump.cells`, `core/ribbon.py`, the badge on the preset panel). The wire form
is three bare channel-16 CCs — `ccRow` (40), `ccCol` (41), `ccMatVal` (44), with
`ccMatDecHi`/`Lo` (43, 42) for a fractional constant and `ccMatOp` (45) for
mute. Row and column are a **cursor** that persists between messages; the mute
bit (+64) rides **above** the value **on the way IN only** — writing a mute is
`ccMatOp` `matSetMute`/`matClrMute`, and the two directions are not the same
message. See `docs/OSMOSE_MIDI_PROTOCOL.md` § *`+64` is a receive encoding*.

**Nobody has ever sent one**, and that is still true of this instrument. What
changed on 2026-08-02 is that the *other end* has been read:
`docs/HAKEN_EDITOR_EVIDENCE.md` §1 decodes the Haken Editor's matrix write path
out of its own `.maxpat` source. The value table, the address order and the
`ccMatDecHi`→`Lo`→commit sequence all match `haken.set_cell`; the editor mutes
with `ccMatOp` 121/122/123 rather than with `+64` in a value, **which `set_cell`
now does**; the whole chain is device-agnostic, so it is EaganMatrix and not
Continuum hardware; and the device answers `matHilite` when a cell is selected,
so **a probe can confirm where the cursor is before writing anything** —
`haken.select_cell` and `haken.cursor_echo`. There is also a one-message nudge —
`ccTask` 88/89, `numDecMat`/`numIncMat`, `haken.nudge_cell` — which is a smaller
first experiment than anything in this section.

**`scripts/probe_matrix_write.py` now exists and has not been run.**
Four actions, in the order to run them. `read` is safe — one message — and
prints the loaded patch by name, which is also the way to choose a cell.
`point` sends three messages and writes nothing: it asks whether this
instrument implements the selection reply at all. `nudge` steps one numeric
cell by one `ccTask` and steps it back. `test` mutes ONE cell with
`matSetMute`, restores it, and asks whether a recall of the same preset would
have restored it anyway. **Nothing it sends to a cell is a `ccMatVal`**, so
what a cell holds is never touched, and nothing is written until the device has
confirmed the cursor. `tests/test_cell_write.py` round-trips the message forms
through the decoder that was built from a real capture.

**Which means the probe does not close the last gap, and no longer claims to.**
The editor never sends a bare `ccRow`/`ccCol`/`ccMatVal` with no `ccMatOp`
between — the form `haken.set_cell` builds — and settling that takes changing
what a cell HOLDS rather than whether it sounds. Three things still say the bare
form is right: the header's unqualified "select row/column in matrix", the
device's own dump format, and the 529 vendor archives, which are bare triples
played to the device verbatim by its own loader.

What the probe established, in order — **all three are answered now, and this
list stood in the future tense until 2026-08-04:**

1. **Does a write land?** Write a cell that is already occupied back to its own
   current value, then read a dump — that is a no-op that proves the cursor and
   the commit are understood. Then change one cell to `matNC` and back.
2. **Does it LAST across a recall?** The `Pedal2` lesson. A patch point is part
   of the preset, so a recall is *supposed* to replace it — which means the
   useful question is narrower: does the edit survive long enough to be worth
   making, and does the device announce it (`ConfigToMidi`) so the panel can
   follow.
3. **Is an out-of-range value safe?** `ccMatVal` 61..63 are not in the header's
   `matXxx` list. Do not send them — and nothing can: `haken.set_cell` refuses
   above `MAT_VALUE_MAX`, so this is enforced in code rather than by memory.

**The answers**: (1) yes, `commit` 2026-08-02; (2) a recall DISCARDS the edit,
which is what made every later experiment reversible; (3) enforced. Creation
and removal followed on 2026-08-03.

**The risk is higher than anything else in this document** and should be stated
plainly: a patch point is the synthesis graph. A wrong write does not detune
something, it disconnects an oscillator. It is restorable — the whole patch
comes back on the next recall — but the failure is loud.

### 6.2 Formulas — 79 parameters each, readable, writing unproven

`docs/EAGANMATRIX_FORMULAS.md` is the whole of this and is not restated here.
The relevant facts for an inventory:

- **Reading works and is now understood.** Send `ccFormSel` (CC 34) then
  `ccMatOp` 124 (`matRefresh`) and the dump carries stream 19 — 79 (id, value)
  pairs describing **one** formula out of the preset's 44. The device announces
  which, by echoing `ccFormSel` immediately before the stream opens.
- **The cost is the problem.** One formula ≈ one dump ≈ 1.4 s. "the analog"
  references eleven formulas, so a complete picture of one preset is ~15 s, and
  the whole library ~2.5 hours.
- **Writing is unproven**, but the wire order is known to be legal: the device's
  own transmission order satisfies every "must precede" rule the header states,
  and `test_the_device_sends_the_ids_in_an_order_that_would_be_legal_to_write_back`
  pins that as a property rather than a coincidence.
- **`ccMacrUses` (CC 36 → stream 18) has never been tried HERE, and the Haken
  Editor sends it on every macro click** — `HE Controller Macro.maxpat` obj-47,
  `sprintf %s %d 36 16`. So it is an ordinary UI request rather than an exotic
  one: *"request list of formulas using specified macro"*, one message, and it
  would say which macros a preset actually uses without eleven full dumps.
  `docs/EAGANMATRIX_FORMULAS.md` §7 has it as experiment 1.
- **And `ccTask` 22 `contTxtToMidi` asks for the control text ALONE — SENT, and
  it works.** ~~"The other cheap thing nobody has sent."~~ Measured 2026-08-02
  on firmware 10.52: **73 messages against 661**, text identical to the
  configuration's, nothing written. So the repeated claim that "there is no
  partial dump" was wrong, and is now wrong *with a measurement behind it*
  rather than with a header line. It carries the macro labels, tags and author
  — and **not the preset name**, which is stream 0 and still costs a whole
  configuration. `scripts/probe_partial_dump.py text`,
  `docs/OSMOSE_MIDI_PROTOCOL.md` § THERE IS A PARTIAL DUMP.
  `ccMacrUses` above is still untried, and this makes it a better bet than it
  was: the device evidently does answer narrow requests.

A formula is where the *interesting* editing lives — it is what makes macro i a
filter sweep rather than a number — but 79 parameters behind a 1.4 s read is not
a minimalist editor. It is the third pass at the earliest.

---

## 7. What this could be on the panel

Not a design — a set of constraints the design has to satisfy, taken from
`docs/UI_DESIGN.md` and from what the owner said is wrong with the shipped
editor. Recorded here because they rule out most of the obvious answers.

**"The Haken editor is awkward to use" is a statement about a mouse-and-window
program.** Reproducing it smaller would reproduce the complaint. The panel's
advantage is not that it has more room; it has far less. Its advantage is that
it can show **one preset's actual state** and nothing else — the shipped editor
has to be able to edit any EaganMatrix device, and this has to edit the sound
that is loaded right now.

**The budget is already spent.** 1280 × 400, of which 52 is the header and 190
is the persistent macro bay. **A page gets 158px**, `slotWidth` is 134, and the
detail row fits nine slots. So a new page is *nine controls*, and the FX page
already proves that a double-wide `ScaleSelect` costs two of them. Nothing in
this document fits on one page:

- §3's eight candidates → tuning (2), rounding (3), pedal range (4) is nine
  slots exactly, with the octave shift left over. That is one page, and it is
  the only group in this document that fits one.
- §4.2's engine structure is five type/option pairs plus three banks plus five
  SG types — **twenty-three controls**, none of which is continuous. It cannot
  be a page. It is a modal, or it is a per-slot detail reached from something
  that shows all five slots at once.

**The vocabulary is already decided and it is small.** `KnobDial` for a
continuous value dragged vertically; `ScaleSelect` — a fixed scale with a
caliper, labels turned 90° — for a discrete choice, dragged horizontally,
costing two slots. Everything in §4 is discrete, and most of the vocabularies
have between three and twenty values. **Twenty does not fit a `ScaleSelect`**:
seven names fit at 268px turned on their side, so `idOscFilTyp`'s twenty
oscillator and filter types need a different form — a list in a modal, most
likely, which is what the browser already is.

**There is no hover, no cursor and no keyboard.** So: every target ≥28px; every
press visibly changes; a drag off the target aborts it (`DragThreshold`, which
is also what lets a list flick). A modal must set `enabled: false` on what is
behind it, not merely cover it, and must be parented **inside** the rotated
surface.

**The thing the interface must say, and the shipped editor never has to:** every
edit here is to the loaded sound and is lost at the next preset change (§8).
That is not a footnote; on a surface whose primary interaction is *recall*, it
is the single most important fact about the whole feature. An editor that looks
like it is editing a preset, on a panel with a 609-preset browser one tap away,
will be misread the first time it is used.

**And two facets already exist for saying it.** `Bridge.stale` hides what the
surface does not know across a recall, and the patch detail already carries
provenance — how many messages the reading came from, which streams, whether the
dump completed. Anything written here should read back through the same path, so
"what the device holds" and "what we last sent" cannot silently diverge. For the
§3 CCs that costs two messages; for anything in §4 it costs a dump.

---

## 8. What cannot be reached at all

Unchanged from `docs/OSMOSE_MIDI_PROTOCOL.md` § Tier C, and repeated here so the
inventory is complete rather than to add anything: the whole **arpeggiator**,
the **sensitivity** menus, **global settings** (din mode, usb haken mode, local
control, tuning, brightness), external MIDI mode, and the front-panel **octave
transpose buttons**. These are Expressive E *mainboard* features and the Haken
protocol addresses the EaganMatrix DSP.

One nuance the octave case deserves: **`ccOctShift` (CC 8) is a DSP-side octave
shift** and is reported at 60 ("normal") in both captures. That is not the same
thing as the mainboard's transpose buttons, and the two claims can both be true.
Whether writing it does what a player would expect is untested.

**Storing** anything is a separate question and the answer is discouraging.
`wire/haken.py`'s § Naming and storing sets it out: since firmware 2.0 presets
live on the Osmose mainboard, and the EaganMatrix "permanently and exclusively
accesses User Preset Slot 1" on its DSP board. A store lands in a perpetually
overwritten scratch slot and will not create a preset the Osmose browser can
find. **So every edit this document contemplates is an edit to the LOADED sound,
lost at the next preset change.** That is not a defect to be fixed later; it is
the shape of the whole feature, and the interface has to say so rather than
imply a save.

---

## 9. Reproducing the counts

```bash
# the header the tables were read from
curl -O https://raw.githubusercontent.com/Paul-Dempsey/pachde-CHEM/main/boneyard/HakenMidi-10.52.h

# what the surface drives
python3 -c "from osmose.params import loader; m=loader.load(); \
  print(len(m.params), sorted(p.midi.cc for p in m.params if p.midi.kind=='cc'), \
        sorted(p.midi.poke_id for p in m.params if p.midi.kind=='poke'))"
```

The per-id comparison in §3 and §4.2 is `osmose.wire.dump.decode` over the two
committed fixtures, subtracting the parameter map. It is arithmetic over files
in git, so it needs no hardware and cannot go stale silently — if the fixtures or
the YAML change, so do the numbers.

---

## 10. Open questions, and the measurement for each

Ordered by what they unlock per minute of instrument time.

1. **Do the eight channel-1 candidates in §3 accept a write?** Read with the
   channel-2 no-op, write, read again, dump. Restorable, ~2 minutes for all
   eight, and it is the gate on the recommended first pass.
2. ~~**Is CC 9 `ccMonoSwitch` rather than pressure glide?**~~ **ANSWERED
   2026-08-02, off disk, with no instrument time spent** — 529 factory presets
   and the vendor's own header both say `ccMonoSwitch` (§2, and
   `HAKEN_ARCHIVE_CORPUS.md` §3). The label is `mono_switch` now. What is left
   of it is smaller and different: `idMonoFunc` (46) is still drawn by nothing,
   and the panel cannot show CC 9 = 1 as "on" — see §2.
3. **Is `idPresSurf` (56) the third preserve flag the Playing page needs?**
   `TODO.md` item 1 has the method: add ids 44/45/46/48 to `WATCHED` in
   `probe_preserve.py` and run `test`.
4. **Does a stream-20 poke to the engine-structure ids (72–108) land, and is it
   safe?** Same probe shape as `ReciType`, which is already proven. Start with
   `idSgTyp1` (100), which has four values and the smallest audible blast
   radius, not with `idOscFilTyp` (72), which replaces an oscillator. **The
   vendor now says how much of the library depends on each** — 475 presets set
   `idSgTyp1..3` and 380 set `idBankA` — so the question of which to reach for
   first is answered from files (§4.2 above), and only *does a write land* is
   left for the instrument.
4b. **Nine bytes of Haken's own preset format are still unnamed**, and the
   cheapest way to name them costs no instrument time at all: every preset
   captured off this Osmose that is ALSO one of the 529 factory archives adds
   26 free comparisons to `verify_archive_ids.py`. Six presets settled fifteen
   ids; a capture of a preset holding a non-zero `idFilEx*`, `idRowTyp2`,
   `idSSet*` or `idBqExt*` would upgrade four more rows from *argued* to
   *measured*. **A rescan already produces exactly these captures and throws
   them away.**
5. **Can a matrix cell be WRITTEN?** §6.1. Highest risk, highest ceiling.
6. **Does `ccMacrUses` (CC 36) answer on stream 18?** One message. It would make
   "which macros does this preset use" cheap, and nothing is lost if it is
   silent.
7. **Do the extended macros matter in m7–m48?** A few dozen recalls under v2's
   fixed decoder, then re-run `survey_library.py` — archived 2026-08-06,
   retrievable via `git log --follow`. Only worth doing if §5's
   recommendation is to be revisited, which is the same condition that has
   kept this item dormant since it was written.
8. ~~**Does the Osmose's own FAVOURITE reach the wire?**~~ **ASKED ON HARDWARE
   2026-08-02 — IT IS NOT IN THE CONFIGURATION.** `probe_favourite.py watch`,
   firmware 10.52, panel stopped, the owner toggling the favourite for
   `spring shimming bell` on the instrument's own front panel between two
   dumps:

   ```
   session floor  3 untouched dumps -> ch1 cc82, ch16 cc82, ch16 cc111
   after the toggle                 -> 0 attributable differences
   ```

   **The floor was measured in the same session rather than inherited**, which
   is the only reason "nothing moved" means anything: two untouched
   configurations of one preset differ in four fields all by themselves, and
   two of them are not in `probe_partial_dump.py`'s exclusion list — the list
   anybody would have copied.

   **AND THE HONEST FORM IS "NOT IN THE CONFIGURATION", NEVER "NOT ON THE
   WIRE".** A dump is what a dump carries. The Osmose's browser, its favourites
   list and every Tier C feature live on the Expressive E mainboard, which the
   EaganMatrix configuration does not describe — so this result is bounded by
   what a dump reaches and says nothing about whether some other message
   carries it.

   **WHAT A FAVOURITE ACTUALLY IS, told by the owner 2026-08-03: a FILTER IN
   THE PRESET NAVIGATOR.** Not a field of the preset at all — a property of the
   browsing UI. That makes the 0-difference result CONSISTENT rather than
   merely inconclusive, and it suggests the reachable question is a different
   one. A filter over an ordered list is observable through the list:
   **bank select + program change is measured to drive the navigator**
   (`probe_standard_midi.py bank`), so ask whether turning the filter on
   changes what a given bank/program ADDRESSES. If the navigator renumbers
   under the filter, a recall lands on a different preset and the dump's own
   name says so — no new message and no reply required. If it does not, the
   filter is presentation only and the question closes from the other side.
   Either answer is worth having, and neither depends on the device
   volunteering anything.

   **AND IT LISTENED ON ONE PORT ONLY — the negative is weaker than it looks.**
   `probe_favourite.py` opens `OSMOSE_HAKEN` and nothing else, so a reply on
   the play port would have read as silence. That breaks the rule established
   the same day and written into `wire/ports.py`: a reply on a port nobody
   opened is indistinguishable from no reply. It is not likely — the play port
   carries keybed data and volunteers nothing when nobody plays — but "not
   likely" is not "measured", and the whole point of the rule is that this is
   precisely how the velocity contradiction survived for a year. **Re-run with
   both ports open before this is cited as settled.** The port lint
   (`tests/test_probe_ports.py`) passed this file because it checks that a
   script NAMES its port, not that it listens on both.

   *What this run did NOT establish:* the probe reported five messages arriving
   during the wait and flagged them as the device volunteering something. Over
   a ~35 s wait at one heartbeat per 10.05 s, **five is what the heartbeat
   alone produces**, and all five carried `ccEdState` 1 (`ledBlue`, the ambient
   value). So there is no positive evidence the press reached the device at
   all — the owner confirmed the favourite really did change on the panel, and
   that is the whole of the stimulus confirmation. A tighter run would diff
   against a deliberate positive control, which `--no-positive-control` skipped
   here.

   **Consequence for the surface:** the panel's favourites are ours alone and
   cannot be synchronised, because there is nothing in a dump to synchronise
   with. That is a fact to state in the UI rather than a feature to build.
   Stated in three places as of 2026-09-26: the browser's cell star, SYSTEM's
   PRESET tab, and the panel's own star directly under SYSTEM (`panelStar`).


---

## See also

- `docs/HAKEN_EDITOR_EVIDENCE.md` — **what the official editor actually sends**,
  read out of its Max/MSP source: the matrix write sequence, the stream-20 ids
  it drives, the value vocabularies for §4.3's overloaded options, and 529
  Osmose factory presets decodable off disk.
- `docs/OSMOSE_MIDI_PROTOCOL.md` — the wire protocol, the tiers, and what is
  confirmed on hardware.
- `docs/LIBRARY_SURVEY.md` — the extended-macro question, answered against 596
  real dumps.
- `docs/M0_RESULTS.md` — the channel-2 read and the 14-bit macro, as measured.
- `docs/EAGANMATRIX_FORMULAS.md` — stream 19, and how to ask for it.
- `docs/UI_DESIGN.md` — what a control on this panel has to be before any of the
  above becomes an interface.

---

## `ccAudIn` — "inapplicable" is not what the vendor's own files say

This table listed CC 19 as *"inapplicable — the Osmose has no audio input"*,
with no method, no date and no source, in a table whose other rows all cite the
header. **`scripts/survey_archives.py` reports 17 of Haken's 529 shipped
Osmose factory presets setting `ccAudIn` to values in 1..87**, and
`docs/HAKEN_ARCHIVE_CORPUS.md` §5 has carried that figure without reconciling
it against this row.

That does not establish that the Osmose HAS an audio input — a factory preset
is authored for the EaganMatrix DSP, which several instruments share, and a
non-default value may simply be inherited from a Continuum-era patch. What it
does establish is that **"inapplicable" is an inference and was written as a
fact**, and that the two documents disagreed.

The honest form, and the one that stands: *the Osmose exposes no audio input on
its panel and this surface does not offer the control; 17 factory presets set
it anyway, and nobody has asked the instrument what it does with one.*
