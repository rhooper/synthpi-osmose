# Units on the knobs — what each parameter is measured in, and who says so

*2026-08-03. No hardware was used for any of this: every finding below comes
off the vendor's own files in `ref/`, the 529 factory archives, and the ten
configuration dumps committed under `tests/fixtures/corpus/`.*

The question was *"can we show the units of knobs — semitones, octaves,
percent, +/- for values that are 0 at midpoint?"*

The answer is **yes for three of them and no for the rest, and the "no" is the
more useful half** — because for most of these controls the people who wrote
the firmware do not show a unit either, and that is now something this project
knows rather than something it never asked. (*Four* since later the same day:
§5's "no" on `bend_range` was overturned by the owner asking for semitones —
the section records the overturning rather than being quietly rewritten.)

**A unit this project cannot source is worse than no unit.** A knob reading
`-6.0 dB` off a curve nobody measured lies every time it is looked at, and it
lies in a way nothing catches: the number is plausible, the arc is right, and
only somebody with a meter would ever know. So this document is per parameter,
with the source, and the shape of the table is the shape of the evidence.

---

## 1. The table

`A` = attested by a vendor source · `M` = measured by this project ·
`I` = inferred here · `—` = nothing anywhere.

| parameter | unit | mapping | source | class | shipped? |
|---|---|---|---|---|---|
| `macro_1..6` | `%` | `0..16256 → 0.00..100.00` | 14-bit range is `127 << 7`, measured | M | **yes** (was already) |
| `eq_freq` | `Hz` | nine vendor landmarks, §4 | Haken Editor arc labels + `HakenMidi.h`:504 | A | **yes** (corrected, §4) |
| `transpose` | `st`, signed | `value − 60` | `HakenMidi.h`:1293 + :59 | A | **yes** (new, §2) |
| `mono_interval` | `st` | identity | Haken Editor umenu labels | A | **yes** (new, §3) |
| `bend_range` | `st` | `min(v, 96)`, §5 | `HakenMidi.h`:1231-6 + Editor umenu | A | **yes** — member range, clamped; §5's "no" overturned by the owner 2026-08-03 |
| `eq_tilt` | `dB`?? | **unknown curve** | centre only: `HakenMidi.h`:503 | A (centre) / — (curve) | **no** — §6 |
| `eq_mix` | `%`?? | **unattested** | endpoints only: `HakenMidi.h`:505 | A (ends) / — (law) | **no** — §7 |
| `fx_mix` | — | — | nothing | — | no |
| `comp_mix` | — | — | nothing | — | no |
| `pregain` | — | — | nothing | — | no |
| `postgain` | — | — | nothing | — | no |
| `comp_threshold` | — | — | nothing; and see §8 | — | no |
| `comp_attack` | — | — | nothing; and see §8 | — | no |
| `comp_ratio` | — | — | nothing; and see §8 | — | no |
| `fx_dial_1..6` | — | — | per-algorithm NAMES only, §9 | A (names) | no |
| `headphone_level` | — | — | not preset data at all, §10 | A | no |
| `line_level` | — | — | not preset data at all, §10 | A | no |

**Nine of the seventeen rows say "nothing anywhere", and that is a result.**
See §11 for why it is a strong negative rather than a failure to look.

---

## 2. `transpose` — the cleanest case, and the one the request named

The request asked specifically for *"+/- for values that are 0 at midpoint"*,
and this is the parameter where every part of that is stated outright by the
vendor. `HakenMidi.h`:

```
:59     nnMiddleC = 60,
:1293   idMiddleC = 44,   // middle C transpose; nnMiddleC = normal,
                          // 59 = sound half step lower
```

One line gives the **reference point** (60), the **step size** (one count is
one half step), and the **direction** (down sounds lower). So the reading is
`value − 60` semitones at every one of the 49 positions, there is no curve to
guess, and there is no off-by-one available to make.

Corroborated from the 529 archives, which cannot state a default: 43 set it,
over exactly 36..84 — **the range this map already declared**, not a guessed
one — 60 is absent while 61 is present (so 60 is the default), and **37 of the
43 are whole octaves** (36, 48, 72, 84). A parameter whose factory values pile
onto multiples of twelve is being used as semitones by the people who shipped
it.

The panel had already committed to all of this: `centred: true`, and a comment
in `osmose.yaml` saying it in prose. **It could say none of it in the number**,
which read `72`.

Shipped as `display: { unit: st, from: -24, to: 24, signed: true }`.

### The label was left alone

`Middle C` is the vendor's own word for the parameter, and the header calls it
"middle C transpose" — both words. A rename to `Transpose` would read more
directly against a `+12 st` reading and is a separate decision from a unit; it
is not made here. The two are consistent either way: middle C moved up twelve
semitones and a transposition of +12 are the same fact with the same sign.

---

## 3. `mono_interval` — a written refusal, overturned by a file already in `ref/`

This parameter carried an explicit decision **not** to show a unit:

> Raw, because the encoding is undocumented: HakenMidi.h says only "set mono
> interval" and this device reads 2. The factory corpus is the reason to
> believe the number is SEMITONES — every interval any of the 126 presets
> carries is musical (2, 3, 4, 7, 12, 96) — but **that is an inference from
> plausibility and not a measurement**, so the control still shows the number
> the device holds rather than a made-up unit.

That was the right call on the evidence it had. The evidence changed, and
**not from the instrument**. `HE PresetControls New.maxpat` drives poke 48
from a umenu (`patcher MonoIntvl 48`) whose value table and labels are:

```
0 Off · 1 Semitone · 2 2nd · 3 min 3rd · 4 maj 3rd · 5 4th · 6 aug 4th
7 5th · 8 min 6th · 9 6th · 10 min 7th · 11 maj 7th · 12 Octave
24 2 Octaves · 36 3 Octaves · 96 Maximum
```

Semitones, written out by the people who wrote the firmware. It is the
`pressure_glide` lesson from the good side: the corpus reading was right all
along, what it lacked was a source, and the source was in `ref/`.

**And it explains the one value the corpus could never place.** A full survey
of the 529 archives gives `1:4 2:92 3:5 4:12 7:5 11:1 12:100 62:1 64:1 96:16`
— 237 archives state it, not the 126 the old comment cited (that count was of
presets stating poke 48 *and* CC 9). The sixteen at 96 read as nonsense under
a plain semitone reading, since eight octaves is wider than the keybed. The
vendor calls 96 **Maximum**.

Shipped as `display: { unit: st, from: 0, to: 127 }` — **the identity map, so
the unit is the whole of the claim**. 62 and 64 occur in the vendor's own
factory presets (one preset each) and nobody names them, so a re-ranging would
be asserting something about values no source covers.

Its `default` was also wrong: **0, not 2**. All ten committed dumps report 0,
no archive states it, and the vendor's menu calls 0 `Off`.

---

## 4. `eq_freq` — the unit was right, the curve was ours, and it was out by half

This is the one that changes a **shipping** display, and it is the most
important finding in the document.

`osmose.yaml` declared `display: { unit: Hz, scale: log, from: 120, to: 15000 }`
from the day the display mechanism existed, on the note:

> the manual gives the range as 120 Hz - 15 kHz; frequency is perceived
> logarithmically, so the readout interpolates that way.

The first half is sourced — `HakenMidi.h`:504 glosses
`ccEqFreq = 84` with its two endpoints, 120 Hz and 15 kHz — and it gives the
**endpoints and nothing else**. The second half was a guess, labelled honestly
as one, and wrong.

**The Haken Editor never computes a frequency for CC 84.** Its readout is a
barrel: a strip of nine landmark labels scrolling *linearly in the raw value*
under a window, showing the strip part-way between two of them in between.
There is no `scale`, `expr`, `pow`, `log`, `table`, `itable` or `zmap`
anywhere on that CC's path — `p Freq84` is twenty boxes and not one is
arithmetic.

The nine are evenly spaced, from the patch's own geometry rather than by
assumption: the label slots are `comment` boxes on a 35 px ladder, and the
style-9 viewport scrolls −480 → −200 = 280 px = **8 × 35**, exactly eight
spacings for nine labels. So they land at raw 0, 15.875, 31.75, 47.625, 63.5,
79.375, 95.25, 111.125, 127:

```
120 hz · 135 hz · 330 hz · 885 hz · 2 khz · 3.8 khz · 6.5 khz · 10.3 khz · 15 khz
```

**At raw 64 the Editor shows `2 khz`. The log curve said 1.34 kHz.** The
endpoints agreed the whole time, which is exactly why nothing caught it. And
the vendor's shape is neither of the two the map could express — consecutive
ratios are 1.125, 2.44, 2.68, 2.26, 1.90, 1.71, 1.58, 1.46 (not constant, so
not a log) and consecutive differences are 15, 195, 555, 1115, 1800, 2700,
3800, 4700 (not constant, so not a line).

So `Display` gained `scale: anchors`: **the shape of the declaration is the
shape of the evidence.** Nine numbers, hit exactly at the nine raw values the
vendor puts them at. `from`/`to` are *derived* from the ends rather than
declared, because two homes for one number is the fault `Modal.inset` exists to
avoid.

What is still ours is the interpolation **between** landmarks, and it is
geometric — the same reasoning as the wrong curve, now confined to spans of at
most 2.68× where it costs ~11% instead of 50%. The alternatives were worse for
a stated reason: a cubic `120 + 14880·(v/127)³` is within 2 % over the top six
landmarks and +10 % at the bottom, and **no smooth curve reproduces a single
landmark exactly**.

A test asserted the old midpoint (`sqrt(120 × 15000) ≈ 1342 Hz`) and is
deleted. It was correct arithmetic about a curve this project invented, which
made the invention look checked. *A test can be right about the code and say
nothing about the instrument.*

---

## 5. `bend_range` — the best-understood parameter here, and it gets no display

> **OVERTURNED 2026-08-03, BY THE OWNER'S REQUEST AND NOT BY NEW EVIDENCE.**
> The analysis below is unchanged and was right on its own terms; what changed
> is the question. This section answered *"should this project volunteer a
> display?"* and said no. The owner asked for semitones, which makes the
> question *"which display is honest?"* — and the three reasons below turn out
> to answer that one too, because each names exactly what a display must not
> claim. What shipped is **the member range, clamped at the vendor's own 96**:
> `min(v, 96) st`, as `display: { unit: st, from: 0, to: 127, cap: 96 }`.
> The three reasons, re-answered:
>
> 1. *"The meaning is piecewise, and a Display is one scale over one range."*
>    Still true, and the display does not straddle the pieces — it states the
>    MEMBER half only, which is single-valued and total: at every raw value
>    0..127 the member range is exactly `min(v, 96)` semitones. Above 96 the
>    reading pins while the knob's arc keeps travelling, so the panel itself
>    shows that the raw value is still selecting *something* — it just does
>    not name the ch1 range that something is. The pair form the Editor draws
>    (`96 : 12`) was considered and declined: five glyphs against a hub chord
>    that `test_EVERY_declared_display_FITS_the_hub_at_EVERY_value` measured
>    eliding at four (`1000`), and `readoutUnit` has one unit lane, not a
>    second number's worth of room.
> 2. *"The knob's own question is ambiguous."* Resolved in the display's
>    favour: the reading answers the player's question — *how far does my
>    pitch bend go* — which reason 2 itself identified as the member range.
>    The one outcome the brief for this change named as worse than a raw
>    number — **reading more member bend than the instrument gives** — is
>    structurally unreachable: a clamp can never over-read, where the naive
>    identity would over-read by up to 31 st across the MPE+ region that the
>    factory-standard 107 lives in.
> 3. *"The absolute unit assignment is a re-interpretation, not a
>    measurement."* Still the honest caveat, now carried rather than
>    blocking: the 96 reading is doubly attested on disk (`maxBendRange = 96`
>    with `ch1Bend(b) = b − 95` turning every measured echo into an exact
>    integer, and the cookbook's *"Set Bend Range = 12, 24, 36, 48 or 96"* in
>    whole semitones), and the ear-count re-run of `bendpoke` stays in §13 as
>    the closing measurement. If it ever lands on the other side, the display
>    is one YAML line to retract.
>
> The mechanics: `Display` grew `cap` for this, because the obvious claim —
> that `scale: anchors` could express `(0,0) (96,96) (127,96)` — is false
> against the implementation. Anchors are value-only landmarks **evenly
> spaced** over the raw range, refused when non-positive or non-ascending,
> and interpolated geometrically; all three rules are the shape of
> `eq_freq`'s evidence, and a flat span breaks every one. `cap` is one number
> with one home, it is the vendor's own constant, the loader admits it on a
> linear scale only and refuses it outside the open interval `(from, to)`
> where it could never bite. The umenu-shaped alternative — reason 2's
> footnote below about a sixteen-option segmented control — remains open in
> §13 and is a widget decision, not a display one.

### The original analysis (still correct; only its conclusion is overturned)

Everything about this one is now known, and none of it fits a scalar readout.

**The formula is doubly attested.** `HakenMidi.h`:1231-1236:

```
idBendRange  = 40    the bend range
  defBendRange = 96  the default is the maximum, good for the editor's surface display
  maxBendRange = 96  the maximum is always used internally, whatever the bend-range value;
                     values above 96 select MPE+ ch1's bend range           8.60
  #define  ch1Bend(b) MAX(1,(b)-maxBendRange+1)
```

and the Editor draws poke 40 as a **umenu of sixteen discrete choices**:

```
values  1 2 3 4 5 6 7 12 24 36 48 96 | 97 100 102 107
labels  "Midi Bend Range 1" 2 3 4 5 6 7 12 24 36 48 "96 (maximum)"
        | "96 : 2 (MPE+ : ch1)" "96 : 5" "96 : 7" "96 : 12"
```

**So the id means two different things either side of 96.** At or below 96 the
value IS the bend range in semitones. Above 96 the members stay at 96 and the
value sets *channel 1's* range to `v − 95`. The Editor shows that as a pair,
`96 : 12`, which is exactly what the 348-of-350 factory value of 107 means.

### ...and it corrects a factor of two in `CLAUDE.md`

The trap list records `max(0.5, (id40 − 95) / 2)` semitones from a measured
sweep, and states in the same breath that the member range of ±48 is *"the
only number not measured"*. Substituting the header's `maxBendRange = 96` for
that 48 turns every measured point into an exact integer equal to `ch1Bend(b)`:

| id40 | 95 | 96 | 97 | 107 | 111 | 117 | 127 |
|---|---|---|---|---|---|---|---|
| measured echo (of 8192) | 43 | 43 | 85 | 512 | 683 | 939 | 1365 |
| `96 · 2 · echo / 8192` | 1.0 | 1.0 | 2.0 | 12.0 | 16.0 | 22.0 | 32.0 |
| `ch1Bend(b) = b − 95` | 1* | 1 | 2 | 12 | 16 | 22 | 32 |

`*` clamped. **The measurement was right and the assumed denominator was half
what it should be**, so the error cancelled in the ratio and the three
predicted points still landed. Note what settles it: only the *ratio* was ever
measured, and both readings fit the ratio — what breaks the tie is that under
the 96 reading the header's own two constants produce the result with no
unexplained factor anywhere, and that the cookbook's own instruction *"Set
Bend Range = 12, 24, 36, 48 or 96"* is in whole semitones, which are two of
the values the archives actually hold (`ocean triggs` 12, `vbrass 1` 24).

### Why no display

Three reasons, any one of which is sufficient:

1. **The meaning is piecewise**, and a `Display` is one scale over one range.
   `96` means 96 semitones of member bend; `97` means 96 for the members and 2
   for channel 1. No single number is the reading.
2. **The knob's own question is ambiguous.** A player reading "Bend Range" on
   the Playing page (the Voice page, before it merged into Playing 2026-08-06)
   means "how far does my pitch bend go", which is the *member*
   range — pinned at 96 for the 348 factory presets that ship at 107, and
   therefore not what a `v − 95` readout would say.
3. **The absolute unit assignment is a re-interpretation, not a measurement.**
   The table above is strong, and it is still two vendor documents against one
   sentence in `CLAUDE.md`, resolved on disk. It should not become a number on
   a panel before somebody re-runs `probe_standard_midi.py bendpoke` with the
   96 reading in mind.

**What it should probably become is a segmented control with the Editor's own
sixteen options**, which is a widget change and out of scope here.

---

## 6. `eq_tilt` — the unit is known and the curve is not, and that is the worst combination

`HakenMidi.h`:503 is `ccEqTilt = 83, // Eq Tilt, 64=flat`. The Osmose Preset
Cookbook discusses this exact control in **dB**, captioning its EQ comparison
plates `Tilt = -5dB, Freq = 15KHz, Mix = 100%` through `Tilt = +4dB`. So the
unit is almost certainly dB and the *mapping from 0..127 to dB is stated
nowhere*.

**The Editor does not state it either.** Its Tilt control is a bare 0..127
with no numerical style, drawn with the bipolar artwork (`ControllerStyle 0a`,
the same one FineTune uses) and legended only `Low High`. The one place the
whole Editor appends a dB suffix is Attenuation (CC 27), which computes
`-int(48 × (1 − v/126))` and prints it — so when Haken mean dB, they say dB,
and here they do not.

### The `± from flat` readout was considered and refused

This is the parameter the request's *"+/- where 0 is the midpoint"* fits best,
and a signed offset (`+12`, `−41`, `0` at flat) claims **no unit at all** — it
is the raw count re-referenced to a flat point the vendor attests. It was
built and then not shipped, for three reasons:

1. **The vendor's own editor draws exactly what this panel already draws** —
   bipolar artwork, raw number — and that is the strongest available statement
   about how this control should be presented.
2. **An unlabelled signed number on an EQ tilt is the single most likely thing
   on this surface to be read as dB**, and the cookbook's prose is precisely
   that misreading waiting to happen. The real span is roughly −5..+4 dB over
   most of the range, so `+12` misread as dB is wrong by a factor of three.
3. The centre is not unstated: `centred: true` already draws the arc from the
   middle, so the panel says *this scale has a centre* in the one place that
   costs nothing.

`Display.signed` exists and is exercised by `transpose`, so this is a decision
and not a limitation. **If somebody wants it, one YAML line turns it on.**

### What would settle the dB curve

Nothing on disk. It needs an instrument and a meter, or an ear: set CC 83 to
each of 8, 23, 64, 100, 127 with a known noise source and read the shelf
difference. The cookbook's plates give five (tilt, plate) pairs to check
against — they are the only numbers anybody has.

---

## 7. `eq_mix`, `fx_mix`, `comp_mix` — where percent is a convention and not a measurement

`0..127 → 0..100 %` is the obvious thing to do and it is a habit rather than a
finding. The three mixes are not equally supported, which is worth separating:

- **`eq_mix`** is the strongest: `HakenMidi.h`:505 is `ccEqMix = 85, // Eq Mix,
  0=dry, 127=wet`. **Both endpoints, stated.** What is *not* stated is that the
  law between them is linear, and a mix control is exactly where it might not
  be — an equal-power crossfade reads 71 % at the halfway point, not 50.
- **`fx_mix`** (`ccReciMix = 24, "recirc mix control"`) has no endpoints stated
  at all. The EaganMatrix User Guide describes the *matrix column* that feeds
  it as *"0 = dry, 1 = 100% wet, .5 = 50% wet/dry"* — which does assert
  linearity, but of a 0..1 formula value and not of the 0..127 CC, and the
  step between them ("the column value, scaled 0..1, is added to the dial") is
  the one nobody has checked.
- **`comp_mix`** (`ccCoThMix = 93`) has nothing, and its meaning switches with
  the output stage besides.

The Editor draws all three through `HE Controller Small.maxpat`, **which has
no numerical-style inlet at all** — its five inlets are ControllerValue,
MainName, AssignedPedalNumber, TextColor and LeftName. There is no mechanism
by which the vendor's own editor could put a unit on any of them.

**None shipped.** The `%` on the macros is a different case and stays: there
the range is `127 << 7` by measurement and 0.00–100.00 is a statement about
resolution rather than about an audio law.

What would settle `eq_mix`: a null test. Set tilt hard, sweep CC 85 through
0, 32, 64, 96, 127 and measure the shelf's approach — linear and equal-power
differ by 21 percentage points at the midpoint, which is audible.

---

## 8. The compressor is one factory gesture seen from three knobs

`comp_threshold`, `comp_attack` and `comp_ratio` have no unit anywhere: the
header names them (`ccThrDrv`, `ccAtkCut`, `ccRatMkp`) with a mode-dependent
gloss and no scale, and the Editor draws them raw with legends `Min Max`,
`Fast Slow`, `Min Max` / `Max 1:1`.

The corpus adds a warning about ever *fitting* one from the factory presets:

- **`comp_threshold` == `comp_attack` in 378 of the 383 archives that state
  CC 90.**
- **`comp_ratio` is a near-deterministic function of `comp_threshold`** — 68 of
  75 distinct CC 90 values map to exactly one CC 92 value, roughly
  `cc92 ≈ 26 + 0.8 × cc90`.

That is Expressive E's single **"comp. amt"** macro writing all three
together, which `osmose.yaml`'s own comment had suspected. So a `:1` ratio
curve fitted from this corpus would be measuring the macro, not the
compressor's law. The three knobs remain independently writable; the corpus
just cannot say what they mean.

---

## 9. `fx_dial_1..6` — names per algorithm, units nowhere

A per-algorithm unit is out of reach, and the reason is not that nobody
looked. The Editor's `p RecircNameSettings` relabels the six dials per
`idReciType` and gives each an *arc legend* — `Min Max`, `None Full`, `Slow
Fast`, `Short Long`, `None PingPong` — which is Haken's substitute for a unit:
a pair of words at the ends and a raw number in the middle. Not one of the six
has a numerical style set.

`HakenMidi.h`:483 does gloss `ccReci3 = 22` as recirculator dial 3 in note-number units, and
it does not generalise: R3 is *Damping* for the reverbs and *Feedback* for
every delay, so whatever "nn units" describes is true of one algorithm's dial
and not of the control.

**What did come out of this: the reverbs' six names were in the wrong order**,
and are fixed in a separate commit. See `osmose.yaml`'s `fx_algorithms`
header. 374 of the 529 factory presets are short reverb, so dial 1 said
`predelay` on a value that is diffusion for the majority of the library.

One corpus finding worth keeping: all 36 analog-echo archives hold dial 3
(feedback) in **12..62**, never reaching the `above: 70` line this map draws
as `self-oscillates`. The vendor's own presets stay below the warning, which
is independent support for a threshold that was previously just a note.

---

## 10. `headphone_level` and `line_level` are not preset data

`(for OS)` in the header, and three readings agree: absent from all 529
archives, constant at `cc67 = 39` / `cc68 = 76` across all ten committed
dumps and six different presets, and **the Editor has no control for either**
(enumerating every `route N` fed by `r ctlin1`/`r ctlin16` gives its whole CC
receive surface, and 67 and 68 are not in it).

They stay on the panel — nothing else it reaches says anything about the
outputs — but they will never be part of what a preset holds. `line_level`'s
declared default was 73 against the instrument's 76 and is corrected.

---

## 11. Why "no unit" is a strong negative here

Nine rows say *nothing anywhere*, and this is the argument that they are real
negatives rather than a search that stopped early.

**The Editor's display mechanism was traced end to end.** Every knob is a
bpatcher of `HE Controller.maxpat`, whose **inlet 8 is `NumericalStyle`**, and
its `p NumericalStyle` subpatcher carries the vendor's own table verbatim
(an excerpt of that comment in `HE Controller.maxpat`, © Haken Audio, quoted as
evidence — see the source note at the top of `docs/HAKEN_EDITOR_EVIDENCE.md`):

```
Numerical Styles:
 1:      0 ..  127   (128:  0..127)
 2:    -60 ..   60   (121:  4..124)   +/- cents
 3:  -1.00 .. 1.00   (101:  0..100)   biqB/sinB
 4:    0.0 .. 1.00   (101:  0..100)
 5:    -24 ..   24    (49: 36.. 84)   kinetic nn
 …
```

If nothing drives inlet 8, the style is 1 — the raw 0..127. Driving it was
enumerated across the whole tree: styles are set for BiqBank, SineBank,
Kinetic, FineTune, Actuation, Quintizer and (explicitly, as style 1) the six
macros. **Not one of the parameters in this document.** And the mixes and
gains use `HE Controller Small.maxpat`, which has no such inlet at all.

**No style in that table emits a unit string.** The whole Editor appends a
unit in exactly two places, and both compute it first: `p
SpectralPeakCalculator` does `440 * pow(2,(n-69)/12)` into `sprintf %3.1f Hz`,
and Attenuation does `-int(48*(1-v/126))` into `append dB`. That is the
positive control that makes the negative sound — **when Haken mean a unit,
they say it**.

Note also style 5 in that table: `-24 .. 24 (49: 36..84) kinetic nn`. The
range and the arithmetic are `transpose`'s exactly, for a different parameter
— independent evidence that this is how Haken write a semitone offset.

---

## 12. What it cost on the panel

**A 7-bit knob that gains a `display` drops its hub reading from 27 px to
22 px.** That is pre-existing behaviour (`KnobDial.qml` keys the size on the
presence of a display) and it now applies to two more controls, so the Playing
page draws `Middle C` and `Interval` at 22 where their neighbours are at 27.
Nothing elides.

`test_EVERY_declared_display_FITS_the_hub_at_EVERY_value` is the gate: it
sweeps **every device value** of every 7-bit display, takes the string QML
*actually drew*, and measures it in the hub's own font against the hub's own
chord. It was watched failing on a deliberately over-wide declaration —
`transpose draws '+2000.00' at 96.4px against a 54.8px chord`.

Measured on the detail row (hub 57.0 px, against the macro bay's 69.6):

| | chord | widest reading | spare |
|---|---|---|---|
| `eq_freq` at 22 px | 54.8 | `10.0` 40.7 | +14.1 |
| `eq_freq` at 27 px | 53.7 | `10.0` 50.7 | **+3.0** |
| `transpose` at 22 px | 54.8 | `+20` 38.8 | +16.1 |
| `mono_interval` at 22 px | 54.8 | `106` 36.1 | +18.7 |
| a raw knob at 27 px | 53.7 | `127` 42.3 | +11.4 |

So the 5 px buys **margin**, and 3.0 px is not much to absorb a font change on
a machine that measures text differently from this one.

### The sweep earned its keep on its first run

I twice got this wrong in a way only the sweep caught. I first wrote that the
shrink was load-bearing because `999` needs it, then provoked the gate by
forcing 27 px back and **it passed** — my arithmetic had used the whole em
where this file's chord model uses `0.71 × pixelSize` (digits have no
descenders). So the claim was wrong.

Then the sweep found the reading I had not thought of at all. **`eq_freq`
could draw `1000`** — four glyphs, 61.9 px against a 53.7 px chord, because
`readout` prints `Math.round(v)` below a kilohertz and the Hz/kHz threshold
was tested on the *raw* value, so 999.6 Hz came out `1000 Hz` instead of
`1.0 kHz`. It was reachable only once `eq_freq` became anchored: under the old
log taper the reading stepped 973 → 1.0 and skipped the boundary by luck.

The threshold is on the rounded value now, in one function both `readout` and
`readoutUnit` call — two copies of it is how a hub comes to read `1.0` over
`Hz`. **A budget checked at the endpoints would have found neither of these**;
both live in the middle of a range.

**Nothing was added to the preset panel's 190 px column**, which has 4 px
spare and is where a layout cost would actually hurt.

---

## 13. Things this document does not do, and what would settle them

| question | what would settle it | cost |
|---|---|---|
| `eq_tilt`'s dB curve | five CC 83 values against a meter or the cookbook's plates | instrument + ears |
| `eq_mix` linear or equal-power | sweep CC 85 with the tilt hard; the two differ by 21 pp at midpoint | instrument + ears |
| `bend_range`'s member range: 96 or 48 | re-run `probe_standard_midi.py bendpoke` with a note sounding and count semitones by ear — **a shipping display now rests on the 96 reading** (§5's overturn), so this run retracts or confirms a number on the panel | instrument + ears |
| the four `comp_*` curves | a meter, and one knob at a time to get past the factory macro | instrument + meter |
| `fx_dial_*` per-algorithm units | probably nothing — the vendor does not have them either | — |
| `mono_interval` 62 and 64 | one preset each in the archives; nobody names them | — |
| `bend_range` as a 16-option segmented control | a widget decision, not an evidence one | design |

---

## 14. See also

- `osmose/params/osmose.yaml` — every entry above carries its reasoning at the
  parameter, which is where somebody changing it will actually be looking.
- `osmose/params/loader.py` — `Display`, and why `signed` and `anchors` exist.
- `docs/WHAT_IS_ADJUSTABLE.md` — what the instrument holds and what the panel
  reaches; §2 is the neighbouring question.
- `docs/HAKEN_EDITOR_EVIDENCE.md` — what the editor SENDS. This document is
  its counterpart: what the editor *shows*.
- `docs/VENDOR_DOCUMENTATION.md` — the scoping rule that keeps a Continuum
  reading of a Haken header out of an Osmose conclusion.
