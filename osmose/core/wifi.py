################################################################################
# wifi.py — the panel's Wi-Fi, through `nmcli`, off the GUI thread.
#
# WHY THIS EXISTS: the owner occasionally moves the panel to another network
# (the maker space, a changed home password), and on 2026-11-23 an unclean
# power-off zeroed both saved networks on the card. Joining from the panel is
# both the everyday path and the recovery. docs/superpowers/specs/
# 2026-11-23-wifi-settings-design.md is the design.
#
# THREE RULES, AND EACH IS A REFUSAL RATHER THAN A HABIT:
#
#   * A KEY NEVER GOES IN ARGV. `/proc/*/cmdline` is world-readable on the Pi —
#     the same reason the control token never does (CLAUDE.md). A key reaches
#     nmcli on stdin and nowhere else; it is never logged and never kept.
#   * NOTHING HERE TOUCHES QT. This module is `core/` (tests/test_layering.py):
#     stdlib only. `osmose/qt/models/wifi.py` publishes its snapshots on the tick.
#   * A CHANGE IS ON THE CARD BEFORE IT IS REPORTED. NetworkManager keeps its
#     networks as netplan files, and the 2026-11-23 power cut left two of them
#     zero bytes long. Every modifying operation calls `sync()` before its
#     result is published.
################################################################################

import string
from dataclasses import dataclass, field
from typing import Literal

Security = Literal["open", "psk", "unsupported"]

#: What the panel will not try: enterprise (a username per person) and WEP. The
#: list shows them, so their absence is not a mystery, and a tap says this.
UNSUPPORTED_TEXT = "not supported on the panel — use ssh"


def split_terse(line: str) -> list[str]:
    """One `nmcli -t` line into its fields, honouring `\\:` and `\\\\`."""
    fields, current, escaped = [], [], False
    for char in line:
        if escaped:
            current.append(char)
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == ":":
            fields.append("".join(current))
            current = []
        else:
            current.append(char)
    fields.append("".join(current))
    return fields


def security_of(column: str) -> Security:
    """The SECURITY column, as the three things the panel can do about it."""
    words = column.split()
    if "802.1X" in words or "WEP" in words:
        return "unsupported"
    if not words or words == ["OWE"]:
        # OWE ("enhanced open") encrypts without a key: nothing to type.
        return "open"
    return "psk"


@dataclass(frozen=True)
class Network:
    """One SSID as the radio sees it — merged across bands and access points."""

    ssid: str
    signal: int
    security: Security
    current: bool


@dataclass(frozen=True)
class Profile:
    """One saved Wi-Fi connection. `ssid` is filled by a second nmcli call."""

    uuid: str
    ssid: str
    timestamp: int
    active: bool


def parse_wifi_list(out: str) -> tuple[Network, ...]:
    """`nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list`.

    The same SSID appears once per access point and band, so it is merged:
    the strongest signal, and current if ANY of its entries is in use. A blank
    SSID is a hidden network, which the panel does not offer.
    """
    merged: dict[str, Network] = {}
    for line in out.splitlines():
        if not line.strip():
            continue
        parts = split_terse(line)
        if len(parts) < 4 or not parts[1]:
            continue
        in_use, ssid, signal, security = parts[0], parts[1], parts[2], parts[3]
        try:
            strength = int(signal)
        except ValueError:
            strength = 0
        seen = merged.get(ssid)
        current = in_use.strip() == "*" or (seen is not None and seen.current)
        if seen is None or strength > seen.signal:
            merged[ssid] = Network(ssid, strength, security_of(security), current)
        elif current and not seen.current:
            merged[ssid] = Network(ssid, seen.signal, seen.security, True)
    return tuple(sorted(merged.values(), key=lambda n: (-n.signal, n.ssid)))


def parse_profiles(out: str) -> tuple[Profile, ...]:
    """`nmcli -t -f NAME,UUID,TYPE,TIMESTAMP,ACTIVE connection show`, Wi-Fi only."""
    profiles = []
    for line in out.splitlines():
        if not line.strip():
            continue
        parts = split_terse(line)
        if len(parts) < 5 or parts[2] != "802-11-wireless":
            continue
        try:
            stamp = int(parts[3])
        except ValueError:
            stamp = 0
        profiles.append(Profile(parts[1], "", stamp, parts[4] == "yes"))
    return tuple(profiles)


def valid_psk(key: str) -> bool:
    """WPA's own rule: a passphrase of 8-63 characters, or 64 hex digits."""
    if len(key) == 64:
        return all(char in string.hexdigits for char in key)
    return 8 <= len(key) <= 63


@dataclass(frozen=True)
class WifiState:
    """Everything the panel shows, as one value handed across the thread."""

    available: bool = False
    reason: str = ""
    connected_ssid: str = ""
    signal: int = 0
    networks: tuple[Network, ...] = ()
    #: SSID -> its saved profiles' uuids, the most recently used first.
    saved: dict[str, tuple[str, ...]] = field(default_factory=dict)
    busy: str = ""
    result_ok: bool = True
    result_text: str = ""

    def out_of_range(self) -> tuple[str, ...]:
        """Saved SSIDs the radio cannot see right now — still worth forgetting."""
        visible = {n.ssid for n in self.networks}
        return tuple(sorted(ssid for ssid in self.saved if ssid not in visible))
