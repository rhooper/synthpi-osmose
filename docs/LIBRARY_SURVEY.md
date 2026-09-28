# Library survey — do the presets use the extended macros?

**Question (E0).** Does the preset library actually use the extended macros
m7–m90, and does any preset *name* one? Direction B of the live-editing plan —
surfacing m7–m90 as a tenth page — is gated on this, with a numeric bar: build
it if **at least one preset in ten** sets an extended macro away from its
resting value, otherwise a read-only display is the whole of the answer. A tab
that is empty on 600 of 609 presets has not earned a tenth of the tab strip.

Read-only analysis, 2026-08-01, against the Pi's live library. No MIDI was sent
and nothing was written.

---

## Verdict

**The bar is not met, and it is not close.** Eleven of 596 cached presets —
**1.8%** — set any extended macro away from rest. Ten of those eleven are one
designer's contiguous block of ten (`va bass 1` … `va pads 3`, bank 34 slots
85–94, all by G. Bonneau), plus `saxman` at 34/62 by the same author. The other
585 presets leave every extended macro they can be seen to hold at exactly
`zero14`. This is one person's ten-preset series, not a practice the library
follows.

**No preset names an extended macro.** Across all 596 control texts there are
exactly ten distinct keys — `i`, `ii`, `iii`, `iv`, `v`, `vi`, `g1`, `g2`, `C`,
`A` — and nothing else. Not one `m7=`, not one key of any other shape. This pass
is not limited by the decode collapse described below, so it is a complete
answer for the whole 1–90 range.

**Do not build Direction B as a tenth page.** Even a read-only display would be
blank on 98% of the library, so if anything is shown at all it should be
conditional on the preset actually setting one, and it belongs beside the
existing patch detail rather than in the tab strip.

**The honest caveat, and it is a large one.** The value pass can only see
**m49–m90**. For **m7–m48 there is no data at all** — not "no usage found", but
*no measurement*, because the values were destroyed at decode time and every
cached snapshot predates the field that would have preserved them. To overturn
the verdict, m7–m48 would have to be set by at least 49 further presets that set
nothing in the upper bank. Nothing observed suggests that, but nothing observed
rules it out either. See *What this cannot answer*.

---

## The data

| | |
|---|---|
| Database | `synthpi:~/osmose/preset_database.db`, opened `mode=ro` through a URI |
| Rows | 640 — five banks of 128 |
| Named presets | 609; the other 31 slots are the known-empty tail of bank 34 |
| Cached snapshots | **596**, all of them real dumps (488–2137 messages; the stub test is `< 100`) |
| Named but not yet dumped | 13 |

The repo's own `preset_database.db` holds 701 rows and **zero** snapshots, and
the tracked `preset_database.json` carries none by design, so neither can answer
any of this. The Pi is the only copy of the library that can.

---

## Method

Three passes, and they can see different amounts of the question. The
differences are the whole substance of this document, so they are stated before
the numbers.

### (a) Values — and why they only speak for half the range

`Dump.ch1_cc` is keyed by **CC number**, and the two extended macro banks
**share** CC 40–63 and 102–119: m7–m48 arrives behind prefix CC 86, m49–m90
behind prefix CC 97. Confirmed against the committed capture — exactly 48
messages of CC 86 and 42 of CC 97, one immediately before each macro CC, no
strays — and the **86 bank is swept first**, so by the time a snapshot is
written `ch1_cc[40]` holds m49's MSB and m7's has been overwritten.

`macro_lsb` does not rescue this, and it is worth being precise about why. It
stores the *low* seven bits keyed by `(prefix, msb_cc)`, so m49 can be
reconstructed in full as `ch1_cc[cc] << 7 | macro_lsb[(97, cc)]` — but the *high*
seven bits still go through `ch1_cc`, which still collapses. m7's MSB is gone
whether or not its LSB was kept. In any case the point is moot for this survey:
**zero of the 596 snapshots carry a `macro_lsb` at all**, because the field
postdates every one of them.

A second reason values are weak evidence, in both directions: a macro resting at
`zero14` (0x2000, MSB 64) is byte-for-byte identical to one nobody ever wired
up. **Value can prove use, never disuse.** And an MSB one step off centre — 63 or
65 — is at most 256 of 16384 from the centre, and the LSB that would pin it down
is exactly what the collapse destroyed, so `|msb − 64| == 1` is reported but not
counted as deliberate. It happens not to matter: the same eleven presets are
flagged under either reading.

One CC is ambiguous on its own. **CC 117 is m46, m88 *and* the once-per-second
DSP ping.** A dump takes ~1.4 s, so a stray ping can land inside one and be
written to `ch1_cc[117]` by a decoder that has no way to tell it from the sweep's
own message. It is reported separately. Nothing rests on it — every preset it
flagged was already flagged by other CCs.

### (b) Names — a complete answer

`control_text` is stored verbatim, so this pass is untouched by the collapse.
`parse_macro_labels` matches only `i|ii|iii|iv|v|vi|g1|g2` and drops everything
else **without a word**, which means the library-wide "every preset has exactly
six macro names" was never a finding — it was a property of the parser. So the
survey extracts *every* `key=` token instead of looking for expected ones, and a
key nobody has a parser for would still appear.

Fields are split on whitespace **and NUL**: `decode` strips only *trailing*
padding zeros, so an interior one would survive into the stored text and a
whitespace-only split would swallow the field behind it. In this library there
are none — the separators present are space, newline and a single tab — but the
extractor should not be the reason a finding is missed. Verified against a
synthetic text carrying `m7=` behind a NUL and `m46=` behind a newline; both are
extracted, and `parse_macro_labels` returns neither.

### (c) References — the pass that should have worked

`s_Form_Poke` ids 27, 28 and 29 are `idXMacr` / `idYMacr` / `idZMacr`, and their
value **is a macro number over the whole 1–90 range** — 0 for none, 1–6 for
i–vi, 7–90 for m7–m90. `matrix_names.py` calls this "the ONLY place a preset says
which of the 90 it uses", and it is right. Stream 19 sends each id at most once
per dump, so unlike `ch1_cc` nothing collapses. It would have answered for
m7–m48 directly.

**Stream 19 appears in none of the 596 snapshots.** Every snapshot's stream set
is some subset of `(0, 1, 2, 3, 4, 5, 6, 11, 12, 14, 15, 20)`; 19 is never among
them. The committed `config-dump-with-formulas-the-analog.json` (off the tree since 2026-09-28 — the private osmose-data repository's fixtures/, and git history) carries it — its
filename says so — because it was captured deliberately, not from an ordinary
preset load. The header's description of `matRefresh` as retransmitting "matrix,
current formula, text" explains it: a formula section is only sent when the
device has one selected, and it would be **one** formula out of the preset's 44
even then.

So the pass returns nothing, and re-scanning would not change that. **The one
place a preset says which macros it uses is not transmitted on a preset load** —
which is a limitation of the whole library, not of this survey, and is not
recorded anywhere else.

---

## Results

### (a) Values — m49–m90 only

**11 of 596 presets (1.8%)** set at least one of m49–m90 away from `zero14`.
Every one of the 596 snapshots carries all 42 upper-bank MSB CCs, so the
denominator is sound — no preset was skipped for want of data.

| Preset | Slot | Author | Upper-bank macros clearly set |
|---|---|---|---|
| `saxman` | 34/62 | G. Bonneau | 3 |
| `va bass 1` | 34/85 | G. Bonneau | 12 |
| `va bass 2` | 34/86 | G. Bonneau | 11 |
| `va brass 1` | 34/87 | G. Bonneau | 11 |
| `va keys 1` | 34/88 | G. Bonneau | 14 |
| `va keys 2` | 34/89 | G. Bonneau | 15 |
| `va keys 3` | 34/90 | G. Bonneau | 14 |
| `va leads 1` | 34/91 | G. Bonneau | 12 |
| `va pads 1` | 34/92 | G. Bonneau | 14 |
| `va pads 2` | 34/93 | G. Bonneau | 13 |
| `va pads 3` | 34/94 | G. Bonneau | 11 |

Twenty of the 42 upper-bank macros are set by at least one preset — m54, m58,
m60–m63, m66, m68–m71, m73, m74, m78, m80–m83, m89, m90. The values are not
timid: 127, 8, 27, 110, 125. These presets genuinely use the extended macros.
That is what makes the result interesting rather than merely negative — the
capability is real and demonstrated, and the library still almost never reaches
for it.

Ten of the eleven are contiguous, identically templated and by one author. Read
as designs rather than as rows, this is **two** uses of the extended macros in a
library of 609.

The two committed raw captures are the only place both banks are visible, and
they agree. `fat model d`: nothing away from rest in either bank. `the analog`:
one, m46 at MSB 90 — which is CC 117, the DSP ping, so even that single
lower-bank sighting is ambiguous.

### (b) Names — the whole 1–90 range

Ten distinct keys, across all 596 control texts, and **no unknown key of any
kind**:

| Key | Presets | | Key | Presets |
|---|---|---|---|---|
| `C` | 596 | | `A` | 586 |
| `i` | 595 | | `g1` | 494 |
| `ii` | 595 | | `g2` | 490 |
| `iii` | 595 | | `v` | 101 |
| `iv` | 595 | | `vi` | 100 |

590 presets name six macros, five name five, and one names none — `empty` at
31/15, which is a genuinely blank preset carrying only `C=UT` and
`A=A.Nonymous`. The `g1`/`g2` spelling outnumbers `v`/`vi` by 494 to 101, which
is the split `_MACRO_KEYS` already handles and is worth knowing is that lopsided:
a parser that knew only the `v` form would come up empty on five presets in six.

**Nothing names an extended macro.** This is now measured rather than assumed,
and it settles the second half of E0 for the whole range.

### (c) References

Nothing to report — stream 19 is absent from all 596 snapshots.

---

## What this cannot answer

**m7–m48 is unmeasured, not unused.** The distinction matters because the two
would be written up identically and only one of them is true.

- The MSBs were overwritten by the m49–m90 sweep before the snapshot was
  written, so they are not recoverable from the database by any amount of
  re-reading.
- No snapshot carries `macro_lsb`, and it would not be enough if they did — it
  keeps the LSB, and the MSB is the part that collapses.
- The formula stream, which names macros across the whole range and would have
  sidestepped all of this, is never sent on a preset load.

To clear the one-in-ten bar the library would need ≥60 presets setting an
extended macro. Eleven are known. The remaining ≥49 would all have to live in
m7–m48 **and** set nothing at all in m49–m90 — the eleven that do use the
extended macros use the upper bank freely, so a designer confining themselves
strictly to the lower half would be a different habit from any observed here.
Possible; unevidenced.

**What would settle it**, if the direction is ever revisited:

1. Change `wire/dump.py` to key the extended MSB by `(prefix, cc)` as
   `macro_lsb` already keys the LSB — the prefix is in hand at that point, so it
   costs a dict write. Until that exists, no capture taken by this code can
   answer for m7–m48 either.
2. Re-scan, or simply recall a sample of a few dozen presets, and re-run pass
   (a) over the lower bank. A sample of 60 spread across the five banks would
   bound the lower-bank rate well enough to close the question; a full re-scan
   is 20 minutes of audible work and is not needed for a yes/no.

---

## Other findings from the same sweep

**The cell-less snapshots are not empty patches, and the distinction is now
quantified.** 378 of the 596 snapshots carry no patch points because they
predate the `cells` field, and the cutover is unambiguous: the last cell-less
snapshot is `2026-07-31T00:44:49Z` and the first cell-bearing one is
`2026-07-31T16:54:20Z`. By bank: 30 and 34 have patch points, **31, 32 and 33
have none at all** (372 presets). Any survey of patch density has to exclude
them, or it halves every statistic it reports. Among the 218 that can speak the
distribution is min 16, median 68, max 132 — and **not one is empty**. The
badge's "genuinely empty matrix" case, which `_apply_dump` is careful to guard
for, has not yet been observed in this library.

**Bank 34's snapshots are about twice the size of everyone else's.** Median 1478
messages against 672–682 for banks 30–33, with the *same* stream sets, the same
72 matrix pokes and the same channel-1 CC count. Content does not explain it;
two dumps landing in one collection would. The decoded values are sound — every
one of the 596 snapshots' `preset_name` matches its row's name, so no collection
merged two *different* presets — but it means the quiet-gap guard did not hold
on the 2026-08-01 run, and bank 34 is storing roughly double what it needs to.

**No two presets in the library share a name.** The only repeated "name" is the
empty string, across bank 34's 31 unnamed tail slots. `_absorb_unplaced` removes
only the addressless copy of a duplicate on the grounds that "two banks
legitimately share names" — a sound defensive rule, but worth recording that in
this library the collision it guards against has never occurred, so the
safeguard is untested against real data.

**42 of the 640 rows have no author recorded** — the 31 unnamed slots and eleven
named presets — and ten of the 596 control texts carry no `A=` line at all.

**`matrix_names.py` overstates the resting-value observation.** Its note reads
"all 84 of m7..m90 sit at `zero14` in every capture on this desk", which is true
of the two committed captures and false of the library — eleven presets
contradict it, one of them setting fifteen upper-bank macros clearly. The
reasoning built on it still holds (value cannot distinguish wired-and-at-rest
from never-used, for the other 585), but the observation itself should be read
as "almost always" rather than "always".

---

## Reproducing

**`scripts/survey_library.py` is archived as of 2026-08-06** — the
question above is answered, and the one thing left open (the m7-m48 gap,
below) is conditioned on a recommendation revisit that has not happened.
`git log --follow -- scripts/survey_library.py` retrieves it if that
changes. For the record, it was stdlib only (ran under the Pi's venv without
the `osmose` package importable) and opened the database read-only through a
URI because the surface is normally running against that same file.

Its `--capture` mode paired each fraction prefix with the MSB that follows it,
which is possible before the decode and impossible after. It was the only part
of this survey that could see the lower bank, and it is why the two committed
fixtures are cited above rather than the database.
