# The 14-bit macro knob — a touch interaction that reaches 0.01

How one finger, on a 116 px circle with no hover and no cursor, both sweeps
16,256 counts in one stroke and lands on any one of them.

**This document supersedes §4 and §5 of
`docs/superpowers/specs/archive/2026-07-31-v2-value-resolution-design.md`** — "the
settled press" and "the readout" — and inherits the rest of it unchanged. That
document is the reason this one is short about the wire, the loader and the
seed: §1–§3 there are still correct and still unbuilt, and nothing below asks
them to change.

**What forced a second look is arithmetic, not taste.** The 2026-07-31 design
was written against a readout of `0–127` with **one** decimal and it chose a
single fine gain of **1/16**. The requirement now is a readout of **0.00 to
100.00** — two decimals, ~10,000 named steps — and 1/16 does not reach it. The
numbers are in §1.3. Everything else in §4 of that document survives, including
two of its arguments that this design leans on rather than re-derives.

**The tree moved while this was being written, and §0.0 says how.** The gesture
itself — `KnobDial.qml:465-482`, `RelativeDrag.qml` — is untouched by that work
and is exactly as quoted throughout.

---

## 0.0 What is already built — REWRITTEN 2026-08-03, because the first version
## of this section went stale the same day

This document was begun against `af13da5` and finished against `0ff0a33`, and
the section as first written recorded that state — the plumbing done, the
gesture untouched. **The design below then LANDED**, in `8272c51` (the bands)
and `b9e2e92` (the rail and the split readout), and the section stood
describing the gesture as unbuilt while four band tests passed. Corrected in
place, the way this repository corrects its documents. Re-verified directly
rather than trusted:

| | state | where |
|---|---|---|
| `Theme.readout` renders declared decimals | **committed** | `Theme.qml` — `display.decimals`, defaulting to 0 |
| the loader validates `decimals` 0..4 | **committed** | `loader.py` |
| `driver.messages_for` emits `fine_control` for `bits == 14` | **committed** | `osmose/core/driver.py` |
| `values_from_dump` assembles `(msb << 7) \| lsb` and reports `bits=14` | **committed** | `osmose/core/state.py` |
| `state.reconcile` — a 7-bit reading of a 14-bit control keeps the fraction | **committed** | `state.py`, `engine.py` |
| the six macros declared `bits: 14`, `lsb_cc: 86`, `[0, 16256]`, `default: 8192`, `display: { unit: '%', decimals: 2 }` | **committed** | `osmose.yaml` |
| **the gesture of §4** — `fineAt` 58 / `finestAt` 116 / 6px hysteresis, `gainFor`, the re-pivot, `band` and `pull` published | **committed** | `KnobDial.qml`, `8272c51` |
| ...and the reset on PRESS, not on `began` — `began` fires at the 10px drag threshold, so `onBegan` alone shows the previous gesture's band for the first 10px of every touch | **committed** | `KnobDial.qml` `onPressedChanged` |
| **the rail of §5.1** — six outlined segments, the marker at `\|dx\|/3`, the word, the resting hairline | **committed** | `KnobDial.qml`, `b9e2e92` |
| **the split readout of §5.2** — keyed on `bits === 14`, NOT on the presence of `display`; `readoutWhole`/`readoutFraction` cut from `readout()`'s own answer in `Theme` | **committed** | `Theme.qml`, `KnobDial.qml`, `b9e2e92` |
| the model tests — coarse unchanged, the crossing moves nothing, FINE is 16× finer, hysteresis, `\|dx\|` both ways, 7-bit never leaves COARSE, the re-pivot at the clamp, twenty crossings at constant dy worth zero | **committed** | `tests/test_controls.py` |
| the pixel tests, in `test_offscale.py`'s accent currency — rail dark at rest, lit on a travel-free press, lit segment moving outward, no rail on 7-bit, the 190px budget off live items, the 27px hub and the chord | **committed** | `tests/test_gain_rail.py` |
| **the review path of §8.5** — `render_ui.py --hold N` un-refused, `--fine 0\|1\|2` for the three band states; the stale-drag state of §5.1 renders via `--stale values --fine 1` | **committed** | `scripts/render_ui.py`, 2026-08-03 |
| `render_ui.py`'s demo spread scaled to each parameter's range — raw 7-bit values into 14-bit macros drew all six hubs at ≤0.7% | **committed** | the sixth fixture divergence; see CLAUDE.md's trap |

The two collisions the first version of this section flagged — the split
`Theme.readout` could not do, and `unit: '%'` occupying the hundredths' lane —
are both resolved as §5.2 recommends: the fraction wins the lane, the `%`
stays true in the YAML for the patch detail's text rows.

Quotations of `KnobDial.qml:465-482` below show the code AS IT WAS — they are
the argument for the design, not the current file.

---

## 0. What was measured for this, and what is estimated

Everything in the first table came off the live QML, offscreen, at rotation 0,
on this Mac. Nothing in it is derived from a constant in a file.

| | | how |
|---|---|---|
| macro-bay knob cell | **134 × 190** | measured |
| macro-bay **cap** | **116 × 116** | measured |
| macro-bay label text | **118 × 20** | measured |
| `RelativeDrag`'s own area | **134 × 190** (the whole cell, not the cap) | measured |
| detail-row knob cell | **134 × 149** | measured |
| detail-row cap | **95 × 95** | measured |
| hub inner diameter | **69.6 px** = `2 × (116/2 × 0.60)` | `KnobDial.qml:123` |
| free height below the cap, macro bay | **32 px** = `190 − (42 + 116)` | derived from the above |
| free height below the cap, detail row | **12 px** = `149 − (42 + 95)` | derived from the above |

The cap is `min(root.width - 18, root.height - name.height - 34)`
(`KnobDial.qml:119`). In the macro bay the **width** branch binds — 116 against
the height branch's 136 — which is why there are 32 px spare under the cap
there and only 12 in the detail row. §5.1 spends 26 of the 32.

**Marked as estimates, and why:**

- **Text widths.** `Piboto Condensed` is not installed on this Mac
  (`QFontDatabase.families()` offers only `Avenir Next Condensed` and
  `DIN Condensed`), so `QFontMetricsF` fell back. Every width below is the
  **fallback's**, which is an *upper* bound — a condensed face is narrower.
  Where a conclusion is close, it is flagged. Fonts are layout here
  (`UI_DESIGN.md` §2), so every one of these is re-measured on the Pi before
  anything is called settled.
- **Millimetres.** Derived from "7.9 inch, 1280 × 400" and nothing else:
  3.2 : 1 gives an active width of 7.540 in, so **0.1495 mm per pixel**. If the
  7.9 in is the glass rather than the active area this is a few percent
  optimistic. Nobody has put a ruler on the panel.
- **Cap height of a glyph** is taken as 0.71 × pixel size for the chord
  arithmetic in §5.2. Typographic rule of thumb, not a measurement.
- **The 58 px and 116 px thresholds** in §4.2 are *derived from the cap* but the
  claim that they clear a player's incidental sideways wander is **not
  measured**. Nobody has instrumented a real finger on this panel. §8.4 says
  what would settle it.

---

## 1. The problem

### 1.1 What changes

The six macros — and only the six macros — become 14-bit. `range: [0, 16256]`
with `bits: 14` and `lsb_cc: 86`; 16256 is `127 << 7` and not 16383, because the
fraction *refines* a 7-bit value rather than extending its range
(`haken.py:1297-1305`). The readout becomes **0.00 … 100.00**.

That declaration is in the working tree as of §0.0
(`osmose/params/osmose.yaml:130-176`, with `default: 8192` = `64 << 7`, so
nothing moves). Before it, the entries read `range: [0, 127]` with no `display:`
block at all, which is why the macros are the one row on this surface whose hub
second line is empty and available — see §5.2.

Only the six. `docs/superpowers/specs/archive/2026-07-31-v2-value-resolution-design.md`
§0.1 establishes that this is a property of the protocol and not a decision:
Haken's header gives a 14-bit form to macros i–vi, m7–m90 and the two jacks, and
to nothing else on channel 1. The other 29 controls in `osmose.yaml`
(35 entries: 27 `widget: knob`, 8 `widget: segmented`) cannot be 14-bit even if
somebody wanted them to be.

### 1.2 What the gesture does today

`KnobDial.qml:465-482` — the whole of it:

```qml
RelativeDrag {
    id: touch
    enabled: !root.unused
    property int pressValue: 0
    onBegan: pressValue = root.value
    onMovedBy: (dx, dy) => {
        const span = root.hi - root.lo
        const next = Math.round(pressValue - (dy / cap.height) * span)
        const clamped = Math.max(root.lo, Math.min(root.hi, next))
        if (clamped !== root.value) { root.value = clamped; root.moved(clamped) }
    }
}
```

Two things to notice, both load-bearing below.

**`dx` is delivered and discarded.** `RelativeDrag.movedBy` already emits both
axes (`RelativeDrag.qml:75`, `:92-93`), in the item's own local frame, mapped
through the same transform the surface is drawn with. The horizontal axis is
free, already correct at every rotation, and already proven by the four-rotation
test that drives the vertical one (`tests/test_controls.py:189-216`).

**The value is a pure function of total displacement.** Not an accumulator.
§4.2 of the prior spec names the three properties this buys — stateless,
drift-free, path-independent — and they are the right three. §4.3 below says
exactly which one this design keeps and which one it spends.

### 1.3 The arithmetic that forces the redesign

`span = 16256`, `cap.height = 116`.

| | counts per px | display units per px | 0.01 costs |
|---|---|---|---|
| today's single gain, at 14 bits | **140.14** | **0.862** | 0.0116 px — unreachable |
| the 2026-07-31 fine gain, **1/16** | **8.76** | **0.0539** | 0.186 px — unreachable |
| what 0.01-per-pixel would need | 1.63 | 0.010 | 1 px |

`16256 / 116 = 140.138`, and `100 / 116 = 0.86207`. Divided by sixteen that is
`8.759` and `0.05388`. **A 1/16 fine drag moves the second decimal by five
counts of the last digit per pixel.** It is a genuine and useful sixteen-fold
improvement — it turns "hit exactly 100 of 128" from a 0.9 px target into a
14.6 px one, which is what §4.5 of that document correctly says it was for —
and it does not deliver two decimals.

To land on an arbitrary 0.01 the gesture needs a gain around **1/140** of
coarse, which is one device count per pixel. That is a 140 : 1 ratio between the
fastest and slowest useful gains, on a control whose whole coarse range is
116 px of travel and whose panel is 400 px tall.

**So the question this document answers is not "coarse or fine". It is: how does
one finger address a 140 : 1 range of gains, with no keyboard, no hover, no
cursor, one-handed, and no manual.**

---

## 2. Constraints that eliminate options before they are weighed

Stated first, because three of the five options in the brief die here rather
than on a judgement.

**C1 — the surface is turned 270°.** `DragHandler.translation` and
`xAxis`/`yAxis` are scene axes; scene Y is what the player sees as horizontal.
Only `centroid.position - centroid.pressPosition` is right, and
`tests/test_controls.py:135-153` fails the suite on a bare `DragHandler {` or a
`centroid.pressPosition` in any `.qml` other than `RelativeDrag.qml`. **Any
design needing a new handler pays for a second copy of the arithmetic this
project has already been bitten by**, or an exemption in that test.

**C2 — 28 px finger minimum.** `tests/test_press.py:119-134` asserts it on the
smaller dimension of every target. The cap's annulus — everything outside the
hub — is `116/2 − 34.8 = 23.2 px` wide. **A rim/centre split is refused by a
measurement, not by a preference.**

**C3 — `DragHandler.centroid` averages contact points.** A second finger landing
anywhere the handler owns moves the centroid by half the distance between the
fingers, which is an instant value jump of up to several thousand counts. A
two-finger gesture therefore cannot be built on the handler that exists.

**C4 — Qt routes separate touch points to separate items.** `ValueWell.qml`'s
own comment records it: *"Qt routes separate touch points to separate items
concurrently, so several wells move at once with no pointer-id bookkeeping of
our own."* Macro slots are 134 px apart with 9 px gutters, so a second finger
near the knob you are holding lands on the neighbouring macro and starts
dragging it.

**C5 — the panel's short axis is 400 px.** A macro cap's centre sits at surface
y = 152 (52 header + 12 label margin + 20 label + 10 + 58). That is **152 px of
travel available upward and 248 px downward** from the centre of the cap, and
less if the finger lands high on it. Any scheme that assumes a mouse's unlimited
re-placement room is assuming something this panel has not got.

**C6 — `settle()` pumps events without advancing the wall clock**
(`tests/surface.py:129-142` is the only thing that really sleeps). Anything
driven by elapsed time is a real-time test or no test.

**C7 — `freeze_animations()` zeroes `easeExternal`, `easeTouch` and `easeDim`,
and every test and every screenshot calls it** (`tests/surface.py:280-281`,
`render_ui.py:182`). A duration expressed as a Theme constant is zero
everywhere a machine can look.

**C8 — no `TapHandler` on a knob, and it must stay that way.**
`tests/surface.py:160-183` builds the press sweep's target list from items
carrying a `TapHandler`; knobs carry a `PointHandler`/`DragHandler` pair and
have never been in it. Adding one would put six new entries in the sweep, each
required to react visibly to a press and each subject to C2.

---

## 3. The options

### 3.1 Velocity / acceleration on the single vertical drag

**Rejected.** The prior spec's §4.2 argues this at length and the argument is
correct; it is not re-derived here. The short form: acceleration is
`Δvalue = f(speed) · Δposition` integrated frame by frame, which needs an
accumulator (so it drifts), makes the destination depend on the route (a wiggle
on the way changes where you land), and is untestable under C6.

Two things to add that are specific to *this* requirement:

- A 140 : 1 gain range from ballistics means the slowest deliberate finger and
  the fastest must differ by 140× in *estimated* speed, from a 60 Hz sample of a
  fingertip on glass. That is not a curve, it is a coin toss at the ends.
- **The player cannot see which regime they are in until after they have moved**,
  because the regime *is* how they moved. On a surface where a press highlight
  is the only confirmation a touch landed (`UI_DESIGN.md` §5), a gain you can
  only discover retroactively is the wrong shape.

### 3.2 Dual-zone knob — coarse at the rim, fine in the hub

**Refused by C2.** The annulus is 23.2 px at its narrowest and the minimum is
28. The inverse arrangement — fine in the hub (69.6 px, comfortably over the
minimum), coarse everywhere else — passes C2 and is still poor: the two zones
are visually identical apart from one having a number in it; the finger's
contact centroid on a 116 px circle is not that precise; and `RelativeDrag`
fills the whole 134 × 190 cell, so the corners belong to no zone at all and
would have to be given one arbitrarily.

It also gives **two** gains where §1.3 says three are wanted, and there is
nowhere to put a third.

### 3.3 A second finger as the fine modifier

**Rejected**, on four independent grounds, in order of how hard they are to work
around: C3 (the centroid jumps), C4 (the second finger lands on the neighbouring
macro), it is two-handed on a panel whose whole point is that the other hand is
playing, and it would be **the first `QTest.touchEvent` in this repository** —
there is no `createTouchDevice`, no `QPointingDevice` and no touch sequence
anywhere in the suite; every synthetic input is single-point
`QTest.mousePress`/`mouseMove`/`mouseRelease`.

C3 and C4 are fixable by writing a multi-point handler, and that is precisely
the cost: a second copy of the rotated-input arithmetic (C1), in the file whose
existence is an argument against exactly that.

### 3.4 Long-press to enter fine mode — "the settled press"

**This is the incumbent**, designed in detail on 2026-07-31 (§4.3 of that
document: a `Timer` on `RelativeDrag`, `fineDelayMs: 500`, gain latched *before*
any movement so it can never change mid-drag and therefore can never jump).
It is unbuilt — `RelativeDrag.qml` as it stands has no `fine`, no `span`, no
`fineGain` and no `Timer`.

**What it gets right, and what this design takes from it:**

- The gain is latched before movement exists, so no jump is possible. That is
  the property §4.3 below has to earn a different way.
- Discoverability is answered by the cue appearing **while the finger is down
  and before anything has moved** (§4.6). That argument is reused verbatim in §6
  and it is the strongest one available on this panel.
- The press sweep and the abortable-press rule are untouched (§4.6). Same here.

**Why it is not enough now:**

1. **It does not reach 0.01** (§1.3). One hold gives one extra gain; the
   requirement needs two. Two hold durations — 500 ms for fine, 1200 ms for
   finest — is a gesture nobody will get right and nobody could describe.
2. **The hesitant grab**, which §4.7 names as an honest cost: a player who
   lands, thinks, and then moves gets a fine drag they did not ask for. On a
   panel operated *across a synthesiser while playing*, hesitation is the normal
   case, not the exception.
3. **It cannot be changed mid-gesture.** Coarse-to-there then fine-from-there is
   one continuous motion on a hardware fader and two separate grabs here.
4. **C6 and C7.** Every test of it costs real wall-clock time, and §4.8 of that
   document is a whole section about the trap that `fineDelayMs` must not be a
   Theme constant or `freeze_animations()` arms fine mode in every screenshot
   and every test — silently, and in the direction that still passes most
   assertions. **A design with no time constant in it does not have that trap
   at all.**
5. **500 ms is a guess wearing a decimal point** — §4.7's own words. It asks for
   a measurement on the Pi that has not been made.

### 3.5 A temporary expanded or zoomed control while held

**Rejected.** The macro bay is 190 px of a 400 px panel; there is no room for a
zoom that would be worth having. Growing the control moves the thing under the
finger *during* direct manipulation, which is the one moment nothing should
move. And an overlay large enough to matter would have to disable what is behind
it (`UI_DESIGN.md` §5) — during a live drag, with a grab already taken.

**A non-geometric version of the idea is adopted** and is most of §5: while held,
the control shows more about itself — the gain rail and the second decimal —
without a single pixel of layout moving.

### 3.6 Pull-away gain bands — the recommendation

Horizontal distance from the press point selects one of three gains, with the
value re-pivoted at each boundary so a crossing moves nothing.

It is the only option that:

- reaches 0.01 (§4.2),
- is single-finger and one-handed,
- adds **no handler** — it uses the `dx` `RelativeDrag` already emits and
  `KnobDial` already discards, so C1 costs nothing and
  `test_only_relative_drag_does_the_rotated_arithmetic` keeps passing untouched,
- has **no time constant**, so C6 and C7 do not apply and the prior spec's §4.8
  trap does not exist,
- is testable with the `drag_on` helper that already exists
  (`tests/test_controls.py:165-186`), with one change: a path instead of a
  vector,
- and is reversible within one gesture — pull back in, you are coarse again.

Its cost is stated in §4.3 and it is real.

---

## 4. The recommendation

### 4.1 The gesture, in one sentence

> **Drag on the knob for coarse. Pull your finger off to the side and the same
> drag gets finer — one knob's width out for FINE, two for FINEST, where one
> pixel is one count.**

The natural form is *aside, then down*: pull sideways first (which moves nothing,
because the value is a function of vertical travel only), then drag. That
produces a pure fine drag with no coarse contamination at all, and it is the
gesture the rail in §5.1 teaches.

### 4.2 The arithmetic

**Bands**, by `|dx|` in the knob's own local pixels, with the thresholds derived
from the cap rather than chosen:

| band | `\|dx\|` | derivation | gain | counts / px | display / px |
|---|---|---|---|---|---|
| **COARSE** | 0 … 58 | inside `cap.outer` — still over the knob | `span / cap.height` | **140.138** | **0.86207** |
| **FINE** | 58 … 116 | one cap width out | `/ 16` | **8.759** | **0.05388** |
| **FINEST** | ≥ 116 | two cap radii out | 1 count | **1.000** | **0.006152** |

`16256 / 116 = 140.138`. `100 / 116 = 0.86207`. `140.138 / 16 = 8.759` and
`0.86207 / 16 = 0.05388`. `100 / 16256 = 0.0061516`.

**Hysteresis: 6 px.** Enter FINE at `|dx| ≥ 58`, fall back at `|dx| < 52`; enter
FINEST at `≥ 116`, fall back at `< 110`. Six is a judgement — it is a little
over half of Qt's own `startDragDistance` (10 px), which is the platform's
smallest travel it will call deliberate. It is not a measurement.

**What each band costs and delivers:**

| | full 0.00→100.00 | 1.00 unit | 0.10 unit | 0.01 unit | finest step |
|---|---|---|---|---|---|
| COARSE | **116 px** ≈ 17.3 mm | 1.16 px | — | — | 0.862 units |
| FINE | 1856 px (never) | **18.6 px** | 1.86 px | 0.19 px | 0.054 units |
| FINEST | 16256 px (never) | 162.6 px | 16.3 px | **1.63 px** | **0.0062 units** |

- **A full-range sweep costs 116 px, which is exactly what it costs today.**
  Requirement 1 is met by not changing anything: `127 / 116` and `16256 / 116`
  are the same stroke. Nothing a player already knows becomes wrong.
- **The finest achievable adjustment is one device count** — 0.00615 display
  units, which is finer than the 0.01 the readout can show. In FINEST the
  hundredths digit advances every 1.63 px, so the last digit follows the finger
  and a pixel of jitter is usually invisible in the readout while still being a
  real, sent value.
- FINE is the band that does the work: **1.00 display unit is 18.6 px**, about
  the width of the fingertip, and a comfortable 100 px stroke covers 5.4 units.

**Reachability of the thresholds.** The six macros are right-anchored and occupy
x 431 … 1280 (`6 × 134 + 5 × 9 = 849`; the 431 is the macro rule that
`UI_DESIGN.md` §4 already names). Cap centres are at 498, 641, 784, 927, 1070
and 1213. Room to the **right** of each is 782, 639, 496, 353, 210 and **67**;
room to the **left** is 498 … 1213. So the rightmost macro cannot reach
`|dx| = 116` to its right — and needs no special case, because the bands are on
`|dx|` and every macro has at least 498 px to its left. The control does not care
which way you pull, and it must not: **`|dx|`, never signed `dx`.**

**Vertical room** (C5): a full-range coarse sweep needs 116 px in one direction
against 152 up / 248 down from the cap's centre. It fits either way from the
centre; press near the top of the cap (absolute y 94) and an upward full sweep
would run off the glass. **That is true today and is unchanged** — the gain is
the same — so it is the status quo and not a regression. The answer is the same
as on a hardware fader: re-grip.

### 4.3 The pivot, and the one property it spends

```qml
// KnobDial.qml — replacing the body at :465-482. No new handler.
RelativeDrag {
    id: touch
    enabled: !root.unused

    property int  pivotValue: 0
    property real pivotDy: 0
    property int  band: 0          // 0 coarse, 1 fine, 2 finest

    // Derived from the cap so the thresholds cannot drift from the drawing.
    function bandFor(ax) {
        const hyst = 6
        if (band >= 2) return ax >= cap.outer * 2 - hyst ? 2 : (ax >= cap.outer - hyst ? 1 : 0)
        if (band >= 1) return ax >= cap.outer * 2 ? 2 : (ax >= cap.outer - hyst ? 1 : 0)
        return ax >= cap.outer * 2 ? 2 : (ax >= cap.outer ? 1 : 0)
    }
    readonly property var gains: root.fine
        ? [ (root.hi - root.lo) / cap.height, (root.hi - root.lo) / cap.height / 16, 1 ]
        : [ (root.hi - root.lo) / cap.height ]        // 7-bit: one band, forever

    onBegan: { pivotValue = root.value; pivotDy = 0; band = 0 }

    onMovedBy: (dx, dy) => {
        const b = root.fine ? bandFor(Math.abs(dx)) : 0
        if (b !== band) {
            // RE-PIVOT. The value does not move on the frame a boundary is
            // crossed, and the new band's arithmetic starts from an exact
            // integer rather than from an accumulator.
            pivotValue = root.value
            pivotDy = dy
            band = b
        }
        const next = Math.round(pivotValue - (dy - pivotDy) * gains[band])
        const clamped = Math.max(root.lo, Math.min(root.hi, next))
        if (clamped !== root.value) { root.value = clamped; root.moved(clamped) }
    }
}
```

**What is kept.** Within a band the value is still `round(pivot − Δ · gain)` — a
pure function of displacement, with **one** rounding. So:

- **Stateless enough.** Three extra numbers, all reset in `onBegan`, none
  surviving a gesture. No timer, no accumulator.
- **Drift-free, exactly.** This is the important one and it is easy to get
  wrong. `pivotValue = root.value` takes an **exact integer that has already
  been committed**, not a running sum. The new band's arithmetic therefore does
  not inherit the old band's rounding error, and a hundred boundary crossings
  cost a hundred *independent* single roundings rather than a hundred summed
  ones. **There is no accumulation. The prior spec's §4.2 objection to
  acceleration does not transfer to this.**

**What is spent: path-independence.** Drag down, pull aside, come back, and the
value does not return to `pressValue`. It cannot, and that is a theorem rather
than an implementation weakness: if the value depends on `dy` with a gain
`g(|dx|)`, then a path-independent value would need a potential `F` with
`∂F/∂dy = g(|dx|)`, giving `F = dy·g(|dx|) + C(dx)` — and moving sideways at
constant `dy` then changes `F` by `dy · g′(|dx|) · d|dx|`, which no choice of
`C` cancels for every `dy`. **A variable gain and a path-independent value are
mutually exclusive.** The 2026-07-31 design keeps path-independence precisely by
deciding the gain before there is a path.

This is the trade, stated plainly: **path-independence, in exchange for reaching
0.01 and for being able to change your mind inside one gesture.** It is the
right way round for this control because the destination a player wants is a
*number they are reading*, not a *place their finger started* — and because the
value is not going anywhere it was not driven, so nothing lurches.

**One frame of travel is discarded** at each crossing: if a single move event
carries both a boundary crossing in `dx` and travel in `dy`, that event's `dy`
delta is absorbed by the re-pivot. At 60 Hz that is at most one frame, and at
the moment of a deliberate sideways pull the vertical travel is near zero
anyway.

### 4.4 The ends of the range

- The value clamps at `lo` and `hi`, as today.
- **Overshoot is not remembered across a band change.** Push to the top, keep
  pushing, then pull aside: `pivotValue = root.value = 16256`, and the 400 px of
  overshoot is gone. Deliberate — the alternative is to clamp in value space and
  carry the excess, which is what a mouse-driven fader does and is wrong here,
  because it means a fine drag away from the top does nothing at all until the
  invisible surplus is paid off. **Within** a band the existing behaviour is
  unchanged: push past the top, come back, and the value comes back with you.
- **No new end-stop feedback.** The arc reaching full or empty and the number
  ceasing to change already say it, at a glance, and *"direct manipulation must
  never animate"* (`UI_DESIGN.md` §7) rules out the obvious flourish. Noted as a
  thing to look at on the panel: on glass there is no detent to feel, and if the
  picture turns out not to be enough the honest fix is a static one — the
  pointer's stroke going to the alert colour at the stop — not a bounce.

### 4.5 The wire, and what this does not cost

A 14-bit macro is **two** messages: the fractional LSB on CC 86 then the MSB on
the macro's own CC, in that order and never separated (`haken.py:1308-1345`,
reached from `osmose/core/driver.py:101-102`).

The rate is set by the tick, not by the finger. The driver coalesces
last-write-wins per parameter id (`osmose/core/driver.py:127`, `:165-168`) and
`_flush` runs off the 16 ms tick (`osmose/core/timing.py:57`,
`osmose/qt/timers.py:90`, `osmose/core/engine.py:285`). So one dragged knob is
at most **2 messages per 16 ms ≈ 125 msg/s ≈ 375 B/s**, whatever the band, and a
finer gesture produces *no more traffic than a coarse one*. Only one finger is
on one knob, so six-at-once does not arise.

**Do not optimise the prefix away.** In FINEST the MSB is unchanged for ~128
consecutive pixels, so nearly every pair is "a fraction and an MSB that did not
move", and skipping the second — or the first — looks free. It is not: the
prefix is *consumed by the CC it precedes* (measured, `docs/M0_RESULTS.md` §5),
so a skipped prefix makes the low seven bits **zero**, not "unchanged". §2.3 of
the prior spec rejects this already; it is repeated here because FINEST is the
first thing that makes it tempting.

---

## 5. The picture

Two additions, one subtraction, and nothing that moves.

### 5.1 The gain rail — how the player knows which band they are in

A **116 px × 4 px rail** in the 32 px of dead space under the cap, plus one word
under it. It exists **only in the macro bay**, which is the only place there is
room for it (12 px in the detail row) and the only place there are bands.

```
        ╭───────────╮
        │    42     │        the hub: whole percent, big
        │    .31    │        the hundredths, in the unit lane
        ╰───────────╯
   ▭  ▭  ▭  ▬  ▭  ▭  ▭       the rail, drawn only while held
            ▲                the marker, at |dx| / 3
          FINE               the band, in micro type
```

**Geometry.** Half-width 58 px = `cap.outer`. The marker sits at
`min(58, |dx| / 3)` on the side the finger is on. The band thresholds — `|dx|`
58 and 116 — therefore land at rail x 19.33 and 38.67, which are **exactly the
thirds** of the half-width, so the six segments are equal and the mapping falls
out of the derivation rather than being tuned. `|dx| ≥ 174` pins the marker at
the rim.

**Vertical budget**, in the macro cell's own coordinates: cap bottom 158, 5 gap,
rail 4 (163–167), 3 gap, word ~15 at `sizeMicro` 12 (170–185). **185 of 190, five
spare** — the same order of slack as the preset panel column, and for the same
reason it needs a test rather than a comment (`UI_DESIGN.md` §4; nothing on
screen says when a budget stops being met).

**The cap is not shrunk to make room.** `KnobDial.qml:119`'s height branch
already reserves 34 px and the width branch binds at 116, so the 32 px is
genuinely free. The alternative — subtracting the rail band inside that `min()`
— takes the cap from 116 to 110 and moves every pixel in the macro bay for
furniture. The cap is the control and the rail is a readout of the gesture; the
readout yields. A test asserts the sum from the **live items**, so a font change
or a `Theme.macroHeight` change fails rather than pushing the rail off the cell.

**Drawing.** Six outlined `Rectangle`s and a marker `Rectangle`, never a `Shape`
— the same reasoning `KnobDial.qml:130-141` gives for the mod-slider glow: every
`Shape` on this component carries `layer.enabled`, which is an offscreen buffer
each. Inactive segments at `Theme.fade(Theme.ink, 0.09)`, which is the arc's own
unfilled-remainder value (`KnobDial.qml:231`); the active segment and the marker
at `root.tint`. Outlined rather than filled, following the tag chips.

**At rest, only a hairline.** `visible: root.held` on the segments and the word;
at rest a single 1 px line the width of the middle segment, at
`Theme.fade(Theme.ink, 0.16 * 0.8)` — which is `hubDetailRing`'s exact value
(`KnobDial.qml:419`), the vocabulary this knob already has for *a line that says
nothing*. It reads as machining until you touch it, which is the point: your eye
has already seen it when it lights up.

**The word** is `COARSE` / `FINE` / `FINEST`, at `sizeMicro` 12, `Theme.inkDim`
in COARSE and `root.tint` in the other two — so entering a fine band is a colour
event as well as a text change, readable at arm's length from the corner of the
eye. `COARSE` measures 49.6 px in the fallback face against 116 available
(estimate; condensed is narrower).

**No per-pixel step is printed.** "0.05 per pixel" under the word would be a
number describing a number that is already moving on screen — the mistake
`UI_DESIGN.md` §8 records for `ScaleSelect`'s `6 / 7` position counter.

**The rail follows `held`, not `staleValues`.** The cap — everything that asserts
a value — is hidden when the reading is stale (`KnobDial.qml:110-116`), and the
rail is outside it deliberately: it reports the **finger**, not the device. A
stale macro is still draggable (`RelativeDrag.enabled` gates on `unused` only),
and dragging one shows a rail with no number above it, which is honest. **Nobody
has looked at that state**; `render_ui.py` should be able to draw it (§8.5).

**Confusion risk, stated.** Six segments symmetric about a centre is the shape of
a bipolar value fill, and this knob already has one of those on the arc. It is
kept apart by four things: the rail exists only while held; it is outlined where
the arc is filled; it is under the cap where no value has ever been drawn; and
the word names it. Watch for it on the panel — this is a taste call and I could
not verify it from the repository.

### 5.2 The readout, split

**`100.00` on one line is at best borderline and at worst does not fit.**

The hub is 69.6 px across, but text sits on a **chord**, not a diameter. Taking
glyph cap height as 0.71 × pixel size (estimate), the usable width at the text's
own height is `2 × √(34.8² − (0.71 · size / 2)²)`, and the hub's 1 px border
takes a little more.

| | size | width | chord | fits? |
|---|---|---|---|---|
| `100.00` at full `sizeValue × 0.9` | 27 px | **83.9** | 66.9 | **no — 25% over** |
| `100.00` at the `display` size | **22 px** | **68.3** | 67.8 | **over by 0.5 px** |
| `100` | 27 px | 45.3 | 66.9 | yes |
| `.31` at `sizeMicro` | 12 px | 17.3 | — | yes |

Fallback metrics, so an upper bound; a condensed face typically buys 15–20% and
would bring the 22 px row inside. **So the single-line form's fate rests
entirely on a face this Mac has not got**, which is the worst possible place for
a layout to rest. Note there are now three measurements of this same question in
three faces — the 2026-07-31 spec's §5.3 measured `127.0` at 22 px as 66.2
against 64.7 in Menlo — and **only the Pi's counts**.

The 22 px row is not hypothetical: `KnobDial.qml:442-443` reads
`root.display ? Theme.sizeValue - 6 : Theme.sizeValue`, and the working tree now
gives the macros a `display` block. So as things stand the hub reading has
**already silently dropped from 27 px to 22**, which is a type size going down
on a panel whose sizes have only ever gone up.

**Recommendation: the whole percent in the hub, the two decimals in the unit
lane below it.** The hub is already a two-line `Column`
(`KnobDial.qml:430-455`), the second line is `readoutUnit` at `sizeMicro` 12 in
`Theme.inkFaint`, and **every macro leaves it empty** because no macro entry
carries a `display:`. So this costs no new type size, no new item and no reflow.

This agrees with §5.3 of the 2026-07-31 design, which reached the same
conclusion for one decimal; it is extended to two, and the reasoning is stronger
now, because at two decimals the single-line form's survival depends on a font
measurement nobody has taken on the machine that matters.

**The lane is now contested, and the fraction should win it.** The working
tree's `unit: '%'` makes `readoutUnit` return `%` (`Theme.qml:540-545`), which
puts a percent sign exactly where the hundredths want to go. Do **not** delete
the unit from the YAML — it is true, and `PatchDetail` renders these as text
rows where there is room for `42.31 %`. Instead the hub's second line binds to
the fraction for a 14-bit control and to `readoutUnit` otherwise. The scarce
lane goes to the scarcer information: a percent sign under a knob labelled with
a macro's own name tells a player nothing they did not already know, and the
hundredths are the only thing on screen that moves during a fine drag.

**It is also the mode indicator that costs nothing.** In COARSE one pixel is
0.862 units, so the *big* number moves and the small one is a blur. In FINE and
FINEST the big number is still for 18.6 px and only the small one moves. **The
typography tells you which gesture you are making**, without a word being added.

Three consequences to handle:

- **`Theme.readout` already renders declared decimals** — `Theme.qml:525-538`,
  committed, `display.decimals` defaulting to 0 so every 7-bit control reads
  exactly as it did. What it cannot do is **split** one number across two lines.
  Add `readoutWhole()` and `readoutFraction()` beside it, in `Theme`, for the
  hub's two `Text`s. They go there and not in `KnobDial` for the reason
  `Theme.qml:515-517` states in its own words: three things render a parameter's
  value — a well, a knob and the patch detail's text rows — and three copies of
  one interpolation is how they come to disagree. `readout()` keeps returning
  the joined `42.31` for text contexts (`PatchDetail.qml:221`,
  `Control.qml:83-84`).
- **Restore the 27 px size for a 14-bit knob.** `KnobDial.qml:442-443` keys the
  size on the *presence* of a `display` block, and the macros now have one, so
  the hub reading has dropped to 22 px as a side effect of declaring a
  percentage. Key it on `bits` instead: `bits === 14` keeps `Theme.sizeValue`,
  everything else keeps today's behaviour. **Not on the string's length**, which
  would reflow the hub as the value crossed 99.99, and **not on whether fine is
  engaged** — the prior spec's §5.3 makes that point and it is right: a size
  that changes under a finger is the reflow §3.5 spent its length avoiding.

### 5.3 The arc and the pointer — nothing changes, and that is the finding

`fraction`, `angle` and `sweepAngle` are already reals (`Control.qml:74`,
`KnobDial.qml:47`), so the picture at 14 bits is the same picture with the
staircase removed (prior spec §6, unchanged and still correct).

What is worth naming for the fine bands: at 8.76 counts/px the pointer moves
**0.145° per pixel**, and at 1 count/px, **0.017°**. **In FINE and FINEST the
rotary is not the instrument — the number is.** That is not a defect to fix. The
pointer being still is *true*: the value really has barely moved. Making it move
non-linearly to look responsive would be a lie about a mark whose entire job is
to be the precise reading (`KnobDial.qml:5-11`).

The half-degree deadband (`KnobDial.qml:224-225`) needs no change; §6 of the
prior spec does the arithmetic.

---

## 6. Discoverability

**This is the weakest part of any of these options and it is stated as one.**
This panel has no manual, no tooltips and no hover, and this project has been
bitten by exactly the failure: an empty-state notice promised READING, was
believed, and nobody found the controls behind it.

The answer has three parts, in descending order of how much weight they carry.

**1. The rail appears on PRESS, before anything has moved.** This is the
load-bearing one, and it is borrowed intact from §4.6 of the 2026-07-31 design.
`RelativeDrag.pressed` is `point.active || drag.active` (`RelativeDrag.qml:66`),
and the `PointHandler` is active from the instant the finger lands — which is
*why* it is in that file (`RelativeDrag.qml:20-30`), so that a control looks
touched before `startDragDistance`'s 10 px have been travelled. So the rail is
up, with three segments per side and the marker sitting in the middle one,
**before the player has done anything but touch the knob**. The single action
that discovers the gesture is the action they were going to take anyway.

**2. Ordinary use demonstrates it.** A "vertical" drag on glass is never
vertical. Any wander at all moves the marker along the rail, visibly, in the
player's peripheral vision, on the very first coarse adjustment. The gesture is
not merely announced; it is *rehearsed* by people who do not yet know it exists.
That is a property no timed or two-finger scheme has — you cannot accidentally
half-do a 500 ms hold, and you cannot accidentally half-put down a second
finger.

**3. The macros are on screen on every page.** `MacroBay.qml:1-10` — the row
that never leaves. No other control on this surface has that property, so the
rail is seen by anyone who touches a macro from anywhere.

**What is deliberately not done:**

- **No legend, no first-run overlay, no hint text.** A legend is furniture and
  this surface has a record of removing furniture (`UI_DESIGN.md` §8). A first-run
  overlay teaches once and then never again, which is wrong for an appliance
  more than one person uses.
- **The rail is not drawn at rest.** Only the hairline, which says nothing on
  purpose. Drawing all six segments at rest would put a permanent instrument on
  a knob for a state the knob is not in, and six of them across the persistent
  bay is a lot of ink for a hint.

**Honest assessment:** parts 1 and 2 are strong and part 2 is stronger than
anything the incumbent design had, but this is still a guess about people, made
from a repository. It is the first thing to watch in use, and §8.4 says what
would settle it.

---

## 7. The other 29 controls

**Nothing about them changes, at all.** No band, no rail, no decimal, no
threshold, and `dx` stays discarded exactly as it is discarded today
(`KnobDial.qml:471`). A diagonal drag on an EQ knob behaves identically before
and after.

**The interaction is the same *shape* and deliberately not the same *depth*.**
Press, drag vertically, relative, full range in one cap height — identical.
There is one gain because there is one gain's worth of value to reach: a 7-bit
control has 128 states and 116 px of travel, which is 0.91 px per step, and a
fine band on it would be a gesture that changes nothing. `UI_DESIGN.md` §8
records the general form of that mistake — a dimmed unused control "still asks
to be read and still invites a finger" — and an inert gain band is the same
thing one level down.

**How a player tells, without being told:**

1. **The decimal point.** A macro's hub reads `42` over `.31`; every other knob
   reads `64`. A decimal means there is something under the number to reach,
   and it is visible at rest, on every page.
2. **The hairline under the cap.** Only the macros carry it. It says nothing
   until pressed, which is exactly its job.
3. The macros are in the persistent bay and the others are not.

**The switch is on the CONTROL, not on the page.** `KnobDial` gains one property,
`fine`, bound from a new `PageModel` role sourced from `Param.bits`
(`osmose/params/loader.py:209`), which the loader already validates — it refuses
`bits: 14` without an `lsb_cc` and refuses `hi > 127 << 7`
(`loader.py:410-433`). Not `hi > 127`, which is a coincidence of range rather
than a statement about resolution, and not a hard-coded page or id list, which
is the sort of thing that drifts. `bits` is structural and never changes for a
parameter, so it goes in the roles map and the initial data and must **not** be
left out of it — a role a delegate is never told to re-read is a value the model
has right and the drawing never asks for again (`params.py:60-73`, `:109`).

`ValueWell` and `ScaleSelect` take nothing from this. The well is not
instantiated by any current YAML (`probe.py:404-406` exempts `wellValue` for
exactly that reason) and a discrete choice has no sub-position to reach.

---

## 8. How it is tested, without hardware

Everything below runs under `QT_QPA_PLATFORM=offscreen`, single-point mouse
events, no touch device, no wall clock. **That is a design output, not a
convenience**: §3.3 and §3.4 were both partly rejected on it.

### 8.1 The gesture — extend `drag_on` into `drag_path`

`tests/test_controls.py:165-186` already has the only drag synthesiser in the
suite, including the load-bearing detail that a lone `mouseMove` can be
swallowed because Qt takes the grab on the second one. It takes a single
`(dx, dy)`. It needs to take a **list of waypoints**, each interpolated in four
steps with a `settle()` between, so a test can drive an L: straight down 58,
then sideways 80, then down 20.

```python
def drag_path(surface, item, points):     # points are offsets from the press
    ...                                   # mousePress, then four steps per leg
```

`controls_of(surface, "KnobDial")` (`:160-162`) gets the item —
`probe.find` cannot, because a `KnobDial`'s root carries no `objectName`; only
its inner cap does (`knobValue`, `KnobDial.qml:110`).

### 8.2 The arithmetic — three assertions, and the middle one is the point

Against a macro knob, value latched at a known start:

1. **Coarse.** `(0, −58)` → the value rises by `58 × 140.138 = 8128` counts,
   half the range. Assert on `model.data(index, PageModel.Value)`, not on the
   item, so a binding that draws right and models wrong still fails.
2. **The crossing moves nothing.** `(0, −58)` then `(80, −58)` → **the value is
   unchanged**. This is the assertion the pivot exists for and it is the one
   that fails if somebody "simplifies" the re-pivot away; a design that
   recomputed `pressValue − dy × gain(dx)` would jump by a factor of sixteen
   here and every other assertion in this list would still pass.
3. **Fine.** then `(80, −78)` → the value rises by a further `20 × 8.759 ≈ 175`
   counts. And `(130, −98)` → a further `20 × 1 = 20`.

Plus: hysteresis (cross at 58, return at 55, assert still FINE); a re-pivot at
the clamp (drive to `hi`, keep going 200 px, cross into FINE, drag back 10 px,
assert the value moved by `10 × 8.759` and not by nothing); and **no drift** —
cross the two boundaries out and back ten times with `dy` returned to its
starting value each time, and assert the value has moved by less than the number
of crossings (one rounding each, never a sum).

> **CORRECTED 2026-08-03, when the drift test was written.** The sketch above
> is not a zero-sum path: §4.3's own theorem says out-and-back is not
> value-neutral once the crossings happen at different `dy` — and they do,
> because a mouse-move can be swallowed on one leg and not the other, which
> walked the value ~1,100 counts in ten cycles with the pivot working
> perfectly. The invariant that IS testable is the crossing itself:
> `test_twenty_crossings_at_constant_dy_are_worth_EXACTLY_ZERO` shuttles
> horizontally with `dy` held constant, where twenty crossings may not move
> the value one count and the recompute-from-press simplification jumps ~233
> per crossing.

### 8.3 Rotation, and the ban that must keep passing

`test_dragging_a_knob_up_raises_it_at_every_rotation`
(`tests/test_controls.py:189-216`) parametrises `[0, 90, 180, 270]` with a
travel table. It gains a horizontal leg per rotation. **This is not optional:
the fine axis is the axis the whole rotation trap is about**, and a `dx` read
from the wrong frame works perfectly on this Mac at rotation 0.

`test_only_relative_drag_does_the_rotated_arithmetic`
(`tests/test_controls.py:135-153`) must keep passing **unmodified**. It does:
this design adds no `DragHandler` and no `centroid.pressPosition` outside
`RelativeDrag.qml`. Treat any need to touch that test as a signal the design has
gone wrong.

### 8.4 The picture — pixels, in the `test_offscale.py` currency

A model test of `band` proves nothing about what is drawn. `tests/test_offscale.py`
already has the technique and the argument for it: grab the window
(`:81-90`), take an item's tile in surface coordinates (`tile_of`, `:118-122`),
and count pixels of one colour inside it (`accent_pixels`, `:126-140`) — chosen
because *"a whole-image comparison passes against the fault, satisfied by 12 px
of grey type"*.

The rail is the only thing in its tile drawn in `root.tint`, so:

- at rest, **zero** tint pixels in the rail tile;
- during a press **with no travel**, non-zero — this is the discoverability
  claim in §6, and it is the one assertion that pins it;
- as `|dx|` grows past 58 and past 116, the lit segment's centroid moves
  outward — assert the tint's bounding box, not its area, since three segments
  are the same size.

And the split readout: set the value to 16256 and assert the hub's **big**
`Text.width` is inside the chord. That is the `test_the_panel_fits_its_190px`
shape, and it is what catches a font change that nothing else reports.

### 8.5 The budget, and the states nobody can look at

- `name.height + 12 + 10 + cap.height + railBand ≤ 190`, read off the **live
  items**, so `Theme.macroHeight` or `sizeLabel` moving fails here rather than
  pushing the rail quietly out of the cell.
- `tests/test_press.py` is untouched and must stay so: `tap_targets()` matches
  `TapHandler` (`tests/surface.py:160-183`), knobs have never been in the sweep,
  and C8 says they must not join it. **Do not expect the sweep to cover the
  rail** — nothing in it will.
- `render_ui.py --hold N` is **refused today**: `V2_UNBUILT` at `:140-144` exits
  2 with "the v2 surface has no hold yet", while `Control.held` is settable
  specifically so it could work (`Control.qml:75-77`). Implement it, plus
  `--fine 0|1|2`, so the three rail states and the held readout can be looked
  at. **The pixel gate is gone and the eye on a PNG is what replaced it**; a
  state no script can draw is a state nobody will review.
  *(DONE 2026-08-03 — both flags, plus `--stale values --fine 1` for §5.1's
  stale-drag state, all three rendered and reviewed. See §0.0.)*

### 8.6 What cannot be tested here, and must be said so

- **Whether a real finger's incidental sideways wander stays under 58 px.** This
  is the number the whole design rests on and it is a guess. Settling it needs
  the panel and a person: log `|dx|` at release for every macro drag over a
  session of ordinary playing and put the threshold above the 95th percentile —
  the same instrumentation §4.7 of the prior spec asked for and nobody did.
- **Whether 8.76 counts/px *feels* fine and 1 count/px feels controllable.**
- **Whether the six-segment rail reads as a bipolar value fill** (§5.1).
- **Whether the Osmose accepts an inbound fraction.** See §10.

---

## 9. What I am not proposing

Beyond the four options rejected in §3, with reasons:

- **No detents or snapping to round values.** The entire point of 14 bits is the
  values between the round ones. A magnet at every 1.00 would make the fine
  bands slower than coarse at the one job they exist for.
- **No double-tap to default, and no tap-to-anything on a knob.** C8: it would
  need a `TapHandler`, which puts six new entries in the press sweep and takes a
  grab that interacts with the drag's. There is no `TapHandler` on a knob today
  and there should not be one.
- **No numeric keypad.** There is no keyboard, and entering a number is a
  different interaction from adjusting one — it targets rather than explores. If
  it is ever wanted it belongs in the patch detail, not in the bay.
- **No change to the coarse gain.** 116 px full sweep, today and after. The
  brief allows "ideally faster"; making it faster would make it *worse*, because
  the whole range is already one confident stroke and the marginal value of a
  shorter one is negative once a pixel is worth 0.86 of a percent.
- **No fine bands on the other 29 controls** (§7).
- **No end-stop animation** (§4.4).
- **No `%` glyph in the hub** (§5.2), flagged as reversible.
- **`RelativeDrag` does not gain a `span`, a `fineGain` or a `Timer`.** The
  2026-07-31 sketch (§4.3 there) puts the gain inside `RelativeDrag` and has it
  emit a pre-scaled fraction. This design leaves `RelativeDrag` **exactly as it
  is** and keeps the gain in `KnobDial`, because the gain is a property of the
  parameter's resolution and `RelativeDrag` is a coordinate abstraction. Putting
  a `fineGain` in it would give `ValueWell` and anything else built on it a
  behaviour they have no use for and nobody would remember to test.

---

## 10. Dependencies, and a contradiction I could not resolve

**The joins this design needed are done** — see §0.0. What is left, and what it
implies:

1. **The `PageModel` role for `bits` does not exist.** §7's `KnobDial.fine`
   needs it, sourced from `Param.bits` (`loader.py:209`, validated at `:410-433`).
   `bits` is structural and never changes for a parameter, so it belongs in the
   roles map and the initial data; a role a delegate is never told to re-read is
   a value the model has right and the drawing never asks for again
   (`params.py:60-73`, `:109`).
2. **`Params.setValue` clamps and dedupes against `param.lo/hi`
   (`params.py:518-539`) and is `@Slot(str, int)`.** At `hi = 16256` that is
   fine; the thing to check when the range widens is that nothing downstream of
   `valueRequested` assumes a 0–127 int.
3. **A fine write is confirmable, but only just.** `values_from_dump`
   (`state.py:253-270`) now returns `bits=14` when the dump carried the
   fraction, and `state.reconcile` (working tree, `state.py:178-210`) keeps our
   fraction when a 7-bit reading confirms the top seven. Between them, a fine
   write can be answered. **Watch the interaction with FINEST**: a drag there
   moves the value by 1 count per pixel, which does not change the top seven
   bits at all for ~128 px of travel — so every intervening dump is a 7-bit
   reading that agrees with the MSB and `reconcile` correctly keeps our own
   fraction, meaning **the device is never actually confirming the low seven
   during a fine drag**. That is the right behaviour and it is worth knowing
   that "answered" then means *the MSB is answered*, not *the value is*.

Separately, and unchanged by any of the above: `answered` is set on all three
forms by `ControlSlot` (`:59`, `:82`, `:105`) and **rendered by none of them** —
`grep answered` finds nothing in `KnobDial.qml`, `ValueWell.qml` or
`ScaleSelect.qml`. So no ring opens or closes today whatever the value does. It
is the shape `staleValues` had for the whole of B2: correct at every level, with
its top end unattached.

**The contradiction.** Two files in this repository disagree about whether the
instrument accepts an inbound fraction, and I cannot settle it from here:

- `docs/M0_RESULTS.md` §5 says it was **measured on 2026-07-31**, in both macro
  banks, with the reversed order landing 7-bit and the fraction still present
  8 s later — and §7 adds that moving the front-panel encoder clears it.
- `osmose/wire/haken.py:1331-1335` says, dated **2026-08-03**: *"WHETHER THE
  OSMOSE ACCEPTS ONE IS AN ASSUMPTION… What is PROVEN is only the transmit
  direction."* The brief for this document says the same.

One of the two is out of date and the M0 file is the one with the measurement
printed in it. It does not change a line of the touch design either way — the
gesture is identical whether the fraction lands or is ignored, and the
degradation path is one scalar (`bits: 7`), at which point the bands still buy
the aiming improvement §4.5 of the prior spec describes. But **the docstring and
the results file must be reconciled before anybody quotes either**, and if the
M0 run is the one that stands then the `fine_control` docstring is currently
telling the next reader that a measured fact is an assumption.

> **RESOLVED 2026-08-03, by re-measurement rather than by adjudication.**
> `probe_macro_lsb.py test` was re-run on the firmware the panel now reports
> (10.52): the documented order reads back 14-bit, the reversed order 7-bit
> with the fraction left standing, a bare macro CC consumes an armed
> fraction, and the value holds 8 s later — T1–T4, recorded in CLAUDE.md's
> trap list under *"14-BIT MACROS RE-CONFIRMED"*. The M0 file was the one
> that was right, and §8.6's fourth open question is closed.

---

## 11. Summary of the numbers

| | |
|---|---|
| internal range | 0 … **16256** (`127 << 7`) |
| displayed | **0.00 … 100.00**, whole part in the hub, hundredths in the unit lane |
| **COARSE** — `\|dx\| < 58 px` | 140.138 counts/px · **0.862 display/px** · full range in **116 px ≈ 17.3 mm** |
| **FINE** — `58 ≤ \|dx\| < 116` | 8.759 counts/px · **0.0539 display/px** · 1.00 unit in **18.6 px** |
| **FINEST** — `\|dx\| ≥ 116` | **1 count/px** · 0.00615 display/px · 0.01 unit in **1.63 px** |
| hysteresis | 6 px, both boundaries |
| finest achievable adjustment | **one device count** = 0.0062 display units, finer than the readout |
| at the ends | clamps; overshoot discarded at a band change, preserved within one |
| new handlers | **none** |
| new time constants | **none** |
| controls affected | **6 of 35** |

---

### Files this reasoning rests on

`osmose/qt/qml/Osmose/KnobDial.qml` (:47, :59-60, :110-123, :224-225, :231,
:409-420, :430-455, :465-482) ·
`osmose/qt/qml/Osmose/RelativeDrag.qml` (:1-45, :56-95) ·
`osmose/qt/qml/Osmose/Control.qml` (:31-85) ·
`osmose/qt/qml/Osmose/ControlSlot.qml` (:36-112) ·
`osmose/qt/qml/Osmose/ControlRow.qml` (:60-98) ·
`osmose/qt/qml/Osmose/MacroBay.qml` (:1-65) ·
`osmose/qt/qml/Osmose/Theme.qml` (:393-437, :510-545) ·
`osmose/params/osmose.yaml` (:130-176, working tree) ·
`osmose/params/loader.py` (:101, :143-147, :209, :410-433, :496-501) ·
`osmose/qt/models/params.py` (:52-339, :518-543) ·
`osmose/core/driver.py` (:101-102, :127, :165-233) ·
`osmose/core/state.py` (:152-175, :178-210 working tree, :253-270) ·
`osmose/core/timing.py` (:57), `osmose/qt/timers.py` (:90),
`osmose/core/engine.py` (:285) ·
`osmose/wire/haken.py` (:1261-1360) ·
`osmose/wire/dump.py` (:39-65, :129-140, :406-440) ·
`osmose/qt/probe.py` (:404-485) ·
`tests/surface.py` (:129-142, :160-204, :252-353) ·
`tests/test_controls.py` (:135-265) ·
`tests/test_press.py` (:74-213) ·
`tests/test_offscale.py` (:81-140) ·
`scripts/render_ui.py` (:140-144, :362-421) ·
`docs/UI_DESIGN.md` (§2, §3, §4, §5, §7, §8) ·
`docs/M0_RESULTS.md` (§5, §7) ·
`docs/superpowers/specs/archive/2026-07-31-v2-value-resolution-design.md` (§0.1, §1.3,
§2.3, §4, §5, §6)
