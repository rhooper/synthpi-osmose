################################################################################
# test_matrix_values.py — the words for the numbers in stream 20.
#
# `MATRIX_VALUES` is generated from HakenMidi.h, so a test that only read it
# back would be asserting that a file says what it says. What is worth pinning
# is the three things the GENERATOR decides, each of which fails silently:
#
#   1. THE FAMILY ALIAS. The header nests a family's vocabulary under the LAST
#      id of the family, so without an alias table `idOscFilTyp1..4` and
#      `idSgTyp1..4` carry nothing and read as "this id is a plain number" —
#      which is exactly what four of the five oscillator/filter slots did
#      before this existed.
#   2. THE REFUSALS. `idOscFilOpt`, `idBankA/B/C` and `idSSetA/B` all have dense
#      blocks in the header and all three are context-dependent — a flat table
#      would render four different meanings as one word. A word that is wrong
#      is worse than a digit, and nothing on screen would say which it was.
#   3. THE SENTINELS. `rDials` is the COUNT of recirculator dials sitting inside
#      an otherwise honest list of dial names, the same trap `hMax` and
#      `interpDef` are in the formula block.
#
# ...and one thing the generator cannot decide, which is whether the tables
# agree with the instrument. The last section drives both committed captures:
# every stream-20 value a real Osmose reported for an id that HAS a vocabulary
# has to land inside it. A table that is right about the header and wrong about
# the device would pass everything above and fail there.
################################################################################

import json
from pathlib import Path

import mido
import pytest

from osmose.params import loader
from osmose.wire import matrix_names
from osmose.wire.dump import Dump, decode

FIXTURES = Path(__file__).parent / "fixtures"
CAPTURES = ("config-dump-alpha.json",
            "config-dump-beta-formulas.json")

# The five oscillator/filter slots and the five shape generators, as the header
# numbers them. Written out rather than derived, because deriving them from
# MATRIX_VALUES is what the tests below are trying to check.
OSC_FIL_TYPE_IDS = (72, 73, 74, 75, 76)
SG_TYPE_IDS = (100, 101, 102, 103, 104)

# The families the generator refuses, and why — repeated here so a failure says
# what the refusal was for rather than only that a set changed.
CONTEXT_DEPENDENT = {
    77: "idOscFilOpt1 — meaning depends on idOscFilTyp1",
    78: "idOscFilOpt2 — meaning depends on idOscFilTyp2",
    79: "idOscFilOpt3 — meaning depends on idOscFilTyp3",
    80: "idOscFilOpt4 — meaning depends on idOscFilTyp4",
    81: "idOscFilOpt5 — meaning depends on idOscFilTyp5",
    91: "idBankA — one block serves A, B and C and C overrides 0..3",
    92: "idBankB — likewise",
    93: "idBankC — VDelay/SDelay/MDelay/FDelay collide with BiqBank/...",
    64: "idSSetA — 37 spectral sets for HarMan/ModMan, five for Additive",
    65: "idSSetB — likewise",
}


@pytest.fixture(scope="module", params=CAPTURES)
def capture(request) -> Dump:
    """A real dump off this instrument. Both of them, one test run each."""
    raw = json.loads((FIXTURES / request.param).read_text())
    return decode([mido.Message.from_bytes(b) for b in raw])


# ── The family alias ──────────────────────────────────────────────────────────

def test_every_oscillator_filter_slot_is_named_not_just_the_fifth():
    """The header's `OSCn … LPladder` block sits under idOscFilTyp5 alone.

    Four slots reading as bare numbers is the failure this alias exists for,
    and it is invisible: a dump reporting `Osc Fil Typ1 = 18` looks exactly
    like an id the header never gave words to.
    """
    for poke_id in OSC_FIL_TYPE_IDS:
        assert matrix_names.MATRIX_VALUES.get(poke_id), (
            f"id {poke_id} has no vocabulary — the family alias to 76 is gone")
    first = matrix_names.MATRIX_VALUES[OSC_FIL_TYPE_IDS[0]]
    assert all(matrix_names.MATRIX_VALUES[i] == first for i in OSC_FIL_TYPE_IDS)


def test_every_shape_generator_is_named_not_just_the_fifth():
    for poke_id in SG_TYPE_IDS:
        assert matrix_names.MATRIX_VALUES.get(poke_id), (
            f"id {poke_id} has no vocabulary — the family alias to 104 is gone")
    first = matrix_names.MATRIX_VALUES[SG_TYPE_IDS[0]]
    assert all(matrix_names.MATRIX_VALUES[i] == first for i in SG_TYPE_IDS)


def test_the_two_recirculator_columns_share_one_vocabulary():
    """idReciCol1 (3) takes idReciCol2's block. They select the same thing."""
    assert (matrix_names.MATRIX_VALUES[3] == matrix_names.MATRIX_VALUES[4]
            != {})


def test_the_oscillator_filter_block_covers_the_whole_range_it_claims():
    """Twenty types, 0..19, with no hole — which is what makes it safe to
    render as words at all. A gap would mean the header names some of the
    range and the generator's density test had been widened."""
    words = matrix_names.MATRIX_VALUES[76]
    assert sorted(words) == list(range(20))
    assert words[0] == "OSCn" and words[19] == "LPladder"


# ── The refusals ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("poke_id,why", sorted(CONTEXT_DEPENDENT.items()))
def test_a_context_dependent_id_is_left_as_digits(poke_id, why):
    """These have dense blocks in the header and are still not renderable.

    Each depends on a value held by a DIFFERENT id, so a flat table would pick
    one of several meanings and say it confidently. An editor can do better,
    because it holds the other id — that is a reason for the editor to exist
    and not a gap here.
    """
    assert poke_id not in matrix_names.MATRIX_VALUES, why
    assert matrix_names.matrix_value_name(poke_id, 1) == "1"


def test_the_recirculator_dial_count_is_not_offered_as_a_dial():
    """`rDials` is the number of them, sitting in the list of their names."""
    assert "rDials" not in matrix_names.MATRIX_VALUES[4].values()
    assert sorted(matrix_names.MATRIX_VALUES[4]) == list(range(7))
    assert matrix_names.MATRIX_VALUES[4][6] == "rMix"


def test_an_id_with_no_vocabulary_reads_as_the_digits():
    """idSplitPoint is a note number and idBendRange is a magnitude; neither
    has words and neither should acquire any."""
    assert matrix_names.matrix_value_name(45, 60) == "60"
    assert matrix_names.matrix_value_name(40, 96) == "96"


def test_a_value_outside_a_known_vocabulary_reads_as_the_digits():
    """Partial knowledge must not be completed by invention."""
    assert matrix_names.matrix_value_name(76, 19) == "LPladder"
    assert matrix_names.matrix_value_name(76, 99) == "99"


# ── The two tables are not interchangeable ────────────────────────────────────

def test_the_matrix_and_formula_vocabularies_are_different_tables():
    """Id 62 is `idReciType` in the matrix and `idTransZ` in a formula, and
    both have words. One lookup for both would print confident nonsense — the
    same trap MATRIX and FORMULA were split for."""
    assert matrix_names.MATRIX_VALUES[62][0] == "R_shortRev"
    assert matrix_names.FORMULA_VALUES[62][0] == "yzLinear"
    assert matrix_names.matrix_value_name(62, 0) == "R_shortRev"
    assert matrix_names.formula_value_name(62, 0) == "yzLinear"


def test_every_id_with_a_vocabulary_is_an_id_the_header_names():
    """A vocabulary under a number MATRIX does not know would mean the block
    boundaries had moved, which is the fault the generator's `known` check
    guards the id table against."""
    unknown = sorted(set(matrix_names.MATRIX_VALUES) - set(matrix_names.MATRIX))
    assert not unknown, f"vocabularies for unnamed ids: {unknown}"


# ── Against the instrument ────────────────────────────────────────────────────

def test_a_real_dump_uses_only_values_the_tables_know(capture):
    """THE ONLY CHECK HERE THAT IS NOT ABOUT THE HEADER.

    For every stream-20 id that has a vocabulary, the value a real Osmose
    actually reported has to be inside it. A table that is faithful to the
    header and wrong about the device — a family aliased to the wrong sibling,
    say — passes every other test in this file and fails this one.
    """
    strays = []
    for poke_id, value in sorted(capture.matrix.items()):
        words = matrix_names.MATRIX_VALUES.get(poke_id)
        if words is not None and value not in words:
            strays.append(f"id {poke_id} ({matrix_names.matrix_name(poke_id)}) "
                          f"= {value}, which its table does not name")
    assert not strays, "\n".join(strays)


def test_the_capture_exercises_the_families_this_file_is_about(capture):
    """...and the test above is only worth having if the data reaches them.

    A dump that carried no oscillator/filter type would satisfy it vacuously,
    which is the shape of the tag-chip trap: a sweep only covers what the
    fixture populates.
    """
    for poke_id in OSC_FIL_TYPE_IDS + SG_TYPE_IDS + (62,):
        assert poke_id in capture.matrix, (
            f"this capture does not report id {poke_id}, so the check above "
            f"says nothing about it")


def test_the_fx_algorithm_words_agree_with_the_parameter_map():
    """A second, independent statement of the same seven values.

    `osmose.yaml` names the FX algorithms in the order the panel offers them
    and was written by hand, months before this table was generated. They have
    to agree, or one of them is wrong about what `idReciType = 3` selects — and
    that one is on screen.
    """
    # The pairing is written out rather than computed. The header abbreviates
    # every one of them — `R_swepEcho` against `Swept Echo` — so any string
    # rule loose enough to match all seven is loose enough to match the wrong
    # seven, and this is the one place the two independent statements of the
    # FX algorithm meet.
    expected = {0: ("Short Reverb", "R_shortRev"),
                1: ("Mod Delay", "R_modDel"),
                2: ("Swept Echo", "R_swepEcho"),
                3: ("Analog Echo", "R_anaEcho"),
                4: ("LPF Echo", "R_digEchoLPF"),
                5: ("HPF Echo", "R_digEchoHPF"),
                6: ("Long Reverb", "R_longRev")}

    fx = loader.load().by_id("fx_algorithm")
    from_yaml = {option.value: option.label for option in fx.options}
    from_header = matrix_names.MATRIX_VALUES[62]
    assert sorted(from_yaml) == sorted(from_header) == list(range(7))
    assert from_yaml == {v: panel for v, (panel, _) in expected.items()}
    assert from_header == {v: word for v, (_, word) in expected.items()}


def test_the_voice_priority_options_are_a_subset_of_what_the_header_names():
    """The panel offers five of the seven, and that is a DECISION rather than
    a bug — but it should be a visible one. HIGH3 and HIGH4 ("use only 3 / 4
    highest channels") exist in the DSP and on no control."""
    prio = loader.load().by_id("voice_priority")
    offered = {option.value for option in prio.options}
    named = set(matrix_names.MATRIX_VALUES[6])
    assert offered < named
    assert sorted(named - offered) == [5, 6]
