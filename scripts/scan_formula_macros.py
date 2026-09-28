#!/usr/bin/env python3
"""Scan the real library for a formula whose X/Y/Z macro is not "none".

    python3 scripts/scan_formula_macros.py run
    python3 scripts/scan_formula_macros.py run --banks 34
    python3 scripts/scan_formula_macros.py run --start 34:76
    python3 scripts/scan_formula_macros.py run --port 'Osmose Port 2'

STOPS AT THE FIRST HIT, and prints which preset, which formula, which axis,
which macro. This is a falsification check, not a full deep scan — see
`docs/superpowers/specs/archive/2026-08-09-formula-value-editor-redesign-design.md`'s
sibling design (a full "read every preset's every formula" pass costs ~2.5
hours for the whole library, per `docs/EAGANMATRIX_FORMULAS.md` §6). This
script exists to answer one narrower question cheaply: "does ANY formula
anywhere in the real library actually use a knob macro (i..vi) or an
extended one (m7..m90) on X, Y or Z" — the observation that prompted it was
"axes X/Y/Z macro are always none" — and it can stop the instant the answer
is yes, rather than walking the whole library regardless.

WHAT IT SENDS, per preset: bank select + program change (the recall), then
`ccTask configToMidi` — one ordinary dump, no `ccFormSel` yet, since which
formulas a preset uses is free from `Dump.cells` (`patch_points.points()`).
Then, per DISTINCT formula the preset's cells reference: `ccFormSel` +
`ccTask configToMidi` — the identical two messages `Engine.request_formula`
sends — decoded and checked via `dump.formula_macros()` for any of X/Y/Z
being nonzero (0 is "none"; `docs/EAGANMATRIX_FORMULAS.md` §5).

PRECONDITIONS, same as `capture_raw.py`'s own:

  * the surface app (or `scan_presets.py`) must NOT be running — the port
    has one exclusive holder, and two askers interleaving corrupts both
    answers. `refuse_if_busy` below checks for both by name.
  * `usb haken mode` must be `2/3 note & matrix`, and MIDI/Thru on MIDI.

Deliberately leaner than `capture_raw.py`: nothing here is PERSISTED — no
`PresetDatabase`, no `RawCapture`, no doubled-capture retry logic — because
this script's only job is to print and stop, never to write a row. A slot
that answers oddly is skipped and logged rather than retried, since a
missed preset costs nothing here that re-running later does not fix.

Created 2026-08-09, for one question asked directly: is the "axes always
read none" observation actually true of the real library, or a display
fault. `docs/EAGANMATRIX_FORMULAS.md` §5 already answers YES for one
capture ("the analog", formula A: Y and Z both use macro i) — this script
checks the REST of the real 609-preset library the same way, live.
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.core.patch_points import points, value_kind  # noqa: E402
from osmose.core.timing import (  # noqa: E402
    SCAN_QUIET_S,
    SCAN_SETTLE_S,
    SCAN_SLOT_TIMEOUT_S,
)
from osmose.store.presets import ALL_BANKS  # noqa: E402
from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import decode, formula_macros  # noqa: E402
from osmose.wire.matrix_names import macro_label  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN  # noqa: E402

# The same lock capture_raw.py/scan_presets.py/the app all take.
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

# The DSP ping. Never sent on any channel — refused at the send, same as
# capture_raw.py's own guard.
DSP_PING = int(haken.CC.MACRO_46_88)

POLL_S = 0.0002
GRACE_S = 0.25
NO_TERMINATOR_S = 1.0


def _is_ccstream(raw) -> bool:
    return (len(raw) >= 2 and raw[0] == 0xB0 | haken.CH_CONFIG
            and raw[1] == int(haken.CC.STREAM))


def _is_terminator(raw) -> bool:
    return len(raw) >= 1 and raw[0] == 0xC0 | haken.CH_CONFIG


def _match(names: list[str], override: str | None) -> str | None:
    if override:
        found = [n for n in names if override.lower() in n.lower()]
        return found[0] if len(found) == 1 else None
    return OSMOSE_HAKEN.match(names)


class Link:
    """One connection to the Haken port. Trimmed from `capture_raw.py`'s own
    class of the same name — same recall/settle/quiet/collect shape, none
    of the capture-and-verify machinery this script has no use for."""

    def __init__(self, port: str | None = None) -> None:
        import rtmidi

        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        outs, ins = self.out.get_ports(), self.inp.get_ports()
        target_out, target_in = _match(outs, port), _match(ins, port)
        if target_out is None or target_in is None:
            raise SystemExit(
                f"no Osmose Haken port.\n  out: {outs}\n  in : {ins}\n\n"
                "  If an Osmose IS in that list, name the Haken one "
                "yourself — it is the SECOND of the pair: "
                "--port 'Osmose Port 2'")
        self.out.open_port(outs.index(target_out), name="scan_formula_macros")
        self.inp.open_port(ins.index(target_in), name="scan_formula_macros")
        self.inp.ignore_types(sysex=False, timing=True, active_sense=True)
        self.port_name = target_in
        self.reset()

    def reset(self) -> None:
        self.messages: list[list[int]] = []
        self._last_heard: float | None = None

    @property
    def now(self) -> float:
        return time.monotonic()

    def quiet_for(self) -> float:
        if self._last_heard is None:
            return float("inf")
        return self.now - self._last_heard

    def send(self, message: mido.Message) -> None:
        raw = list(message.bytes())
        if message.type == "control_change" and message.control == DSP_PING:
            raise SystemExit("refused to send CC 117 — the DSP ping.")
        self.out.send_message(raw)

    def send_all(self, messages) -> None:
        for message in messages:
            self.send(message)

    def recall(self, bank: int, program: int) -> None:
        self.send_all(haken.select_preset(bank, program))

    def ask_config(self) -> None:
        self.send(haken.request_config_dump())

    def ask_formula(self, selector: int) -> None:
        """`ccFormSel` FIRST, then the same `configToMidi` ask — the ordering
        that makes stream 19 arrive at all (`Engine.request_formula`'s own
        shape)."""
        self.send(haken.control(haken.CC.FORM_SEL, selector,
                                channel=haken.CH_CONFIG))
        self.send(haken.request_config_dump())

    def pump(self) -> int:
        item = self.inp.get_message()
        if item is None:
            return 0
        data, _delta = item
        self._last_heard = self.now
        try:
            mido.Message.from_bytes(data)
        except (ValueError, IndexError):
            return 0
        self.messages.append(list(data))
        return 1

    def listen(self, seconds: float) -> None:
        until = self.now + seconds
        while self.now < until:
            if not self.pump():
                time.sleep(POLL_S)

    def wait_until_finished(self, *, settle: float, quiet: float,
                            timeout: float) -> bool:
        started = self.now
        while self.now - started < settle:
            if not self.pump():
                time.sleep(POLL_S)
        while self.now - started < timeout:
            if self.pump():
                continue
            if self.quiet_for() >= quiet:
                return True
            time.sleep(POLL_S)
        return False

    def collect(self, timeout: float) -> list[list[int]]:
        self.messages = []
        started = self.now
        finished_at: float | None = None
        while self.now - started < timeout:
            if self.pump():
                if finished_at is None:
                    if _is_terminator(self.messages[-1]):
                        finished_at = self.now
                elif _is_ccstream(self.messages[-1]):
                    self.messages.pop()
                    break
                continue
            if finished_at is not None and self.now - finished_at >= GRACE_S:
                break
            if self.messages and self.quiet_for() >= NO_TERMINATOR_S:
                break
            time.sleep(POLL_S)
        return list(self.messages)

    def close(self) -> None:
        self.out.close_port()
        self.inp.close_port()


def decode_from(raw: list[list[int]]):
    return decode([mido.Message.from_bytes(bytes(b)) for b in raw])


def refuse_if_busy(link: Link) -> None:
    if SCAN_LOCK.exists():
        raise SystemExit(f"{SCAN_LOCK} exists — something else is driving "
                         "the Osmose. Stop it first.")
    for pattern in ("osmose.qt.app", "scan_presets.py", "capture_raw.py"):
        try:
            out = subprocess.run(["pgrep", "-f", pattern], capture_output=True,
                                 text=True, timeout=5, check=False)
        except (OSError, subprocess.SubprocessError):
            continue
        pids = [p for p in out.stdout.split() if p.strip() and int(p) != os.getpid()]
        if pids:
            raise SystemExit(f"{pattern} is already running (pid "
                             f"{', '.join(pids)}) — stop it first.")


def formulas_used(dump) -> list[int]:
    """Every DISTINCT formula selector this preset's cells reference, in
    reading order. `value_kind` filters to formula/formula_prime; a cell's
    own raw value IS the selector (`patch_points.formula_selector`)."""
    return sorted({p.value for p in points(dump.cells)
                  if value_kind(p.value) in ("formula", "formula_prime")})


def scan(link: Link, banks, start: tuple[int, int] | None) -> bool:
    """Walk the slots. Returns True the instant a non-none X/Y/Z macro is
    found — the caller stops there; False if every slot in `banks` was
    checked with no hit."""
    checked_formulas = 0
    for bank in banks:
        for program in range(128):
            if start is not None and (bank, program) < start:
                continue

            link.recall(bank, program)
            link.wait_until_finished(settle=SCAN_SETTLE_S, quiet=SCAN_QUIET_S,
                                     timeout=SCAN_SLOT_TIMEOUT_S)
            link.reset()
            link.ask_config()
            raw = link.collect(SCAN_SLOT_TIMEOUT_S)
            if not raw:
                print(f"  {bank}:{program:<3} -- no answer, skipping")
                continue
            dump = decode_from(raw)
            if not dump.preset_name or not dump.cells:
                print(f"  {bank}:{program:<3} -- announcement only, "
                      "skipping")
                continue

            selectors = formulas_used(dump)
            print(f"  {bank}:{program:<3} {dump.preset_name!r} -- "
                  f"{len(selectors)} formula(s): {selectors}", flush=True)

            for selector in selectors:
                link.wait_until_finished(settle=0.0, quiet=SCAN_QUIET_S,
                                         timeout=SCAN_SLOT_TIMEOUT_S)
                link.reset()
                link.ask_formula(selector)
                raw2 = link.collect(SCAN_SLOT_TIMEOUT_S)
                if not raw2:
                    print(f"    formula {selector}: no answer")
                    continue
                dump2 = decode_from(raw2)
                block = dump2.formulas.get(selector)
                if not block:
                    print(f"    formula {selector}: no stream-19 in the "
                          "reply (cursor may have missed)")
                    continue
                checked_formulas += 1
                macros = formula_macros(block)
                hits = {axis: value for axis, value in macros.items() if value}
                print(f"    formula {selector}: macros {macros}"
                      + ("  <-- HIT" if hits else ""))
                if hits:
                    print()
                    print("=" * 72)
                    print(f"HIT — preset {bank}:{program} {dump.preset_name!r}")
                    print(f"  formula selector {selector}")
                    for axis, value in hits.items():
                        print(f"  {axis} macro = {value} "
                              f"({macro_label(value)})")
                    print("=" * 72)
                    return True

    print(f"\nno hit — {checked_formulas} formula(s) checked across "
          f"{banks!r}, every X/Y/Z macro read back none (0).")
    return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    runner = sub.add_parser("run", help="scan the real library, live")
    runner.add_argument("--banks", help="comma-separated wire bank numbers "
                                        "(default: all five, 30-34)")
    runner.add_argument("--start", metavar="BANK:PROGRAM",
                        help="skip everything before this slot")
    runner.add_argument("--port", help="substring of the Haken port's name")
    args = parser.parse_args(argv)

    banks = (tuple(int(b) for b in args.banks.split(","))
            if args.banks else ALL_BANKS)
    start = None
    if args.start:
        b, _, p = args.start.partition(":")
        start = (int(b), int(p))

    link = Link(args.port)
    print(f"port: {link.port_name}")
    try:
        refuse_if_busy(link)
        SCAN_LOCK.write_text(f"{os.getpid()}\n")
        found = scan(link, banks, start)
        return 0 if found else 1
    finally:
        SCAN_LOCK.unlink(missing_ok=True)
        link.close()


if __name__ == "__main__":
    sys.exit(main())
