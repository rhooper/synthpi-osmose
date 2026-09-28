# The underlay gains an attack — 2026-08-04

**What changed:** the voice underlay now shows the strike as a decaying flare
on top of its pressure-driven steady state. Before this, a note struck hard and
a note pressed slowly to the same pressure produced identical light.

**Why now:** Expressive E's own knowledge base gave the mechanism
(`docs/VENDOR_DOCUMENTATION.md` §6.1) — the Osmose does not use MIDI velocity
internally, and the velocity it sends is **derived from the pressure axis
motion**. That single sentence is what licenses this: the instrument's own
notion of velocity is the *rate at which pressure arrived*, so a layer that
draws only the level is discarding the one thing the strike measures.

---

## 1. The distinction the design turns on

| | velocity | pressure |
|---|---|---|
| what it is | a RATE, sampled as the note begins | a LEVEL, moving for as long as the key is held |
| where it comes from | the play port, derived from pressure-axis motion | both ports, continuously |
| honest drawing | a transient | a steady state |

**This is why the underlay does not simply copy the lane.** `VoiceLane.qml`
spends `velocityKnown ? velocity : pressure` on bar HEIGHT, and that is correct
there because a bar is read once and answers *how was this struck*. A layer of
light that stood at the strike value would be asserting, a minute later, that
the rate is still true.

An earlier draft of the vendor write-up claimed velocity and the pressure
fallback were "the same measurement at a different moment". They are not, and
the correction is what produced this design: **related axes, different
quantities.**

## 2. What it does

`strength = min(0.24, 0.06 + pressure * 0.18 + flare * 0.18)`

- `flare` is 1.0 at onset, decaying to 0 over `Voices.FLARE_S` (0.35 s) on a
  quadratic ease-out, scaled by the strike.
- **Zero whenever the strike is not a measurement.** `velocity_known` false
  means the Haken port's constant 127, and a flare drawn off that would fire
  identically for every note ever played — a fact about the wire wearing the
  appearance of a fact about the hands. This is the same refusal the flag
  already exists for.
- **Spread flares too, as of the same day.** `spread = min(92, 28 + pressure *
  64 + flare * 64)`. It was brightness-only at first — one variable moving —
  and the owner asked for the attack to read more strongly. This is the half
  that costs NOTHING: 92px is already inside the worst case the contrast
  measurement used, so capping spends headroom exactly as the brightness cap
  does. Re-run after the change: **4.76:1, identical.**

**The cap is load-bearing, not styling.** `measure_underlay_contrast.py`
measured a caption at 4.76:1 against a worst case of `strength` 0.24 and 92px
spread. `Math.min` holds that ceiling, so the flare spends HEADROOM and never
creates any — and **no contrast number needs re-taking.** A barely-held note
struck hard flares the whole way; a note already at full pressure has nothing
left to give, which is honest, because it is already as bright as this layer
goes.

## 3. Where the decay lives, and why not in QML

In the MODEL, as a role computed from `at - started_at`.

`VoiceUnderlay.qml`'s header states an invariant — *"No Timer, no free-running
animation"* — which keeps
`test_a_frozen_surface_has_NOTHING_still_moving_in_it` whole. A
`NumberAnimation` would have broken it, and delegate recycling makes onset
detection in QML fiddly besides. Computing the flare in `models/voices.py`
keeps that invariant **by construction** and makes the decay testable in pytest
without rendering anything.

**The clock is the engine's, not the model's.** `KeyboardState` gained an `at`
field carrying `Engine._now`, and `set_voices(voices, at)` stores it. A model
that called `time.monotonic()` itself would compute an age against a
`started_at` stamped from the engine's *injected* clock — agreeing by accident
in production and disagreeing without bound under every test that drives a fake
`now`. `at` defaults to 0.0 so the fixtures that build a picture without a
clock keep working, and they get flare 0, which is what a voice with no
measured strike would give them anyway.

## 4. The known limitation

**The flare decays on PUBLICATIONS, not on time.** The model is re-read only
when `dataChanged` fires, so a note held perfectly still — no pressure
movement, no bend — stops republishing and its flare stops where it stood.

On this instrument that is close to unreachable: pressure is the expression
axis and does not sit exactly still under a finger. It is written down because
it is the one way the attack can look wrong, and the fix if it ever shows is a
tick the engine already has, not an animation in the QML.

## 5. Rejected

- **Mirror the lane's `velocityKnown ? velocity : pressure`.** Treats a rate as
  a level — the exact conflation corrected in §6.1.
- **Overshoot 0.24 briefly.** More dramatic, but it invalidates the caption
  contrast proof and dips legibility behind every caption on the panel for the
  length of every note's attack.
- **Spend spread instead of brightness.** Stays inside the budget, but a
  widening bloom reads as a swell rather than a hit.
- **Comment-only change.** Defensible — the finding does say pressure is the
  instrument's expressive axis — but it leaves the strike undrawn on a layer
  whose subject is the hands.

## 6. Tests

`tests/test_voices_model.py` — the SHAPE: full at onset, gone by `FLARE_S`,
monotonic and front-loaded (a linear ramp passes the first and fails the
second), scaled by the strike, zero when unmeasured, zero for a clockless
caller, and present in `MOVED`.

`tests/test_voice_underlay.py` — that it REACHES PIXELS, which no model test
can say: the same voice at onset and after `FLARE_S` differs on screen with
pressure pinned at 0.0, a full strike lands exactly on the 0.24 cap, and the
hardest possible case (struck flat out AND pressed flat out, 0.42 uncapped)
still reads 0.24.

## 7. Open — asked, not answered

The owner was away when this was built. Three judgements were made rather than
settled, and each is one line to change:

1. **`FLARE_S` = 0.35 s is a guess.** Long enough to see at 60 Hz (~21 frames),
   short enough to read as a hit. Nobody has watched it on the panel.
2. **The curve is quadratic ease-out.** Linear read mechanical in principle;
   this has not been compared on glass.
3. ~~**Spread deliberately does not flare.**~~ **ANSWERED 2026-08-04**: the
   owner asked for it stronger, and spread was the free half. A hard strike
   now blooms wide AND bright. The contrast proof is unchanged at 4.76:1.
