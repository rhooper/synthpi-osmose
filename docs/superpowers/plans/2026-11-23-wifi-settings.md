# Wi-Fi Settings, Fuller Keyboard, USB Keyboard — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Join, reconnect, re-password and forget Wi-Fi networks from SYSTEM → DEVICE. The on-screen keyboard gets SHIFT and a digits/symbols page. A plugged-in USB keyboard types into whichever on-screen keyboard is showing.

**Architecture:**
- A Qt-free `osmose/core/wifi.py` holds:
  - the nmcli parsers;
  - `WifiService`, a single worker thread running one queued operation at a time through an injected runner;
  - `FakeNmcli` for tests and `--fake-wifi`.
- A `Wifi` Qt model publishes the service's snapshot on the app tick.
- QML adds a DEVICE row, a full-panel Wi-Fi takeover inside InfoView, a two-page keyboard, and a `KeyInput` event filter that turns USB keys into the visible keyboard's own signals.

**Tech Stack:** Python 3.14 (stdlib `subprocess`, `threading`, `os.sync`), PySide6/QML (Qt 6.11), pytest.

**Spec:** `docs/superpowers/specs/2026-11-23-wifi-settings-design.md`. Read it whole, including "Decisions after the builder check".

## Global Constraints

- **A password never appears in argv**, in a log record, in the app database or export, or in any published event or Qt property other than the editor's own text. `/proc/*/cmdline` is world-readable.
- **No Wi-Fi work on the GUI thread.** The model only reads snapshots in `poll(now)`.
- **Every modifying operation calls `os.sync()` before its result is published.**
- **Layering** (`tests/test_layering.py`):
  - `osmose/core/wifi.py` imports stdlib only and no Qt.
  - Qt code goes in `osmose/qt/`.
- **Exactly two QTimers exist.** New periodic work goes through `Timers.pollers` (`qt/app.py`).
- **Tap targets are at least 28 px** (`tests/test_press.py`).
- **A modal or takeover disables what is behind it.**
- **Size from `Theme` constants.**
- **Timeouts:**
  - join/connect: `nmcli --wait 30`;
  - rescan: 20 s;
  - the status refresh while watching: every 5 s.
- **Password validity:** 8–63 characters, or exactly 64 hex digits. `maxLength` is 64.
- **Security mapping:**
  - open/OWE → `open`;
  - WPA/WPA2/WPA3-SAE/mixed PSK → `psk`;
  - 802.1X/enterprise and WEP → `unsupported`, refused with "not supported on the panel — use ssh".
- **A failed join or change-password is undone.** Every profile the attempt created is deleted, and the previously active connection is re-activated. The result text names both the failure and what was restored.
- **FORGET deletes every profile for that SSID.** CONNECT and CHANGE PASSWORD act on the active profile, or else the most recently used.
- **On the active network,** FORGET and CHANGE PASSWORD confirm with exactly: "you are connected through this network — the panel, and ssh, will go offline".
- **Logging:** new log tag `wifi`; SSIDs may be logged.
- **`--fake-wifi`** is dev and test only and is never added to `session.sh` or `install.sh`.
- **The database is off limits.** Never run the app or any script against the default database (`~/.local/share/osmose/preset_database.db`). Set `OSMOSE_DB_URL` to a scratch sqlite path.
- **Commits:** subject in the repo's prose style, a body saying why, ending with `Co-Authored-By: Claude <your model> <noreply@anthropic.com>`. Stage by path. CLAUDE.md is its own commit.
- **Linting:** `ruff check osmose/ scripts/ tests/` exits 0. Never `ruff format`, never a bare `--fix`.

## Review Focus

1. **An SSID containing `:` or `\`, a space, or non-ASCII text.** It is parsed, shown and acted on intact. A test is in Task 1.
2. **The same SSID on 2.4 and 5 GHz.** One row, carrying the stronger signal. A test is in Task 1.
3. **A join while nothing was previously active** (the 2026-11-23 situation). On failure the profiles are deleted and nothing is re-activated, and the text says so. A test is in Task 2.
4. **A second tap while an operation runs.** Actions are disabled while `busy`, and the service refuses a queued operation of the same kind rather than running two. A test is in Task 2.
5. **A USB key while no keyboard is on screen.** The key passes through untouched and wakes an idle panel. A test is in Task 5.

---

### Task 1: nmcli parsing and the state types

**Files:**
- Create: `osmose/core/wifi.py` (the parsing and types part)
- Test: `tests/test_wifi_parse.py`

**Interfaces:**
- Produces:
  - `Security = Literal["open", "psk", "unsupported"]`
  - `security_of(column: str) -> Security`
  - `split_terse(line: str) -> list[str]` — nmcli `-t` fields, honouring `\:` and `\\` escapes
  - `@dataclass(frozen=True) class Network: ssid: str; signal: int; security: Security; current: bool`
  - `@dataclass(frozen=True) class Profile: uuid: str; ssid: str; timestamp: int; active: bool`
  - `parse_wifi_list(out: str) -> tuple[Network, ...]` — parses `nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list`. It drops blank SSIDs, dedups by SSID keeping the max signal (with `current` true if any entry was in use), and sorts by signal descending, then SSID.
  - `parse_profiles(out: str) -> tuple[Profile, ...]` — parses `nmcli -t -f NAME,UUID,TYPE,TIMESTAMP,ACTIVE connection show`, keeping `802-11-wireless` rows. The SSID comes from a second call (see Task 2); this parser fills `ssid=""`.
  - `valid_psk(key: str) -> bool` — 8–63 characters, or exactly 64 hex digits.
  - `@dataclass(frozen=True) class WifiState:`
    - `available: bool`
    - `reason: str`
    - `connected_ssid: str`
    - `signal: int`
    - `networks: tuple[Network, ...]`
    - `saved: dict[str, tuple[str, ...]]` (SSID → uuids, the most recently used first)
    - `busy: str`
    - `result_ok: bool`
    - `result_text: str`
  - `WifiState.out_of_range() -> tuple[str, ...]` — saved SSIDs not among `networks`, sorted.

- [ ] **Step 1: Write the failing tests.**
  - `test_split_terse_honours_escaped_colons_and_backslashes`: `split_terse(r"*:My\:Net\\x:70:WPA2")` gives `["*", "My:Net\\x", "70", "WPA2"]`.
  - `test_security_mapping`:
    - `""` and `"OWE"` give `"open"`.
    - `"WPA2"`, `"WPA1 WPA2"`, `"WPA3"` and `"WPA2 WPA3"` give `"psk"`.
    - `"WPA2 802.1X"`, `"802.1X"` and `"WEP"` give `"unsupported"`.
  - `test_duplicate_ssid_keeps_the_strongest_and_current`: two rows for `"Home"` at 40 and 82 (the second in use) give one `Network("Home", 82, "psk", True)`.
  - `test_blank_ssids_are_dropped_and_order_is_signal_then_name`.
  - `test_non_ascii_and_spaced_ssids_survive`: `"Café Wi‑Fi"` and `"Rainbow Unicorns"`.
  - `test_parse_profiles_keeps_only_wifi`.
  - `test_valid_psk`:
    - `"1234567"` is False.
    - `"12345678"` is True.
    - 63 × `"a"` is True.
    - 64 × `"a"` is True (hex).
    - 64 × `"g"` is False.
    - 65 × `"a"` is False.
  - `test_out_of_range`: saved `{"Home", "Maker"}` with only Home visible gives `("Maker",)`.
- [ ] **Step 2: Run** `QT_QPA_PLATFORM=offscreen pytest tests/test_wifi_parse.py -q`. Expected: FAIL (ImportError).
- [ ] **Step 3: Implement** in `osmose/core/wifi.py`. Write a module header stating the anti-goals: no secret in argv or logs, no Qt.
- [ ] **Step 4: Run** the test file, then `pytest tests/test_layering.py -q`. Expected: PASS.
- [ ] **Step 5: Commit**, message `Wi-Fi: nmcli's terse output, parsed, and the state the panel shows`.

### Task 2: `WifiService`, `FakeNmcli`, and every operation

**Files:**
- Modify: `osmose/core/wifi.py`
- Test: `tests/test_wifi_service.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `Runner = Callable[[list[str], str | None, float], tuple[int, str, str]]`, called as `run(argv, stdin_text, timeout)`.
  - `subprocess_runner(argv, stdin_text, timeout) -> tuple[int, str, str]`:
    - It runs `subprocess.run(argv, input=stdin_text, capture_output=True, text=True, timeout=timeout)`.
    - A `TimeoutExpired` gives `(124, "", "timed out")`.
    - A `FileNotFoundError` raises `WifiUnavailable("nmcli is not installed on this machine")`.
  - `class FakeNmcli` — a scripted runner:
    - It holds visible networks, profiles and the active uuid.
    - `FakeNmcli.passwords: dict[ssid, str]` is the correct key per network.
    - It emulates exactly the argv the service issues.
    - It records every argv it received in `FakeNmcli.calls`, and every stdin in `FakeNmcli.inputs`.
  - `class WifiService(runner: Runner, sync: Callable[[], None] = os.sync, clock=time.monotonic)`, with:
    - `start()` and `stop()` for the worker thread;
    - `snapshot() -> WifiState`, under a lock;
    - `submit(op: str, **kw) -> bool` — False if the same op is already queued or running;
    - `ops`: `"refresh"`, `"rescan"`, `"join"(ssid, key|None)`, `"connect"(ssid)`, `"change_password"(ssid, key)`, `"forget"(ssid)`;
    - `run_pending()`, which runs the queue synchronously, for tests.
- **Operation contract.** These are the behaviours. Pin the exact argv in the code; the fake emulates the same argv.
  - **refresh:**
    - wifi list without rescan;
    - `connection show`;
    - for each Wi-Fi profile, `nmcli -t -g 802-11-wireless.ssid connection show uuid <u>`;
    - plus the active SSID and signal.
  - **rescan:** `--rescan yes`, bounded at 20 s, then refresh.
  - **join(ssid, key):**
    1. Refuse an `unsupported` network with the fixed text.
    2. Refuse an invalid key.
    3. Remember the active uuid and the pre-existing uuids for the SSID.
    4. Run `nmcli --ask --wait 30 device wifi connect <ssid>`, with the key on stdin (`key + "\n"`) and no `--ask` and no stdin for an open network.
    5. **On success:** delete the pre-existing uuids for that SSID, so the new profile is the one; `sync()`; then "connected to <ssid>".
    6. **On failure:**
       - delete the uuids for that SSID that weren't there before;
       - if a previous uuid exists, run `nmcli --wait 30 connection up uuid <prev>`;
       - `sync()`;
       - the text is one of "wrong password" (stderr mentions secrets/802-1x/psk), "timed out" (exit 124 or the stderr says so) or "not found", followed by "; reconnected to <prev ssid>" or "; no network was active before".
  - **change_password(ssid, key):** the join procedure with `ssid`'s profiles as pre-existing. Success replaces them. Failure leaves them untouched and re-activates the previous connection. This avoids `connection modify … psk <key>` in argv.
  - **connect(ssid):** `nmcli --wait 30 connection up uuid <the most recently used>`, then refresh. It does not `sync()`, since nothing is written.
  - **forget(ssid):** `nmcli connection delete uuid <u>` for every uuid, then `sync()`, then refresh.
  - **Unavailable:** if nmcli is missing, `snapshot()` is `available=False` with the reason, and every op is a no-op.
  - Every op sets `busy` while it runs and clears it after, and logs on the `wifi` tag (`osmose.log.logger("wifi")`) without the key.

- [ ] **Step 1: Write the failing tests**, all against `FakeNmcli` via `run_pending()`.
  - `test_refresh_reports_connected_network_and_saved_profiles`
  - `test_join_success_syncs_before_publishing`: a `sync` spy records the call order. Assert `sync` happened before `snapshot().result_text == "connected to Maker"`.
  - `test_no_key_ever_appears_in_argv`: a join and a change_password with key `"s3cr3t-Key!"`. Assert the key is in no element of any `calls` entry, and that it equals `inputs[...]` stripped.
  - `test_wrong_password_is_undone_and_previous_reconnected`: assert the profiles for the SSID equal those before, the active network is the previous one, and the text starts with "wrong password" and contains "reconnected to Home".
  - `test_failed_join_with_nothing_active_says_so` (Review Focus 3): the text ends "no network was active before"; no `connection up` was issued.
  - `test_timeout_is_undone_and_named`: the fake returns 124. The text starts with "timed out".
  - `test_change_password_success_replaces_old_profiles`
  - `test_change_password_failure_keeps_old_profiles`
  - `test_forget_deletes_every_profile_for_the_ssid`: two uuids for one SSID; both are deleted; `sync` is called.
  - `test_connect_uses_the_most_recently_used_profile`
  - `test_unsupported_and_invalid_key_are_refused_without_running_nmcli`
  - `test_submit_refuses_a_duplicate_while_one_is_pending` (Review Focus 4)
  - `test_missing_nmcli_is_unavailable_with_reason`
  - `test_worker_thread_runs_and_stops`: real thread; `submit("refresh")`; poll `snapshot()` until it is non-busy, within 2 s; `stop()` joins.
- [ ] **Step 2: Run** `pytest tests/test_wifi_service.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the file, then `pytest tests/test_wifi_parse.py tests/test_layering.py -q`. Expected: PASS.
- [ ] **Step 5: Commit**, message `Wi-Fi: one operation at a time, off the GUI thread, undone when it fails`.

### Task 3: the `Wifi` model, its registration, and `--fake-wifi`

**Files:**
- Create: `osmose/qt/models/wifi.py`
- Modify:
  - `osmose/qt/models/__init__.py`
  - `osmose/qt/registry.py` (import, `Singletons` field, `as_dict`, `REGISTERED`, `build()`)
  - `osmose/qt/app.py` (argparse `--fake-wifi`, `build_shell(..., fake_wifi=False)`, service start and stop with the shell, `Timers.pollers`)
- Test: `tests/test_wifi_model.py`; `tests/test_models.py` stays green

**Interfaces:**
- Consumes: `WifiService`, `FakeNmcli`, `subprocess_runner`, `WifiState`.
- Produces:
  - **Properties** (each group with one notify):
    - `available`, `reason`;
    - `connectedSsid`, `signal`;
    - `networks` (a variant list of `{ssid, signal, security, current, saved}`);
    - `outOfRange` (a list of SSIDs);
    - `busy`;
    - `resultText`, `resultOk`.
  - **Slots:** `setWatching(bool)`, `rescan()`, `join(ssid, key)`, `connect(ssid)`, `changePassword(ssid, key)`, `forget(ssid)`, `validKey(key) -> bool`.
  - **`poll(now)`:** while watching, it submits `refresh` every 5 s and immediately on the first watch. It always publishes snapshot changes, so a result landing after CLOSE shows on the next open.
  - **`build_shell` with `fake_wifi=True`** uses `FakeNmcli` seeded with:
    - visible networks:
      - Rainbow Unicorns 82 psk, saved and current;
      - MakerSpace-5G 61 psk;
      - Café Wi‑Fi 40 open;
      - Corp 55 unsupported;
    - one saved, out-of-range network: Unicorn Poop.
    - `tests/surface.py` builds with the fake, so the suite never touches nmcli.
- [ ] **Step 1: Write the failing tests.**
  - `test_watching_refreshes_every_5s_and_not_otherwise` (drives `poll` with fake times).
  - `test_snapshot_changes_emit_exactly_their_notify`.
  - `test_slots_queue_operations_and_results_publish`.
  - `test_unavailable_reason_reaches_the_property`.
  - `test_registered_singleton_exists`.
- [ ] **Step 2: Run** `pytest tests/test_wifi_model.py tests/test_models.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** The service starts in `build_shell` and stops on the shell's close path.
- [ ] **Step 4: Run** the files plus `tests/test_layering.py`, then the full suite once. Expected: PASS.
- [ ] **Step 5: Commit**, message `Wi-Fi: the Wifi model on the tick, and --fake-wifi for the bench and the suite`.

### Task 4: a two-page keyboard with SHIFT, and one text editor

**Files:**
- Modify: `osmose/qt/qml/Osmose/Keyboard.qml`, `osmose/qt/qml/Osmose/Key.qml` (only if needed)
- Rename and generalise: `osmose/qt/qml/Osmose/SettingNameEditor.qml` → `TextEntryEditor.qml`
  - New properties: `title`, `okLabel`, `secret` (bool), `maxLength`, `acceptable` (bool, set by the host).
  - With `secret`, a SHOW toggle (objectName `textEntryShow`) appears and the text is masked as `•`.
  - Keep the existing objectNames working for the setting-name tests, or update the tests in the same commit.
- Modify: `osmose/qt/qml/Osmose/qmldir` and the setting-name hosts in `AppShell.qml`.
- Test: `tests/test_keyboard.py` (new); `tests/test_preset_panel.py` and `tests/test_preset_browser.py` stay green.

**Interfaces:**
- Produces:
  - **Keyboard properties:** `page` (`"letters"` | `"symbols"`), `shift` (`"off"` | `"once"` | `"lock"`).
  - **Keyboard signals:** `typed(string)`, `deleted()`, `cleared()`, plus the new `accepted()` and `cancelled()`.
  - Key objectNames `kbShift`, `kbPage` (labelled `123` or `ABC`), `kbAccept` (labelled DONE, OK or JOIN by the host via a `acceptLabel` property; hidden when empty).
- **Layout:**
  - Letters rows are `qwertyuiop` / `asdfghjkl` / `zxcvbnm`.
  - Symbols rows are `1234567890` / `-/:;()$&@"` / `.,?!'#%*+=`.
  - With SHIFT on the symbols page: `[]{}<>^_|~` / `` \` `` plus the rest of row 2 unchanged.
  - Row 4: `kbShift`, `kbPage`, clear, space, ⌫, and `kbAccept` when a label is set.
  - All keys are at least 28 px at the keyboard widths in use: the browser's `keyboardWidth`, the 900-wide modal, and the Wi-Fi view.
- **Behaviour:**
  - `once` uppercases the next letter, then returns to `off`.
  - Tapping SHIFT twice within 400 ms sets `lock`.
  - Tapping in `lock` returns to `off`.
  - SHIFT has no effect on letters while on the symbols page, beyond the third set.
- [ ] **Step 1: Write the failing tests.** Drive real taps through `tests/surface.py`, on the browser keyboard.
  - `test_shift_once_capitalises_one_letter`
  - `test_shift_double_tap_locks`
  - `test_symbols_page_types_digits_and_symbols`
  - `test_shifted_symbols_third_set`
  - `test_every_key_is_at_least_28px_on_each_host`
  - `test_secret_entry_masks_and_show_reveals`
  - `test_setting_name_can_now_contain_digits`
- [ ] **Step 2: Run** `QT_QPA_PLATFORM=offscreen pytest tests/test_keyboard.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - Update Keyboard.qml's header, which says SHIFT "would change nothing", and the editor's "no digit row" note.
  - Remove the TODO.md item "no digit keys".
- [ ] **Step 4: Run** the new file plus `tests/test_preset_panel.py tests/test_preset_browser.py tests/test_press.py tests/test_modals.py`, then the full suite. Expected: PASS.
- [ ] **Step 5: Commit**, message `The keyboard gains SHIFT and a symbols page; one text editor serves names and passwords`.

### Task 5: USB keyboard input, and keys wake the panel

**Files:**
- Create: `osmose/qt/keyinput.py` (the `KeyInput` QObject singleton plus an application event filter)
- Modify:
  - `osmose/qt/registry.py`
  - `osmose/qt/app.py` (install, and remove in `Shell.close_policies()`)
  - `osmose/qt/qml/Osmose/Keyboard.qml` (a `Connections { target: KeyInput; enabled: root.visible }`, and `KeyInput.active` tracks whether any keyboard is visible)
  - `osmose/qt/qml/Osmose/PresetBrowser.qml` (accepted and cancelled both act as DONE)
  - `osmose/qt/idle.py` (`QEvent.KeyPress` in `WAKING`, not in `GESTURE_START`)
- Test: `tests/test_keyinput.py`

**Interfaces:**
- Produces:
  - **`KeyInput`:** property `active` (bool); signals `typed(str)`, `deleted()`, `accepted()`, `cancelled()`.
  - **The filter, while `active`, consumes:**
    - printable `event.text()` (non-empty, `isprintable()`), emitted as `typed`;
    - `Key_Backspace` as `deleted`;
    - `Key_Return` and `Key_Enter` as `accepted`;
    - `Key_Escape` as `cancelled`.
  - **While inactive,** it consumes nothing.
  - **Exactly one visible Keyboard** is asserted in a test, not assumed.
- [ ] **Step 1: Write the failing tests**, sending key events with `QTest.keyClick` to the window.
  - `test_typing_reaches_the_browser_search` ("Ab1!" arrives).
  - `test_backspace_deletes`.
  - `test_return_accepts_and_escape_closes_the_search`.
  - `test_keys_pass_through_when_no_keyboard_is_visible` (Review Focus 5, first half).
  - `test_a_key_wakes_an_idle_panel_and_is_not_swallowed` (Review Focus 5, second half).
  - `test_only_one_keyboard_is_ever_visible`.
- [ ] **Step 2: Run** `pytest tests/test_keyinput.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** Follow the lifetime trap in CLAUDE.md, "an application-wide event filter is a global cost that outlives its owner".
- [ ] **Step 4: Run** the file plus `tests/test_idle.py` (or wherever idle's wake tests live: `grep -ln WAKING tests/`), then the full suite. Expected: PASS.
- [ ] **Step 5: Commit**, message `A plugged-in keyboard types where the on-screen one is showing, and wakes the panel`.

### Task 6: the DEVICE row and the Wi-Fi view

**Files:**
- Modify: `osmose/qt/qml/Osmose/DeviceMenu.qml` (a WI-FI row: `wifiStatus` text and a `wifiOpen` Action labelled `WI-FI…`)
- Create: `osmose/qt/qml/Osmose/WifiView.qml` (the takeover). Add it to the qmldir.
- Modify: `osmose/qt/qml/Osmose/InfoView.qml` (host the takeover over the device area; `Wifi.setWatching` while the DEVICE tab or the view is visible)
- Modify: `scripts/render_ui.py`
  - `--wifi`: device tab with the view open under `--fake-wifi`.
  - `--wifi-password`: the password entry for MakerSpace-5G.
  - `--keyboard-symbols`: the browser keyboard on the symbols page.
- Test: `tests/test_wifi_view.py`; `tests/test_press.py` and `tests/test_modals.py` stay green

**Interfaces:**
- Consumes: the Task 3 `Wifi` API; the Task 4 `TextEntryEditor` and Keyboard; the Task 5 behaviour comes along for free.
- Produces these objectNames:
  - `wifiView`, `wifiClose`, `wifiRescan`, `wifiRow` (the visible-network delegate), `wifiSavedRow` (out-of-range);
  - `wifiChooser` with `wifiConnect`, `wifiChangePassword`, `wifiForget`;
  - `wifiPasswordEntry` (a `TextEntryEditor`, `secret: true`, `acceptable: Wifi.validKey(text)`);
  - `wifiResult`, `wifiBusy`.
- **Layout and behaviour:**
  - **Fit:** the DEVICE row fits the tab's 318 px; check with a geometry test that nothing is clipped.
  - **The head** (40 px): "WI-FI", the connected SSID and signal or the `reason`, RESCAN and CLOSE.
  - **A row:** SSID, signal bars, a lock for `psk`, "saved", and "not supported" for `unsupported` (inert, shows the fixed text on tap).
  - **Tapping an unsaved row:**
    - `psk` opens the password entry with okLabel JOIN;
    - `open` joins immediately.
  - **Tapping a saved row** (visible or in the SAVED section) opens `wifiChooser`: CONNECT, CHANGE PASSWORD, FORGET.
    - FORGET needs a second tap.
    - On the active network, both FORGET and CHANGE PASSWORD first show the exact warning from Global Constraints.
  - **While busy,** actions are disabled and `wifiBusy` reads "working…".
  - **`wifiResult`** shows `resultText` (OK colour or fault colour).
  - **Leaving the DEVICE tab** closes the takeover (the `MatrixConfigBand` `onVisibleChanged` pattern).
  - **`available` false:** the row shows `reason` and `wifiOpen` is disabled, like `saverCaption`.
- [ ] **Step 1: Write the failing tests**, against the fake.
  - `test_device_row_shows_connected_network`
  - `test_wifi_view_lists_visible_strongest_first_and_saved_section`
  - `test_joining_a_psk_network_asks_for_a_key_and_join_enables_only_when_valid`
  - `test_open_network_joins_without_a_key`
  - `test_wrong_password_result_is_shown_in_words`
  - `test_forget_needs_two_taps_and_warns_on_the_active_network`
  - `test_unsupported_network_says_so_and_does_nothing`
  - `test_leaving_the_tab_closes_the_view`
  - `test_actions_disabled_while_busy`
  - `test_press_sweep_reaches_the_wifi_controls` (assert the reached count includes the new objectNames)
- [ ] **Step 2: Run** `pytest tests/test_wifi_view.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement**, then render `--wifi`, `--wifi-password` and `--keyboard-symbols` on the Mac with `OSMOSE_DB_URL` set to a scratch path, and look at the PNGs.
- [ ] **Step 4: Run** the file, then the full suite and `ruff`. Expected: PASS, exit 0.
- [ ] **Step 5: Commit**, message `SYSTEM → DEVICE gains Wi-Fi: join, reconnect, re-password and forget, from the panel`.

### Task 7: the record

**Files:**
- Modify:
  - `docs/THEORY_OF_OPERATION.md` (a Wi-Fi section: service, ops, undo, sync, no secret in argv)
  - `docs/UI_DESIGN.md` (keyboard pages, the Wi-Fi view)
  - `TODO.md` (open only):
    - Pi verification of `nmcli --ask` reading the key from stdin and persisting it across a reboot for join and change-password;
    - the polkit permission live;
    - `ps -ef` shows no key;
    - a USB key reaches the window with no WM (add `requestActivate()` if not);
    - Pi renders and `measure_panel.py`;
    - `backup_pi.sh` should save `/etc/netplan`.
  - `CLAUDE.md` (its own commit): a Status paragraph; the `render_ui.py` flags `--wifi`, `--wifi-password`, `--keyboard-symbols`, `--fake-wifi` under Commands; the `wifi` log tag in the tags sentence; any trap that cost real time, with its evidence in the matching `docs/TRAPS_*.md`.
- [ ] **Step 1: Write the updates** from what the code does (read `osmose/core/wifi.py`, not this plan).
- [ ] **Step 2: Run** the full suite (the trap-index and header-wording gates included). Expected: PASS.
- [ ] **Step 3: Commit** the docs, then CLAUDE.md separately.

## Owner check on the Pi (after merge and deploy)

1. On DEVICE → WI-FI…, join MakerSpace (or a phone hotspot) with a deliberately wrong password. You should see "wrong password; reconnected to <home>".
2. Join it with the right password.
3. Run `ps -ef | grep nmcli` during a join from ssh: no key.
4. Reboot, and confirm the network persisted.
5. Change the home password with a wrong one: home stays, and "wrong password" is shown.
6. FORGET the hotspot.
7. Plug in a USB keyboard and type into the browser search.
