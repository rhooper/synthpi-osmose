################################################################################
# test_loader.py — the parameter map is edited by hand, so the loader must
# fail loudly and specifically. These pin the real osmose.yaml and each
# validation rule.
################################################################################

import textwrap

import pytest

from osmose.params import loader
from osmose.params.loader import ParamMapError


def write(tmp_path, body):
    path = tmp_path / "p.yaml"
    path.write_text(textwrap.dedent(body))
    return path


MINIMAL = """
    meta: { cc_channel: 1, config_channel: 16 }
    pages:
      - { id: macros, label: Macros, persistent: true }
      - { id: fx, label: FX }
    params:
      - { id: m1, label: Macro 1, page: macros, widget: fader, tier: A,
          midi: { kind: cc, cc: 12 } }
"""


# ── The real map ──────────────────────────────────────────────────────────────

def test_shipped_map_loads():
    pm = loader.load()
    assert pm.by_id("macro_1").midi.cc == 12
    assert pm.by_id("macro_6").midi.cc == 17


def test_shipped_map_has_exactly_one_persistent_page():
    pm = loader.load()
    assert pm.persistent_page.id == "macros"
    assert "macros" not in {p.id for p in pm.tab_pages}


def test_shipped_map_tier_a_params_are_all_documented_ccs():
    """Every tier-A entry must be a CC on channel 1 — that is what 'documented' means.

    The count is asserted because every assertion below it is under an `if`,
    and a map with no tier-A entries would satisfy all of them. 17 of 35 today,
    so this is a pin rather than a live risk — but it is the same shape as the
    two `matrix_view` split guards, and cheaper to write than to diagnose.
    """
    documented = {12, 13, 14, 15, 16, 17, 18, 20, 21, 22, 23, 24, 26, 64, 66, 69, 83, 84, 85, 93}
    tier_a = [p for p in loader.load().params if p.tier == "A"]
    assert len(tier_a) > 10, (
        f"only {len(tier_a)} tier-A parameter(s) — the assertions below hold "
        f"over whatever this list contains, including nothing")
    for p in tier_a:
        assert p.midi.kind == "cc", f"{p.id} is tier A but not a CC"
        assert p.midi.channel == 1, f"{p.id} is tier A but not on channel 1"
        assert p.midi.cc in documented, f"{p.id} uses undocumented CC {p.midi.cc}"


def test_shipped_map_marks_unproven_params_provisional():
    pm = loader.load()
    # CC 90/91/92 are in HakenMidi.h but absent from Expressive E's list.
    for pid in ("comp_threshold", "comp_attack", "comp_ratio", "output_stage", "fx_algorithm"):
        assert pm.by_id(pid).provisional, f"{pid} must be tier B until probed"


def test_pokes_go_to_channel_16():
    """The count is asserted for the reason given in the tier-A test above:
    both assertions are under an `if`, and no pokes at all satisfies them."""
    pokes = [p for p in loader.load().params if p.midi.kind == "poke"]
    assert len(pokes) > 5, (
        f"only {len(pokes)} poke(s) in the shipped map — the assertions below "
        f"hold over an empty list just as happily")
    for p in pokes:
        assert p.midi.channel == 16, f"{p.id} pokes off channel 16"
        assert p.midi.stream == 20, f"{p.id} uses an unexpected stream"


def test_fx_algorithm_options_come_from_the_algorithm_table():
    pm = loader.load()
    options = {o.id: o.value for o in pm.by_id("fx_algorithm").options}
    # reci_type values per HakenMidi.h.
    assert options["short_reverb"] == 0
    assert options["long_reverb"] == 6
    assert options["analog_echo"] == 3


# ── Filtering unproven parameters ─────────────────────────────────────────────

def test_confirmed_none_keeps_everything():
    assert any(p.provisional for p in loader.load(confirmed=None).params)


def test_confirmed_set_drops_unconfirmed_tier_b():
    pm = loader.load(confirmed={"output_stage"})
    ids = {p.id for p in pm.params}
    assert "output_stage" in ids           # probed, so it stays
    assert "comp_threshold" not in ids     # not probed, so it goes
    assert "macro_1" in ids                # tier A is never filtered


# ── Validation ────────────────────────────────────────────────────────────────

def test_accepts_minimal_map(tmp_path):
    assert len(loader.load(write(tmp_path, MINIMAL)).params) == 1


def test_rejects_duplicate_ids(tmp_path):
    path = write(tmp_path, MINIMAL + """
      - { id: m1, page: fx, widget: fader, tier: A, midi: { kind: cc, cc: 20 } }
    """)
    with pytest.raises(ParamMapError, match="duplicate parameter id 'm1'"):
        loader.load(path)


def test_rejects_unknown_page(tmp_path):
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: nope, widget: fader, tier: A, midi: { kind: cc, cc: 20 } }
    """)
    with pytest.raises(ParamMapError, match="unknown page 'nope'"):
        loader.load(path)


def test_rejects_tier_c(tmp_path):
    """Tier C is unreachable over MIDI; putting one in the map is a category error."""
    path = write(tmp_path, MINIMAL + """
      - { id: arp, page: fx, widget: fader, tier: C, midi: { kind: cc, cc: 20 } }
    """)
    with pytest.raises(ParamMapError, match="Tier C is unreachable"):
        loader.load(path)


def test_scope_defaults_to_preset(tmp_path):
    """A param that says nothing about scope is something a preset load sets."""
    assert loader.load(write(tmp_path, MINIMAL)).params[0].scope == "preset"


def test_an_unknown_scope_is_refused(tmp_path):
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: fader, tier: A, scope: global,
          midi: { kind: cc, cc: 20 } }
    """)
    with pytest.raises(ParamMapError, match="m2.*scope 'global'"):
        loader.load(path)


def test_the_instrument_wide_params_are_marked():
    marked = {p.id for p in loader.load().params if p.scope == "instrument"}
    assert {"headphone_level", "preserve_bend", "preserve_pedals"} <= marked


def test_scope_is_only_ever_one_of_the_two_named():
    assert loader.VALID_SCOPES == frozenset({"preset", "instrument"})
    assert {p.scope for p in loader.load().params} <= loader.VALID_SCOPES


def test_rejects_unknown_widget(tmp_path):
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: hologram, tier: A, midi: { kind: cc, cc: 20 } }
    """)
    with pytest.raises(ParamMapError, match="unknown widget 'hologram'"):
        loader.load(path)


def test_rejects_out_of_range_cc(tmp_path):
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: fader, tier: A, midi: { kind: cc, cc: 200 } }
    """)
    with pytest.raises(ParamMapError, match="cc 200 out of range"):
        loader.load(path)


def test_rejects_default_outside_range(tmp_path):
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: fader, tier: A, midi: { kind: cc, cc: 20 },
          range: [0, 10], default: 99 }
    """)
    with pytest.raises(ParamMapError, match=r"default 99 outside range \[0, 10\]"):
        loader.load(path)


def test_rejects_poke_missing_stream(tmp_path):
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: segmented, tier: B, midi: { kind: poke, poke_id: 16 },
          options: [{id: a, value: 0}, {id: b, value: 1}] }
    """)
    with pytest.raises(ParamMapError, match="needs `stream`"):
        loader.load(path)


def test_rejects_segmented_without_options(tmp_path):
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: segmented, tier: A, midi: { kind: cc, cc: 20 } }
    """)
    with pytest.raises(ParamMapError, match="needs `options`"):
        loader.load(path)


################################################################################
# `widget: toggle` — a segmented control's data, drawn as one square
################################################################################

def test_accepts_toggle_with_exactly_two_options(tmp_path):
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: toggle, tier: A, midi: { kind: cc, cc: 20 },
          options: [{id: a, label: A, value: 0}, {id: b, label: B, value: 1}] }
    """)
    param = loader.load(path).by_id("m2")
    assert param.widget == "toggle"
    assert [o.id for o in param.options] == ["a", "b"]


def test_rejects_toggle_without_options(tmp_path):
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: toggle, tier: A, midi: { kind: cc, cc: 20 } }
    """)
    with pytest.raises(ParamMapError, match="needs `options`"):
        loader.load(path)


def test_rejects_toggle_with_one_option(tmp_path):
    """One option is not a choice — there is nothing to toggle TO."""
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: toggle, tier: A, midi: { kind: cc, cc: 20 },
          options: [{id: a, label: A, value: 0}] }
    """)
    with pytest.raises(ParamMapError, match="EXACTLY two options, got 1"):
        loader.load(path)


def test_rejects_toggle_with_three_options(tmp_path):
    """A third option has nowhere to be drawn on one square."""
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: toggle, tier: A, midi: { kind: cc, cc: 20 },
          options: [{id: a, label: A, value: 0}, {id: b, label: B, value: 1},
                    {id: c, label: C, value: 2}] }
    """)
    with pytest.raises(ParamMapError, match="EXACTLY two options, got 3"):
        loader.load(path)


def test_toggle_takes_its_default_from_the_first_option_like_segmented(tmp_path):
    """The SAME rule `segmented` uses — falling back to the midpoint of the
    range would give a value neither option names, and nothing would render
    as selected until the device happened to seed it."""
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: toggle, tier: A, midi: { kind: cc, cc: 20 },
          options: [{id: a, label: A, value: 40}, {id: b, label: B, value: 90}] }
    """)
    param = loader.load(path).by_id("m2")
    assert param.default == 40


def test_rejects_two_persistent_pages(tmp_path):
    path = write(tmp_path, """
        pages:
          - { id: a, persistent: true }
          - { id: b, persistent: true }
        params:
          - { id: x, page: a, widget: fader, tier: A, midi: { kind: cc, cc: 12 } }
    """)
    with pytest.raises(ParamMapError, match="only one page may be persistent"):
        loader.load(path)


def test_reports_missing_file_clearly(tmp_path):
    with pytest.raises(ParamMapError, match="parameter map not found"):
        loader.load(tmp_path / "absent.yaml")


# ── Confirmed tier-B parameters are promoted, not merely shown ────────────────

def test_confirmed_tier_b_stops_being_provisional():
    """Once a control has been heard to work it has earned normal standing;
    leaving it hatched would misreport what we know."""
    pm = loader.load(confirmed={"output_stage", "comp_threshold"})
    assert pm.by_id("output_stage").provisional is False
    assert pm.by_id("output_stage").confirmed is True


def test_unconfirmed_tier_b_is_dropped_not_hatched():
    pm = loader.load(confirmed={"output_stage"})
    with pytest.raises(KeyError):
        pm.by_id("comp_threshold")


def test_tier_a_is_never_provisional_and_never_filtered():
    pm = loader.load(confirmed=set())
    assert pm.by_id("macro_1").provisional is False
    assert pm.by_id("eq_tilt").provisional is False


def test_without_probe_results_tier_b_shows_hatched():
    """The honest default on a machine with no hardware to probe against."""
    pm = loader.load(confirmed=None)
    assert pm.by_id("comp_threshold").provisional is True


def test_shipped_probe_results_promote_every_entry():
    """The committed results must name parameters that actually exist.

    Read from beside osmose.yaml rather than from the repo root, which is where
    v1 kept it. It is package DATA — the answers a person gave by ear, about
    the parameter map it sits next to — and a file the loader's own package
    ships is one that survives being installed.
    """
    from pathlib import Path

    import yaml

    path = Path(loader.__file__).with_name("probe_results.yaml")
    data = yaml.safe_load(path.read_text())
    ids = {k for k, v in data["confirmed"].items() if v}

    pm = loader.load(confirmed=ids)
    for param_id in ids:
        assert pm.by_id(param_id).confirmed is True, f"{param_id} not promoted"
        assert pm.by_id(param_id).provisional is False


################################################################################
# CC 9 is ccMonoSwitch, and the two halves of the mono feature
#
# The map called CC 9 `pressure_glide` until 2026-08-02, and the Playing page
# drew it under that name. Two independent lines say it is Haken's
# `ccMonoSwitch` — the vendor's shipped header, and the behaviour of 529
# factory presets (docs/HAKEN_ARCHIVE_CORPUS.md §3). A control whose NAME is
# wrong is worse than one that is missing, because a reader trusts it, so these
# pin the name rather than only the wiring.
#
# THE RENAME CROSSES THREE FILES AND ONLY ONE OF THEM RAISES. osmose.yaml holds
# the id; probe_results.yaml holds it twice (repo root and beside osmose.yaml)
# and a stale key there does not raise — the tier-B control is DROPPED from the
# surface instead. `test_shipped_probe_results_promote_every_entry` is the one
# that fails on it, and it reads the package copy only.
################################################################################


def test_cc_9_is_the_mono_switch_and_not_pressure_glide():
    pm = loader.load(confirmed=None)
    param = pm.by_id("mono_switch")
    assert param.midi.kind == "cc" and param.midi.cc == 9
    with pytest.raises(KeyError):
        pm.by_id("pressure_glide")


def test_the_mono_switch_is_drawn_as_a_switch():
    """A switch, not an amount — which is what the corpus proved it is.

    529 factory presets set CC 9 to two values and no others, so a continuous
    widget here would be inviting a value the instrument does not use. The
    category rides with it: every mode selector on this surface is `routing`.

    `toggle`, not `segmented`, as of 2026-08-06: the Playing/Voice merge asked
    for this one to compact from a two-slot scale to one square, and a toggle
    is still a two-option switch under the hood — the assertions below about
    the CATEGORY and the OPTIONS are unchanged by which widget draws them.
    """
    param = loader.load(confirmed=None).by_id("mono_switch")
    assert param.widget == "toggle"
    assert param.category == "routing"
    assert [o.value for o in param.options] == [0, 127]


def test_the_output_levels_are_GLOBAL_and_the_corpus_says_so():
    """CC 67 and CC 68 are `(for OS)` in the header, and constant on the wire.

    Every OTHER parameter this map declares takes several values across the
    ten committed configuration dumps. These two do not move at all, over six
    different presets — which is what an output-hardware setting looks like
    from the outside, and it agrees with the two negatives that cannot be
    tested here: neither appears in any of Haken's 529 factory archives, and
    the Haken Editor has no control for either.

    The point of pinning it is the DEFAULT. `line_level` shipped 73 where the
    instrument reports 76, and nothing anywhere noticed, because a default is
    only what the knob draws in the ~1.4 s before the device answers. A
    parameter whose value never varies is one whose default is the only number
    a reader ever sees on it, so it is the one that most needs to be right.
    """
    from .corpus import bursts, scenarios

    pm = loader.load(confirmed=None)
    seen: dict[int, set[int]] = {67: set(), 68: set()}
    for name in scenarios():
        for burst in bursts(name):
            if not burst.dump.matrix:          # announcements carry no config
                continue
            for cc, values in seen.items():
                if cc in burst.dump.ch1_cc:
                    values.add(burst.dump.ch1_cc[cc])

    assert seen[67] == {39}, f"cc 67 is not constant across the corpus: {seen[67]}"
    assert seen[68] == {76}, f"cc 68 is not constant across the corpus: {seen[68]}"
    assert pm.by_id("headphone_level").default == 39
    assert pm.by_id("line_level").default == 76

    # ...and the comparison is REAL: a neighbouring level that is preset data
    # does vary, so "constant" above is a property of these two and not of the
    # way the corpus was read.
    moved = set()
    for name in scenarios():
        for burst in bursts(name):
            if burst.dump.matrix and 18 in burst.dump.ch1_cc:
                moved.add(burst.dump.ch1_cc[18])
    assert len(moved) > 1, (
        "postgain is constant too — this test is measuring the reader, not "
        "the instrument")


def test_the_mono_interval_sits_beside_the_switch_that_enables_it():
    """`ccMonoSwitch` "enables mono interval" — so they are one feature.

    Adjacency is the whole point of the pairing and nothing else asserts it:
    the page's order is the order of the entries in osmose.yaml, and a control
    inserted between them would read as two unrelated things.
    """
    pm = loader.load(confirmed=None)
    interval = pm.by_id("mono_interval")
    assert interval.midi.kind == "poke" and interval.midi.poke_id == 48
    with pytest.raises(KeyError):
        pm.by_id("glide_interval")

    playing = [p.id for p in pm.params if p.page == "playing"]
    assert playing.index("mono_interval") == playing.index("mono_switch") + 1


################################################################################
# `matches` — what a device value SELECTS, as against what a tap WRITES
#
# The rule exists because 42 of the 133 vendor presets that set CC 9 hold a
# value neither declared option names, and `ScaleSelect` bracketed the first
# option for all of them. The alternative rules — `nonzero`, a range — would
# have covered the four stragglers (8, 60, 64) as well, and the corpus says
# those four state no mono interval at all where 126 of the other 129 do. So
# an option names the values there is evidence for and nothing else.
################################################################################

def test_an_option_matches_only_its_own_value_by_default():
    off = loader.load(confirmed=None).by_id("mono_switch").options[0]
    assert off.selects(0)
    assert not off.selects(1)
    assert not off.selects(127)


def test_the_mono_switch_reads_1_as_ON():
    """38 of the 133 factory presets that set CC 9 hold 1, and 36 of those 38
    also state a musical mono interval — which is the switch's documented job.
    `fat model d` clinches it: the vendor archive says 127 and this
    instrument's own dump of the same preset says 1, with `idMonoInt` 12 in
    both and every other field byte-identical.
    """
    on = loader.load(confirmed=None).by_id("mono_switch").options[1]
    assert on.id == "on"
    assert on.value == 127, "127 is what a tap must WRITE — the probed value"
    assert on.selects(1) and on.selects(127)


def test_the_mono_switch_leaves_the_four_stragglers_UNNAMED():
    """8, 60 and 64 occur in four factory presets and none of the four states a
    mono interval. A `nonzero` rule would have drawn all four as On.
    """
    param = loader.load(confirmed=None).by_id("mono_switch")
    for value in (8, 60, 64):
        assert not any(o.selects(value) for o in param.options), (
            f"CC 9 = {value} is not evidence of anything and must stay unnamed")


def test_rejects_matches_that_is_not_a_list(tmp_path):
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: segmented, tier: A, midi: { kind: cc, cc: 20 },
          options: [{id: a, value: 0}, {id: b, value: 127, matches: 1}] }
    """)
    with pytest.raises(ParamMapError, match="`matches` must be a list"):
        loader.load(path)


def test_rejects_an_unknown_key_on_an_option(tmp_path):
    """A misspelt key used to be IGNORED, which is a control that silently
    keeps whatever fault the key was written to fix."""
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: segmented, tier: A, midi: { kind: cc, cc: 20 },
          options: [{id: a, value: 0}, {id: b, value: 127, mathces: [1]}] }
    """)
    with pytest.raises(ParamMapError, match="unknown key"):
        loader.load(path)


def test_rejects_a_value_claimed_by_two_options(tmp_path):
    """Every reader takes the FIRST match, so the second option would be
    unreachable by reading and nothing else would say so."""
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: segmented, tier: A, midi: { kind: cc, cc: 20 },
          options: [{id: a, value: 0, matches: [1]}, {id: b, value: 1}] }
    """)
    with pytest.raises(ParamMapError, match="claimed by both"):
        loader.load(path)


def test_rejects_an_option_matching_its_own_value(tmp_path):
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: segmented, tier: A, midi: { kind: cc, cc: 20 },
          options: [{id: a, value: 0}, {id: b, value: 127, matches: [127]}] }
    """)
    with pytest.raises(ParamMapError, match="lists its own value"):
        loader.load(path)


def test_rejects_a_match_outside_the_parameters_range(tmp_path):
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: segmented, tier: A, midi: { kind: cc, cc: 20 },
          range: [0, 10], default: 0,
          options: [{id: a, value: 0}, {id: b, value: 1, matches: [99]}] }
    """)
    with pytest.raises(ParamMapError, match=r"outside the parameter's range"):
        loader.load(path)


def test_rejects_an_option_id_yaml_read_as_a_boolean(tmp_path):
    """`id: on` is `True` in YAML 1.1, and `mono_switch` shipped that way.

    It never failed because nothing named those ids. The next `alt_label:
    { when: x, is: on }` would have compared the string "on" against `True`
    and been false for ever, with no error anywhere.
    """
    path = write(tmp_path, MINIMAL + """
      - { id: m2, page: fx, widget: segmented, tier: A, midi: { kind: cc, cc: 20 },
          options: [{id: off, value: 0}, {id: on, value: 127}] }
    """)
    with pytest.raises(ParamMapError, match="not a string"):
        loader.load(path)


def test_the_shipped_maps_option_ids_are_all_strings():
    for param in loader.load(confirmed=None).params:
        for option in param.options:
            assert isinstance(option.id, str), f"{param.id}: option id {option.id!r}"
            assert isinstance(option.label, str), f"{param.id}: label {option.label!r}"


################################################################################
# 14-bit parameters — the declaration, and what it refuses
################################################################################

def test_FINE_MAX_is_127_shifted_and_the_two_layers_agree():
    """`params/` may not import `wire/` — `tests/test_layering.py` enforces it —
    so the constant is restated in the loader and pinned here.

    IT IS 16256 AND NOT 16383, which is the thing that goes wrong. The fraction
    REFINES a 7-bit value rather than extending its range: `value14 = (msb << 7)
    | lsb` with msb at 127 and lsb at 0 is 16256, and a stream carrying no
    fractions therefore reads exactly `value / 127`. A control declared 0..16383
    would be unreachable in its top 127 counts and would read ~1% low against
    the instrument's own idea of full scale.
    """
    from osmose.params.loader import haken_fine_max
    from osmose.wire.haken import FINE_MAX

    assert haken_fine_max() == FINE_MAX == 127 << 7 == 16256


def test_the_six_macros_are_14_bit_and_nothing_else_is(param_map):
    """Only macros i..vi and m7..m90, and `ccJack1`/`ccJack2`, have a 14-bit
    form at all — the header annotates those *"0..1 14' (with ccFracIM48)"* and
    nothing else on channel 1 carries it. The FX dials, the EQ and the gains
    take no prefix."""
    fine = {p.id for p in param_map.params if p.bits == 14}
    assert fine == {f"macro_{n}" for n in range(1, 7)}
    for p in param_map.params:
        if p.bits == 14:
            assert p.midi.lsb_cc == 86, f"{p.id} has the wrong prefix CC"
            assert (p.lo, p.hi) == (0, 16256), f"{p.id} is not full scale"
        else:
            assert p.midi.lsb_cc is None, f"{p.id} carries a prefix nothing sends"


def a_macro(tmp_path, midi, extra=""):
    """The minimal map with one knob, so a declaration can be refused alone."""
    return write(tmp_path, f"""
        meta: {{ cc_channel: 1, config_channel: 16 }}
        pages:
          - {{ id: macros, label: Macros, persistent: true }}
        params:
          - {{ id: x, label: X, page: macros, widget: knob, tier: A,
              midi: {{ {midi} }}{extra} }}
    """)


def test_14_bits_WITHOUT_a_prefix_cc_is_refused(tmp_path):
    """THE FAILURE WOULD BE SILENT, which is why the loader refuses it rather
    than defaulting: a 14-bit declaration with nowhere to put the low seven
    bits would send its top seven as an ordinary control change and look
    exactly like a control that worked — at 1/128 of the resolution the panel
    was drawing, with nothing anywhere saying so."""
    path = a_macro(tmp_path, "kind: cc, cc: 12",
                   ", bits: 14, range: [0, 16256], default: 0")
    with pytest.raises(ParamMapError, match="lsb_cc"):
        loader.load(path)


def test_a_prefix_cc_on_a_SEVEN_bit_parameter_is_refused(tmp_path):
    """Nothing would ever send it, so it is a declaration that reads as though
    it did something — the same argument the loader already makes about an
    unknown key on an option."""
    path = a_macro(tmp_path, "kind: cc, cc: 12, lsb_cc: 86",
                   ", range: [0, 127], default: 0")
    with pytest.raises(ParamMapError, match="lsb_cc"):
        loader.load(path)


def test_a_14_bit_range_above_FINE_MAX_is_refused(tmp_path):
    """0..16383 is the plausible wrong answer and it is unreachable at the top."""
    path = a_macro(tmp_path, "kind: cc, cc: 12, lsb_cc: 86",
                   ", bits: 14, range: [0, 16383], default: 0")
    with pytest.raises(ParamMapError, match="16256"):
        loader.load(path)


def test_the_prefix_may_not_be_the_control_itself(tmp_path):
    """`lsb_cc: 12` on CC 12 is one message sent twice, not a 14-bit write."""
    path = a_macro(tmp_path, "kind: cc, cc: 12, lsb_cc: 12",
                   ", bits: 14, range: [0, 16256], default: 0")
    with pytest.raises(ParamMapError, match="PREFIX"):
        loader.load(path)


################################################################################
# The preserve switches say how long they last
#
# A stream-20 poke writes RAM. Measured 2026-08-02 across three power cycles,
# the last one unplugged from the wall: a committed 0 survives, a committed 1
# survives (so 0 was not a power-on default), and a poke with NO COMMIT does
# not. All three runs were needed and none is redundant.
#
# The owner's decision, 2026-08-03: the setting is PER-SESSION by intent, and
# persisting one belongs to saving a user preset — which is not a capability
# yet. So the panel SAYS the scope rather than spending `ccTask` 8, which the
# header has writing globals, calibration, map and current preset to flash, takes the calibration
# and the tuning Map with it, and acknowledges nothing.
################################################################################

def test_both_preserve_switches_say_the_caveat_only_while_they_are_ON():
    """`alt_label` on ITSELF, which is what makes the warning conditional.

    Off, there is nothing to lose and the label stays clean. On, the player has
    asked the instrument to hold something it will drop at the next power cut,
    and that is the one state where the scope is worth saying.
    """
    pm = loader.load()
    for pid in ("preserve_bend", "preserve_pedals"):
        param = pm.by_id(pid)
        assert param.alt_label is not None, (
            f"{pid} does not say how long it lasts; a setting that is silently "
            f"gone at the next power cut is worse than one that says so")
        # ON ITSELF. The condition names this parameter, so the caveat tracks
        # the switch rather than something else on the page.
        assert param.alt_label.when == pid
        assert param.alt_label.is_ == "keep"
        assert "power off" in param.alt_label.label


def test_the_preserve_switches_are_still_OFF_by_default():
    """Turning one on stops every preset setting its own assignment, and 602 of
    the 609 placed presets do. That is the player's call, which is why it is a
    control rather than a side effect."""
    pm = loader.load()
    for pid in ("preserve_bend", "preserve_pedals"):
        param = pm.by_id(pid)
        assert param.default == 0
        assert param.options[0].id == "take", (
            "a discrete control (segmented or toggle) takes its default from "
            "the HEAD of the options list, so the first option is the default "
            "whatever `default` says")
