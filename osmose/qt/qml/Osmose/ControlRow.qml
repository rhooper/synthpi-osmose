// ControlRow.qml — a run of controls over one `PageModel`.
//
// Both bays are this: the always-visible macro row and the page's detail row.
// v1 writes them out twice, with the same three-way component ternary in each,
// and the two drifted — the detail bay filters `unused` and the macro bay does
// not, the detail bay tints its knob labels with the page's own hue and the
// macro bay leaves them `inkDim`.
//
// ─── THE FX TINT IS COMPUTED ONCE, HERE ──────────────────────────────────────
//
// v1 evaluates `Qt.tint(Theme.well, Theme.fade(bridge.algorithmTint, 0.21))`
// inside each of its three delegate components, so it is recomputed per control
// per repaint — three times over in the same file, eight times over on the FX
// page. It is one colour for the whole row and it is bound once.
//
// ─── AND THE MODEL FILTERS, SO THIS DOES NOT ─────────────────────────────────
//
// `PageModel` leaves `unused` controls out of its rows entirely — an algorithm
// the device has fewer dials for shortens the row rather than leaving holes in
// it, because a row of live controls should not contain furniture. So there is
// no filter here and no `blank` component: the delegate count IS the control
// count, which is what lets the width below be arithmetic.

import QtQuick
import Osmose

Row {
    id: root

    // A STABLE object from `Params.pageModel(id)`, so this binding is evaluated
    // once and every later change arrives as `dataChanged` on the rows that
    // moved — not as a rebuild of every delegate on the page.
    property var model: null
    property string pageId: ""

    // The FX page takes on the colour of whatever algorithm is loaded, so it
    // has an identity you recognise before reading a word of it. Every other
    // page wears its own fixed hue.
    readonly property bool tinted: pageId === "fx"
    readonly property color pageWash:
        tinted ? Qt.tint(Theme.well, Theme.fade(Params.algorithmTint, 0.21))
               : Theme.pageWash(pageId)

    // What a KNOB's caption is drawn in. A property rather than a binding
    // because the two bays genuinely differ and v1's difference is INHERITED
    // rather than chosen: the detail row tints captions with the page's hue,
    // the macro bay leaves them `inkDim`. Reconciling them is a design change
    // and would move pixels the B2 gate is comparing, so it is a `MacroBay`
    // override here and a question for the design pass.
    property color knobLabelTint:
        tinted ? Theme.asColour(Params.algorithmTint) : Theme.pageColour(pageId)

    property bool staleValues: false
    property bool staleLabel: false

    spacing: Theme.gap

    // A slider takes ONE slot; a discrete control takes two, because its
    // options are names rather than numbers and a name needs the room.
    function widthFor(widget) {
        return widget === "segmented" ? Theme.slotWidth * 2 + Theme.gap
                                      : Theme.slotWidth
    }

    // An explicit width, NEVER anchors on both sides: a `Row` anchored left and
    // right spans the window whatever its children do, and a child that read
    // `parent.width` to size itself would be a binding loop.
    //
    // From the MODEL's own `slotCount`, not from `children.length` — a
    // `Repeater` is itself a child of its parent, so that count is one too many.
    // Dividing a row by it once made every scan option a quarter of the width
    // instead of a third.
    width: model
           ? model.slotCount * Theme.slotWidth
             + Theme.gap * Math.max(0, model.slotCount - 1)
           : 0

    Repeater {
        model: root.model

        // `required property` on the DELEGATE ROOT, which is what `ControlSlot`
        // already declares. Object-scope lookup reaches the enclosing COMPONENT
        // ROOT and not up the parent chain, so an alias anywhere else resolves
        // to nothing — silently, every time.
        ControlSlot {
            width: root.widthFor(model.widget)
            height: root.height
            wash: (root.tinted || model.widget === "knob")
                  ? root.pageWash
                  : Theme.categoryWash(model.category, model.provisional)
            labelTint: model.widget === "knob" ? root.knobLabelTint
                       : root.tinted ? Theme.asColour(Params.algorithmTint)
                       : Theme.inkDim
            staleValues: root.staleValues
            staleLabel: root.staleLabel
            onMoved: (paramId, value) => Params.setValue(paramId, value)
        }
    }
}
