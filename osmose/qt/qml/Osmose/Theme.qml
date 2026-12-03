// Theme.qml — every colour, face and metric in one place.
//
// Colour is GENERATED, not picked. Every hue below comes from OKLCH at a fixed
// lightness and chroma, because OKLCH's L channel is perceptually linear: a
// dozen hues at L=0.63 genuinely look equally bright. HSL cannot do that — its
// yellow at 50% lightness towers over its blue at the same number — and the
// whole point here is that hues distinguish without any one of them shouting.
//
//   HUE   means identity: what a control MEANS, not where it sits, so the
//         same idea looks the same on every page.
//   CHROMA means state:
//         rest         L 0.63  C 0.085   present but quiet
//         held         L 0.75  C 0.170   the one under your finger
//         provisional  L 0.55  C 0.020   drained — tier B, unproven on hardware
//
// Regenerate with scripts/gen_hues.py if you add a category; the set is
// closed and validated in params/loader.py.

pragma Singleton
import QtQuick
import Osmose

// THE SELF-IMPORT IS DELIBERATE AND IT WORKS. This file is part of the `Osmose`
// module and imports it, which is what lets it read the Python singletons
// registered into the same URI — `Ui` below. Measured before it was relied on;
// see qt/registry.py.
QtObject {
    // ── Neutrals ─────────────────────────────────────────────────────────
    // Same colour space as the hues, so they sit in one family.
    readonly property color chassis:  "#090705"   // the bezel, behind everything
    readonly property color well:     "#191512"   // a control's recessed slot
    readonly property color wellEdge: "#2D2824"   // milled edge highlight
    // Full white, and the only thing on the surface that uses it. Reserved
    // for the PRESETS tab: `ink` is the warm off-white everything
    // informative is drawn in, so a caption that must read as brighter than
    // "lit" has nowhere to go but past it.
    readonly property color inkBright: "#FFFFFF"
    readonly property color ink:      "#EEE6E0"   // the information
    readonly property color inkDim:   "#99908A"   // labels, secondary
    readonly property color inkFaint: "#5A5450"

    // Kept so existing bindings resolve; `macro` is the old coral, at 32 deg.
    readonly property color coral:    "#FF7F66"

    // ── Category hues ────────────────────────────────────────────────────
    // Twelve categories, spaced evenly from coral at 32 to pink at 348. The
    // wider gap is where the wheel wraps, and that is deliberate: `macro` is
    // the always-visible ribbon, so it shares the screen with every other
    // category and wants the most room around it.
    //
    // `shaping` is the one exception: a MACRO-ONLY family (body, structure,
    // waveform — device/macro_meaning.py assigns it from the name a preset
    // gives its macro), parked in that wrap gap at 10 rather than inserted
    // into the run, which would have shifted every deployed hue. It is not in
    // the loader's VALID_CATEGORIES because no osmose.yaml control may use it.
    //
    // GENERATED — do not hand-edit. `scripts/gen_hues.py` prints these
    // three tables and `--check` asserts the file still matches. It also owns
    // the ORDER, which is not decorative: which categories can sit side by
    // side is fixed by osmose.yaml, and this arrangement keeps every pair of
    // neighbouring controls at least 57 degrees apart.
    //
    // Nine of these used to be one category, `tone`, which is why an FX or EQ
    // row came out a single colour. Splitting off `filter`, `envelope` and
    // `character` is what makes a row read as families rather than as a wash.
    readonly property var hueRest: ({
        "macro":     "#B77669",    //  32  preset performance macros
        "character": "#AF7D52",    //  61  drive, noise, diffusion — texture
        "level":     "#9E874A",    //  89  gain staging
        "dynamics":  "#849053",    // 118  the compression law: threshold, ratio
        "filter":    "#66976B",    // 147  LPF, HPF, the EQ crossover
        "depth":     "#499A87",    // 176  amount, feedback, modulation
        "envelope":  "#3F98A1",    // 204  attack, damping, decay — a time SHAPE
        "time":      "#5092B4",    // 233  predelay, rate, delay time
        "tone":      "#6D89BD",    // 262  which end of the spectrum is favoured
        "mix":       "#8980B9",    // 291  wet/dry blends
        "pitch":     "#A079AA",    // 319  bend range
        "routing":   "#B07492",    // 348  mode and assignment selectors
        "shaping":   "#B6737D",    //  10  what the sound is built of (macros)
        "tone_prime": "#7F9CD1"    // 262  A'..V' — tone, a lightness step up
    })
    readonly property var hueHeld: ({
        "macro":     "#FF7F66",    //  32
        "character": "#F99014",    //  61
        "level":     "#D9A600",    //  89
        "dynamics":  "#A5BB16",    // 118
        "filter":    "#57CA6A",    // 147
        "depth":     "#00CFAA",    // 176
        "envelope":  "#00CBDF",    // 204
        "time":      "#00BDFF",    // 233
        "tone":      "#71ABFF",    // 262
        "mix":       "#B097FF",    // 291
        "pitch":     "#DB87F1",    // 319
        "routing":   "#F97CC1",    // 348
        "shaping":   "#FF7A95",    //  10
        "tone_prime": "#83BEFF"    // 262
    })
    readonly property var hueProvisional: ({
        "macro":     "#7D6E6A",    //  32
        "character": "#7B6F66",    //  61
        "level":     "#767165",    //  89
        "dynamics":  "#707366",    // 118
        "filter":    "#6A756B",    // 147
        "depth":     "#667671",    // 176
        "envelope":  "#657577",    // 204
        "time":      "#67747C",    // 233
        "tone":      "#6B727E",    // 262
        "mix":       "#71707D",    // 291
        "pitch":     "#776E79",    // 319
        "routing":   "#7B6D74",    // 348
        "shaping":   "#7D6D6F",    //  10
        "tone_prime": "#7D8390"    // 262
    })

    // ── The formula letter ramp ──────────────────────────────────────────
    // "Give slightly different colors to every letter and prime and sync
    // that to the global palette" (2026-08-03). GENERATED — gen_hues.py owns
    // these two tables: 22 hues across a 26° arc CENTRED ON TONE'S OWN 262,
    // inside the wheel's 28.7° spacing so the whole ramp stays nearer tone
    // than either neighbour, then the same arc lifted +0.06 L for A'..V'.
    // HUE CARRIES THE LETTER, LIGHTNESS CARRIES THE BANK — the same lift
    // `tone_prime` gets, so the family colour and the ramp agree. Index is
    // `ccMatVal - 1`. Letters on their own washed fills measure 4.60:1 at
    // worst (held on rest washed 0.34); on the grid's section washes 4.54:1
    // — both past the 4.5:1 bar the glass work set.
    readonly property var formulaRest: [
        "#608DBB", "#618DBB", "#628DBB", "#638CBC", "#658CBC",
        "#668BBC", "#678BBC", "#688BBC", "#6A8ABD", "#6B8ABD",
        "#6C89BD", "#6D89BD", "#6F89BD", "#7088BD", "#7188BD",
        "#7387BD", "#7487BD", "#7587BD", "#7686BD", "#7786BD",
        "#7985BD", "#7A85BD", "#71A0CE", "#739FCE", "#749FCF",
        "#759FCF", "#769ECF", "#789ED0", "#799ED0", "#7A9DD0",
        "#7B9DD0", "#7D9CD0", "#7E9CD0", "#7F9BD1", "#809BD1",
        "#829BD1", "#839AD1", "#849AD1", "#8599D1", "#8799D1",
        "#8899D1", "#8998D1", "#8A98D0", "#8C97D0"
    ]
    readonly property var formulaHeld: [
        "#47B3FF", "#4CB3FF", "#50B2FF", "#55B1FF", "#59B0FF",
        "#5DAFFF", "#61AFFF", "#64AEFF", "#68ADFF", "#6CACFF",
        "#6FABFF", "#72AAFF", "#76AAFF", "#79A9FF", "#7CA8FF",
        "#7FA7FF", "#82A6FF", "#85A5FF", "#88A4FF", "#8AA4FF",
        "#8DA3FF", "#90A2FF", "#5DC7FF", "#61C6FF", "#65C6FF",
        "#69C5FF", "#6CC4FF", "#70C3FF", "#74C2FF", "#77C1FF",
        "#7BC1FF", "#7EC0FF", "#81BFFF", "#85BEFF", "#88BDFF",
        "#8BBCFF", "#8EBBFF", "#91BBFF", "#94BAFF", "#97B9FF",
        "#9AB8FF", "#9CB7FF", "#9FB6FF", "#A2B5FF"
    ]

    // The one place a formula letter asks what colour it is. `value` is the
    // cell's own `ccMatVal` (1..44); anything outside the ramp answers the
    // family colour, so a caller never has to pre-check the range.
    function formulaColour(value, held) {
        const t = held ? formulaHeld : formulaRest
        if (value < 1 || value > t.length)
            return categoryColour("tone", held, false)
        return t[value - 1]
    }

    // ── Status signals ───────────────────────────────────────────────────
    // The one table here that is not an IDENTITY. Everything else on this
    // surface is deliberately quiet so twelve meanings can share a screen
    // without any of them shouting; these three have the opposite job, and
    // they sit at a chroma past even `held` (0.170) to do it. The presence
    // dot is 9px, in the corner of the eye, read from across a synthesizer:
    // at the rest band green and red are two browns, and at the held band's
    // L 0.75 sRGB cannot hold hue 27, so the red clamps towards salmon and
    // reads as "fine" — which is the one thing a red must never do.
    //
    // The NAMES say only what is known. The Osmose never answers the editor
    // handshake other EaganMatrix devices do, so there is no "connected"
    // state to report: there is the PORT, open or gone. (This said "its CC 117
    // DSP ping" until 2026-08-03. There is no such ping — CC 117 is a macro on
    // channel 1 and unnamed on channel 16, and no capture here holds a
    // channel-16 one. What the mark reads is port presence.)
    //
    // `busy` sits at its OWN lightness, 0.86 against the other two at 0.65,
    // and that is a deliberate exception rather than drift. It is the only one
    // of the three rendered as TEXT — the reading indicator, which pulses and
    // is meant to be the loudest thing on the panel while it lasts — and text
    // needs more lightness than a 9px dot to be read at a glance. sRGB also
    // cannot hold a bright yellow at 0.65 at all: hue 95 comes out #C08300, a
    // dark gold. Yellow's natural lightness is up around 0.86.
    //
    // GENERATED — see the note on the category tables above.
    readonly property var statusHue: ({
        "live":    "#00AE2A",    // 145
        "busy":    "#F8CD00",    //  95
        "absent":  "#F54842"     //  27
    })

    // THE SURFACE'S ONE RED, named for what it means rather than for the
    // signal it was generated for. Everything that is WRONG wears it: the
    // instrument is not there, a scan cannot start, a dump arrived truncated.
    //
    // It exists because `Theme.coral` was carrying five unrelated meanings, and
    // one of them was this — so the device menu reported a missing Osmose in
    // coral while the header reported the same fact, two inches away, in the
    // generated red. Coral now means only what the USER did: a favourite, a
    // focused field. Red means something is wrong. Two ideas, two colours.
    readonly property color alert: statusColour("absent")

    // THE ORANGE CHANGED-MARK: a matrix cell whose state is not what RESET
    // would put back. A DERIVED alias like `alert` above, never a hand-typed
    // hex — the value is `character`'s held sample (#F99014, hue 61), which
    // the generator owns and `--check` polices, and which nothing in the
    // matrix editor otherwise wears (its cells speak level/mix/filter/tone/
    // time). Deliberately NOT `coral`: coral is the selection accent at hue
    // 32, and a selected, edited cell must read as both at once.
    readonly property color edited: categoryColour("character", true, false)

    // Fallback is inkFaint for the same reason tagColour's is: an unknown
    // signal should read as unclaimed rather than borrow a meaning.
    function statusColour(name) {
        return statusHue[name] !== undefined ? statusHue[name] : inkFaint
    }

    // ── Preset tags ──────────────────────────────────────────────────────
    // One colour for every Haken tag code, used EVERYWHERE a tag appears —
    // the browser's spines and attribute cells, the filter menus, the preset
    // panel's grid and the patch detail's columns — so a tag looks the same
    // wherever you meet it. GENERATED, like everything else here; the shape
    // of the table is the design:
    //
    //   LIGHTNESS says which GROUP a tag is in — Category keeps the weight
    //   the spines have always had, Type sits a band lighter, Character a
    //   band deeper — so a Type and a Character side by side differ even
    //   when their hues land close. Ninety-three distinguishable colours do
    //   not exist at arm's length; the group is the coarser truth this table
    //   promises to keep legible.
    //
    //   HUE says which TAG it is. Category keeps the browser's deployed nine;
    //   Type and Character are ORDERED BY SEARCH against the real library's
    //   co-occurrence, so the tags that share a preset sit far apart on the
    //   wheel (gen_hues.py records the orders and the search).
    //
    //   DRAINED (near-zero chroma) marks the codes that say nothing musical:
    //   Matrix and Setting describe construction, and Utility, Other, Midi,
    //   Control Voltage and Demo Preset are not instrument kinds. Grey is the
    //   statement, exactly as it is for tier-B controls.
    readonly property var tagHue: ({
        // Category — L 0.63 C 0.085
        "CL": "#B77669",    //      32  Classic
        "CV": "#77706B",    // drained  Control Voltage
        "DO": "#997BB0",    //     310  Drone
        "KY": "#AA804E",    //      70  Keyboard
        "MD": "#77706B",    // drained  Midi
        "OT": "#77706B",    // drained  Other
        "PE": "#7786BD",    //     272  Percussion
        "PR": "#B07492",    //     348  Processor
        "PT": "#4F92B4",    //     232  Tuned Percussion
        "ST": "#8E8D4E",    //     108  Strings
        "UT": "#77706B",    // drained  Utility
        "VO": "#409A94",    //     190  Vocal
        "WI": "#65986C",    //     148  Winds
        "ZZ": "#77706B",    // drained  (Unkown)

        // Type — L 0.70 C 0.105
        "AT": "#A1A553",    //     111  Atonal
        "BA": "#CF8D5A",    //      58  Bass
        "BO": "#BC994C",    //      85  Bowed
        "BR": "#A391D9",    //     295  Brass
        "DP": "#77706B",    // drained  Demo Preset
        "EP": "#3AB3AD",    //     190  Electric Piano
        "FL": "#58B38D",    //     164  Flute
        "LE": "#7FAE6C",    //     137  Lead
        "OR": "#CF83AA",    //     348  Organ
        "PA": "#3FAEC8",    //     216  Pad
        "PL": "#849BE0",    //     269  Plucked
        "RD": "#BD88C5",    //     322  Double Reed
        "RS": "#60A6DB",    //     243  Single Reed
        "SU": "#D88575",    //      32  Struck

        // Character — L 0.56 C 0.070
        "AC": "#96684F",    //      49  Acoustic
        "AG": "#846891",    //     315  Aggressive
        "AI": "#60749E",    //     265  Airy
        "AN": "#99655B",    //      32  Analog
        "AR": "#737A49",    //     115  Arpeggio
        "BG": "#5A769E",    //     257  Big
        "BI": "#3B8183",    //     198  Bright
        "CH": "#897143",    //      82  Chords
        "CN": "#7F7544",    //      99  Clean
        "DA": "#3E7F8E",    //     215  Dark
        "DI": "#986655",    //      40  Digital
        "DT": "#797746",    //     107  Distorted
        "DY": "#4D7A9A",    //     240  Dry
        "EC": "#657D52",    //     132  Echo
        "EL": "#746E9B",    //     290  Electric
        "EN": "#6D7B4D",    //     123  Ensemble
        "EV": "#946A4B",    //      57  Evolving
        "FM": "#58805D",    //     148  FM
        "HY": "#916C47",    //      65  Hybrid
        "IC": "#53789C",    //     248  Icy
        "IN": "#4A826A",    //     165  Intimate
        "LF": "#408277",    //     182  Lo-fi
        "LP": "#427E92",    //     223  Looping
        "LY": "#796C99",    //     298  Layered
        "MO": "#458270",    //     173  Morphing
        "MT": "#89678C",    //     323  Metallic
        "NA": "#5E7F57",    //     140  Nature
        "NO": "#93647C",    //     348  Noise
        "RN": "#8D6E44",    //      74  Random
        "RV": "#3D827D",    //     190  Reverberant
        "SD": "#847343",    //      90  Sound Design
        "SE": "#67729E",    //     273  Stereo
        "SH": "#477C97",    //     232  Shaking
        "SI": "#7F6A95",    //     306  Simple
        "SO": "#916481",    //     340  Soft
        "SR": "#6D709D",    //     281  Strumming
        "SY": "#8D6588",    //     331  Synthetic
        "WA": "#508164",    //     157  Warm
        "WO": "#3C8089",    //     207  Woody

        // Matrix — L 0.55 C 0.012
        "AD": "#77706B",    // drained  Additive
        "BB": "#77706B",    // drained  BiqBank
        "BH": "#77706B",    // drained  BiqGraph
        "BM": "#77706B",    // drained  BiqMouth
        "CM": "#77706B",    // drained  Cutoff Mod
        "DF": "#77706B",    // drained  Formula Delay
        "DM": "#77706B",    // drained  Micro Delay
        "DS": "#77706B",    // drained  Sum Delay
        "DV": "#77706B",    // drained  Voice Delay
        "HM": "#77706B",    // drained  HarMan
        "KI": "#77706B",    // drained  Kinetic
        "MM": "#77706B",    // drained  ModMan
        "OJ": "#77706B",    // drained  Osc Jenny
        "OP": "#77706B",    // drained  Osc Phase
        "OS": "#77706B",    // drained  Osc DSF
        "SB": "#77706B",    // drained  SineBank
        "SS": "#77706B",    // drained  SineSpray
        "WB": "#77706B",    // drained  WaveBank

        // Setting — L 0.55 C 0.012
        "C1": "#77706B",    // drained  Channel 1
        "EM": "#77706B",    // drained  External Midi Clock
        "MI": "#77706B",    // drained  Mono Interval
        "PO": "#77706B",    // drained  Portamento
        "RO": "#77706B",    // drained  Rounding
        "SP": "#77706B",    // drained  Split Voice
        "SV": "#77706B",    // drained  Single Voice
        "TA": "#77706B",    // drained  Touch Area

        // Extension — L 0.55 C 0.012
        "BF": "#77706B",    // drained  BF
        "OG": "#77706B",    // drained  OG
        "SC": "#77706B",    // drained  SC
        "TO": "#77706B"     // drained  TO
    })

    // ── Pages ────────────────────────────────────────────────────────────
    // Each tab owns a hue, and every control on it is washed with that hue, so
    // which page you are on reads before you have read a single label. Same
    // OKLCH construction as everything else: one lightness, spaced around the
    // wheel, so no page shouts louder than another.
    //
    // FX is the exception and deliberately so — it washes with the loaded
    // ALGORITHM's colour instead, which says more than a fixed page colour
    // could and changes as you change the effect.
    readonly property var pageHue: ({
        "macros":   "#B77669",
        "fx":       "#65986C",
        "eq":       "#4F92B4",
        "output":   "#AA804E",
        "assign":   "#B07492",
        "playing":  "#8E8D4E",
        "arp":      "#409A94",
        "presets":  "#7786BD",
        // SEQ EXCEEDS THE NINE-SLOT WHEEL — this borrows the CATEGORY
        // wheel's own "envelope" hue (204°) instead of a NINE_HUES slot, and
        // keeps doing so even though the 2026-08-06 Voice/Playing merge
        // freed a slot: reclaiming it would move SEQ's own already-deployed
        // colour with nobody having asked for that. See gen_hues.py's
        // EXTRA_PAGES/page_table().
        "seq":      "#3F98A1",
        // POINTS (MATRIX, promoted to the tab strip 2026-08-06) joins SEQ
        // rather than claiming the wheel's own free slot 7 — it reuses
        // "shaping", the category hue the grid already wore inside the old
        // modal ("what the sound is built of").
        "points":   "#B6737D"
    })

    function pageColour(page) {
        return pageHue[page] !== undefined ? pageHue[page] : inkFaint
    }

    // The background a page's controls sit in.
    //
    // 0.08. The history is worth a sentence: 0.14, then 0.30 because "the page
    // colour did not read" — which it did not, because `asColour` was missing
    // and the wash was BLACK at both — then 0.16 the first time anyone actually
    // saw it render (0.30 was far too much: a knob cap is drawn as translucent
    // ink OVER its well, so the wash does not merely surround the cap, it
    // tints it, and every dial came out brown on the macro row and blue on
    // EQ), and now half of that. Each step down has been toward CONTRAST: the
    // wash is a background, and its job is to be identifiable at a glance
    // without competing with the control sitting on it.
    function pageWash(page) {
        return washed(pageColour(page), 0.08)
    }

    // Nine hues as a list, indexed by the matrix view's block packer
    // (device/matrix_view.py) — the one consumer left now that tags carry
    // their own colours above. Same L and C as the categories but a separate
    // axis with its own count, so it keeps its own spacing.
    readonly property var palette: [
        "#B77669", "#AA804E", "#8E8D4E", "#65986C", "#409A94",
        "#4F92B4", "#7786BD", "#997BB0", "#B07492"
    ]

    function paletteColour(i) {
        return palette[((i % palette.length) + palette.length) % palette.length]
    }

    // ── The voice colours — ONE rule for the lane and the underlay ───────
    // Generated (gen_hues.py): the BASE hue says which octave of the axis a
    // note is in — nine entries, C0 at the magenta-purple end rising to
    // yellow-green at C8 — and PRESSURE blends it toward `voiceHot`. The
    // octave arc is deliberately cool-to-green and stops short of orange, so
    // warmth on a voice means exactly one thing: how hard the note is being
    // pressed. At nine entries the steps are ~25.5 degrees — neighbours still
    // tell apart, two octaves are unmistakable, and the hue CONFIRMS the
    // position rather than carrying it alone; the generator says so.
    readonly property var voiceHue: [
        "#D28BFB", "#A89AFF", "#6EABFF", "#00BCFF", "#00C9E9", "#00CFBC", "#11CD85", "#7FC44B", "#B9B400"
    ]
    readonly property color voiceHot: "#FF8000"

    // The one place a voice asks what colour it is. `octave` is the model's
    // own role (clamped there to this table's length; test_design holds the
    // two counts together), `pressure` 0..1. The 0.85 cap is the old
    // slide-to-white rule's: a note pressed flat out is still faintly ITS
    // octave's orange rather than every octave's identical one.
    function voiceColour(octave, pressure) {
        const idx = Math.max(0, Math.min(voiceHue.length - 1, octave))
        return blend(voiceHue[idx], voiceHot, Math.min(1, pressure) * 0.85)
    }

    // A hue at full strength, for the SCREENSAVERS: the palette is budgeted for
    // small marks beside type, and there they are the whole picture.
    function neon(colour) {
        const c = asColour(colour)
        if (c.hsvHue < 0)
            return c
        return Qt.hsva(c.hsvHue, Math.min(1, c.hsvSaturation * 1.45),
                       Math.max(0.98, c.hsvValue), 1)
    }
    // ...and the nine octaves', mixed once: a held note asks every frame.
    readonly property var voiceNeon: voiceHue.map(h => neon(h))
    // A KEY's own neon: violet at the bottom round through blue, green and gold
    // to red at the top, five degrees a semitone. The octave table gives one
    // hue to a whole melody; where the phrase IS the drawing that is one colour.
    function keyNeon(key) {
        const t = Math.max(0, Math.min(1, (key - 30) / 60))
        return Qt.hsva(0.84 - 0.84 * t, 0.92, 1, 1)
    }

    // The one place a tag asks what colour it is, keyed by the code itself.
    // The fallback is inkFaint, for the codes Haken never defined — the
    // library really contains a few — so an unknown tag reads as quietly
    // unclaimed rather than as some meaningful colour it has no right to.
    function tagColour(code) {
        return tagHue[code] !== undefined ? tagHue[code] : "#5A5450"
    }

    // The well behind a control, washed with its own category. Subtle on
    // purpose: it groups controls at a glance without competing with the fill,
    // which is the thing you actually read.
    function categoryWash(category, provisional) {
        if (provisional)
            return well
        return washed(categoryColour(category, false, false), 0.14)
    }

    // The one place a control asks what colour it is.
    function categoryColour(category, held, provisional) {
        const table = provisional ? hueProvisional : (held ? hueHeld : hueRest)
        return table[category] !== undefined ? table[category] : table["macro"]
    }

    // ── Type ─────────────────────────────────────────────────────────────
    // QML's font type takes one family, not a fallback stack, so the winner is
    // picked against what is actually installed, in Python (see qt/config.py),
    // and BOUND here. Not copied: v1 assigned these from a `cfg` context
    // property in `Main.qml`'s `Component.onCompleted`, because PySide2 gave
    // Python no way to write into a QML singleton. That copy had a timing hole
    // — anything reading Theme before the handler ran got the default, which is
    // an uncondensed face and a panel that comes up overlapping and elided with
    // no error anywhere.
    readonly property string faceLabel: Ui.faceLabel
    readonly property string faceValue: Ui.faceValue
    // The narrowest face the machine has — the note labels and nothing else.
    // `Ui.faceNarrow` falls back to `faceLabel`, so this is never empty.
    readonly property string faceNarrow: Ui.faceNarrow

    // Bumped once already after reading the panel at arm's length across a
    // synthesizer rather than at desk distance. The small end moved most: 10px
    // was legible on a monitor and marginal on the instrument.
    readonly property int sizeValue:   30
    readonly property int sizeLabel:   17
    readonly property int sizeTab:     17
    readonly property int sizePreset:  21
    readonly property int sizeMicro:   12
    // THE NOTE LABELS' OWN SIZE, and it is smaller than `sizeLabel` ON PURPOSE
    // WITHOUT BEING SMALLER ON SCREEN. They draw in `faceNarrow` (Oswald),
    // whose cap height at 17px is taller than the label face's, so 17 there
    // would render visibly BIGGER type while every measurement that chose that
    // face says it got narrower. 15 is what puts Oswald's caps on Piboto's own
    // 12.1px — the size the panel has always drawn these at. Change the narrow
    // face and this number has to be re-derived with it; `deploy/fonts/
    // README.md` is where that is worked out.
    readonly property int sizeNote:    15

    // ── Metrics ──────────────────────────────────────────────────────────
    // 1280 x 400, budgeted exactly.
    // 52 + 190 + 158 = 400, exactly.
    readonly property int headerHeight: 52    // was 40 — tabs need a bigger target
    //: The smallest a tap target may be in its smaller dimension — the 28px
    //: finger minimum every press sweep in tests/ measures against.
    readonly property int fingerMin: 28
    readonly property int macroHeight:  190
    readonly property int detailHeight: 158
    readonly property int gap:          9     // between wells; the chassis shows through
    readonly property int radius:       4     // softened from the old machined square

    // The matrix window's OWN chrome, since 2026-08-07 — `MatrixWindowChrome.
    // qml`'s close button and priority badge float above every state of
    // `MatrixEditor.qml`/`MatrixPage.qml`, and both of those files reserve
    // this same margin on their own top-right corner so neither is ever
    // drawn under it. MEASURED: 44 (the close button's footprint alone)
    // let a FAULT badge draw over `detailRestore`'s own "RESET" label —
    // 210 clears the widest badge this app draws (`SCAN 999/999`) with
    // room to spare.
    readonly property int matrixChromeReserve: 210

    // Grip marks at the centre of a slider: two short lines, one either side
    // of the midpoint, so the control reads as something you drag.
    readonly property int handleWidth:  22
    readonly property int handleOffset: 2

    // One width for every slider on the panel, so nothing moves when the page
    // changes. Discrete controls take TWO slots — a name needs the room — and
    // 134 is what makes the widest page fit: the FX row is 7 sliders plus a
    // double-wide selector, 1269px of 1280 with 9px gutters.
    readonly property int slotWidth:    134

    // Touch targets. A finger wants ~60px; these are the practical minimums
    // that still fit the budget above.
    readonly property int tabMinWidth:  88    // 96 before the tabs became buttons
                                          // and had to find room for gaps
    // 34, not more: the algorithm selector holds 7 chips, which is 3 rows at
    // 3 columns, and only ~120px is left under the caption. Still a bigger
    // target than the 30 it replaced.
    readonly property int chipHeight:   34
    readonly property int chipMinWidth: 88

    // Direct manipulation must never animate — animating a drag is
    // indistinguishable from lag. Only externally-driven changes ease.
    //
    // READONLY, and bound rather than assigned. `Ui.freezeAnimations()` zeroes
    // all three so a screenshot never catches a transition half-finished, and
    // because these are bindings that now propagates — where v1's one-way copy
    // had already happened by the time anything could freeze it.
    readonly property int easeExternal: Ui.easeExternal
    readonly property int easeTouch:    Ui.easeTouch
    // The idle dim, which is deliberately far slower than either: it is a
    // change nobody asked for, arriving three minutes after the last thing
    // anybody did, and a fast one would read as a fault.
    readonly property int easeDim:      Ui.easeDim

    // EVERY function below that does arithmetic on a colour must run its
    // argument through this first, and the reason is the single most expensive
    // bug this file has had.
    //
    // The generated tables above hold STRINGS. QML coerces a string to a
    // `color` when it is ASSIGNED to a color property, which is why
    // `color: Theme.tagColour(code)` has always been right — but it does NOT
    // coerce a function ARGUMENT. So `Theme.tagColour(code).r` is `undefined`,
    // every sum below it is NaN, and Qt.rgba(NaN, NaN, NaN, a) renders as
    // BLACK. Nothing warns: the calls are all well-formed, the tables are all
    // correct, and the surface simply draws the wash it was asked for in black
    // on a near-black panel. That is how `pageWash` — the page-identity wash
    // this file's own comments describe at length — shipped not rendering at
    // all, and how every tag chip's wash came out transparent black, which was
    // then written up as a design finding ("at chip size the wash alone never
    // separated") rather than as the bug it was.
    //
    // Qt.darker(c, 1.0) is the coercion: it accepts a string, returns a color,
    // and a test asserts it round-trips all five tables byte for byte.
    function asColour(c) {
        return typeof c === "string" ? Qt.darker(c, 1.0) : c
    }

    // ── VIVID — the palette, saturated, for a surface with nothing to read ──
    //
    // `palette` is deliberately MUTED: its consumer is the matrix view's block
    // packer, where a block sits behind text and a saturated one would fight
    // it. The SCREENSAVER has no such duty — nothing is read over an aurora —
    // so it is the one place those hues can be spent at full strength, and
    // borrowing them unmodified is why the piece looked washed out.
    //
    // `asColour` FIRST, and that is the whole reason this is a function rather
    // than an expression at the call site: `paletteColour` returns a STRING,
    // and QML coerces a string to a colour on ASSIGNMENT but never as a
    // function argument or a property read. `"#65986C".hslSaturation` is
    // `undefined`, `Qt.hsla(undefined, …)` is transparent black, and black on
    // a near-black panel reads as "subtle" rather than as a bug.
    //
    // LIGHTNESS IS RAISED ONLY A LITTLE. Saturation is what reads as vibrant;
    // lightness is what reads as washed out, and these hues are already at the
    // L the categories use.
    function vivid(c, boost) {
        const k = asColour(c)
        const s = Math.min(1.0, k.hslSaturation * (boost === undefined ? 2.0
                                                                       : boost))
        return Qt.hsla(k.hslHue, s, Math.min(0.72, k.hslLightness * 1.10), 1.0)
    }

    // Qt.alpha() is Qt 6 only — under Qt 5.15 it compiles (bindings are lazy)
    // and then throws when evaluated. Qt.rgba() exists in both.
    function fade(c, a) {
        const k = asColour(c)
        return Qt.rgba(k.r, k.g, k.b, a)
    }

    // WHAT A CONTROL LOOKS LIKE UNDER A FINGER. One rule, because there are
    // twenty-odd tap targets on this surface and only three of them used to
    // react at all.
    //
    // This is not cosmetic on a touch panel. There is no cursor and no hover,
    // so a press highlight is the ONLY confirmation that a tap landed on the
    // thing it was aimed at — and the surface deliberately hides the pointer
    // (ui/cursor.py), so there is nothing else to look at.
    //
    // A single function rather than a shared Button component, because the
    // things that need it are not alike: a tab, a list row, a keyboard key, a
    // tag chip and a CLOSE button are five different shapes with five
    // different jobs. What they share is the STATE, not the geometry.
    //
    // It lifts towards ink rather than towards the accent, so it composes with
    // whatever the control is already doing — active, selected, washed with a
    // page hue — instead of fighting it.
    function pressed(base, isPressed) {
        return isPressed ? blend(base, ink, 0.16) : asColour(base)
    }

    // Mix `b` into `a` by `t`. Both arguments go through asColour, because
    // either may be a table lookup and therefore a string.
    function blend(a, b, t) {
        const x = asColour(a), y = asColour(b)
        return Qt.rgba(x.r + (y.r - x.r) * t,
                       x.g + (y.g - x.g) * t,
                       x.b + (y.b - x.b) * t, 1.0)
    }

    // Mix `c` into the well by `amount`, which is what every wash on the
    // surface is. One implementation, so a page wash and a category wash cannot
    // drift apart in anything but their strength.
    function washed(c, amount) {
        return blend(well, c, amount)
    }

    // ── Glass — the control tiles the voice underlay glows through ───────
    //
    // The owner's ask: the squares around the knobs go translucent so the
    // background animation shows. That deliberately spends the underlay's
    // structural legibility guarantee — its header used to argue that every
    // control sits on an OPAQUE well, so the glow could only ever show where
    // the chassis is. The tiles are glass now, and the guarantee is a
    // MEASURED budget instead: see VoiceUnderlay.qml's header for the
    // numbers, and note that a knob's reading is still safe by construction
    // — the hub it sits in is opaque chassis.
    //
    // `glass(c)` answers the translucent colour that composites OVER THE
    // BARE CHASSIS to the same pixel as the opaque `c`:
    //
    //     glass.rgb x a  +  chassis.rgb x (1 - a)  =  c.rgb
    //
    // so while nothing sounds the surface renders exactly as it always did,
    // and while notes are down the tile passes (1 - a) of the glow. That
    // only holds for things drawn straight on the chassis with the underlay
    // between — which the two control rows are, and a panel inside a Modal
    // is NOT: glass there would compose over the modal's own panel colour
    // and come out lighter than asked for. Keep it on the control tiles.
    //
    // THE PRESS TRAP, RESTATED FOR GLASS: `pressed()` returns an OPAQUE
    // colour, so assigning it to a glass tile would jump the fill solid
    // under a finger. Run the pressed colour THROUGH glass instead —
    // `glass(pressed(base, held))` — and the compensation preserves the
    // press lift exactly: the composited delta over chassis is the same
    // delta `pressed` always gave.
    //
    // 0.55: the tile keeps 55% of itself and passes 45% of the glow, which
    // puts the brightest possible voice (full pressure, full slide, 0.24
    // alpha of near-white) at ~0.11 extra luminance behind a tile's text.
    // Measured on the rendered chord (see the underlay header): the dimmest
    // ink on a tile stays comfortably apart from the lit background.
    readonly property real glassAlpha: 0.55
    function glass(c) {
        const k = asColour(c)
        const a = glassAlpha
        const part = function (v, b) {
            return Math.max(0, Math.min(1, (v - b * (1 - a)) / a))
        }
        return Qt.rgba(part(k.r, chassis.r), part(k.g, chassis.g),
                       part(k.b, chassis.b), a)
    }

    // ── Readouts ─────────────────────────────────────────────────────────
    // A raw 0-127 tells you nothing about where an EQ crossover sits. When the
    // map supplies a display spec, show the real quantity instead; frequency is
    // perceived logarithmically, hence the scale option.
    //
    // It lives here rather than on the controls because THREE things now render
    // a parameter's value — a well, a knob, and the patch detail's text rows —
    // and three copies of one interpolation is how they come to disagree.
    function scaled(value, lo, hi, display) {
        const t = (value - lo) / Math.max(1, hi - lo)
        if (display.scale === "anchors")
            return betweenAnchors(display.anchors, t)
        const v = display.scale === "log"
                ? display.from * Math.pow(display.to / display.from, t)
                : display.from + (display.to - display.from) * t
        // The reading's ceiling — `bend_range`'s `maxBendRange = 96`, where
        // the raw value keeps going and the quantity the label names does
        // not. The loader only admits it on a linear scale, and a clamp can
        // never over-read, which is the property that earns it a place here:
        // the one reading worse than a raw number is one claiming MORE of
        // the capped quantity than the instrument gives.
        return (display.cap !== null && display.cap !== undefined)
             ? Math.min(v, display.cap) : v
    }

    // ── A curve the vendor never drew, through points the vendor did ─────
    //
    // `eq_freq` is the case: the header gives the ENDPOINTS and nothing
    // between them, and the Haken Editor's own readout is a strip of nine
    // labels scrolling linearly in the raw value — nine assertions and no
    // formula. This project filled the gap with `scale: log` and was out by a
    // factor of 1.5 in the middle of the range.
    //
    // So: land on every landmark EXACTLY and interpolate only in between.
    // Geometric between neighbours, which is the same reasoning the wrong
    // curve rested on, now confined to spans of at most a factor of 2.7 where
    // it costs ~11% instead of 50%.
    //
    // `t` is CLAMPED rather than extrapolated. A value outside lo..hi is a
    // parameter reporting something its own range does not cover, and running
    // the last span's ratio out past the end would answer that with a
    // confident number nothing supports — the end landmark is the last thing
    // the vendor said.
    function betweenAnchors(anchors, t) {
        const last = anchors.length - 1
        const at = Math.max(0, Math.min(1, t)) * last
        const i = Math.min(last - 1, Math.floor(at))
        return anchors[i] * Math.pow(anchors[i + 1] / anchors[i], at - i)
    }

    // ── Hz or kHz, decided ONCE ──────────────────────────────────────────
    //
    // THE TEST IS ON THE ROUNDED VALUE, and it used to be on the raw one.
    // `readout` prints `String(Math.round(v))` below a kilohertz, so a reading
    // of 999.6 Hz took the Hz branch and came out **`1000`** — a four-glyph
    // number where every other reading on this surface is at most three, and
    // one that says the same thing as `1.0 kHz` in a form nobody would write.
    //
    // It cost the whole margin. Measured 2026-08-03 on the detail row's 57px
    // hub: `1000` at the un-displayed 27px is 61.9px against a 53.7px chord —
    // it would have ELIDED, silently, at one value of one control. Found by
    // `test_EVERY_declared_display_FITS_the_hub_at_EVERY_value` sweeping every
    // device value rather than the endpoints, and reachable only since
    // `eq_freq` became anchored: under the old log taper the reading stepped
    // 973 -> 1.0 and skipped the boundary entirely, by luck.
    //
    // HERE, so `readout` and `readoutUnit` cannot answer it differently. Two
    // copies of a threshold is how a hub comes to read `1.0` over `Hz`.
    function inKilo(scaledValue, display) {
        return display.unit === "Hz" && Math.round(scaledValue) >= 1000
    }

    function readout(value, lo, hi, display) {
        if (!display)
            return String(value)
        const v = scaled(value, lo, hi, display)
        if (inKilo(v, display))
            return (v / 1000).toFixed(v >= 10000 ? 0 : 1)
        // DECIMALS ARE DECLARED, NOT INFERRED FROM THE VALUE. A 7-bit control
        // has 128 positions and a decimal place on one invents precision the
        // instrument never had; the 14-bit macros have ~16,000 and
        // `0.00–100.00` is ~10,000 of them. `decimals` defaults to 0, so every
        // control that has not asked for places reads exactly as it did.
        const places = (display.decimals !== undefined) ? display.decimals : 0
        const text = places > 0 ? v.toFixed(places) : String(Math.round(v))
        // THE SIGN IS PART OF THE READING, NOT DECORATION. On a scale whose
        // zero is in the middle, `12` and `-12` are the same distance from the
        // centre and only one of them says so — and there is nothing else in
        // the number to tell you the scale HAS a centre. The minus comes for
        // free; the plus is what makes the pair symmetrical.
        //
        // GATED ON THE FORMATTED TEXT, not on `v`. A value that rounds or
        // fixes to zero must print `0` and never `+0`: at two decimals
        // `-0.001` formats as `-0.00`, so testing `v > 0` would put a plus on
        // a reading of `0.00` one count the other side of it and the readout
        // would flip sign while showing the same digits.
        return (display.signed === true && parseFloat(text) > 0)
             ? "+" + text : text
    }

    // ── The same reading, SPLIT across the hub's two lines ───────────────
    // The whole part at the value size, the fraction in the unit lane —
    // `100.00` on one line does not fit a 69.6px hub, and the split is also
    // the mode indicator that costs nothing: in COARSE the big number moves,
    // in the fine bands only the small one does.
    //
    // HERE AND NOT IN KnobDial, for the reason stated above readout(): three
    // things render a parameter's value, and a second interpolation beside
    // the first is how the hub and the patch detail's text rows come to
    // disagree about one number. Both halves are cut from readout()'s OWN
    // answer, so `whole + fraction` is the joined form by construction and
    // cannot drift from what a text context prints.
    function readoutWhole(value, lo, hi, display) {
        const joined = readout(value, lo, hi, display)
        const dot = joined.indexOf(".")
        return dot < 0 ? joined : joined.substring(0, dot)
    }

    // The fraction, DOT INCLUDED — `.31` — or "" when the reading carries no
    // decimal, so a `visible: text !== ""` lane empties exactly when
    // readout() would not have printed one.
    function readoutFraction(value, lo, hi, display) {
        const joined = readout(value, lo, hi, display)
        const dot = joined.indexOf(".")
        return dot < 0 ? "" : joined.substring(dot)
    }

    function readoutUnit(value, lo, hi, display) {
        if (!display || !display.unit)
            return ""
        return inKilo(scaled(value, lo, hi, display), display)
               ? "kHz" : display.unit
    }

    // ── A MIDI note number, as a name ────────────────────────────────────
    //
    // Here for the same reason `readout` is, and it arrived the same way:
    // `SeqPage.qml` had grown its own local copy for the looper's onset
    // list, and `VoiceNotes.qml` wanted the identical thing for the note
    // labels. Two copies of a note table is how the same key comes to read
    // `F#3` on one part of the panel and `Gb3` — or, far more likely, the
    // octave one out — on another.
    //
    // MIDDLE C IS C4, which is the octave convention the whole project
    // already uses: the voice axis runs C0 (12) to C8 (108), `VoiceLane.qml`
    // labels its ticks off that, and the vendor's own presets are written
    // against it. That is the `- 1` below, and it is the one thing in this
    // function anybody ever gets wrong.
    //
    // SHARPS, never flats. The instrument names no key signature and this
    // is a readout, not notation.
    readonly property var noteLetters: [
        "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"
    ]

    function noteName(note) {
        const n = Math.round(note)
        return noteLetters[((n % 12) + 12) % 12] + (Math.floor(n / 12) - 1)
    }

    // THE SAME NAME, SET RATHER THAN SPELLED — `F♯4` with the sharp raised
    // and smaller, for a `Text` in `Text.RichText`. Built on `noteName` above
    // so the table stays in one place and the two can only ever disagree
    // about typography.
    //
    // THE OWNER'S ASK, OFF THE PANEL: two note labels a semitone apart run
    // together when one of them is a sharp. The sharp is three glyphs against
    // the natural's two, and `#` carries as much ink as a letter, so `F#4 G4`
    // reads as one blob. Raised and smaller, the `#` reads as a MODIFIER on
    // the letter rather than as a third character — which is what it is — and
    // the two names separate.
    //
    // 0.82 OF THE NAME'S OWN SIZE, and the size is an ARGUMENT rather than
    // `sizeLabel` baked in: the caller draws at whatever size it draws at, and
    // a ratio follows it where a constant would quietly stop matching. At the
    // note labels' own 17px that is 14, which was chosen by looking: 11 and 12
    // read as an apostrophe, and at 13 the crossbars merge into a smudge. 14
    // is the smallest that is still legibly a sharp.
    //
    // RICH TEXT, NOT STYLED TEXT. `Text.StyledText` silently DROPS `<sup>` —
    // it is not in that format's tag subset — so the first attempt rendered
    // identically to plain and looked like a caching problem. It costs
    // nothing measurable: 12 voices republished with moving pressure are
    // 1.16 ms a publish with this and 1.29 ms with plain text, i.e. the same
    // within noise, because the cost is the model publish and the underlay's
    // gradients rather than a three-character document.
    //
    // PLAIN TEXT IS STILL THE DEFAULT and callers that are not drawing rich
    // text must keep asking `noteName` — `SeqPage.qml`'s onset list is one,
    // and a label handed markup it does not parse renders the angle brackets.
    readonly property real sharpScale: 0.82

    function noteMarkup(note, pixelSize) {
        const name = noteName(note)
        if (name.indexOf("#") < 0)
            return name
        const px = Math.round((pixelSize || sizeLabel) * sharpScale)
        return name.replace("#", '<span style="font-size:' + px
                            + 'px; vertical-align:super">#</span>')
    }

    // ── Which option a device value is SITTING ON ────────────────────────
    //
    // Here for the same reason `readout` is: three things read a segmented
    // control's value — the caliper, the option labels, and the patch
    // detail's text row — and it is `rows.Deriver.selected_option` in Python
    // as well. Four copies of `===` is how they come to disagree, and the
    // disagreement is invisible: the caliper on one option and the reading
    // naming another looks like a binding fault in whichever one you happen to
    // be reading.
    //
    // `-1` MEANS NO OPTION NAMES IT, and it is a real answer. An option's
    // `value` is what a tap WRITES; `matches` is the rest of what reading it
    // accepts — see `loader.Option` for why that is a list and not a shape
    // rule. Anything that turns -1 into 0 is the fault this exists to stop:
    // `mono_switch` at 1, 8, 60 or 64 bracketed "Off" while the switch was
    // engaged, silently, in 42 of the 133 factory presets that set it.
    function optionIndex(options, value) {
        for (let i = 0; i < options.length; ++i) {
            if (options[i].value === value)
                return i
            const also = options[i].matches
            if (also !== undefined && also.indexOf(value) >= 0)
                return i
        }
        return -1
    }
}
