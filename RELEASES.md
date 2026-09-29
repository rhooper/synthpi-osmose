# RELEASES

What shipped, and when. Newest first, one section per tag, with the detail
that used to live in `CLAUDE.md` § Status. **`git describe` is the version of
record** — there is no version file, `scripts/version.py bump
patch|minor|major` is what tags, and everything between tags reports as
`1.0.0+7.g1a2b3c4`. Dates are the tagged commit's own author date.

`TODO.md` says where things stand and what is left; `docs/` holds the
reasoning; `CLAUDE.md` holds the traps. This file holds only what has already
been built, and it does not describe open work.

---

## 2026-09-29 — HakenMidi.h leaves the distribution: obtained per install, derived by script

### What changed

`HakenMidi.h` — Haken Audio's copyrighted protocol header, no licence grant —
is no longer in the tree in any form. Until now the tree carried a generated
module of its id names and value words (`osmose/wire/matrix_names.py`, 359
lines), the enums typed out by hand in `osmose/wire/haken.py`, and its
sentences quoted in help text, scripts, tests and fifteen documents. Now
whoever installs the project obtains the 10.52 header themselves
(`INSTALL.md` § 1a: the Haken Editor download or pachde-CHEM's boneyard
copy, both pinned by sha256), `scripts/gen_haken_header.py` derives one
gitignored data file from it (`~/.osmose/haken-header.json` by default),
and `osmose/wire/haken_header.py` reads that at start. `haken.py`'s 185
enum members read `_H.value("ccStream")`-style through it; `matrix_names.py`
is thirty lines of the project's own decisions over the loader's
vocabularies; `patch_points.py`, `config_fields.py` and `matrix_view.py`
read their numbers and the header's glosses through it too. Without the
file the app, every script and pytest print the obtaining instructions and
exit 3 — one message, no traceback. The owner chose the scope (everything,
prose included) and the behaviour (refuse to start).

### What was measured

- **Two 10.52 copies, one canonical text.** The editor's copy is Windows-1252
  with CRLF; pachde-CHEM's boneyard copy is UTF-8, LF, with its two curly
  quotes lost to U+FFFD upstream. Decoded, transliterated and LF-ended they
  are the same 1,701 lines — canonical sha256 `5c97aa465dc5…` — so the pin is
  on that text and the raw hash is provenance. pachde-CHEM's `src/em/` copy
  is 10.7x and fails the pin; the protocol doc had linked it as the primary
  source.
- **The old generator lost a vocabulary.** Its matrix VALUE harvest ran
  past `s_Kinet_Poke`; `s_Conv_Poke`'s `id_c_dat3 = 7` merged into matrix
  id 7 (`idSwTogInst`) and the density check threw the real
  `octPedSw`/`octPedTog`/`octPedInst` block away. The tables are otherwise
  byte-identical to the committed module's; the fixtures that draw a value
  for id 7 changed by one value each; both tables are pinned by hash.
- **The gate.** `test_no_header_wording_is_in_the_tree` normalises every
  comment of the loaded header (1,073 phrases of 24+ characters) and
  searches every tracked file: 171 hits in 42 files the day it was written,
  zero after the sweep. No allow-list.
- **The wheel.** A `.py` cannot be kept out of a setuptools wheel; a data
  file can, and `test_packaging.py` asserts the JSON's absence rather than
  trusting `package-data`.
- **The Pi** gets the derived file by rsync — `deploy.sh` stages it before
  the transfer, checks it against the header, aborts with nothing to stage,
  and no longer carries `ref/` (183 MB, header included) to the appliance.
  `install.sh` checks the tables; `session.sh` backs off a minute on exit 3.
- **CI** fetches the boneyard copy at the pinned commit, checks its sha256,
  and derives before `pip install`; the generator is stdlib-only.
- **`ascii_vendor.py --check`** had said STALE for every current copy since
  2026-08-02: it compared `read_text()` — universal newlines — against text
  that kept the vendor's CRLF. It compares bytes now.

### What did not change

The header's identifiers and numbers are still used as protocol facts, by
name, throughout `osmose/wire/` and `osmose/core/` — and in `osmose.yaml`,
the fixture generator and the docs' line citations, which is why deriving
`haken.py`'s numbers was a choice about that one file's provenance rather
than about what the tree states. Whether the arrangement suffices for a
public release stays Haken Audio's or an IP lawyer's call (`CLAUDE.md`
§ Status; the repository is still private on the owner's word).

## 2026-08-10 — the CONFIG editor's write gate opens; a licensing correction

### The gate opens on a cited real run

`scripts/probe_config_params.py` — built 2026-08-09, never run — ran
for the first time against the real Pi and the real Osmose (firmware 10.52).
`undo --home 30:107` confirmed a recall really is an undo for these 24
stream-20 ids (the control the whole ladder depended on); `test --unconfirmed`
passed poke/verify/restore/verify; `sweep --unconfirmed` landed and restored
20 of the 24 testable ids with zero residue, correctly skipping the other
four (`idOscFilOpt1..4`, whose paired type is `OSCn`, for which the header
names no option vocabulary). `config_fields.CONFIG_WRITES_VERIFIED` flipped
to `True`; `Engine.write_config_field` checks it first, before every other
refusal, so every commit before this one had ended in a refused write. The
one honest caveat in the transcript — `read`/`sweep` printed "no ch111
heartbeat," a timing artifact of a fast run — was weighed against the far
stronger positive evidence of every poke being independently read back as
changed and then restored, which cannot happen off a dead port. Full
transcript: `docs/superpowers/specs/archive/2026-08-09-config-param-editor-design.md`
§2.1.

### Four smaller passes, all the owner's own words, in order

1. **"Englishify the values and labels for the config editor... use 3
   columns."** `matrix_view.reading()` gained an id-keyed English table
   (oscillator filter type/option names sourced from the vendor's own Max
   editor menus, richer than the header comments alone — "Resonance Decay
   Contour" for OSCj came from the editor's own menu header, not
   `HakenMidi.h`). The editor's field list went two columns wide to three.
   Then, on a follow-up ask, each oscillator's own Type/Opt/Ex triple got
   its own palette hue.
2. **"Switch back to smooth drag-scrolling on the matrix, not gesture
   based."** The 2026-08-09 horizontal gesture (below) had paged a whole
   window's worth of columns on release; it now tracks the finger
   continuously instead, draining one column via `scrollWindow` every time
   a signed pixel carry crosses one cell width — still a passive
   `PointHandler`, never a competing `DragHandler`.
3. **"Copy the bar height feature from the keyboard visualizer to the
   background bars, and make the glow narrower in both."** `VoiceUnderlay`'s
   columns had always spanned full height by a deliberate earlier choice
   ("pressure is brightness here"); ported the lane's strike-or-pressure
   height formula in, bottom-anchored, and narrowed both glows. Re-measured
   with `measure_underlay_contrast.py`: the EQ page's worst-case caption
   contrast improved (4.81:1, was 4.76:1) because the narrower spread no
   longer reaches those pixels at all — the peak lift elsewhere is
   unchanged.
4. **"Add context help to the config editor."** One `HelpChip` beside BACK,
   aiming at the field list's page topic or the open field's own topic. The
   return path needed no new code — CONFIG was already one of the three
   values `_help_origin` generalises over — but CONFIG turned out to be the
   one genuine asymmetry: unlike FORMULAS, a help detour does not resume
   CONFIG mid-edit, because the band's own `onVisibleChanged` reset (predating
   this chip) already clears the open field the instant the band is hidden
   for the help view.

Full suite 2980 passed, 11 skipped; ruff clean.

### `HakenMidi.h`'s license was misstated in this codebase, and now isn't

Every comment claiming the header itself was "MIT, via pachde-CHEM"
(`matrix_names.py`, its own generator, `haken.py`, the protocol doc) was
wrong. The header carries a bare copyright notice — "Haken Audio Midi
Protocol by Lippold Haken, (C) Copyright 1999-2026" — with no license grant
anywhere in it. pachde-CHEM (Paul Dempsey's VCV Rack plugin, MIT-licensed)
*bundles* a copy, and its own README is careful to credit Haken's copyright
on the protocol document separately from its own MIT grant — bundling a
file is not the same as relicensing it. Checked directly against Haken
Audio's own developer forum (community.polyexpression.com, "Eagan Matrix
Dev"): the community has already asked Haken Audio to formalise a
permissive license on this exact file, specifically so third-party tools
could publish against it, and it was unresolved as of the most recent
visible activity — a newer protocol header has since been shared in that
same private forum under an explicit instruction to keep it there until
Haken Audio publishes it.

This matters specifically because this project is built to be
reverse-engineering documentation first and an app second, with an eventual
public/open-source release as the explicit goal. `docs/OSMOSE_MIDI_
PROTOCOL.md` § Licensing of `HakenMidi.h` carries the full account and
sources. **Get Haken Audio's explicit permission or an actual IP lawyer's
opinion before that release — nothing written here is either.**

---

## 2026-08-09 — a very long day: touch sensitivity, the matrix window's own polish, two new editors, an eighth screensaver

### The touch-sensitivity pass

The owner: *"touch points seem hard to activate... buttons & tabs, X
buttons."* The matrix grid's own patch-point cells were confirmed fine (by
the owner, and by a dedicated finger-minimum sweep); investigation narrowed
to three leads, all three pursued:

- **Undersized targets, all in the MODULES prototype.** The 20×20px module
  close button — the smallest tappable target found anywhere in this
  codebase — grew to 28×28; several drilled-picker rows and the picker's own
  swatches (originally ~19×24px, `Matrix.palette`'s fixed 12-column pitch
  inside a 264px drilled width) grew to the 28px floor. **A first fix
  widened the box itself — wrong, and caught by a crashing test**: widening
  the track changes the rack's own column count, which round-robins every
  module to a (possibly different) column, and QML's `Repeater` answers a
  changed backing array by destroying and recreating delegates —
  `RuntimeError: ... already deleted` on the very box under test. The real
  fix touches nothing outside the box: the picker's own column count derives
  from its own live width, and its `Row` became a `Grid` so a palette row
  wraps onto as many lines as the 28px floor needs, inside an already-
  scrolling picker panel.
- **Every modal/overlay audited for correct `enabled: false` gating** — all
  checked out. One thing worth keeping: the screensaver's dim/full states
  gate a different way entirely (an app-level event filter swallowing the
  gesture before Qt Quick hit-testing runs), which a future audit grepping
  for the ordinary modal flags alone would miss.
- **Qt's ~10px drag-cancel tolerance — investigated, deliberately left
  alone.** A global override is technically possible on the installed Qt,
  but no per-instance override exists on this Qt version, it would lengthen
  an already-documented "visible pause on glass" on every knob/well/scale
  selector, and it would not have fixed the actual problem anyway — a
  20×20px hit box is an area problem, not a tolerance one.

### The grid learns a horizontal gesture

TODO.md's own "need considering" note from 2026-08-04: a completed sideways
drag/flick on the matrix grid now pages the window along by whole columns,
calling a `scrollWindow` method that had existed for exactly this purpose
and had never once been wired up. Built as a passive `PointHandler`, never a
`DragHandler` — a fourth drag-recognizer competing for the same rectangle as
the grid's vertical `Flickable` and every cell's `TapHandler` would have no
guaranteed resolution once a gesture isn't purely horizontal, and this
project already refuses a second `DragHandler` anywhere outside the one
component that does rotated-panel arithmetic. (Refined later the same day,
per the owner, into smooth continuous drag-scroll rather than a per-flick
page — see the four smaller passes, above.)

### The 3D savers gain formula weight, an edited mark, and denser segments

By request: *"include formula and other newly available matrix data in the
chain 3d screensaver's layout, colorization, and connections... now that
we're 3d, can we use curved pipes instead of two-segmented?"* — broadened
the same day to cover MOLECULE too. Every change lands once, in
`MoleculeSaver.qml`, since `ChainSaver.qml` is a real QML subclass:

- **A formula bond draws wider** (1.35×) — adopting half of the matrix-v3
  modular rework's settled cable rule (formula cables draw thicker). The
  rule's other half — colour a formula cable by the formula letter's own
  44-entry ramp — was deliberately **not** adopted here: this piece's own
  pre-existing reasoning already holds that forty-four near-identical hues
  say nothing on a 2-3px line read across a room, a fact about this piece's
  viewing distance and element count that a newer rule scoped to 30px ports
  read up close doesn't override.
- **An edited bond wears the edited colour as a full override**, not a
  blend, mirroring the grid's own distinct-ring-not-tint vocabulary for an
  unconfirmed write.
- **"Curved pipes instead of two-segmented" became denser polyline
  segments, not a bespoke mesh — a considered rejection.** One `Model` per
  cable would reintroduce the exact per-`Model` cost ceiling the 2026-08-05
  Quick3D port existed to escape; one combined hand-rolled mesh would avoid
  that but needs curve maths moved across the Python/QML boundary every
  frame step — buildable, unmeasured, disproportionate to the ask, and
  flagged in the design doc as a real fork for the owner rather than built
  here. What shipped: roughly doubled segment counts on the same
  instanced-primitive architecture. Measured on the Mac's Metal backend: a
  ~4× jump in bond instance count cost only ~20% more CPU, not 4× — evidence
  that instance count is cheap on a real RHI backend where `Model` count is
  not. Not a Pi number; re-measurement there is named as the next step.

Module-level clustering (colouring by each of the 17 named destination
modules, finer than the existing 5-section colouring) was considered and
explicitly declined as its own follow-on, needing its own visual-tuning pass
rather than riding this one. Every pre-existing screensaver test — across
all seven pieces, not only these two — passed unmodified.

### An eighth screensaver: the spectrogram

By request: *"create a screensaver that is a horizontally moving band of
colored 3x3 squares based how a spectrogram scrolls, but based on the midi
ring buffer as the raw data."* `SpectrogramSaver.qml` renders every raw byte
crossing either MIDI port, in either direction, as one small square — the
opposite choice from the WIRE pane, which exists to be read; this exists to
be looked at. New data enters at the right and the band scrolls left (a
stock-ticker convention, stated as a judgement call rather than left
implicit). A dedicated `Spectrogram` model (not a reuse of `Wire`) keeps its
own cursor and its own bounded buffer, seeded from the ring's own tail on
first appearing so the band opens with real recent history.

**No `Canvas`, per this file's own file-wide ban — so the scroll is a fixed
conveyor belt of `Rectangle`s whose model count never changes, comfortably
under the item-count ceiling this project's other screensavers already
proved safe.** A first draft used a `SequentialAnimation` whose middle step
called back into the item's own recycle logic, and it was wrong: the
screensaver's `Loader` can tear the piece down mid-flight (every fade, every
piece change, every sleep/wake), and the pending script then evaluated
against a half-destroyed context — invisible running the piece alone,
reproducible only running the whole screensaver suite back-to-back. The fix:
a self-looping `NumberAnimation` purely for the visual slide (Qt's own
engine resets it, no JS involved) and a separate `Timer` at the same
interval purely for the data shift — the same shape two other pieces'
existing timers already use safely under this teardown regime. A dedicated
regression test, named for the bug, pins it.

Silenced only when the ring itself is off (`--ring-mb 0`), never by a merely
quiet one — a quiet wire still scrolls, still shows honest "no data yet"
squares, matching the WIRE pane's own distinction between "off" and
"nothing has crossed yet."

**Filled the whole panel, later the same day**, per the owner ("if that
means bigger cells do it, if that needs 8px do it"): the per-cell pitch grew
to cover the full 1280×400 panel rather than a corner of it; the item count
(and the safety margin under it) stayed the same, only the pixels per cell
grew. **"Include clock ticks" needed no code change, only a proof** — traced
end to end, the ring already recorded every outbound byte with no kind
filter, and the app's own clock master sends through the identical path
every other outbound message takes; a permanent regression test pins that
nothing added later can silently start filtering realtime bytes.

**Message-aligned, later still**, per the owner ("lay it out in 3s since
that's the most common midi command size. 9 rows. pad 2 and 1 char
messages."): rows became `messageRows × columnMessages` (one message's own
height times whole messages per column) rather than a flat byte count, so a
column shows three whole messages instead of eight undifferentiated bytes;
padding a short message or truncating an over-length one (only a framed
sysex ever is, on this wire) became the screensaver's own concern, not the
model's.

**Repalletted, later still**, per the owner ("create a different palette
for the midi bytes that's more representative, and maybe have the 0's be
black. the color wheel doesn't really convey it well."): the Adafruit
rainbow wheel is gone. `midiColour` now routes on MIDI's own bit-7 split —
data bytes (0-127, a magnitude: velocity, a CC value, a pitch-bend half)
draw grayscale, brightness linear in value, so zero is pure black by
construction rather than a special case; status bytes (128-255, an
identity: which of eight message types) draw as one of eight fixed,
evenly-spaced hues at flat saturation/lightness, with the channel never
affecting the colour. This follows two conventions already established in
this codebase rather than inventing new ones — `Theme.qml`'s own "hue
carries identity, other channels carry state" system, and the `dataviz`
skill's named anti-pattern, "sequential = one hue, light to dark; never a
rainbow for magnitude." Plain HSL throughout rather than the project's own
OKLCH machinery — accepted, because the job is telling eight types apart,
not guaranteeing equal apparent salience between them.

Design: `docs/superpowers/specs/archive/2026-08-09-spectrogram-screensaver-design.md`.
Full suite 2865 passed, 6 skipped, at the end of this thread of changes.

### FORMULAS goes two columns, sheds two footer lines, and gets a real value editor

**Two columns**, on the owner's own observation ("it looks like we could fit
2 columns of formula parameters") — true by measurement: the detail area
was using its full ~866px width for one label and one value per row, well
under half of what a 40px row needs. Consecutive-index pairing (a `Grid` and
a first-half/second-half split were both considered and rejected) roughly
halves visible row count on every page and, as a free side effect, pairs
each AXES axis's own macro with its own multiplier, since the field order
was already grouped that way.

**The page tabs lost their step arrows and "N / 3" counter**, the owner's
own edit — SHAPE/AXES/MACROS are reached by tapping the tab directly now,
matching the matrix window's own direct-landing nav band.

**A gated-out MACROS row was throwing live on the Pi, caught from the actual
log.** A formula that doesn't drive `w_scale_macro`/`blend_macro` leaves
those fields entirely absent from the model, and two of the paired row's own
bindings dereferenced the (then-null) entry with no null check — invisible
until real hardware happened to browse a formula that actually gates one of
the two out. Fixed with the same null-check pattern a neighbouring binding
already used; reproduced exactly (same line numbers, same error, same
frequency) by temporarily reverting the fix.

**The footer lost two of its three lines**, the owner's own call ("...to
which are unnecessary and take up valuable vertical space"): the in-use
warning's own explanatory line and both the write-status and recall-note
lines are gone from the screen entirely. The underlying model
(`Matrix.formulaWriteNote` and friends) is unchanged — only this page's
display of it went, the same precedent the DSP load bar's own display-only
removal set in 2026-08-06 (below). Caught one binding-loop lesson building
the fix: a `Text`'s height bound to its own `implicitHeight` loops the
moment `elide` is also set, since eliding depends on the box's height and
the box's height was just made to depend on the eliding — fixed with a
plain fixed-height wrapper instead.

**The value editor itself was redesigned and built the same day** — inline
unfold became a full-panel takeover (`FormulasView.editingKey`, the grid
picker's own "one occupant, the whole rectangle" idiom, never a modal), with
one `‹ BACK` way out. The five macro fields (`x_macro`/`y_macro`/`z_macro`/
`w_scale_macro`/`blend_macro`) get a dedicated NONE / KNOB 1-6 / INTERNAL
7-90 picker, replacing a ±1/±10 walk through 90 addresses with no shortcut —
**macros 46 and 88 are not offered at all**, because their own CC pair MSB
is literally CC 117, the DSP ping this project refuses to echo everywhere
else. `w_height`, the one genuinely continuous field, gets the stock
`KnobDial` instead of a stepper. Raw protocol codes get englishified names
wherever `HakenMidi.h` itself actually glosses the value — checked directly
against the header, not assumed — with one honest limit stated plainly:
`idBlend`'s nine values get no individual gloss in the header at all; two
(`psMacro`/`psForm`) get a sourced meaning from this project's own gating
logic, and the other seven stay coded rather than inventing names, the same
principle an earlier invented log taper (`eq_freq`) already cost this
project once. The englishified table lives beside `patch_points.py`'s other
hand-transcribed glosses rather than in the generated `matrix_names.py`,
which drops exactly this kind of header commentary by design.

Full suite reached 2909 passed, 11 skipped by the end of this thread
(6 the usual Mac-only 3D pixel checks, 5 the Seq page skip below); ruff
clean throughout.

### The matrix window's × becomes context-sensitive

A real bug, the owner's own words: *"when we are showing the value picker
for a matrix cell, the X closes out the matrix, but when we reopen the
matrix, it will resume on that picker. we should remove cancel and make the
X return to the matrix."* The × had been unconditional by design ("always
the same tap") and never touched any of the grid's five overlay flags
(picker/help/arm/stash/formula-detail) on close, so closing mid-picker left
it picking, and reopening resumed right there. × now steps back one overlay
at a time instead: with an overlay up it cancels only that, landing on
plain GRID with the window still open; only from plain GRID does it close
the window. The picker's own CANCEL button is gone entirely — × is the one
way out now, whatever is up. The header badge's own tap (FAULT/SCAN/
REMOTE/READING → SYSTEM) stays a different shape on purpose: it always
leaves, so it clears every overlay unconditionally rather than stepping
back through them.

### The Seq tab is commented out

The owner: *"remove the sequencer tab (comment out)."* `osmose.yaml`'s
`pages:` list is the tab strip's single source of truth, so commenting out
one entry is the whole of the fix. Nothing about the looper itself changed
— the backend, the engine's player pool, and the control socket's own `seq`
verbs are all untouched, simply unreachable from the UI while the entry
stays commented, deliberately reversible.

### The full formula scan is built

Moving toward the owner's own stated goal — *"we should probably implement
the full matrix/formula/etc scan, so we can figure out a design that lets
us visualize matrix-to-macro mappings... get closer to an editor that gives
an intuitive feel for how the edits will affect the sound"* — this is the
data layer that visualisation would need; the visualisation itself is not
built here. A falsification probe ran first: the working assumption that
"axes X/Y/Z macro are always none" turned out to be false on the very first
preset checked against real hardware, matching a hand-decoded capture this
project already had on file — whatever "always none" was observing, it
wasn't a fact about the real library.

`scan_formulas.py` is a deliberately separate, incremental script — not a
mode on the falsification probe, which persists nothing — that walks every
placed preset and reads every formula it references that the database
doesn't already hold an answer for, keeping every answer in a new nullable
JSON column on `Preset`. A dedicated `Source.FORMULA_READ` states honestly
that reading a formula says nothing about a preset's name, author, tags or
macro labels, so it can't reuse an existing source that implies otherwise.
Two real Alembic/SQLite batch-mode limitations surfaced only by actually
running the downgrade chain: a batch rebuild that drops one column while two
raw-SQL generated columns stay in place double-declares one of them, and
batch mode's own automatic index preservation tried to recreate an index
against a column the same batch had just dropped — both fixed by handling
the generated columns and the indexes explicitly rather than trusting batch
mode's defaults. **The run has not been made against the real 609-preset
library yet** — a deliberate, separate, outward-facing step given its
~2.5-hour estimated wall-clock cost and disruption, not an oversight.

### CONFIG loses its formula block, names its values, and becomes an editor

**The formula block is gone from CONFIG entirely**, the owner's own words:
*"the config page should have everything that is reachable via grid/
formulas removed."* It used to show whatever formula the `ccFormSel` cursor
last happened to answer, unattributed to any cell and undecoded — a
strictly worse duplicate of what the grid's own point band and the
standalone FORMULAS editor already show properly. Removing an entire
content group is also what first made a real capture's own column-packing
genuinely leave a trailing column empty — a case the band's own visibility
guard had anticipated but no test had exercised until this change made it
real.

**CONFIG names its values now**, the owner's own words: *"it seems like we
could at least show the names for values for parameters in config. eg
showing the oscilator filter type name, or what banks are set to, etc."* A
stale docstring had left every enum as a bare digit, reasoning that decoding
would mean a second hand-maintained vocabulary — but that vocabulary already
existed, generated from the header for the formula/matrix editor. Config
now decodes 13 of its 72 ids this way. **Three id families stay honest
digits on purpose** — bank assignment and two families whose meaning depends
on a neighbouring id's own value — because no flat value-to-name table can
express that without lying about at least one case, the same principle an
earlier invented unit already cost this project once.

**Columns widened, and the oscillator filter group reordered**, the owner's
own words: *"you have room to widen the config screen columns"* / *"consider
order the 3 filter parameters in groups by oscillator."* Column width had
been dividing by the packer's fixed group count rather than how many groups
would actually draw, leaving real captures with a dead margin and truncated
labels; dividing by the actually-used count instead fixed both. The
Type/Opt/Ex ids were reordered from "all five types, then all five options,
then all five extremes" to one oscillator's three ids together, matching
how the header already implies they should be read (an option's meaning
depends on the type beside it).

**Then the editor itself.** The owner: *"begin work on a config parameter
editor for oscillators and filter assignment as well as rows shapes and
time."* 24 of CONFIG's 72 stream-20 ids (Oscillators & Filters, Rows/
Shapes/Time) become editable, built in a strict two-part order because a
value being readable in a dump says nothing about whether it's safely
pokeable, and no stream-20 poke to any of these 24 ids had ever been sent
by this project: `probe_config_params.py` first (built, deliberately never
run this session, since there was no instrument to run it against), the
editor's own write path gated behind `CONFIG_WRITES_VERIFIED = False`
second, checked first of every refusal `Engine.write_config_field` makes.
Alternate-value plans draw only from the header's own vocabulary — types
the header names no options for are refused outright rather than offered to
an instrument that answers an undefined value with a reboot. The packed
band's own rows are far under any comfortable touch target, so the two
editable groups open a takeover instead — the same full-panel idiom the
FORMULAS editor already established, reusing its own chip-grid and
±1/±10-step components rather than building new ones. The gate itself
opened later the same day (above); it is source-level, never a flag, a
fixture or a render script.

Full suite reached 2980 passed, 11 skipped, by the end of this thread.

### Context-sensitive help access is built

From a published mockup's own recommendation: a "?" chip beside its noun,
opening the existing help view *aimed* at a topic — scrolled to it,
highlighted — rather than a new popover (mocked and explicitly rejected in
the same design pass). The load-bearing contract is a shared topic key
vocabulary — the help wiki's own anchor ids — carried on every help entry
and derived in exactly one place per family, so a chip and the help table
can't drift apart in silence; where they still could, dedicated drift tests
catch it (every derivable id resolves, every QML topic literal is known,
and an unrecognised id warns by name rather than failing silently). Two new
content groups were added by transcription — the macro tier rules, and the
formula fields' own header-word explanations, keeping honest gaps honest
(one field's header note plainly doesn't exist, and says so).

Three contexts share one `HelpChip` component: the point band (asking about
the selected cell's row/column), the formula field editor (beside BACK),
and the macro picker's own CC-117 explanation (a distinct "why aren't 46/88
offered" door). The one real mechanism change generalises the formula
editor's existing "return to where help was entered from" logic to a third
origin (CONFIG) — and building it surfaced two Qt behaviours worth keeping
in mind: a property-change handler can run before the bindings that read
the same data have re-evaluated, so a fresh "aim" has to recompute its own
target list rather than trust properties that haven't caught up yet; and a
freshly-laid-out scrollable list needs the same multi-frame scroll-position
latch this codebase had already learned once, on a different screen, for a
different reason.

Full suite reached 2909 passed, 11 skipped (18 of them new topic-drift
tests) by the end of this thread.

---

## 2026-08-07 — the matrix editor becomes its own window

### The matrix editor is its own top-level window

The owner's own words: *"matrix should open a new window, not go to a tab,
so we can have more space, and the new window should always be closeable
via X from any subview of the matrix editor/viewer."* A genuine second
top-level `Window`, loaded onto the same `QQmlApplicationEngine` as the main
window via a second `engine.load()` call — every singleton (the patch
model, the device model, the navigation state) is shared for free, the same
mechanism a dual-physical-panel feasibility study had proven the day before
for an unrelated reason. Since this app runs no window manager of its own
at all, a small router simply shows one window and hides the other; the two
are never both mapped. Underneath, reaching the grid is still exactly the
same `page === "points"` navigation state it always was — a computed
property, never a second stored flag — so nothing about the tab strip or
any existing test's own navigation idiom needed special-casing. A single
chrome layer floats above the entire matrix page's item tree rather than
being wired into any one of its nine internal states, which is what makes
"closeable from any subview" true without touching each one individually,
and it carries the header's own FAULT/SCAN/REMOTE/READING priority badge a
second time, reading the identical state the main header's badge does. The
one measured cost: the value picker's own top band reserves no corner for
chrome the way the grid's other modes already do, so the × oversails its
own topmost swatches by a few pixels — accepted rather than reworking a
tested pixel budget for a corner it was never asked to give up.

### MODULES: gated, then on by default, then a v3 rework begins

The 2D modular-matrix prototype (below, under 2026-08-05) stayed gated off
`main` behind `--modules`/`Ui.modulesEnabled` from the day it landed. The
owner: *"enable modules by default."* The flag's default flipped on; a
paired `--no-modules` is the fast way back to the old gated-off shape for a
session. The gate itself is unchanged in kind — code shipping ahead of a
settled layout still costs nothing a deploy has to remember to flip back —
only which way it defaults changed.

**Its content became a v3 rework the same day**, per the owner: real usage
from 2026-08-06 (*"the modular is going somewhere... prefer vertical layouts
that are 2-3U to match the typical larger patches... a rack row per row"*)
called for a real redesign rather than the first pass's `Flow`-packed graph.
Phase 1 of a planned four — built on its own worktree branch, not merged, not
reviewed — replaces the old graph with a fixed-track masonry rack
(independent columns per track, so a drilled module never moves a module in
another column), source modules that mirror the destination modules' own
compact/drilled shape, and live `Canvas` cables (not `QtQuick.Shapes` — a
`Repeater` cannot delegate a `ShapePath`, a correction found building it, not
designed in advance) between a selected source's own jacks and their
destinations. The rack's own column count derives from the page's live
width rather than a fixed number from the mockup — the mockup's own number
left too little room for an already-shipped drilled-module width, and the
first build of this literally put a close button off the edge of the panel
before that was measured. Chain, the full formula-identity precedence, and
the macro rail are named as Phases 2-4 and deliberately not built yet.

### The matrix window, decluttered

An owner-approved design pass against the new window's own chrome, nine
numbered asks. The page header shrank by a third — the category word, the
address text, and the favourite star all left it entirely (the star's
toggle still lives in the preset browser; a shortcut lost, not a
capability), and the patch name itself dropped to the same size the preset
browser already uses. RESET/HELP/VERIFY/PARK relocated off that header onto
the point band's own right edge, each losing its explanatory subtext in
favour of folding the same fact into border colour or an inline count.
ADD became a small "+" chip beside the grid's own SOURCE column caption
instead of a hero-row button — the noun the verb acts on, generally a
better home for a single-purpose control than a shared header. The pixels
freed this way landed on the grid exactly: one more row became visible,
measured against the live tree with zero slack, not merely computed. The
corner mode toggle that had turned into a four-state cycle earlier the same
day (GRID/CONFIG/FORMULAS/gated MODULES) left the corner for the page's own
nav band, as four always-visible, direct-landing items rather than a single
button cycling through them one tap at a time — costing CONFIG/FORMULAS/
MODULES real vertical budget compared to before, corrected against the
sketch's own wrong initial estimate of that cost. A coral "how far does the
patch extend beyond the window" marker and its reach whiskers were removed
outright, not relocated — stated as plainly here as the design document
states it.

The FORMULAS view had already been rebuilt the same day, before this pass,
into a vertical dual-bank chip rail with a paginated SHAPE/AXES/MACROS
detail and a persistent structure bar reading the operator's own joining
glyphs. It scaled to this pass's own width target almost by coincidence —
the rail's width and column count, and the detail area's width, both
happened to already measure out to what the sketch asked for.

### DEVICE joins SYSTEM; the reboot feature is removed

The owner: *"move Device button to a tab in INFO and rename INFO to
SYSTEM."* Partially reverses the previous day's split, which had given the
device screen no path back into the info screen at all — not by restoring a
link between two screens, but by actually merging the device screen's
content into the info screen as a third tab, deleting the old destination
and its own opening flag outright rather than keeping a second, now-
redundant path alongside the new one. "Rename INFO to SYSTEM" meant the
user-facing label only — every internal name, filename and `objectName`
kept "info," this project's own standing rule that an identifier is renamed
only where the old name would confuse a reader.

**The reboot feature is removed, later the same day**, the owner's own
words: *"remove reboot feature."* The button had done nothing since before
either of the last two days' screen moves — a dead-ended signal, an already-
documented gap this session's own device-into-system task had explicitly
chosen to carry over rather than fix, being out of scope. Asked directly,
the answer was to remove the whole chain rather than finish it: the QML
button, both of its now-retired signals, the model method, the eager
wiring, and the one piece with real engineering behind it — the engine's
own reboot method, which dumped the event ring and exited in a way the
app's own restart loop would catch, its docstring recording a real
debugging history of why a plainer exit hadn't worked reached from a Qt
slot. The exception-handling exemption that debugging history had required
stays regardless, as the general "a deliberate exit is a request, not a
fault" principle rather than a fact about this one button.

---

## 2026-08-06 — global navigation, redesigned

`docs/superpowers/specs/archive/2026-08-06-global-nav-design.md` is the design.

### MATRIX becomes a tab, then INFO absorbs PATCH and CONFIG

MATRIX (the patch grid) was promoted onto the main tab strip, right after
PRESETS, embedded full-page with the macro bay and preset panel hidden
while it's showing — the grid is the only view here that writes to the
instrument, so those 190px are worth reclaiming. Its own header carried
VERIFY/HELP/PARK/ADD/RESET, moved off the old patch-detail screen's hero
row.

**Consolidated further the same day**, the owner's own words: *"INFO will
contain the tabs from PATCH and INFO, and the extra link from the osmose
logo to the INFO tab contents can be removed."* The old patch-detail screen
retired entirely, its preset and config content folding into the info
screen as two more tabs alongside its existing diagnostics content — three
tabs total. The screen split into two independent, un-toggled destinations
(the device screen, and the info screen) rather than one screen with an
internal pane choice, each with its own opening flag. The preset panel's
own PATCH button disappeared, its destination now the info screen's own
PRESET tab.

### FORMULAS joins INFO as a fourth tab, hours later

The standalone, writable formula editor: all 44 formulas browsable with no
cell selected anywhere, selecting one opening the same read-only formula
face component the grid and the modules prototype already embed — genuinely
writable from this one door alone, every decoded field editable through the
same stream-19 poke a probe had already proven safe, refused unless a held
read's own echo already names the browsed formula. An in-use formula is
editable too, warned rather than refused (the owner's explicit call),
naming which cells use it. Notably, this had been built on a branch that
forked before both of the day's nav redesigns and had to be re-homed by
hand onto the new attachment point — the backend cherry-picked clean, since
neither redesign had touched those files, and only the screen it attached
to needed rebuilding.

**A fourth door onto the same read-only face landed close to this point
too**: holding one of the value picker's own formula swatches briefly pops
the identical read-only face over the picker, for exactly as long as the
hold lasts, without committing the swatch underneath it — a gesture built
around this Qt version's lack of a real long-press primitive, using a timer
on the handler's own "pressed" state instead.

### The wordmark's tap is removed; the DSP load bar's display goes

The owner asked for the OSMOSE wordmark's own click target removed outright
— the activity lane beside it, which already carried the identical tap
handler, is now the header's sole door into the device screen.

**The DSP-load hairline under the wordmark (shipped 2026-08-03) lost its
display, at the owner's request** — the bar itself, the model property that
fed it, and the wiring hookup, all gone. The underlying decode is
unchanged: CC 114 DSP-usage-out is part of the documented protocol surface
with an independent reader (a probe script's own differ still names it), a
fact about the wire rather than about any one surface drawn from it — the
same precedent this project would apply again in 2026-08-09, to the
formulas footer.

### CONFIG and FORMULAS leave INFO again, for the matrix editor's own toggle

Hours after joining, both left the info screen for a corner toggle on the
matrix editor itself, which grew from a two-state GRID/MODULES cycle into a
four-state one (GRID → CONFIG → FORMULAS → gated MODULES → GRID),
reachable with one tap each rather than the two-tap "leave the page, pick a
tab, leave again" round trip the info screen cost. The reasoning: CONFIG and
FORMULAS already had the shape of something the grid's own rectangle swaps
out for (like the value picker, or the module graph), where the info
screen's other two tabs — session provenance, and what this sound does —
do not read as "another state of the patch grid." The corner toggle itself
stayed one small cycling button by design, for the same width-budget reason
it always had been; what changed was only how many states it cycled
through and what content each one showed.

---

## 2026-08-05 — the looper, the control socket, and a modular-matrix prototype

### A looper: record MPE, stack multiple plays back

`docs/superpowers/specs/archive/2026-08-05-looper-sequencer-design.md`. Records a
take off the wire, strips the DSP-ping and mode-switch CCs on every channel,
and plays any number of takes back at once, remapped through one channel
pool shared between live hands and every playing take — remap at note-on,
drop on exhaustion, never steal a sounding channel, live hands always win a
contested one. Gated on the same outbound silence check every other sending
path already uses. RAM only — nothing survives a restart — with no clock
and no decoded event model yet. A verification tool replays every committed
capture with no hardware; the real recording/playback path had not yet been
run against real hardware.

### The control socket

`docs/superpowers/specs/archive/2026-08-05-control-socket-design.md`. Line-
delimited JSON on a unix socket by default (with fallback rules mirrored by
its own CLI, so a hand-chosen path can never silently diverge from what the
app actually opened), or an explicitly tokened TCP listener. A connecting
client claims the instrument at handshake — share (the default no-op),
yield (stop sending), or offline (stop drawing too) — and only one
connection may hold either of the stronger two at a time; either one lights
a persistent REMOTE badge that never expires on its own. Verbs cover the
screensavers, the outbound MIDI gate, page navigation, the log and the MIDI
ring.

**A MIDI proxy followed the same day**: subscribe/send verbs let a Mac-side
transport reach a remote app's session instead of local hardware, batching
outbound sends into one call every frame (since the ordinary per-message
send interface offers no place to batch) and turning inbound proxy events
back into ordinary polled messages. First rung only — the instrument port,
not the play port. One real gating bug surfaced immediately: the outbound-
hold gate that stops the local app from sending must never also stop a
remote sender it just opened a hold for on purpose, since it's the same
mechanism `midi.pause` already uses to claim `yield` — fixed with one
narrowly-scoped exemption on the one send path that needs it, leaving the
unconditional gate everyone else relies on untouched.

### The matrix carries a second mode, MODULES — a prototype

`docs/superpowers/specs/archive/2026-08-05-modular-matrix-editor-design.md`. A
toggle in the grid's own navigator swaps the point band for a 2D graph of
source rows into named destination modules, reading and writing through the
identical properties and calls the ordinary grid already uses — no second
notion of pending, edited or muted state. Built in 2D rather than the design
doc's own Qt Quick 3D sketch, because the offscreen platform every test in
this suite runs under draws nothing at all for Qt Quick 3D. Gated off
`main` behind a flag from the day it landed (see 2026-08-07, above, for
when that changed).

**The formula face — read-only, shared by three embeddings.** A component
showing a formula's own letter, operator, four axis rows and blend setting
is shared by the modules prototype's own drilled-in port view and the
ordinary grid's own point band; three taps (ask / open / close) reach it
from the point band, with a new selection auto-closing an open detail. What
it decodes: the operator (named, with its own expression), the blend
setting, W's own drive chain, and each axis's own multiplier — verified
against a by-hand reading of a captured dump. Left undecoded, a materially
bigger lift: the per-axis range/transfer-function detail, and two ids whose
own base meaning is still unresolved.

---

## Unreleased since v2.3.0

At the time of writing, `git describe` reads `v2.3.0-50-g065876b` — fifty
commits past the last tag, spanning 2026-08-03 evening and 2026-08-04. None
of the following is contained in any tag; `git tag --contains` is what says
so.

### The MIDI ring

The owner crashed the Osmose and asked whether it dumps any diagnostics as it
dies. **Nobody knows, and that is what this is for** — an instrument for
answering the question rather than a feature resting on an answer.

16 MB of every byte in and out of BOTH ports, in MIDI's own variable-length
encoding at ~5 bytes a message, so about 3.3 million of them: **~14 hours
idle, ~9 playing, ~5.6 with both**. It costs **0.585 µs an append** on the
Mac and is allocated once at startup, so the figure is a fact rather than an
estimate.

**Both directions in one timeline**, because the only crash mode this project
has documented is caused by what WE send and the interleaving is the
question. Sixteen self-contained chunks, each stamped in BOTH clocks —
monotonic for the deltas, wall for joining to `~/.xsession-errors` —
and eviction drops the oldest whole one, because a byte stream cut at an
arbitrary byte leaves every following record plausible and wrong. The price
is stated rather than discovered: an eviction throws away up to 6% more than
it had to.

It records at the TRANSPORT, below the `discard=True` on the keys port, so
what it holds does not depend on what anything upstream happens to decode.
It writes itself out as a **Standard MIDI File** — direction survives as
named tracks — when the recall gate expires, when the sync backstop gives up,
when the instrument's identity changes under a live connection, or on
`kill -USR1 $(pgrep -f osmose.qt.app)`. A scan writes nothing; beyond that a
cooldown, a per-session cap, five files kept, and nothing written when the
ring is empty. A dump asked for BY HAND is not rationed.

`scripts/ring.py json` turns one port into the capture shape
`tests/corpus.py` already replays, **so a crash can become a regression
test** — and it REFUSES to write JSON for more than one port rather than
pouring two into `messages`/`sent`. `--at 15:42:37.358` prints what
surrounded a moment named in the log.

**It can be read live as well as written whole** — `cursor`, `since(cursor)`,
`tail(n, port=…, channels=…)`, and `Event.text` already reads
`ch16 cc 111 = 1`. Measured on the Mac against a full ring: `tail(50)`
**0.099 ms**, `since(cursor-100)` **0.149 ms**, a filtered `tail(50)`
**0.725 ms**, the append **0.585 µs**. A sequence number per record, a
checkpoint every 256 records and filters that are a SCAN and never a decode
are what make the live view affordable; every one of them would have been a
rewrite later. **Nothing draws it yet.**

### The ports ignore NOTHING

The owner: *"don't ignore sysex! i bet we've got info in sysexes we can
use."* `backend_usb.open` now passes `ignore_types(sysex=False,
timing=False, active_sense=False)`, so sysex and realtime reach this project
for the first time in its life. `ring.IGNORED_BY_THE_PORT` is an EMPTY tuple
and stays rather than going: a reader concluding something from a quiet ring
needs to know what the recorder was listening for.

The rule that replaces the filter is one sentence — **THE RECORDER RECORDS
EVERYTHING; EACH DECODER DECIDES WHAT IT CARES ABOUT.** All four decoders
below were already right and every one of them was right by accident of what
the port happened to deliver. `wire/transport.py` holds the vocabulary once:
`CHANNEL_TYPES`, `SYSTEM_TYPES`, and `is_channel_message` which **fails
CLOSED**; `tests/test_system_messages.py` pins the pair against mido's own
spec table.

**The one that would have wedged the application is `Collector`, and it
fails as a SILENCE.** `QUIET_S` is 0.5 s and active sensing is ~0.3 s apart,
so a collector taking `_last_heard` from system traffic would never see
`quiet_for` cross the threshold — no collection would close, no dump would be
delivered, every later `request_dump` would be refused, and `Scanner` would
stop. Hence the refusal sits above `_last_heard` and not merely above `_keep`.

Two real faults fell out of making those bytes reachable, both in the file
that exists to be trusted after a crash: `Ring._walk`'s channel filter masked
`status & 0x0F`, which **invents** a channel for a system message; and
`describe` printed everything but sysex as bare hex. A sysex now goes the
whole way round — ring, `.mid`, `scripts/ring.py`, `decode()` — and
realtime cannot go into a track at all (`0xFF` starts a meta event), so it is
refused and COUNTED in the conductor track.

Costs, stated rather than discovered: clock at 24 PPQN is 48 messages a
second and spends the 16 MB in about **4.8 hours** against ~14 h idle;
active sensing is about a tenth of that.

### The standard sysex questions, both ports

`probe_standard_midi.py sysex` sends four — Identity Request, **Bulk Tuning
Dump Request**, **Tuning Dump Request** and **Sample Dump Request** — each
with its own verdict, at device id `0x7F`, panel down. **No sysex came back
to any of them**, on the Haken port and then on the play port: eight
questions, eight silences. The tuning pair is the one worth having —
`curGloToFlash` takes "the calibration and the tuning **Map**", so the
instrument demonstrably HAS a tuning table and does not discuss it in MIDI's
own standard.

**The liveness control is what makes it a result.** The `sysex` windows
caught the Haken port's `ch16 cc111` heartbeat, and a 90 s `listen`
immediately afterwards caught **8** of them while reporting no sysex, no
system common and no real-time on either port. The play run's liveness is
WEAKER IN ONE DIRECTION and the asymmetry is the useful part: the heartbeat
that proved the listener live is on the HAKEN port, and the play listener was
open and silent throughout, which is its documented resting state.

Bounded, as ever: **this firmware did not answer within the window**, never
*the device does not implement it* — those are the same bytes.

**Nothing sends a sysex here without passing an ALLOW LIST**, a deliberate
refusal of the obvious shape. A deny list cannot work: `F0 7E 7F 08 01 …` is
a *bulk tuning dump* — one byte from the *request* for one — and it
OVERWRITES the tuning table `curGloToFlash` can then make permanent. So
`refuse_unless_read_only` enumerates the four questions and refuses
everything else, in `send`. Manufacturer sysex is refused with the writes,
and Universal Real Time (`0x7F`) is refused entire.

### ...and the committed corpus answered it all along

**45,029 messages, not one sysex**, measured off disk with no hardware.
Every capture shares `ignore_types(sysex=False, timing=True,
active_sense=True)` — so the same files are REAL EVIDENCE about sysex and
silent about realtime, from the same line of the same call. This file had
been reading the corpus as silent about both.

It does not CLOSE the question, and the bound is the interesting part: nobody
has crashed the instrument with a listening port open, and no capture covers
a boot or a power-on. The honest form is *"no sysex in 45,029 messages of
recorded traffic across eight captures"*.

The general shape: *the absence of X from a corpus is a property of the
recorder* is right about realtime and wrong about sysex — so the question is
never *"was the corpus filtered?"* but **"which argument, and what did it
cover?"**

### CC 114 — the DSP load, and the hairline that draws it

`cc_txUsg_rxDis` is three unrelated things by channel and direction, and the
corpus had been carrying two of them unread. Ch16 transmitted is
**processing usage, `32*dsp# + 4%units`**; ch16 received is a utility
sensor-display MODE SWITCH, so the reading is read-only by construction and
`router.py` refuses 114 outbound on every channel beside 117. Ch1 it is the
macro `m43`/`m85`.

The trio — one message per DSP, so **the Osmose has THREE** — rides in the
preamble answering a recall WE send, and was invisible because `Dump.ch16_cc`
is keyed by CC number. **NO COLLECTION CAN HOLD IT**: a recall opens no
capture, a volunteered collection opens ON the announcement's first
`ccStream` two messages later, and the solicited captures carry no trio at
all — so a Dump-only implementation passes every corpus test and never fills
the bar. `Engine._on_message` reads the CCs as they pass.

The panel wears it as a **2px hairline under the OSMOSE wordmark**, 1px below
the letters, hung off the wordmark's BASELINE because OSMOSE has no
descenders. Fill is the busiest of the three DSPs — headroom runs out when
the busiest one does. `DspLoad` travels the identity's sticky-per-connection
road and a replug withdraws it, and **no data draws NOTHING where zero load
draws the empty track**: the two are different claims and only one of them
was measured.

### The browser's ✕ has two jobs and says which

With text in the search box it CLEARS the search — the search alone, never
the filters — and the browser stays; only an empty search lets it dismiss the
panel. Closing while searching is two deliberate taps, and a typed search no
longer costs the whole browser. The clearing face wears coral (the "what the
USER did" accent, the field's own typing border), the closing face inkDim
like every other ✕; drawing and handler both fork on one `clearing` property
so they cannot disagree. The pattern is stated in `docs/UI_DESIGN.md` §5;
`render_ui.py --search` renders both states.

### Every formula letter wears its own generated colour

The owner: *"give slightly different colors to every letter and prime and
sync that to the global palette"*. `Theme.formulaRest`/`formulaHeld`, **22
hues across a 26° arc** centred on tone's own 262, the prime bank the same
arc +0.06 L — **hue carries the LETTER, lightness carries the BANK** — and
`tone_prime` is a derived category so the family colour agrees. It holds on
the palette swatches and the grid's formula letters (the stay-ink rule is
overturned for exactly those 44 values; grid FILLS still colour by
destination column). The saver's bonds keep the FAMILY colour by stated
divergence: 44 near-identical hues on a 2px line say nothing. Letters measure
**4.60:1** worst on their own washes and **4.54:1** over the grid's section
washes.

### The value picker's band, and the help

The band is **HELP · CANCEL · MUTE** (the owner: *"put mute/unmute onto the
value picker - and move cancel over to the left of it"*, then *"add help to
the value picker"*). CANCEL is still the ONLY EXIT — HELP is a detour that
RETURNS to the picker on CLOSE (`_pick_behind_help`, consumed per session),
and MUTE chooses no value so the palette stays up through it. **Over a
still-empty cell MUTE is disabled for the picker's whole life**: the picker
is how a connection is CREATED, and `matSetMute` on a point with no
connection is a message nobody has measured.

**The help explains all three thirds of a cell** — the axes, THE VALUES (one
topic per class, coloured as the palette colours its swatches) and THE PAGES:
the three routes into the instrument (`s_Mat_Poke` configuration, bare ch16
patch points, plain ch1 CCs) and where each page's controls go. None of the
pages writes a patch point, and two of the three routes are called "matrix",
which is the confusion the section exists to prevent. Entered FROM THE PICKER
the values lead the right lane (`values_first`).

### REBOOT, and the excepthook that ate it

The REBOOT button did nothing, and our own excepthook was why.
`Engine.reboot` ended in `sys.exit(0)`, reached from a Qt slot — so the
`SystemExit` never got to the interpreter: PySide reported it through
`PyErr_Print` → `sys.excepthook` → ours, which logged it as a FAULT and
swallowed it. The only observable effect of pressing it was the flash.
`install_excepthook` exempts `SystemExit` now for the reason it already
exempted `KeyboardInterrupt`, and `reboot` no longer depends on the exception
at all: it writes the ring, then `os._exit(0)`, which `session.sh`'s
`while true` turns into a restart.

### The favourites navigator filter

MEASURED: the favourites filter does not move addresses and does not reach
the wire. The run also **refuted the mechanism** `docs/OSMOSE_BUG-filtered-
navigator-name.md` had claimed — the cursor was parked at `zapzap` and the
display read `jumpare pc_0`, so the *number* is a confirmed constant 0 and
the *name* is unexplained. The bug report is not to be sent as written.
(The draft was removed from the tree 2026-09-26; git history has it.)

---

## v2.3.0 — 2026-08-03

The long day's second half: the keyboard drawn, the glass surface, the log
ring, the matrix editor's interaction redesign, three more knob units and the
seventh screensaver. 191 commits since v2.2.0.

### The keyboard is drawn

**THE VOICE LANE**, the free band of the arp page — the first consumer of the
MPE stream the core has decoded since 2026-08-02. Every sounding note is a
bar on a fixed pitch axis: x is the CONTINUOUS pitch (note plus bend — the
whole point on an Osmose), and the empty state is the legend.

**Height is the STRIKE.** The play port is parsed now and `Keyboard.strike`
joins its real velocities (**5..127**; the Haken port is **127 fixed**) to
the Haken voices BY NOTE NUMBER inside `STRIKE_WINDOW_S`.
`Voice.velocity_known` says whether the join happened: an uncorrelated voice
falls back to PRESSURE height, never to the wire's constant. The play port is
routed to `Keyboard.strike` and **NEVER to the voice decode** — the two ports
announce the SAME keypress on channels they allocate independently, so
feeding both into one per-channel decode would draw every note twice.

**Colour is `Theme.voiceColour`** — the octave hue (seven generated bands,
cool arc) warmed toward ORANGE by pressure — and the diffusion around each
bar spreads with pressure. Slide is decoded and no longer drawn.

**The axis is C1..C7 (MIDI 24..96), the measured keybed plus an octave each
side** — the owner's widening, PAST the evidence and recorded as such: the
keybed is C2..C6 exactly, and the outer octaves exist for MIDI-injected
voices, which used to pin at the keybed's edge. It shipped as A0..C8, the
piano. The bounds live ONCE on `Voices.PITCH_LO/HI` and both drawings BIND
them; bars are 4px so chromatic neighbours stay separate at ~7.6px a
semitone.

`models/voices.py` takes up to sixty updates a second by splitting
expression-moved (`dataChanged` on NAMED roles) from note-began-or-ended (a
reset, once per key event); the `Repeater`'s model is gated on effective
visibility; nothing in the lane animates.

A fixture fact found by driving the model over the four performances:
**the captures do not end with the hands off the keyboard** — the recorder
stopped first — so a test wanting an empty end state drives `release_all`.
And **no committed capture holds both ports of one take**, so every
correlation test constructs the interleaving from real halves and says so.

### ...and it glows behind every page

`VoiceUnderlay.qml` — the same voices as a dim layer of light under whatever
page is up, only while notes are down. The KEYS lane stays the readout; this
is presence. The FIRST child of `AppShell`. Same model, same fixed axis, same
octave/orange colour rule; pressure is BRIGHTNESS (0.06..0.24 alpha) and
SPREAD (28..92px) where the lane spends height on the strike.

Idle is FREE: count 0 empties the Repeater, so no delegate exists. Browsing
gates it off because the browser's wash is opaque and covered is not free.

### The control tiles are GLASS

`Theme.glass`, alpha 0.55, so the glow shows through the squares around the
knobs. The underlay's original legibility argument was STRUCTURAL — every
control on an opaque well — and it changed by the owner's request. What
replaced the guarantee is a **measured budget**: a knob's READING still sits
in an opaque chassis hub by construction, and the tiles pass **45%** of the
glow.

RE-MEASURED under the orange rule the same day
(`scripts/measure_underlay_contrast.py`): caption **4.81:1 idle →
4.76:1** with the theoretical worst case parked under it, **+0.014 max lift**
through a tile — against the old rule's ~2:1 near-white ceiling, so the
orange RELAXED the budget. The underlay's brightness did NOT come down; the
glass alpha is the attenuator, and the two numbers are COUPLED.

`Theme.glass` is chassis-compensated, so at rest the surface renders
byte-identically (measured: zero pixels beyond rounding outside the glow),
and it is for the control tiles ONLY — glass inside a Modal composes over the
modal's panel colour and comes out wrong. `Theme.pressed()` is opaque, so
`ScaleSelect` runs it THROUGH `glass()`.

### The log ring, and FAULT

`osmose/log.py` keeps the most recent **1,000 lines** beside the stderr
handler (~300–400 KB worst case); `models/eventlog.py` drains it ON THE TICK,
because records land from off the GUI thread. The INFO view's LOG pane shows
them newest RECORD first — not newest line, since a traceback is several
lines of one record.

Faults — ERROR+, a Qt/QML warning, an uncaught exception — flash `FAULT`
beside the OSMOSE wordmark for **4 s**, and tapping the flash opens that log.
QML errors do not go through Python logging: `qtlog.install()` is what turns
a Qt message into a marked fault record, and it MUST NOT be installed by
`build_shell` or it would silently displace the test harness's own capture.
The routes cover Qt messages, `sys.excepthook` (which on this stack includes
exceptions in Python SLOTS invoked from Qt) and `threading.excepthook`; they
do not cover a swallowed `except`, `sys.unraisablehook`, or anything fatal at
the C++ level.

### The matrix editor: the cell is the control

A tap on any cell opens the value picker — the selection answers on the tap's
own frame and the opening waits out `DOUBLE_TAP_S` (0.3, the model's own
number, arbitrated in `Matrix.cellTapped` and NOT by Qt's `exclusiveSignals`,
whose interval is platform-owned and unsettable) — and a double tap on a
populated cell CLEARS it. A second tap that wanders to a neighbour re-selects
and never clears. STEP left the surface by the owner's choice and the road is
kept: `Matrix.step` still reaches `stepRequested`, pinned by test.

The band is one **42px** line with MUTE as a single toggle, and the 33px it
gave up bought the grid its **EIGHTH row** (`VISIBLE_ROWS` 8) and the column
headings the row names' own type size.

**The tools are on the HERO ROW, and the dock lasted one afternoon.** VERIFY
and HELP sit beside the three view segments — the owner: *"because that row
isn't hidden ever, expand the ... items into the menubar"* — on the MATRIX
view only, with the write verdict on VERIFY's own edge. RESET (né RESTORE) is
there too, gated on `canRestore` and deliberately NOT on edits-pending: the
pending set empties when a readback CONFIRMS an edit, the exact moment a
pending-gate would disable the button. RE-READ hides on that view because
VERIFY commissions the identical ~605-message read and also judges it.

**The palette takes the WHOLE PANEL** rather than being a third modal: the
hero row and navigator collapse, and its rows of at most twelve swatches
share the grid's delegate at **38px** against the grid cell's 28. Its rows
ARE the value classes, so it needs no legend. What it cannot reach is stated
rather than hidden — `ccMatDecLo`, one part in ten thousand, is not offered;
the palette picks the neighbourhood in twelve `ccMatDecHi` stops.

**An edit that RESET would undo wears an ORANGE RING** — `Theme.edited`,
`character`'s held sample, derived and not hand-typed — diffed against the
preset AS IT LOADED, never against `_pending` (a confirming readback must not
clear the mark) and never the idle poll (which reports the edits themselves).
No baseline marks nothing, and RESET's caption says `stored state unknown`.

HELP is the grid rectangle's third state: every axis in Haken's own words, in
TWO columns since the same evening — which halves the scrolling and
deliberately does not remove it (17 source rows in an 8-row rectangle), so
the scroll hint's condition stays reachable and pinned.

INFO left the segment strip for the preset panel — its own button, just under
PATCH, opening the modal already on the info view.

### The modal clamp

The patch detail had been drawing **10px short of every document describing
it**, since the day it was widened. `Modal` sized its panel `min(request,
window - margin)` with the margin at 18, so the 1272x392 asked for silently
rendered at 1244x382: the grid drew 186 of its 196 and the seventh source row
was clipped to 18 of its 28px. `test_design.py` held throughout, because it
starts from `panel = 392` as a GIVEN and proves literals against literals.
The margin is a named `Modal.edge` (4) now, and the patch detail overrides
the insets to 4/4/4 — the titled modals keep 8/12.

### Three knob units, and two wrong defaults

`Middle C` reads `+12 st` rather than `72`; `Interval` reads `12 st`,
overturning a written refusal because the Haken Editor's own menu names every
value as an interval; and **`eq_freq` was showing Hz on a taper this project
GUESSED** — at raw 64 the panel said 1.3 kHz and the Editor says 2 kHz. The
Editor never computes a frequency for CC 84 at all: its readout is **nine
landmark labels** on a strip scrolling linearly in the raw value, so
`scale: anchors` now states the nine and hits every one exactly. **The shape
of the declaration is the shape of the evidence.**

`Bend Range` is the fourth: **the member range, clamped at the vendor's own
96** — `min(v, 96) st`, `Display.cap` — so at the factory-standard 107 the
hub reads `96 st` while the arc keeps travelling, and the ch1 half above 96
is deliberately unstated. `docs/KNOB_UNITS.md` §5 records its own "no
display" as OVERTURNED, with the three original reasons re-answered rather
than deleted.

`docs/KNOB_UNITS.md` is the per-parameter table. The nine with NO unit are a
positive finding: the Editor draws every one of them as a bare 0..127 with no
numerical style, and the two places in the whole Editor that DO append a unit
compute it first. **When Haken mean a unit, they say it.**

Two defaults were wrong and are fixed in passing: `mono_interval` 2 → 0, and
`line_level` 73 → 76. And the reverbs' six FX dial names were **the right set
in the wrong order** — dial 1 said `predelay` on a value that is diffusion,
in **374 of the 529** factory presets.

### The screensavers

**Any piece can be triggered by hand from the device menu**: one button per
piece in a SCREENSAVER row, built off `Screensaver.names` so the menu can
never offer a piece the Loader has not got, and sized off `names.length` too.
A tap genuinely puts the panel to sleep — `IdlePolicy.sleep_now` BACKDATES
the machine, so the state is derived rather than forced and a touch wakes it
through the ordinary swallow. **A pick is a moment, not a configuration**:
`Screensaver.nextPiece` is consumed by the one activation it aims. A silent
piece's button is DISABLED with the caption saying why.

**Waking a hand-started saver BY TOUCH returns to the picker**, so you can
look at one piece and immediately try the next. The WAKE decides: a TOUCH
reopens the device menu; a PLAYING wake leaves the surface clear, since a
menu appearing because somebody played a chord is a fault. The intent is
staged in `sleep_now` itself and spent by ANY departure from `saver`.

The dwell was 45 s and is **120 s** — that number was never about burn-in,
since every piece keeps moving by construction, so it buys variety; 45 s was
less than one tumble of the molecule. The cycle is a **RANDOM DRAW**,
remembering the last 3 pieces, and the memory ADAPTS to the pool
(`min(3, pool - 1)`) so silence can never empty the draw. **An explicit
`--saver-order` SUPERSEDES the randomisation** and is honoured literally,
because a flag whose help says "in this order" and then shuffles is a lie;
`--saver-order random` asks for the default by name.

**The molecule moved to its own file so a chain could be a SUBCLASS of it.**
It starts at its largest and TRAVELS the panel on sinewaves (89/53 s, breathe
127 s, all primes). The bonds are LINES — segmented polylines, 3 round-capped
rotated `Rectangle`s per bond at the SAME item and animation count as the
dots they replaced. The closest approach is DOUBLED and **CLIPPING IS
ACCEPTED** (the owner: *"its okay it doesn't fit the screen"*), with the
comparability clamp kept INSIDE the doubling and the residual bound that the
object can crop but never LEAVE the panel. The travel is INCLINED 30°. The
nodes SWAY with the motion (−v·swayS clamped to 0.15 s / 8 px), zero at zero
velocity BY CONSTRUCTION so at rest the atoms sit exactly on their identity
positions. Nodes are ×1.75, edges DRAG (0.45 s, clamped to 18 px, computed
inside `project()`'s existing 8 Hz pass — arithmetic and **not one new
binding**), and the bonds are coloured by what the connection CARRIES.

**Piece 7 is the CHAIN**, the molecule's real QML subclass. QML has no
virtual methods — function resolution is LEXICAL, and a redeclared property
shadows the one the base's bindings read — so the polymorphism is a
declarative knob (`chainForm`) the base's own `rebuild()` branches on. It
lays the badge's 61-column axis out as a gently twisting STRAND, homes by
column INDEX so the identity argument holds exactly, hangs source rows OFF
the backbone, and joins consecutive used columns with a SPINE. One empty
patch silences molecule AND chain. **And the chain is LIT**: bonds 2 px,
spine 1.2, opaque beads, and a specular highlight at 6500 K — which is D65,
the sRGB white point, so the light is literally `#FFFFFF` and no tint was
invented. All four are BASE knobs the subclass assigns.

**Aurora's rectangles shrank to the band they draw — 24.2 megapixels to
1.73.** numpy was tried and is NOT shipped: 2.5x faster at the maths and it
made the molecule SLOWER. `.worktrees/agent-a2d048dd8eb6a8342` keeps that
branch for reference.

**The savers are cleared at 270° by the only method available**: the owner
looked at the panel after the 2.2.0+96 deploy and saw no rotation fault.
`render_ui.py` renders at rotation 0, so there is no other kind of evidence
for this — and the observation is SCOPED to the savers, on one occasion, by
eye.

### The test audit

~130 mutations, **12 survivors, nothing deleted**. Three press sweeps were
not sweeping: `tap_targets()` builds a FRESH PySide wrapper per walk and the
sweeps noted `id(item)` and dropped the list, so CPython recycled the
addresses. **0 of 17 ids survive when the wrappers are dropped, 17 of 17 when
they are held.** `test_press.py` had been making 1,406 presses of 41 distinct
items; `test_header.py` 60 presses of 3, never a tab. Every one had a
non-vacuity floor and **every floor was itself vacuous**, because they
counted PRESSES rather than TARGETS. Fixed: **63.0 s → 7.6 s and 84 → 129
distinct** — the cost was the symptom and the coverage was the fault.

Also settled: the sixth, seventh and eighth invisible fixture subjects; two
migration tests passing on an earlier revision's work; `empty_parameter_set_
mark = "fail_at_collect"`, because an empty parametrize deletes its test and
pytest calls it a skip; and the multi-column filter menus with their sideways
overflow.

**`ruff | tail -1` says a failing run is clean, and it beat that same day's
own gate** — a failing run ends with a hint about a FLAG and `Found 1 error`
is the line above it. The tree was DEPLOYED TWICE with `tests/test_lint.py`
failing.

---

## v2.2.0 — 2026-08-03

### The matrix is fully editable

Two forms were still unproven — creating a connection in an empty cell, and
removing one with `ccMatVal` 0. Both, on firmware 10.52, into
`'smooth operator'` at `Noise -> SL`, an address the dump did not mention:

```
baseline   38 patch points
CREATE     bare ccRow/ccCol/ccMatVal, matDec 0.0100   -> 39 points, exactly 1 differs
DELETE     ccMatVal 0 (matNC) to the same address     -> 38 points, 0 differ from baseline
RESTORE    recall 33:48                               -> 38 points, 0 differ
```

So the EaganMatrix is **fully editable over MIDI** — address, commit, mute,
step, create and delete — and the panel's matrix editor is limited by choice
rather than by the protocol.

**What made the experiment possible is the thing it was not testing.**
`commit` stopped short of an empty cell because removal IS `ccMatVal` 0, so a
run that could not undo itself would be relying on the very message under
test. What breaks the circle is the already-measured fact that **a recall of
the same preset discards a matrix edit** — so the restore uses neither
message, and removal becomes a thing TESTED rather than depended on. The
cleanup is in a `finally`. *When a probe's undo is the message under test,
find an unrelated undo.*

Still blind: `matSelPos` is unanswered by this firmware, so the whole-patch
diff is the only evidence the writes went where they were aimed — and the
DELETE's "0 differ from baseline" is the strongest form of it.

### The 14-bit macro touch model

The six front-panel macros are 14-bit. **Pull-away gain bands** are the
gesture that makes 14 bits reachable — a GAIN RAIL with COARSE, FINE and
FINEST bands, a split readout, and `--hold`/`--fine` on `render_ui.py` so it
can be LOOKED at.

The measurement was re-confirmed on the firmware the panel now reports: T1
documented order reads back **14-bit**; T2 reversed order reads back
**7-bit** and leaves the fraction standing, so the prefix really is consumed
by the CC that FOLLOWS it; T3 a bare macro CC after a fraction was armed
CONSUMES it; T4 the value is still there 8 s later. What this buys is that
the result is now attached to a firmware version the app reads out of every
dump, so *"re-run after a firmware update"* has a trigger.

### The screensaver draws the PATCH

The molecule: rings are source rows, balls destination columns, bonds the
patch points. It draws **the chains** — where the preset drives a block AND
listens to its output row — faint and ink-coloured, because that join is a
fact about the INSTRUMENT and not something the sound's author chose. Haken's
own tables are what say so, and `patch_points.chains` requires both ends to
be in the patch: the committed capture has **11**, and they are the Minimoog
the protocol doc describes. `--saver -1` no longer hides the sixth piece —
it had rendered "every piece" while hardcoding five.

### The preserve switches are per-session, and the panel says so

A stream-20 poke does not survive power loss without `ccTask` 8. Measured on
firmware 10.52, three power cycles, the last one unplugged from the wall:

```
committed 0, cycled            -> 0    survives
committed 1, unplugged         -> 1    survives, so 0 was NOT a power-on default
poked 1, NO COMMIT, cycled     -> 0    the poke alone is TRANSIENT; flash won
```

All three runs were needed and none is redundant — only the middle row kills
"a plain poke is already persistent", and only the second kills the default
story. **The resolution was not a commit**: the setting is per-session BY
INTENT, and persisting one belongs to SAVING A USER PRESET. So the panel SAYS
the scope instead — `On Preset Load · until power off` appears only while the
switch is ON. The cheapest honest outcome was the one to rule out first, and
it was right: no flash write, so the calibration and the tuning Map are never
touched.

### Favourites are a NAVIGATOR FILTER

Measured; two deferred items closed with it.

### The Pi's under-voltage

`0x50005` — bit 0 under-voltage NOW, bit 2 throttled NOW, bits 16/18 both
have occurred since boot — with the ARM pinned at **600 MHz**, a third of
what `arm_boost=1` asks for. **Not thermal**: 58.9 °C is nowhere near the
80 °C soft limit, so the PSU or the USB-C cable was the question. Every Pi
timing figure taken before this was measured on a board at a third clock.

### The documentation audit

§1.1–§1.5, §2 and §5, with every number recomputed — including the claim
behind `On Preset Load` defaulting off. **"670" was the EXPORT'S ROW COUNT**,
not a count of presets that set their own slider assignment: recomputed, 610
rows of 670 carry a `slider_macro` and **602 of the 609 placed** ones do. Two
dead scripts, a dead
README, a "ping" that is a macro — and **`test_press.py` restored**, which
found **nine inert controls** on its first run: the browser's entire chrome
(close, favourites, search, three filter buttons) and the arp page's
START/STOP, the control that starts the clock. What was missing was never the
per-panel sweeps; it was the one that walks every ARRANGEMENT.

---

## v2.1.0 — 2026-08-03

The cutover, and a very large amount of protocol measurement. The v1 deletion
commit is dated 2026-08-02 15:31 and is first contained in this tag.

### v1 is deleted

**One package, one surface, one suite and one database.** `osmose_ui/` — the
Python, the QML and 660 tests — is gone, along with the 1,015-line
`BridgeAdapter` that fed it, the `--surface` switch, and `render_ui.py`'s
compare machinery.

**What Stage B ended at**, before the gate was deleted with the surface it
compared against: **0 pixels on every region on every page**, with three
exceptions and no others — 590 on the browser and 425 on the activity lane,
both of which are v1 being wrong, and the preset panel's 12.32%, which is the
badge widening that was asked for. That evidence is in the git history from
`v1-final` backwards; it cannot be re-run.

**The decoder gate IS kept.** Two tests compared v2's decoder against v1's
byte for byte on the committed capture — the evidence the whole migration
rests on — and v1's answer is committed as
`tests/fixtures/v1-decoder-output.json`, generated from the real v1 at the
tag. The assertion still says *this decoder produces what it produced on the
day the two were proved identical*.

**THE BROWSER'S GATE IS NOT ZERO, AND MUST NOT BE.** v1 reads `670 / 670` and
v2 `609 / 609` off the same tracked export, and **v2 is right**: 61 of the
670 rows carry no address, each shares its name with a placed row, and v2's
`record()` collapses them where v1's slot-only `_upsert` re-inserts them —
the documented restore-duplication bug, visible as a pixel diff for the first
time. `test_library.py` pins the 609 across three restores.

**Measured on the Pi at the real 609 rows**: `set_rows` 4.37 ms, one filter
4.15 ms (→208 rows), one keypress 2.97 ms (→16 rows) — all inside the 16 ms
tick. The 117.7 ms store read behind them happens ONCE per `LibraryChanged`
and never on a tap, which is the whole point of the model: v1 paid a rebuild
of a 609-item list of dicts *per property access*, behind a signal that also
ran three full-table selects.

**THE PIXEL GATE IS GONE, AND WHAT REPLACES IT IS NOT A GATE.** There is one
surface now, so the diff has no other side. What is left is `render_ui.py` on
its own and the eye: **look at the PNG.** Several traps name `--compare` as
the thing that caught them; that is history and worth keeping, because every
one of those is now a fault nothing would catch automatically.

**The Pi's layout became `~/osmose` for the app and `~/osmose-data` for the
database.** The second was `~/osmose-v2` and was a whole second checkout of
the repo while both versions were deployed — its name was a version number
where it should have been a purpose. `backup_pi.sh` now takes both databases
and its verifier requires the v2 one; it took only v1's until the cutover,
which is to say it backed up the file that was about to be deleted.

### The matrix, measured and then drawn

**A bare `ccRow`/`ccCol` AIMS the cursor even though nothing confirms it.**
`ccTask` 88/89 stepped `BankA -> B1` from 0.2000 to 0.2100 and the inverse
put it back; `matSetMute`/`matClrMute` muted `Multiply -> SgF2` and unmuted
it with the value untouched. **All 31 of the loaded preset's patch points
were identical either side of both experiments.** Then the commit half:
`BankA -> B1` went **0.2000 → 0.2001 → 0.2000** under a bare
`ccRow`/`ccCol`/`ccMatVal`.

**`matSelPos` is the only thing in this protocol that answers, and the Osmose
does not answer it.** Asked twice, both ports open, nothing ignored: no row,
no column, no `matHilite`. The alternative explanation is eliminated — the
SAME RUN took a configuration dump carrying 31 patch points, which travel as
exactly this channel-16 CC traffic, so **the port was demonstrably carrying
the matrix while the device declined to answer about it**. Every matrix write
this project has made was made BLIND, and anything resting on them says so.

**The panel draws it**: the GRID view (`MATRIX` on the panel, `points` in the
code), a navigator across all 61 columns with the window marked on it, source
rows against 12 destination columns at 28px a cell, and a band spelling out
whatever is selected — `Direct1 → OscFilF1`, then the row's and the column's
own descriptions, `X (pitch)`, `row 13 · col 13`, open or muted.
**Every row and column says what it IS, in Haken's own words**, transcribed
from the `ccRow`/`ccCol` blocks; the three banks stop where the header stops.
**And the grid SCROLLS**, so no source row is dropped — it dropped the
least-used until this release, which was the honest form of a compromise
while it was a readout and stopped being right the moment it became an
editor.

**An unconfirmed edit is DRAWN.** `Matrix._shown` is `_cells` as the device
described them with `_pending` laid over the top, and `PatchWrite.pending`
carries the whole outstanding set every time so the two copies cannot drift.
The BADGE deliberately does not get it — the badge is a claim about the
STORED preset. The readback is DEBOUNCED at `PATCH_READBACK_S` = 10 s from
the last edit, so a run of taps costs one ~605-message configuration at the
end rather than one apiece.

**An edit does not assert a whole cell**, and a test proved it: muting a cell
whose VALUE has never been read means guessing zero for the value, and the
dump then comes back saying `formula X, muted` and the verify calls it a
DISAGREEMENT. `patch_points.CellIntent` carries the cell it predicts AND
`claims`, the fields it may be judged on — and **a STEP claims NOTHING**
outside the one measured value class.

### A fourth view: INFO

The provenance — how many messages came back, which streams, how much of the
configuration could be NAMED, how much patch there is, what became of the
last write, and the raw `s_ConText` bytes with the parser's leftovers in
them. It was a 15px strip under all three other views saying a different
thing on each; as a page it says all of it at once, and the fifteen pixels
went to the grid.

**The labels and the ids disagree on two of the four views, deliberately.**
`matrix` is the s_Mat_Poke CONFIGURATION and now reads `CONFIG`; the new
`points` reads `MATRIX`, because the grid of patch points is what everybody
means by the EaganMatrix's matrix.

### RESTORE had answered every finger with a TypeError since B5

`AppShell` called `Library.recall`, which has never existed. Every press
threw into `~/.xsession-errors` and abandoned the handler on its FIRST line.
The sweep stepped over it because `tests/surface.py` set no slot, so
`CurrentPreset.canRestore` was False, so the `TapHandler` was
`enabled: false` — **a control whose enablement hangs off a field the fixture
leaves unset is invisible to a sweep.**

### READING was elided, and went out a frame early

`READING DEVICE` at 20px wants 190px against the lane's 152px ceiling —
eliding is the BACKSTOP and it is silent by design, so it had read
`READING DEVI…` for the whole life of the header. `DEVICE` was the word
carrying nothing. And the mark cleared inside the dump's own call stack while
`_apply_facets` DEFERRED the patch build, so the panel spent the following
frame showing the previous preset's patch. Fixed by **sequencing through the
deferral queue rather than by timing it**.

### CC 9 is `ccMonoSwitch`

The Playing page had drawn it as `pressure_glide` for the whole life of this
project. The vendor's shipped header names it a mono footswitch that enables
the mono interval; 529 factory presets say the same from the other direction — CC 9
is set by 133 of them and takes two values in 129, which is a switch and not
an amount, and 126 of the 133 also set poke 48 `idMonoInt` to a musical
interval. **The wrong name survived because it named something REAL.**

**And an option names the values it MEANS, not the one it writes.**
`Option.matches` lets 38 of those 133 presets stop showing "Off" while the
switch is engaged. A list and not a shape, and that is the whole decision:
`nonzero` and a range both claim 8, 60 and 64, which nobody has measured.
The corpus separates them — **1 and 127 each travel with a musical
`idMonoInt` (36 of 38, 90 of 91); 8, 60 and 64 travel with none, 4 of 4.**
Where no option names the value, the caliper goes away and the arch says
`8 · NOT ON THIS SCALE` — a different statement from `Bridge.stale`'s *we do
not know yet*.

### The protocol, measured

- **The factor of 8 was the preset's own bend range**, and it is stream-20
  id 40. `id40` walked across nine values, each poke CONFIRMED BY A DUMP
  before its echo was believed; **97, 111 and 117 were PREDICTED from the
  other four and came back to the unit.** *Later corrected*: only the RATIO
  `R_in / R_out` was ever measured, and the vendor's `maxBendRange = 96` puts
  every point on an exact integer `ch1Bend(b) = b - 95`. **A measurement of a
  ratio does not fix either of its terms.** Confirmed by ear that the bend
  SOUNDS at the set range.
- **CC 74 on the control channel writes nothing a configuration carries**,
  and reaches the voice. Note the BOUND: a dump reaches the values, the ten
  pokes, the matrix, the patch points and both texts, so a parameter outside
  all of those would have been invisible to the method.
- **Standard MIDI**: the Osmose can be PLAYED over MIDI on the Haken port and
  it ANSWERS, echoing each note back as a complete MPE gesture on a member
  channel it chooses. **The play port does not take MIDI in.** The engine
  allocates onto channel 16, the configuration channel. Neither RPN 0 nor
  RPN 6 is answered by this firmware — and the two negatives are NOT the same
  strength: RPN 0's is nearly closed, because `bendpoke` proved the same
  parameter live in the same session by another route; RPN 6's rests on the
  ECHO alone, because a dump cannot carry the zone.
- **`ccBankL` is retired on this device**, and nothing is addressed above
  program 127. Haken's categories are not supported on the Osmose; measured
  rather than taken on the vendor's word.
- **The instrument sends no real-time message of any kind** — 90 s across
  three runs, both ports, rtmidi ignoring nothing. The only unprompted
  traffic in the whole instrument is `ch16 cc111` on the Haken port every
  10.05 s.
- **The Osmose answers no discovery message at all** — not Haken's handshake,
  and not MIDI 1.0's own Identity Request, tried against both ports and all
  128 device ids.
- **...but it VOLUNTEERS its version in every dump.** `ch16 cc102/cc103`
  carry the firmware as `hi<<7 | lo` and `cc104`'s top 5 bits the hardware
  type: **firmware 10.52, hardw 6 = Osmose**, measured from captures already
  in this repository. `Dump.firmware` and friends are **properties, not
  fields**, so every dump this project has ever cached can answer
  retrospectively with no re-decode and no migration.
- **Twenty-four stream-20 ids wore stream-24 names**, and the header said so
  all along: `gen_matrix_names.py` harvested `s_Mat_Poke` to the END OF THE
  FILE and `s_Kinet_Poke` follows it, numbering from zero. The vendor writes
  all twenty-four as `(n)`.
- **An archive packs several configuration ids into one byte**, which read
  for a year as "the id numbering moved". There is no 7.x id table.
  **156 comparisons, 156 agreements** between five committed captures and
  five of Haken's 529 archives — and the verifier's first run caught a
  CONTAMINATED capture, settled by majority.
- **`grep` on `HakenMidi.h` silently returns nothing** — and the first
  diagnosis of that was WRONG. It needs BOTH conditions: this shell's `grep`
  is ugrep, and it only loses its output when that output is piped AND the
  file contains non-UTF-8 bytes. **The symptom was right and the mechanism
  was wrong**, which is exactly the failure a trap exists to prevent.

### ruff

Configured, clean, and gated by `tests/test_lint.py` so the config is not
another `--check` nobody types. **443 findings on the first run**, of which
149 were `RUF100` pointing at suppressions a bare `ruff --fix` would have
deleted along with the reasons for them. **Nothing it found was a bug.** What
it did find: 141 suppressions that now mean something, 27 scripts with a
shebang and no execute bit, 45 `# noqa` comments that suppressed nothing, 8
unused imports, 2 leaked file handles, 5 `subprocess.run` calls implementing
`check=False` by hand, and 14 wrapped strings inside list literals. Twelve
findings were refused in writing, at the line rather than in the config.
`ruff format` is NOT run and must not be.

---

## v1-final — 2026-08-02

**Not a release. The rollback point.** It is the tag placed on the last
commit before v1 was deleted — 15:03, twenty-eight minutes before the
deletion commit — and it is the only way back:

```
git checkout v1-final && OSMOSE_HOST=synthpi.local scripts/deploy.sh --install
```

v1 needs its own database: `~/osmose/preset_database.db` on the Pi and
`preset_database.json` in the repo. **The two cannot share a file.** v2
migrates whatever it opens to Alembic revision **0007** and v1's chain stops
at **0004**, after which v1's store marks itself untrustworthy and the panel
comes up with an empty browser. Do not delete the tag.

Its own range (2026-08-01 to 2026-08-02) is Stage B3–B6: the library as a
model, the browser drawn, the MPE stream decoded, the device menu and scan
panel gated, stream 20's words generated, the patch detail, the idle and
cursor policies, and the arp page — after which the surface was complete.

---

## v2.0.0a2 — 2026-08-01

Stage B0–B2 of the surface rewrite: five singletons and a header of its own,
the pages given a model so there is nothing left to bump, the controls drawn,
and both surfaces rendered the same way with the pixels counted — which is
what made "it draws identically to v1" a claim anybody could check. The
appliance was made to run v2 and to be reloadable again, and the build was
stamped into both packages.

Also here: **all ninety macros decoded** with the formulas kept apart, which
closed the macro-bank collapse (`ch1_cc` is keyed by CC NUMBER, so CC 40–63
and 102–119 each arrive TWICE in a dump and `ch1_cc[40]` held m49's MSB while
m7's was simply gone); **the replay corpus committed** — four conversations,
timed; the 609-of-609 capture recorded; and the one-way migration written
down, measured on a copy of the real database.

**The announcement carries control text after all**, which both earlier
versions had said at length it could not: 28 messages, streams [0,1],
`'C=CL_PA_FM_LP_SE'` — the tags, and neither the six macro labels nor the
author. **Worse than carrying none**, because it passes every guard written
as "did it tell us the text?" while holding almost nothing. Measured on the
panel: announced at 22:09:13, config discarded at :14, right values at
22:10:15 — **sixty-two seconds**.

---

## v2.0.0a1 — 2026-08-01

The v2 CORE. The `osmose/` package: a driver, an event bus and one engine
that owns the port; the timer zoo made one table where every deadline is one
mechanism; the store with one write path and an index that makes the
duplicate-row disease impossible; every collection given an identity so a
stale dump is arithmetic.

**The macro fractions decoded** — `ccFracXYZ` is a PREFIX, and full scale is
`127 << 7 = 16256`, not 16383, because the fraction *refines* a 7-bit value
rather than extending its range. **Stream 19 decoded**, with the macro
assignments in it — the first dump this project had ever seen with stream 19
in it.

**One parameter can be read cheaply**: on channel 2, a delta of 64 READS and
a delta of 0 WRITES. Measured on CC 83 — delta 0 moved EQ tilt 64 → 0; delta
64 left it alone and the device echoed the absolute value back on channel 1.
That is a **two-message read**, and it works for all 25 CC-addressable
parameters: 25 of 25 matched a full dump taken immediately before, and a dump
taken after showed nothing had been written. It reaches no stream-20 poke and
no patch point. What it is NOT good for is written down beside it.

Bank 34 was repaired and the export turned out to have been the good copy all
along; the scan was proved unable to shift a slot, with the failure as the
control. Five more screensavers designed and the five that existed measured.

Section 6 of the resolution doc was RETRACTED: the instrument was right and
the decoder was wrong — `getattr(dump, "macro_lsb", {})` on a dataclass that
had no such field returned `{}`, so every macro read as *the device ignored
the fraction*. That produced an hour of false negatives across two hosts, two
presets, a power cycle and six delivery variants.

---

## v1.2.0 — 2026-07-31

**The instrument has been telling us its whole patch all along.** The
EaganMatrix's patch points do not travel in a stream — they arrive as bare
channel-16 CCs, `ccRow`/`ccCol`/`ccMatVal` — and `Dump.ch16_cc` is keyed by
CC number, so all twenty-five of the committed fixture's connections stacked
on cc 44 and the last one won. Decoded, that capture is a coherent Minimoog:
Direct1 into filter 1's frequency with X so the filter tracks the keyboard, a
constant 0.40 into its bandwidth, the noise row and filter 1's output both
into filter 4.

Each preset now wears a **BADGE** for it, above its name: **sixty-one
stripes, one per matrix column**. The silhouette is fixed, so a sparse patch
and a dense one are comparable and a preset becomes recognisable before its
name has been read. The twelve pixels came from the tag lane. A 1px stripe
that antialiases is a 2px grey one, so `px` is an INTEGER scale.

Also: the announcement trap written down with a way to count what it left
behind; the cache made to keep the dump that says something rather than the
one that arrives first; a restore stopped from inserting every addressless
preset again; and the Osmose found on a Mac that names its ports the other
way round.

---

## v1.1.0 — 2026-07-31

The surface pass, and the first protocol work that changed what the panel
could promise.

**A recall answers at the moment of the tap.** Each preset's whole config
dump is kept in the database (~4.3 KB, 2.9 MB across the library) and seeded
in 0.28 ms, where the panel used to show the *previous* preset for the ~1.4 s
a dump takes to arrive. A preset not loaded before still waits — the first
recall is what teaches it — and a scan fills the whole library at once, since
it already captured exactly that dump per slot and discarded it. The browser
leaves as the finger lifts. The idle poll holds off while the browser is
open, and a wait that expires asks the device once more before giving up.

**A cached dump means "as it LOADS", not "as it was last seen"** — only the
dump answering a recall is kept, and the first touch of any control cancels
that.

**The panel no longer shows what it does not know.** A preset change hides
whatever the seed could not answer for and puts it back when the device
replies: on a control the well and the label stay while the arc, the pointer
and the reading go, so a row of them can still be told apart. In the common
case — a slot the database knows, a preset never played — that is the values
and the badge only. Only an unscanned slot blanks the lot.

**Nine coloured pages, nine coloured tabs.** One strip of tabs filling from
the macro rule to the panel edge with PRESETS at its head, drawn at full
white — the only thing on the surface that is. **The tag names are on their
side so TWELVE fit where three did**, outlined rather than filled: a tag says
what a preset IS rather than being something you set, and the 1px gaps that
outlines allow bought the twelfth chip at 28.5px, still clear of the 28px
finger minimum. The detail row starts at x = 0 and the sixth FX dial came
back.

**Every tap target answers a finger** — the tag chips and the algorithm scale
were the last two that did not. The caliper travels as one instrument rather
than as an arc chasing two ticks.

**A scan owns the instrument**, and waits for silence: with ConfigToMidi on,
a preset load is TWO bursts and a collection closes after half a second of
quiet, so asking for a dump in the gap lands the second burst in the
collection just opened. That is how a rescan wrote seven of bank 30's first
thirty-three slots with the previous slot's preset — and it does not fail
cleanly, since every shifted row is a real preset with a real name.

**One preset, one row** — the addressless copies absorbed. Two write paths
address a preset differently (`observe()` by NAME, `_upsert()` by SLOT) and
`UniqueConstraint(bank, program)` does not catch it, because SQLite holds
every `(NULL, NULL)` to be distinct: 61 of the Pi's 670 presets ended up
doubled.

**The three flags that decide what a preset load may overwrite** — `PresSurf`
56, `PresPed` 57, `PresEnc` 58 — and with them the rule that **a write which
reads back correct is not a write that LASTS**: `Pedal2` was accepted,
confirmed and stable for eighteen seconds, and reverted the moment the preset
changed. **Verify a configuration write across a recall, not just across
time.**

**A clock master sends START, not just pulses**, and the clock's pulse timer
is NOT the flush timer — it is 2ms where the flush is 16, so it was pushing
48 messages a second straight through every recall. It stops for
`device.recalling` and for a scan, and DROPS the pulses rather than queueing
them.

`CLAUDE.md` was split into a manual and two design documents here, and the
Lite image's missing `graphical.target` was found — without it lightdm is
enabled and never started, and the panel is simply black.

---

## v1.0.0 — 2026-07-29

The first tagged release: the Qt surface on the Pi, the preset database, the
scan, and the version machinery itself — **`git describe`, stamped into the
deploy**, because the deployed tree has no `.git`.

The panel dims after three minutes and screensaves after ten, five minutes if
the instrument is missing, and says so when the Osmose is not there —
**offline means untouchable, not merely dimmed**. One generated colour per
Haken tag code, used everywhere a tag shows; macros colour by what the preset
named them. The patch detail's every section is a way in, coloured by where
it leads. PRESETS moved beside the wordmark and the header says what is
happening. Filters that name themselves and can be undone.

Two faults from this period are worth carrying because they cost the most:
**every wash and fade was rendering BLACK**, because QML coerces a string to
a `color` on ASSIGNMENT and never as a function ARGUMENT — nothing warns, and
black on a near-black panel reads as "subtle". And **a dump is a PARTIAL
statement**: a preset change sends a ~20-message announcement then the
~650-message config, and treating the first as a whole one cost ten seconds
of wrong panel.

Also settled here: **the keyboard arrives on the HAKEN port, so stop naming
ports and look at message TYPES** — later refined, once both ports were
captured, into *the port decides velocity and the mode decides only the play
port's layout*; the Pi reimaged to Raspberry Pi OS Lite 64-bit on Qt 6; and
**a Lite image has no condensed font**, which matters because every width
budget in this project was measured against Piboto Condensed and without it
the panel comes up overlapping and elided with no error anywhere.
