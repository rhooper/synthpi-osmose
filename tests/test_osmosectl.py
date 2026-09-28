################################################################################
# test_osmosectl.py — the control-socket CLIENT, against a server written from
# the same spec and by a different hand.
#
# THE SERVER DOES NOT EXIST YET. `scripts/osmosectl.py` was written
# against `docs/superpowers/specs/archive/2026-08-05-control-socket-design.md` while
# `osmose/qt/control.py` was being written by somebody else, so there is no
# implementation for the client to be tested against — which would normally
# mean the socket half goes untested and the first run happens on the Pi.
#
# `FakeControlServer` below is the answer, and it is worth more than a mock. It
# is a SECOND READING OF THE SPEC: it accepts connections, demands a `hello`
# first, echoes every `id`, sends unsolicited events with no `id`, and refuses
# a second `yield` while naming the holder. Where the client and this server
# had to agree on something the spec does not state, the question is written
# down — in `WHERE_THE_SPEC_IS_SILENT` here, and in the client's own VERBS
# table, which is the single place a field name has to change when the real
# server lands and disagrees.
#
# THAT DISAGREEMENT HAPPENED, AND THIS FILE DID NOT CATCH IT. `log.tail` and
# `wire.tail` both guessed `{"n": N}`; the real server settled `{"count": N}`
# (`osmose/control/protocol.py`, 2026-08-05). Every real request either verb
# sent was refused, and this suite stayed green the whole time, because
# `spec_respond` below was ALSO written from the `n` guess — two honest
# readings that happened to agree with each other and both disagreed with the
# server neither had seen yet. `test_client_field_names_match_the_real_server`
# is the fix: it imports `osmose.control.protocol` and asserts every verb this
# client's own `VERBS` table declares matches the real one's argument names, so
# this class of drift fails the suite instead of passing it.
#
# What a fake server still CANNOT prove, stated so a green run is not mistaken
# for one:
#
#   * anything about the panel. Nothing here builds a QML surface, opens a MIDI
#     port or touches the instrument; the fixture is two sockets and a thread.
#   * that a slow client is disconnected (§6). That is the SERVER's bound, and
#     from the client's side it is indistinguishable from any other close.
#
# NO NETWORK: the TCP tests bind 127.0.0.1:0 and connect to whatever the
# kernel handed back. NO HARDWARE, and no display.
################################################################################

import importlib.util
import io
import json
import os
import socket
import stat
import tempfile
import threading
import time
from pathlib import Path

import pytest

from osmose.control import protocol

ROOT = Path(__file__).resolve().parents[1]
CLIENT_SCRIPT = ROOT / "scripts" / "osmosectl.py"


def _client_module():
    """The script, imported by path. It is a script, not a package."""
    spec = importlib.util.spec_from_file_location("_osmosectl", CLIENT_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ctl = _client_module()


#: Every question the spec leaves open that this file had to answer to run at
#: all. Each entry is a place where the fake server below and the real one
#: could differ; the client is written to be tolerant of both where it can be,
#: and to fail loudly where it cannot.
WHERE_THE_SPEC_IS_SILENT = {
    "hello carries no id in §3's example": (
        "so a reply to it may carry none either. The client sends an id and "
        "accepts a reply with or without one; anywhere else, a line with no "
        "`id` and no `event` is a protocol error."),
    "the argument names": (
        "SETTLED 2026-08-05, not silent any more — §5 wrote `log.tail N` and "
        "did not say what the N is CALLED, and the real server has since "
        "settled `count` for both `log.tail` and `wire.tail`. This client "
        "guessed `n` for both and was wrong; see the module docstring above "
        "and test_client_field_names_match_the_real_server below, which is "
        "what would have caught it."),
    "bye": (
        "not stated to be answered. The client sends it and does not wait."),
    "an error's shape beyond error/detail": (
        "§3 shows the two keys; the refusal that must name a `yield` holder "
        "is given no field of its own, so it is printed verbatim."),
    "what an event is called": (
        "§3's one example is {'event': 'log', 'line': '…'}. The client keys "
        "on the ABSENCE of `id`, which is what the spec says is the "
        "discriminator, and prints `line` when there is one."),
}


# ══ A server built from the spec, in a thread ════════════════════════════════

PIECES = ["fade", "clock", "starfield", "aurora", "voices", "molecule", "chain"]


def spec_respond(server, request, conn):
    """§3 and §5, as literally as they can be read. One connection's turn."""
    cmd = request.get("cmd")
    ident = request.get("id")

    def ok(**fields):
        server.say({"id": ident, "ok": True, **fields}, conn)

    def no(error, **fields):
        server.say({"id": ident, "ok": False, "error": error, **fields}, conn)

    if cmd == "hello":
        if server.token is not None and request.get("token") != server.token:
            return no("bad token")
        mode = request.get("instrument", "share")
        if mode not in ("share", "yield", "offline"):
            return no("no such instrument mode", detail=repr(mode))
        if mode != "share" and server.held:
            return no("the instrument is held",
                      detail=f"{server.held} since 12:04:31")
        if mode != "share":
            server.held = request.get("client", "somebody")
        server.greeted.add(id(conn))
        return ok(version="2.5.0", firmware="10.52", preset="alenvers",
                  instrument=mode, clients=[request.get("client", "?")])
    if id(conn) not in server.greeted:
        return no("say hello first")
    if cmd == "status":
        return ok(version="2.5.0", firmware="10.52", preset="alenvers",
                  page="macros", clients=["osmosectl 2.5.0 (share)"])
    if cmd == "saver.list":
        return ok(pieces=PIECES)
    if cmd == "saver.start":
        piece = request.get("piece")
        if piece is not None and piece not in PIECES:
            return no("no such piece", detail=f"have: {', '.join(PIECES)}")
        return ok(piece=piece or "aurora")
    if cmd in ("saver.stop", "midi.pause", "midi.resume", "view.close"):
        return ok()
    if cmd == "view.page":
        return ok(page=request.get("page"))
    if cmd == "view.global":
        return ok(pane=request.get("pane"))
    if cmd == "view.matrix":
        # Joined §5's own table 2026-08-06, the same day CONFIG/FORMULAS
        # left `view.global`'s own `pane` for the grid's corner toggle.
        return ok(mode=request.get("mode"))
    if cmd == "log.tail":
        wanted = request.get("count", 40)
        return ok(lines=[f"12:04:3{i} INFO  [midi] line {i}"
                         for i in range(min(wanted, 4))])
    if cmd == "log.follow":
        return ok(following=True)
    if cmd == "wire.tail":
        return ok(messages=[{"seq": 1, "text": "ch16 cc82 94"}])
    if cmd == "wire.since":
        return ok(messages=[], cursor=request.get("seq"))
    if cmd == "wire.stats":
        return ok(appended=41200, dropped=0, rate="12.4/s")
    if cmd == "wire.dump":
        kind = request.get("format", "midi")
        return ok(path=f"/home/user/ring-20260805-120431.{kind}")
    if cmd == "bye":
        return                                # nothing in §3 says it answers
    return no("unknown verb", detail=repr(cmd))


class FakeControlServer:
    """§3's protocol, over a unix socket or 127.0.0.1:0.

    Several connections at once, because §3's "only one may hold `yield`" is a
    statement about two clients being attached at the same time and cannot be
    tested by a server that serves them one after the other.

    `handle(server, request, conn)` may be replaced to misbehave deliberately —
    a wrong `id`, a reply in two writes, a close mid-sentence. Those are the
    interesting tests: a client that has only ever met a well-behaved server
    has not been tested.
    """

    def __init__(self, *, tcp=False, token=None, handle=None):
        self.token = token
        self.seen = []                        # every request object, in order
        self.handle = handle or spec_respond
        self.held = None                      # who holds yield/offline
        self.greeted = set()
        self.conns = []
        self._dir = None
        if tcp:
            self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.listener.bind(("127.0.0.1", 0))
            self.host, self.port = self.listener.getsockname()
            self.path = None
        else:
            self._dir = tempfile.mkdtemp(prefix="osmctl")
            self.path = Path(self._dir) / "osmose.ctl"
            self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.listener.bind(str(self.path))
            self.host = self.port = None
        self.listener.listen(4)
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            self.conns.append(conn)
            threading.Thread(target=self._converse, args=(conn,),
                             daemon=True).start()

    def _converse(self, conn):
        buffer = b""
        try:
            while True:
                chunk = conn.recv(65536)
                if not chunk:
                    return
                buffer += chunk
                while b"\n" in buffer:
                    line, _, buffer = buffer.partition(b"\n")
                    if not line.strip():
                        continue
                    request = json.loads(line)
                    self.seen.append(request)
                    self.handle(self, request, conn)
        except (OSError, ValueError):
            return

    def say(self, obj, conn):
        conn.sendall((json.dumps(obj) + "\n").encode())

    def close(self):
        for sock in [self.listener, *self.conns]:
            try:
                sock.close()
            except OSError:
                pass
        if self.path is not None:
            self.path.unlink(missing_ok=True)
            os.rmdir(self._dir)


@pytest.fixture
def server():
    made = []

    def build(**kwargs):
        instance = FakeControlServer(**kwargs)
        made.append(instance)
        return instance

    yield build
    for instance in made:
        instance.close()


def drive(running, *argv):
    """Run main() against a server, and hand back (exit code, what it said)."""
    said = io.StringIO()
    where = (["--socket", str(running.path)] if running.path
             else ["--host", running.host, "--port", str(running.port)])
    return ctl.main([*where, "--timeout", "5", *argv], out=said), said.getvalue()


def connect_to(running):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(5)
    sock.connect(str(running.path))
    return sock


# ══ The framing, which needs no socket at all ════════════════════════════════

def test_a_line_split_across_two_reads_is_one_line():
    """The read boundary is not a message boundary, and the kernel picks it.

    This is the failure that never reproduces by hand: a small reply arrives
    whole every time on a unix socket, and the day a 37 KB wire dump goes past
    it the client parses half an object.
    """
    framer = ctl.Framer()
    assert framer.feed(b'{"id": 1, "ok"') == []
    assert framer.pending == '{"id": 1, "ok"'
    assert framer.feed(b': true}\n') == ['{"id": 1, "ok": true}']
    assert framer.pending == ""


def test_one_read_carrying_three_lines_is_three():
    framer = ctl.Framer()
    assert framer.feed(b'{"a": 1}\n{"b": 2}\n{"c": 3}\n') == [
        '{"a": 1}', '{"b": 2}', '{"c": 3}']


def test_a_blank_line_is_not_a_message_and_CRLF_is_tolerated():
    framer = ctl.Framer()
    assert framer.feed(b'\n\n{"a": 1}\r\n\n') == ['{"a": 1}']


def test_the_framer_carries_a_partial_line_across_many_feeds():
    framer = ctl.Framer()
    whole = b'{"id":9,"ok":true,"pieces":["aurora","chain"]}\n'
    seen = []
    for index in range(len(whole)):            # one byte at a time
        seen += framer.feed(whole[index:index + 1])
    assert len(seen) == 1
    assert json.loads(seen[0])["pieces"] == ["aurora", "chain"]


def test_decode_refuses_what_is_not_a_json_object():
    assert ctl.decode('{"ok": true}') == {"ok": True}
    with pytest.raises(ctl.ProtocolError):
        ctl.decode("not json at all")
    with pytest.raises(ctl.ProtocolError):
        ctl.decode('["a", "list"]')


def test_an_event_is_recognised_by_the_ABSENCE_of_an_id():
    """§3: 'unsolicited — NO id, and that is how a client tells them apart'."""
    assert ctl.is_event({"event": "log", "line": "..."})
    assert not ctl.is_event({"id": 7, "ok": True})
    # ...and an object with neither is not an event either. It is unreadable,
    # which `Control` turns into an error rather than a silently dropped line.
    assert not ctl.is_event({"ok": True})


# ══ Matching by id — the thing the spec says is easiest to get wrong ═════════

def paired():
    """Two ends of one connection, for driving `Control` with no server."""
    ours, theirs = socket.socketpair()
    return ctl.Control(ours, timeout=5), theirs


def test_an_event_landing_between_a_request_and_its_answer_is_not_the_answer():
    """THE WHOLE REASON REPLIES CARRY AN `id`.

    A client matching by arrival order takes the `log.follow` line for the
    reply, reports the wrong thing once, and is one message behind for the
    rest of the session. §3 calls this out by name.
    """
    control, other = paired()
    events = []
    control.on_event = events.append
    other.sendall(b'{"event": "log", "line": "12:04:31 INFO [midi] opened"}\n'
                  b'{"id": 1, "ok": true, "pieces": ["aurora"]}\n')
    assert control.request("saver.list")["pieces"] == ["aurora"]
    assert [e["line"] for e in events] == ["12:04:31 INFO [midi] opened"]


def test_a_reply_carrying_an_id_nobody_sent_is_refused():
    control, other = paired()
    other.sendall(b'{"id": 99, "ok": true}\n')
    with pytest.raises(ctl.ProtocolError, match="id 99"):
        control.request("status")


def test_a_line_with_neither_id_nor_event_is_a_protocol_error():
    """Because it cannot be filed. Silently treating it as the reply is how a
    malformed server becomes a client bug six months later."""
    control, other = paired()
    other.sendall(b'{"ok": true, "version": "2.5.0"}\n')
    with pytest.raises(ctl.ProtocolError, match="neither"):
        control.request("status")


def test_a_server_that_closes_mid_reply_says_so_and_names_what_it_held():
    """EOF IS NOT AN ANSWER, and what was in the buffer when it arrived is the
    only clue to where the server got to. The close happens after the request
    goes out, because closing first turns this into a broken pipe on the SEND
    — a different failure, and one that would pass this test for the wrong
    reason.

    THE SERVER READS THE REQUEST BEFORE IT DIES. On Linux a unix socket closed
    with unread data in its receive queue answers the peer's next `recv` with
    ECONNRESET rather than EOF — a different failure again, and the one this
    test hit on the first CI run (2026-09-28); macOS delivers EOF either way.
    A server that got as far as half a reply had read the request."""
    control, other = paired()

    def cut():
        time.sleep(0.1)
        other.recv(65536)
        other.sendall(b'{"id": 1, "ok": tr')
        other.close()

    threading.Thread(target=cut, daemon=True).start()
    with pytest.raises(ctl.ProtocolError, match="closed the connection") as end:
        control.request("status")
    assert '"ok": tr' in str(end.value)


def test_a_reply_arriving_in_two_writes_is_still_one_reply():
    """The socket half of the framing test above, over a real socket."""
    control, other = paired()

    def dribble():
        other.sendall(b'{"id": 1, "ok": true, "lines": ["a",')
        other.sendall(b' "b"]}\n')

    threading.Thread(target=dribble, daemon=True).start()
    assert control.request("log.tail", {"n": 2})["lines"] == ["a", "b"]


def test_a_refusal_is_raised_with_its_error_and_its_detail():
    control, other = paired()
    other.sendall(b'{"id": 1, "ok": false, "error": "no such piece",'
                  b' "detail": "have: aurora, chain"}\n')
    with pytest.raises(ctl.Refused, match="no such piece"):
        control.request("saver.start", {"piece": "nope"})


def test_hello_tolerates_a_reply_with_no_id_and_nothing_else_does():
    """§3's hello example carries no `id` on the REQUEST, so a server built
    from it may answer without one. That tolerance is scoped to the handshake
    — the test above proves an ordinary verb still refuses the same shape."""
    control, other = paired()
    other.sendall(b'{"ok": true, "version": "2.5.0", "instrument": "share"}\n')
    assert control.hello(None, "share", "2.5.0")["version"] == "2.5.0"


def test_a_read_that_never_answers_times_out_rather_than_hanging():
    control, _other = paired()
    control.timeout = 0.2
    with pytest.raises(ctl.ProtocolError, match="no reply within"):
        control.request("status")


# ══ The token ════════════════════════════════════════════════════════════════

def test_a_token_file_anybody_can_read_is_refused(tmp_path):
    """§2: this token opens a socket that can change the instrument's presets.
    The failure mode of a warning here is an open synthesiser."""
    loose = tmp_path / "control.token"
    loose.write_text("deadbeef" * 8)
    loose.chmod(0o644)
    with pytest.raises(SystemExit, match="0644"):
        ctl.read_token(loose, required=True)


def test_a_group_readable_token_file_is_refused_too(tmp_path):
    shared = tmp_path / "control.token"
    shared.write_text("deadbeef" * 8)
    shared.chmod(0o640)
    with pytest.raises(SystemExit, match="chmod 600"):
        ctl.read_token(shared, required=True)


def test_a_0600_token_file_is_read_and_stripped(tmp_path):
    good = tmp_path / "control.token"
    good.write_text("deadbeef" * 8 + "\n")
    good.chmod(0o600)
    assert ctl.read_token(good, required=True) == "deadbeef" * 8
    assert stat.S_IMODE(good.stat().st_mode) == 0o600


def test_an_empty_token_file_is_refused(tmp_path):
    empty = tmp_path / "control.token"
    empty.write_text("   \n")
    empty.chmod(0o600)
    with pytest.raises(SystemExit, match="empty"):
        ctl.read_token(empty, required=True)


def test_a_missing_token_is_fatal_for_TCP_and_fine_for_the_unix_socket(tmp_path):
    absent = tmp_path / "control.token"
    with pytest.raises(SystemExit, match="TCP connection needs one"):
        ctl.read_token(absent, required=True)
    assert ctl.read_token(absent, required=False) is None


def test_a_token_on_the_COMMAND_LINE_is_refused_by_name():
    """§2: /proc/*/cmdline is world-readable on the Pi. The flag exists only
    so that typing it produces a sentence instead of an unknown-argument
    error — and argparse's own prefix matching would otherwise have read
    `--token X` as `--token-file X`, which fails for the wrong reason."""
    with pytest.raises(SystemExit, match="refused, deliberately"):
        ctl.main(["--token", "deadbeef", "status"])


# ══ End to end, against the fake server ══════════════════════════════════════

def test_status_over_the_unix_socket(server):
    code, said = drive(server(), "status")
    assert code == 0
    assert "preset: alenvers" in said
    assert "firmware: 10.52" in said


def test_the_handshake_comes_first_and_carries_the_client_and_the_mode(server):
    running = server()
    drive(running, "status")
    hello = running.seen[0]
    assert hello["cmd"] == "hello"
    assert hello["instrument"] == "share"       # §3: the default is the no-op
    assert hello["client"].startswith("osmosectl ")
    assert "token" not in hello                 # §2: never over the unix socket
    assert running.seen[1]["cmd"] == "status"


def test_json_prints_the_protocol_and_the_default_prints_prose(server):
    code, raw = drive(server(), "--json", "status")
    assert code == 0
    objects = [json.loads(line) for line in raw.splitlines()]
    assert objects[0]["ok"] is True and objects[0]["version"] == "2.5.0"
    assert objects[1]["preset"] == "alenvers"

    _code, prose = drive(server(), "status")
    assert not prose.startswith("{")
    assert "clients:" in prose


def test_a_global_option_is_accepted_AFTER_the_verb_too(server):
    """`osmosectl status --json` is what a hand types, and argparse's own
    parents= machinery would have had the leaf's default overwrite the
    top-level value. DEFAULTS is applied after parsing for that reason."""
    code, raw = drive(server(), "status", "--json")
    assert code == 0
    assert json.loads(raw.splitlines()[1])["preset"] == "alenvers"


#: Every verb a hand can type, with the object it must put on the wire. THE
#: FIELD NAMES ARE A GUESS — see WHERE_THE_SPEC_IS_SILENT — and this list is
#: where the guess is pinned, so the day the real server disagrees the edit is
#: one table in the client and this column here.
VERB_CASES = [
    (["saver", "list"], {"cmd": "saver.list"}),
    (["saver", "start", "aurora"], {"cmd": "saver.start", "piece": "aurora"}),
    (["saver", "start"], {"cmd": "saver.start"}),
    (["saver", "stop"], {"cmd": "saver.stop"}),
    (["midi", "pause"], {"cmd": "midi.pause"}),
    (["midi", "resume"], {"cmd": "midi.resume"}),
    (["view", "page", "fx"], {"cmd": "view.page", "page": "fx"}),
    (["view", "global", "diagnostics"],
     {"cmd": "view.global", "pane": "diagnostics"}),
    (["view", "global", "patch"], {"cmd": "view.global", "pane": "patch"}),
    (["view", "matrix", "config"], {"cmd": "view.matrix", "mode": "config"}),
    (["view", "close"], {"cmd": "view.close"}),
    (["log", "tail", "3"], {"cmd": "log.tail", "count": 3}),
    (["wire", "tail", "60"], {"cmd": "wire.tail", "count": 60}),
    (["wire", "since", "41200"], {"cmd": "wire.since", "seq": 41200}),
    (["wire", "stats"], {"cmd": "wire.stats"}),
    (["wire", "dump", "json"], {"cmd": "wire.dump", "format": "json"}),
    (["wire", "dump"], {"cmd": "wire.dump", "format": "midi"}),
    (["status"], {"cmd": "status"}),
]


@pytest.mark.parametrize("argv,expected", VERB_CASES,
                         ids=lambda v: " ".join(v) if isinstance(v, list) else "")
def test_every_verb_reaches_the_wire_in_the_shape_VERBS_declares(
        server, argv, expected):
    running = server()
    code, _said = drive(running, *argv)
    assert code == 0
    sent = running.seen[1]                      # [0] is the hello
    assert sent == {"id": sent["id"], **expected}
    assert set(expected) - {"cmd"} <= set(ctl.VERBS[expected["cmd"]])


def test_every_verb_in_the_client_is_covered_by_a_case_above():
    """Non-vacuity for the table. A verb nobody types is a verb nobody tests,
    and this suite has been bitten by a check that matched nothing before."""
    typed = {expected["cmd"] for _argv, expected in VERB_CASES}
    untested = set(ctl.VERBS) - typed - {"hello", "bye", "log.follow"}
    assert not untested, f"no case drives {sorted(untested)}"
    assert typed <= set(ctl.VERBS)


def test_client_field_names_match_the_real_server():
    """THE TEST THIS SUITE WAS MISSING. `spec_respond` above and the client's
    own `VERBS` table were both written from the same guess at the argument
    names §5 leaves unstated — so a green run here never meant the guess was
    RIGHT, only that the two guesses agreed with each other. `log.tail` and
    `wire.tail` both guessed `n`; the real server settled `count`
    (`osmose/control/protocol.py`), and every real request either verb sent
    was refused for as long as nobody ran this client against the real thing.

    This asks the real, pure protocol module directly — no fake server, no
    Qt, nothing built from the same guess as the client — so a future drift
    fails HERE rather than passing quietly a second time.
    """
    # hello/bye are handled by hand in Control.hello()/bye(), never through
    # request_for()'s VERBS-driven path — see the module docstring above —
    # so the client's VERBS entries for them are not a claim about the wire
    # and comparing them would fail on a distinction that carries no bug.
    # A SUBSET, not equality. The real server can carry optional args this
    # CLI chooses not to expose (`wire.since`'s `limit`, `wire.dump`'s
    # `port`, `log.follow`'s `on`/`backlog`) and that is a feature gap, not
    # a bug — the server just uses its own default. The actual bug class is
    # the other direction: the client sending a name the server has never
    # heard of, which `Verb.parse` refuses outright. That is what `n` vs
    # `count` was.
    shared = (set(ctl.VERBS) & set(protocol.VERBS)) - {"hello", "bye"}
    assert shared, "no verb name is shared at all — something is very wrong"
    unrecognised = {}
    for name in sorted(shared):
        client_args = set(ctl.VERBS[name])
        real_args = {arg.name for arg in protocol.VERBS[name].args}
        extra = client_args - real_args
        if extra:
            unrecognised[name] = {"client sends": extra, "server takes": real_args}
    assert not unrecognised, (
        f"client sends a field name the real server does not declare, which "
        f"Verb.parse refuses outright: {unrecognised}")


def test_a_refusal_names_the_reason_and_exits_nonzero(server, capsys):
    code, _said = drive(server(), "saver", "start", "nonesuch")
    assert code == 1
    complaint = capsys.readouterr().err
    assert "no such piece" in complaint
    assert "aurora" in complaint                # the detail is printed too


def test_a_rejected_hello_stops_before_the_verb_is_tried(server, capsys):
    """A handshake that fails must not leave the verb looking like the cause,
    and §3 says nothing is served until hello succeeds."""
    running = server(token="the-right-one")     # no token can be sent on a
    code, _said = drive(running, "status")      # unix socket, so it cannot pass
    assert code == 1
    assert "bad token" in capsys.readouterr().err
    assert [request["cmd"] for request in running.seen] == ["hello"]


def test_a_second_yield_is_refused_and_the_refusal_names_the_holder(server):
    """§3: 'a refusal that does not say who is holding the thing is an
    invitation to guess'. The client prints `detail` verbatim, because the
    spec gives the holder no field of its own."""
    running = server()
    first = ctl.Control(connect_to(running), timeout=5)
    try:
        assert first.hello(None, "yield", "one")["instrument"] == "yield"
        second = ctl.Control(connect_to(running), timeout=5)
        with pytest.raises(ctl.Refused, match="held") as refusal:
            second.hello(None, "offline", "two")
        assert "one since" in str(refusal.value)
        second.close()
    finally:
        first.close()


def test_yield_is_announced_and_share_says_nothing(server):
    """§3: share is the no-op, so a client saying nothing about the instrument
    changes nothing — and the transcript must not imply otherwise. §4 draws the
    badge for the other two for the same reason."""
    _code, quiet = drive(server(), "view", "close")
    assert "instrument" not in quiet
    _code, loud = drive(server(), "--instrument", "yield", "view", "close")
    assert "instrument yield" in loud


def test_a_list_of_strings_renders_one_per_line(server):
    _code, said = drive(server(), "log", "tail", "4")
    assert said.splitlines()[0] == "lines:"
    assert "  12:04:30 INFO  [midi] line 0" in said.splitlines()


def test_a_reply_with_no_payload_renders_as_ok(server):
    _code, said = drive(server(), "midi", "pause")
    assert said.strip() == "ok"


def test_wire_dump_hands_back_the_path_it_wrote(server):
    _code, said = drive(server(), "wire", "dump", "json")
    assert "ring-20260805-120431.json" in said


# ══ Following a stream ═══════════════════════════════════════════════════════

def test_log_follow_prints_events_as_they_arrive(server):
    """The events carry no `id`, so nothing about them can be matched — they
    are recognised by that absence and printed as they land."""
    def stream(running, request, conn):
        spec_respond(running, request, conn)
        if request.get("cmd") == "log.follow":
            for index in range(3):
                running.say({"event": "log",
                             "line": f"12:04:3{index} WARN  [midi] busy"}, conn)
            conn.close()

    code, said = drive(server(handle=stream), "log", "follow")
    assert [line for line in said.splitlines() if "WARN" in line] == [
        "12:04:30 WARN  [midi] busy",
        "12:04:31 WARN  [midi] busy",
        "12:04:32 WARN  [midi] busy"]
    # A CLOSE IS NOT AN END. Returning 0 here would read as "there is no more
    # log", which is a different claim from "the app went away".
    assert code == 1


def test_wire_tail_follow_polls_since_for_new_messages(server, monkeypatch):
    """`wire tail -f`: THERE IS NO `wire.follow` VERB, unlike `log.follow` —
    nothing pushes MIDI events to a plain client, so the follow is a client
    poll over `wire.since`. Patched to zero delay so the test does not wait
    on the real interval; the fake server answers one round of `wire.since`
    with something new and then closes, proving a found message prints and a
    close still ends the follow the same way `log.follow`'s does."""
    rounds = {"since": 0}

    def handle(running, request, conn):
        cmd = request.get("cmd")
        if cmd == "wire.tail":
            running.say({"id": request["id"], "ok": True,
                         "messages": [{"seq": 5, "text": "ch16 cc82 94"}]},
                        conn)
            return
        if cmd == "wire.since":
            rounds["since"] += 1
            if rounds["since"] == 1:
                running.say({"id": request["id"], "ok": True, "cursor": 7,
                             "messages": [{"seq": 6, "text": "ch1 cc7 100"}]},
                            conn)
            else:
                conn.close()          # the second poll finds the app gone
            return
        spec_respond(running, request, conn)

    monkeypatch.setattr(ctl, "WIRE_FOLLOW_POLL_S", 0)
    code, said = drive(server(handle=handle), "wire", "tail", "5", "-f")
    assert "ch16 cc82 94" in said     # the initial tail, printed once
    assert "ch1 cc7 100" in said      # what the follow polled up
    # A CLOSE IS NOT AN END — same shape and same reason as log.follow's own
    # test: returning 0 here would claim the ring stopped rather than the
    # app going away.
    assert code == 1


def test_a_reply_arriving_mid_stream_answers_nothing_and_is_refused(server):
    def stray(running, request, conn):
        spec_respond(running, request, conn)
        if request.get("cmd") == "log.follow":
            running.say({"id": 41, "ok": True}, conn)

    code, _said = drive(server(handle=stray), "log", "follow")
    assert code == 1


# ══ TCP, the token, and the bind ═════════════════════════════════════════════

def test_tcp_sends_the_token_from_the_file(server, tmp_path):
    token = tmp_path / "control.token"
    token.write_text("f00dcafe" * 8)
    token.chmod(0o600)
    running = server(tcp=True, token="f00dcafe" * 8)
    code = ctl.main(["--host", running.host, "--port", str(running.port),
                     "--token-file", str(token), "--timeout", "5", "status"],
                    out=io.StringIO())
    assert code == 0
    assert running.seen[0]["token"] == "f00dcafe" * 8


def test_tcp_with_no_token_file_refuses_before_it_connects(server, tmp_path):
    running = server(tcp=True, token="anything")
    with pytest.raises(SystemExit, match="TCP connection needs one"):
        ctl.main(["--host", running.host, "--port", str(running.port),
                  "--token-file", str(tmp_path / "absent"), "status"])
    assert running.seen == []                   # it never got that far


def test_a_bad_token_over_tcp_is_a_refusal_and_not_a_crash(server, tmp_path,
                                                           capsys):
    token = tmp_path / "control.token"
    token.write_text("wrong")
    token.chmod(0o600)
    running = server(tcp=True, token="right")
    code = ctl.main(["--host", running.host, "--port", str(running.port),
                     "--token-file", str(token), "--timeout", "5", "status"],
                    out=io.StringIO())
    assert code == 1
    assert "bad token" in capsys.readouterr().err


# ══ Where the socket is ══════════════════════════════════════════════════════

def test_the_fallback_order_is_the_specs_and_mirrors_the_SERVERs_rule(
        tmp_path, monkeypatch):
    """§1, in order. The client picks by the same PREDICATE the app uses, not
    by looking for a live socket — see `socket_candidates`. A machine can
    easily have a stale $TMPDIR socket from an older run while the app listens
    on /run/osmose, and "the first path that has a socket on it" would connect
    to the wrong one and look exactly like success."""
    run_dir = tmp_path / "run" / "osmose"
    run_dir.mkdir(parents=True)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    tmp = tmp_path / "tmp"
    tmp.mkdir()
    monkeypatch.setenv("TMPDIR", str(tmp))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(xdg))

    monkeypatch.setattr(ctl, "RUN_DIR", run_dir)
    assert ctl.resolve_socket() == run_dir / "osmose.ctl"

    monkeypatch.setattr(ctl, "RUN_DIR", tmp_path / "no-such-run")
    assert ctl.resolve_socket() == xdg / "osmose.ctl"

    monkeypatch.delenv("XDG_RUNTIME_DIR")
    assert ctl.resolve_socket() == tmp / f"osmose-{os.getuid()}.ctl"


def test_an_unreachable_socket_says_where_it_looked(tmp_path, monkeypatch):
    """A socket nobody can find is the same as a socket that is not there —
    this project's standing rule that *missing* and *not stated* must not look
    alike, applied to the client end."""
    monkeypatch.setattr(ctl, "RUN_DIR", tmp_path / "no-such-run")
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    with pytest.raises(SystemExit, match="cannot reach the control socket"):
        ctl.main(["status"])


def test_a_named_socket_that_is_not_there_is_reported_as_itself(tmp_path):
    with pytest.raises(SystemExit, match=str(tmp_path / "nope.ctl")):
        ctl.main(["--socket", str(tmp_path / "nope.ctl"), "status"])


# ══ What this file is honest about ═══════════════════════════════════════════

def test_the_ambiguities_are_written_down_rather_than_decided_in_silence():
    """This file's own non-vacuity. Every entry is a place where two honest
    readings of the spec do not interoperate; deleting the record without
    settling the question is what this asserts against."""
    assert len(WHERE_THE_SPEC_IS_SILENT) >= 5
    assert all(reason for reason in WHERE_THE_SPEC_IS_SILENT.values())


def test_this_client_is_out_of_scope_for_the_MIDI_PORT_lint():
    """...and it was IN scope on the first run, through its own docstring.

    `test_probe_ports.py` globs this directory and matches the four opener
    calls AS SOURCE TEXT, anywhere in the file. Naming them in prose — to
    explain why this client has none — put `osmosectl.py` on that list, and it
    then failed for having no MIDI port announcement, which it cannot honestly
    have: there is no wire here to name.

    ASKING THE LINT'S OWN PREDICATE, rather than keeping a copy of the tuple,
    is the point. A second copy could not have caught this at all — writing the
    openers into this file to check for them is the same mistake one directory
    across. If a MIDI port is ever genuinely opened here, this fails and the
    answer is to name the wire, not to edit the list.
    """
    import test_probe_ports

    in_scope = [path.name for path in test_probe_ports.scripts_that_open_a_port()]
    assert in_scope, "the lint matches nothing at all — check OPENERS"
    assert CLIENT_SCRIPT.name not in in_scope
