################################################################################
# stash.py — WIP patches held in RAM, so an edit can be kept without being SAVED.
#
# ─── WHY THIS EXISTS, AND IT IS THE NO-DELETE FINDING ────────────────────────
#
# The Osmose's front panel offers SAVE, DUPLICATE and EDIT NAME. It has NO
# DELETE — read off the instrument by the owner 2026-08-04 — so every user
# preset this project ever causes is PERMANENT. That makes "save it to keep it"
# an expensive way to hold a work in progress: the only place to put an edit you
# are not sure about was a slot you can never reclaim.
#
# A stash is the middle ground. It writes nothing to the instrument and nothing
# to disk: it holds the CELLS, in this process, so a patch can be parked, an
# alternative tried, and either one brought back.
#
# ─── RAM ONLY, AND DELIBERATELY ──────────────────────────────────────────────
#
# Nothing here is persisted. A restart empties it, and that is the honest scope
# rather than a limitation to apologise for — the same reasoning the preserve
# flags carry (`On Preset Load · until power off`). The durable form is a SAVED
# SETTING (`setting_apply.py`, `setting_state.py`, the `preset_settings` table):
# a named copy of the knobs, cells, CONFIG ids and formula fields, kept in OUR
# database where it costs no slot on the instrument — saving a preset ON the
# instrument is still a capability this project does not have, and would cost
# a permanent one. A stash is for the minute, a setting is for keeping.
#
# ─── IT SPANS PRESETS, WHICH IS THE OWNER'S CHOICE AND IS SHARP ──────────────
#
# The first ask was "stash persists only until the preset is changed". Asked
# directly, the owner chose the wider form: ONE list across every preset, each
# entry labelled with the preset it came FROM, and loading a foreign patch
# allowed.
#
# **THAT CANNOT BE GUARDED AND MUST NOT PRETEND TO BE.** A row is a source and a
# column is a destination *within the loaded preset's own matrix*, so cell
# (13, 28) in one sound is not the same connection as (13, 28) in another. There
# is no test for "is this patch meaningful here" — the addresses are always
# valid and the result is always a sound. So `origin` is not decoration: it is
# the only thing standing between a deliberate cross-load and an accident, which
# is why `Entry` carries it and why the surface shows it on every row.
################################################################################

from dataclasses import dataclass, field

from ..wire.dump import Cell

#: How many entries are kept. Oldest is dropped when a push overflows.
#:
#: Twelve because the list is a scrollable column on a 400px panel and because
#: a stash is a scratch space rather than an archive — an unbounded one on a
#: device with no delete would recreate, in RAM, exactly the problem this
#: feature exists to avoid.
CAPACITY = 12


@dataclass(frozen=True)
class Entry:
    """One parked patch.

    `cells` is a plain dict of the same shape `Dump.cells` uses, copied at push
    time — the caller's dict goes on moving and an entry that followed it would
    not be a stash, it would be a view.
    """

    stamp: str                      #: time of day, for the eye. Display only.
    origin: str                     #: the preset it was taken from.
    cells: dict[tuple[int, int], Cell] = field(default_factory=dict)

    @property
    def count(self) -> int:
        """How many connections it holds."""
        return len(self.cells)


class Stash:
    """A stack of parked patches. Newest first.

    Nothing here touches the instrument. `Engine` is what turns an entry into
    writes, and it does so as a DIFF — see `Stash.difference`.
    """

    def __init__(self) -> None:
        self._entries: list[Entry] = []

    def __len__(self) -> int:
        return len(self._entries)

    @property
    def entries(self) -> tuple[Entry, ...]:
        """Newest first, which is the order a stack is read in and the order
        the panel lists them."""
        return tuple(self._entries)

    def push(self, cells: dict[tuple[int, int], Cell], origin: str,
             stamp: str) -> Entry:
        """Park a copy of `cells`.

        THE COPY IS THE POINT. `Matrix._shown` is rebuilt constantly and the
        engine's cells move with every dump; an entry holding a reference would
        silently become "whatever the patch is now", which is the opposite of
        what a stash is for.
        """
        entry = Entry(stamp=stamp, origin=origin, cells=dict(cells))
        self._entries.insert(0, entry)
        del self._entries[CAPACITY:]
        return entry

    def drop(self, index: int) -> Entry | None:
        """Remove one entry without applying it. Out of range is None, not a
        raise: the list is on a touch surface and a stale index is a double tap
        rather than a programming error."""
        if not 0 <= index < len(self._entries):
            return None
        return self._entries.pop(index)

    def peek(self, index: int = 0) -> Entry | None:
        if not 0 <= index < len(self._entries):
            return None
        return self._entries[index]

    def clear(self) -> None:
        self._entries.clear()

    @staticmethod
    def difference(entry: Entry,
                   current: dict[tuple[int, int], Cell],
                   ) -> dict[tuple[int, int], Cell]:
        """The cells that must be WRITTEN to make `current` match `entry`.

        ─── ONLY THE DIFFERENCES, AND THE ABSENT ONES ARE HALF OF IT ─────────

        A cell write is 4-6 MIDI messages sent BLIND — nothing in this protocol
        acknowledges — so applying a whole ~80-cell patch would be ~400 messages
        during which a preset change could interleave. The diff is usually a
        handful.

        **A CELL PRESENT IN `current` AND ABSENT FROM `entry` IS A REMOVAL**, and
        it is the half that a naive "iterate the entry" diff misses entirely.
        Removal is `ccMatVal` 0 (`matNC`), measured 2026-08-03, so it is
        expressed here the way the wire expresses it: a `Cell` of value 0. The
        caller writes what it is given and needs no second code path.
        """
        wanted: dict[tuple[int, int], Cell] = {}
        for address, cell in entry.cells.items():
            if current.get(address) != cell:
                wanted[address] = cell
        for address in current:
            if address not in entry.cells:
                wanted[address] = Cell(value=0)
        return wanted
