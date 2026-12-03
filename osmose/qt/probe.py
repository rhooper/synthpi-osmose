################################################################################
# probe.py — the one way anything reaches into the live QML tree.
#
# ─── WHAT THE TREE IS AND IS NOT FOR ─────────────────────────────────────────
#
# Tests and `render_ui.py` drive STATE through the singletons — `ViewState.page`,
# `Device.set_syncing`, `Stale.set_facets`. The tree is the API for GEOMETRY AND
# PRESENCE, which is what a tree is actually good for: is the strip on screen,
# how wide is it, does this control answer a finger. Nothing calls
# `window.setProperty` any more.
#
# ─── WHY THE NAMES ARE A REGISTRY AND NOT STRING LITERALS ────────────────────
#
# v1 has 31 `findChild`-by-`objectName` call sites spread across the suite and
# the screenshot script, each with the name spelt out. Renaming an
# `objectName` — which is a thing you do while rearranging QML, without
# thinking of it as an API change at all — breaks whichever of those 31 nobody
# ran that week, and it breaks them by returning `None`, so the failure surfaces
# as `AttributeError: 'NoneType'` several frames away from the cause.
#
# `WELL_KNOWN` makes the set of names a declared thing, policed BOTH ways by
# `tests/test_probe.py`:
#
#   * every name here occurs EXACTLY ONCE in the live tree — so a name that
#     stopped being rendered fails, and so does one accidentally used twice,
#     which is worse: `find()` would return whichever the walk reached first and
#     a test would go on passing against the wrong item.
#   * every `objectName:` appearing anywhere in `qt/qml/**` appears here — so a
#     name added to the QML without being declared fails, rather than becoming a
#     32nd undocumented literal.
#
# The value beside each name is what it is FOR. It is read by nothing; it is
# there because "why does this item have a name" is the question the next
# reader asks, and the answer belongs beside the name rather than in the QML
# file the name was moved out of.
################################################################################

from PySide6.QtCore import QObject

#: Every `objectName` the v2 surface declares, and why it has one.
#:
#: GROWN PER MILESTONE. B1 is the shell and the header; each later stage adds
#: its own block, and the bidirectional test fails the moment the two lists
#: disagree in either direction.
WELL_KNOWN: dict[str, str] = {
    # ── B1: the shell ────────────────────────────────────────────────────
    "surface": "the 1280x400 item everything is drawn in, and the ONE thing "
               "that is rotated. Its size is the pixel budget every layout "
               "test measures against.",
    "appShell": "composition: the header, the bays and the overlay order. "
                "Named so a test can assert what `ViewState.modal` disables.",

    # ── B1: the header ───────────────────────────────────────────────────
    "header": "the 52px strip. Invisible AND inert while browsing — left "
              "visible, its tab strip sits directly over the browser's search "
              "box, so tapping search changed page.",
    "presenceMark": "the instrument's own mirrored-E mark, drawn in three "
                    "rectangles. Green means the DSP ping was heard. Two tests "
                    "read its `markColour`.",
    "wordmark": "the OSMOSE text itself, a plain label since 2026-08-06 — "
                "it carried the DSP load bar as a child and a TapHandler of "
                "its own (`brandButton`) before both were removed by "
                "request the same day.",
    "activitySlot": "the one lane for whatever the device is busy with. One "
                    "slot, because three separate items in that row made "
                    "PRESETS slide sideways every time the device drew breath.",
    "activityText": "what that lane says. Asserted by the layout tests, which "
                    "check it FITS: an elided message is visible and an "
                    "overlap is not.",
    "faultSlot": "the fault flash — an exception, beside the name of the "
                 "instrument. It takes the activity lane's slot for FLASH_S "
                 "(4 s), armed and expired by Log.poll on the tick, because "
                 "the appliance has no other channel: RESTORE's TypeError "
                 "answered every finger from B5 to 2026-08-03 and the only "
                 "symptom was a modal that did not shut. Tapping it opens "
                 "the log it points at.",
    "faultFlashText": "what the flash says: FAULT, or `n FAULTS` — a count, "
                      "never the message, because the lane's ~152px ceiling "
                      "would elide any real line into noise. The fit test "
                      "asserts it at the two-digit count, its widest form.",
    "remoteSlot": "the REMOTE badge — somebody else has the instrument. The "
                  "fault flash's twin in the same slot, differing in exactly "
                  "two ways: it PERSISTS, because it reports a STATE and a "
                  "state indicator that times out is a lie the moment it "
                  "does; and it is never drawn for `share`, which changes "
                  "nothing about the instrument and would train the eye to "
                  "ignore the badge. Ranked below a SCAN and above READING. "
                  "Tapping it opens INFO, which is where WHO and WHERE THE "
                  "SOCKET IS are answered.",
    "remoteBadgeText": "what it says: REMOTE, or REMOTE · OFFLINE — the "
                       "difference between a client that has stopped us "
                       "SENDING and one that has stopped us DRAWING too. "
                       "The macro accent and never Theme.alert: a fault is "
                       "wrong and this is merely true.",
    "tempoButton": "the tempo's target — a link to the page that owns it. It"
                   "was the one reading on the surface you could see and not "
                   "reach.",
    "tempoRow": "the reading itself — number, dot and unit. Named separately "
                "from its button because the tests read the ANIMATION timings "
                "off it, and the button is the target rather than the readout.",
    "bpmReadout": "the number. Read by the clock tests.",
    "beatDot": "the pulse. Its flash is evidence that a pulse left the port, "
               "never a local timer, so a dead arp does not look alive.",
    "tabStrip": "the run of tabs, from the macro rule to the panel edge. Its "
                "width is a budget with eight pixels of slack in 1280.",

    # ── B2: the controls ─────────────────────────────────────────────────
    "macroBay": "the six knobs that never leave, because they are what you "
                "reach for while playing. Its LEFT EDGE is the macro rule the "
                "whole surface is built against.",
    "detailBay": "the page's own control row, starting at x = 0. Anchored "
                 "flush right it was the row's CONTENTS that decided where the "
                 "row began, so changing tab slid every control sideways.",
    "buildStamp": "`git describe`, bottom left of the panel and drawn over "
                  "whatever is there. Findable and ignorable, which no tile "
                  "can be — it used to ride on the FX picker and moved with it.",

    # ── B3: the preset panel ─────────────────────────────────────────────
    "presetPanel": "the ~449px to the left of the macro rule. Named so a test "
                   "can count what on it takes a tap: three targets, and a "
                   "panel-wide handler would fire ALONGSIDE whichever was hit.",
    "presetPanelColumn": "the block itself, and the thing that is MEASURED. "
                         "190px with six to spare and no scrolling, so an "
                         "overrun is drawn over the row below rather than "
                         "clipped — no error, no warning, nothing on screen.",
    "patchRibbon": "the badge: sixty-one stripes, one per matrix column, one "
                   "device pixel each. Hidden and NOT removed when stale, "
                   "because dropping its 8px slides the name up under the eye.",
    "presetTranspose": "the loaded preset's transposition beside its "
                       "name — `\u22121 OCT`, `+4 ST` — shown only when it "
                       "has one. Always on, where `voiceTranspose` fades "
                       "with the notes; the owner kept both.",
    "presetName": "the name, at 40px shrinking to 28 rather than eliding. "
                  "Asserted to be hidden rather than BLANKED when stale: the "
                  "type shrinks to fit, so an empty string re-lays-out the "
                  "block and the name returns at a different size.",
    "presetCredit": "the author line. Hidden with the tags rather than with "
                    "the name, because both describe the preset. THE ONLY "
                    "COPY on the surface since 2026-08-03 — the hero row's "
                    "`by …` came off by request, and could because this one "
                    "is on every page.",
    "tagGrid": "the tag lane — a Row, never a Grid with both dimensions "
               "pinned, which does not re-lay-out when its delegates arrive "
               "late and reported 353x0 with eleven visible chips inside it.",
    "panelStar": "the loaded preset's OWN favourite, under SYSTEM in the same "
                 "column (2026-09-26, the owner's placement). Favourites are "
                 "OURS — the protocol has no such concept — and this is the "
                 "one place the flag is offered on the RESTING surface; the "
                 "browser's cell and `detailStar` both need a screen change. "
                 "Offered only for a preset whose slot is known.",
    "panelSave": "the + beside the star (2026-11-23): the star's 87x40 split "
                 "into two 41px targets and a 5px gap, so the column is "
                 "still 84 and the panel still 190. Opens `saveSettingModal`, "
                 "and is offered on the star's own rule — a known slot — "
                 "since a setting is filed under its preset's slot.",
    "presetApplyNote": "what a saved setting could not do, or why a save or "
                       "rename was refused — `CurrentPreset.applyNote`, in "
                       "the faint ink on the credit's line, since the 190 "
                       "has no other. Hidden while empty.",
    "infoButton": "the way into `InfoView`, on DIAGNOSTICS. Asks about THIS "
                  "sound and THIS session, where the PRESETS tab and the "
                  "tag chips get you a different sound. `patchButton` "
                  "(PATCH), its sibling in this column, LEFT 2026-08-06 — "
                  "its destination (PRESET, CONFIG) folded into the same "
                  "screen this button already opened, the owner's own "
                  "words: 'INFO will contain the tabs from PATCH and INFO'. "
                  "`infoOpen` first and the tab second, because opening "
                  "`InfoView` deliberately resets it to DIAGNOSTICS — and Qt "
                  "paints no frame until the stack unwinds, so the screen "
                  "arrives already on the right tab.",

    # ── B4: the browser ──────────────────────────────────────────────────
    "presetBrowser": "the whole screen, for finding one preset among ~600. It "
                     "TAKES OVER the panel rather than sharing it, and is last "
                     "in AppShell so it is above everything — the tab strip "
                     "sits directly under its search box and, left visible, "
                     "took the tap meant for search and changed page.",
    "presetGrid": "the results. A `GridView` over the `Library` model itself, "
                  "so a filter is one reset rather than a rebuilt array of "
                  "dicts — and its `count` is the model's own, which is why "
                  "the count line needs no guard against an undefined array.",
    "searchField": "the box. Tapping it enters TYPING, which is a mode you "
                   "leave by the Done key and never implicitly, or the "
                   "keyboard would vanish under your hand mid-word.",
    "resultCount": "`shown / total`, and the whole feedback loop for typing: "
                   "it says whether the next letter is worth pressing.",
    "favouritesToggle": "ours, not the protocol's — the Osmose has no such "
                        "concept — so it sits with the filters rather than "
                        "pretending to be a device tag. Its number is of the "
                        "WHOLE library, so narrowing to nothing must not "
                        "report that you have no favourites.",
    "browserClose": "the way out. Lands on FX rather than where you came "
                    "from: the two ways IN are the PRESETS tab and a tag chip, "
                    "and after either the next thing you do is play.",
    "wifiStatus": "DEVICE's WI-FI line: the network and its bars, or why "
                  "there is none (`Wifi.reason`).",
    "wifiOpen": "DEVICE's WI-FI… — opens `wifiView` over the tab.",
    "wifiView": "SYSTEM → DEVICE → WI-FI…: a takeover of the DEVICE area. "
                "Leaving the tab closes it.",
    "wifiRescan": "asks the radio to look again (bounded at 20 s).",
    "wifiClose": "back to DEVICE. Never cancels an operation in flight.",
    "wifiBusy": "\"working…\" while an operation runs; actions are off.",
    "wifiResult": "what the last operation did, in words — including the "
                  "undo of a failed join.",
    "wifiChooser": "a saved network's choice: CONNECT, CHANGE PASSWORD, FORGET.",
    "wifiWarning": "what a second tap will do — and, on the network the "
                   "panel is connected THROUGH, that it will go offline.",
    "wifiConnect": "activates the saved network's most recent profile.",
    "wifiChangePassword": "opens the entry to replace the saved key; on the "
                          "active network it warns first.",
    "wifiForget": "ASKS TWICE, then deletes every profile for the network.",
    "wifiBack": "back to the list.",
    "wifiPasswordEntry": "the `TextEntryEditor` for a key: masked, untrimmed, "
                         "JOIN/SAVE only once it is a valid WPA key.",
    "searchKeyboard": "the browser's search keyboard. Return or Escape on a "
                      "USB keyboard is its DONE.",
    "saveSettingEditor": "`saveSettingModal`'s `TextEntryEditor`.",
    "renameSettingEditor": "`settingActionsModal`'s RENAME `TextEntryEditor`.",
    "keyboardDone": "leaves typing without clearing the search. The keyboard "
                    "costs a third of the screen and is only there while it is "
                    "wanted.",

    # ── INFO: PRESET, one of `InfoView`'s two tabs ─────────────────────────
    # `detailModal` — the 1272x392 `Modal` PRESET and CONFIG used to live
    # inside — RETIRED 2026-08-06 along with `PatchDetail.qml` itself: their
    # content moved into `InfoView.qml`, full-screen, alongside a new
    # DIAGNOSTICS tab (`Diagnostics.qml`'s own content, unchanged — see
    # `detailInfoBand` below). The objectNames did not move with the file
    # rename; every test and this registry still address them by these
    # names. A fourth tab, FORMULAS, joined the SAME day — and CONFIG and
    # FORMULAS both left AGAIN, the same day, for `MatrixEditor.qml`'s own
    # corner toggle (`matrixModeToggle`, `matrixConfigBand`,
    # `matrixFormulasBand`, below) — so `InfoView` is back to two.
    "detailBand": "PRESET's six curated columns. Hidden rather than unloaded "
                  "when the other tab is up, because both are cheap and "
                  "the toggle is meant to feel like a toggle.",
    "detailReread": "fetches a fresh dump. It belongs beside the numbers it "
                    "refreshes and beside the count of how many messages the "
                    "last one took — not on a long press, which on a panel "
                    "with no hover, no tooltips and no manual is a gesture "
                    "nobody finds. UNCONDITIONALLY VISIBLE across both "
                    "tabs; `MatrixPage.qml`'s own VERIFY commissions the "
                    "identical read and also judges it, on a different page "
                    "entirely.",
    "detailRestore": "RESET — recalls the preset's own slot, which is the "
                     "whole of what 'put it back as it is stored' means. ON "
                     "`MatrixPointBand`'s own page cluster since 2026-08-07 "
                     "(`MatrixPage.qml`'s header before that, `PatchDetail` "
                     "before 2026-08-06), pinned to the matrix editor by the "
                     "owner's own request ('have restore stay on the "
                     "matrix'): what it discards is the grid's blind "
                     "writes. Visibly unavailable when the slot is unknown "
                     "rather than silently doing nothing — `CurrentPreset."
                     "canRestore` is exactly `address.placed`, so this is "
                     "the ONLY on-page trace left of the two states the "
                     "removed address text used to name in words ('no slot "
                     "known yet' / 'not in the database'). The objectName "
                     "keeps the old label because it is what every test and "
                     "this registry address.",
    "matrixPageCluster": "RESET / HELP / VERIFY / PARK, docked at "
                         "`MatrixPointBand`'s own right edge behind a "
                         "hairline divider from FORMULA/MUTE — the page's "
                         "own verbs kept apart from the selected cell's. "
                         "34px tall, single-line, since 2026-08-07 (down "
                         "from 42px two-line on `MatrixPage.qml`'s old "
                         "header): every subtext this shed became a border "
                         "colour or an inline count instead — see the "
                         "design document's own ledger. Hidden only while "
                         "`Matrix.picking`; CONFIG/FORMULAS already "
                         "collapse the whole point band around it.",
    "detailClose": "the only way out of `InfoView` — the screen disables "
                   "everything behind it and dismissing by tapping outside "
                   "is refused, because what is behind is a live "
                   "instrument. An ✕ in 64x42. `enabled: false` under "
                   "`ViewState.modal` is what makes that survivable, "
                   "exactly as it was when the labelled CLOSE sat over the "
                   "PRESETS tab.",
    "detailStar": "favourites are OURS; the protocol has no such concept. "
                  "Offered only for a preset whose slot is known, since there "
                  "is nothing to hang the flag on otherwise.",

    # ── The FORMULAS view — the standalone editor, 2026-08-06, re-homed onto
    # `InfoView` after being built against a `PatchDetail.qml` that had
    # already retired by the time it landed — and re-homed AGAIN, the same
    # day, onto `MatrixEditor.qml`'s own corner toggle. See `Matrix.infoMode`.
    #
    # REDESIGNED 2026-08-07 — the chip rail moved to the left edge as two
    # vertical bank grids, the detail PAGINATED into SHAPE/AXES/MACROS, and
    # a structure bar sits above them. `FormulaFace` is no longer embedded
    # here (`formulasViewFace` retired with it) — every field it drew
    # read-only now has its own editable row on one of the three pages; the
    # component itself is unchanged and still embedded by the grid's own
    # FORMULA button and the picker's long-press peek.
    "matrixFormulasBand": "`MatrixEditor.qml`'s FORMULAS occupant: all "
                          "forty-four formulas, browsable with no cell "
                          "selected anywhere, and the ONE place on this "
                          "panel a formula can be WRITTEN — Part B of the "
                          "formula editor design. `Matrix.infoMode` is "
                          "`formulas`.",
    "formulaRail": "the left edge — two vertical bank grids (FORMULA, "
                   "FORMULA ′) of `formulaChip`, six columns each, turned "
                   "90° from the old horizontal row.",
    "formulaDetail": "everything to the right of the rail once a formula is "
                     "browsed — the identity, the page tabs, the structure "
                     "bar and the page's own rows.",
    "formulaLetterBadge": "the browsed formula's own letter, in its hue — "
                          "the identity row's left half.",
    "formulaPageTabs": "SHAPE / AXES / MACROS, with step arrows either "
                       "side and a `N / 3` count — this app's own "
                       "segmented-tab idiom rather than dots.",
    "formulaStructureBar": "W, X, Y and Z as four dots joined by the "
                           "operator into BLEND — a spatial answer to "
                           "\"what is this formula built of\", persistent "
                           "across all three pages, in the formula's own "
                           "hue throughout (BLEND included — no second "
                           "'selected' colour competing with it).",
    "formulaRowsArea": "the page's own scrollable rows — `formulaFieldRow` "
                       "on SHAPE/AXES, `formulaMacroRow` on MACROS (both "
                       "REPEATED — see `probe.REPEATED`). Hidden whole "
                       "while a field's editor holds the rectangle "
                       "(`formulaEditorPanel` below).",
    # ── The field editor's takeover, 2026-08-09 — docs/superpowers/specs/
    # 2026-08-09-formula-value-editor-redesign-design.md. Tapping any field
    # row swaps the LIST for that one field's own editor at the full detail
    # width — the same "one occupant, the whole rectangle" idiom
    # `Matrix.picking` makes of the grid — with the kind-specific body
    # (choice chips / the macro picker / the w_height KnobDial / the delay
    # tap's steps) in a Loader, which is why those inner names are REPEATED
    # + UNREACHABLE below while this chrome is plain WELL_KNOWN: the panel
    # itself is always instantiated and visibility-gated.
    "formulaEditorPanel": "the takeover — one field's own editor holding "
                          "the whole rows rectangle while `editingKey` "
                          "names a listed field.",
    "formulaEditorHead": "the takeover's header band: the field's name, "
                         "its current reading ringed in the formula's own "
                         "hue, and BACK.",
    "formulaEditorReading": "the current reading, ringed in the formula's "
                            "own hue — the row's 'known value, coloured' "
                            "idiom given a whole band.",
    "formulaEditorBack": "the ONE way out with nothing committed — a "
                         "committed value also returns, from its own "
                         "editor (the matrix window's own one-way-out "
                         "lesson, 2026-08-09).",
    "formulaInUseWarning": "which cells actually use this formula — "
                           "`Matrix.formulaBrowse.usedBy`, bright red, "
                           "bottom-justified with a 1px gap. The "
                           "'this formula is in use...' sentence that used "
                           "to precede it, and the write status/recall note "
                           "that used to follow it (§5.5/§5.6), are all gone "
                           "2026-08-09 — the owner's own call, vertical "
                           "space. `Matrix.formulaWriteNote`/"
                           "`formulaEverWritten` are unchanged in the "
                           "model, just no longer shown on this page — see "
                           "the file's own header.",

    "detailInfoBand": "the PROVENANCE, as a tab of its own. It was a 15px "
                      "strip under all three other views saying a different "
                      "thing on each, and it cost every one of them fifteen "
                      "pixels on a page where the matrix grid is counted in "
                      "28px rows. As a tab it says all three accounts at "
                      "once — the dump, the configuration, the patch — plus "
                      "what became of the last write. `Diagnostics.qml`'s "
                      "own root, DIAGNOSTICS, one of `InfoView`'s TWO tabs "
                      "(down from four, 2026-08-06, once CONFIG and "
                      "FORMULAS both left for `MatrixEditor.qml`'s own "
                      "corner toggle) — the objectName carries over "
                      "unchanged across every move (out of `PatchDetail`, "
                      "then out of `GlobalView`), since nothing about what "
                      "it reads or writes has ever moved, only the file "
                      "drawing it.",
    "detailControlText": "the raw `s_ConText` bytes, verbatim, INCLUDING what "
                         "the parser did not recognise. The only place a "
                         "malformation is visible: Haken's own `opeal.mid` "
                         "ships `C=CL_FG.Bonneau\\nG.Bonneau` — the credit run "
                         "into the tag list with the `A=` gone — and the "
                         "Osmose transmits the control text unaltered, so the "
                         "parsed view cannot show it.",
    "detailInstrument": "which instrument, running what firmware — the INFO "
                        "view's first line, read off the capture itself. The "
                        "Osmose answers no discovery request, so a dump is the "
                        "only place this exists, and the line keeps the two "
                        "silences apart: `not yet stated` means no dump has "
                        "been collected, `not stated in this capture` means "
                        "the dump decoded perfectly without the identity CCs, "
                        "which a volunteered collection always does — it opens "
                        "on the first ccStream and the identity precedes it.",
    "detailSidePane": "the INFO view's right-hand pane, which holds TWO "
                      "accounts of the same second and shows one at a time: "
                      "LOG is what the app said, WIRE is what crossed the "
                      "cable. It was `detailLogPane` until 2026-08-04, when "
                      "the MIDI ring got a live reader — 462px cannot hold two "
                      "lists (a vertical split gives each eight rows against "
                      "the log's twenty), and reading the two side by side is "
                      "what `ring.py read FILE --at` answers off a dump.",
    "detailPaneStatus": "what the pane is holding, on the caption row's right: "
                        "the log's line count, or the WIRE's TWO rates. Both "
                        "rates always — a filtered view says nothing about how "
                        "loud the wire is, so four rows a second over an "
                        "instrument doing four hundred would read as a quiet "
                        "instrument.",
    "detailLogList": "the most recent 1,000 lines, newest RECORD first — a "
                     "traceback still reads top-down — live off the tick. "
                     "The empty state and the scroll hint are its SIBLINGS, "
                     "or they would scroll away with the rows they describe.",
    "detailWireList": "the MIDI RING, live: every byte in and out of BOTH "
                      "ports, newest first, off the same 16 MB buffer a crash "
                      "dump is written from. It sets `Wire.watching` from its "
                      "own visibility, which is what stops the model decoding "
                      "450 events a second behind a shut modal. Outbound rows "
                      "are lit — the one documented crash mode is caused by "
                      "what WE send — and a system message is drawn in the "
                      "alert colour, because none has ever been seen from this "
                      "instrument.",
    "wirePause": "a stream you cannot stop is a stream you cannot read. It "
                 "stops the MODEL and never the ring, which goes on recording "
                 "at full rate: the forensic record wins over the view. "
                 "Unpausing JUMPS to the newest rather than catching up.",
    "wireDirection": "IN OUT / IN / OUT. A cycle rather than a menu because "
                     "the pane is 462px wide and holds no dropdown; the label "
                     "IS the state, so the strip reads as a sentence about "
                     "what is on screen.",
    "wirePort": "ALL PORTS, then each port the RING has actually seen — off "
                "`Ring.ports` and never a list here, since a chip offering a "
                "port that no transport opened would filter every row away "
                "with no way to tell that from a quiet wire.",
    "wireChannel": "CH ALL / CH 16 / CH 1-15. Channel 16 is where every "
                   "configuration message on this instrument lives. Narrowing "
                   "it also hides sysex and realtime, because the ring refuses "
                   "a system message any channel match — deliberately, since "
                   "`status & 0x0F` would invent one — which is why CH ALL is "
                   "the resting state.",
    "wireKind": "ALL / NO BULK / NOTES / CC, and this is the chip that makes "
                "the pane readable: NO BULK drops ch16 `sData`, 290 of a "
                "943-message dump. 0xF0 is in every restricted set without "
                "exception — the ports stopped ignoring sysex so that the "
                "first one could land here.",

    # ── The matrix editor ────────────────────────────────────────────────
    "detailPointsBand": "the GRID — what the EaganMatrix is actually wired "
                        "like, which is the only part of a preset that says "
                        "what the synthesis graph IS. The patch detail's third "
                        "view, and the only one on the page that can write.",
    "matrixNavigator": "all sixty-one columns, and where the twelve-column "
                       "window is on them. ONE tap target and not sixty-one: a "
                       "column here is ~20px, under the finger minimum, so the "
                       "whole strip takes the drag and a tap centres the "
                       "window on the column it landed in.",
    "matrixScrollHint": "how much of the matrix is under your thumb. Seventeen "
                        "source rows against an eight-row viewport, and nothing "
                        "else on screen distinguishes `the patch ends here` "
                        "from `there is another screenful below`. A SIBLING of "
                        "the grid and never a child: a Flickable's default "
                        "property is its contentItem, so a hint declared "
                        "inside would scroll away with the rows it describes.",
    "matrixWindowWell": "the columns the grid is showing, marked by a LIFTED "
                        "WELL rather than a frame — `Theme.blend(Theme.well, "
                        "Theme.ink, 0.06)`, deliberately below signal level. "
                        "REPLACED the coral `matrixWindowMark` and its two "
                        "reach whiskers 2026-08-07 (the matrix window's own "
                        "declutter): the whiskers' own answer to 'how far "
                        "does the patch extend beyond the window' is GONE, "
                        "not relocated — stated plainly in the design "
                        "document and here. What survives is minimal "
                        "position feedback for the drag, because this "
                        "surface's own rule that every tap target reacts "
                        "still applies even here.",
    "matrixGrid": "every source row the preset uses, in matrix order, against "
                  "twelve destination columns — eight rows in the viewport "
                  "and the rest a flick away. The opposite of the badge's "
                  "fixed sixty-one, deliberately: a badge is a silhouette and "
                  "a grid is read one preset at a time. THE CELL IS THE "
                  "CONTROL as of 2026-08-03: a tap opens the value picker, a "
                  "double tap clears, `Matrix.cellTapped` arbitrates.",
    "matrixHorizontalGesture": "sideways scrolling on the matrix moves the "
                               "horizontal window (TODO.md's MATRIX SURFACE "
                               "NOTES #1, 2026-08-09) — a PASSIVE "
                               "PointHandler, never a DragHandler, sitting "
                               "over the grid's own rectangle so it cannot "
                               "fight the vertical Flickable or a cell's own "
                               "TapHandler for the exclusive grab. A "
                               "completed gesture past `threshold`, mostly "
                               "sideways, calls `Matrix.scrollWindow` for a "
                               "whole window-width — the SAME call the "
                               "navigator's own drag makes.",
    "matrixFormula": "ask the instrument what the selected cell's FORMULA is "
                     "— `ccFormSel` then `configToMidi`, ~1.4s and a whole "
                     "configuration, which is why it is a button. Offered "
                     "only over a cell that NAMES a formula, because the "
                     "selector IS the cell's value. Its edge wears the "
                     "verdict the way VERIFY's does. There is no write "
                     "beside it and there is not meant to be: every formula "
                     "this grid can reach is one the loaded patch uses.",
    "matrixFormulaLine": "which macros drive the formula the selected cell "
                         "names — ids 27/28/29, the only place in the whole "
                         "protocol the instrument says which macros a preset "
                         "uses. DRAWN ONLY WHERE THE HELD BLOCK'S SELECTOR "
                         "MATCHES THE CELL: `ccFormSel` is a cursor, so a "
                         "block describing another formula reads `macros not "
                         "read` instead. Anchored between the identity row "
                         "and the buttons and elided, so it can never move "
                         "either.",
    "matrixFormulaDetail": "the formula's full face (§3.4), in place of the "
                           "grid — the rectangle's SEVENTH occupant, same "
                           "discipline as picking/helping/arming/stashing. "
                           "Opened from `matrixFormula` once a read is "
                           "known, not from the hero row: `Matrix."
                           "formulaDetail`.",
    "matrixFormulaPeek": "a SECOND door onto the formula face, 2026-08-06 — "
                         "a long-press on a formula swatch WITHIN the value "
                         "picker (`MatrixCell.qml`'s own Timer, since this "
                         "Qt is 6.11.1 and `TapHandler.longPressThreshold` "
                         "needs 6.15). Draws OVER the swatches rather than "
                         "replacing them: a peek and not a navigation, so "
                         "there is no CLOSE — `Matrix.formulaPeek` (the "
                         "SWATCH's own selector, never the selected cell's) "
                         "goes to 0 the instant the finger lifts or drags "
                         "away.",
    "formulaFace": "`FormulaFace.qml`'s own root — letter, operator, four "
                   "axis rows, blend. The SAME component "
                   "`formulasViewFace` (the FORMULAS view) "
                   "and `matrixFormulaPeekFace` (the picker's long-press "
                   "peek) instantiate, so all THREE places show one "
                   "implementation. Read-only ITSELF in every embedding; "
                   "only the FORMULAS view puts write controls beside it.",
    "matrixFormulaPeekFace": "the value picker's own `FormulaFace` — the "
                             "same read-only base the grid and the "
                             "FORMULAS view embed, named apart from the "
                             "shared `formulaFace` for the same reason "
                             "`formulasViewFace` already is: this one is a "
                             "SIBLING, always instantiated (usually "
                             "invisible) the instant the grid is on screen, "
                             "not a state that replaces something else — so "
                             "the shared name would have collided the "
                             "instant both existed in one tree at once.",
    "matrixMute": "mute or unmute the selected point — `matSetMute` / "
                  "`matClrMute` against the cell ccRow/ccCol state, the form "
                  "the Haken Editor's own source attests. ONE toggle since "
                  "the 2026-08-03 redesign: at 30px a labelled button whose "
                  "colour is the state reads faster than two half-width "
                  "segments, and the tap flips the SHOWN state so the request "
                  "is always about what is on screen. It RIDES THE PICKER "
                  "too (same day, the owner), with CANCEL on its left — and "
                  "over an empty cell it is disabled for the picker's whole "
                  "life, because choosing a value is what closes the picker.",
    "matrixVerify": "reads the whole configuration back and compares it. The "
                    "ONLY confirmation available: the protocol has one "
                    "acknowledgement and this instrument does not implement "
                    "it, so ~605 messages is the cheapest there is — which is "
                    "why it is a button. On `MatrixPointBand`'s own PAGE "
                    "CLUSTER since 2026-08-07 (`MatrixPage.qml`'s hero row "
                    "before that), 34px and single-line now, and its EDGE "
                    "STILL WEARS THE WRITE VERDICT — the subtext ('a whole "
                    "dump') is what left, not the border or the READING… "
                    "swap.",
    "matrixHelpButton": "opens the HELP view — and closes it, because a "
                        "labelled button that stops answering while its "
                        "subject is on screen reads as broken. Page-level "
                        "rather than per-point, which is why it is reachable "
                        "with nothing selected; on `MatrixPointBand`'s own "
                        "page cluster since 2026-08-07, beside VERIFY.",
    "matrixStashButton": "PARK — captures the patch into the RAM stash, and "
                         "opens the parked list once there is one. It exists "
                         "because the Osmose has NO DELETE: every user preset "
                         "this project could cause is permanent, so a slot is "
                         "an expensive place to put a maybe. A long press "
                         "always parks, so the capture stays reachable once "
                         "the short tap has become 'open the list'. The "
                         "count folds inline ('PARK · N') since 2026-08-07, "
                         "in place of the old two-line 'N parked' subtext.",
    "matrixStash": "the grid rectangle's FIFTH occupant: patches parked in "
                   "RAM, newest first, each saying which preset it came FROM. "
                   "The origin is load-bearing — the list spans presets by "
                   "the owner's choice, and a row is a source and a column a "
                   "destination within a preset's OWN matrix, so loading a "
                   "foreign patch is a real thing to do and cannot be "
                   "guarded. Foreign rows are MARKED, never refused.",
    "matrixArmButton": "opens ADD SOURCE, the only route to a row the preset "
                       "does not already use — and closes it, on HELP's "
                       "reasoning. It LIGHTS while a row is armed and not "
                       "only while the list is up, because an armed row is a "
                       "state of the grid that outlives the list, and an "
                       "unused row on screen with nothing explaining it reads "
                       "as a fault. A 28x28 '+' CHIP BESIDE THE SOURCE "
                       "COLUMN HEADER since 2026-08-07, in `MatrixEditor.qml` "
                       "— not the hero row any more (`MatrixPage.qml`'s old "
                       "60x42 'ADD' button): 'SOURCE' is the noun this verb "
                       "acts on, and the header lane it sits in grew 20 -> "
                       "28px to hold it.",
    "matrixArm": "the grid rectangle's FOURTH occupant: all seventeen source "
                 "rows, the ones this preset uses at full ink with their "
                 "connection count, the rest dim and marked unused. It exists "
                 "because `grid` draws only the rows a preset USES, which "
                 "made the reachable set (rows already carrying a connection) "
                 "x 61 columns — a patch could be rewired and never EXTENDED. "
                 "Arming SENDS NOTHING; the write, if one comes, is the same "
                 "measured CREATE any empty cell takes.",
    "matrixHelp": "the grid rectangle's third occupant: what each row and "
                  "each column IS, in Haken's own words — and, since the "
                  "same evening, WHAT A CELL MAY HOLD (the value classes, "
                  "coloured as the palette colours them) and HOW THE PAGES "
                  "REACH THE INSTRUMENT (three routes, none of which writes "
                  "a cell). Transcription and never invention — the vendor's "
                  "tables already say POSITION where the header stops "
                  "speaking (`cA2`..`cA8`). Entered from the picker, the "
                  "values lead.",
    "matrixHelpHint": "the help view's own scroll hint. Two columns since "
                      "2026-08-03 — sources left, destinations right — which "
                      "HALVES the travel and does not remove it: seventeen "
                      "source rows and a caption are still 434px against a "
                      "224px viewport, so this hint's condition is still "
                      "reachable and still pinned. Gated on `helping` because "
                      "a HIDDEN Flickable's visibleArea keeps reporting "
                      "overflow, so an ungated sibling would draw a scrollbar "
                      "over whichever view replaced it.",
    "matrixPickHelp": "HELP, on the picker's band — the hero row's HELP is "
                      "collapsed with the hero, and the palette is exactly "
                      "where somebody meets a letter they cannot name. "
                      "Closing the help RETURNS to the picker, so this is a "
                      "detour and never an exit.",
    "matrixHelpClose": "the way out of the help view, in the same place for "
                       "the same reason.",
    # ── Context-sensitive help access, 2026-08-09 — docs/superpowers/specs/
    # 2026-08-09-context-help-access-design.md. The SAME help occupant,
    # AIMED: `Matrix.beginHelp(topic)` scrolls to and highlights the row(s)
    # a wiki-anchor topic id names, and the "?" chips (`HelpChip.qml`, the
    # ADD "+" chip's own beside-its-noun grammar) are the emitters.
    "matrixCellHelpChip": "the point band's own \"?\" — 36x36, level with "
                          "FORMULA and MUTE in the cell-verbs group because "
                          "'what is this row, what is this column' is a "
                          "question about the SELECTED cell. Opens the help "
                          "aimed at the cell's own pair "
                          "(`Matrix.selectedHelpTopic` — `#row-…` + "
                          "`#col-…`), both rows highlighted.",
    "matrixHelpReturnNote": "where CLOSE goes, named — drawn only while the "
                            "open help would return somewhere OTHER than "
                            "the grid (the picker, the formula editor), "
                            "because a detour that says where it ends is a "
                            "detour a player will actually take. "
                            "`Matrix.helpReturn` is the fact; this only "
                            "spells it.",
    "formulaFieldHelpChip": "the formula field editor's own \"?\" — 32x32 "
                            "beside BACK, in the takeover's chrome lane. A "
                            "macro field aims at #macro-internal (the tier "
                            "question the picker itself poses); every other "
                            "field aims at its own #formula-field-<key>. "
                            "CLOSE returns to the editor, mid-edit — "
                            "`Matrix._help_origin`'s generalised return.",
    "matrixPointBand": "the selected patch point, spelt out, and what may be "
                       "done to it. A BAND rather than the draft's separate "
                       "POINT page: a drill-down inside a modal reached from "
                       "another modal is a level with no visible way back, and "
                       "the grid stays on screen so the next cell is one tap.",

    # ── The mode band ────────────────────────────────────────────────────
    #
    # A SINGLE CYCLING BUTTON (`matrixModeToggle`) until 2026-08-07, when the
    # matrix window's own declutter replaced it with three always-visible,
    # direct-landing items in `MatrixPage.qml`'s own nav band — the header
    # decluttered enough (bank/preset text, category word and ★ all
    # removed) to give a strip the room a single 92x28 corner never had.
    # CONFIG/FORMULAS are re-parented, unchanged content — see their own
    # entries below. A FOURTH item, MODULES (a second READING of the grid's
    # own model, gated behind `Ui.modulesEnabled`), lived here too —
    # removed 2026-08-11 along with the whole MODULES prototype; see
    # CLAUDE.md's own note.
    "matrixModeBand": "GRID / CONFIG / FORMULAS, on "
                      "`MatrixPage.qml`'s own nav band — three `matrixModeItem` "
                      "instances, each landing its mode in ONE tap rather "
                      "than cycling. Visible whenever the band's collapse "
                      "(`Matrix.picking` alone, since 2026-08-07) does not "
                      "hide the whole nav band — it does NOT collapse for "
                      "CONFIG/FORMULAS, because it is the way back "
                      "to GRID from either of them.",
    "matrixConfigBand": "`MatrixEditor.qml`'s CONFIG occupant: the "
                        "EaganMatrix's own configuration, seventy-odd named "
                        "values in seven columns. Answers what the machine "
                        "is SET TO, where PRESET (still on `InfoView`) "
                        "answers what this sound DOES and the grid answers "
                        "what it is WIRED like. Re-homed here 2026-08-06 "
                        "off `InfoView`'s own CONFIG tab — see "
                        "`matrix_view.COLUMN_HEIGHT`'s own comment for the "
                        "new, smaller budget this rectangle gives it.",
    # ── The CONFIG editor's takeover, 2026-08-09 — docs/superpowers/specs/
    # 2026-08-09-config-param-editor-design.md. Tapping an EDITABLE group
    # block (`matrixConfigGroup`, REPEATED — the 20px rows are under the
    # finger minimum, the block is the target) swaps the band's columns for
    # a field list, then one field's own editor — `formulaEditorPanel`'s
    # own shape one stream over, reusing `formulaChoiceChip`/
    # `formulaStepChip` for the bodies. THE WRITE PATH BEHIND IT IS INERT:
    # `config_fields.CONFIG_WRITES_VERIFIED` is False (nothing verified on
    # hardware), every commit ends in the engine gate's refusal, and
    # `configEditorNotice` is that fact on screen.
    "configEditorPanel": "the CONFIG takeover — the 24 editable ids as a "
                         "field list, then one field's own editor, holding "
                         "the whole band while `editing` is up.",
    "configEditorHead": "the takeover's header band: the field's name (or "
                        "the editor's own title at the list level), the "
                        "current reading ringed in the group's hue, and "
                        "BACK.",
    "configEditorReading": "the current reading, ringed in the GROUP's own "
                           "palette hue — `formulaEditorReading`'s idiom; "
                           "hidden at the list level.",
    "configEditorHelpChip": "the CONFIG editor's own \"?\" — 32x32, beside "
                            "BACK (2026-08-10). Aims at `#config-field-"
                            "<pokeId>` while a field's own editor is open, "
                            "`#page-config` (already in `PAGE_HELP`) at the "
                            "list level — `formulaFieldHelpChip`'s own "
                            "idiom, one stream-20 poke id at a time.",
    "configEditorBack": "one level back per tap: a field's editor returns "
                        "to the list, the list to the band, nothing "
                        "committed either way.",
    "configEditorNotice": "THE GATE, on screen — 'config writes are not "
                          "verified on this hardware'. Reads `Matrix."
                          "configWritesVerified` (the one constant), so "
                          "this line and the engine's refusal cannot "
                          "disagree. Persistent at both takeover levels "
                          "while the gate is shut.",
    "configFieldList": "the takeover's own scrollable field list — 21-24 "
                       "`configFieldRow`s in two columns at 40px, more than "
                       "the band's height holds, so it flicks; a test "
                       "reaching a row below the fold scrolls THIS first "
                       "(the sweep-must-flick rule).",

    # ── B6: the arp page, and the four status layers ─────────────────────
    "arpPage": "clock master for the Osmose's arpeggiator, and the one page "
               "whose subject is a GESTURE rather than a set of values — so it "
               "takes the whole band below the macro bay instead of eight "
               "slots in a row, and `ControlRow` excludes it by name. "
               "Deliberately not an arp EDITOR: pattern, division, gate, "
               "octave range, swing and ratchet all live on the mainboard "
               "outside the EaganMatrix and no CC, poke or stream reaches any "
               "of them. Tempo is the single exception.",
    "arpHelp": "the (?) block naming the two menus the DEVICE needs set. Shut "
               "by default and one tap either way; named so a test can open it "
               "and prove the voice lane's stated compression rule reverses.",
    "voiceLane": "the keyboard, drawn — every sounding note on the fixed "
                 "C0..C8 axis, in the arp page's free band. x is the "
                 "CONTINUOUS pitch, height is the measured STRIKE (pressure "
                 "where no strike correlated), colour the octave warmed to "
                 "orange by pressure. Hides itself below its stated "
                 "minimum width while the help block has the band.",

    # ── The looper's SEQ page — first rung, design's §3/§6 ────────────────
    "seqPage": "the looper's transport (record/play/stop, take slots) plus a "
               "placeholder note-onset list, same footprint below the macro "
               "bay `arpPage` uses rather than the UI sketch's own "
               "replace-both-bays shape — the design's §6 names this as the "
               "cheaper of the two and it is the one this prototype builds. "
               "Never an event model: bytes recorded verbatim, replayed "
               "the same way.",
    "onsetArea": "the CAPPED, compact list `seqPage` draws in place of the "
                 "sketch's own pitch/time trace — a take can hold dozens of "
                 "onsets and 85px does not scroll one, so this shows what "
                 "fits and COUNTS what does not, rather than truncating in "
                 "silence.",
    "onsetGrid": "the onset chips themselves, one per note-on the selected "
                 "take carries — `Grid` with only `columns` pinned, so late "
                 "delegates still re-lay-out.",
    "voiceCount": "'N VOICES' while anything sounds. Bound to `Voices.count`, "
                  "which has its own notify and moves only when the NUMBER "
                  "does — a bend through twelve held notes re-reads nothing.",
    "voiceUnderlay": "the live MPE voices as light behind whatever page is "
                     "up, only while notes are down. FIRST child of the "
                     "shell, so every opaque well paints over it and it can "
                     "only ever show where the chassis is; idle it does not "
                     "exist at all (count 0 empties its Repeater). The KEYS "
                     "lane stays the readout — this is presence.",
    "voiceTranspose": "the loaded preset's transposition at the right end "
                      "of the note-name line, while notes sound and only "
                      "when it has one: the names are the KEYS, this says "
                      "the sound is elsewhere. Fades with the names.",
    "voiceNotes": "the note names — the band that says WHICH note is being "
                  "played, one line of type bottom-aligned to the macro "
                  "bay's own bottom edge (the owner's alignment) with the x "
                  "left to the pitch axis. Declared AFTER both bays, unlike "
                  "voiceUnderlay, because a word under 45% glass is a "
                  "smudge where light under it is the point. Empty whenever "
                  "nothing sounds, and gated off while browsing.",
    "offlineScrim": "dims every control at once when the Osmose is not there. "
                    "A plain Rectangle with no MouseArea, deliberately — what "
                    "the controls READ is still the last thing the instrument "
                    "reported and worth keeping legible, and the browser and "
                    "the patch detail stay usable with nothing plugged in.",
    "dimOverlay": "the three-minute idle dim, over everything. THIS PANEL HAS "
                  "NO BACKLIGHT CONTROL and the X server has no DPMS, so "
                  "'dim the screen' can only ever be an overlay: it saves no "
                  "power and rests no pixels. The screensaver is what does "
                  "that, which is why the savers keep moving.",
    "offlineNotice": "ABOVE the dim, so the one thing that says why nothing "
                     "works stays readable while the rest goes to half. Not "
                     "while the screensaver is up — a warning blinking behind "
                     "it is a warning nobody is there to read.",
    "offlineHeadline": "the pulsing line itself. Named because its pulse is a "
                       "`SequentialAnimation` on a LOCAL duration, which "
                       "`freeze_animations` cannot reach — it is gated on "
                       "`Theme.easeExternal > 0` instead, in both surfaces' "
                       "copies, for the reason the beat dot's Timer is.",
    "screensaver": "eight pieces on a 120-second dwell, over all of it. The "
                   "ONE thing exempt from 'a frozen surface has nothing "
                   "still moving in it': it exists because a static panel "
                   "with no DPMS is a burnt-in one, so it is reviewed by "
                   "eye from `render_ui.py --saver N` and carries no pixel "
                   "gate.",
    "displaySwipe": "the sideways swipe from the ordinary display to a "
                    "visualizer. Beneath every control, so a test can assert "
                    "a knob's own drag never turns the screen.",
    "visualizerSwipe": "the same swipe over a visualizer that was swiped to, "
                       "plus the tap that goes back to the display.",
    "saverCaption": "the device menu's screensaver row — WHY a button is "
                    "disabled, composed from `DeviceMenu.saverCaption()` "
                    "rather than a single sentence since 2026-08-09, so a "
                    "second silent piece joins the first rather than "
                    "displacing it (two were live until the 3D pieces went, "
                    "2026-09-25; the spectrogram's no-ring fact went with it, "
                    "2026-12-01). "
                    "Empty (and invisible) when nothing is silent.",
}


#: Names that occur ONCE PER CONTROL rather than once on the surface.
#:
#: They are a separate table because the invariant is different, not because
#: they are less important: `WELL_KNOWN` is checked for EXACTLY ONE — a name
#: used twice by accident is worse than one missing, since `find()` answers with
#: whichever the walk reached first and a test goes on passing against the wrong
#: item. Inside a delegate that rule is simply false: there are six knobs in the
#: macro bay and every one of them has a hub.
#:
#: So these are checked for AT LEAST ONE, and every test that uses them has to
#: say which it means — `find_all()`, not `find()`.
REPEATED: dict[str, str] = {
    "saverConstellation": "the constellation screensaver piece's root — the "
                          "patch as a turning star map, the notes as light "
                          "through its wiring (patch-savers design §6.3).",
    "constellationPacket": "one of the constellation's 96 pooled packets of "
                           "light; visible only while it is travelling.",
    "saverReactor": "the reactor screensaver piece's root — the patch as a "
                    "turning console, the notes as a polar piano roll "
                    "(patch-savers design §6.2).",
    "reactorSpike": "one of the reactor's 48 note spikes, pooled; visible "
                    "only while a strike is younger than its life.",
    "reactorBar": "one note of the phrase in the reactor's wings, drawn left "
                  "and mirrored right; carries `key` and `len` for the test "
                  "that a melody leaves its outline.",
    "saverHorizon": "the horizon screensaver piece's root — the loaded "
                    "patch as a neon landscape, the notes as light (patch-"
                    "savers design §6.1). Exists only while the saver's "
                    "Loader holds it.",
    "horizonStars": "one of the horizon piece's three star layers, each "
                    "moving as one item; what the test that the stars are "
                    "SPREAD walks.",
    "horizonPillar": "one of the horizon piece's 48 note pillars, pooled and "
                     "recycled oldest-first; visible only while a strike "
                     "is younger than its life.",
    "wifiRow": "one visible network in `wifiView`, strongest first; "
               "carries `ssid`.",
    "wifiSavedRow": "one saved network the radio cannot see; carries `ssid`.",
    "settingCell": "a saved setting's face in the browser — its name, and "
                   "\"↳ <preset>\" beneath — on the delegate straight after "
                   "its preset's. Behind a Loader, so only a SETTING'S row "
                   "carries the name; the fixture seeds one (`tests/surface."
                   "py`'s `SAMPLE_SETTINGS`) or the grid draws none and "
                   "every sweep walks past it.",
    "textEntryField": "the editor's field. Coral-bordered: what is in it "
                      "is the user's.",
    "textEntryShown": "what the field draws — dots for a secret until SHOW.",
    "textEntryShow": "SHOW / HIDE, on a secret's field only.",
    "textEntryCancel": "the editor's CANCEL — shuts SAVE; in RENAME, goes "
                       "back to the choice.",
    "textEntryOk": "the editor's confirm, labelled with its verb (SAVE, "
                   "RENAME, JOIN). Refuses what its host calls "
                   "unacceptable rather than letting it be refused later.",
    "textEntryKeyboard": "the editor's own Keyboard.",
    "kbKey": "one character key — letters, or digits and symbols on the "
             "`123` page. Fires on PRESS.",
    "kbShift": "SHIFT: one capital, or locked by a double tap; on the "
               "symbols page, the third set.",
    "kbPage": "`123` / `ABC` — the keyboard's two pages.",
    "kbClear": "empties what the host holds.",
    "kbSpace": "a space.",
    "kbBackspace": "deletes left; held, it repeats.",
    "sparklinePreview": "one `PresetBrowser.qml` cell's hover-preview "
                        "`AnimatedImage` — one per `GridView` delegate, since "
                        "a virtualised view instantiates only the on-screen "
                        "rows. `Ui.sparklineUrl(bank, program)` supplies its "
                        "`source`, only while `HoverHandler.hovered` — a real "
                        "pointer, so this never fires on the deployed touch "
                        "panel, only on the Mac dev build.",
    "matrixModeItem": "one of `matrixModeBand`'s three items — "
                      "GRID/CONFIG/FORMULAS — distinguished by each "
                      "instance's own `mode` property, never by objectName "
                      "alone. Wears its own occupant's hue when current: "
                      "`Theme.pageColour('points')` for GRID, routing-pink "
                      "for CONFIG, shaping-rose for FORMULAS.",
    "saverPiece": "one screensaver piece's button in the device menu, one "
                  "per entry of `Screensaver.names` — the QML's own list, so "
                  "the menu can never offer a piece the Loader has not got. "
                  "Tapping one genuinely puts the panel to sleep on that "
                  "piece (`IdlePolicy.sleep_now` backdates the machine); a "
                  "silent piece's button is DISABLED, the menu's form of the "
                  "cycle's skip.",
    "starZoom": "the star field's slow zoom out — a `Scale` widening the field "
                "by 15 degrees of FOV over the whole dwell. NOT AN ITEM: a "
                "`QQuickTransform` is a QObject and is not on the visual tree "
                "this module walks, so `find` will never return it and "
                "`findChild(QObject, …)` is how a test reaches it. Named at "
                "all only because `transform` crosses to Python as an "
                "unreadable `QQmlListProperty`.",
    "starField": "the northern sky under the aurora piece — 136 Yale Bright "
                 "Star Catalogue entries projected stereographically for "
                 "42.35 N, 83.10 W at local sidereal time 6.054, drawn as "
                 "one Rectangle per star above the horizon. In THIS table "
                 "because it exists only while the screensaver's Loader holds "
                 "piece 3. Named so a test can read `stars` and check the sky "
                 "itself: Polaris at the observer's latitude, and the figures "
                 "shape-true.",
    "voiceBar": "one sounding note in the voice lane — one per voice, up to "
                "the member-channel count, and ZERO anywhere but the arp "
                "page: the Repeater's model is gated on effective visibility "
                "so an invisible delegate cannot re-bind at sixty a second "
                "while somebody plays on another page. Tests therefore drive "
                "the page BEFORE counting these.",
    "voiceGlow": "one sounding note in the underlay behind the page — a soft "
                 "column of light on the lane's own fixed axis (C0..C8, off "
                 "`Voices`), intensity AND spread from pressure, hue from "
                 "the shared octave/orange rule. Occurs on EVERY "
                 "page while notes are down (the resting fixture seeds a real "
                 "chord) and zero times while nothing sounds or the browser "
                 "is up, which is the layer's whole cost story.",
    "voiceNote": "one sounding note, NAMED — `C#4`, over its own column of "
                 "light, in that voice's own octave/orange colour. The TEXT "
                 "is the key struck and the X is the continuous pitch, which "
                 "is why a bend moves the word without renaming it. Same "
                 "count and gating as voiceGlow: every page while notes are "
                 "down, none while nothing sounds or the browser is up.",
    "octaveLabel": "one tick's own name on the voice lane's ruler — `C3`, "
                   "`C4`, seven of them at every C of the axis. DERIVED from "
                   "`Voices.pitchLo` and `Theme.noteName`, never from the "
                   "index: the axis SLIDES in whole octaves now, and this "
                   "read `\"C\" + (index + 1)` against a fixed origin until "
                   "2026-09-18. Zero anywhere but the arp page, like "
                   "voiceBar, and unlike it they are drawn whether or not "
                   "anything is sounding.",
    "voiceHalo": "the diffusion behind one voice bar on the lane — a "
                 "horizontal gradient in the bar's own colour whose width and "
                 "strength follow PRESSURE, so a light touch is a defined "
                 "line and a hard press a glow. A child of its bar at z -1, "
                 "one per voice, same count and gating as voiceBar.",
    "knobTile": "the glass slot under a knob — translucent at Theme.glassAlpha "
                "so the voice underlay glows through it, chassis-compensated "
                "so at rest it renders the pixel the opaque wash gave. Named "
                "so tests/test_glass.py can hold the alpha and prove the "
                "compensation on a grab.",
    "wellTile": "the same glass slot on a fader. In this table beside "
                "knobTile because the day a `widget: fader` ships it repeats "
                "per control like the others — and in UNREACHABLE until then "
                "for wellValue's own reason: no page declares a fader.",
    "scaleTile": "the same glass slot under a scale, with the press run "
                 "THROUGH Theme.glass because Theme.pressed() is opaque — the "
                 "one byte tests/test_glass.py pins under a finger. Reachable "
                 "on the resting fixture (its page carries a segmented "
                 "control), so the at-least-once walk covers it.",
    "knobValue": "everything on a knob that ASSERTS a value — the arc, the "
                 "pointer, the hub and its reading. Hidden as one when the "
                 "reading is stale; the well and the label stay, so a row of "
                 "them can still be told apart.",
    "wellValue": "the same split on a fader: the fill, the cap, the grip and "
                 "the reading. v1 accepted `stale` on this form and rendered "
                 "it NOWHERE — a property set at three call sites and honoured "
                 "by two of the three forms that take it.",
    "scaleValue": "the caliper that brackets one option of a scale. The option "
                  "NAMES stay when the reading is stale — they are the "
                  "choices, and they do not change with the preset.",
    "scaleFootnote": "a quiet line above a scale's caption, for something that "
                     "belongs near the control without being part of it.",
    "scaleUnnamed": "what stands in the caliper's place when the instrument "
                    "holds a value NO option on the scale names — the raw "
                    "number, in the arch's own lane. Until 2026-08-02 that "
                    "state was drawn as the first option, so a preset with "
                    "mono engaged showed the caliper bracketing 'Off'.",

    # ── The toggle — `ToggleSquare`, one square for exactly two options,
    #    2026-08-06's Playing/Voice merge. `mono_switch` and `preserve_bend`
    #    are the two parameters that use it; see loader.DISCRETE_WIDGETS. ──
    "toggleTile": "the glass slot under a toggle — same treatment as "
                  "knobTile/wellTile/scaleTile, so all four forms sit "
                  "shoulder to shoulder without one control's edge reading "
                  "as a fault.",
    "toggleValue": "everything on a toggle that ASSERTS a value — the face "
                   "and both of its texts. Hidden as one when the reading is "
                   "stale; the well and the caption stay, matching "
                   "knobValue/wellValue/scaleValue's own split.",
    "toggleFace": "the square whose FILL and EDGE state which of the two "
                  "options is current — `MatrixCell.qml`'s MUTE button proved "
                  "the doctrine first. `edgeWidth`/`edgeColour` are named "
                  "properties rather than an inline `border` group, for the "
                  "same reason `MatrixCell`'s are: a `border` group crosses "
                  "to Python as a `QQuickPen` and cannot be read.",
    "toggleLabel": "the current option's own label, in words, on the face — "
                   "hidden while the value is UNNAMED, matching how a scale's "
                   "caliper is put away rather than parked on the first "
                   "option.",
    "toggleUnnamed": "what stands in the label's place when the instrument "
                     "holds a value NO option on this toggle names — the raw "
                     "number, exactly `scaleUnnamed`'s doctrine transferred: "
                     "drawn rather than silently defaulted to the first "
                     "option.",
    "hubDetailRing": "the hairline around a knob's hub. `KnobDial` calls it "
                     "'purely a detail line — it says nothing'; §2.4 of the "
                     "design direction makes it the ANSWERED ring, so it will "
                     "shortly say the most important thing on the control.",
    "linkGlow": "the halo on the one macro the Osmose's own slider drives. It "
                "is the control you can move without touching the panel, so it "
                "is worth being able to find instantly.",

    # ── The pull-away gain rail, one per 14-bit knob — the six macros ────
    "gainRail": "the 116x4 rail and its word in the dead space under a 14-bit "
                "knob's cap: the readout of the GESTURE, not of the value, "
                "which is why it follows `held` rather than `staleValues` and "
                "sits outside `knobValue`. At rest it is a single hairline; "
                "the budget test measures its bottom edge against the 190px "
                "cell.",
    "railSegment": "one of the rail's six outlined thirds — the three gain "
                   "bands, mirrored about the centre so either direction of "
                   "pull reads the same. The one matching the current band on "
                   "the finger's side is outlined in the tint, and the pixel "
                   "test reads the lit segment's position to prove the band "
                   "reaches the drawing.",
    "railMarker": "the 2px tint mark riding the rail at min(58, |dx|/3) on "
                  "the side the finger is on — the finger's own position on "
                  "the gain map, and the thing that is up, mid-rail, from the "
                  "instant of a press with no travel at all.",
    "railWord": "COARSE / FINE / FINEST under the rail, in micro type — "
                "inkDim in coarse and the tint in the fine bands, so entering "
                "one is a colour event as well as a text change.",

    # ── B4: one per filter menu, and there is one menu per tag group that
    #    some preset in the library actually carries — so the COUNT depends on
    #    the library and cannot be pinned. Both are instantiated at rest and
    #    invisible until their menu is down; the panel is reparented to the
    #    browser so it can be taller than the strip its button lives in.
    # ── B5: the modals ───────────────────────────────────────────────────
    # Instantiated at rest and merely transparent — `Modal` is
    # `visible: opacity > 0` and its content is a plain alias, so the panel
    # exists from the first frame. That is what makes "exactly one" the right
    # invariant for them, where a filter menu's panel is once per MENU.
    "modalDim": "`Modal.qml`'s own full-surface swallow MouseArea — one per "
                "open modal, so the name repeats across the tree rather than "
                "being unique the way a panel's own name is. Named so a test "
                "can read its `cursorShape` directly: `Ui.cursorManaged` "
                "(off under `--cursor`) is what it is bound to, and nothing "
                "else in this component sets a cursor at all.",
    "scanModal": "the scan panel's box. THE SAME 760x320 as the device menu, "
                 "which hands you here: at 212 the device menu was both too "
                 "short for its own buttons and visibly smaller than the panel "
                 "it opens, so tapping through resized the dialog under your "
                 "finger.",
    "saveSettingModal": "SAVE, from the panel's +: a name, typed, for what "
                        "the loaded preset's knobs, cells and formulas hold "
                        "now. PREFILLED AS IT OPENS — the applied setting's "
                        "own name, or `Library.suggestSettingName`'s "
                        "\"setting N\". In `AppShell`, not the panel: a modal "
                        "declared inside what `ViewState.modal` disables "
                        "would disable itself.",
    "settingActionsModal": "RENAME and DELETE for one saved setting, from a "
                           "long-press on its cell. `ViewState."
                           "settingActions` is the setting's id; the name is "
                           "read once as it opens. In `AppShell` for "
                           "`saveSettingModal`'s reason.",
    "settingRename": "swaps `settingActionsModal`'s choice for a "
                     "`TextEntryEditor` (`renameSettingEditor`) prefilled with the setting's name. "
                     "CANCEL there goes back to the choice, not out.",
    "settingDelete": "ASKS TWICE: the first tap arms it and says so, the "
                     "second deletes. A setting is the owner's own work and "
                     "nothing undoes a delete.",
    "settingActionsClose": "shuts `settingActionsModal`, doing nothing.",
    "buildVersion": "`git describe`, in the device menu. The panel has no "
                    "shell and no window title, so after a dozen deploys in an "
                    "afternoon \"did that change land\" is otherwise "
                    "unanswerable from the instrument.",
    "menuIdentity": "which firmware am I arguing with — the SESSION'S answer, "
                    "in the device menu beside STATUS and BUILD, where "
                    "`detailInstrument` answers for one CAPTURE. Bound to "
                    "`Device.identity`, the engine's sticky per-connection "
                    "copy, so an identity-less dump — every volunteered "
                    "collection — cannot blank it; only a replug empties it. "
                    "Its silences are the session's: `not yet stated` while "
                    "connected with no dump heard, `—` with no instrument, "
                    "because an absent device has no firmware to be silent "
                    "about.",

    # ── InfoView, labelled SYSTEM — the one full-screen surface for
    # everything that is not a page: `Diagnostics.qml`'s own unchanged
    # content, the retired `PatchDetail.qml`'s content, and the retired
    # `DeviceView.qml`'s content (`DeviceMenu`, unchanged), as three tabs.
    # NOT a `Modal`: it fills the surface itself, so it has no
    # `Modal`-shaped box name the way deviceModal/scanModal did. See
    # `viewstate.INFO_VIEWS`'s own docstring for how the three tabs
    # arrived here.
    "infoView": "the whole surface, what did the last capture actually say, "
               "what does this sound do, AND what is this session talking "
               "to — reached from the FAULT flash, the REMOTE badge, "
               "`activitySlot` and the SYSTEM button (`infoButton`, "
               "labelled INFO until 2026-08-07), and reaching nowhere "
               "else. Holds THREE tabs (`detailViewSegment`): DIAGNOSTICS "
               "(`detailInfoBand`), PRESET (`detailBand`) and DEVICE "
               "(`deviceBand`) — see the block comment above for where "
               "each tab's content came from. Held FOUR at one point the "
               "same day CONFIG/FORMULAS joined (both passed through "
               "here before leaving again for `MatrixEditor.qml`'s own "
               "corner toggle — see `matrixConfigBand`/"
               "`matrixFormulasBand`). "
               "`ViewState.infoOpen` counts in `modal` exactly as "
               "`scanOpen` does; `deviceOpen`, the flag `DeviceView.qml` "
               "used to need for the same purpose, is gone.",
    "deviceBand": "the DEVICE tab's own content, `DeviceMenu.qml` embedded "
                  "exactly as `Diagnostics`/the PRESET band are — STATUS, "
                  "INSTRUMENT, PORT, BUILD, PRESETS, the screensaver "
                  "picker and RE-READ/SCAN/CLOSE (Reboot removed the same "
                  "day — the button's own tap never reached "
                  "`Engine.reboot()`, and rather than wire it up the whole "
                  "feature went, `Engine.reboot()` included). Was the whole "
                  "of `DeviceView.qml` (its own full-screen surface) until "
                  "2026-08-07; `hero`'s own ✕ is the tab's close now, "
                  "alongside `DeviceMenu`'s own CLOSE action, the same "
                  "redundancy `DeviceView.qml` always had.",

    # ── MatrixPage — the grid, promoted onto the main tab strip 2026-08-06
    # (docs/superpowers/specs/archive/2026-08-06-global-nav-design.md §3.1/§3.2),
    # then given its OWN top-level window 2026-08-07 (`MatrixWindow.qml`,
    # docs/superpowers/specs/archive/2026-08-07-matrix-window-declutter-design.md).
    # `detailPointsBand`/`matrixVerify`/`matrixHelpButton`/
    # `matrixStashButton`/`matrixArmButton`/`detailRestore` moved OFF this
    # page's own header the second time — to `MatrixPointBand`'s page
    # cluster (VERIFY/HELP/PARK/RESET) and `MatrixEditor.qml`'s own SOURCE
    # header (ADD) — see their own entries above.
    "matrixPage": "the grid, as a window's own content — `MatrixWindow.qml`'s "
                  "embedding of `MatrixPage.qml`. Reached by the SAME tab "
                  "that used to switch pages inline on the main strip; only "
                  "where its content is drawn moved, to a genuine second "
                  "top-level `Window` `MatrixWindowRouter` shows/hides in "
                  "place of the main one.",
    "matrixPageHeader": "the page's own 36px nav band — the patch name and "
                        "`matrixModeBand`, standing in for the preset panel "
                        "this page hides (`AppShell.qml`'s own comment on "
                        "`macroBay`/`presetPanel` explains why nothing else "
                        "says which preset you are editing here). SHRANK "
                        "from 52px 2026-08-07: the category word, the "
                        "address text and the ★ all left it, and "
                        "VERIFY/HELP/PARK/ADD/RESET moved out too — see "
                        "`collapsed`'s own comment for why it no longer "
                        "hides for CONFIG/FORMULAS, only for "
                        "`Matrix.picking`.",
    "matrixPagePresetName": "the preset name, on `matrixPageHeader` — "
                            "without it nothing on the MATRIX page would "
                            "say which sound you are editing, since the "
                            "preset panel is hidden here. `Theme.sizePreset` "
                            "(21px) since 2026-08-07, down from `sizeValue` "
                            "(30px) — the same size preset names already "
                            "read at in the browser, sized to fit the "
                            "shrunken 36px band.",

    # ── MatrixWindow, 2026-08-07 — the matrix editor's own top-level
    # window: "matrix should open a new window, not go to a tab, so we can
    # have more space" (the owner's own words). `MatrixWindowRouter`
    # (`osmose/qt/matrix_window.py`) shows this window and hides `Main.
    # qml`'s own, or the reverse, off `ViewState.matrixWindowOpen` — see its
    # docstring for why that is still `page === "points"` underneath.
    "matrixWindow": "the second top-level `Window` — `MatrixWindow.qml`, "
                    "the second root object `build_qml`'s two `load()` "
                    "calls produce. Never destroyed, only shown or hidden, "
                    "so its tree is walkable whichever window is mapped.",
    "matrixSurface": "the matrix window's OWN rotated 1280x400 item — "
                     "`Main.qml`'s own `surface`, duplicated rather than "
                     "shared for the reason `MatrixWindow.qml`'s own header "
                     "gives.",
    "matrixWindowChrome": "the ONE thing this window draws that is not "
                          "`MatrixPage`/`MatrixEditor` content — the "
                          "universal close and the priority badge, floating "
                          "ABOVE every subview so neither has to be added "
                          "to nine separate states one at a time.",
    "matrixWindowClose": "the × — reachable from the grid, CONFIG, FORMULAS, "
                         "the value picker, HELP, ADD SOURCE, "
                         "STASH and a formula's own detail alike, because "
                         "it floats above all of them rather than belonging "
                         "to any one. CONTEXT-SENSITIVE as of 2026-08-09: "
                         "with an overlay up (picker/HELP/ADD SOURCE/STASH/"
                         "formula detail) it cancels ONLY that and lands on "
                         "GRID, still inside the window; `ViewState."
                         "closeMatrixWindow()` — the window-level close — "
                         "only fires from plain GRID. The picker's own "
                         "CANCEL button is gone; this is the one way out.",
    "matrixWindowBadge": "the header's own FAULT/SCAN/REMOTE/READING "
                         "priority slot, given a second home — the SAME "
                         "`Log`/`Device`/`Remote` state `Header.qml` reads, "
                         "never a second notion of whether something is "
                         "wrong. Visible only while one of the four is "
                         "actually true.",
    "matrixWindowBadgeText": "what the badge says — the identical wording "
                             "`Header.qml`'s own three slots produce, read "
                             "by the same test discipline.",

    "filterMenuPanel": "the popped list of codes for one group. Parented "
                       "INSIDE the rotated surface — to `Window.contentItem` "
                       "it would be laid out in the unrotated frame — and "
                       "positioned imperatively on open, because the source "
                       "row scrolls and a binding would follow it out of view.",
    "filterClear": "takes every filter in one group off at once. One reset, "
                   "not one per code: the alternative re-filters and "
                   "re-lays-out a several-hundred-row grid two or three times "
                   "for a single tap.",

    # ── B5: two per patch detail, and one per tag it carries ─────────────
    "detailPaneSegment": "LOG or WIRE, in `Diagnostics.qml`. Two of them, "
                         "and the pair is the only way to reach the wire "
                         "view at all — so it is a segment rather than a "
                         "gesture, exactly as `detailViewSegment` is. "
                         "Resets to LOG whenever `infoView` changes to "
                         "DIAGNOSTICS, because the header's FAULT flash "
                         "lands there and a fault must not land on a pane "
                         "showing MIDI.",
    "detailViewSegment": "DIAGNOSTICS or PRESET, at the top of `InfoView`. "
                         "Segments rather than one button naming the next "
                         "tab: with both on screen the screen always says "
                         "where you are as well as where you are not. Held "
                         "as many as four at points along the way — MATRIX "
                         "and FORMULAS both passed through and left again "
                         "for `MatrixEditor.qml`'s own corner toggle; see "
                         "`viewstate.INFO_VIEWS` for the full history. "
                         "Sized to its own caption now (`Math.max(Theme."
                         "tabMinWidth, caption.implicitWidth + 24)`), not "
                         "the flat 72px four crowded segments needed.",
    "matrixEditedRing": "the orange changed-mark, one per cell: this cell is "
                        "not what RESET would put back. Its own inset ring "
                        "rather than a third arm on `edgeColour`, because it "
                        "must COMPOSE with the coral selection outline and "
                        "because `edgeWidth == 2` is the currency the "
                        "selection tests count in. Diffed against the preset "
                        "AS IT LOADED — never `_pending` (a confirming "
                        "readback must not clear it), never the idle poll "
                        "(which reports the edits themselves).",
    "matrixCell": "one patch point, ~93x28. Wide and short, which is the shape "
                  "the panel can afford and the shape a fingertip is "
                  "unambiguous about: the 28px minimum is met on the axis that "
                  "could fail it and the other has three times the slack. Four "
                  "states, and a mute is drawn STRUCK rather than dimmed away "
                  "— you have to be able to read what it was to decide whether "
                  "to bring it back.",
    "matrixNavigatorColumn": "one of the navigator's sixty-one columns, as a "
                             "load bar. INVISIBLE where the column is empty, "
                             "which is the whole point of it: the strip shows "
                             "the matrix's SHAPE, and a shape is made of its "
                             "holes as much as its marks. So a walk finds all "
                             "sixty-one items and only the loaded ones are on "
                             "screen — count `isVisible()`, never `len()`.",
    "detailTag": "one tag name on the patch detail, and a way into the "
                 "browser narrowed to it. Only the three FILTERABLE groups "
                 "answer a tap — Matrix and Setting have no filter menu, by "
                 "the same argument that puts them on this page, so a filter "
                 "set from one could be neither seen nor removed.",
    "takeChip": "one per recorded take on the SEQ page's transport "
                "(`Looper.takeCount`). MULTI-SELECT as of §4's stacking: "
                "`playingNow` (the fill — membership in `playingTakes`) and "
                "`selected` (the border — `activeTake`, the most recently "
                "touched one) are independent per-chip facts, unlike the "
                "single `active` the first rung drew. `Looper.toggleTake` "
                "on tap, not `select`.",

    # ── The FORMULAS view's own delegates, 2026-08-06 ────────────────────
    "formulaChip": "one of the FORTY-FOUR letters on the FORMULAS view, two "
                   "bank rows of twenty-two — `Matrix.formulaList`, which IS "
                   "`value_palette()`'s own FORMULA rows, filtered. The FILL "
                   "says the loaded patch uses it; the border says it is the "
                   "browsed one. A tap is `Matrix.browseFormula` — the same "
                   "`ccFormSel` read the grid's FORMULA button sends, from a "
                   "standalone door.",
    "formulaFieldRow": "one decoded field of the browsed formula — label and "
                       "current reading, off `Matrix.formulaFields`, which "
                       "is EMPTY unless the held read matches the browse: "
                       "zero on the resting surface, up to sixteen once a "
                       "block is in hand. A tap opens the field's own "
                       "editor over the whole rows area "
                       "(`formulaEditorPanel`), one field at a time.",
    "formulaChoiceChip": "one named value of an edited vocabulary field — "
                         "a tap commits `Matrix.writeFormulaField`, ONE "
                         "poke, validated against the field's own choices, "
                         "and RETURNS to the list. Exists only inside a "
                         "takeover's own Loader (2026-08-09 — the inline "
                         "unfold is gone; the CONFIG band's takeover loads "
                         "the same `FormulaChoices`, committing "
                         "`Matrix.writeConfigField` instead).",
    "formulaStepChip": "±1/±10 on a count field — a tap is `Matrix."
                       "stepFormulaField` (or `stepConfigField`, from the "
                       "CONFIG band's takeover, which loads the same "
                       "`FormulaSteps`), ONE poke, clamped to the field's "
                       "bounds model-side; a step that lands where the "
                       "field already is sends nothing. Exists only inside "
                       "a takeover's own Loader.",
    "matrixHelpHit": "the aimed help row's own highlight — strong on open, "
                     "settling to a resting tint after a beat, so the "
                     "reader who tapped a \"?\" still sees WHICH rows "
                     "answered. One per delegate whose `hit` is true; the "
                     "help Repeater's model is empty at rest, hence "
                     "UNREACHABLE.",
    "formulaMacroWhy": "the macro picker's INTERNAL header made a door — "
                       "'46 + 88 NOT OFFERED — CC 117 · WHY', 28px tall, "
                       "opening the help on #macro-46-88 (the CC 117 "
                       "collision story) via the picker's own `whyTapped` "
                       "signal, so the component itself still only draws.",
    "formulaMacroSwatch": "one macro address on the takeover's own picker "
                          "(`FormulaMacroPicker.qml`) — NONE / KNOB 1-6 / "
                          "INTERNAL 7-90, in `macro_label`'s own 1-based "
                          "numbering, WITH 46 AND 88 NOT IN THE MODEL AT "
                          "ALL (`patch_points.CC117_MACROS`, §6a of the "
                          "2026-08-09 redesign). A tap commits "
                          "`Matrix.writeFormulaField` and returns.",
    "formulaHeightKnob": "the takeover's own `KnobDial` for w_height — the "
                         "one genuinely continuous field (§7). The drag is "
                         "a stream of `Matrix.stepFormulaField` deltas; "
                         "the write path is the ±1/±10 buttons' own, only "
                         "the gesture changed.",
    # ── The CONFIG band's editor delegates, 2026-08-09 ────────────────────
    "matrixConfigGroup": "one packed group block on the CONFIG band — the "
                         "caption and its rows, `matrix_view._pack`'s own "
                         "output, one instance per block per column, splits "
                         "included. The TWO EDITABLE groups' blocks "
                         "(`matrix_view.EDITABLE_GROUPS`, marked in Python, "
                         "never by caption-string compare here) carry "
                         "`DetailCaption`'s `leads` chevron and a "
                         "block-level tap into the editor takeover — the "
                         "BLOCK, because its 20px rows are under the 28px "
                         "finger floor and it is not.",
    "configFieldRow": "one of the 24 editable ids on the CONFIG takeover's "
                      "field list — label and reading off "
                      "`Matrix.configFields`, the group's hue down the "
                      "leading edge, 40px (`formulaFieldRow`'s own rhythm). "
                      "A tap opens the field's editor; commits are refused "
                      "by the engine's gate while "
                      "`CONFIG_WRITES_VERIFIED` is False.",
    # ── ...and the 2026-08-07 redesign's own three ────────────────────────
    "formulaPageTab": "SHAPE / AXES / MACROS — a Repeater over the fixed "
                      "three-name list `view.pageNames`, so unlike the rest "
                      "of this view's Repeaters it is NEVER empty: all "
                      "three exist whether or not a formula is browsed.",
    "formulaStructureDot": "one of the structure bar's four AXIS nodes — "
                           "W, X, Y or Z — lit in the formula's own hue "
                           "when it contributes. NOT BLEND's own dot, "
                           "which is a fixed element outside this "
                           "Repeater and never answers a \"does this "
                           "contribute\" question. `view.structureAxisNodes` "
                           "is empty until a browsed block is held, the "
                           "identical shape `formulaFieldRow`'s own "
                           "exemption states.",
    "formulaMacroRow": "one of MACROS' own rows — a macro badge, an arrow, "
                      "and which axis/W/blend it reaches. The SAME "
                      "`x_macro`/`y_macro`/`z_macro`/`w_scale_macro`/"
                      "`blend_macro` fields SHAPE/AXES already show, "
                      "reframed by relationship rather than by structure. "
                      "`view.pageKeys[2]` is fixed, but the ROW is filtered "
                      "to fields the held block actually carries — empty "
                      "until one is, the identical shape `formulaFieldRow` "
                      "states.",
    "formulaMacroBadge": "one MACROS row's own reading — the same "
                         "empty-until-held Repeater `formulaMacroRow` is "
                         "in.",
}

#: Declared, correct, and NOT REACHABLE from any page the parameter map defines.
#:
#: One entry, and it is meant to expire on its own: nothing in `osmose.yaml`
#: currently says `widget: fader`, so `ValueWell` — which is the detail bay's
#: FALLBACK form, reached by anything that is neither a knob nor a scale — is
#: never instantiated. `test_probe.py` fails if a fader ever appears while this
#: exemption is still here, so it cannot quietly outlive its reason.
#:
#: An exemption is only honest with the map that justifies it named beside it.
UNREACHABLE: dict[str, str] = {
    "saverConstellation": "the screensaver's Loader holding the "
                          "constellation piece, where no resting fixture is",
    "constellationPacket": "inside the constellation piece, which no resting "
                           "fixture loads",
    "saverReactor": "the screensaver's Loader holding the reactor piece, "
                    "where no resting fixture ever is",
    "reactorSpike": "inside the reactor piece, which no resting fixture loads",
    "reactorBar": "inside the reactor piece, which no resting fixture loads",
    "saverHorizon": "the screensaver's Loader holding the horizon piece, "
                    "where no resting fixture ever is",
    "horizonStars": "inside the horizon piece, which no resting fixture "
                    "ever loads",
    "horizonPillar": "inside the horizon piece, which no resting fixture "
                     "ever loads",
    # tests/test_wifi_view.py opens the view and polls the fake service;
    # a resting fixture never asks Wi-Fi anything, so its lists are empty.
    "wifiRow": "a visible network's row — only once the Wi-Fi view has polled",
    "wifiSavedRow": "a saved, out-of-range network's row — only once polled",
    "wellValue": "widget: fader",
    "wellTile": "widget: fader",
    # The aurora's sky is a whole component rather than a delegate: it
    # exists only while the Loader holds piece 3.
    # tests/test_screensaver.py drives the Loader there and reads the computed
    # sky off it — Polaris at the observer's latitude, the figures shape-true
    # — which is coverage the at-least-once walk could never give.
    "starZoom": "a transform rather than an item, so it is unreachable by "
                "construction and not merely absent from a resting surface.",
    "starField": "the screensaver's Loader holding piece 3, where no resting "
                 "fixture ever is",
    # No colon here either, for the same reason as above — this exemption is
    # about a page, not a widget. The lane's Repeater takes `null` for a model
    # anywhere but the arp page, deliberately (see VoiceLane.qml), so on the
    # resting fixture the bars occur zero times BY DESIGN and the
    # at-least-once walk must not read that as 'not rendered'.
    # tests/test_voice_lane.py drives the page first and counts them against
    # the seeded voices, which is the coverage this walk cannot give.
    "voiceBar": "the arp page's own Repeater, whose model is gated on "
                "effective visibility, where no resting fixture ever is",
    # A child of voiceBar, so it is unreachable exactly where its bar is —
    # the same gate, one level down. tests/test_voice_lane.py counts the
    # halos against the seeded voices on the arp page.
    "voiceHalo": "the arp page's own Repeater, whose model is gated on "
                 "effective visibility, where no resting fixture ever is",
    # No colon here either, for the same reason as `voiceBar` above — this
    # exemption is about a PAGE, not a widget (a `widget: toggle` reason would
    # be false the instant it was written: `mono_switch` and `preserve_bend`
    # both use it). `ControlSlot`'s Loader only instantiates a `ToggleSquare`
    # while the `playing` page's row or detail model is on screen, and
    # `ViewState._page` defaults to the FIRST tab (`fx`), not it.
    # tests/test_controls.py and tests/test_offscale.py both drive
    # `view.go("playing")` first and reach every one of these from there.
    "toggleTile": "the playing page's own ToggleSquare, where no resting "
                  "fixture ever is",
    "toggleValue": "the playing page's own ToggleSquare, where no resting "
                   "fixture ever is",
    "toggleFace": "the playing page's own ToggleSquare, where no resting "
                  "fixture ever is",
    "toggleLabel": "the playing page's own ToggleSquare, where no resting "
                   "fixture ever is",
    "toggleUnnamed": "the playing page's own ToggleSquare, where no resting "
                     "fixture ever is",
    # The SEQ page's own Repeater takes `Looper.takeCount` for a model, which
    # is 0 until something is recorded — no resting fixture records one.
    # tests/test_seq_page.py records real takes through the engine first and
    # counts these against `Looper.playingTakes`/`activeTake`, which is the
    # coverage this walk cannot give.
    "takeChip": "the SEQ page's own Repeater, whose model is "
                "`Looper.takeCount`, where no resting fixture ever is",
    # The FORMULAS view's field editor — `Matrix.formulaFields` is EMPTY
    # until a browsed formula's block is in hand, which no resting fixture
    # holds, and the choice/step chips exist only while a row is unfolded on
    # top of that. No colon, for `voiceBar`'s reason: these exemptions are
    # about a STATE, not a widget. tests/test_formula_editor.py drives the
    # browse, holds a block and taps a row unfolded, which is the coverage
    # this walk cannot give.
    "formulaFieldRow": "the FORMULAS view's field Repeater, whose model is "
                       "empty until a browsed block is held, where no "
                       "resting fixture ever is",
    "formulaChoiceChip": "the takeover's own Loader (2026-08-09 — a "
                         "choice field being edited), where no resting "
                         "fixture ever is",
    "formulaStepChip": "the takeover's own Loader (a count field being "
                       "edited), where no resting fixture ever is",
    # The 2026-08-09 takeover's other two bodies — the SAME Loader gate,
    # one per field kind. tests/test_formula_editor.py opens each by
    # setting `editingKey` through a real row tap and finds these by name.
    "formulaMacroSwatch": "the takeover's own Loader (a macro field being "
                          "edited), where no resting fixture ever is",
    "formulaMacroWhy": "the takeover's own Loader (a macro field being "
                       "edited), where no resting fixture ever is",
    "formulaHeightKnob": "the takeover's own Loader (w_height being "
                         "edited), where no resting fixture ever is",
    # The help view's delegates — `helpView.entries` is `[]` until HELP is
    # up, and no resting fixture opens it; the aimed-open tests drive
    # `beginHelp(topic)` and find these by name, which is the coverage this
    # walk cannot give.
    "matrixHelpHit": "the help view's own Repeater, whose model is empty "
                     "until HELP is up, where no resting fixture ever is",
    # 2026-08-07's own three — the structure bar and the MACROS page are
    # both empty for the identical reason `formulaFieldRow` is above.
    "formulaStructureDot": "the structure bar's own Repeater, whose model "
                           "is empty until a browsed block is held, where "
                           "no resting fixture ever is",
    "formulaMacroRow": "the MACROS page's own Repeater — empty whenever "
                       "`view.page` is not 2 (it defaults to 0, SHAPE) OR "
                       "no block is held, and no resting fixture is on "
                       "page 2 with one in hand",
    "formulaMacroBadge": "one MACROS row's own reading, the identical "
                         "shape `formulaMacroRow` states",
    # The CONFIG band's own two — the resting fixture seeds NO dump, so the
    # band's block Repeater has an empty model, and the takeover's field
    # list exists only while `editing` is up on top of that.
    # tests/test_config_editor.py feeds the band a real capture, taps a
    # group block and walks both by name, which is the coverage this walk
    # cannot give.
    "matrixConfigGroup": "the CONFIG band's block Repeater, whose model is "
                         "empty until a dump arrives, where no resting "
                         "fixture ever is",
    "configFieldRow": "the CONFIG takeover's field list, whose model is "
                      "empty until a group block is tapped, where no "
                      "resting fixture ever is",
}


def declared(name: str) -> bool:
    """Is this a name the surface is allowed to carry?"""
    return name in WELL_KNOWN or name in REPEATED


# ── The walk is VISUAL, and that is not a detail ──────────────────────────────
#
# `findChild`/`findChildren` walk the QOBJECT parent tree, and the contents of a
# `Repeater` delegate or a `Loader` are not in it — they are visual children of
# the row and QObject children of something else entirely. So a search for
# anything INSIDE a control comes back empty from a window that is plainly
# drawing six of them. Measured: `descend()` over `childItems()` finds 115
# descendants under `macroBay`, and `window.findChildren(QQuickItem,
# "knobValue")` finds none.
#
# The visual tree is also what "is it on screen" MEANS, which is the only
# question this module exists to answer, so this is the right walk rather than
# the working one.
#
# THE OTHER REASON NOT TO GO BACK, recorded because it wasted an hour before
# this one did: `findChild(QObject, name)` finds the right object and hands back
# a wrapper built from the TYPE YOU ASKED FOR — a bare `QObject` with no
# geometry on it. Once anything else in the process has made a proper
# `QQuickItem` wrapper for the same pointer, the two disagree about ownership,
# and reading the second raises
#
#     RuntimeError: libshiboken: Internal C++ object (QQuickItem) already
#     deleted
#
# on an object that has not been deleted and is still being drawn. That message
# sends you looking for a lifetime bug that is not there. `childItems()` returns
# properly typed items and has neither problem.


def _items(root):
    """The visual children of a window or an item."""
    if hasattr(root, "contentItem"):          # a QQuickWindow
        content = root.contentItem()
        return content.childItems() if content is not None else []
    if hasattr(root, "childItems"):           # a QQuickItem
        return root.childItems()
    return []


def _walk(root):
    """Every item under `root`, depth first, including `root` itself."""
    if root is not None and hasattr(root, "objectName"):
        yield root
    for child in _items(root):
        yield from _walk(child)


def find(root: QObject, name: str) -> QObject | None:
    """The one tree walk. `None` if nothing carries that `objectName`.

    Deliberately NOT raising on a miss. Half the callers are assertions that a
    thing is absent — the press sweep with a modal up has to be able to ask
    "is the tab strip reachable" and be told no.
    """
    if root is None:
        return None
    for item in _walk(root):
        if item.objectName() == name:
            return item
    return None


def find_all(root: QObject, name: str) -> list[QObject]:
    """Every item carrying that name. Used by the registry test to catch TWO.

    `find()` returns the first match, so a duplicated `objectName` is invisible
    to every ordinary caller: it answers with whichever the walk reached first
    and the test goes on passing against the wrong item.
    """
    if root is None:
        return []
    return [item for item in _walk(root) if item.objectName() == name]


def named(root: QObject, name: str) -> QObject:
    """`find()`, but a miss is an error naming what was looked for.

    For call sites that are about to read a property off the result, where
    `None` becomes an `AttributeError` several frames away from the cause.
    """
    found = find(root, name)
    if found is None:
        known = "declared" if declared(name) else "NOT EVEN DECLARED"
        raise LookupError(
            f"no item named {name!r} in the tree ({known} in probe.WELL_KNOWN). "
            f"If the surface is rendering, the name moved; if it is not, the "
            f"QML failed to load and this is the second failure, not the first."
        )
    return found
