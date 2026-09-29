#!/usr/bin/env python3
"""Does a preset load wipe a pedal assignment, does idPresPed stop it, and does
either of them survive the instrument being switched off?

    python3 scripts/probe_preserve.py read           # safe: report, change nothing
    python3 scripts/probe_preserve.py test           # the 2x2 across a recall, restores
    python3 scripts/probe_preserve.py flash --yes    # WRITES FLASH. Then power cycle.
    python3 scripts/probe_preserve.py flash-check     # ...after the power cycle
    python3 scripts/probe_preserve.py flash-restore --yes   # put it back

EVERYTHING IS SENT TO THE HAKEN PORT AND BOTH PORTS ARE LISTENED TO. The
stream-20 pokes are the configuration protocol, which exists on the Haken wire
and nowhere else, so there is no question about where to write. The play port
is opened for listening and never sent to, because `await_quiet` waits for a
dump the INSTRUMENT volunteers after a recall — a window the device opens
rather than one our request does — and on one wire a burst arriving elsewhere
is indistinguishable from its saying nothing. Added 2026-08-03; the flags
themselves were measured before it, on the Haken port alone, and every one of
those results is a value read back rather than a silence.

The Assign page writes Pedal1/Pedal2 as stream-20 pokes. They land — that was
measured, and they do not revert on their own. But the EaganMatrix has three
PRESERVE flags that decide what a preset load is allowed to overwrite:

    id 56  idPresSurf   surface processing (round, split, mono)
    id 57  idPresPed    the pedal assignments  (Ped1/2, jackShift, min, max)
    id 58  idPresEnc    encoding               (Bend, Ycc, Zcc, routing)

`read` answers "what are they set to right now". `test` runs the 2x2 that
settles the recall question: assignment across a recall with preserve OFF, then
with it ON.

Both phases print what they actually observed rather than a conclusion, and the
script restores the preset, the assignment and the flag on the way out —
including on Ctrl-C.

The device must not be receiving anything else while a preset change is in
flight, so every recall here is followed by a wait for the device to go quiet
before another byte is sent — and, as of 2026-08-02, NOTHING IS SENT AT ALL
until the wire has been quiet first, in any subcommand. A wasted run is the
correct outcome of a busy wire; there is no version of this worth forcing.


════════════════════════════════════════════════════════════════════════════════
THE THIRD KIND OF LASTING: DOES A WRITE SURVIVE THE POWER SWITCH?
════════════════════════════════════════════════════════════════════════════════

`CLAUDE.md` records the trap this probe was built for: *a write that reads back
correct is not a write that LASTS*. `Pedal2` was accepted, confirmed and stable
for eighteen seconds and reverted the moment the preset changed, so the rule
became "verify a configuration write across a recall, not just across time".

There is a further step nobody has taken, and it is a THIRD kind of lasting.
`Task.CUR_GLO_TO_FLASH` = 8 is in `osmose/wire/haken.py` and `haken.flash_commit()`
builds it. The vendor's own header is blunter than our comment:

    curGloToFlash = 8 — the header's write of globals, calibration, Map and
    current preset to flash (HakenMidi.h:751, dated 5.12)

Dated 5.12 against this unit's 10.52, so the firmware has had it for years.
**Nothing in this repository has ever sent it.** Every preserve flag the panel
writes today is therefore a RAM write, and whether it is still there after the
instrument has been switched off and on is unmeasured — in either direction.
The panel ships the feature (`On Preset Load` on the Assign and Voice pages)
regardless, which is the reason to find out.

WRITING TO FLASH IS MORE CONSEQUENTIAL THAN WRITING TO RAM, and the difference
is not one of degree:

  * A RAM write is undone by a power cycle. That is the whole of its blast
    radius, and it is why `test` can be run casually. A FLASH write is undone
    only by another flash write — if this probe crashes, or the operator walks
    away, the instrument keeps the value.
  * The header says `global/calib/Map/current`, not "the preserve flags".
    **It commits the CALIBRATION and the tuning Map as well**, whatever they
    happen to hold in RAM at that moment. This probe does not touch either and
    cannot: a commit takes what is there. If something else has disturbed them
    in this session, the commit makes that permanent too.
  * Flash has finite write endurance. One commit is nothing; a loop is not.
    Every subcommand here sends AT MOST ONE `ccTask 8` per invocation, and
    there is no repeat mode, on purpose.
  * `curGloToFlash` is marked `rx:` in the header and has no `tx:` counterpart,
    so the device OWES NO ACKNOWLEDGEMENT. There is no message that means
    "committed".

For all four reasons `flash` and `flash-restore` require an explicit `--yes`,
and `flash` records the pre-write value of ALL THREE flags into a receipt file
before it sends anything — so `flash-restore` can put the instrument back even
though the process that wrote it is long gone by then.


WHAT THIS PROBE CANNOT DO, STATED FIRST BECAUSE IT SHAPES EVERYTHING ELSE.

**It cannot power cycle the Osmose.** There is no message for it, no relay on
this rig, and no ssh into a mains switch. So the probe cannot answer its own
question in one run — and pretending otherwise, by declaring success on the
device's silence or on the value still reading back correct thirty seconds
later, would be the third repetition of this project's oldest mistake. Reading
back correct is exactly what `Pedal2` did.

What it CAN do is make the manual step trivial and unambiguous: write one flag,
commit, print in as many words what the operator must do and what to type
afterwards, and leave a receipt on disk so the run AFTER the power cycle knows
what was written, to what, under which preset, and what the value was before.

ONE THING IT MIGHT SEE IN-SESSION, AND IT IS A BONUS RATHER THAN THE
MEASUREMENT. `ccTask` is a `tx:` report channel as well as an `rx:` request one,
and the header has `finalizing = 125` as a transmitted message-bar report. If
this firmware sends one back, that is the device saying it ACTED, with no power
cycle — the only acknowledgement this protocol offers anywhere near a commit. If
it does not, that proves NOTHING: `finalizing` is the Continuum's message bar
and the Osmose's front panel is Expressive E's, which is the same shape of
argument as the Haken handshake. The probe reports which happened and draws no
conclusion from silence.


WHAT `flash-check` CAN AND CANNOT PROVE, precisely.

  PROVES, if the value comes back changed: the flag the probe wrote is what the
  instrument reports after a cold start. Something made it durable.

  DOES NOT PROVE that `ccTask 8` is what made it durable. Two other stories fit
  the same observation, and only a control run separates them:

    (a) the written value happens to be the power-on default anyway, so it
        would have read that way with no commit at all. `flash` writes the
        OPPOSITE of what it found precisely to make this unlikely — but "what
        the instrument was showing" is not the same fact as "what it powers on
        with", and this probe has no way to learn the second without a power
        cycle it did not cause.
    (b) a plain stream-20 poke is already persistent on this firmware and the
        commit was decorative.

  THE CONTROL FOR BOTH is printed by `flash-check` when the answer is yes:
  `flash-restore --yes --no-commit` writes the ORIGINAL value back to RAM and
  sends NO commit. Power cycle again. If the instrument comes up holding the
  COMMITTED value, the RAM write was transient and flash is what held it — the
  commit did the work. If it comes up holding the RESTORED value, poking is
  persistent by itself and `ccTask 8` was not the mechanism.

  ALSO DOES NOT PROVE anything about a flag on a DIFFERENT preset. The three
  ids are stream-20 configuration and this project cannot yet say whether they
  are global or per-preset. What is known, off disk, with no instrument: within
  ONE capture session two different presets report identical flags — `altersaw`
  and `ambiant analog 1` in `tests/fixtures/corpus/scan-segment-b30p07-p10.json` (off the tree since 2026-09-28: the private osmose-data repository's fixtures/, and git history),
  both 0/1/1 — and a different session's capture reports different ones
  (`config-dump-fat-model-d.json` (off the tree since 2026-09-28: the private osmose-data repository's fixtures/, and git history), 0/0/0). That is consistent with global, and
  equally consistent with per-preset plus a coincidence. So `flash-check`
  records the preset name at commit time and SAYS SO LOUDLY if a different one
  is loaded when the check runs: a flag read off another preset is not the same
  measurement.

  AND IT CANNOT PROVE THE INSTRUMENT WAS SWITCHED OFF. A device that was never
  power cycled reports the RAM value and looks exactly like a successful
  commit. That is the one thing the operator has to get right, and it is the
  other reason a SURVIVED needs the control run before it means anything.

Created 2026-07-30 for TODO item 1. The flash family added 2026-08-02.
"""

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import Dump, decode  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN, OSMOSE_KEYS  # noqa: E402

# The ids this probe reports on every dump. Everything else is noise here.
WATCHED = [
    (haken.Mat.BEND_RANGE, "BendRange"),
    (haken.Mat.PEDAL_1, "Pedal1"),
    (haken.Mat.PEDAL_2, "Pedal2"),
    (haken.Mat.JACK_SHIFT, "JackShift"),
    (haken.Mat.PRES_SURF, "PresSurf"),
    (haken.Mat.PRES_PED, "PresPed"),
    (haken.Mat.PRES_ENC, "PresEnc"),
]

# Pedal values are CC numbers; 12..17 are macros i..vi. The probe writes one of
# these, so the result is visible on the panel as well as in the dump.
MACRO_CCS = list(range(12, 18))

#: The three preserve flags, by the name a person types. ALL THREE ARE RECORDED
#: by `flash` even though it writes one: a flash commit takes everything that is
#: in RAM, so the receipt has to describe everything that could have been made
#: permanent, not only the field under test.
FLAGS: dict[str, tuple[int, str]] = {
    "pres-surf": (int(haken.Mat.PRES_SURF), "PresSurf"),
    "pres-ped": (int(haken.Mat.PRES_PED), "PresPed"),
    "pres-enc": (int(haken.Mat.PRES_ENC), "PresEnc"),
}

#: Where the pre-write state is left for the run AFTER the power cycle. It is
#: the only thing that crosses it — the process does not.
#:
#: NOT in `~/.local/share/osmose/` and not beside the preset database: this is
#: scratch for a probe, and those two belong to the application.
RECEIPT_DEFAULT = Path.home() / ".osmose-flash-receipt.json"

#: The lock the app and the scanner honour (`engine._may_poll`). Held for the
#: flash family ONLY: the panel's ten-second idle poll landing in the middle of
#: `read` or `test` costs a re-run, and landing in the middle of a flash commit
#: costs whatever it left in RAM.
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

#: `ccTask` 125, `finalizing` — "tx: left msg 'finalizing flash'". The one
#: message that would be the device acknowledging a commit. Its ABSENCE is not
#: evidence; see the docstring.
TASK_FINALIZING = 125

#: How quiet the wire must be before anything is transmitted, and how long to
#: wait for it. A preset change is ~1.4 s of traffic and transmitting into one
#: is the fault this instrument needs a reboot to recover from.
QUIET_NEEDED = 0.6
QUIET_PATIENCE = 25.0


# ══ Refusals ══════════════════════════════════════════════════════════════════

class Refused(Exception):
    """Something was about to be sent that must not be."""


def refuse_if_dangerous(message: mido.Message) -> None:
    """The last check before a message reaches the wire. Raises `Refused`.

    A FUNCTION RATHER THAN THREE LINES INSIDE `Link.send`, so that it can be
    tested with no port open — which is the only way a guard like this ever gets
    tested at all.

    CC 117 is the DSP ping, and the Osmose silently disables `haken local
    control` when one arrives on Port 2. Nothing in this script builds one; the
    check is here because the class of fault is "a helper produced a message
    nobody looked at", and this project already has two of those —
    `haken.set_macro(46)` and `set_macro(88)` both resolve to CC 117 with no
    guard of their own, blocked only by `router.py`, which a script talking to
    rtmidi directly does not go through.

    The channel is not consulted on purpose: the app's router blocks CC 117
    outbound on EVERY channel, and a probe should be at least as careful as the
    thing it is probing for.
    """
    if (message.type == "control_change"
            and message.control == int(haken.CC.MACRO_46_88)):
        raise Refused(
            "CC 117 is the DSP ping. The Osmose silently disables "
            "`haken local control` when it arrives on Port 2. NOT SENT.")


# ══ The wire ══════════════════════════════════════════════════════════════════

class Link:
    """The Haken port, in and out, with dump-and-decode — plus the play port.

    THE SECOND LISTENER IS ABOUT CAPABILITY AND NOT ABOUT TODAY'S WORDING.
    This probe is careful with silence already: `require()` refuses a window in
    which nothing arrived, `survives()` discards a recall the device did not
    announce, and the `curGloToFlash` report says in as many words that no
    acknowledgement is expected and its absence proves nothing. All of that is
    a property of sentences somebody wrote, and one edit away from a run
    printing "no `ccTask` 125 came back" as though it meant something.

    What the second wire changes is what the run COULD have seen. `await_quiet`
    listens for a dump the instrument volunteers after a recall — a window
    OPENED BY THE DEVICE rather than by our request — and on one wire a burst
    arriving elsewhere is indistinguishable from the instrument saying nothing.
    Every configuration request still goes to the Haken port, which is the only
    wire the configuration protocol exists on; the play port is never sent to.

    A missing play port is not fatal, and the run says so rather than letting a
    reader assume both were open.
    """

    def __init__(self) -> None:
        import rtmidi

        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        outs, ins = self.out.get_ports(), self.inp.get_ports()
        target_out, target_in = OSMOSE_HAKEN.match(outs), OSMOSE_HAKEN.match(ins)
        if target_out is None or target_in is None:
            raise SystemExit(f"no Osmose Haken port.\n  out: {outs}\n  in : {ins}")
        self.out.open_port(outs.index(target_out), name="preserve")
        self.inp.open_port(ins.index(target_in), name="preserve")
        self.inp.ignore_types(sysex=False, timing=True, active_sense=True)
        self.name = target_out
        self.sent = 0

        self.other = None
        self.other_name = OSMOSE_KEYS.match(ins)
        if self.other_name == target_in:
            # ONE NAME MATCHING BOTH SPECS is a host with a single
            # undifferentiated "Osmose" port. Opening it twice and calling one
            # copy "play" would manufacture the second wire rather than find it.
            self.other_name = None
        if self.other_name:
            self.other = rtmidi.MidiIn()
            self.other.open_port(ins.index(self.other_name), name="preserve-play")
            self.other.ignore_types(sysex=False, timing=False, active_sense=False)
        self.other_heard: list = []
        self.other_total = 0

        print(f"port haken  in  : {target_in}")
        print(f"port haken  out : {target_out}   <- everything is sent here")
        if self.other_name:
            print(f"port play   in  : {self.other_name}   (listening only)")
        else:
            print("port play   in  : NOT FOUND — anything the instrument")
            print("                  volunteered there would read as silence.")
        print(flush=True)

    # ── Sending, and what is refused ─────────────────────────────────────

    def send(self, message: mido.Message) -> None:
        """Transmit one message, having checked it is one we may transmit.

        THE REFUSAL IS AT THE POINT OF TRANSMISSION AND NOT AT THE CALL SITE,
        so every message this script emits passes it.
        """
        refuse_if_dangerous(message)
        self.out.send_message(message.bytes())
        self.sent += 1

    # ── Reading ──────────────────────────────────────────────────────────

    def poll_other(self) -> None:
        """Drain the play port into a list of its own."""
        if self.other is None:
            return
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

    def wait_until_quiet(self, needed: float = QUIET_NEEDED,
                         patience: float = QUIET_PATIENCE) -> bool:
        """THE ONE RULE. Returns False if the wire never settles.

        A caller that gets False must send NOTHING. "Never transmit while a
        preset change is underway" is not advice about politeness — the Osmose
        goes insane and requires a reboot — and a busy wire is exactly what a
        preset change looks like from here.

        BOTH WIRES, and the play one is nearly free: it says nothing at all
        unless somebody is playing, which is one of the three things this gate
        refuses to send through and the only one the Haken port cannot see.
        """
        started = last = time.monotonic()
        while time.monotonic() - started < patience:
            before = len(self.other_heard)
            self.poll_other()
            if (self.inp.get_message() is not None
                    or len(self.other_heard) != before):
                last = time.monotonic()
            elif time.monotonic() - last >= needed:
                return True
            time.sleep(0.005)
        return False

    def require_quiet(self, what: str) -> None:
        if not self.wait_until_quiet():
            raise SystemExit(
                f"\nthe wire never went quiet before {what} — NOTHING WAS SENT.\n"
                "  Something is dumping, a preset change is underway, or "
                "somebody is playing.\n"
                "  That is the gate doing its job. Try again when the "
                "instrument is idle.")

    def collect(self, timeout: float, quiet: float) -> list:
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
        # ONE LAST LOOK AT THE OTHER WIRE, or a message that arrived on it as
        # this window closed is counted against the next one.
        self.poll_other()
        return messages

    def dump(self, timeout: float = 10.0, quiet: float = 1.0) -> Dump:
        """Ask for a configuration dump and decode what comes back."""
        self.require_quiet("asking for a configuration dump")
        self.drain()
        self.send(haken.request_config_dump())
        return decode(self.collect(timeout, quiet))

    def await_quiet(self, timeout: float = 12.0, quiet: float = 1.5) -> Dump:
        """Listen without asking — for the dump a preset change volunteers.

        Returns the decode, which is also the proof that the recall happened.
        Concluding from a window in which nothing arrived is how this project
        got two of its wrong answers, so the caller checks `complete`.
        """
        return decode(self.collect(timeout, quiet))

    # ── Writing ──────────────────────────────────────────────────────────

    def poke(self, poke_id: int, value: int) -> None:
        self.require_quiet(f"poking stream-20 id {int(poke_id)}")
        for message in haken.mat_poke(poke_id, value):
            self.send(message)
        time.sleep(0.3)

    def recall(self, bank: int, program: int) -> Dump:
        """Change preset, then wait for the device to finish announcing it.

        NOTHING may be transmitted between those two things.
        """
        self.require_quiet(f"recalling bank {bank} program {program}")
        for message in haken.select_preset(bank, program):
            self.send(message)
        return self.await_quiet()

    def close(self) -> None:
        self.out.close_port()
        self.inp.close_port()
        if self.other is not None:
            self.other.close_port()


# ══ Reporting ═════════════════════════════════════════════════════════════════

def line(dump: Dump) -> str:
    parts = [f"{name}={dump.mat(int(poke_id))}" for poke_id, name in WATCHED]
    return f"  {dump.preset_name!r:<24} " + "  ".join(parts)


def preserve_flags(dump: Dump) -> dict[str, int | None]:
    """The three preserve flags a dump states, by the name a person types.

    `None` where the dump did not state one — which is what an announcement
    burst looks like, and is a different fact from zero.
    """
    return {name: dump.matrix.get(poke_id) for name, (poke_id, _) in FLAGS.items()}


def task_reports(messages: list) -> list[int]:
    """Every `ccTask` value the device sent back, in order.

    `ccTask` is a `tx:` report channel as well as an `rx:` request one, so this
    is where an acknowledgement would appear if there is one at all. Pure, so it
    can be exercised against a committed capture.
    """
    return [message.value for message in messages
            if message.type == "control_change"
            and getattr(message, "channel", None) == haken.CH_CONFIG
            and message.control == int(haken.CC.TASK)]


def require(dump: Dump, what: str) -> Dump:
    """Refuse to read anything into a window where nothing happened."""
    if not dump.matrix:
        raise SystemExit(f"\nno configuration came back {what} — "
                         f"{dump.message_count} messages, complete={dump.complete}.\n"
                         f"Is the Osmose powered on, and the MIDI/USB link up?\n"
                         f"Check too that `usb haken mode` is `2/3 note & matrix`: "
                         f"at `3/3 disabled` the device answers nothing at all.")
    return dump


def cmd_read(link: Link) -> int:
    print("asking for a configuration dump...\n")
    dump = require(link.dump(), "for the initial read")
    print(line(dump))
    print(f"\n  ({dump.message_count} messages, complete={dump.complete})")
    preserved = [name for poke_id, name in WATCHED
                 if name.startswith("Pres") and dump.mat(int(poke_id))]
    print(f"\npreserve flags currently SET: {preserved or 'none'}")
    return 0


# ══ The recall experiment ═════════════════════════════════════════════════════

def find_home(name: str):
    """Where the loaded preset lives, so the probe can put it back."""
    from osmose.store.presets import PresetDatabase

    db = PresetDatabase.load()
    for row in db.ordered():
        if row.placed and row.name.strip().lower() == name.strip().lower():
            return row.bank, row.program
    return None


def pick_elsewhere(home, avoid_value: int):
    """Another slot, ideally one whose own Pedal2 differs from what we write.

    A recall that would have set Pedal2 to the same value we wrote proves
    nothing either way, so the choice matters.
    """
    from osmose.store.presets import PresetDatabase

    db = PresetDatabase.load()
    fallback = None
    for row in db.ordered():
        if not row.placed or (row.bank, row.program) == home:
            continue
        fallback = fallback or (row.bank, row.program, row.name, row.slider_macro)
        stored = row.slider_macro
        if stored is not None and (stored - 1 + 12) != avoid_value:
            return row.bank, row.program, row.name, stored
    return fallback


def survives(link: Link, target: int, elsewhere, home) -> bool | None:
    """Write Pedal2 = target, recall elsewhere, and say whether it held."""
    link.poke(haken.Mat.PEDAL_2, target)
    after_write = require(link.dump(), "after writing Pedal2")
    got = after_write.mat(int(haken.Mat.PEDAL_2))
    print(f"    wrote Pedal2={target}, device reports {got}")
    if got != target:
        print("    the write itself did not take — nothing below is meaningful")
        return None

    bank, program, name, _stored = elsewhere
    print(f"    recalling {name!r} (bank {bank}, program {program})...")
    announced = link.recall(bank, program)
    if not announced.matrix:
        print("    NO dump arrived after the recall — the stimulus is unconfirmed, "
              "so this result is discarded")
        return None
    print(line(announced))

    held = announced.mat(int(haken.Mat.PEDAL_2)) == target
    print(f"    Pedal2 after the preset load: "
          f"{announced.mat(int(haken.Mat.PEDAL_2))}  ->  "
          f"{'SURVIVED' if held else 'WIPED'}")

    print(f"    returning to bank {home[0]}, program {home[1]}...")
    link.recall(*home)
    return held


def cmd_test(link: Link) -> int:
    print("baseline...\n")
    base = require(link.dump(), "for the baseline")
    print(line(base))

    home = find_home(base.preset_name)
    if home is None:
        raise SystemExit(
            f"\n{base.preset_name!r} is not a placed preset in the database, so "
            f"this probe cannot put it back afterwards.\nLoad a factory preset "
            f"(banks 30-34) and run it again.")
    print(f"\n  home slot: bank {home[0]}, program {home[1]}")

    was_pedal2 = base.mat(int(haken.Mat.PEDAL_2))
    was_flag = base.mat(int(haken.Mat.PRES_PED))
    target = next(cc for cc in MACRO_CCS if cc != was_pedal2)

    elsewhere = pick_elsewhere(home, target)
    if elsewhere is None:
        raise SystemExit("the database has no second placed preset to recall")
    print(f"  will write Pedal2={target} (macro {target - 11}) and recall "
          f"{elsewhere[2]!r}, whose scanned slider macro is {elsewhere[3]}")

    results: dict[int, bool | None] = {}
    try:
        for flag in (0, 1):
            print(f"\n{'=' * 70}\nidPresPed = {flag}"
                  f"  ({'preserve OFF — as the app ships' if flag == 0 else 'preserve ON'})"
                  f"\n{'-' * 70}")
            link.poke(haken.Mat.PRES_PED, flag)
            check = require(link.dump(), "after setting idPresPed")
            reported = check.mat(int(haken.Mat.PRES_PED))
            print(f"    device reports PresPed={reported}")
            if reported != flag:
                print("    the flag did not take — skipping this phase")
                results[flag] = None
                continue
            results[flag] = survives(link, target, elsewhere, home)
    finally:
        print(f"\n{'=' * 70}\nrestoring...")
        link.recall(*home)
        if was_pedal2 is not None:
            link.poke(haken.Mat.PEDAL_2, was_pedal2)
        if was_flag is not None:
            link.poke(haken.Mat.PRES_PED, was_flag)
        final = link.dump()
        print(line(final))
        print(f"  (was: Pedal2={was_pedal2}, PresPed={was_flag})")

    print(f"\n{'=' * 70}\nVERDICT\n{'-' * 70}")
    for flag, held in results.items():
        state = {True: "survived the preset load",
                 False: "was WIPED by the preset load",
                 None: "inconclusive — see above"}[held]
        print(f"  idPresPed = {flag}:  the assignment {state}")

    if results.get(0) is False and results.get(1) is True:
        print("\n  => The bug is real AND idPresPed is the fix.")
    elif results.get(0) is False and results.get(1) is False:
        print("\n  => The bug is real and idPresPed does NOT fix it. The Assign "
              "page's pedal controls cannot be made to stick from here.")
    elif results.get(0) is True:
        print("\n  => No bug: the assignment already survives a preset load.")
    return 0


# ══ The flash experiment ══════════════════════════════════════════════════════
#
# Everything from here to `cmd_flash` is PURE. It is what crosses the power
# cycle, and it is the only part of this probe that can be wrong in a way nobody
# notices at the instrument — a wrong reading of "did it survive" looks exactly
# like a right one. `tests/test_preserve_flash.py` drives it off the committed
# captures.

@dataclass(frozen=True)
class Receipt:
    """What `flash` did, written to disk BEFORE it did any of it.

    THE PROCESS DOES NOT SURVIVE THE POWER CYCLE AND THIS DOES. Everything
    `flash-check` and `flash-restore` need is here, including the two things
    easiest to lose: which preset was loaded when the commit went out (a flag
    read off a different preset is not the same measurement), and the ORIGINAL
    value of all three flags (a commit takes whatever is in RAM, so the receipt
    describes everything that could have been made permanent, not only the field
    under test).
    """

    flag: str                       # the key in FLAGS
    poke_id: int
    original: int | None            # what the device reported before the write
    written: int                    # what the probe wrote
    originals: dict                 # all three flags, as found
    preset_name: str
    firmware: str
    committed: bool                 # was ccTask 8 actually sent?
    acknowledged: bool              # did ccTask 125 `finalizing` come back?
    when: str

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=True) + "\n"

    @classmethod
    def from_json(cls, text: str) -> Receipt:
        raw = json.loads(text)
        missing = [f for f in cls.__dataclass_fields__ if f not in raw]
        if missing:
            raise ValueError(f"receipt is missing {missing}")
        return cls(**{f: raw[f] for f in cls.__dataclass_fields__})


@dataclass(frozen=True)
class FlashVerdict:
    """What a post-power-cycle reading means, and what it does not."""

    state: str          # SURVIVED / REVERTED / NEITHER / UNREADABLE / AMBIGUOUS
    detail: str
    preset_changed: bool

    @property
    def conclusive(self) -> bool:
        return self.state in ("SURVIVED", "REVERTED") and not self.preset_changed


def opposite(value: int | None) -> int:
    """What to write, so that the answer can be told apart from doing nothing.

    Writing back what is already there measures nothing at all, and a probe that
    did it would report a confident SURVIVED for a commit that never happened.
    `None` — the device did not state the flag — is treated as 0; `flash` refuses
    to run in that case anyway, since there would be no original to restore.
    """
    return 0 if value else 1


def flash_verdict(receipt: Receipt, observed: int | None,
                  preset_name: str) -> FlashVerdict:
    """Read a post-power-cycle flag against what was committed. PURE.

    The five states are deliberately not collapsed into a boolean. `REVERTED`
    and `NEITHER` are both "no", and only one of them is a CLEAN no — a third
    value means something moved the flag that was neither us nor the power
    cycle, and reporting that as a plain failure throws away the only
    interesting part of it.
    """
    changed = preset_name.strip().lower() != receipt.preset_name.strip().lower()

    if receipt.original is not None and receipt.written == receipt.original:
        return FlashVerdict(
            "AMBIGUOUS",
            f"the probe wrote {receipt.written}, which is what the flag "
            f"already held. Nothing here can tell a commit from a no-op.",
            changed)
    if observed is None:
        return FlashVerdict(
            "UNREADABLE",
            "the dump did not state this flag at all. That is what an "
            "announcement burst looks like — ask for a full configuration.",
            changed)
    if observed == receipt.written:
        return FlashVerdict(
            "SURVIVED",
            f"{receipt.flag} reads {observed}, the value that was committed "
            f"(it was {receipt.original} before).",
            changed)
    if observed == receipt.original:
        return FlashVerdict(
            "REVERTED",
            f"{receipt.flag} reads {observed}, the value it held BEFORE the "
            f"commit. The write did not outlive the power cycle.",
            changed)
    return FlashVerdict(
        "NEITHER",
        f"{receipt.flag} reads {observed}, which is neither the committed "
        f"{receipt.written} nor the original {receipt.original}. Something "
        f"else moved it.",
        changed)


def describe(verdict: FlashVerdict, receipt: Receipt) -> list[str]:
    """The verdict in words, including what it does NOT establish. PURE."""
    lines = [f"  {verdict.state}: {verdict.detail}"]
    if verdict.preset_changed:
        lines += [
            "",
            "  BUT A DIFFERENT PRESET IS LOADED.",
            f"    committed under {receipt.preset_name!r}; this reading is not.",
            ("    The preserve flags are stream-20 configuration and this "
             "project cannot yet"),
            ("    say whether they are global or per-preset, so this may be a "
             "reading about"),
            ("    the OTHER preset. Recall the original and run flash-check "
             "again."),
        ]
    if verdict.state == "SURVIVED" and not verdict.preset_changed:
        lines += [
            "",
            "  WHAT THIS DOES NOT ESTABLISH: that `ccTask 8` is what made it",
            "  durable. Two other stories fit the same observation —",
            "    (a) the committed value is the power-on default anyway;",
            "    (b) a plain stream-20 poke is already persistent, and the",
            "        commit was decorative.",
            "  THE CONTROL, and it costs one more power cycle:",
            "",
            ("      python3 scripts/probe_preserve.py flash-restore "
             "--yes --no-commit"),
            "      <power cycle the Osmose>",
            "      python3 scripts/probe_preserve.py flash-check",
            "",
            (f"    comes up {receipt.written} again -> the RAM write was "
             f"transient and FLASH"),
            "                        held it; the commit did the work.",
            (f"    comes up {receipt.original}        -> a plain poke is "
             f"persistent by itself and"),
            "                        ccTask 8 was not the mechanism.",
            "",
            "  EITHER WAY, finish with `flash-restore --yes` so the instrument",
            "  is left as it was found.",
        ]
    if verdict.state == "REVERTED":
        lines += [
            "",
            "  This is a clean NO, and it is the useful half of the result:",
            "  the panel's preserve toggles are RAM-only on this firmware, so",
            "  `On Preset Load` has to be re-sent every session and the surface",
            "  must not imply otherwise.",
            "",
            "  Nothing needs restoring — the instrument already put it back.",
            "  Confirm with `read`.",
        ]
    return lines


def read_receipt(path: Path) -> Receipt:
    if not path.exists():
        raise SystemExit(
            f"\nno receipt at {path}.\n"
            "  `flash-check` and `flash-restore` read what `flash` wrote. Run\n"
            "      python3 scripts/probe_preserve.py flash --yes\n"
            "  first, or point --receipt at the file it left.")
    try:
        return Receipt.from_json(path.read_text())
    except (ValueError, TypeError, json.JSONDecodeError) as bad:
        raise SystemExit(f"\n{path} is not a receipt this version can read: {bad}")


def cmd_flash(link: Link, args) -> int:
    """Write ONE preserve flag, commit it to flash, then stop and say so."""
    receipt_path = Path(args.receipt)
    poke_id, label = FLAGS[args.flag]

    print("  0. WHAT IS THERE NOW — recorded before anything is sent\n")
    before = require(link.dump(), "for the pre-flash read")
    print(line(before))
    found = preserve_flags(before)
    current = found[args.flag]
    if current is None:
        raise SystemExit(
            f"\nthe device did not state {label} in that dump, so there is no "
            f"original value to put back.\nNOTHING WAS WRITTEN. Ask again when "
            f"a full configuration comes through.")

    target = opposite(current)
    print(f"\n     {label} is {current}; this run writes {target} — the "
          f"OPPOSITE, so that")
    print("     'it survived' can be told apart from 'nothing happened'.")
    print(f"     preset {before.preset_name!r}, "
          f"{before.identity or 'no identity stated'}")

    # THE RECEIPT IS WRITTEN BEFORE THE WIRE IS TOUCHED. If the poke lands and
    # this process then dies, the operator still has the original values; the
    # other order loses them at exactly the moment they are needed.
    receipt = Receipt(
        flag=args.flag, poke_id=poke_id, original=current, written=target,
        originals=found, preset_name=before.preset_name,
        firmware=before.identity or "", committed=False, acknowledged=False,
        when=time.strftime("%Y-%m-%dT%H:%M:%S"))
    receipt_path.write_text(receipt.to_json())
    print(f"\n     receipt written to {receipt_path}")

    print(f"\n  1. POKE — {label} := {target}, in RAM")
    link.poke(poke_id, target)
    after = require(link.dump(), "after the poke")
    landed = preserve_flags(after)[args.flag]
    print(f"     device reports {label}={landed}")
    if landed != target:
        print("\n     THE POKE DID NOT TAKE. Nothing is committed — there is no")
        print("     point making permanent a value the device did not accept.")
        receipt_path.unlink(missing_ok=True)
        return 4

    print("\n  2. COMMIT — ccTask 8, curGloToFlash. ONE message.")
    print("     The header has it writing globals, calibration, Map and current "
          "preset to flash.")
    print("     It takes whatever is in RAM, the calibration and tuning Map "
          "included.")
    link.require_quiet("the flash commit")
    link.drain()
    link.send(haken.flash_commit())
    replies = link.collect(6.0, 1.0)
    tasks = task_reports(replies)
    acknowledged = TASK_FINALIZING in tasks
    print(f"     {len(replies)} messages back; ccTask values {tasks or 'none'}")
    if acknowledged:
        print(f"     ccTask {TASK_FINALIZING} `finalizing` — the device says it "
              f"ACTED.")
    else:
        print(f"     no ccTask {TASK_FINALIZING}. THAT PROVES NOTHING: "
              f"`curGloToFlash` is")
        print("     marked rx: in the header and owes no acknowledgement, and "
              "`finalizing`")
        print("     is the Continuum's message bar. Silence is expected either "
              "way.")
        # AND SAY WHICH SILENCE IT WAS. The sentence above is the reason this
        # observation carries no weight; this is the reason it could not have,
        # even if the header had promised a reply.
        if link.other_name is None:
            print("     (...and the play port was not open, so it is a silence "
                  "on one wire.)")
        elif link.other_heard:
            print(f"     ...but the PLAY port carried {len(link.other_heard)} "
                  f"message(s) in that")
            print("     window, which is not something that wire does. Look at "
                  "them.")

    receipt_path.write_text(
        Receipt(**{**asdict(receipt), "committed": True,
                   "acknowledged": acknowledged}).to_json())

    print(f"\n{'=' * 74}")
    print("  NOW DO THIS, AND NOTHING ELSE IN BETWEEN:")
    print(f"{'-' * 74}")
    print("    1. POWER CYCLE THE OSMOSE. Switch it off at the instrument, "
          "wait five")
    print("       seconds, switch it on, and let it finish booting.")
    print("    2. DO NOT CHANGE THE PRESET and do not touch the preserve "
          "settings.")
    print(f"       The check reads {label} off {before.preset_name!r}; a "
          f"different preset")
    print("       makes it a different measurement, and the check will say so")
    print("       rather than answer.")
    print("    3. Then run:")
    print()
    print("         python3 scripts/probe_preserve.py flash-check")
    print()
    print(f"    It reads the receipt at {receipt_path} and compares.")
    print(f"{'-' * 74}")
    print(f"  THE INSTRUMENT IS NOT AS YOU FOUND IT. {label} was {current} and "
          f"is now")
    print(f"  {target}, in flash. Put it back with:")
    print()
    print("       python3 scripts/probe_preserve.py flash-restore --yes")
    print()
    print("  ...whatever the check says, and even if you abandon the "
          "experiment.")
    print(f"{'=' * 74}")
    return 0


def cmd_flash_check(link: Link, args) -> int:
    """After the power cycle: did the committed value come back?"""
    receipt = read_receipt(Path(args.receipt))
    print(f"  receipt: {receipt.flag} {receipt.original} -> {receipt.written}, "
          f"committed={receipt.committed}")
    print(f"           under {receipt.preset_name!r}, {receipt.when}, "
          f"{receipt.firmware or 'firmware not stated'}\n")

    if not receipt.committed:
        print("  THE RECEIPT SAYS NO COMMIT WENT OUT. Whatever this reads is")
        print("  about a plain RAM poke — a different question, a useful one, "
              "and")
        print("  the control run for the flash result. Reading on.\n")

    now = require(link.dump(), "for the post-power-cycle read")
    print(line(now))
    observed = preserve_flags(now)[receipt.flag]

    verdict = flash_verdict(receipt, observed, now.preset_name)
    print(f"\n{'=' * 74}\nVERDICT\n{'-' * 74}")
    for text in describe(verdict, receipt):
        print(text)

    print(f"\n{'-' * 74}")
    print("  WHAT NOTHING HERE CAN ESTABLISH, whatever it said: that the")
    print("  instrument was actually power cycled. This probe cannot switch it")
    print("  off and has no way to see that it was — a device that was never")
    print("  switched off reports the RAM value and looks exactly like a")
    print("  successful commit. THAT IS THE ONE THING THE OPERATOR HAS TO GET")
    print("  RIGHT, and it is the other reason a SURVIVED needs the")
    print("  --no-commit control run before it means anything.")
    print(f"{'=' * 74}")
    return 0 if verdict.conclusive else 3


def cmd_flash_restore(link: Link, args) -> int:
    """Put the original value back — and, unless told not to, commit that too."""
    receipt = read_receipt(Path(args.receipt))
    poke_id, label = FLAGS[receipt.flag]
    if receipt.original is None:
        raise SystemExit("the receipt records no original value to restore.")

    print(f"  restoring {label} := {receipt.original} "
          f"(the receipt says it was written to {receipt.written})\n")
    before = require(link.dump(), "before restoring")
    print(line(before))
    if before.preset_name.strip().lower() != receipt.preset_name.strip().lower():
        print(f"\n  NOTE: {before.preset_name!r} is loaded, not "
              f"{receipt.preset_name!r}.")
        print("  The restore is sent anyway — leaving the instrument on the "
              "test value")
        print("  is worse than restoring it under a preset we cannot vouch "
              "for.")

    link.poke(poke_id, receipt.original)
    after = require(link.dump(), "after restoring")
    landed = preserve_flags(after)[receipt.flag]
    print(f"\n  device reports {label}={landed}")

    if args.no_commit:
        print(f"\n{'=' * 74}")
        print("  NO COMMIT SENT — this is the CONTROL RUN.")
        print(f"{'-' * 74}")
        print(f"  RAM now holds {receipt.original}; flash still holds "
              f"{receipt.written}.")
        print("  Power cycle the Osmose and run flash-check again:")
        print()
        print("       python3 scripts/probe_preserve.py flash-check")
        print()
        print(f"    comes up {receipt.written} -> the RAM write is transient "
              f"and FLASH held it;")
        print("                  the commit is what made the difference.")
        print(f"    comes up {receipt.original} -> a plain poke is persistent "
              f"by itself and")
        print("                  ccTask 8 was not the mechanism.")
        print()
        print("  THE INSTRUMENT IS STILL NOT AS YOU FOUND IT. Finish with")
        print("  `flash-restore --yes` (no --no-commit) when you are done.")
        print(f"{'=' * 74}")
        return 0

    print("\n  committing the restore — ccTask 8, one message")
    link.require_quiet("the restoring flash commit")
    link.drain()
    link.send(haken.flash_commit())
    tasks = task_reports(link.collect(6.0, 1.0))
    print(f"  ccTask values back: {tasks or 'none'}")

    print(f"\n{'=' * 74}")
    if landed == receipt.original:
        print(f"  {label} is back at {receipt.original} and committed. The")
        print("  instrument should be as it was found — confirm with `read`,")
        print("  and again after the next power cycle if you want to be sure.")
        Path(args.receipt).unlink(missing_ok=True)
        print(f"  receipt {args.receipt} removed.")
    else:
        print(f"  {label} reads {landed}, NOT the {receipt.original} the "
              f"receipt records.")
        print("  The receipt is KEPT so this can be tried again.")
    print(f"{'=' * 74}")
    return 0 if landed == receipt.original else 4


# ══ Entry ═════════════════════════════════════════════════════════════════════

FLASH_COMMANDS = ("flash", "flash-check", "flash-restore")


def refuse_without_consent(action: str, out=sys.stderr) -> int:
    """Say what is about to happen to flash, and stop. Exit 2."""
    say = lambda text="": print(text, file=out)  # noqa: E731
    say("THIS WRITES THE OSMOSE'S FLASH MEMORY.")
    say()
    say("  `ccTask 8` is curGloToFlash — the vendor header calls it 'write "
        "global/calib/")
    say("  Map/current to flash'. It takes whatever is in RAM at that moment, "
        "which is")
    say("  more than the flag under test: the CALIBRATION and the tuning Map "
        "go with it.")
    say()
    say("  A RAM write is undone by a power cycle. A flash write is undone only "
        "by")
    say("  another flash write, so if this run is abandoned the instrument "
        "keeps the")
    say("  value. The probe records all three preserve flags to a receipt "
        "first and")
    say("  `flash-restore` puts them back — but that is a promise about code, "
        "not a")
    say("  property of flash.")
    say()
    say(f"Re-run with --yes if that is what you want:  probe_preserve.py "
        f"{action} --yes")
    return 2


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["read", "test", *FLASH_COMMANDS])
    parser.add_argument("--yes", action="store_true",
                        help="required by flash and flash-restore: they write "
                             "the instrument's FLASH memory")
    parser.add_argument("--flag", choices=sorted(FLAGS), default="pres-ped",
                        help="which preserve flag flash writes (default: "
                             "pres-ped, the one the Assign page ships)")
    parser.add_argument("--no-commit", action="store_true",
                        help="flash-restore: write RAM and send NO ccTask 8. "
                             "The control run — see flash-check.")
    parser.add_argument("--receipt", default=str(RECEIPT_DEFAULT),
                        help=f"where flash leaves its record (default: "
                             f"{RECEIPT_DEFAULT})")
    args = parser.parse_args()

    # THE CONSENT IS CHECKED BEFORE ANY PORT IS OPENED OR ANY LOCK IS TAKEN.
    # A refusal should cost the instrument nothing at all, and taking SCAN_LOCK
    # suppresses the panel's idle poll for a run that was never going to happen.
    if args.action in ("flash", "flash-restore") and not args.yes:
        return refuse_without_consent(args.action)

    flashing = args.action in FLASH_COMMANDS
    if flashing and SCAN_LOCK.exists():
        print(f"{SCAN_LOCK} exists — something else is driving the Osmose.",
              file=sys.stderr)
        print("  Two clients interleaving requests corrupts both captures, and "
              "a commit", file=sys.stderr)
        print("  takes whatever the OTHER one left in RAM. Remove it if stale.",
              file=sys.stderr)
        return 2

    link = Link()          # ...which announces both wires as it opens them
    if flashing:
        SCAN_LOCK.write_text(f"{os.getpid()}\n")
        print(f"  lock: {SCAN_LOCK} held — the panel's idle poll will hold "
              f"off\n")
    try:
        if args.action == "read":
            return cmd_read(link)
        if args.action == "test":
            return cmd_test(link)
        if args.action == "flash":
            return cmd_flash(link, args)
        if args.action == "flash-check":
            return cmd_flash_check(link, args)
        return cmd_flash_restore(link, args)
    except Refused as refusal:
        print(f"\nREFUSED: {refusal}", file=sys.stderr)
        return 5
    except KeyboardInterrupt:
        print("\ninterrupted — the device may be left mid-experiment; "
              "re-run `read` to see where it stands")
        if flashing:
            print(f"if `flash` had already committed, {args.receipt} says what "
                  f"to put back:")
            print("  python3 scripts/probe_preserve.py flash-restore "
                  "--yes")
        return 130
    finally:
        if flashing:
            print(f"\n  {link.sent} messages sent in total.")
            SCAN_LOCK.unlink(missing_ok=True)
        link.close()


if __name__ == "__main__":
    raise SystemExit(main())
