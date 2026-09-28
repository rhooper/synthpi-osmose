# Saving user presets — design

2026-08-03. **A design, not an implementation.** Nothing here has been sent to
the instrument and nothing here writes code. The deliverable is the reasoning,
the probe ladder, and the list of what only the instrument can answer.

---

## 0. The one constraint

Every destructive thing this project has done to the Osmose has had an undo, and
the undo has always been the same one: **a recall of the same preset discards
the edit.** That is measured, it is why blind matrix writing was acceptable at
all given that `matSelPos` goes unanswered on this firmware, and it is what let
`probe_matrix_write.py create` test *removal* rather than depend on it.

Saving has no such undo. It is the first capability in this project where
getting it wrong destroys something that cannot be recalled back.

**The design's answer is not "be careful". It is to arrange the feature so that
this project never performs the irreversible act at all.** Every byte we send
stays inside the class already proven reversible; the one step that commits
belongs to the human, at the instrument, behind the instrument's own
confirmation dialog. §4 is that argument in full; §7 says where the line sits
and what guards it.

The related decision already taken, and which this spec must connect to
(`TODO.md` item 1, `CLAUDE.md`, 2026-08-03):

> **The owner's decision: the setting is PER-SESSION by intent.** Persisting one
> belongs to **saving a user preset**, which is not a capability yet — and when
> it is, this is one of the things it saves rather than a separate mechanism.

So the three preserve flags — `idPresSurf` 56, `idPresPed` 57, `idPresEnc` 58 —
are in scope for what a save must carry, and `ccTask` 8 `curGloToFlash` is
explicitly the thing that decision was taken to *avoid*.

---

## 1. What is known, and how well

Five sources bear on this. They are listed in the order of how much weight they
carry **about this instrument**, which is not the same as how detailed they are.

### 1.1 The Osmose Preset Cookbook — the strongest source, and the newest

`ref/Haken Editor 1052/HE/User Guides/Osmose Preset Cookbook V3.3 (OS 2.1.21).pdf`,
p.618 (*"Using New Editor with Osmose 2.0.15 Firmware"*) and p.620 (*"Bug List /
Unexpected Issues"*). This is Expressive E's / R. Kram's documentation of **this
instrument**, at a firmware generation matching ours, and it answers the design
question outright. Verbatim:

> 3. The editor no longer manages presets as a new preset interface is used in
>    2.0.15 supporting up to 2048 presets (vs. 10.09's 128 User presets).
>    Navigate presets on the Osmose. When you bring one up, it is loaded into the
>    current preset slot/buffer. **Changing parameters on the Osmose (or editor)
>    changes the current preset, it does not store it unless you Save or
>    Duplicate.**
>
> 6. Osmose will sync whatever you are editing to its internal "current preset"
>    buffer. **Any edits will only edit this buffer.**
>
> 7. **You must store the preset directly on the Osmose. Editing does not store
>    anything.** Reboot the Osmose and it returns to its last loaded preset.
>
> 8. Save all presets on Osmose using SAVE or DUPLICATE functions under
>    Presets/Save option.

and, from the bug list:

> **The editor can no longer save presets on the Osmose** due to the change in
> Osmose side preset management. When loading a preset through the editor, the
> Osmose does not know its name. Osmose thinks its current preset is the last one
> loaded on Osmose. **TO save the current preset you have loaded in the editor (or
> may be editing) you need to duplicate it to a User Preset on the Osmose by
> renaming the current preset and then using the Duplicate option.**

The page also documents the front-panel dialog itself, which is the closest thing
to a specification of what a save *carries*:

- **SAVE** — *"Saves changes to the current preset name… Careful: You can
  overwrite system and user presets this way."*
- **DUPLICATE** — *"Duplicate saves to a User Preset with same name but adds
  number to name to be unique."*
- The save dialog's editable fields: **name, type, character**, plus *"saving
  options: save sensitivity (no, default) / save playing (yes)"*.
- The SAVE confirmation: *"you are about to overwrite 'fm reed'. **tags and
  content will be overwritten, playlist assignments, favorite flag and midi
  assignment will not change.**"*
- *"For Init (empty) and presets loaded from disk always rename and duplicate."*

Two things follow immediately and both are load-bearing.

**Our matrix edits are in the same buffer the front-panel save captures.** The
cookbook says edits from *the editor* land in the current-preset buffer, and this
project's edits use the identical wire mechanism the editor uses (`ccRow` /
`ccCol` / `ccMatVal`, measured 2026-08-02/03). If that buffer is what SAVE and
DUPLICATE store, a front-panel save captures our work. **That is a hypothesis,
not a measurement, and it is the single thing the whole design rests on** — §6's
rung R3 exists to settle it and nothing else on the ladder matters as much.

**Name and tags on the Osmose are the instrument's own fields, not
`s_ConText`.** The save dialog edits *name / type / character*; the confirmation
speaks of *playlist assignments, favourite flag, midi assignment*. That is an
Osmose-side preset record, distinct from Haken's `s_ConText` (six macro labels,
`C=` codes, `A=` author). **So "naming a preset means writing control text" —
the framing this feature arrived with — is probably false on this instrument**,
and the whole `set_control_text` sub-problem drops out of the chosen approach.
It is worth saying loudly because it is exactly the kind of thing that would
otherwise be built, tested against the header, and found to do nothing.

### 1.2 `HakenMidi.h` — the protocol, correctly read

Read from the ASCII copy at
`ref/derived/Haken Editor 1052/HE/User Guides/HakenMidi.h`. (A piped `grep` of
the original returns nothing and exits 0; every negative from one is unsound.
`type grep` is what settles it.)

**`ccStore` is the store command, and the brief did not have it.** `HakenMidi.h`
:292–296 and :387:

```
// ---------------------------------------- Preset Load and Store -------------
// Midi order for preset load:     (on ch2 or ch16)
//   ccBankH category; ccBankL presetHi; progChg presetLo
// Midi order for preset store:    (on ch16)
//   ccBankH category; ccBankL presetHi; ccStore presetLo                 10.33

ccStore   = 112,  // ch16: store flash; ccBankH = catEdBuf/catUser/catSSlot 10.33
                  //  NB: ccStore with catEdBuf or catUser may be done at any
                  //      time, but catSSlot only in sequence as part of Update
                  //      File 2.
```

and :91–95: *"progChg on ch2 or ch16 **to read** (use ccStore instead to
write)"*. Dated 10.33 against a device reporting 10.52, so by this project's own
implementability rule (*"a task dated after the reported firmware is not
implemented"*) it is present on the DSP.

Valid store categories, :304 / :370 / :377: `catUser` = **0** (the 128 user
preset slots), `catEdBuf` = **126** (the edit buffer), `catSSlot` = **127** (a
system preset slot). No other bank number is a legal store target.

**`sData` is `rx` as well as `tx`** (:81), so `ccStream s_Name; sData…;
ccStream s_StreamEnd` is a write the device is documented to accept. Writing a
name is therefore *encodable*; whether it reaches anything on an Osmose is a
different claim (§1.1, §1.4).

**Archive creation and retrieval are `ccDInfo` — CC 110 — not `ccTask`.** The
brief listed `cfCreateArch0..16 = 100..116` among the tasks; they are `ccDInfo`
values (:855–875), and the direction is the opposite of what the numbering
suggests:

```
cfCreateArch0    = 100,  // rx: start archive *creation* (preset to archive)
                         //     value 100 selects edit buffer (userPreset0) as source
cfCreateArch1    = 101,  //     101..116 select within current set-of-16 user presets
edRecordArchive  = 120,  // tx: sent to Editor when cfCreateArchive is received
cfRetrieveArch   = 121,  // tx: sent along with edRecordArchive
                         // rx: played back from Editor at start of *retrieval*
archiveEof       = 123,  // tx: last data sent in archive create
                         // rx: echoed back as last data during *retrieval*
                         //     -- Continuum verifies message count
archiveToFile    = 124,  // tx: Editor stops recording, saves to file system
ccArchCnt        = 119,  // count of controller messages in archive definition
```

So **`cfCreateArch` is a READ** — it makes the device transmit its preset as an
archive. That correction matters twice: it is a *safe* probe rather than a
dangerous one, and it is the only way this project could ever obtain a 10.52-era
archive, which is exactly what the corpus lacks (§1.5).

**The acknowledgement the brief hoped for is real, and it is bounded.**
`archiveOk` = 5 *"tx: erase message bar; at end of Preset Group"* and
`archiveFail` = 6 *"tx: msg bar red 'Failed'; File2 and User Preset Groups
retry"* are genuine `tx:` reports — a rarity in a protocol that answers nothing.
**But they belong to the archive machinery, not to `ccStore`.** `ccStore` has no
`tx:` counterpart anywhere in the header, and neither does `curGloToFlash`. A
front-panel save has no wire signal at all. So the answer to *"does the save path
have a success/failure signal?"* is: **on the archive path yes, on every other
path no** — and §3 shows the archive path is the one we cannot use.

**Two more values that must never be sent**, both in the `ccTask` block:
`storeFactSetup` = 51, *"rx: copy calib/global/userPre to factory setup backup"*;
and `Empty1..Empty8` = 115..122, *"rx: Empty to first/last set-of-16 user
presets"* — **eight messages that each erase sixteen user presets.** `Demo1..8`
= 107..114 overwrite the same sixteen with a demo assortment. §8 is the list.

### 1.3 Where user presets live — and the vendor's own doubt

`docs/OSMOSE_MIDI_PROTOCOL.md`'s bank table now records banks 35–89 and 90–127
off the cookbook. **The cookbook's own wording is weaker than the table's**, and
the spec must carry the hedge, because a design that writes into those banks
rests on it. p.596, verbatim:

> **For User Presets**: Start access at CC0=90 to CC127**?** with PC 0..127
>
> **Assuming the internal Osmose storage can map to all these banks (TBD)**:
> CC0..CC29 – 30 Playlists · CC30..CC89 – 60 Factory Preset Banks (5 used now) ·
> CC90..CC127 – 38 User Preset Banks

A question mark and a "TBD". So the user bank range is the vendor's *plan*, not
their measurement.

Note also that the Osmose's scheme and Haken's collide: on the Osmose, bank 0 is
**Playlist 1**; in the header, category 0 is **`catUser`**. *"Categories are no
longer supported… CC32 is no longer used"* (p.596), corroborated off disk rather
than taken on the vendor's word — Haken's cat33 is `EM` and zero of bank 33's 128
presets carry that tag. **`ccStore`'s `catUser` = 0 and the Osmose's bank 0 are
therefore not the same address**, and anything reasoning about one from the other
is making the Continuum-reading mistake `docs/VENDOR_DOCUMENTATION.md` exists to
catch.

**What the one measurement touching those banks proves.** A scan of banks 90–94
fabricated 371 rows. `osmose/core/scanner.py:340` records that as *"they are not
addressable on this device"*; `docs/OSMOSE_MIDI_PROTOCOL.md` records it as
proving only that *"those slots answer with whatever was already loaded"*, which
is the documented behaviour of every empty slot. **The protocol doc is right and
the code comment overstates.** An empty slot does not blank the name; a
fingerprint comparison is what separates the two readings, and nobody has made
one. Flagged in §12.

### 1.4 This project's own refusal, already written down

`osmose/wire/haken.py`:1471–1576 already contains `encode_name`, `set_name`,
`set_control_text`, `store_preset`, `flash_commit` and `rename_current` —
**encoded, tested, and deliberately wired to nothing.** Only `flash_commit` has
any caller (`probe_preserve.py`). The reason, verbatim:

> **ON AN OSMOSE THIS PROBABLY DOES NOT DO WHAT IT LOOKS LIKE IT DOES.** Since
> firmware 2.0 presets live on the Osmose MAINBOARD, and Expressive E state the
> EaganMatrix "permanently and exclusively accesses User Preset Slot 1" on its
> DSP board, continuously resynced to whatever the mainboard loaded. So a store
> to catUser lands in that one perpetually-overwritten scratch slot: it will NOT
> create a preset you can find in the Osmose browser… pachde-CHEM addresses
> Osmose presets on CHANNEL 1 with no ccBankL at all, and has **no store path for
> Osmose whatsoever**.

The encoding half of this feature therefore already exists and is correct. **What
is missing is not code. It is permission and evidence**, and this spec's job is
to say what evidence would change the refusal and in what order to get it.

### 1.5 What the Haken Editor does — a measured negative

`docs/HAKEN_EDITOR_EVIDENCE.md`, read out of 115 `.maxpat` files. The editor
transmits exactly eleven channel-16 CCs and writes 71 stream-20 ids. **None of
them is a store.** It never sends `ccStore`, never sends `curGloToFlash`, never
writes `s_Name`, and never writes `s_ConText` — a second, independent source for
the "inferred, not demonstrated" caveat on `set_control_text`. And
`_Haken_Editor_.maxpat` obj-58 carries `route Osmose` with the comment *"hide for
Osmose"*, **suppressing the preset-library area entirely**.

So the vendor's own client, on this instrument, does not offer a save and does
not send one. That agrees with the cookbook's bug list from the other direction.

### 1.6 The archive corpus

`docs/HAKEN_ARCHIVE_CORPUS.md`: 529 Osmose factory presets as Haken-Editor
archives, fully decoded by `scripts/archive.py`, each rule proven against a
preset held in both forms (156 comparisons, 156 agreements). The structural
differences are known and stated. **Three of them decide whether an archive can
be authored rather than merely read**, and §3 turns on them:

- **`ccMatVal` in these files predates the A′..V′ bank** (added at 10.30). Every
  archive value ≥ 23 is 22 low, and all 529 report `ccVersHi/Lo` of 7.59–7.113.
  *"Anything replaying one of these files to a modern DSP would write G′ where it
  meant constant 1."*
- **An archive stores only what differs from default**, and *"a file cannot say
  where the default is"*. A dump states all 72 stream-20 ids every time; an
  archive states a subset. **The mapping from a dump to an archive therefore
  requires a default table this project does not have and cannot derive from
  files.**
- **The packing is unverified at 10.52.** *"What is untested, and cannot be
  tested from files alone, is whether the packing itself is the same in a
  10.52-era archive; there are none here to look at."*

---

## 2. What a saved preset has to carry

Two lists, because there are two candidate stores and they carry different
things.

### 2.1 What is in the buffer, as far as a dump can see

A configuration dump off this instrument states, and the panel already decodes:

| facet | where | modelled? |
|---|---|---|
| preset **name** | `s_Name`, stream 0 | yes — `Dump.preset_name` |
| macro labels, `C=` tags, `A=` author | `s_ConText`, stream 1, **one field in that order** | yes — `state.parse_*` |
| **72 stream-20 configuration ids** | `s_Mat_Poke` | yes — `Dump.matrix` |
| **the patch points** — the thing we edit | bare ch16 `ccRow`/`ccCol`/`ccMatVal`, in no stream | yes — `Dump.cells` |
| **90 macros**, 14-bit | ch1 CC behind prefix 86/97 | yes — `Dump.macros` |
| **~42 other channel-1 controls** | ch1 CC | yes — `Dump.ch1_cc` |
| **formulas**, 79 parameters each, up to 44 | stream 19, keyed by `ccFormSel` | yes — `Dump.formulas` |
| kinetic / BiqSin / convolution properties | streams 11, 12, 14 | **no** — carried by dumps, modelled by nothing |
| the three **preserve flags** 56/57/58 | stream-20 ids | yes, and two are on the panel |

### 2.2 What the Osmose's own save record holds

From the front-panel dialog (§1.1): **name, type, character**, plus playlist
assignments, a favourite flag and a midi assignment which the save explicitly
does *not* change, and two scope options — *save sensitivity* and *save playing*.

**These two lists are not the same list, and nothing joins them.** `type` and
`character` are the Osmose's tag fields; `C=` codes are Haken's. Whether the
Osmose writes its own fields back into `s_ConText` when it saves, or keeps them
separately and lets `s_ConText` through unchanged, is unmeasured. §6 R3 answers
it as a by-product, and the answer decides whether a saved preset's tags can be
read back by the panel at all.

### 2.3 Uncertain, and how each is settled

| question | settled by |
|---|---|
| does a front-panel save capture a MIDI-injected **matrix edit**? | R3, whole-patch diff |
| …a **stream-20 poke**? a **macro**? a **formula**? | R3, facet-by-facet dump comparison in the same run |
| does it capture the **preserve flags**? | R3 **plus a power cycle**, with a control run, exactly as `probe_preserve.py flash / flash-check` does |
| does the saved preset's `s_ConText` carry our macro labels, or the Osmose's own name/type/character? | R3, comparing the two dumps' control text |
| what **address** does the saved preset get? | R2, then R3 step 5 |
| do streams 11/12/14 survive? | R3, but nothing models them, so the answer is only recorded |

---

## 3. The approaches, weighed

### A — the instrument saves it; the panel makes that correct, safe and recorded

The panel never sends a store. It edits the current-preset buffer, as it already
does; it says clearly that the edit is **live and unsaved**; it tells the operator
the front-panel gesture in the instrument's own words; and after the save it
re-reads the device and files the new user preset in the local library.

- **Cost.** Requires a human at the instrument. Cannot be automated, scripted, or
  driven from the panel alone. The panel's "save" is an instruction card and a
  reconcile, not a button that does the thing.
- **Risk.** Effectively none from us. Every message we send is in the class
  already measured reversible. The one irreversible act is performed by the
  instrument's own UI, behind its own confirmation dialog, by the person who
  wants it.
- **Evidence.** The vendor documents this as the *only* way (§1.1). The vendor's
  own editor does it this way (§1.5). This project's own wire layer already
  refuses the alternative for the same reason (§1.4). Three independent sources
  converge.
- **What it needs to be true.** Exactly one thing: that the front-panel save
  captures a MIDI-injected edit. One experiment (R3), whose own undo is a
  front-panel deletion or, failing that, one disposable user preset.

### B — send `ccStore`

Three messages on ch16: `ccBankH category; ccBankL presetHi; ccStore presetLo`.
The encoding exists, is tested, and is byte-identical to the header.

- **Cost.** Almost none to build. `store_preset` is already written.
- **Risk.** Two levels. `catUser` 0 probably lands in the DSP's perpetually
  overwritten scratch slot — most likely harmless and invisible. `catSSlot` 127
  targets a **system preset slot**; the header says it is only legal *"in
  sequence as part of Update File 2"*, but a gate stated in a comment is a claim,
  not a measurement, and this is the one message class in the whole protocol that
  could destroy factory content. It goes on the never-send list (§8) regardless of
  what else is decided.
- **Evidence.** For: the header, dated 10.33 against firmware 10.52. Against:
  §1.1, §1.4, §1.5 — the vendor's documentation, the vendor's own client, and
  this project's own written refusal.
- **The decisive problem is verification, not risk.** `ccStore` acknowledges
  nothing. The only observable is a later recall — and if presets live on the
  mainboard, a recall is answered by the mainboard, which would show nothing
  whether or not the DSP wrote something. **So a negative result from `ccStore`
  is uninterpretable by construction**: "it did nothing" and "it did something
  where nothing can see it" produce identical bytes. That is the same shape as
  *"ignored and not implemented are the same bytes"*, one level worse, because
  here even a *positive* is ambiguous — a name that changes in the next dump
  tells us the DSP's copy moved, not that the Osmose's browser has a new preset.

### C — build an archive and retrieve it

`ccDInfo cfRetrieveArch` (121) → the archive's messages → `archiveEof` (123) with
`ccArchCnt` (119) for the count check → `curGloToFlash` (8) to end the retrieve.

- **The genuine attraction**, and it is real: this is the **only** path in the
  protocol with an acknowledgement — `archiveOk` (5) / `archiveFail` (6) — plus a
  message-count verification the device performs itself. In an instrument that
  answers nothing, that is worth a lot.
- **And this project already decodes the format**, proven against 529 files and
  six presets held in both forms.
- **It fails on authoring, not on reading.** Decoding an archive and *writing*
  one are different problems, and the corpus establishes the second is not
  currently possible: **an archive states only what differs from default, and no
  file can say what the default is.** A dump gives us all 72 ids; converting that
  to an archive means deciding which to omit, and the omission is the encoding.
  Stating all of them instead changes the file's semantics and is untested.
- **Three further blockers.** The corpus is 7.x-era, so `ccMatVal` is 22 low and
  the packing at 10.52 is unverified — *"there are none here to look at"*. The
  retrieve terminates in `curGloToFlash`, which the header says writes *"global,
  calib, Map, current"* — it takes the **calibration and the tuning Map** with it,
  which is the precise reason the owner's standing decision avoids it. And the
  acknowledgement is the **DSP's**, about the DSP's archive machinery — which is
  exactly the layer the vendor says no longer owns Osmose presets. `archiveOk`
  would tell us the DSP was content, which is not the question being asked.

### Decision

**A.** It is the only approach whose failure mode is "nothing happened", the only
one the vendor documents, and the only one where a negative result is
interpretable. It is also the only one that does not require this project to
perform an act it cannot undo.

**B is kept on the ladder** as a low, late, gated rung — not because it is likely
to work, but because `userToMidi` and a user-bank recall are cheap reads that
inform A as well (A needs an *address* for the saved preset), and because a
`ccStore` to `catEdBuf` is the least destructive store that exists and would
settle a question three documents currently answer with "probably".

**C is rejected**, and the reasoning is recorded rather than the conclusion,
because the blocker is the missing default table and not the protocol. If
`cfCreateArch0` is ever run (§6 R1b — it is a *read*), this project would hold a
10.52-era archive of a known preset, and the defaults become derivable by
differencing it against that preset's dump. **That is the experiment that would
reopen C**, and it is safe.

---

## 4. Why the human performs the irreversible step

This deserves stating on its own, because it reads like a limitation and is the
design.

The rule this project already derived — *"when a probe's undo is the message
under test, find an unrelated undo, otherwise a failure and a clean run are
indistinguishable"* — has a stronger form here. **When an act has no undo at all,
find someone who can decide to take the risk, and give them the information
rather than the button.**

The Osmose's own save dialog already does three things this panel cannot do as
well:

1. It states what will be lost — *"you are about to overwrite 'fm reed'. tags and
   content will be overwritten"*.
2. It distinguishes **SAVE** (overwrites, possibly a factory preset) from
   **DUPLICATE** (creates a new user preset with a unique name). DUPLICATE is
   non-destructive by construction.
3. It is on the instrument, where the person can see the preset name they are
   about to replace.

A SAVE button on this panel would have to reproduce all three, over a protocol
that cannot confirm any of it, on a device whose preset store the protocol does
not reach. **The panel's contribution is the part it is uniquely good at**: it
knows a matrix edit is outstanding, it knows what changed and against what
baseline, and it holds the 609-row library that will need a new row afterwards.

---

## 5. What the panel offers, and what it refuses

### Offers

**An UNSAVED state at the level of the preset.** Half of this exists: `Matrix`
already holds `_baseline` (the preset **as it loaded**), computes
`edited_points(shown, baseline)`, draws each edited cell with the orange
`Theme.edited` ring, and exposes `editedCount` and `baselineKnown`. What is
missing is a statement about the *preset* rather than the *cells*, near RESET,
which is already the undo for exactly this set.

**Where it goes is not settled here, and the budget is why.** The hero row
already carries three view segments, VERIFY, HELP, RESET, RE-READ and a 64×42
CLOSE, and INFO left it for the preset panel precisely because the row was
full. Two more controls do not obviously fit, and *"nothing on screen says
when a budget stops being met"* — the last item simply leaves the panel. So
the placement is a layout question for the implementation plan, measured
against `test_design.py`'s expressions rather than asserted here.

Note the discipline that must not be broken: **the badge deliberately does not
get it.** `_publish_ribbon` is never fed from an expectation, because the badge is
a claim about the STORED preset. An unsaved edit is precisely not one. That rule
becomes *more* important once "stored" is a thing the user can change.

**A HOW TO SAVE card**, reachable from the patch detail, stating the front-panel
gesture in the instrument's own words: Presets → Save → set *name* → **DUPLICATE**.
It says why DUPLICATE rather than SAVE. It is text, and it sends nothing.

**A SAVED — RE-READ button.** After the operator has done it, one tap
commissions the same ~605-message configuration `verify_patch()` already
commissions, and the reconcile in §6 files the result. This is the only new wire
traffic the whole feature adds, and it is a read this panel already makes every
ten seconds.

**The preserve-flag scope statement becomes accurate** — but only if R3 shows a
save captures them. Until then `On Preset Load · until power off` stays exactly
as it is. Changing that label on an unmeasured belief is how the 12.1 ms Pi
figure got quoted for a month.

### Refuses

- **No button sends `ccStore`.** Not before R4, and not after it either unless the
  owner says so in writing.
- **Overwriting a factory preset is impossible**, structurally rather than by
  care: the panel sends no store at all, and banks 30–89 are not legal store
  targets in the protocol regardless. If a store is ever wired up,
  `Category.SYSTEM_SLOT` is refused at the call site — `store_preset` already
  validates the category, and the refusal belongs above it too, as
  `probe_macro_lsb.py` enforces the CC 117 refusal at its call site rather than
  trusting the router.
- **No `ccTask` 8.** The owner's standing decision, and the header's own wording
  is worse than this project's comment was: it takes the calibration and the
  tuning Map.
- **No archive replay.** The corpus is 7.x-era and its `ccMatVal` values are 22
  low. `docs/HAKEN_EDITOR_EVIDENCE.md` §5.1 already says *"do not play an archive
  at the instrument"*.
- **No rename.** `rename_current` stays uncalled. On this instrument the name is
  the mainboard's and the DSP's copy is not what the screen shows, so a rename
  would look like it did nothing — which is the worst possible outcome for a
  control, because the user tries again.

---

## 6. The probe ladder

In order. Cheapest and safest first; each rung states its undo, or states that it
has none. Every rung follows the house pattern: the `ACTIONS` dict with a
`mutates` flag as the safety model, `--yes`-style consent named for what it
authorises, the scan lock, cleanup in `finally`.

**Nothing below R3 sends a message this project has not already sent.** Nothing
below R4 sends a message that writes.

---

### R0 — the judge, offline. NO HARDWARE.

`verify`. Build the comparator against the committed corpus before the wire is
asked anything: given two dumps, report facet by facet what agrees, what
disagrees and what is missing — patch points (whole-patch, never one cell),
stream-20 ids, ch1 CCs, macros, formulas, both texts.

**Why first.** *"When a probe's result has to be judged rather than merely
observed, the judgement is the part that can be silently wrong, and it is almost
always testable off recordings you already have."* A front-panel save that
captured only *some* of the buffer would look like a success to any check shaped
as "did the preset change?" — the same failure that cost sixty-two seconds of a
panel showing the wrong preset. `tests/fixtures/corpus/` holds six presets in
both wire and archive form and four scenarios; the comparator must be driven
against them and must never report IDENTICAL for a truncated pair.

**Undo:** n/a.

---

### R1 — `ccTask` 32 `userToMidi`. One message. Reads only.

Header: *"rx: request sSys, and analysis names, and uPreset names with their
cats, and current preset definition"* (6.19, 10.41), framed by `tx` markers
`beginUserNames` (54) and `endUserNames` (55). Never sent by this project.

**What it settles.** Whether a user-preset name list is readable at all, and
**whose list it is**. If it returns 128 slots, that is the DSP's own user area —
which corroborates §1.4's account from a second direction and is a strong
argument for A. If it returns something matching the Osmose's browser, the whole
picture changes and B is back in play.

**Run `control` first.** Two dumps with nothing sent between them, to establish
the floor. `ch16 cc82` and `ch1 cc82` move on their own; a before/after
comparison is only as good as its list of exclusions.

**Reading a negative.** Silence is ambiguous between *ignored* and *not
implemented* — but the version stamp discriminates, and 6.19/10.41 against 10.52
predicts implemented. So silence here is a real finding about this firmware, and
must be written *"this firmware does not answer it"*, never *"the device does not
implement it"*.

**Undo:** none needed. Caveat: it also asks for the *current preset definition*,
so expect a full configuration behind the names. Harmless, and the collector
must be opened before the request leaves.

---

### R1b — `ccDInfo cfCreateArch0` (ch16 CC 110 = 100). One message. Reads only.

*"rx: start archive creation (preset to archive) — value 100 selects edit buffer
(userPreset0) as source."* The device transmits; we record. Framed by `tx`
`edRecordArchive` (120) and `cfRetrieveArch` (121), terminated by `archiveEof`
(123) and `archiveToFile` (124), with `ccArchCnt` (119) carrying the count and
`archiveOk` (5) / `archiveFail` (6) as the verdict.

**Why it is on the ladder even though C is rejected.** It is a read with an
acknowledgement — the only one this protocol has — and it would yield **a
10.52-era archive of a preset we also hold as a dump**. Differencing the two
gives the default table whose absence is the reason C fails. It also exercises
`archiveOk`/`archiveFail` and so answers, for real, whether this firmware's
archive machinery is alive.

**The risk to check before running.** `createLed` (29) is *"turn on yellow LED for
archive create"* and is a separate message we do not send; nothing in the create
path is documented to write. But the header says the create sequence is what the
*Editor* answers, and this project is not the Editor — if the device waits for an
`edRecordArchive` handshake it may sit in an archive-create state. **The exit is
documented**: the retrieve path *"does not exit archRetrieve until later at
`curGloToFlash`"* — which is about retrieval, not creation, and leaves the create
side's exit unstated. **So this rung needs one more reading of the header before
it is run, and if the exit cannot be established from the header, it moves below
R3 and behind consent.**

**Undo:** none identified. This is why it is flagged rather than scheduled.

---

### R2 — does a user bank answer? A recall, and recalls have an undo.

`cc0 = 90, PC 0` on channel 1 to the Haken port, then a configuration dump, then
recall home. Sweep a handful of `(bank, program)` across 90–94 and one or two
higher.

**The trap, and it has already caught this project once.** An empty slot does not
blank the name — the device answers with whatever was already loaded — which is
how a scan of banks 90–94 fabricated 371 rows. So the test is a **fingerprint
comparison** against the preset loaded *before* the sweep began, the way `Scanner`
already compares a fingerprint of the whole answer. Identical everywhere means
the banks are empty *or* absent and nothing more; anything different is a real
user preset and settles the address question outright.

**Undo:** recall the original slot — the same undo the matrix editor already
relies on, and the one that made create/delete testable.

**Constraints:** respect the recall gate; never transmit while a preset change is
underway; find the way home through the tracked export's **placed rows only**, as
`probe_standard_midi.py bank` does, and refuse to send anything at all unless
exactly one row matches.

---

### R3 — THE ONE THAT MATTERS. Does the front-panel save capture our edit?

**This is the whole design's load-bearing experiment, and it sends nothing that
has not already been measured reversible.**

```
1.  recall a known factory preset                       -> dump = BASELINE
2.  ONE matrix edit through the proven path:
      a value commit on a cell that ALREADY HOLDS a value,
      so the address is not an empty-cell guess          -> dump = EDITED
    judge: whole-patch diff, exactly 1 point differs
3.  *** THE OPERATOR, AT THE INSTRUMENT ***
      Presets -> Save -> name it something disposable
      -> DUPLICATE.  NEVER SAVE.
4.  dump                                                -> what does it call itself now?
5.  recall the factory preset (discards any residue)
    recall the new user preset (address from R2, or by front panel)
6.  dump                                                -> SAVED
    JUDGE: does SAVED's patch carry the edit?
           whole-patch diff against EDITED, not against the cell.
           then facet by facet: matrix ids, ch1 CCs, macros,
           formulas, both texts, preserve flags.
7.  finally: recall home.
```

**Step 2's choice of cell is not incidental.** Writing a cell that already holds a
value makes the restore exact and independent of the message under test — the
same reasoning that made the 2026-08-02 commit run sound.

**Step 6's "whole-patch diff" is the load-bearing part, not the cell.** A blind
commit that landed on the wrong cell looks like a clean success at the cell you
asked about, by luck, and nothing but comparing all the points catches it. That
holds doubly here, where a save might capture *part* of the buffer.

**Step 3 says DUPLICATE and never SAVE**, and the reason is the undo:

- **DUPLICATE** creates a *new* user preset. It destroys nothing. Its undo is
  deleting that user preset.
- **SAVE** overwrites the currently loaded preset — *"Careful: You can overwrite
  system and user presets this way"*. Its undo does not exist.

**The honest statement about R3's undo.** Deleting a user preset from the Osmose's
front panel is **not documented in the cookbook and I have not confirmed it
exists.** If it does, R3 is fully reversible. If it does not, the residue is one
disposable user preset in a bank of 128, which is why step 3 insists on a
throwaway name and an empty slot. **That cost is stated rather than discovered**,
and confirming it is the operator's one job before the run (§11).

**A power-cycle follow-up settles the preserve flags**, and needs the
`probe_preserve.py` discipline in full: three runs, one of them a control,
because *"nothing in software can confirm the instrument was actually switched
off"* and a `--no-commit` control is what makes the result robust to the operator
having skipped it.

---

### R4 — `ccStore`. WRITES. Gated on the owner, and only if R3 fails.

Two sub-rungs, in order, and neither is reached unless R3 says the front-panel
path does not work.

**R4a — `ccStore` to `catEdBuf` (126).** This is `rename_current` minus the flash
commit. The header calls it a store into the edit buffer; pachde-CHEM does
exactly this. It consumes no user slot and writes no flash. Observable: does the
next dump's `s_Name` carry the new name?

- **Undo:** recall the preset, which reloads its stored name.
- **`persist=False`. Never `flash_commit()` in the same session.**
- **Declare the weakness of the negative in advance.** If the name does not
  change, that is consistent with the DSP having accepted it into a copy the
  screen never shows. Write it as *"no change observable in a dump"*, never as
  *"the store did nothing"*.

**R4b — `ccStore` to a user slot R2 proved EMPTY.** Only if R4a produced an
observable effect, and only with explicit authorisation naming the slot.

**Never** `Category.SYSTEM_SLOT`. **Never** in the same session as `ccTask` 8.

---

## 7. Where the irreversible step sits, and what guards it

**It sits at R3 step 3, and it is not ours.** It is a person pressing DUPLICATE on
the Osmose's own front panel, after the Osmose has told them what it is about to
do.

Guarding it, in the order the guards apply:

1. **The panel never sends a store.** There is no code path from a finger on this
   surface to `ccStore`, `curGloToFlash`, or an archive replay. §8 is enforced at
   the call site, not by convention.
2. **DUPLICATE, not SAVE**, stated in the probe's docstring, in the on-screen
   card, and in the operator instruction. DUPLICATE cannot overwrite anything.
3. **The target is an empty user slot**, named disposably, chosen before the run
   rather than during it.
4. **The instrument's own confirmation dialog** stands between the intent and the
   act, and it names the preset it would replace.
5. **R0's comparator exists before R3 runs**, so the run contains exactly one new
   thing — the wire — and its verdict cannot be silently wrong.
6. **The undo is established before the run**, by the operator reading their own
   instrument's menu (§11 item 3). A run that starts without knowing whether the
   undo exists is a run that has to be right first time.

And the second irreversible act, if R4b is ever reached: **`ccStore` into a user
slot.** Its guards are the owner's explicit written authorisation naming the
slot, R2 having proved that slot empty, R4a having produced an observable effect
first, and `catSSlot` refused unconditionally.

---

## 8. The never-send list

Enforced at the call site, in a probe and in the app, not in a comment. Each with
the header's own words.

| message | value | why never |
|---|---|---|
| `ccStore` with `catSSlot` | ch16 CC 112, `ccBankH` = 127 | writes a **system preset slot**. The header's *"only in sequence as part of Update File 2"* is a claim, not a gate we have measured |
| `ccTask storeFactSetup` | 51 | *"copy calib/global/userPre to factory setup backup"* — overwrites the factory backup with whatever is current |
| `ccTask Empty1..Empty8` | 115–122 | *"Empty to … set-of-16 user presets"* — **each one erases sixteen user presets** |
| `ccTask Demo1..Demo8` | 107–114 | overwrites the same sixteen with a demo assortment |
| `ccTask curGloToFlash` | 8 | takes the **calibration and the tuning Map**; acknowledges nothing; only a power cycle confirms it. The owner's standing decision |
| `ccTask` firmware/update family | 17, 18, 19, 42, 43, 44, 57–59, 71, 76–78, 91–93, 100, 103, 123, 124, 127 | firmware download, flash burn, recovery mode, reboots |
| `ccMatOp matBegPos` | 116 | already on the list: a stray one turns the next selection into a MOVE |
| ch1/ch16 CC 117 | — | already on the list: silently disables `haken local control` |
| archive replay of any corpus `.mid` | — | 7.x-era; `ccMatVal` ≥ 23 is 22 low |

The `ccTask` block is the dangerous one because it is a **single CC with 128
meanings**, half of them destructive, and this project already sends four of
them. Whatever wires a new task up should take a `Task` enum member and refuse an
int, which `haken.task()` already does — and the enum should stay a curated
eleven rather than growing to 128.

---

## 9. What the local database does

A user preset is a new row from a source the store does not currently have, and
the store has burned itself twice on exactly this shape.

**The hazard, stated first because it is the important one.** `record()`'s rule 2
matches an addressless observation **by name, placed rows first**. A user preset
whose address R2 could not establish arrives addressless. **If the operator names
it after a factory preset — or if DUPLICATE's `fm reed1` is ever shortened by
hand to `fm reed` — the observation would enrich the FACTORY row**, writing a
user preset's author, tags and snapshot onto a vendor preset that never changed.
That is the 61-addressless-rows bug in a new coat, and `_absorb_unplaced` cannot
catch it because the addressless row is legitimate.

**The fix is a boundary, not a rule about authority.** A user preset is a
different *kind* of thing from a factory preset, and name-matching must not cross
between them:

- a new column (`user`, or equivalently `bank >= 90`) marks the row's kind;
- `_by_name` never returns a row of a different kind;
- the partial unique index on `lower(name) WHERE bank IS NULL` gains the kind, so
  the database itself will not hold the collision.

That is a migration — revision 0008 — and it must be written before anything
records a user preset, because a row filed under the wrong identity is not
repairable afterwards by anything except the operator remembering.

**A new `Source`.** Not `RECALL_ANSWER`: the dump is a recall answer, but the
*event* is "the operator created this". Whether it needs its own member depends
on whether it should be allowed to overwrite — and it should, since the dump
behind it is the device's complete account. The simplest correct thing is to
record it as `RECALL_ANSWER` and let the *kind* column carry the distinction,
which keeps `Source`'s meaning intact (authority of the speaker) and does not
overload it with provenance.

**The snapshot is the point.** A user preset with a snapshot seeds in 0.28 ms
like every other preset, so R3 step 6's dump is not merely verification — it is
what makes the saved preset usable. The reconcile in §5 exists to capture it.

**And the export becomes a backup of something irreplaceable.**
`preset_database.json` deliberately carries no snapshots, and for 609 factory
presets that is right: the vendor can regenerate them and a rescan refills the
cache. **A user preset is the one row in the library nothing can regenerate.**
That does not necessarily mean putting snapshots in the export — it means saying
so, and it means `backup_pi.sh`'s verifier should know that a database with user
rows is carrying data no other artefact holds.

---

## 10. What would change, if it is built

No file list is prescriptive here, because R3 decides the shape. What A would
touch:

- `scripts/probe_save.py` — new, the ladder above. `verify` / `control` /
  `names` (R1) / `banks` (R2) / `capture` (R3) / `store` (R4, behind consent).
  **Reads only up to R4.**
- `osmose/qt/models/matrix.py` — a preset-level unsaved statement built off the
  `_baseline` / `edited_points` machinery that already exists.
- `osmose/qt/qml/…` — the HOW TO SAVE card and the SAVED — RE-READ control on the
  patch detail's hero row.
- `osmose/core/engine.py` — the reconcile after a re-read; nothing new on the
  write path.
- `osmose/store/presets.py` + a revision `0008` — the kind boundary of §9.
- `docs/DEFERRED.md` — a *store / name a user preset* entry. **There is none, and
  three files already cite one**: `TODO.md`:1203, `TODO.md`:333, and
  `haken.py`'s `set_control_text` docstring (*"see docs/DEFERRED.md"*). That is a
  dangling pointer of exactly the kind `CLAUDE.md` § Conventions was amended to
  prevent, and it should be repaired whether or not this feature is built.

---

## 11. What cannot be planned yet

Each with the experiment that would settle it.

1. **Does the Osmose's front-panel save capture a MIDI-injected edit?** — R3.
   Everything rests on it. If no: A collapses, and the honest outcome is that the
   panel's matrix editor stays what it is, an editor of the loaded sound, and says
   so more loudly.
2. **Are user banks 90–127 addressable for recall?** — R2. The vendor's own
   document says *"CC0=90 to CC127**?**"* and *"(TBD)"*, so this is unresolved at
   the source.
3. **Can the Osmose's front panel DELETE a user preset?** — **only the operator
   can answer this, by reading the instrument's menu, and it decides whether R3
   has an undo.** Nothing in software can determine it. It is the one
   pre-condition of the whole ladder.
4. **Does `userToMidi` answer, and whose list does it answer with?** — R1.
5. **Does a saved user preset persist the preserve flags across a power cycle?** —
   R3 plus a power cycle plus a control run, `probe_preserve.py`'s three-row
   method.
6. **Does `ccStore` do anything at all on this instrument?** — R4a, and **its
   negative is weak by construction**; say so in the probe's docstring before it
   runs, not in the write-up afterwards.
7. **What does a 10.52-era archive look like, and what are the defaults?** —
   R1b's `cfCreateArch0`, if its exit condition can be established from the
   header. This is the experiment that would reopen approach C.
8. **Does the Osmose's save write its name/type/character back into
   `s_ConText`, or keep them separately?** — R3 step 6, comparing the two dumps'
   control text.

---

## 12. Corrections this spec makes to the existing documents

Recorded here rather than applied, since this is a design and not a change.

1. **`cfCreateArch0..16` are `ccDInfo` (CC 110) values, not `ccTask` values**, and
   they are a **read** — *"preset to archive"* makes the device transmit. The
   brief listed them among the tasks.
2. **`ccStore` = ch16 CC 112 is the store command** and no document in this
   repository's `docs/` mentions it. It is in `osmose/wire/haken.py` and in
   `HakenMidi.h`:296/:387 only. `docs/OSMOSE_MIDI_PROTOCOL.md`'s recall section
   should carry it beside the recall it replaces.
3. **`archiveOk`/`archiveFail` acknowledge the ARCHIVE path, not `ccStore` and
   not a save.** The brief's reading — *"a save path with a success/failure
   signal"* — is true of the path this spec rejects and false of the one it
   chooses.
4. **The user-bank range is vendor speculation, not vendor assertion.**
   `docs/OSMOSE_MIDI_PROTOCOL.md`'s bank table states banks 90–127 flatly; the
   cookbook's own p.596 carries a question mark and a "(TBD)". The table should
   carry the hedge.
5. **`osmose/core/scanner.py`:340 overstates.** Its comment says banks 90–94
   *"are not addressable on this device"*; the protocol doc says correctly that
   the 371 fabricated rows prove only that those slots answer with whatever was
   loaded — the documented behaviour of *every* empty slot. Two places in the
   tree disagree about the strength of one measurement.
6. **`set_control_text` has a second independent source for its caveat.** Its
   docstring says *"INFERRED, NOT DEMONSTRATED: pachde-CHEM only ever reads this
   stream"*. `docs/HAKEN_EDITOR_EVIDENCE.md` establishes that the **Haken Editor
   never writes it either** — a stronger negative, and not recorded anywhere.
7. **`docs/DEFERRED.md` has no store/name entry** while three files cite one.
8. **`docs/OSMOSE_MIDI_PROTOCOL.md`'s `ccTask` table is stale**: 88/89 are marked
   "tried? no" and were run, and work, 2026-08-02. Three other passages in the
   same file say so.

---

## 13. Summary

| | |
|---|---|
| **Chosen** | The instrument saves it. The panel states the unsaved edit, teaches the front-panel gesture, and reconciles afterwards. |
| **Rejected** | `ccStore` — no acknowledgement, and a negative result is uninterpretable because the mainboard answers recalls whatever the DSP did. Archive retrieval — an archive stores only differences from a default table this project does not have, the corpus is 7.x-era, and the path terminates in `curGloToFlash`. |
| **Load-bearing experiment** | R3. Does a front-panel DUPLICATE capture a MIDI-injected matrix edit? |
| **Irreversible step** | R3 step 3, performed by the operator on the instrument, behind the instrument's own dialog, using DUPLICATE into an empty slot. |
| ~~**The pre-condition only the operator can meet**~~ | **ANSWERED 2026-08-04: NO.** The front panel has SAVE, DUPLICATE and EDIT NAME — **no delete**. So every user preset this project causes is PERMANENT, R3 costs one for good, and a wrong save can be renamed but never removed. See TODO.md §3c. |
| **Nothing this project sends, at any rung below R4, writes anything it has not already proven reversible.** | |
