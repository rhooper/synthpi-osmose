################################################################################
# test_rows.py — the derivation both surfaces share, and the shortcut in it.
#
# `rows.py` is the one copy of the label priority, the algorithm-dependent
# category and the unused rule. `Params.pageModel` and `Params.detailModel`
# both go through it, so a difference here is a difference between the two
# surfaces — which the Stage B screenshot gate would report as a rendering
# fault and send somebody into the QML.
################################################################################

import dataclasses

import pytest

from osmose.qt import rows


@pytest.fixture
def deriver(param_map):
    return rows.Deriver(param_map)


def test_with_value_copies_every_field(param_map, deriver):
    """The promise `Row.with_value` makes in place of `dataclasses.replace`.

    It constructs POSITIONALLY, because `replace` walks the fields with
    `getattr` and cost a fifth of the whole seed on the Pi. The price of that is
    a hard-coded field order, and a field added to `Row` and forgotten there
    would be silently dropped — an `options` list that vanished the moment a
    value moved, say. This is what makes that impossible rather than unlikely.
    """
    original = deriver.row(param_map.params[0])
    moved = original.with_value(original.value + 1)

    assert moved.value == original.value + 1
    for field in dataclasses.fields(rows.Row):
        if field.name == "value":
            continue
        assert getattr(moved, field.name) == getattr(original, field.name), \
            f"with_value dropped {field.name}"


def test_with_value_leaves_the_original_alone(param_map, deriver):
    """A `Row` is frozen and handed straight to `data()`; a shortcut that
    mutated in place would change a row Qt had already been told about."""
    original = deriver.row(param_map.params[0])
    before = dataclasses.asdict(original)
    original.with_value(original.value + 1)
    assert dataclasses.asdict(original) == before


def test_a_macro_with_no_name_from_the_preset_stays_coral(param_map, deriver):
    """The map's own macro labels are roman numerals, which say nothing to
    group by. Nothing should look broken when there is nothing to know."""
    macros = [p for p in param_map.params if p.category == "macro"]
    assert macros, "the map has no macros; this test cannot say anything"
    assert deriver.row(macros[0]).category == "macro"


def test_a_named_macro_takes_its_family_from_the_name(param_map, deriver):
    macros = [p for p in param_map.params if p.category == "macro"]
    deriver.labels = {macros[0].id: "cutoff"}
    row = deriver.row(macros[0])
    assert row.label == "cutoff"
    assert row.category == "filter"


def test_a_positional_dial_is_named_by_the_algorithm(param_map, deriver):
    """CC 20-23, 95 and 96 are POSITIONAL: the same dial is "diffuse" for a
    reverb and "depth" for a mod delay. "Dial 1" is accurate and useless."""
    dials = [p for p in param_map.params if p.dial == 1]
    assert dials, "the map has no positional dials"
    names = set()
    for algorithm in param_map.fx_algorithms:
        deriver.values["fx_algorithm"] = algorithm.reci_type
        names.add(deriver.row(dials[0]).label)
    assert len(names) > 1


def test_an_algorithm_with_fewer_dials_marks_the_rest_unused(param_map, deriver):
    by_dials = sorted(param_map.fx_algorithms, key=lambda a: len(a.dials))
    fewest, most = by_dials[0], by_dials[-1]
    dials = [p for p in param_map.params if p.dial is not None]

    deriver.values["fx_algorithm"] = most.reci_type
    wide = sum(1 for p in dials if not deriver.is_unused(p))
    deriver.values["fx_algorithm"] = fewest.reci_type
    narrow = sum(1 for p in dials if not deriver.is_unused(p))
    assert narrow < wide


def test_the_influencer_set_is_computed_not_guessed(param_map, deriver):
    """Everything whose value renames or disables ANOTHER control. Walked once
    so `setValue` does not walk the map on every drag frame."""
    influencers = deriver.influencers()
    assert "fx_algorithm" in influencers
    for param in param_map.params:
        for condition in (param.alt_label, param.unused_when):
            if condition is not None:
                assert condition.when in influencers
