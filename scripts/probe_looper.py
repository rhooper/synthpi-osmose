#!/usr/bin/env python3
"""Does the instrument accept its own performance back? The looper's first
rung, as its own harness — docs/superpowers/specs/
2026-08-05-looper-sequencer-design.md §3.

    python3 scripts/probe_looper.py verify              # NO HARDWARE
    python3 scripts/probe_looper.py record --seconds 8 --yes  # THE REAL THING

`verify` drives `osmose.core.looper.Recorder`/`strip_forbidden`/`Player`
against the committed corpus captures (`tests/fixtures/keyboard/`,
`tests/fixtures/looper/`) through a fake transport — no MIDI backend, no
port, nothing sent anywhere. It is what `tests/test_looper.py` already
proves in the suite; running it here is a second, human-readable account of
the same claim, not a second implementation of it.

`record` is the real experiment §3 exists to answer. It opens the actual
Haken port through this project's own `core.driver.build_router`/`Driver` —
the identical objects the panel app uses, not a re-implementation — records
`--seconds` of whatever is played, strips it through the same
`strip_forbidden` the engine calls, and plays it straight back on the same
port. **THIS TRANSMITS TO THE INSTRUMENT.** Nothing here changes a preset,
writes configuration, or holds SCAN_LOCK longer than the recording+playback
window, but a played-back performance is real MIDI reaching the sound
engine — the reason `--yes` is required, the same convention every other
probe in this directory uses for anything beyond a read.

WHICH PORT, AND WHY THERE IS NO CHOICE. Everything here is the HAKEN port —
`core.driver.HAKEN`, `Recorder.feed` fed exactly where `Engine._on_message`
feeds it (mirroring `Keyboard.feed`, never the KEYS port's `Keyboard.strike`
path) — because the play port takes no MIDI in at all, measured and
recorded throughout this project's own trap list.

SAFETY, RESTATED FROM `osmose/core/looper.py`'s OWN HEADER: every message
this probe plays back has passed through `strip_forbidden` — CC 117/114 on
any channel, and channel 15/16, both refused — and playback runs through
the real `Driver.send()`, which is `RecallGate`/`OutboundHold`-gated exactly
as the panel app's own playback is. `SCAN_LOCK` is held for the whole
record+play window so the panel's own idle poll (if it happens to be
running) does not interleave a configuration request with either half.

Created 2026-08-05, alongside the first rung itself.
"""

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from osmose.core.driver import HAKEN, Driver, build_router  # noqa: E402
from osmose.core.looper import (  # noqa: E402
    MEMBER_CHANNELS,
    Player,
    Recorder,
    note_onsets,
    strip_forbidden,
)
from osmose.wire.router import Router  # noqa: E402
from osmose.wire.transport import NullTransport  # noqa: E402

#: The same lock the scanner, the idle poll and every other probe that opens
#: the real port takes. Two clients interleaving configuration requests
#: corrupts both captures; this probe never sends one, but holding it stops
#: the panel app's own idle poll from opening a collection mid-recording.
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

#: How often to poll the port while recording or playing back. Fast enough
#: that a 100 msg/s performance loses nothing between polls, cheap enough
#: that the loop does not become the bottleneck.
POLL_PERIOD_S = 0.005


def report(take, label: str) -> None:
    """What a take contains, in the terms this whole design cares about."""
    onsets = note_onsets(take)
    channels = sorted({getattr(m, "channel", None) for m, _at in take.events}
                      - {None})
    print(f"  {label}: {len(take)} messages, {take.duration_s:.2f}s, "
          f"{len(onsets)} note onsets, channels {channels}")


def _notes_left_sounding(take) -> list:
    """Every member-channel note-on in `take` with no matching release
    before it ends — what `Player.stop()`'s own `_silence_active` sends a
    cleanup note-off for when a take (or a truncated slice of a real
    capture) finishes still holding one, fixed 2026-08-06. Mirrors
    `tests/test_looper.py`'s own helper of the same name — a small,
    file-local restatement of `Player._remap`'s note-on/note-off tracking,
    valid because every take here plays through a PRIVATE, uncontended
    pool (`Player()` with no pool argument), so a note-on always keeps its
    own recorded channel."""
    member = set(MEMBER_CHANNELS)
    active: dict[int, object] = {}
    for message, _offset in take.events:
        channel = getattr(message, "channel", None)
        if channel not in member:
            continue
        if message.type == "note_on" and message.velocity != 0:
            active[channel] = message
        elif message.type == "note_off" or (message.type == "note_on"
                                             and message.velocity == 0):
            active.pop(channel, None)
    return [note_on.copy(velocity=0) for note_on in active.values()]


# ══ verify — NO HARDWARE ══════════════════════════════════════════════════

def _verify_one(name: str, data: dict) -> tuple[int, int, int, int]:
    """Feed one capture's messages through Recorder -> strip -> Player, over
    a fake transport. Returns (raw, stripped, sent, cleanup) — `cleanup` is
    how many of `sent` are `Player.stop()`'s own end-of-take cleanup
    note-offs (see `_notes_left_sounding`), never part of `stripped` since
    they are synthesised, not recorded."""
    import mido

    class Wire(NullTransport):
        label = "wire"
        port_name = "wire"

        def __init__(self) -> None:
            self._open = True
            self.sent: list = []

        @property
        def is_open(self) -> bool:
            return self._open

        def send(self, message) -> None:
            self.sent.append(message)

        def poll(self) -> list:
            return []

    rec = Recorder()
    rec.begin(0.0)
    last_at = 0.0
    for at, raw in data["messages"]:
        last_at = at
        rec.feed(mido.Message.from_bytes(bytes(raw)), at)
    raw_take = rec.end(last_at + 0.1)
    take = strip_forbidden(raw_take)

    router = Router()
    wire = Wire()
    router.add(HAKEN, wire)
    driver = Driver(router)
    player = Player()
    player.play(driver, take, 1000.0)
    player.pump(driver, 1000.0 + take.duration_s + 1.0)

    print(f"\n{name}")
    report(raw_take, "recorded")
    report(take, "stripped")
    print(f"  replayed: {len(wire.sent)} messages sent to Driver.send")
    cleanup = _notes_left_sounding(take)
    if cleanup:
        plural = "" if len(cleanup) == 1 else "s"
        print(f"  ended mid-note: {len(cleanup)} note{plural} still sounding "
              "at the end — Player.stop()'s own cleanup silenced "
              f"{'it' if len(cleanup) == 1 else 'them'}")
    forbidden = [m for m in wire.sent
                if m.type == "control_change" and m.control in (117, 114)]
    editor = [m for m in wire.sent if getattr(m, "channel", None) in (14, 15)]
    if forbidden or editor:
        print(f"  ** FAILED: {len(forbidden)} forbidden CC + {len(editor)} "
              "editor-channel messages reached Driver.send **")
    return len(raw_take), len(take), len(wire.sent), len(cleanup)


def cmd_verify(_args) -> int:
    """Record -> strip -> replay every committed capture this project has,
    against a fake transport. What `tests/test_looper.py` already proves in
    the suite; this is a second, human-readable account of the same claim."""
    import json

    fixtures = [
        (ROOT / "tests/fixtures/keyboard/keyboard-mpe-haken.json"),
        (ROOT / "tests/fixtures/keyboard/keyboard-classic-haken.json"),
    ]
    looper_fixtures = ROOT / "tests/fixtures/looper"
    if looper_fixtures.is_dir():
        fixtures.extend(sorted(looper_fixtures.glob("keyboard-*-haken.json")))

    bad = 0
    for path in fixtures:
        if not path.is_file():
            print(f"skipping {path} — not committed here", file=sys.stderr)
            continue
        data = json.loads(path.read_text())
        _raw_n, stripped_n, sent_n, cleanup_n = _verify_one(path.stem, data)
        if sent_n != stripped_n + cleanup_n:
            bad += 1

    print(f"\n{len(fixtures) - bad} capture(s) verified clean.")
    return 1 if bad else 0


# ══ record — THE REAL THING ═══════════════════════════════════════════════

def cmd_record(args) -> int:
    if not args.yes:
        print("This connects to the REAL Haken port, records "
              f"{args.seconds}s of whatever is played, and then TRANSMITS "
              "it straight back to the instrument.\n"
              "Pass --yes once you have read this file's own header.",
              file=sys.stderr)
        return 2

    if SCAN_LOCK.exists():
        print(f"{SCAN_LOCK} exists — something else is driving the Osmose.",
              file=sys.stderr)
        return 2

    router = build_router()
    router.open_all()
    transport = router.get(HAKEN)
    if transport is None or not transport.is_open:
        print("no Haken port — is the Osmose plugged in, and its MIDI/Thru "
              "switch set to MIDI?", file=sys.stderr)
        return 2

    driver = Driver(router)
    recorder = Recorder()
    SCAN_LOCK.write_text(f"{os.getpid()}\n")
    print(f"  port: {getattr(transport, 'port_name', HAKEN)}")
    print(f"  lock: {SCAN_LOCK} held for the whole record+play window\n")

    try:
        print(f"recording {args.seconds}s — play something on the Osmose now")
        recorder.begin(time.monotonic())
        started = time.monotonic()
        while time.monotonic() - started < args.seconds:
            now = time.monotonic()
            for message, key in router.poll():
                if key == HAKEN:
                    recorder.feed(message, now)
            time.sleep(POLL_PERIOD_S)
        raw_take = recorder.end(time.monotonic())
        take = strip_forbidden(raw_take)
        report(raw_take, "recorded")
        report(take, "stripped")

        if len(take) == 0:
            print("\nnothing to play back — the take was empty (or entirely "
                  "forbidden traffic).")
            return 0

        print("\nplaying it back now")
        player = Player()
        player.play(driver, take, time.monotonic())
        held_ticks = 0
        while player.playing:
            now = time.monotonic()
            router.poll()               # drain the port; nothing is kept
            if driver.silent:
                held_ticks += 1
            player.pump(driver, now)
            time.sleep(POLL_PERIOD_S)
        if held_ticks:
            print(f"  (playback paused for {held_ticks} poll(s) while "
                  "Driver.silent was true, and resumed on its own)")
        print(f"  played back {len(take)} messages over {take.duration_s:.2f}s")
        return 0
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        return 130
    finally:
        router.close_all()
        SCAN_LOCK.unlink(missing_ok=True)


# ══ Entry ═══════════════════════════════════════════════════════════════════

def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["verify", "record"])
    parser.add_argument("--seconds", type=float, default=8.0,
                        help="record: how long to record (default 8)")
    parser.add_argument("--yes", action="store_true",
                        help="record: actually transmit the take back — "
                             "read this file's own header first")
    args = parser.parse_args()

    if args.command == "verify":
        return cmd_verify(args)
    return cmd_record(args)


if __name__ == "__main__":
    raise SystemExit(main())
