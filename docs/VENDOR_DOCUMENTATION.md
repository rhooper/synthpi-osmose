# What the shipped Haken Editor tells us

**TWO SOURCES, and §6 is the one that outranks the rest.**

1. **`ref/Haken Editor 1052/HE/`**, the support tree of Haken Editor build
   **1052**. Read 2026-08-02. §§1–5 are quoted from a file in that tree or
   computed from one. It covers the *documentation and data* territory — the
   user guides, `Data/`, `Firmware/` outside `SysPresets/`, the `.txt` files,
   `Build Support/`. The 529 Osmose preset dumps and the Max patches were read
   by other hands.
2. **Expressive E's own knowledge base**, four articles, **§6**. Haken's tree
   mostly says *Continuum* on it, which is why the scope rule below is the
   first section; these are the company that makes THIS instrument writing
   about it, so they are **[OSMOSE]** without an argument and they outrank a
   Haken statement wherever the two meet **on scope**.

   **They do NOT outrank it on fidelity, and §6.0 is why.** These four were
   read through WebFetch — a small model's paraphrase of a page — where §§1–5
   are transcribed from files on disk. §6 carries no quotations for that
   reason. **Read §6.0 before using anything in §6.**

Nothing in this document was sent to an instrument.

> **Sources and copyright.** The *EaganMatrix User Guide* and the *EaganMatrix
> Overlay Developer's Guide* are © Haken Audio; the *Osmose Preset Cookbook*
> is © Expressive E. §§1–5 quote them in page-cited excerpts of a sentence or
> three, as evidence for the analysis beside each; none is redistributed.
> §6 paraphrases Expressive E's knowledge base and quotes nothing, for the
> reason §6.0 gives. `NOTICE` lists these and every other third-party source.

---

## THE SCOPE RULE, AND WHY IT IS THE FIRST SECTION

**The Haken Continuum is a different instrument from the Expressive E Osmose.**
They share the **EaganMatrix sound engine** and nothing else: not the keybed,
not the arpeggiator, not the front panel, not the pedal handling. Most of this
tree says *Continuum* on it, and a Continuum statement is not evidence about our
instrument unless it is a statement about the engine.

So every claim below carries one of:

| label | meaning |
|---|---|
| **[ENGINE]** | EaganMatrix, shared — applies to the Osmose |
| **[OSMOSE]** | from an Osmose-specific source |
| **[CONTINUUM]** | does **not** apply |
| **[UNKNOWN]** | cannot be placed; what would settle it is stated |

**The vendor draws the line himself.** `EaganMatrixUserGuide.pdf` p.149 opens a
section titled *"EaganMatrix Programming Considerations for Expressive E
Osmose"*:

> "The Expressive E Osmose uses the EaganMatrix as its sound engine. Continuum,
> ContinuuMini and EaganMatrix Module presets are compatible across all
> instruments, including Osmose … even though the EaganMatrix programming
> constructs are identical in terms of preset construction."

and immediately: *"X, Z and especially Y are interpreted differently on Osmose
than on Continuum"* — the engine is identical, the way the hardware feeds W/X/Y/Z
into it is not. That is the boundary in one sentence.

`EaganMatrix Overlay Developer's Guide` p.106 says the same from the protocol
side, and it is blunt about the consequence:

> "**Your Overlay must detect if it is connected to an Expressive E Osmose or a
> Haken Audio EaganMatrix-based instrument.**"

---

## 1. THE THINGS THAT CLOSE OPEN QUESTIONS

These come first because turning an inference into a fact is worth more than new
surface area.

### 1.1 The instrument has been telling us its firmware version and its own identity in every dump — **[OSMOSE], measured**

`HakenMidi.h`:718-732 and the shipped header's `ccVersHi`/`ccVersLo`:

```
ccVersHi  = 102   the firmware version's top 7 bits (transmit only; precedes ccVersLo)
ccVersLo  = 103   ...its low 7 bits
ccCVCHigh = 104   5 bits of hardware type, 2 bits of the CVC serial's MSB
    hw_Mini = 5, hw_o49 = 6    the ContinuuMini and the Osmose, in the hardware field
```

Run against **captures already committed to this repository**, with no hardware
present (`scripts/device_identity.py`):

```
config-dump-fat-model-d.json          firmware  cc102=8 cc103=28 -> 1052 -> 10.52
config-dump-with-formulas-the-analog  hardware  cc104=24 -> hardw 6 = Osmose (hw_o49)
front-panel-change.json               ccEdState cc111=1 -> led blue, no AES input
scan-segment-b30p07-p10.json          dsp usage cc114=115 -> 76%
```

**All six captures agree.** Three results:

**(a) The DSP firmware is 10.52.** This project reads `HakenMidi.h` 10.52 and
`WHAT_IS_ADJUSTABLE.md` records that the version was *chosen* — "Use 10.52; the
10.7x copy at `src/em/` describes a later firmware". **The choice was right, and
it is now measured rather than assumed.** Two independent confirmations:
the shipped header regenerates `osmose/wire/matrix_names.py` **byte-identical**
apart from the filename comment (§2.1), and `Osmose Preset Cookbook V3.3` p.11
states *"Current Firmware: 2.1.21, DSP 10.52"*.

This also **refutes a warning that would otherwise have been alarming**.
`EaganMatrixUserGuide.pdf` p.149 says, in the vendor's own capitals:

> "**At some point Osmose will update to a 10.4x DSP firmware but currently
> Osmose still runs 10.09 DSP firmware with the Osmose 2.0.1x firmware. DO NOT
> TRY AND LOAD 10.4X CONTINUUM PRESETS ON OSMOSE AS THEY ARE INCOMPATIBLE WITH
> 10.09.**"

That is a statement about Osmose **2.0.1x**. This unit is 2.1.21 and reports
10.52. Had it stood, roughly half the id vocabulary this project relies on would
have been suspect. Note the general shape: **a vendor warning with a version
qualifier in it is a warning about a version, and the device can be asked.**

**(b) The DSP self-identifies as an Osmose.** `hw_o49 = 6`. This is the only
place in Haken's protocol where our instrument is enumerated, and it is the
sanctioned way to tell the two apart (`Overlay Guide` p.78). Worth having as a
connect-time assertion: a surface that assumed Osmose and met a Continuum would
misbehave in ways that look like protocol bugs.

**(c) The mystery CC 111 is identified.** `OSMOSE_MIDI_PROTOCOL.md` records an
unprompted `ch16 CC 111 = 1` every ten seconds and says, explicitly: *"What would
settle it: find 111 in `HakenMidi.h`."* Found — `HakenMidi.h`:876:

```
ccEdState = 111      the instrument's state, sent to the editor
    sLedBits = 0x0f,     ledOff=0, ledBlue=1, ledRed=2, ...
    sAesBits = 0x70,     aesInputNone=0, aesInput44p1=2, ...
```

Value 1 = **LED blue, no AES input stream** — an idle status heartbeat. Scope
**[ENGINE]**: the *name* is Continuum-facing (an Osmose has neither that LED nor
AES) but the message is emitted by the shared DSP and our unit sends it. The
corpus shows it takes value **6** as well (`ledYellow`, annotated *"download,
etc"*) during recalls — so it is not a constant, and it may be usable as a
"device is busy" signal. **It is not the DSP ping**; CC 117 is, and the rule
against echoing 117 is untouched.

### 1.2 CC 114 is a real DSP load meter, and the TODO's hypothesis was right — **[ENGINE], measured**

`TODO.md` §4 calls CC 114 *"free, per `HakenMidi.h`, and unclaimed"*, and an
early screensaver design doc (removed 2026-08-11; git history has it) pushed
back hard: *"nothing in this repository transcribes a CC 114 … It is a
hypothesis, not a signal."*

`HakenMidi.h`:900:

```
cc_txUsg_rxDis = 114   transmitted: the processing usage, thirty-two times the DSP
                       number plus the load in 4% units (0-25); received: the
                       utility sensor-display mode
```

**It is a signal, and it is already in our captures.** Decoded across the corpus:

| capture | duration | cc114 values | decoded |
|---|---|---|---|
| `recall-double-burst` | 2.0 s | 53, 82, 115 | dsp 1/2/3 at 84/72/**76** % |
| `poll-recall-collision` | 3.0 s | 52, 82, 115 | dsp 1/2/3 at 80/72/76 % |
| `scan-segment` | 12.0 s | 8 distinct | dsp 1/2/3, 64–76 % |

Three DSPs reporting in rotation, values varying run to run — which is what a
live load meter looks like and not what a constant looks like. It corroborates
`Osmose Preset Cookbook` p.64: *"Because Osmose is a 6x DSP EaganMatrix
instrument…"*.

**Caveat, stated rather than smoothed over:** the encoding gives `dsp# = v // 32`
and `usage% = (v % 32) * 4` with units documented as 0-25, and every observed
value satisfies that. But *why* an Osmose reports dsp numbers **1, 2 and 3** and
never 0 is not explained by anything read here. The percentages are usable; the
dsp numbering should not be presented to a user until somebody knows what it
means.

**Direction matters.** On **Rx** the same CC is *"Utility sensor-display mode"* —
which is why `Continuum Request Profile.mid` sends `cc114 = 3` (`drawDualRaw`,
"Raw Sensors") and then `= 0`. Never write CC 114.

### 1.3 The "Request Profile" files are **not** a handshake — **[CONTINUUM], and the brief's premise was wrong**

The task brief supposed `Continuum Request Profile.mid` and
`Continuum CEE Request Profile.mid` were *"probably the handshake this project
could never make work"* and might explain why the Osmose does not answer.
**They are not a handshake at all.** Decoded (`scripts/decode_haken_mid.py`):

```
Continuum Request Profile.mid       316 msgs, 32.2 s
Continuum CEE Request Profile.mid   892 msgs, 84.0 s
```

Both are one shape:

```
ch16 cc110 (ccDInfo)  = 127          open
ch16 cc115 (ccLogDump)= 0            "0 starts" a log dump
  repeat, ~267 ms apart:
    ch16 cc115 = 1..3                "1..3 role.ord request for next block of data in log"
    ch16 cc110 = 1..99               the Editor's own progress percentage
    ch9  cc8   = 64                  a fixed inter-block beat
ch16 cc114 (ccUsgDisp)= 3, then 0    sensor display mode, raw then off
ch16 cc110 = 0                       profileEnd — "erase Editor's Message Bar"
```

A **"Request Profile" is a scripted retrieval of the hardware diagnostic log**,
paced one block per ~267 ms, with the percentages driving the editor's message
bar. The plain file uses `ccLogDump` value **1** only; the CEE file uses **1, 2
and 3** — matching `HakenMidi.h`:401 exactly (*"0 starts, 1..3 role.ord request
for next block"*), because a CEE has three DSPs.

**`ccEditor` (116) and `ccEditorReply` (118) appear in neither file, and neither
does `ccTask` (109).** The actual editor handshake is the CC 116 → CC 118 pair
(`HakenMidi.h`:404-411, the editor announcing itself to the instrument), and
it is nowhere near these files.

**Therefore: nothing here explains why the Osmose does not answer the editor
handshake, and the question is not closed.** What it does do is remove a wrong
lead. And the Overlay Guide (p.17) makes the question much less important than it
looked:

> "The txPoke is a unidirectional command (you do not have to perform and Tx/Rx
> handshaking to use it in Overlays."

**There is no connect handshake required to write.** [ENGINE]

### 1.4 There **is** a partial dump, and this project's docs say there is not — **[ENGINE], unproven on hardware**

`CLAUDE.md` and `OSMOSE_MIDI_PROTOCOL.md` both state: *"**There is no partial
dump.** The `ccTask` list — `configToMidi`, `userToMidi`, `sysToMidi`,
`loadsToMidi` — is the whole of it … A name, a label or a patch point still
costs the entire configuration."*

`HakenMidi.h`:760:

```
contTxtToMidi = 22    the preset's control text to MIDI            10.36
```

and `anlysToMidi = 50` alongside it. **`ch16 CC 109 = 22` asks for the control
text alone** — the macro labels, the `C=` tag codes and the `A=` author — which
the Overlay Guide (p.156) shows as roughly forty messages against a
configuration dump's ~605.

**SENT AND ANSWERED, 2026-08-02.** Twice, on firmware 10.52: **73 messages
against 661**, text IDENTICAL to the full dump's byte for byte, compared facet
by facet, with a configuration either side showing nothing written. The
"roughly forty" the Overlay Guide implies is 73 in practice.

Two limits, both measured, and they are what decide what it is good for:

- **It carries stream 1 ONLY**, so it does NOT carry the preset NAME — `s_Name`
  is stream 0 and `Dump.preset_name` comes back empty. *"Which preset is
  loaded?"* still costs a whole configuration.
- **It is not terminated by a channel-16 program change**, so a collection
  around it closes on QUIET alone and `Dump.complete` is False for a perfectly
  good reply.

**The message saving is 9× where the TIME saving is about a third** — 0.39 s
and 0.64 s against 0.59–0.99 s for a full dump, because most of a partial's
wall time is the device's fixed response latency rather than transmission.
*"Nine times faster"* is the wrong quotation; the 9× is in messages, which is
what the collector and the decoder pay for against a 16 ms frame.

**It does not weaken the case for keeping the dump**, which is why nothing was
rewired for it: the name, the matrix, the patch points and the values still
cost the whole configuration.

`osmose/wire/haken.py`'s `Task` enum carries `CONT_TXT_TO_MIDI = 22` and
`ANLYS_TO_MIDI = 50` now. `scripts/probe_partial_dump.py`.

### 1.5 The factory preset map is confirmed, 525 of 529 exactly — **[OSMOSE], measured**

`Firmware/Update File2 1052 Osmose.txt` is a 530-line CSV manifest — the ordered
list of the Osmose system presets the editor installs:

```
-1, "SysPresets/Osmose/01Factory/abyss lands.mid"
-2, "SysPresets/Osmose/01Factory/acid bass.mid"
...
-529, "SysPresets/Osmose/01Factory/zenpercs.mid"
9999,"144"
```

Mapped by `bank = 30 + (n-1)//128`, `program = (n-1) % 128` and checked against
this project's own independently-scanned `preset_database.json`:

**525 exact name matches out of 529, and four that differ only in case or
whitespace** — `cvc 1 voice` / `cvc 2 voices` / `cvc 4 voices` differ in case,
and `'fm piano1 '` carries a trailing space. This said "529 exact … zero
mismatches", which overstates it and contradicts `HAKEN_EDITOR_EVIDENCE.md` and
`HAKEN_ARCHIVE_CORPUS.md`, both of which flag the same four.

**Every structural conclusion drawn from it holds**: the manifest and the
directory agree on all 529 presets, in order, and the four differences are
presentation rather than identity. The overstatement is the problem, not the
match — a count given as exact invites the next reader to treat a
case-insensitive join as a bug.

That confirms, from the vendor's side, four things this project had only from its
own scan:

1. Banks **30-33** are factory, 128 each; bank **34** programs **0-16** are the
   remaining 17. 512 + 17 = 529.
2. The wire is **0-based** — the off-by-one convention is right.
3. Bank 34 programs **17-96** (80 slots) are *not* in the manifest, which is
   exactly the doc's *"then Expansion 01 at PC 17-96"*: a separate download.
   Their authors in our database are G.Bonneau (60), C.Duquesne (14), E.Eagan (2).
4. **No shifted slots remain.** `repair_shifted_slots.py` did its job — a
   documented past fault, and this is an external check on the repair that does
   not depend on the device.

**The bank map is nonetheless incomplete.** `Osmose Preset Cookbook` p.596 gives
the whole space: *"CC0..CC29 – 30 Playlists / CC30..CC89 – 60 Factory Preset
Banks (5 used now) / **CC90..CC127 – 38 User Preset Banks**"*, and *"Categories
are no longer supported … **CC32 is no longer used**"*. Banks **90+ are user
presets** and appear nowhere in `OSMOSE_MIDI_PROTOCOL.md`.

**And this is where a Continuum reading would have gone badly wrong.** On a
Continuum, `ccBankH` is a **category** selector — `HakenMidi.h`:297: *"category
select … Categories 0..91 are for 'general use' … catUser = 0 … catEdBuf = 126 …
catSSlot = 127"*, where cat30 is `DY` (Dry) and cat34 is `EN` (Ensemble). On the
Osmose it is an Expressive E preset bank. **The two schemes collide in the same
CC.** `osmose/wire/haken.py`'s `Category` enum (USER=0, EDIT_BUFFER=126,
SYSTEM_SLOT=127) is Haken's scheme and is **[CONTINUUM]** for recall purposes;
the cookbook says outright that the editor can no longer store presets on an
Osmose (p.620).

### 1.6 The preserve flags need a flash write nobody has sent — **[ENGINE], from the Overlay Guide**

The Overlay Guide (Appendix G, pp.142-143) gives all three flags with a step this
project does not have:

> "**56 Preserve Surface Processing** — 1 = Preserve, 0 - Replace (default) -
> (round, split, mono, etc.) / **Then requires Channel 16, CC109=8 to write to
> flash**"

— and the same line for 57 and 58. `CC109 = 8` is `curGloToFlash`,
the write of globals, calibration, Map and current preset to flash (`HakenMidi.h`:747).

`probe_preserve.py` sets the flags and verifies them **across a recall**, which is
the right test for the documented failure and answers a narrower question than
durability. **Nothing has ever written them to flash**, so whether a preserve
setting survives a power cycle is untested. This is the same shape as the trap
already in `CLAUDE.md` — *"a write that reads back correct is not a write that
LASTS"* — one level further out: *a write that survives a recall is not a write
that survives a power cycle.*

**This one writes flash. Do it once, deliberately, never on a timer.**

---

## 2. THE AUTHORITATIVE TABLES

### 2.1 `User Guides/HakenMidi.h` — the vendor's own header, 1,701 lines

The single most valuable file in the territory, and the good news is that **this
project was already using it.** Running `scripts/gen_matrix_names.py`
(retired 2026-09-29 for `scripts/gen_haken_header.py`, which derives from
the reader's own copy) against the shipped copy regenerated
`osmose/wire/matrix_names.py` **byte-identical** except for the
source-filename comment.

So: the 177-id matrix and formula vocabulary this project reads a config dump
with is **confirmed against the vendor's shipped header**, not merely against a
third party's mirror of it. Copyright line: *"(C) Copyright 1999-2025"*, versus
the 1,852-line 1999-2026 copy in pachde-CHEM's `src/em/` which describes 10.7x.
The editor is build 1052 and the device reports 10.52. **All three agree.**

Sections worth mining that this project has not:

| section | line | what it holds |
|---|---:|---|
| `SSL_ch16` | 185 | every ch16 CC named, including the ten this repo has no name for |
| `SSL_ccTask` | 265 | all 128 `ccTask` values — the repo transcribes 5 |
| `s_Kinet_Poke` | 1496 | Kinetic bank ids, entirely unmined |
| `s_BiqSin_Poke` | 1551 | BiqBank/SineBank ids, unmined |
| `s_Conv_Poke` | 1610 | Convolution ids, unmined |
| Preset Load and Store | 291 | `catUser`/`catEdBuf`/`catSSlot`, store sequence |

Streams **16 (`s_MacroHi`) and 17 (`s_MacroLo`)** carry *"High/Low 7' of Macros
i..vi, m7..m90 (max 90 sData)"* — a **bulk path to all ninety macro values** that
sidesteps the CC-keyed collapse trap entirely. `osmose/wire/haken.py` defines
`MACRO_HI`/`MACRO_LO` but nothing decodes them. Worth checking whether a dump
actually carries them.

### 2.2 The tag vocabulary is confirmed twice over — **[ENGINE]**

`osmose/core/tags.py` was transcribed from pachde-CHEM's `preset-meta.cpp`, and
its docstring notes *"Expressive E document none of them"*. The editor carries
the vendor's table **twice**, in two non-redundant forms:

- `Data/components/CatsColl.txt` — code, group, index, **full name** (92 codes)
- `HakenMidi.h` `SSL_Cat1_Cat91` — **category number** 1..91 → code (91 codes)

`scripts/check_tags_against_vendor.py` diffs ours against both:

```
vendor CatsColl.txt  : 92 codes      project tags.py : 97 codes
IN tags.py, NOT IN VENDOR TABLE: ['BF', 'OG', 'SC', 'TO', 'ZZ']
in CatsColl but NOT in SSL_Cat1_Cat91: ['AR']
factory archives     : 86 distinct codes in use
FAULTS: 0
```

**Every code present, every code in the right group.** Five names differ only by
expansion (ours `Electric Piano`, vendor `Elec Piano`) — ours are better for a
touch panel. `ZZ` is our own pseudo-code.

Two real details:

- **`AR` (Arpeggio) is in `CatsColl.txt` but has no category number.** It can
  appear in a preset's `C=` list but cannot be selected as a category on a
  Continuum. It occurs **zero times** in our 670-row library.
- **The category *numbers* are [CONTINUUM]** — they are what `ccBankH` carries on
  a Continuum, and the Osmose uses that CC for banks instead (§1.5). Do not
  recall an Osmose preset by category number.

### 2.3 Codes in our library that Haken's table does not define — **[UNKNOWN], and it is a data-quality flag**

Cross-checking the 670-row library against the vendor's 92 codes:

```
in library, not in vendor table: A, BF, FG.Bonneau, N, OG, SC, TO
33 presets of 670 carry at least one
```

These split into two groups that want different explanations:

**Probably a real vocabulary extension** — `OG` (17 presets), `TO` (10), `SC` (2).
Seventeen occurrences of the same two-letter code, always in a plausible slot, is
not random corruption. Note `OR` (Organ, Haken's) occurs 20 times *alongside*
`OG`, so `OG` is not a mis-decode of `OR`. Most likely Expressive E extended the
list for their own library; nothing in my territory proves it. **What would
settle it:** whether the same codes appear in the vendor's own
`SysPresets/Osmose/**` dumps — which is the other reader's territory, and is a
question worth passing to them.

**Probably decode corruption** — `A`, `N`, `BF`, `FG.Bonneau` (one preset each).
`FG.Bonneau` is unmistakably the `A=` author field bleeding into the `C=` tag
list; that preset (`opeal`, bank 32 program 80) has an **empty author** and only
two tags. The single letters sit *mid-list*, which reads as a dropped `sData`
byte shifting the rest rather than a clean truncation.

Either way: **the browser cannot name a chip on ~30 presets**, and one preset's
author is wrong in the database. Small, but it is the kind of thing that is
invisible until somebody looks.

### 2.4 `Data/MidiPorts.txt` — what the editor believes about ports — **[UNKNOWN, weak]**

```
1, "MIDIOUT2 (Osmose)";
5, "MIDIIN2 (Osmose)";
9, "WinLoc 494 402 1844 1222 Scale 4 MusCnfAll 0 0 0 0 Theme 0 SurfDisp 1";
```

This is one Windows user's saved configuration, not a specification. Slot 1 is
out, slot 5 is in, and both name the **second** port pair — `MIDIOUT2`/`MIDIIN2`
is Windows' naming for the second interface of a composite USB device, i.e. the
**Haken** port. Consistent with this project's Port 2 rule, and worth exactly
that much: it is corroboration from a settings file, not a document.

`Data/MidiPorts default.txt` shows the shipped default is `default`/`unconnected`,
and `Build Support/Ed Build Instructions.txt` confirms the file is reset before
each release build — so the Osmose names in the shipped copy are a developer's
machine leaking into the release.

The substantive port question is answered by the **Osmose cookbook**, not here —
see §3.

---

## 3. WHAT THE GUIDES SAY, SCOPED

Full detail is in the two subagent reports folded into this document's history;
the load-bearing items:

### The Osmose keyboard and the two ports — **[OSMOSE], our finding stands with corrections**

`Osmose Preset Cookbook` p.65 tabulates *"Osmose Haken (Port 2) MPE output vs.
External Midi Mode MPE Output (port1)"*. The keyboard is emitted on **both**
ports; what is Port-2-only is the **MPE+** form — the CC87 fractional prefix,
channels 2-14, following the preset's polyphony and priority. Our rule ("the
keyboard arrives on the HAKEN port") is really *"the MPE+ keyboard stream we
decode is Port 2 by definition"*, and it holds.

One correction owed to `OSMOSE_MIDI_PROTOCOL.md`, and one that was owed the
other way:

- **Receive differs from transmit on 10.52.** p.65: *"In 10.52 DSP firmware,
  Osmose can accept MPE on channels 2-16."* This one stands.
- ~~**MPE members are 2-14, not 2-15.**~~ **WITHDRAWN.** Cookbook p.617 says
  *"Osmose Sound Engine uses channel 15 and 16 for control operations, so you
  can't play notes on them"*, and this file filed that as a correction TO this
  repository's own measurement. It is not one. Recomputed from the committed
  keyboard captures:

  ```
  keyboard-mpe-haken       note-on ch 2..13    velocity {127}       (1 value)
  keyboard-classic-haken   note-on ch 2..13    velocity {127}       (1 value)
  keyboard-mpe-play        note-on ch 2..16    velocity 5..127     (40 values)
  keyboard-classic-play    note-on ch 1        velocity 10..127    (47 values)
  ```

  `keyboard-mpe-play.json` carries note-ons on channels **15 and 16**, and
  `tests/test_keyboard.py::test_THE_ENGINE_CAN_ALLOCATE_A_VOICE_ONTO_CHANNEL_16`
  pins the second. "2-14" describes neither port.

  **This is the failure §1.1 of this very document teaches against** — *a
  vendor warning with a version qualifier in it is a warning about a version,
  and the device can be asked.* The device had already been asked, in this
  repository, and a page reference was promoted over the answer.

### `usb haken mode` — the cookbook contradicts itself, and p.135 is the right one

p.14 (menu summary) lists *"2/3 note + matrix (default)"*; **p.135** (the
step-by-step, with the option box drawn) lists *"3/3 disabled (default) – Editor
will not connect / 2/3 note & matrix (full editor access) / 1/3 note"*. p.135
agrees with this project's docs. Treat p.14 as a typo.

### An EaganMatrix preset can arpeggiate itself — **[ENGINE]**, and it is not the Osmose's arp

`Firmware/Descriptions/Arpeggiator 4 Step.txt` describes arpeggiation built
entirely from Shape Generators inside the matrix: *"The arpeggiation is created by
changing Shape generators that successively trigger each other in a circle"*.
That is engine-side and reachable. The **Osmose's own** arpeggiator — pattern,
division, gate, octave range, swing, ratchet — is mainboard, and the cookbook
p.14 puts it in the *Playing* menu beside Config rather than under *Synth*.

**The distinction matters for the Arp page.** Its controls are unreachable, and
that is confirmed; but "an Osmose cannot be made to arpeggiate over MIDI" would
be false — a preset can carry its own.

### The 682 `Firmware/Descriptions/*.txt` are the vendor's answer to "what belongs on screen" — **[ENGINE] in part**

Every one follows the same shape:

```
<name>
<prose>
Macro i (Filter): Frequency of the lowpass filter
...
v: (EnvDepth): ...        vi: (Release): ...
X: Pitch     Y: PWM depth     Z: Enveloppe sustain and volume
Ped1: sustain     Ped2: sutenuto
```

Six macros, X/Y/Z, two pedals — which is the skeleton this project's surface
already draws. They are **Continuum** presets, so the prose is not about our
library, but the *shape of the vendor's own answer* transfers.

And the Osmose-specific version is stronger still — `EaganMatrixUserGuide.pdf`
p.154 and `Osmose Preset Cookbook` p.67:

> "**Osmose presets maximize the use of Macro Controllers** to allow for much
> more sonic variation using those controllers … there is not as flexible a
> surface as in the Continuum."
> "Notice how **all Macro Controllers have been assigned functions in the Osmose
> version**, versus the single Decay control in the Continuum version."

**The vendor's answer to `WHAT_IS_ADJUSTABLE.md` §7 is: the six macros, given
the most room, because on an Osmose they carry the variation a Continuum gets
from its playing surface.** That is what the panel already leads with.

One cosmetic warning, p.154: *"Osmose presets in general **do not use internal
Macro Controller editor text tags** … This is a cosmetic editor issue only."* An
empty `i=` label is intended, **not** a decode failure.

---

## 4. THE REST OF THE TERRITORY, BRIEFLY

**`Firmware/*.mid` (9 files at top level) — [CONTINUUM] firmware and synthesis
data.** Each opens `ch16 cc109 = 17` (`startFirmware`) or `= 18` (`startData`),
then hundreds of thousands of payload messages with `ccDInfo` percentages
interleaved. `Update File1 1052 2x6x.mid` is Continuum DSP firmware;
`Continuum Convolve/Spectral Sets/Mahling` are synthesis data.

**Note what is absent: there is no Osmose firmware here.** The only Osmose file
is `Update File2 1052 Osmose.txt`, the *preset* manifest. The editor can update a
Continuum's firmware; for an Osmose it supplies system presets only. That is
consistent with the header's two Osmose mentions, both about Update File 2 and
recovery-mode detection (`HakenMidi.h`:767, 783).

**`User Guides/Tutorials/*.mid` — [ENGINE] preset archives.** Two small files.
Each stamps its **authoring** firmware in the same `cc102/103` pair —
`Simple FM Tutorial.mid` reports **5.50**. Worth knowing that an archive carries
the version it was made under. Their text rides as *channel* pressure (`0xDF`,
one byte per message) rather than the `0xAF` `sData` the header specifies; noted
and not explained.

**`Third Party Support/`, `Explorations/` — [CONTINUUM].** 239 files: Beatstep
and Xkey templates, Omnisphere/SWAM/Warbl integrations, and ~180 `.mid` preset
explorations by Duquesne, Kram and Eagan. Nothing protocol-bearing. The Beatstep
templates are dated `10.4x` and the cookbook (p.101) notes they *"will no longer
work"* for transposition on firmware past 10.09.

**`Build Support/` — build instructions for the Max standalone.** No protocol
content. Confirms `MidiPorts.txt` is a per-machine settings file (§2.4).

---

## 5. WHAT TO DO NEXT, IN ORDER

Ranked by value per unit of risk. **Every one of these is a write to a real
instrument in daily use — none was performed here.**

1. **`ch16 CC 109 = 22`** (`contTxtToMidi`). One message, read-only, no flash. If
   it answers, macro labels + tags + author cost ~40 messages instead of ~605,
   and the announcement trap loses most of its sting. **Highest value, lowest
   risk.**
2. **Stamp `cc102/103` and `cc104` into every capture and every log banner.** Free
   — the bytes are already arriving. It makes "re-run after a firmware update"
   self-checking instead of a note somebody has to remember.
3. **`ch16 CC 109 = 8` after a preserve-flag write** (§1.6). Writes flash. Once,
   deliberately, with the values read back first.
4. **Decode streams 16/17** for the macro values, and compare against the
   CC-derived table. If they agree, it is a second witness; if they disagree, one
   of them is wrong and it matters.
5. **Ask the SysPresets reader whether `OG`/`TO`/`SC` appear in the vendor's own
   Osmose dumps** (§2.3). Costs nothing and settles a data-quality question.
6. **Mine `s_Kinet_Poke`, `s_BiqSin_Poke`, `s_Conv_Poke`** from the header
   (§2.1) — three whole id vocabularies this project has never read.

---

## 6. EXPRESSIVE E'S OWN KNOWLEDGE BASE — a DIFFERENT SOURCE, and the strongest scope this document has

**Read 2026-08-04**, supplied by the owner. Everything above comes out of
`ref/Haken Editor 1052/HE/`, which is Haken's tree and mostly says *Continuum*
on it — the whole reason § THE SCOPE RULE is the first section. These four are
**Expressive E writing about the Osmose**, published by the company that makes
this instrument, so they land as **[OSMOSE]** without an argument. That makes
them the strongest evidence in this file, and where they touch a Haken
statement they outrank it.

| # | article | what it settles |
|---|---|---|
| 257 | [Sensitivity menu](https://expressivee.happyfox.com/kb/article/257-sensitivity-menu/) | where the play port's velocity COMES FROM |
| 259 | [MIDI CC messages recognized by the EaganMatrix](https://expressivee.happyfox.com/kb/article/259-midi-cc-messages-recognized-by-the-eaganmatrix/) | the CC table, ch1, Haken port |
| 262 | [Triggering the EaganMatrix from an external device](https://expressivee.happyfox.com/kb/article/262-triggering-osmose-s-sound-engine-the-eaganmatrix-from-an-external-device/) | the MPE zone, and what velocity means on ch1 |
| 301 | [Changing presets with Bank Select and Program Change](https://expressivee.happyfox.com/kb/article/301-changing-osmose-s-sound-presets-from-an-external-device-with-bank-select-and-program-change-messages/) | the address space, and CC 32 |

### 6.0 EVERY QUOTATION IN THIS SECTION WAS WITHDRAWN — read this before the rest

**Written 2026-08-04, corrected the same day, and the correction is the most
useful thing in §6.** The four articles were read through WebFetch, which
answers a prompt against a page **using a small fast model**. What comes back is
a paraphrase. Four of its sentences were written in here inside quotation marks
as Expressive E's own words, and at least two were not.

**One of them manufactured a finding out of nothing.** §6.2 recorded a
contradiction between the vendor and a measurement of ours on the strength of
*"Channels 15 & 16 are reserved for the Haken Editor"*. The article instead
tells the reader not to SEND note data on those channels — an instruction to a
controller, saying nothing about what the instrument transmits. There was never
a contradiction.

So **nothing below is in quotation marks any more.** Each claim is reported in
substance and flagged as read at one remove. Anyone who opens these pages
properly should re-quote them and delete this notice. `docs/TRAPS_INSTRUMENT.md`
carries the rule as a trap: *a WebFetch summary is not the source text.*

### 6.1 THE VELOCITY QUESTION IS ANSWERED AT THE SOURCE — **[OSMOSE]**

This project measured the two ports and got two different answers, and §
"Expressive E and this project were both right about velocity" records the
reconciliation as *a fact about ports*. **The vendor gives the MECHANISM.**

- Article 262, on sending MPE in: the EaganMatrix ignores MIDI velocity — MPE
  Strike — in its MPE implementation.
- Article 257, on what the Osmose sends out under **External MIDI Mode**:
  internally the Osmose does not use MIDI velocity at all, and the velocity it
  sends for controlling external devices is derived from **the Pressure axis
  motion**.

**Both measured facts fall out of one design decision.** The Haken port's fixed
127 across all 303 committed note-ons is not a quirk of that wire — the engine
has no use for a velocity byte, so nothing varies it. The play port's real
5..127 is **synthesised for our benefit**, computed from how fast pressure came
on.

**WHAT THIS DOES NOT SAY, AND THIS ENTRY CLAIMED IT FOR ONE COMMIT.** It does
not make the voice lane's fallback the same quantity as a strike. Velocity is
derived from pressure **motion** — a rate, sampled as the note begins.
`Voice.pressure` is a **level**: `core/keyboard.py` rebuilds it from every
`aftertouch`/`polytouch` and `models/voices.py` re-emits it on the tick, so it
goes on moving while the note is held, and `Voice` has no onset-pressure field
at all. A strike bar is fixed at onset; the fallback bar breathes. **Related
axes, not one measurement at two moments.**

**And the comment it was said to improve on does not exist.** The claim was that
`Keyboard.strike`'s fallback was *"written as degradation to a lesser quantity"*
and that this understated it. No comment in the tree says that — `keyboard.py`
says *"the honest fallback is pressure, which is today's picture"*, a statement
of provenance, not a ranking. **The phrase being corrected was introduced by the
same commit that corrected it**, which is this repository's own named failure
mode wearing a citation.

**The operational conclusion is unchanged and now rests on something true:**
nothing needs to change. Velocity is drawn where it was measured and pressure
where it was not, and the flag between them (`velocity_known`) is exactly the
distinction the vendor's two sentences describe.

**The bound:** no derivation is given, so nothing here licenses computing a
velocity from pressure ourselves and calling it the instrument's. The play port
remains the only place this instrument's velocity exists.

### 6.2 THE MPE ZONE, STATED — **[OSMOSE]**, and the contradiction was an artefact

Article 262 gives the zone: individual notes on channels **2 to 14** (with a
parenthesised *2 to 12 for some presets* this entry originally dropped), the
master channel is **1** per the MPE standard, and channels **15 and 16** are for
communicating with the Haken Editor — stated as an instruction not to send note
data there.

That confirms the tree. This project's configuration traffic is ch16
(`haken.CH_CONFIG`), which is exactly the editor's channel, and we are speaking
as an editor when we use it.

**THERE IS NO CONTRADICTION WITH THE CHANNEL-16 OBSERVATION, and the one
recorded here was an artefact of a paraphrase.** This entry claimed the vendor
*reserved* 15 and 16 and set that against `probe_standard_midi.py notes --to
haken` seeing an allocated member channel of 16, concluding *"one document in
this repository is wrong"*. The vendor constrains what a CONTROLLER SENDS and
says nothing about what the instrument transmits, so the two statements never
met.

**What remains genuinely worth knowing**, stated at its real width: the
allocation of member channels above the keybed's own 2–13 is recorded in three
places, and **no committed capture holds an injected-note echo** — the ch16 case
in `tests/test_keyboard.py` is hand-built messages, not a replay. By this
repository's own rule that *a capture nobody replays is not evidence*, the
allocation range is the softer half of what we know about that port. Two
documents also disagree on whether it was three runs or four. *Settled by:* one
`notes --to haken` run captured to the ring.

### 6.3 VELOCITY ON CHANNEL 1 IS THE INITIAL PRESSURE — **[OSMOSE], and it is NEW**

Article 262, on legacy mono-channel playing: velocity sent on channel 1 is
interpreted as a first Pressure (Z) value.

**Nothing in this repository knew this.** It explains a measurement already
taken and filed as a curiosity: a plain ch1 note-on at velocity 127 *sounds*,
and this is why — the byte is not discarded on that channel, it seeds Z. So the
"four notes at velocity 100 and again at 127" comparison in
`docs/TRAPS_INSTRUMENT.md` was varying the initial pressure, which is the one
reading under which an audible difference is expected. The article adds a
caveat worth carrying: a sound produced this way may differ noticeably from the
same preset played from the Osmose's own keybed.

**THE CHANNEL-PRESSURE REQUIREMENT BELONGS TO MPE AND NOT HERE.** The article
requires channel pressure alongside note-ons **in its MPE section**, because
pressure describes the attack trajectory. Its legacy channel-1 section says
channel pressure is ignored completely — consistent, because on that path the
velocity byte has already supplied Z. This entry originally attached the
requirement to the legacy paragraph and concluded *"anything that ever PLAYS
this instrument needs that"*, which contradicts the sentence above it.

### 6.4 THE ADDRESS SPACE — CC 32 confirmed dead, and the SCANNER's floor is not the DEVICE's — **[OSMOSE]**

Article 301 puts bank select and program change on **USB MIDI Port 2, the Haken
port** (or DIN under `dsp in`), which is where `probe_standard_midi.py bank`
already sends them. Two confirmations:

- **CC 32 is not mentioned at all.** TODO item 8 closed the bank-select-LSB
  question off disk, on the cookbook's *"CC32 is no longer used"* plus the
  measured packing. The vendor's own how-to naming only CC #0 is a third
  independent agreement. **Closed, and it should stay closed.**
- **The device shows 1–128 where the wire is 0–127**, said outright — the
  off-by-one that put bank 34 seventeen slots out of true, and that identifies
  the firmware bug in TODO §3b.

**AND THE PLAYLISTS WERE NOT A DISCOVERY — THIS SECTION RE-DERIVED THEM FROM
DOCUMENTS THAT ALREADY HAD THEM.** Article 301 has CC 0 values 0–29 addressing
playlists 1–30 with PC picking the slot. That was recorded as *"a whole
addressable region this project has never touched"*, offered as new, and it is
none of those things:

- `docs/OSMOSE_MIDI_PROTOCOL.md`'s bank table has opened with `0–29 | Playlists
  1–30, 128 slots each` since **2026-07-27**, and calls them the ergonomic
  target for a control surface.
- `osmose/store/presets.py` has `PLAYLIST_BANKS = tuple(range(30))` as a live
  constant, `osmose/wire/haken.py` documents the split, and
  `scripts/scan_presets.py --all` is an implemented path that walks them.
- **§1.5 of this same document**, 400 lines above, already had it.

This entry additionally claimed the protocol doc *"stops reading as though the
space starts at 30"* — **an edit that was never made, to a table that never said
that.**

**What is TRUE, and it is a much smaller thing:** the running scanner does not
walk them (`core/scanner.py`), and the library holds no row below bank 30. So
the honest statement is *the scanner has never walked the playlists*, not *the
project has never touched them* — and the reason not to is unchanged: 30 × 128
recalls of an instrument in daily use, each provoking an unasked-for dump, for a
capability nothing has asked for. A playlist slot is also a REFERENCE to a
preset that has its own factory address, so a dump answering one reports the
preset's name with no hint which list asked — the same silence as *a dump does
not say which slot it came from*.

**The lesson is the one §1.5 was written for:** check this document against
itself before filing anything as new.

### 6.5 THE CC TABLE AGREES WITH `osmose.yaml`, WITH ONE QUALIFICATION — **[OSMOSE]**

Article 259 scopes itself: these are sent on **MIDI channel 1 to Osmose's USB
MIDI Port 2**, the Haken port. Then macros i–vi as **CC 12–17**, postgain 18,
global FX 1–4 as 20–23, FX mix 24, pregain 26, sustain 64, sostenuto 66 and 69,
**EQ tilt 83, EQ frequency 84, EQ mix 85**, compressor mix 93.

**Seventeen of the twenty match what this surface sends outright.** The
qualification is the pedal trio: `osmose/params/osmose.yaml` has no `cc: 64`,
`66` or `69` — sustain and the two sostenutos appear there only as *pedal
assignment target values*, what a pedal can be configured to emit. So the
agreement on those three is indirect, and the flat claim that every row matches
what the surface sends was wrong.

**The interesting part is what is absent.** The article is the vendor's own list
of MIDI CC messages recognized by the EaganMatrix, and **CC 117 is not in it,
nor is local control in any form.** The rule *"sending CC 117 disables `haken
local control`"* has no provenance anywhere in this repository — `grep -rn
"haken local control"` finds it stated at **20 sites** and sourced at none — and
it is not in `HakenMidi.h`, whose local-control CC is `ccLocal` = 122.

**This is a weak negative and must not be promoted past that.** The article is
plainly a curated list of *useful* controls rather than an exhaustive one — it
omits CC 9 `ccMonoSwitch` and CC 114, both of which this project has measured
arriving — so "not listed" is not "not recognized". What it does do is remove
the likeliest remaining source: if the rule came from Expressive E's
documentation, this is the page it would have been on. The honest form is
unchanged — *reported, unverified here, and the router refuses it regardless* —
and the search should now look at forums and incidents rather than the vendor's
pages.

---

## Scripts added

| script | what it does |
|---|---|
| `scripts/device_identity.py` | reads firmware version, hardware type, LED/AES state and DSP usage out of a JSON capture |
| `scripts/decode_haken_mid.py` | names every message in a Haken `.mid` against the header's own vocabularies, and splits engine from host hardware |
| `scripts/check_tags_against_vendor.py` | diffs `osmose/core/tags.py` against both vendor tag tables; exits non-zero on a fault |

All three are read-only and none opens a MIDI port.
