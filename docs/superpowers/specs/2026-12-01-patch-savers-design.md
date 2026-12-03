# Three patch-and-playing screensavers, replacing the spectrogram

## 0. The ask

The owner, 2026-12-01, in order:

1. *"rework the midi history visualization to be more visually stimulating."*
2. *"let's replace it with a saver based on the currently loaded patch and
   settings and the most recently played notes. be creative, futuristic, and
   colourful."*
3. Offered three directions — a neon horizon, a radial HUD, a patch
   constellation — *"all 3. be very creative."*
4. Asked how notes behave, given that playing wakes the panel: **"Live when
   hand-started"** — an idle-started saver still wakes on playing; one started
   by hand stays up while the owner plays and reacts live; a touch still ends
   it.

So: three new pieces, each a portrait of THIS preset and THIS player, and the
byte-grid spectrogram goes.

## 1. Intent

The spectrogram drew the wire — every byte, the same way, whatever the sound.
The owner wants the opposite: a picture of the sound that is loaded and of
what was just played on it, that looks like nothing else on the panel and
rewards being watched. Two jobs at once:

- **An echo.** After three idle minutes, the panel shows the preset that is
  loaded and replays the last phrase played, as light.
- **A performance visual.** Started by hand from SYSTEM → DEVICE, a piece
  stays up while the owner plays and answers every note.

Success is the owner choosing to start one by hand to play along to.

## 2. Goals, non-goals, anti-goals

**Goals**
- Three distinct pieces: `horizon`, `reactor`, `constellation`.
- Each is visibly *this* preset: two different presets look different, from
  the patch alone, with no notes played.
- Each answers notes: live when hand-started, as a looping echo otherwise.
- Futuristic and colourful, within the panel's own palette families (octave
  hues, category colours, `voiceHot`), so it still belongs to this surface.

**Non-goals**
- Not a readout. Nothing here has to be legible as data; the panel is for
  that.
- No new instrument traffic. Every input is already held locally
  (`Matrix.points`, `Matrix.chains`, `CurrentPreset`, `Params`, `Voices`).
  A saver that transmits is out (the formula-pipes design's §2 rule).
- Not a rewrite of the other four pieces.

**Anti-goals** — it fails, even working, if:
- anything bright parks in one place (burn-in: the reason savers exist here
  at all, `Screensaver.qml`'s header);
- it costs frames when not on screen, or drops the panel below 60 Hz on the
  Pi while on screen;
- it reads as the spectrogram recoloured — a grid of cells marching left.

## 3. Constraints (all inherited, none new)

- **Rectangle, Repeater, transforms. Nothing else.** No `Canvas` (software
  rasteriser, banned), no `QtQuick.Particles` (not on the Pi), no
  `ShaderEffect` (Qt 6 needs precompiled `.qsb`; would render nothing on the
  Mac), no `Shapes` (one offscreen buffer each for antialiasing). Curves are
  DOTS. Lines are thin rotated `Rectangle`s.
- **Gradients are quantised.** A continuously moving gradient stop rebuilds a
  texture every frame (the aurora trap); step any animated gradient value.
- **Fixed delegate counts.** Conveyor-belt idiom, as the spectrogram did:
  Repeaters sized once, data reassigned, nothing created or destroyed per
  tick.
- **Everything gated on `active`.** Every Timer and animation.
- **1280×400**, letterboxed by the host.
- **Measure on the Pi** — CPU ms/frame across threads, not frame interval
  (vsync cannot be defeated from Mesa). Budget below in §8.

## 4. Approaches

The owner was offered three directions and asked for **all three**, so the
choice of approach is how to build three pieces without three copies of the
plumbing:

- **(A) Three self-contained QML files**, each reading the models directly.
  Simple, but the note logic (live vs echo, velocity fallback, replay timing)
  would be written three times and drift.
- **(B) One shared note source plus three QML pieces** — chosen. A small
  Python model (`NoteEcho`) turns `Voices` into one stream of *strikes*,
  live or replayed, so every piece has one input and one rule. Patch data is
  read straight off the existing models, which already have one home each.
- **(C) One parametrised "engine" piece with three skins.** Rejected: the
  three directions differ in geometry, not in colour, and a shared engine
  would flatten them into variations of one picture — against "be very
  creative".

## 5. Shared plumbing

### 5.1 `NoteEcho` — one stream of strikes (new model, my call on the name)

A `QObject` registered as `NoteEcho`, fed by the wiring from the same
`KeyboardState` events that feed `Voices`:

- **History.** When a voice's identity `(channel, note)` first appears, record
  `{key, octave, energy, at}` — `key` is `Voice.note` (the key pressed, since
  v3.3.0), `octave` the `Voices` band of `Voice.pitch` on the C0..C8 axis,
  `energy` the strike velocity /127 when `velocity_known`, else the pressure.
  Keep the last 48 (my call: enough for a phrase, small enough to replay).
  **One rolling memory across presets** — the owner's choice: a preset change
  does not clear it, so the saver always has notes to replay even on a
  preset not yet played. Memory only; empty after a restart.
- **`struck(key, octave, energy, live)` signal.** Emitted for every recorded
  strike while `live` is true, and for every replayed one while `replaying`.
- **Replay.** While a piece is up and NOT live, replay the history in order at
  its original spacing, each gap capped at 0.8 s (my call: a phrase, not a
  wait), then a 2.5 s rest, then again. Driven on the existing app tick, not
  a QML Timer, so the clock is the engine's (the `Voices.at` reason).
- **`live` / `replaying`** are set by the saver host: `live` = the saver is up
  AND was hand-started; `replaying` = up and not live. Both false when the
  saver is down, so nothing runs.
- Held notes are not re-modelled: pieces that draw a sustained note read
  `Voices` directly (pitch, pressure), live only.

### 5.2 Playing does not wake a hand-started saver

`qt/idle.py` already tracks `_hand_started`. While the saver is up and
`_hand_started`, the activity source (notes played) does **not** wake the
panel; a touch still does, and a USB keyboard key still does. An idle-started
saver is unchanged — the first note wakes it. Applies to every piece, not only
the three new ones (my call: a hand-started saver cycles, and a note ending it
only while an older piece happened to be on would be arbitrary).

`Device`/`IdleSaver` exposes `saverLive` (bool) for the host to hand to
`NoteEcho.live` and to the pieces.

**Amended 2026-12-03, the owner's ask: the three pieces are SCREENS.** "Left/
right swipe to switch between the 4 'screens' — main display, visualizer 1, 2,
3." `ViewState.screen` is which one, in a loop; a visualizer reached that way
is hand-started and live as above, but a touch does not wake it — a swipe turns
the screen and a tap returns to the display — and the dwell never moves it on.
My calls: the loop, the tap, the order (horizon, reactor, constellation), and
that a drag starting on a draggable control stays that control's. The picker in
SYSTEM and the idle saver behave as before.

### 5.3 Patch inputs each piece may read

| Source | What | Notifies |
|---|---|---|
| `Matrix.points` | every patch point: `row`, `col`, `value`, `kind`, `section`, `muted`, `edited` | `patchChanged` |
| `Matrix.chains` | `{col, row}` instrument-side joins | `patchChanged` |
| `CurrentPreset.ribbon` | 61 stripes: `column`, `section`, `lit`, `sources`, `muted` | `ribbonChanged` |
| `CurrentPreset.name`, `.tags`, `.transposeLabel` | identity | their own |
| `Params.pageModel("macros")` | the six front-panel macro values | model |
| `Voices` | live held notes: `pitch`, `pressure`, `octave` | model |
| `Theme.voiceHue`, `.voiceColour`, `.categoryColour`, `.voiceHot` | palette | — |

**What the patch data actually is** (checked against the code by the builder
review, and the pieces below are written to it):

- A point's `section` is its **destination column's** section (master,
  effects, filter, bank, shape, separator). Rows have no section.
- The 17 **source rows** are signal sources (`haken.MATRIX_ROWS`: Noise,
  OscFil1-5, BankA-C, AudioL/R, SubL/R, Direct1/2, NegDirect, Multiply) —
  not the performance axes.
- **Playing enters the matrix through a point's VALUE**: `kind == "axis"`
  (W/X/Y/Z) or a formula (which is built from the axes). These are the
  "touched" points.
- `value` is a CODE, never an amount. Where a piece wants a **magnitude**
  (my call): a decimal point's own amount (`dec_hi`/`dec_lo`, 0..1); a
  constant 1..9 as n/9; square and cube as 0.7 and 0.85; an axis 1.0; a
  formula 0.8. Fixed by kind except where the point carries a number.

**An empty patch must still be beautiful** (fresh boot, a preset with no
points): every piece has ambient motion that needs no data.

### 5.4 The colour rule across all three

Notes wear the **octave hue warmed by energy toward `voiceHot`** — the same
`Theme.voiceColour` the underlay and note names use, so a note is the same
colour on the panel and in the saver. Patch structure wears **category
colours by kind/section** (`Theme.categoryColour`). Backgrounds are deep
blue-violet to near-black, never pure black (a lit saver on black reads as a
dead panel).

## 6. The three pieces

### 6.1 `horizon` — the neon horizon

A synthwave landscape where the patch is the scenery and the notes are light.

```
  ·    ✦        .-"""""""-.        ·      ✦
          ·   .'  ═════════  '.               <- the SUN: the ribbon's 61
    ▂▃▅▇▅▃▂▁ /    ═══════════   \ ▁▂▅▇▅▃▂       stripes as its slices
  ██▌▐█▌▐██▌▐█ ─────────────── ▐█▌▐██▌▐██▌   <- SKYLINE: macro towers
 ═══════════════════════════════════════════  horizon
      ╱    ╱   ▌ ╱   ╱ ▐  ╲   ╲    ╲
    ╱    ╱   █  ╱  ▐ ╱  █   ╲    ╲    ╲     <- note PILLARS on the grid,
  ╱    ╱ █   ╱   █ ╱      ╲ ▌  ╲    ╲    ╲     receding as they age
```

- **Sky.** Quantised vertical bands, indigo → magenta at the horizon, with a
  slow drifting starfield (~80 dots, parallax in two layers).
- **The sun.** A disc on the horizon built from horizontal slices — one per
  ribbon stripe (61), each a `Rectangle` whose width is the circle's chord at
  that height. A LIT stripe is a slice in its section's colour; an unlit
  one is a gap (the synthwave "cut"). The slices scroll slowly downward
  through the disc and the disc rises and sets over ~60 s, so the cut lines
  never stand still. Edited points tint their slice toward `voiceHot`.
- **The skyline.** Six towers in front, one per front-panel macro, height
  from its value, lit windows counting up the tower; behind them a fainter
  ridge of thin spires, one per matrix column, height by how many points
  that column receives. Both layers drift sideways at different speeds and
  wrap (parallax), so the silhouette never parks.
- **The floor.** A perspective grid in the preset's dominant section colour:
  horizontal lines spaced by `1/z`, scrolling toward the viewer; vertical
  lines as thin rotated Rectangles fanning from the vanishing point.
- **The notes.** Each strike stands a **light pillar** on the grid at its
  key's x (C0..C8 across the near edge), height by energy, wearing its note
  colour, with a dimmer reflection below the grid line. It then **recedes**:
  its z grows, so it slides toward the vanishing point, shrinking and
  fading over ~8 s. A pool of 48 pillars, recycled oldest-first. Live held
  notes (`Voices`) are a tall beam at the near edge that leans with the
  pitch bend and brightens with pressure, and a strike flashes a ring
  across the grid floor from its foot.

### 6.2 `reactor` — the radial HUD

A sci-fi instrument core: the patch as rotating rings, the notes as a polar
piano roll radiating out.

```
   ║▌▐║║▌     ·  ✦ ·  ·          ▌║▐║▌▐
   ║▐▌║▐║   ╭──═══─══─═══──╮     ║▐▌║▐║   <- TELEMETRY wings: the patch
   ▐║▌▐║  ╭─╯ ◜‾‾◝  ◜‾‾◝  ╰─╮   ▐║▌║▐║      as scrolling bar code
   ║▐║▌▐  │  ◟75◞ ◟29◞  ◜‾◝ │   ║▌▐║▐▌
   ▌║▐║▌ ✦┤      ◉ ←core ◟◞├✦  ▐║▌▐║║   <- note spikes ripple outward
   ║▐▌▐║  │     ↻ sweep     │   ║▐║▌▐║
   ▐║▌║▐  ╰─╮   ◟▁▁◞     ╭─╯   ▌▐║▐║▌
   ║▌▐║▐║   ╰──═══─══─═══──╯    ║▐▌║▐║
```

- **The core** (centre, ~380 px across). Concentric rings turning at
  different speeds and directions:
  - **outer ring** — the 61 ribbon stripes as radial ticks around the circle,
    lit ones in section colour, length by `sources`;
  - **gauge ring** — the six macros as dotted arcs, each filled to its value,
    with a bright head dot;
  - **chain ring** — one dot per `Matrix.chains` join, orbiting faster;
  - **the heart** — a disc that pulses with recent note density (strikes in
    the last 2 s), brightening and swelling as playing gets busier.
  A **radar sweep** arm turns once every 6 s; anything it passes brightens
  briefly behind it.
  **Amended 2026-12-03, the owner's asks on seeing it:** a hexagon and two
  counter-turning triangles sit round the heart; the whole core is lit from
  above (stacked plates, a sunk well, shadows, a shaded sphere); the colours
  are the theme's hues at full saturation (`Theme.neon()`); and nothing snaps —
  glow and swell are eased and the notes' clock is per-frame, not 30 Hz.
  Shapes thrown outward by each strike were tried and REMOVED: too fast.
  Its frame cost on the Pi is in §8.
  The WINGS became the PHRASE the same day (a bar a note, length by key,
  brightness by strike, `Theme.keyNeon`), replacing the patch-point telemetry
  and the touched-point flash below; constellation's map was dimmed and its
  packets brightened so a quiet note is never lost in it.
- **The notes.** Angle is the key (C0..C8 around 330°, a gap at the bottom),
  radius is AGE: a strike appears at the heart's edge as a dot plus a radial
  streak (length by energy) in its note colour, and travels outward to the
  rim over ~6 s, fading — so a phrase leaves expanding arcs, a chord a
  burst. Pool of 48. Live held notes are a steady beam from heart to rim at
  their pitch angle, flickering with pressure.
- **The wings** (left and right of the core, the panel's spare width).
  Columns of "telemetry": thin horizontal bars, one per patch point, coloured
  by kind, length by |value|, muted ones dim, scrolling slowly upward and
  wrapping — the patch as a bar-code readout (length by magnitude, §5.3).
  A strike flashes the wing bars of every TOUCHED point (axis or formula
  value) in the note's colour — playing lights exactly the points playing
  reaches.

### 6.3 `constellation` — the patch as a star map

The matrix as a living sky; notes are energy flowing through the patch's own
wiring.

```
   ✧      ●━━━━━━━●            ✧        ·
      ●╌╌╌╌╌╌╌╌╌╌╌╌╌●   ●         ✧
   ●━━━━━━━━●━━━━━━━━━━━━●       <- STARS: sources and destinations
      ╲       ✺ ← pulse  ╲          LINKS: one per patch point, dotted
   ✧   ●━━━━━━━━●━━━━━━━●          CHAINS: faint arcs, dest → source
          ●╌╌╌╌╌╌●   ✧
     · nebula drifting behind, in the preset's colours ·
```

- **Stars.** Every matrix row that sources a patch point and every column
  that receives one is a star. Sources sit on a slow-turning outer ellipse,
  destinations on an inner one turning the other way, with a gentle fake
  3D tilt (scale and opacity by a projected depth) so the sky has depth.
  A DESTINATION star wears its column's section colour. A SOURCE star wears
  a colour by row FAMILY (my call, since rows have no section): oscillators
  /filters, banks, audio in, sub, direct/negdirect, noise/multiply — six
  families, six hues from the cool end of the voice arc so they read as
  "where sound comes from" against the warmer destinations. Size grows with
  how many links a star has.
- **Links.** Each patch point is a dotted curve from its source star to its
  destination star (dots along a quadratic bend), coloured by kind, dot
  density by magnitude (§5.3); muted links are sparse and dim, edited ones ringed in
  `voiceHot`. Chains are faint dotted arcs from a destination back to its
  source row — the patch's feedback made visible.
- **Pulses.** Playing enters a patch at its TOUCHED points (axis or formula
  values, §5.3), so that is where light starts (my call, the builder
  review's first option): a strike ignites every touched link at its
  midpoint in the note's colour, and a packet races from there to the
  link's destination star, which flares; where a chain leaves that
  destination the packet continues, dimmer, one hop. Energy sets brightness
  and speed. A patch with no touched points (all constants) launches from
  every link instead, so playing always shows.
  Packets come from a fixed pool (my call: 96) and a strike that finds the
  pool spent simply launches fewer.
- **Nebula.** Behind it all, three or four large soft blobs (quantised
  radial-ish gradients built from stacked translucent Rectangles, the aurora's
  technique) drifting slowly, hued from the patch's two most-used sections.
- **Live held notes** brighten every touched link by pressure, so a held
  chord makes the patch's playable wiring burn.

## 7. Replacing the spectrogram

- Remove `SpectrogramSaver.qml`, `models/spectrogram.py` and
  `tests/test_spectrogram_model.py`, and the spectrogram's entries in
  `Screensaver.qml` (`names`, the `Loader` switch, `silent()`), `qt/idle.py`
  (`SAVER_PIECES`), `registry.py`, `wiring.py`, `app.py`, `probe.py`,
  `DeviceMenu.qml`, `docs/UI_DESIGN.md`, and the tests that name it —
  **after** grepping each (`scripts/gen_spectrograms.py`,
  `gen_sparklines.py` and `FormulasView.qml` mention the word and may be
  unrelated; check before touching). `silent()` keeps its shape with no
  silent piece left; the pieces need no ring.
- The design doc `2026-08-09-spectrogram-screensaver-design.md` stays in the
  archive (reasoning, not snapshot), with a pointer added saying the piece
  was replaced and by what.
- Count goes 6 → 8. `SAVER_PIECES` and `Screensaver.names` change together
  (`test_the_python_and_qml_piece_lists_are_THE_SAME_LIST`); `dwell` and
  `fadeMs` unchanged.

## 8. Budget and verification

- **Delegates:** each piece ≤ ~1,500 Rectangles total (the spectrogram was
  585 and fine; the aurora is the heaviest existing piece — measure it as the
  reference). If a piece needs more, cut dot density first.
- **On the Pi**, per piece: CPU ms/frame with `vcgencmd get_throttled` clean,
  idle and while replaying 48 notes, and live with a held chord. Must hold
  60 Hz; record the numbers in this document.
  **MEASURED 2026-12-03**, 12 s a piece, started by hand, 'karplus & modMan'
  (42 points), NO NOTES SOUNDING, not throttled. Frames are the process's own
  v3d render jobs (`/proc/PID/fdinfo`), GUI and render are % of one core:

  | piece | first build: fps / GUI | now: fps / GUI / render / GPU |
  |---|---|---|
  | lissajous (reference) | 58.5 / 24 | — |
  | aurora (reference) | 59.5 / 14 | — |
  | horizon | 46 / 95 | 59.5 / 46 / 47 / 12 |
  | reactor | 59.5 / 51 | 59.5 / 45 / 66 / 28 |
  | constellation | 42 / 66 | 57.9 / 56 / 64 / 23 |

  The cost was QML bindings per frame, not drawing: what moves together now
  moves as one item, and a constellation dot is two constant weights. NOT yet
  measured: an echo replaying. **LIVE PLAYING, the same day:** the owner's
  chords (1,000-4,800 messages a second, both ports) took the reactor to
  10-40 fps with the GUI thread at 100%. Replayed through the app on the Pi,
  the MIDI itself was 1.2 ms a tick and `Voices` -> QML 6.2: a model RESET a
  key, every role re-sent, and the page's glow and names re-binding unseen
  under the piece. Rows now come and go one at a time (0.5 ms), the hidden
  drawings rest, and the play port parses note-ons alone. The first of those
  builds held 41-56 fps under the same playing. **If a piece needs more,
  the next step is a fragment shader (`pyside6-qsb` ships with PySide), the
  owner's choice over a C++ item or a separate program** — at the price that
  `render_ui.py` and the suite draw with the software backend, which shows
  no `ShaderEffect` at all.
- **Suite:** each piece put up and compared with itself 0.35 s later (the
  "a piece is a state of one Loader" trap); an empty patch renders without
  QML warnings; `NoteEcho` unit tests (history cap, velocity fallback,
  replay spacing and cap, live vs replay gating, nothing emitted while
  down); the hand-started-saver-survives-playing rule in `test_idle`.
- `render_ui.py --saver N` renders each; add a way to seed a remembered
  phrase so the echo is visible in a still.

## 9. Decisions, and whose

The owner's: replace the spectrogram; all three directions; live when
hand-started, echo otherwise; one rolling memory across presets.

Mine, for the owner to check: the `NoteEcho` name and its 48-strike cap;
the replay gap cap (0.8 s) and rest (2.5 s); hand-started surviving play for
EVERY piece; light starting at touched points (axis/formula values); source
stars coloured by row family; magnitude by kind except where a point
carries a number.

## 10. What is left to the builder

Exact speeds, sizes, dot counts, ease curves, the specific hue of each
background band, how the sun's slices map stripe → height, and the precise
fake-3D projection — tune by eye against renders on the Pi, within §8's
budget. File and object names follow the repo's conventions
(`HorizonSaver.qml`, `ReactorSaver.qml`, `ConstellationSaver.qml`, objectName
`saverHorizon` etc.).
