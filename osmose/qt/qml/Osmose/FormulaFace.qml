// FormulaFace.qml — one formula, read in full: letter, operator, four axis
// rows with their macro assignments, the blend state. §3.4 of
// docs/superpowers/specs/2026-08-05-modular-matrix-editor-design.md (removed
// 2026-08-11 with the MODULES prototype; git history has it).
//
// EXTRACTED FROM `MatrixModuleBox.qml`, NOT REINVENTED — that file built
// this face first, for a drilled-in module's own port; this is the same
// markup, decoupled from `box`'s selection bookkeeping so the ordinary grid
// (`MatrixPointBand.qml`, via `Matrix.beginFormulaDetail`) can show it too,
// without a second implementation to drift out of step with the first.
//
// THIS FACE ITSELF SENDS NOTHING — every field here is `Matrix.formula`/
// `patch_points.formula_readout()`, the exact block the FORMULA button
// already reads, and there is no control ON THIS COMPONENT that writes.
// Until 2026-08-06 this header went further: "none should ever be added",
// because every formula the panel could reach was one the loaded patch USES.
// Part B of docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md
// REVERSED that deliberately: the standalone FORMULAS view
// (`FormulasView.qml`) can now WRITE the formula this face describes — the
// owner's explicit decision, §1.2 of that design, in-use formulas included,
// warned and never refused.
//
// THE SPLIT IS BY COMPOSITION, NOT A FORK: this stays the read-only BASE —
// the display — and `FormulasView.qml` is the writable variant, embedding
// this same face beside its own field editor, so there is still exactly one
// implementation of what a formula LOOKS like. The grid's own FORMULA
// button (`MatrixPointBand.qml` -> `MatrixEditor.qml`) and the MODULES
// drill-in (`MatrixModuleBox.qml`) embed it bare and remain exactly as
// read-only as they have always been — do not add write controls to either;
// the FORMULAS view is the one writable door. `writable` below only changes
// the FOOTER's wording, because a face captioned "read-only" inside the one
// view that can write would be the comment that lies.
//
// `selector` NAMES WHICH FORMULA THIS FACE IS ABOUT — `ccFormSel` is a
// cursor, so `known`/`reading` must ask whether `Matrix.formula.selector`
// still matches it, the same staleness guard `MatrixPointBand.qml` and
// `MatrixModuleBox.qml` each already make independently. Passed in rather
// than read off `Matrix.selected` directly so this component has no opinion
// about WHERE its caller's selection lives — the grid's `Matrix.selected`
// and a module box's own port selection are different things.
//
// ...AND SINCE 2026-08-06 THE FACE SHOWS WHAT §3.4 ASKED FOR THE FIRST TIME
// IT WAS BUILT — the operator, and W's own drive chain, alongside the X/Y/Z
// macro rows that were the only thing `formula_readout()` decoded before.
// Every new field is READ THE SAME WAY the macro rows already are: named
// through `matrix_names.FORMULA_VALUES`, absent (`""`/`false`) rather than
// invented where the block did not carry the id — see
// `patch_points.formula_readout()`'s own docstring for exactly which ids and
// which are deliberately still undecoded (`docs/EAGANMATRIX_FORMULAS.md`,
// `TODO.md`).
//
// ...AND THE SAME DAY, PART A OF
// docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md RESOLVED THREE
// MORE IDS — `idNegW`, `idShapeW`'s other overload, and `idSWMacr`/
// `idBlMacForm`'s base (MEASURED against real hardware, zero-based). Each
// joins the row it is ABOUT rather than starting a new one: W's own line
// grows the signed height and the shape's own accessory (a tap# or an sg
// shape, depending on context — `patch_points._formula_w_shape_accessory`),
// the blend line grows its own macro name when one applies, and W's macro
// SCALE (`idScaleW`/`idSWMacr` — a mechanism separate from the multiplier
// above it) is a new line of its own, shown only when it is not the default.
// Same discipline throughout: `""` where the block did not carry the id, or
// where the gating id says this one does not apply.
import QtQuick
import Osmose

Column {
    id: face
    objectName: "formulaFace"

    required property int selector
    required property color valueColour
    // Whether the EMBEDDING view can write this formula — the FORMULAS view
    // passes true; the grid and the MODULES drill-in leave the default. It
    // gates ONLY the footer's wording (see the header): the face itself has
    // no sending control in either state.
    property bool writable: false

    readonly property bool known:
        selector > 0 && Matrix.formula.held
        && Matrix.formula.selector === selector
    readonly property bool reading:
        selector > 0 && Matrix.formula.reading
        && Matrix.formula.selector === selector

    spacing: 3

    Text {
        text: face.reading ? "reading…"
            : face.known ? Matrix.formula.name
            : (Matrix.formula.state === "unanswered"
               || Matrix.formula.state === "refused")
              ? Matrix.formula.note : "—"
        color: face.valueColour
        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
               weight: Font.DemiBold }
    }

    // THE OPERATOR — `idFormOp`, named, with the header's own expression
    // beside it (`fAdd  —  W+X+Y+Z`) exactly as spec §3.4 asked. Empty
    // string reads as "the block did not carry id 38", which is never true
    // on real hardware (all 79 ids arrive together) but stays honest for a
    // synthetic or partial capture.
    Text {
        visible: face.known && Matrix.formula.operator !== ""
        text: Matrix.formula.operator
              + (Matrix.formula.operator_expression
                 ? "  —  " + Matrix.formula.operator_expression : "")
        color: Theme.inkDim
        font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro }
    }

    // W'S OWN DRIVE CHAIN — structurally unlike X/Y/Z (§3.4, and the Haken
    // Editor's own formula face): no macro, a shape generator instead.
    // `w_contributes` is `idHeightW != 0` — the doc's own reading of "the
    // analog"'s formula A ("W is nothing... idHeightW is 0, so the term
    // contributes zero") even though `idSgW` names a real shape.
    //
    // ...AND SINCE 2026-08-06, `w_shape_accessory` (a tap# when `idSgW` is
    // `wDelay`, an sg shape otherwise — `idShapeW`, read context-dependent
    // by `patch_points._formula_w_shape_accessory`) sits beside the shape
    // it is an accessory OF, and the SIGNED height (`w_height`, `idNegW`'s
    // own sign applied to `idHeightW`) closes the line — only when the term
    // actually contributes, matching `w_contributes` itself: a height of
    // `0.00` on an idle term is not a fact worth another word.
    Text {
        visible: face.known
        text: "W  " + (Matrix.formula.w_contributes ? "drives" : "idle")
              + (Matrix.formula.w_shape ? "  " + Matrix.formula.w_shape : "")
              + (Matrix.formula.w_shape_accessory
                 ? "  " + Matrix.formula.w_shape_accessory : "")
              + (Matrix.formula.w_multiplier
                 ? "  x " + Matrix.formula.w_multiplier : "")
              + (Matrix.formula.w_contributes
                 ? "  height " + Matrix.formula.w_height : "")
        color: Theme.inkDim
        font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro }
    }

    // W'S OWN MACRO SCALE — `idScaleW`/`idSWMacr`, a mechanism separate
    // from the multiplier above (a finger count, a voice number or a macro
    // can ALSO scale W). Shown only when it is not the default (`wNone`),
    // the same "nothing to say" gate `blend`'s own row below uses.
    Text {
        visible: face.known && Matrix.formula.w_scale !== ""
                 && Matrix.formula.w_scale !== "wNone"
        text: "W scale  " + Matrix.formula.w_scale
              + (Matrix.formula.w_scale_macro
                 ? "  " + Matrix.formula.w_scale_macro : "")
        color: Theme.inkDim
        font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro }
    }

    Repeater {
        model: face.known ? Matrix.formula.axes : []

        Text {
            required property var modelData
            text: modelData.axis + "  "
                  + (modelData.macro > 0 ? modelData.label : "no macro")
                  + (modelData.multiplier ? "  x " + modelData.multiplier : "")
            color: Theme.inkDim
            font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro }
        }
    }

    // THE BLEND — `idBlend`, named, with its OWN macro since 2026-08-06
    // when `idBlend` is `psMacro` (`idBlMacForm`, zero-based like
    // `idSWMacr` above — MEASURED, see `dump.FORMULA_CONFIG_IDS`'s own
    // comment). `idBlMacForm`'s OTHER meaning — a formula reference, when
    // `idBlend` is `psForm` — is still not resolved, so this stays one
    // word in that case.
    Text {
        visible: face.known && Matrix.formula.blend !== ""
        text: "blend  " + Matrix.formula.blend
              + (Matrix.formula.blend_macro
                 ? "  " + Matrix.formula.blend_macro : "")
        color: Theme.inkDim
        font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro }
    }

    Text {
        visible: face.known
        text: (face.writable ? "" : "read-only — ")
              + Matrix.formula.driven + " of 3 axes driven"
        color: Theme.inkFaint
        font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro }
    }
}
