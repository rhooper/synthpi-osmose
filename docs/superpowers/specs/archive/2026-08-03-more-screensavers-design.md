# More screensavers: the molecule, and the state of the queue

Design for a sixth screensaver piece — the loaded preset's EaganMatrix patch,
drawn as a three-dimensional molecule — plus a statement of where the rest of
the screensaver programme stands. The molecule is the owner's specific request,
narrowed on 2026-08-03: it must be built from **the active patch data**, the
patch points of the preset that is loaded right now, not an abstract lattice.

The prior design round (`2026-07-31-five-more-screensavers.md`) is removed
as of 2026-08-11 — git history has it. `docs/UI_DESIGN.md` (§1 colour, §7
motion) and `osmose/core/patch_points.py` (what the matrix IS as data) are
the still-current companions.

---

## 1. Where the screensaver programme actually stands

Worth stating precisely, because the 2026-07-31 spec reads as if ten pieces
exist and **five of them were never built**. `osmose/qt/qml/Osmose/Screensaver.qml`
holds the original five — `lissajous`, `partials`, `chladni`, `aurora`,
`arpeggio` — and nothing else. The five designed pieces (`pulse`, `tape`,
`rosette`, `helix`, `phase`) are designs on paper.

Why they were not built is itself the finding: **three of the five are gated on
core work that never landed** (`Row.points`, `events.Heartbeat`,
`Bridge.patchPoints` — that spec's §5), one needs a hardware measurement
(`phase`), and only one (`helix`) needs nothing at all. A design whose enabler
is declared and never scheduled is a design that quietly does not happen. This
document tries not to repeat that: the molecule's one enabler is stated in §3
with its exact code, and the implementation lands with it.

What in the prior spec has gone stale since the v1 cutover, so nobody re-derives
it:

- Every path it quotes (`osmose_ui/ui/qml/OsmoseUI/…`) is the deleted v1 tree.
  The savers live at `osmose/qt/qml/Osmose/Screensaver.qml` now.
- Its §5.3 ask (`Bridge.patchPoints`) predates the v2 models. The loaded patch
  is held by the `Matrix` singleton today (`osmose/qt/models/matrix.py`), which
  is where §3 below puts the equivalent.
- Its §2.2 note about confirming the Pi's render backend still stands unticked,
  and matters more now: the Pi is currently running at **600 MHz**
  (under-voltage, known cause, being resolved), so every cost figure in either
  document is ~2.5× worse there until that is fixed.
- The `Theme.saverRate` / `--saver-at` tooling ask (§5.4) never landed either.
  Every still of a slow piece is still its first 2.5 seconds.

---

## 2. The brief, and what the data actually is

The molecule must draw **the loaded preset's actual patch**. That data is:

- A sparse set of connections `(row, col)` — typically **~25 of the 1,037
  possible**, across five to eight of the 17 source rows and a dozen or so of
  the 61 destination columns (`patch_points.py`, measured on the committed
  captures).
- Each connection carries a **value** (a formula letter, an axis W/X/Y/Z², a
  constant, a fractional constant) and a **mute bit** — one fact, stored
  separately, see the `CELL_MUTE_BIT` reasoning in `wire/haken.py`.
- The 61 columns fall into **five sections** — master, effects, filter, bank,
  shape (`ribbon.SECTION_OF`) — which already carry colours everywhere else the
  patch is drawn: the badge, the navigator, the grid.

Three properties of that data decide the design, and they are constraints to
honour rather than problems to hide:

1. **It is bipartite.** Sources feed destinations; nothing feeds a source and a
   destination feeds nothing. A molecule whose bonds could run anywhere would
   be drawing a graph the instrument cannot hold.
2. **It is sparse, and sparseness is information.** ~25 connections is a real
   patch. A layout tuned to fill 1280×400 from any input would erase the
   difference between a two-oscillator sound and a wall of modulation — which
   is precisely the difference the piece exists to show.
3. **It is live and it changes in lumps.** A recall replaces the whole patch;
   the device answers ~1.4 s later; the idle poll restates the same cells every
   ten seconds. The molecule follows the same rules the rest of the surface
   follows about those three events (§5).

---

## 3. The data gap, and the one property that closes it

**The full point set does not currently reach QML.** What the `Matrix`
singleton exposes today:

| property | what it carries | why it cannot feed the molecule |
|---|---|---|
| `Matrix.grid` | real cells, every used row — but only the **12-column window** | edges outside the window are invisible |
| `Matrix.navigator` | all 61 columns, **per-column marginals** (fan-in, mutes, section) | no rows, so no edges at all |
| `Matrix.summary` | counts | counts |
| `CurrentPreset.ribbon` | the badge — one bit per column | same, one level further reduced |

The whole patch lives in `Matrix._shown` — the dump's cells with any
unconfirmed edit laid over them, the exact source `navigator` and `summary`
read — with no Property over it. The fix is one read-only Property, mirroring
`navigator` in file, pattern and notifier:

```python
@Property(list, notify=patchChanged)
def points(self) -> list:
    """Every connection in the loaded patch, whole-matrix and flat."""
    return [{"row": p.row, "col": p.col, "value": p.value,
             "muted": p.muted, "kind": p.kind, "section": p.section}
            for p in patch_points.points(self._shown)]
```

Notes on the shape, each one a decision:

- **`_shown`, not `_cells`** — an unconfirmed edit is drawn here exactly as it
  is drawn in the grid, because the saver and the editor must not disagree
  about the loaded patch.
- **Muted points are included, flagged** — `patch_points.points` includes them
  and the reader decides what silence draws, the same split the badge and the
  grid already make.
- **Notified by `patchChanged`** — which both `set_cells` and `set_pending`
  emit, so the molecule re-forms exactly when the grid re-reads.
- **`set_cells` returns early on equal cells**, so the ten-second idle poll
  restating the same patch costs the molecule nothing at all.

This edit sits outside the file list the implementation brief stated
(`Screensaver.qml`, `probe.py`, this document, a test file). It is made anyway,
as the minimal faithful reading of the 2026-08-03 clarification — *the molecule
must be built from the active patch data* — which is unsatisfiable without it.
It is one hunk in one file plus its test, flagged in the work report, and
trivially revertible. The alternatives were all worse (§8.1–8.3).

---

## 4. The molecule

Piece name `molecule`, index 5, following the file's conventions: lowercase,
for the tests and the log, never on screen.

**What it means.** The EaganMatrix is the instrument's synthesis graph, and
this is that graph as a physical object: a source is a ring, a destination is a
ball, a patch point is a bond between them. It is the third reading of the same
cells the badge and the grid read — the badge says *how much, where*, the grid
says *exactly what*, and this says *what shape the sound is*. The job is the
badge's job at screensaver range: a player should recognise the loaded sound
from across the room, moving, before any name could be read.

### 4.1 Layout: fixed identity positions, so the shape is comparable

The single most important decision, and it is the badge's own argument
transplanted: **every possible node has a fixed home in space, and a preset
draws the subset it uses.** A force-directed or packing layout would make every
patch a pleasing blob and no patch recognisable; fixed positions mean the same
synthesis structure always draws the same object, and two presets differ
exactly where their patches differ.

- **Destination columns** sit on a Fibonacci sphere over all 61 identity slots:

  ```
  y = 1 − 2(c + 0.5)/61                 latitude: the badge's axis, bent round a sphere
  r = √(1 − y²)
  θ = c · 2.39996323                    the golden angle, per the house rule
  pos(c) = (r·cos θ, y, r·sin θ)        unit sphere
  ```

  The latitude falls straight out of the arithmetic and is the picture's
  geography: **master at the north pole, effects below it, the filter block
  round the equator's upper band, the banks below, the shape generators at the
  south** — the badge's left-to-right order, wrapped. A subtractive patch is an
  equatorial object; a patch driving the shape generators has a southern
  hemisphere. That is derived from `SECTION_OF`, not invented.

- **Source rows** sit at the centroid of the columns they feed, pulled inward
  (×0.45), plus a small fixed per-row offset (Fibonacci over 17, ×0.12) so two
  rows feeding the same single column do not coincide. A hub row — Direct1
  feeding half the filter block — sits inside its own cluster with short bonds
  radiating out, which is what makes the object read as functional groups
  rather than as a wire tangle. Deterministic: the same patch always produces
  the same object.

- **Centring and scale.** The cloud is centred on its own mean and drawn at a
  **fixed** 165 px per unit, clamped only if the patch genuinely spans the
  sphere (`scale = min(165, 186/maxR)`). Fixed scale is the sparseness rule:
  a two-connection preset is a small object in a large dark field, and that is
  the honest picture of it.

### 4.2 What is encoded, and what deliberately is not

| visual | fact | consistent with |
|---|---|---|
| ball | destination column, coloured by its section through the badge's own `sectionCategory` mapping | badge, navigator, grid |
| ball size (7–13 px) | unmuted fan-in, capped at 3 | navigator's "how much" |
| ring (outline, no fill) | a source row — ink-toned, because sources have no section and the surface colours the patch by *where the signal goes* | grid's colouring rule |
| bond of 5 dots | one patch point, in the destination's colour | curves-are-dots house rule |
| opacity ramp along the bond, faint→bright toward the destination | direction of flow, with no arrowhead | `rosette`'s one real invention, kept |
| flat faint bond (0.10, no ramp) | muted — present and silent | badge/grid's three states |
| a column atom with only muted feeds | drawn at provisional chroma | `UI_DESIGN.md` §1's state table |

**Not encoded: the value.** A bond does not say whether it carries formula A or
the constant 2. At 4 px dots at arm's length a third channel (after colour and
the ramp) reads as noise, and the value is what the grid is for. Stated rather
than smuggled: if anyone asks the molecule "what is on this bond", the answer
is *open the patch detail*.

**No text.** The file's own rule: a screensaver that captions itself is a
screensaver you read instead of ignore.

### 4.3 Projection and motion

Hand-rolled, per the constraint that there is no Qt3D and no shader path:
rotate every atom by a yaw and a pitch, project **orthographically**, and let
depth drive size and opacity. Orthographic rather than perspective is a
decision, not a shortcut (§8.5).

```
yaw   = 0.115 · t                                  one turn ≈ 54.6 s
pitch = 0.35 + 0.55 · sin(2π·t / 47)               never flat-on, never repeating with the yaw
x₁ =  x·cos yaw + z·sin yaw        z₁ = −x·sin yaw + z·cos yaw
y₂ =  y·cos pitch − z₁·sin pitch   z₂ =  y·sin pitch + z₁·cos pitch
depth = clamp(0.5 + z₂ / 2·maxR)                   0 back … 1 front
```

Atom size ×(0.6 + 0.55·depth), atom opacity 0.35 + 0.55·depth, and the front
atom stacks over the back one (`z: depth` on the twenty atoms only — bond dots
are small enough that painter's order does not matter for them). Bond dots
interpolate the two projected endpoints in 2D, which is exact for an
orthographic projection because it is linear.

The whole cloud drifts on GPU animations — x ±130 px over 37 s/41 s, y ±26 px
over 43 s/33 s — which costs nothing per frame and is most of the burn-in
answer (§4.6).

**The devices for not repeating**, per the house rule: yaw period 54.6 s, pitch
47 s, drifts 37/41/43/33 s — none divides another — the golden angle in both
Fibonacci lattices, and a random starting `t` on every construction, so no two
showings begin at the same attitude.

### 4.4 The live states, each one decided

- **A different preset is recalled.** The cells change when the config dump
  lands (~1.4 s); `patchChanged` fires; the molecule rebuilds its layout in one
  step. **Atoms the two presets share do not move** — identity positions again
  — so a recall reads as the structure re-forming around what persists, which
  is true. No morph animation: a new sound is a new object, and animating
  between them would claim a continuity the instrument does not have.
- **The 1.4 s in between.** `Matrix` still holds the outgoing preset's cells
  (nothing clears them — `set_cells` replaces), and `Stale.ribbon` is the
  surface's own mark that the badge on screen belongs to the preset just left.
  The cloud fades out while `Stale.ribbon` is true and re-forms when the
  config lands — the panel-wide rule (*what the seed cannot answer must not be
  left on screen*) applied to the one place the saver could show a stale
  structure. A recall while the saver is up is a front-panel recall (a tap
  would have woken the panel), so this is rare and correct rather than common
  and smooth.
- **The idle poll.** Same cells every ten seconds → `set_cells` early-returns →
  no `patchChanged` → the molecule does not so much as recompute. The tumbling
  continues from its own clock.
- **An empty patch, and no patch read yet.** Both leave `Matrix.points` empty,
  and both **skip the piece**: the cycler's advance steps over a piece with
  nothing true to say, and the wake-time random start never lands on it. A
  saver has no room for the grid's distinction between *empty* and *not read
  yet* — the two honest drawings are both "nothing", and forty-five seconds of
  deliberate nothing on a panel whose only job is to keep pixels moving is
  indistinguishable from a hang. Skipping is the saver's form of silence.

### 4.5 Cost, stated in the prior spec's currency

The budget is binding re-evaluations per second, benchmarked against
`chladni`'s ~5,750/s — the existing high-water mark, which ships and runs.

For the typical 25-connection, ~20-atom patch:

- **Per step (8 Hz, 125 ms):** ~20 atom rotations (~12 multiplies each) plus
  145 array entries built in one JS function — roughly 2,000 arithmetic ops, or
  ~16k ops/s. Negligible; the cost is never the trigonometry.
- **Bindings:** 125 bond dots × 4 re-evaluations (frame lookup, x, y, opacity)
  + 20 atoms × ~7 (frame, size, x, y, z, opacity, colour path) ≈ **640 per
  step ≈ 5,100/s** — under the benchmark. No `visible` binding on dots; an
  out-of-range index parks at opacity 0 instead, which is one binding fewer per
  dot per step.
- **Scene graph:** ~145 axis-aligned rounded `Rectangle`s and two `Repeater`s.
  No `Shape`, no `layer.enabled`, no rotation on any item, so it batches.
- **Rebuild** (real patch change only): one pass over ≤ ~60 points, well under
  a millisecond anywhere. Never on the idle poll.
- **A dense patch** (the library's worst is unmeasured; assume up to ~60
  connections): bond dots drop from 5 to 3 above 40 bonds, which caps the
  binding count at roughly the same total. Stated in the code beside the
  number.

**All of these are estimates in the prior spec's accounting model, not
measurements.** Nothing here was timed on the Pi, and the Pi is currently at
600 MHz. The one measured reference is that `chladni` at ~5,750/s is deployed
and survives; this piece is specified to stay under it. If it ever misses
frames there, the knobs are, in order: step to 150 ms, bond dots to 3, and the
depth-driven atom size to a constant.

### 4.6 Burn-in

- Every lit pixel belongs to a dot ≤ 13 px at opacity ≤ 0.9.
- Rim atoms travel at ~22 px/s from the tumble alone (0.115 rad/s × ~190 px).
- The slowest thing in the piece is an atom sitting near the tumble axis, which
  moves only with the drift: ~7 px/s worst case, so a 13 px atom holds a pixel
  for **≈ 1.9 s** — inside the prior spec's "nothing above luma 80 for more
  than about two seconds", and only for whichever single atom is nearest the
  axis at the time. Everything else is far under.
- Mean luminance excess, **measured** on two offline renders with the prior
  spec's §1.5 Pillow recipe: **+0.02** over the 7.37 floor, 0.21–0.23% of
  pixels above luma 80 — the darkest piece in the set by a wide margin, below
  even `lissajous`'s +0.14. The standing caveat cuts the other way here: the
  offline renderer antialiases every dot softer than the panel draws it, so
  the panel shows it a little brighter and crisper than these numbers. If the
  set ever wants this piece brighter, the ramp ceiling (0.85) and the atom
  opacity floor (0.35) are the two dials, and nothing stops moving when they
  rise.

### 4.7 Sketch

```
1280 × 400 — the loaded patch as an object, tumbling once a minute,
drifting ±130 px. North is the master section, south the shape
generators, because latitude IS the badge's axis bent round a sphere.

                          master
                            ●
                  effects ●   `·.
                        ◯·······●        ← a ring is a SOURCE,
              filter   ╱ `·.      `·        sitting amid the
                    ●·'     ◯····●          columns it feeds
                     `·.   ╱ `·
                        ●·'    ●   banks
                          `·.
                             ●
                          shape

   bond dots run faint → bright toward the destination: the
   direction of flow, with no arrowhead. a muted bond is flat
   and faint. a two-connection preset is a SMALL object in a
   large dark field — sparseness is the information.
```

### 4.8 The doubled start and the travel (added 2026-08-03, after §4.3 shipped)

The owner, watching the panel: *"start the molecule saver 100% larger, and
have it's position move around the screen in a sinewave-driven motion."* This
supersedes §4.3's drift numbers (±130 px / ±26 px) and restates the breathe
that had landed earlier the same day (1.0 → 1.75 → 0.80 on 67/63 s legs). Both
remain transforms on the whole cloud — the identity layout does not move.

**The literal 2.0 does not fit, and the arithmetic is short.** The committed
capture spans the sphere, so its layout rests on the fitPx clamp at 186 px of
radius: 372 px of worst-case height at scale 1, **744 px at 2.0, against 400
of panel**. The old breathe's 1.75 peak (326 px half-extent against a
half-height of 200) was already past the roof and leaned on the root's
`clip` — tolerable while the object sat still, because a fixed crop reads as
composition, and intolerable once it travels, because a moving crop reads as a
bug. So the motion is what makes no-clip mandatory, and no-clip is what makes
literal doubling impossible for a spanning patch.

**What ships instead.** The base scale is the asked-for 2.0 **clamped by the
panel against the projection's own extent**, and the excursion and the size
draw on one budget by identity:

```
extX, extY = the frame's own half-extents + 10 px ball margin   (each 8 Hz step)
sMax  = min(2.0, (200 − 4) / extY)                 2.0 for a sparse patch;
                                                   ~1.0–1.4 for the committed
                                                   capture as it tumbles
scale = sMax · (0.70 + 0.30·(½ + ½·cos 2π·bPh))    STARTS at the peak; dips 30%
x     = 640 + xRoom·sin 2π·xPh    xRoom = 640 − 8 − scale·extX   (~240..510 px)
y     = 200 + yRoom·sin 2π·yPh    yRoom = 200 − 4 − scale·extY   (0 at the roof,
                                                   ~74 px in the breathe trough)
```

An edge therefore lands at worst 8 px (sides) or 4 px (top/bottom) inside the
panel *whatever* the phases, the breathe or the tumble do — the bound is an
identity in the bindings, not a tuned amplitude. Measuring the frame rather
than the sphere is what buys the size back: the sphere bound would allow the
committed capture no growth at all (186 + 10 = 196 = the vertical budget),
where the frame bound rides the roof continuously. The two axes' amplitudes
are deliberately unequal because the letterbox is.

Phases are linear (89 s, 53 s, 127 s — primes; none divides another, the
yaw's 54.6 or the pitch's 47) with the sine in the bindings, so wraps are
seamless and the path never closes. x/y phases start random per §1.6; the
breathe's starts at its peak because *starting* large is the request. Cost:
~5 binding re-evaluations per frame ≈ 300/s, ~6% of the piece's ~5,100/s —
the only per-frame JS in the piece, and the price of coupling amplitude to
live scale. §4.6's "~7 px/s worst case" survives unchanged: when both sines
sit at extremes and the breathe holds a spanning patch at the roof, the
tumble is again the only mover.

`test_the_molecule_STARTS_LARGEST_and_the_travel_CANNOT_leave_the_panel`
asserts the algebra, the pixels at the pose on screen, and the pixels again at
a forced both-sines-at-extremes pose.

### 4.9 Drag, bigger nodes, kind-coloured bonds (added 2026-08-03, after §4.8 shipped)

The owner, watching the panel again: *"molecule edges should move slightly
based on the change in direction - giving it some drag resistance. the nodes
should be 50-100% bigger. use more colors and colorize the lines based on the
connection type."* Three changes, and what each supersedes above:

**The drag.** Every edge's dots sag opposite the velocity of what they join —
`dragS` (0.22 s) worth of it, on a 4f(1−f) profile that is zero at both atoms
and deepest mid-bond — so a bond bows behind the travel and the tumble, and
swings sides as a sine reverses. The atoms do NOT lag: §4.1's identity
positions are untouched, which is what the request's "edges" made easy to
honour. Velocity is the sum of the tumble's own (finite-differenced from the
previous 8 Hz frame, per atom) and the travel's (the phase derivatives of
§4.8's sines, read off the same named periods the animations run — the numbers
have one home, `cloud.xTravelS`/`yTravelS`, for the `Modal.inset` reason). It
is continuous by construction, so the swing is gradual and nothing can settle:
the lag is additive on top of motion that never stops, and §4.6 is unharmed.

*What it costs, and the §4.5 accounting.* The obvious reading — per-bond state
on ~145 elements, the thing §4.5 deliberately avoided — is not what shipped:
the sag is computed inside `project()`'s existing 8 Hz pass and lands in the
same `frame` arrays the dots already re-read, so it adds **~1,300 arithmetic
ops per step (~10k/s, estimated) and not one binding**. The binding budget —
the currency §4.5 says is the only one that matters — is unchanged at
~640/step ≈ 5,100/s. Estimated, not measured on the Pi, like everything in
§4.5; the knob if it ever matters is `dragS` to 0.

*The bound.* The sag is clamped to `dragMax` = 8 px (cloud coordinates), and
the no-clip margin below covers it: a bond dot sits inside the atom hull, so
hull + 8 + its 2 px radius stays under hull + 16.

**The nodes.** ×1.75 — the middle of the asked-for 50–100% — because size is
paid for out of the travel budget and the roof scale. §4.8's `+ 10 px ball
margin` is superseded: the largest node is now the 13·1.75 ≈ 23 px ring, drawn
at ×1.15 at full depth — a 13.1 px radius — so the margin is **16 px**,
derived, and it covers the drag sag as well (8 + 2 + antialiasing < 16). The
§4.8 formulas hold with the one number moved:

```
extX, extY = frame half-extents + 16                (was + 10)
sMax  = min(2.0, (200 − 4) / extY)                  the committed capture's
                                                    roof scale gives up ~3%:
                                                    196/202 ≈ 0.97 at the
                                                    worst pose, vs 1.0 before
xRoom, yRoom, x, y                                  unchanged in form — the
                                                    identity absorbs the
                                                    margin automatically
```

1.75 versus the literal 2.0: the last 25% of node buys ~2 px of ring for
another point of roof scale and travel on every axis, and the identity bound
spends them together. Ring outlines go 2 → 3 px so they still read hollow.

**The colours.** The bonds were drawn in the destination ball's section colour
— which is the BALL's fact, already stated at the bond's end, so a bond added
no information the ball had not. "Connection type" resolved to the value's
`kind` (`formula`, `axis`, `constant`, `decimal`, `power` — what the
connection CARRIES), through the value palette's own `PALETTE_CATEGORY`
mapping, so a kind keeps one colour between the palette and the saver.
`section` was the other candidate and is rejected for the reason above; §4.2's
bond-colour row is superseded, and §8.7's rejection ("encoding the value kind
on the bond") is **overturned by the owner's request** — and by colour, which
was not one of the channels §8.7 rejected (dash patterns, dot counts,
brightness classes). Muted bonds keep their flat 0.10 no-ramp opacity as the
primary mute signal and additionally take the provisional chroma, the same
drained rule §4.2 gives a column fed only by muted points. Balls keep the
section colouring — that vocabulary is shared with the badge, the navigator
and the grid and is not disturbed. Net: up to five bond hues drawn
independently of five ball hues, where before the bonds could only repeat
their balls.

`test_the_edges_LAG_the_motion_and_the_sag_is_bounded`,
`test_the_molecule_nodes_are_BIGGER_and_the_margin_still_covers_them` and
`test_the_bonds_are_coloured_by_what_the_connection_CARRIES` assert the
three; the travel test's extent ceiling now reads the margin off the QML.

### 4.10 Lines, the doubled closest approach, the inclined path, the sway (added 2026-08-03, after §4.9 shipped)

The owner, watching the panel a third time: *"make the lines between molecule
nodes visible. make the molecule 2x bigger at closest approach. its okay it
doesn't fit the screen. the sinusoidal path should be at a 30 degree
inclination to give 3d effect. the nodes should sway more with movement."*
Four changes; two of them override decisions recorded above, and the override
is stated beside what it overrides.

**The lines.** A bond is a segmented polyline now — `bondSegs` (3, 2 above 40
bonds) rotated round-capped `Rectangle`s joining `bondSegs`+1 samples of the
bowed curve — where §4.2/§4.9 had a run of dots. §4.9's dot-count economics
survive intact because the item count and the animation count are UNCHANGED:
3 segments per bond against 3 dots, `Behavior`s on x/y only. Width and
rotation deliberately step at the 8 Hz maths rate — their per-step deltas are
sub-pixel and sub-degree (the 0.115 rad/s tumble turns a segment ~0.8° per
120 ms step), and an animated rotation would take the long way round at the
atan2 ±180° wrap. The "cylinders" refusal in the code (a single bar cannot
bow) is not overturned, it is honoured: the polyline bows on the same 4f(1−f)
profile, and dots dense enough to *read* as a line would have been ~25 items
per bond — the thermal ceiling this piece already hit once. The chains keep
their sparser grammar translated into the lines' vocabulary: thinner (2 px
against 3), fainter, ink.

**The doubled closest approach, clipping accepted.** §4.8's whole derivation
was the no-clip identity; the owner has now said the words that retire it:
*it's okay it doesn't fit.* The peak is the OLD peak doubled —
`sPeak = 2 · min(2.0, (200−4)/extY)` — with the inner clamp deliberately kept
inside the doubling, because it is what keeps patches comparable (a sparse
patch still draws small; only the ceiling bent). What remains bounded, since
an empty screen is not a screensaver: the travel rooms are
`max(floor, |half − pad − scale·ext|)`. The abs is the old leftover room for
a fitting object and the OVERHANG for an oversized one — the near edge parks
no further in than the pad, so the object can never leave the panel however
far the crop travels. The floors (60/28 px) keep the travel alive when an
axis exactly fits, where the abs pinches to zero and the piece's brightest
pose would otherwise be its stillest — a burn-in argument, not an aesthetic
one. §4.8's formulas are otherwise unchanged.

**The 30° inclination.** §4.8's sines drove x and y directly; they now drive
a MAJOR axis inclined 30° above the horizontal (up to the right) and its
perpendicular MINOR. The never-closing property is untouched — the same two
prime periods, turned axes. The amplitudes split the rooms by shares
(0.72/0.28) so both sines peaking together still project inside
|dx| ≤ xRoom, |dy| ≤ yRoom — §4.8's identity, rotated — and the letterbox
consequence is stated where it is paid: the major's sin 30° projection puts
half its length into y, so the long sweep is bounded by the scarcest axis
×1.44. `project()`'s travel velocity (the drag's input, §4.9) is rotated
through the same tilt, or every edge would sag sideways in silence.

**The sway.** §4.1/§4.9 said, in capitals, *the atoms do NOT lag — the
identity positions are the piece's whole argument*. Overturned by the owner
in the one form that keeps the argument true: the sway is a DYNAMIC offset,
−v·swayS clamped to swayMax, zero at zero velocity BY CONSTRUCTION — at rest
the atoms sit exactly on their identity positions, in motion they hang behind
and return. The knobs are a third of the edges' (swayS 0.15 s against dragS
0.45; swayMax 8 px against dragMax 18) because the atoms are the reference
the eye reads the bonds' bow against — sway them as far as the edges sag and
the object smears instead of flexing. `frame` carries the drawn pose and the
unswayed pose (`p`); velocity is differenced against the unswayed one so the
sway cannot feed itself, and extents are measured off the drawn one so the
travel bound absorbs the sway with no margin change. Cost: inside
`project()`'s existing pass, not one new binding — §4.9's accounting again.

Tests: `test_the_molecule_is_TWICE_AS_BIG_at_closest_approach_and_never_
LEAVES`, `test_the_nodes_SWAY_with_the_motion_and_the_identity_survives_at_
rest`, and the edge-lag test held unchanged through the dots→segments move
because a segment's centre deviates from the chord by the mean of its joint
sags, which the same `dragMax` bounds.

### 4.11 The chain — the molecule's subclass (added 2026-08-03)

The owner: *"create a subclass variant of the molecule that is a chain-like
structure instead."* Piece 7, name `chain`, index 6.

**It is a real subclass.** The molecule moved to `MoleculeSaver.qml` and
`ChainSaver.qml` derives from it with a body that is pure configuration
(`chainForm: true`, `cloudName: "saverChain"`). QML has no virtual methods —
function resolution is lexical, so a base call to `rebuild()` can never reach
a derived override — and a redeclared property shadows the one the base's
bindings read (the CLAUDE.md trap). So the polymorphism lives in a
declarative knob the base's own `rebuild()` branches on, and everything else
— projection, tumble, travel, drag, sway, colours, every cost figure — is
shared by identity rather than by copy.

**What "chain-like" resolved to.** The badge's 61-column axis laid out as a
STRAND instead of bent round a sphere: `strand(c)` puts column `c` at its
fixed home along a gently twisting helix (`x = (c/60 − ½)·5.2`, y/z at 0.35
rad per column, ~3.4 turns over the axis — a 3D object for the tumble to
reveal). Homes are by column INDEX, not by rank among used columns, so §4.1's
identity argument holds exactly: the same column always sits at the same
place, and a sparse patch is beads far apart on a long string. The source
rows hang OFF the backbone (centroid of the fed beads plus the per-row offset
×0.45 — the sphere's inward pull would set a ring down on the very beads it
feeds), the bonds and chain joins draw exactly as the molecule draws them,
and a SPINE joins consecutive used columns in the links' ink at a heavier
weight (0.34 against 0.17): the string the beads hang on, drawn as the same
category of fact the chains are — the instrument's ordering, not this
preset's choice. `patch_points.chains()` was the candidate backbone and is
kept as the annotation instead: composing signal paths through blocks needs a
cycle-safe graph walk for a picture the strand gives deterministically, and
the joins still draw on top of the strand where they land.

**Silence is shared.** One empty patch silences molecule AND chain — the
subclass draws the same cells, so "nothing to draw" is one fact, not a
per-piece opinion. The default pool of seven minus two silent still clears
the 3-deep memory (re-derived, as the code's own comment demanded of whoever
grew `silent()` a second piece). Everything §5 lists for adding a piece
moved: `count`, `names`, the Loader, `SAVER_PIECES`, the device menu's
buttons (width now computed from `names.length` — 116 px typed for six was
one piece from walking off the modal's edge in silence) and its silent
caption, and the join tests.

**The chain's lighting (added 2026-08-03, later the same day).** The owner:
*"modify chain to have thinner lines, opaque spheres, add speculative
[specular] lighting, 6500k, top right corner."* All four landed as BASE
knobs the subclass assigns — `bondPx` (3, chain 2), `linkPx` (2, chain 1.2),
`opaqueNodes`, `specular` — for the same reason `chainForm` is a knob: a
QML subclass can no more override a delegate than it can override
`rebuild()`, so the drawing has to live in `MoleculeSaver` gated on
properties, and lighting the molecule later is the owner's one-line call
rather than a port. The molecule keeps its defaults; only the chain turns
them.

Three decisions inside that. **6500 K is D65, the sRGB reference white, so
the light is literally `#FFFFFF`** — no tint was invented, and what makes
the highlight read is placement, size and hardness. **The highlight is
screen-fixed by construction**: it is one hard circle drawn as a child of
each ball's delegate at a fixed up-right offset, and since the tumble is
`project()`'s arithmetic and the atom delegates never rotate, the glint
holds the same corner of every sphere in every frame — a highlight that
rotated with the object would collapse into a texture. It inherits the
delegate's x/y `Behavior`s for free and stays out of `cloud.childItems()`,
so every rectangle-count test held unmoved; rings are hollow outlines and
catch nothing. **Opaque beads spend the alpha channel depth was riding
on**, so depth now travels in the size factor, the `z: d` stacking, and
the highlight's own brightness (`0.5 + 0.5·d` — the front sphere carries
the unblended white and the rest fall away toward their own hue).

Cost, in the thermal currency this piece is actually bounded by: ~12
highlight rectangles on the fixture's patch (one per ball, none per ring),
each about a ninth of its bead's area, against lines thinned from 3 px to
2 (bonds) and 2 to 1.2 (spine and joins) — roughly a wash on lit pixels,
and not one new binding per step. If it ever runs hot the first knob is
still the header's own: `bondSegs` to 2.
`test_the_chain_is_LIT_and_the_molecule_is_not` pins the relation off both
loaded instances (thinner, opaque, lit — never literals), the one-per-ball
count, the exact `#ffffff`, and the up-right corner geometrically.

---

## 5. Changes to the cycler, landing with the piece

- **`count` 6, `names` + `"molecule"`.** `render_ui.py --saver 5` works today
  (an explicit index is passed straight through); `--saver -1` has `range(5)`
  hard-coded and `render_ui.py` is outside this work's file list, so the
  all-pieces sweep renders the old five until someone touches that script. One
  line, noted here so it is a decision and not a surprise.
- **A random starting piece on wake**, per the prior spec's §1.6 finding: with
  a fixed start, `lissajous` is the only piece most sessions ever show. The
  stated reason for the reset (never resume mid-fade) is satisfied equally by
  a random index.
- **The advance skips a silent piece.** Only the molecule can be one (nothing
  else reads live data yet); the rule is written as *pieces with nothing true
  to say yield their slot*, so `pulse`'s heartbeat-less state has somewhere to
  stand if it is ever built.

---

## 6. The rest of the portfolio: recommendations

- **Retire `rosette` (designed, unbuilt).** It reads exactly the cells the
  molecule reads and draws them as a 2D chord ellipse. The molecule keeps its
  one real invention (the flow-direction opacity ramp) and adds the fixed
  identity geometry that makes a patch recognisable; building both would be
  two readings of one thing, each diluting the other. The prior spec's §7
  ledger style: rejected on redundancy, not on quality.
- **Build `helix` next.** The only designed piece with no dependency of any
  kind — pure arithmetic and the existing `Theme` — and its design carries over
  to v2 unchanged apart from paths. It is also predicted the darkest piece in
  either generation, which the set is short of.
- **`pulse`, `tape`, `phase` stand as designed**, still gated: `pulse` on an
  `events.Heartbeat` (now an engine/core ask, not a Bridge one), `tape` on the
  store's `Row.points` column and its backfill, `phase` on a draw-call
  measurement on the Pi — which at 600 MHz is currently the wrong machine to
  measure. Nothing in this round invalidates those designs; this document's §1
  is the reminder that declaring an enabler is not scheduling it.
- **No new no-meaning piece.** The set already carries `aurora` and the rule is
  one per set.

---

## 7. How to look at it

```bash
source .venv/bin/activate
python3 scripts/render_ui.py --saver 5          # the molecule, at t=2.5s
python3 scripts/crop.py /tmp/osmose-ui/v2-saver-5-molecule.png 440 0 400 400
QT_QPA_PLATFORM=offscreen pytest tests/test_screensaver.py -q -p no:randomly
```

The three standing caveats on every such image (prior spec §8): QPainter
antialiases, so every dot renders softer than the panel draws it; rotation 0,
so a rotation bug is invisible; and **t = 2.5 s** — at that instant the molecule
has tumbled ~16° from a random attitude, so two renders differ and neither
shows the minute-scale motion. The `--saver-at` tooling ask from the prior
spec's §5.4 remains the fix and remains unbuilt.

What a reviewer should check by eye on the render: the object sits mid-panel
with dark field around it (sparseness); rings are visibly hollow against balls;
at least one bond visibly brightens toward its ball; nothing clips the frame
edge; and a second render (different random attitude) is recognisably the same
object.

What could not be verified from this machine: frame cost on the Pi (estimate,
§4.5), behaviour under the real 270° rotation, and the recall/stale fade
(needs a live instrument mid-saver; the logic is the same `Stale.ribbon` the
rest of the surface is tested on, and the test file drives the skip and rebuild
paths directly).

---

## 8. Considered and rejected

Kept in the prior spec's ledger style, so none of these is re-proposed.

1. **Scanning the editor's window to collect the full patch from QML**
   (`Matrix.scrollWindow` across the 61 columns, reading `grid` at each stop,
   restoring `windowStart` after). Works, touches no Python — and mutates view
   state the editor owns, churns every grid delegate if the patch detail is
   open behind the saver, and violates the model's own rule that nothing but a
   preset change moves the window. The kind of cleverness the trap list exists
   to prevent.
2. **A bonds-only-where-known hybrid** — real edges inside the busiest window
   from `grid`, bare atoms elsewhere from `navigator`. Draws a molecule with a
   random third of its bonds missing, indistinguishable from a sparse patch.
   Misrepresentation, rejected outright.
3. **A marginal constellation** — atoms from `navigator` alone, no bonds. It is
   the badge in 3D: honest, reachable today, and not a molecule. If the
   `points` property were refused, this is the fallback, and it should be named
   `constellation` and not pretend otherwise.
4. **Force-directed layout.** Prettier blobs, no recognisability, per-frame
   cost, nondeterminism between showings of the same preset. The fixed-identity
   argument in §4.1 is the whole rebuttal.
5. **Perspective projection.** One divide per atom, so not rejected on cost —
   rejected because foreshortening changes projected distances as the object
   drifts, so the same patch reads differently at the panel's edge than at
   centre. Orthographic plus depth-scaled size and opacity keeps the silhouette
   stable, and the silhouette is the point. (The depth cues are doing the
   "3D-ness" work; motion parallax from the tumble does the rest.)
6. **Depth-sorting the bond dots.** Painter's-order errors on 4 px dots at
   these opacities are invisible; a per-frame sort or per-dot `z` would roughly
   double the step cost. Atoms alone carry `z`, twenty items.
7. **Encoding the value kind on the bond** (dash patterns, dot counts,
   brightness classes). A third channel at arm's length reads as noise; the
   grid exists.
8. **Drawing bonds as `Shape` strokes.** Every `Shape` wants `layer.enabled`
   for antialiasing — one offscreen buffer apiece, ~25 of them. The house rule
   (curves are dots) costs nothing and matches the other five pieces.
9. **A morph animation across a recall.** Claims continuity between two sounds
   that share nothing but a slot. The identity layout already preserves what is
   actually shared.
10. **Padding an empty patch** with the 17+61 ghost lattice so the piece always
    has something to show. Decoration presented as data — the exact thing the
    2026-08-03 clarification asked this design not to do. Empty skips.
