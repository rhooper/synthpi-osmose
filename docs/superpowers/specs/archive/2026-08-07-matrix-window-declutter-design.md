# 2026-08-07 — the matrix window, decluttered

## 0. What this is

The owner reviewed a design sketch (nine numbered asks against the matrix
window's own chrome, drawn against the shipped QML with real Theme tokens)
and approved it. This document is the build: what the sketch asked for,
what the codebase actually looked like by the time this landed — which had
moved twice more, the same day, before this branch started — and where the
two disagreed.

**The sketch was made against an intermediate state.** By 2026-08-07 the
matrix editor was already its own top-level window (`MatrixWindow.qml`,
`MatrixWindowChrome.qml`'s close button and priority badge already
existing exactly where the sketch draws them) — but `FormulasView.qml` had
ALSO already been rebuilt the same day, before this work started, into a
vertical dual-bank rail with a paginated SHAPE/AXES/MACROS detail. The
sketch's own FORMULAS section describes the OLDER, horizontal single-page
shape that redesign superseded. Where the two disagreed, §9 below states
what was actually done and why.

## 1. The nine asks, and where each landed

1. **Patch name at `Theme.sizePreset`** (21px, down from `sizeValue`'s
   30px) — done verbatim. `MatrixPage.qml`'s `presetNameText`.
2. **Header collapses to one 36px nav band** (down from 52px) — done, with
   one change to WHEN it collapses: see §2.
3. **Category text removed, the 8px spine stays** — done verbatim.
4. **Address text and the ★ removed** — done verbatim; see §3 for the
   "no slot known" / "not in the database" voice this cost.
5. **RESET/HELP/VERIFY/PARK relocate to the point band, 34px, behind a
   divider** — done verbatim, on `MatrixPointBand.qml`.
6. **ADD becomes a 28×28 "+" beside SOURCE** — done verbatim, on
   `MatrixEditor.qml`'s own column-header row, which grew 20 → 28px to
   hold it.
7. **The navigator's coral mark and whiskers removed; a lifted-well band
   replaces the mark** — done verbatim, `MatrixNavigator.qml`.
8. **The corner mode-toggle becomes four direct-landing items in the nav
   band** — done, with the SAME "does not collapse for CONFIG/FORMULAS/
   MODULES" rule the sketch asked for; see §4 for what that actually costs
   those three views, which is more than the sketch predicted.
9. **FORMULAS scales to 70%** — done, MECHANICALLY, against the numbers
   that turned out to still be true (see §0) even though the surrounding
   page had been rebuilt; see §5.

## 2. The header's own collapse rule changed shape, not just size

The OLD `MatrixPage.collapsed` was `Matrix.picking || Matrix.infoMode !==
"grid"` — the header (with VERIFY/HELP/PARK/ADD/RESET on it) hid itself
for CONFIG and FORMULAS too, because none of those five tools address a
screen that isn't the grid.

Every one of those five tools moved OFF the header this same pass — four
to `MatrixPointBand`'s own cluster, one (ADD) to the grid's own SOURCE
row — so what's LEFT on the header (the patch name and the four-item mode
band) is the one thing CONFIG/FORMULAS/MODULES still need: the way back to
GRID. The new rule is `Matrix.picking` alone. This is asked for
explicitly in the sketch's own §4 argument about the corner toggle's new
home, and it is the direct cause of §4 below.

## 3. The address text's lost voice, and what carries it now

`CurrentPreset.canRestore` (`current_preset.py`) is already exactly
`bool(self._address["placed"])` — checked, not assumed, before writing a
line of QML. Both states the removed address text used to name in words —
"no slot known yet" (`known=True, placed=False`) and "not in the database"
(`known=False, placed=False`) — already collapsed RESET's own `enabled`/
`opacity` binding to the disabled look, because both leave `placed` False.
**No code change was needed for RESET's disabled state to keep carrying
this fact implicitly** — the sketch's own "suggested, not mandatory"
fallback was already true.

What is genuinely NEW here is the SMALLER distinction RESET's own label
used to draw with a full sentence — `Matrix.baselineKnown` being False
("stored state unknown"), a different axis entirely from `canRestore`
(whether the matrix has anything to diff against, not whether the preset
has a slot). The sketch never mentions this state; dropping RESET's
subtext along with the rest of the cluster's would have collapsed it into
the SAME pixels as "clean, known baseline, nothing to restore" — two real,
different facts reading identically. The fix costs nothing in width:
`Theme.inkFaint` (dimmer) for "unknown" against `Theme.inkDim` (the
ordinary label colour) for "known and clean," the same "colour carries the
state" idiom VERIFY's own border already uses under the identical
constraint.

## 4. The nine-row budget, and the cost the sketch under-priced

**`VISIBLE_ROWS` moved 8 → 9**, `osmose/core/patch_points.py`. MEASURED,
not merely computed — `test_the_grid_RENDERS_the_rows_the_budget_pays_for`
pins the live tree at exactly 252px (9 × 28, zero slack), matching the
arithmetic below on the nose:

```
MatrixPage's own nav band     36
gap (MatrixPage -> MatrixEditor)   4
MatrixEditor's navigator      28
gap                             5
MatrixEditor's column header  28   (grew 20 -> 28 for the ADD chip)
the grid                     252   9 rows x 28 — VISIBLE_ROWS
gap                             5
selected point band           42
────────────────────────────────
                              400
```

Sixteen freed by the header shrinking (52 → 36), eight spent on the column
header's own growth (20 → 28, for the ADD chip): net eight, exactly a
ninth row with nothing left over.

**The cost the sketch's own §4 did not fully price**: "the band never
collapses in CONFIG/FORMULAS ... so their content budget stays within ±5px
of today's." MEASURED against the live tree, it is not ±5px — it is 36px.
Before this pass, `MatrixPage`'s header collapsed to 0 for CONFIG/FORMULAS
(the OLD rule, §2), so `MatrixEditor`'s own height in those states was
400 − 0 − 4 = 396. The corner toggle that USED to live inside
`MatrixEditor` reserved its own 28px there regardless (`navigatorHeight`,
kept-but-hidden), but that reservation was already inside the 396, not on
top of it. Now that the toggle has moved OUT of `MatrixEditor` entirely
and the nav band stays up instead, `MatrixEditor`'s own height in CONFIG/
FORMULAS is 400 − 36 − 4 = 360 — a real 36px smaller than before, not a
new corner-toggle-sized nick out of the same total.

This was measured AFTER implementing item 8 exactly as asked (the band
must not collapse — that is the explicit, load-bearing requirement, not a
prediction about its side effects), and the two are not the same claim:
the functional requirement (CONFIG/FORMULAS/MODULES must be able to
return to GRID without the nav band vanishing) is met; the incidental
budget prediction in the same paragraph was not accurate, and rather than
silently living with a wrong number in the historical record, it is
corrected here. `MatrixConfigBand` still clears `matrix_view.
COLUMN_HEIGHT` (300) with room (`test_the_CONFIG_band_gets_the_room_
matrix_view_budgets_against` — still passes, with less slack than before).
FORMULAS is the view that actually feels this; see §5.

## 5. FORMULAS at 70% — mechanically correct, against a page that moved

The sketch's own FORMULAS numbers ("rail 236 → 380px, six columns of
~36.8px chips become eight of ~44px... detail 1010 → 700px, row height
56 → 40px, value text 22 → 17px") describe the OLD, single-page,
horizontal-rail `FormulasView.qml` — but by the time this branch started,
`FormulasView.qml` had ALREADY been rebuilt (same day, a separate,
earlier pass) into a vertical dual-bank rail with a paginated SHAPE/AXES/
MACROS detail. Two facts made the sketch's numbers still applicable rather
than moot:

- **The rail's own width (236px) and column count (6) were carried over
  UNCHANGED when it "turned 90°"** from a horizontal row to a vertical
  column — the pagination rebuild's own comment says so explicitly. The
  chip geometry the sketch measured against was never touched by that
  rebuild.
- **The detail area's width is computed, not stated**: `anchors { left:
  rail.right }` against a 1264px-wide view (the matrix window's 1280px
  less two 8px margins) puts the "before" detail width at exactly 1264 −
  236 − 18 = **1010px** — the sketch's own cited number, MEASURED against
  the current tree before touching it.

So the 70% scale was applied MECHANICALLY, unchanged in principle: rail
236 → 380px (`rail.chipColumns` 6 → 8, chip size ~37px → ~44.9px), field
row height 56 → 40px (`formulaFieldRow` AND `formulaMacroRow`, both —
the sketch's ask is about formula field rows generally, and the two share
one visual rhythm), value text `Theme.sizeValue - 8` (22px) → `Theme.
sizeLabel` (17px). The detail area's own width shrinks automatically via
the anchor chain — no second width computation needed.

**What the sketch's own density claim ("~6 of SHAPE's 8 rows visible
idle") does not fully survive**: that number was computed against the
OLD page's own vertical budget, which had the OLD `MatrixPage` header
collapsing to 0 for FORMULAS (§2, §4). Under the CURRENT budget — nav
band always up, 36px, PLUS the newer page's own detailHead/structure-bar/
pagination overhead the sketch's FORMULAS section never accounted for
(neither existed when the sketch was made) — MEASURED idle visible count
is closer to 4–5 of 8, not 6. This is still a real, worthwhile density
gain over the UN-scaled 56px-row version at the SAME budget (which would
show only 3–4), and the row is still fully reachable either way —
`fieldsFlick`'s own `ScrollHint` is unchanged — but the sketch's specific
row-count prediction does not hold at the budget this page now actually
has, for the reasons in §4. Stated here rather than left as a silent
discrepancy between a comment and the screen.

## 6. What removing the whiskers actually costs, restated

The sketch's own §3 already states this plainly and nothing here weakens
it: **the two reach whiskers' answer to "how far does the patch extend
beyond the window" is gone, not relocated.** `MatrixNavigator.qml`'s
lifted well (`Theme.blend(Theme.well, Theme.ink, 0.06)`) gives the drag
some position feedback — this surface's own rule that every tap target
reacts still applies to the drag surface, even minimally — but it answers
a different, smaller question than the whiskers did. Nothing on this
strip states the patch's full extent any more.

## 7. Files touched

`osmose/qt/qml/Osmose/MatrixPage.qml` (header collapse, patch name size,
category/address/★ removal, the four-item mode band, `gotoMode()`),
`osmose/qt/qml/Osmose/MatrixEditor.qml` (mode toggle removed, navigator
full-bleed, column header 20→28 + ADD chip), `osmose/qt/qml/Osmose/
MatrixNavigator.qml` (coral mark + whiskers removed, lifted-well band
added), `osmose/qt/qml/Osmose/MatrixPointBand.qml` (RESET/HELP/VERIFY/PARK
cluster + divider), `osmose/qt/qml/MatrixWindow.qml` (dropped `onStarred`/
`onRestored`, both signals retired from `MatrixPage.qml`),
`osmose/qt/qml/Osmose/FormulasView.qml` (rail 236→380/6→8 columns, field
row 56→40, value text 22→17), `osmose/core/patch_points.py` (`VISIBLE_ROWS`
8→9), `osmose/qt/probe.py` (registry updates for every relocated/removed/
added `objectName`).

## 8. What this document does NOT change

- The formula WRITE path (`patch_points.py`, `Engine.write_formula`,
  `events.FormulaWrite`) — untouched.
- `MatrixConfigBand.qml`, `MatrixModules.qml` — untouched in content,
  only in the budget they're drawn against (§4).
- The control socket's `view.matrix` verb and `osmosectl view matrix` —
  unaffected; they still name `"grid"|"config"|"formulas"|"modules"`, and
  nothing about which mode is reachable changed, only how a finger reaches
  it.

## 9. AMENDMENT, 2026-08-09 — two columns of fields

The owner's own observation, looking at the rendered page: "it looks like
we could fit 2 columns of formula parameters." §5's own measurement is
exactly why: the detail area is ~866px wide (1264 − 380 rail − 18 margin,
the rail having already grown to 380px by §5), and a `formulaFieldRow`/
`formulaMacroRow` used every pixel of it for one label and one value —
under half the width a 40px row actually needs. §5's own "4–5 of 8 rows
visible idle" figure was the direct symptom.

**The fix pairs CONSECUTIVE fields onto one shared visual row** rather
than reflowing into a `Grid` or splitting each page's list in half:
`FormulasView.qml`'s `chunkPairs(count)` turns a field count into
`[[0,1],[2,3],...]` (a trailing single-index array if odd), and the two
`Repeater`s that used to walk `pageFields`/`pageKeys[2]` directly now walk
`pageFieldPairs`/`macroPairs` instead — an outer `Repeater` over pairs,
each delegate a `Row` holding an INNER `Repeater` over that pair's one or
two indices, each inner delegate the ORIGINAL `fieldBlock`/`macroBlock`
`Column` unchanged in content, just narrowed from `fieldsColumn.width`
(866px) to `fieldsColumn.columnWidth` (`Math.floor((866 − Theme.gap) /
2)` ≈ 428px). `Theme.gap` (9px) is the gutter between columns — the
project's own existing "layout gutter" constant, not a fresh number.

**Row count roughly halves on every page**: SHAPE 7–8 → 4, MACROS 3–5 →
2–3. **AXES is the case worth stating separately**: its field order was
already `[x_macro, x_multiplier, y_macro, y_multiplier, z_macro,
z_multiplier]` — grouped by axis, never drawn that way — so consecutive
pairing puts each axis's own macro beside its own multiplier for free,
6 rows → 3, with no per-page special-casing needed to get there.

**Why pairing, not a `Grid` or a half-split**: a naive `Grid{columns:2}`
risks a row's own height syncing awkwardly the moment one field's
`FormulaChoices`/`FormulaSteps` unfolds and its row-mate doesn't — judged
roughly equivalent in the end (only one field is ever `editingKey` at a
time, so at most one half of any given pair-row is ever expanded), but a
hand-paired `Row` keeps that fact explicit rather than relying on a
positioner to happen to do the right thing. A "first half of the list in
the left column, second half in the right" split was rejected outright:
for AXES specifically it would put `Y_MACRO` in the left column and
`Y_MULTIPLIER` in the right, severing the one pairing consecutive order
already gives for free.

**MACROS needed one more guard SHAPE/AXES did not**: `macroPairs` chunks
the raw, unfiltered `pageKeys[2]` (never `Matrix.formulaFields` itself,
since MACROS is its own regrouping of five keys some formulas gate out),
so a pair can name a key that turns out invisible for the browsed formula
(`w_scale_macro`/`blend_macro`, each still individually gated by their own
`visible: entry !== null`, unchanged). Without a second check, a pair
whose BOTH keys are gated out would still reserve its own row height and
`fieldsColumn.spacing` gap — an empty stripe with nothing in it. The pair
`Row` itself now carries `anyVisible` (true if either of its keys resolves
to a non-null field) and collapses to zero height when false, so a fully
gated-out pair costs nothing rather than a blank line. `pageFieldPairs`
(SHAPE/AXES) needs no equivalent: `pageFields` is already the
present-only list, so every index it yields is guaranteed visible and no
pair is ever fully empty.

No test needed rewriting: nothing in `tests/test_formula_editor.py`
asserted row width, row height, or on-screen position — only row COUNT
under specific configurations, which the pairing preserves exactly
(`_named_all` walks `childItems()` through the new nested `Repeater`s
the same way it always walked the single one).
