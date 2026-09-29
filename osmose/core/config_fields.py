################################################################################
# config_fields.py — the CONFIG editor's field table: the 24 stream-20 ids of
# the OSCILLATORS & FILTERS and ROWS, SHAPES & TIME groups, as editable rows.
#
# `patch_points.py`'s `_FORMULA_FIELD_ROWS`/`formula_fields` are the pattern
# this file mirrors, id for id: a frozen table of what MAY be edited, a
# builder turning the current raw block into entries every control reads the
# same way, and context-dependent rows resolved per block rather than baked
# in. What is different is the STREAM — these are `s_Mat_Poke` (20) ids, the
# machine's own configuration, not a formula's — and one hard fact:
#
# ┌──────────────────────────────────────────────────────────────────────────┐
# │ RUN 2026-08-09, ON THE REAL PI AGAINST THE REAL OSMOSE (FIRMWARE 10.52). │
# │ `probe_config_params.py`'s full ladder — `undo`, `test`, `sweep` — ran   │
# │ clean: a recall is a real undo for these ids, T1/T2/T3 all passed, and   │
# │ 20 of 24 testable ids landed and restored with ZERO residue (the other   │
# │ 4, `idOscFilOpt1..4`, were correctly SKIPPED — their paired Typ was      │
# │ `OSCn`, which the header gives no option vocabulary for). Full record:   │
# │ docs/superpowers/specs/archive/2026-08-09-config-param-editor-design.md §2.1.    │
# │                                                                          │
# │ `CONFIG_WRITES_VERIFIED` below is THE GATE, and it is now True.          │
# │ `idOscFilOpt1..5` stays refused on its OWN separate per-type vocabulary  │
# │ check (`_opt_field` below) regardless of this constant — a value the    │
# │ header names no option vocabulary for is never sent, gate or no gate.   │
# └──────────────────────────────────────────────────────────────────────────┘
#
# A value being READABLE in a dump does not mean it is POKEABLE — this
# project's own repeatedly-paid-for rule ("ignored" and "not implemented"
# are the same bytes), and the reason the gate defaults shut where the
# formula editor's write path never needed one: stream-19 pokes were
# MEASURED (probe_formula.py F4, 2026-08-04) before Engine.write_formula
# was built.
#
# WHAT EACH ID IS, read off HakenMidi.h 10.52 (`haken_header.note(...)` prints
# the header's own line for any of them; lines cited):
#
#   idOscFilTyp1..5   72..76   the oscillator or filter type — 20 named
#                              values, in `matrix_names.MATRIX_VALUES`.
#   idOscFilOpt1..5   77..81   the type's option: a filter's cascade depth, an
#                              oscillator's variant, a ladder's flavour
#                              (:1369) — the vocabulary DEPENDS ON THE PAIRED
#                              Typ id, which is why matrix_names suppresses
#                              it (`MAT_VOCAB_SUPPRESS`) and why the CONFIG
#                              band shows an honest digit. THIS table can do
#                              what a flat one cannot: read the pair. See
#                              `_opt_field` below.
#   idFilEx1..5       82..86   audio-rate coefficient update, the vendor's
#                              own nickname "extreme" (:1386) — a flag.
#   idSgTyp1..5      100..104  the shape generator's two-bit type (:1457).
#   idTimeSel         105      the delay time, 50 ms times a power of two
#                              (:1466) — the header names the FORMULA and
#                              never the range, so the only honest bound is
#                              the wire's own 7 bits, and the reading stays
#                              the digit.
#   idRowTyp1/2      106/107   what the two row pairs carry (:1468/:1472).
#   idAliasDelay      108      the delay's nyquist filter, off when true
#                              (:1433) — a flag.
################################################################################

from dataclasses import dataclass

from ..wire import haken_header, matrix_names
from . import matrix_view

#: ── THE GATE ──────────────────────────────────────────────────────────────
#: Flipped True 2026-08-09 — `scripts/probe_config_params.py` ran
#: clean against the real instrument (§2.1 of the design doc has the full
#: transcript). `Engine.write_config_field` still checks this FIRST, ahead
#: of every other refusal; while it was False the write path was inert in
#: every build. Do not flip it back from a test, a fixture or a render
#: script — only a commit citing a fresh, real run may change it either way.
CONFIG_WRITES_VERIFIED = True

#: The two CONFIG groups the editor covers, by `matrix_view.GROUPS`' own
#: captions — membership is READ off that table rather than copied, so the
#: editor, the CONFIG band and `probe_config_params.py` (which derives its
#: 24 the same way) can never disagree about coverage. The tuple itself
#: lives in `matrix_view` (`EDITABLE_GROUPS`), because `_blocks` there marks
#: the band's own group blocks off it and this module already imports that
#: one — the other direction would be a cycle.
EDITOR_GROUPS = matrix_view.EDITABLE_GROUPS


def _editor_ids() -> tuple[int, ...]:
    return tuple(number for caption, ids in matrix_view.GROUPS
                 if caption in EDITOR_GROUPS for number in ids)


#: The 24, in the CONFIG band's own reading order (per-oscillator triples —
#: the 2026-08-09 reorder), which is the order the editor lists them in.
EDITOR_IDS: tuple[int, ...] = _editor_ids()

#: Every id a config write may name — the whole editable surface, for the
#: engine's own refusal, `EDITABLE_FORMULA_POKE_IDS`' twin.
EDITABLE_CONFIG_IDS = frozenset(EDITOR_IDS)

assert len(EDITABLE_CONFIG_IDS) == 24, \
    "the two CONFIG groups under edit no longer hold 24 ids"

#: Each id's own group hue — the SAME palette slot the band's block wears
#: (`matrix_view._hue` over the group's position in GROUPS), so a field row
#: in the editor and the group it came from are one colour on screen.
GROUP_HUE: dict[int, int] = {
    number: matrix_view._hue(index)
    for index, (caption, ids) in enumerate(matrix_view.GROUPS)
    if caption in EDITOR_GROUPS for number in ids}

#: Osc/Filter N's own three ids — Typ, Opt, Ex — five columns apart at
#: 72/77/82, 73/78/83, ... 76/81/86 (the 2026-08-09 per-oscillator reorder).
#: `OSCILLATOR_OF[poke_id]` answers "which of the five", 1..5.
OSCILLATOR_OF: dict[int, int] = {}
for _n in range(1, 6):
    OSCILLATOR_OF[71 + _n] = _n    # idOscFilTyp{n}
    OSCILLATOR_OF[76 + _n] = _n    # idOscFilOpt{n}
    OSCILLATOR_OF[81 + _n] = _n    # idFilEx{n}
del _n

#: A finer hue than `GROUP_HUE`'s one shared colour for the whole
#: OSCILLATORS & FILTERS group — the owner's own ask: "colorize the
#: different groups differently so it's obvious what items go together
#: (eg osc fil typ 1, fil ex 1, osc fil opt1)." Five palette slots, one per
#: oscillator, stepped the same way `matrix_view._hue` steps between
#: GROUPS (four is coprime with nine, the palette size) so five
#: consecutive oscillators land at five VISIBLY different points on the
#: wheel rather than five adjacent, hard-to-tell-apart ones. Overrides
#: `GROUP_HUE` for exactly these 15 ids; ROWS, SHAPES & TIME keeps its one
#: group hue — its nine ids have no equivalent per-item triple to split by.
OSCILLATOR_HUE: dict[int, int] = {
    poke_id: matrix_view._hue(n - 1)
    for poke_id, n in OSCILLATOR_OF.items()}

#: The flag ids among the 24 — idFilEx1..5 and idAliasDelay. Their two values
#: read "no"/"yes", `matrix_view.reading`'s own words for a flag, offered as
#: an ordinary two-chip choice rather than a new field kind.
FLAG_IDS = frozenset({82, 83, 84, 85, 86, 108})

_FLAG_CHOICES = ({"value": 0, "label": "no"}, {"value": 1, "label": "yes"})

#: `idTimeSel` — the one genuine count here. 0..127 is the sData wire bound,
#: NOT a sourced musical range: the header gives "50 ms * 2^n" and no ceiling,
#: and inventing one would be the `eq_freq` mistake again.
TIME_SEL = 105

#: `idOscFilOpt1..5` -> the paired `idOscFilTyp` id, five columns apart.
OPT_TO_TYP = {opt: opt - 5 for opt in range(77, 82)}

#: `idOscFilTyp` values under which the paired Opt is the FILTER CASCADE —
#: LP..HP1, HakenMidi.h:1373, where the option is 0 or a cascade of 1..3
#: more filters. The header names the family and none of the four
#: values individually, so the row is a COUNT 0..3 and the reading stays the
#: digit — a per-value name here would be invented.
OPT_CASCADE_TYPES = frozenset(range(5, 14))

#: The named Opt vocabularies, keyed by the PAIRED Typ value — ENGLISHIFIED
#: 2026-08-10, sourced from the vendor's OWN EDITOR, not invented from the
#: raw enumerator spellings: `ref/Haken Editor 1052/HE/Data/components/HE
#: Matrix TypPolesEx.maxpat` builds each of these four menus with a literal
#: "clear, append <label>, append <label>, ..." Max message — the exact
#: words a player of the real editor sees, richer than HakenMidi.h's own
#: terse comments (OSCpwm's "Exponential" carries the editor's own
#: "(dsp intensive)" aside; OSCj's menu HEADER is itself the SOURCE for the
#: family's true name, "Resonance Decay Contour", nowhere in the header).
#: Types absent from BOTH this table and `OPT_CASCADE_TYPES` — OSCn, OSCi,
#: SNois, MUL, TANH, CRSH, GDEL — get NO Opt vocabulary in EITHER source,
#: and their Opt row is OMITTED from the editor entirely (`w_shape_
#: accessory`'s own absent-where-unused rule): offering an editable field
#: whose values nothing defines would invite writing undefined values to
#: an instrument that can need a reboot when it dislikes what it receives.
OSC_FIL_OPT_CHOICES: dict[int, dict[int, str]] = {
    18: {0: "Linear", 1: "Exponential (dsp intensive)"},      # OSCpwm, PWM Variant
    3:  {0: "Sum of 7", 1: "Ramp Up (0..1)",
         2: "Ramp Down (1..0)", 3: "Triangle (0..1..0)"},     # OSCp, Phase Type
    2:  {0: "Sharp (not bandlimited)", 1: "Smooth",
         2: "Hann", 3: "None"},                               # OSCj, Resonance Decay Contour
    19: {0: "Transistor", 1: "Diode"},                        # LPladder, Ladder Variant
}

#: `idOscFilTyp`/`idSgTyp`/`idRowTyp1`/`idRowTyp2`'s own englishified
#: vocabularies live in `matrix_view.py` (`_ENGLISH_BY_ID`), not here —
#: `matrix_view.reading()` is what the READ-ONLY CONFIG band calls, and a
#: second copy in this file would let the band and this editor show two
#: different words for the identical value. `matrix_view._ENGLISH_BY_ID`
#: is the one table; this module reads through it via `matrix_view.
#: reading()` (see `_choices_for`/`_reading` below), never restating it.

#: Clearer field LABELS for the editor's own rows — the owner's own
#: examples: "OSCj? What is OSC illator j vs i" and "What is FIL EX" — the
#: generic `matrix_names.matrix_name()` prettifier turns `idFilEx1` into
#: "Fil Ex1", which is exactly as cryptic as the raw id. Overridden HERE,
#: not in `matrix_names.py` (GENERATED off the header, and the CONFIG
#: band's read-only view is a different reader with a different budget —
#: seven columns at 20px rows, where "Fil Ex1" is what fits) — this
#: editor's own 3-column, 40px-row budget can afford the fuller word.
#: "Extreme" is the vendor's OWN nickname for the audio-rate coefficient
#: update (the parenthesis on `idFilEx1`'s own line, HakenMidi.h:1386 — and
#: the vendor editor's own comment, "extreme only for filters", confirms it
#: is not meaningful for the non-filter oscillator types), kept rather than
#: replaced.
FIELD_LABELS: dict[int, str] = {
    **{71 + n: f"Osc {n} Type" for n in range(1, 6)},
    **{76 + n: f"Osc {n} Option" for n in range(1, 6)},
    **{81 + n: f"Filter {n} Extreme" for n in range(1, 6)},
    **{99 + n: f"Shape Gen {n}" for n in range(1, 6)},
    106: "Row 1 Type", 107: "Row 2 Type",
    TIME_SEL: "Time Delay",
    108: "Anti-Alias Delay",
}
assert set(FIELD_LABELS) == EDITABLE_CONFIG_IDS, \
    "FIELD_LABELS must cover exactly the 24 editable ids, no more, no less"


@dataclass(frozen=True)
class ConfigField:
    """One editable id's fixed half — the per-block half (Opt rows, current
    values, readings) is resolved by `config_fields` below."""

    poke_id: int
    kind: str          # "choice" — a named vocabulary; "count" — a number.
    lo: int = 0
    hi: int = 0


def _fixed_field(poke_id: int) -> ConfigField:
    """What one id is, independent of any block. Opt ids are NOT decided
    here — their kind depends on the paired Typ value, per block."""
    if poke_id in FLAG_IDS:
        return ConfigField(poke_id, "choice", 0, 1)
    if poke_id == TIME_SEL:
        return ConfigField(poke_id, "count", 0, 127)
    return ConfigField(poke_id, "choice")


def _choices_for(poke_id: int) -> list[dict]:
    """A fixed id's vocabulary, `[{value, label}, ...]` — the flags' own
    no/yes, or `matrix_view.reading()`'s own word per value (englishified
    where `matrix_view._ENGLISH_BY_ID` covers the id, the GENERATED header
    table's raw block otherwise) — so this editor and the read-only CONFIG
    band can never show two different words for the identical value."""
    if poke_id in FLAG_IDS:
        return [dict(choice) for choice in _FLAG_CHOICES]
    block = matrix_names.MATRIX_VALUES.get(poke_id, {})
    return [{"value": v, "label": matrix_view.reading(poke_id, v)}
            for v in sorted(block)]


def _opt_field(poke_id: int,
               matrix: dict[int, int]) -> tuple[ConfigField, list[dict]] | None:
    """One `idOscFilOpt` row, resolved against its paired Typ — or None,
    the row omitted, where no vocabulary can be sourced.

    `formula_fields`' own `w_shape_accessory` shape: a context id decides
    whether this one is a COUNT (the filter cascade), a CHOICE (a named
    variant set), or NOT USED AT ALL — and "the pair was not reported" is
    the same absence as "the pair names nothing", because a vocabulary
    cannot be sourced from a silence.
    """
    typ = matrix.get(OPT_TO_TYP[poke_id])
    if typ in OPT_CASCADE_TYPES:
        return ConfigField(poke_id, "count", 0, 3), []
    vocabulary = OSC_FIL_OPT_CHOICES.get(typ) if typ is not None else None
    if vocabulary is None:
        return None
    choices = [{"value": v, "label": name}
               for v, name in sorted(vocabulary.items())]
    return ConfigField(poke_id, "choice"), choices


def _reading(field: ConfigField, value: int, choices: list[dict]) -> str:
    """What one row's current raw value SAYS. The choice labels win where
    they name the value (they carry the Opt rows' paired vocabulary, which
    `matrix_view.reading`'s flat tables cannot); everything else falls
    through to the same wording the CONFIG band already shows, so the
    editor and the band cannot disagree about a reading."""
    for choice in choices:
        if choice["value"] == value:
            return choice["label"]
    return matrix_view.reading(field.poke_id, value)


def config_fields(matrix: dict[int, int] | None = None) -> list[dict]:
    """The 24, as the CONFIG editor's controls need them — every entry the
    same shape, every key always present, mirroring `formula_fields`.

    TAKES THE RAW NUMBERS, `Dump.matrix`-shaped (int id -> int value),
    because an editor needs the value it would be writing; the words are
    derived per row through the same tables the read-only band uses.

    An id the block did not carry is listed with `known` False and no
    reading — a dump is a partial statement, and an editor that invented a
    current value would turn a silence into a choice. The EXCEPTION is an
    `idOscFilOpt` row whose paired Typ is unreported or names no option
    vocabulary: that row is OMITTED entirely, because without the pair
    there is no vocabulary to offer at all — see `_opt_field`.
    """
    matrix = dict(matrix or {})
    entries = []
    for poke_id in EDITOR_IDS:
        if poke_id in OPT_TO_TYP:
            resolved = _opt_field(poke_id, matrix)
            if resolved is None:
                continue
            field, choices = resolved
        else:
            field = _fixed_field(poke_id)
            choices = _choices_for(poke_id)
        current = matrix.get(poke_id)
        lo, hi = field.lo, field.hi
        if field.kind == "choice" and choices:
            lo, hi = choices[0]["value"], choices[-1]["value"]
        entries.append({
            "pokeId": poke_id,
            "label": FIELD_LABELS[poke_id],
            "kind": field.kind,
            "hue": OSCILLATOR_HUE.get(poke_id, GROUP_HUE[poke_id]),
            "known": current is not None,
            "value": -1 if current is None else int(current),
            "reading": ("" if current is None
                        else _reading(field, int(current), choices)),
            "choices": choices, "lo": lo, "hi": hi,
        })
    return entries


# ── Context help, 2026-08-10 ─────────────────────────────────────────────────
#
# The owner's own words: "add context help to the config editor." Mirrors
# `patch_points.FORMULA_FIELD_HELP`'s own shape exactly — one topic per
# editable id, sourced from the same HakenMidi.h comments and (for the Opt
# families) the vendor editor's own menu words this file's `OSC_FIL_OPT_
# CHOICES`/`TYP_ENGLISH` already transcribed — but lives HERE, beside the
# field table it explains, rather than in `patch_points.py`: that file
# co-locates formula help with `_FORMULA_FIELD_ROWS` for the identical
# reason. `patch_points.help_entries()` imports `CONFIG_FIELD_HELP` rather
# than restating it, the same one-way dependency `config_fields.py` already
# has on `matrix_view` (never the reverse — importing `patch_points` here
# would cycle back through nothing today, but the file boundary is drawn on
# WHERE A FIELD TABLE LIVES, not on which module happens to import cleanly).
#
# ONE NOTE PER FAMILY, not 24 hand-typed near-duplicates — `_FAMILY_NOTES`
# keyed the same way `FIELD_LABELS` is built, formatted with each id's own
# oscillator/shape-generator number and poke id so the topic still reads as
# a statement about ONE control, never the family in the abstract.
_FAMILY_NOTES: dict[str, str] = {
    "typ": ('idOscFilTyp{n} · poke {p} — {note}: which of 20 oscillators or '
            'filters slot {n} runs. The paired OPTION field\'s own meaning '
            'depends entirely on this choice.'),
    "opt": ('idOscFilOpt{n} · poke {p} — {note}: a filter cascade count '
            '(1-4), a named variant (PWM/Phase/Decay/Ladder types, the vendor '
            'editor\'s own menu words), or nothing at all — the row is '
            'omitted — for a type the header gives no option for.'),
    "ex": ('idFilEx{n} · poke {p} — {note}. The vendor editor\'s own note: '
           'extreme only for filters — not meaningful for a non-filter TYPE.'),
    "sgtyp": ('idSgTyp{n} · poke {p} — {note}: how shape generator {n} '
              'cycles: continuous, single-shot, driven directly by an '
              'incoming phase, or paired as a dual generator (Na/Nb).'),
}

#: `{note}` above is the header's own line on the FIRST id of each family —
#: the one it annotates — read from the derived copy at import, never
#: transcribed here.
_FAMILY_SOURCE: dict[str, str] = {
    "typ": "idOscFilTyp1", "opt": "idOscFilOpt1", "ex": "idFilEx1", "sgtyp": "idSgTyp1"}

#: The two Row ids and the two standalone ids each get their own note rather
#: than a family template — there is only one of each.
_SINGLE_NOTES: dict[int, str] = {
    106: 'idRowTyp1 · poke 106 — {note}: which signal the AudioLR matrix '
         'row carries: Audio L/R, Tap 1+2, or a mono mix of the two.',
    107: 'idRowTyp2 · poke 107 — {note}: which signal the SubLR matrix row '
         'carries: Submix Return L/R, Tap 3+4, Audio L/R, or a mono mix.',
    TIME_SEL: 'idTimeSel · poke 105 — {note} — the header names the formula '
              'and no ceiling, so the reading stays the honest step number.',
    108: 'idAliasDelay · poke 108 — {note}.',
}
_SINGLE_SOURCE: dict[int, str] = {
    106: "idRowTyp1", 107: "idRowTyp2", TIME_SEL: "idTimeSel", 108: "idAliasDelay"}


def _config_field_note(poke_id: int) -> str:
    """One editable id's help note — the family template for the 19 ids
    that have one, the standalone note for the 5 that do not."""
    if poke_id in _SINGLE_NOTES:
        return _SINGLE_NOTES[poke_id].format(
            note=haken_header.note(_SINGLE_SOURCE[poke_id]))
    n = OSCILLATOR_OF.get(poke_id) or (poke_id - 99)   # SgTyp: 100->1 .. 104->5
    if 72 <= poke_id <= 76:
        family = "typ"
    elif 77 <= poke_id <= 81:
        family = "opt"
    elif 82 <= poke_id <= 86:
        family = "ex"
    else:
        family = "sgtyp"
    return _FAMILY_NOTES[family].format(
        n=n, p=poke_id, note=haken_header.note(_FAMILY_SOURCE[family]))


#: One topic per editable id — `#config-field-<pokeId>`, the numeric id
#: rather than a string key (unlike formula fields, these have none): every
#: `HelpChip` in the CONFIG editor aims at one of these.
CONFIG_FIELD_HELP: tuple[dict, ...] = tuple(
    {"kind": "topic", "group": "config", "name": FIELD_LABELS[poke_id],
     "note": _config_field_note(poke_id), "category": "",
     "topic": f"#config-field-{poke_id}"}
    for poke_id in EDITOR_IDS)
