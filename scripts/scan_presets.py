#!/usr/bin/env python3
"""Build the preset database by walking the Osmose's banks.

    python3 scripts/scan_presets.py --bank 30        # one bank, ~4 min
    python3 scripts/scan_presets.py --factory        # banks 30-34
    python3 scripts/scan_presets.py --all            # playlists too

Takes over the panel with a progress display while it runs.

WHY THIS HAS TO EXIST: preset names cannot be read in bulk. The only way to
learn one is to LOAD the preset and ask the device what it now holds, so a
scan is a few hundred preset loads at roughly two seconds each. pachde-CHEM
warns a full scan "can take nearly an hour on Osmose", and that matches: the
529 factory presets are 20-30 minutes.

It is also audible. Every step genuinely loads the preset, so the synth
changes sound several hundred times. Do not run it while playing.

Resumable: every preset is checkpointed to the database as it is read, and a
re-run skips whatever is already there. An interruption costs one preset, not
the run.

WHICH PORT, AND WHY ONLY ONE. **The HAKEN port, for both directions, with no
flag to choose otherwise.** A scan is `select_preset` + `configToMidi` + a
651-message configuration, several hundred times over; every one of those is
the Haken protocol, and the play port carries no configuration at all and does
not take MIDI in. `--port play` would be an option to scan nothing.

**AND, UNLIKE THE PROBES, IT DOES NOT OPEN THE PLAY PORT TO LISTEN.** The rule
those follow — a reply on a port nobody opened reads exactly like silence — is
about a question whose answer is a judgement about silence. This is not one.
Every slot's dump has arrived on the Haken port for every one of ~640 slots, an
empty slot is decided by a FINGERPRINT of an answer that did arrive rather than
by an absence, and a slot that answered nothing at all is a broken scan and
loud about it. There is nothing here for a second listener to disambiguate, and
what it would cost is real: draining a second port inside a 4 ms loop that is
already running the tightest thing in this repository, for traffic — a keybed
nobody is playing, during a scan that nobody should be playing through — that
would be counted and discarded. If a scan ever DOES go quiet in a way that
needs explaining, `sniff_inbound.py` is the thing to run beside it.

Created 2026-07-27.
"""

import argparse
import os
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.core.engine import SCAN_LOCK  # noqa: E402
from osmose.core.scanner import Scanner  # noqa: E402
from osmose.store.presets import DB_PATH, PresetDatabase  # noqa: E402
from osmose.wire import haken  # noqa: E402
from osmose.wire.dump import decode  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN  # noqa: E402

# Banks 0-29 are playlists (whatever you put in them); 30-34 are factory and
# the Expansion 01 content. See docs/OSMOSE_MIDI_PROTOCOL.md.
FACTORY_BANKS = [30, 31, 32, 33, 34]
PLAYLIST_BANKS = list(range(30))

# A dump arrives as one burst; this much silence means it is over.
QUIET = 0.7


class Link:
    """One MIDI connection to the Osmose's HAKEN port, for loading and reading.

    The play port is deliberately not opened — see the module docstring. A scan
    is the one thing here whose negative ("this slot is empty") is decided by
    comparing an answer that DID arrive rather than by an absence.
    """

    def __init__(self) -> None:
        import rtmidi

        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        outs, ins = self.out.get_ports(), self.inp.get_ports()
        target_out, target_in = OSMOSE_HAKEN.match(outs), OSMOSE_HAKEN.match(ins)
        if not target_out or not target_in:
            raise SystemExit(f"no Osmose Haken port.\n  out: {outs}\n  in:  {ins}")
        self.out.open_port(outs.index(target_out), name="scan")
        self.inp.open_port(ins.index(target_in), name="scan")
        self.inp.ignore_types(sysex=False, timing=True, active_sense=True)
        self.port_name = target_in
        # NAMED HERE RATHER THAN BY THE CALLER, so the port is stated the
        # moment it is opened and not whenever somebody remembers to print it.
        print(f"port haken  in  : {target_in}")
        print(f"port haken  out : {target_out}   <- 640 recalls go here")
        print("port play       : not opened, deliberately — see the docstring",
              flush=True)
        self._pending: list = []
        self._on_dump = None
        self._last = 0.0

    # The three methods osmose.core.scanner.Scanner drives, matching
    # device/osmose.py's names so one state machine serves both.

    def select_preset(self, bank: int, program: int) -> None:
        while self.inp.get_message():
            pass                    # anything still arriving is the last slot's
        for message in haken.select_preset(bank, program):
            self.out.send_message(message.bytes())

    def request_state(self, on_dump) -> bool:
        while self.inp.get_message():
            pass
        self.out.send_message(haken.request_config_dump().bytes())
        self._pending, self._on_dump = [], on_dump
        self._last = time.time()
        return True

    def poll(self) -> None:
        """Drain the port. Called from the scan loop, never blocking on MIDI.

        A dump arrives as one continuous burst, so QUIET seconds of silence
        after at least one message means it is whole.
        """
        if self._on_dump is None:
            return
        got = False
        while True:
            item = self.inp.get_message()
            if item is None:
                break
            got = True
            try:
                self._pending.append(mido.Message.from_bytes(item[0]))
            except (ValueError, IndexError):
                pass
        if got:
            self._last = time.time()
        elif self._pending and time.time() - self._last > QUIET:
            messages, callback = self._pending, self._on_dump
            self._pending, self._on_dump = [], None
            callback(decode(messages))

    def close(self) -> None:
        self.out.close_port()
        self.inp.close_port()


def read_current(link, timeout: float = 6.0):
    """One dump of whatever the device holds right now, or None.

    Read before the first slot is selected. An empty slot leaves the previous
    preset loaded, so without knowing what that was, the first slot of a run
    is recorded as holding it.
    """
    holder = {}
    link.request_state(lambda dump: holder.setdefault("dump", dump))
    started = time.time()
    while "dump" not in holder and time.time() - started < timeout:
        link.poll()
        time.sleep(0.004)
    return holder.get("dump")


# ── The on-screen progress display ────────────────────────────────────────────

PROGRESS_QML = """
import QtQuick 2.15
import QtQuick.Window 2.15

Window {
    id: win
    visible: true
    // Sized here as well as from Python: with no window manager nothing else
    // will ever give this window a size.
    x: 0
    y: 0
    width: 1280
    height: 400
    flags: Qt.FramelessWindowHint
    color: "#090705"
    title: "Scanning presets"

    property real fraction: 0
    property string heading: ""
    property string detail: ""
    property string eta: ""

    Column {
        anchors.centerIn: parent
        width: parent.width * 0.72
        spacing: 22

        Text {
            text: "READING PRESETS"
            color: "#99908A"
            font { pixelSize: 15; letterSpacing: 4; weight: Font.DemiBold }
        }

        Text {
            width: parent.width
            text: win.heading
            color: "#EEE6E0"
            elide: Text.ElideRight
            font { pixelSize: 40; weight: Font.Medium }
        }

        Rectangle {
            width: parent.width
            height: 10
            radius: 5
            color: "#191512"
            Rectangle {
                width: Math.max(0, Math.min(1, win.fraction)) * parent.width
                height: parent.height
                radius: parent.radius
                color: "#C46949"
                Behavior on width { NumberAnimation { duration: 160 } }
            }
        }

        Row {
            width: parent.width
            Text {
                text: win.detail
                color: "#99908A"
                font { pixelSize: 16 }
            }
            Item { width: parent.width - 260; height: 1 }
            Text {
                text: win.eta
                color: "#5A5450"
                font { pixelSize: 16 }
            }
        }
    }
}
"""


class Display:
    """Fullscreen progress on the panel. Falls back to stdout when headless.

    EVERY Qt call here is guarded. A scan is twenty minutes of the instrument
    and the display is decoration on top of it — when the X server went away
    mid-scan, QGuiApplication aborted the process and took the run with it at
    72/128. Now the window is dropped and the scan carries on in the terminal.
    """

    def __init__(self, enabled: bool = True):
        self.window = None
        self.app = None
        if not enabled or not os.environ.get("DISPLAY"):
            return
        # PySide6 DIRECTLY, where this went through `osmose_ui.qtcompat` — the
        # shim that let one codebase run on Qt 5 and Qt 6, and that went with
        # v1 at B7. There is one binding now; the Pi runs Qt 6.11.1.
        try:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QGuiApplication
            from PySide6.QtQml import QQmlComponent, QQmlEngine
        except ImportError:
            return
        try:
            self.app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
            engine = QQmlEngine()
            component = QQmlComponent(engine)
            component.setData(PROGRESS_QML.encode(), QUrl())
            if component.errors():
                print("progress display unavailable:", component.errors()[0].toString(),
                      file=sys.stderr)
                return
            self.window = component.create()
            self._engine, self._component = engine, component   # keep alive
            if self.window is not None:
                # Explicit geometry, because THE SESSION RUNS NO WINDOW MANAGER.
                # showFullScreen() asks the WM to resize us and there is nobody
                # listening, so a Window declaring no size was mapped at
                # effectively zero and the progress display never appeared.
                self.window.setX(0)
                self.window.setY(0)
                self.window.setWidth(1280)
                self.window.setHeight(400)
                # Blank the pointer. The app does this for its own window via
                # ui/cursor.py, but this progress window is a different window
                # in a different process, so it inherits nothing — the arrow
                # sat in the middle of the scan display for the whole run.
                # Unconditionally blank rather than reusing CursorPolicy: there
                # is nothing to interact with here, so a mouse arriving is not
                # a reason to show a pointer.
                try:
                    from PySide6.QtCore import Qt
                    from PySide6.QtGui import QCursor
                    self.window.setCursor(QCursor(Qt.BlankCursor))
                except Exception:  # noqa: BLE001,S110 — decoration only
                    pass
                self.window.show()
        except Exception as error:      # noqa: BLE001 — see the class docstring
            print(f"progress display unavailable: {error}", file=sys.stderr)
            self.window = self.app = None

    def update(self, fraction, heading, detail, eta) -> None:
        bar = int(fraction * 40)
        # Both variable fields PADDED, because this is one line redrawn with a
        # bare \r and nothing erases it. The opening "starting at..." line is
        # the longest one the run will print, so without this its tail sits
        # under every line after it.
        print(f"\r  [{'#' * bar}{'.' * (40 - bar)}] {detail:<54}  {eta}   "
              f"{heading[:28]:<28}", end="", flush=True)
        if self.window is None:
            return
        try:
            self.window.setProperty("fraction", fraction)
            self.window.setProperty("heading", heading)
            self.window.setProperty("detail", detail)
            self.window.setProperty("eta", eta)
            if self.app is not None:
                from PySide6.QtCore import QCoreApplication, QEventLoop
                QCoreApplication.processEvents(QEventLoop.AllEvents, 20)
        except Exception as error:      # noqa: BLE001
            print(f"\nprogress display lost ({error}); continuing headless",
                  file=sys.stderr)
            self.window = self.app = None

    def close(self) -> None:
        print()
        try:
            if self.window is not None:
                self.window.close()
        except Exception:  # noqa: BLE001,S110 — closing a window that is going away
            pass


def humanise(seconds: float) -> str:
    if seconds < 0 or seconds > 86400:
        return "--:--"
    return f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"


def progress(scanner, now: float | None = None):
    """The four fields of the progress display, ALL DESCRIBING ONE SLOT.

    THE LINE REPORTS THE SLOT JUST FINISHED, and it has to, because the name
    is the only thing on it that cannot be known in advance. `Scanner.index`
    is the count of slots COMPLETED, so `scanner.slot` — `slots[index]` — is
    the one ABOUT TO BE READ, while `current_name`, `found` and `empty` all
    describe the one just read. Printing the two side by side put the name of
    program 76 beside the words "prog 77":

        77/128  bank 34 prog 77  77 found, 0 empty  ...  the analog

    where `the analog` is at program 76 and the database had it right.
    Everything else on that line — the count, `found`, `empty`, the bar and the
    ETA — already described work COMPLETED; only the address looked forward, so
    the address is what moves. Reporting the slot STARTING instead would mean
    showing no name at all for the ~2s each slot takes, and would still leave
    every counter beside it describing something else.

    This matters more than a cosmetic misalignment usually would: this readout
    is what somebody watches while diagnosing a suspected off-by-one in preset
    addressing, which is a fault this project has genuinely had. A display that
    lies by one during an investigation into being out by one is worse than no
    display at all.

    Before the first slot completes there is nothing read to report, so that
    line says so in as many words rather than borrowing the shape of the others.
    """
    done, total = scanner.index, scanner.total
    if not done:
        bank, program = scanner.slot or (0, 0)
        return (scanner.fraction, "…",
                (f"0/{total}   starting at bank {bank} prog {program}   "
                 f"0 found, 0 empty"),
                "ETA --:--")            # not "00:00": nothing is known yet
    bank, program = scanner.slots[done - 1]
    return (scanner.fraction,
            scanner.current_name or "(empty)",
            (f"{done}/{total}   read bank {bank} prog {program}   "
             f"{scanner.found} found, {scanner.empty} empty"),
            "ETA " + humanise(scanner.eta_seconds(now)))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--bank", type=int, action="append", help="scan this bank (repeatable)")
    group.add_argument("--factory", action="store_true", help="banks 30-34")
    group.add_argument("--all", action="store_true", help="playlists and factory")
    parser.add_argument("--programs", type=int, default=128, help="slots per bank to try")
    parser.add_argument("--rescan", action="store_true", help="re-read presets already known")
    parser.add_argument("--no-display", action="store_true", help="terminal output only")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args()

    if args.all:
        banks = PLAYLIST_BANKS + FACTORY_BANKS
    elif args.factory:
        banks = FACTORY_BANKS
    elif args.bank:
        banks = args.bank
    else:
        banks = [30]
        print("no bank given — scanning bank 30 only. --factory for all of them.")

    db = PresetDatabase.load(args.db)
    if not db.trustworthy:
        print(f"could not open {db.url}. Nothing has been written; fix the "
              f"database or set OSMOSE_DB_URL and try again.", file=sys.stderr)
        return 3
    link = Link()               # names every port it opened, as it opens them
    print(f"database: {db.url}  ({db.count()} already known)")

    # Tell the running surface to keep its hands off: two clients interleaving
    # configToMidi requests would corrupt both captures.
    SCAN_LOCK.write_text(str(os.getpid()))
    display = Display(enabled=not args.no_display)

    known = db.scanned_slots()
    todo = [(b, p) for b in banks for p in range(args.programs)
            if args.rescan or (b, p) not in known]
    total = len(todo)
    print(f"{total} slots to read across {len(banks)} bank(s). "
          f"Ctrl-C is safe — progress is saved as it goes.\n")

    stop = False

    def on_signal(_sig, _frame):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, on_signal)

    started = time.time()
    # The same state machine the panel's own scan runs, so the awkward part —
    # load, settle, dump, decode, checkpoint — exists in exactly one place.
    scanner = Scanner(db, save_path=args.db)
    scanner.begin(todo, now=started)

    # Read what is loaded before touching anything, so the first slot is not
    # mistaken for holding it. An empty slot never blanks the name.
    holding = read_current(link)
    if holding is not None:
        scanner.seed(holding)
        print(f"currently loaded: {holding.preset_name!r}")
    try:
        shown = -1
        while scanner.pump(link, now=time.time()):
            if stop:
                scanner.cancel()
                break
            link.poll()             # non-blocking; feeds the pending dump back
            # Only when the slot actually changes. The loop runs every 4ms, and
            # redrawing the progress line each time wrote 289KB of terminal
            # output for a five-slot probe.
            if scanner.index != shown:
                shown = scanner.index
                display.update(*progress(scanner, now=time.time()))
            time.sleep(0.004)       # the only sleep: keeps the poll off a spin
        # THE LAST SLOT NEVER GOT A LINE. `pump` returns False on the very call
        # that records the final slot, so the loop exits before the body can
        # draw it and the display finished on "127/128" while the summary
        # underneath said 128 — one more way for this readout to be out by one.
        if scanner.index != shown:
            display.update(*progress(scanner, now=time.time()))
    finally:
        display.close()
        link.close()
        SCAN_LOCK.unlink(missing_ok=True)
        # Nothing to flush — every slot committed as it was read. The export
        # is refreshed so the readable copy in git keeps up.
        db.export_json()

    elapsed = time.time() - started
    print(f"\n{'stopped' if stop else 'done'} after {humanise(elapsed)} — "
          f"{scanner.found} presets, {scanner.empty} empty slots")
    print(f"database now holds {db.count()} presets: {db.url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
