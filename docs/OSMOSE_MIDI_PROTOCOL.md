# Osmose / EaganMatrix MIDI protocol reference

**Status: substantially confirmed on hardware, and the tiers no longer mean what this line said
they did.** Tier A is documented by Expressive E and is in daily use by this app. **Tier B was
"still unproven — do not rely on it" here while §Tier B two hundred lines below read "in the
header, CONFIRMED on hardware 2026-07-27 … every one of these was probed by ear on a real
Osmose and every one works".** The status header was warning readers off a section the same
document certifies; it is the certification that is right. Tier C is the one to read carefully
now — it is an architectural argument rather than a probe, and it has already been wrong once.

What *has* been checked against the hardware is called out where it is claimed, and gathered in
[Confirmed on hardware](#confirmed-on-hardware-2026-07-27) and
[Observed on hardware, 2026-07-31](#observed-on-hardware-2026-07-31) below;
everything else is read from sources, not observed.

## Sources

| Source | What it gives |
|---|---|
| [`HakenMidi.h`](https://raw.githubusercontent.com/Paul-Dempsey/pachde-CHEM/0558c20feaaa590a302e214de2ac54c1c57e7419/boneyard/HakenMidi-10.52.h) | **The primary source.** 1,701 lines (10.52, the firmware this instrument runs; that repository's `src/em/HakenMidi.h` is 10.7x and is not what this project reads), Lippold Haken's protocol header, copyright 1999-2025, used by the Haken Editor and by third-party overlays. Not in this tree — obtained per install, INSTALL.md § The header. That is a bare copyright notice with no license grant — see [Licensing](#licensing-of-hakenmidih), below, before quoting it anywhere public. Bundled inside the MIT-licensed pachde-CHEM repo, which is a different claim from the file itself being MIT. Every symbol below was read out of it directly. |
| [Expressive E KB 259](https://expressivee.happyfox.com/kb/article/259-midi-cc-messages-recognized-by-the-eaganmatrix/) | The 20 CCs Expressive E commits to for the Osmose |
| [Expressive E KB 241](https://expressivee.happyfox.com/kb/article/241-synth-menu/) / [251](https://expressivee.happyfox.com/kb/article/251-playing-menu/) / [262](https://expressivee.happyfox.com/kb/article/262-triggering-osmose-s-sound-engine-the-eaganmatrix-from-an-external-device/) | Menu structure and external-control setup |
| [Paul-Dempsey/pachde-CHEM](https://github.com/Paul-Dempsey/pachde-CHEM) | Reference implementation. Note its `osmose_target` flag — the Osmose diverges from other EaganMatrix devices in several places. |
| **`ref/Haken Editor 1052/`** | **The other end of this protocol, in source.** 115 Max/MSP `.maxpat` files, which are JSON. Also its own copy of `HakenMidi.h` (10.52, 1,701 lines, Windows-1252) and 529 `.mid` archives of the Osmose's factory presets. Read in `docs/HAKEN_EDITOR_EVIDENCE.md`; the tools are `scripts/read_editor_patch.py` and `scripts/decode_preset_archive.py`. **The editor is Haken's, for Haken's instruments** — the EaganMatrix is the licensed part and the only part that transfers. |

### Licensing of `HakenMidi.h`

**Checked directly 2026-08-10, not assumed.** `HakenMidi.h` carries a bare copyright
notice — Lippold Haken's, 1999-2025 in the 10.52 copy this project reads — and
no license grant anywhere in the file. It comes from Haken Audio's own private firmware
repo; a Haken Audio staffer ("Anckorage") confirmed as much on the community developer
forum. **This project's own code used to claim the header itself was "MIT, via
pachde-CHEM" — that was wrong, and every instance of it has been corrected (2026-08-10;
four that survived in README, two docs and an archived spec were caught by the 2026-09-28
publication review) to say what is actually true**, which is narrower: pachde-CHEM (Paul Dempsey's VCV Rack
plugin, MIT-licensed) *bundles* a copy of the header, and its own README is careful to
credit Haken's copyright on the protocol document separately from its own MIT grant —
bundling a file is not the same as relicensing it.

**The developer community that builds against this exact file has already raised this
with Haken Audio, and it was unresolved as of the most recent visible activity**
(Poly Expression forum, "Eagan Matrix Dev" category, Oct 2024 —
[HakenMidi.h version/location](https://community.polyexpression.com/t/hakenmidi-h-version-location/2067),
[Welcome to Eagan Matrix Dev](https://community.polyexpression.com/t/welcome-to-eagan-matrix-dev/1973)):
developers asked Haken Audio to formalize a permissive (GPL-compatible) license on the
header specifically so third-party tools could be published against it; Haken Audio
deferred to Lippold Haken personally with no license issued. A *newer, stabilised*
version of the protocol header has since been shared inside that same private forum
under an explicit instruction to keep it there until Haken Audio publishes it —
i.e. the live state, not a historical one.

**What this means for THIS project, as of 2026-09-29**: reverse-engineering the protocol
itself (the wire format, byte layouts — facts about how the device behaves) sits on
different legal footing than reproducing Haken's own written expression (the header's
exact comments and wording). So the tree holds neither the header nor its wording: the
file is obtained per install (`INSTALL.md` § 1a), `scripts/gen_haken_header.py` derives a
gitignored data file from it, `osmose/wire/haken_header.py` reads that at start — refusing
with the instructions and exit status 3 without it — and `tests/test_haken_header.py`
fails if any line of the header's text reappears in a tracked file. What the tree commits
is its own reading — which identifier each enum member stands for, which value blocks are
honest vocabularies — and the header's identifiers and numbers as protocol facts. Until
2026-09-29 committed files, including this one, quoted the header's prose directly.
**Whether the present arrangement is enough for a public or open-source release is still
a question for Haken Audio or an actual IP lawyer — this document is neither.**

## Transport and addressing

All control traffic goes to **USB Port 2, "Osmose Haken"**, on **MIDI channel 1**.
Port 1 ("Osmose Play") is the keyboard's *output* and does not reach the sound engine.
The DIN input works instead if `din mode` is `2/5 dsp in` or `4/5 dsp in + thru`.

### THE TWO PORTS ARE TWO DIFFERENT THINGS

Not two views of one instrument, which is how this document read them for most of its
life. Measured 2026-08-02 on firmware 10.52 with `usb haken mode` = **2/3 note & matrix**
and `External MIDI Mode` varied, from four captures of somebody playing and from notes
injected deliberately:

| | **Haken** (ALSA `28:1`, "Port 2") | **Play** (ALSA `28:0`, "Port 1") |
|---|---|---|
| configuration protocol | the whole of it | none |
| **accepts MIDI in** | **yes — plain channel 1** | **no — silent, both modes** |
| keybed out, MPE mode | ch 2–13, velocity **127 fixed** | ch 2–16, velocity 5..127 |
| keybed out, classic | ch 2–13, velocity **127 fixed** | ch **1**, velocity 10..127 |
| `ccFracXYZ` (CC 87) | yes — 14-bit expression | **never** |
| CC 74 slide | yes, both modes | MPE only; classic sends **no CC at all** |
| when idle | `ch16 cc111` every 10.05 s | absolutely nothing |

**The Haken port carries EXPRESSION and the play port carries VELOCITY, and neither is a
superset.** `classic MIDI` on the play port is plain MIDI 1.0 — notes, channel pressure, a
little bend, channel 1 — with no control change of any kind, so the Y dimension and the
14-bit fraction do not exist there.

**The engine listens on the Haken port and nowhere else.** A plain channel-1 note-on sent
there sounds, and comes back as a complete MPE gesture on a member channel the engine
allocates. The same note on the play port does nothing and reports nothing. The setting's
own name says so: *note & matrix*.

Two consequences for anything in `scripts/`. A probe that names no port is not a
measurement about this instrument — the velocity contradiction survived for the life of
the project because Expressive E's claim and ours each described a different wire and
neither said which. And **a reply on a port nobody opened reads exactly like silence**, so
a probe listening to one port cannot tell "it did not answer" from "it answered
elsewhere"; `probe_standard_midi.py` opens both regardless of which it sends on.

The protocol splits across three channels:

| Channel | Purpose |
|---|---|
| **1** (`0xB0`) | Absolute 7-bit global controls; 14-bit macros |
| **2** (`0xB1`) | *Relative* versions of the same controls; the device echoes the resulting absolute value back on ch1. **Live on the Osmose — a delta of 64 is a no-op, which makes the echo a two-message read.** See [Reading ONE parameter](#reading-one-parameter--the-channel-2-no-op-echo-confirmed-2026-07-31) |
| **16** (`0xBF` CC, `0xAF` sData, `0xCF` PC) | Full EaganMatrix configuration |
| 2–15 | MPE / MPE+ per-note data |

**"2–15" is what the ENGINE allocates; "1–12" is what the KEYS use**, and the two were
recorded as a contradiction for a long time. Notes injected on channel 1 came back on
channels 5, 6, 7, 8, 10, 11, 14, 15 and **16** across four runs — above anything the
keybed has ever sent — so a voice really can land on the configuration channel. Only
`0xAF` there is `sData`; a note-on, a channel pressure or a CC 74 on channel 16 is a
voice, and `osmose/core/keyboard.py` excludes exactly that one status byte for this reason.

**There is no SysEx** *in the protocol*. The header annotates `SysEx = 0xF0` as the old
preset-file sysex, superseded by sData. Bulk data instead rides on **channel-16 polyphonic key pressure
(`0xAF`), repurposed as `sData`** — two 7-bit bytes per message.

**THAT IS A STATEMENT ABOUT THE PROTOCOL AND NOT A MEASUREMENT OF THE INSTRUMENT, and the two
were run together here for the whole life of this document.** Nothing in this repository had ever
*listened* for a sysex from the Osmose: `backend_usb.open` passed
`ignore_types(sysex=True, timing=True, active_sense=True)` until **2026-08-03**, so the app, the
MIDI ring and every committed capture were structurally incapable of holding one — the same shape
as the missing clock below, one layer down. A device can perfectly well emit something its
control protocol has no place for; a diagnostic, a boot banner, a crash report.

The ports ignore nothing now, and the ring records both sysex and realtime, so the question is
open to measurement instead of being closed by a header note. **A negative is still the expected
outcome** — even the firmware's own log dump travels as ordinary control changes
(`newLogDump = 0x7d` under `ccDataH`) rather than as a sysex — and *"probably none"* and
*"measured none"* are different facts.

Note Expressive E puts Osmose control on **ch1** where the header specifies ch2/ch16 for other
EaganMatrix devices. The Osmose mainboard adds a translation layer; pachde-CHEM branches on this.

**That was read here as "so channel 2 does nothing on an Osmose", and it is wrong.** The
translation layer moved where you *write*; it left the relative controls and their echo intact,
and that echo turns out to be the only per-parameter read this protocol has. Measured
2026-07-31; the section is under Tier B.

---

## Tier A — documented by Expressive E, safe to rely on

Channel 1, Port 2.

| Parameter | CC | Header symbol |
|---|---:|---|
| Macro i–vi | 12–17 | `ccI`, `ccII`, `ccIII`, `ccIV`, `ccV`, `ccVI` |
| Postgain | 18 | `ccPost` |
| Global FX (recirculator) dial 1 | 20 | `ccReci1` |
| Global FX dial 2 | 21 | `ccReci2` |
| Global FX dial 3 | 22 | `ccReci3` |
| Global FX dial 4 | 23 | `ccReci4` |
| Global FX mix | 24 | `ccReciMix` |
| Pregain | 26 | `ccPre` |
| Sustain | 64 | — |
| Sostenuto 1 | 66 | — |
| Sostenuto 2 | 69 | — |
| EQ tilt (64 = flat) | 83 | `ccEqTilt` |
| EQ frequency (0–127 = 120 Hz–15 kHz) | 84 | `ccEqFreq` |
| EQ mix (0 = dry) | 85 | `ccEqMix` |
| Compressor mix | 93 | `ccCoThMix` |

The Global FX dials are **positional** — dial 1–4 mean different things per algorithm:

| Algorithm | Dial 1 | Dial 2 | Dial 3 | Dial 4 | (+ mix) |
|---|---|---|---|---|---|
| Short / Long reverb | predelay | diffuse | LPF / HPF | damping / decay | CC 24 |
| Mod delay / Swept echo | depth | rate | feedback | time | CC 24 |
| Analog echo | noise | offset | feedback | time | CC 24 |
| LPF / HPF echo | LPF or HPF | offset | feedback | time | CC 24 |

> The reverb algorithms have six named parameters (predelay, diffuse, LPF, HPF, damping, decay)
> but only four CC-addressable dials. Which four map to CC 20–23 needs confirming in Phase 0.
> Analog echo feedback above ~70 self-oscillates.

### Preset recall

`CC 0` (bank) → Program Change, on **ch1** to Port 2.

| Bank | Contents |
|---|---|
| 0–29 | Playlists 1–30, 128 slots each |
| 30–33 | Factory, 128 each |
| 34 | Factory PC 0–16, then Expansion 01 at PC 17–96, then 31 empty |
| 35–89 | Factory banks, unused — *"60 Factory Preset Banks (5 used now)"* |
| 90–127 | **User preset banks**, 38 of them. Never addressed by this project |

The last two rows are the `Osmose Preset Cookbook` p.596's, added 2026-08-03 —
the table stopped at 34 for the life of this document, which is the range the
scanner walks rather than the range the device has.
`CLAUDE.md` records that scanning banks 90–94 fabricated 371 rows: what that
proves is that those slots answer with whatever was already loaded, **not** that
the banks are absent. See `docs/VENDOR_DOCUMENTATION.md` §1.5.

**Every bank is 128 programs**, so `ccBankL`/CC 32 — Haken's *"preset# MSB"* —
addresses nothing here, and the cookbook says outright that it is retired on
this device. The address space is measured off disk by
`scripts/address_space.py`; see *Bank select* below.

**Off-by-one trap:** the Osmose's own preset-info popup displays banks and programs as **1–128**,
following Ableton Live's convention. The wire values are **0–127**.

Playlists are the ergonomic target for a control surface, since you control their contents.

---

## Tier B — in the header, CONFIRMED on hardware 2026-07-27

**Every one of these was probed by ear on a real Osmose and every one works.** Expressive E
publish 20 CCs and omit CC 90/91/92 while documenting CC 93 from the same contiguous block —
that omission describes their documentation, not the firmware. See `probe_results.yaml`.

| Target | Result | How it was heard |
|---|---|---|
| `ReciType` (stream 20, id 62) | **works** | short reverb → analog echo → long reverb, clearly distinct |
| `CompOpt` (stream 20, id 16) | **works** | drive audibly dirtier and louder than compressor |
| CC 90 `ccThrDrv` | **works** | as tanh *drive*, which is far easier to hear than a threshold |
| CC 91 `ccAtkCut` | **works** | attack differed on short repeated notes, in compressor mode |
| CC 92 `ccRatMkp` | **works** | as tanh *makeup*, a level change |
| CC 95 / 96 `ccReci5/6` | **works** | both altered a long reverb |

`ReciType` was the decisive one: it proves the channel-16 poke **mechanism**, not just a single
parameter. `BendRange` (id 40) and `Pedal1`/`Pedal2` (ids 52/53) were confirmed later by
write-then-read against a config dump — and confirmed *again*, differently, once it turned out
that landing and lasting are two questions. The extended macros are half done: the device
demonstrably **sends** all ninety, and whether it will **take** one is still open — see the
macro section below, which is where that distinction is spelled out.

Method note, because it took several attempts to get a readable answer: comparing successive
notes at different settings by ear is close to impossible. What worked was alternating a fixed
**bypassed reference note** with each test note, and only accepting a result when the test notes
differed *from each other* — differing from the reference alone would only prove the surrounding
stage was audible. Two faults in the prober had to be fixed first: reusing one MPE member channel
made the voice allocator drop notes, and tests inheriting a long reverb from a previous test
smeared every comparison.

### Channel-1 CCs

| Parameter | CC | Header symbol | Note |
|---|---:|---|---|
| Compressor threshold / Drive amount | 90 | `ccThrDrv` | threshold, or the tanh drive |
| Compressor attack | 91 | `ccAtkCut` | attack; unused by the tanh |
| Compressor ratio / Drive makeup | 92 | `ccRatMkp` | ratio, or the tanh makeup |
| Global FX dial 5 | 95 | `ccReci5` | Not in Expressive E's list |
| Global FX dial 6 | 96 | `ccReci6` | Not in Expressive E's list |

CC 90/91/92 map exactly onto Expressive E's own description of the `comp. amt` knob: *"controls
3 compressor parameters inside the EaganMatrix at once: ... threshold ..., attack ..., and
ratio ..."*. **But** Expressive E's list includes CC 93 from this same contiguous block while
omitting 90/91/92. Selective omission within one block is a warning sign, not an oversight.
Probe before believing.

Because `ccThrDrv` and `ccCoThMix` are annotated with both a compressor and a tanh meaning,
**drive amount and drive mix share CC 90 and CC 93** with their compressor counterparts,
switched by `idCompOpt` below.

### Channel-16 configuration space

Wire format:

```
ch16 CC56 (ccStream) = <stream#>
ch16 0xAF (sData) = (id, value)     # repeat as needed
```

`sData` is polyphonic key pressure on channel 16, carrying two 7-bit bytes. Streams always
contain an **even** number of `sData` bytes. For `*_Poke` streams each pair is `(id, value)`;
for other streams the pair is two raw values (e.g. two ASCII characters).

Stream 20 is `s_Mat_Poke`, the matrix configuration:

| id | Name | Meaning |
|---:|---|---|
| 15 | `RecircDisab` | Disable Global FX |
| 16 | `CompOpt` | **0 = compressor, 1 = masterTanh (drive)** |
| 35 | `Program` | |
| 36 | `Routing` | |
| 39 | `Poly` | Polyphony |
| 40 | `BendRange` | **The pitch bend range, and it is `max(0.5, (value − 95) / 2)` SEMITONES** — measured across nine values 2026-08-02. It is what an incoming channel-1 bend is read at, so it decides how far a MIDI bend moves the sound; the member channel is reported at ±48 regardless. Values ≤ 96 all clamp to half a semitone. |
| 52 | `Pedal1` | **The Assign tab, pedal 1** |
| 53 | `Pedal2` | **The Assign tab, pedal 2** |
| 54 | `JackShift` | Shift amount when a pedal is assigned to octave shift |
| 56 | `PresSurf` | True = a preset load may **not** overwrite surface processing |
| 57 | `PresPed` | True = ...**nor the pedal assignments** (Ped1/2, JackShift, min/max) |
| 58 | `PresEnc` | True = ...**nor the encoding** (Bend, Ycc, Zcc, routing) |
| 59 | `ConfigToMidi` | True = emit config on every change |
| 62 | `ReciType` | Global FX algorithm select |

**Ids 56–58 are the half of the pedal story that is easy to miss.** A poke to `Pedal2` is
accepted, reads back, and stays put indefinitely — and is still gone after the next preset
change, because by default the preset is allowed to set its own. Anything written to 40, 52,
53 or 54 is provisional until the matching preserve flag is set. Measured 2026-07-30:

| | `Pedal1` | `Pedal2` | `BendRange` |
|---|---|---|---|
| wrote, then read back | 66 | 12 | — |
| after a recall, `PresPed`=0 `PresEnc`=0 | 64 | **13** | 107 → **96** |
| after a recall, `PresPed`=1 `PresEnc`=0 | 66 | 12 | 107 → **96** |

`scripts/probe_preserve.py` runs that 2×2 and restores what it touched.

`ReciType` values: 0 = short reverb, 1 = mod delay, 2 = swept echo, 3 = analog echo,
4 = digital echo LPF, 5 = digital echo HPF, 6 = long reverb.

If ids 40 / 52 / 53 work, the **Voice** and **Assign** tabs become reachable — which the CC map
alone would suggest they are not.

### The matrix itself — the patch points, and they are **not** in a stream

Stream 20 above is the matrix's *configuration*: how many voices, which bank types, what the
pedals do. It is not the patch. **The patch points — what the EaganMatrix is actually wired
like — travel as plain channel-16 control changes**, and that is why they went unnoticed here
for so long: nothing about them looks like configuration traffic.

| CC | Symbol | Meaning |
|---:|---|---|
| 40 | `ccRow` | Select a row, 0–16 — the **sources** |
| 41 | `ccCol` | Select a column, 0–60 — the **destinations** |
| 42 | `ccMatDecLo` | `.00xx` digits of a fractional constant; omitted when zero |
| 43 | `ccMatDecHi` | tenths and hundredths; precedes `ccMatDecLo` |
| 44 | `ccMatVal` | **commits** the cell at (row, column) |
| 45 | `ccMatOp` | select, mute, refresh, clear; also device reports (`matHilite`, `nyqOn`/`nyqOff`) |

Row and column are a **cursor**: they persist, so a run of cells down one column sends `ccCol`
once. Only `ccMatVal` commits anything.

`ccMatOp`'s values, with the header's own `rx:`/`tx:` marks — **the direction is not decoration**,
117–120 are the device's voice and sending one is asking a question in the answering party's words:

| Value | Name | Dir | Meaning |
|---:|---|---|---|
| 115 | `matSelPosAlt` | rx | `matSelPos` with Alt down — the editor's copy-drag |
| 116 | `matBegPos` | rx | the mouse went down at ccRow,ccCol. **See the warning below.** |
| 117 | `matHiliteWide` | **tx** | the cursor, drawn wide |
| 118 | `matHilite` | **tx** | the cursor, drawn normally |
| 119 | `matNoHilite` | **tx** | no cursor anywhere |
| 120 | `matAtHilite` | **tx** | the cursor's cell — its contents follow |
| 121 | `matTogMute` | rx | toggle mute on the ccRow,ccCol point |
| 122 | `matSetMute` | rx | **set** mute on the ccRow,ccCol point (10.33) |
| 123 | `matClrMute` | rx | **clear** mute on the ccRow,ccCol point (10.33) |
| 124 | `matRefresh` | rx | retransmit matrix, current formula, text |
| 125 | `matClear` | rx,tx | clear matrix; sent TO an editor at every preset load |
| 126 | `matStart` | rx,tx | matrix data follows |
| 127 | `matSelPos` | rx | the mouse came up: select this cell |

**Never send `matBegPos` (116) unless a drag is what you mean.** `matSelPos`'s own header line makes
the select a DRAG of the value whenever a valid `matBegPos` stands elsewhere — so a `matBegPos` standing from earlier
in the session silently turns the next selection into a MOVE, and the value leaves the cell it was
in. `wire/haken.py` names it in `MatOp` so it can be recognised and deliberately builds no message
for it.

`ccMatVal` values, from the header's `matXxx`:

| Value | Meaning |
|---:|---|
| 0 | `matNC` — no connection |
| 1–22 | formulas A…V |
| 23–44 | formulas A′…V′ |
| 45–48 | `W` (gated), `X` (concert pitch), `Y`, `Z` squared |
| 49 | a fractional constant 0.0001–0.9999; digits in `ccMatDecHi`/`Lo` |
| 50–58 | the constants 1…9 |
| 59, 60 | the row value squared, cubed |
| `+64` | `matDisBit` — the point is **muted**. It rides *above* the value, so a reader that does not mask it off sees formula A (1) as constant 2 (65) and never notices. **RECEIVE ONLY — see below.** |

**`+64` IS A RECEIVE ENCODING AND ONLY A RECEIVE ENCODING**, and the two directions of this one
fact are not the same message. The device transmits mute as the bit, the 529 vendor archives store
it as the bit, and `wire/dump.py` reads it as the bit — all three confirmed, and none of them is
going to change. But the Haken Editor **never writes it**: a mute goes out as `ccMatOp`
`matTogMute`/`matSetMute`/`matClrMute` against the cell `ccRow`/`ccCol` already point at
(`HE Matrix.maxpat` obj-8 for the space bar, HakenMidi.h:679–681 for all three). `wire/haken.py`'s
`set_cell` therefore commits a **bare** `ccMatVal` and states the mute as a following `ccMatOp`,
which means `decode(set_cell(..., muted=True))` reports the cell **unmuted** — the round trip does
not close on this field, on purpose. `tests/test_cell_write.py` § *The asymmetry* fails if anybody
collapses the two.

The editor's inbound path is worth quoting as an independent check on our decoder:
`HE MatrixPlotter.maxpat` obj-4 routes an arriving `ccMatVal` into `& 63` for the value and `>> 6`
for `s Mute`, with the comment *"Mute bit before CVN"*. That is the same arithmetic `decode` does,
written by the people who wrote the firmware.

Rows 0–16: Noise, OscFil1–5, BankA, BankB, BankC, AudioL, AudioR, SubL, SubR, Direct1, Direct2,
NegDirect, Multiply. Columns 0–60: master in (0–1), convolutions and recirculator sends (2–7),
master/dry mix (8–10), a separator at 11, five oscillator/filters of in/freq/bandwidth (12–26),
banks A/B/C of eight each (27–50), five shape generators of freq/trigger (51–60).

**Confirmed against a real capture**, not read off the header alone.
`tests/fixtures/config-dump-fat-model-d.json` (off the tree since 2026-09-28 — the private osmose-data repository's fixtures/, and git history) carries `ccMatVal` ×25, `ccCol` ×24 and `ccRow`
×8, and decodes to a coherent Minimoog:

```
Direct1   -> OscFilF1  = X (pitch)        Noise     -> OscFilIn4 = formula H
Direct1   -> OscFilB1  = constant 0.4000  BankA     -> OscFilIn4 = constant 1
Direct1   -> SgT1      = W (gated)        Multiply  -> A2        = constant 0.2500
OscFil4   -> SL / SR   = formula C        Multiply  -> SL / SR   = formula I
```

**A dump cannot tell you it carried these.** `streams_seen` reports streams, and patch points
are not in one — so anything applying them must guard on `dump.cells` itself. The ~20-message
announcement that precedes a preset's real config carries none, and keying off `substantive`
would blank the patch for the second or two between the two bursts.

**Formulas are named, not carried — UNLESS YOU ASK, and asking was measured 2026-07-31.**
A cell says "formula A"; what A *computes* lives in stream 19 (`s_Form_Poke`). This paragraph
said the Osmose "has never volunteered" it and called the request "untried", while
`docs/EAGANMATRIX_FORMULAS.md` — 31 KB entirely about the capture that refuted it — sat beside
it. Corrected 2026-08-04.

`ccFormSel` (CC 34) selects one and the dump then carries stream 19; `ccMatOp` 124
(`matRefresh`) asks for a resend. **The selector is a HELD CURSOR**: once set, even a plain
`configToMidi` carries the formula — 686 messages where the same preset gave 605 — and one
refresh returns exactly one formula, against ~10-11 per preset.

**What is still true is that THIS APP never asks.** Nothing under `osmose/` sends CC 34; the
only sender in the tree is `scripts/capture_raw.py`, and stream 19 appears in none of
the Pi's 596 cached snapshots. So the letter is all the PANEL has, which is a different
statement from the one this paragraph used to make.

**~~Writing is unproven on this instrument~~ — IT IS PROVEN, 2026-08-02, AND COMPLETED
2026-08-03.** `ccTask` 88/89 stepped a fractional constant from 0.2000 to 0.2100 and the
inverse put it back, and `matSetMute`/`matClrMute` muted a patch point and unmuted it, with
all 31 of the loaded preset's points identical either side and a recall discarding the edit.

**~~The one form still unsent is a `ccMatVal`~~ — THAT IS WRONG TOO, and was corrected
2026-08-04.** `commit` sent one on 2026-08-02 and `create`/`delete` on 2026-08-03: into
`'smooth operator'` at `Noise -> SL`, CREATE took the patch 38 -> 39 cells with exactly one
differing and `ccMatVal` 0 took it back to 38 with ZERO differing from the baseline. **Every
form of matrix write is measured**; the panel's editor is limited by choice, not by protocol. See *THE MATRIX IS
WRITABLE* at the foot of this document. What follows is what the Haken Editor's own source says
it sends, which is still the authority on the message forms:
`docs/HAKEN_EDITOR_EVIDENCE.md` §1 is the whole of it. The short form:

- The editor **selects** a cell — `ccRow`, `ccCol`, then `ccMatOp` **127** (`matSelPos`) — and
  then **commits with a bare `ccMatVal`**, no address at all. It gates that commit on the
  device echoing `ccMatOp` 117/118 (`matHilite`) back, so **the cursor is confirmable** before
  anything is written.
- The value table, and `ccMatDecHi` → `ccMatDecLo`-if-nonzero → `ccMatVal` 49, match
  `wire/haken.py::set_cell` exactly.
- **The editor mutes with `ccMatOp` 121/122/123, never with `+64` in a `ccMatVal`.** The bit
  exists because the device TRANSMITS it that way. `set_cell(muted=True)` now sends
  `MatOp.SET_MUTE` / `CLEAR_MUTE` — see *`+64` is a receive encoding* above.
- **Nothing in the chain branches on the device.** `HE Matrix.maxpat`, `HE MatrixPlotter.maxpat`
  and `HE Matrix Text1.maxpat` mention no `DeviceName`, no `isContinuum`, no `Osmose`. This is
  EaganMatrix, not Continuum hardware.
- There is a **one-message** nudge nobody here knew about: `ccTask` **88 `numDecMat`** / **89
  `numIncMat`**, bound to the left and right arrow keys, acting on the current selection.
- And the form `set_cell` actually builds — bare `ccRow`/`ccCol`/`ccMatVal` with no `ccMatOp` —
  is what the **preset archives** in `ref/` contain, and the editor plays those to the device
  verbatim.

#### The handshake — the only one in this protocol

Everything else here is fire-and-forget. A poke, a macro, a recall: nothing acknowledges
anything, which is why "did that land?" has always meant asking for ~605 messages back. **A
matrix SELECTION is answered.** Send `ccRow`, `ccCol`, `ccMatOp` 127 and the device replies on
channel 16 with

```
ccRow  <row>      ccCol <col>          where its cursor now is
ccMatVal <value>  (+ ccMatDecHi/Lo)    what that cell holds, mute bit and all
ccMatOp 120                            matAtHilite — "at matrix data for highlit point"
ccMatOp 117 or 118                     the highlight itself
```

Read off the editor's own inbound route, `HE MatrixPlotter.maxpat` obj-4: `route 45 34 40 41 44
43 42` feeds `s CRN`, `s CCN`, `s CVN` and `s Mute`, and 45's `route 117 118 119 120 125 126`
feeds `Hilite.Wide`/`Hilite.Norm`/`Hilite.Hide`/`Hilite.Here`. The editor's keyboard gate opens
on Wide or Norm and **closes on Hide**, so `matNoHilite` (119) is a withdrawal and not silence.

`wire/haken.py::cursor_echo` decodes that window into a `CursorEcho`, whose `confirmed_at(row,
col)` is the only question worth asking before a write: *did the device highlight the cell we
aimed at?* A highlight somewhere **else** is worse than no highlight at all — it means something
moved the cursor between the select and now, and a commit would land there. **Do not hand
`cursor_echo` a dump**: a configuration dump is hundreds of `ccRow`/`ccCol`/`ccMatVal` messages
and it will report the last patch point transmitted, looking perfectly well-formed. `Dump.cells`
reads a dump; this reads a short window.

**~~Whether the Osmose implements the reply is unsent.~~ IT DOES NOT.** Asked twice on
2026-08-02, both ports open, nothing ignored: `ccRow`/`ccCol`/`ccMatOp` 127 produced **no reply
at all** — no `matHilite`, no `matHiliteWide`, no row, no column. The obvious alternative
explanation is eliminated, because the same runs took configuration dumps carrying 25 and 31
patch points, which travel as exactly this channel-16 CC traffic: the port is carrying the
matrix and the device is simply not answering. So **`cursor_echo` and `confirmed_at` cannot be
used on this instrument** — they are correct code against a part of the protocol this firmware
does not speak back — and anything that writes a cell has to verify against a dump instead.

**The cursor is still AIMABLE, which is the half that survives.** See *THE MATRIX IS WRITABLE*
at the foot of this document: a bare `ccRow`/`ccCol` positions it with no `ccMatOp` at all, and
that is now measured from the far end rather than assumed — the cell that moved under
`numIncMat` was the cell that had been addressed, twice, with the other thirty patch points
untouched.

#### Settling it on the instrument

`scripts/probe_matrix_write.py`, in the order to run them:

| | sends | changes anything? |
|---|---|---|
| `read` | one dump request | no — prints the loaded patch by name |
| `point` | `ccRow`, `ccCol`, `matSelPos` | no — reports whether the cursor came back confirmed. **Answered: it never does** |
| `nudge` | a select, then **one** `ccTask` 88/89, then its inverse | one numeric cell, by one step, restored. **RUN, and it works** |
| `test` | a select, then `matSetMute`/`matClrMute` | one cell's mute, restored, then checked across a recall. **RUN, and all three pass** |

**Both of the last two need `--unconfirmed` on this instrument**, because the cursor reply
never comes and `confirm()` refuses on silence rather than writing blind. That refusal is the
script being right: silence is not evidence. Passing the flag is a deliberate decision to write
blind and should be said out loud in whatever the run is written up as — as it is above.

**Everything it puts against a cell is a mute op or a `ccTask` step** — no `ccMatVal` is sent at
all, so what a cell HOLDS is never touched — and nothing is written until the device has
confirmed the cursor. It parks the cursor on the editor's own impossible address (row 15, column
63, `HE MatrixPlotter.maxpat` obj-47, comment *"impossible row,col"*) at the end of any run that
selected something, because the cursor outlives the process.

**So the probe does NOT close the bare-triple gap, and no longer claims to.** Closing it means
committing a `ccMatVal` that changes what a cell holds, which is a bigger mutation than muting
one. `wire/haken.py`'s `set_cell` is still the message form — it refuses a `ccMatVal` outside
the header's 0..60, an address off the 17×61 matrix, and a value carrying its own mute bit — and
`tests/test_cell_write.py` round-trips it through `decode`, which is the nearest thing to
evidence available with no hardware.

**And the "across a recall" question here is NOT the pedal one, though it looks identical.**
A pedal assignment is configuration the EaganMatrix holds independently of the preset, which
is what makes `Pedal2` reverting a bug and what the preserve flags exist for. A patch point is
*part of the preset*, and none of `PresSurf`/`PresPed`/`PresEnc` covers the matrix — so a
recall replacing it is correct behaviour. The useful question is the other way round: **can
the instrument put itself back?** The probe's T3 mutes a cell, recalls elsewhere, recalls home
and asks whether the cell returned. A yes means every edit is undoable by the gesture the
panel already offers 609 ways. A no is the loud result, and the reason to run this before any
UI is written.

### Tasks — `ccTask`, CC 109 on ch16

| Value | Name | Effect |
|---:|---|---|
| 16 | `configToMidi` | Dump the entire current configuration |
| 32 | `userToMidi` | Dump hardware/version/system info and user preset names |
| 39 | `sysToMidi` | Dump system preset names |
| 79 | `loadsToMidi` | Auto-dump on every subsequent preset load |

**THAT LIST IS NOT EXHAUSTIVE, AND THIS DOCUMENT SAID IT WAS.** Corrected
2026-08-02 from the copy of `HakenMidi.h` that ships with the Haken Editor:

| Value | Name | Effect | tried? |
|---:|---|---|---|
| 22 | `contTxtToMidi` | the preset's control text to MIDI (10.36) | **YES — it works. 73 messages. See below** |
| 50 | `anlysToMidi` | the analysis names, a subset of userToMidi's (10.43) | **YES — answers, 162 messages, 40 blank slots** |
| 52 / 53 | `decPreset` / `incPreset` | previous / next system preset | no — they LOAD A PRESET; `probe_partial_dump.py preset` asks, under an opt-in flag |
| 88 / 89 | `numDecMat` / `numIncMat` | decrement / increment the numeric matrix point (9.70) | no — but `haken.nudge_cell` builds it |

### THERE IS A PARTIAL DUMP. Measured 2026-08-02, firmware 10.52

~~"There is no partial dump. The `ccTask` list — `configToMidi`, `userToMidi`,
`sysToMidi`, `loadsToMidi` — is the whole of it. A name, a label or a patch
point still costs the entire configuration."~~ **Struck through.** It was true
of the four values somebody had looked up and false of the enum, and
`contTxtToMidi` has now been sent to the instrument twice:

```
full configuration    661 messages   0.78 s
ccTask 22             73 messages    0.64 s     streams [1]
control text          IDENTICAL, byte for byte, compared facet by facet
two dumps either side nothing written
```

`scripts/probe_partial_dump.py text`. The comparison is the point and it
is not "a stream 1 arrived": labels, tags and author are each checked through
`core/state`'s own parsers, because **this wire already carries a reply that
looks like a control text and holds almost none of it** — the ~20-message
announcement — and that one cost this project sixty-two seconds of a panel
showing the wrong preset.

**What it does NOT carry, and both limits are measured rather than assumed:**

* **NOT the preset NAME.** The reply is stream 1 (`s_ConText`) and nothing
  else; the name is stream 0 (`s_Name`) and `Dump.preset_name` comes back
  empty. "Which preset is loaded?" still costs a whole configuration. This
  answers "what does the loaded preset call its six macros, and who wrote it".
* **NOT terminated by a channel-16 program change.** A configuration dump is
  bracketed by one and `Collector` closes on it. This reply has none, so a
  collection around it closes on QUIET alone and `Dump.complete` is False for a
  perfectly good answer.

**AND THE MESSAGE SAVING IS 9x WHERE THE TIME SAVING IS ABOUT A THIRD.** 0.39 s
and 0.64 s across two runs, against 0.59–0.99 s for a full dump. Most of the
partial's wall time is the device's fixed response latency, not transmission.
Messages are still the number that matters on the Pi — they are what the
collector and the decoder pay for, against a 16 ms frame — but *"nine times
faster"* is the wrong quotation and it is an easy one to make.

**What is now reconsiderable, and none of it has been done:** the idle poll,
the recall seed's text facets, and the scanner's cost per slot. **What is
unchanged:** the matrix, the patch points, the values and the ten stream-20
pokes all still cost a whole configuration, `ccStream`+`sData` is still
write-only, and there is still no "dump stream N". **The database of whole
dumps stands** — it exists for the matrix and the values, which this does not
reach.

### `anlysToMidi` (50) answers, and what it brackets is empty

162 messages carrying **stream 27, `s_AnlysName`** — *"Ascii name of Additive
Analysis"*, HakenMidi.h:1004, dated 10.41, and a stream number that was not in
`wire/haken.py`'s `Stream` enum at all. **40 slots, every one a single space.**

That agrees with what this document already records from the other direction —
`sysToMidi` answers and what it brackets is analysis slots, all empty — and
reaches them directly. The fact worth having is the narrower one: **the task
number is LIVE**. "Answered with an empty list" and "ignored" are different
facts about the firmware and they are indistinguishable unless somebody asks.

**A BLANK SLOT IS A SPACE, NOT AN EMPTY STRING.** Testing a name for
truthiness reports forty named analyses, which is the exact opposite of the
finding.

### Telling "ignored" from "not implemented" — you cannot, on the wire

Both are silence, and this is worth stating because it decides whether a
negative result is worth retrying after a firmware update. `contTxtToMidi`
answered, so the question did not arise here; it will for the next task
somebody tries. What is available:

* **The header's version stamp against the device's firmware.** Every `ccTask`
  line carries the release it arrived in. A task dated *after* the reported
  firmware is not implemented, full stop, and `Dump.firmware` now reads that
  off any dump for nothing. 22 is dated 10.36 against a device reporting 10.52
  — which predicted the result correctly and is the cheapest check there is.
* **`ccTask` is a REPORT channel as well as a request one.** Roughly half the
  header's values are `tx:` — the device's own message-bar chatter, including
  `downloadFail`. If an unimplemented task provokes one, that is a positive
  discriminator. **UNMEASURED.** The `contTxtToMidi` reply contained three
  channel-16 CCs and only two of them are accounted for (`ccStream` 1 and
  `s_StreamEnd`); the third was not identified, and if it is a `ccTask` echo
  then its ABSENCE is the signal to look for. That is one capture away and it
  was not taken.

Absent those, a silent no-op and an unimplemented task are the same bytes, and
the honest form of a negative result is *"this firmware does not answer it"*
rather than *"the device does not implement it"*.

**`numDecMat`/`numIncMat` carry no address and no amount.** They step whatever the device's own
matrix cursor is selecting, which makes them the smallest mutation in the whole protocol — one
message, nothing to encode wrongly, and the other of the pair is the undo. The editor binds them
to the left and right arrow keys and auto-repeats at 50 ms (`_Haken_Editor_.maxpat` obj-37), so
it expects the device to take one that often. **The cursor is the only thing that says which
cell moves**, so a select and a confirmed `matHilite` come first; `haken.nudge_cell(+1)` /
`nudge_cell(-1)` builds them and refuses any other step, because repeating the message is the
only bigger one there is.

**`contTxtToMidi` is the one that matters, and it has now been SENT** — see
*THERE IS A PARTIAL DUMP* above for the measurement. It asks for the control
text alone: the six macro labels, the tags and the author, which is most of
what the preset panel draws, in 73 messages rather than ~605. ~~"Nothing in
this repository has ever sent it."~~ `docs/HAKEN_EDITOR_EVIDENCE.md` §3.1.

What survives of the original claim: `ccStream` + `sData` really is a **write**
primitive with no read form, and there is still no "dump stream N". The
database-of-dumps design is unaffected — it exists because the *matrix* and the
*values* still cost a whole configuration.

**What there IS, found 2026-07-31, is a per-parameter read that is not a task
at all** — a no-op delta on channel 2, answered on channel 1 in one message. It
reaches 25 of the surface's 35 parameters and none of the stream-20 pokes, so
it makes a value cheap and leaves everything else exactly as dear as it was.
The next section is the whole of it.

### Reading ONE parameter — the channel-2 no-op echo. Confirmed 2026-07-31

**A delta of 64 is the no-op. A delta of 0 is a WRITE.** Read that twice before
sending anything on channel 2. Nothing in the protocol says which value means
"no change", and the two conventions in the wild disagree — binary-offset
encodings centre on 0, two's-complement and sign-magnitude on 64. This device is
the second kind, and the difference between the two candidates is the difference
between reading a parameter and moving it. Measured on EQ tilt (CC 83):

| sent | what the value did | what came back |
|---|---|---|
| `ch2 cc83 = 0` | **moved, 64 → 0**, confirmed by the dump after | — |
| `ch2 cc83 = 64` | **did not move** | `ch1 cc83 = 64`, one message |

So the read is two messages:

```
ch2 (0xB1) cc N = 64        # "move parameter N by nothing"
ch1 (0xB0) cc N = <value>   # ...and the device says where N is
```

against ~605 messages and ~1.4 s for a configuration dump. `haken.CH_RELATIVE`
is that channel; it had been defined and used nowhere since the project began.

**All 25 CC-addressable parameters answer, and every answer was right.** The
sweep took a full dump, sent one no-op per parameter, and checked each echo
against that dump: **25 of 25 echoed, 25 of 25 matched. None silent, none
wrong.**

| | CCs |
|---|---|
| Macros i–vi | 12–17 |
| Global FX dials 1–6 | 20–23, 95, 96 |
| Global FX mix | 24 |
| EQ tilt / frequency / mix | 83, 84, 85 |
| Pregain, postgain | 26, 18 |
| Compressor threshold / attack / ratio / mix | 90, 91, 92, 93 |
| Mono switch (`ccMonoSwitch`) | 9 |
| Headphone, line out | 67, 68 |

That is `osmose.yaml`'s whole `kind: cc` set, which is where the number 25 comes
from.

**CC 9 WAS RECORDED HERE AS `pressure_glide`, AND IT IS NOT.** This paragraph
used to say the ambiguity was "unresolved, and recorded rather than reconciled"
— that CC 9 is `pressure_glide` in the parameter table while *pressure glide* is
also in the Tier C list below as a mainboard feature, and that both statements
stood because both were measured. **Resolved 2026-08-02, twice over and from two
directions.** The vendor's shipped header calls CC 9 `ccMonoSwitch` — a mono
footswitch that enables the mono interval — and across 529 factory presets it is set by
133 and takes only two values in 129 of them, 127 and 1. An *amount* of glide
would be continuous; that is a switch. 126 of the 133 also carry poke 48
`idMonoInt` at a musical interval. What survives from the old paragraph is the
half that was always right: the DSP does hold and report a value on CC 9, and
that was never the same claim as CC 9 being what the `pressure glide` menu item
sets. It is not. The parameter is `mono_switch` now, beside `mono_interval`.
`docs/HAKEN_ARCHIVE_CORPUS.md` §3, `docs/VENDOR_DOCUMENTATION.md`.

**Nothing was written by the sweep**, and this is the stronger half of the
evidence. The dump taken afterwards differed from the dump taken before it in
exactly one CC — **82, `ccLoopDetect`**, a diagnostic that moves between any two
dumps and is not a parameter. An echo only proves the device answered; two dumps
either side prove it did not act.

**What it does not reach.** The ten stream-20 pokes — FX algorithm (`ReciType`),
output stage (`CompOpt`), bend range, both pedals, transpose, glide interval,
voice priority and the two preserve flags — have no channel-1 form, so they have
no channel-2 form either. Neither do the patch points, the macro labels, the
control text, the tags or the preset name. **A dump is still the only way to
learn any of those.** The read makes a *value* cheap and leaves everything else
exactly as dear as it was.

**Where this sits in the tiers: B.** It is in the header and it is confirmed on
hardware. It is not Tier A in this project's sense, because Expressive E
document neither channel 2 nor the echo — KB 259 lists twenty channel-1 CCs and
stops — and because their own position is that the surface is open-loop
(§ Gotchas). It works anyway.

#### What is proven, and what is not

Proven: the echo works for those 25 parameters, on this device, on this
firmware, on 2026-07-31, at the values they happened to be holding. That is
enough to build a cheap poll on and not enough to call it universal. Three
questions it does not answer, each with the measurement that would:

- **Mid-drag.** Every value in the sweep was at rest. Whether a read lands
  cleanly while the same parameter is being written from the surface is
  untested. Send a read into a drag and compare the echo against the value the
  surface last sent.
- **Across a preset change.** The lesson this project learned twice is that a
  write that reads back correct is not a write that *lasts*; the same suspicion
  is owed to a read. Sweep, recall, sweep again, and check the second sweep
  against the dump that answered the recall.
- **On another firmware, or another unit.** One Osmose, one day. Re-run
  `scripts/probe_relative.py` after any firmware update — it is four
  minutes and it restores what it touches.
- **How fast reads may be issued.** The sweep sent them one at a time and
  waited; reading all 25 is 50 messages, and nothing establishes a rate at which
  an echo starts being dropped. Sweep the 25 at decreasing intervals until one
  goes missing.

**v2 checks the convention rather than assuming it, once per connection.**
`osmose/core/canary.py` reads one parameter — EQ tilt by preference, the same
control this section was measured on — three times at connect and requires all
three echoes to agree with each other *and* with a dump taken before any read
went out. Both halves matter: if the delta were ever taken as +64, the first read
would saturate the value and the second and third would agree with each other
perfectly, so only the comparison against the dump catches it. It **fails
closed** — the value sweep is off until the check passes, silence counts as a
failure, and a failure that moved the value puts it back. Re-run
`probe_relative.py` after a firmware update all the same; the canary protects the
appliance, it does not answer the question.

And one the sweep did not establish that anything polling depends on: whether
the echo reports a value a **front-panel encoder** moved. It should — the echo
reports what the DSP holds, and it agreed with a dump 25 times out of 25, and a
dump *does* see front-panel edits — but three steps of "should" is not one
measurement. Turn a macro knob on the instrument, then read that macro both ways
and compare.

### Macros, and the 14-bit prefix — `ccFracIM48` (86), `ccFracM49M90` (97)

**CC 86 and CC 97 are not bank selects. They are fractional LSBs**, and selecting the bank is
a side effect of that. The prefix carries the low seven bits and is sent *immediately before*
the macro's own CC, which supplies the high seven:

```
value14 = (msb << 7) | lsb
```

The header's worked example pins the arithmetic exactly — cc86 108 then cc14 57 gives iii as
0x1CEC over 0x3F80, and `(57 << 7) | 108 == 0x1CEC`, which is what
`haken.set_macro` computes. The design reason is in the header too: the prefix is held until
the macro cc arrives, so a 14-bit value never glitches half-updated. The fraction is
**held, not applied**, so a macro never passes through an intermediate value on its way to the
one you meant.

**A missing prefix is not an error — it means zero.** The header states that a macro cc
with no cc86 before it has a low seven bits of zero. So anything that ignores the prefix entirely still
reads an ordinary 7-bit write and never notices there was more on the wire, which is exactly
how this went unremarked here for the life of the project.

Address space. The two banks reuse **the same CC numbers**, and the prefix is the only thing
that tells them apart:

| Macros | CCs | Prefix | Range |
|---|---|---|---|
| i–vi | 12–17 | CC 86, *optionally* | 0..1 (`max14` 0x3F80) |
| m7–m30 | 40–63 | CC 86, **always** | −1..1 (`zero14` 0x2000) |
| m31–m48 | 102–119 | CC 86, **always** | −1..1 |
| m49–m72 | 40–63 | CC 97, **always** | −1..1 |
| m73–m90 | 102–119 | CC 97, **always** | −1..1 |

`osmose/wire/haken.py` gets all four extended boundaries right — `40 + (n-7)`,
`102 + (n-31)`, `40 + (n-49)`, `102 + (n-73)` — which is worth stating plainly, because the
reference implementation does not (below).

**What has a 14-bit form, and what has none.** Only macros i–vi, m7–m90, and `ccJack1` (29) /
`ccJack2` (30), which the header annotates *"0..1 14' (with ccFracIM48)"*. **Nothing else on
channel 1 does.** `ccPost`, `ccPre`, the six recirculator dials, `ccReciMix`, the EQ trio and
the whole compressor block carry no 14-bit annotation and take no prefix. **The FX dials, the
EQ and the gains are 128 steps as far as the header describes them** — which is a property of
the DOCUMENT, and this said "cannot ever be made finer … a property of the protocol". The
distinction is one this same file insists on two sections down, where it argues that whether the
device ACCEPTS a 14-bit macro is a separate claim from whether the header annotates one. The
absence of an annotation is evidence and it is not proof; nothing here has tried a prefix on
`ccPost` and been refused.
(Per-note MPE+ bend, Y and Z have an LSB of their own, `ccFracXYZ` CC 87. That is note data,
not a panel control.)

**Haken does not use the standard MIDI CC n / CC n+32 LSB pair, and reaching for it is
destructive.** General MIDI puts a controller's LSB 32 above it, which for macro i (CC 12)
would be CC 44. On this protocol CC 44 is `ccM11` on channel 1 and `ccMatVal` on channel 16,
so sending it is not a finer write to macro i — it is a write to extended macro 11, or a
patch-point commit. The two mechanisms are unrelated and only the prefix scheme exists here.

#### The device transmits this. Confirmed.

Not by ear and not from the header alone: `tests/fixtures/config-dump-fat-model-d.json` (off the tree since 2026-09-28 — the private osmose-data repository's fixtures/, and git history) is a
real capture off this instrument, and walked **in order** its channel-1 stream is
unmistakable.

```
ch1 cc86 = 0   ch1 cc12 = 68     <- macro i
ch1 cc86 = 0   ch1 cc13 = 58     <- macro ii
...
ch1 cc86 = 0   ch1 cc40 = 64     <- m7
...
ch1 cc97 = 0   ch1 cc40 = 64     <- m49
```

CC 86 appears **exactly 48 times**, CC 97 **exactly 42**, every one of them immediately before
one of CC 12–17 / 40–63 / 102–119, with **no strays in either direction**. Those counts are
the bank sizes and nothing else: 48 = 6 + 24 + 18 (i–vi, m7–m30, m31–m48), 42 = 24 + 18
(m49–m72, m73–m90). So the Osmose sends the prefix always, once per macro, LSB first.

One thing those counts hide, recorded because it is unexplained rather than because it is
understood: the capture contains **exactly one macro-range CC with no prefix in front of it**
— `cc51 = 0`, arriving in the middle of the global-control block (between `ccCoThMix` and
`ccAtten`), well before the macro block starts. CC 51 on channel 1 is `m18/m60` and nothing
else, and with no prefix there is no way to say which. The header's rule covers the value
(*"low 7' are zero"*) and not the ambiguity. So: **the numeric range does not identify a
macro, the prefix does** — a decoder must treat an unprefixed CC 40–63 or 102–119 as
unaddressed rather than guessing a bank.

**Every LSB in that capture is zero**, in every one of the 90. That is the common case and it
proves nothing on its own — the structure is there and the values happen to sit on 7-bit
boundaries — but it is what makes the receive test sharp, because nothing else in a dump can
produce a nonzero fraction.

#### Whether the device RECEIVES one is unproven

Sending and receiving are separate claims and only the first is settled. The header describes
a **Continuum**; Expressive E put the Osmose's controls on channel 1 where the header
specifies channel 2, and there is a mainboard translation layer in between that pachde-CHEM
branches on. A device can perfectly well report a 14-bit value it will not accept one of.
**Nobody has proven it either way.**

`scripts/probe_macro_lsb.py` settles it, on the instrument, against a dump — never by
ear, since a 1/128th-of-a-step change is inaudible, which is precisely the reason to want it.
It writes the macro's own current MSB back with only the fraction changed, tries the
documented order and the reversed one, asks whether a fraction latches or is consumed, and
restores everything it touched. A proven "no" is worth recording as much as a yes.

**Where this sits in the tiers.** On the header's word the wire form is as well specified as
anything in Tier A — but it is **not Tier A in this project's sense**, because Expressive E
document none of it: CC 86 is not in KB 259, which lists twenty CCs and omits both prefixes.
That the device *transmits* 14-bit macros is **Tier B, confirmed** by the capture above. That
it *receives* them is unproven, and nothing should be built on it until the probe has run.

#### Do not cross-check against pachde-CHEM here

Its macro addressing is wrong in two independent places, verified in `src/em/EaganMatrix.cpp`
rather than assumed:

- **`macro_msb_cc()` returns `40 + n - 1` and `102 + n - 1`** for the extended banks. Correct
  is `40 + n - 7`, `102 + n - 31`, `40 + n - 49`, `102 + n - 73`. So m7 resolves to CC 46
  instead of 40, and m31 to 132 — not a CC number at all. Only the i–vi branch is right.
- **`handle_macro_cc()` uses `offset = frac_hi * 48`.** The array is `uint16_t macro[90]`
  indexed `idM7=6 … idM90=89`, so the upper bank's offset is `idMex = 42`. With 48 every one
  of m49–m90 lands six slots high, and **m85–m90 write past the end of the array.**

It also applies the fraction to `ccPost` (18), which the header does not annotate as 14-bit,
and to whatever CC the pedal jacks are *assigned* to — where the header gives the 14-bit form
to `ccJack1` / `ccJack2` (29/30) themselves, which CHEM marks "not received".

Relevant header constants: `idI=0, idIV=3, idV=4, idVI=5, idM7=6, idM31=30, idM48=47,
idM90=89, idMex=42`.

---

## Tier C — NOT reachable over MIDI

These are Expressive E **mainboard** features. The Haken protocol addresses the EaganMatrix DSP,
not the mainboard, so the argument is that no protocol work reaches them.

**IT IS AN ARCHITECTURAL ARGUMENT AND NOT A PROBE, and this list is the one that most deserves
saying so.** The CC 9 episode turned on an entry below — *pressure glide* — being confused with
a channel-1 parameter for the life of this project: CC 9 is Haken's own `ccMonoSwitch`, the
surface drew it as pressure glide, and 529 factory presets say the header is right. So a Tier C
entry has already been wrong about which side of the line something sits on, in the direction
that matters. Treat each as unproven-and-plausible rather than settled:

- The entire **arpeggiator** (hold, tempo, pattern, division, gate, octave range, swing, ratchet,
  rise & fall, presets, assign slots)
- **Pressure glide**
- The whole **sensitivity** menu (bending, pressure, aftertouch, curves)
- **Global settings** (din mode, usb haken mode, local control, tuning, brightness)
- **External MIDI mode** config and adjust menus
- Octave transpose buttons

The one handle a control surface has on the arpeggiator: the Osmose **cannot send its own clock**
but *can* receive one (`ext clock source`). A tap-tempo clock master is therefore the only real
arpeggiator control available.

---

## Gotchas

- **Never echo CC 117 back to the Osmose.** It is the DSP ping. The Osmose auto-disables
  `haken local control` when it sees CC 117 arrive on Port 2 — silently. Any thru or router path
  must filter it.
- **Filter channels 15 and 16 from any thru path.** Expressive E: *"Filter out all messages on
  MIDI channel 15 & 16."*
- **The surface is open-loop in the direction Expressive E mean, and no longer in the other
  one.** Their statement stands: *"There is no full bidirectional synchronization between Osmose
  and Haken Editor. It is expected that the user interface of Osmose will not update when
  changing macros via the Haken Editor."* Front-panel encoders emit no CC, and the device sends
  no Program Change when a preset is loaded on the panel — so **nothing is ever announced** and
  anything wanting to know must ask. What changed on 2026-07-31 is the price of asking: for the
  25 CC-addressable parameters it is two messages rather than six hundred, so a control surface
  can hold those closed-loop at a cadence that was never affordable before. It reaches nothing
  else.
- **The Osmose is reported "heartless."** It is said never to answer the `ccEditor` (CC 116) →
  `ccEditorReply` (CC 118) handshake that other EaganMatrix devices do; pachde-CHEM skips the
  heartbeat for it. **NOT MEASURED HERE — nothing in this repository has ever SENT a CC 116**,
  so "it never answers" is not what the evidence supports. It is also in tension with this very
  document, which lists `ch16 … cc118 — editor reply` among what a front-panel capture
  contained. The rule this file states for itself applies: *the honest form of a negative is
  "this firmware does not answer it" rather than "the device does not implement it"* — and here
  not even that has been established. What IS measured is that the Osmose answers no discovery
  message at all, including MIDI 1.0's own Identity Request across all 128 device ids, and that
  it volunteers `ccEdState` (ch16 CC 111) every ~10.05 s. Build liveness on the port, which is
  what the panel does.
- **Readback requires `usb haken mode = 2/3 note & matrix`**, which defaults to `3/3 disabled`.
- **Don't enumerate the preset browser live.** Firmware 2.0 moved presets to the mainboard, out
  of protocol reach. pachde-CHEM warns a full scan *"can take nearly an hour on Osmose."* Use a
  local name database instead.
- **CC 27 (`Attenuation`) is reported not to work on Osmose**, and nothing here has sent one.
  pachde-CHEM's `doc/core.md`: volume uses *"Attenuation on Haken devices, and Post level on an
  Osmose."* That is a third party's statement carried as a device fact; use CC 18 regardless,
  since it is what the surface already drives and is measured.
- **CC 19 (AES input level) is believed inapplicable** — the Osmose exposes no audio
  input. Stated as a fact here with no source; note that **17 of Haken's 529 shipped
  Osmose factory presets set `ccAudIn` to 1..87**, which nobody has reconciled with
  it. See `docs/WHAT_IS_ADJUSTABLE.md`.
- **Use USB, not DIN, for the Osmose.** Its MPE+ stream is far too dense for 31250 baud.
- Osmose's hardware type in the header is `hw_o49 = 6`.

---

## Confirmed on hardware, 2026-07-27

**USB port names.** Measured, and they differ by platform in a way that matters:

| | Play (port 1) | Haken (port 2) |
|---|---|---|
| macOS | `Osmose Play` | `Osmose Haken` |
| Linux | `Osmose:Osmose  20:0` | `Osmose:Osmose  20:1` |

On Linux **both ports carry the same name** and are told apart only by the trailing ALSA
`client:port`. The client number (20) moves on re-enumeration, so the sub-port index is the
only durable discriminator. See `osmose/wire/ports.py`.

**`configToMidi` works — the Osmose is not write-only.** Sending `ch16 CC109 = 16` produced a
burst of roughly 750 messages, ending in the expected channel-16 Program Change terminator:

| status | meaning | count |
|---|---|---:|
| `0xAF` | ch16 sData (stream payload) | 288 |
| `0xBF` | ch16 CC | 222 |
| `0xB0` | ch1 CC (global controls echoed back) | 219 |
| `0xB1` | ch2 CC | 16 |
| `0xCF` | ch16 Program Change (end of dump) | 1 |

A control run listening for 4 s **without** sending the request saw 1 message, then 0 — so
this is a genuine response, not background chatter. `0xB0 82` (`ccLoopDetect`) appears in the
reply.

This matters: it means the surface **could** seed itself from the device rather than assuming
its own defaults. What is *not* yet known is what those bytes say — nothing parses them. That
is real work, tracked in `DEFERRED.md`.

Caveat: it is unclear whether this worked because `usb haken mode` is set to `2/3 note & matrix`
on this particular unit, or because the DSP answers a direct request regardless of that setting.
Check the device menu before relying on it elsewhere.

## Observed on hardware, 2026-07-31

The measured finding from this session is the channel-2 read, under Tier B above.
Two things were seen alongside it that belong somewhere findable.

### THE INSTRUMENT SENDS NO REAL-TIME MESSAGE OF ANY KIND. Measured 2026-08-02

Both ports, rtmidi ignoring **nothing** — no `sysex`, no `timing`, no
`active_sense` — with the panel down and nobody touching the instrument. 90
seconds across three runs:

```
haken 28:1   ch16 cc111   x3 in 35s, gap 10.05s          the heartbeat
play  28:0   nothing whatsoever
```

No clock (`0xF8`), no start/stop (`0xFA`/`0xFC`), no active sensing (`0xFE`),
no MTC. **So the Osmose cannot be followed as a clock master** — a different
question from the arp's `ext clock source`, which is about the instrument
following *us*, and the half nothing had ever measured. And **the play port
volunteers nothing at all** when nobody is playing.

**THIS COULD NOT HAVE BEEN SEEN BEFORE, BY CONSTRUCTION.** Every capture and
every probe in this repository sets `ignore_types(timing=True,
active_sense=True)` — `capture_corpus.py`, `probe_identity.py`,
`probe_relative.py`, `scan_presets.py`, the app's own transport, all of them.
So no committed file can contain a clock or an active sense, and the absence of
one in the corpus was never evidence about the instrument. `sniff_inbound.py`
is the exception and had never been pointed at this question;
`probe_standard_midi.py listen` is the one that asks it deliberately.

**AND THE SYSEX HALF OF THAT RUN WAS NEVER STATED, THOUGH IT WAS MEASURED.**
The heading and every line under it name clock, start/stop, active sensing and
MTC. `probe_standard_midi.py`'s `Both.__init__` has passed
`ignore_types(sysex=False, …)` since the file was written, so those 90 seconds
were listening for a sysex too and the table above would have carried a `0xf0`
row had one arrived — but the probe's VERDICT tested `>= 0xF8`, so nothing was
concluded and nothing was written down. **A probe's method and its verdict are
two different scopes and a negative is only as wide as the narrower of them.**
Fixed 2026-08-03: the verdict is per class — sysex, system common, real-time —
and each states the bounded form, *none arrived unprompted in N seconds*,
never *the device sends none*.

**THE STANDING VERSION IS NOW THE RING RATHER THAN THE PROBE.** As of
2026-08-03 the app's own ports ignore nothing, so every session records both
classes for as long as the ring holds — ~14 h idle — and a message that
arrives once an hour, or only while the instrument is dying, no longer needs
somebody to have pointed a ninety-second probe at the right minute. The cost is
stated: a clocked session would spend the 16 MB in about 4.8 hours on the clock
alone. **NOT YET RE-MEASURED on hardware.**

### ...and the corpus had the sysex answer on disk. 45,029 messages, none

Measured 2026-08-03 with no instrument. **Every capture script in this
repository opens its port `ignore_types(sysex=False, timing=True,
active_sense=True)`** — `capture_corpus.py`, `capture_raw.py`,
`scan_presets.py`, `probe_identity.py` (since archived; `probe_sysex_identity.py`
is its successor), `probe_favourite.py`,
`probe_partial_dump.py`. `capture_corpus.py`'s own comment states the intent:
*"One step MORE inclusive than the app's transport, which also ignores sysex.
There is no SysEx in this protocol — the header says so — so if one ever
arrives it is news."*

So the two halves of that one call give opposite answers, and the section
above had been reading the corpus as silent about both:

| | |
|---|---|
| `timing=True`, `active_sense=True` | ignored → their absence is the RECORDER |
| `sysex=False` | **not** ignored → their absence is the INSTRUMENT |

Across `fixtures/corpus/` and `fixtures/keyboard/` — a recall's double burst, a
front-panel change, a poll/recall collision, a scan segment and four
performances on both ports in both global modes — **45,029 inbound messages and
not one `0xF0`.** (1,629 more in the two flat config dumps, same answer.)
`tests/test_system_messages.py` asserts it, with a denominator floor, because
*"X is not in the output"* dies quietly when nobody reads X.

**What it does NOT cover, which is the whole of what is left:** nobody has
crashed the instrument with a listening port open, no capture covers a boot or
a power-on, and no capture was taken while the DSP was in trouble. The honest
form is *"no sysex in 45,029 messages of recorded traffic across eight
captures"*.

*A caution about the first run of this, which is why the numbers above are from
three:* one sniff reported 94 `cc111` in 25 s — 3.8/s against a documented ten
seconds — and it did not reproduce. Two later runs give 10.05 s, matching what
this document already said. The reading was real and its cause is unknown;
**it is recorded here as unreproduced rather than dropped**, because a
heartbeat that occasionally bursts is a different instrument from one that does
not, and the next person to see it should know it has been seen once.

**An unprompted `CC 111` on channel 16, value 1, about every ten seconds.**
Volunteered — nothing asked for it, and it arrives with the instrument otherwise
idle. It is **not** CC 117: the DSP ping is 117, this is 111, and **CC 111 is not
named in `haken.py` at all**. That is the entire extent of what is known, and it
is recorded as an observation rather than as an identification on purpose — the
checklist below has an open item asking whether the *ping* arrives unprompted and
at what interval, and answering it with this would be a guess dressed as a
measurement. What would settle it: find 111 in `HakenMidi.h`. Note also that a
configuration dump carries a `ch1 cc 111` — 64 in the committed capture — which
may or may not be the same number meaning the same thing.

**The shape of a dump on this unit: 605 messages**, decoding to 72 matrix
entries, 25 patch points and 86 channel-1 CCs — and 604 for another dump the same
session, so the count is *about* six hundred rather than exactly anything. Those
three decoded counts are exactly what `tests/fixtures/config-dump-fat-model-d.json` (off the tree since 2026-09-28 — the private osmose-data repository's fixtures/, and git history)
yields, so the capture this project reasons from is representative. The raw
message counts differ — the fixture is 943 — and nothing here explains that; the
decoded counts are what the surface acts on. Where this document says "~620
messages", ~605 is what was measured today. The useful discrimination is coarser
than any of these: **a configuration dump is ~600 messages, an announcement is
about twenty, and anything in between is a truncation.**

## Phase 0 checklist

Still to confirm on hardware:

- [x] Do CC 90 / 91 / 92 change the sound? — **yes**, all three
- [x] Do stream-20 pokes work — `CompOpt` (16), `ReciType` (62), `BendRange` (40), `Pedal1/2` (52/53)?
      **Yes, and that was not the whole question.** They also need `PresPed` (57) / `PresEnc` (58),
      or the next preset load undoes them. See the table above.
- [ ] Does `ConfigToMidi` (id 59) survive a power cycle, or reset?
- [ ] Does CC 117 arrive unprompted, and at what interval? **Still open**, and one
      near miss: what *was* seen unprompted on 2026-07-31 is **CC 111 on channel 16,
      value 1, roughly every ten seconds**. Different CC, unidentified, and not an
      answer to this. See § Observed on hardware, 2026-07-31.
- [ ] Which four reverb parameters do CC 20–23 actually address?
- [ ] Do CC 95 / 96 (recirc dials 5–6) do anything?
- [x] **Does the Osmose SEND 14-bit macros?** — **yes**, always, LSB first: 48 × CC 86 and
      42 × CC 97 per dump, each immediately before a macro CC, no strays. Read off the
      committed capture, not the header. See the macro section above.
- [ ] **Does it RECEIVE one?** Separate claim, unproven, and nothing should be built on the
      first answer until this one exists. The header describes a Continuum and there is an
      Expressive E translation layer in between. Run
      `scripts/probe_macro_lsb.py test` — it writes the macro's own MSB back with
      only the fraction changed, tries both orderings, and restores what it touched. Every
      LSB in the reference capture is zero, so a nonzero one coming back can only be ours.
      Needs `usb haken mode = 2/3 note & matrix` and the surface app stopped.
- [x] **Does a channel-2 relative delta of 0 or 64 echo an absolute value back
      on ch1 without moving it?** — **64 does. 0 does not: it WRITES.** Measured
      2026-07-31 on CC 83, then swept across all 25 CC-addressable parameters —
      25 echoed, 25 matched the dump taken immediately before, and the dump taken
      afterwards showed nothing had moved. One parameter is now a two-message
      read where it was ~605. It reaches no stream-20 poke and no patch point.
      See § Reading ONE parameter, which also says what is *not* proven.

---

## A front-panel preset change, captured on the wire — 2026-08-01

**A preset changed at the instrument's own front panel DOES announce, and it
sends the whole configuration.** Captured by the owner with a MIDI monitor on a
Mac, Port 2, with the surface app not running. This settles a question three
scripted attempts failed to answer — those failed because the change never
landed inside the listening window, not because the device is silent.

### The shape

```
  ch16 cc111                          the heartbeat, idling
  ch16 cc109 / cc114 / cc118          task, DSP load, editor reply
  ch16 cc56 = 0                       ccStream: stream 0, the NAME
  ch16 polytouch ...                  sData — the payload
  ch16 cc56 = 127                     STREAM_END
  ch16 cc0 = 0, cc32 = 0, PC 0        the device stating its own address
  ch1..ch12 cc120 = 0                 all-notes-off, every voice channel
  ch2  RPN / NRPN                     see below
  ch1  cc86 = 0, cc12 = value         the macro fraction prefix, in the wild
  ch1  cc97 = 0, cc40 = value         ...and the upper bank's
  ch16 cc40/41/44                     ccRow / ccCol / ccMatVal — patch points
  ch16 cc0 = 126, cc32 = 0, PC 1      BANK 126 — the edit buffer
```

**Bracketed by channel-16 program changes**, which is what the collector already
closes a burst on. The final one carries **bank 126 (0x7E)**, the edit buffer —
`conversation.py` already records that the only `ccBankH` in a dump is 126, and
here it is.

### Four things this shows that were not previously recorded

**CC 111 on channel 16 is a periodic heartbeat.** Seen idling before the change
and again ten seconds after it. It is *not* CC 117, the DSP ping, and it is not
in `haken.py`'s constants. Still unidentified; now at least observed twice.

**CC 114 carries changing values** ($32, $52, $72 within one burst). `TODO.md`
records CC 114 as a DSP load meter, "free per the header, unclaimed" — this is
the first sight of it moving, though nothing here proves what it measures.

**The macro fraction prefix appears in ordinary use.** `cc86 = 0` immediately
before each of `cc12`..`cc17`, and `cc97 = 0` before the upper bank's — exactly
the pairing this project decoded from a capture and later confirmed by writing.
It is not a special case of a dump request; it is simply how a macro is stated.

**Channel 2 carries RPN and NRPN**, which `TODO.md` lists as "unexplained":

```
  ch2 RPN 0,0   data 0x60 = 96      pitch-bend range — 96 TOTAL, i.e. ±48
  ch2 RPN null                       0x7F,0x7F — the correct discipline
  ch2 NRPN 0,100 data 0x3C = 60
  ch2 NRPN 0,101 data 0x1E = 30
  ch2 NRPN 0,102 data 0x7D = 125
  ch2 NRPN null
```

The RPN is standard and self-explanatory. The three NRPNs are not, and their
meaning is still unknown — but the device nulls its parameter number after each
group, which is the well-behaved convention and means a listener can trust the
framing.

**THE 96 IS A TOTAL SPAN, NOT A ± VALUE, and this file used to be ambiguous
about it.** Read strictly, RPN 0,0's MSB is the number of semitones of bend in
EACH direction, so 96 would be ±96 — eight octaves either way, which no
instrument means. `osmose/core/keyboard.py` reads it as 96 total and therefore
`BEND_RANGE_SEMITONES = 48.0`, and Expressive E's own MPE page corroborates
that: it names "±48 semitones maximum pitch bend range used as the default in
most MPE scenarios". The code was right; this line said "96 semitones" and
left the reader to guess which.

## What Expressive E themselves say about MPE

<https://www.expressivee.com/what-is-mpe-30>. Mostly general MPE marketing, but
three things in it bear on this document, and one CLOSES an open question.

**CC 74 IS CONFIRMED as the Y dimension.** `osmose/core/keyboard.py` reads it
with the comment "the MPE convention for the Y dimension and not something this
protocol's published CC list contains" — an inference, held narrowly (it is only
treated as expression on a channel that already has a note down). The vendor
page states it outright: the keybed's second vertical dimension is
"Timbre/Slide (CC#74)". **Inference → fact.**

**MPE+ IS HAKEN'S EXTENSION, and the Osmose's engine uses it.** "MPE+ is what
Haken Audio calls their optimized extension to the MPE standard." That is the
explanation for `ccFracXYZ` (CC 87): the MPE+ low 7 bits refining the NEXT bend,
Y or Z on that channel. It is not an Osmose invention and it is not undocumented
— it is Haken's, which is consistent with the EaganMatrix being Haken's engine
under licence. **Note what this does NOT settle**: the Continuum is a different
instrument, so a Haken document about MPE+ describes the shared engine, not the
Osmose's keybed.

**"EXTERNAL MIDI MODE" IS A SETTING WITH FOUR VALUES** — MPE, classic MIDI, Poly
Aftertouch, Multichannel — and it changes what appears on the wire. This is the
same class of hazard as `usb haken mode`: a global menu setting that silently
invalidates a capture.

**TWO CORRECTIONS.** `usb haken mode` does NOT decide which port the keyboard
arrives on — the keys reach BOTH ports, and `External MIDI Mode` changes only
the play port's channel layout; the Haken port is ch 2–13 either way. And the
settings ARE recorded now, read off the instrument by the owner on firmware
10.52: **`External MIDI Mode` = MPE, `usb haken mode` = 2/3 note & matrix.**
The second was not read from a menu and did not need to be — `3/3 disabled`
makes the device answer nothing, and that session took eleven dumps of 651
messages each. **A setting with no read path can still be observable in what
the instrument DOES.**

Every capture predating 2026-08-02 was still taken in whatever mode the
instrument happened to be in — probably these, since nobody knowingly changed
them, but that is an inference and not a record.

**What the page does NOT answer**, and it is the thing we most wanted: it says
member channels are "typically channel #2 to #16" — hedged, generic, and not a
statement about the Osmose.

**THE CONTRADICTION IS SETTLED, and this said it stood.** The protocol table
here says 2–15 and every recall capture releases 1–12 because THEY ARE ABOUT
DIFFERENT PORTS — measured 2026-08-02, four captures of somebody playing. The
table describes what the ENGINE can allocate and the recall captures describe
what the KEYS send. An MPE Configuration Message would not have settled it
either: this firmware **does not answer RPN 6**, tested the same day, and the
bound on that negative matters here more than anywhere else because this
argument leans on it — see *RPN 6* below. The measurement is of ALLOCATION, and
the sentence above is about allocation too, so the two are denominated in the
same thing and the negative carries.

## The universal device inquiry — ASKED, AND UNANSWERED

`probe_identity.py`, run 2026-08-02 against the real instrument — archived
2026-08-06 (`git log --follow` has it), superseded by the smaller
`probe_sysex_identity.py`, which CLAUDE.md keeps as the tool of record.

MIDI 1.0's own device discovery — `F0 7E <device> 06 01 F7` — had never been
sent to this instrument; a grep for it across the repository returned nothing.
It is worth distinguishing from the handshake this project already knew failed:
that one is HAKEN'S, vendor SysEx aimed at a Continuum, and **the Continuum is a
different instrument**. "It does not answer a Continuum's handshake" was never
evidence about the Osmose.

The universal one is not vendor-specific, and the result is:

```
Osmose:Osmose 28:1  (Haken port)  device id 0x7F   — no reply
Osmose:Osmose 28:0  (play port)   device id 0x7F   — no reply
Osmose:Osmose 28:1  (Haken port)  device ids 0..127 — no reply
```

**The Osmose answers neither.** It will not be ASKED what it is.

**AND THAT DOES NOT MEAN THE VERSION IS UNREADABLE — it volunteers it, in every
dump, and has always done so.** This section said the opposite for about ten
minutes, which is worth leaving on the record because the inference is such an
easy one: *no reply to a discovery request* ⇒ *no way to identify the device*.
That is false whenever a device speaks unprompted, and this one does:

```
ch16 cc102  ccVersHi    firmware version, top 7 bits
ch16 cc103  ccVersLo    firmware version, low 7 bits    version = hi<<7 | lo
ch16 cc104  ccCVCHigh   top 5 bits = hardware type
```

Measured from captures ALREADY COMMITTED to this repository, with no instrument
attached — `scripts/device_identity.py`, every capture agreeing:

```
cc102=8  cc103=28  ->  8<<7 | 28  =  1052   =  firmware 10.52
cc104=24           ->  24>>2      =  6      =  hardw 6, hw_o49 = Osmose
```

So the answer was sitting in four committed capture files the whole time, and
what was missing was not a message but the knowledge of which CCs to read —
which came from `HakenMidi.h`, shipped inside the Haken Editor.

Two consequences. The header this project reasons from is 10.52 and the device
reports 10.52, so the id vocabulary is **matched, not assumed** — it had been
CHOSEN. And the "re-run after a firmware update" flags now have a trigger that
costs nothing: read cc102/103 out of any dump.

### ...AND THE APP READS IT NOW, as of 2026-08-02

Three CCs that nothing had ever looked at, in a project that decodes six hundred
messages of every dump. They travel through `Dump` as **properties, not fields**
— they are already in `ch16_cc`, which is already carried through a snapshot, so
every dump this project has ever cached can answer the question retrospectively
with no re-decode and no migration. That is the opposite of the patch points and
the macro fractions, both of which were understood too late to grow into the
~592 snapshots taken before them.

```
dump.firmware        1052            dump.hardware       6
dump.firmware_text   "10.52"         dump.hardware_name  "Osmose"
dump.identity        "firmware 10.52, Osmose"       ""  when the dump did not say
```

`identity` is one phrase because three callers say it — the startup banner, the
`device:` line, and the canary's verdict — and each building the wording itself
is three ways to disagree.

**Where it shows up.** `Engine.describe()`, which is the banner's `midi:` line,
carries it beside the port name; `Engine._note_identity` logs it once per
connection when it lands, and logs a **WARNING** if it ever changes under a live
connection, which is precisely the trigger every "re-run after a firmware
update" flag in this document has been missing. And `canary.py`'s verdict now
names the firmware it proved the channel-2 read convention against — taken off
the same dump as the baseline, so the value under test and the instrument the
answer is about are provably one statement. **The canary still fails closed on
what the device DOES and never on what it says it is**: an unrecognised firmware
is a measurement, not a refusal to read, and a dump that states no version can
still prove the convention.

**A dump the device VOLUNTEERS may carry none of it, and that is worth knowing
before it is diagnosed as a bug.** The identity CCs arrive BEFORE the first
`ccStream` — message 104 against message 132 in the committed capture, and the
same ordering in three of the five committed captures — and an unsolicited
collection opens ON that `ccStream`, because opening there is what captures the
whole dump rather than the part after we noticed. So a front-panel preset change
is collected from the `ccStream` onward and the identity is simply not in it,
with a perfect decode and nothing anywhere saying so. The collector is
deliberately not changed for this: `resync()` at connect and the ten-second idle
poll are both solicited, and a solicited capture is opened synchronously before
the request leaves, so a session learns the identity within about a second and a
half of finding the instrument and then holds it until the cable is pulled.
`tests/test_reads.py` pins both halves.

### The DSP load — ch16 cc114, `cc_txUsg_rxDis`. Read out of the corpus, 2026-08-03

**One CC number, three meanings, and the channel and direction are the whole
identification.** `HakenMidi.h`:901-908:

```
cc_txUsg_rxDis = 114    transmitted: the processing usage, thirty-two times the DSP
                        number plus the load in 4% units (0-25); received: the
                        utility sensor-display mode                     9.08
```

Transmitted BY the DSP on channel 16 it is processing usage; **received by it,
the same number switches the instrument into a utility sensor-display mode**
(`drawAttacks`..`drawDualHist14`) — so the reading is read-only by
construction and `router.py` refuses CC 114 outbound on every channel, the
CC 117 precedent. And on **channel 1** the number is the extended macro
`m43`/`m85`, present twice in every configuration dump at 64.

**The instrument sends it, and no hardware was needed to prove it** — it was
in the committed corpus the whole time, unread because `Dump.ch16_cc` is keyed
by CC number and only the last of the three messages survived there. The trio
— one message per DSP — rides in the preamble that answers a **recall we
sent**, before the announcement's first `ccStream`:

```
ch16 cc118=24, cc111=1, cc114 ×3, cc111=6, cc109=5     then the announcement
cc114 = 53  ->  dsp1, 21 units  =  84%
cc114 = 82  ->  dsp2, 18 units  =  72%
cc114 = 115 ->  dsp3, 19 units  =  76%
```

So the Osmose has **three DSPs**, running at roughly two-thirds to
five-sixths load on the presets in the corpus, drifting a unit or two between
recalls — a live measurement, not a configuration.

**What does NOT carry it, measured across the whole corpus:** the
665-message front-panel change (which does include the identity CCs), and the
idle-poll answer (burst 0 of `poll-recall-collision` has none). The trigger
is OUR recall — so "no data" is a real state: a session worked entirely from
the instrument's own panel never produces a reading. (Until 2026-08-06 this
fed a 2px hairline under the header's OSMOSE wordmark, drawing NOTHING for
that state rather than an invented zero; the owner asked for the bar removed
that day — display only, see `RELEASES.md`'s 2026-08-06 "global
navigation, redesigned" section — and the decode below is unchanged.)

`Dump.dsp_usage` (dsp# → 4% units) keeps all three; `Dump.processing_load`
is the busiest DSP as a fraction, `None` when the burst did not say. It is a
**field, not a property** — a property over `ch16_cc` could only answer for
the last DSP — which also means no cached snapshot can answer
retrospectively, and none should: a load is a measurement of a moment, so
`snapshot_from_dump` deliberately drops it. `tests/test_dsp_usage.py` drives
all of it off the corpus.

**And in the live app the trio is read OFF THE WIRE, not out of a dump,
because no collection can hold it.** A recall opens no capture and a
volunteered collection opens ON the announcement's first `ccStream` — two
messages after the trio has passed — so the answer's dump decodes with no
usage in it: the identity-CC mechanism, except that no solicited capture
rescues this one, since the captures we solicit (idle poll, resync) carry no
trio at all. `Engine._on_message` reads the three CCs as they pass, the tick
publishes once when the reading moved, and the mutation test that pins it is
`test_the_trio_is_read_off_the_WIRE_because_no_collection_can_hold_it` —
watched failing with the wire read removed.

**What is still not readable before a dump.** Port-name matching remains the
only way to know the instrument is there — see below — and one firmware
disagreeing with another has to be noticed by a human reading the log, because
nothing here decides anything on the version's value.

What the silence above still costs: there is no way to identify the instrument
BEFORE it sends a dump, so `deviceSeen` remains PORT PRESENCE and port-name
matching (`osmose/wire/ports.py`) remains how we know it is there.

Port-name matching (`osmose/wire/ports.py`) remains the only way to know the
instrument is there, and `deviceSeen` remains PORT PRESENCE rather than a reply.

**And `all-notes-off` goes out on channels 1–12** as the preset changes (one run
of the six reaches 13 — see below) — every
MPE voice channel, not channel 16. Worth knowing for any future thru or router
mode: those are real messages that would be forwarded.

### What it does not settle

The capture is a monitor's text log, so note numbers for the `sData` polytouch
messages are rendered as note *names* and cannot be reconstructed byte-exactly.
It is evidence about structure, not a replayable fixture. The corpus still wants
a real `front-panel-change.json`, and now that the behaviour is confirmed, the
capture script will get one — its three failures were a window problem, since
fixed (`wait_quiet(least=...)`).

---

## The keyboard's own stream — read out of a committed capture, 2026-08-02

The MPE stream has been arriving since the first line of this project was
written, and until now nothing decoded a byte of it: `is_performance` counts the
messages so the panel does not screensaver over the sound under somebody's
hands, and that one bit was the whole of it. `osmose/core/keyboard.py` now turns
it into state, and the evidence for how was **already in the tree**.

**`tests/fixtures/config-dump-fat-model-d.json` was captured with a key held
down.** (The capture is off the tree since 2026-09-28 — osmose-data, git history;
the finger is `tests/fixtures/gesture-key-release-haken.json` now, carried by
`config-dump-alpha.json`.) 340 of its 943 messages are channel-2 MPE — nobody noticed, because they
sit between the channel-1 and channel-16 traffic the file was captured for. In
wire order they are one complete gesture:

```
  cc87 = 50   cc74 = 59            ccFracXYZ, then Y
  cc87 = 25   cc74 = 57
  bend  lsb 42  msb 59             pitch, drifting down
   ...  334 more ...
  bend  lsb 16  msb 56
  note_off ch2 note 60             the key is released
  chanpress ch2 0                  ...and the pressure falls to nothing
```

Middle C on **member channel 2**, Y sliding 59 → 30, channel pressure decaying
18 → 0. It is a capture of a note ENDING: it opened with the key already down.

### Four things it settles

**`ccFracXYZ` (CC 87) is a PREFIX.** It precedes the value it refines, 340 times
over — `cc87` then `cc74`, `cc87` then channel pressure — exactly like the macro
fraction CCs (86, 97). Read as a suffix it would be wrong by one message and
look perfect in every screenshot. Full scale for a value it refines is
`127 << 7 = 16256`, not 16383, which is the same convention `core/state.py`
already states for the macros: the fraction *refines* a 7-bit value rather than
extending its range, so a stream with no fractions in it reads exactly
`value / 127` and a full press still reaches 1.0.

**Member channel 2 is in use, and it collides with `CH_RELATIVE`.** Channel 2 is
where this app sends its relative no-op reads. There is no functional conflict —
the device answers a read on channel **1** — but an inbound channel-2 CC is not a
control value, and CC 74 on it is Y.

**Poly key pressure has to be separated by CHANNEL.** `sData` is `0xAF`, poly key
pressure on channel 16, and a dump is ~600 of them; on any other channel the same
status is per-note aftertouch. A decoder that missed this reports six hundred
phantom notes on every idle poll, and the visible symptom is a panel that never
dims.

**A dump and the keyboard interleave on the same port**, so `Collector` puts the
keyboard's messages into the dump's captured bytes. Harmless for the decode —
`wire/dump.py` ignores them — but it means a `Dump.raw` is not purely a
configuration, and 340 of this fixture's messages are somebody's hand.

### What it does NOT settle, and this is most of it

**THIS SAID "THERE IS NO NOTE-ON ANYWHERE IN THIS REPOSITORY — not one `0x90`
in 8,826 committed messages" AND IT IS NOW FALSE.** There are **437**, across
`tests/fixtures/keyboard/*.json`: four captures of somebody playing, two ports
by two global modes, taken 2026-08-02. Three of the four questions it listed
are answered:

- **member channels** — ch 2–13 on the Haken port in BOTH modes; ch 2–16 on the
  play port in MPE and ch 1 in classic. That settles the contradiction below
  rather than reconciling it: the protocol table's 2–15 and the recall
  captures' 1–12 were each describing a different port. (The engine has since
  been seen allocating onto **channel 16**, which is the top of that range and
  the configuration channel — `core/keyboard.py` excludes exactly one status
  byte there, poly key pressure, so a voice on it is still read as a voice.)
- **velocity** — fixed at 127 for all 303 Haken-port note-ons, and real on the
  play port (40 distinct values in MPE, 47 in classic). **The PORT decides
  velocity; the MODE decides only the play port's layout.** The old caution was
  right in spirit — *one value for every note is a plausible finding rather
  than a bad take* — and it was, for one of the two ports.
- **the release** carries velocity on the same port the strike does: 0 in all
  305 Haken-port note-offs, spread over 30 and 42 values on the play port. That
  kills the tempting reading that the fixed 127 is about how the keybed senses
  a STRIKE.

**Still genuinely open**, and worth keeping: whether `ccFracXYZ` prefixes a
NOTE-ON's expression the way it prefixes everything else. The play port sends no
CC 87 at all, and the Haken port's fraction has only ever been seen against a
note already sounding.
- what the **bend range** actually is per channel. `BEND_RANGE_SEMITONES = 48` is
  taken from the front-panel capture's `ch2 RPN 0,0 data 96` and is a constant
  rather than a decode; the normalised `Voice.bend` is what nothing depends on.

`scripts/capture_corpus.py keyboard` records exactly this, transmits
nothing, and refuses a capture that is missing any of the dimensions above
rather than filing it as though it answered for them.

### And one correction

**All-sound-off follows OUR RECALL, not a preset load.** The section above reports
`ch1..ch12 cc120 = 0` as something a preset change does, read off a monitor's
text log. The committed captures disagree with the generalisation: all three
recall-driven scenarios carry it on channels 1–12 — **except one run of 1–13**,
message 773 of `scan-segment-b30p07-p10.json` (off the tree since 2026-09-28 — the private osmose-data repository's fixtures/, and git history), raw `[188, 120, 0]` = channel 13
(four apiece across the scan
segment), and `front-panel-change.json` — 665 messages of a preset changing on
the instrument's own panel — carries **none at all**. Whatever emits it is tied
to the bank-select/program-change we send. So all-sound-off is honoured wherever
it arrives and nothing rests on its arriving; a recall the surface sends releases
the picture itself.

---

# Standard MIDI against the sound engine — measured 2026-08-02

Firmware 10.52, `usb haken mode` = `2/3 note & matrix`, panel down, everything
sent on the **Haken** port with both ports open for listening.
`scripts/probe_standard_midi.py`.

**`External MIDI Mode` was NOT observed this session and is not claimed.** The
only read path for it is the play port's channel layout, and that port
transmits nothing at all unless somebody is playing the keybed — 22 s of
listening returned two `ch16 cc111` heartbeats on the Haken port and *nothing*
on the play port. Every result below is on the Haken port, which
`External MIDI Mode` has already been measured not to reach (ch 2–13 either
way), so none of them depends on it. Anything that ever does must state the
mode it was taken in, and can only do so by having somebody play a key.

| | | |
|---|---|---|
| bank select CC 0 + Program Change, ch1 | **works** | landed on the slot the library predicted, and announced it |
| CC 32 `ccBankL` beside it | **no-op, and RETIRED** | the cookbook says so; nothing on this device is above program 127 |
| CC 64 sustain, ch1 | **works** | proved earlier from the engine's own note-off |
| CC 74 slide, ch1 | **reaches the voice** | echoed on the allocated member channel |
| pitch bend, ch1 | **reaches the voice** | at a range the preset sets — see below |
| channel pressure, ch1 | **reaches the voice** | |
| **RPN 0**, pitch bend sensitivity | **not answered** | three settings on ch1, one deflection — and `id40` moves the same echo |
| **RPN 6**, MPE Configuration Message | **not answered** | voices landed outside the zone asked for |
| Identity Request, both ports, all 128 ids | **IGNORED** | `probe_identity.py` (archived; see above) |
| `ccMatOp` 127 `matSelPos` | **IGNORED** | no reply; see the matrix section |

**A silent result here is a real negative.** The owner confirmed by ear during
this session that an injected note sounds, so the port, the cable, the engine
and the mode were all working while these messages were being ignored.

## THE FACTOR OF 8 WAS THE PRESET'S OWN BEND RANGE

This document, `CLAUDE.md` and `probe_standard_midi.py` all recorded an
unexplained constant: a channel-1 pitch bend of +4096 (half deflection) came
back on the allocated member channel as **+512**, one sixteenth, a factor of 8
with no mechanism. It is not a constant and it is not a property of the
instrument.

**RPN 0 is not the handle.** `bendrange` sent the MIDI-standard message for
exactly this parameter at 12, 24 and 48 semitones and the echo did not move
once — `+512` every time — with a full configuration either side showing
nothing beyond the floor. That eliminates the obvious hypothesis, and nothing
had to be restored.

#### The bound on that negative — stated 2026-08-03, and it is a SMALL one

This used to end *"eliminates the obvious hypothesis and **writes nothing**"*,
which is the unbounded form `cc74` forbids two sections down: *"it wrote nothing
a configuration carries" is a smaller claim than "it wrote nothing"*. The honest
sentence has two channels in it, not one:

> RPN 0 on channel 1 **moved nothing the member-channel bend echo reports**, and
> **wrote nothing a configuration dump carries**.

**What makes this negative unusually strong is the third fact beside it.** A
null result normally leaves *"the observable is dead"* open. Here the observable
was proved LIVE in the same session, on the same preset, through the same echo:
`bendpoke` walked `id40` across nine values and the echo went 43 → 1365, with
three points predicted from the other four and landing to the unit. So the
parameter RPN 0 addresses is one this instrument has, exposes and lets you
change — **by another route, in the same run** — and the standard message did
not move it. That is as close to *"this firmware does not implement RPN 0"* as
anything on this instrument can get, and it is still not the same sentence.

**Two residues, and they are worth naming rather than filing as untested.**

1. **The RPN went out on channel 1 only.** `send_rpn` hard-codes `0xB0`. Under
   MPE, bend sensitivity is conventionally set per member channel from the
   master; what was measured is how a **channel-1** bend is interpreted.
   Whether RPN 0 on a member channel changes how a bend **on that member
   channel** is read is untried — and it is contingent on a prior fact nobody
   has measured either, namely whether the engine listens for expression on
   member channels at all. Everything this project has sent it went out on
   channel 1.
2. **The echo reports `sent × R_in / R_out`, and `R_out` is assumed to be 48.**
   If RPN 0 had written `R_out` rather than `R_in`, the ratio would have been
   flat for a reason other than the message being dropped. The ±48 is what the
   instrument announces about its own members (`ch2 RPN 0,0 data 96`), and every
   `bendpoke` point landing on an exact half semitone is the evidence it is
   right — but it is corroboration, not a direct reading.

Neither residue is worth a hardware run: the first needs an unmeasured
precondition, the second is already the best-supported constant in this
document.

#### ...AND IT SOUNDS. Confirmed BY EAR 2026-08-02, which no wire test could do

Everything above is a law about what the device **says**. An engine that
reported a sixteen-semitone bend and sounded a six-semitone one would put
byte-for-byte identical traffic on the wire, so the echo cannot reach this and
`Dump` cannot either. `probe_standard_midi.py bendhear` asks the owner
instead: two identical sweeps — same note, same velocity, same two-second
glide from centre to full — with **only `id40` different between them**, and
the poke dump-confirmed at 127 before the second is believed.

Run on `spring shimming bell` (id40 = 107 = ±6). **The owner reports the second
sweep travelled much further.** So the range the engine REPORTS is the range it
PLAYS, and the law is closed in the only place measurement could not reach it.

**It is an A/B, and that is the whole design.** *"Did that rise sixteen
semitones?"* asks for absolute interval judgement on a synthesised glide and
almost nobody can answer it; *"did the second go much further than the first?"*
is the same question and anyone can. Where a listening test is the only
instrument available, the job is to convert it into a comparison — the failure
mode is not a listener who mishears, it is a question no listener could have
answered, which then gets recorded as a result.

`id40` was restored to 107 and dump-confirmed. `BendRange` sits under
`PresEnc`, so the write was provisional until the next recall regardless.

**Stream-20 id 40 `BendRange` is.** `bendpoke` pokes it, confirms with a dump
that the poke LANDED before believing any echo, and restores it exactly:

```
id40    95    96    97   107   111   117   127        (107 = as the preset ships)
echo    43    43    85   512   683   939  1365        of 8192, sent +4096
R_in   0.5*  0.5   1.0   6.0   8.0  11.0  16.0        semitones   * clamped
```

So the engine reads a channel-1 bend at **`max(0.5, (id40 − 95) / 2)`
semitones** and reports the member channel at **±48**. The preset was on
id40 = 107 = ±6, and **48 / 6 = 8**.

**97, 111 and 117 were PREDICTED from the other four and came back to the
unit**, which is what turns a curve into a formula. The one number not measured
here is the ±48: it is what the instrument announces about its own members
(`ch2 RPN 0,0 data 96`, the front-panel capture) and what
`BEND_RANGE_SEMITONES` has assumed since it was written — and every measured
point landing on an exact HALF semitone is the evidence that it is right, since
a wrong denominator would put them on nothing in particular.

Three things follow.

- **The 8 belonged to the PRESET.** Every preset states its own id 40, so a
  recall changes the factor with nothing on the wire mentioning it. That is
  precisely why it read as a constant nobody could derive.
- **Channel-1 bend is usable, at a range you must set.** At the shipped ±6 a
  full-scale bend moves six semitones; at id40 = 127 it moves sixteen.
- **`BendRange` is under `PresEnc` (id 58)**, which defaults to overwritable,
  so this is the `Pedal2` situation again: verify across a recall, not across
  time.

**What the wire cannot settle, recorded rather than guessed:** whether the note
*sounds* at the range the echo reports. **The listening test**: set id40 = 127,
hold a channel-1 note, bend fully up, and hear whether it rises **sixteen**
semitones (an octave and a major third) rather than the six that id40 = 107
predicts. Nobody has run it.

## RPN 6 — the MPE Configuration Message is not honoured

`CC 101 = 0, CC 100 = 6, CC 6 = <members>` on channel 1 is MPE's own way to
resize a zone. `mpe` narrows the lower zone to four members and then plays eight
notes into it, reading the layout off the ECHO rather than off a monitor — which
is what lets it judge itself with nobody at the instrument.

```
baseline    voices on ch 2, 5, 6, 7, 8, 9, 11, 13
RPN 6 = 4   voices on ch 2, 3, 4, 6, 7, 10, 12, 13     a 4-member zone allows 2-5
RPN 6 = 15  voices on ch 3, 4, 5, 8, 9, 10, 11, 12     THE RESTORE, not a third setting
```

**The decisive evidence is not that the sets differ.** Allocation is dynamic —
the same eight notes take different channels every run — so a different set
says nothing whatever. What says something is `6, 7, 10, 12, 13` landing
**outside** the zone the message asked for.

The honest form is **this firmware does not answer it**, never that the device
does not implement MPE: it plainly does, it simply does not take the standard
message for reconfiguring one. Same shape as RPN 0.

### ...and THE DUMP PROVED NOTHING HERE, which this section used to cite

Corrected 2026-08-03, off disk. This ended *"A configuration either side showed
nothing beyond the floor, so the restore was a no-op as well"*, and `CLAUDE.md`
said the same of both RPNs. **`probe_standard_midi.py` prints the refutation in
the very run that produced the line:**

> "nothing beyond the floor moved — **the zone is not part of the configuration
> a dump carries, so a dump cannot confirm the restore** and the echo above is
> the only thing that can."

A dump that cannot carry the zone cannot show the zone unchanged. Inferring
*"nothing was written"* from it is inferring from a channel that is documented,
in the same file, as blind to the parameter — the `getattr` shape, where an
absent field answers *empty* and the two are different answers. **RPN 6's
negative rests on the ECHO and on nothing else.** So does its restore, which
`probe_standard_midi.py` states as a belief and this document did not:

> "THE RESTORE IS A BELIEF, AND IT IS STATED AS ONE. There is no read path for
> the zone either, so 'put it back to 15 members' assumes the lower zone was the
> full one."

The spread returning is the confirmation available, and it is weaker than it
looks — `RPN 6 = 15` above is that put-back and not a third data point.

### The bound on the RPN 6 negative, which is LARGER than RPN 0's

RPN 6 was judged purely on **where the engine ALLOCATES injected notes**. That
is the MCM's principal effect and it is not its only defined one: a firmware
honouring RPN 6 for how it *receives* on member channels, while leaving
allocation alone, would be invisible to this method. Nothing here separates
those.

**What would settle it, and it needs a person rather than a probe.** The MCM's
other half is a controller's *transmit* zone, and the Osmose's transmit zone is
exactly what the two ports show when somebody plays the keybed — the same read
path `External MIDI Mode` has and the same reason it *"cannot be observed with
nobody at the instrument"*. The recipe is two commands and one message:
`capture_corpus.py keyboard --mode <mode>` on both ports, send RPN 6 = 4,
capture again, compare the channel sets. It has not been run and nothing needs
it — the allocation result already answers the question this project asked of
RPN 6, which was whether it could be used to *narrow* the zone.

**And it is not a dead connection**, which is the one alternative explanation a
silent result always has to eliminate: the notes in that very run came back
allocated, so the wire, the port and the engine were all working while the
message was being ignored.

## Bank select — and CC 32 is a byte we have never sent

`haken.select_preset` sends `ccBankH` + Program Change on channel 1 and has
recalled 640 slots that way, so most of this is a re-confirmation. The new part
is **CC 32**: the header calls `ccBankL` *"optional preset# MSB; omit when
zero"* — not a bank LSB at all, the high bits of the **program** — and nothing
here had ever sent one.

```
0. dump        -> 'spring shimming bell', which the library places at bank 33 program 58
1. cc0=33, cc32=0, PC 59  -> 758 messages volunteered, 2 terminators, now on 'squaluk'
2. cc0=33,          PC 58 -> back on 'spring shimming bell'
```

So bank select and program change on channel 1 work with a `CC 32 = 0` beside
them, the device **announces a recall we send**, and the preset came back.

`bank` finds its way home through the tracked JSON export, matching **placed
rows only**: a dump does not say which slot it came from, and 61 of the export's
670 rows carry no address and share their names with rows that do.

### ...AND THE HEADER'S SENTENCE ABOUT CC 32 IS A CONTINUUM READING. 2026-08-03

This section used to end *"CC 32 = 0 is a no-op at a program under 128, which is
a statement about the program number and not about the byte — nothing has sent
a nonzero one, so whether it reaches programs 128+ is untested"*, and `TODO.md`
carried the same sentence as an open item. **Both halves of it were reasoning
about the wrong instrument, and the correction was already in this repository
when they were written.**

`HakenMidi.h`:294 gives the sequence as `ccBankH category; ccBankL presetHi;
progChg presetLo` — so `ccBankL` is the preset number's high bits **within a
category**, and `ccBankH` selects a *category*, one of Haken's 91 tag-named
sound classes (`SSL_Cat1_Cat91`, :313). **The Osmose does not use categories at
all.** `Osmose Preset Cookbook` p.596, quoted in
`docs/VENDOR_DOCUMENTATION.md` §1.5:

> "CC0..CC29 – 30 Playlists / CC30..CC89 – 60 Factory Preset Banks (5 used now)
> / CC90..CC127 – 38 User Preset Banks" … "Categories are no longer supported …
> **CC32 is no longer used**"

Measured against the library, which settles it without taking the vendor's
word: Haken's cat30 is `DY` (Dry) and cat33 is `EM` (Ext Midi Clk), and of bank
33's 128 presets **zero** carry `EM`, of bank 30's 128 **two** carry `DY`. Each
of the five banks holds the same broad spread of tags. `ccBankH` on this
instrument is Expressive E's preset bank and not Haken's category, so the
header's sentence about `ccBankL` does not describe this addressing scheme at
all — it is not that the byte is untested, it is that the documentation quoted
for it is about a different device, and the documentation that IS about this one
says the byte is retired.

**And there is nothing for it to reach.** `scripts/address_space.py`
reports the whole space off `preset_database.json`, and
`tests/test_address_space.py` pins it:

```
bank 30..33   128 placed each, highest program 127
bank 34        97 placed, highest program 96, then 31 empty — the tail
run 1         529 presets, 30:0 'abyss lands' .. 34:16 'zenpercs'
run 2          80 presets, 34:17 'bitcrush keys' .. 34:96 'vorelso'
```

with `--archives`, run 1 is **exactly Haken's 529 shipped Osmose factory
presets, 529 of 529 by name**, and none of run 2's 80 is among them — the
manifest's own *"then Expansion 01 at PC 17-96"*. The 609 are two alphabetised
runs laid down contiguously and **every bank boundary is a CROSSING rather than
a restart**: `30:127 'edgy fm' → 31:0 'efferie'`. So the vendor put the break at
128, and a preset numbered 128 within bank 30 would be a second address for one
that already has one.

**What a scan cannot say, stated because the obvious reading of the table above
is the wrong one.** `PROGRAMS_PER_BANK` is 128 and `all_slots` generates
`range(128)`, so *"every bank tops out at program 127"* is a property of the
RECORDER — the same shape as the absence of a MIDI clock from a corpus every
capture of which set `ignore_types(timing=True)`. The load-bearing observation
is not the ceiling, it is the CROSSINGS, which are the vendor's choice and not
the scanner's.

**What would falsify it, and why nobody should spend a preset change on it.**
`cc0=30, cc32=1, PC 0` addresses "preset 128 of bank 30". Three outcomes, and
they are distinguishable: landing on `'abyss lands'` (30:0) means the byte was
dropped, which is the cookbook being right; landing on `'efferie'` (31:0) means
CC 32 is honoured and the five banks are one flat list, which would falsify the
cookbook; silence means nothing at all, because *"ignored" and "not
implemented" are the same bytes*. Only the middle outcome is informative, it
contradicts both the vendor's own statement and the packing measured above, and
the price is a preset change on an instrument the panel is holding. **Not
written as a probe action on purpose** — a command that exists is a command
somebody runs.

**Banks 90-127 are USER preset banks** and this project has never addressed
them. `CLAUDE.md` records that scanning banks 90-94 fabricated 371 rows; the
cookbook says the space is real, so what that scan proves is that those slots
answer with whatever was already loaded, not that the banks do not exist.

## CC 74 on channel 1 — safe, and it reaches the voice

Channel 1 is the CONTROL channel and the published CC list is not exhaustive, so
CC 74 was left untested for exactly as long as it took to test it properly:

```
dump before   655 messages, 'spring shimming bell'    ch1 cc74: ABSENT from the dump
send          ch1 cc74 = 127, no note sounding
dump after    every field compared — nothing beyond ch1/ch16 cc82 and ch16 cc111
```

**It writes nothing a configuration carries.** Note the bound on that: a dump
reaches the values, the ten stream-20 pokes, the matrix, the patch points and
both text streams, and `ch1 cc74` is not among the 86 channel-1 CCs a dump
states — so a parameter outside all of those would be invisible to this method.

With a note sounding it is a different and better story: the voice landed on
channel 12 and **cc 74 was echoed there — 127, 127, then 64** when it was
returned to centre. So **Y follows a channel-1 note exactly as bend and channel
pressure do**, and this instrument is playable in all three MPE dimensions down
one channel by something that cannot know in advance where the engine will put
the voice.

## THE MATRIX IS WRITABLE, and the cursor is aimed by `ccRow`/`ccCol` alone

`probe_matrix_write.py`, run 2026-08-02 with the owner's explicit authorisation.
The two `NEVER RUN` markers on `nudge` and `test` were lifted for that session.

**`matSelPos` draws no reply on this instrument**, confirmed again here: `point`
sent `ccRow`/`ccCol`/`ccMatOp` 127 and got `row=None col=None`, no `matHilite`,
no `matHiliteWide`. The script's own text offers `usb haken mode` as the
alternative explanation and **that is eliminated** — the very same run took a
configuration dump carrying 31 patch points, which travel as exactly this
channel-16 CC traffic. The port is carrying the matrix. The device is simply
not answering.

So `confirm()` hard-aborts, as it is written to, and both experiments were run
with `--unconfirmed` — **stated here loudly because it means every write below
was made blind.** What makes that far less bad than it sounds: `confirm()` sends
`ccRow` and `ccCol` before it listens, so the cursor is *aimed* even when it
cannot be *confirmed*, and the results prove the aim landed.

```
N1  numIncMat    BankA -> B1   0.2000 -> 0.2100      the cell that was aimed at
N2  numDecMat    BankA -> B1   0.2100 -> 0.2000      and the inverse undid it
    all 31 patch points identical to the run before, field by field

T1  matSetMute   Multiply -> SgF2 = 2   ->  MUTED, value unchanged
T2  matClrMute   ...back to unmuted, byte for byte
T3  mute, recall bank 33 program 59, recall 33:58   -> the mute is GONE
    restored, parked, and all 31 patch points identical to the baseline
```

Four findings, in order of how much they change:

- **The EaganMatrix can be written over MIDI on an Osmose.** `ccTask` 88/89
  moved a fractional constant by one hundredth and the other of the pair put it
  back. This had been unproven for the life of the project.
- **A bare `ccRow`/`ccCol` positions the device's cursor, with no `ccMatOp` at
  all.** That is the thing `matSelPos`'s silence made unknowable and it is now
  known from the other end: the cell that moved is the cell that was addressed,
  twice, in two different experiments, with nothing else in the patch touched.
  It is also the missing support for `haken.set_cell`'s bare triple — still not
  proof, because no `ccMatVal` was sent, but the addressing half of it is no
  longer unattested.
- **`matSetMute`/`matClrMute` land and undo**, and the value is not disturbed.
- **A recall of the same preset discards the edit.** So every matrix edit is to
  the LOADED sound and the preset browser is already the way out of a mistake —
  which is what makes an editor safe to build, and it was the loud result to
  watch for.

**What is UNCHANGED**: whether a bare `ccRow`/`ccCol`/`ccMatVal` triple with no
`ccMatOp` between it **commits a value** is still unsent. Nothing in this run
put a `ccMatVal` on the wire. That takes changing what a cell *holds*, which is
a bigger mutation than anything here.

**And `cursor_echo` / `confirmed_at` cannot be used on this instrument.** They
are correct code against a protocol this firmware does not speak back. Anything
built on matrix writing has to verify against a dump instead — which costs ~605
messages and is the price of the cursor being unreadable.
