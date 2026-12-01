# An eighth screensaver: the MIDI ring as a scrolling spectrogram

> **REPLACED 2026-12-01.** The owner asked for something more visually
> stimulating, built from the loaded patch and the most recent notes; three
> pieces took its place — see `docs/superpowers/specs/2026-12-01-patch-savers-design.md`.
> The piece, its model and its tests are in git history:
> `git log --diff-filter=D --name-only -- osmose/qt/qml/Osmose/SpectrogramSaver.qml`.

The owner's request, verbatim: "create a screensaver that is a horizontally
moving band of colored 3x3 squares based how a spectrogram scrolls, but based
on the midi ring buffer as the raw data. use the standard adafruit-style
rainbow() to map bytes to colors."

Three things are fixed by that sentence and are not open questions: the data
source is `osmose/wire/ring.py`'s live ring (raw bytes, not decoded MIDI), the
colour function is the literal Adafruit NeoPixel `Wheel(byte)` from the
strandtest examples, and the motion is a horizontal scroll, spectrogram-style
(new data enters at one edge, old data leaves at the other). Everything else —
exact square size, how many bytes make a column, how fast it scrolls, which
edge is which — is a judgement call this document states and justifies, per
the brief that handed this piece off.

Companion reading: `osmose/qt/qml/Osmose/Screensaver.qml` (the host, and the
file-wide "`Rectangle`, `Repeater`, transforms — nothing else" rule this piece
must also obey), `StarField.qml` (the precedent for a plain 2D piece with a
non-trivial data table), `osmose/wire/ring.py` and
`osmose/qt/models/wire.py` (the data source and its existing live-read
pattern), and `docs/TRAPS_SURFACE.md`'s QML section (the "rebuilds a texture
every frame" and "vsync cannot be defeated" traps this design is built around).

---

## 1. What "based on the ring buffer" means here, precisely

The ring (`osmose/wire/ring.py`) is the last several megabytes of **every
byte** that has crossed **both** MIDI ports in **both** directions — recorded
below the level of any decision about what the bytes mean. `Ring.since(seq)`
and `Ring.tail(n)` hand back `Event`s, each carrying `.data: bytes` — the raw
payload of one MIDI message, status byte included, exactly as it sat on the
wire.

**"Raw data" is taken literally**: every byte of every `Event.data` this piece
sees — the status byte, every data byte, and for a sysex, the whole framed
message — goes through the colour function unmodified. Nothing is decoded,
filtered by channel or kind, or treated specially for being a status byte
versus a data byte. This is deliberately the opposite of what `Wire`
(`osmose/qt/models/wire.py`) does for the INFO view's WIRE pane: that pane
exists to be *read*, so it decodes, filters (`NO BULK` by default) and labels.
This piece exists to be *looked at*, so it takes the wire exactly as it is.

**Both ports, both directions, one merged stream, in ring-arrival order.**
`Ring._walk` already interleaves inbound/outbound and both ports into one
timeline (that ordering is the whole reason the ring records both directions
at all — see its own header, "what did we send while it was busy"), so no
merge logic is needed here: `Ring.since(cursor)`'s own order **is** the byte
stream this piece consumes.

**No visual channel is spent on port or direction.** The one colour dimension
available (hue, via `Wheel`) is spent entirely on the byte value, because that
mapping is what was asked for by name. A second visual cue for port or
direction (a border, a split square, an alternating row) was considered and
rejected: it is not asked for, and it would immediately read as "half of this
means something else", which contradicts the single, clean byte→colour rule
the brief specifies. Anyone who wants port/direction has the WIRE pane, which
already answers that question in text.

---

## 2. The visual mapping: squares, columns, and the "3x3" judgement call

"3x3 squares" is the owner's shorthand for the visual character wanted — small,
discrete, LED-like blocks, the way a physical NeoPixel matrix or an old
spectrum analyser's LED bargraph looks — not necessarily a literal 3-pixel
square. Taken literally, a 3px square is at the very bottom of every element
size already on this panel (the smallest thing any existing piece draws is
chladni's 2px dot, and that is a deliberately-antialiased smudge, not a shape
meant to read as a square) and would be close to invisible from where this
appliance is actually used — standing in front of it, not with a loupe.

**Decision: 8×8px squares with a 2px gap (10px pitch).** The gap is not
incidental — it is what makes the individual squares read as *discrete
elements* (an LED matrix, a NeoPixel strip) rather than as a smear, which is
the part of "3x3" worth keeping even though the literal size is not. This is
still the smallest *discrete, gapped* element on the panel, and it directly
serves the "standard adafruit-style rainbow()" reference: Adafruit's own
demos of this exact function are photographed on physical LED strips and
matrices, which are gapped by construction.

**Decision: 8 bytes per column ("ROWS").** The brief's own steer — "a small
colored square per data sample, most likely arranged as a short vertical
column of squares per time-slice" — points at a short column rather than a
tall one, and a real spectrogram's column (one FFT frame) is much taller than
this is wide; a MIDI byte stream has no frequency axis to justify height for
its own sake. Eight is short enough to read as "a band" (wide, not square)
once multiplied by the column count below, and it is a MIDI-shaped number for
no reason beyond being one already familiar on this surface (channels,
`patch_points`' `CELL_MUTE_BIT`).

**Decision: 64 columns visible at once ("COLUMNS"), scrolling one column every
130 ms.** That is a band 640×80px — half the panel's width, a fifth of its
height, centred — wide enough to read as a band and short enough that it does
not compete with the aurora or the arpeggio's keyboard for "the piece that
fills the screen". A full band refreshes in 64 × 130 ms ≈ 8.3 s, which is fast
enough to feel alive and slow enough that a single column is still visible for
several frames.

**Decision: total on-screen item count is `(COLUMNS + 1) × ROWS = 520`
`Rectangle`s** — one extra hidden column for the conveyor-belt technique (§4)
— **kept at or under chladni's 690**, the largest count already measured safe
on the real Pi (`docs/TRAPS_SURFACE.md`'s vsync/item-count entry;
`test_EVERY_piece_DRAWS_and_KEEPS_MOVING`'s docstring cites chladni's own
1.80 ms render mean against a 16 ms budget at that count). 520 is 75% of that,
with the individual per-item work being *strictly cheaper* than chladni's
(one array lookup and one arithmetic colour function, versus two `sin`/`cos`
evaluations per dot) — see §5.

**Direction: new data enters the RIGHT edge, the band scrolls LEFT, old data
exits the LEFT edge.** This is the one place there is no objectively correct
answer (a strip-chart/oscilloscope convention scrolls this way; some waterfall
displays scroll new-data-at-top, downward, which has no horizontal analogue
here). The decision is made on the "now is on the right, history recedes to
the left" reading — the same convention a stock ticker or a heart monitor
uses — and is stated here as a call rather than left implicit.

**Byte→colour is the Adafruit `Wheel(WheelPos)` function, translated
verbatim** into a QML/JS function on the piece itself (not a `Theme` helper —
this mapping belongs to this piece and to nothing else, the same reasoning
that keeps the aurora's `curtain()`/`redward()` local to `AuroraField`):

```js
function wheel(pos) {
    pos = 255 - pos
    var r, g, b
    if (pos < 85) {
        r = 255 - pos * 3; g = 0; b = pos * 3
    } else if (pos < 170) {
        pos -= 85
        r = 0; g = pos * 3; b = 255 - pos * 3
    } else {
        pos -= 170
        r = pos * 3; g = 255 - pos * 3; b = 0
    }
    return Qt.rgba(r / 255, g / 255, b / 255, 1.0)
}
```

Every branch, every constant and the `255 - pos` inversion at the top are
copied from the reference C exactly; the only change is the return type
(`Qt.rgba` with 0..1 floats instead of a packed 32-bit colour). `wheel(0)` and
`wheel(255)` both resolve to pure red (`(255,0,0)`) — the function is a closed
cycle, red→blue→green→red, which is the reference implementation's own
behaviour and is asserted by a test rather than re-derived.

**A "no data yet" cell is not run through `wheel()`.** Byte value 0 is a real,
legitimate wheel input (it resolves to red) and cannot double as a sentinel
for "nothing has arrived here yet" — conflating the two would draw invented
red squares for silence. Missing data is tracked as `-1` and drawn as a fixed
muted tone, `Theme.blend(Theme.chassis, Theme.well, 0.6)`: visibly not
background (so the grid structure reads even when quiet, the way an LED
matrix's OFF pixels are still faintly visible against their backing), and
nowhere near as bright as any real `wheel()` output, so a quiet stretch of
wire reads as quiet rather than as invented activity.

---

## 3. The data path: a new model, the same live-read discipline as `Wire`

Per the brief, this reuses the **pattern** `Wire` already established for
reading the ring live — `attach(ring)`, a `watching` flag gated on whether
anything is actually looking, `poll(now)` on the tick, bounded work per poll —
but it is a **separate object**, `Spectrogram` (`osmose/qt/models/
spectrogram.py`, registered under `Osmose` exactly as `Wire` is). Folding this
into `Wire` itself was considered and rejected: `Wire` already owns one
cursor and one set of filter chips serving the INFO view's WIRE pane, and a
second, unrelated consumer (a screensaver piece, gated on a completely
different visibility signal) sharing that cursor would mean the two fight
over what "the next unread record" means — opening the WIRE pane while the
spectrogram is showing would each reset the other's fill. Two small, focused
models with no shared state is the `Wire`/`Log` precedent already in this
codebase (two models, one ring each, same tick).

```python
class Spectrogram(QObject):
    """Raw MIDI-ring bytes, live, for the SPECTROGRAM screensaver piece."""

    def attach(self, ring) -> None: ...          # duck-typed, like Wire
    watching = Property(bool, ...)                 # set True/False by the piece
    def poll(self, now: float) -> None: ...         # drains ring.since() into a buffer
    @Slot(int, result="QVariantList")
    def takeBytes(self, count: int) -> list: ...    # pops up to `count` oldest bytes
    @Property(bool) def available(self) -> bool: ...  # False under --ring-mb 0
```

**`watching` is set by the piece's own `Component.onCompleted`/
`onDestruction`**, not by a pane's `visible` — a screensaver piece IS its own
lifetime signal: the host `Loader` destroys the previous piece's item and
creates the next one on every fade and on every sleep/wake, so
`onCompleted`→`watching = true` / `onDestruction`→`watching = false` already
means exactly "only pull data while the piece is on screen" with no extra
wiring. This is a tighter gate than `Wire`'s (a whole INFO-view pane's
visibility) because a screensaver piece's own existence already answers the
question.

**`poll(now)` drains `ring.since(cursor)` into a plain buffer of ints**, no
filtering, no decoding beyond `bytes → list[int]`:

```python
def poll(self, now):
    if self._ring is None or not self._watching:
        return
    fresh = self._ring.since(self._cursor, scan=SCAN)
    self._cursor = self._ring.cursor
    for event in fresh:
        self._buffer.extend(event.data)
    overflow = len(self._buffer) - MAX_BUFFER
    if overflow > 0:
        del self._buffer[:overflow]
```

**On `watching` turning on, the buffer is seeded from `ring.tail()`** — the
same "jump to recent, do not replay the whole ring" idiom `Wire._refill()`
uses on unpausing — so the band opens already showing real recent traffic
instead of 8+ seconds of "quiet" placeholder while it fills from cold.

**`MAX_BUFFER = 768` bytes, and the steady-state lag this produces is stated
rather than hidden.** The band consumes 8 bytes every 130 ms ≈ 61.5 B/s. The
ring's own header measures idle traffic at "~650 messages / 10 s", which at
even the cheapest 3-byte messages is ~195 B/s — **already above the display's
consumption rate**, meaning the buffer runs at its cap essentially all the
time the wire is not silent, and the band is always showing traffic from
roughly `768 / 61.5 ≈ 12.5` seconds ago. This is fine and is stated rather
than engineered away: this is a decorative screensaver with a 120-second
dwell, not a diagnostic tool (that is what the WIRE pane and `osmosectl wire
tail` are for), and a bounded, known lag is preferable to either unbounded
buffer growth or a variable scroll rate tied to instantaneous wire load (which
was considered — faster scroll when busier — and rejected as a second moving
variable that makes the piece harder to reason about for a small aesthetic
gain).

**A byte that never gets displayed is a byte the buffer dropped for being
older than `MAX_BUFFER`, and this is silent by design**, matching `Wire`'s own
`tail()`/`since()` bound (`Ring.since`'s own `scan` parameter) — the forensic
record is the ring itself and the dump-on-alarm path; this model is a live,
lossy, decorative reader of it, exactly as `Wire` already is.

---

## 4. The scroll, without `Canvas`: a fixed conveyor belt

`Screensaver.qml`'s own header bans `Canvas` outright ("the software
rasteriser — the one thing this project has banned from the start") along
with `QtQuick.Particles` (not installed on the Pi) and `ShaderEffect` (no
single source works on both Qt 5 and Qt 6). So the classic "blit one column
and shift" spectrogram implementation — the thing `docs/TRAPS_SURFACE.md`'s
own trap list gestures at — is unavailable here on principle, not merely on
convenience, and the whole piece has to be `Rectangle`, `Repeater` and
transforms, like everything else in this file.

**The technique: a fixed set of `(COLUMNS + 1) × ROWS` `Rectangle`s, addressed
by one flat `Repeater` (chladni's own pattern — `model: cols * rows`,
`col`/`row` derived from the flat `index`) whose `model` count never changes
across the piece's life**, so no delegate is ever created or destroyed after
the piece loads. Position is fixed (`x: col * pitch`, `y: row * pitch`);
colour is a binding into a `property var columns` (an array of `COLUMNS + 1`
row-arrays), and **only that one property is ever reassigned** — matching the
arpeggio piece's own established idiom (`arp.trail = next.slice(...)`,
followed by "only the ones that CHANGE are touched", meaning Qt suppresses
repaint for a colour binding whose recomputed value happens to match its
previous one, not that the bindings are skipped).

An **extra, always-hidden column** (`COLUMNS + 1` rather than `COLUMNS`) sits
just past the clipped band's right edge. Motion is one `SequentialAnimation`,
looped:

1. `strip.x` animates linearly from `0` to `-pitch` over 130 ms. This slides
   every square left by one pitch — the hidden column becomes the new
   rightmost visible column, and the old leftmost column slides fully off
   the clipped left edge.
2. A `ScriptAction` then: pulls the next `ROWS` bytes via
   `Spectrogram.takeBytes(rows)` (padding any shortfall with `-1`, meaning
   "the wire had nothing to say in the time this column represents");
   drops the oldest row-array from `columns` and appends the new one at the
   end; resets `strip.x = 0`.

Because slot *i*'s screen position never moves and its bound colour reads
`columns[i]`, step 2's array shift (`columns[i] := old columns[i+1]`) put
exactly the same values at exactly the position the animation had just
finished sliding them to — the reset is invisible. This is the standard
"ring-buffer conveyor" technique behind endless-scroller backgrounds,
adapted here to have zero dependency on `Canvas` or any texture.

**Cost.** Every `columns` reassignment (once per 130 ms) makes all 520
colour bindings re-evaluate — an array index plus one call to `wheel()` or a
constant lookup, no trigonometry — which is cheaper per item than chladni's
own per-dot `sin`/`cos` pair at a comparable count (690) and a similar rate
(chladni: 120 ms / 8.3 Hz; this piece: 130 ms / 7.7 Hz). No item is ever
created or destroyed after `Component.onCompleted`, so there is no
allocation churn to go with the repaint — the trap this design is built to
avoid is a `Repeater.model` reassigned to a *different array object* every
step (which forces Qt to tear down and rebuild every delegate, since a plain
JS-array model has no incremental change notification); that trap is
sidestepped by keeping every `Repeater.model` a plain, never-changing
**integer**, and letting only leaf-level `color` bindings read the array that
changes.

---

## 5. Silence, and joining the cycle

`Screensaver.qml`'s `silent(i)` already skips `molecule`/`chain` when
`Matrix.points` is empty, on the stated principle that "a whole dwell of
deliberate nothing on a panel whose whole job is to keep pixels moving is
indistinguishable from a hang." The analogous, genuinely-permanent nothing
here is **`--ring-mb 0`** — the ring itself does not exist, so no byte will
ever arrive, which is structurally identical to an empty patch and unlike it
in no respect that matters. A **momentarily quiet wire** (ring present, no
recent traffic) is deliberately **not** treated as silence: the band still
scrolls, still shows real recent bytes at its trailing edge and honest
"no data" squares elsewhere, and genuine motion — which is exactly the
distinction `Wire.notice` already draws between "the ring is off" and
"nothing has crossed the wire yet". `silent()` therefore grows one more
branch, keyed on `Spectrogram.available` rather than on `Matrix.points`.

The pool-size arithmetic `Screensaver.qml`'s `candidates()` states in its own
comments is re-checked rather than assumed, following the precedent already
set when the chain became the second silenceable piece: eight pieces total,
up to three silenceable at once (an empty patch AND no ring, the worst case),
leaves a floor of five candidates — still comfortably above the three-deep
history memory, so the random draw can never starve.

`DeviceMenu.qml`'s screensaver row explains *why* a button is disabled in one
caption shared by whichever pieces are currently silent — previously written
for exactly one pair (molecule/chain, one shared cause). A third piece
silenced by an *unrelated* cause (no ring, not no patch) means one sentence
can no longer speak for all three without being wrong about two of them the
rest of the time, so the caption becomes a short list, composed from whichever
causes are actually live at the moment (see the QML changes for the exact
text).

---

## 6. What was deliberately not built

- **No per-column time labels or a legend.** Every other screensaver piece is
  unlabelled by the same rule ("a screensaver that captions itself is a
  screensaver you read instead of ignore" — `Screensaver.qml`'s own `names`
  comment) and this piece follows it.
- **No variable scroll rate tied to wire load.** Discussed in §3; a fixed
  rate keeps the piece's one moving part (the conveyor) simple to reason
  about and to test.
- **No per-port or per-direction colour/shape coding.** Discussed in §1 —
  the byte-value colour mapping is the one thing asked for by name, and nothing
  else has a visual channel left to use without diluting it.
- **No attempt to make the band "musical"** (e.g. weighting toward channel-1
  bytes, or excluding the Haken bulk carrier the way `Wire`'s `NO BULK`
  filter does). The brief says raw ring data, unfiltered; a spectrogram that
  quietly filtered its own input would not be showing the ring.

---

## 7. AMENDED, later the same day (2026-08-09)

Two follow-up requests changed the geometry stated above; the reasoning in
§1–§6 stays true for what it decided AT THE TIME (why 8x8, why `Rectangle`s
not `Canvas`, why `takeBytes`) and is not rewritten — only the specifics
that changed are restated here, with a pointer to where the full account
now lives.

**Full screen** ("make the midi-matrix be the full width and height of the
screen - if that means bigger cells do it, if that needs 8px do it"):
`rows`/`columns` stayed put and the per-cell PITCH grew instead, covering
the panel's own 1280x400 exactly. `RELEASES.md`'s 2026-08-09 "An eighth
screensaver: the spectrogram" section has the arithmetic.

**Message-aligned, not a flat byte stream** ("lay it out in 3s since
that's the most common midi command size. 9 rows. pad 2 and 1 char
messages."): `ROWS` is no longer a flat byte count — `rows = messageRows
(3) x columnMessages (3) = 9`. `Spectrogram.takeBytes()` (§4's own
interface, quoted above) is GONE; `Spectrogram.takeMessages()` replaces it,
returning MESSAGES (each its own list of raw bytes, boundary kept) rather
than a flattened stream — the model's own header explains why the padding/
truncation this enables is the PIECE's decision, not the model's.
`RELEASES.md`'s 2026-08-09 "An eighth screensaver: the spectrogram"
section has the full account, including the
one real design call it required: a message longer than 3 bytes (only a
framed sysex, on this wire) is TRUNCATED to its first 3 bytes for display,
a stated simplification rather than a silent one.

**A new palette, later still** ("create a different palette for the midi
bytes that's more representative, and maybe have the 0's be black. the
color wheel doesn't really convey it well."): the Adafruit `Wheel(byte)`
function §2 described above is GONE. `midiColour(byte)` replaces it,
routing on MIDI's own bit-7 split — a DATA byte (bit 7 clear) is grayscale,
brightness linear in value (0 is black by construction); a STATUS byte
(bit 7 set) is one of eight fixed hues by the upper nibble (message TYPE
— Note Off/On, Poly Pressure, CC, Program Change, Channel Pressure, Pitch
Bend, System). This follows this project's own established `Theme.qml`
discipline (hue carries identity, other channels carry state) and its own
dataviz skill's core rule ("sequential = one hue, light -> dark; never a
rainbow for magnitude") rather than either being invented fresh — plain
HSL, not `gen_hues.py`'s OKLCH, since a decorative screensaver did not
need the OKLab matrices to earn the same discipline. `RELEASES.md`'s
2026-08-09 "An eighth screensaver: the spectrogram" section has the full
reasoning and the eight hue assignments; `SpectrogramSaver.qml`'s own
`midiColour()`/`dataColour()`/`statusColour()` comment carries the same
account in place.
