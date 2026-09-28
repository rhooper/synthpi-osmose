################################################################################
# test_control_server.py — a real socket, in tmp_path, with no hardware.
#
# `tests/test_control_protocol.py` provokes the pure half with two strings.
# This binds an actual `QLocalServer` and talks to it over an actual
# `QLocalSocket`, because the things that go wrong here are the things a
# string cannot show: a request split across two reads, a client that stops
# reading, a connection dropped while it was holding the instrument.
#
# THE TCP PATH BINDS 127.0.0.1:0 AND READS THE PORT BACK. Port 0 is "any free
# port", which is the only way to bind a listener in a suite that runs eight
# workers at once — a fixed port is a test that fails on whichever worker
# happens to be second.
#
# THE FAKES ARE DELIBERATELY SHALLOW. The server's whole job is a translation
# — verb to object — and a translation should be testable without the thing
# being translated. What it may NOT be is a fake that has drifted from the
# real object, so `test_qt_app.py` stands the whole shell up beside this.
################################################################################

import json
import shutil
import tempfile
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtNetwork import QLocalSocket, QTcpSocket

from osmose import log as applog
from osmose.control import protocol
from osmose.control.paths import Endpoint
from osmose.qt.control import MAX_UNSENT_BYTES, ControlServer, Deps
from osmose.qt.models import Remote, ViewState
from osmose.qt.models.matrix import Matrix
from osmose.qt.models.ui import Ui

# ── Fakes ─────────────────────────────────────────────────────────────────────


class FakeEngine:
    def __init__(self, ring=None) -> None:
        self.outbound_paused = False
        self.queued_changes = 0
        self.ring = ring
        self.dumps: list[str] = []
        #: Every call `midi.send` made, as (messages, port) — this is the
        #: SHALLOW half of the fake: the real gate (RecallGate/OutboundHold/
        #: the CC117-114 refusal) is `Engine.send_raw`'s own job and is
        #: exercised by `tests/test_engine.py`, not re-proven here.
        self.sent: list[tuple] = []

    def set_outbound_paused(self, paused: bool) -> None:
        self.outbound_paused = bool(paused)

    def describe(self) -> str:
        return "connected to Osmose Haken, firmware 10.52, Osmose"

    def dump_ring(self, reason: str = ""):
        self.dumps.append(reason)
        return "/tmp/osmose-fake.mid"

    def send_raw(self, messages, *, port: str = "haken") -> int:
        if port != "haken":
            raise ValueError(f"the play port takes no MIDI in — {port!r} refused")
        self.sent.append((messages, port))
        return len(messages)


class FakeWiring:
    def __init__(self) -> None:
        self.frozen = False

    def set_frozen(self, frozen: bool) -> None:
        self.frozen = bool(frozen)


class FakeIdle:
    def __init__(self) -> None:
        self.state = "awake"

    def sleep_now(self) -> None:
        self.state = "saver"

    def wake(self) -> None:
        self.state = "awake"


class FakeDevice:
    def __init__(self) -> None:
        self.saverOrder: list[int] = []

    def set_saver_order(self, order) -> None:
        self.saverOrder = list(order)


class FakeModels:
    def __init__(self) -> None:
        self.view = ViewState(["macros", "fx", "presets"])
        self.device = FakeDevice()
        self.current = None
        self.remote = Remote()
        # REAL, not faked — `Matrix`/`Ui` are pure Qt models with no reach
        # into `wire`/`core`'s device-facing half, the same reason `view`
        # above is the real `ViewState` and not a stand-in.
        self.matrix = Matrix()
        self.ui = Ui(face_label="Arial", face_value="Arial")


class FakeLogRing:
    """`osmose.log`'s ring API, with lines somebody put there on purpose."""

    def __init__(self) -> None:
        self._lines: list = []

    def add(self, text: str) -> None:
        self._lines.append(applog.LogLine(
            seq=len(self._lines) + 1, rec=len(self._lines) + 1, first=True,
            time="12:04:31.882", level="INFO", tag="midi", text=text,
            fault=False))

    def lines(self) -> list:
        return list(self._lines)

    def since(self, seq: int) -> list:
        return [line for line in self._lines if line.seq > seq]


# ── The harness ───────────────────────────────────────────────────────────────


def pump(ms: int = 25) -> None:
    """Let Qt deliver socket events. THERE IS NO SECOND THREAD HERE — the
    servers live on the GUI thread, which is the whole reason to use them, so
    a test that does not run the event loop sees nothing happen at all.

    A WALL-CLOCK SLEEP AND NOT `processEvents`, for the reason `run_for()`
    exists beside `settle()` in `tests/surface.py`: a loopback socket delivers
    on the next kernel turn, not on the next event, and pumping the queue
    without letting time pass finds an empty one. 25 ms is two frames on the
    Pi and about ten of these per test — the file is ~9 s, which puts it with
    the eleven that build a live surface rather than with the fast ones.
    """
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class Peer:
    """A client, as a test drives one: send a dict, read the lines back."""

    def __init__(self, socket) -> None:
        self.socket = socket
        self.buffer = b""

    def send(self, **payload) -> None:
        self.socket.write(protocol.encode(payload))
        self.socket.flush()
        pump()

    def read(self) -> list[dict]:
        pump()
        self.buffer += bytes(self.socket.readAll())
        out = []
        while b"\n" in self.buffer:
            line, _, self.buffer = self.buffer.partition(b"\n")
            if line.strip():
                out.append(json.loads(line))
        return out

    def one(self, **payload) -> dict:
        self.send(**payload)
        replies = self.read()
        assert replies, "no reply to %r" % payload
        return replies[-1]

    def close(self) -> None:
        self.socket.abort()
        pump()


@pytest.fixture
def socket_dir():
    """A SHORT directory, and `tmp_path` deliberately is not used for this.

    A unix socket path may be at most 104 bytes (`sun_path`), and pytest's
    `tmp_path` on macOS is around 140 — `/private/var/folders/95/…/pytest-of-
    <user>/pytest-161/popen-gw1/<the test's own name>`. Every socket test in
    this file failed at once the first time it ran, with Qt's
    `QLocalServer::listen: Name error`, which names neither the length nor the
    limit and reads like a permissions problem.

    `mkdtemp` under the system temp root is ~30 characters, which leaves room
    for the name and for a worker id. The production paths are nowhere near
    the ceiling — `/run/osmose/osmose.ctl` is 22 — but `--socket` under a deep
    home directory can be, which is why `paths.too_long` exists and says so
    with both numbers in it.
    """
    directory = Path(tempfile.mkdtemp(prefix="osm"))
    yield directory
    shutil.rmtree(directory, ignore_errors=True)


@pytest.fixture
def parts(socket_dir):
    """A listening server and everything it reaches. Closed on teardown."""
    engine, wiring, idle = FakeEngine(), FakeWiring(), FakeIdle()
    models, log_ring = FakeModels(), FakeLogRing()
    deps = Deps(engine=engine, wiring=wiring, models=models, idle=idle,
                log_ring=log_ring, version="2.9.0",
                saver_pieces=("lissajous", "aurora", "spectrogram"))
    server = ControlServer(deps)
    server.attach_model(models.remote)
    assert server.listen_unix(Endpoint(socket_dir / "osmose.ctl", "a test"))
    yield server, deps
    server.close()
    pump()


@pytest.fixture
def peer(parts):
    """A connected, greeted client on the unix socket."""
    _server, deps = parts
    socket = QLocalSocket()
    socket.connectToServer(str(deps.socket.path))
    assert socket.waitForConnected(2000), socket.errorString()
    pump()
    client = Peer(socket)
    hello = client.one(id=1, cmd="hello", client="a test")
    assert hello["ok"] and hello["id"] == 1
    yield client
    client.close()


def connect(deps) -> Peer:
    socket = QLocalSocket()
    socket.connectToServer(str(deps.socket.path))
    assert socket.waitForConnected(2000), socket.errorString()
    pump()
    return Peer(socket)


# ── The handler table ─────────────────────────────────────────────────────────


def test_every_declared_verb_has_a_handler_and_no_handler_is_undeclared():
    """A verb declared and not implemented answers `unknown verb` to somebody
    holding the documentation; one implemented and undeclared is a surface
    nothing can sweep. Same shape as `wiring.py`'s `_HANDLERS`, and the same
    reason: forgetting is the failure mode being removed."""
    assert set(ControlServer._HANDLERS) == set(protocol.verb_names())


# ── The handshake ─────────────────────────────────────────────────────────────


def test_nothing_is_served_before_hello(parts):
    _server, deps = parts
    client = connect(deps)
    reply = client.one(id=1, cmd="status")
    assert reply["ok"] is False
    assert reply["error"] == protocol.NEEDS_HELLO
    assert reply["id"] == 1
    client.close()


def test_the_unix_socket_needs_no_token(parts):
    _server, deps = parts
    client = connect(deps)
    assert client.one(id=1, cmd="hello")["ok"] is True
    client.close()


def test_hello_answers_with_the_status_and_echoes_its_id(peer):
    reply = peer.one(id=9, cmd="status")
    assert reply["id"] == 9
    assert reply["version"] == "2.9.0"
    assert reply["protocol"] == protocol.PROTOCOL_VERSION
    assert "firmware 10.52" in reply["instrument"]
    assert reply["verbs"] == list(protocol.verb_names())
    assert reply["socket"].endswith("osmose.ctl")


def test_status_lists_every_client_including_the_ones_on_share(parts):
    _server, deps = parts
    first, second = connect(deps), connect(deps)
    first.one(id=1, cmd="hello", client="one")
    second.one(id=1, cmd="hello", client="two")
    names = [entry["client"] for entry in first.one(id=2, cmd="status")["clients"]]
    assert sorted(names) == ["one", "two"]
    first.close()
    second.close()


def test_bye_IS_answered_and_then_the_connection_goes(parts):
    """The client does not wait for the reply — but a request that got no
    answer at all would leave a well-behaved one waiting out a timeout for a
    verb that worked."""
    _server, deps = parts
    client = connect(deps)
    client.one(id=1, cmd="hello")
    reply = client.one(id=2, cmd="bye")
    assert reply == {"ok": True, "id": 2}
    pump()
    assert client.socket.state() != QLocalSocket.LocalSocketState.ConnectedState


# ── Contention ────────────────────────────────────────────────────────────────


def test_yield_holds_the_instrument_and_stops_us_sending(parts):
    _server, deps = parts
    client = connect(deps)
    reply = client.one(id=1, cmd="hello", client="holder", instrument="yield")
    assert reply["ok"] is True
    assert deps.engine.outbound_paused is True
    assert deps.wiring.frozen is False, "yield keeps the panel a live mirror"
    client.close()


def test_offline_stops_sending_AND_applying(parts):
    _server, deps = parts
    client = connect(deps)
    client.one(id=1, cmd="hello", client="holder", instrument="offline")
    assert deps.engine.outbound_paused is True
    assert deps.wiring.frozen is True
    client.close()


def test_share_is_the_NO_OP(peer):
    """A client that says nothing about the instrument changes nothing about
    it — which is why `share` is the default."""
    assert peer.one(id=2, cmd="status")["midi"] == "sending"


def test_a_second_yield_is_refused_NAMING_the_holder(parts):
    """A refusal that does not say who is holding the thing is an invitation
    to guess, and the guess on a one-user appliance is 'it must be stuck'."""
    _server, deps = parts
    first, second = connect(deps), connect(deps)
    first.one(id=1, cmd="hello", client="osmosectl 2.6.1", instrument="yield")
    reply = second.one(id=1, cmd="hello", client="second", instrument="yield")

    assert reply["ok"] is False
    assert reply["error"] == protocol.INSTRUMENT_HELD
    assert reply["holder"]["client"] == "osmosectl 2.6.1"
    assert reply["holder"]["mode"] == "yield"
    assert reply["holder"]["since"]
    assert "osmosectl 2.6.1" in reply["detail"]
    first.close()
    second.close()


def test_a_SECOND_client_may_still_share(parts):
    """Only `yield` and `offline` are exclusive."""
    _server, deps = parts
    first, second = connect(deps), connect(deps)
    first.one(id=1, cmd="hello", instrument="yield")
    assert second.one(id=1, cmd="hello", instrument="share")["ok"] is True
    first.close()
    second.close()


def test_dropping_the_connection_RELEASES_the_instrument(parts):
    """The mode is a property of the CONNECTION, so a client that crashes
    mid-`offline` must not leave the panel frozen for ever — which on an
    appliance with no keyboard would need a power cycle to clear."""
    _server, deps = parts
    client = connect(deps)
    client.one(id=1, cmd="hello", instrument="offline")
    assert deps.engine.outbound_paused and deps.wiring.frozen

    client.close()
    pump(120)
    assert deps.engine.outbound_paused is False
    assert deps.wiring.frozen is False


def test_midi_pause_IS_yield_by_another_door(parts):
    """§9.1 asked whether they were the same thing; they are — one mechanism,
    two doors. Going through the same claim is what keeps the badge honest: a
    way to stop the app sending that the badge did not know about would be an
    unmarked freeze."""
    _server, deps = parts
    client = connect(deps)
    client.one(id=1, cmd="hello", client="pauser")
    assert client.one(id=2, cmd="midi.pause")["instrument"] == "yield"
    assert deps.engine.outbound_paused is True
    assert deps.models.remote.badge == "REMOTE"

    reply = client.one(id=3, cmd="midi.resume")
    assert reply["instrument"] == "share"
    assert deps.engine.outbound_paused is False
    assert deps.models.remote.badge == ""
    client.close()


def test_midi_pause_is_refused_while_somebody_else_holds_it(parts):
    _server, deps = parts
    first, second = connect(deps), connect(deps)
    first.one(id=1, cmd="hello", client="holder", instrument="offline")
    second.one(id=1, cmd="hello", client="second")
    reply = second.one(id=2, cmd="midi.pause")
    assert reply["error"] == protocol.INSTRUMENT_HELD
    assert reply["holder"]["mode"] == "offline"
    first.close()
    second.close()


# ── The MIDI proxy ────────────────────────────────────────────────────────────


def test_midi_subscribe_claims_yield_and_pushes_events(parts, peer):
    """The receive half. Claims `yield` through the SAME one-holder mechanism
    `midi.pause` already uses — docs/superpowers/specs/archive/2026-08-05-midi-proxy-
    design.md §1 — and the pushed event is `_wire_event`'s own shape, the
    identical one `wire.tail`/`wire.since` already answer with."""
    from osmose.wire.ring import Ring

    server, deps = parts
    ring = Ring(megabytes=0.05)
    deps.engine.ring = ring

    reply = peer.one(id=2, cmd="midi.subscribe")
    assert reply["subscribed"] is True
    assert deps.engine.outbound_paused is True, "midi.subscribe IS yield"
    assert deps.models.remote.badge == "REMOTE"

    ring.port("Osmose Haken").inbound([0xB0, 0x6F, 0x01])
    server.poll(0.0)
    events = [obj for obj in peer.read() if obj.get("event") == "midi"]
    assert len(events) == 1
    assert events[0]["data"] == [0xB0, 0x6F, 0x01]
    assert "id" not in events[0], "an event carries no id — that IS the tell"


def test_midi_subscribe_is_refused_while_ALREADY_offline(parts):
    """Sending from a proxy while the same connection also claims the panel
    is frozen is a contradiction, not a preference."""
    _server, deps = parts
    client = connect(deps)
    client.one(id=1, cmd="hello", client="frozen", instrument="offline")
    reply = client.one(id=2, cmd="midi.subscribe")
    assert reply["ok"] is False
    assert "offline" in reply["detail"]
    client.close()


def test_midi_unsubscribe_stops_the_push_without_releasing_yield(parts, peer):
    from osmose.wire.ring import Ring

    server, deps = parts
    ring = Ring(megabytes=0.05)
    deps.engine.ring = ring
    peer.one(id=2, cmd="midi.subscribe")

    assert peer.one(id=3, cmd="midi.unsubscribe")["ok"] is True
    assert deps.engine.outbound_paused is True, "unsubscribe is not resume"

    ring.port("Osmose Haken").inbound([0xB0, 0x6F, 0x02])
    server.poll(0.0)
    assert [obj for obj in peer.read() if obj.get("event") == "midi"] == []


def test_midi_send_reaches_the_engine_batched_and_nothing_else(peer):
    """The verb is batched by design — one request, however many messages —
    not one call per message; see the spec's own amendment on this."""
    reply = peer.one(id=2, cmd="midi.send",
                     messages=[[0x90, 0x40, 0x7F], [0x80, 0x40, 0x00]])
    assert reply["ok"] is True
    assert reply["sent"] == 2


def test_midi_send_to_the_play_port_is_refused(peer):
    """The play port takes no MIDI in at all — measured, and restated in
    docs/superpowers/specs/archive/2026-08-05-midi-proxy-design.md."""
    reply = peer.one(id=2, cmd="midi.send", port="play", messages=[[0xB0, 7, 1]])
    assert reply["ok"] is False
    assert reply["error"] == protocol.BAD_ARGUMENT


# ── The panel ─────────────────────────────────────────────────────────────────


def test_view_page_goes_there_and_a_bad_page_names_the_real_ones(parts, peer):
    _server, deps = parts
    assert peer.one(id=2, cmd="view.page", page="fx")["page"] == "fx"
    assert deps.models.view.page == "fx"

    reply = peer.one(id=3, cmd="view.page", page="nowhere")
    assert reply["ok"] is False
    assert "macros" in reply["detail"] and "fx" in reply["detail"]


def test_view_global_opens_INFO_FIRST_and_aims_SECOND(parts, peer):
    """`infoOpen`'s setter resets `infoView` to DIAGNOSTICS ON OPEN —
    deliberately, see viewstate.py — so the other order lands on
    DIAGNOSTICS and reads as a request that half worked."""
    _server, deps = parts
    assert peer.one(id=2, cmd="view.global", pane="patch")["pane"] == "patch"
    assert deps.models.view.infoOpen is True
    assert deps.models.view.infoView == "patch"


def test_view_global_device_opens_INFO_on_the_device_tab(parts, peer):
    """DEVICE is an ORDINARY `pane` value now, as of 2026-08-07 — it used to
    open a SECOND, independent screen (`ViewState.deviceOpen`, `DeviceView`)
    through a special case this verb no longer has; folding DEVICE into
    `InfoView`'s own tab set means it behaves exactly like `"patch"` does
    in the test above."""
    _server, deps = parts
    reply = peer.one(id=2, cmd="view.global", pane="device")
    assert reply["pane"] == "device"
    assert deps.models.view.infoOpen is True
    assert deps.models.view.infoView == "device"


def test_an_unknown_info_view_is_refused_rather_than_silently_ignored(peer):
    """`infoView`'s setter REFUSES an id that is not in `INFO_VIEWS` and
    only LOGS — it does not raise and it returns nothing, so comparing after
    the assignment is the only way to know. `points` is exactly such an id
    — it is `points`' own page (`view.page`). `matrix`/`formulas` are two
    more, since 2026-08-06 — both LEFT `INFO_VIEWS` for `view.matrix`, the
    same day they joined it."""
    for bad in ("nonsense", "points", "matrix", "formulas"):
        reply = peer.one(id=2, cmd="view.global", pane=bad)
        assert reply["ok"] is False
        assert reply["error"] == protocol.BAD_ARGUMENT


def test_view_close_shuts_every_modal(parts, peer):
    _server, deps = parts
    peer.one(id=2, cmd="view.global", pane="patch")
    peer.one(id=3, cmd="view.global", pane="device")
    peer.one(id=4, cmd="view.close")
    assert deps.models.view.modal is False


# ── `view.matrix` — the corner toggle's own states, since 2026-08-06 ───────
#
# CONFIG and FORMULAS left `view.global`'s own `pane` for this verb the same
# day they joined it — both grew into occupants of `MatrixEditor.qml`'s own
# rectangle-swapping toggle, beside GRID, rather than staying panes of a
# screen that cannot write to the instrument. A fourth state, MODULES
# (gated on `Ui.modulesEnabled`), lived here too — removed 2026-08-11 along
# with the whole MODULES prototype; see CLAUDE.md's own note.

def test_view_matrix_selects_CONFIG_and_FORMULAS(parts, peer):
    _server, deps = parts
    assert peer.one(id=2, cmd="view.matrix", mode="config")["mode"] == "config"
    assert deps.models.matrix.infoMode == "config"

    assert peer.one(id=3, cmd="view.matrix", mode="formulas")["mode"] \
        == "formulas"
    assert deps.models.matrix.infoMode == "formulas"

    assert peer.one(id=4, cmd="view.matrix", mode="grid")["mode"] == "grid"
    assert deps.models.matrix.infoMode == "grid"


def test_view_matrix_a_bad_mode_is_refused(peer):
    reply = peer.one(id=2, cmd="view.matrix", mode="nonsense")
    assert reply["ok"] is False
    assert reply["error"] == protocol.BAD_ARGUMENT


def test_view_matrix_modules_is_refused_now_that_the_prototype_is_gone(peer):
    """`modules` was a valid `view.matrix` mode while the MODULES prototype
    shipped, gated behind `Ui.modulesEnabled`; removed 2026-08-11 along with
    the prototype itself, so it is refused the same way any other unknown
    mode is — `BAD_ARGUMENT`, not a build-flag `REFUSED`."""
    reply = peer.one(id=2, cmd="view.matrix", mode="modules")
    assert reply["ok"] is False
    assert reply["error"] == protocol.BAD_ARGUMENT


# ── The screensaver ───────────────────────────────────────────────────────────


def test_saver_list_is_the_QMLs_own_order(peer):
    assert peer.one(id=2, cmd="saver.list")["pieces"] == [
        "lissajous", "aurora", "spectrogram"]


def test_saver_start_with_no_piece_just_sleeps(parts, peer):
    _server, deps = parts
    assert peer.one(id=2, cmd="saver.start")["saver"] == "saver"
    assert deps.idle.state == "saver"
    assert deps.models.device.saverOrder == [], "the order must be untouched"


def test_saver_start_on_a_PIECE_pins_it_and_saver_stop_puts_the_order_back(
        parts, peer):
    """A PICK IS A MOMENT, NOT A CONFIGURATION — the QML says so about the
    device menu's pick, and a remote client that looked at the aurora once
    must not leave the panel showing only the aurora for the rest of the
    session."""
    _server, deps = parts
    deps.models.device.set_saver_order([0, 1, 2])
    reply = peer.one(id=2, cmd="saver.start", piece="spectrogram")
    assert reply["piece"] == "spectrogram"
    assert deps.models.device.saverOrder == [2]

    peer.one(id=3, cmd="saver.stop")
    assert deps.idle.state == "awake"
    assert deps.models.device.saverOrder == [0, 1, 2]


def test_an_unknown_piece_names_the_ones_there_are(peer):
    reply = peer.one(id=2, cmd="saver.start", piece="fireworks")
    assert reply["ok"] is False
    assert "lissajous" in reply["detail"]


# ── The log ───────────────────────────────────────────────────────────────────


def test_log_tail_answers_in_the_shape_stderr_prints(parts, peer):
    """So the two can be compared by eye, which is the whole reason the
    panel's LOG pane uses the same one."""
    _server, deps = parts
    for n in range(5):
        deps.log_ring.add("line %d" % n)
    lines = peer.one(id=2, cmd="log.tail", count=3)["lines"]
    assert len(lines) == 3
    assert lines[-1] == "12:04:31.882 INFO  [midi] line 4"


def test_log_follow_sends_lines_as_EVENTS_with_no_id(parts, peer):
    """The absence of an id is the whole discriminator — a client matching
    replies by arrival order breaks the first time a followed line lands
    between a request and its answer."""
    server, deps = parts
    peer.one(id=2, cmd="log.follow")
    deps.log_ring.add("something happened")
    server.poll(0.0)

    events = peer.read()
    assert events, "nothing was pushed"
    assert all("id" not in e for e in events)
    assert events[-1]["event"] == "log"
    assert "something happened" in events[-1]["line"]


def test_log_follow_replays_a_backlog_ONLY_WHEN_ASKED(parts, peer):
    """§9.3 asked whether subscribing should replay; settled by making it an
    argument that defaults to none. Replay is friendlier and is also a second
    way to spell `log.tail`, so a client that wants both says so once rather
    than the protocol guessing."""
    _server, deps = parts
    for n in range(4):
        deps.log_ring.add("old %d" % n)

    peer.one(id=2, cmd="log.follow")
    assert peer.read() == [], "a bare follow replayed history"

    peer.send(id=3, cmd="log.follow", backlog=2)
    lines = [m for m in peer.read() if m.get("event") == "log"]
    assert len(lines) == 2
    assert "old 3" in lines[-1]["line"]


def test_turning_follow_off_stops_the_push(parts, peer):
    server, deps = parts
    peer.one(id=2, cmd="log.follow")
    peer.one(id=3, cmd="log.follow", on=False)
    deps.log_ring.add("after")
    server.poll(0.0)
    assert peer.read() == []


# ── The MIDI ring ─────────────────────────────────────────────────────────────


def test_the_wire_verbs_say_the_ring_is_OFF_rather_than_answering_empty(peer):
    """`--ring-mb 0` is a REAL STATE, not a failure, and "the ring is off"
    must not look like "the ring is broken" or "the wire is quiet"."""
    for cmd in ("wire.tail", "wire.stats", "wire.dump"):
        reply = peer.one(id=2, cmd=cmd)
        assert reply["ok"] is False
        assert reply["error"] == protocol.UNAVAILABLE
        assert "--ring-mb" in reply["detail"]


def test_wire_tail_decodes_and_carries_the_raw_bytes_too(parts, peer):
    """Neither can be derived from the other at the far end: `describe()`
    lives in `osmose/wire/`, which a client on a Mac has no copy of."""
    from osmose.wire.ring import Ring

    _server, deps = parts
    ring = Ring(megabytes=0.05)
    port = ring.port("Osmose Haken")
    port.inbound([0xB0, 0x6F, 0x01])
    deps.engine.ring = ring

    messages = peer.one(id=2, cmd="wire.tail", count=10)["messages"]
    assert len(messages) == 1
    assert messages[0]["data"] == [0xB0, 0x6F, 0x01]
    assert messages[0]["text"]
    assert messages[0]["outbound"] is False
    assert messages[0]["port"] == "Osmose Haken"


def test_wire_since_answers_the_cursor_so_a_client_can_ask_again(parts, peer):
    from osmose.wire.ring import Ring

    _server, deps = parts
    ring = Ring(megabytes=0.05)
    port = ring.port("Osmose Haken")
    for n in range(5):
        port.inbound([0xB0, 0x6F, n])
    deps.engine.ring = ring

    first = peer.one(id=2, cmd="wire.since", seq=0)
    assert len(first["messages"]) == 5
    assert first["cursor"] == ring.cursor

    port.inbound([0xB0, 0x6F, 99])
    second = peer.one(id=3, cmd="wire.since", seq=first["cursor"])
    assert [m["data"][-1] for m in second["messages"]] == [99]


def test_wire_dump_answers_with_the_PATH_and_not_the_bytes(parts, peer):
    """A 16 MB ring is three orders of magnitude past anything else this
    protocol carries, and the file is on the Pi where `ring.py read` and `scp`
    already know what to do with it."""
    from osmose.wire.ring import Ring

    _server, deps = parts
    deps.engine.ring = Ring(megabytes=0.05)
    reply = peer.one(id=2, cmd="wire.dump")
    assert reply["ok"] is True
    assert reply["path"].endswith(".mid")
    assert deps.engine.dumps == ["control socket"]


# ── The slow client ───────────────────────────────────────────────────────────


def test_a_client_that_stops_reading_is_DISCONNECTED(parts):
    """A SLOW CLIENT MUST NEVER BLOCK THE PANEL. Qt's write does not block —
    it buffers — so the hazard is not a stall but an unbounded queue, and a
    follower that cannot keep up is not a reason to drop frames on a
    touchscreen.

    The peer here never calls `readAll`, and the socket's receive buffer is
    made small so the kernel stops draining early. What is asserted is the
    OUTCOME — dropped, and the server still healthy — rather than a byte
    count, because the exact point at which the kernel stops taking bytes is
    a property of the OS and not of this code.
    """
    server, deps = parts
    socket = QLocalSocket()
    socket.connectToServer(str(deps.socket.path))
    assert socket.waitForConnected(2000)
    pump()
    silent = Peer(socket)
    silent.send(id=1, cmd="hello", client="deaf")
    silent.send(id=2, cmd="log.follow")

    # Far more than the ceiling: each line is ~60 bytes, so 20,000 of them is
    # about 1.2 MB against a 256 KB bound.
    for n in range(20000):
        deps.log_ring.add("x" * 40 + str(n))
    server.poll(0.0)
    pump(200)

    assert deps.log_ring.lines()                      # the stimulus happened
    assert server._clients == [], "the deaf client was not dropped"
    socket.abort()

    # ...and the server is still serving. A drop that took the listener with
    # it would be the panel dying of a client, which is the whole thing being
    # prevented.
    survivor = connect(deps)
    assert survivor.one(id=1, cmd="hello")["ok"] is True
    survivor.close()


def test_the_ceiling_is_a_real_number_and_not_a_placeholder():
    """It has to be ABOVE the largest legal reply, or a client is dropped for
    asking a permitted question: `wire.tail 2000` is roughly 200 KB."""
    assert MAX_UNSENT_BYTES >= 200 * 1024


# ── Framing, over a real socket ───────────────────────────────────────────────


def test_a_request_split_across_two_writes_is_still_one_request(parts):
    _server, deps = parts
    socket = QLocalSocket()
    socket.connectToServer(str(deps.socket.path))
    assert socket.waitForConnected(2000)
    client = Peer(socket)
    client.one(id=1, cmd="hello")

    socket.write(b'{"id": 2, "cmd": "sta')
    socket.flush()
    pump()
    assert client.read() == [], "answered half a request"
    socket.write(b'tus"}\n')
    socket.flush()
    replies = client.read()
    assert replies and replies[-1]["id"] == 2
    client.close()


def test_two_requests_in_one_write_are_both_answered(parts, peer):
    peer.socket.write(protocol.encode({"id": 2, "cmd": "status"})
                      + protocol.encode({"id": 3, "cmd": "saver.list"}))
    peer.socket.flush()
    ids = [reply["id"] for reply in peer.read()]
    assert ids == [2, 3]


def test_a_line_that_is_not_json_still_answers_and_closes(parts):
    _server, deps = parts
    client = connect(deps)
    client.one(id=1, cmd="hello")
    client.socket.write(b"this is not json\n")
    client.socket.flush()
    replies = client.read()
    assert replies[-1]["ok"] is False
    assert replies[-1]["error"] == protocol.BAD_REQUEST
    client.close()


# ── The panel's badge ─────────────────────────────────────────────────────────


def test_the_badge_is_drawn_for_yield_and_offline_and_NEVER_for_share(parts):
    """`share` changes nothing about the instrument, so marking it would
    train the eye to ignore the badge — which is the failure mode of every
    indicator that is usually on."""
    _server, deps = parts
    remote = deps.models.remote
    assert remote.badge == ""

    client = connect(deps)
    client.one(id=1, cmd="hello", client="watcher", instrument="share")
    assert remote.badge == "", "share was marked"

    other = connect(deps)
    other.one(id=1, cmd="hello", client="holder", instrument="offline")
    assert remote.badge == "REMOTE · OFFLINE"
    other.close()
    pump(120)
    assert remote.badge == ""
    client.close()


def test_the_badge_does_not_EXPIRE(parts):
    """Unlike the FAULT flash, which is 4 s because it reports an event. This
    reports a STATE, and a state indicator that times out is a lie the moment
    it does — the client is still holding the instrument at second five."""
    server, deps = parts
    client = connect(deps)
    client.one(id=1, cmd="hello", client="holder", instrument="yield")
    assert deps.models.remote.badge == "REMOTE"
    for _ in range(6):
        server.poll(time.monotonic())
        pump(10)
    assert deps.models.remote.badge == "REMOTE"
    client.close()


def test_the_listing_says_who_in_what_mode_since_when(parts):
    _server, deps = parts
    client = connect(deps)
    client.one(id=1, cmd="hello", client="osmosectl 2.6.1", instrument="yield")
    summary = deps.models.remote.summary
    assert "osmosectl 2.6.1" in summary
    assert "yield" in summary
    assert "since" in summary
    assert deps.models.remote.count == 1
    assert deps.models.remote.endpoint.endswith("osmose.ctl")
    client.close()


def test_an_empty_socket_says_LISTENING_rather_than_nothing(parts):
    """Three states, three wordings — the same argument `Wire.notice` makes.
    An empty string for "nobody attached" makes a working socket look
    broken."""
    _server, deps = parts
    assert deps.models.remote.summary == "listening — nobody attached"
    assert Remote().summary == "no control socket"


# ── TCP, and the token ────────────────────────────────────────────────────────


@pytest.fixture
def tcp_parts(parts):
    """The same server, also listening on 127.0.0.1 on a port it chose."""
    server, deps = parts
    assert server.listen_tcp("127.0.0.1", 0, "the-real-token")
    return server, deps, server.tcp_port


def tcp_peer(port) -> Peer:
    socket = QTcpSocket()
    socket.connectToHost("127.0.0.1", port)
    assert socket.waitForConnected(2000), socket.errorString()
    pump()
    return Peer(socket)


def test_a_tcp_listener_refuses_to_start_with_no_token(parts):
    """The one state this whole feature must not be able to reach. The guard
    is here as well as at the caller, because a guard that lives only in the
    caller is a guard the next caller has not got."""
    server, _deps = parts
    with pytest.raises(ValueError) as caught:
        server.listen_tcp("127.0.0.1", 0, "")
    assert "open synthesiser" in str(caught.value)


def test_tcp_serves_a_client_with_the_right_token(tcp_parts):
    _server, _deps, port = tcp_parts
    client = tcp_peer(port)
    assert client.one(id=1, cmd="hello", token="the-real-token")["ok"] is True
    client.close()


@pytest.mark.parametrize("token", [None, "", "wrong"])
def test_tcp_refuses_a_missing_or_wrong_token(tcp_parts, token):
    _server, _deps, port = tcp_parts
    client = tcp_peer(port)
    payload = {"id": 1, "cmd": "hello"}
    if token is not None:
        payload["token"] = token
    reply = client.one(**payload)
    assert reply["ok"] is False
    assert reply["error"] == protocol.BAD_TOKEN
    client.close()


def test_a_refused_tcp_client_is_served_nothing_else(tcp_parts):
    """A failed handshake leaves the session ungreeted, so the next verb is
    refused for that reason rather than being served."""
    _server, _deps, port = tcp_parts
    client = tcp_peer(port)
    client.one(id=1, cmd="hello", token="wrong")
    assert client.one(id=2, cmd="status")["error"] == protocol.NEEDS_HELLO
    client.close()


def test_the_peer_is_NAMED_so_a_refusal_can_point_at_it(tcp_parts):
    _server, deps, port = tcp_parts
    client = tcp_peer(port)
    client.one(id=1, cmd="hello", token="the-real-token", client="over tcp",
               instrument="yield")
    holder = deps.models.remote.clients[0]
    assert holder["peer"].startswith("127.0.0.1:")
    client.close()
