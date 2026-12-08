################################################################################
# test_engine.py — the composition root, against a fake instrument at fake time.
#
# This is `tests/test_midi_link.py` ported whole, test for test and name for
# name. That file is the specification of everything the Qt/MIDI seam does with
# a device that will not stop talking: an Osmose got stuck emitting a complete
# config dump about once a second — 34 in 30 seconds, measured — where the
# design intends one per preset change, and every applied dump makes the whole
# detail bay re-read its model and re-animate, so the panel flickered
# continuously and was reported as a HARDWARE FAULT.
#
# ─── WHAT CHANGED IN THE PORTING, AND WHY IT IS SHORTER ──────────────────────
#
# Nothing here builds a QGuiApplication, patches the `time` module, or drives a
# QTimer. `now` is an argument to `engine.tick()`, so a `Panel` advances the
# clock by hand and one line of the harness replaces v1's monkeypatched `time`
# module. An eight-second backstop is exercised in microseconds and a
# twenty-minute scan in a few hundred ticks.
#
# EVERY DUMP HERE ARRIVES AS REAL MESSAGES ON A REAL COLLECTOR. v1's first
# twenty-three tests hand a constructed `Dump` straight to `_apply_dump`, which
# is the right altitude for the rate limiter and skips the one thing half this
# file is about: WHEN a burst was opened, relative to the question it is
# supposed to answer. There is no `_apply_dump` seam here — the test plays the
# device's side of the wire and the engine finds out the same way it does on the
# bench.
#
# ─── DIVERGENCES FROM v1, DELIBERATE AND LISTED ──────────────────────────────
#
# Four tests below assert something different from their v1 namesake. Each says
# so in its own docstring; they are collected here so the list is one place:
#
#   test_a_storm_is_reported_periodically_not_per_dump
#       three reports over a 30 s storm, not two: the report is a plain 10 s
#       periodic starting with the engine, where v1 opens its window on the
#       first drop. Same cadence, different phase.
#   test_the_reading_indicator_gives_up_on_a_device_that_goes_quiet
#   test_a_resync_that_is_never_answered_gives_up_too
#       two patience intervals, not one. The conversation ALWAYS grants a
#       foreground wait its one retry; v1 gives up at once when its re-ask is
#       refused, which contradicts its own 15-line comment saying a refusal is
#       usually "a dump is already coming".
#   test_an_announcement_alone_still_teaches_the_database_the_name
#       the config behind it teaches the name, not the announcement itself.
#       Filing twenty messages as a statement about a preset would blank the six
#       macro labels, the author and the tags, because RECALL_ANSWER overwrites.
#   test_a_volunteered_dump_during_a_scan_spends_nothing
#       a scan CLEARS the outstanding wait rather than leaving it armed, so
#       there is no recall context left for a volunteered dump to spend.
################################################################################

import json
from pathlib import Path

import mido
import pytest

from osmose.core import engine as engine_module
from osmose.core import events as ev
from osmose.core import scanner as scanner_module
from osmose.core.driver import HAKEN, KEYS
from osmose.core.engine import Engine
from osmose.core.events import (
    PatchDetail,
    PresetIdentity,
    Ribbon,
    ScanProgress,
    Stale,
    ValuesChanged,
)
from osmose.core.modes import Mode
from osmose.core.timing import (
    HOTPLUG_PERIOD_S,
    IDLE_DUMP_PERIOD_S,
    IDLE_POLL_AFTER_S,
    RECALL_SILENCE_S,
    RING_DUMP_COOLDOWN_S,
    STORM_WINDOW_S,
    SYNC_PATIENCE_S,
    TICK_S,
)
from osmose.store.presets import Observation, PresetDatabase, Source
from osmose.wire import haken
from osmose.wire.router import Router
from osmose.wire.transport import NullTransport

INTERVAL = STORM_WINDOW_S


################################################################################
# The instrument's side of the wire
################################################################################

def config_messages(name: str, macro: str = "cutoff") -> list:
    """A full config dump in miniature: the streams that matter, in order.

    The real one is ~650 messages and the committed capture carries streams
    [0, 1, 5, 6, 12, 14, 15, 20] — `s_Name`, `s_ConText` and `s_Mat_Poke` among
    them, which are the three this code reads — and ends with the channel-16
    program change that terminates a dump.

    `macro` names the first macro, so that a label on screen says WHICH dump put
    it there: the database's prediction and the device's answer are otherwise
    indistinguishable.
    """
    text = (f"i={macro}_cutoff ii=resonance_filterReso\n"
            f"C=ST_PL_AC\nA=tester").encode("ascii")
    return [
        *haken.stream_bytes(haken.Stream.NAME, haken.encode_name(name)),
        *haken.stream_bytes(haken.Stream.CON_TEXT, text),
        *haken.mat_poke(haken.Mat.PRES_PED, 0),
        mido.Message("program_change", channel=haken.CH_CONFIG, program=0),
    ]


def announcement_messages(name: str) -> list:
    """The ~20-message announcement: a name, and nothing else.

    Twenty messages cannot hold the control text — `sData` packs two 7-bit bytes
    each and a ConText with six macro labels, the tags and the author runs past
    a hundred characters — so this is an announcement, not a state report.
    """
    return [*haken.stream_bytes(haken.Stream.NAME, haken.encode_name(name)),
            mido.Message("program_change", channel=haken.CH_CONFIG, program=0)]


def valued_messages(name: str, cc: int = 12, value: int = 99) -> list:
    """A full config dump that also says what a control is SET to."""
    return [
        *config_messages(name)[:-1],
        *haken.mat_poke(haken.Mat.RECI_TYPE, 6),
        haken.control(cc, value),                     # channel 1: macro_1
        mido.Message("program_change", channel=haken.CH_CONFIG, program=0),
    ]


def matrix_messages(name: str, row: int, col: int, value: int) -> list:
    """A full config dump that also reports one patch point.

    `haken.set_cell` builds the same `ccRow`/`ccCol`/`ccMatVal` trio the
    device itself sends when reporting what a patch point holds — the wire
    shape is identical either way, only the sender differs.
    """
    return [
        *config_messages(name)[:-1],
        *haken.set_cell(row, col, value),
        mido.Message("program_change", channel=haken.CH_CONFIG, program=0),
    ]


def says_nothing() -> list:
    """A config-shaped burst carrying no name, no text and no values.

    Substantive — it opens `s_Mat_Poke`, so it counts as a statement of state
    and can end a wait — while saying nothing any assertion in this file could
    notice. It is what the harness answers the startup handshake with.
    """
    return [*haken.mat_poke(haken.Mat.PRES_PED, 0),
            mido.Message("program_change", channel=haken.CH_CONFIG, program=0)]


def identity_messages(firmware: int = 1052, hardware: int = 6) -> list:
    """The three channel-16 CCs that say WHICH INSTRUMENT, RUNNING WHAT.

    On the real wire they precede the first `ccStream` — message 104 against
    132 in the committed capture — which is why a collection the device
    VOLUNTEERS never holds them: it opens ON that stream. Every builder above
    leaves them out for exactly that reason, so a bare `config_messages()` is
    the identity-less dump every front-panel preset change produces, and
    prefixing these models the solicited capture that was opened before the
    request left.
    """
    return [
        mido.Message("control_change", channel=haken.CH_CONFIG,
                     control=int(haken.CC.VERS_HI), value=firmware >> 7),
        mido.Message("control_change", channel=haken.CH_CONFIG,
                     control=int(haken.CC.VERS_LO), value=firmware & 0x7F),
        mido.Message("control_change", channel=haken.CH_CONFIG,
                     control=int(haken.CC.CVC_HIGH), value=hardware << 2),
    ]


def usage_messages(loads: dict[int, int] | None = None) -> list:
    """The `cc_txUsg_rxDis` trio: one ch16 cc114 per DSP, `32*dsp# + units`.

    On the real wire it rides in the preamble that answers a recall WE sent —
    `cc118, cc111=1, cc114 ×3, cc111=6, cc109` before the announcement's first
    `ccStream` — and in NO front-panel change and NO idle-poll answer, so
    every builder above leaves it out and a bare `config_messages()` is also
    the usage-less dump. Default loads are the committed recall answer's own:
    dsp1 84%, dsp2 72%, dsp3 76%.
    """
    loads = loads if loads is not None else {1: 21, 2: 18, 3: 19}
    return [mido.Message("control_change", channel=haken.CH_CONFIG,
                         control=int(haken.CC.TX_USAGE),
                         value=(dsp << 5) | units)
            for dsp, units in sorted(loads.items())]


class Wire(NullTransport):
    """An open transport whose device side the test plays by hand."""

    label = "wire"
    port_name = "wire"
    last_error = None

    def __init__(self) -> None:
        super().__init__()
        self.inbox: list = []
        self.sent: list = []
        self.performance = 0
        self._open = True
        self._gone = False

    @property
    def is_open(self) -> bool:
        return self._open

    def open(self) -> bool:
        if self._gone:
            return False
        self._open = True
        return True

    def close(self) -> None:
        self._open = False

    def unplug(self) -> None:
        """The cable comes out and STAYS out.

        `close()` alone does not model an unplug: `_hotplug` reopens anything it
        finds closed, so the very next hotplug tick puts the device back. What
        tells the engine a port has actually gone is `gone()` — rtmidi keeps
        handing out a dead port, so the driver compares the name it holds
        against the live list rather than trusting `is_open`.
        """
        self._gone = True
        self._open = False

    def gone(self) -> bool:
        return self._gone

    def poll(self) -> list:
        got, self.inbox = self.inbox, []
        return got

    def send(self, message) -> None:
        # Recorded, so a test can assert what actually reached the port. The
        # clock's System Real-Time messages are invisible any other way.
        self.sent.append(message)


################################################################################
# The shell, at fake time
################################################################################

class Panel:
    """Everything `osmose/qt/` will be, in forty lines and with no Qt.

    Two QTimers become `tick()` and `pulse()`, and the clock is a float this
    class advances by hand. That is the whole of the shell's job, which is the
    point of the split.
    """

    def __init__(self, param_map, store=None, device=True, settle=True,
                 now: float = 1000.0, ring=None):
        self.now = now
        self.wire = Wire()
        self.keys = Wire()
        self.router = Router()
        if device:
            self.router.add(HAKEN, self.wire)
            self.router.add(KEYS, self.keys)
        self.store = store if store is not None else PresetDatabase.load()
        # NO RING BY DEFAULT. The fake transports above do not fill one, so a
        # ring here would only ever be an empty 16 MB bytearray per Panel —
        # and the suite builds several hundred. The alarm tests pass one in.
        self.engine = Engine(param_map, self.router, self.store, ring=ring)
        self.seen: list = []
        self.engine.events.subscribe(self.seen.append)
        # Frame one: the engine finds the instrument, turns ConfigToMidi on and
        # asks what is loaded. v1 skips this in its tests because its hotplug
        # lives on a 1 Hz QTimer they never turn; here it is a task on the same
        # tick as everything else, so it happens whether or not a test wants it.
        self.tick()
        if device and settle:
            self._settle()

    # ── Driving ──────────────────────────────────────────────────────────

    def tick(self, dt: float = TICK_S) -> None:
        self.now += dt
        self.engine.tick(self.now)

    def after_the_build(self) -> None:
        """One more frame, for the tick the patch build and the mark run on.

        `READING` OUTLIVES THE PATCH BUILD IT DEFERRED, as of 2026-08-03: the
        mark means *what you are looking at is not current yet*, and
        `_apply_facets` defers `patch_from_dump` — 9.42 ms on the Pi — to the
        next tick, so clearing it inside the dump's own call stack put it out a
        frame before the panel had the patch.

        A NAMED CALL AND NOT A BARE `tick()` at five call sites, because what
        is being waited for is the thing worth reading. A bare tick says "and
        then some time passed", which is exactly the sentence somebody deletes
        when a test starts failing.
        """
        self.tick()

    def advance(self, seconds: float) -> None:
        """Spend time and take one frame at the end of it, as a stalled process
        would. Periodics do not pay back a debt, so one tick is the honest
        model of a gap."""
        self.tick(seconds)

    def deliver(self, messages, dt: float = TICK_S) -> None:
        """Let the device say something, and take the frame that hears it."""
        self.wire.inbox.extend(messages)
        self.tick(dt)

    def pulse(self, dt: float = 0.002) -> None:
        self.now += dt
        self.engine.pulse(self.now)

    def _settle(self) -> None:
        """Answer the startup handshake, and step clear of the storm window.

        Every test below starts from a device that has been greeted and has
        replied, because on the bench every moment does. The reply says nothing
        — see `says_nothing` — so no test has to know it happened.
        """
        self.deliver(says_nothing())
        self.advance(STORM_WINDOW_S + 0.1)
        self.seen.clear()
        self.wire.sent.clear()

    # ── Reading the surface ──────────────────────────────────────────────

    def events(self, kind) -> list:
        return [event for event in self.seen if isinstance(event, kind)]

    @property
    def snapshot(self):
        return self.engine.snapshot()

    @property
    def reading(self) -> bool:
        return self.snapshot.reading

    @property
    def stale(self) -> dict:
        return self.snapshot.stale

    @property
    def labels(self) -> dict:
        return self.snapshot.labels

    @property
    def preset_name(self) -> str:
        return self.snapshot.preset_name

    @property
    def clock_state(self):
        return self.snapshot.clock

    def value(self, param_id: str):
        reading = self.snapshot.values.get(param_id)
        return None if reading is None else reading.value

    # ── Reading the machinery ────────────────────────────────────────────

    @property
    def collecting(self) -> bool:
        return self.engine._collector.collecting

    @property
    def gate_closed(self) -> bool:
        return self.engine._driver.recall_gate.closed

    @property
    def wait(self):
        return self.engine._conversation.wait

    @property
    def queued(self) -> dict:
        return self.engine._driver.pending

    @property
    def scanning(self) -> bool:
        return self.engine._scanner is not None


@pytest.fixture
def panel(param_map):
    """A greeted instrument that has answered once and is now quiet."""
    return Panel(param_map)


@pytest.fixture
def applied(panel):
    """The preset name of every dump that reached the surface, in order."""
    seen: list[str] = []

    def watch(event):
        if isinstance(event, PresetIdentity) and event.name is not None:
            seen.append(event.name)

    panel.engine.events.subscribe(watch)
    return seen


def known(store, bank: int, program: int, name: str, macros=(),
          author: str = "", tags=()) -> None:
    """A slot the database has seen, so a recall of it can be predicted."""
    store.record(Observation(source=Source.SCAN, name=name, slot=(bank, program),
                             macros=tuple(macros), author=author,
                             tags=tuple(tags)))


def poll_is_due(panel: Panel) -> None:
    """Wind the clock to the next background DUMP — the expensive tier.

    Both numbers, because the poll is a period AND a predicate: `_may_poll`
    wants IDLE_POLL_AFTER_S of quiet and the task wants its period. The period
    is now IDLE_DUMP_PERIOD_S, since v1's single ten seconds went to the cheap
    CC sweep rather than to the dump; every test below that calls this is asking
    for the dump, and one tick of 123 s is the same one tick it always was.
    """
    panel.advance(IDLE_DUMP_PERIOD_S + IDLE_POLL_AFTER_S)


def realtime(wire: Wire) -> list[str]:
    """The System Real-Time messages that reached the port, in order."""
    return [m.type for m in wire.sent
            if m.type in ("start", "continue", "stop", "clock")]


################################################################################
# The rate limit
################################################################################

def test_dumps_at_the_intended_rate_are_all_applied(panel, applied):
    """Nothing a healthy device does may be dropped. A dump takes ~1.4 s to
    arrive, so even back-to-back preset changes leave more room than this."""
    for n in range(5):
        panel.deliver(config_messages(f"preset {n}"))
        panel.advance(INTERVAL + 0.5)
    assert applied == [f"preset {n}" for n in range(5)]


def test_a_stuck_device_is_applied_once_per_interval(panel, applied):
    """A dump a second for thirty seconds — roughly what the hardware did."""
    for n in range(30):
        panel.deliver(config_messages(f"preset {n}"), dt=1.0)
    assert applied == [f"preset {n}" for n in range(0, 30, 2)]


def test_a_dropped_dump_leaves_the_bridge_alone(panel):
    panel.deliver(config_messages("first"))
    panel.deliver(config_messages("too soon"), dt=0.1)
    assert panel.preset_name == "first"


def test_the_first_dump_is_never_too_soon(param_map):
    """There is no previous dump to be too close to, and the surface opens
    showing its own defaults until one lands.

    Built without the harness's settle, so this really is the first thing the
    engine has ever been told.
    """
    panel = Panel(param_map, settle=False)
    names = []
    panel.engine.events.subscribe(
        lambda e: names.append(e.name)
        if isinstance(e, PresetIdentity) and e.name is not None else None)
    panel.deliver(config_messages("on connect"))
    assert names == ["on connect"]


################################################################################
# What the user asked for
################################################################################

def test_a_requested_resync_is_applied_during_a_storm(panel, applied):
    panel.deliver(config_messages("storm"))
    panel.advance(0.1)
    panel.engine.resync()                   # the user taps the preset panel
    panel.deliver(config_messages("asked for"))
    assert applied == ["storm", "asked for"]


def test_a_recalled_preset_is_applied_during_a_storm(panel, applied):
    """A recall is answered by an unsolicited dump, not by a request, so the
    exemption has to survive that route too."""
    panel.deliver(config_messages("storm"))
    panel.advance(0.1)
    panel.engine.recall(2, 40)
    panel.deliver(config_messages("the recalled one"))
    assert applied == ["storm", "the recalled one"]


def test_the_exemption_covers_one_dump_only(panel, applied):
    """Otherwise a resync during a storm would unblock the whole storm."""
    panel.engine.resync()
    panel.deliver(config_messages("asked for"))
    panel.deliver(config_messages("storm"), dt=0.1)
    assert applied == ["asked for"]


def test_a_recall_still_tells_the_database_where_the_preset_lives(panel):
    """A dump never says which slot it came from; the address is known only
    because we sent the recall, and the rate limit must not lose that."""
    panel.engine.recall(2, 40)
    panel.deliver(config_messages("placed by us"))
    placed = panel.store.get("placed by us")
    assert (placed.bank, placed.program) == (2, 40)


################################################################################
# Saying so
################################################################################

def test_a_storm_is_reported_periodically_not_per_dump(panel, capsys):
    """DIVERGES FROM v1: three reports over thirty seconds, not two.

    v1's window opens on the FIRST DROP and closes ten seconds later, so a storm
    beginning a second into the test is reported at ~11 s and ~21 s. Here it is
    a plain ten-second periodic that starts with the engine, so the same storm
    is caught at 10, 20 and 30 seconds. Same cadence, different phase, and the
    property being asserted — one line per window and not one per dropped dump —
    is unchanged: fifteen dumps were dropped.
    """
    for n in range(30):
        panel.deliver(config_messages(f"preset {n}"), dt=1.0)
    lines = [line for line in capsys.readouterr().err.splitlines()
             if "dumping faster" in line]
    assert len(lines) == 3
    assert "dropped in the last 10s" in lines[0]


def test_nothing_is_said_when_the_device_behaves(panel, capsys):
    for n in range(5):
        panel.deliver(config_messages(f"preset {n}"))
        panel.advance(INTERVAL + 0.5)
    assert "dumping faster" not in capsys.readouterr().err


################################################################################
# Scan progress is announced per slot, not per frame
#
# `scan-pump` runs at frame rate and the ETA is recomputed from the clock each
# time, so republishing every pump made the remaining time tick down
# continuously while nothing had actually happened — a number that moves for its
# own sake reads as activity and is impossible to take in.
################################################################################

def test_progress_is_published_once_per_slot(panel, monkeypatch):
    slots = [(30, 0), (30, 1), (30, 2)]
    monkeypatch.setattr(scanner_module, "SETTLE", 0.0)
    monkeypatch.setattr(scanner_module, "QUIET_BEFORE_ASK", 0.0)
    monkeypatch.setattr(panel.store, "all_slots", lambda banks=None: list(slots))

    panel.engine.begin_scan("full")
    frames = run_scan(panel)

    published = panel.events(ScanProgress)
    assert len(published) <= len(slots) + 2, (
        f"published {len(published)} times for {len(slots)} slots across "
        f"{frames} frames — the ETA is being recomputed every frame")


################################################################################
# "Show it until everything is loaded"
#
# A resync lights the reading indicator and a dump puts it out, so it is lit for
# exactly as long as one is in flight. The trap is the REFUSAL path: asking for
# a dump is declined in three cases and only ONE of them means no dump is
# coming, but all three used to clear the flag — so the indicator flicked off
# mid-load exactly when it was most wanted, on the reconnect after a power
# cycle, where the resync runs while the first dump is still arriving.
################################################################################

def test_a_refused_resync_keeps_reading_lit_while_a_dump_is_in_flight(panel):
    partial = config_messages("already arriving")[:4]
    panel.deliver(partial)                  # opens a capture, no terminator
    assert panel.collecting

    panel.engine.resync()
    assert panel.reading is True, (
        "the reading indicator went out while a dump was still arriving — the "
        "request was refused because one was ALREADY in flight, and that is the "
        "dump this call wanted")


def test_a_refused_resync_during_a_recall_keeps_reading_lit(panel):
    panel.engine.recall(30, 7)
    assert panel.gate_closed
    panel.engine.resync()
    assert panel.reading is True, \
        "a recall announces its own dump — the panel is still waiting for it"


def test_a_resync_with_no_device_stops_reading(panel):
    """The one refusal that really does mean nothing is coming."""
    panel.engine.resync()
    assert panel.reading is True

    panel.wire.close()                      # unplugged mid-wait
    panel.engine.resync()
    assert panel.reading is False, \
        "the panel claims to be reading a device that is not there"


def test_recalling_a_preset_says_the_panel_is_not_current(panel):
    """Every macro name, every value and the preset name are about to change,
    and the driver is holding every outbound message meanwhile."""
    panel.engine.recall(33, 7)
    assert panel.reading is True, "a recall said nothing at all"


################################################################################
# A dump is a PARTIAL statement
#
# Changing a preset produces TWO transmissions: a ~20-message announcement
# carrying the new name, then the ~650-message config a second or two later.
# Applying the first as though it were the whole truth wiped the macro names,
# the author, the tags and the mod-slider link, and — worse — armed the 2 s rate
# limiter against the config behind it, so THAT got dropped and the panel then
# waited for the idle poll. Measured on hardware: "20 messages, preset 'jenny
# choir'" immediately followed by "659 messages, preset 'jenny choir'".
################################################################################

def test_an_announcement_does_not_wipe_the_macro_names(panel):
    panel.deliver(config_messages("full"))
    before = dict(panel.labels)
    assert before, "the full dump delivered no macro names to preserve"

    panel.advance(5.0)
    panel.deliver(announcement_messages("next preset"))
    assert panel.labels == before, (
        "a 20-message announcement blanked the macro names — it carries no "
        "control text at all, so it says nothing about them")


def test_an_announcement_still_updates_the_preset_name(panel):
    """It is not ignored — announcing the name is the whole point of it."""
    panel.advance(5.0)
    panel.deliver(announcement_messages("jenny choir"))
    assert panel.preset_name == "jenny choir"


def test_an_announcement_does_not_arm_the_rate_limiter(panel):
    """THE ten-second bug. The announcement counted as an apply, so the config
    behind it landed inside the 2 s window and was dropped outright — and the
    next update then waited on the idle poll."""
    panel.advance(5.0)
    panel.deliver(announcement_messages("jenny choir"))
    panel.deliver(config_messages("jenny choir"), dt=0.3)
    assert panel.labels, (
        "the real config was dropped because the announcement armed the "
        "limiter — the panel would then have waited on the idle poll, which is "
        "IDLE_POLL_AFTER_S + IDLE_DUMP_PERIOD_S after the last touch")


def test_the_reading_indicator_stays_lit_across_the_announcement(panel):
    """The wait is over when the STATE arrives, not when the name does."""
    panel.engine.resync()
    assert panel.reading is True

    panel.advance(5.0)
    panel.deliver(announcement_messages("jenny choir"))
    assert panel.reading is True, \
        "the panel stopped saying it was reading while still waiting for the config"

    panel.deliver(config_messages("jenny choir"))
    # ...AND ONE MORE TICK, because the mark now outlives the PATCH BUILD the
    # config deferred. `patch_from_dump` is 9.42 ms on the Pi and it is the
    # last thing `READING` is reporting on, so clearing the mark in the dump's
    # own call stack put it out a frame before the panel had the patch.
    panel.tick()
    assert panel.reading is False


################################################################################
# Filling the panel from what is already known
#
# A recall takes about a second and a half to come back. Until it does, the
# macros showed "Macro 1".."Macro 6" — the parameter map's own fallback labels,
# which say nothing at all — even though the database has held this preset's
# real macro names since the last time it was loaded.
################################################################################

def test_a_recall_fills_the_macro_names_from_the_database(panel):
    known(panel.store, 30, 4, "held over", author="S.Gulluni",
          tags=("ST", "PL"),
          macros=("cutoff", "resonance", "detune", "", "", ""))

    panel.engine.recall(30, 4)
    assert panel.labels.get("macro_1") == "cutoff", \
        "the panel showed placeholder labels for a preset the database knows"
    assert panel.labels.get("macro_2") == "resonance"
    assert panel.preset_name == "held over"


def test_an_empty_macro_name_is_not_stored_as_a_label(panel):
    """The device pads to six. A blank must fall through to the map's own label
    rather than blanking the knob."""
    known(panel.store, 30, 5, "three only", macros=("a", "b", "c", "", "", ""))
    panel.engine.recall(30, 5)
    assert "macro_4" not in panel.labels


def test_a_recall_of_an_unknown_slot_changes_nothing(panel):
    """Most of the library is known, but not all of it, and a slot the scanner
    has never reached must not blank what is on screen."""
    # One word: the control text is space-separated on the wire, so a label with
    # a space in it is not a label the device could ever send.
    panel.deliver(config_messages("something", macro="stillhere"))
    assert panel.labels.get("macro_1") == "stillhere"

    panel.engine.recall(31, 99)
    assert panel.labels.get("macro_1") == "stillhere"


def test_the_dump_still_wins_over_the_prediction(panel):
    """It is a PREDICTION. If the device disagrees the device is right."""
    known(panel.store, 30, 6, "guessed", macros=("old name",))
    panel.engine.recall(30, 6)
    assert panel.labels.get("macro_1") == "old name"

    panel.advance(5.0)
    panel.deliver(config_messages("guessed"))
    assert panel.labels.get("macro_1") == "cutoff", \
        "the device's own answer did not replace the database's guess"


################################################################################
# A dump that was already on its way cannot answer a recall
#
# In v1 this is a boolean somebody remembered to set at the one call site that
# knew. Here it is arithmetic on two integers: a question records
# `collector.current_capture_id` BEFORE it goes out, and any burst whose id is
# no higher was already being collected at that moment, so it CANNOT be the
# answer.
#
# The symptom: READING DEVICE goes out while the panel still shows the previous
# preset's name, labels and values. The indicator means "what you are looking at
# is NOT CURRENT YET", so going out early is worse than not lighting at all.
################################################################################

def test_a_dump_in_flight_when_the_recall_goes_out_is_not_the_answer(panel):
    """THE BUG. The idle poll asks for a dump every ten seconds and one takes
    ~1.4 s to arrive, so a recall lands inside somebody else's dump often. That
    dump describes the preset we have just LEFT."""
    known(panel.store, 30, 4, "the new one")

    poll_is_due(panel)
    assert panel.collecting, "the idle poll did not ask for anything"

    old = config_messages("the old one")
    panel.deliver(old[:4])                  # it starts arriving...

    panel.engine.recall(30, 4)              # ...and the user picks a preset
    assert panel.reading is True
    assert panel.preset_name == "the new one"

    panel.deliver(old[4:])                  # the rest of the OLD dump lands
    assert panel.reading is True, (
        "the reading indicator went out on a dump that was requested before "
        "the recall was even sent — it cannot say anything about the preset "
        "now loading")
    assert panel.preset_name == "the new one", \
        "the panel went back to the preset we had just left"


def test_READING_outlives_the_PATCH_BUILD_it_deferred(panel):
    """The indicator went out a frame before the last thing it reported on.

    `READING` means *what you are looking at is NOT CURRENT YET*, and
    `_apply_facets` DEFERS the patch build to the next tick — `patch_from_dump`
    is 9.42 ms on the Pi, ~150 ids grouped and packed into balanced columns,
    for the content of a modal that is usually shut. So the mark cleared inside
    the dump's own call stack and the patch detail was built on the frame
    AFTER, with nothing on screen saying the difference.

    SEQUENCED THROUGH THE DEFERRAL QUEUE AND NOT TIMED. `Scheduler.defer` is
    insertion-ordered and the patch went in first, so `reading-off` runs
    immediately after the build it is waiting on — no delay is guessed, and the
    ordering cannot drift as the build gets slower or faster. It is also
    self-correcting: `_publish_reading` reads the conversation's CURRENT state,
    so if another dump started in between, nothing is published.
    """
    panel.engine.resync()
    assert panel.reading is True, "nothing is being waited for; setup is wrong"
    panel.deliver(config_messages("a sound"))

    assert panel.reading is True, (
        "the reading mark cleared in the same call stack as the dump, before "
        "the patch it deferred had been built")
    assert panel.engine._scheduler.deferred("patch-build"), (
        "no patch build was deferred, so this test proves nothing about the "
        "ordering it exists for")

    panel.tick()

    assert panel.reading is False, (
        "the mark is still up a whole tick after the patch was built — an "
        "indicator that lies once is not believed again")
    assert panel.events(ev.PatchDetail), "the patch detail was never published"


def test_an_ANNOUNCEMENT_clears_READING_without_waiting_for_anything(panel):
    """The other side of the same rule, and the reason it is conditional.

    A ~20-message announcement carries no patch, so nothing is deferred and
    there is nothing to queue behind. Waiting unconditionally would hold the
    mark up for a frame on every burst that never had a build coming — a
    delay with no event to justify it, which is how a fix becomes a lag.
    """
    panel.engine.resync()
    panel.deliver(config_messages("first"))
    panel.tick()
    assert panel.reading is False

    panel.engine.resync()
    panel.deliver(announcement_messages("second"))
    if panel.engine._scheduler.deferred("patch-build"):
        pytest.skip("the announcement carried a patch, so it is not one")
    assert panel.reading is True, (
        "an announcement does not end the wait; the config behind it does")


def test_the_config_behind_a_leftover_dump_still_lands(panel):
    """The other half of the same fault. A leftover dump applied on the way
    past ARMS THE RATE LIMITER, and the config that answers the recall arrives
    ~1.5 s later — inside the 2 s window — so it was dropped outright and the
    panel then waited for the idle poll. That is the thirteen-second bug."""
    known(panel.store, 30, 4, "the new one")

    poll_is_due(panel)
    assert panel.collecting

    panel.deliver(config_messages("the old one"))
    panel.engine.recall(30, 4)
    panel.deliver(announcement_messages("the new one"))
    panel.deliver(config_messages("the new one"), dt=1.5)
    panel.after_the_build()

    assert panel.reading is False, \
        "the dump that answers the recall never reached the surface"
    assert panel.labels.get("macro_1") == "cutoff"


def test_a_leftover_is_turned_away_for_a_slot_nobody_knows_the_name_of(panel):
    """Most of the library has been scanned, but not all of it, and without a
    row there is no name to check the answer against. WHERE the dump came from
    is enough on its own — it was asked for before the recall was sent.

    Filing it matters as much as showing it: a dump answering our own recall is
    attributed to the slot we recalled, which is the one case where a dump's
    address is known, so a leftover would write the preset we just LEFT into the
    slot we just went to.
    """
    poll_is_due(panel)
    assert panel.collecting

    old = config_messages("the old one")
    panel.deliver(old[:4])
    panel.engine.recall(31, 99)             # never scanned: no prediction
    panel.deliver(old[4:])

    assert panel.reading is True, \
        "a dump older than the recall put the reading indicator out"
    filed = panel.store.get("the old one")
    assert filed is None or (filed.bank, filed.program) != (31, 99), \
        "the preset we left was filed at the address we recalled"


def test_a_leftover_that_names_the_recalled_preset_is_still_the_answer(panel):
    """Provenance says stale, the name says otherwise, and the name wins.

    The collector holds one capture at a time and ends it on the channel-16
    program change or half a second of quiet, so a leftover whose terminator
    never arrives swallows whatever follows it. A dump that says it is about the
    preset we asked for is the answer, whatever provoked it — and being wrong
    the other way costs a dropped config and thirteen seconds.
    """
    known(panel.store, 30, 4, "the new one")

    poll_is_due(panel)
    assert panel.collecting

    panel.engine.recall(30, 4)
    panel.deliver(config_messages("the new one"), dt=5.0)
    panel.after_the_build()
    assert panel.reading is False, \
        "a dump naming the preset we recalled was thrown away as a leftover"
    assert panel.labels.get("macro_1") == "cutoff"


def test_a_dump_naming_the_preset_we_just_left_is_not_the_answer(panel):
    """Two presets tapped in quick succession. NOTHING is being collected when
    the second recall goes out — the gap between an announcement and the config
    behind it is a second or more — so the only thing that says this dump is not
    the answer is the name on it, which the database supplied before the recall
    was sent."""
    known(panel.store, 30, 4, "first")
    known(panel.store, 30, 5, "second")

    panel.engine.recall(30, 4)
    panel.deliver(announcement_messages("first"))
    assert not panel.collecting, "the collector was still busy"

    panel.engine.recall(30, 5)              # changed their mind, mid-load
    panel.deliver(config_messages("first"), dt=5.0)
    assert panel.reading is True, (
        "the first preset's config put the reading indicator out while the "
        "second preset was still loading")

    panel.deliver(config_messages("second"), dt=5.0)
    panel.after_the_build()
    assert panel.reading is False


def test_a_dump_for_a_slot_the_database_does_not_know_still_answers(panel):
    """The name check is a PREDICTION and it is not always available. With no
    row for the slot there is nothing to compare against, and refusing every
    dump would leave the indicator lit until the backstop."""
    panel.engine.recall(31, 99)             # nothing knows this slot
    panel.deliver(config_messages("whatever this is"), dt=5.0)
    panel.after_the_build()
    assert panel.reading is False


def test_a_renamed_preset_still_reaches_the_surface(panel):
    """The prediction can be WRONG — a preset renamed on the instrument since it
    was last scanned reads as a mismatch. Nothing may be thrown away on the
    strength of a guess: the dump is applied whatever it calls itself."""
    known(panel.store, 30, 4, "the old name")

    panel.engine.recall(30, 4)
    panel.deliver(config_messages("renamed since the scan"), dt=5.0)
    assert panel.preset_name == "renamed since the scan", \
        "a dump was discarded because the database's guess at its name was stale"
    assert panel.labels.get("macro_1") == "cutoff"


################################################################################
# The backstop
#
# READING must never latch on. A device that goes quiet mid-load would otherwise
# leave the panel claiming to be reading for the rest of the session, and the
# whole value of the indicator is that it is believed.
################################################################################

def test_the_reading_indicator_gives_up_on_a_device_that_goes_quiet(panel):
    """DIVERGES FROM v1: TWO patience intervals, not one.

    A foreground wait always gets its one retry here. v1 gives up at once when
    the re-ask is refused — and `resync`'s own fifteen-line comment says a
    refusal is usually "a dump is already coming", which is a reason to wait
    rather than to stop. The conversation resolves that contradiction in favour
    of waiting; the thing being asserted, that the indicator cannot latch on, is
    unchanged.
    """
    known(panel.store, 30, 4, "the new one")
    panel.engine.recall(30, 4)

    panel.advance(SYNC_PATIENCE_S - 1)
    assert panel.reading is True, "it gave up while the dump was still due"

    panel.advance(2)
    assert panel.reading is True, "the retry was never granted"

    panel.advance(SYNC_PATIENCE_S + 1)
    assert panel.reading is False, \
        "the device stopped talking and the panel claims to be reading for ever"


def test_a_resync_that_is_never_answered_gives_up_too(panel):
    """The same shape without a recall: a resync lights the indicator on a
    request that the device may simply never answer. DIVERGES from v1 in the
    same way and for the same reason — one retry first."""
    panel.engine.resync()
    assert panel.reading is True

    panel.advance(SYNC_PATIENCE_S + 1)
    assert panel.reading is True, "the retry was never granted"

    panel.advance(SYNC_PATIENCE_S + 1)
    assert panel.reading is False


def test_giving_up_does_not_leave_the_rate_limiter_disarmed(panel):
    """The exemption for a dump somebody is waiting for is spent by the dump
    that answers. If nothing ever answers it has to end with the wait — a device
    that went quiet and then started storming would otherwise have its whole
    storm exempted, and the limiter exists because that makes every control on
    the panel twitch several times a second."""
    panel.engine.resync()
    panel.advance(SYNC_PATIENCE_S + 1)      # the retry
    panel.advance(SYNC_PATIENCE_S + 1)      # ...and the giving up
    assert panel.reading is False
    assert panel.wait is None, \
        "the rate-limit exemption outlived the wait it was granted for"

    applied_names: list[str] = []
    panel.engine.events.subscribe(
        lambda e: applied_names.append(e.name)
        if isinstance(e, PresetIdentity) and e.name is not None else None)
    panel.deliver(config_messages("storm one"))
    panel.deliver(config_messages("storm two"), dt=0.1)
    assert applied_names == ["storm one"], \
        "the limiter did not rearm after the wait was abandoned"


################################################################################
# The exemption belongs to the dump that answers
################################################################################

def test_a_second_recall_is_not_dropped_by_the_rate_limiter(panel):
    """The exemption used to be spent by the first dump of ANY kind, and the
    first one after a recall is the twenty-message announcement — which is not
    what anybody is waiting for. Tap two presets a second apart and the second
    one's config lands inside the 2 s window behind the first one's, with the
    exemption already gone: dropped, and the panel then waits for the idle
    poll."""
    known(panel.store, 30, 4, "first")
    known(panel.store, 30, 5, "second")

    panel.engine.recall(30, 4)
    panel.deliver(announcement_messages("first"))
    panel.deliver(config_messages("first", macro="fromfirst"), dt=1.4)
    assert panel.labels.get("macro_1") == "fromfirst"

    panel.advance(0.2)                      # they change their mind at once
    panel.engine.recall(30, 5)
    panel.deliver(announcement_messages("second"))
    panel.deliver(config_messages("second", macro="fromsecond"), dt=1.5)

    assert panel.labels.get("macro_1") == "fromsecond", (
        "the second recall's config was turned away by the rate limiter — the "
        "announcement in front of it had already spent the exemption")
    panel.after_the_build()
    assert panel.reading is False


################################################################################
# The cached dump
#
# A recall fills the name and the macro LABELS from the database at once, and
# used to leave every knob, the whole FX page and the patch detail showing the
# PREVIOUS preset for the ~1.4 s the config dump takes to arrive. There is no
# narrower question to ask the instrument — `ccTask` offers the entire
# configuration or nothing at all — so the only way to answer at the moment of
# the tap is to have kept the answer from last time.
################################################################################

def test_a_recall_writes_the_dump_that_answers_it(panel):
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"))

    kept = panel.store.snapshot_for(30, 7)
    assert kept is not None and kept["ch1_cc"] == {"12": 99}


def test_a_dump_after_a_control_is_touched_is_not_kept(panel):
    """A cached dump has to mean WHAT THIS PRESET LOADS AS. If a tweak could get
    in, recalling the preset would restore somebody's half-hour-old edit and the
    device's own dump would then contradict it a second later."""
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.engine.set_value("macro_1", 40)          # a finger moves a knob
    panel.deliver(valued_messages("alenvers"))

    assert panel.store.snapshot_for(30, 7) is None


def test_only_the_answering_dump_is_kept(panel):
    """The flag is spent by the dump that answers the recall, so the idle poll
    ten seconds later cannot file front-panel edits as the preset's own state."""
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"))
    first = panel.store.snapshot_for(30, 7)
    assert first is not None

    poll_is_due(panel)                              # ...the idle poll
    panel.deliver(valued_messages("alenvers", value=3))
    assert panel.store.snapshot_for(30, 7) == first


################################################################################
# The homes — what a double tap on a dial puts back
#
# The same rule as the cached dump, for the same reason: a home has to mean
# WHAT THIS PRESET LOADS AS, so it is taken from the cache or from the dump
# that answers the preset change, and never from anything after a touch.
################################################################################

def homes(panel) -> dict:
    return panel.snapshot.homes


def test_the_dump_answering_a_recall_states_the_homes(panel):
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"))

    assert homes(panel).get("macro_1") == panel.value("macro_1")
    assert homes(panel)["macro_1"] != panel.engine._map.by_id("macro_1").default, \
        "the fixture's value is the YAML default, so this test proves nothing"


def test_a_touched_control_keeps_its_home(panel):
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"))
    home = homes(panel)["macro_1"]

    panel.engine.set_value("macro_1", 40)
    poll_is_due(panel)
    panel.deliver(valued_messages("alenvers", value=3))

    assert homes(panel)["macro_1"] == home


def test_the_idle_poll_cannot_move_a_home(panel):
    """A knob turned on the INSTRUMENT never passes `note_user_send`, so the
    poll that reports it would otherwise be taken for the preset's own state."""
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"))
    home = homes(panel)["macro_1"]

    poll_is_due(panel)
    panel.deliver(valued_messages("alenvers", value=3))

    assert panel.value("macro_1") != home, "the poll's value never arrived"
    assert homes(panel)["macro_1"] == home


def test_a_second_recall_has_its_homes_at_the_tap(panel):
    """From the cache, before the device answers."""
    known(panel.store, 30, 7, "alenvers")
    known(panel.store, 30, 8, "other")
    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"))
    home = homes(panel)["macro_1"]
    panel.engine.recall(30, 8)
    panel.deliver(valued_messages("other", value=3), dt=1.5)
    assert homes(panel)["macro_1"] != home

    panel.engine.recall(30, 7)

    assert homes(panel)["macro_1"] == home


def test_a_new_name_drops_the_homes_until_its_values_arrive(panel):
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"))
    assert homes(panel)

    panel.deliver(announcement_messages("never seen"), dt=1.5)

    assert homes(panel) == {}


################################################################################
# ...and the announcement must not spend what the config needs
#
# A preset load is TWO bursts, and v1 took the recall's slot and its clean flag
# from whichever arrived first. That is always the ~20-message announcement,
# which carries a name and nothing else — so its near-empty snapshot was written
# over the good one and the ~650-message config that actually says what the
# preset holds arrived with no address and nothing to keep. Every recall the
# surface sent degraded one preset's cache, while a SCAN — which writes its own
# rows — filled it correctly. Ordinary use quietly undid the scan.
################################################################################

def test_the_config_behind_an_announcement_is_what_gets_cached(panel):
    """THE BUG. Announcement, then config, and the CONFIG is what is kept."""
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)

    panel.deliver(announcement_messages("alenvers"))
    assert panel.store.snapshot_for(30, 7) is None, \
        "twenty messages are not a statement about what a preset holds"

    panel.deliver(valued_messages("alenvers"), dt=1.4)

    kept = panel.store.snapshot_for(30, 7)
    assert kept is not None, (
        "nothing was cached — the announcement spent the clean flag, so the "
        "config that answered the recall had nothing to keep")
    assert kept["ch1_cc"] == {"12": 99}, \
        "the announcement's empty snapshot was kept instead of the config's"


def test_the_announcement_does_not_spend_the_recalled_slot(panel):
    """The ADDRESS travels with the clean flag, and goes the same way.

    A dump never says which slot it came from, so the wait's own record of where
    the recall went is the only thing that can place one. Spent by the
    announcement, the config was filed addressless — and an addressless row is
    how this database grows duplicates.
    """
    panel.engine.recall(30, 7)                     # nothing known about it
    panel.deliver(announcement_messages("alenvers"))
    assert panel.wait is not None and panel.wait.slot == (30, 7), \
        "the announcement took the slot the config needed"

    panel.deliver(valued_messages("alenvers"), dt=1.4)
    assert panel.wait is None, "the config did not spend the slot"

    row = panel.store.at(30, 7)
    assert row is not None and row.name == "alenvers"


def test_an_announcement_alone_still_teaches_the_database_the_name(panel):
    """DIVERGES FROM v1: the CONFIG behind it teaches the name, not the
    announcement.

    A preset changed on the FRONT PANEL is still learned — nobody recalled
    anything, so there is no slot, and the row must stay addressless. What has
    changed is which of the two bursts files it. v1 files the announcement,
    which is safe there only because its write path enriches unconditionally and
    has no overwrite mode at all. Here `RECALL_ANSWER` and `SCAN` overwrite, so
    filing twenty messages that carry a name and nothing else would blank the
    six macro labels, the author and the tags of whatever row it landed on —
    "a dump is a partial statement" one layer down, where it survives a restart.
    Nothing is lost by waiting ~1.4 s for the config, which says everything the
    announcement did.
    """
    panel.deliver(announcement_messages("something from the front panel"))
    assert panel.store.get("something from the front panel") is None, \
        "twenty messages were filed as a statement about a preset"

    panel.deliver(config_messages("something from the front panel"), dt=1.4)
    row = panel.store.get("something from the front panel")
    assert row is not None, "the front panel's preset change was not learned"
    assert not row.placed, \
        "a dump cannot say where it came from — the row must stay addressless"


def test_a_touch_between_the_announcement_and_the_config_still_suppresses(panel):
    """The clean flag survives the announcement — it must not survive a FINGER.

    Otherwise moving a knob in the second between the two bursts would file the
    tweak as the preset's own state, which is the thing the flag exists to
    prevent.
    """
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(announcement_messages("alenvers"))
    panel.engine.set_value("macro_1", 40)          # ...into the gap
    panel.deliver(valued_messages("alenvers"), dt=1.4)

    assert panel.store.snapshot_for(30, 7) is None


################################################################################
# `Ribbon.clean` — the SAME touch, read by `wiring.py`'s RESET baseline
# instead of the store's own cache (TODO.md's "OPEN BUG — RESET can go dark
# with changed cells still on screen").
################################################################################

def test_a_touched_matrix_between_the_announcement_and_the_config_taints_the_ribbon(panel):
    """Mirrors `test_a_touch_between_the_announcement_and_the_config_still_
    suppresses` one layer up: the SAME `note_user_send()` that keeps a tweak
    out of the store's cache is what marks the `Ribbon` `wiring.py` reads
    for its RESET baseline, too."""
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(announcement_messages("alenvers"))
    panel.engine.set_value("macro_1", 40)          # ...into the gap
    panel.deliver(matrix_messages("alenvers", 13, 1, 9), dt=1.4)

    ribbons = panel.events(Ribbon)
    assert ribbons, "the config carried no Ribbon at all"
    assert ribbons[-1].clean is False, (
        "an edit landed before the answering config did, and the Ribbon it "
        "carries must say so")


def test_an_untouched_recall_leaves_the_ribbon_clean(panel):
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(announcement_messages("alenvers"))
    panel.deliver(matrix_messages("alenvers", 13, 1, 9), dt=1.4)

    ribbons = panel.events(Ribbon)
    assert ribbons and ribbons[-1].clean is True


def test_a_front_panel_preset_change_with_an_edit_in_the_gap_taints_the_ribbon(panel):
    """No `Wait` exists for a front-panel change — nobody asked, the device
    volunteers it — so `Wait.clean` never applies to it. This is the case
    `Conversation.clean_since_identity` exists for: armed at the identity
    change itself, wherever it comes from, and cleared by the same
    `note_user_send()` a recall's own touch already calls.
    """
    panel.deliver(announcement_messages("from the front panel"))
    panel.engine.set_value("macro_1", 40)          # ...into the gap
    panel.deliver(matrix_messages("from the front panel", 13, 1, 9), dt=1.4)

    ribbons = panel.events(Ribbon)
    assert ribbons, "the config carried no Ribbon at all"
    assert ribbons[-1].clean is False


def test_an_untouched_front_panel_change_leaves_the_ribbon_clean(panel):
    panel.deliver(announcement_messages("from the front panel"))
    panel.deliver(matrix_messages("from the front panel", 13, 1, 9), dt=1.4)

    ribbons = panel.events(Ribbon)
    assert ribbons and ribbons[-1].clean is True


def test_an_announcement_after_the_config_does_not_recache(panel):
    """One dump per recall, still. The config spends the flag; the next preset
    change's announcement finds nothing left and caches nothing of its own."""
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"))
    first = panel.store.snapshot_for(30, 7)
    assert first is not None

    panel.deliver(announcement_messages("alenvers"), dt=5.0)
    assert panel.store.snapshot_for(30, 7) == first


def test_a_volunteered_dump_during_a_scan_spends_nothing(panel, monkeypatch):
    """THE SCANNER PATH IS NOT THIS ONE and must stay untouched.

    A scan's 640 recalls each make the device volunteer a dump nobody asked for.
    Every one of them is DISCARD_SCAN: it does not repaint the surface and it is
    not filed.

    DIVERGES FROM v1 in what is left to spend. v1 keeps its recall context —
    `_recalled` and `_clean_recall` — armed across the whole scan and relies on
    two separate guards not to spend it; here `scan_started()` clears the
    outstanding wait outright, because a wait that survives into a scan is a
    wait nothing can answer and it would hold the reading indicator lit for the
    twenty minutes the panel spends showing progress.
    """
    known(panel.store, 30, 7, "alenvers")
    monkeypatch.setattr(scanner_module, "SETTLE", 0.0)
    monkeypatch.setattr(scanner_module, "QUIET_BEFORE_ASK", 0.0)
    monkeypatch.setattr(panel.store, "all_slots", lambda banks=None: [(30, 0)])

    panel.engine.recall(30, 7)
    panel.engine.begin_scan("full")
    assert panel.scanning
    assert panel.wait is None, "a wait nothing can answer survived into a scan"

    panel.deliver(valued_messages("somebody else"))
    assert panel.preset_name == "alenvers", \
        "an unsolicited dump repainted the surface during a scan"
    assert panel.store.get("somebody else") is None


def bursts(messages: list) -> list:
    """What the collector makes of a captured preset load, as Dumps.

    THE COMMITTED CAPTURE IS NOT ONE DUMP. It is a whole preset load off the
    wire: the ~20-message announcement, the ~590-message config, and the
    channel-1 traffic that follows. v1 decodes the file in one go, which merges
    all of it — and that is why its expectations count 84 channel-1 CCs where
    the config burst alone carries 82. There is no moment at which the device
    has said all of that as one statement, and the collector is right to name
    them separately; the messages between a terminator and the next `ccStream`
    belong to no burst at all and are dropped, exactly as v1 drops them.

    Driven through the real `Collector` rather than reimplemented, so that the
    expectation cannot say something the engine's own segmentation does not.
    """
    from osmose.wire.collector import Collector

    collector = Collector()
    out = []
    for message in messages:
        collector.feed(message, 0.0)
        harvested = collector.tick(0.0)
        if harvested is not None:
            out.append(harvested[0])
    return out


def test_the_real_capture_survives_the_announcement_in_front_of_it(panel):
    """Against the committed capture rather than a fixture that agrees with us.

    ~940 messages of a real `fat model d` — 72 matrix entries, 25 patch points —
    behind the announcement the device really sends first. What lands in the
    database has to be that, not the 172-byte stub the announcement decodes to.
    """
    raw = json.loads((Path(__file__).resolve().parent / "fixtures" /
                      "config-dump-alpha.json").read_text())
    messages = [mido.Message.from_bytes(b) for b in raw]
    parts = bursts(messages)
    config = max(parts, key=lambda dump: dump.message_count)
    assert len(config.cells) == 25 and len(config.matrix) == 72, \
        "the fixture no longer has teeth"

    known(panel.store, 30, 7, config.preset_name)
    panel.engine.recall(30, 7)
    panel.deliver(announcement_messages(config.preset_name))
    panel.deliver(messages, dt=1.4)
    for _ in range(len(parts) + 1):
        panel.tick()                            # one harvest per frame

    kept = panel.store.snapshot_for(30, 7)
    assert kept is not None
    assert len(kept["matrix"]) == len(config.matrix)
    assert len(kept["cells"]) == len(config.cells)
    assert len(kept["ch1_cc"]) == len(config.ch1_cc)
    assert len(json.dumps(kept)) > 2000, \
        "a stub was cached — the announcement was treated as the answer"


################################################################################
# ...and the BYTES, not only what we made of them
#
# A snapshot is a DECODE, and a decode is a claim. Every improvement to the
# decoder so far has been unable to reach data already gathered: the ~592 dumps
# cached before the patch points were understood hold no cells and cannot grow
# them, `ch1_cc` destroyed forty-two of every preset's ninety macro MSBs, and
# stream 19 is in no snapshot in the library. Each cost a twenty-minute audible
# walk of the instrument, or has not been recovered at all.
#
# `capture_raw.py` fills the archive from a deliberate run. What is asserted here
# is the other half: that PLAYING the instrument keeps it current, so a preset
# the run never reached is captured the first time it is recalled — and that the
# same two traps the cached dump had to be taught (the announcement in front of
# the config, and one dump per recall) are not reintroduced one column over.
################################################################################

def watch_records(panel, monkeypatch):
    """Every `RecordResult` the engine gets back, in order.

    `captured` is not visible from anywhere else: `raw` is a deferred column
    nothing draws, and a capture the store REFUSES leaves the database looking
    exactly as it did. "It wrote nothing" and "it wrote the same thing again"
    are the same picture from outside, and only one of them is correct.
    """
    results: list = []
    original = panel.store.record

    def record(observation):
        result = original(observation)
        results.append(result)
        return result

    monkeypatch.setattr(panel.store, "record", record)
    return results


def real_capture():
    """The committed 943-message preset load, and the config burst inside it."""
    raw = json.loads((Path(__file__).resolve().parent / "fixtures" /
                      "config-dump-alpha.json").read_text())
    messages = [mido.Message.from_bytes(b) for b in raw]
    parts = bursts(messages)
    return messages, parts, max(parts, key=lambda dump: dump.message_count)


def test_a_recall_keeps_the_bytes_the_device_answered_with(panel):
    """THE WHOLE POINT, on the live path: what is stored has to re-decode to
    the dump it was decoded from.

    `test_raw_capture.py` makes this assertion for the capture script. Making
    it here as well is not duplication — the script arranges its own conditions
    slot by slot, where this is a real preset load off the wire with an
    announcement in front of it and performance traffic on either side, cut
    into bursts by the collector rather than by a `collect()` loop that knows
    what it is waiting for.
    """
    from osmose.core.state import snapshot_from_dump
    from osmose.wire.dump import decode

    messages, parts, config = real_capture()
    assert len(config.cells) == 25 and len(config.matrix) == 72, \
        "the fixture no longer has teeth"

    known(panel.store, 30, 7, config.preset_name)
    panel.engine.recall(30, 7)
    panel.deliver(announcement_messages(config.preset_name))
    panel.deliver(messages, dt=1.4)
    for _ in range(len(parts) + 1):
        panel.tick()

    stored = panel.store.raw_for(30, 7)
    assert stored is not None, "the recall kept the reading and threw the bytes away"
    again = decode(mido.parse_all(stored))
    assert snapshot_from_dump(again) == snapshot_from_dump(config)
    assert again.cells == config.cells and again.macros == config.macros
    assert again.formulas == config.formulas


def test_the_bytes_kept_are_the_configs_and_not_the_announcements(panel):
    """The trap the cached dump already had to be taught, one column over.

    A preset load is TWO bursts and the ~20-message announcement arrives first.
    In v2 it cannot even reach the store — `Conversation._instruction` returns
    no record at all for a dump that is not substantive — and the store's own
    `says_more_than` would refuse it as well, because an announcement carries
    the name stream and nothing else so a config's streams are not a subset of
    it. Two independent refusals, and this asserts the outcome of both.
    """
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)

    panel.deliver(announcement_messages("alenvers"))
    assert panel.store.raw_for(30, 7) is None, \
        "twenty messages were archived as this preset's configuration"

    panel.deliver(valued_messages("alenvers"), dt=1.4)

    meta = panel.store.raw_meta_for(30, 7)
    assert meta is not None
    assert meta["messages"] == len(valued_messages("alenvers"))
    assert int(haken.Stream.MAT_POKE) in meta["streams"], \
        "the announcement's stream set was stored instead of the config's"
    assert meta["bursts"] == 1, \
        "a collection closes ON the first terminator — two bursts cannot share one"


def test_recalling_the_same_preset_again_writes_no_capture(panel, monkeypatch):
    """ORDINARY USE MUST NOT CHURN THE DATABASE. The archive is not a mirror:
    an identical capture says nothing the stored one does not, and this is a
    ~1.7 KB blob per row on a Pi writing to an SD card."""
    known(panel.store, 30, 7, "alenvers")
    results = watch_records(panel, monkeypatch)

    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"))
    panel.advance(5.0)
    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"), dt=1.4)

    assert [r.captured for r in results] == [True, False], \
        "the second recall rewrote a capture identical to the one already held"


def test_a_dump_nobody_recalled_is_not_archived(panel):
    """THE BYTES AND THE READING ARE KEPT TOGETHER OR NOT AT ALL.

    A preset changed on the front panel, or the idle poll's tenth re-read of
    something somebody has been editing, is filed for its NAME and cannot be
    cached as what the preset loads as — nothing says whether a finger has been
    on it since. Archiving those bytes anyway would put them back through
    `capture_raw.py redecode`, which writes a snapshot out of every stored
    capture, and the tweak would become the preset's own state by the back door.
    """
    panel.deliver(config_messages("changed on the instrument"))
    panel.advance(5.0)
    panel.deliver(config_messages("changed on the instrument"))

    row = panel.store.get("changed on the instrument")
    assert row is not None, "the front panel's preset change was not learned"
    # Asked of the WHOLE library rather than of that row: a front-panel change
    # is filed addressless — a dump never says where it came from — so there is
    # no slot to look one up by, and a lookup at (0, 0) would find nothing and
    # pass whatever had been stored.
    assert panel.store.health()["captures"] == 0


def test_a_recall_paints_the_cached_values_at_once(panel):
    """The payoff. Nothing has arrived from the device, and the knob is already
    where the preset puts it."""
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"))

    panel.deliver(valued_messages("something else", value=0), dt=5.0)
    assert panel.value("macro_1") == 0

    panel.engine.recall(30, 7)                     # ...and back again
    # `99 << 7`: macro_1 is 14-bit and the capture carries seven, so the
    # reading is widened. Written as the shift rather than 12672 so the
    # arithmetic is the assertion.
    assert panel.value("macro_1") == 99 << 7, \
        "the cached dump must reach the surface without waiting for the device"


def test_a_recall_paints_the_cached_patch_detail_too(panel):
    """...but ONE TICK LATER, and that is the contract.

    `patch_from_dump` is 9.42 ms on the Pi and what it builds is the content of
    a modal that is SHUT at the moment somebody taps a preset. Spending it
    inside the same call stack as the macro names meant Qt could not paint them
    until it was done, which is what "the names still take a moment" was.
    """
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"))
    panel.advance(5.0)
    panel.seen.clear()

    panel.engine.recall(30, 7)
    assert panel.events(PatchDetail) == [], \
        "the patch must not be built in the tap's call stack"

    panel.tick()
    assert panel.events(PatchDetail), "...but it must arrive"


def test_the_names_do_not_wait_for_the_patch(panel):
    """The macro names are the whole point of seeding, and they must be up
    before anything expensive runs — not after it."""
    known(panel.store, 30, 7, "alenvers", macros=("cutoff", "", "", "", "", ""))
    panel.engine.recall(30, 7)
    assert panel.preset_name == "alenvers"
    assert panel.labels.get("macro_1") == "cutoff", \
        "the macro name must be up before the patch is built, not after"


def test_flicking_through_presets_builds_one_patch(panel):
    """Coalesced: three taps in a frame is one 9.42 ms build, not three."""
    for program in (5, 6, 7):
        known(panel.store, 30, program, "p%d" % program)
        panel.engine.recall(30, program)
        panel.deliver(valued_messages("p%d" % program, value=program))
        panel.advance(5.0)
    panel.seen.clear()

    for program in (5, 6, 7):
        panel.engine.recall(30, program)
    panel.tick()
    assert len(panel.events(PatchDetail)) <= 1, \
        "one patch build per settle, not one per tap"


def test_a_preset_never_loaded_leaves_the_knobs_alone(panel):
    """No snapshot is not a reason to invent one. A half-filled row of knobs
    would be worse than one that has not moved yet."""
    known(panel.store, 31, 3, "never heard")
    panel.deliver(valued_messages("whatever", value=55))
    assert panel.value("macro_1") == 55 << 7      # 14-bit; the dump said seven

    panel.engine.recall(31, 3)
    assert panel.value("macro_1") == 55 << 7


################################################################################
# What is out of date is not shown
#
# The seed answers most of a preset change at the moment of the tap, but it
# cannot answer all of it: a slot the database has never seen supplies nothing,
# and a preset never loaded has no values or patch to predict. What was on
# screen then belongs to the preset just LEFT, and leaving it there is a panel
# that quietly lies for a second and a half.
################################################################################

def test_a_preset_never_loaded_hides_its_knobs(panel):
    """No snapshot means no idea what the knobs are — so do not draw them.

    The VALUE is deliberately left alone (see the test above): there is nothing
    better to put there and a half-filled row would be worse. What changes is
    that it stops being shown as though it described this preset.
    """
    known(panel.store, 31, 3, "never heard")
    panel.engine.recall(31, 3)
    assert panel.stale["values"] is True


def test_the_answering_dump_shows_them_again(panel):
    known(panel.store, 31, 3, "never heard")
    panel.engine.recall(31, 3)
    panel.deliver(config_messages("never heard"))
    assert panel.stale["values"] is False


def test_a_cached_preset_never_hides_anything(panel):
    """The whole point of the cache: there is nothing out of date to hide.

    A recall that can be answered from disk has no window in which the panel is
    wrong, so nothing should blink out and back — that would make the cache look
    like a delay rather than the absence of one.
    """
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"))     # teaches the cache
    panel.advance(5.0)
    panel.seen.clear()

    panel.engine.recall(30, 7)
    assert not any(event.facets["values"] for event in panel.events(Stale)), \
        "a cached recall must not blink the knobs out and back"


def test_an_unknown_slot_hides_the_name_and_the_credit_too(panel):
    """Nothing is known about it, so nothing on the panel describes it."""
    panel.deliver(config_messages("the previous one"))
    panel.engine.recall(31, 99)                    # never scanned
    assert panel.stale["name"] is True
    assert panel.stale["info"] is True
    assert panel.stale["labels"] is True


def test_a_known_slot_keeps_its_name_and_credit(panel):
    """The database answers those three at the moment of the tap, so they are
    never out of date and must not flicker."""
    known(panel.store, 30, 7, "alenvers", author="E.E",
          macros=("cutoff", "", "", "", "", ""))
    panel.engine.recall(30, 7)
    assert panel.stale["name"] is False
    assert panel.stale["info"] is False
    assert panel.stale["labels"] is False


def test_an_announcement_does_not_bring_the_knobs_back(panel):
    """It carries a name and nothing else, so it answers for nothing.

    This is the same partial-statement trap the macro labels hit: taking the
    announcement as an answer would show the previous preset's knobs as though
    the device had confirmed them.
    """
    known(panel.store, 31, 3, "never heard")
    panel.engine.recall(31, 3)
    panel.deliver(announcement_messages("never heard"))
    assert panel.stale["values"] is True


def test_a_correct_prediction_does_not_move_anything_twice(panel):
    """Why no extra animation state was needed: the engine reports what MOVED,
    not what the state is, so a right guess costs one movement and not two."""
    known(panel.store, 30, 7, "alenvers")
    panel.engine.recall(30, 7)
    panel.deliver(valued_messages("alenvers"))
    panel.advance(5.0)

    panel.engine.recall(30, 7)                     # seeds from the cache
    panel.seen.clear()
    panel.deliver(valued_messages("alenvers"))     # ...and the dump agrees
    assert panel.events(ValuesChanged) == [], \
        "the arriving dump must be a no-op when the cache was right"


################################################################################
# Not colliding with the idle poll
################################################################################

def test_the_device_is_not_polled_while_somebody_is_browsing(panel):
    """BROWSING IS NOT IDLE. Reading a list of 670 presets touches nothing on
    the panel, so the idle timer counts it as an empty room — and a dump takes
    ~1.4 s, so it is regularly still on the wire when the recall goes out."""
    panel.engine.set_browsing(True)
    poll_is_due(panel)
    assert not panel.collecting, "polled the device mid-browse"


def test_leaving_the_browser_lets_the_poll_resume(panel):
    """Suppressed, not cancelled. The poll is what follows front-panel edits,
    and losing it would leave the surface stale forever."""
    panel.engine.set_browsing(True)
    poll_is_due(panel)

    panel.engine.set_browsing(False)
    poll_is_due(panel)
    assert panel.collecting


################################################################################
# Asking again when the answer never comes
################################################################################

def test_a_wait_that_expires_asks_the_device_once_more(panel):
    """A dump is the only thing that can correct the surface. Giving up left the
    panel on the previous preset's values until the idle poll came round, up to
    thirteen seconds later."""
    panel.engine.resync()
    assert panel.collecting, "the resync did not ask for anything"

    panel.advance(SYNC_PATIENCE_S + 1)             # ...and nothing came back
    assert panel.collecting, "gave up without asking again"
    assert panel.reading, "the indicator must stay lit while a retry is out"


def test_it_only_asks_once(panel):
    """A retry that could retry is a loop, and this one is driven from the frame
    timer."""
    panel.engine.resync()
    panel.advance(SYNC_PATIENCE_S + 1)             # spends the retry
    panel.advance(SYNC_PATIENCE_S + 1)             # the retry answers with nothing
    assert not panel.reading, "the reading mark must go out in the end"
    assert not panel.collecting, \
        "a collection the device never answered was left open, so nothing can " \
        "ever be asked for again"


def test_a_fresh_wait_gets_a_fresh_second_chance(panel):
    panel.engine.resync()
    panel.advance(SYNC_PATIENCE_S + 1)             # spends the retry
    panel.advance(SYNC_PATIENCE_S + 1)             # gives up

    panel.engine.resync()                          # a NEW wait
    panel.advance(SYNC_PATIENCE_S + 1)
    assert panel.collecting, "the second chance must belong to the wait"
    assert panel.reading


################################################################################
# The scan the panel runs itself
#
# Untested for its whole existence in v1, which is how the standalone script and
# the on-panel button came to be two paths to the same state machine with only
# one of them covered. A scan is the expensive operation on this instrument —
# twenty minutes, audible throughout — so "did it actually write anything" is
# the one question worth being sure of.
################################################################################

def run_scan(panel: Panel, names=None, frames: int = 4000) -> int:
    """Drive a panel scan to completion, answering as the instrument would.

    TWO DUMPS PER SLOT, and that is the instrument's behaviour rather than a
    convenience. A recall gates every outbound message until the device reports
    back, and asking for a dump is refused outright while the gate is shut — so
    a scan that only answered the scanner's own request would deadlock: no dump
    can be asked for until a dump has arrived. What breaks it on the bench is
    the ANNOUNCEMENT the Osmose volunteers on every preset load (ConfigToMidi),
    which opens the gate; only then does the scanner's request go out and get
    its answer.
    """
    names = names or {}
    for frame in range(frames):
        scanner = panel.engine._scanner
        if scanner is None:
            return frame
        slot = scanner.slot
        if slot is not None and not panel.wire.inbox and (
                panel.gate_closed or panel.collecting):
            panel.wire.inbox.extend(
                config_messages(names.get(slot, "preset %d-%d" % slot)))
        panel.tick()
    raise AssertionError("the scan never finished")


@pytest.fixture
def scannable(panel, monkeypatch):
    """A panel whose scan is three slots rather than 640.

    The machine is the same and the wait is not. The quiet gate is exercised
    directly in test_scanner.py; here the harness answers as fast as the loop
    runs, so the device is never silent and the gate — correctly — would never
    open.
    """
    monkeypatch.setattr(scanner_module, "SETTLE", 0.0)
    monkeypatch.setattr(scanner_module, "QUIET_BEFORE_ASK", 0.0)
    return panel


def test_a_full_rescan_from_the_panel_writes_every_slot(scannable, monkeypatch):
    """END TO END: tap Full rescan, and the database has the presets in it.

    The button, the state machine, the device round trip and the store, in one
    test — because each of those was covered on its own and the path through all
    four was not.
    """
    panel = scannable
    monkeypatch.setattr(panel.store, "all_slots",
                        lambda banks=None: [(30, 0), (30, 1), (30, 2)])

    panel.engine.begin_scan("full")
    assert panel.scanning, "the scan refused to start"

    run_scan(panel, names={(30, 0): "one", (30, 1): "two", (30, 2): "three"})

    stored = {(p.bank, p.program): p.name for p in panel.store.ordered()}
    assert stored == {(30, 0): "one", (30, 1): "two", (30, 2): "three"}


def test_a_panel_scan_also_fills_the_value_cache(scannable, monkeypatch):
    """A scan already captures the dump that says what every control is set to.
    Keeping it is what makes the whole library recall instantly."""
    panel = scannable
    monkeypatch.setattr(panel.store, "all_slots", lambda banks=None: [(30, 0)])

    panel.engine.begin_scan("full")
    run_scan(panel, names={(30, 0): "one"})

    kept = panel.store.snapshot_for(30, 0)
    assert kept is not None and kept["preset_name"] == "one"


def test_a_panel_scan_also_fills_the_raw_archive(scannable, monkeypatch):
    """ONE CAPTURE PER SLOT, and no more.

    A scan already asks for exactly the dump `capture_raw.py` asks for, so the
    bytes cost nothing extra — but every one of its recalls ALSO makes the
    device volunteer a dump nobody asked for, and a second write per slot would
    be an archive of whatever happened to be loaded a moment earlier. The
    volunteered ones are `DISCARD_SCAN` and carry no record at all; this counts
    the writes to prove it.
    """
    panel = scannable
    monkeypatch.setattr(panel.store, "all_slots",
                        lambda banks=None: [(30, 0), (30, 1)])
    results = watch_records(panel, monkeypatch)

    panel.engine.begin_scan("full")
    run_scan(panel, names={(30, 0): "one", (30, 1): "two"})

    assert panel.store.raw_for(30, 0) is not None
    assert panel.store.raw_for(30, 1) is not None
    assert sum(r.captured for r in results) == 2, \
        "a scan wrote more captures than it read slots"


def test_a_panel_scan_does_not_displace_a_capture_that_says_more(
        scannable, monkeypatch):
    """WHERE THIS MEETS `capture_raw.py`, and why it needs no coordination.

    The script sends `ccFormSel` before it asks, so its captures carry stream
    19 — the formulas, which are in NO snapshot in the library because the
    device only sends them when the cursor was set first. A scan does not ask
    that way, so its answer says strictly less about the same preset. The
    store's own rule refuses it: a capture may never lose a stream. Nothing
    here has to know the script exists.
    """
    from osmose.store.presets import Observation, RawCapture

    panel = scannable
    monkeypatch.setattr(panel.store, "all_slots", lambda banks=None: [(30, 0)])
    panel.store.record(Observation(
        Source.SCAN, "one", (30, 0),
        raw=RawCapture(b"pretend this carried the formulas", 686,
                       (0, 1, 19, 20), 1)))

    panel.engine.begin_scan("full")
    run_scan(panel, names={(30, 0): "one"})

    meta = panel.store.raw_meta_for(30, 0)
    assert 19 in meta["streams"], \
        "a scan's answer overwrote a richer capture the script had taken"
    assert meta["messages"] == 686


def test_a_finished_scan_releases_the_lock_and_restarts_the_idle_poll(
        scannable, monkeypatch):
    """A stale lock silently disables the idle poll for every future run."""
    panel = scannable
    monkeypatch.setattr(panel.store, "all_slots", lambda banks=None: [(30, 0)])

    panel.engine.begin_scan("full")
    run_scan(panel)
    assert not engine_module.SCAN_LOCK.exists()
    assert panel.engine._conversation.mode is Mode.NORMAL

    poll_is_due(panel)
    assert panel.collecting, "the idle poll never came back after the scan"


def test_a_scan_owns_the_instrument(scannable, monkeypatch):
    """NOTHING ELSE TALKS WHILE A SCAN RUNS.

    With ConfigToMidi on, every one of the scan's 640 recalls makes the device
    volunteer a dump nobody asked for. Applying those repainted the surface 640
    times and armed the rate limiter against the dumps the scanner WAS waiting
    for; sending queued parameter changes put traffic on the wire during a
    preset change, which is the one thing this instrument does not tolerate.
    """
    panel = scannable
    monkeypatch.setattr(panel.store, "all_slots", lambda banks=None: [(30, 0)])

    panel.deliver(config_messages("what was loaded"))
    panel.advance(5.0)
    panel.engine.begin_scan("full")
    assert panel.scanning

    # The device volunteers a dump mid-scan, as it does on every recall.
    panel.deliver(config_messages("somebody else's preset"))
    assert panel.preset_name == "what was loaded", \
        "an unsolicited dump repainted the surface during a scan"

    # ...and a queued parameter change stays QUEUED. Asserted on the queue
    # itself rather than on a sent count, which the scanner's own recalls also
    # increment.
    panel.engine.set_value("macro_1", 40)
    panel.tick()
    assert "macro_1" in panel.queued, \
        "a queued value went out while a preset change was underway"

    # Held, not dropped: it goes the moment the scan is over.
    panel.engine.cancel_scan()
    run_scan(panel)
    panel.tick()
    panel.tick()
    assert "macro_1" not in panel.queued, \
        "the held value never went out after the scan finished"


################################################################################
# A DEVICE THAT IS BEHIND
#
# The whole reason `Mode.SCANNING` is worth having, replayed on the wire.
#
# A rescan of bank 30 on 2026-07-31 shifted seven of its first thirty-three
# slots, and an audit found bank 34 holding 81 rows across programs 0-97 with
# SEVENTEEN GAPS — presets on the instrument, nothing in the database, and the
# rows after each gap one slot out. One mechanism produces both:
#
#   1. the scan recalls slot N and asks before the load has finished;
#   2. the device answers out of the edit buffer, which still holds slot N-1;
#   3. that answer is byte-for-byte the previous slot's, so the fingerprint that
#      detects an empty slot concludes "nothing happened" and writes slot N
#      EMPTY — that is where a gap comes from;
#   4. by the next slot the device has caught up, so slot N+1 gets slot N's
#      preset and the run carries on one behind.
#
# `tests/test_scanner.py` drives the state machine against that device
# directly. What is asserted HERE is the wiring: that `_ScanLink.quiet_for` is
# the COLLECTOR's silence — the port, not the collection — because the window
# the fault lives in is the one where `collecting` is False and the instrument
# is plainly not finished. A scanner wired to `collecting` alone reads as
# correct and is not.
################################################################################

class LaggingOsmose:
    """The instrument's side of a scan, at the message level, running behind.

    THREE THINGS MAKE IT A FAIR REPLAY:

    A LOAD IS NOT SILENT, AND MOST OF WHAT IT SAYS OPENS NO COLLECTION. The
    ~20-message announcement lands almost at once and opens the recall gate;
    the instrument then goes on muttering while it finishes — pings, the tail
    of the last note, whatever it is — and none of that is a `ccStream`, so
    `Collector.collecting` is False throughout. `quiet_for` is the only thing
    that can see it.

    LOADS ARE SEQUENTIAL, NOT SUPERSEDING. A recall arriving while one is in
    flight queues behind it, so a scan that outruns the device leaves it
    further and further behind — "the run carries on one behind until the
    device catches up". A model that abandoned the load in flight could only
    ever produce gaps, never a shifted row.

    AN ANSWER COMES OUT OF THE EDIT BUFFER. `ccTask = configToMidi` is answered
    with whatever is loaded AT THAT INSTANT, with nothing to say it is late.
    That is the whole fault: there is no error to detect, only a stale truth.
    """

    #: The announcement, measured at +0.21 s on the bench. It carries the name
    #: and nothing else, and it is what opens the recall gate.
    ANNOUNCE_AFTER = 0.05

    def __init__(self, panel: Panel, names, slow=(), load_s=0.15,
                 slow_load_s=1.2, loaded="loaded before the scan"):
        self.panel = panel
        self.names = dict(names)
        self.load_s, self.slow_load_s, self.slow = load_s, slow_load_s, set(slow)
        self.loaded = loaded              # the edit buffer, by preset name
        self.answers: list[tuple[float, str]] = []
        self._heard = 0                   # how much of wire.sent is consumed
        self._bank = 0
        self._queue: list[tuple[int, int]] = []
        self._ready_at = 0.0
        self._due: list[tuple[float, list]] = []

    def step(self, now: float) -> None:
        """One frame of the instrument, run just before the panel's."""
        self._hear(now)
        self._land(now)
        self._say(now)

    # ── What it was told ─────────────────────────────────────────────────

    def _hear(self, now: float) -> None:
        sent = self.panel.wire.sent[self._heard:]
        self._heard = len(self.panel.wire.sent)
        for message in sent:
            if message.type == "control_change" \
                    and message.channel == haken.CH_CONTROL \
                    and message.control == int(haken.CC.BANK_H):
                self._bank = message.value
            elif message.type == "program_change" \
                    and message.channel == haken.CH_CONTROL:
                self._recall((self._bank, message.program), now)
            elif message.type == "control_change" \
                    and message.channel == haken.CH_CONFIG \
                    and message.control == int(haken.CC.TASK) \
                    and message.value == int(haken.Task.CONFIG_TO_MIDI):
                self.answers.append((now, self.loaded))
                self._due.append((now, config_messages(self.loaded)))

    def _recall(self, slot, now: float) -> None:
        self._queue.append(slot)
        if len(self._queue) == 1:
            self._ready_at = now + self._load_s(slot)
        self._due.append((now + self.ANNOUNCE_AFTER,
                          announcement_messages(self.names.get(slot) or self.loaded)))

    # ── Time passing ─────────────────────────────────────────────────────

    def _load_s(self, slot) -> float:
        return self.slow_load_s if slot in self.slow else self.load_s

    def _land(self, now: float) -> None:
        while self._queue and now >= self._ready_at:
            slot = self._queue.pop(0)
            # AN EMPTY SLOT LEAVES THE PREVIOUS PRESET LOADED.
            self.loaded = self.names.get(slot) or self.loaded
            # ConfigToMidi: the whole configuration, volunteered, the moment the
            # load completes. Nobody asked for it — every one of a scan's 640
            # recalls produces one.
            self._due.append((now, config_messages(self.loaded)))
            if self._queue:
                self._ready_at += self._load_s(self._queue[0])

    def _say(self, now: float) -> None:
        keep, spoke = [], False
        for at, messages in self._due:
            if now >= at:
                self.panel.wire.inbox.extend(messages)
                spoke = True
            else:
                keep.append((at, messages))
        self._due = keep
        if self._queue and not spoke:
            # STILL LOADING, STILL TALKING, AND NOT COLLECTING. A bare channel-1
            # CC opens no capture, so this is invisible to `collecting` and
            # visible only to `quiet_for` — which is exactly the window the
            # shift lives in.
            self.panel.wire.inbox.append(haken.control(haken.CC.I, 0))


def run_lagging_scan(panel: Panel, device: LaggingOsmose,
                     frames: int = 8000) -> int:
    """Drive a panel scan to completion against `device`, a frame at a time."""
    for frame in range(frames):
        if panel.engine._scanner is None:
            return frame
        device.step(panel.now + TICK_S)
        panel.tick()
    raise AssertionError("the scan never finished")


#: Five adjacent slots, all occupied — so every gap in the result is an
#: INVENTED one — with two of them slow enough to answer late.
LAGGING_LIBRARY = {(30, 0): "one", (30, 1): "two", (30, 2): "three",
                   (30, 3): "four", (30, 4): "five"}
SLOW = {(30, 1), (30, 3)}


@pytest.fixture
def lagging(panel, monkeypatch):
    """A real scan — real SETTLE, real silence test — against a slow device."""
    monkeypatch.setattr(panel.store, "all_slots",
                        lambda banks=None: list(LAGGING_LIBRARY))
    # What the instrument holds when the scan starts, so `begin_scan` can seed
    # the scanner with it. Without this the first slot of any run is recorded as
    # holding whatever happened to be loaded already.
    panel.deliver(config_messages("loaded before the scan"))
    panel.advance(STORM_WINDOW_S + 0.1)
    return panel


def test_a_device_that_is_behind_never_shifts_a_slot_or_invents_a_gap(lagging):
    """END TO END, THROUGH THE COLLECTOR, AGAINST A DEVICE THAT ANSWERS LATE.

    Slots 1 and 3 take 1.2 s to load where SETTLE is 0.45, and the instrument
    chatters throughout in a way that opens no collection. On SETTLE alone —
    or on `collecting` alone — the scan would ask twice while the edit buffer
    still held the slot before, and write a gap and two shifted rows.
    """
    panel = lagging
    device = LaggingOsmose(panel, LAGGING_LIBRARY, slow=SLOW)

    panel.engine.begin_scan("full")
    assert panel.scanning, "the scan refused to start"
    run_lagging_scan(panel, device)

    stored = {(p.bank, p.program): p.name for p in panel.store.ordered()
              if p.bank == 30}
    shifted = {slot: name for slot, name in stored.items()
               if name != LAGGING_LIBRARY.get(slot)}
    assert not shifted, (
        "a slot was recorded with another slot's preset: %s" % shifted)
    gaps = sorted(slot for slot in LAGGING_LIBRARY if slot not in stored)
    assert not gaps, (
        "slots %s hold a preset and were recorded as empty — that is where "
        "bank 34's seventeen gaps came from" % gaps)
    assert stored == LAGGING_LIBRARY

    # And the mechanism, not merely its consequence: every question was put to
    # an instrument that had finished the load it was being asked about.
    assert [name for _, name in device.answers] == list(LAGGING_LIBRARY.values())


def test_and_on_collecting_alone_it_shifts_and_leaves_a_gap(lagging, monkeypatch):
    """THE NEGATIVE CONTROL. Without it the test above proves nothing.

    Turning the silence test off leaves exactly the condition v1 had: a scanner
    that asks as soon as `collecting` says no burst is arriving. The same
    device, the same slots, the same harness — and both symptoms appear
    together, because they are one fault.
    """
    monkeypatch.setattr(scanner_module, "QUIET_BEFORE_ASK", 0.0)
    panel = lagging
    device = LaggingOsmose(panel, LAGGING_LIBRARY, slow=SLOW)

    panel.engine.begin_scan("full")
    run_lagging_scan(panel, device)

    stored = {(p.bank, p.program): p.name for p in panel.store.ordered()
              if p.bank == 30}
    shifted = {slot: name for slot, name in stored.items()
               if name != LAGGING_LIBRARY.get(slot)}
    gaps = sorted(slot for slot in LAGGING_LIBRARY if slot not in stored)

    assert shifted, "the harness can no longer produce a shifted row"
    assert gaps, "the harness can no longer produce an invented gap"


def test_a_scan_stops_rather_than_writing_over_a_library_with_no_device(
        scannable, monkeypatch):
    """A SCAN MAY WRITE ONLY WHAT THE INSTRUMENT SAID.

    Pull the cable and every remaining slot is still recalled, still waited
    for, and still answered by nobody — and `Scanner` treats a slot that never
    answers as EMPTY, which is a positive statement that the address holds
    nothing. Six seconds a slot, 640 slots, and the library is replaced by a
    row of gaps because a plug came loose.

    Two things stop it, and both are here: `_ScanLink.request_state` refuses
    while there is no device, so nothing can time out; and the hotplug tick
    ends the run, which is what `Conversation.device_lost` already says happens
    and is the only thing that gets SCAN_LOCK back.
    """
    panel = scannable
    monkeypatch.setattr(panel.store, "all_slots",
                        lambda banks=None: [(30, n) for n in range(8)])

    panel.engine.begin_scan("full")
    assert panel.scanning
    panel.wire.unplug()

    panel.advance(HOTPLUG_PERIOD_S + 0.1)
    for _ in range(10):
        panel.tick()

    assert not panel.scanning, "the scan ran on with no instrument to ask"
    assert not engine_module.SCAN_LOCK.exists(), \
        "the lock outlived the scan — the idle poll is disabled for good"
    assert panel.engine._conversation.mode is Mode.NORMAL
    assert panel.store.count() == 0, \
        "a scan with no instrument wrote rows into the library"


def test_a_scan_never_asks_an_instrument_that_is_not_there(panel):
    """The other half, pinned on its own because the hotplug tick hides it.

    The tick above notices in a second and a slot takes six to time out, so the
    run is over long before the timeout path could be reached — which makes the
    refusal look redundant and is exactly why it is asserted directly. It
    covers the second in between, and it is what would still be true if hotplug
    ever missed a disconnection: a request sent into a dead port is answered by
    nobody, and a slot nobody answers is recorded EMPTY.

    Asserted on the link rather than through a running scan, because in a
    running scan the pump gets there first and the second call is then refused
    for being mid-collection — which passes, and proves nothing at all.
    """
    link = engine_module._ScanLink(panel.engine, panel.now)
    assert not panel.gate_closed and not panel.collecting, \
        "something else would refuse this and the assertion below would be empty"

    panel.wire.close()                           # the port dies mid-slot
    assert link.request_state(lambda dump: None) is False, \
        "a scan asked a port that is not open; nobody answers, and the slot " \
        "is then written empty"
    assert not panel.collecting, \
        "it opened a collection nobody can answer — every later request is " \
        "then refused for the rest of the session"


################################################################################
# What the clock actually puts on the wire
#
# test_clock.py covers the arithmetic — 24 PPQN, tap averaging, catch-up — and
# nothing covered the MESSAGES. That is where the fault was: a perfect pulse
# train with no Start in front of it.
################################################################################

def test_starting_the_clock_sends_start_before_any_pulse(panel):
    """A device following an external clock does not begin because pulses
    appear — it begins on Start (0xFA) and ADVANCES on each pulse. v1 sent the
    train and never told anything to run."""
    panel.engine.set_clock_running(True)
    assert realtime(panel.wire)[0] == "start", "no Start went out; nothing would run"


def test_stopping_the_clock_sends_stop(panel):
    panel.engine.set_clock_running(True)
    panel.engine.set_clock_running(False)
    assert realtime(panel.wire)[-1] == "stop"


# ── send_raw — the MIDI proxy's midi.send, one layer down from the socket ────


def test_send_raw_decodes_and_reaches_the_SAME_gated_path(panel):
    """No bypass: `send_raw` is `self._driver.send`, the identical call the
    clock and every parameter write already make — so a batch handed to it
    lands on the fake HAKEN transport exactly as any other send would."""
    sent = panel.engine.send_raw([[0x90, 0x40, 0x7F], [0x80, 0x40, 0x00]])
    assert sent == 2
    assert [m.bytes() for m in panel.wire.sent] == [
        [0x90, 0x40, 0x7F], [0x80, 0x40, 0x00]]


def test_send_raw_to_the_play_port_is_refused(panel):
    with pytest.raises(ValueError, match="play port"):
        panel.engine.send_raw([[0xB0, 7, 100]], port="play")
    assert panel.wire.sent == []


def test_send_raw_is_still_held_by_the_RECALL_gate(panel):
    """`RecallGate` is consulted inside `Driver.send` unconditionally — see
    `Driver.send`'s `honour_hold` — so a message handed to `send_raw` during
    a recall is refused the same as a parameter write would be, not sent.
    This is hardware safety and `send_raw` gets no exemption from it.

    Baselined against what `recall` itself already sent — the gate closes
    AFTER that, so what is asserted is that `send_raw`'s own message never
    joins the list, not that the list stays empty."""
    panel.engine.recall(30, 7)
    assert panel.gate_closed
    before = list(panel.wire.sent)
    sent = panel.engine.send_raw([[0xB0, 7, 100]])
    assert sent == 0
    assert panel.wire.sent == before


def test_send_raw_is_NOT_held_by_the_OUTBOUND_hold_it_itself_closed(panel):
    """Found live against real hardware, 2026-08-05: a `midi.subscribe`
    connection closes `OutboundHold` as its own `yield` claim
    (`set_outbound_paused(True)`), and `send_raw` IS that connection's
    sending path — asking the same hold whether its own traffic may leave
    made every proxied recall vanish silently. `RecallGate` is a separate
    question and is untouched by `set_outbound_paused`, so this is testing
    the hold alone."""
    panel.engine.set_outbound_paused(True)
    assert not panel.gate_closed
    sent = panel.engine.send_raw([[0xB0, 7, 100]])
    assert sent == 1
    assert [m.bytes() for m in panel.wire.sent] == [[0xB0, 7, 100]]


def test_pulses_follow_the_start(panel):
    panel.engine.set_clock_running(True)
    for _ in range(40):
        panel.pulse()
    kinds = realtime(panel.wire)
    assert kinds[0] == "start"
    assert kinds.count("clock") > 0, "the pulse train never left"


def test_no_pulse_goes_out_during_a_preset_change(panel):
    """THE ONE THING THIS INSTRUMENT DOES NOT SURVIVE. The pulse timer is its
    own — 2 ms, where the tick is 16 — so nothing gating the tick applies to it,
    and it was pushing 48 messages a second straight through every recall."""
    panel.engine.set_clock_running(True)
    before = len(realtime(panel.wire))

    panel.engine.recall(30, 7)                     # the recall gate closes
    assert panel.gate_closed
    for _ in range(40):
        panel.pulse()
    assert len(realtime(panel.wire)) == before, "clock pulses went out mid-recall"


def test_the_clock_resumes_once_the_device_reports_back(panel):
    panel.engine.set_clock_running(True)
    panel.engine.recall(30, 7)
    panel.pulse()
    panel.deliver(config_messages("whatever loaded"))   # the device answers
    assert not panel.gate_closed

    before = realtime(panel.wire).count("clock")
    for _ in range(40):
        panel.pulse()
    assert realtime(panel.wire).count("clock") > before


def test_a_scan_silences_the_clock(scannable, monkeypatch):
    """A scan is 640 recalls back to back — 640 chances at it."""
    panel = scannable
    monkeypatch.setattr(panel.store, "all_slots", lambda banks=None: [(30, 0)])

    panel.engine.set_clock_running(True)
    panel.engine.begin_scan("full")
    before = len(realtime(panel.wire))
    for _ in range(40):
        panel.pulse()
    assert len(realtime(panel.wire)) == before, "the clock played over a scan"


def test_setting_a_tempo_starts_the_clock(panel):
    """THE POINT OF THE TEMPO BOX. There is no tempo message in MIDI — tempo IS
    the rate of the pulse train — so a tempo nobody is sending reaches the
    instrument not at all. Dragging the box to 107 and nothing happening until a
    second control was found is what this fixes."""
    panel.engine.set_tempo(107.0)
    assert panel.engine.clock.bpm == pytest.approx(107.0)
    assert realtime(panel.wire)[0] == "start", "the tempo never reached the wire"
    assert panel.clock_state.running is True
    assert panel.clock_state.bpm == pytest.approx(107.0), \
        "the readout and the running state must move together"


def test_a_tempo_change_while_running_does_not_restart(panel):
    """A new tempo takes effect on the next pulse with nothing further to do; a
    second Start would tell the arp to begin again from the top."""
    panel.engine.set_tempo(107.0)
    starts = realtime(panel.wire).count("start")
    panel.engine.set_tempo(96.0)
    assert realtime(panel.wire).count("start") == starts, "restarted a running clock"
    assert panel.engine.clock.bpm == pytest.approx(96.0)


def test_the_transport_can_still_stop_it(panel):
    """Starting by setting a tempo must not make the button unreachable."""
    panel.engine.set_tempo(107.0)
    panel.engine.set_clock_running(False)
    assert realtime(panel.wire)[-1] == "stop"
    assert panel.clock_state.running is False


################################################################################
# What the engine owns that nothing below it can
#
# Three behaviours §7 gives the engine outright. They have no v1 namesake to
# port — v1 has the first inside its device model and simply does not have the
# other two — so they are asserted here rather than being left to be inferred
# from the tests above.
################################################################################

def test_the_engine_opens_the_recall_gate_when_the_device_reports_back(panel):
    """Whatever the device was reporting, it has finished talking.

    v1 does this from inside `_finish_collection`. A Qt-free, clock-free
    collector cannot: it does not know what a preset change is, and a driver
    that did would be a driver that knew the protocol.
    """
    panel.engine.recall(30, 7)
    assert panel.gate_closed
    panel.deliver(announcement_messages("whatever"))
    assert not panel.gate_closed, \
        "the surface stayed mute after the device had answered"


def test_the_recall_gate_has_a_wall_clock_backstop(panel):
    """A device that goes quiet mid-load must not mute the surface for good."""
    panel.engine.recall(30, 7)
    assert panel.gate_closed

    panel.advance(RECALL_SILENCE_S - 0.5)
    assert panel.gate_closed, "it gave up while the device was still due"

    panel.advance(1.0)
    assert not panel.gate_closed, \
        "an instrument that never answered left every control dead"


def test_a_collection_the_device_never_answered_is_abandoned(panel):
    """The wedge, and the reason `Collector.abandon` exists.

    A solicited capture nobody answers stays open — the wire layer cannot tell
    "no answer yet" from "no answer coming" — and while it is open every later
    request is refused. Left alone, the idle poll never asks again and the
    surface silently stops following the instrument for the rest of the session.
    """
    panel.engine.resync()
    assert panel.collecting

    panel.advance(SYNC_PATIENCE_S + 1)             # the retry
    panel.advance(SYNC_PATIENCE_S + 1)             # ...and giving up
    assert not panel.collecting

    poll_is_due(panel)
    assert panel.collecting, \
        "the background poll could never ask again — the collector was wedged"


def test_a_dump_still_arriving_is_not_thrown_away_by_the_backstop(panel):
    """...and the other half of it, which is why `abandon` has a guard.

    The backstop cannot tell "the question was ignored" from "the answer is
    coming in slowly", and eight seconds is long enough that an unwell device
    dribbling a ~620-message dump is still ANSWERING. Abandoning on the strength
    of a clock alone would discard a real capture; an open collection with
    messages in it is one still being spoken, because a burst that has STOPPED
    is closed and delivered half a second later.
    """
    panel.engine.resync()
    burst = config_messages("slow one")
    assert len(burst) * 0.3 > SYNC_PATIENCE_S, \
        "this burst is not slow enough to outlast the backstop"

    for message in burst[:-1]:              # a message every 0.3 s, for ~12 s
        panel.deliver([message], dt=0.3)
    assert panel.collecting, \
        "the backstop threw away a dump that was still arriving"

    panel.deliver([burst[-1]])
    assert panel.preset_name == "slow one"


################################################################################
# The identity — which instrument, running what
#
# `ch16 cc102/cc103` carry the firmware and `cc104` the hardware type, in every
# configuration the device sends, BEFORE the first `ccStream` — so a solicited
# capture has them and a volunteered one never does. The engine's copy is
# therefore STICKY per connection: the device menu draws it, and a line that
# read "the latest dump" would blank every time somebody changed a preset at
# the instrument's own panel.
################################################################################

def test_the_identity_is_learned_once_and_a_dump_that_did_not_say_keeps_it(panel):
    """The flicker guard, at the level it actually lives.

    The menu's line cannot flicker because nothing per-dump feeds it: only
    `_note_identity`'s sticky copy publishes, and a dump with no identity CCs
    — which is EVERY volunteered collection, since those open on the first
    `ccStream` and the identity precedes it — publishes nothing at all. The
    second deliver is exactly that dump, and the assertion that its name WAS
    heard is what separates "the identity was kept" from "the dump was lost".

    THE `resync()` IS LOAD-BEARING, and the first draft of this test proved
    it by failing: without a solicited capture already open, the collection
    opens on the first `ccStream` and the three identity CCs in front of it
    are discarded before any decoder sees them — the exact mechanism that
    makes every volunteered dump identity-less. A session learns the identity
    only because `resync()` and the idle poll open their capture before the
    request leaves.
    """
    panel.engine.resync()
    panel.deliver([*identity_messages(), *config_messages("alenvers")])
    assert panel.engine.identity == "firmware 10.52, Osmose"
    assert panel.snapshot.identity == "firmware 10.52, Osmose", \
        "a surface built after this moment would not know"
    assert [e.stated for e in panel.events(ev.DeviceIdentity)] \
        == ["firmware 10.52, Osmose"]

    panel.advance(INTERVAL + 0.1)                  # clear of the storm limiter
    panel.deliver(config_messages("altersaw"))     # volunteered: no identity CCs
    assert panel.preset_name == "altersaw", "the identity-less dump was heard"
    assert panel.engine.identity == "firmware 10.52, Osmose"
    assert len(panel.events(ev.DeviceIdentity)) == 1, \
        "an identity-less dump published — the menu would repaint for nothing"


def test_a_firmware_that_changes_under_a_live_connection_is_news(panel):
    """The trigger every "re-run after a firmware update" flag waited for.

    One event per CHANGE, never per dump — the idle poll asks every ten
    seconds and the identity rides in every answer, so publishing on arrival
    would be a notification every ten seconds saying nothing new.
    """
    panel.engine.resync()
    panel.deliver([*identity_messages(), *config_messages("alenvers")])
    panel.advance(INTERVAL + 0.1)
    panel.engine.resync()
    panel.deliver([*identity_messages(), *config_messages("alenvers")])
    assert len(panel.events(ev.DeviceIdentity)) == 1, \
        "the same identity restated is not news"

    panel.advance(INTERVAL + 0.1)
    panel.engine.resync()
    panel.deliver([*identity_messages(firmware=1060),
                   *config_messages("alenvers")])
    assert panel.engine.identity == "firmware 10.60, Osmose"
    assert [e.stated for e in panel.events(ev.DeviceIdentity)] \
        == ["firmware 10.52, Osmose", "firmware 10.60, Osmose"]


def test_a_replug_forgets_the_identity_and_says_so(panel):
    """This may be a different instrument, or the same one on new firmware.

    The engine already clears its copy on reconnect so that a canary verdict
    cannot name the firmware of an instrument that was unplugged. Since the
    device menu draws the same copy, the clearing has to be PUBLISHED too —
    kept quiet, the menu would show the old instrument's firmware beside a
    fresh connection until the first solicited dump answered.
    """
    panel.engine.resync()
    panel.deliver([*identity_messages(), *config_messages("alenvers")])
    assert panel.engine.identity == "firmware 10.52, Osmose"

    panel.wire.unplug()
    panel.advance(HOTPLUG_PERIOD_S + 0.1)
    assert not panel.snapshot.connected

    panel.wire._gone = False                       # the cable goes back in
    panel.advance(HOTPLUG_PERIOD_S + 0.1)
    assert panel.snapshot.connected
    assert panel.engine.identity == "", \
        "the session still claims to know an instrument nobody has heard from"
    assert [e.stated for e in panel.events(ev.DeviceIdentity)] \
        == ["firmware 10.52, Osmose", ""]


################################################################################
# The MIDI ring, and when the engine writes it out
#
# THE RING IS FILLED A LAYER DOWN — `tests/test_ring.py` proves the transports
# really feed it — and what belongs here is the other half: WHEN this object
# decides the last few hours are worth having on disk. It is deliberately
# automatic, because a buffer that needs somebody to remember produces nothing
# on the first crash after it ships and the deploy that follows takes it with
# the process; and it is deliberately narrow, because the Pi runs off an SD
# card and each dump is up to the whole budget.
################################################################################

def loaded_ring(*, messages: int = 40):
    """A ring with something in it, on a clock nobody advances.

    A ring with NOTHING in it is not written out at all, so every alarm test
    has to put something there first — which is itself one of the rules, and
    `test_an_EMPTY_ring_is_not_written_out` is what pins it.
    """
    from osmose.wire.ring import Ring

    now = [1000.0]
    ring = Ring(megabytes=0.2, chunks=4, clock=lambda: now[0],
                wall_clock=lambda: 1_785_000_000.0 + now[0] - 1000.0)
    port = ring.port("Osmose Haken")
    for index in range(messages):
        now[0] += 0.002
        port.inbound([0xAF, index % 128, 0])
    return ring


def ringed(param_map, tmp_path, monkeypatch, **kwargs):
    """A Panel whose engine has a loaded ring, dumping into `tmp_path`."""
    from osmose.wire import ring as ring_module

    monkeypatch.setattr(ring_module, "dump_dir", lambda: tmp_path)
    return Panel(param_map, ring=loaded_ring(), **kwargs)


def dumps(tmp_path):
    return sorted(p.name for p in tmp_path.glob("*.mid"))


def test_a_recall_the_instrument_never_answers_writes_the_ring_out(
        param_map, tmp_path, monkeypatch):
    """THE DOCUMENTED CRASH'S OWN SIGNATURE. "Either the preset doesn't change
    (best case) or the Osmose goes insane and requires a reboot" — and from
    inside this process the two are the same silence, which is exactly why the
    run-up is worth keeping."""
    panel = ringed(param_map, tmp_path, monkeypatch)
    known(panel.store, 30, 4, "the new one")
    panel.engine.recall(30, 4)
    panel.advance(RECALL_SILENCE_S + 0.5)

    assert len(dumps(tmp_path)) == 1
    assert "gate" in dumps(tmp_path)[0], \
        "the filename does not say what provoked it"


def test_a_SCAN_writes_nothing_however_many_recalls_it_loses(
        param_map, tmp_path, monkeypatch):
    """A scan is 640 recalls back to back and a slow one trips this backstop
    legitimately. Without the guard, one rescan of a sluggish instrument would
    write the session's whole budget of dumps in the first minute — and every
    one of them would be a picture of a scan."""
    panel = ringed(param_map, tmp_path, monkeypatch)
    panel.engine.begin_scan("all")
    panel.engine.recall(30, 4)
    panel.advance(RECALL_SILENCE_S + 0.5)

    assert dumps(tmp_path) == []


def test_a_SECOND_alarm_inside_the_cooldown_writes_nothing(
        param_map, tmp_path, monkeypatch):
    """An instrument that has stopped answering will not answer the NEXT
    recall either, so the trigger repeats by construction. Without a cooldown
    a wedged Osmose writes one dump per recall onto an SD card."""
    panel = ringed(param_map, tmp_path, monkeypatch)
    known(panel.store, 30, 4, "the new one")
    for _ in range(3):
        panel.engine.recall(30, 4)
        panel.advance(RECALL_SILENCE_S + 0.5)
    assert len(dumps(tmp_path)) == 1

    panel.advance(RING_DUMP_COOLDOWN_S)
    panel.engine.recall(30, 4)
    panel.advance(RECALL_SILENCE_S + 0.5)
    assert len(dumps(tmp_path)) == 2, "the cooldown never expires"


def test_a_SESSION_cannot_write_more_than_its_share(
        param_map, tmp_path, monkeypatch):
    """The cooldown bounds how OFTEN; this bounds how many at all. A panel left
    running for a fortnight beside a sick instrument must not write one every
    two minutes for a fortnight."""
    panel = ringed(param_map, tmp_path, monkeypatch)
    known(panel.store, 30, 4, "the new one")
    for _ in range(engine_module.RING_DUMPS_PER_SESSION + 4):
        panel.engine.recall(30, 4)
        panel.advance(RECALL_SILENCE_S + 0.5)
        panel.advance(RING_DUMP_COOLDOWN_S)

    # ...and the DIRECTORY keeps fewer still, which is the second bound and a
    # different one: the session cap stops it writing, pruning stops them
    # piling up across sessions.
    from osmose.wire.ring import DEFAULT_KEEP

    assert len(dumps(tmp_path)) == min(engine_module.RING_DUMPS_PER_SESSION,
                                       DEFAULT_KEEP)


def test_the_instrument_changing_under_a_live_connection_writes_one(
        param_map, tmp_path, monkeypatch):
    """For one instrument on one cable, a firmware string that moves means it
    REBOOTED. The benign reading — somebody updated it — does not happen
    mid-session."""
    panel = ringed(param_map, tmp_path, monkeypatch)
    panel.engine.resync()
    panel.deliver([*identity_messages(), *config_messages("alenvers")])
    assert dumps(tmp_path) == [], "learning the identity is not an alarm"

    panel.advance(INTERVAL + 0.1)
    panel.engine.resync()
    panel.deliver([*identity_messages(firmware=1060),
                   *config_messages("alenvers")])
    assert len(dumps(tmp_path)) == 1


def test_an_EMPTY_ring_is_not_written_out(param_map, tmp_path, monkeypatch):
    """A dump of nothing is a file somebody has to open to find out it says
    nothing — and in the first seconds of a session, which is when a backstop
    is most likely to fire, that is the usual state."""
    from osmose.wire import ring as ring_module
    from osmose.wire.ring import Ring

    monkeypatch.setattr(ring_module, "dump_dir", lambda: tmp_path)
    panel = Panel(param_map, ring=Ring(megabytes=0.2, chunks=4))
    known(panel.store, 30, 4, "the new one")
    panel.engine.recall(30, 4)
    panel.advance(RECALL_SILENCE_S + 0.5)

    assert dumps(tmp_path) == []


def test_no_ring_at_all_is_a_None_and_never_an_exception(panel, tmp_path):
    """`--ring-mb 0`. The diagnostic path must not be the thing that takes the
    panel down — the whole appliance is one X session and an unhandled
    exception is a black screen."""
    assert panel.engine.ring is None
    assert panel.engine.dump_ring("asked for", directory=tmp_path) is None
    assert panel.engine.ring_report() == "midi ring: off"
    assert dumps(tmp_path) == []


def test_a_write_that_FAILS_is_a_warning_and_spends_the_budget(
        param_map, tmp_path, monkeypatch, caplog):
    """A read-only card is real. If a failed write left the budget unspent,
    every future alarm would try again — a warning line per recall for the
    rest of the session, which is the flood the cooldown exists to prevent
    arriving through the failure path."""
    panel = ringed(param_map, tmp_path, monkeypatch)

    def refuse(*_args, **_kwargs):
        raise OSError("read-only file system")

    monkeypatch.setattr(type(panel.engine.ring), "dump", refuse)
    known(panel.store, 30, 4, "the new one")

    with caplog.at_level("WARNING"):
        panel.engine.recall(30, 4)
        panel.advance(RECALL_SILENCE_S + 0.5)
    assert "could not write the midi ring" in caplog.text

    caplog.clear()
    panel.engine.recall(30, 4)
    panel.advance(RECALL_SILENCE_S + 0.5)
    assert "could not write the midi ring" not in caplog.text, \
        "a failed write left the budget unspent and it tried again at once"


def test_asking_for_a_dump_by_hand_is_not_rationed(param_map, tmp_path,
                                                   monkeypatch):
    """`kill -USR1` is a person asking, and a person asking is not the failure
    mode the cooldown and the session cap defend against. They bound what the
    engine does OF ITS OWN ACCORD."""
    panel = ringed(param_map, tmp_path, monkeypatch)
    for _ in range(3):
        assert panel.engine.dump_ring("SIGUSR1") is not None
    assert len(dumps(tmp_path)) == 3


def test_the_report_says_what_the_ring_is_holding(param_map, tmp_path,
                                                  monkeypatch):
    """For the startup banner and the log. "How far back does it reach" is the
    question somebody asks at the moment they need it."""
    panel = ringed(param_map, tmp_path, monkeypatch)
    report = panel.engine.ring_report()
    assert "40 messages" in report
    assert "MB" in report
# The DSP load — ch16 cc114, the identity's shape with a narrower trigger
#
# The `cc_txUsg_rxDis` trio rides ONLY in the preamble that answers a recall we
# sent — no front-panel change and no idle-poll answer carries it, measured
# across the whole corpus — so the engine's copy is sticky per connection and
# a dump that did not say cannot blank the header's bar.
################################################################################

def test_the_trio_is_read_off_the_WIRE_because_no_collection_can_hold_it(panel):
    """The recall path as the instrument actually speaks it: the trio, then
    the announcement — and NO capture open, because a recall opens none. The
    announcement's volunteered collection opens ON its first `ccStream`, two
    messages after the trio has passed, so the dump decodes with no usage in
    it — the identity-CC mechanism — and no solicited capture rescues this
    one (idle-poll answers carry no trio, measured). Only `_on_message`
    reading the three CCs as they pass can answer, which is what this test
    exists to fail without."""
    panel.deliver(usage_messages())                    # heard, not collected
    panel.deliver(announcement_messages("alenvers"))
    assert panel.snapshot.dsp_usage == {1: 21, 2: 18, 3: 19}
    assert [e.loads for e in panel.events(ev.DspLoad)] \
        == [{1: 21, 2: 18, 3: 19}], \
        "one event for the trio, on the tick — never one per message"


def test_a_dump_stating_the_load_publishes_it_and_a_silent_one_keeps_it(panel):
    """The bar's flicker guard, at the level it lives: only a dump that STATED
    a load publishes, and almost every dump does not — a bare
    `config_messages()` is the usage-less dump every front-panel change and
    idle poll produces. (This drives the DUMP path — a solicited capture open
    early enough to hold the trio, the poll/recall collision's shape; the
    live recall path is the wire read, one test up.)"""
    panel.engine.resync()
    panel.deliver([*usage_messages(), *config_messages("alenvers")])
    assert [e.loads for e in panel.events(ev.DspLoad)] == [{1: 21, 2: 18, 3: 19}]
    assert panel.snapshot.dsp_usage == {1: 21, 2: 18, 3: 19}, \
        "a surface built after this moment would not know"

    panel.advance(INTERVAL + 0.1)
    panel.deliver(config_messages("altersaw"))     # volunteered: no trio
    assert panel.preset_name == "altersaw", "the usage-less dump was heard"
    assert panel.snapshot.dsp_usage == {1: 21, 2: 18, 3: 19}
    assert len(panel.events(ev.DspLoad)) == 1, \
        "a usage-less dump published — the bar would repaint or blank for nothing"


def test_the_same_trio_restated_is_not_news_and_a_moved_one_is(panel):
    """Published on CHANGE: the loads drift a unit or two between recalls,
    which is a movement worth a repaint, where the identical trio restated is
    an event that says nothing."""
    panel.engine.resync()
    panel.deliver([*usage_messages(), *config_messages("alenvers")])
    panel.advance(INTERVAL + 0.1)
    panel.engine.resync()
    panel.deliver([*usage_messages(), *config_messages("alenvers")])
    assert len(panel.events(ev.DspLoad)) == 1

    panel.advance(INTERVAL + 0.1)
    panel.engine.resync()
    panel.deliver([*usage_messages({1: 22, 2: 18, 3: 19}),
                   *config_messages("alenvers")])
    assert [e.loads for e in panel.events(ev.DspLoad)] \
        == [{1: 21, 2: 18, 3: 19}, {1: 22, 2: 18, 3: 19}]


def test_a_replug_forgets_the_load_and_says_so(panel):
    """A reading about an instrument nobody has heard from is not a reading —
    the identity's rule, and the bar inherits it: kept quiet, the header
    would draw the unplugged instrument's load beside a fresh connection
    until the first recall answered, which may be the whole session."""
    panel.engine.resync()
    panel.deliver([*usage_messages(), *config_messages("alenvers")])
    assert panel.snapshot.dsp_usage

    panel.wire.unplug()
    panel.advance(HOTPLUG_PERIOD_S + 0.1)
    panel.wire._gone = False                       # the cable goes back in
    panel.advance(HOTPLUG_PERIOD_S + 0.1)
    assert panel.snapshot.dsp_usage == {}, \
        "the session still claims a load for an instrument nobody has heard from"
    assert [e.loads for e in panel.events(ev.DspLoad)] \
        == [{1: 21, 2: 18, 3: 19}, {}]
