# A unified preset capture — design, 2026-08-12

**Asked for by the owner**, arrived at through a live conversation rather than
a cold ask: mid-way through kicking off an overnight, from-scratch scan
(`scan_presets.py` → `capture_raw.py` → `scan_formulas.py`, chained), the
owner asked *"wouldn't it have made more sense to scan all midi things in one
sweep and store raw?"* — correctly identifying that the three-phase chain
recalls every preset three separate times when one recall could serve all
three purposes. This design replaces phases 2 and 3 of that chain with one.

---

## 0. What the owner decided

| | |
|---|---|
| **Scope** | Replace `capture_raw.py` and `scan_formulas.py` going forward — not a third option alongside them |
| **Storage** | One continuous raw capture per preset, in the existing `Preset.raw`/`RawCapture` column — no schema change |
| **Implementation shape** | Extend `capture_raw.py` itself (its `capture_slot()`), not a new standalone script — `report`/`plan`/`redecode`/`dump` need no changes at all, since the storage format doesn't change |

---

## 1. Why this is one recall, not three

`scan_presets.py` (phase 1, unrelated to this design — still the tool that
discovers which slots are placed and learns their names/addresses in the
first place) is unaffected. What this design replaces is phases 2 and 3:

- **`capture_raw.py run --stream 19`** today: recall, ask `ccFormSel(1)` +
  `configToMidi`, store the raw bytes and decoded config. One formula (A)
  comes along for free; nothing else does.
- **`scan_formulas.py run`** today: recall the SAME preset AGAIN, ask
  `configToMidi` (no formula cursor) to learn which formulas the cells
  reference, then for each one NOT already known, ask `ccFormSel(n)` +
  `configToMidi` and decode the answer — never storing the raw bytes, only
  the decoded summary.

Both need the SAME thing first — a clean recall, settled and quiet — and
both then make a sequence of asks against the SAME loaded preset. There is no
reason those need to be two separate recalls. `osmose/wire/dump.py`'s
`decode()` already demultiplexes multiple `ccFormSel`+stream-19 blocks
correctly within one continuous message list (verified by reading it, not
assumed): every time a new `ccFormSel` arrives, `dump.formulas[selector]`
starts filing under that key. So one recall, followed by the ordinary ask and
then a chase of every additional formula the cells reference, is already
something the decoder can make sense of — nothing there needs to change.

---

## 2. Per-slot flow

Replaces the body of `capture_raw.py`'s `capture_slot()`:

1. Recall `(bank, program)`. Wait until settled and quiet (unchanged —
   `SCAN_SETTLE_S`/`SCAN_QUIET_S`/`SCAN_SLOT_TIMEOUT_S`, same constants
   `scan_presets.py`/`scan_formulas.py` already share via
   `osmose/core/timing.py`).
2. Drop whatever the load volunteered (unchanged — the same configuration
   without formulas, already superseded by what's about to be asked for).
3. Ask the ordinary config: `ccFormSel(1)` + `configToMidi` (unchanged from
   today's `capture_raw.py` — this already yields formula 1's data as a side
   effect). Validate this ask exactly as today: single terminator, message
   count in the expected config range, name matches what the database
   expects, retry once on a complaint. This is the one ask whose correctness
   the whole slot depends on — the formula chase that follows only makes
   sense once the ordinary config decoded cleanly.
4. Decode enough of the response to read `formulas_used(dump.cells)` — the
   same function `scan_formulas.py` already calls, unchanged.
5. For **every** DISTINCT formula the cells reference — **not only the ones
   §3's resumability check found missing**, all of them, every time a slot
   is visited — send `ccFormSel(selector)` + `configToMidi` and **append the
   raw response bytes onto the same accumulating buffer** the ordinary ask
   started. §3 decides WHETHER a slot is touched at all; once it is, this
   step is unconditional, because a capture that chased only the gap would
   be a partial top-up wearing a complete capture's own
   `raw_authoritative=True` flag (see §4 — that flag is what disables the
   store's one guard against writing something smaller over something
   bigger, and it is only truthful when the buffer being written really is
   everything, not everything the last visit happened not to have already).
   Lighter validation than step 3's: a formula ask that gets no stream-19
   answer at all is logged and skipped (matching `scan_formulas.py`'s
   existing `read_one_formula` behaviour) — it does not abort the whole
   slot, and it does not retry, since a single missing formula among a
   preset's fifteen-to-thirty is recoverable on the next run the same way
   `scan_formulas.py`'s own trouble list already is; "recoverable on the
   next run" means the next FULL visit re-asks everything and so picks up
   the gap along with everything else, not that the next visit tops up only
   the gap.
6. Decode the WHOLE accumulated buffer once, and build ONE `RawCapture`
   covering the entire session (`data`, `messages`, `streams`, `bursts` all
   computed from the full accumulated byte stream — see §4 for why `bursts`
   needs care here).
7. One `db.record()` call, carrying both `raw=` (the combined capture) and
   `formulas=` (built via the existing `formula_macros()`/`formula_config()`
   decode per selector, exactly as `scan_formulas.py` already does).

---

## 3. Resumability

Before touching hardware for a slot, check whether its EXISTING stored data
already covers it — **on BOTH axes, not formulas alone**: a raw capture
worth the name must exist at all (mirroring `capture_raw.py`'s own existing
`slots_without_raw()` — a missing or stub-sized capture counts as absent,
exactly as it does today), AND its EXISTING cells' formulas must already be
held (mirroring `scan_formulas.py`'s own `missing_formulas()` check, reused
as-is). A slot that is already fully covered on both axes is skipped
outright: no recall, no traffic. **A slot with a snapshot but no raw bytes —
which, before this design, was true of every slot no scan had targeted with
`--stream 19` — must not read as "covered" just because it has nothing left
to chase; §2 step 4 needs a real recall to even learn what its cells
reference.**

A slot that needs anything gets one full fresh recall-and-capture — not a
partial top-up mid-session, and see §2 step 5: this is what makes the
per-visit chase unconditional rather than gap-filling. This matches
`capture_raw.py`'s existing per-slot granularity: an interruption (crash,
Ctrl-C, a stuck instrument) costs at most the ONE preset in flight, never
the run, because every previously-completed preset already committed via
its own `db.record()` call. Re-running the tool after an interruption picks
up exactly where it left off, for the same reason
`capture_raw.py`/`scan_formulas.py` already do.

---

## 4. `RawCapture.says_more_than()` needs a different write path here

**A real correctness risk, not a style preference.** `RawCapture`'s existing
comparison logic (`osmose/store/presets.py`) has a rule — *fewer bursts
wins* — built specifically to reject the historical bank-34 double-burst
fault (an announcement and a config landing in one capture, which is strictly
WORSE despite having more messages). But `RawCapture.streams` only records
WHICH stream numbers appeared, never how many formula blocks are inside
stream 19 — a capture with 1 formula chased and a capture with 20 chased
report an IDENTICAL `streams` tuple. Under the existing comparison, once
streams tie, fewer bursts wins — and for this new capture shape, MORE bursts
legitimately means MORE formulas chased. Applied unmodified, the existing
logic would prefer a LESS complete capture over a MORE complete one the
first time a re-run tries to improve on a partial prior capture.

**Resolution**: bypass `says_more_than()`'s generic comparison for this write
path entirely, rather than trying to make one method correctly serve two
different meanings of "more bursts." §3's own pre-capture completeness check
already decides whether a slot needs (re)capturing before any hardware is
touched — by the time this flow is about to write, it already knows the new
capture is an improvement, so the write should be unconditional rather than
re-litigated through a heuristic built for a different fault entirely.
`capture_raw.py`'s OWN capture path (being retired) can keep using
`says_more_than()` unchanged if it's kept around for any reason; this is
scoped narrowly to the new combined-capture write.

---

## 5. Hex console output

Carries over `OSMOSE_PRINT_RAW_HEX` unchanged from tonight's addition to
`capture_raw.py` — one hex line per MIDI message, gated behind the env var.
Since the formula-chase messages are part of the same accumulating buffer,
they're covered automatically; no separate flag needed.

---

## 6. What doesn't change

`capture_raw.py`'s `report`, `plan`, `redecode`, and `dump` subcommands need
NO changes — they all operate on `Preset.raw` and `db.record()`'s existing
shape, neither of which changed. `Link`, the CLI scaffolding, the
preflight/lock/refuse-if-busy checks, and the `run` subcommand's
slot-selection logic (`slots_for`) all carry over unchanged; only
`capture_slot()`'s body grows the formula-chase loop described in §2.

`scan_presets.py` (phase 1) is unaffected — it remains the tool that
discovers slot/name/address identity in the first place, which this design
doesn't touch.

---

## 7. Deferred / explicitly out of scope

- **Retiring `scan_formulas.py` from the repo.** Per this project's own
  convention (CLAUDE.md's Conventions section on stale documents and code):
  once this replacement is built and proven, `scan_formulas.py` can be
  removed with a pointer left where a reader would look, its reasoning
  preserved in git history. Not done as part of this design — a follow-up
  once the new capture path is confirmed working on real hardware.
- **Deeper formula geometry** (the 79-id-per-formula wire capacity vs. the
  16 fields this project currently decodes via `formula_config()`/
  `formula_macros()`) — a separate, already-noted gap from earlier this
  session, explicitly out of scope here. This design captures raw bytes for
  every formula a preset uses; DECODING more of what's already captured is
  a future, no-hardware-needed pass (`redecode` already exists for exactly
  that reason).
