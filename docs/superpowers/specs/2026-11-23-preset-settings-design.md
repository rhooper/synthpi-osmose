# Saved settings — design (approved 2026-11-23)

## Context

At the next preset change, every edit made on the panel is lost. The Osmose only writes to a scratch slot. Its own SAVE/DUPLICATE has no delete, so every save there is permanent (`core/stash.py` header, TODO 3c). The owner wants to **keep their tweaks**: save the panel's current state under a name, several per preset, and get it back by loading the preset with that setting applied.

Decided with the owner:
- **Scope: everything the panel can write.** That is knobs, matrix cells, the 24 CONFIG ids and formula edits. Instrument-wide knobs are excluded (my call: restoring headphone level or the preserve flags with a sound would be a surprise).
- **Approach: snapshot, diff on apply.**
  - Saving stores the full current state of the knobs, cells and CONFIG ids, plus the edits to each formula touched since the load.
  - Applying recalls the preset, waits for its dump, then sends only what differs. Formulas go one at a time: read the block, then poke.
  - Rejected: an edit journal, which can't tell a value nudged back to factory from a real change. Also rejected: shipping in two phases.
- **Placement: browser + panel button.**
  - Each saved setting is its own cell in PRESETS, straight after its preset's cell. Tapping it recalls the preset and applies the setting.
  - A SAVE control next to `panelStar` opens name entry for the loaded preset.

Nothing is written to the instrument's flash; everything is stored in the panel's own database. A recall with no setting still undoes everything, as it does today.

## Design

### Storage: `osmose/store/`
- New table `preset_setting`, created by migration **0009**: `id`, `preset_id` (FK → `presets.id`, cascade delete), `name`, `state` (JSON text), `created_at`, `updated_at`. `(preset_id, lower(name))` is unique.
- Model `PresetSetting` in `presets.py`, next to `Preset`. Write it as `Mapped[Optional[...]]`, never `X | None` (trap). The migration needs server defaults, not autogenerate's `nullable=False` (trap).
- `PresetDatabase` gets `settings_for(bank, program)`, `save_setting(bank, program, name, state)` (an upsert by name, so saving under an existing name overwrites it), `rename_setting` and `delete_setting`. They use `set_favourite`'s direct-write path (`presets.py:1135`), not `record()`. Like favourites, this is user-owned data that a scan must never touch.
- `export_json`/`import_json` (`presets.py:1540/1549`) carry the settings. The device can never give them back, so they must survive a restore, as the note at `archive.py:98` says. Each setting is attached to the PLACED row, as the import rule already requires.
- `state` JSON shape, with integer keys stored as strings and coerced back on load (JSON-keys trap; mirror `dump_from_snapshot`):
  ```
  {"v":1, "knobs":{param_id:int}, "cells":{"13,28":[value,dec_hi,dec_lo]},
   "config":{"40":12}, "formulas":{"3":{"<poke_id>":value}}}
  ```

### What counts as per-preset: `osmose/params/osmose.yaml`
- New optional field `scope: instrument` on params that the preset load does not set. Candidates are `headphone_level`, line/output levels, `preserve_*` and any others found in the audit.
  - **The rule for the audit:** a param is per-preset if its value arrives in a preset's dump.
  - Check `transpose` (`idMiddleC`) against a dump; don't assume.
- The loader validates the field (enum `preset|instrument`, default `preset`). It already rejects duplicate keys.

### Capture: `osmose/core/engine.py`
- `Engine.capture_setting()` returns the state dict described above:
  - knobs from `_values`, keeping only `scope: preset` params whose value is known (stale or unknown readings are left out);
  - cells from `_ribbon`, read through `cell_now` so pending edits are included;
  - config from `_matrix_config`, limited to `config_fields.EDITABLE_CONFIG_IDS`;
  - formulas from a new `_formula_edits: dict[selector, dict[poke_id, value]]`. `write_formula` fills it after a successful send, and `recall()` clears it next to `_formula_wanted` (`engine.py:1207`).
- `Engine.save_setting(name)` captures, stores it via the store, publishes `LibraryChanged`, and sets the current setting name.

### Apply: new `osmose/core/setting_apply.py`
- A small state machine, ticked like the other engine jobs: `WAIT_DUMP → KNOBS → CELLS → CONFIG → FORMULAS(n: read → await echo → pokes) → DONE | ABORTED`.
- `Engine.recall_setting(bank, program, setting_id)` calls `recall()` and then arms the applier. The applier starts only after the answering dump has been admitted, meaning the RecallGate is open again. It never uses the gate as a timer of its own (outbound-hold trap).
- Each phase sends only the differences, through the existing door for that kind of write. No new send path:
  - knobs: `set_value` (`engine.py:1546`), compared with `_values`;
  - cells: `Stash.difference` plus `set_cell_value`. Factor out the loop body of `stash_apply` (`engine.py:1796`) and reuse it, including "the first refusal stops the run";
  - config: `write_config_field` (`engine.py:2241`), compared with `_matrix_config`;
  - formulas: `request_formula(selector)` (`engine.py:2014`); once `_formula` is `read` with that selector, compare it with the saved edits and `write_formula` each difference.
- **Aborts** on any refusal, a new recall, a scan, a disconnect, or a wall-clock backstop per wait (the `SYNC_PATIENCE_S` pattern). When it aborts it logs and publishes how far it got, and the panel says it was partly applied. It never retries in a loop.
- **Corrections from the builder check:**
  - **Start condition.** The applier starts when *this recall's* answering dump is admitted. It does not key on `open_gate()`, which also runs for a leftover dump (`engine.py:570-579`).
  - **CONFIG compare.** Compare against `dump.matrix`, or wait for the deferred `_build_patch` (`engine.py:1497/3104`). `_matrix_config` can still hold the seed's or the previous preset's values when the dump lands.
  - **Clearing `_formula_edits`.** Clear it on *every* `recall()`, not only inside the `_formula_written` branch (`engine.py:1205`). Clear it in `_publish_identity` too, because a preset change made on the front panel never goes through `recall()`.
  - **Macro compare.** `_values` holds `Reading` objects. Compare `.value` at 14-bit, and send the saved full 14-bit value through the fraction-first path (my call). A dump with no fraction reads as the 7-bit value shifted up, so it is not a real difference.
  - **Formula phase.** `request_formula` repaints the FORMULAS readout, which is shared. A user tap in that editor during the apply changes `_formula`, and the next `write_formula` refusal aborts the run. That is the intended behaviour: abort, don't fight the user.
  - **Unreferenced formulas.** A saved formula edit whose formula no cell references any more is still poked (my call: the setting restores what was saved).
- CONFIG writes are open (`CONFIG_WRITES_VERIFIED = True`), so the CONFIG phase is live.
- Every one of those writes already calls `note_user_send`, so the factory snapshot of the preset stays "as it loads". No change is needed there.
- The seed is NOT overlaid with the setting's knobs (my call). The knobs paint the factory values at the tap, then move as the applier sends. Overlaying would make the comparison against `_values` see no difference.

### Qt / QML
- `qt/models/library.py`: rows become presets plus their settings. New roles `isSetting`, `settingId`, `settingName`; a setting row inherits its parent's bank, program and tags for filtering. Search matches the preset name or the setting name. `favouritesOnly` keeps the settings of starred presets. A new signal `settingRecallRequested(int,int,int)` is wired to `engine.recall_setting` in `qt/wiring.py`, next to `recallRequested` at `:111`.
- `PresetBrowser.qml`: a setting cell is the same 76px GridView cell drawn quieter. It shows the setting name large with "↳ preset name" small beneath, and has no star. Long-press offers RENAME/DELETE through a `Modal` (the modal must disable what's behind it; trap).
- `PresetPanel.qml`: the column has **0px to spare** (`measure_panel.py`). SAVE therefore shares the star's 87×40 row, either split ★ | ＋ or a narrower star; measure on the Pi. The control is offered only while the slot is known, the same rule the star follows. Tapping it opens a name-entry modal using the existing `Keyboard.qml`. The name is prefilled with the current setting's name, so OK overwrites it, or with "setting N".
- `CurrentPreset` gains `setting`, the applied setting's name, cleared on recall. The panel shows it after the preset name. The applier's progress and abort note use the same route.
- `scripts/render_ui.py` gets `--settings` (browser with setting cells) and `--save-setting` (the name modal), following the `--search`/`--filter` pattern.

### Documentation, in the same commits as the code
- Create `docs/superpowers/specs/2026-11-23-preset-settings-design.md` from this design, first.
- `docs/THEORY_OF_OPERATION.md`: the store table and the apply sequence.
- The `core/stash.py` header says "a durable thing belongs to saving a preset". Update it to point at saved settings as the durable middle ground.
- `TODO.md`: if anything remains open, only that. `CLAUDE.md` Status: one paragraph. Any new trap goes in the matching TRAPS doc plus one index line.

## Build order
Work happens in worktree `.worktrees/preset-settings`, with one commit per step and TDD throughout. Clone the venv and re-run `pip install -e . --no-deps` in it so tests import the worktree's code.
1. Design doc committed.
2. yaml `scope` field, loader validation, and the audit of which params are instrument-wide.
3. Migration 0009, `PresetSetting`, store API, and the export/import round-trip.
4. `_formula_edits` tracking and `capture_setting`.
5. Factor the `stash_apply` cell loop into a shared helper (refactor only).
6. `setting_apply.py`, plus `recall_setting` and `save_setting`.
7. Library model rows, roles and signals, plus wiring.
8. QML: browser cells, long-press modal, SAVE control and name modal, current-setting display; `render_ui.py` flags.
9. Documentation updates.

## Verification
- `QT_QPA_PLATFORM=offscreen pytest tests/ -q`: the count rises from 3,216 passed with nothing newly skipped. `ruff check osmose/ scripts/ tests/` must be clean.
- New tests, next to the existing stash, store and engine tests:
  - migration 0009 on a database with existing rows;
  - save, list, rename and delete, plus the export → import → export round-trip with settings;
  - `capture_setting` excludes `scope: instrument` and stale values;
  - with a fake driver, the applier sends nothing before the dump, sends only differences, runs the formulas as read-then-poke, and aborts on a mid-apply recall;
  - the factory snapshot is unchanged after applying a setting.
- The press sweep (`test_press.py`) must reach the new SAVE control and the setting cells. Check the count of targets it actually reached, not just a green run.
- `render_ui.py --settings` and `--save-setting` on the **Pi** (fonts), plus `measure_panel.py` for the star/SAVE row.
- On the instrument: tweak a macro, FX, one matrix cell, one CONFIG id and one formula field, then save "test". Load another preset, then tap "test". Confirm by ear, and through `osmosectl wire tail -f`, that only the differences go out after the dump, and that the formula is read before it is poked. Then recall the plain preset and confirm the factory sound returns.
