################################################################################
# test_gen_test_fixtures.py — the generated captures, proved against the spec
# that built them, and against a regeneration.
#
# TWO QUESTIONS, and a generator's `--check` answers only the second:
#
#   1. Does each capture DECODE to what the spec says was put in it? The
#      generator composes bytes with this project's own encoders and the suite
#      reads them back with `decode()`; if the two ever disagree, every test
#      downstream is testing a belief and not a wire. So: the name, the author,
#      the tags, the six labels, every patch point with its digits, every
#      stream-20 id, every macro, the formula block, the identity — read off
#      the bytes and compared with the spec, file by file.
#   2. Do the committed files still EQUAL what the generator produces today?
#      `--check` regenerates in memory and compares; a file somebody edited by
#      hand, or a generator change nobody re-ran, fails here rather than
#      quietly changing what the rest of the suite measures.
#
# "A GENERATOR'S --check IS ONLY A PROOF IF SOMETHING RUNS IT" — this file is
# what runs it.
################################################################################

import json
import subprocess
import sys
from pathlib import Path

import mido
import pytest

from osmose.core import patch_points
from osmose.wire.dump import decode

from . import corpus, synthetic

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
GENERATOR = ROOT / "scripts" / "gen_test_fixtures.py"

#: Every stream a configuration carries, as `decode()` reports them.
CONFIG_STREAMS = {0, 1, 5, 6, 12, 14, 15, 20}


def _messages(name: str) -> list[mido.Message]:
    return [mido.Message.from_bytes(bytes(b))
            for b in json.loads((FIXTURES / name).read_text())]


def _cells_of(spec: dict) -> dict:
    return {(c["row"], c["col"]): c for c in spec["cells"]}


# ── 1. The captures decode to the spec ───────────────────────────────────────

@pytest.mark.parametrize("file, key", [
    ("config-dump-alpha.json", "alpha"),
    ("config-dump-beta-formulas.json", "beta"),
    ("config-dump-full-alpha.json", "alpha"),
    ("config-dump-full-beta.json", "beta"),
])
def test_a_configuration_decodes_to_the_preset_the_spec_put_in_it(file, key):
    spec = synthetic.preset(key)
    dump = decode(_messages(file))

    assert dump.complete
    assert dump.preset_name == spec["name"]
    assert dump.control_text == spec["control_text"]
    assert dump.macro_names[0].startswith("i=" + spec["macro_names"][0])
    assert dump.identity == "firmware 10.52, Osmose"
    assert CONFIG_STREAMS <= dump.streams_seen

    assert dump.matrix == {int(k): v for k, v in spec["matrix"].items()}
    assert dump.macros == {int(k): v for k, v in spec["macros"].items()}
    assert all(dump.ch1_cc[int(cc)] == v for cc, v in spec["ch1"].items())

    wanted = _cells_of(spec)
    assert set(dump.cells) == set(wanted)
    for where, cell in dump.cells.items():
        want = wanted[where]
        assert (cell.value, cell.dec_hi, cell.dec_lo, cell.muted) == (
            want["value"], want["dec_hi"], want["dec_lo"], want["muted"]), where


def test_the_formula_block_decodes_keyed_by_its_selector():
    """Stream 19 arrives behind a `ccFormSel`, and the decoder files it
    under that selector — all 79 ids, exactly the spec's values."""
    spec = synthetic.preset("beta")
    dump = decode(_messages("config-dump-beta-formulas.json"))
    assert 19 in dump.streams_seen
    assert dump.formulas == {int(s): {int(k): v for k, v in block.items()}
                             for s, block in spec["formulas"].items()}
    assert len(dump.formulas[1]) == 79


def test_the_deep_captures_carry_one_block_per_formula_the_patch_uses():
    for file, key in (("config-dump-full-alpha.json", "alpha"),
                      ("config-dump-full-beta.json", "beta")):
        dump = decode(_messages(file))
        used = sorted({c.value for c in dump.cells.values() if 1 <= c.value <= 44})
        assert sorted(dump.formulas) == used, file
        assert all(len(block) == 79 for block in dump.formulas.values()), file


def test_the_announcement_carries_the_name_and_the_tags_and_nothing_else():
    spec = synthetic.preset("alpha")
    dump = decode(_messages("config-dump-alpha-announcement.json"))
    assert dump.preset_name == spec["name"]
    assert dump.control_text == spec["tags_text"]
    assert dump.streams_seen == {0, 1}
    assert not dump.cells and not dump.matrix
    assert dump.identity == ""
    assert set(dump.dsp_usage) == {1, 2, 3}
    assert dump.message_count < 50


def test_alpha_carries_the_recorded_gesture_and_nothing_else_does():
    """The one recorded input: 324 channel-2 messages of a key releasing,
    plus the device's own 16-message member-channel setup — and the decoder
    reads none of it as configuration."""
    finger = json.loads((FIXTURES / "gesture-key-release-haken.json").read_text())
    assert len(finger) == 324
    alpha = _messages("config-dump-alpha.json")
    on_two = [m for m in alpha if getattr(m, "channel", None) == 1]
    assert len(on_two) == len(finger) + 16
    assert [m for m in on_two if m.type == "note_off"], "the release is in it"
    assert not [m for m in _messages("config-dump-beta-formulas.json")
                if getattr(m, "channel", None) == 1
                and m.type != "control_change"], "beta has no finger"


def test_the_patches_have_the_shape_the_patch_tests_reason_about():
    """What `test_patch_points.py`, `test_ribbon.py` and the formula tests
    assert in detail, stated once here against the spec's own cells."""
    alpha = decode(_messages("config-dump-alpha.json")).cells
    assert len(alpha) == 25
    summary = patch_points.summary(alpha)
    assert (summary["rows"], summary["columns"]) == (8, 13)
    assert len(patch_points.chains(alpha)) == 11
    beta = decode(_messages("config-dump-beta-formulas.json")).cells
    assert sorted({c.value for c in beta.values() if 1 <= c.value <= 44}) == list(range(1, 12))


# ── The corpus ───────────────────────────────────────────────────────────────

def test_every_corpus_scenario_decodes_to_the_presets_the_spec_names():
    # THE COLLISION NAMES ONE PRESET, NOT TWO. Its first burst is delta's
    # configuration with gamma's announcement landing inside it, and stream 0
    # is last-wins — so the burst DECODES as gamma while describing delta's
    # patch, which is the whole fault the scenario exists to show.
    expected = {
        "recall-double-burst": ["gamma"],
        "poll-recall-collision": ["gamma"],
        "scan-segment-4-slots": ["gamma", "delta", "epsilon", "zeta"],
        "front-panel-change": ["eta"],
    }
    assert corpus.scenarios() == sorted(expected)
    for scenario, keys in expected.items():
        names = [b.dump.preset_name for b in corpus.substantial(scenario)
                 if b.dump.matrix]
        wanted = [synthetic.preset(k)["name"] for k in keys]
        assert sorted(set(names)) == sorted(wanted), scenario
        for burst in corpus.substantial(scenario):
            if burst.dump.matrix:
                assert CONFIG_STREAMS <= burst.dump.streams_seen, scenario


def test_the_library_has_the_shape_the_store_tests_measure():
    rows = json.loads((FIXTURES / "library-synthetic.json").read_text())
    placed = [r for r in rows["presets"] if r.get("bank") is not None]
    twins = [r for r in rows["presets"] if r.get("bank") is None]
    assert (len(placed), len(twins), len(rows["empty"])) == (609, 61, 31)
    lib = synthetic.library()
    names = {r["name"] for r in placed}
    assert {lib["fill"], lib["middle"], *lib["shortened"]} <= names
    assert all(t["name"] in names for t in twins)


# ── 2. The files equal a regeneration ────────────────────────────────────────

def test_the_committed_fixtures_equal_their_regeneration():
    """`--check`, run. A hand edit, or a generator change nobody re-ran,
    fails here — and says which file."""
    done = subprocess.run([sys.executable, str(GENERATOR), "--check"],
                          capture_output=True, text=True, cwd=ROOT, check=False)
    assert done.returncode == 0, (
        f"the generated fixtures are stale:\n{done.stdout}{done.stderr}\n"
        "Run: python3 scripts/gen_test_fixtures.py")
