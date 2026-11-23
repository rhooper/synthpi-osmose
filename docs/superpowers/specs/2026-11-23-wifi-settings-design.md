# Wi-Fi from the panel, a fuller keyboard, and a USB keyboard — design (2026-11-23)

## Why

The owner occasionally needs to put the panel on a different Wi-Fi network: at the maker space, or after changing the home router's password. Today that means pulling the SD card or bringing a laptop. On 2026-11-23 the Pi also lost both saved networks to an unclean power-off, which zeroed `/etc/netplan/90-NM-*.yaml`. Joining a network from the panel would have been the recovery.

Joining needs a real password, and the on-screen keyboard can't type one. It has lowercase letters, space, clear and backspace only. Fixing that also removes the "no digits in a setting name" limit (TODO.md). If a USB keyboard is plugged in, it should type wherever the on-screen keyboard is showing.

## Goals

1. **The DEVICE tab shows the Wi-Fi state.** SYSTEM → DEVICE gets a WI-FI row: the connected network, its signal, and a `WI-FI…` button.
2. **A full-panel Wi-Fi view.** It lists the visible networks, strongest first, marking which are saved and which are secured, and offers RESCAN and CLOSE.
   - Tapping an **unsaved** network asks for its password (or none, for an open network) and joins it.
   - Tapping a **saved** network offers CONNECT, CHANGE PASSWORD and FORGET.
3. **Every outcome is stated in words:** "connected", "wrong password", "timed out", "not found". Every change is flushed to the card (`os.sync()`) before the panel reports it done.
4. **The on-screen keyboard grows** a SHIFT key and a second page of digits and symbols. A password entry has a SHOW toggle and is masked by default.
5. **A plugged-in USB keyboard types** into whichever on-screen keyboard is showing. Return means OK, Escape means cancel/DONE, and Backspace deletes. A key press also wakes the screensaver and undims the panel, like a touch.

## Non-goals

These are the owner-approved scope. They need different screens.

- Hidden SSIDs.
- Enterprise Wi-Fi (802.1X, a username per person).
- Static IP or DNS settings.
- Ethernet settings and hotspot mode.
- Showing a saved network's password.
- Control-socket verbs for Wi-Fi.

## Anti-goals

- **A password in argv or in a log line.** `/proc/*/cmdline` is world-readable on the Pi; this is the same rule CLAUDE.md applies to the control token. Passwords also never go into the app's database, its export, the log ring, or a `SettingApply`-style event.
- **Wi-Fi work on the GUI thread.** A scan takes seconds and must never stall the panel.
- **Reporting "saved" before the change is on the card.**

## Constraints (measured 2026-11-23 on the card)

- The OS is Debian 13 (trixie).
  - NetworkManager uses netplan, so connections persist as `/etc/netplan/90-NM-<uuid>.yaml`.
  - `nmcli` is at `/usr/bin/nmcli`.
- **Permission is already granted.** `/usr/share/polkit-1/rules.d/org.freedesktop.NetworkManager.rules` gives `settings.modify.system` to an active local session in `sudo` or `netdev`, and `rhooper` is in both. The app runs as `rhooper` in the autologin X session, so no password prompt and no sudo are needed. **Unverified on the live Pi**: the build must confirm it there.
- **Layering** (`tests/test_layering.py`):
  - The nmcli wrapper is Qt-free. It goes in `osmose/core/`, which allows stdlib only (`subprocess`, `threading`).
  - The Qt model goes in `osmose/qt/models/`.
- **There are exactly two QTimers.** A model polls on the app tick via `Timers.pollers` (`qt/app.py`), like `Log.poll` and `Wire.poll`. A model must not own a QTimer.
- **The DEVICE tab is about 318 px high** inside InfoView. The Wi-Fi view is a full-panel takeover: a sibling Item with `visible: wifiOpen` that hides the DEVICE column. This is the `MatrixConfigBand` editor pattern.
- **Tap targets are at least 28 px** (`test_press.py`'s finger-size test). Every new key and button meets it.
- **The Mac has no nmcli.** A missing binary publishes `available = false` with a reason, and the controls are disabled with a caption, like the screensaver's `saverCaption`. A `--fake-wifi` flag gives `render_ui.py` and the suite a deterministic backend.
- **No window manager on the Pi.** Key events need an active X window. Nothing calls `requestActivate()` today, so the build must check on the Pi that a USB key reaches the app.

## Approaches (the owner picked 1)

1. **`nmcli` subprocesses off the GUI thread — CHOSEN.**
   - No new dependency.
   - Reproducible by hand over ssh.
   - The cost is polled status: every few seconds while the DEVICE tab or the Wi-Fi view is on screen, and on demand.
2. **NetworkManager over D-Bus (QtDBus).** Rejected: live signals, but several times the code against a large API, for an occasional task.
3. **libnm through PyGObject.** Rejected: a Debian system package that the pyenv Python 3.14 venv cannot load cleanly.

## Design

### `osmose/core/wifi.py` (Qt-free)

- **Pure parsers** for `nmcli -t` terse output, which escapes `:` as `\:` in SSIDs:
  - visible networks: `IN-USE,SSID,SIGNAL,SECURITY` from `nmcli -t -f … device wifi list`;
  - saved Wi-Fi connections, with name, uuid and SSID;
  - the device state.
  - Pinned by tests on recorded output, including SSIDs containing `:`, spaces and non-ASCII characters.
- **`Network` and `WifiState` frozen dataclasses:**
  - `available`, `reason`;
  - `connected_ssid`, `signal`;
  - `networks` (deduplicated by SSID, keeping the strongest; blank SSIDs dropped);
  - `saved: dict[ssid, uuid]`;
  - `busy: str` (the operation running, or "");
  - `last_result: (op, ok, message)`.
- **`WifiService`:** one worker thread and a queue of operations, one at a time. The latest `WifiState` is held under a lock; `snapshot()` returns it.
  - Operations: `refresh`, `rescan`, `join(ssid, password|None)`, `connect(uuid)`, `change_password(uuid, password)`, `forget(uuid)`.
  - Each operation runs nmcli with a timeout, maps the exit code and stderr to a plain-words result, and refreshes state afterwards.
  - Every modifying operation ends with `os.sync()` before its result is published.
  - The runner is injected (`run(argv, input=None, timeout) -> (code, out, err)`), so tests and `--fake-wifi` use `FakeNmcli`, a scripted in-memory network list that emulates the commands the service issues.
- **Passwords never in argv.**
  - The secret reaches nmcli through stdin or a `passwd-file` written mode 600 inside a mode-700 directory under `$XDG_RUNTIME_DIR`, removed in `finally`.
  - The builder picks the mechanism and **verifies on the Pi** that the secret is (a) accepted, (b) persisted across a reboot for join and change-password, and (c) absent from `ps -ef` while it runs.
  - If neither works for persisting, stop and report; do not fall back to argv.

### `osmose/qt/models/wifi.py`, the `Wifi` singleton

- **Properties** mirror `WifiState`: `available`, `reason`, `connectedSsid`, `signal`, `busy`, `resultText`, `resultOk`, and `networks`. `networks` is a list model, or a variant list of `{ssid, signal, secured, saved, current}`.
- **Slots** queue operations: `rescan`, `join`, `connect`, `changePassword`, `forget`, plus `setWatching(bool)`.
- **`poll(now)`** is in `Timers.pollers`. It publishes snapshot changes with exact notify signals, and while watching it queues `refresh` every 5 s.
- **Registered** in `qt/registry.py` like `Device`. The service is built in `build_shell` from a real or fake runner (the `--fake-wifi` flag in `qt/app.py`).

### Surface

- **`DeviceMenu.qml`:** a WI-FI row showing the connected SSID and signal bars, or the unavailable reason, plus a `WI-FI…` Action. Fit it within the 318 px.
- **The Wi-Fi view** is a takeover sibling inside InfoView's device area. It has a 40 px head ("WI-FI", the current status, CLOSE) and a scrolling network list.
  - A network row shows the SSID, signal bars, a lock for secured, and "saved".
  - Tapping a saved network opens a small chooser: CONNECT, CHANGE PASSWORD, and FORGET, which takes two taps like setting DELETE.
  - The password entry is an editor with the keyboard, SHOW, CANCEL and JOIN (or SAVE).
  - `resultText` shows after every operation. `busy` disables actions and shows "working…".
  - Leaving the tab closes the takeover, as `MatrixConfigBand` does.
- **Editor reuse:** generalise `SettingNameEditor.qml` into one text-entry editor with `secret`, `maxLength`, `okLabel` and `title`, used by the setting-name modal, rename and the password entry. That beats a second near-copy (builder's call on the name; the setting-name behaviour must not change).

### Keyboard

- **SHIFT** is one-shot: it capitalises the next letter. A double tap locks it, and tapping again unlocks.
- **A `123` key switches to a symbols page:**
  - row 1: `1234567890`;
  - row 2: `-/:;()$&@"`;
  - row 3: `.,?!'#%*+=`;
  - with SHIFT on that page, a third set: `[]{}<>^_|~` / `\` and `` ` ``.
  - `ABC` returns to letters.
- Row 4 keeps clear, space and ⌫ (Key's `repeatable`), with the page and SHIFT keys fitted in. Every key stays at least 28 px.
- **Signals stay `typed`, `deleted` and `cleared`**, so the browser search keeps working unchanged. Add `accepted()` and `cancelled()`, which hosts may connect to OK/DONE and cancel.
- Update the header comment that says SHIFT "would change nothing", and SettingNameEditor's "no digit row".

### USB keyboard

- **`osmose/qt/keyinput.py`:** an application event filter with an explicit lifetime, like `Shell.close_policies()`, plus a `KeyInput` singleton.
  - A QML Keyboard that is visible sets `KeyInput.active`.
  - While active, a `KeyPress` with printable text emits `typed`, Backspace emits `deleted`, Return/Enter emits `accepted`, and Escape emits `cancelled`. The event is consumed.
  - While inactive, keys pass through untouched.
  - The visible Keyboard relays those through its own signals with `Connections { target: KeyInput; enabled: root.visible }`.
  - Only one keyboard is visible at a time; the build asserts that rather than assuming it.
- **`qt/idle.py`:** add `QEvent.KeyPress` to `WAKING` and not to `GESTURE_START`, so a key wakes the panel and is not swallowed.

### Docs

- THEORY_OF_OPERATION gets a Wi-Fi section.
- UI_DESIGN covers the keyboard pages.
- TODO.md:
  - remove "no digit keys";
  - add whatever Pi verification is still open;
  - add "backup_pi.sh should save /etc/netplan".
- CLAUDE.md: a Status line, the new `render_ui.py` flags (`--wifi`, `--wifi-password`, `--keyboard-symbols`), and any trap found, with evidence in the matching TRAPS doc.

## Decisions after the builder check (2026-11-23)

### The owner's answers

- **A failed join is undone.** A wrong password, a timeout or "not found" deletes every profile the attempt created and re-activates the connection that was active before, if there was one. A typo never leaves a bad key saved or the panel offline. The result text says both what failed and what was restored.
- **A SAVED section.** Below the visible networks, a "saved, not in range" list shows every saved Wi-Fi profile whose SSID is not visible. Its actions are FORGET and CHANGE PASSWORD; CONNECT is offered too, and simply fails with "not found" if the network is absent.
- **The active network:** FORGET and CHANGE PASSWORD are allowed on it.
  - The confirm says, in words, "you are connected through this network — the panel, and ssh, will go offline".
  - CHANGE PASSWORD saves the new key, then re-activates immediately. If that fails it is treated like a failed join: the previous key is restored and re-activated.

### My calls, recorded so they can be checked

- **Duplicate profiles for one SSID:** CONNECT and CHANGE PASSWORD act on the active profile, or else the most recently used one. FORGET deletes every profile for that SSID. `saved` becomes `dict[ssid, list[uuid]]`.
- **Security:**
  - Supported: open networks, and PSK networks (WPA, WPA2, WPA3-SAE and mixed).
  - Treated as open: OWE ("enhanced open").
  - Listed with a lock and refused with "not supported on the panel — use ssh": 802.1X/enterprise and WEP.
  - The parser maps the SECURITY column to `open | psk | unsupported`.
- **Password length:** JOIN/SAVE stays disabled until the key is 8–63 characters, or exactly 64 hex digits. `maxLength` is 64.
- **Timeouts:**
  - A join or connect uses `nmcli --wait 30`; past that it is "timed out", and is undone as a failed join.
  - A rescan is bounded at 20 s.
  - CLOSE and leaving the tab do not cancel an operation in flight. It finishes in the background, and its result shows the next time the view opens.
  - The queue is one operation at a time; actions are disabled while `busy`.
- **USB keyboard:**
  - Escape on the browser search acts as its DONE.
  - Keys go only to a keyboard that is on screen; with none visible, keys pass through untouched.
  - Characters come from `event.text()`, so the Pi's X keymap decides the layout (noted in the docs).
  - If the Pi check shows the window does not receive keys, calling `requestActivate()` on the shell window is in scope.
- **`--fake-wifi`** is dev and test only and never appears in `session.sh` or `install.sh`.
- **Permission refused on the live Pi:** stop and report. Do not change `install.sh` or polkit without the owner.
- **Logging:** a new `wifi` log tag records operations and outcomes. SSIDs may appear; passwords never.

## Left to the builder

- The exact nmcli argument lists and the secret-passing mechanism, within the anti-goal above.
- The list-model shape.
- The editor's name.
- The precise key widths, within the 28 px floor.
- The 318 px fit of the DEVICE row.

## Verification

- **The suite** stays green with a rising count. New tests cover:
  - the parsers (escaping, duplicates, blank SSIDs);
  - `WifiService` operations against `FakeNmcli`, including: a wrong password gives "wrong password"; a timeout; `os.sync()` is called before a modifying result is published; and no secret appears in any argv the runner received;
  - the model's poll and notify behaviour;
  - the keyboard pages, SHIFT one-shot and lock, `accepted`/`cancelled`;
  - KeyInput mapping, active and inactive, and that a key wakes from idle;
  - the takeover opening and closing, and the press sweep reaching the new controls.
- **Renders on the Pi** (fonts): `render_ui.py --fake-wifi --wifi`, `--wifi-password`, `--keyboard-symbols`. Also `measure_panel.py`, which must not regress.
- **On the Pi (owner present or over ssh):**
  - Join a network, change a password, forget it, reboot, and confirm that persistence matches.
  - `ps -ef` during a join shows no password.
  - A USB keyboard types into the browser search.
