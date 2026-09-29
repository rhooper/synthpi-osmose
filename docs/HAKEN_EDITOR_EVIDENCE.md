# What the Haken Editor actually sends

Written 2026-08-02, from `ref/Haken Editor 1052/` — the official Max/MSP editor
for the EaganMatrix. Its 115 `.maxpat` files are JSON, so for the first time in
this project the *other end of the protocol* is readable rather than inferred.

**Everything below cites the subpatcher it came from.** Reproduce any of it with
`scripts/read_editor_patch.py show "<file>" <obj-id>`; that script is what
produced every listing quoted here, and it opens no MIDI port.

> **Sources and copyright.** The Haken Editor (build 1052) and its `.maxpat`
> files are © Haken Audio / Lippold Haken and are not redistributed here
> (`ref/` is gitignored). This document reproduces short excerpts — comment
> boxes and message-box text, each cited to file and object id — as evidence
> for the protocol analysis around them. `NOTICE` lists this and every other
> third-party source.

---

## 0. Two boundaries to hold in mind while reading

### 0.1 Continuum is not Osmose

The Haken Editor is Haken's editor for **Haken's** instruments. It reaches an
Osmose because the Osmose **licenses the EaganMatrix sound engine** — that
engine, and nothing else, is the shared part. Every finding is therefore tagged:

| tag | meaning |
|---|---|
| **[EM]** | EaganMatrix — the shared engine. Should transfer to the Osmose. |
| **[CONT]** | Continuum hardware or the Continuum's own preset store. Does not. |
| **[?]** | Unknown which, with the measurement that would decide it. |

### 0.2 Reading Max, in two rules

Almost every ORDER claim below rests on these, so getting them backwards
inverts the answers:

- **Outlets fire right to left.** `t 49 i i` emits outlet 2 first, then 1, then
  0. `buddy 3` likewise: outlet 2, then 1, then 0.
- **`append X Y`** turns a value `V` into the list `V X Y`, and `s ctlout` is the
  editor's own transmit bus taking `value cc channel` — its own comment says so
  (`_Haken_Editor_.maxpat` obj-22, comment obj-24: *"ctlout: val cc ch"*), and
  the bus resolves the channel with `expr $i3-1+0xB0` (obj-22 obj-5). So
  `append 44 16` is exactly `0xBF cc44 = V`.

---

## 1. **YES — a patch point can be written, and here is the sequence** [EM]

The editor's matrix write path is two subpatchers, and neither branches on which
instrument is attached — `HE Matrix.maxpat`, `HE MatrixPlotter.maxpat` and
`HE Matrix Text1.maxpat` contain **no** reference to `DeviceName`,
`isContinuum`, `isMiniMicro`, `isThick`, `isEaganMatrixModule`, `procPower` or
the string `Osmose`. Grep them; the whole chain is device-agnostic. **Nothing in
the sequence is Continuum hardware addressing.**

### 1.1 Selecting the cell — `HE MatrixPlotter.maxpat` obj-4

A click in the matrix runs `buddy 3` (obj-20), whose three inlets are the
operation code, the column (obj-75, `s SelectedColumn`) and the row (obj-76,
`s SelectedRow`). Right-to-left, that emits:

```
ch16 cc40 (ccRow)   = row      <- obj-34  append 40 16
ch16 cc41 (ccCol)   = col      <- obj-33  append 41 16
ch16 cc45 (ccMatOp) = op       <- obj-12  append 45 16
```

with the operation being, per the message boxes feeding inlet 0:

| op | box | gesture | header |
|---:|---|---|---|
| 116 | obj-44 | mouse **down** | `matBegPos` — the mouse went down at ccRow,ccCol |
| 127 | obj-36 | mouse **up** | `matSelPos` — the mouse came up: select the cell, or drag the value to it when a valid matBegPos stands elsewhere |
| 115 | obj-63 | **Alt**-click (obj-54 `modifiers` → obj-64 `sel 1`) | `matSelPosAlt` |

**So drag-to-move and Alt-drag-to-copy are implemented in the DSP, not in the
editor.** The editor states two positions and the device moves the value.

Deselect (obj-47, `t 127 63 15 b`, from `r DeselectMatrixPoint` and `r home`)
sends row **15**, column **63**, op 127 — the comment beside it reads
*"impossible row,col"*. Column 63 is past `nCols` (61).

### 1.2 Committing the value — `HE Matrix.maxpat` obj-8, `p EditMatrixPoint`

Comment obj-140: *"Keyboard editing of matrix point"*. A `key` object (obj-17)
feeds a `gswitch` (obj-4) whose single output is `append 44 16` → `s ctlout`.
**`ccMatVal` is sent ALONE. No row, no column, ever.**

| keystroke | path | what goes on the wire |
|---|---|---|
| `a`..`v` (97–118) | obj-55 `split 97 118` → obj-39 `- 96` | `ccMatVal` = 1..22 (A..V) |
| ...with the A′ page up | obj-43/obj-47 set the subtrahend to **74** | `ccMatVal` = 23..44 (A′..V′) |
| `w`..`z` (119–122) | obj-18 `split 119 122` → obj-60 `- 74` | `ccMatVal` = 45..48 |
| `1`..`9` (49–57) | obj-48 → obj-49 `+ 1` | `ccMatVal` = 50..58 |
| Shift-`S` / Shift-`C` (83/67) | obj-59 `sel 83 67` → `t 59` / `t 60` | `ccMatVal` = 59 / 60 |
| **Delete** (127) | obj-16 `sel 127 32` → obj-22 `t 0` | `ccMatVal` = **0** (`matNC`) |
| **Space** (32) | obj-16 → obj-36 `t 121` → `append 45 16` | `ccMatOp` = **121** (`matTogMute`) |
| `.` then 1–4 digits | obj-58 `sel 46`, obj-2 `expr`, obj-34 `t 49 i i` | see below |

The fractional constant, from `t 49 i i` (obj-34) firing right to left:

```
out2 -> obj-31  / 100   -> append 43 16     ch16 cc43 (ccMatDecHi) = value / 100
out1 -> obj-32  % 100   -> obj-7 `sel 0`    ch16 cc42 (ccMatDecLo) = value % 100
                                            ...SUPPRESSED when it is zero
out0 -> 49              -> append 44 16     ch16 cc44 (ccMatVal)   = 49 (matDec)
```

`sel 0` is what omits `ccMatDecLo`, exactly as the header says (omitted when
zero; it precedes ccMatVal and follows ccMatDecHi). **Order is Hi, then Lo, then the
commit** — and that is the order the device transmits in too:
`tests/fixtures/config-dump-fat-model-d.json` (off the tree since 2026-09-28 — the private osmose-data repository's fixtures/, and git history) carries `(41,14) (43,40) (44,49)`
and contains **no cc42 at all**, because every one of its fractions is a round
hundredth.

### 1.3 The write is gated on a reply from the device

`obj-4`'s gate (comment obj-3: *"keyboard input active? (matrix selection
highlited)"*) is **opened** by `r Hilite.Norm` and `r Hilite.Wide` and **closed**
by `r Hilite.Hide` and by `r clickCursLoc`. Those come from the device: in
`HE MatrixPlotter.maxpat` obj-4, `r ctlin16` → `route 45 …` → `route 117 118 119
120 …` maps

```
ccMatOp 117 matHiliteWide -> s Hilite.Wide      118 matHilite    -> s Hilite.Norm
ccMatOp 119 matNoHilite   -> s Hilite.Hide      120 matAtHilite  -> s Hilite.Here
ccMatOp 125 matClear      -> s ClearMatrix      126 matStart     -> s StartMatrixSend
```

**So the cursor is confirmable.** A prober can send row/col/matSelPos, wait for
the device to echo `ccMatOp` 117 or 118 (and `matAtHilite` 120 with the cell's
current contents), and only then commit — rather than writing blind. That is a
real safety property and this project did not know it existed.

**And the reply says WHERE, not merely "somewhere".** The same `obj-4`'s inbound
route is the whole thing:

```
r ctlin16 -> route 45 34 40 41 44 43 42
   out0 (cc45) -> route 117 118 119 120 125 126
                    -> s Hilite.Wide / Hilite.Norm / Hilite.Hide / Hilite.Here
                    -> s ClearMatrix / s StartMatrixSend
   out1 (cc34) -> s CFN          current formula number
   out2 (cc40) -> s CRN          current ROW number
   out3 (cc41) -> s CCN          current COLUMN number
   out4 (cc44) -> & 63 -> value  ...and >> 6 -> s Mute       (comment obj-5:
   out5/6 (cc43/42) -> expr 100*$i2 + $i3                     "Mute bit before CVN")
```

Two things fall out of it. The device states row and column as ordinary `ccRow`
and `ccCol` before the highlight, so `confirmed_at(row, col)` is answerable and
a highlight on the WRONG cell is distinguishable from no highlight — which is
the case that matters, because it means something else moved the cursor.

And **`& 63` / `>> 6` is our decoder, written by Haken.** `dump.py` masks
`~CELL_MUTE_BIT` and tests bit 6; this is the same arithmetic in Max, and the
closest thing to an independent implementation of `osmose.wire.dump` that
exists. It is also the sharpest statement of the asymmetry in §1.5: the editor
takes the mute bit APART on the way in and never assembles one on the way out.

`osmose/wire/haken.py::cursor_echo` decodes that window;
`probe_matrix_write.py point` asks the instrument whether it answers at all,
in three messages, writing nothing.

### 1.4 A third write nobody knew about: increment/decrement [EM]

`_Haken_Editor_.maxpat` obj-37, comments *"Modify Numeric Matrix Point
Left/Right Arrow"* and *"Modify numeric Matrix Point (as of firmware 9.70)"*,
cross-referenced in the patch itself to `p EditMatrixPoint`:

```
key -> p RepeatArrowLR -> out0 -> obj-1 `t 88` -> append 109 16
                                        ch16 cc109 (ccTask) = 88  numDecMat
                       -> out1 -> obj-3 `t 89` -> append 109 16
                                        ch16 cc109 (ccTask) = 89  numIncMat
```

`RepeatArrowLR` splits on `route -11 -12` (comment obj-4: *"platform-independent
keycode for left/right arrow"*) and adds auto-repeat — `del 200` then
`metro 50`. The user guide's table pairs them: *"Increase / Decrease Selected
Point — Right Arrow / Left Arrow"*, so **left is 88 `numDecMat` and right is 89
`numIncMat`**.

Header 10.52: `numDecMat = 88` steps a numeric matrix point down (dated 9.70) and
`numIncMat = 89`. **One message, no address, smallest possible change, and it
operates on the confirmed selection.** If a probe is ever run, this is a gentler
first experiment than `set_cell` — and note the auto-repeat means the editor
expects the device to take one every 50 ms.

### 1.5 What this means for `osmose/wire/haken.py::set_cell`

| our form | editor evidence | verdict |
|---|---|---|
| `ccRow` before `ccCol` | matches (`buddy 3` emits row first); also the order the device transmits | **confirmed** |
| `ccMatDecHi` before `ccMatDecLo` before `ccMatVal` | matches exactly | **confirmed** |
| always sending `ccMatDecLo` even at zero | the editor **omits** it when zero | divergence, deliberate, documented in the docstring — harmless if the device clears its register, safe if it does not |
| restating row and column before every commit | the editor **never** does this: it selects once with `matSelPos` and then sends bare `ccMatVal` | **not attested by the editor.** See below. |
| `muted=True` as `value \| 64` in `ccMatVal` | the editor **never** writes the mute bit in `ccMatVal` — space bar sends `ccMatOp` 121 `matTogMute`, and the header also has 122 `matSetMute` / 123 `matClrMute` | **CHANGED 2026-08-02.** `set_cell` commits a bare `ccMatVal` and states the mute as a following `ccMatOp` 122/123, always, in both directions. The DECODER is untouched: `+64` is right on the way in. |
| refusing a `ccMatVal` above 60 | matches: the editor's largest is 60 | **confirmed** |
| refusing a value carrying its own mute bit | matches | **confirmed** |

**The one real gap is whether a bare `ccRow`/`ccCol` positions the cursor for a
`ccMatVal` without an intervening `ccMatOp`.** The editor gives no direct
evidence — it always sends a `matSelPos` — and the answer matters, because
`set_cell` builds precisely that form.

Three things say it does:

1. **The header describes `ccRow` and `ccCol` as *"select row in matrix"* /
   *"select column in matrix"*, unqualified.** The operations that are
   selection-UI are marked `rx:` under `ccMatOp` and are a separate CC.
2. **The device's own transmission is bare row/col/value triples.** In the
   committed capture: `matStart(126)`, then `(40,0) (41,21) (44,8) (40,1) (44,7)
   …` — row and column elided when unchanged, no `ccMatOp` between cells, one
   `nyqOff(111)` at the end.
3. **A preset ARCHIVE writes them as bare triples, and an archive is played to
   the device verbatim** — see §5. That is a write, by the device's own preset
   loader, with no `ccMatOp` anywhere near it.

And one thing counsels care: **do not send `matSelPos` casually.** Its header
line makes a select a drag of the value whenever a valid matBegPos stands elsewhere. A stray
`matBegPos` left over from an earlier message would turn a selection into a
**move**. If `probe_matrix_write.py` ever uses the selection handshake, it must
send `matSelPos` with no preceding `matBegPos` in the same session, or it can
silently relocate a connection.

**Recommendation: the probe is worth running.** The message class is confirmed
device-agnostic, the value table is confirmed, the ordering is confirmed, and
there is now a *confirmable cursor* (§1.3) and a *minimal mutation*
(`numIncMat`/`numDecMat`, §1.4) that did not exist when the probe was written.

---

## 2. The stream-20 pokes: mechanism confirmed, and 71 ids the editor writes [EM]

### 2.1 The wire form — `_Haken_Editor_.maxpat` obj-491/obj-7, `p txFormCfg_txMatCfg`

The whole subpatcher is nine boxes. Comment obj-12:
*"stream type 19 txFormCfg: Formula Config data pairs (id,value) / stream type
20 txMatCfg: Matrix Config data pairs (id,value)"*.

```
r txMatCfg -> t l 20 :  out1 (20) -> append 56 16 -> s ctlout     ch16 cc56 = 20
                        out0 (l)  -> s polypresout16              0xAF id value
```

Three things this settles:

- **The stream select is re-sent before EVERY pair.** Not once per burst.
- **No terminator.** `ccStream 127` is never sent on the poke path — matching
  the header's *"s_StreamEnd … not required with stream_Poke"*.
- **`sData` really is `0xAF`**: `s polypresout16` reaches the output bus at
  `_Haken_Editor_.maxpat` obj-22 obj-64 → obj-29 `prepend 175`, and 175 = 0xAF.

That is exactly what this project already sends. **Confirmed.**

### 2.2 The 71 ids the editor writes, and where

`read_editor_patch.py feeders "s txMatCfg"` finds every `prepend <id>` wired into
the stream-20 transmitter. **Seventy-one ids**, and the *subpatcher* each one
lives in is itself the grouping the editor's own UI uses:

| n | ids | where in the editor |
|--:|---|---|
| 22 | 1, 2, 5, 6, 7, 9, 10, 11, 16, 35, 36, 39, 40, 41, 42, 46, 48, 52, 53, 54, 62, 63 | `HE PresetControls New.maxpat` |
| 36 | 3, 4, 64, 65, 70, 71, 72–86, 91–105 | `HE Matrix.maxpat` |
| 3 | 106, 107, 108 | `HE Matrix Text1.maxpat` |
| 3 | 44, 45, 60 | `HE SurfaceDisplay.maxpat` obj-8/obj-64 |
| 4 | 12, 13, 14, 15 | `_Haken_Editor_.maxpat` obj-14/obj-225 |
| 3 | 56, 57, 58 — the preserve flags | `_Haken_Editor_.maxpat` obj-14/obj-1 |

Two facts fall out of comparing that set against the header's `SSL_Mat_Poke`,
which names **74** of the 128 id slots:

- **Every id the editor writes is one the header names.** Not one of the 54
  unassigned slots is touched. So the id space is exactly as documented.
- **It writes 71 of the 74.** The three it never writes are **59
  (`ConfigToMidi`)**, **126 (`FromAnlys`)** and **127 (`ToAnlys`)**.

`docs/WHAT_IS_ADJUSTABLE.md` §4 says *"62 of the 72 reported ids are not on our
panel"* and that *"individual ids are unproven"*. That stays true per-id — but
the question of whether the *class* is writable across the whole range is
settled: the editor drives ids from 1 to 108 through one mechanism.

### 2.3 The three the editor deliberately does not write

**Id 59 `ConfigToMidi`, in the editor's own words** — `_Haken_Editor_.maxpat`
obj-14/obj-1, comment obj-2, verbatim:

> *"id 59: not set or read by Editor; it indicates the Continuum should output
> any config changes to Midi; used by third party devices"*

**This project is one of those third-party devices**, and this is the first
outside statement that turning it on is the intended use rather than something
we discovered. It also explains why the editor never has to deal with the
two-burst announcement/config pattern that dominates this project's design: the
editor does not enable the thing that causes it.

The other two are `FromAnlys` (126) and `ToAnlys` (127) — additive-analysis slot
addressing, which the editor drives from its own analysis UI rather than through
this transmitter.

### 2.4 The value vocabularies, and why a static table cannot hold them [EM]

`HE Matrix TypPolesEx.maxpat` carries the oscillator/filter vocabulary as
literal message boxes, and its comment obj-1 is the authoritative list:

> *"Type bits: OSCn=0, OSCi=1, OSCj=2, OSCp=3, SNois=4, LP=5, HP=6, BP=7, BR=8,
> AP=9, LS=10, HS=11, LP1=12, HP1=13, MUL=14, TANH=15, CRSH=16, GDEL=17,
> OSCpwm=18, LADDER=19. NB: For Phase Generator, Ladders, and PWMosc
> cascade/option bits select subtype. NB: For Jenny, cascade/option bits select
> Jenny decay."*

and the option menus it swaps between, verbatim from its message boxes:

```
clear, append Filter Cascade, append 1, append 2, append 3, append 4
clear, append Ladder Variant, append Transistor, append Diode
clear, append PWM Variant, append Linear, append Exponential (dsp intensive)
clear, append Phase Type, append Sum of 7, append Ramp Up (0..1),
       append Ramp Down (1..0), append Triangle (0..1..0)
clear, append Resonance Decay Contour, append Sharp (not bandlimited),
       append Smooth, append Hann, append None
```

This is `WHAT_IS_ADJUSTABLE.md` §4.3's conclusion arriving from the other
direction and confirming it: **`idOscFilOpt1..5` has five different vocabularies
and which one applies is a function of `idOscFilTyp` beside it.** The editor
rebuilds the menu when the type changes (obj-42 `sel 2 3 10 11`). A flat
id→words table renders four different meanings identically; an editor that knows
the type does not have to. That is a reason for a panel editor to exist rather
than a bigger table.

---

## 3. Message forms this project did not have

Ordered by what they would buy. All read out of `HE/User Guides/HakenMidi.h`
(version 10.52, 1,701 lines, shipped **with the editor**), corroborated by editor
code where the editor uses them.

### 3.1 **`contTxtToMidi` — ccTask 22 — "preset's control text to Midi"** [?]

```
ccTask value 22:  contTxtToMidi = 22 — the preset's control text to MIDI (10.36)
```

**`docs/OSMOSE_MIDI_PROTOCOL.md` and `CLAUDE.md` both state flatly that "there
is no partial dump" and that the ccTask list is `configToMidi`, `userToMidi`,
`sysToMidi`, `loadsToMidi` and nothing else. That is wrong.** This one asks for
the control text alone — the six macro labels, the tags and the author, which is
most of what the preset panel draws.

If it works on the Osmose it replaces a ~605-message, ~1.4 s dump with a short
burst for the facet the surface most often wants. **[?]** because it is dated
10.36, the Osmose's DSP firmware version is not established here, and nothing in
this repository has ever sent it. It is one message and it is read-only.
**MEASURED 2026-08-02 and it works** — 73 messages against 661, text identical
to the full dump's byte for byte. Two limits: it carries stream 1 only, so no
preset NAME, and it is not terminated by a program change, so `Dump.complete`
is False for a good reply. `scripts/probe_partial_dump.py text`.

Also newly visible in the same list and not in ours: `anlysToMidi` (50,
a request for the analysis names, a subset of userToMidi's, dated 10.43) and
`decPreset` (52) / `incPreset` (53), previous and next system preset — which
would be a preset change costing one message instead of a bank-select plus a
program change, if the Osmose's mainboard honours them. **[?]** for the same
reason everything preset-related is: Osmose presets moved to the mainboard at
firmware 2.0.

### 3.2 **`ccMacrUses` — CC 36 on ch16 — the editor really uses it** [EM]

`HE Controller Macro.maxpat` obj-47: `sprintf %s %d 36 16` → `s ctlout`, fired
when a macro is clicked (obj-60 `t b 1`). Header: a request for the list of formulas
using the given macro, answered on stream 18.

`docs/WHAT_IS_ADJUSTABLE.md` §6.2 lists this as *"never been tried"* and *"the
cheapest unexplored thing in the protocol"*. Now known: **the editor sends it
routinely, one message, in response to an ordinary UI click.** Note the beside-it
comment says *"cc (26)"* where the code says 36 — the code is what ships.

### 3.3 Streams nobody here has named [EM]

The header's `SSL_streams` has **28** streams; `haken.Stream` has 10. The
writable pokes we do not model at all:

```
21 s_Graph_Poke     (id 0..47, value 0..96)   the main amplitude graph
22 s_GraphO1_Poke   first offset graph
23 s_GraphO2_Poke   second offset graph
24 s_Kinet_Poke     kinetic bank properties
25 s_BiqSin_Poke    biquad / sine bank properties
26 s_Conv_Poke      convolution parameters
27 s_AnlysName      ASCII name of an additive analysis
```

The Osmose's own dumps demonstrably carry 11 (`s_Kinet`), 12 (`s_BiqSin`) and 14
(`s_Conv`) — 94, 140 and 176 of the 529 factory archives contain them (§5). So
these describe real state on this instrument. All six poke streams go through the
same `ccStream`+`sData` mechanism §2.1 confirms.

### 3.4 The device states its own hardware type, and the editor reads it [?]

`_Haken_Editor_.maxpat` obj-40, `p FirmNumAndSysIdent`:

```
r ctlin16 -> route 104 -> >> 2 -> ... -> zl.nth into
  "Continuum Continuum Continuum Continuum ContinuuMini Osmose Continuum
   Continuum Continuum EaganMatrixModule EaganMatrixMicro"          (obj-19)
  "94L 46L 94C 46C 29m 49o 22s 46s 70s E u"                          (obj-53)
```

`zl.nth` is 1-based, so index **6 is `Osmose` / `49o`** — which is the header's
`hw_o49 = 6`, in the top five bits of `ccCVCHigh` (CC 104) on channel 16. The
editor also reads `ccVersHi`/`ccVersLo` (102/103) as a firmware number
(`obj-11 +`, `obj-61 / 100.`), and the comment beside it says *"received each sec
when connected"*.

**So there IS a way to ask what is on the other end, and this project has never
looked.** `CLAUDE.md` records an *"unprompted CC 111 on channel 16, value 1,
about every ten seconds"* as unidentified — CC 111 is `ccEdState` in this header
(led colour bits and AES rate), which is consistent with a once-a-second-ish
state broadcast, though the ten-second interval is not.

**Measurement:** listen for `ch16 cc102/103/104` on an idle Osmose, or in an
existing capture. `(cc104 >> 2)` should read 6. It would also give the DSP
firmware version, which several `[?]` items above depend on.

**[?] rather than [EM]** because these are *device identity* CCs — the thing
most likely to differ between a Continuum and an Osmose, and the Osmose is
already known to be "heartless" about `ccEditor`(116) → `ccEditorReply`(118),
which the editor does send (`_Haken_Editor_.maxpat` obj-93).

### 3.5 The editor's Osmose branches are cosmetic [CONT boundary, measured]

`route Osmose` appears exactly twice: `_Haken_Editor_.maxpat` obj-58 (comment
*"hide for Osmose"*, suppressing the preset-library area) and
`HE Area3 TitleLines.maxpat` obj-142 (comment *"Set for Osmose"*). Both are
display decisions, consistent with Osmose presets living on the Expressive E
mainboard rather than in the EaganMatrix's preset store. **No message-generating
path in the editor branches on the device.**

---

## 4. The channel-2 relative read: the editor is silent, and that is the finding

**The editor never sends a channel-2 control change.** Searched exhaustively:
the only raw status byte it emits for controls is `176` (0xB0, channel 1) at
`_Haken_Editor_.maxpat` obj-14/obj-264 obj-21/obj-114, `msg[176, $1, $2]` fed by
`r txPed` — which is the bus every macro, every recirculator dial, every EQ and
compressor control in the editor writes through. Everything else is `s ctlout`
with a literal channel of 16.

The header 10.52 documents the *mechanism* and not the *convention*:

```
ccStat1 = ccStat+ch1   the Continuum echoes, absolute on ch1, what it received relative on ch2
ccStat2 = ccStat+ch2   receive only: a relative position, echoed absolute on ch1      8.67
```

and there is **no statement anywhere in the header about what delta means "no
change"** — grep for `relative` returns those two lines plus formula-component
names. There is no documented name for the technique.

**So: this project's measurement stands alone and is neither corroborated nor
contradicted.** Delta 64 = read, delta 0 = write was established on hardware
(`docs/M0_RESULTS.md`) and remains the only evidence there is. `core/canary.py`'s
fail-closed check is *more* justified after reading the editor, not less: the
official client does not use this path at all, so it gets no coverage from
Haken's own testing.

---

## 5. The find with the largest practical value: 529 factory presets, on disk [EM]

`ref/Haken Editor 1052/HE/Firmware/SysPresets/Osmose/` contains **529 `.mid`
files**, every one of them named by `HE/Firmware/Update File2 1052 Osmose.txt`,
which lists them in order as slots `-1` … `-529` (the negative numbering is what
marks a *system* preset). They are not songs. Each is a recording of the
configuration MIDI for one Osmose factory preset, and the editor plays one back
**verbatim** to load it: `seq` →
`s seqToCont` → (`_Haken_Editor_.maxpat` obj-22) `gate 1 0` → `midiout`, with no
translation anywhere on that path.

**Verified against this repository's own hardware capture.**
`scripts/decode_preset_archive.py --verify` decodes `fat model d.mid` and
compares it with `tests/fixtures/config-dump-fat-model-d.json` (off the tree since 2026-09-28 — the private osmose-data repository's fixtures/, and git history):

```
control text identical (158 chars)
patch identical (25 points, including every fractional constant)
```

Byte for byte, including `Direct1 -> OscFilB1 = 0.4000` and
`Multiply -> A2 = 0.2500`.

Across all 529: every one carries `s_ConText`; the patch averages **49 points**
(0 to 85); 94 carry `s_Kinet`, 140 `s_BiqSin`, 176 `s_Conv`; **none carries
`s_Name`** — the name is the filename, and the `.txt` binds it to a slot. (Two
small snags for anyone automating it: the `.txt` paths say
`SysPresets/Osmose/01Factory/…` and the files are flat, and three `CVC …` names
differ in case.)

### 5.1 The archive encoding is NOT the live encoding

This is the caveat that makes the above usable rather than dangerous:

| live wire | archive file |
|---|---|
| `sData` = `0xAF`, two bytes per message | `0xDF` (**channel pressure, ch16**), one byte per message |
| `ccRow`/`ccCol`/`ccMatVal` = ch16 cc 40/41/44 | **ch15 (`0xBE`) cc 102/103/104** |
| `ccMatDecHi` = ch16 cc43 | ch15 cc116 |
| stream 19 + `sData` pairs | ch15 **CC number == `s_Form_Poke` id**, after ch15 cc34 selects the formula |
| stream 20 + `sData` pairs | ch16 CC number == `s_Mat_Poke` id — **partly decoded only** |

**Channel 15 has no CONFIGURATION role in the header** — the overview does say
*"Channel 2-16 for MPE notes"*, so "not in the header at all", which this said,
is too strong. `HAKEN_ARCHIVE_CORPUS.md` has the defensible wording: *channel 15
does not exist in the protocol HakenMidi.h documents* — meaning the control
protocol. It is an archive-side multiplexing
that reuses the unassigned id numbers so matrix and formula data can share one
CC space. The matrix half is confirmed cell-for-cell against the real dump; the
ch16 half is ragged, because that space *also* carries the ch1 aliases the header
describes (*"cc in brackets are reserved on ch16 for preset files, but will be
translated to ch1/ch2"*) and nothing in the file distinguishes them. FIVE ids are
confirmed one at a time against the capture — `BendRange`(40)=107,
`MiddleC`(44)=72, `MonoInterv`(48)=12, `Pedal2`(53)=12, `JackShift`(54)=72; this
said "six" against a list of five, and `HAKEN_ARCHIVE_CORPUS.md` §4.1 says five
— and
the decoder prints the rest without interpreting it.

**And the `ccMatVal` table in these files is the pre-10.30 one.** W/X/Y/Z, the
fractional constant, the constants 1–9, squared and cubed all sit **22 lower**
than they do on the wire today, because the A′..V′ bank (`matA_ = 23`, marked
`10.30` in the header) had not been inserted when the archives were written. The
decoder translates and prints both numbers. Anything replaying one of these
files to a modern DSP would write **G′ where it meant constant 1**.

### 5.2 What this could be worth

Two things, both worth a follow-up nobody has costed yet:

1. **The library could be seeded from files.** The project currently learns each
   preset's dump by recalling it — 640 recalls, ~1.4 s each. 529 of those are
   sitting in `ref/` and decode in milliseconds. What they do NOT carry is the
   bank/program slot (only the `.txt`'s ordinal, which is a *system* preset
   number and not the Osmose browser's bank/program) or the name (only the
   filename), so this complements a scan rather than replacing it.
2. **It would finish decoding the archive format for free.** The Pi's database
   holds **609 real dumps**. Cross-referencing 529 archives against them by
   control text — which matches exactly, as `--verify` shows — would settle every
   ambiguous ch16 CC in one pass, with no hardware. That is arithmetic over a
   directory in `ref/` and a database this project already has.

**Do not play an archive at the instrument** on the strength of any of this. It
is a write of the entire configuration in a legacy value encoding, and §5.1's
last paragraph is why.

---

## 6. Where code and documentation disagree

Asked for explicitly, so stated explicitly. **They mostly agree**, which is
itself worth recording — `EaganMatrixUserGuide.pdf` §8.1 *Editing the Selected
Matrix Point* describes exactly the keystrokes §1.2 decodes, including
`SHIFT-S`/`SHIFT-C`, the four-digit constants, Delete to clear, Space to
disable, Escape to deselect, Right/Left Arrow to increase/decrease, and *"Drag to
a new matrix location (Alt-Drag to copy)"*. Three small divergences:

1. **`HE Controller Macro.maxpat` obj-59 says "cc (26)"; obj-47 sends cc 36.**
   The code is `ccMacrUses`. The comment is stale.
2. **The user guide says a decimal point then two digits gives ".01 .. .99"**,
   but the code multiplies by `pow(10, digits)` (obj-2) and the guide itself
   notes *"a trailing 0 will be applied to three digit constants"* — the wire
   value is always four digits split across `ccMatDecHi`/`Lo`. Presentation, not
   protocol.
3. **`ccModMatInd` (47) and `ccModMatVal` (48)** — header-dated 6.01, *"numeric
   in-place matrix edit"* — are sent by **nothing** in the editor and appear in
   no receive route. Superseded by `numIncMat`/`numDecMat` (9.70). Do not build
   on them.

---

## 7. What to do next, in order

1. ~~**Send `ch16 cc109 = 22` (`contTxtToMidi`) and collect.**~~ **DONE
   2026-08-02** — it answers in 73 messages against 661, text identical. It
   carries no preset name (stream 1 only), so the cached-dump design stands.
   §3.1.
2. ~~**Look for `ch16 cc102/103/104` in an existing capture.**~~ **DONE
   2026-08-02**, off captures already committed: **firmware 10.52, hardware 6 =
   Osmose**, every capture agreeing. `scripts/device_identity.py`, and
   the app reads it — `Dump.firmware` and friends are PROPERTIES over
   `ch16_cc`, so every snapshot ever cached can answer retrospectively. §3.4.
3. **Send `ch16 cc36 = <macro>` (`ccMacrUses`).** One message; the editor does it
   on every macro click. §3.2.
4. **Cross-reference the 529 archives against the Pi's 609 dumps.** No hardware.
   Finishes the archive decode and would let the library be seeded from files.
   §5.2.
5. **Then `probe_matrix_write.py`.** The evidence now supports running it: the
   value table, the message order and the device-agnosticism are all confirmed,
   and §1.3 gives it a cursor it can verify before writing. Its actions are in
   the order to run them — `read`, then `point` (three messages, writes
   nothing, and answers whether this instrument implements the §1.3 reply at
   all), then `nudge` (§1.4), then `test`.

**Done 2026-08-02**, and it was the prerequisite for 5: `set_cell(muted=…)`
uses `MatOp.SET_MUTE`/`CLEAR_MUTE` rather than `value | 64` — §1.5 — and the
probe uses `set_cell_mute`, so a whole run sends no `ccMatVal` at all. The
decoder was deliberately left alone: the bit exists on the wire because the
device *transmits* it that way, and the editor's own `& 63` / `>> 6` (§1.3)
says so as loudly as anything could.

**What is STILL not attested IN THE EDITOR'S SOURCE** is the one line of §1.5's
table that says so: the editor never sends a bare `ccRow`/`ccCol`/`ccMatVal`
with no `ccMatOp` between, which is exactly what `set_cell` builds. That
remains true and is worth keeping — it is a statement about what Haken's own
program does.

**BUT THE FORM ITSELF IS MEASURED, and this passage said the probe could not
close it.** Corrected 2026-08-04. It read *"the probe does not close it either,
because closing it means changing what a cell HOLDS rather than whether it
sounds"* — which is exactly what `commit` did on 2026-08-02 and `create` and
`delete` did on 2026-08-03, all with the bare form. So the editor's silence no
longer matters: the header's wording, the device's own dump format and the 529
archives said the bare form was right, and the instrument agreed.

---

## Sources

| | |
|---|---|
| `ref/Haken Editor 1052/HE/Data/components/*.maxpat` | 115 patches, JSON. Read with `scripts/read_editor_patch.py`. |
| `ref/Haken Editor 1052/HE/User Guides/HakenMidi.h` | **10.52, 1,701 lines, shipped with the editor.** Windows-1252; `iconv -f WINDOWS-1252` to read it. This is a *different copy* from the pachde-CHEM one the protocol doc cites. |
| `ref/…/HE/User Guides/EaganMatrixUserGuide.pdf` §8.1 | the documented matrix editing gestures |
| `ref/…/HE/Firmware/SysPresets/Osmose/*.mid` | **529 Osmose factory presets as archives.** Decode with `scripts/decode_preset_archive.py`. |
| `ref/…/HE/Firmware/Update File2 1052 Osmose.txt` | which archive goes in which slot, in order |
| `tests/fixtures/config-dump-fat-model-d.json` | this project's own hardware capture, used to verify the above; off the tree since 2026-09-28 (osmose-data, git history) |
