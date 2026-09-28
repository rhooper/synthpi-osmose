# The v2 surface — design direction

What the panel should look like after the rewrite, and why. The companion to
`2026-07-31-v2-architecture-design.md` §8, which says how the UI layer is
*built*; this says what it is meant to *be*. It extends `docs/UI_DESIGN.md`
rather than replacing it, and every place it disagrees with that file is named
in §5 with the argument attached.

Written after rendering the current surface at every state `render_ui.py` can
produce and looking at the pixels, not after reading the documents. Two
rendering caveats apply throughout and are not chased: `render_ui.py`
rasterises with QPainter and always antialiases, so the badge's
one-device-pixel stripes are softer in every PNG below than they are on the
panel; and it renders at rotation 0, so nothing here can be evidence about
rotation.

> **Decided, 2026-07-31.** All four proposals are accepted, and so is the risk.
> The answered ring, the type-scale naming with the reading moved to `ink`, the
> badge's lightness ladder and separator notch, and dropping the wordmark from
> the header's left lane all go into the B-stage rebuild. **The card is taken
> too** — it is built at B6 with the other idle states, replacing the 50% dim
> overlay that `idle.py`'s own header admits saves no power and does not rest
> the panel.
>
> What that means for the rest of this document: §2 through §6 are the
> specification the B stages build to, not a proposal. §7 (what was cut on
> self-critique) and §9 (what was deliberately left alone) stand as written —
> they record the reasoning for the things that are *not* changing, which is
> the half of a design pass that usually goes unwritten.
>
> Two obligations follow from taking the card. It is a **second layout inside
> the same 400px**, so it needs its own budget test — nothing on screen says
> when a budget stops being met, and that is doubly true of a state you only
> see after three minutes of not looking. And the cross-fade into it can only
> be judged running on the panel, which means it is confirmed from the log and
> by eye at the instrument, never from `render_ui.py`.

---

## 1. What I saw

### 1.1 What is working, and should not be touched

**The shell is right.** 52 header + 190 macro bay + 158 detail bay reads as
three bands instantly, and the persistent macro row is the single best decision
in the layout: the six controls you reach for mid-phrase never move, on any
page, so muscle memory is possible on a surface with no detents. Everything
else on the panel is arranged around that fact and should stay arranged around
it.

**The colour system does what it claims.** Sampling the arcs out of the renders
confirms it rather than taking it on trust — five different category hues on
the badge come back at relative luminance 134.4, 134.8, 135.5, 137.4. That is
the equal-lightness property holding to within 3 units of 255 across a quarter
of the wheel. The consequence is visible on the pages: the FX detail row reads
as *time · character · filter · filter · envelope · envelope*, which is a
sentence about the algorithm, and the Output row separates its two gains from
its three compressor terms without a divider or a caption.

**The knob's two marks are genuinely two marks.** The wedge is the reading and
the arc is the magnitude, and on a row of six sitting near their defaults the
arcs are what tell them apart — exactly as the component's own comment claims.
The mod-slider glow at cutoff's rim is the best piece of information design in
the project: an attribute of the control that is not its value, drawn on the
ring, costing no space and reading in one glance.

**The scan modal respects what it is asking for.** Three named options with
their prices in minutes, a progress bar, a count, a time remaining, and the
name of the preset currently being read. A modal that is about to take the
instrument away for twenty-one minutes should look like that.

**The patch detail's footer is provenance on screen.**
`943 msg · streams 0 1 5 6 12 14 15 20 · 72 matrix · 0 formula · complete` is
the surface telling you how it knows what it is showing you. That line is the
seed of the whole direction below; the rest of the panel does not yet do what
that line does.

**`--stale` is honest and it is legible.** The wells and labels stay while the
arcs, pointers and readings go, so a row of six is still six countable things
during the second and a half when the panel does not know. That is the correct
answer and it was not obvious.

### 1.2 What the renders show that the documents do not

**The reading and its own caption are the same colour.** `KnobDial.qml:450`
draws the value `held ? Theme.ink : Theme.inkDim`, and `labelTint` defaults to
`Theme.inkDim`. So at rest the number and the word above it are drawn at
identical weight, and the hierarchy between them exists only while a finger is
on the control — that is, precisely when you are already looking at it. In the
crop of `cutoff`, "cutoff" and "96" have the same presence. The number is the
information.

**The type scale is documented as five sizes and is eight numbers.**
`sizeValue` 30, `sizePreset` 21, `sizeLabel`/`sizeTab` 17, `sizeMicro` 12 — and
then three more values at **five literal sites** across four files:
`pixelSize: 40` for the preset name (`Main.qml:760`) and the offline notice
(`OfflineNotice.qml:42`), `pixelSize: 46` for the arp tempo (`ArpPage.qml:58`),
and `pixelSize: 19` twice more — the browser cell (`PresetBrowser.qml:180`) and
the tag chip (`Main.qml:803`). The literals are easy to miss with a naive grep,
because each sits inside a `font { family: Theme.…; pixelSize: N }` block and so
looks like a line that already goes through `Theme`. The preset name, the
browser cell and the tag chip are three of the four things most read on this
panel. The trap list already has the general form of this: *a literal
duration cannot be frozen, so anything that needs testing must use a Theme
constant*. Fonts are layout here, so a literal size is worse than a literal
duration — nothing can budget-test a number that has no name.

**Half the detail bay is empty on two of the seven pages.** EQ draws three
slots (420px of 1280) and Voice draws one knob plus a double-wide selector
(also 420). That is 860 × 158 px of black on both. FX, Output and Playing fill
their rows; Assign and Arp are between.

**The colour system's third state band expresses nothing.** `hueProvisional`
(L 0.55, C 0.020) is generated, tested by `gen_hues.py --check`, and documented
at the head of `Theme.qml` — and `osmose.yaml` has eighteen tier-B controls of
which `probe_results.yaml` confirms every single one. So no control on the
shipped surface is provisional, and the colour grammar in practice is
**two states on a twelve-hue wheel**, not three. That is not a fault; it is a
mechanism that did its job. It matters here only because it sets the price of
adding a fourth band: a fourth band would be the second one expressing nothing.

**The badge's silhouette reads; its section colouring does not.** Sampled from
the render: lit stripes ≈ 135 relative luminance, the unlit ground ≈ 56,
chassis ≈ 7. Lit-versus-unlit is a 2.4:1 luminance ratio and survives at one
pixel. But all five *sections* come back within 3 units of each other, because
equal lightness is the whole point of the scheme — so at one device pixel the
section is carried by hue alone, and hue is the one channel a single pixel
cannot carry. The eye's own chromatic aberration defeats it before the panel
gets a chance to. The badge is a working silhouette with a decorative colour
layer that is being asked to be informative.

**The dim state does nothing, and `idle.py` says so in its own header:** "It
saves no power. And it does not rest the panel." It is a 50% black overlay for
the window between three minutes and ten. Everything on the panel gets harder
to read and nothing gets easier.

**The header's left lane is 430 × 52 holding a wordmark and a tempo.** The
wordmark is the only element on this surface that tells you something you
already know — you are touching the instrument, and its name is printed on the
chassis six inches away. It also sits in the lane the status indicator has to
share: `tests/test_header.py` records that "SCANNING 3/9" was shortened to
"SCAN 3/9" because the lane is 195px and the longer word needs 244 on the Pi.

**Nothing on the panel distinguishes a reading the instrument confirmed from a
reading we sent.** This is the gap. `stale` covers the ~1.4 s after a recall,
and the reading indicator covers a dump in flight. But once a dump has landed,
every value on the panel looks identical whether it came from that dump or from
a drag you did four seconds ago that the device has not yet echoed. The v2 spec
states the underlying fact plainly in §4.7 — *only a preset load triggers a
dump; front-panel edits to FX, EQ and the rest are not announced* — and the
idle poll only runs after the panel has been left alone. So the window in which
the panel is guessing is real, is roughly ten seconds long, happens every time
you touch anything, and is currently invisible.

---

## 2. The direction: ask, answer, remember

One idea, and every token below is a job inside it.

> **The panel is the instrument's logbook, not its mirror.** It cannot see the
> Osmose. It can only remember what it was told, record what it asked for, and
> say which of the two it is showing you.

`UI_DESIGN.md` already gives colour two channels — *hue means identity, chroma
means state*. v2 names two more and adds no colour:

| channel | carries | why it, and not something else |
|---|---|---|
| **hue** | what a control MEANS | unchanged |
| **chroma** | rest / held / provisional | unchanged |
| **form** | how a reading is KNOWN | a closed shape versus an open one survives at an angle, in the dark, and at one pixel; a fourth colour band would not, and would be the second band expressing nothing (§1.2) |
| **lightness** | how far away a thing is meant to be read from | the one channel a single device pixel can actually carry, and the one the badge is currently not using |

### 2.1 Colour — the generator's rules

The generator stays the authority. `gen_hues.py` keeps emitting every table and
`--check` keeps policing them, because a hand-edited hex silently breaks the
equal-lightness property the whole scheme rests on. Two rule changes, both
inside the generator.

**Rule change 1 — a ribbon band, where lightness carries the section.**

A new table `hueRibbon`, keyed by the five ribbon sections rather than by
category, sampled at the section's existing category hue and at a **lightness
ladder**:

```
master   L 0.86   effects  L 0.80   filter  L 0.74
bank     L 0.68   shape    L 0.62        all at C 0.10
```

The hues stay exactly what `PatchRibbon.sectionCategory()` already maps
(master→level, effects→mix, filter→filter, bank→tone, shape→time), so nothing
about identity moves and `test_the_deployed_category_spines_did_not_move`
cannot notice. What changes is that the badge acquires *texture*: five bands of
visibly different weight, readable in monochrome, in peripheral vision, at
one pixel — with hue confirming the reading when you look straight at it
instead of being asked to carry it alone.

Why lightness and not more chroma: chroma at one pixel is worse than useless,
because a saturated one-pixel stripe fringes. Lightness at one pixel is the
only thing that is exactly what it says.

Why a *ladder* and not five arbitrary lightnesses: the sections run in the
matrix's own column order, so a ladder means the badge reads left to right as
*how far down the instrument the patch is doing its work*. A patch that lives
in the banks looks different in silhouette from one that lives in the filters,
before any stripe has been identified.

The band sits at C 0.10 — above `rest` (0.085), below `held` (0.170), and far
below the status band (0.19–0.21), so `test_the_status_band_is_more_chromatic_than_every_identity_band`
still passes. Its top lightness (0.86) exceeds `held` (0.75), which is
deliberate and needs saying out loud: **the badge is the only element on the
surface allowed to be brighter than a control under a finger**, because it is
eight pixels tall and a control is a hundred and ten.

**Rule change 2 — the separator column drops to chassis.**

Column 11 of the matrix is `cSep`, "no column selected", and can never be lit.
It is currently drawn in the same unlit grey as every other dark column, so the
badge is one undifferentiated 61px bar. Drawing that one column at `chassis`
puts a **notch** in the badge at the place the instrument itself has a
division. The eye can then locate a lit stripe *within a region* rather than
counting sixty-one columns from the left. One column, one colour, and the
badge becomes countable.

**The named values.** Four unchanged, two new, and one changed use:

| name | value | job |
|---|---|---|
| `chassis` | `#090705` | the ground behind everything — and now the badge's notch |
| `well` | `#191512` | a control's recessed slot |
| `ink` | `#EEE6E0` | the information. **Now the resting colour of every reading**, not just a held one |
| `inkDim` | `#99908A` | labels and captions only, from here on |
| `ribbonGround` | `fade(ink, 0.22)` ≈ `#3B3835` | the unlit column. **Unchanged**, and deliberately so — it is what makes the badge's extent fixed, which is what makes a sparse patch and a dense one comparable |
| `hueRibbon[section]` | generated, five values | the lit column |

### 2.2 Type — the roles and the scale

Five names for eight numbers is not a short scale, it is an unfinished one.
Seven names, no new sizes on screen:

| name | px | role |
|---|---|---|
| `sizeHero` | 46 | one number read while the hands are busy. The arp tempo, today's literal |
| `sizeName` | 40 | a thing read from across the room: the preset name, the offline notice. Both literals today |
| `sizeValue` | 30 | a reading in a row of six, read at arm's length |
| `sizePreset` | 21 | a preset name in a list |
| `sizeLabel` / `sizeTab` | 17 | what a control is; where a tab goes |
| `sizeMicro` | 12 | provenance, footers, the build stamp |

The rule that makes this worth doing: **no `pixelSize` literal anywhere in
`qml/`.** Not a style preference — every width budget on this panel was
measured against Piboto Condensed, and *nothing on screen says when a budget
stops being met*. A size with a name can be swept, budgeted and re-measured
when the font resolution changes; a literal in one of three files cannot. This
is the same argument the trap list already makes about literal animation
durations, and it applies harder here because a font is layout and a duration
is not.

**One role change, and it is the largest single legibility gain available for
one line of QML.** The knob's reading moves from `inkDim` to `ink` at rest.
Today the number and its caption are the same colour, so the panel's most-read
element is drawn at the weight of its own furniture, and the distinction is
made only under a finger. `inkDim` becomes labels-only. Nothing moves, nothing
reflows, no budget changes.

### 2.3 Layout — the vertical budget, and what earns its pixels

**52 + 190 + 158 stays exactly as it is.** Nothing below moves a band edge,
adds a row, or changes `slotWidth`. Every layout budget test —
`test_layout_budget_still_fits_1280x400`,
`test_every_page_fits_with_double_wide_selectors`,
`test_macro_row_and_widest_detail_row_both_fit`,
`test_the_detail_row_starts_at_the_left_edge_of_the_panel`,
`test_the_panel_fits_its_190px`, `test_the_whole_tab_run_still_fits_the_panel`
— passes unchanged, and that is a design constraint I accepted rather than a
coincidence. The gains below all come from replacing what is *inside* a band,
not from moving one.

One thing inside a band changes: **the header's left lane loses the wordmark
and becomes the machine line.** Left to right in 431px:

```
◆ MEASURED · 4 ASKED                                          120 ● BPM
```

- It says what the surface knows, in the place a left-to-right layout is read
  first, on a device whose one hard problem is that it cannot see what it is
  controlling.
- The wordmark is permanently-lit pixels carrying no information, on a panel
  with no backlight control and no DPMS, where the only burn-in tool is a
  screensaver ten minutes away. Static bright pixels are a hardware liability
  here, not a taste question, and this is the least defensible set of them.
- It buys the status lane back to roughly **285px from 195**, which clears the
  244px "SCANNING 3/9" needs on the Pi. That is a concrete recovered word, and
  the test comment that records the loss is the evidence.
- The lane is **inert text.** It is not a tap target, and §8's ledger is
  specific about why: *a block of type as a tap target* is a target whose edges
  you cannot see. The BPM stays a button because it already looks like one.

### 2.4 The form channel — the answered ring

`KnobDial.qml:423` draws a 1px ring two pixels clear of the hub, with the
comment: *"Purely a detail line — it says nothing."* It already has an
`objectName` so a test can find it. It becomes the surface's statement of
provenance:

> **A closed ring around a reading means the instrument said so. An open ring
> means we did.**

- **Closed** — the value came from a dump. The panel is a mirror of it.
- **Open** (the ring is simply not drawn) — the value is what we last sent. The
  device has not echoed it, and until it does, this number is a belief.

The cycle is real and short. You drag a macro; the ring opens on release. The
idle poll runs only once the panel has been left alone, so ten seconds later a
dump goes out and the ring closes about 1.4 s after that. **If the device
refused the value, the reading also moves at that moment** — which is the
instant you learn, and the open ring is what tells you an instant like that is
still possible.

The same mark on the other two forms, one contract property, three renderers:

| form | closed | open |
|---|---|---|
| `KnobDial` | the hub hairline is drawn | it is not |
| `ValueWell` | a 1px rule across the slot's top edge | no rule |
| `ScaleSelect` | the caliper's arch is solid | the arch is drawn as its two end ticks only, arms unchanged |

Three properties make it safe rather than noisy:

1. **It never moves the reading.** The ring is 2px clear of the hub and touches
   neither the wedge nor the arc, so it cannot be confused with the value.
2. **It is absence, not addition.** The settled state — everything confirmed —
   is the state with the *most* marks on it, so the panel is quietest when it
   is most certain. A surface that adds an alarm when it is guessing trains you
   to ignore alarms.
3. **It composes with `stale` instead of competing.** Stale removes the arc,
   the wedge and the reading; the ring is around a reading, so a stale control
   has nothing to be open or closed about and the question does not arise.

The header's summary is the count: `4 ASKED` means four readings on this
instrument are ours. At zero the clause is not drawn.

---

## 3. Wireframes

Scale below: **1 character ≈ 13 px**, 98 columns to 1280. Column ruler on the
first figure only.

### 3.1 The shell — three options for the header's left lane

```
        0        100       200       300       400   431
        |---------|---------|---------|---------|-----|

A — today
┌──────────────────────────────────────────────────────┬───────────────────────────────────────┐
│ ⌐ OSMOSE   [READING DEVICE]        120 ● BPM         │PRESETS│ FX │ EQ │OUT│VOI│ASN│PLY│ARP│
└──────────────────────────────────────────────────────┴───────────────────────────────────────┘
   ^ 90px of wordmark        ^ 195px lane, too narrow for "SCANNING 3/9"

B — proposed: the machine line
┌──────────────────────────────────────────────────────┬───────────────────────────────────────┐
│ ◆ MEASURED · 4 ASKED                   120 ● BPM     │PRESETS│ FX │ EQ │OUT│VOI│ASN│PLY│ARP│
└──────────────────────────────────────────────────────┴───────────────────────────────────────┘
   ^ ~285px lane. READING DEVICE and SCANNING 3/9 both fit here and outrank the resting text.

C — rejected: state in the panel, wordmark kept
┌──────────────────────────────────────────────────────┬───────────────────────────────────────┐
│ ⌐ OSMOSE                               120 ● BPM     │PRESETS│ FX │ EQ │OUT│VOI│ASN│PLY│ARP│
├──────────────────────────────────────────────────────┴───────────────────────────────────────┤
│ ▮▯▯▮▯ … badge                              ◆ MEASURED │
│ vintage wide bass                                 (i) │
```
C fails on the preset panel's budget: the panel has 6px of 190 spare and the
state word needs a row. It also puts a statement about the *instrument* inside
the block that describes the *preset*, which are two different subjects.

### 3.2 The FX page — a full detail row, with the answered ring

`(o)` is a closed ring: the instrument confirmed it. `(·)` is open: ours,
unechoed. Here the player has just moved `detune` and `feedback`.

```
┌──────────────────────────────────────────────────────┬───────────────────────────────────────┐
│ ◆ MEASURED · 2 ASKED                   120 ● BPM     │PRESETS│ FX │ EQ │OUT│VOI│ASN│PLY│ARP│  52
├──────────────────────────────────────────────────────┼───────────────────────────────────────┤
│ ▮▯▯▮▯▯▯▮▯▯│▯▮▯▯▯▯▮▯▯▯▯▮▯▯▯▯▯▯▯▯▮▯▯▯▯▯▯▯▯▯▯▯▯▯▯▯▯▯   │ cutoff  reson  detune envAmt envTim drive│
│ vintage wide bass                                (i) │  ╭──╮   ╭──╮   ╭──╮   ╭──╮   ╭──╮  ╭──╮│ 190
│ by S.Gulluni                                         │ (( 96)) (( 38)) (·112)) (( 64)) ((24)) ((81)│
│ ▯│▯│▯│▯│▯│▯│▯│▯│▯│▯│▯│▯   twelve tag chips, on side  │  ╰──╯   ╰──╯   ╰──╯   ╰──╯   ╰──╯  ╰──╯│
├──────────────────────────────────────────────────────┴───────────────────────────────────────┤
│ ╭────────╮ ╭─────╮ ╭─────╮ ╭─────╮ ╭─────╮ ╭─────╮                                           │
│ │FX Type ║ │FX Mix│ │ LPF │ │offset│ │feedbk│ │time │                                        │ 158
│ │ ⌐LPF   ║ │((70))│ │((15))│ │((103))│ │(·45))│ │((90))│                                     │
│ ╰────────╯ ╰─────╯ ╰─────╯ ╰─────╯ ╰─────╯ ╰─────╯                                           │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
  ^ badge now has a notch at the separator column and five weights of stripe
```

### 3.3 The EQ page — a sparse detail row, left sparse

```
├──────────────────────────────────────────────────────┴───────────────────────────────────────┤
│ ╭─────╮ ╭──────╮ ╭─────╮                                                                     │
│ │Tilt │ │ Freq │ │EQ Mix│                                                                    │ 158
│ │((112))│ │((1.4))│ │((24))│                    ← 860px, deliberately empty                  │
│ ╰─────╯ ╰──────╯ ╰─────╯                                                                     │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
```
The alternative considered and rejected is in §7.

### 3.4 The preset panel — 190px, unchanged budget

```
 0                                                   431
┌──────────────────────────────────────────────────────┐
│ ▮▯▯▮▯▯▯▮▯▯│▯▮▯▯▯▯▮▯▯▯▯▮▯▯▯▯▯▯▯▯▮▯▯▯▯▯▯▯▯▯▯▯▯▯▯▯▯▯   │   8   badge — five weights + one notch
│                                                      │   6   spacing
│ vintage wide bass                                (i) │  48   sizeName 40
│ by S.Gulluni                                         │  20   sizeMicro 12
│                                                      │   6   spacing
│ ┌─┬─┬─┬─┬─┬─┬─┬─┬─┬─┬─┬─┐                            │  96   twelve 28.5px chips, names turned
│ │C│B│B│D│W│O│V│P│S│A│W│S│                            │
│ └─┴─┴─┴─┴─┴─┴─┴─┴─┴─┴─┴─┘                            │ ───
└──────────────────────────────────────────────────────┘ 184, 6 spare — as today
```

Nothing in the column moves. The badge changes colour and gains a notch inside
its existing 61 × 8.

### 3.5 The card — the rest state (the risk; see §6)

At three minutes idle, instead of a 50% overlay:

```
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ ◆ MEASURED                                                                         120 BPM   │
│                                                                                              │
│   ▮▯▯▮▯▯▯▮▯▯│▯▮▯▯▯▯▮▯▯▯▯▮▯▯▯▯▯▯▯▯▮▯▯▯▯▯▯▯▯▯▯▯▯▯▯▯▯▯                                          │
│   vintage wide bass                          cutoff  reson  detune envAmt envTim drive       │
│   by S.Gulluni                                  96     38     112     64     24     81       │
│                                                                                              │
│   Classic · Bass · Big · Dark · Soft · Analog · Warm · Stereo                                │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
```

Wells, arcs, tabs, chip outlines and the whole detail bay are **not drawn** —
not dimmed. The six macro readings keep their x positions, so the reach for a
macro is unchanged and a touch there acts. Everything not drawn is not
touchable, which is already the rule: `idle.py` consumes the whole gesture on a
wake, because *you cannot aim at a control you cannot see*. The card makes that
rule visible instead of leaving it as a surprise.

---

## 4. Where the risk is spent, and where it is not

One bold element, and it is the one already here.

**The signature stays the patch badge.** It is not replaced and it is not
joined by a second. Sixty-one stripes at one device pixel giving every preset a
fixed-width silhouette is a better idea than anything I could put beside it,
and putting anything beside it would halve it. What v2 does is finish it:
lightness carries the section so the silhouette survives the channel it is
actually being read through, and the separator column becomes a notch so the
regions are countable. Both changes are inside the existing 61 × 8, both are
generator rules, and neither touches the panel budget.

**Everything else in this document is deliberately quiet.** The answered ring
is a hairline that already exists. The machine line is small type in a lane
that was already there. The type change is a colour swap on a number. That is
the point: the boldness budget is spent on the badge, and spending it anywhere
else would be spending it twice.

---

## 5. What I am challenging in `UI_DESIGN.md`

Each item against §8's ledger where it is relevant, and against the budget
tests it touches.

**5.1 — §2, "the scale is deliberately short: five sizes."** Challenged as a
description rather than as a decision: the surface uses eight. Adding
`sizeHero` and `sizeName` does not add a size to the panel, it names two that
are already drawn. **Ledger:** *the build stamped on a control* is the closest
entry, and it supports this — a number that lives somewhere unnamed and
unreviewed drifts. **Tests:** none change. `test_the_panel_fits_its_190px`
measures the rendered column, and the name renders at 40 before and after.

**5.2 — §1, "hue means identity, chroma means state," is complete.**
Challenged as incomplete rather than wrong. Two channels are named; four are in
use, because the badge is already using lightness (badly) and the caliper is
already using form. Naming them is what stops the next addition from reaching
for a fourth colour band — which is the move I explicitly did not make, and
§1.2's finding about `hueProvisional` is why. **Tests:**
`test_theme_hues_are_still_what_the_generator_produces` covers the new
`hueRibbon` table once `gen_hues.py` emits it;
`test_the_deployed_category_spines_did_not_move` is unaffected, because no
existing hue moves; `test_the_status_band_is_more_chromatic_than_every_identity_band`
holds at C 0.10 against 0.19–0.21. One test to add: the ribbon band's
lightnesses must be monotonic and distinct, or the ladder is decoration again.

**5.3 — §7, "the 3-minute dim."** Challenged outright. `idle.py`'s own header
says the overlay saves no power and rests no pixels, so it is a state that
costs legibility and returns nothing. **Ledger — and this is the important
one:** §8's first entry is *"dimming an unused control leaves something that
still asks to be read and still invites a finger. Removing it outright is
better."* The dim overlay is that exact mistake applied to the entire surface
at once. I am not proposing a new principle; I am applying the ledger's own to
the one place it was not applied. **Tests:** new. The card is a second layout
for the same data and it must be budget-tested like the first — a
`render_ui.py --rest` flag and an assertion that the card's column fits 400.

**5.4 — §4, "the header: wordmark · PRESETS · status · BPM · tabs."**
Challenged on the wordmark only. **Ledger:** nothing in §8 defends it; the
nearest entries (*a bright pill for the active tab*, *a block of type as a tap
target*) both cut the same way I am cutting — decoration that costs attention
goes, and type that is not a target must not look like one, which is why the
machine line is inert. **Tests:** `test_the_whole_tab_run_still_fits_the_panel`
and `test_every_tab_is_a_wide_enough_target` are unaffected — the strip starts
at 431 either way. The `"SCAN 3/9"` assertion in `test_header.py` should be
*changed*, not deleted: it becomes `"SCANNING 3/9"`, and the comment recording
why the word was cut becomes the comment recording that it came back. That is
the cheapest possible proof the change did what it claimed.

**5.5 — §3, "`ScrollHint` is the one thing here that is a READOUT and nothing
else."** No longer true after this document: the answered ring is a second one,
and the machine line a third. Not a challenge to the design, only to the
sentence — but worth fixing, because that sentence is the reason someone would
hesitate to add the fourth.

**Not challenged, and re-read to be sure:** the wash strength of 0.08 and the
tab strip's 0.17/0.34 exception (the reasoning is sound and the history is
recorded); the two-continuous-forms vocabulary; the rotated labels; the
`DragThreshold` policy on every `TapHandler`; the `enabled: false` modal rule;
`Theme.pressed` as the single press rule; the 0.5 Hz blink; the
`QtQuick.Shapes`-not-`Canvas` rule.

---

## 6. The one risk: the card

**The risk.** The panel gets a second face. Between three and ten minutes idle
it stops being a control surface and becomes a statement of what is loaded:
badge, name, credit, six macro readings, tags as words, and the machine line.
Everything else is not drawn.

**Why it is defensible on this subject, and not a generic idea.**

1. **The state it replaces admits it does nothing.** `idle.py` says the overlay
   saves no power and rests no pixels. A state with no function is a state
   available for redesign at zero cost.
2. **The ledger already decided this question in the small.** Removing beats
   dimming for a single control because a dimmed thing still asks to be read.
   At three minutes idle the whole panel is a dimmed thing still asking to be
   read.
3. **It is the distance the panel is actually being read from in that state.**
   Awake means somebody is touching the panel or playing the keys — `idle.py`
   counts both. So the dim window is exactly the window in which nobody is at
   the instrument: you are across the room, or on the phone, or setting up.
   At that distance the only answerable question is "what is loaded", and the
   card answers it at `sizeName` with a badge above it instead of at 50%
   opacity behind a grid of wells you cannot reach anyway.
4. **It is better burn-in behaviour, if only slightly.** Image persistence
   follows the *pattern* of lit pixels. A 50% overlay preserves the pattern
   exactly and attenuates it; the card removes most of it. The screensaver
   still does the real work at ten minutes. This is a small argument and I am
   not resting the case on it.

**What it costs, stated honestly.**

- A second layout holding the same data, which is a second thing that can stop
  fitting with nothing on screen to say so. It needs its own budget test and
  its own `render_ui.py` flag, or it will rot.
- The transition. `easeDim` is 900 ms and deliberately slow because a change
  nobody asked for arriving fast reads as a fault. Cross-fading two layouts is
  harder to get right than fading one overlay, and a half-finished cross-fade
  is exactly the class of bug a still frame cannot catch — the caliper's two
  arms travelling separately is the precedent, and it survived every screenshot
  review. This has to be watched running, on the panel, not reviewed as a PNG.
- If the owner's real use of the dim window turns out to be "glance at the
  detail bay from two feet away", the card is worse than what it replaces. That
  is a question about a person and not about pixels, and it should be asked
  before B6 rather than discovered after.

---

## 7. What I changed after critiquing this myself

Recorded because the first draft of several of these would have shipped
something generic.

**I proposed a fourth colour band for confirmation, and cut it.** A
`remembered` band at half chroma was the obvious move and it was the wrong one
for a specific reason I only found by looking: the *third* band already
expresses nothing on the shipped surface, because every tier-B control was
confirmed by ear. Adding a fourth would have been the second unexpressed band
in a system whose entire claim is that it is generated and verified. Form
instead of colour, and the hairline that was already drawn.

**I proposed filling the empty half of the detail bay, and cut it.** First with
a live keyboard visualisation (the MPE stream arrives and is discarded; the
screensaver's arpeggio piece is already the drawing code), then with the patch
map at 4×. Both fail the same test: they are things I would have proposed for
any instrument panel with a hole in it. Emptiness is what makes EQ *look* like
a three-control page, which is `pageHue`'s job done for free and without
drawing anything. And a Pi drawing 61 × 20 rectangles it does not need to is a
cost with no matching gain. §8 below.

**I proposed moving the badge into the header, and cut it.** It buys 14px of
the panel's tightest budget and it is wrong: the badge is an insignia *for the
preset*, and separating it from the name puts a statement about the sound in
the band that describes the machine. The recent work that put it above the name
had it right.

**I claimed the dim state was "the performance state", and it is not.**
`idle.py` counts playing as activity — deliberately, and the header says why.
The card is still worth building; the reason had to change from "this is what
you look at while playing" to "this is what you look at from across the room",
which is a smaller claim and a true one. This is the trap list's own habit:
confirm the stimulus before concluding.

**I nearly recommended a badge in every browser cell.** It is the right idea
eventually — a fixed silhouette is *for* scanning a library — but it needs the
ribbon stored per preset, which is a Stage A store change against a schema
that is meant to freeze early, and the browser cell is 254 × 76 already holding
a name, five chips and a star. Deferred with the reason, not dropped.

**On the near-black ground, which the brief is right to be suspicious of.** I
tried to move it and could not build an honest case. The panel is a Waveshare
7.9" **HDMI** unit: `/sys/class/backlight` is empty, the X server has no DPMS
extension, and `10-blanking.conf` disables blanking outright. So the backlight
is on, at one brightness, for as long as the Pi is powered — which means every
lit pixel is a choice with no lever behind it, and the ground is the largest
area on the panel. Raising it raises the floor of every hour the instrument is
switched on. The dim-room argument is real and unchanged. What *is* generic
about the current surface is not the ground but the accents, and this document
takes the two most decorative of them away — the wordmark and the badge's
purely-hue colouring. The ground stays because the hardware says so, and I have
written down what the hardware is so the next person does not have to re-derive
it.

---

## 8. What this costs to build

Against the v2 spec's Stage-B sequence. "Rides along" means the file is being
written from scratch at that step anyway and this is a delta inside it.

### Rides along with work already scheduled

| step | item | delta |
|---|---|---|
| **B1** | the machine line | `Header.qml` is new at B1. The lane's contents change; its geometry does not. Update the `"SCAN 3/9"` assertion to `"SCANNING 3/9"` |
| **B1** | `sizeHero`, `sizeName` on `Ui`/`Theme` | two constants; `Theme` is being rebound to `Ui` at B1 regardless |
| **B2** | the reading in `ink` | one binding in `KnobDial` and one in `ValueWell` |
| **B2** | no `pixelSize` literals | three call sites, plus a source-text test in `test_design.py`. The registry test at B1 is the precedent for policing source text |
| **B2** | `answered` on the one control contract | one property on the shared contract (which is being *written* at B2 and asserted identical across three forms), one role on `PageModel`, one binding per form. `Params.apply()` sets it true, `setValue` sets it false |
| **B3** | `hueRibbon` + the notch | one table in `gen_hues.py`, one lookup in `PatchRibbon` (already on the "ported nearly as-is" list), one `chassis` case for column 11 |
| **B3** | the ribbon-band monotonicity test | one test beside the existing generator tests |
| **B6** | the `ASKED` count in the machine line | `Device`/`StatusLayers` are new at B6; the count is a property on `Params` |
| **B7** | wiring `answered` to real dumps | `wiring.py` is the only file that knows both ends; this is one more mapping |

### New work

| item | where | size |
|---|---|---|
| the card | `RestCard.qml`, plus `idle.py` emitting `"rest"` where it emits `"dim"` | the largest item here — a new layout, a `--rest` flag on `render_ui.py`, a budget test, and a cross-fade that has to be watched on the panel rather than reviewed as a PNG |
| the badge in browser cells | needs the ribbon stored per preset (Stage A3) + a `Library` role (B4) | **deferred**, with the reason in §7 |

**Nothing here changes the wire layer, the store schema, the conversation, or
any pixel budget.** That is the constraint I set myself before starting, and it
is why the list above is mostly deltas rather than files.

---

## 9. What I deliberately did not change

As important as the rest, and the section to read first next time.

**The 52 / 190 / 158 budget, `slotWidth` 134, and the detail row's x = 0.**
Every one of these was arrived at against a specific failure — the sixth FX
dial drawn off the panel while a test asserting `used <= 1280` kept passing, for
one. The budget is exact and the tests exist because nothing on screen reports
a budget being missed. A design that needed a band edge moved would be a design
that had not understood the panel.

**The empty half of the detail bay.** Filling it is the obvious move and it is
generic. An EQ page that *looks* like three controls is telling you which page
you are on before you have read a label, which is `pageHue`'s job done for free
and with no pixels lit. Black costs nothing, wears nothing out, and does not
compete with the row beside it. If something ever earns that space, the
candidate is the keyboard stream (`TODO.md` §3) — the largest unexploited
capability in the project and the one thing genuinely specific to an Osmose —
and it should arrive because somebody wanted it, not because there was a hole.

**The tag lane, at twelve chips of 28.5px with the names turned.** It went
15 → 12 → 9 → 11 → 12 and the last two were bought by turning the names and
then by outlining rather than filling. It is at 28.5 against a 28 floor. There
is nothing left in it and no reason to reach.

**The knob's geometry, its three-quarter sweep, and the vertical relative
drag.** *The rotary is the readout, the drag is the control* is the correct
answer for glass and I have nothing to add to it.

**The screensavers.** Five of them, built from `Rectangle` and transforms
because `QtQuick.Particles` is not installed and an uninstalled module on the
Pi is a blank screen rather than an error. They are the best-looking thing in
the project and they are doing the only real burn-in work. The card does not
replace them; it precedes them.

**The browser, the filter menus and their two countdowns.** 6000 ms untouched,
1200 ms after a choice, both measured against Character's 37 entries. The one
inconsistency I found — browser chips are filled where panel chips are outlined
— is *correct*: a browser chip is a filter you can set, a panel chip describes
what the preset is, and the ledger already records that the outline reads
better on an edge than a 26% wash does.

**The unlit ribbon ground at `fade(ink, 0.22)`.** It looks like a heavy grey
bar and my first instinct was to darken it. It is load-bearing: it is what
makes the badge's extent fixed, and the fixed extent is what makes a sparse
patch and a dense one comparable. Darkening it would make each individual badge
prettier and the set of them useless.

**`hueProvisional`.** Unexpressed today because every tier-B control was
confirmed by ear, but it is generated, checked and one firmware update away
from mattering again. It stays, and §1.2 records that it currently renders for
nobody so the next person does not spend an afternoon looking for it on the
panel.

**Near-black.** Argued in §7 rather than kept by inertia. The hardware decides
it.
