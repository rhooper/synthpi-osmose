# A formula editor, reachable from the matrix page — 2026-08-06

## What was asked, verbatim

> "design a formula editor that is accessible from the matrix page - so
> formulas can be managed independently of their assignment. draw connection
> wires for the matrix modules. if there is a connection between rows, we'll
> want to show that somehow too. the value popup for formula is overcrowded."

That is **five pieces of work**, and this document is a design for two of
them, in dependency order:

1. **A formula editor, reachable from the matrix page, that manages formulas
   independently of their assignment to a cell.** — covered here, Part B.
2. **The protocol groundwork the editor's full field list needs** — three
   formula ids that are still undecoded (`idNegW`, `idShapeW`'s other
   overload, `idBlMacForm`/`idSWMacr`'s base) — covered here, Part A.
3. Connection wires drawn on the MODULES graph
   (`docs/superpowers/specs/archive/2026-08-05-modular-matrix-editor-design.md`).
4. A visualisation of row-to-row chains — the same concept
   `patch_points.chains()` (`osmose/core/patch_points.py:622-638`) already
   computes and nothing on screen currently draws.
5. De-crowding the formula value popup — `MatrixPointBand.qml`'s picker, the
   surface `patch_points.value_palette()` feeds
   (`osmose/core/patch_points.py:1122-1179`).

**Pieces 3, 4 and 5 are deliberately out of scope for this document** — §6
says why each is deferred rather than designed away, so a reader does not
wonder where they went. They get their own specs later.

---

## 1. Scope decisions, in the order they were made

These were confirmed section-by-section with the owner. Each is stated with
its reasoning, because a future reader needs to know WHY the shape is what it
is, not only what it is.

### 1.1 Genuinely writable, not read-only

Every formula surface built so far — the MATRIX band's `FORMULA` button, the
extraction of `FormulaFace.qml`, the MODULES drill-in
(`docs/superpowers/specs/archive/2026-08-05-modular-matrix-editor-design.md` §3.4) —
has been deliberately read-only. `docs/EAGANMATRIX_FORMULAS.md`'s own words:
*"every formula the panel can reach is one a cell DOES name... the probe's
refusal is the panel's refusal too"*
(`docs/EAGANMATRIX_FORMULAS.md:47-52`), and
`tests/test_formula_read.py::test_nothing_here_can_write_a_formula` pins it
(`tests/test_formula_read.py:466-480`).

This design reverses that, using the exact write path
`scripts/probe_formula.py` already proved. **FORMULAS ARE WRITABLE,
MEASURED 2026-08-04** — `docs/EAGANMATRIX_FORMULAS.md`'s F4 rung: a
stream-19 poke lands and moves exactly the id it names, no collateral, and a
recall restores the baseline exactly (`docs/EAGANMATRIX_FORMULAS.md:17-21`).
The write itself is `haken.poke(haken.Stream.FORM_POKE, poke_id, value)`
(`osmose/wire/haken.py:762-771`), sent as `cmd_write` already sends it
(`scripts/probe_formula.py:444-448`). The cursor
(`ccFormSel`) does **not** survive a recall
(`docs/EAGANMATRIX_FORMULAS.md:13`, F1c) — see §5's UI requirement.

### 1.2 In-use formulas are editable too, with a persistent warning rather than a refusal

`probe_formula.py` currently **refuses** to write to a formula the loaded
patch is actively using — it only experiments on formulas the patch does not
reference (`scripts/probe_formula.py:420-434`, the `used` set built
from `patch_points.points(before.cells)`). There is no hardware evidence yet
for what happens rewriting an in-use formula's configuration while it is
driving live sound; `docs/EAGANMATRIX_FORMULAS.md`'s own words: *"A write
into a formula the patch DOES use is untested and the probe **refuses**
it"* (`docs/EAGANMATRIX_FORMULAS.md:67-68`).

**The owner explicitly chose to allow it anyway, with a clear on-screen
warning, accepting that live hardware testing is needed to find out what
actually happens.** Stated plainly: **this is a real, currently-unverified
risk the owner has knowingly accepted.** The implementation plan — not this
spec — needs an early live-hardware verification step: writing to an in-use
formula's least-impactful field first (candidate: a per-axis multiplier,
`idMultX`/`Y`/`Z` — see §7) while listening/watching for any adverse device
behaviour, before the editor ships with this capability enabled by default.

A recommended (not fixed) wording for the warning: *"this formula is in use
— changing it may affect the current sound."* Exact wording is a
plan/QML-time detail — see §7.

### 1.3 Editable scope includes fields not yet decoded

`FormulaFace.qml` / `patch_points.formula_readout()` / `dump.py`'s
`FORMULA_CONFIG_IDS` today decode: `idFormOp` (operator), `idBlend` (blend),
`idMultX`/`idMultY`/`idMultZ` (per-axis macro assignment + multiplier), and
W's own chain (`idSgW` shape, `idMultW` multiplier, `idHeightW`
height/contribution) — the full list is `osmose/wire/dump.py:402-411`
(`FORMULA_CONFIG_IDS`).

Deliberately left undecoded, per `dump.py`'s own comment
(`osmose/wire/dump.py:371-401`) and `docs/EAGANMATRIX_FORMULAS.md` §9 /
`TODO.md:958-972`:

- `idNegW` (13) — the sign for `idHeightW`'s −1.00..1.27 range.
- `idShapeW` (50)'s OTHER overload — it is used for something else
  elsewhere in the protocol and the enumerators collide.
- `idBlMacForm` (68) / `idSWMacr` (67) — which macro or formula the blend
  and the W-scale respectively read; the base is unproven (ambiguous
  whether these are macro-relative or formula-relative addresses).

**The owner chose to decode these BEFORE building the editor's full field
list, so the editor can expose the whole formula rather than a subset.**
That is Part A of this document.

---

## 2. Problem statement — why a standalone, writable editor is a real gap

Every entry point into a formula that exists today shares one property: **it
requires first selecting a CELL that happens to hold a formula reference.**

- The MATRIX band's `FORMULA` button reads the block for whichever cell is
  currently selected, gated on that cell naming a formula
  (`MatrixPointBand.qml:25`, `:348-408`).
- The MODULES drill-in opens the identical face from a module's port, again
  only reachable by first tapping through to a port that holds a formula
  value (`docs/superpowers/specs/archive/2026-08-05-modular-matrix-editor-design.md`
  §3.4).
- `FormulaFace.qml` itself takes a `selector` its caller must already know —
  it "has no opinion about WHERE its caller's selection lives"
  (`osmose/qt/qml/Osmose/FormulaFace.qml:22-24`) precisely because every
  caller so far reaches it via a cell.

So today, asking "what does formula G do" when no cell on screen currently
names G means: scroll or navigate the grid until a cell holding G is found,
select it, then read the band. There is **no way to browse the 44 formulas
directly** — no list, no way to open formula G's face without first finding
a cell that references it. That is exactly the gap the owner named:
*"formulas can be managed independently of their assignment."* A formula in
this protocol is not a property of a cell — it is a standalone resource 44
cells can each point at (`docs/EAGANMATRIX_FORMULAS.md` §2: *"one refresh
gives one formula"*, the cursor is independent of any cell) — and every
existing surface treats it as if it were only reachable through one.

The second half of the gap is the read/write asymmetry described in §1.1:
even once a formula is found, nothing on this panel can change it. Combined,
the two gaps mean a formula today is something the panel can show you, by
accident of which cell you tapped, and never something you can go find and
change.

---

## 3. What already exists to build on

| what | where | what it gives this design |
|---|---|---|
| The face's current fields and read mechanism | `FormulaFace.qml` (`osmose/qt/qml/Osmose/FormulaFace.qml`) | Letter/name, operator + expression, W's own drive chain, X/Y/Z axis rows with macro + multiplier, blend — extracted from `MatrixModuleBox.qml` so the grid and MODULES share one implementation (`FormulaFace.qml:1-9`). Currently marked READ-ONLY in its own header comment (`:11-16`) — see §5's requirement to rewrite that comment, not silently contradict it. |
| The proven write path | `scripts/probe_formula.py` `cmd_write` (`:401-465`); `haken.poke()` (`osmose/wire/haken.py:762-771`) | The exact stream-19 poke this editor sends: `ccStream 19` then one `sData(id, value)` pair, no `StreamEnd` needed for a poke stream (`haken.py:765-766`). The refusal-on-in-use logic at `probe_formula.py:420-434` is the pattern §1.2's warning gate reuses (inverted: warn, don't refuse). |
| The 44-formula enumeration | `patch_points.value_palette()` (`osmose/core/patch_points.py:1122-1179`), the two `FORMULA`/`FORMULA ′` rows built at `:1173-1177` | 22 letters (`FORMULA_A`..`FORMULA_A`+21) per bank, two banks (A..V and A′..V′), already named through `short_value_name()`/`value_name()`. This is the existing enumeration of all 44 letters/names — reused rather than reinvented for the browsable list (§5). |
| The decode boundary | `dump.FORMULA_CONFIG_IDS` / `dump.formula_config()` (`osmose/wire/dump.py:402-426`); `patch_points.formula_readout()` (`osmose/core/patch_points.py:437-524`) | The current 8-id decode (§1.3) and the exact "absent, not defaulted to 0" discipline (`dump.py:414-423`) any new Part A field must keep. |
| The in-use lookup | `patch_points.points()` (`osmose/core/patch_points.py:548-592`), `patch_points.formula_selector()` (`:385-401`) | `Point.value` **is** the raw `ccMatVal` a cell holds, and for a formula cell that value **is** the selector `ccFormSel` takes (`formula_selector()`'s own docstring: *"THE CELL'S VALUE **IS** THE SELECTOR"*, `:388-389`). So "is formula N in use, and by which cell(s)" is answerable today by filtering `Matrix.points` for points whose `formula_selector(value) == N` — no new protocol read, a filter over data already on screen. |
| The cursor mechanism, unchanged | `Engine.request_formula()` (`osmose/core/engine.py:1981-2010`); `Matrix.formula` (`osmose/qt/models/matrix.py:1080-1109`); `Matrix.beginFormulaDetail()`/`cancelFormulaDetail()` (`osmose/qt/models/matrix.py:900-920`) | Sends `ccFormSel` then `configToMidi`, attributed by the device's own echo. This is what selecting WHICH formula to read still goes through — see §5's explicit statement that this is unchanged. |

---

## 4. Part A — protocol research

**Scope**: decode `idNegW` (13), `idShapeW`'s (50) other overload, and
resolve `idBlMacForm` (68) / `idSWMacr` (67)'s base.

**Methodology**: the same approach already proven for the operator/blend/
W-chain decode (`docs/EAGANMATRIX_FORMULAS.md` §9; `dump.formula_config()`'s
own docstring, `osmose/wire/dump.py:414-423`). Transcribe candidate meanings
from `ref/derived/Haken Editor 1052/HE/User Guides/HakenMidi.h` — the
ASCII-safe derived copy, per this project's own trap: *"THE VENDOR'S
`HakenMidi.h` IS NOT UTF-8, AND `grep` RETURNS NOTHING FOR IT WITHOUT SAYING
WHY"* — never grep the original directly. Cross-reference candidate readings
against the existing formula corpus (`docs/HAKEN_ARCHIVE_CORPUS.md`'s 529
factory presets, decoded, and the fixtures already captured for the
operator/blend decode — `tests/fixtures/config-dump-with-formulas-the-analog.json`,
`tests/fixtures/config-dump-fat-model-d.json`) for internal consistency,
THEN verify with live hardware — **the owner confirmed the Osmose is
reachable via the Pi's own connection right now**, so live verification is
available for this work, not deferred to a later phase.

**Safety posture — the SAME posture the earlier decode work used, and
DELIBERATELY STRICTER than the shipped editor's own eventual policy (§1.2)**:

- **Read-only probing first.** Watch `ccFormSel`-cursored reads of KNOWN
  formulas across a range of real presets to see what these three fields'
  raw values are — the same shape as `probe_formula.py`'s `read`/`sweep`
  rungs, which send only a selector and a dump request.
- **Any WRITE experiment during decode work must target a formula NOT used
  by the loaded patch** — `probe_formula.py`'s existing `used` guard
  (`:420-434`), unmodified. This is narrower than §1.2's editor policy on
  purpose: the decode work is exploratory and stays conservative even
  though the shipped editor later will not. Do not relax this guard to do
  Part A's research; the research needs no in-use write at all.

**The ambiguity, stated precisely as the open question the research must
resolve:**

- **`idShapeW`'s other overload.** The id is documented as "accessory for
  `idSgW`: select delay tap# or sg shape" (`docs/EAGANMATRIX_FORMULAS.md`
  §3, id 50) — when `idSgW` is `wDelay` it is a delay tap number, otherwise
  an sg shape, and the header's own enumerators collide (`wLastTap` and
  `wPulseEnd` are both 3; `osmose/wire/dump.py:379-383`). The research
  question is WHICH of the two contexts a given block is in — readable off
  `idSgW`'s own value in the SAME block, since it "must precede idHeightW"
  and by extension precedes any reading of `idShapeW` — and how to encode
  that context-dependence in `FORMULA_CONFIG_IDS`/`formula_config()` so a
  caller reading `idShapeW`'s value gets the right vocabulary rather than
  a single collapsed one.
- **`idBlMacForm`/`idSWMacr`'s base.** Not yet established whether a given
  raw value addresses a macro number or a formula letter (or, per
  `idBlMacForm`'s own header text, "macro 0..95 or formula 0..44" —
  `docs/EAGANMATRIX_FORMULAS.md` id 68's row — a THIRD ambiguity nested
  inside the base one: which of macro-space or formula-space it is
  addressing, on top of which zero-point that space starts from). The
  research needs to determine this, likely by writing a probed value and
  observing which of "macro N changed" or "formula X selected" actually
  happened — `docs/EAGANMATRIX_FORMULAS.md` §7's experiment 4 already
  names the concrete test (set a formula's W scale to macro **m7**
  explicitly in the Haken Editor, refresh, read `idSWMacr`: 7 means it
  shares `idXMacr`'s numbering, 6 means it is zero-based) — a live,
  in-use-formula-avoiding write experiment, per the safety rule above.

**Output of this research**: an extension to `dump.FORMULA_CONFIG_IDS`/
`formula_config()` exactly the way the operator/blend/W-chain decode
extended it (`docs/EAGANMATRIX_FORMULAS.md` §9's own "shape of the change,
end to end" — `dump.formula_config()` → `events.FormulaRead.config` →
`engine._note_formula()` → `patch_points.formula_readout()` →
`Matrix.formula` → `FormulaFace.qml`), PLUS new fields on
`patch_points.formula_readout()`'s returned dict, PLUS new rows in
`FormulaFace.qml` (or its successor — Part B §5 discusses whether the face
itself changes shape) presenting them, matching the existing pattern
precisely: named through `matrix_names.FORMULA_VALUES` where the header
enumerates densely from zero, absent/`""` rather than invented where a
block does not carry the id — `patch_points.formula_readout()`'s own
docstring states this discipline (`osmose/core/patch_points.py:454-459`,
`:466-480`) and it must not be relaxed for the new fields.

**Partial success is an explicitly acceptable outcome.** Part A might not
fully resolve every ambiguity — `idShapeW`'s collision or `idBlMacForm`/
`idSWMacr`'s base may turn out to need more than one live session to pin
down, the way `idSWMacr`'s base has already sat open since §5 of
`docs/EAGANMATRIX_FORMULAS.md` was written 2026-07-31. The editor (Part B)
should ship with whatever Part A DID resolve rather than waiting
indefinitely for all three. Whatever remains unresolved stays read-only/
absent in the editor, exactly as it is in `FormulaFace.qml` today (§5).

---

## 5. Part B — the editor itself

### 5.1 Entry point

**Recommended: a new FORMULAS view inside `PatchDetail.qml`, as the 3rd
segment of its internal strip.**

Today that strip carries exactly three segments — `viewChoices`:
`patch`/"PRESET", `points`/"MATRIX", `matrix`/"CONFIG"
(`osmose/qt/qml/Osmose/PatchDetail.qml:288-298`) — at 72px each
(`:460`, with the comment recording that width's own history: "88, down
from... cut when a fourth segment (INFO) arrived... 72 DELIBERATELY STAYS").
INFO is **not** in this strip today; it is reached from the preset panel's
own button, beside `PATCH` (`PresetPanel.qml:222-234`,
`docs/superpowers/specs/archive/2026-08-03-matrix-editor-interaction-design.md`'s
postscript: *"INFO is the preset panel's own button, just under PATCH"*).

**This spec assumes the companion navigation redesign
(`docs/superpowers/specs/archive/2026-08-06-global-nav-design.md` — referenced by
name; it may or may not exist yet when this document is read) lands first
or alongside this one.** That redesign is expected to remove MATRIX
(`points`) from `PatchDetail`'s internal strip — promoting it elsewhere in
the panel's navigation — leaving PRESET (`patch`) and CONFIG (`matrix`).
FORMULAS then becomes the natural 3rd segment, **restoring the strip to
three entries** rather than growing it.

**If the nav redesign does NOT land first**, the fallback is explicit:
FORMULAS becomes a **4th segment** alongside today's PRESET/MATRIX/CONFIG
(not a 5th — INFO, verified above, is already outside this strip). This
still works, but crowds the strip further: three 72px segments plus gaps
already consume a width this project cut once under pressure
(`PatchDetail.qml:450-459`), and a fourth narrows the margin for whatever
comes next. **The RECOMMENDED path is coordinated with the nav redesign,
but the formula editor's OWN design does not strictly require it** — either
way, FORMULAS is one more `viewChoices` entry and one more
`ViewState.detailView === "formulas"` guarded section, the same shape the
other three already are.

**AMENDED 2026-08-06, at implementation: `PatchDetail.qml` does not exist any
more, and neither does `ViewState.detailView`.** This section's own
"lands first or alongside" framing anticipated ONE nav redesign — the MATRIX
promotion this section describes above. A SECOND, independent consolidation
landed the same day (the owner's own words: "INFO will contain the tabs from
PATCH and INFO, and the extra link from the osmose logo to the INFO tab
contents can be removed") and retired `PatchDetail.qml` entirely: PRESET and
CONFIG folded into `InfoView.qml`, full-screen, alongside a new DIAGNOSTICS
tab. Part B's implementation was built on a branch that forked before either
redesign landed, so its own diff still targeted `PatchDetail.qml`'s (already
stale) strip and `DETAIL_VIEWS` — and had to be re-homed by hand onto
`InfoView.qml`/`INFO_VIEWS` afterward, rather than merged. **What survives
from this section is the REASONING, and it transposes directly**: FORMULAS
is "one more `viewChoices` entry and one more... guarded section, the same
shape the other three already are" — read `InfoView`'s own DIAGNOSTICS/
PRESET/CONFIG for "the other three," and `ViewState.infoView === "formulas"`
for the guard. The width argument resolved in FORMULAS' favour without any
of §5.1's own gymnastics: `InfoView`'s tab strip carries none of
`PatchDetail`'s hero-row buttons (VERIFY/HELP/PARK/ADD/RESET all moved to
`MatrixPage.qml` before this tab was ever built), so the plain 72px segment
every other tab uses fits FORMULAS with no trimming anywhere. See
`viewstate.INFO_VIEWS`'s own docstring for the final, current account.

**AMENDED AGAIN, 2026-08-06, HOURS AFTER THE FIRST AMENDMENT: FORMULAS LEFT
`InfoView` TOO, for `MatrixEditor.qml`'s own corner toggle.** Not a third
nav redesign this document failed to anticipate — the SAME owner request
that moved CONFIG off `InfoView` alongside it: both had grown into
occupants of the kind of rectangle the grid already swaps its own content
for (the value picker, the help view, ADD SOURCE, the gated MODULES
prototype), which neither DIAGNOSTICS nor PRESET is, and reaching either
one meant leaving `points` — the one page on this panel that can WRITE to
the instrument — for a page that could not, then leaving again to get
back. `viewstate.INFO_VIEWS` is back down to `("diagnostics", "patch")`,
its shape before this section's own work ever began; `Matrix.infoMode`
(`"grid"`/`"config"`/`"formulas"`) replaces `ViewState.infoView ===
"formulas"` as the guard the previous amendment named. **What survives
AGAIN is the reasoning, one level further transposed**: FORMULAS is still
"one more... guarded section, the same shape" something else already is —
read `MatrixEditor.qml`'s existing GRID/MODULES toggle for "something
else," now grown into a four-state cycle (GRID -> CONFIG -> FORMULAS ->
(MODULES, if `Ui.modulesEnabled`) -> GRID) rather than the two-state pair
it was. §5.2 through §5.6 below are UNCHANGED by this move — `FormulasView.
qml` itself carried over with no edits to the file, only its anchor — and
every "on `InfoView`" below should be read as "on `MatrixEditor.qml`'s
FORMULAS occupant," the same substitution the previous amendment asked
for and for the identical reason: what survives a re-homing is what a
component IS, not which screen happens to be drawing it. See
`osmose.qt.models.matrix.INFO_MODES`'s own docstring for the current,
final account, and CLAUDE.md's "GLOBAL NAVIGATION" section for the fuller
narrative including CONFIG's own parallel move.

### 5.2 Content — the browsable list

**A list of all 44 formulas (A through V, and A′ through V′ — 22 each, two
banks), independent of any cell selection.** This is the core of "managed
independently of their assignment": contrast explicitly with today's only
entry points (§2) — the MATRIX band's `FORMULA` button and the MODULES
drill-in — both of which require first selecting a CELL that happens to
hold a formula reference.

Reuse `patch_points.value_palette()`'s existing FORMULA/FORMULA′ rows
(`osmose/core/patch_points.py:1173-1177`, the two-bank loop building the
`V.FORMULA_A`/`V.FORMULA_A_PRIME` ranges through the shared `cell()` helper
at `:1134-1154`) as the enumeration of all 44 letters/names — **do not
re-invent the letter-naming.** The list needs no new naming table: every
letter, its short name and its palette colour category are already
computed there for the picker's own swatches.

### 5.3 The face — selecting a formula opens it

Selecting a formula from the list opens its face, reusing `FormulaFace.qml`'s
existing layout (letter/name, operator + expression, W's own chain, the
X/Y/Z axis rows, blend), extended with Part A's new fields where Part A
resolved them.

**No longer strictly read-only.** `FormulaFace.qml`'s own header comment
states, in full: *"READ-ONLY, LIKE THE BAND'S OWN ONE-LINE SUMMARY IT SITS
BESIDE... there is no control on this face that sends anything, and none
should ever be added"* (`FormulaFace.qml:11-16`). **This design REVERSES
that sentence.** The reversal must be a conscious, visible decision in the
code, not a silent edit: `FormulaFace.qml`'s own header comment (or its
successor component's, if the face is split into a read-only variant for
the grid/MODULES entry points and a writable variant for this editor — an
implementation-time choice, not fixed here) must be rewritten as part of
implementation to state plainly that it is now writable from the FORMULAS
view and still read-only everywhere else it is embedded. **A comment that
lies is worse than no comment.**

**What's editable vs. read-only within the face**, per §1.3's decision:
every DECODED field becomes editable once Part A's research lands for it —
operator, blend, per-axis macro assignment + multiplier, W's shape/
multiplier/height, plus whatever Part A resolves for `idNegW`/`idShapeW`'s
other meaning/`idBlMacForm`-`idSWMacr`. Anything Part A does not manage to
resolve stays read-only/absent, exactly as today (§4's "partial success" is
an acceptable outcome here too — the editor ships with whatever fields are
decoded, not fewer, not none).

**Selecting WHICH formula to read/write still goes through the same
`ccFormSel` cursor mechanism already used today** — `Matrix.formula`,
`Engine.request_formula()` (§3's table). This is UNCHANGED by this design;
only the ENTRY POINT (a standalone list vs. a cell-selection-gated button)
and the WRITABILITY change. Stated explicitly so a reader does not think
the underlying read mechanism is being redesigned.

### 5.4 The in-use warning

When the formula selected in the browsable list IS referenced by the
currently loaded patch — knowable, per §3's table, by filtering
`Matrix.points`/`patch_points.points()` for any point whose
`formula_selector(value)` equals the selected formula's own number, the
same identity `probe_formula.py`'s refusal already uses
(`patch_points.py:385-401`, `probe_formula.py:416-434`) — show a clear,
**persistent** warning on the face.

**Persistent, not a one-time dismissible dialog.** The owner's words were
"a clear warning," and given the formula could be edited over several
interactions within one visit to the face, a persistent marker is safer
than a one-shot confirm that could be scrolled past or forgotten between
edits. Recommended wording: *"this formula is in use — changing it may
affect the current sound"* (exact wording is an implementation-plan/QML
detail — §7). Recommend citing WHICH cell(s) use it, by row/column or by
their display names, reusing whatever naming `patch_points.points()`
already provides (`Point.source`/`Point.target`,
`patch_points.py:220-225`) — a warning that only says "in use" without
saying by what is less actionable than one that names the cell.

### 5.5 The write path

**Uses the SAME stream-19 poke `probe_formula.py` already proved** — do not
design a new protocol mechanism. `haken.poke(haken.Stream.FORM_POKE,
poke_id, value)` (`osmose/wire/haken.py:762-771`) is the whole of it: one
`ccStream 19`, one `sData(id, value)` pair, no `StreamEnd` for a poke
stream. This design's job is to expose that existing wire path through the
panel's UI, not to invent a new one.

**No device acknowledgement exists for this write** — same as every other
write in this protocol (`CLAUDE.md`'s "THE MATRIX SELECTION IS THE ONLY
THING IN THIS PROTOCOL THAT ANSWERS" trap). **The UI must say "sent," never
"done" or "confirmed,"** matching `Matrix.writeNote`'s existing honest-verb
convention: *"`sent` and `confirmed` are different words on purpose: the
instrument acknowledges nothing, so 'sent' is the honest end of an
unverified write and a control that said 'done' would be claiming a fact
nobody has"* (`osmose/qt/models/matrix.py:661-670`).

### 5.6 The recall-is-the-undo requirement

**A recall is the only undo, and this must be visible in the UI.**
`CLAUDE.md`'s own trap: *"FORMULAS ARE WRITABLE, MEASURED 2026-08-04 — and a
recall is the undo. A stream-19 poke moves exactly the id it names, and the
cursor does NOT survive a recall."* The underlying measurement is
`docs/EAGANMATRIX_FORMULAS.md`'s F1c/F3 rungs (`:13-14`): the cursor's echo
reads `None` after a recall (F1c), and all 79 ids come back identical, id for
id (F3). Recommend the face show a persistent note to this effect once any
edit has been sent this session —
something like *"changes last until the next recall"* (exact wording is an
implementation detail — §7). Do not leave this as an assumption the user has
to already know from having read `CLAUDE.md`.

### AMENDMENT, 2026-08-09 — §5.4's sentence, §5.5, and §5.6 all removed from the FORMULAS page display

The owner's own words: *"'this formula is in use...' can be removed"* and
*"[the write status/recall note lines] are unnecessary and take up
valuable vertical space."* Once the page went two columns
(`docs/superpowers/specs/archive/2026-08-07-matrix-window-declutter-design.md`'s
own §9, added the same week — that document carries the CONFIG/FORMULAS
budget this page shares), the three-line footer this section recommended
was costing more of that budget than the fact it carried was worth to the
owner, using the page daily.

**What stayed, and why**: §5.4's SECOND sentence — "used by," naming the
cells — survives alone, because it is the ACTIONABLE half: it says WHERE
the risk is, where the removed first sentence only said THAT there was
one. Recoloured to full-opacity `Theme.alert` (bright red, was 0.75 as a
secondary line under a bolder one that no longer exists) and bottom-
justified with a 1px gap.

**What left the DISPLAY but not the MODEL**: §5.5's write status
(`Matrix.formulaWriteNote`) and §5.6's recall note are both gone from this
page's QML entirely, but neither requirement this section argued for was
retracted — `Matrix.formulaWriteNote`/`formulaWriteState`/
`formulaEverWritten` and the engine's own honest "sent — the Osmose
acknowledges nothing" wording are UNCHANGED in the model, exactly the
precedent `CLAUDE.md`'s own "THE DSP LOAD BAR" entry already set (decode
stays, display goes). §5.5's own requirement — "the UI must say 'sent,'
never 'done'" — is still true of the wording itself; there is simply no
current on-screen consumer of it. If a future view wants to show it again,
the model already carries everything needed; this is a display decision,
not a retraction of §5.5/§5.6's own reasoning about what is TRUE of a
formula write.

`RELEASES.md`'s 2026-08-09 "FORMULAS goes two columns, sheds two footer
lines, and gets a real value editor" section carries the full account,
including a `Text.height` bound to its
own `implicitHeight` binding loop this pass ran into and fixed (a plain
`Item` wrapper with a fixed 16px height, not derived from the Text's own
layout, is what collapses correctly when nothing is in use).

---

## 6. Explicitly out of scope for this document

Three of the five pieces named in the owner's ask are deliberately not
designed here:

- **MODULES connection wires** (piece 3) — drawing bezier cable lines on the
  MODULES graph is a rendering question for
  `docs/superpowers/specs/archive/2026-08-05-modular-matrix-editor-design.md`'s own
  scope; `MatrixModules.qml`'s own header comment already names "NO BEZIER
  CABLE LINES between source and destination" as a stated cut, with its
  reason (a port's dot rings coral instead, stating the same fact without
  needing stable pixel positions for a curve — `MatrixModules.qml:27-34`).
  It gets its own spec because it is a MODULES rendering problem, not a
  formula-editor problem, and mixing the two would make either document
  harder to review on its own.
- **Row-to-row chains visualisation** (piece 4) — `patch_points.chains()`
  (`osmose/core/patch_points.py:622-638`) already computes which
  oscillator/filter blocks a preset both feeds and reads back from; nothing
  on screen currently draws it. It is deferred because it is a separate
  rendering surface (most likely the MODULES graph or the molecule/chain
  screensavers' own territory — `MoleculeSaver.qml`) with its own layout
  questions, not a fact about formulas specifically.
- **De-crowding the formula value popup** (piece 5) — `MatrixPointBand.qml`'s
  picker, fed by `patch_points.value_palette()`
  (`osmose/core/patch_points.py:1122-1179`), is a layout problem about the
  EXISTING picker's own budget (44 formula swatches plus AXIS/CONSTANT/
  FRACTION rows in one panel) and is orthogonal to whether formulas can be
  browsed and edited independently — the new FORMULAS view this document
  designs does not touch the picker at all, and de-crowding it is real work
  that deserves its own design pass rather than a side effect of this one.

None of the three is designed away — each is a real, separately-scoped
piece of the owner's original ask, deferred here only because bundling all
five into one document would make each harder to review.

---

## 7. Open questions / recommendations requiring plan-time confirmation

- **Exact warning wording** (§5.4) — *"this formula is in use — changing it
  may affect the current sound"* is a recommendation, not a fixed string.
  Confirm at plan time, alongside which colour it should wear
  (`Theme.alert`, `osmose/qt/qml/Osmose/Theme.qml:200`, is this project's
  existing alert-state colour and the natural candidate).
- **Exact "changes last until recall" wording** (§5.6) — likewise a
  recommendation, not fixed.
- **Whether `patchButton`-style sizing applies to any new UI here.** If the
  nav redesign does not land and FORMULAS is instead reached from the
  preset panel rather than the `PatchDetail` strip, `PresetPanel.qml`'s
  existing `patchButton` (76×30, `PresetPanel.qml:222-234`) is the sizing
  precedent to match — confirm at plan time which entry point is actually
  built, since §5.1's two paths (strip segment vs. preset-panel button)
  have different sizing precedents to follow. RESOLVED, per §5.1's own
  amendment: neither path — FORMULAS is a plain 72px `InfoView` tab segment,
  the same shape DIAGNOSTICS/PRESET/CONFIG already are, so `patchButton`'s
  sizing was never relevant. SUPERSEDED AGAIN hours later the same day, per
  §5.1's SECOND amendment: FORMULAS left the 72px `InfoView` segment too,
  for `MatrixEditor.qml`'s own corner toggle — see that amendment. (The
  corner-toggle design doc itself was removed 2026-08-11 along with the
  toggle it describes; git history has it.)
- **What the first live-hardware verification write should target.** §1.2
  names a per-axis multiplier (`idMultX`/`Y`/`Z`) as the CANDIDATE
  least-impactful field — confirm this choice at plan time, alongside
  which formula/preset to test against and who is at the instrument to
  listen for it.
- **Whether the face splits into read-only and writable variants, or stays
  one component gated by context.** §5.3 raises this as an implementation
  choice without resolving it — either shape satisfies this design's
  requirements, and the choice should be made at plan/implementation time
  against whatever is simplest to keep the grid/MODULES entry points
  honestly read-only while the new FORMULAS view is honestly writable.
- **Whether Part A's research (§4) needs to complete before Part B's build
  starts, or the two can proceed in parallel with Part B initially shipping
  only the fields decoded today (§1.3's existing 8) and growing as Part A
  lands.** This document does not fix an ordering; it is a plan-time
  scheduling question, not a design one — §4 and §5.3 both already state
  that partial decode is an acceptable, shippable state.

---

## 8. Testing notes

- **`tests/test_formula_read.py::test_nothing_here_can_write_a_formula`
  (`tests/test_formula_read.py:466-480`) will need to change in SHAPE, since
  the premise it pins — "the whole read path must put no `ccStream` on the
  wire at all, in any state" — is being reversed for the new FORMULAS view
  specifically.** It should not be deleted or weakened wholesale: the grid's
  own `FORMULA` button and the MODULES drill-in must stay exactly as
  read-only as they are today (§5.3), so the existing test's assertion
  likely needs to become scoped to those two entry points, with a NEW test
  asserting the opposite — that the FORMULAS view's write path DOES put a
  `ccStream 19` on the wire, and only when explicitly committed. This
  document does not rewrite that test; it flags precisely which existing
  test's premise is affected and how, per the brief's own instruction.
- **A new test needs to cover the in-use warning's gate** (§5.4) — that
  selecting a formula referenced by `Matrix.points` shows the warning and
  selecting one that is not referenced does not, mirroring the existing
  coverage of `probe_formula.py`'s `used` guard
  (`scripts/probe_formula.py:420-434`) but at the panel level rather
  than the probe-script level.
- **A new test needs to cover the "sent, not confirmed" wording** (§5.5),
  the same discipline `Matrix.writeNote`'s own tests already hold the grid
  to.
- **A new test needs to cover the recall-clears-cursor note** (§5.6) —
  that the persistent "changes last until recall" marker appears after a
  write is sent this session and is not shown before any write has
  happened.
- **Part A's decode work needs the same test shape the operator/blend/
  W-chain decode got**: a decode-level test off the real capture fixtures
  (`tests/test_formulas.py::test_the_config_ids_read_as_one_answer` is the
  precedent, `tests/test_formulas.py`), and readout/pixel-level tests in
  `tests/test_formula_read.py` for whatever new fields land on
  `FormulaFace.qml` (or its successor, per §5.3's open question).
- **The 44-formula list (§5.2) needs a test that its enumeration matches
  `patch_points.value_palette()`'s own FORMULA/FORMULA′ rows exactly** — 22
  entries each bank, same letters, same names — so the two can never drift
  apart the way the row/column tables once did before being unified
  (`CLAUDE.md`'s "STATED ONCE, AND THEY WERE NOT" note,
  `osmose/wire/haken.py:302-309`).

---

## See also

- `docs/EAGANMATRIX_FORMULAS.md` — the primary protocol reference for
  everything about how formulas work on this instrument; every claim above
  about what is measured, decoded or undecoded traces back to it.
- `docs/superpowers/specs/archive/2026-08-05-modular-matrix-editor-design.md` §3.4 —
  the face's own design origin, and where piece 3 (connection wires) belongs.
- `docs/superpowers/specs/archive/2026-08-03-matrix-editor-interaction-design.md` —
  the grid's own interaction design, including the picker (`value_palette()`)
  piece 5 (de-crowding it) will need to reopen.
- `docs/superpowers/specs/archive/2026-08-06-global-nav-design.md` — the sibling
  design this document's recommended entry point (§5.1) depends on; may not
  yet exist.
- `TODO.md`'s FORMULAS section — the ladder of measured/open questions this
  document's Part A extends.
