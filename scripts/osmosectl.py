#!/usr/bin/env python3
"""osmosectl — drive the panel's control socket by hand. NO MIDI, NO HARDWARE.

Usage:
    python3 scripts/osmosectl.py status
    python3 scripts/osmosectl.py saver list
    python3 scripts/osmosectl.py saver start aurora
    python3 scripts/osmosectl.py saver stop
    python3 scripts/osmosectl.py midi pause          # ...and resume
    python3 scripts/osmosectl.py view page fx
    python3 scripts/osmosectl.py view global diagnostics
    python3 scripts/osmosectl.py view close
    python3 scripts/osmosectl.py log tail 40
    python3 scripts/osmosectl.py log follow           # ^C to stop
    python3 scripts/osmosectl.py wire tail 60
    python3 scripts/osmosectl.py wire since 41200
    python3 scripts/osmosectl.py wire stats
    python3 scripts/osmosectl.py wire dump midi       # ...or json

    ...over TCP, and with the instrument handed over for the connection:

    python3 scripts/osmosectl.py --host synthpi.local --port 5510 status
    python3 scripts/osmosectl.py --instrument yield view page arp

    --json prints the protocol as it arrives, which is the form to paste into
    a bug report; everything else is rendered for a person.

WHAT THIS TALKS TO. `docs/superpowers/specs/archive/2026-08-05-control-socket-design.md`
— a line-delimited JSON control socket inside the running panel, so a
screensaver can be started, MIDI paused, a page opened or the log and the MIDI
ring read out WITHOUT RESTARTING THE APP. Phase 1 sends nothing to the
instrument; `midi.resume` releasing what was already queued is the only path
that reaches the wire at all.

**NO MIDI PORT IS OPENED HERE, and the `--port` on this script is a TCP port.**
`tests/test_probe_ports.py` lints every script in this directory that opens a
MIDI port, on the rule that a measurement naming no wire cannot be read back
later. That rule is about the Osmose's two USB MIDI ports, which are two
different instruments, and it does not reach this file — correctly, because
there is no wire here to name and nothing this script prints is evidence about
the instrument. What it reports is what the APP said, which is a different kind
of claim.

THAT LINT MATCHES ON SOURCE TEXT, AND IT MATCHED THIS FILE'S DOCSTRING FIRST
TIME. It looks for the mido and rtmidi opener calls as substrings, anywhere in
the file — so naming them in prose, to explain why they are absent, put this
script in scope and failed the suite. Written out, they are the four
`open_…(` spellings in `test_probe_ports.OPENERS`; do not quote them here.
`tests/test_osmosectl.py` asks that lint's own predicate whether this file is
in scope, rather than keeping a second copy of the list.

NEEDS THIS PROJECT'S `.venv` ACTIVE, AS OF 2026-08-05 — it did not before. This
script was stdlib-only so it could be reached for on the Mac with no
virtualenv or on the Pi outside the app's own venv, when the panel was wedged
and nothing else was available. The owner traded that away deliberately, for
click's own zsh/bash/fish completion and its `Group`'s help-on-bare-invocation
behaviour: "a virtualenv is always desirable for running things." It still
needs neither `mido` nor PySide6 — no MIDI port, no Qt — `click` is the one
new dependency, pure Python, and `requirements.txt`/`pyproject.toml` carry it.

THE TOKEN IS READ FROM A FILE AND NEVER FROM ARGV. `/proc/*/cmdline` is
world-readable on the Pi, so a `--token` flag would publish it to every process
on the box; the flag exists here only to refuse and say so. A token file that
is group- or world-readable is refused too, because the socket it opens can
change the instrument's presets.

Created 2026-08-05, against the spec and before the server existed. Every field
name it sends is in VERBS below, in one table, because the spec states the
verbs and not the shape of their arguments — see WHAT THE SPEC DOES NOT SAY.
"""

import json
import os
import socket
import stat
import subprocess
import sys
import time
from pathlib import Path

import click

CLIENT = "osmosectl"
SOCKET_NAME = "osmose.ctl"
RUN_DIR = Path("/run/osmose")
DEFAULT_TOKEN_FILE = Path("~/.osmose/control.token")
DEFAULT_TCP_PORT = 5510
DEFAULT_TCP_HOST = "127.0.0.1"
DEFAULT_TIMEOUT_S = 10.0

#: How often `wire tail -f` asks `wire.since` for what is new. There is no
#: `wire.follow` verb — unlike `log.follow`, nothing pushes MIDI events
#: unsolicited to a plain `osmosectl` client — so this is a client-side poll
#: over the verb that already exists, chosen against the measured worst case:
#: ~450 MIDI messages/s while someone plays
#: (docs/superpowers/specs/archive/2026-08-05-control-socket-design.md §10).
WIRE_FOLLOW_POLL_S = 0.2
#: The `limit` on each polling `wire.since` call — comfortably above what
#: 0.2s at the measured worst rate could produce (~90), with headroom.
WIRE_FOLLOW_LIMIT = 500

READ_CHUNK = 65536


# ── WHAT THE SPEC DID NOT SAY, AND WHERE IT WAS SETTLED ─────────────────────
#
# §5 states the verbs as `log.tail N` and `view.page NAME`. It did not state
# what those arguments are CALLED on the wire when this file was written,
# against the spec and before `osmose/qt/control.py` existed — and a client
# and a server that guess differently do not interoperate: they connect,
# handshake, and then every parameterised verb fails with an error about an
# unknown field (`Verb.parse` in `osmose/control/protocol.py` refuses rather
# than silently defaulting — the SAME argument this table's own `n` guess
# just lost).
#
# The real server settled `count` for BOTH `log.tail` and `wire.tail`
# (`osmose/control/protocol.py`, "THE ARGUMENT NAMES ARE THE SPECIFICATION"),
# and this table still said `n` — the most literal reading of `log.tail N`,
# and the wrong one. Every real request this script sent for either verb was
# refused with `does not take 'n'; it takes count`, silently swallowed by
# nothing (`Refused` prints the detail), but never noticed because
# `tests/test_osmosectl.py`'s fake server was written from the SAME guess and
# so agreed with the bug. **Two independent authors, guessing the same wrong
# thing, is why a cross-check against the real table belongs in the suite as
# well as a fake server.**
#
# So the guesses live HERE, in one table, rather than scattered through the
# subcommand handlers — that part of the design held up: fixing a field name
# is a one-line edit and a test change here, not a hunt through the file.
VERBS = {
    "status":       (),
    "saver.list":   (),
    "saver.start":  ("piece",),      # §3's own example: {"cmd": "saver.start",
    "saver.stop":   (),              #                    "piece": "aurora"}
    "midi.pause":   (),
    "midi.resume":  (),
    "view.page":    ("page",),       # §5 writes `view.page NAME`
    "view.global":  ("pane",),       # added 2026-08-06 with GlobalView itself;
                                      # `view.detail` joined it the same day
                                      # `PatchDetail` retired into `InfoView`
    "view.matrix":  ("mode",),       # added 2026-08-06 the same day CONFIG
                                      # and FORMULAS left `pane` for the
                                      # grid's own corner toggle
    "view.close":   (),
    "log.tail":     ("count",),      # settled 2026-08-05 — see the note below
    "log.follow":   (),
    "wire.tail":    ("count",),      # settled 2026-08-05 — see the note below
    "wire.since":   ("seq",),        # §5 writes `wire.since SEQ`
    "wire.stats":   (),
    "wire.dump":    ("format",),     # §5 writes `wire.dump [midi|json]`
    "hello":        (),
    "bye":          (),
}


class ProtocolError(RuntimeError):
    """The other end said something this protocol has no reading for."""


class Refused(RuntimeError):
    """A well-formed reply with `ok: false`. The server understood and said no."""

    def __init__(self, reply):
        self.reply = reply
        error = reply.get("error") or "(no reason given)"
        detail = reply.get("detail")
        super().__init__(f"{error}\n  {detail}" if detail else error)


# ══ The protocol, which is pure ══════════════════════════════════════════════

class Framer:
    """Bytes in, whole lines out.

    A LINE SPLIT ACROSS TWO READS IS ONE LINE, and a read carrying three lines
    is three. That is the entire framing (§3: line-delimited JSON, UTF-8, one
    object per line), and it is the half of a socket client that can be tested
    without a socket — `feed` is a function from bytes to strings.

    A blank line is dropped rather than decoded. Nothing in the spec sends one;
    if something ever does as a keepalive, silence is the right answer to it.
    """

    def __init__(self):
        self._buf = bytearray()

    def feed(self, chunk: bytes) -> list[str]:
        self._buf += chunk
        lines = []
        while True:
            cut = self._buf.find(b"\n")
            if cut < 0:
                return lines
            raw = bytes(self._buf[:cut])
            del self._buf[:cut + 1]
            text = raw.decode("utf-8", "replace").rstrip("\r")
            if text.strip():
                lines.append(text)

    @property
    def pending(self) -> str:
        """Whatever arrived after the last newline. Names a truncated reply."""
        return bytes(self._buf).decode("utf-8", "replace")


def encode(obj: dict) -> bytes:
    return (json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8")


def decode(line: str) -> dict:
    try:
        obj = json.loads(line)
    except ValueError as bad:
        raise ProtocolError(f"not JSON: {line!r} ({bad})") from bad
    if not isinstance(obj, dict):
        raise ProtocolError(f"not a JSON object: {line!r}")
    return obj


def is_event(obj: dict) -> bool:
    """Unsolicited, per §3: no `id`, and an `event` naming what it is.

    THE ABSENCE OF `id` IS THE DISCRIMINATOR the spec names, and `event` is
    what the one example carries. Both are required here so that a malformed
    reply — no id, no event — is a protocol error rather than a log line
    nobody notices; see `Control._reply`.
    """
    return "id" not in obj and "event" in obj


class Control:
    """One connection. Requests are matched BY `id`, never by arrival order.

    §3 spells out why, and it is the single easiest thing to get wrong: a
    `log.follow` line can land between a request and its answer, so a client
    reading "the next line" as the reply would take an event for it and then be
    one message behind for the rest of the session. Every unsolicited object is
    routed to `on_event` and the wait continues.

    A reply carrying an `id` this client never sent is a protocol error and not
    a shrug. One request is outstanding at a time here, so there is no id it
    could legitimately belong to.
    """

    def __init__(self, sock, on_event=None, timeout=DEFAULT_TIMEOUT_S):
        self._sock = sock
        self._framer = Framer()
        self._ready: list[str] = []
        self._next_id = 1
        self._sent: set[int] = set()
        self.timeout = timeout
        self.on_event = on_event

    # ── reading ──────────────────────────────────────────────────────────
    def _next_object(self, timeout) -> dict:
        while not self._ready:
            self._sock.settimeout(timeout)
            try:
                chunk = self._sock.recv(READ_CHUNK)
            except TimeoutError as late:
                raise ProtocolError(
                    f"no reply within {timeout:g}s — the app may be wedged, or "
                    f"busy with a preset change") from late
            if not chunk:
                held = self._framer.pending
                raise ProtocolError(
                    "the server closed the connection mid-reply"
                    + (f", holding {held!r}" if held else ""))
            self._ready += self._framer.feed(chunk)
        return decode(self._ready.pop(0))

    def _dispatch(self, event: dict) -> None:
        if self.on_event is not None:
            self.on_event(event)

    def _reply(self, want: int, timeout, allow_missing_id=False) -> dict:
        while True:
            obj = self._next_object(timeout)
            if is_event(obj):
                self._dispatch(obj)
                continue
            if "id" in obj:
                if obj["id"] != want:
                    raise ProtocolError(
                        f"reply carries id {obj['id']!r}, which answers no "
                        f"request this client sent (waiting for {want})")
                return obj
            # NEITHER an id NOR an `event`. §3's hello example carries no id,
            # so the handshake tolerates one shaped like a reply; anywhere
            # else it is unreadable by the rule the spec states.
            if allow_missing_id and "ok" in obj:
                return obj
            raise ProtocolError(
                f"line has neither `id` nor `event`, so nothing can say "
                f"whether it answers a request: {obj!r}")

    # ── writing ──────────────────────────────────────────────────────────
    def send(self, obj: dict) -> None:
        self._sock.sendall(encode(obj))

    def request(self, cmd: str, fields=None, timeout=None,
                allow_missing_id=False) -> dict:
        ident = self._next_id
        self._next_id += 1
        self._sent.add(ident)
        message = {"id": ident, "cmd": cmd}
        message.update(fields or {})
        self.send(message)
        reply = self._reply(ident, self.timeout if timeout is None else timeout,
                            allow_missing_id=allow_missing_id)
        if not reply.get("ok", False):
            raise Refused(reply)
        return reply

    def events(self, timeout=None):
        """Every unsolicited object, forever. For `log.follow`."""
        while True:
            obj = self._next_object(timeout)
            if is_event(obj):
                yield obj
            else:
                raise ProtocolError(
                    f"a reply arrived while following a stream, answering "
                    f"nothing outstanding: {obj!r}")

    def hello(self, token, instrument, version):
        fields = {"client": f"{CLIENT} {version}", "instrument": instrument}
        if token is not None:
            fields["token"] = token
        # A hello reply with no `id` is accepted: §3's hello example has no id
        # on the REQUEST, so a server built from it may answer without one.
        return self.request("hello", fields, allow_missing_id=True)

    def bye(self):
        """Best effort. Nothing in the spec says `bye` is answered."""
        try:
            self.send({"id": self._next_id, "cmd": "bye"})
            self._next_id += 1
        except OSError:
            pass

    def close(self):
        try:
            self._sock.close()
        except OSError:
            pass


# ══ Where the socket is, and what may open it ════════════════════════════════

def socket_candidates():
    """§1's fallback order, as (path, would_the_app_choose_it, why).

    MIRRORS THE SERVER'S RULE RATHER THAN LOOKING FOR A LIVE SOCKET, which is
    the only way the two agree on a machine where more than one candidate
    exists. Picking "the first path that has a socket on it" instead would
    connect to a STALE socket left in $TMPDIR by an older run while the running
    app listens on /run/osmose — silently, and looking exactly like success.

    The liveness of each candidate is still read, for the error message: a
    failure that names the socket that IS there is one command from being
    fixed with --socket.
    """
    found = []
    found.append((RUN_DIR / SOCKET_NAME,
                  RUN_DIR.is_dir() and os.access(RUN_DIR, os.W_OK),
                  f"if {RUN_DIR} exists and is writable"))
    xdg = os.environ.get("XDG_RUNTIME_DIR")
    found.append((Path(xdg or "/nonexistent") / SOCKET_NAME,
                  bool(xdg),
                  "if XDG_RUNTIME_DIR is set"))
    tmp = Path(os.environ.get("TMPDIR", "/tmp"))
    found.append((tmp / f"osmose-{os.getuid()}.ctl",
                  True,
                  "the last resort, always available"))
    return found


def is_socket(path: Path) -> bool:
    try:
        return stat.S_ISSOCK(path.stat().st_mode)
    except OSError:
        return False


def resolve_socket():
    for path, chosen, _why in socket_candidates():
        if chosen:
            return path
    raise AssertionError("the last candidate is unconditional")


def where_it_looked() -> str:
    lines = []
    for path, chosen, why in socket_candidates():
        mark = "->" if chosen else "  "
        state = ("a socket" if is_socket(path)
                 else "exists, not a socket" if path.exists()
                 else "nothing there")
        lines.append(f"    {mark} {path}  [{state}]  ({why})")
    return "\n".join(lines)


def read_token(path: Path, required: bool):
    """The token, off disk, or None. Refuses a file anybody else can read.

    §2: the token is 32 random bytes hex-encoded, mode 0600, and never in
    argv. A group- or world-readable file is refused rather than warned about,
    for the same reason the server refuses to start a TCP listener without one
    — the failure mode of a warning here is an open synthesiser.
    """
    path = path.expanduser()
    if not path.exists():
        if required:
            raise SystemExit(
                f"no token file at {path}, and a TCP connection needs one.\n"
                f"    The app generates it on first use; copy it from the Pi:\n"
                f"        mkdir -p {path.parent} && chmod 700 {path.parent}\n"
                f"        scp synthpi.local:{path} {path}\n"
                f"        chmod 600 {path}\n"
                f"    The unix socket needs no token — reaching it already "
                f"required being the app's user.")
        return None
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise SystemExit(
            f"{path} is mode {mode:04o}, which lets somebody else read it.\n"
            f"    That token opens a socket that can change the instrument's\n"
            f"    presets, so this is refused rather than warned about:\n"
            f"        chmod 600 {path}")
    token = path.read_text().strip()
    if not token:
        raise SystemExit(f"{path} is empty — no token to send.")
    return token


def connect_unix(path: Path, timeout):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect(str(path))
    except OSError as bad:
        sock.close()
        raise SystemExit(
            f"cannot reach the control socket at {path}: {bad}\n\n"
            f"    Is the app running, and is this build new enough to have\n"
            f"    one? The path it chose is printed in its startup banner.\n"
            f"    §1's order, as this client reads it:\n\n"
            f"{where_it_looked()}\n\n"
            f"    --socket PATH overrides all of it.") from bad
    return sock


def connect_tcp(host, port, timeout):
    try:
        return socket.create_connection((host, port), timeout=timeout)
    except OSError as bad:
        raise SystemExit(
            f"cannot reach {host}:{port}: {bad}\n\n"
            f"    TCP is off by default — the app needs --control-tcp PORT,\n"
            f"    and --control-tcp {port} binds 127.0.0.1 only. Reaching it\n"
            f"    from another machine takes --control-tcp 0.0.0.0:{port}.") from bad


# ══ What a person sees ═══════════════════════════════════════════════════════

def _one_line(item) -> str:
    """One item of a list, for a person.

    STILL GENERIC — see `render`. An object prints as `key=value` pairs in the
    order the server sent them, which needs no knowledge of what the keys ARE;
    the previous form fell back to `json.dumps` and put a wall of quotes and
    braces on screen for the one reply anybody reads by eye:

        {"client": "osmosectl v2.9.0","peer": "unix","instrument": "share"}
        client=osmosectl v2.9.0  peer=unix  instrument=share
    """
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        return "  ".join(f"{k}={v}" for k, v in item.items())
    return json.dumps(item, separators=(",", ": "))


def render(reply: dict, out) -> None:
    """A reply, for a person. `--json` is the other, unrendered account.

    Deliberately generic. §9 leaves what `status` carries open and the payload
    key of `log.tail` is not stated anywhere, so anything that hard-coded a
    field would print nothing the day the server chose a different one. A list
    of strings prints one per line; everything else prints as `key: value`.
    """
    body = {k: v for k, v in reply.items() if k not in ("id", "ok")}
    if not body:
        print("ok", file=out)
        return
    for key, value in body.items():
        if isinstance(value, list):
            if not value:
                print(f"{key}: (none)", file=out)
                continue
            print(f"{key}:", file=out)
            for item in value:
                print("  " + _one_line(item), file=out)
        elif isinstance(value, dict):
            print(f"{key}:", file=out)
            for name, held in value.items():
                print(f"  {name}: {held}", file=out)
        else:
            print(f"{key}: {value}", file=out)


def render_event(event: dict, as_json: bool, out) -> None:
    if as_json:
        print(json.dumps(event, separators=(",", ":")), file=out)
    elif "line" in event:
        print(event["line"], file=out)
    else:
        print(json.dumps(event, separators=(",", ":")), file=out)


# ══ The command line ═════════════════════════════════════════════════════════

DEFAULTS = {
    "socket": None,
    "host": None,
    "port": None,
    "token_file": DEFAULT_TOKEN_FILE,
    "token": None,
    "instrument": "share",
    "json": False,
    "timeout": DEFAULT_TIMEOUT_S,
}


################################################################################
# THE CLICK LAYER — 2026-08-05, replacing argparse.
#
# THIS IS A DELIBERATE BREAK from "stdlib only, no venv" — CLAUDE.md and
# docs/superpowers/specs/archive/2026-08-05-control-socket-design.md both said it in
# those words, and it was true until now. The owner, asked directly: "a
# virtualenv is always desirable for running things." Traded for two things
# argparse cannot give for free: real zsh/bash/fish completion (click ships
# `_OSMOSECTL_COMPLETE`), and a `Group` that shows help on bare `osmosectl`
# rather than a "the following arguments are required" error — asked for in
# those words too. requirements.txt and pyproject.toml both carry `click` now;
# this script needs this project's own `.venv` active, same as everything
# else here, and is no longer the one exception.
#
# ─── OPTIONS BEFORE *OR* AFTER THE VERB, WHICH IS WHAT A HAND TYPES ─────────
#
# `test_a_global_option_is_accepted_AFTER_the_verb_too` names the requirement:
# `osmosectl status --json` must work exactly like `osmosectl --json status`.
# argparse got this from ONE shared namespace descended into by nested
# `parse_args` calls, with `default=argparse.SUPPRESS` so a leaf that got
# nothing left an already-set value alone. Click gives the top-level group and
# each leaf command SEPARATE `Context` objects — there is no shared namespace
# to lean on — so `_global_options` is attached to `cli` AND to every LEAF
# (never to the five intermediate groups; nothing asks for `osmosectl saver
# --json start`), every one of them defaulting to `None`, and `_resolve()`
# below picks the leaf's own value, else `ctx.find_root().params` (the
# top-level group's, wherever it was in the argv), else `DEFAULTS` — the same
# three-tier fallback `argparse.SUPPRESS` + `DEFAULTS` used to give.
################################################################################

def _global_options(f):
    """The eight options `cli` and every LEAF command both carry.

    Every default is `None`, on purpose — never the real one. `--json` and
    `--socket` are renamed on the Python side (`json_`, `socket_`) because
    this file already has a `json` module and a `socket` module imported at
    the top; the flag a hand types is unaffected, only the keyword argument
    name is.
    """
    f = click.option("--timeout", "timeout", metavar="SECONDS", type=float,
                     default=None,
                     help=f"how long to wait for a reply (default "
                          f"{DEFAULT_TIMEOUT_S:g})")(f)
    f = click.option("--json", "json_", is_flag=True, default=None,
                     help="print the protocol as it arrives, unrendered")(f)
    f = click.option("--instrument", "instrument",
                     type=click.Choice(("share", "yield", "offline")),
                     default=None,
                     help="what this connection does to the panel's own "
                          "MIDI (default share, which changes nothing)")(f)
    f = click.option("--token", "token", metavar="VALUE", default=None,
                     hidden=True)(f)   # exists only to refuse — see read_token
    f = click.option("--token-file", "token_file", metavar="PATH",
                     default=None,
                     help=f"where the TCP token lives (default "
                          f"{DEFAULT_TOKEN_FILE})")(f)
    f = click.option("--port", "port", metavar="N", type=int, default=None,
                     help=f"TCP port; implies --host {DEFAULT_TCP_HOST}. "
                          f"NOT a MIDI port")(f)
    f = click.option("--host", "host", metavar="HOST", default=None,
                     help=f"speak TCP to HOST instead (port "
                          f"{DEFAULT_TCP_PORT})")(f)
    f = click.option("--socket", "socket_", metavar="PATH", default=None,
                     help="unix socket to open (default: §1's fallback "
                          "order)")(f)
    return f


#: (namespace attribute, click parameter name) — the parameter name is what
#: `_global_options` above actually calls each option; the attribute name is
#: what `request_for`/`run`/`open_connection` already read, unchanged.
_GLOBAL_PARAMS = (
    ("socket", "socket_"), ("host", "host"), ("port", "port"),
    ("token_file", "token_file"), ("token", "token"),
    ("instrument", "instrument"), ("json", "json_"), ("timeout", "timeout"))


def _resolve(ctx):
    """The eight globals, leaf value first, else the top-level group's,
    else `DEFAULTS` — see the header above for why there are three tiers."""
    from types import SimpleNamespace
    root_params = ctx.find_root().params
    own_params = ctx.params
    ns = SimpleNamespace()
    for attr, param in _GLOBAL_PARAMS:
        own = own_params.get(param)
        root = root_params.get(param)
        value = own if own is not None else (
            root if root is not None else DEFAULTS[attr])
        setattr(ns, attr, value)
    if isinstance(ns.token_file, str):
        ns.token_file = Path(ns.token_file)
    return ns


def _verb_ns(ctx, group, action=None, **fields):
    """The full namespace `request_for`/`run` expect: globals plus this
    verb's own. `action` is left OFF entirely for `status` (no sub-action),
    matching `request_for`'s `getattr(args, "action", None)`."""
    ns = _resolve(ctx)
    ns.group = group
    if action is not None:
        ns.action = action
    for key, value in fields.items():
        setattr(ns, key, value)
    return ns


@click.group(
    name="osmosectl",
    help="Drive the Osmose panel's control socket. No MIDI port is opened; "
         "--port is TCP.",
    epilog="The token is read from a file and never from the command line: "
           "/proc/*/cmdline is world-readable on the Pi.",
    invoke_without_command=True)
@_global_options
@click.pass_context
def cli(ctx, **_globals):
    """Bare `osmosectl` must MATCH `osmosectl --help` — asked for in those
    words — and click's own default for this (`no_args_is_help`, with
    `invoke_without_command` left False) does not: it shows the identical
    TEXT but on stderr with exit 2, the shape of a usage error rather than
    an answered question. `invoke_without_command=True` here, plus this
    explicit `ctx.get_help()`/`ctx.exit(0)`, is what makes the two
    genuinely the same command rather than two commands that happen to
    print the same words.
    """
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())
        ctx.exit(0)


@cli.command("status", help="version, firmware, preset, and who is attached")
@_global_options
@click.pass_context
def status_cmd(ctx, **_globals):
    return run(_verb_ns(ctx, "status"), ctx.obj)


@cli.group("saver", help="the screensaver")
def saver_group():
    pass


@saver_group.command("list", help="every piece, by name")
@_global_options
@click.pass_context
def saver_list(ctx, **_globals):
    return run(_verb_ns(ctx, "saver", "list"), ctx.obj)


@saver_group.command(
    "start", help="sleep now, optionally on a named piece")
@click.argument("piece", required=False)
@_global_options
@click.pass_context
def saver_start(ctx, piece, **_globals):
    """PIECE: which piece; omitted means whatever it would have chosen."""
    return run(_verb_ns(ctx, "saver", "start", piece=piece), ctx.obj)


@saver_group.command("stop", help="wake")
@_global_options
@click.pass_context
def saver_stop(ctx, **_globals):
    return run(_verb_ns(ctx, "saver", "stop"), ctx.obj)


@cli.group("midi", help="the outbound gate — local only, nothing is sent")
def midi_group():
    pass


@midi_group.command("pause", help="hold everything outbound")
@_global_options
@click.pass_context
def midi_pause(ctx, **_globals):
    return run(_verb_ns(ctx, "midi", "pause"), ctx.obj)


@midi_group.command(
    "resume", help="release it, INCLUDING what queued up while paused")
@_global_options
@click.pass_context
def midi_resume(ctx, **_globals):
    return run(_verb_ns(ctx, "midi", "resume"), ctx.obj)


@cli.group("view", help="the panel's own pages, and INFO (labelled SYSTEM)")
def view_group():
    pass


@view_group.command("page", help="open a page by name")
@click.argument("name")
@_global_options
@click.pass_context
def view_page(ctx, name, **_globals):
    """NAME: macros, fx, eq, output, assign, playing, arp, seq, points,
    presets. `points` (MATRIX, the patch grid) joined 2026-08-06, promoted
    onto the main tab strip."""
    return run(_verb_ns(ctx, "view", "page", name=name), ctx.obj)


@view_group.command(
    "global", help="open INFO (labelled SYSTEM) on one of its three tabs")
@click.argument("name")
@_global_options
@click.pass_context
def view_global(ctx, name, **_globals):
    """NAME: diagnostics, patch, device. All three open `InfoView` — the
    panel's own screen, labelled SYSTEM since 2026-08-07 — on that tab:
    `diagnostics` is the provenance/LOG-WIRE view (what did the last
    capture actually say), `patch` is PRESET (what this sound does),
    `device` is DeviceMenu's own content (STATUS, the port, the
    screensaver picker, RE-READ/SCAN — Reboot removed the same day) — a
    SEPARATE full-screen destination (`DeviceView`) before 2026-08-07, now
    an ordinary tab of
    this same screen, like the other two. `matrix`/`formulas` (CONFIG and
    the standalone formula editor) LEFT this verb 2026-08-06, the same day
    they joined it — both are on `view matrix` now, alongside `points`
    itself (the grid, MATRIX on the panel), which is neither of these — it
    is its own page (`view page points`)."""
    return run(_verb_ns(ctx, "view", "global", name=name), ctx.obj)


@view_group.command(
    "matrix", help="on the MATRIX page, select the corner toggle's mode")
@click.argument("mode", type=click.Choice(
    ["grid", "config", "formulas"]))
@_global_options
@click.pass_context
def view_matrix(ctx, mode, **_globals):
    """MODE: grid, config, formulas. The three states of
    `MatrixEditor.qml`'s own corner toggle, re-homed here 2026-08-06 off
    `view global`'s `matrix`/`formulas` panes — CONFIG (the EaganMatrix's
    own configuration) and FORMULAS (the standalone editor, writable) grew
    into occupants of the SAME rectangle the grid already swaps for its
    value picker and its help view, so they moved to sit beside GRID
    rather than on a screen of their own. Does NOT navigate to the
    page itself — pair with `view page points` first. A fourth state,
    `modules`, existed here too (refused unless the panel was started
    with `--modules`) — removed 2026-08-11 along with the whole MODULES
    prototype; see CLAUDE.md's own note."""
    return run(_verb_ns(ctx, "view", "matrix", mode=mode), ctx.obj)


@view_group.command("close", help="close whatever is open")
@_global_options
@click.pass_context
def view_close(ctx, **_globals):
    return run(_verb_ns(ctx, "view", "close"), ctx.obj)


@cli.group("log", help="what the app SAID — osmose/log.py's ring")
def log_group():
    pass


@log_group.command("tail", help="the last N records")
@click.argument("n", type=int, required=False, default=40)
@_global_options
@click.pass_context
def log_tail(ctx, n, **_globals):
    return run(_verb_ns(ctx, "log", "tail", n=n), ctx.obj)


@log_group.command("follow", help="every record as it arrives; ^C to stop")
@_global_options
@click.pass_context
def log_follow(ctx, **_globals):
    return run(_verb_ns(ctx, "log", "follow"), ctx.obj)


@cli.group("wire", help="what crossed the CABLE — osmose/wire/ring.py")
def wire_group():
    pass


@wire_group.command("tail", help="the last N messages")
@click.argument("n", type=int, required=False, default=40)
@click.option("-f", "--follow", "follow", is_flag=True, default=False,
             help="keep printing new messages as they arrive; ^C to stop. "
                  "Polls wire.since — there is no wire.follow verb, unlike "
                  "log's")
@_global_options
@click.pass_context
def wire_tail(ctx, n, follow, **_globals):
    return run(_verb_ns(ctx, "wire", "tail", n=n, follow=follow), ctx.obj)


@wire_group.command("since", help="everything after a sequence number")
@click.argument("seq", type=int)
@_global_options
@click.pass_context
def wire_since(ctx, seq, **_globals):
    return run(_verb_ns(ctx, "wire", "since", seq=seq), ctx.obj)


@wire_group.command("stats", help="rates and counts")
@_global_options
@click.pass_context
def wire_stats(ctx, **_globals):
    return run(_verb_ns(ctx, "wire", "stats"), ctx.obj)


@wire_group.command("dump", help="write the ring out; prints the path")
@click.argument("format", required=False, default="midi",
                type=click.Choice(("midi", "json")))
@_global_options
@click.pass_context
def wire_dump(ctx, format, **_globals):
    return run(_verb_ns(ctx, "wire", "dump", format=format), ctx.obj)


def request_for(args):
    """(cmd, fields) for whatever was typed. The field NAMES come from VERBS."""
    action = getattr(args, "action", None)
    cmd = args.group if action is None else f"{args.group}.{action}"
    if cmd not in VERBS:
        raise SystemExit(f"no such verb: {cmd}")
    fields = {}
    if cmd == "saver.start" and args.piece:
        fields["piece"] = args.piece
    elif cmd == "view.page":
        fields["page"] = args.name
    elif cmd == "view.global":
        fields["pane"] = args.name
    elif cmd == "view.matrix":
        fields["mode"] = args.mode
    elif cmd in ("log.tail", "wire.tail"):
        # The CLI argument stays "n" (that is what a person types); the wire
        # FIELD is "count" — the two are not the same name and conflating
        # them is exactly the bug this line used to carry.
        fields["count"] = args.n
    elif cmd == "wire.since":
        fields["seq"] = args.seq
    elif cmd == "wire.dump":
        fields["format"] = args.format
    unknown = set(fields) - set(VERBS[cmd])
    if unknown:                       # a typo here is a verb nobody can answer
        raise AssertionError(f"{cmd} does not take {sorted(unknown)}")
    return cmd, fields


#: Stamped by `scripts/deploy.sh`, because the deployed tree has no
#: `.git` for `git describe` to read. Reached BY PATH and never imported: this
#: script is stdlib-only so it runs on a Mac with no virtualenv, and importing
#: `osmose.version` would pull in the package it is meant to be independent of.
STAMP = Path(__file__).resolve().parents[1] / "osmose" / "_version.txt"


def version() -> str:
    """`git describe` in a checkout, the deploy stamp on the appliance.

    THE STAMP IS THE HALF THAT MATTERS. `git describe` answers on the Mac and
    finds nothing on the Pi, so the first run against the panel announced
    itself as `osmosectl unknown` — and the client's name is exactly what the
    mode refusal prints when somebody is holding the instrument, so `unknown`
    is the one answer that cannot be acted on.
    """
    try:
        described = subprocess.run(
            ["git", "describe", "--tags", "--always"],
            cwd=Path(__file__).resolve().parent, capture_output=True,
            text=True, timeout=2, check=False)
        if described.returncode == 0 and described.stdout.strip():
            return described.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        stamped = STAMP.read_text().strip()
    except OSError:
        return "unknown"
    return stamped or "unknown"


def open_connection(args, out):
    """Connect and handshake. Returns a `Control` that has said hello."""
    if args.token is not None:
        raise SystemExit(
            "--token is refused, deliberately.\n"
            "    /proc/*/cmdline is world-readable on the Pi, so a token in\n"
            "    argv is published to every process on the box. Put it in a\n"
            f"    file — {DEFAULT_TOKEN_FILE}, mode 0600 — and use\n"
            "    --token-file to point somewhere else.")

    over_tcp = args.host is not None or args.port is not None
    if over_tcp:
        host = args.host or DEFAULT_TCP_HOST
        port = args.port or DEFAULT_TCP_PORT
        token = read_token(args.token_file, required=True)
        sock = connect_tcp(host, port, args.timeout)
        where = f"{host}:{port}"
    else:
        path = Path(args.socket) if args.socket else resolve_socket()
        token = None                  # §2: the unix socket never asks for one
        sock = connect_unix(path, args.timeout)
        where = str(path)

    control = Control(sock, timeout=args.timeout)
    control.on_event = lambda event: render_event(event, args.json, out)
    greeting = control.hello(token, args.instrument, version())
    if args.json:
        print(json.dumps(greeting, separators=(",", ":")), file=out)
    elif args.instrument != "share":
        granted = greeting.get("instrument", args.instrument)
        print(f"# {where} — instrument {granted}", file=out)
    return control


def _wire_tail_follow(control, fields, args, out) -> int:
    """`wire tail -f`: the last N, then poll `wire.since` for what is new.

    THERE IS NO `wire.follow` VERB. `log.follow` works because the server
    pushes unsolicited `{"event": "log", ...}` lines to a subscribed client;
    the MIDI ring has no equivalent push (§5 of the control-socket design
    lists exactly the verbs that exist, and `wire.follow` is not one of
    them). So this is the client doing what a push would have done, over the
    `wire.since(seq)` verb that already exists — a poll, not a subscription.

    A close is not an end, the same as `log.follow`: this never returns on
    its own. It ends on ^C (caught by `main`) or the server closing the
    connection, which surfaces as a `ProtocolError` the same way it does for
    `log.follow` — deliberately not swallowed here, because a follow that
    silently stopped following would look like it was still working.
    """
    reply = control.request("wire.tail", fields)
    messages = reply.get("messages", [])
    if args.json:
        print(json.dumps(reply, separators=(",", ":")), file=out)
    else:
        render(reply, out)
    if messages:
        cursor = messages[-1]["seq"] + 1
    else:
        # No history to anchor on — ask the ring what "now" is, so following
        # starts from the current moment rather than replaying from zero.
        cursor = control.request("wire.stats", {}).get("messages", 0)
    while True:
        time.sleep(WIRE_FOLLOW_POLL_S)
        since_reply = control.request(
            "wire.since", {"seq": cursor, "limit": WIRE_FOLLOW_LIMIT})
        for item in since_reply.get("messages", []):
            if args.json:
                print(json.dumps(item, separators=(",", ":")), file=out)
            else:
                print(_one_line(item), file=out)
        cursor = since_reply.get("cursor", cursor)


def run(args, out) -> int:
    cmd, fields = request_for(args)
    control = open_connection(args, out)
    try:
        if cmd == "log.follow":
            subscribed = control.request(cmd, fields)
            if args.json:
                print(json.dumps(subscribed, separators=(",", ":")), file=out)
            for event in control.events(timeout=None):
                render_event(event, args.json, out)
            return 0
        if cmd == "wire.tail" and getattr(args, "follow", False):
            return _wire_tail_follow(control, fields, args, out)
        reply = control.request(cmd, fields)
        if args.json:
            print(json.dumps(reply, separators=(",", ":")), file=out)
        else:
            render(reply, out)
        return 0
    finally:
        control.bye()
        control.close()


def main(argv=None, out=None) -> int:
    """`cli.main(standalone_mode=False)` is what makes this a function that
    RETURNS an exit code rather than one that calls `sys.exit` itself —
    every caller here, `tests/test_osmosectl.py` included, wants the former.
    Bare `osmosectl` (no group, no verb) prints `cli`'s own help and exits 0:
    that is `click.Group`'s DEFAULT (`no_args_is_help`, true whenever
    `invoke_without_command` is left false, which it is) — asked for in so
    many words, and nothing here has to arrange it.
    """
    out = sys.stdout if out is None else out
    try:
        return cli.main(args=argv, prog_name="osmosectl", obj=out,
                        standalone_mode=False)
    except click.exceptions.Exit as done:
        # --help, and the bare-command case above: click already printed
        # everything there is to print.
        return done.exit_code
    except click.UsageError as bad:
        # A bad --instrument choice, an unknown verb, a missing SEQ — click's
        # own parsing refusals. `bad.show()` is click's usual "Usage: ...\n
        # Error: ..." on stderr; nothing here reformats it.
        bad.show()
        return bad.exit_code
    except KeyboardInterrupt:
        print(file=out)
        return 0
    except Refused as no:
        print(f"refused: {no}", file=sys.stderr)
        return 1
    except ProtocolError as bad:
        print(f"protocol: {bad}", file=sys.stderr)
        return 1
    except OSError as bad:
        print(f"socket: {bad}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
