################################################################################
# wifi.py — the `Wifi` singleton: `core.wifi.WifiService`'s snapshot, on the tick.
#
# Nothing here runs nmcli. The slots QUEUE operations and `poll(now)` — one of
# `Timers.pollers`, never a QTimer of its own — publishes whatever the service
# has finished. A key passes through `join`/`changePassword` on its way to the
# service and is kept nowhere; no property ever carries one.
#
# A FAKE SERVICE HAS NO THREAD. FakeNmcli does no I/O, so under `--fake-wifi`
# (the suite, render_ui.py, the bench) the queue is run here, synchronously, on
# the tick — deterministic, and no worker per test shell. The real service has
# its worker started by `build_shell`, and `poll` only reads it.
################################################################################

from PySide6.QtCore import Property, QObject, Signal, Slot

from ...core.wifi import FakeNmcli, WifiService, WifiState, valid_psk

#: While the DEVICE tab or the Wi-Fi view is on screen, how often to look again.
REFRESH_S = 5.0


def fake_service() -> WifiService:
    """`--fake-wifi`: the networks the bench, the suite and render_ui.py show."""
    nm = FakeNmcli()
    nm.visible("Rainbow Unicorns", 82, "WPA2", key="rainbow-key")
    nm.visible("MakerSpace-5G", 61, "WPA2 WPA3", key="maker-space")
    nm.visible("Café Wi‑Fi", 40, "")
    nm.visible("Corp", 55, "WPA2 802.1X")
    nm.saved("Rainbow Unicorns", key="rainbow-key", active=True, timestamp=200)
    nm.saved("Unicorn Poop", key="poop-key-1", timestamp=100)
    return WifiService(nm, sync=lambda: None, synchronous=True)


class Wifi(QObject):
    """Registered as `Wifi` under `import Osmose`. Read by DeviceMenu and WifiView."""

    availabilityChanged = Signal()
    connectionChanged = Signal()
    networksChanged = Signal()
    busyChanged = Signal()
    resultChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._service: WifiService | None = None
        self._state = WifiState()
        self._watching = False
        self._next_refresh: float | None = None

    def attach(self, service: WifiService) -> None:
        self._service = service

    # ── Properties ───────────────────────────────────────────────────────
    @Property(bool, notify=availabilityChanged)
    def available(self) -> bool:
        return self._state.available

    @Property(str, notify=availabilityChanged)
    def reason(self) -> str:
        return self._state.reason

    @Property(str, notify=connectionChanged)
    def connectedSsid(self) -> str:
        return self._state.connected_ssid

    @Property(int, notify=connectionChanged)
    def signal(self) -> int:
        return self._state.signal

    @Property(list, notify=networksChanged)
    def networks(self) -> list:
        saved = self._state.saved
        return [{"ssid": n.ssid, "signal": n.signal, "security": n.security,
                 "current": n.current, "saved": n.ssid in saved}
                for n in self._state.networks]

    @Property(list, notify=networksChanged)
    def outOfRange(self) -> list:
        return list(self._state.out_of_range())

    @Property(str, notify=busyChanged)
    def busy(self) -> str:
        return self._state.busy

    @Property(str, notify=resultChanged)
    def resultText(self) -> str:
        return self._state.result_text

    @Property(bool, notify=resultChanged)
    def resultOk(self) -> bool:
        return self._state.result_ok

    # ── Slots ────────────────────────────────────────────────────────────
    @Slot(bool)
    def setWatching(self, on: bool) -> None:
        if on and not self._watching:
            self._next_refresh = None           # look at once
        self._watching = bool(on)

    @Slot(str, result=bool)
    def validKey(self, key: str) -> bool:
        return valid_psk(key)

    def _submit(self, op: str, **kw) -> None:
        if self._service is not None:
            self._service.submit(op, **kw)

    @Slot()
    def rescan(self) -> None:
        self._submit("rescan")

    @Slot(str, str)
    def join(self, ssid: str, key: str) -> None:
        self._submit("join", ssid=ssid, key=key or None)

    @Slot(str)
    def connect(self, ssid: str) -> None:
        self._submit("connect", ssid=ssid)

    @Slot(str, str)
    def changePassword(self, ssid: str, key: str) -> None:
        self._submit("change_password", ssid=ssid, key=key)

    @Slot(str)
    def forget(self, ssid: str) -> None:
        self._submit("forget", ssid=ssid)

    # ── The tick ─────────────────────────────────────────────────────────
    def poll(self, now: float) -> None:
        service = self._service
        if service is None:
            return
        if self._watching and (self._next_refresh is None or now >= self._next_refresh):
            service.submit("refresh")
            self._next_refresh = now + REFRESH_S
        if service.synchronous:
            service.run_pending()
        self._publish(service.snapshot())

    def _publish(self, state: WifiState) -> None:
        old, self._state = self._state, state
        if (old.available, old.reason) != (state.available, state.reason):
            self.availabilityChanged.emit()
        if (old.connected_ssid, old.signal) != (state.connected_ssid, state.signal):
            self.connectionChanged.emit()
        if (old.networks, old.saved) != (state.networks, state.saved):
            self.networksChanged.emit()
        if old.busy != state.busy:
            self.busyChanged.emit()
        if (old.result_ok, old.result_text) != (state.result_ok, state.result_text):
            self.resultChanged.emit()
