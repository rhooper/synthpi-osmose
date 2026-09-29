#!/usr/bin/env python3
"""Walk the library and keep EVERYTHING the device says, byte for byte.

    python3 scripts/capture_raw.py report          # NO HARDWARE — what is on disk
    python3 scripts/capture_raw.py plan            # NO HARDWARE — what is missing
    python3 scripts/capture_raw.py redecode        # NO HARDWARE — re-read the bytes
    python3 scripts/capture_raw.py run             # every slot with no capture, or
                                                            # with a formula it uses still unread
    python3 scripts/capture_raw.py run --stream 19 # ...every slot lacking ANY formula at all
    python3 scripts/capture_raw.py run --banks 30,31 --limit 25
    python3 scripts/capture_raw.py run --port 'Osmose Port 2' --refresh

WHY THIS EXISTS. A snapshot in the database is a DECODE, and a decode is a
claim. The decoder has been wrong three times so far and every time the data
already gathered was out of reach:

  * the ~592 dumps cached before the EaganMatrix patch points were understood
    hold no cells and cannot grow them — a snapshot keeps the reading, not the
    reading matter;
  * `ch1_cc` is keyed by CC NUMBER, and CC 40-63 and 102-119 each arrive twice
    in a dump (m7-m48 behind prefix 86, m49-m90 behind prefix 97), so
    forty-two of a preset's ninety macro MSBs are destroyed at decode time;
  * stream 19, the formulas, appears in NONE of the 596 snapshots on the Pi,
    because the device sends it only when `ccFormSel` was asked FIRST — which
    no scan has ever done.

Each of those cost a twenty-minute audible walk of the instrument to recover,
or has not been recovered. With the bytes on disk the next correction is
`capture_raw.py redecode`, which needs no instrument at all. The reason to keep
raw is not tidiness; it is that the decoder will be wrong again.

WHAT IT TRANSMITS, per slot, and nothing else:

    bank select + program change     the recall
    ccFormSel (CC 34)                the formula cursor, so stream 19 comes too
    ccTask configToMidi              ...or matRefresh, with --refresh
    ccFormSel (CC 34), repeated      THE CHASE — once per DISTINCT formula the
    ccTask configToMidi              cells just read reference, EVERY ONE OF
                                      THEM, every visit — not only what this
                                      database was missing before this recall.
                                      One recall, the ordinary dump, and every
                                      formula it uses — not the two-recall
                                      split this replaced (`scan_formulas.py`,
                                      see below), and not a partial top-up of
                                      whatever an earlier visit did not get to
                                      either: which SLOT gets a visit at all is
                                      `needs_capture`'s question, asked once,
                                      before any recall; once a slot IS being
                                      visited this is unconditional, because a
                                      capture that only filled the gap would be
                                      partial data wearing a COMPLETE capture's
                                      own `raw_authoritative` flag (see below).

...and `ConfigToMidi` is deliberately NOT poked. This script asks for what it
wants and reads the answer; it does not need the device volunteering anything,
and a poke provokes a dump of its own.

THE BOUNDARY IS THE POINT. A preset load is TWO bursts — a ~20-message
announcement, then the ~620-840-message configuration — and `collecting`
answers "is a burst arriving", not "has the device finished". Ask in the gap
between them and the second burst lands in the collection just opened,
answering for the preset BEFORE: that is how a rescan wrote seven of bank 30's
first thirty-three slots with the previous slot's preset, and it does not fail
cleanly, because every shifted row is a real preset with a real name. Measured
on the Pi 2026-08-01, the same fault in its other face: bank 34's snapshots have
a median of 1,478 messages against 672-682 for banks 30-33, with identical
stream sets — both bursts in one collection.

A CAPTURE WHOSE BOUNDARIES ARE WRONG CANNOT BE RE-DECODED RELIABLY, which
defeats the entire purpose of storing it. So, per slot:

  1. recall, and transmit NOTHING until the device has finished — SETTLE has
     passed AND the port has been silent for SCAN_QUIET_S. Both, not either.
  2. drain and DISCARD whatever the load volunteered. It is the same
     configuration without the formulas, and the database already has it.
  3. ask, and collect until the channel-16 program change that terminates a
     dump, plus a grace period for stragglers.
  4. COUNT THE TERMINATORS. Exactly one, or this is two bursts and it is
     reported and retried rather than stored quietly.
  5. check the name against what the database says lives in that slot. A
     disagreement is either a rename or a shifted read, and the two are told
     apart by asking again.
  6. THE CHASE. Read the cells the dump just decoded, and ask again — cursor,
     then configToMidi — for EVERY formula selector they reference, one
     recall's worth of round trips rather than a second pass over the whole
     library. UNCONDITIONAL: not gated on what this database already held
     before this visit started (see step 7).
  7. Build ONE `RawCapture` from the WHOLE accumulated buffer — the ordinary
     dump plus every chased formula answer — and store it with
     `raw_authoritative=True`, which tells the store this capture is
     complete and to write it whatever size it compares to. That flag is
     only truthful because step 6 just chased everything, not only a gap;
     pairing an UNCONDITIONAL write with a PARTIAL chase is what silently
     shrank an already-rich capture on its second visit — confirmed live and
     fixed 2026-08-12; see the design doc's own §2 step 5 and §3.

Every slot is committed as it is read — `record()` commits its own row — so an
interruption costs one slot rather than the run. Re-running skips a slot
entirely once `needs_capture` (see `slots_for`) finds no reason left to visit
it — no raw capture worth the name at all, OR a formula its cells reference
still unread — and a slot picked BECAUSE it needs something gets ONE
complete, self-contained capture (steps 6-7), written unconditionally
(`Observation.raw_authoritative`) rather than asking `RawCapture.says_more_than`
to re-decide it: that heuristic is for a caller who has not already checked,
and it is also the one guard a partial capture would have needed and
bypassed.

PRECONDITIONS, all of which fail quietly if you get them wrong:

  * `usb haken mode` must be `2/3 note & matrix`. It defaults to `3/3 disabled`
    and then nothing answers — no error, just empty captures.
  * the MIDI/Thru switch must be on MIDI.
  * the surface app must not be running. It holds no exclusive lock, so nothing
    fails: its idle poll simply lands in the middle of a capture. `--preflight`
    catches it by LISTENING.

Created 2026-08-01. See osmose/store/presets.py for what is stored and why, and
docs/EAGANMATRIX_FORMULAS.md for the ccFormSel discovery this run exists to
exploit.
"""

import argparse
import dataclasses
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.core.observations import (  # noqa: E402
    RecordInstruction,
    observation_from_dump,
)
from osmose.core.patch_points import points, value_kind  # noqa: E402
from osmose.core.state import dump_from_snapshot  # noqa: E402
from osmose.core.timing import (  # noqa: E402
    SCAN_QUIET_S,
    SCAN_SETTLE_S,
    SCAN_SLOT_TIMEOUT_S,
)
from osmose.store.presets import (  # noqa: E402
    ALL_BANKS,
    DOUBLE_MESSAGES,
    STUB_MESSAGES,
    PresetDatabase,
    RawCapture,
    Source,
)
from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import (  # noqa: E402
    decode,
    formula_config,
    formula_macros,
)
from osmose.wire.ports import OSMOSE_HAKEN  # noqa: E402

# The same lock the app, the scanner and the probe scripts take. THIS SCRIPT
# TAKES IT, where capture_corpus.py only checks it: a run over 609 slots is a
# scan by every measure that matters — twenty minutes, audible, and the
# instrument is not answering anybody else while it happens.
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

# The DSP ping. Never sent on any channel: the Osmose silently disables `haken
# local control` when one arrives. `router.py` enforces this for the app; a
# script bypasses the router, so it is enforced at the send.
DSP_PING = int(haken.CC.MACRO_46_88)

POLL_S = 0.0002            # the read loop's sleep — one message per turn
GRACE_S = 0.25             # after the terminator, in case anything trails it
PREFLIGHT_S = 12.0         # one idle-poll period plus margin

#: How long to wait for a terminator that is never coming before taking what
#: arrived. TWICE the collector's own QUIET_S, deliberately: silence is the
#: FALLBACK boundary, and falling back to it too eagerly is how the gap between
#: two bursts gets read as the end of one.
NO_TERMINATOR_S = 1.0

#: What a configuration dump looks like, measured across the Pi's 596 snapshots:
#: banks 30-33 run 672-682 median, 826-840 max. Anything under STUB_MESSAGES is
#: an announcement; anything over DOUBLE_MESSAGES is two bursts. Both constants
#: come from the store, so this script and the queries that hunt for the damage
#: cannot drift apart.
CONFIG_MIN, CONFIG_MAX = STUB_MESSAGES, DOUBLE_MESSAGES

#: Which formula the cursor is parked on. 1 is matA — formula A — and it is what
#: the one capture carrying stream 19 was taken at, so it is the value whose
#: decode is already pinned by tests. Sweeping the cursor across all 44 is a
#: separate run and a separate question; see docs/EAGANMATRIX_FORMULAS.md §7.
FORM_SEL = 1


def formulas_used(cells: dict[tuple[int, int], object]) -> list[int]:
    """Every DISTINCT formula selector these cells reference, in reading
    order. A cell's own raw value IS the selector
    (`patch_points.formula_selector`), so this works against a live dump's
    `.cells` directly."""
    return sorted({p.value for p in points(cells)
                  if value_kind(p.value) in ("formula", "formula_prime")})


def _unheld(selectors: list[int], held: dict) -> list[int]:
    """Which of `selectors` is not a key of `held` — `held` keyed by
    STRING, since that is what a `Preset.formulas` JSON column always
    hands back (JSON has no integer keys). Split out of `missing_formulas`
    so `needs_capture` can ask the same question against a `formulas`
    dict it already has in hand, off ONE bulk query, without asking this
    module's ONE-slot `missing_formulas` to make a second one."""
    return [s for s in selectors if str(s) not in held]


def missing_formulas(db: PresetDatabase, bank: int, program: int,
                     selectors: list[int]) -> list[int]:
    """Which of this preset's own formulas this database does not already
    hold an answer for.

    ONE SLOT'S WORTH — the SELECTION question, mirroring what
    `capture_status()` plus `_unheld()` answer in bulk for
    `needs_capture()`'s own library-wide selection, at the cost of one
    query for this one preset. NOT `chase_formulas()`'s question any
    more: a slot's `capture_slot()` visit asks every formula its cells
    reference once it has been selected, unconditionally — see that
    function's own docstring for why gating the chase itself on this
    check was the bug. Kept as the one-slot answer this file's `plan`/
    `dump` commands, or a future caller with a single preset in hand
    rather than the whole library, might still want without paying for
    `capture_status()`'s bulk fetch.
    """
    return _unheld(selectors, db.formulas_for(bank, program) or {})


# ══ Refusing to run ═══════════════════════════════════════════════════════════

STOP_THE_APP = """  Stop it first. On the Pi the surface IS the X session, so:

      ssh synthpi 'sudo systemctl stop lightdm'      # ...and `start` after

  NOT pkill: deploy/pi/session.sh restarts the app two seconds later, so a kill
  looks like it worked and the poll comes back while you are still reading."""


def _processes_that_look_like_the_app() -> list[str]:
    """Anything running that would be driving this instrument.

    `pgrep` is absent on plenty of systems and that must not be the reason a
    hardware session fails, so a missing one is not an error — the listening
    preflight is the check that actually settles it, and it works whatever the
    app is running on, including another machine on the same port.
    """
    patterns = ("osmose.qt.app", "scan_presets.py")
    found = []
    for pattern in patterns:
        try:
            out = subprocess.run(["pgrep", "-f", pattern],
                                 capture_output=True, text=True,
                                 timeout=5, check=False)
        except (OSError, subprocess.SubprocessError):
            return []
        pids = [p for p in out.stdout.split() if p.strip() and int(p) != os.getpid()]
        if pids:
            found.append(f"{pattern} (pid {', '.join(pids)})")
    return found


def refuse_if_busy(link, *, preflight: bool) -> None:
    """Three checks, weakest first, and only the last is conclusive."""
    if SCAN_LOCK.exists():
        raise SystemExit(
            f"{SCAN_LOCK} exists — something else is driving the Osmose.\n"
            "  Two clients interleaving configToMidi requests corrupts both "
            f"answers.\n{STOP_THE_APP}")

    running = _processes_that_look_like_the_app()
    if running:
        raise SystemExit("something that drives the Osmose is already running:\n"
                         + "".join(f"    {r}\n" for r in running) + STOP_THE_APP)

    if not preflight:
        return

    print(f"  preflight: listening for {PREFLIGHT_S:.0f}s — do not touch the "
          "instrument.")
    link.listen(PREFLIGHT_S)
    volunteered = [raw for raw in link.messages if _is_ccstream(raw)]
    if volunteered:
        raise SystemExit(
            "\n  a configuration dump arrived and nobody asked for one.\n"
            "  Either the surface app is polling this instrument, or a preset "
            f"was changed\n  on the front panel during the preflight.\n"
            f"{STOP_THE_APP}")
    print(f"  preflight: nobody else is polling ({len(link.messages)} messages "
          "heard, none a dump).")
    link.reset()


def _is_ccstream(raw) -> bool:
    """The ccStream that opens a dump — ch16 (0xBF) CC 56."""
    return (len(raw) >= 2 and raw[0] == 0xB0 | haken.CH_CONFIG
            and raw[1] == int(haken.CC.STREAM))


def _is_terminator(raw) -> bool:
    """The channel-16 program change a dump ends with. THE BOUNDARY MARKER: one
    per complete dump, so counting these is how a doubled capture is caught."""
    return len(raw) >= 1 and raw[0] == 0xC0 | haken.CH_CONFIG


# ══ The link ══════════════════════════════════════════════════════════════════

def _match(names: list[str], override: str | None) -> str | None:
    """The Haken port's name, by NAME and never by index.

    `override` is a substring, and it exists because the Osmose enumerates as
    `Osmose Port 1` / `Osmose Port 2` on some hosts rather than the
    `Osmose Play` / `Osmose Haken` that `wire/ports.py` documents. Port 2 is the
    Haken port — Expressive E's own numbering. An index is still never used.
    """
    if override:
        found = [n for n in names if override.lower() in n.lower()]
        return found[0] if len(found) == 1 else None
    return OSMOSE_HAKEN.match(names)


class Link:
    """One connection to the Haken port, with a buffer whose boundaries are
    ours rather than a timeout's."""

    def __init__(self, port: str | None = None) -> None:
        import rtmidi

        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        outs, ins = self.out.get_ports(), self.inp.get_ports()
        target_out, target_in = _match(outs, port), _match(ins, port)
        if target_out is None or target_in is None:
            raise SystemExit(
                f"no Osmose Haken port.\n  out: {outs}\n  in : {ins}\n\n"
                "  If an Osmose IS in that list, name the Haken one yourself —\n"
                "  it is the SECOND of the pair:  --port 'Osmose Port 2'\n"
                "  Getting this wrong picks the keyboard's output, which does "
                "not reach\n  the sound engine, and every capture would be "
                "empty.")
        self.out.open_port(outs.index(target_out), name="capture_raw")
        self.inp.open_port(ins.index(target_in), name="capture_raw")
        self.inp.ignore_types(sysex=False, timing=True, active_sense=True)
        self.port_name = target_in
        self.reset()

    # ── The clock and the buffer ─────────────────────────────────────────

    def reset(self) -> None:
        self.messages: list[list[int]] = []
        self._last_heard: float | None = None

    @property
    def now(self) -> float:
        return time.monotonic()

    def quiet_for(self) -> float:
        """Seconds since ANYTHING arrived. Infinite before the first message.

        The port, not the collection — chatter that opens no dump still counts
        as the instrument talking, and that distinction is the whole of what
        separates "the device has not answered" from "the device is done".
        """
        if self._last_heard is None:
            return float("inf")
        return self.now - self._last_heard

    # ── Sending ──────────────────────────────────────────────────────────

    def send(self, message: mido.Message) -> None:
        raw = list(message.bytes())
        if message.type == "control_change" and message.control == DSP_PING:
            raise SystemExit("refused to send CC 117 — the DSP ping. The Osmose "
                             "silently disables `haken local control` for it.")
        self.out.send_message(raw)

    def send_all(self, messages) -> None:
        for message in messages:
            self.send(message)

    def recall(self, bank: int, program: int) -> None:
        """Bank and program are WIRE values, 0-127; the device's display is
        1-128."""
        self.send_all(haken.select_preset(bank, program))

    def ask(self, *, refresh: bool) -> None:
        """Park the formula cursor, then ask for the configuration.

        `ccFormSel` FIRST, and that ordering is the whole discovery: without it
        the dump carries no stream 19 at all, which is why 596 cached snapshots
        have none. The header calls it an editor cursor the device holds, in the
        same family as ccRow and ccCol.
        """
        self.send(haken.control(haken.CC.FORM_SEL, FORM_SEL,
                                channel=haken.CH_CONFIG))
        if refresh:
            # `matRefresh` — resend the matrix, the current formula and the text.
            # The request the formulas were discovered with; configToMidi is
            # what the app uses and carries stream 19 once the cursor is set.
            self.send(haken.control(haken.CC.MAT_OP, int(haken.MatOp.REFRESH),
                                    channel=haken.CH_CONFIG))
        else:
            self.send(haken.request_config_dump())

    def ask_formula(self, selector: int) -> None:
        """Park the formula cursor on an ARBITRARY selector, then ask for the
        configuration — the same two messages `ask(refresh=False)` sends,
        except `ask` always parks on `FORM_SEL` (formula A) while this asks
        for whichever formula the caller names. Used by the chase loop in
        `capture_slot` to walk every formula a preset's cells reference, not
        just the first one."""
        self.send(haken.control(haken.CC.FORM_SEL, selector,
                                channel=haken.CH_CONFIG))
        self.send(haken.request_config_dump())

    # ── Receiving ────────────────────────────────────────────────────────

    def pump(self) -> int:
        """Read one queued message, if there is one. Returns how many it took."""
        item = self.inp.get_message()
        if item is None:
            return 0
        data, _delta = item
        self._last_heard = self.now
        try:
            mido.Message.from_bytes(data)     # rejects what we could not replay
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
        """Wait for the device to stop talking. BOTH conditions, then a backstop.

        `settle` alone is a bet that the load is over; `quiet` is the check that
        it actually is. A device that chatters continuously would never look
        quiet and the run would stall on its first slot, so after `timeout` this
        gives up and says so — the caller decides whether to ask anyway.
        """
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
        """Everything from now until the dump ends. ONE BURST, by its terminator.

        Ends on the channel-16 program change plus a grace period rather than on
        silence alone: silence is what a collection has to fall back on when the
        terminator never comes, and falling back to it FIRST is how a gap
        between two bursts gets read as the end of one.

        ...AND THE GRACE PERIOD ENDS EARLY IF A NEW BURST OPENS. A `ccStream`
        after the terminator is the device starting to say something else, and
        letting it in is the doubled capture this whole routine exists to
        prevent. It is dropped rather than kept: two bursts in one blob cannot
        be attributed, and the next thing this script does is ask again from a
        clean buffer.
        """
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
                break                      # no terminator is coming
            time.sleep(POLL_S)
        return list(self.messages)

    def close(self) -> None:
        self.out.close_port()
        self.inp.close_port()


# ══ One slot ══════════════════════════════════════════════════════════════════

@dataclasses.dataclass
class Attempt:
    """What one ask produced, before anything is written."""

    raw: list[list[int]]
    dump: object

    @property
    def messages(self) -> int:
        return len(self.raw)

    @property
    def bursts(self) -> int:
        return sum(1 for m in self.raw if _is_terminator(m))

    @property
    def name(self) -> str:
        return (self.dump.preset_name or "").strip()

    @property
    def complaint(self) -> str | None:
        """Why this capture is not fit to store, or None."""
        if not self.raw:
            return "nothing came back"
        if self.bursts > 1:
            return (f"{self.bursts} bursts in one capture ({self.messages} "
                    "messages) — the announcement and the config landed together")
        if self.messages < CONFIG_MIN:
            return (f"only {self.messages} messages — an announcement, not a "
                    "configuration")
        if self.messages > CONFIG_MAX:
            return (f"{self.messages} messages, which is about twice a dump — "
                    "two bursts with one terminator between them")
        if not self.name:
            return "the dump named no preset"
        return None


def ask_once(link: Link, *, refresh: bool) -> Attempt:
    link.ask(refresh=refresh)
    raw = link.collect(SCAN_SLOT_TIMEOUT_S)
    return Attempt(raw, decode([mido.Message.from_bytes(b) for b in raw]))


def chase_formulas(link: Link, cells: dict, base_raw: list[list[int]]
                   ) -> tuple[list[list[int]], dict[int, dict]]:
    """Ask for EVERY formula these cells reference — not only the ones this
    database is missing — appending each answer's raw bytes onto `base_raw`.

    UNCONDITIONAL, ON PURPOSE. Whether a slot is worth visiting AT ALL is
    `needs_capture()`'s question, asked once, before any recall — the
    resumability check in the design doc's §3. This function answers a
    DIFFERENT question, asked only once a slot IS being visited: what does
    THIS capture need to be complete. Chasing only the gap (an earlier draft
    of this function did, via `missing_formulas`) would build a capture that
    is a partial top-up wearing `capture_slot`'s `raw_authoritative=True`
    flag — which disables the store's one guard against writing something
    SMALLER over something BIGGER — and that combination is what silently
    shrank a 23-burst, 60000-byte capture down to 2 bursts and 3000 bytes on
    a second visit: confirmed live, and the reason this function no longer
    takes a database at all.

    Returns the FULL accumulated raw message list (base_raw plus every
    formula answer) and a `{selector: {"macros": ..., "config": ...}}` dict
    of what was read — the same shape `scan_formulas.py`'s own
    `db.record(..., formulas=found)` call already used, so `_store_formulas`
    needs no changes at all.

    A formula ask that gets no stream-19 answer is skipped, not retried and
    not fatal to the slot — matching `scan_formulas.py`'s own
    `read_one_formula` behaviour. "Recoverable on the next run" here means
    the next FULL visit re-asks every formula the cells reference and so
    picks up the gap along with everything else — not that the next run
    tops up only what this one missed; this function does not know or care
    whether a formula was seen before.
    """
    wanted = formulas_used(cells)
    raw = list(base_raw)
    found: dict[int, dict] = {}
    for selector in wanted:
        link.wait_until_finished(settle=0.0, quiet=SCAN_QUIET_S,
                                 timeout=SCAN_SLOT_TIMEOUT_S)
        link.reset()
        link.ask_formula(selector)
        answer = link.collect(SCAN_SLOT_TIMEOUT_S)
        if not answer:
            continue
        dump = decode([mido.Message.from_bytes(bytes(m)) for m in answer])
        block = dump.formulas.get(selector)
        if not block:
            continue
        raw.extend(answer)
        found[selector] = {"macros": formula_macros(block),
                           "config": formula_config(block)}
    return raw, found


def capture_slot(link: Link, db: PresetDatabase, bank: int, program: int, *,
                 refresh: bool) -> tuple[str, str]:
    """Recall one slot and store what the device says. Returns (verdict, detail).

    NOTHING IS TRANSMITTED WHILE THE PRESET CHANGE IS UNDERWAY. That rule is not
    about politeness — the Osmose "goes insane and requires a reboot" — and it
    is also what keeps the capture honest, because a request that goes out early
    is answered out of the edit buffer with whatever is still loaded.
    """
    link.recall(bank, program)
    settled = link.wait_until_finished(settle=SCAN_SETTLE_S, quiet=SCAN_QUIET_S,
                                       timeout=SCAN_SLOT_TIMEOUT_S)
    if not settled:
        return "late", ("the device never went quiet after the recall — asking "
                        "anyway would read the preset before")

    # Whatever the load volunteered is the same configuration WITHOUT the
    # formulas, and the database already has it. Dropping it here is what makes
    # the next capture one burst rather than three.
    link.reset()

    attempt = ask_once(link, refresh=refresh)
    if attempt.complaint:
        # ONE RETRY, and only after the device has gone quiet again. A doubled
        # capture and a short one both mean the same thing — we asked at the
        # wrong moment — and the answer to that is to ask at a better one, not
        # to store it and hope.
        link.wait_until_finished(settle=0.0, quiet=SCAN_QUIET_S,
                                 timeout=SCAN_SLOT_TIMEOUT_S)
        link.reset()
        second = ask_once(link, refresh=refresh)
        if second.complaint:
            return "refused", second.complaint
        attempt = second

    expected = db.at(bank, program)
    if expected is not None and expected.name.strip().lower() != attempt.name.lower():
        # EITHER A RENAME OR A SHIFTED READ, and they are told apart by asking
        # again: a rename answers the same way twice, a device that is behind
        # catches up. Storing a shifted read would put one preset's bytes under
        # another preset's address, which is the fault that put seven wrong rows
        # into bank 30 and is invisible afterwards.
        link.wait_until_finished(settle=0.0, quiet=SCAN_QUIET_S,
                                 timeout=SCAN_SLOT_TIMEOUT_S)
        link.reset()
        confirm = ask_once(link, refresh=refresh)
        if confirm.complaint or confirm.name.lower() != attempt.name.lower():
            return "mismatch", (f"answered {attempt.name!r} where the database "
                                f"says {expected.name!r}, and would not say it "
                                "twice — the device is behind")
        attempt = confirm

    observation = observation_from_dump(
        attempt.dump,
        RecordInstruction(source=Source.SCAN, slot=(bank, program), clean=True))
    if observation is None:
        return "refused", "the dump named no preset"

    # THE CHASE. `attempt.dump.cells` is what the ordinary ask already
    # decoded — no extra round trip needed to learn which formulas this
    # preset uses before asking for them. UNCONDITIONAL — every formula the
    # cells reference, not only what this database was missing before this
    # visit — so this one capture is complete and self-contained; see
    # `chase_formulas`'s own docstring for why a gap-filling chase paired
    # with `raw_authoritative=True` below silently shrinks an already-rich
    # capture on a second visit.
    full_raw, chased = chase_formulas(link, attempt.dump.cells, attempt.raw)

    capture = RawCapture(data=b"".join(bytes(m) for m in full_raw),
                         messages=len(full_raw),
                         streams=tuple(sorted(attempt.dump.streams_seen | {19}
                                              if chased else attempt.dump.streams_seen)),
                         bursts=max(sum(1 for m in full_raw if _is_terminator(m)), 1))
    obs = dataclasses.replace(observation, raw=capture, raw_authoritative=True,
                              formulas=chased or None)
    result = db.record(obs)

    if os.environ.get("OSMOSE_PRINT_RAW_HEX"):
        # One line per MESSAGE, not one line for the whole blob — a run's
        # console output is otherwise an unreadable multi-KB wall per slot,
        # and per-message framing is what makes it possible to eyeball where
        # one control_change ends and the next begins by eye, mid-run.
        for message in full_raw:
            print("    " + " ".join(f"{b:02x}" for b in message))

    wanted = formulas_used(attempt.dump.cells)
    streams = "+19" if 19 in attempt.dump.streams_seen or chased else "no 19"
    detail = (f"{attempt.name!r}  {len(full_raw)} messages, {streams}, "
              f"{len(wanted)} formula(s) ({len(chased)} new), "
              f"{len(capture.data)} bytes")
    return ("stored" if result.captured else "kept"), detail


# ══ The run ═══════════════════════════════════════════════════════════════════

def slots_for(db: PresetDatabase, args) -> list[tuple[int, int]]:
    banks = tuple(int(b) for b in args.banks.split(",")) if args.banks else ALL_BANKS
    if args.stream is not None:
        slots = db.slots_missing_stream(args.stream, banks=banks)
    elif args.all:
        slots = [(row.bank, row.program) for row in db.ordered() if row.placed
                 and row.bank in banks]
    else:
        slots = needs_capture(db, banks)
    return slots[:args.limit] if args.limit else slots


def needs_capture(db: PresetDatabase, banks) -> list[tuple[int, int]]:
    """Every placed slot that either has no raw capture WORTH THE NAME, or
    whose stored cells reference a formula this database does not already
    hold an answer for. This is the default `run` selection now that one
    capture is expected to cover both the ordinary dump and every formula
    a preset uses.

    BOTH AXES, NOT ONLY FORMULAS. A snapshot existing says nothing about
    whether a raw capture ever ran for that slot — every row in the real
    library had a snapshot before this branch existed, from ordinary use,
    and none had a byte of raw data — so checking `snapshot is None` alone
    (an earlier version of this function did) would silently skip a slot
    with a rich snapshot, complete formulas, and zero raw bytes, exactly as
    it would skip a snapshot that decodes to no cells at all (`formulas_used`
    returns `[]`, and nothing is ever "missing" out of an empty want-list).
    The `raw_messages is None or raw_messages < STUB_MESSAGES` clause is the
    same predicate `slots_without_raw()` already uses — a missing or
    stub-sized (announcement-only) capture counts as absent.

    ONE QUERY, via `PresetDatabase.capture_status()` — NOT one per row.
    An earlier version of this function walked `db.ordered()` and called
    `db.snapshot_for()` plus `db.formulas_for()` (through `missing_formulas`)
    per placed row: up to 1+2N round trips for N placed presets, ~1200 for
    the real 609-preset library, reintroducing exactly the N+1 pattern
    `PresetDatabase`'s own "EVERYTHING BELOW IS ANSWERED BY SQLITE" section
    exists to avoid. `capture_status()` answers the whole library in one
    query; everything below is in-memory comparison against what it
    already fetched.
    """
    out = []
    for bank, program, raw_messages, snapshot, formulas in db.capture_status(banks):
        if raw_messages is None or raw_messages < STUB_MESSAGES:
            out.append((bank, program))
            continue
        if snapshot is None:
            out.append((bank, program))
            continue
        cells = dump_from_snapshot(snapshot).cells
        if _unheld(formulas_used(cells), formulas or {}):
            out.append((bank, program))
    return out


def run(args, *, on_slot=None) -> int:
    """`on_slot`, if given, is called `on_slot(bank, program, verdict, detail)`
    right after each slot's own capture — this is update_database.py's whole
    seam onto this function: it reuses this exact preflight/lock/walk
    pipeline unchanged and hooks the archive write onto it here, rather than
    duplicating the loop. `None` (every other caller, including this
    module's own CLI) preserves the exact prior behaviour."""
    db = PresetDatabase.load()
    if not db.trustworthy:
        raise SystemExit(f"the preset database could not be opened: {db.url}")

    slots = slots_for(db, args)
    print(f"database: {db.url}")
    report_health(db)
    if not slots:
        print("\nnothing to capture — every slot asked for already has one.")
        return 0
    print(f"\n{len(slots)} slots to capture, "
          f"about {len(slots) * 3.0 / 60:.0f} minutes.")

    link = Link(args.port)
    print(f"port: {link.port_name}")
    try:
        refuse_if_busy(link, preflight=args.preflight)
        SCAN_LOCK.write_text(f"{os.getpid()}\n")
        return walk(link, db, slots, args, on_slot=on_slot)
    finally:
        SCAN_LOCK.unlink(missing_ok=True)
        link.close()


def walk(link: Link, db: PresetDatabase, slots, args, *, on_slot=None) -> int:
    started = time.monotonic()
    tally: dict[str, int] = {}
    trouble: list[str] = []

    for index, (bank, program) in enumerate(slots, 1):
        verdict, detail = capture_slot(link, db, bank, program,
                                       refresh=args.refresh)
        tally[verdict] = tally.get(verdict, 0) + 1
        elapsed = time.monotonic() - started
        eta = (elapsed / index) * (len(slots) - index)
        print(f"  [{index:4d}/{len(slots)}] {bank}:{program:<3d} {verdict:<8} "
              f"{detail}   (eta {eta / 60:.0f}m)", flush=True)
        if verdict in ("refused", "mismatch", "late"):
            # LOUDLY, AND KEPT. A slot that could not be captured cleanly is
            # worth more as a list at the end than as a line that scrolled past
            # twenty minutes ago.
            trouble.append(f"  {bank}:{program:<3d} {verdict}: {detail}")
        elif on_slot is not None:
            # Only a genuine capture ("stored" or "kept") is worth telling
            # on_slot about — a trouble verdict recorded nothing new, so
            # update_database.py's archive write would just rewrite the same
            # file for no reason.
            on_slot(bank, program, verdict, detail)

    print("\n" + "  ".join(f"{k}: {v}" for k, v in sorted(tally.items())))
    if trouble:
        print(f"\n{len(trouble)} slots were NOT captured:")
        print("\n".join(trouble))
        print("\nRe-run to try them again — everything stored already is skipped.")
    report_health(db)
    return 1 if trouble else 0


# ══ The parts that need no instrument ═════════════════════════════════════════

def report_health(db: PresetDatabase) -> None:
    """The whole library in one SQL statement. See `PresetDatabase.health`."""
    h = db.health()
    print(f"\n  presets {h['presets']}   cached dumps {h['snapshots']} "
          f"({h['snapshot_bytes'] / 1e6:.2f} MB)"
          f"   stubs {h['stubs']}   doubled {h['doubled']}")
    per = h["raw_bytes"] / h["captures"] if h["captures"] else 0
    print(f"  raw captures {h['captures']}   {h['raw_messages']} messages   "
          f"{h['raw_bytes'] / 1e6:.2f} MB   ({per:.0f} bytes each)")
    if h["captures"] and h["presets"]:
        projected = per * h["presets"] / 1e6
        print(f"  at that rate the whole library is {projected:.1f} MB")


def report(args) -> int:
    db = PresetDatabase.load()
    print(f"database: {db.url}")
    report_health(db)
    stubs, doubled = db.stub_slots(), db.doubled_slots()
    if stubs:
        print(f"\n  stub snapshots (an announcement was filed as the preset's "
              f"state): {stubs}")
    if doubled:
        print(f"\n  doubled snapshots (two bursts in one collection), "
              f"{len(doubled)}: {doubled[:12]}{' ...' if len(doubled) > 12 else ''}")
    return 0


def plan(args) -> int:
    """What a run would do, without touching the instrument."""
    db = PresetDatabase.load()
    slots = slots_for(db, args)
    print(f"database: {db.url}")
    print(f"{len(slots)} slots would be captured "
          f"(~{len(slots) * 3.0 / 60:.0f} minutes)")
    by_bank: dict[int, int] = {}
    for bank, _ in slots:
        by_bank[bank] = by_bank.get(bank, 0) + 1
    for bank in sorted(by_bank):
        print(f"  bank {bank}: {by_bank[bank]}")
    if args.verbose:
        print("  " + ", ".join(f"{b}:{p}" for b, p in slots))
    return 0


def redecode(args) -> int:
    """Read every stored capture back through the CURRENT decoder.

    THE WHOLE REASON THE BYTES ARE KEPT. Every earlier decoder improvement could
    only reach presets recalled after it shipped; this reaches the library, in
    seconds, with the instrument switched off. It writes a fresh snapshot per
    preset through `record()` — the same one mapping the scan and the
    play-through path use — and leaves the capture itself alone, because a
    re-decode of the same bytes says nothing new about them.
    """
    db = PresetDatabase.load()
    if not db.trustworthy:
        raise SystemExit(f"the preset database could not be opened: {db.url}")

    slots = [(row.bank, row.program) for row in db.ordered() if row.placed]
    changed = fresh = skipped = 0
    doubled: list[str] = []
    started = time.monotonic()
    for bank, program in slots:
        data = db.raw_for(bank, program)
        if data is None:
            skipped += 1
            continue
        meta = db.raw_meta_for(bank, program) or {}
        if int(meta.get("bursts") or 1) > 1:
            # THE BOUNDARY IS RECORDED SO THAT A RE-DECODE CAN SAY THIS. Two
            # bursts in one capture decode as one dump with the announcement's
            # values overwritten by the config's — which is usually harmless and
            # is not something to discover by eye a year from now.
            doubled.append(f"{bank}:{program} ({meta['bursts']} bursts, "
                           f"{meta.get('messages')} messages)")
        dump = decode(mido.parse_all(data))
        observation = observation_from_dump(
            dump, RecordInstruction(source=Source.SCAN, slot=(bank, program),
                                    clean=True))
        if observation is None:
            skipped += 1
            continue
        result = db.record(observation)
        changed += bool(result.changed)
        fresh += bool(result.fresh)
        if args.verbose:
            print(f"  {bank}:{program:<3d} {observation.name!r}  "
                  f"{dump.message_count} messages, streams "
                  f"{sorted(dump.streams_seen)}, {len(dump.cells)} cells, "
                  f"{len(dump.macros)} macros")
    print(f"re-decoded {len(slots) - skipped} captures in "
          f"{time.monotonic() - started:.1f}s — {fresh} snapshots rewritten, "
          f"{changed} presets changed, {skipped} had no capture")
    if doubled:
        print(f"\n{len(doubled)} captures hold more than one burst and should be "
              f"re-taken:\n  " + "\n  ".join(doubled))
    report_health(db)
    return 0


def dump_one(args) -> int:
    """Print one slot's capture as the corpus files are shaped, for eyeballing.

    Same `[[status, d1, d2], ...]` array as `tests/fixtures/`, so a capture
    that turns out to be interesting can be committed as a fixture without a
    conversion step.
    """
    db = PresetDatabase.load()
    bank, program = (int(x) for x in args.slot.split(":"))
    data = db.raw_for(bank, program)
    if data is None:
        raise SystemExit(f"{bank}:{program} has no capture")
    messages = mido.parse_all(data)
    if args.json:
        Path(args.json).write_text(
            json.dumps([list(m.bytes()) for m in messages]))
        print(f"{len(messages)} messages -> {args.json}")
        return 0
    print(json.dumps(db.raw_meta_for(bank, program), indent=1))
    print(f"{len(messages)} messages, "
          f"{sum(1 for m in messages if m.type == 'program_change')} terminators")
    return 0


# ══ Command line ══════════════════════════════════════════════════════════════

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def with_selection(p):
        p.add_argument("--banks", help="comma-separated wire bank numbers")
        p.add_argument("--stream", type=int,
                       help="only slots whose capture lacks this stream (19 is "
                            "the formulas)")
        p.add_argument("--all", action="store_true",
                       help="every placed preset, captured or not")
        p.add_argument("--limit", type=int, help="stop after this many slots")
        return p

    runner = with_selection(sub.add_parser("run", help="capture from the device"))
    runner.add_argument("--port", help="substring of the Haken port's name")
    runner.add_argument("--refresh", action="store_true",
                        help="ask with matRefresh rather than configToMidi")
    runner.add_argument("--no-preflight", dest="preflight", action="store_false",
                        help="skip the twelve-second listen (do not, normally)")
    runner.set_defaults(func=run, preflight=True)

    planner = with_selection(sub.add_parser("plan", help="what a run would do"))
    planner.add_argument("--verbose", action="store_true")
    planner.set_defaults(func=plan)

    reporter = sub.add_parser("report", help="what is on disk")
    reporter.set_defaults(func=report)

    again = sub.add_parser("redecode", help="re-read every stored capture")
    again.add_argument("--verbose", action="store_true")
    again.set_defaults(func=redecode)

    one = sub.add_parser("dump", help="print or export one slot's capture")
    one.add_argument("slot", help="bank:program, wire numbers")
    one.add_argument("--json", help="write it as a fixture array")
    one.set_defaults(func=dump_one)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
