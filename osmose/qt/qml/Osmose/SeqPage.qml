// SeqPage.qml — the looper's transport. §3's first rung, and §4's stacking.
//
// docs/superpowers/specs/archive/2026-08-05-looper-sequencer-design.md §3/§4/§6, and
// the CHEAPER of the two shapes §6 names rather than the UI sketch's own
// "replaces both bays" version
// (docs/superpowers/specs/sketches/sequencer-ui-sketch.html): this page uses
// the EXISTING 158px detail-bay budget, the same footprint `ArpPage` already
// takes below the macro bay, rather than adding the tab-strip rethink and the
// macro-bay-hiding escape hatch the sketch's own "cost, stated rather than
// hidden" section flags as unresolved. The macro ribbon stays on screen here,
// same as every other page.
//
// TAKE CHIPS ARE MULTI-SELECT, AS OF §4 — a tap TOGGLES a take in/out of the
// playing set (`Looper.toggleTake`) rather than moving a single selection
// (the old `Looper.select`, still used by nothing on this page now). Two
// independent facts, drawn the same way `FilterMenu.qml`'s own tag chips
// separate "chosen" from "this row's own colour": FILL is `playingTakes`
// membership — washed with `Theme.statusColour("live")`, the identical
// colour the PLAY button already fills with while playing, because both
// answer "is this sounding right now" — and BORDER is `activeTake`, the one
// take whose onsets/position the transport's own readout below is
// describing, unchanged from the first rung's single-select look.
//
// TWO ROWS IN ONE 158PX BAND, WHICH `ArpPage` DOES NOT NEED TO SHARE: a
// transport (record/play/stop, take chips) on top, and — the placeholder the
// design's §6 names as an acceptable substitute for the sketch's own
// pitch/time trace — a compact, CAPPED list of the selected take's note
// onsets underneath. Capped rather than scrolled: a take can hold dozens of
// onsets (61 in the real capture `tests/test_looper.py` exercises this
// against) and 85px does not hold a scrollable list on this panel, so this
// shows what fits and SAYS how much does not — the counted overflow chip —
// rather than silently truncating, which is the budget failure CLAUDE.md's
// own trap list already warns this surface has hit before.

import QtQuick
import Osmose

Item {
    id: root

    readonly property bool recording: Looper.recording
    readonly property bool playing: Looper.playing
    readonly property var playingTakes: Looper.playingTakes
    readonly property int takeCount: Looper.takeCount
    readonly property int activeTake: Looper.activeTake
    readonly property var onsets: Looper.onsets

    // "1:23.4", not "83.4s" — a position readout reads faster as minutes and
    // seconds once a take runs past a minute, and this project's own ruler
    // convention (the UI sketch's foot-note) already reads wall-clock time
    // rather than inventing a bar grid.
    function formatPosition(seconds) {
        const whole = Math.max(0, seconds)
        const minutes = Math.floor(whole / 60)
        const rest = (whole - minutes * 60).toFixed(1)
        return minutes + ":" + (rest < 10 ? "0" : "") + rest
    }

    // ── Transport ────────────────────────────────────────────────────────
    Row {
        id: transport
        anchors { top: parent.top; left: parent.left; leftMargin: 16
                  right: parent.right; rightMargin: 16 }
        height: 64
        spacing: Theme.gap

        Repeater {
            model: root.takeCount

            Rectangle {
                id: chip
                objectName: "takeChip"
                required property int index
                // SELECTED — the one take the readout below describes.
                // Border only; unchanged in meaning from the first rung.
                readonly property bool selected: chip.index === root.activeTake
                // PLAYING — this take's OWN membership in the stacked
                // playing set (§4), independent of `selected`: a chip can
                // play without being the one shown, and vice versa.
                readonly property bool playingNow:
                    root.playingTakes.indexOf(chip.index) >= 0
                width: 50
                height: 56
                anchors.verticalCenter: parent.verticalCenter
                radius: Theme.radius
                color: Theme.pressed(
                    chip.playingNow
                    ? Theme.washed(Theme.statusColour("live"), 0.30)
                    : Theme.pageWash("seq"), chipTap.pressed)
                border { width: chip.selected ? 2 : 1
                         color: chip.selected ? Theme.pageColour("seq") : Theme.wellEdge }

                Text {
                    anchors.centerIn: parent
                    text: "T" + (chip.index + 1)
                    color: chip.playingNow ? Theme.ink : Theme.inkDim
                    font { family: Theme.faceValue; pixelSize: Theme.sizeLabel
                           weight: chip.selected ? Font.DemiBold : Font.Normal }
                }

                TapHandler { id: chipTap; onTapped: Looper.toggleTake(chip.index) }
            }
        }

        // ── REC ──────────────────────────────────────────────────────────
        Rectangle {
            width: 76
            height: 64
            anchors.verticalCenter: parent.verticalCenter
            radius: Theme.radius
            // Opaque at rest (Theme.washed), then pressed — never a bare fade
            // under a finger, the trap `Theme.pressed`'s own docstring names.
            color: Theme.pressed(
                root.recording
                ? Theme.washed(Theme.statusColour("absent"), 0.30)
                : Theme.pageWash("seq"), recTap.pressed)
            border { width: root.recording ? 2 : 1
                     color: root.recording ? Theme.statusColour("absent")
                                           : Theme.wellEdge }

            Row {
                anchors.centerIn: parent
                spacing: 6
                Rectangle {
                    width: 12; height: 12; radius: 6
                    anchors.verticalCenter: parent.verticalCenter
                    color: Theme.statusColour("absent")
                    visible: root.recording
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "REC"
                    color: Theme.ink
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeTab
                           letterSpacing: 2.0; weight: Font.DemiBold }
                }
            }

            TapHandler { id: recTap; onTapped: Looper.recordToggle() }
        }

        // ── PLAY ─────────────────────────────────────────────────────────
        Rectangle {
            width: 76
            height: 64
            anchors.verticalCenter: parent.verticalCenter
            radius: Theme.radius
            readonly property bool canPlay:
                !root.recording && root.activeTake >= 0
            color: Theme.pressed(
                root.playing
                ? Theme.washed(Theme.statusColour("live"), 0.30)
                : Theme.pageWash("seq"), playTap.pressed)
            border { width: root.playing ? 2 : 1
                     color: root.playing ? Theme.statusColour("live")
                                         : Theme.wellEdge }
            opacity: canPlay || root.playing ? 1.0 : 0.4

            Text {
                anchors.centerIn: parent
                text: "▶ PLAY"
                color: Theme.ink
                font { family: Theme.faceLabel; pixelSize: Theme.sizeTab
                       letterSpacing: 1.4; weight: Font.DemiBold }
            }

            TapHandler { id: playTap; onTapped: Looper.play() }
        }

        // ── STOP ─────────────────────────────────────────────────────────
        Rectangle {
            width: 76
            height: 64
            anchors.verticalCenter: parent.verticalCenter
            radius: Theme.radius
            color: Theme.pressed(Theme.pageWash("seq"), stopTap.pressed)
            border { width: 1; color: Theme.wellEdge }

            Text {
                anchors.centerIn: parent
                text: "■ STOP"
                color: Theme.ink
                font { family: Theme.faceLabel; pixelSize: Theme.sizeTab
                       letterSpacing: 1.4; weight: Font.DemiBold }
            }

            TapHandler { id: stopTap; onTapped: Looper.stop() }
        }

        // ── Position / duration ─────────────────────────────────────────
        Column {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            Text {
                text: root.formatPosition(Looper.positionS) + " / "
                     + root.formatPosition(Looper.durationS)
                color: Theme.ink
                font { family: Theme.faceValue; pixelSize: Theme.sizeValue - 6 }
            }
            Text {
                // NO CLOCK EXISTS YET — the same honesty the UI sketch's own
                // ruler states rather than inventing a bar grid to snap to.
                text: root.recording ? "recording" : root.playing ? "playing"
                                     : "free timing"
                color: Theme.inkFaint
                font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                       italic: true }
            }
        }
    }

    // ── The placeholder timeline: a compact, CAPPED list of note onsets ────
    // Not the sketch's pitch/time trace — the design's own §6 names this as
    // an acceptable substitute for a first prototype.
    Item {
        id: onsetArea
        objectName: "onsetArea"
        anchors { top: transport.bottom; topMargin: Theme.gap
                  left: parent.left; leftMargin: 16
                  right: parent.right; rightMargin: 16
                  bottom: parent.bottom; bottomMargin: 10 }

        readonly property int cellWidth: 118
        readonly property int cellHeight: 30
        readonly property int columns: Math.max(1, Math.floor(width / cellWidth))
        readonly property int rows: 2
        readonly property int capacity: columns * rows
        readonly property var shown: root.onsets.slice(0, capacity)
        readonly property int overflow: Math.max(0, root.onsets.length - capacity)

        Text {
            visible: root.activeTake < 0
            anchors.left: parent.left
            anchors.top: parent.top
            text: root.takeCount === 0
                  ? "no take recorded yet — tap REC to record one"
                  : "no take selected — tap a T slot above"
            color: Theme.inkFaint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                   italic: true }
        }

        Text {
            visible: root.activeTake >= 0 && root.onsets.length === 0
            anchors.left: parent.left
            anchors.top: parent.top
            text: root.recording ? "recording…" : "this take has no notes"
            color: Theme.inkFaint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                   italic: true }
        }

        Grid {
            id: onsetGrid
            objectName: "onsetGrid"
            visible: root.activeTake >= 0 && root.onsets.length > 0
            columns: onsetArea.columns
            columnSpacing: 6
            rowSpacing: 6

            Repeater {
                model: onsetArea.shown

                Rectangle {
                    required property var modelData
                    width: onsetArea.cellWidth - 6
                    height: onsetArea.cellHeight
                    radius: Theme.radius
                    color: Theme.well
                    border { width: 1; color: Theme.wellEdge }

                    Text {
                        anchors.centerIn: parent
                        text: Theme.noteName(modelData.note) + " · "
                             + modelData.offset.toFixed(2) + "s"
                        color: Theme.inkDim
                        font { family: Theme.faceValue
                               pixelSize: Theme.sizeMicro }
                    }
                }
            }
        }

        Text {
            visible: onsetArea.overflow > 0
            anchors { left: parent.left
                      top: onsetGrid.visible ? onsetGrid.bottom : parent.top
                      topMargin: 6 }
            text: "+" + onsetArea.overflow + " more note"
                 + (onsetArea.overflow === 1 ? "" : "s") + " not shown"
            color: Theme.inkFaint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                   italic: true }
        }
    }
}
