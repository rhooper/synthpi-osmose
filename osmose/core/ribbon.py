################################################################################
# ribbon.py — the patch badge.
#
# A preset's EaganMatrix patch, reduced to one stripe per matrix column: 1px
# wide, 8px tall, drawn as a rank insignia rather than a meter.
#
# ONE PER COLUMN, NOT ONE PER CONNECTION. The badge is always sixty-one stripes
# whatever the patch does, so the same synthesis structure always draws the same
# picture and two presets can be told apart at a glance. A badge whose length
# varied with the patch would only ever say "this one is complicated".
#
# Pure and Qt-free, like matrix_view beside it — it turns one dict into another
# and knows nothing about how it is drawn.
################################################################################

from dataclasses import dataclass

from ..wire.dump import Cell
from ..wire.haken import CellValue

# The matrix is 17 rows x 61 columns; ccCol runs 0..60. See HakenMidi.h's ccCol
# block, and docs/OSMOSE_MIDI_PROTOCOL.md.
COLUMNS = 61

# What a stripe is tinted by. Five real sections and a separator — the matrix's
# own divisions, not ones invented here, so the badge's bands line up with how
# the instrument is actually laid out.
SECTIONS = ("master", "effects", "filter", "bank", "shape", "separator")

# Column -> section, read off the ccCol block. The master's own inputs and the
# dry pair straddle the two convolutions and the recirculator's sends, which is
# why this is a table of ranges rather than a division.
#
# PUBLIC, and it was `_SECTION_OF` until `core/patch_points.py` existed. The
# badge and the patch grid have to colour a column the same way or they are not
# pictures of the same thing, so the table is shared rather than restated —
# which is the same argument that put the row and column NAMES in
# `wire/haken.py` once instead of in two scripts twice.
SECTION_OF: tuple[str, ...] = (
    ("master",) * 2         # 0-1    cSL, cSR             master section in
    + ("effects",) * 6      # 2-7    convolutions 1 & 2, recirculator sends
    + ("master",) * 3       # 8-10   cSM, cL, cR          master/dry mix, dry
    + ("separator",)        # 11     cSep                 "no column selected"
    + ("filter",) * 15      # 12-26  five osc/filters, in/freq/bandwidth each
    + ("bank",) * 24        # 27-50  banks A, B and C, eight columns each
    + ("shape",) * 10       # 51-60  five shape generators, freq/trigger each
)
assert len(SECTION_OF) == COLUMNS, "the section table must cover every column"


@dataclass(frozen=True)
class Stripe:
    """One column of the matrix, as one stripe of the badge."""

    column: int
    section: str = "separator"   # one of SECTIONS; the stripe's hue comes from it
    sources: int = 0     # rows feeding this column and doing something
    muted: int = 0       # ...and rows feeding it with the mute bit set

    @property
    def lit(self) -> bool:
        """Whether the badge draws this stripe.

        A muted connection is real but silent, so it does not light the stripe:
        the badge is a picture of what the patch DOES.
        """
        return self.sources > 0


def stripes(cells: dict[tuple[int, int], Cell]) -> list[Stripe]:
    """The badge for one patch. Always `COLUMNS` long."""
    sources = [0] * COLUMNS
    muted = [0] * COLUMNS

    for (_row, column), cell in cells.items():
        if not 0 <= column < COLUMNS:
            continue                      # a column we have no stripe for
        # `matNC` arrives like any other cell. Counting cells rather than
        # reading them would light a stripe for the absence of a connection.
        if cell.value == CellValue.NONE:
            continue
        if cell.muted:
            muted[column] += 1
        else:
            sources[column] += 1

    return [Stripe(column=c, section=SECTION_OF[c],
                   sources=sources[c], muted=muted[c])
            for c in range(COLUMNS)]
