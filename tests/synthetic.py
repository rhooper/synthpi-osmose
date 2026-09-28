################################################################################
# synthetic.py — the generated fixtures' SPEC, as something a test can read.
#
# `scripts/gen_test_fixtures.py` writes every invented value it used — names,
# authors, tags, macro labels, patch points, the library's designated rows —
# into `tests/fixtures/synthetic-spec.json` beside the captures it built from
# them. A test that needs "the fixture's author" reads it HERE rather than
# retyping it, so the one place a fixture value changes is the generator, and
# a test pinned to a value the generator no longer produces fails on the spec
# and not three files away.
#
# Read-only. `tests/test_gen_test_fixtures.py` is what proves the spec and the
# captures still agree with each other and with a regeneration.
################################################################################

import json
from functools import lru_cache
from pathlib import Path

SPEC = Path(__file__).resolve().parent / "fixtures" / "synthetic-spec.json"


@lru_cache(maxsize=1)
def spec() -> dict:
    return json.loads(SPEC.read_text())


def preset(key: str) -> dict:
    """One generated preset by its key: `alpha`, `beta`, `gamma` … `eta`."""
    return spec()["presets"][key]


def library() -> dict:
    """What the generated library's addressless twins do — see the generator."""
    return spec()["library"]
