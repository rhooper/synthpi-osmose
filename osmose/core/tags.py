################################################################################
# tags.py — Haken's preset tag vocabulary.
#
# A preset's `s_ConText` carries a `C=` list of two-letter codes: `abyss lands`
# is CL PA DA EC RV LY EV. On their own they are unreadable, and there are 93
# of them, so the browser needs both the expansion and the GROUPING — the codes
# fall into five sets that mean quite different things, and mixing them into
# one flat list of filters would be unusable.
#
# Transcribed from pachde-CHEM's src/em/preset-meta.cpp (MIT), and since
# CONFIRMED against the vendor's own two tables — `Data/components/CatsColl.txt`
# for the grouping and the names, `HakenMidi.h`'s SSL_Cat1_Cat91 for the
# category numbers. `scripts/check_tags_against_vendor.py` is that check
# and it re-runs in a second.
#
# CATEGORY is the one that reads as "what kind of instrument is this", so it is
# what the browser colours by. TYPE and CHARACTER are the useful filters.
# MATRIX and SETTING describe how a preset is BUILT rather than how it sounds,
# which is patch-design information rather than something you browse by.
################################################################################

# group -> [(code, name)], in Haken's own order.
GROUPS: dict[str, tuple[tuple[str, str], ...]] = {
    "Category": (
        ("CL", "Classic"),
        ("CV", "Control Voltage"),
        ("DO", "Drone"),
        ("KY", "Keyboard"),
        ("MD", "Midi"),
        ("OT", "Other"),
        ("PE", "Percussion"),
        ("PR", "Processor"),
        ("PT", "Tuned Percussion"),
        ("ST", "Strings"),
        ("UT", "Utility"),
        ("VO", "Vocal"),
        ("WI", "Winds"),
        ("ZZ", "(Unkown)"),
    ),
    "Type": (
        ("AT", "Atonal"),
        ("BA", "Bass"),
        ("BO", "Bowed"),
        ("BR", "Brass"),
        ("DP", "Demo Preset"),
        ("EP", "Electric Piano"),
        ("FL", "Flute"),
        ("LE", "Lead"),
        ("OR", "Organ"),
        ("PA", "Pad"),
        ("PL", "Plucked"),
        ("RD", "Double Reed"),
        ("RS", "Single Reed"),
        ("SU", "Struck"),
    ),
    "Character": (
        ("AC", "Acoustic"),
        ("AG", "Aggressive"),
        ("AI", "Airy"),
        ("AN", "Analog"),
        ("AR", "Arpeggio"),
        ("BG", "Big"),
        ("BI", "Bright"),
        ("CH", "Chords"),
        ("CN", "Clean"),
        ("DA", "Dark"),
        ("DI", "Digital"),
        ("DT", "Distorted"),
        ("DY", "Dry"),
        ("EC", "Echo"),
        ("EL", "Electric"),
        ("EN", "Ensemble"),
        ("EV", "Evolving"),
        ("FM", "FM"),
        ("HY", "Hybrid"),
        ("IC", "Icy"),
        ("IN", "Intimate"),
        ("LF", "Lo-fi"),
        ("LP", "Looping"),
        ("LY", "Layered"),
        ("MO", "Morphing"),
        ("MT", "Metallic"),
        ("NA", "Nature"),
        ("NO", "Noise"),
        ("RN", "Random"),
        ("RV", "Reverberant"),
        ("SD", "Sound Design"),
        ("SE", "Stereo"),
        ("SH", "Shaking"),
        ("SI", "Simple"),
        ("SO", "Soft"),
        ("SR", "Strumming"),
        ("SY", "Synthetic"),
        ("WA", "Warm"),
        ("WO", "Woody"),
    ),
    "Matrix": (
        ("AD", "Additive"),
        ("BB", "BiqBank"),
        ("BH", "BiqGraph"),
        ("BM", "BiqMouth"),
        ("CM", "Cutoff Mod"),
        ("DF", "Formula Delay"),
        ("DM", "Micro Delay"),
        ("DS", "Sum Delay"),
        ("DV", "Voice Delay"),
        ("HM", "HarMan"),
        ("KI", "Kinetic"),
        ("MM", "ModMan"),
        ("OJ", "Osc Jenny"),
        ("OP", "Osc Phase"),
        ("OS", "Osc DSF"),
        ("SB", "SineBank"),
        ("SS", "SineSpray"),
        ("WB", "WaveBank"),
    ),
    "Setting": (
        ("C1", "Channel 1"),
        ("EM", "External Midi Clock"),
        ("MI", "Mono Interval"),
        ("PO", "Portamento"),
        ("RO", "Rounding"),
        ("SP", "Split Voice"),
        ("SV", "Single Voice"),
        ("TA", "Touch Area"),
    ),
    # ── Codes Haken never defined, and the instrument uses anyway ─────────
    #
    # THESE ARE REAL, AND THAT IS THE FINDING. Four codes in the library
    # appear in NEITHER vendor table — not CatsColl.txt, not SSL_Cat1_Cat91 —
    # and the obvious reading was that they are decode faults: a dropped byte,
    # an author's name leaking out of `A=` into the `C=` list. They are not.
    # Every one of them is in Haken's OWN shipped Osmose factory presets,
    # byte-for-byte, in `ref/Haken Editor 1052/HE/Firmware/SysPresets/Osmose/`:
    #
    #     OG  13 of 529 factory files   17 library rows
    #     TO   9 of 529                 10
    #     SC   2 of 529                  2
    #     BF   1 of 529 (`pad awan`)     1
    #
    # So they are an Expressive E extension to the EaganMatrix vocabulary that
    # Haken's tables were never updated for, and the library agrees with the
    # vendor on all four. `check_tags_against_vendor.py --corpus` is the check,
    # and it needs no instrument.
    #
    # WHAT THEY MEAN IS NOT KNOWN AND IS NOT GUESSED AT. The names are the
    # codes themselves, which is what `expand()` already did for them; what
    # changes is that they are now RECORDED as vendor vocabulary rather than
    # left in the "Unrecognised" bucket beside genuine corruption.
    #
    # THE GROUP IS NOT KNOWN EITHER, so it is not claimed. The obvious guess is
    # Character — in all 29 library rows the code sits among Character codes,
    # after a Category and a Type — but the `C=` list is NOT in the vendor's own
    # CatsColl order (only 289 of 529 factory presets are sorted by it), so
    # position proves nothing. A sixth group states what IS known: these came
    # from the Osmose's own preset set and from nowhere Haken documents.
    #
    # NOT FILTERABLE, for the same reason Matrix and Setting are not: the
    # browser offers three menus and `showFilteredBy` refuses anything without
    # one, so a filter set from here could not be seen or taken off again. If
    # the meanings are ever established, moving these into Character is one
    # line here and one in `gen_hues.py`.
    "Extension": (
        ("BF", "BF"),
        ("OG", "OG"),
        ("SC", "SC"),
        ("TO", "TO"),
    ),
}


# Flattened, for expanding a code without knowing its group.
NAMES: dict[str, str] = {code: name
                         for items in GROUPS.values() for code, name in items}
GROUP_OF: dict[str, str] = {code: group
                            for group, items in GROUPS.items() for code, _ in items}

# What the browser offers as filters, in the order it shows them. Matrix and
# Setting are deliberately absent: they say how a preset is built, not how it
# sounds, so they do not help you find one.
FILTER_GROUPS = ("Category", "Type", "Character")

# What the patch detail shows, which is ALL of them. The argument that keeps
# Matrix and Setting out of the browser is exactly the argument for putting
# them here: there you are asking which preset to load, and construction does
# not narrow that down; here you have already loaded one and are asking what it
# is made of, which is the only question those two answer.
DETAIL_GROUPS = tuple(GROUPS)

# A group is laid out two names to a row when its longest name is short enough
# to survive half a column. Measured against the real library rather than
# guessed: at one name per row a preset with nine Character codes needs more
# height than the panel has, and at two per row the widest Character name
# ("Sound Design", 12) still fits while "External Midi Clock" (19, a Setting)
# plainly would not. Longest-name-per-group decides it, so adding a code to
# Haken's table re-decides it automatically.
_TWO_UP_LIMIT = 12


# Colour is NOT assigned here any more. Every code owns an entry in Theme's
# generated `tagHue` table (scripts/gen_hues.py), keyed by the code
# itself, so QML colours a tag from its code and Python only has to pass the
# code through. The old scheme — a slot in a shared nine-hue palette by
# position within the group — made a Type and a Character collide onto one
# colour whenever their positions matched, and it was only ever applied to
# some of the places a tag shows.


def expand(code: str) -> str:
    """`CL` -> `Classic`. Unknown codes come back unchanged rather than blank,
    because a code we cannot expand is still better than nothing."""
    return NAMES.get(code, code)


def columns_for(group: str) -> int:
    """How many names of this group fit side by side. See _TWO_UP_LIMIT."""
    items = GROUPS.get(group)
    if not items:
        return 1
    return 2 if max(len(name) for _, name in items) <= _TWO_UP_LIMIT else 1


def grouped(codes) -> list[dict]:
    """A preset's codes, expanded and gathered into Haken's five groups.

    Groups come back in Haken's own order and empty ones are dropped, so the
    caller renders whatever the preset happens to carry rather than five
    headings with nothing under three of them.

    Codes we cannot expand are NOT discarded. The library really does contain
    some, and a detail view whose whole job is to say what is known about a
    patch must not quietly drop the part it does not understand.

    Three now rather than four families, because the corpus split them. `BF`,
    `OG`, `SC` and `TO` turned out to be in Haken's own factory files and have
    a group of their own above. What is left in "Unrecognised" is:

      * `FG.Bonneau` on `opeal` — and it is the VENDOR'S text, not a leak we
        introduced. `opeal.mid` ships `C=CL_FG.Bonneau\\nG.Bonneau`, with the
        credit run into the tag list and the `A=` gone, and the Osmose
        transmits the control text unaltered. Repairing the row would put it
        back the moment the preset is next recalled.
      * `N` on `mascade` and `A` on `synky` — one character each, and both
        presets are among the 81 the factory corpus does NOT contain, so
        nothing offline can settle them. `synky` is read TWICE in the library
        and the two disagree: the placed row says `CL KY A AN`, its addressless
        twin `CL KY AN`. Suggestive of a transient capture fault and not proof
        of one, which is why the code is still shown.

    Each group also says whether the BROWSER can filter by it, because the
    patch detail's tag names are tap targets that open the browser on that
    tag. Matrix and Setting are shown here and nowhere else, so a filter set
    from one of them would have no menu in the browser to display it or take
    it off again — a tap that leads somewhere you cannot leave. The flag is
    computed here rather than in QML for the same reason the expansions are:
    FILTER_GROUPS is this module's fact.
    """
    codes = list(codes or [])
    out = []
    for group in DETAIL_GROUPS:
        members = [c for c in codes if GROUP_OF.get(c) == group]
        if members:
            out.append({"group": group, "columns": columns_for(group),
                        "filterable": group in FILTER_GROUPS,
                        "tags": [{"code": c, "name": expand(c)}
                                 for c in members]})
    unknown = [c for c in codes if c not in GROUP_OF]
    if unknown:
        out.append({"group": "Unrecognised", "columns": 1,
                    # A code Haken never defined matches nothing in the
                    # library either, so browsing by it would come back empty.
                    "filterable": False,
                    "tags": [{"code": c, "name": c} for c in unknown]})
    return out


def category_of(tags) -> str:
    """The one Category code among a preset's tags, or "" if it has none.

    Presets carry several tags but at most one Category, which is what makes it
    usable as the colour axis.
    """
    for tag in tags or ():
        if GROUP_OF.get(tag) == "Category":
            return tag
    return ""
