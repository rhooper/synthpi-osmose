"""The remote-control protocol, with nothing of Qt or of the wire in it.

`docs/superpowers/specs/archive/2026-08-05-control-socket-design.md` is the design.
This package is the half of it that can be tested with two strings and no
display: the line framing, the verb table, the error shapes, the handshake's
state machine, where the socket goes and how the token is compared.

**It may reach the logger and nothing else of ours** — `tests/test_layering.py`
says so, and the rule is the point of the split. The servers live in
`osmose/qt/control.py`, which is the one layer allowed to hold a `QTcpServer`;
the ring, the engine and the idle policy are handed to it as OBJECTS and never
imported, exactly as `osmose/qt/models/wire.py` already reads the MIDI ring's
live API without importing `osmose.wire`.
"""

from .auth import (
    TOKEN_BYTES,
    TokenError,
    ensure_token,
    matches,
    read_token,
    token_path,
)
from .paths import Endpoint, parse_listen, resolve_socket
from .protocol import (
    MODES,
    PROTOCOL_VERSION,
    LineReader,
    Refused,
    Session,
    encode,
    event,
    failure,
    held_by,
    interpret,
    success,
    verb_names,
)

__all__ = ["MODES", "PROTOCOL_VERSION", "TOKEN_BYTES", "Endpoint", "LineReader",
           "Refused", "Session", "TokenError", "encode", "ensure_token",
           "event", "failure", "held_by", "interpret", "matches",
           "parse_listen", "read_token", "resolve_socket", "success",
           "token_path", "verb_names"]
