################################################################################
# test_wifi_service.py — every Wi-Fi operation, against FakeNmcli.
#
# The fake answers exactly the argv the service issues, so these pin both the
# behaviour the owner chose (a failed join is UNDONE, the previous network
# restored) and the rule that cannot be checked by eye on the Pi: the key is
# on stdin, never in argv.
################################################################################

import time

import pytest

from osmose.core.wifi import (
    UNSUPPORTED_TEXT,
    FakeNmcli,
    WifiService,
    WifiUnavailable,
)

KEY = "s3cr3t-Key!"


def fake() -> FakeNmcli:
    nm = FakeNmcli()
    nm.visible("Home", 80, "WPA2", key="home-key-1")
    nm.visible("Maker", 60, "WPA2", key=KEY)
    nm.visible("Cafe", 40, "")
    nm.visible("Corp", 55, "WPA2 802.1X")
    nm.saved("Home", key="home-key-1", active=True, timestamp=200)
    nm.saved("Away", key="away-key-1", timestamp=100)
    return nm


class Order:
    """Records sync() and publication in one sequence."""

    def __init__(self):
        self.events: list[str] = []

    def sync(self):
        self.events.append("sync")


def service(nm, order=None):
    order = order or Order()
    svc = WifiService(nm, sync=order.sync)
    svc.on_publish = lambda state: order.events.append(f"publish:{state.result_text}")
    return svc, order


def ssids_saved(nm, ssid):
    return sorted(p.uuid for p in nm.profiles.values() if p.ssid == ssid)


def test_refresh_reports_connected_network_and_saved_profiles():
    nm = fake()
    svc, _ = service(nm)
    svc.submit("refresh")
    svc.run_pending()
    state = svc.snapshot()
    assert state.available and state.connected_ssid == "Home" and state.signal == 80
    assert set(state.saved) == {"Home", "Away"}
    assert state.out_of_range() == ("Away",)
    assert [n.ssid for n in state.networks] == ["Home", "Maker", "Corp", "Cafe"]


def test_join_success_syncs_before_publishing():
    nm = fake()
    svc, order = service(nm)
    svc.submit("join", ssid="Maker", key=KEY)
    svc.run_pending()
    assert svc.snapshot().result_text == "connected to Maker"
    assert nm.active_ssid() == "Maker"
    final = order.events.index("publish:connected to Maker")
    assert "sync" in order.events[:final]


def test_no_key_ever_appears_in_argv():
    nm = fake()
    svc, _ = service(nm)
    svc.submit("join", ssid="Maker", key=KEY)
    svc.run_pending()
    svc.submit("change_password", ssid="Maker", key=KEY + "2x")
    svc.run_pending()
    assert nm.calls, "the fake saw nothing"
    assert not any(KEY in arg for argv in nm.calls for arg in argv)
    assert KEY in [text.strip() for text in nm.inputs if text]


def test_wrong_password_is_undone_and_previous_reconnected():
    nm = fake()
    before = ssids_saved(nm, "Maker")
    svc, _ = service(nm)
    svc.submit("join", ssid="Maker", key="wrong-key-123")
    svc.run_pending()
    text = svc.snapshot().result_text
    assert text.startswith("wrong password")
    assert "reconnected to Home" in text
    assert ssids_saved(nm, "Maker") == before
    assert nm.active_ssid() == "Home"
    assert not svc.snapshot().result_ok


def test_failed_join_with_nothing_active_says_so():
    nm = fake()
    nm.active = None
    svc, _ = service(nm)
    svc.submit("join", ssid="Maker", key="wrong-key-123")
    svc.run_pending()
    assert svc.snapshot().result_text.endswith("no network was active before")
    assert not any(argv[-3:-1] == ["up", "uuid"] for argv in nm.calls)


def test_timeout_is_undone_and_named():
    nm = fake()
    nm.time_out.add("Maker")
    before = ssids_saved(nm, "Maker")
    svc, _ = service(nm)
    svc.submit("join", ssid="Maker", key=KEY)
    svc.run_pending()
    assert svc.snapshot().result_text.startswith("timed out")
    assert ssids_saved(nm, "Maker") == before
    assert nm.active_ssid() == "Home"


def test_change_password_success_replaces_old_profiles():
    nm = fake()
    old = ssids_saved(nm, "Home")
    nm.passwords["Home"] = "home-key-2"
    svc, _ = service(nm)
    svc.submit("change_password", ssid="Home", key="home-key-2")
    svc.run_pending()
    now = ssids_saved(nm, "Home")
    assert len(now) == 1 and now != old
    assert nm.active_ssid() == "Home"
    assert svc.snapshot().result_ok


def test_change_password_failure_keeps_old_profiles():
    nm = fake()
    old = ssids_saved(nm, "Home")
    svc, _ = service(nm)
    svc.submit("change_password", ssid="Home", key="not-the-key")
    svc.run_pending()
    assert ssids_saved(nm, "Home") == old
    assert nm.active_ssid() == "Home"
    assert svc.snapshot().result_text.startswith("wrong password")


def test_forget_deletes_every_profile_for_the_ssid():
    nm = fake()
    nm.saved("Away", key="away-key-1", timestamp=50)
    order = Order()
    svc, _ = service(nm, order)
    svc.submit("forget", ssid="Away")
    svc.run_pending()
    assert ssids_saved(nm, "Away") == []
    assert "sync" in order.events
    assert "Away" not in svc.snapshot().saved


def test_connect_uses_the_most_recently_used_profile():
    nm = fake()
    nm.visible("Away", 30, "WPA2", key="away-key-1")
    newest = nm.saved("Away", key="away-key-1", timestamp=300)
    svc, _ = service(nm)
    svc.submit("connect", ssid="Away")
    svc.run_pending()
    assert nm.active == newest
    assert svc.snapshot().result_text == "connected to Away"


def test_a_failed_connect_goes_back_to_the_previous_network():
    nm = fake()
    svc, _ = service(nm)
    svc.submit("connect", ssid="Away")          # saved, but not in range
    svc.run_pending()
    assert svc.snapshot().result_text.startswith("not found")
    assert nm.active_ssid() == "Home"


def test_unsupported_and_invalid_key_are_refused_without_running_nmcli():
    nm = fake()
    svc, _ = service(nm)
    svc.submit("refresh")
    svc.run_pending()
    nm.calls.clear()
    svc.submit("join", ssid="Corp", key=KEY)
    svc.run_pending()
    assert svc.snapshot().result_text == UNSUPPORTED_TEXT
    svc.submit("join", ssid="Maker", key="short")
    svc.run_pending()
    assert svc.snapshot().result_text.startswith("a Wi-Fi password is")
    assert not any("connect" in argv for argv in nm.calls)


def test_an_open_network_joins_without_a_key_or_stdin():
    nm = fake()
    svc, _ = service(nm)
    svc.submit("join", ssid="Cafe", key=None)
    svc.run_pending()
    assert nm.active_ssid() == "Cafe"
    connect = next(argv for argv in nm.calls if "connect" in argv)
    assert "--ask" not in connect


def test_submit_refuses_a_duplicate_while_one_is_pending():
    svc, _ = service(fake())
    assert svc.submit("rescan")
    assert not svc.submit("rescan")
    svc.run_pending()
    assert svc.submit("rescan")


def test_missing_nmcli_is_unavailable_with_reason():
    def absent(argv, stdin_text, timeout):
        raise WifiUnavailable("nmcli is not installed on this machine")

    svc, _ = service(absent)
    svc.submit("refresh")
    svc.run_pending()
    state = svc.snapshot()
    assert not state.available
    assert state.reason == "nmcli is not installed on this machine"
    assert svc.submit("join", ssid="X", key=KEY)
    svc.run_pending()                            # a no-op, not a crash


def test_busy_names_the_operation_while_it_runs():
    nm = fake()
    seen = []
    svc, _ = service(nm)
    svc.on_publish = lambda state: seen.append(state.busy)
    svc.submit("rescan")
    svc.run_pending()
    assert "rescan" in seen and seen[-1] == ""


def test_worker_thread_runs_and_stops():
    svc, _ = service(fake())
    svc.start()
    try:
        svc.submit("refresh")
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            state = svc.snapshot()
            if state.available and not state.busy:
                break
            time.sleep(0.01)
        assert svc.snapshot().connected_ssid == "Home"
    finally:
        svc.stop()
    assert not svc.running


@pytest.mark.parametrize("stderr,expected", [
    ("Error: Connection activation failed: Secrets were required, but not provided.",
     "wrong password"),
    ("Error: No network with SSID 'X' found.", "not found"),
    ("Error: Timeout expired (30 seconds)", "timed out"),
])
def test_stderr_maps_to_plain_words(stderr, expected):
    from osmose.core.wifi import describe_failure
    assert describe_failure(4, stderr) == expected


def test_change_password_keeps_a_REUSED_profile_that_is_now_active():
    """Real nmcli may reuse the existing profile for an SSID rather than make a
    new one. Then the profile that now holds the new key IS one of `before` —
    and deleting `before` on success would forget the network it just fixed."""
    nm = fake()
    nm.reuse_existing = True
    nm.passwords["Home"] = "home-key-2"
    svc, _ = service(nm)
    svc.submit("change_password", ssid="Home", key="home-key-2")
    svc.run_pending()
    assert nm.active_ssid() == "Home"
    assert len(ssids_saved(nm, "Home")) == 1
    assert svc.snapshot().result_text == "password changed for Home"


def test_a_failed_list_keeps_what_was_shown_and_says_so():
    nm = fake()
    svc, _ = service(nm)
    svc.submit("refresh")
    svc.run_pending()
    nm.list_fails = True
    svc.submit("rescan")
    svc.run_pending()
    state = svc.snapshot()
    assert state.connected_ssid == "Home"
    assert [n.ssid for n in state.networks][:1] == ["Home"]
    assert state.result_text.startswith("could not list networks")


def test_an_unexpected_error_fails_one_operation_and_not_the_worker():
    calls = []

    def flaky(argv, stdin_text, timeout):
        calls.append(argv)
        raise OSError("resource temporarily unavailable")

    svc, _ = service(flaky)
    svc.start()
    try:
        assert svc.submit("refresh")
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and not svc.snapshot().result_text:
            time.sleep(0.01)
        assert svc.snapshot().result_text.startswith("failed:")
        assert svc.running, "one bad operation killed the worker"
    finally:
        svc.stop()
