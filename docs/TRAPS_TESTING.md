# Traps — testing

Everything here cost real time to find. It was one list in `CLAUDE.md`
until 2026-08-04, when that file reached 3,960 lines; the RULE for each
of these still lives there, one to three lines with a pointer to the
heading below. **This file is the evidence** — what was measured, when,
against which firmware, and what the measurement does not cover.

30 traps. `CLAUDE.md` § Traps is the index.

---

## Testing

### settle() pumps events but does not advance the WALL CLOCK

- **`settle()` pumps events but does not advance the WALL CLOCK**, so anything
  driven by a `QTimer` renders at t=0. `run_for()` sleeps.

- **...and `processEvents()` does not run Qt's POLISH phase either**, which is
  where a positioner lays out. A `Row` whose delegates were just created reports
  height 0 with eleven visible 108px children inside it. Whether polish had
  happened depended on what else in the suite had built a QML engine first, so
  `test_preset_panel` measured an empty panel — failing in the suite and passing
  alone. `run_for()` fixes it; a test that only ever passes in isolation is
  telling you this.

### The tag chips escaped the press sweep for their whole existence

- **The tag chips escaped the press sweep for their whole existence.** The sweep
  walks the tree for ENABLED handlers, and conftest's preset carries no tags, so
  the chips render empty with their handlers off and are never counted. They sat
  under the 28px finger minimum the whole time. A sweep only covers what the
  fixture actually populates.

- **...and so did the activity lane, for the same reason, and it is worse.** It
  is `visible: text !== ""`, the fixture's device is present and idle, so the
  slot is EMPTY and out of the tree walk entirely — and behind that it was
  **26px tall with `color: "transparent"` hard-coded**, a control that is both
  too small to hit and identical under a finger. Found only when v2's sweep put
  the surface into a state that renders it. **Before trusting a sweep, ask what
  the fixture leaves invisible.**

### A press sweep must restore the PAGE between presses, not just the modals

- **A press sweep must restore the PAGE between presses, not just the modals.**
  The first tab it reaches is PRESETS; tapping it opens the browser, and the
  header is `visible: !browsing` — so every target after it sits on an
  invisible item that receives no input, `handler.pressed` is False throughout,
  and all of them report as inert. Seven false failures from one real tap.

### A page-swapping control INSIDE a scoped press sweep starves the rest of it

- **A page-swapping control living INSIDE a scoped press sweep's own subtree
  starves the walk of everything after it, not just of itself.**
  `test_every_target_on_the_matrix_editor_REACTS_to_being_pressed` scopes to
  `detailPointsBand` and re-walks it every round for exactly 250 rounds. The
  MODULES toggle (`docs/superpowers/specs/2026-08-05-modular-matrix-editor-
  design.md`, removed 2026-08-11 with MODULES; git history) sat inside that band, per the design doc's own "a toggle
  alongside the existing grid" — and pressing it swaps the WHOLE band for
  `MatrixModules`, a subtree with maybe a tenth of the grid's own target
  count. The sweep does not error or hang: it keeps discovering targets, keeps
  incrementing `pressed`, and keeps passing its own internal invariants —
  it just spends most of its 250 rounds sweeping the wrong page, and the
  `pressed >= 2 + WINDOW * VISIBLE_ROWS` floor fails by exactly the shortfall
  (98 expected, 93 counted). The existing "restore the page every round"
  pattern (`matrix.select(*spare)` for a lost selection, a second `select`
  for a pending tap-open) already had the right shape for this; it needed one
  more line — `if matrix.modulesMode: matrix.toggleModules()`, checked FIRST,
  same as the others — not a redesign. Any future control on this page that
  changes what `detailPointsBand` shows needs the identical restore, or the
  floor silently starts failing for a page nobody thinks to suspect.

### A test that presses real things changes real state

- **A test that presses real things changes real state.** Pressing the preset
  panel opens a modal that disables everything else; pressing a tab rebuilds the
  page under the iteration. Restore between presses, and assert how many targets
  were *actually* reached.

### Prefer a sweep to a list

- **Prefer a sweep to a list.** `test_press.py` walks the tree, so a new inert
  control fails it without anyone remembering to add a case.

### Fixtures must set deviceSeen

- **Fixtures must set `deviceSeen`.** The surface disables its controls when the
  instrument is missing, so a fixture that leaves it False tests a dead panel.
  `conftest.build_surface()` does it; use that rather than a ninth copy.

### AN EMPTY LIBRARY IS A DEAD BROWSER, and every sweep passes over it in silence

- **AN EMPTY LIBRARY IS A DEAD BROWSER, and every sweep passes over it in
  silence.** `Library.filterGroups` carries only codes some preset in THIS
  library actually has, so a fixture with no presets offers no filter menus at
  all — no rows, no chips, no targets — and every count, every sweep and every
  registry check holds against a browser that is not there. It is the tag-chip
  trap one level up: there the fixture's preset carried no tags, here the
  fixture's library carries no presets. `tests/surface.py` seeds
  `SAMPLE_LIBRARY` into every v2 surface for the same reason it sets
  `deviceSeen`, and it is a SPREAD — one Category, one Type, two Characters,
  one favourite and one addressless row — because twelve presets of one group
  would silently make every menu test a test of one menu.

- **...AND THE THIRD PLACE IT APPEARED IS THE PATCH.** The fixture's preset
  carried no tags, then the fixture's library carried no presets, and then the
  fixture's preset carried no PATCH — and `Matrix.grid` draws the rows the
  preset USES, so an empty patch renders a grid with no rows, no cells and no
  tap targets. Every sweep, every count and every registry check would have
  held against an editor that was not there. `tests/surface.py` seeds the
  committed capture's 25 patch points into every surface and `render_ui.py`
  does the same, both followed by `Matrix.reopen()` — **without which the
  window sits at column 0, where this preset has nothing, and a fully patched
  preset renders twelve empty columns.** The general shape has not changed:
  ask what the fixture leaves invisible, and read `wiring.adopt()` beside
  whatever builds the fixture.

- **...AND THE FOURTH IS AN ADDRESS, WHICH IS THE ONE THAT COST THE MOST.**
  `tests/surface.py` set no slot, so `CurrentPreset.canRestore` was False, so
  RESTORE's `TapHandler` was `enabled: false` — and `tap_targets` walks for
  ENABLED handlers. **The sweep stepped over the one broken control on the
  page**: `AppShell` called `Library.recall`, which has never existed, from B5
  until 2026-08-03. Every press threw `TypeError: Property 'recall' of object
  Library is not a function` into `~/.xsession-errors` and abandoned the
  handler on its FIRST line, which is why the modal did not even shut, and why
  the fault looked identical from all three views — the footer is shared. The
  new shape to watch for: **a control whose ENABLEMENT hangs off a field the
  fixture leaves unset is invisible to a sweep in exactly the way an empty
  library and an untagged preset were.**

- **...and A REACHABILITY SWEEP ASKS WHETHER A CONTROL ANSWERS, NEVER WHAT THE
  ANSWER WAS.** `test_the_patch_detail_answers_a_finger_everywhere_it_offers
  _one` finds `detailRestore` in the tree and stops there, which is the whole
  of what a sweep is for and is not a substitute for asserting the EFFECT. Both
  ends are needed: the sweep catches the control nobody remembered to add a
  case for, and a named test catches the one that answers with a TypeError.

- **...AND THE FIFTH IS A STATE RATHER THAN A FIXTURE.** The matrix editor's
  value palette is a STATE of that page — it replaces the grid's rectangle
  rather than being a page of its own — so every count, every finger
  measurement and every press check ran against a grid the palette was about to
  swap for seventy-two different targets, and none of them ran against it.
  **The cheap defence is a FLOOR rather than `assert inside`**: the band
  beneath carries six targets in either state, so a palette that rendered
  nothing at all would still hand the sweep a non-empty list and the whole
  measurement would hold against a page that is not there. Measured: 97 targets
  over the grid, 79 over the palette.

### EVERY FIXTURE DIVERGENCE FROM WHAT THE WIRING DOES ARRIVES AS A LAYOUT FAULT

- **EVERY FIXTURE DIVERGENCE FROM WHAT THE WIRING DOES ARRIVES AS A LAYOUT
  FAULT.** Six now, all in `render_ui.py`: the macro spread (9.44%), the two
  slot counts, v1's empty library (78.82%), v1's modals never being opened
  (70.66%), at B5 the preset's ADDRESS and the fixture's CONTROL TEXT — those
  five found by the pixel gate reporting a percentage — and, 2026-08-03, the
  demo spread applying RAW 7-bit values to the now-14-bit macros, found by
  the eye because the gate is gone: all six hubs read ≤ 0.7% with their arcs
  empty, a state a real dump would put the whole bay in only for a preset
  parked at the floor. The spread is scaled to each parameter's own range
  now, which for a 14-bit macro is exactly a dump's `msb << 7` and for a
  7-bit control at (0, 127) is byte-identical to what it always did — and
  `transpose` (36..84) stops being handed out-of-range values to clamp. The address only a store can supply —
  `wiring._locate` does it in the running app — so without it the patch detail
  read `not in the database` beside a greyed-out RESTORE against v1's
  `bank 33 · preset 126`, which looks like a binding that failed. The control
  text is overridden on both sides from **one** constant, because the committed
  capture is of a different preset from the one the fixture names and the
  footer's right-hand text elides from the MIDDLE against whatever room the
  provenance line leaves — so a one-character difference moves 200px of 6px
  grey type. **Anything the wiring does, a hand-driven fixture must do too**,
  and the way to find the next one is to read `wiring.adopt()` beside
  `build_v2()`.

### A GITIGNORED DATABASE IS AN EMPTY ONE IN A WORKTREE

- **A GITIGNORED DATABASE IS AN EMPTY ONE IN A WORKTREE**, and an empty library
  is a dead browser that every sweep passes over in silence. v1's `DB_PATH` was
  `REPO_ROOT / "preset_database.db"`, and REPO_ROOT is the WORKTREE — which
  made the browser gate report 78.82% with the empty side being the one that
  was supposed to be right. `render_ui.py` loads the tracked JSON export into
  an in-memory store for exactly this reason, and that is still the rule:
  **never point `OSMOSE_DB_URL` at the real file from a script.**

### A two-preset fixture cannot test anything about scrolling

- **A two-preset fixture cannot test anything about scrolling.** `filterGroups`
  carries only the codes some preset in the library actually has, so with two
  presets every filter menu is two rows and fits — which is correct behaviour
  and silently turns "does the hint appear" into a test of nothing.
  `test_filters.browsing_a_library` seeds enough to overflow.

### pyflakes cannot see uses inside QTest call chains

- **pyflakes cannot see uses inside `QTest` call chains.** Pruning "unused"
  imports on its word broke 30 tests.

### render_ui.py renders at rotation 0 and rasterises with QPainter

- `render_ui.py` renders at rotation 0 and rasterises with QPainter, so it can
  never show a rotation bug and always antialiases.

- **...and THE SCREENSAVERS ARE CLEARED AT 270°, by the only method available.**
  Every screensaver change of 2026-08-03 — the molecule's travel, breathe, drag
  and ×1.75 nodes, aurora's re-derived geometry, the random cycle — was
  verified at rotation 0 and therefore could not be verified at all on the axis
  the panel actually runs. **Looked at on the panel by the owner after the
  2.2.0+96 deploy: no rotation fault visible in the savers.** That is the only
  kind of evidence there is for this, since there is no way to screenshot the
  running panel over ssh, and it is worth writing down because the alternative
  is repeating the caveat for ever.

  **SCOPED TO WHAT WAS LOOKED AT.** It says the SAVERS, on ONE occasion, by
  eye. It says nothing about the surface pages, where the day's other work
  landed — the KEYS voice lane on the arp page, the device menu's INSTRUMENT
  line, the 14-bit gain rail and split readout are all still rotation-0
  evidence only. An observation covers what was observed, and a screensaver
  is drawn by different code from a control row.

### A SCRIPT MUST IMPORT QQuickWindow ITSELF, or it measures nothing

- **A SCRIPT MUST IMPORT `QQuickWindow` ITSELF, or it measures nothing.**
  shiboken picks the Python wrapper for a C++ object from the most derived type
  it has SEEN, so with `QQuickWindow` unimported `rootObjects()[0]` comes back
  as a plain `QWindow` — no `contentItem()`, no `childItems()` — and every
  lookup answers None. `measure_panel.py` then reports *the preset panel column
  is not in the tree* while the QML has loaded perfectly and the item is on
  screen. **Under pytest it never reproduces**, because something else in the
  suite has always imported it first, which is what makes this a script-only
  fault. `render_ui.py` carries the import at module scope with the same note.

### AN APPLICATION-WIDE EVENT FILTER IS A GLOBAL COST THAT OUTLIVES ITS OWNER

- **AN APPLICATION-WIDE EVENT FILTER IS A GLOBAL COST THAT OUTLIVES ITS OWNER.**
  Qt consults every installed filter, in order, for EVERY event — ~0.9
  microseconds each, measured — and drops one only when the object is
  DESTROYED, which for a parented QObject under a test suite is late or never.
  The v2 suite builds several hundred surfaces and went from **47 s to 157 s**
  the moment `IdlePolicy` existed, with all 1,270 tests passing: a slowdown and
  not a failure, which is the kind of regression nobody bisects. So the
  lifetime is explicit — `Shell.close_policies()`, called from `aboutToQuit`
  and from both test harnesses — and a test asserts the filter really is gone
  rather than that `close()` was called.

### "THE PICTURE CHANGED" CAN BE TRUE FOR A DETAIL AND FALSE FOR THE POINT

- **"THE PICTURE CHANGED" CAN BE TRUE FOR A DETAIL AND FALSE FOR THE POINT.**
  A pixel gate is only as good as the currency it counts, and the obvious
  currency here was misleading. `ScaleSelect` at an unnamed value drew the
  caliper on the wrong option — and did NOT render byte-identically to that
  option, because at `index < 0` nothing is `active`, so the option's label
  went dim. A whole-image comparison of "8 against 0" therefore **passes
  against the fault**, satisfied by 12px of grey type, while the instrument the
  eye actually reads is still bracketing the wrong answer. `tests/test_offscale.py`
  counts ACCENT pixels in the tile instead: the caliper is the only thing on a
  scale drawn in the accent, so "is there a caliper anywhere" is one number and
  cannot be settled by a label. **Before trusting a render diff, ask what ELSE
  moves when the thing you care about does** — and prefer a currency only the
  subject is denominated in.

### A GENERATOR'S --check IS ONLY A PROOF IF SOMETHING RUNS IT

- **A GENERATOR'S `--check` IS ONLY A PROOF IF SOMETHING RUNS IT, and
  `tests/test_design.py` was deleted with v1's suite at B7.** `gen_hues.py`'s
  own docstring has said "`--check` is the proof, and tests/test_design.py runs
  it" throughout — so every colour table in `Theme.qml` was unpoliced for as
  long as nobody thought to type the command, and nothing anywhere said so.
  What surfaced it was adding four tag codes: the generator knew them,
  `Theme.qml` did not, and the codes would have rendered in the unknown-tag
  fallback grey — which is a plausible-looking colour, not an error. The file
  is back. **When a suite is deleted, the things OTHER files claim it does are
  deleted with it silently**; `grep -rn` for the deleted path is what finds
  them.

- **...AND IT HAPPENED A THIRD TIME, TO `test_press.py`.** Added 2026-07-29,
  deleted with v1's suite at B7, and named as the gate by FIVE files —
  `CLAUDE.md`, `AppShell.qml`, `ScrollHint.qml`, `UI_DESIGN.md` and
  `THEORY_OF_OPERATION.md` — for the whole time it did not exist. **The rule
  above was already written and the grep was not run**, which is the part worth
  noticing: a trap that names the check does not perform it. Restored
  2026-08-03 as a sweep over all nine pages, and it found **nine inert
  controls** on its first run — the browser's entire chrome (close, favourites,
  search, three filter buttons) and the arp page's START/STOP, which is the
  control that starts the clock. What was missing was never the per-panel
  sweeps, which exist and pass; it was the one that walks every ARRANGEMENT.

- **...and A REACHABILITY SWEEP AND A REACTION SWEEP ARE DIFFERENT QUESTIONS.**
  `test_modals.py` finds `detailRestore` in the tree and stops there — which is
  the whole of what a reachability sweep is for, and is not a substitute for
  asserting the EFFECT. RESTORE answered every finger for months by raising a
  `TypeError`.

### freeze_animations ZEROES DURATIONS AND CANNOT REACH A Timer

- **`freeze_animations` ZEROES DURATIONS AND CANNOT REACH A `Timer`.** The beat
  dot's resting pulse is a repeating `Timer`, so it went on restarting through
  every screenshot and every frozen test, and the grab caught the dot at
  whatever phase the wall clock happened to hold. It made the Stage B render
  gate non-deterministic **in the way that hides from the obvious check**:
  `--compare header --page playing` alone is 0 pixels, and the same page inside
  a full eight-page run is 77, because by then the two surfaces have been alive
  for different lengths of time and their pulses have drifted apart — the
  brighter side even flips between pages. A gate that passes when you check it
  and fails when somebody runs the whole thing is worse than no gate. The timer
  is now gated on `Theme.easeExternal > 0`, **in BOTH Themes**: v1's QML is what
  `--compare` renders on the other side, so freezing one surface alone turns an
  occasional difference into a permanent one.
  `test_a_frozen_surface_has_NOTHING_still_moving_in_it` asserts no timer
  anywhere is running rather than naming this one, so the next one fails too.

- **...AND IT CANNOT REACH A LOCAL `duration` EITHER, which is the same trap in
  a second place.** The offline notice's headline pulses through a
  `SequentialAnimation on opacity` whose duration is `property int period: 1000`
  — a local constant, not one of the three `Theme.ease*` values freezing zeroes
  — so two surfaces built moments apart held different phases of the same
  one-second fade and `--compare --offline` reported ~3,800 pixels of a 40px
  headline, moving between runs. Gated on `Theme.easeExternal > 0` in BOTH
  surfaces' copies, as the beat dot is. The test now walks **animations as well
  as timers, in four states rather than one** — resting, offline, dim, saver —
  because the notice is `visible: shown` and the fixture's instrument is
  present, so with one state checked the animation is not in the tree walk at
  all and the whole assertion holds against something that is not there. That
  is the tag-chip trap one level up. **The screensaver is exempt, by subtree,
  and is the only thing that is**: it exists because a panel with no backlight
  control and no DPMS is a burnt-in one, so "keeps moving" is the entire
  mitigation — and the price, stated rather than discovered, is that **there is
  no pixel gate on the savers and there cannot be one**.

### ruff check ... | tail -1 REPORTS SUCCESS FOR A FAILING RUN

- **`ruff check ... | tail -1` REPORTS SUCCESS FOR A FAILING RUN, and it beat
  the gate this project added the same day.** A failing ruff run ends with
  `No fixes available (1 hidden fix can be enabled with the --unsafe-fixes
  option)` — a hint about a FLAG, not a verdict — and `Found 1 error` is the
  line ABOVE it. Piping to `tail -1` therefore prints something that reads
  exactly like "nothing to do". Measured 2026-08-03: an unused variable was
  committed, `tail -1` was read as clean four separate times, and the tree was
  **DEPLOYED TWICE** with `tests/test_lint.py` failing — the gate written that
  afternoon precisely to stop this, working perfectly, and never run because
  the cheaper check had already said yes.

  A clean run prints `All checks passed!` and nothing else, so `tail -1` is
  right exactly when it does not matter. **Read the EXIT CODE** (`ruff check
  ...; echo $?`) or take more than one line — and note the general form, which
  is the same one `grep | head` has in this file already: *a truncation that
  keeps the LAST line of a tool's output is keeping the part least likely to
  carry the verdict.* Tools put summaries at the end and errors before them.

### A TEST THAT SKIPS ITSELF IS THE SAME OBJECT AS A TEST THAT DOES NOT EXIST

- **A TEST THAT SKIPS ITSELF IS THE SAME OBJECT AS A TEST THAT DOES NOT
  EXIST, and `tests/test_lint.py` nearly was one on its first run.** It looks
  for ruff with `shutil.which` and skips cleanly when there is none, which is
  right — ruff is in the `dev` extra and not in `requirements.txt`, so a tree
  that can run the surface may legitimately not have it. What it got wrong is
  that `pip install` into the project venv puts the binary in that venv's
  `bin/`, and every measurement in this repository is taken as
  `/…/.venv/bin/python -m pytest`, which does **not** put that directory on
  PATH. So `which` answered None with ruff sitting two directories away, and
  all three tests skipped while the run reported success. It looks beside
  `sys.executable` first now. **`3 skipped` and `3 passed` are two different
  results and only one of them checked anything** — when a test can opt out,
  read the count.

- **...and A GATE THAT PASSES WITHOUT ITS CONFIGURATION HAS NOT BEEN TESTED.**
  The rule is right and the measurement behind it was not: **an assertion
  nobody has watched fail is an assertion about nothing**, and for a check that
  reads its own config the way to watch it fail is to take the config away —
  *in the directory the test will actually run in*. This entry used to end
  "all three lint tests were run with `[tool.ruff]` deleted from
  `pyproject.toml` and all three fail". **Two thirds of that was wrong**; see
  the two entries below, which are the re-run and the repair. All three DO fail
  now, measured in a worktree on 2026-08-03: **2 failed, 1 passed → 3 failed**.

- **...and THAT EXEMPTION IS UNCONDITIONAL, so nothing was checking the saver
  WHILE IT IS OFF — which is the invariant its own header states in capitals.**
  The exemption is right and stays: a saver that stops moving is a burnt-in
  panel. But it is written by SUBTREE and applies whether the saver is up or
  not, so the one file that inventories running timers was structurally
  incapable of noticing one in there at any time — while
  `Screensaver.qml` says *EVERYTHING STOPS WHEN IT IS NOT SHOWING, this is a
  1 GB Pi 4 and an animation that runs while nobody is looking costs frames for
  as long as the instrument is on*. It holds today (every piece gates its Timer
  on `root.active` and the `Loader` unloads with it); what it lacked was
  anything that would notice it stopping to.
  `test_NOTHING_IN_THE_SAVER_RUNS_WHILE_IT_IS_NOT_SHOWING` asserts it in BOTH
  directions in one test on purpose — "nothing is running" is an assertion of
  the form *X is not in the output* and dies quietly the day the saver has no
  timers left, so the same walk has to find them running while it IS showing.
  **The general shape: an exemption is a hole in exactly the state it was not
  reasoned about, and the fix is a test that OWNS that state rather than
  narrowing the exemption.**

### A PIECE IS A STATE OF ONE Loader

- **A PIECE IS A STATE OF ONE `Loader`, AND FIVE OF THE SIX HAD NEVER BEEN ON
  SCREEN IN THE SUITE.** The sixth fixture trap, after the untagged preset, the
  empty library, the empty patch, the unset address and the value palette. Every
  test set `index` to 5 or called `advance()` as a function, so `lissajous`,
  `partials`, `chladni`, `aurora` and `arpeggio` existed only as five strings in
  a `names` list: the piece lists agreed, the order walked correctly, and any
  one of them could have been throwing in a binding and drawing a black panel.

- **...and ITEMS ARE THE WRONG CURRENCY FOR A SCREENSAVER, TWICE OVER.** Aurora
  is five `Rectangle`s and five whose gradients had all gone transparent would
  satisfy every count while lighting nothing. And **arpeggio's keys never MOVE,
  they change COLOUR** — so a sweep over x/y/opacity reports the one piece whose
  whole picture is a travelling light as almost stationary: measured, 1 of 49
  items against 990 changed sample points. The currency is PIXELS, which is what
  the panel is denominated in and what burn-in is about.

- **...and A FRAME AGAINST A LATER FRAME OF THE SAME SURFACE IS NOT A PIXEL
  GATE.** The rule above — no gate on the savers, and there cannot be one — is
  about comparing against a STORED image, which two surfaces holding different
  phases of a 45-second cycle can never do. Comparing one surface with ITSELF
  0.35 s later is phase-independent by construction and asks the two questions
  that matter: *is anything lit*, and *is it somewhere else now*. Measured
  2026-08-03, offscreen, every third pixel each way:

  ```
  lissajous  lit   605  moved  984      chladni   lit  1676  moved 1311
  partials   lit  9064  moved 9390      aurora    lit 57009  moved 2862
  arpeggio   lit 17728  moved  990      molecule  lit   412  moved  482
  ```

  **Aurora is the one to watch**: it lights the whole panel and changes 5% of it
  in a third of a second, because it is deliberately the slow one — any floor
  tight enough to be interesting for partials fails it, and widening the window
  until it did not would put seconds on the suite for no new fault. What this
  does NOT prove is stated with it: burn-in is hours and this window is 0.35 s,
  so it catches a piece that is STILL and says nothing about distribution.

### THE DWELL HAS A FLOOR, AND UNDER IT THE PANEL GOES BLACK AND STAYS BLACK

- **THE DWELL HAS A FLOOR, AND UNDER IT THE PANEL GOES BLACK AND STAYS BLACK.**
  The dwell Timer RESTARTS the fade rather than queueing it, and the
  `ScriptAction` that advances the piece sits between the fade's two 1200 ms
  legs — so a `dwell` shorter than one leg restarts the animation before it ever
  reaches the script. **MEASURED at dwell 1: the index never advanced, the stage
  decayed exponentially toward zero opacity, and it sat at black indefinitely
  with `running` true and NOT ONE QML WARNING.** Unreachable on the panel (the
  dwell ships at 120 s) and immediately reachable from a test trying to observe
  a cycle in less than five seconds, which is how it was found. `fadeMs` is a
  named property so the constraint can be stated in terms of it and so a test
  can drive a whole cycle in a second — `Modal.inset`'s argument again.

### A Behavior-shaped exponential decay where you expect a linear ramp means…

- **A `Behavior`-shaped exponential decay where you expect a linear ramp means
  something is RESTARTING the animation**, not that the animation is slow. Six
  readings of a 1200 ms `InOutQuad` came back 0.92, 0.44, 0.06, 0.044, 0.010,
  0.003 — each restart animates from wherever it is toward the same target, so
  the trace is an exponential approach that never arrives. It reads as a starved
  animation driver or a slow harness, and both are the wrong place to look.

- **...and TWO THIRDS OF THAT SENTENCE WAS WRONG, WHICH IS WHY THE RULE ABOVE
  IS RIGHT.** Re-run 2026-08-03 during the test audit. `test_there_are
  _suppressions_for_RUF100_to_police` counts `# noqa:` substrings and reads no
  ruff configuration at all — **it cannot fail from that edit under any
  circumstances**, and it was described as one of three that do. Worse, the
  edit was made in a WORKTREE, and `test_the_configuration_is_the_one_being
  _read` passed: ruff walked upwards past the section-less file and resolved
  **the main tree's `pyproject.toml` two directories up**, so E402 was duly
  enabled while the tree under test was configuring nothing. That is the exact
  walk-upward case the test's own docstring names, and it was the one case it
  could not see. `--show-settings` already prints `Settings path:`; it is
  asserted now. The general shape is the one that keeps recurring here: **a
  provocation run once, in one directory, is evidence about that directory** —
  and a check that searches upwards for its own configuration will find
  somebody's.

- **...and REPAIRED 2026-08-03, WITH FOUR MORE FINDINGS UNDERNEATH IT.** All
  three lint tests now fail when `[tool.ruff]` is deleted from the tree under
  test — measured in a worktree, `2 failed, 1 passed → 3 failed`. What the
  repair cost is the interesting part, because three of the four are cases
  where a check was reading something that looks exactly like its subject.

  **RUFF SKIPS A `pyproject.toml` WITH NO `[tool.ruff]` SECTION RATHER THAN
  STOPPING AT IT.** That is the mechanism behind the walk-upward, and it means
  the missing-section case has TWO outcomes, not one: in a worktree ruff finds
  the parent repository's rules, and in a standalone checkout it finds nothing
  at all and prints **no `Settings path:` line whatsoever** (measured on a bare
  tree under `/tmp`). Both fail the assertion and the message names both.

  **`--show-settings` PRINTS RULE NAMES IN THREE BLOCKS AND TWO MEAN THE
  OPPOSITE THING.** `linter.per_file_ignores` lists the rules a file is EXEMPT
  from in the identical `long-name (CODE)` format, so a bare substring search
  for E402 is satisfied by the rule being switched **off** for a file.
  MEASURED: `E4`/`E7`/`E9` taken out of `extend-select` and `osmose/log.py`
  given an E402 exemption instead — the string still occurs, at line 894, and
  the old assertion PASSED. `enabled_rules()` slices `linter.rules.enabled` and
  nothing else.

  **THE LINT RUN IS PINNED WITH `--config` NOW, and `--isolated` would be the
  wrong flag.** Unpinned, a worktree is linted against its parent's rules — and
  the failure that produced is worth reading: **52 findings, all
  `BLE001`/`S110`**, because the inherited `per-file-ignores` are relative to
  the PARENT's project root and matched none of the worktree's files. It went
  red for a reason unrelated to the edit, and a checkout with nothing above
  would give a third number again. Pinned it is 232, everywhere.
  `--isolated` discards the selection and lints against ruff's 413-rule
  default, which is this project's BASE and not its choice: it is the right
  flag for *what would this tree configure on its own?* and the wrong one for
  *is this tree clean?*

  **RUF100 IS INSIDE RUFF'S OWN DEFAULT, so it survives `[tool.ruff]` going
  away** — which is why deleting the section was never that test's real
  provocation, and why it now fails on the shared `Settings path:` guard rather
  than on anything about RUF100. Its own provocation is the edit somebody
  actually makes: putting RUF100 in `ignore` after being annoyed by the 159
  false findings `--select RUF100` reports. Both halves are asserted and both
  were watched fail separately — the rule is ON, or the 144 suppressions are
  unpoliced text; and there are >50 of them, or the rule has nothing to police.
  **A two-clause assertion where only one clause has ever been watched fail is
  one assertion and a hope.**

### AN EMPTY PARAMETRIZE DELETES ITS TEST AND PYTEST CALLS IT A SKIP

- **AN EMPTY PARAMETRIZE DELETES ITS TEST AND PYTEST CALLS IT A SKIP.** Thirty
  tests here take their argvalues from something COMPUTED — four globs, the
  corpus readers, a handful of derived tables — and every one is a test whose
  SUBJECT is discovered. MEASURED with `test_layering.source_files()` stubbed
  to `return []`: the default gives `5 passed, 1 skipped`, where the skip *is*
  the deleted test. `empty_parameter_set_mark = "fail_at_collect"` in
  `pyproject.toml` makes it a collection ERROR naming the test and the line;
  `tests/test_suite_config.py` is what makes that line more than text, control
  run included. **The two hand-written floors stay** — `assert len(found) >= 5`
  is a claim about the shape of the corpus that no setting can make, and the
  setting only catches the collapse to zero.

- **...and THE SAME DEATH ONE LEVEL IN: EVERY ASSERTION UNDER AN `if`.** An AST
  scan finds exactly four such tests. Two are `matrix_view`'s split-caption
  guards, and MEASURED at the shipped budget the capture produces **one**
  continuation caption of twelve — so one more `COLUMN_HEIGHT` increase and
  both assert nothing. What makes it dangerous rather than merely tight is that
  raising the budget already fails two NEIGHBOURS loudly for unrelated reasons,
  so somebody repairing those would not notice these had gone quiet. Both now
  sit under a floor that fails in the same run with its own diagnosis. **This
  is `test_a_group_with_nothing_reported_does_not_render`'s rule from the other
  direction**: not *"X is not in the output"* but *"if X is in the output,
  then…"*, and both die when X stops being producible.

### TWO QColors OF THE SAME RGB DO NOT COMPARE EQUAL ACROSS QML PROPERTY KINDS

`test_voice_underlay.py` has compared a bar's `color` against a glow's held
`voiceColour` since the colour rule was unified, and it passes. The identical
assertion between a `Text`'s `color` and that same held `color` property
FAILS, on two colours that are the same colour:

```
assert PySide6.QtGui.QColor.fromRgbF(0.639216, 0.611765, 0.878431, 1.000000)
    == PySide6.QtGui.QColor...
```

Both sides are `#a39ce0`. They reach Python with different `QColor` specs, and
`QColor.__eq__` compares the spec as well as the channels — so the failure
reads as *the note label is drawing the wrong colour*, which sends you into a
binding that is correct, in a file you have just written, where a real mistake
would be entirely plausible.

**Compare `.name()`, or the packed `.rgb()`, whenever the two sides are
different KINDS of QML colour property** — a `Text.color`, a `Rectangle.color`
and a `readonly property color` are three different journeys to Python, and
only a same-kind comparison is safe to write as `==`. The proof the rule is
shared is unharmed by comparing the rendered value: a copy of the rule in the
other file would produce a different `#rrggbb`, which is the whole assertion.

### A SIBLING GUARD CAN HIDE A SUBJECT AS COMPLETELY AS A FIXTURE CAN

- **A SIBLING GUARD CAN HIDE A SUBJECT AS COMPLETELY AS A FIXTURE CAN — THE
  SIXTH INCIDENT, AND THE FIRST OF ITS KIND.** The five above are all a fixture
  leaving the subject invisible. This one is not. `test_THE_ENGINE_CAN_ALLOCATE
  _A_VOICE_ONTO_CHANNEL_16` ended by building a **fresh** `Keyboard()` and
  pushing fifty `sData` messages through it — which is satisfied by `_moved`'s
  `if not self._holding(channel): return False`, one guard BELOW the
  `CH_CONFIG` branch the test is named for. MEASURED: that branch deleted
  outright and the whole repository passed, 1682 tests. The corpus sweep could
  not see it either — those captures contain no note-on, so `_holding` is False
  for all 7,197 messages. The state that reaches the branch is the one the test
  had already built four lines earlier, a voice sounding ON channel 16, and
  `last_played_at` is the observable rather than `voices()`. **Asking "what
  does the fixture leave out?" would never have found this**; the question that
  does is *"which line actually returns first?"*

- **...and THE SEVENTH AND EIGHTH ARE A FIXTURE'S STARTING POINT, WHICH IS NOT
  A THING IT LEAVES OUT.** Both in the store, both settled 2026-08-03, and both
  invisible to *"what does the fixture leave out?"* because the fixtures are
  complete — they simply begin somewhere the branch under test can never run.

  **`0005` step 1, the star carried UP, was passing on `0003`'s work.** Every
  fixture in `test_migrations.py` builds a database with no `alembic_version`,
  which is stamped at the baseline, so `0003` runs first and does **the
  identical carry** — by the time `0005` is reached there is no addressless row
  left with a placed twin, its first statement matches nothing, and deleting
  that statement outright fails nothing anywhere. The repair is a fixture
  stamped at **0004**, which the file had no way of building, plus
  `test_the_fixture_really_is_at_0004_and_therefore_0003_never_runs` — because
  the thing to defend is the STARTING POINT, and a fixture that quietly slid
  back to the baseline would look identical.

  **`_apply`'s `or empty_slot` was deletable twice over**, and
  `test_export_and_import_round_trip` **looks like it covers it and cannot**:
  it restores into a FRESH store, where the row is newly inserted and its
  `name` is `None` whichever branch ran, so the assertion holds identically
  against the mutation. An empty-slot statement is a positive fact and lands
  whoever said it, and the only source that can reach the clause is `IMPORT` —
  so the fixture has to import over a store that **already holds a named row at
  that slot**. Note the second half: `at()` filters `name IS NOT NULL`, so the
  public reader answers `None` for a blanked row AND for one whose author
  survived; the fields have to be read behind SQLAlchemy's back.

  **The generalisation, and it is the one to carry:** *a test whose fixture
  starts before the state under test proves the code that got it there, not the
  code you named it after* — and the tell is that the mutation fails NOTHING
  rather than failing the wrong thing.

### id() IS NOT AN IDENTITY UNLESS THE WRAPPER IS HELD

- **`id()` IS NOT AN IDENTITY UNLESS THE WRAPPER IS HELD, AND IT TURNED THREE
  SWEEPS INTO LOOPS.** `tap_targets()` builds a FRESH PySide wrapper per walk;
  the sweeps noted `id(item)` and dropped the list, so CPython recycled the
  addresses and `seen` referred to objects that no longer existed. MEASURED,
  two walks of one page: **0 of 17 ids survive when the wrappers are dropped,
  17 of 17 when they are held.** Nothing left `todo`, so `todo[0]` handed back
  the same control until the round cap fired.

  ```
  test_press.py       1,406 presses    84 labels of 41 items   floor >= 40
  test_header.py         60 presses     3, and never a tab     floor >= 11
  test_matrix_editor.py 200 presses     3                      floor >= 14
  ```

  **Every one had a non-vacuity floor and every floor was itself vacuous**,
  because they counted PRESSES rather than TARGETS — a floor that counts the
  right number of the wrong noun cannot tell a sweep from a loop. What it cost:
  `test_press.py` passed with the arp START/STOP inert (one of the nine it was
  restored to find), and `test_header.py` passed with **every tab on the strip**
  inert. **And the coverage was NONDETERMINISTIC** — the same algorithm twice
  on one machine gave 81 and 76 distinct, 9 in one and 4 in the other — which
  is how two audit agents disagreed about whether it caught START/STOP and both
  were right. Fixed by `kept.append(item)`, which is what makes shiboken return
  the same object, and `seen` per page. **63.0 s → 7.6 s and 84 → 129 distinct:
  the cost was the symptom and the coverage was the fault.**

- **...and A DESTROYED ITEM READS AS AN INERT ONE.** `appearance()` on an item
  its own press tore down compares equal to itself, so the sweep accuses a
  perfectly responsive control of being dead — and `describe()` called
  afterwards raises from the REPORTING rather than from the thing reported on.
  `test_press.py` labels before pressing and treats `RuntimeError` as a skip;
  `test_matrix_editor.py` does both now — it was invisible there only while
  its sweep never reached the cells.

### QTest.mousePress AT A NEW POSITION SENDS A MOUSEMOVE FIRST

- **`QTest.mousePress` AT A NEW POSITION SENDS A MOUSEMOVE FIRST, so a
  mouse-driven test of the WAKING gesture leaks the press and blames the
  swallow.** Measured 2026-08-03 with a filter on a bare window:
  `[MouseMove, Press, Release, MouseMove, Press]`. The idle filter wakes on a
  bare move WITHOUT swallowing — deliberate, there is no gesture to swallow
  and consuming one would strand whatever was tracking it — so the press then
  arrives at an awake panel and is DELIVERED: the end-to-end saver test read
  as *"the waking touch reopened the device menu"*, which looks exactly like
  the swallow being broken and is the test speaking the wrong input language.
  Glass opens a gesture with `TouchBegin` and nothing precedes it. Drive the
  waking gesture with `QTest.touchEvent(window, QTest.createTouchDevice())`,
  and note the aim: the test points the waking touch at the WORDMARK, whose
  delivery has an unmistakable effect (it reopens the menu), so a leak
  reports itself instead of landing on something inert and passing.

### A SWEEP OVER A Flickable MUST FLICK, and SO DOES A CELL BELOW THE FOLD

- **A SWEEP OVER A `Flickable` MUST FLICK, and SO DOES A CELL BELOW THE
  FOLD.** A grid row past the viewport is in the scene graph, `visible: true`
  and opaque — and unhittable at its `mapToScene` position, where a synthetic
  press lands on whatever is drawn under the band instead: `handler.pressed`
  never goes true and the sweep files a working control as INERT. That is a
  press that MISSED, not a control that failed to answer, and weakening the
  assertion records the wrong finding — it was 20 cells at one y in the
  repaired matrix sweep, and chasing it found the Modal clamp bug above.
  `_into_view` scrolls before pressing, which is what a finger does on glass
  and what makes "every cell" mean every cell rather than the top seven rows.

- **...and A SWEEP CAN DISABLE ITS OWN TARGETS, which reads identically.**
  The first swatch the matrix walk meets is `matNC` — REMOVE — so pressing it
  DISCONNECTS the selected point, and MUTE and STEP hang off `enabled:
  band.point.connected`: four controls pressed while disabled by a press
  three rounds earlier, all filed inert. The sweep restores a connected
  selection each round, the way `test_press.py` restores the page. **Disabled
  targets are deliberately NOT skipped** — a control wrongly disabled must
  fail the sweep loudly rather than be stepped over the way the fixture's
  unset address once hid RESTORE.

### THE SUITE'S WALL TIME IS ONE FILE, so consolidating anywhere else buys nothing

- **THE SUITE'S WALL TIME IS ONE FILE, so consolidating anywhere else buys
  nothing.** `--dist loadfile` pins a whole file to one worker, so wall time is
  `max(file)` and not `sum(files)/workers`. MEASURED uncontended: 1671 passed
  in 78.50 s, of which `test_press.py` is ~65 s — **every other file finishes
  underneath it, in parallel, for free.** A consolidation argued on runtime
  grounds outside that one file is arguing for something it cannot deliver.
  And the three press sweeps are 82 of the 84 seconds the suite spends on
  anything slow while being the tests this project most wants to have, so the
  answer there is to make the sweep cheaper rather than smaller.

  **WHICH FILES ARE HONEST ALONE, since the file is the unit either way.**
  Eleven build a live QML surface through `tests/surface.py` and about
  forty-five need neither it nor the corpus. For the eleven, **a lone green is
  LESS trustworthy than a suite green** — `settle()` does not run Qt's polish
  phase, so whether a positioner has laid out depends on what else in the
  process built an engine first, and this file's own rule is that *a test which
  only ever passes in isolation is telling you this*. They are also where all
  the wall time is, so running them alone is the most tempting economy and the
  least informative one. The other forty-five are self-contained at 3–8 s a
  file and are the safe iteration loop. **The honest test for "isolated" is
  what a change could REACH** — and anything touching `tests/surface.py`,
  `tests/corpus.py` or `tests/conftest.py` reaches the whole suite by
  construction. `ruff check osmose/ scripts/ tests/` is unconditional; it costs
  a second and `tests/test_lint.py` fails the suite without it.

### THE FIXTURE'S SIXTH AND SEVENTH INVISIBLE SUBJECTS

- **THE FIXTURE'S SIXTH AND SEVENTH INVISIBLE SUBJECTS, found by the method
  this file prescribes.** Reading `tests/surface.py` beside `wiring.adopt()`
  gives a diff of five calls the fixture never made, and two matter. **The
  BADGE**: `set_cells` feeds the matrix editor while `CurrentPreset.ribbon`
  feeds the patch badge, and `adopt()` fills both from one snapshot — so every
  surface test drew 61 unlit stripes over a preset with 25 patch points. **And
  a VALUE**: with no parameter applied no FX algorithm is ever loaded, so
  `PageModel` never drops a control, so the row model and `detailModel` are
  row-for-row identical on all nine pages — and MEASURED, all ten
  `Params.detailModel(` call sites in `PatchDetail.qml` (since retired,
  2026-08-06) swapped for
  `Params.pageModel(`, the exact substitution two files warn about in prose,
  **203 tests passed**. **The fixture fix alone was not enough**: with the state
  seeded the swap STILL passed, because `test_models.py` asserts `detailModel`
  behaves and a model test can never say the model is attached to anything. It
  took a rendered assertion counting struck-through rows in the live tree.

### A PROBE'S PORT ANNOUNCEMENT MUST *LEAD* WITH THE WORD `port`, and a sentence containing it does not

- **A PROBE'S PORT ANNOUNCEMENT MUST *LEAD* WITH THE WORD `port`, and a
  sentence containing it does not.** `tests/test_probe_ports.py` is a lint over
  every script in `scripts/` that opens a MIDI port, and it asks two
  questions of the SOURCE, not of a run. Found the hard way 2026-08-04: a new
  probe printed `sending on: {name}`, which names the port perfectly and fails,
  because the check is `literal.lstrip().lower().startswith("port")` **and**
  the call interpolates something. Both conditions, or it is not an
  announcement.

  The conforming form is invariable across all seventeen port-opening scripts —
  `port: {name}`, `port haken  in  : {name}`, `port {wire:<6} out : {name}`.
  The test's own reasoning is that *"a sentence that happens to contain 'port'
  does not begin with it, and a heading that begins with it is not a
  sentence"*, and that the distinction costs one `lstrip`.

  **The second question is the one with teeth**, and it exists because the file
  that provoked it PASSED the first: a probe that draws a conclusion and opens
  an input must open the OTHER wire too. `probe_favourite.py watch` listened on
  the Haken port alone and reported that the instrument volunteered nothing —
  naming its port, saying why in its docstring, and satisfying every assertion
  there was. **A reply on a port nobody opened reads exactly like silence**, so
  a one-port probe cannot tell *it did not answer* from *it answered
  elsewhere*, and a negative is what this directory mostly produces. There is
  a third check too: the module docstring must name the wire.

  **WHY IT IS NOT IN THE INDEX UNTIL NOW IS THE POINT.** The rule is enforced
  by a test and was described nowhere a session reads before writing a probe,
  so the only way to meet it was to fail it first — which is exactly the shape
  this index exists to prevent. A gate nobody can find is a gate that costs a
  round trip every time.

---

### A `close()` THAT ONLY SCHEDULES A DELETE, IN A HARNESS WITH NO EVENT LOOP, DELETES NOTHING

- **A `close()` THAT ONLY SCHEDULES A DELETE, IN A HARNESS WITH NO EVENT
  LOOP, DELETES NOTHING.** `tests/surface.py`'s `Surface.close()` called
  `deleteLater()` on the QML engine and the models' root and then
  `processEvents()` once, and that was the whole of its teardown from
  2026-08-02 to 2026-09-28. Two things were wrong with it, and neither showed
  on the Mac.

  **`deleteLater()` from loop level zero is a promise the harness never
  keeps.** Qt delivers a DeferredDelete when control returns to an event loop
  at or below the level the call was made at; a test harness that never calls
  `exec()` is at level zero, and a plain `processEvents()` there does not
  count. `QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)` is
  the documented way to deliver them by hand, and `close()` does that now.

  **The two root windows were never scheduled at all.** A
  `QQmlApplicationEngine`'s root objects have no parent (the trap above about
  holding the window is the same fact from the other side), so deleting the
  engine and the models' root reaches neither `Shell.window` nor
  `Shell.matrix_window`. `close()` now closes both and calls `deleteLater()`
  on each before delivering.

  **MEASURED, serially on the dev Mac, 2026-09-28**, with a plugin printing
  `ru_maxrss`, `QGuiApplication.allWindows()` and the thread count every
  twenty tests across six surface-building files:

  | tests | before: maxrss | live windows | after: maxrss | live windows |
  |---|---|---|---|---|
  | 20 | 1,036 MB | 40 | 295 MB | 0 |
  | 100 | 3,407 MB | 158 | 370 MB | 0 |
  | 200 | 7,608 MB | 338 | 402 MB | 0 |

  Roughly 1.7 windows and 35 MB leaked per test, and the same 211 tests
  ran in 157 s before and 91 s after.

  **WHY THE MAC NEVER NOTICED.** `-n auto` on a ten-core machine with
  `--dist loadfile` hands each worker a few files, so no process builds more
  than a few dozen surfaces, and the machine has memory to spare. The public
  repository's CI runner has four cores and seven gigabytes: each xdist
  worker built hundreds, the process swapped, and the next `engine.load()`
  took five minutes. Five runs went by before the cause was named — the first
  killed by the job's 30-minute limit, which keeps NO LOG (a job GitHub
  kills discards the step's output, so nothing said which test), then a
  per-test timeout by SIGNAL that never fired (the interpreter never got
  control back from Qt's C++ loop), then the THREAD method, which under xdist
  ends the worker and takes the test's name with it (`node down: Not properly
  terminated`). One serial, verbose run (`-n 0 -v`) is what finally printed
  each test's name as it started and the growth from 33 s to 84 s to 172 s
  to a 438 s timeout across four surfaces in a row — the signature of a
  process running out of memory, not of any one test.

  **WHAT IT DOES NOT COVER.** The app itself is not affected: it builds one
  shell per process and re-execs on reload. `run_for()` and `settle()` are
  unchanged. Anything else a test creates outside the shell — a `QLocalServer`,
  a `Router`, a thread — is its own to release; `close()` releases the shell.

---

### THE SUITE'S PINNED FACES WERE NAMED, NOT SHIPPED, so a width test measured a different font on every machine

- **THE SUITE'S PINNED FACES WERE NAMED, NOT SHIPPED, so a width test
  measured a different font on every machine.** `tests/surface.py` has
  pinned `faceLabel`, `faceValue` and `faceNarrow` to "DejaVu Sans", "DejaVu
  Sans Mono" and "DejaVu Sans Condensed" by NAME since the suite was built,
  on the reasoning that a named family is the same on every machine. It is
  the same on every machine that HAS it. Measured 2026-09-28 with
  `QFontInfo`: on the dev Mac none of the three exists, and Qt resolved every
  one of them to `.AppleSystemUIFont` — `exactMatch() == False` for all
  three, the "Populating font family aliases" warning the suite lists as
  benign being the only sign — while the CI runner, which installs
  `fonts-dejavu-core` and `fonts-dejavu-extra`, resolved the real faces.
  `tests/test_header.py::test_the_scan_message_fits_without_being_elided`
  passed on the Mac in Apple's face and failed on the runner in DejaVu's,
  with nothing in the assertion to say the two had measured different glyphs.

  **THE FIX IS TO SHIP THE FILES — IN EVERY WEIGHT THE SURFACE ASKS FOR.**
  `tests/fonts/` carries DejaVu Sans, DejaVu Sans Mono and DejaVu Serif,
  Book AND Bold (2.37, their licence beside them, `NOTICE` item 8), and
  `app()` loads them with `QFontDatabase.addApplicationFont` the moment it
  creates the application, so FACES resolves to the same file on every
  machine. Bold is not optional: the surface asks for `Font.DemiBold` in
  dozens of places, and a family with one weight answers that differently
  per platform — FreeType takes the nearest weight it can find, which on a
  Linux box with a system DejaVu is the system's Bold, while CoreText falls
  back to a SYSTEM face entirely. Measured 2026-09-28: the header's scan
  line, `Font.DemiBold` with 1.2px of letter spacing, was 125.5px on the CI
  runner and on the Pi and 115.5px on the Mac off the same Book file; with
  Bold bundled all three measure 125.5. The six files are 3 MB and the wheel
  does not carry them; the app bundles Oswald the same way in
  `deploy/fonts/`, and the CI runner installs no DejaVu of its own any more.

  **AND A FIT TEST IN THE FIXTURE FACE IS NOT A FIT TEST.** DejaVu Sans is
  some twenty percent wider than the condensed face the panel wears, so
  `test_header.py`'s "the scan message fits without being elided" — which
  had passed for the whole life of the suite in Apple's face — fails in the
  face it claimed to be measuring: 125.5px against a 122.7px budget. The
  test asserts the word and the lane's arithmetic now, and says so; the fit
  is `measure_panel.py`'s to answer, on the Pi.

  **WHY `faceNarrow` IS DEJAVU SERIF AND NOT DEJAVU SANS CONDENSED.** The
  QML asks for a face by family name, and "DejaVu Sans Condensed" is a
  family name only where fontconfig says so: on Linux the file registers
  both "DejaVu Sans" and "DejaVu Sans Condensed"; on macOS
  `addApplicationFont` on the same file registers "DejaVu Sans" with a
  Condensed style and the condensed name resolves to nothing. A fixture that
  is its own family everywhere is the only one that measures the same
  everywhere, and `faceNarrow` was never meant to be a narrow face here —
  only a family DIFFERENT from `faceLabel`, so `test_voice_notes.py` can
  tell the two roles apart by name.

  **WHAT IT DOES NOT COVER.** Every width budget on the panel was measured
  against Piboto Condensed on the Pi, and a width test in the suite is still
  a test of the layout arithmetic at one known face, not of the fit on the
  panel. `measure_panel.py` on the Pi is what answers that; the fonts trap
  in `TRAPS_SURFACE.md` is unchanged.

---

### A RENAMED QML FILE LIVES ON IN A STALE `build/lib`, and the wheel test reads both

- **A RENAMED QML FILE LIVES ON IN A STALE `build/lib`, and the wheel test
  reads both.** 2026-11-23: `SettingNameEditor.qml` became
  `TextEntryEditor.qml` (the old name is in git history) and `test_packaging.py::test_every_qml_file_on_disk_is_in_the_wheel`
  failed with "in the wheel but not on disk: SettingNameEditor.qml". setuptools
  builds the wheel through the tree's own gitignored `build/lib`, which still
  held the old file from an earlier build; nothing removes it. `rm -rf build`
  and rebuild. It reads like a packaging bug and is a stale cache: check
  `build/lib` for the missing-on-disk name before touching `pyproject.toml`.

### TWO `QTest.mouseClick`s ARE NEVER A DOUBLE TAP

- **TWO `QTest.mouseClick`s ARE NEVER A DOUBLE TAP.** 2026-12-07, writing
  `tests/test_dial_taps.py`: two `mouseClick`s at one point on a `KnobDial`
  fired `TapHandler.onSingleTapped` twice and `onDoubleTapped` never, which
  reads as the handler being wrong. QTest advances its own event timestamps
  past the double-click interval after each click, on purpose, so consecutive
  clicks in a test never merge. `QTest.mouseDClick` is the double. Not
  measured: a double tap built from `QTest.touchEvent`, which nothing here
  drives yet.

---
