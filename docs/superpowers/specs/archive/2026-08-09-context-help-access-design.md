# Context-sensitive help access — the "?" chips and the aimed help view

2026-08-09. The design work happened FIRST, off-repo, as a published mockup
artifact — "Context-sensitive help — access mockups"
(`https://claude.ai/code/artifact/8cf2f759-6581-4544-b498-3317edb7bc54`),
which mocked three affordances (A1 a "?" chip beside its noun, A2 a labelled
button, A3 a long-press) against three transitions (T1 the existing help
occupant AIMED, T2 an anchored callout, T3 a held peek) at the panel's
native 1280x400, against the real chrome, and ended with a recommendation.
This document records what that recommendation was, what of it was BUILT,
what was deliberately not, and the two things the build measured that the
mockup could not have known.

## What the mockup recommended, verbatim in structure

**Build first: the "?" chip (A1) opening the aimed occupant (T1), in all
three contexts. One affordance shape, one transition, one dismissal — and
the dismissal is the one the owner just redesigned** (the matrix window's ×,
context-sensitive since earlier the same day). Concretely:

- **A1** — a "?" chip, the ADD "+" chip's own grammar ("a glyph is legible
  when it sits beside the noun it acts on"): 36x36 in the point band's
  cell-verbs group, level with FORMULA and MUTE; 32x32 in the formula
  editor's chrome lanes; never under the 28px finger floor the touch pass
  made scar tissue.
- **T1** — `beginHelp(topic)`: the EXISTING full-rectangle help view,
  opened scrolled to the topic and highlighting it. No new container, no
  new dismissal — CLOSE and × already work, and the picker-return
  mechanism generalises to "return to whatever help was entered from."
- **The topic keys are the contract**: the help wiki's own anchor ids
  (`#row-direct1`, `#col-oscfilf1`, `#macro-46-88`,
  `#formula-field-w_shape` — the wiki artifact's Integration page states
  them). On the panel the ids are keys into `help_entries()`; in a browser
  the same id is a wiki anchor. One contract, two renderers.
- **T2 — the anchored callout — REJECTED**, mocked to be judged: on a
  400px panel it opens over the very thing it explains, it is a third
  overlay grammar beside `Modal` and the grid-rectangle occupants, and its
  content is the occupant's own rows re-rendered — "three strikes, each
  one a rule this codebase already wrote down." Not built, per the mockup.
- **A2 kept, not extended**: the page cluster's HELP and the picker's HELP
  stay exactly as they are — page scope. A second labelled HELP-shaped
  button one group away would be two near-identical words at two scopes.
- **A3 + T3 (the long-press peek on choice chips) named "as accelerator",
  never the only door.** NOT BUILT in this pass — see "what was not
  built" below.

## What was built

### The topic contract (`osmose/core/patch_points.py`)

Every `help_entries()` row now carries a stable `topic` id and a `hit`
mark. Three derivation families, each in exactly one place so a chip and
the table cannot drift apart silently:

- **rows/columns** — `help_anchor(kind, name)` slugs the vendor's own
  display name (`Direct1` → `#row-direct1`), so the id can never disagree
  with what the grid shows. `_COLUMN_OF_TOPIC` is the reverse map (total
  over 0..60, collision-checked by import-time assert), because a column
  topic also has to AIM THE WINDOW — see below.
- **formula fields** — `#formula-field-<key>`, the `_FORMULA_FIELD_ROWS`
  key VERBATIM (underscores kept: `#formula-field-w_shape`), with an
  import-time assert that the help-note table and the field table hold the
  same keys.
- **fixed ids** — `#value-*`, `#page-*`, `#macro-*`, written on the
  `_topic` rows themselves.

Two NEW content groups, both transcription and never invention:

- **THE MACROS — who moves an axis** (left lane): the `0 / i..vi /
  m7..m90` split in the header's own words (via `_macro_choices` /
  `macro_label`), the measured 14-bit fraction-first form, the 11-of-596
  usage figure (`docs/LIBRARY_SURVEY.md`), and the 46/88 CC 117 collision
  (`CC117_MACROS`' own arithmetic — `102+(46-31)` and `102+(88-73)` both
  land on 117). This is the content the macro picker's two doors aim at.
- **THE FORMULA FIELDS — what the editor writes** (right lane): one row
  per editable stream-19 id, the header's words transcribed from
  `docs/EAGANMATRIX_FORMULAS.md` §3's table ([header wording removed 2026-09-29 — HakenMidi.h 10.52:1022]), `measured` marks from §10 stated as such
  (`idSWMacr`/`idBlMacForm` zero-based), and honest gaps kept honest
  (`idScaleW` "the header gives the id itself no note"; `idBlend` "seven
  of its nine values have no header gloss and stay coded").

### The model (`osmose/qt/models/matrix.py`)

- `beginHelp(topic="")` — dual `@Slot()`/`@Slot(str)`, so every existing
  caller compiles untouched and page-scope behaviour is bit-identical.
- **A `#col-…` topic outside the window MOVES the window**
  (`window_showing`): the help follows the window by design, so aiming at
  a column is aiming the window too. This matters because a selection
  survives horizontal paging — the selected cell's column can genuinely be
  off-window when the band chip is tapped.
- **An unknown topic is refused LOUDLY** — a warning naming the id — and
  the open still happens, page-scope. A silent no-op here would be a
  drifted derivation nobody ever notices.
- **`_pick_behind_help` generalised to `_help_origin`** — the mockup's
  "one genuine mechanism change": `{"picking": bool, "info_mode": str}`
  captured before the cancels. `cancelHelp` restores an info mode through
  the ordinary `setInfoMode` (all its cancels are no-ops by then) or the
  picker through the old direct flip. `helpReturn` names the destination
  (`""`/`"picker"`/`"formulas"`/`"config"`) for the band's return note.
- **Opening help from FORMULAS lands the band on GRID first** (the help
  view lives on the grid's own rectangle) with the origin as the way back
  — `FormulasView` is visibility-gated, not Loader-gated, so its own
  `editingKey`/`page` state survives the detour untouched.
- **`setInfoMode`/`toggleModules` clear the origin BEFORE their cancels.**
  This fixes a LATENT bug that predates this feature: both cancel the
  picker before the help, so a surviving origin restored `picking` UNDER
  the mode being set — two occupants at once. Reachable today (the nav
  band stays up during help); `test_an_explicit_navigation_forgets_the_
  help_origin` pins it.
- `selectedHelpTopic` — the cell's PAIR (`#row-… #col-…`), derived in one
  place so QML never re-slugs a name.

### The QML

- **`HelpChip.qml`** — one component for every context (topic + side
  properties, `Matrix.beginHelp(topic)` on tap), registered in `qmldir`
  (the FormulaMacroPicker lesson: a compiling file is not a registered
  type).
- **Context 1, the point band** (`MatrixPointBand.qml`):
  `matrixCellHelpChip`, 36x36, first in the cell-verbs group — "what is
  this row/column" is a question about the selected cell, the argument
  that put FORMULA there. Same visibility guards as FORMULA
  (`!helping && !picking`, a selected cell). Topic:
  `Matrix.selectedHelpTopic`, BOTH halves highlighted — the row in the
  sources lane, the column in the destinations lane.
- **Contexts 2 and 3, the formula field editor** (`FormulasView.qml`):
  `formulaFieldHelpChip`, 32x32, beside BACK in the takeover's chrome
  lane. A macro field aims at `#macro-internal` (the tier question the
  picker itself poses); every other field at its own
  `#formula-field-<key>`.
- **The macro picker's seam becomes a door** (`FormulaMacroPicker.qml`):
  the INTERNAL header gains `formulaMacroWhy` — "46 + 88 NOT OFFERED —
  CC 117 · WHY", 28px tall — emitting a `whyTapped` signal (the component
  still only draws; `FormulasView`'s `macroEditor` routes it to
  `beginHelp("#macro-46-88")`).
- **The aimed view** (`MatrixEditor.qml`): scroll-to computed from DATA
  (the delegate heights named once in `rowHeightFor`), highlight
  (`matrixHelpHit`, `Theme.washed(Theme.coral, 0.30)`) strong on open and
  settling to a resting tint after a beat — gated on `Theme.easeExternal`
  — so the reader still sees which rows answered after the fade. A
  page-scope open touches the scroll position NOT AT ALL, which is the
  regression contract.
- **The return note** (`matrixHelpReturnNote`): "CLOSE RETURNS TO THE
  PICKER / FORMULA EDITOR" on the band, only when the answer is not "the
  grid you are looking at" — the mockup's own "a detour that says so is a
  detour a player will actually take."

## What the build measured that the design could not

1. **`onEntriesChanged` runs BEFORE the lane property bindings
   re-evaluate.** The first aim implementation read `leftEntries`/
   `rightEntries` (properties bound over `entries`) from the entries
   change handler — and saw the PREVIOUS open's lanes, finding zero hits,
   every time. Invisible on a fresh first open (a content-height latch
   rescued it) and fully reproducible on a close-then-reopen with no event
   pump between. The fix recomputes the lanes from `entries` inside
   `aimAtTopics()` itself, through the same `laneOf()` the Repeaters use.
2. **The aim needs the grid's own latch.** The Columns lay out over
   several frames and a Flickable clamps `contentY` against its CURRENT
   bounds — the exact scroll-position lesson `MatrixEditor.qml` already
   documents for the picker — so the aim re-runs on
   `onContentHeightChanged`, idempotently, until the target fits.

Also found and fixed in passing: `test_the_help_is_TWO_columns_…`
identified the lanes by HEIGHT ("the taller column is on the left"), which
stopped being an identity proxy the moment the 16-row formula-field group
made the right lane the taller one (1130 vs 1424px, exactly as computed
before the run confirmed it). The assertion now identifies lanes by
content.

## What was deliberately NOT built

- **T2, the anchored callout** — rejected by the mockup itself; not built.
- **A3 + T3, the held peek on choice chips/swatches** — the mockup ships
  it "alongside wherever the long-press grammar already exists … as an
  accelerator over the same topics, never the only door." This pass built
  the door (A1+T1, all three contexts) and not the accelerator: it is
  additive, it reuses `beginFormulaPeek`'s known Timer/`longPressFired`
  grammar when someone wants it, and landing it here would have widened
  the change without widening the capability. Recorded as follow-on, not
  as scope creep avoided by accident.
- **A web view on the panel; per-row "?" chips on every list row; any new
  affordance inside the value picker's swatch grid** — all three named by
  the mockup as non-goals, all three untouched.
- **The wiki itself stays an off-panel artifact.** Its macro and
  formula-field paragraphs were PORTED into `help_entries()` (the panel's
  one help source, per the mockup: "a second text store … would be the
  second-unrelated-help-system smell"), in the panel's own per-row style
  and only where a repo source backs every claim.

## Test coverage

`tests/test_help_topics.py`, 18 tests:

- **the drift louds** — every id any chip can derive resolves to an entry
  (all 17 rows, all 61 columns against the window `beginHelp` would move
  to, every field key, both macro literals); every topic LITERAL in the
  QML tree is a known id (family-prefixed regex, so hex colours and the
  editor chip's ternary stem don't false-positive); an unknown id warns by
  name and still opens page-scope.
- **the aim** — a deep topic moves `contentY` and draws exactly one
  highlight; the cell pair draws exactly two, one per lane; an off-window
  column topic moves the window; a page-scope open has no topics, no
  hits, and NEVER moves the scroll (including after an aimed session).
- **the chips** — 36x36 in the band (hidden with no selection), 32x32 in
  the editor, the WHY line 28px; each opens the right topic from its own
  context, driven by real taps.
- **the return path** — CLOSE returns to grid/picker/formulas
  (parametrized); the return note draws only when it says something; an
  explicit nav-band navigation forgets the origin (the latent
  two-occupants bug); the window's × steps back through an AIMED,
  formulas-entered help and lands on FORMULAS with the window still open.
- **the content** — THE MACROS and THE FORMULA FIELDS sections on screen,
  CC 117 and "must precede idHeightW" transcribed.

## Verification

Full suite: **2909 passed, 11 skipped** (18 new in
`tests/test_help_topics.py`; the 11 skips are the 6 Mac-only 3D pixel
checks and the 5 SEQ-tab tests, both pre-existing).
`ruff check osmose/ scripts/ tests/` clean. `skeleton.py --check` current.
`render_ui.py --points --axes --help-topic "#macro-46-88"` and
`--formula-field x_macro` are the pictures: the aimed row highlighted
mid-scroll, and the picker's "?" + WHY line in place.
