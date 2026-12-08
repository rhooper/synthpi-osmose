// ControlSlot.qml — one row of a `PageModel`, rendered as whatever it says.
//
// The delegate, and the ONE place a `widget` string becomes a component. v1
// does this inline in `Main.qml` with three `Component {}` blocks and a
// three-way ternary, repeated once for the macro bay and once for the detail
// bay — so the two rows could and did drift apart in what they passed on.
//
// EVERY FORM IS SET THE SAME PROPERTIES, because they all answer to `Control`.
// That is what makes this a `Loader` with one property block rather than a fork
// per form: v1's `ScaleSelect` took a different signal (`chosen`) and ignored
// `display`, `wash` and `unused`, so the segmented branch had to be written out
// separately at three call sites.

import QtQuick
import Osmose

Loader {
    id: slot

    // Set by the row. `modelData` is not used: a `Repeater` over a
    // `QAbstractListModel` gives the delegate the ROLES as properties, and
    // reading them through `model.` is what makes `dataChanged(row, row,
    // [Value])` repaint this one delegate rather than rebuild it.
    required property var model
    required property int index

    // The row's business, not the slot's: `ControlRow` knows the whole run's
    // width budget and this only knows its own share of it.
    property color wash: Theme.categoryWash(model.category, model.provisional)
    property color labelTint: Theme.inkDim
    property bool staleValues: false
    property bool staleLabel: false

    signal moved(string paramId, int value)

    sourceComponent: model.widget === "segmented" ? segmented
                   : model.widget === "knob" ? dial
                   : model.widget === "toggle" ? toggle
                   : well

    // ── The three forms ──────────────────────────────────────────────────
    // Identical property blocks, deliberately. A difference between them is a
    // control that behaves differently depending on which widget the YAML
    // happened to name, which is the fork this file exists to remove.

    Component {
        id: dial
        KnobDial {
            label: slot.model.label
            lo: slot.model.lo
            hi: slot.model.hi
            value: slot.model.value
            centred: slot.model.centred
            provisional: slot.model.provisional
            unused: slot.model.unused
            display: slot.model.display
            bits: slot.model.bits
            home: slot.model.home
            options: slot.model.options
            category: slot.model.category
            linked: slot.model.linked
            answered: slot.model.answered
            staleValues: slot.staleValues
            staleLabel: slot.staleLabel
            wash: slot.wash
            labelTint: slot.labelTint
            onMoved: (v) => slot.moved(slot.model.paramId, v)
        }
    }

    Component {
        id: well
        ValueWell {
            label: slot.model.label
            lo: slot.model.lo
            hi: slot.model.hi
            value: slot.model.value
            centred: slot.model.centred
            provisional: slot.model.provisional
            unused: slot.model.unused
            display: slot.model.display
            bits: slot.model.bits
            home: slot.model.home
            options: slot.model.options
            category: slot.model.category
            linked: slot.model.linked
            answered: slot.model.answered
            staleValues: slot.staleValues
            staleLabel: slot.staleLabel
            wash: slot.wash
            labelTint: slot.labelTint
            onMoved: (v) => slot.moved(slot.model.paramId, v)
        }
    }

    Component {
        id: segmented
        ScaleSelect {
            label: slot.model.label
            lo: slot.model.lo
            hi: slot.model.hi
            value: slot.model.value
            centred: slot.model.centred
            provisional: slot.model.provisional
            unused: slot.model.unused
            display: slot.model.display
            bits: slot.model.bits
            home: slot.model.home
            options: slot.model.options
            category: slot.model.category
            linked: slot.model.linked
            answered: slot.model.answered
            staleValues: slot.staleValues
            staleLabel: slot.staleLabel
            wash: slot.wash
            labelTint: slot.labelTint
            onMoved: (v) => slot.moved(slot.model.paramId, v)
        }
    }

    Component {
        id: toggle
        ToggleSquare {
            label: slot.model.label
            lo: slot.model.lo
            hi: slot.model.hi
            value: slot.model.value
            centred: slot.model.centred
            provisional: slot.model.provisional
            unused: slot.model.unused
            display: slot.model.display
            bits: slot.model.bits
            home: slot.model.home
            options: slot.model.options
            category: slot.model.category
            linked: slot.model.linked
            answered: slot.model.answered
            staleValues: slot.staleValues
            staleLabel: slot.staleLabel
            wash: slot.wash
            labelTint: slot.labelTint
            onMoved: (v) => slot.moved(slot.model.paramId, v)
        }
    }
}
