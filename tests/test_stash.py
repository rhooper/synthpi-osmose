################################################################################
# test_stash.py — parked patches, and the diff that applies one.
#
# The stash exists because the Osmose has NO DELETE: every user preset this
# project could cause is permanent, so a slot is an expensive place to park
# something you are unsure about. Nothing here touches an instrument or a disk.
#
# THE SHARP EDGE IS THE DIFF, and specifically its second half. "What must
# change to make the instrument match this entry" is not "iterate the entry" —
# a cell the instrument holds and the entry does not is a REMOVAL, and a diff
# that walks only the entry's own cells leaves it in place. That is the bug
# this file exists to prevent, and it fails silently: the patch comes back
# almost right.
################################################################################

from osmose.core.stash import CAPACITY, Stash
from osmose.wire.dump import Cell


def cells(*spec) -> dict:
    """`cells((13, 28, 5), (2, 9, 7))` — addresses and values."""
    return {(row, col): Cell(value=value) for row, col, value in spec}


# ── Holding ──────────────────────────────────────────────────────────────────

def test_a_push_COPIES_and_does_not_follow_the_caller():
    """The whole point of parking something. `Matrix._shown` is rebuilt
    constantly and the engine's ribbon moves with every dump — an entry
    holding a reference would silently become 'whatever the patch is now'."""
    live = cells((13, 28, 5))
    stash = Stash()
    stash.push(live, origin="fat model d", stamp="14:32:01")

    live[(2, 9)] = Cell(value=7)
    del live[(13, 28)]

    assert stash.peek().cells == {(13, 28): Cell(value=5)}


def test_newest_is_first_because_a_stack_is_read_that_way():
    stash = Stash()
    stash.push(cells((1, 1, 1)), origin="first", stamp="14:00:00")
    stash.push(cells((2, 2, 2)), origin="second", stamp="14:01:00")
    assert [e.origin for e in stash.entries] == ["second", "first"]
    assert stash.peek().origin == "second"


def test_the_origin_and_the_stamp_are_carried_because_the_list_SPANS_presets():
    """The owner chose one flat list across every preset. A row is a source
    and a column a destination WITHIN a preset's own matrix, so (13, 28) in one
    sound is not the same connection as (13, 28) in another — and there is no
    test for 'is this meaningful here', because the addresses are always valid
    and the result is always a sound. `origin` is the only thing standing
    between a deliberate cross-load and an accident."""
    stash = Stash()
    entry = stash.push(cells((13, 28, 5)), origin="abyss lands",
                       stamp="14:32:01")
    assert entry.origin == "abyss lands"
    assert entry.stamp == "14:32:01"
    assert entry.count == 1


def test_capacity_drops_the_OLDEST():
    """An unbounded stash on a device with no delete would recreate, in RAM,
    the exact problem the feature exists to avoid."""
    stash = Stash()
    for n in range(CAPACITY + 3):
        stash.push(cells((1, n, 1)), origin=f"take {n}", stamp="14:00:00")
    assert len(stash) == CAPACITY
    assert stash.entries[0].origin == f"take {CAPACITY + 2}"
    assert stash.entries[-1].origin == "take 3"


def test_dropping_out_of_range_is_None_and_not_a_raise():
    """The list is on a touch surface; a stale index is a double tap rather
    than a programming error."""
    stash = Stash()
    assert stash.drop(0) is None
    assert stash.peek(4) is None


# ── The diff, which is the part that reaches the instrument ─────────────────

def test_the_diff_asks_for_only_what_DIFFERS():
    """A cell write is 4-6 messages sent BLIND, so a whole ~80-cell patch is
    ~400 messages during which a preset change could interleave."""
    stash = Stash()
    entry = stash.push(cells((1, 1, 5), (2, 2, 7)), origin="o", stamp="s")
    same = cells((1, 1, 5), (2, 2, 7))
    assert Stash.difference(entry, same) == {}

    moved = cells((1, 1, 5), (2, 2, 9))
    assert Stash.difference(entry, moved) == {(2, 2): Cell(value=5 + 2)}


def test_A_CELL_THE_ENTRY_LACKS_IS_A_REMOVAL_and_this_is_the_easy_half_to_miss():
    """`ccMatVal` 0 is `matNC`, measured 2026-08-03. A diff that walked only
    the entry's own cells would leave every extra connection standing and the
    patch would come back ALMOST right — which is the worst kind of wrong,
    because it looks like the write landed."""
    stash = Stash()
    entry = stash.push(cells((1, 1, 5)), origin="o", stamp="s")
    current = cells((1, 1, 5), (9, 9, 3))
    assert Stash.difference(entry, current) == {(9, 9): Cell(value=0)}


def test_a_cell_the_INSTRUMENT_lacks_is_a_plain_write():
    stash = Stash()
    entry = stash.push(cells((1, 1, 5), (9, 9, 3)), origin="o", stamp="s")
    assert Stash.difference(entry, cells((1, 1, 5))) == {(9, 9): Cell(value=3)}


def test_applying_an_EMPTY_stash_entry_clears_everything():
    """An empty patch is a legitimate thing to park — it is what a stripped
    preset looks like — and applying it must remove every connection rather
    than do nothing."""
    stash = Stash()
    entry = stash.push({}, origin="o", stamp="s")
    current = cells((1, 1, 5), (2, 2, 7))
    assert Stash.difference(entry, current) == {(1, 1): Cell(value=0),
                                                (2, 2): Cell(value=0)}


def test_the_MUTE_counts_as_a_difference():
    """`Cell` equality covers it, and it must: a muted cell and an unmuted one
    at the same value are different states of the patch, and the mute is what
    `haken.set_cell` carries over on every write."""
    stash = Stash()
    entry = stash.push({(1, 1): Cell(value=5, muted=True)},
                       origin="o", stamp="s")
    current = {(1, 1): Cell(value=5, muted=False)}
    assert Stash.difference(entry, current) == {(1, 1): Cell(value=5,
                                                             muted=True)}
