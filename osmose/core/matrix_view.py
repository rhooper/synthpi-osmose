################################################################################
# matrix_view.py — the EaganMatrix's own configuration, arranged to be read.
#
# A config dump carries the matrix as ~72 bare (id, value) pairs.
# `midi/matrix_names.py` names them; this decides what order they go in, what
# a number MEANS where the digit alone says nothing, and how the result is
# packed into the columns the detail view has.
#
# NEVER THE FORMULA STREAM, as of 2026-08-09 — it used to carry its own
# unattributed FORMULA block (whatever `Dump.formula`'s cursor last touched),
# removed at the owner's own request ("the config page should have
# everything that is reachable via grid/formulas removed"): the grid's own
# point band and the standalone FORMULAS editor both already show a
# formula's own settings, properly attributed and properly decoded, which
# this block never was. See `columns_from`'s own comment for the account.
#
# WHY THE PACKING IS DONE HERE AND NOT IN QML. Seventy-two rows have to land in
# a band 275px tall, and which group starts a new column depends on how many
# rows the ones before it took. QML can only express that with a JavaScript
# pass anyway, and doing it in Python makes it testable without a GUI — the
# column budget is asserted rather than eyeballed, which matters because
# overrunning it is not an error: the QML clips, and the last line of every
# column silently is not drawn. QML renders what it is given and does no
# arithmetic of its own.
#
# ID ORDER IS NOT READING ORDER. Straight up the numbers, the split point sits
# between the bend range and the mono function and the five filter types are
# nowhere near the five filter options. The groups below are the header's own
# subject areas, in the order someone asking "what is this patch made of" would
# want them: what the surface does first, what leaves on the wire next, then
# the sound engine's own structure.
#
# THE TABLE IS COMPLETE AGAINST THE HEADER, not against one capture. Every id
# in `matrix_names.MATRIX` is placed, including ones this Osmose never reports
# — a group with nothing in it simply does not render, and an id that IS
# reported can then never fall through to "unrecognised" merely because no dump
# on this desk happened to carry it.
#
# ...AND "COMPLETE AGAINST THE HEADER" IS ONLY AS GOOD AS THE TABLE. It used to
# be twenty-four ids longer, and those twenty-four were `s_Kinet_Poke` names
# that had leaked into the stream-20 table; the group that held them read as
# thoroughness and was a claim about ids the vendor deliberately leaves
# unnamed. Being complete against a table is not the same as being right.
#
# The header's own one-line descriptions were what decided which ids read as
# flags, as controller numbers and as note numbers — read off the generated
# table's second column while it had one, never printed (they run to sixty
# characters and a column here is 164px wide). That column went 2026-09-28,
# before publication: it was Haken's prose and nothing ran on it. The
# decisions it informed are the explicit lists below.
################################################################################

from ..wire import haken_header, matrix_names

# ── Metrics ───────────────────────────────────────────────────────────────────
# These mirror the QML: DetailRow.implicitHeight, DetailCaption.height and
# MatrixConfigBand.sectionGap. tests/test_design.py asserts they still agree
# with it, because the packing is only as good as its idea of how tall a row
# is — get it wrong and the last line of every column is simply clipped away,
# with nothing to say it happened.
ROW_HEIGHT = 20
CAPTION_HEIGHT = 17
BLOCK_GAP = 6

# What a column actually has, counted rather than assumed — the first attempt
# read the modal's 382px straight off Main.qml and lost the foot of every
# column, because `Modal` insets its body. So, at the 2026-08-03 geometry
# (the patch detail overrides `Modal.inset`/`sideInset` to 4 — "remove the
# extra padding on that modal", same day):
#   392 panel - 4 - 4                      = 384   the detail item itself
#   384 - 52 hero - 4 - 4                  = 324   the band
#   324 - 6 padding - 6 breathing room     = 312
#
# THE FOOTER IS NOT IN IT ANY MORE. It was a 15px provenance strip under every
# view and is now the INFO view of its own, so the three bands run to the
# bottom of the item — 15px of it, plus 34 from the modal's tighter insets and
# 10 from the taller panel.
#
# The 4s and 6s are where this view parts company with the curated one, which
# uses 8 and 9. It is the denser page — seventy-odd rows against thirty — and
# at the curated view's margins the content came to 1763px against 1757px of
# column, so the foot of the last column was clipped. Tightening the margins
# rather than the leading is deliberate: the type stays the size it is.
#
# MOVED AGAIN, 2026-08-06 — off `InfoView.qml`'s own content area (the
# arithmetic above, which held from 2026-08-03) and onto `MatrixEditor.qml`'s
# band, `MatrixConfigBand.qml`, alongside FORMULAS: neither view is `InfoView`
# any more, both are occupants of the grid's own corner-toggle cycle. The
# budget is NOT the 324 above — `MatrixPage.qml`'s own page header (its
# preset name, VERIFY, HELP, PARK, ADD, RESET) collapses for CONFIG/FORMULAS
# exactly as it already does for the value picker, reclaiming its 52px, but
# the corner toggle itself does not move, so the content still gives up a
# `navigatorHeight + bandGap` (28 + 5 = 33px) strip under it:
#   400 window - 52 global header - 4 gap  = 344   MatrixEditor, uncollapsed
#   344 - 33 (toggle clearance)            = 311   MatrixConfigBand's own rect
#   311 - 6 padding - 5 breathing room     = 300
# MEASURED against the committed capture (`config-dump-fat-model-d.json` (off the tree since 2026-09-28: the private osmose-data repository's fixtures/, and git history),
# `tests/test_matrix_view.py`'s `real_dump`): 0 dropped, one group split
# ("… OSCILLATORS & FILTERS") — non-vacuous for the two tests that assert
# only under a split, same as at the old 312.
COLUMN_HEIGHT = 300

# Seven, not six. Six is what the curated view uses, and at six the 73 rows and
# their captions want 1647px of the 1578px six columns hold — before the extra
# caption every split group costs. Seven at 164px still clears the longest name
# the header has ("Bank Param B") with its reading beside it; eight would leave
# 124px of usable width, which "Pressure: channel" already exceeds on this
# machine's condensed face and the Pi's is wider still.
COLUMNS = 7

# ── What the numbers mean ─────────────────────────────────────────────────────

# Ids whose value is a flag. This is an explicit list rather than a sniff of
# the header's glosses for the word "true", because the header annotates
# only the FIRST of a numbered family: idFilEx1 is glossed as the flag it is
# and idFilEx2..5 say nothing at all, so sniffing would print one of the five
# as a word and the other four as digits. Named by the header's identifiers
# and read through the derived copy, so a renumbered header moves them.
_FLAGS = frozenset(haken_header.value(name) for name in (
    "idOkIncComp",   # allow increased computation rate
    "idReverse",     # reverse pitches
    "idOkExpPoly",   # use scaled-up base polyphony
    "idBigFontPop",  # large popup font in the Editor
    "idNoRecirc",    # recirculator disabled
    "idPresSurf", "idPresPed", "idPresEnc",     # the preserve bits
    "idCfgOut",      # emit the configuration whenever it changes
    "idFilEx1", "idFilEx2", "idFilEx3", "idFilEx4", "idFilEx5",  # audio-rate coefficient update
    "idAliasDelay",  # nyquist filtering disabled on the delay
))

# Ids whose value IS a controller number, which is the one thing "64" on its
# own does not say. The pedal assignments are the reason this matters: 64 is
# sustain and 12 is macro i, and both look like magnitudes until they are
# labelled.
_CC_NUMBER = frozenset(haken_header.value(name) for name in (
    "idFrontBack", "idPressure", "idPedal1", "idPedal2"))

# Ids whose value is a MIDI note number — a split point, a transpose, the
# centre of the touch area.
_NOTE_NUMBER = frozenset(haken_header.value(name) for name in (
    "idMiddleC", "idSplitPoint", "idTArea"))

# idPressure alone: the header says its `useMPE` value selects channel
# pressure rather than a controller, so "cc 127" would name a controller the
# device never sends.
_PRESSURE, _CHANNEL_PRESSURE = haken_header.value("idPressure"), haken_header.value("useMPE")

# ── Englishified vocabularies, 2026-08-10 ───────────────────────────────────
# The owner's own words: "OSCj? What is OSC illator j vs i etc." — the
# GENERATED `matrix_names.MATRIX_VALUES` carries the vendor's raw enumerator
# spellings verbatim (`OSCn`, `OSCj`, `contCycle`, `rt1Aud`, ...), honest but
# opaque to anyone who has not read the header. These three tables are the
# CONFIG editor's own englishified readings (`config_fields.py` imports them
# rather than keeping a second copy), sourced from HakenMidi.h's own
# per-value comments and — for `TYP_ENGLISH` specifically — the vendor's OWN
# EDITOR (`ref/Haken Editor 1052/HE/Data/components/HE Matrix TypPolesEx.
# maxpat`'s own grouping comment), which names several of these families
# more plainly than the header's terse phrasing does. Kept HERE rather than
# in `config_fields.py`, which imports this module already (the other
# direction would be a cycle), so the read-only CONFIG band and the editor
# read the identical word for the identical value — `reading()` prefers
# these over the raw generated table below, and `config_fields.py`'s own
# `_reading()` falls through to this same function, so the two can never
# disagree.
TYP_ENGLISH: dict[int, str] = {
    0: "Oscillator (DSF)", 1: "Oscillator (integrated DSF)",
    2: "Oscillator (jenny)", 3: "Oscillator (phase generator)",
    4: "Noise", 5: "Filter: Low Pass", 6: "Filter: High Pass",
    7: "Filter: Band Pass", 8: "Filter: Band Reject", 9: "Filter: All Pass",
    10: "Filter: Low Shelf", 11: "Filter: High Shelf",
    12: "Filter: Low Pass (1-pole)", 13: "Filter: High Pass (1-pole)",
    14: "Multiplier", 15: "Tanh Function", 16: "Bitcrush",
    17: "Granulated Delay (pitch shift)", 18: "Oscillator (PWM)",
    19: "Filter: Low Pass Ladder",
}

SG_TYP_ENGLISH: dict[int, str] = {
    0: "Continuous Cycle", 1: "Single Cycle",
    2: "Direct Phase Input", 3: "Dual Shape Generator",
}

ROW_TYP1_ENGLISH: dict[int, str] = {
    0: "Audio L and R", 1: "Tap 1 and Tap 2", 2: "Mono Mix: Audio, Tap 1+2",
}

ROW_TYP2_ENGLISH: dict[int, str] = {
    0: "Submix Return L and R", 1: "Tap 3 and Tap 4",
    2: "Mono Mix: Submix, Tap 3+4", 3: "Audio L and R",
    4: "Mono Mix: Audio, Tap 3+4",
}

#: Which ids share which table — `idOscFilTyp1..5` share one block (the
#: header nests the family's vocabulary under the LAST id, `MAT_VOCAB_
#: ALIAS`'s own reason), `idSgTyp1..5` likewise, and the two Row ids each
#: have their own.
_ENGLISH_BY_ID: dict[int, dict[int, str]] = {
    72: TYP_ENGLISH, 73: TYP_ENGLISH, 74: TYP_ENGLISH,
    75: TYP_ENGLISH, 76: TYP_ENGLISH,
    100: SG_TYP_ENGLISH, 101: SG_TYP_ENGLISH, 102: SG_TYP_ENGLISH,
    103: SG_TYP_ENGLISH, 104: SG_TYP_ENGLISH,
    106: ROW_TYP1_ENGLISH, 107: ROW_TYP2_ENGLISH,
}
assert all(set(english) == set(matrix_names.MATRIX_VALUES[poke_id])
           for poke_id, english in _ENGLISH_BY_ID.items()), \
    "an englishified table and the generated one have drifted apart"


def reading(number: int, value: int) -> str:
    """One matrix value as the shortest true statement about it.

    Flags, controller numbers and note numbers get bespoke wording no
    generated table can express — the header states them in prose, not a
    numbered list, so `MATRIX_VALUES` has no block for any of them.
    `_ENGLISH_BY_ID` answers next, for the families sourced into plain
    English above. Everything else falls through to `matrix_names.
    matrix_value_name`, the table read off the derived header (the
    same header this file's other names come from) rather than a second,
    hand-maintained copy of Haken's vocabulary. It is honest either way: an
    id with a real vocabulary block gets its name (`idOscFilTyp1` ->
    "Filter: Low Pass", not "5"), and an id the generator refuses to guess
    at (`idBankA`/`B`/`C`, `idOscFilOpt1`..`5`, `idSSetA`/`B` — see
    `MAT_VOCAB_SUPPRESS`'s own reasons: each one's vocabulary depends on a
    value held by a DIFFERENT id) or one the header never enumerates at all
    still gets the honest digit.
    """
    if number in _FLAGS:
        return "yes" if value else "no"
    if number in _CC_NUMBER:
        if number == _PRESSURE and value == _CHANNEL_PRESSURE:
            return "channel"
        return f"cc {value}"
    if number in _NOTE_NUMBER:
        return f"nn {value}"
    english = _ENGLISH_BY_ID.get(number, {})
    if value in english:
        return english[value]
    return matrix_names.matrix_value_name(number, value)


# ── The groups ────────────────────────────────────────────────────────────────
# Order is reading order and also column order: the packer fills left to right.
# Every id in matrix_names.MATRIX appears exactly once; test_matrix_view.py
# asserts that, because an id quietly missing from here would render under
# "unrecognised" as though the header had never named it.

GROUPS: list[tuple[str, tuple[int, ...]]] = [
    # How fingers become notes. Nothing here reaches the sound engine; it is
    # all the layer in front of it.
    ("SURFACE", (1, 45, 44, 9, 10, 60, 46, 48)),
    # How many notes at once, and which one loses when they run out.
    ("VOICING", (39, 11, 5, 6)),
    ("PEDALS", (52, 53, 54, 7)),
    # What goes out on the wire, and how what comes in is read.
    ("MIDI", (2, 36, 35, 40, 41, 42, 59, 13, 63)),
    # Which of the above SURVIVES the next preset load. Worth its own heading
    # rather than a footnote on each: these three bits are why a bend range or
    # a pedal assignment poked over MIDI can vanish without anything failing.
    ("PRESERVED ON LOAD", (56, 57, 58)),
    ("GLOBAL FX", (62, 3, 4, 15, 16)),
    # Grouped by OSCILLATOR, not by parameter — each one's Type, Opt and
    # Ex sit together (72, 77, 82 is oscillator 1's own three ids) rather
    # than all five Types, then all five Opts, then all five Exs. `idOscFil
    # Opt`'s own meaning already depends on the Type beside it (`MAT_VOCAB_
    # SUPPRESS`'s own reasons), so reading them as one oscillator's own row
    # of three is the reading the header itself already implies.
    ("OSCILLATORS & FILTERS", (72, 77, 82, 73, 78, 83, 74, 79, 84,
                               75, 80, 85, 76, 81, 86)),
    ("BANKS", (91, 92, 93, 99, 98, 95, 97, 94, 96, 64, 65, 70, 71)),
    # THERE WAS A "BANK PROPERTIES" GROUP HERE AND IT WAS NEVER REAL. It held
    # ids 0, 8, 17..34, 37, 38, 43 and 47 as BankA/BankB physical-model
    # properties — spring constant, mass, gravity — on the strength of
    # `matrix_names.MATRIX` naming them `id_k_*`. Those are `s_Kinet_Poke` ids,
    # stream 24, and they arrived in the stream-20 table because the generator
    # harvested past the end of the block. The vendor's own SSL_Mat_Poke writes
    # every one of the twenty-four as "(n)": Haken does not name them, and now
    # neither do we. An id 43 that ever arrived would render as `id 43` under
    # UNRECOGNISED, which is the true statement about it.
    ("ROWS, SHAPES & TIME", (106, 107, 100, 101, 102, 103, 104, 105, 108)),
    ("ANALYSIS", (126, 127)),
    ("OPTIONS", (12, 14)),
]

UNRECOGNISED_CAPTION = "UNRECOGNISED"

#: The groups whose ids `config_fields.py` makes EDITABLE — stated HERE, the
#: lower layer, because both that module and `_blocks` below need it and
#: `config_fields` already imports this file (the other direction would be a
#: cycle). A block in one of these groups is marked `editable`, which is what
#: gives `MatrixConfigBand.qml`'s group tap its affordance; the write path
#: behind that affordance is INERT while `config_fields.
#: CONFIG_WRITES_VERIFIED` is False — see that constant's own comment.
EDITABLE_GROUPS = ("OSCILLATORS & FILTERS", "ROWS, SHAPES & TIME")

# A group's hue is its position in the table above, stepped through the nine
# slots of Theme.palette. Four is coprime with nine, so the walk visits all
# nine before repeating and consecutive groups land 160 degrees apart — which
# is what makes a column boundary read as a boundary. Taken from the position
# in THIS table rather than among the groups a given dump happened to fill, or
# the same group would change colour depending on what the device reported.
_HUE_STEP, _HUES = 4, 9


def _hue(index: int) -> int:
    return (index * _HUE_STEP) % _HUES


def _row(label: str, value: str = "", dim: bool = False) -> dict:
    return {"label": label, "value": value, "dim": dim}


def _blocks(matrix: dict[int, int]) -> list[dict]:
    """Every group that has something in it, in reading order."""
    out = []
    placed = set()
    for index, (caption, ids) in enumerate(GROUPS):
        rows = []
        for number in ids:
            placed.add(number)
            if number in matrix:
                rows.append(_row(matrix_names.matrix_name(number),
                                 reading(number, matrix[number])))
        if rows:
            out.append({"caption": caption, "hue": _hue(index), "rows": rows,
                        "editable": caption in EDITABLE_GROUPS})

    # Anything the header does not name, or that this file forgot to place.
    # Shown rather than dropped: an id nobody has a word for is exactly the
    # thing worth noticing.
    stray = sorted(set(matrix) - placed)
    if stray:
        out.append({"caption": UNRECOGNISED_CAPTION, "hue": _hue(len(GROUPS)),
                    "rows": [_row(matrix_names.matrix_name(n), str(matrix[n]))
                             for n in stray]})
    return out


# Widow and orphan control, in rows. A single line stranded under a
# continuation caption at the head of a column reads as debris rather than as a
# group, so a split leaves at least this many rows on each side of the break —
# taking fewer than would fit if that is what it costs. Two and not three: at
# three the packer has to push whole groups forward instead, and 72 rows no
# longer fit in seven columns at all.
_MIN_PART = 2


def _pack(blocks: list[dict], height: int) -> tuple[list[list[dict]], int]:
    """Fill the columns left to right, splitting a group only when it must.

    A group too tall for what is left of a column continues in the next one
    under its own caption with a leading ellipsis, which is what a newspaper
    does and for the same reason: the alternative is either an unheaded list or
    a column left a group's worth of white space short.

    Returns the columns and how many rows would not fit at all. Nothing is
    dropped silently — the caller puts the number on screen.
    """
    columns: list[list[dict]] = [[] for _ in range(COLUMNS)]
    at, used = 0, 0
    dropped = 0

    for block in blocks:
        rows, first = list(block["rows"]), True
        while rows:
            if at >= COLUMNS:
                dropped += len(rows)
                break
            gap = BLOCK_GAP if columns[at] else 0
            fits = (height - used - gap - CAPTION_HEIGHT) // ROW_HEIGHT
            if fits >= len(rows):
                count = len(rows)
            else:
                # Splitting. Take less than would fit if that is what leaves a
                # remainder worth heading — a group broken 8 and 1 puts a lone
                # line under a continuation caption at the top of the next
                # column, which reads as debris rather than as a group.
                count = min(fits, len(rows) - _MIN_PART)
                if count < _MIN_PART:
                    count = 0        # too small to head here; try the next column
            if count < 1:
                if columns[at]:
                    at, used = at + 1, 0
                    continue
                # An empty column has nowhere better to send it, and moving on
                # again would spin: the rule yields rather than hangs.
                count = max(1, fits)
            take, rows = rows[:count], rows[count:]
            columns[at].append({
                "caption": block["caption"] if first else "… " + block["caption"],
                "hue": block["hue"],
                "rows": take,
                # Carried through a split too: a "… OSCILLATORS & FILTERS"
                # continuation is as much a door into the editor as the part
                # that kept the caption. The stray block never sets it.
                "editable": block.get("editable", False),
            })
            used += gap + CAPTION_HEIGHT + len(take) * ROW_HEIGHT
            first = False

    return columns, dropped


def _cost(columns: list[list[dict]]) -> tuple[int, int]:
    """How good a packing is: splits first, then the tallest column.

    Splits lead because a group broken in two is the thing a reader has to
    work around, where an uneven column is only white space. The tallest
    column breaks ties, and that is what balances the page — packing each
    column to the brim in turn fits perfectly well and leaves six columns full
    and the seventh holding three lines, which reads as an accident.
    """
    splits = sum(1 for column in columns for block in column
                 if block["caption"].startswith("… "))
    tallest = max((sum((BLOCK_GAP if n else 0) + CAPTION_HEIGHT
                       + len(block["rows"]) * ROW_HEIGHT
                       for n, block in enumerate(column))
                   for column in columns), default=0)
    return splits, tallest


def _balanced(blocks: list[dict]) -> tuple[list[list[dict]], int]:
    """The best packing available, by trying every column height there is.

    Two hundred-odd candidates over eleven blocks, so an exhaustive sweep is
    cheaper than being clever and cannot be fooled the way a binary search on
    height was: with only a few rows to place, the shortest height that "fits"
    is one that breaks a three-row group across three columns.
    """
    full = _pack(blocks, COLUMN_HEIGHT)
    if full[1]:
        return full        # it does not fit even at full height; nothing to tune
    best, score = full, _cost(full[0])
    for height in range(CAPTION_HEIGHT + ROW_HEIGHT, COLUMN_HEIGHT):
        columns, dropped = _pack(blocks, height)
        if dropped:
            continue
        candidate = _cost(columns)
        if candidate < score:
            best, score = (columns, dropped), candidate
    return best


def columns_from(matrix: dict[int, int]) -> dict:
    """The whole matrix view: columns of captioned blocks, plus what it cost.

    `named` is how many of the reported ids the header could put a word to. It
    is on screen because the value of this view is entirely that number — 72 of
    72 named means the page is showing the configuration; anything less means
    it is showing part of it.

    NO `formula` ARGUMENT, AS OF 2026-08-09 — the owner's own words: "the
    config page should have everything that is reachable via grid/formulas
    removed." This view used to carry its own FORMULA block, reading
    whatever `Dump.formula` (the cursor's LAST-touched block, unattributed
    to any cell) happened to hold — a strictly worse duplicate of what the
    grid's own point band and the standalone FORMULAS editor already show,
    both PROPERLY attributed to the formula they describe and both showing
    decoded readings rather than raw stream-19 numbers. Removed rather than
    hidden: CONFIG answers "what is the machine SET TO," and a formula's own
    settings are answered elsewhere, better, so this page has nothing
    correct left to say about them.
    """
    columns, dropped = _balanced(_blocks(matrix))
    return {
        "columns": columns,
        "named": sum(1 for number in matrix if number in matrix_names.MATRIX),
        "dropped": dropped,
    }
