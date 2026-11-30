#!/usr/bin/env python3
"""Generate every colour table in Theme.qml.

Usage:
    python3 scripts/gen_hues.py            # print the QML tables
    python3 scripts/gen_hues.py --check    # verify Theme.qml matches

Colour on this surface is GENERATED, not picked. Every hue is one OKLCH sample
at a fixed lightness and chroma, because OKLCH's L channel is perceptually
linear — a dozen hues at L=0.63 genuinely look equally bright, which HSL
cannot do. Hand-editing a hex value breaks that silently: nothing errors, one
colour just quietly shouts louder than its neighbours.

So every colour table in Theme.qml is OUTPUT. This file owns five:

  hueRest / hueHeld / hueProvisional — the control categories (plus the
      macro-only families below), keyed by what a control MEANS.
  palette — the nine-hue list the matrix view colours its blocks by.
  pageHue — which of those nine each tab owns.
  tagHue — one colour for every Haken preset-tag code, keyed by the
      two-letter code itself, so a tag looks the same in the browser, the
      filter menus, the preset panel and the patch detail.
  statusHue — the three SIGNAL colours (live, busy, absent), which are the
      one thing on the surface that is not an identity.

The gamut mapping is a per-channel clamp in LINEAR light, which is what the
original nine were built with — `held` at C=0.170 is outside sRGB for most
hues, and clamping is what gives it its punch. Reproduces every value that was
deployed before this file owned it — the 39 category-state entries and the
nine-wheel — so it remains a description of the existing system, extended.
`--check` is the proof, and tests/test_design.py runs it.

Created 2026-07-28.
"""

import argparse
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# ONE FILE, AND IT IS STILL A LIST. Left as a list because the shape is the
# point: if a second surface is ever copied out again, the thing to change is
# this literal and nothing else — checking only one file risks the two
# drifting apart in COLOUR silently, which nothing on the panel reports.
THEMES = [
    ROOT / "osmose/qt/qml/Osmose/Theme.qml",
]
THEME = THEMES[-1]              # what the printed tables are formatted against

sys.path.insert(0, str(ROOT))

from osmose.core import tags  # noqa: E402  (needs ROOT on the path)

# ── The category wheel ───────────────────────────────────────────────────────
# Twelve categories, ordered warm to cool and spaced EVENLY from `macro` at 32
# (the coral this surface has always used for the always-visible macro ribbon)
# to `routing` at 348. That leaves the one wider gap where the wheel wraps,
# which is deliberate: macro shares the screen with every other category, so it
# wants the most room around it.
#
# The ORDER is not arbitrary either. Which categories may sit side by side in a
# row is fixed by osmose.yaml, and this arrangement was chosen so that no two
# adjacent controls anywhere on the surface are closer than 57 degrees apart —
# the tightest pairs are the FX row's routing/mix and time/depth. Reordering
# these names without re-checking that is how two neighbouring knobs end up the
# same colour.
CATEGORIES = [
    "macro",      # preset performance macros
    "character",  # drive, noise, diffusion — what gives it its texture
    "level",      # gain staging
    "dynamics",   # the compression law: threshold, ratio
    "filter",     # LPF, HPF, the EQ crossover — where a band edge sits
    "depth",      # amount, feedback, modulation
    "envelope",   # attack, damping, decay — anything with a time SHAPE
    "time",       # predelay, rate, delay time — anything measured in time
    "tone",       # which end of the spectrum is favoured, i.e. EQ tilt
    "mix",        # wet/dry blends
    "pitch",      # bend range
    "routing",    # mode and assignment selectors
]

FIRST_HUE, LAST_HUE = 32, 348

# Families that exist only for MACRO knobs, whose meaning comes from the
# device-supplied name (device/macro_meaning.py) rather than from osmose.yaml —
# the loader's VALID_CATEGORIES deliberately does not know them. They sit at
# EXPLICIT hues instead of joining the evenly-spaced twelve, because inserting
# a thirteenth into the run above would shift every deployed hue and demand a
# fresh search of the side-by-side constraint.
#
# `shaping` sits at 10, the middle of the wheel's wrap gap. Measured over the
# 592-preset library it co-occurs most with tone (225 presets), depth (187)
# and character (152), and the wrap gap is the one spot at least 22 degrees
# from everything. Its nearest neighbour is the coral fallback itself, and
# only 10% of presets show both a shaping macro and an unrecognised one — the
# held states (C 0.170) separate clearly even then.
EXTRA_CATEGORIES = {
    "shaping": 10,   # body, structure, waveform — what the sound is built of
}

# rest / held / provisional, as (lightness, chroma). See Theme.qml: hue means
# identity, chroma means state.
STATES = {
    "hueRest":        (0.63, 0.085),
    "hueHeld":        (0.75, 0.170),
    "hueProvisional": (0.55, 0.020),
}

# ── Derived categories ───────────────────────────────────────────────────────
# A category that is a VARIANT of another rather than a thirteenth identity:
# same hue, a stated lightness lift, in every state table. `tone_prime` is the
# EaganMatrix's second formula bank (A'..V', firmware 10.30 — the vendor's own
# archive format predates it, which is how real the distinction is): it has to
# read as the formula family at a glance and as a different bank on
# inspection, which is exactly what a lift at identical hue and chroma does.
# HUE MEANS IDENTITY on this surface and the prime bank is not a new identity.
DERIVED_CATEGORIES = {
    # name          parent   lightness lift
    "tone_prime": ("tone",   0.06),
}

# ── The formula letter ramp ──────────────────────────────────────────────────
# "Give slightly different colors to every letter and prime and sync that to
# the global palette" (the owner, 2026-08-03). Twenty-two hues across a
# 26-degree arc CENTRED ON TONE'S OWN HUE — inside the category wheel's 28.7°
# spacing, so the whole ramp stays nearer to tone than to either neighbour and
# every letter still reads as the formula family first. HUE CARRIES THE
# LETTER (A at the low end, V at the high), LIGHTNESS CARRIES THE BANK — the
# prime bank is the same arc lifted by `tone_prime`'s own step, so the family
# colour and the ramp agree about what a prime is. At ~1.24° a letter,
# neighbours are deliberately NOT tellable apart — "slightly" is the whole
# constraint; the ramp gives a letter a position, not a badge.
FORMULA_ARC = 26
FORMULA_BANK = 22


def formula_hues() -> list[float]:
    centre = hues()["tone"]
    step = FORMULA_ARC / (FORMULA_BANK - 1)
    return [centre - FORMULA_ARC / 2 + i * step for i in range(FORMULA_BANK)]


def formula_table(state: str) -> list[str]:
    """44 entries, indexed `ccMatVal - 1`: A..V then A'..V'."""
    lightness, chroma = STATES[state]
    _, lift = DERIVED_CATEGORIES["tone_prime"]
    out = [oklch_to_hex(lightness, chroma, h) for h in formula_hues()]
    out += [oklch_to_hex(lightness + lift, chroma, h) for h in formula_hues()]
    return out

# ── The status signals ───────────────────────────────────────────────────────
# Three colours that are not IDENTITIES but SIGNALS: is the instrument
# answering, is data on its way, is there nothing there. Everything else on
# this surface is deliberately quiet so that twelve meanings can share a screen
# without any one of them shouting; these three have the opposite job, and they
# get their own band for it.
#
# It is the one place chroma goes past `held` (0.170), and that is a functional
# requirement rather than a flourish. The dot is 9px, in the corner of the eye,
# read from across a synthesizer: at the rest band's C 0.085 green and red are
# two browns, and at the held band's L 0.75 sRGB cannot hold hue 27 at all, so
# the red clamps towards salmon — which reads as "fine". A red that reads as
# fine is worse than no red.
#
# L 0.65 C 0.21 is the compromise that survives the clamp for the two DOTS:
# #00AE2A and #F54842, unmistakably green and red. `busy` no longer shares it —
# see below.

# The names say what is actually known, not what would be convenient to claim.
# The Osmose never answers the editor handshake other EaganMatrix devices do,
# so there is no such thing as "connected" here: there is its CC 117 DSP ping,
# heard or not heard. `live` and `absent` are that distinction; `busy` is a
# config dump on its way.
#
# Each carries its OWN lightness and chroma, and `busy` is the reason. The
# other two are 9px dots read out of the corner of the eye, where L 0.65 at
# high chroma is exactly right. `busy` is now rendered as TEXT as well — the
# reading indicator, which pulses and is deliberately the loudest thing on an
# otherwise quiet panel — and text needs more lightness than a dot to be read
# at a glance. It also has to be YELLOW, and sRGB simply cannot hold a bright
# yellow at 0.65: hue 95 comes out #C08300, a dark gold. Yellow's natural
# lightness is up around 0.86, so that is where it goes.
#
# This is a real exception to the equal-lightness rule the rest of the file
# exists to enforce, and it is deliberate: the rule is there so no signal
# shouts louder than another among peers, and this one is MEANT to shout. It is
# transient, it means "what you are looking at is not current yet", and it
# stops on its own.
STATUS_HUES = {
    # name        hue     L      C
    "live":     (145,   0.65,  0.21),   # the DSP ping has been heard recently
    "busy":     ( 95,   0.86,  0.19),   # a dump is in flight — see above
    "absent":   ( 27,   0.65,  0.21),   # nothing has been heard
}

# ── The voice colours ────────────────────────────────────────────────────────
# The keyboard visualisation's rule (VoiceLane + VoiceUnderlay, through
# `Theme.voiceColour`): the BASE hue says which octave of the axis a note is
# in, and PRESSURE blends it toward one orange. Nine entries — the axis is
# C0..C8 (the measured keybed plus two octave-shifts each side, fixed),
# eight whole octaves plus the top C, and `models/voices.py` clamps its `octave`
# role to this table's length (a test holds the two counts together).
#
# The octave arc is deliberately COOL-TO-GREEN — magenta-purple at C0 rising
# to yellow-green at C8 — and stops short of orange, so that warmth on this
# surface's voices can mean exactly one thing: how hard the note is being
# pressed. Nine distinguishable hues is a harder ask than the five the
# keybed axis needed: the steps are ~25.5 degrees over the SAME arc the
# seven-entry table used (34-degree steps), which still tells NEIGHBOURS
# apart beside each other, and notes two octaves apart are unmistakable — the
# honest limit to state is that C3-vs-C4 is read mostly from POSITION, with
# the hue confirming rather than carrying it. The nearest arc end to the hot
# orange (hue 55) is 53 degrees away at rest.
#
# The band is `hueHeld`'s (L 0.75, C 0.170): these are lit elements, like a
# held control. The hot orange carries MORE chroma at the same lightness —
# pressure is a STATE, and state on this surface is chroma, exactly the
# rest/held distinction the category tables already make.
VOICE_HUES = (312, 287, 261, 236, 210, 185, 159, 134, 108)   # C0 magenta ... C8 green
VOICE_BAND = (0.75, 0.170)
VOICE_HOT = (55, 0.75, 0.210)             # orange: same L, chroma says state

# ── The nine-hue wheel ───────────────────────────────────────────────────────
# A separate axis with its own count and spacing: `palette` (the matrix view's
# block colours) and `pageHue` (which colour each tab owns) both draw on it.
# The positions are NOT the even 32..348 run the categories use — they are the
# hues recovered by INVERTING the deployed hex values, kept exactly so this
# file reproduces what was already on the panel rather than nudging it.
NINE_HUES = (32, 70, 108, 148, 190, 232, 272, 310, 348)

# Which of the nine each tab owns, by wheel slot. The assignment predates this
# file owning the table; it is recorded here rather than rederived.
#
# SLOT 7 IS UNCLAIMED AS OF 2026-08-06: `voice` owned it, and the page was
# folded into `playing` (which keeps its own slot 2) rather than deleted and
# re-created — `bend_range` and `preserve_bend` still exist, on a different
# tab, so nothing about their MEANING changed and the wheel is not
# re-derived just because a page merged. Slot 7 is free for whatever page
# claims it next, the same way SEQ found the category wheel's `envelope`
# hue rather than forcing a re-space of this one.
PAGES = {
    "macros": 0, "fx": 3, "eq": 5, "output": 1,
    "assign": 8, "playing": 2, "arp": 4, "presets": 6,
}

# SEQ EXCEEDS THE NINE-SLOT WHEEL, and did so from the day it was added — at
# the time every slot was owned, and re-spacing NINE_HUES to fit a tenth would
# move every deployed page colour by a few degrees, which is exactly the kind
# of hand-nudge this generator exists to make impossible. So SEQ borrows the
# CATEGORY wheel's own "envelope" hue (204°) instead of a NINE_HUES slot, at
# the Category tag band's own lightness/chroma so it sits at the same visual
# weight as the nine it joins — `docs/superpowers/specs/
# 2026-08-05-looper-sequencer-design.md`'s UI sketch names this explicitly
# (204°, `#3F98A1`, "unused by any of the nine shipped pages' Theme.pageHue
# table, and apt: editing a note's curve over its own duration is what an
# envelope is") and `page_table()` below reproduces it rather than
# hand-copying the hex value the sketch quotes.
#
# SLOT 7 FREED UP 2026-08-06 (the Voice/Playing merge, see PAGES's own
# comment) AND SEQ DOES NOT CLAIM IT. Moving SEQ onto the wheel now would be
# the identical hand-nudge the paragraph above refuses — SEQ's colour is
# already deployed at 204°, and reclaiming a freed slot is still a page
# changing colour with nobody having asked for that. The slot stays open for
# whatever page is next to actually need a NINE_HUES entry.
#
# `points` JOINS THE SAME WAY, 2026-08-06's global-nav promotion
# (docs/superpowers/specs/archive/2026-08-06-global-nav-design.md §3.1): the grid
# already wears `"shaping"` inside the old modal (`PatchDetail.qml`'s
# `viewChoices`, "what the sound is built of," which is exactly what a
# patch point is) so the newly-promoted tab reuses that category hue rather
# than claiming slot 7 — the SAME argument SEQ's own comment makes, applied
# to the category wheel instead of the hue that happened to be free.
EXTRA_PAGES = {"seq": "envelope", "points": "shaping"}

# ── The tag bands ────────────────────────────────────────────────────────────
# One colour per Haken tag code, all 93 of them. Ninety-three distinguishable
# colours do not exist at arm's length, so the table carries a coarser truth
# first and the finer one second:
#
#   LIGHTNESS says which GROUP a tag is in. Category keeps the weight the
#   browser's spines already have; Type sits a band lighter; Character a band
#   deeper and quieter. A Type and a Character side by side on a browser row
#   therefore differ even when their hues happen to land close — which is the
#   collision the old scheme had, one shared nine-slot palette indexed by each
#   group from zero.
#
#   HUE says which TAG it is, spread across the same 32..348 arc as everything
#   else on the surface.
#
# Matrix and Setting codes are DRAINED — near-zero chroma, the same statement
# the category tables make about tier-B controls — because they describe how a
# preset is BUILT rather than how it sounds, and a colour that means nothing
# musical should not look as if it does. The non-instrument Category codes
# (Utility, Other, Midi, Control Voltage, Unknown) and Type's "Demo Preset"
# get the same treatment: grey here is a statement, not an absence.
TAG_BANDS = {
    "Category":  (0.63, 0.085),
    "Type":      (0.70, 0.105),
    "Character": (0.56, 0.070),
}
DRAINED_BAND = (0.55, 0.012)
DRAINED_HUE = 61          # one warm grey; hue is invisible at this chroma
DRAINED_CODES = {"CV", "MD", "OT", "UT", "ZZ", "DP"}

# Category's chromatic codes keep the deployed nine-wheel positions exactly —
# these are the spine colours the browser has always used, moved into a
# generated table rather than re-picked.
CATEGORY_ORDER = ("CL", "KY", "ST", "WI", "VO", "PT", "PE", "DO", "PR")

# Type and Character are ORDERED BY SEARCH, not alphabet: tags that co-occur
# on real presets should sit far apart in hue, and Haken's own order puts
# Acoustic next to Aggressive. Annealed against the 592-preset library's
# co-occurrence counts (2026-07-28): every co-occurring Type pair now sits at
# least 60 degrees apart, and Character's heaviest pairs (Analog+Simple, 37
# presets; Acoustic+Shaking and Acoustic+Metallic, 30 each) land 85+ degrees
# apart. Reordering these without re-running that search is how two tags on
# one preset end up twins.
TYPE_ORDER = ("SU", "BA", "BO", "AT", "LE", "FL", "EP",
              "PA", "RS", "PL", "BR", "RD", "OR")
CHARACTER_ORDER = ("AN", "DI", "AC", "EV", "HY", "RN", "CH", "SD", "CN", "DT",
                   "AR", "EN", "EC", "NA", "FM", "WA", "IN", "MO", "LF", "RV",
                   "BI", "WO", "DA", "LP", "SH", "DY", "IC", "BG", "AI", "SE",
                   "SR", "EL", "LY", "SI", "AG", "MT", "SY", "SO", "NO")


def hues() -> dict[str, int]:
    step = (LAST_HUE - FIRST_HUE) / (len(CATEGORIES) - 1)
    out = {name: round(FIRST_HUE + i * step) for i, name in enumerate(CATEGORIES)}
    out.update(EXTRA_CATEGORIES)
    return out


def oklch_to_hex(lightness: float, chroma: float, hue_deg: float) -> str:
    """One OKLCH sample as an sRGB hex triple, clamped per channel."""
    h = math.radians(hue_deg)
    a, b = chroma * math.cos(h), chroma * math.sin(h)
    # OKLab -> LMS' -> LMS, Björn Ottosson's matrices.
    l_ = lightness + 0.3963377774 * a + 0.2158037573 * b
    m_ = lightness - 0.1055613458 * a - 0.0638541728 * b
    s_ = lightness - 0.0894841775 * a - 1.2914855480 * b
    # `l`, `m`, `s` are Ottosson's own names for the LMS cone responses,
    # which is why E741's objection to `l` is overruled here.
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3  # noqa: E741
    linear = (
        +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    )
    return "#" + "".join(f"{round(_encode(c) * 255):02X}" for c in linear)


def _encode(v: float) -> float:
    v = max(0.0, min(1.0, v))
    return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def table(state: str) -> dict[str, str]:
    lightness, chroma = STATES[state]
    out = {name: oklch_to_hex(lightness, chroma, hue)
           for name, hue in hues().items()}
    for name, (parent, lift) in DERIVED_CATEGORIES.items():
        out[name] = oklch_to_hex(lightness + lift, chroma, hues()[parent])
    return out


def _hue_of(name: str) -> int:
    """The hue behind a table entry, derived categories included — for the
    emitted comment column."""
    if name in DERIVED_CATEGORIES:
        return hues()[DERIVED_CATEGORIES[name][0]]
    return hues()[name]


def palette() -> list[str]:
    lightness, chroma = TAG_BANDS["Category"]
    return [oklch_to_hex(lightness, chroma, hue) for hue in NINE_HUES]


def page_table() -> dict[str, str]:
    nine = palette()
    out = {page: nine[slot] for page, slot in PAGES.items()}
    lightness, chroma = TAG_BANDS["Category"]
    out.update({page: oklch_to_hex(lightness, chroma, hues()[category])
               for page, category in EXTRA_PAGES.items()})
    return out


def status_table() -> dict[str, str]:
    return {name: oklch_to_hex(lightness, chroma, hue)
            for name, (hue, lightness, chroma) in STATUS_HUES.items()}


def voice_table() -> list[str]:
    lightness, chroma = VOICE_BAND
    return [oklch_to_hex(lightness, chroma, hue) for hue in VOICE_HUES]


def voice_hot() -> str:
    hue, lightness, chroma = VOICE_HOT
    return oklch_to_hex(lightness, chroma, hue)


def _arc(count: int) -> list[int]:
    """`count` hues spread evenly over the same 32..348 arc as everything else."""
    if count == 1:
        return [FIRST_HUE]
    step = (LAST_HUE - FIRST_HUE) / (count - 1)
    return [round(FIRST_HUE + i * step) for i in range(count)]


def tag_hues() -> dict[str, tuple[float, float, float]]:
    """code -> (lightness, chroma, hue) for every code Haken defines."""
    out: dict[str, tuple[float, float, float]] = {}
    for code, hue in zip(CATEGORY_ORDER, NINE_HUES):
        out[code] = (*TAG_BANDS["Category"], hue)
    for group, order in (("Type", TYPE_ORDER), ("Character", CHARACTER_ORDER)):
        lightness, chroma = TAG_BANDS[group]
        for code, hue in zip(order, _arc(len(order))):
            out[code] = (lightness, chroma, hue)
    drained = (*DRAINED_BAND, DRAINED_HUE)
    for code in DRAINED_CODES:
        out[code] = drained
    # Extension is drained for a DIFFERENT reason from Matrix and Setting, and
    # the reason matters: those two describe how a preset is built, and a hue
    # that means nothing musical should not look as if it does. These four are
    # codes whose MEANING is unknown — real vendor vocabulary, absent from both
    # of Haken's tables — so a hue would claim a place on the wheel that
    # nothing has earned. Grey is the honest colour for "we know this is a tag
    # and not what it says". It also keeps CHARACTER_ORDER alone: that arc was
    # annealed against the library's co-occurrence counts, and inserting three
    # codes into it would re-space all thirty-nine.
    for group in ("Matrix", "Setting", "Extension"):
        for code, _ in tags.GROUPS[group]:
            out[code] = drained

    # Every code Haken defines, no more and no fewer — a code missed here
    # would render in the unknown-tag fallback and read as unrecognised.
    covered, defined = set(out), set(tags.NAMES)
    assert covered == defined, f"tag wheel out of step: {covered ^ defined}"
    return out


def tag_table() -> dict[str, str]:
    return {code: oklch_to_hex(*lch) for code, lch in tag_hues().items()}


# ── Emission ─────────────────────────────────────────────────────────────────

def as_qml(state: str) -> str:
    """The table as it appears in Theme.qml, one category per line with its hue."""
    rows = list(table(state).items())
    width = max(len(n) for n, _ in rows) + 3
    lines = [f"    readonly property var {state}: ({{"]
    for i, (name, colour) in enumerate(rows):
        value = f'"{colour}"' + ("," if i < len(rows) - 1 else "")
        key = f'"{name}":'
        lines.append(f'        {key:<{width}} {value:<11}   // {_hue_of(name):3}')
    lines.append("    })")
    return "\n".join(lines)


def as_qml_formulas() -> str:
    lines = []
    for state, name in (("hueRest", "formulaRest"), ("hueHeld", "formulaHeld")):
        entries = formula_table(state)
        lines.append(f"    readonly property var {name}: [")
        for i in range(0, len(entries), 5):
            row = ", ".join(f'"{c}"' for c in entries[i:i + 5])
            tail = "," if i + 5 < len(entries) else ""
            lines.append(f"        {row}{tail}")
        lines.append("    ]")
    return "\n".join(lines)


def as_qml_palette() -> str:
    nine = palette()
    return "\n".join([
        "    readonly property var palette: [",
        "        " + ", ".join(f'"{c}"' for c in nine[:5]) + ",",
        "        " + ", ".join(f'"{c}"' for c in nine[5:]),
        "    ]",
    ])


def as_qml_pages() -> str:
    rows = list(page_table().items())
    lines = ["    readonly property var pageHue: ({"]
    for i, (page, colour) in enumerate(rows):
        value = f'"{colour}"' + ("," if i < len(rows) - 1 else "")
        key = f'"{page}":'
        lines.append(f"        {key:<11} {value}")
    lines.append("    })")
    return "\n".join(lines)


def as_qml_status() -> str:
    rows = list(status_table().items())
    lines = ["    readonly property var statusHue: ({"]
    for i, (name, colour) in enumerate(rows):
        value = f'"{colour}"' + ("," if i < len(rows) - 1 else "")
        key = f'"{name}":'
        lines.append(f"        {key:<10} {value:<11}   // {STATUS_HUES[name][0]:3}")
    lines.append("    })")
    return "\n".join(lines)


def as_qml_voices() -> str:
    five = voice_table()
    return "\n".join([
        "    readonly property var voiceHue: [",
        "        " + ", ".join(f'"{c}"' for c in five),
        "    ]",
        f'    readonly property color voiceHot: "{voice_hot()}"',
    ])


def as_qml_tags() -> str:
    colours, lch = tag_table(), tag_hues()
    lines = ["    readonly property var tagHue: ({"]
    groups = list(tags.GROUPS.items())
    for group, items in groups:
        lightness, chroma = TAG_BANDS.get(group, DRAINED_BAND)
        lines.append(f"        // {group} — L {lightness:.2f} C {chroma:.3f}")
        for j, (code, name) in enumerate(items):
            terminal = (group, j) == (groups[-1][0], len(items) - 1)
            value = f'"{colours[code]}"' + ("" if terminal else ",")
            note = ("drained" if lch[code][:2] == DRAINED_BAND
                    else f"{lch[code][2]:3}")
            lines.append(f'        "{code}": {value:<11}   // {note:>7}  {name}')
        if group != groups[-1][0]:
            lines.append("")
    lines.append("    })")
    return "\n".join(lines)


# ── Verification ─────────────────────────────────────────────────────────────

def _mismatch(name: str, found, want, where="Theme.qml") -> None:
    print(f"{where}: {name} does not match the generator", file=sys.stderr)
    if isinstance(want, dict):
        for key in sorted(set(found) | set(want)):
            if found.get(key) != want.get(key):
                print(f"    {key}: {found.get(key)} != {want.get(key)}",
                      file=sys.stderr)
    else:
        print(f"    {found} != {want}", file=sys.stderr)


def check() -> int:
    """Fail loudly if either Theme.qml has drifted from what this file makes."""
    return sum(check_one(path) for path in THEMES)


def check_one(path: Path) -> int:
    where = path.relative_to(ROOT)
    if not path.is_file():
        print(f"{where}: not there", file=sys.stderr)
        return 1
    text = path.read_text()
    bad = 0

    maps = {state: table(state) for state in STATES}
    maps["pageHue"] = page_table()
    maps["tagHue"] = tag_table()
    maps["statusHue"] = status_table()
    for name, want in maps.items():
        body = re.search(rf"property var {name}: \(\{{(.*?)\}}\)", text, re.DOTALL)
        if not body:
            print(f"{where}: {name}: not found", file=sys.stderr)
            bad += 1
            continue
        # Underscore admitted for `tone_prime` — a key the old class would
        # silently DROP from `found`, failing the comparison with a message
        # that reads as a missing entry rather than as a regex.
        found = dict(re.findall(r'"([A-Za-z0-9_]+)":\s*"(#[0-9A-Fa-f]{6})"',
                                body.group(1)))
        if found != want:
            _mismatch(name, found, want, where)
            bad += 1

    for name, want_list in (("palette", palette()), ("voiceHue", voice_table()),
                            ("formulaRest", formula_table("hueRest")),
                            ("formulaHeld", formula_table("hueHeld"))):
        body = re.search(rf"property var {name}: \[(.*?)\]", text, re.DOTALL)
        if not body:
            print(f"{where}: {name}: not found", file=sys.stderr)
            bad += 1
            continue
        found_list = re.findall(r'"(#[0-9A-Fa-f]{6})"', body.group(1))
        if found_list != want_list:
            _mismatch(name, found_list, want_list, where)
            bad += 1

    hot = re.search(r'property color voiceHot: "(#[0-9A-Fa-f]{6})"', text)
    if not hot:
        print(f"{where}: voiceHot: not found", file=sys.stderr)
        bad += 1
    elif hot.group(1) != voice_hot():
        _mismatch("voiceHot", hot.group(1), voice_hot(), where)
        bad += 1
    return bad


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="compare against Theme.qml instead of printing")
    args = parser.parse_args()
    if args.check:
        return 1 if check() else 0
    for state in STATES:
        print(as_qml(state))
        print()
    print(as_qml_palette())
    print()
    print(as_qml_pages())
    print()
    print(as_qml_status())
    print()
    print(as_qml_voices())
    print()
    print(as_qml_formulas())
    print()
    print(as_qml_tags())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
