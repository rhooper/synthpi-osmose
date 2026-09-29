# Stream 19 — the EaganMatrix's formulas

## MEASURED ON HARDWARE — 2026-08-04, firmware 10.52

**FORMULAS ARE WRITABLE OVER MIDI FROM THIS PROJECT.** `scripts/probe_formula.py`,
run on the Pi with the surface stopped, five rungs, the last one a write. Every
open question this document listed as unsettled is answered below except one.

| rung | question | answer |
|---|---|---|
| F1 | does a formula request answer at all? | **YES** — 747 messages, streams `[0,1,5,6,14,15,19,20]`, **79 ids** |
| F1b | does the echo track the selector? | **YES for 1..5.** Selector **0 reads back as 1** |
| F1c | does the cursor survive a RECALL? | **NO** — echo `None`, no stream 19 after |
| F3 | is a recall an UNDO for a formula? | **YES — all 79 ids identical, id for id** |
| F4 | does a stream-19 poke LAND? | **YES — id 38, 0 → 1, and exactly ONE id moved** |

**THE WRITE IS THE HEADLINE AND IT IS CLEAN.** Into formula 12, which no cell of
the loaded patch names, so it was inaudible whether or not it landed. `id 38`
(`idFormOp`) read back exactly what was asked for, **one id differed out of
seventy-nine** — no collateral, no arithmetic of the device's own — and the
recall put it back with **zero** differing from the baseline.

**q2 IS ANSWERED AND THE ANSWER IS THE OPPOSITE OF THE WORRY.** This document
warned that the cursor is persistent, so once set *"every dump carries stream
19 — +81 messages and +19% per snapshot"*, and the panel design work treated
"park it on close" as a requirement. **A recall clears it.** Both facts hold
together: the cursor persists across plain `configToMidi` requests within a
preset, and a preset change drops it. So the idle poll cannot inherit one and
the +19% is bounded to the preset a reader is actually looking at.

**q5 IS HALF ANSWERED.** Selector 0 echoed back **1**, so it does not address a
distinct formula or a secondary set. The bound: the sweep ran 0 first with the
cursor already at 1 from the previous run, so *"0 was ignored and the cursor
stayed"* and *"0 means 1"* are the same observation. Distinguishing them costs
one run that parks the cursor elsewhere first, and nothing depends on it.

**...AND THE PANEL READS IT, SINCE 2026-08-05.** The patch detail's MATRIX
view: select a cell holding `formula E` and the band grows a `FORMULA` button
and a lane saying `E · X — Y i Z i`. That is ids 27/28/29 through
`dump.formula_macros`, which §5 calls the prize — the only place in the whole
protocol the instrument states which macros a preset uses.

**...AND THE READOUT GREW A FULLER FACE ON 2026-08-06 — §9 is the operator,
the blend, and W's own drive chain, the rest of what a stream-19 block was
already carrying and nothing decoded before was showing.**

**IT IS A READ AND THERE IS NO WRITE BESIDE IT.** Formulas are writable, as the
table above says, and F4 was safe *because it aimed at formula 12, which no
cell of the loaded patch named*. Every formula the panel can reach is one a
cell DOES name, so the probe's refusal is the panel's refusal too:
`tests/test_formula_read.py::test_nothing_here_can_write_a_formula` asserts
that no `ccStream` on any stream reaches the port across the whole read path.

**THE ONE WAY IT COULD BE WRONG WHILE LOOKING RIGHT** is the cursor, which is
this document's own recurring subject. `events.FormulaRead` carries the
SELECTOR — off the `ccFormSel` echo the device sends immediately before stream
19 opens, never off what was asked for — and the band draws the block only
where that selector matches the cell it is drawn beside. A block for another
formula reads `macros not read`; the letter stays, because it is a fact about
the cell rather than about the block. `docs/TRAPS_INSTRUMENT.md` §"A FORMULA
READOUT MUST SAY WHICH FORMULA IT IS DESCRIBING" carries the rest.

**WHAT WAS NOT MEASURED**, stated because a silence is not a result: only ONE id
was written, on ONE formula, once. The header's precedence rules
(`idSgW`/`idNegW` before `idHeightW`, each `idNeg*` before the value it signs)
are untested — `idFormOp` was chosen precisely because it sits in none of those
chains. A write into a formula the patch DOES use is untested and the probe
**refuses** it.

**THE PROBE REFUSES AN AUDIBLE WRITE, AND THAT GUARD IS THE PART WORTH
KEEPING.** The file's header claimed the write "aims at a formula nothing
references" from the first draft, and for an hour that was a sentence in a
comment and nothing in the code. It is enforced now: the loaded patch's cell
values are read, and a selector among them is refused with the unused ones
listed. The first thing it did on being added was **refuse formula 3**, which
the loaded preset uses and which the run before it would have written into.

---

Written 2026-07-31, from the first capture this project has ever had of stream 19.

A patch point in the EaganMatrix says *"formula A"*. It does not say what A computes.
`docs/OSMOSE_MIDI_PROTOCOL.md` has recorded for as long as it has existed that formulas are
named but not carried, and that stream 19 — `s_Form_Poke`, the stream that carries them — had
never been volunteered by this instrument. That turns out to have been a question of asking
correctly rather than a limit of the firmware.

Everything below is traceable to one of three places, and the document says which every time:

- **the header** — `HakenMidi.h` 10.52, Haken Audio's own protocol definition — © Lippold Haken,
  no licence grant; see `docs/OSMOSE_MIDI_PROTOCOL.md` § Licensing of `HakenMidi.h`. Read from the
  copy pachde-CHEM (itself MIT) bundles at `boneyard/HakenMidi-10.52.h`; bundling does not
  relicense it. Use 10.52; the 10.7x
  copy at `src/em/` describes a later firmware. (For stream 19 specifically the two agree
  exactly — 79 ids, identical numbers and names — but that is a fact about this stream, not a
  licence to use the wrong header.)
- **the capture** — `tests/fixtures/config-dump-with-formulas-the-analog.json`, 686 messages
  from the preset "the analog", taken 2026-07-31. `tests/fixtures/config-dump-fat-model-d.json`
  is the control: a dump taken the old way, with no stream 19 in it. Both left the tree
  2026-09-28 for the private osmose-data repository (git history); the suite now runs on
  generated twins of the same shape, `config-dump-beta-formulas.json` and `config-dump-alpha.json`.
- **arithmetic on the capture** — counting, and comparing the two.

Where something is inferred rather than read, it is marked as inferred and the reason is given.
A wrong id table is worse than no id table, because everything downstream renders confidently
wrong and nothing anywhere says so.

---

## 1. How to ask for it

`ccMatOp` is **CC 45**, and `matRefresh` is **value 124**. The header's own words for it are
*"rx: retransmit matrix, current formula, text"*.

Sending `matRefresh` alone returns the eight streams this project has always seen. Decoding the
control capture confirms it: streams 0, 1, 5, 6, 12, 14, 15 and 20 — name, control text, the two
graph-table streams, BiqSin, Conv, the thumbnail and the matrix configuration. No 19.

Send **`ccFormSel` (CC 34) first**, then `matRefresh`, and the dump carries stream 19 as well.
It worked with `ccFormSel` on channel 16 and on channel 1. That is the whole of the discovery,
and it is why this went unfound: nothing else about the request changes.

Two consequences, both reported from the hardware rather than derivable from the capture:

- **Afterwards, even a plain `configToMidi` carries stream 19** — 686 messages where the same
  preset had been giving 605. So `ccFormSel` is not a per-request flag. It is an editor cursor
  the device *holds*, in the same family as `ccRow` and `ccCol`, and it survives the request that
  used it.
- **It selects; it does not edit.** Macros and EQ tilt were identical before and after.

The capture is consistent with a held cursor and does not prove it: one dump cannot show
persistence. What the capture *does* show, and this matters more, is that **the device announces
the cursor**. `ccFormSel` arrives on channel 16 in the message immediately before the stream
opens:

```
index 500   ch16 CC 56 = 127     s_StreamEnd — the previous stream closes
index 501   ch16 CC 34 = 1       ccFormSel — formula A
index 502   ch16 CC 56 = 19      s_Form_Poke opens
index 503   ch16 0xAF 50 0       …79 (id, value) pairs
```

So a dump carrying formulas says which formula it is talking about, and a reader does not have to
remember what it asked for. That is the single most useful structural fact in this document, and
`test_the_dump_names_the_formula_it_is_describing` asserts it positionally — presence alone would
be satisfied by a `ccFormSel` anywhere in the burst, and where it sits is the evidence that it
labels the stream.

The stream costs 79 sData messages plus its bracketing — a `ccStream 19`, a `ccStream 127` and
the `ccFormSel` echo, 82 messages in all. The reported delta was 81, which is close enough to
account for and not close enough to assert; the exact bracketing of the *previous* dump was not
captured.

---

## 2. One formula, not all of them

**One refresh gives one formula.** Four independent lines of evidence, and they agree:

1. **The header's section banner.** *"Assignments of id for s_Form_Poke; these configure formula
   parameters. These affect the formula selected by ccFormSel; ccFormSel must precede use of id
   below."*
2. **The header's word for `matRefresh`** — *"retransmit matrix, **current** formula, text"*.
3. **The id set.** The header defines exactly 79 ids in the `s_Form_Poke` block. The capture
   carries exactly 79 sData pairs, no id twice, and the two sets are equal — nothing missing and
   nothing spare. That is what one complete formula looks like.
4. **Arithmetic.** A preset holds 44 formulas (`matA` = 1 … `matV_` = 44). All of them at 79 ids
   each would be 3,476 sData pairs. The whole capture, every stream and every CC, is 686
   messages.

Confidence: as close to certain as this project gets without a second capture at a different
`ccFormSel`. The one thing left open is what `ccFormSel` values other than 1 do — see §7.

**This is the third time this decoder has met the cursor trap.** `Dump.formula` is a single dict
keyed by id, so two formulas collected together keep the last value of every id, and
`Dump.ch16_cc` is keyed by CC number, so it keeps the last `ccFormSel` — the merge is silent and
the result reads as one coherent formula. It did not bite while nothing swept `ccFormSel`, and it
would have bitten the moment anything did, which is the only way to read a preset's whole set.

**Fixed 2026-08-01, in the shape `cells` already had:** `Dump.formulas` is
`dict[int, dict[int, int]]` keyed by the selector, filled from the `ccFormSel` the device itself
supplies, and `Dump.formula` is left as the single-formula view every existing reader wants —
now meaning *the block the dump last described* rather than *every block merged*, so nothing
anywhere silently reads two formulas as one.
`test_two_formulas_in_one_collection_are_kept_apart` is the same test the other way round.

---

## 3. The id table

Every row's **name and number** come from the header, and every row's **value** was observed in
the capture — all 79 ids arrived. What varies from row to row is whether the *meaning of the
value* is settled, and that is what the provenance column records:

| mark | meaning |
|---|---|
| `header` | the header names every value of this id, densely from zero. Safe to render as a word. |
| `header, shared with id N` | the vocabulary is declared under a different id and the header says so — "see values defined at idTransY", "order-of-magnitude: m0p001..m1000p0". |
| `header, partial` | the header names *some* of the range. A value inside the named part is safe; outside it, only the digits are honest. |
| `flag` | the header describes it as true/false. |
| `number` | a plain number — a height, a note number, 0..12 of shelf. The header gives the range, not names. |
| **`unresolved`** | the id names something, and which base it counts from is not established. Do not render these as words. |
| **`measured`** | the header alone left the base ambiguous; live hardware settled it — §10. Safe to render as a word. |

"the analog", formula A:

| id | name | the header's words | value | reading | provenance |
|---:|------|--------------------|------:|---------|------------|
| 1 | `idMultX` | multiplier for X (order-of-magnitude: m0p001..m1000p0) | 3 | m1p0 | header, shared with id 41 |
| 2 | `idMultY` | multiplier for Y (order-of-magnitude: m0p001..m1000p0) | 4 | m10p0 | header, shared with id 41 |
| 3 | `idMultZ` | multiplier for Z (order-of-magnitude: m0p001..m1000p0) | 4 | m10p0 | header, shared with id 41 |
| 4 | `idInitX` | cContinuous, cInitial, cDerivative, cRelative | 0 | cContinuous | header, partial |
| 5 | `idInitY` | cContinuous, cInitial, cDerivative, cRelative | 0 | cContinuous | header, partial |
| 6 | `idInitZ` | see definitions below | 0 | cContinuous | header, partial |
| 7 | `idAncDom` | domain of Ancillary Formula, values listed below | 0 | aWXYZ | header |
| 8 | `idAncLookup` | use first ancillary result to index lookup | 0 | aLookNo | header |
| 9 | `idAncLimit` | false = normal, true = engage matrix column limiter | 0 | off | flag |
| 10 | `idAncNN` | false = normal, true = do conversion from kHz to nn | 0 | off | flag |
| 11 | `idAncTAorAll` | false = normal, true = Touch Area / All Fingers | 0 | off | flag |
| 12 | `idTransBl` | blend transfer function (see values defined at idTransY) | 0 | yzLinear | header, shared with id 55 |
| 13 | `idNegW` | true for -idHeightW; no effect until idHeightW received | 0 | off | flag |
| 14 | `idNegW2` | true for -idHeightW2 | 0 | off | flag |
| 15 | `idNegBegX` | true for -idVBegX | 0 | off | flag |
| 16 | `idNegBegX2` | true for -idVBegX2 | 0 | off | flag |
| 17 | `idNegEndX` | true for -idVEndX | 0 | off | flag |
| 18 | `idNegEndX2` | true for -idVEndX2 | 0 | off | flag |
| 19 | `idNegBegY` | true for -idVBegY | 0 | off | flag |
| 20 | `idNegBegY2` | true for -idVBegY2 | 0 | off | flag |
| 21 | `idNegEndY` | true for -idVEndY | 0 | off | flag |
| 22 | `idNegEndY2` | true for -idVEndY2 | 0 | off | flag |
| 23 | `idNegBegZ` | true for -idVBegZ | 0 | off | flag |
| 24 | `idNegBegZ2` | true for -idVBegZ2 | 0 | off | flag |
| 25 | `idNegEndZ` | true for -idVEndZ | 0 | off | flag |
| 26 | `idNegEndZ2` | true for -idVEndZ2 | 0 | off | flag |
| **27** | **`idXMacr`** | **macro assignment for X component of formula (0 none, or 1..96)** | **0** | **no macro** | **header** |
| **28** | **`idYMacr`** | **macro assignment for Y component of formula** | **1** | **macro i** | **header** |
| **29** | **`idZMacr`** | **macro assignment for Z component of formula** | **1** | **macro i** | **header** |
| 38 | `idFormOp` | formula's operator | 0 | fAdd — W+X+Y+Z | header |
| 39 | `idBlend` | blend control for primary/secondary formula values | 3 | psMacro | header |
| 40 | `idSgW` | W shape generator selection, must precede idHeightW | 0 | wSgConstant | header |
| 41 | `idMultW` | multiplier for W (order-of-magnitude: m0p001..m1000p0) | 4 | m10p0 | header |
| 42 | `idHeightW` | height for W, with idNegW −1.00..1.27 in 0.01 steps | 0 | 0.00 | number |
| 43 | `idHBegX` | beginning X (horizontal) 0..12; end of left shelf | 0 | 0 | number |
| 44 | `idZeroX` | note number for zero X component (60 = middleC is default) | 60 | middle C | number |
| 45 | `idVBegX` | beginning X (vertical) 0..100 | 0 | 0.00 | number |
| 46 | `idVEndX` | ending X (vertical) 0..100 | 0 | 0.00 | number |
| 48 | `idInterp` | interpolation value 0..127 (interpDef is 40) | 1 | 1 | number |
| 49 | `idHEndX` | ending X (horizontal) 0..12; start of right shelf | 12 | 12 | number |
| 50 | `idShapeW` | accessory for idSgW: select delay tap# or sg shape | 0 | n/a — idSgW is wSgConstant, not used in this context | header, partial — §10 resolves the context-dependence |
| 51 | `idVBegY` | beginning Y (vertical) 0..100 | 0 | 0.00 | number |
| 52 | `idVEndY` | ending Y (vertical) 0..100 | 98 | 0.98 | number |
| 53 | `idHBegY` | beginning Y (horizontal) 0..12 | 0 | 0 | number |
| 54 | `idHEndY` | ending Y (horizontal) 0..12 | 12 | 12 | number |
| 55 | `idTransY` | transfer function and polarity | 0 | yzLinear | header |
| 56 | `idAncOp` | first ancillary operation | 0 | aMul | header, shared with id 100 |
| 57 | `idAncVal` | selects first ancillary value | 3 | a1p0 | header, partial |
| 58 | `idVBegZ` | beginning Z (vertical) 0..100 | 0 | 0.00 | number |
| 59 | `idVEndZ` | ending Z (vertical) 0..100 | 50 | 0.50 | number |
| 60 | `idHBegZ` | beginning Z (horizontal) 0..12 | 0 | 0 | number |
| 61 | `idHEndZ` | ending Z (horizontal) 0..12 | 12 | 12 | number |
| 62 | `idTransZ` | transfer function (see values defined at idTransY) | 2 | yzSquared | header, shared with id 55 |
| 63 | `idPersist` | formula persistence 0..127 | 0 | 0 | number |
| 66 | `idScaleW` | *(the header gives no note)* | 0 | wNone | header |
| **67** | **`idSWMacr`** | **accessory for idScaleW: macro select (0..95)** | **0** | **n/a — idScaleW is wNone, so this raw 0 is not driving anything** | **measured, §10** |
| **68** | **`idBlMacForm`** | **accessory for idBlend: macro 0..95 or formula 0..44** | **4** | **macro v — ZERO-BASED, one lower than `idXMacr`'s own numbering at every value** | **measured, §10** |
| 73 | `idHeightW2` | secondary idHeightW | 0 | 0.00 | number |
| 75 | `idVBegX2` | secondary idVBegX | 0 | 0.00 | number |
| 76 | `idVEndX2` | secondary idVEndX | 0 | 0.00 | number |
| 77 | `idVBegY2` | secondary idVBegY | 0 | 0.00 | number |
| 78 | `idVEndY2` | secondary idVEndY | 100 | 1.00 | number |
| 79 | `idVBegZ2` | secondary idVBegZ | 0 | 0.00 | number |
| 80 | `idVEndZ2` | secondary idVEndZ | 50 | 0.50 | number |
| 81 | `idPersist2` | secondary idPersist | 90 | 90 | number |
| 82 | `idInterp2` | secondary idInterp | 1 | 1 | number |
| 85 | `idTransX` | X transfer function | 1 | xKHz | header |
| 96 | `idReluct` | formula reluctance 0..127 | 0 | 0 | number |
| 97 | `idReluct2` | secondary idReluct | 0 | 0 | number |
| 100 | `idAncOp2` | second ancillary operation | 0 | aMul | header |
| 101 | `idAncVal2` | selects second ancillary value | 3 | a1p0 | header, partial |
| 112 | `idQuantX` | x quantization | 0 | none | header, partial |
| 117 | `idSgM` | accessory for idSgW: sg phase modulation | 0 | none | header, partial |
| 118 | `idLoW` | low nn for W | 0 | 0 | number |
| 119 | `idHiW` | high nn for W | 119 | 119 | number |
| 121 | `idHBegBl` | beginning blend (horizontal) 0..12 | 0 | 0 | number |
| 123 | `idHEndBl` | ending blend (horizontal) 0..12 | 12 | 12 | number |
| 124 | `idAllW` | true for W zone repeats every octave | 1 | on | flag |
| 125 | `idInitW` | true for idHiW/idLoW based on initial pitch | 0 | off | flag |

The 49 ids the header does not define — 0, 30…37, 47, 64, 65, and the rest — did not arrive.
The device sends the 79 it has and nothing else.

### Where the value words come from, and where they deliberately do not

`osmose/wire/matrix_names.py` now carries `FORMULA_VALUES`, once generated by
`scripts/gen_matrix_names.py` (retired 2026-09-29; the module reads the derived
header through `osmose/wire/haken_header.py` now) from the same header as the id names. The generator emits a
value vocabulary **only where the header's nested block enumerates 0, 1, 2 … complete**, and the
five it refuses are the interesting half:

- **`idInitX` / `idInitY` / `idInitZ` (4, 5, 6)** — `cRelative` and `cReleaseF` are both 3;
  `cContinuousNT` and `cReleaseP` are both 4. Which name is right depends on whether the id is
  X, Y or Z, and the block cannot say. Values 0, 1 and 2 are unambiguous for all three, which is
  why the reading column above gives `cContinuous` while the table stays "partial".
- **`idShapeW` (50)** — `wLastTap` is 3 and so is `wPulseEnd`. The id is overloaded by `idSgW`:
  when W is a delay tap it selects a tap number, when W is a shape generator it selects a shape.
  First-definition-wins would render every `wPulseEnd` as `wLastTap`.
- **`idAncVal` / `idAncVal2` (57, 101)** — dense from `a0p0` to `a10p0` at 0..9, then sparse:
  10..53 name formulas, 54..125 name macros i..m72, 126 is the MIDI clock. A lookup at 15 would
  find nothing, and a table that pretended otherwise would be wrong.
- **`idSgM` (117)** — starts at 1, and is sparse after 4.
- **`idHBegX` (43) and `idInterp` (48)** carry `hMax = 12` and `interpDef = 40`. Those are a
  *bound* shared by six ids and a *default*, not value names. Rendering "HBeg X = hMax" is worse
  than "HBeg X = 12".

`idXMacr`'s own block (`xyzNoM` = 0, `xyzI` = 1) passes the density test and is dropped anyway:
two points of a 0..90 range would name value 1 and leave value 7 — which is macro m7 — as a
digit. `macro_label()` covers the whole range instead.

Six ids take their vocabulary from another id, and the generator's `VOCAB_ALIAS` records the
header sentence that says so for each: `idMultX`/`Y`/`Z` from `idMultW`, `idTransBl` and
`idTransZ` from `idTransY`, `idAncOp` from `idAncOp2`. The generator fails if a target has no
vocabulary, so a header that moved one would break the build rather than silently emit nothing.

---

## 4. What it says about "the analog"

The dump decodes to a preset name, six macro labels, 72 matrix entries, **25 patch cells** and
**one formula** — A, because `ccFormSel` was 1 and the header's `ccFormCopy` enum anchors
`cpyA = 1 /*matA*/` to the same numbering the cells use. Formula A is genuinely in the patch:
cell (13, 16) holds value 1, which is `CellValue.FORMULA_A`.

Named through the header's row and column vocabularies, the patch is:

```
OscFil1  -> OscFilIn2  = 1              Direct1  -> OscFilIn4 = formula H
OscFil2  -> SL         = formula D      Direct1  -> OscFilF4  = X (pitch)
OscFil2  -> SR         = formula D      Direct1  -> SgF1      = 4
OscFil2  -> C1         = 1              Direct1  -> SgT1      = W
OscFil3  -> OscFilIn2  = formula I      Direct1  -> SgF2      = formula F
OscFil4  -> SL         = formula D      Direct1  -> SgT2      = W
OscFil4  -> SR         = formula D      Direct1  -> SgF3      = 0.75
Direct1  -> OscFilF1   = X (pitch)      Direct1  -> SgT3      = W
Direct1  -> OscFilB1   = formula C      Multiply -> OscFilF1  = formula E
Direct1  -> OscFilF2   = formula A      Multiply -> OscFilIn2 = formula K
Direct1  -> OscFilB2   = formula B      Multiply -> OscFilF3  = formula G
Direct1  -> OscFilF3   = X (pitch)      Multiply -> OscFilF4  = 0.25
Direct1  -> OscFilB3   = formula J
```

Twenty-five cells naming **eleven distinct formulas, A through K**. That number is the one that
decides what a full picture costs — see §6.

Formula A itself, read through the table:

- `idFormOp` is `fAdd`: the formula is **W + X + Y + Z**.
- **W is nothing.** `idSgW` is `wSgConstant` (always 1), but `idHeightW` is 0, so the term
  contributes zero. `idScaleW` is `wNone`, and `idSWMacr` is therefore not in use.
- **X is nothing either.** `idVBegX` and `idVEndX` are both 0, so the vertical span is flat,
  whatever `idTransX` (`xKHz`) and `idZeroX` (middle C) would otherwise do with it. `idXMacr` is
  0 — no macro.
- **Y runs 0.00 to 0.98, times ten, linearly, from macro i.**
- **Z runs 0.00 to 0.50, times ten, squared, from macro i.**
- Both ancillary operations are `aMul` by `a1p0` — multiply by 1.0, a deliberate no-op.
- `idBlend` is `psMacro`, so the formula crossfades between its primary values and its secondary
  ones under a macro. What differs between the two sets is `idVEndY` 98 against 100 and
  `idPersist` 0 against 90 — so the blend is essentially a *persistence* control.

Cell (13, 16) is Direct1 into the **second filter's frequency**. So formula A is a filter sweep
driven by macro i — and the preset's own control text says `i=cutoff_cutoff`. Two independent
statements, from different streams, agreeing. That agreement is the only real check available on
a table this size: if the ids were off by one, the reading would be nonsense rather than a
Minimoog's filter knob.

---

## 5. Does it name the macros

**Yes — for the formula you asked about, and only that one.**

This is the prize, so it is worth being precise about what has and has not been established.

`idXMacr` (27), `idYMacr` (28) and `idZMacr` (29) are present, they are part of every stream-19
block, and the header defines their encoding exactly: *"macro assignment for X component of
formula (0 none, or 1..96)"*, with `xyzNoM = 0, xyzI = 1` and the comment *"0 = no macro, 1..90 =
i..vi, m7..m90"*. So **0 is none, 1..6 are i..vi, and 7..90 are m7..m90** — the extended macros
keep their own numbers, which is the internal check that the numbering is the one intended.
`matrix_names.macro_label()` implements exactly that and nothing more.

For "the analog", formula A: X uses no macro, **Y and Z both use macro i**.

**Why this matters.** Nothing else in the protocol states which macros a preset uses. A preset's
control text carries labels for `i`…`vi` and stops. All 84 extended macros arrive at their rest
value in every capture on this desk — MSB 64, LSB 0, the header's `zero14` — so the value cannot
distinguish "wired and sitting at rest" from "never used". Stream 19 is the only place the
instrument says.

**What this capture cannot settle.** Formula A uses macro i, which the control text had already
named. Anything about m7…m90 would have to come from one of the other ten formulas "the analog"
references, and one refresh carries one formula. So the capture proves the *question is
answerable*; it is not the answer. `test_this_capture_cannot_settle_the_extended_macros` says so
in the suite rather than leaving it to be assumed.

**Two more ids name a macro, and their base was not established — UNTIL 2026-08-06, §10.**
`idSWMacr` (67) is the macro that scales W when `idScaleW` is `wMacro`; `idBlMacForm` (68) is the
macro that drives the blend when `idBlend` is `psMacro`, or a formula when it is `psForm`. The
header gives both as **"0..95"**, where `idXMacr` and its two siblings are **"0 none, or 1..96"**
— a different range, and therefore a different base. Under a zero-based reading `idBlMacForm` = 4
is macro v; under the `idXMacr` reading it is macro iv. "the analog" labels those `release` and
`vibrato` respectively, and since the blend it drives is a persistence control, `release` fits
better — which was suggestive and not evidence when this paragraph was first written. **§10
measured it against real hardware: the shared space is ZERO-BASED, so `idBlMacForm` = 4 really is
macro v, and "the analog"'s own control text — `release` — was the right guess.**
`matrix_names.FORMULA_XYZ_MACRO_IDS` still does not carry 67/68 (`macro_label` takes an
`idXMacr`-style number and would need the +1 applied before the call, which folding them into that
tuple cannot express — `osmose/core/patch_points.py` applies it one layer up instead), but they are
no longer guesses: `patch_points._formula_macro` reads both.

A third path existed and had never been tried, until it was what settled the question. **`ccMacrUses`
is CC 36**: *"request list of formulas using specified macro (via s_MacrUses)"*, answered on
**stream 18**, `s_MacrUses`. That inverts the question — instead of fetching eleven formulas and
reading their macro fields, ask once per macro and get back the formulas that use it. §10 has the
account; §7's own experiment 1 named this "the one to run first" and it took until this session to
actually be run.

---

## 6. What it costs

**On the wire.** One formula costs one `ccFormSel` plus one `matRefresh`, and the reply is a
whole dump — the capture is 686 messages, of which 82 are the formula. The notes put a dump at
about 1.4 s, so a formula is about 1.4 s. "the analog" references eleven formulas, so a complete
picture of one preset is roughly **fifteen seconds**. Across 609 presets that is two and a half
hours, which is the same order as a full scan and is not something to do casually.

There is a much cheaper shape available, and it follows directly from the cursor being
persistent: **the formula is a free rider on a dump that was going to happen anyway.** A scan
already takes one dump per slot and already discards most of it. Set `ccFormSel` once before the
scan starts and every slot's dump carries that formula at no extra cost — one pass of the library
per formula, rather than eleven refreshes per preset. Whether the cursor survives a preset recall
is not established; it is the second experiment in §7, and the whole economy rests on it.

**On disk.** `snapshot_from_dump` has carried a `formula` key since before the stream existed, so
**the cost is already being incurred and there is no migration to do** — the snapshot is a JSON
column. Measured on the capture:

| | bytes |
|---|---:|
| the whole snapshot, with one formula | 3,613 |
| …with the formula removed | 3,047 |
| **one formula** | **566** |

That is **+19% per preset**, or about +345 KB across 609. Eleven formulas would be about 9.2 KB
per preset and 5.6 MB across the library, against the 1.9 MB the same 609 snapshots take without
any. Keeping one is cheap; keeping all of them roughly triples the database.

**The attribution gap was live, and it is the thing to be careful about.** Because the
device holds the cursor, every dump taken after the probe carries a formula — and
`snapshot_from_dump` wrote it with no record of *which* formula it is, beyond `ch16_cc["34"]`
happening to be in the same snapshot. Presets cached before the probe carry none. So the library
had already begun accumulating an inconsistent set of unlabelled formulas.

**Closed 2026-08-01**: the snapshot carries `formulas`, keyed by the selector, so anything written
from here on says which formula it holds without a second lookup. Rows written in between still
have `formula` and no `formulas` — an unattributed formula, which is exactly what they are, and
`ch16_cc["34"]` is still their only clue. The nested form duplicates `formula` for a dump that
carried stream 19: ~587 bytes, against a snapshot the notes put at ~3.6 KB. The two are kept
apart rather than reconstructed from one another because "the last block wins" would make the
reconstruction depend on JSON preserving dict order, and a snapshot is the archive of what the
device said.

---

## 7. Open questions, and the experiment for each

Ordered by what they would unlock.

**1. Does `ccMacrUses` work, and what does `s_MacrUses` look like?** — *the one to run first.*
CC 36 on channel 16 with a macro number, and watch for stream 18. The header describes it as
*"internally used to respond to ccMacrUses (to Editor)"*, so it exists and is meant for exactly
this. If it answers, "which macros does this preset use" costs a handful of small round trips
instead of eleven full dumps, and the reply also names which formulas to fetch — so it makes the
expensive path cheaper *and* targeted. If it does not answer, nothing is lost: sweeping
`ccFormSel` is already proven to work. Try macro 1 first, because "the analog" is known to use
it and a non-empty answer is easier to recognise than an empty one — and confirm the stimulus
reached the device before concluding anything from silence.

**2. Does the `ccFormSel` cursor survive a preset recall?** Set `ccFormSel` to something other
than 1, recall a different preset, and read the `ccFormSel` echo in the dump that follows. This
decides the whole economy in §6: if it survives, a scan can harvest one formula from the whole
library for free. It is also the shape of trap this project has been caught by before — a write
that reads back correct is not a write that lasts, and the preserve flags decide what a preset
load may overwrite. Verify across a recall, not merely across time.

**3. Does the echoed `ccFormSel` track the selection?** The capture shows `ccFormSel = 1`, and one
capture cannot tell a device reporting the operator's choice from a device reporting its own
default. Send `ccFormSel = 2`, refresh, and check that the echo reads 2 and that the values
differ from formula A's. Cheap, and everything in §2 about self-labelling depends on it.

**4. What base do `idSWMacr` and `idBlMacForm` count from? — SETTLED 2026-08-06, §10, WITHOUT the
Haken Editor.** This entry originally proposed setting a formula's W scale to macro **m7**
explicitly in the Haken Editor and reading `idSWMacr` back — a live human at the GUI, which this
project's own automation cannot do. §10 found a different, fully autonomous experiment that
answered the same question: `ccMacrUses` (CC 36, stream 18's `s_MacrUses`, §5's "third path" and
this list's own experiment 1) cross-referenced against `idSWMacr`/`idBlMacForm`'s own raw values
across a real preset's own 22 formulas. **The shared space is ZERO-BASED** — `idSWMacr`/
`idBlMacForm` raw N names the same macro `idXMacr`'s raw (N+1) does — measured across eight
independent macro numbers with zero exceptions, including raw value 0 naming a formula that was
genuinely macro-scaled, which rules out the alternative (`idXMacr`'s own convention reserves 0 for
"no macro", and a formula with `idScaleW == wMacro` cannot be using no macro).

**5. What is the range of `ccFormSel`?** 1..44 for the formulas is the obvious reading, since
`ccFormCopy` anchors `cpyA = 1 /*matA*/` and continues to `cpyW = 45 /*matW*/` for the
pseudo-sources. What 0 means is unknown — `ccFormCopy` documents 0 as "primary to secondary",
which hints that 0 may address the secondary set rather than a formula. Sweep 0..51 and record
which values produce a stream 19 and whether the ids differ.

**6. Can a formula be written?** Every stream-19 id is described in the header as configuring
something, and `ccStream` + `sData` is documented as write-only from the host's side. The
precedence rules matter here and the capture answers them: the device's own transmission order
satisfies **every** "must precede" rule the header states — `idSgW` and `idNegW` before
`idHeightW`, each `idNegBeg*`/`idNegEnd*` before the value it signs, `idScaleW` before
`idSWMacr`, `idBlend` before `idBlMacForm`. So **the wire order is a valid write order, and it is
the only one known to be.** `Dump.formula` preserves it incidentally, because a dict keeps
insertion order; `test_the_device_sends_the_ids_in_an_order_that_would_be_legal_to_write_back` is
what makes that a property rather than a coincidence. Whether a write is accepted, and whether it
survives a recall, is the same question the patch points still have open.

**7. How many formulas does a typical preset reference?** Two data points: "the analog" uses
eleven, "fat model d" uses ten. Both were captured from real hardware and both have exactly 25
cells, which is a suspicious enough coincidence to want a third. The answer is already latent in
the library — every cached snapshot with `cells` knows its own formula set — so this is a pass
over the database on the Pi, not an instrument experiment.

---

## 8. What `dump.py` keeps, and what it drops

`decode()` was written without ever having seen this stream. It parses it correctly and it dropped
one thing that matters — which is what this section was written to record, and what the amendment
at the end of it fixes.

**Kept**, and correct: every (id, value) pair, into `Dump.formula`, guarded on the open stream in
the same state machine that handles stream 20. Nothing is lost from the pairs themselves, and the
insertion order of the dict happens to preserve the wire order — including through the snapshot,
since `json` preserves dict order in both directions. Nothing asserted that until now.

**Dropped, until 2026-08-01**: **the formula's identity.** `ccFormSel` fell through to
`dump.ch16_cc[34]` as an ordinary channel-16 CC, because `decode` treated every ch16 CC that is
not a cursor as a plain reading. It was *there*, so nothing was lost from this capture — but it
was stored keyed by CC number, which is exactly the collapse that hid the patch points for the
life of this project. Two formulas in one collection and both `dump.formula` and
`dump.ch16_cc[34]` described only the second, with nothing anywhere saying a first existed.

The shape of the fix was already in the file twice, and is now there a third time. `cells` is
keyed by the `(row, col)` cursor; `macro_lsb` is keyed by the `(prefix, cc)` pair;
**`formulas` is `dict[int, dict[int, int]]` keyed by the selector**, filled from the `ccFormSel`
the device volunteers, with `Dump.formula` left as the single-formula view for the common case.
`ccFormSel` goes on landing in `ch16_cc` as well — unlike `ccRow` and `ccCol`, which repeat once
per patch point and would be noise there, it appears once, it is how every snapshot cached
between the discovery and this change attributes its formula, and v1's decoder keeps it, which
the collector's parity test compares against.

**Also now read out**: `dump.formula_macros(block)` returns `{"X": n, "Y": n, "Z": n}` from ids
27/28/29 — the three ids of §5, by the name of the component each drives, so a caller does not
have to remember that 27 is X. It returns the NUMBERS; `matrix_names.macro_label` is where "0
none, 1..90 = i..vi, m7..m90" lives, and naming is a reading rather than a decode. An id the
block does not carry is absent rather than zero, because 0 already means "no macro".

One other thing to note rather than change: `osmose/core/matrix_view.py` already labels its
formula block "last formula only" and dims it. That caution was right, and it can now say
something better — which formula it is, from `ch16_cc[34]`, and what each value means, from
`matrix_names.formula_value_name()`. Rendering was deliberately left alone here; the table and
the reasoning are what this change is for.

---

## 9. Beyond the macros — the operator, the blend, W's own drive chain

Written 2026-08-06. §5's "the prize" — ids 27/28/29, which macro drives X/Y/Z — was the ONLY
thing `formula_readout()` decoded out of the 79-id block for its whole life until now, and the
face `FormulaFace.qml` was built to show (§3.4 of
`docs/superpowers/specs/2026-08-05-modular-matrix-editor-design.md`, removed 2026-08-11 and in git history: "the operator... four short
rows, one per axis... the primary/secondary blend state") had nothing behind three of its own
lines. This was a DECODE gap, never a wire gap — the RAW block (`dump.formulas[selector]`) has
carried every id the device sent since §2's fix, and every table this section reads through
(`matrix_names.FORMULA_VALUES`) was already generated, off the same header, before this section
existed. What follows is consumption, not a new read.

**What is now decoded, each transcribed straight off HakenMidi.h:1014-1198 (10.52, the same copy
§3's table cites) and named through `matrix_names.FORMULA_VALUES`, which already enumerated every
one of these ids' values densely from zero:**

| id | name | field | the header's own words |
|---:|------|-------|------------------------|
| 38 | `idFormOp` | `operator` | "formula's operator" — `fAdd`/`fWMul`/`fZMul`/`fPairMul`/`fPairAdd` |
| 39 | `idBlend` | `blend` | "blend control for primary/secondary formula values" |
| 40 | `idSgW` | `w_shape` | "W shape generator selection, must precede idHeightW" |
| 41 | `idMultW` | `w_multiplier` | "multiplier for W (order-of-magnitude: m0p001..m1000p0)" |
| 42 | `idHeightW` | `w_contributes` | "height for W" — read as `!= 0`, not as the height itself (see below) |
| 1/2/3 | `idMultX`/`Y`/`Z` | each axis's own `multiplier` | "multiplier for X/Y/Z (order-of-magnitude...)", the same table id 41 uses |

`dump.formula_config(block)` is the codec half — `FORMULA_CONFIG_IDS` maps each field name to its
id, and the function returns raw numbers, ABSENT (not defaulted to 0) for any id the block did not
carry, the identical discipline `formula_macros` already keeps and for the same reason: `fAdd`,
`wSgConstant` and `m0p001` are all 0, so a default of 0 would silently invent a value rather than
say nothing was reported. `patch_points.formula_readout()` is where the numbers become words —
naming stays a reading, one layer up, exactly where §5 already put `macro_label()`.

**The operator's EXPRESSION, not just its name.** The header's own trailing comment on each value
of `idFormOp` (`fAdd = 0, // W+X+Y+Z`, down to `fPairAdd`) is transcribed by hand into
`patch_points.FORMULA_OPERATOR_EXPRESSIONS`, keyed by name and asserted complete against
`matrix_names.FORMULA_VALUES[38]`'s own value set. This is the one further step the generator does
not take — the retired `gen_matrix_names.py`'s `harvest_values()` kept only the enumerator name off a value
line and dropped its trailing comment — so it could not be generated without extending the
generator for a single five-entry table, and hand-transcribing five lines, cited, asserted
complete, is the smaller risk. The face reads `fAdd — W+X+Y+Z`, exactly as spec §3.4 asked.

**`w_contributes` is `idHeightW != 0`, and nothing else.** `idHeightW`'s own range is
`-1.00..1.27` in 0.01 steps with `idNegW` (id 13) supplying the sign — a real HEIGHT needs both,
and neither is decoded here. The one question this readout asks of `idHeightW` is whether the
term contributes at all, which the sign cannot change the answer to (only whether it would read
positive or negative), so leaving `idNegW` out means one less id to get wrong for a question the
sign was never going to answer. "The analog"'s own formula A is the worked example §4 already
gave in prose — `idSgW` names a real shape (`wSgConstant`, "always 1") but `idHeightW` is 0, so
`w_contributes` reads `False` and the face says `W idle wSgConstant x m10p0`: the shape and the
multiplier are both real facts about the block, and the term still contributes nothing, and the
face says all three things rather than only the "so what" of them.

**Each axis's own multiplier joins the macro row it already had.** `axes` (X, Y, Z, whichever the
block carried) now carries `multiplier` beside `axis`/`macro`/`label` — `idMultX`/`Y`/`Z`, named
through the SAME table id 41 uses (the header's own `VOCAB_ALIAS`, already in
`matrix_names.py`: "multiplier for X/order-of-magnitude: m0p001..m1000p0"). Checked against "the
analog"'s own capture: X `m1p0`, Y and Z both `m10p0` — the doc's own §4 prose ("Y runs 0.00 to
0.98, times ten... Z runs 0.00 to 0.50, times ten") read by hand, now read by the panel too.

**What is DELIBERATELY still not decoded, and why each is left out — `dump.FORMULA_CONFIG_IDS`'s
own comment carries the same list, so a reader at the code does not have to cross-reference this
document to find it:**

- **The X/Y/Z range-mapping and transfer-function detail** — `idVBegX`/`idVEndX`/`idHBegX`/
  `idHEndX`/`idTransX` and the same five for Y and Z, plus `idInitX`/`Y`/`Z`. This is what the
  Haken Editor's own formula face shows as "Continuous x 1 x 1" for a Continuous axis — this panel
  now has the "x 1" (the multiplier, above) and not the "Continuous" or the range. Each axis has
  its OWN transfer-function vocabulary (`idTransX` is not `idTransY`/`Z`'s table, though Y and Z
  share one) and its own vertical/horizontal span — a materially bigger decode than the ids above,
  and `idInitX`/`Y`/`Z` additionally share VALUES that mean different things depending on which
  axis they are on (`matrix_names.py`'s own `VOCAB_SUPPRESS` note: `cRelative` and `cReleaseF` are
  both 3, and which is right depends on X/Y vs Z). Named as deliberately deferred rather than
  attempted partially — `TODO.md`'s FORMULAS section carries the open item.
- **`idSWMacr` (67) and `idBlMacForm` (68) named no macro AS OF THIS SECTION — §10, the SAME DAY,
  is where that changed.** §5's own finding no longer stands: their base is MEASURED, not
  unresolved, against real hardware. Left in place here rather than rewritten, because this
  section is itself the record of what M3 shipped before that measurement existed — §10 is the
  amendment, not a silent edit of this one.
- **`idShapeW` (50) stayed undecoded AS OF THIS SECTION, for the reason the (retired) `gen_matrix_names.py`
  refused its vocabulary, and `matrix_names.py` still does**: overloaded by `idSgW` — a delay tap# when `idSgW` is `wDelay`, an sg
  shape otherwise, and the header's own enumerators collide (`wLastTap` and `wPulseEnd` are both
  3). §10 resolves the collision by reading `idSgW`'s own value from the SAME block first, outside
  `matrix_names.py`'s single flat table — the generator's refusal stands, correctly, for exactly
  the reason stated; the context-dependence is read one layer up instead.

**The shape of the change, end to end**: `dump.formula_config()` (the codec) →
`events.FormulaRead.config` (carried alongside `macros`, same "absent not invented" discipline) →
`engine._note_formula()` (decodes the SAME block `formula_macros` already had in hand — no new
read) → `patch_points.formula_readout()` (names it: `operator`, `operator_expression`, `blend`,
`w_contributes`, `w_shape`, `w_multiplier`, and `multiplier` on each `axes` entry) →
`Matrix.formula` (the dict crosses to QML unchanged in shape) → `FormulaFace.qml` (three new rows:
the operator, W's own drive chain, the blend — plus a multiplier on each existing axis row).
`tests/test_formulas.py::test_the_config_ids_read_as_one_answer` is the decode-level check, off
the real capture; `tests/test_formula_read.py` has the readout-level and pixel-level ones,
including one against "the analog"'s own real numbers rather than an invented block.
`render_ui.py --points --select ROW,COL --formula read --formula-detail` opens the fuller face for
a screenshot — `--formula-detail` alone is new; the rest of that command line already existed.

---

## 10. The sign, the shape's other overload, and the macro's own zero-point

Written 2026-08-06, the SAME DAY as §9, as Part A of
`docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md` — the protocol groundwork a writable
formula editor's full field list needs, done before the editor itself (Part B, a separate,
later task). Three ids §9 named as deliberately left out: `idNegW` (13), `idShapeW`'s (50) other
overload, and `idSWMacr` (67) / `idBlMacForm` (68)'s base.

**Methodology, in the order it was actually run**: static analysis first (`ref/derived/Haken
Editor 1052/HE/User Guides/HakenMidi.h`, the ASCII-safe copy — never the original, which is not
UTF-8 and makes `grep` fail silently), then a cross-reference against the 529-preset archive
corpus, then live reads and one small set of read-only queries against the real instrument
(firmware 10.52, over the Pi's own connection, the panel stopped for the session and restarted
after). **No write was needed for any of the three** — every question this section answers turned
out to be answerable read-only, which is stricter than even the safety posture asked for.

### `idNegW` (13) — the sign, and no longer just a shrug

Trivial once looked at directly: the header states it as a plain flag, `"true for -idHeightW"`,
with no nested enum and no ambiguity — the "flag" provenance §3's table already gave it was
correct from the start. What §9 skipped was USING it: `w_contributes` asked only whether
`idHeightW != 0`, and left the actual height unshown because getting the sign wrong would have
silently inverted a number that WAS being shown. Now that the sign is read, `w_height` is the
whole signed value — `idHeightW`'s own magnitude (hundredths, `-1.00..1.27` per the header) times
`-1` when `idNegW` is set. `patch_points._formula_w_height`; `dump.FORMULA_CONFIG_IDS`'s own
comment has the header line citation.

### `idShapeW` (50) — the collision was never in doubt, only which HALF applies

The header's own text says the id is overloaded by `idSgW`: a delay tap# when `idSgW` is `wDelay`
(12), an sg shape otherwise. `matrix_names.py`'s generator refuses this id's vocabulary outright
(§3's `header, partial` mark, and the generator's own `dense_vocabularies` comment) because
BOTH readings share one number space and collide at value 3 (`wLastTap`, a delay-tap BOUND — "4
FDelay taps total" — against `wPulseEnd`, a real sg-shape name). That refusal is correct and
stays; the fix is reading `idShapeW` alongside `idSgW`'s own value in the SAME block, one layer
above the generator's single flat table, in `patch_points._formula_w_shape_accessory`:

- `idSgW == wDelay` (12): `idShapeW` is a tap number, 0..3. `wLastTap` is the header's own BOUND
  on it — the same "not a name" discipline `idHBegX`'s `hMax`/`idInterp`'s `interpDef` already get
  — so this reads as a plain digit, `"tap 2"`, never a word.
- `idSgW` in `wSg1`..`wSg5b` (2..11, the five shape generators and their dualSG doubles): `idShapeW`
  is an sg shape, named 0..12 from the header's own DENSE, uncollided block
  (`HakenMidi.h:1039-1052` — `wRampUp`..`wSampHold`, no gaps, no repeats) plus four more anchors the
  header states explicitly by name past that (`HakenMidi.h:1054-1057`): `wSampHoldA` (13),
  `wSampHoldV` (34), `wSampHoldA_` (35), `wSampHoldV_` (56). The 21 values between each pair of
  anchors are never individually spelled out in the header — only the two ends are — and stay
  digits, the identical "header, partial" discipline `idAncVal`'s own sparse block already gets in
  §3's table. Nothing here computes a letter from the anchors; that would be inventing a name the
  header does not literally give.
- `idSgW` in `wSgConstant`/`wSgGated` (0/1, bracketed `"(idShapeW not used)"` in the header) or
  `wRMS` (13, no stated use): `idShapeW`'s own value, whatever it is, reads as nothing — `""`, the
  same "not applicable" reading as an id the block never carried.

Checked against "the analog"'s own capture: `idSgW` is `wSgConstant` (0), so `idShapeW`'s raw 0
reads as `""` regardless of the number — §3's table row now says so instead of showing a bare
digit that would have looked meaningful and was not.

### `idSWMacr` (67) and `idBlMacForm` (68) — MEASURED against real hardware, zero-based

This is the one the design spec flagged as needing a human at the Haken Editor's own GUI — §7's
experiment 4, "set a formula's W scale to macro **m7** explicitly in the Haken Editor... 7 means
it shares `idXMacr`'s numbering, 6 means it is zero-based." **A different, fully autonomous
experiment settled the same question instead**, and this section is the account of it.

**The method.** §5's own "third path, never tried": `ccMacrUses` (CC 36), *"request list of
formulas using specified macro"*, answered on stream 18 (`s_MacrUses`). Sent, read-only, for macro
numbers 0 through 8 and 90, against "etalophone" (firmware 10.52, real hardware) — a preset whose
own formulas 1 through 22 were ALSO read in full first, so every `idSWMacr`/`idBlMacForm` raw
value in that range was already on hand to compare against. `s_MacrUses`'s own wire shape is
undocumented beyond the one sentence quoted above, and reading it by eye (rather than through
`dump.decode`, which does not parse stream 18's payload at all — nothing here needed it to) is
what this section's own working notes did; the payload turned out to be a flat, `0`-terminated
list of formula numbers, two bytes per `sData` message, padded to an even count exactly the way
`s_ConText`'s own text stream already is.

**The result, formula by formula, every one of them independently a match:**

| macro queried | formulas `ccMacrUses` named | those formulas' own raw `idSWMacr`/`idBlMacForm` |
|---:|---|---|
| 0 | 1, 19 (at least — the reply may have run past this session's own read window) | both 0 |
| 1 | 2 | 1 |
| 2 | 10 | 2 |
| 3 | 9, 11, 15 | 3, 3, 3 (15 via `idBlMacForm`, `idBlend == psMacro`; 9 and 11 via `idSWMacr`) |
| 4 | 7 | 4 |
| 5 | 20, 21, 22 | 5, 5, 5 |
| 6, 7, 8, 90 | none | (no formula in the swept range held these) |

Eight independent macro numbers, zero exceptions, zero offset anywhere between the number
`ccMacrUses` was asked about and the raw value the naming formula's own `idSWMacr`/`idBlMacForm`
held.

**That equality alone does not yet say whether the shared space is `idXMacr`'s own or one lower**
— it says `ccMacrUses`'s own argument and `idSWMacr`/`idBlMacForm`'s raw value agree with EACH
OTHER, which is consistent with either hypothesis if `ccMacrUses` also happened to use a
different, equally self-consistent numbering. **The macro-0 row is what breaks the tie.**
`idXMacr`'s own convention reserves raw 0 for "no macro" — it is not an address, it is the
ABSENCE of one. Formulas 1 and 19 both had `idScaleW == wMacro` — genuinely, actively scaled by
SOME macro — and `idSWMacr == 0`, and `ccMacrUses(0)` named them both as real users. A formula
cannot simultaneously be "scaled by a macro" and "using no macro", so this shared space's raw 0
is a REAL, ADDRESSABLE macro — the first one — which `idXMacr`'s own numbering does not have room
for at 0. **The shared space is therefore ZERO-BASED: raw N here names the SAME macro `idXMacr`'s
raw (N+1) does** — 0..5 are i..vi, 6..89 are m7..m90, and the header's own "0..95" for these two
ids against `idXMacr`'s "0 none, or 1..96" is now a fully consistent pair of ranges rather than an
open question: `idXMacr` spends its 0 on "none" and idSWMacr/idBlMacForm do not need to, so their
usable range starts one earlier and ends one earlier too.

**The decode is one line**: `matrix_names.macro_label(value + 1)` — `patch_points._formula_macro`,
gated on the id that says the macro reading applies at all (`idScaleW` for `idSWMacr`, `idBlend
== psMacro` for `idBlMacForm`) so a raw number the block happens to carry but is not actually IN
USE this way never reaches the panel as a name.

**What this measurement does NOT cover.** `idBlMacForm`'s OTHER meaning — a formula 0..44
reference, when `idBlend` is `psForm` rather than `psMacro` — was never exercised: no formula in
the swept range used it, and it is a genuinely separate question (which zero-point a FORMULA
address counts from, not a macro one) that this session's evidence says nothing about. It stays
undecoded, `""`, exactly as before. The `ccMacrUses(0)` reply may also have run past this
session's own collection window — the raw capture shows exactly two formula numbers with no
trailing terminator byte, where every other multi-formula reply in the table above DID show one —
so "at least 1 and 19" is the honest claim for that one row, not "only 1 and 19"; nothing in the
conclusion depends on the list being complete, only on it being non-empty and independently
corroborated, which it is.

**An archive-corpus cross-reference was tried BEFORE the live reads, and discarded.**
`scripts/archive.py` treats every ch15 CC after a formula selector as the WIRE's own
`s_Form_Poke` id, 1:1, unpacked no further — its own docstring already called this "unverifiable
against this project's captures." Decoding all 529 factory archives that way put `idBlend`
(bound 0..8 on the wire, and by `matrix_names.FORMULA_VALUES[39]`) at values up to 30, hundreds of
times — which a 9-value enum cannot honestly produce, so the archive's own formula-id mapping is
wrong somewhere, possibly the SAME kind of packing `ARCHIVE_CH15` already unpacks for the matrix
configuration bytes but has never been extended to the formula block. `idShapeW`/`idSgW`'s own
values looked plausible by eye in the same corpus pass, which is exactly the trap a wrong table
sets: confident until checked against something independent, and here the independent check
(`idBlend`'s own known range) failed it. Fixing the archive translator's formula-block packing is
separate work, out of scope here; none of the three ids above rest on the corpus, only on the live
reads.

### Testing

`tests/test_formulas.py::test_the_config_ids_read_as_one_answer` — extended with "the analog"'s
own raw values for all five new ids, at the decode layer. `tests/test_formula_read.py` — three new
tests at the readout layer (the signed height, the shape's context-dependent reading including
both anchors and an unnamed middle value, the zero-based macro naming with its own gating) and two
new tests at the pixel layer (every new row rendering at once off a synthetic block, and the new
W SCALE row staying hidden at its default). `FormulaFace.qml`'s own header comment carries the
same account, briefer, at the point a reader of the QML would actually want it.

---

## See also

- `docs/OSMOSE_MIDI_PROTOCOL.md` — the wire protocol, the patch points, and the row/column
  vocabularies used in §4.
- `scripts/gen_matrix_names.py` — the generator, retired 2026-09-29 for
  `scripts/gen_haken_header.py`; `VOCAB_SUPPRESS`, `VOCAB_ALIAS` and the reasons behind
  each entry live in `osmose/wire/matrix_names.py` itself now.
- `tests/test_formulas.py` — every claim in §2, §4, §5, §9 and §10 asserted against the committed
  capture.
- `tests/test_formula_read.py` — the readout and the face, §9's and §10's fields included, at
  both the model and the pixel level.
- `docs/superpowers/specs/2026-08-05-modular-matrix-editor-design.md` §3.4 — the face's own
  design, `FormulaFace.qml` and §9 answer to. REMOVED 2026-08-11 along with the MODULES
  prototype it specified (see CLAUDE.md's own note on the removal); retrievable with
  `git log --diff-filter=D --name-only -- <path>`. `FormulaFace.qml` itself is unaffected —
  only the doc that first specified it is gone.
- `docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md` — Part A is §10's own brief, and
  Part B (a writable formula editor, built on §9's and §10's decode) is the reason it exists.
