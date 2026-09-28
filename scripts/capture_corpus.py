#!/usr/bin/env python3
"""Record the conversations v2 cannot reason about without the instrument.

    python3 scripts/capture_corpus.py all          # the four, prompted
    python3 scripts/capture_corpus.py recall       # 1. the double burst
    python3 scripts/capture_corpus.py frontpanel   # 2. an unsolicited change
    python3 scripts/capture_corpus.py collision    # 3. a poll inside a recall
    python3 scripts/capture_corpus.py scan         # 4. a few slots in a row
    python3 scripts/capture_corpus.py keyboard     # 5. somebody PLAYING
    python3 scripts/capture_corpus.py verify       # NO HARDWARE — replay them

WHAT THIS IS FOR. Every hard bug in this project is a bug about TIME: a dump
that answers a question asked before it started, an announcement that arms the
rate limiter against the config behind it, a scan that asks in the gap between
two bursts and files each slot with the previous slot's preset. None of those
can be reproduced on a Mac, and all of them can be reproduced from a recording
of what the wire actually did — if the recording carries the timing.
`tests/fixtures/config-dump-alpha.json` (a generated dump carrying the one real gesture) has already paid for itself
several times over and it is a single capture with no timestamps at all. This
generalises it: the same raw bytes, plus when each one arrived, plus what WE
sent and when. Once these four files are committed, the rarest bugs in this
project become fixtures that run in milliseconds, forever.

WHAT EACH SCENARIO TRANSMITS, stated here because it is the first thing anyone
sensible wants to know before pointing a script at this instrument:

    recall      ConfigToMidi=1 (once), a park recall, then the recall under test.
                Nothing else. No dump request — the whole point is what the
                device VOLUNTEERS.
    frontpanel  NOTHING. Not one byte. Not even the ConfigToMidi poke, which is
                why it warns if the flag may be off; run `recall` first, which
                sets it, and the flag is global and stays set.
    collision   ConfigToMidi=1 (once), a park recall, a configToMidi REQUEST,
                and then a recall ~0.4s later while that dump is still arriving.
    scan        ConfigToMidi=1 (once), then per slot: a recall, a settle, and a
                configToMidi request — Scanner's own cadence, its own constants.
    keyboard    NOTHING. Not one byte, and unlike `frontpanel` there is not even
                a flag it would want set — the keyboard is not something the
                device has to be asked for.
    verify      nothing at all, and needs no port. It replays committed files.

`keyboard` IS NOT ONE OF THE FOUR AND IS NOT IN `all`. The four are about
TIMING, and a person cannot be asked to play on cue in the middle of a scripted
session. It is here because `core/keyboard.py` decodes a stream this project
has captured exactly once and by accident — the capture behind `gesture-key-release-haken.json` was
recorded with a key held down, so 340 of its 943 messages are one channel-2
gesture — and that capture opened with the key already pressed. THERE IS NO
NOTE-ON ANYWHERE IN THIS REPOSITORY. Everything the decoder does at the start
of a note is written from the specification and tested against constructed
messages until this scenario has been run.

...AND `collision` IS NOT A BREACH OF THE STANDING RULE. "Never transmit while a
preset change is underway" is about the ~1.4s AFTER a recall, when the Osmose is
loading and can be made to need a reboot. `collision` transmits into a DUMP in
flight, which is a different thing entirely — an idle poll's dump, provoked by
us, exactly as the surface's ten-second poll provokes one — and the recall is the
LAST thing it sends. After the program change goes out this script is silent
until the device has finished. That is the race the horizon rule exists for and
nobody has ever captured it; it happens in normal use several times an hour.

THE ON-DISK SHAPE, and why.

    {
      "scenario": "recall",
      "captured":  "2026-07-31T14:02:11",
      "port":      "Osmose Haken",
      ...
      "sent":     [ [0.0000, [176, 0, 30], "bank select 30"], ... ],
      "messages": [
        [0.2107, [191, 56, 0]],
        [0.2113, [175, 97, 108]]
      ]
    }

  * `[t, [status, d1, d2]]` PAIRS, not objects. There are ~950 of them in a
    single capture; a dict per message is five times the size and unreadable.
    This form greps — `grep -n '191, 56' recall-*.json` lists every ccStream in
    the file with its time beside it — and one message per LINE means a git
    diff between two runs points at the message that differs.
  * `t` is SECONDS SINCE THE CAPTURE OPENED, not a wall clock. Relative, so two
    runs of the same scenario diff against each other meaningfully instead of
    every line differing by the time of day. Four decimal places is 0.1 ms,
    comfortably finer than anything on this wire.
  * `t` IS WHEN THIS SCRIPT READ THE MESSAGE, not when the device sent it. The
    read loop does nothing else and polls at 0.2 ms, so the error is well under
    a millisecond and — much more to the point — uniform, and every consumer of
    this file cares about GAPS. `clock_skew` in the metadata is the cross-check:
    it compares the poll clock's span against the sum of RtMidi's own inter-
    message deltas, and a capture where those disagree is a capture where the
    drain fell behind. It is reported at the instrument, not a week later.
  * `sent` IS IN THE SAME FILE AND ON THE SAME CLOCK. Without it scenario 3 is
    just a pile of messages: the collision is invisible unless you can see that
    the request went out at +0.00 and the recall at +0.40 while the answer to
    the first was still arriving. `verify` works out what each sent message
    MEANT from its bytes rather than trusting the note beside it.
  * RAW BYTES, NOT A DECODE. A decode is a claim; the bytes are the evidence.
    It is also what makes the file replayable through `Collector` unchanged —
    `mido.Message.from_bytes` is exactly what `tests/test_collector.py`
    already does with the committed fixture.

A BARE TOP-LEVEL ARRAY IS ACCEPTED TOO. That is the shape of
`tests/fixtures/config-dump-alpha.json`, and `verify` reads it, marks
it untimed and synthesises the same 1 ms spacing `test_collector.replay()` uses.
So the reference capture is checked by the same code path as the new ones, and
its pinned numbers (587 messages volunteered, 719 solicited) are a live check
that this file and the test suite still agree about what a dump is.

PRECONDITIONS, all three of which fail silently if you get them wrong:

    * `usb haken mode` must be `2/3 note & matrix`. It defaults to `3/3
      disabled` and then NOTHING answers — no error, just an empty capture.
    * the MIDI/Thru switch must be on MIDI.
    * the surface app must not be running. It holds no exclusive lock — ALSA
      and CoreMIDI are both multi-client — so nothing fails; its idle poll
      simply lands in the middle of every capture and its recalls interleave
      with ours. `--no-preflight` turns this off; the LISTENING is on by default: an instrument nobody
      is driving does not volunteer a dump.

Created 2026-07-31, for M0. The ORDER to run these in and what to write down
afterwards was `docs/M0_HARDWARE_SESSION.md`, removed 2026-08-04 and retrieved
with `git log --diff-filter=D --name-only -- docs/`. `docs/M0_RESULTS.md` is the
ANSWERS and does not carry the ordering — do not look for it there.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.wire import haken  # noqa: E402
from osmose.wire.collector import QUIET_S, Collector  # noqa: E402
from osmose.wire.dump import decode  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN  # noqa: E402

# Where the captures live. These were `tests/v2/fixtures/...` until 2026-08-02
# and the paths outlived the directory: v2 became the only package at B7 and
# the suite moved up to `tests/`, after which `verify` had nothing to enumerate
# and said so as "the corpus is empty" — which reads as a fact about the corpus
# rather than as a broken path.
#
# TWO DIRECTORIES, TWO KINDS OF EVIDENCE. `corpus/` is conversations about
# dumps and several tests assert its exact shape; `keyboard/` is performances,
# which contain no dump at all. See `tests/corpus.py`'s header — putting the
# two together failed three assertions at once and every one of them was right.
CORPUS = ROOT / "tests" / "fixtures" / "corpus"
PERFORMANCES = ROOT / "tests" / "fixtures" / "keyboard"

# The reference capture, replayed by `verify` alongside the corpus. Its numbers
# are pinned by tests/test_collector.py, so it doubles as a check on this
# file's own replay.
REFERENCE = ROOT / "tests" / "fixtures" / "config-dump-alpha.json"

# The same lock the scanner, the app, probe_relative.py and probe_macro_lsb.py
# take. Its presence means a SCAN is running; its absence means nothing at all,
# which is why the preflight does not stop here.
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

# The DSP ping. Never sent, on any channel, by anything in this repo that talks
# to rtmidi directly. `router.py` enforces it for the app; a script bypasses the
# router, so it enforces it at the call site — see `Link.send`.
DSP_PING = int(haken.CC.MACRO_46_88)

# ── Timing ────────────────────────────────────────────────────────────────────
# Carried from the code these captures are meant to exercise, rather than
# invented here, so a corpus recorded at one cadence is not replayed against a
# conversation written for another.

POLL_S = 0.0002            # the read loop's sleep. One message per turn.
TICK_S = 0.016             # the app's tick; `verify` replays at this rate.
SETTLE_S = 0.45            # core/scanner.py SETTLE
QUIET_BEFORE_ASK = 0.35    # core/scanner.py QUIET_BEFORE_ASK
IDLE_POLL_S = 10.0         # midi_link.py IDLE_POLL_MS

# A capture ends after this much silence. FOUR TIMES the collector's own
# QUIET_S, and derived from it rather than written down beside it: the thing
# being recorded is precisely the gap that a collection closes on, so a capture
# that stopped at the same threshold would end inside the event it exists to
# show. If QUIET_S ever moves, this has to move with it.
CAPTURE_QUIET_S = 4 * QUIET_S
CAPTURE_MAX_S = 20.0       # ...and a backstop, because everything here needs one.

# How long to sit and listen before touching anything: one idle-poll interval
# plus margin, so that if the surface app is up its poll fires inside the window.
PREFLIGHT_S = IDLE_POLL_S + 2.0

# `collision` waits this long after asking for a dump before sending the recall.
# A dump is ~1.4s, so 0.4s is unambiguously inside it and nowhere near the end.
COLLISION_DELAY_S = 0.4

# An announcement is ~20 messages and a configuration ~650. Anything between is
# ambiguous and gets reported as such rather than classified.
ANNOUNCEMENT_MAX = 100
CONFIG_MIN = 300


# ══ Refusing to run ═══════════════════════════════════════════════════════════

def _processes_that_look_like_the_app() -> list[str]:
    """Anything running that would be driving this instrument.

    `pgrep` is absent on plenty of systems and this must not be the reason a
    hardware session fails, so a missing one is not an error — the listening
    preflight below is the check that actually matters, and it works whatever
    the app is running on, including another machine on the same port.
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


STOP_THE_APP = """  Stop it first. On the Pi the surface IS the X session, so:

      ssh synthpi 'sudo systemctl stop lightdm'      # ...and `start` after

  NOT pkill: deploy/pi/session.sh restarts the app two seconds later, so a kill
  looks like it worked and the poll comes back while you are still reading the
  output of it."""


def refuse_if_busy(link, *, preflight: bool) -> None:
    """Three checks, weakest first, and only the last one is conclusive.

    The lock is definitive when it is there and says nothing when it is not — it
    is written by a SCAN, not by the app merely running. The process check is a
    proxy and only sees this machine. The listen is the real one: an instrument
    that nobody is driving does not volunteer a configuration dump, so one
    arriving in twelve untouched seconds means something else is asking.
    """
    if SCAN_LOCK.exists():
        raise SystemExit(
            f"{SCAN_LOCK} exists — a scan is driving the Osmose.\n"
            "  Two clients interleaving configToMidi corrupts both captures.\n"
            f"{STOP_THE_APP}")

    running = _processes_that_look_like_the_app()
    if running:
        raise SystemExit(
            "something that drives the Osmose is already running:\n"
            + "".join(f"    {r}\n" for r in running)
            + f"{STOP_THE_APP}")

    if not preflight:
        return

    print(f"  preflight: listening for {PREFLIGHT_S:.0f}s — do not touch the "
          "instrument.")
    link.wait(PREFLIGHT_S)
    heard = link.messages
    streams = [t for t, b in heard if _is_ccstream(b)]
    if streams:
        raise SystemExit(
            f"\n  a configuration dump arrived at +{streams[0]:.1f}s and nobody "
            "asked for one.\n"
            "  Either the surface app is polling this instrument, or you changed "
            "a preset\n"
            "  on the front panel during the preflight. If it was you, re-run.\n"
            f"{STOP_THE_APP}")
    # DELIBERATELY NOT A CLEAN BILL OF HEALTH. All this establishes is that
    # nobody else is polling. A device with `usb haken mode` at `3/3 disabled`
    # is quiet in exactly this way, and so is one on the wrong port — the park
    # recall is what settles that, because it asks a question.
    print(f"  preflight: nobody else is polling ({len(heard)} message"
          f"{'' if len(heard) == 1 else 's'} heard, none of them a dump).")
    print("  It does NOT yet prove the link works — a device with `usb haken "
          "mode` at\n  `3/3 disabled` is quiet in the same way. The park recall "
          "is what settles that.")
    link.reset()


# ══ The link ══════════════════════════════════════════════════════════════════

def _is_ccstream(raw) -> bool:
    """The ccStream that opens a dump — ch16 (0xBF) CC 56."""
    return len(raw) >= 2 and raw[0] == 0xB0 | haken.CH_CONFIG and raw[1] == int(haken.CC.STREAM)


def _is_terminator(raw) -> bool:
    """The channel-16 program change a dump ends with."""
    return len(raw) >= 1 and raw[0] == 0xC0 | haken.CH_CONFIG


def _match(names: list[str], override: str | None) -> str | None:
    """The Haken port's name, by NAME and never by index.

    `override` is a substring the caller supplied, and it exists because
    OBSERVED, 2026-07-31, ON THIS MAC: the Osmose enumerates as `Osmose Port 1`
    and `Osmose Port 2`, not the `Osmose Play` / `Osmose Haken` that
    `wire/ports.py` documents and every script in this repo relies on.
    `OSMOSE_HAKEN.match` returns None for both — `prefer="Haken"` finds nothing,
    two candidates contain "Osmose", and neither carries an ALSA suffix to tell
    them apart, so `PortSpec` refuses rather than guess. That refusal is CORRECT:
    guessing wrong here sends control data to the keyboard port, which does not
    reach the sound engine at all. But refusing is also the end of a hardware
    session, so there has to be a way to say which port is which by hand.

    `Osmose Port 2` is the Haken port — Expressive E's own numbering, and the
    same port `wire/ports.py` picks out as ALSA sub-port 1 on Linux.

    An index is still never used. A substring is a name.
    """
    if override:
        found = [n for n in names if override.lower() in n.lower()]
        if len(found) == 1:
            return found[0]
        return None
    return OSMOSE_HAKEN.match(names)


def _is_haken(name: str) -> bool | None:
    """Which of the Osmose's two ports is this, by the name it enumerated as?

    ONLY FOR LABELLING A CAPTURE — never for deciding where to send anything.
    `_match` above already refuses to guess, and that refusal is correct: the
    wrong port for control data is the keyboard's, which does not reach the
    sound engine at all. This answers a weaker question, and the cost of a
    wrong answer is a mislabelled file rather than a lost session.

    It still returns None rather than guessing, because the two namings this
    project has actually seen DISAGREE about what a trailing 1 means:

        Linux/ALSA   'Osmose:Osmose  28:1'   sub-port 1 is HAKEN, 28:0 is play
        this Mac     'Osmose Port 2'         Port 2 is HAKEN, Port 1 is play
        wire/ports   'Osmose Haken'          what the documentation says

    So `…1` is the Haken port on one host and the play port on the other, and
    a rule that read the last character would be right half the time and
    silently wrong the other half — in a FILENAME, which is the one place a
    later reader has no way to check it against anything.
    """
    lowered = name.lower()
    if "haken" in lowered:
        return True
    if "play" in lowered or "keys" in lowered:
        return False
    if ":" in lowered:                       # ALSA client:port
        return lowered.rsplit(":", 1)[-1].strip() == "1"
    return None


class Link:
    """One connection to the Haken port, stamping everything both ways.

    Ports are matched by NAME through `OSMOSE_HAKEN`, never by index — indices
    move whenever anything is plugged in, and the wrong index here is the
    keyboard port, where none of this reaches the sound engine.
    """

    def __init__(self, port: str | None = None) -> None:
        import rtmidi

        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        outs, ins = self.out.get_ports(), self.inp.get_ports()
        target_out, target_in = _match(outs, port), _match(ins, port)
        if target_out is None or target_in is None:
            raise SystemExit(
                f"no Osmose Haken port.\n  out: {outs}\n  in : {ins}\n\n"
                "  If an Osmose IS in that list, its ports are not named the way\n"
                "  wire/ports.py expects. Name the Haken one yourself — it is the\n"
                "  SECOND of the pair, which Expressive E call Port 2:\n\n"
                "      --port 'Osmose Port 2'\n\n"
                "  Getting this wrong picks the keyboard's output, which does not\n"
                "  reach the sound engine, and every capture would be empty.")
        self.out.open_port(outs.index(target_out), name="corpus")
        self.inp.open_port(ins.index(target_in), name="corpus")
        # One step MORE inclusive than the app's transport, which also ignores
        # sysex. There is no SysEx in this protocol — the header says so — so if
        # one ever arrives it is news, and a corpus must never be missing
        # something the app would have seen.
        self.inp.ignore_types(sysex=False, timing=True, active_sense=True)
        self.port_name = target_in
        # Set here and NOT in reset(), which runs between scenarios: the flag is
        # a fact about the instrument for the whole session, not about one
        # capture's clock.
        self._config_to_midi_set = False
        self.reset()

    # ── The clock ────────────────────────────────────────────────────────

    def reset(self) -> None:
        """Start a capture. Everything after this is stamped from here."""
        self.started = time.monotonic()
        self.messages: list[tuple[float, list[int]]] = []
        self.sent: list[tuple[float, list[int], str]] = []
        self._delta_sum = 0.0
        self._last_heard: float | None = None

    @property
    def now(self) -> float:
        return time.monotonic() - self.started

    def quiet_for(self) -> float:
        """Seconds since anything arrived. Infinite before the first message.

        The same question `Collector.quiet_for` answers, asked here because the
        scan cadence needs it before there is a collector to ask.
        """
        if self._last_heard is None:
            return float("inf")
        return self.now - self._last_heard

    # ── Sending ──────────────────────────────────────────────────────────

    def send(self, message: mido.Message, note: str) -> None:
        """One message out, recorded on the capture's own clock.

        THE TWO STANDING REFUSALS ARE ENFORCED HERE, not left to call sites.
        This script bypasses `router.py`, which is what normally enforces them,
        so the refusal has to live somewhere a mistake cannot get past.
        """
        raw = list(message.bytes())
        if message.type == "control_change" and message.control == DSP_PING:
            raise SystemExit("refused to send CC 117 — that is the DSP ping, and "
                             "the Osmose silently disables `haken local control` "
                             "when it sees one")
        self.sent.append((self.now, raw, note))
        self.out.send_message(raw)

    def send_all(self, messages, note: str) -> None:
        for message in messages:
            self.send(message, note)

    def config_to_midi(self) -> None:
        """Make the device announce its configuration whenever it changes.

        WITHOUT THIS THERE IS NO DOUBLE BURST AND SCENARIO 1 IS A NULL RESULT.
        `device/osmose.py` sets it on every connect, so in ordinary use it is
        always on — and the app whose connect sets it is the one we just
        stopped. It is a global that survives, so it is set ONCE PER SESSION
        rather than before every capture — enforced here rather than left to
        `all` to remember, because a poke provokes a dump of its own and three
        needless ones are three more chances to collide with something.
        """
        if self._config_to_midi_set:
            return
        self.send_all(haken.mat_poke(haken.Mat.CONFIG_TO_MIDI, 1),
                      "ConfigToMidi = 1")
        self._config_to_midi_set = True
        # Let whatever the poke provoked finish before anything is recorded.
        self.wait_quiet(quiet=1.0, timeout=5.0)

    def request_dump(self) -> None:
        self.send(haken.request_config_dump(), "configToMidi request")

    def recall(self, bank: int, program: int, note: str = "") -> None:
        """Recall a preset. Bank and program are WIRE values, 0-127.

        The Osmose's own display numbers both from 1, following Ableton, so
        bank 30 program 7 here is what the instrument calls 31/8.
        """
        self.send_all(haken.select_preset(bank, program),
                      note or f"recall bank {bank} program {program}")

    # ── Receiving ────────────────────────────────────────────────────────

    def pump(self) -> int:
        """Read one queued message, if there is one. Returns how many it took.

        ONE PER TURN, not a drain loop, so that every message gets its own read
        time instead of a whole burst collapsing onto one stamp. At a 0.2 ms
        poll this drains 5000 messages a second, and the densest thing this
        instrument does is a 650-message dump over 1.4 seconds.
        """
        item = self.inp.get_message()
        if item is None:
            return 0
        data, delta = item
        self._last_heard = self.now
        self._delta_sum += delta
        try:
            mido.Message.from_bytes(data)      # rejects what we cannot replay
        except (ValueError, IndexError):
            return 0
        self.messages.append((self._last_heard, list(data)))
        return 1

    def wait(self, seconds: float) -> None:
        """Listen for a fixed window, whatever happens in it."""
        until = self.now + seconds
        while self.now < until:
            if not self.pump():
                time.sleep(POLL_S)

    def wait_quiet(self, quiet: float = CAPTURE_QUIET_S,
                   timeout: float = CAPTURE_MAX_S, least: int = 1) -> None:
        """Listen until the instrument has been silent for `quiet` seconds.

        Requires that something has ARRIVED first: a window in which nothing
        happened is not a quiet instrument, it is a broken run, and this project
        has drawn two wrong conclusions from exactly that confusion.

        `least` is how many messages count as "something". IT MUST NOT BE 1 FOR
        A SCENARIO THAT WAITS ON A PERSON. The Osmose volunteers a lone ch16
        CC 111 roughly every ten seconds, so a one-message threshold is
        satisfied by the heartbeat: the window closes a few seconds in, having
        recorded nothing, and reports "no dump at all" as though the human had
        not acted. Measured 2026-08-01 — three front-panel runs were lost to
        it, two of them before the owner had been told to touch anything.
        """
        until = self.now + timeout
        while self.now < until:
            if self.pump():
                continue
            if self._started() and self.quiet_for() > quiet:
                return
            time.sleep(POLL_S)

    def _started(self) -> bool:
        """Has a BURST begun — not merely "has anything arrived".

        A message count cannot answer this. The Osmose volunteers a lone ch16
        CC 111 roughly every ten seconds, so any threshold is met by the
        heartbeat given enough patience: at 1 it closes in seconds, at 10 it
        closes in a hundred, and both report "no dump" as though the human had
        not acted. Measured 2026-08-01, twice, on the same window.

        A burst is a ccStream on channel 16 — the same thing `Collector` opens
        a collection on. Nothing else counts, so a quiet instrument stays quiet
        no matter how long the window is.
        """
        return any(len(b) >= 2 and b[0] == 0xBF and b[1] == int(haken.CC.STREAM)
                   for _, b in self.messages)

    @property
    def clock_skew(self) -> float:
        """How far the poll clock and RtMidi's own deltas disagree, in seconds.

        Anything much above a few milliseconds means the read loop fell behind
        and the gaps in this capture are our lag rather than the device's.
        """
        if len(self.messages) < 2:
            return 0.0
        span = self.messages[-1][0] - self.messages[0][0]
        return abs(span - self._delta_sum)

    def close(self) -> None:
        self.out.close_port()
        self.inp.close_port()


# ══ On disk ═══════════════════════════════════════════════════════════════════

HEAD_ORDER = ("scenario", "captured", "port", "version", "notes",
              "message_count", "duration_s", "clock_skew_s")


def _version() -> str:
    try:
        from osmose.version import version
        return version()
    except Exception:                                   # noqa: BLE001
        return "unknown"


def capture_text(head: dict, sent, messages) -> str:
    """JSON with one message per line.

    `json.dumps(indent=2)` would put each of the three bytes on its own line —
    3,000 lines for a dump, and a diff nobody can read. This lays out the head
    normally and the two long arrays one entry per line, which is the shape that
    greps and diffs.
    """
    def array(name, rows):
        if not rows:
            return f'  "{name}": []'
        body = ",\n".join(f"    {r}" for r in rows)
        return f'  "{name}": [\n{body}\n  ]'

    parts = [f"  {json.dumps(k)}: {json.dumps(head[k])}"
             for k in HEAD_ORDER if k in head]
    parts.append(array("sent", [
        f"[{t:.4f}, {json.dumps(raw)}, {json.dumps(note)}]" for t, raw, note in sent]))
    parts.append(array("messages", [
        f"[{t:.4f}, {json.dumps(raw)}]" for t, raw in messages]))
    return "{\n" + ",\n".join(parts) + "\n}\n"


def check_free(path: Path, force: bool) -> Path:
    """Refuse an overwrite BEFORE recording, not after.

    Checked up front because the alternative throws away a capture that has
    already been made: you would record a good one, be told the file exists, and
    have to do it again. At the instrument that is the difference between an
    inconvenience and a wasted recall.
    """
    if path.exists() and not force:
        existing = load_capture(path)
        raise SystemExit(
            f"\n  {path.relative_to(ROOT)} already exists — "
            f"{len(existing['messages'])} messages over "
            f"{existing['duration']:.2f}s, recorded "
            f"{existing['head'].get('captured', 'at some point')}.\n"
            "  NOTHING WAS RECORDED, so nothing has been lost. Decide which you "
            "want first —\n"
            "  `verify` prints what the old one holds — then re-run with --force.")
    return path


def write_capture(path: Path, scenario: str, link: Link, notes: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    duration = link.messages[-1][0] if link.messages else 0.0
    head = {
        "scenario": scenario,
        "captured": datetime.now().isoformat(timespec="seconds"),
        "port": link.port_name,
        "version": _version(),
        "notes": notes,
        "message_count": len(link.messages),
        "duration_s": round(duration, 4),
        "clock_skew_s": round(link.clock_skew, 4),
    }
    path.write_text(capture_text(head, link.sent, link.messages))


def load_capture(path: Path) -> dict:
    """Read a capture, in either shape.

    A bare top-level array is `tests/fixtures/config-dump-alpha.json`,
    which has no timing at all. It is given the same 1 ms spacing
    `test_collector.replay()` gives it and flagged `timed: False`, so that
    everything downstream can say so rather than quietly treating invented gaps
    as measured ones.
    """
    raw = json.loads(path.read_text())

    if isinstance(raw, list):
        messages = [(round(0.001 * (i + 1), 4), list(b)) for i, b in enumerate(raw)]
        return {"scenario": "(untimed capture)", "path": path, "timed": False,
                "head": {}, "sent": [], "messages": messages,
                "duration": messages[-1][0] if messages else 0.0}

    messages = [(float(t), list(b)) for t, b in raw.get("messages", [])]
    sent = [(float(t), list(b), note) for t, b, note in raw.get("sent", [])]
    return {"scenario": raw.get("scenario", path.stem), "path": path, "timed": True,
            "head": {k: v for k, v in raw.items() if k not in ("messages", "sent")},
            "sent": sent, "messages": messages,
            "duration": messages[-1][0] if messages else 0.0}


# ══ Replay — the part that needs no hardware ══════════════════════════════════

def _meaning(raw: list[int]) -> str | None:
    """What a message we SENT was, worked out from its bytes.

    Derived rather than read off the note beside it: a note is a comment and a
    comment can be wrong, and `verify` is the thing that is supposed to notice
    when a capture is not what it says it is.
    """
    if len(raw) >= 3 and raw[0] == 0xB0 | haken.CH_CONFIG:
        if raw[1] == int(haken.CC.TASK) and raw[2] == int(haken.Task.CONFIG_TO_MIDI):
            return "dump_request"
        if raw[1] == int(haken.CC.STREAM):
            return "poke"
    if len(raw) >= 2 and raw[0] == 0xC0 | haken.CH_CONTROL:
        return "recall"
    return None


def replay(capture: dict) -> dict:
    """Feed a capture through `Collector` at the app's own 16 ms tick.

    Not "feed everything then tick once". The whole value of a timed corpus is
    that the QUIET periods are real, and a collection that closes on quiet
    closes because the tick that noticed it happened at the right moment. So
    this walks a tick clock across the recording, hands each message in at its
    own timestamp, and harvests on every tick — which is exactly the shape of
    the loop the conversation will sit in.

    Questions are replayed too. A `dump_request` in `sent` calls
    `Collector.request_dump` at the time it went out, having read the horizon
    FIRST — see the collector's docstring for why the order is load-bearing —
    and a recall records a horizon without opening anything. That is what lets
    the report below say which harvested dump was a leftover, by the same
    arithmetic the conversation will use.
    """
    collector = Collector()
    messages, sent = capture["messages"], list(capture["sent"])
    end = max((capture["duration"], sent[-1][0] if sent else 0.0)) + CAPTURE_QUIET_S

    harvested: list[dict] = []
    questions: list[dict] = []
    spans: dict[int, list[float]] = {}
    horizon = 0
    m = s = 0
    now = 0.0

    while now <= end:
        # Everything we said at or before this tick, in order. All of it is
        # reported, not only the questions: a bank select that never went out
        # explains a recall that did nothing, and the only way to see that is
        # for the file to account for every byte it sent.
        while s < len(sent) and sent[s][0] <= now:
            t, raw, note = sent[s]
            kind = _meaning(raw)
            event = {"t": t, "kind": kind, "note": note,
                     "horizon": None, "opened": None}
            if kind == "dump_request":
                event["horizon"] = horizon = collector.current_capture_id
                event["opened"] = collector.request_dump(t)   # AFTER the horizon
                event["refused"] = event["opened"] is None
            elif kind == "recall":
                event["horizon"] = horizon = collector.current_capture_id
            questions.append(event)
            s += 1

        # Everything the device said at or before this tick, each at its own
        # timestamp rather than at the tick's — the collector takes `now` per
        # message and the router feeds it the real time.
        while m < len(messages) and messages[m][0] <= now:
            t, raw = messages[m]
            try:
                collector.feed(mido.Message.from_bytes(raw), t)
            except (ValueError, IndexError):
                pass
            if collector.collecting:
                span = spans.setdefault(collector.current_capture_id, [t, t])
                span[1] = t
            m += 1

        while (found := collector.tick(now)) is not None:
            dump, info = found
            first, last = spans.get(info.id, [info.opened_at, now])
            harvested.append({"dump": dump, "info": info, "first": first,
                              "last": last, "horizon": horizon,
                              "leftover": info.id <= horizon})
        now += TICK_S

    return {"harvested": harvested, "questions": questions,
            "still_collecting": collector.collecting}


def substantive(dump) -> bool:
    """v1's rule, verbatim: a dump is substantive if it carried the control
    text or the matrix configuration. Anything else is the ~20-message
    announcement, which says a name and nothing more."""
    return (int(haken.Stream.CON_TEXT) in dump.streams_seen
            or int(haken.Stream.MAT_POKE) in dump.streams_seen)


def _classify(dump) -> str:
    if substantive(dump):
        return "SUBSTANTIVE"
    if dump.message_count <= ANNOUNCEMENT_MAX:
        return "announcement"
    return "?? neither — no text, no matrix, but too big to be an announcement"


def _playing(capture: dict) -> dict:
    """What a capture holds by MESSAGE TYPE, split the way the decoder splits it.

    Poly key pressure is counted apart from everything else and only off
    channel 16, because 0xAF is `sData` — the Haken bulk carrier — and on any
    other channel it is per-note aftertouch. Same status nibble, opposite
    meaning. `core/keyboard.py` turns on exactly this distinction, so the
    report that judges a capture of the keyboard has to make it too.
    """
    found = {"note_on": [], "note_off": [], "bend": [], "pressure": [],
             "poly": [], "slide": [], "frac": [], "sdata": []}
    for _at, raw in capture["messages"]:
        kind, channel = raw[0] & 0xF0, raw[0] & 0x0F
        if kind == 0x90 and len(raw) > 2 and raw[2] > 0:
            found["note_on"].append((channel, raw[1], raw[2]))
        elif kind == 0x80 or (kind == 0x90 and len(raw) > 2 and raw[2] == 0):
            found["note_off"].append((channel, raw[1]))
        elif kind == 0xE0:
            found["bend"].append(channel)
        elif kind == 0xD0:
            found["pressure"].append(channel)
        elif kind == 0xA0:
            found["sdata" if channel == 15 else "poly"].append(channel)
        elif kind == 0xB0 and raw[1] == 74:
            found["slide"].append(channel)
        elif kind == 0xB0 and raw[1] == 87:
            found["frac"].append(channel)
    return found


def _describe_playing(capture: dict) -> list[str]:
    """The report for a keyboard capture, read at the instrument."""
    found = _playing(capture)
    channels = sorted({c for c, _n, _v in found["note_on"]})
    velocities = sorted({v for _c, _n, v in found["note_on"]})
    lines = [
        (f"  note on {len(found['note_on']):5d}   note off {len(found['note_off']):5d}"
         f"   bend {len(found['bend']):5d}   pressure {len(found['pressure']):5d}"),
        (f"  slide   {len(found['slide']):5d}   ccFracXYZ{len(found['frac']):5d}"
         f"   poly {len(found['poly']):5d}   sData    {len(found['sdata']):5d}"),
    ]
    if found["note_on"]:
        lines.append(f"  member channels used (1-based): "
                     f"{[c + 1 for c in channels]}")
        lines.append(f"  {len(velocities)} distinct velocities, "
                     f"{min(velocities)}..{max(velocities)}")
    return lines


def describe(capture: dict, result: dict) -> list[str]:
    """The report for one capture. One block, readable at the instrument."""
    lines = []
    head = capture["head"]
    timed = " (UNTIMED — spacing synthesised)" if not capture["timed"] else ""
    lines.append(f"{capture['path'].name}")
    lines.append(f"  {len(capture['messages'])} messages over "
                 f"{capture['duration']:.2f}s{timed}"
                 + (f", clock skew {head['clock_skew_s']}s"
                    if head.get("clock_skew_s") else ""))
    if head.get("notes"):
        lines.append(f"  notes: {head['notes']}")

    for q in result["questions"]:
        mark = ""
        if q["horizon"] is not None:
            opened = "" if q["opened"] is None else f", opened capture {q['opened']}"
            mark = f"   [horizon {q['horizon']}{opened}]"
        if q.get("refused"):
            mark += "  REFUSED (a collection was already open)"
        lines.append(f"  sent  +{q['t']:6.3f}  {q['note']}{mark}")

    if capture["head"].get("scenario") == "keyboard":
        # A KEYBOARD CAPTURE CONTAINS NO DUMP, and everything below this point
        # is about dumps. Reporting "no dump at all, so it proves nothing"
        # against a file full of a real performance would be exactly backwards.
        lines.extend(_describe_playing(capture))
        return lines

    if not result["harvested"]:
        lines.append("  NO DUMP AT ALL. Nothing in this file opened a collection, "
                     "so it proves nothing.")
    for h in result["harvested"]:
        dump, info = h["dump"], h["info"]
        lines.append(
            f"  dump  capture {info.id}  "
            f"{'asked for' if info.solicited else 'volunteered'}  "
            f"+{h['first']:.3f}..+{h['last']:.3f}s  "
            f"{dump.message_count:4d} msgs  "
            f"streams {sorted(dump.streams_seen)}  "
            f"{dump.preset_name!r}")
        lines.append(
            f"        {_classify(dump)}"
            f"{'  LEFTOVER by the horizon rule' if h['leftover'] else ''}"
            f"  |  {len(dump.cells)} cells, {len(dump.matrix)} matrix, "
            f"{len(dump.ch1_cc)} ch1, complete={dump.complete}")
    if result["still_collecting"]:
        lines.append("  a collection was still open at the end — the capture "
                     "stopped inside a burst.")
    return lines


# ══ Verdicts — is this capture any good, told at the instrument ═══════════════

def verdict(scenario: str, capture: dict, result: dict) -> tuple[bool, str]:
    """Whether a capture actually shows what its scenario is for.

    THE REASON THIS EXISTS. A capture that missed the thing it was recording is
    indistinguishable from a good one by eye — a shifted scan is 640 real
    presets with real names, an announcement-only recall is a perfectly valid
    dump. Reading the verdict at the instrument costs ten seconds; finding out
    on the Mac next week costs the whole trip.
    """
    dumps = result["harvested"]
    bursts = len(dumps)
    big = [h for h in dumps if substantive(h["dump"])]

    if scenario in ("recall", "frontpanel"):
        if bursts == 0:
            return False, ("no dump at all. Check `usb haken mode` = 2/3 note & "
                           "matrix, and that the preset actually changed.")
        if bursts == 1 and big:
            return False, ("one burst, and it is the configuration — the "
                           "~20-message announcement is missing. ConfigToMidi "
                           "may have only just been set; recall a preset and "
                           "capture again.")
        if bursts == 1:
            return False, ("one burst, and it is an announcement only. The "
                           "configuration never came — ConfigToMidi is off. "
                           "Run `recall` (which sets it) and try again.")
        if not big:
            return False, (f"{bursts} bursts and none of them carried text or "
                           "matrix. Nothing here is a configuration.")
        gap = dumps[1]["first"] - dumps[0]["last"]
        return True, (f"{bursts} bursts, the second substantive, "
                      f"{gap:.2f}s of quiet between them. This is the double "
                      "burst.")

    if scenario == "keyboard":
        found = _playing(capture)
        if not found["note_on"]:
            return False, ("NO NOTE-ON IN THE FILE. Either nothing was played "
                           "during the window, or the keyboard is not reaching "
                           "this machine — run sniff_keys.py, which opens every "
                           "Osmose port and says which one delivers. ALWAYS "
                           "CONFIRM THE STIMULUS OCCURRED before reading "
                           "anything into silence.")
        # Each of these is a DIMENSION the decoder handles and nothing has ever
        # confirmed. A capture missing one is still worth keeping — it is real
        # bytes — but it must not be filed as though it answered for that
        # dimension, which is precisely how a corpus comes to be trusted for
        # more than it says.
        missing = [name for name, key in (("release", "note_off"),
                                          ("bend", "bend"),
                                          ("pressure", "pressure"),
                                          ("slide (CC 74)", "slide"))
                   if not found[key]]
        channels = {c for c, _n, _v in found["note_on"]}
        velocities = {v for _c, _n, v in found["note_on"]}
        haken = _is_haken(capture["head"].get("port", ""))

        # ONE VELOCITY IS SETTLED NOW, and this used to refuse it. The comment
        # here said a fixed value was "a real possibility, not a bad take" — the
        # keybed measures continuous pressure rather than strike speed, so it
        # might — but refused the capture anyway, because a file that cannot
        # tell "the instrument sends one velocity" from "the player struck every
        # key the same" must not be filed as evidence for either.
        #
        # THE CROSSING IS WHAT SETTLED IT. Four captures on 2026-08-02, two
        # ports x two `External MIDI Mode` settings, the same hands minutes
        # apart: the Haken port sent 127 for all 303 note-ons in both modes, and
        # the play port spread 40 and 47 distinct values over the same playing.
        # So a single velocity on the HAKEN port is the instrument being itself
        # and the capture is good; on the PLAY port it is still the old
        # ambiguity and still refused. Neither answer could be reached from one
        # file, which is the point worth carrying: a property of the wire only
        # becomes visible when you vary the wire.
        if len(velocities) < 2 and not haken:
            missing.append("velocity spread")
        if len(channels) < 2 and haken is not False:
            # The play port in `classic MIDI` puts everything on channel 1, by
            # design — one channel there is the mode working, not a thin capture.
            missing.append("more than one member channel")
        if missing:
            return False, (f"{len(found['note_on'])} notes on "
                           f"{len(channels)} channel(s), but nothing in this "
                           f"file shows: {', '.join(sorted(set(missing)))}. "
                           "Keep it, and play those before relying on it.")
        fixed = (" — fixed, as the Haken port always is" if len(velocities) < 2
                 else f", {len(velocities)} distinct")
        return True, (f"{len(found['note_on'])} notes across "
                      f"{len(channels)} channel(s) with velocity{fixed}, and "
                      "bend, pressure and slide. A usable performance.")

    if scenario == "collision":
        asked = [q for q in result["questions"] if q["kind"] == "dump_request"]
        recalls = [q for q in result["questions"] if q["kind"] == "recall"]
        if not asked or not recalls:
            return False, "the file does not contain both a dump request and a recall."
        # The race is only captured if a collection was ALREADY OPEN when the
        # recall went out. That is precisely `capture.id <= horizon` for the
        # dump that answers it, which is the rule under test.
        recall_horizon = recalls[-1]["horizon"]
        if recall_horizon == 0:
            return False, ("the recall's horizon was 0 — nothing was being "
                           "collected when it went out, so the dump had not "
                           "started and there is no race in this file. "
                           f"Try a longer --delay than {COLLISION_DELAY_S}s.")
        leftovers = [h for h in dumps if h["leftover"]]
        if not leftovers:
            return False, ("a collection was open at the recall, but no "
                           "harvested dump reads as a leftover. Look at the "
                           "capture ids above before trusting this file.")
        return True, (f"the recall went out with horizon {recall_horizon}; "
                      f"{len(leftovers)} of {bursts} dumps read as leftovers. "
                      "This is the poll/recall race.")

    if scenario == "scan":
        if bursts < 2:
            return False, "fewer than two dumps — this is not a scan segment."
        # WHAT EACH RECALL WAS ANSWERED WITH. An announcement and the
        # configuration behind it name the preset twice, and so do a recall's
        # answer and the solicited re-read the scanner asks for next — both
        # legitimately. The shifted-slot tell is two consecutive RECALLS
        # answered with one name. (This used to walk every substantive burst
        # pairwise, which read every healthy scan as a repeat; the real
        # segment was exempted as "a capture of the fault" it was not.)
        recalls = sorted(q["t"] for q in result["questions"] if q["kind"] == "recall")
        if not recalls:
            return False, ("no recall in the file's own `sent` — a scan segment "
                           "records what it asked, or the tell cannot be read.")
        configs = [h for h in big if h["dump"].matrix and h["dump"].preset_name]
        answered = []
        for at, until in zip(recalls, recalls[1:] + [float("inf")], strict=True):
            first = next((h for h in configs if at <= h["first"] < until), None)
            answered.append(first["dump"].preset_name if first else None)
        repeats = [a for a, b in pairwise(answered) if a is not None and a == b]
        if repeats:
            return False, (f"two consecutive recalls were answered with the same "
                           f"preset ({repeats[0]!r}) — that is the SHIFTED-SLOT "
                           "TELL. The capture is still worth keeping as an "
                           "example of the fault, but label it as one.")
        if None in answered:
            return False, (f"{answered.count(None)} of {len(recalls)} recalls "
                           "got no configuration back before the next one.")
        return True, (f"{bursts} bursts across the segment, {len(recalls)} "
                      "recalls, each answered with its own preset.")

    return True, ""


# ══ Scenarios ═════════════════════════════════════════════════════════════════

def park(link: Link, bank: int, program: int) -> None:
    """Load something OTHER than the preset under test, and let it finish.

    Without this a capture is at the mercy of what happened to be loaded: recall
    the preset that is already up and the device may say very little, and a
    scenario that produces nothing is indistinguishable from a broken link.
    """
    print(f"  parking on bank {bank} program {program} (not the one under test)")
    link.recall(bank, program, f"park on bank {bank} program {program}")
    link.wait_quiet(timeout=10.0)
    if not link.messages:
        # Ten seconds of nothing after a recall is not a quiet instrument, it
        # is a dead link — and saying so HERE saves the whole capture, because
        # every scenario after this one would produce an empty file and look
        # like a negative result.
        raise SystemExit(
            "\n  the park recall produced nothing in 10s. The link is not "
            "working.\n"
            "  Check `usb haken mode` = 2/3 note & matrix (it defaults to 3/3 "
            "disabled),\n"
            "  the MIDI/Thru switch, and that this is the Haken port and not "
            "the Play one.")
    link.reset()


def summary_line(link: Link) -> str:
    dump = decode([mido.Message.from_bytes(b) for _, b in link.messages])
    duration = link.messages[-1][0] if link.messages else 0.0
    return (f"  {len(link.messages)} messages over {duration:.2f}s, "
            f"streams {sorted(dump.streams_seen)}, preset {dump.preset_name!r}"
            + (f", clock skew {link.clock_skew * 1000:.0f}ms"
               if link.clock_skew > 0.02 else ""))


def finish(link: Link, scenario: str, path: Path, notes: str) -> int:
    """Summarise, judge, write — and write EVEN WHEN THE VERDICT IS SUSPECT.

    A capture that missed its scenario is still a recording of the instrument,
    and deleting it here would mean the only copy of whatever did happen is the
    scrollback. The verdict is printed loudly instead, and `verify` will say the
    same thing again on the Mac.
    """
    print(summary_line(link))
    capture = {"scenario": scenario, "path": path, "timed": True,
               "head": {"clock_skew_s": round(link.clock_skew, 4)},
               "sent": link.sent, "messages": link.messages,
               "duration": link.messages[-1][0] if link.messages else 0.0}
    result = replay(capture)
    print()
    for line in describe(capture, result)[1:]:
        print(line)
    good, why = verdict(scenario, capture, result)
    print(f"\n  {'OK' if good else 'SUSPECT'}: {why}\n")
    write_capture(path, scenario, link, notes)
    print(f"  wrote {path.relative_to(ROOT)}"
          + ("" if good else
             "  — SUSPECT.\n  Re-record it while you are still here: same "
             "command, plus --force."))
    return 0 if good else 1


def cmd_recall(link: Link, args) -> int:
    """1. A recall's double burst — the announcement, the gap, the config."""
    print("\n── 1. a recall's double burst " + "─" * 43)
    path = check_free(
        CORPUS / f"recall-double-burst-b{args.bank}p{args.program:02d}.json",
        args.force)
    if args.config_to_midi:
        link.config_to_midi()
    park(link, args.bank, args.park)
    print(f"  recalling bank {args.bank} program {args.program} — "
          "nothing else is sent")
    link.recall(args.bank, args.program)
    link.wait_quiet()
    return finish(link, "recall", path,
                  f"recall of bank {args.bank} program {args.program} "
                  f"(parked on program {args.park} first) with ConfigToMidi on; "
                  "the announcement, the gap and the configuration, and nothing "
                  "sent after the program change.")


def cmd_frontpanel(link: Link, args) -> int:
    """2. The same shape, unsolicited. This sends NOTHING."""
    print("\n── 2. a front-panel preset change " + "─" * 39)
    path = check_free(CORPUS / "front-panel-change.json", args.force)
    print("  THIS SENDS NOTHING AT ALL — not even the ConfigToMidi poke. If no\n"
          "  configuration follows the announcement, run `recall` first (it sets\n"
          "  the flag, which is global and stays set) and come back.")
    print(f"\n  >>> change the preset on the Osmose's own front panel now. "
          f"Waiting up to {args.seconds:.0f}s.\n")
    link.reset()
    # `least=10` so the ch16 heartbeat cannot pass for the stimulus. An
    # announcement alone is ~20 messages, so this excludes the heartbeat
    # without requiring the config to have followed.
    link.wait_quiet(quiet=CAPTURE_QUIET_S, timeout=args.seconds)
    if not link._started():
        raise SystemExit(
            "  nothing arrived, so NOTHING CAN BE CONCLUDED from this run.\n"
            "  Always confirm the stimulus occurred before reading anything "
            "into silence.\n"
            "  Check `usb haken mode` = 2/3 note & matrix, the MIDI/Thru switch, "
            "and that\n  the preset really did change on the panel.")
    return finish(link, "frontpanel", path,
                  "a preset changed on the Osmose's own front panel. This "
                  "script transmitted nothing whatsoever during the capture.")


def cmd_keyboard(link: Link, args) -> int:
    """5. Somebody playing. This sends NOTHING.

    WHY IT IS HERE AT ALL. `core/keyboard.py` decodes the MPE stream, and the
    only evidence this project has ever had about that stream is an accident:
    the capture the suite once ran on was taken with a key held down, so 340
    of its messages were one channel-2 gesture — `tests/fixtures/gesture-key-
    release-haken.json` now, carried by `config-dump-alpha.json`. That gesture
    opened with the key already pressed and closes on the release, which means
    THIS PROJECT HAS NEVER SEEN A NOTE-ON — not one 0x90 in any committed dump. Everything
    the decoder does at the START of a note is written from the MIDI
    specification and tested against messages a test file built.

    What this records answers all of it at once: how many member channels the
    Osmose actually uses and whether they start at 2, whether velocity is real
    or fixed, whether `ccFracXYZ` prefixes a note-on's expression the way it
    prefixes everything else, and what a release looks like from the front.

    IT TRANSMITS NOTHING, for the same reason `frontpanel` does not. There is
    no flag to set — the keyboard is not something the device has to be asked
    for — so the capture is pure listening and the standing rule about not
    transmitting during a preset change cannot even be approached.
    """
    print("\n── 5. somebody playing " + "─" * 49)

    # THE FILENAME MUST NAME THE PORT AND THE MODE, because the finding these
    # captures produced is that VELOCITY IS A PROPERTY OF THE PORT. Four were
    # taken on 2026-08-02 — two ports x two `External MIDI Mode` settings, the
    # same hands minutes apart — and the crossing is the entire evidence:
    #
    #     External MIDI Mode      Haken 28:1              Play 28:0
    #     MPE                 ch 2-13, vel 127 fixed  ch 2-16, vel 5..127
    #     classic MIDI        ch 2-13, vel 127 fixed  ch 1,    vel 10..127
    #
    # A capture called `keyboard-mpe.json` — which is what this wrote until the
    # crossing existed — cannot be told from its own opposite. `--mode` is
    # asked for rather than derived because `External MIDI Mode` is a menu
    # setting with NO READ PATH: nothing on the wire says which one is set, so
    # the only record of it is the person who was standing at the instrument.
    if not args.mode:
        raise SystemExit(
            "  --mode is required, and it is not a formality.\n\n"
            "  `External MIDI Mode` decides the play port's channel layout and\n"
            "  cannot be read over the wire — so if you do not write it down\n"
            "  here, nothing ever can. Read it off the instrument and pass it:\n\n"
            "      --mode mpe        (or classic, polyat, multi)\n\n"
            "  The port is taken from the connection and does not need saying.")
    haken = _is_haken(link.port_name) if args.wire == "auto" else args.wire == "haken"
    if haken is None:
        raise SystemExit(
            f"  cannot tell which port {link.port_name!r} is, and it goes in the\n"
            "  FILENAME — where nobody downstream can check it against anything.\n"
            "  A trailing '1' is the Haken port on Linux and the play port on\n"
            "  this Mac, so guessing would be right half the time. Say it:\n\n"
            "      --wire haken     (or play)")
    path = check_free(
        PERFORMANCES / f"keyboard-{args.mode}-{'haken' if haken else 'play'}.json",
        args.force)
    print("  THIS SENDS NOTHING AT ALL. It only listens.\n"
          "  Play something with SHAPE to it, because every dimension has to\n"
          "  appear in the file to be evidence about anything:\n"
          "    - single notes, struck softly and hard      (velocity)\n"
          "    - a held note, pressed harder and released  (channel pressure)\n"
          "    - a note bent up and down                   (per-note bend)\n"
          "    - a note wiggled forward and back           (the Y dimension)\n"
          "    - a chord of at least four notes            (member channels)\n"
          "    - and a few notes IN TIME, evenly           (tempo from playing)")
    print(f"\n  >>> play now. Recording for {args.seconds:.0f}s.\n")
    link.reset()
    # A FIXED WINDOW, not `wait_quiet`. Every other scenario waits for the
    # instrument to stop talking, and `_started()` decides that by looking for
    # a ccStream — the opening of a dump. A keyboard capture contains no dump
    # at all, so that test can never pass and the window would run to its
    # backstop having recorded a perfectly good performance and called it a
    # failure. What ends this capture is the clock, and the verdict below is
    # what says whether anything happened.
    link.wait(args.seconds)
    return finish(link, "keyboard", path,
                  "somebody playing the Osmose. This script transmitted "
                  "nothing whatsoever during the capture; every message in it "
                  "is the instrument's own.")


def cmd_collision(link: Link, args) -> int:
    """3. A poll landing inside a recall — the race the horizon rule is for."""
    print("\n── 3. a poll landing inside a recall " + "─" * 36)
    path = check_free(
        CORPUS / f"poll-recall-collision-b{args.bank}p{args.program:02d}.json",
        args.force)
    if args.config_to_midi:
        link.config_to_midi()
    park(link, args.bank, args.park)
    print("  asking for a configuration dump...")
    link.request_dump()
    print(f"  ...and recalling bank {args.bank} program {args.program} "
          f"{args.delay:.2f}s later, while it is still arriving.")
    link.wait(args.delay)
    if not link.messages:
        print("  WARNING: nothing had arrived when the recall went out, so the "
              "dump had not\n           started. The capture will say so.")
    link.recall(args.bank, args.program)
    link.wait_quiet()
    return finish(link, "collision", path,
                  f"a configToMidi request, then a recall {args.delay:.2f}s "
                  "later while the answer was still on the wire. The dump that "
                  "arrives first describes the preset that was loaded BEFORE.")


def cmd_scan(link: Link, args) -> int:
    """4. A scan segment — the settle/quiet cadence between recalls."""
    print("\n── 4. a scan segment " + "─" * 51)
    first, last = args.program, args.program + args.slots - 1
    path = check_free(
        CORPUS / f"scan-segment-b{args.bank}p{first:02d}-p{last:02d}.json",
        args.force)
    if args.config_to_midi:
        link.config_to_midi()
    park(link, args.bank, args.park)
    print(f"  {args.slots} slots, bank {args.bank} programs {first}..{last}, "
          f"at Scanner's own cadence\n"
          f"  (recall, {SETTLE_S}s settle, {QUIET_BEFORE_ASK}s of quiet, ask).")
    for program in range(first, last + 1):
        link.recall(args.bank, program)
        # Scanner's SETTLE_WAIT: the deadline AND the instrument having stopped
        # talking. Waiting on the deadline alone is what put the second burst of
        # a load into the collection opened for the next slot.
        deadline = link.now + SETTLE_S
        guard = link.now + CAPTURE_MAX_S
        while link.now < guard:
            if link.pump():
                continue
            if link.now >= deadline and link.quiet_for() >= QUIET_BEFORE_ASK:
                break
            time.sleep(POLL_S)
        link.request_dump()
        link.wait_quiet(quiet=1.0, timeout=CAPTURE_MAX_S)
        print(f"    program {program}: {len(link.messages)} messages so far")
    return finish(link, "scan", path,
                  f"{args.slots} consecutive slots at Scanner's cadence — "
                  f"SETTLE={SETTLE_S}s, QUIET_BEFORE_ASK={QUIET_BEFORE_ASK}s. "
                  "The gaps between the recalls are the point.")


def cmd_all(link: Link, args) -> int:
    """All four, prompted, in the order that wastes the least of a session.

    `recall` first because it sets ConfigToMidi and proves the link before
    anything depends on it. `frontpanel` last because it is the only one that
    needs a person to do something, so everything before it can run while you
    read the output.
    """
    worst = 0
    for name, fn in (("recall", cmd_recall), ("collision", cmd_collision),
                     ("scan", cmd_scan), ("frontpanel", cmd_frontpanel)):
        try:
            input(f"\n  [ENTER] to run `{name}`, or Ctrl-C to stop here. ")
        except (EOFError, KeyboardInterrupt):
            print("\n  stopped.")
            return worst
        link.reset()
        worst = max(worst, fn(link, args))
    print("\n  All four captured. `verify` them before you unplug — it costs "
          "nothing and\n  it is the last chance to notice a bad one while the "
          "instrument is still here.\n")
    return worst


# ══ verify ════════════════════════════════════════════════════════════════════

#: Captures whose SUSPECT verdict is a DOCUMENTED FINDING and not a fault.
#:
#: THE ADVICE WAS THE DANGEROUS PART. `verify` ended with "re-record them at the
#: instrument; a corpus that lies is worse than no corpus" — and for all three of
#: these, re-recording would either be impossible or would destroy the evidence.
#: `keyboard-classic-play` is the sharpest case: the verifier wants a CC 74 that
#: this instrument DOES NOT SEND in that mode on that port, so the absence IS the
#: measurement, and somebody following the instruction would go hunting for a
#: slide that cannot exist. A verifier that cannot tell "this capture is broken"
#: from "this capture recorded something surprising" argues for deleting exactly
#: the captures that were hardest to get.
#:
#: Each entry cites what makes the verdict expected. If one of these ever reads
#: OK, that is itself reported — an expectation that quietly stops applying is
#: the same failure as an assertion that stops being reachable.
EXPECTED_SUSPECT = {
    "front-panel-change":
        "the announcement is INVISIBLE HERE, not absent. An unsolicited "
        "collection opens ON the first `ccStream`, deliberately, because that "
        "is what captures the whole dump rather than the part after we "
        "noticed — and the ~20-message announcement precedes it. A "
        "trigger-based capture cannot see what comes before its trigger.",
    "keyboard-classic-play":
        "`classic MIDI` on the PLAY port sends no control change whatsoever — "
        "notes, channel pressure and a little bend on channel 1, which is "
        "plain MIDI 1.0 and exactly what asking for classic MIDI ought to "
        "mean. The missing CC 74 is the FINDING; there is no slide to go and "
        "play. CLAUDE.md, 'NEITHER PORT IS A SUPERSET OF THE OTHER'.",
}


def cmd_verify(args) -> int:
    """Replay every committed capture. No hardware, no port, no instrument."""
    paths = [Path(p).resolve() for p in args.paths]
    if not paths:
        # BOTH directories. The performances are captures like any other and
        # `verdict` has judged a keyboard scenario since before there was one to
        # judge; leaving them out would be a corpus check that silently skipped
        # the only files in the tree containing a note-on.
        paths = sorted(CORPUS.glob("*.json")) + sorted(PERFORMANCES.glob("*.json"))
        if REFERENCE.exists():
            paths.append(REFERENCE)
    if not paths:
        print(f"nothing to verify — {CORPUS.relative_to(ROOT)} and "
              f"{PERFORMANCES.relative_to(ROOT)} are empty and "
              f"{REFERENCE.name} is missing.")
        return 1

    bad = 0
    for path in paths:
        capture = load_capture(path)
        result = replay(capture)
        print()
        for line in describe(capture, result):
            print(line)
        scenario = capture["head"].get("scenario", capture["scenario"])
        good, why = verdict(scenario, capture, result)
        expected = EXPECTED_SUSPECT.get(path.stem)
        if why:
            if good:
                print(f"  OK: {why}")
                if expected:
                    # It was listed as expected-suspect and now reads clean:
                    # either the capture was re-recorded or the verifier moved.
                    # Either way the entry is stale, and a stale exemption is
                    # how a real fault gets waved through later.
                    print(f"  ...but {path.stem} is listed as EXPECTED-SUSPECT "
                          f"and no longer reads that way. Remove the entry.")
            elif expected:
                print(f"  EXPECTED: {why}")
                print(f"    ^ not a fault — {expected}")
            else:
                print(f"  SUSPECT: {why}")
                bad += 1
        else:
            # The reference capture, and anything else this script did not
            # record. Judging it against a scenario's expectations would be
            # making one up: it is a single volunteered dump, not a double
            # burst, and calling it SUSPECT for that would be noise.
            print("  no verdict — not one of the four scenarios. Read the "
                  "decode above.")
    print()
    if bad:
        print(f"  {bad} capture(s) look wrong. Re-record them at the instrument; "
              "a corpus that\n  lies is worse than no corpus, because everything "
              "downstream is asserted against it.")
    return 1 if (bad and args.strict) else 0


# ══ main ══════════════════════════════════════════════════════════════════════

def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "scenario",
        choices=["recall", "frontpanel", "collision", "scan", "keyboard",
                 "all", "verify"])
    parser.add_argument("paths", nargs="*",
                        help="verify: captures to replay (default: the whole corpus)")
    parser.add_argument("--bank", type=int, default=30,
                        help="wire bank, 0-127 (default 30 — the factory bank, "
                             "which the Osmose displays as 31)")
    parser.add_argument("--program", type=int, default=7,
                        help="wire program of the preset under test (default 7)")
    parser.add_argument("--park", type=int, default=0,
                        help="wire program to load FIRST, so the recall under "
                             "test is a real change (default 0)")
    parser.add_argument("--slots", type=int, default=4,
                        help="scan: how many consecutive slots (default 4)")
    parser.add_argument("--delay", type=float, default=COLLISION_DELAY_S,
                        help=f"collision: seconds between the dump request and "
                             f"the recall (default {COLLISION_DELAY_S})")
    parser.add_argument("--seconds", type=float, default=45.0,
                        help="frontpanel/keyboard: how long to wait for you, "
                             "and for keyboard how long to record (default 45)")
    parser.add_argument("--mode", choices=["mpe", "classic", "polyat", "multi"],
                        help="keyboard: the instrument's `External MIDI Mode`. "
                             "REQUIRED for a keyboard capture, because that "
                             "setting changes the wire and cannot be read from "
                             "it — if you do not write it down here, nothing "
                             "ever can")
    parser.add_argument("--wire", choices=["auto", "haken", "play"], default="auto",
                        help="keyboard: which of the two ports this is, for the "
                             "filename. Only needed when the port's name does "
                             "not say (default: work it out)")
    parser.add_argument("--no-config-to-midi", dest="config_to_midi",
                        action="store_false",
                        help="do not set the ConfigToMidi flag. Without it there "
                             "is no double burst; `frontpanel` never sets it "
                             "regardless, because it sends nothing at all")
    parser.add_argument("--no-preflight", dest="preflight", action="store_false",
                        help=f"skip the {PREFLIGHT_S:.0f}s listen that catches a "
                             "surface app still driving the instrument")
    parser.add_argument("--port", default=None,
                        help="name the Haken port by substring, when the "
                             "device's ports are not named the way "
                             "wire/ports.py expects (e.g. 'Osmose Port 2'). "
                             "Still a NAME — an index is never used")
    parser.add_argument("--force", action="store_true",
                        help="replace a capture that already exists")
    parser.add_argument("--strict", action="store_true",
                        help="verify: exit non-zero if any capture looks wrong")
    args = parser.parse_args()

    if args.scenario == "verify":
        return cmd_verify(args)

    if args.park == args.program:
        raise SystemExit(f"--park and --program are both {args.program}; the "
                         "recall under test would not change anything.")

    link = Link(args.port)
    print(f"\n  port: {link.port_name}")
    try:
        refuse_if_busy(link, preflight=args.preflight)
        link.reset()
        return {"recall": cmd_recall, "frontpanel": cmd_frontpanel,
                "collision": cmd_collision, "scan": cmd_scan,
                "keyboard": cmd_keyboard,
                "all": cmd_all}[args.scenario](link, args)
    except KeyboardInterrupt:
        print("\n  interrupted. Nothing was written; the instrument was left "
              "wherever the last\n  recall put it, and no configuration was "
              "changed except ConfigToMidi.")
        return 130
    finally:
        link.close()


if __name__ == "__main__":
    raise SystemExit(main())
