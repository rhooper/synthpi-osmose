################################################################################
# test_haken_header.py — the header is READ, never shipped; and what was read
# is what the protocol needs.
#
# Three things, in the order a fresh clone meets them:
#
#   1. THE PINS. The loader names one canonical text hash and two raw source
#      hashes; the derived file the suite runs on must carry that text hash
#      (the loader refuses otherwise, and that refusal is exercised here), and
#      the two raw hashes must be the two copies this project has actually
#      read — recorded so that a third copy is a finding and not a guess.
#   2. THE GENERATOR'S OWN `--check`, run rather than trusted (the
#      `gen_hues.py --check` trap: a generator's gate is only a proof if
#      something runs it). It needs the HEADER — a machine that derived once
#      and has no header any more cannot regenerate — so it skips BY NAME on
#      such a machine, and the pins above run everywhere regardless.
#   3. THE ANCHORS. The ids and words proved on real hardware by
#      `probe_matrix_write.py`, `probe_config_params.py` and the captures in
#      docs/WHAT_IS_ADJUSTABLE.md §4.2 — carried over from the retired
#      `scripts/gen_matrix_names.py`, where they aborted a generation. A parse
#      that shifts a block by one mislabels a dump; these fail first.
#
# The derived file is a full derivative of Haken's copyrighted header, so the
# last two tests are tripwires: it is gitignored and NOT tracked, and (in
# tests/test_packaging.py) not in the wheel.
#
# Created 2026-09-29.
################################################################################

import json
import subprocess
import sys
from pathlib import Path

import pytest

from osmose.wire import haken_header as hh

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "gen_haken_header.py"

#: The Haken Editor build-1052 copy and pachde-CHEM's boneyard copy, by raw
#: sha256 — the only two files this project has derived from. If a third
#: appears, add it here WITH its provenance, having compared its canonical
#: text (the loader does) rather than trusting its name.
EDITOR_SHA256 = "b7421dcd47f20280055aeb5e64222157682833b8ad5e1904ac54103d3eae6a20"
BONEYARD_SHA256 = "76bce1deb6060510dec99111ec72305e8dba0895b040547ceb00b5dac2b82ddc"
CANONICAL_SHA256 = "5c97aa465dc5405f4bc152130c3efe079cb0a949b87c4c782b08a04924c4f62b"


@pytest.fixture(scope="module")
def header() -> hh.Header:
    """The tables the whole suite runs on — conftest already required them."""
    return hh.load()


@pytest.fixture
def unloaded():
    """Clear the loader's cache around a test that points it elsewhere."""
    hh.load.cache_clear()
    yield
    hh.load.cache_clear()


# ── 1. The pins ─────────────────────────────────────────────────────────────

def test_the_loader_pins_the_canonical_text_and_names_both_sources():
    assert hh.TEXT_SHA256 == CANONICAL_SHA256
    assert set(hh.KNOWN_SOURCES) == {EDITOR_SHA256, BONEYARD_SHA256}
    assert "Haken Editor" in hh.KNOWN_SOURCES[EDITOR_SHA256]
    assert "pachde" in hh.KNOWN_SOURCES[BONEYARD_SHA256]
    assert hh.BONEYARD_COMMIT in hh.BONEYARD_URL, "the URL must be pinned to the commit"
    assert "/main/" not in hh.BONEYARD_URL


def test_the_derived_file_the_suite_runs_on_is_10_52(header):
    assert header.schema == hh.SCHEMA
    assert header.text_sha256 == CANONICAL_SHA256
    assert header.banner["lines"] == 1701
    assert header.banner["years"] == "1999-2025", "10.7x says 1999-2026"
    assert header.source["sha256"] in hh.KNOWN_SOURCES or header.source["known_as"] is None


def test_both_known_copies_canonicalise_to_the_pinned_text():
    """The editor copy is cp1252/CRLF, the boneyard copy UTF-8/LF with its
    two quotes lost to U+FFFD; `canonical_text` must bring both to one text.
    Exercised on synthetic bytes so it runs with neither copy present."""
    editor_like = b"// Do not use \x93MPE Strike Value\x94; instead\r\n\tccStream = 56,\r\n"
    boneyard_like = "// Do not use �MPE Strike Value�; instead\n\tccStream = 56,\n".encode()
    a, enc_a, crlf_a = hh.canonical_text(editor_like)
    b, enc_b, crlf_b = hh.canonical_text(boneyard_like)
    assert a == b == '// Do not use "MPE Strike Value"; instead\n\tccStream = 56,\n'
    assert (enc_a, crlf_a) == ("cp1252", True)
    assert (enc_b, crlf_b) == ("utf-8", False)


def test_an_unmapped_byte_refuses_rather_than_guessing():
    with pytest.raises(ValueError, match="0xe9"):
        hh.canonical_text(b"caf\xe9\n")


def test_the_instructions_say_where_and_how(unloaded, monkeypatch, tmp_path):
    """Set-but-absent `$OSMOSE_HAKEN_TABLES` is an error that names itself;
    the message carries both routes and both commands."""
    monkeypatch.setenv(hh.ENV_TABLES, str(tmp_path / "nowhere.json"))
    with pytest.raises(hh.HeaderMissing) as caught:
        hh.load()
    text = str(caught.value)
    assert "ABSENT" in text and "nowhere.json" in text
    assert hh.BONEYARD_URL in text and hh.EDITOR_URL in text
    assert "gen_haken_header.py" in text and "--check" in text
    assert "10.52" in text and "10.7x" in text


def test_a_wrong_schema_or_a_wrong_text_is_refused_by_name(unloaded, monkeypatch, tmp_path, header):
    good = json.loads(hh.tables_path().read_text())
    stale = dict(good, schema=hh.SCHEMA + 1)
    (tmp_path / "stale.json").write_text(json.dumps(stale))
    monkeypatch.setenv(hh.ENV_TABLES, str(tmp_path / "stale.json"))
    with pytest.raises(hh.HeaderMissing, match="another generator"):
        hh.load()
    hh.load.cache_clear()
    other = dict(good, text_sha256="0" * 64)
    (tmp_path / "other.json").write_text(json.dumps(other))
    monkeypatch.setenv(hh.ENV_TABLES, str(tmp_path / "other.json"))
    with pytest.raises(hh.HeaderMissing, match="does not know"):
        hh.load()


def test_require_prints_the_instructions_and_exits_3(tmp_path):
    """The path every entry point takes: no traceback, exit status 3, the
    obtaining text on stderr. In a subprocess, because it exits."""
    done = subprocess.run(
        [sys.executable, "-c", "from osmose.wire import haken_header as h; h.require()"],
        env={"PATH": "", hh.ENV_TABLES: str(tmp_path / "none.json"),
             "PYTHONPATH": str(ROOT), "HOME": str(tmp_path)},
        capture_output=True, text=True, cwd=ROOT, check=False)
    assert done.returncode == 3, done.stderr
    assert "Traceback" not in done.stderr
    assert "curl -O" in done.stderr and "gen_haken_header.py" in done.stderr


def test_the_search_order_is_env_then_home_then_beside_the_package(unloaded, monkeypatch, tmp_path):
    monkeypatch.delenv(hh.ENV_TABLES, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    labels = [label for label, _p, _s in hh.candidates()]
    assert labels[0] == f"${hh.ENV_TABLES}"
    assert labels[1] == str(tmp_path / hh.HOME_SUBDIR / hh.FILE_NAME)
    assert labels[2] == str(Path(hh.__file__).resolve().parent / hh.FILE_NAME)


# ── 2. The generator, run ───────────────────────────────────────────────────

def test_the_derived_file_is_current_against_the_header():
    """`--check` regenerates from the header and compares. It needs the
    header, which a machine that derived once may no longer hold — so it
    skips by name there, and the pins above are what run everywhere."""
    if hh.find_header() is None:
        pytest.skip("no HakenMidi.h on this machine to regenerate from — "
                    "the loader's pins ran; INSTALL.md § The header says where to get one")
    done = subprocess.run([sys.executable, str(TOOL), "--check"],
                          capture_output=True, text=True, cwd=ROOT, check=False)
    assert done.returncode == 0, f"run scripts/gen_haken_header.py\n{done.stdout}{done.stderr}"


def test_the_generator_refuses_a_header_that_is_not_10_52(tmp_path):
    fake = tmp_path / "HakenMidi.h"
    fake.write_bytes(b"// Haken Audio Midi Protocol by Lippold Haken, (C) Copyright 1999-2026.\n"
                     b"enum {\n\tccStream = 56,\n};\n")
    done = subprocess.run([sys.executable, str(TOOL), str(fake), "--out", str(tmp_path / "x.json")],
                          capture_output=True, text=True, cwd=ROOT, check=False)
    assert done.returncode != 0
    assert "REFUSING" in done.stderr and "1999-2026" in done.stderr
    assert not (tmp_path / "x.json").exists()


def test_show_prints_an_entry_from_the_readers_own_copy():
    done = subprocess.run([sys.executable, str(TOOL), "--show", "idFormOp"],
                          capture_output=True, text=True, cwd=ROOT, check=False)
    assert done.returncode == 0, done.stderr
    assert "idFormOp = 38" in done.stdout and "fPairMul" in done.stdout


# ── 3. What was read ────────────────────────────────────────────────────────

def test_the_sections_are_the_headers_own(header):
    titles = header.sections()
    assert titles[0] == "Status Bytes"
    for expected in ("General Setup cc: ch16", "ccStream: Select a stream",
                     "s_Form_Poke id Assignments", "s_Mat_Poke id Assignments",
                     "s_Kinet_Poke id Assignments"):
        assert expected in titles


def test_structural_facts(header):
    assert header.value("ccRow") == 40 and header.value("ccCol") == 41
    rows = [e for e in header.children("ccRow") if e.name.startswith("r")]
    cols = [e for e in header.children("ccCol") if e.name.startswith("c")]
    assert len(rows) == 17 and header.value("nRows") == 17
    assert len(cols) == 61 and header.value("nCols") == 61
    assert [e.value for e in rows] == list(range(17))
    assert [e.value for e in cols] == list(range(61))
    assert header.value("ccStat1") == 0xB0 and header.value("progChg16") == 0xCF
    assert header.value("fSpan") == 43, "an expression value: matV_ - matA"
    assert header.value("userTuningGrids") == 8
    assert header.value("hw_s46") == 8, "a bare enumerator: previous + 1"
    assert header.vocabulary("idFormOp") == {0: "fAdd", 1: "fWMul", 2: "fZMul",
                                             3: "fPairMul", 4: "fPairAdd"}
    assert header.vocabulary("idShapeW") is None, "wLastTap and wPulseEnd are both 3"
    assert header.vocabulary("idAncVal2") is None, "sparse"
    assert header.vocabulary("idHBegX") is None, "hMax is a bound, not a value"
    assert header.ssl("ccTask")[16] == "configToMidi"
    assert header.ssl("Mat_Poke")[40] == "BendRange" and header.ssl("Mat_Poke")[0] == "(0)"
    assert header.ssl("ch16")[56] == "Stream" and header.ssl("ch16")[1] == "[Mod]"
    assert len(header.ssl("streams")) == 28
    assert header.define("FormMults") == ".001,.01,.1,1,10,100,1000,1"


def test_the_kinetic_ids_never_reach_the_matrix_section(header):
    """The trap `gen_matrix_names.py` documented: `s_Kinet_Poke` follows
    `s_Mat_Poke` and numbers from zero. A key is a key within its section."""
    mat = header.keys("s_Mat_Poke id Assignments")
    assert all(not e.name.startswith("id_") for e in mat)
    assert header.entry("id_k_A").section == "s_Kinet_Poke id Assignments"
    assert header.entry("id_c_dat3").section == "s_Conv_Poke id Assignments"
    assert header.vocabulary("idSwTogInst") == {0: "octPedSw", 1: "octPedTog", 2: "octPedInst"}, (
        "matrix id 7's own vocabulary — the old generator lost it to id_c_dat3 = 7")


def test_notes_carry_what_the_line_says_and_not_when(header):
    assert header.note("ccThrDrv") == "Compressor Thresh / Master tanh Drive"
    assert header.note("ccDataL") == "log dumps, utility disp, cvc verify, custom tuning"
    assert header.note("useMPE").endswith("n+1"), "a trailing [7.44] is a version, not a word"
    assert header.more("ccBankH")[0].startswith("Aliased")
    assert hh.strip_version_column("recirc dial 1 \t\t\t\t\t\t\t\t\t\t\t 6.14[BPK] 7.35") == "recirc dial 1"
    assert hh.strip_version_column("ancillary value is 0.25") == "ancillary value is 0.25"


HARDWARE_PROVED_MATRIX_IDS = {
    6: "idPrio", 16: "idCompOpt", 39: "idPoly", 40: "idBendRange", 44: "idMiddleC",
    46: "idMonoFunc", 48: "idMonoInt", 52: "idPedal1", 53: "idPedal2",
    59: "idCfgOut", 62: "idReciType",
}


@pytest.mark.parametrize(("number", "name"), sorted(HARDWARE_PROVED_MATRIX_IDS.items()))
def test_a_matrix_id_proved_on_hardware_parses_where_it_was_proved(header, number, name):
    assert header.value(name) == number
    assert header.entry(name).section == "s_Mat_Poke id Assignments"
    assert header.entry(name).parent is None


FORMULA_ANCHORS = [(38, "idFormOp", 3, "fPairMul"), (39, "idBlend", 3, "psMacro"),
                   (40, "idSgW", 0, "wSgConstant"), (41, "idMultW", 3, "m1p0"),
                   (55, "idTransY", 0, "yzLinear"), (66, "idScaleW", 1, "wMacro"),
                   (85, "idTransX", 1, "xKHz"), (100, "idAncOp2", 0, "aMul"),
                   (7, "idAncDom", 0, "aWXYZ"), (8, "idAncLookup", 0, "aLookNo")]
MATRIX_ANCHORS = [(1, "idSplitMode", 0, "SplitOff"), (2, "idNoteMode", 0, "MStatic"),
                  (4, "idReciCol2", 6, "rMix"), (6, "idPrio", 0, "LRU"),
                  (10, "idRoundMode", 0, "rNormal"), (12, "idAction", 0, "ActnMiniClassic"),
                  (13, "idAes3", 0, "AES96k"), (16, "idCompOpt", 0, "masComp"),
                  (46, "idMonoFunc", 0, "MonoPortZ"), (62, "idReciType", 0, "R_shortRev"),
                  (76, "idOscFilTyp5", 19, "LPladder"), (104, "idSgTyp5", 3, "dualSG"),
                  (106, "idRowTyp1", 0, "rt1Aud"), (107, "idRowTyp2", 4, "rt2AudTap")]


@pytest.mark.parametrize(("number", "name", "value", "word"), FORMULA_ANCHORS + MATRIX_ANCHORS)
def test_a_vocabulary_anchor_parses_where_it_was_read(header, number, name, value, word):
    """`fat model d` reports idOscFilTyp4 = 5 and `the analog` 17: LP and GDEL,
    a low-pass filter and a granulate delay in presets named for an analogue
    synth and a pitch-shifter (docs/WHAT_IS_ADJUSTABLE.md §4.2)."""
    assert header.value(name) == number
    vocab = header.vocabulary(name)
    assert vocab is not None and vocab[value] == word


# ── The tripwires ───────────────────────────────────────────────────────────

def test_the_derived_file_is_ignored_and_never_tracked():
    rel = "osmose/wire/haken-header.json"
    ignored = subprocess.run(["git", "check-ignore", "-q", rel], cwd=ROOT, check=False)
    assert ignored.returncode == 0, f"{rel} is not gitignored"
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", rel],
                             capture_output=True, cwd=ROOT, check=False)
    assert tracked.returncode != 0, f"{rel} is TRACKED — it is Haken's text; remove it from the index"
