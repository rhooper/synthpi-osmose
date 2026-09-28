################################################################################
# test_api_schema.py — the published schema and the server agree, field by field.
#
# `docs/api/osmose-control.schema.json` describes every line either end of the
# control socket may send. It is GENERATED from `osmose/control/protocol.py`'s
# verb table, because that table is what validates arguments at runtime and a
# schema written beside it by hand is a duplicate that drifts.
#
# ─── WHY `--check` ALONE IS NOT ENOUGH HERE ──────────────────────────────────
#
# `--check` proves the file matches what the generator produces TODAY. It says
# nothing about whether the generator still reads the table correctly — a
# generator that silently stopped emitting `enum`, or dropped every bound,
# would pass `--check` on the first run after the bug.
#
# So the tests below re-derive the same facts from `protocol.VERBS` by a
# different route and compare. Two independent readings of one table is the
# only thing that catches a generator being confidently wrong.
#
# ─── THERE IS NO VALIDATOR HERE, DELIBERATELY ────────────────────────────────
#
# `jsonschema` is not a dependency and this does not justify making one: the
# schema is a document for other people's tools, and what this project needs to
# know is that it TELLS THE TRUTH ABOUT THE SERVER. Correspondence is the
# stronger check anyway — a validator would only prove the schema is well
# formed, which a generator emitting `{}` also manages.
################################################################################

import json
import subprocess
import sys
from pathlib import Path

import pytest

from osmose.control import protocol

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "gen_api_schema.py"
DOC = ROOT / "docs" / "api" / "osmose-control.schema.json"


@pytest.fixture(scope="module")
def schema():
    return json.loads(DOC.read_text())


def defs(schema, name):
    return schema["$defs"][name]


# ── The generator's own gate, run rather than trusted ───────────────────────

def test_the_published_schema_is_current():
    """A generator's `--check` is only a proof if something runs it —
    `gen_hues.py` and `ascii_vendor.py` are the precedents, and the one that
    was NOT run had its test deleted while five files still named it."""
    done = subprocess.run([sys.executable, str(TOOL), "--check"],
                          capture_output=True, text=True, cwd=ROOT, check=False)
    assert done.returncode == 0, (
        f"run scripts/gen_api_schema.py\n{done.stdout}{done.stderr}")


def test_it_is_valid_json_and_declares_its_dialect(schema):
    assert schema["$schema"].endswith("2020-12/schema")
    assert schema["x-protocol-version"] == protocol.PROTOCOL_VERSION


# ── Correspondence: the schema says what the server does ────────────────────

def test_every_verb_has_a_request_schema(schema):
    """A verb missing from the document is one a client cannot discover, and
    the failure is silent — the server answers it perfectly."""
    documented = {k[len("request."):] for k in schema["$defs"]
                  if k.startswith("request.")}
    assert documented == set(protocol.VERBS)


@pytest.mark.parametrize("name", sorted(protocol.VERBS))
def test_each_verbs_arguments_match_the_table(name, schema):
    """THE FIELD-BY-FIELD CHECK, and the reason this file exists.

    Name, JSON type, requiredness, enum and bounds — each re-derived from
    `protocol.VERBS` here rather than taken from the generator, so a generator
    that stopped emitting one of them fails rather than passing `--check`.
    """
    verb = protocol.VERBS[name]
    node = defs(schema, "request." + name)
    props = node["properties"]

    assert node["properties"]["cmd"] == {"const": name}
    assert set(props) == {"id", "cmd"} | {a.name for a in verb.args}

    for arg in verb.args:
        got = props[arg.name]
        expected_type = {str: "string", int: "integer",
                         bool: "boolean", float: "number",
                         list: "array"}[arg.kind]
        assert got["type"] == expected_type, f"{name}.{arg.name} type"
        assert (arg.name in node["required"]) is arg.required, \
            f"{name}.{arg.name} requiredness"
        if arg.choices:
            assert got["enum"] == list(arg.choices), f"{name}.{arg.name} enum"
        else:
            assert "enum" not in got
        if arg.kind is int and arg.lo is not None:
            assert got["minimum"] == arg.lo
        if arg.kind is int and arg.hi is not None:
            assert got["maximum"] == arg.hi


def test_unknown_fields_are_REFUSED_and_the_schema_says_so(schema):
    """`interpret` raises `bad argument` on a field the table does not name,
    so a schema allowing extras would describe a more forgiving server than
    the one that exists — and a client built against it would send fields
    that get its request rejected."""
    for name in protocol.VERBS:
        assert defs(schema, "request." + name)["additionalProperties"] is False

    with pytest.raises(protocol.Refused) as caught:
        protocol.interpret('{"cmd": "status", "extra": 1}')
    assert caught.value.error == protocol.BAD_ARGUMENT


def test_hello_is_the_only_verb_marked_as_served_before_the_handshake(schema):
    marked = {k[len("request."):] for k, v in schema["$defs"].items()
              if k.startswith("request.") and v.get("x-before-handshake")}
    assert marked == {n for n, v in protocol.VERBS.items() if not v.greeted}
    assert marked == {"hello"}


# ── The envelope ────────────────────────────────────────────────────────────

def test_an_EVENT_is_defined_by_the_ABSENCE_of_an_id(schema):
    """The discriminator this protocol tells clients to use. If the schema
    described it any other way, a client written from the document and a
    client written from the prose would disagree about the same line."""
    event = defs(schema, "event")
    assert event["not"] == {"required": ["id"]}
    assert event["required"] == ["event"]


def test_every_error_code_the_server_can_send_is_in_the_enum(schema):
    """A code missing here reads, to anybody generating from this, as a code
    that cannot happen."""
    listed = set(defs(schema, "failure")["properties"]["error"]["enum"])
    real = {getattr(protocol, n) for n in dir(protocol)
            if n.isupper() and isinstance(getattr(protocol, n), str)
            and n not in ("DEFAULT_MODE",)}
    assert real <= listed, f"undocumented error codes: {sorted(real - listed)}"


def test_the_holder_is_STRUCTURED_on_the_refusal(schema):
    """Naming the holder is a requirement somebody may want to ACT on, and a
    prose-only `detail` cannot be acted on."""
    holder = defs(schema, "failure")["properties"]["holder"]
    assert holder["$ref"] == "#/$defs/session"
    session = defs(schema, "session")
    assert set(session["required"]) == {"client", "peer", "instrument", "since"}
    assert session["properties"]["instrument"]["enum"] == list(protocol.MODES)


def test_since_is_a_TIME_OF_DAY_in_the_schema_too(schema):
    """It was an epoch float in three places and a time string in one, which
    is how `status` and the mode refusal came to disagree about the same
    connection. The schema pins the shape the server settled on."""
    assert defs(schema, "session")["properties"]["since"]["pattern"] \
        == r"^\d{2}:\d{2}:\d{2}$"

    session = protocol.Session(peer="unix", client="c", since=1234.0)
    import re
    assert re.fullmatch(r"\d{2}:\d{2}:\d{2}", session.describe()["since"])


def test_both_directions_are_reachable_from_the_top(schema):
    """A `$defs` entry nothing references is a definition no generator emits."""
    assert schema["oneOf"] == [{"$ref": "#/$defs/clientLine"},
                               {"$ref": "#/$defs/serverLine"}]
    client = defs(schema, "clientLine")["oneOf"]
    assert len(client) == len(protocol.VERBS)


def test_no_definition_is_ORPHANED(schema):
    """Every `$defs` entry is reachable by `$ref` from somewhere, or it is
    documentation nobody can arrive at."""
    text = json.dumps(schema)
    for name in schema["$defs"]:
        if name in ("clientLine", "serverLine"):
            continue                       # referenced from the top-level oneOf
        assert f'"#/$defs/{name}"' in text, f"{name} is referenced by nothing"
