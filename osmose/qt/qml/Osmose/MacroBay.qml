// MacroBay.qml — the row that never leaves.
//
// Six knobs, on screen whatever page you are on, because they are what you
// reach for while playing. Everything else about the surface swaps; this does
// not, which is why the macro rule — its left edge — is the vertical the preset
// panel ends at and the tab strip begins at.
//
// It is a `ControlRow` with three things said about it, and no drawing of its
// own. In v1 it is a second `Repeater` with its own copy of the delegate, and
// the two copies had already drifted.

import QtQuick
import Osmose

ControlRow {
    id: root

    // The parameter map's persistent page. Named through `Params` rather than
    // as `"macros"`, because the YAML is the source of truth for what pages
    // exist and a page renamed there must not leave this drawing nothing.
    pageId: Params.macroPage
    model: Params.pageModel(Params.macroPage)

    height: Theme.macroHeight

    // ANCHORED RIGHT, never left: the preset panel leads, and it takes whatever
    // this row does not. A `Row` anchored on both sides would span the window
    // whatever its children do, which is why `ControlRow` sizes itself.
    anchors.right: parent.right

    // `inkDim`, not the page's hue. Inherited from v1 rather than chosen — see
    // `ControlRow.knobLabelTint`. The detail row tints its captions with the
    // page colour and this one does not, and reconciling the two is a design
    // decision rather than a port.
    knobLabelTint: Theme.inkDim

    // THE MACROS ARE THE CONTROLS MOST WORTH NOT LYING ABOUT, because they are
    // the ones on screen whatever page you are on: a stale reading here is one
    // you can see from any page for the ~1.4 s a dump takes.
    //
    // B2 built this chain the whole way down — `ControlRow` takes both, hands
    // them to `ControlSlot`, which hands them to all three controls — and left
    // the TOP of it unbound, because `Stale` did not exist yet. So every
    // control on the surface was drawing `staleValues: false` unconditionally,
    // and the per-facet render diff is what found it.
    staleValues: Stale.values

    // AND THE LABELS, WHICH ARE BOUND HERE AND NOWHERE ELSE. `s_ConText` names
    // the six macros and nothing else — `labels_from_dump` produces `macro_N`
    // keys only — so the detail row's captions are the parameter map's own and
    // are never a preset's to change. Binding this there would hide words no
    // dump can contradict.
    //
    // It is also the answer to §10.2's open question, which asked whether the
    // `labels` facet should be wired or DELETED on the grounds that it is never
    // true on its own: the seed notes `name`, `labels` and `info` together, and
    // `facets_for` clears LABELS and INFO together off one `told_text and
    // config`, so it genuinely never moves alone. But it is the only facet that
    // speaks for THIS ROW. On a recall of an unscanned slot the seed publishes
    // no labels at all, so the bay goes on showing the PREVIOUS preset's six
    // macro names for the ~1.4 s until the config lands — and `name` and `info`
    // hide the preset panel, which is a different part of the screen. Deleting
    // the facet would leave that unmarked.
    staleLabel: Stale.labels
}
