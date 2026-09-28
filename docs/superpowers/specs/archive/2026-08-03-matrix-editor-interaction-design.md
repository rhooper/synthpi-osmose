# The matrix editor's interaction, redesigned — 2026-08-03

## What the owner asked for, verbatim

> "in the matrix editor, when a cell is blank, and it is tapped, show the value
> picker. when it is populated, double tap clears. tapping an existing hookup
> goes to edit the value, where the clear value button will now live. +/- don't
> seem to be used much so they can go away. I think that ends up freeing up a
> line - especially if we can sort out placement of the other items on that
> line. make the column headings slightly bigger for bigger font. add a help
> button to get info on what each column is and what each row is. we could make
> many of the optional buttons hide behind a dock."

So the cell itself becomes the control: tap opens the value picker whatever the
cell holds, double tap clears a populated one, CLEAR lives in the picker, STEP
leaves the surface, the band shrinks, the grid gains the line, the column
headings grow, HELP explains the axes, and the occasional buttons go behind a
dock.

## What survives unchanged, because the protocol demands it

- **Every write is blind.** `matSelPos` is unanswered by this firmware, so
  nothing here confirms anything; edits are drawn from `Matrix._pending`, the
  badge never is, and the debounced readback (`PATCH_READBACK_S`, 10 s) remains
  the only correction.
- **The write vocabulary is unchanged**: mute is `ccMatOp` 122/123, a value is
  a bare `ccRow`/`ccCol`/`ccMatVal`, removal is the same message with `matNC`.
  Nothing new goes on the wire. Double-tap-clear and the picker's CLEAR swatch
  send the identical message.
- **STEP leaves the SURFACE and not the code.** `ccTask` 88/89 is measured and
  proven; `haken.nudge_cell*`, `patch_points.stepped`, `Matrix.step`,
  `stepRequested` and the engine path all stay. The owner's call is about the
  panel, and a capability the protocol work established is taken off the
  surface, not deleted. `TODO.md` records where the road resumes.

## The tap, and how it does not fight the flick

**Three approaches were weighed:**

1. **Qt's `TapHandler.exclusiveSignals`** (Qt 6.5+) — native single/double
   arbitration. Rejected: the interval is `QStyleHints.mouseDoubleClickInterval`,
   platform-owned with no public setter, so every test of the gesture waits
   wall-clock and the panel's feel cannot be tuned; and its interaction with
   `gesturePolicy: DragThreshold` inside a Flickable is unmeasured on this
   stack, where the gesture-policy trap says grabs are exactly where the
   surprises live.
2. **Long-press to clear** — no arbitration needed at all, because
   `longPressed` is a separate signal. Rejected: the owner asked for double
   tap, and a long-press is the least discoverable gesture on a panel that has
   already measured what an undiscoverable affordance costs (the band's empty
   state promised READING and was believed).
3. **A model-owned tap state machine** — CHOSEN. The cell's `TapHandler` stays
   exactly as it is: default `DragThreshold`, passive grab, so a flick through
   the grid still steals the tap cleanly and nothing about the measured grab
   behaviour changes. Every completed tap is reported to
   `Matrix.cellTapped(row, col)` and the MODEL arbitrates:

   - **First tap on a cell**: select immediately — the accent moves and the
     band updates on this frame, so feedback is instant — and arm a
     `DOUBLE_TAP_S` (0.3 s) deadline. When it passes, `beginPick()`.
     *(Amended during implementation: the deadline is NOT a QTimer — §6.4
     permits exactly two and both are `timers.py`'s, a constraint the first
     draft of this spec missed and `test_only_timers_py_constructs_a_qtimer`
     caught on the first full run. `Matrix.poll(now)` rides the 16 ms tick
     through `Timers.pollers`, the same answer the one-frame recall deferral
     and the reloader already got, so the open lands at most one tick late.)*
   - **Second tap on the SAME address within the window**: cancel the timer;
     if the cell is connected, commit `setValue(matNC)` — the double-tap
     clear; if it is blank, open the picker at once (clearing nothing is a
     no-op, so the only thing a fast second tap can mean is impatience).
   - **A tap on a DIFFERENT address within the window**: a moved finger is a
     new single tap — re-select and restart the timer, never a clear.
   - **Aiming the navigator (`showColumn`/`scrollWindow`) cancels a pending
     open**: the finger has moved on to navigation, and a picker that opened
     under the next tap would be the modal-under-the-finger fault.

   The interval is a named module constant with a seam — `flushTap()` fires a
   pending open synchronously and `tapPending` is readable — so the state
   machine is tested deterministically, the way `randomOverride` makes the
   saver's draw assertable. The cost, stated: the picker opens ~300 ms after
   the tap rather than on it. The selection feedback is immediate, and 300 ms
   is under the two-tap round trip the old SET VALUE button cost.

**The double-tap clear ships without a confirmation guard**, argued rather
than assumed:

- A recall of the same preset undoes any matrix edit — measured on this
  instrument — so the browser one tab away is already the way out of a
  mistake.
- The clear is drawn as a pending edit on the grid and read back within 10 s;
  the badge, deliberately, keeps the stored preset's silhouette.
- It is the same message the picker's CLEAR swatch sends, one tap deeper — the
  gesture adds speed, not a capability.
- A mis-aimed second tap that wanders to a neighbouring cell re-selects
  instead of clearing (same-address rule), so the failure mode of a shaky
  double tap is a moved selection, not a lost connection.
- A confirm dialog on a gesture whose whole point is speed deletes the
  feature.

## The picker, now the primary surface

The palette already takes the grid's own rectangle and already leads with
`matNC` as its first swatch. Changes:

- The first row's caption reads **CLEAR** rather than REMOVE — the owner's
  word, and it is now the advertised home of clearing (the double tap is the
  shortcut).
- While picking, the band's right side is a single **CANCEL** button
  (`matrixCancel`) — the SET VALUE/CANCEL toggle it replaced is gone with the
  button.
- Committing a swatch closes the palette and leaves the cell selected, as
  today.

## The band: 67 → 34, and where the line went

The selected-point band drops to one 34px line:

- **Left**: `Direct1 → OscFilF1` in the section hue, with `row 13 · col 28`
  in micro beside it. The Haken source/target notes LEAVE the band — see HELP
  below, which reverses a recorded decision and says why.
- **Right**: the reading (value + MUTED/open), a single MUTE toggle, and the
  dock handle.
- **Nothing selected**: the invitation line, updated to teach the new
  gestures: tap to edit, double-tap to clear.
- **Picking**: description + CANCEL. **Helping**: description + CLOSE.

**MUTE compacts from a two-segment control to one toggle** showing the current
state (alert-coloured when MUTED, plain ink when open; tap flips). The
two-segment form was the right shape at 44px; at 30px a labelled toggle whose
colour is the state reads faster than two half-width segments. It stays out of
the dock: it is a per-point EDIT like the value, not a page tool.

**The freed budget** (all of the modal's 316px band, restated):

```
navigator      28     unchanged
gap             5
column header  20     was 15 — the "slightly bigger" headings
the grid      224     8 rows x 28 — WAS 196/7 rows; THIS IS THE FREED LINE
gap             5
selected point 34     was 67
────────────────
              316
```

`patch_points.VISIBLE_ROWS` 7 → 8. A typical preset uses five to eight source
rows, so the eighth row is the difference between "most presets fit" and
"almost every preset fits without scrolling" — the committed capture's eight
rows now fit exactly, and the scroll machinery stays for the ones that do not.

**The column headings** grow from `sizeMicro` (12) to `sizeLabel` (17) in a
20px lane — the same size the row names already use, so the two axes read at
the same weight. "Slightly bigger" honoured by promotion to an existing Theme
size rather than a new one-off constant.

## HELP: the axes, in Haken's words, as a state of the grid rectangle

A third state alongside the grid and the palette — `Matrix.helping`, mutually
exclusive with `picking` — because the palette already made the argument: a
modal inside a modal inside a modal has no visible way back, and swapping the
grid's rectangle has no navigation at all.

- **Content**: every source row (all 17, the preset's own marked), then the
  window's 12 destination columns, each as `name — note` off
  `haken.MATRIX_ROW_NOTES` / `MATRIX_COLUMN_NOTES`. Those tables are
  transcription: where the header stops speaking (`cA2`..`cA8`) the table
  already says position — "Bank A, column 2" — so the help never invents in
  the vendor's voice. Built by `patch_points.help_entries(cells, start)`.
- **Scrollable** (a Flickable with the existing `ScrollHint`, hint and
  empty-state as siblings — the trap is already written down twice).
- The column-header lane reads `WHAT THE AXES ARE` while help is up, and the
  destination names come down — they would be a legend for a table that is
  not showing, the same argument the palette already makes.

**This moves the source/target notes off the selected-point band**, which
reverses a decision recorded in `MatrixPointBand.qml` ("on screen rather than
behind a gesture"). The reversal is argued, not silent: a labelled HELP button
is not a tooltip nobody knows to ask for — the objection that decision was
built on; the owner asked for exactly this button; the band's 33px is what
funds the eighth row; and help covers all the axes rather than only the
selected pair.

## The dock

`Matrix.dockOpen`. Collapsed: one 44×30 handle at the band's right edge. Its
edge wears the write verdict colour (`writeState` → live/alert/coral, the
same mapping VERIFY draws today) so a confirmed or disagreed readback is
visible while VERIFY is hidden — the indicator survives the button's
demotion. Expanded: the band's right side (reading + MUTE) gives way to
**VERIFY** and **HELP**, and the handle collapses it again. Tapping HELP
opens the help state and shuts the dock.

VERIFY keeps its objectName, its verdict border and its "a whole dump" cost
label; it is one tap deeper because it duplicates the automatic readback and
was pressed accordingly rarely — which is the owner's "optional buttons"
observation. MUTE is deliberately not docked.

## What changes where

| file | change |
|---|---|
| `osmose/core/patch_points.py` | `VISIBLE_ROWS` 8; `help_entries()` |
| `osmose/qt/models/matrix.py` | `cellTapped` + `DOUBLE_TAP_S` + `flushTap`/`tapPending`; `helping`/`beginHelp`/`cancelHelp`/`helpEntries`; `dockOpen`; `reopen` also closes help and dock; navigator slots cancel a pending open |
| `MatrixCell.qml` | cells emit `tapped(row, col)`; swatches unchanged |
| `MatrixEditor.qml` | budget 28/5/20/224/5/34; header at `sizeLabel`; help view; routes `tapped` → `Matrix.cellTapped` |
| `MatrixPointBand.qml` | rewritten: one line, MUTE toggle, dock, CANCEL/CLOSE states; STEP and SET VALUE removed |
| `render_ui.py` | `--axes` (help state), `--dock` beside `--pick` |
| tests | `test_design` budget; `test_matrix_editor` reworked band tests + tap machine + help + dock; overflow fixture seeds a ninth row (the capture's eight now fit); sweep restores also close pick/help/dock |
| docs | this file; `UI_DESIGN.md`; `CLAUDE.md`; `TODO.md` |

## What could go wrong, and what answers it

- **The sweep disabling or hiding its own subjects**: three states of one
  rectangle now (grid, palette, help). The finger-minimum and reaction sweeps
  run per state with floors, as the palette already taught.
- **A pending open firing mid-test or mid-sweep**: the sweep's restore step
  closes pick/help/dock and `flushTap` drains the timer; tests never wait
  wall-clock for the interval.
- **The overflow test passing vacuously**: the capture's eight rows fit at
  `VISIBLE_ROWS` 8, so the fixture seeds a ninth-row cell — the
  assertion-dies-when-the-condition-stops-being-reachable rule, applied
  before it bites.
- **The verdict invisible with VERIFY docked**: the handle wears it.

---

## Postscript, the same evening — the dock is REVERSED, and five more calls

The dock above lasted one afternoon. The owner, verbatim, in order:

> "make the help two column. because that row isn't hidden ever, expand the
> ... items into the menubar." · "remove the author from the hero row. remove
> the subtext from restore and rename it to RESET." · "remove the extra
> padding on that modal. if you have to make it something other than the
> modal, do it. Close can be X." · "on the value picker, remove the hero and
> navigator, making the tap targets bigger." · "move INFO to just under
> PATCH." · "have restore stay on the matrix." · "in the matrix editor, when
> a value isn't the value that would be (Reset/restored) highlight it with an
> orange border on the grid."

What each became:

- **The dock is deleted, not folded differently.** `Matrix.dockOpen`, the
  handle, `--dock` — gone. VERIFY and HELP live on the patch detail's hero
  row, MATRIX view only, and **the write verdict rides VERIFY's own edge**:
  the handle's edge existed so that folding the button away did not fold away
  the answer, and a button on the row that is never hidden dissolves the
  problem the second carrier solved. (It is now visible during HELP, which
  the handle was not; the picker collapses the row exactly as it hid the
  dock — parity.)
- **The hero row paid for it without the name eliding**, from five places,
  measured: the author line (−20px of height; the credit's only copy is the
  preset panel's, on every page), RESTORE→RESET, CLOSE→✕ 64×42, the modal's
  side insets 12→4, INFO's segment leaving the strip — and RE-READ yielding
  its slot to VERIFY on the MATRIX view, a replacement and not a loss (both
  commission the identical ~605-message read; VERIFY also judges it). Worst
  case leaves the name 315px against 216 for the longest library name.
- **The modal's insets are per-instance now** (`Modal.inset`/`sideInset`
  plain properties; the detail overrides both to 4; `edge` 4 kept — the
  chassis reveal is what makes it read as a modal). The reclaimed 8px of
  height went to the band (34→42, buttons 30→36 — CANCEL is about to become
  load-bearing). `test_design.py` pins the defaults AND the override.
- **The picker takes the whole panel**: hero and navigator COLLAPSE (height
  and all — the bands anchor to them) and the palette's eight rows share
  309px, 38 a swatch against the grid cell's 28, a stated divergence from
  the shared delegate size. The band's CANCEL is the only exit, so the
  picker cannot dismiss the modal from under a half-made choice.
- **The help is two columns** — sources left, destinations right, split on a
  `group` field, one Flickable. It HALVES the travel (748→434px of content)
  and deliberately does not remove it: 17 source rows do not fit an 8-row
  rectangle in any number of columns, so the scroll hint's condition is
  still reachable and a test pins the overflow as real.
- **INFO is the preset panel's own button, just under PATCH** — literally:
  the credit joined the name in a left column and PATCH/INFO stack in the
  right one, 186 of 190 unchanged. The strip is three segments again, and an
  open INFO view rests all three unlit: they say which of the SOUND's views
  you are on, and INFO is about the capture.
- **RESET is contextual to the matrix** — what it discards is the grid's
  blind writes, invisible from the other views. Its gate stays `canRestore`
  and deliberately NOT "edits pending": the pending set empties when a
  readback CONFIRMS an edit, the exact moment a pending-gate would disable
  the button whose subject was just proven real.
- **The orange changed-mark** (`Theme.edited`, `character`'s held #F99014 —
  derived, not hand-typed; not coral, which the selection owns). The
  baseline is the preset AS IT LOADED — the seeded snapshot or the answering
  configuration, set by the wiring on the same flag that places the window —
  never `_pending` (a confirming readback must not clear the mark) and never
  the idle poll (which reports the edits themselves and would diff to
  nothing for ever). No baseline marks nothing, and RESET's caption says
  `stored state unknown` so the silence is stated. A cleared cell keeps its
  row on screen wearing the mark, or the clear is invisible exactly where it
  happened.

---

## Postscript 2, later again — the picker's band fills, the help grows two sections, and every letter gets a colour

Four more from the owner, verbatim:

> "put mute/unmute onto the value picker - and move cancel over to the left
> of it." · "document the values in the help (and add help to the value
> picker). colorize formua' slightly differently from formula." · "give
> slightly different colors to every letter and prime and sync that to the
> global palette used for the patch badge, matrix editor. also add in the
> help info on how the various fx, eq, output, voice, assign, and playing
> map to the matrix."

What each became:

- **The picker's band is HELP · CANCEL · MUTE**, left to right. CANCEL keeps
  its 168×36 and its caption and is still the ONLY EXIT — HELP is a detour
  (below) and MUTE changes what the cell does, never where you are. All
  three clear the 28px finger minimum with room (96/168/84 × 36).
- **What MUTE does on a still-empty cell is DECIDED, not fallen into**: the
  picker is how a connection is created, so it is routinely open on a cell
  that is empty right now — and there MUTE is disabled for the picker's
  whole life, because choosing a value is what closes the picker
  (`setValue` cancels on the way out). The moment a value commits, the
  grid's band offers the same toggle enabled against the pending
  connection. `matSetMute` on a point with no connection stays a message
  whose effect nobody has measured. Muting a CONNECTED cell from the picker
  leaves the palette up — a mute chooses no value — and the band's own
  MUTED tag is the feedback.
- **HELP from the picker RETURNS to the picker.** `Matrix.beginHelp` records
  the origin (`_pick_behind_help`), `cancelHelp` consumes it, and `reopen`
  drops it BEFORE its cancels or a preset change would resurrect the old
  preset's picker from behind the help. Entered from the grid, the same
  CLOSE goes back to the grid.
- **The help explains all three thirds of a cell now.** THE VALUES — one
  topic per class, wrapped prose rows, coloured as the palette colours its
  swatches — join the destinations on the right lane; THE PAGES — the three
  routes into the instrument (s_Mat_Poke configuration / bare ch16 patch
  points / plain ch1 CCs), then where each page's controls actually go —
  join the sources on the left. The load-bearing sentence is a distinction:
  none of the pages writes a patch point, and two of the three routes are
  called "matrix". Entered FROM THE PICKER the values lead the right lane
  (`help_entries`' `values_first`), because that reader left a palette of
  letters to ask what one means. `render_ui.py --points --pick --axes`
  renders exactly that state.
- **Every formula letter wears its own colour, generated.** `gen_hues.py`
  emits `Theme.formulaRest`/`formulaHeld`: 22 hues across a 26° arc CENTRED
  ON TONE'S OWN 262 — inside the category wheel's 28.7° spacing, so the
  ramp stays nearer tone than either neighbour and every letter reads as
  the formula family first — then the same arc lifted +0.06 L for A′..V′.
  HUE CARRIES THE LETTER, LIGHTNESS CARRIES THE BANK. `value_kind` splits
  `formula` / `formula_prime`, and `tone_prime` is a DERIVED category (same
  hue as tone, the same +0.06 lift, in all three state tables) so the
  family colour and the ramp agree about what a prime is.
- **Where the ramp holds, and the one stated divergence.** The palette
  swatch (fill and letter), and the GRID's formula letters — the
  letters-stay-ink rule is overturned for exactly the 44 formula values;
  grid FILLS still colour by destination column, which is the badge's own
  rule. The molecule/chain saver's bonds keep the FAMILY colour
  (`kindCategory`: formula→tone, formula_prime→tone_prime) — forty-four
  near-identical hues on a 2px line say nothing, so the divergence is
  written where it is made. Measured on the way in: letters 4.60:1 worst on
  their own washed fills, 4.54:1 worst over the grid's section washes,
  both past the 4.5:1 bar.
