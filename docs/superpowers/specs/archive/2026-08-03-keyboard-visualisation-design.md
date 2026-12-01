# The keyboard, drawn — design

2026-08-03. TODO §3, *Use the keyboard stream*: the core decodes the full MPE
stream into `KeyboardState` and nothing draws it. `KeyboardState` sits on
`wiring.IGNORED` with the reason written in: *a model for this wants to be
shaped by whatever draws it, not the other way round*. So this is a design for
the drawing first and the model second — in that order on purpose.

## Scope: the visualisation alone

TODO §3 lists three things in value order — a live keyboard visualisation,
tempo derived from playing, MPE-aware feedback on the macro row. This builds
the first and only the first.

- **Tempo from playing** is deliberately left. `Keyboard.notes_since()` and
  the onset ring exist and the arithmetic (`Clock.tap`'s median of five gaps)
  exists; what is missing is the judgement about *which onsets count as a
  beat*, which is a musical decision that wants a person at the instrument
  playing against it, and nothing in this session can play. Building it blind
  would be constructing a fixture out of a belief — the exact shape this
  project's trap list warns about. The visualisation is placed where that
  feature will later live (see below), so the raw material ends up on the same
  page as the clock it would drive.
- **MPE feedback on the macro row** is untouched: it is the vaguest of the
  three and the macro row is the most budgeted real estate on the surface.

## Where it lives: the arp page

Four candidates were weighed.

1. **The arp page** — CHOSEN. `AppShell.qml` already calls it *"the one page
   whose subject is a GESTURE rather than a set of values"*. Its band
   (1280×158 below the macro bay) is occupied by a single left-anchored row of
   tiles — tempo, tap, run, help — leaving ~550×150 free at the right, the
   largest unclaimed rectangle on any page. No tab budget is spent, no header
   budget is spent, and tempo-from-playing (the next item in §3) belongs
   beside the clock, which is this page. Cost, stated: the picture is visible
   only while the arp page is up. The help block expands to four slots and
   compresses the lane; the lane hides itself below a minimum useful width
   rather than drawing an illegible sliver — stated in the QML rather than
   discovered.
2. **A tenth page** — rejected. The tab strip is budgeted and tested; a whole
   page for a readout with no controls is the most expensive way to buy
   pixels this surface has.
3. **The header** — rejected. Persistent visibility is attractive, but the
   header is budgeted to the pixel (`READING` lost the word `DEVICE` to a
   152px lane) and a legible continuous-pitch axis does not fit in what is
   left.
4. **A screensaver piece** — rejected outright: PLAYING COUNTS AS ACTIVITY,
   so the saver dismisses the moment anybody plays. A keyboard visualisation
   there would never be on screen while a note is sounding.

## What it draws

A lane styled like the page's own tiles (`pageWash("arp")`, well edge,
radius), labelled `KEYS`, drawing every sounding voice against a fixed pitch
axis:

- **x = `Voice.pitch`** — the CONTINUOUS pitch, note plus bend, which is the
  whole point on an Osmose: a picture drawn on note numbers alone shows a
  keyboard being played by somebody who never moves (`core/keyboard.py` says
  exactly this on `Voice.pitch`). The axis is the piano's 88 keys, A0..C8
  (21..108), FIXED — the badge's argument: a fixed silhouette makes two
  moments comparable. Faint ticks at every C, labelled at the foot. Pitches
  outside the axis clamp to its ends rather than leaving the lane.
  *(Superseded 2026-08-03 — see the second addendum: the axis is the KEYBED,
  C2..C6, and the fixed-silhouette argument survives the narrowing.)*
- **bar height = pressure** — the Osmose's expressive dimension, over a small
  stub so a resting note is still visible.
- **bar colour = slide (Y)** — a blend from the page accent toward ink,
  because a second *positional* encoding on a bar whose height already moves
  would be unreadable at 150px. A micro-legend at the lane's foot says
  `height pressure · colour slide`, because an encoding nobody is told about
  is decoration.
- **`N VOICES`** top-right while anything sounds; `nothing sounding` faintly
  centred while nothing does. The lane is anchored, not sized from content,
  so the empty state cannot collapse it (the zero-height trap).

**Velocity is deliberately not drawn, and the play port stays `discard=True`.**
The keyboard this app actually parses arrives on the Haken port, where
velocity is fixed at 127 — measured, all 305 note-offs — and the only real
velocity this instrument produces is on the play port, which `wire/ports.py`
drains unparsed. Opening it would buy one dimension at the cost of parsing a
second full MPE stream on the hot path of a Pi currently throttled to
600 MHz, for an instrument whose own engine expresses loudness as pressure.
If velocity is ever wanted, the flag in `ports.py` is the thing to change and
this paragraph is the record of why it was not.

**Nothing in the lane animates.** No Timer, no Behavior, no animation — the
data itself is continuous at up to one update per tick, and the frozen-surface
test (`test_a_frozen_surface_has_NOTHING_still_moving_in_it`) stays exactly as
strong as it is.

## The model: `Voices`

A `QAbstractListModel` named `Voices` — not `Keys` (QtQuick's own attached
type) and not `Keyboard` (the search keyboard component already in the
module). One row per sounding voice, in the order `Keyboard.voices()` already
returns (by note then channel, so rows do not swap while a bend moves).

- Roles: `pitch` (float, continuous), `pressure`, `slide` (0..1), `note`,
  `channel` — the fields the drawing reads, and nothing else. No velocity
  role: the port we parse fixes it at 127 and a role nothing draws is the
  `stale.labels` shape.
- `set_voices(voices)`: if the identity set — the (channel, note) pairs in
  order — is unchanged, `dataChanged(0, n-1, [Pitch, Pressure, Slide])`; the
  delegates persist and only the moving bindings re-evaluate, which is what
  makes one update per tick affordable. If the set changed (a note began or
  ended), a model reset — at most ~12 delegates of three items each, once per
  note event, not per tick.
- `count` property with its own notify, for the readout and the empty state.

Wiring: `KeyboardState` comes OFF `IGNORED`; `_on_keyboard` hands
`event.voices` to the model; `adopt()` seeds it from `EngineSnapshot.keyboard`
(which already exists for exactly this consumer). Registered as `Voices` in
`Singletons`, `build()` and `REGISTERED`.

The `Repeater`'s model is gated on the lane's visibility: `ArpPage` is
instantiated whatever page is showing, and invisible delegates still
re-evaluate on `dataChanged` — so while playing on the FX page, sixty updates
a second would otherwise re-bind bars nobody can see.

## Cost — an estimate, not a measurement

The Pi is under-voltage throttled to 600 MHz and `time_keyboard.py` needs the
Pi, so nothing here is measured where it matters. Estimated: one
`set_voices` per tick while playing, a key comparison over ≤12 tuples and one
`dataChanged` over ≤12 rows × 3 roles ≈ tens of microseconds of Python plus
≤36 QML binding re-evaluations — small against `Params.apply()`'s measured
12.1 ms budget ceiling, and zero while nothing moves (`take_change` gates
publication) or while the lane is off-page (no delegates exist). Re-estimate
on the Pi once `vcgencmd get_throttled` reads 0.

## Testing

- The model is driven against **the four real performances** in
  `tests/fixtures/keyboard/` via `corpus.performances()` — fed through the
  real `core.Keyboard`, snapshotted at intervals, pushed through
  `set_voices` — because a constructed fixture is only as true as the belief
  that built it, and this stream's beliefs have been wrong here before.
  Constructed messages are used only where the point is a pairing the
  captures cannot isolate (the same split `test_keyboard.py` already makes).
- The lane is asserted at the surface: delegates exist and match the model,
  x orders by pitch, height follows pressure, and the empty state renders —
  with voices SEEDED in `tests/surface.py` and `render_ui.py`, because a
  fixture that leaves the lane empty is the tag-chip trap in yet another
  place.
- The full suite must go from 1687 passed upward, `ruff` stays clean, and the
  arp page PNG gets looked at.

---

## Addendum, later the same day: the underlay

The owner asked for the second consumer: *"Behind the current page, while
playing — the MPE voices render as a dim layer under whatever page is up,
appearing only while notes are down. The KEYS lane on the arp page stays as
it is."* `VoiceUnderlay.qml`, drawn by `AppShell` as its FIRST child.

### The design, and what was rejected

- **Legibility is settled by z-order, not by an opacity argument per page.**
  Every control on this surface sits on an opaque well or wash
  (`Theme.washed` ends in alpha 1.0), so a layer painted first can only ever
  show where the CHASSIS is — the header band, the 9px seams between tiles,
  the margins. A number somebody is reading cannot be sat behind. The one
  text on bare chassis is the preset panel's, full white over a glow capped
  at ~0.24 alpha; looked at rendered, the contrast is untouched.
  *(Spent 2026-08-03, by the owner — see the second addendum: the tiles are
  glass now and the guarantee became a measured budget.)*
- **One vocabulary.** Each voice is a soft column of light: x the continuous
  pitch on the lane's own fixed A0..C8 axis, hue the lane's slide blend, and
  pressure — height in the lane — is BRIGHTNESS here (0.06 resting, 0.24
  flat out), because the underlay has no floor line to grow from and a
  second geometry under a dense page would be noise. Rejected: colouring by
  the current page's hue. The voices are a fact about the hands, independent
  of the page; recoloured per page, the same note would look like nine
  different things.
- **Arrival is `Theme.easeExternal` (180 ms)** — the surface's named duration
  for "something the instrument did": fully lit inside a note's own attack,
  slow enough that the first note is not a flash on a panel that was dark a
  frame ago. **Departure is mostly the instrument's own**: pressure decays to
  ~0 before the note-off arrives (the fat-model-d capture ends 18 → 0 then
  `note_off`), so each column reaches its floor before its row leaves the
  model, and the same 180 ms covers the residual. Voices inside a sounding
  chord arrive and leave hard, exactly as on the lane — the data is the
  animation. The Behavior's duration is Theme-fed so `freeze_animations`
  reaches it; `test_the_fade_is_fed_by_the_ease_the_freeze_reaches` pins the
  binding, because the frozen-surface walk only catches an animation RUNNING.
- **Rejected: drawing under the browser.** Its wash is opaque over the whole
  panel, and covered is not free — an obscured delegate still re-binds at up
  to sixty a second — so `!ViewState.browsing` gates the layer off.

### Cost

Idle is FREE by construction: `Voices.count === 0` makes the layer invisible,
the Repeater's model `null`, and no delegate exists — the standing cost is
one `count` binding that notifies only when the number moves. Playing is ≤12
Rectangles re-binding on the same `dataChanged` the lane already takes; a
Rectangle gradient is vertex-coloured geometry, not a texture, so a stop
colour moving is a handful of vertices. On the arp page both drawings render
— that is the one page that pays twice, and it is the page whose subject is
the gesture. Unmeasured on the Pi, same caveat as the lane's estimate above.

---

## Second addendum, 2026-08-03: the glass tiles and the keybed axis

Two owner requests, decided together because each moves a number the other
section above treats as settled.

### The tiles are glass — the structural guarantee becomes a measured budget

*"Make the squares around knobs translucent so the background animation
shows."* That is precisely the guarantee the first addendum's legibility
argument rested on, and it is spent knowingly. The control tiles — the slot
rectangles under `KnobDial`, `ValueWell` and `ScaleSelect`, in both control
rows and nowhere else — take `Theme.glass(wash)`: the translucent colour
(alpha 0.55) that composes over the bare chassis to the SAME resting pixel,
so an idle surface renders byte-identically (measured: zero pixels differing
beyond rounding outside the glow columns, before against after) and a
sounding one passes 45% of the underlay's light through every tile.

What replaces the guarantee, measured on the rendered committed chord:

- A knob's READING is still structurally safe — the hub is opaque
  `Theme.chassis`. 13.9:1 ink-on-hub, unchanged.
- The strongest rendered voice lifts a clean tile background +0.012 linear
  luminance and costs the EQ page's caption 4.9:1 → 4.7:1 at its strip;
  worst clean patch 4.5:1 → 3.8:1, where no text is drawn. (Measured on the
  shipped keybed axis; the opaque baseline is glassAlpha 1.0, which the
  compensation makes exactly the old rendering.)
- The theoretical ceiling (full pressure AND full slide directly under a
  caption) is ~2:1 on that caption for as long as the note is held that
  hard; value readouts never see it.

The underlay's 0.06..0.24 alpha did NOT come down: the glass alpha is the
attenuator, and the two constants are now coupled — the underlay's header
carries the numbers and says so. Scope: control tiles only. `Theme.glass`
compensates against the CHASSIS, so a glass panel inside a Modal would
compose over the modal's own colour and come out lighter than asked — the
preset panel, browser and modals stay opaque. The press trap gains a glass
form: `Theme.pressed()` returns an opaque colour, so `ScaleSelect` runs it
*through* `glass()`; `tests/test_glass.py` pins the alpha under a finger,
the one byte the trap would flip.

### The axis is the keybed — C2..C6, homed on the model

The 88-key axis clipped its own end labels (C8 rendered flush off the lane's
edge; C1 sat 3.4% in with its centred label overhanging the plot) and spent
39 of 87 semitones on notes this instrument cannot play. Measured off the
committed captures rather than off the spec sheet: `keyboard-mpe-haken`
touches note-on 36 and note-on 84 exactly — the Osmose's 49 keys, both
extremes, one pair of hands — and the continuous pitch (note plus bend)
never leaves 36.0..84.0 in any of the four performances.

So the axis is C2..C6 (36..84), and the bounds live ONCE, as
`Voices.PITCH_LO`/`PITCH_HI`, with both drawings BINDING them —
`test_the_two_drawings_bind_the_model_s_one_axis` reads the live items, so a
local copy in either file fails rather than drifts. The fixed-silhouette
argument survives: the axis is still fixed, just fitted to the instrument.
End labels align inward from their ticks (the ruler convention), which is
what fixes the clipping structurally. Notes outside the axis stay defined:
the engine allocates voices for MIDI-injected notes too, and both drawings
clamp a pitch to the axis ends — a note at 100 pins at the right edge,
visible and wrong-looking, which is the honest state. Octave-shifted
playing (the front panel can transpose the keybed) pins the same way; if a
real corpus ever shows sustained playing outside C2..C6, the axis test's
equality assertions are the place that argues it, on new captures.

---

## Third addendum, 2026-08-03: velocity, the colour rule, and the widened axis

Three owner requests, decided together because they land on one drawing:
*"make the height of the bar be the velocity"*, *"colour by octave, less
diffusion when not pressed hard, orange for high pressure — not white"*, and
*"thinner lines to support an octave more in both directions"*. Between them
they overturn three decisions this document pinned, and each overturn is
recorded here rather than deleted from the sections above.

### Velocity is drawn, and the play port is open — overturning "Velocity is deliberately not drawn"

The launch decision's own condition dissolved. It rested on `discard=True` —
the play port drained unparsed — and its paragraph in `wire/ports.py` ended
*"the moment anything DRAWS velocity, this flag is the bug"*. This is that
moment. The port is opened (still `listen_only`; the play port takes no MIDI
in anyway, measured) and `Keyboard.strike` reads it for exactly one datum:
the note-on velocity, the only real one this instrument produces (Haken port
127 fixed, all 303 committed note-ons).

**The correlation rule.** The two ports announce the SAME keypress on
channels they allocate independently, so feeding both into one decode would
draw every note twice — the engine routes KEYS to `strike()` and never to
the voice decode. The join is BY NOTE NUMBER, the one coordinate the two
wires share (sound for a keybed: one key is one note), inside
`STRIKE_WINDOW_S` (0.5 s), reaching BACK when the Haken half drained first
in the same poll. `Voice.velocity_known` says whether the join happened.

**The failure mode, stated:** a fast re-strike of one key inside the window
with the ports interleaving out of order can hand strike N's velocity to
press N+1 — one bar one strike wrong, corrected at the next event. When no
strike correlates at all (MIDI-injected note, quiet play port, an unmeasured
`External MIDI Mode`), the voice stays `velocity_known=False` and the bar
falls back to PRESSURE — the picture this lane always drew — never to the
wire's constant 127, which would draw a port artefact as a fortissimo.

**No committed capture holds both ports of one take** — the four
performances are separate recordings — so the joint tests and the seeded
fixture construct the interleaving from real halves (real Haken traffic,
real play-port velocities) and say so. A two-port simultaneous capture is
the thing that would settle the window and the skew.

**Cost:** one mido.Message per play-port event, ~270/s while playing hard
(measured off keyboard-mpe-play: 7,577 messages in 28 s), a few per 16 ms
tick, each dismissed by `strike()` with one type test unless it is a
note-on. Unmeasured on the Pi, like the lane's own estimate above.

### The colour rule: octave says WHERE, orange says HOW HARD — overturning "bar colour = slide"

`Theme.voiceColour(octave, pressure)` is the ONE home; both drawings call
it, and `test_the_two_drawings_answer_ONE_colour_rule` reads the live items.
The base hue is the note's octave band — seven generated entries
(`gen_hues.py`, policed by `--check` like every table) on a cool arc,
magenta-purple C1 to yellow-green C7, stopping 53° short of the hot orange
so warmth means exactly one thing. Pressure blends toward `voiceHot`
(orange, the held band's lightness with more chroma: pressure is a STATE,
and state on this surface is chroma). The 0.85 cap is the old slide rule's:
a note pressed flat out is still faintly its octave's orange.

**Diffusion follows pressure** in both drawings — the lane bar's halo
(10..56 px) and the underlay column's spread (28..92 px, was fixed 72) —
so a light touch is a tight cool line and a hard press a wide warm glow.

**Slide is no longer drawn anywhere.** Height is the strike, colour is
octave+pressure, diffusion is pressure — every channel is spoken for, and a
role nothing draws is the `stale.labels` shape this spec itself cited when
it refused velocity. The core still decodes `Voice.slide`; the model role
is removed (`test_the_velocity_role_EXISTS_and_the_slide_role_does_not`
records both directions of the overturn). If Y is ever wanted back it needs
a new channel, not this one.

**The glass budget was re-measured, because the worst case moved.** The
first addendum's numbers were taken against slide-to-white; orange at full
pressure is a far lower luminance. `measure_underlay_contrast.py`, worst
case parked directly under the EQ caption: 4.81:1 idle → 4.76:1 lit, +0.014
max lift through a tile, +0.032 on bare chassis — against the old rule's
~2:1 theoretical ceiling. The recolour RELAXED the budget; nothing needed
turning down.

### The axis is C1..C7 — overriding the second addendum's measured keybed

The owner's call, and it deliberately widens PAST the evidence: the keybed
is still C2..C6, measured, and cannot reach the outer octaves. What they
buy is notes that did not come from the keybed — the engine allocates
voices for MIDI injected over the Haken port, which used to pin at the
keybed's edge. The bounds moved in their one home (`Voices.PITCH_LO/HI`);
the bars thinned 5px → 4px because the semitone spacing fell ~11px → ~7.6px
and 4px keeps 3.6px between chromatic neighbours; the octave hues went five
→ seven at 34° steps, where neighbours still tell apart and the hue
CONFIRMS position rather than carrying it alone (the generator states the
limit). The axis equality test became
`test_REAL_the_keybed_sits_INSIDE_the_axis_and_the_captures_place_it`:
the measured 36.0/84.0 is still asserted exactly, and the axis must contain
it strictly.

## Fourth addendum, 2026-09-18: the names — a third drawing, which SPELLS it

The owner's whole instruction: *"label the note being played, aligned just
above the bottom of the macro cells — in the grey area (that is the alignment
to use, not a constraint on where on the x axis to draw)."*

`VoiceNotes.qml`, and it answers a question the first two drawings deliberately
cannot. The lane puts every voice on a ruler labelled at the Cs and nowhere
else, which is a position you read by COUNTING; the underlay is not a readout
at all, by its own header's first paragraph. Neither can be asked, at a glance,
*which* note that was. This one says `F#3`.

### It is NOT an extension of the underlay, and the paint order is why

The obvious home was a second `Repeater` inside `VoiceUnderlay.qml` — same
model, same axis, same colour rule, no new file. It is the wrong home for one
reason: the underlay is the shell's FIRST child precisely so every control tile
paints over it, and the tiles are glass at 45%. That is right for LIGHT, which
is the point of a layer that shows *where* the chassis is, and wrong for WORDS:
a note name at 45% on a near-black tile is a smudge, not a readout. So this is
declared AFTER both bays in `AppShell.qml` and paints over them — and still
under the browser, SYSTEM, the modals and the three scrims, every one of which
takes the whole panel and has its own reason to cover it.

`test_it_paints_OVER_the_bays_which_is_what_separates_it_from_the_light` is the
gate, and it is the only test in the file that would notice: a name gone to 45%
is still counted, positioned and coloured exactly as every other assertion
there requires.

### The alignment is borrowed; the x is this drawing's own

The vertical comes from something else on the panel — the macro bay's own
bottom edge, `anchors.bottom: macroBay.bottom` with 3px under it, rather than
arithmetic on `Theme.headerHeight + Theme.macroHeight`, so the band follows if
either metric ever moves. The anchor holds on the pages where the bay is
invisible too, because an invisible `Item` still has geometry.

The strip it lands in was measured off a render: a macro knob's own tick mark
sits at y≈214 against a bay that ends at 242, so there are ~27px of empty grey
below it, and one line of `Theme.sizeLabel` type fits without touching anything
the bay itself draws. A label whose pitch puts it LEFT of the
macro rule lands on the preset panel's own lower chassis instead, which is
equally empty — and that is not a fallback, it is the instruction: the x is
free. `test_the_x_is_NOT_confined_to_the_macro_bay` exists so a later tidy-up
that parents this inside the bay fails rather than quietly satisfying every
other test in the file.

**Notes close together overlap, and that is kept.** The axis gives ~17.8px a
semitone across the full 1280, so a chromatic cluster — which is exactly what
MPE hands produce — draws as overlapping words. One line at one height is the
instruction; staggering them would be answering a question nobody asked, and
`test_every_label_shares_ONE_baseline_whatever_its_note` holds it that way.

### Two corrections off the panel, which is the only place they could come from

Both are the owner reading the real thing at arm's length, and both replace an
estimate with a measurement:

**The margin is 3px, not 6.** 6 was a line of type comfortably clear of a 27px
strip and nothing derived it. `BAND_MARGIN` in the test pins the new one
exactly rather than as a band, because a number that was LOOKED AT should not
be rounded back off by a later tidy.

**The face is `faceLabel`, not `faceValue`.** The ask was a narrower font, and
condensed-versus-mono is the entire width choice this design system offers —
`qt/config.py` keeps two preference lists, one resolving to IBM Plex Sans
Condensed and one to IBM Plex Mono. It should have been the label role from
the start on the system's own reasoning: that mono list exists because *"mono
numerals read as measurement rather than styling"*, and a note NAME is not a
measurement. The lane's own C1..C7 ruler ticks are the one place a note name
IS a measurement, and they keep the mono face.

It also buys room in the only place this drawing is short of it — condensed
glyphs at one pixel size overlap less than mono ones, so the cluster above is
less bad without the alignment moving. The test asserts the ROLE, never a
family name: the fixture pins DejaVu for speed, the Pi resolves IBM Plex Sans
Condensed and the dev Mac DIN Condensed, so a family assertion would be a test
of which machine ran it.

### Third correction: the sharp is raised and smaller

The owner again, looking at the panel: *"check out f#4 G4 and similar sharps
next to each other. perhaps using superscripting with slightly smaller font
size for # would help."* It does. A sharp is three glyphs to a natural's two
and `#` carries as much ink as a letter, so `F#4 G4` read as one blob even
condensed. Raised and smaller, the `#` reads as a MODIFIER on the letter,
which is what it is, and the two names separate.

**Measured, same letter so the `#` is the only difference:** `F4` is 19.6px
and `F♯4` is 25.8px against the fixture's face — the mark costs 6.2px, about a
third of the natural's whole width, where a third full-size glyph costs half
again. `test_the_raised_sharp_costs_well_under_a_full_glyph` pins it as a
CEILING at 40% rather than an equality, because it is a font measurement and
the three machines resolve three different faces.

**It does not stop them overlapping and does not claim to.** At ~17.8px a
semitone two adjacent labels still share pixels — `Text` width includes side
bearing, so the glyphs clear where the items do not. One line at one height is
still the instruction; this makes the collision smaller, not absent.

**0.82 of the name's own size, passed in rather than baked in.** At the
labels' 17px that is 14, chosen by looking: 11 and 12 read as an apostrophe
and at 13 the crossbars merge into a smudge. `Theme.noteMarkup` takes the
pixel size as an argument so the ratio follows whatever the caller draws at.

**`Text.RichText`, not `Text.StyledText`, and that cost an hour.** StyledText
silently DROPS `<sup>` — it is not in that format's tag subset — so the first
attempt rendered identically to plain text and read as a caching problem
rather than as an unsupported tag. Rich text was then measured rather than
assumed, because these labels re-bind `color` every tick and a QTextDocument
per voice per frame would be a real cost on a 600 MHz-throttled Pi: **12
voices republished with moving pressure are 1.16 ms a publish with rich text
and 1.29 ms with plain**, i.e. the same within noise. The cost is the model
publish and the underlay's gradients, not a three-character document. Plain
text stays the default for everything else — `noteName` is still what
`SeqPage.qml` asks for, and a label handed markup it does not parse renders
the angle brackets.

### The word is the KEY; the position is the PITCH

The one place this drawing can look inconsistent with itself. `text` is bound to
`note` — the key that was struck — and `x` to `pitch`, the continuous pitch the
other two drawings use. On an Osmose every held key bends the whole time it is
down, so a label bound to `pitch` renames itself under a finger that never
moved. The key is the fact a NAME can state; the bend is the fact a POSITION
can. So the word stays put and the word's position travels, which is also what
makes the label read as belonging to the column of light under it.

Nothing else in the suite would see that binding swapped: the counts, the
order, the colour and the alignment all hold either way. `test_the_WORD_is_the_
key_struck_and_only_the_POSITION_follows_the_bend` is the whole coverage, and
it uses a SMALL bend on purpose — the axis clamps anything past C7, and a
clamped voice would prove the clamp rather than the binding.

### What it borrows, and what it costs

The colour is `Theme.voiceColour` — the shared octave/orange rule, read off the
live items in `test_the_colour_answers_the_SHARED_voice_rule` — so the word and
the light under it are visibly one voice. Every entry in that table is a light
hue on a near-black panel, which is the one thing a colour rule borrowed for
TEXT has to be checked for. The axis is bound off `Voices`, like the other two.
The arrival fade is the underlay's own `Theme.easeExternal`: one event, one
arrival, and a name that snapped in while its light faded up would read as two
things happening.

Idle is free on the underlay's own terms — `Voices.count === 0` empties the
`Repeater` outright, because an invisible delegate still re-binds at up to
sixty a second. While playing it is ≤12 `Text` items, and `text` is bound to a
role that cannot move without the row's identity changing (`note` IS the
identity, with `channel`), so no glyph is ever re-shaped by a bend — only `x`
and `color` re-evaluate on the tick.

### `Theme.noteName`, and the copy it absorbed

`SeqPage.qml` had grown a local note table for the looper's onset list. Two
copies is how the same key comes to read one thing on one part of the panel and
another — far more likely the octave one out — elsewhere, so the table moved to
`Theme.noteName` and the seq page now asks for it. Middle C is C4, which is the
convention the whole project already uses: the axis is C1 (24) to C7 (96) and
`VoiceLane.qml` labels its ticks off that. `test_MIDDLE_C_IS_C4_which_is_the_
convention_the_whole_panel_uses` is the guard, because an octave-out table is
the one thing that function can get wrong while every count and position test
still passes.


## Fifth addendum, 2026-09-18: the axis slides, in whole octaves

The owner: *"add the ability to shift the scale to the left or right when a
note below or above the currently visible scale is played. do the shift in
octaves, as that's what the octave shift on the keyboard does."*

The third addendum widened the axis to C1..C7 and left notes outside it
CLAMPED to the ends — *"a note at 110 pins at the right edge, visible and
wrong-looking, which is the honest state"*. It is no longer the only honest
state available: the window can come to the note instead.

`PITCH_LO`/`PITCH_HI` are now the HOME window. `Voices._shift` slides it in
whole octaves and `pitchLo`/`pitchHi` are home plus it, so the one-home rule
the second addendum established is untouched — all three drawings still bind
the same two properties and still cannot drift.

### Three rules, each settled before anything was written

**The lowest sounding note decides.** A chord can span more than six octaves
— MPE hands plus an injected bass will do it — so no shift shows everything
and something has to win. The bass anchors what is being played; anything
still above it clamps to the right-hand end exactly as it did before. The
consequence worth stating: reaching UP while a low note is held does not move
the window, because moving it would drop the note being held.

**Home when silent.** An empty voice set returns the window to C1..C7. Without
it a single stray note out of range parks the panel on the wrong six octaves
for the rest of the session with nothing to bring it back.

**Whole octaves, `ceil` of the gap over 12.** A note one semitone under the
floor moves the window a whole octave and lands well inside it, rather than
the exact gap which would put it precisely on the edge — where a few cents of
bend starts it oscillating. `SHIFT_MIN`/`SHIFT_MAX` bound the slide because
`Voice.pitch` is CONTINUOUS: note 127 with the bend range open reads 175, and
unbounded that parks the window where no key can reach.

### The colour decision, and why it cost no code

A held note must not change colour because some OTHER note moved the window.
The obvious fix — pin the hue to the absolute note — reads as a palette
change: `Theme.voiceHue` is generated, and covering MIDI 0..127 needs ~11
bands at ~20° steps where `gen_hues.py` argues that 34° is what makes
neighbouring octaves tell apart. Widening the arc instead is not available:
11 × 34° runs into the orange that means pressure.

It was not needed. The `Octave` role reads `PITCH_LO`, which stayed the HOME
constant while `pitchLo` became the moving one — so inside C1..C7 every note
keeps exactly the hue it had, and outside the end bands repeat, the same way
position already clamps. Seven entries, `test_design`'s count check, and every
deployed voice colour are untouched by the entire feature. The alternative is
recorded here rather than left to be rediscovered hopefully.

### Two hazards that would have passed everything

**`pitchLo`/`pitchHi` were `Property(..., constant=True)`.** QML reads a
constant property once. The Python would have shifted, every test on the model
would have passed, and all three drawings would have gone on using the axis
they read at load — with nothing failing anywhere.
`test_the_axis_REACHES_QML_after_a_shift` reads it off a live item.

**`VoiceLane.qml` carried three copies of a fixed origin** — `octaves: 7`,
`24 + index * 12`, and `"C" + (index + 1)` with a comment explaining its own
off-by-one. All three were correct while the axis could not move, and all
three are a ruler labelling C1 where C3 stands the moment it can. Nothing
outside that file could read a tick's text, which is how they survived: the
labels are `objectName: "octaveLabel"` now and
`test_the_ruler_FOLLOWS_the_axis` is the gate.

`_settle_axis` runs on BOTH paths of `set_voices` and BEFORE either publishes.
A bend carries a held note out of the window with the row set completely
unchanged, so checking only where rows are added and removed would leave the
axis stale through the one gesture — a long slow bend off the end — that most
obviously needs it; and settling after the rows would lay every voice out on
the old axis for a frame and then move them, a visible jump on exactly the
note that caused the shift.

## Sixth addendum, 2026-11-30: the axis is C0..C8 and does not move

The owner: *"adjust the spacing and behavior of the keypress overlay such that
all 8 octaves fit without shifting left/right."* This **reverses the fifth
addendum**. The axis is C0..C8 (MIDI 12..108): the C2..C6 keybed plus the two
octave-shifts each way its buttons reach, so every note the keybed can play is
on screen at once and nothing slides. `_shift`, `_shift_for`, `_settle_axis`,
`axisChanged` and `SHIFT_MIN/MAX` are gone; `pitchLo`/`pitchHi` are constant
again, which is safe now for the reason it was a bug then — nothing moves.

**The hue table grew to nine**, over the same 312°→108° arc, so the steps are
~25.5° rather than 34°. The fifth addendum declined this ("spending the 34°
separation to colour octaves only reachable by shifting"); with those octaves
permanently on screen they need their own colours, and position carries the
reading with the hue confirming it, as before.

**The names stagger**, because a semitone is now ~13.3px and a name ~20px.
The fourth addendum's "one line, at one height" held while a semitone was
~17.8px and a collision was a few pixels; at 13px every chromatic step is a
collision. `Voices._tiers` walks the voices by pitch and drops a name within
`LABEL_GAP` (2 semitones, ~26.7px) of the last baseline name onto a second
line — BELOW the macro bay, in the gutter above the lower tiles, the owner's
choice after a render showed a raised line over each knob's tick dash. The x
never moves; three names inside two semitones still overlap on the baseline,
because a name moved sideways would stand over a note it is not.

The lane's bars narrowed 4 → 3px for its ~5.7px semitone, and its ruler reads
nine ticks, C0..C8, off the model as before.


## Seventh addendum, 2026-12-01: the axis is all of MIDI

On the panel, on 'distortion guitar', the owner saw C-1 through C1 pile up at
the left edge. **The Haken port reports the note the ENGINE plays, after the
preset's own transposition**, not the key: this preset sounds an octave down,
and played across every octave shift it reached MIDI 1..96 (the panel's own
MIDI ring, 2026-12-01), so the sixth addendum's C0..C8, which assumed the
keybed's own notes, lost its bottom octave. No preset parameter this project
can read states that offset ahead of the notes.

Offered a wider fixed axis, a sliding one, or drawing the Play-port key
instead, the owner chose **the whole wire range, MIDI 0..127 (C-1..G9),
still fixed**. Any preset's notes now land on the axis; only a bend can carry
a pitch past an end, and that still clamps.

The cost is density. A semitone is ~10.1px on the panel and ~4.3px on the
lane, so the lane's bars narrowed 3 → 2px. The hue table grew to eleven over
the same arc (~20.4° steps), and the ruler reads C-1..C9. `LABEL_GAP` stays 2
semitones, which is now ~20.2px against a ~20px name. That is just clear,
checked in a render on the Pi.

The same day, separately, `Voice.pitch` started measuring the bend from the
strike. The same preset sends a full-down member bend ahead of each channel's
first note and never re-centres it, and read from centre that bend put every
note 48 semitones low. `core/keyboard.py` records it.

## Eighth addendum, 2026-12-01: an axis of keys, back to C0..C8

The seventh addendum's "no preset parameter this project can read states that
offset" was wrong. **Every preset stores its transposition as stream-20
`idMiddleC`, against `nnMiddleC`** — 60 on 546 of the 609, and -24, -12, +4,
+12, +17 and +24 on the rest. Measured the same day by changing preset
through the control socket while the owner played middle C and top C on five
presets stored at -24, -12, 0, +12 and +24: the Haken note was the key plus
exactly that, every key, and the play port named the key.

The owner chose **the key played** as what the drawings show. So
`state.matrix_facets` states the offset as `transpose` (absent, never 0, when
the block lacks the id), the engine hands it to `Keyboard.transpose`, and a
voice's `note` is the key, captured per voice at the strike so a preset change
under a held key does not rename it. It also fixed the play-port velocity
join, which matched the two ports by note number and so failed on every
transposed preset.

With notes as keys, only the octave buttons move them, so the axis went back
to **C0..C8**: c4197b8c reverted, ~13.3px a semitone, nine hues, 3px lane
bars.

The sound being elsewhere is stated by a badge — `-1 OCT`, `+4 ST` —
in two places: beside the preset's name (`presetTranspose`) and at the right
end of the note line while notes sound (`voiceTranspose`). Both were on trial
for one to be kept; the owner kept both — the line's end because it fades
in and out with the notes.
