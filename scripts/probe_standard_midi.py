#!/usr/bin/env python3
"""THE OSMOSE CAN BE PLAYED OVER MIDI — on the HAKEN port, and it answers.

    python3 scripts/probe_standard_midi.py listen        # sends NOTHING
    python3 scripts/probe_standard_midi.py notes         # plays 4 notes
    python3 scripts/probe_standard_midi.py sustain       # CC 64, then 0
    python3 scripts/probe_standard_midi.py expression    # bend + pressure
    python3 scripts/probe_standard_midi.py bendrange --yes  # RPN 0 — NOT ANSWERED
    python3 scripts/probe_standard_midi.py bendpoke --yes   # id40 — THIS is the handle
    python3 scripts/probe_standard_midi.py bank --yes    # CHANGES THE PRESET
    python3 scripts/probe_standard_midi.py mpe --yes     # RPN 6 — NOT ANSWERED
    python3 scripts/probe_standard_midi.py cc74 --yes    # dumps either side
    python3 scripts/probe_standard_midi.py bendhear --yes   # NEEDS EARS

Every one of those ran on 2026-08-02 and the outcomes are in
`docs/OSMOSE_MIDI_PROTOCOL.md`. This block used to name the two RPN actions
without their results, so the file that produced the findings was the one file
that did not state them.

MEASURED 2026-08-02, firmware 10.52, `--to haken`. Four plain channel-1
note-ons at velocity 127 SOUNDED — confirmed by the owner listening — and the
instrument echoed each one back as a complete MPE gesture on a member channel
it chose:

    -> 90 3C 7F                       what we sent: channel 1, note 60
    <- D6 7F      ch7  chan pressure 127     the expression comes FIRST
    <- E6 00 40   ch7  bend centre
    <- B6 4A 40   ch7  cc 74 slide centre
    <- 96 3C 7F   ch7  note ON 60 127        ...then the note
    <- D6 00      ch7  chan pressure 0
    <- 86 3C 00   ch7  note off 60

Four notes went to four different channels — 7, 6, 14, 15 in one run and 10, 4
in another — so allocation is dynamic and this is the sound engine, not a wire
loopback.

─── THE HYPOTHESIS WAS THE PLAY PORT, AND IT WAS WRONG THE USEFUL WAY ───────

It was well founded: `classic MIDI` on the play port transmits plain MIDI 1.0 —
notes, channel pressure, a little bend, channel 1, and not one control change —
and a port that TRANSMITS plain MIDI is the obvious place to look for one that
RECEIVES it. **It does not.** Four notes at velocity 100 and again at 127, in
classic keyboard mode, with the owner listening: silence, and nothing back on
either port. The same four on the Haken port sounded immediately.

In hindsight the shape is obvious and worth keeping: **the play port is the
KEYBED'S OUTPUT and the Haken port is where the ENGINE LISTENS.** They are not
two views of one instrument, they are two different things — which is the same
lesson the velocity finding taught from the other direction.

**AND THE SETTING'S OWN NAME SAID SO.** This unit is on `usb haken mode` =
**`2/3 note & matrix`**, read off the instrument by the owner. *Note* and
*matrix* — the Haken port carries both, and the menu entry has been naming the
capability the whole time. Nobody read it as a claim about direction, and it
is one. Two consequences: this result is CONDITIONAL on that setting, so a unit
on a different value may not answer at all; and the other menu entries deserve
reading as specifications rather than as labels before the next probe is
written.

─── AND IT IS SELF-EVIDENCING, WHICH THIS FILE FIRST SAID IT COULD NOT BE ───

The original version of this docstring said, in capitals, that most of this
could not be measured from Python: *"if a note lands the instrument makes a
sound, and nothing comes back on either port to say so — the Osmose reports its
keybed, not its voices."* That was reasoning from what the instrument does when
somebody plays it, and **it is false for a note we inject**: the echo above is
the device confirming, in 6 messages, on the same port. The owner's ears were
still what confirmed the first run, and they are what caught that the PLAY port
was silent — but a second run needs nobody.

The general form is worth more than the correction: *"the device does not
report X"* was inferred from captures in which nothing had ever ASKED it to.

─── WHAT THE ECHO SAYS THAT NOTHING ELSE DOES ───────────────────────────────

**The engine's member zone is WIDER than the keybed's.** Injected notes came
back on channels 6, 7, 14 and 15; the keybed has never been recorded above 13
in either mode. `docs/OSMOSE_MIDI_PROTOCOL.md` says members are 2-15 and the
recall captures release 1-12, and this is the first evidence for the top of
that range — the table is describing what the ENGINE can allocate, not what the
keys use.

**AND CHANNEL-1 EXPRESSION FOLLOWS THE VOICE.** Bend and channel pressure sent
on channel 1 while a note sounds are echoed on the MEMBER channel the engine
chose, so this instrument can be played expressively down one channel by
something that cannot know in advance where the voice will land — a sequencer,
a foot controller, this application's panel. `expression`.

**BUT THE BEND ARRIVES SCALED DOWN BY EIGHT, AND NOBODY KNOWS WHY:**

    sent   E0 00 60   ch1 bend = 12288   +4096 from centre, HALF deflection
    echo   E2 00 44   ch3 bend =  8704   + 512 from centre, one SIXTEENTH

**SETTLED 2026-08-02, AND THIS PARAGRAPH IS KEPT BECAUSE THE GUESS IT REFUSED
TO MAKE WAS RIGHT AND STILL SHOULD NOT HAVE BEEN MADE.** It used to end here
with the factor called unexplained, the obvious candidate named — a mismatch
between the range the engine READS channel 1 at and the range it REPORTS a
member channel at, this project assuming 48 on the way in — and a refusal to
quote it as a bend range, on the grounds that 8 is not a ratio the usual
numbers make obviously.

It is exactly that mismatch, and the missing half was that the read range is
**the PRESET's**, stream-20 id 40 `BendRange`, which every recall changes and
nothing on the wire mentions. `R_in = max(0.5, (id40 - 95) / 2)`; the preset
held 107 = ±6 against a reported ±48, and 48 / 6 = 8. `bendpoke` measured nine
values with three of them PREDICTED from the other four and landing to the unit.

`bendrange` was named here as the experiment that would settle it and it is not
the one that did — **RPN 0 is not the handle**, this firmware does not answer
it (see `cmd_bendrange`). What settled it was the Haken poke. That is worth
leaving on the record: the hypothesis in this paragraph was correct about the
mechanism and wrong about the message, and running the experiment is what
separated the two.

`bendrange` still WRITES, which is why it is separated: there is no standard
way to read pitch bend sensitivity back, and this instrument has a documented
habit of letting a preset load overwrite settings that looked stable for
eighteen seconds. It asks before sending.

WHAT IS ALREADY SETTLED, so nobody re-runs it:

  * MIDI 1.0's universal Identity Request was sent to BOTH ports and all 128
    device ids. No reply anywhere. `probe_identity.py`, archived 2026-08-06 —
    `probe_sysex_identity.py` is its smaller live successor.
  * The Osmose sends NO real-time messages on either port — no clock, no
    start/stop, no active sensing, no MTC — measured with rtmidi ignoring
    nothing, 90 s across three runs with the panel down. So it cannot be
    followed as a clock master, and the play port volunteers nothing at all
    when nobody is playing. The only unprompted traffic in the instrument is
    `ch16 cc111` on the HAKEN port every 10.05 s.

Created 2026-08-02, from the observation that the play port speaks plain MIDI.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.store.presets import EXPORT_PATH  # noqa: E402
from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import Dump, decode  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN, OSMOSE_KEYS  # noqa: E402

#: The same lock the scanner and the app take. A scan is 640 recalls back to
#: back and nothing here may land inside one.
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

#: The DSP ping, never sent by anything in this repository that talks to rtmidi
#: directly. `router.py` enforces it for the app; a script bypasses the router,
#: so it is enforced at the call site.
DSP_PING = 117

#: How quiet the wire must be before anything is sent. The one rule this
#: instrument does not forgive is transmitting during a preset change.
QUIET_NEEDED = 0.6
QUIET_PATIENCE = 20.0

#: A full configuration is ~605 messages over ~1.4 s; a preset LOAD is that
#: plus an announcement plus the load itself. Both generous, so that a slow
#: answer is never recorded as no answer.
DUMP_TIMEOUT, DUMP_QUIET = 12.0, 1.0
LOAD_TIMEOUT, LOAD_QUIET = 25.0, 1.5

#: What differs between ANY two dumps and therefore says nothing about a
#: request. Taken verbatim from `probe_partial_dump.py`, where the floor was
#: MEASURED rather than inherited — `ccLoopDetect` is documented on channel 1
#: and a dump carries the same number on channel 16, moving on its own.
VOLATILE_CH1 = frozenset({int(haken.CC.LOOP_DETECT)})
VOLATILE_CH16 = frozenset({int(haken.CC.LOOP_DETECT), 111, 114,
                           int(haken.CC.TASK)})

#: MIDI 1.0's registered parameters, by (MSB, LSB) of CC 101 / CC 100.
RPN_BEND_RANGE = (0, 0)     # pitch bend sensitivity, MSB = semitones
RPN_MPE_CONFIG = (0, 6)     # the MPE Configuration Message; data = member count

#: The tracked export, read ONLY, and never the live database. It is the one
#: thing in this repository that maps a preset NAME to a SLOT — a dump does
#: not say where it came from, which is why `bank` needs it to find its way
#: home. `CLAUDE.md`: never point anything at the real file from a script.
EXPORT = EXPORT_PATH


def _describe(raw: list[int]) -> str:
    """Name a message, one-based channel, so a reply can be read at a glance.

    Kept deliberately dumb — it says what the STATUS BYTE is and never what it
    MEANS, because on this instrument that depends on the channel: `0xAF` is
    the configuration bulk carrier and `0xA1` is per-note aftertouch, same
    nibble, opposite subject.
    """
    if not raw:
        return ""
    status, channel = raw[0] & 0xF0, (raw[0] & 0x0F) + 1
    if raw[0] >= 0xF0:
        return {0xF8: "clock", 0xFA: "START", 0xFC: "STOP",
                0xFE: "active sense", 0xF0: "sysex"}.get(raw[0], "system")
    name = {0x80: "note off", 0x90: "note ON", 0xA0: "poly pressure",
            0xB0: "cc", 0xC0: "PROGRAM CHANGE", 0xD0: "chan pressure",
            0xE0: "bend"}.get(status, "?")
    body = " ".join(str(b) for b in raw[1:])
    return f"ch{channel:<2} {name} {body}"


#: The universal sysex REQUESTS this script is willing to transmit, keyed by
#: `(sub_id_1, sub_id_2)` under Universal Non-Real Time (0x7E). Every one of
#: them asks a question; none of them states anything.
#:
#: An ALLOW LIST AND NOT A DENY LIST, which is the whole of the safety
#: argument. The dangerous forms are not dangerous in a way that is visible
#: in their bytes — `F0 7E 7F 08 01 …` is a *bulk tuning dump*, one byte
#: different from the request for one, and it OVERWRITES a tuning table. The
#: header records that `curGloToFlash` takes "the calibration and the tuning
#: Map" whatever they hold, so a tuning this project wrote by accident could
#: be made permanent by an unrelated commit later. Enumerating what may be
#: sent is the only form of this guard that fails safe when somebody adds a
#: message next year.
READ_ONLY_UNIVERSAL = {
    (0x06, 0x01): "Identity Request",
    (0x08, 0x00): "Bulk Tuning Dump Request",
    (0x08, 0x03): "Tuning Dump Request",
    (0x03, None): "Sample Dump Request",
}


def refuse_unless_read_only(message: list[int]) -> None:
    """Refuse any sysex that is not one of the four questions above.

    **THE MANUFACTURER FORMS ARE REFUSED WITH THE WRITES, and that is not
    caution for its own sake.** `HakenMidi.h`:110 annotates `SysEx = 0xf0` as
    the old preset-file sysex, superseded by sData — so this instrument's family
    has a legacy sysex whose payload is A PRESET. Nobody here knows its layout,
    a malformed one is indistinguishable from a well-formed one at the wire,
    and the failure mode is writing a preset rather than being ignored.

    Universal Real Time (0x7F) is refused entire. Everything under it that this
    device might plausibly parse is a WRITE — Device Control's master volume
    and master tuning, MMC's transport commands, and the real-time half of the
    tuning standard — and the one read-shaped thing in it, MMC's status
    inquiry, is not worth opening the door for.
    """
    if len(message) < 4 or message[-1] != 0xF7:
        raise SystemExit(
            "REFUSED: a sysex that is not F0 … F7. Nothing malformed goes on "
            "this wire —\n  the instrument's own legacy sysex carries a "
            "PRESET, and a truncated message\n  is not a safely ignored one.")
    if message[1] != 0x7E:
        kind = ("Universal Real Time (0x7F) — every form of it this device "
                "might parse is a WRITE" if message[1] == 0x7F else
                f"a MANUFACTURER sysex (id {message[1]:#04x}) — the Haken "
                "family's own legacy\n  sysex carries a PRESET")
        raise SystemExit(f"REFUSED: {kind}.\n  See `refuse_unless_read_only`; "
                         "the allow list is four questions long.")
    sub1 = message[3]
    sub2 = message[4] if len(message) > 5 else None
    if (sub1, sub2) not in READ_ONLY_UNIVERSAL and (sub1, None) not in READ_ONLY_UNIVERSAL:
        raise SystemExit(
            f"REFUSED: universal non-real-time {sub1:#04x}"
            f"{'' if sub2 is None else f' {sub2:#04x}'} is not in the allow "
            "list.\n  Sub-id 0x08 is the tuning standard and only 00 and 03 "
            "ASK — 01, 02 and 04..07\n  OVERWRITE a tuning table. 0x09 is GM "
            "System On/Off, a global mode change.")


class Both:
    """Both of the Osmose's ports, open for listening, one open for sending.

    EVERY PROBE IN THIS DIRECTORY BEFORE THIS ONE LISTENED TO ONE PORT. That
    was defensible while the Haken port was the only one anything was sent to,
    and it stopped being defensible the moment a question was asked ABOUT the
    other port: a reply arriving on the wire nobody opened is indistinguishable
    from no reply at all.
    """

    def __init__(self, send_to: str) -> None:
        import rtmidi

        self.listen: list[tuple[str, object]] = []
        probe = rtmidi.MidiIn()
        names_in = probe.get_ports()
        probe.delete()

        for spec, label in ((OSMOSE_HAKEN, "haken"), (OSMOSE_KEYS, "play")):
            found = spec.match(names_in)
            if found is None:
                raise SystemExit(
                    f"no Osmose {label} input port.\n  in: {names_in}\n\n"
                    "  Both are needed. A reply on a port nobody opened reads "
                    "as silence,\n  and silence is what this probe is trying "
                    "to distinguish something from.")
            port = rtmidi.MidiIn()
            port.open_port(names_in.index(found), name="stdmidi")
            # NOTHING IGNORED. Every other capture in this project sets
            # timing=True and active_sense=True, so no committed file can
            # contain a clock or an active sense — by construction, not by
            # measurement. That blind spot is the reason this probe exists.
            port.ignore_types(sysex=False, timing=False, active_sense=False)
            self.listen.append((label, port))

        out = rtmidi.MidiOut()
        names_out = out.get_ports()
        spec = OSMOSE_KEYS if send_to == "play" else OSMOSE_HAKEN
        target = spec.match(names_out)
        if target is None:
            raise SystemExit(f"no Osmose {send_to} output port.\n"
                             f"  out: {names_out}")
        out.open_port(names_out.index(target), name="stdmidi")
        self.out, self.out_name = out, target
        self.heard: list[tuple[float, str, list[int]]] = []
        self.started = time.monotonic()
        self.limit = 12
        self.sent = 0

    # ── Listening ────────────────────────────────────────────────────────

    def poll(self) -> None:
        for label, port in self.listen:
            while True:
                item = port.get_message()
                if item is None:
                    break
                self.heard.append((time.monotonic() - self.started, label,
                                   list(item[0])))

    def wait(self, seconds: float) -> None:
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            self.poll()
            time.sleep(0.0005)

    def drain(self) -> None:
        self.poll()
        self.heard.clear()

    def wait_until_quiet(self) -> bool:
        """Never transmit while a preset change is underway.

        Returns False if the wire never settles, and the caller then sends
        NOTHING rather than pressing on.
        """
        started = last = time.monotonic()
        while time.monotonic() - started < QUIET_PATIENCE:
            before = len(self.heard)
            self.poll()
            if len(self.heard) != before:
                last = time.monotonic()
            elif time.monotonic() - last >= QUIET_NEEDED:
                self.heard.clear()
                return True
            time.sleep(0.005)
        return False

    def require_quiet(self, what: str) -> None:
        """The one rule, as an assertion. A caller that returns must not send.

        A WASTED RUN IS THE CORRECT OUTCOME. "Never transmit while a preset
        change is underway" is not advice about politeness — the Osmose goes
        insane and requires a reboot — and a busy wire is exactly what a preset
        change looks like from here.
        """
        if not self.wait_until_quiet():
            raise SystemExit(
                f"\n  the wire never went quiet before {what} — NOTHING WAS "
                "SENT.\n  Something is dumping, a preset change is underway, or "
                "somebody is playing.\n  That is the gate doing its job.")

    # ── Sending ──────────────────────────────────────────────────────────

    def send(self, message: list[int], why: str) -> None:
        if message[0] == 0xF0:
            refuse_unless_read_only(message)
        if (message[0] & 0xF0) == 0xB0 and len(message) > 1 and message[1] == DSP_PING:
            raise SystemExit(
                "REFUSED: CC 117 is the DSP ping. The Osmose silently disables "
                "`haken local\n  control` when it arrives. router.py blocks it "
                "for the app; a script\n  bypasses the router, so it is "
                "refused here.")
        print(f"    -> {' '.join(f'{b:02X}' for b in message)}   {why}")
        self.out.send_message(message)
        self.sent += 1

    def send_msg(self, message: mido.Message, why: str) -> None:
        """The same, for anything `osmose.wire.haken` built.

        THE GUARD IS IN `send` AND NOT HERE, deliberately: every byte this
        script puts on the wire goes through one refusal, so a helper that
        quietly resolves to CC 117 — `haken.set_macro(46)` and `set_macro(88)`
        both do — cannot get past it by arriving in a different shape.
        """
        self.send(list(message.bytes()), why)

    # ── Collecting ───────────────────────────────────────────────────────

    def gather(self, timeout: float, quiet: float) -> list:
        """Everything that arrives until `quiet` seconds of nothing, or timeout.

        Returns only what arrived during THIS call, so a caller can ask a
        question and read the answer without subtracting a prefix.
        """
        mark = len(self.heard)
        started = last = time.monotonic()
        while time.monotonic() - started < timeout:
            before = len(self.heard)
            self.poll()
            if len(self.heard) != before:
                last = time.monotonic()
            elif len(self.heard) > mark and time.monotonic() - last > quiet:
                break
            time.sleep(0.002)
        return self.heard[mark:]

    def haken_messages(self, items: list) -> list:
        """The HAKEN port's share of a gather, as mido messages.

        THE PORT FILTER IS NOT COSMETIC. Both ports are open — a reply on a
        port nobody opened reads as silence — and the play port carries the
        keybed, so feeding a decoder the union would put somebody's hand into
        a configuration.
        """
        out = []
        for _at, label, raw in items:
            if label != "haken":
                continue
            try:
                out.append(mido.Message.from_bytes(raw))
            except (ValueError, IndexError):
                pass
        return out

    # ── The expensive question ───────────────────────────────────────────

    def full_dump(self, why: str) -> tuple:
        """Ask for a whole configuration and decode it. ~605 messages, ~1.4 s.

        Refuses to send if the wire is not quiet, on the one rule this
        instrument does not forgive.
        """
        if not self.wait_until_quiet():
            raise SystemExit(
                f"\n  the wire never went quiet before {why} — NOTHING SENT.\n"
                "  Something is dumping, or a preset change is underway.")
        self.drain()
        self.send_msg(haken.request_config_dump(), why)
        items = self.gather(DUMP_TIMEOUT, DUMP_QUIET)
        return decode(self.haken_messages(items)), items

    # ── Reporting ────────────────────────────────────────────────────────

    def report(self, expecting: str) -> None:
        """Say what arrived, per port, without deciding what it means."""
        print(f"\n  what came back ({expecting}):")
        if not self.heard:
            print("    NOTHING, on either port.")
            return
        by_port: dict[str, list] = {}
        for at, label, raw in self.heard:
            by_port.setdefault(label, []).append((at, raw))
        for label, items in sorted(by_port.items()):
            print(f"    {label}: {len(items)} message(s)")
            for at, raw in items[:self.limit]:
                print(f"      +{at:6.3f}s  {' '.join(f'{b:02X}' for b in raw)}"
                      f"   {_describe(raw)}")
            if len(items) > self.limit:
                print(f"      ... and {len(items) - self.limit} more")


def _lock_is_ours() -> bool:
    """Whether SCAN_LOCK holds THIS process's pid.

    `main` takes the lock for the probes that dump, and `preflight` refuses
    when one exists — so without this the two would deadlock a run against
    itself, which reads as "a scan is running" on an idle instrument.
    """
    try:
        return SCAN_LOCK.read_text().strip() == str(os.getpid())
    except OSError:
        return False


def preflight(link: Both) -> None:
    if SCAN_LOCK.exists() and not _lock_is_ours():
        raise SystemExit(f"a scan is running — it owns the instrument. "
                         f"Remove {SCAN_LOCK} if that is stale.")
    print(f"  sending to : {link.out_name}")
    print(f"  listening  : {', '.join(label for label, _ in link.listen)}")
    print("  waiting for the wire to go quiet...")
    if not link.wait_until_quiet():
        raise SystemExit(
            "  the wire never went quiet — NOTHING WAS SENT.\n"
            "  Something is dumping, or a preset change is underway.")
    print("  quiet.\n")


# ══ The probes ════════════════════════════════════════════════════════════════

def cmd_listen(link: Both, args) -> int:
    """Both ports, nothing ignored, nothing sent.

    The free one, and it settled two questions on its first run: the Osmose
    sends no MIDI real-time message of any kind, and the play port volunteers
    nothing whatsoever when nobody is playing.

    ─── AND IT WAS ALWAYS LISTENING FOR A SYSEX WITHOUT EVER SAYING SO ──────

    `Both.__init__` has passed `ignore_types(sysex=False, …)` since this file
    was written, so the 90-second run of 2026-08-02 WAS listening for one and
    the table below would have printed a `0xf0` row had one arrived. What it
    did not do was CONCLUDE anything about it: the verdict tested `>= 0xF8`
    and the finding recorded in `CLAUDE.md` names clock, start/stop, active
    sensing and MTC and is silent about sysex. So the method covered it and
    the result was never written down, which is a different and weaker
    position than "the Osmose sends no sysex" — near enough to a negative that
    it is worth closing, and not the same thing.

    The verdict below is per CLASS now, and it says the honest form of each:
    *none arrived unprompted in N seconds*, never *the device sends none*.

    THE BACKGROUND EXPECTATION, so a negative is not a surprise: the whole
    Haken protocol is CC-based, and even the log dump this instrument's own
    firmware can produce travels as ordinary control changes
    (`newLogDump = 0x7d` under `ccDataH`). A sysex-free instrument is a
    plausible outcome and a result worth having once it is measured.
    """
    print(f"── listening on both ports for {args.seconds:.0f}s. SENDS NOTHING.\n")
    print(f"  ports: {', '.join(label for label, _ in link.listen)}")
    print("  nothing is ignored: sysex, timing and active sensing all reach")
    print("  this summary. THE APP'S OWN PORTS DO THE SAME as of 2026-08-03,")
    print("  so the MIDI ring records them too and a longer window than this")
    print("  one is available without anybody running a probe.\n")
    link.drain()
    link.wait(args.seconds)

    # THE CHANNEL IS PART OF THE KEY, and leaving it out made this readout say
    # something false. It masked with `& 0xF0`, so the ~10 s heartbeat — which
    # is `BF 6F 01`, channel SIXTEEN — printed as `0xb0 cc 111` and reads as
    # channel 1. On this instrument the channel is frequently the whole
    # meaning: `0xAF` is the configuration bulk carrier and `0xA1` is a finger,
    # same nibble, opposite subject.
    kinds: dict[tuple[str, int, int, int], int] = {}
    for _at, label, raw in link.heard:
        system = raw[0] >= 0xF0
        status = raw[0] if system else raw[0] & 0xF0
        channel = -1 if system else (raw[0] & 0x0F) + 1
        key = (label, status, channel,
               raw[1] if status == 0xB0 and len(raw) > 1 else -1)
        kinds[key] = kinds.get(key, 0) + 1

    print(f"\n  {len(link.heard)} message(s) in {args.seconds:.0f}s\n")
    for (label, status, channel, cc), count in sorted(kinds.items()):
        what = f"cc {cc}" if cc >= 0 else ""
        where = "" if channel < 0 else f"ch{channel}"
        print(f"    {label:6} {status:#04x} {where:5} {what:8} x{count}")

    # ── THE VERDICT IS PER CLASS, because "no realtime" and "no sysex" are
    #    two findings and one of them had never been stated ────────────────
    #
    # A negative here is bounded by the window and says so. Silence for N
    # seconds is "none arrived unprompted in N seconds" and never "the device
    # sends none" — the instrument may answer one, or emit one only while
    # dying, and this probe sends nothing and nothing crashed.
    classes = {
        "sysex": [k for k in kinds if k[1] == 0xF0],
        "system common": [k for k in kinds if 0xF1 <= k[1] <= 0xF7],
        "real-time": [k for k in kinds if k[1] >= 0xF8],
    }
    print()
    for name, found in classes.items():
        ports = sorted({k[0] for k in found})
        count = sum(kinds[k] for k in found)
        if found:
            print(f"  {name.upper()} PRESENT — {count} message(s) on "
                  f"{', '.join(ports)}. Record what this found; every")
            print("  committed capture in this project predates the port that")
            print("  could hold one.")
        else:
            print(f"  no {name} in {args.seconds:.0f}s, on either port.")

    print()
    if classes["real-time"]:
        print("  The Osmose CAN be followed as a clock master — which is a")
        print("  different question from the arp's `ext clock source`.")
    else:
        print("  So the Osmose cannot be FOLLOWED as a clock master, within")
        print("  this window — the half nothing had measured before")
        print("  2026-08-02, re-measured here.")
    if not classes["sysex"]:
        print()
        print("  AND NO SYSEX, which is the finding this probe could always")
        print("  have made and never stated: it has opened its ports with")
        print("  sysex=False from the day it was written, so the 90-second")
        print("  run of 2026-08-02 was listening and only the VERDICT was")
        print("  about realtime. Consistent with the protocol — even the")
        print("  firmware's own log dump travels as ordinary CCs")
        print("  (`newLogDump = 0x7d` under `ccDataH`) — and still bounded by")
        print("  this window. The app's MIDI ring is the unbounded version.")
    return 0


def cmd_notes(link: Both, args) -> int:
    """Four notes on channel 1. THE VERDICT IS THE OWNER'S EARS."""
    print(f"── four notes into the {args.to} port " + "─" * 38)
    if args.to == "haken":
        print("\n  THE HAKEN PORT ANSWERS. A note injected here comes back as a")
        print("  full MPE gesture on a member channel the engine chooses, so")
        print("  this run can judge itself — see the verdict below. Ears are")
        print("  still worth having for the first run of anything.\n")
    else:
        print("\n  THE PLAY PORT DOES NOT ANSWER, and as of 2026-08-02 it does")
        print("  not sound either: four notes at velocity 100 and again at 127,")
        print("  in classic keyboard mode, with somebody listening — silence.")
        print("  Kept so the negative can be re-run against another mode or")
        print("  another firmware. IT CANNOT DECIDE ITS OWN RESULT: somebody")
        print("  has to be listening, because nothing comes back either way.\n")
    preflight(link)

    # VELOCITY 127 BY DEFAULT, and it is not a detail. A negative result here
    # is "the instrument ignored it", and a patch that simply did not sound at
    # velocity 100 would produce exactly that reading — an inaudible note and a
    # wrong conclusion about the whole port. The loudest legal value removes one
    # way for silence to mean something other than what it looks like. It is
    # also what the Haken port sends for every note it has ever been recorded
    # sending, so it is the value this instrument is most used to.
    for note in (60, 64, 67, 72):
        link.send([0x90, note, args.velocity], f"note on {note}")
        link.wait(0.45)
        link.send([0x80, note, 0], f"note off {note}")
        link.wait(0.15)

    # ALL NOTES OFF as a matter of course, not because anything is stuck. A
    # probe that leaves a voice sounding is one somebody has to go and rescue.
    link.send([0xB0, 123, 0], "all notes off — housekeeping, not a test")
    link.wait(0.5)
    link.report("on the haken port, the echo IS the answer")

    # ── The verdict, from the echo alone ─────────────────────────────────
    # ONLY THE NOTES WE SENT COUNT. The heartbeat, the two `cc 82`
    # `ccLoopDetect` reports and anything else idling on the wire all arrive
    # inside this window, and a verdict of "something came back" would be
    # satisfied by a heartbeat on a port that ignored every note. So it looks
    # for OUR pitches, echoed as note-ons, on a channel that is not the one we
    # sent on.
    sent = {60, 64, 67, 72}
    echoed: dict[int, set[int]] = {}
    for _at, label, raw in link.heard:
        if label == "haken" and (raw[0] & 0xF0) == 0x90 and len(raw) > 2 \
                and raw[2] and raw[1] in sent:
            echoed.setdefault(raw[1], set()).add((raw[0] & 0x0F) + 1)

    print("\n  ── the verdict ──")
    if not echoed:
        print("  NOTHING WAS ECHOED. On the play port that is expected and says")
        print("  nothing either way — only ears can answer there. On the HAKEN")
        print("  port it is a REGRESSION: it echoed all four on 2026-08-02.")
    else:
        channels = sorted({c for cs in echoed.values() for c in cs})
        print(f"  {len(echoed)} of the 4 notes came back, on member channel(s) "
              f"{channels}.")
        print("  The engine took a plain channel-1 note and allocated it. That")
        print("  is the sound engine answering, not a wire loopback — the")
        print("  channel differs from the one sent on and varies per note.")
        if max(channels) > 13:
            print(f"\n  AND CHANNEL {max(channels)} IS ABOVE ANYTHING THE KEYBED "
                  "HAS EVER SENT.")
            print("  The keys are 2-13 in both modes; the protocol table says")
            print("  members are 2-15 and nothing had ever shown the top of it.")
            print("  The table describes what the ENGINE allocates, not the keys.")

    print("\n  Ears remain worth having for a first run — they are what caught")
    print("  that the play port was silent, which no amount of listening on a")
    print("  port that says nothing could have told us.")
    return 0


def cmd_sustain(link: Both, args) -> int:
    """CC 64, a note, then CC 64 off. Also the owner's ears."""
    print(f"── sustain pedal (CC 64) into the {args.to} port " + "─" * 25)
    print("\n  Sends CC 64 = 127, plays one note, releases the key, waits, then")
    print("  sends CC 64 = 0. IT ALWAYS SENDS THE RELEASE, including on the")
    print("  way out of an error, because a pedal left down is a probe somebody")
    print("  has to go and rescue.\n")
    print("  THE ECHO DECIDES THIS ONE, and no ears are needed — which was not")
    print("  true an hour ago. The Haken port echoes an injected note as a full")
    print("  MPE gesture, so the engine's own note-OFF is visible: if CC 64 is")
    print("  honoured, that echoed note-off must NOT arrive when we release the")
    print("  key. It must wait for the pedal. The two outcomes are a second")
    print("  apart on the clock and cannot be confused.\n")
    preflight(link)

    released_at = pedal_up_at = None
    try:
        link.send([0xB0, 64, 127], "sustain down")
        link.wait(0.2)
        link.send([0x90, 60, args.velocity], "note on 60")
        link.wait(0.3)
        released_at = time.monotonic() - link.started
        link.send([0x80, 60, 0], "note OFF — under sustain it should keep ringing")
        link.wait(2.0)
    finally:
        pedal_up_at = time.monotonic() - link.started
        link.send([0xB0, 64, 0], "sustain up — always sent")
        link.wait(1.0)
        link.send([0xB0, 123, 0], "all notes off — housekeeping")
        link.wait(0.5)

    link.report("the engine's own note-off is the answer")

    # WHOSE note-off? Only one echoed on the port we sent to, for note 60, on a
    # channel we did not send on. Our own message cannot be mistaken for it —
    # we sent on channel 1 and the engine allocates elsewhere.
    offs = [at for at, label, raw in link.heard
            if label == args.to and (raw[0] & 0xF0) == 0x80
            and len(raw) > 1 and raw[1] == 60 and (raw[0] & 0x0F) != 0]

    print("\n  ── the verdict ──")
    print(f"  key released at +{released_at:.3f}s, pedal up at +{pedal_up_at:.3f}s")
    if not offs:
        print("  NO ECHOED NOTE-OFF AT ALL. On the play port that is expected")
        print("  and settles nothing. On the haken port it means the note never")
        print("  started — check the note probe before reading anything into it.")
    elif offs[0] >= pedal_up_at - 0.05:
        print(f"  the engine released at +{offs[0]:.3f}s — AFTER the pedal came")
        print("  up, not when the key did. **CC 64 IS HONOURED.**")
    else:
        print(f"  the engine released at +{offs[0]:.3f}s, with the key and not")
        print("  the pedal. CC 64 appears to be IGNORED — but see the caution:")
        print("  the pedal message may simply not have reached the engine, which")
        print("  is a different fact from the engine declining to sustain, and")
        print("  nothing on this wire distinguishes them.")
    return 0


def cmd_expression(link: Both, args) -> int:
    """Does expression sent on channel 1 reach the voice the engine allocated?

    THE QUESTION BEHIND IT. A note injected on channel 1 is allocated to a
    member channel of the engine's choosing, and we are told which. If bend and
    pressure sent on channel 1 follow it there, this instrument can be PLAYED
    expressively down one channel — which is what a sequencer, a foot
    controller or this application's own panel would have to do, none of them
    knowing in advance where the voice will land.

    IT JUDGES ITSELF, on the same principle as `sustain`: the engine echoes its
    voice's expression, so a bend that arrives on the member channel is the
    answer. The baseline is in the note-on echo itself — bend centre `00 40`,
    channel pressure 127 — so "did it move" is a comparison against something
    the device stated a moment earlier rather than against a number chosen here.

    CC 74 IS DELIBERATELY NOT SENT. Channel 1 is this device's CONTROL channel,
    carrying the macros, the EQ and the compressor, and `CLAUDE.md` records that
    the protocol's published CC list is NOT exhaustive — so an unallocated CC
    there may be an undocumented parameter, and this probe would be a write
    nobody asked for. Bend and channel pressure are channel-voice messages that
    the instrument's own keybed emits continuously; they carry no such risk.
    Testing CC 74 properly means a configuration dump either side, as
    `probe_partial_dump.py control` does, and it has not been done.
    """
    print(f"── expression on channel 1, into the {args.to} port " + "─" * 20)
    print("\n  Sends bend and channel pressure on CHANNEL 1 while a note is")
    print("  sounding, and watches whether they reach the member channel the")
    print("  engine chose. No ears needed. CC 74 is NOT sent — see the")
    print("  docstring; channel 1 is the control channel.\n")
    preflight(link)

    try:
        link.send([0x90, 60, args.velocity], "note on 60")
        link.wait(0.4)
        link.send([0xE0, 0x00, 0x60], "bend UP on channel 1")
        link.wait(0.4)
        link.send([0xD0, 40], "channel pressure 40 on channel 1")
        link.wait(0.4)
        link.send([0xE0, 0x00, 0x40], "bend back to centre")
        link.wait(0.4)
    finally:
        link.send([0x80, 60, 0], "note off 60")
        link.send([0xB0, 123, 0], "all notes off — housekeeping")
        link.wait(0.6)

    link.report("expression on the member channel is the answer")

    voice = {(raw[0] & 0x0F) for _at, label, raw in link.heard
             if label == args.to and (raw[0] & 0xF0) == 0x90
             and len(raw) > 2 and raw[2] and raw[1] == 60}
    print("\n  ── the verdict ──")
    if not voice:
        print("  the note never started. Run `notes` before reading this.")
        return 0
    channel = voice.pop()
    bends = [raw for _at, label, raw in link.heard
             if label == args.to and raw[0] == 0xE0 | channel]
    presses = [raw for _at, label, raw in link.heard
               if label == args.to and raw[0] == 0xD0 | channel]
    print(f"  the voice landed on channel {channel + 1}.")
    print(f"  bends echoed there: {[f'{b[1]:02X} {b[2]:02X}' for b in bends]}")
    print(f"  pressures echoed there: {[p[1] for p in presses]}")

    moved = {tuple(b[1:]) for b in bends} - {(0x00, 0x40)}
    if moved:
        print("\n  **CHANNEL-1 EXPRESSION REACHES THE ALLOCATED VOICE.** The bend")
        print("  moved off the centre the note-on echo stated. So this")
        print("  instrument can be played expressively down ONE channel, with")
        print("  no need to know where the engine will put the voice.")
        # THE RATIO IS THE PART WORTH PRINTING, because "it moved" is a much
        # weaker fact than "it moved by this much", and the difference between
        # them is the difference between a usable bend and a token one.
        sent = (0x60 << 7) - 8192
        for raw in bends:
            got = ((raw[2] << 7) | raw[1]) - 8192
            if got:
                print(f"\n  ...BUT BY HOW MUCH: we asked for {sent:+d} of 8192 "
                      f"and got {got:+d},")
                print(f"  a factor of {sent / got:.3g}. THAT IS THE PRESET'S OWN")
                print("  BEND RANGE, stream-20 id40: the engine reads channel 1")
                print("  at max(0.5, (id40 - 95) / 2) semitones and reports the")
                print("  member channel at +/-48, so the factor is 48/R_in and")
                print("  EVERY RECALL CHANGES IT. Ask `bendpoke` what id40 holds")
                print("  before quoting this number as anything.")
                break
    else:
        print("\n  The bend never moved off centre on the member channel. Either")
        print("  channel-1 expression does not follow the voice, or it is")
        print("  applied without being reported — and NOTHING ON THIS WIRE")
        print("  DISTINGUISHES THOSE. That one needs ears.")
    return 0


# ══ Shared machinery for the probes that take DUMPS ═══════════════════════════
#
# Everything below this line was added 2026-08-02 for four questions that could
# not be asked with the note/echo machinery alone: what the factor of 8 is, what
# bank select does, what the MPE Configuration Message does, and whether CC 74
# on the CONTROL channel writes something nobody meant.
#
# THE COMMON SHAPE IS A DUMP EITHER SIDE. An echo only proves the device SPOKE;
# two configurations either side prove it did not ACT, which is the method that
# established the channel-2 read and the one thing that makes "this wrote
# nothing" a measurement rather than an intention.

def require_haken(args) -> None:
    """Refuse to run a configuration probe against the play port.

    NOT PEDANTRY. The play port is the KEYBED'S OUTPUT: it accepts nothing, and
    a run aimed at it would produce a perfectly formatted page of silence and
    read as a finding about the message rather than about the wire.
    """
    if args.to != "haken":
        raise SystemExit(
            "  this probe needs `--to haken`. The play port does not accept "
            "MIDI in —\n  four notes at velocity 100 and again at 127 in "
            "classic keyboard mode,\n  with somebody listening: silence. A run "
            "there would measure the port,\n  not the question.")


def require_substantive(dump: Dump, what: str) -> None:
    """Refuse to read anything into a dump that did not happen.

    ALWAYS CONFIRM THE STIMULUS OCCURRED BEFORE CONCLUDING FROM SILENCE. If
    `usb haken mode` is `3/3 disabled` the device answers NOTHING, and a run
    would then report "the write changed nothing" when the truth is that no
    dump arrived to say either way.
    """
    if int(haken.Stream.MAT_POKE) not in dump.streams_seen or not dump.control_text:
        raise SystemExit(
            f"\n  the dump {what} was not a configuration "
            f"({dump.message_count} messages, streams "
            f"{sorted(dump.streams_seen)}).\n"
            "  Everything here is measured against it, so this run proves "
            "nothing.\n"
            "  Check `usb haken mode` is `2/3 note & matrix`, the MIDI/Thru "
            "switch is on\n  MIDI, and that nobody is playing.")


def dump_differences(before: Dump, after: Dump, volatile: bool = False) -> list:
    """Every field of two dumps, compared. `volatile=True` hides what always moves.

    DIFFS EVERY FIELD AND NOT THE INTERESTING ONES. A write nobody meant is by
    definition somewhere nobody was looking, so the macros, the patch points and
    both text fields are in here beside the CCs — the cost is a few lines of
    code and the alternative is a probe that can only find what it expected.
    """
    lines = []
    for cc in sorted(set(before.ch1_cc) | set(after.ch1_cc)):
        if volatile and cc in VOLATILE_CH1:
            continue
        if before.ch1_cc.get(cc) != after.ch1_cc.get(cc):
            lines.append(f"ch1 cc{cc}: {before.ch1_cc.get(cc)} -> "
                         f"{after.ch1_cc.get(cc)}")
    for cc in sorted(set(before.ch16_cc) | set(after.ch16_cc)):
        if volatile and cc in VOLATILE_CH16:
            continue
        if before.ch16_cc.get(cc) != after.ch16_cc.get(cc):
            lines.append(f"ch16 cc{cc}: {before.ch16_cc.get(cc)} -> "
                         f"{after.ch16_cc.get(cc)}")
    for poke in sorted(set(before.matrix) | set(after.matrix)):
        if before.matrix.get(poke) != after.matrix.get(poke):
            lines.append(f"stream20 id{poke}: {before.matrix.get(poke)} -> "
                         f"{after.matrix.get(poke)}")
    for number in sorted(set(before.macros) | set(after.macros)):
        if before.macros.get(number) != after.macros.get(number):
            lines.append(f"macro m{number}: {before.macros.get(number)} -> "
                         f"{after.macros.get(number)}")
    for point in sorted(set(before.cells) | set(after.cells)):
        if before.cells.get(point) != after.cells.get(point):
            lines.append(f"cell {point}: {before.cells.get(point)} -> "
                         f"{after.cells.get(point)}")
    if before.preset_name != after.preset_name:
        lines.append(f"preset: {before.preset_name!r} -> {after.preset_name!r}")
    if before.control_text != after.control_text:
        lines.append("control text CHANGED")
    return lines


def report_dump_diff(before: Dump, after: Dump) -> list:
    """Print both diffs — everything, and everything that is not the floor.

    BOTH, BECAUSE THE FLOOR IS NOT ZERO. `probe_partial_dump.py control` takes
    two dumps with nothing sent between them and they still differ:
    `ccLoopDetect` on BOTH channels, the DSP-load meter, the heartbeat. Printing
    only the filtered diff hides how much of the run is noise; printing only the
    raw one reports every probe as having written something.
    """
    everything = dump_differences(before, after, volatile=False)
    real = dump_differences(before, after, volatile=True)
    print(f"     raw diff        : {len(everything)} field(s)")
    for line in everything:
        floor = line not in real
        print(f"       {'(floor) ' if floor else '        '}{line}")
    if not everything:
        print("       nothing at all moved, not even the diagnostics")
    return real


# ── One bend, measured off the echo ───────────────────────────────────────────

#: The bend this probe sends, every time: `E0 00 60` — 12288, which is +4096 of
#: 8192, exactly HALF deflection. Half rather than full so that a device
#: interpreting it at a WIDER range still has somewhere to go: a full-scale bend
#: saturates whatever the range is, and a saturated echo is the same number for
#: every setting, which would read as "RPN 0 is ignored".
BEND_MSB = 0x60
BEND_SENT = (BEND_MSB << 7) - 8192


class BendResult:
    """What one bend gesture produced, off the echo alone."""

    def __init__(self, channel=None, peak=0, fracs=0, bends=()):
        self.channel, self.peak, self.fracs, self.bends = channel, peak, fracs, bends

    @property
    def ok(self) -> bool:
        return self.channel is not None

    def line(self) -> str:
        if not self.ok:
            return "no voice was allocated — the note never started"
        ratio = (BEND_SENT / self.peak) if self.peak else float("inf")
        # THE WHOLE SEQUENCE, NOT ONLY THE PEAK. A peak alone cannot tell a
        # value the engine JUMPED to from one it was still GLIDING towards
        # when the window closed, and those are different facts about the
        # instrument that would produce the same number.
        seen = []
        for value in self.bends:
            if not seen or seen[-1] != value:
                seen.append(value)
        return (f"voice on ch{self.channel + 1}, peak echo {self.peak:+d} of "
                f"8192, factor {ratio:.4g}"
                + (f", {self.fracs} ccFracXYZ" if self.fracs else "")
                + f"\n       the echoed bend, in order: {seen}")


def bend_probe(link: Both, velocity: int, tag: str) -> BendResult:
    """Play a note, bend it half way on channel 1, read the echo. Judges itself.

    THE BASELINE IS IN THE NOTE-ON ECHO. The engine states bend centre `00 40`
    on the member channel as part of allocating the voice, so "did it move" is
    a comparison against something the device said a moment earlier rather than
    against a number chosen here.
    """
    link.drain()
    link.send([0x90, 60, velocity], f"[{tag}] note on 60")
    link.wait(0.45)
    link.send([0xE0, 0x00, BEND_MSB], f"[{tag}] bend {BEND_SENT:+d} on channel 1")
    link.wait(0.55)
    link.send([0xE0, 0x00, 0x40], f"[{tag}] bend back to centre")
    link.wait(0.25)
    link.send([0x80, 60, 0], f"[{tag}] note off 60")
    link.wait(0.35)

    items = list(link.heard)
    voices = sorted({raw[0] & 0x0F for _at, label, raw in items
                     if label == "haken" and (raw[0] & 0xF0) == 0x90
                     and len(raw) > 2 and raw[2] and raw[1] == 60})
    if not voices:
        return BendResult()
    channel = voices[0]
    bends = [((raw[2] << 7) | raw[1]) - 8192 for _at, label, raw in items
             if label == "haken" and raw[0] == (0xE0 | channel) and len(raw) > 2]
    fracs = sum(1 for _at, label, raw in items
                if label == "haken" and raw[0] == (0xB0 | channel)
                and len(raw) > 1 and raw[1] == int(haken.CC.FRAC_XYZ))
    peak = max(bends, key=abs) if bends else 0
    return BendResult(channel, peak, fracs, tuple(bends))


def send_rpn(link: Both, parameter: tuple, value: int, why: str,
             lsb: int | None = 0) -> None:
    """One registered parameter, set and then PARKED.

    THE NULL AT THE END IS NOT OPTIONAL DISCIPLINE HERE, it is what this
    instrument itself does: the front-panel capture shows the Osmose sending
    `ch2 RPN 0,0 data 96` and then `RPN null 0x7F,0x7F` of its own accord. A
    parameter number left standing means the next stray CC 6 anywhere writes
    into it.
    """
    msb, lsb_p = parameter
    link.send([0xB0, 101, msb], f"RPN MSB {msb}")
    link.send([0xB0, 100, lsb_p], f"RPN LSB {lsb_p} — {why}")
    link.send([0xB0, 6, value], f"data entry MSB = {value}")
    if lsb is not None:
        link.send([0xB0, 38, lsb], f"data entry LSB = {lsb}")
    link.send([0xB0, 101, 127], "RPN null — park the parameter number")
    link.send([0xB0, 100, 127], "RPN null")


# ══ 1. THE FACTOR OF 8 ════════════════════════════════════════════════════════

def cmd_bendrange(link: Both, args) -> int:
    """RPN 0 — pitch bend sensitivity. THE EXPERIMENT THAT SETTLES THE FACTOR.

    THE QUESTION. A bend sent on channel 1 while a note sounds is echoed on the
    member channel the engine allocated — and it arrives SCALED DOWN BY EIGHT:
    +4096 of 8192 sent, +512 echoed. One measurement, one factor, no mechanism,
    and this project's own rule is that inventing one is the mistake.

    RPN 0 changes how a device INTERPRETS an incoming bend, so if it is honoured
    the echoed deflection is what moves. Send the same bend at two known
    semitone settings and the ratio between the echoes is the answer — the
    factor stops being a mystery number and becomes an interpretation range
    against a report range.

    IT WRITES, AND THE RESTORE IS THE INTERESTING PART. There is no RPN inquiry
    in MIDI 1.0 and this instrument answers no discovery message, so the value
    that was there before cannot be read. What CAN be done, and is:

      * a full configuration either side, so that anything ELSE this moved is
        visible — and if the RPN turns out to write stream-20 id 40
        (`BendRange`), the dump taken first IS the original value and the
        restore becomes verifiable after all;
      * the original setting INFERRED from the measurements. If the echo is
        linear in the semitone count then the baseline echo names the baseline
        count, and writing that back is a restore with arithmetic behind it
        rather than a guess;
      * ...and CONFIRMED FUNCTIONALLY, by bending once more afterwards and
        requiring the echo to come back to where it started. That is not a
        read of the parameter and it is the next best thing: it is the same
        observable the whole experiment is denominated in.

    What cannot be done, stated rather than skipped: if RPN 0 is NOT honoured,
    nothing here can tell an ignored write from a write into something with no
    observable. The honest form is *this firmware does not answer it*.
    """
    require_haken(args)
    print("── RPN 0, pitch bend sensitivity — THE FACTOR OF 8 " + "─" * 21)
    print("\n  THIS WRITES. Three things are worth reading first.\n")
    print("  * There is NO STANDARD WAY TO READ PITCH BEND SENSITIVITY BACK.")
    print("    The restore is an INFERENCE from the echo, confirmed by the echo,")
    print("    and it is not a read. It is said again at the end.")
    print("  * A PRESET LOAD MAY OVERWRITE IT. `Pedal2` was confirmed and stable")
    print("    for eighteen seconds and reverted at the next preset change.")
    print("  * `BEND_RANGE_SEMITONES` = 48 is what the DECODER assumes the")
    print("    instrument SENDS. This changes what it RECEIVES. Two different")
    print("    numbers, easy to confuse.\n")
    if not args.yes:
        raise SystemExit("  refusing without --yes. Read the three points above.")

    preflight(link)

    print("  1. BASELINE — a full configuration, before anything is written")
    before, _ = link.full_dump("the baseline dump")
    require_substantive(before, "taken as the baseline")
    print(f"     {before.message_count} messages — {before.preset_name!r}, "
          f"{before.identity or 'no identity stated'}")
    print(f"     stream20 id40 BendRange = {before.matrix.get(40)}\n")

    print("  2. THE BEND, AT WHATEVER RANGE THE DEVICE IS ALREADY ON")
    baseline = bend_probe(link, args.velocity, "baseline")
    print(f"     {baseline.line()}\n")
    if not baseline.ok or not baseline.peak:
        print("  THE BEND DID NOT ECHO AT ALL, so there is nothing to measure a")
        print("  ratio against and NOTHING HAS BEEN WRITTEN. Run `notes` and")
        print("  `expression` first — this probe rests on both of them.")
        return 3

    measured: list[tuple[int, BendResult]] = []
    try:
        for semitones in args.semitones:
            print(f"  3. RPN 0 = {semitones} semitones, then the SAME bend again")
            link.require_quiet(f"RPN 0 = {semitones}")
            send_rpn(link, RPN_BEND_RANGE, semitones, "pitch bend sensitivity")
            link.wait(0.4)
            result = bend_probe(link, args.velocity, f"rpn{semitones}")
            print(f"     {result.line()}\n")
            measured.append((semitones, result))
    finally:
        pass

    # ── The verdict ──────────────────────────────────────────────────────
    print("  " + "=" * 68)
    peaks = [r.peak for _n, r in measured if r.ok]
    print("\n  ── what the echo did ──")
    print(f"    baseline (range unknown)   {baseline.peak:+6d}")
    for semitones, result in measured:
        got = f"{result.peak:+6d}" if result.ok else "no voice"
        print(f"    RPN 0 = {semitones:<3} semitones      {got}")

    honoured = len(set(peaks)) > 1
    inferred = None
    if not honoured:
        print("\n  **THE ECHO DID NOT MOVE.** Every setting produced the same")
        print("  deflection, so RPN 0 on channel 1 is not changing how this")
        print("  firmware interprets an incoming bend. The honest form of that")
        print("  is THIS FIRMWARE DOES NOT ANSWER IT, and not that the device")
        print("  does not implement RPN 0 — a write into something with no")
        print("  observable and a write that was dropped are the same bytes.")
        print("\n  THE FACTOR OF 8 IS THEREFORE STILL UNEXPLAINED, and it is one")
        print("  hypothesis narrower: it is not the incoming interpretation")
        print("  range, or that range is not reachable this way.")
    else:
        print("\n  **RPN 0 IS HONOURED — the echoed deflection follows it.**")
        # LINEARITY IS THE CLAIM, AND IT IS CHECKED RATHER THAN ASSUMED. Two
        # points always fit a line through the origin; three say whether the
        # line is real. A ratio that drifts means saturation or a lookup, and
        # inferring the original from a curve nobody has established would be
        # exactly the invented mechanism this file refuses elsewhere.
        print("\n  ── deflection per semitone ──")
        slopes = []
        for semitones, result in measured:
            if result.ok and semitones:
                slopes.append(result.peak / semitones)
                print(f"    {semitones:>3} semitones -> {result.peak:+6d}   "
                      f"{result.peak / semitones:+9.2f} per semitone")
        if slopes and max(slopes) and min(slopes) / max(slopes) > 0.95:
            slope = sum(slopes) / len(slopes)
            inferred = baseline.peak / slope
            print(f"\n  LINEAR to within 5%. The baseline echo {baseline.peak:+d}")
            print(f"  therefore names a bend range of {inferred:.2f} semitones,")
            print(f"  and the factor of 8 is {BEND_SENT}/{baseline.peak} — the")
            print("  ratio between the range this device READS channel 1 at and")
            print("  the range it REPORTS a member channel at.")
        else:
            print("\n  NOT LINEAR. The deflection follows RPN 0 and not")
            print("  proportionally, so the baseline cannot be inferred from it")
            print("  and the restore below is a GUESS rather than arithmetic.")

    # ── The restore ──────────────────────────────────────────────────────
    print("\n  ── putting it back ──")
    restore_to = args.restore if args.restore is not None else (
        round(inferred) if inferred else None)
    if restore_to is None and honoured:
        print("  NOTHING CAN BE INFERRED and --restore was not given, so the")
        print("  instrument is LEFT AT THE LAST SETTING WRITTEN "
              f"({args.semitones[-1]} semitones).")
        print("  SAY SO IN THE REPORT. This is the one outcome that leaves a")
        print("  write standing.")
    elif restore_to is not None:
        link.require_quiet("the restore")
        send_rpn(link, RPN_BEND_RANGE, max(0, min(127, restore_to)),
                 "pitch bend sensitivity — RESTORING")
        link.wait(0.4)
        again = bend_probe(link, args.velocity, "restored")
        print(f"     {again.line()}")
        if again.ok and baseline.peak and abs(again.peak - baseline.peak) <= max(
                2, abs(baseline.peak) * 0.05):
            print("\n  RESTORED, and CONFIRMED BY THE SAME OBSERVABLE the whole")
            print(f"  experiment is denominated in: the echo is back at "
                  f"{again.peak:+d}")
            print(f"  against the baseline's {baseline.peak:+d}. That is not a")
            print("  READ of pitch bend sensitivity — there is no such thing —")
            print("  but it is the device agreeing that it behaves as it did.")
        else:
            print("\n  NOT CONFIRMED. The echo did not come back to the baseline.")
            print("  RECORD THIS AS A WRITE LEFT STANDING and say what was sent.")
    else:
        print("  Nothing was restored because nothing appears to have been")
        print("  written — every setting gave the same echo.")

    print("\n  4. AFTER — a second full configuration")
    after, _ = link.full_dump("the confirming dump")
    require_substantive(after, "taken after the writes")
    real = report_dump_diff(before, after)
    if real:
        print("\n     THE CONFIGURATION MOVED, on top of the floor:")
        for line in real:
            print(f"       {line}")
        if any(line.startswith("stream20 id40") for line in real):
            print("\n     ...AND ONE OF THEM IS id40 `BendRange`. RPN 0 WRITES")
            print("     THE STREAM-20 POKE, which means it has a read path after")
            print("     all and the restore above can be made EXACT rather than")
            print(f"     inferred: poke id40 back to {before.matrix.get(40)}.")
    else:
        print("\n     nothing beyond the floor moved — RPN 0 is not any of the")
        print("     configuration this dump carries.")
    return 0


# ══ 1b. ...AND THE HYPOTHESIS RPN 0 LEFT STANDING ═════════════════════════════

def cmd_bendpoke(link: Both, args) -> int:
    """Stream-20 id 40 `BendRange` against the same echo. THE SECOND CANDIDATE.

    WHY THIS EXISTS. `bendrange` asked whether RPN 0 changes how the instrument
    interprets an incoming bend, and the answer on firmware 10.52 is no: three
    settings, one deflection, and a configuration either side showing nothing
    written. That eliminates a hypothesis and leaves the factor of 8 exactly
    where it was.

    The next candidate is the one Haken's own protocol offers. `BendRange`
    (stream 20, id 40) is what the Voice tab's pitch slider uses, and it has
    something RPN 0 does not: **A READ PATH.** A dump states it, so the original
    value is known before anything moves, the restore is exact rather than
    inferred, and — the rule this project keeps having to relearn — the run can
    CONFIRM THE POKE LANDED before reading anything into an unchanged echo. An
    ignored write and an irrelevant parameter produce the same deflection, and
    only the dump tells them apart.

    WHAT WOULD BE PROVED EITHER WAY. If the echo scales with id 40, the factor
    of 8 is the ratio between the range this instrument READS channel 1 at and
    the range it REPORTS a member channel at, and id 40 is the knob on one of
    them. If it does not, the factor is neither of the two settings this
    protocol exposes, and that is worth as much to write down.

    IT WRITES A PRESERVED PARAMETER. `PresEnc` (id 58) decides whether a preset
    load may overwrite the encoding, and `BendRange` is under it — so this write
    is provisional until a recall, exactly as `Pedal2` was. That is fine here:
    the run restores it in the same minute and confirms against the baseline
    dump field by field.
    """
    require_haken(args)
    print("── stream-20 id 40 BendRange against the echo " + "─" * 26)
    print("\n  THIS WRITES A CONFIGURATION VALUE — and unlike RPN 0 it has a")
    print("  READ PATH, so the original is known, the restore is exact, and")
    print("  every step can confirm the write landed before believing the echo.")
    print("\n  Run `bendrange` first. This is the hypothesis that one left")
    print("  standing, and its result is only interesting against that one.\n")
    if not args.yes:
        raise SystemExit("  refusing without --yes. It writes stream 20 id 40.")

    preflight(link)

    print("  1. BASELINE — a full configuration")
    before, _ = link.full_dump("the baseline dump")
    require_substantive(before, "taken as the baseline")
    original = before.matrix.get(int(haken.Mat.BEND_RANGE))
    print(f"     {before.message_count} messages — {before.preset_name!r}")
    print(f"     stream20 id40 BendRange = {original}\n")
    if original is None:
        print("  THE DUMP DOES NOT STATE id40, so there is nothing to put back")
        print("  and NOTHING HAS BEEN WRITTEN. That is the gate doing its job.")
        return 3

    print("  2. THE BEND, AT THE BENDRANGE THE PRESET CAME WITH")
    baseline = bend_probe(link, args.velocity, "baseline")
    print(f"     {baseline.line()}\n")
    if not baseline.ok or not baseline.peak:
        print("  THE BEND DID NOT ECHO, so there is no ratio to move and")
        print("  NOTHING HAS BEEN WRITTEN. Run `notes` and `expression` first.")
        return 3

    measured: list = []
    try:
        for value in args.bendrange_values:
            print(f"  3. POKE id40 = {value}, confirm it landed, then the SAME "
                  "bend")
            link.require_quiet(f"the id40 = {value} poke")
            for message in haken.mat_poke(haken.Mat.BEND_RANGE, value):
                link.send_msg(message, f"stream 20 poke id40 = {value}")
            link.wait(0.4)
            # CONFIRM THE STIMULUS OCCURRED. An unchanged echo means nothing
            # until the poke is known to have landed — a refused write and an
            # irrelevant parameter are the same deflection.
            check, _ = link.full_dump(f"confirming id40 = {value}")
            require_substantive(check, f"taken to confirm id40 = {value}")
            landed = check.matrix.get(int(haken.Mat.BEND_RANGE))
            print(f"     the dump now says id40 = {landed}"
                  f"{'' if landed == value else '   <- THE POKE DID NOT LAND'}")
            result = bend_probe(link, args.velocity, f"id40-{value}")
            print(f"     {result.line()}\n")
            measured.append((value, landed, result))
    finally:
        print(f"  4. RESTORING id40 = {original}")
        link.require_quiet("the restore")
        for message in haken.mat_poke(haken.Mat.BEND_RANGE, original):
            link.send_msg(message, f"stream 20 poke id40 = {original} — RESTORING")
        link.wait(0.4)
        after, _ = link.full_dump("confirming the restore")
        require_substantive(after, "taken to confirm the restore")
        remaining = dump_differences(before, after, volatile=True)
        print(f"     the dump now says id40 = "
              f"{after.matrix.get(int(haken.Mat.BEND_RANGE))}")
        if remaining:
            print("     NOT FULLY RESTORED — still differing from the baseline:")
            for line in remaining:
                print(f"       {line}")
            print("     SAY SO IN THE REPORT.")
        else:
            print("     RESTORED, confirmed against the baseline dump field by")
            print("     field. An exact restore, not an inference — which is the")
            print("     whole difference between this parameter and RPN 0.")
        restored = bend_probe(link, args.velocity, "restored")
        print(f"     {restored.line()}")

    print("\n  " + "=" * 68)
    print("\n  ── what the echo did ──")
    print(f"    id40 = {original:<4} (as found)     {baseline.peak:+6d}")
    for value, landed, result in measured:
        got = f"{result.peak:+6d}" if result.ok else "no voice"
        note = "" if landed == value else f"   (poke did not land: {landed})"
        print(f"    id40 = {value:<4}                {got}{note}")

    # ── THE FIT, AND ITS ONE ASSUMPTION ──────────────────────────────────
    # MEASURED 2026-08-02, firmware 10.52, on nine values of id 40. The echoed
    # deflection is `sent_fraction * R_in / R_out`, where R_in is the range the
    # engine READS a channel-1 bend at and R_out the range it REPORTS a member
    # channel at. R_out is taken as 48 semitones — NOT invented here: it is what
    # the instrument announces about its own members (`ch2 RPN 0,0 data 96`, the
    # front-panel capture) and what `BEND_RANGE_SEMITONES` has always assumed.
    #
    # With that one number fixed, every measured point lands on an exact HALF
    # semitone, which is the evidence that the number is right — a wrong R_out
    # would put them on nothing in particular:
    #
    #     id40   95    96    97   107   111   117   127
    #     echo   43    43    85   512   683   939  1365
    #     R_in  0.5*  0.5   1.0   6.0   8.0  11.0  16.0      * clamped
    #
    # ...and 97, 111 and 117 were PREDICTED from the other four and came back
    # to the unit. So: **R_in = max(0.5, (id40 - 95) / 2)**.
    BEND_REPORT_SEMITONES = 48.0

    def implied(peak: int) -> float:
        return abs(peak) / 8192 * BEND_REPORT_SEMITONES / (BEND_SENT / 8192)

    print("\n  ── what that means in semitones ──")
    print(f"  Reading the member channel at +/-{BEND_REPORT_SEMITONES:.0f} "
          "semitones — which the device")
    print("  announces about itself and this project already assumed:\n")
    print(f"    id40 = {original:<4} (as found)   reads channel 1 at "
          f"+/-{implied(baseline.peak):.2f} semitones")
    for value, landed, result in measured:
        if not result.ok:
            continue
        predicted = max(0.5, (landed - 95) / 2)
        got = implied(result.peak)
        mark = "  " if abs(got - predicted) < 0.05 else "  <- OFF THE FORMULA"
        print(f"    id40 = {landed:<4}              "
              f"+/-{got:5.2f}   formula says {predicted:5.2f}{mark}")

    peaks = [r.peak for _v, _l, r in measured if r.ok]
    landed_all = all(back == asked for asked, back, _r in measured)
    if not landed_all:
        print("\n  AT LEAST ONE POKE DID NOT LAND, so an unchanged echo says")
        print("  nothing about BendRange — it says the write was refused. This")
        print("  run is INCONCLUSIVE and that is a different result from a no.")
    elif len(set(peaks + [baseline.peak])) > 1:
        print("\n  **THE ECHO FOLLOWS `BendRange`, AND THAT EXPLAINS THE FACTOR")
        print("  OF 8.** It is a ratio between two ranges, not a mystery")
        print("  constant: the engine reads a channel-1 bend at "
              "`(id40 - 95) / 2`")
        print("  semitones, floored at 0.5, and reports the member channel at")
        print(f"  +/-{BEND_REPORT_SEMITONES:.0f}. The preset this was first "
              "seen on holds id40 = 107,")
        print("  which is +/-6, and 48/6 is 8.")
        print("\n  SO THE '8' WAS A PROPERTY OF THE PRESET, not of the")
        print("  instrument — which is why it looked like a constant nobody")
        print("  could derive. Every preset states its own id40, and a recall")
        print("  changes the factor without anything on the wire mentioning it.")
        print("\n  RPN 0 IS STILL NOT THE HANDLE. The MIDI-standard message for")
        print("  exactly this parameter is ignored (see `bendrange`); the")
        print("  Haken-protocol poke for it works. Both are measurements.")
        print("\n  NOTE THE PRESERVE FLAG. `BendRange` is under `PresEnc` (id 58)")
        print("  and defaults to overwritable, so anything relying on this has")
        print("  to verify ACROSS A RECALL and not merely across time.")
        print("\n  WHAT THE WIRE CANNOT SETTLE, recorded rather than guessed:")
        print("  whether the note SOUNDS at the range the echo reports. The")
        print("  listening test is one sentence: set id40 = 127, hold a")
        print("  channel-1 note, bend fully up, and hear whether it rises")
        print("  SIXTEEN semitones (an octave and a major third) rather than")
        print("  the six that id40 = 107 predicts. Nobody has run it.")
    else:
        print("\n  THE ECHO DID NOT MOVE, and the pokes DID land — confirmed by a")
        print("  dump each time. So `BendRange` is not the factor either.")
        print("\n  Both settings this protocol exposes are now eliminated, and")
        print("  the factor of 8 is a fixed property of how the engine reads")
        print("  channel 1. It is recorded as an unexplained factor of 8 and")
        print("  NOT as a bend range, which is where it started — but it is two")
        print("  hypotheses narrower and both eliminations are measurements.")
    return 0


# ══ 2. BANK SELECT AND PROGRAM CHANGE ═════════════════════════════════════════

def _placed_rows() -> list:
    """The tracked export's PLACED rows. Read only, and never the live database.

    PLACED ONLY, AND THAT IS THE DOCUMENTED TRAP. 61 of the export's 670 rows
    carry no address and every one of them shares its name with a row that
    does, so a name-keyed lookup that does not filter is a lookup against 670
    rows in a library of 609 — which is how `docs/HAKEN_ARCHIVE_CORPUS.md` came
    to report two complete presets as announcement stubs.
    """
    if not EXPORT.exists():
        raise SystemExit(
            f"  {EXPORT} is missing, and it is the only thing that maps a "
            "preset NAME\n  to a SLOT. A dump does not say where it came from, "
            "so without it this\n  probe cannot find its way home and must not "
            "move the instrument.")
    data = json.loads(EXPORT.read_text())
    return [row for row in data.get("presets", [])
            if row.get("bank") is not None and row.get("program") is not None]


def cmd_bank(link: Both, args) -> int:
    """CC 0 / CC 32 + Program Change on channel 1. THIS CHANGES THE PRESET.

    THE HAZARD IS NOT THE MESSAGE, IT IS THE WINDOW IT OPENS. Three bytes are
    three bytes; what follows them is a ~1.4 s preset load, and transmitting
    into one of those is the documented way to make this instrument need a
    reboot. So every step waits for the wire to go quiet before the next thing
    leaves, and a step that never sees quiet ABORTS — which may leave the
    instrument on the wrong preset, and this says so in as many words rather
    than exiting 0.

    WHAT IS ACTUALLY NEW HERE, because most of it is not. `haken.select_preset`
    sends `ccBankH` + Program Change on channel 1 and the app has recalled 640
    slots that way; that half is a re-confirmation and is worth having only
    because it is the first time it has been done from a bare script with both
    ports open. The other half is **CC 32**, which `select_preset` has never
    sent: `CC 32 = 0` alongside the recall should be a no-op, and if it is not,
    every recall this project makes is missing a byte.

    ...AND THE FRAME THIS RAN UNDER WAS A CONTINUUM ONE. Corrected 2026-08-03,
    off disk, with nothing sent. This docstring used to justify the byte from
    `HakenMidi.h` — *"optional preset# MSB; omit when zero"*, the high bits of
    the PROGRAM — and treat "does it reach programs 128+" as the open question.
    The header's sequence is `ccBankH CATEGORY; ccBankL presetHi; progChg
    presetLo`, and **the Osmose does not use categories**: `Osmose Preset
    Cookbook` p.596 says *"Categories are no longer supported ... CC32 is no
    longer used"*, and of bank 33's 128 presets none carries `EM`, Haken's tag
    for category 33. So the byte is not untested, it is RETIRED on this device,
    and there is nothing above program 127 for it to reach —
    `scripts/address_space.py`, `tests/test_address_space.py`.
    That does not change what this action DOES. A run still confirms that a
    `CC 32 = 0` beside a recall breaks nothing, which is the only claim it ever
    supported.

    IT FINDS ITS WAY HOME THROUGH THE EXPORT. A dump does not say which slot it
    came from — that is why the preset database exists — so the run reads the
    loaded preset's NAME out of a configuration, looks that up among the
    export's placed rows, and only then moves. No unique placed row, no run.
    """
    require_haken(args)
    print("── bank select + program change on channel 1 " + "─" * 27)
    print("\n  THIS LOADS A DIFFERENT PRESET and then puts the original back.")
    print("  It waits for quiet before every send and never sends a second")
    print("  program change until the first load has finished.\n")
    if not args.yes:
        raise SystemExit("  refusing without --yes. It changes which preset is "
                         "loaded.")

    rows = _placed_rows()
    preflight(link)

    print("  0. WHERE WE ARE — asked, not assumed")
    home, _ = link.full_dump("the opening dump")
    require_substantive(home, "taken before anything moved")
    print(f"     {home.preset_name!r}")

    match = [r for r in rows
             if r["name"].strip().lower() == home.preset_name.strip().lower()]
    if len(match) != 1:
        raise SystemExit(
            f"\n  the export holds {len(match)} PLACED rows called "
            f"{home.preset_name!r}.\n"
            "  Exactly one is needed — the way home is the only thing standing "
            "between\n  this probe and an instrument parked somewhere nobody "
            "asked for. NOTHING SENT.")
    bank, program = match[0]["bank"], match[0]["program"]
    print(f"     the export places it at bank {bank}, program {program}\n")

    # THE TARGET IS THE NEIGHBOUR, and it is checked for a DIFFERENT NAME before
    # anything moves. "An empty slot does not blank the name" — the device
    # answers a recall of an empty slot with whatever was already loaded — so a
    # target whose name matches home's would make a successful change and a
    # completely ignored one look identical.
    neighbours = {r["program"]: r["name"] for r in rows if r["bank"] == bank}
    target = None
    for candidate in (program + 1, program - 1, program + 2):
        name = neighbours.get(candidate)
        if name and name.strip().lower() != home.preset_name.strip().lower():
            target = (candidate, name)
            break
    if target is None:
        raise SystemExit("\n  no neighbouring slot in this bank has a DIFFERENT "
                         "name. NOTHING SENT.")
    target_program, target_name = target
    print(f"  1. RECALL bank {bank} program {target_program} — the export says "
          f"{target_name!r}")

    moved = False
    try:
        link.require_quiet("the outbound recall")
        link.drain()
        link.send([0xB0, int(haken.CC.BANK_H), bank], f"cc0  bank select = {bank}")
        link.send([0xB0, int(haken.CC.BANK_L), 0],
                  "cc32 ccBankL = 0 — the byte select_preset has never sent")
        link.send([0xC0, target_program], f"program change {target_program}")
        moved = True
        landed = decode(link.haken_messages(link.gather(LOAD_TIMEOUT, LOAD_QUIET)))
        print(f"     {landed.message_count} messages volunteered, "
              f"{landed.terminators} terminator(s)")

        # SILENCE IS NOT AN ANSWER ABOUT WHERE THE INSTRUMENT IS. Reading "no
        # dump arrived" as "it did not move" would rest on ConfigToMidi being
        # set, which is a flag somebody can turn off. If the burst named no
        # preset, ASK.
        name_now = landed.preset_name
        if not name_now:
            print("     ...which named no preset. Asking, rather than assuming.")
            confirm, _ = link.full_dump("confirming where the recall landed")
            require_substantive(confirm, "taken to locate the instrument")
            name_now = confirm.preset_name
        print(f"     now on {name_now!r}\n")

        print("  ── the verdict ──")
        if name_now.strip().lower() == target_name.strip().lower():
            print("  **BANK SELECT + PROGRAM CHANGE ON CHANNEL 1 WORKS**, with")
            print("  CC 32 = 0 alongside it. The device landed on the preset the")
            print("  export predicted for the slot, and said so unprompted —")
            print("  which also confirms it ANNOUNCES a recall we send.")
            print("\n  CC 32 CHANGED NOTHING, which is what a RETIRED byte looks")
            print("  like. `Osmose Preset Cookbook` p.596: \"Categories are no")
            print("  longer supported ... CC32 is no longer used\". The header's")
            print("  \"preset# MSB\" is about a preset number within a CATEGORY,")
            print("  and this instrument's ccBankH is a BANK — so the header does")
            print("  not describe this byte here at all.")
            print("\n  AND THERE IS NOTHING FOR IT TO REACH: every bank is 128")
            print("  programs, the 609 presets pack contiguously with every bank")
            print("  boundary a CROSSING (30:127 'edgy fm' -> 31:0 'efferie'),")
            print("  and run 1 is Haken's 529 archives 529-of-529 by name.")
            print("  scripts/address_space.py --archives says so off disk.")
        elif name_now.strip().lower() == home.preset_name.strip().lower():
            print("  THE PRESET DID NOT CHANGE. Either the recall was ignored,")
            print("  or CC 32 = 0 broke a recall that works without it — and")
            print("  NOTHING HERE DISTINGUISHES THOSE. Re-run without the CC 32")
            print("  before concluding anything about bank select.")
            moved = False
        else:
            print(f"  IT MOVED, TO THE WRONG PLACE: {name_now!r} where the export")
            print(f"  says bank {bank} program {target_program} is {target_name!r}.")
            print("  That is a statement about the DATABASE as much as the wire —")
            print("  the export may be stale for this slot.")

        print(f"\n  2. RECALL bank {bank} program {program} — putting it back")
        link.require_quiet("the restoring recall")
        link.drain()
        link.send([0xB0, int(haken.CC.BANK_H), bank], f"cc0  bank select = {bank}")
        link.send([0xC0, program], f"program change {program}")
        back = decode(link.haken_messages(link.gather(LOAD_TIMEOUT, LOAD_QUIET)))
        back_name = back.preset_name
        if not back_name:
            confirm, _ = link.full_dump("confirming the restore")
            back_name = confirm.preset_name
        print(f"     now on {back_name!r}")
        if back_name.strip().lower() == home.preset_name.strip().lower():
            moved = False
            print("\n     RESTORED, confirmed by name off a configuration.")
        else:
            print(f"\n     NOT RESTORED — expected {home.preset_name!r}.")
    finally:
        if moved:
            print("\n  " + "!" * 66)
            print("  THE INSTRUMENT IS NOT WHERE IT STARTED.")
            print(f"  It was on {home.preset_name!r}, bank {bank} program "
                  f"{program}.")
            print("  Recall that by hand, or re-run this probe — it recalls home "
                  "as step 2.")
            print("  " + "!" * 66)
    return 0


# ══ 3. THE MPE CONFIGURATION MESSAGE ══════════════════════════════════════════

def zone_probe(link: Both, velocity: int, tag: str, notes: int = 8) -> list:
    """Inject notes and report which member channels the engine allocated onto.

    THE ECHO IS THE ONLY INSTRUMENT AVAILABLE HERE. Asking a person to read the
    keybed's channel layout off a monitor is what this measurement would
    normally need, and there is nobody at the instrument. A note we INJECT comes
    back allocated, so the zone can be measured by playing into it — which
    needs no ears and no owner.
    """
    link.drain()
    for index in range(notes):
        link.send([0x90, 60 + index, velocity], f"[{tag}] note on {60 + index}")
        link.wait(0.22)
    for index in range(notes):
        link.send([0x80, 60 + index, 0], f"[{tag}] note off {60 + index}")
        link.wait(0.06)
    link.send([0xB0, 123, 0], f"[{tag}] all notes off — housekeeping")
    link.wait(0.5)

    sent = {60 + index for index in range(notes)}
    return sorted({(raw[0] & 0x0F) + 1 for _at, label, raw in link.heard
                   if label == "haken" and (raw[0] & 0xF0) == 0x90
                   and len(raw) > 2 and raw[2] and raw[1] in sent})


def cmd_mpe(link: Both, args) -> int:
    """RPN 6 — the MPE Configuration Message. IT RECONFIGURES THE ZONE.

    THE QUESTION. MIDI's MPE specification puts the zone width in RPN 6 on the
    master channel: `CC 101 = 0, CC 100 = 6, CC 6 = <member channels>`, and 0
    tears the zone down. This instrument allocates injected notes across
    channels 5..16 — above anything its own keybed has ever sent — and nobody
    has ever asked it to allocate somewhere narrower.

    HOW IT JUDGES ITSELF, WITH NOBODY AT THE INSTRUMENT. The obvious method is
    to read the keybed's layout off a monitor before and after, which needs a
    person. The echo removes them: eight injected notes come back allocated, so
    the zone is measurable by playing into it. If the narrowed run's channels
    are a subset of what the new zone allows and the baseline's are not, the
    message is honoured.

    THE RESTORE IS A BELIEF, AND IT IS STATED AS ONE. There is no read path for
    the zone either, so "put it back to 15 members" assumes the lower zone was
    the full one — which is what the engine allocating onto channel 16 implies
    and is not the same as having measured it. What CAN be verified is that the
    spread comes BACK, and that is done and reported.
    """
    require_haken(args)
    print("── RPN 6, the MPE Configuration Message " + "─" * 32)
    print("\n  THIS RECONFIGURES THE INSTRUMENT'S MPE ZONE. It narrows it, plays")
    print("  into it to see where the voices land, and then puts it back to a")
    print(f"  {args.members}-member lower zone — which is a BELIEF about what "
          "was there,")
    print("  not a reading. The spread returning is what confirms it.\n")
    if not args.yes:
        raise SystemExit("  refusing without --yes. It reconfigures the zone.")

    preflight(link)

    print("  1. BASELINE — a full configuration, and then eight notes")
    before, _ = link.full_dump("the baseline dump")
    require_substantive(before, "taken as the baseline")
    print(f"     {before.message_count} messages — {before.preset_name!r}")
    baseline = zone_probe(link, args.velocity, "baseline", args.notes)
    print(f"     voices landed on channels {baseline}\n")
    if not baseline:
        print("  NO VOICE WAS ALLOCATED AT ALL, so there is nothing to compare")
        print("  a narrowed zone against and NOTHING HAS BEEN WRITTEN. Run")
        print("  `notes` first — this probe rests on it.")
        return 3

    narrowed = []
    try:
        print(f"  2. RPN 6 = {args.narrow} — narrow the lower zone")
        link.require_quiet("the MPE Configuration Message")
        # NO DATA ENTRY LSB. The MPE specification defines the MCM as the MSB
        # alone; an LSB after it is a second write into the same parameter and
        # is not part of the message.
        send_rpn(link, RPN_MPE_CONFIG, args.narrow,
                 f"MPE Configuration — {args.narrow} member channels", lsb=None)
        link.wait(0.6)
        narrowed = zone_probe(link, args.velocity, "narrowed", args.notes)
        allowed = list(range(2, 2 + args.narrow))
        print(f"     voices landed on channels {narrowed}")
        print(f"     a {args.narrow}-member lower zone allows {allowed}\n")
    finally:
        print(f"  3. RPN 6 = {args.members} — putting the zone back")
        link.require_quiet("the restoring MPE Configuration Message")
        send_rpn(link, RPN_MPE_CONFIG, args.members,
                 f"MPE Configuration — {args.members} member channels, RESTORING",
                 lsb=None)
        link.wait(0.6)
        restored = zone_probe(link, args.velocity, "restored", args.notes)
        print(f"     voices landed on channels {restored}\n")

    print("  " + "=" * 68)
    print("\n  ── the verdict ──")
    allowed = set(range(2, 2 + args.narrow))
    if not narrowed:
        print("  THE NARROWED RUN ALLOCATED NOTHING. Either RPN 6 = "
              f"{args.narrow} silenced")
        print("  the instrument, or the notes stopped sounding for some other")
        print("  reason — and NOTHING HERE DISTINGUISHES THEM. The zone was")
        print(f"  put back to {args.members} members regardless; check the")
        print("  restored line above before believing anything else.")
    elif set(narrowed) <= allowed and not set(baseline) <= allowed:
        print("  **THE MPE CONFIGURATION MESSAGE IS HONOURED.** Every voice in")
        print(f"  the narrowed run landed inside {sorted(allowed)}, where the")
        print(f"  baseline used {baseline} — so RPN 6 on channel 1 really does")
        print("  reconfigure this instrument's zone. That is the first thing")
        print("  outside Haken's own protocol that has been shown to change how")
        print("  the ENGINE behaves.")
    elif not set(narrowed) <= allowed:
        # THE DECISIVE NEGATIVE, AND IT IS NOT "the sets differ". Allocation is
        # dynamic — the same eight notes take different channels between runs —
        # so `narrowed != baseline` says nothing whatever. What says something
        # is a voice landing OUTSIDE the zone the message asked for: the device
        # cannot have honoured a request it is visibly ignoring.
        outside = sorted(set(narrowed) - allowed)
        print("  **THE MPE CONFIGURATION MESSAGE IS NOT HONOURED.** Voices")
        print(f"  landed on {outside}, outside the {sorted(allowed)} a")
        print(f"  {args.narrow}-member lower zone allows — so the zone did not")
        print("  narrow. THE ECHO IS THE WHOLE OF THE EVIDENCE: a dump does not")
        print("  carry the zone, so the configurations either side can neither")
        print("  confirm nor deny that anything was written. Do not quote them.")
        print("\n  THE HONEST FORM IS THAT THIS FIRMWARE DOES NOT ANSWER IT,")
        print("  never that the device does not implement MPE — it plainly")
        print("  does, it simply does not take the standard message for")
        print("  reconfiguring one. That is the same shape as RPN 0.")
        print("\n  AND IT IS NOT A DEAD CONNECTION: the notes in this very run")
        print("  came back allocated, so the wire, the port and the engine were")
        print("  all working while the message was being ignored.")
    else:
        print(f"  INCONCLUSIVE. Baseline {baseline}, narrowed {narrowed},")
        print(f"  restored {restored}. Every narrowed voice is inside")
        print(f"  {sorted(allowed)} — but so is the whole baseline, so this run")
        print("  could not have told an honoured message from an ignored one.")
        print("  Re-run with a smaller --narrow, or more --notes.")

    print(f"\n  restored spread {restored} against baseline {baseline}: ", end="")
    print("the zone came back." if restored and max(restored) >= max(baseline) - 1
          else "NOT OBVIOUSLY BACK — say so in the report.")

    print("\n  4. AFTER — a second full configuration")
    after, _ = link.full_dump("the confirming dump")
    require_substantive(after, "taken after the writes")
    real = report_dump_diff(before, after)
    if real:
        print("\n     THE CONFIGURATION MOVED, on top of the floor:")
        for line in real:
            print(f"       {line}")
    else:
        print("\n     nothing beyond the floor moved — the zone is not part of")
        print("     the configuration a dump carries, so a dump cannot confirm")
        print("     the restore and the echo above is the only thing that can.")
    return 0


# ══ 4. CC 74 ON THE CONTROL CHANNEL ═══════════════════════════════════════════

def cmd_cc74(link: Both, args) -> int:
    """CC 74 on channel 1 — a dump either side, then a note.

    WHY THIS WAS LEFT ALONE UNTIL NOW. `expression` sends bend and channel
    pressure on channel 1 and deliberately does NOT send CC 74, because channel
    1 is this device's CONTROL channel — the macros, the EQ, the compressor —
    and the published CC list is not exhaustive. An unallocated CC there may be
    an undocumented parameter, and a probe that wrote one would be a write
    nobody asked for. CC 74 is the MPE convention for the Y dimension, confirmed
    by Expressive E's own MPE page, so it is the most likely of all of them to
    mean two things at once.

    SO IT IS TESTED IN TWO PHASES, AND THE ORDER IS THE SAFETY.

      1. With NO NOTE SOUNDING: a full configuration, one CC 74, a full
         configuration, and every field compared. If something moved, it is
         restored and said loudly, and phase 2 does not run.
      2. Only if phase 1 found nothing: with a note sounding, does CC 74 on
         channel 1 reach the member channel the engine allocated — the way bend
         and channel pressure do? That is the useful half. A control surface
         that can send Y down one channel can play this instrument expressively
         without knowing where the voice will land.

    THE VALUE IS 127 ON PURPOSE. A perturbation small enough to be safe is also
    small enough to be invisible in a diff, and the diff is the entire
    measurement. The restore is exact whenever the dump reports ch1 CC 74 at
    all, because then the before-dump IS the original value.
    """
    require_haken(args)
    print("── CC 74 on channel 1 — the control channel " + "─" * 28)
    print("\n  Channel 1 carries the macros, the EQ and the compressor, and the")
    print("  published CC list is NOT exhaustive — so this may be an")
    print("  undocumented parameter rather than the MPE Y dimension. A full")
    print("  configuration either side is the only thing that can tell.\n")
    if not args.yes:
        raise SystemExit("  refusing without --yes. It may write an undocumented "
                         "parameter.")

    preflight(link)

    print("  1. BASELINE — a full configuration")
    before, _ = link.full_dump("the baseline dump")
    require_substantive(before, "taken as the baseline")
    was = before.ch1_cc.get(74)
    print(f"     {before.message_count} messages — {before.preset_name!r}")
    print(f"     ch1 cc74 in the dump: {was if was is not None else 'ABSENT'}\n")

    print(f"  2. THE WRITE — one message, ch1 cc74 = {args.value}, no note "
          "sounding")
    link.require_quiet("the CC 74 write")
    link.drain()
    link.send([0xB0, 74, args.value], f"cc74 = {args.value} on the CONTROL channel")
    replies = link.gather(3.0, 0.8)
    print(f"     {len(replies)} message(s) came back")
    for at, label, raw in replies[:link.limit]:
        print(f"       {label} +{at:6.3f}s  {' '.join(f'{b:02X}' for b in raw)}"
              f"   {_describe(raw)}")
    print()

    print("  3. AFTER — a second full configuration, every field compared")
    after, _ = link.full_dump("the confirming dump")
    require_substantive(after, "taken after the write")
    real = report_dump_diff(before, after)
    print()

    print("  " + "=" * 68)
    if real:
        print("\n  **CC 74 ON CHANNEL 1 WROTE SOMETHING.** On top of the floor:")
        for line in real:
            print(f"    {line}")
        print("\n  THIS IS THE LOUD RESULT. Channel 1 is the control channel and")
        print("  something on it moved that nobody asked to move. Do NOT send")
        print("  CC 74 down channel 1 from anything, and record what moved.")
        now = after.ch1_cc.get(74)
        if was is not None and now != was:
            print(f"\n  ── restoring ch1 cc74 to {was} ──")
            link.require_quiet("the CC 74 restore")
            link.send([0xB0, 74, was], f"cc74 = {was} — RESTORING")
            link.wait(0.5)
            check, _ = link.full_dump("confirming the restore")
            require_substantive(check, "taken to confirm the restore")
            remaining = dump_differences(before, check, volatile=True)
            if remaining:
                print("  NOT FULLY RESTORED. Still differing from the baseline:")
                for line in remaining:
                    print(f"    {line}")
                print("  SAY SO IN THE REPORT.")
            else:
                print("  RESTORED, and confirmed against the baseline dump field")
                print("  by field. That is a real restore and not an inference —")
                print("  the before-dump held the original value.")
        else:
            print("\n  ...AND WHAT MOVED IS NOT ch1 cc74 ITSELF, so the")
            print("  before-dump does not hold the value to put back. NOTHING")
            print("  WAS RESTORED. Record exactly what is listed above.")
        print("\n  Phase 2 is NOT run — it would send CC 74 again.")
        return 4

    print("\n  **CC 74 ON CHANNEL 1 WRITES NOTHING THIS DUMP CARRIES.** Two")
    print("  configurations either side, every field compared, nothing beyond")
    print("  the floor. That is not the same as \"it does nothing\" — a dump")
    print("  reaches the values, the ten pokes, the matrix and both texts, and")
    print("  anything outside all of those would be invisible here.\n")

    print("  4. AND NOW WITH A NOTE SOUNDING — does it reach the voice?")
    link.require_quiet("the expression phase")
    link.drain()
    try:
        link.send([0x90, 60, args.velocity], "note on 60")
        link.wait(0.45)
        link.send([0xB0, 74, args.value], f"cc74 = {args.value} on channel 1")
        link.wait(0.5)
        link.send([0xB0, 74, 64], "cc74 = 64 — back to the slide centre")
        link.wait(0.3)
    finally:
        link.send([0x80, 60, 0], "note off 60")
        link.send([0xB0, 123, 0], "all notes off — housekeeping")
        link.wait(0.6)

    voices = sorted({raw[0] & 0x0F for _at, label, raw in link.heard
                     if label == "haken" and (raw[0] & 0xF0) == 0x90
                     and len(raw) > 2 and raw[2] and raw[1] == 60})
    print()
    if not voices:
        print("  the note never started, so this phase says nothing. Run `notes`.")
        return 0
    channel = voices[0]
    slides = [raw[2] for _at, label, raw in link.heard
              if label == "haken" and raw[0] == (0xB0 | channel)
              and len(raw) > 2 and raw[1] == 74]
    print(f"  the voice landed on channel {channel + 1}")
    print(f"  cc74 echoed there: {slides}")
    if len(set(slides)) > 1:
        print("\n  **CHANNEL-1 CC 74 REACHES THE ALLOCATED VOICE.** It moved off")
        print("  the 64 the note-on echo stated, so Y can be sent down one")
        print("  channel exactly as bend and channel pressure can — and this")
        print("  instrument is playable in all three dimensions by something")
        print("  that cannot know in advance where the engine will put the voice.")
    else:
        print("\n  CC 74 did not move on the member channel. Either it does not")
        print("  follow the voice, or it is applied without being reported —")
        print("  and NOTHING ON THIS WIRE DISTINGUISHES THOSE. Bend and channel")
        print("  pressure both echo, so the silence is at least asymmetric.")
    return 0


def cmd_bendhear(link: Both, args) -> int:
    """Does the reported bend range SOUND? The one question the echo cannot ask.

    `bendpoke` established that the engine reads a channel-1 bend at
    `max(0.5, (id40 - 95) / 2)` semitones and REPORTS the member channel at
    +/-48 — nine values, every predicted echo matching the measured one, three
    of them predicted before they were sent. That is a law about what the
    device SAYS. It is not a law about what comes out of the speakers, and
    nothing on the wire can close that gap: an engine that reported a
    sixteen-semitone bend and sounded a six-semitone one would produce byte-for
    -byte identical traffic.

    IT IS AN A/B, AND THAT IS THE WHOLE DESIGN. "Did that rise sixteen
    semitones?" is a question almost nobody can answer from a single sweep —
    it asks for absolute interval judgement on a synthesised glide. "Did the
    second sweep go much further than the first?" is a question anyone can
    answer, and it is the same question: id40=107 is +/-6 semitones and
    id40=127 is +/-16, so the second must travel nearly three times as far. A
    listener who hears no difference has falsified the law; a listener who
    hears a large one has confirmed the part the wire could not.

    THE SAME NOTE, THE SAME VELOCITY, THE SAME GESTURE, TWICE. Only id40
    changes between them, and it is dump-confirmed each time before the sweep
    is believed — an ignored poke and an inaudible one are the same silence.

    IT RESTORES id40, and `BendRange` sits under `PresEnc`, so the write is
    provisional until a recall anyway. The restore is exact rather than
    inferred because a dump states the original.
    """
    require_haken(args)
    print("── does the bend range SOUND? " + "─" * 42)
    print("\n  YOU HAVE TO LISTEN TO THIS ONE. Two identical sweeps, the only")
    print("  difference being stream-20 id40 BendRange:")
    print("     first   id40 = as the preset ships")
    print("     second  id40 = 127, which the echo says is +/-16 semitones")
    print("\n  Do not try to name the interval. The question is only whether the")
    print("  SECOND sweep travels much further than the first.\n")
    if not args.yes:
        raise SystemExit("  refusing without --yes. It writes stream 20 id 40.")

    preflight(link)

    before, _ = link.full_dump("the baseline dump")
    require_substantive(before, "taken as the baseline")
    original = before.matrix.get(int(haken.Mat.BEND_RANGE))
    print(f"  preset {before.preset_name!r}, id40 = {original}")
    if original is None:
        print("\n  THE DUMP DOES NOT STATE id40 — nothing written, nothing to "
              "put back.")
        return 3

    def sweep(label: str) -> None:
        """One note, held, bent slowly all the way up, released."""
        print(f"\n  >>> LISTEN — {label}")
        link.send([0x90, 60, args.velocity], "note on, middle C")
        link.wait(0.8)
        for step in range(33):                    # ~2s, centre -> full up
            value = 8192 + int(step * 8191 / 32)
            link.send([0xE0, value & 0x7F, value >> 7], "" if step else "bend up")
            link.wait(0.06)
        link.wait(0.9)                               # hold at the top
        link.send([0xE0, 0x00, 0x40], "bend back to centre")
        link.wait(0.5)
        link.send([0x80, 60, 0], "note off")
        link.send([0xB0, 123, 0], "all notes off")
        link.wait(0.6)

    try:
        sweep(f"FIRST sweep — id40 = {original}")
        link.wait(1.2)

        print("\n  poking id40 = 127...")
        link.require_quiet("the id40 = 127 poke")
        for message in haken.mat_poke(haken.Mat.BEND_RANGE, 127):
            link.send_msg(message, "stream 20 poke id40 = 127")
        link.wait(0.4)
        check, _ = link.full_dump("confirming the poke landed")
        landed = check.matrix.get(int(haken.Mat.BEND_RANGE))
        print(f"     dump says id40 = {landed}")
        if landed != 127:
            print("  THE POKE DID NOT LAND, so the second sweep would prove")
            print("  nothing. Stopping rather than playing a note that cannot")
            print("  answer the question.")
            return 3

        sweep("SECOND sweep — id40 = 127, should be +/-16 semitones")
    finally:
        print(f"\n  restoring id40 = {original}...")
        for message in haken.mat_poke(haken.Mat.BEND_RANGE, original):
            link.send_msg(message, f"stream 20 poke id40 = {original}")
        link.wait(0.4)
        after, _ = link.full_dump("confirming the restore")
        now = after.matrix.get(int(haken.Mat.BEND_RANGE))
        print(f"     dump says id40 = {now}  "
              f"{'RESTORED' if now == original else '*** NOT RESTORED ***'}")

    print("\n  ── the question ──")
    print("  Did the SECOND sweep rise much further than the first?")
    print("     yes  -> the reported range is the SOUNDING range, and the law")
    print("             holds in the only place the wire could not reach.")
    print("     no   -> the engine reports a range it does not play, which is")
    print("             a bigger finding than the law was.")
    return 0


def cmd_sysex(link: Both, args) -> int:
    """Ask the four standard sysex questions, and report each one separately.

    **THE EXPECTATION IS SILENCE, AND THE VALUE IS IN THE WORDING.** Two things
    already say so and neither is a measurement of this: the Osmose answers no
    discovery message at all — not Haken's editor handshake, not MIDI 1.0's
    Identity Request against both ports and all 128 device ids — and
    `HakenMidi.h`:110 says sysex in this protocol is for *"old Preset files:
    now use sData"*. So a negative here is the likely outcome and is worth
    having only if it is stated at the right width.

    Each inquiry gets its own verdict, because a run that lumped them together
    could not tell "this device implements none of these" from "the one I care
    about went unanswered". That is the same fault this file's own `listen`
    had until 2026-08-03: its METHOD covered sysex from the day it was written
    and its VERDICT tested `>= 0xF8`, so ninety seconds of evidence about
    sysex was collected and never reported. **A probe's method and its verdict
    are two different scopes, and a negative is only as wide as the narrower
    of them.**

    And the bound on every verdict here is `did not answer within N seconds`,
    never `does not implement`. Those are the same bytes — silence — and the
    only things that separate them are a version stamp and a `tx:` echo, so
    the honest form is about THIS FIRMWARE declining to answer.
    """
    dev = args.device_id
    inquiries = [
        ([0xF0, 0x7E, dev, 0x06, 0x01, 0xF7], "Identity Request",
         ("the CONTROL: already answered NO on both ports and all 128 ids "
          "(probe_identity.py, archived), so a reply here would overturn a "
          "written result")),
        ([0xF0, 0x7E, dev, 0x08, 0x00, 0x00, 0xF7], "Bulk Tuning Dump Request",
         ("tuning program 0. The header's `curGloToFlash` takes a 'tuning "
          "Map', so this instrument HAS one — whether it speaks MTS about it "
          "is the question")),
        ([0xF0, 0x7E, dev, 0x08, 0x03, 0x00, 0x00, 0xF7], "Tuning Dump Request",
         "bank 0, program 0 — the scale/octave half of the same standard"),
        ([0xF0, 0x7E, dev, 0x03, 0x00, 0x00, 0xF7], "Sample Dump Request",
         ("sample 0. No sampler is known to be in here; this is the cheap "
          "elimination")),
    ]

    print(f"\nSENDING ON: {link.out_name}")
    if args.to != "haken":
        print("  NOTE: the play port has been MEASURED not to take MIDI in — "
              "four notes\n        at two velocities, with somebody listening, "
              "produced silence and\n        nothing on either port. "
              "`--to haken` is where the engine listens.")
    print(f"  device id {dev:#04x}"
          f"{'  (all-call)' if dev == 0x7F else ''}, "
          f"{args.window:.0f}s of listening after each\n")

    results = []
    for message, name, why in inquiries:
        link.require_quiet(name)
        link.drain()
        print(f"  {name}")
        link.send(message, why)
        replies = link.gather(args.window, quiet=0.4)
        # A SYSEX REPLY, NOT ANY REPLY. The Haken port volunteers `ch16 cc111`
        # every ~10 s unprompted, so "did anything arrive" is satisfied by the
        # heartbeat and would report an answer for every question asked.
        sysex = [r for r in replies if r[2] and r[2][0] == 0xF0]
        other = len(replies) - len(sysex)
        for _at, port, raw in sysex:
            print(f"    <- {port}: {' '.join(f'{b:02X}' for b in raw)}")
        # NAME THE OTHER TRAFFIC — it is the LIVENESS CONTROL and not noise.
        # Every verdict here is a silence, and a silence from a port that was
        # never delivering is worth nothing. The Haken port volunteers
        # `ch16 cc111` about every 10 s, so a window that caught one is a
        # window that was demonstrably working. Printing a bare count made the
        # one observation that qualifies the whole run unreadable.
        for _at, port, raw in replies:
            if raw and raw[0] != 0xF0:
                kind = (f"ch{(raw[0] & 0x0F) + 1} cc {raw[1]}"
                        if (raw[0] & 0xF0) == 0xB0 and len(raw) > 1
                        else f"status {raw[0]:#04x}")
                print(f"    ·  {port}: {kind}   (liveness — not an answer)")
        print(f"    {len(sysex)} sysex, {other} other message(s) in "
              f"{args.window:.0f}s\n")
        results.append((name, len(sysex), other))

    print("─" * 72)
    answered = [n for n, s, _ in results if s]
    for name, sysex, other in results:
        verdict = (f"ANSWERED with {sysex} sysex" if sysex else
                   f"no sysex within {args.window:.0f}s"
                   f"{f' ({other} other)' if other else ''}")
        print(f"  {name:<28} {verdict}")
    print("─" * 72)
    if answered:
        print("\n  THIS OVERTURNS A WRITTEN RESULT. Capture it and re-read the "
              "identity\n  and discovery entries in CLAUDE.md before anything "
              "is built on them.")
        return 0
    live = sum(o for _n, _s, o in results)
    print(f"\n  None of the four was answered within {args.window:.0f}s, "
          "on this firmware,\n  with both ports open and nothing ignored. "
          "That is a statement about\n  THIS FIRMWARE declining to answer and "
          "NOT about what it implements —\n  ignored and unimplemented are the "
          "same bytes.\n\n  It is also not a statement about whether the "
          "instrument ever VOLUNTEERS\n  a sysex, which is the question the "
          "ring exists to answer and which no\n  amount of asking can settle.")
    if live:
        print(f"\n  THE LISTENER WAS LIVE: {live} non-sysex message(s) arrived "
              "during these\n  windows, so the silence above is the "
              "instrument's and not a dead port.")
    else:
        print("\n  NOTHING AT ALL ARRIVED, not even the Haken port's ~10s "
              "`ch16 cc111`\n  heartbeat — so this run cannot tell a refusal "
              "from a port that was\n  never delivering. Re-run with a longer "
              "--window before believing it.")
    return 0


COMMANDS = {"sysex": cmd_sysex,
            "listen": cmd_listen, "notes": cmd_notes, "sustain": cmd_sustain,
            "bendhear": cmd_bendhear,
            "expression": cmd_expression, "bendrange": cmd_bendrange,
            "bendpoke": cmd_bendpoke, "bank": cmd_bank, "mpe": cmd_mpe,
            "cc74": cmd_cc74}

#: The subcommands that take configuration dumps or move the instrument. They
#: hold SCAN_LOCK for the run so the panel's idle poll holds off — two clients
#: interleaving requests corrupts both captures.
NEEDS_LOCK = frozenset({"bendrange", "bendpoke", "bank", "mpe", "cc74",
                        # `sysex` neither dumps nor moves anything, and takes
                        # the lock anyway: it judges on SILENCE, so the panel's
                        # idle poll answering in the window is the one thing
                        # that could turn a real negative into a wrong positive.
                        "sysex"})


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=sorted(COMMANDS))
    parser.add_argument("--to", choices=["play", "haken"], default="play",
                        help="which port to SEND on (default: play — the whole "
                             "point. Both are always listened to)")
    parser.add_argument("--seconds", type=float, default=30.0,
                        help="listen: how long (default 30)")
    parser.add_argument("--velocity", type=int, default=127,
                        help="notes/sustain: how hard (default 127 — the "
                             "loudest legal value, so that a silent result "
                             "cannot be a patch that just did not sound)")
    parser.add_argument("--semitones", type=int, nargs="+", default=[12, 24, 48],
                        help="bendrange: the settings to measure the echo at "
                             "(default 12 24 48 — THREE, because two points "
                             "always fit a line and three say whether the line "
                             "is real)")
    parser.add_argument("--restore", type=int, default=None,
                        help="bendrange: the semitone count to put back, if the "
                             "measurements cannot infer it")
    parser.add_argument("--bendrange-values", type=int, nargs="+",
                        default=[12, 48], dest="bendrange_values",
                        help="bendpoke: the stream-20 id40 values to measure "
                             "the echo at (default 12 48)")
    parser.add_argument("--narrow", type=int, default=4,
                        help="mpe: how many member channels to narrow the zone "
                             "to (default 4)")
    parser.add_argument("--members", type=int, default=15,
                        help="mpe: how many to put it BACK to (default 15 — a "
                             "belief, not a reading; the engine has been seen "
                             "allocating onto channel 16)")
    parser.add_argument("--notes", type=int, default=8,
                        help="mpe: how many notes to play per layout probe "
                             "(default 8)")
    parser.add_argument("--device-id", type=lambda v: int(v, 0), default=0x7F,
                        dest="device_id",
                        help="sysex: the universal device id (default 0x7F, "
                             "the all-call — the now-archived probe_identity.py "
                             "already walked all 128 for the Identity Request "
                             "alone)")
    parser.add_argument("--window", type=float, default=3.0,
                        help="sysex: seconds to listen after each inquiry "
                             "(default 3)")
    parser.add_argument("--value", type=int, default=127,
                        help="cc74: what to send (default 127 — a perturbation "
                             "small enough to be safe is small enough to be "
                             "invisible in the diff, and the diff is the whole "
                             "measurement)")
    parser.add_argument("--show", type=int, default=12,
                        help="how many replies to print per port (default 12)")
    parser.add_argument("--yes", action="store_true",
                        help="bendrange/bank/mpe/cc74: required, because they "
                             "write")
    args = parser.parse_args()

    link = Both(args.to)
    link.limit = args.show

    # THE LOCK IS TAKEN AROUND ANYTHING THAT DUMPS OR MOVES. The panel's idle
    # poll asks for ~605 messages every ten seconds and `engine._may_poll`
    # honours this file; two clients interleaving requests corrupts both
    # captures, and a leftover dump landing in a measurement window is
    # indistinguishable from an answer.
    lock = args.command in NEEDS_LOCK
    if lock:
        if SCAN_LOCK.exists():
            raise SystemExit(
                f"{SCAN_LOCK} exists — something else is driving the Osmose.\n"
                "  Remove it if that is stale.")
        SCAN_LOCK.write_text(f"{os.getpid()}\n")
        print(f"  lock: {SCAN_LOCK} held\n")
    try:
        return COMMANDS[args.command](link, args)
    finally:
        if lock:
            SCAN_LOCK.unlink(missing_ok=True)
        print(f"\n  {link.sent} messages sent in total.")


if __name__ == "__main__":
    raise SystemExit(main())
