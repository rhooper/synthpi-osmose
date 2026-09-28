################################################################################
# matrix_modules.py — the 61 destination columns, grouped the way an ARP 2600
# groups its jacks: named function blocks, a handful of ports each.
#
# `docs/superpowers/specs/2026-08-05-modular-matrix-editor-design.md` (removed
# 2026-08-11 — `git log --diff-filter=D --name-only -- <path>`) §3.1 is
# the argument for why: `ribbon.SECTION_OF`'s five sections are too coarse to
# read as modules (BANK alone is 24 columns) and `matrix_view.GROUPS` groups a
# different 72-item dataset (the stream-20 CONFIGURATION, not the patch). What
# is fine enough is already sitting in `haken.MATRIX_COLUMNS`'s own
# construction — read as instances rather than as one flat list of 61, it is
# seventeen named families, matching the seventeen source rows in
# `haken.MATRIX_ROWS`.
#
# TRANSCRIPTION, NOT INVENTION, twice over. The module/port NAMES below are
# read straight off `haken.MATRIX_COLUMNS`'s own `f"OscFil{part}{n}"` etc.
# construction — this file states the grouping, not new names. And the ICON
# each port carries (`icon`, a short string `MatrixPortIcon.qml` draws a small
# vector glyph for) is licensed by the vendor's own one-line note for that
# column or row — `haken.MATRIX_COLUMN_NOTES` / `MATRIX_ROW_NOTES` — never by
# a meaning invented here. Where the header stops speaking (bank columns 2..8
# carry no note beyond "Bank X, column N") the icon stops too: `slot` is a
# plain, meaning-free glyph for exactly the columns the header declines to
# explain, matching the discipline `haken.py`'s own `MATRIX_COLUMN_NOTES`
# states for the same columns ("Filling the other seven with a guess... would
# be an invention in the vendor's voice").
#
# Pure and Qt-free, like `ribbon.py` and `patch_points.py` beside it. It turns
# `haken.MATRIX_COLUMNS`/`MATRIX_ROWS` into something a caller can render and
# knows nothing about how it is drawn.
#
# ---------------------------------------------------------------------------
# WHERE THIS FILE HAS BEEN, because it is not where it was written.
#
#   It lived at `osmose/core/matrix_modules.py` until 2026-08-11, when the
#   MODULES matrix-editor prototype it was built for was removed wholesale
#   (commit `e35dc0ba`) — deliberately, the owner redesigning that editor from
#   scratch rather than reverting working code. This table went with the
#   editor as collateral: it is not editor code, it is a TRANSCRIPTION of the
#   vendor's own column and row notes, and nothing about it was superseded.
#
#   Restored here on 2026-08-12, unchanged apart from the two import lines
#   below, for `gen_preset_blocks.py`. Retrieved with
#   `git show e35dc0ba^:osmose/core/matrix_modules.py`, then executed against
#   the tree as it stands: it imports clean and every one of its own asserts
#   still passes, so nothing in `haken.py` or `ribbon.py` has drifted from it
#   in the meantime.
#
#   It sits under `scripts/` rather than back in `osmose/` at the
#   owner's explicit call: this is tooling, and nothing returns to the package
#   while that editor is being redesigned. The cost is real and worth naming —
#   a table describing the wire now lives outside the package that owns the
#   rest of the wire vocabulary, so if `haken.MATRIX_COLUMNS` ever changes,
#   the asserts below are what will say so, and they only run when something
#   imports this.
#
#   The QML that drew the icons (`MatrixPortIcon.qml`) went in the same
#   commit; `gen_preset_blocks.py` re-draws every glyph as SVG, from that
#   file's own 16x16 canvas geometry.
################################################################################

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# No E402 suppression is owed above: the only statement before these imports
# is a CALL, and E402 permits a call while refusing an assignment (see
# CLAUDE.md's own trap). Naming a `ROOT` variable first, the way the sibling
# scripts do, is what would need one.
from osmose.core.ribbon import COLUMNS, SECTION_OF, SECTIONS
from osmose.wire import haken


class _Port(tuple):
    """One destination PORT: its short on-panel label, the
    `haken.MATRIX_COLUMNS` name it resolves to (so the column INDEX is
    derived rather than typed twice), and its icon kind. See
    `MatrixPortIcon.qml` for what each kind draws; `""` means no icon is owed
    by the header (a bank slot 2..8)."""

    __slots__ = ()

    def __new__(cls, label: str, column_name: str, icon: str = ""):
        return super().__new__(cls, (label, column_name, icon))

    @property
    def label(self) -> str:
        return self[0]

    @property
    def column_name(self) -> str:
        return self[1]

    @property
    def icon(self) -> str:
        return self[2]


#: THE 17 DESTINATION MODULES, in the order
#: `2026-08-05-modular-matrix-editor-design.md` (removed 2026-08-11; git
#: history) §3.1 lists them. Each port's
#: `column_name` is resolved against `haken.MATRIX_COLUMNS` below and asserted
#: to cover every real column exactly once — see the assertions at the bottom.
#:
#: ICONS, per the owner's brief (2026-08-05) — one family per port kind, never
#: finer than what `MATRIX_COLUMN_NOTES` actually says:
#:   in       "...Input" columns — an arrow INTO the port.
#:   freq     "...Frequency" columns — a small wave.
#:   band     "...Bandwidth" columns — a band-pass shape.
#:   pan      the Master module's five ports — a left/right pan mark, biased
#:            by the port's own position (SL/L lean left, SR/R lean right, SM
#:            centred) — "L/R pan glyphs for the Master ports", verbatim.
#:   mix      the two Convolution modules' ports (index and mix alike) — "a
#:            mix/blend glyph for the two Convolution modules", verbatim.
#:   loop     the Recirculator's two ports — "a loop/feedback glyph", verbatim.
#:   trigger  Shape Generator "Trigger" ports — "a trigger/pulse glyph".
#:   bank_X   a bank's FIRST column (X is a/b/c) — the one column of eight the
#:            header actually names ("idBankX selects the bank's function").
#:   slot     a bank's other seven columns — the header has nothing to say
#:            about them, so the icon says nothing either.
DESTINATION_MODULES: tuple[tuple[str, tuple[_Port, ...]], ...] = (
    ("Master", (
        _Port("SL", "SL", "pan_left"),
        _Port("SR", "SR", "pan_right"),
        _Port("SM", "SM", "pan_center"),
        _Port("L", "L", "pan_left"),
        _Port("R", "R", "pan_right"),
    )),
    ("Convolution 1", (
        _Port("In", "CnvI1", "mix"),
        _Port("Mix", "CnvM1", "mix"),
    )),
    ("Convolution 2", (
        _Port("In", "CnvI2", "mix"),
        _Port("Mix", "CnvM2", "mix"),
    )),
    ("Recirculator", (
        _Port("1", "ReciR1", "loop"),
        _Port("2", "ReciR2", "loop"),
    )),
    *(
        (f"Osc/Filter {n}", (
            _Port("In", f"OscFilIn{n}", "in"),
            _Port("F", f"OscFilF{n}", "freq"),
            _Port("B", f"OscFilB{n}", "band"),
        ))
        for n in range(1, 6)
    ),
    *(
        (f"Bank {bank}", (
            _Port("1", f"{bank}1", f"bank_{bank.lower()}"),
            *(_Port(str(i), f"{bank}{i}", "slot") for i in range(2, 9)),
        ))
        for bank in "ABC"
    ),
    *(
        (f"Shape Gen {n}", (
            _Port("F", f"SgF{n}", "freq"),
            _Port("T", f"SgT{n}", "trigger"),
        ))
        for n in range(1, 6)
    ),
)

assert len(DESTINATION_MODULES) == 17, \
    "seventeen destination modules, matching the seventeen source rows"

#: `column index -> (module index, port index)`. Built once, off the
#: `column_name`s above resolved against `haken.MATRIX_COLUMNS` — DERIVED
#: rather than typed as a second set of numbers, for `patch_points._chain_
#: source`'s own reason: an index computed by hand is a claim that cannot be
#: checked, and a table that gains an entry the day this drifts would silently
#: mean something else.
_module_of_column: list[tuple[int, int] | None] = [None] * COLUMNS
for _mi, (_name, _ports) in enumerate(DESTINATION_MODULES):
    for _pi, _port in enumerate(_ports):
        _col = haken.MATRIX_COLUMNS.index(_port.column_name)
        assert _module_of_column[_col] is None, (
            f"column {_col} ({_port.column_name}) claimed by two ports")
        _module_of_column[_col] = (_mi, _pi)
MODULE_OF_COLUMN: tuple[tuple[int, int] | None, ...] = tuple(_module_of_column)
del _module_of_column, _mi, _name, _ports, _pi, _port, _col

#: The one column no module claims — "no column selected" is not a
#: destination at all (`ribbon.py`'s own `SECTION_OF` calls it `separator`).
SEPARATOR_COLUMN = haken.MATRIX_COLUMNS.index("Sep")

assert MODULE_OF_COLUMN[SEPARATOR_COLUMN] is None, \
    "the separator column names no module"
assert sum(1 for m in MODULE_OF_COLUMN if m is None) == 1, (
    "the separator is the ONLY column no module claims — every other real "
    "column must belong to exactly one module port")
assert sum(len(ports) for _, ports in DESTINATION_MODULES) == COLUMNS - 1, \
    "every real column (all but the separator) must be a port exactly once"


#: THE 17 SOURCE ROWS' OWN ICONS, aligned with `haken.MATRIX_ROWS`. Licensed
#: the same way: the word actually used in `MATRIX_ROW_NOTES` is what a row's
#: icon may draw.
#:
#:   noise     "noise samples source row" — a scatter of dots.
#:   out       "Nth oscillator/filter's OUTPUT row" — an arrow OUT, the mirror
#:             of a destination "in" port's arrow.
#:   bank_X    "Bank X output row" — the owner's "distinct fills for
#:             BankA/B/C", read here as distinct SHAPES (circle/square/
#:             triangle): three near-identical fills are not reliably told
#:             apart at a 14px monochrome glyph, and a shape is.
#:   in_left/  "external audio input signal L/R" — the same arrow-in family
#:   in_right  the destination Input ports wear, oriented per channel.
#:   mix       "submix audio L/R" — "sub-MIX", the same family the two
#:             Convolution ports wear.
#:   node      "1st/2nd Direct Row" — "a plain node/dot", verbatim.
#:   negate    "Negative Direct Row" — "a negation mark", verbatim.
#:   multiply  "Multiply Row" — "×", verbatim.
ROW_ICONS: tuple[str, ...] = (
    "noise",
    "out", "out", "out", "out", "out",
    "bank_a", "bank_b", "bank_c",
    "in_left", "in_right",
    "mix", "mix",
    "node", "node",
    "negate",
    "multiply",
)
assert len(ROW_ICONS) == len(haken.MATRIX_ROWS), \
    "a row is drawn and unillustrated"


def module_for_column(column: int) -> tuple[str, str, str] | None:
    """`(module name, port label, icon)` for one `ccCol`, or `None` for the
    separator column. Out of range answers `None` too, for `Point`'s own
    reason: a decode cannot produce one, but a hand-built address might."""
    if not 0 <= column < COLUMNS:
        return None
    found = MODULE_OF_COLUMN[column]
    if found is None:
        return None
    module_index, port_index = found
    name, ports = DESTINATION_MODULES[module_index]
    port = ports[port_index]
    return (name, port.label, port.icon)


def row_icon(row: int) -> str:
    """The icon `row` (`ccRow`) wears, or "" out of range."""
    return ROW_ICONS[row] if 0 <= row < len(ROW_ICONS) else ""


#: `ribbon.SECTION_OF`'s five real sections, mapped onto the `Theme` category
#: a module's box, title and (v3) cable colour actually wear. TRANSCRIBED off
#: `MatrixModuleBox.qml`'s own local `sectionCategory()` switch, which predates
#: this table and stays exactly as it is — this is a SECOND reader of the same
#: mapping (v3's cable colour, `MatrixModules.qml`'s `cableColour()`), not a
#: replacement for the QML one, so the single Python source of truth sits
#: beside the original rather than forcing a QML file that owns no read/write
#: state of its own to import a second module for one lookup. `separator`
#: never reaches here — no module's ports resolve to it (asserted below).
SECTION_CATEGORY: dict[str, str] = {
    "master": "level",
    "effects": "mix",
    "filter": "filter",
    "bank": "tone",
    "shape": "time",
}
assert set(SECTION_CATEGORY) == set(SECTIONS) - {"separator"}, (
    "a ribbon section gained or lost a name and this table did not follow")


def as_records() -> list[dict]:
    """`DESTINATION_MODULES`, flattened into plain dicts.

    Named `as_qml()` until 2026-08-12, when the QML that read it was removed
    with the MODULES editor (see this file's own header). The SHAPE is
    unchanged and still useful — `gen_preset_blocks.py` builds its module
    boxes off it — so only the name moved.

    One dict per module: `{"name", "section", "category", "ports": [{"label",
    "column", "icon"}, ...]}`. `section` is `ribbon.SECTION_OF` at the
    module's own first port — safe because every module's ports sit inside
    one section by construction (asserted below), the same fact that lets the
    badge, the grid and this table all colour a column identically.

    `category` JOINED 2026-08-07, for `MatrixModules.qml`'s own v3 cable
    colour (`docs/superpowers/specs/2026-08-07-matrix-v3-modular-rework-
    design.md`, removed 2026-08-11 — git history — §5.1) — `SECTION_CATEGORY[section]`, so a caller never has to
    re-derive the `Theme` category from the raw section name a second time.
    """
    out = []
    for name, ports in DESTINATION_MODULES:
        first_col = haken.MATRIX_COLUMNS.index(ports[0].column_name)
        section = SECTION_OF[first_col]
        out.append({
            "name": name,
            "section": section,
            "category": SECTION_CATEGORY[section],
            "ports": [
                {"label": p.label,
                 "column": haken.MATRIX_COLUMNS.index(p.column_name),
                 "icon": p.icon}
                for p in ports
            ],
        })
    return out


# Every module's ports really do share one section — checked once at import,
# the same discipline `haken.py`'s own assertions follow, so a table edit that
# breaks it fails on the first import rather than as a colour nobody explained.
for _name, _ports in DESTINATION_MODULES:
    _sections = {SECTION_OF[haken.MATRIX_COLUMNS.index(p.column_name)]
                 for p in _ports}
    assert len(_sections) == 1, (
        f"module {_name!r} spans more than one ribbon section: {_sections}")
del _name, _ports, _sections
