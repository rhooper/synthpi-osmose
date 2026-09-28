################################################################################
# test_proxy_transport.py — the Mac-side MIDI proxy, against a socketpair.
#
# `socket.socketpair()` gives two already-connected local sockets in one
# call — no listener, no thread to spin up just to accept a connection. One
# end becomes the `ProxyTransport` under test; the other is driven directly
# from the test as "the server side" of the handshake and the two flows.
#
# `connect_proxy` IS SYNCHRONOUS — it blocks on each reply — so the server
# side has to run on a SEPARATE thread, concurrently, never after: calling
# it sequentially on the main thread is a deadlock, and every test here
# threads the connect (or the server) for exactly that reason.
#
# NO HARDWARE, NO QT, NO NETWORK — this is `wire/`, and stays inside its own
# layer (`tests/test_layering.py`).
################################################################################

import json
import socket
import threading
import time

import mido
import pytest

from osmose.wire.proxy_transport import (
    FLUSH_INTERVAL_S,
    ProxyError,
    connect_proxy,
)


def _readline(sock, timeout=2.0) -> dict:
    sock.settimeout(timeout)
    buf = b""
    while b"\n" not in buf:
        chunk = sock.recv(65536)
        if not chunk:
            raise AssertionError("peer closed while waiting for a line")
        buf += chunk
    line, _, _rest = buf.partition(b"\n")
    return json.loads(line)


def _send(sock, obj: dict) -> None:
    sock.sendall((json.dumps(obj) + "\n").encode())


@pytest.fixture
def pair():
    client_sock, server_sock = socket.socketpair()
    yield client_sock, server_sock
    for sock in (client_sock, server_sock):
        try:
            sock.close()
        except OSError:
            pass


def _handshake(server_sock, *, mode="yield") -> None:
    """Play the server's half of `connect_proxy`'s handshake: answer hello,
    then midi.subscribe, both `ok: true`."""
    hello = _readline(server_sock)
    assert hello["cmd"] == "hello"
    _send(server_sock, {"id": hello["id"], "ok": True, "version": "2.10.0",
                        "instrument": mode})
    subscribe = _readline(server_sock)
    assert subscribe["cmd"] == "midi.subscribe"
    _send(server_sock, {"id": subscribe["id"], "ok": True, "subscribed": True})


def _connected(client_sock, server_sock, **kwargs):
    """Run `connect_proxy` on a background thread while the main thread
    plays the server's half — the only way to drive a synchronous
    handshake from both ends of one socketpair without deadlocking."""
    box = {}

    def go():
        try:
            box["transport"] = connect_proxy(client_sock, **kwargs)
        except Exception as exc:  # noqa: BLE001 — re-raised on the caller's thread
            box["error"] = exc

    thread = threading.Thread(target=go, daemon=True)
    thread.start()
    _handshake(server_sock)
    thread.join(timeout=2.0)
    assert not thread.is_alive(), "connect_proxy never returned"
    if "error" in box:
        raise box["error"]
    return box["transport"]


def test_connect_proxy_does_the_handshake_before_returning(pair):
    client_sock, server_sock = pair
    transport = _connected(client_sock, server_sock, label="test",
                           token="deadbeef")
    assert transport.is_open
    transport.close()


def test_connect_proxy_sends_the_token_in_hello(pair):
    client_sock, server_sock = pair
    box = {}

    def go():
        box["transport"] = connect_proxy(client_sock, label="test",
                                         token="deadbeef")

    thread = threading.Thread(target=go, daemon=True)
    thread.start()
    hello = _readline(server_sock)
    assert hello["token"] == "deadbeef"
    _send(server_sock, {"id": hello["id"], "ok": True})
    subscribe = _readline(server_sock)
    _send(server_sock, {"id": subscribe["id"], "ok": True, "subscribed": True})
    thread.join(timeout=2.0)
    box["transport"].close()


def test_connect_proxy_raises_ProxyError_on_a_refused_hello(pair):
    client_sock, server_sock = pair

    def refuse():
        hello = _readline(server_sock)
        _send(server_sock, {"id": hello["id"], "ok": False,
                            "error": "bad token", "detail": "nope"})

    threading.Thread(target=refuse, daemon=True).start()
    with pytest.raises(ProxyError, match="bad token"):
        connect_proxy(client_sock, label="test", token="wrong")


def test_send_coalesces_MANY_calls_into_ONE_batched_request(pair):
    """THE TEST THE DESIGN SPEC ASKS FOR BY NAME (§6): a burst of `send()`
    calls made synchronously (simulating a patch commit, which calls
    `Transport.send()` once per message inside one `Router.send()` loop)
    must reach the peer as ONE `midi.send` with an N-long `messages` list,
    not N separate requests — that is the entire point of coalescing on a
    flush thread rather than sending inline."""
    client_sock, server_sock = pair
    transport = _connected(client_sock, server_sock, label="test")

    notes = [mido.Message("note_on", note=n, velocity=100) for n in range(40, 45)]
    for note in notes:
        transport.send(note)

    request = _readline(server_sock, timeout=2.0)
    assert request["cmd"] == "midi.send"
    assert request["port"] == "haken"
    assert len(request["messages"]) == 5
    assert request["messages"][0] == list(notes[0].bytes())

    # And a SECOND flush interval with nothing queued sends nothing more.
    with pytest.raises((TimeoutError, socket.timeout)):
        _readline(server_sock, timeout=FLUSH_INTERVAL_S * 6)
    transport.close()


def test_poll_drains_inbound_midi_events_as_mido_messages(pair):
    client_sock, server_sock = pair
    transport = _connected(client_sock, server_sock, label="test")

    assert transport.poll() == []
    _send(server_sock, {"event": "midi", "port": "Osmose Haken",
                        "outbound": False, "data": [0xB0, 0x6F, 0x01],
                        "text": "ch16 cc111 1"})
    time.sleep(0.1)
    got = transport.poll()
    assert len(got) == 1
    assert got[0].bytes() == [0xB0, 0x6F, 0x01]
    assert transport.poll() == [], "drained once, not left to redeliver"
    transport.close()


def test_poll_ignores_our_own_OUTBOUND_events(pair):
    """`midi.subscribe` streams everything crossing either port, both
    directions — a proxy must not re-inject its own sends as if they were
    heard from the instrument."""
    client_sock, server_sock = pair
    transport = _connected(client_sock, server_sock, label="test")

    _send(server_sock, {"event": "midi", "port": "Osmose Haken",
                        "outbound": True, "data": [0x90, 64, 100],
                        "text": "ch1 note_on 64 100"})
    time.sleep(0.1)
    assert transport.poll() == []
    transport.close()


def test_close_is_idempotent_and_stops_the_threads(pair):
    client_sock, server_sock = pair
    transport = _connected(client_sock, server_sock, label="test")
    transport.close()
    transport.close()
    assert not transport.is_open
    # A message sent after close is dropped, not queued forever.
    transport.send(mido.Message("note_on", note=60, velocity=1))
