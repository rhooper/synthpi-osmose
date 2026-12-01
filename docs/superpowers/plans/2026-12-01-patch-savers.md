# Patch-and-playing screensavers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the spectrogram screensaver with three pieces — `horizon`, `reactor`, `constellation` — drawn from the loaded patch and the most recently played notes, live when hand-started.

**Architecture:** One new Python model (`NoteEcho`) turns `KeyboardState` into a single stream of strikes, live or replayed; `Matrix.points` gains two derived fields (`magnitude`, `touched`) and `Matrix` a row-family lookup so QML never decodes cell codes; `qt/idle.py` lets a hand-started saver survive playing. Three new QML pieces are `Component`s in `Screensaver.qml`'s `Loader`, each in its own file.

**Tech Stack:** Python 3.14, PySide6 / Qt 6.11 QML (Rectangle/Repeater/transforms only), pytest with `QT_QPA_PLATFORM=offscreen`.

**Spec:** `docs/superpowers/specs/2026-12-01-patch-savers-design.md`

## Global Constraints

- QML in the pieces uses `Rectangle`, `Repeater`, `Item`, `Text`-free drawing and transforms ONLY — no `Canvas`, `Shapes`, `ShaderEffect`, `QtQuick.Particles` (spec §3). No captions: a piece draws no text.
- Every `Timer`/animation gated on the piece's `active`.
- Animated gradient values are quantised (≤ 32 steps).
- Repeater counts fixed at construction; data reassigned, delegates never created per tick.
- ≤ ~1,500 Rectangles per piece (spec §8).
- Nothing bright parks: every lit element moves or fades.
- No instrument traffic from any saver.
- Notes are coloured with `Theme.voiceColour(octave, energy)`; structure with `Theme.categoryColour`.
- `SAVER_PIECES` (`osmose/qt/idle.py`) and `Screensaver.names` stay the same list.
- Never a bare `ruff --fix`; never `ruff format`. Suite and `ruff check osmose/ scripts/ tests/` green at every commit.
- Work in `.worktrees/patch-savers`, branch `patch-savers` off `main`; run tools with `../../.venv/bin/python3`.

## Review Focus

1. **Velocity arriving a poll late** — the play port's strike can land after the voice appears; `NoteEcho` must record the strike's energy once it is known, not the 127/pressure of the first sighting. Test in Task 1.
2. **Saver up with an empty history and an empty patch** (fresh boot, no instrument) — every piece renders, moves, and logs no QML warning. Test in Tasks 5–7.
3. **Preset change while a hand-started saver is live** — patch data swaps under a running piece; no warning, no stale delegates, notes keep coming. Test in Task 5 (covers the shared path).
4. **Touch during a live hand-started saver** still wakes it, and a USB key still wakes it; only notes are ignored. Test in Task 2.
5. **Replay never runs while the saver is down** — no strikes emitted, no timer work. Test in Task 1.

---

### Task 1: `NoteEcho` — the shared stream of strikes

**Files:**
- Create: `osmose/qt/models/note_echo.py`
- Modify: `osmose/qt/models/__init__.py`, `osmose/qt/registry.py` (field `note_echo: NoteEcho`, QML name `"NoteEcho"`), `osmose/qt/wiring.py` (`_on_keyboard` also calls `note_echo.set_voices(event.voices, event.at)`; the tick calls `note_echo.tick(now)`)
- Test: `tests/test_note_echo.py`

**Interfaces:**
- Produces:
  - `class NoteEcho(QObject)` with `CAPACITY = 48`, `GAP_CAP_S = 0.8`, `REST_S = 2.5`
  - `set_voices(voices: tuple, at: float) -> None` — records a strike per newly seen `(channel, note)`; for a voice already recorded within its first 0.5 s whose `velocity_known` turned True, updates that strike's energy (the late join).
  - `tick(now: float) -> None` — advances replay; does nothing unless `replaying`.
  - `history() -> list[dict]` — `{"key": int, "octave": int, "energy": float, "at": float}`, oldest first.
  - Qt `Property(bool) live` / `replaying` (settable, notify) and `Signal struck(int key, int octave, float energy, bool live)`.
  - `octave` = `Voices`' band of `voice.pitch` (reuse `Voices.PITCH_LO`, `OCTAVES`, same clamp); `energy` = `velocity/127` if `velocity_known` else `pressure`.
  - Not cleared on preset change (owner's choice).

- [ ] **Step 1: Write the failing tests** in `tests/test_note_echo.py`:
  - `test_a_new_voice_is_one_strike_and_a_held_one_is_not_another` — two `set_voices` calls with the same voice → `len(history()) == 1`.
  - `test_energy_is_velocity_when_known_else_pressure` — known 64 → `0.504` (approx), unknown with pressure 0.3 → `0.3`.
  - `test_a_strike_that_joins_late_corrects_the_energy` — first sighting unknown/pressure 0.1, next poll same voice `velocity_known=True, velocity=100` → energy `100/127`.
  - `test_history_keeps_the_last_48` — 60 distinct notes → 48, oldest is note #13.
  - `test_live_emits_each_strike_and_down_emits_nothing` — spy on `struck`: `live=False, replaying=False` → 0 emissions; `live=True` → one per new voice with `live=True`.
  - `test_replay_keeps_rhythm_caps_gaps_and_rests` — history at t=0, 0.2, 5.0; `replaying=True`; drive `tick` at 10 ms steps from t=100 → emissions at +0.0, +0.2, +1.0 (gap capped 0.8), next cycle starts at +1.0+2.5; every emission has `live=False`.
  - `test_a_preset_change_does_not_clear_the_echo` — after strikes, a `PatchDetail`-driven wiring call leaves `history()` unchanged (drive through `Surface` or call the wiring handler).
- [ ] **Step 2:** Run `QT_QPA_PLATFORM=offscreen ../../.venv/bin/python3 -m pytest tests/test_note_echo.py -q` → FAIL (module missing).
- [ ] **Step 3:** Implement `NoteEcho` and register/wire it as above. Replay keeps `(_cycle_start, _next_index)` and emits every strike whose scheduled offset ≤ `now - _cycle_start`; offsets are cumulative `min(gap, GAP_CAP_S)`.
- [ ] **Step 4:** Run the test file → PASS; run `tests/test_probe.py tests/test_models.py` → PASS.
- [ ] **Step 5:** Commit `NoteEcho: one stream of strikes, live or replayed, for the savers`.

### Task 2: A hand-started saver survives playing

**Files:**
- Modify: `osmose/qt/idle.py` (`pump`), `osmose/qt/models/device.py` (`saverLive` Property + `set_saver_live`), `osmose/qt/qml/Osmose/AppShell.qml` (bind `NoteEcho.live: Device.saverLive && Device.idleState === "saver"`, `NoteEcho.replaying: Device.idleState === "saver" && !Device.saverLive` — via a `Binding` element, since `NoteEcho` is a singleton)
- Test: `tests/test_idle.py` (or the file holding `_hand_started` tests — `grep -ln _hand_started tests/`)

**Interfaces:**
- Consumes: `NoteEcho.live`, `NoteEcho.replaying` (Task 1).
- Produces: `Device.saverLive: bool` — True exactly while `idleState == "saver"` and the saver was hand-started.

- [ ] **Step 1: Write the failing tests:**
  - `test_playing_does_not_wake_a_HAND_STARTED_saver` — `sleep_now()`, bump the activity source, `pump()` → `idleState == "saver"`, `saverLive is True`.
  - `test_playing_still_wakes_an_IDLE_started_saver` — reach saver by time, bump source, `pump()` → `"awake"`.
  - `test_a_touch_still_wakes_a_live_saver` and `test_a_usb_key_still_wakes_a_live_saver` — send the event through the filter → `"awake"`, `saverLive is False`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** In `pump`, when `count != self._last_count` and `self._hand_started and self._machine.state == SAVER`: sync `_last_count`, do NOT call `activity`, fall through to the ordinary `pump`. `_publish` sets `device.set_saver_live(self._hand_started and state == SAVER)`.
- [ ] **Step 4:** Run the idle tests and `tests/test_screensaver.py` → PASS.
- [ ] **Step 5:** Commit `Idle: a hand-started saver stays up while you play`.

### Task 3: What the pieces read off the patch

**Files:**
- Modify: `osmose/core/patch_points.py` (pure functions), `osmose/qt/models/matrix.py` (`points` dicts gain `magnitude`, `touched`; new `Property(list) sources` — one dict per source row in use: `{"row": int, "family": str}`)
- Test: `tests/test_patch_points.py`

**Interfaces:**
- Produces:
  - `patch_points.magnitude(point) -> float` — decimal: its 0..1 amount from `dec_hi`/`dec_lo`; constant n: `n/9`; square `0.7`; cube `0.85`; axis `1.0`; formula `0.8` (spec §5.3).
  - `patch_points.touched(point) -> bool` — `kind in ("axis", "formula", "formula_prime")`.
  - `patch_points.row_family(row: int) -> str` — one of `"oscfil"`, `"bank"`, `"audio"`, `"sub"`, `"direct"`, `"other"` (Noise, Multiply), keyed off `haken.MATRIX_ROWS` names.
  - `Matrix.points[i]["magnitude"]`, `["touched"]`; `Matrix.sources`.

- [ ] **Step 1: Write the failing tests:** `test_magnitude_is_the_points_own_number_or_a_size_by_kind` (one assertion per kind with the values above; a decimal 0.25 → 0.25), `test_touched_is_where_playing_enters` (axis/formula True; constant/decimal False), `test_every_source_row_has_a_family` (all 17 `MATRIX_ROWS` map to one of the six; Noise → `"other"`, `OscFil3` → `"oscfil"`).
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement; add the two keys in `Matrix.points` and the `sources` Property (same notifier).
- [ ] **Step 4:** Run `tests/test_patch_points.py tests/test_matrix*.py` → PASS.
- [ ] **Step 5:** Commit `Patch points: magnitude, touched, and source-row family for the savers`.

### Task 4: Remove the spectrogram

**Files:**
- Delete: `osmose/qt/qml/Osmose/SpectrogramSaver.qml`, `osmose/qt/models/spectrogram.py`, `tests/test_spectrogram_model.py`
- Modify: every file `grep -rn "pectrogram" osmose/ tests/ scripts/ docs/UI_DESIGN.md` names — `Screensaver.qml` (`names`, `count`, the `Loader` switch, `silent()` reduced to `return false` with its comment saying no piece is silent now, the `spectrogramPiece` Component), `idle.py` `SAVER_PIECES`, `registry.py`, `wiring.py`, `app.py`, `models/__init__.py`, `probe.py`, `DeviceMenu.qml`, tests that name it. **Read** `scripts/gen_spectrograms.py`, `scripts/gen_sparklines.py`, `FormulasView.qml` first; touch them only if they depend on the removed model.
- Modify: `docs/superpowers/specs/archive/2026-08-09-spectrogram-screensaver-design.md` — a top note: replaced 2026-12-01 by the three pieces of `2026-12-01-patch-savers-design.md`; retrieve with `git log --diff-filter=D`.

- [ ] **Step 1:** Remove and edit as above; `rm -rf osmose/qt/models/__pycache__/spectrogram*` (the namespace-package trap).
- [ ] **Step 2:** Run `QT_QPA_PLATFORM=offscreen ../../.venv/bin/python3 -m pytest tests/ -q` → all pass with 5 pieces; `ruff check` clean; `../../.venv/bin/python3 -c "import osmose.qt.models.spectrogram"` → ImportError.
- [ ] **Step 3:** Commit `Screensaver: remove the spectrogram, to be replaced by three patch pieces` (body says why and where the design lives).

### Task 5: `horizon`

**Files:**
- Create: `osmose/qt/qml/Osmose/HorizonSaver.qml` (root `objectName: "saverHorizon"`, `property bool active`)
- Modify: `Screensaver.qml` (Component + Loader index + `names` + `count`), `idle.py` `SAVER_PIECES` (append `"horizon"`), `probe.py` (objectNames used), `qmldir` if the module lists files
- Test: `tests/test_patch_savers.py`

**Interfaces:**
- Consumes: `NoteEcho.struck`, `NoteEcho.live`, `Voices`, `CurrentPreset.ribbon`, `Params.pageModel(Params.macroPage)`, `Matrix.points`, `Theme.voiceColour/categoryColour`.

- [ ] **Step 1: Write the failing tests** (shared helpers for Tasks 6–7 live in this file):
  - `test_each_patch_piece_is_on_screen_and_moving[horizon]` — `--saver` index for the piece, `active` true, grab, `run_for(0.35)`, grab again → images differ.
  - `test_each_patch_piece_renders_with_NO_patch_and_NO_history[horizon]` — empty `Matrix`/ribbon, empty `NoteEcho` → no QML warning captured, still moving.
  - `test_a_strike_raises_a_pillar` — emit `NoteEcho.struck(60, 4, 0.9, True)` → count of visible `horizonPillar` items rises by one.
  - `test_a_preset_change_under_a_live_piece_is_quiet` — swap ribbon/points while active → no warning, pillar count unchanged.
  - `test_the_piece_stays_under_budget[horizon]` — count `Rectangle`s under the piece root ≤ 1500.
  - `test_the_python_and_qml_piece_lists_are_THE_SAME_LIST` (existing) still passes.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Build per spec §6.1: sky bands + two-layer starfield; sun of 61 chord-width slices from `CurrentPreset.ribbon` (lit → section colour, edited → toward `voiceHot`, unlit → gap), slices scrolling, disc rising/setting ~60 s; six macro towers with windows + column-spire ridge, two parallax speeds, wrapping; perspective floor (horizontal `1/z` lines scrolling, vertical rotated Rectangles from the vanishing point) in the dominant section colour; 48-pillar pool (`objectName: "horizonPillar"`) placed at key x on the C0..C8 axis, height by energy, `voiceColour`, reflection, receding over ~8 s; live `Voices` beams leaning with pitch, flash ring on strike.
- [ ] **Step 4:** Run tests → PASS; render `../../.venv/bin/python3 scripts/render_ui.py --saver <horizon index>` and look.
- [ ] **Step 5:** Commit `Screensaver: horizon — the patch as a neon landscape, notes as light`.

### Task 6: `reactor`

**Files:** Create `ReactorSaver.qml` (`saverReactor`); modify `Screensaver.qml`, `idle.py` (append `"reactor"`), `probe.py`; test in `tests/test_patch_savers.py`.

- [ ] **Step 1:** Add `reactor` to the two parametrised tests and the budget test; add `test_a_strike_fires_a_spike_and_flashes_touched_bars` — after `struck`, a `reactorSpike` becomes visible and every wing bar whose point is `touched` has `flash > 0`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Build per spec §6.2: core ~380 px with outer ribbon-tick ring, six dotted macro gauges with head dots, chain-dot ring, heart pulsing with strikes in the last 2 s, 6 s radar sweep brightening what it passes; 48-spike pool (`reactorSpike`) at key angle over 330° (gap at bottom), radius by age over ~6 s, streak by energy; live beams heart→rim; left/right wings of `Matrix.points` bars (kind colour, length by `magnitude`, muted dim) scrolling up and wrapping, `touched` ones flashing in the note colour on a strike.
- [ ] **Step 4:** Run → PASS; render and look.
- [ ] **Step 5:** Commit `Screensaver: reactor — the patch as a turning console, notes as a polar roll`.

### Task 7: `constellation`

**Files:** Create `ConstellationSaver.qml` (`saverConstellation`); modify `Screensaver.qml`, `idle.py` (append `"constellation"`), `probe.py`; test in `tests/test_patch_savers.py`.

- [ ] **Step 1:** Add `constellation` to the parametrised tests and budget; add `test_a_strike_launches_packets_from_touched_links` — patch with 2 touched and 1 constant link → 2 `constellationPacket`s visible after `struck`; `test_an_all_constant_patch_launches_from_every_link` — 3 constant links → 3 packets.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Build per spec §6.3: source stars (`Matrix.sources`, family hues from the cool end of `Theme.voiceHue`) on an outer ellipse, destination stars (columns, section colour) on an inner counter-rotating one, fake 3D by scale/opacity, size by link count; dotted quadratic links per point (kind colour, density by `magnitude`, muted sparse, edited ringed `voiceHot`); chains as faint dotted arcs; 96-packet pool (`constellationPacket`) starting at touched links' midpoints (all links if none touched), one dimmer chain hop; 3–4 stacked-translucent nebula blobs drifting, hued from the two most-used sections; live `Voices` brighten touched links by pressure.
- [ ] **Step 4:** Run → PASS; render and look.
- [ ] **Step 5:** Commit `Screensaver: constellation — the patch as a star map, notes as light through its wiring`.

### Task 8: See it, measure it, write it down

**Files:**
- Modify: `scripts/render_ui.py` (`--echo 'C4,E4,G4,...'` seeds `NoteEcho` history and sets `replaying`, so a still shows the echo), `CLAUDE.md` (Status: "Six screensaver pieces" paragraph → eight, the three new ones, live-when-hand-started; the `--saver` lines), `docs/UI_DESIGN.md` (saver list), the spec §8 (Pi numbers).
- Test: `tests/test_render_ui.py` if one exists for flags; else none.

- [ ] **Step 1:** Add `--echo`; render each new piece with `--echo` on the Mac and look.
- [ ] **Step 2:** Merge to `main` (`git merge --ff-only patch-savers`), check the tag hook fired (`git tag --points-at HEAD`; if not, `version.py bump minor`), deploy (`PATH=<scratchpad>/sshshim:$PATH OSMOSE_HOST=10.80.1.62 scripts/deploy.sh`).
- [ ] **Step 3:** On the Pi: `vcgencmd get_throttled` → `0x0`; render each piece there with `QT_QPA_PLATFORM=offscreen` for fonts-free geometry; measure CPU ms/frame per piece (idle, replaying 48, live held chord) by the method in `docs/QUICK3D_FEASIBILITY.md`; record numbers in spec §8. Any piece missing 60 Hz: cut dot density, re-measure.
- [ ] **Step 4:** Update CLAUDE.md, UI_DESIGN.md; full suite; commit `Docs: three patch savers replace the spectrogram` with `Version: skip`.
