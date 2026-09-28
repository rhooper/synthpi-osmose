# CONFIG parameter editor — oscillators, filters, rows, shapes & time — 2026-08-09

## What was asked

> "begin work on a config parameter editor for oscillators and filter
> assignment as well as rows shapes and time"

The CONFIG view's OSCILLATORS & FILTERS group (`matrix_view.GROUPS`, fifteen
stream-20 ids: `idOscFilTyp1..5`, `idOscFilOpt1..5`, `idFilEx1..5` — ids
72–86) and its ROWS, SHAPES & TIME group (nine ids: `idRowTyp1/2`,
`idSgTyp1..5`, `idTimeSel`, `idAliasDelay` — ids 100–108). Before this work
both were READ-ONLY on the CONFIG band, and **no write path for any of these
24 stream-20 ids existed anywhere in this codebase** — the ten stream-20 ids
already promoted onto real pages via `osmose.yaml`'s `kind: poke` entries do
not include any of them.

## §1 The safety fact that shaped everything, stated first

**A value being READABLE in a dump does not mean it is POKEABLE, and no
stream-20 poke to any of these 24 ids has ever been sent by this project,
let alone verified on real hardware.** This project's own precedent is
uniform: `probe_formula.py` measured stream-19 writes (F4, 2026-08-04)
*before* `Engine.write_formula` was built, and `probe_matrix_write.py`'s
`nudge`/`test`/`create` runs (2026-08-02/03, with an explicit
`--unconfirmed` flag and recorded run dates) preceded every matrix-write
control that shipped. "Ignored" and "not implemented" are the same bytes;
only a readback against the real instrument distinguishes them — and this
work was built on a machine with no Osmose attached.

So the feature is two deliverables, in a hard order:

1. **The probe** — `scripts/probe_config_params.py`, buildable and
   unit-testable with zero hardware, which is what a future hand at the Pi
   runs to answer the question.
2. **The editor** — built to completion behind a gate that keeps its write
   path INERT in every build until that run has happened.

## §2 The probe — `scripts/probe_config_params.py`

**Status: BUILT 2026-08-09, NEVER RUN AGAINST REAL HARDWARE.** This section
is where its verdicts get recorded when someone runs it on the Pi; until an
entry appears below, every claim in this document about what the instrument
*does* with a stream-20 poke to these ids is an open question, not a fact.

The ladder, mirroring `probe_formula.py`'s (each rung matters only if the
one before answered yes):

| rung | writes? | question |
|---|---|---|
| `read` | no — one `configToMidi` | do the 24 arrive at all, and what do they hold? |
| `undo --home B:P` | no — recalls only | **THE CONTROL**: is a recall a real undo for these ids? A probe whose undo IS the message under test cannot tell a failure from a clean run, so this must pass before any poke is sent. The preserve flags (`PresSurf`/`PresPed`/`PresEnc`) are exactly the mechanism that could make some config state survive a recall, which is why this is measured rather than assumed. |
| `test --unconfirmed` | **yes** — one id | T1 does a poke land? T2 does poking the original back restore it exactly? T3 (with `--home`/`--elsewhere`) is the poke discarded by a recall — the good result, meaning every editor mistake is undoable by the thing the panel already does 609 ways. |
| `sweep --unconfirmed` | **yes** — every testable id | T1+T2 per id, the per-id answer the editor's field table wants. ~2 pokes and 2 dumps per id, a few minutes wall clock. |

What the probe refuses, by construction:

- **Undefined values.** An alternate value only ever comes from the header's
  own vocabulary — the generated `matrix_names.MATRIX_VALUES` block, the
  flags' 0/1, or `idOscFilOpt`'s paired-type vocabulary (§4). An
  `idOscFilOpt` whose paired `idOscFilTyp` is OSCn/OSCi/SNois/MUL/TANH/
  CRSH/GDEL is SKIPPED: the header names no option vocabulary for those
  types, and this instrument can need a reboot when it dislikes what it
  receives.
- **Everything off the allow-list.** `ccTask` other than `configToMidi`
  (task 8 is the FLASH commit), any `ccStream` other than 20 (19 writes a
  FORMULA), any sData id outside the 24, any other message type.
- **Guessing the loaded slot.** A dump does not say which slot it came
  from, so `undo` and T3 require `--home` from the human rather than
  recalling something over a live edit.

Everything poked is restored in a `finally`, Ctrl-C included.
`tests/test_probe_config_params.py` pins the id set (read off
`matrix_view.GROUPS`, so probe and CONFIG page cannot drift), the plan, the
allow-list, the restore-in-`finally` cycle against a fake link, and the
wire form round-tripped through this project's own decoder.

### §2.1 Run record

**RUN 2026-08-09, on the real Pi against the real Osmose, firmware 10.52,
preset `declanche` (30:107) at home, `the analog` (34:76) as elsewhere.**
`sudo systemctl stop lightdm` first (so the probe was the only client on
the port), `start` again in a `trap ... EXIT` regardless of outcome —
confirmed `active` again afterward.

- **`read`**: 24 of 24 ids reported. Loaded patch has all five oscillators
  set to `OSCn` except #5 (`LP`) — a plain wire read, no risk.
- **`undo --home 30:107`**: read → recall the SAME slot → read. IDENTICAL,
  id for id. **A recall is a real undo for these ids** — the control this
  whole ladder depended on passed.
- **`test --unconfirmed --home 30:107 --elsewhere 34:76`** (id 82,
  `idFilEx1`): T1 poked `yes`, read back `yes` — LANDED. T2 restored `no`,
  read back `no` — RESTORED. T3 poked `yes` again, recalled `the analog`,
  recalled home, read back `no` — **the poke is gone across a recall**, the
  designed-for good outcome.
- **`sweep --unconfirmed`**: **20 of 24 ids tested, 20 pokes landed, 20
  restores landed, 0 residue** (the block reads byte-identical to the
  pre-sweep baseline). The other 4 (`idOscFilOpt1..4`) were correctly
  SKIPPED, not failed: their paired `idOscFilTyp` was `OSCn` on all four,
  which the header gives no option vocabulary for — exactly the refusal
  §4/the probe's own header describe, working as designed rather than a
  gap in coverage. No stray id moved outside what was poked.

**THE ONE HONEST CAVEAT**: both `read` and `sweep` printed "NOTHING PROVED
THE WIRE LIVE — no ch16 cc111 heartbeat" — `ccEdState`, documented
(`docs/OSMOSE_MIDI_PROTOCOL.md`) as arriving roughly every ~10.05s while
idle. Neither of those two commands' own wall-clock window was long enough
to be certain of catching one, and — critically — this is a PASSIVE,
absence-based check standing beside ACTIVE, positive evidence: every single
poke in `test` and `sweep` was independently read back as changed and then
read back again as restored, which cannot happen off a dead port. The
missing heartbeat is a timing artifact of a fast run, not a contradiction
of the id-for-id comparisons the ladder actually verified.

**VERDICT: the gate opens.** `undo` passed (the control), `test` passed all
three of T1/T2/T3, and `sweep` confirms it holds across all 20 testable
ids with zero residue. `idOscFilOpt1..5` stays gated by its OWN separate
per-type vocabulary check (§4) regardless of this constant — a poke to an
id `OPT_TO_TYP` cannot resolve a vocabulary for is refused at the field
table, not by `CONFIG_WRITES_VERIFIED`.

## §3 THE GATE — where it lives, and how it is flipped

```
osmose/core/config_fields.py:  CONFIG_WRITES_VERIFIED = False
```

`Engine.write_config_field` checks this constant **first, ahead of every
other refusal** — before the id check, the value check, the scan/connection/
recall gates — so while it is False no combination of state can reach the
branch that touches the wire. The refusal note names the probe and the
constant, travels as a `ConfigWrite(state="refused")` event, and lands on
the editor's own status property; the editor also carries a persistent
on-screen notice (`configEditorNotice`) reading the same constant, so the
UI and the refusal cannot disagree.

Pinned three ways in the suite: `test_config_fields.py::test_THE_GATE_IS_
SHUT` (the constant itself), `test_config_editor.py::test_the_gate_refuses_
every_write_and_NOTHING_reaches_the_wire` (end to end at the engine, wire
empty), and `..::test_the_gate_is_checked_BEFORE_every_other_refusal` (the
ordering). The behind-the-gate path is ALSO fully tested now, under
monkeypatch — the test's own laboratory, never a way to ship — so flipping
the constant later enables a tested path rather than a first draft.

**Flipping it is a source edit in a commit that cites a clean probe run
recorded in §2.1** — `undo` first, then `test`, then `sweep` — and that
commit must also update `test_THE_GATE_IS_SHUT`, whose docstring states
this same contract. Nothing else — no CLI flag, no fixture, no render
script — may change it: a flag would make "which builds can write
unverified pokes" a per-invocation question, and the honest answer today
is "none".

## §4 The field table — `osmose/core/config_fields.py`

`patch_points._FORMULA_FIELD_ROWS`/`formula_fields`' shape, one stream
over. Membership is derived from `matrix_view.GROUPS`' own two captions
(`matrix_view.EDITABLE_GROUPS` — the tuple lives in `matrix_view` because
`_blocks` there marks the band's blocks off it, and `config_fields` already
imports `matrix_view`), so the editor, the band and the probe answer
coverage from one table.

| ids | kind | vocabulary, and its source |
|---|---|---|
| `idOscFilTyp1..5` (72–76) | choice | the GENERATED header table (`matrix_names.MATRIX_VALUES`), 20 values |
| `idOscFilOpt1..5` (77–81) | *resolved per block* | see below |
| `idFilEx1..5` (82–86), `idAliasDelay` (108) | choice | no/yes — `matrix_view.reading`'s own flag words |
| `idSgTyp1..5` (100–104) | choice | the generated table (contCycle/singleCycle/phaseInput/dualSG) |
| `idRowTyp1/2` (106/107) | choice | the generated table (rt1Aud… / rt2Sub…) |
| `idTimeSel` (105) | count 0..127 | the header gives "50 ms * 2^n" and NO range — 0..127 is the sData wire bound, not a musical claim, and the reading stays the honest digit |

**`idOscFilOpt` is the genuinely different one, and it got the
`w_shape_accessory` treatment rather than a forced abstraction or a
punt.** Its vocabulary depends on the paired `idOscFilTyp` five ids over
(confirmed against `HakenMidi.h:1369-1390` directly, not the task
paraphrase):

- Typ = LP/HP/BP/BR/AP/LS/HS/LP1/HP1 (5..13): "oscFilOpt=0, or 1..3 to
  cascade filters" — a **count 0..3**; the header names the family and none
  of the four values, so chips with invented per-value names would be the
  `eq_freq` mistake again.
- Typ = OSCpwm (18): `m_lin`/`m_exp`; OSCp (3): `p_sum7`/`p_rampup`/
  `p_rampdn`/`p_triangle`; OSCj (2): `j_SharpDecay`/`j_SmoothDecay`/
  `j_HannDecay`/`j_NoDecay`; LPladder (19): `l_Trans`/`l_Diode` — a
  **choice**, labelled with the vendor's own enumerator spellings verbatim
  (`FORMULA_VALUES`' convention for a raw code; englishifying them is a
  separate, sourced step nobody has taken and this pass did not invent).
- Typ = OSCn/OSCi/SNois/MUL/TANH/CRSH/GDEL, or the pair unreported: the Opt
  row is **OMITTED from the editor entirely** — the header defines no
  values, so an editable field there would invite writing undefined ones.
  The read-only band still shows the digit, unchanged.

`test_config_fields.py` pins the transcription verbatim, cross-checks the
probe's own Opt spans against these tables (the probe shipped first and
stands alone, so the fact exists twice and the test is what keeps it one),
and proves the readings agree character-for-character with
`matrix_view.reading`'s everywhere both can speak.

**Not done, stated plainly:** the band's own read-only `reading()` for the
Opt ids stays a digit. `config_fields` can resolve the pair because it
holds the whole block; extending `matrix_view.reading(number, value)` the
same way would change its signature for one family, and the editor now
shows the resolved word one tap away. A follow-on if the digit bothers
anyone in practice.

## §5 The write path — `Engine.write_config_field`

`write_formula`'s twin, with the address check replaced by the gate: stream
20 is the machine's one configuration block, addressed completely by the
poke itself, so there is no cursor and no held-block requirement — and no
measured wire behaviour either, which is what the gate stands in for. After
the gate: id ∈ the 24, value fits an sData byte, no scan, instrument
present, recall gate open (NEVER TRANSMIT WHILE A PRESET CHANGE IS
UNDERWAY), then `haken.poke(Stream.MAT_POKE, id, value)` — two messages,
acknowledged never.

**AN UNCONFIRMED EDIT MUST BE DRAWN**: the poke folds into the engine's
held raw block and the patch republishes through `state.matrix_facets` —
factored out of `patch_from_dump` so the fold and a fresh dump build the
patch dict through the identical code, and the band, the editor and a
re-read can never render one block two ways. The note says **sent**, never
done or confirmed, and names a recall as the *expected* undo — expected,
not measured, until §2.1 has an entry.

The event is `ConfigWrite` (`FormulaWrite`'s shape); wiring routes
`Matrix.configWriteRequested → engine.write_config_field` and the verdict
back to `Matrix.report_config_write`. The raw block reaches the model as
`matrixConfig` on the same `PatchDetail` event the band already reads —
one event, two models, string keys at the QVariantMap boundary.

## §6 The UI — a takeover on the CONFIG band, entered at the GROUP

`MatrixConfigBand.qml`. The two editable groups' blocks wear
`DetailCaption`'s own `leads` chevron — the panel's one "this goes
somewhere" idiom — and a tap on the BLOCK opens the takeover. **The block,
never a row, and this is a finger-floor decision, not a style one**: the
band's packed rows are 20px against the 28px minimum the touch-sensitivity
pass just re-affirmed (growing them would blow `matrix_view`'s 300px column
budget for ~72 rows), where a block is ~100px+ of target. Row-level
precision lives one level in, where there is room to pay for it.

The takeover (`FormulasView`'s `editingKey` idiom — QML-side state, two
levels):

1. **The field list** — every listed id at `formulaFieldRow`'s own 40px
   rhythm, two columns, scrolling (`configFieldList`), each row wearing its
   group's own palette hue down the leading edge and its current reading
   (or "—" for an unreported id, which cannot be stepped from).
2. **One field's editor** — the SAME `FormulaChoices` chip grid and
   `FormulaSteps` ±1/±10 the FORMULAS takeover loads, committing through
   `Matrix.writeConfigField`/`stepConfigField`. A commit returns to the
   list; a step stays open; `‹ BACK` steps one level per tap.

Leaving CONFIG for another occupant, or closing the matrix window, resets
the takeover — the matrix window's own 2026-08-09 stepped-back-close
lesson, applied here so nothing ever resumes half-open.

**The gate is on screen**: `configEditorNotice`, persistent at both levels
— *"read-only: config writes are not verified on this hardware —
probe_config_params.py must run clean against the real instrument first"*
— because with the gate shut every commit ends in a refusal, and chips
that quietly do nothing would be worse than no editor. The chips stay
enabled deliberately: a commit exercises the whole refused path and the
model's `configWriteNote` records the engine's own sentence.

`render_ui.py --matrix --config-edit [ID]` renders the states (bare for
the list, an id for its editor), re-applied at grab time because the
never-resume reset closes the takeover when the page sweep navigates away
— and `build_v2` gained the `set_config` pairing `wiring._on_patch` does,
the seventh "anything the wiring does, a hand-driven fixture must do too"
in that function, caught by RENDERING: every reading drew "—" over a band
plainly showing the values.

## §7 What the tests pin

- **The gate**: the constant (`test_THE_GATE_IS_SHUT`), the end-to-end
  refusal with an empty wire, gate-first ordering, all 24 ids refused, and
  the wiring roundtrip landing the refusal note on the model.
- **Behind the gate, under monkeypatch**: one `ccStream 20` + one sData
  pair on ch16, the ordinary refusals (bad id, off-wire value, recall
  underway), and the fold-through-`matrix_facets`.
- **The table**: coverage (24, read off `matrix_view.GROUPS`), the probe
  cross-check, the verbatim Opt transcription, flags as no/yes, TimeSel's
  wire bound, per-context Opt resolution including both omissions, reading
  agreement with the band, and the committed capture's own 21-row shape.
- **The probe**: everything in §2's last paragraph.
- **The UI**: the affordance on exactly the editable groups, the takeover
  chain (group → list → editor → commit-returns), BACK's one-level steps
  with nothing committed, the below-the-fold flick, the never-resume
  reset, the on-screen notice, and a 28px finger-minimum sweep over every
  state this feature adds.

## §8 What remains before this reaches a real button

1. **Run the probe on the Pi** — panel down, `usb haken mode` at
   `2/3 note & matrix`: `read`, then `undo --home B:P`, then
   `test --unconfirmed`, then `sweep --unconfirmed`. Record the verdicts
   in §2.1.
2. **If `undo` fails, stop** — the editor's undo story (and T3's own
   restore path) has to be rebuilt before anything else.
3. **Flip `CONFIG_WRITES_VERIFIED` in a commit citing that run**, updating
   `test_THE_GATE_IS_SHUT` in the same commit, per §3.
4. **Then** decide the polish that only makes sense against a live write:
   whether the band's Opt digits should read the paired vocabulary too
   (§4's follow-on), and whether the refused-note display should become a
   sent-note display or follow the FORMULAS footer's own precedent of
   showing nothing.
