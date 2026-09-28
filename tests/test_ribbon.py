################################################################################
# test_ribbon.py — the patch badge.
#
# One stripe per matrix column, 1px wide and 8 tall, drawn as a rank insignia.
# The properties worth pinning are that it is always the same LENGTH — a sparse
# preset and a dense one have to be comparable — and that it is a FINGERPRINT:
# the same patch must always draw the same badge, or it is decoration.
################################################################################

import json
from pathlib import Path

import mido
import pytest

from osmose.core.ribbon import COLUMNS, SECTIONS, stripes
from osmose.wire.dump import Cell, decode
from osmose.wire.haken import CellValue

FIXTURE = Path(__file__).parent / "fixtures" / "config-dump-alpha.json"


@pytest.fixture(scope="module")
def real_dump():
    raw = json.loads(FIXTURE.read_text())
    return decode([mido.Message.from_bytes(b) for b in raw])


def test_the_ribbon_is_always_one_stripe_per_column():
    """Sixty-one, whatever the patch does — including nothing at all.

    The fixed silhouette is the point. A badge that changed length with the
    patch would say "this preset is complicated" and nothing else.
    """
    assert len(stripes({})) == COLUMNS


def test_a_connected_column_lights_its_stripe():
    """Direct1 (row 13) into the first filter's frequency (column 13)."""
    badge = stripes({(13, 13): Cell(value=CellValue.X)})
    assert badge[13].lit
    assert badge[13].sources == 1
    assert not badge[12].lit


def test_a_muted_connection_is_counted_but_does_not_light():
    """The badge is a picture of what the patch DOES.

    A muted patch point is real — the editor has to show it, and clearing the
    mute brings it back — but it makes no sound, so lighting the stripe for it
    would draw two different sounds identically.
    """
    badge = stripes({(13, 13): Cell(value=CellValue.X, muted=True)})
    assert not badge[13].lit
    assert badge[13].muted == 1
    assert badge[13].sources == 0


def test_an_explicit_no_connection_does_not_light():
    """`matNC` is a cell the device sent saying there is nothing there.

    It arrives like any other, so counting cells rather than reading them would
    light a stripe for the absence of a connection.
    """
    badge = stripes({(13, 13): Cell(value=CellValue.NONE)})
    assert not badge[13].lit


# ── Sections, which is where the colour comes from ────────────────────────────

def test_every_stripe_knows_its_section():
    """Hue comes from the section, so a column without one draws untinted.

    Read off HakenMidi.h's ccCol block: the master section and the dry pair, the
    two convolutions and the recirculator's sends, five oscillator/filters of
    three columns each, three banks of eight, five shape generators of two.
    """
    badge = stripes({})
    assert badge[0].section == "master"        # cSL
    assert badge[3].section == "effects"       # cCnvM1, the 1st convolution's mix
    assert badge[4].section == "effects"       # cReciR1, the recirculator
    assert badge[9].section == "master"        # cL, dry left
    assert badge[11].section == "separator"    # cSep — "no column selected"
    assert badge[13].section == "filter"       # cOscFilF1
    assert badge[27].section == "bank"         # cA1
    assert badge[50].section == "bank"         # cC8
    assert badge[51].section == "shape"        # cSgF1
    assert badge[60].section == "shape"        # cSgT5
    assert all(s.section in SECTIONS for s in badge)


# ── Against the real capture ──────────────────────────────────────────────────

def test_the_real_patch_lights_the_columns_it_uses(real_dump):
    """"fixture alpha", drawn: thirteen of sixty-one columns.

    Reading them off: the master's left and right (0, 1); filter 1's frequency
    and bandwidth (13, 14); filter 4's input, frequency and bandwidth (21, 22,
    23); four of bank A's eight (27, 28, 29, 34); and the first shape
    generator's frequency and trigger (51, 52).
    """
    lit = {s.column for s in stripes(real_dump.cells) if s.lit}
    assert lit == {0, 1, 13, 14, 21, 22, 23, 27, 28, 29, 34, 51, 52}


def test_every_connection_is_counted_somewhere(real_dump):
    """Twenty-five cells in, twenty-five sources out — none quietly dropped."""
    badge = stripes(real_dump.cells)
    assert sum(s.sources + s.muted for s in badge) == len(real_dump.cells)


def test_two_columns_of_the_master_are_fed_from_two_rows_each(real_dump):
    """Filter 4 and the Multiply row both reach the master's left and right.

    The count is what a stripe can say beyond lit-or-not, so it has to be a
    count of rows rather than a flag that saturates at one.
    """
    badge = stripes(real_dump.cells)
    assert badge[0].sources == 2
    assert badge[1].sources == 2


# ── It is a fingerprint, or it is decoration ──────────────────────────────────

def test_the_same_patch_always_draws_the_same_badge(real_dump):
    assert stripes(real_dump.cells) == stripes(dict(real_dump.cells))


def test_dropping_one_connection_changes_the_badge(real_dump):
    """Otherwise two different patches could wear the same insignia."""
    fewer = dict(real_dump.cells)
    del fewer[(13, 51)]                   # Direct1 -> shape generator 1's rate
    assert stripes(fewer) != stripes(real_dump.cells)

