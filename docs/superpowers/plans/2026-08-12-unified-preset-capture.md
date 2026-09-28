# Unified Preset Capture Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend `scripts/capture_raw.py`'s `capture_slot()` to chase every formula a preset's cells reference within the SAME recall, accumulating one continuous raw MIDI capture — replacing the need for a separate `scan_formulas.py` pass entirely.

**Architecture:** One new field on `Observation` (a caller-side override for the store's "keep the fuller capture" heuristic), then `capture_raw.py` grows: a way to ask an arbitrary formula selector (`Link.ask_formula`), two small helpers ported from `scan_formulas.py` (`formulas_used`/`missing_formulas`), and `capture_slot()`'s own body growing a chase loop after its existing ordinary-ask logic. No schema change — `Preset.raw`/`RawCapture` stay exactly as they are; `decode()` already demultiplexes multiple formula blocks in one message stream correctly.

**Tech Stack:** Python 3.14, no new dependencies. Real Osmose hardware for the final integration step — everything before that is testable with no instrument attached.

## Global Constraints

- No schema changes to `osmose/store/presets.py`'s `Preset` table — this design deliberately reuses the existing `raw`/`raw_meta` columns.
- `osmose/store/` may reach only the logger (`osmose.log`) — the layering rule `tests/test_layering.py` enforces. `Observation`'s new field and `_store_raw`'s new parameter must not need anything from `osmose.core`/`osmose.wire`.
- `scripts/capture_raw.py` is a script, not part of the `osmose` package, so it may freely import from both `osmose.core` and `osmose.store` — the layering rule does not constrain it.
- `ruff check osmose/ scripts/ tests/` must stay clean after every task.
- `capture_raw.py`'s `report`/`plan`/`redecode`/`dump` subcommands and its CLI scaffolding, lock/preflight/refuse-if-busy checks, and `Link`'s existing methods (`recall`, `ask`, `pump`, `listen`, `wait_until_finished`, `collect`) are UNCHANGED by this plan — only `capture_slot()` grows, plus the two small additions described in Task 2.
- `NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY` — this project's own hard rule (`capture_slot()`'s own docstring already states it: "the Osmose 'goes insane and requires a reboot'"). The formula-chase loop must only begin after the SAME settle/quiet discipline the existing ordinary ask already uses.

---

### Task 1: `Observation.raw_authoritative` — a caller-side override for the store's raw-capture comparison

**Files:**
- Modify: `osmose/store/presets.py:556-664` (the `Observation` dataclass — add one field), `:869` (the `_store_raw` call site), `:983-1003` (`_store_raw` itself)
- Test: `tests/test_raw_capture.py` (existing file — extend it)

**Interfaces:**
- Produces: `Observation.raw_authoritative: bool = False` (new field, defaults to False so every existing caller is unaffected) and `PresetDatabase._store_raw(row, capture, *, force: bool = False) -> bool` (new keyword-only parameter, also defaulting to False).

**Why this task exists**: `RawCapture.says_more_than()` has a rule — fewer bursts wins — built to reject the historical bank-34 double-burst fault. But it cannot distinguish "one formula chased" from "twenty chased" (both look like the same `streams_seen` set), so for the new combined capture this plan builds, the heuristic would sometimes prefer a LESS complete capture over a MORE complete one. The caller (capture_slot(), built in Task 3) will already know — via its own pre-capture completeness check — that a new capture is needed and is an improvement, so it needs a way to tell `record()` to skip the heuristic and write unconditionally.

- [ ] **Step 1: Write the failing test**

First, read `osmose/store/presets.py:556-664` (the `Observation` dataclass) and `:983-1003` (`_store_raw`) so your test fixture uses the class's real field names — `source`, `name`, `slot`, `snapshot`, `raw`, `formulas` are the ones this test needs; do not guess additional ones.

```python
# append to tests/test_raw_capture.py

def test_raw_authoritative_bypasses_says_more_than(tmp_path):
    """A caller that already knows a new capture is an improvement can say
    so directly, rather than losing to the fewer-bursts heuristic — the
    exact situation the unified capture tool's formula chase produces:
    more formulas chased means more bursts, which the generic comparison
    would otherwise read as WORSE."""
    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'raw_auth.db'}")

    # A big single-burst-looking capture stored first — plausible values,
    # not tied to any one formula count.
    first = RawCapture(data=b"\x01" * 500, messages=500,
                       streams=(0, 1, 5, 6, 12, 14, 15, 19, 20), bursts=1)
    db.record(Observation(Source.SCAN, "raw auth test", (30, 40),
                          snapshot={"preset_name": "raw auth test"}, raw=first))

    # A capture with MORE bursts (more formulas chased) but otherwise the
    # same streams set — says_more_than() alone would reject this as
    # "more bursts, same streams" (its own "fewer bursts wins" rule).
    fuller = RawCapture(data=b"\x02" * 900, messages=900,
                        streams=(0, 1, 5, 6, 12, 14, 15, 19, 20), bursts=5)

    without_override = db.record(Observation(
        Source.SCAN, "raw auth test", (30, 40),
        snapshot={"preset_name": "raw auth test"}, raw=fuller))
    assert not without_override.captured, (
        "control: without the override, says_more_than() should still "
        "reject a more-bursts-same-streams capture, confirming the test "
        "fixture actually exercises the heuristic this task bypasses")

    with_override = db.record(Observation(
        Source.SCAN, "raw auth test", (30, 40),
        snapshot={"preset_name": "raw auth test"}, raw=fuller,
        raw_authoritative=True))
    assert with_override.captured, (
        "raw_authoritative=True must store the fuller capture even though "
        "says_more_than() alone would have rejected it")

    stored = db.raw_for(30, 40)
    assert stored == b"\x02" * 900


def test_raw_authoritative_default_is_false_and_unused_by_existing_callers(tmp_path):
    """Every existing call site constructs Observation without naming this
    field — confirm the default keeps their behaviour identical (a capture
    that says_more_than() would reject is still rejected)."""
    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'raw_auth_default.db'}")
    big = RawCapture(data=b"\x01" * 500, messages=500,
                     streams=(0, 1, 5, 6, 12, 14, 15, 19, 20), bursts=1)
    db.record(Observation(Source.SCAN, "default test", (30, 41),
                          snapshot={"preset_name": "default test"}, raw=big))

    smaller = RawCapture(data=b"\x02" * 100, messages=100,
                         streams=(0, 1, 5, 6, 12, 14, 15, 20), bursts=1)
    result = db.record(Observation(Source.SCAN, "default test", (30, 41),
                                   snapshot={"preset_name": "default test"},
                                   raw=smaller))
    assert not result.captured
    assert db.raw_for(30, 41) == b"\x01" * 500
```

- [ ] **Step 2: Run test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_raw_capture.py -k raw_authoritative -v`
Expected: FAIL — `TypeError: Observation.__init__() got an unexpected keyword argument 'raw_authoritative'`

- [ ] **Step 3: Write the minimal implementation**

In `osmose/store/presets.py`, add one field to the `Observation` dataclass (find its existing field list around line 556-664 and add this alongside `formulas: dict[int, dict] | None = None`, which is its last field):

```python
    # A caller-side override for `_store_raw`'s `says_more_than()` comparison.
    # THE COMPARISON CANNOT SEE "HOW MANY FORMULAS", ONLY "HOW MANY BURSTS" —
    # a capture with more formula reads chained onto it has more bursts by
    # construction, which `says_more_than`'s "fewer bursts wins" rule (built
    # to reject the historical bank-34 double-burst fault) would read as
    # WORSE rather than better. A caller that already ran its own
    # completeness check before capturing — the unified capture tool's own
    # chase loop — sets this to skip the heuristic and write unconditionally.
    # Defaults to False so every existing caller keeps today's behaviour.
    raw_authoritative: bool = False
```

Change the `_store_raw` call site (around line 869) from:
```python
            captured = self._store_raw(row, obs.raw)
```
to:
```python
            captured = self._store_raw(row, obs.raw, force=obs.raw_authoritative)
```

Change `_store_raw`'s own signature and body (around line 983-1003) from:
```python
    def _store_raw(row: Preset, capture: RawCapture | None) -> bool:
        """Keep the bytes a preset answered with. Reports whether it wrote.
        ...
        """
        if capture is None or not capture.data or capture.messages <= 0:
            return False
        if not capture.says_more_than(row.raw_meta):
            return False
        row.raw = pack_raw(capture.data)
        row.raw_meta = capture.meta(_now())
        return True
```
to:
```python
    def _store_raw(row: Preset, capture: RawCapture | None, *,
                   force: bool = False) -> bool:
        """Keep the bytes a preset answered with. Reports whether it wrote.
        ...

        `force` skips the `says_more_than()` comparison entirely — for a
        caller (the unified capture tool) that already decided, before ever
        touching the instrument, that this capture is needed. See
        `Observation.raw_authoritative`'s own comment for why the generic
        heuristic cannot be trusted for that caller's capture shape.
        """
        if capture is None or not capture.data or capture.messages <= 0:
            return False
        if not force and not capture.says_more_than(row.raw_meta):
            return False
        row.raw = pack_raw(capture.data)
        row.raw_meta = capture.meta(_now())
        return True
```

Leave every other line of the surrounding docstring (the "THE COMPARISON NEVER TOUCHES `row.raw`" paragraph) exactly as it is — it is still accurate.

- [ ] **Step 4: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_raw_capture.py -v`
Expected: PASS, including both new tests and every pre-existing test in the file (this touches a shared code path — a regression here would show up as a pre-existing test failing, not just the new ones).

- [ ] **Step 5: Commit**

```bash
git add osmose/store/presets.py tests/test_raw_capture.py
git commit -m "Add Observation.raw_authoritative to bypass says_more_than() for a caller that already knows better"
```

---

### Task 2: Formula selection helpers and `Link.ask_formula` — the building blocks

**Files:**
- Modify: `scripts/capture_raw.py`
- Test: `tests/test_gen_preset_archive.py`... **no** — create `tests/test_capture_raw.py` (new file; `capture_raw.py` has no dedicated test file today, matching the plan's own earlier finding that this script's CLI-facing logic has zero existing coverage)

**Interfaces:**
- Consumes: `osmose.core.patch_points.points`, `osmose.core.patch_points.value_kind` (both already used elsewhere in this codebase; `capture_raw.py` does not currently import them — this task adds that import), `PresetDatabase.formulas_for(bank, program) -> dict | None` (already exists, unchanged).
- Produces: `formulas_used(cells: dict[tuple[int, int], object]) -> list[int]`, `missing_formulas(db: PresetDatabase, bank: int, program: int, selectors: list[int]) -> list[int]`, and `Link.ask_formula(self, selector: int) -> None` — all three needed by Task 3.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_capture_raw.py
################################################################################
# test_capture_raw.py — the formula-selection helpers, no hardware needed.
#
# capture_raw.py's Link class needs a real MIDI port to construct, so this
# file tests only the pure functions: formulas_used() and missing_formulas().
# The formula-chase capture logic itself (Task 3) needs real hardware and is
# NOT unit-tested here — see that task's own step for how it's verified.
################################################################################

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "claude"))

from capture_raw import formulas_used, missing_formulas  # noqa: E402
from osmose.store.presets import Observation, PresetDatabase, Source  # noqa: E402
from osmose.wire.dump import Cell  # noqa: E402


def test_formulas_used_finds_every_distinct_formula_selector():
    cells = {
        (0, 0): Cell(value=1),    # formula A
        (0, 1): Cell(value=5),    # formula E
        (1, 0): Cell(value=1),    # formula A again — must not duplicate
        (1, 1): Cell(value=50),   # a constant, not a formula
        (2, 0): Cell(value=0),    # no connection
    }
    assert formulas_used(cells) == [1, 5]


def test_formulas_used_empty_cells_means_no_formulas():
    assert formulas_used({}) == []


def test_missing_formulas_skips_what_the_database_already_holds(tmp_path):
    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'missing.db'}")
    db.record(Observation(
        Source.FORMULA_READ, "formula test", (30, 50),
        snapshot={"preset_name": "formula test"},
        formulas={1: {"macros": {"X": 0, "Y": 0, "Z": 0}, "config": {}}}))

    assert missing_formulas(db, 30, 50, [1, 5, 12]) == [5, 12]


def test_missing_formulas_with_nothing_stored_wants_everything(tmp_path):
    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'missing_empty.db'}")
    assert missing_formulas(db, 30, 51, [1, 5, 12]) == [1, 5, 12]
```

Before writing this, confirm `Observation`'s exact constructor accepts `formulas={1: {...}}` with an INT key (not a string) — check `osmose/store/presets.py`'s `Observation` dataclass and `PresetDatabase._store_formulas` (the docstring you already read in Task 1's area names it) to see whether it expects int or str selector keys at the `Observation` layer specifically (the STORED column is string-keyed JSON, but the `Observation` the caller builds may take int keys and convert internally — verify rather than guess, and adjust the test fixture's key type to match if this assumption is wrong).

- [ ] **Step 2: Run test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_capture_raw.py -v`
Expected: FAIL — `ImportError: cannot import name 'formulas_used' from 'capture_raw'` (the module exists — you already deployed a hex-printing change to it earlier tonight — but these two functions don't exist in it yet)

- [ ] **Step 3: Write the minimal implementation**

Add to `scripts/capture_raw.py`, near the top-level constants (after `FORM_SEL = 1`, before the "Refusing to run" section):

```python
from osmose.core.patch_points import points, value_kind  # noqa: E402


def formulas_used(cells: dict[tuple[int, int], object]) -> list[int]:
    """Every DISTINCT formula selector these cells reference, in reading
    order. A cell's own raw value IS the selector
    (`patch_points.formula_selector`), so this works against a live dump's
    `.cells` directly."""
    return sorted({p.value for p in points(cells)
                  if value_kind(p.value) in ("formula", "formula_prime")})


def missing_formulas(db, bank: int, program: int,
                     selectors: list[int]) -> list[int]:
    """Which of this preset's own formulas this database does not already
    hold an answer for — the whole of what makes a re-run incremental."""
    held = db.formulas_for(bank, program) or {}
    return [s for s in selectors if str(s) not in held]
```

(These two functions are deliberately near-identical to `scan_formulas.py`'s own — copied rather than imported, since `scan_formulas.py` is being retired by this plan's own design doc §7, and importing from a script slated for removal would be the wrong direction of dependency.)

Add `ask_formula` to the `Link` class, immediately after the existing `ask` method (around line 311-328):

```python
    def ask_formula(self, selector: int) -> None:
        """Park the formula cursor on an ARBITRARY selector, then ask for the
        configuration — the same two messages `ask(refresh=False)` sends,
        except `ask` always parks on `FORM_SEL` (formula A) while this asks
        for whichever formula the caller names. Used by the chase loop in
        `capture_slot` to walk every formula a preset's cells reference, not
        just the first one."""
        self.send(haken.control(haken.CC.FORM_SEL, selector,
                                channel=haken.CH_CONFIG))
        self.send(haken.request_config_dump())
```

- [ ] **Step 4: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_capture_raw.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Run the lint gate**

Run: `ruff check osmose/ scripts/ tests/`
Expected: clean. `capture_raw.py` gained a mid-file import (`from osmose.core.patch_points import points, value_kind`) — if ruff's import-sort rule flags its position, move it up alongside this file's other `# noqa: E402` imports near the top rather than suppressing the warning.

- [ ] **Step 6: Commit**

```bash
git add scripts/capture_raw.py tests/test_capture_raw.py
git commit -m "Add formula-selection helpers and Link.ask_formula to capture_raw.py"
```

---

### Task 3: The formula chase — extend `capture_slot()`, wire it into `run`, real hardware verification

**Files:**
- Modify: `scripts/capture_raw.py` (`capture_slot()`, `slots_for()`, `walk()`'s docstring/help text if it names "formulas" anywhere already)
- Test: `tests/test_capture_raw.py` (extend — the parts that can be tested without hardware), plus a real-hardware verification step that cannot be unit tested
- **Also likely needs updating: `tests/test_capture_script.py`.** This plan's Task 2 stated "`capture_raw.py` has no dedicated test file today" — that was wrong. This file exercises `capture_slot()` directly against a `FakeLink`, which has no `ask_formula()` method and will break the moment `capture_slot()` calls `chase_formulas()`. Run the FULL suite (`pytest tests/ -q`), not just `test_capture_raw.py`, before considering this task's testing done — a green single-file run here would leave the tree red.

**Interfaces:**
- Consumes: `Task 1`'s `Observation.raw_authoritative`, `Task 2`'s `formulas_used`/`missing_formulas`/`Link.ask_formula`.
- Produces: `capture_slot()`'s new behaviour (same signature, same return type `tuple[str, str]` — no caller-visible interface change, only what happens inside it).

- [ ] **Step 1: Read the current `capture_slot()` in full**

`scripts/capture_raw.py`, currently around lines 458-533 (line numbers will have shifted slightly after Tasks 1-2's additions — search for `def capture_slot` rather than trusting these numbers). Confirm you can see, in order: the recall, the settle/quiet wait, the drop-what-was-volunteered reset, the ordinary `ask_once` with its retry-on-complaint, the name-mismatch confirmation dance, and the final `RawCapture`+`db.record()` call this task is about to change.

- [ ] **Step 2: Write the part that CAN be tested without hardware — the accumulation logic, factored out**

The chase loop's job — "given an ordinary Attempt and a live Link, ask every missing formula and return one combined raw byte list plus a formulas dict" — is the one piece of `capture_slot()`'s new behaviour that can be unit-tested, IF it's factored into its own function taking a fake/stub link. Write the test first:

```python
# append to tests/test_capture_raw.py

from unittest.mock import MagicMock

from capture_raw import chase_formulas
from osmose.wire.dump import Cell, decode
import mido


def _config_change(control, value, channel):
    return mido.Message("control_change", channel=channel, control=control,
                        value=value)


def test_chase_formulas_asks_only_what_is_missing(tmp_path):
    """Given cells referencing formulas 1 and 5, and formula 1 already
    stored, only formula 5 should be asked for."""
    from osmose.store.presets import Observation, PresetDatabase, Source

    db = PresetDatabase(url=f"sqlite:///{tmp_path / 'chase.db'}")
    db.record(Observation(
        Source.FORMULA_READ, "chase test", (30, 60),
        snapshot={"preset_name": "chase test"},
        formulas={1: {"macros": {"X": 0, "Y": 0, "Z": 0}, "config": {}}}))

    cells = {(0, 0): Cell(value=1), (0, 1): Cell(value=5)}

    link = MagicMock()
    # collect() is called once per formula ask; formula 5's answer is a
    # minimal but decodable ccFormSel(5) + one stream-19 poke + terminator.
    # Build it via the real wire helpers rather than hand-rolled bytes, so
    # this test breaks (loudly) if the wire encoding ever changes instead of
    # silently testing nothing.
    #
    # THE ccFormSel(5) MESSAGE ITSELF IS NOT OPTIONAL — decode()'s
    # dump.formulas.setdefault(form_sel, {})[...] only fires when form_sel
    # is not None, and form_sel is set exclusively by a channel-16
    # control_change on CC.FORM_SEL (34). Without it, the stream-19 poke
    # lands in the unattributed dump.formula dict and dump.formulas stays
    # {} — verify this decodes to {5: {...}} before trusting it, exactly as
    # Task 3's own Step 2 instructs; an earlier draft of this fixture
    # omitted this line and silently tested nothing.
    import osmose.wire.haken as haken
    formula_5_answer = [
        list(haken.control(haken.CC.FORM_SEL, 5, channel=haken.CH_CONFIG).bytes()),
        list(haken.control(haken.CC.STREAM, 19, channel=haken.CH_CONFIG).bytes()),
        list(mido.Message("polytouch", channel=haken.CH_CONFIG,
                          note=38, value=2).bytes()),  # idFormOp inside formula 5
        list(haken.control(haken.CC.STREAM, 127, channel=haken.CH_CONFIG).bytes()),  # s_StreamEnd
        list(mido.Message("program_change", channel=haken.CH_CONFIG,
                          program=0).bytes()),  # terminator
    ]
    link.collect.return_value = formula_5_answer

    raw_messages, formulas_found = chase_formulas(
        link, db, 30, 60, cells, base_raw=[])

    assert link.ask_formula.call_count == 1
    link.ask_formula.assert_called_once_with(5)
    assert 5 in formulas_found
    assert raw_messages == formula_5_answer
```

Before finalizing this test, run it once to confirm the hand-built `formula_5_answer` message list actually decodes the way you expect (`from osmose.wire.dump import decode; decode([mido.Message.from_bytes(bytes(m)) for m in formula_5_answer])` in a scratch shell) — if `dump.formulas` doesn't come back with key `5`, the fixture's bytes are wrong, not the implementation; fix the fixture, not the assertion.

- [ ] **Step 3: Run test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_capture_raw.py -k chase_formulas -v`
Expected: FAIL — `ImportError: cannot import name 'chase_formulas' from 'capture_raw'`

- [ ] **Step 4: Write `chase_formulas` and the extended `capture_slot`**

Add this function to `scripts/capture_raw.py`, right before `capture_slot`:

```python
def chase_formulas(link: Link, db: PresetDatabase, bank: int, program: int,
                   cells: dict, base_raw: list[list[int]]
                   ) -> tuple[list[list[int]], dict[int, dict]]:
    """Ask for every formula these cells reference that this database does
    not already hold, appending each answer's raw bytes onto `base_raw`.

    Returns the FULL accumulated raw message list (base_raw plus every
    formula answer) and a `{selector: {"macros": ..., "config": ...}}` dict
    of what was newly read — the same shape `scan_formulas.py`'s own
    `db.record(..., formulas=found)` call already used, so `_store_formulas`
    needs no changes at all.

    A formula ask that gets no stream-19 answer is skipped, not retried and
    not fatal to the slot — matching `scan_formulas.py`'s own
    `read_one_formula` behaviour: a single missing formula among a preset's
    fifteen-to-thirty is recoverable on the next run the same way that
    script's own trouble list already was.
    """
    wanted = formulas_used(cells)
    pending = missing_formulas(db, bank, program, wanted)
    raw = list(base_raw)
    found: dict[int, dict] = {}
    for selector in pending:
        link.wait_until_finished(settle=0.0, quiet=SCAN_QUIET_S,
                                 timeout=SCAN_SLOT_TIMEOUT_S)
        link.reset()
        link.ask_formula(selector)
        answer = link.collect(SCAN_SLOT_TIMEOUT_S)
        if not answer:
            continue
        dump = decode([mido.Message.from_bytes(bytes(m)) for m in answer])
        block = dump.formulas.get(selector)
        if not block:
            continue
        raw.extend(answer)
        found[selector] = {"macros": formula_macros(block),
                           "config": formula_config(block)}
    return raw, found
```

Add the two new imports this needs, alongside `capture_raw.py`'s existing `from osmose.wire.dump import decode` line:

```python
from osmose.wire.dump import decode, formula_config, formula_macros  # noqa: E402
```

Now change `capture_slot()`'s ending — from (the CURRENT code, after Task 1/2's changes, is otherwise unchanged up through the retry/mismatch logic):

```python
    observation = observation_from_dump(
        attempt.dump,
        RecordInstruction(source=Source.SCAN, slot=(bank, program), clean=True))
    if observation is None:
        return "refused", "the dump named no preset"

    capture = RawCapture(data=b"".join(bytes(m) for m in attempt.raw),
                         messages=attempt.messages,
                         streams=tuple(sorted(attempt.dump.streams_seen)),
                         bursts=max(attempt.bursts, 1))
    result = db.record(dataclasses.replace(observation, raw=capture))

    if os.environ.get("OSMOSE_PRINT_RAW_HEX"):
        for message in attempt.raw:
            print("    " + " ".join(f"{b:02x}" for b in message))

    streams = "+19" if 19 in attempt.dump.streams_seen else "no 19"
    detail = (f"{attempt.name!r}  {attempt.messages} messages, {streams}, "
              f"{len(capture.data)} bytes")
    return ("stored" if result.captured else "kept"), detail
```

to:

```python
    observation = observation_from_dump(
        attempt.dump,
        RecordInstruction(source=Source.SCAN, slot=(bank, program), clean=True))
    if observation is None:
        return "refused", "the dump named no preset"

    # THE CHASE. `attempt.dump.cells` is what the ordinary ask already
    # decoded — no extra round trip needed to learn which formulas this
    # preset uses before asking for them.
    full_raw, chased = chase_formulas(link, db, bank, program,
                                      attempt.dump.cells, attempt.raw)

    capture = RawCapture(data=b"".join(bytes(m) for m in full_raw),
                         messages=len(full_raw),
                         streams=tuple(sorted(attempt.dump.streams_seen | {19}
                                              if chased else attempt.dump.streams_seen)),
                         bursts=max(sum(1 for m in full_raw if _is_terminator(m)), 1))
    obs = dataclasses.replace(observation, raw=capture, raw_authoritative=True,
                              formulas=chased or None)
    result = db.record(obs)

    if os.environ.get("OSMOSE_PRINT_RAW_HEX"):
        for message in full_raw:
            print("    " + " ".join(f"{b:02x}" for b in message))

    wanted = formulas_used(attempt.dump.cells)
    streams = "+19" if 19 in attempt.dump.streams_seen or chased else "no 19"
    detail = (f"{attempt.name!r}  {len(full_raw)} messages, {streams}, "
              f"{len(wanted)} formula(s) ({len(chased)} new), "
              f"{len(capture.data)} bytes")
    return ("stored" if result.captured else "kept"), detail
```

Now change `slots_for()` — the current default branch (`else: slots = db.slots_without_raw(banks=banks)`) picks slots by raw-capture presence alone, which is no longer sufficient: a slot can have raw bytes from an OLD capture (formula A only, from tonight's earlier partial run) while still missing most of its formulas. Read `slots_for()`'s current body (search `def slots_for` in `capture_raw.py`) and change its default (no `--stream`, no `--all`) branch to select every placed slot whose cells reference at least one formula `missing_formulas` would still ask for:

```python
def slots_for(db: PresetDatabase, args) -> list[tuple[int, int]]:
    banks = tuple(int(b) for b in args.banks.split(",")) if args.banks else ALL_BANKS
    if args.stream is not None:
        slots = db.slots_missing_stream(args.stream, banks=banks)
    elif args.all:
        slots = [(row.bank, row.program) for row in db.ordered() if row.placed
                 and row.bank in banks]
    else:
        slots = needs_capture(db, banks)
    return slots[:args.limit] if args.limit else slots


def needs_capture(db: PresetDatabase, banks) -> list[tuple[int, int]]:
    """Every placed slot that either has no raw capture at all, or whose
    stored cells reference a formula `missing_formulas` would still ask
    for. This is the default `run` selection now that one capture is
    expected to cover both the ordinary dump and every formula a preset
    uses — `slots_without_raw` alone would miss a slot that has SOME raw
    bytes (e.g. from an interrupted or partial earlier run) but not a
    complete formula set."""
    out = []
    for row in db.ordered():
        if not row.placed or row.bank not in banks:
            continue
        snapshot = db.snapshot_for(row.bank, row.program)
        if snapshot is None:
            out.append((row.bank, row.program))
            continue
        cells = dump_from_snapshot(snapshot).cells
        if missing_formulas(db, row.bank, row.program, formulas_used(cells)):
            out.append((row.bank, row.program))
    return out
```

`db.snapshot_for(bank, program) -> dict | None` is a real, existing `PresetDatabase` method (`osmose/store/presets.py:1123`) — confirmed directly, not assumed.

Add the new import `from osmose.core.state import dump_from_snapshot` alongside `capture_raw.py`'s other `osmose.core` imports if it isn't already there (check first — Task 2 may not have added it).

- [ ] **Step 5: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_capture_raw.py -v`
Expected: PASS, all tests including the new `chase_formulas` one.

- [ ] **Step 6: Lint gate**

Run: `ruff check osmose/ scripts/ tests/`
Expected: clean.

- [ ] **Step 7: Commit the code (before hardware verification)**

```bash
git add scripts/capture_raw.py tests/test_capture_raw.py
git commit -m "Extend capture_slot() to chase every formula within one recall"
```

- [ ] **Step 8: Real hardware verification — this cannot be unit tested**

This step needs the actual Osmose. Before running it:
- Confirm the surface app is NOT running (`ssh synthpi.local 'pgrep -af osmose.qt.app'` should be empty — stop it with `ssh synthpi.local 'sudo systemctl stop lightdm'` if not).
- Deploy this branch's changes to the Pi (`OSMOSE_HOST=synthpi.local scripts/deploy.sh` from the repo root — the bare `synthpi` hostname resolves wrong on this machine, per CLAUDE.md's own documented trap; always use `synthpi.local` explicitly).

Run a small, cheap, reversible smoke test — ONE preset, not the whole library:

```bash
ssh synthpi.local 'cd ~/osmose && OSMOSE_DB_URL="sqlite:///$HOME/osmose-data/preset_database_v2.db" .venv/bin/python3 scripts/capture_raw.py run --banks 30 --limit 1 --no-preflight'
```

Expected: one line of output ending in something like `'<name>'  NNN messages, +19, M formula(s) (M new), BBBB bytes` — where the formula count is GREATER than 1 for any preset that genuinely uses more than one formula (compare against what `scan_formulas.py`'s own earlier run found for that same preset, if you have that data, as a sanity check that this is capturing MORE than the old single-formula behaviour, not less).

Then confirm redecode still works against this NEW capture shape with zero code changes (this is the whole point of Approach A from the design doc — verify it, don't just assume it):

```bash
ssh synthpi.local 'cd ~/osmose && OSMOSE_DB_URL="sqlite:///$HOME/osmose-data/preset_database_v2.db" .venv/bin/python3 scripts/capture_raw.py redecode --verbose' 2>&1 | grep -A2 "30:0\b"
```

Expected: the re-decoded preset shows the same (or more) cells/macros as the live capture reported, with no error — confirming `decode()`'s existing multi-formula demultiplexing handles the new combined-capture shape correctly with the zero code changes §6 of the design doc predicted.

If either check fails, STOP — do not proceed to a full-library run. Report exactly what was expected vs. what happened; this is real hardware and the wrong move here is to guess at a fix and try again blind.

- [ ] **Step 9: Full-suite gate**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/ -q`
Expected: clean (matches this project's documented baseline — no new failures beyond the pre-existing Mac-only skips).

Run: `ruff check osmose/ scripts/ tests/`
Expected: clean.

- [ ] **Step 10: Commit the hardware-verification evidence, if anything changed**

If Step 8 required no code changes (the expected outcome), there is nothing new to commit here — Step 7 already captured the code. If Step 8 surfaced a real bug and you fixed it, commit that fix separately with a message describing what the hardware check actually found, matching this project's own convention of writing down what was measured rather than what was assumed.

---

## What this plan does not do

- Does not touch `scan_presets.py` (phase 1 of tonight's original three-phase chain) — unrelated, already working (fixed earlier tonight, separately).
- Does not remove `scan_formulas.py` from the repository. Per the design doc's §7, retiring it (with a pointer left where a reader would look, per this project's own convention on removing stale-but-historically-real code) is a deliberate follow-up once this replacement is proven on real hardware across the whole library — not bundled into this plan.
- Does not run a full-library capture as part of this plan. Task 3's Step 8 is a ONE-preset smoke test by design; running the new tool across the whole 610-preset library is an operational step for after this plan's work is merged, not part of the plan itself.
