# 529 Osmose factory presets, on disk, decoded

Written 2026-08-02, from
`ref/Haken Editor 1052/HE/Firmware/SysPresets/Osmose/` — 529 `.mid` files, one
per Osmose factory preset, shipped by Haken Audio inside the Haken Editor 10.52
download.

**Until this, the project had four captures.** It now has 529 presets' worth of
configuration, on disk, with no instrument in the room and no wire time spent.
Everything below is arithmetic over files, so it can be re-run and cannot go
stale silently:

```bash
python3 scripts/survey_archives.py                    # every section
python3 scripts/survey_archives.py mat mono cells      # named ones
python3 scripts/archive.py "<one file>.mid"            # one preset
python3 scripts/repair_from_archives.py               # §2's comparison
python3 scripts/verify_archive_ids.py                 # §4.2's 156
```

**`survey_archives.py` DOES NOT REPRODUCE §2, and the header said it
reproduced everything.** It joins on NAME against all 670 export rows — the
exact flawed join §2 exists to retract, since 61 of those rows carry no address
and every one shares its name with a placed row — so run today it names the six
presets §2 says are complete. `repair_from_archives.py` is what matches the
PLACED row, and it is what §2 itself cites at the point of the retraction. The
two are separated here because a reproduction command that reproduces a
retracted finding is worse than none.

Marked *proven*, *inferred* or *untried* throughout, as
`docs/WHAT_IS_ADJUSTABLE.md` does. Where the corpus contradicts something this
repository already says, it is called out in **bold** and the old claim is
named.

---

## 0. Which instrument this is about

The Haken Continuum and the Expressive E Osmose are different instruments; the
Osmose licenses the **EaganMatrix** sound engine. Most of the Haken Editor tree
is about Continuums, and inferring across that boundary is exactly the kind of
mistake this document is trying not to make.

**This corpus is on the Osmose side of the line.** The directory is named
`SysPresets/Osmose` by the vendor, the files are the Osmose's own factory sound
set, and `fat model d` — one of them — matches this project's capture of the
same preset off the instrument exactly (§2). Nothing here is compared against
anything from elsewhere in the tree. The one place a Continuum could still be
hiding is §5's "no factory preset ever sets this", which cannot distinguish
*always at its default* from *not implemented on an Osmose*; those are flagged
where they occur.

The header used throughout is the vendor's own copy at
`ref/Haken Editor 1052/HE/User Guides/HakenMidi.h`, version **10.52** — a
better source than the third-party mirror `WHAT_IS_ADJUSTABLE.md` cites, and
the same version.

---

## 1. THE HEADLINE, AND IT IS A CORRECTION

**These files are not dumps, and `osmose.wire.dump.decode` reads one as
nothing at all.** They are the Haken Editor's *archive* format — what
HakenMidi.h calls "a preset in a .mid file". Fed one directly, our decoder
finds no `sData`, no `s_Mat_Poke` stream, no patch points and no terminator,
and returns an **empty `Dump`** — no exception, no warning, no empty-looking
output. It is the shape of failure this repository has been bitten by before:
a reader that finds nothing and reports the source as having said nothing.

Three differences, all *proven*:

| | wire (a configuration dump) | archive (a `.mid` preset file) |
|---|---|---|
| bulk data | `0xAF` poly pressure, **two** 7-bit bytes | `0xDF` channel pressure, **one** byte |
| configuration | `ccStream 20` then `(id, value)` pairs | **the id is the CC number**, on ch16 and ch15 |
| patch points | ch16 `ccRow`/`ccCol`/`ccMatVal` (40/41/44) | **ch15** CC 102/103/104 |
| `ccMatVal` | `matA_..matV_` occupy 23..44 | that bank does not exist; 23 is `matW` |
| completeness | states all 72 matrix ids, every time | **only what differs from default** |

**Channel 15 does not exist in the protocol HakenMidi.h documents.** In an
archive it carries every patch point and every formula. 138,493 of the corpus's
244,900 messages are on it.

`scripts/archive.py` translates an archive into the wire form so that
**one** decoder reads both. Its header states, line by line, which rule is
proven and how.

### The completeness caveat governs every number in this document

HakenMidi.h:391 — *"only parameters that differ from default are included; this
is also true for archives"*, and :393 *"unused formulas/graphs/properties are
omitted"*. So **absence is silence, not a value.** "Poke 45 appears in 10 of
529" means ten presets moved it; it does not mean the other 519 hold zero, and
the file cannot say what the default is. This is the exact inverse of a dump,
and it is why the corpus is strong evidence about *what varies* and weak
evidence about *what a thing is set to*.

---

## 2. The decoder is right, checked 529 ways

*Proven.* All 529 files translate and decode. 529 of 529 carry an `s_ConText`
stream; 528 of 529 carry patch points (the exception is a factory preset
actually called `empty`).

**The alignment that establishes the translation.** `fat model d` is in the
corpus *and* in `tests/fixtures/config-dump-fat-model-d.json` (off the tree since 2026-09-28 — the private osmose-data repository's fixtures/, and git history), taken off this
instrument. Decoded from the archive and decoded from the wire:

* **25 of 25 patch points identical** — same `(row, col)` keys, same values,
  same mute bits, same `dec_hi`/`dec_lo`. Not one differs.
* **The control text is byte-for-byte identical**, all 158 characters of it,
  including the ten category codes and `A=S.Gulluni`.
* Matrix ids 40, 44, 48, 53, 54 and 91 agree exactly (BendRange 107,
  MiddleC 72, MonoInterv 12, Pedal2 12, JackShift 72, BankA 5).

That the instrument transmits Haken's shipped control text unaltered is worth
saying on its own: **the Osmose is not rewriting the preset metadata**, so the
labels, credits and tags the panel draws are the sound designer's own.

### The text parsers, against 529 vendor files

`parse_tags`, `parse_author` and `parse_macro_labels` in `osmose/core/state.py`,
run over the corpus and compared with the tracked `preset_database.json`.

**MATCH THE ARCHIVE AGAINST THE *PLACED* ROW.** The table below was first
written by matching on NAME alone, and 61 of the export's 670 rows are
ADDRESSLESS duplicates that share a name with a placed row — so six of the
disagreements were against a copy the browser never shows. Rewritten
2026-08-02 against the 609 placed rows, which is what the library IS:

| | first written | against the placed rows |
|---|---|---|
| rows compared | "528" | **529 of 529**, every archive found |
| tag disagreements | 0 | **0** |
| macro-label disagreements | 8, all library-empty | **2**, both library-empty |
| author disagreements | 23 — 8 empty, 15 escaping | **17** — 2 empty, 15 escaping |
| mod-slider target (poke 53) | 9 — 8 empty, 1 genuine | **3** — 2 empty, 1 genuine |

*Proven:* the parsers are correct. Every disagreement is on the other side.
`scripts/repair_from_archives.py` re-runs the whole comparison and
prints it.

**(a) TWO placed rows are announcement-only stubs, and it was reported as
eight.** `op2bell` (32:78) and `opead` (32:79) have tags in the database —
which agree with the corpus — and **no macro labels, no author and no
mod-slider link**. That is precisely the fingerprint CLAUDE.md records: the
~20-message announcement carries a truncated `s_ConText` holding the tags and
neither the six labels nor the author.

The other six this document named — `xpressive saw`, `yfm`, `yokobue`,
`zapzap`, `zazipad`, `zenpercs` — have **complete placed rows**. What is empty
on those six is their ADDRESSLESS twin, and "seven of the eight are
alphabetically last, which is what a scan that lost the end of a bank looks
like" was a story told about the wrong rows: they are last alphabetically
because the front-panel observations that created them happened to be of
late-alphabet presets. **The two real stubs are adjacent slots in one bank**,
which is what an interrupted burst looks like and not what a lost bank end
does.

Repaired 2026-08-02, offline, by `scripts/repair_from_archives.py
--write`. `test_no_placed_row_in_the_export_is_an_announcement_only_stub`
fails if a third appears.

**(b) The library kept the wire's underscore escaping in 15 author fields, and
it was STORED DATA rather than a parser bug.** `C.Duquesne_E.Eagan` was stored
and `parse_author` returns `C.Duquesne E.Eagan`; the rule went into the parser
at a9c790d and every row written since is clean, so the fifteen simply predate
it. Proven, not assumed: Haken's own text put through the *current* parser
gives the spaced form for all fifteen. So they were cleaned in the file — a
parser that undoes an encoding on the way out cannot help anything reading
`row.author` directly, and the browser does. `unescape_credit()` is now the
rule on its own, because the repair had to ask it too.

**(c) One genuine disagreement, `fukuel`.** The archive says poke 53 = 15, so
the mod slider drives macro **iv**; the library, from the instrument, says macro
**i**. One preset in 529, and the repair script reports it and refuses to touch
it. *Untried* — it could be an Expressive E revision to the shipped sound, or a
stale library row.

**(c2) AN ADDRESSLESS EXPORT ROW IS NOT INERT, AND FOUR PRESETS LOSE TAGS ON
EVERY RESTORE.** Found while writing the repair, and it is the reason the
repair had to touch an addressless row at all. `record()` rule 2 matches an
addressless observation BY NAME, placed rows first, and `_apply` at a
non-overwriting source still writes every field the observation holds
non-empty — so the copy lands on the placed row, and lands SECOND because the
export lists placed rows first. Proven by importing the tracked export into an
in-memory store:

```
dubby reeds   placed WI RD AC EC OG CN   ->   WI RD AC EC     (lost OG, CN)
kinell        placed KY PT PL SU AC BI OG ->  ... BI          (lost OG)
mafrila       placed PT SU AC MT OG      ->   PT SU AC MT     (lost OG)
synky         placed CL KY A AN          ->   CL KY AN        (lost A)
bitcrush keys placed (none)              ->   KY LF NO        (gained three)
```

Four of the five are the addressless row carrying a SHORTER `C=` list, which is
what a truncated announcement produces — so the enrichment rule let an
announcement shorten a configuration's answer. The fifth is the rule doing what
it is for. **Not fixed here**: it is the store's authority rule and not this
data.

**FIXED IN THE STORE, 2026-08-02**, and the table above is what it was measured
against. The repair is NOT "an addressless observation may not overwrite a
placed row" — that would break front-panel learning, which is the one thing an
addressless observation is for. It is `Observation.truncated_text`: an
observation stating the tags and neither an author nor one macro label is a
FRAGMENT of `s_ConText`, whatever its `Source` says, and a fragment may fill a
gap and may not contradict. So the four losses stop and `bitcrush keys` still
gains its three. The four rows above are now what
`test_THREE_restores_of_the_tracked_export_lose_no_tag_code_anywhere` protects,
and this table is the evidence it was ever true — do not delete it, it is why
the test exists.

**(d) Names.** 528 of the 529 filenames are in the library. The one that is not
is `fm piano1 ` — with a trailing space in the filename; the library has
`fm piano1`. 81 library presets are not in the corpus at all, which is expected:
the Osmose's banks include Expressive E's own additions.

**There is no `s_Name` stream in any of the 529 files** — the FILENAME is the
preset name. So the "does the embedded name match the filename" check cannot be
run as posed; what replaced it is the four-way parser comparison above, which is
a stronger check because it exercises the parsing rather than the transport.

### 2.1 The tag codes Haken never defined. *Proven from the archives.*

33 library rows carry a `C=` code that is in neither vendor table —
`Data/components/CatsColl.txt` nor `HakenMidi.h`'s `SSL_Cat1_Cat91`. They look
like decode faults and mostly are not.

| code | factory archives | library rows | verdict |
|---|---:|---:|---|
| `OG` | 13 of 529 | 17 | **real** — Expressive E extension |
| `TO` | 9 of 529 | 10 | **real** |
| `SC` | 2 of 529 | 2 | **real** |
| `BF` | 1 of 529 (`pad awan`) | 1 | **real** |
| `FG.Bonneau` | 1 of 529 (`opeal`) | 1 | **the vendor's own malformed text** |
| `N` | not in the corpus | 1 (`mascade`) | *unsettled* |
| `A` | not in the corpus | 1 (`synky`) | *unsettled* |

`python3 scripts/check_tags_against_vendor.py --corpus` prints this. It
reads the archives beside the two tables, and the distinction it draws is the
point: **a table says what the vendor DOCUMENTS, the factory presets say what
it SHIPS.** Those are not the same thing, and only the second can settle a code
the tables omit.

The first four are now `osmose/core/tags.py`'s sixth group, `Extension`, with
the code as its own name. **The group claims nothing about meaning.** The
obvious guess is Character — in all 30 library rows the code sits among
Character codes, after a Category and a Type — but the `C=` list is *not* in
CatsColl order (only 289 of 529 factory presets are sorted by it), so position
proves nothing. Drained grey for the same reason: a hue would claim a place on
a wheel nothing has earned. Not filterable, as Matrix and Setting are not.

**`FG.Bonneau` is not an author leak this project caused**, and that was the
obvious hypothesis. Read straight out of the vendor's `s_ConText` bytes,
`opeal.mid` carries:

```
i=attackRatio_fmRatio ... g2=feedback_feedback
C=CL_FG.Bonneau
G.Bonneau
```

The credit run into the tag list and the `A=` gone — in Haken's file, before
any instrument or any decoder of ours touches it. §2 proves the Osmose
transmits the control text unaltered, so the library's `FG.Bonneau` tag and its
EMPTY author are both faithful. Repairing either would be undone by the next
recall of that preset, which is the test any offline repair to this library has
to pass.

**`N` and `A` are left alone, and the corpus is SILENT rather than
exculpatory.** `mascade` and `synky` are among the 81 library presets the
factory set does not contain, so "not in the archives" says nothing about them
— the same discipline §1 applies to a missing poke. What is suggestive: the
library holds `synky` twice, and the two reads disagree — the placed row says
`CL KY A AN`, its addressless twin `CL KY AN`. One character, present in one
read and absent in another, on a preset nothing offline can arbitrate.
`scripts/recheck_tags.py` is the hardware confirmation and has not been
run.

---

## 3. `docs/WHAT_IS_ADJUSTABLE.md` §3 — the seventeen undrawn channel-1 CCs

*Proven*, in the sense that the factory presets either move a control or they
do not. Counts are "how many of 529 store a non-default value".

| CC | header name | factory presets that set it | range |
|---:|---|---:|---|
| 19 | `ccAudIn` | 17 | 1..87 |
| 25 | `ccRoundRate` | 10 | 1..100 |
| 28 | `ccRndIni` | 23 | 10 or 127 |
| 76 | `ccMin1` | 5 | 34..127 |
| 77 | `ccMax1` | 8 | 0..100 |
| 78 | `ccMin2` | **73** | 1..127 |
| 79 | `ccMax2` | **86** | 0..126 |
| 8 `ccOctShift`, 10 `ccFineTune`, 27 `ccAtten`, 31 `ccAdvance`, 64 `ccSus`, 65 `ccStretch`, 66/69 sostenuto, 82 `ccLoopDetect`, 127 `ccMpe` | | **0** | — |

Four things follow.

* **The pedal-range group is real and is in use.** 78/79 (`ccMin2`/`ccMax2`)
  are the most-used undrawn controls in the whole set — 73 and 86 presets.
  §3 already noticed that `ccMin2` is 1 rather than 0 in both captures and
  called that "the instrument holding a value nobody on this panel can see";
  the corpus says a sixth of the factory library deliberately narrows the mod
  slider's travel. **This is the strongest case in the document for building
  §3's pedal-range controls first.**
* **`ccFineTune` and `ccStretch` are never set by any factory preset.** §3's
  "the most obviously useful thing on this list" is a control no shipped sound
  uses. That is not an argument against exposing it — a global fine tune is
  useful precisely because presets do not touch it — but it is an argument
  against expecting it to *change* when presets change.
* **Rounding is a minority feature and it exists.** 10 presets set
  `ccRoundRate` and 23 set `ccRndIni`. §3 grouped these with `idRoundMode`;
  `idRoundMode` (poke 10) is not expressible in the archive format at all
  (§5), so the corpus cannot speak for it.
* **`ccAtten` (27) is set by nothing**, which is consistent with pachde-CHEM's
  note that it does not work on an Osmose.

### CC 9 IS `ccMonoSwitch`. §2's open question 2 is answered as far as files can

*Proven from 529 presets*, where `WHAT_IS_ADJUSTABLE.md` §2 had two and called
it "strong evidence and not proof":

* CC 9 appears in **133** presets and takes **two values in 129 of them — 127 (91) and
  1 (38)**. A `pressure_glide` *amount* would be continuous; this is a switch.
* **126 of those 133 also set poke 48 `idMonoInt`**, and every interval is
  musical: 2, 12, 96, 4, 7, 3.
* 111 presets set the interval without the switch, 7 set the switch without the
  interval.

A binary switch travelling with a semitone interval is Haken's mono/legato
feature. **`osmose/params/osmose.yaml` calls CC 9 `pressure_glide` and the
Playing page draws it under that name; that label is wrong.** What is still
*untried* is the third member of the group, `idMonoFunc` (poke 46) — set by 16
factory presets, values 2..7, drawn by nothing.

---

## 4. §4 — which configuration ids actually vary, and the boundary that changes the question

§4 asks: "across 529 presets, WHICH stream-20 ids actually VARY?" The corpus
answers a **better** question, because an archive stores only differences:
**which ids does a preset CARRY at all.** An id that no factory preset carries
is at its default in every shipped sound.

Two tables, and they are **not equally trustworthy**.

### 4.1 The ch16 pokes — id numbering confirmed

Five ids were checked against the device's own dump of `fat model d` and
matched exactly. The rest fit their 10.52 vocabularies.

| id | name | presets | distinct | range | commonest |
|---:|---|---:|---:|---|---|
| 40 | BendRange | 350 | 3 | 12..107 | 107 (348) |
| 42 | Pressure | 5 | 3 | 11..127 | 127 |
| 44 | MiddleC | 43 | 9 | 36..84 | 72 (24) |
| 45 | SplitPoint | 10 | 8 | 25..106 | — |
| 46 | MonoFunc | 16 | 5 | 2..7 | 7 (6) |
| 48 | MonoInterv | 237 | 10 | 1..96 | 12 (100), 2 (92) |
| 52 | Pedal1 | 13 | 7 | 5..66 | 66 (4) |
| 53 | **Pedal2** | **526** | 7 | 12..24 | 16, 17, 15, 12 |
| 54 | JackShift | 498 | 7 | 17..127 | 72 (482) |
| 60 | TArea | 135 | 2 | 16 or 119 | 16 (134) |
| 62 | ReciType | 325 | 12 | 1..69 | 64 (170), 65 (43) |
| 63 | CvcCfg | 40 | 3 | 64..105 | 92 (36) |
| 39 | *not Poly — see below* | 527 | 10 | 1..71 | 66 (400) |
| 43, 47, 49, 61 | undocumented in 10.52 | 10, 91, 50, 3 | | | |

* **Poke 53 is the busiest thing in the format.** 526 of 529 presets state the
  mod slider's target, and 12..17 are macros i..vi. This is what CLAUDE.md
  means by "turning `On Preset Load` on stops every preset setting its own
  slider assignment and 602 of the 609 placed presets do" — here is the vendor's side of that,
  at 526 of 529.
* **`idPoly` is NOT id 39 in these files**, and as of 2026-08-02 it is no
  longer poked as one. Six presets held in both forms all say 66 in the
  archive where the device reports 3 or 4 — the original note said "an id whose
  meaning moved", which was the §4.2 story and is not settled; what IS settled
  is that it is not `idPoly`. `archive.py` counts it under `unresolved_ch16`
  and puts nothing in `Dump.matrix[39]`. It had been putting it there for as
  long as the file has existed, with "do not read it as Poly" written directly
  above the line that did.
* **`ReciType`'s 64..69 is not a numbering, it is a flag bit.** The row above
  reports id 62 taking "1..69", which read as the same 7.x story. It is the
  documented 0..6 masked by `R_mask = 0x7` (HakenMidi.h:1338) with an
  unidentified bit above it — measured on two of the six pairs. See §4.2.
* Ids **43, 47, 49 and 61 are `(43) (47) (49) (61)` in HakenMidi.h 10.52** and
  are set by 10, 91, 50 and 3 presets respectively. **The vendor does not name
  them, and neither do we any more** — until 2026-08-02 `matrix_name(43)`
  answered "K2 Nn" and `matrix_name(47)` "K2 Not5", which are `s_Kinet_Poke`
  ids from stream 24 that had leaked into the stream-20 table. They mean
  something. *Untried.*

### 4.2 The ch15 bytes — ~~DIFFERENT AND UNVERIFIED NUMBERING~~ **PACKED, and there is only one table.** *Corrected 2026-08-02.*

**THIS SECTION WAS WRONG, AND IT WAS WRONG IN THE MOST EXPENSIVE WAY: it
concluded from files alone about a device that had already answered.** What
follows is the correction first, then the original reasoning, kept because
*why* a careful argument came out wrong is the part worth having.

#### What is true

The channel-15 configuration bytes are ordinary `s_Mat_Poke` parameters in the
ordinary 10.52 numbering. **They are PACKED** — one byte carries one, two or
three of them — because an archive is the DSP's *compressed preset storage*,
which the header says outright at :391 (*"in flash, one ch16 cc or sData pair
encode in one 16' word"*). **A renumbering moves an id; it does not merge two
parameters into one byte.** That distinction is the whole of the correction.

| archive byte | unpacks to (10.52 `s_Mat_Poke` id) | how it is known |
|---:|---|---|
| 64 | `idSSetA` (64) | id and range fit exactly (0..37, `nSSet` = 38); 120 of the 128 presets that set it give bank A a spectral type |
| 65 | `idSSetB` (65) | as above; 83 of 94 for bank B/C |
| 70 | `idBqExtA` (70) + 8·`idBqExtB` (71) | the observed maximum is **54 = 6 + 8·6**, and 6 is the header's `bqVar` |
| 83 | `idOscFilTyp1` (72) + 16·`idOscFilOpt1` (77) | **measured** |
| 84 | `idOscFilTyp2` (73) + 16·`idOscFilOpt2` (78) | **measured** |
| 90 | `idOscFilTyp3` (74) + 16·`idOscFilOpt3` (79) | **measured** |
| 91 | `idBankA` (91) | **measured**, three presets |
| 92 | `idBankB` (92) | **measured** |
| 93 | `idBankC` (93) | **measured** |
| 98 | `idOscFilTyp4` (75) + 16·`idOscFilOpt4` (80) | **measured**, five presets |
| 99 | `idOscFilTyp5` (76) + 16·`idOscFilOpt5` (81) | **measured**, five presets |
| 105 | `idSgTyp4` (103) + 4·`idSgTyp5` (104) + 16·`idTimeSel` (105) | **measured**, six |
| 107 | `idRowTyp1` (106), low bits only | **measured**, six; the rest of the byte is not decoded |
| 108 | `idSgTyp1` (100) + 4·`idSgTyp2` (101) + 16·`idSgTyp3` (102) | **measured**, six |
| 109 | `idBankParamA` (99) + 8·`idBankParamB` (98) | **measured**, six |

**"Measured" means against a wire dump of the same preset.** Six of Haken's
529 archives are also configuration dumps in this repository:

```
fat model d        tests/fixtures/config-dump-fat-model-d.json
alenvers           bank 30 program 07   tests/fixtures/corpus/
algo call                      30:08    scan-segment-b30p07-p10.json
altersaw                       30:09              "
ambiant analog 1               30:10              "
anatolianpad                   30:15    front-panel-change.json
```

Five of the six had been sitting in `tests/fixtures/corpus/` since the corpus
was captured. Nobody had asked what bank 30 programs 7–10 are *called*, so a
file that could settle this was in the tree, committed and verified, and
unopened — the same shape as the trap CLAUDE.md already records about those
very captures.

A wire dump states all 72 stream-20 ids every time and an archive states only
what differs from default, so every archive byte has an unambiguous answer
beside it. **156 comparisons, 156 agreements**, 26 ids across six presets.
`python3 scripts/verify_archive_ids.py` re-runs it and exits non-zero on
any disagreement. Two further checks over all 529 archives: no unpacked field
is ever outside the range the header gives it, and the field widths account for
the observed maxima exactly.

#### The nine that stay unnamed, and four of those are Haken's silence too

| byte | presets | what is known |
|---:|---:|---|
| 66, 67, 68, 69 | 4, 2, 1, 1 | **the vendor does not name stream-20 ids 66..69 either** — `SSL_Mat_Poke` writes them `(66) (67) (68) (69)`, HakenMidi.h:251 |
| 94, 95, 96, 97 | 6, 3, 2, 1 | 10.52 names 94..97 `ColModeB1/A1/B2/A2` and the numbers line up the way 64/65 and 91/92/93 do — but values reach 7 and 8 where the vocabulary stops at 3, so the coincidence is not evidence |
| 106 | 59 | it has a SHAPE: every value unpacks as three 2-bit fields, none above 3. `idFilEx1..5` as a bit field was the obvious reading and the corpus refuses it — with bits assigned to slots either way round, only 24 and 22 of 64 set bits point at a slot holding a filter, which is chance |

**An id the vendor writes as `(n)` is a positive finding.** The header
distinguishes *unnamed* from *absent*, so "Haken does not name this" closes the
question instead of leaving it for the next reader to re-search. Fifty-four of
the 128 stream-20 ids are `(n)`.

Two bits are also left unread rather than guessed at. Bit 6 of an osc/fil byte
is set in exactly two of ~940 — `souvenirs` 84 = 87 and `under the weather`
99 = 69 — and both unpack to a FILTER type, which is the one thing `idFilEx*`
applies to; suggestive, two samples, not named. And the upper bits of byte 107
carry something in 135 presets that no capture here can align against, since no
dump on this desk has a non-zero `idRowTyp2`.

#### ...and the FX algorithm scare was the same mistake, one section over

`idReciType` in an archive is a ch16 byte, not one of these, and this document
reported it as taking "61 and 64..69" — read as more 7.x-era numbering, and
recorded in CLAUDE.md as a live hazard: *"if this instrument ever reported one
the FX page would have bracketed Short Reverb and dropped every dial off the
row"*. It is the documented 0..6 with a flag bit above it. `HakenMidi.h`:1338
gives **`R_mask = 0x7`** with the comment *"this must be > R_lastone, for
switch optimization"* — the firmware masks it the same way. Measured:
`alenvers` 65 → the device's `idReciType` 1, `ambiant analog 1` 67 → 3. What
bit 6 IS remains unknown (261 of 325 archives set it) and it is reported rather
than read.

#### ...and ch16 id 39 was being poked as `idPoly` while the header said not to

`archive.py`'s own header has said *"do not read it as Poly"* since it was
written, and poked it into `Dump.matrix[39]` regardless, where `matrix_names`
labels it `Poly`. Six pairs now say the archives hold 66 where the device
reports 3 or 4. It is counted and no longer translated. **A caveat in a comment
does not reach a reader of the data.**

#### What was originally argued, and why it was reasonable

Three symptoms, each real, each with a simpler cause than the one inferred:

1. *"Ids **71..82, 85..89, 100 and 101 never occur in 529 presets**. Under
   10.52 that is `OscFilTyp1..5` and `OscFilOpt1..5` … 529 factory sounds
   cannot all use the same five filters."* — They do not. The five osc/fil
   slots are archive bytes 83/84/90/98/99 and the five shape generators are
   108 and 105. Nothing was missing; the ids were being looked for in the
   wrong column.
2. *"The value ranges do not fit. Id 83 would be `FilExtrm2`, a
   coefficient-update switch, and runs 1..57."* — Byte 83 is osc/fil slot 1 as
   `typ + 16·opt`, and 1..57 is exactly the range that produces.
3. *"`fat model d` states 98 = 53, 99 = 53 and 108 = 1 where the device's own
   dump of the same preset reports 0, 0 and 0."* — 53 is `idOscFilTyp4` = 5
   (LP) with `idOscFilOpt4` = 3, and **the device's dump reports id 75 = 5 and
   id 80 = 3**; 108 = 1 is `idSgTyp1` = 1 and the device reports id 100 = 1.
   The device agreed the whole time. The comparison was made against the wrong
   id numbers, so the agreement was invisible.

The inference on top of them was that the corpus's `ccVersHi`/`ccVersLo` — all
529 read **7.59 to 7.113** — meant a second table change beside the `ccMatVal`
shift of 22. **That half is still true and is unchanged**: the A'..V' bank was
added at 10.30 and the translation undoes it exactly. Both can hold at once —
the VALUE encoding moved with the firmware, the configuration LAYOUT is a
property of the archive format. What is untested, and cannot be tested from
files alone, is whether the packing itself is the same in a 10.52-era archive;
there are none here to look at.

**The transferable lesson is not about this protocol.** Symptom 3 was a
comparison against a *dump of the same preset* — the strongest evidence
available — and it was read as *the file disagrees with the device* when what
it showed was *my mapping is wrong*. A disagreement between a file and a
measurement is never self-labelling as to which side moved. And the fix was
never "go and find the firmware-7.x `s_Mat_Poke` table in
`Haken Editor.maxpat`", which §9 item 7 asked the next reader to do: **there
is no such table, and the search would have failed without ever saying why.**

#### The raw distributions, kept

These are the bytes AS THE FILE WROTE THEM, so the id column is an archive byte
and not an `s_Mat_Poke` id. `survey_archives.py mat` now prints this table, the
unpacked one beside it, and the unnamed nine.

| id | presets | distinct | range | id | presets | distinct | range |
|---:|---:|---:|---|---:|---:|---:|---|
| 64 | 128 | 32 | 2..37 | 94..97 | 6,3,2,1 | | 0..8 |
| 65 | 94 | 27 | 1..36 | 98 | 406 | 36 | 0..60 |
| 70 | 98 | 19 | 1..54 | 99 | 328 | 32 | 0..69 |
| 83 | 129 | 18 | 1..57 | 105 | 235 | 19 | 1..80 |
| 84 | 177 | 31 | 1..87 | 106 | 59 | 13 | 1..49 |
| 90 | 149 | 29 | 1..60 | 107 | 264 | 4 | 1..73 |
| 91 | 380 | 9 | 1..10 | 108 | 475 | 19 | 1..41 |
| 92 | 206 | 9 | 1..10 | 109 | 384 | 12 | 1..18 |
| 93 | 179 | 6 | 1..8 | | | | |

### 4.3 What an archive structurally CANNOT say

*Proven by construction:* **`s_Mat_Poke` ids 0..38 have no representation.** On
ch16 those CC numbers are the ch1 aliases — HakenMidi.h:183, "cc in brackets are
reserved on ch16 for preset files, but will be translated to ch1/ch2", and
:444, macros i..vi ride on ch16 CC 12..17 — and ch15 carries nothing below 64.
So an archive cannot state `SplitMode` (1), `NoteMode` (2), `ReciCol1/2` (3, 4),
`Prio` (6), `Reverse` (9), `RoundMode` (10), `Action` (12), `RecircDisab` (15),
`CompOpt` (16), `Program` (35) or `Routing` (36). Nor `PresSurf`/`PresPed`/
`PresEnc` (56–58), whose CC numbers on ch16 are `ccStream`, `ccAnlysSlot` and an
unused slot.

**Do not read that as "these are not per-preset".** It is a format limitation
first. But it is *consistent with* the preserve flags existing at all: the
things an archive cannot carry are largely the things `PresSurf` and `PresEnc`
exist to protect from a preset load, which is a coherent story and not a proof.
`RecircDisab` and `CompOpt` are the two that do not fit that story, and the
panel drives both.

---

## 5. §5 — the extended macros. 529 of 529 say no

*Proven, and it strengthens `docs/LIBRARY_SURVEY.md` rather than contradicting
it.*

* **No factory preset sets any extended macro m7..m90.** Not one.
* **There is no `ccFracIM48` (86) or `ccFracM49M90` (97) anywhere in the
  corpus**, and no `s_MacroH`/`s_MacroL` stream in any file, so no macro carries
  a fraction either. Every factory macro is 7-bit.
* Macros i..vi are set by 416 to 489 presets each, across 103..109 distinct
  values.

`LIBRARY_SURVEY.md` measured 11 of 596 presets setting an extended macro and
carried a caveat that m7..m48 was *unmeasured* rather than unused, because v1's
decoder destroyed those MSBs. The vendor's own files close that: **in the Osmose
factory set the extended macros are untouched, in both banks, with no decoder in
the way.** The eleven the library found are therefore either Expressive E's own
additions (81 library presets are not in this corpus), user edits, or the
`m46`/CC 117 ambiguity the survey already flagged.

§5's recommendation — not a page — stands, now on 529 presets instead of a
caveated 596.

---

## 6. §6.1 — the patch points, at 26,028 of them

*Proven* (the translation reproduces a real capture exactly; §2).

```
presets                    529
total patch points      26,028
min / median / mean / max  0 / 49 / 49.2 / 85
deciles      31 37 41 45 49 54 57 61 68
muted points               657
distinct (row,col) used  513 of 1,037
```

**The committed capture is not typical.** `fat model d` has 25 patch points,
which is below the 10th percentile of the factory set. Anything sized or
reasoned from that one capture — the badge, the matrix view, a patch-complexity
heuristic — has been calibrated on an unusually sparse sound. A median preset is
**twice** as connected, and the busiest (`padorgan`, `rateanis`) are 85.

The commonest connections, named from HakenMidi.h 10.52:545-626:

| count | cell | |
|---:|---|---|
| 489 | (13,52) | Direct1 → SgT1 |
| 488 | (13,51) | Direct1 → SgF1 |
| 422 | (13,13) | Direct1 → OscFilF1 |
| 410 | (13,54) | Direct1 → SgT2 |
| 407 | (13,53) | Direct1 → SgF2 |
| 396 | (13,16) | Direct1 → OscFilF2 |
| 380 | (16, 0) | Multiply → SL |
| 380 | (16, 1) | Multiply → SR |
| 353 | (13,22) | Direct1 → OscFilF4 |
| 351 | (13,19) | Direct1 → OscFilF3 |

Rows, by how much they are used:

```
Direct1 10750  Multiply 4475  Direct2 2118  OscFil1 1132  BankA 1091
OscFil2  923   OscFil5  832   OscFil4  821  OscFil3  816  NegDirect 781
Noise    663   BankB    495   AudioL   337  AudioR   294  BankC     199
SubL     160   SubR     141
```

* **`Direct1` is 41% of every connection in the library**, and `Multiply` a
  further 17%. Two of seventeen rows carry more than half the patch traffic.
  A matrix view that gives all seventeen equal weight is drawing mostly empty
  space.
* **Every column but one is used.** `Sep` (11) — the header's "separator column,
  used for no column selected" — is the only one, which confirms both the
  column table and the decode.
* Cell values: `matDec` (a fractional constant) is the single commonest at
  2,888, then the constant 1 at 2,236 and `matX` (concert pitch) at 2,049. The
  22 formulas A..V follow, each used 430 (V) to 916 (A) times — a clean
  decreasing run, which is what a designer filling formula slots in order
  looks like.
* **No cell anywhere in the corpus falls in the A'..V' band**, which is exactly
  what the firmware-7.x reading predicts and is an independent check on the
  value remap in §1. **This is the half of the 7.x story that SURVIVES §4.2's
  correction** — the `ccMatVal` bank really was added at 10.30 and these files
  really were written by a 7.x DSP. What did not survive is the leap from
  there to a second, configuration-id table.

*~~Untried, and unchanged:~~* **MEASURED — corrected 2026-08-04.** This said
*"whether a cell can be WRITTEN … `probe_matrix_write.py` still exists and has
still never been run"*. It has run five times: `nudge` and `test` on
2026-08-02, `create` and `delete` on 2026-08-03. Every form of matrix write
lands and reverses.

What remains true is the first half: **the corpus says nothing about writing.**
An archive is a file, and no number of files is evidence about what the
instrument accepts — which is why the runs were needed and why this sentence
was worth keeping once its second half was struck.

---

## 7. The formulas are free now, and that was the expensive one

*Proven* that they are present and decode; *inferred* that the id numbering is
10.52's — the ids land in the documented `s_Form_Poke` range and nowhere else.
**The §4.2 caveat that used to be attached here is withdrawn**: there is no
7.x-era table, the configuration bytes it was about turned out to be packed
10.52 ids, and nothing suggests the formula ids are anything but what they say.
That is not the same as having checked them, which nobody has: a dump carries
at most ONE formula and only when asked, so no formula in this corpus has ever
been set beside the same formula off the instrument.

```
formulas across the corpus   9,852
per preset  min/median/max   0 / 20 / 22
149 of 529 presets define all 22
distinct s_Form_Poke ids      46
```

`docs/EAGANMATRIX_FORMULAS.md` puts one formula at one dump — ~1.4 s — so
`the analog`'s eleven cost ~15 s and the whole library ~2.5 hours of instrument
time. **The corpus holds 9,852 formulas and costs 1.6 seconds to read them
all.** Any work on formulas — naming them, understanding `FormOp`, checking
that the device's transmission order is the order they were written in — can
now be done offline, against the vendor's own definitions, before anything is
sent to the instrument.

The commonest ids, by how many formulas set them: `HeightW` 8,469, `MultW`
5,799, `VEndZ` 4,414, `SgW` 4,002, `FormOp` 3,900, `HBegY` 3,178, `AncVal`
3,080, `HEndY` 3,033. Id **71** — `(71)` in 10.52 — is set by 1,767 formulas
and is undocumented.

---

## 8. What is still unresolved in the format

Reported rather than guessed at. `survey_archives.py unknown` prints these.

* **ch16 CC 34 = 19, in all 529 files, never anything else.** `ccFormSel` on
  ch16, but a constant. A format marker of some kind.
* **ch16 CC 39**, in 527 of 529, 66/67/68 in 508 of them, and demonstrably not
  `Poly` (§4.1).
* **ch15 CC 110 = 125 then 126**, once each, in every file. On ch16 those are
  `ccDInfo finalizing` and a retired value; as `ccMatOp` they would be
  `matClear` then `matStart`, which fits the position — the patch points follow
  immediately — but ch15 CC 110 is not `ccMatOp`.
* **ch15 CC 122, 124, 125** — eight occurrences in total, across five presets.
* The archive framing itself is understood: ch16 CC 110 carries `ccDInfo`
  values 121 `cfRetrieveArch`, 123 `archiveEof`, 119 `archiveNop`, 124
  `archiveToFile`, and ch16 CC 119 is `ccArchCnt`.
* Four presets (`bleached organ`, `flunkly`, `lost operator`, `noisyman`) carry
  one bare **channel-1** CC 83 (`ccEqTilt`) each. The header says nothing about
  ch1 in a preset file. Passed through as itself.

---

## 9. What this changes, in order of how cheap it is to act on

1. **Anything that reads a `.mid` from the Haken tree must go through
   `scripts/archive.py`.** Handing one to `decode()` gives an empty
   `Dump` and no error.
2. ~~**Eight library rows can be repaired offline**~~ — **DONE, and it was two
   rows.** `op2bell` and `opead` got their macro labels, author and mod-slider
   link from the archives on 2026-08-02
   (`scripts/repair_from_archives.py --write`); the other six named here
   were never broken. See §2(a).
3. ~~**`osmose/params/osmose.yaml`'s `pressure_glide` label is wrong**~~ (§3).
   **DONE 2026-08-02** — `mono_switch` and `mono_interval`, in `osmose.yaml`
   and in both copies of `probe_results.yaml`. The widget and the category were
   already right. What the corpus turned up that the rename does NOT fix: 38 of
   the 133 presets hold CC 9 = 1 and the segmented control matches its options
   by equality, so those draw as "Off". `docs/WHAT_IS_ADJUSTABLE.md` §2.
4. **The pedal min/max group is the best-evidenced thing in
   `WHAT_IS_ADJUSTABLE.md` §3** — 73 and 86 factory presets use it.
5. **Anything calibrated on `fat model d`'s 25 patch points is calibrated on an
   outlier** (§6).
6. **9,852 formulas are available for free** (§7).
7. ~~**Find the firmware-7.x `s_Mat_Poke` id table** and 24 ids that 529
   presets are actively setting acquire names (§4.2).~~ **DONE 2026-08-02, and
   there was no such table.** Fifteen of the twenty-four are named, against six
   presets held both as a vendor archive and as a wire dump; nine are not, and
   four of those nine are ids Haken does not name either. The bytes were
   PACKED, not renumbered. §4.2.
8. **Nine archive bytes are still unnamed** — 66..69, 94..97 and 106 — and one
   of them is worth a reader's time: **106**, set by 59 presets, unpacks as
   three 2-bit fields and matches nothing. The cheap way to settle any of them
   is to widen the six-preset alignment: every additional preset captured off
   the instrument that is ALSO in `SysPresets/Osmose/` adds 26 free
   comparisons, and a preset holding a non-zero `idFilEx*`, `idRowTyp2`,
   `idSSet*` or `idBqExt*` would close a row that is currently argued from
   range rather than measured. `verify_archive_ids.py` picks them up
   automatically.

---

## See also

- `scripts/archive.py` — the translation, rule by rule, with what proves
  each.
- `scripts/survey_archives.py` — every number above EXCEPT §2's,
  which needs `repair_from_archives.py`: this one joins on name against all
  670 export rows and 61 of them carry no address. See §14.
- `scripts/verify_archive_ids.py` — §4.2's 156 comparisons, re-runnable,
  non-zero on any disagreement.
- `scripts/repair_from_archives.py` — §2's comparison, re-runnable, and
  the repair it justifies. Reports by default; writes only with `--write`.
- `scripts/check_tags_against_vendor.py --corpus` — §2.1's table.
- `docs/WHAT_IS_ADJUSTABLE.md` — the inventory this answers against.
- `docs/LIBRARY_SURVEY.md` — the extended-macro question, from the instrument.
- `docs/EAGANMATRIX_FORMULAS.md` — what stream 19 is and what one costs.
- `ref/Haken Editor 1052/HE/User Guides/HakenMidi.h` — the vendor's own 10.52
  header, and better than any mirror.
