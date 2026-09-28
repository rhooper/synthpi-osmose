################################################################################
# control.py — the servers, and the one place a verb reaches a real object.
#
# `osmose/control/` is the protocol and is pure. THIS is the half allowed to
# hold a `QLocalServer`, and it is the only file in the package that knows both
# the verb table and the engine.
#
# ─── THERE IS NO SECOND THREAD, AND THAT IS THE WHOLE REASON FOR Qt's SERVERS ─
#
# `QLocalServer` and `QTcpServer` live on the GUI thread and integrate with
# Qt's event loop. That sidesteps this project's standing rule — a Qt model
# must never be pushed into from off the GUI thread — which is what forced
# `models/eventlog.py` to drain the log ring ON THE TICK rather than take
# records where they land. Every callback below runs where the models live, so
# a client can set `ViewState.page` directly and nothing has to be marshalled.
#
# The price is the opposite hazard, and it is real: **A SLOW CLIENT MUST NEVER
# BLOCK THE PANEL.** Qt's `write()` does not block — it buffers — so the danger
# is not a stall but an unbounded buffer: a client that stops reading while
# `log.follow` is on makes Qt hold every line for ever, and the panel dies of
# memory rather than of latency. So:
#
#   * every write goes through `_Client.send`, which asks `bytesToWrite()`
#     AFTER writing — the only number that says what the peer has not taken;
#   * a client over `MAX_UNSENT_BYTES` is DISCONNECTED, with a log line naming
#     it and the number;
#   * `log.follow` is subject to the same bound as everything else, because a
#     follower that cannot keep up is not a reason to drop frames on a
#     touchscreen.
#
# ─── EVERYTHING IT REACHES IS HANDED IN ──────────────────────────────────────
#
# `Deps` is the whole surface: the engine, the wiring, the models, the idle
# policy, the two rings, a version and a clock. Nothing here imports
# `osmose.wire` — `tests/test_layering.py` forbids it — and the MIDI ring
# arrives as an object with `tail`, `since`, `stats` and `write_midi`, exactly
# as `models/wire.py` takes it.
#
# ─── A MISSING DEPENDENCY IS A REFUSAL, NOT A CRASH ──────────────────────────
#
# Every field of `Deps` may be None, and each is a REAL STATE rather than a
# failure: `--ring-mb 0` really does mean there is no MIDI ring, and a shell
# built with `with_qml=False` really has no window. The verbs that need one
# answer `unavailable` and say which, because "the ring is off" and "the ring
# is broken" must not look alike.
################################################################################

import time
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QHostAddress, QLocalServer, QTcpServer

from ..control import auth, protocol
from ..control import paths as control_paths
from ..control.paths import Endpoint
from ..log import logger

log = logger("ui")

#: How many bytes may be sitting in one client's unsent queue before it is
#: dropped. 256 KB is about 3,000 log lines or 2,500 decoded MIDI events —
#: comfortably more than any single reply this protocol can produce (the
#: largest is `wire.tail 2000` at roughly 200 KB), so the bound can only be
#: reached by a peer that has genuinely stopped reading. Measured against the
#: real numbers rather than picked round: a ceiling below one legal reply
#: would disconnect a client for asking a permitted question.
MAX_UNSENT_BYTES = 256 * 1024

#: What the socket file's mode ends up as. `UserAccessOption` is Qt's name for
#: 0600, which inside the 0700 directory `tmpfiles.d` makes is the whole access
#: control on a single-user appliance — and it is honest: anybody who can open
#: that socket could already run the app themselves.
SOCKET_OPTIONS = QLocalServer.SocketOption.UserAccessOption


@dataclass
class Deps:
    """Everything a verb can reach, handed in. Every field may be None.

    A DATACLASS RATHER THAN SIX CONSTRUCTOR ARGUMENTS, for the reason `Shell`
    is one: this is what a test drives the server through, and a test that
    assembles its own approximation of the composition root is a test that
    goes on passing after the real one has changed.
    """

    #: `core.engine.Engine` — `set_outbound_paused`, `describe`, `ring`.
    engine: object = None
    #: `qt.wiring.Wiring` — `set_frozen`, which is what `offline` adds.
    wiring: object = None
    #: `registry.Singletons` — `view` and `device` are the two reached.
    models: object = None
    #: `qt.idle.IdlePolicy` — `sleep_now`, `wake`, `state`.
    idle: object = None
    #: `osmose.log`'s ring, handed in rather than imported so a test can give
    #: a fresh one and not race the suite's shared tree.
    log_ring: object = None
    #: What `status` reports as the build.
    version: str = ""
    #: Where the unix socket ended up, and the rule that put it there. Reported
    #: by `status`, because a client that connected over TCP has no other way
    #: to learn it.
    socket: Endpoint | None = None
    #: `HOST:PORT` if a TCP listener is up, else "".
    tcp: str = ""
    #: Wall clock. Injected so a test can pin a "since" — the same reason
    #: `Ring` takes both of its clocks.
    clock: object = time.time
    #: Screensaver piece names, in the QML's own order. A list rather than an
    #: import so `saver.list` cannot disagree with `--saver-order`.
    saver_pieces: tuple = ()


@dataclass
class _Client:
    """One connection: its socket, its buffer, its session, its subscription.

    NOT A QObject. It owns no signals — the server connects to the SOCKET's
    signals with this in the closure — so there is nothing here for Qt to
    keep alive after `drop()`.
    """

    socket: object
    session: protocol.Session
    reader: protocol.LineReader = field(default_factory=protocol.LineReader)
    #: How many bytes were outstanding when it was dropped, for the log line.
    overflow: int = 0

    def send(self, payload: dict) -> bool:
        """One object, one line. False if the client had to be dropped.

        `bytesToWrite()` IS ASKED AFTER THE WRITE and not before, because
        before is a statement about the previous frame. Qt's write never
        blocks; what it does is buffer, so this number is the only account of
        what the peer has not taken — and it is the number that grows without
        limit when a follower stops reading.
        """
        try:
            self.socket.write(protocol.encode(payload))
        except (OSError, RuntimeError):
            # A socket that died between `readyRead` and here. Not a fault:
            # a client pressing ctrl-C mid-reply is ordinary.
            return False
        unsent = self.socket.bytesToWrite()
        if unsent > MAX_UNSENT_BYTES:
            self.overflow = unsent
            return False
        return True

    def drop(self) -> None:
        """Hard close. `abort()` rather than a graceful disconnect: this is
        called when the peer has stopped reading, and waiting politely for it
        to read is the thing being refused."""
        self.socket.abort()

    def close(self) -> None:
        """Graceful. Flush what is written and go — `bye` does not wait for
        the client to read the answer, so nothing here blocks on it."""
        self.socket.flush()
        self.socket.close()


class ControlServer(QObject):
    """The unix socket, optionally a TCP listener, and the verb handlers.

    Built by `build_shell` and polled by `Timers`, like every other periodic
    in this application — §6.4 permits exactly two QTimers and this does not
    get a third. The poll does one thing: push new log lines to followers.
    """

    def __init__(self, deps: Deps, parent=None) -> None:
        super().__init__(parent)
        self._deps = deps
        self._clients: list[_Client] = []
        self._unix: QLocalServer | None = None
        self._tcp: QTcpServer | None = None
        self._token = ""
        #: Which connection holds `yield` or `offline`. One at a time — the
        #: owner's rule, and the refusal names this one.
        self._holder: _Client | None = None
        #: The screensaver order as it was before `saver.start PIECE` swapped
        #: it, so `saver.stop` can put it back. A PICK IS A MOMENT, NOT A
        #: CONFIGURATION — the QML says so about the device menu's pick and
        #: the same has to be true of a remote one.
        self._saver_order_before: list | None = None
        #: What `Remote` last saw, so `_publish` is a comparison rather than
        #: an emission per event.
        self._model = None

    # ── Listening ────────────────────────────────────────────────────────

    def listen_unix(self, endpoint: Endpoint) -> bool:
        """Bind the unix socket. Returns whether it came up.

        A STALE SOCKET FILE IS REMOVED FIRST, and that is safe for exactly one
        reason: the app is the whole X session and `session.sh` restarts it,
        so a leftover file is by construction from a process that is gone. Qt
        refuses to bind over one and reports `AddressInUseError`, which on the
        appliance would mean the socket never came back after a crash.
        """
        path = Path(endpoint.path)
        # ASKED BEFORE Qt IS, because Qt's answer to a path one byte over the
        # `sun_path` ceiling is `QLocalServer::listen: Name error` — no
        # length, no path, no mention of a limit, and it reads like a
        # permissions problem. See `paths.too_long`.
        complaint = control_paths.too_long(path)
        if complaint:
            log.error("control socket: %s", complaint)
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        QLocalServer.removeServer(str(path))
        server = QLocalServer(self)
        server.setSocketOptions(SOCKET_OPTIONS)
        if not server.listen(str(path)):
            log.error("control socket: could not listen on %s — %s",
                      path, server.errorString())
            return False
        server.newConnection.connect(lambda: self._accept_local(server))
        self._unix = server
        self._deps.socket = endpoint
        self._publish()
        return True

    def listen_tcp(self, host: str, port: int, token: str) -> bool:
        """Bind the TCP listener. `token` is MANDATORY and never empty.

        The emptiness check is here as well as at the caller, because "a TCP
        listener with no token" is the one state this whole feature must not
        be able to reach — and a guard that lives only in the caller is a
        guard the next caller has not got.
        """
        if not token:
            raise ValueError(
                "a TCP control listener without a token would be an open "
                "synthesiser; osmose.control.auth.read_token is what supplies "
                "one and it raises rather than returning empty")
        server = QTcpServer(self)
        if not server.listen(QHostAddress(host), port):
            log.error("control socket: could not listen on %s:%d — %s",
                      host, port, server.errorString())
            return False
        self._token = token
        server.newConnection.connect(lambda: self._accept_tcp(server))
        self._tcp = server
        self._deps.tcp = "%s:%d" % (host, server.serverPort())
        self._publish()
        return True

    @property
    def tcp_port(self) -> int:
        """What the TCP listener actually bound. 0 when there is none.

        Read back rather than assumed, because port 0 means "any free port" —
        which is what the tests bind, and the only way to then reach it.
        """
        return self._tcp.serverPort() if self._tcp is not None else 0

    def attach_model(self, model) -> None:
        """Take the `Remote` model the panel draws. Optional."""
        self._model = model
        self._publish()

    def close(self) -> None:
        """Shut every listener and every connection. Idempotent.

        AND RELEASE THE INSTRUMENT ON THE WAY OUT. A shutdown that left the
        outbound hold on would be a panel that comes back from a `--reload`
        unable to send, with nothing on screen saying why — the hold lives in
        the engine, which survives nothing, but the DEPS may be shared with a
        test that goes on using them.
        """
        for client in list(self._clients):
            self._forget(client)
            client.close()
        self._clients.clear()
        for server in (self._unix, self._tcp):
            if server is not None:
                server.close()
        if self._unix is not None:
            QLocalServer.removeServer(self._unix.fullServerName())
        self._unix = self._tcp = None

    # ── Connections ──────────────────────────────────────────────────────

    def _accept_local(self, server: QLocalServer) -> None:
        while True:
            socket = server.nextPendingConnection()
            if socket is None:
                break
            self._adopt(socket, peer="unix", needs_token=False)

    def _accept_tcp(self, server: QTcpServer) -> None:
        while True:
            socket = server.nextPendingConnection()
            if socket is None:
                break
            self._adopt(socket,
                        peer="%s:%d" % (socket.peerAddress().toString(),
                                        socket.peerPort()),
                        needs_token=True)

    def _adopt(self, socket, *, peer: str, needs_token: bool) -> None:
        client = _Client(socket=socket,
                         session=protocol.Session(peer=peer,
                                                  needs_token=needs_token,
                                                  since=self._deps.clock()))
        self._clients.append(client)
        socket.readyRead.connect(lambda: self._readable(client))
        socket.disconnected.connect(lambda: self._closed(client))
        log.info("control socket: %s connected", peer)
        self._publish()

    def _closed(self, client: _Client) -> None:
        if client not in self._clients:
            return
        self._forget(client)
        self._clients.remove(client)
        log.info("control socket: %s gone", client.session.peer)
        self._publish()

    def _forget(self, client: _Client) -> None:
        """Release whatever this connection was holding.

        THE MODE IS A PROPERTY OF THE CONNECTION, so dropping the connection
        releases it. That is what stops a client crashing mid-`offline` from
        leaving the panel frozen for ever — which on an appliance with no
        keyboard would need a power cycle to clear.
        """
        if self._holder is client:
            self._holder = None
            self._apply_mode("share")

    def _abandon(self, client: _Client) -> None:
        """Drop a client that stopped reading. THE PANEL WINS, EVERY TIME."""
        log.warning("control socket: %s dropped — %s bytes unsent, over the "
                    "%s-byte ceiling. A follower that cannot keep up is not a "
                    "reason to drop frames on a touchscreen.",
                    client.session.peer, format(client.overflow, ","),
                    format(MAX_UNSENT_BYTES, ","))
        self._closed(client)
        client.drop()

    # ── Reading ──────────────────────────────────────────────────────────

    def _readable(self, client: _Client) -> None:
        try:
            lines = client.reader.feed(bytes(client.socket.readAll()))
        except protocol.Refused as refusal:
            # A line with no newline in it past the ceiling. There is no
            # resynchronising a newline-framed stream once one is missing, so
            # say so and go.
            client.send(protocol.failure(None, refusal.error, refusal.detail))
            self._closed(client)
            client.close()
            return
        for line in lines:
            if client not in self._clients:
                return                       # `bye`, or dropped mid-batch
            self._serve(client, line)

    def _serve(self, client: _Client, line: str) -> None:
        try:
            request = protocol.interpret(line)
            client.session.check_greeted(request.cmd)
            reply = self._HANDLERS[request.cmd](self, client, request)
        except protocol.Refused as refusal:
            reply = refusal.reply or protocol.failure(
                _id_of(line), refusal.error, refusal.detail)
        if reply is None:
            return                            # the handler answered already
        if not client.send(reply):
            self._abandon(client)

    # ── The verbs ────────────────────────────────────────────────────────
    #
    # ONE HANDLER PER NAME IN `protocol.VERBS`, and `tests/test_control_
    # server.py` asserts the two sets are EQUAL. A verb declared and not
    # implemented answers `unknown verb` to somebody holding the
    # documentation; one implemented and undeclared is a surface nothing can
    # sweep. Same shape as `wiring.py`'s `_HANDLERS`.

    def _hello(self, client: _Client, request) -> dict:
        session = client.session
        session.authenticate(request.args["token"], self._token, auth.matches)
        session.client = str(request.args["client"] or "")
        wanted = request.args["instrument"]
        if wanted in protocol.EXCLUSIVE:
            self._claim(client, wanted, request.id)
        session.greeted = True
        log.info("control socket: %s is %r, instrument=%s",
                 session.peer, session.client or "anonymous", session.mode)
        self._publish()
        return protocol.success(request.id, **self._status())

    def _bye(self, client: _Client, request) -> None:
        """ANSWERED, then closed. The client does not wait for the reply, so
        nothing here blocks on its being read — but a request that got no
        answer at all would leave a well-behaved client waiting out a timeout
        for a verb that worked.

        Returns None, which `_serve` reads as "the handler answered already".
        """
        client.send(protocol.success(request.id))
        self._closed(client)
        client.close()

    def _status(self) -> dict:
        """What `status` and `hello` both answer with.

        §9.2 left open what this should carry "beyond version, firmware,
        preset and clients — whatever a person actually asks first, which
        nobody knows yet". Settled by writing a client against it: the four
        named, plus WHERE THE SOCKET IS (a TCP client has no other way to
        learn it), whether the instrument is being held and by whom, what the
        panel is showing, and the verb table — so a client with no
        documentation can ask the socket what it can say.

        `"global"` answers with whichever of `InfoView`'s tabs is showing —
        `getattr(view, "infoView", "")`, or `""` with the screen closed, no
        special case for any one tab. See `viewstate.INFO_VIEWS`'s own
        docstring for how the tab set got here.
        """
        engine, models = self._deps.engine, self._deps.models
        view = getattr(models, "view", None)
        current = getattr(models, "current", None)
        global_pane = ""
        if view is not None and getattr(view, "infoOpen", False):
            global_pane = getattr(view, "infoView", "")
        return {
            "version": self._deps.version,
            "protocol": protocol.PROTOCOL_VERSION,
            "instrument": (engine.describe() if engine is not None
                           else "no engine"),
            "preset": getattr(current, "name", "") if current else "",
            "midi": "paused" if _paused(engine) else "sending",
            "socket": str(self._deps.socket.path) if self._deps.socket else "",
            "tcp": self._deps.tcp,
            "page": getattr(view, "page", "") if view else "",
            "global": global_pane,
            "saver": getattr(self._deps.idle, "state", "") or "",
            "clients": [c.session.describe() for c in self._clients],
            "verbs": list(protocol.verb_names()),
        }

    def _status_verb(self, _client: _Client, request) -> dict:
        return protocol.success(request.id, **self._status())

    # ── The screensaver ──────────────────────────────────────────────────

    def _saver_list(self, _client: _Client, request) -> dict:
        return protocol.success(request.id,
                                pieces=list(self._deps.saver_pieces))

    def _saver_start(self, _client: _Client, request) -> dict:
        """Screensave now, optionally sitting on one named piece.

        THE PIECE IS ASKED FOR AS AN ORDER, NOT AS A POKE INTO THE QML.
        `Screensaver.nextPiece` is a QML property the device menu stages a
        frame before flipping `active`, and reaching it from here would mean
        the server holding a reference into the visual tree — which is the
        `findChild` hazard and, worse, a dependency on a window existing.
        `Device.saverOrder` is a MODEL property the QML already binds, and a
        one-entry order is exactly "sit and look at one" (see
        `resolve_saver_order`).

        The previous order is remembered so `saver.stop` puts it back: a pick
        is a moment, not a configuration, and a remote client that looked at
        the aurora once must not leave the panel showing only the aurora for
        the rest of the session.
        """
        idle, models = self._deps.idle, self._deps.models
        device = getattr(models, "device", None)
        if idle is None or device is None:
            raise protocol.Refused(protocol.UNAVAILABLE,
                                   "this shell has no idle policy")
        piece = request.args["piece"]
        if piece is not None:
            pieces = list(self._deps.saver_pieces)
            if piece not in pieces:
                raise protocol.Refused(
                    protocol.BAD_ARGUMENT,
                    "no screensaver piece %r; there are: %s"
                    % (piece, ", ".join(pieces)))
            if self._saver_order_before is None:
                self._saver_order_before = list(device.saverOrder)
            device.set_saver_order([pieces.index(piece)])
        idle.sleep_now()
        return protocol.success(request.id, saver=idle.state, piece=piece)

    def _saver_stop(self, _client: _Client, request) -> dict:
        idle = self._deps.idle
        if idle is None:
            raise protocol.Refused(protocol.UNAVAILABLE,
                                   "this shell has no idle policy")
        idle.wake()
        self._restore_saver_order()
        return protocol.success(request.id, saver=idle.state)

    def _restore_saver_order(self) -> None:
        device = getattr(self._deps.models, "device", None)
        if self._saver_order_before is not None and device is not None:
            device.set_saver_order(self._saver_order_before)
        self._saver_order_before = None

    # ── The instrument ───────────────────────────────────────────────────

    def _midi_pause(self, client: _Client, request) -> dict:
        """`midi.pause` IS `yield`, entered by a verb rather than at the
        handshake. See `core/driver.OutboundHold` — one mechanism, two doors,
        which is what §9.1 predicted and what writing them confirmed. Going
        through the same claim is what keeps the panel badge honest: a way to
        stop the app sending that the badge did not know about would be an
        unmarked freeze."""
        self._claim(client, "yield", request.id)
        self._publish()
        return protocol.success(request.id, instrument=client.session.mode)

    def _midi_resume(self, client: _Client, request) -> dict:
        pending = self._release(client)
        self._publish()
        return protocol.success(request.id, instrument=client.session.mode,
                                queued=pending)

    def _midi_subscribe(self, client: _Client, request) -> dict:
        """The MIDI proxy's receive half. Claims `yield` as a side effect —
        docs/superpowers/specs/archive/2026-08-05-midi-proxy-design.md §1: two
        listeners, one sender, through the SAME one-holder mechanism
        `midi.pause` already uses, not a second gate. The Pi's own panel
        needs no new code to keep mirroring a change made through this
        connection — `yield` was already specified to keep hearing and
        drawing, only sending stops.

        `offline` + subscribe is refused outright: sending from a proxy
        while the same connection also claims the panel is frozen is a
        contradiction, not a preference.
        """
        session = client.session
        on = bool(request.args["on"])
        if on:
            if session.mode == "offline":
                raise protocol.Refused(
                    protocol.INSTRUMENT_HELD,
                    "this connection already claimed offline; "
                    "midi.subscribe would both freeze the panel and drive "
                    "it, which is a contradiction — drop offline first")
            if session.mode != "yield":
                self._claim(client, "yield", request.id)
            session.midi_following = True
            session.midi_follow_seq = self._ring().cursor
        else:
            session.midi_following = False
        self._publish()
        return protocol.success(request.id, subscribed=session.midi_following)

    def _midi_unsubscribe(self, client: _Client, request) -> dict:
        client.session.midi_following = False
        return protocol.success(request.id)

    def _midi_send(self, _client: _Client, request) -> dict:
        """The MIDI proxy's send half. `Engine.send_raw` is the identical
        gated path a local hardware transport already goes through — see
        its own docstring. Never a bypass: `RecallGate`/`OutboundHold`/the
        CC 117/114 refusal all still apply, per-message, inside that call.
        """
        engine = self._deps.engine
        if engine is None:
            raise protocol.Refused(protocol.UNAVAILABLE, "no engine")
        try:
            sent = engine.send_raw(request.args["messages"],
                                   port=request.args["port"])
        except ValueError as bad:
            raise protocol.Refused(protocol.BAD_ARGUMENT, str(bad)) from bad
        return protocol.success(request.id, sent=sent)

    def _claim(self, client: _Client, mode: str, request_id) -> None:
        """Take `yield` or `offline`, or refuse NAMING WHO HAS IT.

        Only one connection may hold either at a time — the owner's rule, and
        the refusal has to say who, because the guess on a one-user appliance
        is "it must be stuck" followed by a restart of the app that was
        working perfectly.
        """
        if self._holder is not None and self._holder is not client:
            # `Session.stamp()` and not a second `strftime` here. Two spellings
            # of one idea is how `status` came to print a raw epoch float on
            # the very connection this refusal described as `since 14:02:11`.
            reply = protocol.held_by(request_id, self._holder.session,
                                     self._holder.session.stamp())
            raise protocol.Refused(protocol.INSTRUMENT_HELD,
                                   reply["detail"], reply=reply)
        self._holder = client
        client.session.mode = mode
        self._apply_mode(mode)

    def _release(self, client: _Client) -> int:
        """Give the instrument back, and say how much was waiting for it."""
        if self._holder is client:
            self._holder = None
        client.session.mode = protocol.DEFAULT_MODE
        self._apply_mode(protocol.DEFAULT_MODE)
        return int(getattr(self._deps.engine, "queued_changes", 0) or 0)

    def _apply_mode(self, mode: str) -> None:
        """Turn a mode into the two mechanisms it is made of.

        `share` is the no-op by construction — both mechanisms off — which is
        why a client that says nothing about the instrument changes nothing
        about it.
        """
        engine, wiring = self._deps.engine, self._deps.wiring
        if engine is not None:
            engine.set_outbound_paused(mode in protocol.EXCLUSIVE)
        if wiring is not None:
            wiring.set_frozen(mode == "offline")

    # ── The panel ────────────────────────────────────────────────────────

    def _view_page(self, _client: _Client, request) -> dict:
        view = getattr(self._deps.models, "view", None)
        if view is None:
            raise protocol.Refused(protocol.UNAVAILABLE, "this shell has no "
                                                         "surface")
        page = request.args["page"]
        if not view.go(page):
            raise protocol.Refused(
                protocol.REFUSED,
                "no page %r; the parameter map declares: %s"
                % (page, ", ".join(view.pages)))
        return protocol.success(request.id, page=view.page)

    def _view_global(self, _client: _Client, request) -> dict:
        """Open `InfoView` (labelled SYSTEM) on one of its tabs.

        ONE VERB FOR THE WHOLE SCREEN: `pane` is an ordinary `infoView`
        value (`"diagnostics"`, `"patch"`, `"device"`, ...) with no
        special-casing for any one of them — see `viewstate.INFO_VIEWS`'s
        own docstring for the current tab set and how it got there.
        CONFIG/FORMULAS are reached through `view.matrix` below instead,
        not through this verb's `pane`.

        OPEN FIRST, AIM SECOND: `infoOpen`'s setter resets `infoView` to
        DIAGNOSTICS on OPEN, so the other order lands on DIAGNOSTICS and
        reads as a request that half worked. The header's FAULT flash
        needs the same ordering and `test_header.py` names it there."""
        view = getattr(self._deps.models, "view", None)
        if view is None:
            raise protocol.Refused(protocol.UNAVAILABLE,
                                   "this shell has no surface")
        wanted = request.args["pane"]
        view.infoOpen = True
        view.infoView = wanted
        if view.infoView != wanted:
            # `infoView`'s setter REFUSES an id that is not in
            # `INFO_VIEWS` and logs — it does not raise, and it does not
            # return anything. Comparing after is the only way to know.
            raise protocol.Refused(protocol.BAD_ARGUMENT,
                                   "no global pane %r" % wanted)
        return protocol.success(request.id, pane=view.infoView)

    def _view_matrix(self, _client: _Client, request) -> dict:
        """Select which of `MatrixEditor.qml`'s corner-toggle states is up
        on the MATRIX page — CONFIG and FORMULAS re-homed here 2026-08-06
        off `view.global`'s own `pane`, alongside GRID (the ordinary grid).

        DOES NOT NAVIGATE to `points` itself — `view.page points` is the
        existing, separate way there, and folding it in here would make
        this verb do two things a client might want independently (an
        `osmosectl` session already on the matrix page, switching modes
        without a second page hop)."""
        matrix = getattr(self._deps.models, "matrix", None)
        if matrix is None:
            raise protocol.Refused(protocol.UNAVAILABLE,
                                   "this shell has no surface")
        mode = request.args["mode"]
        matrix.setInfoMode(mode)
        if matrix.infoMode != mode:
            # `setInfoMode`'s own refusal is the same shape as `infoView`'s
            # — a log line and no exception, so comparing after is the
            # only way to know it declined.
            raise protocol.Refused(protocol.BAD_ARGUMENT,
                                   "no matrix mode %r" % mode)
        return protocol.success(request.id, mode=matrix.infoMode)

    def _view_close(self, _client: _Client, request) -> dict:
        view = getattr(self._deps.models, "view", None)
        if view is None:
            raise protocol.Refused(protocol.UNAVAILABLE,
                                   "this shell has no surface")
        view.dismissModals()
        return protocol.success(request.id, page=view.page)

    # ── The log ──────────────────────────────────────────────────────────

    def _log_ring(self):
        ring = self._deps.log_ring
        if ring is None:
            raise protocol.Refused(protocol.UNAVAILABLE,
                                   "this shell has no log ring")
        return ring

    def _log_tail(self, _client: _Client, request) -> dict:
        lines = self._log_ring().lines()[-request.args["count"]:]
        return protocol.success(request.id,
                                lines=[_log_line(line) for line in lines])

    def _log_follow(self, client: _Client, request) -> dict:
        """Subscribe, or stop. §9.3 asked whether a subscribe should replay a
        backlog; settled by making it an ARGUMENT that defaults to none.
        Replay is friendlier and is also a second way to spell `log.tail`, so
        a client that wants both says so once rather than the protocol
        guessing."""
        ring = self._log_ring()
        session = client.session
        session.following = bool(request.args["on"])
        history = ring.lines()
        session.follow_seq = history[-1].seq if history else 0
        backlog = request.args["backlog"] if session.following else 0
        if backlog:
            for line in history[-backlog:]:
                if not client.send(protocol.event("log", line=_log_line(line))):
                    self._abandon(client)
                    return None
        return protocol.success(request.id, following=session.following)

    # ── The MIDI ring ────────────────────────────────────────────────────

    def _ring(self):
        ring = getattr(self._deps.engine, "ring", None)
        if ring is None:
            raise protocol.Refused(
                protocol.UNAVAILABLE,
                "the midi ring is off — start with --ring-mb")
        return ring

    def _wire_tail(self, _client: _Client, request) -> dict:
        events = self._ring().tail(request.args["count"])
        return protocol.success(request.id,
                                messages=[_wire_event(e) for e in events])

    def _wire_since(self, _client: _Client, request) -> dict:
        ring = self._ring()
        events = ring.since(request.args["seq"], limit=request.args["limit"])
        return protocol.success(request.id, cursor=ring.cursor,
                                messages=[_wire_event(e) for e in events])

    def _wire_stats(self, _client: _Client, request) -> dict:
        stats = self._ring().stats()
        return protocol.success(
            request.id, messages=stats.messages, capacity=stats.capacity,
            used=stats.used, span_s=round(stats.span_s, 3),
            evicted=stats.chunks_evicted, refused=stats.refused,
            ports=list(stats.ports), summary=stats.describe())

    def _wire_dump(self, _client: _Client, request) -> dict:
        """Write the ring out and answer with the PATH.

        The path and not the bytes: a 16 MB ring is three orders of magnitude
        past anything else this protocol carries, and the file is on the Pi
        where `ring.py read` and `scp` already know what to do with it.
        """
        engine = self._deps.engine
        ring = self._ring()
        if request.args["format"] == "json":
            written = ring.write_json(
                _json_dump_path(ring), port=request.args["port"],
                reason="asked for over the control socket")
        else:
            # THROUGH THE ENGINE, not `ring.write_midi` — the engine owns the
            # naming, the pruning and the "which directory" question, and a
            # second door onto the same file would be a second answer to all
            # three. It is also what `kill -USR1` goes through.
            written = engine.dump_ring("control socket")
            if written is None:
                raise protocol.Refused(protocol.UNAVAILABLE,
                                       "the engine wrote no dump")
        return protocol.success(request.id, path=str(written))

    _HANDLERS = {
        "hello": _hello,
        "bye": _bye,
        "status": _status_verb,
        "saver.list": _saver_list,
        "saver.start": _saver_start,
        "saver.stop": _saver_stop,
        "midi.pause": _midi_pause,
        "midi.resume": _midi_resume,
        "midi.subscribe": _midi_subscribe,
        "midi.unsubscribe": _midi_unsubscribe,
        "midi.send": _midi_send,
        "view.page": _view_page,
        "view.global": _view_global,
        "view.matrix": _view_matrix,
        "view.close": _view_close,
        "log.tail": _log_tail,
        "log.follow": _log_follow,
        "wire.tail": _wire_tail,
        "wire.since": _wire_since,
        "wire.stats": _wire_stats,
        "wire.dump": _wire_dump,
    }

    # ── The tick ─────────────────────────────────────────────────────────

    def poll(self, _now: float) -> None:
        """Push new log lines to followers. Registered in `Timers.pollers`.

        ON THE TICK RATHER THAN OFF THE LOG HANDLER, for the reason
        `models/eventlog.py` drains on the tick: records land from whatever
        thread produced them — rtmidi's callback, a dying worker via
        `threading.excepthook` — and writing to a socket from there would put
        Qt's I/O on a thread that does not own it. One comparison per frame
        when nobody is following.
        """
        if self._deps.log_ring is not None:
            followers = [c for c in self._clients if c.session.following]
            for client in followers:
                fresh = self._deps.log_ring.since(client.session.follow_seq)
                if not fresh:
                    continue
                client.session.follow_seq = fresh[-1].seq
                for line in fresh:
                    if not client.send(
                            protocol.event("log", line=_log_line(line))):
                        self._abandon(client)
                        break
        self._push_midi_events()

    def _push_midi_events(self) -> None:
        """`midi.subscribe`'s push half — the same shape as the log-follow
        loop above, on the SAME tick, over `midi_following`/`midi_follow_seq`
        rather than `following`/`follow_seq`: a client may hold both at
        once, and `follow_seq` is already spoken for by the log.

        `_wire_event` IS THE EVENT BODY, unchanged — `wire.tail`/`wire.since`
        and this push describe one MIDI message the same way regardless of
        whether it was pulled or pushed, rather than the design doc's
        original two-spelling sketch (`bytes`/`dir`/`t`) drifting from the
        shape `wire.*` already shipped. One spelling of one idea.
        """
        ring = getattr(self._deps.engine, "ring", None)
        if ring is None:
            return
        followers = [c for c in self._clients if c.session.midi_following]
        if not followers:
            return
        for client in followers:
            fresh = ring.since(client.session.midi_follow_seq)
            if not fresh:
                continue
            client.session.midi_follow_seq = ring.cursor
            for event in fresh:
                if not client.send(
                        protocol.event("midi", **_wire_event(event))):
                    self._abandon(client)
                    break

    # ── What the panel shows ─────────────────────────────────────────────

    def _publish(self) -> None:
        if self._model is None:
            return
        holder = self._holder.session.mode if self._holder else "share"
        self._model.set_state(
            mode=holder,
            clients=[c.session.describe() for c in self._clients],
            socket=str(self._deps.socket.path) if self._deps.socket else "",
            tcp=self._deps.tcp)


# ── Free functions, so a test can call them without a server ─────────────────


def _paused(engine) -> bool:
    return bool(getattr(engine, "outbound_paused", False))


def _id_of(line: str) -> object:
    """The `id` out of a line that failed to parse, best effort.

    A client that sent id 7 must get 7 back or it has an outstanding request
    it can never retire — so a refusal raised anywhere in `_serve` still
    carries it, including one raised by a handler that never saw the parsed
    request.
    """
    import json

    try:
        payload = json.loads(line)
    except ValueError:
        return None
    return payload.get("id") if isinstance(payload, dict) else None


def _log_line(line) -> str:
    """One `LogLine` in the shape stderr prints, so the two can be compared
    by eye — which is the whole reason the panel's LOG pane uses it too."""
    if line.first:
        return "%s %-5s [%s] %s" % (line.time, line.level, line.tag, line.text)
    return "    " + line.text


def _wire_event(event) -> dict:
    """One ring `Event` as JSON. DECODED TEXT AND RAW BYTES BOTH.

    The text is what a person reads and the bytes are what a program checks,
    and neither can be derived from the other at the far end: `describe()`
    lives in `osmose/wire/`, which a client on a Mac has no copy of.
    """
    return {"seq": event.seq, "stamp": event.stamp, "port": event.port,
            "outbound": event.outbound, "text": event.text,
            "data": list(event.data)}


def _json_dump_path(ring) -> Path:
    """Where a `wire.dump json` goes: beside the `.mid` dumps, same stamp.

    NAMED FROM THE RING'S OWN CLOCK, like `Ring.dump` — so the file is named
    for the last thing IN it rather than for the moment somebody got round to
    asking, which is the stamp anybody correlating against a log wants.
    """
    from ..core.driver import ring_dump_dir

    directory = ring_dump_dir()
    directory.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(ring.last_wall))
    return directory / ("osmose-control-%s.json" % stamp)
