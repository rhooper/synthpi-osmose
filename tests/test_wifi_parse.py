################################################################################
# test_wifi_parse.py — what `nmcli -t` prints, read into what the panel shows.
#
# The terse format escapes a `:` inside a field as `\:` and a backslash as `\\`,
# and an SSID is the one field an owner chooses — so a network called
# "My:Net" is the case a naive `split(":")` gets wrong without a sound.
################################################################################

from osmose.core.wifi import (
    Network,
    Profile,
    WifiState,
    parse_profiles,
    parse_wifi_list,
    security_of,
    split_terse,
    valid_psk,
)


def test_split_terse_honours_escaped_colons_and_backslashes():
    assert split_terse(r"*:My\:Net\\x:70:WPA2") == ["*", "My:Net\\x", "70", "WPA2"]


def test_security_mapping():
    for column in ("", "OWE"):
        assert security_of(column) == "open"
    for column in ("WPA2", "WPA1 WPA2", "WPA3", "WPA2 WPA3"):
        assert security_of(column) == "psk"
    for column in ("WPA2 802.1X", "802.1X", "WEP"):
        assert security_of(column) == "unsupported"


def test_duplicate_ssid_keeps_the_strongest_and_current():
    out = " :Home:40:WPA2\n*:Home:82:WPA2\n"
    assert parse_wifi_list(out) == (Network("Home", 82, "psk", True),)


def test_a_weaker_duplicate_in_use_still_marks_the_network_current():
    out = "*:Home:40:WPA2\n :Home:82:WPA2\n"
    assert parse_wifi_list(out) == (Network("Home", 82, "psk", True),)


def test_blank_ssids_are_dropped_and_order_is_signal_then_name():
    out = " ::90:WPA2\n :Beta:50:WPA2\n :Alpha:50:\n :Gamma:70:WPA2\n"
    assert [n.ssid for n in parse_wifi_list(out)] == ["Gamma", "Alpha", "Beta"]


def test_non_ascii_and_spaced_ssids_survive():
    out = " :Café Wi‑Fi:40:\n*:Rainbow Unicorns:82:WPA2\n"
    nets = parse_wifi_list(out)
    assert [n.ssid for n in nets] == ["Rainbow Unicorns", "Café Wi‑Fi"]
    assert nets[1].security == "open"


def test_parse_profiles_keeps_only_wifi():
    out = ("Rainbow Unicorns:1111-a:802-11-wireless:1732370000:yes\n"
           "netplan-eth0:2222-b:802-3-ethernet:1732370001:no\n"
           "My\\:Net:3333-c:802-11-wireless:0:no\n")
    assert parse_profiles(out) == (
        Profile("1111-a", "", 1732370000, True),
        Profile("3333-c", "", 0, False),
    )


def test_valid_psk():
    assert not valid_psk("1234567")
    assert valid_psk("12345678")
    assert valid_psk("a" * 63)
    assert valid_psk("a" * 64)
    assert not valid_psk("g" * 64)
    assert not valid_psk("a" * 65)


def test_out_of_range():
    state = WifiState(available=True, reason="", connected_ssid="Home", signal=80,
                      networks=(Network("Home", 80, "psk", True),),
                      saved={"Home": ("u1",), "Maker": ("u2",)},
                      busy="", result_ok=True, result_text="")
    assert state.out_of_range() == ("Maker",)
