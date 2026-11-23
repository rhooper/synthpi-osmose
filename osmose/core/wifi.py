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

import os
import string
import subprocess
import threading
import uuid as uuidlib
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Literal

from ..log import logger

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


################################################################################
# Running nmcli — and a stand-in that answers the same argv.
################################################################################


log = logger("wifi")

#: run(argv, stdin_text, timeout) -> (exit code, stdout, stderr)
Runner = Callable[[list[str], "str | None", float], tuple[int, str, str]]

WAIT_S = 30          # nmcli --wait for a join or a connect
RESCAN_S = 20.0      # the bound on a rescan
TIMEOUT_EXIT = 124   # what a timed-out run reports, like coreutils' timeout(1)

LIST = ["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list"]
PROFILES = ["nmcli", "-t", "-f", "NAME,UUID,TYPE,TIMESTAMP,ACTIVE", "connection", "show"]
KEY_RULE = "a Wi-Fi password is 8–63 characters, or 64 hex digits"


class WifiUnavailable(Exception):
    """There is no nmcli to run — the dev Mac, or a broken install."""


def subprocess_runner(argv: list[str], stdin_text: str | None,
                      timeout: float) -> tuple[int, str, str]:
    """The real runner. The key, if any, is `stdin_text` — never in argv."""
    try:
        done = subprocess.run(argv, input=stdin_text, capture_output=True,
                              text=True, timeout=timeout, check=False)
    except FileNotFoundError as error:
        raise WifiUnavailable("nmcli is not installed on this machine") from error
    except subprocess.TimeoutExpired:
        return TIMEOUT_EXIT, "", "timed out"
    return done.returncode, done.stdout, done.stderr


def describe_failure(code: int, stderr: str) -> str:
    """nmcli's exit and stderr, as the words the panel shows."""
    text = stderr.lower()
    if code == TIMEOUT_EXIT or "timeout" in text or "timed out" in text:
        return "timed out"
    if ("secrets were required" in text or "802-1x" in text or "psk" in text
            or "password" in text):
        return "wrong password"
    if "no network with ssid" in text or "not found" in text:
        return "not found"
    first = stderr.strip().splitlines()[0] if stderr.strip() else ""
    return f"failed: {first}" if first else f"failed (exit {code})"


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", "\\:")


@dataclass
class FakeProfile:
    uuid: str
    ssid: str
    key: str | None
    timestamp: int


class FakeNmcli:
    """A scripted NetworkManager answering exactly the argv `WifiService` issues.

    Used by the suite and by `--fake-wifi`. It models the two behaviours the
    service exists to handle: `device wifi connect` makes a profile EVEN WHEN
    IT FAILS, and activating anything first drops what was active.
    """

    def __init__(self):
        self.networks: dict[str, tuple[int, str]] = {}
        self.passwords: dict[str, str] = {}
        self.profiles: dict[str, FakeProfile] = {}
        self.active: str | None = None
        self.time_out: set[str] = set()
        #: Real nmcli may hand a same-SSID join to the EXISTING profile rather
        #: than make a new one — unverified on the Pi, so the fake can do both.
        self.reuse_existing = False
        #: `device wifi list` exits non-zero (a busy radio, a rate-limited rescan).
        self.list_fails = False
        self.calls: list[list[str]] = []
        self.inputs: list[str | None] = []
        self._clock = 1000

    # ── Arranging ────────────────────────────────────────────────────────
    def visible(self, ssid: str, signal: int, security: str, key: str | None = None):
        self.networks[ssid] = (signal, security)
        if key is not None:
            self.passwords[ssid] = key

    def saved(self, ssid: str, key: str | None = None, active: bool = False,
              timestamp: int = 0) -> str:
        uid = str(uuidlib.uuid4())
        self.profiles[uid] = FakeProfile(uid, ssid, key, timestamp)
        if active:
            self.active = uid
        return uid

    def active_ssid(self) -> str | None:
        return self.profiles[self.active].ssid if self.active in self.profiles else None

    # ── Answering ────────────────────────────────────────────────────────
    def __call__(self, argv, stdin_text, timeout):
        self.calls.append(list(argv))
        self.inputs.append(stdin_text)
        args = [a for a in argv[1:] if a != "--ask"]
        if args[:2] == ["--wait", str(WAIT_S)]:
            args = args[2:]
        if argv[:len(LIST)] == LIST:
            if self.list_fails:
                return 1, "", "Error: Scanning not allowed while unavailable."
            return 0, self._list(), ""
        if argv == PROFILES:
            return 0, self._profiles(), ""
        if args[:4] == ["-t", "-g", "802-11-wireless.ssid", "connection"]:
            profile = self.profiles.get(args[-1])
            return (0, _escape(profile.ssid) + "\n", "") if profile else (10, "", "Error: unknown")
        if args[:3] == ["device", "wifi", "connect"]:
            return self._connect(args[3], stdin_text)
        if args[:3] == ["connection", "up", "uuid"]:
            return self._up(args[3])
        if args[:3] == ["connection", "delete", "uuid"]:
            self.profiles.pop(args[3], None)
            if self.active == args[3]:
                self.active = None
            return 0, "", ""
        return 2, "", f"Error: the fake does not know {argv!r}"

    def _list(self) -> str:
        current = self.active_ssid()
        return "".join(
            f"{'*' if ssid == current else ' '}:{_escape(ssid)}:{signal}:{security}\n"
            for ssid, (signal, security) in self.networks.items())

    def _profiles(self) -> str:
        return "".join(
            f"{_escape(p.ssid)}:{p.uuid}:802-11-wireless:{p.timestamp}:"
            f"{'yes' if p.uuid == self.active else 'no'}\n"
            for p in self.profiles.values())

    def _connect(self, ssid, stdin_text):
        if ssid not in self.networks:
            return 10, "", f"Error: No network with SSID '{ssid}' found."
        self.active = None
        self._clock += 1
        key = stdin_text.strip() if stdin_text else None
        existing = [p for p in self.profiles.values() if p.ssid == ssid]
        if self.reuse_existing and existing:
            profile = max(existing, key=lambda p: p.timestamp)
            profile.key, profile.timestamp = key, self._clock
            return self._activate(profile.uuid)
        uid = self.saved(ssid, key=key, timestamp=self._clock)
        return self._activate(uid)

    def _up(self, uid):
        profile = self.profiles.get(uid)
        self.active = None
        if profile is None:
            return 10, "", "Error: unknown connection"
        if profile.ssid not in self.networks:
            return 4, "", (f"Error: Connection activation failed: No network "
                           f"with SSID '{profile.ssid}' found.")
        return self._activate(uid)

    def _activate(self, uid):
        profile = self.profiles[uid]
        if profile.ssid in self.time_out:
            return TIMEOUT_EXIT, "", "timed out"
        _, security = self.networks[profile.ssid]
        if security_of(security) == "psk" and profile.key != self.passwords.get(profile.ssid):
            return 4, "", ("Error: Connection activation failed: Secrets were "
                           "required, but not provided.")
        self.active = uid
        return 0, f"Device 'wlan0' successfully activated with '{uid}'.", ""


################################################################################
# The service — one operation at a time, on one worker thread.
################################################################################

OPS = ("refresh", "rescan", "join", "connect", "change_password", "forget")


class WifiService:
    """Queues Wi-Fi operations and runs them one at a time, off the GUI thread.

    `snapshot()` is the only thing the Qt side reads. `on_publish` (tests only)
    sees every state as it is published.
    """

    def __init__(self, runner: Runner, sync: Callable[[], None] = os.sync,
                 synchronous: bool = False):
        self._run = runner
        #: True for FakeNmcli alone: its queue is run on the tick by the model.
        #: A REAL service is never run that way — not unstarted, and not after
        #: its worker died — because that is nmcli on the GUI thread.
        self.synchronous = synchronous
        self._sync = sync
        self._lock = threading.Lock()
        self._wake = threading.Condition(self._lock)
        self._state = WifiState()
        self._queue: list[tuple[str, dict]] = []
        self._running_op = ""
        self._unavailable = ""
        self._thread: threading.Thread | None = None
        self._stopping = False
        self.on_publish: Callable[[WifiState], None] | None = None

    # ── The outside ──────────────────────────────────────────────────────
    def snapshot(self) -> WifiState:
        with self._lock:
            return self._state

    def submit(self, op: str, **kw) -> bool:
        """Queue `op`. False if one of the same kind is queued or running."""
        if op not in OPS:
            raise ValueError(f"unknown Wi-Fi operation {op!r}")
        with self._wake:
            if op == self._running_op or any(name == op for name, _ in self._queue):
                return False
            self._queue.append((op, kw))
            self._wake.notify()
        return True

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        self._stopping = False
        self._thread = threading.Thread(target=self._loop, name="wifi", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        with self._wake:
            self._stopping = True
            self._wake.notify()
        if self._thread is not None:
            self._thread.join(timeout=WAIT_S * 2 + RESCAN_S)

    def run_pending(self) -> None:
        """Run the queue on THIS thread — what the tests drive."""
        while True:
            with self._lock:
                if not self._queue:
                    return
                op, kw = self._queue.pop(0)
                self._running_op = op
            self._perform(op, kw)

    # ── The worker ───────────────────────────────────────────────────────
    def _loop(self) -> None:
        while True:
            with self._wake:
                while not self._queue and not self._stopping:
                    self._wake.wait()
                if self._stopping:
                    return
                op, kw = self._queue.pop(0)
                self._running_op = op
            self._perform(op, kw)

    def _perform(self, op: str, kw: dict) -> None:
        try:
            if self._unavailable:
                return
            self._publish(busy=op)
            try:
                getattr(self, f"_op_{op}")(**kw)
            except WifiUnavailable as error:
                self._unavailable = str(error)
                log.warning("wifi unavailable: %s", error)
                self._publish(available=False, reason=str(error))
            except Exception as error:
                # An OSError from subprocess, odd output, a bug: this operation
                # fails in words and the worker lives to run the next one. A
                # dead worker would leave Wi-Fi silently unresponsive.
                log.exception("wifi %s failed", op)
                self._result(False, f"failed: {error}")
        finally:
            with self._lock:
                self._running_op = ""
            self._publish(busy="")

    def _publish(self, **changes) -> None:
        with self._lock:
            self._state = _replace(self._state, **changes)
            state = self._state
        if self.on_publish is not None:
            self.on_publish(state)

    def _result(self, ok: bool, text: str) -> None:
        log.info("%s", text)
        self._publish(result_ok=ok, result_text=text)

    # ── Reading ──────────────────────────────────────────────────────────
    def _nm(self, argv: list[str], stdin_text: str | None = None,
            timeout: float = WAIT_S + 5) -> tuple[int, str, str]:
        return self._run(argv, stdin_text, timeout)

    def _read(self, rescan: bool = False) -> None:
        code, out, err = self._nm(LIST + ["--rescan", "yes" if rescan else "no"],
                                    timeout=RESCAN_S if rescan else 10.0)
        if code != 0:
            # Keep what is on screen: a busy radio is not "not connected".
            self._result(False, "could not list networks: " + describe_failure(code, err))
            return
        networks = parse_wifi_list(out)
        _, pout, _ = self._nm(PROFILES, timeout=10.0)
        saved: dict[str, list[tuple[int, str]]] = {}
        for profile in parse_profiles(pout):
            scode, sout, _ = self._nm(["nmcli", "-t", "-g", "802-11-wireless.ssid",
                                       "connection", "show", "uuid", profile.uuid],
                                      timeout=10.0)
            if scode != 0 or not sout.strip():
                continue
            ssid = split_terse(sout.rstrip("\n"))[0]
            saved.setdefault(ssid, []).append((profile.timestamp, profile.uuid))
        current = next((n for n in networks if n.current), None)
        self._publish(
            available=True, reason="", networks=networks,
            connected_ssid=current.ssid if current else "",
            signal=current.signal if current else 0,
            saved={ssid: tuple(u for _, u in sorted(pairs, reverse=True))
                   for ssid, pairs in saved.items()})

    def _active_uuid(self) -> tuple[str | None, str]:
        # Read first: the SSID of the active profile comes from `saved`, and
        # an operation may be the first thing this service ever does.
        self._read()
        _, out, _ = self._nm(PROFILES, timeout=10.0)
        state = self.snapshot()
        for profile in parse_profiles(out):
            if profile.active:
                ssid = next((s for s, uids in state.saved.items()
                             if profile.uuid in uids), state.connected_ssid)
                return profile.uuid, ssid
        return None, ""

    def _uuids_for(self, ssid: str) -> tuple[str, ...]:
        """`ssid`'s saved profiles, freshly read, the most recently used first."""
        self._read()
        return self.snapshot().saved.get(ssid, ())

    # ── The operations ───────────────────────────────────────────────────
    def _op_refresh(self) -> None:
        self._read()

    def _op_rescan(self) -> None:
        self._read(rescan=True)

    def _security(self, ssid: str) -> Security | None:
        return next((n.security for n in self.snapshot().networks if n.ssid == ssid), None)

    def _refuse(self, ssid: str, key: str | None) -> str:
        security = self._security(ssid)
        if security == "unsupported":
            return UNSUPPORTED_TEXT
        if security != "open" and key is not None and not valid_psk(key):
            return KEY_RULE
        return ""

    def _op_join(self, ssid: str, key: str | None = None) -> None:
        self._attempt(ssid, key, verb="connected to")

    def _op_change_password(self, ssid: str, key: str) -> None:
        self._attempt(ssid, key, verb="password changed for")

    def _attempt(self, ssid: str, key: str | None, verb: str) -> None:
        """Join `ssid` with `key`; on any failure, undo and go back.

        The undo is the owner's decision (2026-11-23): a typo must never leave
        a bad key saved or the panel offline. Pre-existing profiles for the
        SSID are replaced only on SUCCESS, which is how CHANGE PASSWORD avoids
        `connection modify … psk KEY` — a key in argv.
        """
        refusal = self._refuse(ssid, key)
        if refusal:
            self._result(False, refusal)
            return
        previous, previous_ssid = self._active_uuid()
        before = set(self._uuids_for(ssid))
        argv = ["nmcli"] + (["--ask"] if key else []) + [
            "--wait", str(WAIT_S), "device", "wifi", "connect", ssid]
        code, _, err = self._nm(argv, stdin_text=(key + "\n") if key else None)
        if code == 0:
            # Replace the old profiles — but never the one now ACTIVE: real
            # nmcli may have reused an existing profile for this SSID, and then
            # the profile holding the new key is one of `before`.
            active, _ = self._active_uuid()
            for uid in before - {active}:
                self._nm(["nmcli", "connection", "delete", "uuid", uid], timeout=10.0)
            self._sync()
            self._read()
            self._result(True, f"{verb} {ssid}")
            return
        failure = describe_failure(code, err)
        for uid in set(self._uuids_for(ssid)) - before:
            self._nm(["nmcli", "connection", "delete", "uuid", uid], timeout=10.0)
        self._result(False, failure + self._go_back(previous, previous_ssid))

    def _go_back(self, previous: str | None, previous_ssid: str) -> str:
        """Re-activate what was active before; the words for the result."""
        if previous is None:
            self._sync()
            self._read()
            return "; no network was active before"
        code, _, _ = self._nm(["nmcli", "--wait", str(WAIT_S), "connection", "up",
                               "uuid", previous])
        self._sync()
        self._read()
        if code == 0:
            return f"; reconnected to {previous_ssid}"
        return f"; could not reconnect to {previous_ssid}"

    def _op_connect(self, ssid: str) -> None:
        uuids = self._uuids_for(ssid)
        if not uuids:
            self._result(False, f"{ssid} is not saved")
            return
        previous, previous_ssid = self._active_uuid()
        code, _, err = self._nm(["nmcli", "--wait", str(WAIT_S), "connection", "up",
                                 "uuid", uuids[0]])
        if code == 0:
            self._read()
            self._result(True, f"connected to {ssid}")
            return
        back = self._go_back(previous, previous_ssid) if previous != uuids[0] else ""
        self._result(False, describe_failure(code, err) + back)

    def _op_forget(self, ssid: str) -> None:
        for uid in self._uuids_for(ssid):
            self._nm(["nmcli", "connection", "delete", "uuid", uid], timeout=10.0)
        self._sync()
        self._read()
        self._result(True, f"forgot {ssid}")


def _replace(state: WifiState, **changes) -> WifiState:
    return replace(state, **changes)
