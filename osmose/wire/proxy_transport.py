################################################################################
# proxy_transport.py — the Mac-side half of the MIDI proxy.
#
# `docs/superpowers/specs/archive/2026-08-05-midi-proxy-design.md` is the design.
# `ProxyTransport` is a drop-in `Transport` (see `transport.py`) that reaches
# a REMOTE instrument through the control socket's `midi.subscribe`/
# `midi.send` verbs instead of a local USB port. Everything above it — the
# `Router`, `Driver`, `Engine`, every page — cannot tell the difference.
#
# ─── WHY THIS IS THREADS AND SOCKETS, NOT Qt ─────────────────────────────────
#
# `Router.send()` calls `transport.send(message)` ONCE PER MESSAGE, inside a
# tight loop with no I/O between calls — a 605-message patch commit calls it
# 605 times synchronously. Batching therefore cannot happen at that interface;
# `send()` has to queue and something else has to flush the queue as ONE
# `midi.send` request. The design spec puts that flush "on the next tick" and
# names `Bridge.selectPreset`'s one-frame timer as the precedent — but this
# module lives in `wire/`, and `tests/test_layering.py` is explicit: `wire/`
# may reach `mido`, `rtmidi` and `pyserial`, and Qt is not on that list. A
# background thread with a short sleep is the wire/-layer equivalent of "next
# tick", and it is what is built here.
#
# ─── THE PROTOCOL, RESTATED FOR ONE CONSUMER ─────────────────────────────────
#
# One TCP or unix socket, line-delimited JSON, exactly as `osmosectl.py`
# speaks it. `connect_proxy()` does the synchronous handshake — `hello` then
# `midi.subscribe` — so a failure (bad token, instrument already held, wrong
# firmware) raises immediately rather than being discovered later as a
# transport that silently never receives anything. Once connected, two
# daemon threads run: one drains the outbound queue on an interval and sends
# it as a single `midi.send`; the other blocks on `recv` and turns every
# `{"event":"midi",...}` line into a `mido.Message` on the inbound queue,
# using EXACTLY the `_wire_event` shape the control socket already emits —
# `from_wire` below undoes the same `list(event.data)` encoding `wire.tail`/
# `wire.since` answer with, not a second one.
################################################################################

import json
import socket
import threading
import time

from ..log import logger
from .transport import from_wire

log = logger("wire")

#: How often the outbound queue is flushed, as one batched `midi.send`. The
#: same "next tick" cadence the design spec asks for, played back on a
#: thread since this module may not import Qt.
FLUSH_INTERVAL_S = 1 / 60

#: `recv()`'s own timeout, so the read thread notices `close()` promptly
#: instead of blocking on a socket nobody will ever write to again.
READ_TIMEOUT_S = 0.2

#: Read/write chunk size for a single `recv()`.
CHUNK = 65536


class ProxyError(RuntimeError):
    """The handshake failed, or the peer refused the subscription."""


def _encode(payload: dict) -> bytes:
    return (json.dumps(payload) + "\n").encode()


class _LineReader:
    """Bytes off a socket, split into JSON objects. One per connection."""

    def __init__(self, sock: socket.socket) -> None:
        self._sock = sock
        self._buf = b""

    def read_one(self, timeout: float | None = None) -> dict | None:
        """One decoded line, or `None` on a clean close. Raises `OSError`
        on anything else — the caller decides what that means."""
        deadline = None if timeout is None else time.monotonic() + timeout
        while b"\n" not in self._buf:
            remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
            self._sock.settimeout(remaining)
            chunk = self._sock.recv(CHUNK)
            if not chunk:
                return None
            self._buf += chunk
        line, _, self._buf = self._buf.partition(b"\n")
        if not line.strip():
            return self.read_one(timeout)
        return json.loads(line)


class ProxyTransport:
    """A `Transport` (see `transport.py`) backed by a control-socket
    connection instead of local hardware. `label` names the peer for the
    same startup-banner line a real port would get.
    """

    def __init__(self, sock: socket.socket, *, label: str,
                 port_label: str | None = None) -> None:
        self.label = label
        #: Which of the Osmose's TWO ports this instance answers for.
        #: `midi.subscribe` streams events crossing EITHER port over the
        #: ONE control-socket connection — a single physical link, still —
        #: and the `Router` on this end wants them kept apart, one
        #: `Transport` per port, same as two real USB ports would be. `None`
        #: accepts everything, which is only right for a caller that is not
        #: sharing the connection with a second `ProxyTransport`.
        #:
        #: FIRST RUNG SCOPE: only the Haken port is proxied today (see
        #: `core.driver.build_router`'s `proxy=` branch) — the play port is
        #: listen-only and carries no configuration traffic the matrix/
        #: formula views need, so it is deliberately left unwired rather
        #: than half-built. Extending to a second `ProxyTransport` sharing
        #: this same socket is the next rung, not a redesign: the filter
        #: below is already what makes it possible.
        self._port_label = port_label
        self._sock = sock
        self._reader = _LineReader(sock)
        self._lock = threading.Lock()
        self._outq: list[list[int]] = []
        self._inq: list = []
        self._open = True
        self._next_id = 1
        self._flush_thread = threading.Thread(
            target=self._flush_loop, name="proxy-flush", daemon=True)
        self._read_thread = threading.Thread(
            target=self._read_loop, name="proxy-read", daemon=True)
        self._flush_thread.start()
        self._read_thread.start()

    # ── Transport ────────────────────────────────────────────────────────

    @property
    def is_open(self) -> bool:
        return self._open

    def open(self) -> bool:
        """Already open by construction — `connect_proxy()` is where a
        failure to connect belongs. Matches `Transport.open()`'s contract:
        must not raise."""
        return self._open

    def close(self) -> None:
        if not self._open:
            return
        self._open = False
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self._sock.close()
        except OSError:
            pass

    def send(self, message) -> None:
        """Queue one message. A closed transport drops it silently, matching
        every other `Transport`'s documented behaviour."""
        if not self._open:
            return
        with self._lock:
            self._outq.append(list(message.bytes()))

    def poll(self) -> list:
        """Every message that has arrived since the last call — drained
        from the queue the read thread filled, never blocking."""
        with self._lock:
            drained, self._inq = self._inq, []
        return drained

    # ── The two threads ──────────────────────────────────────────────────

    def _flush_loop(self) -> None:
        while self._open:
            time.sleep(FLUSH_INTERVAL_S)
            with self._lock:
                if not self._outq:
                    continue
                batch, self._outq = self._outq, []
            self._request("midi.send", {"port": "haken", "messages": batch})

    def _read_loop(self) -> None:
        while self._open:
            try:
                obj = self._reader.read_one(timeout=READ_TIMEOUT_S)
            except TimeoutError:
                continue
            except OSError:
                if self._open:
                    log.warning("proxy %s: read failed, closing", self.label)
                self._open = False
                return
            if obj is None:
                log.warning("proxy %s: the peer closed the connection", self.label)
                self._open = False
                return
            if obj.get("event") != "midi" or obj.get("outbound", True):
                continue
            if self._port_label is not None and obj.get("port") != self._port_label:
                continue
            with self._lock:
                self._inq.append(from_wire(obj["data"]))

    def _request(self, cmd: str, fields: dict) -> None:
        """Fire-and-forget — `midi.send`'s reply is not read here, matching
        every other fire-and-forget path in this project (`set_routing`,
        `program_select`): waiting for it would put network latency on the
        flush thread for no benefit, since a refusal already logs on the
        server's own side."""
        ident = self._next_id
        self._next_id += 1
        try:
            self._sock.sendall(_encode({"id": ident, "cmd": cmd, **fields}))
        except OSError:
            log.warning("proxy %s: send failed, closing", self.label)
            self._open = False


def connect_proxy(sock: socket.socket, *, label: str, token: str | None = None,
                  client: str = "osmose-proxy",
                  port_label: str | None = None) -> ProxyTransport:
    """The synchronous handshake, THEN the transport. `sock` is already
    connected (TCP or unix) — this function only speaks the two requests
    that must succeed before any message can flow, so a bad token or an
    instrument already held surfaces here, as `ProxyError`, rather than as
    a transport that silently never receives anything.
    """
    reader = _LineReader(sock)

    def request(cmd: str, **fields) -> dict:
        sock.sendall(_encode({"id": 1, "cmd": cmd, **fields}))
        reply = reader.read_one(timeout=10.0)
        if reply is None:
            raise ProxyError(f"{cmd}: the peer closed the connection")
        if not reply.get("ok", False):
            raise ProxyError(f"{cmd} refused: {reply.get('error')} "
                             f"— {reply.get('detail', '')}")
        return reply

    hello_fields = {"client": client, "instrument": "yield"}
    if token is not None:
        hello_fields["token"] = token
    request("hello", **hello_fields)
    request("midi.subscribe")
    log.info("proxy: connected to %s, subscribed and holding yield", label)
    return ProxyTransport(sock, label=label, port_label=port_label)


def connect_tcp(host: str, port: int, *, token: str | None = None,
                timeout: float = 10.0,
                port_label: str | None = None) -> ProxyTransport:
    sock = socket.create_connection((host, port), timeout=timeout)
    sock.settimeout(None)
    return connect_proxy(sock, label=f"{host}:{port}", token=token,
                         port_label=port_label)


def connect_unix(path: str, *, timeout: float = 10.0,
                 port_label: str | None = None) -> ProxyTransport:
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    sock.connect(path)
    sock.settimeout(None)
    return connect_proxy(sock, label=path, port_label=port_label)
