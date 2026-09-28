################################################################################
# stale.py — which facets of the panel are known to be out of date.
#
# ─── WHAT THE SEED CANNOT ANSWER MUST NOT BE LEFT ON SCREEN ─────────────────
#
# A recall replaces everything at once and the device takes ~1.4 s to say what
# with. The seed answers most of it from the database at the moment of the tap,
# but an unscanned slot supplies nothing and a preset never played has no values
# and no patch to predict — so what is showing belongs to the preset just LEFT.
# That is the state this object exists to describe, and the panel hides each
# facet independently: on a control, what it IS stays and what it HOLDS goes, so
# a row of them can still be told apart.
#
# ─── FIVE PROPERTIES WHERE v1 HAS ONE DICT, AND THE COST OF THAT ────────────
#
# v1 carries the facets as one `QVariant` map behind one signal, which made
# atomicity FREE: every facet moves in a single assignment, so no binding can
# ever observe three of five updated. Splitting them into typed properties buys
# five independent notifications — the badge does not repaint because the macro
# labels changed — and gives that guarantee up unless the setter is written for
# it. So `set_facets` writes every backing field FIRST and only then emits, and
# `test_every_field_is_written_before_anything_is_emitted` reads all five from
# inside the first notification.
#
# The alternative is leaning on "Qt paints no frame until the JS call stack
# unwinds", which makes correctness a fact about the renderer rather than about
# this file.
#
# ─── ONE EMISSION PER RECALL, AND WHY IT IS NOT TWO ─────────────────────────
#
# The engine marks staleness in ONE `Stale` event AFTER the seed, from a set of
# what the seed managed to supply. Marking everything stale first and letting
# the seed unmark as it goes would emit twice — and a CACHED recall, the case
# with no window of wrongness at all, would blink its knobs out and back.
#
# ─── A FACET IS ONLY REAL IF SOMETHING DRAWS IT ─────────────────────────────
#
# Nothing in this file can check that, and it is the failure this whole design
# is trying to remove: `labels` was computed, stored, notified on and rendered
# by nothing at all for four milestones, and nothing failed. `KeyError` on an
# unknown facet is the half that IS checkable here; the other half is
# `tests/test_stale_render.py`, which sets each facet alone and asserts the
# rendered image moves.
################################################################################

from PySide6.QtCore import Property, QObject, Signal

from ...core.events import STALE_FACETS


class Stale(QObject):
    """What the panel must hide because it does not know it yet.

    Registered as `Stale` under `import Osmose`. Wired by `wiring.py` from the
    core's `Stale` event and from `EngineSnapshot.stale`.

    Nothing is stale to begin with, deliberately: a surface built before any
    recall shows the parameter map's own defaults, which are not *wrong* — they
    are simply not a preset — and hiding them would come up blank on a panel
    nobody had touched.
    """

    nameChanged = Signal()
    labelsChanged = Signal()
    infoChanged = Signal()
    valuesChanged = Signal()
    ribbonChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._facets = {facet: False for facet in STALE_FACETS}

    # ── The five, each with its named renderer ───────────────────────────
    #
    # The renderer is named in the comment on purpose. A facet whose comment
    # cannot name one is a facet that does nothing, which is the state `labels`
    # was in for its whole existence.

    @Property(bool, notify=nameChanged)
    def name(self) -> bool:
        """Renderer: the preset panel's NAME opacity.

        Invisible rather than blanked — the type shrinks to fit, so an empty
        string would re-lay-out the block and the name would arrive at a
        different size than it left.
        """
        return self._facets["name"]

    @Property(bool, notify=labelsChanged)
    def labels(self) -> bool:
        """Renderer: the macro bay's LABEL opacity."""
        return self._facets["labels"]

    @Property(bool, notify=infoChanged)
    def info(self) -> bool:
        """Renderer: the credit line and the tag row, together.

        Together because both describe the preset, and a row of the PREVIOUS
        one's tags is the most confidently wrong thing this panel could show —
        they are what somebody reads to decide what the sound is.
        """
        return self._facets["info"]

    @Property(bool, notify=valuesChanged)
    def values(self) -> bool:
        """Renderer: each control's value assembly — arc, pointer, reading.

        Never the well and never the label: what a control IS stays so the row
        can still be told apart, and only what it HOLDS goes.
        """
        return self._facets["values"]

    @Property(bool, notify=ribbonChanged)
    def ribbon(self) -> bool:
        """Renderer: the patch badge — INVISIBLE, NOT ABSENT.

        The column is budgeted to the pixel and does not scroll, so a badge that
        stopped taking its 8px would slide the name and the credit up for the
        second and a half it is missing — a bigger lie than the one being fixed.
        """
        return self._facets["ribbon"]

    # ── The one setter ───────────────────────────────────────────────────

    def set_facets(self, facets: dict[str, bool]) -> None:
        """Apply a partial statement about staleness. Fields first, then emit.

        PARTIAL, and never a denial of the rest: `{"values": True}` says nothing
        whatever about the ribbon, so anything left out is left alone. That is
        what lets the engine send one event per recall carrying only what the
        seed could not answer for.

        An unknown facet raises rather than being ignored. A typo is otherwise a
        panel that never hides anything, with nothing anywhere reporting it.
        """
        unknown = set(facets) - set(self._facets)
        if unknown:
            raise KeyError(f"no such stale facet: {sorted(unknown)}")

        moved = [facet for facet, value in facets.items()
                 if bool(value) != self._facets[facet]]
        if not moved:
            return
        # EVERY FIELD, THEN EVERY SIGNAL. See the header — this order is the
        # whole of what replaces v1's single-assignment atomicity.
        for facet in moved:
            self._facets[facet] = bool(facets[facet])
        for facet in moved:
            getattr(self, f"{facet}Changed").emit()
