# Formula value editor — a full-panel redesign, and englishified names — 2026-08-09

## What was asked, verbatim

> "we need to improve how values are set for formula editing: it should not
> be inline, it should be a panel that takes over the two column panel that
> shows a) what we're setting b) the actual selectable values (eg for axes,
> none, (Knob) 1-6, internal 7-90 (excluding the ones resolving to CC117), a
> knob (eg wHeight from 0-1.27), the actual names of the multiplier choices
> in english, etc. We should prefer englishified names over labels like
> wNone and ps0 and wSgConstant. What even is SgConstant? In some cases the
> values are already good."

Three distinct asks, kept separate throughout this document because they
have different scopes, different costs, and — for one of them — a real
limit on what can honestly be done:

1. **Layout**: inline unfold → a full-panel takeover of the detail area.
2. **Macro fields specifically**: a dedicated picker (none / the six
   physical knobs / the 82 addressable internal macros), not a ±1/±10
   stepper walking a 0–90 range one tap at a time.
3. **Naming**: replace raw protocol codes (`wNone`, `ps0`, `wSgConstant`)
   with plain English **wherever the vendor's own header actually supports
   one** — and say plainly where it does not, rather than inventing.

A fourth, load-bearing sub-ask is embedded in the knob example
(`w_height` "from 0-1.27"): **the one genuinely continuous field gets a
continuous control**, not a stepper.

## 1. What exists today, in screenshots

All captured with the new `--formula-field KEY` flag on `render_ui.py`
(added for this document — see §8), which unfolds a named field's row in
place exactly as a real tap does, without a live instrument.

### 1a. The baseline — SHAPE, nothing open

`python3 scripts/render_ui.py --formulas`

Two columns, eight fields, each row a label and a raw reading — the shape
this document's own two-column layout (2026-08-09, earlier the same day)
already produced. Nothing wrong with the LAYOUT here; the problem starts
the moment a row is tapped.

### 1b. A CHOICE field open — OPERATOR

`python3 scripts/render_ui.py --formula-field operator`

The row unfolds `FormulaChoices.qml` **beneath itself, inline**, pushing
every row below it down the page. The five choice chips read `fAdd`,
`fWMul`, `fZMul`, `fPairMul`, `fPairAdd` — and two rows above, the
identity line ALREADY shows `fAdd — W+X+Y+Z`, i.e. this exact information
already has an English rendering elsewhere on the same screen that the
picker itself does not use.

### 1c. A COUNT field open — W HEIGHT

`python3 scripts/render_ui.py --formula-field w_height`

The row unfolds `FormulaSteps.qml`: four buttons, `−10 −1 +1 +10`. The
field's own range is 0–127, read as `value / 100` — so `0.42` is raw 42,
and the header's own comment (`docs/EAGANMATRIX_FORMULAS.md`, quoting
`HakenMidi.h:1061`) gives the real range as **−1.00 to 1.27** once
`idNegW` signs it. Reaching either end from the middle by ±1 is up to 127
taps; even ±10 is 13.

### 1d. A MACRO field open — X MACRO

`python3 scripts/render_ui.py --formulas-page axes --formula-field x_macro`

The worst case. `x_macro`/`y_macro`/`z_macro`/`w_scale_macro`/
`blend_macro` are ALL `"count"` kind fields today, stepped through the
IDENTICAL `−10/−1/+1/+10` control a plain number uses — reaching macro 46
from "none" needs five taps of `+10` and six of `+1`, or 46 taps of `+1`.
There is no shortcut, no jump-to, no picker. This is the field kind the
owner's own example ("none, (Knob) 1-6, internal 7-90") describes a real
replacement for.

### 1e. A CHOICE field's raw codes — X MULTIPLIER

`python3 scripts/render_ui.py --formulas-page axes --formula-field x_multiplier`

Eight chips: `m0p001 m0p01 m0p1 m1p0 m10p0 m100p0 m1000p0 mavail`. Every
one of these has an EXACT, sourced meaning (§3) that the raw code does not
convey to a reader who has not memorised the vendor's own shorthand.

### 1f. Precedent 1 — the grid already solved the layout question

`python3 scripts/render_ui.py --points --pick`

**This is the strongest argument for §4's layout, because it is not a
proposal — it already ships.** Tapping a matrix cell does not unfold
anything inline: `MatrixPage`'s own header and `MatrixEditor`'s navigator
COLLAPSE (height and all), and the grid's own rectangle is replaced,
edge to edge, by a scrolling swatch picker — CLEAR, the six axis values,
nine constants, twelve fractions, then 44 formula letters. One occupant,
the whole rectangle, chosen over inline unfold for the identical reason
this document argues for FORMULAS: "the palette IS the grid's rectangle,"
per `Matrix.select()`'s own comment.

### 1g. Precedent 2 — the continuous-value control already exists

`python3 scripts/render_ui.py --page fx`

Seven `KnobDial`s on one page. Vertical relative drag (never a circular
gesture — `RelativeDrag.qml`'s own reason, "circular gestures on glass are
imprecise"), a filled arc for magnitude, a wedge for the exact reading.
This is the CONTROL, not a design to invent — §6 asks only how to wire
one field (`w_height`) into it outside the ordinary YAML-driven page
system formula fields do not belong to.

## 2. What "inline" actually costs, measured

`FormulaChoices.qml`/`FormulaSteps.qml` (factored out 2026-08-07, §5 of
this doc's own predecessor design) are clean, reusable, well-tested
components — nothing here is a complaint about their CODE. The complaint
is the INTERACTION: unfolding beneath a row

- pushes every later row down the page, so a reader who opens the fourth
  of eight rows can no longer see the eighth at all without scrolling past
  the now-taller fourth;
- gives a choice grid only the ROW's own width to lay out in (428px per
  column since the two-column pass, `fieldsColumn.columnWidth`) — plenty
  for eight `m0p001`-style chips, not enough for anything wider;
- gives a macro field NO room at all beyond four step buttons, because a
  "count" field's only interaction IS the stepper — there is nowhere
  inline to put 90 addressable values even if the layout budget allowed
  it.

None of this is a bug in the two-column pass — it is the two-column
pass's own layout doing exactly what it was asked to do, applied to an
interaction (inline unfold) that was never asked to hold what a macro
field or a continuous 0–1.27 range actually needs.

## 3. The naming table — sourced, not invented

**The rule, stated once and applied throughout**: an englautomatichified name
ships only where `HakenMidi.h` (or a project document quoting it) actually
glosses the value. Where the header gives a bare enumerator and nothing
else — checked, not assumed — the raw code STAYS, because a wrong word is
worse than an honest one (`FORMULA_VALUES`'s own comment,
`osmose/wire/matrix_names.py:256-259`).

### 3a. `idFormOp` (operator) — fully sourced, and ALREADY RENDERED elsewhere

| code | header's own gloss | proposed label |
|---|---|---|
| `fAdd` | `W+X+Y+Z` | **W + X + Y + Z** |
| `fWMul` | `W*(X+Y+Z)` | **W × (X + Y + Z)** |
| `fZMul` | `(W+X+Y)*Z` | **(W + X + Y) × Z** |
| `fPairMul` | `(W+X)*(Y+Z)` | **(W + X) × (Y + Z)** |
| `fPairAdd` | `(W*X)+(Y*Z)` | **(W × X) + (Y × Z)** |

Every one of these labels is the EXACT text the identity line already
shows (`E · fAdd — W+X+Y+Z`, §1b) — this is not a new translation, it is
reusing one this file already computed and simply not passing to the
picker. `patch_points.FORMULA_OPERATOR_EXPRESSIONS` is the existing table;
`_formula_field_choices` just needs to read labels from it for this one
field instead of from `matrix_names.FORMULA_VALUES`.

### 3b. Multipliers (`idMultW`/`X`/`Y`/`Z`) — fully sourced

| code | header's own gloss | proposed label |
|---|---|---|
| `m0p001` | "multiply by 0.001" | **× 0.001** |
| `m0p01` | "multiply by 0.01" | **× 0.01** |
| `m0p1` | "multiply by 0.1" | **× 0.1** |
| `m1p0` | "multiply by 1.0" | **× 1** |
| `m10p0` | "multiply by 10.0" | **× 10** |
| `m100p0` | "multiply by 100.0" | **× 100** |
| `m1000p0` | "multiply by 1000.0" | **× 1000** |
| `mavail` | "multiplier available (last one in 3-bit field)" | **× 1 (spare)** |

`mavail` is the one surprise in this table: it is not a magnitude at all —
`#define FormMults .001,.01,.1,1,10,100,1000,1` (`HakenMidi.h:1071`) gives
it the SAME multiplier as `m1p0` (1), described as a leftover slot in a
3-bit encoding (0–7) with only seven real magnitudes to fill it.
"× 1 (spare)" states that plainly rather than implying an eighth distinct
magnitude that does not exist.

### 3c. `idSgW` (W shape generator) — fully sourced, including "what even is SgConstant"

| code | header's own gloss | proposed label |
|---|---|---|
| `wSgConstant` | "always 1" | **Constant (fixed at 1)** |
| `wSgGated` | "1 if finger down" | **Gate (on while pressed)** |
| `wSg1`…`wSg5` | "Shape Generator 1"…"5" | **Shape Generator 1**…**5** |
| `wSg1b`…`wSg5b` | "SG 1b (for dualSG)"…"5b" | **Shape Generator 1b**…**5b** |
| `wDelay` | "FDelay tap" | **Delay tap** |
| `wRMS` | "RMS value of matrix row (moving window 8 ms)" | **Row level (RMS, 8ms)** |

**"What even is SgConstant"**, answered directly: it means W is not
generated by anything at all — it is pinned at the constant value 1,
which then only does something once `idMultW`/`idHeightW` scale and sign
it. "Constant (fixed at 1)" says that in four words instead of the
mnemonic. The header never calls a shape generator an LFO or an envelope
anywhere in `HakenMidi.h` (confirmed by direct read, not assumed) — the
closest vendor prose is a PRESET DESCRIPTION file,
`ref/Haken Editor 1052/HE/Firmware/Descriptions/Arpeggiator 4 Step.txt`:
*"Shape generators that successively trigger each other in a circle"* —
useful colour for documentation, not a definition, and not proposed as UI
copy.

### 3d. `idScaleW` (W scale) — fully sourced

| code | header's own gloss | proposed label |
|---|---|---|
| `wNone` | "no scaler (1.0)" | **None (× 1)** |
| `wMacro` | "scale with macro...result=0..1 (i..vi) or -1..1 (m7..m90)" | **Macro (0 to 1)** |
| `wMacro127` | "scale with macro...result=0..127...or -127..127" | **Macro (0 to 127)** |
| `wDivFings` | "1 / fingersDown" | **1 ÷ fingers held** |
| `wVoiceNum` | "scale by current voice number (1..n)" | **Voice number** |
| `wIfVoice1` | "1 if voice 1, else 0" | **First voice only** |
| `wDivPoly` | "1 / thisDSPpoly" | **1 ÷ polyphony** |

### 3e. `idShapeW`'s SG-shape half (`w_shape_accessory`, in a shape-generator context) — fully sourced

| code | header's own gloss | proposed label |
|---|---|---|
| `wRampUp` | "ramp 0..1" | **Ramp up** |
| `wRampDn` | "ramp 1..0" | **Ramp down** |
| `wPulse` | "pulse (1 on, 0 off)" | **Pulse** |
| `wPulseEnd` | "pulse at end" | **Pulse (at end)** |
| `wTriangle` | "triangle (0..1..0)" | **Triangle** |
| `wHann` | "Hann (raised cosine)" | **Smooth curve (Hann)** |
| `wGentleUp` | "S with gentle start" (up) | **Gentle rise** |
| `wSteepUp` | "S with steep start" (up) | **Steep rise** |
| `wGentleDn` | "S with gentle start" (down) | **Gentle fall** |
| `wSteepDn` | "S with steep start" (down) | **Steep fall** |
| `wSquare` | "square (1 then -1)" | **Square** |
| `wSine` | "sine (-1..1)" | **Sine** |
| `wSampHold`/`A`/`V`/`A'`/`V'` | "sample & hold [row / formula A / V / A′ / V′]" | **Sample & hold (row)** / **…(formula A)** / etc. |

### 3f. `idNegW` (W sign) — ALREADY GOOD, unchanged

`positive`/`negative` (`_W_SIGN_NAMES`, hand-named since the header gives
this bare boolean no vocabulary at all) is exactly what "in some cases the
values are already good" describes. No change proposed.

### 3g. `idBlend` — THE HONEST LIMIT: cannot be englishified from the header

**Checked directly against `HakenMidi.h:1188-1190`: the id's nine values
(`ps0, ps1, psForm, psMacro, psCh1Note, psDuplex, psSus, psSos, psSos2`)
carry NO individual gloss whatsoever** — only a parenthetical note that
`psForm`/`psMacro` "use value of idBlMacForm." This project's own code
already derives ONE further fact from that: `blend_macro`'s own gating
(`formula_fields`, §5.4/§5.5 of the parent formula-editor design) shows
`psMacro` means "blend is driven by a macro" and `psForm` means "blend is
driven by another formula's own value" — sourced from the GATING, not
from a gloss beside the enumerator.

| code | sourced meaning | proposed label |
|---|---|---|
| `psMacro` | drives blend_macro's own gate | **Macro-driven** |
| `psForm` | drives (an untested) formula reference | **Formula-driven** |
| `ps0`, `ps1`, `psCh1Note`, `psDuplex`, `psSus`, `psSos`, `psSos2` | **nothing — the header names them and stops** | **left as-is, verbatim** |

**This is a deliberate, stated gap, not an oversight.** Inventing "Sostenuto"
for `psSos` because it resembles a piano-pedal abbreviation would be a
guess wearing the authority of a vendor term — exactly the failure mode
`eq_freq`'s own invented log taper already cost this project once
(CLAUDE.md's own trap, "A UNIT THIS PROJECT CANNOT SOURCE IS WORSE THAN NO
UNIT"). If a future session finds these seven documented anywhere else in
Haken's own material, this table gets the other seven rows; until then,
the honest and complete UI is six labelled, three untranslatable.

### 3h. Where the labels live

A new table, e.g. `matrix_names.FORMULA_VALUE_ENGLISH: dict[int, dict[int,
str]]`, keyed exactly like `FORMULA_VALUES` (id → value → label), holding
ONLY the rows §3a–3e/3f cover — never a fabricated entry for §3g's seven.
`_formula_field_choices` prefers this table's label when the id/value pair
exists in it and falls back to `FORMULA_VALUES`' own raw code otherwise —
so `idBlend`'s seven untranslatable values keep reading exactly as they do
today, and nothing about the fallback needs a special case per id.

## 4. The panel — layout

**Replaces the two-column FIELD LIST with the field's own editor, full
width, when a field is tapped** — not a modal, not a second window: the
SAME "the palette IS the rectangle" swap §1f already proves out on the
grid, applied to `fieldsColumn`'s own 866px rather than the whole matrix
window.

```
┌─ SHAPE ──────────────────────────────────────────────────────────┐
│ OPERATOR                                                    fAdd │   <- tap this row
│ W SHAPE                                                    wSg1  │
│ ...                                                               │
└────────────────────────────────────────────────────────────────┘
                              tap OPERATOR
                                    │
                                    ▼
┌─ OPERATOR ────────────────────────────────────────  ×  BACK ────┐
│  W + X + Y + Z          ← current, ringed in the formula's hue   │
│                                                                   │
│  [ W + X + Y + Z ]  [ W × (X+Y+Z) ]  [ (W+X+Y) × Z ]              │
│  [ (W+X) × (Y+Z) ]  [ (W×X) + (Y×Z) ]                             │
│                                                                   │
└────────────────────────────────────────────────────────────────┘
```

- **(a) "what we're setting"**: a header band naming the field
  (`OPERATOR`) and its CURRENT reading, ringed in the formula's own hue —
  the identical "known value, coloured" idiom `formulaFieldRow` already
  uses, just given a whole band instead of half a row.
- **(b) "the actual selectable values"**: the rest of the panel, one of
  three shapes by field kind (§5/§6/§7).
- A single **BACK** control (not a second CANCEL — this project's own
  2026-08-09 lesson from the matrix window's × applies here too: ONE way
  out, not two competing ones) returns to the field list with nothing
  committed; tapping a value commits AND returns, the same "commit closes
  on the way out" rule `setValue` already keeps on the grid.

**Budget**: `fieldsColumn`'s own 866px × ~300px (`matrix_view.COLUMN_
HEIGHT`'s current allowance) is the whole panel — no narrower than today,
since it is REPLACING the two columns rather than sharing space with
them. A choice grid at, say, 210px chips (866 − margins) / 4 comfortably
clears the 122px `FormulaChoices` already uses per chip today, so nothing
here is tighter than the current inline chips — only wider, because it
owns the whole row instead of half of one.

## 5. Choice fields — the same chip grid, at full width, englishified

Mechanically `FormulaChoices.qml` unchanged — same chip `Rectangle`, same
`TapHandler`, same "current" ring — laid out across the FULL 866px instead
of one 428px column, with `label` sourced through §3h's table. Genuinely
the smallest change in this document: no new component, no new
interaction, just more room and a better label.

## 6. Macro fields — a dedicated picker, three tiers

`x_macro`/`y_macro`/`z_macro`/`w_scale_macro`/`blend_macro` stop being
`"count"` kind fields stepped ±1/±10 and become their own `"macro"` kind,
opening a purpose-built picker:

```
┌─ X MACRO ─────────────────────────────────────────  ×  BACK ────┐
│  none                                                             │
│                                                                   │
│  [ NONE ]                                                         │
│                                                                   │
│  KNOB                                                             │
│  [ 1 ][ 2 ][ 3 ][ 4 ][ 5 ][ 6 ]                                   │
│                                                                   │
│  INTERNAL  (7–90, scrollable)                                     │
│  [ 7 ][ 8 ][ 9 ][10 ][11 ][12 ][13 ][14 ]                         │
│  [15 ][16 ][...                                    45 ][  ...  ] │
│  ...45 skipped, 46 excluded (CC117)...                            │
│  [47 ][...                                    87 ][  ...  ] [89] │
│  ...88 excluded (CC117)... [90]                                   │
└────────────────────────────────────────────────────────────────┘
```

- **NONE** — value 0, one swatch, the field's own rest state.
- **KNOB 1–6** — values 1–6, the six physical front-panel macros
  (`osmose/wire/haken.py`'s `CC.I`…`CC.VI`, plain ch1 CC 12–17 —
  established fact, not new for this document). Six swatches, always
  fully visible, no scrolling: this is the row a player reaches for
  first, and it should cost one tap, not a scroll-then-tap.
- **INTERNAL 7–90** — a scrolling grid of the 84 extended macros, **WITH
  46 AND 88 REMOVED FROM THE GRID ENTIRELY**, not merely disabled or
  greyed. §6a is the exact reasoning.

Zero-based fields (`w_scale_macro`/`blend_macro`) keep their own existing
`+1` translation at the write boundary (`Matrix.stepFormulaField`'s
successor write call) — the PICKER always shows and reasons in the SAME
1-based numbering `macro_label`/the grid's KNOB/INTERNAL split already
use; only the poke's own raw value differs, exactly as today.

### 6a. Why 46 and 88 are excluded outright, not merely marked

**Sourced, not a guess**: `haken.py`'s `macro_address(n)` resolves macro
46 and macro 88's own CC pair MSB to literal **CC 117** (`102 + (46-31) =
117` for the lower bank, `102 + (88-73) = 117` for the upper) — and CC 117
on channel 1 is the DSP ping: *"the Osmose silently disables `haken local
control`"* (CLAUDE.md's own trap, restated at `haken.py:196-217` and
`docs/WHAT_IS_ADJUSTABLE.md`'s own §5, "`haken.set_macro(46)` and
`set_macro(88)` each emit ch1 CC 117"). Assigning a formula axis to macro
46 or 88 is itself a harmless stream-19 poke — the DANGER is downstream:
the moment anything (an external MIDI controller, the surface's own macro
rail, a future extended-macro editor) tries to WRITE that macro's live
value the ordinary way, it emits CC117 and the instrument silently stops
listening to local control. A picker that OFFERS 46/88 as valid choices
invites a player into a trap this codebase has spent real effort keeping
its OWN code away from (`router.py`'s outbound refusal,
`probe_macro_lsb.py`'s own call-site enforcement) — removing them from
the grid is the same protection extended to a human's own tap, not merely
to code paths.

## 7. The one continuous field — `w_height`, a real knob

`w_height` is 0–127 raw, `idNegW`-signed to **−1.00 to 1.27** (the
header's own range, `HakenMidi.h:1061`) — the ONLY field on either page
that is a genuine continuous magnitude rather than a small enumerated set
or an address into 90 macros. `KnobDial.qml` (§1g) already exists exactly
for this shape of control; the panel embeds one, unchanged in its own
drawing, wired to:

- `value`/`lo`/`hi` from the field's own `formula_fields()` entry (no new
  decode — the range is already known).
- a relative-vertical-drag write path via the SAME `RelativeDrag`
  mechanism the FX/EQ dials already use, ending in
  `Matrix.stepFormulaField("w_height", delta)` calls exactly as the
  existing ±1/±10 steppers do today — **the WRITE PATH IS UNCHANGED**,
  only the gesture that produces the delta changes, from four discrete
  buttons to a continuous drag quantised to the field's own integer
  steps.
- the reading shown as `value / 100` with two decimals, exactly as
  `_formula_field_reading` already formats it (`f"{value/100:.2f}"`) —
  no new formatting logic, just a new gesture producing the same numbers.

**Considered and set aside**: promoting `w_scale_macro`/`blend_macro`
into a similar drag-based control for their own 0–95 range was rejected —
those are MACRO fields (§6), and a continuous drag across 95 macro
addresses answers the wrong question (a macro number is an ADDRESS, not a
magnitude; dragging through it implies a smooth relationship between
adjacent macros that does not exist).

## 8. `render_ui.py`'s own new flag

`--formula-field KEY` (added alongside this document, `scripts/
render_ui.py`) sets `FormulasView`'s own `editingKey` directly — the
identical property a real tap sets — so the CURRENT inline state of any
field can be rendered without a live instrument, exactly as `--formulas-
page` already does for which of the three pages is showing. Used for
every "before" screenshot in §1; will keep working unchanged once this
redesign ships, since `editingKey` is not proposed to change meaning,
only what opening it DRAWS.

## 9. Explicitly out of scope for this document

- **Implementing any of the above.** This is the design; nothing here has
  been built. `FormulaChoices.qml`/`FormulaSteps.qml`/`formula_fields()`/
  `matrix_names.py` are all UNCHANGED as of this document.
- **§3g's seven untranslatable `idBlend` values getting real names.** Only
  a future vendor source (not invention) closes this gap — see §3g.
  Also — while `idBlend`'s enumerators are what this document happened to
  need, the SAME "no sourced gloss" gap likely exists for other ids this
  document did not audit; §3g's discipline (leave it coded, say so) is the
  template for any of those, not a one-time exception.
- **A drag-based editor for anything other than `w_height`.** Every other
  field is either a small enumerated choice (§5) or a macro address (§6);
  neither is a magnitude, so neither gets a knob.
- **Changing the WRITE path.** `Matrix.writeFormulaField`/`stepFormulaField`
  and the engine's own refusal rules (held-block match, `Driver.silent`,
  the CC117 outbound block) are all unchanged — this document is about
  what a player SEES and TAPS, never about a new way to reach the wire.
- **Reworking `idBlend`'s OWN gating logic** (`w_scale_macro`/`blend_macro`
  appearing only under specific parent values) — untouched; the macro
  picker in §6 is what those two fields open into once gated in, exactly
  as today.

## 10. Open questions for the owner

1. **§3g's seven unglossed `idBlend` values** — leave coded (this
   document's default), or would a labelled "unknown — see the header"
   caption read better than the bare code alone?
2. **The macro picker's INTERNAL tier (§6)** — 82 swatches (7–90, minus
   46/88) is a lot to scroll for a value nobody has ever been observed to
   pick (`docs/WHAT_IS_ADJUSTABLE.md`'s own library survey: 11 of 609
   presets touch an extended macro at all). Worth a search box / jump-to
   for macro number, or is "scroll to find it" acceptable given how rarely
   this tier is used at all?
3. **Should the englishified label or the raw code lead** on a committed
   chip afterward (the field row's own "reading" text, back on the field
   list) — "W + X + Y + Z" alone, or "W + X + Y + Z (fAdd)" for a reader
   who already knows the vendor's own shorthand and wants to cross-
   reference `docs/EAGANMATRIX_FORMULAS.md`?

## AMENDMENT — BUILT, 2026-08-09 (same day, branch `formula-editor-redesign`)

Everything §3–§7 designed is implemented; §9's "nothing here has been
built" no longer holds. What landed, and where the build deviated from the
text above — stated plainly rather than silently:

1. **§3h's table lives in `patch_points.py`, not `matrix_names.py`** —
   `patch_points.FORMULA_VALUE_ENGLISH`, keyed exactly as §3h asks (id →
   value → label). The design's suggested home is a GENERATED file
   ("Do not edit by hand; re-run the generator"), the generator's
   `harvest_values()` drops precisely the glosses these labels transcribe,
   and the codebase's own precedent for hand-transcribed header glosses is
   already `patch_points.py` (`FORMULA_OPERATOR_EXPRESSIONS`'s own
   comment). Drift-guarded both ways: module-level asserts against
   `matrix_names.FORMULA_VALUES` plus suite tests
   (`test_every_englishified_pair_traces_to_the_header_s_own_vocabulary`
   and neighbours, `tests/test_formula_editor.py`). §3a's operator labels
   are DERIVED from `FORMULA_OPERATOR_EXPRESSIONS`
   (`_pretty_expression`), never restated; §3e's sg-shape half is
   `_SG_SHAPE_ENGLISH` beside `_SG_SHAPE_NAMES` (id 50's vocabulary is
   not in `FORMULA_VALUES` either); §3g ships exactly the two sourced
   values and the other seven read verbatim through the ordinary
   fallback, as designed.

2. **§5 needed one change this document did not predict:
   `FormulaChoices`' fixed 118px chip.** At the full 866px the grid grew
   more columns but the CHIP stayed 118px, eliding every operator
   expression — the §4 budget ("(866 − margins) / 4") is now the
   component's own arithmetic: ~4 columns of ~213px, chips FLEXED to fill
   the row. Verified by render, not just by test.

3. **§4/§6/§7 as specified**, with the mechanics: the takeover is an
   always-instantiated, visibility-gated panel over the rows area
   (`formulaEditorPanel`/`Head`/`Reading`/`Back`, WELL_KNOWN — the probe
   registry's exactly-once walk runs against a resting tree) whose
   KIND-specific body is a `Loader` (`formulaMacroSwatch`/
   `formulaHeightKnob`, REPEATED + UNREACHABLE). `"macro"` and `"knob"`
   are new `FormulaField` kinds; `writeFormulaField` validates a macro
   pick by ordinary choice membership — `_macro_choices` never offers
   46/88 (`CC117_MACROS`), so §6a's exclusion is enforced with no second
   list to drift — and translates the zero-based ids
   (`ZERO_BASED_MACRO_KEYS`) at that one boundary. `stepFormulaField`
   accepts `count`/`knob` and refuses `macro`: the picker is a macro
   field's only door now. The knob's `moved(v)` emits
   `stepFormulaField(key, v − entry.value)` — each poke lands the model
   exactly on the dial's own value, correct whether or not the block has
   echoed the previous poke back.

4. **§7's open reading question — signed or magnitude — resolved to
   MAGNITUDE**: the dial reads `value / 100` unsigned exactly as
   `_formula_field_reading` always has; the sign stays W SIGN's own
   separate field, so one control never reads two ids.

5. **§8 held**: `--formula-field` works unchanged (its help text and
   comments now describe the takeover it draws); `editingKey` kept its
   name and meaning.

6. **`qmldir` needed the new component registered** — `FormulaMacroPicker
   is not a type` at MatrixWindow load, silently absent from a load-only
   check, was the first failure mode the build hit (the "loading QML is
   not evaluating it" trap, one door further in).

§10's three open questions remain open — the build takes this document's
own defaults (raw codes for §3g's seven; scroll-to-find on INTERNAL, no
search box; the englishified label leading alone on a committed row).

## See also

- `docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md` — the
  standalone editor's own original design; this document is a redesign of
  its §5.3/one-page-editor interaction only, not a replacement for its
  read/write-path decisions (§5.5/§5.6), which stand unchanged.
- `docs/superpowers/specs/archive/2026-08-07-matrix-window-declutter-design.md`
  §9 — the two-column pass this redesign builds its panel budget on top
  of.
- `docs/EAGANMATRIX_FORMULAS.md` — the primary protocol reference; every
  header quote in §3 traces back to the same `HakenMidi.h` this document
  cites directly.
- `docs/WHAT_IS_ADJUSTABLE.md` §5 — the extended-macro library survey and
  the CC117/macro-46/88 collision, cited in full in §6a.
- `CLAUDE.md`'s "A UNIT THIS PROJECT CANNOT SOURCE IS WORSE THAN NO UNIT"
  trap — the standing rule §3g applies.
