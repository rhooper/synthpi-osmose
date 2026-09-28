# A preset archive format — design, 2026-08-11

**Asked for by the owner**: a JSON Schema for Osmose preset dumps that
captures everything — formulas, config, preset info, patch matrix — usable to
archive/publish the firmware's factory presets, at least internally. Sharing
externally is still pending Haken's own permission, so this design treats
"internal, private-repo, ready to share the day permission arrives" as the
actual target rather than "public today."

While scoping this, the ask grew to include retiring `preset_database.json`
(the existing tracked export) in favour of the new format, one file per
preset.

---

## 0. What the owner decided

| | |
|---|---|
| **Schema scope** | Wire/protocol truth as the base (what the device itself reports), with a local extension layered on top for this app's own bookkeeping (`bank`/`program`, `favourite`, capture provenance) |
| **Raw MIDI bytes** | Included in the base schema, alongside the decoded reading — bit-exact provenance, not just the decode |
| **Single vs collection** | A single-preset schema is the unit of truth; a thin wrapper composes many |
| **Repo location** | Stays inside `synthpi-osmose` for now; no new repo until there's a real reason for one |
| **Generation approach** | Hand-authored schema as the real external contract, plus a generated/tested exporter function that transforms internal storage into that shape (not pure introspection, not a validator-checked hand copy with no exporter) |
| **Export mechanism** | Free functions, not methods on the SQLAlchemy-mapped `Preset` class — matches this project's own established pattern (`Row`/`_detach()`/`snapshot_from_dump()`) for avoiding detached-instance failures |
| **Function shape** | Dict-returning (`to_wire_dict`/`to_archive_dict`), not string-returning — a plain dict of already-JSON-native types feeds `json.dumps()` directly with no custom encoder, which is the actual "standard `json.dumps()`-compatible" shape |
| **`preset_database.json`** | Retired. Replaced by one file per preset under `presets/`, git-tracked, for diffability and partial loading |
| **Historical dedup test coverage** | `test_library.py`'s addressless/duplicate-row tests move to a small synthetic fixture, decoupled from the real export — they pin a database bookkeeping bug, not preset content, and addressless rows aren't archive-eligible anyway |

---

## 1. The field split: wire truth vs. this app's own bookkeeping

The app already decodes a preset into layers (`Preset.snapshot`, `Preset.formulas`,
plus row metadata in `osmose/store/presets.py`). The schema formalises that
split rather than inventing a new one — with one correction the protocol
itself forces:

**`bank`/`program` are NOT wire truth.** A config dump never states its own
slot — the project's own documentation is explicit that nothing in the
protocol says which slot a dump came from. We only know a preset's address
because *we* did the recall and tracked what we asked for. So the address
belongs in the local-extension tier, alongside `favourite` and capture
timestamps, not in the base "what the device said" tier.

- **Base — `osmose-preset.schema.json`.** Everything one config dump answers
  for: `preset_name`, `control_text` (+ derived `author`/`tags`/`macro_names`),
  `config` (the 72 stream-20 ids — renamed from the internal `Dump.matrix`,
  see §2), `cells` (the patch matrix), `macros` (1–90, 14-bit), `macro_lsb`
  (fractions), `ch1_cc`/`ch16_cc`, `formulas` (decoded per-selector
  operator/blend/shape/macro-assignment), `firmware`/`hardware`,
  `streams_seen`/`complete`/`message_count`, and the raw MIDI capture
  (base64) it was decoded from.
- **Local extension — `osmose-preset-archive.schema.json`.** `allOf`-composes
  the base and adds `bank`, `program`, `favourite`, `captured_at` (renamed
  from the internal `snapshot_at`), and capture provenance (format, burst
  count — mirroring `raw_meta`). The internal SQLite row `id` stays out: it's
  a database detail, not a fact about the preset.
- **Collection — `osmose-library.schema.json`.** A thin **index**, not a
  container: `{schema_version, exported_at, firmware, app_version, presets:
  [{bank, program, name, file}, ...]}`. `presets` here is a list of
  lightweight references (address, name, and the relative filename under
  `presets/`) — never full embedded preset objects, which would defeat the
  entire point of one-file-per-preset (§6/§7). Written alongside the
  per-file archive as `presets/index.json`, so a consumer that only needs
  "what's here and where" never has to open all 610 files, while one that
  needs full content (e.g. the migrated `import_json`) globs the directory
  directly and doesn't depend on the index at all.

---

## 2. Field-by-field reshaping

A few internal shapes are JSON-round-trip conveniences for a SQLite column,
not a publish-worthy format. The exporter (§4) is where the difference gets
resolved:

- **`cells`**: internal storage packs a patch point as `"13,28": [5, 0, 0, 0]`
  (a stringified tuple key, because JSON has neither integer nor tuple keys).
  The archive shape is an **array of objects**:
  `{"row": 13, "col": 28, "value": 5, "muted": false, "dec_hi": 0, "dec_lo": 0}`.
  Arrays validate and iterate more naturally than compound-key maps, and let
  `row`/`col` carry real `minimum`/`maximum` bounds in the schema.
- **`matrix` → `config`**: the internal `Dump.matrix` field name is an
  artifact of the wire's own `s_Mat_Poke` stream name and actually holds the
  72 CONFIG stream-20 ids — the patch matrix itself is `cells`. Publishing it
  as `matrix` would mislead any outside reader; the rename costs nothing.
- **`macros`, `ch1_cc`, `ch16_cc`, `macro_lsb`**: stay as sparse objects keyed
  by stringified numeric id (`patternProperties` in the schema), since these
  are small-bounded-domain lookups and JSON has no integer keys regardless of
  shape chosen.
- **`formulas`**: keeps its `{selector: {macros: {...}, config: {...}}}`
  shape, plus the human-readable letter (`"A"`, `"V'"`, etc.) alongside the
  numeric selector — `patch_points.formula_list()` already has that mapping,
  and it makes the archive readable without cross-referencing a table.
- **`firmware`/`hardware`**: promoted to plain top-level strings (`"10.52"`,
  `"Osmose"`), reusing `Dump.firmware_text`/`hardware_name` rather than
  making a reader dig them out of `ch16_cc`.

---

## 3. Versioning

Matches `docs/api/osmose-control.schema.json`'s own convention: `"$schema":
"https://json-schema.org/draft/2020-12/schema"`, `"$id":
"https://synthpi-osmose.invalid/<filename>"`. The library wrapper carries
`schema_version` (semver for the archive format itself), `exported_at`,
`firmware`, and `app_version` (this project's own `git describe`), so a
future reader knows which protocol understanding and which app build
produced a given file.

---

## 4. The export mechanism

`osmose/core/archive.py`, free functions operating on a `Preset` row while
its session is open:

```python
def to_wire_dict(row: Preset) -> dict: ...    # reads row.snapshot/formulas/raw
                                                # immediately, reshapes per §2
def to_archive_dict(row: Preset) -> dict: ...  # to_wire_dict(row) +
                                                # bank/program/favourite/captured_at
```

Not methods on `Preset` itself. `Preset` is a SQLAlchemy-mapped class, and
this project has already been burned by giving mapped instances behaviour
that only works while a Session is open — it's the entire reason `Row` exists
(`osmose/store/presets.py`'s own docstring: *"The UI outlives any session and
touching an expired ORM instance raises, so nothing mapped ever leaves this
module."*). `Preset.raw` is additionally a `deferred=True` column, so the
exporter has to touch it explicitly before the row can detach regardless of
where the code lives — easier to see and get right in a standalone function
than hidden inside a method callable from anywhere.

**Lives in `core/`, not `store/`.** `tests/test_layering.py` enforces a hard
rule this project already relies on: `store/` may reach nothing of ours but
the logger, specifically never `core/` or `wire/`, because the preset
database is the one thing here that outlives a process and a store that
could call into the device model is a store the device model can be
refactored into corrupting. The exporter needs `dump_from_snapshot` and
`parse_author`/`parse_macro_labels`/`parse_tags` (all `core/state.py`) to
decode a snapshot at all, so it cannot live beneath that boundary — `core/`
is the layer explicitly allowed to reach both `wire/` and `store/`, which
several existing files (`osmose/core/engine.py`, `osmose/core/scanner.py`)
already do the same way. Discovered mid-implementation rather than during
this design's own review; corrected here for anyone reading this spec after
the fact.

Both functions return plain dicts of already-JSON-native types (str / int /
float / bool / None / list / dict) — not JSON strings. `json.dumps(to_archive_dict(row))`
works with zero custom encoder, because every value was already shaped to be
JSON-native by construction. This matches the project's existing naming
(`Row.to_dict()`, `snapshot_from_dump()` — the latter's own docstring calls
its return value "something JSON can hold", i.e. a dict, not a string) and is
the literal meaning of "standard `json.dumps()`-compatible": the exporter's
job stops at producing the dict, not at producing text.

---

## 5. Eligibility and absence

- Only presets with a non-null `snapshot` are archive-eligible. Known-empty
  slots (name `NULL`, snapshot `NULL`) are skipped entirely — there's nothing
  to say about a slot that was scanned and holds nothing.
- `formulas` is **omitted** (key absent, not an empty object or null) when
  the column is `NULL`, matching the "absent, not zero" discipline the
  decoder already uses everywhere: a silence must not read as a choice. This
  covers both "never scanned" and "genuinely uses no formulas" without
  claiming to distinguish them, since the stored data itself can't.
- `raw` is omitted when a preset predates raw-capture being enabled, for the
  same reason.

---

## 6. File layout

```
docs/schemas/osmose-preset.schema.json          # base: wire truth, one preset
docs/schemas/osmose-preset-archive.schema.json  # + this app's own tracked fields
docs/schemas/osmose-library.schema.json         # collection wrapper (see below)
osmose/core/archive.py                         # to_wire_dict / to_archive_dict
scripts/gen_preset_archive.py            # walks the DB, writes presets/, --check
presets/<bank>-<program>.json                   # one file per placed preset, e.g. 30-000.json
presets/index.json                              # the light index — schema_version/exported_at/
                                                 # firmware/app_version + {bank,program,name,file} refs
tests/test_preset_archive_schema.py             # correspondence test, no jsonschema dependency
```

The **schema files** (small, stable, documentation) and the **`presets/`
archive** (the actual preset content, replacing `preset_database.json`, §7)
are both git-tracked. This reverses an earlier draft of this design, which
had proposed keeping bulk data exports untracked-by-default as a new,
additional artifact separate from the already-tracked `preset_database.json`.
Once the ask became "replace the tracked file," that reasoning no longer
applied — `presets/` inherits the tracked status of the file it replaces.
Worth restating plainly: this means git history will permanently carry full
snapshots and raw MIDI captures for the whole factory library once committed,
which is the same repo-privacy question raised at the very start of this
design (Haken's permission, private-repo status), now attached to the
default-tracked path rather than an opt-in export.

Filenames are zero-padded `bank-program` (`presets/30-000.json` ..
`presets/34-127.json`) — slot is this project's own identity rule for a
placed preset (`UniqueConstraint(bank, program)`), stable in a way a preset
*name* is not (two banks may hold the same name).

---

## 7. Retiring `preset_database.json`

Three research agents read every current consumer in full before this
section was written, rather than guessing from grep hits. Summary, most
important finding first: **nothing found actually requires monolithic
storage.** Every consumer needs "the full collection visible when it's doing
cross-preset work," which a directory of files plus a small loader satisfies
exactly as well as one big file — in `repair_from_archives.py`'s
`--write` mode and in `backup_pi.sh`'s own stated purpose, per-file is a
*better* fit than what exists today.

**The choke point**: `PresetDatabase.import_json`/`export_json` in
`osmose/store/presets.py` are hard-wired to the single-JSON-array shape, and
every consumer funnels through them directly or via the same file shape. This
is the one place that must change — to glob a directory and assemble the
same in-memory row list `import_json` already builds internally, then
everything downstream (including every cross-preset assertion) runs
unchanged, because none of those assertions depend on the file being one
document, only on the full row-set being available together at assertion
time.

**Per-consumer impact:**

| File | Needs whole library? | Impact of the switch |
|---|---|---|
| `repair_from_archives.py` | Yes — name-keyed cross-reference against 529 archives | Read path: glob-and-load, unchanged logic. **Write path improves**: today does a full-document read-modify-write for a handful of matched rows; per-file, only the changed files get rewritten. |
| `survey_archives.py` | Yes — corpus-wide set differences | Read-only; glob-and-load adapter, no behaviour change. |
| `address_space.py` | Yes — global ordering/adjacency/completeness checks | Read-only; glob-and-load adapter, no behaviour change. |
| `recheck_tags.py` | No — filters to ~33 rows immediately | Works as well or better per-file; never wrote the JSON export anyway (writes the live SQLite DB). |
| `probe_standard_midi.py` | Needs a name→(bank,program) index and per-bank enumeration | Works fine once a loader assembles that index from the directory. |
| `render_ui.py` | Yes — populates the whole browser UI for realistic screenshots | Loop-loads all per-preset files into the in-memory `PresetDatabase`, same as today's single `import_json` call. |
| `backup_pi.sh` | The `.db` (not the JSON) is the truly irreplaceable artifact — NULL-name empty-slot scan state, unaffected either way | Its own comments already frame the JSON export as "the copy a human can read/diff" — per-file serves that stated purpose better than the current 670-entry blob (real diffs, selective restore). |
| `tests/test_library.py` | Split — see below | |
| `tests/test_address_space.py` | Yes — every one of its 6 assertions is a whole-corpus statement (global counts, alphabetical-run/inversion detection, bank-boundary crossings, address-space completeness) | Glob-and-load adapter; assertions themselves are unchanged. |

**`test_library.py` splits in two.** Some of its assertions are purely
per-row (the announcement-only-stub check, the underscore-escaped-author
check) and migrate trivially. The heftiest ones — the 670→609 dedup count,
its stability across three repeated imports, and the addressless-row-enriches-
its-placed-twin correlation — are pinning a specific historical bug in
`PresetDatabase`'s two-write-path upsert logic (`observe()` by name,
`_upsert()` by slot), not a fact about preset content. Per the owner's
decision in §0, that coverage moves to a small hand-built synthetic fixture,
independent of the real export or the new archive format. The new archive
only has to represent real, placed, substantive-snapshot presets — addressless
rows were never archive-eligible under this design in the first place (§5).

**Out of scope for this design**: actually rewriting the eight consumer
files and the two `PresetDatabase` methods is implementation work for the
plan that follows this spec, not a decision to make here. This section
exists so that plan can be written with full knowledge of what each file
actually needs, rather than discovering it mid-implementation.

---

## 8. Testing

No `jsonschema` dependency, matching `tests/test_api_schema.py`'s own stated
reasoning: *"the schema is a document for other people's tools, and what this
project needs to know is that it TELLS THE TRUTH... a validator would only
prove the schema is well formed, which a generator emitting `{}` also
manages."* `tests/test_preset_archive_schema.py` instead:

1. Asserts both schema files are valid JSON and declare their `$schema`
   dialect.
2. Runs a **correspondence check** — a small in-memory fixture row through
   `to_wire_dict`/`to_archive_dict`, walking the schema's declared properties
   and the exporter's actual output keys, asserting they agree in both
   directions (no schema property the exporter never populates unless
   explicitly optional; no exporter key with no matching schema property).
3. A handful of hand-rolled type-shape spot checks (a `cells` entry's
   `row`/`col` are integers in bounds, a `macros` key matches the expected
   pattern).

Uses the existing pytest fixture conventions (small, hand-built rows), not
the real 610-preset library — the real library stays a live `report`/`export`
concern (§9), not a test dependency.

---

## 9. Generator script

```
python3 scripts/gen_preset_archive.py report              # NO WRITE — counts, size estimate, what's missing
python3 scripts/gen_preset_archive.py export               # writes presets/, the whole library
python3 scripts/gen_preset_archive.py export --bank 34 --program 60   # one preset, for spot-checking
python3 scripts/gen_preset_archive.py export --check       # is presets/ current against the DB?
```

---

## 10. Deferred / explicitly out of scope

- **Sharing with Haken.** This design produces something ready to share the
  day permission is confirmed; it does not seek or assume that permission.
- **A separate repo.** Per §0, stays inside `synthpi-osmose` until there's a
  concrete reason to split it out.
- **Mopping up the 29 "trouble" slots** from the formula scan that completed
  earlier this session (announcement-only dumps, one that never settled).
  Unrelated to this design; costs another ~3h hardware pass with no
  per-slot targeting available in `scan_formulas.py` today. The owner's call,
  separately.
- **The `.sync-conflict-*` files** found scattered through the tree
  (including inside `docs/superpowers/specs/` itself) during this session's
  research — a filesystem-sync-tool artifact from earlier today, not
  git-tracked, unrelated to this design, and not investigated further here.
