################################################################################
# test_macro_meaning.py — macro names to colour families.
#
# The mapping is built from the real library's vocabulary (3,421 named macros,
# 487 distinct names), so these tests pin the names that actually carry the
# weight — `body` alone is 210 of them — plus the compound-name order traps
# that would silently reassign a family if the rule order drifted.
################################################################################

import pytest

from osmose.core import macro_meaning

# ── The vocabulary that matters, by evidence ──────────────────────────────────

@pytest.mark.parametrize("label, family", [
    # The heaviest names in the library, one per family.
    ("body", "shaping"),          # 210 uses — the most common macro name of all
    ("timbre", "tone"),           # 196
    ("cutoff", "filter"),         # 174
    ("release", "envelope"),      # 173
    ("resonance", "filter"),      # 156
    ("modulation", "depth"),      # 134
    ("delay", "time"),            # 96
    ("vibrato", "depth"),         # 94
    ("structure", "shaping"),     # 77
    ("drive", "character"),       # 53
    ("sub", "shaping"),           # 52 — a sub-oscillator is construction
    ("detune", "pitch"),          # 48
    ("noise", "character"),       # 37
    ("mute", "level"),            # 33
    ("breath", "character"),      # 26 — excitation noise, not spectrum
    ("layer", "mix"),             # 24
    ("tape", "character"),        # 16
    ("speed", "time"),            # 34
    ("brighness", "tone"),        # 5 — the factory library really spells it so
])
def test_the_common_vocabulary_lands_where_measured(label, family):
    assert macro_meaning.category_for(label) == family


def test_fm_splits_by_what_the_knob_does():
    """`fmAmt` is modulation depth; `fmRatio` is a pitch relationship. One
    'FM colour' would hide exactly the distinction a player uses them by."""
    assert macro_meaning.category_for("fmAmt") == "depth"
    assert macro_meaning.category_for("fmRatio") == "pitch"


@pytest.mark.parametrize("label, family", [
    # Compound names whose family depends on RULE ORDER. Each of these was
    # chosen because two rules match and the earlier one must win.
    ("envTime", "envelope"),      # env before time
    ("filterEnv", "envelope"),    # env before filter
    ("delayFB", "time"),          # delay before feedback
    ("modDelay", "time"),         # delay before mod
    ("vibratoRate", "depth"),     # vibrato before rate
    ("filterReso", "filter"),
    ("pitchEnv", "envelope"),
    ("layerSpeed", "time"),       # speed before layer
    ("stringsNoise", "character"),  # noise, not `ring`-in-`strings`
])
def test_compound_names_resolve_by_rule_order(label, family):
    assert macro_meaning.category_for(label) == family


def test_case_and_aftertouch_prefixes_cost_nothing():
    """The device's own casings, and the AT prefix falling through to what
    the aftertouch modulates."""
    assert macro_meaning.category_for("FMamt") == "depth"
    assert macro_meaning.category_for("EnvTime") == "envelope"
    assert macro_meaning.category_for("ATvibrato") == "depth"
    assert macro_meaning.category_for("ATspeed") == "time"


def test_unrecognised_names_stay_macro():
    """The fallback is the coral the row always wore — deliberate, not broken.
    These are real one-off names from the library."""
    for label in ("5to10volt", "minMaj", "speakers", "delta", "medium", ""):
        assert macro_meaning.category_for(label) == "macro"
    assert macro_meaning.category_for(None) == "macro"


def test_every_word_resolves_to_ITS_OWN_family_and_not_merely_to_some_family():
    """IT USED TO ASSERT `in FAMILIES`, WHICH IS TRUE BY CONSTRUCTION.

    `FAMILIES` is built as `frozenset(category for category, _ in RULES) |
    {"macro"}` — derived from the very table the test iterates — so
    `category_for(word) in FAMILIES` cannot fail for any word in `RULES`
    whatever the matcher does. MEASURED 2026-08-03: a rule added naming a
    family no `Theme.qml` hue table knows, which is precisely the failure the
    old docstring claimed to prevent, and it PASSED.

    Two things follow, and they go to two different places.

    The hue contract — *"anything else coming out of `category_for` would
    render in the fallback silently"* — is real and is enforced by
    `tests/test_design.py::test_every_macro_family_and_control_category_has_a
    _hue`, which compares `FAMILIES` against the generated table rather than
    against itself. That is where it belongs and it is why this test is not
    simply deleted: the claim survives, one file over, in the test that can
    actually make it.

    What is left here is the thing only this file can ask: does the MATCHER
    resolve each word to the family that declared it? That is not circular,
    because `RULES` is ordered and an earlier rule can shadow a later one's
    word — a real fault, invisible to the old form (the shadowing category is
    also in `FAMILIES`), and it renders a recognised macro in a neighbouring
    hue rather than in the fallback, which reads as a design choice.
    """
    shadowed = []
    for family, words in macro_meaning.RULES:
        for word in words:
            got = macro_meaning.category_for(word)
            if got != family:
                shadowed.append(f"{word!r}: declared {family}, resolves {got}")
    assert not shadowed, (
        "a word is claimed by an earlier rule than the one that declares it, "
        "so its macro wears a neighbouring hue and nothing looks wrong:\n  "
        + "\n  ".join(shadowed))

