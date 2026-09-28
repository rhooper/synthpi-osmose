# The EaganMatrix, described as a modular synthesizer

**Purpose**: build an intuitive mental model of what the EaganMatrix *is* and
*can do*, using familiar analog/digital synth vocabulary — patch cords, VCAs,
mixers, mults, gates, function generators — so a better UI than the Haken
Editor's spreadsheet can be designed. Comparisons are aids, not a target
paradigm: §9 lists exactly where every analogy breaks, and those breaks are
the design opportunities.

**Provenance legend** — this repo cares about evidence, so every claim is
marked:

| mark | meaning |
|---|---|
| `[V]` | vendor documentation (EaganMatrix User Guide, hakenaudio.com) — much of it Continuum-era; engine identical on Osmose, surface interpretation differs |
| `[M]` | measured/decoded in this repo (wire captures, 529-preset corpus, Haken Editor Max source, firmware 10.52) |
| `[?]` | inferred or unverified — flagged inline |

**Terminology & symbology** (▲, F, S, pins, rails, blend, …) live in the
data dictionary: `docs/terminology.yaml` → generated `docs/TERMINOLOGY.md` /
`docs/terminology.html` — the definitions there are authoritative everywhere,
including this file. Sources: `docs/VENDOR_DOCUMENTATION.md`,
`docs/EAGANMATRIX_FORMULAS.md`, `docs/WHAT_IS_ADJUSTABLE.md`,
`docs/KNOB_UNITS.md`, `docs/HAKEN_EDITOR_EVIDENCE.md`,
`docs/HAKEN_ARCHIVE_CORPUS.md`; EaganMatrix User Guide (2013 + 2022-10-23
revisions); hakenaudio.com sound-engine pages; SOS Osmose review.

---

## 1. The one-paragraph model

- The EaganMatrix is **a complete modular synthesizer per finger**, plus one
  shared master effects chain.
- Think: an EMS VCS3/Synthi **pin matrix** — but every pin is simultaneously a
  **patch cord, an attenuverter, and a VCA** whose control voltage can be an
  arbitrarily complex touch-derived function (a "formula").
- There is **no distinction between audio and CV**. Every signal can patch to
  every input. Every column is a summing mixer bus. Every row is a buffered
  mult.
- The "modules" (5 osc/filter slots, 3 bank slots, 5 shape generators) are
  **slot-loaded**: the rack's contents are part of the preset, not the wall.
- Polyphony: the Osmose runs **up to 24 notes (often 12 stereo voices)** of
  this, each voice its own copy of the entire rack and matrix `[V]` (SOS);
  the master section is global.

## 2. Top-level signal flow

![Top-level signal flow — per-voice patchbay, global master, uniform feedback](images/eaganmatrix/01-top-level-flow.png)

- Voice sums land on **SL/SR** (processed bus) and/or **L/R** (dry bus) `[V]`.
- The master's post-FX submix is tapped back into every voice's matrix as the
  **Sub L / Sub R** rows — a global feedback return `[V]`.
- Everything a destination computes becomes the row value **on the next sample
  interval** `[V]` (single statement, older guide; block size unverified `[?]`)
  — so *any* loop is legal and every loop costs one sample of delay. See §9.

## 3. The matrix: patchbay, mixer, and mod matrix at once

### 3.1 What a crosspoint (cell) is

![One crosspoint — cord + attenuverter + VCA into a summing bus with a bus VCA](images/eaganmatrix/02-crosspoint-anatomy.png)

- `column_value = (clip(f₁·row₁ + f₂·row₂) + f₃·row₃ + …) × f₅` `[V]` —
  cells marked **Via Limiter** sum first and hard-clip to ±0.25; the rest sum
  after; the whole column is then multiplied by the **Direct ×** row's value.
- Analog reading of one cell: `source → attenuverter → VCA → mixer bus input`,
  where the VCA's CV is the cell's value (constant or formula).
- Cell contents `[M]` (wire values 0–60):

| cell holds | wire value | analog equivalent |
|---|---|---|
| (empty) | 0 | no cord |
| formula A–V, A′–V′ | 1–44 | cord through a VCA driven by that formula (a full mod source: envelope × keytrack × pressure …) |
| W X Y Z | 45–48 | cord through a VCA driven directly by gate / pitch CV / Y CV / pressure CV |
| fractional constant | 49 (+DecHi/Lo) | fixed attenuator, 4-digit precision, per-cell decimal multiplier ×.001…×1000 `[V]` |
| constants 1–9 | 50–58 | fixed-gain cord (up to ×9 — deliberate overdrive into the limiter/saturator) |
| squared / cubed | 59/60 | waveshaper **on the cord itself** (x², x³) |
| mute bit | +64 rx-only `[M]` | the cord's on/off switch — patch stays, signal stops (write via matOp 121–123, never the bit) |

- Corpus reality check `[M]`: 26,028 points across 529 factory presets;
  median **49 cords per preset** (min 0, max 85). A "patch" here is a ~50-cord
  modular patch.

### 3.2 Rows = sources (the left edge of the patchbay)

All rows fan out to any number of columns with no loading — **every row is a
buffered mult**.

| row | count in corpus `[M]` | what it is | analog equivalent |
|---|---|---|---|
| Direct 1 | 10,750 (41%!) | no source; the cell's own value feeds the column | **the +V CV rail**: offsets, envelope amounts, knob-to-parameter "cords". Most of every patch is this. |
| Direct 2 | 2,118 | second direct rail `[V] shows two Direct+` | second CV rail (lets two direct values hit one column) |
| NegDirect (Direct −) | 781 | subtracts its value from the column | inverting CV rail / attenuverter's negative half |
| Multiply (Direct ×) | 4,475 | multiplies the **whole column** post-sum | **VCA on the mixer bus output** — the master "amount" of a column. `Multiply→SL/SR` in 380 presets = the final VCA before the outs |
| Noise | 663 | white noise `[V]` | noise source (audio *and* random CV — same row) |
| OscFil 1–5 | 1,132 / 923 / 816 / 821 / 832 | each slot's output | module outputs on the patchbay — incl. straight back into themselves/others (FM, filter FDN feedback) |
| Bank A/B/C | 1,091 / 495 / 199 | bank outputs | ditto for the big modules |
| Audio In L/R | 337 / 294 | external audio input `[V]`; `ccAudIn` level `[M]` | external in (like the 2600's mic/pre) — 17 factory presets use it even on Osmose `[M?]` (no exposed jack — open question) |
| Sub L/R | 160 / 141 | post-master-FX submix return `[V]` | **aux return normalled back into every channel** — global feedback path (like the 2600's spring reverb return, but post-everything) |

### 3.3 Columns = destinations (the top edge)

Columns are **dynamic**: which ones exist depends on what module occupies each
slot `[V]`. 61 column slots max `[M]`; col 11 is a separator, never used `[M]`.

| column group | inputs | analog equivalent |
|---|---|---|
| Osc slot (per slot: cols 3n+12…) `[M?]` spacing | ▲ (phase-mod audio in, 0..1 = 0..2π), F (freq, kHz), S (spectral balance) | ▲ = **linear FM / phase-mod input** (DX-operator-style); F = **1V/oct-equivalent pitch CV in**; S = **timbre/wavefolder CV** |
| Filter slot | ▲ (audio in), F (cutoff kHz), BT (bandwidth) | audio in, cutoff CV, resonance CV (BT smaller = more resonant `[V]`) |
| Bank (e.g. BiqBank) | ▲, F, sF/qF spread, B, sB/qB, R even/odd, C focus, sA, 1F–3F/1B–3B/1A–3A peaks | resonator-bank excite in + a dozen macro-CV inputs (spread = "structure", peaks = formant knobs) |
| Shape generators | SgF1–5 (rate), SgT1–5 (trigger) `[M]` cols 51–54+ | **LFO rate CV in + external trigger/gate in** — both patchable |
| Master | SL, SR (FX send), L, R (dry), Cnv1 I/M, Recirc ×2 (assignable), Cnv2 I/M, Out M | stereo FX send, dry bus, and **CV inputs on the effects** (send knob, reverb time, wet/dry all patchable) |

- Most-used cords in the factory corpus `[M]`: `Direct1→SgT1` (489 presets),
  `Direct1→SgF1` (488), `Direct1→OscFilF1` (422), `Multiply→SL/SR` (380 each).
  Translation: *set an LFO rate, arm its trigger, tune an oscillator, put a
  VCA on the output* — the analog synth's default wiring, drawn cord by cord.

### 3.4 Summing, mults, and gain staging

- Every column = **unity summing mixer bus** (implicit; there is no separate
  mixer module).
- Via Limiter flag = a **soft-clip insert on the bus** (±0.25 clip) `[V]` —
  used deliberately for saturation.
- Constants >1 into Master SL/SR = **driving the input of the saturator** `[V]`
  — the "overdrive the mixer" trick, sanctioned.
- Direct × row = one **bus-output VCA per column**.
- Formula flag `idAncLimit` `[M]` = engage the column limiter from the formula
  side.

## 4. The modules

### 4.1 The five osc/filter slots — a 5-bay module rack

One slot type space, 20 types `[M]` (editor's own list, firmware 10.52). The
same bay accepts an oscillator, a filter, or a utility — like a 5-slot
Eurorack row where swapping modules is a preset parameter.

| type `[M]` | what it is | nearest familiar reference |
|---|---|---|
| OSCn | summation (DSF) oscillator, S = spectral balance `[V]` | harmonic osc with built-in wavefolder-like timbre CV (sine→bright under one knob); no fixed saw/square menu |
| OSCi | integrated DSF variant `[V?]` | softer-spectrum sibling |
| OSCj (Jenny) | resonant oscillator, Bx bandwidth ×, Fx freq ×, decay contour options `[M]` | ringing/resonant osc — plucked-resonator flavor (think Rings-adjacent) |
| OSCp | phase generator: sum-of-7 / ramp up / ramp down / triangle `[M]` | LFO-to-audio phasor / through-zero ramp core — the building block for DIY shapes |
| OSCpwm | PWM oscillator, linear/exponential variants `[M]` | the classic PWM square (minilogue-xd territory) |
| SNois | noise-from-seed: T-input reseeds from ▲ `[V]` | seedable noise — S&H-able noise source |
| LP/HP/BP/BR/AP/LS/HS | 2-pole multimode filter; cascade option ×1–4 = 12/24/36/48 dB/oct `[V][M]` | full SVF menu; cascade knob turns a 12 dB into a 48 dB |
| LP1/HP1 | 1-pole; LP1 adds a MicroDelay tap column "for feedback delay networks" `[V]` | gentle 6 dB filters; the FDN hook is the waveguide/Karplus door |
| LADDER | ladder filter, transistor/diode variants `[M]` | **Moog ladder / TB-303 diode ladder**, by name |
| MUL | two audio ins multiplied `[V]` | **ring modulator / four-quadrant multiplier** |
| TANH | tanh waveshaper `[M?]` name-level | saturator/soft-clip module |
| CRSH | crusher `[M?]` name-level | bitcrusher/decimator |
| GDEL | granular delay `[M?]` name-level | granular delay in a slot |

- An oscillator with **F left unpatched is a waveshaper** for whatever enters
  ▲ `[V]` — the same module is both source and processor.
- Factory usage `[M]`: slots 4–5 do the heavy lifting (406/328 of 529 presets
  set their type; slot 1 only 129).

### 4.2 The three bank slots — the "big module" bays

Banks are where the DSP-heavy engines load. Bank C's menu swaps the first
four entries for delays `[M]`.

| bank module | what it is | nearest familiar reference |
|---|---|---|
| BiqBank | 8 or 48 tuned bandpass biquads `[V]` | **fixed filter bank / modal resonator bank** (Polymoog resonators, 4ms SMR, Rings' modal half) — basis of the modal physical models |
| BiqGraph | biquads with amplitudes drawn on 3 graphs `[V]` | resonator bank with a drawable spectrum |
| BiqMouth | 5-formant vocal filter, morphing mouth shapes `[V]` | **formant/vocal filter** (talk-box / vowel filter) |
| SineBank | 16 sine partials under matrix control `[V]` | **additive bank** — 16 sine drawbars with CV on everything |
| Additive | 96 sine partials `[V]` | large additive engine |
| SineSpray | sine grains `[V]` | **granular** (sine-grain cloud) |
| WaveBank | 5 saw/square/tri/LeCaine waves `[V]` | the **classic analog osc section** — five VCOs in a box |
| HarMan / ModMan | manipulate spectra from 38 spectral sets or live delay data `[M][V]` | spectral resonator / vocoder-adjacent (same biquad tech, 4 control styles `[V]`) |
| Kinetic | mass–spring–damper state-space model; position out `[V]`; own poke stream `[M]` | **physical-model exciter/resonator** (Elements-adjacent); params are signed semitone-ish values `[M]` |
| VoiceDelay | multi-tap delay **per voice** `[V]` | chorus/flanger/slap territory (per-voice = true poly chorus) |
| SummedDelay | one multi-tap delay **shared by all voices** `[V]` | the send echo — the one module that is global |
| MicroDelay | 4 short single-tap delays per voice `[V]` | **waveguide/Karplus-Strong building block** — patch osc→μdelay→filter→back = plucked string |
| FormulaDelay | 4 delay buffers for **control data** `[V]` | **analog shift register / CV delay** — rare and precious in hardware; readable as a formula's W source `[M]` |
| CVC | 8 control-voltage converter outs per voice `[V]` | CV outputs to the analog world (Continuum hardware; moot on Osmose) |

### 4.3 The five shape generators — function generators, not "LFOs"

- 5 SGs + dual variants (SG1B–5B) `[V][M]` — each per formula usage picks its
  own shape `[V]`.
- Modes `[M]` (`idSgTyp` 0–3): **contCycle** = free-running LFO;
  **singleCycle** = one-shot function/envelope; **dualSG** = paired mode (both
  trigger on touch, complete one cycle `[V]`).
- Shapes `[V][M]`: ramp up, ramp down, pulse, pulse-at-end, triangle, Hann,
  4 S-curves, square, sine, sample-and-hold (+ anchored S&H variants `[M]`).
- Rate: the SgF **column** — i.e. **voltage-controlled rate**, patchable from
  anything (a formula, another SG, an oscillator). Sub-audio recommended `[V]`.
- Trigger: the SgT **column** — an honest-to-god **trigger input on the
  patchbay** (T ≤0→>0 edge `[V]`). `Direct1→SgT = W` (= gate) is the standard
  "env starts on note-on" cord, present in ~490 factory presets `[M]`.
- Time range: `idTimeSel` = 50 ms × 2ⁿ `[M]` — the range switch on the
  function generator.
- **SGs can trigger each other in a circle** — the vendor's own arpeggiator
  preset works this way `[V]` — self-patched sequencing, exactly like
  cross-triggered function generators (Maths ping-pong, clock cascades).
- Nearest references: Make Noise Maths / DUSG (cycle vs one-shot, shape CV),
  ARP 2600's env + LFO collapsed into one patchable block, ×5.

## 5. The control layer: formulas are the CV processing rack

A formula is not a "modulation slot". It is a **complete CV utility chain** —
79 parameters each `[M]`, 44 of them per preset (A–V, A′–V′ `[M]`; external
docs only ever mention 22 `[?]` — the A′ bank is firmware 10.30+, confirmed on
the wire here).

### 5.1 Anatomy of one formula

![Formula anatomy — W/X/Y/Z inputs → combine → ancillary math → blend → time shaping](images/eaganmatrix/03-formula-overview.png)

Analog translation, block by block:

| formula block | ids `[M]` | analog equivalent |
|---|---|---|
| W source select | `idSgW` 0–13 | the **mod source switch**: DC (const 1) / **gate** / one of 5 function generators / **CV delay tap** / envelope follower (RMS) |
| W gated mode | `wSgGated` | the gate itself: 1 while finger down, else 0 `[V]` — the note gate on the patchbay |
| W height/mult/scale | `idHeightW ±1.27`, `idMultW ×.001–×1000`, `idScaleW`+macro | attenuverter + range switch + **macro knob riding the env amount** |
| W note window | `idLoW/idHiW/idAllW/idInitW` | **keyboard zone/split for the mod source** (even "repeat every octave") |
| X | `idZeroX`, slopes, `idQuantX`, `idTransX` | **keytrack bus**: adjustable pivot note, separate below/above scaling, built-in **quantizer**, kHz or note-number output |
| Y | HBeg/HEnd 0–12, VBeg/VEnd 0..1, transfer | per-note **mod-wheel-like axis** with min/max mapping + response curve (shelves at both ends = dead zones) |
| Z | same + squared + modes | **pressure CV** with response curve; *derivative* mode = strike detector; *release* modes = release velocity |
| combine op | `idFormOp` 5 precedences | a small **CV mixer with switchable topology**: sum (mixer) vs multiply (VCA chains) — `W×(X+Y+Z)` is "env VCAs the mod sum" |
| ancillary ops | `idAncOp/Val` ×2 | a **math/utility module**: multiply, divide, log, **mod, quantize, comparator (crosses), min/max** — operand can be a constant, *another formula* (formula-modulates-formula), a macro, or the **MIDI clock** (clock-synced mod) |
| kHz→nn flag | `idAncNN` | pitch-CV format converter |
| blend | `idBlend`+`idBlMacForm`, full `*2` twin set | **crossfader between two complete settings scenes**, morphable by macro — a per-formula "scene morph" |
| persistence | `idPersist` 0–127 | **fall-only slew limiter** (peak-hold decay) `[V]` "slows down decreases" |
| interpolation | `idInterp`, default 40 | **lag processor / portamento on the CV** `[V]` "smooths changes" |
| reluctance | `idReluct` | slew-family, exact law unknown `[?]` |

- Worked factory example `[M]` ("the analog", formula A): Y maps 0→0.98 ×10
  linear from **macro i**, Z maps 0→0.5 ×10 squared from macro i, summed, fed
  to filter-2 cutoff. Control text names macro i "cutoff". I.e.: *the cutoff
  knob, plus pressure opening the filter* — two cords and a knob in analog
  terms, one formula here.

### 5.2 Macros — a 90-knob CV offset bank

- Macros i–vi: the 6 physical Osmose encoders, ch1 CC 12–17, 14-bit
  (0.00–100.00 %) `[M]`.
- m7–m90: 84 more, same bus, fraction-CC prefixed `[M]` — **hidden knobs**; no
  factory preset uses them `[M]`, the panel exposes them.
- Formulas tap macros at five points `[M]`: X/Y/Z axis amount, W scale, blend
  position — plus as ancillary operands.
- Analog reading: a **bank of 90 assignable attenuator knobs normalled into
  every CV path** — like a matrix mixer's knob field, but addressable.
- Trap `[M]`: macros 46 and 88 are unusable from software (CC collision with
  the DSP ping); the panel's picker excludes them.

### 5.3 Per-note vs global — the MPE modular

- W/X/Y/Z, all formulas, all voice modules: **per note**. Every finger gets
  its own envelopes, keytrack, pressure lane, oscillators, filters, banks.
- Global: SummedDelay, the master FX chain, macros, pedals.
- Master FX **parameter** columns (Cnv I/M, Recirc, Out M) are driven by a
  **pressure-weighted average of all fingers** `[V]` — "lean harder, more
  reverb" is a patchable global gesture. SL/SR/L/R audio columns stay
  per-voice `[V]`.
- Pedals: 2 jacks, assignable to macros i–vi (poke 52/53 `[M]`; the Osmose
  **mod slider is Pedal 2** `[M]`), with min/max range CCs (76–79 `[M]`) —
  a pedal is a foot-driven macro knob with a scaling attenuator.

## 6. The master section — the fixed-architecture tail

The one part that *is* a traditional signal chain (compare minilogue xd's
fixed FX section after the patchable voice):

```mermaid
flowchart LR
    V["all voices
Σ SL/SR"] --> SAT["SATURATION
waveshaper / soft clip
(drive it with cell values > 1)"]
    SAT --> CV1["CONVOLUTION 1
body IRs: wood, metal, fiber,
waterphone, autoharp, guitar…
I = 4-way interp, M = mix"]
    CV1 --> RC["RECIRCULATOR — 1 of 7:
short/long reverb · mod delay
swept echo · analog echo
LPF echo · HPF echo
R1–R4 = per-algo params, M = mix"]
    RC --> CV2["CONVOLUTION 2"]
    CV2 --> XF["OUT M
processed ↔ dry crossfade"]
    D["dry bus Σ L/R"] --> XF
    XF --> EQ["EQ tilt (64 = flat)
freq 120 Hz–15 kHz"] --> CMP["COMPRESSOR /
tanh output stage
thr·atk·ratio·mix"] --> OUT((L / R out))
    XF -. "Sub L/R taps
back to every
voice matrix" .-> V
```

- Saturation = the **mixer-overdrive** stage; sanctioned by driving SL/SR hot `[V]`.
- Convolutions = **body/cab IR blocks** (acoustic-instrument resonances),
  4-way morphable via a **patchable I column** `[V]`.
- Recirculator = the **one-slot multi-FX** (like xd's delay/reverb slot);
  its two assignable matrix columns pick *which two of its six knobs get CV*
  (`idReciCol1/2` `[M]`) — patchable reverb-time, echo-feedback, etc.
- EQ/compressor: master-bus outboard; knob laws largely unpublished `[M]`
  (see `KNOB_UNITS.md` — most are raw 0–127 with word-pair legends).
- Sub L/R taps: **the aux return that re-enters the patchbay** (§3.2).

## 7. Feedback — first-class, everywhere

- Rule `[V]`: destinations compute new source values for the **next sample
  interval**. One uniform Z⁻¹ in every loop; no forbidden patches; stability
  is the patcher's problem ("presets can spiral out of control" `[V]`).
- Standard feedback patches this enables:

| patch | cords | analog counterpart |
|---|---|---|
| operator FM / phase feedback | OscFil1 row → OscFil1 ▲ | DX feedback operator; osc-to-osc FM at any depth |
| filter FDN / waveguide | slot out → MicroDelay → LP1 → back `[V]` | Karplus-Strong string; the LP1 MicroDelay column exists *for this* |
| master feedback | Sub L/R rows → anywhere | mixer aux return into itself — dub echo self-oscillation, drone build-up |
| cross-triggered SGs | SG out (via formula) → other SG's T column | Maths ping-pong / trigger cascades → arpeggiation `[V]` |
| formula → formula | ancillary operand = another formula `[M]` | CV math on CV math |

## 8. Rosetta table (quick lookup)

| EaganMatrix term | say it in analog |
|---|---|
| matrix | pin-matrix patchbay (VCS3) where every column is also a mixer bus and every row a buffered mult |
| patch point / cell | patch cord + attenuverter + VCA in one |
| cell constant | fixed attenuator on the cord |
| squared/cubed cell | waveshaper on the cord |
| mute | cord on/off switch (patch preserved) |
| Direct 1/2 row | +CV rail (offsets & amounts) |
| Direct − row | inverting rail |
| Direct × row | VCA on the column's bus output |
| Via Limiter | soft-clip insert on the bus |
| formula | CV utility chain: source select + attenuverter + curve + math + crossfade + slew |
| W | gate — or the output of a function generator |
| X | keytrack CV with pivot, dual slope, quantizer |
| Y | per-note mod-wheel axis |
| Z | pressure CV with response curve |
| shape generator | Maths-style function generator (LFO ↔ one-shot), CV'd rate, trigger input |
| SG dual mode | paired one-shot pair on touch |
| macro | assignable knob (90-knob bank; 6 physical) |
| pedal | foot-driven macro with range attenuator |
| osc/filter slot | 5-bay module rack, slot contents per preset |
| ▲ input | linear FM / phase-mod / audio in |
| F column | pitch/cutoff CV input (kHz) |
| S column | timbre/wavefold CV input |
| bank | big-module bay (resonators, additive, granular, delays, physical models) |
| BiqBank | modal resonator / fixed filter bank |
| WaveBank | five classic VCOs |
| MicroDelay | Karplus/waveguide delay block |
| FormulaDelay | analog shift register (CV delay) |
| SummedDelay | the one global echo |
| recirculator | one-slot multi-FX (7 algorithms) |
| convolution | body/cab IR block, morphable |
| Sub L/R | master aux return, normalled into every voice's patchbay |
| preset | the entire rack *and* every cord *and* every knob — total recall |

## 9. Where the analogies break — the actual character of the machine

These are not footnotes; they are what a new UI must *not* flatten out.

1. **No dumb cords.** Every connection multiplies. A modular UI with plain
   cords under-represents the machine; every cord *is* a VCA + attenuverter.
2. **No audio/CV wall.** Noise can set a reverb time; an SG can be an
   oscillator; an oscillator can be an LFO. Any UI that partitions "audio
   signals" from "modulation" invents a wall the engine doesn't have.
3. **One modular per finger.** Per-note replication of *everything* —
   envelopes, filters, resonator banks. No analog polysynth does this;
   MPE-modular rigs approximate it at great cost. The per-note/global
   boundary (§5.3) is real and worth drawing.
4. **The rack is part of the patch.** Slot types, bank choices, SG modes are
   preset data. "What modules do I have" is a *setting*, not a purchase.
5. **Formulas are the deep half.** ~50 cells but 44×79 formula parameters;
   the grid the Haken Editor foregrounds is the *shallow* half of a preset.
   The current editor hides the CV rack behind single letters.
6. **Feedback is uniform and legal.** One implicit Z⁻¹ everywhere — no
   "feedback path" special case to draw, but loops deserve visibility
   (nothing in the grid shows you a loop exists).
7. **Implicit plumbing exists.** Direct rows, the master chain, pressure-
   weighted global averaging, SL/SR vs L/R — signal paths with no cell to
   point at. A pure-grid view cannot show the whole signal flow.
8. **Mostly-Direct reality.** 41% of all factory cords are Direct 1 —
   *values*, not connections. The grid is primarily a **parameter surface**
   wearing a patchbay costume; genuinely topological cords (module→module)
   are the minority worth foregrounding.
9. **No samples, no wavetables** `[V]` — everything is computed; "spectral
   sets" (38 `[M]`) are analysis data feeding resonator banks, the closest
   thing to "waveforms in ROM".
10. **Blind writes** `[M]` (Osmose-specific): the engine confirms nothing on
    this firmware; edits are RAM-only; **recall is the undo**; preserve
    flags decide what a preset load overwrites. The UI, not the instrument,
    must carry edit state.

## 10. Seeds for the UI redesign (observations, not prescriptions)

- Three natural views fall out of §3/§5/§9: **signal topology** (the minority
  of real module→module cords, drawn as a flow graph), **parameter surface**
  (the Direct-row majority, drawn as knobs on modules), **control rack** (the
  44 formulas as first-class objects with their SG/macro wiring). The Haken
  Editor collapses all three into one spreadsheet.
- A cell's letter (formula) currently hides an entire §5.1 chain; the panel's
  existing read-only formula faces (long-press peek in the value picker)
  already point the right way.
- Loops (§7) and implicit paths (§9.7) are drawable from pure matrix data —
  nothing needs the instrument to answer.
- The per-note/global boundary (§5.3) is a natural top-level split: "voice
  rack" vs "master chain" — mirroring how §2's diagram is already drawn.

## 11. Source case studies — one per row type

Formulas deliberately excluded (they get their own diagram set); every pin
below is a constant or a raw axis, so each row's character stands alone.
Rendered versions of all six: companion HTML §8.

### 11.1 The Direct rails (Direct 1/2, Direct −, Direct ×)

![Case study — the Direct rails: the machine's knobs, plus Direct× as output VCA](images/eaganmatrix/04-cs-direct-rails.png)

- No source is multiplied — the pin's own value feeds the bus. This is the
  machine's "knob": offsets, tunings, amounts, sends. 41% of all factory
  cords `[M]`.
- Case: `Direct1→SgF1 pin 4` (set an LFO rate) · `Direct1→OscFilF1 pin X`
  (tune an osc to the played pitch) · `Direct1→Recirc-M pin .30` (30% send).
- `Direct−` subtracts: detune spreads, offset pulls, sidechain-style ducks.
- `Direct× pin W` on a column = the output VCA — whole bus gated by
  finger-down. `Multiply→SL/SR` is exactly this in 380 factory presets `[M]`.
- Analog: the front panel of a modular — every offset/amount knob, drawn as
  cords from a +V rail. Two + rails exist so two values can hit one bus.

### 11.2 Osc/Fil outs — module-to-module cords

![Case study — Osc/Fil outs: FM, self-feedback, ladder chains](images/eaganmatrix/05-cs-oscfil-outs.png)

- Into another slot's ▲ = phase mod, `0..1 = 0..2π` `[V]` — a DX operator;
  the pin is the FM index knob.
- Into its **own** ▲ = the feedback operator (Z⁻¹; growl→noise as the pin
  rises).
- Into a LADDER slot's ▲ then SL = the classic subtractive voice.
- Unpatched F turns any osc into a pure waveshaper for its ▲ `[V]`.

### 11.3 Bank outs — exciter → resonator

![Case study — Bank outs: exciter into resonator, pressure on the output VCA](images/eaganmatrix/06-cs-bank-outs.png)

- Case: Noise burst (or an OscFil click) → `BankA(BiqBank) ▲`; bank out →
  `Direct× pin Z` → SL/SR — pluck = noise through a tuned filter bank,
  pressure riding the output VCA.
- The bank's dozen parameter columns (F, spreads, bandwidth, even/odd,
  focus, three peak triples) are all patchable "structure" knobs.
- Bank C in a delay seat: MicroDelay here = the Karplus-Strong string.
- HarMan/ModMan resonate 38 spectral sets or live delay data `[M][V]`.

### 11.4 Noise — one row, three jobs

![Case study — Noise: audio, random CV, and seed from one row](images/eaganmatrix/07-cs-noise.png)

- → filter ▲ (audio: wind/breath; narrow BT whistles) · → `SgF` pin .02
  (random rate wander — drift to chaos by pin size) · → `SNois T` (reseed
  trigger — freeze a new random flavor).
- The no-audio/CV-wall demonstration: the 2600's noise jack into VCF audio
  *or* S&H clock — here one row, three pins.

### 11.5 Audio In L/R — the outside world through the voice racks

![Case study — Audio In through per-voice filters](images/eaganmatrix/08-cs-audio-in.png)

- External audio as a row: every finger becomes a filter/formant played onto the
  incoming signal (`BiqMouth ▲`, F tracking each finger's X) — vocoder-
  adjacent, per-note.
- Level: `ccAudIn` `[M]`. Caveat: 17/529 factory presets set it though the
  Osmose exposes no audio jack — Continuum inheritance, open question `[M]`.

### 11.6 Sub L/R — the master return, normalled into every voice

![Case study — Sub L/R: the post-FX master return as a dub-style feedback source](images/eaganmatrix/09-cs-sub-return.png)

- The **post-everything** submix (saturation → cnv1 → recirculator → cnv2)
  re-enters each voice's patchbay as a source `[V]`.
- Case: `SubL → LP ▲` (darken each pass — the "tape") → `SL pin .35`
  (regeneration amount). Dub self-feed, drone build-ups; pin >1
  self-oscillates — vendor's "presets can spiral out of control" `[V]`.
- Analog: aux return patched back into a channel, sanctioned and
  per-voice-addressable.

## 12. The input story — physical controls onto three rails

Every control the player touches lands on one of three rails. Rendered
funnel: companion HTML §9.

![The input funnel — what you touch, the three rails, where it lands](images/eaganmatrix/10-input-funnel.png)

| control | wire `[M]` | engine input | analog reading |
|---|---|---|---|
| strike / "velocity" | **no NoteOn velocity on the Haken wire** — the strike is the first pressure samples | initial Z; derivative mode = strike detector | attack transient — envelope speed, not a VCA level |
| press / depth of travel | channel pressure, per note | Z continuous (squared 0..1) | per-note pressure CV |
| aftertouch stage | CC74 per note | Y (0..1) | second mod lane per finger (Continuum: front-back position) |
| left ↔ right rock | member-channel bend | X per note (quantizable per formula) | per-note pitch CV + vibrato |
| pitch strip | ch1 bend, summed into every note's X; range id 40, factory 96:12 MPE+ | global bend | the bend wheel |
| mod slider | **Pedal 2** (poke 53) → macro i–vi target | macro rail | a fader wired to a macro knob |
| expression pedal | Pedal 1 (poke 52); range CC 76–79 | macro rail | foot-driven macro with range attenuator |
| sustain / sostenuto | CC 64 · 66/69 | hold gates open | gate latch after finger-up |
| 6 encoders | CC 12–17, 14-bit (fraction CC first) | macros i–vi; "depth" = macro i's old name (barrel i `[V]`) | the visible six of the 90-knob bank |
| drive / comp amt | one menu writes CC 90+91+92 together `[M]` | compressor/tanh output stage | one knob sweeping the whole output stage |
| global FX / EQ | CC 20–24 · 83–85 · 18/26 | recirc dials · EQ · gains | outboard front panel, reached by hand |

- **Three rails, three characters**: A is per-finger and fast (audio-adjacent
  control); B is global and assignable (three writers — knob, fader, foot —
  land on the same 90 slots); C is global and static (the outboard rack's
  front panel, no matrix involvement).
![Two doors into one FX parameter — knob sets the floor, matrix column adds CV](images/eaganmatrix/11-two-doors-fx.png)

- **Two doors into one FX parameter**: the ch1 knob sets the floor; the
  assignable Recirc columns (`idReciCol1/2` pick which two dials) and Cnv
  I/M / Out M columns add a patchable, pressure-weighted-average CV on top —
  column value 0..1 **adds** to the dial `[V]`. "Lean harder, more reverb"
  is a patch, not a setting.
- **Macro-rail taps**: formulas read macros at five points (X/Y/Z amount, W
  scale, blend) plus as math operands — "the cutoff knob" is macro i riding
  a formula's Y amount, not a wire. Macros 46/88 unaddressable (CC-117
  collision) `[M]`.
- Outputs (SL/SR vs L/R, Out M, submix taps) read naturally once this input
  picture is in place — reserved for the output-story pass.

## 13. Formula diagrams — the CV rack opened up

§5.1 is the overview chain; this section is its blocks in detail. Rendered
versions: companion HTML §10. Panel-page mapping: SHAPE = W chain + operator
+ blend · AXES = the three axis mappers · MACROS = the five macro taps.

### 13.1 The axis mapper (one per axis — X, Y, Z)

![The axis mapper — shelves, ramp, transfer curves, then sign · mult · macro · mode](images/eaganmatrix/12-formula-axis-mapper.png)

- Geometry `[M]`: input position 0..12; **left shelf** until `HBeg`, ramp to
  `HEnd`, **right shelf** after; output `VBeg`..`VEnd` (0..100 → 0.00..1.00).
- On the ramp: transfer function — linear, S, x², √, 2-step, 3-step `[V]`.
- Post: sign flags (`NegBeg/NegEnd` per end) → × mult (.001..1000) → × macro
  (`idX/Y/ZMacr`) → input mode (continuous / initial / relative / derivative;
  Z adds release modes).
- X-only: `ZeroX` pivot note (keytrack hinge, independent below/above
  slopes), `QuantX` built-in quantizer, `TransX` kHz-or-note-number output.
- Analog: attenuverter + dual-window + response curve — a full "CV Tools"
  channel per axis. Nothing analog gives shelves + curve + quantize per
  cord; one formula replaces three or four utility modules.

### 13.2 The W chain — the mod-source switch

![The W chain — 14-position source switch, amount chain, keyboard zone](images/eaganmatrix/13-formula-w-chain.png)

- `idSgW` positions `[M]`: 0 DC (constant 1 — offset rail) · 1 GATE (finger
  down) · 2–11 SG1–5 + dual twins (shape per use: ramp/pulse/tri/Hann/
  S-curves/square/sine/S&H, plus phase mod `idSgM`) · 12 DELAY
  (FormulaDelay tap 0–3 — a CV shift register) · 13 RMS (envelope follower).
- Amount chain: height ±1.27 (attenuverter, `NegW`) → × mult → × macro
  (`idScaleW`+`idSWMacr`).
- Keyboard zone: `LoW..HiW` — W contributes only inside the zone; `AllW`
  repeats it every octave; `InitW` pins it to initial pitch. **A keyboard
  split for a mod source** — no analog peer.

### 13.3 Five combine topologies (`idFormOp`)

![The five combine topologies — mixer vs VCA-chain wirings](images/eaganmatrix/14-formula-topologies.png)

| op | expression | wiring | feel |
|---|---|---|---|
| fAdd | W+X+Y+Z | four-input mixer | offsets stack (default) |
| fWMul | W×(X+Y+Z) | mixer into one VCA, W is the CV | env gates the whole mod sum |
| fZMul | (W+X+Y)×Z | pressure is the VCA | nothing moves till you press |
| fPairMul | (W+X)×(Y×Z) | two-stage VCA chain | AND-gate: both axes must open |
| fPairAdd | (W×X)+(Y×Z) | two VCA pairs, mixed | two independent products |

- Only fAdd's expression is in the header comments held here; the others are
  the vendor guide's precedence list `[V]` (transcribed in
  `patch_points.FORMULA_OPERATOR_EXPRESSIONS` `[M]`).

### 13.4 Ancillary math ×2 — the utility module

![Ancillary math — two chained ops, operand sources, mode flags](images/eaganmatrix/15-formula-ancillary.png)

- Two chained ops: A×B, |A|×B, (1/A)×B, A±B, log_B A, **mod, quant
  (quantizer), crosses (comparator)**, min, max `[V][M]`.
- Operand B per op: constants 0..10 · **another formula** (CV math on CV
  math) · a macro (i..m72) · **the MIDI clock** (clock-synced mod — no
  analog peer) `[M]`.
- Flags `[M]`: `AncNN` kHz→note-number converter · `AncLimit` engages the
  column limiter · `TAorAll` Touch-Area vs all-fingers (poly→global
  collapse) · `AncLookup` index-a-lookup.

### 13.5 Blend — the scene morph

![Blend — crossfading two complete value-sets, driven by macro or formula](images/eaganmatrix/16-formula-blend.png)

- Nearly every value field has a `*2` twin; `idBlend` crossfades the whole
  primary set against the secondary, driven by a macro or a formula
  (`idBlMacForm`), with its own span (`HBegBl/HEndBl`) and curve
  (`TransBl`) `[M]`.
- Measured case `[M]`: "the analog" blends only `VEndY` (0.98↔1.00) and
  `Persist` (0↔90) on macro v — **the blend used as a release-character
  knob**.

### 13.6 The time block

![The time block — persistence, interpolation, reluctance](images/eaganmatrix/17-formula-time-block.png)

- Persistence 0–127: rises instantly, falls slowly — peak-hold / fall-only
  slew (`[V]` "slows down decreases").
- Interpolation 0–127 (default 40): symmetric lag both ways (`[V]` "smooths
  changes… most commonly ~40").
- Reluctance 0–127: slew-family by name; law unknown `[?]` — needs the
  instrument.

### 13.7 Three formulas, read as patches

![Three formulas read as patches — envelope, the-analog cutoff, keytrack hinge](images/eaganmatrix/18-formula-case-studies.png)

- **"The loudness envelope"**: matrix side `Direct1→SgT1 pin W` arms SG1;
  formula: W = SG1 single-cycle S-curve × height, persist ≈ 60 for the
  tail; pin sits on `Direct×` of SL. = gate → ADSR-ish → VCA: three
  modules, one formula + one cord.
- **"The analog", formula A (measured `[M]`)**: Y 0→0.98 ×10 linear · macro
  i, plus Z 0→0.50 ×10 squared · macro i, fAdd (W idle, X flat) → cell
  (13,16) `OscFilF2`. Control text: `i=cutoff`. = the cutoff knob (macro
  sets range) + aftertouch opening it linearly + pressure squared — two
  cords, two attenuators, a mixer channel and a knob, in one formula.
- **"Keytrack fade with a hinge"**: X with `ZeroX` 60, unequal slopes,
  shelves (flat below C2, ramp to C6), optional `QuantX` steps → filter
  bandwidth or bank spread. = the 2600's KBD-CV-through-attenuator, with a
  movable pivot, per-side slopes, dead zones and a quantizer.

### 13.8 Write mechanics (for the editor's sake)

- One formula = 79 (id,value) pairs on stream 19; `ccFormSel` is a held
  cursor (a recall clears it); the device's own transmission order is the
  only known-valid write order (header "must precede" rules) `[M]`.
- A stream-19 poke moves exactly the id it names; **a recall is the undo** `[M]`.
- Only stream 19 states which macros a preset uses; `ccMacrUses` (stream 18)
  inverts the question per macro — the editor sends it on every macro click `[M]`.
- UI seed: the five macro taps (X/Y/Z amount, W scale, blend) are the same
  five fields the panel's MACROS page already regroups by relationship —
  the "which knob reaches into this formula" question, answered in place.

## 14. Recipe cards — example matrix settings by sound type

**Illustrative sketches `[?]`** — composed from the documented vocabulary to
show how the pieces combine; NOT decoded factory presets. Rows/values use
header names, config uses stream-20 id names with the editor's type
vocabulary, formulas use stream-19 id names. Column names carry `≈` where the
exact header name isn't in our extracts. Rendered cards: companion HTML §11.

### R1 · Ladder bass (≈ Minimoog / TB-303 voice)

![R1 — ladder bass recipe card](images/eaganmatrix/19-recipe-ladder-bass.png)

```
config:  idOscFilTyp1=OSCn · idOscFilTyp4=LADDER · idOscFilOpt4=l_Trans · idSgTyp1=singleCycle
matrix:  Direct1→OscFilF1:matX · OscFil1→OscFilIn4:1 · Direct1→OscFilF4:matA
         Direct1→SgT1:matW · Multiply→SL,SR:matB
form A:  idSgW=wSg1 idShapeW=wRampDown idHeightW=.80 idPersist=50   (filter env + tail)
form B:  idFormOp=fZMul idTransZ=yzSquared                          (pressure = loudness VCA)
```

### R2 · Two-operator FM e-piano (≈ DX7, 2-op)

![R2 — FM e-piano recipe card](images/eaganmatrix/20-recipe-fm-epiano.png)

```
config:  idOscFilTyp1=OSCn (modulator) · idOscFilTyp2=OSCn (carrier) · idSgTyp1=singleCycle
matrix:  Direct1→OscFilF1:matA (pitch×2) · Direct1→OscFilF2:matX
         OscFil1→OscFilIn2:matB (FM index env) · Direct1→SgT1:matW · Multiply→SL,SR:matC
form A:  X + ancillary idAncOp=aMul idAncVal=a2p0                   (2:1 ratio via math op)
form B:  idFormOp=fWMul, W=wSg1 wRampDown, ×Z                       (index decays, strike = bright)
form C:  W=wSg1 shorter, idPersist=35                               (amp env)
```

### R3 · Plucked string (≈ Karplus–Strong / waveguide)

![R3 — plucked string recipe card](images/eaganmatrix/21-recipe-plucked-string.png)

```
config:  idBankC=MDelay · idOscFilTyp5=LP1 (the μdelay tap column [V]) · idSgTyp1=singleCycle
matrix:  Noise→BankInC≈:matA (burst) · BankC→OscFilIn5:1 (loop→damping)
         OscFil5→BankInC≈:matDec .95 (regen = decay) · Direct1→BankFC≈:matX (pitch→time)
         Multiply→SL,SR:matZ
form A:  W=wSg1 idShapeW=wPulse · idScaleW=wMacro idSWMacr=i        (macro i = pluck hardness)
```

### R4 · Modal bells (≈ Rings modal / struck metal)

![R4 — modal bells recipe card](images/eaganmatrix/22-recipe-modal-bells.png)

```
config:  idBankA=BiqBank · idSSetA=ss_Bell · idBqExtA=2 · idSgTyp1=singleCycle
matrix:  Noise→BankInA≈:matB (strike) · Direct1→BankFA:matX (tune modes)
         Direct1→sFA:matDec .12 (spread = inharmonicity) · Direct1→BA:matC (bandwidth = ring)
         Multiply→SL,SR:matW
form B:  idFormOp=fZMul, W=wSg1 wPulse                              (strike × press)
form C:  Y narrows B when leaning                                   (aftertouch sustains the ring)
```

### R5 · PWM strings (≈ Juno pad: PWM + chorus)

![R5 — PWM strings recipe card](images/eaganmatrix/23-recipe-pwm-strings.png)

```
config:  idOscFilTyp3=OSCpwm · idOscFilOpt3=m_lin · idBankC=VDelay (poly chorus) · idSgTyp2=contCycle
matrix:  Direct1→OscFilF3:matX · Direct1→OscFilIn3≈:matD (width wobble) · Direct1→SgF2:matDec .30
         OscFil3→BankInC≈:1 · BankC→SL,SR:matDec .50 (wet) · OscFil3→SL,SR:matDec .50 (dry)
         Multiply→SL,SR:matA
form D:  W=wSg2 idShapeW=wSine idMultW=m0p1                         (slow shallow width sweep)
form A:  W=wSg1 slow attack, idPersist=70                           (pad swell + tail)
```

### R6 · Dub space (≈ mixer aux self-feed + tape echo)

![R6 — dub space recipe card](images/eaganmatrix/24-recipe-dub-space.png)

```
config:  idReciType=analog echo · idReciCol1=3 (col drives feedback dial; names per-algorithm [M])
matrix:  (any voice into SL/SR) · SubL→OscFilIn5:matDec .35 (regen) · OscFil5→SL:1 (dark return)
         Direct1→Recirc-M:matE (lean = wet) · Direct1→Recirc-1:matDec .40 (echo feedback)
form E:  Z with idAncTAorAll=all      (whole hand's pressure-weighted lean opens the wet mix)
```

- Both feedback doors at once in R6: Sub L (post-FX master return, §11.6)
  plus the assignable Recirc column adding CV on top of the dial (§12).
  Vendor's warning applies — pins >1 here self-oscillate.

---

*External sources: [EaganMatrix User Guide (2013)](http://alex4.de/images/manuals/EaganMatrix_usermanual.pdf.pdf) ·
[EaganMatrix User Guide (2022-10-23)](https://files.kraftmusic.com/media/ownersmanual/Haken_Audio_EaganMatrix_User_Guide.pdf) ·
[hakenaudio.com Sound Engine](https://www.hakenaudio.com/sound-engine) ·
[EaganMatrix v2](https://www.hakenaudio.com/eagan-matrix-v2) ·
[SOS Osmose review](https://www.soundonsound.com/reviews/expressive-e-osmose) ·
[Expressive E synth menu](https://expressivee.happyfox.com/kb/article/241-synth-menu/).
Repo sources cited inline as `[M]`. Unverified externals: exact matrix
dimensions were never published (17×61 is corpus-derived); the "next sample
interval" rule rests on one sentence in the older guide.*
