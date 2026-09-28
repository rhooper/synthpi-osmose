// TabStrip.qml — page selection, sized for a finger rather than a cursor.
//
// THESE ARE BUTTONS NOW, and that is a reversal worth stating. They used to be
// bare words with a coral rule under the active one, on the argument that a
// filled tab pulls the eye away from the controls — which are what you are
// actually looking at. That argument is real, and it lost to a simpler one: a
// control nobody recognises as a control is worse than a loud one. Seven words
// in a row along the top of a panel read as a heading, not as seven things you
// can press.
//
// The compromise keeps most of what the old reasoning wanted. The fill is a
// WASH at the page's own strength rather than a bright pill, so the active tab
// stays quiet; the strong signal is the 2px border, which is a thin thing at
// the edge of a shape rather than a block of colour in the middle of one.
//
// AND EVERY TAB WEARS ITS OWN PAGE'S HUE. Every page owns one
// (`Theme.pageHue`) and the wash on its controls comes from it, so the tab that
// SELECTS the page wearing a fixed coral was the one place that system stopped
// short. First only the active tab was corrected, which fixed half of it: eight
// of the nine were still the same grey, so the colour was telling you which
// page you were already on rather than where each one goes. The strip now reads
// as the map it always was.
//
// The whole run had EIGHT PIXELS of slack in 1280 — measured, the tabs ended at
// 1272 — so the gaps between the buttons are paid for out of the horizontal
// padding rather than added to the total. The test that asserted the 1272 went
// with v1's suite at B7 and has NOT been rewritten; what survives is
// test_controls.py's "the macro bay ends where the tab strip begins", which
// pins the strip's left edge and says nothing about its right one. So a tenth
// page is the change to be careful with.

import QtQuick
import Osmose

Row {
    id: root

    property var tabs: []              // [{ id, label }]
    property string current: ""

    // The one tab whose caption is drawn at FULL WHITE, lit or not.
    //
    // Every other tab picks a set of parameters for the sound you already have;
    // this one picks the SOUND. It sits at the head of the strip to say so, and
    // position alone was doing all the work — at Theme.inkDim it was the same
    // weight as eight destinations that do something much smaller. White is a
    // step past Theme.ink (#EEE6E0), which the rest of the surface uses for
    // information, so it reads as brighter than "lit" rather than as merely lit.
    property string emphasised: ""

    // Total width to FILL, or 0 to size to the captions. Justifying is a
    // property of the strip rather than of the tabs because it is one division
    // — the leftover is shared once, not negotiated per button.
    //
    // Written as an explicit number rather than by anchoring the Row on both
    // sides: a Row's `width` is normally implicit from its children, so a tab
    // that read `parent.width` to size itself would be a binding loop. This is
    // an INPUT, and nothing downstream of the division feeds back into it.
    property real justifyWidth: 0

    readonly property real cellWidth:
        justifyWidth > 0 && tabs.length > 0
        ? (justifyWidth - spacing * (tabs.length - 1)) / tabs.length
        : 0

    signal selected(string pageId)

    // Discrete buttons rather than a segmented run: abutting shapes share an
    // edge and read as ONE control divided up, and these are eight separate
    // destinations (nine before the 2026-08-06 Voice/Playing merge) rather
    // than eight settings of one thing.
    spacing: 8

    width: justifyWidth > 0 ? justifyWidth : implicitWidth

    Repeater {
        model: root.tabs

        Rectangle {
            id: tab
            required property var modelData
            readonly property bool active: modelData.id === root.current
            readonly property color hue: Theme.pageColour(modelData.id)

            // An equal share when the strip is filling a span, and otherwise
            // 24 of padding — down from 34, and `tabMinWidth` came down with
            // it, which is where the spacing above is paid for.
            //
            // `Theme.tabMinWidth` IS DELIBERATELY UNENFORCED ON THIS PATH, as
            // of MATRIX's 2026-08-06 promotion to a 9th tab
            // (docs/superpowers/specs/archive/2026-08-06-global-nav-design.md §3.1,
            // §4 item 1). `Header.qml`'s one production caller always hands
            // this strip a positive `justifyWidth`, so `cellWidth` is always
            // `> 0` here and the `Math.max(Theme.tabMinWidth, …)` branch
            // below is reachable ONLY from a test that constructs a
            // `TabStrip` with `justifyWidth: 0` — never in the app itself. At
            // 9 tabs the justified `cellWidth` is ~87.2px, fractionally under
            // the 88px constant, and the considered choice was to accept
            // that rather than add overflow/scroll behaviour to a component
            // whose whole design is "fits, or the last tab silently leaves
            // the panel" (this file's own header comment): 87px clears the
            // real 28px finger minimum more than three times over, where
            // `tabMinWidth` reads as a design nicety from when tabs sized to
            // their captions rather than a hard usability floor.
            // `test_the_tabs_fit_the_strip_they_are_given` pins this against
            // that real floor, not against the nominal one.
            width: root.cellWidth > 0
                   ? root.cellWidth
                   : Math.max(Theme.tabMinWidth, caption.implicitWidth + 24)
            // Inset in the header rather than filling it — a button has to look
            // like it has an edge somewhere. verticalCenter is the one anchor a
            // Row permits: it manages x and leaves y alone.
            height: root.height - 12
            anchors.verticalCenter: parent.verticalCenter
            radius: Theme.radius

            // Named rather than written inline, because a QML `border` group
            // crosses to Python as a QQuickPen and cannot be read at all — so
            // a test asserting the active tab wears its page's hue would have
            // nothing to look at. These two ARE what the border draws.
            readonly property int edgeWidth: active ? 2 : 1
            readonly property color edgeColour:
                Theme.pressed(active ? hue : Theme.wellEdge, tap.pressed)

            // Theme.pressed wraps the WHOLE expression rather than sitting in
            // one branch of it. Written the other way the ternary short-circuits
            // on `active`, so pressing the tab you are already on changed
            // nothing at all — and a tap that lands has to look different from
            // one that missed even when it does nothing.
            //
            // EVERY tab wears its page's hue now, not only the active one —
            // see the file header for why.
            //
            // 0.17, well above the 0.08 the pages' own controls use, and the
            // difference is not an inconsistency. `pageWash` is held down
            // because a knob cap is translucent ink drawn OVER its well, so
            // every point of wash tints the cap too — see Theme.pageWash. There
            // is no cap on a tab. Measured at 0.08 the whole strip sampled
            // within nine RGB units of neutral: the tint was real, arithmetic
            // could see it and an eye at arm's length could not.
            color: Theme.pressed(Theme.washed(hue, active ? 0.34 : 0.17),
                                 tap.pressed)
            border { width: tab.edgeWidth; color: tab.edgeColour }
            Behavior on color { ColorAnimation { duration: Theme.easeTouch } }

            Text {
                id: caption
                anchors.centerIn: parent
                text: tab.modelData.label.toUpperCase()
                readonly property bool emphasised:
                    tab.modelData.id === root.emphasised
                color: emphasised ? Theme.inkBright
                                  : tab.active ? Theme.ink : Theme.inkDim
                font {
                    family: Theme.faceLabel
                    pixelSize: Theme.sizeTab
                    letterSpacing: 1.2
                    weight: tab.active || emphasised ? Font.DemiBold : Font.Normal
                }
                Behavior on color { ColorAnimation { duration: Theme.easeTouch } }
            }

            TapHandler {
                id: tap
                onTapped: root.selected(tab.modelData.id)
            }
        }
    }
}
