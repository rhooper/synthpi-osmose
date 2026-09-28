#!/usr/bin/env python3
"""Write `docs/api/osmose-control.schema.json` from the verb table itself.

    python3 scripts/gen_api_schema.py           # regenerate
    python3 scripts/gen_api_schema.py --check   # current? exit 1 if not
    python3 scripts/gen_api_schema.py --print    # to stdout

Purpose
-------
The control socket speaks **line-delimited JSON** — one object per line, in
both directions, over a unix socket or a raw TCP connection. This describes
every line either end may send.

WHY JSON SCHEMA AND NOT OPENAPI
-------------------------------
OpenAPI describes **HTTP**: paths, methods, status codes, headers. This
protocol has none of those. Modelling each verb as a `POST /{verb}` is
available and would buy Swagger UI and client generators, but every one of
those four concepts would be an invention, and a specification that invents
its own transport is worse than none — somebody eventually builds against it.

Asked directly, the owner declined it on exactly that ground: *"skip openapi
for now, we're not adding http."* JSON Schema describes the **messages**, which
is the part that actually exists.

GENERATED, BECAUSE A HAND-WRITTEN COPY IS A SECOND SOURCE OF TRUTH
------------------------------------------------------------------
`osmose/control/protocol.py`'s `VERBS` already carries every argument's name,
type, requiredness, default, choices and bounds — it has to, because it is what
validates them at runtime. A schema written by hand beside that is a duplicate
that drifts silently, and the drift shows up as a client built to documentation
the server does not honour.

So this reads the table. `tests/test_api_schema.py` then asserts the two agree
*field by field*, which is the check that matters: `--check` alone would only
prove the file matches whatever the generator last thought.

WHAT IT CANNOT DESCRIBE, STATED RATHER THAN GLOSSED
---------------------------------------------------
**The reply BODIES.** The verb table knows what goes in, not what comes back —
`status` answers with a dozen fields and `saver.list` with a list of pieces,
and none of that is data anywhere. Replies are therefore described by their
envelope (`id`, `ok`, and for a failure `error`/`detail`) with the verb's own
fields left open. Narrowing that would mean a second table nobody validates
against, which is the exact failure this file exists to avoid.

Created 2026-08-05.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from osmose.control import protocol  # noqa: E402

OUT = ROOT / "docs" / "api" / "osmose-control.schema.json"

#: 2020-12 because it is the dialect with `$defs`, `prefixItems` and sane
#: `unevaluatedProperties` — and the one OpenAPI 3.1 adopted, so this stays
#: embeddable if anybody ever does want that wrapper.
DIALECT = "https://json-schema.org/draft/2020-12/schema"

#: Python's declared `kind` to JSON's type. `bool` MUST be looked up before
#: `int` would match it — in Python a bool IS an int — but here the mapping is
#: on the declared type OBJECT rather than on a value, so a dict is exact and
#: the hazard does not arise. It is worth saying because the runtime check in
#: `Arg.take` DOES have to order them, and the two must not disagree.
#: `list` joined 2026-08-05 for `midi.send`'s `messages` — a batch of raw
#: byte arrays. No `items` schema of its own: `Arg` does not carry an
#: element type for any of its other kinds either, and adding one for just
#: this argument would be a special case the generator does not otherwise
#: make.
JSON_TYPE = {str: "string", int: "integer", bool: "boolean", float: "number",
             list: "array"}


def arg_schema(arg) -> dict:
    """One argument, as a property schema."""
    node: dict = {"type": JSON_TYPE[arg.kind]}
    if arg.choices:
        node["enum"] = list(arg.choices)
    if arg.kind is int:
        if arg.lo is not None:
            node["minimum"] = arg.lo
        if arg.hi is not None:
            node["maximum"] = arg.hi
    if arg.default is not None:
        # `default` is ANNOTATION here and not behaviour: the server applies
        # it in `Arg.take`, so a client that omits the field gets it whether
        # or not the client ever read this document.
        node["default"] = arg.default
    return node


def verb_schema(verb) -> dict:
    """One verb's request line."""
    properties = {
        "id": {"$ref": "#/$defs/id"},
        "cmd": {"const": verb.name},
    }
    required = ["cmd"]
    for arg in verb.args:
        properties[arg.name] = arg_schema(arg)
        if arg.required:
            required.append(arg.name)
    node = {
        "type": "object",
        "title": verb.name,
        "description": verb.summary,
        "properties": properties,
        "required": required,
        # UNKNOWN FIELDS ARE REFUSED, and that is the server's real behaviour —
        # `interpret` raises `bad argument` on anything not in the table — so
        # a schema that allowed them would describe a more forgiving server
        # than the one that exists.
        "additionalProperties": False,
    }
    if not verb.greeted:
        node["x-before-handshake"] = True
    return node


def build() -> dict:
    verbs = dict(protocol.VERBS)
    defs: dict = {
        "id": {
            "type": "integer",
            "description":
                "Echoed on the reply. A client that matched replies by arrival "
                "order would break the first time a `log.follow` line landed "
                "between a request and its answer. Optional, but a request "
                "sent without one cannot be matched to its reply at all.",
        },
        "session": {
            "type": "object",
            "description": "One attached connection, as `status` lists it.",
            "properties": {
                "client": {"type": "string"},
                "peer": {"type": "string", "enum": ["unix", "tcp"]},
                "instrument": {"type": "string", "enum": list(protocol.MODES)},
                "since": {
                    "type": "string",
                    "pattern": r"^\d{2}:\d{2}:\d{2}$",
                    "description":
                        "Time of day. The server formats it — there is one "
                        "`Session.stamp()` and every reader takes it, after a "
                        "spell where three places did their own and disagreed.",
                },
            },
            "required": ["client", "peer", "instrument", "since"],
        },
        "success": {
            "type": "object",
            "description":
                "A reply. The verb's own fields are NOT described: the verb "
                "table knows what goes in, not what comes back, and a second "
                "table for replies would be one nobody validates against.",
            "properties": {
                "id": {"$ref": "#/$defs/id"},
                "ok": {"const": True},
            },
            "required": ["ok"],
        },
        "failure": {
            "type": "object",
            "properties": {
                "id": {"$ref": "#/$defs/id"},
                "ok": {"const": False},
                "error": {
                    "type": "string",
                    "enum": sorted({
                        protocol.BAD_ARGUMENT, protocol.BAD_REQUEST,
                        protocol.BAD_TOKEN, protocol.INSTRUMENT_HELD,
                        protocol.NEEDS_HELLO, protocol.REFUSED,
                        protocol.UNAVAILABLE, protocol.UNKNOWN_VERB,
                    }),
                    "description": "Short and machine-readable.",
                },
                "detail": {
                    "type": "string",
                    "description": "One sentence, for a person.",
                },
                "holder": {
                    "$ref": "#/$defs/session",
                    "description":
                        "On `instrument held` only. STRUCTURED because naming "
                        "the holder is a requirement somebody may want to act "
                        "on, and a prose-only field cannot be acted on.",
                },
            },
            "required": ["ok", "error"],
        },
        "event": {
            "type": "object",
            "description":
                "Unsolicited, server to client. THE DISCRIMINATOR IS THE "
                "ABSENCE OF `id` — that is the rule this protocol tells "
                "clients to use, and it is why `hello` and `bye` carry one "
                "like every other request.",
            "properties": {
                "event": {"type": "string"},
                "line": {
                    "type": "string",
                    "description": "On `{\"event\": \"log\"}`.",
                },
            },
            "required": ["event"],
            "not": {"required": ["id"]},
        },
    }
    for name, verb in verbs.items():
        defs["request." + name] = verb_schema(verb)

    return {
        "$schema": DIALECT,
        "$id": "https://synthpi-osmose.invalid/osmose-control.schema.json",
        "title": "Osmose control socket",
        "description":
            "Every line either end of the Osmose control socket may send.\n\n"
            "THE TRANSPORT IS NOT HTTP. It is line-delimited JSON — one object "
            "per line, UTF-8, terminated by \\n — over a unix socket "
            "(`/run/osmose/osmose.ctl` and three documented fallbacks) or a "
            "raw TCP connection. There are no paths, methods, status codes or "
            "headers, which is why this is JSON Schema and not OpenAPI.\n\n"
            "A line over %d bytes with no newline in it is refused: there is "
            "no resynchronising a newline-framed stream once a newline is "
            "missing.\n\n"
            "GENERATED from `osmose/control/protocol.py`'s verb table by "
            "`scripts/gen_api_schema.py`. Do not edit."
            % protocol.MAX_LINE,
        "x-protocol-version": protocol.PROTOCOL_VERSION,
        "x-max-line-bytes": protocol.MAX_LINE,
        "$defs": defs,
        "oneOf": [
            {"$ref": "#/$defs/clientLine"},
            {"$ref": "#/$defs/serverLine"},
        ],
    }


def with_channels(doc: dict) -> dict:
    """The two directions, added after `$defs` exists so they can name it."""
    doc["$defs"]["clientLine"] = {
        "description": "Anything a client may send.",
        "oneOf": [{"$ref": "#/$defs/request." + name}
                  for name in protocol.VERBS],
    }
    doc["$defs"]["serverLine"] = {
        "description": "Anything the server may send.",
        "oneOf": [{"$ref": "#/$defs/success"},
                  {"$ref": "#/$defs/failure"},
                  {"$ref": "#/$defs/event"}],
    }
    return doc


def render() -> str:
    return json.dumps(with_channels(build()), indent=2,
                      ensure_ascii=False) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true",
                    help="is the written schema current? exit 1 if not")
    ap.add_argument("--print", action="store_true", dest="to_stdout",
                    help="write it to stdout instead of to the file")
    args = ap.parse_args()

    text = render()

    if args.to_stdout:
        print(text, end="")
        return 0

    if args.check:
        if not OUT.exists():
            print(f"FAIL — {OUT.relative_to(ROOT)} does not exist. "
                  f"Run scripts/gen_api_schema.py", file=sys.stderr)
            return 1
        if OUT.read_text() != text:
            print(f"FAIL — {OUT.relative_to(ROOT)} is stale. "
                  f"Run scripts/gen_api_schema.py", file=sys.stderr)
            return 1
        print(f"OK — {OUT.relative_to(ROOT)} matches the verb table.")
        return 0

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(f"{OUT.relative_to(ROOT)} — {len(protocol.VERBS)} verbs, "
          f"{len(text):,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
