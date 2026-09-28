#!/usr/bin/env python3
"""Read every preset's own formulas, once, and keep them — an OPT-IN deep
scan, separate from the ordinary ~20-minute one.

    python3 scripts/scan_formulas.py plan             # NO HARDWARE — what a run would do
    python3 scripts/scan_formulas.py report           # NO HARDWARE — what is on disk already
    python3 scripts/scan_formulas.py run
    python3 scripts/scan_formulas.py run --banks 34 --limit 25
    python3 scripts/scan_formulas.py run --port 'Osmose Port 2'

WHY A SEPARATE SCAN. An ordinary preset dump never carries stream 19 — the
device sends it only once `ccFormSel` has named a formula first
(`docs/EAGANMATRIX_FORMULAS.md`), which no ordinary scan or recall has ever
done. Reading it costs one EXTRA `ccFormSel`+`configToMidi` round trip PER
DISTINCT FORMULA A PRESET USES — "the analog"'s own eleven formulas cost
about fifteen seconds on top of its ordinary ~2s recall, and the WHOLE
library, at that rate, is on the order of two and a half hours
(`docs/EAGANMATRIX_FORMULAS.md` §6) — the same order as a full library scan
and, like that one, not something to run casually or by accident. This is
why it is its own script and its own opt-in run, never folded into the
ordinary scan's three modes (`osmose/core/scanner.py`'s own `unscanned`/
`empty`/`full`).

WHAT IT SENDS, per preset: bank select + program change (the recall), then
`ccTask configToMidi` — one ordinary dump, no `ccFormSel` yet, since which
formulas a preset uses is free from `Dump.cells`
(`patch_points.points()`/`value_kind()`). Then, per DISTINCT formula the
preset's cells reference that this database does NOT already hold an answer
for: `ccFormSel` + `ccTask configToMidi` — the identical two messages
`Engine.request_formula` sends — decoded via `dump.formula_macros()`/
`dump.formula_config()` and merged into `Preset.formulas`
(`PresetDatabase._store_formulas` — UNION, never replace: a formula read
today never blanks one read yesterday).

INCREMENTAL BY CONSTRUCTION, which is what makes an interrupted run cheap to
resume: `db.formulas_for(bank, program)` is checked BEFORE asking for a
formula, and only formulas this database does not already have an answer
for are ever asked about. A re-run after an interruption, or after adding a
handful of new presets, re-reads only what is missing — never the whole
library again. Each formula read commits its own row the moment it lands
(`PresetDatabase.record()`'s own per-call commit), so a crash mid-run costs
at most the one formula in flight, never the run.

DELIBERATELY NOT `scan_formula_macros.py`'s SIBLING SCRIPT, reused rather
than extended: that one is a stop-at-first-hit FALSIFICATION PROBE with
nothing persisted, built to answer one narrow question cheaply
("axes X/Y/Z macro are always none" — false, confirmed 2026-08-09). This one
is the opposite shape on purpose — walk everything, skip only what is
already answered, keep every answer — and giving the print-and-stop script a
second, incompatible mode would have made neither script's own docstring
honest about what running it actually does.

PRECONDITIONS, same as `capture_raw.py`'s own:

  * the surface app (or `scan_presets.py`/`capture_raw.py`/
    `scan_formula_macros.py`) must NOT be running — the port has one
    exclusive holder.
  * `usb haken mode` must be `2/3 note & matrix`, and MIDI/Thru on MIDI.

Created 2026-08-09, alongside `0008_formula_macros.py` (the migration this
writes into) and `docs/superpowers/specs/archive/2026-08-09-formula-value-editor-
redesign-design.md` (the design this data exists to eventually feed a
matrix-to-macro visualisation for — not built here; this script only
gathers the data).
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
from osmose.core.state import dump_from_snapshot  # noqa: E402
from osmose.core.timing import (  # noqa: E402
    SCAN_QUIET_S,
    SCAN_SETTLE_S,
    SCAN_SLOT_TIMEOUT_S,
)
from osmose.store.presets import (  # noqa: E402
    ALL_BANKS,
    Observation,
    PresetDatabase,
    Source,
)
from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import (  # noqa: E402
    decode,
    formula_config,
    formula_macros,
)
from osmose.wire.ports import OSMOSE_HAKEN  # noqa: E402

# The same lock every other hardware-driving script in this directory takes.
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

# The DSP ping. Never sent on any channel.
DSP_PING = int(haken.CC.MACRO_46_88)

POLL_S = 0.0002
GRACE_S = 0.25
NO_TERMINATOR_S = 1.0

#: Rough per-formula cost, for the ETA/plan estimates only — measured order
#: of magnitude from `docs/EAGANMATRIX_FORMULAS.md` §6 ("about 1.4 s"), not a
#: promise. The per-slot recall itself is on top of this, same as every
#: other scanner in this codebase (`timing.py`'s own "~2 s a slot").
FORMULA_READ_S = 1.4
SLOT_RECALL_S = 2.0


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
    """One connection to the Haken port. Same shape as `scan_formula_macros.
    py`'s own class of the same name — kept as a second copy rather than a
    shared import, matching `capture_raw.py`'s own precedent of one Link per
    script: each script's own safety comments (what it sends, what it
    refuses) belong beside the class that enforces them."""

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
        self.out.open_port(outs.index(target_out), name="scan_formulas")
        self.inp.open_port(ins.index(target_in), name="scan_formulas")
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
    for pattern in ("osmose.qt.app", "scan_presets.py", "capture_raw.py",
                    "scan_formula_macros.py"):
        try:
            out = subprocess.run(["pgrep", "-f", pattern], capture_output=True,
                                 text=True, timeout=5, check=False)
        except (OSError, subprocess.SubprocessError):
            continue
        pids = [p for p in out.stdout.split() if p.strip() and int(p) != os.getpid()]
        if pids:
            raise SystemExit(f"{pattern} is already running (pid "
                             f"{', '.join(pids)}) — stop it first.")


def formulas_used(cells: dict[tuple[int, int], object]) -> list[int]:
    """Every DISTINCT formula selector these cells reference, in reading
    order. Takes `Dump.cells`/a snapshot's own decoded cells directly — a
    cell's own raw value IS the selector (`patch_points.formula_selector`)
    — so this works equally against a live dump (`run`) or a cached
    snapshot (`plan`), with no fake `Dump` object needed for either."""
    return sorted({p.value for p in points(cells)
                  if value_kind(p.value) in ("formula", "formula_prime")})


def slots_for(db: PresetDatabase, banks) -> list[tuple[int, int]]:
    """Every PLACED, NAMED slot in these banks — a formula read is only
    meaningful against a preset that is actually there. Order matches
    `db.ordered()`'s own bank-then-program order."""
    return [(row.bank, row.program) for row in db.ordered()
            if row.placed and row.bank in banks]


def missing_formulas(db: PresetDatabase, bank: int, program: int,
                     selectors: list[int]) -> list[int]:
    """Which of this preset's own formulas this database does not already
    hold an answer for — the whole of what makes a re-run incremental."""
    held = db.formulas_for(bank, program) or {}
    return [s for s in selectors if str(s) not in held]


def read_one_formula(link: Link, selector: int) -> dict | None:
    """One `ccFormSel`+`configToMidi` round trip. Returns the decoded
    `{"macros": {...}, "config": {...}}` block, or None if the reply
    carried no stream 19 for this selector at all (a missed cursor, or the
    device did not answer in time)."""
    link.wait_until_finished(settle=0.0, quiet=SCAN_QUIET_S,
                             timeout=SCAN_SLOT_TIMEOUT_S)
    link.reset()
    link.ask_formula(selector)
    raw = link.collect(SCAN_SLOT_TIMEOUT_S)
    if not raw:
        return None
    dump = decode_from(raw)
    block = dump.formulas.get(selector)
    if not block:
        return None
    return {"macros": formula_macros(block), "config": formula_config(block)}


def run(args) -> int:
    db = PresetDatabase.load()
    if not db.trustworthy:
        raise SystemExit(f"the preset database could not be opened: {db.url}")

    banks = (tuple(int(b) for b in args.banks.split(","))
            if args.banks else ALL_BANKS)
    slots = slots_for(db, banks)
    if args.limit:
        slots = slots[:args.limit]
    print(f"database: {db.url}")
    if not slots:
        print("nothing to scan — no placed presets in these banks.")
        return 0
    print(f"{len(slots)} placed preset(s) to check across banks {banks!r}")

    link = Link(args.port)
    print(f"port: {link.port_name}")
    try:
        refuse_if_busy(link)
        SCAN_LOCK.write_text(f"{os.getpid()}\n")
        return walk(link, db, slots, args)
    finally:
        SCAN_LOCK.unlink(missing_ok=True)
        link.close()


def walk(link: Link, db: PresetDatabase, slots, args) -> int:
    started = time.monotonic()
    read_total = skipped_total = 0
    trouble: list[str] = []

    for index, (bank, program) in enumerate(slots, 1):
        link.recall(bank, program)
        settled = link.wait_until_finished(settle=SCAN_SETTLE_S,
                                           quiet=SCAN_QUIET_S,
                                           timeout=SCAN_SLOT_TIMEOUT_S)
        if not settled:
            trouble.append(f"{bank}:{program} — never went quiet after "
                           "the recall")
            continue
        link.reset()
        link.ask_config()
        raw = link.collect(SCAN_SLOT_TIMEOUT_S)
        if not raw:
            trouble.append(f"{bank}:{program} — no answer to configToMidi")
            continue
        dump = decode_from(raw)
        if not dump.preset_name or not dump.cells:
            trouble.append(f"{bank}:{program} — announcement only, "
                           "no cells")
            continue

        wanted = formulas_used(dump.cells)
        pending = missing_formulas(db, bank, program, wanted)
        elapsed = time.monotonic() - started
        eta = (elapsed / index) * (len(slots) - index) if index else 0.0
        print(f"  [{index:4d}/{len(slots)}] {bank}:{program:<3d} "
              f"{dump.preset_name!r} — {len(wanted)} formula(s), "
              f"{len(pending)} new   (eta {eta / 60:.0f}m)", flush=True)

        if not pending:
            skipped_total += len(wanted)
            continue

        found: dict[int, dict] = {}
        for selector in pending:
            block = read_one_formula(link, selector)
            if block is None:
                trouble.append(f"{bank}:{program} formula {selector} — "
                               "no stream-19 answer")
                continue
            found[selector] = block
            read_total += 1
        skipped_total += len(wanted) - len(pending)

        if found:
            db.record(Observation(Source.FORMULA_READ, dump.preset_name,
                                  (bank, program), formulas=found))

    print(f"\n{read_total} formula(s) read and kept, {skipped_total} already "
          f"known and skipped, in {(time.monotonic() - started) / 60:.1f}m")
    if trouble:
        print(f"\n{len(trouble)} slot(s)/formula(s) had trouble:")
        print("\n".join(f"  {t}" for t in trouble))
        print("\nRe-run to retry — everything already read is skipped.")
    return 1 if trouble else 0


# ══ The parts that need no instrument ═════════════════════════════════════════

def plan(args) -> int:
    db = PresetDatabase.load()
    banks = (tuple(int(b) for b in args.banks.split(","))
            if args.banks else ALL_BANKS)
    slots = slots_for(db, banks)
    if args.limit:
        slots = slots[:args.limit]
    print(f"database: {db.url}")
    print(f"{len(slots)} placed preset(s) in banks {banks!r}")

    known_formulas = unknown_formulas = 0
    unknown_slots = 0
    for bank, program in slots:
        snapshot = db.snapshot_for(bank, program)
        if not snapshot or not snapshot.get("cells"):
            unknown_slots += 1
            continue
        # `dump_from_snapshot` already does the JSON-has-no-tuple-keys
        # coercion this needs ("13,13" -> (13, 13), a packed list -> a real
        # `Cell`) — reused rather than re-done by hand.
        cells = dump_from_snapshot(snapshot).cells
        wanted = formulas_used(cells)
        pending = missing_formulas(db, bank, program, wanted)
        known_formulas += len(wanted) - len(pending)
        unknown_formulas += len(pending)

    print(f"  {known_formulas} formula-reads already stored")
    print(f"  {unknown_formulas} formula-reads still needed")
    if unknown_slots:
        print(f"  {unknown_slots} slot(s) have no cached snapshot at all — "
              "their own formula count is unknown until a `run` reaches them")
    cost_s = unknown_formulas * FORMULA_READ_S + len(slots) * SLOT_RECALL_S
    print(f"  estimated run cost: ~{cost_s / 60:.0f} minutes "
          f"({cost_s / 3600:.1f} hours)")
    return 0


def report(args) -> int:
    db = PresetDatabase.load()
    print(f"database: {db.url}")
    total = with_formulas = formula_reads = 0
    for row in db.ordered():
        if not row.placed:
            continue
        total += 1
        stored = db.formulas_for(row.bank, row.program)
        if stored:
            with_formulas += 1
            formula_reads += len(stored)
    print(f"  {total} placed preset(s)")
    print(f"  {with_formulas} have at least one formula read and stored")
    print(f"  {formula_reads} formula-reads stored in total")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def with_selection(p):
        p.add_argument("--banks", help="comma-separated wire bank numbers "
                                       "(default: all five, 30-34)")
        p.add_argument("--limit", type=int, help="stop after this many slots")
        return p

    runner = with_selection(sub.add_parser("run", help="read from the device"))
    runner.add_argument("--port", help="substring of the Haken port's name")
    runner.set_defaults(func=run)

    planner = with_selection(sub.add_parser("plan", help="what a run would do"))
    planner.set_defaults(func=plan)

    reporter = sub.add_parser("report", help="what is stored already")
    reporter.set_defaults(func=report)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
