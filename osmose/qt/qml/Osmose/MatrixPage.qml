// MatrixPage.qml — the grid, as a page: what the EaganMatrix is actually
// wired like, and the only view on this whole panel that can WRITE to it.
//
// Promoted off `PatchDetail`'s old MATRIX segment onto the main tab strip
// 2026-08-06 (docs/superpowers/specs/archive/2026-08-06-global-nav-design.md §3.1,
// §3.2) — reachable in one tap now, immediately after PRESETS, rather than
// two (PATCH, then the MATRIX segment) behind a door labelled for something
// else. `id: points`; the LABEL says MATRIX — see `osmose.yaml` and
// `viewstate.py` for the same naming trap stated at the same length.
//
// ─── WHAT MOVED HERE, AND WHY THIS IS NOT MERELY A RELABELLED BAND ─────────
//
// Six items lived on `PatchDetail`'s hero row, drawn only while the MATRIX
// segment was selected: VERIFY, HELP, PARK/STASH, ADD, RESET, and the
// hero's own collapse-while-picking behaviour. All six move here, verbatim
// in substance — the `Matrix.*` states they read and set
// (`picking`/`helping`/`stashing`/`arming`) are UNCHANGED, only the QML that
// draws the controls moved. RE-READ did NOT move: it never showed on the
// matrix view in the first place (VERIFY already commissions the identical
// ~605-message read and additionally judges it), so `PatchDetail.qml`'s own
// `detailReread` simply stops being conditional now that `points` can never
// be its `detailView`.
//
// THE SPACE BUDGET IS NEW, not inherited. The old modal gave the grid nearly
// the whole 1280x400 panel (1272x392) because `MacroBay`/`PresetPanel` sit
// BEHIND a modal, dimmed but still occupying their own 190px. A page cannot
// borrow that trick — `AppShell.qml` hides `macroBay`/`presetPanel` outright
// while `ViewState.page === "points"` and anchors this page from
// `header.bottom` rather than `macroBay.bottom`, which is what
// `ArpPage`/`SeqPage` do (see their own header comments and `AppShell.qml`'s
// notes on `macroBay`/`presetPanel`). That is why this page carries its own
// compact header (below) rather than relying on the preset panel that used
// to sit above the old modal: without it, nothing on the MATRIX page would
// say which preset you are editing.

import QtQuick 2.15
import Osmose 1.0

Item {
    id: root

    readonly property int headerHeight: 36
    readonly property int bandGap: 4

    // COLLAPSED WHILE THE VALUE PICKER IS UP, AND ONLY THEN — since
    // 2026-08-07 (docs/superpowers/specs/archive/2026-08-07-matrix-window-
    // declutter-design.md). The old 52px header collapsed for CONFIG/
    // FORMULAS too, because VERIFY/HELP/PARK/ADD/RESET lived here and none
    // of them address a screen that is not the grid — but ALL of that moved
    // out (the four tools to `MatrixPointBand`'s own cluster, ADD to the
    // grid's own SOURCE header), and what is LEFT — the patch name and the
    // GRID/CONFIG/FORMULAS band — is the one thing CONFIG and
    // FORMULAS still need on screen: the way back to GRID. So this band
    // stays up for both swapped states now and only the picker, which
    // wants every pixel for its own swatches, still takes it away.
    readonly property bool collapsed: Matrix.picking
    readonly property int effectiveHeaderHeight: collapsed ? 0 : headerHeight

    // GRID -> CONFIG -> FORMULAS, DIRECT-LANDING rather than cycling:
    // `Matrix.setInfoMode` already forces every sibling occupant back to
    // rest on the way in, so this only has to name the destination.
    function gotoMode(mode) {
        Matrix.setInfoMode(mode)
    }

    // ── The page's own header: the patch name, and the way into every
    // occupant of the grid's rectangle ────────────────────────────────────
    Item {
        id: pageHeader
        objectName: "matrixPageHeader"
        anchors { top: parent.top; left: parent.left; right: parent.right }
        height: root.effectiveHeaderHeight
        visible: !root.collapsed
        clip: true

        Rectangle {
            id: spine
            anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
            width: 8
            radius: 3
            color: Theme.tagColour(CurrentPreset.address.category !== undefined
                                   ? CurrentPreset.address.category : "")
        }

        // PATCH NAME AT `Theme.sizePreset` (21px), DOWN FROM `sizeValue`
        // (30px) — the same size preset names already read at in the
        // browser, not a new constant. Its line box (~26px) fits inside the
        // 28px `gridRowHeight`/`navigatorHeight` it is now visually level
        // with, "about one cell tall". CATEGORY TEXT AND THE ADDRESS
        // ("bank N · preset N" / "no slot known yet" / "not in the
        // database") ARE GONE — the 8px spine above carries the category as
        // hue alone, and the two special address states lose their only
        // on-page voice here. The design's own accepted fallback:
        // `CurrentPreset.canRestore` is ALREADY exactly `address.placed`
        // (see `current_preset.py`), so RESET (now on `MatrixPointBand`'s
        // own cluster) was ALREADY disabled for both "no slot known yet"
        // and "not in the database" before this change — nothing new was
        // needed to keep that meaning reachable, only its WORDS are gone.
        // THE ★ IS GONE TOO: the toggle still lives in the preset browser,
        // so a shortcut is lost here, not a capability.
        Text {
            id: presetNameText
            objectName: "matrixPagePresetName"
            anchors { left: spine.right; leftMargin: 14; right: modeBand.left
                      rightMargin: 18; verticalCenter: parent.verticalCenter }
            text: CurrentPreset.name
            color: Theme.ink
            elide: Text.ElideRight
            font { family: Theme.faceLabel; pixelSize: Theme.sizePreset
                   weight: Font.Medium }
        }

        // ── GRID / CONFIG / FORMULAS ───────────────────────────────────────
        //
        // MOVED HERE OFF `MatrixEditor.qml`'s OWN 92x28 CORNER TOGGLE,
        // 2026-08-07 — that control cycled through one state at a time;
        // these three land directly, each wearing its own occupant's hue
        // when current. `Theme.matrixChromeReserve` is the SAME margin
        // `MatrixEditor.qml`'s old toggle kept clear of `MatrixWindowChrome.
        // qml`'s close button and priority badge — this row is what now
        // sits at that same top-right corner instead.
        //
        // A FOURTH ITEM, MODULES, lived here too (gated behind
        // `Ui.modulesEnabled`, dashed/dimmed at rest as a prototype
        // indicator) — removed 2026-08-11 along with the whole MODULES
        // prototype; see CLAUDE.md's own note.
        //
        // DOES NOT COLLAPSE WITH `root.collapsed` gating only the picker
        // (see that property's own comment) — this band is the one thing
        // CONFIG/FORMULAS still need on screen: the way back.
        Row {
            id: modeBand
            objectName: "matrixModeBand"
            anchors { right: parent.right
                      rightMargin: Theme.matrixChromeReserve
                      verticalCenter: parent.verticalCenter }
            spacing: 6

            readonly property var items: [
                {"mode": "grid", "label": "GRID",
                 "hue": Theme.pageColour("points")},
                {"mode": "config", "label": "CONFIG",
                 "hue": Theme.categoryColour("routing", true, false)},
                {"mode": "formulas", "label": "FORMULAS",
                 "hue": Theme.categoryColour("shaping", true, false)},
            ]

            Repeater {
                model: modeBand.items

                Rectangle {
                    id: modeItem
                    objectName: "matrixModeItem"
                    required property var modelData
                    // Exposed for `probe.find_all` to filter on — three
                    // instances share one `objectName`, the REPEATED
                    // discipline every other multi-instance name on this
                    // surface already follows.
                    readonly property string mode: modelData.mode
                    readonly property bool current: Matrix.infoMode === mode
                    width: 92
                    height: 32
                    radius: Theme.radius
                    color: Theme.pressed(
                        modeItem.current
                            ? Theme.washed(modeItem.modelData.hue, 0.16)
                            : Theme.chassis,
                        modeItemTap.pressed)
                    border { width: modeItem.current ? 2 : 1
                             color: modeItem.current ? modeItem.modelData.hue
                                                      : Theme.wellEdge }

                    Text {
                        anchors.centerIn: parent
                        text: modeItem.modelData.label
                        color: modeItem.current ? modeItem.modelData.hue
                                                : Theme.inkDim
                        font { family: Theme.faceLabel
                               pixelSize: Theme.sizeTab
                               letterSpacing: 1.2; weight: Font.DemiBold }
                    }

                    TapHandler {
                        id: modeItemTap
                        onTapped: root.gotoMode(modeItem.mode)
                    }
                }
            }
        }
    }

    // ── The grid itself ──────────────────────────────────────────────────
    MatrixEditor {
        objectName: "detailPointsBand"
        anchors { top: pageHeader.bottom; left: parent.left; right: parent.right
                  bottom: parent.bottom; topMargin: root.bandGap }
    }
}
