# Saved Settings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Save the panel's current state — knobs, matrix cells, CONFIG ids, formula edits — under a name, several per preset, and recall a preset with one applied.

**Architecture:** One new table holds each saved setting as JSON, keyed to its preset. Saving captures the engine's held state. Recalling a setting recalls the preset. Once *that* recall's configuration dump is admitted, a tick-driven applier sends only the differences, through the engine's existing write doors, and formulas go read-then-poke one at a time. The browser lists settings as cells after their preset; a SAVE control beside the star names one.

**Tech Stack:** Python 3.14, SQLAlchemy + Alembic (SQLite), PySide6 / QML, pytest.

**Spec:** `docs/superpowers/specs/2026-11-23-preset-settings-design.md`

## Global Constraints

- Never transmit while a preset change is underway. The applier sends only through `set_value`, `set_cell_value`, `write_config_field`, `request_formula` and `write_formula`. It adds no send path of its own.
- The applier starts on **this recall's configuration dump**, meaning `haken.Stream.MAT_POKE in dump.streams_seen` and a name matching the setting's preset. It never starts on `open_gate()`.
- Mapped columns are written `Mapped[Optional[X]]`, never `X | None`. The migration gives server defaults and is idempotent, like `0002_favourite.py`'s `_settled()`.
- JSON keys are strings: cells are stored as `"row,col"` and ids as `"40"`. Coerce them back on load.
- Instrument-wide params (`scope: instrument`) are never captured or applied.
- Settings are owner data. They go out in `export_json` and come back in `import_json`. A scan or a `record()` never touches them.
- `ruff check osmose/ scripts/ tests/` is clean. Never run `ruff format`, and never a bare `--fix`.
- Every commit ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Each commit holds one logical change, staged by path.
- Before Task 1, prepare the worktree: clone the main `.venv` into the worktree (`virtualenv-clone ../../.venv .venv`, or `python -m venv .venv && pip install -r requirements.txt -e '.[dev]'`) and run `pip install -e . --no-deps` there. Test imports must resolve to the worktree, which `python -c 'import osmose; print(osmose.__file__)'` confirms.

## Review Focus

1. **A recall is made mid-apply** (the user taps another preset). The applier aborts and sends nothing more → test in Task 5.
2. **A setting saved while a formula edit was still unconfirmed**, then recalled. The formula is read before it is poked, never poked blind → test in Task 5.
3. **A setting whose preset row has gone** (a re-scan replaces the row, or an import onto a fresh database). `settings_for` returns nothing and nothing crashes. On import, a setting for an unknown slot is skipped and logged → test in Task 2.
4. **Two settings with the same name, differing only in case.** Saving the second overwrites the first and does not raise an IntegrityError → test in Task 2.
5. **Saving when the slot is unknown** (a preset changed on the instrument's own front panel, so there is no address). SAVE is not offered and `Engine.save_setting` refuses → test in Task 3.

---

### Task 1: `scope` on the parameter map

**Files:**
- Modify: `osmose/params/loader.py` (the `Param` dataclass at :277 and `_build_param` at :440)
- Modify: `osmose/params/osmose.yaml`
- Test: `tests/test_loader.py`

**Interfaces:**
- Produces: `Param.scope: str` (`"preset"` | `"instrument"`, default `"preset"`) and `loader.VALID_SCOPES = frozenset({"preset", "instrument"})`.

- [ ] **Step 1: Write the failing tests.** `test_scope_defaults_to_preset` checks that a param with no `scope` key loads with `.scope == "preset"`. `test_an_unknown_scope_is_refused` checks that `scope: global` raises `ParamMapError` with a message naming the param id. `test_the_instrument_wide_params_are_marked` loads the real map and asserts `{"headphone_level", "preserve_bend", "preserve_pedals"} <= {p.id for p in params if p.scope == "instrument"}`.
- [ ] **Step 2: Run them.** `QT_QPA_PLATFORM=offscreen pytest tests/test_loader.py -q -k scope`. Expected: FAIL.
- [ ] **Step 3: Implement.** Read `entry.get("scope", "preset")` and refuse anything outside `VALID_SCOPES`.
- [ ] **Step 4: Audit the yaml.** Add `scope: instrument` to every param whose value does NOT arrive in a preset's config dump. Settle each candidate (`headphone_level`, the line/output levels, every `preserve_*`, `transpose`) by checking whether its CC or stream-20 id appears in `tests/fixtures/config-dump-*.json`. Record the rule in one comment above the first use. Put any param you couldn't settle in the commit message.
- [ ] **Step 5: Run** `pytest tests/test_loader.py -q`. Expected: PASS.
- [ ] **Step 6: Commit.** `git add osmose/params/loader.py osmose/params/osmose.yaml tests/test_loader.py`, message `Params carry a scope: what a preset load sets, and what it never does`.

### Task 2: The `preset_setting` table and its store API

**Files:**
- Create: `osmose/store/migrations/versions/0009_preset_settings.py`
- Modify: `osmose/store/presets.py` (`PresetSetting` beside `Preset` :373; the methods beside `set_favourite` :1135; `export_json`/`import_json` :1540/:1549)
- Test: create `tests/test_preset_settings_store.py`; extend `tests/test_migrations.py`

**Interfaces:**
- Produces:
  - `SettingRow` (frozen dataclass): `id: int`, `bank: int`, `program: int`, `name: str`, `state: dict`, `updated_at: str`
  - `PresetDatabase.settings_for(bank: int, program: int) -> list[SettingRow]`, ordered by `lower(name)`
  - `PresetDatabase.all_settings() -> list[SettingRow]`, used by the browser
  - `PresetDatabase.setting(setting_id: int) -> SettingRow | None`
  - `PresetDatabase.save_setting(bank: int, program: int, name: str, state: dict) -> SettingRow | None`, which returns None when there is no placed row for the slot
  - `PresetDatabase.rename_setting(setting_id: int, name: str) -> bool`, False on a name clash
  - `PresetDatabase.delete_setting(setting_id: int) -> bool`
- Table `preset_settings`: `id` PK, `preset_id` FK→`presets.id` `ON DELETE CASCADE`, `name String(48)`, `state JSON`, `created_at String(32)`, `updated_at String(32)` (ISO-8601 UTC, like `snapshot_at`). Plus a unique index `uq_setting_name` on `(preset_id, lower(name))`, created with raw SQL as 0006 does.

- [ ] **Step 1: Write the failing tests.**
  - `test_migration_0009_adds_the_table_to_a_populated_database`: upgrade a database at 0008 that holds rows, and assert the table exists and the rows are intact.
  - `test_save_then_list`
  - `test_saving_an_existing_name_in_another_case_overwrites` (Review Focus 4): `len(settings_for) == 1`, and the state is the second one.
  - `test_save_on_an_unplaced_slot_returns_None`
  - `test_rename_refuses_a_clash`
  - `test_delete`
  - `test_a_record_never_touches_settings`: a SCAN `record()` of the same slot leaves `settings_for` unchanged.
  - `test_export_import_export_round_trips_settings`: the export has a top-level `"settings"` list of `{bank, program, name, state}`, and a second export after an import into a fresh database is identical.
  - `test_import_skips_a_setting_for_an_unknown_slot` (Review Focus 3).
- [ ] **Step 2: Run** `pytest tests/test_preset_settings_store.py tests/test_migrations.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the migration, the model and the methods. The writes use `set_favourite`'s direct-session style. `import_json` reads `data.get("settings", [])` *after* the presets loop, so the placed rows exist first.
- [ ] **Step 4: Run** the same command, then the whole suite: `QT_QPA_PLATFORM=offscreen pytest tests/ -q`. Expected: PASS. Also run `python3 scripts/gen_preset_archive.py export --check` if `../osmose-data` exists, to confirm the archive is unaffected.
- [ ] **Step 5: Commit** with the message `A table for saved settings, owned like the star: exported, never scanned over`.

### Task 3: Capturing a setting

**Files:**
- Modify: `osmose/core/engine.py` (`__init__` near :256; `recall` :1144; `_publish_identity`; `write_formula` :2148; new methods placed after `stash_apply` :1796)
- Create: `osmose/core/setting_state.py`, holding the state shape and its JSON coding so the store and engine stay free of it
- Test: create `tests/test_setting_capture.py`, using `tests/test_engine.py`'s `Panel` and `config_messages`, and `test_formula_editor.py`'s `read_the_block`

**Interfaces:**
- Produces:
  - `setting_state.SettingState` (frozen dataclass), with fields:
    - `knobs: dict[str, int]`, full-resolution values (14-bit for `bits: 14` params)
    - `cells: dict[tuple[int, int], Cell]`
    - `config: dict[int, int]`
    - `formulas: dict[int, dict[int, int]]`
  - `SettingState.to_json() -> dict` (`{"v": 1, ...}`, with string keys) and `SettingState.from_json(d) -> SettingState`, which refuses `v != 1` with `ValueError`
  - `Engine.capture_setting() -> SettingState`
  - `Engine.save_setting(name: str) -> SettingRow | None`. It refuses (returns None and logs) when the loaded slot is unknown or the name is blank after stripping. On success it publishes `LibraryChanged` and sets `self._setting_name = name`.
  - `Engine._formula_edits: dict[int, dict[int, int]]`
- How capture builds each part:
  - knobs come from `_values` where `param.scope == "preset"` and the reading is not stale. The value is converted to the param's declared bits (the `Reading` carries its own bits).
  - cells come from `cell_now(r, c)` over `_ribbon` plus every pending address.
  - config is `_matrix_config` restricted to `config_fields.EDITABLE_CONFIG_IDS`.
  - formulas are a deep copy of `_formula_edits`.

- [ ] **Step 1: Write the failing tests.**
  - `test_round_trip_json`: tuple and integer keys survive `to_json`/`from_json`.
  - `test_capture_excludes_instrument_scope`: after `set_value("headphone_level", 10)`, the id is absent from `knobs`.
  - `test_capture_includes_a_14_bit_macro_at_14_bits`
  - `test_capture_includes_a_pending_cell_edit`
  - `test_a_written_formula_is_captured`: `read_the_block`, then `write_formula(sel, 38, 2)`, then `formulas == {sel: {38: 2}}`.
  - `test_formula_edits_clear_on_every_recall`: this includes a recall with `_formula_written` False.
  - `test_formula_edits_clear_on_a_front_panel_preset_change`: deliver a config dump naming a different preset with no `recall()`.
  - `test_save_refuses_with_no_known_slot` (Review Focus 5).
  - `test_save_stores_and_publishes_LibraryChanged`
- [ ] **Step 2: Run** `pytest tests/test_setting_capture.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** `write_formula` records `_formula_edits[selector][poke_id] = value` only after a successful send. `_formula_edits` is cleared at the top of `recall()` (unconditionally) and wherever `_publish_identity` drops the held block.
- [ ] **Step 4: Run** the test file, then `pytest tests/test_formula_editor.py tests/test_engine.py -q`. Expected: PASS.
- [ ] **Step 5: Commit** with the message `The engine can say what it holds as a setting, and save it`.

### Task 4: One helper for "write these cells, stop at the first refusal"

**Files:**
- Modify: `osmose/core/engine.py:1796-1838`
- Test: `tests/test_engine.py` (existing stash tests must stay green; no new behaviour)

**Interfaces:**
- Produces: `Engine._write_cells(wanted: dict[tuple[int, int], Cell]) -> bool`. It is the sorted `set_cell_value` loop lifted from `stash_apply` and returns False at the first refusal. `stash_apply` calls it.

- [ ] **Step 1: Refactor only.** Move the loop and the comment that sits with it.
- [ ] **Step 2: Run** `QT_QPA_PLATFORM=offscreen pytest tests/ -q -k "stash or cell"`. Expected: PASS, with the same count as before.
- [ ] **Step 3: Commit** with the message `stash_apply's cell loop becomes a helper a second caller can use`.

### Task 5: The applier

**Files:**
- Create: `osmose/core/setting_apply.py`
- Modify: `osmose/core/engine.py` (`_apply_dump` :1299, start hook; `tick`, driving it; `recall`, abort; `_note_formula`, so the applier can see the read)
- Modify: `osmose/core/events.py`
- Modify: `osmose/core/timing.py`
- Test: create `tests/test_setting_apply.py`

**Interfaces:**
- Consumes: `SettingState`; `Engine._write_cells`; `PresetDatabase.setting`.
- Produces:
  - `events.SettingApply(state: str, name: str, note: str = "")`, where `state` is one of `"waiting" | "applying" | "done" | "aborted"`.
  - `timing.SETTING_STEP_PATIENCE_S = SYNC_PATIENCE_S`: the backstop per wait, covering the dump and each formula read.
  - `Engine.recall_setting(setting_id: int) -> bool`, which looks up the setting row, calls `recall(bank, program)` and arms the applier.
  - `setting_apply.Applier(state: SettingState, name: str, preset_name: str, armed_at: float)`, with:
    - `.phase`, one of `WAIT_DUMP | KNOBS | CELLS | CONFIG | FORMULAS | DONE | ABORTED`
    - `.step(engine, now) -> None`
    - `.on_dump(dump) -> None`
    - `.abort(note) -> None`
- Rules the tests pin:
  - **Start.** `on_dump` leaves WAIT_DUMP only for a dump with `Stream.MAT_POKE in dump.streams_seen` whose name matches `preset_name` (case-insensitive, stripped). The engine calls `on_dump` from `_apply_dump` after `_note_formula`. The first `step` then runs through `scheduler.defer` queued *after* `"patch-build"`, so `_matrix_config` is the new preset's.
  - **KNOBS.** For each saved knob whose live `_values[id].value` (converted to the param's bits) differs, call `set_value`.
  - **CELLS.** `Stash.difference`-style compare against `_ribbon`, then `_write_cells`. On False, abort.
  - **CONFIG.** For each id where `_matrix_config.get(id) != saved`, call `write_config_field`. On False, abort.
  - **FORMULAS.** One selector at a time: `request_formula(sel)`, wait for `_formula.state == "read" and _formula.selector == sel`, then `write_formula` each poke id whose held value differs. A False aborts. A wait past `SETTING_STEP_PATIENCE_S` aborts.
  - **Abort triggers:** a `recall()` while armed, a scan starting, a disconnect, or any refusal. When aborted, it publishes `SettingApply("aborted", name, note)` saying which phase it reached, and sends nothing further.
  - `_setting_name` is set to `name` on `done`. It is cleared on every `recall()` other than the one `recall_setting` makes itself.

- [ ] **Step 1: Write the failing tests.** Each test arranges: `known(store, 30, 7, "alpha")`, save a setting by hand with `store.save_setting(30, 7, "darker", SettingState(...).to_json())`, then `panel.engine.recall_setting(id)` and clear `wire.sent`.
  - `test_nothing_is_sent_before_the_recalls_config_dump`: deliver `announcement_messages("alpha")`, tick, and assert no CC/stream traffic besides the recall's own.
  - `test_a_leftover_dump_does_not_start_it`: a config dump naming a different preset leaves it in WAIT_DUMP.
  - `test_only_the_differences_go_out`: the saved knobs equal the dump's except one, so exactly one control message is sent.
  - `test_a_cell_difference_is_written`
  - `test_a_config_difference_is_written`
  - `test_formulas_are_read_before_they_are_poked` (Review Focus 2): the first stream-19-related message after the knobs is the `ccFormSel` read, and no `FORM_POKE` precedes the delivered `formula_burst`.
  - `test_a_formula_read_that_never_answers_aborts`: advance past `SETTING_STEP_PATIENCE_S`.
  - `test_a_recall_mid_apply_aborts_and_sends_no_more` (Review Focus 1).
  - `test_the_factory_snapshot_is_unchanged_after_an_apply`: `store.snapshot_for(30, 7)` before equals after.
  - `test_done_sets_the_setting_name_and_a_plain_recall_clears_it`
- [ ] **Step 2: Run** `pytest tests/test_setting_apply.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `Applier` and the engine hooks to the rules above.
- [ ] **Step 4: Run** the file, then the whole suite. Expected: PASS.
- [ ] **Step 5: Commit** with the message `Recalling a setting: the preset, then only what differs, after its own dump`.

### Task 6: Settings in the browser model and the wiring

**Files:**
- Modify: `osmose/qt/models/library.py` (roles :70-86; `data` :123; the filter code; signals near :102)
- Modify: `osmose/qt/models/current_preset.py`
- Modify: `osmose/qt/wiring.py` (beside :111)
- Test: `tests/test_library.py`, `tests/test_current_preset.py`, `tests/test_wiring.py`

**Interfaces:**
- Consumes: `PresetDatabase.all_settings/save_setting/rename_setting/delete_setting`, `Engine.recall_setting/save_setting`, `events.SettingApply`.
- Produces:
  - Library roles `isSetting` (bool), `settingId` (int, -1 for a preset row), `settingName` (str).
  - Library signals:
    - `settingRecallRequested(int)` → `engine.recall_setting`
    - `settingRenameRequested(int, str)` → store
    - `settingDeleteRequested(int)` → store
  - `Library.setSettings(rows: list[SettingRow])`, called by wiring on `LibraryChanged` with `store.all_settings()`.
  - `CurrentPreset` property `setting: str` (notify `settingChanged`) and `applyNote: str`, fed from `SettingApply`, plus the slot `saveSetting(name: str)` → `engine.save_setting`.
- Row rules:
  - A setting row comes straight after its preset's row and only when that row is shown.
  - A search matches the setting name or its preset's name.
  - `favouritesOnly` keeps the settings of starred presets.
  - Tags and category filters apply through the parent.
  - `rowCount` and `currentIndex` stay consistent; the loaded *preset* row stays the current one.

- [ ] **Step 1: Write the failing tests** with `FakeRow` and a minimal setting row.
  - `test_settings_follow_their_preset`
  - `test_a_hidden_preset_hides_its_settings`
  - `test_search_matches_a_setting_name_and_keeps_its_preset`
  - `test_favourites_only_keeps_starred_presets_settings`
  - `test_tapping_a_setting_emits_its_id`
  - `test_current_preset_shows_the_applied_setting_and_the_abort_note`
  - a wiring test: `LibraryChanged` after `save_setting` reaches `Library.setSettings`.
- [ ] **Step 2: Run** `QT_QPA_PLATFORM=offscreen pytest tests/test_library.py tests/test_current_preset.py tests/test_wiring.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** Send `dataChanged` with an exact role list (see the trap: a role left off is never re-read).
- [ ] **Step 4: Run** the same files, then the whole suite. Expected: PASS.
- [ ] **Step 5: Commit** with the message `The browser's model carries settings after their presets; wiring connects them`.

### Task 7: The surface — setting cells, SAVE, the name modal

**Files:**
- Modify: `osmose/qt/qml/Osmose/PresetBrowser.qml` (delegate :300 onward)
- Modify: `osmose/qt/qml/Osmose/PresetPanel.qml` (`panelStar` :336)
- Modify: `osmose/qt/qml/Osmose/Keyboard.qml` (reuse only; change it only if it cannot be given an initial text)
- Modify: `scripts/render_ui.py`
- Modify: `tests/surface.py` (seed one setting so the sweeps see a setting cell; see the empty-library trap)
- Test: `tests/test_preset_browser.py`, `tests/test_preset_panel.py`; the press sweep must count the new targets

**Interfaces:**
- Consumes: the Task 6 roles, signals, `CurrentPreset.setting`/`applyNote`/`saveSetting`.
- Produces:
  - objectNames `settingCell`, `panelSave`, `saveSettingModal`, `settingActionsModal`.
  - `render_ui.py --settings` (the browser with one preset's two settings) and `--save-setting` (the modal open, prefilled).
- Visual rules from the spec:
  - A setting cell is the 76px GridView cell with no star, the setting name in the cell's name face, and "↳ <preset name>" in the faint ink beneath.
  - Tapping a cell emits `settingRecallRequested`. A long-press opens `settingActionsModal` (RENAME, DELETE), which disables what is behind it.
  - `panelSave` shares the star's 87×40 row: split it ★ | ＋, two 41px hits with a 5px gap. `measure_panel.py` must still report ≤ 190.
  - `panelSave` is offered under the same condition as the star (slot known).
  - The SAVE modal prefills `CurrentPreset.setting` or `"setting N"`, where N is the next free number for that preset. OK calls `saveSetting`.
  - The preset name line shows ` · <setting>` while one is applied, and `applyNote` in the faint ink while non-empty.

- [ ] **Step 1: Write the failing tests.**
  - `test_a_setting_cell_is_drawn_after_its_preset`
  - `test_tapping_a_setting_cell_recalls_it`
  - `test_long_press_opens_rename_and_delete`
  - `test_save_is_offered_only_with_a_known_slot`
  - `test_save_modal_prefills_and_saves`
  - `test_the_panel_names_the_applied_setting`
- [ ] **Step 2: Run** `QT_QPA_PLATFORM=offscreen pytest tests/test_preset_browser.py tests/test_preset_panel.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the QML, the `render_ui.py` flags and the `tests/surface.py` seed.
- [ ] **Step 4: Verify.**
  - Run the whole suite, `QT_QPA_PLATFORM=offscreen pytest tests/ -q`. Expected: PASS, with the press sweep's reached-target count up by the new controls.
  - Run `ruff check osmose/ scripts/ tests/` and read its exit code (0).
  - Run `python3 scripts/render_ui.py --settings` and `--save-setting`, and look at the PNGs.
  - Run `python3 scripts/measure_panel.py`, which must report ≤ 190.
- [ ] **Step 5: Commit** with the message `Saved settings on the surface: cells in the browser, SAVE beside the star`.

### Task 8: The record

**Files:**
- Modify: `docs/THEORY_OF_OPERATION.md` (a section on the table and the apply sequence)
- Modify: `osmose/core/stash.py` (header lines 15-22: point at saved settings as the durable form)
- Modify: `CLAUDE.md` (one Status paragraph, plus the new `render_ui.py` flags under Commands)
- Modify: `TODO.md` (only what is left open, e.g. "on-instrument verification of saved settings")
- Modify: `docs/TRAPS_*.md` plus a CLAUDE.md index line, only if a new trap was found

- [ ] **Step 1: Write the updates.** `grep -rn "stash" docs/ CLAUDE.md` for any claim the new feature makes false.
- [ ] **Step 2: Run** `QT_QPA_PLATFORM=offscreen pytest tests/ -q`. Expected: PASS (doc gates such as `test_no_header_wording_is_in_the_tree` included).
- [ ] **Step 3: Commit** the docs (with CLAUDE.md as its own commit), with the messages `Docs: saved settings — how they are stored and applied` and `CLAUDE.md: saved settings`.

## On-instrument check (after merge, owner present)

1. Deploy (`scripts/deploy.sh`).
2. Tweak a macro, one FX knob, one matrix cell, one CONFIG id and one formula field, then save "test".
3. Load another preset, then tap "test".
4. Using `osmosectl wire tail 60 -f`, confirm three things: nothing goes out before the configuration dump, only the differences go out after it, and the formula's `ccFormSel` read precedes its poke.
5. Confirm the sound by ear.
6. Recall the plain preset and confirm the factory sound returns.
