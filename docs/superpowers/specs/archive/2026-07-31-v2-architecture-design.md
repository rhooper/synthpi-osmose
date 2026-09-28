# synthpi-osmose v2.0 — the architecture

The design for the second implementation of the Osmose control surface. v1.0
works and ships; this document says what is wrong with the *shape* of it, what
v2 replaces that shape with, and why each replacement is the one it is.

**Read this alongside `CLAUDE.md`.** The trap list there is the specification.
Every trap is a fact bought with real time on real hardware, and this design is
largely an exercise in giving each one a *home* — a state transition, a schema
constraint, a test — instead of a flag somebody has to remember to set. Where a
design decision answers a specific piece of v1, the v1 file and line is cited.
Nothing here is a preference.

---

## 0. How to read this

Two audiences, and the document is arranged so neither has to skip.

If you have never seen v1: §2 through §8 are a buildable description of v2 on
their own. Read §1.3 first so you know which parts are being *carried* rather
than invented — that is most of the protocol layer and all of the visual
design, and re-deriving it would be a waste of a month.

If you know v1 well: §1.2 is the review, §9 is the diff in list form, and every
subsection of §3–§8 opens by naming the v1 code it replaces.

**Parity first.** v2 ships the same nine pages, the same browser, the same scan,
the same clock, the same screensaver. New capability comes afterwards, on a base
that can take it. Anything in this document that would be a *new feature* is
called out as one and deferred.

---

## 1. Why a rewrite

### 1.1 The pain, as the owner named it

Three complaints, and each turns out to be the same fault seen from a different
angle:

- **Fragile coupling.** A change ripples. The trap list keeps growing because
  each fix has to be remembered in a second and third place.
- **Features fight the design.** Every capability after the first threaded state
  through code not built to hold it — the staleness facets, the cached snapshot,
  the patch badge.
- **State and timing sprawl.** Ad-hoc booleans and bare `QTimer`s coordinate a
  conversation with an instrument that is *asynchronous, partial and late*.

The underlying fault is that **the conversation with the device was never given
a representation.** It exists, it has states, it has transitions — and it is
encoded as fourteen booleans spread over three objects, each added on the day a
distinct field failure was diagnosed. That is not a criticism of how it was
built; every one of those flags is correct and every one of them is commented
with the incident that produced it. It is a statement that the thing has grown a
shape, and the shape should now be written down as code.

### 1.2 The strain, located

Eight findings. They are localized, which is the good news: three files hold
almost all of it.

**1. Dump admission is a fourteen-flag ad-hoc protocol over three objects.**

| object | flags |
|---|---|
| `device/osmose.py` | `_collecting`, `_recalling`, `_recalled_at`, `quiet_for` |
| `ui/midi_link.py` | `_wanted`, `_leftover`, `_retried`, `_clean_recall`, `_await_until`, `_await_name`, `_applied_at`, `_dropped`, `_reported_at`, `_scanner is not None` |
| `ui/bridge.py` | `_syncing`, `_browsing`, `_stale` |

They are declared together at `midi_link.py:98-135`, which is honest of them —
the block reads as a state machine's field list, because that is what it is.
Five separate mechanisms (the rate limiter, `_wanted`, the provenance discard,
the name check, `SYNC_PATIENCE_S`) all patch **one** truth: *a dump is a partial
statement about a question asked before it started*. `MidiLink._apply_dump`
(`midi_link.py:533-713`) is 180 lines with four early returns, and each early
return is a different one of those five mechanisms.

**2. Three god objects.**

| file | lines | what is in it |
|---|---|---|
| `ui/midi_link.py` | 1,134 (427 of them comment) | seam, admission policy, scheduler, scan driver, clock master, database writer — five `QTimer`s |
| `ui/bridge.py` | 965 | 31 `@Property`, 21 `@Slot`, 23 `Signal`, nine unrelated concerns |
| `qml/Main.qml` | 1,482 | all navigation, all bridge wiring, three modals, four overlays |

`presetInfoChanged` has **thirteen** properties hanging off it (`bridge.py`,
grep `notify=presetInfoChanged`). Eight of those go to SQLite in the getter, and
three — `presetList` (`bridge.py:521`), `filterGroups` (`bridge.py:462`),
`favouriteCount` (`bridge.py:393`) — each run `ordered()`, a full-table select
over 609 rows, detached and tag-expanded row by row. One preset name change
fires all thirteen. `bridge.py:576-617` is a whole essay on deferring a recall
by one frame so that this storm lands on a torn-down `GridView` and is therefore
never evaluated — which is a correct fix, and also a description of a boundary
that is doing too much work per notification.

**3. Two database write paths with different identity keys.** `observe()`
matches by NAME (`presets.py:243`), because a dump never says where it came
from. `_upsert()` matches by SLOT (`presets.py:326`), because that is what a
scan knows. `UniqueConstraint(bank, program)` does not reconcile them, because
SQLite holds every `(NULL, NULL)` to be distinct — so 61 of the Pi's 670 rows
doubled, and `_absorb_unplaced` (`presets.py:357`) exists to repair the damage
*after* the write. The dump→record mapping is written twice, in
`Scanner._entry` (`scanner.py:294`) and `MidiLink._remember`
(`midi_link.py:759`), and they have already drifted: only one of them is guarded
on `_clean_recall`. There are three database handles — `MidiLink.store`
(`midi_link.py:459`), `Bridge._db` (`bridge.py:74`), and a fresh one opened per
observation inside `observe_and_save` (`presets.py:536`).

**4. Timers stand in for a scheduler.** Five `QTimer`s in `MidiLink`, one in
`Bridge`, one 0 ms single-shot standing in for "next tick"
(`midi_link.py:127-130`). Ordering between them is implicit. And correctness in
at least one place rests, by its own admission, on *"Qt paints no frame until
the call stack unwinds"* (`midi_link.py:239-242`) — which is true, and is not a
thing to build on.

**5. "A scan owns the instrument" is a mode with no representation.** It is
spelled `self._scanner is not None` and enforced in five separate places:
`_apply_dump`'s early return (`midi_link.py:548`), `_on_flush`'s two
suppressions (`midi_link.py:1080-1088`), `_on_pulse`'s gate
(`midi_link.py:976`), `_remember`'s guard (`midi_link.py:768`) — plus a lock
file touched at four sites (`midi_link.py:819, 836, 870, 1131`) and an idle
timer stopped and started by hand (`midi_link.py:832, 871`). Every one of those
has to be kept in step by a person.

**6. Dead platform assumptions still shape the code.** `qtcompat.py`, the
`cfg`→`Component.onCompleted`→Theme copy dance (`app.py:66-70`), `tabsChanged`
— a signal that exists solely because *"PySide2 rejects `constant=True` on a
decorator-form Property"* and is never emitted (`bridge.py:56-59`) — versioned
QML imports, and `Preset`'s `Mapped[Optional[int]]` annotations carrying a
comment about Python 3.9 (`presets.py:112-116`). The Pi runs Python 3.13 and
Qt 6.11.1. None of this is reachable any more.

**7. The QML/Python boundary leaks both ways.** `device/matrix_view.py` is
Qt-free and holds `ROW_HEIGHT = 20`, `CAPTION_HEIGHT = 17`, `BLOCK_GAP = 6`,
`COLUMNS = 7` — the QML's own layout numbers — policed by source-text regexes in
`tests/test_design.py:352-359`. `TAG_SLOTS = 12` in `bridge.py:44` is matched by
hand against `tagGrid.slots` in `Main.qml`. Thirty-one `objectName`s plus
`window.setProperty` pokes are simultaneously the test API and the screenshot
API, with nothing declaring either.

**8. Packaging does not describe the app.** `pyproject.toml` lists
`PySide6-Essentials, pyyaml, mido, python-rtmidi, pyserial` and **not**
`sqlalchemy` or `alembic`, which `requirements.txt` does list; `packages.find`
includes `osmose_ui*` with no `package-data`, so `params/osmose.yaml` and the
whole `qml/` tree are silently absent from a wheel; `DB_PATH` is derived from
`Path(__file__).resolve().parents[2]` (`presets.py:48`), i.e. from the source
tree; and `osmose_ui/static/.gitkeep` and `osmose_ui/templates/.gitkeep` survive
from the FastAPI scaffold. `README.md` told a reader to run
`uvicorn osmose_ui.app:app` — an entry point that has never existed in this
tree — until it was corrected at the head of this branch, which is where the
count of stale claims in it (five) came from.

### 1.3 The assets — carried, not redesigned

This is the more important list. A rewrite that re-derives these is a worse
program that took longer.

- **The layering discipline.** `midi/` → `device/` → `ui/`, Qt only at the top.
  It already works; in v2 it becomes *enforced* rather than observed.
- **`midi/dump.py`** — a pure decoder with 55 tests over real captures. Also
  `haken.py`, `matrix_names.py`, `ports.py`, `transport.py`, `router.py`,
  `backend_usb.py`, `backend_serial.py`, `device/tags.py`,
  `device/macro_meaning.py`, `device/ribbon.py`, `device/matrix_view.py`,
  `device/state.py`, `device/clock.py`.
- **`params/osmose.yaml` and its loader.** One schema drives both the MIDI
  dispatch and the page rendering, so adding a control is a YAML edit. This is
  the single best structural decision in the codebase and it is not touched.
- **The pump-style state machines.** `Scanner.pump(link, now)` and
  `IdleMachine` take the clock as an argument, which is what makes a
  twenty-minute scan testable in microseconds. In v2 this stops being a local
  virtue and becomes the rule for the entire core.
- **`device/schema.py`** — migrate-on-open with three field states and graceful
  degradation to read-only. The Pi has no keyboard; a deploy that needed
  `alembic upgrade head` typed at a shell would present as a black screen.
- **The Theme / OKLCH generated-colour system**, `gen_hues.py --check`, and all
  of `docs/UI_DESIGN.md`. v2 changes no pixel deliberately.
- **The deploy loop** — save, rsync, ≤2.5 s to a reloaded app. This is a
  constraint on the v2 stack, not a nice-to-have; see §8.1.
- **The test suite.** ~490 of 581 tests are pure Python and port directly.
  `tests/test_midi_link.py`'s 67 behavioural tests are the **acceptance
  specification** for the conversation: if one of them cannot be ported
  unchanged, that is a parity question to answer, not a test to rewrite.
- **The trap list.** Every entry gets a v2 home and is annotated with it.

### 1.4 Decisions taken before the design started

- **Greenfield, ported deliberately.** v1 is the reference implementation. No
  strangler; no shared modules across the boundary except the files carried
  verbatim.
- **Same repository, new top-level package `osmose/` beside `osmose_ui/`**,
  built in a worktree. v1 stays runnable on the panel until cutover.
- **Stack: Python + PySide6/QML, Qt 6 only.** Reasoning and the rejected
  alternatives are in §8.1, recorded so they are not re-litigated.
- **Single-threaded.** The `docs/DEFERRED.md` calculus is unchanged: a 16 ms
  tick drains a coalescing queue, a dump is collected across ticks, and nothing
  blocks. Threads would buy nothing and cost every invariant in this document.
- **The M0 hardware probe runs before the conversation design freezes.** See
  §10 and §11.

---

## 2. The shape

```
osmose/
  wire/       haken.py dump.py matrix_names.py ports.py transport.py
              backend_usb.py backend_serial.py router.py   (all carried verbatim)
              collector.py                                  (NEW)
  core/       timing.py scheduler.py conversation.py driver.py engine.py events.py
              observations.py scanner.py state.py matrix_view.py ribbon.py
              tags.py macro_meaning.py clock.py idle.py
  store/      presets.py schema.py migrations/
  params/     loader.py osmose.yaml probe_results.yaml
  log.py version.py
  qt/         (the UI layer; consumes ONLY core/engine.py + core/events.py)
```

### The layer rule

| layer | may import |
|---|---|
| `wire` | the standard library and `mido`. Nothing else. |
| `store` | the standard library, SQLAlchemy, Alembic, and `osmose.log`. **Not** `core`, **not** `wire`. |
| `core` | `wire`, `store`, `params`, `osmose.log`. No Qt, ever. |
| `qt` | `core.engine` and `core.events` only. Not `wire`, not `store`, not the rest of `core`. |

**This is enforced by `tests/test_layering.py`, an AST walk over every module's
imports, not by discipline.** v1's layering was correct for two years and was
correct because the author remembered. That works until the day it does not, and
the failure is silent: an `import` that reaches sideways compiles, runs, passes
every test, and takes the toolkit dependency with it into a file that was
supposed to be testable without one. A test that walks the tree fails on the
commit that does it, which is the only moment the fix is cheap.

The `qt` restriction is the one that matters most in practice. It is what makes
"the whole engine runs at fake time, headless, in the suite" true rather than
aspirational, and it is what stops a model reaching into the store for a getter
— the exact shape of v1's `presetInfoChanged` storm.

### Packaging, fixed on day one

`pyproject.toml` gets one dependency list (the union of today's two, including
`sqlalchemy>=2.0` and `alembic>=1.13`), an explicit `[tool.setuptools]`
package and `package-data` spec naming `params/*.yaml`, `qt/qml/**` and
`store/migrations/**`, and the database path is resolved as
`OSMOSE_DATA_DIR` → XDG `~/.local/share/osmose/` → the repository path as a
development fallback. v1's `DB_PATH` computed from `__file__`'s grandparent is
the reason the app cannot be installed anywhere but a source checkout, and it is
a one-line fix that has been deferred for a year because nothing forced it.

---

## 3. The wire layer

Everything under `wire/` except `collector.py` is carried across unchanged, with
its tests. These files decode a published protocol; they have no v1-specific
shape to shed. `dump.py`'s 55 tests run over real captures in
`tests/fixtures/` and are the reason the rest of this design can treat a `Dump`
as trustworthy.

### 3.1 The collector, and provenance as data

`wire/collector.py` is the **receive half** of v1's `device/osmose.py` — the
`_collecting` / `_collected` / `_quiet_ticks` machinery at
`osmose.py:264-360` — lifted out and given one thing v1 does not have: an
identity for each collection.

```python
@dataclass(frozen=True)
class CaptureInfo:
    id: int              # increments every time a collection opens
    opened_at: float
    solicited: bool      # opened by request_dump(), not by an inbound ccStream

class Collector:
    def request_dump(self, now: float) -> int | None      # returns capture id, or None if refused
    def feed(self, message, now: float) -> None
    def tick(self, now: float) -> tuple[Dump, CaptureInfo] | None
    def abandon(self) -> bool                             # drop an unanswered capture; refuses if any arrived
    @property collecting: bool
    @property current_capture_id: int
    def quiet_for(self, now: float) -> float
```

`tick()` returns the finished dump *and the capture it came from*. Nothing is
delivered by callback; v1's `_on_dump` / `_unsolicited_handler` pair
(`osmose.py:289-307`) meant a dump could arrive re-entrantly from inside the
MIDI read, which `Scanner._receive` (`scanner.py:217`) already works around by
storing it and letting `pump` do the work. v2 makes that the only shape: the
collector accumulates, the tick harvests, nothing calls back.

`quiet_for` is carried verbatim in meaning, and the comment at `osmose.py:309`
is carried with it. **`collecting` answers "is a burst arriving", not "has the
device finished."** A preset load is two bursts with a gap; a collection closes
after half a second of quiet; asking for a dump in that gap puts the second
burst into the collection you just opened. That is how a rescan wrote seven of
bank 30's first thirty-three slots with the *previous* slot's preset — and it
does not fail cleanly, because every shifted row is a real preset with a real
name.

**A solicited capture the device never answers wedges the collector, and
`abandon()` is the lever for it.** Nothing here can close a collection that has
heard *nothing* — the wire layer cannot tell "no answer yet" from "no answer
coming" — so an ignored `request_dump` leaves the capture open, every later
`request_dump` is refused, and the idle poll silently never asks again for the
rest of the session. This section originally handed that case to the engine's
backstop (§4.5) without giving the engine anything to hand it *with*, which made
the retry behind `SYNC_PATIENCE_S` a no-op that looked like a mechanism.
**`abandon()` refuses while anything has arrived**, and that guard is the whole
safety of it: eight seconds is long enough that a device dribbling a
~620-message dump is unwell but still *answering*, and discarding that on the
strength of a clock would throw away a real capture. A burst that has *stopped*
is closed and delivered by `tick()` half a second later, so an open capture with
messages in it is one still being spoken, and what `abandon()` drops is
therefore always an empty one. Nothing is delivered by it — there is no dump to
decode, and a fabricated empty one would be a statement the device never made.
v1 has the identical wedge (`_finish_collection` requires `self._collected`) and
its own retry test papers over it by calling `_finish_collection()` by hand;
carrying that across was not the intention.

#### The horizon rule

This is the centrepiece of the whole design, so it is worth stating slowly.

**When any question goes out, the conversation records
`horizon = collector.current_capture_id` — read BEFORE the question is
asked.** A dump whose `capture.id <= horizon` was already being collected at the
moment the question was asked. Therefore it cannot possibly be the answer to it.
It is a leftover — *by construction*, by arithmetic on two integers, not by a
boolean somebody remembered to set at the right call site.

**The word "before" is load-bearing, and A2 found it the hard way.** A recall
does not open a capture; the device volunteers one a moment later, so for a
recall it makes no difference when the horizon is read. But `request_dump()`
opens the answering capture **synchronously and returns its id**, so a horizon
read *after* that call is the answer's own id, `capture.id <= horizon` is true
of it, and the comparison throws away the very dump it asked for. The idle poll
of §4.7 is exactly this case, and it would have failed silently and always —
the poll would simply never see an answer. So: read the horizon first, or take
one off the returned id. `tests/v2/test_collector.py::
test_a_solicited_capture_answers_the_question_that_opened_it` pins it.

Two further properties of `request_dump` that this signature does not confess
and a caller must know. **It does not transmit** — it only names the next burst;
the caller sends on being handed an id, and sends nothing on `None`. And it can
refuse, returning `None`, when a collection is already open. v1's `request_state`
refused on two further conditions — while recalling, and while disconnected —
both of which now live above the wire layer, in the transmit gate and the router.

v1 does have this insight. `midi_link.py:211` reads
`self._leftover = self.device.collecting`, and the 25-line comment above the
discard at `midi_link.py:551-574` is the best explanation of the phenomenon
anywhere in the project. But it is a *single* boolean, so it can only describe
one outstanding question, and it has to be set by hand at every site that asks
one — which is why `resync()` (`midi_link.py:498`) does not set it at all, and
why the idle poll (`midi_link.py:1069`) does not either. Both of those are
correct today for reasons that took paragraphs to establish and would not
survive a fourth kind of question being added.

An id and a comparison scale. Three consequences fall out at once:

- **The provenance discard becomes a comparison.** `capture.id <= horizon`,
  evaluated in `admit()`, with no state to set.
- **The double tap needs no special case.** Tapping a second preset before the
  first one's config lands simply re-arms the wait with a *higher* horizon, so
  the first recall's own answer is now a leftover and is discarded on the same
  clause as everybody else's.
- **The poll/recall race is unlosable.** The idle poll asks at capture *n*; the
  recall a beat later records horizon *n*; the poll's dump arrives carrying
  `id == n` and fails the comparison. v1 prevents this collision by *not
  polling while the browser is open* (`midi_link.py:1062`, `bridge.py:319-333`)
  — which is a good precaution and stays, but it is a precaution against a
  window, and the arithmetic closes the window.

The rule composes with the one thing that is *not* certain. **Where a dump came
from is knowable; what it calls itself is a guess.** The seed looked the slot up
in the database to fill the panel ahead of the device, so the answer's name is
predicted before it arrives — but that prediction is absent for an unscanned
slot and wrong for a preset renamed on the instrument since. So the name check
keeps exactly v1's epistemology (`midi_link.py:318-333`): **certain provenance
may DISCARD a dump; a predicted name may only END or EXTEND a wait, never
discard.** And a leftover that *does* name the expected preset is still the
answer — the rescue for a collector that swallowed the announcement behind the
leftover (`midi_link.py:571-574`).

---

## 4. The conversation

`core/conversation.py` replaces the fourteen flags and the 180-line
`_apply_dump`. It is pure: no I/O, no Qt, no clock of its own — `now` is an
argument to everything that needs one, which is what makes an eight-second
backstop testable in microseconds. It decides; the engine acts.

### 4.1 Mode, Phase and Wait

```python
class Mode(Enum):  NORMAL, SCANNING
class Phase(Enum): IDLE, RECALL_SENT, RECALL_ANNOUNCED, RESYNC_SENT, POLL_SENT

#: The phases somebody is watching an answer for. A foreground wait lights the
#: reading indicator, and while one is outstanding the storm limiter turns
#: nothing away.
FOREGROUND = {RECALL_SENT, RECALL_ANNOUNCED, RESYNC_SENT}
#: The phases in which the ADDRESS of the loading preset is known. A dump never
#: says where it came from, so this is the only case where there is one.
RECALLING  = {RECALL_SENT, RECALL_ANNOUNCED}

@dataclass
class Wait:
    phase: Phase
    slot: tuple[int, int] | None
    predicted_name: str          # "" when the database had no prediction
    horizon: int
    deadline: float
    sent_at: float               # when the question went out
    retried: bool = False
    clean: bool = False          # RECALL_* only: no control touched since the recall
    @property foreground: bool   # phase in FOREGROUND

class ExpiryAction(Enum): RETRY, GIVE_UP

@dataclass(frozen=True)
class Expiry:
    action: ExpiryAction
    phase: Phase                 # the phase the wait was in; gone by now on GIVE_UP
    deadline: float              # the deadline that passed — not `now`
    foreground: bool             # whether anybody was watching
    reason: str

class Conversation:
    mode: Mode
    def recall_sent(self, slot, predicted_name: str, horizon: int, now: float) -> None
    def resync_sent(self, foreground: bool, horizon: int, now: float) -> None
    def note_user_send(self) -> None
    def scan_started(self) -> None
    def scan_finished(self) -> None
    def device_lost(self) -> None
    def admit(self, dump, capture: CaptureInfo, now: float) -> Decision
    def check_deadline(self, now: float) -> Expiry | None
    @staticmethod facets_for(dump) -> Facet
    @property phase: Phase            # IDLE when nothing is outstanding
    @property wait: Wait | None       # the engine needs the deadline and the slot
    @property reading: bool           # the READING DEVICE indicator, derived
    @property last_applied_at: float  # the storm limiter's clock
    def take_dropped(self) -> int     # for the `storm-report` task
```

Mode and Phase are separate axes because they answer separate questions. Mode is
*who owns the instrument*; Phase is *what we are waiting for*. v1 conflates them
— `self._scanner is not None` is checked in five places, three of which are
really asking "may I transmit" and two of which are really asking "may I apply".

`RECALL_SENT` and `RECALL_ANNOUNCED` are two phases rather than one because the
announcement is a real event with a real consequence: it carries the name, so
the name facet may be applied, and it carries nothing else, so the reading
indicator must stay lit across the gap. v1 gets this right by testing
`substantive` at `midi_link.py:678` and it is worth making structural, because
the failure it prevents — the announcement spending `_wanted` and leaving the
config subject to the 2 s rate limit — cost the panel ten seconds of lag and
took two attempts to diagnose.

**`Wait.sent_at` is not decoration.** A deadline says when to stop waiting and
cannot say how long the panel has been showing the wrong thing, which is what
every complaint about this path is really about: `at +1.42s` is the number
`CLAUDE.md`'s worked example for diagnosing a lagging preset change is read off,
and it is on every line `admit` produces. v1 keeps a `_recalled_at` for exactly
that (`midi_link.py:95`) — a different field from the recall gate's
`_recalled_at` (`osmose.py:84`), which the §4.5 table below sends to
`Driver.recall_gate`.

**`EXPIRED` is deliberately not a phase.** Expiry is a *transition*:
`check_deadline` either leaves the wait running on a fresh deadline or returns
the machine to `IDLE`, and what expired travels out as an `Expiry` rather than
staying behind as a state. A resting "expired" state is a state that can be
entered and then not left, which is precisely the failure the backstop exists to
prevent — an indicator that lies once is not believed again
(`midi_link.py:63-73`). The `Expiry` carries the deadline that *passed* rather
than `now`, because a log line should say when the promise was made and not how
late the reader happens to be; and it carries `foreground`, because whether
anybody was watching is what decides whether the engine says anything at all
(§4.7).

### 4.2 The verdict

```python
class Verdict(Enum): APPLY, DISCARD_LEFTOVER, DISCARD_STORM, DISCARD_SCAN
class Facet(Flag):   NONE, NAME, VALUES, LABELS, INFO, SLIDER, RIBBON, PATCH

@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    facets: Facet                     # Facet.NONE unless APPLY
    ends_wait: bool                   # NOT "the indicator goes out"; see §4.7
    record: RecordInstruction | None  # None unless this dump is a statement
    reason: str                       # the pre-formatted one-line debug log

@dataclass(frozen=True)                          # lives in core/observations.py
class RecordInstruction:
    source: Source                    # §5.2's authority is keyed on it; see §5.6.2
    slot: tuple[int, int] | None      # known only when this dump answers our own recall
    clean: bool                       # snapshot-worthy: "as it LOADS"
```

`reason` is a field rather than something the caller composes because the debug
line at `midi_link.py:620-631` is the single most useful diagnostic in the
project — it is what turns "why did the panel do that" into one line — and its
content is entirely determined by the decision. Building it where the decision
is made means it cannot drift from the decision, and it means a test can assert
on the sentence a user would read.

**A record is emitted only for a substantive APPLY that names a preset**, and
that is a safety rule rather than an economy. §5.2 grants `RECALL_ANSWER`
*overwrite* authority, on the reasoning that it is the device's fresh and
complete account of a known preset — so if the announcement's APPLY also
produced a `RecordInstruction`, its source would be `RECALL_ANSWER`, and a
twenty-message burst carrying a name and nothing else would blank the six macro
labels, the author and the tags **in the database**. That is the "a dump is a
PARTIAL statement" trap one layer down, where it survives a restart. Nothing is
lost by waiting for the config: it lands ~1.4 s later and says everything the
announcement did. So the source is `RECALL_ANSWER` only when the dump is
substantive *and* ends a `RECALL_*` wait; everything else that says anything at
all is `FRONT_PANEL`, with no slot and `clean=False` (§4.3).

**v1 is immune to that only by accident, and it has the other half of the same
mistake.** Its `observe()` enriches unconditionally and has no overwrite path at
all, so an announcement filing a row costs it nothing — but the announcement
*did* spend the recall context in `_remember`, taking `_recalled` and
`_clean_recall` for itself, writing its own 171-byte snapshot over the good one
and leaving the real config to arrive with no address and nothing to keep. Every
recall the surface sent degraded one preset's cache, while a scan through its own
path filled it correctly: ordinary use undid the scan. It is fixed on main by
passing `substantive` *into* `_remember` rather than recomputing it there
(`midi_link.py:765-818`), which is the same remedy as this one — whatever decides
that a dump is a complete statement decides it once, and everything that acts on
"this dump is the preset's state" reads that one answer.

`Facet` and the staleness facets are **related but not the same set**. `Facet`
says what a dump is permitted to overwrite (seven members); `Stale`'s five say
what the panel must hide while it does not know. `SLIDER` and `PATCH` appear in
one and not the other because they have no independent stale rendering — the
slider link rides on the values, and the patch detail is a modal that is shut.

### 4.3 The transition table

Questions going out, and the things that happen to a wait:

```
any phase        --recall_sent-->        RECALL_SENT   wait armed: slot, predicted name, horizon,
                                                       deadline, sent_at; retried=False, clean=True
any phase        --resync_sent(fg)-->    RESYNC_SENT   wait armed, replacing any outstanding one:
                                                       no slot, no predicted name, clean=False
IDLE             --resync_sent(bg)-->    POLL_SENT     the same wait as the row above, and it never
                                                       lights the indicator
any wait         --resync_sent(bg)-->    (no change)   refused, and said out loud
any wait         --note_user_send-->     (no change)   clean=False
any phase        --scan_started-->       IDLE          mode=SCANNING; the wait goes with it
any phase        --scan_finished-->      (no change)   mode=NORMAL; no wait is touched
any phase        --device_lost-->        IDLE          the mode is left alone
```

Admitting one dump. `admit` asks these four questions in this order, and the
order is load-bearing: scan ownership outranks everything; provenance is
certain, so it is settled before anything derived from the dump's contents; the
storm limiter is asked only about dumps that would otherwise be applied.

```
1. SCANNING          --admit: anything-->                        (no change) DISCARD_SCAN
2. any wait          --admit: capture.id <= horizon
                        AND does NOT name the predicted preset--> (no change) DISCARD_LEFTOVER
3. IDLE / POLL_SENT  --admit: substantive, and less than STORM_WINDOW_S
                        since the last substantive APPLY-->       (no change) DISCARD_STORM, dropped += 1
4. anything else                                                              APPLY, facets_for(dump)
```

Clause 3's left column is the whole of the exemption: the limiter is skipped
while a **foreground** wait is outstanding, and `IDLE` and `POLL_SENT` are the
phases where none is (§4.5).

...and what an APPLY does. `substantive` is `CON_TEXT` or `MAT_POKE` in
`streams_seen`; "as predicted" means the dump's name matches `predicted_name`,
or there was no prediction to match:

```
RECALL_SENT      --announcement, as predicted-->  RECALL_ANNOUNCED  ends_wait=False, record=None
RECALL_ANNOUNCED --announcement, as predicted-->  (no change)       ends_wait=False, record=None
RECALL_*         --announcement naming someone else-->
                                                  (no change)       ends_wait=False, record=None
RECALL_*         --substantive, as predicted-->   IDLE              ends_wait=True,
                                                                    record=(RECALL_ANSWER, slot, clean)
RECALL_*         --substantive naming someone else-->
                                                  (no change)       ends_wait=False,
                                                                    record=(FRONT_PANEL, None, False)
RESYNC_SENT /
POLL_SENT        --announcement-->                (no change)       ends_wait=False, record=None
RESYNC_SENT /
POLL_SENT        --substantive-->                 IDLE              ends_wait=True,
                                                                    record=(FRONT_PANEL, None, False)
IDLE             --announcement-->                (no change)       ends_wait=False, record=None
IDLE             --substantive-->                 (no change)       ends_wait=False,
                                                                    record=(FRONT_PANEL, None, False)
```

A substantive APPLY moves the storm limiter's clock, whichever row it took; a
discard never does. A dump that names nothing carries no record at all, whatever
else it did — `record` is the store's business and a nameless dump is not a
statement about a preset.

The backstop:

```
any foreground wait  --check_deadline, !retried-->  same phase   retried=True, deadline reset from now,
                                                                Expiry(RETRY, foreground=True)
any foreground wait  --check_deadline, retried-->   IDLE         Expiry(GIVE_UP, foreground=True)
POLL_SENT            --check_deadline-->            IDLE         Expiry(GIVE_UP, foreground=False)
```

Several rows carry reasoning that is not obvious from the table:

**`any phase --recall_sent--> RECALL_SENT`.** Changing your mind must stay
possible, and `select_preset` already treats a second recall as replacing the
first rather than being blocked by it (`osmose.py:236-240`). The horizon rises,
which retroactively converts the first recall's answer into a leftover. This is
the double-tap case, and in v2 it is not a case at all — it is what the general
rule already does. A foreground resync replaces an outstanding wait for the same
reason: the question somebody is watching is the newest one they asked.

**`any wait --resync_sent(bg)--> (no change)`.** The idle poll's own predicate
requires `phase is IDLE` (§4.7), so the engine cannot reach this — and if it ever
does, the foreground wait is the one somebody is watching and it keeps the
machine. It is refused with a warning rather than silently, because a poll that
quietly did nothing is exactly the shape of write-that-looks-like-it-happened
this project keeps finding.

**`any phase --scan_started--> IDLE`, and the outstanding wait goes with it.**
In `SCANNING` every dump is `DISCARD_SCAN`, so a wait that survived into a scan
is a wait nothing can answer: it would hold the reading indicator lit for the
twenty minutes the panel spends showing scan progress, and then expire into a
retry for a question nobody remembers asking. v1 reaches the same place by
omission — it leaves the wait armed and simply does not call `_expire_sync` while
scanning (`midi_link.py:1080-1088`).

**`any phase --device_lost--> IDLE`, and the mode is left alone.** Nothing
outstanding can be answered by an instrument that is not there, and an indicator
that lies once is not believed again. The mode is untouched because `SCANNING`
is set in one place and cleared in one — a cable pulled mid-scan ends the scan
through the scanner, not through here. One thing is deliberately lost: v1's
`_end_sync` ends the wait but keeps `_wanted`, on the reasoning that the user did
ask and whatever arrives when the instrument comes back is still the thing they
asked for (`midi_link.py:266-278`). With the exemption derived from the wait
rather than stored beside it, clearing one necessarily clears the other. It is
worth nothing in practice — the storm window is 2 s, and a disconnect and
reconnect is a second of hotplug poll plus a 1.4 s dump — but it is a difference,
and a difference is better recorded than discovered.

**`RECALL_* --admit: substantive naming someone else--> APPLY, ends_wait=False`.**
The device wins. If somebody turned the encoder on the instrument while our
recall was in flight, what is loaded now is what the device says is loaded, and
refusing to show it would be a panel insisting on a preset that is not playing.
But the *wait* is not over, because what we asked for has not arrived. v1's
`_answers_the_wait` (`midi_link.py:331`) has exactly this shape and it is
preserved without change. It is filed as a `FRONT_PANEL` observation with no
slot: it is emphatically not the preset that lives in the slot we recalled, and a
record that carried that address would put the wrong name in it. An
**announcement** naming someone else is the same rule with less to say — applied
for its name, filing nothing, and not advancing the phase, because our recall has
not been announced yet.

**`POLL_SENT --admit: substantive--> IDLE`, subject to the storm limiter.** The
poll is background. Nobody is watching for its answer, so it has no exemption
from the limiter. Its wait does end — `ends_wait` is true — while the reading
indicator does not move, because it was never lit; those are two different
questions and §4.7 keeps them apart.

**`SCANNING --admit: anything--> DISCARD_SCAN`.** Every one of a scan's 640
recalls makes the device volunteer a dump nobody asked for. Applying them
repainted the surface 640 times and armed the rate limiter against the dumps the
scanner *was* waiting for (`midi_link.py:539-549`). The scanner reads what it
asked for through its own path, so nothing is lost.

**`any foreground wait --check_deadline--> Expiry(RETRY)`, and no background one
ever retries.** A dump is the only thing that can correct the surface, so a wait
somebody is watching is worth one more ask. The idle poll is not: its own
ten-second period *is* its retry, and a second mechanism doing that job on an
eight-second clock is two schedules for one thing — and a `SyncExpired` off the
back of it would be the surface complaining about something nobody asked for. So
a background wait goes straight to `GIVE_UP`, and `Expiry.foreground` is what
tells the engine whether to emit anything at all (§7).

**A refused re-ask does not shorten the wait, and that is a deliberate
divergence.** v1 contradicts itself on this point. `_expire_sync` gives up at
once when `request_state` declines (`midi_link.py:302-315`), reading a refusal as
"nothing is coming"; `resync`'s own comment says a refusal is *not* always that,
and names the common case — `collecting`, a dump already in flight, which is
precisely the dump the user wanted (`midi_link.py:514-531`). v2 resolves it in
favour of `resync`: `RETRY` always resets the deadline, and the one refusal that
really does mean nothing is coming — no device — arrives as `device_lost()`,
which clears the wait immediately. The conversation is pure besides, so it does
not know whether the engine's request was accepted and could not implement v1's
version if it wanted to. The cost is that in the rare refused-because-collecting
case v2 waits a second `SYNC_PATIENCE_S` where v1 gave up at once, with the
reading indicator lit for eight more seconds while a dump is on its way — which
is what the indicator is for.

### 4.4 Facet derivation is the "a dump is partial" doctrine, in one function

| facet | condition |
|---|---|
| `NAME` | `dump.preset_name` is non-empty **after stripping** |
| `LABELS` \| `INFO` | `Stream.CON_TEXT in dump.streams_seen` |
| `SLIDER` | `Stream.MAT_POKE in dump.streams_seen` |
| `VALUES` | always — `apply` merges, and `values_from_dump` only reports what it saw |
| `RIBBON` \| `PATCH` | **substantive** (`CON_TEXT` or `MAT_POKE` present) |

`substantive` is the same predicate v1 computes at `midi_link.py:614`, and it
carries the same two jobs: it decides whether the wait may end, and it is the
only thing that arms the storm limiter.

The stripping in the `NAME` row is not pedantry — it is the same test the other
two readers of a preset name already apply. `observation_from_dump` refuses a
dump whose stripped name is empty, and `Wait.names_the_awaited` compares stripped
and lowercased, so a dump carrying three spaces answers no wait and files no
record. Permitting it to overwrite the name would blank the panel's name on the
strength of a dump nothing else in the machine believes.

**`RIBBON` and `PATCH` are guarded on `substantive` and never on
`dump.cells`.** This is the subtlest rule in the project and it is worth
restating in full, because reading it wrong produces code that looks right. The
EaganMatrix's patch points do not travel in a stream at all — they arrive as
bare channel-16 CCs, `ccRow` (40) and `ccCol` (41) acting as a *cursor* that
persists between messages, with `ccMatVal` (44) committing the cell they point
at. So `streams_seen` can never speak for them and there is no `told_cells` to
test. Guarding on `dump.cells` instead reads perfectly and is wrong: a preset
whose matrix is genuinely **empty** would then never clear the badge, and would
wear the previous preset's insignia for as long as it is loaded. A dump that
carried the config is the authority on the patch *whether or not it found
anything in it* — no cells is a real answer, and it should be drawn as
sixty-one dark stripes. The 27-line comment at `midi_link.py:651-671` is carried
into this function.

The other half of the doctrine is why the guards exist at all. A preset change
sends **two** transmissions: a ~20-message announcement carrying only the name,
then the ~650-message config a second or two later. Twenty messages cannot hold
`s_ConText` — `sData` packs two 7-bit bytes each, and a ConText with six macro
labels, tags and an author runs past a hundred characters — so `labels_from_dump`
comes back empty for it. Applying an announcement whole wiped all six macro
names, the author, the tags and the mod-slider link, *and* armed the rate
limiter against the real config behind it, which was then dropped rather than
deferred. The panel waited for the idle poll: thirteen seconds.

### 4.5 How each v1 flag dies

| v1 | v2 |
|---|---|
| `_collecting` | `Collector.collecting` |
| `_recalling`, `_recalled_at` | `Driver.recall_gate` (unchanged in behaviour) — **but see below on who closes it** |
| `_leftover` | `capture.id <= wait.horizon` |
| `_wanted` | derived: a **foreground wait is outstanding**, spent by the transition to `IDLE` |
| `_applied_at`, `_dropped`, `_reported_at` | one clause in `admit` + the `storm-report` task |
| `_await_until`, `_retried` | `Wait.deadline`, `Wait.retried` |
| `_await_name` | `Wait.predicted_name` |
| `_recalled_at` (`midi_link.py:95`, the log's, not the gate's) | `Wait.sent_at` |
| `_clean_recall` | `Wait.clean`, cleared by `note_user_send()` |
| `_scanner is not None` | `Mode.SCANNING` |
| `Bridge._syncing` | `Conversation.reading`, derived from the phase; emitted as `SyncState` |
| `Bridge._browsing` | `engine.set_browsing()`, read by the idle-poll predicate |
| `Bridge._stale` | one `Stale` event per recall, from the engine's `supplied` set |

**Who closes the recall gate.** In v1 the receive half closes it: `_finish_collection`
clears `_recalling`, on the reasoning that the device has finished talking so the
surface may speak again. The v2 collector cannot do that — it is Qt-free,
clock-free, and knows nothing about sending, which is the whole point of it being
in `wire/`. **So the engine closes the gate on a non-`None` return from
`collector.tick()`**, and that line is a requirement of A6 rather than a detail.
The wall-clock backstop stays as it is: a device that goes quiet mid-load must
still release the gate, and the collector cannot be the thing that notices.

One consequence to carry deliberately. v1's quiet-close is *suppressed* while the
gate is closed — not by decision but as a side effect, because `tick()` returns
early on `recalling` before the quiet counter advances, so during a recall a
collection can only close on the ch16 terminator. v2's collector cannot see the
gate. In practice both bursts of a preset load carry a terminator, so the quiet
path is a backstop either way; an engine that wants v1's behaviour exactly does
not tick the collector while the gate is closed.

**And the collector has no clock, so somebody above it must own the never-answered
case.** A collection that has heard nothing never times out — carried verbatim
from v1, where a solicited capture the device never answers wedges the collector
and every later `request_dump` is refused until any message arrives, the CC 117
ping included. That is the trap-list rule *anything that waits on the instrument
needs a wall-clock backstop*, and this is one more thing that waits. It belongs to
the conversation's deadline machinery, not to `wire/` — but the decision needs
something to act *with*, which is `Collector.abandon()` (§3.1), called by the
engine's `sync-backstop` before it decides whether to ask again. Saying whose
problem it is without providing the lever is what left v1's retry a no-op.

Three of those need their reasoning stated.

**`_wanted` becomes derived.** It exists to keep a dump the user is waiting for
out of the rate limiter, and in v1 it is *spent by the dump that answers* — not
by the first dump of any kind (`midi_link.py:678-699`). Written down as a state
rather than as a memo, that is "a foreground wait is outstanding", which the
phase already knows, and the exemption is spent by the transition to `IDLE`. The
distinction from "a dump *ending* a foreground wait is exempt" is not academic:
a substantive dump naming somebody else does not end the wait, and it must still
be exempt, because it is what is actually loaded and the user is watching the
panel for it. Making the flag derived also removes the one way it could go wrong
— being spent by an announcement, which left the config behind it inside the 2 s
window with its exemption already gone.

**The storm limiter becomes one clause inside `admit`, armed only by a
substantive APPLY.** It exists because a device once got stuck and delivered 34
complete config dumps in 30 seconds; applying one ends in a full value reset,
which re-animates every control, so the panel flickered continuously and was
reported as a hardware fault (`midi_link.py:51-60`). An announcement must not
arm it — that is the thirteen-second bug — and in v2 it *cannot*, because the
arming is written once, next to the condition that decides `substantive`.

**`_clean_recall` becomes `Wait.clean`.** A cached snapshot has to mean *what
this preset loads as*, not *what it looked like last time somebody was in it*.
Otherwise the idle poll files somebody's half-hour-old tweak as the preset's own
state, the next recall paints that, and the device contradicts it 1.4 s later.
It is set by a recall, cleared by the first touch of any control
(`midi_link.py:1004`), and spent by the dump that answers — so exactly one dump
per recall can be kept. As a field on the `Wait` it is *structurally* scoped to
one recall, where as an object attribute it was scoped by hand.

### 4.6 Scan ownership is a mode

`Mode.SCANNING` is set in exactly one place, `engine.begin_scan`, and cleared in
exactly one, on the scanner reporting finished. From it, everything else
follows:

- **Tasks declare their allowed modes** (§6). The three v1 suppressions in
  `_on_flush` and `_on_pulse` become *tasks that do not fire*, which is not a
  suppression at all but an absence.
- **`DISCARD_SCAN`** handles the admission half.
- **`SCAN_LOCK`** is acquired in `begin_scan` and released on scanner-finished
  and in `engine.close()`. Nowhere else. v1 touches it at four sites, and a
  stale lock silently disables the idle poll for every future run
  (`midi_link.py:1128-1131`).

The lock still exists and still means what it meant: while it is held, something
else is driving the Osmose, and two clients interleaving `configToMidi` requests
corrupts both captures.

### 4.7 The idle poll is a typed background exchange

v1's idle poll shares `_apply_dump` with everything else and is distinguished
only by nobody having set `_wanted`. In v2 it has a phase of its own,
`POLL_SENT`, and four properties fall out of the type rather than out of care:

- **It can never end a foreground wait**, because a foreground wait is in a
  `RECALL_*` or `RESYNC_SENT` phase and a poll answer is admitted against
  `POLL_SENT`.
- **It can never light or clear the reading indicator.** The indicator means
  *this is NOT current yet*; putting it out early is worse than never lighting
  it. A poll is something the user did not ask for and should not see. Its wait
  still *ends* when the answer lands — `ends_wait` is true and the conversation
  returns to `IDLE` — because "the wait ended" and "the indicator goes out" are
  different questions. `Conversation.reading` is the sole authority on the
  second, and for a poll it is False before, during and after.
- **It never carries `clean=True`**, so it cannot file somebody's tweak as a
  preset's own state.
- **It cannot lose the race with a recall**, by the horizon.

Its preconditions become **one declared predicate**, rather than five early
returns scattered down `_on_idle_tick` (`midi_link.py:1047-1069`):

```
mode is NORMAL and phase is IDLE and not browsing
    and not collecting and not scan-locked
    and idle >= IDLE_POLL_AFTER_S
```

**And the poll needs a wall-clock backstop of its own, for a sharper reason than
the general rule gives.** `SYNC_PATIENCE_S` exists because an indicator that lies
once is not believed again — and a poll never lights the indicator, so that
reason does not reach it and a `POLL_SENT` left outstanding looks harmless. It is
not. The predicate above requires `phase is IDLE`, so a poll the device never
answers leaves the machine in `POLL_SENT` and **silently disables the idle poll
for the rest of the session**: a latch nobody clears, taking out the one
mechanism that keeps the panel current on front-panel edits, with nothing on
screen to say so. That is v1's stale `SCAN_LOCK` failure (§4.6) in a new place.
A solicited capture the device never answers wedges the collector besides
(§4.5). So `resync_sent` gives a background wait the same deadline as every
other, and expiring it needs no retry — returning to `IDLE` is the whole job.

**Browsing suppression becomes a command *into* the core.** v1 has `MidiLink`
reach into `Bridge.browsing` (`midi_link.py:1062`), which is the core reading
the UI — the one direction the layering is supposed to forbid. In v2 the view
state calls `engine.set_browsing(True)` and the core holds its own flag. The
behaviour is identical and the dependency points the right way.

Why it must exist at all: **only a preset load triggers a dump.** Front-panel
edits to FX, EQ and the rest are not announced — measured by before/after diff.
Following those needs polling, and a dump is ~620 messages, so it only runs once
the panel has been left alone. Re-reading mid-drag would fight the value being
dragged.

#### Two tiers, because a value is now cheap and everything else is not

**Answered on hardware 2026-07-31 (§10.1): a channel-2 delta of 64 is a no-op,
and the device echoes the parameter's absolute value back on channel 1.** Two
messages, for 25 of the surface's 35 parameters. So the poll splits in two:

| tier | the question | cost | cadence | what it is for |
|---|---|---|---|---|
| **sweep** | 25 × `driver.read(param)`, one per tick | 25 out, 25 back, over ~400 ms | `IDLE_SWEEP_PERIOD_S` — 10 s | the CC-addressable values |
| **dump** | `configToMidi`, as today | ~605 in, ~1.4 s | `IDLE_DUMP_PERIOD_S` — 120 s | everything else the device knows |

**v1's one `IDLE_POLL_PERIOD_S` becomes those two**, and the 10 s goes to the
sweep rather than to the dump because 10 s is the cadence the panel's
responsiveness was tuned at and the sweep is what now provides it.

Both tiers keep the single predicate above — `NORMAL`, `IDLE`, not browsing, not
collecting, not scan-locked, `IDLE_POLL_AFTER_S` of quiet — and they keep it for
the same reasons, every one of which applies to a read as much as to a dump.
**`not collecting` is the sharp one.** A read sent into an open collection puts a
channel-1 CC *inside somebody else's dump*: it resets the collector's quiet timer
and adds a message to a burst whose count is a diagnostic the log prints. And the
echo would be indistinguishable from the 86 channel-1 CCs a dump carries anyway,
so it must not be admitted as an answer either — **an echo arriving while
`collecting` belongs to the dump, not to a read.**

> **A5, building it: sharing the predicate is not enough to enforce that, and the
> thing that does is REGISTRATION ORDER.** Order within a tick is registration
> order, and on the tick where both tiers come due — every twelfth sweep at these
> periods, so not rare — the row that runs first wins. With `cc-sweep` first the
> read leaves, `idle-poll` then opens its capture, and the echo arrives ~2 ms
> later *inside* it: appended to somebody else's dump, decoded into its `ch1_cc`,
> and discarded with it if that dump turns out to be a leftover. The reply is
> lost and nothing says so — the exact failure the clause is written to prevent,
> arriving through the one door the clause cannot see. With **`idle-poll`
> registered first**, it opens the capture and the sweep's own `when` then reads
> `collecting` as true, so nothing is sent. The table in §6.2 is corrected to
> that order, and it is the whole of the mechanism.

**The sweep is paced, one read per tick, and not sent as a burst of 25.** At the
16 ms tick that spreads a whole sweep over 400 ms inside a 10 s period, so the
pacing is free — and the rate at which the device starts dropping echoes is one
of the things §10.1 lists as unmeasured. A burst would make that unknown
load-bearing for no gain. It also means a recall or a touch landing mid-sweep
stops the rest of it rather than racing 50 messages already on the wire: the
`when` predicate is re-evaluated per tick, and reads that never went out need no
cancelling.

> **A5, building it: "reads that never went out need no cancelling" is true of a
> RECALL and false of a TOUCH**, because a recall stops the whole sweep and a
> touch does not. `set_value` cancels that parameter's outstanding read, which is
> the rule below — but a sweep is paced over ~400 ms, so the commonest case is
> that the parameter has not been read *yet*: it is still in the queue, and a
> tick or two later the sweep asks the device about a value the user is in the
> middle of setting. So a touch **drops that parameter from the sweep in
> progress** as well as cancelling any read already out. Both halves are one
> rule and they are stated together in `Engine.set_value`.
>
> A per-parameter *timestamp* was tried first and rejected: "touched within
> `IDLE_POLL_AFTER_S`" against a shared predicate that already requires
> "idle for `IDLE_POLL_AFTER_S`" is two identical windows deciding the same
> instant, so which one wins depends on floating-point ordering. A rule beats a
> coin flip. `Engine._busy` therefore tests only `driver.pending`, and its
> docstring says plainly that `flush` is registered first so there is no
> reachable tick on which that is non-empty — it is what would still hold if the
> flush ever moved, and it is labelled as such rather than left to read as a live
> guard.

**The dump tier is retained rather than tolerated**, and §10.1 gives the
epistemic half of why. The mechanical half is what it carries and the sweep
cannot: the ten stream-20 pokes — FX algorithm, output stage, bend range, both
pedals, transpose, glide interval, voice priority and the two preserve flags —
have no channel-1 form at all, and neither do the name, the macro labels, the
control text, the tags, the ribbon or a single patch point. A front-panel edit to
any of those is visible **only** in a dump. 120 s is a starting number and lives
in `timing.py` beside the others so it can be moved on evidence; the only
constraint the design imposes is that it be much rarer than the sweep, since
that is the entire economy.

**Neither tier ever writes the database.** A sweep says what a parameter holds
*now*, which is precisely what a snapshot must not be: **a cached dump means "as
it LOADS", not "as it was last seen"**, or the poll files somebody's tweak as the
preset's own state and the next recall paints it. The dump tier already carries
`clean=False` (§4.2); the sweep emits no `RecordInstruction` at all, because it
is not a statement about a preset.

**A read answer is one value and never a facet.** It resolves to a
`ValuesChanged` carrying the single parameter that moved — the same event a
dump's values arrive on, which is what keeps the UI ignorant of where a value
came from. It touches no `Facet`, never lights or clears the reading indicator,
and cannot end a foreground wait, for the four reasons the list at the head of
this section gives.

> **A5: and therefore §7's event list gains NOTHING.** It is worth saying,
> because "the read needs an event" is the obvious first move and a `ValueAnswered`
> would undo the paragraph above by construction: a surface that can tell a read
> from a dump is a surface that will eventually treat them differently, and the
> whole economy depends on it not being able to. Thirteen events in, thirteen
> events out.

#### The connect canary — is the no-op still a no-op?

**Missing from this section as first written, and it is the thing that makes the
rest of it safe to ship.** The delta's neighbour is destructive: **0 is a WRITE**,
measured moving EQ tilt from 64 to 0. So consider the mechanism if the
measurement ever stops holding — a firmware update, a different unit, a different
`usb haken mode`. A sweep is then not a read at all. It is **twenty-five writes
every ten seconds, while nobody is touching anything**, with no gesture to
correlate them with and nothing on the panel that could say so. It presents as
*the macros drift*, which is not a bug report anybody can act on, and it is
discovered weeks later. Every other risk in §10.1 costs a stale value; this one
edits the instrument.

So the convention is **checked once per connection and reads FAIL CLOSED** —
off until the check passes, not on until it fails. `core/canary.py`, pure and
clock-free:

```
at connect:  read ONE parameter three times
             require all three echoes to agree with EACH OTHER
             and with the value a DUMP stated before any read went out
```

**Both halves of that comparison are load-bearing, and the second is the one that
is easy to leave out.** If the delta were taken as +64, the first read saturates
the value at 127 and the second and third agree with each other perfectly — so
"the echoes agree" alone *passes a device that is being written to on every
read*. Comparing against a value the device stated before any read went out is
what catches it, and it is why the baseline may not come from `Engine._values`,
which is a mixture of what the device said and what this app sent.

Four details the implementation settled:

- **The baseline is taken lazily**, off `_last_dump` at the moment the check
  starts, rather than pinned when the connection was made. It is the freshest
  statement the device has made, so it leaves the least room for a front-panel
  edit to have moved the value in between — a check that failed for *that* reason
  would disable reads over a coincidence.
- **Silence fails closed too**, after `ATTEMPTS = 6` reads. A device that does
  not answer is a device whose echo cannot be relied on, whatever the reason; the
  margin over `NEEDED = 3` is for an echo lost to a burst that opened between the
  read and the answer, which is a coincidence rather than evidence.
- **A failure that MOVED the value puts it back**, on channel 1, through the
  ordinary queue. `probe_relative.py` restores what it touches for exactly this
  reason. A failure that was merely *silent* does not: nothing is known to have
  moved, and writing on the strength of a silence is this project's own trap.
- **The canary's own echoes are not published.** When it passes they agree with
  the dump the surface was already seeded from, so publishing is a no-op; when it
  fails, the value would be the damage the probe itself did, drawn as though it
  were the preset's. A probe is not a poll.

The check runs through `Driver.read` and `PendingReads` like everything else, so
it is behind the recall gate and gets the same deadline — and the
one-read-per-CC refusal is what serialises the three, with no second mechanism.

#### `PendingReads` — a table, not phases

```python
@dataclass(frozen=True)
class PendingRead:
    param_id: str
    cc: int
    sent_at: float
    deadline: float

class Conversation:
    def read_sent(self, param_id: str, cc: int, now: float) -> bool
    def admit_echo(self, cc: int, collecting: bool) -> str | None
    def cancel_read(self, param_id: str) -> bool          # the user touched it
    def expire_reads(self, now: float) -> tuple[PendingRead, ...]
    reads: PendingReads                                   # len(), `in`, next_deadline
```

`admit_echo` returns the `param_id` the echo answers, or `None` — which covers
"no read outstanding for that CC", "it arrived inside a collection", and "the
user has since moved it".

> **A5, building it — three amendments to the signatures above.**
>
> `admit_echo` was written `(cc, value, collecting, now)` and consults neither
> `value` nor `now`. The caller already holds the value and has somewhere to put
> it; and the deadline is the backstop's business, since an echo that arrives is
> an answer *whenever* it arrives and being briefly late is no reason to discard
> the only cheap statement the device makes. Two parameters that exist to be
> ignored read as though a rule lives here that does not. **They are dropped.**
>
> `cancel_read` returns whether there was one, because the caller has to re-arm
> the backstop only when the table actually changed.
>
> **The table is also cleared by `scan_started()` and by `device_lost()`**, which
> this section did not say and which is the same decision the outstanding `Wait`
> already gets, one level down: an entry nothing can answer is exactly what the
> deadline exists to stop accumulating, and a scan is twenty minutes.

**Not new phases, for the reason that keeps Mode and Phase apart.** `Phase`
answers *what preset are we waiting to hear about*, and there is exactly one of
that at a time. A read is not a question about a preset, and twenty-five of them
can be outstanding at once; folding them into the enum would put two unrelated
state machines in one variable and make the transition table their product.

Four rules the table has to carry. Each is one of this project's existing traps
arriving somewhere new:

- **Keyed by `param_id`, correlated by CC.** `Dump.ch1_cc` is keyed by CC number,
  which is why twenty-five patch points once stacked on one key and why the
  extended macro banks still collapse last-wins. A table keyed by CC is that
  shape again. It happens to be unambiguous today — none of the 25 readable
  parameters is an extended macro, so no two of them share a CC — and keying by
  id makes it unambiguous by construction instead of by luck.
- **At most one read outstanding per CC.** A second no-op for a CC already
  awaiting an echo cannot be told from the first one's answer, so `read_sent`
  refuses rather than stacking, and returns False.
- **A touch cancels a read.** An echo answering a question asked *before* the
  user moved that control is stale by the time it lands, and applying it would
  drag the knob backwards under a finger. `driver.set(param)` cancels that
  parameter's pending read — `note_user_send()` at parameter granularity.
- **A read gets a deadline like everything else.** An echo that never arrives
  must not leave an entry outstanding for the session; that is the `POLL_SENT`
  latch above and the stale `SCAN_LOCK` before it, at a smaller scale. Expiry is
  dropping the entry and saying so in the log — there is nothing to retry, since
  the next sweep is ten seconds away.

  > **A5: and `READ_PATIENCE_S < IDLE_SWEEP_PERIOD_S` is not sufficient to make
  > that true.** *Backstops run LAST within a tick* (§6.1) — everything that
  > could still legitimately answer runs before anything gives up — so on the
  > tick where a new sweep starts, the previous sweep's entries are **still in
  > the table** however stale they are, and the first parameter's read is refused
  > as a duplicate of one that expired ten seconds ago. One parameter, off the
  > poll, once per period, with nothing anywhere saying so. Ordering it the other
  > way is not an option: deadlines-last is what lets a dump arriving on this
  > very frame be applied before the wait for it is abandoned. So **a new sweep
  > expires the table itself**, through the same `_reads_expired` the backstop
  > calls. That is not a second schedule — nothing there decides a deadline; it
  > runs the same expiry a moment earlier because the sweep is about to need the
  > table. The general lesson is worth the sentence: *anything that re-asks on a
  > periodic must clear its own predecessor, because the backstop that would have
  > done it runs after.*

A read is also the first thing this design transmits that is neither a dump
request nor a user value, and it gets no exemption for being small: it goes out
through `Driver.read()` and therefore through the recall gate and the router like
everything else (§7.2). **Nothing may be transmitted while a preset change is
underway.**

---

## 5. The store

`store/presets.py` keeps v1's shape — SQLAlchemy over SQLite, one row per slot,
Alembic migrate-on-open — and replaces the two write paths with one.

### 5.1 One observation, one write

```python
class Source(Enum): SCAN, RECALL_ANSWER, FRONT_PANEL, IMPORT

@dataclass(frozen=True)
class Observation:
    source: Source
    name: str | None                 # None + slot => "scanned, holds nothing"
    slot: tuple[int, int] | None     # None => addressless (dumps are addressless)
    author: str = ""
    tags: tuple[str, ...] = ()
    macros: tuple[str, ...] = ()
    slider_macro: int | None = None
    favourite: bool | None = None    # only IMPORT ever sets it
    snapshot: dict | None = None     # only when RecordInstruction.clean

class PresetStore:
    def record(self, obs: Observation) -> RecordResult
```

`observation_from_dump(dump, instruction) -> Observation` lives in
`core/observations.py` and is the **single** dump→record mapping. v1 has two —
`Scanner._entry` (`scanner.py:294`) and `MidiLink._remember`
(`midi_link.py:759`) — which parse the same control text into the same six
fields and have already diverged: only the second one is guarded on
`_clean_recall`, so a scan's snapshot is always kept and a play-through's is
kept only sometimes. Both behaviours are correct; the fact that they are
expressed in two functions is what makes the next divergence invisible.

`observe_and_save` (`presets.py:536`) and its per-call
`PresetDatabase.load()` are **deleted**. The engine owns one handle and hands it
to the scanner. v1's own investigation into this (`midi_link.py:459-487`) is
carried as a fact rather than re-run: **a held `PresetDatabase` is as fresh as a
reopened one.** An `Engine` is a connection pool, not a snapshot; each session
opens its own transaction and sees whatever is committed at that instant. It was
proved against a second process writing the same file and it is pinned by a
test. Reopening per recall cost 1.8 ms — 0.7 ms of it Alembic checking whether a
migration was due — on the path where a finger has just landed on a preset.

The one thing the old shape got right for free is kept: **a store that could not
be opened is retried rather than being written off for the session.** The
transient reasons it fails — a lock, an SD card still settling after a boot —
are exactly the ones that pass on the second attempt.

### 5.2 The identity rule

Ordered, in `record()`'s docstring, and pinned by tests:

1. **Slot given → the row IS the slot.** Upsert by `(bank, program)`. Then merge
   the at-most-one addressless row with equal `lower(name)`: `favourite` is
   OR-ed across, and the addressless row is deleted.
2. **Slot absent → match by name**, placed rows first. Two banks legitimately
   share names, so a placed match is *enriched*, never re-addressed. With no
   placed match, the unique addressless row; failing that, a new addressless
   insert.

Authority by source:

| source | behaviour |
|---|---|
| `SCAN`, `RECALL_ANSWER` | **overwrite** — the device's fresh, complete account of the preset |
| `FRONT_PANEL`, `IMPORT` | **enrich** — never overwrite something with nothing |

That first row is why §4.2 files no record for an announcement. A ~20-message
burst carries a name and nothing else, and it arrives in answer to our own
recall — so a record built from it would land here as `RECALL_ANSWER` and blank
the macro labels, the author and the tags with the completeness of a statement it
never made. Only a substantive dump is ever given this authority.

`favourite` moves only on `IMPORT` or an explicit user command; it is ours, not
the device's, and a rescan of a slot must not clear a star the owner put there.
The Haken protocol has no favourite flag in any form, and the Osmose's own
starred presets live in its browser where nothing can read them.

`snapshot` is written only when present **and different**. A JSON restore
carries no snapshots — `Observation.snapshot` is `None` — so it cannot blank the
cache **by type**, where v1 achieves the same thing with a
`if "snapshot" in data` guard inside `_upsert` (`presets.py:350`). That guard is
correct and load-bearing and completely invisible: it is the only thing standing
between `import_json` and blanking every cached dump in the database, from the
very file that exists to protect it. A `None` field says the same thing where a
reader will see it.

### 5.3 Why `_absorb_unplaced` becomes impossible

```sql
CREATE UNIQUE INDEX uq_addressless_name ON presets (lower(name)) WHERE bank IS NULL;
```

A partial unique index caps addressless rows at **one per name, ever**. The
merge in rule 1 is then a deterministic ≤1-row operation performed *inside* the
write, rather than a repair performed after it.

v1's `_absorb_unplaced` (`presets.py:357`) is a good function solving the wrong
problem. `UniqueConstraint(bank, program)` cannot help, because SQLite holds
every `(NULL, NULL)` to be distinct, so there is no ceiling on how many
addressless copies accumulate. 61 of the Pi's 670 presets reached exactly that
state; `ordered()` sorts unplaced last, so they collected at the bottom of the
browser where the delegate greys them out for having no address — and because
the current preset is marked by NAME, loading one lit up both copies at once.

Only the **addressless** copy is ever absorbed. Two *placed* rows sharing a name
are two real presets: the factory and expansion banks genuinely overlap, and
merging those once lost one of them.

### 5.4 Carried unchanged

- **The snapshot stays out of `_comparable()`, out of `Row`, and out of the
  export.** `changed` triggers a full reload of a several-hundred-item model, so
  it must mean "something the browser *displays* is different"; `Row` reaches Qt
  hundreds at a time and a ~4.3 KB blob on each would put megabytes into a model
  that shows none of it; and the export exists to be read by eye.
- **The `changed` vs `fresh` distinction.** A snapshot is written but is not a
  change. The idle poll delivers a fresh dump every ten seconds whose values
  drift constantly; folding that into `changed` would rebuild the whole preset
  model every ten seconds for a difference nobody can see. The commit still has
  to happen.
- **NULL `name` means "scanned and holds nothing"**, which is what stops a
  resumed scan retrying every gap forever. NULL `bank`/`program` means a preset
  learned from a dump whose address is unknown.
- **`preset_database.json` is the export and it is what git tracks.** SQLite is
  a good store and a poor diff, and this data has needed reading by eye: a scan
  writing one preset into 371 slots was obvious at a glance in JSON and would
  not have been in a binary file.
- **JSON has no integer keys and no tuple keys.** `matrix`, `formula`, `ch1_cc`
  and `ch16_cc` are keyed by int and come back as `{"40": 107}`; a patch point is
  keyed `(row, col)` and `json.dumps` turns that into the string `"[13, 13]"`
  without complaint. Neither raises — every reader simply finds nothing and
  reports the dump as having said nothing. `dump_from_snapshot` coerces both,
  cells are stored as `"13,13"`, and tests assert it.

### 5.5 Migration

Alembic is kept, and so is migrate-on-open with its three field states —
nothing there runs every revision, tables-but-no-`alembic_version` is *stamped*
at the baseline so hundreds of slots of audible scanning are never rebuilt, and
already-at-head costs one SELECT. Failure degrades to read-only rather than
stopping the surface from starting.

**v1's revision chain is copied whole**, `0001` through `0004`, so the Pi's
existing `alembic_version` continues with no stamp and no manual step. Then two
revisions are appended:

- **`0005_collapse_addressless`** — merge favourites into the placed row, keep
  one addressless row per name, and delete any addressless row whose name a
  placed row already holds.
- **`0006_unique_addressless_name`** — create the partial unique index. Safe
  only after `0005`, which is why they are two revisions and not one.

**A copy of the real Pi database becomes a test fixture.** The migration that
matters is the one that runs on 670 rows with 61 known duplicates, not the one
that runs on an empty file. `tests/test_migrations.py` grows a case that
upgrades that copy and diffs its JSON export against the pre-migration export:
the diff must be empty except for the collapsed duplicates.

Note also `alembic revision --autogenerate` emits `nullable=False` with no
server default, which SQLite refuses on a table that already has rows — every
hand-written revision in the chain exists partly because of that.

### 5.6 Corrections, from building it (A3)

Eight things this section got wrong or left unsaid. They are recorded here
rather than in a commit message because §5 is what the next person reads.

**1. The class is `PresetDatabase`, not `PresetStore`.** §5.1's signature block
renames it in passing. A1 carried the v1 name across verbatim, `load()` is
spelled that way at every call site and in both conftests, and renaming it is
not part of giving the store one write path. Read `PresetStore` as
`PresetDatabase` throughout.

**2. `RecordInstruction` needs a `source`.** §4.2 gave it `slot` and `clean`
only, on the reasoning that `slot` is known exactly when the dump answers our
own recall. That is true of the two dump paths and it cannot tell either of them
from a SCAN — and §5.2's authority table is keyed on the source, so the source
has to travel. Deriving it from `slot is None` would file all 640 of a scan's
answers as `RECALL_ANSWER`: identical in authority today, and a lie in the log
the first time anybody reads one. The dataclass lives in `core/observations.py`
so that the mapping and its instruction are one file, and
`core/conversation.py` imports it from there rather than declaring a second one.
§4.2 now carries the field, and the rule about which source a dump earns.

**3. `RecordResult` is `(row, changed, fresh, absorbed)`.** §5.1 names the type
and never says what is in it. `row` is `None` for an observation about no
preset; `changed` and `fresh` are §5.4's distinction; `absorbed` counts the
addressless rows the write merged away, which is what a test can assert the
identity rule on without reading the table.

**4. An EMPTY-SLOT statement outranks the source's authority.** §5.2 says
`IMPORT` enriches and never overwrites something with nothing, and a JSON
export's `empty` list is precisely a list of nothings. But "this slot was
scanned and holds nothing" is a positive fact rather than an absence — it is
what stops a resumed scan retrying every gap for ever — so a record with a slot
and no name blanks the row whatever source it came from. v1's `_upsert` did the
same; the rule as written in §5.2 would have quietly stopped a restore
restoring the gaps.

**5. `favourite` is refused at construction, not ignored at the write.** §5.1's
comment says "only IMPORT ever sets it", which describes what the callers do
rather than what the type permits. `Observation.__post_init__` raises on a
`favourite` from any other source. Silently dropping the field would be this
project's signature failure — a write that looks like it happened — and the
whole point of the star is that the device has no copy of it to re-read.

**6. A MOVED STAR MUST COUNT AS `changed`, or it is never committed.** This one
is a live trap and it bit during A3. `_comparable()` deliberately leaves
`favourite` out, so that a dump saying nothing about it cannot look like a
change worth writing — and `record()` commits only when something changed. A
star-only write therefore compares equal to itself, skips the commit, and is
thrown away with the session. `record()` asks about `favourite` separately, on
top of `_comparable()`. Two things can move it: an `IMPORT`, and rule 1's merge
rescuing one off a row about to be deleted. Both are real and both must land.

**7. `import_json` commits per row, not once for the file.** §5.1 does not say,
and v1 wrapped the whole file in one session. Going through `record()` makes it
one transaction per entry, which is slower on an SD card and is the right
trade: an import that fails halfway keeps what it got, and the store's stated
discipline is that there is no write-the-whole-thing operation.

**8. `--autogenerate` IS BLIND TO THE INDEX, so §5.5's drift guard does not
cover it.** SQLAlchemy's SQLite dialect cannot reflect an expression-based
index; `compare_metadata` skips `uq_addressless_name` on *both* sides and
reports no difference whether or not it exists. `test_the_migrations_build_
exactly_what_the_model_declares` would pass with 0006 deleted.
`test_the_partial_unique_index_is_there_afterwards` reads `sqlite_master`
instead, and that is the only thing asserting the index at all.

And one correction to §5.5's fixture plan: **no copy of the Pi's database is
reachable from a development machine.** What is in the repository is a 592-row
export-shaped database with no addressless rows at all, and a 30-row file that
is residue from test runs predating the conftest redirect — which does carry
the shape, including three rows named `lonely` and four named `zzz unplaced`.
Both were migrated as the A3 gate and both came through with an empty diff
(7 duplicates collapsed in the second, nothing else altered). The suite's own
gate builds the Pi's arithmetic — 670 rows, 61 addressless duplicates in three
kinds — because a fixture that can be read is worth more than a binary blob
that has to be shipped.

---

## 6. Scheduling and time

### 6.1 The scheduler

```python
@dataclass
class Task:
    name: str
    fire: Callable[[float], None]
    period_s: float | None = None
    at: float | None = None                   # a backstop IS a Task
    modes: frozenset[Mode] = frozenset({Mode.NORMAL})
    when: Callable[[], bool] = lambda: True

class Scheduler:
    def add(self, task) -> None
    def arm(self, name: str, at: float) -> None
    def disarm(self, name: str) -> None
    def defer(self, name: str, fn) -> None    # next tick, coalesced by name
    def tick(self, now: float, mode: Mode) -> None
```

Two design points. **A backstop is a `Task`** with an `at` instead of a
`period_s` — v1 has three of them (`SYNC_PATIENCE_S`, `RECALL_SILENCE_S`, the
scanner's `TIMEOUT`) expressed three different ways, as a deadline field, a
timestamp comparison and a deadline field again. And **`modes` is declarative**,
so "a scan owns the instrument" stops being five suppressions and becomes a
column in a table.

Four properties of `tick()` that a later reader would otherwise be entitled to
"simplify", each of which is load-bearing:

**Order within a tick is deferrals, then periodics, then deadlines**, in
registration order inside each group. Deadlines last is the half that matters:
v1 runs `_expire_sync` *after* the inbound poll on purpose (`midi_link.py:
1085-1088`, "so a dump that arrived on this very tick is applied before the wait
for it is abandoned"). A backstop is the last resort, so everything that could
still legitimately answer runs before anything gives up. Registration order —
not alphabetical, not by deadline — because it is the order the engine wrote
down in one place, and it does not permute when somebody renames a task. One
tick is one instant: every task sees the same `now`.

**A periodic fires at most once per tick and never pays back a debt.**
`next_due = now + period`, not `due + period`, with the advance *before* the
eligibility test so a suppressed occurrence is lost rather than banked. Every
periodic here is a poll and a poll only wants the latest answer — three flushes
in one tick send what one sends, and three idle polls ask for three
~650-message dumps back to back, which is the storm the limiter exists for.
This is the clock-pulse trap generalised: a timer that catches up by firing
forty at once is worse than one that missed them.

**A deadline is the deliberate exception to that.** One that comes due while its
task is ineligible — wrong mode, `when` false — is **held, not dropped**, and
fires on the first eligible tick after. The backlog is bounded at exactly one,
because a deadline that fires is disarmed. Dropping a backstop silently is how
an indicator comes to lie for the rest of the session, which is the failure the
backstops exist to prevent.

**A task that raises does not take the rest of the tick with it**, and keeps its
cadence. v1 got that isolation for free by having five separate QTimers;
consolidating into one loop is exactly where it is lost, silently, the first
time something throws. The scheduler catches, logs the traceback with the task's
name, and continues. A `when` predicate that raises is treated as false.

### 6.2 The task table

| task | cadence | modes | v1 |
|---|---|---|---|
| `flush` | every tick | NORMAL | `device.tick()` inside `_on_flush` (`midi_link.py:1082`) |
| `inbound` | every tick | NORMAL, SCANNING | `router.poll()` inside `_on_flush` (`midi_link.py:1118`) |
| `hotplug` | 1 s | NORMAL, SCANNING | `_on_scan` (`midi_link.py:1103`) |
| `idle-poll` | `IDLE_DUMP_PERIOD_S` (120 s) + a `when` predicate (see below) | NORMAL | `_on_idle_tick` + `_idle.stop()`/`start()` (`midi_link.py:832, 871, 1047`) |
| `cc-sweep` | every tick + the same `when` predicate; starts a sweep every `IDLE_SWEEP_PERIOD_S` (10 s) and emits one read per tick until the 25 are out | NORMAL | — new: the cheap tier of the poll (§4.7) |
| `sync-backstop` | armed by recall/resync | NORMAL | `SYNC_PATIENCE_S` / `_expire_sync` (`midi_link.py:280`) |
| `read-backstop` | armed while any read is outstanding | NORMAL | — new: `PendingReads` expiry (§4.7) |
| `recall-gate-backstop` | armed by `select_preset` | NORMAL, SCANNING | `RECALL_SILENCE_S` (`osmose.py:67, 137`) |
| `scan-pump` | every tick | SCANNING | `_pump_scan` (`midi_link.py:854`) |
| `storm-report` | 10 s | NORMAL | `DROP_REPORT_MS` (`midi_link.py:747-753`) |
| `patch-build` | `defer()` | — | the 0 ms `_patch_later` QTimer (`midi_link.py:127-130, 438`) |

**`flush` and `inbound` are two rows because their modes differ**, where v1 does
both inside `_on_flush` behind one `if not scanning`. A scan holds the outbound
queue and still needs the wire drained every frame — the scanner is waiting on a
dump — so one row would have to run in both modes with a suppression inside it,
which is precisely what the modes column exists to abolish. Outbound goes first,
exactly as v1 has it.

**"Every tick" is `TICK_S / 2` and not `TICK_S`.** The rows that say so are
registered with `EVERY_TICK_S`, because Qt's default coarse timer is allowed
to fire up to 5 % early: a period of exactly one tick then occasionally finds
itself not yet due, skips that frame and doubles the flush latency for it. Half
a tick is a period the tick cannot outrun in either direction, and it costs
nothing — a periodic fires at most once per tick whatever its period, so halving
it buys punctuality and not extra work.

**`patch-build` has no modes column, and that is deliberate.** `defer(name, fn)`
takes a callable, not a `Task`, so there is nowhere to put one. A deferral is
the continuation of a decision already taken by a caller who was allowed to take
it; giving it a second gate would mean a decision could be made and then
silently not finished. Deferrals run unconditionally.

**`cc-sweep` and `idle-poll` are two rows and not one task that alternates.**
They ask different questions of different sizes and are believed to different
degrees (§10.1), so the cheap one must be droppable, retunable or suspended
without touching the tier that everything else still depends on. Sharing a
`when` predicate is what keeps them one policy; sharing a row would make them one
mechanism. Both inherit *a periodic never pays back a debt*, which is right for
both: a suppressed sweep is lost rather than banked, because only the latest
answer matters and the next one is ten seconds away.

**...and `idle-poll` is the earlier row, which this table originally had the
other way round.** Registration order is order within a tick, and on the tick
where both come due — every twelfth sweep at these periods — the earlier row
decides whether the later one runs at all. Poll first: it opens its capture, and
`cc-sweep`'s `when` then reads `collecting` as true and sends nothing. Sweep
first: the read goes out and the echo lands ~2 ms later inside the capture the
poll just opened, where it is appended to somebody else's dump and discarded with
it if that dump is a leftover. §4.7's `not collecting` clause is enforced by this
row order and by nothing else. `tests/v2/test_reads.py::
test_the_dump_tier_is_registered_before_the_sweep` asserts the order and
`test_both_tiers_come_due_together_and_only_the_dump_goes_out` drives it.

**`read-backstop` is registered after `sync-backstop` and before
`recall-gate-backstop`**, and it is armed for the SOONEST outstanding read rather
than one task per read. Anything else is twenty-five armed deadlines, or one that
names whichever read happened to be added last.

**The idle poll's first fire is 13 s after the last touch in v1, not 3 s.**
`midi_link.py:1050` requires `_idle_ms >= IDLE_AFTER_MS + IDLE_POLL_MS` before
the *first* poll, so v1 waits 3 s + 10 s and then polls every 10 s. Composed as
a 10 s period plus a `when` predicate that requires 3 s of quiet, v2's first
poll lands somewhere between 3 s and 13 s after the last touch, depending where
in the period the touch fell. That is a behaviour change and it is recorded
rather than hidden — it is harmless because nothing waits on a background poll,
and the horizon rule (§3.1) means an early one cannot be mistaken for an answer
to anything. Both v1 constants are kept, so the composition can be made exact
later without a new number.

`hotplug` runs in both modes because a cable pulled mid-scan is exactly the case
where the surface must notice. `recall-gate-backstop` runs in both because a
scan is 640 recalls and every one of them arms the gate.

`hotplug` is a poll because **RtMidi has no hotplug notification of any kind.**
Once a second is ample and enumerating ports is cheap. Ports are matched by NAME
and never by index — indices shift on re-enumeration — and on Linux both Osmose
ports carry the same name, so the ALSA sub-port index is the only durable
discriminator. The keyboard port comes and goes with the same cable and must be
reopened in its own right (`midi_link.py:1110-1115`): leaving it out meant it
never reopened after a replug, and the panel started dimming under someone's
hands again.

### 6.3 `core/timing.py`

Every constant that says **how long to wait on the instrument**, in one file:

```
SYNC_PATIENCE_S  RECALL_SILENCE_S  STORM_WINDOW_S  STORM_REPORT_S
SCAN_SETTLE_S    SCAN_QUIET_S      SCAN_SLOT_TIMEOUT_S
IDLE_POLL_AFTER_S  IDLE_SWEEP_PERIOD_S  IDLE_DUMP_PERIOD_S
READ_PATIENCE_S  HOTPLUG_PERIOD_S  TICK_S  PULSE_S
```

`IDLE_SWEEP_PERIOD_S` is the cheap CC sweep and `IDLE_DUMP_PERIOD_S` the full
dump — v1's single `IDLE_POLL_PERIOD_S` split in two by §4.7, with its 10 s
carried to the sweep. `READ_PATIENCE_S` is how long an unanswered echo stays in
`PendingReads` before it is dropped. All three wait on the **instrument**, so
this is where they belong.

> **A5, building it.** `IDLE_POLL_PERIOD_S` is **deleted** rather than kept as an
> alias — one name for two cadences is how the two would drift back together, and
> `tests/v2/test_scheduler.py::test_the_idle_poll_is_two_numbers_and_not_one`
> fails if it returns. The values chosen, and why:
>
> - `IDLE_SWEEP_PERIOD_S = 10.0` — v1's number, carried, not chosen. It is the
>   cadence the panel's responsiveness was tuned at and the sweep is what now
>   provides it.
> - `IDLE_DUMP_PERIOD_S = 120.0` — this section's own starting number, kept. It
>   is not a measurement and it says so; the only constraint is that it be much
>   rarer than the sweep, which the test pins at ≥10×.
> - `READ_PATIENCE_S = 2.0` — **not measured**, and bounded from both sides
>   rather than picked. The probe listened for 0.5 s and all 25 echoes came back
>   inside it, so this is 4× the only figure there is; it is far shorter than the
>   sweep period, so a lost echo never holds its CC out of the *next* sweep (see
>   §4.7 — that ordering is necessary but not sufficient); and it is well under
>   `SYNC_PATIENCE_S`, which is the right relation, since a two-message exchange
>   must not be more patient than a ~620-message one.
>
> The list above also omits `HOTPLUG_PERIOD_S`, which §6.2 gives a cadence on the
> same page. It is in the file.

One grep answers *what waits on the instrument, and for how long* — which today
requires reading four files and knowing that `SETTLE`, `QUIET_BEFORE_ASK` and
`TIMEOUT` in `scanner.py` are the same category of number as `SYNC_PATIENCE_S`
in `midi_link.py`.

**"Every wall-clock constant" is the wrong scope, and A4 found out why while
building it.** Three sets of numbers deliberately stay where they are, and the
file carries pointers to them rather than copies:

- **`wire/collector.py`'s quiet-close** *cannot* move here — `wire/` may not
  import `core/`, and that layer rule is the point of the package. It is v1's
  `QUIET_TICKS_TO_END_DUMP = 30` × 16 ms ≈ 0.48 s, restated in seconds because
  v2's collector has no tick to count.
- **`core/idle.py`'s thresholds** wait on a *person*, not on the instrument.
- **`core/clock.py`'s tap reset** likewise.

So the rule is: `timing.py` holds what waits on the **instrument**; what waits
on a **person** stays with the thing that watches them; and anything beneath
`core/` keeps its own, because the layering forbids it reaching up.

**Nothing under `core/` reads the clock.** `now` flows in from the shell. This
is what makes the engine testable at fake time — a twenty-minute scan in
microseconds, a 1.4 s dump arriving on the tick you choose, a backstop firing
without waiting eight real seconds.

It is asserted by `tests/v2/test_scheduler.py::test_nothing_under_core_reads_
the_clock`, an AST walk over `osmose/core/` catching both calls and
`from time import …`. (An earlier draft of this section said
`tests/test_layering.py` asserts it. That file checks imports only; a later
milestone may move the check there, but until then the location above is the
truth.) **The rule has one declared exception today**: `core/scanner.py` calls
`time.time()` at lines 111, 152 and 162 as the `now=None` fallback that lets the
standalone scan script drive it without a clock of its own. It is listed in an
`ALLOWANCES` dict naming A5/A6 as the milestone that removes it — the same
shape as the layering test's, and for the same reason: an exception that does
not name its expiry is a permanent one.

**One object under `core/` nevertheless REMEMBERS an instant**, which is a
different thing and is worth saying here rather than leaving a reader to find it
in §7. The engine keeps the `now` of the last `tick()`, because a command
arriving from the surface has no clock of its own. The rule above is unaffected —
no call, no `from time import …`, and the AST walk stays green — but "the core
does not read the clock" is not the same claim as "no time persists in the core".
§7 says where that one place is and what it costs.

### 6.4 Exactly two QTimers

Both live in the Qt shell, in `osmose/qt/timers.py` and nowhere else:

| timer | interval | job | lifecycle |
|---|---|---|---|
| `tick` | 16 ms | `engine.tick(time.monotonic())`, then `adapter.frame()` | started once, after the window is up |
| `pulse` | 2 ms, `Qt.PreciseTimer` | `engine.pulse(time.monotonic())` | started and stopped on `ClockState` |

**The tick starts last, not at construction.** `build_shell` assembles the
engine, the adapter, the timers and the config and starts none of them; `main()`
starts the tick after the QML window exists. The first tick is where the
`hotplug` task finds the instrument and greets it (§7), and a surface that is not
yet built has nowhere to put the answer.

**The pulse stays separate because the invariant demands it.** 240 BPM is a
pulse every 10 ms and the 16 ms flush cadence cannot deliver that at all. And
because it is separate, *nothing gating the flush path applies to it* — which is
how v1 came to push 48 messages a second straight through every recall, and a
scan is 640 recalls back to back. That is the one thing this instrument does not
survive: "either the preset doesn't change (best case) or the Osmose goes insane
and requires a reboot."

So `engine.pulse` gates on `driver.recall_gate.closed or mode is SCANNING`, and
it **drops** the missed pulses rather than queueing a catch-up burst. A clock
that catches up by firing forty at once is worse than one that missed them; the
recall gate is under a second and the clock resumes on the far side a fraction
of a beat out.

**And the pulse only RUNS while the clock does.** The table above gave it an
interval and a job and said nothing about when it exists, which reads as though
2 ms is a cost this application pays for its whole life. It is not: a stopped
clock has nothing to send, and 500 wakeups a second to discover that is 500
wakeups a second a 1 GB appliance that is idle most of its life does not need to
spend. So `Timers` starts the pulse when the transport starts and stops it when
the transport stops, and a stopped clock costs **zero** wakeups rather than 500 a
second. `ClockState` is what it watches, because that event is published by every
path that can change the transport — the button, and `set_tempo`, which starts
the clock because there is no tempo message in MIDI and tempo *is* the rate of
the pulse train, so a number on the panel with no train under it is not a tempo.

One consequence to state rather than leave to be discovered: **`timers.py`
subscribes to the engine's event bus in its own right.** So §8.3's "`wiring.py`
is the only file that knows both sides" is a claim about *models*, not about the
shell as a whole.

As of B1 the bus has **three** subscribers, and they are named rather than
counted so that a fourth is a decision somebody makes deliberately:

| subscriber | what it is for | until |
|---|---|---|
| `Wiring` | the v2 models. The claim §8.3 makes is about this one. | — |
| `Timers` | `ClockState`, to start and stop the 2 ms pulse | — |
| `BridgeAdapter` | v1's QML, which the shell still drives | **B7** |

`tests/v2/test_qt_app.py::test_the_adapter_subscribes_once` asserts the set by
name and fails on any addition.

A clock master also **sends START**. A device following an external clock begins
on `0xFA` and advances on each `0xF8`; a perfect 24-PPQN train with no Start in
front of it runs nothing — and v1 *did* send `0xFC` on halt, so after one stop
the instrument was parked where no number of clocks would reach it. Carried
verbatim from `midi_link.py:922-950`, including the log line that says the arp
also needs `ext clock source` set in the Osmose's own menu, which is Tier C and
unreachable, so the surface can be sending a perfect pulse train into an
instrument that is ignoring it.

**One honest caveat.** `defer()` lands on the next 16 ms tick, where v1's
`_patch_later` is a 0 ms single-shot that lands as soon as the event loop turns
— marginally sooner. The only consumer is the patch build, whose content is a
modal that is shut at the moment it is triggered, so ~16 ms of extra latency on
it is free. The *other* deferral — the one-frame arm in
`Bridge.selectPreset` — is a Qt paint-timing concern, not a scheduling one, and
it stays in the Qt layer where it belongs (§8.3, `Library`).

**...and taken literally that deferral is a third timer, so say what it is
instead.** v1 spends a 16 ms `QTimer.singleShot` on it, which is the obvious
implementation and would quietly make "exactly two" a rule with an exception in
it. **The tick IS the frame.** `Timers._fire_tick` calls `engine.tick(now)` and
then `adapter.frame()`, and `frame()` dispatches whatever recall
`selectPreset` armed — same 16 ms, same reason, no third timer. The order is
load-bearing in its own small way: `engine.recall()` has no `now` of its own
(§7), so dispatching after the tick means the instant it borrows is *this*
frame's rather than the previous one's.

**The rule is enforced at SOURCE level, not by counting objects.** An object
count is what a reader would reach for first and it passes the moment somebody
writes `QTimer.singleShot` — a static call owns no child, so it is invisible to
`findChildren`, and it is exactly the shape the deferral above has. So
`tests/v2/test_qt_app.py` does both: `test_exactly_two_timers_exist` counts the
live objects under the shell's parent, and `test_only_timers_py_constructs_a_
qtimer` greps every other file in `osmose/qt/` for `QTimer(` and `QTimer.`. If a
third timer is ever genuinely wanted, that second test is where the argument has
to be made.

**Three policies are deliberately unwired, and each is unwired because it wants a
timer.** v1's app builds `CursorPolicy`, `IdlePolicy` and `Reloader`; A8 builds
none of them, so nothing dims, no screensaver runs, and a deploy does not
hot-reload the shell. Their flags — `--cursor`, `--no-saver`, `--reload` — are
still *accepted*, because the appliance's command line is baked into
`deploy/pi/session.sh` and a flag that vanishes is a session that dies with
"unrecognized arguments" where nobody is watching the console; each says once, at
startup, that it is not acted on. `session.sh` passes `--reload` today, so
pointing it at `osmose.qt.app` gives a panel that must be restarted by hand after
a deploy. `core/idle.py` already holds the idle state machine with no clock of
its own, which is the half that matters here: the policy that reads it is
B-stage, and this is a milestone's scope rather than a permanent shape.

---

## 7. The engine and its events

`core/engine.py` is the only object the Qt layer constructs, apart from the
**router it is handed**.

That exception is not a slip, and A8 found out why while building the shell: an
`Engine` takes a `Router`, so somebody has to build one, and the two candidates
are not equivalent. Naming the transports from `osmose/qt/` would put
`osmose.wire` in the shell's import budget — a wider grant than the shell needs,
which wants an *instrument*, not a protocol. So `build_router(serial_device, *,
offline=False)` lives in **`core/driver.py`**, which is where v1 has it
(`device/osmose.py:362`) and which already owns everything else about talking to
this particular instrument. The shell calls one function and hands the result
over. `offline=True` is `--no-midi` and returns a router with **no transports**
rather than a fake instrument: an always-open echo transport would read as
connected, so the engine would greet it, ask it for a dump, and then warn twice
every twenty-odd seconds for the rest of the session when nothing answered.

```python
class Engine:
    def __init__(self, param_map, router, store=None, scheduler=None, clock=None)
        # store=None opens one with PresetDatabase.load(); the shell passes its own
    def tick(self, now: float) -> None
    def pulse(self, now: float) -> None
    def close(self) -> None
    def recall(self, bank: int, program: int) -> None
    def set_value(self, param_id: str, value: int) -> None
    def resync(self) -> None
    def begin_scan(self, mode: str) -> None
    def cancel_scan(self) -> None
    def set_tempo(self, bpm: float) -> None
    def set_clock_running(self, running: bool) -> None
    def tap(self) -> None
    def set_browsing(self, browsing: bool) -> None
    def set_favourite(self, bank: int, program: int, on: bool) -> None
    def describe(self) -> str              # "connected to …" / "not connected (…)"
    events: EventBus                       # subscribe(Callable[[Event], None]); synchronous
    def snapshot(self) -> EngineSnapshot   # initial paint without waiting for events
    @property keys_received: int
    store: PresetDatabase                  # §5.6's correction 1, applied here too
```

Built as written. A8's shell reaches all of it bar `keys_received`, which only
`core/idle.py` reads and which nothing drives yet (§6.4).

**Every command above arrives without a `now`, and the engine supplies one from
memory.** `tick()` and `pulse()` are given the instant; a tap on a preset is not,
because it comes from a Qt signal and not from a frame — and `recall()` needs one
twice over, once to time the conversation's wait and once to arm the recall
gate's backstop. So the engine keeps the `now` of the last tick and hands that
out. It is at most 16 ms stale on a path whose shortest promise is 3 s, and it is
**the only piece of remembered time in the package**. §6.3's rule that nothing
under `core/` reads the clock is unaffected — remembering is not reading — but a
reader who took that rule to mean no time persists in the core should know where
the one place is, because it is the thing a fake clock in a test has to drive.

Commands in, typed frozen events out:

`DeviceStatus(connected, port_name)` · `SyncState(reading)` ·
`Stale(facets: dict[str, bool])` · `ValuesChanged(values)` ·
`LabelsChanged(labels)` ·
`PresetIdentity(name=None, author=None, tags=None)` ·
`SliderMacro(macro)` · `Ribbon(cells)` · `PatchDetail(patch)` ·
`LibraryChanged()` · `ScanProgress(...)` · `ClockState(bpm, running, beat)` ·
`SyncExpired(reason, retrying)`

**All three of `PresetIdentity`'s fields are optional, and `None` means THIS
DUMP DID NOT SAY.** An earlier draft of this list gave it three required fields,
which cannot express an announcement — and an announcement is the commonest
event on this bus. A preset change sends a ~20-message burst carrying only the
name, so a three-field event either blanks the author and the tags or cannot be
emitted at all: the partial-statement doctrine of §4.4 undone one layer above the
place it is enforced, and undone in the database too the moment a subscriber
files what it was handed. Written as optionals, that doctrine reaches the surface
**as a type** rather than as a convention each emitter has to remember.
`Engine._publish_identity` takes the same three optionals for the same reason.
An announcement is `PresetIdentity(name="jenny choir")` and nothing else; the
config behind it a second later says all three.

`SyncExpired` is emitted **only for a foreground expiry**, and `Expiry.foreground`
is what the engine reads to decide. A background poll going unanswered is not
news — nobody asked for it and nothing on the panel was waiting on it — so
reporting one would be the surface complaining about its own housekeeping. The
conversation returns to `IDLE` either way (§4.3). It carries `retrying` besides,
because a wait the engine is about to ask about once more and a wait it has
abandoned are different news, and `Expiry.action` is the only place that
difference exists.

The bus is **synchronous**. A queue would introduce an ordering question that
does not currently exist and cannot be answered without a second clock; the
engine already runs on one thread inside one tick, and a subscriber that does
work is a subscriber that has to be fixed, not a reason for a queue.

`snapshot()` exists because a view built after the engine has been running needs
its initial state, and "replay every event" is not a thing an event bus should
have to promise. **A8 is what turned that from a plan into a caller**:
`BridgeAdapter.__init__` subscribes and then immediately adopts a snapshot, and
adopts it *quietly* — nothing is bound at that moment, so notifications would
reach nobody, and emitting into an empty room is how a reader comes to believe
the signals are what put the first frame up. The second use, `render_ui.py`
constructing a surface at a chosen state without driving the instrument, is
still to come: that script builds v1's `Bridge` today and moves across with the
rest of the UI in Stage B.

**One event has no consumer yet, and that is A8's scope rather than a hole.**
`SyncExpired` reaches the adapter and is deliberately not handled: the reading
indicator already moves through `SyncState`, the engine has already logged the
expiry, and there is nothing in v1's Bridge vocabulary that could show it. B4's
`Device` singleton is where it gets somewhere to go. The other twelve all reach
the surface, and the list above is otherwise exactly what `core/events.py`
declares.

**There is no `attach()`, and startup is not a special case.** v1 has one
(`midi_link.py:180`) and it does two jobs at once: it wires the bridge up, and it
performs the initial connection handshake — `enable_change_reports()` then
`resync()` — for an instrument that was already plugged in when the process
started. v2 needs neither half. The Qt layer subscribes to the bus and calls
`snapshot()` for its first paint, and the handshake is the `hotplug` task's
ordinary work: `Engine._connected` starts **False**, and that field is *what the
engine last told anybody* rather than what the transport says, so frame one sees
a device appear and greets it exactly as it greets a replug — same two lines,
same order, same reasoning about which must go first. Initialising it from
`driver.connected` instead reads as tidier and would make startup the one
connection that never gets `ConfigToMidi` turned on: a surface that follows the
front panel after a cable has been pulled and reinserted, and never otherwise.

`keys_received` counts **performance** messages on **any** port, ever, and is
only ever compared against its own previous value — `core/idle.py` polls it to
tell "somebody is playing" from "nobody has touched anything". Both ports, and
by message **type** rather than by port, because which port the keyboard reaches
us on is a *setting on the instrument* (`usb haken mode`), so naming a port here
bakes in an assumption about a menu. The awkward case is `0xA0`: poly key
pressure is both per-note aftertouch and the Haken protocol's bulk-data carrier,
so the channel separates them — ch16 is data, anything else is a finger.
Counting *all* traffic would be equally broken: the idle poll fetches ~650
messages every ten seconds, so the panel would never dim.

**A scan's own answer is told from the announcement by capture id.** Every one of
a scan's 640 recalls makes the device volunteer a burst nobody asked for, and the
scanner asks for one of its own a moment afterwards; the two are indistinguishable
by content, and the announcement arrives first. `Engine._scan_capture` holds the
id `collector.request_dump()` returned, so the harvest in `_inbound` compares two
integers and hands the callback only the burst the scanner paid for. v1 can tell
them apart only by which callback happened to be registered when the burst opened
— correct today, and correct for a reason that lives in a different file from the
code depending on it. This is the horizon rule of §3.1 doing a second job with no
new machinery: an id is enough to say which question a burst belongs to, whoever
asked it.

**Transport `start` and `stop` now go through the recall gate, and that is one v1
behaviour deliberately not reproduced.** v1 sends both with `router.send`
directly (`midi_link.py:967, 984`), so pressing the transport button during a
preset change puts traffic on the wire mid-recall — the one invariant that is
absolute, and the reason `Driver.send` exists at all. Nothing in v1 tested it
either way, which is how it survived. The cost is real and is accepted: a Stop
pressed inside the recall window is **dropped rather than queued**. Queueing it
would put it on the wire on the far side of the gate, by which time the preset
load has restarted the arp — so it would stop a phrase nobody asked it to
interrupt, a second after the button was pressed. The clock's own pulses are
dropped on exactly this reasoning (§6.4). Dropping is what `Driver.send` does by
construction; what is recorded here is that it was chosen rather than inherited.

### 7.1 `engine.recall()`, in order, as policy

```
   refuse, out loud, if mode is SCANNING          # a scan owns the instrument
0. horizon = collector.current_capture_id         # BEFORE anything is asked
1. seed from store.at() / store.snapshot_for(), filling a `supplied` set
   → emits ValuesChanged, LabelsChanged, PresetIdentity, SliderMacro, Ribbon
   → defer("patch-build", …)
2. emit ONE Stale, computed as {facet: facet not in supplied}
3. send the recall (the gate arms, and so does recall-gate-backstop)
4. conversation.recall_sent(slot, predicted, horizon, now); arm sync-backstop
```

The refusal at the head is a question about *transmitting*, which is why it lives
here and not in the conversation: `Mode.SCANNING` means something else is already
putting 640 recalls on this wire. It goes into the log rather than returning
silently — the panel is showing scan progress and has nowhere to say it, so the
log is the only place a refusal can leave a trace at all, and one that leaves
none is indistinguishable from a message that never arrived.

Step 0 is its own step deliberately. A recall does not open a capture, so
reading the horizon late happens to work here — but writing it inline at step 4
makes this look like the same expression that is *wrong* for a solicited dump
(§3.1), and the two paths should not differ by where a reader has to notice a
subtlety. Read it first, everywhere.

**Why the seed exists.** A recall replaces everything at once and the device
takes ~1.4 s to say what with. Until it does, the macros showed "Macro 1"…
"Macro 6" — the parameter map's own fallback labels, which say nothing — and
every knob, the whole FX page and the patch detail went on showing the
*previous* preset. There is no narrower question to ask: `ccTask` offers the
entire configuration or nothing, and `ccStream`+`sData` is write-only. So the
only way to answer at the moment of the tap is to have kept the answer, which is
what the cached snapshot is. It costs 0.28 ms and recovers all 35 parameters.

It is a **prediction** and the dump overwrites it. When it is right nothing
further happens, because `apply` only emits on a real difference, so the knobs
move once; when it is wrong they move twice, which is the honest signal that the
preset was edited on the instrument since it was last seen.

**Why ONE `Stale` emission, after the seed.** This is the subtle one. Marking
everything stale first and letting the seed unmark as it goes emits **twice** —
so a *cached* recall, the case with no window of wrongness at all, blinks its
knobs out and back. In v1 it happens not to *paint* twice, because Qt paints no
frame until the call stack unwinds; that is a true fact about Qt and it is not
something to rest correctness on. Nor is the answer to predict, before the seed
runs, what the seed will manage — that is a second copy of the rule, and the two
would part. The `supplied` set is the seed's own report of what it answered,
and the single emission is computed from it.

What the seed can answer varies, and the variation is the whole point:

| case | stale after the seed |
|---|---|
| slot known, preset played before | nothing |
| slot known, preset never played | `values`, `ribbon` |
| slot unscanned | everything |

On a control, **what it IS stays and what it HOLDS goes**: the well and the
label remain, the arc, the pointer and the reading are hidden, so a row of
controls can still be told apart while none of them knows its value.

The seed deliberately does **not** predict the slider assignment when the device
is holding pedal assignments across loads (`PresPed` on, read from the last
dump at `midi_link.py:489-496`) — the pedal then keeps whatever the player
chose, and predicting the preset's would mark the wrong macro as linked for the
second and a half until the dump lands.

### 7.2 The recall gate

`core/driver.py` keeps v1's `Osmose` sending behaviour intact, because it is
correct and hard-won.

**Nothing may be transmitted while a preset change is underway.** Paul Dempsey,
who wrote pachde-CHEM against an Osmose: *"It does not tolerate MIDI input while
a preset change is underway at all. Either the preset doesn't change (best case)
or the Osmose goes insane and requires a reboot."* That is a reboot of the
instrument, not a glitch, and this surface makes recall the primary interaction
— the browser is 592 of them. The gate is in the one place every outbound
message passes through, never at a call site, with a 3 s backstop so a dump that
never arrives cannot mute the surface for good. **Changes are held, not
dropped**: they are coalesced values, the newest wins, and they go out intact
the moment the device is ready.

Coalescing is carried too. A drag reports well over a hundred times a second per
finger and only the newest value of a parameter matters, so changes are held per
parameter and flushed on the tick — at most one frame of latency. A `segmented`
control bypasses the queue: a discrete choice has no stream of intermediate
values to collapse, so waiting a tick would be lag and nothing else.

Two rules stay in `wire/router.py` rather than at call sites, because "remember
not to send that" is not a safety mechanism: **CC 117 is never transmitted** —
it is the DSP ping, and the Osmose silently disables `haken local control` when
it sees one — and channels 15/16 are never *forwarded*.

**`Driver.read(param) -> bool`** is the one addition, and it is here rather than
in `wire/` because it must sit behind the gate:

```python
def read(self, param: Param) -> bool     # ch2 cc N = 64; False if it could not be sent
```

It emits a single channel-2 control change with the no-op delta and expects the
device to answer on channel 1 (§10.1, and `docs/OSMOSE_MIDI_PROTOCOL.md`
§ Reading ONE parameter). `wire/haken.py` supplies the message and the constant —
`CH_RELATIVE` has been defined there and used nowhere since the project began,
and `RELATIVE_NO_CHANGE = 64` joins it. **The 64 belongs in one named place**,
because the neighbouring value is not an inert alternative: a delta of **0
writes**, and it was measured moving EQ tilt from 64 to 0. A literal at a call
site is one typo from a silent parameter change.

`read()` returns False, and sends nothing, when the gate is closed or the port is
gone — the caller is the sweep, which simply tries again on its next period. It
does not queue: a read is not a value to be coalesced, and one that waited out a
recall would be answering a question about the preset before.

> **A5, building it.** Two additions, both small and both refusals.
>
> **It returns False for a parameter with no channel-1 form**, which is the ten
> stream-20 pokes. They have no channel-2 form either, so `read(bend_range)` is
> not "a read that failed", it is a question that cannot be asked — and a
> `midi.kind` check at the top of `read()` is the one place that can say so once,
> rather than every caller filtering the map the same way. (`Engine._readable`
> filters it too, because the *sweep* must not walk parameters it cannot read at
> all; the driver's check is what holds for any other caller.)
>
> **It sends through `Driver.send`** rather than reaching `router.send`
> directly, so the gate is consulted in the one place it lives and `sent_count`
> stays honest. It is the same reasoning that put the gate there rather than at
> the call sites: the clock master is the cautionary tale, and a read is the
> second thing in this system with its own reason to think it is small enough not
> to matter.
>
> And the caller half, which §7.2 does not own but which pairs with it:
> `Engine._read` asks `PendingReads` **first** and withdraws the entry if the
> send did not happen. Sending first would leave a window in which an echo has
> nowhere to go; recording first without withdrawing would leave a read
> outstanding for a message that was never sent, which blocks its own CC out of
> every later sweep until the backstop clears it.

### 7.3 `_ask`, and the three horizons

§3.1 gives the horizon rule and §7.1 gives it for a recall. Between them they
cover two of the three ways `Engine._ask` can return, and the two they leave out
are the ones that are easy to get wrong — both are **refusals**, where nothing
goes on the wire and the question is answered by a burst that is already arriving
or has not opened yet. A refusal still needs a horizon, because the wait is armed
either way.

```
collecting            →  current_capture_id - 1     a burst is arriving, and THAT burst is the answer
recall gate shut      →  current_capture_id         the answering capture has not opened yet
otherwise             →  request_dump(now) - 1      we opened it ourselves; take one off the id
```

**A refusal is not "nothing is coming", and the two refusals differ.** When the
collector is already collecting, the burst in progress *is* the dump the caller
wanted — which is what v1's `resync` comment says and what v1's `_expire_sync`
then contradicts (§4.3) — so the horizon must be the capture *before* it, or the
comparison discards the very thing it was waiting for. When the recall gate is
shut, a preset change is underway: nothing may be transmitted and nothing needs
to be, because the device announces the load itself, and the burst that will do
so **has not opened**. So the horizon is the last capture there was, and taking
one off it here would admit a genuine leftover as the answer.

Getting either backwards fails silently and in the same shape both times: a
resync that throws away its own answer, a reading indicator lit for eight
seconds, and then a retry asking a device that is already mid-sentence. All three
branches *compute* a horizon rather than one of them being the real case and the
other two exceptions — which is what stops every caller having to know which kind
of ask it just made. `resync()`, the idle poll and the sync backstop's retry all
go through this one function for that reason.

---

## 8. The UI layer

### 8.1 The stack, and what was rejected

**Decision: Python + PySide6 / QML, Qt 6 only.**

Recorded in the manner of `UI_DESIGN.md` §8, so it is not re-litigated:

**Rejected — a web kiosk.** This was the *original* v1 specification, and
abandoning it was correct then and remains correct. Chromium idles at 300–500 MB
on arm64 before drawing anything, on a 1 GB Pi where the current app is 267 MB
resident. The appliance's hard invariant is that **X stays unrotated** — putting
`Option "Rotate"` back forces a shadow framebuffer, disables page flipping and
tears — so a web UI must rotate by CSS transform and then hand-remap every touch
coordinate in JavaScript, which recreates the single worst part of the current
code with no Qt input mapping to lean on. Qt maps input through the same
transform it draws with, so the picture and the finger cannot disagree.
Compositor mouse-emulation is a standing threat besides: Raspberry Pi OS's
`labwc` ships `<mouseEmulation>yes</mouseEmulation>`, which collapses every
touch into one pointer *before any client sees it*. And the 1-device-pixel patch
badge and the pixel-exact 52 + 190 + 158 budget are hostile to browser
device-pixel-ratio behaviour in a way that would have to be fought per browser
version.

**Rejected — a compiled UI (Slint, Flutter, Rust).** This is the right *class*
of tool for this device, and it is the contender if memory pressure ever forces
a v3. It is rejected now on cost, not on merit. It costs the ≤2.5 s deploy loop,
because it introduces a build step on a machine that is not the target
architecture. It costs the QML half of the test suite. It costs the trap
list — 375 lines of `CLAUDE.md`'s 525, most of them Qt-shaped. It costs the
generated-Theme pipeline that `gen_hues.py --check` polices. In exchange it buys headroom the project does not need — 267 MB of
1024.

**Kept because** the trap list is Qt-shaped institutional capital. Every entry
under "Writing QML", "Touch and rotation" and "Layout and fonts" is a fact that
would have to be re-earned on a device that **cannot be screenshotted
remotely**: X runs the modesetting driver and scans out its own DRM buffers, so
`/dev/fb0` is a stale legacy view — `md5sum` it twice three seconds apart with
the surface animating and the digest is identical. It reads as a plausible
mostly-black screenshot rather than as an error, which is what makes it
dangerous. Anything confirmed remotely is confirmed from the log.

### 8.2 Qt 6 only — consequences committed to

Deleted: `qtcompat.py`; `tabsChanged` (`bridge.py:59`); the `revision` counter
(`bridge.py:142`); versioned QML imports; and the
`cfg` → `Component.onCompleted` → Theme copy dance (`app.py:66-70`), which
exists only because PySide2 has no `singletonInstance()` and Python therefore
could not write to a QML singleton.

Adopted: registered singletons for every model, and `constant=True` on every
property that genuinely is one — `tabs`, `tagSlots`, `matrixView`'s geometry.

**Corrected in B1: `qmlRegisterSingletonInstance` is the wrong call**, and it is
worth being exact because the failure is silent in both directions. It **binds
an instance to ONE engine**; the second engine to import the module gets a null
pointer and every binding on it reads `undefined`, one warning per binding, none
mentioning singletons. The suite builds a surface per test, so that is the
normal path and not an edge case. And re-registering for the second engine is
the other half of the trap:

> **A QML type must be registered before the FIRST `QQmlEngine` in the process
> exists** — not before the one that uses it. Register afterwards and the
> module's type resolution is quietly corrupted, and the error names an
> innocent item in an unrelated delegate: `TabStrip.qml:124: Cannot assign
> object of type "QQuickText_QML_6" to list property "data"; expected
> "QObject"`. `QQuickText` **is** a `QObject`, so the message is not even true,
> and the file it points at loads perfectly on its own.

So `registry.py` registers with **`qmlRegisterSingletonType` and a per-engine
callback**, at IMPORT; `registry.attach(engine, models)` is pure bookkeeping
that binds the instances an engine will be handed, dropped on
`engine.destroyed`. Ownership is forced to `CppOwnership` inside the callback,
or the engine takes each model and deletes it with itself — leaving the surface
bound to a dead QObject, which does not raise. It reads as default values: the
right layout with every number wrong.

The import-time guarantee stops at the package boundary, and one caller is
already outside it: `render_ui.py --compare-header` builds v1's engine and then
v2's, and v1's comes from `osmose_ui`, which has never heard of `registry.py`.
It imports the module at the top of the file for that reason.

**Kept: the no-`QtQuick.Controls` rule.** Two independent reasons, both still
live. `Popup { modal: true }` has the *identical* hole this panel cannot afford
— a `MouseArea` above a `TapHandler` does not stop it; only `enabled: false`
does — and an uninstalled Qt module on the Pi is not an error message, it is a
blank screen.

The distinction worth keeping in mind: the Qt5-era **widgetry** — the hand-drawn
knob, the value well, the modal, the keyboard — is mostly still justified on its
own terms and is ported. The Qt5-era **plumbing** is not.

### 8.3 Seven singletons instead of one Bridge

Registered under `import Osmose`; no context properties. One file each in
`osmose/qt/models/`. **`wiring.py` is the only file that knows both the engine's
events and the models' setters** — models never import the core, and the core
has never heard of them.

Three conventions settled in B1, once, for all seven:

- **`camelCase` is the QML surface; `snake_case` is the wiring's.** A method
  with no `@Slot` cannot be reached from QML at all, which is the cheapest
  available way to keep "what the wiring may do" and "what a finger may do" from
  being one list. An *alias* defeats it — PySide's metaclass scans class
  attributes for slots, so `freeze_animations = freezeAnimations` publishes both
  names; write the wrapper.
- **Write every field, then emit.** `ViewState._set_modal`, `Transport.set_clock`
  and `Device.set_seen` all do it, so a handler reading a derived property
  during its own notification sees the state that caused it. The alternative is
  leaning on "Qt paints no frame until the stack unwinds", which makes
  correctness a fact about the renderer.
- **Emit when the SUM moves, not per field.** `modalChanged` fires when
  `detailOpen || scanOpen || deviceOpen` changes, not on each flag: a spurious
  emission re-enables everything under a modal for a frame, and that frame is
  one in which the patch detail's CLOSE button is again live over the PRESETS
  tab.

`wiring.py` carries an `IGNORED` table beside its handlers — every event that
deliberately reaches no model, with the milestone that claims it — and
`test_wiring.py` fails on an event that is in neither. An event with no line
anywhere is a surface that has quietly stopped updating, and the only symptom is
a panel that looks right and is out of date.

---

**`Params`** — one stable `PageModel(QAbstractListModel)` per YAML page.

Roles: `paramId label widget lo hi value centred provisional unused display
category linked options`. A value change emits `dataChanged(row, row, [Value])`.
An influencer change — the FX algorithm, the output stage — emits it for the
affected rows' `[Label, Category, Unused]` only. `unused` rows are filtered out
**in the model**, via `beginInsertRows`/`beginRemoveRows`.

Also: `algorithmTint` (notifying), `tabs` (constant), `pageModel(id)`,
`setValue`, `value`, and the wiring-only `apply` / `apply_labels` /
`set_slider_macro`.

**Why this kills the `revision` failure mode structurally.** v1's `paramsFor()`
is a `@Slot`, and a Slot cannot notify — so `revision` exists purely to give QML
something to re-read (`bridge.py:142-152`), and every code path that changes a
value or a label has to remember to bump it. `set_slider_macro` carries a
nine-line comment about the day one path forgot (`bridge.py:898-912`): the
slider link learned from a dump sat invisible until some unrelated change forced
a rebind, and the patch detail opened saying the slider drives "nothing". **A
slot returning a *stable model object* does not need to notify.** The object
notifies through `dataChanged`, which delegates consume natively. Forgetting to
bump something cannot freeze anything, because there is nothing to bump.

It is also the fix for the query storm. `dataChanged(row, row, [Value])`
repaints one delegate; `valuesReset` re-evaluates the page.

---

**`Library`** — a real `QAbstractListModel` over an in-memory cache built once
from the store and updated by events.

Roles: `bank program name author tags category attributes favourite placed
current`. Properties: `search`, `activeFilters`, `favouritesOnly`,
`filterGroups`, `totalCount`, `favouriteCount`, `unscannedCount`, `emptyCount`.
Slots: `toggleFilter`, `clearFilterGroup`, `clearBrowse`, `showFilteredBy`,
`toggleFavourite`, `selectPreset`. Signals: `browseRequested`,
`recallRequested(bank, program)`.

**No SQLite call in any getter or in `data()`.** This is the rule that ends
`presetInfoChanged`'s thirteen-property fan-out and the three full-table selects
inside it. A filter change is one `beginResetModel` / `endResetModel` over an
in-memory list.

The 16 ms recall defer **survives**, and it is worth being exact about why,
because it is not a performance hack. Tapping a preset called `chose()` before
`dismissed()`, and Qt paints no frame until that whole JS call stack unwinds, so
the browser stayed on screen through every bit of work the recall set off. That
work is *almost entirely unwanted*: it rebuilds a 592-row model for a view that
is one line away from being destroyed. Deferring by one frame does not make the
work faster — **it makes it not happen**, because by the time the recall runs
the page has changed and a torn-down `GridView` has no binding left to
re-evaluate. `restorePatch` deliberately does not go through the defer: it is
reached from a modal that stays open, so there is no page change waiting to be
painted and a frame of delay would buy nothing.

The *query*-deferral timer is deleted, because there is nothing left to defer.

`filterGroups` keeps its rule: it carries only codes that some preset in **this**
library actually has. Offering all 93 would mean most chips match nothing, and
on a touch panel a control that cannot do anything is worse than no control.

---

**`CurrentPreset`** — `name`, `author`, `tagChips`, `tagSlots` (constant, 12),
`tagGroups`, `address`, `canRestore`, `sliderMacro`, `ribbon`, `patch`, and
`matrixView`.

```
matrixView = { columns: 7, rowHeight: 20, captionHeight: 17,
               blockGap: 6, band: 263 }
```

**Packing stays in Python** — it is testable without a GUI, and at 9.42 ms on
the Pi it must stay off the tap path, so it is computed when a dump lands rather
than when the modal opens. But **QML now reads the geometry instead of keeping
its own copy.** Today `device/matrix_view.py` holds `ROW_HEIGHT`,
`CAPTION_HEIGHT`, `BLOCK_GAP` and `COLUMNS` as constants that *mirror* QML
values, kept in step by source-text regexes in `tests/test_design.py:352-359`.
That test is a good test of a bad arrangement: the packing is only as good as
its idea of how tall a row is, and getting it wrong clips the last line of every
column away with no error and no warning. One direction of truth removes the
question, and the regexes are deleted with it. The same reasoning retires
`TAG_SLOTS = 12` matched by hand against `tagGrid.slots` — QML binds to
`tagSlots` and there is one number.

The overflow rule stays: presets carry up to thirteen tags where the panel fits
twelve, 48 of the 592 scanned carry more than eight, so the thirteenth becomes a
`+N more` chip rather than being silently dropped, and the full list is on the
patch detail, which has room for it.

---

**`Stale`** — five typed facets (`name`, `labels`, `info`, `values`, `ribbon`),
one notify each.

`set_facets()` writes every backing field **first** and then emits. That makes
it correct without leaning on "Qt paints no frame until the stack unwinds" — the
v1 one-dict rationale (`bridge.py:683-685`) preserved with typed properties
instead of a `QVariant` map.

**Each facet gets exactly one named renderer:**

| facet | renderer |
|---|---|
| `name` | the preset panel's name opacity |
| `info` | the credit line and the tag row |
| `ribbon` | the patch badge — invisible, not absent |
| `values` | each control's value assembly (arc, pointer, reading) |
| `labels` | macro label opacity |

The last row is new. **`labels` has been set in Python and rendered nowhere for
its entire existence** — `bridge.stale.labels` does not appear in any `.qml`
file (grep it), while `values`, `ribbon`, `name` and `info` all do. It is a
facet the surface computes, stores, notifies on, and ignores. Nothing failed,
which is exactly the problem.

So the enforcement is a **render-diff test, one facet at a time**: set that facet
alone, render, and assert the image differs from the baseline. A facet that
changes nothing on screen fails. See §10 for the one open question this raises.

The badge is invisible rather than absent because sixty-one stripes are drawn
from the first frame — the silhouette is fixed, so a badge that appeared only
when a dump arrived would reflow the title block under someone's eye.

---

**`Device`** — `seen`, `syncing`, `portName`, `idleState`, and the scan progress
fields batch-set behind one `scanChanged` so the modal never paints a
half-updated frame. `idleState` is a string (`"awake"`, `"dim"`, `"saver"`)
rather than two booleans, because the three are exclusive and a pair of flags is
a pair that can both be true.

**`Transport`** — `bpm`, `running`, `beat`.

**`Ui`** — `faceLabel`, `faceValue`, `uiRotation`, `buildVersion`, the three
easing durations, and `freezeAnimations()`. **`Theme.qml` gains
`import Osmose` and binds to it directly**, so freezing propagates through
ordinary bindings. v1 copies these onto Theme in `Component.onCompleted`, which
is a one-way copy with a timing hole: anything that reads Theme before that
handler runs gets the default. Deleting the dance closes it.

**`ViewState`** — `page`, `detailOpen`, `scanOpen`, `deviceOpen`, `detailView`,
derived `browsing` and `modal`, `go(page)` validated against `Params.tabs`, and
`dismissBrowser()`.

It does deliberate double duty, and both halves matter:

- It is where `engine.set_browsing` comes from, so the core's idle-poll
  precondition is fed by the one object that actually knows what is on screen.
- It is the **stable driving surface for tests and `render_ui.py`**. Nothing
  pokes `window.setProperty` again.

### 8.4 QML structure

`Main.qml` shrinks from 1,482 lines to roughly 60: a `Window`, the turned-size
arithmetic, the one `rotation:` line, and `AppShell`.

New files:

| file | what it owns |
|---|---|
| `AppShell.qml` | composition, and `enabled: !ViewState.modal` gating |
| `Header.qml` | the header strip |
| `MacroBay.qml` | the persistent macro row |
| `PresetPanel.qml` | the 190px panel, and its own staleness rendering |
| `ControlRow.qml` + `ControlSlot.qml` | the YAML-driven renderer, kept |
| `StatusLayers.qml` | the four-layer overlay order, as design, in one file with its comment |
| `RelativeDrag.qml` | the ONE rotated-input abstraction |
| `SurfacePopup.qml` | the ONE popup parenting/positioning solution |

The FX tint is computed **once** at row level in `ControlRow`, rather than three
times inside the delegates.

**`RelativeDrag.qml`** exists because `DragHandler.translation` is in **scene**
coordinates, and this surface is turned 270°, so scene Y is what you see as
horizontal. The correct form is `centroid.position - centroid.pressPosition`,
and `xAxis.enabled: false` does not help either — those axes are scene axes too.
v1 has four copies of that arithmetic and one copy of the warning. v2 has one of
each, and the ported rotation test drives it at all four rotations.

**`SurfacePopup.qml`** exists because a popup must be parented **inside** the
rotated surface, never to `Window.contentItem`, or it is laid out in the
unrotated frame. It requires an overlay `Item` guaranteed to be inside the
surface, positions itself imperatively on open via `mapToItem` — the source row
scrolls, so a binding would follow it out of view — owns its self-close
countdowns, and clamps to the surface bounds. `FilterMenu` is its first
consumer.

**One control contract**, shared by `KnobDial`, `ValueWell` and `ScaleSelect`:

```
label value lo hi centred provisional unused
staleValues staleLabel category display linked wash labelTint options
signal moved(int)
```

so the segmented branch stops being a fork. A test asserts the three declared
contracts are identical — v1's `ScaleSelect` already drifted into needing its
own handling at three call sites in `Main.qml`.

Ported nearly as-is: `Theme`, `KnobDial`, `ValueWell`, `PatchRibbon`, `Action`,
`TabStrip`, `ScrollHint`, `Modal`, `Keyboard`/`Key`, `Screensaver`,
`OfflineNotice`, `DetailRow`/`DetailBlock`/`DetailCaption`, `DeviceMenu`,
`ScanPanel`, `ArpPage`, `PatchDetail`, `PresetBrowser` (whose delegate moves to
`Library` roles).

Two layout facts constrain all of it and are not negotiable. **Fonts are
layout**: every width budget was measured against Piboto Condensed, and without
it the panel comes up overlapping and elided with no error anywhere. And
**nothing on screen says when a budget stops being met** — the last tab simply
leaves the panel, the last row of a column is simply not drawn — so the tab
strip, the FX row and the preset panel column are asserted by tests.
`test_the_panel_fits_its_190px` stays: 8 for the badge, 48 for the name, 20 for
the credit, 96 for the tag strip and 12 of spacing, in 190, with 6 to spare.

### 8.5 The inspection seam

**Tests and `render_ui.py` drive state through the singletons, never through the
tree.** `Device.syncing`, `Stale.set_facets`, `ViewState.page`, `Library`'s
filters. The QML tree stops being the API for *state*; it remains the API for
*geometry and presence*, which is what a tree is good for.

A checked `objectName` registry lives in `osmose/qt/probe.py`: a `WELL_KNOWN`
mapping plus the one tree-walking `find()` that everything shares. It is policed
by a **bidirectional** design test:

- every name in the registry occurs **exactly once** in the live tree, and
- every `objectName` appearing anywhere in `qml/**` appears in the registry.

Renaming then becomes an API change that a test notices, where today it is a
silent break in whichever of the 31 call sites nobody ran.

**The press sweep stays a tree sweep.** That is its entire value: it walks the
live tree for enabled handlers, so a new inert control fails it without anyone
remembering to add a case, and it has already found two things a hand-written
list would not have. Two lessons from it are carried into the v2 fixtures. **A
sweep only covers what the fixture actually populates** — the tag chips escaped
it for their whole existence because conftest's preset carries no tags, so the
chips rendered empty with their handlers off, and they sat under the 28px finger
minimum the entire time. And **a test that presses real things changes real
state**: pressing the preset panel opens a modal that disables everything else,
pressing a tab rebuilds the page under the iteration, so the sweep restores
between presses and asserts how many targets were *actually* reached.

---

## 9. What is carried, and what is deliberately not

### Carried verbatim (with their tests)

| | |
|---|---|
| `wire/haken.py` | the protocol constants, read out of `HakenMidi.h` |
| `wire/dump.py` | the decoder, 55 tests over real captures |
| `wire/matrix_names.py` | the EaganMatrix name tables |
| `wire/ports.py`, `transport.py`, `router.py` | port matching by name, the two never-send rules |
| `wire/backend_usb.py`, `backend_serial.py` | including `is_performance` |
| `core/state.py` | control-text parsing, `values_from_dump`, snapshot round-trip |
| `core/matrix_view.py` | the packer (its geometry constants now published to QML) |
| `core/ribbon.py` | the 61-stripe badge |
| `core/tags.py`, `macro_meaning.py` | Haken's vocabulary, and the macro→category map |
| `core/clock.py` | 24 PPQN, median tap tempo |
| `core/idle.py` | the three thresholds and the activity rule |
| `core/scanner.py` | the deadline machine, `SETTLE` + `QUIET_BEFORE_ASK` + fingerprint |
| `store/schema.py` | migrate-on-open, three field states, degrade to read-only |
| `params/loader.py`, `osmose.yaml`, `probe_results.yaml` | the source of truth |
| `log.py` | `_StderrHandler`, `propagate=False`, configure-on-first-use |
| `version.py` | `git describe`, stamped at deploy |
| all of `docs/UI_DESIGN.md` | the design system, unchanged |

`core/scanner.py` changes only where it must: it takes the store handle from the
engine rather than opening one, and its dump→record mapping moves to
`core/observations.py`. Everything about *when it may ask* is untouched.

### Deliberately not ported

| | why |
|---|---|
| `qtcompat.py` | Qt 6 only. Nothing to abstract over. |
| `Bridge.revision` | structurally impossible to need: a stable model notifies through `dataChanged` |
| `tabsChanged` | existed only because PySide2 rejects `constant=True` on a decorator Property |
| the `cfg` → `Component.onCompleted` → Theme copy | `qmlRegisterSingletonInstance` writes directly; the copy had a timing hole |
| versioned QML imports (`import QtQuick 2.15`) | Qt 6 resolves unversioned |
| `PresetDatabase._absorb_unplaced` | made impossible by the partial unique index (§5.3) |
| `observe_and_save` | one store handle, owned by the engine; the per-call open cost 1.8 ms per recall |
| the second dump→record mapping | `Scanner._entry` and `MidiLink._remember` become one `observation_from_dump` |
| `osmose_ui/static/`, `osmose_ui/templates/` | empty `.gitkeep` directories from the FastAPI scaffold |
| `README.md`'s `uvicorn osmose_ui.app:app` quick start | already corrected at the head of this branch; recorded here so the next reader knows it was a leftover and not a lost feature |
| `Mapped[Optional[int]]`'s Python-3.9 comment | the Pi is 3.13. The *annotation style* stays — SQLAlchemy resolves these at mapping time and `from __future__ import annotations` does not defer them — but the comment now says so instead of naming a version nobody runs. |
| `Bridge.paramsFor()` as the page API | replaced by `Params.pageModel(id)` |
| `window.setProperty` as the test/screenshot API | replaced by the singletons and `probe.py` |

The v1 tree is not deleted at cutover; it stays in git history, and per project
convention no document in `docs/` is ever removed. The `session.sh` entry point
flips, the v1 entry stays for one release, then goes.

---

## 10. Open questions

Four were marked here. **One has been answered on hardware and is now a
finding**; it stays in place rather than moving, because the reasoning that
framed it is what makes the answer legible, and because it is the one that
changed the design. Three remain open. None of them blocks the build.

**1. Can one parameter be READ? — YES. Measured 2026-07-31, and the design
follows through.**

`scripts/probe_relative.py` asked whether channel 2's relative controls
echo the resulting absolute value back on channel 1, and whether a delta meaning
"no change" exists. **It does, and it is 64.** A delta of **0 is a write** — on
CC 83 it moved EQ tilt from 64 to 0 — which is exactly the risk the probe's own
header stated, and the reason its target was a restorable tone control and not a
gain. A delta of 64 left the value alone and answered in one message on channel
one.

A sweep of all 25 CC-addressable parameters followed: **25 echoed, and every
echo matched the value in a full configuration dump taken immediately before.**
None silent, none wrong. Six macros, six FX dials, FX mix, the EQ trio, both
gains, the four compressor controls, pressure glide, headphone and line level.
The dump taken *after* the sweep differed from the one before it in exactly one
CC — 82, `ccLoopDetect`, a diagnostic that moves between any two dumps — so
nothing had been written. It reaches none of the ten stream-20 pokes (FX
algorithm, bend range, pedals, preserve flags), which have no channel-1 form,
and no patch point, name, label or tag.

**So a value costs two messages where it cost ~605 and ~1.4 s.** The three
consequences this section committed to are therefore spec rather than
speculation, and they are written where they belong rather than only here:

- **the idle poll becomes two-tier** — a cheap CC sweep on the short cadence and
  a full dump much more rarely: §4.7, and the task table in §6.2;
- **the conversation gains a `PendingReads` table** correlated by the channel-1
  echo, and **not new phases**: §4.7. The argument is unchanged and is worth
  restating, since it is what stops the table becoming an enum — a read is not a
  question about *what preset is loaded*, which is what `Phase` tracks; it is a
  question about one value, and twenty-five can be outstanding at once. Adding
  phases for it would put two unrelated state machines in one variable;
- **the driver gains `read(param)`** — §7.2, on the far side of the recall gate
  with everything else that transmits.

**The horizon machinery stays, undiminished.** It is about dumps, and dumps do
not go away — they remain the only source of a name, a macro label, the control
text, a tag, a stream-20 poke or the matrix, and the poll/recall collision the
horizon settles is a collision between *dumps*. A read is not collected, opens no
capture and has no horizon.

**What is proven is narrower than what is now built on it**, and A5 should hold
that in view. The sweep was 25 values *at rest*, on one unit, on one firmware, on
one day. Untested: a read sent mid-drag, a read across a preset change, another
Osmose — and, the case the two-tier poll actually leans on, whether the echo
reports a value a **front-panel encoder** moved. It should, since the echo
reports what the DSP holds and the dump, which does see front-panel edits, agreed
with it 25 times out of 25; but that is an inference and it is labelled one. Untested also: **how fast reads may
be issued** — the sweep sent them one at a time and waited, so nothing
establishes the rate at which an echo starts going missing, which is why §4.7
paces the sweep rather than bursting it. `docs/OSMOSE_MIDI_PROTOCOL.md`
§ Reading ONE parameter states each with the measurement that would settle it. **The design survives being wrong about any of
them, because the dump tier is retained and remains the authority**: the sweep is
an economy laid over a mechanism that already worked, so a read that turns out
unreliable costs a stale value for one dump period, not a surface that cannot see
the instrument.

> **A5, having built it: that last sentence is true of every listed unknown
> except one, and the exception needed a mechanism.** "Unreliable" here means
> *silent* or *stale* — and both cost a stale value, as claimed. But the delta's
> neighbour is a WRITE, so there is a fifth way to be wrong that this paragraph
> does not cover: the no-op ceasing to be one. That does not cost a stale value,
> it costs twenty-five writes every ten seconds while nobody is touching
> anything. It cannot be reasoned away by retaining the dump tier, because the
> damage is outbound. Hence the connect canary in §4.7 — three reads of one
> parameter against a dump taken first, per connection, failing closed. The rest
> of §10.1 stands as written; the one addition is that "the design survives being
> wrong about any of them" is now *true* rather than *argued*, and the thing that
> makes it true is code.

Per the trap list, and worth keeping now that the answer is a yes: **always
confirm the stimulus occurred before concluding from silence.** A missing dump is
a hard error in that script and never a "no echo", which is why 25 of 25 means
what it says.

**2. Should the `labels` stale facet be wired, or deleted? — WIRED. Answered at
B3, 2026-08-02.** The question as it was asked:

> It has been computed and rendered nowhere for its whole life (§8.3). Wiring it
> to macro label opacity is one line and makes the five facets consistent. But
> there is an argument for deleting it instead: a macro *label* is answered by
> the seed in every case where the slot is known at all, so the facet is only
> ever true for an unscanned slot — in which case `name` and `info` are true too
> and the panel is already visibly blank. The render-diff test forces the
> question to be answered rather than left; **the decision is deferred to B3**,
> when the test can be run both ways and the two states looked at.

**The premise is true and the conclusion does not follow.** `labels` really is
never true on its own, and it is worth being exact about why, because both
halves are in the code rather than in anybody's reasoning: `Engine._seed` notes
`name`, `labels` and `info` in ONE `note()` call, and `Conversation.facets_for`
sets `Facet.LABELS | Facet.INFO` off a single `told_text and config`. Seeded
together, cleared together. There is no path that moves one without the other.

What the argument missed is *where each one is drawn*. `name` and `info` hide
the **preset panel**; `labels` is the only facet that speaks for the **macro
bay**, which is a different part of the screen and the one part that is on it
whatever page you are on. On a recall of an unscanned slot `_seed` returns
before publishing any labels, so the bay goes on showing the **previous
preset's six macro names** for the ~1.4 s until the config lands. Deleting the
facet leaves exactly that unmarked — six confident, wrong words, in the one row
you cannot navigate away from.

So "the panel is already visibly blank" was true of the panel and not of the
surface. Bound on `MacroBay` and nowhere else: `labels_from_dump` produces
`macro_N` keys only, so the detail row's captions come from the parameter map
and no dump can contradict them.

It also settles a smaller thing worth stating, because it is the exception to
"what a control IS stays": a macro's **label is borrowed from the preset**. A
knob's identity is its position — the first macro is the first macro — and the
word over it is whatever this preset called it. That is what makes it hideable
where a detail control's caption is not.

**And the test found a second one on its first run**, which is the actual
justification for building it. `values` failed alongside `labels`: B2 built the
whole chain — `ControlRow` takes `staleValues`, hands it to `ControlSlot`, which
hands it to `KnobDial`, `ValueWell` and `ScaleSelect`, all three of which honour
it — and left the TOP of it unbound, because `Stale` did not exist yet. Every
object in that chain was correct in isolation and every unit test passed. Only
the gap between the model and the pixels was wrong, and that gap is precisely
what no other test in this project can see.

**3. Should matrix packing move to QML?** It is 9.42 ms on the Pi and produces
layout. The argument for moving it is that layout belongs where layout is drawn,
and the geometry duplication (§8.3) is a symptom of it living elsewhere. The
argument against is decisive for now: it is testable without a GUI, it runs 60×
faster on a Mac so it can be developed there, and it is the only part of the
patch detail that can be verified at all on a machine that cannot be
screenshotted remotely. **It stays in Python for v2.** Publishing the geometry
one-way is the compromise; if it is ever moved, the render-diff of the patch
detail is the gate.

**4. Can a matrix cell be WRITTEN?** Unknown, and out of scope for parity. The
patch badge reads the EaganMatrix's connections; whether `ccRow`/`ccCol`/
`ccMatVal` are accepted inbound has not been tested. `docs/OSMOSE_MIDI_PROTOCOL.md`
carries the question. It is a v2.1 capability at the earliest and the design
does not anticipate it.

---

## 11. Build sequencing

Worktree `.worktrees/v2`, branch `v2`, one commit per logical change, this
document as the first. v1 stays runnable throughout: `session.sh` launches v1
until cutover, and `render_ui.py` grows a `--v2` flag so both can be rendered
and diffed.

### M0 — the hardware probe, before the conversation freezes

Run `scripts/probe_relative.py` and record the answer in
`docs/OSMOSE_MIDI_PROTOCOL.md` either way. Preconditions: `usb haken mode` must
be `2/3 note & matrix` or nothing answers at all, and the surface app must not
be running.

**Done, 2026-07-31: the answer is yes** — delta 64 is a no-op and the echo comes
back on channel 1, 25 of 25 parameters, verified against dumps either side. It is
written up in `docs/OSMOSE_MIDI_PROTOCOL.md` § Reading ONE parameter and its
consequences are in §10.1, §4.7, §6.2 and §7.2 of this document. **A5's design
freeze has its answer**; the rest of M0 is the corpus and the database copy.

Same session, two more artefacts that everything downstream depends on:

- **The replay corpus** — timestamped raw message logs of a recall double-burst,
  a front-panel preset change, a poll/recall collision, and a scan segment.
  These become the fixtures that let `test_conversation` assert against real
  timing rather than invented timing.
- **A copy of the Pi database**, as the migration test fixture.

*Gate: the probe's answer is written down; the corpus decodes under v1's
existing `dump.py` tests.*

### Stage A — the core (Mac-testable; hardware only where marked)

| step | work | gate |
|---|---|---|
| **A1** | scaffold `osmose/`; move the verbatim assets with their tests; fix packaging | the carried suite is green |
| **A2** | `wire/collector.py` with capture ids | the replay fixtures decode identically to v1's capture path |
| **A3** | `store/` — schema, the two new revisions, `record()` | the migrated Pi-DB copy exports to JSON with an empty diff except the collapsed duplicates |
| **A4** | `core/scheduler.py` + `core/timing.py` | no `time.monotonic()` anywhere under `core/`; `test_layering` green |
| **A5** | `core/conversation.py` — the transition table. **Design freeze here, after M0's answer** | `test_conversation` (75 cases) green; the admission subset of `test_midi_link` ported and green |
| **A6** | `core/driver.py`, `core/engine.py`, `core/events.py` | **all 67 `test_midi_link` tests ported name-for-name and green at fake time.** A test that cannot port unchanged is a parity question, not a test to rewrite |
| **A7** | `core/scanner.py` under `Mode.SCANNING` | *hardware*: a partial rescan of bank 30. The pass criterion is the shifted-slot tell — no name on two consecutive slots |
| **A8** | Qt shell adapter: two QTimers plus an event→v1-Bridge mapping, driving the **existing** QML | *on the Pi, from the log*: recall paint timing, reconnect after a replug, clock into the arp. **Parity is demonstrable before any QML is rewritten** |

A8 is the load-bearing step of the whole plan. It means the core can be proved
against the real instrument while the surface is still v1's, so a fault found
after that point is unambiguously a UI fault.

### Stage B — the UI layer

Every step: `render_ui.py --v2` screenshots reviewed against v1's, press sweep
green, pixel-budget tests green. Anything touching the tap path is timed on the
Pi over ssh **before** it is called cheap — the `patch_from_dump` figure is
0.15 ms here and 9.42 ms there, and a 60× gap is the difference between free and
most of the budget.

**B1 makes "reviewed against v1's" mechanical.** `render_ui.py --compare-header`
builds both surfaces in one process, at the same state, with the same platform
plugin and backend and settling, crops the strip from each and counts the pixels
that differ. Two scripts would drift within a month and the diff would start
reporting the drift; one script cannot. Later steps extend the crop rather than
inventing a second method.

**And each step should expect to find things v1's own tests could not.** B1
found three, all of them latent in v1 and all invisible to it: the activity lane
is a tap target that was 26px tall with no press feedback at all — the fixture
left it invisible, so v1's sweep skipped it entirely — and two Qt lifetime
faults that read as "already deleted" on objects still being drawn. **A sweep
only covers what the fixture populates**; the port is what changes the fixture.

| step | work | gate |
|---|---|---|
| **B1** | ~~`Ui`, `ViewState`, `probe.py` registry, `Main` + `AppShell` + `Header`; Theme bound to `Ui`~~ **done 2026-08-01** | ✅ registry test green both ways; `render_ui.py --compare-header` reports **0 of 66,560 pixels differ** |
| **B2** | ~~`PageModel`, `ControlRow`/`ControlSlot`, `KnobDial`, `ValueWell`, `ScaleSelect` on one contract, `RelativeDrag`, `MacroBay`~~ **done 2026-08-01** | ✅ **six of eight pages pixel-identical** over `macros` and `detail` (the two that differ are the browser, B4, and the arp page, B6); ✅ the rotation test drives `RelativeDrag` at all four; ✅ `Params.apply()` on the **Pi**: 6.2 ms cold / 0.7 ms warm / 1.7 ms on an algorithm change, against a 16 ms tick — after four fixes the profile found, worth 2.4x (worst case 16.3 → 6.8 ms) |
| **B3** | `CurrentPreset`, `Stale`, `PresetPanel` | ✅ **2026-08-02.** Per-facet render diff green on all five, each bounded to the region it owns; `--compare panel` **0 of 81,890** on all seven pages that have one; `test_the_panel_fits_its_190px`. Open question 2 answered — WIRED — and the same test found `values` unbound as well |
| **B4** | ~~`Library`, `PresetBrowser` on roles, `FilterMenu`~~ **done 2026-08-02** | ✅ `--compare surface --page presets` **590 of 512,000**, and the gate is deliberately NOT zero: v1 reads `670 / 670` and v2 `609 / 609` off the same tracked export, because 61 of its 670 rows are addressless duplicates that v2's `record()` rule 2 collapses and v1's slot-only `_upsert` re-inserts. Every other region 0 on every page, presets included. ⚠️ **`SurfacePopup` NOT extracted** — `FilterMenu` was ported carrying its own popup parenting and positioning, so the ONE abstraction the spec asks for is still one copy in one file. It has exactly one consumer today, so nothing is duplicated yet; the second one is what must not be written without extracting it first. ✅ **timed on the Pi at 609 rows**: `set_rows` 4.37 ms, one filter 4.15 ms (→208 rows), one keypress 2.97 ms (→16 rows) — all well inside the 16 ms tick. The store read behind them is 117.7 ms and happens ONCE per `LibraryChanged`, never on a tap; v1 paid something like it per property access, several times per keystroke. |
| **B5** | `PatchDetail` (+ `matrixView` geometry), `DeviceMenu`, `ScanPanel` | the press sweep with a modal up reaches **nothing** beneath it |
| **B6** | `Device`, `Transport`, `StatusLayers`, the screensavers, idle and cursor policies | all five screensavers render; the cursor policy test ported |
| **B7** | `wiring.py` on the real engine end to end; cutover | full suite green; an on-Pi recall walkthrough read from the `[midi]` debug lines; flip `session.sh` to `python3 -m osmose.qt.app` |

The v1 entry point stays for one release after B7, then is removed. The v1 tree
remains in git history; `docs/` is never deleted.

---

## 12. Verification

**Continuous, on the Mac.** `QT_QPA_PLATFORM=offscreen pytest tests/ -q`,
covering:

- the ~490 carried pure-Python tests;
- the new core suites — `test_conversation`, `test_collector`,
  `test_scheduler`, `test_record`, `test_layering`, and `test_migrations`
  extended onto the real-Pi-DB fixture;
- the ported behavioural suites. **The 67 `test_midi_link` ports are the
  acceptance bar.**

**Five of those 67 assert something different from their v1 namesake**, and the
list is here rather than in five docstrings alone so that each divergence is
named in advance rather than discovered by whoever next reads a red test. A port
that changes its expectation is a parity question answered, not a test rewritten:

- **`test_a_storm_is_reported_periodically_not_per_dump`** — three reports over a
  30 s storm where v1 gives two. `storm-report` is a plain 10 s periodic that
  starts with the engine; v1 opens its window on the first drop. Same cadence,
  different phase, and the phase is not something a user can perceive.
- **`test_the_reading_indicator_gives_up_on_a_device_that_goes_quiet`** and
  **`test_a_resync_that_is_never_answered_gives_up_too`** — two patience
  intervals, not one. `check_deadline` always grants a foreground wait its one
  retry, where v1 gives up at once when the re-ask is refused — which contradicts
  `resync`'s own comment that a refusal usually means a dump is already coming
  (§4.3).
- **`test_an_announcement_alone_still_teaches_the_database_the_name`** — the
  config behind the announcement teaches it, ~1.4 s later, not the announcement
  itself. Filing twenty messages as a statement about a preset would blank the
  six macro labels, the author and the tags, because `RECALL_ANSWER` overwrites
  (§4.2).
- **`test_a_volunteered_dump_during_a_scan_spends_nothing`** — it asserts the
  observable (the surface unrepainted, nothing filed) rather than that the recall
  context survived, because `scan_started()` clears the outstanding wait (§4.3).

The suite runs on **both** machines and must continue to. When 71 tests were
gated on `importorskip("PySide6")` they silently skipped on the Pi, and **five
separate faults were green on the Mac and broken only on the Pi**.

Two testing facts shape every new test written under this design. **`settle()`
pumps events but does not advance the wall clock**, so anything driven by a
timer renders at t=0; `run_for()` sleeps. And **`processEvents()` does not run
Qt's polish phase**, which is where a positioner lays out — a `Row` whose
delegates were just created reports height 0 with eleven visible 108px children
inside it. Whether polish had happened depended on what else in the suite had
built a QML engine first, which is why `test_preset_panel` once measured an
empty panel: failing in the suite, passing alone. **A test that only ever passes
in isolation is telling you this.**

**Continuous, visual.** `render_ui.py --v2` per Stage-B step, diffed against the
v1 renders. Note its two limitations, both permanent: it renders at rotation 0,
so it can never show a rotation bug, and it rasterises with QPainter and always
antialiases, so the 1-device-pixel patch badge always looks softer in a
screenshot than it does on the panel. Do not chase that in the QML.

**On the Pi.** Every tap-path change timed over ssh before it is called cheap.
Behavioural confirmation from `~/.xsession-errors` — there are no remote
screenshots, which is why the sync line counts patch points: a dump that carried
none and a dump that carried twenty-five are otherwise indistinguishable from
outside.

**Three scheduled hardware sessions.**

1. **M0** — the relative-echo probe (**answered 2026-07-31**, §10.1), the replay
   corpus, the database copy.
2. **A7** — the partial-rescan gate.
3. **B7** — the cutover walkthrough: recall timing, replug, clock into the arp,
   and the preserve flags across a recall. That last one because **a write that
   reads back correct is not a write that LASTS**: `Pedal2` was accepted,
   confirmed and stable for eighteen seconds, and reverted the moment the preset
   changed. Verify a configuration write across a recall, not just across time.

**Cutover criterion.** A parity checklist — nine pages, browser, patch detail,
scan, clock, screensaver, staleness, preserve flags — each item traced to a
green test or a logged on-Pi confirmation, before `session.sh` flips.
