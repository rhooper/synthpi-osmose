################################################################################
# test_archive_ids.py — the shape of the vendor archive's packed configuration.
#
# WHAT THIS CAN AND CANNOT DO. The table it guards, `ARCHIVE_CH15` in
# `scripts/archive.py`, was established by aligning six presets held
# both as one of Haken's shipped `.mid` archives and as a configuration dump
# captured off this instrument. **The archives are in `ref/`, which is
# gitignored, so that alignment cannot run here** —
# `scripts/verify_archive_ids.py` is where it lives, and it prints 156
# comparisons and exits non-zero on any disagreement.
#
# So this file asserts the things that hold with no vendor file present: that
# every id the unpacking writes is a real `s_Mat_Poke` id, that no two fields
# of one byte overlap, and that the specific numbers the header's comments
# quote as evidence really do unpack the way they are quoted. That last one is
# the point — a worked example in a comment is a claim, and a claim in a
# comment is exactly the kind that drifts.
#
# The alignment itself is NOT re-derivable from anything in git, and saying so
# is better than a test that quietly checks less than its name suggests.
################################################################################

import importlib.util
import sys
from pathlib import Path

import pytest

from osmose.wire import matrix_names
from osmose.wire.haken import Mat

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "archive.py"


@pytest.fixture(scope="module")
def archive():
    spec = importlib.util.spec_from_file_location("archive_module", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# ── The table describes real ids ──────────────────────────────────────────────

def test_every_unpacked_id_is_a_real_s_Mat_Poke_id(archive):
    """An id the header does not define would render as `id 87` on the patch
    detail and be indistinguishable from a decode fault."""
    for source, fields in archive.ARCHIVE_CH15.items():
        for poke_id, _, _ in fields:
            assert poke_id in matrix_names.MATRIX, (
                f"archive byte {source} unpacks to id {poke_id}, "
                f"which HakenMidi.h's s_Mat_Poke table does not name")


def test_no_two_fields_of_one_byte_overlap(archive):
    """Two parameters sharing a bit is not a packing, it is a bug that reads
    as a plausible number."""
    for source, fields in archive.ARCHIVE_CH15.items():
        used = 0
        for poke_id, shift, width in fields:
            mask = ((1 << width) - 1) << shift
            assert not used & mask, f"archive byte {source}: id {poke_id} overlaps"
            assert shift + width <= 7, (
                f"archive byte {source}: id {poke_id} reaches bit "
                f"{shift + width - 1}, and a CC value is seven bits")
            used |= mask


def test_a_byte_is_never_both_unpacked_and_declared_unnamed(archive):
    """`UNNAMED_CH15` is the honest list. A byte in both would be claimed and
    disclaimed at once."""
    assert not set(archive.ARCHIVE_CH15) & archive.UNNAMED_CH15


def test_the_unnamed_bytes_are_unnamed_BY_HAKEN_TOO_where_the_header_speaks(archive):
    """Four of the nine — 66, 67, 68, 69 — are ids the vendor's own
    SSL_Mat_Poke writes as `(66) (67) (68) (69)`, HakenMidi.h:251. That is a
    positive finding rather than a gap in ours, and the way it shows up here is
    that `matrix_names` has no name for them either, because the generator
    reads the same table."""
    for poke_id in (66, 67, 68, 69):
        assert poke_id in archive.UNNAMED_CH15
        assert poke_id not in matrix_names.MATRIX


# ── The worked examples the header quotes ─────────────────────────────────────

def unpack(archive, source: int, value: int) -> dict[int, int]:
    return {poke_id: (value >> shift) & ((1 << width) - 1)
            for poke_id, shift, width in archive.ARCHIVE_CH15[source]}


def test_fat_model_d_s_oscillator_byte(archive):
    """The number this whole correction turned on. `docs/HAKEN_ARCHIVE_CORPUS`
    §4.2 read `98 = 53` as an id whose meaning had moved between firmware
    versions, because the device's dump of the same preset reports id 98 = 0.
    It is two parameters in one byte, and the device states both."""
    assert unpack(archive, 98, 53) == {int(Mat.OSC_FIL_TYP_1) + 3: 5,
                                       int(Mat.OSC_FIL_OPT_1) + 3: 3}


def test_algo_call_s_oscillator_byte(archive):
    assert unpack(archive, 98, 37) == {int(Mat.OSC_FIL_TYP_1) + 3: 5,
                                       int(Mat.OSC_FIL_OPT_1) + 3: 2}


def test_alenvers_shape_generators_and_delay_time(archive):
    """`108 = 4` is shape generator TWO set to 1, not `idAliasDelay` set to 4;
    `105 = 48` is a delay time of 3 with both remaining generators at rest."""
    assert unpack(archive, 108, 4) == {int(Mat.SG_TYP_1): 0,
                                       int(Mat.SG_TYP_1) + 1: 1,
                                       int(Mat.SG_TYP_1) + 2: 0}
    assert unpack(archive, 105, 48) == {int(Mat.SG_TYP_1) + 3: 0,
                                        int(Mat.SG_TYP_5): 0,
                                        int(Mat.TIME_SEL): 3}


def test_the_bank_parameters_are_A_then_B_and_the_ids_run_the_other_way(archive):
    """`idBankParamB` is 98 and `idBankParamA` is 99 — the header's order, not
    a transcription slip — while the archive byte puts A in the low bits. Both
    inversions are real and each is easy to 'tidy' into the other."""
    assert unpack(archive, 109, 9) == {int(Mat.BANK_PARAM_A): 1,
                                       int(Mat.BANK_PARAM_B): 1}
    assert unpack(archive, 109, 1) == {int(Mat.BANK_PARAM_A): 1,
                                       int(Mat.BANK_PARAM_B): 0}


def test_the_five_oscillator_slots_are_consecutive_ids_in_slot_order(archive):
    """The archive bytes are 83, 84, 90, 98, 99 — which is not an arithmetic
    run and is the reason the 'the numbering moved' reading was tempting. What
    they unpack TO is consecutive, and that is the part that has to stay true."""
    types = [archive.ARCHIVE_CH15[b][0][0] for b in (83, 84, 90, 98, 99)]
    options = [archive.ARCHIVE_CH15[b][1][0] for b in (83, 84, 90, 98, 99)]
    assert types == [72, 73, 74, 75, 76]
    assert options == [77, 78, 79, 80, 81]


# ── The two bytes that are read narrowly on purpose ───────────────────────────

def test_the_reci_type_mask_is_the_headers_own(archive):
    """`R_mask = 0x7`, HakenMidi.h:1338, with the comment "this must be >
    R_lastone, for switch optimization" — the firmware masks it too. The
    archives' 64..69 are the documented 0..5 with a flag above them, and NOT
    the 7.x-era numbering this project recorded as a live hazard to the FX
    page's scale."""
    assert archive.RECI_TYPE_MASK == 0x07
    assert archive.RECI_TYPE_FLAG == 0x40
    assert 67 & archive.RECI_TYPE_MASK == 3          # ambiant analog 1
    assert 65 & archive.RECI_TYPE_MASK == 1          # alenvers


def test_id_39_is_not_poked_as_Poly(archive):
    """Six archive/wire pairs hold 66 where the device reports 3 or 4. The
    header said so for as long as this file has existed and poked it anyway."""
    assert 39 in archive.UNRESOLVED_CH16
