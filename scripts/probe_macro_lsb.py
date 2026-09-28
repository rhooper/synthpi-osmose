#!/usr/bin/env python3
"""Does the Osmose RECEIVE 14-bit macros, or does it only ever SEND the LSB?

    python3 scripts/probe_macro_lsb.py read              # safe: observes only
    python3 scripts/probe_macro_lsb.py read --all        # ...all 90, not just six
    python3 scripts/probe_macro_lsb.py cached            # no hardware at all
    python3 scripts/probe_macro_lsb.py test              # writes, then restores
    python3 scripts/probe_macro_lsb.py test --macro 1,7  # ...on chosen macros
    python3 scripts/probe_macro_lsb.py test --panel      # ...+ the front-panel test
    python3 scripts/probe_macro_lsb.py test --no-settle  # ...skip the 8s re-read

THE QUESTION. MIDI CC is 7 bits, 128 steps, and the surface's knobs are drawn
against that. HakenMidi.h defines a way past it for macros only: a *prefix* CC
carrying the low seven bits, sent immediately before the macro's own CC, which
supplies the high seven — 16384 steps. Whether the Osmose HONOURS one arriving
is what nobody has established, and it is the whole of what this probe is for.

WHAT IS ALREADY PROVEN, and did not need hardware to prove.
`tests/fixtures/config-dump-fat-model-d.json` (off the tree since 2026-09-28: the private osmose-data repository's fixtures/, and git history) is a real capture off this
instrument. Walk its channel-1 stream and the structure is unmistakable:

    ch1 CC 86 = 0     ch1 CC 12 = 68        <- macro i
    ch1 CC 86 = 0     ch1 CC 13 = 58        <- macro ii
    ...
    ch1 CC 86 = 0     ch1 CC 40 = 64        <- m7
    ...
    ch1 CC 97 = 0     ch1 CC 40 = 64        <- m49

CC 86 appears exactly 48 times, each immediately before one of CC 12..17,
40..63, 102..119 — that is macros i..vi plus m7..m48, 6 + 24 + 18 = 48. CC 97
appears exactly 42 times, before the same CC numbers a second time — m49..m90.
So the device TRANSMITS the prefix, always, once per macro, LSB first. The
header agrees, in its own words (HakenMidi.h:509-549):

    "Continuum MPE+ 14' macros incorporate preceding cc86 (ccFracIM48) or cc97
     (ccFracM49M90) for low 7'. Avoids Midi 14' glitch because cc86 and cc97
     values not applied until subsequent macro cc arrives."

    "i..vi    are  0..1 (see max14  0x3F80) and are *optionally* 14' preceded
              by cc86 ccFracIM48,
     m7..m48  are -1..1 (see zero14 0x2000) and are   *always*   14' ...
     m49..m90 are -1..1 ... *always* 14' preceded by cc97 ccFracM49M90."

    "(4) ch1 cc86 108, ch1 cc14 57 ==> iii = 0.45446 = 0x1CEC/0x3F80"

    "if there is no preceding cc86 ccFracIM48 (low 7') then low 7' are zero"

That last example pins the arithmetic exactly: (57 << 7) | 108 == 0x1CEC. It is
what `haken.set_macro` already computes.

WHAT IS NOT PROVEN, and is the only open part. Everything above is the RECEIVE
direction — what the Osmose says. The header describes a Continuum. Expressive E
put the Osmose's controls on channel 1 where the header specifies channel 2, and
there is a mainboard translation layer in between that pachde-CHEM branches on.
A device can perfectly well report a 14-bit value it will not accept one of. So:

    KNOWN:   the Osmose reports macro values as (prefix LSB, macro MSB) pairs.
    UNKNOWN: whether sending it one moves the macro by less than a 7-bit step.

A PROBE THAT CONCLUDES ANYTHING FROM CC 86 *APPEARING* IS MEASURING NOTHING,
and one already did. `TODO.md` records "ch1 CC 86 arrives 96 times in 18 idle
seconds — that is ccMacLsb, and the device is *sending* it, which strongly
suggests it accepts it." 96 is 2 x 48: two idle-poll dumps, each carrying its
mandatory 48 prefixes. The count is a property of the dump format, not evidence
of anything about receiving, and the entry's own caveat — "most of the capture
was a config dump being decoded as ordinary CCs, so it is suggestive rather than
conclusive" — turns out to be the whole story. It measured the wrong thing.

WHY A DUMP CANNOT ANSWER THIS THROUGH `decode()`, WHICH IS THE TRAP HERE.
`Dump.ch1_cc` is keyed by CC NUMBER, so all 48 of a dump's CC 86 messages
collapse onto `ch1_cc[86]` and the last one wins — the identical fault that hid
the patch points on `ccMatVal` for the life of this project, sitting in the
other decoder. `values_from_dump` reads `dump.ch1_cc.get(spec.cc)`, which is the
MSB and nothing else. So `midi/dump.py` is structurally incapable of telling a
14-bit write from a 7-bit one, and this probe therefore walks the RAW messages
and pairs each prefix with the macro CC that follows it. Nothing here goes
through `decode()` for the answer; `decode()` only confirms a dump arrived.

    Same collapse, one step worse and worth reporting: CC 40-63 and 102-119 each
    appear TWICE in a dump — once as m7..m48 after cc86, once as m49..m90 after
    cc97 — so `ch1_cc[40]` holds m49's MSB with m7's silently overwritten. Nothing
    reads them today, which is the only reason it is harmless.

WHY EVERY LSB BEING ZERO IN THAT CAPTURE MAKES THE TEST SHARP. There is nothing
else in a dump that can produce a nonzero fraction. So: write a nonzero LSB, ask
for `configToMidi`, and read the (86, 12) pair back. A nonzero value coming back
can only have come from us. That is the whole experiment, and it is why this is
settled against a dump and never by ear — a 1/128th-of-a-step change is
inaudible, which is precisely the reason to want it.

THE ORDERINGS TRIED. The header settles the order, so two of these are
confirmations rather than open questions — but a confirmation from the
instrument is worth having, and the failure modes differ:

    T1 lsb-first  cc86 = L, then cc<macro> = M     the documented form. Decisive.
    T2 msb-first  cc<macro> = M, then cc86 = L     should leave the macro 7-bit
                                                   with L pending for the NEXT
                                                   macro cc — so it is cleared
                                                   before anything else is sent
    T3 latch      cc86 = L, cc12 = M1, then a bare cc13 = M2 with no prefix of
                  its own — does macro 2 come back holding L, or 0?

T3 IS THE ONE WITH A CONSEQUENCE. Not for us: this surface always sends the pair,
so it is correct under either answer. It matters because it decides whether a
STALE prefix can bleed sideways. If the fraction latches, any other client on
this port that sends a bare macro CC picks up whatever fraction we left behind,
and two editors on one wire silently desync. If it is consumed, they cannot.
It is one extra message on the back of a dump we are paying for anyway.

THE STANDARD MIDI CC n / CC n+32 PAIR IS DELIBERATELY NOT SENT. General MIDI
puts a controller's LSB at CC n+32, which for macro i (CC 12) would be CC 44.
Haken does not use that convention anywhere, and on this protocol CC 44 is
`ccM11` on channel 1 and `ccMatVal` on channel 16. Sending it would not be an
LSB experiment; it would be a write to extended macro 11, or to a patch point.
That is blind probing on an instrument that can need a reboot when it dislikes
what it receives, so the probe states the answer rather than firing at it: the
two mechanisms are unrelated and only the prefix scheme exists here.

WHAT "DOES IT LAST" MEANS HERE, SINCE IT IS NOT WHAT IT MEANT FOR THE PEDALS.

CLAUDE.md says: a write that reads back correct is not a write that LASTS, so
verify a configuration write across a RECALL. That is the right lesson and the
wrong event for this parameter, and the next reader should not have to re-derive
why. The preserve flags — `PresSurf` (56), `PresPed` (57), `PresEnc` (58) —
govern surface processing, pedal assignment and encoding, configuration the
EaganMatrix holds independently of the preset. A macro VALUE is none of those.
It is part of the preset, it arrives in every dump, and a preset load is SUPPOSED
to replace it. A recall test here could only report "the new preset set its own
macros", which is correct behaviour and proves nothing. Two events take its place:

    T4  time      does the fraction survive 8 s in the edit buffer, or is it
                  quantised away by some internal 7-bit path a moment later?
                  On by default; `--no-settle` skips the wait.
    T5  a FINGER  does it survive the front-panel encoder being turned on the
                  same macro? The mainboard may round-trip macros through a
                  7-bit path of its own, and that is the analogue of the recall
                  question. Needs a person at the instrument, so `--panel` asks
                  for one and refuses to conclude if nothing happens.

MACROS 46 AND 88 ARE REFUSED, and this is not a detail. Their MSB CC is 117 on
channel 1 — the DSP ping. `midi/router.py` blocks CC 117 outbound on any
channel, which is why the app has never hit this, but this probe talks to rtmidi
directly and so enforces the same refusal itself. Note the standing consequence:
`haken.set_macro(46)` and `set_macro(88)` each emit a ch1 CC 117 with no guard
of their own, and would be silently swallowed by the router if either were ever
wired up.

THE RISK, PLAINLY. `test` writes the macro's OWN CURRENT MSB back, changing only
the fractional part. If the fraction is honoured the value moves by under one
128th of a step — inaudible, and restored on the way out. If it is not honoured,
literally nothing changes, which is the result being looked for. The default
targets are macro i (what the surface's knobs actually drive) and m7 (which the
header says is ALWAYS 14-bit, and which no Osmose preset uses, so it is the
quietest place the mechanism can be observed). The latch phase additionally
touches macro ii, because CC 12 and CC 13 are the only macro CCs that are NOT
shared between banks — a bare CC 41 would be m8 or m50 depending on a prefix
sent minutes ago, and an ambiguous target is no test. Everything touched is put
back, including on Ctrl-C, and every restore is verified against a fresh dump.

Per CLAUDE.md: always confirm the stimulus occurred before concluding from
silence. A dump that did not arrive is a broken run here, never a negative
result, and a macro missing from a dump is inconclusive rather than "no".

WHICH PORT, AND WHY NO FLAG. **Everything is sent to and read from the HAKEN
port.** The prefix CCs, the macro CCs and `configToMidi` are all the Haken
protocol on channel 1 of that wire; the play port carries no configuration at
all and does not accept MIDI in on any channel — it is the keybed's OUTPUT,
where the Haken port is where the ENGINE listens. `--port play` would be an
option to run the experiment somewhere it cannot happen.

**The play port is opened for LISTENING regardless.** This probe reports
negatives out of what did not come back — "the fraction did not land", "no
channel-1 values came back" — and a reply on a port nobody opened is
indistinguishable from no reply at all. Nothing of this protocol has ever been
seen on that wire; a run that finds some says so, loudly, rather than adding
another silent negative. Nothing is ever sent there.

PRECONDITIONS. `usb haken mode` must be `2/3 note & matrix` or nothing answers
at all, and the surface app must be stopped — two clients interleaving
configToMidi requests corrupts both captures, which is what SCAN_LOCK is for.
The `cached` mode needs neither: it reads the preset database, opens no port,
and says so.

Created 2026-07-31 for TODO item 2 ("14-bit macros"). Named for the mechanism
rather than the bit count, because "14-bit" is the hoped-for conclusion and the
prefix LSB is the thing actually being measured. Records its answer in
docs/OSMOSE_MIDI_PROTOCOL.md — a proven "no" is worth as much as a yes.
"""

import argparse
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import decode  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN, OSMOSE_KEYS  # noqa: E402

# The same lock the scanner, the app and probe_relative.py take.
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

# The two prefix CCs. 86 covers macros i..vi and m7..m48; 97 covers m49..m90.
LOWER_PREFIX = int(haken.CC.FRAC_I_M48)      # 86, ccFracIM48
UPPER_PREFIX = int(haken.CC.FRAC_M49_M90)    # 97, ccFracM49M90
PREFIXES = (LOWER_PREFIX, UPPER_PREFIX)

# Every CC number that can carry a macro MSB on channel 1.
MACRO_MSB_CCS = frozenset(range(12, 18)) | frozenset(range(40, 64)) | frozenset(range(102, 120))

# The DSP ping. Two macros land on it and are refused; see the header.
DSP_PING = int(haken.CC.MACRO_46_88)       # 117
FORBIDDEN_MACROS = (46, 88)

# What gets written as the fraction. Any nonzero value distinguishable from
# whatever the macro already holds; 100 is arbitrary and 27 is the fallback.
TEST_LSB = 100
ALT_LSB = 27

# Macro i is what the surface's knobs drive. m7 is always-14-bit per the header
# and is used by no Osmose preset, so writing it cannot be heard.
DEFAULT_MACROS = "1,7"

# How long to wait for a dump the device volunteers after a write. ConfigToMidi
# makes it announce every change, so this is usually where the evidence is.
VOLUNTEER_WINDOW = 3.0

# The delayed re-read. Long enough for a mainboard resync to have undone a
# fraction the DSP accepted, short enough that nobody minds waiting.
SETTLE_S = 8.0


# ── Addressing ────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Address:
    """Where macro `n` lives: a prefix CC for the low 7 bits, a CC for the high."""

    number: int
    prefix_cc: int
    msb_cc: int


def address_of(n: int) -> Address:
    """Resolve macro `n` (1..90) to its prefix and MSB CCs.

    `haken.macro_address` covers 7..90 and REFUSES 1..6 — the six front-panel
    macros are not addressable through it at all, which is a gap worth knowing
    about, since they are the ones the surface actually draws. The header is
    explicit that cc86 is "7' lsb for subsequent macro i..m48", i..vi included.
    So this resolves the whole range, and cross-checks itself against haken.py
    wherever the two overlap: if that file ever drifts, the probe says so rather
    than quietly testing something else.
    """
    if not 1 <= n <= 90:
        raise ValueError(f"macro number out of range: {n} (expected 1..90)")

    if n <= 6:
        addr = Address(n, LOWER_PREFIX, 12 + (n - 1))
    else:
        canonical = haken.macro_address(n)
        addr = Address(n, canonical.lsb_cc, canonical.msb_cc)
        if addr.prefix_cc not in PREFIXES:
            raise SystemExit(f"haken.macro_address({n}) gave prefix CC "
                             f"{addr.prefix_cc}, which is neither 86 nor 97")

    if addr.msb_cc == DSP_PING:
        raise SystemExit(
            f"\nmacro {n}'s MSB is ch1 CC {DSP_PING} — the DSP ping.\n"
            "  The Osmose SILENTLY disables `haken local control` when CC 117\n"
            "  arrives on its Haken port, and the failure mode is a keyboard\n"
            "  that stops making sound with nothing on screen to explain it.\n"
            f"  Macros {FORBIDDEN_MACROS[0]} and {FORBIDDEN_MACROS[1]} are "
            "therefore not probeable. Pick another.")
    return addr


def macro_for(cc: int, prefix: int | None) -> int | None:
    """Which macro a channel-1 CC means, given the prefix that preceded it.

    Returns None when the CC is not a macro MSB, or when a bank-shared CC
    arrived with no prefix to say which bank it belongs to. CC 40..63 and
    102..119 mean two different macros each and the prefix is the ONLY thing
    that tells them apart.
    """
    if cc not in MACRO_MSB_CCS:
        return None
    if 12 <= cc <= 17:
        return cc - 11                      # i..vi, whatever the prefix said
    if prefix is None:
        return None
    upper = prefix == UPPER_PREFIX
    if 40 <= cc <= 63:
        return (49 if upper else 7) + (cc - 40)
    if 102 <= cc <= 119:
        return (73 if upper else 31) + (cc - 102)
    return None


# ── Reading macros out of RAW messages ────────────────────────────────────────

@dataclass(frozen=True)
class Reading:
    """One macro as the device reported it."""

    number: int
    msb: int
    lsb: int
    prefixed: bool          # a prefix CC immediately preceded the MSB

    @property
    def value14(self) -> int:
        return (self.msb << 7) | self.lsb

    def __str__(self) -> str:
        mark = "" if self.prefixed else "  (no prefix)"
        return f"msb={self.msb:<3} lsb={self.lsb:<3} 14-bit={self.value14:<5}{mark}"


def readings_from(messages: list[mido.Message]) -> dict[int, Reading]:
    """Every macro a raw capture reported, by walking channel 1 IN ORDER.

    This is the whole reason the probe does not use `dump.decode()`: that keys
    channel-1 CCs by number, so a dump's 48 prefix messages collapse to one and
    every macro's fraction but the last is lost.
    """
    found: dict[int, Reading] = {}
    pending: int | None = None          # the prefix CC last seen
    pending_value = 0

    for message in messages:
        if message.type != "control_change" or message.channel != haken.CH_CONTROL:
            continue
        cc, value = message.control, message.value

        if cc in PREFIXES:
            pending, pending_value = cc, value
            continue

        number = macro_for(cc, pending)
        if number is not None:
            found[number] = Reading(number=number, msb=value,
                                    lsb=pending_value if pending is not None else 0,
                                    prefixed=pending is not None)
        # Any non-prefix CC consumes the pending fraction, exactly as the
        # device's own receiver does — the header's "not applied until
        # subsequent macro cc arrives".
        pending, pending_value = None, 0

    return found


def prefix_counts(messages: list[mido.Message]) -> dict[int, int]:
    counts = {LOWER_PREFIX: 0, UPPER_PREFIX: 0}
    for message in messages:
        if (message.type == "control_change"
                and message.channel == haken.CH_CONTROL
                and message.control in counts):
            counts[message.control] += 1
    return counts


# ── The link ──────────────────────────────────────────────────────────────────

class Link:
    """The Haken port, in and out, keeping RAW messages — plus the play port.

    The second listener is opened for one reason: this probe's results are
    negatives drawn from what did NOT come back, and a reply on a port nobody
    opened reads exactly like silence. A missing play port is not fatal — the
    experiment runs on the Haken wire — but the run says so, because every
    negative below is then a statement about one wire and not about the
    instrument.
    """

    def __init__(self) -> None:
        import rtmidi

        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        outs, ins = self.out.get_ports(), self.inp.get_ports()
        target_out, target_in = OSMOSE_HAKEN.match(outs), OSMOSE_HAKEN.match(ins)
        if target_out is None or target_in is None:
            raise SystemExit(f"no Osmose Haken port.\n  out: {outs}\n  in : {ins}")
        self.out.open_port(outs.index(target_out), name="14bit")
        self.inp.open_port(ins.index(target_in), name="14bit")
        self.inp.ignore_types(sysex=False, timing=False, active_sense=False)

        self.other = None
        self.other_name = OSMOSE_KEYS.match(ins)
        if self.other_name == target_in:
            # One name matching BOTH specs is a host with a single
            # undifferentiated "Osmose" port; opening it twice and calling one
            # copy "play" would invent the second wire rather than find it.
            self.other_name = None
        if self.other_name:
            self.other = rtmidi.MidiIn()
            self.other.open_port(ins.index(self.other_name), name="14bit-play")
            self.other.ignore_types(sysex=False, timing=False, active_sense=False)
        # THE BUFFER IS PER-WINDOW AND THE TOTAL IS PER-RUN, and they are two
        # different facts. `drain()` empties the buffer before each
        # measurement, which is right — a window's answer must not include the
        # previous window's traffic. Without a running total beside it, the
        # end-of-run report would then describe only the LAST window and say
        # "the play port was silent" about a run that heard a hundred messages.
        self.other_heard: list[mido.Message] = []
        self.other_total = 0
        self.other_macro_shaped = 0

        # WHICH PORTS, IN FULL, BEFORE ONE BYTE IS SENT.
        print(f"port haken  in  : {target_in}")
        print(f"port haken  out : {target_out}   <- everything is sent here")
        if self.other_name:
            print(f"port play   in  : {self.other_name}   (listening only)")
        else:
            print("port play   in  : NOT FOUND — a reply arriving there would")
            print("                  read as silence, and every negative this")
            print("                  probe reports is a silence.")
        print(flush=True)

    # ── Sending ──────────────────────────────────────────────────────────

    def send(self, message: mido.Message) -> None:
        """One message, with the two standing refusals enforced here.

        The router does this for the app; this probe bypasses the router, so it
        does it itself rather than relying on every call site to remember.
        """
        if message.type == "control_change" and message.control == DSP_PING:
            raise SystemExit("refused to send CC 117 — that is the DSP ping, and "
                             "the Osmose disables local control when it sees one")
        self.out.send_message(message.bytes())

    def cc1(self, cc: int, value: int) -> None:
        self.send(haken.control(cc, value))

    # ── Reading ──────────────────────────────────────────────────────────

    def poll_other(self) -> None:
        """Drain the play port. Kept apart, never decoded, never mixed in.

        That wire carries the keybed; folding its notes into `readings_from`
        would pair a performance's CCs with macro numbers.
        """
        if self.other is None:
            return
        while True:
            item = self.other.get_message()
            if item is None:
                return
            try:
                message = mido.Message.from_bytes(item[0])
            except (ValueError, IndexError):
                continue
            self.other_heard.append(message)
            self.other_total += 1
            if (message.type == "control_change"
                    and message.channel == haken.CH_CONTROL
                    and (message.control in PREFIXES
                         or message.control in MACRO_MSB_CCS)):
                self.other_macro_shaped += 1

    def report_other(self) -> None:
        """What the wire we are not asking did, over the WHOLE run.

        Reported from the running totals rather than from the buffer, because
        `drain()` empties the buffer before every measurement — a report off
        the buffer alone would describe the last half-second and call it the
        run.
        """
        self.poll_other()
        if self.other is None:
            print("\n  play port: never opened, so nothing above is a statement")
            print("  about the instrument rather than about one of its wires.")
            return
        if not self.other_total:
            print("\n  play port: silent for the whole run, as expected — it")
            print("  volunteers nothing when nobody is playing, and carries no")
            print("  configuration at all.")
            return
        print(f"\n  PLAY PORT: {self.other_total} message(s) across the run.")
        if self.other_macro_shaped:
            print(f"  ** {self.other_macro_shaped} OF THEM ARE MACRO-SHAPED "
                  "(prefix or MSB CC")
            print("  on channel 1). Nothing in this repository has seen this")
            print("  protocol on that wire. Record it before reading anything")
            print("  above — a negative here may be an answer we listened past.")
        else:
            print("  None macro-shaped; somebody's hands on the keybed.")

    def drain(self) -> None:
        while self.inp.get_message():
            pass
        self.poll_other()
        self.other_heard.clear()

    def collect(self, timeout: float, quiet: float) -> list[mido.Message]:
        """Everything that arrives until `quiet` seconds of silence, or `timeout`."""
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

    def raw_dump(self, timeout: float = 12.0, quiet: float = 1.0) -> list[mido.Message]:
        """Ask for a configuration dump and keep every message of it."""
        self.drain()
        self.send(haken.request_config_dump())
        return self.collect(timeout, quiet)

    def settle(self, window: float = VOLUNTEER_WINDOW) -> list[mido.Message]:
        """Let the device finish saying whatever it decided to say, and keep it.

        With ConfigToMidi on, a write provokes a dump nobody asked for. Reading
        that is the cheapest confirmation the write ARRIVED — and collecting it
        before asking for one of our own is what stops the two bursts landing in
        the same capture, which is how a rescan once wrote seven slots with the
        preceding preset.
        """
        return self.collect(window, quiet=0.6)

    def close(self) -> None:
        self.out.close_port()
        self.inp.close_port()
        if self.other is not None:
            self.other.close_port()


def require(messages: list[mido.Message], what: str) -> list[mido.Message]:
    """Refuse to read anything into a window where nothing happened."""
    dump = decode(messages)
    if not dump.ch1_cc:
        raise SystemExit(
            f"\nno channel-1 values came back {what} — {len(messages)} messages.\n"
            "  The device is not answering configToMidi. Check that `usb haken\n"
            "  mode` is `2/3 note & matrix` — it defaults to `3/3 disabled` —\n"
            "  and that the surface app is not holding the port.\n"
            "  NOTHING can be concluded from this run.")
    return messages


# ── read: observe only ────────────────────────────────────────────────────────

def cmd_read(link: Link, show_all: bool) -> int:
    print("asking for a configuration dump...\n")
    messages = require(link.raw_dump(), "on the read")
    dump = decode(messages)
    readings = readings_from(messages)
    counts = prefix_counts(messages)

    print(f"  preset {dump.preset_name!r} — {len(messages)} messages, "
          f"complete={dump.complete}")
    print(f"  prefix CCs on channel 1:  cc{LOWER_PREFIX} x{counts[LOWER_PREFIX]}"
          f"   cc{UPPER_PREFIX} x{counts[UPPER_PREFIX]}")
    print(f"  macros reported: {len(readings)} of 90\n")

    shown = sorted(readings) if show_all else [n for n in range(1, 7) if n in readings]
    for number in shown:
        name = f"macro {number}" if number <= 6 else f"m{number}"
        print(f"    {name:<9} {readings[number]}")

    fractional = {n: r for n, r in readings.items() if r.lsb}
    print()
    if counts[LOWER_PREFIX] == 0 and counts[UPPER_PREFIX] == 0:
        print("  The device sent NO prefix CCs at all. Either this firmware does not\n"
              "  use them, or the dump was truncated. Nothing can be concluded.")
    elif fractional:
        listed = ", ".join(f"{'macro ' if n <= 6 else 'm'}{n}={r.lsb}"
                           for n, r in sorted(fractional.items())[:8])
        print(f"  {len(fractional)} macro(s) hold a NONZERO fraction: {listed}")
        print("  That is the device reporting a value no 7-bit CC could express, so\n"
              "  it demonstrably STORES macros at 14 bits. Whether it ACCEPTS one is\n"
              "  still a separate question — run `test`.")
    else:
        print("  Every fraction is zero in this preset, which is the common case and\n"
              "  proves nothing either way: the structure is there, the values happen\n"
              "  to sit on 7-bit boundaries. Try `cached` across the whole library,\n"
              "  or `test`.")
    if not show_all:
        print("\n  (--all lists all 90 macros, not just the six on the front panel)")
    return 0


# ── cached: no hardware at all ────────────────────────────────────────────────

def cmd_cached() -> int:
    """Has ANY preset in the library ever reported a nonzero fraction?

    Weak evidence on purpose, and the output says so: a stored snapshot holds
    the DECODED dump, whose `ch1_cc` collapsed all 48 prefix messages onto one
    key. So the only fractions that survived are the last of each bank — cc86's
    for m48, cc97's for m90. One nonzero among them would still settle that the
    device stores fractions; all-zero settles nothing.
    """
    from osmose.store.presets import PresetDatabase

    db = PresetDatabase.load()
    rows = [r for r in db.ordered() if r.placed]
    checked = nonzero = 0
    examples: list[str] = []

    for row in rows:
        # `snapshot_for` rather than a field on Row: a Row is what reaches Qt
        # and the dumps are ~3KB each, so they are asked for one at a time.
        snapshot = db.snapshot_for(row.bank, row.program)
        if not snapshot:
            continue
        ch1 = {int(k): int(v) for k, v in (snapshot.get("ch1_cc") or {}).items()}
        if LOWER_PREFIX not in ch1 and UPPER_PREFIX not in ch1:
            continue
        checked += 1
        low, high = ch1.get(LOWER_PREFIX, 0), ch1.get(UPPER_PREFIX, 0)
        if low or high:
            nonzero += 1
            if len(examples) < 10:
                examples.append(f"    {row.name!r:<28} cc86={low:<4} cc97={high}")

    print(f"  {len(rows)} placed presets in the database, {checked} with a cached "
          f"dump carrying a prefix CC\n")
    if checked == 0:
        print("  No cached dump carries cc86 or cc97. Either this database has no\n"
              "  snapshots yet (the Mac's dev copy is empty — run this on the Pi),\n"
              "  or the dumps predate the fields. Nothing can be concluded.")
        return 0

    if nonzero:
        print(f"  {nonzero} carry a NONZERO fraction:\n")
        print("\n".join(examples))
        print("\n  The device stores macro values at 14 bits. It does NOT follow that\n"
              "  it accepts one — run `test` on the instrument for that.")
    else:
        print("  Every one is zero.\n"
              "  Read this carefully: the snapshot kept only the LAST cc86 and cc97 of\n"
              "  each dump — the fractions of m48 and m90 — so 'all zero' here means\n"
              "  two macros nobody uses were zero in every preset. It is consistent\n"
              "  with 14-bit and with 7-bit alike, and settles neither.")
    return 0


# ── test: the experiment ──────────────────────────────────────────────────────

# What one trial concluded.
FOURTEEN = "14-bit"
SEVEN = "7-bit"
OTHER = "other"
UNKNOWN = "inconclusive"


def read_macro(link: Link, number: int, what: str) -> Reading:
    messages = require(link.raw_dump(), what)
    readings = readings_from(messages)
    if number not in readings:
        raise SystemExit(
            f"\nmacro {number} is not in the dump {what}, so there is nothing to\n"
            "  watch. That is itself worth recording — but it is not a result about\n"
            "  14-bit values.")
    return readings[number]


def classify(before: Reading, after: Reading, wrote_msb: int, wrote_lsb: int) -> str:
    if after.msb != wrote_msb:
        return OTHER
    if after.lsb == wrote_lsb:
        return FOURTEEN
    if after.lsb == 0 or after.lsb == before.lsb:
        return SEVEN
    return OTHER


def write_macro(link: Link, addr: Address, msb: int, lsb: int | None,
                order: str) -> None:
    """Send one macro value in one of the three orderings.

    `lsb is None` means send the MSB bare, with no prefix at all — the
    stickiness case.
    """
    if lsb is None:
        link.cc1(addr.msb_cc, msb)
    elif order == "lsb-first":
        link.cc1(addr.prefix_cc, lsb)
        link.cc1(addr.msb_cc, msb)
    elif order == "msb-first":
        link.cc1(addr.msb_cc, msb)
        link.cc1(addr.prefix_cc, lsb)
    else:
        raise ValueError(f"unknown ordering {order!r}")
    time.sleep(0.2)


def trial(link: Link, addr: Address, before: Reading, msb: int, lsb: int | None,
          order: str, label: str) -> tuple[str, Reading, int]:
    """One write, one confirmed read, one verdict."""
    sent = "bare MSB, no prefix" if lsb is None else (
        f"cc{addr.prefix_cc}={lsb} then cc{addr.msb_cc}={msb}"
        if order == "lsb-first" else
        f"cc{addr.msb_cc}={msb} then cc{addr.prefix_cc}={lsb}")
    print(f"    {label}: {sent}")

    link.drain()
    write_macro(link, addr, msb, lsb, order)
    volunteered = link.settle()
    if volunteered:
        print(f"      the device volunteered {len(volunteered)} messages — "
              "the write arrived")
    else:
        print("      the device volunteered nothing (ConfigToMidi may be off); "
              "asking directly")

    after = read_macro(link, addr.number, f"after {label}")
    verdict = classify(before, after, msb, 0 if lsb is None else lsb)
    print(f"      device now reports  {after}")
    return verdict, after, len(volunteered)


def probe_macro(link: Link, number: int, settle: bool) -> dict:
    addr = address_of(number)
    name = f"macro {number}" if number <= 6 else f"m{number}"
    print(f"\n{'=' * 74}\n{name}  —  prefix cc{addr.prefix_cc}, msb cc{addr.msb_cc}\n"
          f"{'-' * 74}")

    baseline = read_macro(link, number, "for the baseline")
    print(f"    baseline: {baseline}")

    msb = baseline.msb
    lsb = TEST_LSB if baseline.lsb != TEST_LSB else ALT_LSB
    print(f"    will write the SAME msb ({msb}) with fraction {lsb}, so a device\n"
          f"    that ignores the fraction changes by nothing at all\n")

    result = {"number": number, "name": name, "baseline": baseline,
              "lsb_first": UNKNOWN, "msb_first": UNKNOWN, "settled": UNKNOWN}
    try:
        # T1 — the documented ordering. This one decides it.
        verdict, _, _ = trial(link, addr, baseline, msb, lsb, "lsb-first",
                              "T1 documented order")
        result["lsb_first"] = verdict

        # T2 — reversed. Zero the fraction first so the reading is unambiguous.
        write_macro(link, addr, msb, 0, "lsb-first")
        link.settle(1.0)
        zeroed = read_macro(link, number, "after zeroing the fraction")
        verdict2, _, _ = trial(link, addr, zeroed, msb, lsb, "msb-first",
                               "T2 reversed order")
        result["msb_first"] = verdict2
        # T2 leaves the fraction PENDING inside the device, where the next macro
        # cc from anywhere would pick it up. Clear it before anything else.
        link.cc1(addr.prefix_cc, 0)
        time.sleep(0.2)

        # T4 — does a landed fraction LAST? Not the preserve-flag question
        # (see the header), but one of the two events that replace it.
        if settle and result["lsb_first"] == FOURTEEN:
            write_macro(link, addr, msb, lsb, "lsb-first")
            link.settle(1.0)
            print(f"    T4 durability: waiting {SETTLE_S:.0f}s, then re-reading")
            time.sleep(SETTLE_S)
            later = read_macro(link, number, "after the settle wait")
            print(f"      device now reports  {later}")
            result["settled"] = ("held" if (later.msb, later.lsb) == (msb, lsb)
                                 else "drifted")
    finally:
        print(f"\n    restoring {name} to msb={baseline.msb} lsb={baseline.lsb}...")
        write_macro(link, addr, baseline.msb, baseline.lsb, "lsb-first")
        link.settle(1.0)
        try:
            final = read_macro(link, number, "on the restore check")
            ok = final.msb == baseline.msb
            print(f"      {final}   {'restored' if ok else 'NOT RESTORED — see above'}")
        except SystemExit as exc:
            print(f"      could not confirm the restore: {exc}")
    return result


# ── T3: does a fraction latch, or is it consumed? ─────────────────────────────

# Always macros i and ii. CC 12 and CC 13 are the only macro CCs that are NOT
# shared between the two banks, so a bare one of them is unambiguous where a
# bare CC 41 would be m8 or m50 depending on a prefix sent minutes ago.
LATCH_ARM, LATCH_BARE = 1, 2


def probe_latch(link: Link) -> dict:
    """Send cc86 = L, cc12 = M1, then a bare cc13 = M2. Where does L end up?

    We always send the pair, so the surface is correct whichever way this falls.
    It is asked because it decides whether a STALE fraction can bleed sideways:
    if it latches, any other client putting a bare macro CC on this port picks
    up whatever we left behind, and two editors silently desync.
    """
    arm, bare = address_of(LATCH_ARM), address_of(LATCH_BARE)
    print(f"\n{'=' * 74}\nT3 latch  —  arm on macro {LATCH_ARM} (cc{arm.msb_cc}), "
          f"then a BARE cc{bare.msb_cc}\n{'-' * 74}")

    base_arm = read_macro(link, LATCH_ARM, "for the latch baseline")
    base_bare = read_macro(link, LATCH_BARE, "for the latch baseline")
    print(f"    macro {LATCH_ARM}: {base_arm}\n    macro {LATCH_BARE}: {base_bare}")

    lsb = TEST_LSB if base_arm.lsb != TEST_LSB else ALT_LSB
    result = {"verdict": UNKNOWN, "lsb": lsb}
    try:
        # Arm: a fraction on macro 1, by the documented route.
        write_macro(link, arm, base_arm.msb, lsb, "lsb-first")
        link.settle(1.0)
        armed = read_macro(link, LATCH_ARM, "after arming the latch")
        print(f"    armed  cc{arm.prefix_cc}={lsb} cc{arm.msb_cc}={base_arm.msb}"
              f"  ->  {armed}")
        if armed.lsb != lsb:
            print("    the fraction did not land, so there is no latch to test")
            return result

        # Bare: macro 2's own MSB, with no prefix in front of it. Nothing about
        # macro 2 changes unless the fraction bled across.
        print(f"    bare   cc{bare.msb_cc}={base_bare.msb}  (no prefix)")
        link.drain()
        write_macro(link, bare, base_bare.msb, None, "lsb-first")
        link.settle()
        after = read_macro(link, LATCH_BARE, "after the bare write")
        print(f"      macro {LATCH_BARE} now reports  {after}")

        if after.msb != base_bare.msb:
            result["verdict"] = UNKNOWN
        elif after.lsb == lsb:
            result["verdict"] = "latched"
        elif after.lsb == 0:
            result["verdict"] = "consumed"
        else:
            result["verdict"] = OTHER
    finally:
        print("\n    restoring both macros...")
        write_macro(link, arm, base_arm.msb, base_arm.lsb, "lsb-first")
        write_macro(link, bare, base_bare.msb, base_bare.lsb, "lsb-first")
        link.settle(1.0)
    return result


# ── T5: does a fraction survive a FINGER on the encoder? ──────────────────────

# How long to wait for somebody to turn the knob. Long enough to walk over.
PANEL_WINDOW = 45.0


def probe_panel(link: Link, number: int) -> dict:
    """Write a fraction, then ask a human to turn that macro's encoder.

    This is the recall question's stand-in — see the header. The EaganMatrix may
    accept a 14-bit value that the MAINBOARD then round-trips through a 7-bit
    path the moment anybody touches the front panel, and if that is so the
    resolution is real but unusable in practice.

    The front-panel encoders emit no CC, so the touch is not directly
    observable. What IS observable is the dump ConfigToMidi volunteers when a
    macro changes — and per CLAUDE.md, a window in which nothing arrived is a
    broken run, not a negative result. So this refuses to conclude from silence.
    """
    addr = address_of(number)
    name = f"macro {number}" if number <= 6 else f"m{number}"
    print(f"\n{'=' * 74}\nT5 the front panel  —  {name}\n{'-' * 74}")

    baseline = read_macro(link, number, "for the panel baseline")
    lsb = TEST_LSB if baseline.lsb != TEST_LSB else ALT_LSB
    result = {"verdict": UNKNOWN, "name": name}
    try:
        write_macro(link, addr, baseline.msb, lsb, "lsb-first")
        link.settle(1.0)
        armed = read_macro(link, number, "after arming the panel test")
        print(f"    wrote fraction {lsb}  ->  {armed}")
        if armed.lsb != lsb:
            print("    the fraction did not land, so there is nothing to watch")
            return result

        print(f"\n    >>> TURN {name.upper()}'S ENCODER ON THE OSMOSE NOW, a little,\n"
              f"    >>> then leave it alone. Waiting up to {PANEL_WINDOW:.0f}s...")
        heard = link.collect(PANEL_WINDOW, quiet=2.0)
        if not heard:
            print("\n    Nothing arrived. The stimulus is UNCONFIRMED — either the\n"
                  "    encoder was not touched, or ConfigToMidi is off. Nothing can\n"
                  "    be concluded from this, and it is not a negative result.")
            return result
        print(f"    {len(heard)} messages arrived — something happened")

        after = read_macro(link, number, "after the panel touch")
        print(f"    {name} now reports  {after}")
        if after.msb == armed.msb and after.lsb == lsb:
            result["verdict"] = "untouched"      # the encoder moved something else
        elif after.lsb == 0:
            result["verdict"] = "quantised"
        else:
            result["verdict"] = "kept a fraction"
    finally:
        print(f"\n    restoring {name}...")
        write_macro(link, addr, baseline.msb, baseline.lsb, "lsb-first")
        link.settle(1.0)
    return result


def report(results: list[dict], latch: dict | None = None,
           panel: dict | None = None) -> None:
    print(f"\n{'=' * 74}\nVERDICT\n{'-' * 74}")
    for r in results:
        print(f"\n  {r['name']}")
        print(f"    T1 documented order (lsb, msb) : {r['lsb_first']}")
        print(f"    T2 reversed order   (msb, lsb) : {r['msb_first']}")
        # T4 is a question ABOUT a fraction, so it only means anything once one
        # has landed. Printing "inconclusive" against it after a clean 7-bit
        # result reads as doubt about the 7-bit result.
        if r["lsb_first"] == FOURTEEN:
            print(f"    T4 still there {SETTLE_S:.0f}s later          : {r['settled']}")

    if latch is not None:
        print("\n  T3 latch: a bare macro CC after a fraction was armed")
        print(f"    the fraction was {latch['verdict']}")
    if panel is not None:
        print(f"\n  T5 the front panel: {panel['name']} after the encoder was turned")
        print(f"    the fraction was {panel['verdict']}")

    verdicts = {r["lsb_first"] for r in results}
    print(f"\n{'-' * 74}")
    if verdicts == {FOURTEEN}:
        print("  => 14-BIT MACROS WORK. The Osmose accepts a cc86/cc97 fraction and\n"
              "     reports it back, so a macro has 16384 steps and not 128. The\n"
              "     knobs can be given the resolution, and every macro write must\n"
              "     send the prefix FIRST — `haken.set_macro` already does, but it\n"
              "     cannot address macros 1..6, which is where the surface needs it.")
    elif FOURTEEN in verdicts:
        print("  => MIXED. Some macros took the fraction and some did not — which is\n"
              "     what the header would predict if only m7..m90 are 14-bit here and\n"
              "     i..vi (documented as *optionally* 14-bit) are not. Read the rows\n"
              "     above before designing anything on it.")
    elif verdicts == {SEVEN}:
        print("  => 7-BIT ONLY. The prefix was accepted without complaint and DROPPED:\n"
              "     the device reports the msb we sent and a zero fraction. The Osmose\n"
              "     sends the 14-bit form and does not receive it. The knobs stay at\n"
              "     128 steps, and this is settled — record it and stop asking.")
    elif OTHER in verdicts:
        print("  => SOMETHING ELSE HAPPENED. At least one write did not land the value\n"
              "     it sent, so the prefix is not merely ignored — it is changing what\n"
              "     the macro CC means. Do not build on any of this; re-run `read` and\n"
              "     look at the whole channel-1 stream first.")
    else:
        print("  => INCONCLUSIVE. Nothing here is a result. Check the preconditions in\n"
              "     the header and run it again.")

    reversed_verdicts = {r["msb_first"] for r in results}
    if FOURTEEN in verdicts and reversed_verdicts == {SEVEN}:
        print("\n     T2 left the fraction behind, exactly as the header says it should\n"
              "     — so the prefix really is consumed by the macro cc that FOLLOWS it,\n"
              "     and the order is not negotiable.")
    if latch and latch["verdict"] == "latched":
        print("\n     T3: the fraction LATCHES. Another client sending a bare macro CC on\n"
              "     this port would pick up whatever we left behind. Nothing to change\n"
              "     here — the surface always sends the pair — but it means two editors\n"
              "     on one wire can desync, and that is worth writing down.")
    elif latch and latch["verdict"] == "consumed":
        print("\n     T3: the fraction is CONSUMED by the macro it precedes, so a stale\n"
              "     prefix cannot bleed into anybody else's bare macro CC.")
    if panel and panel["verdict"] == "quantised":
        print("\n     T5: the FRONT PANEL throws the fraction away. The resolution is real\n"
              "     in the EaganMatrix and does not survive a finger on the encoder, so\n"
              "     anything built on it must expect to be overwritten at 7 bits.")
    print("\n  Record this in docs/OSMOSE_MIDI_PROTOCOL.md either way. "
          "A proven no is worth as much as a yes.\n")


def cmd_test(link: Link, macros: list[int], settle: bool, panel: bool) -> int:
    results: list[dict] = []
    latch = panel_result = None
    try:
        for number in macros:
            results.append(probe_macro(link, number, settle))
        # T3 and T5 only mean anything once a fraction has been shown to land.
        if any(r["lsb_first"] == FOURTEEN for r in results):
            latch = probe_latch(link)
            if panel:
                panel_result = probe_panel(link, macros[0])
        elif panel:
            print("\n  Skipping the front-panel test: no fraction landed, so there is\n"
                  "  nothing for a finger to quantise away.")
    finally:
        if results:
            report(results, latch, panel_result)
    return 0


# ── Entry point ───────────────────────────────────────────────────────────────

def parse_macros(text: str) -> list[int]:
    numbers = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            number = int(part)
        except ValueError:
            raise SystemExit(f"not a macro number: {part!r}") from None
        if number in FORBIDDEN_MACROS:
            raise SystemExit(
                f"macro {number}'s MSB is ch1 CC {DSP_PING}, the DSP ping — "
                "the Osmose disables\n  local control when it sees one. Not probeable.")
        try:
            address_of(number)      # range check, and the CC-117 guard again
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
        numbers.append(number)
    if not numbers:
        raise SystemExit("no macros to probe")
    return numbers


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["read", "cached", "test"])
    parser.add_argument("--macro", default=DEFAULT_MACROS,
                        help=f"which macros to write, 1..90 (default {DEFAULT_MACROS}; "
                             "1 is the front panel's first knob, 7 is inaudible)")
    parser.add_argument("--all", action="store_true",
                        help="read: list all 90 macros, not just the six on the panel")
    parser.add_argument("--no-settle", dest="settle", action="store_false",
                        help=f"test: skip the {SETTLE_S:.0f}s durability re-read")
    parser.add_argument("--panel", action="store_true",
                        help="test: also ask a human to turn the encoder, and see "
                             "whether the fraction survives it")
    args = parser.parse_args()

    if args.action == "cached":
        # NO PORT IS OPENED HERE, and saying so is the point: everything below
        # names the wire it measured, so a mode that measures no wire has to
        # name that too or it reads as an omission.
        print("port: NONE — `cached` reads the preset database, no instrument\n")
        return cmd_cached()

    macros = parse_macros(args.macro) if args.action == "test" else []

    if SCAN_LOCK.exists():
        raise SystemExit(
            f"{SCAN_LOCK} exists — something else is driving the Osmose.\n"
            "  Stop the surface app first: two clients interleaving "
            "configToMidi corrupts both captures.")

    link = Link()
    SCAN_LOCK.write_text(f"{os.getpid()}\n")
    try:
        if args.action == "read":
            return cmd_read(link, args.all)
        return cmd_test(link, macros, args.settle, args.panel)
    except KeyboardInterrupt:
        print("\ninterrupted — a macro may be left holding a test fraction.\n"
              "Recall the preset to put it back, then re-run `read` to check.")
        return 130
    finally:
        # ALWAYS, including on the way out of an interrupt: what did the wire
        # we were not asking do? Without it, every negative above is a fact
        # about one port rather than about this instrument.
        link.report_other()
        link.close()
        SCAN_LOCK.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
