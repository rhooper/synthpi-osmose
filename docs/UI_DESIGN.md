# The design system

How the surface looks and why, in enough detail to extend it without guessing.
The companion to `THEORY_OF_OPERATION.md`, which covers how it *works*.

The panel is **1280 × 400**, mounted on its side over a synthesiser, read at
arm's length, and touched with fingers. Every decision below follows from one
of those four facts.

---

## 1. Colour is generated, not picked

Every colour on this surface is one OKLCH sample at a fixed lightness and
chroma, printed by `scripts/gen_hues.py` into `Theme.qml`.

**Why OKLCH.** Its `L` channel is perceptually linear, so a dozen hues at
L 0.63 genuinely look equally bright. HSL cannot do that — its yellow at 50%
lightness towers over its blue at the same number — and the whole point here is
that a dozen meanings share one screen without any of them shouting.

**Hue means identity, chroma means state.**

| state | L | C | |
|---|---|---|---|
| rest | 0.63 | 0.085 | present but quiet |
| held | 0.75 | 0.170 | the one under your finger |
| provisional | 0.55 | 0.020 | drained — tier B, unproven on hardware |

`gen_hues.py --check` asserts `Theme.qml` still matches what the generator
produces, and a test runs it. **Hand-editing one hex silently breaks the
equal-lightness property**, which is the only thing making the scheme work.

### The category wheel

Twelve categories, spaced evenly from `macro` at 32° to `routing` at 348°.
Every control in `osmose.yaml` declares one, and that is what picks its hue.

```
macro  character  level  dynamics  filter  depth
envelope  time  tone  mix  pitch  routing
```

They are **deliberately fine-grained, and that is a correction**. `tone` used
to hold both EQ knobs and four of a reverb's six dials, so the two busiest rows
each came out one colour and grouped nothing. Splitting off `filter` (band
edges), `envelope` (time *shapes*) and `character` (texture) divides them along
lines a player already thinks in — a reverb row now reads
*time · character · filter · filter · envelope · envelope*, and the repeated
pairs are real.

**The order is not decorative.** Which categories can sit side by side is fixed
by `osmose.yaml`, and this arrangement was searched so no two *neighbouring*
controls anywhere on the surface land closer than **57°**. Reorder the list
without re-checking and two adjacent knobs quietly become the same colour.

**`shaping`** is a thirteenth, macro-only family (`body` — the most common macro
name in the library — `structure`, `sub`, waveforms). It sits at 10°, in the
wheel's wrap gap, rather than joining the run: inserting a thirteenth would have
shifted every deployed hue. It is not in the loader's `VALID_CATEGORIES`,
because no YAML control may declare it.

**`tone_prime`** is a DERIVED entry, not a fourteenth identity: tone's own 262°
lifted +0.06 L in every state table, for the EaganMatrix's second formula bank
(A′..V′ — real enough that the vendor's archive format predates it and encodes
every value above 22 twenty-two low). Hue means identity and a prime is not a
new identity, so the bank difference travels in lightness. On top of it sits
the **formula letter ramp** (`Theme.formulaRest`/`formulaHeld`, generated): 22
hues across a 26° arc centred on tone's 262 — inside the wheel's 28.7°
spacing, so every letter reads as the formula family before it reads as a
letter — with the prime bank the same arc lifted. It colours the value
picker's swatches and the grid's formula LETTERS (fills keep the destination
column's section, the badge's own rule); the molecule saver's bonds kept the
family colour by stated divergence (until it went 2026-09-25), because 44 near-identical hues on a 2px
line say nothing.

### Macros recolour themselves

The six macros are all category `macro` in the YAML because the YAML cannot
know what a preset will use them for. The name arrives at runtime, and
`osmose/core/macro_meaning.py` maps it: a macro called `cutoff` **is** a filter
control, so it wears filter green — same hue, same idea, everywhere.

Built from the library rather than imagination: 3,421 named macros, 95.6%
covered. **Rule order resolves the real compounds** — `envTime` is an envelope
before it is a time, `delayFB` a delay before a feedback, `fmRatio` a ratio
(pitch) where `fmAmt` is depth. Unrecognised names stay coral, which is the
row's own colour and deliberately not an error state.

### Tag colours

A preset carries 3–7 of **93** two-letter Haken codes across five groups.
`Theme.tagHue` gives every code one colour, keyed by the code itself, used in
all four places a tag appears: browser cells, filter menus, the preset panel's
grid, the patch detail's columns.

Ninety-three distinguishable colours do not exist at arm's length, so the table
splits the work:

- **Lightness carries the GROUP** — Category at the spine weight, Type a band
  lighter, Character a band deeper — so a Type and a Character side by side
  differ even when their hues land close.
- **Hue carries the TAG.** Type and Character hue order was *annealed against
  the library's co-occurrence*, so tags that share a preset sit far apart.

**Matrix, Setting and the non-instrument codes are drained grey.** They describe
how a preset is *built* rather than how it sounds; grey is the statement, and
they are deliberately absent from the browser's filters because they would not
help anyone find anything.

### Page hues and the wash

Each page owns a hue (`Theme.pageHue`), and its controls are washed with it, so
which page you are on reads before you have read a label. The FX page is the
exception: it washes with the loaded **algorithm's** tint, which says more.

The wash strength is **0.08**, and the number has a history worth knowing:
0.14 → 0.30 → 0.16 → 0.08. The 0.30 was chosen while `pageWash()` was returning
**black** (see §6), so nobody had seen it; every step since has been toward
contrast. A knob cap is drawn as translucent ink *over* its well, so every point
of wash tints the cap too.

**The control tiles are GLASS as of 2026-08-03** — `Theme.glass(wash)`, alpha
0.55 — so the voice underlay's glow shows through the squares around the
knobs, by the owner's request. The glass colour is chassis-compensated: it
composes over the bare chassis to the identical resting pixel, so everything
in this section about how the wash READS is unchanged while nothing sounds,
and while notes are down a tile passes 45% of the glow. The legibility cost
is measured in `VoiceUnderlay.qml`'s header (a knob's reading sits in an
opaque hub and is untouched; the worst rendered caption cost is 4.9:1 →
4.7:1), and the trade's scope is the control tiles only — a glass panel
inside a `Modal` would compensate against the wrong background. The press
state runs *through* `glass()` because `Theme.pressed()` is opaque; see the
trap list.

**The tab strip is the exception, at 0.17 inactive and 0.34 active**, and the
gap is not an inconsistency. `pageWash` is held down *because* of the cap, and
there is no cap on a tab. At 0.08 the whole strip sampled within nine RGB units
of neutral — arithmetic could see the tint and an eye at arm's length could not.
**Every tab wears its own page's hue**, not only the active one: eight of nine
in the same grey meant the colour told you where you already were rather than
where each one goes.

### Status signals

The one table that is not an identity. Three colours whose job is the opposite
of everything else — to be noticed.

| | hue | L | C | |
|---|---|---|---|---|
| `live` | 145 | 0.65 | 0.21 | the port is open |
| `busy` | 95 | **0.86** | 0.19 | a dump is in flight |
| `absent` | 27 | 0.65 | 0.21 | nothing has been heard |

Chroma goes past even `held`, and that is functional: the presence dot is 9px,
in the corner of the eye, read from across a synthesiser. At the rest band green
and red are two browns.

**`busy` sits at its own lightness, and that is a deliberate exception.** It is
the only one rendered as *text* — the READING DEVICE indicator, which pulses and
is meant to be the loudest thing on the panel while it lasts — and text needs
more lightness than a dot. sRGB also cannot hold a bright yellow at 0.65 at all:
hue 95 there comes out `#C08300`, a dark gold.

---

## 2. Type

QML's `font` value type takes **one family**, not a fallback stack, so families
are resolved in Python (`osmose/qt/config.py`) against what is actually installed, and
injected at startup.

**Fonts are layout here, not decoration.** Every width budget on this surface
was measured against **Piboto Condensed**. Without it the preference list falls
to DejaVu Sans, which is materially wider, and the panel comes up with labels
overlapping and readings elided — with nothing anywhere reporting an error. It
ships with the Raspberry Pi OS *desktop* image and not with Lite, so
`install.sh` installs `fonts-piboto` and verifies a condensed face exists.

The scale is deliberately short: `sizeValue` 30, `sizePreset` 21,
`sizeLabel`/`sizeTab` 17, `sizeMicro` 12.

---

## 3. The control vocabulary

**Two continuous forms, one gesture.** Both drag *vertically and relatively*.

- **`KnobDial`** — a torus with a dark hub, a value arc, a fill arc and one
  straight narrow pointer. The value sits in the hub.
- **`ValueWell`** — light rising in a slot. Still supported and tested; the
  shipped map no longer uses it.

A rotary you actually rotate would be a mistake on glass: there is no detent
under your finger and no centre you can feel. **The rotary is the READOUT, the
drag is the CONTROL.**

**Two taps beside the drag** (2026-12-07, the owner's request). A tap on the
ring — between the hub and the rim, where the arc is drawn — sets the value at
that angle; the gap at the bottom goes to the nearer end, and the hub does
nothing. A double tap anywhere on the knob restores `home`: what the control
held when the loaded preset LOADED, never the parameter table's default (the
owner's correction, 2026-12-08 — a macro's table default is 50%, which is no
preset's setting). The engine states it (`Homes`) from the cached recall dump
at the tap and from the configuration that answers the preset change; the
idle poll and anything after a touch may not move it. -1 where none is known
— the preset has not answered yet, or the parameter is instrument-wide — and
then the double tap is ignored.
The single tap acts at once and is not held back to wait for a second, so a
double tap on the ring sets and then restores. `ValueWell` has neither.

The knob carries two marks that say different things and neither replaces the
other: the **pointer** is the precise reading, the **fill arc** is the
magnitude — which is what a fader gave you for free and a lone pointer cannot.

**`ScaleSelect`** renders a discrete choice: every option named on a fixed
scale, with a **caliper** (two arms joined by an arch) bracketing the selected
one. The labels are **rotated 90°**, and that is what makes it work — upright,
only two names fit and the scale had to slide; on their side all seven fit and
nothing moves but the caliper. It takes two slots and drags **horizontally**,
because you cannot nudge an algorithm while reaching for a dial.

**The caliper is ONE animated position, read by all three pieces.** The
`Behavior` sat on each arm's `x` while the arch read the target directly, so
every change sent the arch straight to the new option and the arms slid after
it — for the length of the transition the instrument came apart into an arc and
two unrelated ticks, which is the exact fault raising the ruler had fixed in
*layout*, reintroduced in *motion*. **A still frame of a frozen surface can
never catch that**, which is why it survived every screenshot review.

**A SCALE CAN BE ASKED TO SHOW A VALUE IT HAS NO NAME FOR, and that is the
one state on this surface that means *the instrument holds something this
control cannot say*.** The caliper is a claim about WHICH option, so when no
option matches there is no caliper at all; the raw number stands in its place,
in the arch's own lane — free exactly when this is shown — captioned `NOT ON
THIS SCALE`, at full ink where every option label has gone dim.

```
    8 · NOT ON THIS SCALE          ⌒                    On
                                 │   │        ← the caliper it replaces
      Off        On              Off  ⌐
```

It is **not** `staleValues` and the two must not be folded together, however
similar they look:

| | what it says | what is drawn |
|---|---|---|
| `staleValues` | *we do not know yet* — the device is 1.4 s behind a recall | the reading goes, the label and the well stay |
| unnamed | *we know exactly, and this scale has no name for it* | the caliper goes, the number appears |

Hiding an unnamed value the way a stale one is hidden would throw away the only
fact there is — and the number is what somebody would quote into
`docs/WHAT_IS_ADJUSTABLE.md` when asking what CC 9 = 60 means. The notice IS
hidden while stale, for the mirror reason: the number on screen then belongs to
the preset just left, so captioning it would assert something about a preset
that is no longer loaded.

Not a corner case. CC 9 takes five values across the 529 vendor factory presets
and the map names two of them, so **42 of the 133 presets that set it were
drawn with the caliper bracketing "Off" while the switch was engaged** — and
silently, because `current` was null and the accent fell back to the category
colour, which is what an untinted option looks like anyway.

CC 9 (`mono_switch`) is `widget: toggle` as of 2026-08-06 and is no longer
`ScaleSelect`'s own illustration — see `ToggleSquare` below, which draws the
identical unnamed-value doctrine on a different shape. `pedal_1` and the
other five parameters still declared `widget: segmented` keep the caliper
this section describes; the doctrine did not move, only which control is
drawn as the running example of it.

**Turning the labels is a general move, not a `ScaleSelect` trick.** The preset
panel's tag chips take it too: upright a tag name needs ~110px and three fit
across the panel; turned, eleven do. Where a name is long and a column is
narrow, the reading direction is the variable to spend.

**`ToggleSquare` renders a discrete choice of exactly TWO, as one square.**
Where `ScaleSelect` lays every option along a scale for a caliper to
bracket, a toggle has nowhere for a second option to hide and nothing to
lay out — so it states the choice the way `MatrixCell.qml`'s own MUTE
button already had, on the matrix editor's selected-point band: the
square's FILL is the state (the second option washes in, the first stays
at rest) and its face carries that option's own label in words. A tap
commits the OTHER option — "the tap flips the SHOWN state, so the request
is always about what is on screen," MUTE's own doctrine, unchanged.

It is sized like a single knob (one `slotWidth` slot, `implicitHeight` 190),
never `ScaleSelect`'s two — the whole point of asking for it was to spend
fewer pixels on a binary choice, and `mono_switch`/`preserve_bend` (the
Playing/Voice merge, 2026-08-06) are the two parameters that use it. It
reads `options`/`matches` through the identical `Theme.optionIndex`
`ScaleSelect` does, so the UNNAMED-VALUE doctrine two sections up transfers
without a special case: a value neither option names shows the raw number
captioned `NOT ON THIS SCALE`, in place of the option's own label, rather
than being silently drawn as whichever option sits first.

The loader refuses a `toggle` with anything but exactly two options —
`loader.py`'s `DISCRETE_WIDGETS` is where `segmented` and `toggle` share
their validation, their options-list handling, and the "first option is the
default" rule, because a toggle IS a segmented control's data with a
different drawing.

Drawn with `QtQuick.Shapes`, never `Canvas` (the software path).

**`ScrollHint`** is the one thing here that is a READOUT and nothing else. Two
lists on this surface can run off the edge of what they are drawn in — the
browser's grid at 670 presets off the bottom, a filter menu's columns off the
SIDE (their overflow axis turned horizontal with the multi-column layout,
2026-08-03, and the hint grew a `horizontal` property for it — same arithmetic,
other half of `visibleArea`) — and neither said so, which left "the list ends
here" and "there is another screenful under your thumb" looking identical. It carries no handler: on glass you flick the list,
and a 4px bar you could drag would be a second way to do the same thing with a
far worse hit rate. It hides itself when everything already fits, because a bar
the full height of a list says "there is more" in exactly the case where there
is not. Drawn from the Flickable's own `visibleArea` rather than taken from
`QtQuick.Controls`, for the same reason the screensavers avoid
`QtQuick.Particles` — an uninstalled module on the Pi is a blank screen, not an
error.

---

## 4. Layout, budgeted to the pixel

```
1280 × 400
├── 52   header      wordmark · PRESETS · status · BPM · tabs
├── 190  macro bay   preset panel (left) + six macros (right)   [persistent]
└── 158  detail bay  the current page's controls                [swaps]
```

- **`slotWidth` is 134** precisely because the FX row — seven controls plus a
  double-wide selector — must fit 1280 with 9px gutters: 1269.
- **Every control is one fixed width**, discrete ones included, so nothing moves
  when the page changes.
- **THE DETAIL ROW STARTS AT x = 0, and the origin is part of the budget.** It
  was anchored to the macro rule at 431 for one revision, on the reasoning that
  the preset panel owed it a margin. It does not: the panel takes the left of
  the MACRO bay only, and the bay below has the whole 1280. That left 849px for
  a row the FX page needs 1135 of, and the sixth dial was drawn past the edge —
  `test_design.py` asserted `used <= 1280` throughout and kept passing.
- **The preset panel column is 190px** and has **none spare**: 190 of 190,
  measured 2026-11-23 (`measure_panel.py`), the tag strip taking whatever the
  rows above it leave. The split ★|`+` row spent nothing — the base before
  saved settings measures the same.
- **The tab strip fills from the macro rule to the panel edge**, sharing the
  span equally. Sized by its captions it had a ragged left edge set by whatever
  seven words happened to need.

Tests assert each of these, because **nothing on screen says when a budget stops
being met** — the last tab simply leaves the panel, and the last row of a column
is simply not drawn.

Layout is **preset panel top left, controls from the left edge below it**.

---

## 5. Affordances

### The keyboard and the text editor

One `Keyboard.qml` serves the browser's search, a saved setting's name and a
Wi-Fi password. Two pages: letters, and `123` (digits and symbols); SHIFT gives
one capital, a double tap within 400 ms locks it (the key reads `SHIFT`, lit
coral), and on the symbols page it is a third set — brackets, `\` and the
backtick — that stays until tapped off. Every key is at least 28 px on every
host. `TextEntryEditor.qml` is the one line of text above it: the field and its
CANCEL / verb (SAVE, RENAME, JOIN) on one row, and a `secret` mode that draws
dots until SHOW and never trims what was typed.

### Wi-Fi

`WifiView.qml` takes over DEVICE's own area: a 40 px head (the connection,
RESCAN, CLOSE), a line of words for what the last operation did, and the list —
visible networks strongest first, the connected one ringed coral, then SAVED,
NOT IN RANGE. Signal is four drawn bars (`SignalBars.qml`) and security is a
word, never a glyph: a face the Pi lacks draws a block character or an emoji as
a box. Destructive actions ask twice; on the network the panel is connected
through, the second tap's warning says the panel and ssh will go offline.

**Everything that leads somewhere says so, in one of three ways:**

- `›` — a section of a dense page that leads elsewhere (patch detail captions).
- `››` — the panel's own bigger mark, beside the preset name.
- **a coloured wash** — a tag you can press. A construction tag (Matrix,
  Setting) is set as plain words, and `showPresetsFilteredBy` refuses it, so a
  filter that could not be seen or removed can never be set.

**Every tap target reacts to being pressed**, through one rule —
`Theme.pressed(base, isPressed)`, which lifts towards ink so it composes with
whatever the control is already doing. This is not cosmetic: there is no cursor
and no hover, and the surface hides the pointer, so **a press highlight is the
only confirmation that a tap landed on the thing it was aimed at**.
`tests/test_press.py` sweeps the live tree and fails on any target that does not
change.

**A press must be abortable, and the abort must be the same gesture everywhere.**
Every `TapHandler` on this surface is on the default `DragThreshold` policy, so
sliding your finger off before letting go cancels the tap and drops the
highlight. That matters most in the preset browser, where a tap loads a sound on
a live instrument and the cells are five across a 1280 panel. The two policies
that describe it better in prose — `WithinBounds`, `ReleaseWithinBounds` — take
an *exclusive* grab, and measured, that made the browser's star recall the
preset it was starring as well.

**The surface has exactly one double tap, and the model arbitrates it.** A
matrix cell opens the value picker on a tap and clears on a double — the only
place on the surface where two tap counts mean two things, introduced by the
owner's 2026-08-03 request and kept unique on purpose: a gesture nobody can see
has to be learned, and the band's empty state is where it is taught. The
arbitration is `Matrix.cellTapped` and a named 300 ms window (`DOUBLE_TAP_S`),
NOT Qt's `exclusiveSignals` — that runs on a platform interval nothing can set —
and the selection still answers on the first tap's own frame, so the press
feedback rule above is not weakened: only the picker's *opening* waits. The
failure mode is deliberately asymmetric: a second tap that wanders to a
neighbouring cell re-selects instead of clearing, so a shaky double tap moves
the selection and never loses a connection. The spec:
`docs/superpowers/specs/archive/2026-08-03-matrix-editor-interaction-design.md`.

**A control with two jobs wears the state that says which — the browser's ✕.**
With text in the search box the ✕ CLEARS it and the browser stays; only an
empty search lets it dismiss the panel (2026-08-03 — it dismissed
unconditionally before, so a typed search cost the whole browser). The two
jobs must not render alike: while it would clear, the glyph and border wear
coral — the accent the Theme scopes to *what the USER did*, and the same
coral the field's own typing border uses, so the ✕ visibly belongs to the
field it is about to act on. Grey means it will close, like every other
modal's ✕. The stated cost: **closing while searching takes two taps**, which
is the conventional pattern and is deliberate — the second tap follows the
first on the same control, and picking a result still dismisses whatever the
search holds, so the panel is never trapped. It clears the SEARCH ALONE:
`clearBrowse()` drops the filters too, and a ✕ beside the search field must
not act on three menus it does not sit next to. The same reasoning as the
value palette's first swatch drawing as the empty cell it produces: a control
that does two things without saying which is a control somebody learns by
being burned. `tests/test_browser.py` asserts the effect in both states and
that the two faces differ; `render_ui.py --search TEXT` is how to look at
them.

**The row that is never hidden is where the tools live.** The patch detail's
hero row — name, view segments, actions, the ✕ — is the one part of the modal
every view keeps, so the matrix's VERIFY and HELP sit there rather than behind
the `⋯` dock the first draft of the redesign gave them (the owner: "because
that row isn't hidden ever, expand the ... items into the menubar"; the spec's
postscript records the reversal). Each button appears only on the view whose
subject it acts on — VERIFY, HELP and RESET on MATRIX; RE-READ elsewhere,
because VERIFY commissions the identical read and also judges it — and the
write verdict rides VERIFY's edge, the job the dock handle's edge used to do.
The one exception to "never hidden" is deliberate: **the value picker collapses
the hero and the navigator** ("on the value picker, remove the hero and
navigator, making the tap targets bigger"), spending their 85px on 38px
swatches, and the band's CANCEL is then the only exit — which is why it is
168×36 and why the picker cannot dismiss the whole modal from under a
half-made choice. The band while picking is **HELP · CANCEL · MUTE**, left to
right (the owner's later "put mute/unmute onto the value picker - and move
cancel over to the left of it", and "add help to the value picker"): HELP is
a detour whose CLOSE returns to the picker, MUTE leaves the palette up
because a mute chooses no value — over a still-empty cell it is disabled for
the picker's whole life, since choosing a value is what closes the picker —
and CANCEL stays the only thing that changes where you are. All three clear
the 28px finger minimum (96/168/84 × 36). INFO's door is not on this row at all: it is the preset
panel's own button, just under PATCH, because the provenance is a fact about
the capture rather than the sound.

**A map of a thing bigger than the panel draws its HOLES.** The matrix
navigator is sixty-one columns in 1264px — a bar per column, its height the
column's load — and until 2026-08-05 it drew a bar for every column, because
the height had a 2px floor. An empty column was therefore a very short bar in
the same place at the same baseline as a loaded one, and sixty-one of them read
as an unbroken ruler with some taller ticks; the strip answered *where in the
matrix is this preset* with "everywhere". A bar is drawn only where there is
something now, and the gutter between two bars is 30% of the pitch rather than
2px of 20.7 — at the old duty cycle two adjacent loaded columns met with a
hairline seam and read as one 40px block, which is `PatchRibbon`'s recorded
failure at `px: 5` arriving by a different route. **The rule: on any strip
whose job is to show a shape, zero must draw as nothing, and the gap between
two neighbours must be a share of the pitch and not a pixel count** — the pitch
is `width / n` and the container decides the width.

**A window on something longer says how far the rest of it runs.** The coral
frame over the twelve columns the grid is showing gained two whiskers on
2026-08-05 ("the orange box should show it is showing PART of the patch"):
collinear with the frame's own top edge, one each side, each running out to the
outermost loaded column on that side and ending in a tick there. A dimension
line rather than a count (28px of strip has no room for 12px type without
shortening the load bars) and rather than a yes/no chevron (most presets have
patch outside a twelve-column window, so a mark that is present or absent would
be present nearly always, and a signal that is nearly always on is furniture).
It carries HOW FAR, which is the fact that decides how far to drag — and when
the window covers the whole patch neither whisker is drawn, which is the state
that makes the other one mean something.

**Orange is the unsaved edit, and only that.** `Theme.edited` — a derived
alias of `character`'s held sample (#F99014, hue 61), never a hand-typed hex —
rings any matrix cell whose state differs from the preset AS IT LOADED, which
is what RESET puts back. It composes with the selection (the ring insets under
the coral outline) rather than replacing it; coral stays what the USER chose,
red stays what is wrong. RESET's own caption is the legend: `n changed`,
`as stored`, or `stored state unknown` when there is no baseline to judge by.

**A way out that is not an action.** A filter menu has no scrim and nothing
around it means "not this", so until it shut itself the only exits were a second
tap on its own button or a tap on another one — both things you do in order to
do something else. It now closes on its own, on **two** countdowns, because a
menu you are reading and a menu you have just used are in different states:
**6000ms** untouched, **1200ms** after a choice. The 6000 was calibrated when
Character was a single scrolling column read in four or five flicks, and at the
800ms this started as the menu shut in the middle of being read — a worse fault
than the one it fixes. The multi-column layout (below) put the whole group on
screen at once and the figure deliberately did not move: it is a READING budget,
not a scrolling one, and 37 entries take seconds to read however they are
arranged. A choice is a statement that you found what you came for; going back
to the list gives the reading budget back. A finger resting on it stops the
countdown outright, which `Flickable.moving` cannot see and a `PointHandler` can.

**A filter menu is multi-column, and its overflow axis is sideways.** The panel
is 1280×400 — wide and short — and until 2026-08-03 the menus used only its
height: a single column held about eight rows, so Character's 37 codes lived
behind four flicks. Entries now fill a column top to bottom and then the next
column rightward; the column count absorbs the group, so vertical scrolling is
structurally impossible. The panel grows to the RIGHT of its own button first,
slides LEFTWARD when the surface's right edge runs out (one clamp in `place()`
carries the whole fill order), and only when the full width is spent does the
lane scroll — SIDEWAYS, with a horizontal `ScrollHint` saying so. Rows are
balanced across the columns the count settled (ten Category codes draw 5+5, not
8+2), which never adds a column and stops the panel covering results for dead
space. **Measured**: the full 39-code Character table — the superset of any
library's biggest menu — fits in five columns of the ~1262px cap, so the
sideways scroll is unreachable through the tag tables as shipped. It is kept as
the stated backstop because the cap is derived from MEASURED text and the Pi
measures text differently from the Mac: the day a group outgrows the surface,
the degradation must say so rather than clip entries in silence.
`render_ui.py --filter GROUP` renders the real menus, and `--overflow N` is the
only way to look at the provoked states (`~48` the leftward slide, `~120` the
sideways scroll); `tests/test_filter_menu.py` asserts both.

**A modal must DISABLE what is behind it, not merely cover it.** A `MouseArea`
above a `TapHandler` does not stop it — pointer handlers get their own delivery
pass. `Main.qml` gates the surface on `win.modal`; `enabled: false` is what
actually works. Qt Quick Controls' `Popup { modal: true }` has the identical
hole, so reaching for the framework would not help.

**A popup must be parented INSIDE the rotated surface.** Anything reparented to
`Window.contentItem` is laid out in the unrotated frame — the filter dropdowns
were once drawn 240×381 at (440,890) in a 400-wide window, entirely off-screen.

---

## 6. The trap that cost the most

**QML coerces a string to a `color` on ASSIGNMENT, never as a function
ARGUMENT** — and every generated colour table holds strings.

```qml
color: Theme.tagColour(c)              // right — coerced on assignment
Theme.fade(Theme.tagColour(c), 0.5)    // WRONG — .r is undefined
```

`undefined` makes the arithmetic NaN and `Qt.rgba(NaN, NaN, NaN, a)` is
**#000000**. Anything in `Theme` that reads a colour's channels must go through
`Theme.asColour()` first.

Nothing warns. The tables are correct, the QML loads clean, `gen_hues --check`
passes, and black on a near-black panel reads as "subtle" in a screenshot. The
page-identity wash shipped **not rendering at all**, and two design notes were
written up rationalising what was actually a bug. Only *calling* the function
and looking at the result finds it — v1's `tests/test_colour.py` did exactly
that (removed 2026-08-02 with v1's suite; git history).

---

## 7. Motion

**One blink rate: 0.5 Hz.** The offline notice, the wait mark and the reading
indicator all share it, so the panel has one rhythm rather than a collection.

**Every animation is gated on the thing it reports.** An idle panel carries no
repeating animation at all, which matters on a 1 GB Pi that is switched on for
hours. `running` and `visible` come off the same condition.

**Direct manipulation must never animate** — animating a drag is
indistinguishable from lag. `easeTouch` 90ms for touch, `easeExternal` 180ms for
externally-driven changes, `easeDim` 900ms for the idle dim. `UiConfig.freeze_animations()`
zeroes all three so a test or a screenshot never catches a half-finished
transition; **a literal duration cannot be frozen**, so anything that needs
testing must use a Theme constant.

**All eight screensavers are built from `Rectangle`, `Repeater` and
transforms only.** `QtQuick.Particles` is not installed on the Pi, and
`ShaderEffect` cannot be written once for Qt 5 and Qt 6. Curves are drawn as
dots, which at this size reads better than a stroke and batches into one draw.
The spectrogram (2026-08-09) joined this five as a sixth — the MIDI ring's
raw bytes, scrolling — and was REPLACED 2026-12-01 by three pieces drawn from
the loaded patch and the most recent notes (`horizon`, `reactor`,
`constellation`; `docs/superpowers/specs/2026-12-01-patch-savers-design.md`),
under the same rule: `Canvas` is banned outright.

**REMOVED 2026-09-25, on the owner's call: the molecule and the chain.** The
grammar below is kept as the record of what was built and why —
`git log --diff-filter=D --name-only -- osmose/qt/qml/Osmose/MoleculeSaver.qml`
finds the piece — and the pieces now are the five 2D ones above plus the
three patch pieces.

**THE OTHER TWO WERE A REAL 3D SCENE, FROM 2026-08-05.** By request — *"make
molecules and chain both be 3d not 2d"*, and, on what it was for, *"3d
textures and shapes instead of 2d ... make the molecules look like spheres,
and the empty circles be translucent spheres"*. The Qt 5 half of the reason
above expired when v1 was deleted, and `PySide6-Addons` is on both machines.

The grammar the two pieces share, which is the thing that must survive any
retuning of them:

| | |
|---|---|
| a DESTINATION column | an **opaque lit sphere**, in its section's hue, sized by fan-in |
| a SOURCE row | a **translucent glass sphere**, larger than any destination and UNCOLOURED — the patch is coloured by where a signal GOES, so a source has no section to wear |
| a CONNECTION | a **cylinder** in the value palette's colour for what it CARRIES, bowing under the drag |
| a CHAIN or SPINE | a thinner, fainter, uncoloured cylinder — what the INSTRUMENT wires, under what this preset does |

A source was an outline until that day, hollow precisely so it could not be
read as a destination. Translucency plus size is what carries that distinction
now, and it carries it better: an outline at four metres is a dot.

**What tells the molecule from the chain**, in the order a viewer notices:
the LAYOUT, which is the real distinction and always was — a sphere of columns
against a twisting strand with a spine down it; the FINISH, matte dielectric
against polished; and the stick weight. Lighting used to be the chain's
distinction and cannot be any more, because Qt Quick 3D lights everything.

**Four `Model`s carry the whole object, and that is not an optimisation, it is
the only shape that works.** A Qt Quick 3D `Model` costs ~0.075 ms of CPU a
frame on this Pi and the committed patch is 57 objects before a bond is bent.
Everything is an `InstanceList` — and instancing needs OpenGL ES on this
board, or Qt draws one white cylinder and says nothing.
`docs/QUICK3D_FEASIBILITY.md` §4b.

**A piece that has no instrument behind it should be honest about something
else.** The aurora is the one piece drawing nothing the Osmose knows, so what
it draws instead is a REAL sky: 136 Yale Bright Star Catalogue entries
projected for Detroit — the city's midpoint, 42.35 N, 83.10 W, at a stated
moment — under
curtains whose colour follows their own intensity the way the emission
actually does, green at low energy and pink at high. The energy and the tilt
are rolled on every activation so no two showings are the same night.
Recognisability is the whole argument for the effort: a Big Dipper anybody can
find is a place, and scattered dots are wallpaper. That is why the projection
is stereographic (conformal, so the figures are the right SHAPE) rather than
the plate carrée that fills a letterbox better and made the bowl a third too
broad. `StarField.qml` and `docs/TRAPS_SURFACE.md` carry the derivations.

---

## 8. Things that were tried and are worse

Recorded so they are not re-litigated:

- **Dimming an unused control** leaves something that still asks to be read and
  still invites a finger. Removing it outright is better — accepted even though
  it reflows the row.
- **A bright pill for the active tab** pulls the eye off the controls. A wash at
  the page's own strength plus a 2px border does the job quietly.
- **Chips for 37 Character codes** had to be tiny and still overflowed a strip
  that scrolled sideways, so an active one could sit where you could not see it.
  A shut dropdown is one target with a readable label.
- **A position counter on `ScaleSelect`** ("6 / 7") repeated what the control
  already showed while nothing named the parameter.
- **A block of type as a tap target.** The preset name opened the patch detail
  for two revisions. 340px of type that silently does something is a target
  whose edges you cannot see, so a tap meant for a tag — or for nothing —
  opened a modal. Every target on this panel now looks like one.
- **An `(i)` that navigates.** The glyph beside the name changed from `››` to
  `(i)` while its destination stayed the browser. A direction and a question
  are not the same affordance, and an information mark that takes you somewhere
  else is a lie the second time you use it.
- **The build stamped on a control.** It rode above the FX algorithm tile as a
  `ScaleSelect` footnote — furniture inside a live control's well, moving
  whenever the tile did, and (through a shared delegate) drawn on all six
  scales rather than the one the comment claimed. It is a fixed corner now.
- **`Grid` with both `rows` and `columns` pinned.** It does not re-lay-out when
  its delegates arrive late: eleven visible chips, a model holding eleven, and
  a grid reporting `353x0`. Use a `Row` for a row.
