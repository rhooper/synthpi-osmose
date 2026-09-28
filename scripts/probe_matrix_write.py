#!/usr/bin/env python3
"""Can an EaganMatrix patch point be WRITTEN, and does the edit undo itself?

    python3 scripts/probe_matrix_write.py read           # safe: reports, sends one dump request
    python3 scripts/probe_matrix_write.py read --numeric   # ...as bare row/column NUMBERS
                                                                 # (names are the default; `--named`
                                                                 #  is accepted and changes nothing)
    python3 scripts/probe_matrix_write.py point           # ...and where the DEVICE says its cursor is
    python3 scripts/probe_matrix_write.py nudge           # the gentlest experiment; run this first
    python3 scripts/probe_matrix_write.py test            # the mute experiment, then restores
    python3 scripts/probe_matrix_write.py test --cell 9,27 # ...on a cell you chose
    python3 scripts/probe_matrix_write.py test --elsewhere 30:7  # ...naming the recall target

THE QUESTION. The EaganMatrix's patch points — what the synthesis graph is
actually wired like — travel as bare channel-16 control changes: `ccRow` (40)
and `ccCol` (41) address a cell, `ccMatVal` (44) commits it. This project has
decoded them since 2026-07-31 and draws a badge from them on every preset.
**Nobody has ever sent one.**

WHAT IS ATTESTED, AND WHAT IS STILL NOT. Read this before running anything.
The Haken Editor's Max source was read on 2026-08-02
(`docs/HAKEN_EDITOR_EVIDENCE.md` §1) and it is the other end of this protocol,
so most of the sequence stopped being an inference — but not all of it, and the
difference decides what this script sends.

  ATTESTED — the message class is device-agnostic. `HE Matrix.maxpat`,
    `HE MatrixPlotter.maxpat` and `HE Matrix Text1.maxpat` contain no reference
    to `DeviceName`, `isContinuum`, `isMiniMicro` or the string `Osmose`. The
    matrix is the EaganMatrix, which is the part the Osmose licenses.
  ATTESTED — the value table and the ordering. `p EditMatrixPoint`
    (`HE Matrix.maxpat` obj-8) emits `ccMatVal` 1..22 for a..v, 23..44 with the
    A' page up, 45..48 for w..z, 50..58 for 1..9, 59/60 for Shift-S/Shift-C,
    and 0 for Delete — and for a fractional constant `ccMatDecHi`, then
    `ccMatDecLo` only if nonzero, then `ccMatVal` 49.
  ATTESTED — **mute is an OPERATION, never a bit in a value.** Space bar sends
    `ccMatOp` 121 `matTogMute`; HakenMidi.h:680-681 gives 122 `matSetMute` and
    123 `matClrMute`, both "on ccRow,ccCol matrix point". `value | 64` is what
    the DEVICE transmits and what our decoder reads; it is not how anything
    writes. **Everything this script sends to a cell is `matSetMute` or
    `matClrMute`** — `haken.set_cell_mute` — so a whole `test` run uses only
    message forms the vendor's own client uses.
  ATTESTED — **the cursor is CONFIRMABLE, which nobody here knew.** Select with
    `ccRow`, `ccCol`, `ccMatOp` 127 (`matSelPos`) and the device answers with
    `ccRow`, `ccCol`, the cell's own `ccMatVal` and `ccMatOp` 117/118
    (`matHiliteWide`/`matHilite`), plus 120 (`matAtHilite`). The editor GATES
    its keyboard on that reply. **This script does the same: nothing is written
    until the device has said which cell it is pointing at, and a highlight on
    the WRONG cell aborts the run.** See `Link.confirm`.
  NOT ATTESTED — that a bare `ccRow`/`ccCol` positions the cursor for a
    `ccMatVal` with no `ccMatOp` between, which is the form `haken.set_cell`
    builds. The editor always selects with `matSelPos` first, so it says
    nothing either way. Three things still say the bare form is right: the
    header calls `ccRow`/`ccCol` "select row/column in matrix" unqualified; the
    device's own dump is bare row/col/value triples; and the 529 Osmose factory
    preset ARCHIVES in `ref/` write them as bare triples and are played to the
    device verbatim (`decode_preset_archive.py`). **This script does not close
    that gap and no longer claims to.** Closing it means changing what a cell
    HOLDS rather than only whether it sounds, which is a bigger mutation than
    anything here is willing to make. The honest experiment would be: select a
    cell, commit a bare `ccMatVal` of a DIFFERENT formula, dump, restore — and
    it is a change to the sound, not merely to a flag.

DO NOT SEND `matBegPos` (116). Its partner `matSelPos`'s header line is "if
matBegPos elsewhere and valid, drag value to here", so a `matBegPos` standing
from earlier in the session turns the next selection into a MOVE and the value
leaves the cell it was in. Nothing in `osmose.wire.haken` builds one; the risk
is anything ELSE sharing the port, which is why `test` refuses to run beside
the surface app.

WHAT IT TRIES, in order, because each answer only matters if the one before it
came back yes:

    N   `nudge`, and it is a SEPARATE ACTION so it can be run alone. `ccTask`
        88/89 `numDecMat`/`numIncMat` — one message, no address, no value, on
        the confirmed selection, and the editor binds them to the arrow keys
        with auto-repeat. The smallest thing this protocol can be asked to do
        to the matrix. **Run this before `test`.**

    T1  does a write LAND?      mute one existing cell with `matSetMute`; ask
                                for a dump; is the mute bit there? The
                                connection, its formula and its constants are
                                untouched — no `ccMatVal` is sent at all.
    T2  does the undo land?     `matClrMute`; dump; is the cell exactly as it
                                started, including its decimal digits?
    T3  is the edit EPHEMERAL?  mute it again, recall a DIFFERENT preset, recall
                                this one back, and dump. See below — the
                                expected answer is "the mute is gone", and that
                                is the good result.

T3 IS NOT THE PEDAL QUESTION, THOUGH IT LOOKS LIKE IT. CLAUDE.md's rule is that
a write which reads back correct is not a write that LASTS, and `Pedal2` is the
cautionary tale: accepted, confirmed, stable for eighteen seconds, gone at the
next preset change. That was a BUG, because a pedal assignment is configuration
the EaganMatrix holds independently of the preset and the preserve flags exist
to protect it. **A patch point is not.** It is part of the preset, and a preset
load is SUPPOSED to replace it — the preserve flags (`PresSurf` 56, `PresPed`
57, `PresEnc` 58) cover surface processing, pedals and encoding, and none of
them covers the matrix.

So T3 asks the useful version of the question instead: **can the instrument put
itself back?** If recalling the same preset restores the cell, then every edit
an editor makes is undoable by the thing the panel already does 609 ways, and
the feature is safe to build. If the mute SURVIVES a reload, that is the loud
result and the reason to run this before writing any UI: it would mean an edit
lives somewhere a preset load does not reach, and a user who muted the wrong
cell has no way back from the panel.

THE RISK, PLAINLY. `test` mutes one patch point of the loaded sound. If the
connection carries the oscillator you are listening to, the preset goes quiet
until T2 restores it — which is a second or two later, and which the run then
verifies against a fresh dump rather than against what it thinks it sent.
`nudge` moves one numeric cell by one step and steps it back. Neither ever
clears a cell, changes a formula, or sends a `ccMatVal` at all: everything that
reaches a cell is `matSetMute`/`matClrMute` or a `ccTask` step, both of which
the vendor's own client sends. Everything touched is put back in a `finally`,
including on Ctrl-C, the cursor is parked on the editor's own impossible
row/column afterwards so a stray commit from anywhere lands nowhere, and the
run ends with a dump printed beside the baseline so the two can be compared by
eye.

It also refuses to conclude anything from a window in which nothing happened.
Two of this project's wrong answers came from exactly that, so a dump that did
not arrive is a hard error here and never a negative result — and now so is a
cursor the device did not confirm, which is the same rule one step earlier.

WHICH PORT, AND WHY THE ANSWER MATTERS MORE HERE THAN ANYWHERE.

**Everything is SENT to the HAKEN port, and there is no flag to choose
otherwise.** `ccRow`, `ccCol`, `ccMatVal`, `ccMatOp` and `ccTask` are channel-16
configuration messages; the play port carries no configuration at all, and does
not accept MIDI in on any channel — it is the keybed's OUTPUT and the Haken port
is where the ENGINE listens. A `--port play` here would offer somewhere the
experiment cannot happen.

**BOTH PORTS ARE LISTENED TO, and for this script that is load-bearing rather
than tidy.** `point` exists to answer one question — *does this instrument
implement the editor's selection reply at all?* — and its negative is the words
"the device said nothing about the cursor". **A reply on a port nobody opened
reads exactly like silence.** Every other probe here could shrug at that; this
one cannot, because that same silence is what `confirm` refuses to write on,
and "the Osmose does not implement `matSelPos`" would be the finding recorded
from it. So the play port is opened, everything arriving there is kept, and
`point` reports it beside the Haken port's answer. If the highlight ever comes
back on the other wire, this run says which — and the safety argument for a
write then has to be rebuilt around it, because `confirm` is watching the wrong
one.

PRECONDITIONS. `usb haken mode` must be `2/3 note & matrix` or nothing answers
at all, and the surface app must be stopped — two clients interleaving
configToMidi requests corrupts both captures, which is what SCAN_LOCK is for,
and a second client is also the only plausible source of the `matBegPos` that
would turn a selection into a drag. `read` is safe to run at any time; it sends
one message. `point` sends three and writes nothing.

Created 2026-08-02. Records its answer in docs/OSMOSE_MIDI_PROTOCOL.md
§ "Writing is unproven" and docs/WHAT_IS_ADJUSTABLE.md §6.1 — a proven "no" is
worth as much as a yes.
"""

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.core import patch_points, ribbon  # noqa: E402
from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import Cell, decode  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN, OSMOSE_KEYS  # noqa: E402

# The same lock the scanner, the app and every other probe take.
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

# The DSP ping. Nothing this probe builds can be one — a patch-point write is
# ch16 CC 40..45 — but the refusal is enforced at the wire rather than reasoned
# about, exactly as probe_macro_lsb.py does. `set_macro` was safe by the same
# argument right up until macro 46 turned out to resolve to CC 117.
DSP_PING = int(haken.CC.MACRO_46_88)

# THE ROW AND COLUMN NAMES ARE `osmose.wire.haken`'s NOW, not this file's.
# They lived here AND in `survey_archives.py`, neither importing the other, and
# the two had already drifted — this copy said `CnvIdx1`/`CnvMix1` and column 11
# was `—`, where the survey said `CnvI1`/`CnvM1` and `Sep`. Nothing failed,
# because nothing compared them: two readings of one header, each
# correct-looking, disagreeing about what a printed patch point is called. The
# header's own spellings won (`cCnvI1`, `cSep`), so this script's output changed
# in three column names on the day they were unified.
ROWS = haken.MATRIX_ROWS
COLUMNS = haken.MATRIX_COLUMNS


def cell_value_name(cell: Cell) -> str:
    """What one patch point holds, in the header's own vocabulary.

    `core/patch_points.value_name`, which is where it went when the read-only
    matrix editor needed the same words on the panel. A probe printing a
    connection and a surface drawing one must not be able to disagree about
    whether 23 is formula A or formula A'.
    """
    return patch_points.value_name(cell.value, cell.dec_hi, cell.dec_lo)


class Link:
    """The Haken port, in and out, with dump-and-decode — and the play port.

    THE PLAY PORT IS OPENED FOR LISTENING AND IS NOT OPTIONAL. This script's
    safety story is `confirm`, which refuses to write when the device says
    nothing about its cursor — and "said nothing" is only a fact about the
    instrument if both of its wires were being watched. A reply arriving on a
    port nobody opened is byte-for-byte the same experience as no reply.

    A missing play port is therefore refused outright, unlike in the read
    probes: there the second wire sharpens a negative, here it is what the
    negative MEANS. Nothing this script sends is ever sent there.
    """

    def __init__(self) -> None:
        import rtmidi

        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        outs, ins = self.out.get_ports(), self.inp.get_ports()
        target_out, target_in = OSMOSE_HAKEN.match(outs), OSMOSE_HAKEN.match(ins)
        if target_out is None or target_in is None:
            raise SystemExit(f"no Osmose Haken port.\n  out: {outs}\n  in : {ins}")
        self.out.open_port(outs.index(target_out), name="matwrite")
        self.inp.open_port(ins.index(target_in), name="matwrite")
        self.inp.ignore_types(sysex=False, timing=False, active_sense=False)

        other_name = OSMOSE_KEYS.match(ins)
        if other_name == target_in:
            # One name matching BOTH specs is a host with a single
            # undifferentiated "Osmose" port. Opening it twice and calling one
            # copy "the play port" would satisfy the check below while proving
            # nothing, which is worse than refusing.
            other_name = None
        if other_name is None:
            raise SystemExit(
                f"no Osmose PLAY input port.\n  in : {ins}\n\n"
                "  Both are needed, and not as a formality. This probe's whole\n"
                "  result is whether the device ANSWERS a selection, and a reply\n"
                "  on a port nobody opened reads exactly like silence — which is\n"
                "  the reading `confirm` refuses to write on and the finding a\n"
                "  `point` run would record.")
        self.other = rtmidi.MidiIn()
        self.other.open_port(ins.index(other_name), name="matwrite-play")
        self.other.ignore_types(sysex=False, timing=False, active_sense=False)
        self.other_name = other_name
        # PER-WINDOW BUFFER, PER-RUN TOTAL. `drain()` empties the buffer before
        # each selection, which is what makes `other_echo` answer THAT window
        # and not a leftover; the total is what a report at the end can honestly
        # speak from.
        self.other_heard: list[mido.Message] = []
        self.other_total = 0
        self.other_echo = haken.cursor_echo([])     # never an undefined attribute

        # WHICH PORTS, IN FULL, BEFORE ONE BYTE IS SENT.
        print(f"port haken  in  : {target_in}")
        print(f"port haken  out : {target_out}   <- everything is sent here")
        print(f"port play   in  : {other_name}   (listening only; never sent to)")
        print(flush=True)

    # ── Sending ──────────────────────────────────────────────────────────

    def send(self, messages) -> None:
        """Every byte this probe puts on the wire goes through here.

        The CC 117 refusal is here and not at the call sites for the same
        reason `router.py` puts it there for the app: "remember not to send
        that" is not a safety mechanism, and this script talks to rtmidi
        directly with no router in front of it.
        """
        for message in messages:
            if (message.type == "control_change"
                    and message.control == DSP_PING):
                raise SystemExit(
                    f"refusing to send CC 117 ({message}) — it is the DSP ping "
                    f"and the Osmose silently disables `haken local control` "
                    f"when one arrives on Port 2. This is a bug in the probe.")
            self.out.send_message(message.bytes())

    # ── Reading ──────────────────────────────────────────────────────────

    def poll_other(self) -> None:
        """Drain the play port. Kept, never decoded, never mixed in.

        A dump and the keybed interleave on the Haken port already; folding a
        second wire's notes into a configuration decode would put a performance
        into `Dump.cells`.
        """
        while True:
            item = self.other.get_message()
            if item is None:
                return
            try:
                self.other_heard.append(mido.Message.from_bytes(item[0]))
            except (ValueError, IndexError):
                continue
            self.other_total += 1

    def drain(self) -> None:
        while self.inp.get_message():
            pass
        self.poll_other()
        self.other_heard.clear()

    def dump(self, timeout: float = 12.0, quiet: float = 1.0):
        """Ask for a configuration dump and decode what comes back."""
        self.drain()
        self.send([haken.request_config_dump()])
        return decode(self._collect(timeout, quiet))

    def await_quiet(self, timeout: float = 14.0, quiet: float = 1.5):
        """Listen without asking — for the dump a preset change volunteers.

        The decode is also the proof that the recall happened, which is why
        every caller checks it rather than trusting the silence.
        """
        return decode(self._collect(timeout, quiet))

    def _collect(self, timeout: float, quiet: float) -> list[mido.Message]:
        messages: list[mido.Message] = []
        started = last = time.monotonic()
        while time.monotonic() - started < timeout:
            self.poll_other()
            item = self.inp.get_message()
            if item is None:
                if messages and time.monotonic() - last > quiet:
                    break
                time.sleep(0.002)
                continue
            last = time.monotonic()
            try:
                messages.append(mido.Message.from_bytes(item[0]))
            except (ValueError, IndexError):
                pass
        return messages

    # ── The handshake ────────────────────────────────────────────────────

    def select(self, where: tuple[int, int]):
        """Point the device's cursor at a cell and read what it says back.

        `ccRow`, `ccCol`, `matSelPos`, then listen. The window is short because
        the reply is four messages and arrives at once; a dump would be seconds
        of traffic and is exactly what must NOT land here — `cursor_echo`
        reports the last patch point it sees and looks perfectly well-formed
        over one, so the drain first and the tight window are both load-bearing.
        """
        self.drain()
        self.send(haken.select_cell(*where))
        answer = haken.cursor_echo(self._collect(timeout=2.0, quiet=0.25))
        # AND WHAT THE OTHER WIRE SAID IN THE SAME WINDOW. Decoded with the
        # same function, so a highlight over there is recognised rather than
        # counted: "nothing came back" and "it came back somewhere else" are
        # the same bytes on one port, and this is the probe that cannot afford
        # to confuse them.
        self.other_echo = haken.cursor_echo(list(self.other_heard))
        return answer

    def confirm(self, where: tuple[int, int], allow_unconfirmed: bool = False):
        """Select a cell and REFUSE TO GO ON unless the device agrees.

        This is the thing the editor does and this project could not do before
        2026-08-02, and it is the whole safety story for a write: a commit goes
        to wherever the cursor is, the cursor is moved ~25 times by every dump
        the device volunteers, and until now nothing could tell the two apart.

        The three outcomes are deliberately not the same:

          confirmed elsewhere  HARD ABORT, always, with no override. The cursor
                               is somewhere we did not put it, which means
                               something else moved it — another client, or a
                               `matBegPos` turning the select into a drag — and
                               the next write would land there.
          nothing at all       refused, overridable with --unconfirmed. It may
                               only mean this instrument does not implement the
                               reply, which is itself worth finding out; but
                               silence is never evidence, so it takes a
                               deliberate flag.
          confirmed here       go on.
        """
        echo = self.select(where)
        if echo.confirmed_at(*where):
            held = Cell(value=echo.value or 0, muted=echo.muted,
                        dec_hi=echo.dec_hi, dec_lo=echo.dec_lo)
            print(f"    cursor confirmed at {where}"
                  f"{' (wide)' if echo.wide else ''}"
                  f"{' — device reports ' + cell_value_name(held) if echo.value is not None else ''}"
                  f"{'  MUTED' if echo.muted else ''}")
            return echo
        if echo.hilited:
            raise SystemExit(
                f"\n  *** THE DEVICE HIGHLIGHTED ({echo.row}, {echo.col}) AND "
                f"{where} WAS ASKED FOR. ***\n"
                f"  Something else is moving the matrix cursor — another client "
                f"on the port,\n  or a `matBegPos` standing from earlier, which "
                f"turns a selection into a DRAG.\n  Nothing has been written. "
                f"Stop everything else talking to the Osmose and retry.")
        if self.other_echo.hilited:
            # THE ANSWER CAME BACK ON THE WIRE WE ARE NOT WATCHING. Nothing in
            # this project has ever seen the protocol on the play port, so this
            # is a hard stop rather than a note: `confirm` would be guarding a
            # port the device is not answering on, and the whole safety
            # argument for a write is built on `confirm`.
            raise SystemExit(
                f"\n  *** THE HIGHLIGHT ARRIVED ON THE PLAY PORT "
                f"({self.other_echo.row}, {self.other_echo.col}), NOT THE "
                f"HAKEN ONE. ***\n"
                f"  {self.other_name}\n\n"
                "  Nothing in this repository has seen a configuration message "
                "on that wire.\n  Nothing has been written. Record this before "
                "anything else: `confirm`\n  watches the haken port, so the "
                "safety story for a matrix write has to be\n  rebuilt around "
                "which port actually answers.")
        if not allow_unconfirmed:
            raise SystemExit(
                f"\n  the device said nothing about the cursor after selecting "
                f"{where}, on EITHER port.\n"
                f"  It answered {'' if echo.row is None else f'row {echo.row} col {echo.col} '}"
                f"with no matHilite/matHiliteWide, and the play port carried "
                f"{len(self.other_heard)} message(s).\n"
                f"  That is a real finding — the Osmose may not implement the "
                f"editor's selection\n  reply — but silence is not evidence, so "
                f"nothing is written on it.\n"
                f"  Re-run with --unconfirmed to write blind, deliberately.")
        print("    NO CURSOR CONFIRMATION — writing blind because --unconfirmed "
              "was given")
        return echo

    # ── The two things it does to the instrument ─────────────────────────

    def mute_cell(self, where: tuple[int, int], muted: bool,
                  allow_unconfirmed: bool = False, *,
                  confirm: bool = True) -> None:
        """Set or clear one cell's mute, after confirming the cursor.

        `matSetMute` / `matClrMute`, which the header defines as acting "on
        ccRow,ccCol matrix point" — so `haken.set_cell_mute` restates the
        address itself and the confirmation above it is belt as well as braces.
        NO `ccMatVal` IS SENT: what the cell holds is not touched, which is why
        this and not `haken.set_cell` is what the probe uses.

        `confirm=False` IS FOR THE RESTORE AND NOTHING ELSE. A guard that
        refuses a NEW write must not be able to refuse the one that puts things
        back — a `finally` that raises leaves the instrument muted, which is
        the exact state the `finally` exists to prevent. It is safe here only
        because the address travels in the message: the two mute ops name
        ccRow/ccCol, which `set_cell_mute` sends immediately before them. It
        would NOT be safe for `nudge`, which carries no address at all.
        """
        if confirm:
            self.confirm(where, allow_unconfirmed)
        self.send(haken.set_cell_mute(where[0], where[1], muted))
        time.sleep(0.3)

    def nudge(self, where: tuple[int, int], step: int,
              allow_unconfirmed: bool = False) -> None:
        """Step the selected numeric cell by one. ONE message, no address.

        `numDecMat`/`numIncMat` carry no address at all, so the confirmation is
        not belt and braces here — it is the ONLY thing that says which cell is
        about to move.
        """
        self.confirm(where, allow_unconfirmed)
        self.send([haken.nudge_cell(step)])
        time.sleep(0.3)

    def park(self) -> None:
        """Leave the cursor where a stray commit lands nowhere.

        The editor's Escape key: row 15, column 63, which is past `nCols`.
        Called at the end of every run that selected anything, because the
        cursor outlives this process and the next `ccMatVal` from any source
        goes wherever it was left.
        """
        self.send(haken.deselect_cell())

    def recall(self, bank: int, program: int):
        """Change preset, then wait for the device to finish announcing it.

        NOTHING may be transmitted between those two things. The Osmose "goes
        insane and requires a reboot" if it is spoken to mid-load, and this
        script has no recall gate in front of it.
        """
        self.send(haken.select_preset(bank, program))
        return self.await_quiet()

    def close(self) -> None:
        self.out.close_port()
        self.inp.close_port()
        self.other.close_port()


# ── Reporting ─────────────────────────────────────────────────────────────────

def require(dump, what: str):
    """Refuse to read anything into a window where nothing happened."""
    if not dump.matrix:
        raise SystemExit(
            f"\nno configuration came back {what} — {dump.message_count} "
            f"messages, complete={dump.complete}.\n"
            f"  Check that `usb haken mode` is `2/3 note & matrix` (it defaults\n"
            f"  to `3/3 disabled`) and that the surface app is not holding the\n"
            f"  port. NOTHING can be concluded from this run.")
    return dump


def describe(where: tuple[int, int], cell: Cell | None, named: bool = True) -> str:
    """One patch point, addressed and valued. `cell` MAY BE None.

    AN ABSENT CELL IS A STATE, NOT AN ERROR, and this raised `AttributeError`
    on it until 2026-08-03. `create` aims at an address the dump does not
    mention, so the empty case is the one it needs FIRST — and the line that
    broke was the one announcing the target, which is to say the probe could
    not say what it was about to do to the instrument. The dry run (no
    `--yes`) is what surfaced it, before any message went out.
    """
    row, col = where
    if named and 0 <= row < len(ROWS) and 0 <= col < len(COLUMNS):
        address = f"{ROWS[row]:<9} -> {COLUMNS[col]:<10}"
    else:
        address = f"({row:>2}, {col:>2})" + " " * 11
    if cell is None:
        return f"  {address} = {'not connected':<14}"
    return (f"  {address} = {cell_value_name(cell):<14}"
            f"{'  MUTED' if cell.muted else ''}")


def report_patch(dump, named: bool) -> None:
    print(f"\n  preset {dump.preset_name!r} — {len(dump.cells)} patch points, "
          f"{dump.message_count} messages\n")
    for where in sorted(dump.cells):
        print(describe(where, dump.cells[where], named))


def cmd_read(link: Link, args) -> int:
    print("asking for a configuration dump...")
    dump = require(link.dump(), "for the initial read")
    report_patch(dump, args.named)
    target = choose(dump, args.cell)
    print(f"\n  `test` would use {target} — "
          f"{describe(target, dump.cells[target], args.named).strip()}")
    print("  ...pick another with --cell ROW,COL if that one carries the sound "
          "you want to keep hearing.")
    numeric = choose_numeric(dump, None, quiet=True)
    if numeric:
        print(f"  `nudge` would use {numeric} — "
              f"{describe(numeric, dump.cells[numeric], args.named).strip()}")
    else:
        print("  `nudge` has nothing to work on here: this preset holds no "
              "numeric cell in\n  the middle of its range. Load another.")
    print()
    return 0


def cmd_point(link: Link, args) -> int:
    """Ask the device where its matrix cursor is. Writes nothing.

    THREE MESSAGES AND NO COMMIT — the safest thing in this file after `read`,
    and the one worth running first of all, because it answers a question this
    project has never asked: does the Osmose implement the editor's selection
    reply at all? If it does not, every "confirm before writing" guarantee
    below is unavailable on this instrument and that is worth knowing before
    anything is muted.
    """
    print("asking for a configuration dump, to pick a real cell...")
    dump = require(link.dump(), "for the initial read")
    where = choose(dump, args.cell)
    print(f"\nselecting {where} — "
          f"{describe(where, dump.cells[where], args.named).strip()}\n")

    echo = link.select(where)
    other = link.other_echo
    print(f"  haken port said: row={echo.row} col={echo.col} value={echo.value} "
          f"muted={echo.muted} dec={echo.dec_hi},{echo.dec_lo}")
    print(f"    matHilite={echo.hilited} wide={echo.wide} "
          f"matAtHilite={echo.contents_reported}")
    # THE OTHER WIRE, ALWAYS, AND EVEN WHEN IT IS EMPTY. This line is what
    # makes the negative below a measurement: without it, "no highlight came
    # back" says only that none came back where we happened to be listening.
    print(f"  play port  said: {len(link.other_heard)} message(s) in that window"
          f", {link.other_total} in the run"
          + (f" — matHilite={other.hilited} at row={other.row} col={other.col}"
             if other.hilited else ""))
    link.park()

    if echo.confirmed_at(*where):
        print("\n  => THE OSMOSE IMPLEMENTS THE SELECTION HANDSHAKE. A write "
              "can be aimed and\n     confirmed before it is committed, exactly "
              "as the Haken Editor does.\n")
    elif other.hilited:
        print("\n  => IT ANSWERED ON THE PLAY PORT. Nothing in this repository "
              "has ever seen a\n     configuration message on that wire. This "
              "is the loudest possible result:\n     `confirm` watches the "
              "haken port, so the safety argument for a write has\n     to be "
              "rebuilt before anything is committed. Nothing was written.\n")
    elif echo.hilited:
        print(f"\n  => it highlighted ({echo.row}, {echo.col}) and {where} was "
              f"asked for. Something\n     else is moving the cursor. Do not "
              f"write anything until that is explained.\n")
    else:
        print("\n  => NO HIGHLIGHT CAME BACK, ON EITHER PORT. Either the Osmose "
              "does not\n     implement `matHilite` (the DSP is Haken's, so "
              "this would be a surprise\n     worth recording) or the port is "
              "not carrying matrix traffic — check\n     `usb haken mode`. "
              "Nothing was written either way.\n")
    print("  Record what this said in docs/OSMOSE_MIDI_PROTOCOL.md.\n")
    return 0


# ── The experiment ────────────────────────────────────────────────────────────

def choose(dump, explicit: str | None) -> tuple[int, int]:
    """Which cell to touch.

    DETERMINISTIC AND PRINTED, never clever. There is no way to tell from the
    protocol which patch point matters least to a sound — a constant into a
    filter's bandwidth may be the whole character of the preset — so the probe
    picks the last one in address order, says so, and lets the operator
    override it after looking at `read`.

    An UNMUTED cell is required: T1 mutes it, and a cell that is already muted
    would have the probe turning a connection ON, which is the one direction
    that can get loud.
    """
    if explicit:
        row, _, col = explicit.partition(",")
        where = (int(row), int(col))
        if where not in dump.cells:
            raise SystemExit(f"the loaded preset has no patch point at {where}. "
                             f"Run `read` to see what it does have.")
        if dump.cells[where].muted:
            raise SystemExit(f"{where} is already muted, and this probe only "
                             f"ever mutes — unmuting would turn a connection "
                             f"ON. Choose another.")
        return where

    live = [w for w in sorted(dump.cells)
            if not dump.cells[w].muted
            and dump.cells[w].value != int(haken.CellValue.NONE)]
    if not live:
        raise SystemExit("this preset has no unmuted patch point to work on. "
                         "Load one with a fuller matrix and run it again.")
    return live[-1]


def choose_numeric(dump, explicit: str | None, quiet: bool = False):
    """Which cell `nudge` may step. A NUMERIC one, with room to move.

    `numDecMat`/`numIncMat` are documented as acting on the "numeric matrix
    point", so a cell naming a formula is not what they are for and what they
    would do to one is stated nowhere. That leaves the fractional constants
    (`matDec`, 49) and the integers 1..9 (50..58).

    ROOM TO MOVE IN BOTH DIRECTIONS IS REQUIRED, and it is not fussiness. The
    probe steps up and then back down, so a cell at the end of its range would
    saturate on the way out and come back one short — which reads exactly like
    "the write landed and the undo did not", the loudest wrong answer this
    script could give. A fraction at .0001 or .9999, or a constant at 1 or 9,
    is refused for that reason and not because stepping it would be unsafe.

    Fractions are preferred over integers: one hundredth of a constant is a
    smaller change to a sound than one whole unit of one.
    """
    def usable(cell) -> bool:
        if cell.muted:
            return False
        if cell.value == int(haken.CellValue.DECIMAL):
            hundredths = cell.dec_hi * 100 + cell.dec_lo
            return 1 < hundredths < 9999
        return int(haken.CellValue.ONE) < cell.value < int(haken.CellValue.NINE)

    if explicit:
        row, _, col = explicit.partition(",")
        where = (int(row), int(col))
        if where not in dump.cells:
            raise SystemExit(f"the loaded preset has no patch point at {where}. "
                             f"Run `read` to see what it does have.")
        if not usable(dump.cells[where]):
            raise SystemExit(
                f"{where} holds {cell_value_name(dump.cells[where])!r}, which "
                f"`nudge` will not touch:\n  it steps NUMERIC points only "
                f"(a fraction, or a constant 2..8), and it needs room\n  to go "
                f"up and come back — a value at the end of its range would "
                f"saturate and\n  the restore would look like a failure.")
        return where

    fractions = [w for w in sorted(dump.cells)
                 if dump.cells[w].value == int(haken.CellValue.DECIMAL)
                 and usable(dump.cells[w])]
    integers = [w for w in sorted(dump.cells) if usable(dump.cells[w])
                and dump.cells[w].value != int(haken.CellValue.DECIMAL)]
    for candidates in (fractions, integers):
        if candidates:
            return candidates[-1]
    if quiet:
        return None
    raise SystemExit(
        "this preset has no numeric patch point with room to move. `nudge` "
        "needs a\n  fractional constant, or an integer 2..8, that is not "
        "already at the end of its\n  range. Load a different preset and try "
        "again — `read` lists what each one has.")


def cell_now(link: Link, where: tuple[int, int], what: str) -> Cell | None:
    """What the device says that cell holds, from a fresh dump."""
    dump = require(link.dump(), what)
    return dump.cells.get(where)


def cmd_nudge(link: Link, args) -> int:
    """The gentlest experiment there is. ONE task message, on a confirmed cell.

    Run this before `test`. It is the only mutation in this file that carries
    no address and no value — nothing to encode wrongly — and its inverse is
    the other message of the pair.
    """
    print("baseline...")
    base = require(link.dump(), "for the baseline")
    where = choose_numeric(base, args.cell)
    original = base.cells[where]
    print(f"\n{'=' * 74}\n  target: {describe(where, original, args.named).strip()}")
    print("  it will be stepped UP one and then back DOWN one. Nothing else "
          "is touched,\n  and no ccMatVal is sent at all.")
    if not args.yes and input(
            "  proceed? [y/N] ").strip().lower() not in ("y", "yes"):
        return 1

    moved = restored = None
    try:
        print(f"\n{'-' * 74}\nN1  numIncMat...")
        link.nudge(where, +1, args.unconfirmed)
        up = cell_now(link, where, "after the increment")
        print(f"    device reports: "
              f"{describe(where, up, args.named).strip() if up else 'the cell is GONE'}")
        moved = up is not None and up != original

        print(f"\n{'-' * 74}\nN2  numDecMat...")
        link.nudge(where, -1, args.unconfirmed)
        back = cell_now(link, where, "after the decrement")
        print(f"    device reports: "
              f"{describe(where, back, args.named).strip() if back else 'the cell is GONE'}")
        restored = back == original
    finally:
        link.park()

    print(f"\n{'=' * 74}\nVERDICT\n{'-' * 74}")
    say = {True: "yes", False: "NO", None: "inconclusive — see above"}
    print(f"  N1  numIncMat moved the selected cell ... {say[moved]}")
    print(f"  N2  numDecMat put it back ............... {say[restored]}")
    if moved:
        print("\n  => THE MATRIX IS WRITABLE ON THIS INSTRUMENT. The smallest "
              "message the\n     protocol has changed a patch point and the "
              "inverse undid it. `test` is\n     the next question: whether a "
              "mute lands, and whether a recall undoes one.")
    elif moved is False and restored:
        print("\n  => nothing moved, and nothing broke. Either the Osmose "
              "ignores ccTask 88/89\n     or the cursor was not where the "
              "device thought — run `point` and read it.")
    print("\n  Record this in docs/OSMOSE_MIDI_PROTOCOL.md.\n")
    return 0


def find_home(name: str):
    """Where the loaded preset lives, so T3 can put it back."""
    from osmose.store.presets import PresetDatabase

    db = PresetDatabase.load()
    for row in db.ordered():
        if row.placed and row.name.strip().lower() == name.strip().lower():
            return row.bank, row.program
    return None


def pick_elsewhere(home):
    """Any other placed preset. T3 only needs the load to have happened."""
    from osmose.store.presets import PresetDatabase

    for row in PresetDatabase.load().ordered():
        if row.placed and (row.bank, row.program) != home:
            return row.bank, row.program, row.name
    return None


def parse_slot(text: str | None):
    if not text:
        return None
    bank, _, program = text.partition(":")
    return int(bank), int(program)


def cmd_test(link: Link, args) -> int:
    print("baseline...")
    base = require(link.dump(), "for the baseline")
    report_patch(base, args.named)

    where = choose(base, args.cell)
    original = base.cells[where]
    print(f"\n{'=' * 74}\n  target: {describe(where, original, args.named).strip()}")
    print("  it will be MUTED and then restored, with matSetMute/matClrMute "
          "and no ccMatVal\n  at all. Everything else is untouched.")
    if not args.yes and input(
            "  proceed? [y/N] ").strip().lower() not in ("y", "yes"):
        return 1

    results: dict[str, bool | None] = {"T1": None, "T2": None, "T3": None}

    try:
        # ── T1 — does a write land at all ────────────────────────────────
        print(f"\n{'-' * 74}\nT1  matSetMute...")
        link.mute_cell(where, True, args.unconfirmed)
        after = cell_now(link, where, "after the mute")
        print(f"    device reports: "
              f"{describe(where, after, args.named).strip() if after else 'the cell is GONE'}")
        results["T1"] = after is not None and after.muted and after.value == original.value
        if after is not None and after.value != original.value:
            print("    the VALUE moved as well, which the write did not ask for "
                  "— treat every result below as suspect")

        # ── T2 — and does the undo ───────────────────────────────────────
        print(f"\n{'-' * 74}\nT2  matClrMute...")
        link.mute_cell(where, original.muted, args.unconfirmed)
        back = cell_now(link, where, "after the restore")
        print(f"    device reports: "
              f"{describe(where, back, args.named).strip() if back else 'the cell is GONE'}")
        results["T2"] = back == original

        # ── T3 — can the instrument put itself back ──────────────────────
        home = parse_slot(args.home) or find_home(base.preset_name)
        elsewhere = parse_slot(args.elsewhere)
        if elsewhere is None and home is not None:
            found = pick_elsewhere(home)
            elsewhere = found[:2] if found else None
        if home is None or elsewhere is None:
            print(f"\n{'-' * 74}\nT3  SKIPPED — this probe does not know where "
                  f"{base.preset_name!r} lives.\n"
                  f"    Supply --home BANK:PROG and --elsewhere BANK:PROG "
                  f"(wire values, 0-127).")
        else:
            print(f"\n{'-' * 74}\nT3  muting again, then recalling "
                  f"{elsewhere} and coming back to {home}...")
            link.mute_cell(where, True, args.unconfirmed)
            armed = cell_now(link, where, "after the second mute")
            if armed is None or not armed.muted:
                print("    the second mute did not take — T3 says nothing")
            else:
                away = link.recall(*elsewhere)
                if not away.matrix:
                    print("    NO dump arrived after the first recall — the "
                          "stimulus is unconfirmed, so this result is discarded")
                else:
                    print(f"    away at {away.preset_name!r}")
                    home_again = link.recall(*home)
                    if not home_again.matrix:
                        print("    NO dump arrived coming home — discarded")
                    else:
                        reloaded = home_again.cells.get(where)
                        print(f"    back at {home_again.preset_name!r}: "
                              f"{describe(where, reloaded, args.named).strip() if reloaded else 'the cell is GONE'}")
                        results["T3"] = reloaded == original

    finally:
        # ALWAYS, including on Ctrl-C and including when T3 left the panel on
        # another preset — the write goes to whatever is loaded, so the restore
        # is only meaningful if home was reached. T3 recalls home itself and a
        # failure there is reported above; here the cell is written back and
        # then read from a fresh dump rather than assumed.
        #
        # `confirm=False` on purpose: the cursor guard exists to refuse a NEW
        # write, and a guard that can refuse the RESTORE would leave the
        # instrument in the state this block exists to undo. The address is in
        # the message either way — see `Link.mute_cell`. Then park the cursor,
        # because it outlives this process.
        print(f"\n{'=' * 74}\nrestoring...")
        link.mute_cell(where, original.muted, confirm=False)
        link.park()
        final = link.dump()
        got = final.cells.get(where)
        print(f"  {describe(where, got, args.named).strip() if got else 'the cell is GONE'}")
        print(f"  (was: {describe(where, original, args.named).strip()})")
        if got != original:
            print("\n  *** THE CELL IS NOT AS IT STARTED. Recall this preset "
                  "from the instrument's own front panel; a preset load "
                  "rewrites the whole matrix. ***")

    # ── The verdict ──────────────────────────────────────────────────────
    print(f"\n{'=' * 74}\nVERDICT\n{'-' * 74}")
    say = {True: "yes", False: "NO", None: "inconclusive — see above"}
    print(f"  T1  matSetMute lands on a patch point .... {say[results['T1']]}")
    print(f"  T2  ...and matClrMute undoes it ......... {say[results['T2']]}")
    print(f"  T3  a recall of the same preset undoes it  {say[results['T3']]}")

    if results["T1"] is False:
        print("\n  => The matrix is READ-ONLY over MIDI on this instrument, and "
              "that is a\n     complete answer. Record it and stop: the badge "
              "and the patch detail\n     stay as they are, and no editor is "
              "possible through this route.")
    elif results["T1"] and results["T2"] and results["T3"]:
        print("\n  => Writes land, they undo, and a recall puts the preset back. "
              "An editor\n     is safe to build: every edit is to the LOADED "
              "sound and the browser is\n     already the way out of a mistake.")
    elif results["T1"] and results["T3"] is False:
        print("\n  => THE LOUD RESULT. A write lands and a reload of the same "
              "preset does NOT\n     undo it, so an edit outlives the one "
              "gesture a player has for undoing\n     things. Do not build an "
              "editor until it is known what does clear it —\n     a power "
              "cycle, `matClear`, or nothing at all.")

    if results["T1"]:
        print("\n  NOTE WHAT IS STILL NOT ANSWERED. Every message this run sent "
              "to a cell was\n  `matSetMute`/`matClrMute` — the form the Haken "
              "Editor uses. Whether a bare\n  `ccRow`/`ccCol`/`ccMatVal` triple "
              "with no ccMatOp between it also lands, which\n  is what "
              "`haken.set_cell` builds, is UNCHANGED by this: it takes changing "
              "what a\n  cell HOLDS, which is a bigger mutation than this probe "
              "makes. See the module\n  docstring.")
    print("\n  Record this in docs/OSMOSE_MIDI_PROTOCOL.md and "
          "docs/WHAT_IS_ADJUSTABLE.md §6.1\n  either way.\n")
    return 0


def cmd_commit(link: Link, args) -> int:
    """CAN A `ccMatVal` BE COMMITTED? The one form nothing has ever sent.

    THE LAST UNPROVEN HALF. `nudge` and `test` both landed, so the instrument
    plainly takes matrix traffic — but neither sends a VALUE. `ccTask` 88/89
    steps whatever the cursor is on, and `matSetMute`/`matClrMute` change a
    flag without touching what the cell holds. The bare
    `ccRow`/`ccCol`/`ccMatVal` triple that `haken.set_cell` builds is the one
    message form the Haken Editor does not attest and this project has never
    transmitted, and it is the thing standing between a matrix VIEWER and a
    matrix EDITOR.

    IT WRITES AN EXISTING CELL, NOT AN EMPTY ONE, and that is the safety
    argument rather than a preference. A cell that already holds a value has a
    known original, so the restore is EXACT — write it back and the patch is
    bit-for-bit what it was. Writing into an empty cell would mean removing it
    afterwards, and removal is `ccMatVal` 0 (`Delete`, per the editor's own
    table), which is a SECOND unproven form: a run that could not undo itself
    would be relying on the very message it was testing.

    THE CURSOR CANNOT BE CONFIRMED on this instrument — `matSelPos` draws no
    reply, measured twice — so this is a blind write and says so. What replaces
    confirmation is a whole-patch diff either side: not "did the cell change"
    but "did ANYTHING ELSE change", because a commit that landed on the wrong
    cell is the failure this cannot otherwise see, and it would look like
    success at the cell we asked about only by luck.
    """
    print("asking for a configuration dump...")
    before = require(link.dump(), "for the baseline read")
    where = choose_numeric(before, args.cell)
    original = before.cells[where]
    print(f"\nbaseline: {len(before.cells)} patch points, "
          f"{before.preset_name!r}")
    print(f"target  : {where} — {describe(where, original, args.named).strip()}")

    # A DIFFERENT VALUE IN THE SAME VOCABULARY. Stepping a fractional constant
    # by one hundredth is the smallest audible change available and stays
    # inside the value class the cell already holds, so nothing here tests
    # "does the device accept a value it has never seen in this cell" at the
    # same time as "does a commit land at all". One question per experiment.
    if original.value != int(haken.CellValue.DECIMAL):
        print("\n  the chosen cell is not a fractional constant; refusing.")
        return 3
    hi, lo = original.dec_hi, original.dec_lo
    new_lo = lo + 1 if lo < 99 else lo - 1
    print(f"  writing 0.{hi:02d}{new_lo:02d} where it holds 0.{hi:02d}{lo:02d}")

    if not args.yes:
        raise SystemExit("\n  refusing without --yes. This COMMITS a value.")

    print("\n1. THE WRITE — bare ccRow/ccCol/ccMatVal, blind")
    link.send(haken.set_cell(*where, int(haken.CellValue.DECIMAL),
                             dec_hi=hi, dec_lo=new_lo))
    time.sleep(0.4)
    after = require(link.dump(), "to see whether it landed")
    got = after.cells.get(where)
    landed = got is not None and (got.dec_hi, got.dec_lo) == (hi, new_lo)
    print(f"   device now reports {where}: "
          f"{describe(where, got, args.named).strip() if got else 'NOTHING'}")
    print(f"   => {'THE COMMIT LANDED' if landed else 'no change — a ccMatVal is NOT enough'}")

    print(f"\n2. THE RESTORE — writing 0.{hi:02d}{lo:02d} back")
    link.send(haken.set_cell(*where, int(haken.CellValue.DECIMAL),
                             dec_hi=hi, dec_lo=lo))
    time.sleep(0.4)
    final = require(link.dump(), "to confirm the restore")
    link.park()

    # THE WHOLE PATCH, NOT THE CELL. A commit that landed somewhere else is
    # invisible at the target and obvious here.
    moved = [c for c in set(before.cells) | set(final.cells)
             if before.cells.get(c) != final.cells.get(c)]
    print(f"   {len(final.cells)} patch points; "
          f"{len(moved)} differ from the baseline")
    if moved:
        for cell in sorted(moved)[:6]:
            print(f"     {cell}: {before.cells.get(cell)} -> {final.cells.get(cell)}")
        print("\n   *** THE PATCH IS NOT AS IT WAS FOUND. Recall the preset to")
        print("       discard this — nothing was committed to flash.")
        return 1

    print("   the whole patch is byte-identical to the baseline.")
    print(f"\n=> {'A ccMatVal COMMIT WORKS, and it is reversible.' if landed else 'A ccMatVal alone does NOT commit on this firmware.'}")
    print("   Either way this was a BLIND write — the cursor cannot be")
    print("   confirmed on this instrument — so the whole-patch diff above is")
    print("   the only thing that says it went where it was aimed.\n")
    return 0


def cmd_create(link: Link, args) -> int:
    """CAN A CONNECTION BE MADE, AND CAN IT BE REMOVED? The last two forms.

    `commit` proved a `ccMatVal` lands in a cell that ALREADY HOLDS a value,
    and its docstring says plainly why it stopped there: *"writing into an
    empty cell would mean removing it afterwards, and removal is `ccMatVal` 0,
    which is a SECOND unproven form — a run that could not undo itself would be
    relying on the very message it was testing."* That is exactly right, and it
    is why this is a separate experiment rather than a flag on that one.

    ─── WHAT BREAKS THE CIRCLE ────────────────────────────────────────────

    **A recall of the same preset undoes a matrix edit.** Measured 2026-08-02
    and recorded as the loud result to watch for that did not happen: every
    matrix edit is to the LOADED sound, and reloading the slot discards it. So
    the restore does not have to use `ccMatVal` 0 at all — which means removal
    can be TESTED rather than depended on.

    Two questions, in order, each with its own whole-patch diff:

      1. CREATE — write a value into a cell the dump does not mention. The
         patch should gain exactly one point and nothing else may move.
      2. DELETE — write `ccMatVal` 0 to that same cell. The patch should return
         to the baseline exactly.

    If (2) fails the cell is left connected, and the recall in step 3 is what
    puts it right. **Step 3 runs whatever happened**, because a probe whose
    cleanup is conditional on its own result is a probe that leaves a mess in
    precisely the case it was written to discover.

    ─── WHAT IT WRITES, AND WHY THAT VALUE ────────────────────────────────

    A fractional constant at 0.0100 — `matDec` with `dec_hi` 1. The smallest
    non-zero thing in the vocabulary: audible if it is routed anywhere, near
    silent if it is, and in the same value class the instrument uses everywhere
    so nothing here tests "will it accept an exotic value" at the same time as
    "will it accept a value HERE". One question per experiment.

    THE CELL IS CHOSEN IN A ROW THE PRESET ALREADY USES, not at random. A row
    the sound does not touch would make a connection whose audibility is
    unknown; a row already carrying signal makes one whose worst case is a
    small addition to something already sounding.
    """
    print("asking for a configuration dump...")
    before = require(link.dump(), "for the baseline read")
    home = parse_slot(args.home) or find_home(before.preset_name)
    if home is None:
        raise SystemExit(
            f"cannot resolve a slot for {before.preset_name!r}, and the restore "
            f"depends on it — pass --home BANK:PROG. A dump never says where it "
            f"came from.")

    where = _empty_cell_in_a_used_row(before, args.cell)
    print(f"\nbaseline: {len(before.cells)} patch points, {before.preset_name!r}"
          f"  (home {home[0]}:{home[1]})")
    print(f"target  : {where} — {describe(where, None, args.named).strip()}"
          f"  [EMPTY: the dump does not mention it]")
    print("  writing 0.0100 into it, then ccMatVal 0 to take it away")

    if not args.yes:
        raise SystemExit("\n  refusing without --yes. This CREATES a connection.")

    made = removed = False
    try:
        print("\n1. CREATE — bare ccRow/ccCol/ccMatVal into an empty cell, blind")
        link.send(haken.set_cell(*where, int(haken.CellValue.DECIMAL),
                                 dec_hi=1, dec_lo=0))
        time.sleep(0.4)
        after = require(link.dump(), "to see whether the connection appeared")
        got = after.cells.get(where)
        made = got is not None and got.value == int(haken.CellValue.DECIMAL)
        print(f"   device now reports {where}: "
              f"{describe(where, got, args.named).strip() if got else 'NOTHING'}")
        print(f"   => {'THE CONNECTION WAS MADE' if made else 'no connection — a ccMatVal does NOT create one'}")
        _report_diff(before, after, "after the create",
                     expect_added={where} if made else set())

        print("\n2. DELETE — ccMatVal 0 (matNC) to the same cell")
        link.send(haken.set_cell(*where, int(haken.CellValue.NONE)))
        time.sleep(0.4)
        gone = require(link.dump(), "to see whether it went away")
        still = gone.cells.get(where)
        removed = still is None or still.value == int(haken.CellValue.NONE)
        print(f"   device now reports {where}: "
              f"{describe(where, still, args.named).strip() if still else 'NOTHING'}")
        print(f"   => {'THE CONNECTION WAS REMOVED' if removed else 'STILL THERE — ccMatVal 0 does NOT delete'}")
        _report_diff(before, gone, "after the delete")
    finally:
        # UNCONDITIONAL. A cleanup that only runs when the experiment succeeded
        # is a cleanup missing from the one case it exists for.
        print(f"\n3. THE RESTORE — recalling {home[0]}:{home[1]}, which is measured to")
        print("   discard a matrix edit and does NOT use either message under test")
        link.recall(*home)
        time.sleep(0.6)

    final = require(link.dump(), "to confirm the restore")
    link.park()
    _report_diff(before, final, "after the recall")

    print(f"\n=> create: {'WORKS' if made else 'DOES NOT WORK'}"
          f"   ·   delete: {'WORKS' if removed else 'DOES NOT WORK'}")
    print("   Both were BLIND writes — this instrument does not answer")
    print("   `matSelPos` — so the whole-patch diffs above are the only thing")
    print("   that says they went where they were aimed.\n")
    return 0 if (made and removed) else 1


def _empty_cell_in_a_used_row(dump, explicit: str | None) -> tuple[int, int]:
    """An address the dump does not mention, in a row the preset already uses.

    A row the sound does not touch would make a connection whose audibility is
    unknown. A row already carrying signal makes one whose worst case is a
    small addition to something already sounding.
    """
    if explicit:
        row, _, col = explicit.partition(",")
        where = (int(row), int(col))
        if where in dump.cells:
            raise SystemExit(
                f"{where} already holds "
                f"{describe(where, dump.cells[where]).strip()} — this mode needs "
                f"an EMPTY cell. `commit` is the one that writes an existing one.")
        return where

    used_rows = sorted({r for r, _ in dump.cells})
    if not used_rows:
        raise SystemExit("the loaded preset has no patch points at all; "
                         "there is no 'row it already uses' to aim at.")
    for row in used_rows:
        # `ribbon.COLUMNS`, not a third copy of 61. This read
        # `haken.COLUMNS if hasattr(haken, "COLUMNS") else 61` until
        # 2026-08-04 — `haken` has never defined COLUMNS, so the guard was
        # permanently false and the 61 was a silent literal. That is the
        # "two readings of one header, each correct-looking" fault this very
        # file warns about further up.
        for col in range(ribbon.COLUMNS):
            if (row, col) not in dump.cells:
                return (row, col)
    raise SystemExit("every column of every used row is occupied; pass --cell.")


def _report_diff(before, after, when: str, expect_added=frozenset()) -> None:
    """The WHOLE patch, not the cell. A write that landed somewhere else is
    invisible at the target and obvious here."""
    moved = {c for c in set(before.cells) | set(after.cells)
             if before.cells.get(c) != after.cells.get(c)}
    unexpected = moved - set(expect_added)
    print(f"   {len(after.cells)} patch points; {len(moved)} differ from the "
          f"baseline {when}")
    for cell in sorted(unexpected)[:6]:
        print(f"     UNEXPECTED {cell}: {before.cells.get(cell)} -> "
              f"{after.cells.get(cell)}")
    if unexpected:
        print("     *** something moved that was not aimed at.")


#: What each action does, and whether it changes anything on the instrument.
#: THE SECOND COLUMN IS THE WHOLE SAFETY MODEL — the lock, the confirmation
#: prompt and the interrupt message are all driven off it rather than off a
#: list of action names repeated three times, which is how `point` would have
#: ended up outside the lock by omission.
ACTIONS = {
    "read":  (lambda link, args: cmd_read(link, args),  False),
    "point": (lambda link, args: cmd_point(link, args), False),
    "nudge": (lambda link, args: cmd_nudge(link, args), True),
    "test":  (lambda link, args: cmd_test(link, args),  True),
    "commit": (lambda link, args: cmd_commit(link, args), True),
    "create": (lambda link, args: cmd_create(link, args), True),
}


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=list(ACTIONS))
    parser.add_argument("--cell", help="ROW,COL — which patch point to touch")
    parser.add_argument("--home", help="BANK:PROG of the loaded preset (wire values)")
    parser.add_argument("--elsewhere", help="BANK:PROG to recall away to")
    parser.add_argument("--named", action="store_true", default=True,
                        help="name the rows and columns (default)")
    parser.add_argument("--numeric", dest="named", action="store_false",
                        help="...or give the bare (row, col)")
    parser.add_argument("--yes", action="store_true",
                        help="do not ask before writing")
    parser.add_argument(
        "--unconfirmed", action="store_true",
        help="write even if the device never confirms the cursor. A LAST "
             "RESORT: it means this instrument does not implement the "
             "editor's selection reply, which is a finding worth recording "
             "before writing blind on it.")
    args = parser.parse_args()

    run, mutates = ACTIONS[args.action]

    if mutates and SCAN_LOCK.exists():
        raise SystemExit(
            f"{SCAN_LOCK} exists — something else is driving the Osmose.\n"
            "  Stop the surface app first: two clients interleaving "
            "configToMidi corrupts\n  both captures, and a second client is "
            "also the only plausible source of the\n  `matBegPos` that would "
            "turn a selection into a drag.")

    link = Link()
    if mutates:
        SCAN_LOCK.write_text(f"{os.getpid()}\n")
    try:
        return run(link, args)
    except KeyboardInterrupt:
        print("\ninterrupted — the device may be left with one cell changed; "
              "recall the preset at the instrument to rewrite the matrix, then "
              "re-run `read` to confirm")
        return 130
    finally:
        link.close()
        if mutates:
            SCAN_LOCK.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
