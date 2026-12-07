#!/usr/bin/env python3
"""Write a designed matrix patch into the instrument a RUNNING panel holds.

A patch (scripts/patches/*.json) is a base preset plus edits: patch points,
stream-20 config ids, and whole formulas copied at run time from captures in
the private osmose-data checkout, with named fields overridden. Nothing is
stored on the instrument: recalling the base preset is the undo.

Usage:

    load_matrix_patch.py plan  PATCH                 # NO HARDWARE - what would be sent
    load_matrix_patch.py load  PATCH --socket PATH   # recall the base, write, read back
    load_matrix_patch.py undo  PATCH --socket PATH   # recall the base

PATH is the panel's control socket, usually forwarded from the Pi:

    ssh -N -L /tmp/osmose.ctl:/run/osmose/osmose.ctl -o ConnectTimeout=10 synthpi.local
"""
# load_matrix_patch.py - 2026-12-07.
#
# THE ORDER IS THE SAFETY ARGUMENT. Formulas are written FIRST, while no cell
# names them - the only formula write ever measured here was into a formula the
# patch did not use - and in the order the device itself transmits the ids,
# which is the one order known to satisfy the header's precedence rules
# (docs/EAGANMATRIX_FORMULAS.md, question 6). Config next, then cells, and the
# name last of all - see `messages`.
#
# IT HOLDS `yield` FOR THE WHOLE RUN. The matrix row and column are a cursor
# the device's own dumps move, so the panel's idle poll must not be asking for
# one in the middle of a write. The panel shows REMOTE and re-reads afterwards.
#
# NOTHING ACKNOWLEDGES A WRITE, so the run ends by asking for the
# configuration, and for each written formula, and comparing. A mismatch is
# reported, the patch is sent again (see `ATTEMPTS`), and the exit code is 1
# only if it never reads back whole.
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import mido
from preset_capture import load_dump

from osmose.store.presets import PRESET_ARCHIVE
from osmose.wire import haken, matrix_names
from osmose.wire.dump import Cell, Dump, decode

#: About how many messages go in one burst, and the pause after it. MEASURED,
#: 2026-12-07: at 24 and 60 ms the first burst landed and the cells in the
#: second did not, on every attempt; at 4 and 120 ms - one cell, or two pokes,
#: at a time - nine cells of nine landed first time.
CHUNK = 4
CHUNK_PAUSE_S = 0.12
#: The wire has gone quiet when nothing has arrived for this long.
QUIET_S = 1.5
PATIENCE_S = 20.0
#: How many times a load sends the patch before it gives up on the read-back.
ATTEMPTS = 3

FORMULA_ID = {matrix_names.formula_name(i): i for i in range(128)}


def formula_letter(selector: int) -> str:
    return "ABCDEFGHIJKLMNOPQRSTUV"[(selector - 1) % 22] + ("'" if selector > 22 else "")


def resolve(patch: dict, archive: Path = PRESET_ARCHIVE) -> dict:
    """The patch with every formula turned into `{id: value}` in WIRE ORDER,
    and cells into `{(row, col): Cell}`."""
    formulas: dict[int, dict[int, int]] = {}
    for sel, spec in patch.get("formulas", {}).items():
        source, _ = load_dump(archive / f"{spec['from']}.json")
        block = dict(source.formulas[int(spec["selector"])])
        for name, value in spec.get("set", {}).items():
            if FORMULA_ID.get(name) not in block:
                raise SystemExit(f"formula {sel}: no field {name!r} in {spec['from']}")
            block[FORMULA_ID[name]] = int(value)
        formulas[int(sel)] = block
    cells = {(c["row"], c["col"]): Cell(value=c["value"], muted=c.get("muted", False),
                                        dec_hi=c.get("dec_hi", 0), dec_lo=c.get("dec_lo", 0))
             for c in patch.get("cells", [])}
    config = {int(k): int(v["value"]) for k, v in patch.get("config", {}).items()}
    return {"formulas": formulas, "cells": cells, "config": config,
            "name": patch.get("rename", {}).get("name"),
            "control_text": patch.get("rename", {}).get("control_text")}


def refusals(want: dict, base: Dump) -> list[str]:
    """Why this patch may not be written over `base` - empty when it may."""
    out = []
    in_use = {c.value for c in base.cells.values() if 1 <= c.value <= 44}
    for sel in want["formulas"]:
        if sel in in_use:
            out.append(f"formula {formula_letter(sel)} is used by the base preset's cells")
    for (row, col), cell in want["cells"].items():
        if 1 <= cell.value <= 44 and cell.value not in want["formulas"] \
                and cell.value not in in_use:
            out.append(f"cell {row},{col} names formula {formula_letter(cell.value)}, "
                       "which neither the base nor this patch defines")
    return out


def messages(want: dict) -> list[mido.Message]:
    """Everything a load sends after the recall: formulas, config, cells."""
    out: list[mido.Message] = []
    for sel, block in want["formulas"].items():
        out.append(haken.control(haken.CC.FORM_SEL, sel, channel=haken.CH_CONFIG))
        for poke_id, value in block.items():
            out += haken.poke(haken.Stream.FORM_POKE, poke_id, value)
    for poke_id, value in want["config"].items():
        out += haken.poke(haken.Stream.MAT_POKE, poke_id, value)
    # EVERY CELL STATES ITS OWN ROW AND COLUMN. `haken.cell_writes` leaves a
    # repeated one out, which is right for one burst and wrong here: see
    # `Wire.send`, which may pause between any two cells.
    for (row, col), c in sorted(want["cells"].items()):
        out += haken.set_cell(row, col, c.value, muted=c.muted,
                              dec_hi=c.dec_hi, dec_lo=c.dec_lo)
    # THE NAME AND THE MACRO LABELS GO LAST, AND IT IS NOT TIDINESS. The
    # instrument answers a new name with a whole dump of its own, and a dump
    # moves the matrix cursor: with the name ahead of them, two or three cells
    # of nine landed nowhere on every attempt (2026-12-07). Builders read out
    # of the header, first sent that day; they describe the edit buffer and
    # store nothing.
    if want.get("name"):
        out += haken.set_name(want["name"])
    if want.get("control_text"):
        out += haken.set_control_text(want["control_text"])
    return out


def differences(want: dict, got: Dump) -> list[str]:
    """Cells and config the read-back disagrees about. Formulas are compared
    separately, one dump each."""
    out = []
    for (row, col), cell in sorted(want["cells"].items()):
        have = got.cells.get((row, col), Cell(value=0))
        if cell.value == 0:
            if have.value != 0:
                out.append(f"cell {row},{col}: wanted empty, holds {have.value}")
        elif (have.value, have.muted, have.dec_hi, have.dec_lo) != \
                (cell.value, cell.muted, cell.dec_hi, cell.dec_lo):
            out.append(f"cell {row},{col}: wanted {cell}, holds {have}")
    for poke_id, value in want["config"].items():
        if got.matrix.get(poke_id) != value:
            out.append(f"config {matrix_names.matrix_name(poke_id)}: wanted {value}, "
                       f"holds {got.matrix.get(poke_id)}")
    if want.get("name") and got.preset_name.strip() != want["name"]:
        out.append(f"name: wanted {want['name']!r}, holds {got.preset_name!r}")
    if want.get("control_text") and got.control_text.strip() != want["control_text"].strip():
        out.append(f"control text: wanted {want['control_text']!r}, holds {got.control_text!r}")
    return out


def formula_differences(sel: int, block: dict[int, int], got: Dump) -> list[str]:
    have = got.formulas.get(sel)
    if have is None:
        return [f"formula {formula_letter(sel)}: the instrument did not describe it"]
    return [f"formula {formula_letter(sel)} {matrix_names.formula_name(i)}: "
            f"wanted {v}, holds {have.get(i)}"
            for i, v in block.items() if have.get(i) != v]


def describe(want: dict, base: Dump) -> list[str]:
    lines = []
    for (row, col), cell in sorted(want["cells"].items()):
        had = base.cells.get((row, col), Cell(value=0)).value
        verb = "clear " if cell.value == 0 else "create" if had == 0 else "change"
        lines.append(f"  {verb} {haken.MATRIX_ROWS[row]:>9} -> {haken.MATRIX_COLUMNS[col]:<8} "
                     f"{had} -> {cell.value}" + (f" (.{cell.dec_hi:02d})" if cell.value == 49 else ""))
    for poke_id, value in want["config"].items():
        lines.append(f"  config {matrix_names.matrix_name(poke_id)}: "
                     f"{base.matrix.get(poke_id)} -> {value}")
    for sel, block in want["formulas"].items():
        lines.append(f"  formula {formula_letter(sel)}: {len(block)} ids")
    return lines


# -- the wire ----------------------------------------------------------------

class Wire:
    def __init__(self, socket_path: str) -> None:
        from osmose.wire.ports import OSMOSE_HAKEN
        from osmose.wire.proxy_transport import connect_unix
        self._t = connect_unix(socket_path, port_label=OSMOSE_HAKEN.label)

    def send(self, msgs: list[mido.Message]) -> None:
        """In bursts of about CHUNK, with a pause between - and A BURST NEVER
        ENDS INSIDE A WRITE. A cell is a row, a column and then a value, and a
        poke is a stream select and then its pair; split across the pause, the
        value landed nowhere (two cells of nine, every attempt, 2026-12-07)."""
        sent = 0
        for m in msgs:
            _permitted(m)
            opens = m.type == "control_change" and m.channel == haken.CH_CONFIG \
                and m.control in (haken.CC.ROW, haken.CC.STREAM, haken.CC.FORM_SEL)
            if opens and sent >= CHUNK:
                time.sleep(CHUNK_PAUSE_S)
                sent = 0
            self._t.send(m)
            sent += 1
        time.sleep(CHUNK_PAUSE_S)

    def until_quiet(self, at_least: int = 0) -> list[mido.Message]:
        """Everything that arrives until the wire has been quiet for QUIET_S -
        and, when `at_least` is given, not before that many have arrived."""
        got: list[mido.Message] = []
        started = last = time.monotonic()
        while True:
            fresh = [m for m in self._t.poll() if m.type != "active_sensing"]
            now = time.monotonic()
            if fresh:
                got += fresh
                last = now
            elif now - last > QUIET_S and len(got) >= at_least:
                return got
            if now - started > PATIENCE_S:
                return got
            if not self._t.is_open:
                raise SystemExit("the control socket closed")
            time.sleep(0.02)

    def ask(self, before: list[mido.Message] = ()) -> Dump:
        self.send([*before, haken.request_config_dump()])
        return decode(self.until_quiet(at_least=100))

    def recall(self, base: dict) -> Dump:
        self.until_quiet()                      # anything already in flight
        self.send(haken.select_preset(base["bank"], base["program"]))
        self.until_quiet(at_least=100)          # the dump the recall volunteers
        dump = self.ask()                       # ...and one asked for after it
        if dump.preset_name.strip() != base["name"]:
            raise SystemExit(f"recalled {base['bank']}:{base['program']} and the instrument "
                             f"says {dump.preset_name!r}, not {base['name']!r} - nothing written")
        return dump

    def close(self) -> None:
        time.sleep(0.2)                         # let the last batch flush
        self._t.close()


def _permitted(m: mido.Message) -> None:
    """This script sends a recall, a formula selector, pokes, patch points and
    a dump request. Anything else is a bug here, and `matBegPos` turns the next
    selection into a MOVE."""
    ok = (m.type == "program_change" and m.channel == haken.CH_CONTROL) \
        or (m.type == "control_change" and m.channel == haken.CH_CONTROL
            and m.control == haken.CC.BANK_H) \
        or (m.type == "polytouch" and m.channel == haken.CH_CONFIG) \
        or (m.type == "control_change" and m.channel == haken.CH_CONFIG and (
            m.control in (haken.CC.FORM_SEL, haken.CC.ROW, haken.CC.COL, haken.CC.MAT_DEC_LO,
                          haken.CC.MAT_DEC_HI, haken.CC.MAT_VAL, haken.CC.STREAM)
            or (m.control == haken.CC.MAT_OP
                and m.value in (haken.MatOp.SET_MUTE, haken.MatOp.CLEAR_MUTE))
            or (m.control == haken.CC.TASK and m.value == haken.Task.CONFIG_TO_MIDI)))
    if not ok:
        raise SystemExit(f"refusing to send {m}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("verb", choices=("plan", "load", "undo"))
    ap.add_argument("patch", type=Path)
    ap.add_argument("--socket", help="the panel's control socket")
    args = ap.parse_args(argv)
    patch = json.loads(args.patch.read_text())
    base = patch["base"]

    if args.verb == "plan":
        want = resolve(patch)
        dump, _ = load_dump(PRESET_ARCHIVE / f"{base['bank']}-{base['program']:03d}.json")
        print(f"{patch['name']} over {base['name']} ({base['bank']}:{base['program']})")
        print("\n".join(describe(want, dump)))
        print(f"  {len(messages(want))} messages")
        for why in refusals(want, dump):
            print(f"  REFUSED: {why}")
        return 1 if refusals(want, dump) else 0

    if not args.socket:
        ap.error(f"{args.verb} needs --socket")
    wire = Wire(args.socket)
    try:
        dump = wire.recall(base)
        print(f"recalled {dump.preset_name!r}: {len(dump.cells)} cells")
        if args.verb == "undo":
            return 0
        want = resolve(patch)
        if refusals(want, dump):
            print("\n".join(f"REFUSED: {w}" for w in refusals(want, dump)))
            return 1
        print("\n".join(describe(want, dump)))
        # A WRITE CAN BE DROPPED - two were in one day, a formula field and a
        # cell - and nothing but the read-back says so. So the whole patch is
        # sent again when it disagrees, out loud, and at most twice more.
        for attempt in range(1, ATTEMPTS + 1):
            wire.send(messages(want))
            wrong = differences(want, wire.ask())
            for sel, block in want["formulas"].items():
                select = haken.control(haken.CC.FORM_SEL, sel, channel=haken.CH_CONFIG)
                wrong += formula_differences(sel, block, wire.ask([select]))
            if not wrong:
                print("read back: everything written is there"
                      + (f" (on attempt {attempt})" if attempt > 1 else ""))
                return 0
            print("\n".join(wrong))
            if attempt < ATTEMPTS:
                print(f"attempt {attempt} did not land whole - sending the patch again")
        return 1
    finally:
        wire.close()


if __name__ == "__main__":
    sys.exit(main())
