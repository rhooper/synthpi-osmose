################################################################################
# test_wifi_view.py — SYSTEM → DEVICE's Wi-Fi row and the full-panel view.
#
# Against `--fake-wifi`'s four networks (`models/wifi.py`'s `fake_service`):
# Rainbow Unicorns (saved, connected), MakerSpace-5G (WPA, key "maker-space"),
# Café Wi‑Fi (open), Corp (enterprise — unsupported), and Unicorn Poop, saved
# but out of range. Every tap goes through a real TapHandler that must be
# enabled, so a control a finger cannot reach fails here.
################################################################################

import time
from dataclasses import replace

import pytest

from osmose.core.wifi import UNSUPPORTED_TEXT

from .surface import Surface, descend, run_for, tap_targets

WARNING = "you are connected through this network — the panel, and ssh, will go offline"


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


def pump(surface, rounds=3):
    """The tick, by hand: the fake service runs on `Wifi.poll`."""
    for _ in range(rounds):
        surface.models.wifi.poll(time.monotonic())
        run_for(0.03)


def tap(item):
    handler = next(child for child in item.children()
                   if "TapHandler" in child.metaObject().className())
    assert handler.property("enabled"), f"{item.objectName()} cannot be reached"
    handler.tapped.emit(None, None)
    run_for(0.04)


def named(surface, name):
    found = [i for i in descend(surface.window.contentItem(),
                                lambda c: c.objectName() == name) if i.isVisible()]
    assert found, f"no visible {name}"
    return found


def device_tab(surface):
    surface.models.view.setProperty("infoOpen", True)
    surface.models.view.setProperty("infoView", "device")
    run_for(0.05)
    pump(surface)


def open_view(surface):
    device_tab(surface)
    tap(named(surface, "wifiOpen")[0])
    pump(surface)
    return named(surface, "wifiView")[0]


def row(surface, ssid, name="wifiRow"):
    for item in named(surface, name):
        if item.property("ssid") == ssid:
            return item
    raise AssertionError(f"no {name} for {ssid!r}")


def result(surface) -> str:
    return named(surface, "wifiResult")[0].property("text")


def test_device_row_shows_connected_network(surface):
    device_tab(surface)
    assert "Rainbow Unicorns" in named(surface, "wifiStatus")[0].property("text")


def test_wifi_view_lists_visible_strongest_first_and_saved_section(surface):
    open_view(surface)
    ssids = [r.property("ssid") for r in named(surface, "wifiRow")]
    assert ssids[:2] == ["Rainbow Unicorns", "MakerSpace-5G"]
    assert {"Café Wi‑Fi", "Corp"} <= set(ssids)
    assert [r.property("ssid") for r in named(surface, "wifiSavedRow")] == ["Unicorn Poop"]


def test_joining_a_psk_network_asks_for_a_key_and_join_enables_only_when_valid(surface):
    open_view(surface)
    tap(row(surface, "MakerSpace-5G"))
    entry = named(surface, "wifiPasswordEntry")[0]
    ok = descend(entry, lambda c: c.objectName() == "textEntryOk")[0]
    entry.setProperty("text", "short")
    run_for(0.02)
    handler = next(c for c in ok.children() if "TapHandler" in c.metaObject().className())
    assert not handler.property("enabled")
    entry.setProperty("text", "maker-space")
    run_for(0.02)
    tap(ok)
    pump(surface)
    assert result(surface) == "connected to MakerSpace-5G"
    assert surface.models.wifi.property("connectedSsid") == "MakerSpace-5G"


def test_open_network_joins_without_a_key(surface):
    open_view(surface)
    tap(row(surface, "Café Wi‑Fi"))
    pump(surface)
    assert result(surface) == "connected to Café Wi‑Fi"


def test_wrong_password_result_is_shown_in_words(surface):
    open_view(surface)
    tap(row(surface, "MakerSpace-5G"))
    entry = named(surface, "wifiPasswordEntry")[0]
    entry.setProperty("text", "not-the-key")
    run_for(0.02)
    tap(descend(entry, lambda c: c.objectName() == "textEntryOk")[0])
    pump(surface)
    assert result(surface).startswith("wrong password")
    assert "reconnected to Rainbow Unicorns" in result(surface)


def test_forget_needs_two_taps_and_warns_on_the_active_network(surface):
    open_view(surface)
    tap(row(surface, "Rainbow Unicorns"))
    named(surface, "wifiChooser")
    tap(named(surface, "wifiForget")[0])
    pump(surface)
    assert WARNING in named(surface, "wifiWarning")[0].property("text")
    assert "Rainbow Unicorns" in surface.models.wifi.property("connectedSsid")
    tap(named(surface, "wifiForget")[0])
    pump(surface)
    assert result(surface) == "forgot Rainbow Unicorns"


def test_change_password_on_the_active_network_warns_first(surface):
    open_view(surface)
    tap(row(surface, "Rainbow Unicorns"))
    tap(named(surface, "wifiChangePassword")[0])
    assert WARNING in named(surface, "wifiWarning")[0].property("text")
    tap(named(surface, "wifiChangePassword")[0])
    assert named(surface, "wifiPasswordEntry")


def test_a_saved_out_of_range_network_can_be_forgotten(surface):
    open_view(surface)
    tap(row(surface, "Unicorn Poop", "wifiSavedRow"))
    tap(named(surface, "wifiForget")[0])
    tap(named(surface, "wifiForget")[0])
    pump(surface)
    assert result(surface) == "forgot Unicorn Poop"


def test_unsupported_network_says_so_and_does_nothing(surface):
    open_view(surface)
    tap(row(surface, "Corp"))
    pump(surface)
    assert result(surface) == UNSUPPORTED_TEXT
    assert not [i for i in descend(surface.window.contentItem(),
                                   lambda c: c.objectName() in
                                   ("wifiPasswordEntry", "wifiChooser"))
                if i.isVisible()]


def test_leaving_the_tab_closes_the_view(surface):
    open_view(surface)
    surface.models.view.setProperty("infoView", "diagnostics")
    run_for(0.04)
    surface.models.view.setProperty("infoView", "device")
    run_for(0.04)
    assert named(surface, "deviceBand")
    assert not [i for i in descend(surface.window.contentItem(),
                                   lambda c: c.objectName() == "wifiView")
                if i.isVisible()]


def test_actions_disabled_while_busy(surface):
    open_view(surface)
    wifi = surface.models.wifi
    wifi._publish(replace(wifi._state, busy="join"))
    run_for(0.03)
    rescan = named(surface, "wifiRescan")[0]
    handler = next(c for c in rescan.children() if "TapHandler" in c.metaObject().className())
    assert not handler.property("enabled")
    assert named(surface, "wifiBusy")[0].property("text") == "working…"


def test_the_wifi_controls_are_tap_targets_of_finger_size(surface):
    open_view(surface)
    names = {item.objectName(): item for item, _ in tap_targets(surface.window)}
    for name in ("wifiClose", "wifiRescan", "wifiRow", "wifiSavedRow"):
        assert name in names, f"{name} is not a reachable tap target"
        assert names[name].height() >= 28


def test_a_background_refresh_does_not_make_the_list_inert(surface):
    open_view(surface)
    wifi = surface.models.wifi
    wifi._publish(replace(wifi._state, busy="refresh"))
    run_for(0.03)
    rescan = named(surface, "wifiRescan")[0]
    handler = next(c for c in rescan.children() if "TapHandler" in c.metaObject().className())
    assert handler.property("enabled")
    row_handler = next(c for c in row(surface, "MakerSpace-5G").children()
                       if "TapHandler" in c.metaObject().className())
    assert row_handler.property("enabled")
