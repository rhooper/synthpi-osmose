################################################################################
# auth.py — the token that guards the TCP listener, and nothing else.
#
# ─── THE UNIX SOCKET NEVER ASKS FOR ONE ──────────────────────────────────────
#
# Mode 0600 inside a 0700 directory IS the access control there, and it is
# honest: anybody who can open that socket could already run the app themselves.
# This file exists for the listener the owner chose over ssh forwarding — a real
# port on a LAN that can change the instrument's presets.
#
# ─── THE TOKEN IS FILE-ONLY, AND THAT IS NOT A PREFERENCE ────────────────────
#
# `/proc/*/cmdline` is world-readable on the Pi, so a `--token` flag would
# publish the secret to every process on the box, for as long as the app runs.
# There is no flag and there will not be one; `--control-token-init` writes the
# file and prints its PATH.
#
# ─── A TCP LISTENER WITH NO TOKEN FILE IS FATAL, NOT A WARNING ───────────────
#
# The failure mode of a warning is an open synthesiser: the line scrolls past
# in `~/.xsession-errors`, which nobody reads, and the port is up. So
# `read_token` RAISES for a missing file and the app exits 2 saying how to make
# one. `ensure_token` is the only thing that creates it and it is never called
# from the listener path — "generated on first use and never regenerated
# silently" means somebody asked for it once, on purpose.
#
# ─── ...AND A LOOSE MODE IS FATAL TOO ────────────────────────────────────────
#
# A 0644 token file is a secret every account on the machine can read, which on
# a single-user appliance is a smaller hole than an open port and is still not
# the thing the file claims to be. It refuses rather than warning, for the
# reason above, and the refusal names the one command that fixes it.
################################################################################

import hmac
import os
import secrets
from pathlib import Path

from ..log import logger

log = logger("ui")

#: 32 bytes, hex-encoded to 64 characters. Hex rather than base64 so the token
#: can be pasted into a shell, a URL or a JSON string without escaping — this
#: is a value a person copies by hand between two machines.
TOKEN_BYTES = 32

#: Where it lives. `~/.osmose/` rather than the XDG directory the store took,
#: because this is a credential rather than data and the two want different
#: backup and sync treatment; and because a path a person has to type at 3am
#: should be short.
TOKEN_DIR = ".osmose"
TOKEN_FILE = "control.token"


class TokenError(Exception):
    """The token file is missing, empty, or readable by somebody else.

    Carries the whole sentence, including the command that fixes it, because
    this is raised on a startup path where the only reader is a log line.
    """


def token_path(home: Path | None = None) -> Path:
    """`~/.osmose/control.token`, or the same under a given home.

    `home` is a parameter rather than a monkeypatch target so the tests do not
    have to reach into this module — the same reason `Ring` takes its clock.
    """
    base = Path(home) if home is not None else Path.home()
    return base / TOKEN_DIR / TOKEN_FILE


def ensure_token(path: Path) -> str:
    """Return the token at `path`, creating it if there is none. 0600.

    NEVER CALLED FROM THE LISTENER PATH. `--control-token-init` is the one
    caller, so a token comes into existence because somebody asked for one — a
    listener that quietly minted its own credential would make the fatal check
    in `read_token` unreachable and the guarantee it exists for worthless.

    Idempotent: an existing file is read and handed back unchanged, so running
    the flag twice does not invalidate a token already copied to the Mac.
    """
    path = Path(path)
    if path.exists():
        return read_token(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # 0700 ON THE DIRECTORY TOO. A 0600 file inside a 0755 directory is
    # readable by nobody and its EXISTENCE is public, which is a smaller matter
    # — but the directory is ours and there is nothing else in it.
    os.chmod(path.parent, 0o700)
    token = secrets.token_hex(TOKEN_BYTES)
    # Written through `os.open` with the mode in the CREATE, not chmod'ed
    # after: between an open(0644) and a chmod(0600) there is a window in
    # which the secret is on disk and world-readable, and a window is all a
    # thing like this needs.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(token + "\n")
    log.info("wrote a new control token to %s", path)
    return token


def read_token(path: Path) -> str:
    """The token at `path`. Raises `TokenError` for every way it can be wrong.

    Three refusals, each with the command that answers it, because this is
    read at startup and the only place the answer appears is a log line
    somebody is reading over ssh with the panel black in front of them.
    """
    path = Path(path)
    if not path.exists():
        raise TokenError(
            "no control token at %s — a TCP listener without one would be an "
            "open synthesiser on the LAN. Make one with: python3 -m "
            "osmose.qt.app --control-token-init" % path)
    mode = path.stat().st_mode & 0o777
    if mode & 0o077:
        raise TokenError(
            "%s is mode %04o — group or other can read it. Fix it with: "
            "chmod 600 %s" % (path, mode, path))
    token = path.read_text(encoding="utf-8").strip()
    if not token:
        raise TokenError(
            "%s is empty. Delete it and make a new one with: python3 -m "
            "osmose.qt.app --control-token-init" % path)
    return token


def matches(given, expected: str) -> bool:
    """Constant-time comparison. THE ONLY PLACE A TOKEN IS COMPARED.

    `hmac.compare_digest` rather than `==`: `==` on strings returns at the
    first differing character, so the time it takes leaks the length of the
    matching prefix, and a few thousand attempts over a LAN recover the whole
    thing one character at a time. The cost of doing it right is nothing.

    A non-string `given` — `{"token": 7}`, `{"token": null}`, or the key absent
    altogether — answers False rather than raising, because a malformed
    handshake and a wrong token must be indistinguishable to the peer.
    """
    if not isinstance(given, str):
        return False
    return hmac.compare_digest(given, expected)
