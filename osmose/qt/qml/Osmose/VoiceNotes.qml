// VoiceNotes.qml — the note being played, said in words.
//
// The third drawing of the same fact, and the first one that spells it. The
// LANE (arp page) draws every voice as a bar on a ruler; the UNDERLAY draws
// each as a column of light behind whatever page is up; this names them —
// `F#3`, over the column, while the key is down.
//
// It exists because the other two answer "where" and never "which". The lane's
// ruler is labelled at every C and nowhere else, which is a position you read
// by counting; the underlay is deliberately not a readout at all. Neither can
// be asked, at a glance, what note that was.
//
// ─── WHERE IT SITS, WHICH IS THE OWNER'S OWN INSTRUCTION ────────────────────
//
// "aligned just above the bottom of the macro cells — in the grey area (that
// is the alignment to use, not a constraint on where on the x axis to draw)."
//
// So the VERTICAL is borrowed from something else on the panel — the macro
// bay's own bottom edge — and the HORIZONTAL is this drawing's own business.
// `AppShell.qml` anchors this item's bottom to `macroBay.bottom` rather than
// arithmetic on `Theme.headerHeight + Theme.macroHeight`, so the band follows
// the bay if either metric ever moves; the anchor holds even on the pages
// where the bay is invisible, because an invisible Item still has geometry.
//
// The strip it lands in is the empty grey below a macro knob's own tick mark
// — measured 214..242 against the 190px bay, ~27px of nothing — which is why
// a line of `Theme.sizeLabel` type fits there without touching anything the
// bay itself draws. A label whose x puts it left of the bay sits on the
// preset panel's own lower chassis instead, which is equally empty.
//
// THE MARGIN IS 3px, NOT THE 6 IT SHIPPED WITH: the owner looked at it on the
// panel and asked for the text 3px lower. Nothing derived it in the first
// place — 6 was one line of type comfortably clear of a 27px strip — so this
// is the measurement replacing the estimate, and it lives in `AppShell.qml`
// beside the anchor rather than here, because it is part of the alignment and
// not part of the drawing.
//
// ─── ABOVE THE TILES, WHICH IS WHAT SEPARATES IT FROM THE UNDERLAY ──────────
//
// `VoiceUnderlay` is the shell's FIRST child so every tile paints over it —
// glass, 45% — and that is right for light and wrong for words: a note name
// at 45% on a near-black tile is not a readout, it is a smudge. So this is
// mounted AFTER the bays in `AppShell.qml` and paints over them. It is still
// under the browser, SYSTEM, the modals, the dim and the screensaver, all of
// which take the whole panel and have their own reasons to cover it.
//
// ─── WHICH NOTE, AND WHY IT IS NOT THE ONE THE COLUMN IS STANDING ON ────────
//
// The TEXT is `note` — the key that was struck — and the X is `pitch`, the
// continuous pitch the other two drawings use. That is deliberate and it is
// the one place this drawing may look inconsistent with itself: on an Osmose
// every held key bends continuously, so a label bound to `pitch` would change
// its letter under a finger that never left the key. The key is the fact a
// name can state; the bend is the fact a position can. So the word stays put
// and the word's POSITION travels, which is also what makes the label read as
// belonging to the column under it.
//
// ─── WHAT IT COSTS ──────────────────────────────────────────────────────────
//
// Idle is free, on the underlay's own terms: `Voices.count === 0` empties the
// Repeater outright rather than hiding delegates, because an invisible
// delegate still re-binds on `dataChanged` at up to sixty a second. While
// playing it is ≤12 `Text` items; `text` is bound to a role that cannot move
// without the row's identity changing (`note` IS the identity, with
// `channel`), so no glyph is ever re-shaped by a bend — only `x` and `color`
// re-evaluate on the tick, and `color` only because it answers the shared
// voice rule, which is worth one material change per voice per tick.
//
// Browsing gates it off for the underlay's reason: the browser's wash covers
// the whole panel, and covered is not free.

import QtQuick
import Osmose

Item {
    id: root

    // The axis, from the SAME home the lane and the underlay bind — C0 (12)
    // .. C8 (108). A local copy is how three drawings of one fact would come
    // to disagree about where that fact is.
    readonly property real pitchLo: Voices.pitchLo
    readonly property real pitchHi: Voices.pitchHi

    // One line of type with room for its descender. Fixed rather than derived
    // from the label that happens to be longest, so the band does not move
    // when a `C4` is joined by an `A#3`. The stagger line (below) hangs
    // UNDER this item, outside its height, on purpose.
    readonly property real linePitch: Theme.sizeNote + 1
    height: Theme.sizeNote + 6

    // Arrival and departure on the underlay's own 180 ms, for the obvious
    // reason: the two drawings are one event and a name that snapped in while
    // its light faded up would read as two. `Theme.easeExternal` is what
    // `freeze_animations` zeroes, so the frozen-surface walk still holds.
    opacity: Voices.count > 0 ? 1 : 0
    // ...and not under a SCREENSAVER, which covers the panel the same way.
    visible: opacity > 0 && !ViewState.browsing && Device.idleState !== "saver"
    Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }

    function pitchX(pitch) {
        const t = (pitch - pitchLo) / (pitchHi - pitchLo)
        return Math.max(0, Math.min(1, t)) * width
    }

    Repeater {
        // `visible` reads EFFECTIVE visibility, so this empties while
        // browsing as well as while nothing sounds.
        model: root.visible ? Voices : null

        Text {
            objectName: "voiceNote"
            required property var model

            // THE SHARP IS RAISED AND SMALLER — see `Theme.noteMarkup`,
            // which is handed this item's own size so the ratio follows it.
            // RichText rather than StyledText because StyledText silently
            // drops the tag; measured at no cost, in that function's header.
            // The strings are letters, `#` and digits, so nothing in them
            // can be mistaken for markup this did not put there.
            text: Theme.noteMarkup(model.note, Theme.sizeNote)
            textFormat: Text.RichText

            // THE SHARED RULE, not a colour of this drawing's own: the
            // octave hue warmed toward orange by pressure, exactly as the
            // bar and the column wear it, so the word and the light under
            // it are visibly the same voice. Every entry in that table is
            // a light hue on a near-black panel, so the reading survives
            // the whole pressure range — which is the one thing a colour
            // rule borrowed for TEXT has to be checked for.
            color: Theme.voiceColour(model.octave, model.pressure)

            // `faceLabel`, THE CONDENSED FACE — not `faceValue`, which is the
            // MONO one this started on. Two reasons, and they agree. The
            // owner asked for a narrower font, and condensed-versus-mono is
            // the whole width choice this design system offers (see
            // `qt/config.py`: one list resolves to IBM Plex Sans Condensed,
            // the other to IBM Plex Mono). And mono is the wrong voice for
            // this anyway — that list exists because "mono numerals read as
            // measurement rather than styling", and a note NAME is not a
            // measurement. The lane's own `C1`..`C7` axis ticks are the one
            // place a note name is a RULER, which is why they keep the mono
            // face and this does not.
            //
            // It buys room in the only place this drawing is short of it: a
            // chromatic cluster overlaps, and condensed glyphs at the same
            // pixel size overlap less. SIZE is unchanged — narrower was the
            // ask, not smaller.
            font { family: Theme.faceNarrow; pixelSize: Theme.sizeNote }

            // Centred over the column, and CLAMPED ON TO THE PANEL — the
            // axis itself already clamps an out-of-range pitch to an end,
            // and a label centred on an end would hang half off the edge.
            //
            // STAGGERED, since the axis became C0..C8 (2026-11-30): a
            // semitone is ~13.3px there and a name ~20px, so neighbours
            // collide on every chromatic step. `model.tier` (Voices'
            // `_tiers`) DROPS the colliding name one line, below the bay's
            // bottom edge — the owner's choice: a raised line sat over each
            // macro knob's tick dash. The x never moves, so a name still
            // stands over its own column. Three
            // names inside two semitones still overlap on the baseline —
            // two lines cannot separate them, and moving one sideways
            // would put it over a note it is not.
            x: Math.max(0, Math.min(root.width - width,
                                    root.pitchX(model.pitch) - width / 2))
            anchors.bottom: parent.bottom
            anchors.bottomMargin: -model.tier * root.linePitch
        }
    }

    // THE PRESET'S TRANSPOSITION, at the end of the line, while notes sound
    // and only when it has one. The names above are the KEYS pressed; this
    // says the sound is elsewhere (`-1 OCT`). It rides this item's own fade,
    // so it comes and goes with them — the owner's reason for keeping it
    // beside `PresetPanel`'s always-on badge.
    Text {
        objectName: "voiceTranspose"
        text: CurrentPreset.transposeLabel
        visible: text !== ""
        anchors { right: parent.right; rightMargin: Theme.gap
                  bottom: parent.bottom }
        color: Theme.inkDim
        font { family: Theme.faceNarrow; pixelSize: Theme.sizeNote }
    }
}
