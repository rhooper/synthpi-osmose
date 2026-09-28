# Global navigation, redesigned — MATRIX on the tab strip, INFO resized, DeviceMenu and INFO merged — 2026-08-06

## What was asked, verbatim

> "move patch as 'matrix' to the tab bar next to preset. make info the same
> size as tab bar targets. merge all features in the device menu and info
> menu together into a new full-screen ui that handles global things."

Three changes, negotiated section-by-section and recorded here for
implementation planning: promote the patch-point grid to the main tab strip,
resize the INFO button to match a tab cell, and fold `DeviceMenu.qml` and
`PatchDetail`'s INFO view into one new full-screen surface for everything
that is not about a specific sound.

**A naming trap sits at the front of this document and the whole design
turns on getting it right.** The id being promoted is `"points"` — labelled
**MATRIX** on the panel, the grid of patch points, `MatrixEditor.qml`. It is
NOT the id `"matrix"`, which is labelled **CONFIG** — the s_Mat_Poke
configuration, seventy-odd named stream-20 values. This mismatch is not an
error in this document; it is a pre-existing, documented fact of the
codebase: `PatchDetail.qml:281-287` states it in the QML itself ("THE LABEL
AND THE ID DISAGREE ON THE LAST TWO, ON PURPOSE") and `viewstate.py:58-66`
states it again in Python ("THE IDS AND THE LABELS DISAGREE, AND THAT IS THE
LESSER OF TWO EVILS"). Everywhere below, **MATRIX means `points`**.

---

## 1. Problem statement

Three independent frictions, each with its own shape:

- **The grid — the one view on this panel that can WRITE to the instrument
  — is two taps deep and mislabelled at the door.** Reaching it today means
  tapping PATCH (opens `PatchDetail`, defaulting to the PRESET view) and
  then tapping the MATRIX segment (`PatchDetail.qml:297`). A control this
  central — the only place a preset's synthesis graph can be edited — sits
  behind the same door as five other, purely informational views, and the
  door's own label (PATCH) says nothing about what is behind it beyond "more
  about this sound." Promoting it to the tab strip removes a tap and puts it
  where every other DESTINATION on the panel already lives.
- **`DeviceMenu.qml` is squeezed into 760×320 of a 1280×400 panel it never
  needed to share.** `AppShell.qml:281-282` sets `panelWidth: 760;
  panelHeight: 320` — the SAME box the scan modal borrows
  (`AppShell.qml:324-325`) — and the STATUS grid, the screensaver picker and
  the action row are all laid out inside it while roughly 40% of the panel's
  own width sits unused behind the scrim. `PatchDetail`'s INFO view fares
  better (it is part of the 1272×392 `detailModal`,
  `AppShell.qml:350-351`) but is still a VIEW inside a modal about one
  preset, reached by a segment strip built for PRESET/MATRIX/CONFIG and
  bolted on as a fourth thing that never got a segment
  (`PatchDetail.qml:299-308`). Neither screen is about the sound currently
  loaded; both are about the SESSION — is the instrument there, what
  firmware, who else is attached, what the wire actually carried — and
  neither needs to compete for space with a preset name.
- **INFO and PATCH are drawn as visual siblings and sized differently.**
  `PresetPanel.qml`'s `infoButton` (`PresetPanel.qml:283-304`) and
  `patchButton` (`PresetPanel.qml:222-234`) sit in the same two-row column
  (`nameLane`, `PresetPanel.qml:140`), both 76×30 today — so the two are
  ALREADY the same size, and the owner's ask is to grow both to match
  whatever a tab-strip cell now measures, which is smaller in absolute
  terms (~87px wide) but taller (40px against 30), reading as a more
  deliberate, finger-scaled target rather than a compact in-panel toggle.

---

## 2. What already exists to build on

| what | where | what it gives this design |
|---|---|---|
| The tab strip's own sizing arithmetic | `TabStrip.qml:61-64` (`cellWidth`), `TabStrip.qml:74` (root `width`), `TabStrip.qml:88-90` (per-tab delegate `width`) | `cellWidth = (justifyWidth − spacing·(n−1)) / n`; `justifyWidth` is handed down as `header.width − header.macroRule` (`Header.qml:687`), always > 0 in this app's real usage, so the tab strip is ALWAYS on the justified path — the per-tab `Math.max(Theme.tabMinWidth, …)` floor at `TabStrip.qml:90` is dead code in production (see §3.1). |
| The reorder-to-head mechanism | `Header.qml:699-708` | A plain loop over `Params.tabs`: PRESETS (`ViewState.browsePage`) is pulled to index 0, everything else keeps `Params.tabs`' own order. Nothing here is special beyond "PRESETS is head" — a page that wants to sit SECOND has to be second in `Params.tabs`' underlying order, i.e. second in the YAML's `pages:` list (after the persistent `macros` entry, before `fx`). |
| The "no-parameter page, rendered specially" precedent | `osmose/params/osmose.yaml`'s `arp`/`seq` entries (comments: "No parameters… AppShell.qml renders it specially"); `AppShell.qml:148-149` (`ViewState.page !== "arp" && !== "seq"` excludes them from the generic controls area), `AppShell.qml:170-193` (`ArpPage`/`SeqPage`, each `visible: ViewState.page === "…" && !ViewState.browsing`) | MATRIX needs the IDENTICAL shape: a `points` entry in `pages:` with no parameters (the grid has never been driven by the parameter map — it reads `Matrix.points`/`chains`, not `Params`), added to `AppShell.qml`'s exclusion list, and a `MatrixEditor` embedded the same way `ArpPage`/`SeqPage` are. This is NOT new plumbing; it is the third instance of a pattern the codebase already uses twice. |
| The per-page tab hue table, and its one free slot | `scripts/gen_hues.py`'s `PAGES` dict (`gen_hues.py:252-255`, 8 entries occupying wheel slots `{0,1,2,3,4,5,6,8}`) and `EXTRA_PAGES` (`gen_hues.py:276`, currently `{"seq": "envelope"}`); generated into `Theme.qml`'s `pageHue` (`Theme.qml:360-376`) | `TabStrip.qml`'s own doctrine is absolute — "AND EVERY TAB WEARS ITS OWN PAGE'S HUE" (`TabStrip.qml:16-22`) — and `Theme.pageColour()` silently falls back to `inkFaint` (grey) for an id with no entry (`Theme.qml:378-380`). MATRIX has no `pageHue` entry today, so drawing it as a tab without touching `gen_hues.py` first would render it as the one grey tab on a strip whose whole point is that no tab is grey. Two ways to fix it, and one is clearly better: slot 7 (`NINE_HUES`'s wheel) sits FREE since the Voice/Playing merge (`gen_hues.py:245-251`, `PAGES`'s own comment); but the `"points"` view ALREADY has an established colour on this exact panel — `"category": "shaping"` in `PatchDetail.qml:297`, the hue `PatchDetail.qml:277-279` explains as "what the sound is built of," which is exactly what a patch point is. Joining `EXTRA_PAGES` as `{"seq": "envelope", "points": "shaping"}` reuses SEQ's own precedent (borrow a category hue rather than claim a wheel slot) AND gives the promoted tab the identical colour its content has always worn inside the modal — a stronger fit than an unclaimed wheel slot the grid has never been drawn in. **Recommended**, not decided — see §4. |
| `PatchDetail`'s existing view-switch pattern (source, not target) | `viewstate.py:79` (`DETAIL_VIEWS`), `PatchDetail.qml:288-309` (`viewChoices`), `PatchDetail.qml:434-476` (the 3-segment `Repeater`) | This is the mechanism §3.2 is REMOVING one entry from, not extending — `points`/MATRIX leaves both the QML array and the Python tuple. Documented here because the SHAPE (a small array of `{id, label, category}`, drawn by one `Repeater`, validated by one tuple with a warning-and-refuse setter) is exactly the shape §3.3's DEVICE/DIAGNOSTICS toggle should copy — see the next row. |
| The LOG/WIRE toggle, the direct precedent for §3.3's DEVICE/DIAGNOSTICS switch | `viewstate.py:81-94` (`DETAIL_PANES`, `detailPane` property), `PatchDetail.qml:1775-1841` (`sidePane`'s `paneChoices` Repeater, two 62×30 segments) | The exact mechanism §3.3 asks to reuse rather than reinvent: a `{id, label}` pair, a `ViewState` property with a validating setter, two small `Rectangle` segments coloured by `on`/off state. `PatchDetail.qml:1843-1857` (the status line beside the tabs, carrying WIRE's two rates or LOG's line count) is the pattern for a DEVICE/DIAGNOSTICS segment's own status text, if one is wanted. |
| `ViewState`'s existing deep-link ordering rule, and three working examples of it | `viewstate.py:208-216` (`detailOpen`'s setter resets `detailView` to index 0 ON OPEN), `viewstate.py:238-252` (`detailView`'s setter ALWAYS resets `detailPane` to index 0, whether or not the view changed) | `PresetPanel.qml:277-282` states the hazard in prose ("THE ORDER OF THE TWO ASSIGNMENTS IS THE MECHANISM") beside its own INFO button, which sets `detailOpen = true` THEN `detailView = "info"` (`PresetPanel.qml:299-302`) — the wrong order lands on PRESET, because opening RESETS the view. `Header.qml:378-383` (the FAULT flash) and `Header.qml:451-457` (the REMOTE badge) are two more live instances of the identical two-line, comment-flagged ordering ("OPEN FIRST, AIM SECOND"). Any new deep-link property this design adds must carry the SAME discipline — see §3.3. |
| The panel's 190px budget, already tight | `PresetPanel.qml:9-14` (10 badge + 48 name + 20 credit + 96 tags + 8 spacing = 182 of 190, "FOUR to spare" in the file's own arithmetic); `measure_panel.py`, cited in `CLAUDE.md` as "186 of 190" | §3.4's button resize widens `nameLane` (`PresetPanel.qml:140`, currently 86px) at that column's expense, and the budget already has less slack than the file's own comment claims once measured. Re-running `measure_panel.py` after implementation is the check, not a number invented here. |
| The 28px finger minimum, applied elsewhere on this exact panel | `Header.qml:210-215` ("30, NOT 26 … under the 28px a fingertip needs"), `PresetPanel.qml:69` (tag chip width, "under the finger minimum, caught at once") | The yardstick §3.1 uses to argue that 87.2px is not a usability problem even though it sits under the nominal `Theme.tabMinWidth` (88px) — a tab cell 3× the documented hard floor is not the same question as a control approaching it. |

---

## 3. The three changes

### 3.1 Promote MATRIX (`points`) to the main tab strip

**Today**, `TabStrip.qml` draws 8 tabs, reordered by `Header.qml:699-708` so
PRESETS leads: **PRESETS, FX, EQ, OUTPUT, ASSIGN, PLAYING, ARP, SEQ** — the
last seven straight from `Params.tabs` (`param_map.tab_pages`, YAML order
minus the `persistent: true` Macros page, which lives in the always-visible
MacroBay and is never a tab). With `justifyWidth = header.width −
header.macroRule = 1280 − 431 = 849` and `spacing = 8`
(`TabStrip.qml:59-64,72`), `cellWidth = (849 − 8·7) / 8 = 793/8 ≈ 99.1px`.

**Target**: MATRIX (`points`) becomes a 9th tab, immediately after PRESETS —
**PRESETS, MATRIX, FX, EQ, OUTPUT, ASSIGN, PLAYING, ARP, SEQ**. At 9 tabs,
`cellWidth = (849 − 8·8) / 9 = 785/9 ≈ 87.2px`.

**How it lands next to PRESETS with no new reordering logic.** `Header.qml`'s
loop (`Header.qml:699-708`) does not special-case anything except pulling
`ViewState.browsePage` to the front; every other tab keeps `Params.tabs`'
own order. So MATRIX belongs immediately AFTER the (persistent, non-tab)
`macros` entry and BEFORE `fx` in `osmose.yaml`'s `pages:` list — the first
entry in `tab_pages`' underlying order. Once PRESETS is pulled to the head,
the next thing in original order is naturally MATRIX, giving the requested
sequence with a ONE-LINE YAML reorder and nothing new in `Header.qml` or
`TabStrip.qml`. `points` needs no `- id: points` entry with actual
parameters — the precedent is `arp`/`seq`, both declared with no
parameters and rendered specially by `AppShell.qml` (§2's table, row 2):
`AppShell.qml:148-149`'s exclusion list gains `&& ViewState.page !==
"points"`, and a `MatrixEditor` is embedded there the same way `ArpPage`/
`SeqPage` are (`AppShell.qml:170-193`), `visible: ViewState.page ===
"points" && !ViewState.browsing`.

**The colour gap this promotion opens, and the recommended fix.**
`TabStrip.qml` colours every tab by `Theme.pageColour(modelData.id)`
(`TabStrip.qml:83,124`), which falls back to grey for an unlisted id
(`Theme.qml:378-380`) — and `points` has no entry in `Theme.qml`'s
generated `pageHue` table today. §2's table above lays out the choice:
join `gen_hues.py`'s `EXTRA_PAGES` as `{"points": "shaping"}`, reusing the
exact category hue the grid's own segment already wears inside the modal
(`PatchDetail.qml:297`), rather than claiming the wheel slot the
Voice/Playing merge freed. **Recommended**; confirm at plan time (§4).

**The 88px floor: a real gap, and a single recommendation.**
`Theme.tabMinWidth` is 88px (`Theme.qml:507`, "96 before the tabs became
buttons"). It is read in exactly one place, the per-tab delegate's width
fallback: `width: root.cellWidth > 0 ? root.cellWidth : Math.max(
Theme.tabMinWidth, caption.implicitWidth + 24)` (`TabStrip.qml:88-90`).
Because `TabStrip`'s one production caller (`Header.qml:687`) always sets
`justifyWidth` to a positive number, `cellWidth` is always `> 0` in this
app, and the `Math.max(Theme.tabMinWidth, …)` branch is **never reached
outside a test that constructs a `TabStrip` with `justifyWidth: 0`**.
`Theme.tabMinWidth` is, today, a floor that applies nowhere the surface
actually runs. At 9 tabs the computed cell (87.2px) sits fractionally under
that nominal number and nothing catches it — not a bug this change
introduces, but a gap the change makes visible for the first time at a
count where it can bite (87.2 < 88).

Two ways to close it, and this document makes ONE recommendation:

1. **Enforce `Theme.tabMinWidth` as a real floor on the justified path
   too** — read as "let the strip overflow or scroll rather than shrink a
   tab below the finger minimum." `TabStrip.qml`'s own header comment
   already names the stakes: "The whole run had EIGHT PIXELS of slack in
   1280 … So a tenth page is the change to be careful with"
   (`TabStrip.qml:24-30`). MATRIX makes this the **9th** tab — territory
   this project has occupied before, transiently: commit `f72d5d3` ("SEQ
   page: the looper's transport, as a tenth tab") added SEQ while Voice was
   still a separate page, putting the strip at 9 tabs; commit `dbc5ed6`
   (the Voice/Playing merge) brought it back to 8 the next day. Nothing in
   that transient 9-tab state failed — `tests/test_header.py::
   test_the_tabs_fit_the_strip_they_are_given` only asserts `cell >= 60`
   (not 88, see below) and it held. So 9 tabs at ~87px is a
   previously-reached, evidently-tolerable state, not an unknown.
2. **Accept 87.2px, and stop treating `Theme.tabMinWidth` as load-bearing
   on this path.** 87px is comfortably above the 28px finger minimum this
   codebase applies everywhere else on this exact panel (`Header.qml:
   210-215`, `PresetPanel.qml:69`) — more than three times it. The 88px
   constant reads, on the evidence, as a design nicety from when tabs were
   sized to their captions rather than a hard usability floor: nothing in
   `tests/` currently asserts `cellWidth >= Theme.tabMinWidth`;
   `test_the_tabs_fit_the_strip_they_are_given` (`test_header.py:531-540`)
   asserts only `cell >= 60`, and 87.2 clears that with room. Accepting it
   avoids adding an overflow/scroll behaviour to a component
   (`TabStrip.qml`) whose whole design is "fits, or the last tab silently
   leaves the panel" (`TabStrip.qml:24-30`'s own comment; `CLAUDE.md`'s
   layout trap: "nothing on screen says when a budget stops being met").

**Recommendation: option 2 — accept 87px, and let `Theme.tabMinWidth`'s
claim to this path go.** Building overflow/scroll into a component that has
never needed it, to protect a floor that has no enforcement anywhere it
currently runs and no test asserting it, is more complexity than the actual
risk (a 1px-under-nominal cell, three times the real finger minimum)
justifies. The tradeoff, stated plainly: this leaves `Theme.tabMinWidth` as
dead code on the one path that matters, which is a small, quiet
inconsistency a future reader could reasonably question. Note it — a
comment at `TabStrip.qml:88-90` saying the floor is deliberately unenforced
on the justified path, and a NEW test pinning `cellWidth` at 9 tabs against
the 28px real floor rather than the 88px nominal one — rather than solving
it with new layout machinery.

**Testing note.** `tests/test_controls.py::
test_the_macro_bay_ends_where_the_tab_strip_begins` (`test_controls.py:
636-643`) pins only the strip's LEFT edge against the macro bay's left
edge; it asserts nothing about tab count or the right edge, so a 9th tab
does not break it. It also asserts nothing FOR the new tab. A new test
should assert something about MATRIX specifically — that it exists in the
rendered `tabs` list, that it sits at index 1 (immediately after PRESETS),
and that its cell clears the real finger minimum — the same shape
`test_the_browser_leads_the_strip` (`test_header.py:520-529`) already
asserts for PRESETS' own position.

### 3.2 `PatchDetail` shrinks from 3 on-strip views to 2 — the structurally invasive part

This is the most invasive piece of this design, and it is worth stating
that plainly before the mechanics: the grid's content stops being a MODE of
a modal and becomes a page in its own right, which moves both its parent
item and the state variable that gates its visibility.

**The QML segment strip.** `PatchDetail.qml`'s `viewChoices`
(`PatchDetail.qml:288-298`) currently holds three entries — `patch`/PRESET,
`points`/MATRIX, `matrix`/CONFIG — drawn by one `Repeater` as 72px
segments (`PatchDetail.qml:434-476`). The `points`/MATRIX entry is
deleted, leaving PRESET and CONFIG; the SAME `Repeater` mechanism draws two
segments instead of three, with no new component.

**The Python gate.** `ViewState.DETAIL_VIEWS` (`viewstate.py:79`) is
`("patch", "points", "matrix", "info")`. `"points"` leaves this tuple as
part of THIS change. (Whether `"info"` also leaves it is a consequence of
§3.3, not this section — see the cross-reference at the end of §3.3;
stated here so the two are not read as contradictory.)

**Everywhere currently gated on `ViewState.detailView === "points"`** — the
map for the implementation plan, found by grep, not resolved here:

| site | `PatchDetail.qml` line | what it is |
|---|---|---|
| `hero.collapsed` | 327-328 | The hero row collapses to 0 height while `Matrix.picking` is true AND the points view is up — the "picker takes the whole panel" behaviour. |
| `matrixVerify` | 495-498 | The VERIFY button (reads back the grid's writes). |
| `matrixHelpButton` | 555-558 | The HELP button (the axes, in Haken's own words). |
| `matrixStashButton` | 596-599 | PARK/STASH (WIP patches held in RAM). |
| `matrixArmButton` | 669-672 | ADD (arms an unused row for connection). |
| `detailReread` | 714-716 | Inverted gate: `visible: ViewState.detailView !== "points"` — RE-READ shows on the OTHER two views; VERIFY stands in its place on MATRIX. Once `"points"` can never be the value, this condition is vacuously always true and should simplify to unconditional visibility, not carry a dead comparison forward. |
| `detailRestore` (RESET) | 759-761 | Puts the patch back as stored — pinned to the matrix view by the owner's own prior request ("have restore stay on the matrix"). |
| `detailPointsBand` (`MatrixEditor` itself) | 1478-1480 | The grid. This is the actual content move: from a band inside `PatchDetail`, anchored to `hero.bottom` within the 1272×392 modal, to a full page under `AppShell.qml`, following the `ArpPage`/`SeqPage` precedent (§2's table). |

Every one of these seven sites needs to be **re-homed onto the main page's
own state** — read as `ViewState.page === "points"` (or whichever page id
is chosen, see §4) rather than `ViewState.detailView === "points"` — and,
for the six buttons (everything but the band itself and the two
already-page-level items), physically re-parented from `PatchDetail`'s hero
row into wherever the promoted MATRIX page draws its own header. This is
not a rename of a binding; it is moving six controls and their tap handlers
out of a 1272×392 modal into a full-page layout with its own space budget,
which is genuinely new layout work, not a substitution.

`Matrix.picking`/`Matrix.helping`/`Matrix.stashing`/`Matrix.arming`/
`Matrix.formulaDetail` — the model-level states these buttons toggle — are
UNCHANGED by this move; they live on the `Matrix` singleton already and are
read the same way regardless of which QML file draws the button that
toggles them. What moves is only the VIEW.

### 3.3 The new full-screen view — `GlobalView`

**Name.** This document adopts `GlobalView.qml`, matching the existing
one-word-noun pattern (`PatchDetail.qml`, `PresetPanel.qml`,
`DeviceMenu.qml`) and stating plainly what it is a view of. Confirm at plan
time (§4) — nothing about the design below depends on this exact name.

**Full-screen, not a modal — the key architectural shift.** Today both
`DeviceMenu` (a `Modal`, `panelWidth: 760; panelHeight: 320`,
`AppShell.qml:281-282`) and `PatchDetail`'s INFO view (part of the
1272×392 `detailModal`, `AppShell.qml:350-351`) are floating overlays
within the 1280×400 surface — a scrim, a bordered panel, insets. `
GlobalView` occupies the ENTIRE surface, the way `Screensaver.qml` already
does (`AppShell.qml:483-487`), replacing the current page's content rather
than floating a smaller box over it. It needs its own single CLOSE action
returning to whatever page/state was showing before, mirroring
`DeviceMenu`'s existing CLOSE (`DeviceMenu.qml:263-268`,
`onTriggered: root.dismissed()`).

**Internal layout: a two-segment DEVICE / DIAGNOSTICS toggle at the top.**
Reuse the exact pattern `PatchDetail`'s own LOG/WIRE toggle already proves
(`viewstate.py:81-94`'s `DETAIL_PANES`/`detailPane`; `PatchDetail.qml:
1775-1841`'s `paneChoices` `Repeater`, two small `Rectangle` segments,
62×30 today) — do not invent a new toggle control. `PatchDetail.qml:
1843-1857`'s status text beside the segments (WIRE's two rates, or LOG's
line count) is the pattern for a per-segment status line here too, if one
is wanted.

- **DEVICE segment = `DeviceMenu.qml`'s entire current content, unchanged
  in substance**, laid out across the full ~1280px width instead of
  squeezed into 760px: the STATUS grid (`DeviceMenu.qml:44-132`), the
  SCREENSAVER piece picker (`DeviceMenu.qml:134-231`), and the action row
  (`DeviceMenu.qml:233-269` — RE-READ DEVICE, SCAN PRESETS, Reboot; CLOSE
  becomes `GlobalView`'s own single close action rather than a
  segment-local one).
- **DIAGNOSTICS segment = `PatchDetail`'s INFO band's entire current
  content** (`PatchDetail.qml:1485-2057`, the file's own last ~570
  lines): the left provenance pane — THE INSTRUMENT / THE DUMP / THE
  CONFIGURATION / THE PATCH / THE LAST WRITE / REMOTE CONTROL / THE SOCKET
  / CONTROL TEXT (`PatchDetail.qml:1597-1744`) — and the right LOG/WIRE
  toggle pane (`PatchDetail.qml:1775-2057`), laid out with more room than
  the 1272×392 modal gave them.

**This preserves an existing documented distinction — it merges NAVIGATION,
not MEANING.** `DeviceMenu.qml:69-80`'s own comment explains, at length,
why `Device.identity` (the session's sticky answer, read once and held) and
the per-dump identity shown in INFO's provenance pane (`accountOfThe
Instrument()`, `PatchDetail.qml:1528-1535`, honest about a dump that
decoded without the identity CCs) are "deliberately not merged." State this
explicitly in the plan: the MERGE here is of the DOOR — one full-screen
surface reachable from every entry point below — and not of the CONTENT.
DEVICE keeps asking "what is this session talking to," DIAGNOSTICS keeps
asking "what did the last capture actually say," and they stay two
different questions with two different answers, now visible from the same
screen via one tap of the toggle rather than two different doors.

**Entry points, all converging on `GlobalView`, each landing on the section
that already makes sense for it today:**

| entry point | today opens | `GlobalView` lands on |
|---|---|---|
| The wordmark, `brandButton` (`Header.qml:38-50`, `onTapped: ViewState.deviceOpen = true`) | `DeviceMenu` | DEVICE |
| The activity slot (SCAN/READING/no-device, `Header.qml:191-321`, `activityTap` at 320) | `DeviceMenu` | DEVICE |
| The FAULT flash (`Header.qml:343-384`, `onTapped` at 381-383, "OPEN FIRST, AIM SECOND") | `PatchDetail`'s INFO view | DIAGNOSTICS |
| The REMOTE badge (`Header.qml:411-459`, `onTapped` at 456-457, same ordering discipline) | `PatchDetail`'s INFO view | DIAGNOSTICS |
| The resized INFO button (`PresetPanel.qml:283-304`, `onTapped` at 297-302) | `PatchDetail`'s INFO view | DIAGNOSTICS |

**AMENDED, later the same day: the wordmark's own entry point above no
longer exists.** The owner asked for `brandButton`'s `TapHandler` removed —
tapping the OSMOSE wordmark opens nothing now, and the plan's own PLAN
column above is stale for that one row. `activitySlot` (row two) is
unaffected and is now the header's SOLE door into `DeviceView`; the
resulting shell text is `Header.qml`'s own wordmark comment. See CLAUDE.md's
GLOBAL NAVIGATION entry for the current account.

**AMENDED AGAIN, 2026-08-07: `DeviceView` itself is gone.** The owner's
further instruction — "move Device button to a tab in INFO and rename INFO
to SYSTEM" — is the move this doc's own opening paragraph names as the
alternative it did NOT take: "the MERGE here is of the DOOR... and not of
the CONTENT... DEVICE keeps asking... and DIAGNOSTICS keeps asking... two
different questions... now visible from the same screen via one tap of the
toggle rather than two different doors" describes exactly the shape the
owner asked for a day later, just not chosen this time — a toggle inside
one screen was rejected in favour of two independent full-screen
destinations (`deviceOpen`/`infoOpen`, this doc's own §3.3/§3.4 further
down), and it is THAT split which is undone now. `activitySlot` (row two of
the table above) opens `InfoOpen`/`infoView = "device"` today, the same
`infoOpen = true; infoView = wanted` idiom rows three through five already
used for DIAGNOSTICS — DEVICE is now a fourth row in that same shape rather
than a shape of its own. See CLAUDE.md's GLOBAL NAVIGATION entry (2026-08-07
addendum) and `viewstate.INFO_VIEWS`'s own docstring for the current
account.

**The deep-link mechanism, and the exact pitfall it must avoid.** This
needs a state property naming which section to land on, set either before
or atomically with the "open" flag — `ViewState.detailView`'s own pattern
is the direct precedent, with a documented hazard the new property has to
inherit the same care against: `ViewState.detailOpen`'s setter resets
`detailView` to index 0 on EVERY open (`viewstate.py:208-216`), so a caller
that sets the view BEFORE opening gets silently overridden. `PresetPanel.
qml:277-282` states this in prose beside its own INFO button ("THE ORDER OF
THE TWO ASSIGNMENTS IS THE MECHANISM"), and `Header.qml:378-383` /
`Header.qml:451-457` (the FAULT and REMOTE taps, each commented "OPEN
FIRST, AIM SECOND") are two more live instances of getting this right. A
new `ViewState.globalOpen`/`ViewState.globalPane` pair — directly parallel
to `detailOpen`/`detailView`, with the identical reset-on-open discipline —
is the natural shape; every entry point in the table above must set
`globalOpen = true` THEN `globalPane = "..."`, in that order, exactly as
the three existing INFO-opening call sites already do for `detailOpen`/
`detailView`.

**A necessary consequence for §3.2, made explicit so the two sections do
not read as contradictory.** §3.2 states that `ViewState.DETAIL_VIEWS`
drops `"points"`. Once DIAGNOSTICS carries the INFO band's own content,
`"info"` has nowhere left to be a `PatchDetail` view EITHER — its entire
rendered content (`PatchDetail.qml:1485-2057`) moves into `GlobalView`,
and the three entry points that used to set `detailView = "info"` are
REPOINTED (per the table above) to open `GlobalView` on DIAGNOSTICS
instead. So after BOTH changes land, `DETAIL_VIEWS` ends at `("patch",
"matrix")` — two entries — and `PatchDetail.qml`'s own `detailInfoBand`/
`sidePane` block is deleted from that file rather than kept as a second,
now-unreachable copy of the same ~570 lines. The plan must sequence this
so there is never a moment where INFO is reachable from nowhere: build
`GlobalView`'s DIAGNOSTICS segment and repoint the three entry points
BEFORE or ATOMICALLY WITH removing `PatchDetail`'s own INFO band.

**Header-slot arbitration is UNCHANGED by any of this.** `CLAUDE.md`'s
documented priority — FAULT outranks SCAN outranks REMOTE outranks READING
(`Header.qml:224-233`) — still governs which ONE of `activitySlot`/
`faultSlot`/`remoteSlot` shows in the header at any moment. This design
only changes where each one's tap LANDS once `GlobalView` exists, never the
arbitration that decides which slot is drawn. Stated explicitly so a future
reader does not mistake a re-routed tap target for a change to that
priority order.

### 3.4 INFO resized to tab-bar target size

**Today**: `infoButton` (`PresetPanel.qml:283-304`, `objectName:
"infoButton"`) is 76×30, sitting in the 86px-wide `nameLane` column
(`PresetPanel.qml:140`) beside its sibling `patchButton` (also 76×30,
`PresetPanel.qml:222-234`) — the two are already the same size as each
other today.

**Target**: ~87×40, matching §3.1's post-promotion tab cell (the two
changes land in the same implementation, so the CURRENT number after
MATRIX is added is the right one to match, not today's 99.1px). This means
widening `nameLane` from 86px, which sits inside `PresetPanel.qml`'s
documented, already-tight 190px budget (`CLAUDE.md`: "the preset panel's
own 190px went — 186 of 190"; `PresetPanel.qml:9-14`'s own arithmetic
claims 182 of 190 used, "FOUR to spare," which is LESS slack than
`CLAUDE.md`'s measured number implies is available). Widening INFO's
button needs either shrinking something else in that column or accepting
that the whole panel's budget needs re-measuring; this document states the
constraint and names the tool (`measure_panel.py`) rather than inventing a
number nobody has measured against the new width yet.

**Does `patchButton` also resize?** The owner asked specifically about
INFO. Recommendation: **yes, both should match** — they are visual
siblings in the same column today, already the same size as each other,
and a 76×30 PATCH beside an 87×40 INFO would read as a layout mistake
rather than a deliberate choice. This is a recommendation for the owner to
confirm at plan review, not a decision made in the negotiating
conversation — flagged explicitly in §4.

---

## 4. Open questions and recommendations requiring plan-time confirmation

Each of these has a stated recommendation above; listed together here so
plan review can confirm or override them in one pass.

1. **The 88px `Theme.tabMinWidth` floor** (§3.1): accept 87.2px on the
   justified path and stop treating the constant as load-bearing there,
   rather than adding overflow/scroll behaviour to `TabStrip.qml`. Add a
   comment at `TabStrip.qml:88-90` stating the deliberate non-enforcement,
   and a new test pinning `cellWidth` at 9 tabs against the real 28px
   floor. **Recommended; low risk given the precedent of a prior,
   uneventful 9-tab state (`f72d5d3`/`dbc5ed6`).**
2. **Whether `patchButton` also resizes to match INFO** (§3.4):
   recommended yes, for visual consistency between siblings that are
   already matched today. **Needs explicit owner confirmation** — the ask
   named INFO only.
3. **The new full-screen view's exact name** (§3.3): `GlobalView.qml`,
   chosen here for consistency with existing one-word-noun files. **Confirm
   or rename at plan time**; nothing in the design depends on this string.
4. **The exact page id for the promoted MATRIX tab** (§3.1, §3.2):
   recommended reuse of `"points"` as the PAGE id (not just the retired
   `detailView` id), for continuity with every existing citation
   (`render_ui.py --points`, `Matrix.points`, the test suite). Checked
   against `Params.tabs`/`param_map.tab_pages`'s namespace — `osmose.yaml`'s
   current `pages:` list is `macros, fx, eq, output, assign, playing, arp,
   seq, presets`; no collision. **Recommended; low risk.**
5. **Whether `measure_panel.py`'s 190px budget needs a number change**
   (§3.4): the budget is already measured tighter (186 of 190) than the
   file's own comment claims (182 of 190, "FOUR to spare"), and widening
   `nameLane` spends more of it. This document states the constraint and
   names the tool; **no number is invented here** — re-run
   `measure_panel.py` once the width is implemented and let it report the
   real figure.
6. **The `EXTRA_PAGES` colour choice for the promoted MATRIX tab** (§3.1,
   §2's table): recommended `{"points": "shaping"}`, reusing the grid's
   own existing category colour rather than the wheel slot the
   Voice/Playing merge freed. **Recommended; confirm at plan time** — this
   is new work either way (MATRIX has no tab hue today) and the plan
   should pick one explicitly rather than leaving `Theme.pageColour
   ("points")` to fall back to grey by omission.

---

## 5. What this design deliberately does NOT touch

- **Header-slot arbitration order.** FAULT > SCAN > REMOTE > READING
  (`Header.qml:224-233`) is unchanged; only where a tap on each slot LANDS
  moves (§3.3).
- **`DeviceMenu`'s and INFO's actual field CONTENT.** Every reading, every
  action, every label inside the STATUS grid, the screensaver picker, the
  action row, and the provenance/LOG/WIRE panes is unchanged — only the
  CONTAINER changes, from two separate overlays (a 760×320 modal and a
  view inside a 1272×392 modal) to two segments of one full-screen surface.
- **PRESET and CONFIG**, which stay exactly where they are today — the two
  remaining segments of `PatchDetail`'s own strip, reached through PATCH,
  unaffected by any of the three changes above.
- **The grid's own state machine** — `Matrix._pending`, `CellIntent.
  claims`, `Engine.cell_now`, the debounced readback, `Matrix.picking`/
  `helping`/`stashing`/`arming`/`formulaDetail`. §3.2 moves the QML that
  DRAWS these states from a modal band to a full page; it does not touch
  what any of them mean or how they are set.
- **The MODULES prototype** (`Ui.modulesEnabled`, `MatrixModules.qml`,
  behind its own flag, off by default, being reworked on the
  `modular-matrix-editor` branch). It sits INSIDE the promoted MATRIX
  page's own `GRID`/`MODULES` toggle (`Matrix.modulesMode`) exactly as it
  sits inside `detailPointsBand` today; promoting the page around it does
  not touch the toggle or the flag.
- **The 88px `Theme.tabMinWidth` constant's VALUE**, only its enforcement
  on one path (§4, item 1). The number itself is not questioned here.

**AMENDED, LATER THE SAME DAY, TWICE OVER: neither of the two bullets
above held for long.** `PatchDetail.qml` itself retired hours after this
document — PRESET and CONFIG did not stay on its own strip; they folded
into `InfoView.qml` alongside a new DIAGNOSTICS tab (`docs/superpowers/
specs/2026-08-06-formula-editor-design.md` §5.1's own amendment has the
account, and CLAUDE.md's "CONSOLIDATED FURTHER" section the fuller one).
And the MODULES prototype's own toggle did not stay a GRID/MODULES pair
either: CONFIG and FORMULAS both left `InfoView` again, hours after THAT,
for this same corner control — `Matrix.modulesMode` is one of THREE
states the toggle now cycles through rather than one of two, and
`Matrix.infoMode` is the new flag for the other two. (The corner-toggle
design doc this move is recorded against was itself removed 2026-08-11,
along with the toggle it describes — see CLAUDE.md's MODULES-removal
note; git history has it.) The reasoning here (the toggle is the grid's
own mechanism for swapping its rectangle, and promoting the PAGE around
it does not touch what the toggle itself does) is exactly what made
CONFIG and FORMULAS obvious candidates to join it later.

---

## 6. Testing notes

What is likely to need updating, found by grep — not written here, per this
document's scope.

- `tests/test_controls.py::test_the_macro_bay_ends_where_the_tab_strip_begins`
  (`test_controls.py:636-643`): unaffected by tab count (pins only the left
  edge); a NEW test is needed asserting MATRIX's presence, position and
  minimum width, in the shape `test_the_browser_leads_the_strip`
  (`test_header.py:520-529`) already uses for PRESETS.
- `tests/test_header.py::test_the_tabs_fit_the_strip_they_are_given`
  (`test_header.py:531-540`): asserts `cell >= 60`; still passes at 87.2px,
  no change required, and is the evidence behind §4 item 1's recommendation.
- `tests/test_design.py` (around lines 175-214): derives the patch detail's
  392px content budget from `hero = 52`, and the matrix view's own hero-row
  arithmetic (VERIFY/HELP/PARK/ADD/RESET widths) from the SAME 1272-wide
  modal. Once the grid's hero-row buttons move to a full page (§3.2), this
  arithmetic changes shape entirely — a full-page header has a materially
  different width budget than a 1272×392 modal's hero row, and this file's
  assertions will need rewriting rather than adjusting.
- `tests/test_modals.py` (around lines 393-430): the reachable-targets
  sweep asserts `"detailViewSegment"` and `"detailTag"` are present on an
  open `detailModal`, then separately switches to `ViewState.detailView =
  "points"` and asserts `matrixVerify`/`matrixHelpButton`/`detailRestore`/
  `detailClose` are reachable. Once `"points"` is not a valid `detailView`
  value and those four buttons live on a full page instead, this second
  block needs a parallel sweep against the promoted MATRIX page rather
  than against `detailModal`. The same file's `@pytest.mark.parametrize`
  list at `test_modals.py:95-102` (`("deviceOpen", "deviceModal"), (
  "scanOpen", "scanModal"), ("detailOpen", "detailModal")`) — the
  `test_a_modal_leaves_NOTHING_beneath_it_reachable` gate — will need a
  fourth case, or a differently-shaped gate entirely, once `GlobalView` is
  a full-screen replacement rather than a `Modal` keyed on a boolean flag
  the same way the other three are.
- `tests/test_preset_panel.py`: `test_a_target_the_finger_actually_reaches`
  (around line 209) and `test_INFO_opens_the_detail_ALREADY_on_the_info_
  view` (around line 227) assert `patchButton`/`infoButton` geometry and
  the exact "just under PATCH" position; both need updating for the new
  size, and the latter's assertion that `detailView == "info"` needs
  replacing with whatever `GlobalView` deep-link property §3.3 lands on.
- `tests/test_control_server.py`: `test_view_detail_opens_FIRST_and_aims_
  SECOND` and `test_an_unknown_detail_view_is_refused_rather_than_silently_
  ignored` (around lines 489-500) exercise `DETAIL_VIEWS` through the
  control socket's `view.detail` verb with `view="info"` and `view="points"`
  respectively; both ids leaving `DETAIL_VIEWS` means these tests, and the
  `view.detail`/`view.close` verbs' own documentation (`docs/api/`, if it
  enumerates `DETAIL_VIEWS`), need a companion verb for `GlobalView` (a
  `view.global` or similar) if the control socket is meant to keep reaching
  DEVICE/DIAGNOSTICS at all — `test_view_close_shuts_every_modal` (around
  line 508) already uses `view="points"` as its example and will need a
  different example view.
- `DETAIL_PANES`/`detailPane` is read beyond `PatchDetail.qml` and
  `viewstate.py` — `osmose/qt/probe.py`, `tests/test_remote_badge.py`,
  `tests/test_wire_view.py`, and `scripts/render_ui.py` all
  reference it; if `GlobalView`'s DEVICE/DIAGNOSTICS toggle gets its own
  parallel property rather than reusing `detailPane` directly, each of
  these four needs checking for whether it assumed `detailPane` always
  meant "the LOG/WIRE choice inside `PatchDetail`."
- `scripts/render_ui.py --points`/`--modules` currently set
  `models.view.detailView = "points"` (`render_ui.py:623-624`) to reach the
  grid; once MATRIX is a page, this needs to set `models.view.page =
  "points"` (or whichever id §4 item 4 settles on) instead, and the
  `--info`/`--wire` flags need the equivalent update for `GlobalView`.

---

## Spec self-review

Read back against this project's own standard — no placeholders, no
internal contradiction, no unresolved ambiguity a reader could take two
ways, no scope creep beyond what was asked and what implementing it
necessarily touches:

- The `points`/`matrix`/MATRIX/CONFIG naming was checked against both
  citation sources (`PatchDetail.qml:281-287`, `viewstate.py:58-66`) and
  used consistently throughout — every mention of "MATRIX" in this
  document means the id `points`.
- §3.2 and §3.3 initially read as if they disagreed about `DETAIL_VIEWS`'
  final shape (one says "drops `points`, leaving PRESET and CONFIG," the
  other implies `"info"` also leaves). This is resolved explicitly at the
  end of §3.3 with the exact final tuple stated (`("patch", "matrix")`)
  and the sequencing risk it creates named directly, rather than left for
  a reader to reconcile.
- Every numeric claim (cell widths, budget totals, line ranges) was
  computed or read from the source in this session rather than carried
  over from the task description unchecked — two citations in the
  originating conversation (`PatchDetail.qml:277-282` for the ordering
  hazard, and the exact `TabStrip.qml` line for the `Theme.tabMinWidth`
  ternary) pointed at the wrong lines and are corrected here to
  `PresetPanel.qml:277-282` and `TabStrip.qml:88-90` respectively, verified
  against the file as it stands.
- Every "recommended" item is stated as a recommendation with its
  reasoning, not smuggled in as a decision — §4 collects all six in one
  place so plan review does not have to hunt through §3 for them.
- No code was written, edited, or scaffolded to produce this document.
