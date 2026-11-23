################################################################################
# test_wifi_model.py — the Wifi singleton: the service's snapshot, on the tick.
################################################################################

import pytest

from osmose.core.wifi import FakeNmcli, WifiService, WifiUnavailable
from osmose.qt.models.wifi import Wifi, fake_service

from .surface import app


@pytest.fixture
def qapp():
    return app()


def model(nm=None):
    nm = nm or FakeNmcli()
    if not nm.networks:
        nm.visible("Home", 80, "WPA2", key="home-key-1")
        nm.saved("Home", key="home-key-1", active=True, timestamp=10)
    wifi = Wifi()
    wifi.attach(WifiService(nm, sync=lambda: None, synchronous=True))
    return wifi, nm


def refreshes(nm) -> int:
    return sum(1 for argv in nm.calls if "list" in argv and "wifi" in argv)


def test_watching_refreshes_every_5s_and_not_otherwise(qapp):
    wifi, nm = model()
    wifi.poll(100.0)
    assert refreshes(nm) == 0                       # not watching: nothing asked
    wifi.setWatching(True)
    wifi.poll(100.0)
    first = refreshes(nm)
    assert first >= 1                               # immediately on the first watch
    wifi.poll(103.0)
    assert refreshes(nm) == first                   # not yet five seconds
    wifi.poll(105.1)
    assert refreshes(nm) > first
    wifi.setWatching(False)
    settled = refreshes(nm)
    wifi.poll(200.0)
    assert refreshes(nm) == settled


def test_snapshot_changes_emit_exactly_their_notify(qapp):
    wifi, _ = model()
    fired = []
    for name in ("availabilityChanged", "connectionChanged", "networksChanged",
                 "busyChanged", "resultChanged"):
        getattr(wifi, name).connect(lambda name=name: fired.append(name))
    wifi.setWatching(True)
    wifi.poll(1.0)
    assert {"availabilityChanged", "connectionChanged", "networksChanged"} <= set(fired)
    assert "resultChanged" not in fired               # a refresh reports nothing
    fired.clear()
    wifi.poll(2.0)                                    # nothing new to say
    assert fired == []
    assert wifi.property("connectedSsid") == "Home"
    assert wifi.property("networks")[0]["ssid"] == "Home"
    assert wifi.property("networks")[0]["saved"] is True


def test_slots_queue_operations_and_results_publish(qapp):
    nm = FakeNmcli()
    nm.visible("Home", 80, "WPA2", key="home-key-1")
    nm.visible("Maker", 60, "WPA2", key="maker-key-1")
    nm.saved("Home", key="home-key-1", active=True, timestamp=10)
    wifi, _ = model(nm)
    wifi.join("Maker", "maker-key-1")
    wifi.poll(1.0)
    assert wifi.property("resultText") == "connected to Maker"
    assert wifi.property("resultOk") is True
    assert wifi.property("connectedSsid") == "Maker"
    wifi.forget("Home")
    wifi.poll(2.0)
    assert wifi.property("resultText") == "forgot Home"


def test_an_empty_key_joins_as_open(qapp):
    nm = FakeNmcli()
    nm.visible("Cafe", 40, "")
    wifi, _ = model(nm)
    wifi.join("Cafe", "")
    wifi.poll(1.0)
    assert wifi.property("connectedSsid") == "Cafe"


def test_unavailable_reason_reaches_the_property(qapp):
    def absent(argv, stdin_text, timeout):
        raise WifiUnavailable("nmcli is not installed on this machine")

    wifi = Wifi()
    wifi.attach(WifiService(absent, sync=lambda: None, synchronous=True))
    wifi.setWatching(True)
    wifi.poll(1.0)
    assert wifi.property("available") is False
    assert wifi.property("reason") == "nmcli is not installed on this machine"


def test_valid_key(qapp):
    wifi = Wifi()
    assert not wifi.validKey("short")
    assert wifi.validKey("long enough")


def test_no_service_is_harmless(qapp):
    wifi = Wifi()
    wifi.setWatching(True)
    wifi.poll(1.0)
    wifi.join("X", "long enough")
    assert wifi.property("available") is False


def test_fake_service_is_seeded_for_the_bench(qapp):
    wifi = Wifi()
    wifi.attach(fake_service())
    wifi.setWatching(True)
    wifi.poll(1.0)
    ssids = [n["ssid"] for n in wifi.property("networks")]
    assert ssids[0] == "Rainbow Unicorns"
    assert {"MakerSpace-5G", "Café Wi‑Fi", "Corp"} <= set(ssids)
    assert wifi.property("outOfRange") == ["Unicorn Poop"]


def test_registered_singleton_exists(qapp):
    from osmose.qt.registry import REGISTERED
    assert ("Wifi", Wifi) in REGISTERED


def test_build_shell_with_fake_wifi_attaches_a_threadless_service(qapp, param_map):
    from osmose.qt import app as qtapp
    shell = qtapp.build_shell(param_map, no_midi=True, with_qml=False, fake_wifi=True)
    try:
        assert shell.wifi_service is not None and not shell.wifi_service.running
        assert shell.models.wifi in shell.timers.pollers
    finally:
        shell.close_policies()
        shell.engine.close()


def test_a_real_service_never_runs_on_the_tick(qapp):
    """Only a SYNCHRONOUS (fake) service is run by `poll`. A real one that was
    never started — or whose worker died — must not put nmcli on the GUI
    thread; it simply does nothing until its worker runs."""
    nm = FakeNmcli()
    nm.visible("Home", 80, "WPA2", key="home-key-1")
    wifi = Wifi()
    wifi.attach(WifiService(nm, sync=lambda: None))       # real-shaped, unstarted
    wifi.setWatching(True)
    wifi.poll(1.0)
    wifi.poll(7.0)
    assert nm.calls == []
