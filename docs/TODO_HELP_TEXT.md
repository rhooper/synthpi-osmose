# TODO: help text drafted for a future addition

Draft copy, written when the reasoning was fresh, held here until there is
an actual HELP view to put it in. Not wired to anything; not referenced by
code. When a FORMULAS help view is built, adapt from here rather than
re-deriving from scratch.

---

## FORMULAS — how SHAPE, AXES and MACROS relate

Asked by the owner 2026-08-09, of `FormulasView.qml`.

They're three different *groupings* of the same underlying 16-field set
(`Matrix.formulaFields`), not three separate categories of data — the
file's own header comment already says as much ("a REGROUPING... never a
second data source").

- **SHAPE** — the formula's own identity: `operator, w_shape,
  w_shape_accessory, w_negative, w_multiplier, w_height, w_scale, blend`.
  "What is this formula built of" — the operator combining W+X+Y+Z into
  BLEND, and W's own drive chain.
- **AXES** — each of X/Y/Z's own structural role: `x_macro, x_multiplier,
  y_macro, y_multiplier, z_macro, z_multiplier`. Per-axis pairs, "what
  does this axis do."
- **MACROS** — `x_macro, y_macro, z_macro, w_scale_macro, blend_macro`.
  The first three are the *exact same* fields AXES shows, not a copy —
  a second reading of the same data. The last two are sub-fields that
  live *inside* SHAPE's own `w_scale`/`blend` rows (only exist when
  `w_scale` is `wMacro`/`wMacro127` or `blend` is `psMacro` — SHAPE gates
  whether MACROS even has those two rows).

So SHAPE/AXES describe the formula **by structure** (what role each piece
plays); MACROS describes the exact same wiring **by relationship** —
"what macros touch this formula at all," gathered into one list
regardless of whether a macro lives under an axis (AXES) or under W's
scale/blend (SHAPE). The structure bar above the tabs (four dots into
BLEND) draws the same relationship spatially, which is why it persists
across all three pages rather than belonging to just one.

Source: `osmose/qt/qml/Osmose/FormulasView.qml` (`pageKeys`,
`macroDestinations`, the file's own header comment on "WHICH FIELD GOES
ON WHICH PAGE"), `osmose/core/patch_points.py` (`formula_fields()`'s own
gating of `w_scale_macro`/`blend_macro`).
