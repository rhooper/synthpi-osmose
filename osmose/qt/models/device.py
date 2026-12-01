################################################################################
# device.py — is the instrument there, is it busy, and what is it busy with.
#
# ─── `seen` IS PORT PRESENCE, NOT A SESSION ──────────────────────────────────
#
# The Osmose never answers the editor handshake other EaganMatrix devices do, so
# there is no link state to report and nothing to wait for: waiting for a reply
# would report a perfectly working instrument as absent. What there is, is THE
# PORT — open or gone. The header's mark is green for open and red for not, and
# the words beside it say "no device" rather than "disconnected" for exactly
# that reason: neither claims a session.
#
# IT SAID "ITS CC 117 DSP PING, HEARD RECENTLY OR NOT" UNTIL 2026-08-03, and
# that was wrong twice over — four lines below a heading of this file's own
# that says `seen` IS PORT PRESENCE, NOT A SESSION. There is no CC 117 ping:
# on channel 1 that number is the macro `m46`/`m88`, on channel 16 the vendor
# writes it `(117)` unnamed, and no capture in this repository contains a
# channel-16 one. The instrument's only unprompted traffic is `ccEdState`
# (ch16 CC 111) every ~10.05 s, `driver.heartbeat_seen` records it, and NOTHING
# GATES ON IT — `set_seen(...)` is called from `wiring.py` with
# `snapshot.connected` / `event.connected`.
#
# The indicator was never wrong on screen. It was right for a reason no
# document stated, which is the failure worth naming: three files described a
# mechanism, one heading described the real one, and nothing compared them.
# Found by the 2026-08-02 documentation audit.
#
# ─── `idleState` IS ONE STRING BECAUSE THE THREE ARE EXCLUSIVE ───────────────
#
# `awake`, `dim`, `saver`. v1 carries two booleans, and a pair of flags is a
# pair that can both be true — which is a screensaver running over a panel that
# also believes it is awake, with nothing anywhere reporting the contradiction.
# A string cannot hold two states at once.
#
# ─── THE SCAN FIELDS SHARE ONE NOTIFICATION ─────────────────────────────────
#
# Eight typed properties, one `scanChanged`. The modal reads six of them at
# once, and a scan publishes them together — so eight separate signals would be
# eight chances to paint a frame in which `done` had moved and `name` had not.
# v1 solves this by making `scan` one QVariantMap; typed properties behind a
# shared notify get the same atomicity without giving up the type, and without
# copying a dict on every property read.
#
# `blocked` is a FIELD rather than a log line because a button that does nothing
# and says nothing is indistinguishable from a dead control.
################################################################################

from PySide6.QtCore import Property, QObject, Signal, Slot

#: What the panel can be doing while nobody is touching it. Exclusive, in the
#: order they are entered.
IDLE_STATES = ("awake", "dim", "saver")


class Device(QObject):
    """The instrument's presence and what it is busy with.

    Registered as `Device` under `import Osmose`. Wired by `wiring.py` from
    `DeviceStatus`, `SyncState` and `ScanProgress`; `idleState` waits on B6's
    idle policy and is `awake` until then.
    """

    #: What the device menu and the scan panel ASK FOR. Requests, not actions:
    #: the instrument belongs to the driver and the store to the engine, so a
    #: model that reached either would need one standing behind it in every
    #: test. `wiring.py` connects these — see `Library` for the same shape.
    rereadRequested = Signal()
    scanRequested = Signal(str)
    scanCancelled = Signal()

    #: The device menu's manual screensaver trigger. A request and not an
    #: action, like the three above: the idle POLICY owns the state, and it
    #: derives `saver` by backdating its machine (`IdlePolicy.sleep_now`)
    #: rather than being told — setting `idleState` here directly would be
    #: overwritten by the next one-second poll, and worse, would pin a state
    #: the policy is supposed to have worked out. `build_shell` connects it.
    saverRequested = Signal()

    seenChanged = Signal()
    syncingChanged = Signal()
    portChanged = Signal()
    identityChanged = Signal()
    idleChanged = Signal()
    saverLiveChanged = Signal()
    saverOrderChanged = Signal()
    saverAllowedChanged = Signal()
    scanChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._seen = False
        self._syncing = False
        self._port_name = ""
        self._identity = ""
        self._idle_state = IDLE_STATES[0]
        self._saver_live = False
        self._saver_order: list[int] = []
        self._saver_allowed = True
        self._scan = {"running": False, "done": 0, "total": 0, "found": 0,
                      "eta": 0, "name": "", "mode": "", "blocked": ""}

    # ── Presence ─────────────────────────────────────────────────────────

    @Property(bool, notify=seenChanged)
    def seen(self) -> bool:
        return self._seen

    def set_seen(self, seen: bool, port_name: str | None = None) -> None:
        """Presence and the port that carries it, in that order.

        Together because they arrive together in `DeviceStatus`, and because a
        surface that learned the port name one notification after learning the
        device was there would show "connected" beside a blank port for a frame
        — in the device menu, which is the one place somebody looks when they
        are already unsure whether the cable is in.
        """
        seen = bool(seen)
        moved_port = port_name is not None and port_name != self._port_name
        if seen == self._seen and not moved_port:
            return
        if moved_port:
            self._port_name = port_name
        if seen != self._seen:
            self._seen = seen
            self.seenChanged.emit()
        if moved_port:
            self.portChanged.emit()

    @Property(str, notify=portChanged)
    def portName(self) -> str:
        return self._port_name

    @Property(str, notify=identityChanged)
    def identity(self) -> str:
        """`"firmware 10.52, Osmose"` — the SESSION'S answer, or empty.

        STICKY WHERE THE INFO VIEW'S IS PER-CAPTURE, and the two are meant to
        disagree. The INFO view is a page about the capture, so a dump that
        carried no identity CCs reads "not stated in this capture" there —
        honest, because every collection the device volunteers opens on the
        first `ccStream` and the identity precedes it. The device menu is
        where somebody looks when the instrument misbehaves, and "which
        firmware am I arguing with" must not blank because a preset was
        changed at the front panel. So this is fed from the engine's
        per-connection copy (`Engine._note_identity`), which a dump that did
        not say cannot touch — the only thing that empties it is a replug,
        when the answer genuinely stops being known.
        """
        return self._identity

    def set_identity(self, stated: str) -> None:
        stated = str(stated)
        if stated != self._identity:
            self._identity = stated
            self.identityChanged.emit()

    # ── Busy ─────────────────────────────────────────────────────────────

    @Property(bool, notify=syncingChanged)
    def syncing(self) -> bool:
        """A dump is on its way, so what is on screen is NOT CURRENT YET.

        The loudest thing on the panel while it lasts, and deliberately so: it
        means the whole surface is showing numbers that may be about to change.
        It is also the state you are in for a second and a half after every
        power-cycle and every replug, which is exactly when a quiet grey
        "reading device…" told nobody anything.

        It is only ever put out by a dump arriving, so anything that sets it
        needs a wall-clock backstop — see `SYNC_PATIENCE_S`. An indicator that
        lies once is not believed again.
        """
        return self._syncing

    def set_syncing(self, syncing: bool) -> None:
        if bool(syncing) != self._syncing:
            self._syncing = bool(syncing)
            self.syncingChanged.emit()

    @Property(str, notify=idleChanged)
    def idleState(self) -> str:
        return self._idle_state

    def set_idle_state(self, state: str) -> None:
        if state not in IDLE_STATES:
            raise ValueError(f"idle state {state!r} is not one of {IDLE_STATES}")
        if state != self._idle_state:
            self._idle_state = state
            self.idleChanged.emit()

    @Property(bool, notify=saverLiveChanged)
    def saverLive(self) -> bool:
        """The saver is up AND was started by hand, so it stays up while the
        owner plays and its pieces answer notes live (patch-savers design
        §5.2). Set by `qt/idle.py`, which owns the hand-start intent."""
        return self._saver_live

    def set_saver_live(self, live: bool) -> None:
        if bool(live) != self._saver_live:
            self._saver_live = bool(live)
            self.saverLiveChanged.emit()

    @Property(list, notify=saverOrderChanged)
    def saverOrder(self) -> list:
        """Which screensaver pieces to cycle, by index, in order.

        EMPTY MEANS "ALL OF THEM, RANDOMISED" — the default, what
        `--saver-order random` also resolves to, and not the same as "none".
        The QML falls back to its own full list when this is empty and draws
        from it at random avoiding the last 3 shown, so the flag is genuinely
        optional and nothing has to restate the count
        here — `Screensaver.count` stays the one authority on how many pieces
        exist. A NON-EMPTY order supersedes the randomisation and is walked
        literally. Set from `--saver-order`; it lives beside `idleState` for the
        reason that field is here at all, which is that both are facts about
        the PANEL rather than about the instrument.
        """
        return list(self._saver_order)

    def set_saver_order(self, order) -> None:
        order = [int(i) for i in (order or [])]
        if order != self._saver_order:
            self._saver_order = order
            self.saverOrderChanged.emit()

    @Property(bool, notify=saverAllowedChanged)
    def saverAllowed(self) -> bool:
        """False under `--no-saver`, which is the one state where the device
        menu's saver row must refuse the finger rather than answer it with
        nothing: `NeverIdle` pins the published state to `awake`, so a tap
        there would be a control that silently does nothing — the exact thing
        `Device.scanBlocked` exists to prevent one modal over."""
        return self._saver_allowed

    def set_saver_allowed(self, allowed: bool) -> None:
        if bool(allowed) != self._saver_allowed:
            self._saver_allowed = bool(allowed)
            self.saverAllowedChanged.emit()

    @Slot()
    def sleepNow(self) -> None:
        """The device menu asked for the screensaver. See `saverRequested`."""
        self.saverRequested.emit()

    # ── The scan ─────────────────────────────────────────────────────────

    @Property(bool, notify=scanChanged)
    def scanRunning(self) -> bool:
        return self._scan["running"]

    @Property(int, notify=scanChanged)
    def scanDone(self) -> int:
        """Slots FINISHED — never the one being read.

        The distinction is not pedantry. `scanner.slot` is the slot about to be
        read while `scanName` is the one just read, and a progress line that
        mixes the two showed a real preset name beside the wrong number. That is
        the readout somebody watches while diagnosing a suspected off-by-one in
        preset addressing, which is a fault this bank has actually had — so it
        lied about exactly the thing it was being consulted for. Every field
        here is derived from the slot just finished.
        """
        return self._scan["done"]

    @Property(int, notify=scanChanged)
    def scanTotal(self) -> int:
        return self._scan["total"]

    @Property(int, notify=scanChanged)
    def scanFound(self) -> int:
        return self._scan["found"]

    @Property(int, notify=scanChanged)
    def scanEta(self) -> int:
        return self._scan["eta"]

    @Property(str, notify=scanChanged)
    def scanName(self) -> str:
        """The preset in the slot JUST READ. See `scanDone`."""
        return self._scan["name"]

    @Property(str, notify=scanChanged)
    def scanMode(self) -> str:
        return self._scan["mode"]

    @Property(str, notify=scanChanged)
    def scanBlocked(self) -> str:
        """Why a scan REFUSED to start, or empty."""
        return self._scan["blocked"]

    @Slot()
    def reread(self) -> None:
        """Ask the instrument for a fresh configuration dump.

        The first thing anyone reaches for when the panel and the instrument
        disagree, which is why the device menu is behind the WORDMARK — the one
        target that stays live when the Osmose has gone.
        """
        self.rereadRequested.emit()

    @Slot(str)
    def startScan(self, mode: str) -> None:
        """A SCAN OWNS THE INSTRUMENT — 640 recalls, about twenty minutes, and
        every one of them makes the device volunteer a dump nobody asked for.
        Which is why it is a modal you have to open on purpose."""
        self.scanRequested.emit(mode)

    @Slot()
    def cancelScan(self) -> None:
        self.scanCancelled.emit()

    def set_scan(self, **fields) -> None:
        """Every field at once, one notification, nothing if nothing moved."""
        unknown = set(fields) - set(self._scan)
        if unknown:
            raise KeyError(f"no such scan field: {sorted(unknown)}")
        merged = {**self._scan, **fields}
        if merged != self._scan:
            self._scan = merged
            self.scanChanged.emit()
