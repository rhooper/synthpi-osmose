################################################################################
# test_control_protocol.py — the half of the control socket that needs nothing.
#
# No display, no socket, no instrument: `osmose/control/` is pure by the
# layering rule, so every rule in it can be provoked with two strings. What the
# verbs actually reach is `tests/test_control_server.py`, which binds a real
# unix socket in `tmp_path`.
#
# The refusals are tested as hard as the successes, and harder in one place: a
# token compared with `==` and a token compared with `compare_digest` both
# accept the right token, so the only test that can tell them apart is the one
# that reads which function is called.
################################################################################

import json
import os
import re
import stat

import pytest

from osmose.control import auth, paths, protocol

# ── Framing ───────────────────────────────────────────────────────────────────


def test_encode_is_one_line_of_utf8_with_the_newline_on_it():
    line = protocol.encode({"ok": True, "piece": "aurora"})
    assert line.endswith(b"\n")
    assert line.count(b"\n") == 1
    assert json.loads(line) == {"ok": True, "piece": "aurora"}


def test_a_reader_reassembles_a_request_split_across_reads():
    """A SOCKET DOES NOT DELIVER LINES, and this is the whole reason
    `LineReader` exists rather than a `readAll().split()`."""
    reader = protocol.LineReader()
    assert reader.feed(b'{"cmd": "sta') == []
    assert reader.pending == 12
    assert reader.feed(b'tus"}\n') == ['{"cmd": "status"}']
    assert reader.pending == 0


def test_a_reader_hands_back_several_requests_from_one_read():
    reader = protocol.LineReader()
    assert reader.feed(b'{"a":1}\n{"b":2}\n') == ['{"a":1}', '{"b":2}']


def test_a_reader_drops_blank_lines_rather_than_calling_them_requests():
    """`nc` sends one every time somebody leans on return."""
    assert protocol.LineReader().feed(b"\n\n  \n") == []


def test_a_line_with_no_newline_in_it_is_refused_at_the_ceiling():
    """The ONLY case a completed-line check cannot see: a peer that never
    sends a newline at all."""
    reader = protocol.LineReader(limit=32)
    with pytest.raises(protocol.Refused) as caught:
        reader.feed(b"x" * 64)
    assert caught.value.error == protocol.BAD_REQUEST
    # ...and the buffer is dropped, so the connection has no half-line left to
    # resynchronise against. There is no resynchronising a newline-framed
    # stream once a newline is missing.
    assert reader.pending == 0


# ── Interpreting a line ───────────────────────────────────────────────────────


def test_the_id_comes_back_even_when_the_verb_is_nonsense():
    """A client that sent id 7 must get 7 back or it has an outstanding
    request it can never retire. Only a line that is not an object at all can
    answer with no id, because there was nowhere to read one from."""
    reply = protocol.failure(7, protocol.UNKNOWN_VERB, "nope")
    assert reply["id"] == 7 and reply["ok"] is False


@pytest.mark.parametrize("line,error", [
    ("not json at all", protocol.BAD_REQUEST),
    ("[1, 2, 3]", protocol.BAD_REQUEST),
    ('{"id": 1}', protocol.BAD_REQUEST),
    ('{"cmd": ""}', protocol.BAD_REQUEST),
    ('{"cmd": 7}', protocol.BAD_REQUEST),
    ('{"cmd": "saver.explode"}', protocol.UNKNOWN_VERB),
])
def test_a_line_that_cannot_be_a_request_says_which_way(line, error):
    with pytest.raises(protocol.Refused) as caught:
        protocol.interpret(line)
    assert caught.value.error == error


def test_a_verb_with_no_arguments_parses_to_an_empty_dict():
    request = protocol.interpret('{"id": 3, "cmd": "status"}')
    assert (request.id, request.cmd, request.args) == (3, "status", {})


def test_an_argument_default_is_applied_rather_than_left_absent():
    """`log.tail` with no count is 50, and the HANDLER must never have to
    write `args.get("count", 50)` — a default in two places is a default that
    drifts."""
    request = protocol.interpret('{"cmd": "log.tail"}')
    assert request.args == {"count": 50}


@pytest.mark.parametrize("line", [
    '{"cmd": "view.page"}',                       # required, missing
    '{"cmd": "view.page", "page": 4}',            # wrong type
    '{"cmd": "log.tail", "count": "50"}',         # wrong type
    '{"cmd": "log.tail", "count": 0}',            # under the floor
    '{"cmd": "log.tail", "count": 99999}',        # over the ceiling
    '{"cmd": "hello", "instrument": "borrow"}',   # not a mode
    '{"cmd": "wire.dump", "format": "csv"}',      # not a format
])
def test_a_bad_argument_is_refused_and_says_so(line):
    with pytest.raises(protocol.Refused) as caught:
        protocol.interpret(line)
    assert caught.value.error == protocol.BAD_ARGUMENT


def test_a_boolean_is_not_an_integer_here_whatever_python_thinks():
    """`isinstance(True, int)` is True in Python, so a count of `true` would
    be accepted as 1 by any check written the obvious way."""
    with pytest.raises(protocol.Refused) as caught:
        protocol.interpret('{"cmd": "log.tail", "count": true}')
    assert "boolean" in caught.value.detail


def test_a_refusal_over_choices_NAMES_them():
    """An error that says only 'bad mode' makes the reader go and find the
    list, and the list is three words long."""
    with pytest.raises(protocol.Refused) as caught:
        protocol.interpret('{"cmd": "hello", "instrument": "borrow"}')
    for mode in protocol.MODES:
        assert mode in caught.value.detail


# ── The verb table as data ────────────────────────────────────────────────────


def test_every_verb_the_design_lists_for_phase_1_and_2_is_in_the_table():
    """§5 of `docs/superpowers/specs/archive/2026-08-05-control-socket-design.md`
    (phase 1) plus the three `midi.*` verbs of
    `docs/superpowers/specs/archive/2026-08-05-midi-proxy-design.md` §3 (phase 2,
    landed 2026-08-05), written out. A verb quietly dropped during
    implementation would otherwise show up first as a client getting
    `unknown verb` off documentation that says it exists.

    `view.global` JOINED THE TABLE 2026-08-06, alongside `GlobalView` itself
    (docs/superpowers/specs/archive/2026-08-06-global-nav-design.md) — the socket's
    own route to the new DEVICE/DIAGNOSTICS surface, the same shape
    `view.detail` gave `PatchDetail` that day. `view.detail` LEFT THE TABLE
    the same day `PatchDetail` retired into `InfoView`: DIAGNOSTICS/PATCH/
    CONFIG joined DEVICE as four values of `view.global`'s own `pane`
    argument, rather than keeping a second verb for a screen that no longer
    exists apart from the one `view.global` already opens.

    `view.matrix` JOINED THE TABLE HOURS LATER THE SAME DAY, when CONFIG and
    FORMULAS left `view.global`'s own `pane` for `MatrixEditor.qml`'s own
    corner toggle — a socket client reaching the grid's `points` page had no
    way to ask for anything but the plain grid, where a finger could already
    reach all three (grid/config/formulas) with one tap.
    """
    assert set(protocol.verb_names()) == {
        "hello", "bye", "status",
        "saver.list", "saver.start", "saver.stop",
        "midi.pause", "midi.resume",
        "midi.subscribe", "midi.unsubscribe", "midi.send",
        "view.page", "view.global", "view.matrix", "view.close",
        "log.tail", "log.follow",
        "wire.tail", "wire.since", "wire.stats", "wire.dump",
    }


def test_the_argument_names_are_the_ONES_THE_OWNER_SETTLED():
    """§5 writes `log.tail N` and `view.page NAME` and never says what the
    arguments are CALLED — the gap where two honest readings do not
    interoperate. Settled 2026-08-05, and written out here so a rename is a
    visible edit to a table rather than a client that stops working.

    `count` in BOTH tail verbs: two tail verbs that disagreed with each other
    would be the worst possible place to save two characters.

    `midi.subscribe`/`midi.unsubscribe`/`midi.send` are phase 2, settled the
    same day by `docs/superpowers/specs/archive/2026-08-05-midi-proxy-design.md` §3:
    `messages` is a LIST — see the spec's own amendment on batching — never
    a singular `message`."""
    expected = {
        "hello": {"token", "client", "instrument"},
        "bye": set(), "status": set(),
        "saver.list": set(), "saver.start": {"piece"}, "saver.stop": set(),
        "midi.pause": set(), "midi.resume": set(),
        "midi.subscribe": {"on"}, "midi.unsubscribe": set(),
        "midi.send": {"port", "messages"},
        "view.page": {"page"},
        "view.global": {"pane"}, "view.matrix": {"mode"}, "view.close": set(),
        "log.tail": {"count"}, "log.follow": {"on", "backlog"},
        "wire.tail": {"count"}, "wire.since": {"seq", "limit"},
        "wire.stats": set(), "wire.dump": {"format", "port"},
    }
    assert {name: {arg.name for arg in verb.args}
            for name, verb in protocol.VERBS.items()} == expected


def test_saver_start_takes_an_OPTIONAL_piece():
    """Absent means "whatever is next", which is the same request the idle
    timeout makes — so it must not be a required argument."""
    assert protocol.interpret('{"cmd": "saver.start"}').args == {"piece": None}
    assert protocol.interpret(
        '{"cmd": "saver.start", "piece": "aurora"}').args == {"piece": "aurora"}


def test_hello_is_an_ORDINARY_request_and_carries_an_id():
    """§3's example omitted it and contradicted its own rule two lines up: the
    ABSENCE of an id is how an event is told from a reply, so a hello reply
    with no id is indistinguishable from an event by the stated rule."""
    request = protocol.interpret('{"id": 1, "cmd": "hello"}')
    assert request.id == 1
    assert protocol.success(request.id, version=1)["id"] == 1


def test_the_mode_refusal_carries_the_holder_as_FIELDS_and_as_prose():
    """A refusal that does not say who is holding the thing is an invitation
    to guess — and the guess on a one-user appliance is 'it must be stuck',
    followed by a restart of the app that was working perfectly.

    BOTH forms, because a prose-only field cannot be ACTED on: a client that
    wanted to wait for the holder to let go would have to parse English."""
    holder = protocol.Session(client="osmosectl 2.6.1", mode="yield")
    reply = protocol.held_by(1, holder, "14:02:11")
    assert reply["id"] == 1 and reply["ok"] is False
    assert reply["error"] == "instrument held"
    assert reply["holder"] == {"client": "osmosectl 2.6.1", "mode": "yield",
                               "since": "14:02:11"}
    for part in ("osmosectl 2.6.1", "yield", "14:02:11"):
        assert part in reply["detail"]


def test_every_verb_says_what_it_does():
    """`status` reports the table, so a client with no documentation can ask
    the socket what it can say — which is only worth having if the summaries
    are really there."""
    for name, verb in protocol.VERBS.items():
        assert verb.summary.strip(), "%s has no summary" % name


def test_hello_is_the_ONLY_verb_served_before_the_handshake():
    ungreeted = [name for name, verb in protocol.VERBS.items()
                 if not verb.greeted]
    assert ungreeted == ["hello"]


def test_there_is_no_generic_invoker():
    """§5 and §8: `view.*` is a NAMED SET and never 'invoke any slot by
    objectName'. A generic invoker is an unbounded surface no test can sweep,
    and the press sweep is this project's evidence that a control works."""
    for name in protocol.verb_names():
        assert name not in ("invoke", "call", "eval", "set", "qml")


# ── The handshake ─────────────────────────────────────────────────────────────


def test_nothing_is_served_before_hello():
    session = protocol.Session()
    with pytest.raises(protocol.Refused) as caught:
        session.check_greeted("status")
    assert caught.value.error == protocol.NEEDS_HELLO
    session.check_greeted("hello")            # ...and this one is


def test_share_is_the_default_because_it_is_the_no_op():
    assert protocol.Session().mode == "share"
    assert protocol.DEFAULT_MODE == "share"
    assert protocol.interpret('{"cmd": "hello"}').args["instrument"] == "share"


def test_only_yield_and_offline_are_exclusive():
    assert protocol.EXCLUSIVE == {"yield", "offline"}
    assert "share" not in protocol.EXCLUSIVE


def test_the_unix_socket_never_asks_for_a_token():
    """Reaching it already required being the app's own user."""
    session = protocol.Session(needs_token=False)
    session.authenticate(None, "the-real-token", auth.matches)


def test_a_tcp_session_refuses_a_missing_or_wrong_token_IDENTICALLY():
    """Saying which would tell an unauthenticated peer whether the app has a
    token file at all."""
    session = protocol.Session(peer="10.0.0.4:51000", needs_token=True)
    details = set()
    for given in (None, "", "wrong", 7, {"a": 1}):
        with pytest.raises(protocol.Refused) as caught:
            session.authenticate(given, "the-real-token", auth.matches)
        assert caught.value.error == protocol.BAD_TOKEN
        details.add(caught.value.detail)
    assert len(details) == 1, "the refusals differ: %s" % details


def test_a_tcp_session_accepts_the_right_token():
    session = protocol.Session(peer="10.0.0.4:51000", needs_token=True)
    session.authenticate("the-real-token", "the-real-token", auth.matches)


def test_the_comparison_really_is_the_constant_time_one(monkeypatch):
    """The one rule here that no input can demonstrate: `==` and
    `compare_digest` agree on every value, so the only way to tell them apart
    is to watch which one is called."""
    import hmac as hmac_module

    called = []
    real = hmac_module.compare_digest
    monkeypatch.setattr(hmac_module, "compare_digest",
                        lambda a, b: called.append((a, b)) or real(a, b))
    assert auth.matches("abc", "abc") is True
    assert called == [("abc", "abc")]


def test_a_session_describes_itself_the_way_the_panel_shows_it():
    """`since` IS A TIME OF DAY AND NOT AN EPOCH FLOAT, which is what the
    spec's own refusal example shows and what a person can act on.

    This test pinned the float, and so pinned the bug: `status` printed
    `"since": 1785952529.657851` on the very connection the mode refusal
    described as `since 14:02:11`, because the formatting lived in the
    refusal path alone. Asserted by SHAPE rather than by the literal
    `19:20:34`, which is only that clock in one timezone.
    """
    session = protocol.Session(peer="unix", client="osmosectl 2.5.0",
                               mode="yield", since=1234.0)
    described = session.describe()
    assert described["client"] == "osmosectl 2.5.0"
    assert described["peer"] == "unix"
    assert described["instrument"] == "yield"
    assert re.fullmatch(r"\d{2}:\d{2}:\d{2}", described["since"]), described


def test_the_refusal_and_the_listing_agree_about_since():
    """The two callers of `stamp()`. They were two `strftime` calls, and only
    one of them existed — which is the whole defect above."""
    session = protocol.Session(peer="unix", client="c", mode="yield",
                               since=1234.0)
    assert session.describe()["since"] == session.stamp()


def test_a_client_that_named_itself_nothing_is_still_named():
    """The panel lists who is attached, and a blank cell there reads as a
    rendering fault rather than as an anonymous client."""
    assert protocol.Session().describe()["client"] == "anonymous"


# ── Replies and events ────────────────────────────────────────────────────────


def test_an_unsolicited_line_has_NO_id_and_that_is_the_whole_contract():
    line = protocol.event("log", line="12:04:31.882 INFO  [midi] hello")
    assert "id" not in line and line["event"] == "log"


def test_a_reply_with_no_id_omits_the_key_rather_than_sending_null():
    """A `null` id is a value, and a client keying its outstanding table on it
    would file two unrelated replies under the same key."""
    assert "id" not in protocol.success(None, ok=True)


# ── The token file ────────────────────────────────────────────────────────────


def test_a_missing_token_file_raises_and_says_how_to_make_one(tmp_path):
    """A TCP LISTENER WITH NO TOKEN FILE IS FATAL, NOT A WARNING — the
    failure mode of a warning is an open synthesiser."""
    with pytest.raises(auth.TokenError) as caught:
        auth.read_token(tmp_path / "control.token")
    assert "--control-token-init" in str(caught.value)


def test_a_token_readable_by_anybody_else_is_refused(tmp_path):
    path = tmp_path / "control.token"
    path.write_text("deadbeef\n")
    os.chmod(path, 0o644)
    with pytest.raises(auth.TokenError) as caught:
        auth.read_token(path)
    assert "chmod 600" in str(caught.value)


def test_an_empty_token_file_is_refused(tmp_path):
    path = tmp_path / "control.token"
    path.write_text("   \n")
    os.chmod(path, 0o600)
    with pytest.raises(auth.TokenError):
        auth.read_token(path)


def test_ensure_token_writes_64_hex_characters_at_0600(tmp_path):
    path = tmp_path / "sub" / "control.token"
    token = auth.ensure_token(path)
    assert len(token) == auth.TOKEN_BYTES * 2
    int(token, 16)                                  # it really is hex
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_ensure_token_is_idempotent_and_never_regenerates_silently(tmp_path):
    """A second `--control-token-init` must not invalidate a token already
    copied to the other machine."""
    path = tmp_path / "control.token"
    first = auth.ensure_token(path)
    assert auth.ensure_token(path) == first


def test_the_token_path_is_under_a_given_home(tmp_path):
    assert auth.token_path(tmp_path) == tmp_path / ".osmose" / "control.token"


# ── Where the socket goes ─────────────────────────────────────────────────────


def test_an_explicit_path_always_wins(tmp_path):
    chosen = paths.resolve_socket(tmp_path / "here.ctl", env={})
    assert chosen.path == tmp_path / "here.ctl"
    assert "--socket" in chosen.why


def test_the_run_dir_is_taken_when_it_exists_and_is_writable(tmp_path):
    run = tmp_path / "run-osmose"
    run.mkdir()
    chosen = paths.resolve_socket(env={}, run_dir=run)
    assert chosen.path == run / paths.SOCKET_NAME


def test_a_run_dir_that_is_not_writable_is_NOT_taken(tmp_path):
    """Both conditions, because a directory `install.sh` made for a different
    user exists and cannot be bound in — and Qt reports that as a bare
    `QLocalServer::listen: Permission denied` with no path in it."""
    run = tmp_path / "run-osmose"
    run.mkdir(mode=0o500)
    try:
        chosen = paths.resolve_socket(env={"TMPDIR": str(tmp_path)},
                                      run_dir=run)
        assert chosen.path.parent == tmp_path
    finally:
        os.chmod(run, 0o700)


def test_xdg_runtime_dir_comes_before_tmp(tmp_path):
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    chosen = paths.resolve_socket(env={"XDG_RUNTIME_DIR": str(xdg),
                                       "TMPDIR": str(tmp_path)},
                                  run_dir=tmp_path / "nope")
    assert chosen.path == xdg / paths.SOCKET_NAME


def test_the_tmp_fallback_carries_the_uid_because_tmp_is_SHARED(tmp_path):
    chosen = paths.resolve_socket(env={"TMPDIR": str(tmp_path)},
                                  run_dir=tmp_path / "nope")
    assert chosen.path.name == "osmose-%d.ctl" % os.getuid()


def test_every_rule_says_which_one_it_was(tmp_path):
    """`why` is what the banner prints, and it is the half that tells somebody
    whether to go and re-run install.sh."""
    for endpoint in (paths.resolve_socket(tmp_path / "x.ctl", env={}),
                     paths.resolve_socket(env={"TMPDIR": str(tmp_path)},
                                          run_dir=tmp_path / "nope")):
        assert endpoint.why.strip()
        assert str(endpoint.path) in str(endpoint)


def test_a_socket_path_has_a_HARD_CEILING_and_the_refusal_names_both_numbers():
    """104 bytes — `sun_path` in `struct sockaddr_un`, not a Qt limit. Qt
    answers one byte over with `QLocalServer::listen: Name error`: no length,
    no path, no mention of a limit, and it reads like a permissions problem.

    This suite hit it on its first run — pytest's `tmp_path` on macOS is ~140
    characters, so every socket test failed at once."""
    assert paths.too_long("/run/osmose/osmose.ctl") == ""
    complaint = paths.too_long("/" + "x" * 110 + "/osmose.ctl")
    assert "122" in complaint and "103" in complaint
    assert "Name error" in complaint, "the refusal must name what Qt will say"


def test_the_appliances_own_path_is_nowhere_near_the_ceiling():
    """A ceiling the shipped configuration sits under by three characters
    would be a ceiling reached by renaming a user."""
    assert len(str(paths.RUN_DIR / paths.SOCKET_NAME)) < paths.SUN_PATH_MAX // 2


@pytest.mark.parametrize("spec,expected", [
    ("5510", ("127.0.0.1", 5510)),
    (" 5510 ", ("127.0.0.1", 5510)),
    ("0.0.0.0:5510", ("0.0.0.0", 5510)),
    ("127.0.0.1:0", ("127.0.0.1", 0)),
    ("[::1]:5510", ("::1", 5510)),
])
def test_a_bare_port_binds_LOOPBACK_and_the_wider_bind_must_be_typed(
        spec, expected):
    assert paths.parse_listen(spec) == expected


@pytest.mark.parametrize("spec", ["", "  ", "nonsense", "1.2.3.4"])
def test_a_listen_spec_that_is_not_one_says_what_to_write(spec):
    with pytest.raises(ValueError) as caught:
        paths.parse_listen(spec)
    assert "5510" in str(caught.value)


def test_a_port_outside_the_range_names_the_RANGE_and_not_an_example():
    """A different refusal from 'that is not a port at all', because the
    reader already knows the shape and got the number wrong."""
    with pytest.raises(ValueError) as caught:
        paths.parse_listen("0:70000")
    assert "0..65535" in str(caught.value)
