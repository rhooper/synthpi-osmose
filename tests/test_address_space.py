################################################################################
# test_address_space.py — nothing on this instrument lives above program 127.
#
# WHY THIS EXISTS. `ccBankL` (CC 32) is the one byte of the recall sequence
# nobody has ever sent a nonzero copy of, and for a year the reason it did not
# matter was recorded as *"the header calls it the program's MSB, so 0 is right
# under 128"* — with "whether it reaches programs 128+" filed as untested. That
# frames the question as one about the WIRE. It is a question about the ADDRESS
# SPACE, and the address space is in git.
#
# WHAT A SCAN CANNOT SAY. `PROGRAMS_PER_BANK` is 128 and `all_slots` generates
# `range(128)`, so "every bank tops out at program 127" is a property of the
# RECORDER — the same shape as the absence of a MIDI clock from a corpus every
# capture of which set `ignore_types(timing=True)`. Asserting it alone would be
# asserting that the scanner is the scanner.
#
# WHAT IT CAN. Where the VENDOR put the breaks. The 609 placed presets are two
# alphabetised runs laid down contiguously, and every bank boundary is a
# CROSSING rather than a restart — 30:127 'edgy fm' -> 31:0 'efferie'. A preset
# numbered 128 within bank 30 would therefore be a second address for one that
# already has one. That is the fact `ccBankL` would have to contradict, and it
# is the half that survives without an instrument.
#
# WHAT IS NOT HERE, and where it is. The join that makes run 1 more than a
# shape — that 30:0..34:16 is EXACTLY Haken's 529 shipped Osmose archives,
# 529 of 529 by name — needs `ref/`, which is gitignored.
# `scripts/address_space.py --archives` is where that lives. Saying so
# is better than a test that skips itself, which is the same object as a test
# that does not exist.
################################################################################

import itertools
import json
from pathlib import Path

import pytest

from osmose.store.presets import FACTORY_BANKS, PROGRAMS_PER_BANK

EXPORT = Path(__file__).resolve().parent / "fixtures" / "library-synthetic.json"


@pytest.fixture(scope="module")
def export() -> dict:
    return json.loads(EXPORT.read_text())


@pytest.fixture(scope="module")
def placed(export) -> list[dict]:
    rows = [r for r in export["presets"]
            if r.get("bank") is not None and r.get("program") is not None]
    rows.sort(key=lambda r: (r["bank"], r["program"]))
    return rows


def test_the_export_still_holds_the_library_this_file_reasons_about(export, placed):
    """Pin the denominators, so nothing below can pass against an empty file.

    Every other assertion here is of the form "no row does X", which is
    satisfied by no rows at all. 670 total, 609 placed, 61 addressless and 31
    empty are the numbers the rest of the repository quotes; if they move, the
    reasoning that rests on them is what needs re-reading, not this line.
    """
    assert len(export["presets"]) == 670
    assert len(placed) == 609
    assert len(export["presets"]) - len(placed) == 61
    assert len(export["empty"]) == 31


def test_NO_PRESET_IS_ADDRESSED_ABOVE_PROGRAM_127(placed, export):
    """The claim `ccBankL` exists to serve, and it has no customer here.

    Stated over the empty slots as well as the occupied ones: an empty slot is
    still an ADDRESS the scanner asked for and the device answered at.
    """
    for row in placed:
        assert 0 <= row["program"] < PROGRAMS_PER_BANK, row
        assert row["bank"] in FACTORY_BANKS, row
    for slot in export["empty"]:
        bank, program = (int(part) for part in slot.split(":"))
        assert 0 <= program < PROGRAMS_PER_BANK, slot
        assert bank in FACTORY_BANKS, slot


def test_every_bank_is_fully_accounted_for(placed, export):
    """640 addresses, 609 named and 31 empty, with nothing unexplained.

    A GAP WOULD BE THE INTERESTING RESULT — a slot in 30..34 that is neither a
    preset nor recorded empty is a slot the scan never resolved, and it is
    exactly where a preset reachable only through a nonzero `ccBankL` would
    have to hide if the flat reading of the address space were wrong.
    """
    empty = {tuple(int(part) for part in slot.split(":")) for slot in export["empty"]}
    named = {(row["bank"], row["program"]) for row in placed}
    assert not (named & empty)
    every = {(bank, program)
             for bank in FACTORY_BANKS for program in range(PROGRAMS_PER_BANK)}
    assert named | empty == every


def test_the_placed_presets_are_TWO_alphabetised_runs(placed):
    """The factory set, then Expansion 01 — and the second is where it restarts.

    608 of the 609 adjacent pairs are in order. The one inversion is the join,
    and it is asserted by ADDRESS rather than merely counted: a second
    inversion anywhere else would mean the library is no longer the vendor's
    two sorted lists and every conclusion below it about packing is void.
    """
    names = [row["name"].strip().lower() for row in placed]
    breaks = [index for index in range(len(names) - 1)
              if names[index] > names[index + 1]]
    assert len(breaks) == 1
    after = placed[breaks[0] + 1]
    assert (after["bank"], after["program"]) == (34, 17)
    assert breaks[0] + 1 == 529          # the vendor's factory count


def test_EVERY_BANK_BOUNDARY_IS_A_CROSSING_AND_NOT_A_RESTART(placed):
    """The evidence that a bank is a 128-slot window on one flat list.

    If the instrument numbered presets past 127 within a bank, the alphabet
    would have no reason to run straight out of 30:127 into 31:0 — the vendor
    would have kept filling bank 30. It crosses at all four boundaries, so the
    break is at 128 and it is the vendor's break, not the scanner's.
    """
    crossings = [(a, b) for a, b in itertools.pairwise(placed)
                 if a["bank"] != b["bank"]]
    assert len(crossings) == 4
    for before, after in crossings:
        assert before["program"] == PROGRAMS_PER_BANK - 1, before
        assert after["program"] == 0, after
        assert before["name"].strip().lower() < after["name"].strip().lower()


def test_the_empty_slots_are_the_TAIL_and_nothing_else(export):
    """31 unused addresses, all at the very end. Not holes in the middle.

    A hole in the middle would be a slot the vendor skipped, and a run of them
    after the last preset is a partly-filled final bank — two different
    statements about the same 31 addresses, and only the second is consistent
    with contiguous packing.
    """
    empty = sorted(tuple(int(part) for part in slot.split(":"))
                   for slot in export["empty"])
    assert empty == [(34, program) for program in range(97, 128)]
