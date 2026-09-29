# synthpi-osmose v2.0 — per-parameter value resolution

How a declared 7- or 14-bit resolution travels from one YAML scalar, through the
core, onto the wire, and out to the knob under a finger.

**Read this alongside `2026-07-31-v2-architecture-design.md`.** That document
gives the shape; this one is a single feature threaded through it, and every
section says which of its stages the work lands in. Where a rule here contradicts
a number somebody expected, the measurement is given — §9 is the list of things
that turned out not to be what they were assumed to be, including two the brief
for this document got wrong.

**The gate is passed.** This document was written to be correct whether or not
the instrument honoured an inbound fraction, and on 2026-07-31 it was measured
on hardware: it does. `docs/M0_RESULTS.md` holds the evidence and what it does
and does not establish. Everything below now describes a feature with a known
endpoint rather than one waiting on an answer, and the degradation path — one
scalar back to `7` — is kept for the reasons in §0.2, not because the outcome is
in doubt.

---

## 0. What this is, and what bounds it

### 0.1 Only the six macros can ever be 14-bit

This is the first thing to know, because it bounds the entire feature and it is
a property of the protocol rather than a decision anybody here made.

MIDI CC is seven bits, 128 steps. Haken's header defines exactly one way past
that, and only for macros: a **prefix CC** carrying the low seven bits, sent
immediately before the macro's own CC, which supplies the high seven —
`value14 = (msb << 7) | lsb`. CC 86 (`ccFracIM48`) prefixes macros i–vi and
m7–m48; CC 97 (`ccFracM49M90`) prefixes m49–m90.

`docs/OSMOSE_MIDI_PROTOCOL.md` § "Macros, and the 14-bit prefix" states the
reach plainly, and it is short: **macros i–vi, m7–m90, and `ccJack1` (29) /
`ccJack2` (30). Nothing else on channel 1 has a 14-bit form.** `ccPost`,
`ccPre`, the six recirculator dials, `ccReciMix`, the EQ trio and the whole
compressor block carry no 14-bit annotation in the header and take no prefix.

Intersect that with `params/osmose.yaml` and the answer is smaller still:

| what the map holds | 14-bit reachable |
|---|---|
| `macro_1` … `macro_6` (CC 12–17) | **yes** — the whole of the feature |
| `fx_mix`, `fx_dial_1..6`, `eq_*`, `pregain`, `postgain`, `comp_*`, the two output levels | no — the protocol has no finer form |
| the pedals, the preserve flags, bend range, transpose, priority | no — they are stream-20 **pokes**, and `sData` carries an (id, value) pair of seven-bit bytes, so a configuration value is seven bits by construction |
| `ccJack1` / `ccJack2` (29/30) | reachable in principle; **not in the map** — the pedals are addressed as assignments, not as values |

So: **six knobs, and no prospect of a seventh.** Everything below is designed to
that scale. A mechanism that had to cover thirty-five parameters would be worth
building differently; one that covers six, all on the same page, all of the same
widget, in one row, is worth building exactly once and pinning with tests.

### 0.2 The device sends this, and it receives it — measured 2026-07-31

The Osmose demonstrably **transmits** 14-bit macros: in
`tests/fixtures/config-dump-fat-model-d.json`, a real capture off this
instrument, CC 86 appears exactly 48 times and CC 97 exactly 42, each
immediately before one of CC 12–17 / 40–63 / 102–119, with no strays. Those
counts are the bank sizes and nothing else. `probe_macro_lsb.py read`, against a
live instrument on 2026-07-31, saw the same structure a second time: 48 × CC 86
and 42 × CC 97 in one dump, **90 of 90 macros reported**, every fraction zero.
So the pairing is not an artefact of one capture — it is how a dump is shaped,
and a zero fraction is the ordinary case.

Whether it **receives** one was the open question this whole document was gated
on, because the header describes a Continuum, Expressive E put the Osmose's
controls on channel 1 where the header specifies channel 2, and there is a
mainboard translation layer in between. A device can perfectly well report a
14-bit value it will not accept one of.

**It accepts one.** `probe_macro_lsb.py test`, over USB, on the instrument:

| | macro 1 (front panel) | m7 (extended) |
|---|---|---|
| **T1** documented order, prefix then macro CC | **14-bit** | **14-bit** |
| **T2** reversed order, macro CC then prefix | 7-bit — the fraction left pending | 7-bit — the fraction left pending |
| **T4** still there 8 s later | held | held |

and **T3: the fraction was CONSUMED**, not latched.

Four things follow, and each of them closes something this document had to
reason around:

- **A macro has 16384 steps, not 128.** The premise of §1 through §6.
- **Both banks honour it** — macro i, which is one of the six the surface
  actually draws, and m7, which the header says is *always* 14-bit. §8's
  "a third answer exists" case, where i–vi and m7–m90 behave differently, did
  not happen.
- **Order is not negotiable.** Reversed, the macro landed 7-bit and the fraction
  stayed pending inside the device — exactly what `HakenMidi.h` predicts and the
  reason §2.4's invariant is asserted rather than assumed.
- **A fraction does not bleed sideways.** Consumed by the macro CC it precedes,
  so a stale prefix cannot be picked up by another client's bare macro CC. §2.3
  and §3.6 both made a choice under this uncertainty; both chose right, and §2.3
  says what the measurement does to the argument.

What is *not* established: whether a fraction survives a front-panel encoder
touch (T5 — it needs a person at the instrument and was not run), and whether
any of this holds on another firmware. `docs/M0_RESULTS.md` says what would
settle each.

**The degradation path stays.** Not because the answer is in doubt, but because
it is one scalar and it is what keeps the design honest: a firmware that stops
honouring the prefix, a second instrument that never did, or a bug traced to
this feature all end at the same two-line edit back to `bits: 7`, at which point
the surface behaves exactly as v1 does — same wire traffic, same screenshots,
same tests. §4 goes further and argues that the *gesture*, which is the part a
player would actually notice, is worth having at seven bits on its own; that
argument survives untouched and is now a fallback rather than a hedge.

---

## 1. Declaration

### 1.1 One number per parameter, defaulting to seven

```yaml
bits: 7 | 14        # optional; 7 when absent
midi:
  lsb_cc: 86 | 97   # the prefix CC. Required at 14, accepted and ignored at 7.
```

Defaulting to 7 means **no existing entry needs an edit**. That is not tidiness;
it is what makes the diff for this feature readable. Thirty-five parameters
gaining a field they do not use would bury the six that do, and the six are the
whole point.

`lsb_cc` is **accepted and ignored at `bits: 7`** so that changing the
resolution is one edit rather than seven. The direction that matters is now
downward: the probe said yes, so the map ships at 14, and the edit anybody will
ever make under pressure is the one *back* — a firmware that stops honouring the
prefix, a second instrument that never did, or a fault being bisected. If the
prefix had to be removed alongside the bit count that would be six line edits in
a hurry, and the failure mode of getting one wrong is a macro that sends a prefix
nobody consumes. One scalar, one edit, one direction.

### 1.2 `lo`/`hi` widen — they do not gain a second number alongside

**At `bits: 14` the range becomes `[0, 16256]`.** It does *not* stay `[0, 127]`
with a `hi14: 16256` beside it, and this is the single most consequential
decision in the document.

Two numbers describing one value means every reader has to pick one. Here is
every current reader of `lo`/`hi`:

| reader | what it does with them | what happens if it picks wrong |
|---|---|---|
| the `Params` model roles (`bridge.py:257`) | passes them to QML verbatim | the whole delegate reads at the wrong scale |
| `Bridge.setValue` (`bridge.py:299`) and `Osmose.set` (`osmose.py:143`) | `max(lo, min(hi, value))` | a 14-bit value clamped to 127 — the knob works over 1/128 of its travel and is dead above it |
| `fraction` in `ValueWell` and `KnobDial` | `(value - lo) / max(1, hi - lo)` | the fill or the pointer sits at 128× where it belongs, i.e. pinned at the top |
| the arc's `angle` and `sweepAngle` | derived from `fraction` | as above |
| the drag's `span` | `hi - lo`, the value travelled per pixel | the gesture is 128× too coarse or too fine |
| `Theme.scaled` | normalises `(value-lo)/(hi-lo)` **first**, then interpolates `display.from`→`display.to` | nothing, and that is the point — see below |
| `centred` | uses the **geometric** middle (`slot.height / 2`, `originAngle: 0`) | nothing — it never reads `lo`/`hi` at all |
| a `segmented` control's options | never touch `lo`/`hi`; `ScaleSelect` does not declare them | nothing |
| `values_from_dump` (`state.py:151`) | `max(lo, min(hi, current))` on a raw 7-bit dump reading | see §3 — this is where the feature lives or dies |
| a stored snapshot | **nothing** — it holds the raw decoded `Dump`, and the store has never heard of `bits` | nothing |

Ten readers. With one pair of numbers, every one of them is right by
construction. With two pairs, six of them have to choose, and **the ones that
choose wrong fail plausibly** — a knob pinned at the top, an arc a quarter turn
out, a drag that feels heavy. Nothing raises, nothing logs, and the symptom is
"the macros feel funny", which is not a bug report anybody can act on. This
project's signature failure mode is a wrong answer that looks like a right one,
and a second number is a machine for producing them.

Three of those rows deserve their reason spelled out.

**`Theme.scaled` normalises before it interpolates**, so display units are
unaffected by the widening — `eq_freq` reads in Hz off `display.from`/`to`
regardless of what `lo`/`hi` are, and it is the only parameter with a `display`
anyway. Nothing in the readout pipeline needs to know about `bits` except the
part that shows the raw number, and §5 handles that.

**`centred` uses the geometric middle in both controls** — `ValueWell`'s
`origin: root.centred ? slot.height / 2 : slot.height`, `KnobDial`'s
`originAngle: centred ? 0 : -sweep / 2`. Neither reads `lo` or `hi`, so a
bipolar control's origin follows the widening automatically. (No macro is
`centred`; this is recorded so nobody has to re-derive it.)

**A snapshot holds the decoded `Dump`, not panel values**, so the store never
learns what `bits` is and needs no schema change, no migration and no rescan.
§3.4 covers the one thing a snapshot *does* need.

### 1.3 Why `16256` and not `16383`

The header's own full-scale constant for macros i–vi is **`max14 = 0x3F80`**,
which is `16256`, which is `127 << 7`. Its worked example normalises against it:
cc86 108 then cc14 57 gives iii as 0x1CEC over 0x3F80 [header wording removed 2026-09-29 — HakenMidi.h 10.52:441]. Macros i–vi
run 0..1 over that range; the bipolar extended macros run −1..1 around
`zero14 = 0x2000`, which is not our concern because none of them is in the map.

Using `0x3FFF` (16383) instead would be a range a quarter-step past what the
device defines as full, and it would break the property §3 rests on: with
`hi = 16256`, a full-scale seven-bit reading of `127` widens to exactly `hi`, so
the seed lands on the endpoint rather than 127 units short of it. That is not a
coincidence — it is the same arithmetic seen twice, because `max14` *is*
`127 << 7`.

### 1.4 The YAML, before and after

Before — six entries that differ only in `id`, `label` and `cc`:

```yaml
  - { id: macro_1, label: Macro 1, page: macros, widget: knob, tier: A, category: macro,
      midi: { kind: cc, cc: 12 }, range: [0, 127], default: 64 }
  - { id: macro_2, label: Macro 2, page: macros, widget: knob, tier: A, category: macro,
      midi: { kind: cc, cc: 13 }, range: [0, 127], default: 64 }
  # ... 3, 4, 5 ...
  - { id: macro_6, label: Macro 6, page: macros, widget: knob, tier: A, category: macro,
      midi: { kind: cc, cc: 17 }, range: [0, 127], default: 64 }
```

After:

```yaml
  # ── Macros ─────────────────────────────────────────────────────────────────
  # THE ONE SCALAR THIS FEATURE RIDES ON, and it is 14 because the instrument
  # was asked. The Osmose SENDS 14-bit macros (48 x cc86 + 42 x cc97 per dump,
  # each immediately before a macro CC) and it RECEIVES them: measured
  # 2026-07-31 by scripts/probe_macro_lsb.py on macro 1 and on m7, both
  # 14-bit in the documented order, still there eight seconds later. See
  # docs/M0_RESULTS.md.
  #
  # Put it back to 7 — and the range back to [0, 127] — if a firmware ever
  # stops honouring the prefix, or to take this feature out of a bisection.
  # That is the whole of the degradation path and it is these two numbers.
  #
  # An anchor, not six copies. Six literals is six chances to leave one behind,
  # and a macro left at 7 while its five neighbours are at 14 is a knob that
  # works and feels different from the row it sits in — which reads as a
  # hardware fault, not as a config error.
  - { id: macro_1, label: Macro 1, page: macros, widget: knob, tier: A, category: macro,
      bits: &macro_bits 14, midi: { kind: cc, cc: 12, lsb_cc: 86 },
      range: [0, 16256], default: mid }
  - { id: macro_2, label: Macro 2, page: macros, widget: knob, tier: A, category: macro,
      bits: *macro_bits, midi: { kind: cc, cc: 13, lsb_cc: 86 },
      range: [0, 16256], default: mid }
  - { id: macro_3, label: Macro 3, page: macros, widget: knob, tier: A, category: macro,
      bits: *macro_bits, midi: { kind: cc, cc: 14, lsb_cc: 86 },
      range: [0, 16256], default: mid }
  - { id: macro_4, label: Macro 4, page: macros, widget: knob, tier: A, category: macro,
      bits: *macro_bits, midi: { kind: cc, cc: 15, lsb_cc: 86 },
      range: [0, 16256], default: mid }
  - { id: macro_5, label: Macro 5, page: macros, widget: knob, tier: A, category: macro,
      bits: *macro_bits, midi: { kind: cc, cc: 16, lsb_cc: 86 },
      range: [0, 16256], default: mid }
  - { id: macro_6, label: Macro 6, page: macros, widget: knob, tier: A, category: macro,
      bits: *macro_bits, midi: { kind: cc, cc: 17, lsb_cc: 86 },
      range: [0, 16256], default: mid }
```

Turning the feature off is **two edits, adjacent**: `&macro_bits 14` becomes
`&macro_bits 7`, and `range: [0, 16256]` becomes `range: [0, 127]` on the six.
The range cannot be anchored the same way because YAML anchors a *node*, and
each entry needs its own sequence — so §1.5's range check is what catches the
half-done edit. That is deliberate: the two numbers that must move together are
checked against each other by the loader, not left to a person's memory.

**This block is not in `osmose/params/osmose.yaml` yet, and must not be put
there before the loader can read it.** `bits` is not in the loader's `known`
set, `_build_midi` does not read `lsb_cc`, and `default` goes through `int()`,
which `mid` is not. Written into the YAML today, `bits: 14` lands in
`Param.extra`, `lsb_cc` is dropped on the floor, and `default: mid` raises a
bare `ValueError` rather than a `ParamMapError` — the map would look correct and
declare nothing. §1.6 is the general form of that trap; here it is the
sequencing rule that follows from it. **§1 and the YAML land in the same
commit.**

Anchors are already the house form here — `&preserve_choice` and
`&pedal_targets` are both in this file and both for the same reason.

`default: mid` replaces the literal `64` so the midpoint follows the resolution
rather than having to be retyped. **It is not exactly the same number, and that
is worth stating rather than hiding**: `(0 + 127) // 2` is 63 where the YAML
today says 64, and `(0 + 16256) // 2` is 8128, which reads as 63 in coarse
units. The difference is one of 128 steps in a value nobody sees — a default is
what a control shows before the device has said anything, which happens on a
`--no-midi` run and for the second and a half of an unscanned slot, and in both
of those the value is marked stale and hidden anyway. What it buys is that the
number cannot be left behind when the scalar flips, and a macro sitting at 64 of
16256 is a knob pinned near zero that looks like a bug in the wire.

### 1.5 What the loader refuses, and in what words

`ParamMapError` messages in this file follow one form —
`params[3] (macro_1): what is wrong, and what to do about it` — and these keep
it. Each says which entry, why, and the action.

**1 — `bits` is not 7 or 14.**

```
params[0] (macro_1): bits must be 7 or 14, got 12. Only the macro prefix scheme
  reaches past seven bits, and it carries exactly seven more — there is no
  intermediate resolution on this protocol.
```

**2 — `bits: 14` with no `midi.lsb_cc`.**

```
params[0] (macro_1): bits: 14 needs `midi.lsb_cc`, the prefix CC that carries the
  low seven bits — 86 (ccFracIM48) for macros i-vi and m7-m48, 97 (ccFracM49M90)
  for m49-m90. Without it there is nowhere to put the fraction and the write is
  an ordinary 7-bit one wearing a 14-bit range.
```

**3 — an `lsb_cc` that is not 86 or 97.**

```
params[0] (macro_1): midi.lsb_cc must be 86 (ccFracIM48) or 97 (ccFracM49M90),
  got 44. Haken does not use the General MIDI CC n / CC n+32 LSB convention
  anywhere, and on this protocol CC 44 is ccM11 on channel 1 and ccMatVal on
  channel 16 — sending it would be a write to extended macro 11, or a
  patch-point commit.
```

**4 — `bits: 14` on a CC the prefix cannot address.** This is the one that earns
its keep.

```
params[7] (fx_dial_1): CC 20 has no 14-bit form, so bits: 14 is not available
  here. The prefix addresses macros only — CC 12-17, 40-63 and 102-119 — plus
  ccJack1 (29) and ccJack2 (30). The FX dials, the EQ and the gains are 128 steps
  and cannot be made finer; that is a property of the protocol, not of this app.
  Leave it at bits: 7.
```

Without it, somebody marks every knob 14-bit on the reasonable assumption that
finer is better, and gets six controls sending a prefix the device has no
meaning for. On this instrument that is not a no-op to shrug at: a stray CC 86
sits in the device's fraction register until the next channel-1 CC consumes it,
so the next macro CC from *any* client on the port picks it up. The failure is
1/128 of a step on somebody else's macro, arriving from a control that has
nothing to do with it. Nothing on the panel would ever show it.

**5 — `bits: 14` on a poke.**

```
params[12] (bend_range): a poke cannot be 14-bit. `sData` carries two seven-bit
  bytes as (id, value), so a configuration value is seven bits by construction,
  and there is no fractional prefix for stream 20 in any form.
```

**6 — `bits: 14` on a segmented control.**

```
params[6] (fx_algorithm): a segmented control cannot be 14-bit. Its value is one
  of `options`, each of which is a number the device already understands;
  resolution between two of them means nothing, and the caliper has no
  sub-position to land on.
```

**7 — a range that does not match the declared bits.** Both directions, because
each catches a different half-finished edit.

```
params[0] (macro_1): bits: 14 with range [0, 127] — a range that fits in seven
  bits. The knob would send a prefix and address the bottom 1/128 of the macro.
  Widen it to [0, 16256] (max14, 0x3F80) or set bits: 7.

params[0] (macro_1): bits: 7 with range [0, 16256] — 16256 does not fit in seven
  bits. `haken.control` refuses it at send time and `Osmose.tick` swallows the
  error, so the control would move on screen and put nothing at all on the wire.
```

The second is the more valuable of the two, because that failure is *already*
possible today and already silent: `messages_for` is wrapped in
`try/except ValueError` inside the flush loop (`osmose.py:177-181`), which logs
and continues. A YAML edit could produce a dead control with one error line per
flush and nothing on screen to say so.

**8 — a `default` outside the range.** The loader already has this
(`loader.py:334`), and it now has to run *after* `default: mid` resolves, which
it does naturally: `mid` is computed from `lo`/`hi`, so it can never be outside
them, and an explicit literal left behind after a widening is caught.

### 1.6 `bits` goes in `known`, and a test says so

```python
known = {"id", "label", "page", "widget", "tier", "midi", "range", "default",
         "bits",                                   # <- or it lands in `extra`
         "centred", "options", "options_from", "dial", "category",
         "alt_label", "unused_when", "display"}
```

Forgetting this does not fail. `Param.extra` is
`{k: v for k, v in entry.items() if k not in known}`, so `bits: 14` would land
there, `param.bits` would read the dataclass default of 7, and the YAML would
look correct while doing nothing. The parameter map is the one file in this
project a person edits by hand expecting the loader to catch them, and a field
that silently falls into a bucket is the worst thing it can do.

```python
def test_bits_is_a_known_key_and_not_swept_into_extra():
    pm = loader.load()
    assert pm.by_id("macro_1").bits in (7, 14)
    assert "bits" not in pm.by_id("macro_1").extra
```

`_build_midi` needs the same treatment for `lsb_cc`: it reads named keys and
drops the rest with no `extra` bucket at all, so a typo (`lsb-cc`, `lsbcc`) is
discarded in silence. At `bits: 14` rule 2 catches it. At `bits: 7` it does not,
and the point of accepting `lsb_cc` at 7 is that the flip is one edit — so
`_build_midi` gains a `known` set of its own and refuses anything outside it.

---

## 2. The wire

### 2.1 One encoder

```python
def control_14(msb_cc: int, lsb_cc: int, value14: int) -> list[mido.Message]:
    """A 14-bit control write: the fraction, then the value it belongs to.

    LSB FIRST, ALWAYS. The prefix is held rather than applied — HakenMidi.h:
    "cc86 and cc97 values not applied until subsequent macro cc arrives" — so
    the pair commits atomically and a macro never passes through an
    intermediate value on its way to the one you meant. Reversed, the fraction
    is left PENDING inside the device, where the next macro CC from anywhere
    picks it up.

    The prefix also selects which macro BANK the MSB refers to: CC 40-63 and
    102-119 each name two different macros and the prefix is the only thing
    that tells them apart.
    """
    if not 0 <= value14 <= 0x3FFF:
        raise ValueError(f"14-bit value out of range: {value14}")
    return [
        control(lsb_cc, value14 & 0x7F),
        control(msb_cc, (value14 >> 7) & 0x7F),
    ]


def set_macro(n: int, value14: int) -> list[mido.Message]:
    """Set extended macro `n` (7..90) to a 14-bit value."""
    addr = macro_address(n)
    return control_14(addr.msb_cc, addr.lsb_cc, value14)
```

`set_macro` is re-expressed on `control_14` rather than keeping its own copy of
the two lines, so there is **one encoder** and the ordering rule is stated once.
Today the identical arithmetic exists in `haken.set_macro`, in
`probe_macro_lsb.py`'s `write_macro`, and would exist a third time in the
driver. Three copies of an ordering that is not negotiable is how one of them
comes to be reversed.

**`_check7` stays as the guard**, unchanged, and it guards each half: `control`
runs every value through it, so a mis-masked byte raises at construction rather
than putting a >127 value into a `mido.Message`. The whole-value range check is
`set_macro`'s existing `0 <= value14 <= 0x3FFF`, lifted into `control_14` where
both callers get it. Note the range checked is the full 14-bit space, not
`max14` — the extended macros legitimately use all of it, and `hi` in the
parameter map is what bounds macros i–vi.

`messages_for` dispatches on the parameter's own declaration:

```python
if spec.kind == "cc":
    if param.bits == 14:
        return haken.control_14(spec.cc, spec.lsb_cc, value)
    return [haken.control(spec.cc, value, channel=spec.channel - 1)]
```

That dispatch is the thing that must land in the same commit as the YAML flip.
`bits: 14` in the map with `messages_for` unchanged is six knobs that move on
screen and send nothing, because `haken.control(12, 8191)` raises inside the
flush loop and the loop logs and carries on. It fails at exactly the moment the
feature is switched on, in a log nobody is reading, on hardware.

### 2.2 Coalescing does not change, and that is the whole cost story

`Osmose.set` holds **one value per parameter** and `tick()` flushes on a 16 ms
timer (`FLUSH_MS = 16`). Nothing about that changes. A drag reports well over a
hundred times a second per finger and is already collapsed to one value per
parameter per flush, so **what doubles is messages per flush per moved macro,
not messages per touch event.**

The arithmetic:

| moving | 7-bit | 14-bit | of a 31250-baud serial link |
|---|---|---|---|
| one macro | 62.5 msg/s | 125 msg/s | 6% → 12% |
| two macros | 125 | 250 | 12% → 24% |
| all six | 375 | 750 | 36% → 72% |

62.5 is `1000 / 16`. The serial ceiling is 31250 baud at ten bits per byte and
three bytes per CC — `31250 / 30 = 1041` messages a second — and it is the
relevant number only for the GPIO backend (`dtoverlay=midi-uart0`, 38400
configured, exactly 31250 on the wire); over USB it is nothing at all. Six
macros at once needs six fingers on a 1280×400 panel, so 72% is a bound rather
than a case. Two fingers at 24% is the realistic worst.

### 2.3 The "skip the LSB if unchanged" optimisation is rejected

It is the obvious saving and it should not be taken. Three reasons, in
increasing order of seriousness:

**It halves nothing during a drag.** A finger moving a knob changes the low
seven bits on essentially every flush — at 140 units per pixel (§4), one pixel
of travel changes the fraction and usually the MSB too. The case where the LSB
holds still is the case where the whole value holds still, and coalescing has
already dropped that flush entirely. The optimisation saves messages precisely
when there are no messages to save.

**It depends on a device behaviour that has now been measured, and measured the
other way.** Skipping the prefix means relying on the device *latching* the last
fraction it was given. It does not: `probe_macro_lsb.py`'s T3, run on 2026-07-31,
found the fraction **consumed** by the macro CC it preceded. A bare macro CC that
follows therefore takes the header's stated default — a bare macro cc has a low seven bits of zero
[header wording removed 2026-09-29 — HakenMidi.h 10.52:445] — so a skipped prefix does not
leave the previous fraction in place, it silently replaces it with zero. The
optimisation is not merely unsupported; it is wrong on this instrument, and it
would have failed by writing a value the panel never showed.

This was rejected before the measurement, on the grounds that building the send
path on the unmeasured half of the header's sentence is the trade this project
keeps deciding not to make. Recording the outcome matters as much as the
decision: the caution was correct, and the shape of the failure it avoided is
now known rather than guessed at.

**One dropped message desynchronises the panel from the device permanently.**
This is the one that settles it. With the pair always sent, a lost message costs
one flush — 16 ms — and the next flush repairs it. With the prefix sent only on
change, a lost prefix leaves the device holding a fraction from some earlier
value for as long as the knob is not moved past a boundary that forces a
resend — which may be the rest of the session. The panel would show one number
and the instrument would hold another, with no event to correlate it with and
nothing on screen that is wrong. The whole of §3 exists to prevent that class of
divergence; introducing a fresh source of it to save messages nobody is short of
would be perverse.

### 2.4 The wire sequence, and the invariant

A flush in which macro 1 and macro 3 have both moved and FX mix has been
touched puts exactly five messages out, in this order:

```
ch1 CC 86  <macro 1 low 7>       the fraction, held by the device
ch1 CC 12  <macro 1 high 7>      commits it — macro i is now 14-bit
ch1 CC 24  <fx mix>              an ordinary 7-bit CC; no prefix, none wanted
ch1 CC 86  <macro 3 low 7>
ch1 CC 14  <macro 3 high 7>
```

The order across parameters is `pending`'s insertion order — the order the
controls were first touched in that window — and it does not matter. What
matters is the order *within* a pair.

> **The invariant: every prefix CC is immediately followed by its own MSB, with
> nothing between them.**

It holds structurally today, because `control_14` returns the pair as one list
and `router.send` writes a list in order, so there is nothing that could be
interleaved between them. It is asserted anyway, because it is precisely the
kind of invariant a later refactor breaks in silence. Sorting `pending` by CC
number to make the log tidier, flattening all messages and de-duplicating, or
splitting a flush across two ticks to smooth the rate — each is a reasonable
thing somebody might do, and each would separate a prefix from its MSB. The
device would then apply macro 3's fraction to macro 1, and the error is 1/128 of
one step: inaudible, invisible on the panel, and impossible to notice without a
capture.

```python
def test_a_prefix_is_never_separated_from_its_msb():
    sent = flush_with(macro_1=8000, fx_mix=40, macro_3=200)
    for i, m in enumerate(sent):
        if m.control in (86, 97):
            assert i + 1 < len(sent), "a prefix was the last message of a flush"
            assert sent[i + 1].control in MACRO_MSB_CCS
            assert sent[i + 1].channel == haken.CH_CONTROL
```

---

## 3. Seeding — the part the feature lives on

### 3.1 The failure being prevented

State it before the rule, because the rule is short and the reason is not.

Widen the panel to 14 bits, hand it a 7-bit dump, and **the idle poll's re-seed
stops being a no-op.**

Today it is one. `Bridge.apply` sets a value only when it differs
(`bridge.py:846`) and emits only if something changed, so the poll's dump every
ten seconds finds every macro already holding exactly what the dump says and
does nothing at all. At 14 bits with a naive seed, a macro sitting at 12851
meets a dump reading `ch1_cc[12] == 100`, and 100 ≠ 12851, so the panel adopts
100 — a knob near the bottom of its travel — or, if the reading is widened to
12800, adopts 12800 and throws the fraction away.

Either way the panel value ratchets to the nearest 1/128 **every ten seconds,
while nobody is touching anything.** The player sets a macro finely, walks away,
and comes back to a knob that has moved. It presents as *"the macros drift when
I leave it alone"* — with no gesture to correlate it with, no error, and a
ten-second period that is long enough to look like something environmental. And
it is not confined to the display: the panel does not *send* the ratcheted
value, but the next touch of that knob starts from it and does, so the loss is
committed to the instrument by the player's own hand.

It also fires `valuesReset`, which re-animates every control on the page through
`Behavior on ... easeExternal`. Six knobs twitching every ten seconds is the
same visual signature as the storm bug that was once reported as a hardware
fault.

### 3.2 The rule

> **Compare at the coarser of the two resolutions. Adopt only on genuine
> disagreement. Widen by shifting.**

```python
def seed(values: dict[str, int], param_id: str, value: int, *,
         bits: int, declared: int) -> bool:
    """Take what the device said, at the resolution it said it in.

    Returns True when the panel's value actually changed — the caller emits
    only then, exactly as Bridge.apply does today.
    """
    coarse = min(bits, declared)                  # where both can speak
    held = values.get(param_id)
    if held is not None and (held >> (declared - coarse)) == (value >> (bits - coarse)):
        return False                              # they agree; say nothing
    values[param_id] = (value << (declared - bits) if declared >= bits
                        else value >> (bits - declared))
    return True
```

`bits` is the resolution of the *incoming reading*; `declared` is the
parameter's own. They are separate arguments because they are separate facts,
and conflating them is the bug: a 14-bit parameter can perfectly well receive a
7-bit reading, and that is the common case, not the exception.

### 3.3 Why shifting, and not rescaling

Shifting is not an approximation of the value — **it is the value.** The wire
form is `value14 = (msb << 7) | lsb`, and the header is explicit about what a
missing prefix means: the low seven bits are zero [header wording removed 2026-09-29 — HakenMidi.h 10.52:445].
So a 7-bit reading of 100 for macro i does not *approximately*
mean 12800; it means exactly 12800, and the device said so. Haken's own name for
the low seven bits is `ccFrac` — a **fraction**, sitting *below* the MSB, not a
rescaling of it.

A proportional rescale — `round(v * 16256 / 127)` — would produce a different
number from the one on the wire. Macro i at 100 would become 12801, an edit the
device never reported, arriving from the panel; and on the next touch the panel
would send it back. Multiply that by six macros times 609 presets and the
surface is quietly rewriting the library one unit at a time.

Two arithmetic properties follow, and both are load-bearing:

- **Full scale round-trips exactly.** `127 << 7 == 16256 == max14 == hi`. A
  macro the device reports at maximum seeds to the endpoint of the range, not to
  a value 127 units short of it that would show as 127 and behave as 126.99.
- **The seed is idempotent.** `(v << 7) >> 7 == v` for every `v`, so the second
  poll to arrive finds agreement and returns False. That is the property the
  whole rule exists to give, and a rescale does not have it in general: the
  round trip through `round()` is not the identity, so a value can oscillate
  between two neighbours forever, once every ten seconds.

### 3.4 The four cases

| case | dump reading | panel holds | comparison | result |
|---|---|---|---|---|
| **idle poll, untouched** | 7 bits, `100` | `12800` (`100 << 7`) | `12800 >> 7 == 100` | **no change, no emission** — the ratchet does not happen |
| **idle poll after a move** | 7 bits, `100` | `12851` (100 and a fraction, set by a fine drag we sent) | `12851 >> 7 == 100` | **no change** — the dump is not wrong, it is *coarser*, and it agrees as far as it can see |
| **idle poll after a front-panel move** | 7 bits, `104` | `12851` | `12851 >> 7 == 100 ≠ 104` | **adopt `13312`** — genuine disagreement; somebody turned the encoder, and the device wins |
| **preset recall** | 14 bits, `(msb 100, lsb 51) = 12851` | whatever the seed put there | full-resolution compare | adopt when different, which is the normal path |
| **recall to an unscanned slot** | nothing seeded; the dump is the first word | `held is None` | — | adopt at whatever resolution arrived |

Row two is the whole feature. The player's fine setting survives the poll
because the poll's reading, read honestly, **does not contradict it**. A 7-bit
dump saying "100" is a true statement about a macro holding 12851; treating it as
a statement that the macro holds 12800 is where the information is destroyed.

Row three is the reason the rule cannot simply be "ignore 7-bit readings for
14-bit parameters". The Osmose's front panel is a real second editor, and a
macro turned there must reach the surface. It does, at 7-bit granularity, which
is all the device offered.

### 3.5 No smoothing, and why that is not a compromise

The obvious alternative is to ease the value rather than jump it, or to
rate-limit re-seeds. Neither is needed and both would be wrong here, for the
same reason the `set_stale` lesson turned on: **the mechanism that produced the
jump was the seed emitting, and the rule removes the emission.**

`Bridge.set_stale` was fixed by marking staleness in *one* emission after the
seed rather than marking everything and letting the seed unmark — because two
emissions is what made a cached recall blink its knobs out and back, and the
only reason it did not *paint* twice is that Qt paints no frame until the JS
call stack unwinds, which is not something to rest on. The same discipline
applies: do not soften a wrong emission, remove it. An emission that should not
have happened is not improved by being slower.

### 3.6 `Dump.macro_lsb`, as A2 built it

`wire/dump.py` already carries the receive half, and this section describes it
rather than proposing it.

```python
macro_lsb: dict[tuple[int, int], int]     # (prefix_cc, msb_cc) -> low seven bits
```

Four properties, each with a reason already recorded in the file:

- **Keyed by the PAIR, not by the CC.** `ch1_cc[40]` holds m49's MSB with m7's
  silently overwritten, because the two banks share CC numbers and the prefix is
  the only thing that distinguishes them. Keying by `(86, 40)` versus `(97, 40)`
  gets that for free from the thing the decoder already had to remember.
- **The prefix never lands in `ch1_cc`.** All 48 of a dump's CC 86 messages
  would collapse onto one key and the last macro's fraction would win — the
  identical fault to the patch points on `ccMatVal`, sitting in the other half
  of the same decoder. It would also read as a phantom parameter, since CC 86 is
  nothing anybody can set.
- **Consume-once, not sticky.** The register is cleared by the *next* channel-1
  CC of any kind, not only by a macro one, which is what makes "immediately
  followed by" mean what it says. It was written that way defensively, because
  whether the *device* latched was unproven and consuming meant a stray prefix
  could not bleed sideways whichever way T3 fell. **T3 has since been run and the
  device consumes** (2026-07-31, `docs/M0_RESULTS.md`), so the decoder now
  mirrors the receiver exactly rather than merely erring towards safety. That is
  worth saying plainly because it is the uncommon case: a defensive choice that
  turned out to be the measured one.
- **An unprefixed macro-range CC is left unaddressed.** The numeric range does
  not identify a macro; the prefix does. The committed capture contains exactly
  one such message — `cc51 = 0`, arriving in the global-control block before the
  macro block starts — and CC 51 is `m18` or `m60` with no way to say which.

The reading, per parameter:

```python
def _reading(dump: Dump, param: Param) -> Reading | None:
    """What this dump says about this parameter, AND at what resolution."""
    spec = param.midi
    if spec.kind == "poke" and spec.stream == 20:
        v = dump.matrix.get(spec.poke_id)
        return None if v is None else Reading(v, bits=7)
    if spec.kind != "cc":
        return None
    msb = dump.ch1_cc.get(spec.cc)
    if msb is None:
        return None
    key = (spec.lsb_cc, spec.cc)
    if param.bits == 14 and key in dump.macro_lsb:
        return Reading((msb << 7) | dump.macro_lsb[key], bits=14)
    # No prefix in this dump for this macro: seven bits is genuinely all it
    # said, and the seed will compare at seven. This is the old-snapshot case
    # and the truncated-dump case, and neither needs a branch of its own.
    return Reading(msb, bits=7)
```

**`values_from_dump` therefore returns `dict[str, Reading]`, not
`dict[str, int]`.** This is a deliberate amendment to §9 of the architecture
document, which lists `core/state.py` as carried verbatim, and it is the same
argument as §1.2: a value and the resolution it was read at are **one fact**,
and returning the value alone forces every caller to supply the other half from
somewhere. The callers are the engine (A6, not yet built) and the tests, so the
cost is small and it is paid now rather than after a second reader exists.

The clamp moves with it. `values_from_dump` currently does
`max(param.lo, min(param.hi, current))` on the raw reading; at 14 bits that
would clamp a seven-bit number against a fourteen-bit range, which is a no-op
that reads as though it did something. The clamp belongs where the value is at
the parameter's own resolution, which is inside `seed`, after the widening.

> **A3 built the `Reading` and left the clamp where it was**, deliberately, and
> B1 is what moves it. `_reading`'s 14-bit branch cannot exist yet: `param.bits`
> and `midi.lsb_cc` are not in the parameter map, so nothing can say which of
> `dump.macro_lsb`'s pairs belongs to which parameter, and every reading comes
> back `bits=7`. At seven bits against a seven-bit range the clamp is exactly
> right, and removing it early would open a window in which nothing clamps at
> all for the sake of a rule whose other half is not there. What A3 *did* land
> is the part that is invisible when it is missing: `macro_lsb` through the
> snapshot as `"86,12"`, with a test that asserts `values_from_dump` — the
> reader whose silence is the failure — still sees the fractions afterwards.

### 3.7 The snapshot round-trip — the tuple-key trap, for the third time

`macro_lsb` is keyed `(86, 12)`: a tuple of two integers. `json.dumps` turns
that into the string `"[86, 12]"` **without complaint**, and nothing on the way
back knows to undo it. Nothing raises. Every reader simply finds no fractions
and reports the dump as having said nothing — so the cache silently does nothing
at all while looking like it works.

This is the third time in this project:

1. **Integer keys.** `matrix`, `formula`, `ch1_cc`, `ch16_cc` come back as
   `{"40": 107}`. `dump_from_snapshot` coerces, and a test asserts it.
2. **Tuple keys.** A patch point is `(row, col)`; stored as `"13,13"`. Before
   that fix, every cached preset drew an empty badge while being full of
   connections.
3. **`macro_lsb`.** Stored as `"86,12"`, parsed back with the same
   `partition(",")` shape `celled()` already uses.

```python
# in snapshot_from_dump
"macro_lsb": {f"{prefix},{msb}": v for (prefix, msb), v in dump.macro_lsb.items()},

# in dump_from_snapshot
def fractioned(entries) -> dict[tuple[int, int], int]:
    out = {}
    for key, value in (entries or {}).items():
        prefix, _, msb = str(key).partition(",")
        out[(int(prefix), int(msb))] = int(value)
    return out
```

The test is not "it round-trips" — it is "a snapshot taken from a dump with
fractions, written and read, still yields those fractions when
`values_from_dump` is asked", because that is the reader whose silence is the
failure.

**No Alembic revision.** `Preset.snapshot` is a `JSON` column
(`store/presets.py:208`); adding a key inside the blob is not a schema change.
`_store_snapshot` compares whole blobs, so a snapshot that gains fractions is
written once and then agrees with itself. `_upsert`'s `if "snapshot" in data`
guard is untouched and still load-bearing: `import_json` comes through there and
the JSON export deliberately carries no snapshots, so writing unconditionally
would blank every cached dump in the database on restore, from the very file
that exists to protect it.

### 3.8 Old snapshots are harmless, not merely tolerable

The ~592 snapshots cached before `macro_lsb` existed carry no fractions and
**cannot grow them retrospectively** — a snapshot holds the decoded `Dump`, not
the raw messages, and the prefixes were dropped at decode time. They seed at
seven bits.

Under the seed rule that is not degradation, it is correct behaviour: seven bits
is genuinely all such a snapshot knows, so it agrees with any panel value whose
top seven bits match, and it does not ratchet. A slot recalled from an old
snapshot paints the right knob positions to within one part in 128 at the moment
of the tap, and the device's own dump 1.4 s later supplies the fraction. They
refill as presets are recalled, exactly as the `cells` did. **No rescan, no
migration, and nothing to remember.**

---

## 4. The knob

### 4.1 The measurements

Measured against the live QML at rotation 0, offscreen, not derived:

| | |
|---|---|
| macro-bay knob cell | `Theme.slotWidth` × `Theme.macroHeight` = 134 × 190 |
| **the cap** — `min(width - 18, height - label - 34)` | **116 px**, and the cap's height is what the drag divides by |
| the hub | `inner * 2` = `(116/2 × 0.60) × 2` = **69.6 px** |
| detail-row knob cap (FX, EQ, Output…) | 95 px — for reference; none of those can be 14-bit |

From which:

| | travel |
|---|---|
| 7-bit, ordinary drag | 116 px / 127 steps = **0.91 px per step** |
| 14-bit, ordinary drag | 16256 / 116 px = **140 units per pixel** |

0.91 px per step is the number that motivates all of §4. Hitting exactly 100 of
128 means landing inside a band narrower than a fingertip's own jitter, on a
panel with no cursor, no hover and no keyboard. That is true **today**, at seven
bits, before any of this.

### 4.2 Speed-dependent acceleration is rejected, on structure

Not as a trade-off. Both continuous controls compute value from **total
displacement since press**:

```qml
const moved = centroid.position.y - centroid.pressPosition.y
const next  = Math.round(pressValue - (moved / cap.height) * span)
```

That form has three properties, and they are worth naming because they are easy
to lose and hard to get back:

- **Stateless.** There is no accumulator, so there is nothing to reset, nothing
  to get out of step with the pointer, and nothing that survives a lost event.
- **Drift-free.** One rounding, applied to the whole displacement, rather than a
  rounding per frame summed over hundreds of frames.
- **Path-independent.** Dragging back to the press point restores the value you
  started with, **by any path**. Overshoot, wander, circle around, come back —
  the value comes back with you.

Acceleration destroys all three at once. It is `Δvalue = f(|Δposition| / Δt) ·
Δposition` integrated frame by frame, which requires an accumulator (hence
drift), makes the destination depend on the route (a wiggle on the way changes
where you land), and puts velocity estimation on a path that reports at over
100 Hz on a machine where `patch_from_dump` is 9.42 ms against the Mac's 0.15 —
a 60× gap that has already turned one invisible cost into most of a budget.

And it is **untestable in this suite**. `settle()` pumps events without
advancing the wall clock, so anything driven by elapsed time renders at t = 0;
`run_for()` sleeps, which turns a unit test of a velocity curve into a real-time
one. A gesture whose correctness can only be checked by hand, on hardware, is a
gesture that will be broken by the third refactor and nobody will know.

There is also a plain usability argument. The player's goal is *"exactly 100 of
128"*. Acceleration makes the mapping from travel to value depend on how fast
you happened to move — which is precisely the variable you cannot control while
watching a number.

### 4.3 The settled press

> **A finger that lands and stays still for `fineDelayMs` enters fine mode
> before it has moved anything, and the same drag then covers 1/16 of the
> range.**

The gain is latched **before any movement exists**, which is the property that
makes it safe: it can never change part-way through a drag, and therefore it can
never produce a jump. A drag is coarse or fine for its whole length, decided
before it began.

```qml
// RelativeDrag.qml — the ONE rotated-input abstraction, and the one place a
// gain lives. See docs/superpowers/specs/archive/2026-07-31-v2-value-resolution-design.md §4.
Item {
    id: root

    property real span: 1            // travel in the item's OWN pixels
    property bool horizontal: false
    property real fineGain: 1 / 16

    // NOT a Theme animation constant. See below — this is a trap, not a taste.
    property int fineDelayMs: 500

    property bool fine: false                       // latched; never set mid-drag
    readonly property bool active: drag.active || press.active
    signal moved(real fraction)                     // displacement / span, gain applied

    PointHandler {
        id: press
        cursorShape: Qt.BlankCursor     // a hover-enabled handler APPLIES its shape
        onActiveChanged: {
            if (active) { root.fine = false; hold.restart() }
            else        { hold.stop();       root.fine = false }
        }
    }

    Timer {
        id: hold
        interval: root.fineDelayMs
        // Fires only if the finger has not started a drag. onActiveChanged
        // below stops it, so `fine` is decided before there is any travel to
        // apply it to.
        onTriggered: root.fine = true
    }

    DragHandler {
        id: drag
        target: null
        onActiveChanged: if (active) hold.stop()
        onTranslationChanged: {
            if (!active)
                return
            // LOCAL coordinates, never `translation`. The surface is turned
            // 270 degrees, so scene Y is what you see as horizontal, and
            // xAxis/yAxis are scene axes too.
            const d = root.horizontal
                    ? centroid.position.x - centroid.pressPosition.x
                    : centroid.position.y - centroid.pressPosition.y
            root.moved(d / root.span * (root.fine ? root.fineGain : 1))
        }
    }
}
```

`KnobDial` then reads:

```qml
RelativeDrag {
    anchors.fill: parent
    enabled: !root.unused
    span: cap.height
    onMoved: (f) => root.commit(Math.round(pressValue - f * (root.hi - root.lo)))
}
```

The one honest gap in the sketch: `DragHandler` only goes active past
`startDragDistance` (10 px), so a finger can travel up to 10 px before the timer
is stopped. At fine gain that is 88 units, 0.7 of one coarse number — visible in
the readout's decimal, inaudible, and it is travel the player actually made. If
it ever needs closing, `PointHandler.point.position` is where to watch from.

### 4.4 What it means, in one sentence that is true at either resolution

> **A fine drag covers eight of the 128 numbers the instrument speaks.**

At seven bits: 127 / 16 = 7.9. At fourteen: 16256 / 16 = 1016 raw units, which
is 1016 / 128 = 7.9 of the same numbers. The gesture means the same thing at
either resolution — only the smoothness inside those eight numbers changes — so
the sentence a player would be told is unaffected by the answer the probe gave
and would be unaffected by the degradation path too.

| | ordinary drag | fine drag (1/16) |
|---|---|---|
| **7-bit** | 0.91 px per step | **14.6 px per step** |
| **14-bit** | 140 units per pixel | **8.8 units per pixel** |

### 4.5 Why the gesture never depended on the probe

At seven bits the settled press turns *"hit exactly 100 of 128"* from a
**0.9 px** target into a **14.6 px** one — half a fingertip. That is the whole
usability complaint, and it would have been fixed whatever the instrument turned
out to accept.

The probe said yes, so the same gesture is additionally smooth: 8.8 units per
pixel instead of a staircase every 0.91 px. Had it said no, the surface would
have kept a control that can be aimed and lost nothing it had.

**So §4 ships in B2 on its own merits**, and it is what the player notices;
§1–§3 are what makes it smooth. That independence is still the reason §4 is
written as a separate stage, and it is what the degradation path leans on — put
`bits` back to 7 and the aiming gesture is untouched.

### 4.6 Judged against the surface's own rules

**Discoverability, with no hover and no manual.** This is the honest weakness
and it is stated as one. What carries it is that the gesture is
*self-announcing*: the fine cue appears while the finger is down and **before
anything has moved**, so the single action that discovers the feature — rest a
finger and look — shows you it exists at the moment you do it. Resting before
moving is also what a careful player already does when aiming for a number. It
is discoverable by the behaviour it was built to serve, which is the best a
gesture can manage on a panel with nowhere to put a hint. It is still a guess,
and it is the thing to watch first in use.

**The abortable-press rule is untouched.** *"A press must be abortable, and the
abort must be the same gesture everywhere"* is about `TapHandler`s on the
default `DragThreshold` policy — sliding off before letting go cancels the tap.
A knob has no `TapHandler` and never had one; there is no tap to abort, and
nothing about lifting a finger changes.

**The press sweep is unaffected.** `tests/test_press.py` walks the tree for
items carrying a `TapHandler`. Knobs gain a `Timer` and keep the
`PointHandler`/`DragHandler` pair they already have, so the sweep's target count
does not move and the 28 px finger minimum does not newly apply to anything.
This is a deliberate constraint on the design, not a happy accident: adding a
`TapHandler` to a knob to detect a hold would have put six new entries in the
sweep and required each to react visibly to a press.

**It works for `ValueWell`, and it must.** The gain lives in `RelativeDrag`, and
B2 puts both continuous controls on it, so a fine drag on a fader is the same
gesture with the same delay over `slot.height` (149 px in the detail row) —
14.6 px per step at seven bits, the same win. `ScaleSelect` does not take it and
should not: a discrete choice has no sub-position to reach, which is also why
§1.5 rule 6 refuses `bits: 14` on one.

**Someone who does not want it never meets it.** The only way in is to land a
finger and hold still for half a second *without moving*. Any drag that begins
inside that window is coarse, and that is every ordinary adjustment. There is no
mode, no switch, and nothing on screen at rest.

### 4.7 Two honest costs

**The hesitant grab.** A player who lands, thinks, and then moves gets a fine
drag they did not ask for and travels 1/16 as far as expected. It is recoverable
(lift, re-grab) and it is not destructive — the value moves *less* than intended,
never more, so nothing lurches — but it will happen, and it is the entire reason
`fineDelayMs` is the number to argue about rather than the gain.

**500 ms is a guess wearing a decimal point.** It should be set from data, not
taste: instrument `press → first move` on the Pi, log the interval for every
drag over a session of real playing, and put the threshold above the 95th
percentile of ordinary grabs. Until that is done the number is a placeholder,
and the document should not pretend otherwise.

### 4.8 The trap: `fineDelayMs` must not be a Theme animation constant

`Ui.freezeAnimations()` / `config.freeze_animations()` sets `easeExternal`,
`easeTouch` and `easeDim` to **zero**, and both `render_ui.py` and
`tests/conftest.py` call it — correctly, because animations do not tick reliably
offscreen and a screenshot must never catch a half-finished transition.

A hold delay expressed as a Theme easing constant would therefore be **zero in
every screenshot and every test**. Fine mode would arm on every press, silently:
the render script would produce fine-mode screenshots labelled as ordinary ones,
and every drag test in the suite would exercise a gain of 1/16 while asserting
against coarse expectations — or, worse, would pass, because a 1/16 drag of the
full span still moves the value and most assertions only check that it moved.

`fineDelayMs` is a property of `RelativeDrag` with its own default. Nothing that
freezes animation may touch it, and a test says so:

```python
def test_freezing_animations_does_not_arm_fine_mode():
    _app, _engine, window, _bridge = build_surface()      # conftest freezes
    drag = probe.find(window, "macroDrag0")
    assert drag.property("fineDelayMs") > 0, \
        "fineDelayMs was zeroed by freeze_animations() — every screenshot and " \
        "every test would silently be in fine mode"
```

---

## 5. The readout

### 5.1 It shows the number the instrument speaks

**The hub shows the 0–127 number, not the raw 14-bit integer.** `8191` means
nothing to a player: it is not what the Osmose's own screen shows, not what the
preset was designed against, and not what anybody would write down. It also does
not fit — see §5.3.

```qml
// Theme.qml
function coarse(value, bits) {
    return (!bits || bits <= 7) ? value : (value >> (bits - 7))
}

function readout(value, lo, hi, display, bits, fine) {
    if (display)
        return /* ...unchanged... */
    const n = coarse(value, bits)
    if (!fine)
        return String(n)
    // The fractional part IS the extra bits. Haken calls them ccFrac.
    return (n + (value & 0x7F) / 128).toFixed(1)
}
```

`bits` and `fine` are **trailing and defaulted**, so all three existing call
sites — `ValueWell`, `KnobDial`, `PatchDetail` — keep working unchanged; a
missing argument is `undefined`, which `coarse` reads as seven. `PatchDetail`
gains `p.bits` at its call site because it renders parameter values as text and
must not print a raw 14-bit integer into the patch view.

`bits` becomes one new role on `PageModel`, beside `lo` and `hi`.

### 5.2 The decimal is not decoration

While fine is engaged the hub reads `63.4`.

This is not a flourish. **In fine mode the integer does not move for 14.6 px of
travel** (§4.4), and a control that does not respond visibly to a drag reads as
broken — on a panel with no cursor and no hover, where a press highlight is the
only confirmation a touch landed at all. One decimal changes every ~1.5 px
(0.1 coarse unit is 12.8 raw units at 8.8 units per pixel), which is smooth
without being noise. Two decimals would change every 0.15 px and would be noise.

It is also *true*, which is why it is the right answer rather than merely an
effective one: the extra bits literally are a fraction of a coarse step. The
header's own name for them is `ccFrac`, and its worked example prints
`iii = 0.45446` — a decimal, of exactly this kind.

### 5.3 The size, and the measurement that constrains it

`KnobDial`'s hub reading is already sized conditionally:

```qml
pixelSize: Math.round((root.display ? Theme.sizeValue - 6 : Theme.sizeValue) * 0.9)
```

`(30 - 6) × 0.9 = 21.6 → 22`. **The 22 px metric already exists** for
`display`-carrying knobs, so a 14-bit knob takes it and no new type size is
introduced. Bind it to `display || bits > 7` — **not to `fine`** — so the size
is decided once when the resolution is declared and never changes under a
finger. A size that changed when fine engaged would be a reflow mid-gesture,
which is exactly what §4 spent its length avoiding.

The hub is 69.6 px across, but a line of text sits on a **chord**, not a
diameter: at 22 px the usable width at the text's own height is 64.7 px.
Measured with QFontMetrics against the resolved value face:

| | width | fits 64.7 px? |
|---|---|---|
| `127` at 22 px | 39.7 px | yes, easily |
| `63.4` at 22 px | 52.9 px | yes |
| **`127.0` at 22 px** | **66.2 px** | **no — over by 1.5 px** |

So the widest fine string does not fit at 22 px. Two ways to close 1.5 px, and
the choice is a **Pi** measurement, not a Mac one:

- **20 px**, where `127.0` is 60.2 px against a 65.6 px chord. Costs a new type
  size, which this surface has deliberately kept to five.
- **The second line.** The hub already renders a two-line `Column` — the reading
  and `readoutUnit` below it — and **every macro leaves the second line empty**,
  because no macro entry in the YAML carries a `display:`. Putting the fraction
  there at `sizeMicro` (12 px, ~22 px wide for `.40`) costs no new size and
  nothing overflows. The line appearing is itself a fine cue, and it appears
  before any movement, never during.

**Recommended: the second line**, on the grounds that it introduces nothing new
and the appearing line does double duty as the cue. The single-number form
should be kept as the fallback if the second line reads oddly on the panel.

And the standing rule: **fonts are layout.** The figures above are Menlo on the
Mac; the Pi resolves a different face from `VALUE_FACES`, and the Pi measures
text differently besides. `measure_panel.py` grows a hub case, and this is
confirmed on the panel before it is called settled.

---

## 6. The arc

**Nothing changes.**

`fraction`, `angle`, `sweepAngle` and the indicator's `rotation` are all
**reals** already:

```qml
readonly property real fraction: (value - lo) / Math.max(1, hi - lo)
readonly property real angle: -sweep / 2 + fraction * sweep
```

So the arc was always finer than the value it was drawing. At seven bits it
renders 128 discrete positions across a 270° sweep — 2.13° apart, which on a
116 px cap is a visible staircase as a knob is turned slowly. At fourteen bits
the value becomes finer than the drawing, and the picture is **the same picture
with the stairs removed**. There is no new geometry, no new binding and no new
Shape.

The half-degree deadband still does exactly its job:

```qml
readonly property real span: Math.abs(root.angle - root.originAngle) < 0.5
                            ? 0 : root.angle - root.originAngle
```

It exists to stop a hairline sliver of fill appearing at the origin when the
value is one step off it. At 14 bits it swallows the first 30 of 16256 units —
0.23 of one coarse number, 0.2 px of arc — which is precisely what it is for. It
does not need widening and it must not be removed.

### The fine cue

**Recommended: the readout's decimal (§5), plus lighting `hubDetailRing` while
fine is engaged, and only while.**

The ring is the right thing to borrow because it is already in the picture and
already says nothing. Its own comment is explicit: *"Purely a detail line — it
says nothing, and it must not look as though it does."* It is drawn on every
knob at `Theme.fade(Theme.ink, 0.128)`, sits 2 px clear of the hub — so it reads
as belonging to the *reading* rather than to the value — and brightening it to
the category tint is unmistakable at arm's length without adding a shape,
changing a size or reflowing anything. It returns to machining the instant the
finger lifts.

One trap it walks into: **a `border` group crosses to Python as a `QQuickPen`
and cannot be read**, so the ring needs a named property (`ringTint`) that the
border binds to and a test can assert.

**Held back: drawing the reachable sector** — a short bracket on the arc showing
the 1/16 of the range this drag can reach from where it started. It is more
informative, and it is the mark a caliper-minded surface would naturally reach
for. It is held back on two grounds. It must be computed from `pressValue`, so
it *moves with the press point*, which puts a second animated quantity on an arc
that is already carrying the value and the origin — and *"animate the position,
not the pieces"* is a lesson this project paid for once already. And a third
mark on the arc is where the knob stops being readable at a glance, which is the
one thing the arc exists to be. Revisit it if the ring turns out not to be
noticed.

---

## 7. Tests

Grouped by what would break, not by file.

### 7.1 The loader — pure, `tests/v2/test_loader.py`

- `bits` defaults to 7, and every shipped entry that does not declare one reads 7.
- **`"bits" not in param.extra`** — §1.6. Without this, the field is invisible
  while looking correct.
- Each of the seven refusals in §1.5, asserted on the message, not just the type.
  The message is the product here.
- The six macros share **one** scalar: `len({p.bits for p in macros}) == 1`, so
  a hand edit that reaches five of six fails.
- `default: mid` resolves to `(lo + hi) // 2` and is inside the range at both
  resolutions.
- `midi` rejects an unknown key, so `lsb-cc` is not silently dropped.

### 7.2 The wire — `tests/v2/test_haken.py`

- **`control_14(12, 86, 0x1CEC) == [cc86 = 108, cc12 = 57]`** — the header's own
  worked example. This is the one test that pins the arithmetic against the
  *source* rather than against itself, and it is the first one to write.
- `set_macro(n, v)` equals `control_14` on that macro's address for every
  `n` in 7..90 except 46 and 88 (whose MSB is CC 117, the DSP ping).
- An out-of-range `value14` raises; a correctly masked pair never trips
  `_check7`.

### 7.3 The flush — `tests/v2/test_driver.py`

- Two macros and one ordinary CC produce the exact five messages of §2.4, in
  order.
- **The invariant sweep**: every 86/97 in a flush is immediately followed by a
  macro MSB on channel 1. Written as a sweep over whatever the flush produced,
  not as a list of expected messages, so a new parameter cannot escape it.
- `messages_for` dispatches on `param.bits`, so a 14-bit parameter never reaches
  `haken.control` with a >127 value — the failure that would otherwise be one
  `log.error` per flush and a dead knob.

### 7.4 The seed — pure, and the most important suite here

- **The ratchet test, written first**: a 14-bit parameter holding `12851`, fed a
  7-bit reading of `100`, emits nothing. Everything else in §3 is in service of
  this one assertion.
- Genuine disagreement at the coarse resolution *does* adopt.
- Idempotence: seeding the same reading twice emits once.
- Full scale: a 7-bit `127` seeds to exactly `hi` (16256), and re-seeds to
  nothing.
- All four rows of §3.4 as named cases.
- A 14-bit reading into a `bits: 7` parameter narrows rather than raising. This
  is the degradation path under test: every dump carries fractions whatever the
  YAML says — 48 × CC 86 and 42 × CC 97, measured — so putting `bits` back to 7
  must be a two-line edit and not a crash.

### 7.5 The store

- `macro_lsb` survives a snapshot round trip with `(86, 12)` coming back as a
  **tuple of ints**, asserted through `values_from_dump` rather than by
  inspecting the dict — because the failure mode is a reader that finds nothing,
  not a key that looks wrong.
- An **old** snapshot with no `macro_lsb` key reads as `{}` and seeds at seven
  bits without error.

### 7.6 The surface — `tests/v2`, offscreen

- **At `bits: 7`, nothing about a knob changes**: the nine page renders are
  byte-identical to the v1 baselines. Written as the gate that let §1–§3 be
  built before the answer was in; it is kept as the gate on the degradation
  path, since it is the assertion that going back to 7 restores v1 exactly.
- `RelativeDrag`: a drag begun immediately is coarse; a drag begun after
  `fineDelayMs` is fine; and `fine` is **constant across the whole `moved`
  sequence** of a single drag, which is the property §4.3 claims.
- **`freeze_animations()` does not zero `fineDelayMs`** (§4.8). This is the
  silent one.
- The press sweep's target count is unchanged.
- The hub readout fits its chord at the widest string — on the Pi, per §5.3.
- `render_ui.py` grows `--fine`, alongside `--stale`, because fine mode lasts
  exactly as long as a finger is down and there is otherwise no way to look at
  it.

---

## 8. Sequencing

Mapped onto the architecture document's stages. **Nothing is waiting on
hardware any more** — the hardware session happened on 2026-07-31 and the answer
is yes. What remains is ordinary work, with one ordering rule.

| stage | work | note |
|---|---|---|
| **A1** scaffold + carried assets + packaging | *was* to carry §1 in full | **it did not.** `params/loader.py` and `osmose.yaml` were carried verbatim — no `bits`, no `midi.lsb_cc`, no `default: mid` — and the resolution work slipped to B1. That is the current state of the tree |
| **A2** `wire/collector.py` | **done** — `Dump.macro_lsb`, keyed by the pair, consume-once | A2's gate ("the replay fixtures decode identically to v1's capture path") covers it: `macro_lsb` is additive and `ch1_cc` is untouched. T3 has since confirmed the device consumes too |
| **A3** `store/` | **done** — the `"86,12"` snapshot round trip, §3.7, and `Reading` with the clamp left in place | no Alembic revision — `snapshot` is a JSON column |
| **A4** scheduler + timing | nothing | resolution is not a scheduling question |
| **A5** conversation | nothing | nor a conversational one |
| **A6** driver, engine, events | `control_14`, `set_macro` re-expressed, `messages_for` dispatch, `values_from_dump`'s 14-bit branch, `seed` and its four cases, the wire-order invariant | the bulk of §2 and §3 |
| **A7** scanner under `Mode.SCANNING` | nothing | a scan discards dumps for the panel and records snapshots, which now carry fractions for free |
| **A8** Qt shell on v1's QML | nothing | |
| **B1** the parameter map | the whole of §1 — `bits`, `midi.lsb_cc`, the seven refusals, `bits` in `known`, `_build_midi`'s own `known`, `default: mid`, the anchors — **and the YAML at 14 / `[0, 16256]`**, in the same commit as A6's dispatch | the rule below |
| **B2** `PageModel`, the three controls on one contract, `RelativeDrag` | the `bits` role, `fineGain`/`fineDelayMs`, `Theme.coarse`, the readout, the `hubDetailRing` cue | B2's existing gate — "nine page screenshots match v1" — now reads at `bits: 7` only, and is the degradation-path assertion |
| **B3–B7** | nothing | staleness is about *whether* a value is known, not at what resolution |
| ~~a hardware session~~ | **done 2026-07-31** — `probe_macro_lsb.py read` and `test` | `docs/M0_RESULTS.md`; the protocol doc carries the finding |

**The one ordering rule: §1's loader, the YAML at 14, and A6's `messages_for`
dispatch are one commit.** Each of the three is silently wrong without the other
two, and each fails differently:

- **YAML without the loader** — `bits: 14` lands in `Param.extra`, `lsb_cc` is
  dropped by `_build_midi`, and `default: mid` raises a bare `ValueError` from
  `int()`. §1.6 is this trap in general; the map would declare nothing while
  reading as correct.
- **Loader and YAML without the dispatch** — `haken.control(12, 8191)` raises
  `ValueError` inside the flush loop, which logs and continues
  (`osmose.py:177-181`). Six knobs that move on screen and put nothing on the
  wire, one error line per flush, on hardware.
- **Loader and dispatch without the YAML** — harmless, and this is the safe
  half-state. It is the degradation path, and §7.6's render gate is what pins
  it.

**What the answer changed, in the end.** Two adjacent lines: `&macro_bits`
became 14, and `range: [0, 127]` became `[0, 16256]` on the six. Nothing else.
Every mechanism in §2, §3, §5 and §6 was designed to be built, tested and
running at seven bits before that edit, which is what kept it a two-line change
rather than a project — and is what keeps the way back a two-line change too.

**What a "no" would have changed, kept because it is what the fallback is.**
Nothing would have been removed. §4 ships on its own merits and is the part a
player notices; §1's validation still refuses a mistaken `bits: 14`; §3's seed
rule is correct and inert at seven bits; §5's `coarse()` is the identity. That
paragraph was insurance when it was written and is now the description of the
degraded mode.

**The mixed answer did not happen, and it is worth knowing it was possible.**
`probe_macro_lsb.py`'s own report anticipated one — the header documents i–vi as
only *optionally* 14-bit where m7–m90 are *always* — so the probe tested macro 1
and m7 for exactly that reason. Both came back 14-bit. Had they differed, `bits`
is per-parameter and already would have expressed it; the declaration is not
built on the assumption that the six move together, only the anchor is.

---

## 9. What was measured, and what turned out to be wrong

Everything numeric above was checked against the source or measured against the
live QML. Four things did not survive the check, and they are recorded here
rather than quietly corrected, because two of them are the kind of near-miss
that would otherwise be copied forward.

**1. Full scale is `0x3F80` = 16256, not 16383, and `127 << 7` is 16256.** The
brief for this document asserted that `127 << 7 == 16383` "exactly, so full
scale round-trips". It does not: `127 << 7` is 16256, and 16383 is
`(127 << 7) | 127`. The conclusion survives and is in fact stronger, because the
header's own full-scale constant for macros i–vi is `max14 = 0x3F80` — which
*is* 16256, which *is* `127 << 7`. So the range should be `[0, 16256]`, and with
that range a full-scale seven-bit reading widens to exactly `hi`. Had the range
been set to 16383 the round trip would have been 127 units short and the
endpoint unreachable from any dump.

**2. Idempotence is not what defeats a proportional rescale.** The brief argued
that a rescale "maps 1 → 129 and breaks idempotence everywhere". It maps 1 → 128
at this range, and it does not break idempotence under a coarse comparison
(`128 >> 7 == 1`). The real argument against rescaling is the one in §3.3:
**shifting is not an approximation, it is the value the device reported**, per
the header's "low 7' are zero" rule, and a rescale silently edits every macro of
every preset by up to one unit.

**3. `63.4` does not fit the hub at every value.** Measured: at the 22 px metric
the widest fine string, `127.0`, is 66.2 px against a 64.7 px chord — 1.5 px
over. `63.4` itself fits comfortably (52.9 px). §5.3 gives the two ways to close
it and recommends the second line, which costs no new type size. The figures are
Menlo on the Mac; the Pi resolves a different face and must be measured
separately, because **fonts are layout**.

**4. `default: mid` is not a drop-in for `default: 64`.** `(0 + 127) // 2` is
63, and the YAML says 64. §1.4 argues the change is worth taking anyway and says
why; it is recorded here because "replaces a literal" implied a no-op and it is
not one.

**5. A1 did not carry §1, and the tree says `bits: 7` by absence rather than by
decision.** The sequencing table put the whole of §1 in A1 on the grounds that
`loader.py` and `osmose.yaml` are A1's files. What A1 actually did was carry both
verbatim, so `bits` and `midi.lsb_cc` do not exist and every reading comes back
`bits=7` — which `values_from_dump`'s own docstring says plainly, and which is
correct behaviour, but is *silence* rather than a declaration. §8 records the
slip to B1 rather than quietly renumbering it, because the difference between
"we chose seven" and "nothing can say fourteen" is the difference between the
degradation path and an unfinished feature.

Measured on hardware, 2026-07-31 (`docs/M0_RESULTS.md`):

| claim | measured |
|---|---|
| the device **accepts** an inbound fraction | yes — macro 1 and m7 both landed 14-bit in the documented order |
| the order is not negotiable | reversed, both landed **7-bit** with the fraction left pending — as `HakenMidi.h` says |
| a fraction is **durable** | still reported 8 s later, on both macros |
| a fraction is **consumed**, not latched | T3: the following bare macro CC did not pick it up |
| a dump carries **48 × CC 86 and 42 × CC 97** | confirmed a second time, on a live instrument: 90 of 90 macros reported |
| every fraction is zero in an ordinary preset | confirmed — which is what makes a written fraction unambiguous evidence |

Confirmed as stated:

| claim | measured |
|---|---|
| the macro-bay cap is **116 px** | 116.0, from the live QML at 134 × 190 |
| the hub is **69.6 px** | 69.6 (`inner = 58 × 0.60 = 34.8`) |
| **0.91 px per step** at seven bits | 116 / 127 = 0.913 |
| **~141 units per pixel** at fourteen | 140.1 at `hi = 16256` (141.2 at 16383) |
| **8.8 units per pixel** in fine mode | 140.1 / 16 = 8.76 |
| a fine drag covers **eight** of 128 numbers | 127 / 16 = 7.94; 16256 / 16 / 128 = 7.94 |
| the flush is **16 ms** | `FLUSH_MS = 16` |
| the 22 px metric already exists | `round((30 - 6) × 0.9) = 22` |
| `freeze_animations()` zeroes three easings | `_ease_external`, `_ease_touch`, `_ease_dim` |
| knobs carry no `TapHandler` | `KnobDial` has `PointHandler` + `DragHandler` only; the press sweep looks for `TapHandler` |
| `hubDetailRing` exists, is named, and says nothing | `objectName: "hubDetailRing"`, `Theme.fade(Theme.ink, 0.16 × 0.8)` |
| `Theme.scaled` normalises before interpolating | `t = (value - lo) / max(1, hi - lo)` |
| `centred` uses the geometric middle in both controls | `slot.height / 2`; `originAngle: 0` |
| `ScaleSelect` declares no `lo`/`hi` | confirmed — the segmented branch is untouched by the widening |
| a snapshot holds the decoded `Dump` | `snapshot_from_dump` names its fields; `Preset.snapshot` is a `JSON` column |
| `values_from_dump` clamps to `lo`/`hi` | `state.py:151`; the clamp moves into `seed` |
| `Bridge.apply` emits only on a real difference | `bridge.py:846-851` |
| `messages_for` errors are swallowed by the flush | `osmose.py:177-181` — `log.error` and `continue` |

One further note, found while checking and not part of the brief: **the detail-row
knob cap is 95 px, not 116** — the FX, EQ, Output, Voice and Playing knobs sit in
a 149 px cell rather than a 190 px one. It does not affect this feature, since
none of those parameters can be 14-bit, but it does mean a fine drag on a *fader*
(§4.6) covers 149 px of travel and one on a *detail-row knob* covers 95, so the
px-per-step figures there are 1.17 and 0.75 respectively at seven bits. Worth
knowing before anyone quotes 14.6 px for a control that is not a macro.
