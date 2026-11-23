# Traps — the surface

Everything here cost real time to find. It was one list in `CLAUDE.md`
until 2026-08-04, when that file reached 3,960 lines; the RULE for each
of these still lives there, one to three lines with a pointer to the
heading below. **This file is the evidence** — what was measured, when,
against which firmware, and what the measurement does not cover.

48 traps. `CLAUDE.md` § Traps is the index.

---

## Writing QML

### QML coerces a string to a color on ASSIGNMENT, never as a function ARGUMENT

- **QML coerces a string to a `color` on ASSIGNMENT, never as a function
  ARGUMENT.** `Theme.fade(Theme.tagColour(c), a)` gives **transparent black**.
  Anything reading a colour's channels must go through `Theme.asColour()`. This
  is the worst bug this project has had — nothing warns, and black on a
  near-black panel reads as "subtle".

### Loading QML is not evaluating it

- **Loading QML is not evaluating it.** A throwing binding compiles perfectly.
  Render or run; a load-only smoke test proves nothing.

### A QML TYPE MUST BE REGISTERED BEFORE THE FIRST QQmlEngine IN THE PROCESS

- **A QML TYPE MUST BE REGISTERED BEFORE THE FIRST `QQmlEngine` IN THE
  PROCESS** — not before the one that uses it. Register after and the module's
  type resolution is quietly corrupted, and the error names an innocent item in
  an unrelated delegate: `TabStrip.qml:124: Cannot assign object of type
  "QQuickText_QML_6" to list property "data"; expected "QObject"`. `QQuickText`
  IS a `QObject`, so the message is not even true, and the file it points at
  loads perfectly on its own. `osmose/qt/registry.py` therefore registers at
  IMPORT; anything that builds a v1 engine and then a v2 one — which is
  `render_ui.py --compare-header` — has to import it at module scope or it is
  exactly late enough to break.

### qmlRegisterSingletonInstance binds an instance to ONE engine

- **`qmlRegisterSingletonInstance` binds an instance to ONE engine**, says so
  once on stderr, and hands the second engine a null pointer — after which
  every binding on it reads `undefined`, one warning per binding, none of them
  mentioning singletons. A suite that builds a surface per test hits this on
  test two. `qmlRegisterSingletonType` with a per-engine callback is the form
  that works; force `CppOwnership` in it or the engine deletes your model.

### findChild(QObject, name) finds the right object and returns the WRONG WRAPPER

- **`findChild(QObject, name)` finds the right object and returns the WRONG
  WRAPPER.** shiboken builds it from the type you asked for, so what comes back
  is a bare `QObject` with no geometry on it. Once anything else has made a
  proper `QQuickItem` wrapper for the same pointer the two disagree about
  ownership, and reading the second raises **`Internal C++ object already
  deleted` on an item that is still on screen** — which sends you looking for a
  lifetime bug that is not there. Ask for `QQuickItem`; `osmose/qt/probe.py`
  does.

### A QQmlApplicationEngine's root objects have NO PARENT, so Python owns them

- **A `QQmlApplicationEngine`'s root objects have NO PARENT, so Python owns
  them.** A `window` property returning `engine.rootObjects()[0]` builds a fresh
  wrapper per read, and dropping the temporary **destroys the window**. Whether
  it happens depends on when the collector runs, so it passes for whoever held
  the result in a local. Take it once and hold it.

### findChild/findChildren walk the QOBJECT tree

- **`findChild`/`findChildren` walk the QOBJECT tree, and a `Repeater`
  delegate's contents are not in it.** They are visual children of the row and
  QObject children of something else, so a search for anything INSIDE a control
  comes back empty from a window that is plainly drawing six of them — measured,
  115 visual descendants under `macroBay` and zero `findChildren` hits. Walk
  `childItems()`, which is also what "is it on screen" actually means.
  `osmose/qt/probe.py` does.

### dataChanged(first, last, roles) tells a delegate to re-read EXACTLY those…

- **`dataChanged(first, last, roles)` tells a delegate to re-read EXACTLY those
  roles.** A role left off the list is a value the model has right and the
  delegate never asks for again. `PageModel.INFLUENCED` omitted `Linked` and the
  slider-link ring simply did not appear — the same symptom as v1's oldest
  surface bug, in a brand-new mechanism, and no unit test could see it because
  the model was correct. `render_ui.py --compare` caught it.

### A derived type that REDECLARES a base property has two of them

- **A derived type that REDECLARES a base property has two of them**, and QML
  does not refuse it: the derived one shadows the base, so a delegate sets one
  and the drawing reads the other. `tests/test_controls.py` fails on it.

- **...and A DELEGATE'S `required property` IS EXACTLY THAT REDECLARATION**,
  which is why every delegate over a model in what was `PatchDetail.qml`
  (retired 2026-08-06 into `InfoView.qml`) takes
  `required property var model` and not `required property string label`. The
  role names and the primitive's property names are the same words on purpose —
  `label`, `value`, `tint`, `dim` are what a `DetailRow` is *made of* — so
  asking for them by name in a delegate that IS a `DetailRow` shadows the very
  properties the drawing reads. One `model` object carries all of them and
  collides with nothing. It also keeps `readingFor(p)` verbatim from v1, since
  `model` has the same keys v1's dicts did — which is what let a 1,131-line
  port gate at zero pixels.

### TWO MODELS OF ONE PAGE CAN WANT OPPOSITE THINGS

- **TWO MODELS OF ONE PAGE CAN WANT OPPOSITE THINGS, and the row's is not the
  detail's.** `PageModel` drops a control the loaded FX algorithm has not got —
  correct for the control row, where an empty square is furniture that still
  asks to be read and still invites a finger. On the patch detail that same
  absence is a FACT and one of the more useful ones, drawn named and struck
  through with a dash. So `Params.detailModel(page)` is a second model with
  `drop_unused=False`, and binding the detail to `pageModel` would silently
  shorten a column whenever the algorithm narrowed, with no way for a reader to
  tell a dial this sound has not got from one nobody listed. Both models hear
  every value and every ring — a dump arriving while the modal is open has to
  move the number ON it — but **`askedCount` still walks the row models alone**,
  or the header's `4 ASKED` reads 8 for ever.

### A property can be accepted and rendered nowhere

- **A property can be accepted and rendered nowhere.** v1's `ValueWell` takes
  `stale`, is given it at three call sites, and honours it in no binding — two
  of three forms did and the third did not. Latent only because no page declares
  `widget: fader`, and the well is the detail bay's FALLBACK, so the first
  author to write one gets a control that keeps showing the previous preset's
  number. Same shape as `stale.labels`, which is computed, stored, notified on
  and rendered by nothing at all.

- **...and A WHOLE CHAIN CAN BE CORRECT WITH ITS TOP END UNATTACHED, which no
  unit test can see.** B2 built `staleValues` the entire way down — `ControlRow`
  takes it, hands it to `ControlSlot`, which hands it to `KnobDial`,
  `ValueWell` and `ScaleSelect`, and all three honour it in a binding — and
  never bound the top, because `Stale` did not exist yet. So every control on
  the v2 surface drew `staleValues: false` unconditionally: the panel could not
  hide a single stale value, and the property, the plumbing and the renderer
  were all present and all right. **Every object in the chain was correct in
  isolation; only the gap between the model and the pixels was wrong**, and
  that gap is the one thing this project could not previously look at. Found by
  `tests/test_stale_render.py`, on its first run, alongside the facet it was
  written for. The general form: *a test that asserts about a model can never
  tell you the model is connected to anything.*

### A RENDER DIFF MUST ASK BOTH QUESTIONS, or it passes a facet bound too broadly

- **A RENDER DIFF MUST ASK BOTH QUESTIONS, or it passes a facet bound too
  broadly.** "Did anything change" is only half: a facet wired to the preset
  panel's `opacity` rather than to the name's would pass it while hiding four
  things when it was asked to hide one. So each facet also declares the REGION
  it may touch and the pixels outside it must be identical — which is the
  difference between "we do not know this preset's values yet" and a panel that
  has gone blank.

### AN objectName ON A NON-VISUAL QObject CAN NEVER BE FOUND

- **AN `objectName` ON A NON-VISUAL QObject CAN NEVER BE FOUND.** A
  `TapHandler`, a `Timer`, an animation — all QObject children of the item they
  act for, none of them on the VISUAL tree, and `probe.find` walks
  `childItems()` because that is also what "is it on screen" means. v1 names
  `browseChevronTap`; carried into v2 it reads as something findable and is not,
  and `test_probe.py` fails it as "registered, occurs 0 times". Reach a handler
  through the item that owns it — `next(c for c in item.children() if
  "TapHandler" in c.metaObject().className())`.

### Qt.callLater() runs its closure OUTSIDE the binding scope

- **`Qt.callLater()` runs its closure OUTSIDE the binding scope**, so component
  `id`s are not resolvable inside it — silently, every time.

### Object-scope lookup reaches the enclosing COMPONENT ROOT

- **Object-scope lookup reaches the enclosing COMPONENT ROOT, not up the parent
  chain.** A `required property modelData` alias must go on the delegate root.

### Never name an id after a built-in Item property

- **Never name an `id` after a built-in `Item` property.** `id: scale` is
  shadowed by `Item.scale` inside every child, and everything reads `undefined`.

- **...and never name a PROPERTY after a FINAL one — `baseline` is an anchor
  line.** `readonly property real baseline` on any Item-derived type refuses
  to load, and the error walks AWAY from the cause: `Main.qml: Type AppShell
  unavailable`, `AppShell.qml: Type ArpPage unavailable`, `ArpPage.qml: Type
  VoiceLane unavailable`, with the one true line — `Cannot override FINAL
  property` — last in the chain and a warning-shaped *"Final member baseline
  is overridden ... The override won't be used"* above it that reads as
  survivable and is not. The `id` trap above degrades to `undefined`; this
  one is a surface that does not load at all, which under a load-only smoke
  test is at least loud. `floorLine` is what `VoiceLane.qml` calls it.

### A hover-enabled MouseArea APPLIES its cursorShape

- **A hover-enabled `MouseArea` APPLIES its `cursorShape`**, defaulting to an
  arrow, overriding the blank cursor. Set `Qt.BlankCursor` on any that is added.

### A HARDCODED cursorShape CANNOT HEAR A PYTHON FLAG

- **A HARDCODED `cursorShape` CANNOT HEAR A PYTHON FLAG, so fixing the CALLER
  of a policy is not the same as fixing every place that duplicated it.**
  Reported testing on the Mac with a real mouse: "`--cursor` doesn't fix
  modals." `--cursor` (`keep_cursor`) already worked exactly as designed —
  `build_shell` skips building `CursorPolicy` entirely, so nothing on the
  WINDOW blanks the pointer — but `Modal.qml`'s own hover-enabled
  `MouseArea` (the trap directly above this one) sets `cursorShape:
  Qt.BlankCursor` as a QML literal, a decision made once, at the point that
  trap was fixed, with no way to know the CLI flag exists. Skipping
  `CursorPolicy` and never touching QML fixed the pointer everywhere
  `CursorPolicy` was the one deciding and changed nothing over a modal,
  because that was never `CursorPolicy`'s decision to begin with.

  **The fix is a fact threaded to QML, not a wider Python object.** `Ui.
  cursorManaged` (`osmose/qt/models/ui.py`) is `keep_cursor` negated,
  `constant=True` like `buildVersion` — fixed at startup, `--reload`
  re-execs rather than reloading — threaded through `registry.build`'s new
  `cursor_managed` keyword. `Modal.qml` reads it directly:
  `cursorShape: Ui.cursorManaged ? Qt.BlankCursor : Qt.ArrowCursor`. **Any
  future hardcoded `cursorShape` needs the same conditional**, because there
  is still no other route from "`--cursor` was passed" into QML — no
  context properties in this surface, by rule (`registry.py`'s own header).
  `tests/test_modals.py`'s cursor section holds both directions: blank by
  default, `Qt.ArrowCursor` under `--cursor`, read directly off `Modal.
  qml`'s `modalDim` MouseArea via `probe`.

### PathAngleArc.moveToStart DEFAULTS TO TRUE

- **`PathAngleArc.moveToStart` DEFAULTS TO TRUE**, which for the second arc of a
  ring sector draws a chord across the shape. Qt *fills* an implicit close but
  does not *stroke* it, so outlining the path to debug it hides the culprit.

### Shapes angles start at THREE o'clock

- **`Shapes` angles start at THREE o'clock**; the knob's start at twelve.

### Size from Theme constants

- Size from `Theme` constants, never from a parent `Positioner` — that is a
  binding loop. A `Row` anchored left *and* right spans the window whatever its
  children do.

### A Flickable's default property puts declared children in its contentItem

- **A `Flickable`'s default property puts declared children in its
  `contentItem`.** So anything drawn *against* a list — a scroll hint, an
  overlay — must be its SIBLING, or it scrolls away with the rows it is
  reporting on. An empty list hides this: `contentHeight` is 0, so a centred
  "nothing matches" notice inside the view looks correct forever. **It bit
  again on 2026-08-03**, turning the matrix grid into a Flickable: both the
  scroll hint and the empty-state notice had to come out of it, and the notice
  is `visible: rows.length === 0` — so in the one state it renders there is
  nothing to scroll and it would have looked right for ever.

- **...and the SIBLING has hazards of its own, both met on 2026-08-03 adding
  the help view.** Overriding a component's `visible` at the use site REPLACES
  its own binding — `ScrollHint` guards itself with `visible: needed`
  (everything fits, no bar), so `visible: helping` alone would draw a
  full-height bar over a list that fits; the override has to restate the guard
  (`visible: helping && needed`, and the unqualified `needed` resolves against
  the hint's own property). And a HIDDEN `Flickable`'s arithmetic still
  stands: `visibleArea` keeps reporting overflow while `visible: false`, so a
  sibling hint with no state guard draws a scrollbar for the grid over
  whatever replaced the grid. Two views sharing one rectangle need every
  sibling-of-either gated on WHICH is up.

### A Flickable CLAMPS contentY WHEN ITS VIEWPORT GROWS

- **A `Flickable` clamps `contentY` when its VIEWPORT GROWS, and the matrix
  grid lost its scroll that way on every single edit.** Measured 2026-08-05,
  against the report *"do not reset the vertical scroll after an edit"* —
  which had been filed against a `beginResetModel` in the row path. **There is
  no `beginResetModel` there and no `QAbstractItemModel` at all**: `Matrix.grid`
  is a plain `QVariant` and the rows are a `Repeater` over a JS array, and
  swapping that array does NOT move `contentY`. Measured twice, once with the
  row set changing under it.

  What moves it is the RECTANGLE. The value palette borrows the grid's own
  Flickable (`root.rows: picking ? Matrix.palette : view.rows`), and while it
  has it the navigator collapses (28 + 5) and `PatchDetail` collapses the hero
  (52): the viewport goes 224 → 309 while the content shrinks to the palette's
  eight rows at 38 — 304. Everything fits, `StopAtBounds` does exactly what it
  is for, and `contentY` is clamped to 0. Closing the picker puts the geometry
  back and cannot put the position back, and since the cell IS the control
  every value edit goes through the picker: one jump to the top per edit, on
  the one view where somebody is working down a list of rows.

  **A Flickable of its own for the palette would NOT have fixed it** — which
  is worth knowing, because it is the structural answer and it is wrong here:
  the help, the arm list and the stash all have one, and none of them disturbs
  the grid. The grid's own viewport still grows by 85px while the picker is
  up, and the clamp follows the RECTANGLE rather than the rows.

  **The LATCH is the part that took the measuring.** The rectangle comes back
  over several frames and the Flickable clamps at each one — closing the picker
  with the grid 60px down:

  | contentHeight | height | |
  |---|---|---|
  | 418 | 309 | the rows are the grid's again, still measured at the palette's 38 |
  | 308 | 309 | the row height catches up: content shorter than viewport, 60 → 0 |
  | 308 | 304, 276, 224 | the hero, then the navigator, return |

  A recorder with no latch files each of those over the position it is meant
  to be keeping: 60 became 4, then 0, and the fix looked like it did nothing.
  A handler on `picking` itself is no good either — it runs while the Flickable
  is still 309px, so a position written there is clamped back on the spot. The
  restore rides the grid's own geometry events and waits for the content to be
  a whole number of GRID rows (`gridRowHeight`, not `rowHeight` — `rowHeight`
  is the binding that is late), which is what tells a settled frame from the
  418 one.

  **What this does not cover**: the numbers are this page's budget, so the
  arithmetic is not portable — the rule is that a shared Flickable's
  `contentY` belongs to whichever occupant last had the rectangle, and any
  occupant that changes the rectangle's SIZE takes the others' positions with
  it. `test_the_grids_SCROLL_SURVIVES_the_value_picker` drives the real
  gesture (`cellTapped` → `flushTap` → a swatch); its sibling pins that the
  other three occupants still never touch it, which is the guard on the fix
  rather than decoration.

### Theme.pressed() returns an OPAQUE colour

- **`Theme.pressed()` returns an OPAQUE colour**, because `Theme.blend` ends in
  `Qt.rgba(..., 1.0)`. A fill written as `Theme.fade(x, 0.30)` therefore jumps
  from a 30% tint to a solid one under a finger. Anything that needs press
  feedback must be opaque at rest — blend it from whatever it is drawn on and
  the pixels come out identical.

- **...and the GLASS control tiles are the exception with its own rule**: they
  are translucent at rest BY DESIGN (`Theme.glass`, 2026-08-03, so the voice
  underlay glows through them), so "opaque at rest" is not available — the
  press colour must go THROUGH `glass()` instead
  (`Theme.glass(Theme.pressed(base, held))`), which keeps the alpha and,
  because glass is chassis-compensated, preserves the press lift pixel for
  pixel. Assigning `pressed()` raw to a glass tile jumps it solid under the
  finger; `tests/test_glass.py` pins the alpha in the held state. Glass
  itself is scoped to the control tiles: it compensates against the CHASSIS,
  so a glass fill inside a `Modal` composes over the wrong background and
  renders lighter than asked.

### transform CROSSES AS A QQmlListProperty AND HAS NO CONVERTER

- **`transform` CROSSES AS A `QQmlListProperty` AND HAS NO CONVERTER.** Reading
  it from Python — `sky.property("transform")` — raises *Can't find converter
  for `QQmlListProperty<QQuickTransform>`* — not a wrong answer but an
  exception, which is the kinder failure. Met 2026-08-05 asserting that the
  star field's zoom runs over the dwell.

  **AND `probe.find` CANNOT SEE ONE EITHER.** A `Scale` or a `Rotation` is a
  `QQuickTransform`, which is a QObject and not an item on the visual tree the
  probe walks — the same reason a `TapHandler` or a `Timer` cannot be found by
  name. What works is an `objectName` on the transform and
  `item.findChild(QObject, name)`, and that IS safe here for the reason the
  `findChild` trap gives: the wrong-wrapper hazard is about `QQuickItem`, and a
  transform is not one.

  This is the `border`/`QQuickPen` shape below, generalised: **a QML grouped or
  list property is not necessarily readable from Python, and anything a test
  must assert about one needs a named handle.**

### A border group crosses to Python as a QQuickPen and cannot be read

- **A `border` group crosses to Python as a `QQuickPen` and cannot be read**, so
  anything a test must assert about it needs a named property.

### A property bound to a JS FUNCTION'S return value crosses as a QJSValue

- **A QML property bound to a JS FUNCTION CALL crosses to Python as a
  `QJSValue`, not the auto-converted dict a property bound to plain model data
  gets.** `MatrixModuleBox.entryFor(port)` builds the exact dict shape
  `MatrixCell`'s `entry` expects and every OTHER `entry` in this codebase is
  bound straight to a `Repeater`'s `modelData` — which PySide marshals to a
  Python dict automatically, the same as `Matrix.points`' own list items. An
  `entry` computed by calling a function does not get that treatment: reading
  it back via `item.property("entry")` hands back a live `QJSValue` wrapper,
  and `.get(...)` on it raises `AttributeError: 'QJSValue' object has no
  attribute 'get'` with nothing pointing at the actual cause — the property
  WAS read correctly, and the type is just not what every other `entry` in the
  suite trained the reader to expect. `.toVariant()` is what actually unwraps
  it; `tests/test_matrix_modules_view.py`'s `entry_of()` was the one place this
  was done (removed 2026-08-11 with MODULES; git history) — today
  `tests/test_screensaver.py`'s `_variant()` is the live example.

### AN ITEM SIZED FROM ITS OWN CONTENT IS ZERO WHEN IT HAS NONE

- **AN ITEM SIZED FROM ITS OWN CONTENT IS ZERO WHEN IT HAS NONE, and that is
  exactly when the empty-state notice inside it has to be read.** `height:
  rowHeight * rows.length` is the obvious form and it collapses in precisely
  the state the "nothing here" line exists for — so `anchors.centerIn: parent`
  put the notice on the top EDGE of a zero-height item, where it reads as a
  stray line of grey rather than as the page saying something. Anchor the
  container to whatever is below it instead; the content lays out from the top
  either way and only the empty case can tell the difference. Same shape as the
  `Flickable` whose `contentHeight` is 0, one level simpler.

### Grid with BOTH rows and columns pinned does not re-lay-out

- **`Grid` with BOTH `rows` and `columns` pinned does not re-lay-out** when its
  delegates arrive late. Eleven visible 108px chips, a model holding eleven, and
  the Grid reporting `353x0`. Use a `Row` for a row.

### A Repeater is itself a CHILD of its parent

- **A `Repeater` is itself a CHILD of its parent**, so `children.length` is one
  more than the number of delegates. Dividing a row by it made every scan option
  a quarter of the width instead of a third. Divide by the model's own length.

### A Row lays out past its parent quite happily

- **A `Row` lays out past its parent quite happily** and the `Modal` above it
  clips, so an item sized `(width - gap) / 2` in a row of THREE simply is not
  on screen — no warning, no overflow indicator, just a missing option.

### Animate the POSITION, not the pieces

- **Animate the POSITION, not the pieces.** A `Behavior` on each arm of the
  caliper while the arch read the target directly made the two halves travel
  separately. Anything drawn as several items that means one thing needs one
  animated value between them.

### Theme.pressed returns an OPAQUE colour

- **`Theme.pressed` returns an OPAQUE colour** — it goes through `Theme.blend`,
  which sets alpha 1.0. A control whose resting fill is `Theme.fade(x, 0.22)`
  therefore jumps from a 22% tint to solid the instant a finger lands. Give it
  an opaque rest colour (`Theme.washed`) first.

### The Window attached property needs import QtQuick.Window 2.15 in that very…

- The `Window` attached property needs `import QtQuick.Window 2.15` **in that
  very file** under Qt 5.

### Measure on the Pi, not on the Mac

- **Measure on the Pi, not on the Mac.** `patch_from_dump` is 0.15 ms here and
  **9.42 ms there**; `Params.apply()` of a whole dump is 0.60 ms here and was
  **12.1 ms there**, with a 16.3 ms worst case against a 16 ms tick. Neither
  gap was visible on this machine, and the second was four ordinary mistakes —
  telling nine pages about a parameter that lives on one, rebuilding a whole
  row to change one integer, resyncing on what a dump MENTIONS rather than on
  what changed, and a linear scan called three hundred times too often. All
  four are invisible at 0.6 ms — a 60× gap that turned an invisible cost into most of the
  seed. Anything on a tap path gets timed over ssh before it is called cheap.

- **...AND EVERY ONE OF THOSE PI NUMBERS MAY HAVE BEEN TAKEN AT 600 MHz.**
  Measured 2026-08-03, three samples two seconds apart:

  ```
  temp=58.9'C   throttled=0x50005   arm=600 MHz   core=0.85 V
  dmesg: [13.02] hwmon hwmon1: Undervoltage detected!
  ```

  `0x50005` is bit 0 *under-voltage NOW*, bit 2 *throttled NOW*, bits 16/18
  *both have occurred since boot*. **It is not thermal** — 59 °C is nowhere
  near the 80 °C soft limit — so the enclosure is not the question and the PSU
  or the USB-C cable is. A Pi 4 wants 5.1 V / 3 A. The ARM is pinned at the
  under-voltage floor, which is a **third** of the 1800 MHz `arm_boost=1` asks
  for, so `patch_from_dump`'s 9.42 ms and `Params.apply()`'s 12.1 ms are
  plausibly three times what a healthy board would report. **Check
  `vcgencmd get_throttled` before quoting a Pi measurement**, and re-take the
  budget numbers once it reads 0 — the four mistakes behind the 12.1 ms were
  real and are fixed, but the figure that made them worth chasing is not
  trustworthy as it stands.

- **...AND IT READS `0x0` NOW, so re-take anything you were about to quote.**
  The supply was replaced on 2026-08-03; the board power-cycled at 17:16 and
  three samples two seconds apart give `throttled=0x0`, **arm 1500 MHz**, zero
  under-voltage events since boot. `time_seed.py` immediately after: **cold
  6.503 ms median / 7.195 ms worst**, against the 12.1 ms and **16.3 ms worst
  that BREACHED the 16 ms tick**. So the optimisation pass was chasing a real
  fault made three times worse by a cable.

  **The rule is unchanged and is the point: `vcgencmd get_throttled` before
  quoting a Pi number.** What changed is which bit to expect — the hazard is
  **thermal** now rather than voltage. At 600 MHz the board sat at 58.9 'C; at
  1500 MHz it read 70.1 → 71.5 'C across those same three samples, **while the
  molecule screensaver was up**, which is 9 'C from the 80 'C soft throttle. A
  figure taken during a heavy saver is not a figure taken at rest.

  Two open, neither of them the old fault: `arm_boost=1` is set and
  `get_config arm_freq` still reports **1500 rather than 1800**, so ~20% is
  unclaimed; and `time_keyboard.py` and `measure_panel.py` have not been
  re-taken.

- **...and QT IS ON THE GPU, which is the half that is fine.** The live process
  holds `/dev/dri/card1` and `/dev/dri/renderD128` — the V3D render node —
  and maps `libGLX_mesa`, `libQt6OpenGL` and `libqxcb-glx-integration`, with
  **no `swrast`/`llvmpipe`/`softpipe` anywhere in `/proc/PID/maps`**. A
  software rasteriser would never open `renderD128`. So the scene graph is
  hardware-accelerated through `vc4-kms-v3d` and it is the ARM core feeding it
  that is starved.

### Qt PAINTS NO FRAME until the JS call stack unwinds

- **Qt PAINTS NO FRAME until the JS call stack unwinds**, so "close this and
  then do the work" cannot be fixed by reordering two lines — the page change
  and the work are still one stack. Tapping a preset called `chose()` before
  `dismissed()` and the browser stayed up through a 592-row model rebuild that
  was about to be thrown away. `Bridge.selectPreset` arms a one-frame timer
  instead, and the wasted rebuild then does not happen at all: a torn-down
  `GridView` has no binding left to re-evaluate.

### The window cursor is not yours alone

- **The window cursor is not yours alone.** A `QQuickWindow` sets its cursor
  from an item under the pointer that declares one and UNSETS it on leave, and
  an unset top-level cursor falls back to the ROOT window's — which on the Pi's
  bare session is X's black default, because nothing there sets one. So
  `CursorPolicy` asks the window what it is showing rather than trusting what
  it last set, and `session.sh` blanks the root cursor for the gaps where the
  app has no window at all (`--reload` re-execs, the restart loop).

### A HAND-COMPUTED GEOMETRY TABLE CANNOT SURVIVE A VARIED PARAMETER

- **A HAND-COMPUTED GEOMETRY TABLE CANNOT SURVIVE A VARIED PARAMETER — the
  derivation has to become the declaration.** Measured 2026-08-04, against
  `Screensaver.qml`'s aurora on the 1280x400 panel.

  The five aurora bands are rectangles turned by `rotation`, and the note
  above them derives when a band's END CAP is off-panel:

      (W/2)·sin(θ) − 132·cos(θ) > 200      →  W_min = 2·(200 + 132·cos θ)/sin θ

  The widths were the table `[2280, 1480, 1120, 900, 760]`, hand-computed
  against that bound at 18/27/36/45/54 degrees and clearing it by 70-170 px.
  Every entry is correct and every entry is correct **only at its own angle**.
  The 2026-08-04 request was "vary the angle too", and a rolled tilt with the
  table left alone walks the caps straight back into frame: at 16 degrees the
  shallowest band needs 2372 px and the table offers 2280. The recorded
  failure from the last time this happened is that it "read as five
  overlapping BLOCKS with hard diagonal seams, the one thing an aurora must
  not have" — a hard edge across a picture whose whole subject is that it has
  none.

  `widthAt(i)` is the formula now, with the same 8% + 40 px of slack the table
  carried, and `halfPanel`/`halfBand` are read off the item rather than typed
  so the panel size and the band height move every width with them.

  **The test asserts the GEOMETRY, not the formula.** `widthAt(i) >
  minWidthAt(i)` passes against a `minWidthAt` and a `widthAt` that are wrong
  together. `test_the_band_width_IS_DERIVED_FROM_THE_ANGLE_across_the_whole_roll`
  reads each band's ACTUAL width, height and rotation off the live item and
  puts the near cap corner through the rotation itself, at 25 tilts across the
  whole range the roll can produce. It also asserts a CEILING (nothing over
  3000 px) — a bound with no ceiling is satisfied by making every band a mile
  wide, and the width runs away as the angle goes to zero: 2712 px at 14
  degrees for a rectangle 264 px tall.

### AN RGB BLEND BETWEEN TWO SATURATED HUES PASSES THROUGH THE DESATURATED MIDDLE

- **AN RGB BLEND BETWEEN TWO SATURATED HUES PASSES THROUGH THE DESATURATED
  MIDDLE, and the further apart they are the worse it is.** Seen in a render,
  2026-08-04, not reasoned about.

  The aurora's colour follows its energy — green when quiet, pink when strong,
  which is the physics (oxygen's 557.7 nm line at ~100 km against the 630.0 nm
  line at 200-400 km, plus nitrogen's blue-violet). Written with
  `Theme.blend`, which interpolates in RGB, the first band came out **khaki
  brown** at half heat: a straight line from a saturated green to a saturated
  pink runs through the middle of the colour solid, and the middle of the
  colour solid is grey. On a piece whose previous commit exists entirely to
  keep the warm end of the palette off this panel.

  `auroraField.curtain()` interpolates the HUE instead and walks it UPWARD
  round the wheel — green, teal, blue, violet, pink — which is both the cool
  half that commit chose and the physically right path, since the red that
  makes an active curtain pink arrives mixed with nitrogen's blue-violet.
  Saturation and lightness interpolate straight; neither has a wheel to go the
  wrong way round.

  **Downward is the SHORTER way for some of these pairs and is wrong every
  time**, so a general "take the short arc" helper would have reintroduced the
  fault — which is why this lives in the piece rather than in `Theme`.
  `test_the_colour_ENDPOINTS_are_green_and_pink_and_the_ramp_avoids_brown`
  states the claim as the ramp's HALFWAY HUE (165-325 degrees: teal through
  magenta, never yellow or orange) and requires the midpoint's saturation to
  stay at or above its own endpoints', which an HSL walk does by construction
  and an RGB line never does.

### A CONTINUOUSLY MOVING GRADIENT STOP REBUILDS A TEXTURE EVERY FRAME

- **A CONTINUOUSLY MOVING GRADIENT STOP REBUILDS A TEXTURE EVERY FRAME.** Qt
  keys a `Rectangle`'s gradient on its stops, so a colour bound to an animated
  property uploads a new 1-D gradient texture per rectangle per frame. The
  aurora's five bands take their hue from their own live opacity, which is
  exactly that shape — so `heat` is QUANTISED to 32 steps: one rebuild every
  ~0.6 s per band over a ~20 s half-swing, for a hue step of about a
  thousandth of the ramp. The arithmetic still runs every frame and is free;
  it is the *property change* that costs, and quantising is what stops it
  firing.

### A BINDING WITH NO REACTIVE DEPENDENCIES IS A COMPUTE-ONCE

- **A BINDING WITH NO REACTIVE DEPENDENCIES IS A COMPUTE-ONCE, and
  `Component.onCompleted` IS TOO LATE FOR AN ANIMATION'S `to`.** The aurora
  rolls a fresh energy and tilt on every activation, and both are written as
  `property real energy: floor + span * root.chance()` rather than as an
  assignment in `Component.onCompleted`.

  The reason is ordering. A `NumberAnimation` reads its `to` when it STARTS,
  which for a `Repeater` delegate's `SequentialAnimation on opacity` is the
  moment the delegate is created. `Component.onCompleted` on the enclosing
  item fires *after* every delegate exists and after their animations have
  taken their first `to` — so a roll made there is a whole 17-30 s half-cycle
  late, and the first swing of the piece is the previous activation's energy.
  A binding is evaluated on first READ, which is during the first delegate,
  before anything has asked.

  It is safe as a compute-once precisely because its dependencies are
  constants: `Math.random()` has none, and the floors are `readonly` literals.
  The one live dependency is deliberate — `root.chance()` reads
  `randomOverride`, the file's existing random SEAM, so setting it re-rolls
  deterministically and both `render_ui.py --saver-chance` and the tests can
  pin the night. A pinned override makes energy and tilt the SAME number,
  which is why neither is derived from the other.

### PLATE CARRÉE ON THE ALT-AZIMUTH SPHERE IS NOT SHAPE-TRUE

- **PLATE CARRÉE ON THE ALT-AZIMUTH SPHERE IS NOT SHAPE-TRUE, and every star
  is still at exactly the right altitude and azimuth.** Measured 2026-08-04 in
  `StarField.qml`.

  Azimuth straight across and altitude straight up is the obvious way to fit
  the northern sky into a 1280x400 letterbox, and it stretches EAST-WEST by
  1/cos(altitude) — a factor of 1.35 where the Big Dipper stands in this view.
  Dubhe to Merak drew 7.23 degrees wide against a true 5.37, so the bowl was a
  third too broad. A Polaris check passes on that sky, because Polaris'
  altitude is correct; so does anything asserting azimuths.

  The projection is STEREOGRAPHIC now, centred due north at 28 degrees up,
  because stereographic is conformal: locally every figure is the right shape.
  It cannot also preserve scale (it grows away from the centre by
  2/(1 + cos c) — about 3% across the Dipper's 26 degrees), which is why the
  test states the claim as a CONSTANT RATIO rather than a particular scale:
  for each adjacent pair along a figure, drawn pixels over the catalogue's own
  angular separation, and one number must serve for all of them. That holds
  for any conformal projection without the test knowing which one is in use,
  and the stretched one fails it at a spread of 1.35 against an allowance of
  1.05.

  **The cheapest correctness check a star map has is that the celestial pole
  sits at the observer's latitude** — that is what latitude means, so a wrong
  spherical triangle, a wrong hour angle or the wrong branch of the `acos`
  that folds east onto west cannot land on 42.35 by accident. Polaris is
  0.736 degrees off the pole, so it is within that of the latitude; and its
  AZIMUTH bound is 0.736/cos(altitude) = 1.00 degrees, not 0.736, because
  azimuth is measured round a small circle. Getting the east/west branch wrong
  gives a sky that is mirrored, and every constellation in a mirrored sky is
  the right shape.

### A HEIGHT FLOOR ON A QUANTITY BAR DRAWS ZERO AS SOMETHING

- **A HEIGHT FLOOR ON A QUANTITY BAR DRAWS ZERO AS SOMETHING, and sixty-one of
  them are a RULER rather than a shape.** Measured 2026-08-05 in
  `MatrixNavigator.qml`, off the live tree.

  The strip is one bar per matrix column, its height the column's load, and it
  was `Math.max(2, Math.min(1, load / 3) * (root.height - 12))`. The floor
  looks like a safety rail and is a statement: an EMPTY column drew a 2px bar
  in the same colour family at the same baseline as a loaded one, so sixty-one
  columns read as an unbroken ruler with some taller ticks. A map of something
  bigger than the panel is asked *where in it am I* before it is asked
  anything else, and a ruler answers "everywhere". Zero has to draw as
  nothing; a `visible: load > 0` is the whole fix, and the floor then becomes
  unreachable — the smallest load a drawn bar can have is 1, which is a third
  of the lane — which is the right place for it.

  **The neighbour gap has to be a SHARE of the pitch, not a pixel count.** The
  bar was `pitch - 2` wide out of `width / 61` = 20.7px, a 90% duty cycle, so
  two adjacent loaded columns met with a 2px seam and drew as one 40px block.
  That is `PatchRibbon`'s own recorded failure at `px: 5` — "three adjacent lit
  columns draw as one 15px block and the badge stops being countable" —
  arriving in a different control by a different route, and the number of
  columns a patch touches is the first thing anybody counts off this strip.
  30% of the pitch clears it. A fixed 6px would be a third of a column on a
  narrower panel and a hairline on a wider one, and the modal decides the
  width.

  **AND THE NOTE THAT REPORTED IT NAMED THE WRONG CAUSE.** `TODO.md`'s matrix
  note 4 said "`patch_points.navigator()` returns sixty-one entries already, so
  the model is right and the QML is compressing." The QML was not compressing:
  a walk of the live tree — `probe.find_all` over the strip, then each bar's
  `x` and `width` — shows all sixty-one delegates at `index * pitch`,
  column 21 at column 21's position, which took one throwaway test to
  establish and would have taken an afternoon to "fix" a layout that was
  correct. A recorded diagnosis of a complaint nobody has fixed yet is a
  GUESS, and this repository's habit of trusting what is written down is
  exactly what makes that expensive. The complaint was right; measure before
  believing the note's account of why.

  **What this does not cover.** The strip has never been looked at on the
  panel — `render_ui.py` renders at rotation 0 and always antialiases, so the
  evidence for both halves is a rendered PNG and geometry read off the live
  items (`tests/test_matrix_editor.py`). The 30% gutter is a judgement made at
  1264px for 61 columns and is not a measured legibility threshold.
### A QT SIGNAL EMITTED ON THE RENDER THREAD CALLS PYTHON THERE

- **A QT SIGNAL EMITTED ON THE RENDER THREAD CALLS PYTHON THERE, AND THE
  DEADLOCK IT CAUSES HOLDS THE GIL, so a watchdog cannot fire either.**
  Measured 2026-08-05 while writing `scripts/probe_quick3d.py`, three
  separate hangs, all on the Pi.

  Under the threaded render loop `QQuickWindow.frameSwapped` is emitted on
  the RENDER thread, and a Python slot connected to it with no receiver
  object is invoked directly, there. Three arrangements wedged:
  `app.quit()` from that slot, with the GUI thread inside `blockedForSync`
  waiting on the render thread; `grabWindow()` from the GUI thread, which
  blocks on the render thread while the render thread waits to enter the
  slot; and finally the 3D scene alone under the plainest arrangement, where
  the identical flat control survived — a `View3D`'s extra render pass is
  enough to turn contention into a wedge.

  **Every one looked like nothing rather than like an error.** The process
  sat in `futex_do_wait` at 2–9% CPU with the right number of frames counted
  and no output at all, for 150 s, because the blocking call holds the GIL
  and no other Python thread — including a watchdog written for exactly this
  — can run to say so. `ps -o wchan` is what names it.

  **`afterAnimating` is the GUI thread and is the hook to use.** It fires
  once a frame, the count is the same, and nothing in the loop ever waits on
  the interpreter. **A Qt message handler is the same hazard by another
  door**: `qInstallMessageHandler` runs on whichever thread logged, so
  enabling `qt.scenegraph.time.renderloop` puts Python on the render thread
  three times a frame.

  **None of this is a fact about Qt Quick 3D**, and the probe's own docstring
  says so: the app connects no Python to a render-thread signal and installs
  its Qt bridge on the GUI thread. It is a fact about probes.

### VSYNC CANNOT BE DEFEATED FROM MESA, SO A FRAME INTERVAL ON THIS PANEL IS NOT A COST

- **VSYNC CANNOT BE DEFEATED FROM MESA, SO A FRAME INTERVAL ON THIS PANEL IS
  NOT A COST.** Measured 2026-08-05, `docs/QUICK3D_FEASIBILITY.md` §4.

  `vblank_mode=0` is Mesa's own switch and the V3D driver honours it —
  it prints *"default value of option vblank_mode overridden by
  environment"* — and Qt paces itself to 60 Hz regardless. Both a 3D scene
  and a flat 2D one read **16.00 ms mean** under it, under BOTH the threaded
  and the basic render loop. A scene costing 3 ms and a scene costing 15 ms
  are indistinguishable that way, which is how a piece can be at 90% of its
  budget and look identical to one at 20%.

  **The two currencies that do answer** are CPU milliseconds per frame
  summed across threads (`resource.getrusage`, wall-clocked over the
  measured window) and the LOAD AT WHICH THE INTERVAL LEAVES 16.7 ms —
  sweep the object count until 60 Hz breaks and the headroom is the answer.
  The second is the only one that speaks about the GPU at all.

  Also: **Qt 6.11's threaded render loop emits no `sync=/render=/swap=`
  summary in `qt.scenegraph.time.renderloop`** — only `polishAndSync`,
  `syncAndRender` and `Frame prepared` lines. The `render mean 1.80 ms,
  swap 13.35 ms` figure in `MoleculeSaver.qml` cannot be reproduced on this
  Qt and must not be compared with anything measured since.

### QT QUICK 3D DRAWS NOTHING UNDER QT_QPA_PLATFORM=offscreen

- **QT QUICK 3D DRAWS NOTHING UNDER `QT_QPA_PLATFORM=offscreen`, WHICH IS THE
  PLATFORM EVERY TOOL HERE USES.** Measured on the development Mac
  2026-08-05, immediately after installing `PySide6-Addons` 6.11.1 — which
  is the point: the installation succeeded and answered nothing.

  A `Window` holding a `View3D` with one `PrincipledMaterial` sphere, two
  lights and a `PerspectiveCamera`, loaded through `QQmlApplicationEngine`:

  | platform | loaded | QML warnings | distinct colours in the grab |
  |---|---|---|---|
  | `offscreen` | True | none | **1** |
  | `offscreen`, `QSG_RHI_BACKEND=metal` | True | none | **1** |
  | `offscreen`, `QSG_RHI=1` | True | none | **1** |
  | default (cocoa) | True | none | 187 |

  The offscreen platform selects Qt Quick's SOFTWARE backend, which is not
  QRhi-based, and `View3D` refuses rather than degrades:

  > *The Qt Quick scene is using a rendering method that is not based on
  > QRhi and a 3D graphics API. Qt Quick 3D is not functional in such an
  > environment. The View3D item is not going to display anything.*

  **THE FAILURE IS SHAPED LIKE A SUCCESS.** The engine reports `loaded:
  True`, `warnings` is empty, and the grab is a valid image of the right
  size. Every gate this repository uses to say a piece is on screen —
  `engine.warnings`, a non-None root object, an image that saved — passes.
  Only the pixel count says otherwise, which is the argument
  `test_offscale.py` already makes in a different key: **prefer a currency
  only the subject uses.** The one message goes to stderr, so a test
  capturing stdout never sees it.

  Neither environment variable overrides it, so this is a property of the
  PLATFORM PLUGIN and not a backend that can be selected. `render_ui.py:43`
  and `tests/conftest.py:32` both `os.environ.setdefault("QT_QPA_PLATFORM",
  "offscreen")` — `setdefault`, so the environment can override, which is
  the whole of the escape route.

  **What this does not cover.** Only macOS was tested; the Pi's app runs
  under X with real GL and is unaffected, and no offscreen-with-EGL path was
  tried there. Nothing here says what a windowed test run costs, or whether
  a `View3D` grabbed from a real cocoa window is stable enough to diff — the
  187 colours prove it drew, not that it drew the same thing twice.

  **THE ESCAPE ROUTE WAS BUILT, 2026-08-05** — and removed 2026-09-25, next
  paragraph. `tests/rhi.py` re-ran itself as
  a child process under a real platform plugin — cocoa or xcb — and
  `tests/test_screensaver_3d.py` asserted on what it measured. It FAILED rather
  than skips if that child cannot run, because a machine on which two
  screensaver pieces are untested has to be visible in the run. On macOS the
  child grabs 6,288 and 5,927 distinct colours where the parent grabs 1.
  `scripts/render_ui.py --platform auto` was the same door for a
  screenshot, and it counts the colours before it writes the file.

  **AND IT WENT WITH THE PIECES, 2026-09-25.** The molecule and the chain
  were removed on the owner's call, and `tests/rhi.py`,
  `tests/test_screensaver_3d.py` and `render_ui.py --platform` with them —
  `git log --diff-filter=D --name-only -- tests/rhi.py` finds them. The
  trap stands for anything 3D that comes back: the software backend is
  still what every tool here selects, and a `View3D` still draws nothing
  on it.

---


### AN INSTANCED Model DRAWS ONE OBJECT WHEN THE RHI CANNOT INSTANCE

- **AN INSTANCED `Model` DRAWS *ONE* OBJECT WHEN THE RHI CANNOT INSTANCE, AND
  DESKTOP OpenGL ON THIS PI CANNOT.** Measured on the board 2026-08-05, on
  the molecule screensaver piece the day it became Qt Quick 3D.

  The whole piece came back as **a single white cylinder filling the middle
  of the panel** — 150 distinct colours in the grab against the Mac's 8,555,
  with no QML warning, no Qt message, and every instance table correctly
  populated (checked: 13 destination spheres, 8 source spheres, 75 bond
  segments, 33 chain segments, every one of them with a real position, scale
  and colour). Qt Quick 3D does not refuse an instanced `Model` whose RHI has
  no instancing: it draws the mesh **once**, at the node's own transform, in
  the material's base colour. `#FFFFFF` at the rig's scale is exactly what
  was on screen.

  The cause is a version threshold, and both halves matter:

  | | |
  |---|---|
  | Mesa 25.0.7, V3D 4.2.14 | desktop **GL 3.1**, and **GLES 3.1** |
  | QRhi enables instancing at | desktop **GL 3.3**, or **GLES 3.0** |

  So the silicon can instance — `glDrawElementsInstanced` has been core since
  GL 3.1 — and Qt will not, because the threshold it checks for the desktop
  profile is two versions above what this board offers. **Asking for OpenGL
  ES on the same driver crosses a threshold that is far lower**, and that is
  the entire fix:

  ```
  desktop GL 3.1   molecule    150 colours, one white cylinder
  GLES 3.0         molecule  4,232 colours, the object
  ```

  `osmose/qt/graphics.py` sets the default `QSurfaceFormat` to OpenGL ES 3.0
  on Linux — the lowest version that buys instancing, so it survives a board
  with less — and does nothing on macOS, where Metal decides and the surface
  format is not consulted. `OSMOSE_GL=desktop` opts out.

  **IT HAS TO RUN BEFORE THE FIRST `QGuiApplication` IN THE PROCESS**, for
  the reason `registry.py` has to run before the first `QQmlEngine`: the
  format is read once, when the graphics context is created, and setting it
  afterwards is accepted and ignored. It runs AT IMPORT and
  `test_the_surface_format_is_chosen_BEFORE_the_application` reads the six
  files that build an application and fails if the import drifts below the
  line that makes one.

  **AND IT INVALIDATES A MEASUREMENT THIS REPOSITORY ALREADY BELIEVED.**
  `docs/QUICK3D_FEASIBILITY.md` §4 reported instanced scenes at a flat 3.1 ms
  of CPU a frame from 50 instances to 3,200 — *"the per-frame cost stops
  being a function of the patch at all"* — and every one of those runs was
  drawing one cylinder. **A flat line was the signature of the fault and read
  as the signature of the win.** The probe asks the pixel question with
  `--grab` and the cost question without it, in separate runs and by design
  (`grabWindow()` forces the basic render loop), and its own pixel judgement
  therefore never once saw an instanced frame. The general shape: **when a
  cost measurement comes back independent of the load, suspect that the load
  is not being drawn** — and ask both questions of the same configuration.

  **What this does not cover.** One board, one Mesa, one Qt. Nothing here
  says whether desktop GL 3.3 exists on any Pi (V3D's desktop GL is capped
  well below it on Mesa 25), nor whether the GLES path differs from the
  desktop one in anything but instancing — the 2D pages were not compared
  pixel for pixel across the two, only the 3D pieces were. And the fault was
  found on the SCREENSAVER; nothing else in this tree instances anything, so
  there is no second subject.

  **STATUS 2026-09-25: the one subject is gone** — the 3D pieces were
  removed — and `osmose/qt/graphics.py` still asks for GLES, as the
  configuration the panel has run since 2026-08-05. Whether to let desktop
  GL back is the pixel-for-pixel comparison above, still not taken;
  `TODO.md` carries it.

---


### FOUR THINGS NOW WANT THE HEADER'S ONE SLOT

- **FOUR THINGS NOW WANT THE HEADER'S ONE SLOT, AND THE ORDER IS BY WHAT A
  PERSON CAN ACT ON.** Written 2026-08-05, adding the REMOTE badge.

  One slot beside the wordmark is the whole design of that lane, and the
  reason is recorded two traps up: they were two separate items once, every
  message here is a different width, and PRESETS slid sideways every time the
  device drew breath. So a third claimant could not be *placed* — it had to be
  **ranked**.

  | claimant | how long it is up | what it means |
  |---|---|---|
  | `FAULT` | `FLASH_S` = 4 s | an EVENT, and it never comes back if it is missed |
  | `SCAN n/m` | ~20 minutes | a moving number somebody is watching |
  | `REMOTE` | until a client lets go | a STATE, still true in twenty minutes |
  | `READING` | ~1.4 s, recurring | comes back by itself, several times a minute |

  The SCAN case is the one that would have been got wrong by ranking on
  "importance": a countdown replaced by a steady word for the whole of a scan
  reads as a panel that has stopped.

  **The flash is the only one of the four that expires**, and that is what
  makes the ranking safe: every other claimant returns by itself the moment
  the one above it goes. `tests/test_remote_badge.py::test_a_FAULT_outranks_
  even_the_badge` asserts both halves — the badge goes, and the badge comes
  back after `Log.poll(FLASH_S + 1)`.

  It is expressed as three local bindings rather than one computed rank,
  because each reads on its own item and a rank property would have to be
  emitted from four places:

  ```qml
  activitySlot.visible: activity.text !== "" && !faultSlot.visible
                        && (Device.scanRunning || !remoteSlot.visible)
  remoteSlot.opacity:   (Remote.badge !== "" && !faultSlot.visible
                         && !Device.scanRunning) ? 1 : 0
  ```

  **The badge PERSISTS, which is its one real difference from the flash.**
  `Log.flashText` clears after four seconds because a fault is an event; this
  reports a state, and a state indicator that times out is a lie the moment it
  does — the remote client is still holding the instrument at second five.
  There is no `Timer` here and nothing expires it, so
  `test_a_frozen_surface_has_NOTHING_still_moving_in_it` has nothing to catch;
  the fade rides `Theme.easeExternal` like every other one on the surface.

  **And it is never drawn for `share`.** That mode changes nothing about the
  instrument and is the DEFAULT, so marking it would train the eye to ignore
  the badge — the failure mode of every indicator that is usually on.
  `Remote.badge` is `""` for `share`, and the emptiness is what hides it, so
  there is no second place the rule could be got wrong.

  The colour is the macro accent and not `Theme.alert`: a fault is wrong and
  this is merely true, and sharing the alert red would make a remote session
  read as a failure at a glance across a room — the only distance this badge
  is ever read at.

### A widget === STRING COMPARE IS A SECOND VOCABULARY THAT CAN FALL OUT OF STEP WITH THE FIRST

- **A `widget ===` STRING COMPARE IS A SECOND VOCABULARY THAT CAN FALL OUT OF
  STEP WITH THE FIRST.** Found live, 2026-08-06, building `widget: toggle` for
  the Playing/Voice merge.

  `ControlSlot.qml`'s dispatch (`model.widget === "toggle" ? toggle : ...`) is
  not the only place a `.qml` file asks what widget a row is. `PatchDetail.
  readingFor()` does too, and for a real reason: an option-based control's
  READING is its option's LABEL ("Preset Sets"), never the raw device number
  ("0") the numeric branch below it produces — and the function had exactly
  one way to tell the two apart, `p.widget === "segmented"`.

  `mono_switch` and `preserve_bend` moving to `widget: "toggle"` changed
  nothing about `options`, `matches` or which `Theme.optionIndex` reads them —
  the whole point of the widget, stated in `loader.py`'s own comment, is that
  a toggle is a segmented control's DATA with a different drawing. But the
  string `"toggle"` is not the string `"segmented"`, so `readingFor()`'s
  `if` fell straight through to the numeric branch, and the patch detail's
  "BEND & PEDALS" summary read `On Preset Load` `0` where the live control two
  panels away read `PRESET SETS`. Nothing crashed, no test failed until one
  was written to look — a `render_ui.py --detail` screenshot is what caught
  it, by eye, comparing the summary against the tab.

  **`grep -rn '=== "segmented"'` is what finds every such site** — this
  project had exactly one, and it is fixed to read `p.widget === "segmented"
  || p.widget === "toggle"` with a comment explaining why the two travel
  together. `loader.DISCRETE_WIDGETS = {"segmented", "toggle"}` is the ONE
  Python-side list that already knows the two share a rule (defaulting,
  option-count validation, the "value nobody named" refusal); nothing makes a
  QML string literal consult it, so a THIRD discrete widget would need the
  same grep run again by hand.

## Touch and rotation

### DragHandler.translation is in SCENE coordinates — never use it here

- **`DragHandler.translation` is in SCENE coordinates — never use it here.** The
  surface is turned 270°, so scene Y is what you see as horizontal. Use
  `centroid.position - centroid.pressPosition`. Do not add `xAxis.enabled: false`
  either; those axes are scene axes too.

### A modal must DISABLE what is behind it, not merely cover it

- **A modal must DISABLE what is behind it, not merely cover it.** A `MouseArea`
  above a `TapHandler` does not stop it. `enabled: false` does. Qt Quick
  Controls' `Popup { modal: true }` has the identical hole.

### A TapHandler.gesturePolicy that takes an EXCLUSIVE grab makes a handler on…

- **A `TapHandler.gesturePolicy` that takes an EXCLUSIVE grab makes a handler on
  top fire the one underneath as well.** `WithinBounds` and `ReleaseWithinBounds`
  both do; measured, tapping the browser's star then *also* recalled the preset.
  Only the default `DragThreshold` takes a passive grab and yields. It is also
  the only one a `Flickable` can steal from cleanly, so it is what lets a flick
  through a long list scroll instead of activating whatever it started on. The
  cost is that any travel past `startDragDistance` (10px) cancels the tap.

### PointHandler is how to know a finger is down without taking it

- **`PointHandler` is how to know a finger is down without taking it.** It only
  ever takes a passive grab, so it can watch an area without stealing the tap
  below or the flick around it — which `Flickable.moving` cannot tell you,
  because a resting thumb moves nothing.

### A popup must be parented INSIDE the surface

- **A popup must be parented INSIDE the surface**, never to
  `Window.contentItem`, or it is laid out in the unrotated frame.

### Do not put Option "Rotate" back in xorg.conf

- **Do not put `Option "Rotate"` back in xorg.conf.** It forces a shadow
  framebuffer, disables page flipping, and tears.

- **...and the price of that is that `/dev/fb0` IS NOT THE PANEL.** X runs the
  modesetting driver and scans out its own DRM buffers, so the legacy
  framebuffer is a stale view left over from the console — `md5sum /dev/fb0`
  twice, three seconds apart, with the surface animating, returns the same
  digest. It reads as a plausible mostly-black screenshot rather than as an
  error, which is what makes it worth writing down. **There is no way to
  screenshot the running panel over ssh** without installing an X client the
  appliance does not have. Anything that has to be confirmed remotely has to
  be confirmed from the log instead — which is why the sync line counts patch
  points.

### Touch is genuine multitouch protocol B

- Touch is genuine multitouch protocol B, so single-touch behaviour is always a
  userspace bug, never the panel.

---

## Layout and fonts

### Fonts are layout

- **Fonts are layout.** Every width budget was measured against **Piboto
  Condensed**; without it the panel comes up overlapping and elided, with no
  error anywhere. A Lite image does not have it.

### render_ui.py RESOLVES FONTS PER MACHINE, so a render taken on the Mac is not evidence about the panel

`render_ui.py` calls `osmose.qt.config.resolve_all()` — the real resolution,
against whatever fonts the machine running it happens to have. The dev Mac has
DIN Condensed and the Pi has Piboto Condensed, and they are not the same
width: `F#4` measures **18.9px** on the Mac and **25.6px** on the panel at the
same 17px, 35% wider.

**Measured 2026-09-18, after three rounds of a type problem had been argued
from Mac renders.** The owner kept reporting that two note labels ran together
and the pictures kept showing a comfortable gap. Both were right about
different machines. The renders were not wrong — they were of a different
panel.

Two things came out of it:

**`deploy/fonts/` is the fix, and it did not exist.** `config.py` has carried
`load_bundled()` and a comment about IBM Plex winning on a Lite image for as
long as anyone can tell, registering nothing, because the directory was never
created. A face in there is registered before anything is resolved, so both
machines draw the identical file and a Mac render becomes evidence again.
`test_the_narrow_face_is_SHIPPED_not_merely_preferred` is the gate: whatever
`NARROW_FACES` leads with must actually be in the bundle. **A preference list
whose leader is installed nowhere is not a choice, it is a comment.**

**`render_ui.py` runs on the Pi.** It needs no display —
`QT_QPA_PLATFORM=offscreen ./.venv/bin/python3 scripts/render_ui.py
--out /tmp/piui` over ssh, then read the PNG back. That is the only way to see
a face this tree does NOT bundle, and it is what finally showed the real
crowding.

**And compare faces at EQUAL CAP HEIGHT, never at one pixel size.** A face that
is narrow because it draws small is not narrower. Normalising to the incumbent
cap height is what ranked eight candidates honestly and what showed that Arial
Narrow — asked for by name — is 6% narrower than Piboto on `F#4` but 2% WIDER
on `G4`, i.e. 2.7% on the pair rather than the 6% the sharp alone suggests.

### Nothing on screen says when a budget stops being met

- **Nothing on screen says when a budget stops being met** — the last tab simply
  leaves the panel, the last row of a column is simply not drawn. Tests assert
  the tab strip, the FX row and the preset panel column. The preset panel has
  **no spare row**: as measured 2026-11-23, 10 for the patch badge, two rows of
  84 and 88 (the tag strip's chips 88 tall) and 8 of spacing, in 190 — **0 to
  spare**. Everything
  added there has to be taken from something, and the tag lane is where it
  comes from: a chip's tap target is bounded by its WIDTH, so height is the one
  dimension with slack. `measure_panel.py` reports the sum,
  `test_the_panel_fits_its_190px` fails on it.

  **THE NUMBERS ABOVE WERE WRONG IN THREE DIFFERENT WAYS IN ONE SECTION**, and
  the audit of 2026-08-02 caught it: this said 8 for a badge the QML sets to 10
  and *six to spare* where the arithmetic gives four, eight lines above a
  sentence saying the badge is *two pixels taller (10)*, and beside a Pi figure
  of *185 of 190*. `PresetPanel.qml` repeated the 8 as well. **The cause is
  worth more than the correction**: `measure_panel.py` is one of the two things
  named as reporting this budget and it had raised `ModuleNotFoundError` since
  B7 — it still resolved through `tests/` — so the only number anybody could
  actually obtain was the one nobody could run. Repaired 2026-08-03, when it
  said 186 of 190, 4 spare, with the chips at 32.2px since the PATCH button's
  lane moved off the column. **On 2026-11-23 it says 190 of 190, 0 spare** —
  on the saved-settings branch AND on its base (40fcf6b9), so the split ★|`+`
  row did not spend those four; the figure had gone stale before it, which is
  this section's lesson a second time.

### THE ACTIVITY LANE'S 425 PIXELS ARE v2 BEING RIGHT

- **THE ACTIVITY LANE'S 425 PIXELS ARE v2 BEING RIGHT, and that took a week to
  connect up.** `--compare surface --page fx --scan running` differs by 425
  pixels outside the preset panel, in a rounded outline at x 124-218, y 11-40 —
  which read as a mystery worth chasing and is not one: **v1's lane is
  `height: 26` hard-coded, under the 28px finger minimum**, and v2's is 30. It
  is the same control this file already records as having escaped the press
  sweep for its whole existence (`visible: text !== ""`, so an idle fixture
  leaves it out of the tree walk entirely) and as having been
  `color: "transparent"` behind that. The fix landed; nobody joined it to the
  pixel count. **Before chasing a non-zero region, check whether v2 is the side
  that is correct** — it has been twice now, here and on the browser's 590.

### THE PANEL'S PIXEL GATE IS DELIBERATELY BROKEN AS OF 2026-08-02

- **THE PANEL'S PIXEL GATE IS DELIBERATELY BROKEN AS OF 2026-08-02**, and it is
  the first intentional divergence from v1. The patch badge was widened to two
  device pixels a stripe (122 across) and two pixels taller (10), by request —
  so `--compare panel` is **12.32%**, not 0. Most of that is not the badge: it
  is the name, the credit and the tag lane all sitting 2px lower. Everything
  else on the surface still gates at 0, and a NEW non-zero region is still a
  fault until somebody says otherwise.

### PatchRibbon.barHeight is separate from px for a reason

- **`PatchRibbon.barHeight` is separate from `px` for a reason.** It was
  `implicitHeight: 8 * px`, so widening the stripes to 2 doubled the badge to 16
  tall as well — which the preset panel cannot pay for, since the column has six
  spare pixels in 190. The two dimensions do different jobs: WIDTH is how
  countable the stripes are, HEIGHT is only how easy the band is to see.

### A 1px stripe that antialiases is a 2px grey one

- **A 1px stripe that antialiases is a 2px grey one.** The patch badge was 61
  stripes at one device pixel each and is now 2px: `px` is an INTEGER
  scale, and at a fractional one Qt lays the rectangles on half-pixel
  boundaries and the renderer blends each across two columns. Scaling it up is
  no better for a different reason — at 5px, three adjacent lit columns draw as
  one 15px block and the badge reads as regions rather than as something
  countable, which is the whole reason to draw it. `render_ui.py` rasterises
  with QPainter and always antialiases, so every screenshot shows it softer
  than the panel does. Do not chase that in the QML.

### A MODAL'S CONTENT IS NOT ITS PANEL HEIGHT

- **A MODAL'S CONTENT IS NOT ITS PANEL HEIGHT**, and this has now cost three
  layouts. `Modal` insets its body, so the patch detail's panel gives its
  content less — which `core/matrix_view.py` records discovering when it lost
  the foot of every column, and which the matrix editor's first draft
  rediscovered by drawing the selected-point band straight over the last row of
  the grid it describes. **Neither fails**: the QML clips and the band is
  opaque, so the symptom is a row that is simply not there.

  **As of 2026-08-03 the numbers are 1272x392, the DETAIL's insets 4/4/4,
  content 1264x384, and the band is `384 - 52 hero - 8 margins = 324`** — the
  provenance footer's 15px became the INFO view, the insets went 14/18/22 →
  8/8/12 → 4/4 for this one modal ("remove the extra padding on that modal";
  the titled modals keep 8/12), and the panel grew ten pixels. That bought
  `VISIBLE_ROWS` 6 → 7, then 7 → 8 from the interaction redesign spending the
  band differently (selected-point band 67 → 34, column header 15 → 20), and
  `matrix_view.COLUMN_HEIGHT` 263 → 304 → 312. The reclaimed vertical inset
  went to the band, 34 → 42 with 36px buttons, so the same 324 pays for
  28 + 20 + 224 + 5 + 5 + 42. **While PICKING the hero and navigator collapse
  and the palette's eight rows share 309px — 38 a swatch.** `test_design.py`
  holds the expressions and
  `test_the_grid_RENDERS_the_rows_the_budget_pays_for` holds the pixels.

  **THE INSETS ARE NAMED PROPERTIES AND NO LONGER READONLY** — the detail
  overrides them at its instantiation, which is exactly the kind of loosening
  that needs its own pin: two Python modules derive their budgets from these
  numbers IN PROSE, in files that cannot see the QML, and a third modal could
  now quietly override them with nothing comparing it. `test_design.py`
  compares BOTH homes — the defaults in `Modal.qml` and the override in
  `AppShell.qml`.

  **THE MODAL ITSELF IS GONE (a page, 2026-08-06; its own top-level window,
  2026-08-07), AND `VISIBLE_ROWS` KEPT MOVING WITH IT: 8 → 9, 2026-08-07.**
  The matrix window's own declutter (`docs/superpowers/specs/archive/2026-08-07-
  matrix-window-declutter-design.md`) shrank `MatrixPage.qml`'s header
  52 → 36px and grew `MatrixEditor.qml`'s own SOURCE column header 20 →
  28px for a new ADD chip — net +8px, landing on the grid as a ninth row
  with zero slack (252px, MEASURED against the live tree, not merely
  computed). The numbers above (1272x392, insets, 324) describe an
  arrangement that no longer exists; `patch_points.VISIBLE_ROWS`'s own
  comment and the design document carry the current arithmetic forward.

- **...and THE PANEL ITSELF WAS 382 OF THE 392 EVERYTHING SAYS, because the
  clamp could not honour the request.** `Modal` sizes its panel `min(request,
  window - margin)` and the margin was `Theme.gap * 2` = 18 — so the patch
  detail's 1272x392, asked for on 2026-08-03 with *"four pixels of chassis on
  every side"*, silently rendered at the 1244x382 it replaced. Every number in
  the paragraph above was therefore 10px short ON SCREEN: the grid drew 186 of
  its 196, the seventh source row the redesign paid for was clipped to 18 of
  its 28px, and the press sweep read the rows below the fold as inert
  controls. `test_design.py` held throughout, because it starts from
  `panel = 392` as a GIVEN and proves literals against literals — a literal
  test can never say the literals reach the pixels. MEASURED 2026-08-03,
  `scripts/probe_grid_geometry.py`. The margin is a named `Modal.edge`
  (4) now, `test_design.py` pins `392 + 2*edge <= 400`, and
  `test_matrix_editor.test_the_grid_RENDERS_the_rows_the_budget_pays_for`
  reads the grid's height off the live tree — the assertion that fails at 186
  and passes at 196.

- **...and CHANGING A BUDGET BREAKS THE TEST THAT PROVED THE OLD ONE, in a way
  that reads as success.** `test_nothing_is_dropped_silently` drops nothing at
  `COLUMN_HEIGHT` 304 — the whole named table fits — so it passed its own
  assertion vacuously the moment the modal grew. The test is about the packer
  REPORTING what it could not place, and that has to be PROVOKED rather than
  waited for; its input is overstuffed deliberately now. Same shape as
  `test_a_group_with_nothing_reported_does_not_render`: **an assertion about a
  condition dies quietly when the condition stops being reachable.**

### The Pi measures text differently from the Mac

- **The Pi measures text differently from the Mac.** Prefer a fixed `Grid` with
  a computed column count over a `Flow`, and fixed row heights over derived ones.
