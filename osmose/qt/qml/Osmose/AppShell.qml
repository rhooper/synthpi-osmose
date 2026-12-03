// AppShell.qml — what is on the surface, and what a modal takes away.
//
// Two jobs, and they are the two things v1's `Main.qml` did between its
// sections rather than in one place.
//
// ─── ONE: THE MACRO RULE ─────────────────────────────────────────────────────
//
// The macro bay is fixed-width — one slot per macro, so nothing moves when the
// page changes — and it is anchored RIGHT, because the preset panel leads. Its
// left edge is therefore a vertical rule the whole surface is built against:
// the preset panel ends at it, and the tab strip BEGINS at it. In v1 the strip
// reads `surface.width - macroBay.x`, which means the header's layout depends
// on an item three hundred lines away being laid out first. Here the rule is
// arithmetic on the parameter map, computed once, and handed down.
//
// ─── TWO: `enabled`, WHICH IS NOT THE SAME AS COVERED ────────────────────────
//
// A modal must DISABLE what is behind it, not merely cover it — see
// docs/TRAPS_SURFACE.md "A modal must DISABLE what is behind it, not
// merely cover it." Found here: the patch detail's CLOSE button, which
// sits exactly over the PRESETS tab, changed page as it dismissed, since
// `Modal.qml`'s MouseArea does not stop a `TapHandler` below it.
// `enabled: false` is what actually stops it, and Qt Quick Controls'
// `Popup { modal: true }` has the identical hole — one of the two reasons
// this project does not use Controls.
//
// `controlsLive` is deliberately NARROWER than `!modal`. The header stays live
// when the instrument is missing, because `activitySlot` opens SYSTEM's own
// DEVICE tab (`InfoView.qml`, since 2026-08-07 — `DeviceMenu`'s content, was
// `DeviceView` before that) and that is where the port name and the re-read
// live — the one thing you actually want to reach when the Osmose has gone.
// The preset panel and the browser stay live too; both read from the local
// database and are worth opening with nothing plugged in. What goes inert is
// the CONTROLS, which have nothing to send to.

import QtQuick
import Osmose

Item {
    id: shell

    // ── The macro rule ───────────────────────────────────────────────────
    // One width for every slider on the panel, and the bay is as wide as the
    // parameter map says the persistent page is. `Math.max` because a map with
    // no persistent page is a legitimate configuration and `-1 * gap` is not.
    readonly property int macroCount: Params.macroCount
    readonly property real macroBayWidth:
        macroCount * Theme.slotWidth + Theme.gap * Math.max(0, macroCount - 1)
    readonly property real macroRule: width - macroBayWidth

    // ── What answers a finger ────────────────────────────────────────────
    // `offline` is PORT PRESENCE, not connection: the Osmose never answers the
    // editor handshake other EaganMatrix devices do, so waiting for a reply
    // would report a perfectly working instrument as absent.
    readonly property bool offline: !Device.seen
    readonly property bool controlsLive: !ViewState.modal && !offline

    // ── The voice underlay — FIRST, and therefore under everything ───────
    //
    // The live MPE voices as light behind the page, only while notes are
    // down. First in the file so every page, bay and modal paints over it.
    // The control tiles are GLASS as of 2026-08-03 (`Theme.glass`), so the
    // glow shows through the squares around the knobs as well as through
    // the chassis seams — by the owner's request, and with the legibility
    // cost measured in VoiceUnderlay.qml's header; a knob's reading still
    // sits in an opaque hub. The KEYS lane on the arp page is the readout
    // and is untouched; this is presence. Idle it does not exist — see the
    // file's own header for the cost accounting.
    VoiceUnderlay {
        objectName: "voiceUnderlay"
        anchors.fill: parent
    }

    // ── The swipe to the visualizers ─────────────────────────────────────
    //
    // The display and three visualizers are a loop of four screens, a
    // sideways swipe apart. BENEATH every control, so a knob keeps its own
    // drag — see `SwipeZone.qml`. Off in the browser, whose list is dragged.
    SwipeZone {
        objectName: "displaySwipe"
        anchors.fill: parent
        enabled: Device.saverAllowed && !ViewState.modal
                 && !ViewState.browsing && ViewState.page !== "points"
        onSwiped: (step) => shell.turnScreen(step)
    }

    function turnScreen(step) {
        saverLayer.arriving = step
        ViewState.turnScreen(step)
    }

    Header {
        id: header
        objectName: "header"
        anchors { top: parent.top; left: parent.left; right: parent.right }
        macroRule: shell.macroRule
        // The narrow rule: live with no instrument, inert under a modal.
        enabled: !ViewState.modal
    }

    // ── The macro bay — always live ──────────────────────────────────────
    //
    // HIDDEN ON THE MATRIX PAGE, as of 2026-08-06's global-nav promotion —
    // the one exception among the "no-parameter, specially rendered" pages
    // (`arp`/`seq` keep it). The grid is the only view on this whole panel
    // that can WRITE to the instrument, and it used to have nearly the whole
    // 1280x400 surface to itself inside `detailModal` (1272x392); giving it
    // only the 158px ArpPage/SeqPage share below this bay would be a real
    // regression dressed up as a promotion. `MatrixPage` reclaims the 190px
    // this bay would otherwise hold, anchoring from `header.bottom` instead.
    MacroBay {
        id: macroBay
        objectName: "macroBay"
        anchors.top: header.bottom
        visible: !ViewState.browsing && ViewState.page !== "points"
        enabled: shell.controlsLive
    }

    // ── The preset panel — the macro bay's remaining width ───────────────
    //
    // LIVE WITH NO INSTRUMENT, which is the narrow rule the header gets and
    // the controls do not. Everything on it comes out of the local database
    // and is worth reading with nothing plugged in; a control with nothing to
    // send to is not.
    //
    // HIDDEN ON THE MATRIX PAGE for the identical reason `macroBay` is,
    // right above — the preset name this panel shows moves onto `MatrixPage`
    // itself instead, alongside the tools that used to share the old modal's
    // hero row with it.
    PresetPanel {
        id: presetPanel
        objectName: "presetPanel"
        visible: !ViewState.browsing && ViewState.page !== "points"
        enabled: !ViewState.modal
        anchors {
            top: header.bottom
            left: parent.left; leftMargin: 16
            right: macroBay.left; rightMargin: Theme.gap * 2
        }
        height: Theme.macroHeight

        // B4's line, and the one the signal was carried for. `Library` decides
        // WHETHER — a Matrix or Setting code is refused, because a filter set
        // from one would have no menu in the browser to display it or take it
        // off again — and it asks for the browser itself through
        // `browseRequested`, which the wiring turns into a page change. So a
        // refused tag moves nothing at all.
        onTagChosen: (code) => Library.showFilteredBy(code)
    }

    // ── The detail bay — swaps with the page ─────────────────────────────
    //
    // THE LEFT EDGE OF THE PANEL, x = 0. Not flush right, which is what it was,
    // and not the macro rule, which is where it was put first.
    //
    // Flush right meant the row's CONTENTS decided where the row began: a page
    // with three controls started at 860 and a page with seven at 431, so
    // changing tab slid every control sideways and the FX algorithm picker
    // moved every time an unused dial dropped out. Anchoring the start fixes
    // the one thing your hand aims at.
    //
    // The macro rule was the wrong start, and by a lot. The preset panel takes
    // the left of the MACRO bay only; this bay has the whole 1280. Starting at
    // 431 left 849 of it, and the FX row with all six dials and the double-wide
    // picker needs 1135 — so an algorithm using every dial would have run 286px
    // off the right of the panel, and nothing on screen says when that happens.
    // The last tile is simply not there.
    ControlRow {
        id: detailBay
        objectName: "detailBay"
        anchors { top: macroBay.bottom; left: parent.left; topMargin: Theme.gap }
        height: Theme.detailHeight - Theme.gap
        pageId: ViewState.page
        model: Params.pageModel(ViewState.page)
        // What the seed could not answer for. NOT `staleLabel`: these captions
        // come from the parameter map, and no dump can contradict them — see
        // `MacroBay`, which is where the label facet is bound and why.
        staleValues: Stale.values
        // The arp page is a keyboard and a tempo, not a run of controls, and
        // the browser takes the whole panel. SEQ is the looper's transport
        // plus its onset list, the identical reason. POINTS is the patch
        // grid, promoted onto the tab strip 2026-08-06 — `MatrixPage` below.
        visible: !ViewState.browsing && ViewState.page !== "arp"
                && ViewState.page !== "seq" && ViewState.page !== "points"
        enabled: shell.controlsLive
    }

    // ── The arp page ─────────────────────────────────────────────────────
    //
    // NOT A CONTROL ROW, which is why `ControlRow` above excludes it by name.
    // The arp is a keyboard and a tempo — the one page whose subject is a
    // GESTURE rather than a set of values — so it takes the whole band below
    // the macro bay instead of eight slots in a row.
    //
    // It is reached from the tempo block in the header, which is the only tab
    // on the surface that is not in the tab strip: you go there to change the
    // tempo, and the tempo is already on screen.
    //
    // ABOVE THE BUILD STAMP IN THIS FILE, AND THEREFORE UNDER IT ON SCREEN.
    // The stamp is bottom-left of the PANEL and stays there whatever page is
    // showing; the arp page fills the whole band below the macro bay, so
    // mounting it later covers the stamp with the TEMPO tile's chassis. That
    // is 339 pixels of a 202,240-pixel gate — 0.17%, entirely legible as
    // "something moved" and not as "the version disappeared".
    ArpPage {
        objectName: "arpPage"
        anchors { top: macroBay.bottom; left: parent.left; right: parent.right
                  bottom: parent.bottom }
        visible: ViewState.page === "arp" && !ViewState.browsing
        enabled: shell.controlsLive
        onTempo: (bpm) => Transport.setTempo(bpm)
        onToggle: (running) => Transport.setRunning(running)
        onTap: Transport.tap()
    }

    // ── The looper's SEQ page ────────────────────────────────────────────
    //
    // docs/superpowers/specs/archive/2026-08-05-looper-sequencer-design.md §3 —
    // record/play/stop and a placeholder onset list, not the UI sketch's own
    // pitch/time trace (§6, explicitly deferred). Same footprint as `ArpPage`
    // above rather than the sketch's "replace both bays" shape: the macro
    // ribbon stays visible here, which is the cheaper of the two options §6
    // names and the one this prototype builds.
    SeqPage {
        objectName: "seqPage"
        anchors { top: macroBay.bottom; left: parent.left; right: parent.right
                  bottom: parent.bottom }
        visible: ViewState.page === "seq" && !ViewState.browsing
        enabled: shell.controlsLive
    }

    // ── The MATRIX editor — its OWN top-level window, since 2026-08-07 ────
    //
    // Was here, anchored below `header`, from the 2026-08-06 tab-strip
    // promotion (docs/superpowers/specs/archive/2026-08-06-global-nav-design.md
    // §3.1/§3.2) until the owner asked for more room than one 400px-tall
    // strip shared with a 52px global header could give it: "matrix should
    // open a new window, not go to a tab." `MatrixWindow.qml` is that
    // window now — `MatrixWindowRouter` (`osmose/qt/matrix_window.py`)
    // hides THIS window and shows that one, and the reverse, off the exact
    // same `ViewState.page === "points"` fact this file's own `macroBay`/
    // `presetPanel`/`detailBay` guards below already read (see each of
    // their own comments) — nothing here needed to change because of that:
    // this window has nothing left to draw for `points` regardless of
    // whether it happens to be mapped at the moment, and the router is
    // what guarantees it never is while the matrix window shows the SAME
    // fact from the other side.

    // ── The note names — the underlay's words, and ABOVE the tiles ───────
    //
    // The owner's own instruction: "label the note being played, aligned
    // just above the bottom of the macro cells — in the grey area (that is
    // the alignment to use, not a constraint on where on the x axis to
    // draw)." So the BOTTOM is anchored to the bay and the x is the pitch
    // axis's business — see `VoiceNotes.qml`'s own header.
    //
    // ANCHORED TO `macroBay.bottom`, not to `Theme.headerHeight +
    // Theme.macroHeight`: the two agree today and the anchor goes on
    // agreeing if either metric moves. It holds on the pages where the bay
    // is invisible too — an invisible Item still has geometry — which is
    // what keeps the band from jumping on `arp`, where the bay is up, and
    // on `browsing`, where this is gated off anyway.
    //
    // HERE AND NOT BESIDE `VoiceUnderlay` AT THE TOP OF THE FILE. The
    // underlay is first so every tile paints over it, which is right for
    // light and wrong for words: a name under 45% glass is a smudge. This
    // is declared after both bays and therefore paints over them, and
    // before the browser, SYSTEM, the modals and the three scrims, every
    // one of which takes the whole panel.
    VoiceNotes {
        objectName: "voiceNotes"
        anchors { left: parent.left; right: parent.right
                  bottom: macroBay.bottom; bottomMargin: 1 }
    }

    // ── The build ────────────────────────────────────────────────────────
    // Bottom left of the PANEL, and it stays there whatever is under it.
    //
    // It used to ride above the FX algorithm tile as a `ScaleSelect` footnote,
    // which was wrong twice over: the binding stamped it on every scale on the
    // surface rather than that one, and it moved whenever the tile did. A fixed
    // corner is findable and ignorable, which is the whole brief, and no tile
    // can be either.
    //
    // The corner is not empty — the detail row starts at x = 0 — so this is
    // drawn OVER the first tile. That is deliberate and it survives the page
    // changing: every control on this surface leaves its bottom left clear (a
    // knob's label is top-centre and its value is in the hub, a scale's caption
    // is bottom-CENTRE), so at 11px and half-lit it reads as chassis rather
    // than as part of whatever it is sitting on.
    //
    // It sits in `AppShell` and not in `ControlRow` for the same reason: it
    // belongs to the PANEL, not to whatever the panel is currently showing.
    Text {
        objectName: "buildStamp"
        visible: !ViewState.browsing
        anchors { left: parent.left; leftMargin: 12
                  bottom: parent.bottom; bottomMargin: 6 }
        text: Ui.buildVersion
        color: Theme.fade(Theme.ink, 0.5)
        font { family: Theme.faceValue; pixelSize: Theme.sizeMicro - 1 }
    }

    // ── The browser — the one page that takes the whole panel ────────────
    //
    // LAST IN THE FILE, so it is above everything: it fills the surface and
    // must cover the header, both bays and the build stamp. Every one of those
    // is `visible: !ViewState.browsing` as well, because covering is not
    // disabling — the tab strip sits directly under the browser's search box,
    // and left visible it took the tap meant for search and changed page.
    PresetBrowser {
        objectName: "presetBrowser"
        anchors.fill: parent
        visible: ViewState.browsing
        // Live with no instrument, like the panel: the browser reads the local
        // database and is worth opening with nothing plugged in. It is `modal`
        // rather than `controlsLive` for exactly that reason.
        enabled: !ViewState.modal

        // Leaving the browser lands on FX, not on wherever you opened it from.
        // It used to return to where you came from, on the reasoning that
        // picking a sound should put you back — but the two ways in are the
        // PRESETS tab and a tag chip, and after either the next thing you do is
        // PLAY what you just loaded. FX is where that is: the macro row is on
        // screen there whatever page is up, and the global effects are the
        // controls a new sound is actually reached for.
        onDismissed: ViewState.dismissBrowser()
    }

    // ── InfoView — everything that is not about the sound currently loaded
    // PLUS everything the panel knows about the sound that is, PLUS what
    // this session is talking to — full-screen, labelled SYSTEM ───────────
    //
    // The owner's own words, 2026-08-06: "INFO will contain the tabs from
    // PATCH and INFO, and the extra link from the osmose logo to the INFO
    // tab contents can be removed." Replaces the old `detailModal`
    // (`PatchDetail`'s PRESET/CONFIG, 1272x392) AND the DIAGNOSTICS half of
    // `GlobalView`. NOT a `Modal`: it fills the surface itself, the way
    // `Screensaver` does below, rather than floating a box over it — so it
    // is `enabled: !ViewState.modal` here (nothing draws IT that way) and
    // its OWN content is what every other item's `!ViewState.modal`/
    // `shell.controlsLive` gating disables.
    //
    // THE OWNER'S FURTHER INSTRUCTION, 2026-08-07: "move Device button to a
    // tab in INFO and rename INFO to SYSTEM." `DeviceView.qml` — what this
    // session is talking to, `DeviceMenu`'s content, previously a THIRD
    // full-screen destination reached from `activitySlot` with no path to
    // this screen at all — is GONE, its content now a third tab here (see
    // `InfoView.qml`'s own DEVICE segment). This block absorbs the three
    // signal connections `DeviceView`'s own instantiation used to carry —
    // `deviceReread`/`deviceScan`/`deviceSaverPicked` below, unchanged in
    // BEHAVIOUR, only in which screen's `onDismissed` they ride: DEVICE's
    // own actions still close the WHOLE screen on the way, exactly as they
    // closed `DeviceView` before, where DIAGNOSTICS/PRESET's identical-
    // looking `RE-READ` (`onResynced`) deliberately does not — see the two
    // handlers' own comments below for why that asymmetry is kept rather
    // than smoothed away. There is no `deviceReboot` to wire: the whole
    // reboot feature (the QML button, its signal chain, `Engine.reboot()`
    // itself) was removed the same day, having never actually worked —
    // see CLAUDE.md's Status section, under SYSTEM.
    //
    // The LABEL says SYSTEM now (`PresetPanel.qml`'s button, this file's
    // own `InfoView.qml`); the internal names — `infoOpen`, `infoView`,
    // `InfoView.qml`'s own filename, this instantiation's `objectName` —
    // keep theirs, on the standing rule that an identifier is renamed only
    // where the old one would confuse a reader, not by reflex whenever a
    // label changes (see `Diagnostics.qml`'s own header on `id: info`).
    //
    // ABOVE THE BROWSER: the FAULT flash, the REMOTE badge, the INFO/SYSTEM
    // button and `activitySlot` all stay live while browsing.
    InfoView {
        objectName: "infoView"
        anchors.fill: parent
        visible: ViewState.infoOpen
        saver: saverLayer
        onDismissed: ViewState.infoOpen = false
        onResynced: Device.reread()
        onStarred: Library.toggleFavourite(CurrentPreset.address.bank,
                                           CurrentPreset.address.program)
        // RESTORE IS A RECALL OF THE PRESET'S OWN SLOT — there is no other
        // mechanism, and there does not need to be: reloading the preset is
        // exactly what "put it back as it is stored" means. It goes through
        // `Library` rather than straight at the engine for the same reason
        // every other recall does, including the one-frame defer.
        onRestored: {
            Library.selectPreset(CurrentPreset.address.bank,
                                 CurrentPreset.address.program)
        }
        // A section of PRESET leads to the page its readings live on. The
        // screen CLOSES on the way: it covers the whole panel, so changing
        // the page behind it and leaving it up would be navigation you
        // cannot see.
        onNavigated: (page) => {
            ViewState.infoOpen = false
            ViewState.go(page)
        }
        // A tag leads to the browser narrowed to it. THE PAGE CHANGE IS NOT
        // DONE HERE. `Library` is what decides whether the browse is
        // legitimate — a Matrix or Setting code has no filter menu, so
        // `showFilteredBy` refuses it and never emits — and doing it in
        // this handler would mean a refused tag still changed the page and
        // dumped you in an unfiltered library with no way to tell why.
        // `wiring.py` answers `browseRequested`, and shuts this on the way.
        onBrowsed: (code) => Library.showFilteredBy(code)

        // ── The DEVICE tab's own three actions, carried over from the old
        // `DeviceView` instantiation, UNCHANGED IN BEHAVIOUR ──────────────
        onDeviceReread: {
            Device.reread()
            ViewState.infoOpen = false
        }
        // A manual screensaver. THE PIECE IS STAGED BEFORE THE STATE
        // FLIPS: `sleepNow()` reaches `IdlePolicy.sleep_now`, which
        // publishes `saver` inside this same call stack, and the saver's
        // `onActiveChanged` reads `nextPiece` right then — the other
        // order would draw a random piece and jump. The screen shuts
        // FIRST, the `onDeviceScan` hand-over rule below: a wake must
        // land on the panel, not on a screen somebody opened ten minutes
        // ago — and when a TOUCH wakes this saver, the screen comes BACK
        // on the DEVICE tab, so the next piece is one tap away
        // (`IdlePolicy.handSaverWokenByTouch` → `ViewState.infoOpen`/
        // `infoView`, in `app.py`; a playing wake deliberately does not).
        onDeviceSaverPicked: (piece) => {
            ViewState.infoOpen = false
            saverLayer.nextPiece = piece
            Device.sleepNow()
        }
        // ONE MODAL AT A TIME, and the screen is what hands over: shutting
        // itself first means `ViewState.modal` never drops, so nothing
        // underneath is live for the frame in between.
        onDeviceScan: {
            ViewState.infoOpen = false
            ViewState.scanOpen = true
        }
    }

    // ── The remaining modals ─────────────────────────────────────────────
    //
    // Every one of them is covered by `ViewState.modal`, which is what turns
    // `enabled` off on the header, both bays, the panel and the browser —
    // the same MouseArea-vs-TapHandler mechanism this file's own header
    // note above already explains (docs/TRAPS_SURFACE.md).
    //
    // `test_modals.py::test_a_modal_leaves_NOTHING_beneath_it_reachable` is
    // the gate, per modal, by name — NOT `test_press.py`, which this said
    // until 2026-08-03 and which did not exist for most of that time.

    Modal {
        objectName: "scanModal"
        shown: ViewState.scanOpen
        title: "SCAN PRESETS"
        panelWidth: 760
        panelHeight: 320
        content: ScanPanel {
            anchors.fill: parent
            total: 640                      // the five factory banks
            onStart: (mode) => Device.startScan(mode)
            onCancel: Device.cancelScan()
            onDismiss: ViewState.scanOpen = false
        }
    }

    // ── Saved settings: SAVE, and one setting's RENAME/DELETE ────────────
    //
    // HERE AND NOT IN THE PANEL OR THE BROWSER that open them. A modal takes
    // the whole surface, and what disables the rest of it is
    // `ViewState.modal` — which turns `enabled` off on the browser and the
    // panel as well, so a modal declared INSIDE either would disable itself
    // along with everything it covers. Both flags count in `modal`, and
    // `test_modals.py`'s gate names both.

    // SAVE, from the panel's +. The name is PREFILLED AS IT OPENS — the
    // applied setting's own, so saving over it is one tap, or "setting N"
    // with N the lowest number this preset's settings leave free. Asked then
    // rather than bound: a binding would retype the field under a finger the
    // moment the library changed.
    Modal {
        objectName: "saveSettingModal"
        shown: ViewState.saveSettingOpen
        title: "SAVE SETTING"
        // The panel's full height: four rows of keys need it, and the name
        // row above them is the field and its two buttons.
        panelWidth: 900
        panelHeight: 392
        onShownChanged: {
            if (shown)
                saveEditor.text = CurrentPreset.setting !== ""
                    ? CurrentPreset.setting
                    : Library.suggestSettingName(CurrentPreset.address.bank,
                                                 CurrentPreset.address.program)
        }
        content: TextEntryEditor {
            id: saveEditor
            objectName: "saveSettingEditor"
            anchors.fill: parent
            okLabel: "SAVE"
            // Shut AFTER asking: the save is synchronous, and a refusal comes
            // back as `CurrentPreset.applyNote`, which the panel shows once
            // this is out of the way.
            onAccepted: (name) => {
                CurrentPreset.saveSetting(name)
                ViewState.saveSettingOpen = false
            }
            onCancelled: ViewState.saveSettingOpen = false
        }
    }

    // RENAME and DELETE, from a long-press on a setting's cell in the
    // browser. `ViewState.settingActions` is the setting's id, and its name is
    // read once as the modal opens — the same once-only reason as the
    // prefill above.
    //
    // DELETE ASKS TWICE. A setting is the owner's own work and there is no
    // undo; the first tap arms it and says so, the second deletes. Shutting
    // the modal disarms it.
    Modal {
        id: actionsModal
        objectName: "settingActionsModal"
        shown: ViewState.settingActions >= 0
        property bool renaming: false
        property bool deleteArmed: false
        property string settingName: ""
        title: renaming ? "RENAME SETTING" : "SETTING"
        panelWidth: renaming ? 900 : 620
        panelHeight: renaming ? 392 : 200
        onShownChanged: {
            renaming = false
            deleteArmed = false
            if (shown)
                settingName = Library.setting_name(ViewState.settingActions)
        }
        content: Item {
            anchors.fill: parent

            Column {
                anchors.fill: parent
                spacing: 18
                visible: !actionsModal.renaming

                Text {
                    width: parent.width
                    text: actionsModal.settingName
                    color: Theme.ink
                    elide: Text.ElideRight
                    font { family: Theme.faceLabel; pixelSize: Theme.sizePreset + 7 }
                }

                Row {
                    id: actionRow
                    width: parent.width
                    spacing: Theme.gap
                    readonly property real cell: (width - spacing * 2) / 3

                    Action {
                        objectName: "settingRename"
                        width: actionRow.cell
                        label: "RENAME"
                        onTriggered: {
                            actionsModal.deleteArmed = false
                            renameEditor.text = actionsModal.settingName
                            actionsModal.renaming = true
                        }
                    }
                    Action {
                        objectName: "settingDelete"
                        width: actionRow.cell
                        label: "DELETE"
                        detail: actionsModal.deleteArmed ? "tap again to delete" : ""
                        onTriggered: {
                            if (!actionsModal.deleteArmed) {
                                actionsModal.deleteArmed = true
                                return
                            }
                            Library.deleteSetting(ViewState.settingActions)
                            ViewState.settingActions = -1
                        }
                    }
                    Action {
                        objectName: "settingActionsClose"
                        width: actionRow.cell
                        label: "CLOSE"
                        onTriggered: ViewState.settingActions = -1
                    }
                }
            }

            TextEntryEditor {
                id: renameEditor
                objectName: "renameSettingEditor"
                anchors.fill: parent
                visible: actionsModal.renaming
                okLabel: "RENAME"
                onAccepted: (name) => {
                    Library.renameSetting(ViewState.settingActions, name)
                    ViewState.settingActions = -1
                }
                // Back to the choice, not out: CANCEL undoes the RENAME tap
                // and nothing more.
                onCancelled: actionsModal.renaming = false
            }
        }
    }

    // ── Offline, dim, screensaver ────────────────────────────────────────
    // FOUR LAYERS, AND THE ORDER IS THE DESIGN. Last is topmost.
    //
    //   1. the offline scrim   dims every control at once
    //   2. the dim overlay     the 3-minute idle dim, over everything
    //   3. the offline notice  ABOVE the dim, so the one thing that says why
    //                          nothing works stays readable while the rest of
    //                          the panel goes to half
    //   4. the screensaver     over all of it
    //
    // All four are INSIDE the surface, so they are turned with everything else.
    // Parented above the rotation they would be laid out in the unrotated frame
    // and drawn 400px wide down a 1280px panel — the same trap that lost the
    // filter dropdowns entirely.
    //
    // Above the modals, too, and that is not an oversight: a modal is something
    // you opened, and the panel dimming under it while you read it is exactly
    // what should happen if you then walked away.

    // Dims the controls rather than removing or disabling them. What they READ
    // is still the last thing the Osmose reported and that is worth keeping
    // legible; what they cannot do is reach a device that is not there. A plain
    // Rectangle, deliberately — it has no MouseArea, so it does not swallow
    // taps and the browser and the patch detail stay usable while the
    // instrument is unplugged.
    Rectangle {
        objectName: "offlineScrim"
        anchors.fill: parent
        color: Theme.chassis
        visible: shell.offline
        opacity: 0.62
        Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }
    }

    // The 3-minute dim. THIS PANEL HAS NO BACKLIGHT CONTROL — the Waveshare
    // HDMI variant exposes nothing under /sys/class/backlight and the X server
    // has no DPMS extension — so "dim the screen" can only ever be an overlay.
    // It saves no power and rests no pixels; the screensaver is what does that,
    // which is why the savers keep moving.
    Rectangle {
        objectName: "dimOverlay"
        anchors.fill: parent
        color: "black"
        visible: opacity > 0
        opacity: Device.idleState === "dim" ? 0.5 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.easeDim
                                                easing.type: Easing.InOutQuad } }
    }

    OfflineNotice {
        objectName: "offlineNotice"
        anchors.fill: parent
        // Not while the screensaver is up: the saver is the panel's answer to
        // an idle instrument, and a warning blinking behind it would be a
        // warning nobody is there to read.
        shown: shell.offline && Device.idleState !== "saver"
    }

    Screensaver {
        // The id is for the device menu's manual trigger — `saverLayer`
        // rather than `screensaver` so nothing inside a child ever shadows
        // the objectName the tests look up.
        id: saverLayer
        objectName: "screensaver"
        anchors.fill: parent
        active: Device.idleState === "saver"
        order: Device.saverOrder
    }

    // ...AND THE SWIPE ONWARDS. Only over a visualizer that was swiped to: a
    // saver that came up by itself is woken by a touch (`qt/idle.py`), and
    // one picked in SYSTEM goes back there. A tap returns to the display.
    SwipeZone {
        objectName: "visualizerSwipe"
        anchors.fill: parent
        visible: ViewState.screen > 0
        onSwiped: (step) => shell.turnScreen(step)
        TapHandler { onTapped: ViewState.screen = 0 }
    }

    // THE SAVERS' NOTES (patch-savers design §5.1/§5.2): live while a
    // hand-started saver is up, an echo while an idle-started one is, and
    // nothing at all while the panel is awake. `NoteEcho` is a singleton,
    // so these are `Binding`s rather than property assignments.
    Binding { target: NoteEcho; property: "live"
              value: Device.idleState === "saver" && Device.saverLive }
    Binding { target: NoteEcho; property: "replaying"
              value: Device.idleState === "saver" && !Device.saverLive }
}
