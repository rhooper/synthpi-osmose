################################################################################
# macro_meaning.py — what a macro's device-supplied name says it does.
#
# The six macros are all category `macro` in osmose.yaml, because the YAML
# cannot know what a preset will call them — so a row of six knobs was six of
# the same coral. But the NAME is known at runtime (`s_ConText`:
# `i=cutoff_cutoff ii=resonance_filterReso ...`), and a macro called `cutoff`
# IS a filter control. This maps the name onto the surface's own category
# wheel, so a cutoff macro wears the same green as the EQ crossover knob —
# hue means identity, and inventing a second vocabulary of macro colours for
# the same meanings would undo exactly that.
#
# The rules are built from EVIDENCE, not imagination: the 592-preset library
# holds 3,421 named macros across 487 distinct names, and this list covers
# 95.6% of the instances (measured 2026-07-28). Below the listed words the
# vocabulary collapses into one-off names (`5to10volt`, `minMaj`, `speakers`)
# that no rule should pretend to understand.
#
# One family has no home on the wheel: BODY — `body` is the single most
# common macro name in the library (210 uses), with `structure`, `sub`,
# `waveform` and the rest of what a sound is BUILT of behind it. Folding it
# into `character` put two same-colour knobs on 26% of presets (body+drive,
# body+noise co-occur constantly); as its own `shaping` family the collision
# rate across ALL families falls to 2.5%. Its hue lives with the others in
# gen_hues.py.
#
# Unrecognised names stay `macro` — the coral the whole row wore before this
# file existed. That is the deliberate look for "this panel does not know
# what this knob does", not an error state: a device with no database entry
# leaves the entire row coral, exactly as it always was.
################################################################################

# Ordered rules: the FIRST rule with a matching substring wins, and the order
# resolves real compounds in the data — `envTime` is an envelope before it is
# a time, `filterEnv` is an envelope amount before it is a filter, `delayFB`
# belongs to the delay before it counts as feedback, `vibratoRate` is vibrato
# before it is a rate, `fmRatio` is a ratio (pitch) before it is FM (depth).
# Reordering these is how a macro quietly changes family.
RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("envelope", ("env", "attack", "decay", "release", "damp", "noteoff")),
    ("filter",   ("cutoff", "filter", "reso", "highpass", "lowpass",
                  "bandpass")),
    ("pitch",    ("ratio", "tune", "octave", "interval", "fifth", "pitch",
                  "bend", "fondamental", "fundamental", "transpose")),
    # The delay family: time, feedback and amount alike. It outranks the
    # motion words so `modDelay` reads as a delay, not a modulation.
    ("time",     ("delay",)),
    # Movement: things that wobble what is already sounding. `fm` lands here
    # because FM amount IS modulation depth; the ratios were caught above.
    # `ring` is deliberately absent even though ring modulation exists in the
    # data: `string` contains it, and `ringmod` is caught by `mod` anyway.
    ("depth",    ("vibrato", "trem", "chorus", "mod", "lfo", "fm",
                  "feedback", "flutter", "rotary", "wha", "shimm",
                  "phaser", "ensemble", "movement")),
    ("time",     ("speed", "rate", "time")),
    # Texture: dirt and the noises of a mechanism being played. `bow` and
    # `breath` are excitation noise, which is why they sit here and not with
    # the spectrum words.
    ("character", ("noise", "drive", "dirt", "tape", "crush", "fuzz",
                   "redux", "mechan", "mecan", "breath", "bow", "friction",
                   "excit", "impact", "pluck", "scrape", "grit", "growl",
                   "tongue", "click", "thump")),
    # Spectrum: which part of it is favoured. `brighness` is a real spelling
    # in the factory library, not a typo to fix here.
    ("tone",     ("timbre", "tone", "bright", "brighness", "color", "colour",
                  "dark", "harmo", "formant", "vowel", "shine", "hollow",
                  "metal", "vocal", "bell")),
    # What the sound is built of — see the header for why this is its own
    # family. The waveform names (`sine`, `saw`, `square`, `pulse`) are here
    # because choosing a waveform is choosing the construction.
    ("shaping",  ("body", "structure", "shape", "wave", "material", "size",
                  "surface", "tine", "sub", "sine", "saw", "square", "pulse",
                  "pwm", "sync")),
    ("mix",      ("mix", "layer", "blend", "spread", "width", "stereo",
                  "ambian", "ambien", "voices", "unison")),
    ("level",    ("mute", "amp", "volume", "lvl", "level", "gain")),
)

#: Every category a macro name can map to. The theme's hue tables must know
#: each of these, or a recognised macro would render in the fallback colour —
#: tests/test_design.py holds the two sides together.
FAMILIES: frozenset[str] = frozenset(category for category, _ in RULES) | {"macro"}


def category_for(label: str) -> str:
    """The category a macro of this name should wear, or `macro` if unknown.

    Case-insensitive substring match, so the device's own casings (`FMamt`,
    `ATspeed`, `EnvTime`) need no special handling — and the aftertouch
    prefix falls out for free, since `ATvibrato` contains `vibrato`.
    """
    low = (label or "").lower()
    for category, words in RULES:
        if any(word in low for word in words):
            return category
    return "macro"
