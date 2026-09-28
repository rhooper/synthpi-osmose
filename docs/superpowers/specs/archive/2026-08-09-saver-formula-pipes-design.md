# The 3D savers: formula/matrix data, and curved pipes

## 0. The ask, verbatim, across two messages

1. *"design: include formula and other newly available matrix data in the
   chain 3d screensaver's layout, colorization, and connections. now that
   we're 3d, can we use curved pipes instead of two-segmented?"*
2. *"spin up agent to work on molecule and chain screensavers"* — broadening
   scope from CHAIN alone to both 3D pieces.

This document covers both. It is written before any implementation code, per
this project's own process for creative/visual work.

## 1. What "molecule" and "chain" actually are, code-wise

`ChainSaver.qml` is a **real QML subclass** of `MoleculeSaver.qml` — it
assigns a handful of base properties (`chainForm`, `cloudName`, `bondPx`,
`linkPx`, `metalness`, `roughness`, the travel periods) and inherits
everything else: `rebuild()`, `project()`, `_place()`, the four `InstanceList`
tables, the camera, the lights. **Every change below lands once, in the base
file, and both pieces get it.** There is no per-piece fork needed for the
colorization/connection work, because a bond is a bond in both geometries —
only the NODE layout differs (a Fibonacci sphere against a twisting strand).
This is stated up front because it answers the "do the two pieces need
different treatment" question for most of what follows: they don't, and
where they already differ (finish, weight, speed) is untouched here.

## 2. What data is already flowing, and what actually is new

Read from `osmose/qt/models/matrix.py`, `osmose/core/patch_points.py`,
`osmose/core/matrix_modules.py`, and `docs/EAGANMATRIX_FORMULAS.md` §4/§9/§10.

**Already used by the saver today:**
- `Matrix.points` — every patch point, whole-matrix, flat: `row`, `col`,
  `value`, `muted`, `kind` (`formula`/`formula_prime`/`axis`/`constant`/
  `decimal`/`power`), `section`, `brief`. The saver reads `kind` (bond
  colour, via `kindCategory` → `Theme.categoryColour`) and `muted` (opacity).
- `Matrix.chains` — `{col, row}` pairs, the instrument's own input-column-to-
  output-row joins. Drawn faint, uncoloured, thin — deliberately, because a
  chain is a fact about the INSTRUMENT and not something a sound's author
  chose (existing comment in `MoleculeSaver.qml`).

**Free (already in `Matrix.points`, since 2026-08-05, for `MatrixModules.qml`
— NOT yet read by the saver):**
- `edited` — whether this address differs from the stored preset (the
  grid's own orange-ring fact). This is the one new PER-POINT field the
  saver does not yet consume, and it costs nothing: it is derived locally
  from cells already in hand (`patch_points.edited_points`), no wire
  round trip.

**NOT free — read-gated, one formula in hand at a time:**
- The formula READOUT itself — operator (`idFormOp`), W's drive chain
  (`idHeightW`/`idSgW`/`idMultW`), axis multipliers, macro assignment
  (`docs/EAGANMATRIX_FORMULAS.md` §9/§10). `Matrix.formula` is a CURSOR —
  `ccFormSel` then a dump, ~1.4 s and ~82 messages **per formula**, and the
  device holds only the last one asked for. A patch can reference up to a
  dozen-plus distinct formulas (`docs/EAGANMATRIX_FORMULAS.md` §4: "the
  analog" uses eleven). Fetching all of them to feed a passive screensaver
  would mean the saver itself driving 15+ seconds of MIDI traffic per preset
  change — a screensaver that transmits is a new category of thing this
  project has never built, and every other 3D-saver read (`Matrix.points`,
  `Matrix.chains`) is a pure local derivation with **zero** wire cost. This
  document does NOT propose making the saver initiate reads. See §5.

**`matrix_modules.DESTINATION_MODULES`** — the 17 named destination modules
(finer than the 5 `SECTION_OF` categories the ball colour already uses).
Free, structural, no wire cost. Considered for LAYOUT (§6) and declined.

## 3. Colorization: what changes, and what does not — and why

### 3.1 The letter-identity question, decided against, on the record

The obvious reading of "include formula data in colorization" is: colour
each bond by its SPECIFIC formula letter (`Theme.formulaColour(value)`,
the same 44-entry ramp `FormulaFace.qml`/the value palette use), rather
than the current coarse `kind` category (`formula` → `tone`,
`formula_prime` → `tone_prime` — every formula, of any of the 44, shares
one of two hues).

**This is already an argued, on-the-record decision in this codebase, and
it argues against.** `patch_points.py`'s own comment on `PALETTE_CATEGORY`:

> "the family category is what the SAVER colours bonds by, deliberately —
> forty-four near-identical hues on a 2px line say nothing, so the
> divergence is stated where it is made (`MoleculeSaver.kindCategory`)."

This predates and is not overridden by the 2026-08-07 matrix-v3 rework's
own cable rule ("a formula cable wears the letter's own ramp hue") —
that rule is for `MatrixModules.qml`'s cable overlay, drawn on a 1280×~230
working area with a single selected source's cables at a time, each
several pixels thick, read at arm's length on a control surface. The
saver's bonds are 2-3px, dozens of them can be on screen simultaneously,
read from across a room (the same "read across a room" argument the
navigator dots, the arpeggio's keys, and every other screensaver element
in this file already sit on). **Decision: keep the coarse category hue.**
Consistency-with-the-newer-rule is not the only value in play here — the
newer rule itself is scoped to a very different viewing distance and
element count, and the older, piece-specific reasoning already accounts
for that difference correctly. Applying the modular editor's rule
unmodified would make the bonds `docs/EAGANMATRIX_FORMULAS.md` calls "a
filter sweep driven by macro i" indistinguishable from noise at 2-3px.

### 3.2 What the v3 rule DOES transfer: weight, not hue

The same v3 document states two independent things about a formula cable:
its **colour** (the letter's own ramp — declined above) and its **weight**
("formula cables draw at a thicker stroke width",
`2026-08-07-matrix-v3-modular-rework-design.md` §5.4). Weight is a BINARY
distinction (formula-or-not), not a 44-way one, so it does not hit the
legibility ceiling §3.1 argues against. **Decision: adopt this half of the
rule.** A bond whose point names a formula (`kind` is `formula` or
`formula_prime`) is drawn at `bondPx * formulaBondWeight` (1.35×) instead
of the plain `bondPx`; every other kind (axis, constant, decimal, power)
is unchanged. This reads as "this connection carries a COMPUTED signal"
against "this connection is a bare feed" — the coarse thing a viewer
across a room can actually tell apart — while the existing category hue
still says WHICH computed-vs-plain family it's part of. Chains carry no
`kind` at all (`Matrix.chains` is bare `{col, row}` — nothing in the
protocol calls a chain a "formula"), so this has nothing to attach to
there and links are unaffected, correctly.

### 3.3 The `edited` marker — genuinely new, genuinely free

A bond whose point is `edited` (an unconfirmed matrix write, not yet
matching the stored preset) is drawn in `Theme.edited` — the same orange
the grid's own changed-ring uses — overriding its category hue entirely
for the duration of the edit. This is a full override rather than a
blend: `Theme.edited` is a fully separate, attention-grade colour (see
`Theme.qml`'s own note on why it is not `coral`), and the grid's own
convention is a distinct ring, not a tinted cell, so a full override
matches the app's existing vocabulary for this fact rather than inventing
a blended one. The direction ramp (`shade()`, darker toward the source)
still applies on top of it, exactly as it does for every other bond
colour — an edited bond still shows which end the signal leaves from,
just in orange. This case is rare in practice (the saver only shows once
the panel goes idle, and an unconfirmed edit sitting through an idle
timeout is an edge case, not the common path) but it costs nothing to
draw correctly and nothing new to read — the field has been in
`Matrix.points` since 2026-08-05 with no consumer.

### 3.4 What was considered and left alone

- **Source rows (the glass spheres).** No formula concept attaches to a
  row — a formula is a property of a POINT (what a specific row→column
  connection carries), never of a row on its own. Left uncoloured, as
  before.
- **A "ring" for formula identity.** The matrix-v3 grammar's rule —
  "a ring states a fact about ONE NODE; identity is never a line" —
  does not map cleanly onto this piece's atoms. A destination ball can be
  fed by several points, only some of which may be formula-driven; there
  is no single node the way a modular-editor PORT is one. Rather than
  invent a second, weaker "ring" vocabulary for a shape that does not fit,
  the identity question is left to the thing that already IS a line in
  this piece — the bond's own weight (§3.2) — and no ring is added.
- **Module-level layout clustering** (`matrix_modules.DESTINATION_MODULES`,
  17 named modules, finer than the 5-section colour already used). This
  would be a genuine layout enhancement — group a module's own columns
  more tightly in the Fibonacci-sphere/strand placement — but the piece's
  layout is under a **load-bearing, explicit invariant**: "EVERY POSSIBLE
  NODE HAS A FIXED HOME IN SPACE... the same synthesis structure always
  draws the same object" (`MoleculeSaver.qml`'s own header), and every
  travel/margin/sag constant (`nodeMargin`, `dragMax`, `hubPull`,
  `hubSpread`, `sPeak`, `fitPx`) is tuned against the CURRENT distribution.
  Reworking `home()`/`fib()` to cluster by module is a real idea worth
  having, but it needs its own dedicated visual-tuning pass (several
  `render_ui.py --saver 5/6 --platform auto` iterations against the new
  geometry) to re-derive those constants rather than risk quietly
  breaking the no-clip/no-overlap guarantees they encode. **Not built
  here — flagged for the owner as a follow-on, not a rejection.**
- **Source icons** (`Matrix.sourceIcons`, `matrix_modules.ROW_ICONS`) — would
  need a texture or a second geometry per icon kind on every glass sphere;
  out of scope for a colorization/weight/curve pass.
- **Any text.** `brief`/`value` are available per point but
  `Screensaver.qml`'s own header states the rule directly: "nothing here is
  labelled: a screensaver that captions itself is a screensaver you read
  instead of ignore." Not reopened.

## 4. Curved pipes — the actual engineering question

### 4.1 What exists today

A bond (or chain/spine link) is drawn as a **segmented polyline**:
`bondSegs` (currently `bonds.length > 40 ? 2 : 3`) straight `#Cylinder`
instances sampling a bowed curve (`4f(1-f)` sag profile), each one
diameter longer than its span so consecutive segments overlap and hide
the joint kink. At 2-3 segments a pronounced bow reads as a visible
zig-zag rather than a curve — this is the literal thing "two-segmented"
in the ask refers to, and it is most visible on a busy patch, which is
exactly where the count drops to 2.

### 4.2 The option the feasibility doc raises, and why it is rejected here

`docs/QUICK3D_FEASIBILITY.md` suggests, as a starting hypothesis, "one
custom-geometry `Model` per cable/connection, built from a single
hand-generated swept-tube mesh along a curve." Checked against this
project's own measurements rather than assumed, for two shapes that idea
could take:

**(a) One `Model` per connection.** This is the architecture the 2026-08-05
port explicitly moved AWAY from. `docs/QUICK3D_FEASIBILITY.md` §4's
per-`Model` table is linear and CPU-bound regardless of the instancing
question (it is not one of the numbers §4b withdrew — that withdrawal was
about INSTANCED scenes reading as one draw call when RHI can't instance;
plain per-`Model` cost was never in question): ~0.075 ms CPU per `Model`
per frame, and "80-120 `Model`s is where 60 Hz breaks." The committed
fixture alone is **13 destination balls + 8 source rings + 25 bonds + 11
chains = 57 objects before any bond gets more than one segment**
(`MoleculeSaver.qml`'s own header, §4 of the feasibility doc) — already
inside the band where frame rate starts to drop, and "a denser patch than
the fixture's would walk straight out of it" is the doc's own words, not
an inference made here. Building 25-50+ individually-shaped tube meshes
as separate `Model`s reintroduces exactly the cost the instanced
architecture exists to avoid, and does so for the class of object (bonds)
that is by far the most numerous in the scene. **Rejected: real,
measured, cited cost risk against real patches, not a guess.**

**(b) One combined hand-rolled mesh (one `Model` for ALL bonds, one for
ALL links), built as a single vertex/index buffer via a custom
`QQuick3DGeometry`.** This avoids (a)'s Model-count problem entirely — it
would still be exactly the four `Model`s the scene has today — and is
confirmed BUILDABLE: `PySide6.QtQuick3D.QQuick3DGeometry` is present and
fully bound in this project's own venv (6.11.1, checked directly against
`QtQuick3D.pyi` and `QtQuick3D.abi3.so` in `.venv/lib/python3.14/
site-packages/PySide6/`, not assumed from memory) — `addAttribute`,
`setVertexData`, `setIndexData`, `setPrimitiveType`, `setStride` are all
there, and it is a plain `QQuick3DObject` subclass with no unusual
registration requirement beyond what `osmose/qt/registry.py` already does
for every other Python-backed QML type in this project.

**Rejected anyway, for THIS pass**, on a different axis: it requires
moving the per-step curve mathematics that today lives entirely in QML JS
(`project()`, deliberately — "the ONLY JavaScript this piece runs per
step") into Python, with a fresh vertex buffer built and pushed across
the QML/Python boundary at the 8.3 Hz step rate for every bond
simultaneously. That is a materially bigger architectural change than a
segment-count or per-instance-radius tweak, it is UNMEASURED (nothing in
this project has ever pushed a per-step geometry rebuild across that
boundary, so there is no cited number to reason from, only an estimate),
and it is disproportionate to what "curved pipes instead of
two-segmented" is actually asking for. It is a legitimate way to get
genuinely non-polyline (smoothly curved cross-section, continuously
varying bend) tubes, and if the owner wants that specifically, it is
buildable — but it wants its own design pass and its own cost
measurement, not a rider on this one. **This is the one fork in this
document with no clearly-correct answer** — see §8.

### 4.3 What is actually done: more, shorter, still-instanced segments

Stay entirely inside the existing, measured-safe instanced architecture.
Increase `bondSegs`/`linkSegs` so the SAME polyline-of-straight-cylinders
technique samples the bow at more points, which is the standard way a
polyline approximates a curve — more samples reads smoother with no new
`Model`, no new draw call, and no new per-frame JS (the additional
samples are computed inside the existing `project()` loop, which already
iterates per segment; there is more of that loop's own JS to run, at the
120 ms step rate, not the 16.8 ms frame rate). Radius stays constant
along a bond (no taper) — the ask is for a curved pipe, not a tapered one,
and a physical pipe/hose has a constant bore.

## 5. Measured cost — what moved, and the honest limits of this measurement

**This agent's environment has no access to the Pi.** Every number below
is from the development Mac (`Metal`, not the Pi's `GLES`/`V3D`), which
`docs/TRAPS_TESTING.md`/`docs/QUICK3D_FEASIBILITY.md` both already warn is
a different machine with different headroom. These numbers are reported
as a RELATIVE sanity check (does instance count growth cost anything
material, on any RHI backend) and as the BEFORE/AFTER pair the task asks
for — **not** as a substitute for a Pi run, which is named explicitly as
the next step in §7.

Baseline (`scripts/time_saver3d.py --piece molecule --piece chain
--frames 240 --platform auto`, main venv, this Mac, `GraphicsApi.Metal`),
before any change, on the committed fixture (25 bonds → 75 bond instances
at `bondSegs=3`; 11 chains → 33/69 link instances at `linkSegs=3`):

| piece | frames | interval | fps | cpu ms/frame | colours |
|---|---:|---:|---:|---:|---:|
| molecule | 241 | 8.52 ms | 117.4 | 2.05 | 4589 |
| chain | 241 | 8.31 ms | 120.3 | 1.99 | 4034 |

An exploratory probe (bondSegs forced to 8/12, linkSegs to 10 — a **~4×**
jump in bond instances, 75→300, and a **~3.3×** jump in link instances)
to test whether instance count genuinely stays cheap under real
instancing rather than assuming the withdrawn §4 numbers still apply:

| piece | bond instances | link instances | cpu ms/frame |
|---|---:|---:|---:|
| molecule | 300 (was 75) | 110 (was 33) | 2.49 (was 2.05) |
| chain | 300 (was 75) | 230 (was 69) | 2.23 (was 1.99) |

A 4× instance-count jump cost ~20% CPU on this machine, not 4× — evidence
(on this RHI backend; see the caveat above) that the instanced draw-call
count, not the instance count, is what the earlier per-`Model` ceiling was
actually about, and that a much smaller, chosen increase (§4.3, below)
should be comfortably inside budget. This is **inferred, not cited** as a
Pi fact — §7 names the exact command to re-run on the Pi before trusting
it there.

**The actual shipped numbers** (`bondSegs: bonds.length > 40 ? 4 : 6`, up
from `2 : 3`; `linkSegs: 5`, up from `3`) — a ~1.7-2× growth, chosen to sit
well inside the safety margin the 4× probe above demonstrated rather than
at its edge — measured the same way as the baseline above, WITH the
colorization/weight/edited changes (§3) also in place (bond instances
75→150, link instances 33→55 molecule / 69→115 chain):

| piece | frames | interval | fps | cpu ms/frame | colours |
|---|---:|---:|---:|---:|---:|
| molecule | 241 | 8.36 ms | 119.6 | 1.79 (was 2.05) | 5740 |
| chain | 242 | 8.39 ms | 119.2 | 2.77 (was 1.99) | 4651 |

Molecule's CPU figure did not move outside measurement noise; chain's grew
~39% (still under 3 ms against an 8.4 ms budget on this machine — no frame
drop, `interval_ms` unchanged at ~8.4 ms both before and after). Consistent
with §4.3's reasoning and the 4× probe above: a meaningful segment-count
increase costs real but small CPU on an instanced table, nowhere near
moving the frame rate. **Still not a Pi number** — §7's Pi command is the
next step before treating this as settled there.

## 6. Layout — explicitly unchanged

Per §3.4's module-clustering discussion: the fixed-identity-position
invariant and its dependent constants are not touched by this pass.
Nothing about WHERE a node sits changes; only how a BOND between two
already-fixed points is coloured, weighted, and curved.

## 7. What to run to verify (including on the Pi)

```bash
ruff check osmose/ scripts/ tests/
QT_QPA_PLATFORM=offscreen pytest tests/test_screensaver.py tests/test_screensaver_3d.py -q
python3 scripts/time_saver3d.py --piece molecule --piece chain --frames 240 --platform auto
python3 scripts/render_ui.py --saver 5 --platform auto   # molecule
python3 scripts/render_ui.py --saver 6 --platform auto   # chain
```

**On the Pi, before trusting any of §5's numbers there:**

```bash
ssh synthpi.local
export DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority
python3 scripts/time_saver3d.py --piece molecule --piece chain --frames 240
vcgencmd get_throttled   # confirm 0x0 before quoting anything
```

## 8. The one fork for the owner

**Genuinely curved (non-polyline) pipe geometry** — §4.2(b), a hand-rolled
swept-tube mesh via a custom `QQuick3DGeometry`, one combined `Model` for
all bonds — is buildable and was not built here, because it needs its own
design pass (moving per-step curve math across the QML/Python boundary)
and its own cost measurement, disproportionate to "curved pipes instead of
two-segmented." What ships here (§4.3) is a denser, still-straight-segment
polyline, which reads visibly smoother and stays inside the existing,
measured-safe architecture. If the owner wants the mesh version
specifically — a truly round, continuously-curved cross-section rather
than a finer-grained straight approximation — that is real follow-on work,
not a rejection, and this document names exactly where it would start.

## 9. Files touched

| file | change |
|---|---|
| `osmose/qt/qml/Osmose/MoleculeSaver.qml` | `isFormulaKind()`, `formulaBondWeight`; `edited`/`formula` carried per bond in `rebuild()`; colour override for `edited`; `_place()` accepts a per-index radius function; `bondSegs`/`linkSegs` increased; header comments updated |
| `tests/test_screensaver.py` | new tests: an edited point's bond wears `Theme.edited`; a formula point's bond is drawn wider than a plain one |
| `CLAUDE.md` | dated entry recording what shipped, per this project's documentary convention |
