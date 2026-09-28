// PatchRibbon.qml — the loaded patch, worn as a rank insignia.
//
// Sixty-one stripes, one per matrix column, 1px wide and 8 tall at native
// scale. Star Wars officer plaque by way of a service ribbon bar: the whole
// point is that the same patch always draws the same picture, so a preset
// becomes recognisable before you have read its name.
//
// `px` is an INTEGER scale and must stay one. At 1px a stripe is a single
// device pixel; at any fractional scale Qt lays the rectangles on half-pixel
// boundaries and the renderer blends each one across two columns, which turns a
// crisp barcode into grey. Hence `Math.round` on the way in and
// `antialiasing: false` on every stripe.
//
// Scaling it UP is no better, for a different reason: at 5px three adjacent lit
// columns draw as one 15px block and the badge reads as regions rather than as
// something countable, which is the whole reason to draw it.
//
// The model is `CurrentPreset.ribbon`, which is `core/ribbon.py` — see there for
// why it is one stripe per COLUMN rather than one per connection.

import QtQuick
import Osmose

Item {
    id: root

    // Stripes as `CurrentPreset.ribbon` delivers them: {column, section, lit,
    // sources, muted}. Always sixty-one, even before a dump has arrived.
    property var stripes: []
    // How many device pixels one stripe gets. Integer, always.
    property int px: 1

    // HEIGHT IS ITS OWN PROPERTY, not `8 * px`, and that is the whole reason
    // this changed. The two dimensions do different jobs: the WIDTH is how
    // countable the stripes are, and the HEIGHT is only how easy the band is to
    // see at arm's length. Tying them meant widening the badge to 2px doubled
    // it to 16 tall as well, which the preset panel cannot pay for — the column
    // has four spare pixels in 190 — it had six before the badge took two.
    property int barHeight: 8

    readonly property int stripeCount: stripes ? stripes.length : 0

    implicitWidth: stripeCount * px
    implicitHeight: barHeight
    width: implicitWidth
    height: implicitHeight

    // Section -> the surface's own category hues, so the badge is coloured out
    // of the same table as every control rather than out of a palette invented
    // for it. The bands then change colour where the INSTRUMENT changes, which
    // is what makes the shape readable.
    function sectionCategory(section) {
        switch (section) {
        case "master":  return "level"
        case "effects": return "mix"
        case "filter":  return "filter"
        case "bank":    return "tone"
        case "shape":   return "time"
        }
        return ""                       // "separator" — never lit
    }

    Repeater {
        model: root.stripes

        Rectangle {
            // On the DELEGATE ROOT: object-scope lookup reaches the enclosing
            // component root, not up the parent chain.
            required property int index
            required property var modelData

            readonly property string category: root.sectionCategory(modelData.section)
            readonly property color hue: category
                ? Theme.categoryColour(category, false, false)
                : Theme.ink

            x: index * root.px
            y: 0
            width: root.px
            height: root.height

            // Three states, because a muted connection is neither of the other
            // two: it is really there — the editor shows it, clearing the mute
            // brings it back — and it makes no sound. Drawing it as empty would
            // lose it; drawing it as lit would draw two different sounds the
            // same.
            color: modelData.lit ? hue
                 : modelData.muted > 0 ? Theme.fade(hue, 0.30)
                 : Theme.fade(Theme.ink, 0.22)

            // A 1px rectangle that antialiases is a 2px grey one.
            radius: 0
            antialiasing: false
        }
    }
}
