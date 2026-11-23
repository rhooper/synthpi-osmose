# Traps — the store and the loader

Everything here cost real time to find. It was one list in `CLAUDE.md`
until 2026-08-04, when that file reached 3,960 lines; the RULE for each
of these still lives there, one to three lines with a pointer to the
heading below. **This file is the evidence** — what was measured, when,
against which firmware, and what the measurement does not cover.

15 traps. `CLAUDE.md` § Traps is the index.

---

## The preset database

### Two write paths address a preset DIFFERENTLY, and they used to make two rows

- **Two write paths address a preset DIFFERENTLY, and they used to make two
  rows.** `observe()` matches by NAME, because a dump never says where it came
  from; `_upsert()` matches by SLOT, because that is what a scan knows. A
  front-panel preset change files an addressless row; a later scan adds a
  placed one. `UniqueConstraint(bank, program)` does not catch it — SQLite
  holds every `(NULL, NULL)` to be distinct. 61 of the Pi's 670 presets ended
  up doubled, piling up greyed at the bottom of the browser with both copies
  highlit at once. `_absorb_unplaced` reconciles them; only the ADDRESSLESS
  copy goes, because two banks legitimately share names.

- **...and the same gap the other way round: an ADDRESSLESS entry matched
  nothing, so a RESTORE inserted it again every time.** `_upsert` addressed a
  row by slot and only by slot, `import_json` comes through it, and 61 of the
  tracked export's 670 rows carry no address — so restoring
  `preset_database.json` added 61 duplicate rows per restore, from the very
  file that exists to protect the data. `_absorb_unplaced` cannot catch this
  half: it reconciles an addressless row against a PLACED one, and here there
  is no placed one. Fixed in v1 — with no slot, identity is the name, matched
  against ADDRESSLESS rows only, because an entry with no address must never
  claim a row that has one. v2 makes it structurally impossible rather than
  remembered: `record()`'s rule 2 matches by name when there is no slot, and a
  partial unique index on `lower(name) WHERE bank IS NULL` means the database
  itself will not hold the second copy.

### getattr(x, "field", default) ON A DATACLASS IS A SILENT WRONG ANSWER

- **`getattr(x, "field", default)` ON A DATACLASS IS A SILENT WRONG ANSWER.**
  Historical, and kept because the shape is not: v1's `Dump` had no
  `macro_lsb`, so `getattr(dump, "macro_lsb", {})` returned `{}`, every lookup
  gave 0, and every macro read as *the device ignored the fraction*. On
  2026-08-01 that produced an hour of false negatives across two hosts, two
  presets, a power cycle and six delivery variants, a retracted section in
  `docs/M0_RESULTS.md`, and a request to the owner to power-cycle a perfectly
  healthy instrument. **Any fraction read must use `osmose.wire.dump` or pair
  the raw messages by hand** — `probe_macro_lsb.py` does the latter and its
  docstring says why. Note what makes this one new: two packages coexist during
  the migration, so the v1 name still imports, still runs, and answers a
  slightly older question. **The general form outlives the two packages**: a
  defaulted `getattr` on a type you control turns "this field does not exist"
  into "this field is empty", and those are different answers.

### THE MIGRATION IS ONE-WAY, AND v1 CANNOT FOLLOW

- **THE MIGRATION IS ONE-WAY, AND v1 CANNOT FOLLOW.** v2 appends revisions
  0005-0007 to the same Alembic chain, so a database it has opened is stamped
  at a revision v1's `versions/` directory does not contain — **v1's chain
  stops at 0004**. v1 then fails
  `upgrade()` with `Can't locate revision identified by '0007'`, sets
  `trustworthy = False`, and every read raises `UntrustedDatabase` — the panel
  comes up with **no library at all**. Measured 2026-08-01 on a copy of the
  real database, which is the only reason it was a copy. So **the two packages
  cannot share a database file** for as long as both are runnable: v2 works on
  its own copy, v1 keeps `preset_database.db`, and the two are reconciled at
  cutover through the JSON export, which is schema-independent and the reason
  it exists. It degrades in the worst possible direction — an appliance with
  no shell, showing an empty browser, with the cause three layers down in a
  log nobody is looking at.

- **...and THE WORKTREE WAS THE ONLY THING KEEPING THEM APART.** v1's `DB_PATH`
  is `REPO_ROOT / "preset_database.db"` unconditionally; v2's `_data_dir()`
  answers the repo root too, by rule 3, whenever a database is there or the
  tree is a git checkout. While v2 lived in `.worktrees/v2` its `REPO_ROOT`
  *was* the worktree, so the two had separate files **by accident of layout and
  not by design** — and the merge on 2026-08-01 removed the worktree. The very
  next `python3 -m osmose.qt.app`, run as a post-merge smoke test, migrated the
  Mac's v1 database to 0007 in the course of starting up successfully. Nothing
  said so. What said so was `render_ui.py` afterwards: nine pages drawn, an
  empty library, and ten `the preset database could not be opened` lines that
  read as a rendering problem. Separated by giving v2 the XDG directory
  (`~/.local/share/osmose/`), which is `_data_dir()` rule 2 and beats the repo
  with no flag to remember, and rebuilding the repo-root file for v1 from the
  tracked export with `scripts/presets_db.py import`. **Check
  `alembic_version` before concluding anything about a database this project
  can open two ways**, and note the general shape: a layout that separates two
  things incidentally will stop separating them the moment the layout changes,
  and the change that removes it looks unrelated.

### JSON has no integer keys

- **JSON has no integer keys.** `matrix`, `formula`, `ch1_cc` and `ch16_cc` are
  keyed by int and come back as `{"40": 107}`. Nothing raises — every reader
  simply finds nothing and reports the dump as having said nothing, so the
  cache silently does nothing while looking like it works.
  `dump_from_snapshot` coerces, and a test asserts it.

- **...and it has no TUPLE keys either, which is the same trap one level
  worse.** A patch point is keyed `(row, col)`. `json.dumps` turns that into
  the string `"[13, 13]"` without complaint and nothing on the way back knows
  to undo it, so every reader finds no cells and draws an empty badge for a
  preset full of connections. Stored as `"13,13"`. Note also that a snapshot
  holds the DECODED dump rather than the raw messages, so the ~592 cached
  before this existed cannot grow cells retrospectively — they refill as
  presets are recalled, and the seed leaves the previous badge up rather than
  blanking it.

### _upsert guards on "snapshot" in data for the same reason it guards favourite

- **`_upsert` guards on `"snapshot" in data` for the same reason it guards
  `favourite`.** `import_json` comes through there and the JSON export
  deliberately carries no snapshots, so writing unconditionally would blank
  every cached dump in the database on restore — from the very file that
  exists to protect it.

### THE ANNOUNCEMENT WAS SPENDING WHAT THE CONFIG NEEDED

- **THE ANNOUNCEMENT WAS SPENDING WHAT THE CONFIG NEEDED, so a scan filled the
  cache and ordinary use emptied it.** A preset load is TWO bursts and
  `MidiLink._remember` was reached by both: the three early returns above it
  are the bridge, the scan and the leftover guards, and the storm limiter is
  gated on `substantive`, so nothing stopped a ~20-message ANNOUNCEMENT getting
  there first — and it took BOTH pieces of recall context with it, the slot in
  `placed = self._recalled` and the flag in `keep, self._clean_recall =
  self._clean_recall, False`. Its own near-empty snapshot went over the good
  one and the ~650-message config behind it then arrived with `placed=None`
  and `keep=False`, so the only thing that says what a preset HOLDS was thrown
  away. Driven against the committed capture (`recall-double-burst-b30p07`,
  recomputed 2026-08-03): **293 bytes** with no matrix, no cells and no ch1
  CCs, where the config that was discarded is **5,622 bytes with 72 matrix
  entries, 59 patch points and 85 ch1 CCs**. The figures here read 172 / 2,615
  / 25 / 86 until that recount — stale, because the snapshot GREW `cells`,
  `macros` and `macro_lsb` after they were taken, and mixed-source besides: the
  25 belongs to `config-dump-fat-model-d.json` (off the tree since 2026-09-28 — the private osmose-data repository's fixtures/, and git history), which contains no announcement
  at all and so cannot be the capture the rest of the sentence is about. That
  inverts the whole
  intent — a scan writes through `_upsert` and was always right, so scanning
  filled the library and then **every recall the surface sent degraded one
  preset**. It does not fail loudly either: `_seed_from_database` treats a stub
  as a hit, so it marks `values` SUPPLIED and therefore NOT stale while
  painting nothing, and the panel shows the PREVIOUS preset's knobs un-greyed
  for the 1.4 s until the device answers — the exact state `Bridge.stale`
  exists to prevent. `_remember` now takes `substantive` **from `_apply_dump`**
  rather than working it out again, so the dump treated as the preset's state
  and the dump filed as the preset's state cannot be two different dumps; the
  announcement still reaches `observe_and_save`, because a front-panel preset
  change is learned from its name and nothing else until the config lands.
  Stubs already on disk heal on the next recall of that preset —
  `json_extract(snapshot,'$.messages') < 100` counts them, and a real dump is
  never under a few hundred. v2 cannot have this at all:
  `Conversation._instruction` returns no store record whatsoever for a
  non-substantive dump.

### THE 61 ADDRESSLESS EXPORT ROWS ARE NOT DEAD WEIGHT

- **THE 61 ADDRESSLESS EXPORT ROWS ARE NOT DEAD WEIGHT, AND FOUR PRESETS USED
  TO LOSE TAG CODES ON EVERY RESTORE.** The trap two entries up says v2
  collapses them and the browser reads 609, which is true and reads as "they
  cost nothing". They do not cost nothing. `record()` rule 2 matches an
  addressless observation BY NAME, **placed rows first**, and `_apply` at a
  non-overwriting source wrote every field the observation held NON-EMPTY —
  and the export lists the placed rows first, so the addressless copy lands
  SECOND and wins. 53 of the 61 are announcement-learned stubs, which is why
  this never surfaced; five hold a `C=` list that differs from their twin's and
  **four of the five are SHORTER**, because a truncated announcement carries a
  truncated tag list. Measured by importing the tracked export into an
  in-memory store: `dubby reeds` lost OG and CN, `kinell` and `mafrila` lost
  OG, `synky` lost A; `bitcrush keys` GAINS three onto an empty row, which is
  the rule doing what it is for. So "enrich, never overwrite something with
  nothing" was not what the code did — it overwrote something with something
  *different*, and an announcement was allowed to shorten a configuration's
  answer.

- **...and THE FIX IS COMPLETENESS, NOT ADDRESS, because `Source` answers the
  wrong question.** Fixed 2026-08-02, and it stood unfixed for a good reason
  that turned out to be avoidable: the obvious repair is "an addressless
  observation may not overwrite a placed row", and that breaks front-panel
  learning, which is the one thing an addressless observation is FOR. `Source`
  says how much authority the SPEAKER has. It cannot say how much a particular
  STATEMENT contained — and **the two come apart in a capture this repository
  already held**: `poll-recall-collision-b30p07` is an **810-message dump
  carrying stream 20**, so `substantive` and therefore full `RECALL_ANSWER`
  authority, **with the announcement's `'C=CL_PA_FM_LP_SE'` on it** because
  both bursts landed in one collection. Judged by its source alone it blanks
  the author and all six macro labels. So `Observation.truncated_text` asks the
  second question of what the observation HOLDS: **the tags, and neither an
  author nor one macro label**. The six macro labels, the tag list and the
  author are ONE field on the wire (`s_ConText`, in that order), so that shape
  is that field cut short — and a truncation before the `C=` carries nothing
  and cannot contradict anybody, which is why an observation with no tags at
  all is whole and an empty-slot statement still blanks.

- **...and A FRAGMENT MAY FILL A GAP AND MAY NOT CONTRADICT, which is a
  decision and not a symmetry.** Filling is the only account of a tag list this
  row has not got — `bitcrush keys` still gains `KY LF NO` onto a placed row
  holding none. Shortening is a different claim about the preset rather than a
  partial one: the `C=` line is transmitted complete, so there is no "and
  possibly more" in the encoding for a fragment to appeal to. Same reasoning as
  the partial-dump comparator's `disagrees` against its `missing`. Three of the
  four shortened lists are the placed row's own list with the tail cut off;
  `synky` drops a MIDDLE character and is a disagreement of a different kind,
  settled the same way because the fuller read is the one with a whole control
  text behind it. **What the rule cannot see**: a preset whose control text is
  genuinely nothing but a tag list reads as truncated, so a scan of it could
  never blank a stale author. No such preset is in the 609-row library or in
  Haken's 529 archives, and it fails in the safe direction.
  `test_an_addressless_export_row_ENRICHES_the_placed_one_and_cannot_shorten_it`
  is the old test renamed and inverted — its docstring says the behaviour was
  changed deliberately — and
  `test_THREE_restores_of_the_tracked_export_lose_no_tag_code_anywhere` drives
  the whole 670 rows three times, because degradation of this shape compounds:
  the row that came back from the first restore was the input to the second.

- **...so ANY COMPARISON AGAINST THE LIBRARY MUST MATCH THE *PLACED* ROW.**
  `docs/HAKEN_ARCHIVE_CORPUS.md` §2 reported "eight library rows are
  announcement-only stubs" and named six presets that are perfectly complete —
  it had matched the vendor's archive on NAME, and 61 names occur twice. Two
  placed rows were stubs, `op2bell` and `opead`, adjacent slots in one bank.
  The wrong count then grew a story: *"seven of the eight are alphabetically
  last, which is what a scan that lost the end of a bank looks like"* — a
  plausible mechanism, invented to explain an artefact of the join. **A
  name-keyed comparison against this export is a comparison against 670 rows,
  and the library is 609.**

### Keep the snapshot out of _comparable(), out of Row, and out of the export

- **Keep the snapshot out of `_comparable()`, out of `Row`, and out of the
  export.** `changed` triggers a full reload of a several-hundred-item model;
  `Row` reaches Qt hundreds at a time; the export exists to be read by eye.

### A held PresetDatabase is as fresh as a reopened one

- **A held `PresetDatabase` is as fresh as a reopened one.** An `Engine` is a
  connection pool, not a snapshot, and each session opens its own transaction —
  proved against a second process, and pinned by a test. Reopening it per
  recall cost 1.8 ms for nothing.

### Preset.__table_args__'s uq_addressless_name BUILDS NOTHING

- **`Preset.__table_args__`'s `uq_addressless_name` BUILDS NOTHING, and it read
  exactly like the line that does.** MEASURED 2026-08-03: `sqlite_where`
  deleted from the model and the whole suite stayed green. **Nothing in this
  repository calls `create_all`** — `PresetDatabase.__init__` runs
  `schema.upgrade()`, so every database including the tmp file every test
  builds gets that index from revision 0006's raw SQL and from nowhere else.
  Worse, **0006's own comment gave that non-existent path as the REASON it
  needs `IF NOT EXISTS`**: *"a database created from the model rather than from
  the chain — the tmp file every test builds — already carries it"*. The clause
  is really defending the one state alembic's bookkeeping cannot rule out — an
  index present while `alembic_version` says otherwise, which an offline
  `--sql` run applied by hand and a stamp rolled back both produce — and it
  stays, because without it that database refuses writes and the appliance
  comes up with a browser that records nothing. **The declaration stays too and
  now SAYS it is documentation**, joined to the thing that does the work by
  `test_the_model_DOCUMENTS_the_index_the_chain_actually_creates`, which
  compiles it for SQLite and compares it against `sqlite_master` after a real
  migration. The general form: **a declaration that claims to be load-bearing
  and is not is worse than none**, and the way to keep one is to state that it
  is documentation and pin it to the thing it documents.

- **...and `test_the_migrations_build_exactly_what_the_model_declares` CANNOT
  see any of that.** SQLAlchemy's SQLite dialect cannot reflect an
  expression-based index, so it is skipped on BOTH sides and compares equal
  whether or not it exists, whether or not it is partial, and whether or not
  the two spellings agree. The test's docstring names the blind spot; what it
  did not have was anything covering it, because
  `test_the_partial_unique_index_is_there_afterwards` asks only whether the
  index EXISTS.

### SQLITE'S lower() FOLDS ASCII ONLY, AND PYTHON'S .lower() DOES NOT

- **SQLITE'S `lower()` FOLDS ASCII ONLY, AND PYTHON'S `.lower()` DOES NOT.**
  Found 2026-11-23 in review of `save_setting`: it matched on
  `lower(name)` in SQL against `name.lower()` computed in Python, which agree
  on every name the tests used and disagree on `Étude` — SQLite leaves the `É`
  alone, Python folds it. The lookup missed, the insert hit
  `uq_setting_name` (itself `lower(name)` in SQLite, so ASCII-only too), and
  the second save of one name raised `IntegrityError`. **Compare both sides in
  the same engine**: `func.lower(column) == func.lower(name)`, the bound
  parameter folded by SQLite as well. Pinned by save-twice, rename-clash and
  import-twice tests on `Étude`. **Not audited:** the two older sites on
  `Preset` (`_by_name`, `_merge_addressless`) still pair `lower(column)` with
  `name.lower()`; preset names are the vendors' and the owner's, and an
  accented one would split the same way.

---

## Python and the loader

### The YAML loader rejects duplicate keys

- **The YAML loader rejects duplicate keys.** PyYAML keeps the last one
  silently, which once left a *different* entry with no category at all.

### A segmented control's default comes from its first option

- A `segmented` control's default comes from its first option, not the midpoint
  of its range.

- **...and a bare `on`/`off`/`yes`/`no` in it is a BOOLEAN**, so an option id
  written unquoted is `True`. See the trap in *Working on the instrument*; the
  loader refuses it now, and refuses an unknown key on an option too.

### Write Mapped[Optional[int]]

- Write `Mapped[Optional[int]]`, never `Mapped[int | None]`, on any Python below
  3.10: SQLAlchemy resolves those annotations at mapping time, so
  `from __future__ import annotations` does not save you. (Moot at 3.14, but the
  reasoning generalises.) **`UP045` and `UP006` offer to make the change and
  are refused per-file in `pyproject.toml`**: a linter is the wrong reason to
  alter how a mapped column is declared, and the day it is altered it should
  be by somebody who has run the store's tests against it on purpose.

### alembic revision --autogenerate emits nullable=False with no server default

- `alembic revision --autogenerate` emits `nullable=False` with no server
  default, which SQLite refuses on a table that already has rows.
