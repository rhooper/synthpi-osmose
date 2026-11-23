################################################################################
# setting_state.py — what a saved setting HOLDS, and how it becomes JSON.
#
# A setting is the owner's own tweak of a preset: the knobs, the patch points,
# the CONFIG ids and the formula pokes that differ from what the preset loads
# with. The store keeps `state` as an opaque dict (`PresetDatabase.save_setting`
# is handed one and gives it back) and the engine builds and applies one; this
# module is the only place that knows its shape, so neither of them has to.
#
# THE KEYS ARE THE WHOLE REASON THE CODING IS HERE. JSON has no integer keys
# and no tuple keys, and nothing raises when they arrive as strings: a config
# id comes back `"40"`, a patch point `"13,13"`, and a lookup by the int then
# misses without a word. `to_json` writes strings and `from_json` coerces every
# one back, and `tests/test_setting_capture.py` round-trips all four maps.
#
# `v` IS THE SHAPE'S VERSION, and an unknown one is REFUSED rather than read
# on a guess: a setting that applied half of itself is worse than one that
# said it could not be read.
################################################################################

from dataclasses import dataclass, field

from ..wire.dump import Cell

VERSION = 1


@dataclass(frozen=True)
class SettingState:
    """One captured setting. Every field is a copy the caller may keep.

    `knobs`     param id -> value in the param's OWN domain (a 14-bit macro is
                held at 14 bits). Preset-scoped params only; the instrument's
                own levels are never captured.
    `cells`     (row, col) -> the whole `Cell`, mute and decimals included.
    `config`    stream-20 id -> value, only the ids the CONFIG editor can write.
    `formulas`  ccFormSel -> {stream-19 poke id -> value}: the pokes WE sent,
                and nothing the formula already held.
    """

    knobs: dict[str, int] = field(default_factory=dict)
    cells: dict[tuple[int, int], Cell] = field(default_factory=dict)
    config: dict[int, int] = field(default_factory=dict)
    formulas: dict[int, dict[int, int]] = field(default_factory=dict)

    def to_json(self) -> dict:
        return {
            "v": VERSION,
            "knobs": {str(k): int(v) for k, v in self.knobs.items()},
            "cells": {f"{row},{col}": {"value": cell.value,
                                       "muted": cell.muted,
                                       "dec_hi": cell.dec_hi,
                                       "dec_lo": cell.dec_lo}
                      for (row, col), cell in self.cells.items()},
            "config": {str(k): int(v) for k, v in self.config.items()},
            "formulas": {str(sel): {str(pid): int(v) for pid, v in pokes.items()}
                         for sel, pokes in self.formulas.items()},
        }

    @classmethod
    def from_json(cls, data: dict) -> SettingState:
        version = data.get("v")
        if version != VERSION:
            raise ValueError(f"a setting of version {version!r} cannot be "
                             f"read; this build reads version {VERSION}")
        cells = {}
        for key, raw in (data.get("cells") or {}).items():
            row, col = (int(part) for part in key.split(","))
            cells[(row, col)] = Cell(value=int(raw["value"]),
                                     muted=bool(raw.get("muted", False)),
                                     dec_hi=int(raw.get("dec_hi", 0)),
                                     dec_lo=int(raw.get("dec_lo", 0)))
        return cls(
            knobs={str(k): int(v) for k, v in (data.get("knobs") or {}).items()},
            cells=cells,
            config={int(k): int(v) for k, v in (data.get("config") or {}).items()},
            formulas={int(sel): {int(pid): int(v) for pid, v in pokes.items()}
                      for sel, pokes in (data.get("formulas") or {}).items()},
        )
